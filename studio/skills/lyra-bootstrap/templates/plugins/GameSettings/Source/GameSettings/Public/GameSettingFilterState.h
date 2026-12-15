// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "CoreMinimal.h"

class ULocalPlayer;
class UGameSetting;

/** Whether a setting is shown, enabled and resettable right now, and why not. */
class GAMESETTINGS_API FGameSettingEditableState
{
public:
	bool IsVisible() const { return bVisible; }
	bool IsEnabled() const { return bEnabled; }
	bool IsResetable() const { return bResetable; }
	bool IsKilled() const { return bKilled; }

	const TArray<FText>& GetDisabledReasons() const { return DisabledReasons; }
	const TArray<FName>& GetHiddenReasons() const { return HiddenReasons; }

	/** Hides the row; DevReason is for debugging only. */
	void Hide(const FString& DevReason);

	/** Greys the row out; Reason is shown to the player. */
	void Disable(const FText& Reason);

	/** The row cannot be reset to its default. */
	void UnableToReset() { bResetable = false; }

	/** Removes the row entirely (it never applies on this platform / for this player). */
	void Kill(const FString& DevReason);

private:
	TArray<FText> DisabledReasons;
	TArray<FName> HiddenReasons;
	bool bVisible = true;
	bool bEnabled = true;
	bool bResetable = true;
	bool bKilled = false;
};

/** A rule that hides, disables or kills a setting. Add with UGameSetting::AddEditCondition. */
class GAMESETTINGS_API FGameSettingEditCondition : public TSharedFromThis<FGameSettingEditCondition>
{
public:
	virtual ~FGameSettingEditCondition() = default;

	/** Called once when the setting is initialized for LocalPlayer. */
	virtual void Initialize(const ULocalPlayer* InLocalPlayer) {}

	/** Adjusts InOutEditState for LocalPlayer. */
	virtual void GatherEditState(const ULocalPlayer* InLocalPlayer, FGameSettingEditableState& InOutEditState) const = 0;

	/** Called when the owning setting applies a change. */
	virtual void SettingChanged(const ULocalPlayer* LocalPlayer, UGameSetting* Setting) const {}

	/** Debug description. */
	virtual FString ToString() const { return FString(); }
};
