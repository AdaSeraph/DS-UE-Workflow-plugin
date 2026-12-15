// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "GameSettingFilterState.h"
#include "UObject/Object.h"

#include "GameSetting.generated.h"

class ULocalPlayer;
class UGameSettingRegistry;

/** Why a setting broadcast a change. */
enum class EGameSettingChangeReason : uint8
{
	Change,
	DependencyChanged,
	ResetToDefault,
	RestoreToInitial
};

/**
 * One row of the settings UI. Concrete kinds: UGameSettingCollection (a group or page),
 * UGameSettingValueDiscrete / UGameSettingValueScalar (values), UGameSettingAction (buttons).
 * Created and registered by a UGameSettingRegistry subclass.
 */
UCLASS(MinimalAPI, Abstract, BlueprintType)
class UGameSetting : public UObject
{
	GENERATED_BODY()

public:
	DECLARE_EVENT_TwoParams(UGameSetting, FOnSettingChanged, UGameSetting* /*Setting*/, EGameSettingChangeReason /*Reason*/);
	DECLARE_EVENT_OneParam(UGameSetting, FOnSettingEditConditionChanged, UGameSetting* /*Setting*/);

	FOnSettingChanged OnSettingChangedEvent;
	FOnSettingEditConditionChanged OnSettingEditConditionChangedEvent;

	UFUNCTION(BlueprintCallable, Category = Settings)
	FName GetDevName() const { return DevName; }
	void SetDevName(const FName& Value) { DevName = Value; }

	UFUNCTION(BlueprintCallable, Category = Settings)
	FText GetDisplayName() const { return DisplayName; }
	void SetDisplayName(const FText& Value) { DisplayName = Value; }

	UFUNCTION(BlueprintCallable, Category = Settings)
	FText GetDescriptionRichText() const { return DescriptionRichText; }
	void SetDescriptionRichText(const FText& Value) { DescriptionRichText = Value; }

	UFUNCTION(BlueprintCallable, Category = Settings)
	FText GetWarningRichText() const { return WarningRichText; }
	void SetWarningRichText(const FText& Value) { WarningRichText = Value; }

	UFUNCTION(BlueprintCallable, Category = Settings)
	UGameSetting* GetSettingParent() const { return SettingParent; }
	void SetSettingParent(UGameSetting* InParent) { SettingParent = InParent; }

	ULocalPlayer* GetOwningLocalPlayer() const { return LocalPlayer; }
	UGameSettingRegistry* GetOwningRegistry() const { return OwningRegistry; }
	void SetRegistry(UGameSettingRegistry* InRegistry) { OwningRegistry = InRegistry; }

	/** Adds a rule that can hide / disable / kill this setting. */
	GAMESETTINGS_API void AddEditCondition(const TSharedRef<FGameSettingEditCondition>& InEditCondition);

	/** When DependencySetting changes, this setting re-evaluates its edit state and broadcasts DependencyChanged. */
	GAMESETTINGS_API void AddEditDependency(UGameSetting* DependencySetting);

	/** Binds to LocalPlayer; called by the registry. */
	GAMESETTINGS_API void Initialize(ULocalPlayer* InLocalPlayer);

	/** True once the setting's data is available (async sources may take a while). */
	virtual bool IsReady() const { return bReady; }

	/** Re-evaluates edit conditions and broadcasts if the state changed. */
	GAMESETTINGS_API void RefreshEditableState(bool bNotifyEditConditionsChanged = true);

	const FGameSettingEditableState& GetEditState() const { return EditableStateCache; }

	/** Child settings (collections override). */
	virtual TArray<UGameSetting*> GetChildSettings() { return TArray<UGameSetting*>(); }

	/** Called after the player commits changes (the screen's Apply). */
	GAMESETTINGS_API virtual void Apply();

	//~ Begin UObject interface
	GAMESETTINGS_API virtual UWorld* GetWorld() const override;
	//~ End UObject interface

protected:
	/** Subclass hook after Initialize; call StartupComplete() (now or later) when ready. */
	GAMESETTINGS_API virtual void OnInitialized();
	GAMESETTINGS_API void StartupComplete();

	/** Subclass hook to add state beyond the edit conditions. */
	virtual void OnGatherEditState(FGameSettingEditableState& InOutEditState) const {}

	GAMESETTINGS_API void NotifySettingChanged(EGameSettingChangeReason Reason);
	GAMESETTINGS_API virtual void OnSettingChanged(EGameSettingChangeReason Reason) {}
	GAMESETTINGS_API void HandleEditDependencyChanged(UGameSetting* DependencySetting, EGameSettingChangeReason Reason);

	FGameSettingEditableState ComputeEditableState() const;

	UPROPERTY(Transient)
	TObjectPtr<ULocalPlayer> LocalPlayer;

	UPROPERTY(Transient)
	TObjectPtr<UGameSetting> SettingParent;

	UPROPERTY(Transient)
	TObjectPtr<UGameSettingRegistry> OwningRegistry;

	FName DevName;
	FText DisplayName;
	FText DescriptionRichText;
	FText WarningRichText;

	TArray<TSharedRef<FGameSettingEditCondition>> EditConditions;
	FGameSettingEditableState EditableStateCache;

	bool bReady = false;
	bool bOnSettingChangedEventGuard = false;
};
