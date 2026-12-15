// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "GameModes/{{PREFIX}}ExperienceManagerComponent.h"

#include "Engine/AssetManager.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "GameFeatureAction.h"
#include "GameFeaturesSubsystem.h"
#include "GameFeaturesSubsystemSettings.h"
#include "GameModes/{{PREFIX}}ExperienceActionSet.h"
#include "GameModes/{{PREFIX}}ExperienceDefinition.h"
#include "GameModes/{{PREFIX}}ExperienceManager.h"
#include "Net/UnrealNetwork.h"
#include "{{PREFIX}}LogChannels.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME({{PREFIX}}ExperienceManagerComponent)

U{{PREFIX}}ExperienceManagerComponent::U{{PREFIX}}ExperienceManagerComponent(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
	SetIsReplicatedByDefault(true);
}

void U{{PREFIX}}ExperienceManagerComponent::SetCurrentExperience(FPrimaryAssetId ExperienceId)
{
	UAssetManager& AssetManager = UAssetManager::Get();
	const FSoftObjectPath AssetPath = AssetManager.GetPrimaryAssetPath(ExperienceId);
	UObject* Loaded = AssetPath.TryLoad();

	// Experiences may be Blueprint subclasses (use the CDO) or data asset instances.
	const U{{PREFIX}}ExperienceDefinition* Experience = nullptr;
	if (UClass* AssetClass = Cast<UClass>(Loaded))
	{
		if (AssetClass->IsChildOf(U{{PREFIX}}ExperienceDefinition::StaticClass()))
		{
			Experience = GetDefault<U{{PREFIX}}ExperienceDefinition>(AssetClass);
		}
	}
	else
	{
		Experience = Cast<U{{PREFIX}}ExperienceDefinition>(Loaded);
	}

	if (Experience == nullptr)
	{
		UE_LOG(Log{{PREFIX}}Experience, Error, TEXT("EXPERIENCE: %s did not load as a {{PREFIX}}ExperienceDefinition (path %s)."), *ExperienceId.ToString(), *AssetPath.ToString());
		return;
	}

	check(CurrentExperience == nullptr);
	CurrentExperience = Experience;
	StartExperienceLoad();
}

void U{{PREFIX}}ExperienceManagerComponent::OnRep_CurrentExperience()
{
	StartExperienceLoad();
}

void U{{PREFIX}}ExperienceManagerComponent::StartExperienceLoad()
{
	check(CurrentExperience != nullptr);
	check(LoadState == E{{PREFIX}}ExperienceLoadState::Unloaded);

	UE_LOG(Log{{PREFIX}}Experience, Log, TEXT("EXPERIENCE: StartExperienceLoad(%s, %s)"), *CurrentExperience->GetPrimaryAssetId().ToString(), *GetClientServerContextString(this));

	LoadState = E{{PREFIX}}ExperienceLoadState::Loading;

	TArray<FPrimaryAssetId> AssetsToLoad;
	AssetsToLoad.Add(CurrentExperience->GetPrimaryAssetId());
	for (const TObjectPtr<U{{PREFIX}}ExperienceActionSet>& ActionSet : CurrentExperience->ActionSets)
	{
		if (ActionSet)
		{
			AssetsToLoad.Add(ActionSet->GetPrimaryAssetId());
		}
	}

	// Client bundles hold UI and cosmetics, server bundles gameplay-only data; the editor loads both.
	TArray<FName> BundlesToLoad;
	const ENetMode NetMode = GetOwner()->GetNetMode();
	if (GIsEditor || NetMode != NM_DedicatedServer)
	{
		BundlesToLoad.Add(UGameFeaturesSubsystemSettings::LoadStateClient);
	}
	if (GIsEditor || NetMode != NM_Client)
	{
		BundlesToLoad.Add(UGameFeaturesSubsystemSettings::LoadStateServer);
	}

	const TSharedPtr<FStreamableHandle> Handle = UAssetManager::Get().LoadPrimaryAssets(AssetsToLoad, BundlesToLoad);
	if (!Handle.IsValid() || Handle->HasLoadCompleted())
	{
		OnExperienceLoadComplete();
		return;
	}

	TWeakObjectPtr<ThisClass> WeakThis(this);
	auto Continue = [WeakThis]()
	{
		if (ThisClass* StrongThis = WeakThis.Get())
		{
			StrongThis->OnExperienceLoadComplete();
		}
	};
	Handle->BindCompleteDelegate(FStreamableDelegate::CreateLambda(Continue));
	Handle->BindCancelDelegate(FStreamableDelegate::CreateLambda(Continue));
}

void U{{PREFIX}}ExperienceManagerComponent::OnExperienceLoadComplete()
{
	if (LoadState != E{{PREFIX}}ExperienceLoadState::Loading)
	{
		return;
	}

	GameFeaturePluginURLs.Reset();
	auto CollectPluginURLs = [this](const UObject* Context, const TArray<FString>& PluginNames)
	{
		for (const FString& PluginName : PluginNames)
		{
			FString PluginURL;
			if (UGameFeaturesSubsystem::Get().GetPluginURLByName(FStringView(PluginName), PluginURL))
			{
				GameFeaturePluginURLs.AddUnique(PluginURL);
			}
			else
			{
				ensureMsgf(false, TEXT("%s names GameFeature plugin '%s', which was not found."), *GetPathNameSafe(Context), *PluginName);
			}
		}
	};

	CollectPluginURLs(CurrentExperience, CurrentExperience->GameFeaturesToEnable);
	for (const TObjectPtr<U{{PREFIX}}ExperienceActionSet>& ActionSet : CurrentExperience->ActionSets)
	{
		if (ActionSet)
		{
			CollectPluginURLs(ActionSet, ActionSet->GameFeaturesToEnable);
		}
	}

	NumGameFeaturePluginsLoading = GameFeaturePluginURLs.Num();
	if (NumGameFeaturePluginsLoading == 0)
	{
		OnExperienceFullLoadCompleted();
		return;
	}

	LoadState = E{{PREFIX}}ExperienceLoadState::LoadingGameFeatures;
	for (const FString& PluginURL : GameFeaturePluginURLs)
	{
		U{{PREFIX}}ExperienceManager::NotifyOfPluginActivation(PluginURL);
		UGameFeaturesSubsystem::Get().LoadAndActivateGameFeaturePlugin(PluginURL, FGameFeaturePluginLoadComplete::CreateUObject(this, &ThisClass::OnGameFeaturePluginLoadComplete));
	}
}

void U{{PREFIX}}ExperienceManagerComponent::OnGameFeaturePluginLoadComplete(const UE::GameFeatures::FResult& Result)
{
	NumGameFeaturePluginsLoading--;
	if (NumGameFeaturePluginsLoading == 0)
	{
		OnExperienceFullLoadCompleted();
	}
}

void U{{PREFIX}}ExperienceManagerComponent::OnExperienceFullLoadCompleted()
{
	check(LoadState != E{{PREFIX}}ExperienceLoadState::Loaded);
	LoadState = E{{PREFIX}}ExperienceLoadState::ExecutingActions;

	// Actions apply to this world only.
	FGameFeatureActivatingContext Context;
	if (const FWorldContext* WorldContext = GEngine->GetWorldContextFromWorld(GetWorld()))
	{
		Context.SetRequiredWorldContextHandle(WorldContext->ContextHandle);
	}

	auto ActivateActions = [&Context](const TArray<TObjectPtr<UGameFeatureAction>>& ActionList)
	{
		for (UGameFeatureAction* Action : ActionList)
		{
			if (Action)
			{
				// Experience-owned actions skip the plugin lifecycle, so walk it here.
				Action->OnGameFeatureRegistering();
				Action->OnGameFeatureLoading();
				Action->OnGameFeatureActivating(Context);
			}
		}
	};

	ActivateActions(CurrentExperience->Actions);
	for (const TObjectPtr<U{{PREFIX}}ExperienceActionSet>& ActionSet : CurrentExperience->ActionSets)
	{
		if (ActionSet)
		{
			ActivateActions(ActionSet->Actions);
		}
	}

	LoadState = E{{PREFIX}}ExperienceLoadState::Loaded;
	UE_LOG(Log{{PREFIX}}Experience, Log, TEXT("EXPERIENCE: Loaded %s (%s)"), *CurrentExperience->GetPrimaryAssetId().ToString(), *GetClientServerContextString(this));

	OnExperienceLoaded_HighPriority.Broadcast(CurrentExperience);
	OnExperienceLoaded_HighPriority.Clear();

	OnExperienceLoaded.Broadcast(CurrentExperience);
	OnExperienceLoaded.Clear();

	OnExperienceLoaded_LowPriority.Broadcast(CurrentExperience);
	OnExperienceLoaded_LowPriority.Clear();
}

void U{{PREFIX}}ExperienceManagerComponent::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	Super::EndPlay(EndPlayReason);
	DeactivateExperience();
}

void U{{PREFIX}}ExperienceManagerComponent::DeactivateExperience()
{
	for (const FString& PluginURL : GameFeaturePluginURLs)
	{
		if (U{{PREFIX}}ExperienceManager::RequestToDeactivatePlugin(PluginURL))
		{
			UGameFeaturesSubsystem::Get().DeactivateGameFeaturePlugin(PluginURL);
		}
	}
	GameFeaturePluginURLs.Reset();

	if (LoadState == E{{PREFIX}}ExperienceLoadState::Loaded && CurrentExperience)
	{
		LoadState = E{{PREFIX}}ExperienceLoadState::Deactivating;

		// Minimal template: actions deactivate synchronously; asynchronous pausers are not awaited.
		FGameFeatureDeactivatingContext Context(TEXT(""), [](FStringView) {});
		if (const FWorldContext* WorldContext = GEngine->GetWorldContextFromWorld(GetWorld()))
		{
			Context.SetRequiredWorldContextHandle(WorldContext->ContextHandle);
		}

		auto DeactivateActions = [&Context](const TArray<TObjectPtr<UGameFeatureAction>>& ActionList)
		{
			for (UGameFeatureAction* Action : ActionList)
			{
				if (Action)
				{
					Action->OnGameFeatureDeactivating(Context);
					Action->OnGameFeatureUnregistering();
				}
			}
		};

		DeactivateActions(CurrentExperience->Actions);
		for (const TObjectPtr<U{{PREFIX}}ExperienceActionSet>& ActionSet : CurrentExperience->ActionSets)
		{
			if (ActionSet)
			{
				DeactivateActions(ActionSet->Actions);
			}
		}
	}

	LoadState = E{{PREFIX}}ExperienceLoadState::Unloaded;
	CurrentExperience = nullptr;
}

bool U{{PREFIX}}ExperienceManagerComponent::ShouldShowLoadingScreen(FString& OutReason) const
{
	if (LoadState != E{{PREFIX}}ExperienceLoadState::Loaded)
	{
		OutReason = TEXT("Experience still loading");
		return true;
	}
	return false;
}

void U{{PREFIX}}ExperienceManagerComponent::CallOrRegister_OnExperienceLoaded_HighPriority(FOn{{PREFIX}}ExperienceLoaded::FDelegate&& Delegate)
{
	if (IsExperienceLoaded())
	{
		Delegate.Execute(CurrentExperience);
	}
	else
	{
		OnExperienceLoaded_HighPriority.Add(MoveTemp(Delegate));
	}
}

void U{{PREFIX}}ExperienceManagerComponent::CallOrRegister_OnExperienceLoaded(FOn{{PREFIX}}ExperienceLoaded::FDelegate&& Delegate)
{
	if (IsExperienceLoaded())
	{
		Delegate.Execute(CurrentExperience);
	}
	else
	{
		OnExperienceLoaded.Add(MoveTemp(Delegate));
	}
}

void U{{PREFIX}}ExperienceManagerComponent::CallOrRegister_OnExperienceLoaded_LowPriority(FOn{{PREFIX}}ExperienceLoaded::FDelegate&& Delegate)
{
	if (IsExperienceLoaded())
	{
		Delegate.Execute(CurrentExperience);
	}
	else
	{
		OnExperienceLoaded_LowPriority.Add(MoveTemp(Delegate));
	}
}

const U{{PREFIX}}ExperienceDefinition* U{{PREFIX}}ExperienceManagerComponent::GetCurrentExperienceChecked() const
{
	check(LoadState == E{{PREFIX}}ExperienceLoadState::Loaded);
	check(CurrentExperience != nullptr);
	return CurrentExperience;
}

bool U{{PREFIX}}ExperienceManagerComponent::IsExperienceLoaded() const
{
	return LoadState == E{{PREFIX}}ExperienceLoadState::Loaded && CurrentExperience != nullptr;
}

void U{{PREFIX}}ExperienceManagerComponent::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(ThisClass, CurrentExperience);
}
