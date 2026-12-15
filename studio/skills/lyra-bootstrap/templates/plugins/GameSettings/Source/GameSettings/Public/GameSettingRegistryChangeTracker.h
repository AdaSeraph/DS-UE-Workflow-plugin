// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "GameSetting.h"
#include "UObject/ObjectKey.h"

class UGameSettingRegistry;

/** Tracks which settings the player changed since the screen opened, for Apply / Cancel. */
class GAMESETTINGS_API FGameSettingRegistryChangeTracker : public FNoncopyable
{
public:
	~FGameSettingRegistryChangeTracker();

	void WatchRegistry(UGameSettingRegistry* InRegistry);
	void StopWatchingRegistry();

	/** Saves through the registry and forgets the dirty set. */
	void ApplyChanges();

	/** Puts every changed setting back to the value it had when watching started. */
	void RestoreToInitial();

	void ClearDirtyState();

	bool IsRestoringSettings() const { return bRestoringSettings; }
	bool HaveSettingsBeenChanged() const { return bSettingsChanged; }

private:
	void HandleSettingChanged(UGameSetting* Setting, EGameSettingChangeReason Reason);

	TWeakObjectPtr<UGameSettingRegistry> Registry;
	TMap<FObjectKey, TWeakObjectPtr<UGameSetting>> DirtySettings;
	FDelegateHandle ChangedHandle;
	bool bSettingsChanged = false;
	bool bRestoringSettings = false;
};
