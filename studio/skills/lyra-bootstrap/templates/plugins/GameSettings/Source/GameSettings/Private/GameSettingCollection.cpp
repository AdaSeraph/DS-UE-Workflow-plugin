// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "GameSettingCollection.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(GameSettingCollection)

void UGameSettingCollection::AddSetting(UGameSetting* Setting)
{
	if (Setting)
	{
		Setting->SetSettingParent(this);
		Settings.Add(Setting);
		if (LocalPlayer)
		{
			Setting->Initialize(LocalPlayer);
		}
	}
}

TArray<UGameSettingCollection*> UGameSettingCollection::GetChildCollections() const
{
	TArray<UGameSettingCollection*> Collections;
	for (UGameSetting* Setting : Settings)
	{
		if (UGameSettingCollection* Collection = Cast<UGameSettingCollection>(Setting))
		{
			Collections.Add(Collection);
		}
	}
	return Collections;
}

void UGameSettingCollection::GetSettingsRecursive(TArray<UGameSetting*>& OutSettings) const
{
	for (UGameSetting* Setting : Settings)
	{
		if (const UGameSettingCollection* Collection = Cast<UGameSettingCollection>(Setting))
		{
			Collection->GetSettingsRecursive(OutSettings);
		}
		else if (Setting)
		{
			OutSettings.Add(Setting);
		}
	}
}

void UGameSettingCollectionPage::ExecuteNavigation()
{
	OnExecuteNavigationEvent.Broadcast(this);
}
