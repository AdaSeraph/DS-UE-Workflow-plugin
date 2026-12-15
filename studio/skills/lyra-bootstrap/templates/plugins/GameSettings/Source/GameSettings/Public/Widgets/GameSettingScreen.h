// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "CommonActivatableWidget.h"
#include "GameSettingRegistryChangeTracker.h"

#include "GameSettingScreen.generated.h"

class UGameSettingCollection;
class UGameSettingPanel;
class UGameSettingRegistry;

/**
 * A settings screen: owns the registry, tracks changes, applies or cancels them.
 * The project subclass returns its registry from CreateRegistry and lays out tabs that call
 * ShowCollection on the panel.
 */
UCLASS(MinimalAPI, Abstract)
class UGameSettingScreen : public UCommonActivatableWidget
{
	GENERATED_BODY()

public:
	UFUNCTION(BlueprintCallable, Category = Settings)
	GAMESETTINGS_API void ApplyChanges();

	UFUNCTION(BlueprintCallable, Category = Settings)
	GAMESETTINGS_API void CancelChanges();

	UFUNCTION(BlueprintPure, Category = Settings)
	GAMESETTINGS_API bool HaveSettingsBeenChanged() const;

	UFUNCTION(BlueprintCallable, Category = Settings)
	GAMESETTINGS_API UGameSettingRegistry* GetOrCreateRegistry();

	/** Shows a top-level collection (a tab) by DevName. */
	UFUNCTION(BlueprintCallable, Category = Settings)
	GAMESETTINGS_API void ShowCollectionByDevName(FName CollectionDevName);

protected:
	/** Create (and Initialize) the registry for the owning player. */
	GAMESETTINGS_API virtual UGameSettingRegistry* CreateRegistry() PURE_VIRTUAL(UGameSettingScreen::CreateRegistry, return nullptr;);

	//~ Begin UCommonActivatableWidget interface
	GAMESETTINGS_API virtual void NativeOnActivated() override;
	GAMESETTINGS_API virtual void NativeOnDeactivated() override;
	//~ End UCommonActivatableWidget interface

	/** Fires when the screen goes from clean to dirty or back (enable the Apply button). */
	UFUNCTION(BlueprintImplementableEvent, Category = Settings)
	void OnSettingsDirtyStateChanged(bool bSettingsDirty);

	UPROPERTY(BlueprintReadOnly, Category = Settings, meta = (BindWidget))
	TObjectPtr<UGameSettingPanel> Settings_Panel;

private:
	void HandleSettingChanged(UGameSetting* Setting, EGameSettingChangeReason Reason);

	UPROPERTY(Transient)
	TObjectPtr<UGameSettingRegistry> Registry;

	FGameSettingRegistryChangeTracker ChangeTracker;
	bool bWasDirty = false;
};
