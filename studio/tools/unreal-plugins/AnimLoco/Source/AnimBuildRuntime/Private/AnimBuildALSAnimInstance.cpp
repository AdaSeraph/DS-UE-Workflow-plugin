#include "AnimBuildALSAnimInstance.h"

#include "AnimBuildALSCharacter.h"
#include "Components/CapsuleComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/World.h"
#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"

namespace AnimBuildALSAnim
{
const FName NAME_Enable_FootIK_L(TEXT("Enable_FootIK_L"));
const FName NAME_Enable_FootIK_R(TEXT("Enable_FootIK_R"));
const FName NAME_FootLock_L(TEXT("FootLock_L"));
const FName NAME_FootLock_R(TEXT("FootLock_R"));
const FName NAME_RotationAmount(TEXT("RotationAmount"));
const FName NAME_Enable_Transition(TEXT("Enable_Transition"));
const FName NAME_Layering_Spine(TEXT("Layering_Spine"));
const FName NAME_Layering_Head(TEXT("Layering_Head"));
const FName NAME_Layering_Arm_L(TEXT("Layering_Arm_L"));
const FName NAME_Layering_Arm_R(TEXT("Layering_Arm_R"));
}
using namespace AnimBuildALSAnim;

namespace AnimBuildALSAnim
{
// samples spaced Step apart from X0; linear between, clamped at the ends
float SampleKeys(const TArray<float>& Keys, float X0, float Step, float X)
{
	if (Keys.IsEmpty())
	{
		return 0.f;
	}
	const float I = FMath::Clamp((X - X0) / Step, 0.f, static_cast<float>(Keys.Num() - 1));
	const int32 A = FMath::Min(FMath::FloorToInt(I), Keys.Num() - 1);
	const int32 B = FMath::Min(A + 1, Keys.Num() - 1);
	return FMath::Lerp(Keys[A], Keys[B], I - A);
}
}

float UAnimBuildALSAnimInstance::CurveOr(FName Name, float Default) const
{
	float Value = 0.f;
	return GetCurveValue(Name, Value) ? Value : Default;
}

void UAnimBuildALSAnimInstance::NativeInitializeAnimation()
{
	Super::NativeInitializeAnimation();
	Character = Cast<ACharacter>(TryGetPawnOwner());
	ALSCharacter = Cast<AAnimBuildALSCharacter>(Character);
	if (Character)
	{
		SmoothedAimingRotation = ALSCharacter ? ALSCharacter->GetAimingRotation() : Character->GetControlRotation();
		LastActorRotation = Character->GetActorRotation();
	}
}

void UAnimBuildALSAnimInstance::NativeUpdateAnimation(float DeltaSeconds)
{
	Super::NativeUpdateAnimation(DeltaSeconds);
	if (!Character)
	{
		Character = Cast<ACharacter>(TryGetPawnOwner());
		ALSCharacter = Cast<AAnimBuildALSCharacter>(Character);
	}
	if (!Character || DeltaSeconds <= 0.f)
	{
		return;
	}
	const UCharacterMovementComponent* Movement = Character->GetCharacterMovement();
	const FVector Velocity = Character->GetVelocity();
	// ALS's Acceleration is the velocity's change (AALSBaseCharacter::CalculateAcceleration), not the input
	// acceleration: that stays at full value while a key is held and leaned the body forward for good
	const FVector Acceleration = bHasPreviousVelocity ? (Velocity - PreviousVelocity) / DeltaSeconds : FVector::ZeroVector;
	PreviousVelocity = Velocity;
	bHasPreviousVelocity = true;
	const FRotator ActorRotation = Character->GetActorRotation();
	const FRotator AimingRotation = ALSCharacter ? ALSCharacter->GetAimingRotation() : Character->GetControlRotation();
	if (ALSCharacter)
	{
		OverlayIndex = ALSCharacter->OverlayIndex;  // replicated on the character
	}
	const bool bHasInput = Movement && !Movement->GetCurrentAcceleration().IsNearlyZero();
	const bool bLooking = ALSCharacter && ALSCharacter->RotationMode == EAnimBuildRotationMode::LookingDirection;
	const bool bAiming = ALSCharacter && ALSCharacter->RotationMode == EAnimBuildRotationMode::Aiming;
	const float AimYawRate = ALSCharacter ? ALSCharacter->AimYawRate : 0.f;

	const EAnimBuildAction Action = ALSCharacter ? ALSCharacter->Action : EAnimBuildAction::None;
	const bool bRagdoll = Action == EAnimBuildAction::Ragdoll;
	const bool bMantling = Action == EAnimBuildAction::Mantle;
	// ALS Ragdoll State: In Ragdoll (the flail, as fast as the ragdoll moves) -> Blend Out Pose (the pose snapshot the
	// character saved as the ragdoll ended, fading into the get-up)
	RagdollFlailAlpha = bRagdoll ? 1.f : 0.f;
	FlailRate = ALSCharacter ? FMath::GetMappedRangeValueClamped(FVector2f(0.f, 1000.f), FVector2f(0.f, 1.f), ALSCharacter->RagdollVelocity.Size()) : 0.f;
	RagdollBlend = bRagdoll ? 1.f : FMath::Max(0.f, RagdollBlend - DeltaSeconds / FMath::Max(RagdollBlendOutTime, 0.01f));

	Speed = Velocity.Size2D();
	bIsInAir = Movement && Movement->IsFalling();
	bIsGrounded = !bIsInAir;
	bIsCrouching = Character->bIsCrouched;
	// ALS ShouldMoveCheck
	bShouldMove = bIsGrounded && ((Speed > 1.f && bHasInput) || Speed > 150.f);
	bShouldNotMove = !bShouldMove;
	bGroundedMoving = bIsGrounded && bShouldMove;
	bGroundedNotMoving = bIsGrounded && !bShouldMove;
	// ALS (N) Stop: the stop clip follows the foot that was down when the movement ended (the lower IK foot)
	if (bWasMoving && !bShouldMove && GetOwningComponent() && !IKFootBoneL.IsNone())
	{
		const float ZL = GetOwningComponent()->GetSocketLocation(IKFootBoneL).Z;
		const float ZR = GetOwningComponent()->GetSocketLocation(IKFootBoneR).Z;
		bStopLeft = ZL <= ZR;
	}
	// ALS keeps the turn slot inside its Not Moving state, so starting to move leaves a turn behind. Ours is after the
	// state machine: a turn (and its FootLock curves) went on playing over the run cycle when W was pressed as it began
	// (the same on leaving the ground: ALS's grounded slot is not in its in-air pose)
	if (((!bWasMoving && bShouldMove) || (bIsInAir && !bWasInAir)) && IsTurnOrTransitionPlaying())
	{
		StopSlotAnimation(0.2f, TurnSlot);
	}
	if (bShouldMove || bIsInAir)
	{
		TimeStanding = 0.f;
	}
	// stance (ALS Main Grounded States): the crouch locomotion blends in; standing still, the stance-change clip plays
	StanceHold = FMath::Max(0.f, StanceHold - DeltaSeconds);
	if (bIsCrouching != bWasCrouching && bIsGrounded && !bShouldMove && !IsAnyMontagePlaying())
	{
		if (UAnimSequenceBase* Clip = bIsCrouching ? StandToCrouch.Get() : CrouchToStand.Get())
		{
			PlaySlotAnimationAsDynamicMontage(Clip, TurnSlot, 0.2f, 0.2f, 1.f, 1, 0.f, 0.f);
			// the clip starts in the old stance's pose: the locomotion under it changes stance only once the clip has
			// blended in. Changing at once, the pelvis rose 20 cm with the standing idle and sank back as the clip took over
			StanceHold = 0.2f;
		}
	}
	bWasCrouching = bIsCrouching;
	if (StanceHold <= 0.f)
	{
		CrouchAlpha = FMath::FInterpTo(CrouchAlpha, bIsCrouching && !bIsInAir ? 1.f : 0.f, DeltaSeconds, StanceInterpSpeed);
	}
	OverlayCrouchAlpha = FMath::Clamp(CurveOr(TEXT("BasePose_CLF"), CrouchAlpha), 0.f, 1.f);
	bWasMoving = bShouldMove;
	bGroundedStopL = bGroundedNotMoving && bStopLeft;
	bGroundedStopR = bGroundedNotMoving && !bStopLeft;
	// ALS Land: on touch-down a landing additive, as strong as the fall was fast, fading over the clip's length
	if (bWasInAir && !bIsInAir)
	{
		LandTime = 0.f;
		LandStrength = FMath::GetMappedRangeValueClamped(FVector2f(LandFallSpeedRange.X, LandFallSpeedRange.Y), FVector2f(0.35f, 1.f), -LastAirFallSpeed);
	}
	if (bIsInAir)
	{
		LastAirFallSpeed = Character->GetVelocity().Z;
	}
	bWasInAir = bIsInAir;
	LandTime += DeltaSeconds;
	LandClipTime = LandClipStart + LandTime;
	// in over 0.1 s (ALS's Land state blends in): a land clip whose touch-down frame is already deep in the crouch
	// (GASP's: the pelvis 26 cm under the idle's) dropped the pelvis 8 cm in the frame of the landing at full weight
	LandAlpha = bIsInAir || bAirDetail ? 0.f : LandStrength * FMath::Clamp(LandTime / 0.1f, 0.f, 1.f)
		* FMath::Clamp(1.f - LandTime / FMath::Max(LandDuration, 0.05f), 0.f, 1.f);

	UpdateAimingValues(DeltaSeconds, AimingRotation, ActorRotation, bLooking);

	// ALS UpdateLayerValues: the overlay pose's Layering_* curves, else the builder's defaults, times the overlay alpha
	OverlayMoveAlpha = FMath::FInterpConstantTo(OverlayMoveAlpha, bGroundedMoving || bIsInAir ? 1.f : 0.f, DeltaSeconds, 1.f / 0.25f);
	const bool bSubs = OverlaySubs.Num() > 0;
	const int32 PerState = (bSubs ? 3 : 1) * 3 * 16;
	if (OverlayLayerTable.Num() >= PerState)
	{
		const int32 State = FMath::Clamp(OverlayIndex, 0, OverlayLayerTable.Num() / PerState - 1);
		// ALS's weapon sub-states: Aiming while aiming (in 0.2 s); out of it to Ready (1 s); Ready to Relaxed after 3 s
		// (or at once in the air); Relaxed to Ready as the aim starts. Binoculars / Torch: relaxed or aiming
		const int32 Subs = bSubs && OverlaySubs.IsValidIndex(State) ? OverlaySubs[State] : 0;
		const bool bAimNow = bAiming && (Subs & 2);
		if (bAimNow || bIsInAir)
		{
			ReadyTime = 0.f;
		}
		else
		{
			ReadyTime += DeltaSeconds;
		}
		const bool bReadyNow = (Subs & 1) && !bIsInAir && (bAimNow || ReadyTime < 3.f) && OverlayAimAlpha + OverlayReadyAlpha > 0.f || ((Subs & 1) && bAimNow);
		OverlayAimAlpha = FMath::FInterpConstantTo(OverlayAimAlpha, bAimNow ? 1.f : 0.f, DeltaSeconds, bAimNow ? 1.f / 0.2f : ((Subs & 1) ? 1.f : 1.f / 0.2f));
		OverlayReadyAlpha = FMath::FInterpConstantTo(OverlayReadyAlpha, bReadyNow ? 1.f : 0.f, DeltaSeconds, bReadyNow ? 1.f / 0.2f : 1.f / 0.75f);
		// ALS AimSweepTime
		AimSweepTime = FMath::GetMappedRangeValueClamped(FVector2f(-90.f, 90.f), FVector2f(1.f, 0.f), AimPitch);
		const float* T = OverlayLayerTable.GetData() + State * PerState;
		if (OverlayValues.Num() != 16)
		{
			OverlayValues.Init(0.f, 16);
		}
		auto Frame = [&](int32 Sub, int32 I)
		{
			const float* P = T + (bSubs ? Sub * 48 : 0);
			return FMath::Lerp(FMath::Lerp(P[I], P[16 + I], OverlayMoveAlpha), P[32 + I], OverlayCrouchAlpha);
		};
		// ALS OverlayOverrideState: the character's action picks one of the state's override frames, if it has it
		const int32 Requested = ALSCharacter ? ALSCharacter->OverlayOverride : 0;
		const int32 Mask = OverlayOverrideMask.IsValidIndex(State) ? OverlayOverrideMask[State] : 0;
		OverlayOverrideIndex = Requested >= 1 && Requested <= 3 && (Mask & (1 << (Requested - 1))) ? Requested : 0;
		const float* O = OverlayOverrideIndex > 0 && OverlayOverrideTable.Num() >= (State + 1) * 48
			? OverlayOverrideTable.GetData() + State * 48 + (OverlayOverrideIndex - 1) * 16 : nullptr;
		for (int32 I = 0; I < 16; ++I)
		{
			float Target = Frame(0, I);
			if (bSubs)
			{
				Target = FMath::Lerp(FMath::Lerp(Target, Frame(1, I), (Subs & 1) ? OverlayReadyAlpha : 0.f), Frame(2, I), (Subs & 2) ? OverlayAimAlpha : 0.f);
			}
			if (O)
			{
				Target = O[I];
			}
			OverlayValues[I] = FMath::FInterpTo(OverlayValues[I], Target, DeltaSeconds, 10.f);
		}
		if (OverlaySecondary.Num() >= (State + 1) * 3)
		{
			const float* S2 = OverlaySecondary.GetData() + State * 3;
			const float Target = FMath::Lerp(FMath::Lerp(S2[0], S2[1], (Subs & 1) ? OverlayReadyAlpha : 0.f), S2[2], (Subs & 2) ? OverlayAimAlpha : 0.f);
			SecondaryAlpha = FMath::FInterpTo(SecondaryAlpha, OverlayAlpha * Target, DeltaSeconds, 5.f);
		}
		const float* V = OverlayValues.GetData();
		LayerSpine = OverlayAlpha * V[0];
		LayerHead = OverlayAlpha * V[1];
		LayerArmL = OverlayAlpha * V[2];
		LayerArmR = OverlayAlpha * V[3];
		LayerSpineAdd = V[4];
		LayerHeadAdd = V[5];
		LayerArmLAdd = V[6];
		LayerArmRAdd = V[7];
		LayerArmLLS = V[8];
		LayerArmRLS = V[9];
		LayerLegs = OverlayAlpha * V[10];
		LayerPelvis = OverlayAlpha * V[11];
		LayerHandL = OverlayAlpha * V[12];
		LayerHandR = OverlayAlpha * V[13];
		// ALS: Lerp(0, Enable_HandIK, Layering_Arm); none while a montage or a ragdoll owns the arms
		const float IKOn = Action == EAnimBuildAction::None && !bIsInAir ? 1.f : 0.f;
		HandIKAlphaL = FMath::FInterpTo(HandIKAlphaL, OverlayAlpha * V[14] * V[2] * IKOn, DeltaSeconds, 10.f);
		HandIKAlphaR = FMath::FInterpTo(HandIKAlphaR, OverlayAlpha * V[15] * V[3] * IKOn, DeltaSeconds, 10.f);
		// the hands' virtual-bone targets (six values a frame): the same blend as the layer values, stand / move / crouch,
		// then Ready and Aiming over Relaxed
		const int32 PerStateVB = PerState / 16 * 6;
		auto BlendVB = [&](const TArray<float>& Table, FVector& Offset, FRotator& Rotation)
		{
			if (Table.Num() < (State + 1) * PerStateVB)
			{
				return;
			}
			const float* R = Table.GetData() + State * PerStateVB;
			auto FrameVB = [&](int32 Sub, int32 I)
			{
				const float* P = R + (bSubs ? Sub * 18 : 0);
				return FMath::Lerp(FMath::Lerp(P[I], P[6 + I], OverlayMoveAlpha), P[12 + I], OverlayCrouchAlpha);
			};
			float V6[6];
			for (int32 I = 0; I < 6; ++I)
			{
				float X = FrameVB(0, I);
				if (bSubs)
				{
					X = FMath::Lerp(FMath::Lerp(X, FrameVB(1, I), (Subs & 1) ? OverlayReadyAlpha : 0.f), FrameVB(2, I), (Subs & 2) ? OverlayAimAlpha : 0.f);
				}
				V6[I] = X;
			}
			Offset = FMath::VInterpTo(Offset, FVector(V6[0], V6[1], V6[2]), DeltaSeconds, 10.f);
			Rotation = FMath::RInterpTo(Rotation, FRotator(V6[3], V6[4], V6[5]), DeltaSeconds, 10.f);
		};
		BlendVB(OverlayHandIKR, HandIKROffset, HandIKRRotation);
		BlendVB(OverlayHandIKL, HandIKLOffset, HandIKLRotation);
	}
	else
	{
		LayerSpine = OverlayAlpha * CurveOr(NAME_Layering_Spine, DefaultLayerSpine);
		LayerHead = OverlayAlpha * CurveOr(NAME_Layering_Head, DefaultLayerHead);
		LayerArmL = OverlayAlpha * CurveOr(NAME_Layering_Arm_L, DefaultLayerArmL);
		LayerArmR = OverlayAlpha * CurveOr(NAME_Layering_Arm_R, DefaultLayerArmR);
		LayerLegs = OverlayAlpha * DefaultLayerLegs;
		LayerPelvis = OverlayAlpha * DefaultLayerPelvis;
		// how much of the locomotion each part keeps on the overlay pose (ALS: Layering_X_Add)
		LayerSpineAdd = DefaultLayerSpineAdd;
		LayerHeadAdd = DefaultLayerHeadAdd;
		LayerArmLAdd = DefaultLayerArmLAdd;
		LayerArmRAdd = DefaultLayerArmRAdd;
		LayerArmLLS = DefaultLayerArmLLS;
		LayerArmRLS = DefaultLayerArmRLS;
	}
	// ALS: the arm's mesh-space layer stays on unless its local-space curve is fully weighted
	LayerArmLMS = static_cast<float>(1 - FMath::FloorToInt(LayerArmLLS));
	LayerArmRMS = static_cast<float>(1 - FMath::FloorToInt(LayerArmRLS));

	UpdateFootIK(DeltaSeconds);
	if (bRagdoll || bMantling)
	{
		// the capsule is not on the floor: no foot IK, no locks (ALS's Enable_FootIK curves are 0 in its mantles)
		FootIKAlphaL = FootIKAlphaR = PelvisAlpha = 0.f;
		FootLockAlphaL = FootLockAlphaR = 0.f;
	}

	if (bIsGrounded)
	{
		if (bShouldMove)
		{
			TurnElapsedDelay = 0.f;
			UpdateMovementValues(DeltaSeconds, Velocity, Acceleration, ActorRotation);
		}
		else
		{
			// ALS: lean and play rate relax; turn in place only in the looking-direction mode
			LeanLR = FMath::FInterpTo(LeanLR, 0.f, DeltaSeconds, GroundedLeanInterpSpeed);
			LeanFB = FMath::FInterpTo(LeanFB, 0.f, DeltaSeconds, GroundedLeanInterpSpeed);
			if (bLooking && !IsAnyMontagePlaying())
			{
				TurnInPlaceCheck(DeltaSeconds, AimingRotation, ActorRotation, AimYawRate);
			}
			else
			{
				TurnElapsedDelay = 0.f;
			}
			DynamicTransitionCheck(DeltaSeconds);
		}
	}
	else
	{
		UpdateInAirValues(Velocity);
	}
	UpdateAirDetail(DeltaSeconds, Velocity, ActorRotation, bHasInput);
	RotateInPlaceCheck(DeltaSeconds, bAiming, AimYawRate);
	bStopDone = bGroundedNotMoving && TimeStanding >= 0.15f;
	if (bSweepLook)
	{
		UpdateSweepLook(DeltaSeconds, AimingRotation, ActorRotation, !bLooking && !bAiming, bHasInput);
		LookAlpha = FMath::FInterpTo(LookAlpha, Action == EAnimBuildAction::None ? 1.f : 0.f, DeltaSeconds, 10.f);
	}
	{
		const float Target = FMath::Clamp((bGroundedMoving ? GaitBlend : 0.f) - 1.f, 0.5f, 1.f);
		LeanAlpha = FMath::FInterpTo(LeanAlpha, Target, DeltaSeconds, Target > LeanAlpha ? 20.f : 1.f);
	}
	// the acceleration detail (ALS (N) Locomotion Detail: Run Start, Walk->Run): once from the start of a run
	if (AccelDuration > 0.f)
	{
		const bool bRunning = bIsGrounded && bShouldMove && !bIsCrouching && ActualGait >= 2.f;
		// ALS OnPivot: the travel direction's cardinal reverses (F <-> B, L <-> R) while slow; the flag lasts 0.1 s
		const float FB = VelocityBlendF - VelocityBlendB, LR = VelocityBlendR - VelocityBlendL;
		const int32 Cardinal = !bShouldMove ? 0 : (FMath::Abs(FB) >= FMath::Abs(LR) ? (FB >= 0.f ? 1 : 2) : (LR < 0.f ? 3 : 4));
		const bool bReversed = (Cardinal == 1 && PreviousCardinal == 2) || (Cardinal == 2 && PreviousCardinal == 1)
			|| (Cardinal == 3 && PreviousCardinal == 4) || (Cardinal == 4 && PreviousCardinal == 3);
		if (bReversed && Speed < TriggerPivotSpeedLimit)
		{
			bPivot = true;
			PivotStateTime = 0.f;
		}
		else if (bPivot && (PivotStateTime += DeltaSeconds) >= 0.1f)
		{
			bPivot = false;
		}
		PreviousCardinal = Cardinal;
		// Run Start (from a stand), Walk->Run (already moving), First / Second Pivot (a new pivot restarts it once the
		// running one is 0.1 s old)
		float Start = -1.f;
		if (bRunning && !bWasMovingForAccel)
		{
			Start = AccelStartRun;
		}
		else if (bRunning && PreviousActualGait < 2.f)
		{
			Start = AccelStartWalkToRun;
		}
		else if (bRunning && bPivot && PivotStateTime == 0.f && (!bAccelPlaying || AccelTime > AccelStartPivot + 0.1f * AccelPlayRate))
		{
			Start = AccelStartPivot;
		}
		if (Start >= 0.f)
		{
			AccelTime = FMath::Min(Start, AccelDuration);
			bAccelPlaying = true;
		}
		if (!bRunning)
		{
			bAccelPlaying = false;
		}
		if (bAccelPlaying)
		{
			AccelTime += DeltaSeconds * AccelPlayRate;
			AccelNormalizedTime = FMath::Clamp(AccelTime / AccelDuration, 0.f, 1.f);
			bAccelPlaying = AccelTime < AccelDuration;
			AccelLR = LR;
			AccelFB = FB;
		}
		AccelAlpha = FMath::Clamp(AccelAlpha + DeltaSeconds / (bAccelPlaying ? 0.1f : -0.2f), 0.f, 1.f);
		bWasMovingForAccel = bIsGrounded && bShouldMove;
		PreviousActualGait = bIsGrounded && bShouldMove ? ActualGait : 1.f;
	}

	// spine: the lean (procedural stand-in for ALS's lean additives) plus, looking-direction, ALS's AimingAngle / N
	const float N = FMath::Max(1, NumSpineBones);
	// built in the actor's frame (pitch forward, roll sideways), applied in component space: the mesh is yawed inside the
	// actor (UE4 / UE5 mannequins: -90), so convert, or a forward lean comes out sideways. The look toward the camera is
	// clamped (ALS's look sweeps reach about this far before the body turns in place)
	// ALS's Look Towards Camera states ("Looking Left and Back" / "Right and Back") keep the side while the camera is behind
	// and blend instead of flipping. A plain clamp flipped the torso from +60 to -60 degrees in one frame when the aim
	// crossed 180 (a camera swung from one side to the other). Keep the side past 90 degrees, fade out toward 180, smooth.
	float LookTarget = 0.f;
	if ((bLooking || bAiming) && !bSweepLook)
	{
		const float Abs = FMath::Abs(AimYaw);
		if (Abs < 90.f || LookSide == 0.f)
		{
			LookSide = AimYaw >= 0.f ? 1.f : -1.f;
		}
		const float Fade = Abs <= 90.f ? 1.f : FMath::Clamp((180.f - Abs) / 90.f, 0.f, 1.f);
		LookTarget = LookSide * FMath::Min(Abs <= 90.f ? Abs : 90.f, MaxLookYaw) * Fade;
	}
	SmoothedLook = FMath::FInterpTo(SmoothedLook, LookTarget, DeltaSeconds, LookInterpSpeed);
	const float Look = SmoothedLook;
	// lean INTO the acceleration (ALS): forward = negative pitch; sideways = positive roll toward the turn's centre (a
	// negative roll leaned ours 12 degrees OUT of a bend where ALS leans 8 in). The sides have their own amplitude
	const float SpineShare = NumHeadBones > 0 ? LookSpineShare : 1.f;
	const float PelvisShare = FMath::Clamp(LeanPelvisShare, 0.f, 1.f);
	const float SpineLean = 1.f - PelvisShare;
	const FQuat ActorFrame(FRotator(-LeanFB * LeanDegrees * SpineLean / N, Look * SpineShare / N, LeanLR * LeanDegreesSide * SpineLean / N));
	const FQuat MeshRelative = GetOwningComponent() ? GetOwningComponent()->GetRelativeRotation().Quaternion() : FQuat::Identity;
	SpineRotation = (MeshRelative.Inverse() * ActorFrame * MeshRelative).Rotator();
	const FQuat PelvisFrame(FRotator(-LeanFB * LeanDegrees * PelvisShare, 0.f, LeanLR * LeanDegreesSide * PelvisShare));
	PelvisLeanRotation = (MeshRelative.Inverse() * PelvisFrame * MeshRelative).Rotator();
	const FQuat HeadFrame(FRotator(0.f, NumHeadBones > 0 ? Look * (1.f - SpineShare) / NumHeadBones : 0.f, 0.f));
	HeadRotation = (MeshRelative.Inverse() * HeadFrame * MeshRelative).Rotator();

	if (bRagdoll)
	{
		DebugState = TEXT("Ragdoll");
	}
	else if (Action != EAnimBuildAction::None)
	{
		DebugState = Action == EAnimBuildAction::Mantle ? TEXT("Mantle") : (Action == EAnimBuildAction::Roll ? TEXT("Roll") : TEXT("GetUp"));
	}
	else if (IsAnyMontagePlaying())
	{
		DebugState = FMath::Abs(CurveOr(NAME_RotationAmount, 0.f)) > 0.001f ? TEXT("Turn") : TEXT("Montage");
	}
	else if (bIsInAir)
	{
		DebugState = TEXT("InAir");
	}
	else if (bShouldMove)
	{
		DebugState = bIsCrouching ? TEXT("Crouch_Moving") : GaitBlend < 1.5f ? TEXT("Moving_Walk") : (GaitBlend < 2.5f ? TEXT("Moving_Run") : TEXT("Moving_Sprint"));
	}
	else
	{
		DebugState = bIsCrouching ? TEXT("Crouch_Idle") : TEXT("Idle");
	}
	LastActorRotation = ActorRotation;
}

void UAnimBuildALSAnimInstance::UpdateAimingValues(float DeltaSeconds, const FRotator& AimingRotation, const FRotator& ActorRotation, bool bLooking)
{
	// ALS UpdateAimingValues: smooth the aiming rotation before taking the angle, so a fast actor turn stays smooth
	SmoothedAimingRotation = FMath::RInterpTo(SmoothedAimingRotation, AimingRotation, DeltaSeconds, SmoothedAimingRotationInterpSpeed);
	FRotator Delta = SmoothedAimingRotation - ActorRotation;
	Delta.Normalize();
	AimYaw = Delta.Yaw;
	AimPitch = Delta.Pitch;
}

void UAnimBuildALSAnimInstance::UpdateMovementValues(float DeltaSeconds, const FVector& Velocity, const FVector& Acceleration, const FRotator& ActorRotation)
{
	// ALS CalculateVelocityBlend: velocity direction in the actor frame, normalized so a diagonal is 0.5 + 0.5
	const FVector Rel = ActorRotation.UnrotateVector(Velocity.GetSafeNormal(0.1f));
	const float Sum = FMath::Abs(Rel.X) + FMath::Abs(Rel.Y) + FMath::Abs(Rel.Z);
	const FVector Dir = Sum > 0.f ? Rel / Sum : FVector(1.f, 0.f, 0.f);
	VelocityBlendF = FMath::FInterpTo(VelocityBlendF, FMath::Clamp(Dir.X, 0.f, 1.f), DeltaSeconds, VelocityBlendInterpSpeed);
	VelocityBlendB = FMath::FInterpTo(VelocityBlendB, FMath::Abs(FMath::Clamp(Dir.X, -1.f, 0.f)), DeltaSeconds, VelocityBlendInterpSpeed);
	VelocityBlendL = FMath::FInterpTo(VelocityBlendL, FMath::Abs(FMath::Clamp(Dir.Y, -1.f, 0.f)), DeltaSeconds, VelocityBlendInterpSpeed);
	VelocityBlendR = FMath::FInterpTo(VelocityBlendR, FMath::Clamp(Dir.Y, 0.f, 1.f), DeltaSeconds, VelocityBlendInterpSpeed);
	const float FB = VelocityBlendF + VelocityBlendB, LR = VelocityBlendL + VelocityBlendR;
	DirFB = FB > KINDA_SMALL_NUMBER ? VelocityBlendB / FB : 0.f;
	DirLR = LR > KINDA_SMALL_NUMBER ? VelocityBlendR / LR : 0.f;
	DirSide = FB + LR > KINDA_SMALL_NUMBER ? LR / (FB + LR) : 0.f;
	if (VelocityBlendB > VelocityBlendF + 0.1f)
	{
		HipsBackTarget = 1.f;
	}
	else if (VelocityBlendF > VelocityBlendB + 0.1f)
	{
		HipsBackTarget = 0.f;
	}
	HipsBack = FMath::FInterpTo(HipsBack, HipsBackTarget, DeltaSeconds, 6.f);
	// ALS UpdateRotationValues: yaw offsets per direction from (velocity yaw - aiming yaw), weighted by the velocity blend
	FRotator VDelta = Velocity.ToOrientationRotator() - (ALSCharacter ? ALSCharacter->GetAimingRotation() : Character->GetControlRotation());
	VDelta.Normalize();
	YawOffset = VelocityBlendF * SampleKeys(YawOffsetCurveF, -180.f, 15.f, VDelta.Yaw) + VelocityBlendB * SampleKeys(YawOffsetCurveB, -180.f, 15.f, VDelta.Yaw)
		+ VelocityBlendL * SampleKeys(YawOffsetCurveL, -180.f, 15.f, VDelta.Yaw) + VelocityBlendR * SampleKeys(YawOffsetCurveR, -180.f, 15.f, VDelta.Yaw);

	// ALS CalculateRelativeAccelerationAmount -> LeanAmount
	const UCharacterMovementComponent* Movement = Character->GetCharacterMovement();
	FVector RelAccel = FVector::ZeroVector;
	if (Movement)
	{
		const float Max = FVector::DotProduct(Acceleration, Velocity) > 0.f ? Movement->GetMaxAcceleration() : Movement->GetMaxBrakingDeceleration();
		if (Max > 0.f)
		{
			RelAccel = ActorRotation.UnrotateVector(Acceleration.GetClampedToMaxSize(Max) / Max);
		}
	}
	LeanLR = FMath::FInterpTo(LeanLR, RelAccel.Y, DeltaSeconds, GroundedLeanInterpSpeed);
	LeanFB = FMath::FInterpTo(LeanFB, RelAccel.X, DeltaSeconds, GroundedLeanInterpSpeed);
	// ALS: the sprint impulse Two Way Blend's alpha is RelativeAccelerationAmount.X as it is (clamped by the node)
	SprintImpulseAlpha = FMath::Clamp(RelAccel.X, 0.f, 1.f);
	// ALS CalculateDiagonalScaleAmount: the curve at |F + B| (ALS applies it in the Locomotion Cycles state only: here
	// weighted by being on the ground and moving)
	{
		const float K = FMath::Clamp(FMath::Abs(VelocityBlendF + VelocityBlendB), 0.f, 1.f) * (DiagonalScaleCurve.Num() - 1);
		const int32 I0 = FMath::Clamp(FMath::FloorToInt(K), 0, FMath::Max(DiagonalScaleCurve.Num() - 2, 0));
		const float Curve = DiagonalScaleCurve.Num() > 1 ? FMath::Lerp(DiagonalScaleCurve[I0], DiagonalScaleCurve[I0 + 1], K - I0) : 0.f;
		DiagonalScaleAmount = FMath::FInterpTo(DiagonalScaleAmount, bGroundedMoving ? Curve : 0.f, DeltaSeconds, 10.f);
	}

	// ALS CalculateActualGait: the gait follows the speed (10 cm/s over the slower gait's speed), capped by the
	// allowed gait; GaitBlend is ALS's W_Gait (1 walk, 2 run, 3 sprint)
	// the gaits' animated speeds in the current direction: the blend of the directions' own cycle speeds
	const float DirSum = VelocityBlendF + VelocityBlendB + VelocityBlendL + VelocityBlendR;
	auto DirScale = [&](const TArray<float>& S)
	{
		return S.Num() == 4 && DirSum > KINDA_SMALL_NUMBER
			? (VelocityBlendF * S[0] + VelocityBlendB * S[1] + VelocityBlendL * S[2] + VelocityBlendR * S[3]) / DirSum : 1.f;
	};
	const float Walk = (AnimatedWalkSpeed > 0.f ? AnimatedWalkSpeed : AnimatedRunSpeed) * DirScale(DirSpeedWalk);
	const float Run = (AnimatedRunSpeed > 0.f ? AnimatedRunSpeed : AnimatedWalkSpeed) * DirScale(DirSpeedRun);
	float GaitSpeedWalk = Walk, GaitSpeedRun = Run;
	float AllowedGait = 2.f;
	if (ALSCharacter)
	{
		GaitSpeedWalk = ALSCharacter->GetGaitSpeed(EAnimBuildGait::Walking);
		GaitSpeedRun = ALSCharacter->GetGaitSpeed(EAnimBuildGait::Running);
		AllowedGait = 1.f + static_cast<float>(static_cast<uint8>(ALSCharacter->Gait));
	}
	float Target = 1.f;
	if (AnimatedSprintSpeed > 0.f && Speed > GaitSpeedRun + 10.f)
	{
		Target = 3.f;
	}
	else if (AnimatedRunSpeed > 0.f && Speed > GaitSpeedWalk + 10.f)
	{
		Target = 2.f;
	}
	if (AnimatedWalkSpeed <= 0.f)
	{
		Target = FMath::Max(Target, 2.f);
	}
	ActualGait = FMath::Min(Target, FMath::Max(AllowedGait, AnimatedWalkSpeed > 0.f ? 1.f : 2.f));
	GaitBlend = FMath::FInterpTo(GaitBlend, ActualGait, DeltaSeconds, GaitBlendInterpSpeed);

	// ALS CalculateStrideBlend: stride from speed, lerped between the gaits' curves by W_Gait
	const float WalkRun = FMath::Clamp(GaitBlend - 1.f, 0.f, 1.f);
	const float Scale = GetOwningComponent() ? GetOwningComponent()->GetComponentScale().Z : 1.f;
	const float CurveSpeed = Speed / FMath::Max(Scale, 0.01f);
	// ALS's stride curves, at the pack's speed scaled to ALS's animated speeds (150 walk, 350 run)
	const float StrideWalk = FMath::Max(MinStrideBlend, SampleKeys(StrideCurveWalk, 0.f, 50.f, CurveSpeed * 150.f / FMath::Max(Walk, 1.f)));
	const float StrideRun = FMath::Max(MinStrideBlend, SampleKeys(StrideCurveRun, 0.f, 50.f, CurveSpeed * 350.f / FMath::Max(Run, 1.f)));
	StrideBlend = FMath::Lerp(StrideWalk, StrideRun, WalkRun);
	if (bIsCrouching && AnimatedCrouchSpeed > 0.f)
	{
		StrideBlend = FMath::Clamp(CurveSpeed / AnimatedCrouchSpeed, MinStrideBlend, 1.f);
	}

	// ALS CalculateStandingPlayRate: speed over the gait-weighted animated speed, over the stride
	float Animated = FMath::Lerp(Walk, Run, WalkRun);
	if (AnimatedSprintSpeed > 0.f)
	{
		Animated = FMath::Lerp(Animated, AnimatedSprintSpeed, FMath::Clamp(GaitBlend - 2.f, 0.f, 1.f));
	}
	StandingPlayRate = FMath::Clamp(Speed / FMath::Max(Animated, 1.f) / StrideBlend / FMath::Max(Scale, 0.01f), 0.f, 3.f);
	CrouchingPlayRate = AnimatedCrouchSpeed > 0.f
		? FMath::Clamp(Speed / AnimatedCrouchSpeed / StrideBlend / FMath::Max(Scale, 0.01f), 0.f, 2.f) : StandingPlayRate;

	// ALS (N) Stop, Pre-Stop + Lock Foot, for a pack without stop clips (see bStopHold)
	if (bStopHold)
	{
		const UCharacterMovementComponent* StopMovement = Character->GetCharacterMovement();
		const bool bInput = StopMovement && !StopMovement->GetCurrentAcceleration().IsNearlyZero();
		if (!bStopHolding && bGroundedMoving && !bInput && Speed > 1.f && !bIsCrouching && GetOwningComponent() && !IKFootBoneL.IsNone())
		{
			bStopHolding = true;
			HeldStrideBlend = StrideBlend;
			HeldGaitBlend = GaitBlend;
			const bool bLeftDown = GetOwningComponent()->GetSocketLocation(IKFootBoneL).Z <= GetOwningComponent()->GetSocketLocation(IKFootBoneR).Z;
			StopLockL = bLeftDown ? 1.f : 0.f;
			StopLockR = bLeftDown ? 0.f : 1.f;
		}
		if (bStopHolding && (bInput || bIsInAir || bIsCrouching))
		{
			// moving again: the pose follows the speed at once and nothing stays locked
			bStopHolding = false;
			StopLockL = StopLockR = 0.f;
		}
		if (bStopHolding)
		{
			StrideBlend = HeldStrideBlend;
			GaitBlend = HeldGaitBlend;
			StandingPlayRate = 0.f;
		}
		if (!bShouldMove)
		{
			// the state machine blends to the idle (ALS: Stop -> Not Moving): the lock lets go over that blend
			const float Rate = 1.f / FMath::Max(StopReleaseTime, 0.01f);
			StopLockL = FMath::FInterpConstantTo(StopLockL, 0.f, DeltaSeconds, Rate);
			StopLockR = FMath::FInterpConstantTo(StopLockR, 0.f, DeltaSeconds, Rate);
		}
	}
}

void UAnimBuildALSAnimInstance::UpdateFootIK(float DeltaSeconds)
{
	if (IKFootBoneL.IsNone() || IKFootBoneR.IsNone() || !GetOwningComponent())
	{
		return;
	}
	// ALS Enable_FootIK_* curves; without them foot IK is on while grounded
	FootIKAlphaL = bIsInAir ? 0.f : CurveOr(NAME_Enable_FootIK_L, 1.f);
	FootIKAlphaR = bIsInAir ? 0.f : CurveOr(NAME_Enable_FootIK_R, 1.f);
	// the offsets the last pose was built with (world space, by the IK alpha): the lock stores the foot without them
	SetFootLocking(DeltaSeconds, NAME_Enable_FootIK_L, NAME_FootLock_L, IKFootBoneL, FootLockAlphaL, bUseFootLockCurveL, FootLockLocationL, FootLockRotationL,
	               FootOffsetLocationL * FootIKAlphaL, StopLockL);
	SetFootLocking(DeltaSeconds, NAME_Enable_FootIK_R, NAME_FootLock_R, IKFootBoneR, FootLockAlphaR, bUseFootLockCurveR, FootLockLocationR, FootLockRotationR,
	               FootOffsetLocationR * FootIKAlphaR, StopLockR);
	if (bIsInAir)
	{
		// ALS: in the air the offsets relax to 0 and the pelvis offset clears
		PelvisAlpha = 0.f;
		PelvisOffset = FMath::VInterpTo(PelvisOffset, FVector::ZeroVector, DeltaSeconds, 10.f);
		FootOffsetLocationL = FMath::VInterpTo(FootOffsetLocationL, FVector::ZeroVector, DeltaSeconds, 15.f);
		FootOffsetLocationR = FMath::VInterpTo(FootOffsetLocationR, FVector::ZeroVector, DeltaSeconds, 15.f);
		FootOffsetRotationL = FMath::RInterpTo(FootOffsetRotationL, FRotator::ZeroRotator, DeltaSeconds, 15.f);
		FootOffsetRotationR = FMath::RInterpTo(FootOffsetRotationR, FRotator::ZeroRotator, DeltaSeconds, 15.f);
		return;
	}
	FVector TargetL = FVector::ZeroVector, TargetR = FVector::ZeroVector;
	SetFootOffsets(DeltaSeconds, FootIKAlphaL, IKFootBoneL, TargetL, FootOffsetLocationL, FootOffsetRotationL);
	SetFootOffsets(DeltaSeconds, FootIKAlphaR, IKFootBoneR, TargetR, FootOffsetLocationR, FootOffsetRotationR);
	// ALS SetPelvisIKOffset: the pelvis follows the lower foot target
	PelvisAlpha = (FootIKAlphaL + FootIKAlphaR) / 2.f;
	if (PelvisAlpha > 0.f)
	{
		const FVector PelvisTarget = TargetL.Z < TargetR.Z ? TargetL : TargetR;
		PelvisOffset = FMath::VInterpTo(PelvisOffset, PelvisTarget, DeltaSeconds, PelvisTarget.Z > PelvisOffset.Z ? 10.f : 15.f);
	}
	else
	{
		PelvisOffset = FVector::ZeroVector;
	}
}

void UAnimBuildALSAnimInstance::SetFootLocking(float DeltaSeconds, FName EnableCurve, FName LockCurve, FName IKFootBone, float& Alpha,
                                               bool& bUseCurve, FVector& Location, FRotator& Rotation, const FVector& AppliedOffset, float StopLock)
{
	if (CurveOr(EnableCurve, bIsInAir ? 0.f : 1.f) <= 0.f)
	{
		return;
	}
	// ALS locks feet only where a clip says so (its stops and turns carry FootLock); idles and cycles carry none. A
	// default lock while standing re-read its own locked foot every frame, never refreshed, and snapped on release
	// clamped: additive clips (ALS's transitions add -1 to the idle's 1) blended over each other can leave the range
	// (a stop without stop clips locks the foot that is down: StopLock stands in for the stop clip's FootLock)
	const float Curve = FMath::Clamp(FMath::Max(CurveOr(LockCurve, 0.f), StopLock), 0.f, 1.f);
	// ALS Step 1: the curve is used once it has reached 1. ALS-Community stops using it while a turn clip rotates the
	// actor only on an autonomous proxy (|RotationAmount| <= 0.001 || role != AutonomousProxy); dropping the role term
	// toggled the lock on and off every frame during a turn (the planted foot jittered 2 cm per frame)
	float Value;
	if (bUseCurve)
	{
		bUseCurve = FMath::Abs(CurveOr(NAME_RotationAmount, 0.f)) <= 0.001f || Character->GetLocalRole() != ROLE_AutonomousProxy;
		Value = Curve;
	}
	else
	{
		bUseCurve = Curve >= 0.99f;
		Value = 0.f;
	}
	// Step 2: the alpha only blends out of a lock, or locks again at 1, never blends in
	if (Value >= 0.99f || Value < Alpha)
	{
		Alpha = Value;
	}
	// Step 3: at full lock store where the foot is (component space)
	if (Alpha >= 0.99f)
	{
		const FTransform T = GetOwningComponent()->GetSocketTransform(IKFootBone, RTS_Component);
		// The last pose already holds the foot offset, which is added again after the lock: ALS's mesh sits on the
		// floor and its offset there is ~0, but a capsule floats ~2 cm above the floor (CharacterMovement) and a mesh
		// placed at the capsule's bottom gets a -1.4..-2 cm offset on flat ground. Stored with it, each re-lock dropped
		// the foot by that much in one frame (9-18 pops per turn-in-place route, ALS's own 0)
		Location = T.GetLocation() - GetOwningComponent()->GetComponentTransform().InverseTransformVectorNoScale(AppliedOffset);
		Rotation = T.Rotator();
	}
	// Step 4: keep it planted while the capsule moves / turns (ALS SetFootLockOffsets)
	if (Alpha > 0.f)
	{
		FRotator RotationDifference = FRotator::ZeroRotator;
		const UCharacterMovementComponent* Movement = Character->GetCharacterMovement();
		if (Movement && Movement->IsMovingOnGround())
		{
			RotationDifference = Character->GetActorRotation() - Movement->GetLastUpdateRotation();
			RotationDifference.Normalize();
		}
		const FVector LocationDifference = GetOwningComponent()->GetComponentRotation().UnrotateVector(Character->GetVelocity() * DeltaSeconds);
		Location = (Location - LocationDifference).RotateAngleAxis(RotationDifference.Yaw, FVector::DownVector);
		FRotator R = Rotation - RotationDifference;
		R.Normalize();
		Rotation = R;
	}
}

void UAnimBuildALSAnimInstance::SetFootOffsets(float DeltaSeconds, float Enable, FName IKFootBone, FVector& Target, FVector& Location,
                                               FRotator& Rotation)
{
	if (Enable <= 0.f)
	{
		Location = FVector::ZeroVector;
		Rotation = FRotator::ZeroRotator;
		return;
	}
	// ALS SetFootOffsets: trace down at the foot, at the root's height; offset by the floor's height and normal
	USkeletalMeshComponent* Mesh = GetOwningComponent();
	FVector FloorLoc = Mesh->GetSocketLocation(IKFootBone);
	FloorLoc.Z = Mesh->GetSocketLocation(RootBone).Z;
	FCollisionQueryParams Params(SCENE_QUERY_STAT(AnimBuildALSFootIK), true, Character);
	FHitResult Hit;
	const bool bHit = GetWorld()->LineTraceSingleByChannel(Hit, FloorLoc + FVector(0, 0, IKTraceDistanceAboveFoot),
	                                                       FloorLoc - FVector(0, 0, IKTraceDistanceBelowFoot), ECC_Visibility, Params);
	FRotator TargetRot = FRotator::ZeroRotator;
	const UCharacterMovementComponent* Movement = Character->GetCharacterMovement();
	if (bHit && Movement && Movement->IsWalkable(Hit))
	{
		Target = (Hit.ImpactPoint + Hit.ImpactNormal * FootHeight) - (FloorLoc + FVector(0, 0, FootHeight));
		TargetRot.Pitch = -FMath::RadiansToDegrees(FMath::Atan2(Hit.ImpactNormal.X, Hit.ImpactNormal.Z));
		TargetRot.Roll = FMath::RadiansToDegrees(FMath::Atan2(Hit.ImpactNormal.Y, Hit.ImpactNormal.Z));
	}
	Location = FMath::VInterpTo(Location, Target, DeltaSeconds, Location.Z > Target.Z ? 30.f : 15.f);
	Rotation = FMath::RInterpTo(Rotation, TargetRot, DeltaSeconds, 30.f);
}

void UAnimBuildALSAnimInstance::UpdateAirDetail(float DeltaSeconds, const FVector& Velocity, const FRotator& ActorRotation, bool bHasInput)
{
	if (!bAirDetail)
	{
		return;
	}
	const auto Map = [](float A0, float A1, float B0, float B1, float X)
	{
		return FMath::GetMappedRangeValueClamped(FVector2f(A0, A1), FVector2f(B0, B1), X);
	};
	if (bIsInAir && !bAirDetailWasInAir)
	{
		// ALS OnJumped: the take-off's play rate from the speed; the foot behind picks the clip (ALS reads its
		// Feet_Position curve; the feet themselves say the same without the curve)
		bJumped = Velocity.Z > 100.f;
		JumpPlayRate = Map(0.f, 600.f, 1.2f, 1.5f, Speed);
		JumpClock = 0.f;
		JumpLoopAlpha = 0.f;
		JumpFlailAlpha = 0.f;
		JumpRunAlpha = Map(200.f, 500.f, 0.f, 1.f, Speed);
		const USkeletalMeshComponent* Mesh = GetOwningComponent();
		if (Mesh && !IKFootBoneL.IsNone() && !IKFootBoneR.IsNone())
		{
			const FVector Forward = ActorRotation.Vector();
			JumpFootAlpha = FVector::DotProduct(Mesh->GetSocketLocation(IKFootBoneL), Forward)
				< FVector::DotProduct(Mesh->GetSocketLocation(IKFootBoneR), Forward) ? 0.f : 1.f;
		}
		LandFullPhase = 0;
		LandMovePhase = 0;
	}
	if (bIsInAir)
	{
		AirDetailFallSpeed = Velocity.Z;
		AirPathAlpha = bJumped && JumpStartLength > 0.f ? 0.f : 1.f;
		JumpClock += DeltaSeconds * JumpPlayRate;
		JumpTimeRun = FMath::Min(JumpClock, JumpStartLength);
		JumpTimeWalk = FMath::Min(JumpWalkStartTime + JumpClock, JumpStartLength);
		JumpRunAlpha = FMath::FInterpTo(JumpRunAlpha, Map(200.f, 500.f, 0.f, 1.f, Speed), DeltaSeconds, 5.f);
		if (JumpClock >= JumpStartLength)
		{
			// Jump Left / Right Foot -> Jump Loop (0.2 s) -> Flail (rule: always; 1 s)
			JumpLoopAlpha = FMath::Min(1.f, JumpLoopAlpha + DeltaSeconds / 0.2f);
			JumpFlailAlpha = FMath::Min(1.f, JumpFlailAlpha + DeltaSeconds / 1.f);
		}
		FallFastAlpha = FMath::FInterpTo(FallFastAlpha, Map(-1000.f, 0.f, 1.f, 0.f, Velocity.Z), DeltaSeconds, 5.f);
		FallFlailAlpha = FMath::FInterpTo(FallFlailAlpha, Map(-500.f, -3000.f, 0.f, 1.f, Velocity.Z), DeltaSeconds, 5.f);
		LandLightAlpha = Map(-1000.f, -500.f, 0.f, 1.f, Velocity.Z);
		// ALS CalculateLandPrediction: the curve over the sweep's hit time (LandPrediction here is 1 - time)
		const float Predicted = LandPrediction <= 0.f ? 0.f
			: (LandPredictionKeys.IsEmpty() ? LandPrediction : SampleKeys(LandPredictionKeys, 0.f, 0.05f, 1.f - LandPrediction));
		LandPoseAlpha = FMath::FInterpTo(LandPoseAlpha, Predicted, DeltaSeconds, Predicted > LandPoseAlpha ? 20.f : 5.f);
		// ALS CalculateAirLeanAmount
		const FVector Relative = ActorRotation.UnrotateVector(Velocity) / 350.f
			* (LeanInAirKeys.IsEmpty() ? 1.f : SampleKeys(LeanInAirKeys, -2000.f, 100.f, Velocity.Z));
		AirLeanLR = FMath::FInterpTo(AirLeanLR, Relative.Y, DeltaSeconds, GroundedLeanInterpSpeed);
		AirLeanFB = FMath::FInterpTo(AirLeanFB, Relative.X, DeltaSeconds, GroundedLeanInterpSpeed);
	}
	else
	{
		LandPoseAlpha = FMath::FInterpTo(LandPoseAlpha, 0.f, DeltaSeconds, 5.f);
		AirLeanLR = FMath::FInterpTo(AirLeanLR, 0.f, DeltaSeconds, GroundedLeanInterpSpeed);
		AirLeanFB = FMath::FInterpTo(AirLeanFB, 0.f, DeltaSeconds, GroundedLeanInterpSpeed);
	}
	if (!bIsInAir && bAirDetailWasInAir)
	{
		// ->Land: Land Movement with input (or a rotate in place), else Land
		const float Fall = FMath::Abs(AirDetailFallSpeed);
		if (bHasInput || bIsCrouching)
		{
			if (LandMoveLength > 0.f)
			{
				LandMovePhase = 1;
				LandMoveTime = 0.f;
				LandMoveFade = 0.f;
				LandMoveHeavyAlpha = Map(750.f, 1500.f, 0.f, 0.75f, Fall);
			}
		}
		else if (LandFullLength > 0.f)
		{
			LandFullPhase = 1;
			LandFullTime = 0.f;
			LandFullFade = 0.f;
			LandHeavyAlpha = Map(500.f, 1000.f, 0.f, 1.f, Fall);
		}
	}
	bAirDetailWasInAir = bIsInAir;
	// Land: in over 0.1 s; at the clip's end out over 0.8 s; input or a stance change takes it out over 0.2 s
	if (LandFullPhase == 1)
	{
		LandFullTime += DeltaSeconds;
		if (bHasInput || bIsCrouching || bIsInAir)
		{
			LandFullPhase = 2;
			LandFullFadeTime = 0.2f;
		}
		else if (LandFullTime >= LandFullLength)
		{
			LandFullPhase = 2;
			LandFullFadeTime = 0.8f;
		}
	}
	if (LandFullPhase == 2)
	{
		LandFullTime = FMath::Min(LandFullTime + DeltaSeconds, LandFullLength);
		LandFullFade += DeltaSeconds / FMath::Max(LandFullFadeTime, 0.01f);
		if (LandFullFade >= 1.f)
		{
			LandFullPhase = 0;
		}
	}
	LandFullAlpha = LandFullPhase == 0 ? 0.f : FMath::Clamp(LandFullTime / 0.1f, 0.f, 1.f) * (LandFullPhase == 2 ? FMath::InterpEaseInOut(1.f, 0.f, FMath::Clamp(LandFullFade, 0.f, 1.f), 3.f) : 1.f);
	// Land Movement: the additive at half weight for its length, then out over 0.3 s
	if (LandMovePhase == 1)
	{
		LandMoveTime += DeltaSeconds;
		if (LandMoveTime >= LandMoveLength || bIsInAir)
		{
			LandMovePhase = 2;
		}
	}
	if (LandMovePhase == 2)
	{
		LandMoveFade += DeltaSeconds / 0.3f;
		if (LandMoveFade >= 1.f)
		{
			LandMovePhase = 0;
		}
	}
	LandMoveAlpha = LandMovePhase == 0 ? 0.f : 0.5f * FMath::Clamp(LandMoveTime / 0.1f, 0.f, 1.f) * (LandMovePhase == 2 ? 1.f - FMath::Clamp(LandMoveFade, 0.f, 1.f) : 1.f);
}

UAnimSequenceBase* UAnimBuildALSAnimInstance::GetRotateClip(bool bLeft) const
{
	if (bIsCrouching)
	{
		// ALS (CLF) Rotate Left / Right; else the crouch turn clips (a crouched character never plays a standing rotate)
		UAnimSequenceBase* Crouch = bLeft ? CrouchRotateLeft.Get() : CrouchRotateRight.Get();
		if (!Crouch)
		{
			Crouch = bLeft ? CrouchTurnLeft90.Get() : CrouchTurnRight90.Get();
		}
		return Crouch;
	}
	return bLeft ? RotateLeft.Get() : RotateRight.Get();
}

void UAnimBuildALSAnimInstance::RotateInPlaceCheck(float DeltaSeconds, bool bAiming, float AimYawRate)
{
	// ALS RotateInPlaceCheck (CanRotateInPlace: Aiming). AimingAngle.X is the unsmoothed aim yaw against the actor
	FRotator Delta = (ALSCharacter ? ALSCharacter->GetAimingRotation() : Character->GetControlRotation()) - Character->GetActorRotation();
	Delta.Normalize();
	UAnimSequenceBase* ClipL = GetRotateClip(true);
	UAnimSequenceBase* ClipR = GetRotateClip(false);
	const bool bCan = bAiming && bGroundedNotMoving && ClipL && ClipR;
	bRotateL = bCan && Delta.Yaw < -50.f;
	bRotateR = bCan && Delta.Yaw > 50.f;
	UAnimMontage* Playing = RotateMontage.Get();
	if (bRotateL || bRotateR)
	{
		RotateRate = FMath::GetMappedRangeValueClamped(FVector2f(90.f, 270.f), FVector2f(1.15f, 3.f), AimYawRate);
		UAnimSequenceBase* Clip = bRotateL ? ClipL : ClipR;
		if (!Playing || !Montage_IsPlaying(Playing) || !IsPlayingSlotAnimation(Clip, TurnSlot))
		{
			// the clip loops while the flag holds (ALS binds the player's bLoopAnimation to bRotateL / bRotateR)
			Playing = PlaySlotAnimationAsDynamicMontage(Clip, TurnSlot, 0.2f, 0.2f, RotateRate, 1000, 0.f, 0.f);
			RotateMontage = Playing;
		}
		if (Playing)
		{
			Montage_SetPlayRate(Playing, RotateRate);
		}
		// ALS scales the clip's RotationAmount by the rate too (Modify Curve, Scale)
		RotationScale = RotateRate;
	}
	else if (Playing)
	{
		// the flag is the player's bLoopAnimation in ALS: cleared, the clip plays to the end of the loop it is in (seen on
		// ALS's character: a 64 degree offset ends at 7, not at the 50 degree threshold)
		// (the dynamic montage is the clip looped many times over: the loop's own position is the montage's, modulo
		// the clip's length)
		const float Length = FMath::Max(ClipL ? ClipL->GetPlayLength() : 1.f, 0.1f);
		const float Position = FMath::Fmod(Montage_GetPosition(Playing), Length);
		if (!Montage_IsPlaying(Playing) || !bGroundedNotMoving || Position < RotatePosition || Position >= Length - 0.2f)
		{
			if (Montage_IsPlaying(Playing))
			{
				Montage_Stop(0.2f, Playing);
			}
			RotateMontage = nullptr;
		}
	}
	RotatePosition = RotateMontage.IsValid() ? FMath::Fmod(Montage_GetPosition(RotateMontage.Get()), FMath::Max(ClipL ? ClipL->GetPlayLength() : 1.f, 0.1f)) : 0.f;
}

int32 UAnimBuildALSAnimInstance::GetOverlayCount() const
{
	return OverlayLayerTable.Num() / ((OverlaySubs.Num() > 0 ? 3 : 1) * 3 * 16);
}

void UAnimBuildALSAnimInstance::SetOverlayIndex(int32 Index)
{
	const int32 Count = GetOverlayCount();
	OverlayIndex = Count > 0 ? ((Index % Count) + Count) % Count : 0;
}

void UAnimBuildALSAnimInstance::NextOverlay()
{
	SetOverlayIndex(OverlayIndex + 1);
}

void UAnimBuildALSAnimInstance::UpdateSweepLook(float DeltaSeconds, const FRotator& AimingRotation, const FRotator& ActorRotation, bool bVelocityMode,
                                                bool bHasInput)
{
	// ALS UpdateAimingValues + the AimOffsetBehaviors states. AimYaw / AimPitch are the smoothed aiming angle here
	LookPitch = AimPitch;
	LookInputAlpha = FMath::Clamp(LookInputAlpha + DeltaSeconds / (bVelocityMode ? 0.2f : -0.2f), 0.f, 1.f);
	// Look Towards Input: toward the movement input while there is one, else ahead (0.2 s between the two)
	float InputTarget = 0.5f;
	if (bVelocityMode && bHasInput && Character->GetCharacterMovement())
	{
		FRotator Delta = Character->GetCharacterMovement()->GetCurrentAcceleration().ToOrientationRotator() - ActorRotation;
		Delta.Normalize();
		InputYawOffsetTime = FMath::FInterpTo(InputYawOffsetTime, FMath::GetMappedRangeValueClamped(FVector2f(-180.f, 180.f), FVector2f(0.f, 1.f), Delta.Yaw),
		                                      DeltaSeconds, 8.f);
		InputTarget = InputYawOffsetTime;
	}
	LookInputYawTime = FMath::FInterpConstantTo(LookInputYawTime, InputTarget, DeltaSeconds, 1.f / 0.2f * FMath::Max(FMath::Abs(InputTarget - LookInputYawTime), 0.05f));
	// Look Towards Camera: ahead within +-125; past +-130 the side entered is held (the angle may wrap through 180);
	// once the aim has been on the other side for 2 s, or comes back within +-125, the side is let go
	const float Abs = FMath::Abs(AimYaw);
	const int32 Side = AimYaw < 0.f ? -1 : 1;
	if (LookBackSide == 0)
	{
		if (Abs > 130.f)
		{
			LookBackSide = Side;
			LookOtherSideTime = 0.f;
		}
	}
	else if (Abs <= 125.f)
	{
		LookBackSide = 0;
	}
	else if (Side != LookBackSide)
	{
		LookOtherSideTime += DeltaSeconds;
		if (LookOtherSideTime > 2.f)
		{
			LookBackSide = Side;
			LookOtherSideTime = 0.f;
		}
	}
	else
	{
		LookOtherSideTime = 0.f;
	}
	float Target = FMath::GetMappedRangeValueClamped(FVector2f(-180.f, 180.f), FVector2f(0.f, 1.f), AimYaw);
	if (LookBackSide < 0)
	{
		Target = FMath::GetMappedRangeValueClamped(FVector2f(0.f, 180.f), FVector2f(0.5f, 0.f), Abs);
	}
	else if (LookBackSide > 0)
	{
		Target = FMath::GetMappedRangeValueClamped(FVector2f(0.f, 180.f), FVector2f(0.5f, 1.f), Abs);
	}
	// a change of side crosses the whole sweep: over about a second (ALS's 1.0-1.5 s custom blends); else it follows
	// (the target itself jumps when a held side is let go or changed: 35 degrees of shoulder yaw in one frame on the
	// look route. The aim is already smoothed, so following at up to 3 sweeps / s loses nothing)
	LookYawTime = FMath::FInterpConstantTo(LookYawTime, Target, DeltaSeconds, FMath::Abs(Target - LookYawTime) > 0.25f ? 1.f : 3.f);
}

void UAnimBuildALSAnimInstance::UpdateInAirValues(const FVector& Velocity)
{
	FallSpeed = Velocity.Z;
	// ALS CalculateLandPrediction: sweep the capsule along the velocity; 1 when the ground is close
	LandPrediction = 0.f;
	if (FallSpeed >= -200.f)
	{
		return;
	}
	const UCapsuleComponent* Capsule = Character->GetCapsuleComponent();
	FVector Dir = Velocity;
	Dir.Z = FMath::Clamp(Velocity.Z, -4000.f, -200.f);
	Dir.Normalize();
	const FVector Start = Capsule->GetComponentLocation();
	const FVector End = Start + Dir * FMath::GetMappedRangeValueClamped(FVector2f(0.f, -4000.f), FVector2f(50.f, 2000.f), Velocity.Z);
	FCollisionQueryParams Params(SCENE_QUERY_STAT(AnimBuildALSLand), false, Character);
	FHitResult Hit;
	if (GetWorld()->SweepSingleByChannel(Hit, Start, End, FQuat::Identity, ECC_Visibility,
	                                     FCollisionShape::MakeCapsule(Capsule->GetUnscaledCapsuleRadius(), Capsule->GetUnscaledCapsuleHalfHeight()), Params)
		&& Character->GetCharacterMovement()->IsWalkable(Hit))
	{
		LandPrediction = 1.f - Hit.Time;
	}
}

void UAnimBuildALSAnimInstance::TurnInPlaceCheck(float DeltaSeconds, const FRotator& AimingRotation, const FRotator& ActorRotation, float AimYawRate)
{
	FRotator Delta = AimingRotation - ActorRotation;
	Delta.Normalize();
	const float Angle = Delta.Yaw;
	// ALS TurnInPlaceCheck: the aim stays past the minimum angle, slowly, for a delay that shrinks with the angle
	if (FMath::Abs(Angle) <= TurnCheckMinAngle || AimYawRate >= AimYawRateLimit)
	{
		TurnElapsedDelay = 0.f;
		return;
	}
	TurnElapsedDelay += DeltaSeconds;
	// ALS maps the angle (45..180) onto MinAngleDelay..MaxAngleDelay (0..0.75 s), and it maps the signed angle
	// (ALSCharacterAnimInstance.cpp TurnInPlaceCheck passes AimingAngle.X, not its absolute value): a turn to the right
	// waits 0.25 s at 90 degrees, a turn to the left clamps to 0 and starts at once. Measured on ALS's character: right 90
	// starts turning after 0.6 s, left 150 after 0.25 s. Kept as ALS has it; mapping the absolute angle made our left
	// turns 0.4-0.6 s later than ALS's
	const float Delay = FMath::GetMappedRangeValueClamped(FVector2f(TurnCheckMinAngle, 180.f), FVector2f(TurnMinAngleDelay, TurnMaxAngleDelay), Angle);
	if (TurnElapsedDelay <= Delay)
	{
		return;
	}
	// ALS TurnInPlace: 90 or 180 clip by the angle; the clip's RotationAmount curve turns the actor (AAnimBuildALSCharacter)
	const bool bBig = !bIsCrouching && FMath::Abs(Angle) >= Turn180Threshold && TurnLeft180 && TurnRight180;
	UAnimSequenceBase* Clip = bBig ? (Angle < 0.f ? TurnLeft180 : TurnRight180) : (Angle < 0.f ? TurnLeft90 : TurnRight90);
	if (bIsCrouching)
	{
		// ALS (CLF) TurnIP: the crouch clips (its crouch has 90-degree ones; a bigger turn stretches them)
		Clip = Angle < 0.f ? CrouchTurnLeft90.Get() : CrouchTurnRight90.Get();
	}
	if (!Clip || IsPlayingSlotAnimation(Clip, TurnSlot))
	{
		return;
	}
	PlaySlotAnimationAsDynamicMontage(Clip, TurnSlot, TurnBlendInTime, 0.2f, TurnPlayRate, 1, 0.f, 0.f);
	// ALS TurnInPlace step 4 (ScaleTurnAngle): stretch the clip's rotation to the angle actually needed. Without it a
	// 103-degree turn on the 90 clip stopped 16 degrees short, under the 45-degree threshold for another turn
	const float Animated = bBig ? TurnAnimatedAngle180 : TurnAnimatedAngle90;
	RotationScale = (Animated > 0.f ? FMath::Abs(Angle) / Animated : 1.f) * TurnPlayRate;
	TurnElapsedDelay = 0.f;
}

bool UAnimBuildALSAnimInstance::IsTurnOrTransitionPlaying() const
{
	for (const UAnimSequenceBase* Clip : {TurnLeft90.Get(), TurnRight90.Get(), TurnLeft180.Get(), TurnRight180.Get(), TransitionL.Get(), TransitionR.Get(),
	                                      CrouchTurnLeft90.Get(), CrouchTurnRight90.Get(), StandToCrouch.Get(), CrouchToStand.Get()})
	{
		if (Clip && IsPlayingSlotAnimation(Clip, TurnSlot))
		{
			return true;
		}
	}
	return false;
}

void UAnimBuildALSAnimInstance::DynamicTransitionCheck(float DeltaSeconds)
{
	// ALS DynamicTransitionCheck (standing, Enable_Transition): a locked foot left far from where the pose wants it steps
	// over with the other side's transition clip, played from its second half so only that foot moves; re-trigger 0.1 s
	TransitionCooldown = FMath::Max(0.f, TransitionCooldown - DeltaSeconds);
	TimeStanding += DeltaSeconds;
	if (TimeStanding < StopSettleTime || LandTime < LandDuration || bIsCrouching || CrouchAlpha > 0.01f)
	{
		return;
	}
	// ALS CanDynamicTransition: Enable_Transition >= 0.99. The idle carries 1; ALS's stops and transitions subtract it
	// until their feet settle. Without the gate a transition fired the moment a stop began
	if (!TransitionL || !TransitionR || TransitionCooldown > 0.f || IsAnyMontagePlaying() || !GetOwningComponent()
		|| IKFootBoneL.IsNone() || IKFootBoneR.IsNone() || CurveOr(NAME_Enable_Transition, 1.f) < 0.99f)
	{
		return;
	}
	const float DL = FVector::Dist(GetOwningComponent()->GetSocketTransform(IKFootBoneL, RTS_Component).GetLocation(), IdleFootTargetL);
	const float DR = FVector::Dist(GetOwningComponent()->GetSocketTransform(IKFootBoneR, RTS_Component).GetLocation(), IdleFootTargetR);
	UAnimSequenceBase* Clip = DL > DynamicTransitionThreshold ? TransitionR.Get() : (DR > DynamicTransitionThreshold ? TransitionL.Get() : nullptr);
	if (Clip)
	{
		PlaySlotAnimationAsDynamicMontage(Clip, TurnSlot, 0.2f, 0.2f, TransitionPlayRate, 1, 0.f, TransitionStartTime);
		TransitionCooldown = 0.1f;
	}
}
