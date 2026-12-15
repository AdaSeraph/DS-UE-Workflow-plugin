#include "AnimBuildCharacter.h"
#include "PoseSearch/AnimNode_MotionMatching.h"
#include "BoneControllers/AnimNode_OrientationWarping.h"
#include "Animation/AnimClassInterface.h"

#include "AnimBuildMotionMatchingAnimInstance.h"
#include "AnimBuildActions.h"
#include "AnimBuildCombatCombo.h"
#include "AnimBuildHubGameMode.h"
#include "Animation/AnimSequenceBase.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/StaticMesh.h"
#include "Engine/Engine.h"
#include "EngineUtils.h"
#include "Engine/GameViewportClient.h"
#include "Engine/LocalPlayer.h"
#include "EnhancedInputComponent.h"
#include "EnhancedInputSubsystems.h"
#include "Camera/CameraComponent.h"
#include "Components/CapsuleComponent.h"
#include "GameFramework/SpringArmComponent.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/PlayerController.h"
#include "InputAction.h"
#include "InputKeyEventArgs.h"
#include "InputMappingContext.h"
#include "InputModifiers.h"

namespace
{
constexpr int32 HelpKey = 0x41420001;  // on-screen message slots, replaced rather than stacked
constexpr int32 StatusKey = 0x41420002;
}

AAnimBuildCharacter::AAnimBuildCharacter(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
	GetCharacterMovement()->GetNavAgentPropertiesRef().bCanCrouch = true;
	ActionComponent = CreateDefaultSubobject<UAnimBuildActionComponent>("ActionComponent");
	PropStatic = CreateDefaultSubobject<UStaticMeshComponent>("PropStatic");
	PropSkeletal = CreateDefaultSubobject<USkeletalMeshComponent>("PropSkeletal");
	for (UPrimitiveComponent* C : {static_cast<UPrimitiveComponent*>(PropStatic), static_cast<UPrimitiveComponent*>(PropSkeletal)})
	{
		C->SetupAttachment(GetMesh());
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetGenerateOverlapEvents(false);
		C->SetVisibility(false);
	}
}

void AAnimBuildCharacter::PostInitializeComponents()
{
	Super::PostInitializeComponents();
	if (ActionComponent && ActionSet)
	{
		ActionComponent->ActionSet = ActionSet;
	}
}

bool AAnimBuildCharacter::TryStartAction(FName Name)
{
	return ActionComponent && ActionComponent->TryStartAction(Name);
}

void AAnimBuildCharacter::ApplyProp()
{
	const FAnimBuildOverlayProp* P = OverlaySets.Num() ? (OverlaySets.IsValidIndex(OverlayIndex) ? &OverlaySets[OverlayIndex].Prop : nullptr)
		: (OverlayProps.IsValidIndex(OverlayIndex) ? &OverlayProps[OverlayIndex] : nullptr);
	const UAnimBuildMotionMatchingAnimInstance* AI = AnimInstance();
	const bool bShown = P && (!AI || AI->OverlayAlpha > 0.5f);
	PropStatic->SetStaticMesh(bShown ? P->StaticMesh.Get() : nullptr);
	PropSkeletal->SetSkeletalMeshAsset(bShown ? P->SkeletalMesh.Get() : nullptr);
	for (USceneComponent* C : {static_cast<USceneComponent*>(PropStatic), static_cast<USceneComponent*>(PropSkeletal)})
	{
		if (bShown)
		{
			C->AttachToComponent(GetMesh(), FAttachmentTransformRules::SnapToTargetNotIncludingScale, P->Socket);
		}
	}
	PropStatic->SetVisibility(bShown && P->StaticMesh);
	PropSkeletal->SetVisibility(bShown && P->SkeletalMesh);
}

UInputAction* AAnimBuildCharacter::GetInputAction(FName Name) const
{
	const TObjectPtr<UInputAction>* A = Actions.Find(Name);
	return A ? A->Get() : nullptr;
}

namespace
{
UEnhancedInputLocalPlayerSubsystem* InputSubsystem(const AController* C)
{
	const APlayerController* PC = Cast<APlayerController>(C);
	return PC ? ULocalPlayer::GetSubsystem<UEnhancedInputLocalPlayerSubsystem>(PC->GetLocalPlayer()) : nullptr;
}
}

TArray<FString> AAnimBuildCharacter::GetMappedKeys(FName Name) const
{
	TArray<FString> Out;
	const UEnhancedInputLocalPlayerSubsystem* Sub = InputSubsystem(GetController());
	const UInputAction* A = GetInputAction(Name);
	if (Sub && A)
	{
		for (const FKey& K : Sub->QueryKeysMappedToAction(A))
		{
			Out.Add(K.ToString());
		}
	}
	return Out;
}

bool AAnimBuildCharacter::InjectInput(FName Name, FVector Value)
{
	UEnhancedInputLocalPlayerSubsystem* Sub = InputSubsystem(GetController());
	const UInputAction* A = GetInputAction(Name);
	if (!Sub || !A)
	{
		return false;
	}
	Sub->InjectInputForAction(A, FInputActionValue(A->ValueType, Value), {}, {});
	return true;
}

bool AAnimBuildCharacter::PressKey(FName KeyName, bool bDown)
{
	APlayerController* PC = Cast<APlayerController>(GetController());
	const FKey Key(KeyName);
	if (!PC || !Key.IsValid())
	{
		return false;
	}
	PC->InputKey(FInputKeyEventArgs(nullptr, FInputDeviceId::CreateFromInternalId(0), Key, bDown ? IE_Pressed : IE_Released, 0));
	return true;
}

bool AAnimBuildCharacter::MouseMoveOn(APlayerController* Player, float DeltaX, float DeltaY, float DeltaTime)
{
	if (!Player)
	{
		return false;
	}
	const FInputDeviceId Device = FInputDeviceId::CreateFromInternalId(0);
	bool bHandled = false;
	if (DeltaX != 0.f)
	{
		bHandled |= Player->InputKey(FInputKeyEventArgs(nullptr, Device, EKeys::MouseX, DeltaX, DeltaTime, 1, 0));
	}
	if (DeltaY != 0.f)
	{
		bHandled |= Player->InputKey(FInputKeyEventArgs(nullptr, Device, EKeys::MouseY, DeltaY, DeltaTime, 1, 0));
	}
	return bHandled;
}

FString AAnimBuildCharacter::MotionMatchingPick(UAnimInstance* AnimInstance, float& Time)
{
	Time = 0.f;
	const IAnimClassInterface* AnimClass = AnimInstance ? IAnimClassInterface::GetFromClass(AnimInstance->GetClass()) : nullptr;
	if (!AnimClass)
	{
		return FString();
	}
	for (const FStructProperty* Property : AnimClass->GetAnimNodeProperties())
	{
		if (Property->Struct->IsChildOf(FAnimNode_MotionMatching::StaticStruct()))
		{
			const FAnimNode_MotionMatching* Node = Property->ContainerPtrToValuePtr<FAnimNode_MotionMatching>(AnimInstance);
			const FPoseSearchBlueprintResult& Picked = Node->GetMotionMatchingState().SearchResult;
			Time = Picked.SelectedTime;
			return Picked.SelectedAnim ? Picked.SelectedAnim->GetName() : FString();
		}
	}
	return FString();
}

namespace AnimBuildWarpAccess
{
	// read-only access to Orientation Warping's private state for DebugWarpNodes (explicit instantiation may name a
	// private member; nothing is written)
	template <typename Tag, typename Tag::Type Member>
	struct TRob
	{
		friend typename Tag::Type Get(Tag) { return Member; }
	};
	struct FAngle { using Type = float FAnimNode_OrientationWarping::*; friend Type Get(FAngle); };
	struct FWeight { using Type = float FAnimNode_OrientationWarping::*; friend Type Get(FWeight); };
	struct FDirection { using Type = FVector FAnimNode_OrientationWarping::*; friend Type Get(FDirection); };
	template struct TRob<FAngle, &FAnimNode_OrientationWarping::ActualOrientationAngleRad>;
	template struct TRob<FWeight, &FAnimNode_OrientationWarping::BlendWeight>;
	template struct TRob<FDirection, &FAnimNode_OrientationWarping::RootMotionDeltaDirection>;
}

FString AAnimBuildCharacter::DebugWarpNodes(UAnimInstance* AnimInstance)
{
	using namespace AnimBuildWarpAccess;
	const IAnimClassInterface* AnimClass = AnimInstance ? IAnimClassInterface::GetFromClass(AnimInstance->GetClass()) : nullptr;
	if (!AnimClass)
	{
		return FString();
	}
	TArray<FString> Out;
	for (const FStructProperty* Property : AnimClass->GetAnimNodeProperties())
	{
		if (Property->Struct->IsChildOf(FAnimNode_OrientationWarping::StaticStruct()))
		{
			const FAnimNode_OrientationWarping* Node = Property->ContainerPtrToValuePtr<FAnimNode_OrientationWarping>(AnimInstance);
			const FVector Dir = Node->*Get(FDirection());
			Out.Add(FString::Printf(TEXT("%s a=%.2f ang=%.1f w=%.2f rm=%.0f"), *Property->GetName(), Node->Alpha,
				FMath::RadiansToDegrees(Node->*Get(FAngle())), Node->*Get(FWeight()), FMath::RadiansToDegrees(FMath::Atan2(Dir.Y, Dir.X))));
		}
	}
	return FString::Join(Out, TEXT("; "));
}

bool AAnimBuildCharacter::PressKeyOn(APlayerController* Player, FName KeyName, bool bDown)
{
	const FKey Key(KeyName);
	if (!Player || !Key.IsValid())
	{
		return false;
	}
	Player->InputKey(FInputKeyEventArgs(nullptr, FInputDeviceId::CreateFromInternalId(0), Key, bDown ? IE_Pressed : IE_Released, 0));
	return true;
}

void AAnimBuildCharacter::UpdateCamera(float DeltaSeconds)
{
	USpringArmComponent* Arm = FindComponentByClass<USpringArmComponent>();
	if (!bDriveCamera || !Arm)
	{
		return;
	}
	const UAnimBuildMotionMatchingAnimInstance* AI = AnimInstance();
	const FAnimBuildCameraRig& Rig = (AI && AI->bAim) ? CameraAim : CameraDefault;
	// crouching drops the capsule centre by the half-height difference in one frame: the pivot takes that step back
	// (below) and eases to the crouched offset
	const ACharacter* Default = GetClass()->GetDefaultObject<ACharacter>();
	const float Drop = bIsCrouched && Default ? Default->GetCapsuleComponent()->GetUnscaledCapsuleHalfHeight() - GetCapsuleComponent()->GetUnscaledCapsuleHalfHeight() : 0.f;
	const FVector Pivot = Rig.PivotOffset + (bIsCrouched ? CameraCrouchOffset : FVector::ZeroVector);
	const float Speed = bCameraApplied ? CameraBlendSpeed : 0.f;  // 0: at once, the first frame
	// the capsule's own drop arrives at once; keep the eased part continuous across it
	FVector Current = Arm->GetRelativeLocation();
	Current.Z += Drop - CameraCapsuleDrop;
	CameraCapsuleDrop = Drop;
	Arm->SetRelativeLocation(FMath::VInterpTo(Current, Pivot, DeltaSeconds, Speed));
	const float SpeedArm = CameraSpeedArmAt > 0.f ? CameraSpeedArm * FMath::Clamp(GetVelocity().Size2D() / CameraSpeedArmAt, 0.f, 1.f) : 0.f;
	Arm->TargetArmLength = FMath::FInterpTo(Arm->TargetArmLength, Rig.ArmLength + SpeedArm, DeltaSeconds, Speed);
	Arm->SocketOffset = FMath::VInterpTo(Arm->SocketOffset, Rig.SocketOffset, DeltaSeconds, Speed);
	if (UCameraComponent* Camera = FindComponentByClass<UCameraComponent>())
	{
		// the camera's field of view is horizontal: a vertical one is that across the viewport's aspect (80 is 112.3
		// at 16:9). The component's own axis-constraint override left the picture unchanged (2026-11-16)
		float Target = Rig.FieldOfView;
		FVector2D View(16.f, 9.f);
		if (const UGameViewportClient* Viewport = GetWorld() ? GetWorld()->GetGameViewport() : nullptr)
		{
			Viewport->GetViewportSize(View);
		}
		if (bCameraVerticalFOV && View.Y > 0.f)
		{
			Target = FMath::RadiansToDegrees(2.f * FMath::Atan(FMath::Tan(FMath::DegreesToRadians(Rig.FieldOfView * 0.5f)) * View.X / View.Y));
		}
		Camera->SetFieldOfView(FMath::FInterpTo(Camera->FieldOfView, FMath::Min(Target, 170.f), DeltaSeconds, Speed));
	}
	bCameraApplied = true;
}

void AAnimBuildCharacter::BuildInput()
{
	if (MappingContext)
	{
		return;
	}
	auto MakeAction = [this](FName Name, EInputActionValueType Type)
	{
		UInputAction* A = NewObject<UInputAction>(this, Name);
		A->ValueType = Type;
		Actions.Add(Name, A);
		return A;
	};
	UInputAction* MoveA = MakeAction("Move", EInputActionValueType::Axis2D);
	UInputAction* LookA = MakeAction("Look", EInputActionValueType::Axis2D);
	MappingContext = NewObject<UInputMappingContext>(this, "IMC_AnimBuild");

	// keys as the UE5 third-person template maps them: W / S on Y (swizzled), A / D on X, negated for S / A
	auto Swizzle = [this]() { return NewObject<UInputModifierSwizzleAxis>(MappingContext); };
	auto Negate = [this](bool bX, bool bY)
	{
		UInputModifierNegate* N = NewObject<UInputModifierNegate>(MappingContext);
		N->bX = bX;
		N->bY = bY;
		N->bZ = false;
		return N;
	};
	MappingContext->MapKey(MoveA, EKeys::W).Modifiers.Add(Swizzle());
	{
		FEnhancedActionKeyMapping& M = MappingContext->MapKey(MoveA, EKeys::S);
		M.Modifiers.Add(Swizzle());
		M.Modifiers.Add(Negate(true, true));
	}
	MappingContext->MapKey(MoveA, EKeys::D);
	MappingContext->MapKey(MoveA, EKeys::A).Modifiers.Add(Negate(true, false));
	MappingContext->MapKey(MoveA, EKeys::Gamepad_Left2D).Modifiers.Add(NewObject<UInputModifierDeadZone>(MappingContext));
	MappingContext->MapKey(LookA, EKeys::Mouse2D).Modifiers.Add(Negate(false, true));
	{
		FEnhancedActionKeyMapping& M = MappingContext->MapKey(LookA, EKeys::Gamepad_Right2D);
		M.Modifiers.Add(NewObject<UInputModifierDeadZone>(MappingContext));
		M.Modifiers.Add(Negate(false, true));
	}
	// the actions' inputs, as their specs map them (the jump among them); without an action set, the built-in jump
	if (ActionSet)
	{
		for (const FAnimBuildActionSpec& Spec : ActionSet->Actions)
		{
			if (Spec.InputAction.IsNone() || Spec.Keys.IsEmpty())
			{
				continue;
			}
			FName CanonicalInput = Spec.InputAction;
			if (CanonicalInput == TEXT("OverlayNext"))
			{
				CanonicalInput = TEXT("NextOverlay");
			}
			else if (CanonicalInput == TEXT("OverlayPrevious"))
			{
				CanonicalInput = TEXT("PrevOverlay");
			}
			UInputAction* A = Actions.Contains(CanonicalInput) ? Actions[CanonicalInput].Get() : MakeAction(CanonicalInput, EInputActionValueType::Boolean);
			Actions.Add(Spec.InputAction, A);
			for (const FKey& K : Spec.Keys)
			{
				MappingContext->MapKey(A, K);
			}
		}
	}
	if (!Actions.Contains("Jump"))
	{
		MappingContext->MapKey(MakeAction("Jump", EInputActionValueType::Boolean), EKeys::SpaceBar);
		MappingContext->MapKey(Actions["Jump"], EKeys::Gamepad_FaceButton_Bottom);
	}
	MappingContext->MapKey(MakeAction("NextOverlay", EInputActionValueType::Boolean), EKeys::E);
	MappingContext->MapKey(Actions["NextOverlay"], EKeys::Gamepad_RightShoulder);
	MappingContext->MapKey(MakeAction("PrevOverlay", EInputActionValueType::Boolean), EKeys::Q);
	MappingContext->MapKey(Actions["PrevOverlay"], EKeys::Gamepad_LeftShoulder);
	MappingContext->MapKey(MakeAction("ToggleOverlay", EInputActionValueType::Boolean), EKeys::F);
	MappingContext->MapKey(MakeAction("ToggleRun", EInputActionValueType::Boolean), EKeys::LeftControl);
	MappingContext->MapKey(MakeAction("ToggleCrouch", EInputActionValueType::Boolean), EKeys::C);
	MappingContext->MapKey(MakeAction("NextStyle", EInputActionValueType::Boolean), EKeys::T);
	// no strafe toggle: GASPALS' character strafes by default and has no turn-to-movement switch (removed 2026-11-19;
	// ToggleStrafe stays callable from code)
	MappingContext->MapKey(Actions["NextStyle"], EKeys::Gamepad_DPad_Up);
	MappingContext->MapKey(Actions["ToggleCrouch"], EKeys::Gamepad_FaceButton_Right);
	MappingContext->MapKey(MakeAction("Sprint", EInputActionValueType::Boolean), EKeys::LeftShift);
	MappingContext->MapKey(Actions["Sprint"], EKeys::Gamepad_LeftThumbstick);
	MappingContext->MapKey(MakeAction("Aim", EInputActionValueType::Boolean), EKeys::RightMouseButton);
	MappingContext->MapKey(Actions["Aim"], EKeys::Gamepad_LeftTrigger);
	MappingContext->MapKey(MakeAction("SelectGASP", EInputActionValueType::Boolean), EKeys::F1);
	MappingContext->MapKey(MakeAction("SelectALS", EInputActionValueType::Boolean), EKeys::F2);
	MappingContext->MapKey(MakeAction("SelectALSGASP", EInputActionValueType::Boolean), EKeys::F3);
	MappingContext->MapKey(MakeAction("TryAttack", EInputActionValueType::Boolean), EKeys::LeftMouseButton);
	MappingContext->MapKey(Actions["TryAttack"], EKeys::R);
}

void AAnimBuildCharacter::PawnClientRestart()
{
	Super::PawnClientRestart();
	BuildInput();
	if (UEnhancedInputLocalPlayerSubsystem* Sub = InputSubsystem(GetController()))
	{
		Sub->AddMappingContext(MappingContext, 0);
	}
}

void AAnimBuildCharacter::SetupPlayerInputComponent(UInputComponent* PlayerInputComponent)
{
	Super::SetupPlayerInputComponent(PlayerInputComponent);
	BuildInput();
	UEnhancedInputComponent* EIC = Cast<UEnhancedInputComponent>(PlayerInputComponent);
	if (!EIC)
	{
		UE_LOG(LogTemp, Error, TEXT("AnimBuildCharacter: the input component is not an EnhancedInputComponent; set it in Project Settings > Input"));
		return;
	}
	EIC->BindAction(Actions["Move"], ETriggerEvent::Triggered, this, &AAnimBuildCharacter::Move);
	EIC->BindAction(Actions["Look"], ETriggerEvent::Triggered, this, &AAnimBuildCharacter::Look);
	if (ActionComponent && ActionSet)
	{
		TSet<FName> Bound;
		for (const FAnimBuildActionSpec& Spec : ActionSet->Actions)
		{
			if (!Spec.InputAction.IsNone() && !Spec.Keys.IsEmpty() && !Bound.Contains(Spec.InputAction) && Actions.Contains(Spec.InputAction))
			{
				Bound.Add(Spec.InputAction);
				EIC->BindAction(Actions[Spec.InputAction], ETriggerEvent::Started, ActionComponent.Get(), &UAnimBuildActionComponent::OnInputStarted);
				EIC->BindAction(Actions[Spec.InputAction], ETriggerEvent::Completed, ActionComponent.Get(), &UAnimBuildActionComponent::OnInputCompleted);
			}
		}
	}
	if (!(ActionComponent && ActionComponent->OwnsInput("Jump")))
	{
		EIC->BindAction(Actions["Jump"], ETriggerEvent::Started, this, &AAnimBuildCharacter::JumpPressed);
		EIC->BindAction(Actions["Jump"], ETriggerEvent::Completed, this, &AAnimBuildCharacter::JumpReleased);
	}
	EIC->BindAction(Actions["NextOverlay"], ETriggerEvent::Started, this, &AAnimBuildCharacter::NextOverlay);
	EIC->BindAction(Actions["PrevOverlay"], ETriggerEvent::Started, this, &AAnimBuildCharacter::PrevOverlay);
	EIC->BindAction(Actions["SelectGASP"], ETriggerEvent::Started, this, &AAnimBuildCharacter::SelectGASP);
	EIC->BindAction(Actions["SelectALS"], ETriggerEvent::Started, this, &AAnimBuildCharacter::SelectALS);
	EIC->BindAction(Actions["SelectALSGASP"], ETriggerEvent::Started, this, &AAnimBuildCharacter::SelectALSGASP);
	EIC->BindAction(Actions["TryAttack"], ETriggerEvent::Started, this, &AAnimBuildCharacter::TryAttackInput);
	EIC->BindAction(Actions["ToggleOverlay"], ETriggerEvent::Started, this, &AAnimBuildCharacter::ToggleOverlay);
	EIC->BindAction(Actions["ToggleRun"], ETriggerEvent::Started, this, &AAnimBuildCharacter::ToggleRun);
	EIC->BindAction(Actions["ToggleCrouch"], ETriggerEvent::Started, this, &AAnimBuildCharacter::ToggleCrouch);
	EIC->BindAction(Actions["NextStyle"], ETriggerEvent::Started, this, &AAnimBuildCharacter::NextStyle);

	EIC->BindAction(Actions["Sprint"], ETriggerEvent::Started, this, &AAnimBuildCharacter::SprintOn);
	EIC->BindAction(Actions["Sprint"], ETriggerEvent::Completed, this, &AAnimBuildCharacter::SprintOff);
	EIC->BindAction(Actions["Aim"], ETriggerEvent::Started, this, &AAnimBuildCharacter::AimOn);
	EIC->BindAction(Actions["Aim"], ETriggerEvent::Completed, this, &AAnimBuildCharacter::AimOff);
}

void AAnimBuildCharacter::BeginPlay()
{
	Super::BeginPlay();
	if (WalkSpeeds.X <= 0.f && GetCharacterMovement())
	{
		WalkSpeeds = FVector(GetCharacterMovement()->MaxWalkSpeed);
	}
	if (UCharacterMovementComponent* Movement = GetCharacterMovement(); Movement && bGaspMovementModel)
	{
		// GASPALS' CharMoveComp overrides: separate braking friction (factor 1), air control 0.25, crouched half
		// height 60 of its 90 (two thirds here, for any capsule), off ledges when crouched. Its rotation: Tick
		// (bGaspRotation)
		Movement->bUseSeparateBrakingFriction = true;
		Movement->BrakingFrictionFactor = 1.f;
		Movement->AirControl = 0.25f;
		Movement->bCanWalkOffLedgesWhenCrouching = true;
		Movement->SetCrouchedHalfHeight(GetCapsuleComponent()->GetUnscaledCapsuleHalfHeight() * 2.f / 3.f);
	}
	if (OverlaySets.IsValidIndex(StartOverlay) || OverlayPoses.IsValidIndex(StartOverlay))
	{
		SetOverlayIndex(StartOverlay);  // the anim instance, the prop and the status line agree from the first frame
	}
	else if (const UAnimBuildMotionMatchingAnimInstance* AI = AnimInstance())
	{
		OverlayIndex = OverlayPoses.IndexOfByKey(AI->OverlayPose);
	}
	if (bShowInputHelp && GEngine && IsPlayerControlled())
	{
		GEngine->AddOnScreenDebugMessage(HelpKey, 1e6f, FColor::White,
			TEXT("WASD move, mouse look, Space jump, Left Ctrl walk / run, Left Shift sprint, C crouch | T style, E / Q next / previous overlay, F overlay on / off, right mouse aim"));
		ShowStatus();
	}
}

UAnimBuildMotionMatchingAnimInstance* AAnimBuildCharacter::AnimInstance() const
{
	return GetMesh() ? Cast<UAnimBuildMotionMatchingAnimInstance>(GetMesh()->GetAnimInstance()) : nullptr;
}

void AAnimBuildCharacter::Move(const FInputActionValue& Value)
{
	const FVector2D V = Value.Get<FVector2D>();
	if (Controller)
	{
		const FRotator Yaw(0.f, Controller->GetControlRotation().Yaw, 0.f);
		AddMovementInput(FRotationMatrix(Yaw).GetUnitAxis(EAxis::X), V.Y);
		AddMovementInput(FRotationMatrix(Yaw).GetUnitAxis(EAxis::Y), V.X);
	}
}

void AAnimBuildCharacter::Look(const FInputActionValue& Value)
{
	const FVector2D V = Value.Get<FVector2D>() * LookScale;
	AddControllerYawInput(V.X);
	AddControllerPitchInput(V.Y);
}

void AAnimBuildCharacter::JumpPressed()
{
	Jump();
}

void AAnimBuildCharacter::JumpReleased()
{
	StopJumping();
}

void AAnimBuildCharacter::SetOverlayIndex(int32 Index)
{
	UAnimBuildMotionMatchingAnimInstance* AI = AnimInstance();
	if (!AI || NumOverlays() == 0)
	{
		return;
	}
	if (OverlaySets.Num())
	{
		OverlayIndex = (Index % OverlaySets.Num() + OverlaySets.Num()) % OverlaySets.Num();
		OverlayMode = 0;
		OverlayModeTime = 0.f;
		AI->OverlayAlpha = 1.f;
		PushOverlaySet(0.25f);
		ApplyProp();
		ShowStatus();
		return;
	}
	OverlayIndex = (Index % OverlayPoses.Num() + OverlayPoses.Num()) % OverlayPoses.Num();
	AI->OverlayPose = OverlayPoses[OverlayIndex];
	AI->OverlayPoseTime = OverlayPoseTimes.IsValidIndex(OverlayIndex) ? OverlayPoseTimes[OverlayIndex] : 0.f;
	AI->OverlayPoseIdle = OverlayIdlePoses.IsValidIndex(OverlayIndex) ? OverlayIdlePoses[OverlayIndex] : nullptr;
	AI->OverlayPoseIdleTime = OverlayIdlePoseTimes.IsValidIndex(OverlayIndex) ? OverlayIdlePoseTimes[OverlayIndex] : 0.f;
	AI->OverlayAlpha = 1.f;
	ApplyProp();
	ShowStatus();
}

void AAnimBuildCharacter::NextOverlay()
{
	SetOverlayIndex(OverlayIndex + 1);
}

void AAnimBuildCharacter::PrevOverlay()
{
	SetOverlayIndex(OverlayIndex == INDEX_NONE ? -1 : OverlayIndex - 1);
}

void AAnimBuildCharacter::TryAttackInput()
{
	if (UAnimBuildCombatComboComponent* Combo = FindComponentByClass<UAnimBuildCombatComboComponent>())
	{
		Combo->TryAttack(TEXT("Light"));
	}
}

void AAnimBuildCharacter::SelectGASP()
{
	SelectArchitecture(TEXT("GASP"));
}

void AAnimBuildCharacter::SelectALS()
{
	SelectArchitecture(TEXT("ALS"));
}

void AAnimBuildCharacter::SelectALSGASP()
{
	SelectArchitecture(TEXT("ALS_GASP"));
}

void AAnimBuildCharacter::SelectArchitecture(FName Architecture)
{
	if (Architecture.IsNone() || !GetWorld())
	{
		return;
	}
	if (AAnimBuildHubGameMode* Hub = GetWorld()->GetAuthGameMode<AAnimBuildHubGameMode>())
	{
		Hub->SwitchArchitecture(Architecture);
		return;
	}

	APlayerController* Player = Cast<APlayerController>(GetController());
	AAnimBuildCharacter* Target = nullptr;
	const FVector HubLocation = GetActorLocation();
	const FRotator HubRotation = GetActorRotation();

	for (TActorIterator<AAnimBuildCharacter> It(GetWorld()); It; ++It)
	{
		AAnimBuildCharacter* Candidate = *It;
		if (!Candidate)
		{
			continue;
		}

		FName CandidateId = Candidate->ArchitectureId;
		if (CandidateId.IsNone())
		{
			const FString ClassName = Candidate->GetClass()->GetName();
			if (ClassName.Contains(TEXT("ALS_GASP")))
			{
				CandidateId = TEXT("ALS_GASP");
			}
			else if (ClassName.Contains(TEXT("ALS")))
			{
				CandidateId = TEXT("ALS");
			}
			else if (ClassName.Contains(TEXT("GASP")))
			{
				CandidateId = TEXT("GASP");
			}
		}

		const bool bSelected = CandidateId == Architecture;
		Candidate->SetActorHiddenInGame(!bSelected);
		Candidate->SetActorEnableCollision(bSelected);
		Candidate->SetActorTickEnabled(bSelected);
		if (bSelected)
		{
			Target = Candidate;
			Candidate->SetActorLocation(HubLocation);
			Candidate->SetActorRotation(HubRotation);
		}
	}

	if (Target && Player && Target != this)
	{
		Player->Possess(Target);
	}
}

void AAnimBuildCharacter::ToggleOverlay()
{
	if (UAnimBuildMotionMatchingAnimInstance* AI = AnimInstance())
	{
		AI->OverlayAlpha = AI->OverlayAlpha > 0.5f ? 0.f : 1.f;
		ApplyProp();
		ShowStatus();
	}
}

void AAnimBuildCharacter::AimOn()
{
	if (UAnimBuildMotionMatchingAnimInstance* AI = AnimInstance())
	{
		AI->bAim = true;
		SetFacesView(FacesView());
		ShowStatus();
	}
}

void AAnimBuildCharacter::AimOff()
{
	if (UAnimBuildMotionMatchingAnimInstance* AI = AnimInstance())
	{
		AI->bAim = false;
		SetFacesView(FacesView());
		ShowStatus();
	}
}

void AAnimBuildCharacter::SetFacesView(bool bFacesView)
{
	// facing the view, RefreshAimingRotation turns the capsule (the movement component does not) and motion matching
	// plays the turn; the spine's aim twist shrinks as the body comes round
	if (UCharacterMovementComponent* Movement = GetCharacterMovement())
	{
		Movement->bOrientRotationToMovement = !bFacesView;
		Movement->bUseControllerDesiredRotation = false;
	}
	SmoothTargetYawAngle = TargetYawAngle = FMath::UnwindDegrees(GetActorRotation().Yaw);
	bRotatingInPlace = false;
}

namespace
{
// UAlsRotation / UAlsMath helpers, same formulas
float RemapAngleForCounterClockwiseRotation(float Angle)
{
	return Angle > 175.f ? Angle - 360.f : Angle;  // a 175..180 turn goes counterclockwise
}

float DamperExactAlpha(float DeltaTime, float HalfLife)
{
	return 1.f - FMath::InvExpApprox(UE_LN2 / (HalfLife + UE_SMALL_NUMBER) * DeltaTime);
}

float DamperExactAngle(float Current, float Target, float DeltaTime, float HalfLife)
{
	const float Delta = FMath::UnwindDegrees(Target - Current);
	if (FMath::IsNearlyZero(Delta, UE_KINDA_SMALL_NUMBER))
	{
		return Target;
	}
	return FMath::UnwindDegrees(Current + RemapAngleForCounterClockwiseRotation(Delta) * DamperExactAlpha(DeltaTime, HalfLife));
}

float InterpolateAngleConstant(float Current, float Target, float DeltaTime, float Speed)
{
	const float Delta = FMath::UnwindDegrees(Target - Current);
	const float MaxDelta = Speed * DeltaTime;
	if (Speed <= 0.f || FMath::Abs(Delta) <= MaxDelta)
	{
		return Target;
	}
	return FMath::UnwindDegrees(Current + FMath::Sign(RemapAngleForCounterClockwiseRotation(Delta)) * MaxDelta);
}
}

void AAnimBuildCharacter::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (UCharacterMovementComponent* Movement = GetCharacterMovement(); Movement && WalkSpeeds.X > 0.f)
	{
		const int32 Gait = GetGait();
		const FVector& Speeds = Gait == 2 ? SprintSpeeds : (Gait == 1 ? RunSpeeds : WalkSpeeds);
		FVector Direction = Movement->GetCurrentAcceleration();
		if (Direction.IsNearlyZero())
		{
			Direction = GetVelocity();
		}
		Movement->MaxWalkSpeed = SpeedForDirection(Speeds, Direction);
		if (bGaspMovementModel)
		{
			// GASPALS' Calculate*: walk / run 800 acceleration and 5 friction; a sprint eases off with speed
			// (acceleration 800 -> 300 over 300-700 cm/s, friction 5 -> 3 over 0-500); braking 500 with input, 2000 without;
			// braking friction 3 only while not accelerating
			const float Speed = GetVelocity().Size2D();
			const bool bSprint = Gait == 2;
			Movement->MaxAcceleration = bSprint ? FMath::GetMappedRangeValueClamped(FVector2f(300.f, 700.f), FVector2f(800.f, 300.f), Speed) : 800.f;
			Movement->GroundFriction = bSprint ? FMath::GetMappedRangeValueClamped(FVector2f(0.f, 500.f), FVector2f(5.f, 3.f), Speed) : 5.f;
			const bool bHasInput = !Movement->GetCurrentAcceleration().IsNearlyZero();
			Movement->BrakingDecelerationWalking = bHasInput ? 500.f : 2000.f;
			Movement->BrakingFriction = bHasInput ? 0.f : 3.f;
		}
		if (CrouchSpeeds.X > 0.f)
		{
			Movement->MaxWalkSpeedCrouched = SpeedForDirection(CrouchSpeeds, Direction);
		}
	}
	if (UCharacterMovementComponent* Rotating = GetCharacterMovement(); Rotating && bGaspRotation)
	{
		if (!bAlsFacing)
		{
			// GASPALS' CBP_SandboxCharacter::UpdateRotation_PreCMC, as it is (read 2026-11-19): strafing or aiming
			// the capsule takes the controller's rotation, else it turns to the movement; at once on the ground
			// (RotationRate yaw -1), 200 deg/s in the air. The mesh is brought round by Offset Root Bone and the
			// per-sample steering. Nothing else turns the capsule.
			const bool bView = bWantsStrafe || (AnimInstance() && AnimInstance()->bAim);
			Rotating->bUseControllerDesiredRotation = bView;
			Rotating->bOrientRotationToMovement = !bView;
			Rotating->RotationRate.Yaw = Rotating->IsFalling() ? AirRotationRateYaw : -1.f;
		}
		else
		{
			// the ALS facing (11-08 .. 11-18): RefreshAimingRotation turns the capsule while facing the view
			Rotating->bOrientRotationToMovement = !FacesView();
			Rotating->bUseControllerDesiredRotation = false;
			if (bInstantTurnToMovement)
			{
				if (BuildRotationRateYaw == TNumericLimits<float>::Lowest())
				{
					BuildRotationRateYaw = Rotating->RotationRate.Yaw;
				}
				Rotating->RotationRate.Yaw = (!FacesView() && !Rotating->IsFalling()) ? -1.f
					: (Rotating->IsFalling() && !FacesView() ? AirRotationRateYaw : BuildRotationRateYaw);
			}
		}
	}
	// the stance follows the request (C toggles it); crouching is offered only with crouched speeds
	// (or an action's movement primitive asks for the crouched capsule: the slide)
	const bool bCrouchWanted = (bWantsCrouch && CrouchSpeeds.X > 0.f) || (ActionComponent && ActionComponent->WantsCrouch());
	if (bCrouchWanted != bIsCrouched && GetCharacterMovement() && !GetCharacterMovement()->IsFalling())
	{
		if (bCrouchWanted)
		{
			Crouch();
		}
		else
		{
			UnCrouch();
		}
	}
	UpdateOverlayMode(DeltaSeconds);
	if (OverlayStyleIndex != AppliedStyleIndex)
	{
		SetOverlayStyle(OverlayStyleIndex);  // a style set from outside (tests, the details panel)
	}
	if (bAlsFacing)
	{
		RefreshAimingRotation(DeltaSeconds);
	}
	UpdateCamera(DeltaSeconds);
}

void AAnimBuildCharacter::SetOverlayStyle(int32 Index)
{
	UAnimBuildMotionMatchingAnimInstance* AI = AnimInstance();
	if (!AI)
	{
		return;
	}
	OverlayStyleIndex = OverlayStyles.IsValidIndex(Index) ? Index : INDEX_NONE;
	AppliedStyleIndex = OverlayStyleIndex;
	AI->OverlayStylePoses = OverlayStyles.IsValidIndex(OverlayStyleIndex) ? OverlayStyles[OverlayStyleIndex].Poses : TArray<TObjectPtr<UAnimSequenceBase>>();
	ShowStatus();
}

void AAnimBuildCharacter::NextStyle()
{
	// none -> 0 -> 1 -> ... -> none
	SetOverlayStyle(OverlayStyleIndex + 1 < OverlayStyles.Num() ? OverlayStyleIndex + 1 : INDEX_NONE);
}

void AAnimBuildCharacter::ToggleCrouch()
{
	bWantsCrouch = !bWantsCrouch;
	ShowStatus();
}

UAnimSequenceBase* AAnimBuildCharacter::OverlaySetPose(int32 Mode, int32 Slot) const
{
	if (!OverlaySets.IsValidIndex(OverlayIndex))
	{
		return nullptr;
	}
	const FAnimBuildOverlaySet& Set = OverlaySets[OverlayIndex];
	// GASPALS' tables: sprint falls back to run, run to walk; one crouched pose for both crouched slots; a mode the
	// overlay does not have (Torch / Binoculars ready, every pose of an overlay that cannot aim) to relaxed
	static const int32 SlotFallback[6][3] = {{0, -1, -1}, {1, -1, -1}, {2, 1, -1}, {3, 2, 1}, {4, 5, -1}, {5, 4, -1}};
	for (const int32 M : {Set.bCanAim ? Mode : 0, 0})
	{
		for (const int32 S : SlotFallback[Slot])
		{
			if (S >= 0 && Set.Poses.IsValidIndex(M * 6 + S) && Set.Poses[M * 6 + S])
			{
				return Set.Poses[M * 6 + S];
			}
		}
	}
	return nullptr;
}

void AAnimBuildCharacter::PushOverlaySet(float BlendTime)
{
	UAnimBuildMotionMatchingAnimInstance* AI = AnimInstance();
	if (!AI || !OverlaySets.IsValidIndex(OverlayIndex))
	{
		return;
	}
	UAnimSequenceBase* Move = OverlaySetPose(OverlayMode, 1 + GetGait());
	UAnimSequenceBase* Idle = OverlaySetPose(OverlayMode, 0);
	UAnimSequenceBase* CrouchMove = OverlaySetPose(OverlayMode, 5);
	UAnimSequenceBase* CrouchIdle = OverlaySetPose(OverlayMode, 4);
	if (Move == AI->OverlayPose && Idle == AI->OverlayPoseIdle && CrouchMove == AI->OverlayPoseCrouch && CrouchIdle == AI->OverlayPoseCrouchIdle)
	{
		return;
	}
	AI->OverlayPose = Move;
	AI->OverlayPoseTime = 0.f;
	AI->OverlayPoseIdle = Idle;
	AI->OverlayPoseIdleTime = 0.f;
	AI->OverlayPoseCrouch = CrouchMove;
	AI->OverlayPoseCrouchIdle = CrouchIdle;
	AI->OverlayBlendTime = BlendTime;
	AI->OverlayAimSweep = OverlaySets[OverlayIndex].AimSweep;
	AI->OverlayAimSweepCrouch = OverlaySets[OverlayIndex].AimSweepCrouch;
}

void AAnimBuildCharacter::UpdateOverlayMode(float DeltaSeconds)
{
	// GASPALS' SM_OverlayPose (ABP_OverlayPose_Base, read with DumpAnimBP): Relaxed -> Ready -> Aiming on the aim input
	// (0.2 s each; taken as one step here), Aiming -> Ready once the aim is released or the sprint starts and 0.75 s
	// were spent aiming (0.5 s), Ready -> Relaxed after 3 s (0.75 s) or at once when sprinting (0.2 s). Its other
	// Ready -> Relaxed rule (2 s and a condition the dump shows only as "Value") is not ported.
	const UAnimBuildMotionMatchingAnimInstance* AI = AnimInstance();
	if (!AI || !OverlaySets.IsValidIndex(OverlayIndex))
	{
		return;
	}
	const bool bAimHeld = AI->bAim;
	const bool bSprinting = GetGait() == 2 && !GetVelocity().IsNearlyZero(10.f);
	OverlayModeTime += DeltaSeconds;
	int32 Next = OverlayMode;
	float Blend = 0.f;
	if (!OverlaySets[OverlayIndex].bCanAim)
	{
		Next = 0;
		Blend = 0.2f;
	}
	else if (OverlayMode != 2 && bAimHeld && !bSprinting)
	{
		Next = 2;
		Blend = 0.2f;
	}
	else if (OverlayMode == 2 && (!bAimHeld || bSprinting) && OverlayModeTime > 0.75f)
	{
		Next = 1;
		Blend = 0.5f;
	}
	else if (OverlayMode == 1 && bSprinting)
	{
		Next = 0;
		Blend = 0.2f;
	}
	else if (OverlayMode == 1 && OverlayModeTime > 3.f)
	{
		Next = 0;
		Blend = 0.75f;
	}
	if (UAnimBuildMotionMatchingAnimInstance* MutableAI = AnimInstance())
	{
		MutableAI->bOverlayAiming = Next == 2;
	}
	if (Next != OverlayMode)
	{
		OverlayMode = Next;
		OverlayModeTime = 0.f;
		PushOverlaySet(Blend);
		ShowStatus();
	}
	else if (GetGait() != PushedGait)
	{
		PushOverlaySet(0.1f);  // GASPALS' Blend Poses (E_Gait): 0.1 s
	}
	PushedGait = GetGait();
}

int32 AAnimBuildCharacter::GetGait() const
{
	// ALS: sprinting is asked for, not toggled, and wins over running; a gait the pack has no speed for is not offered
	if (bWantsSprint && SprintSpeeds.X > 0.f && CanSprint())
	{
		return 2;
	}
	return bWantsRun && RunSpeeds.X > 0.f ? 1 : 0;
}

bool AAnimBuildCharacter::CanSprint() const
{
	// GASPALS' CBP_SandboxCharacter::CanSprint (read 2026-11-19): turning to the movement any direction sprints;
	// facing the view only an input within 50 deg of the facing does. Sideways and backwards stay a run (its Sprint
	// databases hold forward loops only: sprinting sideways crossed the legs, hand test 2026-11-19)
	const UCharacterMovementComponent* Movement = GetCharacterMovement();
	if (!Movement || Movement->bOrientRotationToMovement)
	{
		return true;
	}
	FVector Input = Movement->GetCurrentAcceleration();
	if (Input.IsNearlyZero())
	{
		Input = GetLastMovementInputVector();
	}
	if (Input.IsNearlyZero())
	{
		return true;
	}
	return FMath::Abs(FRotator::NormalizeAxis(Input.Rotation().Yaw - GetActorRotation().Yaw)) < 50.f;
}

float AAnimBuildCharacter::SpeedForDirection(const FVector& Speeds, const FVector& Direction) const
{
	// GASP: StrafeSpeedMap = |angle between the movement and the facing| / 90 (0 forward, 1 sideways, 2 backwards);
	// X..Y below 1, Y..Z above. Facing the movement (orient to movement) is always the forward speed
	const FVector Flat = Direction.GetSafeNormal2D();
	if (Flat.IsNearlyZero())
	{
		return Speeds.X;
	}
	const float CosAngle = FMath::Clamp(FVector::DotProduct(Flat, GetActorForwardVector().GetSafeNormal2D()), -1.f, 1.f);
	const float Map = FMath::RadiansToDegrees(FMath::Acos(CosAngle)) / 90.f;
	return Map < 1.f ? FMath::Lerp(Speeds.X, Speeds.Y, Map) : FMath::Lerp(Speeds.Y, Speeds.Z, Map - 1.f);
}

void AAnimBuildCharacter::ToggleRun()
{
	bWantsRun = !bWantsRun;
	ShowStatus();
}

void AAnimBuildCharacter::ToggleStrafe()
{
	bWantsStrafe = !bWantsStrafe;
	SetFacesView(FacesView());
	ShowStatus();
}

bool AAnimBuildCharacter::FacesView() const
{
	const UAnimBuildMotionMatchingAnimInstance* AI = AnimInstance();
	return (bGaspRotation && bWantsStrafe) || (bAimFacesView && AI && AI->bAim);
}

void AAnimBuildCharacter::SprintOn()
{
	bWantsSprint = true;
}

void AAnimBuildCharacter::SprintOff()
{
	bWantsSprint = false;
}

void AAnimBuildCharacter::RefreshAimingRotation(float DeltaSeconds)
{
	// AAlsCharacter::RefreshGroundedRotation / RefreshGroundedAimingRotation / RefreshInAirAimingRotation for rotation
	// mode Aiming, with UAlsAnimationInstance::RefreshRotateInPlace's turn standing still
	// the controller's view this frame (ALS ViewState); GetBaseAimRotation reads the camera cache, a frame old
	const float ViewYaw = FMath::UnwindDegrees(GetViewRotation().Yaw);
	const float ViewYawSpeed = DeltaSeconds > 0.f ? FMath::Abs(FMath::UnwindDegrees(ViewYaw - PreviousViewYaw)) / DeltaSeconds : 0.f;
	PreviousViewYaw = ViewYaw;
	const bool bLimitWasApplied = bAimingLimitApplied;
	bAimingLimitApplied = false;

	const UAnimBuildMotionMatchingAnimInstance* AI = AnimInstance();
	const UCharacterMovementComponent* Movement = GetCharacterMovement();
	if (!FacesView() || !AI || !Movement || DeltaSeconds <= 0.f || HasAnyRootMotion())
	{
		SmoothTargetYawAngle = TargetYawAngle = FMath::UnwindDegrees(GetActorRotation().Yaw);
		bRotatingInPlace = false;
		RotateInPlacePlayRate = 1.15f;
		return;
	}
	if (!bLimitWasApplied)
	{
		AimingLimit = 180.f;  // ALS bResetAimingLimit
	}

	FRotator Rotation = GetActorRotation();
	const bool bHasInput = Movement->GetCurrentAcceleration().SizeSquared() > UE_KINDA_SMALL_NUMBER;
	const float Speed = GetVelocity().Size2D();
	const bool bMoving = (bHasInput && Speed >= 1.f) || Speed > 50.f;  // ALS MovingSpeedThreshold

	if (Movement->IsFalling())
	{
		bRotatingInPlace = false;
		SmoothTargetYawAngle = TargetYawAngle = ViewYaw;
		Rotation.Yaw = DamperExactAngle(FMath::UnwindDegrees(Rotation.Yaw), SmoothTargetYawAngle, DeltaSeconds, 0.1f);
		ConstrainAimingRotation(Rotation, ViewYaw, DeltaSeconds, false);
	}
	else if (!bHasInput && !bMoving)
	{
		// rotate in place: ALS turns by its rotate animation's RotationYawSpeed curve, faster the faster the view
		// turns (play rate 1.15..3 over a view speed of 180..460 deg/s, damped with a 0.15 s half-life)
		const float ViewYawAngle = FMath::UnwindDegrees(ViewYaw - Rotation.Yaw);
		bRotatingInPlace = FMath::Abs(ViewYawAngle) > RotateInPlaceAngle;
		const float PlayRate = bRotatingInPlace
			? FMath::GetMappedRangeValueClamped(FVector2f(180.f, 460.f), FVector2f(1.15f, 3.f), ViewYawSpeed) : 1.15f;
		RotateInPlacePlayRate = FMath::Lerp(RotateInPlacePlayRate, PlayRate, DamperExactAlpha(DeltaSeconds, 0.15f));
		bool bRotated = false;
		if (bRotatingInPlace)
		{
			// never past the threshold in one frame: a hitch (0.4 s frames in PIE) swung the body 40 deg past it
			const float Step = FMath::Min(RotateInPlaceYawSpeed * RotateInPlacePlayRate * DeltaSeconds,
			                              FMath::Abs(ViewYawAngle) - RotateInPlaceAngle);
			Rotation.Yaw = FMath::UnwindDegrees(Rotation.Yaw + FMath::Sign(ViewYawAngle) * Step);
			bRotated = true;
		}
		SmoothTargetYawAngle = TargetYawAngle = ViewYaw;
		if (!ConstrainAimingRotation(Rotation, ViewYaw, DeltaSeconds, true) && !bRotated)
		{
			return;
		}
	}
	else
	{
		// moving: the target eases toward the view at up to 1000 deg/s and the body follows with a 0.1 s half-life
		bRotatingInPlace = false;
		TargetYawAngle = ViewYaw;
		SmoothTargetYawAngle = InterpolateAngleConstant(SmoothTargetYawAngle, TargetYawAngle, DeltaSeconds, 1000.f);
		Rotation.Yaw = DamperExactAngle(FMath::UnwindDegrees(Rotation.Yaw), SmoothTargetYawAngle, DeltaSeconds, 0.1f);
		if (bGaspRotation && bWantsStrafe && bInstantTurnToMovement)
		{
			// GASPALS strafing on the move: the capsule faces the view at once (RotationRate -1); the anim
			// instance's Offset Root Bone (Interpolate) brings the mesh round over ~0.2 s (hand test 2026-11-18)
			Rotation.Yaw = ViewYaw;
			SmoothTargetYawAngle = TargetYawAngle;
		}
		else if (ConstrainAimingRotation(Rotation, ViewYaw, DeltaSeconds, false))
		{
			SmoothTargetYawAngle = TargetYawAngle;  // cancel the extra smoothing, as ALS does
		}
	}
	SetActorRotation(Rotation);
}

bool AAnimBuildCharacter::ConstrainAimingRotation(FRotator& ActorRotation, float ViewYaw, float DeltaSeconds,
                                                  bool bApplySecondaryConstraint)
{
	// AAlsCharacter::ConstrainAimingRotation: the lower body never trails the view by more than the limit, so a fast
	// camera drags the body along instead of twisting the spine past what it can show
	bAimingLimitApplied = true;
	float ViewSpaceYaw = FMath::UnwindDegrees(ViewYaw - ActorRotation.Yaw);
	if (FMath::Abs(ViewSpaceYaw) <= AimingYawAngleLimit + UE_KINDA_SMALL_NUMBER)
	{
		AimingLimit = AimingYawAngleLimit;
		return false;
	}
	ViewSpaceYaw = RemapAngleForCounterClockwiseRotation(ViewSpaceYaw);

	if (bApplySecondaryConstraint)
	{
		// standing still: ease back to the limit (0.1 s half-life) rather than snap to it
		const float Target = FMath::Clamp(ViewSpaceYaw, -AimingYawAngleLimit, AimingYawAngleLimit);
		const float Delta = FMath::UnwindDegrees(Target - ViewSpaceYaw);
		ViewSpaceYaw = FMath::IsNearlyZero(Delta, UE_KINDA_SMALL_NUMBER)
			? Target : FMath::UnwindDegrees(ViewSpaceYaw + Delta * DamperExactAlpha(DeltaSeconds, 0.1f));
	}

	// the limit starts at the angle aiming began with and closes in to AimingYawAngleLimit as the body comes round
	if (FMath::Abs(ViewSpaceYaw) > AimingLimit + UE_KINDA_SMALL_NUMBER)
	{
		ViewSpaceYaw = FMath::Clamp(ViewSpaceYaw, -AimingLimit, AimingLimit);
	}
	else
	{
		AimingLimit = FMath::Max(FMath::Abs(ViewSpaceYaw), AimingYawAngleLimit);
	}

	const float PreviousYaw = ActorRotation.Yaw;
	ActorRotation.Yaw = FMath::UnwindDegrees(ViewYaw - ViewSpaceYaw);
	return !FMath::IsNearlyZero(FMath::UnwindDegrees(ActorRotation.Yaw - PreviousYaw), UE_KINDA_SMALL_NUMBER);
}

void AAnimBuildCharacter::ShowStatus() const
{
	const UAnimBuildMotionMatchingAnimInstance* AI = AnimInstance();
	if (!bShowInputHelp || !GEngine || !AI || !IsPlayerControlled())
	{
		return;
	}
	// no OverlayPose yet: the layering node shows the overlay the build put on it
	static const TCHAR* Modes[] = {TEXT("relaxed"), TEXT("ready"), TEXT("aiming")};
	const FString Pose = OverlaySets.IsValidIndex(OverlayIndex)
		? FString::Printf(TEXT("%s (%s)"), *OverlaySets[OverlayIndex].Name.ToString(), Modes[FMath::Clamp(OverlayMode, 0, 2)])
		: (AI->OverlayPose ? AI->OverlayPose->GetName() : TEXT("the build's default"));
	const FString StyleName = OverlayStyles.IsValidIndex(OverlayStyleIndex) ? OverlayStyles[OverlayStyleIndex].Name.ToString() : TEXT("none");
	GEngine->AddOnScreenDebugMessage(StatusKey, 1e6f, FColor::Yellow, FString::Printf(TEXT("overlay %d / %d: %s%s%s  |  style %s  |  %s%s%s"),
		OverlayIndex + 1, NumOverlays(), *Pose, AI->OverlayAlpha > 0.5f ? TEXT("") : TEXT("  [off]"), AI->bAim ? TEXT("  [aim]") : TEXT(""), *StyleName,
		bWantsRun && RunSpeeds.X > 0.f ? TEXT("run") : TEXT("walk"), bWantsCrouch ? TEXT(", crouched") : TEXT(""),
		bGaspRotation ? (bWantsStrafe ? TEXT(", strafe") : TEXT(", turns to movement")) : TEXT("")));
}
