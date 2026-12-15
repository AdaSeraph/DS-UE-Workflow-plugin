// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "GameSettingFilterState.h"
#include "GameplayTagContainer.h"

/** Kills or disables a setting depending on a CommonUI platform trait tag. */
class GAMESETTINGS_API FWhenPlatformHasTrait : public FGameSettingEditCondition
{
public:
	/** Removes the setting on platforms without Tag. */
	static TSharedRef<FWhenPlatformHasTrait> KillIfMissing(FGameplayTag InTag, const FString& InKillReason);

	/** Greys the setting out on platforms without Tag. */
	static TSharedRef<FWhenPlatformHasTrait> DisableIfMissing(FGameplayTag InTag, const FText& InDisableReason);

	/** Removes the setting on platforms with Tag. */
	static TSharedRef<FWhenPlatformHasTrait> KillIfPresent(FGameplayTag InTag, const FString& InKillReason);

	/** Greys the setting out on platforms with Tag. */
	static TSharedRef<FWhenPlatformHasTrait> DisableIfPresent(FGameplayTag InTag, const FText& InDisableReason);

	virtual void GatherEditState(const ULocalPlayer* InLocalPlayer, FGameSettingEditableState& InOutEditState) const override;

private:
	FGameplayTag Tag;
	bool bTagDesired = true;
	FString KillReason;
	FText DisableReason;
};
