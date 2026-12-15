#include "AnimBuildActions.h"

#include "Animation/AnimInstance.h"
#include "Animation/AnimMontage.h"
#include "Components/CapsuleComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "EnhancedInputComponent.h"
#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "InputAction.h"

namespace
{
bool Tri(EAnimBuildTri T, bool bValue)
{
	return T == EAnimBuildTri::Any || (T == EAnimBuildTri::Yes) == bValue;
}
}

UAnimBuildActionComponent::UAnimBuildActionComponent()
{
	PrimaryComponentTick.bCanEverTick = true;
	PrimaryComponentTick.TickGroup = TG_PrePhysics;
}

void UAnimBuildActionComponent::BeginPlay()
{
	Super::BeginPlay();
	// after the owner's tick (AAnimBuildCharacter rewrites its movement values there) and before the movement
	// component's (a primitive's values must be in place when it moves the capsule)
	if (AActor* Owner = GetOwner())
	{
		PrimaryComponentTick.AddPrerequisite(Owner, Owner->PrimaryActorTick);
	}
	if (UCharacterMovementComponent* Movement = GetMovement())
	{
		Movement->PrimaryComponentTick.AddPrerequisite(this, PrimaryComponentTick);
	}
}

const FAnimBuildActionSpec* UAnimBuildActionComponent::Find(FName Name) const
{
	return ActionSet ? ActionSet->Actions.FindByPredicate([Name](const FAnimBuildActionSpec& S) { return S.Name == Name; }) : nullptr;
}

UCharacterMovementComponent* UAnimBuildActionComponent::GetMovement() const
{
	const ACharacter* Character = Cast<ACharacter>(GetOwner());
	return Character ? Character->GetCharacterMovement() : nullptr;
}

UAnimInstance* UAnimBuildActionComponent::GetAnimInstance() const
{
	const ACharacter* Character = Cast<ACharacter>(GetOwner());
	return Character && Character->GetMesh() ? Character->GetMesh()->GetAnimInstance() : nullptr;
}

FAnimBuildActionContext UAnimBuildActionComponent::MakeContext() const
{
	FAnimBuildActionContext X;
	const ACharacter* Character = Cast<ACharacter>(GetOwner());
	if (!Character)
	{
		return X;
	}
	const FVector V = Character->GetVelocity();
	X.Speed2D = V.Size2D();
	X.VerticalSpeed = V.Z;
	X.bCrouched = Character->bIsCrouched;
	if (const UCharacterMovementComponent* Movement = Character->GetCharacterMovement())
	{
		X.bFalling = Movement->IsFalling();
		// the input, not only the acceleration: a primitive may scale the acceleration to 0 (a slide coasts)
		X.bMoving = !FVector(Movement->GetCurrentAcceleration().X, Movement->GetCurrentAcceleration().Y, 0.f).IsNearlyZero()
			|| !Character->GetLastMovementInputVector().IsNearlyZero();
	}
	X.SinceLanded = SinceLanded;
	X.LandingSpeed = LandingSpeed;
	// movement direction against the facing: the velocity's while moving, else the input's
	FVector Dir(V.X, V.Y, 0.f);
	if (X.Speed2D < 10.f)
	{
		Dir = Character->GetLastMovementInputVector();
		Dir.Z = 0.f;
	}
	if (!Dir.IsNearlyZero())
	{
		const FVector Fwd = Character->GetActorForwardVector().GetSafeNormal2D();
		X.MoveAngle = FMath::RadiansToDegrees(FMath::Acos(FMath::Clamp(FVector::DotProduct(Fwd, Dir.GetSafeNormal()), -1.f, 1.f)));
		const FVector Right = Character->GetActorRightVector().GetSafeNormal2D();
		X.MoveYaw = FMath::RadiansToDegrees(FMath::Atan2(FVector::DotProduct(Right, Dir), FVector::DotProduct(Fwd, Dir)));
	}
	return X;
}

bool UAnimBuildActionComponent::Holds(const FAnimBuildActionCondition& C, const FAnimBuildActionContext& X, const FAnimBuildActionSpec& Spec) const
{
	const FPerAction* A = PerAction.Find(Spec.Name);
	const bool bRunning = RunningAction == Spec.Name;
	if (!Tri(C.Running, bRunning) || !Tri(C.Falling, X.bFalling) || !Tri(C.Moving, X.bMoving) || !Tri(C.Crouched, X.bCrouched)
		|| !Tri(C.InputHeld, A && A->bInputHeld))
	{
		return false;
	}
	if (C.MontagePlaying != EAnimBuildTri::Any)
	{
		const UAnimInstance* AI = GetAnimInstance();
		const bool bPlaying = bRunning && RunningMontage && AI && AI->Montage_IsPlaying(RunningMontage);
		if (!Tri(C.MontagePlaying, bPlaying))
		{
			return false;
		}
	}
	if ((C.MinSpeed >= 0.f && X.Speed2D < C.MinSpeed) || (C.MaxSpeed >= 0.f && X.Speed2D > C.MaxSpeed))
	{
		return false;
	}
	if (X.VerticalSpeed < C.MinVerticalSpeed)
	{
		return false;
	}
	if (C.MaxSinceLanded >= 0.f && (X.bFalling || X.SinceLanded >= C.MaxSinceLanded))
	{
		return false;
	}
	if (C.MinLandingSpeed >= 0.f && X.LandingSpeed < C.MinLandingSpeed)
	{
		return false;
	}
	if (C.MaxSinceEnd >= 0.f && (bRunning || !A || A->SinceEnd >= C.MaxSinceEnd))
	{
		return false;
	}
	if ((C.MinMoveAngle >= 0.f && X.MoveAngle < C.MinMoveAngle) || (C.MaxMoveAngle >= 0.f && X.MoveAngle > C.MaxMoveAngle))
	{
		return false;
	}
	if (C.MinMoveYaw < C.MaxMoveYaw && (X.MoveYaw < C.MinMoveYaw || X.MoveYaw > C.MaxMoveYaw))
	{
		return false;
	}
	if ((C.MinTimeRunning >= 0.f && (!bRunning || TimeRunning < C.MinTimeRunning))
		|| (C.MaxTimeRunning >= 0.f && (!bRunning || TimeRunning > C.MaxTimeRunning)))
	{
		return false;
	}
	return true;
}

bool UAnimBuildActionComponent::TryStartAction(FName Name)
{
	const FAnimBuildActionSpec* Spec = Find(Name);
	if (!Spec)
	{
		return false;
	}
	if (Spec->Movement == EAnimBuildMovementOwner::MotionWarpToTarget)
	{
		UE_LOG(LogTemp, Warning, TEXT("AnimBuild action %s: movement MotionWarpToTarget is not implemented in this plugin"), *Name.ToString());
		return false;
	}
	if (!RunningAction.IsNone())
	{
		if (RunningAction == Name || !Spec->Interrupts.Contains(RunningAction))
		{
			return false;
		}
		StopAction();
	}
	const FAnimBuildActionContext X = MakeContext();
	if (!Holds(Spec->StartIf, X, *Spec))
	{
		return false;
	}
	RunningAction = Name;
	TimeRunning = 0.f;
	RunningMontage = nullptr;
	BeginMovement(*Spec);
	for (const FAnimBuildMontageVariant& V : Spec->Montages)
	{
		if (V.Montage && Holds(V.When, X, *Spec))
		{
			if (UAnimInstance* AI = GetAnimInstance(); AI && AI->Montage_Play(V.Montage) > 0.f)
			{
				RunningMontage = V.Montage;
			}
			break;
		}
	}
	if (Spec->MaxDuration == 0.f)
	{
		StopAction();
	}
	return true;
}

void UAnimBuildActionComponent::StopAction()
{
	if (RunningAction.IsNone())
	{
		return;
	}
	EndMovement();
	PerAction.FindOrAdd(RunningAction).SinceEnd = 0.f;
	RunningAction = NAME_None;
	RunningMontage = nullptr;
	TimeRunning = 0.f;
}

void UAnimBuildActionComponent::BeginMovement(const FAnimBuildActionSpec& Spec)
{
	ACharacter* Character = Cast<ACharacter>(GetOwner());
	UCharacterMovementComponent* Movement = GetMovement();
	if (!Character || !Movement)
	{
		return;
	}
	switch (Spec.Movement)
	{
	case EAnimBuildMovementOwner::CharacterJump:
		Character->Jump();
		break;
	case EAnimBuildMovementOwner::GroundCoast:
	{
		const FAnimBuildMovementParams& P = Spec.MovementParams;
		Saved.bSaved = true;
		Saved.GroundFriction = Movement->GroundFriction;
		Saved.BrakingFriction = Movement->BrakingFriction;
		Saved.bUseSeparateBrakingFriction = Movement->bUseSeparateBrakingFriction;
		Saved.BrakingDecelerationWalking = Movement->BrakingDecelerationWalking;
		Saved.MaxAcceleration = Movement->MaxAcceleration;
		Saved.CrouchedHalfHeight = Movement->GetCrouchedHalfHeight();
		if (P.CapsuleHeightScale > 0.f)
		{
			const ACharacter* Default = Character->GetClass()->GetDefaultObject<ACharacter>();
			const float Standing = Default ? Default->GetCapsuleComponent()->GetUnscaledCapsuleHalfHeight() : Character->GetCapsuleComponent()->GetUnscaledCapsuleHalfHeight();
			Movement->SetCrouchedHalfHeight(Standing * P.CapsuleHeightScale);
			bCrouchForAction = true;
			if (!Character->bIsCrouched)
			{
				// the movement component crouches on its next update, with the lower capsule
				Character->Crouch();
			}
		}
		const FVector V = Movement->Velocity;
		const float Speed = V.Size2D();
		FVector Dir = Speed > 1.f ? FVector(V.X, V.Y, 0.f) / Speed : FVector::ZeroVector;
		if (P.EntryDirection != EAnimBuildEntryDirection::Velocity)
		{
			const FVector In = Character->GetLastMovementInputVector().GetSafeNormal2D();
			Dir = (P.EntryDirection == EAnimBuildEntryDirection::Input && !In.IsNearlyZero()) ? In : Character->GetActorForwardVector().GetSafeNormal2D();
		}
		if (P.EntrySpeed > 0.f && !Dir.IsNearlyZero())
		{
			// along a chosen direction the speed is set; along the velocity only raised
			const float Target = P.EntryDirection == EAnimBuildEntryDirection::Velocity ? FMath::Max(P.EntrySpeed, Speed) : P.EntrySpeed;
			Movement->Velocity = Dir * Target + FVector(0.f, 0.f, V.Z);
			CoastDirection = Dir;
		}
		break;
	}
	default:
		break;
	}
}

void UAnimBuildActionComponent::EndMovement()
{
	UCharacterMovementComponent* Movement = GetMovement();
	if (const FAnimBuildActionSpec* Spec = RunningAction.IsNone() ? nullptr : Find(RunningAction);
		Spec && Spec->Movement == EAnimBuildMovementOwner::GroundCoast && Spec->MovementParams.ExitSpeedCap >= 0.f && Movement)
	{
		const FVector V = Movement->Velocity;
		const float Speed = V.Size2D();
		if (Speed > Spec->MovementParams.ExitSpeedCap && Speed > 0.f)
		{
			const float K = Spec->MovementParams.ExitSpeedCap / Speed;
			Movement->Velocity = FVector(V.X * K, V.Y * K, V.Z);
		}
	}
	if (Movement && Saved.bSaved)
	{
		Movement->GroundFriction = Saved.GroundFriction;
		Movement->BrakingFriction = Saved.BrakingFriction;
		Movement->bUseSeparateBrakingFriction = Saved.bUseSeparateBrakingFriction;
		Movement->BrakingDecelerationWalking = Saved.BrakingDecelerationWalking;
		Movement->MaxAcceleration = Saved.MaxAcceleration;
		Movement->SetCrouchedHalfHeight(Saved.CrouchedHalfHeight);
	}
	Saved.bSaved = false;
	bCrouchForAction = false;
	CoastDirection = FVector::ZeroVector;
}

void UAnimBuildActionComponent::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction)
{
	Super::TickComponent(DeltaTime, TickType, ThisTickFunction);
	for (TPair<FName, FPerAction>& A : PerAction)
	{
		if (A.Key != RunningAction)
		{
			A.Value.SinceEnd += DeltaTime;
		}
	}
	if (const FAnimBuildActionSpec* Spec = RunningAction.IsNone() ? nullptr : Find(RunningAction))
	{
		TimeRunning += DeltaTime;
		const FAnimBuildActionContext X = MakeContext();
		bool bEnd = Spec->MaxDuration >= 0.f && TimeRunning >= Spec->MaxDuration;
		if (RunningMontage)
		{
			const UAnimInstance* AI = GetAnimInstance();
			bEnd |= !AI || !AI->Montage_IsPlaying(RunningMontage);
		}
		if (!bEnd && TimeRunning >= Spec->MinDuration)
		{
			for (const FAnimBuildActionCondition& C : Spec->ExitAny)
			{
				if (Holds(C, X, *Spec))
				{
					bEnd = true;
					break;
				}
			}
		}
		if (bEnd)
		{
			StopAction();
		}
		else if (Spec->Movement == EAnimBuildMovementOwner::GroundCoast)
		{
			// re-applied every update: the character's own tick rewrites these from its movement model
			if (UCharacterMovementComponent* Movement = GetMovement())
			{
				const FAnimBuildMovementParams& P = Spec->MovementParams;
				Movement->GroundFriction = P.Friction;
				Movement->BrakingFriction = P.Friction;
				Movement->bUseSeparateBrakingFriction = true;
				Movement->BrakingDecelerationWalking = P.BrakingDeceleration;
				Movement->MaxAcceleration = Saved.MaxAcceleration * P.InputScale;
				// with an entry speed the primitive owns the speed: EntrySpeed - BrakingDeceleration * t along the
				// entry direction, set before the movement component moves. A movement component that takes its
				// braking and friction from elsewhere (the ALS branch's, from its curves) then cannot eat the dash
				if (P.EntrySpeed > 0.f && !CoastDirection.IsNearlyZero() && Movement->IsMovingOnGround())
				{
					const float Target = FMath::Max(P.EntrySpeed - P.BrakingDeceleration * TimeRunning, 0.f);
					Movement->Velocity = CoastDirection * Target + FVector(0.f, 0.f, Movement->Velocity.Z);
				}
			}
		}
	}
	// start by state (bAutoStart): first spec in order whose StartWhen holds
	if (RunningAction.IsNone() && ActionSet)
	{
		const FAnimBuildActionContext X = MakeContext();
		for (const FAnimBuildActionSpec& Spec : ActionSet->Actions)
		{
			if (Spec.bAutoStart && Holds(Spec.StartWhen, X, Spec) && TryStartAction(Spec.Name))
			{
				break;
			}
		}
	}
	if (!bPhasesEvaluatedThisFrame)
	{
		EvaluatePhases(DeltaTime);
	}
	bPhasesEvaluatedThisFrame = false;
}

void UAnimBuildActionComponent::EvaluatePhases(float DeltaSeconds)
{
	bPhasesEvaluatedThisFrame = true;
	FAnimBuildActionContext X = MakeContext();
	// touch-down and the speed it came down at (the vertical speed of the last falling update), as the jump's
	// landed flags were computed
	if (bWasFalling && !X.bFalling)
	{
		SinceLanded = 0.f;
		LandingSpeed = -LastFallSpeed;
	}
	else
	{
		SinceLanded += DeltaSeconds;
	}
	bWasFalling = X.bFalling;
	if (X.bFalling)
	{
		LastFallSpeed = X.VerticalSpeed;
	}
	X.SinceLanded = SinceLanded;
	X.LandingSpeed = LandingSpeed;

	const FAnimBuildActionPhase* NewPhase = nullptr;
	const FAnimBuildActionSpec* NewAction = nullptr;
	if (ActionSet)
	{
		for (const FAnimBuildActionSpec& Spec : ActionSet->Actions)
		{
			for (const FAnimBuildActionPhase& Phase : Spec.Phases)
			{
				if (Holds(Phase.When, X, Spec))
				{
					NewPhase = &Phase;
					NewAction = &Spec;
					break;
				}
			}
			if (NewPhase)
			{
				break;
			}
		}
	}
	if (NewPhase != ActivePhaseSpec && NewPhase && NewPhase->bInterruptOnEnter)
	{
		bPendingInterrupt = true;
	}
	ActivePhaseSpec = NewPhase;
	const FAnimBuildActionSpec* Running = RunningAction.IsNone() ? nullptr : Find(RunningAction);
	if (!NewAction)
	{
		NewAction = Running;
	}
	ActiveAction = NewAction ? NewAction->Name : NAME_None;
	ActivePhase = NewPhase ? NewPhase->Name : NAME_None;
	ActiveChooserId = NewPhase ? NewPhase->ChooserId : 0;
	bActiveAllowsOverlay = (!NewAction || NewAction->bAllowOverlay) && (!Running || Running->bAllowOverlay);
}

bool UAnimBuildActionComponent::ConsumeInterrupt()
{
	const bool b = bPendingInterrupt;
	bPendingInterrupt = false;
	return b;
}

float UAnimBuildActionComponent::PhaseBlendTime() const
{
	if (!ActivePhaseSpec || ActivePhaseSpec->BlendRules.IsEmpty() || !ActionSet)
	{
		return -1.f;
	}
	const FAnimBuildActionSpec* Spec = Find(ActiveAction);
	if (!Spec)
	{
		return -1.f;
	}
	FAnimBuildActionContext X = MakeContext();
	X.SinceLanded = SinceLanded;
	X.LandingSpeed = LandingSpeed;
	for (const FAnimBuildBlendRule& R : ActivePhaseSpec->BlendRules)
	{
		if (Holds(R.When, X, *Spec))
		{
			return R.Time;
		}
	}
	return -1.f;
}

bool UAnimBuildActionComponent::OverlayAllowed() const
{
	return bActiveAllowsOverlay;
}

bool UAnimBuildActionComponent::OwnsInput(FName InputAction) const
{
	return ActionSet && ActionSet->Actions.ContainsByPredicate([InputAction](const FAnimBuildActionSpec& S) { return S.InputAction == InputAction && !S.Keys.IsEmpty(); });
}

void UAnimBuildActionComponent::OnInputStarted(const FInputActionInstance& Instance)
{
	const UInputAction* Source = Instance.GetSourceAction();
	if (!Source || !ActionSet)
	{
		return;
	}
	for (const FAnimBuildActionSpec& Spec : ActionSet->Actions)
	{
		if (Spec.InputAction == Source->GetFName())
		{
			PerAction.FindOrAdd(Spec.Name).bInputHeld = true;
			TryStartAction(Spec.Name);
		}
	}
}

void UAnimBuildActionComponent::OnInputCompleted(const FInputActionInstance& Instance)
{
	const UInputAction* Source = Instance.GetSourceAction();
	if (!Source || !ActionSet)
	{
		return;
	}
	for (const FAnimBuildActionSpec& Spec : ActionSet->Actions)
	{
		if (Spec.InputAction == Source->GetFName())
		{
			PerAction.FindOrAdd(Spec.Name).bInputHeld = false;
			if (Spec.Movement == EAnimBuildMovementOwner::CharacterJump)
			{
				if (ACharacter* Character = Cast<ACharacter>(GetOwner()))
				{
					Character->StopJumping();
				}
			}
		}
	}
}
