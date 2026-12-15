// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "GameSetting.h"

#include "Engine/LocalPlayer.h"
#include "Modules/ModuleManager.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(GameSetting)

IMPLEMENT_MODULE(FDefaultModuleImpl, GameSettings)

void FGameSettingEditableState::Hide(const FString& DevReason)
{
	bVisible = false;
	HiddenReasons.Add(FName(*DevReason));
}

void FGameSettingEditableState::Disable(const FText& Reason)
{
	bEnabled = false;
	DisabledReasons.Add(Reason);
}

void FGameSettingEditableState::Kill(const FString& DevReason)
{
	Hide(DevReason);
	bKilled = true;
}

void UGameSetting::AddEditCondition(const TSharedRef<FGameSettingEditCondition>& InEditCondition)
{
	EditConditions.Add(InEditCondition);
}

void UGameSetting::AddEditDependency(UGameSetting* DependencySetting)
{
	if (DependencySetting)
	{
		DependencySetting->OnSettingChangedEvent.AddUObject(this, &ThisClass::HandleEditDependencyChanged);
	}
}

void UGameSetting::Initialize(ULocalPlayer* InLocalPlayer)
{
	LocalPlayer = InLocalPlayer;

	for (const TSharedRef<FGameSettingEditCondition>& Condition : EditConditions)
	{
		Condition->Initialize(LocalPlayer);
	}

	for (UGameSetting* Child : GetChildSettings())
	{
		if (Child)
		{
			Child->Initialize(LocalPlayer);
		}
	}

	OnInitialized();
}

void UGameSetting::OnInitialized()
{
	StartupComplete();
}

void UGameSetting::StartupComplete()
{
	if (!bReady)
	{
		bReady = true;
		RefreshEditableState(false);
	}
}

FGameSettingEditableState UGameSetting::ComputeEditableState() const
{
	FGameSettingEditableState State;
	for (const TSharedRef<FGameSettingEditCondition>& Condition : EditConditions)
	{
		Condition->GatherEditState(LocalPlayer, State);
	}
	OnGatherEditState(State);
	return State;
}

void UGameSetting::RefreshEditableState(bool bNotifyEditConditionsChanged)
{
	const FGameSettingEditableState NewState = ComputeEditableState();
	const bool bChanged = NewState.IsVisible() != EditableStateCache.IsVisible()
		|| NewState.IsEnabled() != EditableStateCache.IsEnabled()
		|| NewState.IsResetable() != EditableStateCache.IsResetable()
		|| NewState.IsKilled() != EditableStateCache.IsKilled();

	EditableStateCache = NewState;

	if (bChanged && bNotifyEditConditionsChanged)
	{
		OnSettingEditConditionChangedEvent.Broadcast(this);
	}
}

void UGameSetting::Apply()
{
	for (const TSharedRef<FGameSettingEditCondition>& Condition : EditConditions)
	{
		Condition->SettingChanged(LocalPlayer, this);
	}
}

UWorld* UGameSetting::GetWorld() const
{
	return LocalPlayer ? LocalPlayer->GetWorld() : nullptr;
}

void UGameSetting::NotifySettingChanged(EGameSettingChangeReason Reason)
{
	// Guard against settings that feed back into each other.
	if (bOnSettingChangedEventGuard)
	{
		return;
	}

	TGuardValue<bool> Guard(bOnSettingChangedEventGuard, true);
	OnSettingChanged(Reason);
	OnSettingChangedEvent.Broadcast(this, Reason);
}

void UGameSetting::HandleEditDependencyChanged(UGameSetting* DependencySetting, EGameSettingChangeReason Reason)
{
	RefreshEditableState();
	if (Reason != EGameSettingChangeReason::DependencyChanged)
	{
		NotifySettingChanged(EGameSettingChangeReason::DependencyChanged);
	}
}
