// The action contract of tools/anim-build, as data. A gameplay action (jump, attack, slide, vault, a game's own) is
// one FAnimBuildActionSpec: what starts it, which movement primitive owns the capsule while it runs, how it plays
// (montage variants and / or phases whose chooser rows pick Motion Matching databases), its layering and its exit
// rules. build/build_action.py writes the specs from actions.json into a UAnimBuildActionSet; UAnimBuildActionComponent
// runs them; UAnimBuildMotionMatchingAnimInstance reads the active phase (ActionPhase, a chooser column), its
// interrupt and blend rules and the overlay permission. Adding an action adds data, not code: only a new movement
// primitive (EAnimBuildMovementOwner) is C++.
#pragma once

#include "CoreMinimal.h"
#include "Engine/DataAsset.h"
#include "Components/ActorComponent.h"
#include "InputCoreTypes.h"
#include "AnimBuildActions.generated.h"

class UAnimMontage;
class UAnimInstance;
class UCharacterMovementComponent;
struct FInputActionInstance;

/** A three-way test: don't care, must hold, must not hold. */
UENUM(BlueprintType)
enum class EAnimBuildTri : uint8
{
	Any,
	Yes,
	No
};

/** Every field set must hold (AND). Negative numbers leave a bound open. */
USTRUCT(BlueprintType)
struct ANIMBUILDRUNTIME_API FAnimBuildActionCondition
{
	GENERATED_BODY()

	/** The action's running part (from its start until an exit rule ends it). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Condition")
	EAnimBuildTri Running = EAnimBuildTri::Any;

	/** The movement component is falling. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Condition")
	EAnimBuildTri Falling = EAnimBuildTri::Any;

	/** Movement input is present (the movement component's acceleration). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Condition")
	EAnimBuildTri Moving = EAnimBuildTri::Any;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Condition")
	EAnimBuildTri Crouched = EAnimBuildTri::Any;

	/** The action's input is held. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Condition")
	EAnimBuildTri InputHeld = EAnimBuildTri::Any;

	/** The montage this action started is still playing. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Condition")
	EAnimBuildTri MontagePlaying = EAnimBuildTri::Any;

	/** Horizontal speed band (cm/s). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Condition")
	float MinSpeed = -1.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Condition")
	float MaxSpeed = -1.f;

	/** Vertical speed (cm/s, up positive): e.g. still rising after a take-off. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Condition")
	float MinVerticalSpeed = -1e9f;

	/** On the ground and touched down less than this long ago (s). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Condition")
	float MaxSinceLanded = -1.f;

	/** The last touch-down came down at least this fast (cm/s): a heavy landing. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Condition")
	float MinLandingSpeed = -1.f;

	/** The running part ended less than this long ago (s): the exit phase after it. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Condition")
	float MaxSinceEnd = -1.f;

	/** The movement direction against the facing, absolute degrees (0 forward, 180 back): the velocity's while moving,
	 *  else the input's (GASP's MovementDirection, which picks the slide pose). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Condition")
	float MinMoveAngle = -1.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Condition")
	float MaxMoveAngle = -1.f;

	/** The same direction signed (degrees, + to the right, -180..180): picks left from right (a directional dash). Both
	 *  bounds must be set to test it. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Condition")
	float MinMoveYaw = 0.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Condition")
	float MaxMoveYaw = 0.f;

	/** Time since the action started (s). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Condition")
	float MinTimeRunning = -1.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Condition")
	float MaxTimeRunning = -1.f;
};

/** Who moves the capsule while the action runs: the finite set of movement primitives. */
UENUM(BlueprintType)
enum class EAnimBuildMovementOwner : uint8
{
	/** Locomotion keeps control (the action only plays). */
	Locomotion,
	/** ACharacter::Jump on the press, StopJumping on the release; the running part is instant. */
	CharacterJump,
	/** The montage's root motion moves the capsule (the ABP's RootMotionFromMontagesOnly); runs while it plays. */
	RootMotionMontage,
	/** Walking with the action's own parameters: friction, braking, the share of input acceleration kept, a lower
	 *  capsule, an entry speed along a direction, a speed cap on the way out. A dash, a slide, a lunge: the distance
	 *  comes from the spec when the clip is in place. */
	GroundCoast,
	/** Motion Warping toward a traced target. Not implemented in this plugin yet (the ALS branch's mantle is its
	 *  own code, build_als.py): a spec that asks for it fails to start and logs why. */
	MotionWarpToTarget
};

/** Which way GroundCoast's entry speed points. */
UENUM(BlueprintType)
enum class EAnimBuildEntryDirection : uint8
{
	/** Along the velocity (no boost from a standstill). */
	Velocity,
	/** Along the movement input; the facing without input. */
	Input,
	/** Along the actor's facing. */
	Facing
};

/** Parameters of the movement primitive (each primitive reads the ones it needs; 0 keeps the movement default). */
USTRUCT(BlueprintType)
struct ANIMBUILDRUNTIME_API FAnimBuildMovementParams
{
	GENERATED_BODY()

	/** GroundCoast: ground friction while sliding (also the braking friction). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Movement")
	float Friction = 0.f;

	/** GroundCoast: constant braking deceleration (cm/s^2). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Movement")
	float BrakingDeceleration = 0.f;

	/** GroundCoast: the share of the normal acceleration movement input keeps (0: the slide coasts). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Movement")
	float InputScale = 0.f;

	/** GroundCoast: capsule half height while sliding, as a fraction of the standing one (the character crouches). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Movement")
	float CapsuleHeightScale = 0.f;

	/** GroundCoast: on start, the horizontal speed is set to this (cm/s) along EntryDirection (along the velocity only
	 *  raised), and from then on held at EntrySpeed - BrakingDeceleration * t, whatever the movement component's own
	 *  braking: the primitive owns the speed. 0: the movement component's braking with Friction / BrakingDeceleration. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Movement")
	float EntrySpeed = 0.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Movement")
	EAnimBuildEntryDirection EntryDirection = EAnimBuildEntryDirection::Velocity;

	/** GroundCoast: when it ends, the horizontal speed is capped at this (cm/s); < 0: left as it is. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Movement")
	float ExitSpeedCap = -1.f;
};

/** A montage the action plays when its condition holds at the start (first match). */
USTRUCT(BlueprintType)
struct ANIMBUILDRUNTIME_API FAnimBuildMontageVariant
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Playback")
	FAnimBuildActionCondition When;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Playback")
	TObjectPtr<UAnimMontage> Montage;
};

/** A Motion Matching blend time while its condition holds (first match). */
USTRUCT(BlueprintType)
struct ANIMBUILDRUNTIME_API FAnimBuildBlendRule
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Playback")
	FAnimBuildActionCondition When;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Playback")
	float Time = 0.5f;
};

/** A phase of an action (enter / loop / exit, in air / landed ...): its condition and what the anim graph does in it. */
USTRUCT(BlueprintType)
struct ANIMBUILDRUNTIME_API FAnimBuildActionPhase
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Phase")
	FName Name;

	/** The action is in this phase while this holds (phases are tried in order; the first that holds wins). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Phase")
	FAnimBuildActionCondition When;

	/** The value of the anim instance's ActionPhase in this phase: the chooser rows of this phase's databases match it.
	 *  0: the phase picks no databases (the locomotion rows stay). Assigned by build_action.py. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Phase")
	int32 ChooserId = 0;

	/** Entering the phase interrupts the playing clip (the search runs now instead of finishing it). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Phase")
	bool bInterruptOnEnter = false;

	/** Motion Matching blend time in this phase (first rule that holds); empty: the locomotion blend time. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Phase")
	TArray<FAnimBuildBlendRule> BlendRules;
};

/** One gameplay action, as data. */
USTRUCT(BlueprintType)
struct ANIMBUILDRUNTIME_API FAnimBuildActionSpec
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Action")
	FName Name;

	/** Trigger by input: the Enhanced Input action this creates and the keys mapped to it (none: no input trigger;
	 *  a GAS ability or any code calls UAnimBuildActionComponent::TryStartAction instead). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Trigger")
	FName InputAction;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Trigger")
	TArray<FKey> Keys;

	/** Start by state: while nothing runs, the action starts on any update where this holds (with StartIf), as GASP's
	 *  movement transitions are evaluated every update (its slide: crouched and faster than 380 cm/s). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Trigger")
	bool bAutoStart = false;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Trigger")
	FAnimBuildActionCondition StartWhen;

	/** The start is refused unless this holds. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Trigger")
	FAnimBuildActionCondition StartIf;

	/** Running actions this one may cut short when it starts (by name); any other running action blocks the start. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Trigger")
	TArray<FName> Interrupts;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Movement")
	EAnimBuildMovementOwner Movement = EAnimBuildMovementOwner::Locomotion;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Movement")
	FAnimBuildMovementParams MovementParams;

	/** Montages, first whose condition holds at the start. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Playback")
	TArray<FAnimBuildMontageVariant> Montages;

	/** Phases (tried in order). A phase with a ChooserId picks Motion Matching databases through the chooser. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Playback")
	TArray<FAnimBuildActionPhase> Phases;

	/** The overlay layer (ALS-GASP) stays on while the action runs or is in a phase; off: the action owns the arms. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Layering")
	bool bAllowOverlay = true;

	/** The running part ends on the first rule that holds. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Exit")
	TArray<FAnimBuildActionCondition> ExitAny;

	/** The running part ends after this long (s); < 0: no limit; 0: instant (CharacterJump). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Exit")
	float MaxDuration = -1.f;

	/** The running part may not end on an exit rule before this long (s). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Exit")
	float MinDuration = 0.f;
};

/** The actions of one character, written by build/build_action.py from actions.json. */
UCLASS(BlueprintType)
class ANIMBUILDRUNTIME_API UAnimBuildActionSet : public UPrimaryDataAsset
{
	GENERATED_BODY()

public:
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Actions")
	TArray<FAnimBuildActionSpec> Actions;
};

/** What the conditions are tested against (one character, one update). */
struct FAnimBuildActionContext
{
	bool bFalling = false;
	bool bMoving = false;
	bool bCrouched = false;
	float Speed2D = 0.f;
	float VerticalSpeed = 0.f;
	float SinceLanded = 1e6f;
	float LandingSpeed = 0.f;
	float MoveAngle = 0.f;
	float MoveYaw = 0.f;
};

/**
 * Runs a UAnimBuildActionSet on its owner (an ACharacter): starts actions from their input or TryStartAction, applies
 * the movement primitive while one runs, ends it on its exit rules, and tells the anim instance which phase is active.
 */
UCLASS(ClassGroup = (AnimBuild), meta = (BlueprintSpawnableComponent))
class ANIMBUILDRUNTIME_API UAnimBuildActionComponent : public UActorComponent
{
	GENERATED_BODY()

public:
	UAnimBuildActionComponent();

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Actions")
	TObjectPtr<UAnimBuildActionSet> ActionSet;

	/** Start the named action if its StartIf holds and nothing that blocks it runs (the GAS route: an ability calls
	 *  this). Returns whether it started. */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|Actions")
	bool TryStartAction(FName Name);

	/** End the running action now (its movement primitive is undone). */
	UFUNCTION(BlueprintCallable, Category = "AnimBuild|Actions")
	void StopAction();

	/** The running action (None if none). */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Transient, Category = "AnimBuild|Actions")
	FName RunningAction;

	/** The action and phase the anim graph follows (None if none), and the phase's chooser id (0: locomotion rows). */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Transient, Category = "AnimBuild|Actions")
	FName ActiveAction;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Transient, Category = "AnimBuild|Actions")
	FName ActivePhase;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Transient, Category = "AnimBuild|Actions")
	int32 ActiveChooserId = 0;

	/** The montage the running action started (for tests and debugging). */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Transient, Category = "AnimBuild|Actions")
	TObjectPtr<UAnimMontage> RunningMontage;

	/** The phase just entered asks for an interrupt (cleared by the anim instance when it reads it). */
	bool ConsumeInterrupt();

	/** The blend time the active phase asks for, or < 0 for the locomotion one. */
	float PhaseBlendTime() const;

	/** The overlay may stay on (no running / active action forbids it). */
	bool OverlayAllowed() const;

	/** The movement primitive wants the character crouched (the slide's capsule). */
	bool WantsCrouch() const { return bCrouchForAction; }

	/** Some action is bound to this Enhanced Input action name (the character then skips its own binding). */
	bool OwnsInput(FName InputAction) const;

	/** Evaluate the phases against the movement as it is now. The anim instance calls this at the start of its
	 *  update, so phases change on the frame the movement does; without one, the component's tick does. */
	void EvaluatePhases(float DeltaSeconds);

	/** Input handlers (bound by AAnimBuildCharacter for every spec with an InputAction). */
	void OnInputStarted(const FInputActionInstance& Instance);
	void OnInputCompleted(const FInputActionInstance& Instance);

	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override;

protected:
	virtual void BeginPlay() override;

private:
	const FAnimBuildActionSpec* Find(FName Name) const;
	FAnimBuildActionContext MakeContext() const;
	bool Holds(const FAnimBuildActionCondition& C, const FAnimBuildActionContext& X, const FAnimBuildActionSpec& Spec) const;
	void BeginMovement(const FAnimBuildActionSpec& Spec);
	void EndMovement();
	UAnimInstance* GetAnimInstance() const;
	UCharacterMovementComponent* GetMovement() const;

	struct FPerAction
	{
		bool bInputHeld = false;
		float SinceEnd = 1e6f;
	};
	TMap<FName, FPerAction> PerAction;
	float TimeRunning = 0.f;
	bool bCrouchForAction = false;
	bool bPendingInterrupt = false;
	bool bPhasesEvaluatedThisFrame = false;
	const FAnimBuildActionPhase* ActivePhaseSpec = nullptr;
	bool bActiveAllowsOverlay = true;
	FVector CoastDirection = FVector::ZeroVector;

	// landing state, kept as the anim instance kept it for the jump (touch-down time, the last falling vertical speed)
	bool bWasFalling = false;
	float SinceLanded = 1e6f;
	float LastFallSpeed = 0.f;
	float LandingSpeed = 0.f;

	// movement values a primitive changed, restored when it ends
	struct FSavedMovement
	{
		bool bSaved = false;
		float GroundFriction = 0.f;
		float BrakingFriction = 0.f;
		bool bUseSeparateBrakingFriction = false;
		float BrakingDecelerationWalking = 0.f;
		float MaxAcceleration = 0.f;
		float CrouchedHalfHeight = 0.f;
	} Saved;
};
