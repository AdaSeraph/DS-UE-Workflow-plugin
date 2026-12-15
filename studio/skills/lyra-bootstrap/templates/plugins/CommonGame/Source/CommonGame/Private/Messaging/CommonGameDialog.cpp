// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "Messaging/CommonGameDialog.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(CommonGameDialog)

#define LOCTEXT_NAMESPACE "CommonGame"

namespace CommonGameDialog
{
	static UCommonGameDialogDescriptor* Make(const FText& Header, const FText& Body, std::initializer_list<ECommonMessagingResult> Results)
	{
		UCommonGameDialogDescriptor* Descriptor = NewObject<UCommonGameDialogDescriptor>();
		Descriptor->Header = Header;
		Descriptor->Body = Body;
		for (ECommonMessagingResult Result : Results)
		{
			FConfirmationDialogAction& Action = Descriptor->ButtonActions.AddDefaulted_GetRef();
			Action.Result = Result;
		}
		return Descriptor;
	}
}

UCommonGameDialogDescriptor* UCommonGameDialogDescriptor::CreateConfirmationOk(const FText& Header, const FText& Body)
{
	UCommonGameDialogDescriptor* Descriptor = CommonGameDialog::Make(Header, Body, { ECommonMessagingResult::Confirmed });
	Descriptor->ButtonActions[0].OptionalDisplayText = LOCTEXT("Ok", "Ok");
	return Descriptor;
}

UCommonGameDialogDescriptor* UCommonGameDialogDescriptor::CreateConfirmationOkCancel(const FText& Header, const FText& Body)
{
	UCommonGameDialogDescriptor* Descriptor = CommonGameDialog::Make(Header, Body, { ECommonMessagingResult::Confirmed, ECommonMessagingResult::Cancelled });
	Descriptor->ButtonActions[0].OptionalDisplayText = LOCTEXT("Ok", "Ok");
	Descriptor->ButtonActions[1].OptionalDisplayText = LOCTEXT("Cancel", "Cancel");
	return Descriptor;
}

UCommonGameDialogDescriptor* UCommonGameDialogDescriptor::CreateConfirmationYesNo(const FText& Header, const FText& Body)
{
	UCommonGameDialogDescriptor* Descriptor = CommonGameDialog::Make(Header, Body, { ECommonMessagingResult::Confirmed, ECommonMessagingResult::Declined });
	Descriptor->ButtonActions[0].OptionalDisplayText = LOCTEXT("Yes", "Yes");
	Descriptor->ButtonActions[1].OptionalDisplayText = LOCTEXT("No", "No");
	return Descriptor;
}

UCommonGameDialogDescriptor* UCommonGameDialogDescriptor::CreateConfirmationYesNoCancel(const FText& Header, const FText& Body)
{
	UCommonGameDialogDescriptor* Descriptor = CommonGameDialog::Make(Header, Body, { ECommonMessagingResult::Confirmed, ECommonMessagingResult::Declined, ECommonMessagingResult::Cancelled });
	Descriptor->ButtonActions[0].OptionalDisplayText = LOCTEXT("Yes", "Yes");
	Descriptor->ButtonActions[1].OptionalDisplayText = LOCTEXT("No", "No");
	Descriptor->ButtonActions[2].OptionalDisplayText = LOCTEXT("Cancel", "Cancel");
	return Descriptor;
}

void UCommonGameDialog::SetupDialog(UCommonGameDialogDescriptor* Descriptor, FCommonMessagingResultDelegate ResultCallback)
{
	OnResultCallback = ResultCallback;
	OnSetupDialog(Descriptor);
}

void UCommonGameDialog::KillDialog()
{
	CloseDialogWithResult(ECommonMessagingResult::Killed);
}

void UCommonGameDialog::CloseDialogWithResult(ECommonMessagingResult Result)
{
	// Unbind before calling: the callback may open another dialog that reuses this delegate type.
	FCommonMessagingResultDelegate Callback = OnResultCallback;
	OnResultCallback.Unbind();

	DeactivateWidget();
	Callback.ExecuteIfBound(Result);
}

#undef LOCTEXT_NAMESPACE
