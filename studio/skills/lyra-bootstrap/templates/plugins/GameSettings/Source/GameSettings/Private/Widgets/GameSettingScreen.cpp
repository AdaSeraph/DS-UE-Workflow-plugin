// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "Widgets/GameSettingScreen.h"

#include "GameSettingCollection.h"
#include "GameSettingRegistry.h"
#include "Widgets/GameSettingPanel.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(GameSettingScreen)

UGameSettingRegistry* UGameSettingScreen::GetOrCreateRegistry()
{
	if (Registry == nullptr)
	{
		Registry = CreateRegistry();
		if (Registry)
		{
			Registry->OnSettingChangedEvent.AddUObject(this, &ThisClass::HandleSettingChanged);
		}
	}
	return Registry;
}

void UGameSettingScreen::NativeOnActivated()
{
	Super::NativeOnActivated();

	if (UGameSettingRegistry* SettingRegistry = GetOrCreateRegistry())
	{
		ChangeTracker.WatchRegistry(SettingRegistry);
		if (Settings_Panel)
		{
			Settings_Panel->SetRegistry(SettingRegistry);
			const TArray<UGameSetting*>& TopLevel = SettingRegistry->GetTopLevelSettings();
			if (TopLevel.Num() > 0)
			{
				Settings_Panel->ShowCollection(Cast<UGameSettingCollection>(TopLevel[0]));
			}
		}
	}

	bWasDirty = false;
	OnSettingsDirtyStateChanged(false);
}

void UGameSettingScreen::NativeOnDeactivated()
{
	Super::NativeOnDeactivated();
	ChangeTracker.StopWatchingRegistry();
}

void UGameSettingScreen::ShowCollectionByDevName(FName CollectionDevName)
{
	if (Settings_Panel && Registry)
	{
		Settings_Panel->ShowCollection(Cast<UGameSettingCollection>(Registry->FindSettingByDevName(CollectionDevName)));
	}
}

void UGameSettingScreen::ApplyChanges()
{
	ChangeTracker.ApplyChanges();
	bWasDirty = false;
	OnSettingsDirtyStateChanged(false);
}

void UGameSettingScreen::CancelChanges()
{
	ChangeTracker.RestoreToInitial();
	bWasDirty = false;
	OnSettingsDirtyStateChanged(false);
}

bool UGameSettingScreen::HaveSettingsBeenChanged() const
{
	return ChangeTracker.HaveSettingsBeenChanged();
}

void UGameSettingScreen::HandleSettingChanged(UGameSetting* Setting, EGameSettingChangeReason Reason)
{
	const bool bDirty = ChangeTracker.HaveSettingsBeenChanged();
	if (bDirty != bWasDirty)
	{
		bWasDirty = bDirty;
		OnSettingsDirtyStateChanged(bDirty);
	}
}
