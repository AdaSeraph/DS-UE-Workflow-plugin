// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "GameSetting.h"

#include "GameSettingValue.generated.h"

/** A setting that holds a value: it can store its initial value, reset to default and restore. */
UCLASS(MinimalAPI, Abstract)
class UGameSettingValue : public UGameSetting
{
	GENERATED_BODY()

public:
	/** Remembers the current value as the one to restore on Cancel. */
	virtual void StoreInitial() PURE_VIRTUAL(UGameSettingValue::StoreInitial, );

	/** Sets the value back to its default. */
	virtual void ResetToDefault() PURE_VIRTUAL(UGameSettingValue::ResetToDefault, );

	/** Sets the value back to the one StoreInitial remembered. */
	virtual void RestoreToInitial() PURE_VIRTUAL(UGameSettingValue::RestoreToInitial, );

protected:
	//~ Begin UGameSetting interface
	GAMESETTINGS_API virtual void OnInitialized() override;
	//~ End UGameSetting interface
};
