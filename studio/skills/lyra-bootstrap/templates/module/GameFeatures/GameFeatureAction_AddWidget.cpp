// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "GameFeatures/GameFeatureAction_AddWidget.h"

#include "CommonActivatableWidget.h"
#include "CommonLocalPlayer.h"
#include "CommonUIExtensions.h"
#include "Components/GameFrameworkComponentManager.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "GameFeaturesSubsystemSettings.h"
#include "GameFramework/HUD.h"
#include "GameFramework/PlayerController.h"
#include "UI/{{PREFIX}}HUD.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(GameFeatureAction_AddWidget)

void UGameFeatureAction_AddWidgets::OnGameFeatureDeactivating(FGameFeatureDeactivatingContext& Context)
{
	Super::OnGameFeatureDeactivating(Context);

	if (FPerContextData* ActiveData = ContextData.Find(Context))
	{
		Reset(*ActiveData);
	}
	ContextData.Remove(Context);
}

#if WITH_EDITORONLY_DATA
void UGameFeatureAction_AddWidgets::AddAdditionalAssetBundleData(FAssetBundleData& AssetBundleData)
{
	for (const F{{PREFIX}}HUDLayoutRequest& Entry : Layout)
	{
		AssetBundleData.AddBundleAsset(UGameFeaturesSubsystemSettings::LoadStateClient, Entry.LayoutClass.ToSoftObjectPath().GetAssetPath());
	}
	for (const F{{PREFIX}}HUDElementEntry& Entry : Widgets)
	{
		AssetBundleData.AddBundleAsset(UGameFeaturesSubsystemSettings::LoadStateClient, Entry.WidgetClass.ToSoftObjectPath().GetAssetPath());
	}
}
#endif

void UGameFeatureAction_AddWidgets::AddToWorld(const FWorldContext& WorldContext, const FGameFeatureStateChangeContext& ChangeContext)
{
	UWorld* World = WorldContext.World();
	UGameInstance* GameInstance = WorldContext.OwningGameInstance;
	if (GameInstance == nullptr || World == nullptr || !World->IsGameWorld())
	{
		return;
	}

	FPerContextData& ActiveData = ContextData.FindOrAdd(ChangeContext);
	if (UGameFrameworkComponentManager* ComponentManager = UGameInstance::GetSubsystem<UGameFrameworkComponentManager>(GameInstance))
	{
		const TSoftClassPtr<AActor> HUDActorClass = A{{PREFIX}}HUD::StaticClass();
		ActiveData.ComponentRequests.Add(ComponentManager->AddExtensionHandler(HUDActorClass,
			UGameFrameworkComponentManager::FExtensionHandlerDelegate::CreateUObject(this, &ThisClass::HandleActorExtension, ChangeContext)));
	}
}

void UGameFeatureAction_AddWidgets::Reset(FPerContextData& ActiveData)
{
	ActiveData.ComponentRequests.Empty();

	for (TPair<FObjectKey, FPerActorData>& Pair : ActiveData.ActorData)
	{
		for (TWeakObjectPtr<UCommonActivatableWidget>& Widget : Pair.Value.LayoutsAdded)
		{
			if (Widget.IsValid())
			{
				Widget->DeactivateWidget();
			}
		}
		for (FUIExtensionHandle& Handle : Pair.Value.ExtensionHandles)
		{
			Handle.Unregister();
		}
	}
	ActiveData.ActorData.Empty();
}

void UGameFeatureAction_AddWidgets::HandleActorExtension(AActor* Actor, FName EventName, FGameFeatureStateChangeContext ChangeContext)
{
	FPerContextData& ActiveData = ContextData.FindOrAdd(ChangeContext);
	if (EventName == UGameFrameworkComponentManager::NAME_ExtensionRemoved || EventName == UGameFrameworkComponentManager::NAME_ReceiverRemoved)
	{
		RemoveWidgets(Actor, ActiveData);
	}
	else if (EventName == UGameFrameworkComponentManager::NAME_ExtensionAdded || EventName == UGameFrameworkComponentManager::NAME_GameActorReady)
	{
		AddWidgets(Actor, ActiveData);
	}
}

void UGameFeatureAction_AddWidgets::AddWidgets(AActor* Actor, FPerContextData& ActiveData)
{
	const AHUD* HUD = CastChecked<AHUD>(Actor);
	APlayerController* PC = HUD->GetOwningPlayerController();
	UCommonLocalPlayer* LocalPlayer = PC ? Cast<UCommonLocalPlayer>(PC->Player) : nullptr;
	if (LocalPlayer == nullptr || ActiveData.ActorData.Contains(Actor))
	{
		return;
	}

	FPerActorData& ActorData = ActiveData.ActorData.Add(Actor);

	for (const F{{PREFIX}}HUDLayoutRequest& Entry : Layout)
	{
		// Bundles normally preload the class; load it here if they did not.
		if (TSubclassOf<UCommonActivatableWidget> LayoutClass = Entry.LayoutClass.LoadSynchronous())
		{
			ActorData.LayoutsAdded.Add(UCommonUIExtensions::PushContentToLayer_ForPlayer(LocalPlayer, Entry.LayerID, LayoutClass));
		}
	}

	if (UUIExtensionSubsystem* ExtensionSubsystem = HUD->GetWorld()->GetSubsystem<UUIExtensionSubsystem>())
	{
		for (const F{{PREFIX}}HUDElementEntry& Entry : Widgets)
		{
			if (TSubclassOf<UUserWidget> WidgetClass = Entry.WidgetClass.LoadSynchronous())
			{
				ActorData.ExtensionHandles.Add(ExtensionSubsystem->RegisterExtensionAsWidgetForContext(Entry.SlotID, LocalPlayer, WidgetClass, -1));
			}
		}
	}
}

void UGameFeatureAction_AddWidgets::RemoveWidgets(AActor* Actor, FPerContextData& ActiveData)
{
	FPerActorData* ActorData = ActiveData.ActorData.Find(Actor);
	if (ActorData == nullptr)
	{
		return;
	}

	for (TWeakObjectPtr<UCommonActivatableWidget>& Widget : ActorData->LayoutsAdded)
	{
		if (Widget.IsValid())
		{
			Widget->DeactivateWidget();
		}
	}
	for (FUIExtensionHandle& Handle : ActorData->ExtensionHandles)
	{
		Handle.Unregister();
	}
	ActiveData.ActorData.Remove(Actor);
}
