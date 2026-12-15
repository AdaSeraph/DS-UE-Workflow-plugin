// Parent class for motion-matching AnimBlueprints built by tools/anim-build. Each update it computes a small
// locomotion state, evaluates DatabaseChooser with itself as context (the chooser's columns bind to the state
// properties below) and hands the chosen databases to every Motion Matching node of the graph — what GASP does
// in its ABP's Update_MotionMatching function, without a Blueprint graph. It also feeds the real movement to the
// warping nodes (Stride: LocomotionSpeed; Orientation: LocomotionDirection), so the AnimGraph needs no pin bindings,
// and switches Offset Root Bone's translation settings by state as GASP's bound functions do (those properties
// must be marked always dynamic on the node, or the change is ignored). L5: in-air / landed state for the jump
// databases, and a search interrupt on take-off and touch-down. Actions (AnimBuildActions.h): with an action component
// on the pawn, its active phase drives the chooser's ActionPhase column, the interrupt on entering a phase, the phase's
// blend time and whether the overlay stays on; the jump runs through it (build/build_action.py, actions.json).
#pragma once

#include "CoreMinimal.h"
#include "Animation/TrajectoryTypes.h"
#include "PoseSearch/PoseSearchTrajectoryLibrary.h"
#include "Animation/AnimInstance.h"
#include "AnimBuildMotionMatchingAnimInstance.generated.h"

class UChooserTable;
class UAnimSequenceBase;

UCLASS(Blueprintable)
class ANIMBUILDRUNTIME_API UAnimBuildMotionMatchingAnimInstance : public UAnimInstance
{
	GENERATED_BODY()

public:
	UAnimBuildMotionMatchingAnimInstance();

	/** Chooser whose results are PoseSearch databases; several rows may match, the node then searches their union. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Motion Matching")
	TObjectPtr<UChooserTable> DatabaseChooser;

	/** Horizontal speed of the owner (cm/s). */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "State")
	float Speed2D = 0.f;

	/** The speed the database chooser bands on: Speed2D, except through a pivot, where it stays the speed the pivot
	 *  began at. GASP picks its databases by gait, which a reversal does not change; banded on the speed, a run
	 *  reversal braked through the walk band and cut from the run pivots to the walk pivots (hand test 2026-11-15). */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "State")
	float ChooserSpeed = 0.f;

	/** The movement component is accelerating (movement input present). */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "State")
	bool bIsMoving = false;

	/** Which base pose the layering measures the locomotion against: 0 stand idle, 1 stand move, 2 crouch idle,
	 *  3 crouch move (GASPALS' SM_BasePoses). */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "State")
	int32 BaseState = 0;

	/** The character is crouched (ACharacter::bIsCrouched): the chooser's stance column. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "State")
	bool bIsCrouched = false;

	/**
	 * GASP's ShouldTurnInPlace: slow (Speed2D < TurnInPlaceMaxSpeed) and the facing the character is turning to is at
	 * least TurnInPlaceAngle off the actor (controller-desired rotation, or AAnimBuildCharacter rotating in place
	 * while aiming). The chooser offers the TurnInPlace database only then; offered whenever standing, the search
	 * picked turn clips with nothing to turn to and the feet stepped in place (2026-11-09).
	 */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "State")
	bool bShouldTurnInPlace = false;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "State")
	float TurnInPlaceAngle = 50.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "State")
	float TurnInPlaceMaxSpeed = 50.f;

	/** Moving, accelerating along the velocity and still below StartSpeedRatio of the max speed. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "State")
	bool bIsStarting = false;

	/** Moving with acceleration pointing more than PivotAngle away from the velocity. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "State")
	bool bIsPivoting = false;

	/** The movement component is falling (jumping or dropping). */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "State")
	bool bIsInAir = false;

	/** Touched down within the last LandHoldTime, falling slower / faster than HeavyLandSpeed. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "State")
	bool bJustLandedLight = false;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "State")
	bool bJustLandedHeavy = false;

	/** Downward speed (cm/s) from which a landing is heavy. GASP declares -500 (HeavyLandSpeedThreshold). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "State")
	float HeavyLandSpeed = 500.f;

	/**
	 * How long the landed flags stay set (s). GASP's are true for one frame and its node interrupts on the database
	 * change; held here so the landing clip is still searchable on the frames after touch-down.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "State")
	float LandHoldTime = 0.3f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "State")
	float StartSpeedRatio = 0.8f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "State")
	float PivotAngle = 110.f;

	/**
	 * PivotAngle while the body turns to its movement (capsule turning at once): GASP's IsPivoting compares the
	 * future and the current velocity at ~45 deg for OrientToMovement, so a 90 deg turn offers the Pivots database
	 * (Turn_090, Box, Diamond clips). At 110 a 90 deg turn turned the mesh over a loop with no step (hand test
	 * 2026-11-17).
	 */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "State")
	float TurnToMovementPivotAngle = 45.f;

	/**
	 * Turning to the movement, the pivot lasts while the mesh's root is still this far (deg) off the capsule, as
	 * GASPALS offers its Pivots alone until the mesh has come round. Off by default (1000): without GASP's per-sample
	 * Steering the offset did not resolve and the turn never ended, or the mesh kept facing the old way (2026-11-18).
	 */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "State")
	float PivotRootYawThreshold = 1000.f;

	/** The root bone's component-space yaw: Offset Root Bone's remaining rotation offset (last evaluated pose). */
	UPROPERTY(Transient, BlueprintReadOnly, Category = "State")
	float MeshRootYawOffset = 0.f;

	/** Turning to the movement, the turn clip picked at a pivot's start drives the mesh's rotation this long (s). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "State")
	float TurnClipAccumulateTime = 0.f;

	/** Interrupt the playing clip when a pivot starts (GASP interrupts on a MovementDirection change). Off: see above. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "State")
	bool bInterruptOnPivotStart = true;

	/** The ABP has GASP's per-sample steering chain (build_mm.py): Offset Root Bone accumulates on the ground, as GASP. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "AnimBuild|Motion Matching")
	bool bSampleSteering = true;

	/** The last velocity with any speed, ground plane (GASP's LastNonZeroVelocity: per-sample orientation warping). */
	FVector LastNonZeroVelocity = FVector::ForwardVector;

	/** Where the mesh should face, world (GASP's Get_DesiredFacing: the per-sample steering target): the mesh
	 *  component's own rotation, which the capsule sets; Offset Root Bone's offset is not in it. */
	FQuat DesiredFacing = FQuat::Identity;

	/**
	 * GASP's states (ABP_SandboxCharacter, read 2026-11-19) instead of this build's own: the trajectory generated as
	 * GASP's Update_Trajectory (history 30, 15 predictions every 0.1 s, the Idle / Moving generation data) and fed to
	 * the Pose History node; IsMoving = future velocity (0.4-0.5 s) and input acceleration non-zero; IsStarting =
	 * moving, future speed >= speed + 100, not in a pivot clip; IsPivoting = moving and the trajectory turning
	 * >= 45 deg (turning to the movement) / 30 (strafing); ShouldTurnInPlace = the mesh 50 deg off the capsule while
	 * aiming or on the frame movement stops; interrupt on movement state, movement mode, or gait / stance on the
	 * ground. Off: the 11-07 .. 11-18 rules.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "AnimBuild|Motion Matching")
	bool bGaspStates = true;

	/** GASP's TrajectoryGenerationData_Idle / _Moving (Speed2D > 0 picks Moving). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "AnimBuild|Motion Matching")
	FPoseSearchTrajectoryData TrajectoryDataIdle;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "AnimBuild|Motion Matching")
	FPoseSearchTrajectoryData TrajectoryDataMoving;

	/** GASP's gait, from the input (walk / run / sprint), for the chooser. */
	UPROPERTY(Transient, BlueprintReadOnly, Category = "State")
	bool bGaitWalk = false;

	UPROPERTY(Transient, BlueprintReadOnly, Category = "State")
	bool bGaitRun = false;

	UPROPERTY(Transient, BlueprintReadOnly, Category = "State")
	bool bGaitSprint = false;

	/** GASP's Trj_FutureVelocity: the trajectory's velocity 0.4-0.5 s ahead. */
	UPROPERTY(Transient, BlueprintReadOnly, Category = "State")
	FVector TrjFutureVelocity = FVector::ZeroVector;

	/** GASP's trajectory (Update_Trajectory), fed to the Pose History; readable for comparisons (pie_test.py --mm-probe). */
	UPROPERTY(Transient, VisibleAnywhere, BlueprintReadOnly, Category = "State")
	FTransformTrajectory GaspTrajectory;
	float DesiredControllerYawLastUpdate = 0.f;

	bool bWasPivoting = false;
	float TimeSincePivotStart = 1e6f;

	/**
	 * bIsPivoting stays set this long after the reversal is detected (while moving). A CMC reversal brakes through zero
	 * and the capsule turns in ~0.2 s, so the raw condition left the Pivots database after 0.2 s and a pivot clip
	 * entered mid-turn lost to the loops half way (2026-11-09). GASP's state machine gives a Pivot-tagged clip 0.5 s
	 * before a re-transition.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "State")
	float PivotHoldTime = 0.5f;

	/** A pivot clip, once picked, plays on while the pivot lasts instead of being searched against every frame. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Motion Matching")
	bool bHoldPivotSelection = true;

	/**
	 * Motion Matching blend times by movement mode, GASP's Get_MMBlendTime: on the ground 0.5 s, just landed 0.2 s,
	 * in the air 0.15 s while rising faster than JumpBlendRiseSpeed, else 0.5 s. Written to the node each update
	 * (its BlendTime is not folded). Zero leaves the node's own value.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "AnimBuild|Motion Matching")
	float GroundBlendTime = 0.5f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "AnimBuild|Motion Matching")
	float LandBlendTime = 0.2f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "AnimBuild|Motion Matching")
	float JumpBlendTime = 0.15f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "AnimBuild|Motion Matching")
	float JumpBlendRiseSpeed = 100.f;

	/** The Motion Matching node plays a clip of a Pivots database (last update). */
	bool bPivotClipPlaying = false;

	/** The Motion Matching node plays a clip of a TurnInPlace database (last update). */
	bool bTurnInPlaceClipPlaying = false;

	/** GASP's EnableSteering (moving or in the air), bound to its first per-sample Steering node (a property binding,
	 *  not a pin link). Always on, the standing mouse turn was steered round and never reached the 50 deg turn-in-place
	 *  offset (2026-11-19). The second node follows bTurnInPlaceClipPlaying (the driver). */
	bool SteeringEnabled() const { return bIsMoving || bIsInAir; }


	/** Offset Root Bone translation halflife while moving on ground / otherwise (GASP: 0.3 / 0.1 s). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Offset Root")
	float OffsetRootMovingHalflife = 0.3f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Offset Root")
	float OffsetRootIdleHalflife = 0.1f;

	/**
	 * ALS-GASP overlay state: the pose (an AnimSequence from the pack) every AnimBuild Layering node layers over the
	 * locomotion, and the time to sample it at. None keeps the node's built-in overlay. A change crossfades.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Overlay")
	TObjectPtr<UAnimSequenceBase> OverlayPose;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Overlay")
	float OverlayPoseTime = 0.f;

	/** OverlayPose's idle variant (GASPALS' _Idle pose), shown while BaseState is idle; None: OverlayPose always. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Overlay")
	TObjectPtr<UAnimSequenceBase> OverlayPoseIdle;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Overlay")
	float OverlayPoseIdleTime = 0.f;

	/** OverlayPose's crouched poses, moving and still (GASPALS' Pose_<Overlay>_Crouch_<Mode>); None: the standing ones. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Overlay")
	TObjectPtr<UAnimSequenceBase> OverlayPoseCrouch;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Overlay")
	TObjectPtr<UAnimSequenceBase> OverlayPoseCrouchIdle;

	/** Crossfade for the next overlay change (GASPALS' state machine: 0.2 into aiming, 0.5 back to ready, 0.75 to
	 *  relaxed; 0.1 between gait poses). <= 0: the layering node's own OverlayBlendTime. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Overlay")
	float OverlayBlendTime = 0.f;

	/**
	 * Hand IK strength (GASPALS: Blend Poses by bool on IsSlotActive(DefaultSlot) || InAir, off in 0.1 s, back in
	 * 0.2 s): 0 while a montage plays or in the air, so the off hand follows the jump or the action instead of the prop.
	 */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Overlay")
	float HandIKAlpha = 1.f;

	/** GASP's Get_LeanAmount.X: the acceleration across the facing, normalized by the max acceleration (or braking),
	 *  scaled 0.5..1 over Speed2D 200..500; and its alpha, IsMoving over 0.2 s (the layering node's lean). */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Overlay")
	float LeanAmount = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Overlay")
	float LeanAlpha = 0.f;

	/** How fast the lean may change, per second (the lean blend space's TargetWeightInterpolationSpeedPerSec). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Overlay")
	float LeanWeightSpeed = 2.f;

	/** The overlay base style's poses (stand idle, stand move, crouch idle, crouch move: GASPALS' ABP_OverlayBase_<Style>);
	 *  empty: none. Every AnimBuild Layering node takes them. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Overlay")
	TArray<TObjectPtr<UAnimSequenceBase>> OverlayStylePoses;

	/** The overlay's aim sweeps (GASPALS' AO_<Overlay>_Stand_Sweep / _Crouch_Sweep), applied while bOverlayAiming
	 *  (AimSweepAlpha: in over 0.2 s, out over 0.5 s, as the overlay mode's own blends). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Overlay")
	TObjectPtr<UAnimSequenceBase> OverlayAimSweep;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Overlay")
	TObjectPtr<UAnimSequenceBase> OverlayAimSweepCrouch;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Overlay")
	bool bOverlayAiming = false;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Overlay")
	float AimSweepAlpha = 0.f;

	/** Overlay strength, 0 = locomotion only. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Overlay")
	float OverlayAlpha = 1.f;

	/**
	 * Aim (ALS rotation mode Aiming / Looking Direction): the view direction relative to the actor, clamped to
	 * MaxAimYaw / MaxAimPitch and spread over the layering node's spine bones. Off: 0.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Overlay")
	bool bAim = false;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Overlay")
	float MaxAimYaw = 90.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Overlay")
	float MaxAimPitch = 60.f;

	/** How fast AimYaw / AimPitch follow the view (ALS' smoothed aiming rotation, interp speed 10); also eases them
	 *  in and back to 0 when bAim turns on and off. 0 follows at once. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Overlay")
	float AimInterpSpeed = 10.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Overlay")
	float AimYaw = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Overlay")
	float AimPitch = 0.f;

	/**
	 * The action phase the chooser follows (UAnimBuildActionComponent::ActiveChooserId; 0: no action phase, the
	 * locomotion rows). A float so a float-range chooser column can bind to it: rows match "k-0.5,k+0.5".
	 */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Actions")
	float ActionPhase = 0.f;

	/** The active action and phase (for tests and debugging). */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Actions")
	FName ActionName;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Actions")
	FName ActionPhaseName;

	/** The overlay's weight under actions: 0 while an action that does not allow the overlay runs (in 0.15 s, back in
	 *  0.25 s), multiplied into OverlayAlpha. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Actions")
	float ActionOverlayAlpha = 1.f;

	/** Names of the databases chosen on the last update, comma separated (for tests and debugging). */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Debug")
	FString ChosenDatabases;

	/** The clip motion matching played on the last update (for tests and debugging). */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Debug")
	FString PlayingAnim;

	/** Where in PlayingAnim the last update's pick was (seconds). */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Debug")
	float PlayingAnimTime = 0.f;

protected:
	virtual void NativeUpdateAnimation(float DeltaSeconds) override;

private:
	/** Seconds since touch-down, and the vertical speed on the last falling update. */
	float TimeSinceLanded = 1e6f;
	float TimeSincePivot = 1e6f;
	float PivotEntrySpeed = 0.f;
	float LastFallSpeed = 0.f;
	/** In-air / landed state of the previous update: a change interrupts the motion-matching search. */
	uint8 LastAirState = 0;
	FVector LastVelocity = FVector::ZeroVector;
	bool bWasMoving = false;
	bool bWasCrouched = false;
	int32 LastGait = 0;
};
