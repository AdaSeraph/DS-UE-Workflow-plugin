// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "Widgets/GameSettingListEntry.h"

#include "CommonTextBlock.h"
#include "GameSettingAction.h"
#include "GameSettingCollection.h"
#include "GameSettingValueDiscrete.h"
#include "GameSettingValueScalar.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(GameSettingListEntry)

void UGameSettingListEntryBase::SetSetting(UGameSetting* InSetting)
{
	Unbind();
	Setting = InSetting;

	if (Setting)
	{
		Setting->OnSettingChangedEvent.AddUObject(this, &ThisClass::HandleSettingChanged);
		Setting->OnSettingEditConditionChangedEvent.AddUObject(this, &ThisClass::HandleEditConditionChanged);

		if (Text_SettingName)
		{
			Text_SettingName->SetText(Setting->GetDisplayName());
		}
	}

	BP_OnSettingAssigned(Setting);
	BP_OnEditStateChanged(IsSettingEnabled());
}

bool UGameSettingListEntryBase::IsSettingEnabled() const
{
	return Setting && Setting->GetEditState().IsEnabled();
}

void UGameSettingListEntryBase::NativeOnListItemObjectSet(UObject* ListItemObject)
{
	SetSetting(Cast<UGameSetting>(ListItemObject));
}

void UGameSettingListEntryBase::NativeOnEntryReleased()
{
	Unbind();
	Setting = nullptr;
	IUserObjectListEntry::NativeOnEntryReleased();
}

void UGameSettingListEntryBase::OnSettingChanged()
{
	BP_OnSettingChanged();
}

void UGameSettingListEntryBase::HandleSettingChanged(UGameSetting* InSetting, EGameSettingChangeReason Reason)
{
	OnSettingChanged();
}

void UGameSettingListEntryBase::HandleEditConditionChanged(UGameSetting* InSetting)
{
	BP_OnEditStateChanged(IsSettingEnabled());
}

void UGameSettingListEntryBase::Unbind()
{
	if (Setting)
	{
		Setting->OnSettingChangedEvent.RemoveAll(this);
		Setting->OnSettingEditConditionChangedEvent.RemoveAll(this);
	}
}

void UGameSettingListEntrySetting_Discrete::IncreaseOption()
{
	if (UGameSettingValueDiscrete* Discrete = Cast<UGameSettingValueDiscrete>(Setting); Discrete && IsSettingEnabled())
	{
		const int32 Count = Discrete->GetDiscreteOptions().Num();
		if (Count > 0)
		{
			Discrete->SetDiscreteOptionByIndex((FMath::Max(Discrete->GetDiscreteOptionIndex(), 0) + 1) % Count);
		}
	}
}

void UGameSettingListEntrySetting_Discrete::DecreaseOption()
{
	if (UGameSettingValueDiscrete* Discrete = Cast<UGameSettingValueDiscrete>(Setting); Discrete && IsSettingEnabled())
	{
		const int32 Count = Discrete->GetDiscreteOptions().Num();
		if (Count > 0)
		{
			Discrete->SetDiscreteOptionByIndex((FMath::Max(Discrete->GetDiscreteOptionIndex(), 0) - 1 + Count) % Count);
		}
	}
}

FText UGameSettingListEntrySetting_Discrete::GetCurrentOptionText() const
{
	if (const UGameSettingValueDiscrete* Discrete = Cast<UGameSettingValueDiscrete>(Setting))
	{
		const TArray<FText> Options = Discrete->GetDiscreteOptions();
		const int32 Index = Discrete->GetDiscreteOptionIndex();
		if (Options.IsValidIndex(Index))
		{
			return Options[Index];
		}
	}
	return FText::GetEmpty();
}

TArray<FText> UGameSettingListEntrySetting_Discrete::GetOptions() const
{
	const UGameSettingValueDiscrete* Discrete = Cast<UGameSettingValueDiscrete>(Setting);
	return Discrete ? Discrete->GetDiscreteOptions() : TArray<FText>();
}

int32 UGameSettingListEntrySetting_Discrete::GetCurrentOptionIndex() const
{
	const UGameSettingValueDiscrete* Discrete = Cast<UGameSettingValueDiscrete>(Setting);
	return Discrete ? Discrete->GetDiscreteOptionIndex() : INDEX_NONE;
}

void UGameSettingListEntrySetting_Discrete::SelectOption(int32 Index)
{
	if (UGameSettingValueDiscrete* Discrete = Cast<UGameSettingValueDiscrete>(Setting); Discrete && IsSettingEnabled())
	{
		Discrete->SetDiscreteOptionByIndex(Index);
	}
}

void UGameSettingListEntrySetting_Scalar::SetValueNormalized(float NormalizedValue)
{
	if (UGameSettingValueScalar* Scalar = Cast<UGameSettingValueScalar>(Setting); Scalar && IsSettingEnabled())
	{
		Scalar->SetValueNormalized(NormalizedValue);
	}
}

float UGameSettingListEntrySetting_Scalar::GetValueNormalized() const
{
	const UGameSettingValueScalar* Scalar = Cast<UGameSettingValueScalar>(Setting);
	return Scalar ? (float)Scalar->GetValueNormalized() : 0.f;
}

float UGameSettingListEntrySetting_Scalar::GetNormalizedStepSize() const
{
	const UGameSettingValueScalar* Scalar = Cast<UGameSettingValueScalar>(Setting);
	return Scalar ? (float)Scalar->GetNormalizedStepSize() : 0.f;
}

FText UGameSettingListEntrySetting_Scalar::GetFormattedValueText() const
{
	const UGameSettingValueScalar* Scalar = Cast<UGameSettingValueScalar>(Setting);
	return Scalar ? Scalar->GetFormattedText() : FText::GetEmpty();
}

void UGameSettingListEntrySetting_Action::ExecuteAction()
{
	if (UGameSettingAction* Action = Cast<UGameSettingAction>(Setting); Action && IsSettingEnabled())
	{
		Action->ExecuteAction();
	}
}

FText UGameSettingListEntrySetting_Action::GetActionText() const
{
	const UGameSettingAction* Action = Cast<UGameSettingAction>(Setting);
	return Action ? Action->GetActionText() : FText::GetEmpty();
}

void UGameSettingListEntrySetting_Navigation::Navigate()
{
	if (UGameSettingCollectionPage* Page = Cast<UGameSettingCollectionPage>(Setting); Page && IsSettingEnabled())
	{
		Page->ExecuteNavigation();
	}
}

FText UGameSettingListEntrySetting_Navigation::GetNavigationText() const
{
	const UGameSettingCollectionPage* Page = Cast<UGameSettingCollectionPage>(Setting);
	return Page ? Page->GetNavigationText() : FText::GetEmpty();
}
