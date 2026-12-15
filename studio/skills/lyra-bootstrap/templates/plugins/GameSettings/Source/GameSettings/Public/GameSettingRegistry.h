// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "GameSetting.h"
#include "UObject/Object.h"

#include "GameSettingRegistry.generated.h"

class ULocalPlayer;

/**
 * Builds and owns one local player's settings tree. The project subclass creates its collections
 * in OnInitialize (one per tab: Video, Audio, Gameplay, Controls...) and persists in SaveChanges.
 */
UCLASS(MinimalAPI, Abstract, BlueprintType)
class UGameSettingRegistry : public UObject
{
	GENERATED_BODY()

public:
	DECLARE_EVENT_TwoParams(UGameSettingRegistry, FOnSettingChanged, UGameSetting* /*Setting*/, EGameSettingChangeReason /*Reason*/);
	DECLARE_EVENT_OneParam(UGameSettingRegistry, FOnSettingEditConditionChanged, UGameSetting* /*Setting*/);

	FOnSettingChanged OnSettingChangedEvent;
	FOnSettingEditConditionChanged OnSettingEditConditionChangedEvent;

	/** Builds the tree for InLocalPlayer. */
	GAMESETTINGS_API void Initialize(ULocalPlayer* InLocalPlayer);

	/** Throws the tree away and builds it again. */
	GAMESETTINGS_API virtual void Regenerate();

	/** False while settings still load asynchronously; screens wait for true. */
	GAMESETTINGS_API virtual bool IsFinishedInitializing() const;

	/** Persists every store the settings write to. */
	GAMESETTINGS_API virtual void SaveChanges();

	/** Top-level collections, in tab order. */
	const TArray<UGameSetting*>& GetTopLevelSettings() const { return ToRawPtrTArrayUnsafe(TopLevelSettings); }

	/** Every registered setting, depth first. */
	const TArray<UGameSetting*>& GetAllSettings() const { return ToRawPtrTArrayUnsafe(RegisteredSettings); }

	GAMESETTINGS_API UGameSetting* FindSettingByDevName(const FName& SettingDevName) const;

	template <typename T = UGameSetting>
	T* FindSettingByDevNameChecked(const FName& SettingDevName) const
	{
		T* Setting = Cast<T>(FindSettingByDevName(SettingDevName));
		check(Setting);
		return Setting;
	}

	ULocalPlayer* GetOwningLocalPlayer() const { return OwningLocalPlayer; }

protected:
	/** Create and RegisterSetting each top-level collection here. */
	virtual void OnInitialize(ULocalPlayer* InLocalPlayer) PURE_VIRTUAL(UGameSettingRegistry::OnInitialize, );

	/** Adds a top-level setting (usually a collection) and everything under it. */
	GAMESETTINGS_API void RegisterSetting(UGameSetting* InSetting);

	/** Registers InSetting's descendants without making them top-level. */
	GAMESETTINGS_API void RegisterInnerSettings(UGameSetting* InSetting);

	GAMESETTINGS_API virtual void HandleSettingChanged(UGameSetting* Setting, EGameSettingChangeReason Reason);
	GAMESETTINGS_API virtual void HandleSettingEditConditionsChanged(UGameSetting* Setting);

	UPROPERTY(Transient)
	TArray<TObjectPtr<UGameSetting>> TopLevelSettings;

	UPROPERTY(Transient)
	TArray<TObjectPtr<UGameSetting>> RegisteredSettings;

	UPROPERTY(Transient)
	TObjectPtr<ULocalPlayer> OwningLocalPlayer;
};
