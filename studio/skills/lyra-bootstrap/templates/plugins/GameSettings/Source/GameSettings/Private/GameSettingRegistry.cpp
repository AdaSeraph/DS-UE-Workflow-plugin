// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "GameSettingRegistry.h"

#include "Engine/LocalPlayer.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(GameSettingRegistry)

void UGameSettingRegistry::Initialize(ULocalPlayer* InLocalPlayer)
{
	OwningLocalPlayer = InLocalPlayer;
	OnInitialize(InLocalPlayer);
}

void UGameSettingRegistry::Regenerate()
{
	for (UGameSetting* Setting : RegisteredSettings)
	{
		if (Setting)
		{
			Setting->OnSettingChangedEvent.RemoveAll(this);
			Setting->OnSettingEditConditionChangedEvent.RemoveAll(this);
		}
	}

	TopLevelSettings.Reset();
	RegisteredSettings.Reset();
	OnInitialize(OwningLocalPlayer);
}

bool UGameSettingRegistry::IsFinishedInitializing() const
{
	for (const UGameSetting* Setting : RegisteredSettings)
	{
		if (Setting && !Setting->IsReady())
		{
			return false;
		}
	}
	return true;
}

void UGameSettingRegistry::SaveChanges()
{
	for (UGameSetting* Setting : RegisteredSettings)
	{
		if (Setting)
		{
			Setting->Apply();
		}
	}
}

UGameSetting* UGameSettingRegistry::FindSettingByDevName(const FName& SettingDevName) const
{
	for (UGameSetting* Setting : RegisteredSettings)
	{
		if (Setting && Setting->GetDevName() == SettingDevName)
		{
			return Setting;
		}
	}
	return nullptr;
}

void UGameSettingRegistry::RegisterSetting(UGameSetting* InSetting)
{
	if (InSetting == nullptr)
	{
		return;
	}

	TopLevelSettings.Add(InSetting);
	InSetting->SetRegistry(this);
	RegisterInnerSettings(InSetting);

	// Initialize after the whole subtree knows its registry.
	InSetting->Initialize(OwningLocalPlayer);
}

void UGameSettingRegistry::RegisterInnerSettings(UGameSetting* InSetting)
{
	InSetting->SetRegistry(this);
	InSetting->OnSettingChangedEvent.AddUObject(this, &ThisClass::HandleSettingChanged);
	InSetting->OnSettingEditConditionChangedEvent.AddUObject(this, &ThisClass::HandleSettingEditConditionsChanged);
	RegisteredSettings.Add(InSetting);

	for (UGameSetting* Child : InSetting->GetChildSettings())
	{
		if (Child)
		{
			RegisterInnerSettings(Child);
		}
	}
}

void UGameSettingRegistry::HandleSettingChanged(UGameSetting* Setting, EGameSettingChangeReason Reason)
{
	OnSettingChangedEvent.Broadcast(Setting, Reason);
}

void UGameSettingRegistry::HandleSettingEditConditionsChanged(UGameSetting* Setting)
{
	OnSettingEditConditionChangedEvent.Broadcast(Setting);
}
