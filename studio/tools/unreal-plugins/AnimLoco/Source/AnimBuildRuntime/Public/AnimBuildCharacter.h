// Parent class for the test characters tools/anim-build makes: playable by hand in PIE without any input assets.
// Its Enhanced Input actions and mapping context are created in code at possession (WASD / left stick move, mouse /
// right stick look, Space jump), plus keys for the ALS-GASP overlay: E / Q next / previous overlay pose, F overlay on /
// off, right mouse held aims (the body turns to the view the ALS way: RefreshAimingRotation). The overlay keys write the anim instance's OverlayPose / OverlayAlpha / bAim
// (UAnimBuildMotionMatchingAnimInstance) and put the overlay's prop on its socket (OverlayProps).
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Character.h"
#include "AnimBuildCharacter.generated.h"

class UAnimSequenceBase;
class UAnimBuildActionSet;
class UAnimBuildActionComponent;
class UAnimBuildCombatComboComponent;
class UInputAction;
class UInputMappingContext;
class USkeletalMesh;
class USkeletalMeshComponent;
class UStaticMesh;
class UStaticMeshComponent;
struct FInputActionValue;

/** The prop held with one overlay pose (GASPALS: a mesh on the character mesh's overlay_<name> socket). */
USTRUCT(BlueprintType)
struct ANIMBUILDRUNTIME_API FAnimBuildOverlayProp
{
	GENERATED_BODY()

	/** One of the two meshes, or neither for an empty-handed pose. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Overlay")
	TObjectPtr<UStaticMesh> StaticMesh;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Overlay")
	TObjectPtr<USkeletalMesh> SkeletalMesh;

	/** Socket on the character mesh the prop sits on (the prop's own origin on it, no offset). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Overlay")
	FName Socket;
};

/**
 * One overlay as GASPALS builds it (ABP_Overlay_<Name>: a pose per stance x movement x mode, the mode picked by its
 * SM_OverlayPose). Poses[Mode * 6 + Slot], Mode 0 relaxed / 1 ready / 2 aiming, Slot 0 stand idle / 1 walk / 2 run /
 * 3 sprint / 4 crouch idle / 5 crouch moving. Missing poses fall back as GASPALS' do: ready / aiming to relaxed, run to
 * walk, sprint to run, one crouched pose for both crouched slots.
 */
USTRUCT(BlueprintType)
struct ANIMBUILDRUNTIME_API FAnimBuildOverlaySet
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Overlay")
	FName Name;

	/** Aiming switches the mode to ready / aiming (GASPALS' bCanAim); off: always relaxed. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Overlay")
	bool bCanAim = false;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Overlay")
	FAnimBuildOverlayProp Prop;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Overlay")
	TArray<TObjectPtr<UAnimSequenceBase>> Poses;

	/** Aim sweeps standing / crouched (GASPALS' AO_<Name>_Stand_Sweep / _Crouch_Sweep); None: no sweep. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Overlay")
	TObjectPtr<UAnimSequenceBase> AimSweep;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Overlay")
	TObjectPtr<UAnimSequenceBase> AimSweepCrouch;
};

/** An overlay base style (GASPALS' ABP_OverlayBase_<Name>): stand idle, stand move, crouch idle, crouch move. */
USTRUCT(BlueprintType)
struct ANIMBUILDRUNTIME_API FAnimBuildOverlayStyle
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Overlay")
	FName Name;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Overlay")
	TArray<TObjectPtr<UAnimSequenceBase>> Poses;
};

/** One camera rig: where the spring arm pivots (from the capsule centre, in the actor's frame but for Z), how long it
 *  is, where the camera sits off its end (in the view's frame: X back / forward, Y right, Z up) and the field of view. */
USTRUCT(BlueprintType)
struct FAnimBuildCameraRig
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Camera")
	FVector PivotOffset = FVector(0.f, 0.f, 60.f);

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Camera")
	float ArmLength = 300.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Camera")
	FVector SocketOffset = FVector(0.f, 50.f, 0.f);

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Camera")
	float FieldOfView = 90.f;
};

UCLASS()
class ANIMBUILDRUNTIME_API AAnimBuildCharacter : public ACharacter
{
	GENERATED_BODY()

public:
	AAnimBuildCharacter(const FObjectInitializer& ObjectInitializer);

	/** Overlays as GASPALS' (one set per overlay, its mode picked by an ALS / GASPALS state machine). When set, E / Q
	 *  step through these and OverlayPoses / OverlayIdlePoses / OverlayProps are not used. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Overlay")
	TArray<FAnimBuildOverlaySet> OverlaySets;

	/** Overlay base styles T steps through (GASPALS' OverlayBase: ALS / GASP / Feminine / Masculine); index
	 *  INDEX_NONE (the start) is no style. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Overlay")
	TArray<FAnimBuildOverlayStyle> OverlayStyles;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Overlay")
	int32 OverlayStyleIndex = INDEX_NONE;

	/** Shows style Index (INDEX_NONE: none; wraps through none). */
	UFUNCTION(BlueprintCallable, Category = "Overlay")
	void SetOverlayStyle(int32 Index);

	/** The overlay mode in effect: 0 relaxed, 1 ready, 2 aiming (GASPALS' SM_OverlayPose states). */
	UPROPERTY(VisibleInstanceOnly, BlueprintReadOnly, Transient, Category = "Debug")
	int32 OverlayMode = 0;

	/** Props by overlay index (OverlayPoses); missing or empty entries hold nothing. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Overlay")
	TArray<FAnimBuildOverlayProp> OverlayProps;

	/** Overlay shown at BeginPlay (the build's default overlay); INDEX_NONE leaves the anim instance as it is. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Overlay")
	int32 StartOverlay = 0;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Overlay")
	TObjectPtr<UStaticMeshComponent> PropStatic;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Overlay")
	TObjectPtr<USkeletalMeshComponent> PropSkeletal;

	/** Overlay poses E / Q step through (filled by the build from its overlays file). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Overlay")
	TArray<TObjectPtr<UAnimSequenceBase>> OverlayPoses;

	/** Time sampled in each overlay pose, by index; missing entries sample 0. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Overlay")
	TArray<float> OverlayPoseTimes;

	/** Each overlay pose's idle variant, by index (GASPALS' _Idle poses; OverlayPoses holds the _Move ones), shown
	 *  while standing still; missing or empty entries show the OverlayPoses one. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Overlay")
	TArray<TObjectPtr<UAnimSequenceBase>> OverlayIdlePoses;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Overlay")
	TArray<float> OverlayIdlePoseTimes;

	/** Aiming turns the body to the view the way ALS rotation mode Aiming does (AAlsCharacter::
	 *  RefreshGroundedAimingRotation), and back to facing the movement on release. Off: the body keeps facing the
	 *  movement and only the spine turns. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Overlay")
	bool bAimFacesView = true;

	/** Aiming keeps the view within this many degrees of the body; inside it, standing still, only the spine turns
	 *  (ALS UAlsCharacterSettings::AimingYawAngleLimit). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Overlay")
	float AimingYawAngleLimit = 70.f;

	/** Standing and aiming, the body rotates in place while the view is more than this off it (ALS
	 *  UAlsRotateInPlaceSettings::ViewYawAngleThreshold). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Overlay")
	float RotateInPlaceAngle = 50.f;

	/** Rotate-in-place turn rate at play rate 1, degrees per second. ALS reads it from its rotate animations'
	 *  RotationYawSpeed curve; this build has no such curve, so it is a tuning value, not ALS data. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Overlay")
	float RotateInPlaceYawSpeed = 90.f;

	/** True while the body rotates in place toward the view (for tests and the debugger). */
	UPROPERTY(VisibleInstanceOnly, BlueprintReadOnly, Transient, Category = "Debug")
	bool bRotatingInPlace = false;

	/**
	 * Gaits (ALS: Walking / Running / Sprinting; GASP: Walk / Run / Sprint). The movement component's max speed follows
	 * the gait the player asks for: walk by default, Left Ctrl toggles run, Left Shift / left stick held sprints.
	 * Speeds per gait as GASPALS' WalkSpeeds / RunSpeeds / SprintSpeeds: X forward, Y sideways, Z backwards, picked by
	 * the angle between the movement and the facing (GASP's StrafeSpeedMap: 0 / 90 / 180 deg). The build sets them
	 * from the pack's loops by direction (GASPALS: run 500 / 350 / 300; one run speed of 350 made the forward run loop,
	 * authored at 500, slide 120 cm/s, 2026-11-14). A zero X: the gait is not offered; WalkSpeeds zero takes the
	 * movement component's max walk speed at BeginPlay for every direction.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Gait")
	FVector WalkSpeeds = FVector::ZeroVector;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Gait")
	FVector RunSpeeds = FVector::ZeroVector;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Gait")
	FVector SprintSpeeds = FVector::ZeroVector;

	/** Crouched speeds, forward / sideways / backwards (GASPALS' CrouchSpeeds). Zero: crouching is not offered. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Gait")
	FVector CrouchSpeeds = FVector::ZeroVector;

	/** GASPALS' movement model (CBP_SandboxCharacter: CalculateMaxAcceleration / BrakingDeceleration / BrakingFriction /
	 *  GroundFriction each tick, and its movement component's static settings). Off: the movement component as built. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Gait")
	bool bGaspMovementModel = true;

	/** The player's stance request (C toggles; tests may set it). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Gait")
	bool bWantsCrouch = false;

	/** The player's gait requests (the input sets them; tests may too). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Gait")
	bool bWantsRun = false;

	/** GASPALS' choice of facing (CBP_SandboxCharacter::UpdateRotation_PreCMC): strafing or aiming, the capsule
	 *  faces the view; otherwise its movement. Off: only aiming faces the view (bAimFacesView). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Gait")
	bool bGaspRotation = true;

	/** Strafe (GASPALS' WantsToStrafe, on by default there): the body keeps facing the view and the legs run
	 *  sideways / backwards, as GASPALS' (no toggle). Off: the body turns to its movement. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Gait")
	bool bWantsStrafe = true;

	/**
	 * Turning to the movement (bWantsStrafe off), turn the capsule at once on the ground and at AirRotationRateYaw
	 * in the air, as GASPALS' CharacterMovement (RotationRate yaw -1 / 200). The mesh is brought round by the
	 * ABP's Offset Root Bone node and the turn clips; off, the capsule turns at the build's rate.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "AnimBuild|Movement")
	bool bInstantTurnToMovement = true;

	/**
	 * The ALS facing (RefreshAimingRotation: rotate in place past 50 deg, eased turns toward the view) instead of
	 * GASPALS' UpdateRotation_PreCMC. Off by default since 2026-11-19: the locomotion layer is GASP's as it is, ALS
	 * stays in the overlay layering only.
	 */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "AnimBuild|Movement")
	bool bAlsFacing = false;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "AnimBuild|Movement")
	float AirRotationRateYaw = 200.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Gait")
	bool bWantsSprint = false;

	/** The gait in effect: 0 walk, 1 run, 2 sprint. */
	UFUNCTION(BlueprintPure, Category = "Gait")
	int32 GetGait() const;

	/** GASPALS' CanSprint: any direction turning to the movement, within 50 deg of the facing when strafing. */
	bool CanSprint() const;

	/** The max speed for Speeds (forward / sideways / backwards) moving along Direction (GASP's CalculateMaxSpeed). */
	float SpeedForDirection(const FVector& Speeds, const FVector& Direction) const;

	/** The gameplay actions (build/build_action.py from actions.json): each spec with an input action gets it mapped
	 *  to its keys here; the action component runs them. None: the built-in Space jump only. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Actions")
	TObjectPtr<UAnimBuildActionSet> ActionSet;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Actions")
	TObjectPtr<UAnimBuildActionComponent> ActionComponent;

	/** Start action Name (UAnimBuildActionComponent::TryStartAction): for code, abilities and PIE tests. */
	UFUNCTION(BlueprintCallable, Category = "Actions")
	bool TryStartAction(FName Name);

	/** Selects the architecture pawn used by the AnimLoco Studio playtest hub. */
	UFUNCTION(BlueprintCallable, Category = "Architecture")
	void SelectArchitecture(FName Architecture);

	/** Architecture identifier used by the Studio hub hotkeys. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Architecture")
	FName ArchitectureId = NAME_None;

	virtual void PostInitializeComponents() override;

	/** Mouse / right-stick look speed. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Input")
	float LookScale = 1.f;

	/** Write the overlay keys' help and the current overlay to the screen. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Input")
	bool bShowInputHelp = true;

	/** Shows overlay pose Index (wraps); the anim instance crossfades to it. */
	UFUNCTION(BlueprintCallable, Category = "Overlay")
	void SetOverlayIndex(int32 Index);

	UFUNCTION(BlueprintPure, Category = "Overlay")
	int32 GetOverlayIndex() const { return OverlayIndex; }

	/** The mapping context made at possession, for tests that check the keys reach the actions. */
	UFUNCTION(BlueprintPure, Category = "Input")
	UInputMappingContext* GetInputMappingContext() const { return MappingContext; }

	/** The actions made at possession: Move, Look, Jump, NextOverlay, PrevOverlay, ToggleOverlay, ToggleRun, Sprint, Aim. */
	UFUNCTION(BlueprintPure, Category = "Input")
	UInputAction* GetInputAction(FName Name) const;

	/** Keys the player's active contexts map to action Name (empty when the mapping context is not applied). */
	UFUNCTION(BlueprintCallable, Category = "Input")
	TArray<FString> GetMappedKeys(FName Name) const;

	/** Feeds action Name one frame of Value (X, Y for 2D actions; X != 0 for buttons) through the player's Enhanced
	 *  Input subsystem, as a key would. For PIE tests; false if the action or the subsystem is missing. */
	UFUNCTION(BlueprintCallable, Category = "Input")
	bool InjectInput(FName Name, FVector Value);

	/** Presses (bDown) or releases key KeyName ("C", "LeftControl") on the player controller, as the keyboard would:
	 *  through every applied mapping context, so a key another context consumes shows. For PIE tests. */
	UFUNCTION(BlueprintCallable, Category = "Input")
	bool PressKey(FName KeyName, bool bDown);

	/** PressKey for any player controller: a reference character (GASPALS' CBP_SandboxCharacter) takes its aim and
	 *  gait from keys, which a test cannot set as properties. */
	UFUNCTION(BlueprintCallable, Category = "Input")
	static bool PressKeyOn(APlayerController* Player, FName KeyName, bool bDown);

	/**
	 * The clip and time the first Motion Matching node of any anim instance plays ("" if none): for a PIE script to
	 * record a reference character's picks (GASPALS' ABP_SandboxCharacter keeps only its database in a variable).
	 */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|Test")
	static FString MotionMatchingPick(UAnimInstance* AnimInstance, float& Time);

	/**
	 * Every Orientation Warping node of any anim instance: its property name, alpha, applied angle (degrees, after
	 * alpha and blend weight), the blend weight it scales by and the root-motion direction it last measured (yaw,
	 * degrees). The per-sample graph's nodes are the anim instance's own, re-run for each sample, so the values are
	 * the last sample's. For comparing a reference character's warping with ours (observation only).
	 */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|Test")
	static FString DebugWarpNodes(UAnimInstance* AnimInstance);

	/** Mouse movement on the player controller (MouseX / MouseY axis events, the path a real mouse takes through the
	 *  player input and Enhanced Input): for a PIE script to turn any character's view as a player does. */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|Test")
	static bool MouseMoveOn(APlayerController* Player, float DeltaX, float DeltaY, float DeltaTime);

	/** Drive the Blueprint's spring arm and camera from the rigs below (GASPALS' camera rigs: over the right
	 *  shoulder, closer when aiming, so the character does not cover what it aims at). Off: the arm as built. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Camera")
	bool bDriveCamera = true;

	/** Not aiming / aiming (GASPALS' CameraRig_SandboxCharacter_*_Freecam / _Aim, as measured in PIE). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Camera")
	FAnimBuildCameraRig CameraDefault;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Camera")
	FAnimBuildCameraRig CameraAim;

	/** Added to the pivot while crouched (GASPALS' CameraRig_SandboxCharacter_Offset_Crouch), from the crouched
	 *  capsule's centre; the capsule's own drop is eased, not jumped. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Camera")
	FVector CameraCrouchOffset = FVector::ZeroVector;

	/** The arm grows by this much from standing to CameraSpeedArmAt cm/s (GASPALS' camera sits 225 cm back standing
	 *  and 275 at its 500 cm/s run). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Camera")
	float CameraSpeedArm = 0.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Camera")
	float CameraSpeedArmAt = 500.f;

	/** The rigs' field of view is vertical (GASPALS' Gameplay Camera keeps the Y field of view: its 80 is 112 across
	 *  at 16:9; taken as horizontal the character stood half again as tall in the frame). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Camera")
	bool bCameraVerticalFOV = true;

	/** How fast the camera moves between rigs (interp speed, 1/s). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Camera")
	float CameraBlendSpeed = 8.f;

protected:
	virtual void SetupPlayerInputComponent(UInputComponent* PlayerInputComponent) override;
	virtual void PawnClientRestart() override;
	virtual void BeginPlay() override;

public:
	virtual void Tick(float DeltaSeconds) override;

private:
	void RefreshAimingRotation(float DeltaSeconds);
	bool ConstrainAimingRotation(FRotator& ActorRotation, float ViewYaw, float DeltaSeconds, bool bApplySecondaryConstraint);
	void BuildInput();
	void Move(const FInputActionValue& Value);
	void Look(const FInputActionValue& Value);
	void JumpPressed();
	void JumpReleased();
	void NextOverlay();
	void PrevOverlay();
	void SelectGASP();
	void SelectALS();
	void SelectALSGASP();
	void TryAttackInput();
	void ToggleOverlay();
	void ToggleRun();
	void ToggleCrouch();
	void NextStyle();
	void UpdateOverlayMode(float DeltaSeconds);
	void PushOverlaySet(float BlendTime);
	UAnimSequenceBase* OverlaySetPose(int32 Mode, int32 Slot) const;
	int32 NumOverlays() const { return OverlaySets.Num() ? OverlaySets.Num() : OverlayPoses.Num(); }
	void ToggleStrafe();
	bool FacesView() const;
	void SprintOn();
	void SprintOff();
	void AimOn();
	void AimOff();
	void SetFacesView(bool bFacesView);
	void UpdateCamera(float DeltaSeconds);
	void ShowStatus() const;
	void ApplyProp();
	class UAnimBuildMotionMatchingAnimInstance* AnimInstance() const;

	UPROPERTY(Transient)
	TObjectPtr<UInputMappingContext> MappingContext;

	UPROPERTY(Transient)
	TMap<FName, TObjectPtr<UInputAction>> Actions;

	int32 OverlayIndex = INDEX_NONE;
	float OverlayModeTime = 0.f;
	int32 AppliedStyleIndex = INDEX_NONE;
	int32 PushedGait = -1;

	// ALS FAlsLocomotionState / FAlsRotateInPlaceState, the parts aiming rotation uses
	float TargetYawAngle = 0.f;
	float SmoothTargetYawAngle = 0.f;
	float AimingLimit = 180.f;
	bool bAimingLimitApplied = false;
	bool bCameraApplied = false;
	float BuildRotationRateYaw = TNumericLimits<float>::Lowest();
	float CameraCapsuleDrop = 0.f;
	float PreviousViewYaw = 0.f;
	float RotateInPlacePlayRate = 1.15f;
};
