#include "AnimNode_AnimBuildSampleDriver.h"

#include "AnimBuildMotionMatchingAnimInstance.h"
#include "AnimationWarpingLibrary.h"
#include "Animation/AnimClassInterface.h"
#include "Animation/AnimInstanceProxy.h"
#include "Animation/AnimNodeSpaceConversions.h"
#include "Animation/AnimSequenceBase.h"
#include "BlendStack/AnimNode_BlendStack.h"
#include "BlendStack/AnimNode_BlendStackInput.h"
#include "BoneControllers/AnimNode_OrientationWarping.h"
#include "BoneControllers/AnimNode_SkeletalControlBase.h"
#include "BoneControllers/AnimNode_Steering.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(AnimNode_AnimBuildSampleDriver)

void FAnimNode_AnimBuildSampleDriver::Initialize_AnyThread(const FAnimationInitializeContext& Context)
{
	FAnimNode_Base::Initialize_AnyThread(Context);
	Source.Initialize(Context);
}

void FAnimNode_AnimBuildSampleDriver::CacheBones_AnyThread(const FAnimationCacheBonesContext& Context)
{
	Source.CacheBones(Context);
}

void FAnimNode_AnimBuildSampleDriver::Update_AnyThread(const FAnimationUpdateContext& Context)
{
	GetEvaluateGraphExposedInputs().Execute(Context);

	UObject* Owner = Context.AnimInstanceProxy ? Context.AnimInstanceProxy->GetAnimInstanceObject() : nullptr;
	if (Owner && Owner != NodeTypesOwner)
	{
		NodeTypes.Reset();
		NodeTypesOwner = Owner;
		if (const IAnimClassInterface* AnimClass = IAnimClassInterface::GetFromClass(Owner->GetClass()))
		{
			for (const FStructProperty* Property : AnimClass->GetAnimNodeProperties())
			{
				NodeTypes.Add(Property->ContainerPtrToValuePtr<void>(Owner), Property->Struct);
			}
		}
	}
	const UAnimBuildMotionMatchingAnimInstance* AI = Cast<UAnimBuildMotionMatchingAnimInstance>(Owner);

	// down the input chain to the sample's Blend Stack Input, remembering the warping and steering nodes passed
	TArray<FAnimNode_OrientationWarping*, TInlineAllocator<2>> Warps;
	TArray<FAnimNode_Steering*, TInlineAllocator<2>> Steers;
	const FBlendStackAnimPlayer* Player = nullptr;
	FAnimNode_Base* Node = Source.GetLinkNode();
	for (int32 Depth = 0; Node && Depth < 16; ++Depth)
	{
		const UScriptStruct* const* Type = NodeTypes.Find(Node);
		if (!Type || !*Type)
		{
			break;
		}
		const UScriptStruct* S = *Type;
		if (S->IsChildOf(FAnimNode_BlendStackInput::StaticStruct()))
		{
			const FAnimNode_BlendStackInput* Input = static_cast<FAnimNode_BlendStackInput*>(Node);
			Player = Input->Player ? *Input->Player : nullptr;
			break;
		}
		if (S->IsChildOf(FAnimNode_ConvertComponentToLocalSpace::StaticStruct()))
		{
			Node = static_cast<FAnimNode_ConvertComponentToLocalSpace*>(Node)->ComponentPose.GetLinkNode();
		}
		else if (S->IsChildOf(FAnimNode_ConvertLocalToComponentSpace::StaticStruct()))
		{
			Node = static_cast<FAnimNode_ConvertLocalToComponentSpace*>(Node)->LocalPose.GetLinkNode();
		}
		else if (S->IsChildOf(FAnimNode_SkeletalControlBase::StaticStruct()))
		{
			if (S->IsChildOf(FAnimNode_OrientationWarping::StaticStruct()))
			{
				Warps.Add(static_cast<FAnimNode_OrientationWarping*>(Node));
			}
			else if (S->IsChildOf(FAnimNode_Steering::StaticStruct()))
			{
				Steers.Add(static_cast<FAnimNode_Steering*>(Node));
			}
			Node = static_cast<FAnimNode_SkeletalControlBase*>(Node)->ComponentPose.GetLinkNode();
		}
		else
		{
			break;
		}
	}

	UAnimationAsset* Clip = Player ? Player->GetAnimationAsset() : nullptr;
	const float Time = Player ? Player->GetAccumulatedTime() : 0.f;
	float Alpha = MissingCurveAlpha;
	if (const UAnimSequenceBase* Sequence = Cast<UAnimSequenceBase>(Clip))
	{
		float Value = 0.f;
		if (UAnimationWarpingLibrary::GetCurveValueFromAnimation(Sequence, OrientationWarpingCurve, Time, Value))
		{
			Alpha = Value;
		}
	}
	LastClip = Clip ? Clip->GetFName() : NAME_None;
	LastAlpha = Alpha;
	for (FAnimNode_OrientationWarping* Warp : Warps)
	{
		Warp->Alpha = Alpha;
		Warp->CurrentAnimAsset = Clip;
		Warp->CurrentAnimAssetTime = Time;
		if (AI)
		{
			Warp->LocomotionDirection = AI->LastNonZeroVelocity;
		}
	}
	// GASP's steering alphas are bools blended over 0.1 s (linear): its first node on EnableSteering (moving or in the
	// air), the second (procedural correction off) while a TurnInPlace database plays
	if (AI)
	{
		SteerAlpha = FMath::FInterpConstantTo(SteerAlpha, AI->SteeringEnabled() ? 1.f : 0.f, Context.GetDeltaTime(), 1.f / 0.1f);
		TurnSteerAlpha = FMath::FInterpConstantTo(TurnSteerAlpha, AI->bTurnInPlaceClipPlaying ? 1.f : 0.f, Context.GetDeltaTime(), 1.f / 0.1f);
	}
	for (FAnimNode_Steering* Steer : Steers)
	{
		Steer->CurrentAnimAsset = Clip;
		Steer->CurrentAnimAssetTime = Time;
		if (AI)
		{
			Steer->TargetOrientation = AI->DesiredFacing;
			Steer->Alpha = Steer->ProceduralTargetTime > 1000.f ? TurnSteerAlpha : SteerAlpha;
		}
	}

	Source.Update(Context);
}

void FAnimNode_AnimBuildSampleDriver::Evaluate_AnyThread(FPoseContext& Output)
{
	Source.Evaluate(Output);
}

void FAnimNode_AnimBuildSampleDriver::GatherDebugData(FNodeDebugData& DebugData)
{
	DebugData.AddDebugItem(FString::Printf(TEXT("%s clip %s warp alpha %.2f"), *DebugData.GetNodeName(this), *LastClip.ToString(), LastAlpha));
	Source.GatherDebugData(DebugData);
}
