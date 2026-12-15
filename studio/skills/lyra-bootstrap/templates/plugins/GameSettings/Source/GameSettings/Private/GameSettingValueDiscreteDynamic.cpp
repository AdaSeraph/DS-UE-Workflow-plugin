// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "GameSettingValueDiscreteDynamic.h"

#include "Engine/LocalPlayer.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(GameSettingValueDiscreteDynamic)

#define LOCTEXT_NAMESPACE "GameSettings"

DEFINE_LOG_CATEGORY_STATIC(LogGameSettingValue, Log, All);

void UGameSettingValue::OnInitialized()
{
	Super::OnInitialized();
}

void UGameSettingValueDiscreteDynamic::SetDynamicGetter(const TSharedRef<FGameSettingDataSource>& InGetter)
{
	Getter = InGetter;
}

void UGameSettingValueDiscreteDynamic::SetDynamicSetter(const TSharedRef<FGameSettingDataSource>& InSetter)
{
	Setter = InSetter;
}

void UGameSettingValueDiscreteDynamic::SetDefaultValueFromString(FString InOptionValue)
{
	DefaultValue = InOptionValue;
}

void UGameSettingValueDiscreteDynamic::AddDynamicOption(FString InOptionValue, FText InOptionText)
{
	OptionValues.Add(MoveTemp(InOptionValue));
	OptionDisplayTexts.Add(MoveTemp(InOptionText));
}

void UGameSettingValueDiscreteDynamic::RemoveDynamicOption(FString InOptionValue)
{
	const int32 Index = OptionValues.IndexOfByKey(InOptionValue);
	if (Index != INDEX_NONE)
	{
		OptionValues.RemoveAt(Index);
		OptionDisplayTexts.RemoveAt(Index);
	}
}

bool UGameSettingValueDiscreteDynamic::HasDynamicOption(const FString& InOptionValue) const
{
	return OptionValues.ContainsByPredicate([this, &InOptionValue](const FString& Option) { return AreEqual(Option, InOptionValue); });
}

void UGameSettingValueDiscreteDynamic::OnInitialized()
{
	if (Getter.IsValid() && !Getter->Resolve(LocalPlayer))
	{
		UE_LOG(LogGameSettingValue, Error, TEXT("Setting %s: getter %s does not resolve."), *DevName.ToString(), *Getter->ToString());
	}
	if (Setter.IsValid() && !Setter->Resolve(LocalPlayer))
	{
		UE_LOG(LogGameSettingValue, Error, TEXT("Setting %s: setter %s does not resolve."), *DevName.ToString(), *Setter->ToString());
	}

	Super::OnInitialized();
	StoreInitial();
}

FString UGameSettingValueDiscreteDynamic::GetValueAsString() const
{
	return Getter.IsValid() ? Getter->GetValueAsString(LocalPlayer) : FString();
}

void UGameSettingValueDiscreteDynamic::SetValueFromString(FString InStringValue)
{
	ApplyStringValue(InStringValue, EGameSettingChangeReason::Change);
}

void UGameSettingValueDiscreteDynamic::ApplyStringValue(const FString& InStringValue, EGameSettingChangeReason Reason)
{
	if (!Setter.IsValid())
	{
		UE_LOG(LogGameSettingValue, Warning, TEXT("Setting %s has no setter; value '%s' dropped."), *DevName.ToString(), *InStringValue);
		return;
	}

	Setter->SetValue(LocalPlayer, InStringValue);
	NotifySettingChanged(Reason);
}

bool UGameSettingValueDiscreteDynamic::AreEqual(const FString& A, const FString& B) const
{
	return A == B;
}

void UGameSettingValueDiscreteDynamic::StoreInitial()
{
	InitialValue = GetValueAsString();
}

void UGameSettingValueDiscreteDynamic::ResetToDefault()
{
	if (DefaultValue.IsSet())
	{
		ApplyStringValue(DefaultValue.GetValue(), EGameSettingChangeReason::ResetToDefault);
	}
}

void UGameSettingValueDiscreteDynamic::RestoreToInitial()
{
	ApplyStringValue(InitialValue, EGameSettingChangeReason::RestoreToInitial);
}

void UGameSettingValueDiscreteDynamic::SetDiscreteOptionByIndex(int32 Index)
{
	if (OptionValues.IsValidIndex(Index))
	{
		SetValueFromString(OptionValues[Index]);
	}
}

int32 UGameSettingValueDiscreteDynamic::GetDiscreteOptionIndex() const
{
	const FString Current = GetValueAsString();
	return OptionValues.IndexOfByPredicate([this, &Current](const FString& Option) { return AreEqual(Option, Current); });
}

int32 UGameSettingValueDiscreteDynamic::GetDiscreteOptionDefaultIndex() const
{
	if (!DefaultValue.IsSet())
	{
		return INDEX_NONE;
	}
	const FString& Default = DefaultValue.GetValue();
	return OptionValues.IndexOfByPredicate([this, &Default](const FString& Option) { return AreEqual(Option, Default); });
}

TArray<FText> UGameSettingValueDiscreteDynamic::GetDiscreteOptions() const
{
	return OptionDisplayTexts;
}

UGameSettingValueDiscreteDynamic_Bool::UGameSettingValueDiscreteDynamic_Bool()
{
	AddDynamicOption(TEXT("false"), LOCTEXT("OFF", "OFF"));
	AddDynamicOption(TEXT("true"), LOCTEXT("ON", "ON"));
}

void UGameSettingValueDiscreteDynamic_Bool::SetDefaultValue(bool Value)
{
	SetDefaultValueFromString(LexToString(Value));
}

void UGameSettingValueDiscreteDynamic_Bool::SetTrueText(const FText& InText)
{
	OptionDisplayTexts[1] = InText;
}

void UGameSettingValueDiscreteDynamic_Bool::SetFalseText(const FText& InText)
{
	OptionDisplayTexts[0] = InText;
}

bool UGameSettingValueDiscreteDynamic_Bool::GetValue() const
{
	bool bValue = false;
	LexFromString(bValue, *GetValueAsString());
	return bValue;
}

void UGameSettingValueDiscreteDynamic_Bool::SetValue(bool Value)
{
	SetValueFromString(LexToString(Value));
}

bool UGameSettingValueDiscreteDynamic_Number::AreEqual(const FString& A, const FString& B) const
{
	double ValueA = 0.0;
	double ValueB = 0.0;
	LexFromString(ValueA, *A);
	LexFromString(ValueB, *B);
	return FMath::IsNearlyEqual(ValueA, ValueB);
}

#undef LOCTEXT_NAMESPACE
