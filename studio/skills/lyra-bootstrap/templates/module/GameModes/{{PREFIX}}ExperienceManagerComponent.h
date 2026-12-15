// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "Components/GameStateComponent.h"
#include "LoadingProcessInterface.h"
#include "UObject/PrimaryAssetId.h"

#include "{{PREFIX}}ExperienceManagerComponent.generated.h"

namespace UE::GameFeatures { struct FResult; }

class U{{PREFIX}}ExperienceDefinition;

DECLARE_MULTICAST_DELEGATE_OneParam(FOn{{PREFIX}}ExperienceLoaded, const U{{PREFIX}}ExperienceDefinition* /*Experience*/);

enum class E{{PREFIX}}ExperienceLoadState
{
	Unloaded,
	Loading,
	LoadingGameFeatures,
	ExecutingActions,
	Loaded,
	Deactivating
};

/**
 * Lives on the game state. The server picks the experience (SetCurrentExperience); it replicates,
 * and server and clients then run the same load: asset bundles → GameFeature plugins → actions →
 * the three "loaded" broadcasts. Holds the loading screen up until it is done.
 */
UCLASS()
class {{MODULE_API}} U{{PREFIX}}ExperienceManagerComponent final : public UGameStateComponent, public ILoadingProcessInterface
{
	GENERATED_BODY()

public:
	U{{PREFIX}}ExperienceManagerComponent(const FObjectInitializer& ObjectInitializer = FObjectInitializer::Get());

	//~ Begin UActorComponent interface
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;
	//~ End UActorComponent interface

	//~ Begin ILoadingProcessInterface
	virtual bool ShouldShowLoadingScreen(FString& OutReason) const override;
	//~ End ILoadingProcessInterface

	/** Server: chooses the experience and starts loading it. */
	void SetCurrentExperience(FPrimaryAssetId ExperienceId);

	/** Before players spawn (e.g. team creation). Fires now if already loaded. */
	void CallOrRegister_OnExperienceLoaded_HighPriority(FOn{{PREFIX}}ExperienceLoaded::FDelegate&& Delegate);

	/** The normal tier (game mode, player state). Fires now if already loaded. */
	void CallOrRegister_OnExperienceLoaded(FOn{{PREFIX}}ExperienceLoaded::FDelegate&& Delegate);

	/** After everything else. Fires now if already loaded. */
	void CallOrRegister_OnExperienceLoaded_LowPriority(FOn{{PREFIX}}ExperienceLoaded::FDelegate&& Delegate);

	/** The loaded experience; asserts if it is not loaded yet. */
	const U{{PREFIX}}ExperienceDefinition* GetCurrentExperienceChecked() const;

	bool IsExperienceLoaded() const;

	//~ Begin UObject interface
	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;
	//~ End UObject interface

private:
	UFUNCTION()
	void OnRep_CurrentExperience();

	void StartExperienceLoad();
	void OnExperienceLoadComplete();
	void OnGameFeaturePluginLoadComplete(const UE::GameFeatures::FResult& Result);
	void OnExperienceFullLoadCompleted();
	void DeactivateExperience();

	UPROPERTY(ReplicatedUsing = OnRep_CurrentExperience)
	TObjectPtr<const U{{PREFIX}}ExperienceDefinition> CurrentExperience;

	E{{PREFIX}}ExperienceLoadState LoadState = E{{PREFIX}}ExperienceLoadState::Unloaded;

	int32 NumGameFeaturePluginsLoading = 0;
	TArray<FString> GameFeaturePluginURLs;

	FOn{{PREFIX}}ExperienceLoaded OnExperienceLoaded_HighPriority;
	FOn{{PREFIX}}ExperienceLoaded OnExperienceLoaded;
	FOn{{PREFIX}}ExperienceLoaded OnExperienceLoaded_LowPriority;
};
