// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "GameSetting.h"

#include "GameSettingCollection.generated.h"

/** A group of settings shown together (a section header in a list). */
UCLASS(MinimalAPI)
class UGameSettingCollection : public UGameSetting
{
	GENERATED_BODY()

public:
	GAMESETTINGS_API void AddSetting(UGameSetting* Setting);

	//~ Begin UGameSetting interface
	virtual TArray<UGameSetting*> GetChildSettings() override { return ToRawPtrTArrayUnsafe(Settings); }
	//~ End UGameSetting interface

	/** Child collections only. */
	GAMESETTINGS_API TArray<UGameSettingCollection*> GetChildCollections() const;

	/** All descendants that are not collections, depth first. */
	GAMESETTINGS_API void GetSettingsRecursive(TArray<UGameSetting*>& OutSettings) const;

protected:
	UPROPERTY(Transient)
	TArray<TObjectPtr<UGameSetting>> Settings;
};

/** A collection reached by navigating into it (a sub-page), shown as one row with a button. */
UCLASS(MinimalAPI)
class UGameSettingCollectionPage : public UGameSettingCollection
{
	GENERATED_BODY()

public:
	DECLARE_EVENT_OneParam(UGameSettingCollectionPage, FOnExecuteNavigation, UGameSetting* /*Setting*/);
	FOnExecuteNavigation OnExecuteNavigationEvent;

	FText GetNavigationText() const { return NavigationText; }
	void SetNavigationText(const FText& Value) { NavigationText = Value; }

	/** Asks the panel to open this page. */
	GAMESETTINGS_API void ExecuteNavigation();

private:
	FText NavigationText;
};
