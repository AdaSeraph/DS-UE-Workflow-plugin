// ALS-style L2 (simulation) for characters built by tools/anim-build: the character owns its state (gait, stance,
// rotation mode) and its rotation, as ALS's AALSBaseCharacter does, so the AnimBlueprint only reads. Ported from
// ALS-Community (MIT, ALSBaseCharacter.cpp: UpdateCharacterMovement, UpdateGroundedRotation, SmoothCharacterRotation,
// CalculateGroundedRotationRate) without its input, camera, mantle and ragdoll parts. The speeds are not ALS's: the
// builder sets them from the pack's measured cycle speeds (anim-architecture-method.md §3.5).
#pragma once

#include "CoreMinimal.h"
#include "Animation/AnimInstance.h"
#include "GameFramework/Character.h"
#include "AnimBuildALSCamera.h"
#include "AnimBuildALSExtras.h"
#include "AnimBuildALSCharacter.generated.h"

class UAnimMontage;

UENUM(BlueprintType)
enum class EAnimBuildGait : uint8
{
	Walking,
	Running,
	Sprinting
};

UENUM(BlueprintType)
enum class EAnimBuildRotationMode : uint8
{
	/** Turn toward the velocity (ALS VelocityDirection). */
	VelocityDirection,
	/** Turn toward the control rotation while moving; standing still, turn in place (ALS LookingDirection). */
	LookingDirection,
	/**
	 * ALS Aiming (held): the actor follows the control yaw closely while moving; standing, it rotates in place as soon
	 * as the aim is 50 degrees off (looping rotate clips) and never lags more than 100 degrees; no sprint.
	 */
	Aiming
};

UENUM(BlueprintType)
enum class EAnimBuildStance : uint8
{
	Standing,
	Crouching
};

/** What the character is doing beyond locomotion (ALS: MovementAction Rolling / GettingUp, MovementState Mantling / Ragdoll). */
UENUM(BlueprintType)
enum class EAnimBuildAction : uint8
{
	None,
	Roll,
	Mantle,
	GetUp,
	Ragdoll
};

/**
 * An action's rules, as ALS's montages carry them in notify states (intake/action_rules.py reads them):
 * ALSNotifyStateMovementAction ends the action before the montage does (ALS's roll: 0.93 s of 1.5; the character then
 * moves and acts again while the montage blends out), ALSNotifyStateEarlyBlendOut stops the montage from a point on as
 * soon as the character is in the air / crouched / has movement input (the 1 m mantle: from 1.0 s, blend 0.35 s).
 */
USTRUCT(BlueprintType)
struct FAnimBuildActionRule
{
	GENERATED_BODY()

	/** Montage position (s) at which the action ends; 0 = when the montage does. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Actions")
	float EndTime = 0.f;
	/** Montage position (s) from which it may be blended out early; < 0 = never. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Actions")
	float EarlyOutStart = -1.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Actions")
	float EarlyOutBlend = 0.35f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Actions")
	bool bEarlyOutInAir = false;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Actions")
	bool bEarlyOutCrouched = false;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Actions")
	bool bEarlyOutInput = false;
};

/**
 * ALS picks an action's montage by the overlay state (GetMantleAsset, GetRollAnimation, GetGetUpAnimation: the 1 m
 * mantle with the left hand for a torch, a barrel, a bow ...) and the montage sets the overlay override (1 mantling,
 * 2 rolling, 3 getting up: the overlay state's own frame for it, while the action lasts). Null Montage = the default one.
 */
USTRUCT(BlueprintType)
struct FAnimBuildActionVariant
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Actions")
	TObjectPtr<UAnimMontage> Montage;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Actions")
	int32 OverlayOverride = 0;
};

/**
 * ALS's held object for an overlay state (ALS_CharacterBP OnUpdateHeldObject -> AttachToHand): a static mesh, or a
 * skeletal mesh with its anim class, in the left or right hand, offset. ALS attaches it to the virtual bone
 * "VB LHS / RHS_ik_hand_gun" (ik_hand_gun as seen from that hand); here to the hand itself, at ik_hand_gun's offset from
 * it in the state's pose sheet (UAnimBuildALSAnimInstance::OverlayHeldOffsetL / R).
 */
USTRUCT(BlueprintType)
struct FAnimBuildHeldObject
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Held Object")
	TObjectPtr<UStaticMesh> StaticMesh;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Held Object")
	TObjectPtr<USkeletalMesh> SkeletalMesh;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Held Object")
	TSubclassOf<UAnimInstance> AnimClass;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Held Object")
	bool bLeftHand = false;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Held Object")
	FVector Offset = FVector::ZeroVector;
};

UCLASS(Blueprintable)
class ANIMBUILDRUNTIME_API AAnimBuildALSCharacter : public ACharacter
{
	GENERATED_BODY()

public:
	AAnimBuildALSCharacter(const FObjectInitializer& ObjectInitializer);

	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;
	virtual void Landed(const FHitResult& Hit) override;
	virtual void OnStartCrouch(float HalfHeightAdjust, float ScaledHalfHeightAdjust) override;
	virtual void OnEndCrouch(float HalfHeightAdjust, float ScaledHalfHeightAdjust) override;
	/**
	 * Keys for trying the character by hand, no input assets needed: WASD move (camera relative), mouse look, Space
	 * jump, Left Shift held = sprint, Left Alt held = walk, Q = switch rotation mode (velocity / looking direction).
	 * Not Tab: UE 5.8 binds Tab in PIE to its debug manager (DebugManager.CycleToPreviousColumn), which the user saw as
	 * the game pausing.
	 */
	virtual void SetupPlayerInputComponent(UInputComponent* PlayerInputComponent) override;
	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;

	// ---- camera (ALS: GetCameraParameters, GetThirdPersonPivotTarget, GetFirstPersonCameraTarget, shoulder, view mode)
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Camera")
	float ThirdPersonFOV = 90.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Camera")
	float FirstPersonFOV = 90.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Camera")
	bool bRightShoulder = true;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Camera")
	bool bFirstPerson = false;
	/**
	 * The camera's parameters per state (ALS's camera behavior AnimBP outputs them as curves): rows named
	 * "<Mode>_<Stance>_<Gait>", "<Mode>_<Stance>", "<Mode>", "InAir", "Ragdoll", "Default" (Mode: Velocity / Looking / Aiming,
	 * Stance: Stand / Crouch, Gait: Walk / Run / Sprint); the most specific row that exists is used.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Camera")
	TMap<FName, FAnimBuildCameraParams> CameraStates;
	FAnimBuildCameraParams GetCameraParams() const;
	FTransform GetThirdPersonPivotTarget() const;
	FVector GetFirstPersonCameraTarget() const;
	FVector GetCameraTraceOrigin() const;
	UFUNCTION(BlueprintCallable, Category = "ALS")
	void ToggleShoulder() { bRightShoulder = !bRightShoulder; }
	UFUNCTION(BlueprintCallable, Category = "ALS")
	void ToggleViewMode() { bFirstPerson = !bFirstPerson; }
	UFUNCTION(BlueprintCallable, Category = "ALS")
	void ToggleDebugHud() { if (Debug) { Debug->ToggleHud(); } }
	UFUNCTION(BlueprintCallable, Category = "ALS")
	void ToggleDebugTraces() { if (Debug) { Debug->ToggleTraces(); } }

	// ---- footsteps (ALS: the footstep data table)
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Footsteps")
	TArray<FAnimBuildFootstepFX> FootstepFX;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Footsteps")
	int32 FootstepCount = 0;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Footsteps")
	FName LastFootstepBone;

	// ---- debug
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Debug")
	TObjectPtr<UAnimBuildALSDebugComponent> Debug;

	// ---- replication (ALS: Server_ / Multicast_ functions and replicated state)
	/** The control rotation for every machine (simulated proxies have no controller). */
	UPROPERTY(Replicated, VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	FRotator ReplicatedControlRotation = FRotator::ZeroRotator;
	/** The overlay state the anim instance shows (replicated; set through SetOverlayIndex). */
	UPROPERTY(ReplicatedUsing = OnRep_OverlayIndex, VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	int32 OverlayIndex = 0;
	UFUNCTION()
	void OnRep_OverlayIndex();
	UFUNCTION(BlueprintCallable, Category = "ALS")
	void SetOverlayIndex(int32 Index);
	/** The aiming rotation: the controller's where there is one, else the replicated one. */
	FRotator GetAimingRotation() const;
	/** Crouch walk / run speed ratio (ALS's movement model: 150 / 200 crouched). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Movement")
	float CrouchRunRatio = 200.f / 150.f;

	UFUNCTION(Server, Reliable)
	void Server_SetDesiredGait(EAnimBuildGait NewGait);
	UFUNCTION(Server, Reliable)
	void Server_SetRotationMode(EAnimBuildRotationMode NewMode);
	UFUNCTION(Server, Reliable)
	void Server_SetOverlayIndex(int32 Index);
	UFUNCTION(Server, Reliable)
	void Server_RollAction();
	UFUNCTION(NetMulticast, Reliable)
	void Multicast_PlayRoll(float PlayRate);
	UFUNCTION(Server, Reliable)
	void Server_RagdollAction();
	UFUNCTION(NetMulticast, Reliable)
	void Multicast_RagdollStart();
	UFUNCTION(NetMulticast, Reliable)
	void Multicast_RagdollEnd(FVector CharacterLocation);
	UFUNCTION(Server, Reliable)
	void Server_MantleStart(float Height, FVector LedgeLocation, FRotator LedgeRotation, bool bFalling, UPrimitiveComponent* Ledge);
	UFUNCTION(NetMulticast, Reliable)
	void Multicast_MantleStart(float Height, FVector LedgeLocation, FRotator LedgeRotation, bool bFalling, UPrimitiveComponent* Ledge);

	/** The gait the player asks for; the actual gait is capped by the stance and by the speeds the pack has. */
	UPROPERTY(Replicated, EditAnywhere, BlueprintReadWrite, Category = "ALS State")
	EAnimBuildGait DesiredGait = EAnimBuildGait::Running;

	UPROPERTY(Replicated, EditAnywhere, BlueprintReadWrite, Category = "ALS State")
	EAnimBuildRotationMode RotationMode = EAnimBuildRotationMode::VelocityDirection;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	EAnimBuildGait Gait = EAnimBuildGait::Running;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	EAnimBuildStance Stance = EAnimBuildStance::Standing;

	/** Max speed per gait (cm/s); 0 = the pack has no clips for it. Set by the builder from the cycles' root speed. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Movement")
	float WalkSpeed = 165.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Movement")
	float RunSpeed = 375.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Movement")
	float SprintSpeed = 0.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Movement")
	float CrouchSpeed = 0.f;

	/**
	 * Max speed per input direction relative to forward, F / B / L / R, walking and running, in the looking-direction
	 * mode (1 = ALS: the same speed every way). From the pack's cycle speeds: a pack whose strafes are slower (GASP)
	 * strafes at their speed.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Movement")
	TArray<float> DirectionSpeedWalk = {1.f, 1.f, 1.f, 1.f};

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Movement")
	TArray<float> DirectionSpeedRun = {1.f, 1.f, 1.f, 1.f};

	/**
	 * Braking deceleration (cm/s^2) while there is no movement input; 0 = the movement curve's. Set from a stop clip
	 * that travels (GASP's full-pose stops): v^2 / (2 x its stop distance), so the capsule stops where the clip does.
	 * ALS's stops are in-place additives and leave it 0.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Movement")
	float StopBrakingDeceleration = 0.f;

	/**
	 * ALS's movement curves, sampled at the mapped speed (0 stopped, 1 walk, 2 run, 3 sprint): X = max acceleration,
	 * Y = braking deceleration, Z = ground friction. Linear between these keys (ALS-Community's
	 * NormalMovement / SprintMovement curves).
	 */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Movement")
	TArray<FVector> MovementCurve = {FVector(2000.f, 2000.f, 8.f), FVector(2000.f, 2000.f, 8.f), FVector(800.f, 800.f, 6.f), FVector(800.f, 800.f, 6.f)};

	/** ALS's rotation rate curve at mapped speed 0..3: ALS-Community's NormalRotation (0.5, 4, 5, 20). A faster curve
	 *  (5, 10, 20) turned the body to the camera almost at once where ALS lags 25-50 degrees. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Movement")
	TArray<float> RotationRateCurve = {0.5f, 4.f, 5.f, 20.f};

	/** Montage played on landing faster than RollFallSpeed (ALS-Refactored: bStartRollingOnLand). None = no roll. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Actions")
	TObjectPtr<UAnimMontage> RollMontage;

	/** Downward speed (cm/s) from which a landing rolls (ALS-Refactored: RollingOnLandSpeedThreshold 700). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Actions")
	float RollFallSpeed = 700.f;

	/** Play rate of the roll (ALS: 1.15 from the roll input, 1.35 as a breakfall on landing). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Actions")
	float RollPlayRate = 1.15f;

	/**
	 * Mantles (ALS UALSMantleComponent): a low and a high one, picked by the ledge's height. Each montage's clip plays
	 * root-locked while the actor follows the clip's own root path, given here relative to the clip's end at 30 fps:
	 * Z = height (cm, <= 0), Forward = distance along the facing (cm, <= 0). ALS authors these as Position / Correction
	 * curve assets; here they are read from the clip, and the path ends exactly on the ledge.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Actions")
	TObjectPtr<UAnimMontage> MantleLowMontage;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Actions")
	TArray<float> MantleLowZ;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Actions")
	TArray<float> MantleLowForward;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Actions")
	TObjectPtr<UAnimMontage> MantleHighMontage;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Actions")
	TArray<float> MantleHighZ;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Actions")
	TArray<float> MantleHighForward;
	/**
	 * The character's size over ALS's mannequin (pelvis height / 96.75 cm): ALS's mantle trace sizes (ledges 50..250 cm
	 * within 75 cm) are scaled by it.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Actions")
	float BodyScale = 1.f;
	/** Seconds over which the actor blends from where it stood onto the clip's path. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Actions")
	float MantleBlendTime = 0.3f;
	/** Play rate of the high mantle (ALS's Mantle_2m asset: 1.2 at every height; its 1 m mantle plays at 1). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Actions")
	float MantleHighPlayRate = 1.2f;
	/**
	 * The in-air catch (ALS FallingCatch) plays the high mantle, from where this share of its climb is left at the
	 * latest (ALS: from 0.6 s of the 2 m clip for ledges up to 125 cm, 125 / 200): the body hangs from the ledge and
	 * pulls up.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Actions")
	float MantleCatchShare = 0.625f;

	/**
	 * Get-up montages after a ragdoll (ALS GetGetUpAnimation): lying face down / face up, and the yaw (deg, actor
	 * space) from the pelvis to the head in each clip's first frame: the actor is turned so the clip starts lying the
	 * way the ragdoll lies.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Actions")
	TObjectPtr<UAnimMontage> GetUpFrontMontage;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Actions")
	TObjectPtr<UAnimMontage> GetUpBackMontage;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Actions")
	float GetUpFrontHeadYaw = 0.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Actions")
	float GetUpBackHeadYaw = 180.f;
	/** Bones the ragdoll simulates from and reads its lie from (ALS: pelvis; the head gives the body's direction). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Actions")
	FName PelvisBone = TEXT("pelvis");
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Actions")
	FName HeadBone = TEXT("head");

	/** Per action ("Roll", "MantleLow", "MantleHigh", "GetUpFront", "GetUpBack"): its rules. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Actions")
	TMap<FName, FAnimBuildActionRule> ActionRules;

	/** Per action and overlay state ("MantleLow.Torch", the overlay state's name as the anim instance has it). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Actions")
	TMap<FName, FAnimBuildActionVariant> ActionVariants;

	/** Per overlay state (its name as the anim instance has it): the object in the hand (ALS AttachToHand). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Held Object")
	TMap<FName, FAnimBuildHeldObject> HeldObjects;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Held Object")
	FName HeldHandBoneL = TEXT("hand_l");
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "ALS Held Object")
	FName HeldHandBoneR = TEXT("hand_r");
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Held Object")
	TObjectPtr<USceneComponent> HeldObjectRoot;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Held Object")
	TObjectPtr<UStaticMeshComponent> HeldStaticMesh;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS Held Object")
	TObjectPtr<USkeletalMeshComponent> HeldSkeletalMesh;
	/** ALS UpdateHeldObject / ClearHeldObject: the current overlay state's object, none while ragdolling. */
	UFUNCTION(BlueprintCallable, Category = "ALS Held Object")
	void UpdateHeldObject();
	UFUNCTION(BlueprintCallable, Category = "ALS Held Object")
	void ClearHeldObject();

	/** ALS OverlayOverrideState while an action lasts (0 none), read by the anim instance. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	int32 OverlayOverride = 0;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	EAnimBuildAction Action = EAnimBuildAction::None;
	/** The ragdoll's velocity (its pelvis body), read by the AnimInstance for the flail rate. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	FVector RagdollVelocity = FVector::ZeroVector;

	/** ALS JumpAction: ends a ragdoll, stands up from a crouch, mantles a ledge in front, else jumps. */
	UFUNCTION(BlueprintCallable, Category = "ALS")
	void JumpAction();
	/** ALS StanceAction: toggles standing / crouching. */
	UFUNCTION(BlueprintCallable, Category = "ALS")
	void StanceAction();
	/** ALS roll: the roll montage with root motion, on the ground. */
	UFUNCTION(BlueprintCallable, Category = "ALS")
	void RollAction();
	/** ALS RagdollAction: toggles the ragdoll. */
	UFUNCTION(BlueprintCallable, Category = "ALS")
	void RagdollAction();
	UFUNCTION(BlueprintCallable, Category = "ALS")
	void RagdollStart();
	UFUNCTION(BlueprintCallable, Category = "ALS")
	void RagdollEnd();
	/** ALS MantleCheck: a wall ahead with a walkable top within reach starts a mantle. bFalling: the in-air catch. */
	UFUNCTION(BlueprintCallable, Category = "ALS")
	bool MantleCheck(bool bFalling);

	/** The control rotation's yaw rate (deg/s), as ALS's AimYawRate. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "ALS State")
	float AimYawRate = 0.f;

	/** Speed mapped to 0 (stopped) .. 1 walk .. 2 run .. 3 sprint (ALS's GetMappedSpeed). */
	UFUNCTION(BlueprintPure, Category = "ALS")
	float GetMappedSpeed() const;

	/** Has movement input (acceleration). */
	UFUNCTION(BlueprintPure, Category = "ALS")
	bool HasMovementInput() const;

	UFUNCTION(BlueprintCallable, Category = "ALS")
	void SetDesiredGait(EAnimBuildGait NewGait);

	UFUNCTION(BlueprintCallable, Category = "ALS")
	void SetRotationMode(EAnimBuildRotationMode NewMode);

	/** The speed of a gait after the stance and missing clips are taken into account. */
	float GetGaitSpeed(EAnimBuildGait InGait) const;

	/** The walk speed for a gait and an input direction (strafing: the direction's own speed); the movement component's
	 *  GetMaxSpeed, per move. */
	float GetMaxSpeedFor(EAnimBuildGait InGait, const FVector& Acceleration) const;

	/** MovementCurve at the mapped speed: (max acceleration, braking deceleration, ground friction). */
	FVector GetMovementCurveValue() const;

private:
	EAnimBuildGait GetAllowedGait() const;
	void UpdateMovement();
	void UpdateGroundedRotation(float DeltaSeconds);
	void SmoothRotation(const FRotator& Target, float TargetInterpSpeed, float ActorInterpSpeed, float DeltaSeconds);

	void MoveAxis(float Value, EAxis::Type Axis);
	void MoveForward(float Value) { MoveAxis(Value, EAxis::X); }
	void MoveRight(float Value) { MoveAxis(Value, EAxis::Y); }
	void MoveBackward(float Value) { MoveAxis(-Value, EAxis::X); }
	void MoveLeft(float Value) { MoveAxis(-Value, EAxis::Y); }
	void LookYaw(float Value) { AddControllerYawInput(Value); }
	void LookPitch(float Value) { AddControllerPitchInput(-Value); }
	void SprintPressed() { SetDesiredGait(EAnimBuildGait::Sprinting); }
	void WalkPressed() { SetDesiredGait(EAnimBuildGait::Walking); }
	void GaitReleased() { SetDesiredGait(EAnimBuildGait::Running); }
	void DoRoll(float PlayRate);
	void RollActionAuthority();
	void DoRagdollStart();
	void DoRagdollEnd();
	void DoMantleStart(float Height, const FVector& LedgeLocation, const FRotator& LedgeRotation, bool bFalling, UPrimitiveComponent* Ledge);
	/** ALS MantleLedgeLS: the target in the ledge's frame, so a moving ledge carries it. */
	TWeakObjectPtr<UPrimitiveComponent> MantleLedge;
	FTransform MantleTargetLocal = FTransform::Identity;
	void ToggleRotationMode();
	/** ALS AimAction: pressed = Aiming, released = back to the mode it was in. */
	UFUNCTION(BlueprintCallable, Category = "ALS")
	void AimPressed();
	UFUNCTION(BlueprintCallable, Category = "ALS")
	void AimReleased();
	EAnimBuildRotationMode ModeBeforeAiming = EAnimBuildRotationMode::VelocityDirection;
	/** The next overlay state (ALS's overlay menu): key E. */
	UFUNCTION(BlueprintCallable, Category = "ALS")
	void NextOverlayAction();
	void MantleStart(float Height, const FVector& LedgeLocation, const FRotator& LedgeRotation, bool bFalling);
	void MantleUpdate(float DeltaSeconds);
	void RagdollUpdate(float DeltaSeconds);
	void PlayAction(UAnimMontage* Montage, float PlayRate, EAnimBuildAction NewAction, FName Key = NAME_None);
	/** The montage for an action in the current overlay state, and its overlay override. */
	UAnimMontage* ResolveAction(FName Key, UAnimMontage* Default, int32& OutOverride) const;
	/** The action is over (the montage may go on): ALS's movement action window has ended. */
	void EndAction();
	/** The action's montage after the action: blended out early by its rule (ALS EarlyBlendOut). */
	void UpdateActionTail();
	FName ActionKey;
	UPROPERTY(Transient)
	TObjectPtr<UAnimMontage> TailMontage;
	FAnimBuildActionRule TailRule;

	TObjectPtr<UAnimMontage> ActionMontage;
	// mantle in progress
	TArray<float> MantleZ;
	TArray<float> MantleForward;
	FVector MantleTarget = FVector::ZeroVector;
	FRotator MantleTargetRotation = FRotator::ZeroRotator;
	FVector MantleCorrection = FVector::ZeroVector;
	FRotator MantleStartRotation = FRotator::ZeroRotator;
	float MantleStartTime = 0.f;
	float MantleElapsed = 0.f;
	float MantleZScale = 1.f;
	float MantleRate = 1.f;
	/** ALS InAirRotation: the facing held through a flight, set as it starts. */
	FRotator InAirRotation = FRotator::ZeroRotator;
	bool bWasFalling = false;
	float MantleStartForward = 0.f;
	// ragdoll in progress
	bool bRagdollOnGround = false;
	bool bRagdollFaceUp = false;
	bool bHasPelvisFront = false;
	FVector PelvisFrontLocal = FVector::ForwardVector;
	TEnumAsByte<ECollisionEnabled::Type> MeshCollisionEnabled = ECollisionEnabled::QueryOnly;
	TEnumAsByte<ECollisionChannel> MeshObjectType = ECC_Pawn;

	FRotator TargetRotation = FRotator::ZeroRotator;
	FRotator LastVelocityRotation = FRotator::ZeroRotator;
	float PreviousAimYaw = 0.f;
	float LastFallSpeed = 0.f;
};
