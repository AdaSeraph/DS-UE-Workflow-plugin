#include "AnimNode_AnimBuildLayering.h"

#include "Animation/AnimInstanceProxy.h"
#include "AnimationRuntime.h"
#include "Animation/AnimSequenceBase.h"
#include "Animation/BlendSpace.h"
#include "TwoBoneIK.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(AnimNode_AnimBuildLayering)

namespace
{
float CurveOr(const FBlendedCurve& Curve, FName Name, float Default)
{
	if (Name.IsNone())
	{
		return Default;
	}
	bool bHas = false;
	const float Value = Curve.Get(Name, bHas, Default);
	return bHas ? Value : Default;
}
}

void FAnimNode_AnimBuildLayering::Initialize_AnyThread(const FAnimationInitializeContext& Context)
{
	FAnimNode_Base::Initialize_AnyThread(Context);
	Locomotion.Initialize(Context);
	Overlay.Initialize(Context);
	BasePose.Initialize(Context);
}

void FAnimNode_AnimBuildLayering::CacheBones_AnyThread(const FAnimationCacheBonesContext& Context)
{
	Locomotion.CacheBones(Context);
	Overlay.CacheBones(Context);
	BasePose.CacheBones(Context);

	const FBoneContainer& Bones = Context.AnimInstanceProxy->GetRequiredBones();
	const int32 Num = Bones.GetCompactPoseNumBones();
	BonePart.Init(-1, Num);
	BoneHand.Init(-1, Num);
	TArray<int16> RootPart;
	RootPart.Init(-1, Num);
	for (int32 P = 0; P < Parts.Num(); ++P)
	{
		for (FBoneReference& Root : Parts[P].Roots)
		{
			if (Root.Initialize(Bones) && Root.IsValidToEvaluate(Bones))
			{
				RootPart[Root.GetCompactPoseIndex(Bones).GetInt()] = P;
			}
		}
	}
	TArray<int16> HandAt;
	HandAt.Init(-1, Num);
	for (int32 H = 0; H < Hands.Num(); ++H)
	{
		if (Hands[H].Hand.Initialize(Bones) && Hands[H].Hand.IsValidToEvaluate(Bones))
		{
			HandAt[Hands[H].Hand.GetCompactPoseIndex(Bones).GetInt()] = H;
		}
	}
	// compact poses list parents before children: a bone is in its own part if it is a root, else in its parent's;
	// a finger is any bone below a hand
	for (int32 B = 0; B < Num; ++B)
	{
		const FCompactPoseBoneIndex Parent = Bones.GetParentBoneIndex(FCompactPoseBoneIndex(B));
		const int32 ParentIndex = Parent.GetInt();
		BonePart[B] = RootPart[B] >= 0 ? RootPart[B] : (ParentIndex >= 0 ? BonePart[ParentIndex] : -1);
		if (ParentIndex >= 0)
		{
			BoneHand[B] = HandAt[ParentIndex] >= 0 ? HandAt[ParentIndex] : BoneHand[ParentIndex];
		}
	}
	for (FAnimBuildHandIK& IK : HandIK)
	{
		IK.UpperArm.Initialize(Bones);
		IK.LowerArm.Initialize(Bones);
		IK.Hand.Initialize(Bones);
		IK.MainHand.Initialize(Bones);
	}
	for (FBoneReference& Aim : AimBones)
	{
		Aim.Initialize(Bones);
	}
}

void FAnimNode_AnimBuildLayering::Update_AnyThread(const FAnimationUpdateContext& Context)
{
	GetEvaluateGraphExposedInputs().Execute(Context);
	Locomotion.Update(Context);
	Overlay.Update(Context);
	BasePose.Update(Context);
	// a new overlay asset: crossfade from the one shown (ALS / GASPALS inertialize the linked layer's output)
	if (OverlaySequence != ShownOverlay || OverlayIdleSequence != ShownIdle || OverlayCrouchSequence != ShownCrouch
		|| OverlayCrouchIdleSequence != ShownCrouchIdle)
	{
		PreviousOverlay = ShownOverlay;
		PreviousTime = ShownTime;
		PreviousIdle = ShownIdle;
		PreviousIdleTime = ShownIdleTime;
		PreviousCrouch = ShownCrouch;
		PreviousCrouchIdle = ShownCrouchIdle;
		ShownOverlay = OverlaySequence;
		ShownIdle = OverlayIdleSequence;
		ShownCrouch = OverlayCrouchSequence;
		ShownCrouchIdle = OverlayCrouchIdleSequence;
		SwitchAlpha = PreviousOverlay ? 0.f : 1.f;
	}
	ShownTime = OverlayTime;
	ShownIdleTime = OverlayIdleTime;
	SwitchAlpha = OverlayBlendTime > 0.f ? FMath::Min(1.f, SwitchAlpha + Context.GetDeltaTime() / OverlayBlendTime) : 1.f;

	// a new style: crossfade its additive from the one shown
	auto SameStyle = [](const TArray<FAnimBuildBasePose>& A, const TArray<FAnimBuildBasePose>& B)
	{
		if (A.Num() != B.Num())
		{
			return false;
		}
		for (int32 I = 0; I < A.Num(); ++I)
		{
			if (A[I].Sequence != B[I].Sequence)
			{
				return false;
			}
		}
		return true;
	};
	if (!SameStyle(StylePoses, ShownStyle))
	{
		PreviousStyle = ShownStyle;
		ShownStyle = StylePoses;
		StyleSwitchAlpha = 0.f;
	}
	StyleSwitchAlpha = StyleBlendTime > 0.f ? FMath::Min(1.f, StyleSwitchAlpha + Context.GetDeltaTime() / StyleBlendTime) : 1.f;

	// GASPALS' Blend Poses (E_Stance) x (E_MovementState): linear weights toward the state, shared by the base poses
	// and the overlay's idle / move variants so the overlay is always measured against its own base; the first
	// update starts at the state
	const float MoveTarget = (BaseIndex & 1) ? 1.f : 0.f;
	const float CrouchTarget = (BaseIndex & 2) ? 1.f : 0.f;
	if (!bStateBlendStarted)
	{
		MoveAlpha = MoveTarget;
		CrouchAlpha = CrouchTarget;
		bStateBlendStarted = true;
	}
	const float Dt = Context.GetDeltaTime();
	MoveAlpha = MoveBlendTime > 0.f ? FMath::FInterpConstantTo(MoveAlpha, MoveTarget, Dt, 1.f / MoveBlendTime) : MoveTarget;
	CrouchAlpha = StanceBlendTime > 0.f ? FMath::FInterpConstantTo(CrouchAlpha, CrouchTarget, Dt, 1.f / StanceBlendTime) : CrouchTarget;
}

int32 FAnimNode_AnimBuildLayering::ResolveBaseIndex(bool bCrouched, bool bMoving) const
{
	auto Valid = [this](int32 I) { return BasePoses.IsValidIndex(I) && BasePoses[I].Sequence; };
	for (const int32 I : {(bCrouched ? 2 : 0) + (bMoving ? 1 : 0), (bCrouched ? 2 : 0) + (bMoving ? 0 : 1),
	                      bMoving ? 1 : 0, bMoving ? 0 : 1})
	{
		if (Valid(I))
		{
			return I;
		}
	}
	return INDEX_NONE;
}

void FAnimNode_AnimBuildLayering::EvaluateBase(FPoseContext& Out)
{
	if (BasePose.LinkID != INDEX_NONE)
	{
		BasePose.Evaluate(Out);
		return;
	}
	if (ResolveBaseIndex(false, false) != INDEX_NONE)
	{
		// lerp(lerp(stand idle, stand move, MoveAlpha), lerp(crouch idle, crouch move, MoveAlpha), CrouchAlpha)
		auto Stance = [this, &Out](bool bCrouched, FPoseContext& Result)
		{
			const FAnimBuildBasePose& Idle = BasePoses[ResolveBaseIndex(bCrouched, false)];
			const FAnimBuildBasePose& Move = BasePoses[ResolveBaseIndex(bCrouched, true)];
			FAnimationPoseData ResultData(Result);
			if (MoveAlpha <= 0.f || &Idle == &Move)
			{
				Idle.Sequence->GetAnimationPose(ResultData, FAnimExtractContext(double(Idle.Time)));
				return;
			}
			if (MoveAlpha >= 1.f)
			{
				Move.Sequence->GetAnimationPose(ResultData, FAnimExtractContext(double(Move.Time)));
				return;
			}
			FPoseContext A(Out), B(Out);
			FAnimationPoseData AData(A), BData(B);
			Idle.Sequence->GetAnimationPose(AData, FAnimExtractContext(double(Idle.Time)));
			Move.Sequence->GetAnimationPose(BData, FAnimExtractContext(double(Move.Time)));
			FAnimationRuntime::BlendTwoPosesTogether(BData, AData, MoveAlpha, ResultData);
		};
		if (CrouchAlpha <= 0.f)
		{
			Stance(false, Out);
			return;
		}
		FPoseContext Stand(Out), Crouch(Out);
		Stance(false, Stand);
		Stance(true, Crouch);
		FAnimationPoseData StandData(Stand), CrouchData(Crouch), OutData(Out);
		FAnimationRuntime::BlendTwoPosesTogether(CrouchData, StandData, CrouchAlpha, OutData);
		return;
	}
	if (BaseSequence)
	{
		FAnimationPoseData BaseData(Out);
		BaseSequence->GetAnimationPose(BaseData, FAnimExtractContext(double(BaseTime)));
		return;
	}
	Out.ResetToRefPose();
}

void FAnimNode_AnimBuildLayering::EvaluateOverlayPair(FPoseContext& Out, UAnimSequenceBase* Move, float MoveTime, UAnimSequenceBase* Idle,
                                                      float IdleTime) const
{
	FAnimationPoseData OutData(Out);
	if (!Idle || MoveAlpha >= 1.f)
	{
		Move->GetAnimationPose(OutData, FAnimExtractContext(double(MoveTime)));
		return;
	}
	if (MoveAlpha <= 0.f)
	{
		Idle->GetAnimationPose(OutData, FAnimExtractContext(double(IdleTime)));
		return;
	}
	FPoseContext A(Out), B(Out);
	FAnimationPoseData AData(A), BData(B);
	Idle->GetAnimationPose(AData, FAnimExtractContext(double(IdleTime)));
	Move->GetAnimationPose(BData, FAnimExtractContext(double(MoveTime)));
	FAnimationRuntime::BlendTwoPosesTogether(BData, AData, MoveAlpha, OutData);
}

bool FAnimNode_AnimBuildLayering::EvaluateStatePoses(const TArray<FAnimBuildBasePose>& Poses, FPoseContext& Out) const
{
	// four entries: stand idle / stand move / crouch idle / crouch move; two: stand / crouch (no movement split)
	auto Pick = [&Poses](bool bCrouched, bool bMoving) -> const FAnimBuildBasePose*
	{
		const int32 I = Poses.Num() >= 4 ? (bCrouched ? 2 : 0) + (bMoving ? 1 : 0) : (bCrouched ? 1 : 0);
		if (Poses.IsValidIndex(I) && Poses[I].Sequence)
		{
			return &Poses[I];
		}
		return Poses.IsValidIndex(0) && Poses[0].Sequence ? &Poses[0] : nullptr;
	};
	if (!Pick(false, false))
	{
		return false;
	}
	auto Stance = [&](bool bCrouched, FPoseContext& Result)
	{
		const FAnimBuildBasePose* Idle = Pick(bCrouched, false);
		const FAnimBuildBasePose* Move = Pick(bCrouched, true);
		FAnimationPoseData ResultData(Result);
		if (MoveAlpha <= 0.f || Idle == Move)
		{
			Idle->Sequence->GetAnimationPose(ResultData, FAnimExtractContext(double(Idle->Time)));
			return;
		}
		FPoseContext A(Out), B(Out);
		FAnimationPoseData AData(A), BData(B);
		Idle->Sequence->GetAnimationPose(AData, FAnimExtractContext(double(Idle->Time)));
		Move->Sequence->GetAnimationPose(BData, FAnimExtractContext(double(Move->Time)));
		FAnimationRuntime::BlendTwoPosesTogether(BData, AData, MoveAlpha, ResultData);
	};
	if (CrouchAlpha <= 0.f)
	{
		Stance(false, Out);
		return true;
	}
	FPoseContext Stand(Out), Crouch(Out);
	Stance(false, Stand);
	Stance(true, Crouch);
	FAnimationPoseData StandData(Stand), CrouchData(Crouch), OutData(Out);
	FAnimationRuntime::BlendTwoPosesTogether(CrouchData, StandData, CrouchAlpha, OutData);
	return true;
}

bool FAnimNode_AnimBuildLayering::EvaluateStyleAdditive(const TArray<FAnimBuildBasePose>& Poses, FPoseContext& Out) const
{
	FPoseContext Neutral(Out);
	if (!EvaluateStatePoses(Poses, Out) || !EvaluateStatePoses(StyleNeutralPoses, Neutral))
	{
		return false;
	}
	FAnimationRuntime::ConvertPoseToMeshRotation(Out.Pose);
	FAnimationRuntime::ConvertPoseToMeshRotation(Neutral.Pose);
	FAnimationRuntime::ConvertPoseToAdditive(Out.Pose, Neutral.Pose);
	return true;
}

void FAnimNode_AnimBuildLayering::EvaluateOverlaySet(FPoseContext& Out, int32 Which) const
{
	// Which 0: the set shown, 1: the one it replaced (crossfading out)
	UAnimSequenceBase* Move = Which ? PreviousOverlay.Get() : ShownOverlay.Get();
	UAnimSequenceBase* Idle = Which ? PreviousIdle.Get() : ShownIdle.Get();
	UAnimSequenceBase* CrouchMove = Which ? PreviousCrouch.Get() : ShownCrouch.Get();
	UAnimSequenceBase* CrouchIdle = Which ? PreviousCrouchIdle.Get() : ShownCrouchIdle.Get();
	const float MoveT = Which ? PreviousTime : ShownTime, IdleT = Which ? PreviousIdleTime : ShownIdleTime;
	// GASPALS' Blend Poses (E_Stance) over each stance's idle / moving pair; a crouched pose stands for both states
	if (!CrouchMove || CrouchAlpha <= 0.f)
	{
		EvaluateOverlayPair(Out, Move, MoveT, Idle, IdleT);
		return;
	}
	if (CrouchAlpha >= 1.f)
	{
		EvaluateOverlayPair(Out, CrouchMove, 0.f, CrouchIdle ? CrouchIdle : CrouchMove, 0.f);
		return;
	}
	FPoseContext Stand(Out), Crouch(Out);
	EvaluateOverlayPair(Stand, Move, MoveT, Idle, IdleT);
	EvaluateOverlayPair(Crouch, CrouchMove, 0.f, CrouchIdle ? CrouchIdle : CrouchMove, 0.f);
	FAnimationPoseData StandData(Stand), CrouchData(Crouch), OutData(Out);
	FAnimationRuntime::BlendTwoPosesTogether(CrouchData, StandData, CrouchAlpha, OutData);
}

void FAnimNode_AnimBuildLayering::EvaluateOverlay(FPoseContext& Out)
{
	if (Overlay.LinkID != INDEX_NONE)
	{
		Overlay.Evaluate(Out);
		return;
	}
	if (!ShownOverlay)
	{
		Out.ResetToRefPose();
		return;
	}
	EvaluateOverlaySet(Out, 0);
	const float SweepAlpha = FMath::Clamp(AimSweepAlpha, 0.f, 1.f);
	if (FAnimWeight::IsRelevant(SweepAlpha) && (AimSweep || AimSweepCrouch))
	{
		// GASPALS: time 1 looks 90 deg down, 0 up; the sweep is a mesh-space additive
		const double T = FMath::GetMappedRangeValueClamped(FVector2f(-90.f, 90.f), FVector2f(1.f, 0.f), AimPitch);
		auto Sweep = [&](UAnimSequenceBase* Seq, float Weight)
		{
			if (!Seq || !FAnimWeight::IsRelevant(Weight))
			{
				return;
			}
			FPoseContext Add(Out, true);
			FAnimationPoseData AddData(Add);
			Seq->GetAnimationPose(AddData, FAnimExtractContext(T * Seq->GetPlayLength()));
			FAnimationPoseData OutData(Out);
			FAnimationRuntime::AccumulateMeshSpaceRotationAdditiveToLocalPose(OutData, AddData, Weight);
		};
		const float Crouched = AimSweepCrouch ? CrouchAlpha : 0.f;
		Sweep(AimSweep ? AimSweep.Get() : AimSweepCrouch.Get(), SweepAlpha * (1.f - Crouched));
		Sweep(AimSweepCrouch, SweepAlpha * Crouched);
	}
	if (SwitchAlpha < 1.f && PreviousOverlay)
	{
		FPoseContext Shown(Out), Prev(Out);
		Shown.Pose.CopyBonesFrom(Out.Pose);
		Shown.Curve.CopyFrom(Out.Curve);
		EvaluateOverlaySet(Prev, 1);
		FAnimationPoseData ShownData(Shown), PrevData(Prev), OutData(Out);
		FAnimationRuntime::BlendTwoPosesTogether(ShownData, PrevData, SwitchAlpha, OutData);
	}
}

void FAnimNode_AnimBuildLayering::Evaluate_AnyThread(FPoseContext& Output)
{
	Locomotion.Evaluate(Output);
	LastWeights.Reset();
	if (!FAnimWeight::IsRelevant(Alpha) || Parts.Num() == 0)
	{
		return;
	}
	FPoseContext Over(Output);
	EvaluateOverlay(Over);
	FPoseContext Base(Output);
	EvaluateBase(Base);
	const FBoneContainer& Bones = Output.Pose.GetBoneContainer();
	if (BonePart.Num() != Output.Pose.GetNumBones())
	{
		return;
	}

	TArray<float> W, A, S;
	for (const FAnimBuildLayerPart& Part : Parts)
	{
		W.Add(FMath::Clamp(CurveOr(Over.Curve, Part.WeightCurve, Part.DefaultWeight), 0.f, 1.f) * Alpha);
		A.Add(FMath::Clamp(CurveOr(Over.Curve, Part.AdditiveCurve, Part.DefaultAdditive), 0.f, 1.f));
		S.Add(Part.LocalSpaceCurve.IsNone() ? 0.f : FMath::Clamp(CurveOr(Over.Curve, Part.LocalSpaceCurve, Part.DefaultLocalSpace), 0.f, 1.f));
	}
	LastWeights.Append(W);

	const FCompactPose& Loc = Output.Pose;
	// locomotion delta from the base pose, in local space and in mesh-space rotation
	FCompactPose AddLocal(Loc);
	FAnimationRuntime::ConvertPoseToAdditive(AddLocal, Base.Pose);
	FCompactPose LocMesh(Loc);
	FAnimationRuntime::ConvertPoseToMeshRotation(LocMesh);
	FCompactPose BaseMesh(Base.Pose);
	FAnimationRuntime::ConvertPoseToMeshRotation(BaseMesh);
	FCompactPose AddMesh(LocMesh);
	FAnimationRuntime::ConvertPoseToAdditive(AddMesh, BaseMesh);
	FCompactPose OverMesh(Over.Pose);
	FAnimationRuntime::ConvertPoseToMeshRotation(OverMesh);

	// GASPALS' Pose Additive: the overlay base style against the neutral pose, crossfaded on a style change
	FPoseContext StyleAdd(Output);
	bool bStyle = EvaluateStyleAdditive(ShownStyle, StyleAdd);
	if (StyleSwitchAlpha < 1.f)
	{
		FPoseContext PrevAdd(Output);
		const bool bPrev = EvaluateStyleAdditive(PreviousStyle, PrevAdd);
		if (!bStyle)
		{
			StyleAdd.Pose.ResetToAdditiveIdentity();
		}
		if (!bPrev)
		{
			PrevAdd.Pose.ResetToAdditiveIdentity();
		}
		if (bStyle || bPrev)
		{
			for (const FCompactPoseBoneIndex B : StyleAdd.Pose.ForEachBoneIndex())
			{
				const FTransform Shown = StyleAdd.Pose[B];
				StyleAdd.Pose[B].Blend(PrevAdd.Pose[B], Shown, StyleSwitchAlpha);
			}
			bStyle = true;
		}
	}

	// every part in mesh-space rotation
	FCompactPose Result(LocMesh);
	for (const FCompactPoseBoneIndex B : Result.ForEachBoneIndex())
	{
		const int32 P = BonePart[B.GetInt()];
		if (P < 0 || !FAnimWeight::IsRelevant(W[P]))
		{
			continue;
		}
		FTransform Target = OverMesh[B];
		FTransform Delta = AddMesh[B];
		FTransform::BlendFromIdentityAndAccumulate(Target, Delta, ScalarRegister(A[P]));
		if (bStyle)
		{
			FTransform Style = StyleAdd.Pose[B];
			FTransform::BlendFromIdentityAndAccumulate(Target, Style, ScalarRegister(A[P]));
		}
		Result[B].Blend(LocMesh[B], Target, W[P]);
	}
	FAnimationRuntime::ConvertMeshRotationPoseToLocalSpace(Result);

	// local-space share (arms follow the torso), then fingers
	for (const FCompactPoseBoneIndex B : Result.ForEachBoneIndex())
	{
		const int32 P = BonePart[B.GetInt()];
		if (P >= 0 && FAnimWeight::IsRelevant(W[P]) && FAnimWeight::IsRelevant(S[P]))
		{
			FTransform Target = Over.Pose[B];
			FTransform Delta = AddLocal[B];
			FTransform::BlendFromIdentityAndAccumulate(Target, Delta, ScalarRegister(A[P]));
			FTransform LocalResult;
			LocalResult.Blend(Loc[B], Target, W[P]);
			const FTransform MeshResult = Result[B];
			Result[B].Blend(MeshResult, LocalResult, S[P]);
		}
		const int32 H = BoneHand[B.GetInt()];
		if (H >= 0)
		{
			const float HW = FMath::Clamp(CurveOr(Over.Curve, Hands[H].WeightCurve, Hands[H].DefaultWeight), 0.f, 1.f) * Alpha;
			if (FAnimWeight::IsRelevant(HW))
			{
				const FTransform Current = Result[B];
				Result[B].Blend(Current, Over.Pose[B], HW);
			}
		}
	}
	for (const FAnimBuildLayerHand& Hand : Hands)
	{
		LastWeights.Add(FMath::Clamp(CurveOr(Over.Curve, Hand.WeightCurve, Hand.DefaultWeight), 0.f, 1.f) * Alpha);
	}
	Output.Pose.CopyBonesFrom(Result);

	// lean: the additive blend space at LeanAmount, mesh-space additive (GASPALS' PreAimOffset)
	if (LeanBlendSpace && FAnimWeight::IsRelevant(LeanAlpha))
	{
		TArray<FBlendSampleData> Samples;
		int32 Triangle = INDEX_NONE;
		if (LeanBlendSpace->GetSamplesFromBlendInput(FVector(LeanAmount, 0.f, 0.f), Samples, Triangle, false))
		{
			FPoseContext Lean(Output, true);
			FAnimationPoseData LeanData(Lean);
			LeanBlendSpace->GetAnimationPose(Samples, FAnimExtractContext(0.0), LeanData);
			FAnimationPoseData OutputData(Output);
			FAnimationRuntime::AccumulateMeshSpaceRotationAdditiveToLocalPose(OutputData, LeanData, FMath::Clamp(LeanAlpha, 0.f, 1.f));
		}
	}

	// aim, then hand IK, in component space
	const float AimWeight = FMath::Clamp(CurveOr(Over.Curve, AimCurve, DefaultAimWeight), 0.f, 1.f) * Alpha;
	TArray<FCompactPoseBoneIndex> Aim;
	for (const FBoneReference& Bone : AimBones)
	{
		if (Bone.IsValidToEvaluate(Bones))
		{
			Aim.Add(Bone.GetCompactPoseIndex(Bones));
		}
	}
	const bool bAim = Aim.Num() > 0 && FAnimWeight::IsRelevant(AimWeight) && (!FMath::IsNearlyZero(AimYaw) || !FMath::IsNearlyZero(AimPitch));
	TArray<float> IKWeights;
	for (const FAnimBuildHandIK& IK : HandIK)
	{
		IKWeights.Add(FMath::Clamp(CurveOr(Over.Curve, IK.WeightCurve, IK.DefaultWeight), 0.f, 1.f) * Alpha * FMath::Clamp(HandIKAlpha, 0.f, 1.f));
	}
	LastWeights.Append(IKWeights);
	const bool bIK = IKWeights.ContainsByPredicate([](float X) { return FAnimWeight::IsRelevant(X); });
	if (!bAim && !bIK)
	{
		return;
	}
	FCSPose<FCompactPose> CS;
	CS.InitPose(Output.Pose);
	if (bAim)
	{
		const FVector Up = UpAxis.GetSafeNormal();
		const FVector Right = FVector::CrossProduct(ForwardAxis.GetSafeNormal(), Up);
		const float N = Aim.Num();
		// With an aim sweep the sweep carries the pitch (GASPALS layers the arms out of its AimOffset, so the weapon's
		// pitch is the sweep's alone). Spread over the spine as well, a 40 deg view pitched the hand line 49 deg where
		// the sweep asset has 27, and the spine 29 deg more than level where it has 6-8 (hand test 2026-11-15).
		const float SweepPitch = (AimSweep || AimSweepCrouch) ? FMath::Clamp(AimSweepAlpha, 0.f, 1.f) : 0.f;
		const FQuat Step = FQuat(Up, FMath::DegreesToRadians(AimYaw * AimWeight / N)) *
		                   FQuat(Right, FMath::DegreesToRadians(AimPitch * (1.f - SweepPitch) * AimWeight / N));
		for (const FCompactPoseBoneIndex B : Aim)
		{
			FTransform T = CS.GetComponentSpaceTransform(B);
			T.SetRotation(Step * T.GetRotation());
			const FBoneTransform One(B, T);
			CS.SafeSetCSBoneTransforms(MakeArrayView(&One, 1));
		}
	}
	if (bIK)
	{
		FCSPose<FCompactPose> OverCS;
		OverCS.InitPose(Over.Pose);
		for (int32 I = 0; I < HandIK.Num(); ++I)
		{
			const FAnimBuildHandIK& IK = HandIK[I];
			if (!FAnimWeight::IsRelevant(IKWeights[I]) || !IK.UpperArm.IsValidToEvaluate(Bones) || !IK.LowerArm.IsValidToEvaluate(Bones) ||
			    !IK.Hand.IsValidToEvaluate(Bones) || !IK.MainHand.IsValidToEvaluate(Bones))
			{
				continue;
			}
			const FCompactPoseBoneIndex U = IK.UpperArm.GetCompactPoseIndex(Bones), L = IK.LowerArm.GetCompactPoseIndex(Bones),
			                            E = IK.Hand.GetCompactPoseIndex(Bones), M = IK.MainHand.GetCompactPoseIndex(Bones);
			// where the overlay holds this hand relative to the main hand, put on the main hand's final transform
			const FTransform Relative = OverCS.GetComponentSpaceTransform(E).GetRelativeTransform(OverCS.GetComponentSpaceTransform(M));
			const FTransform Target = Relative * CS.GetComponentSpaceTransform(M);
			FTransform Root = CS.GetComponentSpaceTransform(U), Joint = CS.GetComponentSpaceTransform(L), End = CS.GetComponentSpaceTransform(E);
			const FVector Pole = Joint.GetLocation();
			AnimationCore::SolveTwoBoneIK(Root, Joint, End, Pole, Target.GetLocation(), false, 1.0, 1.0);
			End.SetRotation(Target.GetRotation());
			TArray<FBoneTransform> Out = {FBoneTransform(U, Root), FBoneTransform(L, Joint), FBoneTransform(E, End)};
			Out.Sort(FCompareBoneTransformIndex());
			CS.LocalBlendCSBoneTransforms(Out, IKWeights[I]);
		}
	}
	FCSPose<FCompactPose>::ConvertComponentPosesToLocalPoses(MoveTemp(CS), Output.Pose);
}

void FAnimNode_AnimBuildLayering::GatherDebugData(FNodeDebugData& DebugData)
{
	FString Line = DebugData.GetNodeName(this);
	for (int32 P = 0; P < Parts.Num() && P < LastWeights.Num(); ++P)
	{
		Line += FString::Printf(TEXT(" %s=%.2f"), *Parts[P].Name.ToString(), LastWeights[P]);
	}
	Line += FString::Printf(TEXT(" Move=%.2f Crouch=%.2f"), MoveAlpha, CrouchAlpha);
	DebugData.AddDebugItem(Line);
	Locomotion.GatherDebugData(DebugData.BranchFlow(1.f));
	Overlay.GatherDebugData(DebugData.BranchFlow(Alpha));
	BasePose.GatherDebugData(DebugData.BranchFlow(Alpha));
}
