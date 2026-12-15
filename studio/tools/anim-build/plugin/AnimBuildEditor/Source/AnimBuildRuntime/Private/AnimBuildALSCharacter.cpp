#include "AnimBuildALSCharacter.h"

#include "AnimBuildALSAnimInstance.h"
#include "AnimBuildALSMovement.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Animation/AnimInstance.h"
#include "Animation/AnimMontage.h"
#include "Components/CapsuleComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/World.h"
#include "ReferenceSkeleton.h"
#include "Components/SkeletalMeshComponent.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/Controller.h"
#include "GameFramework/PlayerController.h"
#include "Components/InputComponent.h"
#include "InputCoreTypes.h"
#include "Net/UnrealNetwork.h"
#include "Engine/SkeletalMeshSocket.h"

namespace AnimBuildALSCharacter
{
const FName NAME_RotationAmount(TEXT("RotationAmount"));

float SampleCurve(const TArray<float>& Keys, float X)
{
	if (Keys.IsEmpty())
	{
		return 0.f;
	}
	const float C = FMath::Clamp(X, 0.f, static_cast<float>(Keys.Num() - 1));
	const int32 I = FMath::Min(FMath::FloorToInt(C), Keys.Num() - 2);
	return Keys.Num() == 1 ? Keys[0] : FMath::Lerp(Keys[I], Keys[I + 1], C - I);
}

FVector SampleCurve(const TArray<FVector>& Keys, float X)
{
	if (Keys.IsEmpty())
	{
		return FVector::ZeroVector;
	}
	const float C = FMath::Clamp(X, 0.f, static_cast<float>(Keys.Num() - 1));
	const int32 I = FMath::Min(FMath::FloorToInt(C), Keys.Num() - 2);
	return Keys.Num() == 1 ? Keys[0] : FMath::Lerp(Keys[I], Keys[I + 1], C - I);
}
}


AAnimBuildALSCharacter::AAnimBuildALSCharacter(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer.SetDefaultSubobjectClass<UAnimBuildALSMovementComponent>(ACharacter::CharacterMovementComponentName))
{
	PrimaryActorTick.bCanEverTick = true;
	Debug = CreateDefaultSubobject<UAnimBuildALSDebugComponent>(TEXT("ALSDebug"));
	// ALS AALSCharacter: HeldObjectRoot with a static and a skeletal mesh under it, on the character's mesh
	HeldObjectRoot = CreateDefaultSubobject<USceneComponent>(TEXT("HeldObjectRoot"));
	HeldObjectRoot->SetupAttachment(GetMesh());
	HeldStaticMesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("HeldStaticMesh"));
	HeldStaticMesh->SetupAttachment(HeldObjectRoot);
	HeldStaticMesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	HeldSkeletalMesh = CreateDefaultSubobject<USkeletalMeshComponent>(TEXT("HeldSkeletalMesh"));
	HeldSkeletalMesh->SetupAttachment(HeldObjectRoot);
	HeldSkeletalMesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	// ALS rotates the actor itself (UpdateGroundedRotation); the movement component must not
	bUseControllerRotationYaw = false;
	if (UCharacterMovementComponent* Movement = GetCharacterMovement())
	{
		Movement->bOrientRotationToMovement = false;
		Movement->bUseControllerDesiredRotation = false;
		Movement->GetNavAgentPropertiesRef().bCanCrouch = true;
		// ALS's character: more steering in the air, and no perching above the step height (the engine's default,
		// 40 cm, lets a jump that falls short of a ledge stand on its edge)
		Movement->AirControl = 0.15f;
		Movement->PerchAdditionalHeight = 0.f;
	}
}

void AAnimBuildALSCharacter::BeginPlay()
{
	Super::BeginPlay();
	// ALS: a floor's edge holds the capsule only within radius - 20 cm of its axis (radius 35). The engine's default, 0,
	// lands a jump that falls short of a ledge on the ledge's edge, where ALS's character drops back and catches it
	if (GetCharacterMovement() && GetCapsuleComponent())
	{
		GetCharacterMovement()->PerchRadiusThreshold = GetCapsuleComponent()->GetScaledCapsuleRadius() * 20.f / 35.f;
	}
	UpdateHeldObject();
}

float AAnimBuildALSCharacter::GetGaitSpeed(EAnimBuildGait InGait) const
{
	if (Stance == EAnimBuildStance::Crouching && CrouchSpeed > 0.f)
	{
		// ALS's movement model: crouched it walks (150) and runs (200); no sprint
		return InGait == EAnimBuildGait::Walking ? CrouchSpeed : CrouchSpeed * CrouchRunRatio;
	}
	if (InGait == EAnimBuildGait::Walking)
	{
		return WalkSpeed > 0.f ? WalkSpeed : RunSpeed;
	}
	if (InGait == EAnimBuildGait::Sprinting && SprintSpeed > 0.f)
	{
		return SprintSpeed;
	}
	// running, or sprinting without sprint clips
	return RunSpeed > 0.f ? RunSpeed : WalkSpeed;
}

EAnimBuildGait AAnimBuildALSCharacter::GetAllowedGait() const
{
	// ALS GetAllowedGait: crouching never sprints; a gait the pack has no clips for falls back to its neighbour
	EAnimBuildGait Allowed = DesiredGait;
	if (Stance == EAnimBuildStance::Crouching && Allowed == EAnimBuildGait::Sprinting)
	{
		Allowed = EAnimBuildGait::Running;
	}
	if (Allowed == EAnimBuildGait::Sprinting && (SprintSpeed <= 0.f || RotationMode == EAnimBuildRotationMode::Aiming))
	{
		// ALS GetAllowedGait: aiming runs at most
		Allowed = EAnimBuildGait::Running;
	}
	if (Allowed == EAnimBuildGait::Running && RunSpeed <= 0.f)
	{
		Allowed = EAnimBuildGait::Walking;
	}
	if (Allowed == EAnimBuildGait::Walking && WalkSpeed <= 0.f)
	{
		Allowed = EAnimBuildGait::Running;
	}
	return Allowed;
}

float AAnimBuildALSCharacter::GetMappedSpeed() const
{
	// ALS UALSCharacterMovementComponent::GetMappedSpeed: 0 stopped, 1 walk, 2 run, 3 sprint
	const float Speed = GetVelocity().Size2D();
	const float Walk = GetGaitSpeed(EAnimBuildGait::Walking);
	const float Run = GetGaitSpeed(EAnimBuildGait::Running);
	const float Sprint = GetGaitSpeed(EAnimBuildGait::Sprinting);
	if (Speed > Run && Sprint > Run)
	{
		return FMath::GetMappedRangeValueClamped(FVector2f(Run, Sprint), FVector2f(2.f, 3.f), Speed);
	}
	if (Speed > Walk && Run > Walk)
	{
		return FMath::GetMappedRangeValueClamped(FVector2f(Walk, Run), FVector2f(1.f, 2.f), Speed);
	}
	return Walk > 0.f ? FMath::GetMappedRangeValueClamped(FVector2f(0.f, Walk), FVector2f(0.f, 1.f), Speed) : 0.f;
}

bool AAnimBuildALSCharacter::HasMovementInput() const
{
	const UCharacterMovementComponent* Movement = GetCharacterMovement();
	return Movement && !Movement->GetCurrentAcceleration().IsNearlyZero();
}

void AAnimBuildALSCharacter::UpdateMovement()
{
	UCharacterMovementComponent* Movement = GetCharacterMovement();
	if (!Movement)
	{
		return;
	}
	Gait = GetAllowedGait();
	if (UAnimBuildALSMovementComponent* ALSMovement = Cast<UAnimBuildALSMovementComponent>(Movement))
	{
		// ALS's movement component: the speeds are computed per move from the gait the move carries; the machine that
		// controls the character sets it (a remote client's moves bring theirs to the server)
		if (IsLocallyControlled())
		{
			ALSMovement->AllowedGait = static_cast<uint8>(Gait);
		}
		return;
	}
	const float MaxSpeed = GetMaxSpeedFor(Gait, Movement->GetCurrentAcceleration());
	Movement->MaxWalkSpeed = MaxSpeed;
	Movement->MaxWalkSpeedCrouched = MaxSpeed;
	// ALS UpdateCharacterMovement / GetMappedSpeed: acceleration, braking and friction from the movement curve
	const FVector Curve = GetMovementCurveValue();
	Movement->MaxAcceleration = Curve.X;
	Movement->BrakingDecelerationWalking = StopBrakingDeceleration > 0.f && !HasMovementInput() ? StopBrakingDeceleration : Curve.Y;
	Movement->GroundFriction = Curve.Z;
}

float AAnimBuildALSCharacter::GetMaxSpeedFor(EAnimBuildGait InGait, const FVector& Acceleration) const
{
	float MaxSpeed = GetGaitSpeed(InGait);
	const TArray<float>& DirSpeed = InGait == EAnimBuildGait::Walking ? DirectionSpeedWalk : DirectionSpeedRun;
	if (RotationMode != EAnimBuildRotationMode::VelocityDirection && Stance == EAnimBuildStance::Standing
		&& InGait != EAnimBuildGait::Sprinting && DirSpeed.Num() == 4)
	{
		// strafing: the speed of the input's direction, blended as ALS blends the cycles (|x| + |y| normalised)
		const FVector Dir = GetActorRotation().UnrotateVector(Acceleration);
		const float Sum = FMath::Abs(Dir.X) + FMath::Abs(Dir.Y);
		if (Sum > KINDA_SMALL_NUMBER)
		{
			MaxSpeed *= (FMath::Max(Dir.X, 0.f) * DirSpeed[0] + FMath::Max(-Dir.X, 0.f) * DirSpeed[1]
				+ FMath::Max(-Dir.Y, 0.f) * DirSpeed[2] + FMath::Max(Dir.Y, 0.f) * DirSpeed[3]) / Sum;
		}
	}
	return MaxSpeed;
}

FVector AAnimBuildALSCharacter::GetMovementCurveValue() const
{
	return AnimBuildALSCharacter::SampleCurve(MovementCurve, GetMappedSpeed());
}

void AAnimBuildALSCharacter::SmoothRotation(const FRotator& Target, float TargetInterpSpeed, float ActorInterpSpeed, float DeltaSeconds)
{
	// ALS SmoothCharacterRotation: a constant-speed target, then an exponential approach of the actor to it
	TargetRotation = FMath::RInterpConstantTo(TargetRotation, Target, DeltaSeconds, TargetInterpSpeed);
	SetActorRotation(FMath::RInterpTo(GetActorRotation(), TargetRotation, DeltaSeconds, ActorInterpSpeed));
}

void AAnimBuildALSCharacter::UpdateGroundedRotation(float DeltaSeconds)
{
	const float Speed = GetVelocity().Size2D();
	const bool bMontage = GetMesh() && GetMesh()->GetAnimInstance() && GetMesh()->GetAnimInstance()->IsAnyMontagePlaying()
		&& HasAnyRootMotion();
	const bool bCanUpdateMovingRot = ((Speed > 1.f && HasMovementInput()) || Speed > 150.f) && !bMontage;
	if (bCanUpdateMovingRot)
	{
		// ALS CalculateGroundedRotationRate: the curve at the mapped speed, faster while the camera turns fast
		const float Rate = AnimBuildALSCharacter::SampleCurve(RotationRateCurve, GetMappedSpeed())
			* FMath::GetMappedRangeValueClamped(FVector2f(0.f, 300.f), FVector2f(1.f, 3.f), AimYawRate);
		if (RotationMode == EAnimBuildRotationMode::Aiming)
		{
			// ALS UpdateGroundedRotation, Aiming: straight to the control yaw (target 1000 deg/s, actor interp 20)
			SmoothRotation(FRotator(0.f, GetControlRotation().Yaw, 0.f), 1000.f, 20.f, DeltaSeconds);
		}
		else if (RotationMode == EAnimBuildRotationMode::VelocityDirection || Gait == EAnimBuildGait::Sprinting)
		{
			SmoothRotation(FRotator(0.f, LastVelocityRotation.Yaw, 0.f), RotationMode == EAnimBuildRotationMode::VelocityDirection ? 800.f : 500.f,
			               Rate, DeltaSeconds);
		}
		else
		{
			// ALS adds its YawOffset (per-direction curves, weighted by the velocity blend) to the camera yaw
			const UAnimBuildALSAnimInstance* ALSAnim = GetMesh() ? Cast<UAnimBuildALSAnimInstance>(GetMesh()->GetAnimInstance()) : nullptr;
			const float YawOffset = ALSAnim ? ALSAnim->YawOffset : 0.f;
			SmoothRotation(FRotator(0.f, GetControlRotation().Yaw + YawOffset, 0.f), 500.f, Rate, DeltaSeconds);
		}
		return;
	}
	// not moving: turn-in-place clips rotate the actor through their RotationAmount curve (degrees per 30 fps frame)
	UAnimInstance* Anim = GetMesh() ? GetMesh()->GetAnimInstance() : nullptr;
	const UAnimBuildALSAnimInstance* ALSAnim = Cast<UAnimBuildALSAnimInstance>(Anim);
	// ALS: the curve times RotationScale (the turn angle over the clip's animated angle)
	float RotationAmount = Anim ? Anim->GetCurveValue(AnimBuildALSCharacter::NAME_RotationAmount) * (ALSAnim ? ALSAnim->RotationScale : 1.f) : 0.f;
	// the curve comes back scaled by the montage's blend weight. ALS's turns start rotating after the 0.2 s blend-in;
	// a pack whose turns rotate at once (GASP: most of 90 deg in the first 0.3 s) lost 37 deg to it and stopped at 53.
	// The clip's own rotation is the curve over that weight
	if (const FAnimMontageInstance* Instance = Anim ? Anim->GetActiveMontageInstance() : nullptr)
	{
		// (not for the rotate in place: ALS's own loses the blend-in's share there, 63-71 degrees a loop on its
		// character, and ends that much short of the camera)
		const float Weight = Instance->GetWeight();
		if (Weight > 0.05f && Weight < 1.f && !(ALSAnim && ALSAnim->IsRotatingInPlace()))
		{
			RotationAmount /= Weight;
		}
	}
	if (RotationMode == EAnimBuildRotationMode::Aiming)
	{
		// ALS LimitRotation(-100, 100, 20): the actor never lags the aim by more than 100 degrees
		FRotator Delta = GetControlRotation() - GetActorRotation();
		Delta.Normalize();
		if (Delta.Yaw < -100.f || Delta.Yaw > 100.f)
		{
			SmoothRotation(FRotator(0.f, GetControlRotation().Yaw + (Delta.Yaw > 0.f ? -100.f : 100.f), 0.f), 0.f, 20.f, DeltaSeconds);
		}
	}
	if (FMath::Abs(RotationAmount) > 0.001f)
	{
		AddActorWorldRotation(FRotator(0.f, RotationAmount * (DeltaSeconds / (1.f / 30.f)), 0.f));
		TargetRotation = GetActorRotation();
	}
}

void AAnimBuildALSCharacter::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (DeltaSeconds <= 0.f)
	{
		return;
	}
	if (const APlayerController* Player = Cast<APlayerController>(GetController()); Player && Player->IsLocalController())
	{
		MoveForward(Player->IsInputKeyDown(EKeys::W) ? 1.f : 0.f);
		MoveBackward(Player->IsInputKeyDown(EKeys::S) ? 1.f : 0.f);
		MoveRight(Player->IsInputKeyDown(EKeys::D) ? 1.f : 0.f);
		MoveLeft(Player->IsInputKeyDown(EKeys::A) ? 1.f : 0.f);
	}
	if (Action == EAnimBuildAction::Ragdoll)
	{
		RagdollUpdate(DeltaSeconds);
		bWasFalling = false;
		return;
	}
	if (Action == EAnimBuildAction::Mantle)
	{
		MantleUpdate(DeltaSeconds);
		bWasFalling = false;
		return;
	}
	if (Action != EAnimBuildAction::None)
	{
		// a roll or a get-up lasts as long as its montage, or (ALS's movement action window) to its rule's end time
		const UAnimInstance* Anim = GetMesh() ? GetMesh()->GetAnimInstance() : nullptr;
		const FAnimBuildActionRule* Rule = ActionRules.Find(ActionKey);
		if (!Anim || !ActionMontage || !Anim->Montage_IsPlaying(ActionMontage)
			|| (Rule && Rule->EndTime > 0.f && Anim->Montage_GetPosition(ActionMontage) >= Rule->EndTime))
		{
			EndAction();
		}
	}
	UpdateActionTail();
	const float AimYaw = GetControlRotation().Yaw;
	AimYawRate = FMath::Abs(FRotator::NormalizeAxis(AimYaw - PreviousAimYaw) / DeltaSeconds);
	PreviousAimYaw = AimYaw;
	const FVector Velocity = GetVelocity();
	if (Velocity.Size2D() > 1.f)
	{
		LastVelocityRotation = Velocity.ToOrientationRotator();
	}
	UpdateMovement();
	const UCharacterMovementComponent* Movement = GetCharacterMovement();
	if (IsLocallyControlled() || HasAuthority())
	{
		ReplicatedControlRotation = GetControlRotation();
	}
	if (Movement && Movement->IsMovingOnGround())
	{
		UpdateGroundedRotation(DeltaSeconds);
	}
	else if (Movement && Movement->IsFalling())
	{
		if (!bWasFalling)
		{
			// ALS OnJumped: the flight keeps the direction it started in (moving: the velocity's; else the actor's)
			InAirRotation = Velocity.Size2D() > 100.f ? LastVelocityRotation : GetActorRotation();
		}
		LastFallSpeed = Velocity.Z;
		// ALS UALSMantleComponent::TickComponent: falling with input, catch a ledge in front
		if (HasMovementInput() && MantleCheck(true))
		{
			return;
		}
		// ALS UpdateInAirRotation: toward the direction the flight started in. Not the current velocity's: bouncing
		// off a ledge's corner turned the character away from the ledge, and the catch, which looks along the
		// facing, never found it (seen in PIE: yaw -43 -> 126 in the frame of the bounce, then a fall to the floor)
		SmoothRotation(FRotator(0.f, InAirRotation.Yaw, 0.f), 0.f, 5.f, DeltaSeconds);
	}
	bWasFalling = Movement && Movement->IsFalling();
	if (!Movement || !Movement->IsMovingOnGround())
	{
		TargetRotation = GetActorRotation();
	}
}

void AAnimBuildALSCharacter::Landed(const FHitResult& Hit)
{
	Super::Landed(Hit);
	// ALS-Refactored AAlsCharacter::OnLanded: a landing faster than the threshold with input rolls
	if (RollMontage && -LastFallSpeed >= RollFallSpeed && HasMovementInput() && GetMesh() && GetMesh()->GetAnimInstance())
	{
		if (HasAuthority())
		{
			Multicast_PlayRoll(1.35f);  // ALS OnBreakfall
		}
	}
	LastFallSpeed = 0.f;
}

void AAnimBuildALSCharacter::SetupPlayerInputComponent(UInputComponent* PlayerInputComponent)
{
	Super::SetupPlayerInputComponent(PlayerInputComponent);
	// W / A / S / D are read in Tick: BindAxisKey takes 1D axis keys only (a button key trips an ensure, which the
	// editor files as a crash report on the first PIE of a session)
	PlayerInputComponent->BindAxisKey(EKeys::MouseX, this, &AAnimBuildALSCharacter::LookYaw);
	PlayerInputComponent->BindAxisKey(EKeys::MouseY, this, &AAnimBuildALSCharacter::LookPitch);
	PlayerInputComponent->BindKey(EKeys::SpaceBar, IE_Pressed, this, &AAnimBuildALSCharacter::JumpAction);
	PlayerInputComponent->BindKey(EKeys::C, IE_Pressed, this, &AAnimBuildALSCharacter::StanceAction);
	PlayerInputComponent->BindKey(EKeys::LeftControl, IE_Pressed, this, &AAnimBuildALSCharacter::RollAction);
	PlayerInputComponent->BindKey(EKeys::R, IE_Pressed, this, &AAnimBuildALSCharacter::RagdollAction);
	PlayerInputComponent->BindKey(EKeys::SpaceBar, IE_Released, this, &ACharacter::StopJumping);
	PlayerInputComponent->BindKey(EKeys::LeftShift, IE_Pressed, this, &AAnimBuildALSCharacter::SprintPressed);
	PlayerInputComponent->BindKey(EKeys::LeftShift, IE_Released, this, &AAnimBuildALSCharacter::GaitReleased);
	PlayerInputComponent->BindKey(EKeys::LeftAlt, IE_Pressed, this, &AAnimBuildALSCharacter::WalkPressed);
	PlayerInputComponent->BindKey(EKeys::LeftAlt, IE_Released, this, &AAnimBuildALSCharacter::GaitReleased);
	PlayerInputComponent->BindKey(EKeys::Q, IE_Pressed, this, &AAnimBuildALSCharacter::ToggleRotationMode);
	PlayerInputComponent->BindKey(EKeys::E, IE_Pressed, this, &AAnimBuildALSCharacter::NextOverlayAction);
	PlayerInputComponent->BindKey(EKeys::T, IE_Pressed, this, &AAnimBuildALSCharacter::ToggleShoulder);
	PlayerInputComponent->BindKey(EKeys::V, IE_Pressed, this, &AAnimBuildALSCharacter::ToggleViewMode);
	PlayerInputComponent->BindKey(EKeys::One, IE_Pressed, this, &AAnimBuildALSCharacter::ToggleDebugHud);
	PlayerInputComponent->BindKey(EKeys::Two, IE_Pressed, this, &AAnimBuildALSCharacter::ToggleDebugTraces);
	PlayerInputComponent->BindKey(EKeys::RightMouseButton, IE_Pressed, this, &AAnimBuildALSCharacter::AimPressed);
	PlayerInputComponent->BindKey(EKeys::RightMouseButton, IE_Released, this, &AAnimBuildALSCharacter::AimReleased);
}

void AAnimBuildALSCharacter::MoveAxis(float Value, EAxis::Type Axis)
{
	if (Value != 0.f && Controller)
	{
		// camera relative, as ALS's ForwardMovementAction / RightMovementAction
		AddMovementInput(FRotationMatrix(FRotator(0.f, GetControlRotation().Yaw, 0.f)).GetScaledAxis(Axis), Value);
	}
}

void AAnimBuildALSCharacter::NextOverlayAction()
{
	SetOverlayIndex(OverlayIndex + 1);
}

void AAnimBuildALSCharacter::SetOverlayIndex(int32 Index)
{
	UAnimBuildALSAnimInstance* ALSAnim = GetMesh() ? Cast<UAnimBuildALSAnimInstance>(GetMesh()->GetAnimInstance()) : nullptr;
	const int32 Count = ALSAnim ? ALSAnim->GetOverlayCount() : 0;
	OverlayIndex = Count > 0 ? ((Index % Count) + Count) % Count : 0;
	OnRep_OverlayIndex();
	if (!HasAuthority())
	{
		Server_SetOverlayIndex(OverlayIndex);
	}
}

void AAnimBuildALSCharacter::Server_SetOverlayIndex_Implementation(int32 Index)
{
	// set here, not through SetOverlayIndex: where the RPC runs locally (a client world driven by editor script, which
	// runs RPCs in place) that would call itself without end
	UAnimBuildALSAnimInstance* ALSAnim = GetMesh() ? Cast<UAnimBuildALSAnimInstance>(GetMesh()->GetAnimInstance()) : nullptr;
	const int32 Count = ALSAnim ? ALSAnim->GetOverlayCount() : 0;
	OverlayIndex = Count > 0 ? ((Index % Count) + Count) % Count : 0;
	OnRep_OverlayIndex();
}

void AAnimBuildALSCharacter::OnRep_OverlayIndex()
{
	if (UAnimBuildALSAnimInstance* ALSAnim = GetMesh() ? Cast<UAnimBuildALSAnimInstance>(GetMesh()->GetAnimInstance()) : nullptr)
	{
		ALSAnim->SetOverlayIndex(OverlayIndex);
	}
	UpdateHeldObject();
}

void AAnimBuildALSCharacter::ClearHeldObject()
{
	if (HeldStaticMesh)
	{
		HeldStaticMesh->SetStaticMesh(nullptr);
	}
	if (HeldSkeletalMesh)
	{
		HeldSkeletalMesh->SetSkeletalMesh(nullptr);
		HeldSkeletalMesh->SetAnimInstanceClass(nullptr);
	}
}

void AAnimBuildALSCharacter::UpdateHeldObject()
{
	ClearHeldObject();
	const UAnimBuildALSAnimInstance* ALSAnim = GetMesh() ? Cast<UAnimBuildALSAnimInstance>(GetMesh()->GetAnimInstance()) : nullptr;
	if (!ALSAnim || !HeldObjectRoot || Action == EAnimBuildAction::Ragdoll || !ALSAnim->OverlayNames.IsValidIndex(OverlayIndex))
	{
		return;
	}
	const FAnimBuildHeldObject* Held = HeldObjects.Find(ALSAnim->OverlayNames[OverlayIndex]);
	if (!Held)
	{
		return;
	}
	if (Held->StaticMesh)
	{
		HeldStaticMesh->SetStaticMesh(Held->StaticMesh);
	}
	else if (Held->SkeletalMesh)
	{
		HeldSkeletalMesh->SetSkeletalMesh(Held->SkeletalMesh);
		if (Held->AnimClass)
		{
			HeldSkeletalMesh->SetAnimInstanceClass(Held->AnimClass);
		}
	}
	// ALS: at "VB LHS / RHS_ik_hand_gun", ik_hand_gun as seen from the hand
	const TArray<FTransform>& Offsets = Held->bLeftHand ? ALSAnim->OverlayHeldOffsetL : ALSAnim->OverlayHeldOffsetR;
	const FTransform HandToGun = Offsets.IsValidIndex(OverlayIndex) ? Offsets[OverlayIndex] : FTransform::Identity;
	HeldObjectRoot->AttachToComponent(GetMesh(), FAttachmentTransformRules::SnapToTargetNotIncludingScale, Held->bLeftHand ? HeldHandBoneL : HeldHandBoneR);
	HeldObjectRoot->SetRelativeTransform(FTransform(HandToGun.GetRotation(), HandToGun.GetLocation() + Held->Offset));
}

void AAnimBuildALSCharacter::SetDesiredGait(EAnimBuildGait NewGait)
{
	DesiredGait = NewGait;
	if (!HasAuthority())
	{
		Server_SetDesiredGait(NewGait);
	}
}

void AAnimBuildALSCharacter::Server_SetDesiredGait_Implementation(EAnimBuildGait NewGait)
{
	DesiredGait = NewGait;
}

void AAnimBuildALSCharacter::SetRotationMode(EAnimBuildRotationMode NewMode)
{
	RotationMode = NewMode;
	if (!HasAuthority())
	{
		Server_SetRotationMode(NewMode);
	}
}

void AAnimBuildALSCharacter::Server_SetRotationMode_Implementation(EAnimBuildRotationMode NewMode)
{
	RotationMode = NewMode;
}

FRotator AAnimBuildALSCharacter::GetAimingRotation() const
{
	return Controller ? GetControlRotation() : ReplicatedControlRotation;
}

void AAnimBuildALSCharacter::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(AAnimBuildALSCharacter, DesiredGait);
	DOREPLIFETIME(AAnimBuildALSCharacter, RotationMode);
	DOREPLIFETIME(AAnimBuildALSCharacter, OverlayIndex);
	DOREPLIFETIME_CONDITION(AAnimBuildALSCharacter, ReplicatedControlRotation, COND_SkipOwner);
}

FAnimBuildCameraParams AAnimBuildALSCharacter::GetCameraParams() const
{
	static const TCHAR* ModeNames[] = {TEXT("Velocity"), TEXT("Looking"), TEXT("Aiming")};
	static const TCHAR* GaitNames[] = {TEXT("Walk"), TEXT("Run"), TEXT("Sprint")};
	const FString Mode = ModeNames[FMath::Clamp(static_cast<int32>(RotationMode), 0, 2)];
	const FString StanceName = bIsCrouched ? TEXT("Crouch") : TEXT("Stand");
	TArray<FString> Keys;
	if (Action == EAnimBuildAction::Ragdoll)
	{
		Keys.Add(TEXT("Ragdoll"));
	}
	if (GetCharacterMovement() && GetCharacterMovement()->IsFalling())
	{
		Keys.Add(TEXT("InAir"));
	}
	Keys.Add(Mode + TEXT("_") + StanceName + TEXT("_") + GaitNames[FMath::Clamp(static_cast<int32>(Gait), 0, 2)]);
	Keys.Add(Mode + TEXT("_") + StanceName);
	Keys.Add(Mode);
	Keys.Add(TEXT("Default"));
	for (const FString& Key : Keys)
	{
		if (const FAnimBuildCameraParams* Found = CameraStates.Find(FName(*Key)))
		{
			return *Found;
		}
	}
	return FAnimBuildCameraParams();
}

FTransform AAnimBuildALSCharacter::GetThirdPersonPivotTarget() const
{
	// ALS: halfway between the head and the root
	const USkeletalMeshComponent* Body = GetMesh();
	const FVector Root = Body ? Body->GetComponentLocation() : GetActorLocation();
	const FVector Head = Body && Body->GetBoneIndex(HeadBone) != INDEX_NONE ? Body->GetSocketLocation(HeadBone) : GetActorLocation();
	return FTransform(GetActorRotation(), (Head + Root) * 0.5f);
}

FVector AAnimBuildALSCharacter::GetFirstPersonCameraTarget() const
{
	const USkeletalMeshComponent* Body = GetMesh();
	if (Body && Body->DoesSocketExist(TEXT("FP_Camera")))
	{
		return Body->GetSocketLocation(TEXT("FP_Camera"));
	}
	// a skeleton without ALS's FP_Camera socket: a little in front of the head
	return Body ? Body->GetSocketLocation(HeadBone) + GetActorForwardVector() * 10.f : GetActorLocation();
}

FVector AAnimBuildALSCharacter::GetCameraTraceOrigin() const
{
	const USkeletalMeshComponent* Body = GetMesh();
	const FName Socket = bRightShoulder ? TEXT("TP_CameraTrace_R") : TEXT("TP_CameraTrace_L");
	if (Body && Body->DoesSocketExist(Socket))
	{
		return Body->GetSocketLocation(Socket);
	}
	return Body ? Body->GetSocketLocation(HeadBone) : GetActorLocation();
}

void AAnimBuildALSCharacter::AimPressed()
{
	if (RotationMode != EAnimBuildRotationMode::Aiming)
	{
		ModeBeforeAiming = RotationMode;
		SetRotationMode(EAnimBuildRotationMode::Aiming);
	}
}

void AAnimBuildALSCharacter::AimReleased()
{
	if (RotationMode == EAnimBuildRotationMode::Aiming)
	{
		SetRotationMode(ModeBeforeAiming);
	}
}

void AAnimBuildALSCharacter::ToggleRotationMode()
{
	if (RotationMode == EAnimBuildRotationMode::Aiming)
	{
		ModeBeforeAiming = ModeBeforeAiming == EAnimBuildRotationMode::VelocityDirection ? EAnimBuildRotationMode::LookingDirection
		                                                                                 : EAnimBuildRotationMode::VelocityDirection;
		return;
	}
	SetRotationMode(RotationMode == EAnimBuildRotationMode::VelocityDirection ? EAnimBuildRotationMode::LookingDirection
	                                                                          : EAnimBuildRotationMode::VelocityDirection);
}

void AAnimBuildALSCharacter::OnStartCrouch(float HalfHeightAdjust, float ScaledHalfHeightAdjust)
{
	Super::OnStartCrouch(HalfHeightAdjust, ScaledHalfHeightAdjust);
	Stance = EAnimBuildStance::Crouching;
}

void AAnimBuildALSCharacter::OnEndCrouch(float HalfHeightAdjust, float ScaledHalfHeightAdjust)
{
	Super::OnEndCrouch(HalfHeightAdjust, ScaledHalfHeightAdjust);
	Stance = EAnimBuildStance::Standing;
}

void AAnimBuildALSCharacter::PlayAction(UAnimMontage* Montage, float PlayRate, EAnimBuildAction NewAction, FName Key)
{
	UAnimInstance* Anim = GetMesh() ? GetMesh()->GetAnimInstance() : nullptr;
	int32 Override = 0;
	Montage = ResolveAction(Key, Montage, Override);
	if (Montage && Anim && Anim->Montage_Play(Montage, PlayRate) > 0.f)
	{
		Action = NewAction;
		ActionMontage = Montage;
		ActionKey = Key;
		OverlayOverride = Override;
		TailMontage = nullptr;
	}
}

UAnimMontage* AAnimBuildALSCharacter::ResolveAction(FName Key, UAnimMontage* Default, int32& OutOverride) const
{
	OutOverride = 0;
	const UAnimBuildALSAnimInstance* ALSAnim = GetMesh() ? Cast<UAnimBuildALSAnimInstance>(GetMesh()->GetAnimInstance()) : nullptr;
	if (Key.IsNone() || !ALSAnim || !ALSAnim->OverlayNames.IsValidIndex(OverlayIndex))
	{
		return Default;
	}
	const FAnimBuildActionVariant* Variant = ActionVariants.Find(FName(*FString::Printf(TEXT("%s.%s"), *Key.ToString(), *ALSAnim->OverlayNames[OverlayIndex].ToString())));
	if (!Variant)
	{
		return Default;
	}
	OutOverride = Variant->OverlayOverride;
	return Variant->Montage ? Variant->Montage.Get() : Default;
}

void AAnimBuildALSCharacter::EndAction()
{
	if (const FAnimBuildActionRule* Rule = ActionRules.Find(ActionKey))
	{
		TailRule = *Rule;
		TailMontage = ActionMontage;
	}
	Action = EAnimBuildAction::None;
	ActionMontage = nullptr;
	ActionKey = NAME_None;
	OverlayOverride = 0;
}

void AAnimBuildALSCharacter::UpdateActionTail()
{
	UAnimInstance* Anim = GetMesh() ? GetMesh()->GetAnimInstance() : nullptr;
	if (!TailMontage || !Anim || !Anim->Montage_IsPlaying(TailMontage) || TailRule.EarlyOutStart < 0.f)
	{
		TailMontage = nullptr;
		return;
	}
	if (Anim->Montage_GetPosition(TailMontage) < TailRule.EarlyOutStart)
	{
		return;
	}
	const UCharacterMovementComponent* Movement = GetCharacterMovement();
	if ((TailRule.bEarlyOutInAir && Movement && Movement->IsFalling()) || (TailRule.bEarlyOutCrouched && bIsCrouched)
		|| (TailRule.bEarlyOutInput && HasMovementInput()))
	{
		Anim->Montage_Stop(TailRule.EarlyOutBlend, TailMontage);
		TailMontage = nullptr;
	}
}

void AAnimBuildALSCharacter::JumpAction()
{
	if (Action == EAnimBuildAction::Ragdoll)
	{
		RagdollEnd();
		return;
	}
	if (Action != EAnimBuildAction::None)
	{
		return;
	}
	const UCharacterMovementComponent* Movement = GetCharacterMovement();
	if (Movement && Movement->IsMovingOnGround())
	{
		if (Stance == EAnimBuildStance::Crouching)
		{
			UnCrouch();
			return;
		}
		if (MantleCheck(false))
		{
			return;
		}
	}
	Jump();
}

void AAnimBuildALSCharacter::StanceAction()
{
	if (Action != EAnimBuildAction::None)
	{
		return;
	}
	if (Stance == EAnimBuildStance::Crouching)
	{
		UnCrouch();
	}
	else if (GetCharacterMovement() && GetCharacterMovement()->IsMovingOnGround())
	{
		Crouch();
	}
}

void AAnimBuildALSCharacter::RollAction()
{
	if (!HasAuthority())
	{
		Server_RollAction();
		return;
	}
	RollActionAuthority();
}

void AAnimBuildALSCharacter::RollActionAuthority()
{
	if (Action == EAnimBuildAction::None && GetCharacterMovement() && GetCharacterMovement()->IsMovingOnGround())
	{
		Multicast_PlayRoll(RollPlayRate);
	}
}

void AAnimBuildALSCharacter::Server_RollAction_Implementation()
{
	RollActionAuthority();
}

void AAnimBuildALSCharacter::Multicast_PlayRoll_Implementation(float PlayRate)
{
	DoRoll(PlayRate);
}

void AAnimBuildALSCharacter::DoRoll(float PlayRate)
{
	PlayAction(RollMontage, PlayRate, EAnimBuildAction::Roll, TEXT("Roll"));
}

void AAnimBuildALSCharacter::RagdollAction()
{
	if (Action == EAnimBuildAction::Ragdoll)
	{
		RagdollEnd();
	}
	else
	{
		RagdollStart();
	}
}

bool AAnimBuildALSCharacter::MantleCheck(bool bFalling)
{
	const float Rise = FMath::Max(MantleLowMontage && MantleLowZ.Num() > 1 ? -MantleLowZ[0] : 0.f,
	                              MantleHighMontage && MantleHighZ.Num() > 1 ? -MantleHighZ[0] : 0.f);
	UCharacterMovementComponent* Movement = GetCharacterMovement();
	const UCapsuleComponent* Capsule = GetCapsuleComponent();
	if (Action != EAnimBuildAction::None || Rise <= 0.f || !Movement || !Capsule || !GetWorld())
	{
		return false;
	}
	// ALS's trace settings (grounded: ledges 50..250 cm within 75 cm; falling: 50..150 within 70; radius 30) are sized
	// for its mannequin and its 2 m mantle: the reach and radius scale with this character, the highest ledge is ALS's
	// share of the pack's highest climb (250 / 200 grounded, 150 / 200 falling; GASP's climb is 250 cm)
	const float HalfHeight = Capsule->GetScaledCapsuleHalfHeight();
	const float S = FMath::Max(BodyScale, 0.1f);
	const float MinLedge = 50.f * S;
	const float MaxLedge = FMath::Max(MinLedge + 1.f, Rise * (bFalling ? 0.75f : 1.25f));
	const float Reach = (bFalling ? 70.f : 75.f) * S;
	const float Radius = 30.f * S;
	// Step 1: forward, for a wall the character cannot walk on
	const FVector Dir = GetActorForwardVector();
	const FVector Base = GetActorLocation() - FVector(0.f, 0.f, HalfHeight + 2.f);
	FVector Start = Base - Dir * 30.f * S;
	Start.Z += (MaxLedge + MinLedge) / 2.f;
	FCollisionQueryParams Params(SCENE_QUERY_STAT(AnimBuildALSMantle), false, this);
	FHitResult Hit;
	GetWorld()->SweepSingleByChannel(Hit, Start, Start + Dir * Reach, FQuat::Identity, ECC_Visibility,
	                                 FCollisionShape::MakeCapsule(Radius, 1.f + (MaxLedge - MinLedge) / 2.f), Params);
	if (!Hit.IsValidBlockingHit() || Movement->IsWalkable(Hit))
	{
		return false;
	}
	const FVector WallPoint = Hit.ImpactPoint;
	const FVector WallNormal = Hit.ImpactNormal;
	// Step 2: down onto the top, 15 cm in from the wall's face
	FVector DownEnd = WallPoint;
	DownEnd.Z = Base.Z;
	DownEnd -= WallNormal * 15.f * S;
	FVector DownStart = DownEnd;
	DownStart.Z += MaxLedge + Radius + 1.f;
	if (!GetWorld()->SweepSingleByChannel(Hit, DownStart, DownEnd, FQuat::Identity, ECC_Visibility, FCollisionShape::MakeSphere(Radius), Params)
		|| !Movement->IsWalkable(Hit))
	{
		return false;
	}
	// Step 3: room for the capsule to stand there
	const FVector Target(Hit.Location.X, Hit.Location.Y, Hit.ImpactPoint.Z + HalfHeight + 2.f);
	if (GetWorld()->OverlapBlockingTestByChannel(Target + FVector(0.f, 0.f, 2.f), FQuat::Identity, ECC_Visibility,
	                                             FCollisionShape::MakeCapsule(Capsule->GetScaledCapsuleRadius(), HalfHeight), Params))
	{
		return false;
	}
	const float Height = Target.Z - GetActorLocation().Z;
	if (Height < MinLedge * 0.5f)
	{
		return false;
	}
	const FRotator LedgeRotation = (WallNormal * FVector(-1.f, -1.f, 0.f)).ToOrientationRotator();
	UPrimitiveComponent* Ledge = Hit.GetComponent();
	DoMantleStart(Height, Target, LedgeRotation, bFalling, Ledge);
	if (HasAuthority())
	{
		Multicast_MantleStart(Height, Target, LedgeRotation, bFalling, Ledge);
	}
	else
	{
		Server_MantleStart(Height, Target, LedgeRotation, bFalling, Ledge);
	}
	return true;
}

void AAnimBuildALSCharacter::Server_MantleStart_Implementation(float Height, FVector LedgeLocation, FRotator LedgeRotation, bool bFalling, UPrimitiveComponent* Ledge)
{
	Multicast_MantleStart(Height, LedgeLocation, LedgeRotation, bFalling, Ledge);
}

void AAnimBuildALSCharacter::Multicast_MantleStart_Implementation(float Height, FVector LedgeLocation, FRotator LedgeRotation, bool bFalling, UPrimitiveComponent* Ledge)
{
	// the machine that found the ledge has started already
	if (!IsLocallyControlled() && Action != EAnimBuildAction::Mantle)
	{
		DoMantleStart(Height, LedgeLocation, LedgeRotation, bFalling, Ledge);
	}
}

void AAnimBuildALSCharacter::DoMantleStart(float Height, const FVector& LedgeLocation, const FRotator& LedgeRotation, bool bFalling, UPrimitiveComponent* Ledge)
{
	MantleLedge = Ledge;
	if (Ledge)
	{
		// ALS MantleStart Step 2: the target in the ledge component's local space
		MantleTargetLocal = FTransform(LedgeRotation, LedgeLocation).GetRelativeTransform(Ledge->GetComponentTransform());
	}
	MantleStart(Height, LedgeLocation, LedgeRotation, bFalling);
}

void AAnimBuildALSCharacter::MantleStart(float Height, const FVector& LedgeLocation, const FRotator& LedgeRotation, bool bFalling)
{
	const float LowRise = MantleLowMontage && MantleLowZ.Num() > 1 ? -MantleLowZ[0] : 0.f;
	const float HighRise = MantleHighMontage && MantleHighZ.Num() > 1 ? -MantleHighZ[0] : 0.f;
	// ALS: HighMantle above 125 cm (between its 1 m and 2 m clips); here, above the middle of the pack's two rises
	// In the air (ALS FallingCatch) it is the high mantle whatever the height: seen in PIE on ALS's character, the
	// catch plays Mantle_2m from 0.6 s
	const bool bHigh = HighRise > 0.f && (LowRise <= 0.f || bFalling || Height > (LowRise + HighRise) / 2.f);
	// ALS GetMantleAsset: the 1 m mantle by the overlay state (left / right hand, two hands, box)
	int32 Override = 0;
	const FName Key = bHigh ? TEXT("MantleHigh") : TEXT("MantleLow");
	UAnimMontage* Montage = ResolveAction(Key, bHigh ? MantleHighMontage : MantleLowMontage, Override);
	MantleZ = bHigh ? MantleHighZ : MantleLowZ;
	MantleForward = bHigh ? MantleHighForward : MantleLowForward;
	UAnimInstance* Anim = GetMesh() ? GetMesh()->GetAnimInstance() : nullptr;
	if (!Montage || !Anim || MantleZ.Num() < 2 || MantleForward.Num() != MantleZ.Num())
	{
		return;
	}
	const float Rise = -MantleZ[0];
	// a ledge higher than the clip climbs stretches the climb; a lower one starts the clip where that much is left
	// (ALS: StartingPosition from the mantle height)
	MantleZScale = FMath::Max(1.f, Height / FMath::Max(Rise, 1.f));
	MantleTarget = LedgeLocation;
	MantleTargetRotation = LedgeRotation;
	// how far short of the ledge spot the character stands, along the facing (<= 0): the path never pulls it back from there
	MantleStartForward = FMath::Min(0.f, FVector::DotProduct(GetActorLocation() - MantleTarget, MantleTargetRotation.Vector()));
	int32 RiseStart = 0;
	while (RiseStart < MantleZ.Num() - 1 && MantleZ[RiseStart + 1] <= MantleZ[0] + 1.f)
	{
		++RiseStart;
	}
	int32 I = 0;
	// the catch never starts later than where MantleCatchShare of the climb is left: a low ledge caught in the air
	// still shows the hang and the pull-up (ALS: LowStartPosition 0.6 s at LowHeight 125 of 200)
	const float PathHeight = bFalling && bHigh ? FMath::Max(Height, MantleCatchShare * Rise) : Height;
	MantleRate = bHigh ? FMath::Max(MantleHighPlayRate, 0.1f) : 1.f;
	while (I < MantleZ.Num() - 2 && -MantleZ[I + 1] * MantleZScale > PathHeight + 1.f)
	{
		++I;
	}
	// a clip that walks up to the wall before it climbs (GASP's mantles: ~50 cm of approach): skip the steps the
	// character has already made. A clip that winds up in place (ALS's) plays whole
	while (I < RiseStart - 1 && MantleForward[RiseStart] - MantleForward[I] > 1.f && MantleForward[I + 1] < MantleStartForward)
	{
		++I;
	}
	MantleStartTime = I / 30.f;
	MantleElapsed = 0.f;
	MantleStartRotation = GetActorRotation();
	const FVector AnimStart = MantleTarget + MantleTargetRotation.Vector() * FMath::Max(MantleForward[I], MantleStartForward)
		+ FVector(0.f, 0.f, MantleZ[I] * MantleZScale);
	MantleCorrection = GetActorLocation() - AnimStart;
	GetCharacterMovement()->SetMovementMode(MOVE_None);
	Action = EAnimBuildAction::Mantle;
	ActionMontage = Montage;
	ActionKey = Key;
	OverlayOverride = Override;
	TailMontage = nullptr;
	Anim->Montage_Play(Montage, MantleRate, EMontagePlayReturnType::MontageLength, MantleStartTime, false);
}

void AAnimBuildALSCharacter::MantleUpdate(float DeltaSeconds)
{
	if (const UPrimitiveComponent* Ledge = MantleLedge.Get())
	{
		// ALS MantleUpdate Step 1: follow the ledge if it moves
		const FTransform World = MantleTargetLocal * Ledge->GetComponentTransform();
		MantleTarget = World.GetLocation();
		MantleTargetRotation = World.Rotator();
	}
	MantleElapsed += DeltaSeconds;
	const float Frame = (MantleStartTime + MantleElapsed * MantleRate) * 30.f;
	const FVector Offset = MantleTargetRotation.Vector() * FMath::Max(AnimBuildALSCharacter::SampleCurve(MantleForward, Frame), MantleStartForward)
		+ FVector(0.f, 0.f, AnimBuildALSCharacter::SampleCurve(MantleZ, Frame) * MantleZScale);
	// where the character stood blends onto the clip's path (ALS: the correction alphas of its mantle curves)
	const float Blend = FMath::SmoothStep(0.f, 1.f, MantleElapsed / FMath::Max(MantleBlendTime, 0.01f));
	const bool bDone = Frame >= MantleZ.Num() - 1;
	const FRotator Rotation = FQuat::Slerp(MantleStartRotation.Quaternion(), MantleTargetRotation.Quaternion(), Blend).Rotator();
	SetActorLocationAndRotation(bDone ? MantleTarget : MantleTarget + Offset + MantleCorrection * (1.f - Blend), Rotation);
	TargetRotation = Rotation;
	if (bDone)
	{
		GetCharacterMovement()->SetMovementMode(MOVE_Walking);
		EndAction();
	}
}

void AAnimBuildALSCharacter::RagdollStart()
{
	if (Action == EAnimBuildAction::Ragdoll)
	{
		return;
	}
	if (HasAuthority())
	{
		Multicast_RagdollStart();
	}
	else
	{
		Server_RagdollAction();
	}
}

void AAnimBuildALSCharacter::RagdollEnd()
{
	if (Action != EAnimBuildAction::Ragdoll)
	{
		return;
	}
	if (HasAuthority())
	{
		Multicast_RagdollEnd(GetActorLocation());
	}
	else
	{
		Server_RagdollAction();
	}
}

void AAnimBuildALSCharacter::Server_RagdollAction_Implementation()
{
	if (Action == EAnimBuildAction::Ragdoll)
	{
		Multicast_RagdollEnd(GetActorLocation());
	}
	else
	{
		Multicast_RagdollStart();
	}
}

void AAnimBuildALSCharacter::Multicast_RagdollStart_Implementation()
{
	DoRagdollStart();
}

void AAnimBuildALSCharacter::Multicast_RagdollEnd_Implementation(FVector CharacterLocation)
{
	// ALS Multicast_RagdollEnd: everyone gets up where the server's ragdoll lay
	if (!HasAuthority())
	{
		SetActorLocation(CharacterLocation);
	}
	DoRagdollEnd();
}

void AAnimBuildALSCharacter::DoRagdollStart()
{
	USkeletalMeshComponent* Body = GetMesh();
	if (Action == EAnimBuildAction::Ragdoll || !Body || !Body->GetPhysicsAsset() || !GetCharacterMovement())
	{
		return;
	}
	if (!bHasPelvisFront && Body->GetSkeletalMeshAsset())
	{
		// the pelvis's local axis that faces the character's front in the reference pose (ALS: the pelvis roll's sign,
		// which holds for its skeleton only): it points up when the ragdoll lies on its back
		const FReferenceSkeleton& Ref = Body->GetSkeletalMeshAsset()->GetRefSkeleton();
		FTransform PelvisCS = FTransform::Identity;
		for (int32 I = Ref.FindBoneIndex(PelvisBone); I != INDEX_NONE; I = Ref.GetParentIndex(I))
		{
			PelvisCS = PelvisCS * Ref.GetRefBonePose()[I];
		}
		PelvisFrontLocal = PelvisCS.GetRotation().UnrotateVector(Body->GetRelativeRotation().UnrotateVector(FVector::ForwardVector));
		bHasPelvisFront = true;
	}
	// ALS RagdollStart: no movement mode, no capsule collision, the mesh simulates from the pelvis, montages stop
	GetCharacterMovement()->SetMovementMode(MOVE_None);
	Action = EAnimBuildAction::Ragdoll;
	ActionMontage = nullptr;
	// ALS RagdollStart: ClearHeldObject
	ClearHeldObject();
	ActionKey = NAME_None;
	OverlayOverride = 0;
	TailMontage = nullptr;
	GetCapsuleComponent()->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	MeshCollisionEnabled = Body->GetCollisionEnabled();
	MeshObjectType = Body->GetCollisionObjectType();
	Body->SetCollisionObjectType(ECC_PhysicsBody);
	Body->SetCollisionEnabled(ECollisionEnabled::QueryAndPhysics);
	Body->SetAllBodiesBelowSimulatePhysics(PelvisBone, true, true);
	if (Body->GetAnimInstance())
	{
		Body->GetAnimInstance()->Montage_Stop(0.2f);
	}
}

void AAnimBuildALSCharacter::RagdollUpdate(float DeltaSeconds)
{
	USkeletalMeshComponent* Body = GetMesh();
	RagdollVelocity = Body->GetPhysicsLinearVelocity(PelvisBone);
	// ALS RagdollUpdate: joint strength from the speed (a fast ragdoll holds the flail pose), no gravity past -4000
	Body->SetAllMotorsAngularDriveParams(FMath::GetMappedRangeValueClamped(FVector2f(0.f, 1000.f), FVector2f(0.f, 25000.f), RagdollVelocity.Size()),
	                                     0.f, 0.f, false);
	Body->SetEnableGravity(RagdollVelocity.Z > -4000.f);
	// ALS SetActorLocationDuringRagdoll: the actor follows the pelvis, kept above the floor, and turns to how the body lies
	const FVector Pelvis = Body->GetSocketLocation(PelvisBone);
	bRagdollFaceUp = (Body->GetSocketQuaternion(PelvisBone) * PelvisFrontLocal).Z > 0.f;
	// the yaw the get-up needs, from where the head lies; only once the body lies (upright, the pelvis-to-head
	// direction has no heading and the actor would spin)
	const FVector ToHead = Body->GetSocketLocation(HeadBone) - Pelvis;
	FRotator Rotation = GetActorRotation();
	if (ToHead.Size2D() > 0.5f * ToHead.Size())
	{
		const float HeadYaw = FMath::RadiansToDegrees(FMath::Atan2(ToHead.Y, ToHead.X));
		Rotation = FRotator(0.f, FRotator::NormalizeAxis(HeadYaw - (bRagdollFaceUp ? GetUpBackHeadYaw : GetUpFrontHeadYaw)), 0.f);
	}
	// ALS puts the capsule's base on the floor under the pelvis, or a capsule half height (its 90 cm: about the pelvis's
	// standing height) under a pelvis in the air. That keeps the mesh's origin, and the physics asset's kinematic root
	// body with it, at the feet. With a shorter capsule (this builder's is half the pelvis height) the same code left
	// that body at the thighs: after one long frame the actor's catch-up step swept it through the ragdoll and threw it
	// off at 4000 cm/s. So the distances are the pelvis's standing height, not the capsule's
	const float HalfHeight = GetCapsuleComponent()->GetScaledCapsuleHalfHeight();
	const float PelvisHeight = FMath::Max(96.75f * BodyScale, HalfHeight);
	FCollisionQueryParams Params(SCENE_QUERY_STAT(AnimBuildALSRagdoll), false, this);
	FHitResult Hit;
	bRagdollOnGround = GetWorld()->LineTraceSingleByChannel(Hit, Pelvis, Pelvis - FVector(0.f, 0.f, PelvisHeight), ECC_Visibility, Params);
	FVector Location = Pelvis;
	Location.Z = (bRagdollOnGround ? Hit.ImpactPoint.Z : Pelvis.Z - PelvisHeight) + HalfHeight + 2.f;
	SetActorLocationAndRotation(Location, Rotation);
	TargetRotation = Rotation;
}

void AAnimBuildALSCharacter::DoRagdollEnd()
{
	USkeletalMeshComponent* Body = GetMesh();
	if (Action != EAnimBuildAction::Ragdoll || !Body)
	{
		return;
	}
	// ALS RagdollEnd: save the pose for the graph to blend out of, then get up (on the ground) or fall on
	if (Body->GetAnimInstance())
	{
		Body->GetAnimInstance()->SavePoseSnapshot(TEXT("RagdollPose"));
	}
	Action = EAnimBuildAction::None;
	if (bRagdollOnGround)
	{
		GetCharacterMovement()->SetMovementMode(MOVE_Walking);
		UpdateHeldObject();
		PlayAction(bRagdollFaceUp ? GetUpBackMontage : GetUpFrontMontage, 1.f, EAnimBuildAction::GetUp, bRagdollFaceUp ? TEXT("GetUpBack") : TEXT("GetUpFront"));
	}
	else
	{
		GetCharacterMovement()->SetMovementMode(MOVE_Falling);
		GetCharacterMovement()->Velocity = RagdollVelocity;
		UpdateHeldObject();
	}
	GetCapsuleComponent()->SetCollisionEnabled(ECollisionEnabled::QueryAndPhysics);
	Body->SetCollisionObjectType(MeshObjectType);
	Body->SetCollisionEnabled(MeshCollisionEnabled);
	Body->SetAllBodiesSimulatePhysics(false);
	RagdollVelocity = FVector::ZeroVector;
}
