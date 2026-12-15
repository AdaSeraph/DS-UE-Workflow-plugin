// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "GameSettingValueScalar.h"
#include "GameSettingValueScalarDynamic.h"

#include "Engine/LocalPlayer.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(GameSettingValueScalar)

#define LOCTEXT_NAMESPACE "GameSettings"

DEFINE_LOG_CATEGORY_STATIC(LogGameSettingScalar, Log, All);

void UGameSettingValueScalar::SetValueNormalized(double NormalizedValue)
{
	const TRange<double> Range = GetSourceRange();
	SetValue(FMath::GetMappedRangeValueClamped(TRange<double>(0.0, 1.0), Range, NormalizedValue));
}

double UGameSettingValueScalar::GetValueNormalized() const
{
	return FMath::GetMappedRangeValueClamped(GetSourceRange(), TRange<double>(0.0, 1.0), GetValue());
}

TOptional<double> UGameSettingValueScalar::GetDefaultValueNormalized() const
{
	const TOptional<double> Default = GetDefaultValue();
	if (Default.IsSet())
	{
		return FMath::GetMappedRangeValueClamped(GetSourceRange(), TRange<double>(0.0, 1.0), Default.GetValue());
	}
	return TOptional<double>();
}

double UGameSettingValueScalar::GetNormalizedStepSize() const
{
	const TRange<double> Range = GetSourceRange();
	const double Span = Range.Size<double>();
	return Span > 0.0 ? GetSourceStep() / Span : 0.0;
}

FSettingScalarFormatFunction UGameSettingValueScalarDynamic::Raw([](double SourceValue, double NormalizedValue)
{
	return FText::AsNumber(SourceValue);
});

FSettingScalarFormatFunction UGameSettingValueScalarDynamic::RawOneDecimal([](double SourceValue, double NormalizedValue)
{
	FNumberFormattingOptions Options;
	Options.SetMinimumFractionalDigits(1).SetMaximumFractionalDigits(1);
	return FText::AsNumber(SourceValue, &Options);
});

FSettingScalarFormatFunction UGameSettingValueScalarDynamic::RawTwoDecimals([](double SourceValue, double NormalizedValue)
{
	FNumberFormattingOptions Options;
	Options.SetMinimumFractionalDigits(2).SetMaximumFractionalDigits(2);
	return FText::AsNumber(SourceValue, &Options);
});

FSettingScalarFormatFunction UGameSettingValueScalarDynamic::ZeroToOnePercent([](double SourceValue, double NormalizedValue)
{
	FNumberFormattingOptions Options;
	Options.SetMaximumFractionalDigits(0);
	return FText::AsPercent(NormalizedValue, &Options);
});

FSettingScalarFormatFunction UGameSettingValueScalarDynamic::ZeroToOnePercent_OneDecimal([](double SourceValue, double NormalizedValue)
{
	FNumberFormattingOptions Options;
	Options.SetMinimumFractionalDigits(1).SetMaximumFractionalDigits(1);
	return FText::AsPercent(NormalizedValue, &Options);
});

FSettingScalarFormatFunction UGameSettingValueScalarDynamic::SourceAsPercent1([](double SourceValue, double NormalizedValue)
{
	FNumberFormattingOptions Options;
	Options.SetMaximumFractionalDigits(0);
	return FText::AsPercent(SourceValue, &Options);
});

FSettingScalarFormatFunction UGameSettingValueScalarDynamic::SourceAsPercent100([](double SourceValue, double NormalizedValue)
{
	FNumberFormattingOptions Options;
	Options.SetMaximumFractionalDigits(0);
	return FText::AsPercent(SourceValue / 100.0, &Options);
});

FSettingScalarFormatFunction UGameSettingValueScalarDynamic::SourceAsInteger([](double SourceValue, double NormalizedValue)
{
	FNumberFormattingOptions Options;
	Options.SetMaximumFractionalDigits(0);
	return FText::AsNumber(SourceValue, &Options);
});

void UGameSettingValueScalarDynamic::SetDynamicGetter(const TSharedRef<FGameSettingDataSource>& InGetter)
{
	Getter = InGetter;
}

void UGameSettingValueScalarDynamic::SetDynamicSetter(const TSharedRef<FGameSettingDataSource>& InSetter)
{
	Setter = InSetter;
}

void UGameSettingValueScalarDynamic::SetDefaultValue(double InValue)
{
	DefaultValue = InValue;
}

void UGameSettingValueScalarDynamic::SetSourceRangeAndStep(const TRange<double>& InRange, double InSourceStep)
{
	SourceRange = InRange;
	SourceStep = InSourceStep;
}

void UGameSettingValueScalarDynamic::SetMinimumLimit(const TOptional<double>& InMinimum)
{
	Minimum = InMinimum;
}

void UGameSettingValueScalarDynamic::SetMaximumLimit(const TOptional<double>& InMaximum)
{
	Maximum = InMaximum;
}

void UGameSettingValueScalarDynamic::SetDisplayFormat(FSettingScalarFormatFunction InDisplayFormat)
{
	DisplayFormat = MoveTemp(InDisplayFormat);
}

void UGameSettingValueScalarDynamic::OnInitialized()
{
	if (Getter.IsValid() && !Getter->Resolve(LocalPlayer))
	{
		UE_LOG(LogGameSettingScalar, Error, TEXT("Setting %s: getter %s does not resolve."), *DevName.ToString(), *Getter->ToString());
	}
	if (Setter.IsValid() && !Setter->Resolve(LocalPlayer))
	{
		UE_LOG(LogGameSettingScalar, Error, TEXT("Setting %s: setter %s does not resolve."), *DevName.ToString(), *Setter->ToString());
	}

	Super::OnInitialized();
	StoreInitial();
}

TOptional<double> UGameSettingValueScalarDynamic::GetDefaultValue() const
{
	return DefaultValue;
}

void UGameSettingValueScalarDynamic::SetValue(double Value, EGameSettingChangeReason Reason)
{
	double Clamped = FMath::Clamp(Value, SourceRange.GetLowerBoundValue(), SourceRange.GetUpperBoundValue());
	if (Minimum.IsSet())
	{
		Clamped = FMath::Max(Clamped, Minimum.GetValue());
	}
	if (Maximum.IsSet())
	{
		Clamped = FMath::Min(Clamped, Maximum.GetValue());
	}

	if (!Setter.IsValid())
	{
		UE_LOG(LogGameSettingScalar, Warning, TEXT("Setting %s has no setter; value %f dropped."), *DevName.ToString(), Clamped);
		return;
	}

	Setter->SetValue(LocalPlayer, LexToString(Clamped));
	NotifySettingChanged(Reason);
}

double UGameSettingValueScalarDynamic::GetValue() const
{
	double Value = 0.0;
	if (Getter.IsValid())
	{
		LexFromString(Value, *Getter->GetValueAsString(LocalPlayer));
	}
	return Value;
}

TRange<double> UGameSettingValueScalarDynamic::GetSourceRange() const
{
	return SourceRange;
}

double UGameSettingValueScalarDynamic::GetSourceStep() const
{
	return SourceStep;
}

FText UGameSettingValueScalarDynamic::GetFormattedText() const
{
	const double Source = GetValue();
	const double Normalized = GetValueNormalized();
	return DisplayFormat ? DisplayFormat(Source, Normalized) : Raw(Source, Normalized);
}

void UGameSettingValueScalarDynamic::StoreInitial()
{
	InitialValue = GetValue();
}

void UGameSettingValueScalarDynamic::ResetToDefault()
{
	if (DefaultValue.IsSet())
	{
		SetValue(DefaultValue.GetValue(), EGameSettingChangeReason::ResetToDefault);
	}
}

void UGameSettingValueScalarDynamic::RestoreToInitial()
{
	SetValue(InitialValue, EGameSettingChangeReason::RestoreToInitial);
}

#undef LOCTEXT_NAMESPACE
