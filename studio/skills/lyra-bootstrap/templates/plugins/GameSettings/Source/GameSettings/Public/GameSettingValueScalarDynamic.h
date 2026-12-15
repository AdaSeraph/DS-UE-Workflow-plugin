// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "DataSource/GameSettingDataSource.h"
#include "GameSettingValueScalar.h"

#include "GameSettingValueScalarDynamic.generated.h"

/** Turns (source value, normalized value) into display text. */
typedef TFunction<FText(double SourceValue, double NormalizedValue)> FSettingScalarFormatFunction;

/** A slider whose value lives behind a data source (getter/setter path). */
UCLASS(MinimalAPI)
class UGameSettingValueScalarDynamic : public UGameSettingValueScalar
{
	GENERATED_BODY()

public:
	// Common display formats.
	static GAMESETTINGS_API FSettingScalarFormatFunction Raw;
	static GAMESETTINGS_API FSettingScalarFormatFunction RawOneDecimal;
	static GAMESETTINGS_API FSettingScalarFormatFunction RawTwoDecimals;
	static GAMESETTINGS_API FSettingScalarFormatFunction ZeroToOnePercent;
	static GAMESETTINGS_API FSettingScalarFormatFunction ZeroToOnePercent_OneDecimal;
	static GAMESETTINGS_API FSettingScalarFormatFunction SourceAsPercent1;
	static GAMESETTINGS_API FSettingScalarFormatFunction SourceAsPercent100;
	static GAMESETTINGS_API FSettingScalarFormatFunction SourceAsInteger;

	GAMESETTINGS_API void SetDynamicGetter(const TSharedRef<FGameSettingDataSource>& InGetter);
	GAMESETTINGS_API void SetDynamicSetter(const TSharedRef<FGameSettingDataSource>& InSetter);
	GAMESETTINGS_API void SetDefaultValue(double InValue);
	GAMESETTINGS_API void SetSourceRangeAndStep(const TRange<double>& InRange, double InSourceStep);
	GAMESETTINGS_API void SetMinimumLimit(const TOptional<double>& InMinimum);
	GAMESETTINGS_API void SetMaximumLimit(const TOptional<double>& InMaximum);
	GAMESETTINGS_API void SetDisplayFormat(FSettingScalarFormatFunction InDisplayFormat);

	//~ Begin UGameSettingValueScalar interface
	GAMESETTINGS_API virtual TOptional<double> GetDefaultValue() const override;
	GAMESETTINGS_API virtual void SetValue(double Value, EGameSettingChangeReason Reason = EGameSettingChangeReason::Change) override;
	GAMESETTINGS_API virtual double GetValue() const override;
	GAMESETTINGS_API virtual TRange<double> GetSourceRange() const override;
	GAMESETTINGS_API virtual double GetSourceStep() const override;
	GAMESETTINGS_API virtual FText GetFormattedText() const override;
	//~ End UGameSettingValueScalar interface

	//~ Begin UGameSettingValue interface
	GAMESETTINGS_API virtual void StoreInitial() override;
	GAMESETTINGS_API virtual void ResetToDefault() override;
	GAMESETTINGS_API virtual void RestoreToInitial() override;
	//~ End UGameSettingValue interface

protected:
	//~ Begin UGameSetting interface
	GAMESETTINGS_API virtual void OnInitialized() override;
	//~ End UGameSetting interface

	TSharedPtr<FGameSettingDataSource> Getter;
	TSharedPtr<FGameSettingDataSource> Setter;

	TOptional<double> DefaultValue;
	double InitialValue = 0.0;

	TRange<double> SourceRange = TRange<double>(0.0, 1.0);
	double SourceStep = 0.01;
	TOptional<double> Minimum;
	TOptional<double> Maximum;

	FSettingScalarFormatFunction DisplayFormat;
};
