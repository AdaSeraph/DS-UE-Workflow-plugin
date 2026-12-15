// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "DataSource/GameSettingDataSourceDynamic.h"

#include "Engine/LocalPlayer.h"

DEFINE_LOG_CATEGORY_STATIC(LogGameSettingDataSource, Log, All);

FGameSettingDataSourceDynamic::FGameSettingDataSourceDynamic(const TArray<FString>& InDynamicPath)
	: DynamicPath(InDynamicPath)
{
}

bool FGameSettingDataSourceDynamic::Resolve(ULocalPlayer* InLocalPlayer)
{
	return DynamicPath.Resolve(InLocalPlayer);
}

FString FGameSettingDataSourceDynamic::GetValueAsString(ULocalPlayer* InLocalPlayer) const
{
	FString OutValue;
	if (!PropertyPathHelpers::GetPropertyValueAsString(InLocalPlayer, DynamicPath, OutValue))
	{
		UE_LOG(LogGameSettingDataSource, Warning, TEXT("Could not read setting path %s."), *DynamicPath.ToString());
	}
	return OutValue;
}

void FGameSettingDataSourceDynamic::SetValue(ULocalPlayer* InLocalPlayer, const FString& Value)
{
	if (!PropertyPathHelpers::SetPropertyValueFromString(InLocalPlayer, DynamicPath, Value))
	{
		UE_LOG(LogGameSettingDataSource, Warning, TEXT("Could not write '%s' to setting path %s."), *Value, *DynamicPath.ToString());
	}
}

FString FGameSettingDataSourceDynamic::ToString() const
{
	return DynamicPath.ToString();
}
