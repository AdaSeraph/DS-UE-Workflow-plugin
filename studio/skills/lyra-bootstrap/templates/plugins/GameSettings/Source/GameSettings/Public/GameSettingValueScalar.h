// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "GameSettingValue.h"
#include "Math/Range.h"

#include "GameSettingValueScalar.generated.h"

/** A value on a continuous range (a slider row). Widgets work in normalized 0..1 space. */
UCLASS(MinimalAPI, Abstract)
class UGameSettingValueScalar : public UGameSettingValue
{
	GENERATED_BODY()

public:
	GAMESETTINGS_API void SetValueNormalized(double NormalizedValue);
	GAMESETTINGS_API double GetValueNormalized() const;

	/** Default in normalized space, if one is set. */
	GAMESETTINGS_API TOptional<double> GetDefaultValueNormalized() const;

	/** Normalized step size for slider snapping. */
	GAMESETTINGS_API double GetNormalizedStepSize() const;

	/** The current value as display text. */
	virtual FText GetFormattedText() const PURE_VIRTUAL(UGameSettingValueScalar::GetFormattedText, return FText::GetEmpty(););

	virtual TOptional<double> GetDefaultValue() const PURE_VIRTUAL(UGameSettingValueScalar::GetDefaultValue, return TOptional<double>(););
	virtual void SetValue(double Value, EGameSettingChangeReason Reason = EGameSettingChangeReason::Change) PURE_VIRTUAL(UGameSettingValueScalar::SetValue, );
	virtual double GetValue() const PURE_VIRTUAL(UGameSettingValueScalar::GetValue, return 0.0;);
	virtual TRange<double> GetSourceRange() const PURE_VIRTUAL(UGameSettingValueScalar::GetSourceRange, return TRange<double>(0.0, 1.0););
	virtual double GetSourceStep() const PURE_VIRTUAL(UGameSettingValueScalar::GetSourceStep, return 0.01;);
};
