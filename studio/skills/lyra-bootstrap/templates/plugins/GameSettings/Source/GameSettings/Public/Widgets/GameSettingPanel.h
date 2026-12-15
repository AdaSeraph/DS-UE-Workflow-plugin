// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "CommonUserWidget.h"

#include "GameSettingPanel.generated.h"

class UGameSetting;
class UGameSettingCollection;
class UGameSettingListView;
class UGameSettingRegistry;

/**
 * Shows one collection of a registry in a UGameSettingListView, hiding settings whose edit
 * conditions say so. Navigation rows push their page; NavigateBack pops it.
 */
UCLASS(MinimalAPI, Abstract)
class UGameSettingPanel : public UCommonUserWidget
{
	GENERATED_BODY()

public:
	UFUNCTION(BlueprintCallable, Category = Settings)
	GAMESETTINGS_API void SetRegistry(UGameSettingRegistry* InRegistry);

	/** Shows the children of Collection (a tab or page). */
	UFUNCTION(BlueprintCallable, Category = Settings)
	GAMESETTINGS_API void ShowCollection(UGameSettingCollection* Collection);

	/** Returns to the previous page. False if already at the top. */
	UFUNCTION(BlueprintCallable, Category = Settings)
	GAMESETTINGS_API bool NavigateBack();

	/** Re-reads edit states and rebuilds the visible rows. */
	UFUNCTION(BlueprintCallable, Category = Settings)
	GAMESETTINGS_API void RefreshSettingsList();

	UFUNCTION(BlueprintPure, Category = Settings)
	UGameSettingRegistry* GetRegistry() const { return Registry; }

protected:
	//~ Begin UUserWidget interface
	GAMESETTINGS_API virtual void NativeDestruct() override;
	//~ End UUserWidget interface

	UPROPERTY(BlueprintReadOnly, Category = Settings, meta = (BindWidget))
	TObjectPtr<UGameSettingListView> ListView_Settings;

private:
	void HandleEditConditionChanged(UGameSetting* Setting);
	void HandleNavigation(UGameSetting* Setting);
	void BindNavigation();

	UPROPERTY(Transient)
	TObjectPtr<UGameSettingRegistry> Registry;

	UPROPERTY(Transient)
	TArray<TObjectPtr<UGameSettingCollection>> PageStack;
};
