// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "GameSetting.h"
#include "GameplayTagContainer.h"

#include "GameSettingAction.generated.h"

/** A button row: runs a custom function or broadcasts a named action the screen handles. */
UCLASS(MinimalAPI)
class UGameSettingAction : public UGameSetting
{
	GENERATED_BODY()

public:
	DECLARE_EVENT_TwoParams(UGameSettingAction, FOnExecuteNamedAction, UGameSetting* /*Setting*/, FGameplayTag /*ActionTag*/);
	FOnExecuteNamedAction OnExecuteNamedActionEvent;

	FText GetActionText() const { return ActionText; }
	void SetActionText(const FText& Value) { ActionText = Value; }

	/** The screen receives OnExecuteNamedActionEvent with this tag (e.g. open the brightness editor). */
	void SetNamedAction(FGameplayTag InNamedAction) { NamedAction = InNamedAction; }

	/** Runs Action with the owning local player. */
	void SetCustomAction(TFunction<void(ULocalPlayer*)> InAction) { CustomAction = MoveTemp(InAction); }

	/** Marks the registry dirty when executed, so the screen offers Apply. */
	void SetDoesActionDirtySettings(bool bInDirtyOnAction) { bDirtyOnAction = bInDirtyOnAction; }

	UFUNCTION(BlueprintCallable, Category = Settings)
	GAMESETTINGS_API void ExecuteAction();

private:
	FText ActionText;
	FGameplayTag NamedAction;
	TFunction<void(ULocalPlayer*)> CustomAction;
	bool bDirtyOnAction = false;
};
