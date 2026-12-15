// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "GameFeatures/GameFeatureAction_AddInputBinding.h"

#include "Character/{{PREFIX}}HeroComponent.h"
#include "Components/GameFrameworkComponentManager.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "GameFramework/Pawn.h"
#include "Input/{{PREFIX}}InputConfig.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(GameFeatureAction_AddInputBinding)

void UGameFeatureAction_AddInputBinding::OnGameFeatureDeactivating(FGameFeatureDeactivatingContext& Context)
{
	Super::OnGameFeatureDeactivating(Context);

	if (FPerContextData* ActiveData = ContextData.Find(Context))
	{
		Reset(*ActiveData);
	}
	ContextData.Remove(Context);
}

void UGameFeatureAction_AddInputBinding::AddToWorld(const FWorldContext& WorldContext, const FGameFeatureStateChangeContext& ChangeContext)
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
		ActiveData.ExtensionRequestHandles.Add(ComponentManager->AddExtensionHandler(APawn::StaticClass(),
			UGameFrameworkComponentManager::FExtensionHandlerDelegate::CreateUObject(this, &ThisClass::HandlePawnExtension, ChangeContext)));
	}
}

void UGameFeatureAction_AddInputBinding::Reset(FPerContextData& ActiveData)
{
	ActiveData.ExtensionRequestHandles.Empty();

	while (ActiveData.PawnsAddedTo.Num() > 0)
	{
		TWeakObjectPtr<APawn> Pawn = ActiveData.PawnsAddedTo.Pop();
		if (Pawn.IsValid())
		{
			RemoveInputMapping(Pawn.Get(), ActiveData);
		}
	}
}

void UGameFeatureAction_AddInputBinding::HandlePawnExtension(AActor* Actor, FName EventName, FGameFeatureStateChangeContext ChangeContext)
{
	APawn* Pawn = CastChecked<APawn>(Actor);
	FPerContextData& ActiveData = ContextData.FindOrAdd(ChangeContext);

	if (EventName == UGameFrameworkComponentManager::NAME_ExtensionRemoved || EventName == UGameFrameworkComponentManager::NAME_ReceiverRemoved)
	{
		RemoveInputMapping(Pawn, ActiveData);
	}
	else if (EventName == UGameFrameworkComponentManager::NAME_ExtensionAdded || EventName == U{{PREFIX}}HeroComponent::NAME_BindInputsNow)
	{
		AddInputMappingForPlayer(Pawn, ActiveData);
	}
}

void UGameFeatureAction_AddInputBinding::AddInputMappingForPlayer(APawn* Pawn, FPerContextData& ActiveData)
{
	U{{PREFIX}}HeroComponent* HeroComponent = U{{PREFIX}}HeroComponent::FindHeroComponent(Pawn);
	if (HeroComponent == nullptr || !HeroComponent->IsReadyToBindInputs())
	{
		// Not ready yet: NAME_BindInputsNow arrives once the hero component has bound its own input.
		return;
	}

	for (const TSoftObjectPtr<const U{{PREFIX}}InputConfig>& Entry : InputConfigs)
	{
		if (const U{{PREFIX}}InputConfig* InputConfig = Entry.LoadSynchronous())
		{
			HeroComponent->AddAdditionalInputConfig(InputConfig);
		}
	}
	ActiveData.PawnsAddedTo.AddUnique(Pawn);
}

void UGameFeatureAction_AddInputBinding::RemoveInputMapping(APawn* Pawn, FPerContextData& ActiveData)
{
	if (U{{PREFIX}}HeroComponent* HeroComponent = U{{PREFIX}}HeroComponent::FindHeroComponent(Pawn))
	{
		for (const TSoftObjectPtr<const U{{PREFIX}}InputConfig>& Entry : InputConfigs)
		{
			if (const U{{PREFIX}}InputConfig* InputConfig = Entry.Get())
			{
				HeroComponent->RemoveAdditionalInputConfig(InputConfig);
			}
		}
	}
	ActiveData.PawnsAddedTo.Remove(Pawn);
}
