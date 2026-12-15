// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "DataSource/GameSettingDataSource.h"
#include "PropertyPathHelpers.h"

/**
 * A data source addressed by a property path from the local player: each segment is a property
 * or a UFUNCTION getter, and the last one a property or a one-argument UFUNCTION setter.
 *
 *   MakeShared<FGameSettingDataSourceDynamic>(TArray<FString>({
 *       GET_FUNCTION_NAME_STRING_CHECKED(UMyLocalPlayer, GetSharedSettings),
 *       GET_FUNCTION_NAME_STRING_CHECKED(UMySettingsShared, GetSubtitlesEnabled) }));
 *
 * GET_FUNCTION_NAME_STRING_CHECKED comes from the engine (Misc/AssertionMacros.h). Projects wrap
 * this in GET_LOCAL_SETTINGS_FUNCTION_PATH / GET_SHARED_SETTINGS_FUNCTION_PATH macros; the macro
 * choice is the persistence choice.
 */
class GAMESETTINGS_API FGameSettingDataSourceDynamic : public FGameSettingDataSource
{
public:
	explicit FGameSettingDataSourceDynamic(const TArray<FString>& InDynamicPath);

	virtual bool Resolve(ULocalPlayer* InLocalPlayer) override;
	virtual FString GetValueAsString(ULocalPlayer* InLocalPlayer) const override;
	virtual void SetValue(ULocalPlayer* InLocalPlayer, const FString& Value) override;
	virtual FString ToString() const override;

private:
	FCachedPropertyPath DynamicPath;
};
