// Parent class for ALS-style AnimBlueprints built by tools/anim-build (build_als.py). It computes every value ALS's
// AnimGraph reads (ALS-Community UALSCharacterAnimInstance, MIT: velocity blend, stride blend, play rate, lean, aiming,
// foot locking, foot offsets, pelvis offset, in-air values, turn in place) from the owning ACharacter, and from
// AAnimBuildALSCharacter when the owner is one (gait, rotation mode, stance). Everything is a flat UPROPERTY so the
// generated graph binds node pins and transition rules to it by name; there is no event graph.
//
// Curves: ALS authors Enable_FootIK_*, FootLock_*, Layering_*, RotationAmount on every clip (its Create_Curves
// modifiers). Here a curve the playing pose carries wins; a missing one falls back to the default noted on each value,
// so a pack without ALS curves still works and build_als.py adds the ones it can compute (foot lock, rotation amount).
#pragma once

#include "CoreMinimal.h"
#include "Animation/AnimInstance.h"
#include "AnimBuildALSAnimInstance.generated.h"

class ACharacter;
class UAnimSequenceBase;
class AAnimBuildALSCharacter;

UCLASS(Blueprintable)
class ANIMBUILDRUNTIME_API UAnimBuildALSAnimInstance : public UAnimInstance
{
	GENERATED_BODY()

public:
	// ---- configuration (set by the builder from the pack) ----

	/** Root speed (cm/s) of the walk / run / sprint / crouch cycles; 0 = the pack has none (ALS: AnimatedWalkSpeed...). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float AnimatedWalkSpeed = 150.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float AnimatedRunSpeed = 350.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float AnimatedSprintSpeed = 0.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float AnimatedCrouchSpeed = 0.f;

	/**
	 * Floor of the stride blend (ALS's StrideBlend_N_Walk / _Run curves, StrideCurveWalk / StrideCurveRun, start at 0.2).
	 * The stride axis blends a cycle toward its zero-stride pose, so a slow walk takes short steps instead of playing
	 * the full stride in slow motion.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float MinStrideBlend = 0.2f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float VelocityBlendInterpSpeed = 12.f;

	/**
	 * ALS's StrideBlend_N_Walk / _Run curves (ALS-Community data assets), sampled every 50 cm/s from 0 at ALS's own
	 * animated speeds (walk 150, run 350); applied at speed x 150 / AnimatedWalkSpeed (x 350 / AnimatedRunSpeed).
	 */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	TArray<float> StrideCurveWalk = {0.2f, 0.45f, 0.9f, 1.f};

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	TArray<float> StrideCurveRun = {0.2f, 0.22f, 0.28f, 0.4f, 0.57f, 0.77f, 0.93f, 1.f};

	/**
	 * Each direction's cycle speed over the forward one, F / B / L / R (1 = ALS: one speed for every direction). The
	 * animated speed is their blend by VelocityBlend, so a pack that strafes slower than it runs forward (GASP: run
	 * B 0.6, L / R 0.7) plays its strafes at their own speed instead of ~1.5x too slowly.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	TArray<float> DirSpeedWalk = {1.f, 1.f, 1.f, 1.f};

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	TArray<float> DirSpeedRun = {1.f, 1.f, 1.f, 1.f};

	/**
	 * ALS's YawOffset_FB / YawOffset_LR curves (ALS-Community data), sampled every 15 degrees of (velocity yaw - aim yaw)
	 * from -180: in looking direction the body turns partway toward the travel direction (+-45 on the diagonals) instead of
	 * facing the camera exactly. Weighted by VelocityBlend into YawOffset, which AAnimBuildALSCharacter adds to its target.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	TArray<float> YawOffsetCurveF = {0.0f, 15.0f, 30.0f, 45.0f, 60.0f, 30.0f, 0.0f, -30.0f, -60.0f, -45.0f, -30.0f, -15.0f, 0.0f, 15.0f, 30.0f, 45.0f, 60.0f, 30.0f, 0.0f, -30.0f, -60.0f, -45.0f, -30.0f, -15.0f, 0.0f};

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	TArray<float> YawOffsetCurveB = {0.0f, 15.0f, 30.0f, 45.0f, 60.0f, 30.0f, 0.0f, -30.0f, -60.0f, -45.0f, -30.0f, -15.0f, 0.0f, 15.0f, 30.0f, 45.0f, 60.0f, 30.0f, 0.0f, -30.0f, -60.0f, -45.0f, -30.0f, -15.0f, 0.0f};

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	TArray<float> YawOffsetCurveL = {0.0f, -15.0f, -30.0f, -45.0f, -30.0f, -15.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, -15.0f, -30.0f, -45.0f, -30.0f, -15.0f, 0.0f, 15.0f, 30.0f, 45.0f, 30.0f, 15.0f, 0.0f};

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	TArray<float> YawOffsetCurveR = {0.0f, -15.0f, -30.0f, -45.0f, -30.0f, -15.0f, 0.0f, 15.0f, 30.0f, 45.0f, 30.0f, 15.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 15.0f, 30.0f, 45.0f, 30.0f, 15.0f, 0.0f};

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float GroundedLeanInterpSpeed = 4.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float SmoothedAimingRotationInterpSpeed = 10.f;

	/** How fast the gait blend follows the actual gait (1 walk, 2 run, 3 sprint); ALS blends its gait states ~0.25 s. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float GaitBlendInterpSpeed = 8.f;

	/** IK foot bones the foot locking and offsets move (ALS: ik_foot_l / ik_foot_r), and the root they trace from. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	FName IKFootBoneL;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	FName IKFootBoneR;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	FName RootBone = TEXT("root");

	/** Height of the IK foot bone above the floor in the reference pose (ALS: FootHeight 13.5). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float FootHeight = 13.5f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float IKTraceDistanceAboveFoot = 50.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float IKTraceDistanceBelowFoot = 45.f;

	/** Degrees the spine leans at a lean amount of 1, split over the spine bones (procedural stand-in for ALS's lean
	 *  additives; ALS's are ~10-15 degrees). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float LeanDegrees = 10.f;

	/** Length (s) of the landing reaction (the land clip's), and the fall speeds mapped to a light .. full landing. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float LandDuration = 0.6f;

	/**
	 * ALS's in-air and landing states, as read from ALS_AnimBP's graph (Main Movement States: Jump / Fall / Land / Land
	 * Movement). The builder turns this on when the pack has the clips, and gives their lengths.
	 *   Jump: a take-off clip by the foot behind (Jump Left / Right Foot), walk and run variants blended by speed
	 *         (200..500), played at JumpPlayRate (speed 0..600 -> 1.2..1.5); at its end the jump loop over 0.2 s and
	 *         the flail over 1 s.
	 *   Fall (air entered without a jump): fall loop -> fast fall loop by fall speed (0..-1000), -> flail (-500..-3000).
	 *   Both: an in-air lean additive, and a blend toward the landing pose by LandPrediction.
	 *   Land (no input, standing): the land clip in full, light -> heavy by |fall speed| 500..1000, out over 0.8 s.
	 *   Land Movement (input held): the land additive at half weight, heavy share by |fall speed| 750..1500 -> 0..0.75.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	bool bAirDetail = false;
	/** Length (s) of the take-off clips, and where the walk variant starts (ALS: 0.12 s). 0 = no take-off clips. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float JumpStartLength = 0.f;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float JumpWalkStartTime = 0.12f;
	/** Lengths (s) of the full-body land clip and of the land additive; 0 = the pack has none. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float LandFullLength = 0.f;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float LandMoveLength = 0.f;
	/**
	 * ALS's curve assets, sampled: LandPredictionCurve over the sweep's hit time 0..1 (step 0.05), LeanInAirCurve over the
	 * fall speed -2000..2000 (step 100). Empty: 1 - time, and 1.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	TArray<float> LandPredictionKeys;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	TArray<float> LeanInAirKeys;

	/**
	 * ALS RotateInPlace (Aiming, standing): looping rotate clips (ALS_N_Rotate_L90 / R90) while the aim is past
	 * +-50 degrees, their play rate and RotationAmount scaled by RotateRate (aim yaw rate 90..270 deg/s -> 1.15..3).
	 */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	TObjectPtr<UAnimSequenceBase> RotateLeft;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	TObjectPtr<UAnimSequenceBase> RotateRight;
	/**
	 * ALS (CLF) Rotate Left / Right: the crouch's own rotate clips (ALS_CLF_Rotate_L90 / R90). Without them a crouched
	 * aiming turn played the standing rotate and the character stood up while it turned (manual test, 2026-11-17); with
	 * none in the pack, the crouch turn clips stand in.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	TObjectPtr<UAnimSequenceBase> CrouchRotateLeft;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	TObjectPtr<UAnimSequenceBase> CrouchRotateRight;
	/** The rotate clips for the current stance (the crouch's when crouched). */
	UAnimSequenceBase* GetRotateClip(bool bLeft) const;
	/**
	 * The look is ALS's aim offset (its AimOffsetBehaviors layer): a blend space of look sweeps evaluated at LookPitch
	 * and LookYawTime, added in mesh space. When set, the procedural spine / head look stays at 0.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	bool bSweepLook = false;

	/** Where the land clip touches down (s): a clip that starts in the air plays from there. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float LandClipStart = 0.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	FVector2D LandFallSpeedRange = FVector2D(300.f, 1000.f);

	/** Largest look toward the camera (deg, whole spine) before turn in place takes over. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float MaxLookYaw = 75.f;

	/** Share of the look the spine takes; the rest goes to the neck / head bones (ALS's look sweeps are head-led). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float LookSpineShare = 0.35f;

	/** Neck / head bones the rest of the look is split over (0 = the spine takes all of it). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	int32 NumHeadBones = 0;

	/** How fast the look toward the camera follows (ALS smooths its aiming rotation at 10 and blends its look states). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float LookInterpSpeed = 6.f;

	/** Degrees the spine leans sideways at a lean amount of 1 (into a turn; ALS's own leans ~8 degrees in a 90-degree bend). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float LeanDegreesSide = 10.f;

	/**
	 * Share of the procedural lean put on the pelvis (the rest bends the spine); leg IK keeps the feet planted, so the
	 * whole body banks as ALS's full-body lean poses do (in a turn ALS rolls its hips 2-5 deg). 0 bent only the spine:
	 * hips level, shoulders rolled 7-12 deg into every turn. The builder sets it for packs without lean poses.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float LeanPelvisShare = 0.f;

	/** Spine bones the lean and the looking-direction spine rotation are split over (ALS: AimingAngle / 4). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	int32 NumSpineBones = 4;

	/** Turn-in-place clips (ALS TurnInPlaceValues N_TurnIP_*); played on TurnSlot as dynamic montages. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	TObjectPtr<UAnimSequenceBase> TurnLeft90;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	TObjectPtr<UAnimSequenceBase> TurnRight90;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	TObjectPtr<UAnimSequenceBase> TurnLeft180;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	TObjectPtr<UAnimSequenceBase> TurnRight180;

	/** Yaw (deg) the turn clips turn; RotationScale stretches the curve to the real turn angle. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float TurnAnimatedAngle90 = 90.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float TurnAnimatedAngle180 = 180.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	FName TurnSlot = TEXT("DefaultSlot");

	/**
	 * Blend-in of the turn-in-place montage (ALS: 0.2 s). The builder shortens it to the turn clips' rotation onset: a
	 * clip that turns from its first frame (GASP: 12 deg in frame 0, 65 % within 0.2 s) loses that rotation to the
	 * blend weight, and the character stopped ~18 % short of every turn.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float TurnBlendInTime = 0.2f;

	/** ALS TurnInPlaceValues: TurnCheckMinAngle 45, Turn180Threshold 130, AimYawRateLimit 50, delay 0..0.75 s. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float TurnCheckMinAngle = 45.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float Turn180Threshold = 130.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float AimYawRateLimit = 50.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float TurnMinAngleDelay = 0.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float TurnMaxAngleDelay = 0.75f;

	/**
	 * Play rate of the turn clips (ALS TurnInPlaceValues N_TurnIP_*.PlayRate = 1.2); RotationScale is multiplied by it
	 * (ALS TurnInPlace step 4). At 1.0 the body turned on the curve's schedule while the feet stepped 20 % late.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float TurnPlayRate = 1.2f;

	/**
	 * ALS dynamic transitions: standing, a locked IK foot farther than DynamicTransitionThreshold from where the idle
	 * pose puts it steps over with a one-foot transition clip (left foot -> TransitionR, right -> TransitionL, as ALS's
	 * DynamicTransitionCheck), played from TransitionStartTime at TransitionPlayRate. None = the pack has none.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	TObjectPtr<UAnimSequenceBase> TransitionL;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	TObjectPtr<UAnimSequenceBase> TransitionR;

	/** The idle pose's IK feet (component space): ALS's VB foot_target_l / _r. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	FVector IdleFootTargetL = FVector::ZeroVector;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	FVector IdleFootTargetR = FVector::ZeroVector;

	/** ALS Config.DynamicTransitionThreshold 8 cm (ALS mannequin; the builder scales it by the pelvis height). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float DynamicTransitionThreshold = 8.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float TransitionStartTime = 0.8f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float TransitionPlayRate = 1.5f;

	/**
	 * Seconds standing before dynamic transitions may fire: the stop state's length (ALS checks them only in Not
	 * Moving, after its stop states). The landing reaction (LandDuration) holds them off too.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float StopSettleTime = 0.f;

	/** Crouch turn-in-place clips (ALS CLF_TurnIP_*); crouched, a turn without one does not play. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Config")
	TObjectPtr<UAnimSequenceBase> CrouchTurnLeft90;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Config")
	TObjectPtr<UAnimSequenceBase> CrouchTurnRight90;
	/**
	 * Stance-change clips (ALS_N_to_CLF / ALS_CLF_to_N, ALS's (N)->(CLF) Transition states), played on TurnSlot when the
	 * stance changes while standing still; moving, the two stances' cycles just blend.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Config")
	TObjectPtr<UAnimSequenceBase> StandToCrouch;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Config")
	TObjectPtr<UAnimSequenceBase> CrouchToStand;
	/** How fast the stance blend follows the stance (ALS blends its stance states over ~0.2 s). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Config")
	float StanceInterpSpeed = 10.f;
	/**
	 * Length (s) of the acceleration detail additive (ALS_N_LocoDetail_Accel_*, 1 s), 0 = the pack has none. It plays
	 * once from the start of a run (ALS's Run Start / Walk->Run detail states), in the direction of travel.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Config")
	float AccelDuration = 0.f;
	/**
	 * How ALS's (N) Locomotion Detail plays that additive (read from ALS_AnimBP's graph): at 1.25x, from 0.15 s when a
	 * run starts from a stand (Run Start), from 0.1 s when a walk becomes a run (Walk->Run), from 0.25 s on a pivot
	 * (First / Second Pivot); in over 0.1 s, out over 0.2 s.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Config")
	float AccelPlayRate = 1.25f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Config")
	float AccelStartRun = 0.15f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Config")
	float AccelStartWalkToRun = 0.1f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Config")
	float AccelStartPivot = 0.25f;
	/**
	 * ALS OnPivot: a reversal of the travel direction (its Directional States' F <-> B and L <-> R transitions fire
	 * the Pivot notify) below this speed is a pivot (Config.TriggerPivotSpeedLimit, 200).
	 */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Config")
	float TriggerPivotSpeedLimit = 200.f;
	/** Seconds the ragdoll's last pose takes to blend out into the get-up (ALS's Blend Out Pose state). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Config")
	float RagdollBlendOutTime = 0.4f;
	/** Per-part overlay weights when the overlay pose has no Layering_* curves (legs and pelvis 0: method §3.3). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float DefaultLayerSpine = 1.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float DefaultLayerHead = 1.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float DefaultLayerArmL = 1.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float DefaultLayerArmR = 1.f;

	/**
	 * The rest of ALS's layering values, read by the builder from the overlay pose's own curves (Layering_X_Add: how
	 * much of the locomotion's motion, as an additive on the base pose, the part keeps on top of the overlay pose;
	 * Layering_Arm_X_LS: the arm blended in local space; Layering_Legs / _Pelvis: the overlay taking the lower body).
	 */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float DefaultLayerSpineAdd = 0.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float DefaultLayerHeadAdd = 0.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float DefaultLayerArmLAdd = 0.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float DefaultLayerArmRAdd = 0.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float DefaultLayerArmLLS = 0.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float DefaultLayerArmRLS = 0.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float DefaultLayerLegs = 0.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float DefaultLayerPelvis = 0.f;

	/**
	 * ALS's overlay states. Each state is a pose sheet (ALS_StanceVariation_*, ALS_Props_*_Poses): frame 0 standing,
	 * the next one moving, the next crouching; its Layering_* curves say how each body part takes it. The builder
	 * samples the curves: OverlayLayerTable holds, per state, per frame (stand, move, crouch), these 16 values in order:
	 * Spine, Head, Arm_L, Arm_R, Spine_Add, Head_Add, Arm_L_Add, Arm_R_Add, Arm_L_LS, Arm_R_LS, Legs, Pelvis, Hand_L,
	 * Hand_R, Enable_HandIK_L, Enable_HandIK_R. OverlayIndex picks the state (the graph blends the poses by it).
	 */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	TArray<float> OverlayLayerTable;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	TArray<FName> OverlayNames;

	/**
	 * The weapon states' sub-states (ALS's Rifle / Pistol / Bow States: Relaxed, Ready, Aiming; Binoculars and Torch:
	 * relaxed and aiming by rotation mode). Per state a bit mask: 1 = has Ready, 2 = has Aiming. The table then holds
	 * three blocks per state, Relaxed / Ready / Aiming, each three frames of 16 values. OverlaySecondary: per state and
	 * sub-state, the SecondaryMotion additive's weight (ALS: 0.75, 0.5 while aiming).
	 */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	TArray<int32> OverlaySubs;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	TArray<float> OverlaySecondary;

	/** States in the table (per-state block: 3 sub-states x 3 frames x 16 values when OverlaySubs is set, else 3 x 16). */
	int32 GetOverlayCount() const;

	/** ALS's weapon sub-state blend: Ready over Relaxed, Aiming over that. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Layering")
	float OverlayReadyAlpha = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Layering")
	float OverlayAimAlpha = 0.f;

	/** ALS AimSweepTime: the aim pitch -90..90 as the aim sweeps' time 1..0. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Layering")
	float AimSweepTime = 0.5f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Layering")
	float SecondaryAlpha = 0.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS State")
	int32 OverlayIndex = 0;

	/** ALS SetOverlayState: the next / a given overlay state. */
	UFUNCTION(BlueprintCallable, Category = "ALS")
	void SetOverlayIndex(int32 Index);

	UFUNCTION(BlueprintCallable, Category = "ALS")
	void NextOverlay();

	/** A rotate-in-place clip is playing (ALS's (N) Rotate Left / Right 90 states). */
	bool IsRotatingInPlace() const { return RotateMontage.IsValid(); }

	/** 0 standing still, 1 moving: the sheet's second frame (ALS blends it by the W_Gait curve, 0..1). */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Layering")
	float OverlayMoveAlpha = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Layering")
	float LayerHandL = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Layering")
	float LayerHandR = 0.f;

	/** ALS EnableHandIK_L / _R: the pose's Enable_HandIK curve, only as far as the arm is layered. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Layering")
	float HandIKAlphaL = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Layering")
	float HandIKAlphaR = 0.f;

	/**
	 * ALS's right-hand IK target ("VB LHS_ik_hand_r": ik_hand_r as seen from the left hand), per state, sub-state and
	 * frame as OverlayLayerTable, three values (X, Y, Z in the left hand's space) each: measured in the pose sheets by the
	 * builder. HandIKROffset is the blend of it, the right hand's TwoBoneIK effector in the left hand's bone space.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	TArray<float> OverlayHandIKR;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Layering")
	FVector HandIKROffset = FVector::ZeroVector;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Layering")
	FRotator HandIKRRotation = FRotator::ZeroRotator;

	/**
	 * ALS's left-hand IK target ("VB RHS_ik_hand_l": ik_hand_l as seen from the right hand), per state, sub-state and
	 * frame as OverlayLayerTable, six values each (X, Y, Z, Pitch, Yaw, Roll in the right hand's space). The IK aims the
	 * left hand at the right hand plus HandIKLOffset and turns it by HandIKLRotation: the left hand keeps its grip on a
	 * held object while turns and the aim offset move the IK helper bones apart from the hands. (OverlayHandIKR holds
	 * the right hand's the same way, six values per frame.)
	 */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	TArray<float> OverlayHandIKL;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Layering")
	FVector HandIKLOffset = FVector::ZeroVector;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Layering")
	FRotator HandIKLRotation = FRotator::ZeroRotator;

	/**
	 * ALS's overlay override frames (OverlayOverrideState 1 mantling, 2 rolling, 3 getting up): per state, three frames of
	 * the 16 layer values (the sheet's curves there, with the state's Modify Curve overrides); OverlayOverrideMask says,
	 * per state, which of the three it has (bits 1, 2, 4; ALS's Default / stance variations have none).
	 * OverlayOverrideIndex is the one in use for the current state (0 none): the graph's per-state Blend Poses by int.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	TArray<float> OverlayOverrideTable;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	TArray<int32> OverlayOverrideMask;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Layering")
	int32 OverlayOverrideIndex = 0;

	/**
	 * ALS's sprint impulse (BaseLayer: Sprint_F blended to Sprint_F_Impulse by RelativeAccelerationAmount.X): the forward
	 * acceleration relative to the movement component's maximum, 0..1. The graph blends the forward cycle with a copy
	 * whose sprint sample is the impulse clip.
	 */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Movement")
	float SprintImpulseAlpha = 0.f;

	/**
	 * ALS's diagonal scale (BaseLayer: ik_foot_root scaled 1.4 x 1.4 in component space by Grounded.DiagonalScaleAmount):
	 * linear blends of the IK foot bones fall short on the diagonals; the IK root is spread there. DiagonalScaleCurve:
	 * the weight at |F + B| = 0, 0.1 .. 1 (ALS's DiagonalScaleAmount curve: a triangle peaking at 0.5).
	 */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Movement")
	TArray<float> DiagonalScaleCurve = {0.f, 0.2f, 0.4f, 0.6f, 0.8f, 1.f, 0.8f, 0.6f, 0.4f, 0.2f, 0.f};

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Movement")
	float DiagonalScaleAmount = 0.f;

	/**
	 * ALS's (N) Stop for a pack without stop clips: ALS needs none, its Pre-Stop holds the locomotion pose and the foot
	 * that is down is locked (FootLock 1) until the Stop -> Not Moving blend (0.3 s) lets it go. Here, from the moment the
	 * input ends while moving: the stride, gait and play rate are held (the pose stops where it is instead of the stride
	 * collapsing with the braking speed: GASP's pack brakes in ~0.15 s and the feet snapped 1800 cm/s), the lower foot is
	 * locked (StopLockL / R, taken as its FootLock curve), and released over StopReleaseTime once the character no longer
	 * moves. The builder turns it on when the pack has no stop clips.
	 */
	/**
	 * Per overlay state: ik_hand_gun relative to the left / right hand in the state's pose sheet (standing frame). ALS
	 * attaches held objects to the virtual bones "VB LHS / RHS_ik_hand_gun", which are exactly that.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	TArray<FTransform> OverlayHeldOffsetL;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	TArray<FTransform> OverlayHeldOffsetR;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	bool bStopHold = false;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "ALS Config")
	float StopReleaseTime = 0.3f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Foot IK")
	bool bStopHolding = false;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Foot IK")
	float StopLockL = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Foot IK")
	float StopLockR = 0.f;

	float HeldStrideBlend = 1.f;
	float HeldGaitBlend = 1.f;

	/** 0 = no overlay (locomotion only), 1 = the overlay pose layered by part. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Config")
	float OverlayAlpha = 0.f;

	// ---- state the graph reads ----

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	bool bIsInAir = false;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	bool bIsGrounded = true;

	/** ALS ShouldMoveCheck: moving with input, or faster than 150 cm/s. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	bool bShouldMove = false;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	bool bShouldNotMove = true;

	/** On the ground and standing / moving: the state machine's rules read one flag each. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	bool bGroundedNotMoving = true;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	bool bGroundedMoving = false;

	/**
	 * Just stopped, and which foot was down when the input ended (ALS's (N) Stop states: Stop_L_Down / Stop_R_Down).
	 * Exactly one is true while grounded and not moving; the graph's stop states read them.
	 */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	bool bGroundedStopL = false;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	bool bGroundedStopR = false;

	/** Seconds since touch-down, and the landing additive's weight (ALS Land: strength from the fall speed). */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float LandTime = 10.f;

	// ALS in-air / landing values for the graph (see bAirDetail)
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float JumpTimeWalk = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float JumpTimeRun = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float JumpRunAlpha = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float JumpFootAlpha = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float JumpPlayRate = 1.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float JumpLoopAlpha = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float JumpFlailAlpha = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float AirPathAlpha = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float FallFastAlpha = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float FallFlailAlpha = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float LandPoseAlpha = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float LandLightAlpha = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float AirLeanLR = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float AirLeanFB = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float LandFullAlpha = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float LandFullTime = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float LandHeavyAlpha = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float LandMoveAlpha = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float LandMoveTime = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float LandMoveHeavyAlpha = 0.f;

	/** The plant pose has been held long enough (0.15 s) to go on to the idle (ALS: (N) Stop -> (N) Not Moving). */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	bool bStopDone = false;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	bool bRotateL = false;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	bool bRotateR = false;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float RotateRate = 1.f;

	/**
	 * ALS's aim offset inputs. LookPitch: the smoothed aiming pitch (the blend space's X). LookYawTime: the sweeps'
	 * normalized time, 0.5 = ahead, 0 = fully left, 1 = fully right; past +-130 degrees the side is held across the
	 * +-180 wrap (Looking Left / Right and Back) and a change of side goes through 0.5 over about a second.
	 * LookInputYawTime: toward the movement input (velocity-direction mode). LookInputAlpha: 1 = the input look.
	 */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float LookPitch = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float LookYawTime = 0.5f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float LookInputYawTime = 0.5f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float LookInputAlpha = 1.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float LookAlpha = 1.f;

	/** The land clip's time for the landing additive: LandClipStart + LandTime. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float LandClipTime = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float LandAlpha = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	bool bIsCrouching = false;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float Speed = 0.f;

	/** 1 walk .. 2 run .. 3 sprint, smoothed (the blend spaces' gait axis; ALS's W_Gait curve). */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float GaitBlend = 1.f;

	/**
	 * The lean additive's weight. ALS applies its lean blend space with Alpha = curve W_Gait - 1, clamped 0.5 .. 1,
	 * rising at 20 / s and falling at 1 / s (read from the (N) Locomotion Cycles state): half the lean at a walk, all of
	 * it at a run.
	 */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float LeanAlpha = 0.5f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float StrideBlend = 1.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float StandingPlayRate = 1.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float CrouchingPlayRate = 1.f;

	/** ALS VelocityBlend: velocity direction in the actor frame, |F|+|B|+|L|+|R| = 1, interpolated. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float VelocityBlendF = 1.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float VelocityBlendB = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float VelocityBlendL = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float VelocityBlendR = 0.f;

	/**
	 * VelocityBlend as three two-way blends (UE 5.8 has no Blend Multi): DirFB = B / (F + B), DirLR = R / (L + R),
	 * DirSide = L + R. Blend(Blend(F, B, DirFB), Blend(L, R, DirLR), DirSide) gives each direction its VelocityBlend weight.
	 */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float DirFB = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float DirLR = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float DirSide = 0.f;

	/**
	 * ALS hip orientation: 1 = the side cycles turn the hips back (LB / RB), 0 = forward (LF / RF). Follows whether the
	 * movement points backward or forward, with a dead band, smoothed (ALS switches its hip states with a short blend).
	 */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float HipsBack = 0.f;

	/** ALS YawOffset (deg): added to the looking-direction rotation target while moving. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float YawOffset = 0.f;

	/** ALS LeanAmount (relative acceleration, -1..1), and the per-bone spine rotation it gives. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float LeanLR = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float LeanFB = 0.f;

	/** Per spine bone: lean + looking-direction yaw, as a rotator for a Modify Bone node (Add To Existing). */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	FRotator SpineRotation = FRotator::ZeroRotator;

	/** The pelvis's share of the lean (component space, Add To Existing), before leg IK. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	FRotator PelvisLeanRotation = FRotator::ZeroRotator;

	/** Per neck / head bone: its share of the look toward the camera (component space, Add To Existing). */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	FRotator HeadRotation = FRotator::ZeroRotator;

	/** Aim yaw / pitch relative to the actor (ALS AimingAngle), smoothed. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float AimYaw = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float AimPitch = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float FallSpeed = 0.f;

	/** 0..1, 1 = about to land (ALS CalculateLandPrediction). */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float LandPrediction = 0.f;

	// foot IK (ALS FootIKValues), all in component space except the offsets (world)
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Foot IK")
	float FootLockAlphaL = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Foot IK")
	float FootLockAlphaR = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Foot IK")
	FVector FootLockLocationL = FVector::ZeroVector;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Foot IK")
	FVector FootLockLocationR = FVector::ZeroVector;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Foot IK")
	FRotator FootLockRotationL = FRotator::ZeroRotator;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Foot IK")
	FRotator FootLockRotationR = FRotator::ZeroRotator;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Foot IK")
	FVector FootOffsetLocationL = FVector::ZeroVector;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Foot IK")
	FVector FootOffsetLocationR = FVector::ZeroVector;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Foot IK")
	FRotator FootOffsetRotationL = FRotator::ZeroRotator;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Foot IK")
	FRotator FootOffsetRotationR = FRotator::ZeroRotator;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Foot IK")
	FVector PelvisOffset = FVector::ZeroVector;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Foot IK")
	float PelvisAlpha = 0.f;

	/** Enable_FootIK_L / _R (default 1 on the ground, 0 in the air). */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Foot IK")
	float FootIKAlphaL = 1.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Foot IK")
	float FootIKAlphaR = 1.f;

	// layering (ALS LayerBlendingValues; Layering_* curves on the overlay pose, else the defaults above)
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Layering")
	float LayerSpine = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Layering")
	float LayerHead = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Layering")
	float LayerArmL = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Layering")
	float LayerArmR = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Layering")
	float LayerSpineAdd = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Layering")
	float LayerHeadAdd = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Layering")
	float LayerArmLAdd = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Layering")
	float LayerArmRAdd = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Layering")
	float LayerArmLLS = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Layering")
	float LayerArmLMS = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Layering")
	float LayerArmRLS = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Layering")
	float LayerArmRMS = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Layering")
	float LayerLegs = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Layering")
	float LayerPelvis = 0.f;

	/**
	 * ALS RotationScale: the turn-in-place clip's RotationAmount curve times this turns the actor by the real angle
	 * (turn angle / the clip's animated angle), not by the clip's own 90 or 180 degrees. Read by AAnimBuildALSCharacter.
	 */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float RotationScale = 1.f;

	/** 0 standing .. 1 crouching: the blend between the two stances' locomotion (ALS Main Grounded States). */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Values")
	float CrouchAlpha = 0.f;

	/**
	 * The overlay's stance (its sheet's crouch frame, the crouch aim sweep, the layering's base pose): ALS blends them by
	 * the BasePose_CLF curve of the base pose, so the overlay crouches with the crouch clip frame by frame. By CrouchAlpha
	 * (which waits for the stance clip to blend in) the body crouched first and the overlay switched after it. Falls back
	 * to CrouchAlpha where the pose has no BasePose_CLF curve.
	 */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Values")
	float OverlayCrouchAlpha = 0.f;
	/** The acceleration detail additive: time into it, its weight, and its direction (right, forward; -1..1). */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Values")
	float AccelTime = 0.f;
	/** AccelTime over AccelDuration, 0..1 (a Blend Space Evaluator's normalized time). */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Values")
	float AccelNormalizedTime = 0.f;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Values")
	float AccelAlpha = 0.f;
	/** ALS Grounded.bPivot: set for 0.1 s by a pivot. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	bool bPivot = false;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Values")
	float AccelLR = 0.f;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Values")
	float AccelFB = 0.f;
	/** 1 while the mesh is a ragdoll (the flail pose drives its motors), and the weight of the saved ragdoll pose after. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Values")
	float RagdollFlailAlpha = 0.f;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Values")
	float RagdollBlend = 0.f;
	/** ALS FlailRate: the flail's play rate from the ragdoll's speed (0..1000 cm/s -> 0..1). */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Values")
	float FlailRate = 0.f;
	/** Debug: what the graph is doing, for tests (Idle, Moving_<gait>, InAir, Turn, Montage). */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Debug")
	FString DebugState;

protected:
	virtual void NativeInitializeAnimation() override;
	virtual void NativeUpdateAnimation(float DeltaSeconds) override;

private:
	float CurveOr(FName Name, float Default) const;
	void UpdateMovementValues(float DeltaSeconds, const FVector& Velocity, const FVector& Acceleration, const FRotator& ActorRotation);
	void UpdateAimingValues(float DeltaSeconds, const FRotator& AimingRotation, const FRotator& ActorRotation, bool bLooking);
	void UpdateFootIK(float DeltaSeconds);
	void SetFootLocking(float DeltaSeconds, FName EnableCurve, FName LockCurve, FName IKFootBone, float& Alpha, bool& bUseCurve,
	                    FVector& Location, FRotator& Rotation, const FVector& AppliedOffset, float StopLock = 0.f);
	void SetFootOffsets(float DeltaSeconds, float Enable, FName IKFootBone, FVector& Target, FVector& Location, FRotator& Rotation);
	void UpdateInAirValues(const FVector& Velocity);
	void UpdateAirDetail(float DeltaSeconds, const FVector& Velocity, const FRotator& ActorRotation, bool bHasInput);
	void TurnInPlaceCheck(float DeltaSeconds, const FRotator& AimingRotation, const FRotator& ActorRotation, float AimYawRate);
	void DynamicTransitionCheck(float DeltaSeconds);
	bool IsTurnOrTransitionPlaying() const;

	UPROPERTY(Transient)
	TObjectPtr<ACharacter> Character;

	UPROPERTY(Transient)
	TObjectPtr<AAnimBuildALSCharacter> ALSCharacter;

	FRotator SmoothedAimingRotation = FRotator::ZeroRotator;
	FRotator LastActorRotation = FRotator::ZeroRotator;
	bool bUseFootLockCurveL = false;
	bool bUseFootLockCurveR = false;
	float TurnElapsedDelay = 0.f;
	float TransitionCooldown = 0.f;
	float TimeStanding = 0.f;
	float ActualGait = 1.f;
	FVector PreviousVelocity = FVector::ZeroVector;
	float LookSide = 0.f;
	float HipsBackTarget = 0.f;
	bool bWasInAir = false;
	bool bStopLeft = true;
	bool bWasMoving = false;
	float LastAirFallSpeed = 0.f;
	float LandStrength = 0.f;
	float SmoothedLook = 0.f;
	bool bHasPreviousVelocity = false;
	bool bWasCrouching = false;
	float StanceHold = 0.f;
	bool bAccelPlaying = false;
	float ReadyTime = 0.f;
	TArray<float> OverlayValues;
	bool bRotateFinishing = false;
	float RotatePosition = 0.f;
	/** -1 left and back, 0 ahead, 1 right and back; and how long the aim has been on the other side. */
	int32 LookBackSide = 0;
	float LookOtherSideTime = 0.f;
	float InputYawOffsetTime = 0.5f;
	TWeakObjectPtr<UAnimMontage> RotateMontage;
	void UpdateSweepLook(float DeltaSeconds, const FRotator& AimingRotation, const FRotator& ActorRotation, bool bVelocityMode, bool bHasInput);
	void RotateInPlaceCheck(float DeltaSeconds, bool bAiming, float AimYawRate);
	bool bAirDetailWasInAir = false;
	bool bJumped = false;
	float JumpClock = 0.f;
	/** 0 none, 1 playing, 2 fading out; and the fade's length (0.8 s at the clip's end, 0.2 s when interrupted). */
	int32 LandFullPhase = 0;
	float LandFullFade = 0.f;
	float LandFullFadeTime = 0.8f;
	int32 LandMovePhase = 0;
	float LandMoveFade = 0.f;
	float AirDetailFallSpeed = 0.f;
	/** The travel direction's cardinal last frame: 0 none, 1 F, 2 B, 3 L, 4 R. */
	int32 PreviousCardinal = 0;
	float PivotStateTime = 0.f;
	bool bWasMovingForAccel = false;
	float PreviousActualGait = 1.f;
};
