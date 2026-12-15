// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "Messaging/CommonMessagingSubsystem.h"

#include "{{PREFIX}}UIMessaging.generated.h"

class UCommonGameDialog;

/**
 * Shows confirmation and error dialogs on the UI.Layer.Modal layer. Dialog widget classes come
 * from config:
 *   [/Script/{{MODULE}}.{{PREFIX}}UIMessaging]
 *   ConfirmationDialogClass=/Game/UI/W_ConfirmationDialog.W_ConfirmationDialog_C
 *   ErrorDialogClass=/Game/UI/W_ConfirmationDialog.W_ConfirmationDialog_C
 */
UCLASS(Config = Game)
class {{MODULE_API}} U{{PREFIX}}UIMessaging : public UCommonMessagingSubsystem
{
	GENERATED_BODY()

public:
	//~ Begin USubsystem interface
	virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	//~ End USubsystem interface

	//~ Begin UCommonMessagingSubsystem interface
	virtual void ShowConfirmation(UCommonGameDialogDescriptor* DialogDescriptor, FCommonMessagingResultDelegate ResultCallback = FCommonMessagingResultDelegate()) override;
	virtual void ShowError(UCommonGameDialogDescriptor* DialogDescriptor, FCommonMessagingResultDelegate ResultCallback = FCommonMessagingResultDelegate()) override;
	//~ End UCommonMessagingSubsystem interface

private:
	bool PushDialog(TSubclassOf<UCommonGameDialog> DialogClass, UCommonGameDialogDescriptor* DialogDescriptor, FCommonMessagingResultDelegate ResultCallback);

	UPROPERTY(Config)
	TSoftClassPtr<UCommonGameDialog> ConfirmationDialogClass;

	UPROPERTY(Config)
	TSoftClassPtr<UCommonGameDialog> ErrorDialogClass;

	UPROPERTY(Transient)
	TSubclassOf<UCommonGameDialog> ConfirmationDialogClassPtr;

	UPROPERTY(Transient)
	TSubclassOf<UCommonGameDialog> ErrorDialogClassPtr;
};
