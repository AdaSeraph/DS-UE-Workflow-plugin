// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "GameSettingValue.h"

#include "GameSettingValueDiscrete.generated.h"

/** A value chosen from a list of options (a rotator / dropdown row). */
UCLASS(MinimalAPI, Abstract)
class UGameSettingValueDiscrete : public UGameSettingValue
{
	GENERATED_BODY()

public:
	UFUNCTION(BlueprintCallable, Category = Settings)
	virtual void SetDiscreteOptionByIndex(int32 Index) PURE_VIRTUAL(UGameSettingValueDiscrete::SetDiscreteOptionByIndex, );

	UFUNCTION(BlueprintCallable, Category = Settings)
	virtual int32 GetDiscreteOptionIndex() const PURE_VIRTUAL(UGameSettingValueDiscrete::GetDiscreteOptionIndex, return INDEX_NONE;);

	/** Index of the default option, or INDEX_NONE. */
	UFUNCTION(BlueprintCallable, Category = Settings)
	virtual int32 GetDiscreteOptionDefaultIndex() const { return INDEX_NONE; }

	UFUNCTION(BlueprintCallable, Category = Settings)
	virtual TArray<FText> GetDiscreteOptions() const PURE_VIRTUAL(UGameSettingValueDiscrete::GetDiscreteOptions, return TArray<FText>(););
};
