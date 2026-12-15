// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "Blueprint/IUserObjectListEntry.h"
#include "CommonUserWidget.h"
#include "GameSetting.h"

#include "GameSettingListEntry.generated.h"

class UCommonTextBlock;

/**
 * Base entry widget for one setting row. The Blueprint subclass lays out the row and reacts to
 * OnSettingAssigned / OnSettingChanged; the typed subclasses below add the calls a row needs.
 */
UCLASS(MinimalAPI, Abstract, Blueprintable)
class UGameSettingListEntryBase : public UCommonUserWidget, public IUserObjectListEntry
{
	GENERATED_BODY()

public:
	/** Binds this row to InSetting. */
	UFUNCTION(BlueprintCallable, Category = Settings)
	GAMESETTINGS_API virtual void SetSetting(UGameSetting* InSetting);

	UFUNCTION(BlueprintPure, Category = Settings)
	UGameSetting* GetSetting() const { return Setting; }

	/** True if the setting can be edited right now (edit conditions). */
	UFUNCTION(BlueprintPure, Category = Settings)
	GAMESETTINGS_API bool IsSettingEnabled() const;

protected:
	//~ Begin IUserObjectListEntry interface
	GAMESETTINGS_API virtual void NativeOnListItemObjectSet(UObject* ListItemObject) override;
	GAMESETTINGS_API virtual void NativeOnEntryReleased() override;
	//~ End IUserObjectListEntry interface

	GAMESETTINGS_API virtual void OnSettingChanged();

	UFUNCTION(BlueprintImplementableEvent, Category = Settings, meta = (DisplayName = "On Setting Assigned"))
	void BP_OnSettingAssigned(UGameSetting* InSetting);

	UFUNCTION(BlueprintImplementableEvent, Category = Settings, meta = (DisplayName = "On Setting Changed"))
	void BP_OnSettingChanged();

	UFUNCTION(BlueprintImplementableEvent, Category = Settings, meta = (DisplayName = "On Edit State Changed"))
	void BP_OnEditStateChanged(bool bEnabled);

	/** Optional label filled with the setting's display name. */
	UPROPERTY(BlueprintReadOnly, Category = Settings, meta = (BindWidgetOptional))
	TObjectPtr<UCommonTextBlock> Text_SettingName;

	UPROPERTY(Transient)
	TObjectPtr<UGameSetting> Setting;

private:
	void HandleSettingChanged(UGameSetting* InSetting, EGameSettingChangeReason Reason);
	void HandleEditConditionChanged(UGameSetting* InSetting);
	void Unbind();
};

/** Row for UGameSettingValueDiscrete: previous / next option. */
UCLASS(MinimalAPI, Abstract, Blueprintable)
class UGameSettingListEntrySetting_Discrete : public UGameSettingListEntryBase
{
	GENERATED_BODY()

public:
	UFUNCTION(BlueprintCallable, Category = Settings)
	GAMESETTINGS_API void IncreaseOption();

	UFUNCTION(BlueprintCallable, Category = Settings)
	GAMESETTINGS_API void DecreaseOption();

	UFUNCTION(BlueprintPure, Category = Settings)
	GAMESETTINGS_API FText GetCurrentOptionText() const;

	UFUNCTION(BlueprintPure, Category = Settings)
	GAMESETTINGS_API TArray<FText> GetOptions() const;

	UFUNCTION(BlueprintPure, Category = Settings)
	GAMESETTINGS_API int32 GetCurrentOptionIndex() const;

	UFUNCTION(BlueprintCallable, Category = Settings)
	GAMESETTINGS_API void SelectOption(int32 Index);
};

/** Row for UGameSettingValueScalar: a slider in normalized 0..1 space. */
UCLASS(MinimalAPI, Abstract, Blueprintable)
class UGameSettingListEntrySetting_Scalar : public UGameSettingListEntryBase
{
	GENERATED_BODY()

public:
	UFUNCTION(BlueprintCallable, Category = Settings)
	GAMESETTINGS_API void SetValueNormalized(float NormalizedValue);

	UFUNCTION(BlueprintPure, Category = Settings)
	GAMESETTINGS_API float GetValueNormalized() const;

	UFUNCTION(BlueprintPure, Category = Settings)
	GAMESETTINGS_API float GetNormalizedStepSize() const;

	UFUNCTION(BlueprintPure, Category = Settings)
	GAMESETTINGS_API FText GetFormattedValueText() const;
};

/** Row for UGameSettingAction: one button. */
UCLASS(MinimalAPI, Abstract, Blueprintable)
class UGameSettingListEntrySetting_Action : public UGameSettingListEntryBase
{
	GENERATED_BODY()

public:
	UFUNCTION(BlueprintCallable, Category = Settings)
	GAMESETTINGS_API void ExecuteAction();

	UFUNCTION(BlueprintPure, Category = Settings)
	GAMESETTINGS_API FText GetActionText() const;
};

/** Row for UGameSettingCollectionPage: navigates into the page. */
UCLASS(MinimalAPI, Abstract, Blueprintable)
class UGameSettingListEntrySetting_Navigation : public UGameSettingListEntryBase
{
	GENERATED_BODY()

public:
	UFUNCTION(BlueprintCallable, Category = Settings)
	GAMESETTINGS_API void Navigate();

	UFUNCTION(BlueprintPure, Category = Settings)
	GAMESETTINGS_API FText GetNavigationText() const;
};
