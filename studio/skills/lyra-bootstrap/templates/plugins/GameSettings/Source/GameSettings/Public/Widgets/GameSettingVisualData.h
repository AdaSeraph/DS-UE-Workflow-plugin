// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "Engine/DataAsset.h"
#include "Templates/SubclassOf.h"

#include "GameSettingVisualData.generated.h"

class UGameSetting;
class UGameSettingListEntryBase;

/** Which entry widget renders which setting: by DevName first, then by the nearest setting class. */
UCLASS(MinimalAPI, BlueprintType)
class UGameSettingVisualData : public UDataAsset
{
	GENERATED_BODY()

public:
	GAMESETTINGS_API TSubclassOf<UGameSettingListEntryBase> GetEntryForSetting(UGameSetting* InSetting) const;

protected:
	UPROPERTY(EditDefaultsOnly, Category = ListEntries, meta = (AllowAbstract))
	TMap<TSubclassOf<UGameSetting>, TSubclassOf<UGameSettingListEntryBase>> EntryWidgetForClass;

	UPROPERTY(EditDefaultsOnly, Category = ListEntries)
	TMap<FName, TSubclassOf<UGameSettingListEntryBase>> EntryWidgetForName;
};
