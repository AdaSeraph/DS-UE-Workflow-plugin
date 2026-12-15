// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "UI/Subsystem/{{PREFIX}}UIMessaging.h"

#include "CommonLocalPlayer.h"
#include "Messaging/CommonGameDialog.h"
#include "PrimaryGameLayout.h"
#include "{{PREFIX}}GameplayTags.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME({{PREFIX}}UIMessaging)

void U{{PREFIX}}UIMessaging::Initialize(FSubsystemCollectionBase& Collection)
{
	Super::Initialize(Collection);
	ConfirmationDialogClassPtr = ConfirmationDialogClass.LoadSynchronous();
	ErrorDialogClassPtr = ErrorDialogClass.LoadSynchronous();
}

void U{{PREFIX}}UIMessaging::ShowConfirmation(UCommonGameDialogDescriptor* DialogDescriptor, FCommonMessagingResultDelegate ResultCallback)
{
	if (!PushDialog(ConfirmationDialogClassPtr, DialogDescriptor, ResultCallback))
	{
		Super::ShowConfirmation(DialogDescriptor, ResultCallback);
	}
}

void U{{PREFIX}}UIMessaging::ShowError(UCommonGameDialogDescriptor* DialogDescriptor, FCommonMessagingResultDelegate ResultCallback)
{
	if (!PushDialog(ErrorDialogClassPtr, DialogDescriptor, ResultCallback))
	{
		Super::ShowError(DialogDescriptor, ResultCallback);
	}
}

bool U{{PREFIX}}UIMessaging::PushDialog(TSubclassOf<UCommonGameDialog> DialogClass, UCommonGameDialogDescriptor* DialogDescriptor, FCommonMessagingResultDelegate ResultCallback)
{
	if (DialogClass == nullptr || DialogDescriptor == nullptr)
	{
		return false;
	}

	const UCommonLocalPlayer* LocalPlayer = GetLocalPlayer<UCommonLocalPlayer>();
	UPrimaryGameLayout* RootLayout = LocalPlayer ? LocalPlayer->GetRootUILayout() : nullptr;
	if (RootLayout == nullptr)
	{
		return false;
	}

	UCommonGameDialog* Dialog = RootLayout->PushWidgetToLayerStack<UCommonGameDialog>({{PREFIX}}GameplayTags::UI_Layer_Modal, DialogClass,
		[DialogDescriptor, ResultCallback](UCommonGameDialog& NewDialog)
		{
			NewDialog.SetupDialog(DialogDescriptor, ResultCallback);
		});
	return Dialog != nullptr;
}
