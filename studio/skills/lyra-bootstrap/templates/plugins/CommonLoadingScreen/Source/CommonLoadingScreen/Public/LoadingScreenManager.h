// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "Subsystems/GameInstanceSubsystem.h"
#include "Tickable.h"
#include "UObject/WeakInterfacePtr.h"

#include "LoadingScreenManager.generated.h"

class FLoadingScreenInputPreProcessor;
class ILoadingProcessInterface;
class SWidget;
class UWorld;

/**
 * Decides every frame whether the loading screen should be up, and shows or hides it.
 *
 * It stays up while: a map is loading; travel or a connection is pending; the world has no game
 * state yet; the game state, a local player controller, or one of their components implements
 * ILoadingProcessInterface and says so; or a registered processor says so. Input is swallowed
 * while it is up.
 */
UCLASS(MinimalAPI)
class ULoadingScreenManager : public UGameInstanceSubsystem, public FTickableGameObject
{
	GENERATED_BODY()

public:
	//~ Begin USubsystem interface
	COMMONLOADINGSCREEN_API virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	COMMONLOADINGSCREEN_API virtual void Deinitialize() override;
	COMMONLOADINGSCREEN_API virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	//~ End USubsystem interface

	//~ Begin FTickableGameObject interface
	COMMONLOADINGSCREEN_API virtual void Tick(float DeltaTime) override;
	COMMONLOADINGSCREEN_API virtual ETickableTickType GetTickableTickType() const override;
	COMMONLOADINGSCREEN_API virtual bool IsTickable() const override;
	virtual bool IsTickableWhenPaused() const override { return true; }
	virtual bool IsTickableInEditor() const override { return true; }
	COMMONLOADINGSCREEN_API virtual TStatId GetStatId() const override;
	COMMONLOADINGSCREEN_API virtual UWorld* GetTickableGameObjectWorld() const override;
	//~ End FTickableGameObject interface

	UFUNCTION(BlueprintCallable, Category = "Loading Screen")
	FString GetDebugReasonForShowingOrHidingLoadingScreen() const { return DebugReasonForShowingOrHidingLoadingScreen; }

	/** True while the loading screen is on screen. */
	bool GetLoadingScreenDisplayStatus() const { return bCurrentlyShowingLoadingScreen; }

	DECLARE_MULTICAST_DELEGATE_OneParam(FOnLoadingScreenVisibilityChangedDelegate, bool);
	FOnLoadingScreenVisibilityChangedDelegate& OnLoadingScreenVisibilityChangedDelegate() { return LoadingScreenVisibilityChanged; }

	/** Registers an extra source of loading reasons (held weakly). */
	COMMONLOADINGSCREEN_API void RegisterLoadingProcessor(TScriptInterface<ILoadingProcessInterface> Interface);
	COMMONLOADINGSCREEN_API void UnregisterLoadingProcessor(TScriptInterface<ILoadingProcessInterface> Interface);

private:
	void HandlePreLoadMap(const FWorldContext& WorldContext, const FString& MapName);
	void HandlePostLoadMap(UWorld* World);

	void UpdateLoadingScreen();
	bool CheckForAnyNeedToShowLoadingScreen();
	bool ShouldShowLoadingScreen();
	void ShowLoadingScreen();
	void HideLoadingScreen();
	void RemoveWidgetFromViewport();
	void StartBlockingInput();
	void StopBlockingInput();

	FOnLoadingScreenVisibilityChangedDelegate LoadingScreenVisibilityChanged;

	TSharedPtr<SWidget> LoadingScreenWidget;
	TSharedPtr<FLoadingScreenInputPreProcessor> InputPreProcessor;
	TArray<TWeakInterfacePtr<ILoadingProcessInterface>> ExternalLoadingProcessors;

	FString DebugReasonForShowingOrHidingLoadingScreen;
	double TimeLoadingScreenLastDismissed = -1.0;
	bool bCurrentlyShowingLoadingScreen = false;
	bool bCurrentlyInLoadMap = false;
};
