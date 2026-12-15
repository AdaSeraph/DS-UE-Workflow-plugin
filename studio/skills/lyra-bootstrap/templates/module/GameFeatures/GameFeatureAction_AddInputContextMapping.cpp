// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "GameFeatures/GameFeatureAction_AddInputContextMapping.h"

#include "Character/{{PREFIX}}HeroComponent.h"
#include "Components/GameFrameworkComponentManager.h"
#include "EnhancedInputSubsystems.h"
#include "Engine/GameInstance.h"
#include "Engine/LocalPlayer.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "InputMappingContext.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(GameFeatureAction_AddInputContextMapping)

void UGameFeatureAction_AddInputContextMapping::OnGameFeatureDeactivating(FGameFeatureDeactivatingContext& Context)
{
	Super::OnGameFeatureDeactivating(Context);

	if (FPerContextData* ActiveData = ContextData.Find(Context))
	{
		Reset(*ActiveData);
	}
	ContextData.Remove(Context);
}

void UGameFeatureAction_AddInputContextMapping::AddToWorld(const FWorldContext& WorldContext, const FGameFeatureStateChangeContext& ChangeContext)
{
	UWorld* World = WorldContext.World();
	UGameInstance* GameInstance = WorldContext.OwningGameInstance;
	if (GameInstance == nullptr || World == nullptr || !World->IsGameWorld())
	{
		return;
	}

	if (UGameFrameworkComponentManager* ComponentManager = UGameInstance::GetSubsystem<UGameFrameworkComponentManager>(GameInstance))
	{
		FPerContextData& ActiveData = ContextData.FindOrAdd(ChangeContext);
		ActiveData.ExtensionRequestHandles.Add(ComponentManager->AddExtensionHandler(APlayerController::StaticClass(),
			UGameFrameworkComponentManager::FExtensionHandlerDelegate::CreateUObject(this, &ThisClass::HandleControllerExtension, ChangeContext)));
	}
}

void UGameFeatureAction_AddInputContextMapping::Reset(FPerContextData& ActiveData)
{
	ActiveData.ExtensionRequestHandles.Empty();

	while (ActiveData.ControllersAddedTo.Num() > 0)
	{
		TWeakObjectPtr<APlayerController> Controller = ActiveData.ControllersAddedTo.Pop();
		if (Controller.IsValid())
		{
			RemoveInputMapping(Controller.Get(), ActiveData);
		}
	}
}

void UGameFeatureAction_AddInputContextMapping::HandleControllerExtension(AActor* Actor, FName EventName, FGameFeatureStateChangeContext ChangeContext)
{
	APlayerController* PC = CastChecked<APlayerController>(Actor);
	FPerContextData& ActiveData = ContextData.FindOrAdd(ChangeContext);

	if (EventName == UGameFrameworkComponentManager::NAME_ExtensionRemoved || EventName == UGameFrameworkComponentManager::NAME_ReceiverRemoved)
	{
		RemoveInputMapping(PC, ActiveData);
	}
	else if (EventName == UGameFrameworkComponentManager::NAME_ExtensionAdded || EventName == U{{PREFIX}}HeroComponent::NAME_BindInputsNow)
	{
		AddInputMappingForPlayer(PC, ActiveData);
	}
}

void UGameFeatureAction_AddInputContextMapping::AddInputMappingForPlayer(APlayerController* PlayerController, FPerContextData& ActiveData)
{
	const ULocalPlayer* LocalPlayer = PlayerController->GetLocalPlayer();
	UEnhancedInputLocalPlayerSubsystem* Subsystem = LocalPlayer ? LocalPlayer->GetSubsystem<UEnhancedInputLocalPlayerSubsystem>() : nullptr;
	if (Subsystem == nullptr)
	{
		return;
	}

	for (const F{{PREFIX}}InputMappingContextAndPriority& Entry : InputMappings)
	{
		if (const UInputMappingContext* IMC = Entry.InputMapping.LoadSynchronous())
		{
			Subsystem->AddMappingContext(IMC, Entry.Priority);
		}
	}
	ActiveData.ControllersAddedTo.AddUnique(PlayerController);
}

void UGameFeatureAction_AddInputContextMapping::RemoveInputMapping(APlayerController* PlayerController, FPerContextData& ActiveData)
{
	if (const ULocalPlayer* LocalPlayer = PlayerController->GetLocalPlayer())
	{
		if (UEnhancedInputLocalPlayerSubsystem* Subsystem = LocalPlayer->GetSubsystem<UEnhancedInputLocalPlayerSubsystem>())
		{
			for (const F{{PREFIX}}InputMappingContextAndPriority& Entry : InputMappings)
			{
				if (const UInputMappingContext* IMC = Entry.InputMapping.Get())
				{
					Subsystem->RemoveMappingContext(IMC);
				}
			}
		}
	}
	ActiveData.ControllersAddedTo.Remove(PlayerController);
}
