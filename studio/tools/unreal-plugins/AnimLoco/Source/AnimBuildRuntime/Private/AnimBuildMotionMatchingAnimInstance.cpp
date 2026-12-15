#include "AnimBuildMotionMatchingAnimInstance.h"

#include "Animation/AnimClassInterface.h"
#include "AnimBuildActions.h"
#include "AnimBuildCharacter.h"
#include "AnimNode_AnimBuildLayering.h"
#include "BoneControllers/AnimNode_OffsetRootBone.h"
#include "BoneControllers/AnimNode_OrientationWarping.h"
#include "BoneControllers/AnimNode_StrideWarping.h"
#include "Chooser.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/SkinnedAsset.h"
#include "ChooserFunctionLibrary.h"
#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/Pawn.h"
#include "Modules/ModuleManager.h"
#include "PoseSearch/AnimNode_MotionMatching.h"
#include "PoseSearch/AnimNode_PoseSearchHistoryCollector.h"
#include "PoseSearch/PoseSearchDatabase.h"

IMPLEMENT_MODULE(FDefaultModuleImpl, AnimBuildRuntime)

namespace
{
// Folded node properties marked always dynamic live in the instance's mutable data, not in the node struct; the
// node's own accessor for them is protected. Returns nullptr while the property is still folded into class data.
struct FOffsetRootAccess : FAnimNode_OffsetRootBone
{
	template <typename T>
	static T* Get(FAnimNode_OffsetRootBone* Node, FName Name, UObject* Instance)
	{
		const UE::Anim::FNodeDataId Id(Name, Node, FAnimNode_OffsetRootBone::StaticStruct());
		return Id.IsValid() ? static_cast<FOffsetRootAccess*>(Node)->GetInstanceDataPtr<T>(Id, Instance) : nullptr;
	}
};
}

UAnimBuildMotionMatchingAnimInstance::UAnimBuildMotionMatchingAnimInstance()
{
	// GASP's TrajectoryGenerationData_Idle / _Moving (ABP_SandboxCharacter defaults, read 2026-11-18)
	TrajectoryDataIdle.RotateTowardsMovementSpeed = 0.f;
	TrajectoryDataIdle.MaxControllerYawRate = 100.f;
	TrajectoryDataMoving.RotateTowardsMovementSpeed = 0.f;
	TrajectoryDataMoving.MaxControllerYawRate = 0.f;
}

void UAnimBuildMotionMatchingAnimInstance::NativeUpdateAnimation(float DeltaSeconds)
{
	Super::NativeUpdateAnimation(DeltaSeconds);

	const APawn* Pawn = TryGetPawnOwner();
	if (!Pawn)
	{
		return;
	}
	const FVector Velocity = Pawn->GetVelocity();
	Speed2D = Velocity.Size2D();
	if (Speed2D > 1.f)
	{
		LastNonZeroVelocity = FVector(Velocity.X, Velocity.Y, 0.f);
	}
	if (const USkeletalMeshComponent* FacingMesh = GetSkelMeshComponent())
	{
		DesiredFacing = FacingMesh->GetComponentQuat();
	}
	FVector Acceleration = FVector::ZeroVector;
	float MaxSpeed = 0.f;
	bool bOnGround = true;
	bool bFalling = false;
	bool bOrientsToMovement = false;
	if (const UCharacterMovementComponent* Movement = Cast<UCharacterMovementComponent>(Pawn->GetMovementComponent()))
	{
		bOrientsToMovement = Movement->bOrientRotationToMovement;
		Acceleration = Movement->GetCurrentAcceleration();
		MaxSpeed = Movement->GetMaxSpeed();
		bOnGround = Movement->IsMovingOnGround();
		bFalling = Movement->IsFalling();
	}
	// L5 jump state (GASP: MovementMode InAir, JustLanded_Light / _Heavy)
	if (bIsInAir && !bFalling)
	{
		TimeSinceLanded = 0.f;
		bJustLandedHeavy = -LastFallSpeed >= HeavyLandSpeed;
	}
	else
	{
		TimeSinceLanded += DeltaSeconds;
	}
	bIsInAir = bFalling;
	if (bIsInAir)
	{
		LastFallSpeed = Velocity.Z;
	}
	const bool bLanded = !bIsInAir && TimeSinceLanded < LandHoldTime;
	bJustLandedHeavy = bLanded && bJustLandedHeavy;
	bJustLandedLight = bLanded && !bJustLandedHeavy;
	const uint8 AirState = bIsInAir ? 1 : (bLanded ? 2 : 0);
	// actions (AnimBuildActions.h): the phases are evaluated now, against the movement this update sees
	UAnimBuildActionComponent* Actions = Pawn->FindComponentByClass<UAnimBuildActionComponent>();
	const bool bSpecActions = Actions && Actions->ActionSet;
	bool bPhaseInterrupt = false;
	if (bSpecActions)
	{
		Actions->EvaluatePhases(DeltaSeconds);
		bPhaseInterrupt = Actions->ConsumeInterrupt();
		ActionPhase = static_cast<float>(Actions->ActiveChooserId);
		ActionName = Actions->ActiveAction;
		ActionPhaseName = Actions->ActivePhase;
	}
	else
	{
		ActionPhase = 0.f;
		ActionName = NAME_None;
		ActionPhaseName = NAME_None;
	}
	const bool bOverlayAllowed = !bSpecActions || Actions->OverlayAllowed();
	ActionOverlayAlpha = FMath::FInterpConstantTo(ActionOverlayAlpha, bOverlayAllowed ? 1.f : 0.f, DeltaSeconds, bOverlayAllowed ? 1.f / 0.25f : 1.f / 0.15f);
	// taking off and touching down change what the pose must become: search now instead of finishing the clip. Not
	// when the landed hold ends: the landing clip plays out (DoNotInterrupt keeps a continuing pose whose database
	// left the set); cutting it there snapped the pelvis ~25 cm back in 40 ms.
	const bool bTakeOff = AirState == 1 && LastAirState != 1;
	const bool bTouchDown = AirState == 2 && LastAirState == 1;
	LastAirState = AirState;
	const FVector Accel2D(Acceleration.X, Acceleration.Y, 0.f);
	bIsMoving = !Accel2D.IsNearlyZero();
	const float CosAngle = (Speed2D > 1.f && bIsMoving)
		? FVector::DotProduct(FVector(Velocity.X, Velocity.Y, 0.f).GetSafeNormal(), Accel2D.GetSafeNormal()) : 1.f;
	// A reversal brakes the velocity through zero in ~0.1 s, too short a window for the search to reach a pivot (a
	// 180-degree turn was made of seven walk loops while the capsule spun, 2026-11-07). A character turning toward its
	// movement still faces the old way for as long as its rotation rate needs: that is the pivot too.
	const float CosPivot = FMath::Cos(FMath::DegreesToRadians(bOrientsToMovement ? TurnToMovementPivotAngle : PivotAngle));
	const FVector Facing = Pawn->GetActorForwardVector().GetSafeNormal2D();
	const bool bFacingReversed = bOrientsToMovement && bIsMoving && FVector::DotProduct(Facing, Accel2D.GetSafeNormal()) < CosPivot;
	const bool bPivotNow = bIsMoving && ((Speed2D > 50.f && CosAngle < CosPivot) || bFacingReversed);
	TimeSincePivot = bPivotNow ? 0.f : TimeSincePivot + DeltaSeconds;
	// Turning to the movement the capsule turns at once and Offset Root Bone keeps the mesh where it was: GASPALS
	// offers its Pivots database alone until the mesh has come round (recorded 2026-11-18: a 90 deg run turn kept
	// Stand_Run_Pivots for 2 s). The root bone's component-space yaw is that remaining offset (last evaluated pose).
	MeshRootYawOffset = 0.f;
	if (const USkeletalMeshComponent* Mesh = GetSkelMeshComponent(); Mesh && Mesh->GetNumBones() > 0)
	{
		// against the reference pose's root (a skeleton's root need not rest at identity)
		const FQuat RefRoot = Mesh->GetSkinnedAsset() ? Mesh->GetSkinnedAsset()->GetRefSkeleton().GetRefBonePose()[0].GetRotation() : FQuat::Identity;
		MeshRootYawOffset = FRotator(RefRoot.Inverse() * Mesh->GetBoneTransform(0, FTransform::Identity).GetRotation()).Yaw;
	}
	const bool bMeshTurning = bOrientsToMovement && FMath::Abs(MeshRootYawOffset) > PivotRootYawThreshold;
	bIsPivoting = bIsMoving && (TimeSincePivot < PivotHoldTime || bMeshTurning);
	if (!bIsPivoting)
	{
		PivotEntrySpeed = Speed2D;
	}
	ChooserSpeed = bIsPivoting ? FMath::Max(Speed2D, PivotEntrySpeed) : Speed2D;
	bIsStarting = bIsMoving && !bIsPivoting && CosAngle > 0.f && MaxSpeed > 0.f && Speed2D < StartSpeedRatio * MaxSpeed;
	const ACharacter* Character = Cast<ACharacter>(Pawn);
	const AAnimBuildCharacter* StateCharacter = Cast<AAnimBuildCharacter>(Pawn);
	const int32 InputGait = StateCharacter ? StateCharacter->GetGait() : 0;
	bGaitWalk = InputGait == 0;
	bGaitRun = InputGait == 1;
	bGaitSprint = InputGait == 2;
	if (bGaspStates && DeltaSeconds > 0.f)
	{
		// GASP's Update_Trajectory: history 30 (sampled at the history default), 15 predictions every 0.1 s
		FTransformTrajectory Generated;
		UPoseSearchTrajectoryLibrary::PoseSearchGenerateTransformTrajectory(this, Speed2D > 0.f ? TrajectoryDataMoving : TrajectoryDataIdle,
			DeltaSeconds, GaspTrajectory, DesiredControllerYawLastUpdate, Generated, -1.f, 30, 0.1f, 15);
		GaspTrajectory = Generated;
		UPoseSearchTrajectoryLibrary::GetTransformTrajectoryVelocity(GaspTrajectory, 0.4f, 0.5f, TrjFutureVelocity, false);
		// GASP's Get_DesiredFacing: the trajectory's facing 0.5 s ahead (the steering target)
		FTransformTrajectorySample FacingSample;
		UPoseSearchTrajectoryLibrary::GetTransformTrajectorySampleAtTime(GaspTrajectory, 0.5f, FacingSample, false);
		DesiredFacing = FacingSample.Facing;
		const FVector Velocity2D(Velocity.X, Velocity.Y, 0.f);
		// IsMoving: Trj_FutureVelocity != 0 (tolerance 10) and the input acceleration != 0
		bIsMoving = !TrjFutureVelocity.Equals(FVector::ZeroVector, 10.f) && !Acceleration.Equals(FVector::ZeroVector, 1.e-4f);
		// IsStarting: moving, future speed >= speed + 100, and not in a Pivots clip (its second half looks like a start)
		bIsStarting = bIsMoving && TrjFutureVelocity.Size2D() >= Speed2D + 100.f && !bPivotClipPlaying;
		// IsPivoting (MM branch): moving and |Get_TrajectoryTurnAngle| >= 45 (OrientToMovement) / 30 (Strafe)
		const float TurnAngle = FMath::Abs(FRotator::NormalizeAxis(TrjFutureVelocity.Rotation().Yaw - Velocity2D.Rotation().Yaw));
		bIsPivoting = bIsMoving && TurnAngle >= (bOrientsToMovement ? 45.f : 30.f);
		ChooserSpeed = Speed2D;
	}
	// GASPALS' base pose state: E_Stance x E_MovementState, moving as GASP's IsMoving
	bIsCrouched = Character && Character->bIsCrouched;
	BaseState = (bIsCrouched ? 2 : 0) + (bIsMoving ? 1 : 0);
	// GASP's ShouldTurnInPlace (|FutureFacingDelta| >= 50 and Speed2D < 50), with the facing this character turns to
	float FacingDelta = 0.f;
	const UCharacterMovementComponent* TurnMovement = Character ? Character->GetCharacterMovement() : nullptr;
	if (const AAnimBuildCharacter* BuildCharacter = Cast<AAnimBuildCharacter>(Pawn); BuildCharacter && BuildCharacter->bRotatingInPlace)
	{
		FacingDelta = 180.f;
	}
	else if (TurnMovement && TurnMovement->bUseControllerDesiredRotation && Pawn->GetController())
	{
		FacingDelta = FRotator::NormalizeAxis(Pawn->GetController()->GetControlRotation().Yaw - Pawn->GetActorRotation().Yaw);
	}
	bShouldTurnInPlace = Speed2D < TurnInPlaceMaxSpeed && FMath::Abs(FacingDelta) >= TurnInPlaceAngle;
	if (bGaspStates)
	{
		// GASP's ShouldTurnInPlace: the root (mesh) 50 deg off the capsule, while aiming or on the frame movement stops
		// GASP turns in place on its aiming condition; strafing here (the view turns the capsule) counts as aiming,
		// so a mouse turn standing plays the turn-in-place clips as GASPALS' aimed turn does (hand test 2026-11-19:
		// the mesh was steered round procedurally, "monotonous")
		const bool bFacesView = !bOrientsToMovement;
		bShouldTurnInPlace = FMath::Abs(MeshRootYawOffset) >= 50.f && (bAim || bFacesView || (!bIsMoving && bWasMoving));
	}
	// GASP's Get_MMInterruptMode: the movement mode changed, or on the ground the movement state, the gait or the
	// stance changed.
	// Under DoNotInterrupt a clip outside the offered databases still competes as the continuing pose: letting go of
	// a sprint left Sprint_Loop_F looping on the spot with the capsule stopped and Idles offered (2026-11-09)
	const AAnimBuildCharacter* GaitCharacter = Cast<AAnimBuildCharacter>(Pawn);
	const int32 Gait = GaitCharacter ? GaitCharacter->GetGait() : 0;
	// the stance too (GASP's Stance != StanceLastFrame): crouching at a standstill kept the standing idle as the
	// continuing pose with Crouch_Idles offered, until the character moved (hand test 2026-11-15)
	const bool bGroundStateChange = !bIsInAir && (bIsMoving != bWasMoving || Gait != LastGait || bIsCrouched != bWasCrouched);
	bWasCrouched = bIsCrouched;
	bWasMoving = bIsMoving;
	LastGait = Gait;
	// a pivot starting changes the databases to the Pivots alone: drop the playing loop then, or it carried on as the
	// continuing pose for 1.4 s of a 90 deg turn while GASPALS was deep in its turn clip (recorded 2026-11-18). GASP
	// interrupts on its MovementDirection changing, which a turn does
	const bool bPivotStart = bIsPivoting && !bWasPivoting;
	bWasPivoting = bIsPivoting;
	if (bPivotStart)
	{
		TimeSincePivotStart = 0.f;
	}
	else
	{
		TimeSincePivotStart += DeltaSeconds;
	}
	// with actions, the take-off / touch-down interrupts are the jump's phase rules (interrupt on entering a phase)
	const bool bActionInterrupt = bSpecActions ? bPhaseInterrupt : (bTakeOff || bTouchDown);
	const EPoseSearchInterruptMode InterruptMode = (bActionInterrupt || bGroundStateChange || (bPivotStart && bInterruptOnPivotStart && !bGaspStates))
		? EPoseSearchInterruptMode::InterruptOnDatabaseChange : EPoseSearchInterruptMode::DoNotInterrupt;
	// GASP's CalculateRelativeAccelerationAmount / Get_LeanAmount
	if (DeltaSeconds > 0.f)
	{
		const FVector VelocityAcceleration = (Velocity - LastVelocity) / DeltaSeconds;
		float Max = 0.f;
		if (const UCharacterMovementComponent* LeanMovement = Cast<UCharacterMovementComponent>(Pawn->GetMovementComponent()))
		{
			Max = FVector::DotProduct(Acceleration, Velocity) > 0.f ? LeanMovement->GetMaxAcceleration() : LeanMovement->GetMaxBrakingDeceleration();
		}
		const FVector Relative = Max > 0.f
			? Pawn->GetActorRotation().UnrotateVector(VelocityAcceleration.GetClampedToMaxSize(Max) / Max) : FVector::ZeroVector;
		const float LeanTarget = bIsInAir ? 0.f : Relative.Y * FMath::GetMappedRangeValueClamped(FVector2f(200.f, 500.f), FVector2f(0.5f, 1.f), Speed2D);
		// the blend space player eases its sample weights at the asset's TargetWeightInterpolationSpeedPerSec (2.0 on
		// BS1D_Additive_Lean_Run); sampled directly, the lean jumped to 0.48 in one frame at a 90 deg turn (2026-11-14)
		LeanAmount = FMath::FInterpConstantTo(LeanAmount, FMath::Clamp(LeanTarget, -1.f, 1.f), DeltaSeconds, LeanWeightSpeed);
		LeanAlpha = FMath::FInterpConstantTo(LeanAlpha, bIsMoving && !bIsInAir ? 1.f : 0.f, DeltaSeconds, 1.f / 0.2f);
	}
	LastVelocity = Velocity;
	AimSweepAlpha = FMath::FInterpConstantTo(AimSweepAlpha, bOverlayAiming ? 1.f : 0.f, DeltaSeconds, bOverlayAiming ? 1.f / 0.2f : 1.f / 0.5f);
	const bool bHandIKOff = bIsInAir || IsAnyMontagePlaying();
	HandIKAlpha = FMath::FInterpConstantTo(HandIKAlpha, bHandIKOff ? 0.f : 1.f, DeltaSeconds, bHandIKOff ? 1.f / 0.1f : 1.f / 0.2f);

	// ALS aiming values: view rotation relative to the actor, smoothed (the controller's view, as ALS' ViewState; the
	// camera cache GetBaseAimRotation reads is a frame old). Set straight from the view, pressing aim with
	// the camera 90 degrees off the body twisted the spine 90 degrees in one frame, and mouse steps came through as
	// jerks (2026-11-08)
	float TargetYaw = 0.f, TargetPitch = 0.f;
	if (bAim)
	{
		const FRotator Delta = (Pawn->GetViewRotation() - Pawn->GetActorRotation()).GetNormalized();
		// against the mesh, not the capsule: Offset Root Bone may hold the mesh off the capsule (strafing on the move)
		TargetYaw = FMath::Clamp(FRotator::NormalizeAxis(Delta.Yaw - MeshRootYawOffset), -MaxAimYaw, MaxAimYaw);
		TargetPitch = FMath::Clamp(Delta.Pitch, -MaxAimPitch, MaxAimPitch);
	}
	AimYaw = FMath::FInterpTo(AimYaw, TargetYaw, DeltaSeconds, AimInterpSpeed);
	AimPitch = FMath::FInterpTo(AimPitch, TargetPitch, DeltaSeconds, AimInterpSpeed);

	const IAnimClassInterface* AnimClass = IAnimClassInterface::GetFromClass(GetClass());
	// Warping nodes in Graph mode compare the clip's root motion with the real movement: feed them the real one
	// (stride: speed; orientation: direction).
	// Game thread, before the worker-thread update, as below.
	if (AnimClass)
	{
		for (const FStructProperty* Property : AnimClass->GetAnimNodeProperties())
		{
			if (Property->Struct->IsChildOf(FAnimNode_StrideWarping::StaticStruct()))
			{
				Property->ContainerPtrToValuePtr<FAnimNode_StrideWarping>(this)->LocomotionSpeed = Speed2D;
			}
			else if (Property->Struct->IsChildOf(FAnimNode_OrientationWarping::StaticStruct()))
			{
				// Graph mode: the node turns the lower body from the clip's root-motion direction to this one
				Property->ContainerPtrToValuePtr<FAnimNode_OrientationWarping>(this)->LocomotionDirection = FVector(Velocity.X, Velocity.Y, 0.f);
			}
			else if (Property->Struct->IsChildOf(FAnimNode_AnimBuildLayering::StaticStruct()))
			{
				FAnimNode_AnimBuildLayering* Node = Property->ContainerPtrToValuePtr<FAnimNode_AnimBuildLayering>(this);
				if (OverlayPose)
				{
					Node->OverlaySequence = OverlayPose;
					Node->OverlayTime = OverlayPoseTime;
					Node->OverlayIdleSequence = OverlayPoseIdle;
					Node->OverlayIdleTime = OverlayPoseIdleTime;
					Node->OverlayCrouchSequence = OverlayPoseCrouch;
					Node->OverlayCrouchIdleSequence = OverlayPoseCrouchIdle;
					if (OverlayBlendTime > 0.f)
					{
						Node->OverlayBlendTime = OverlayBlendTime;
					}
				}
				Node->BaseIndex = BaseState;
				Node->HandIKAlpha = HandIKAlpha;
				Node->AimSweep = OverlayAimSweep;
				Node->AimSweepCrouch = OverlayAimSweepCrouch;
				Node->AimSweepAlpha = AimSweepAlpha;
				Node->StylePoses.SetNum(OverlayStylePoses.Num());
				for (int32 I = 0; I < OverlayStylePoses.Num(); ++I)
				{
					Node->StylePoses[I].Sequence = OverlayStylePoses[I];
					Node->StylePoses[I].Time = 0.f;
				}
				Node->LeanAmount = LeanAmount;
				Node->LeanAlpha = LeanAlpha;
				Node->Alpha = OverlayAlpha * ActionOverlayAlpha;
				Node->AimYaw = AimYaw;
				Node->AimPitch = AimPitch;
			}
			else if (Property->Struct->IsChildOf(FAnimNode_PoseSearchHistoryCollector::StaticStruct()) && bGaspStates)
			{
				// GASP feeds the Pose History its own trajectory (bGenerateTrajectory off on the node)
				Property->ContainerPtrToValuePtr<FAnimNode_PoseSearchHistoryCollector>(this)->TransformTrajectory = GaspTrajectory;
			}
			else if (Property->Struct->IsChildOf(FAnimNode_OffsetRootBone::StaticStruct()))
			{
				// GASP: moving on ground the root trails the capsule (Interpolate, catch-up clamped to half its
				// speed); idle or in air it is released back to the capsule
				FAnimNode_OffsetRootBone* Node = Property->ContainerPtrToValuePtr<FAnimNode_OffsetRootBone>(this);
				// a montage (attack, action) owns the displacement: release root offsets back to the capsule
				const bool bMontage = IsAnyMontagePlaying();
				const bool bTrail = bIsMoving && bOnGround && !bMontage;
				if (EOffsetRootBoneMode* Mode = FOffsetRootAccess::Get<EOffsetRootBoneMode>(Node, GET_MEMBER_NAME_CHECKED(FAnimNode_OffsetRootBone, TranslationMode), this))
				{
					*Mode = bTrail ? EOffsetRootBoneMode::Interpolate : EOffsetRootBoneMode::Release;
				}
				if (EOffsetRootBoneMode* Mode = FOffsetRootAccess::Get<EOffsetRootBoneMode>(Node, GET_MEMBER_NAME_CHECKED(FAnimNode_OffsetRootBone, RotationMode), this))
				{
					// GASP accumulates the clip's root rotation and steers it toward the desired facing (Steering nodes
					// inside its blend stack). Without that stage an accumulated offset never resolves: after an
					// instant capsule turn the mesh kept the old facing and the search ping-ponged between side and
					// back loops (hand test 2026-11-17). Accumulate while a pivot / turn clip drives the turn, else
					// interpolate the offset away (RotationHalfLife).
					// Facing the view (strafe, aim) the capsule already turns smoothly (the ALS rotation): Release keeps
					// the mesh on it. Interpolate there made the mesh trail a rotate-in-place by up to ~60 deg and the
					// aimed rifle with it (2026-11-17). Only the instant turn to the movement needs the offset.
					// Strafing on the move GASPALS turns its capsule to the view at once and its mesh follows over
					// ~0.2 s; with Release the mesh turned rigidly with every mouse step and the planted feet slid
					// (hand test 2026-11-18). Interpolate there; standing, the ALS rotate-in-place keeps Release.
					// GASP's Get_OffsetRootRotationMode: Accumulate on the ground (Release under a montage); its per-sample
					// Steering (AnimBuild Sample Driver, 2026-11-19) turns the clips toward the desired facing, which
					// resolves the offset. Bypass: bSampleSteering off restores the 11-18 switching.
					*Mode = bMontage ? EOffsetRootBoneMode::Release
						: bSampleSteering ? EOffsetRootBoneMode::Accumulate
						: (!bOrientsToMovement && !bIsMoving) ? EOffsetRootBoneMode::Release
						: !bOrientsToMovement ? EOffsetRootBoneMode::Interpolate
						: ((TimeSincePivot < PivotHoldTime || (bPivotClipPlaying && TimeSincePivotStart < TurnClipAccumulateTime)) && bIsMoving)
							? EOffsetRootBoneMode::Accumulate : EOffsetRootBoneMode::Interpolate;
				}
				if (float* Halflife = FOffsetRootAccess::Get<float>(Node, GET_MEMBER_NAME_CHECKED(FAnimNode_OffsetRootBone, TranslationHalflife), this))
				{
					// GASP's node keeps 0.2 in every state (no clamp to the translation velocity)
					*Halflife = bGaspStates ? 0.2f : bIsMoving ? OffsetRootMovingHalflife : OffsetRootIdleHalflife;
				}
				if (bool* Clamp = FOffsetRootAccess::Get<bool>(Node, GET_MEMBER_NAME_CHECKED(FAnimNode_OffsetRootBone, bClampToTranslationVelocity), this))
				{
					*Clamp = bIsMoving && !bGaspStates;
				}
			}
		}
	}

	if (!DatabaseChooser)
	{
		return;
	}
	TArray<UPoseSearchDatabase*> Databases;
	for (UObject* Result : UChooserFunctionLibrary::EvaluateChooserMulti(this, DatabaseChooser, UPoseSearchDatabase::StaticClass()))
	{
		if (UPoseSearchDatabase* Database = Cast<UPoseSearchDatabase>(Result))
		{
			Databases.Add(Database);
		}
	}
	ChosenDatabases = FString::JoinBy(Databases, TEXT(","), [](const UPoseSearchDatabase* D) { return D->GetName(); });
	if (Databases.IsEmpty())
	{
		return;
	}
	// Runs on the game thread before the worker-thread graph update, so the nodes are not being evaluated now.
	if (AnimClass)
	{
		for (const FStructProperty* Property : AnimClass->GetAnimNodeProperties())
		{
			if (Property->Struct->IsChildOf(FAnimNode_MotionMatching::StaticStruct()))
			{
				FAnimNode_MotionMatching* Node = Property->ContainerPtrToValuePtr<FAnimNode_MotionMatching>(this);
				// the previous update's pick: the search for this update runs after
				const FPoseSearchBlueprintResult& Picked = Node->GetMotionMatchingState().SearchResult;
				PlayingAnim = Picked.SelectedAnim ? Picked.SelectedAnim->GetName() : FString();
				PlayingAnimTime = Picked.SelectedTime;
				Node->SetDatabasesToSearch(Databases, InterruptMode);
				// GASP's Get_MMBlendTime: a landing blends in fast, a jump's rise faster still, the rest 0.5 s
				// with actions, the active phase's blend rules (the jump's: 0.15 rising, 0.5 falling, 0.2 landed)
				const float PhaseBlend = bSpecActions ? Actions->PhaseBlendTime() : -1.f;
				const float Blend = bSpecActions ? (PhaseBlend >= 0.f ? PhaseBlend : GroundBlendTime)
					: bIsInAir ? (Pawn->GetVelocity().Z > JumpBlendRiseSpeed ? JumpBlendTime : GroundBlendTime)
					: ((bJustLandedLight || bJustLandedHeavy) ? LandBlendTime : GroundBlendTime);
				// BlendTime is private and not folded: written through reflection, as bShouldSearch below
				static const FFloatProperty* BlendTimeProperty = FindFProperty<FFloatProperty>(FAnimNode_MotionMatching::StaticStruct(), TEXT("BlendTime"));
				if (Blend > 0.f && BlendTimeProperty)
				{
					BlendTimeProperty->SetPropertyValue_InContainer(Node, Blend);
				}
				// Through a pivot the capsule turns at its rotation rate (GASP's turns at once), so the query, in the
				// actor's frame, changes every frame and the search hops between the turn clips: a run reversal
				// played five of them in 0.4 s (hand test 2026-11-15). Once a clip of a Pivots database plays, it
				// plays on (the node still searches when the continuing pose becomes invalid).
				// a pivot / turn clip plays its turn out: Offset Root Bone keeps accumulating its root rotation until
				// it ends (the pivot window closed mid-clip and the rest of the turn was swung off in 0.1 s, 2026-11-17)
				bPivotClipPlaying = Picked.SelectedDatabase && Picked.SelectedDatabase->GetName().Contains(TEXT("Pivots"));
				bTurnInPlaceClipPlaying = Picked.SelectedDatabase && Picked.SelectedDatabase->GetName().Contains(TEXT("TurnInPlace"));
				const bool bHoldPivot = bHoldPivotSelection && bIsPivoting && bPivotClipPlaying && !bGaspStates;
				// bShouldSearch is private and not a folded property: written through reflection
				static const FBoolProperty* ShouldSearch = FindFProperty<FBoolProperty>(FAnimNode_MotionMatching::StaticStruct(), TEXT("bShouldSearch"));
				if (ShouldSearch)
				{
					ShouldSearch->SetPropertyValue_InContainer(Node, !bHoldPivot);
				}
			}
		}
	}
}
