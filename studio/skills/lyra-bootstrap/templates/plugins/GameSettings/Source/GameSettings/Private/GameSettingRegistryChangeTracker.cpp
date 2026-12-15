// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "GameSettingRegistryChangeTracker.h"

#include "GameSettingRegistry.h"
#include "GameSettingValue.h"

FGameSettingRegistryChangeTracker::~FGameSettingRegistryChangeTracker()
{
	StopWatchingRegistry();
}

void FGameSettingRegistryChangeTracker::WatchRegistry(UGameSettingRegistry* InRegistry)
{
	StopWatchingRegistry();
	ClearDirtyState();

	Registry = InRegistry;
	if (InRegistry)
	{
		ChangedHandle = InRegistry->OnSettingChangedEvent.AddRaw(this, &FGameSettingRegistryChangeTracker::HandleSettingChanged);

		// The values on screen now are the ones Cancel returns to.
		for (UGameSetting* Setting : InRegistry->GetAllSettings())
		{
			if (UGameSettingValue* Value = Cast<UGameSettingValue>(Setting))
			{
				Value->StoreInitial();
			}
		}
	}
}

void FGameSettingRegistryChangeTracker::StopWatchingRegistry()
{
	if (UGameSettingRegistry* StrongRegistry = Registry.Get())
	{
		StrongRegistry->OnSettingChangedEvent.Remove(ChangedHandle);
	}
	ChangedHandle.Reset();
	Registry.Reset();
}

void FGameSettingRegistryChangeTracker::ApplyChanges()
{
	if (UGameSettingRegistry* StrongRegistry = Registry.Get())
	{
		StrongRegistry->SaveChanges();

		for (UGameSetting* Setting : StrongRegistry->GetAllSettings())
		{
			if (UGameSettingValue* Value = Cast<UGameSettingValue>(Setting))
			{
				Value->StoreInitial();
			}
		}
	}
	ClearDirtyState();
}

void FGameSettingRegistryChangeTracker::RestoreToInitial()
{
	TGuardValue<bool> Guard(bRestoringSettings, true);

	for (const TPair<FObjectKey, TWeakObjectPtr<UGameSetting>>& Pair : DirtySettings)
	{
		if (UGameSettingValue* Value = Cast<UGameSettingValue>(Pair.Value.Get()))
		{
			Value->RestoreToInitial();
		}
	}
	ClearDirtyState();
}

void FGameSettingRegistryChangeTracker::ClearDirtyState()
{
	DirtySettings.Reset();
	bSettingsChanged = false;
}

void FGameSettingRegistryChangeTracker::HandleSettingChanged(UGameSetting* Setting, EGameSettingChangeReason Reason)
{
	if (bRestoringSettings || Setting == nullptr)
	{
		return;
	}

	DirtySettings.Add(FObjectKey(Setting), Setting);
	bSettingsChanged = true;
}
