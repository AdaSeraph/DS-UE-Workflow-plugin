// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "Character/{{PREFIX}}HeroComponent.h"

#include "AbilitySystem/{{PREFIX}}AbilitySystemComponent.h"
#include "Character/{{PREFIX}}PawnData.h"
#include "Character/{{PREFIX}}PawnExtensionComponent.h"
#include "Components/GameFrameworkComponentManager.h"
#include "EnhancedInputSubsystems.h"
#include "Engine/LocalPlayer.h"
#include "Engine/World.h"
#include "GameFramework/Pawn.h"
#include "Input/{{PREFIX}}InputComponent.h"
#include "InputActionValue.h"
#include "InputMappingContext.h"
#include "Player/{{PREFIX}}PlayerController.h"
#include "Player/{{PREFIX}}PlayerState.h"
#include "{{PREFIX}}GameplayTags.h"
#include "{{PREFIX}}LogChannels.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME({{PREFIX}}HeroComponent)

const FName U{{PREFIX}}HeroComponent::NAME_BindInputsNow("BindInputsNow");
const FName U{{PREFIX}}HeroComponent::NAME_ActorFeatureName("Hero");

U{{PREFIX}}HeroComponent::U{{PREFIX}}HeroComponent(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
}

void U{{PREFIX}}HeroComponent::OnRegister()
{
	Super::OnRegister();

	if (!GetPawn<APawn>())
	{
		UE_LOG(Log{{PREFIX}}, Error, TEXT("{{PREFIX}}HeroComponent on [%s] must be added to a Pawn Blueprint."), *GetNameSafe(GetOwner()));
		return;
	}

	RegisterInitStateFeature();
}

void U{{PREFIX}}HeroComponent::BeginPlay()
{
	Super::BeginPlay();

	// Re-check when the pawn extension changes state.
	BindOnActorInitStateChanged(U{{PREFIX}}PawnExtensionComponent::NAME_ActorFeatureName, FGameplayTag(), false);

	ensure(TryToChangeInitState({{PREFIX}}GameplayTags::InitState_Spawned));
	CheckDefaultInitialization();
}

void U{{PREFIX}}HeroComponent::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	UnregisterInitStateFeature();
	Super::EndPlay(EndPlayReason);
}

bool U{{PREFIX}}HeroComponent::CanChangeInitState(UGameFrameworkComponentManager* Manager, FGameplayTag CurrentState, FGameplayTag DesiredState) const
{
	check(Manager);

	APawn* Pawn = GetPawn<APawn>();
	if (!CurrentState.IsValid() && DesiredState == {{PREFIX}}GameplayTags::InitState_Spawned)
	{
		return Pawn != nullptr;
	}

	if (CurrentState == {{PREFIX}}GameplayTags::InitState_Spawned && DesiredState == {{PREFIX}}GameplayTags::InitState_DataAvailable)
	{
		if (!GetPlayerState<A{{PREFIX}}PlayerState>())
		{
			return false;
		}

		// Everything but simulated proxies needs its controller paired with the player state.
		if (Pawn->GetLocalRole() != ROLE_SimulatedProxy)
		{
			const AController* Controller = GetController<AController>();
			const bool bPaired = Controller && Controller->PlayerState && Controller->PlayerState->GetOwner() == Controller;
			if (!bPaired)
			{
				return false;
			}
		}

		// A local human player also needs its input component and local player.
		if (Pawn->IsLocallyControlled() && !Pawn->IsBotControlled())
		{
			const A{{PREFIX}}PlayerController* PC = GetController<A{{PREFIX}}PlayerController>();
			if (!Pawn->InputComponent || !PC || !PC->GetLocalPlayer())
			{
				return false;
			}
		}
		return true;
	}

	if (CurrentState == {{PREFIX}}GameplayTags::InitState_DataAvailable && DesiredState == {{PREFIX}}GameplayTags::InitState_DataInitialized)
	{
		// The pawn extension (PawnData + every feature's data) must be ready first.
		return GetPlayerState<A{{PREFIX}}PlayerState>() && Manager->HasFeatureReachedInitState(Pawn, U{{PREFIX}}PawnExtensionComponent::NAME_ActorFeatureName, {{PREFIX}}GameplayTags::InitState_DataInitialized);
	}

	if (CurrentState == {{PREFIX}}GameplayTags::InitState_DataInitialized && DesiredState == {{PREFIX}}GameplayTags::InitState_GameplayReady)
	{
		return true;
	}

	return false;
}

void U{{PREFIX}}HeroComponent::HandleChangeInitState(UGameFrameworkComponentManager* Manager, FGameplayTag CurrentState, FGameplayTag DesiredState)
{
	if (CurrentState != {{PREFIX}}GameplayTags::InitState_DataAvailable || DesiredState != {{PREFIX}}GameplayTags::InitState_DataInitialized)
	{
		return;
	}

	APawn* Pawn = GetPawn<APawn>();
	A{{PREFIX}}PlayerState* PlayerState = GetPlayerState<A{{PREFIX}}PlayerState>();
	if (!ensure(Pawn && PlayerState))
	{
		return;
	}

	// The ASC lives on the player state; this pawn becomes its avatar.
	if (U{{PREFIX}}PawnExtensionComponent* PawnExtension = U{{PREFIX}}PawnExtensionComponent::FindPawnExtensionComponent(Pawn))
	{
		PawnExtension->InitializeAbilitySystem(PlayerState->Get{{PREFIX}}AbilitySystemComponent(), PlayerState);
	}

	if (GetController<A{{PREFIX}}PlayerController>() && Pawn->InputComponent != nullptr)
	{
		InitializePlayerInput(Pawn->InputComponent);
	}
}

void U{{PREFIX}}HeroComponent::OnActorInitStateChanged(const FActorInitStateChangedParams& Params)
{
	if (Params.FeatureName == U{{PREFIX}}PawnExtensionComponent::NAME_ActorFeatureName && Params.FeatureState == {{PREFIX}}GameplayTags::InitState_DataInitialized)
	{
		CheckDefaultInitialization();
	}
}

void U{{PREFIX}}HeroComponent::CheckDefaultInitialization()
{
	static const TArray<FGameplayTag> StateChain = {
		{{PREFIX}}GameplayTags::InitState_Spawned,
		{{PREFIX}}GameplayTags::InitState_DataAvailable,
		{{PREFIX}}GameplayTags::InitState_DataInitialized,
		{{PREFIX}}GameplayTags::InitState_GameplayReady
	};
	ContinueInitStateChain(StateChain);
}

void U{{PREFIX}}HeroComponent::InitializePlayerInput(UInputComponent* PlayerInputComponent)
{
	check(PlayerInputComponent);

	APawn* Pawn = GetPawn<APawn>();
	APlayerController* PC = GetController<APlayerController>();
	const ULocalPlayer* LocalPlayer = PC ? PC->GetLocalPlayer() : nullptr;
	UEnhancedInputLocalPlayerSubsystem* Subsystem = LocalPlayer ? LocalPlayer->GetSubsystem<UEnhancedInputLocalPlayerSubsystem>() : nullptr;
	if (Pawn == nullptr || Subsystem == nullptr)
	{
		return;
	}

	Subsystem->ClearAllMappings();

	const U{{PREFIX}}PawnExtensionComponent* PawnExtension = U{{PREFIX}}PawnExtensionComponent::FindPawnExtensionComponent(Pawn);
	const U{{PREFIX}}PawnData* PawnData = PawnExtension ? PawnExtension->GetPawnData<U{{PREFIX}}PawnData>() : nullptr;
	const U{{PREFIX}}InputConfig* InputConfig = PawnData ? PawnData->InputConfig.Get() : nullptr;
	if (InputConfig)
	{
		for (const F{{PREFIX}}InputMappingContextAndPriority& Mapping : DefaultInputMappings)
		{
			if (const UInputMappingContext* IMC = Mapping.InputMapping.LoadSynchronous())
			{
				Subsystem->AddMappingContext(IMC, Mapping.Priority);
			}
		}

		U{{PREFIX}}InputComponent* InputComponent = Cast<U{{PREFIX}}InputComponent>(PlayerInputComponent);
		if (ensureMsgf(InputComponent, TEXT("Unexpected input component class: set DefaultInputComponentClass to {{PREFIX}}InputComponent in DefaultInput.ini.")))
		{
			TArray<uint32> BindHandles;
			InputComponent->BindAbilityActions(InputConfig, this, &ThisClass::Input_AbilityInputTagPressed, &ThisClass::Input_AbilityInputTagReleased, BindHandles);

			InputComponent->BindNativeAction(InputConfig, {{PREFIX}}GameplayTags::InputTag_Move, ETriggerEvent::Triggered, this, &ThisClass::Input_Move, false);
			InputComponent->BindNativeAction(InputConfig, {{PREFIX}}GameplayTags::InputTag_Look_Mouse, ETriggerEvent::Triggered, this, &ThisClass::Input_LookMouse, false);
			InputComponent->BindNativeAction(InputConfig, {{PREFIX}}GameplayTags::InputTag_Look_Stick, ETriggerEvent::Triggered, this, &ThisClass::Input_LookStick, false);
		}
	}

	if (ensure(!bReadyToBindInputs))
	{
		bReadyToBindInputs = true;
	}

	// GameFeature input actions bind now.
	UGameFrameworkComponentManager::SendGameFrameworkComponentExtensionEvent(PC, NAME_BindInputsNow);
	UGameFrameworkComponentManager::SendGameFrameworkComponentExtensionEvent(Pawn, NAME_BindInputsNow);
}

void U{{PREFIX}}HeroComponent::AddAdditionalInputConfig(const U{{PREFIX}}InputConfig* InputConfig)
{
	APawn* Pawn = GetPawn<APawn>();
	U{{PREFIX}}InputComponent* InputComponent = Pawn ? Cast<U{{PREFIX}}InputComponent>(Pawn->InputComponent) : nullptr;
	if (InputConfig == nullptr || InputComponent == nullptr || AdditionalBindHandles.Contains(InputConfig))
	{
		return;
	}

	TArray<uint32>& BindHandles = AdditionalBindHandles.Add(InputConfig);
	InputComponent->BindAbilityActions(InputConfig, this, &ThisClass::Input_AbilityInputTagPressed, &ThisClass::Input_AbilityInputTagReleased, BindHandles);
}

void U{{PREFIX}}HeroComponent::RemoveAdditionalInputConfig(const U{{PREFIX}}InputConfig* InputConfig)
{
	TArray<uint32> BindHandles;
	if (!AdditionalBindHandles.RemoveAndCopyValue(InputConfig, BindHandles))
	{
		return;
	}

	APawn* Pawn = GetPawn<APawn>();
	if (U{{PREFIX}}InputComponent* InputComponent = Pawn ? Cast<U{{PREFIX}}InputComponent>(Pawn->InputComponent) : nullptr)
	{
		InputComponent->RemoveBinds(BindHandles);
	}
}

void U{{PREFIX}}HeroComponent::Input_AbilityInputTagPressed(FGameplayTag InputTag)
{
	if (const U{{PREFIX}}PawnExtensionComponent* PawnExtension = U{{PREFIX}}PawnExtensionComponent::FindPawnExtensionComponent(GetPawn<APawn>()))
	{
		if (U{{PREFIX}}AbilitySystemComponent* ASC = PawnExtension->Get{{PREFIX}}AbilitySystemComponent())
		{
			ASC->AbilityInputTagPressed(InputTag);
		}
	}
}

void U{{PREFIX}}HeroComponent::Input_AbilityInputTagReleased(FGameplayTag InputTag)
{
	if (const U{{PREFIX}}PawnExtensionComponent* PawnExtension = U{{PREFIX}}PawnExtensionComponent::FindPawnExtensionComponent(GetPawn<APawn>()))
	{
		if (U{{PREFIX}}AbilitySystemComponent* ASC = PawnExtension->Get{{PREFIX}}AbilitySystemComponent())
		{
			ASC->AbilityInputTagReleased(InputTag);
		}
	}
}

void U{{PREFIX}}HeroComponent::Input_Move(const FInputActionValue& InputActionValue)
{
	APawn* Pawn = GetPawn<APawn>();
	AController* Controller = Pawn ? Pawn->GetController() : nullptr;
	if (Controller == nullptr)
	{
		return;
	}

	// Move relative to where the controller looks, flattened to the ground plane.
	const FVector2D Value = InputActionValue.Get<FVector2D>();
	const FRotator MovementRotation(0.0f, Controller->GetControlRotation().Yaw, 0.0f);
	if (Value.X != 0.0f)
	{
		Pawn->AddMovementInput(MovementRotation.RotateVector(FVector::RightVector), Value.X);
	}
	if (Value.Y != 0.0f)
	{
		Pawn->AddMovementInput(MovementRotation.RotateVector(FVector::ForwardVector), Value.Y);
	}
}

void U{{PREFIX}}HeroComponent::Input_LookMouse(const FInputActionValue& InputActionValue)
{
	if (APawn* Pawn = GetPawn<APawn>())
	{
		const FVector2D Value = InputActionValue.Get<FVector2D>();
		Pawn->AddControllerYawInput(Value.X);
		Pawn->AddControllerPitchInput(Value.Y);
	}
}

void U{{PREFIX}}HeroComponent::Input_LookStick(const FInputActionValue& InputActionValue)
{
	APawn* Pawn = GetPawn<APawn>();
	const UWorld* World = GetWorld();
	if (Pawn && World)
	{
		const FVector2D Value = InputActionValue.Get<FVector2D>();
		Pawn->AddControllerYawInput(Value.X * LookYawRate * World->GetDeltaSeconds());
		Pawn->AddControllerPitchInput(Value.Y * LookPitchRate * World->GetDeltaSeconds());
	}
}
