// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "GameSettingAction.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(GameSettingAction)

void UGameSettingAction::ExecuteAction()
{
	if (CustomAction)
	{
		CustomAction(LocalPlayer);
	}
	else if (NamedAction.IsValid())
	{
		OnExecuteNamedActionEvent.Broadcast(this, NamedAction);
	}

	if (bDirtyOnAction)
	{
		NotifySettingChanged(EGameSettingChangeReason::Change);
	}
}
