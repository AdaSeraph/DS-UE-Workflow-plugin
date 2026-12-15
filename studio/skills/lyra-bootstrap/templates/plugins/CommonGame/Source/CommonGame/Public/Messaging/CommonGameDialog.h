// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "CommonActivatableWidget.h"
#include "Messaging/CommonMessagingSubsystem.h"

#include "CommonGameDialog.generated.h"

/** One button on a dialog: the result it reports and an optional label override. */
USTRUCT(BlueprintType)
struct FConfirmationDialogAction
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Dialog)
	ECommonMessagingResult Result = ECommonMessagingResult::Unknown;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Dialog)
	FText OptionalDisplayText;

	bool operator==(const FConfirmationDialogAction& Other) const
	{
		return Result == Other.Result && OptionalDisplayText.EqualTo(Other.OptionalDisplayText);
	}
};

/** What a dialog says and which buttons it offers. */
UCLASS(MinimalAPI, BlueprintType)
class UCommonGameDialogDescriptor : public UObject
{
	GENERATED_BODY()

public:
	static COMMONGAME_API UCommonGameDialogDescriptor* CreateConfirmationOk(const FText& Header, const FText& Body);
	static COMMONGAME_API UCommonGameDialogDescriptor* CreateConfirmationOkCancel(const FText& Header, const FText& Body);
	static COMMONGAME_API UCommonGameDialogDescriptor* CreateConfirmationYesNo(const FText& Header, const FText& Body);
	static COMMONGAME_API UCommonGameDialogDescriptor* CreateConfirmationYesNoCancel(const FText& Header, const FText& Body);

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Dialog)
	FText Header;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Dialog)
	FText Body;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Dialog)
	TArray<FConfirmationDialogAction> ButtonActions;
};

/** Base dialog widget. The Blueprint subclass lays out Header, Body and one button per action. */
UCLASS(MinimalAPI, Abstract)
class UCommonGameDialog : public UCommonActivatableWidget
{
	GENERATED_BODY()

public:
	COMMONGAME_API virtual void SetupDialog(UCommonGameDialogDescriptor* Descriptor, FCommonMessagingResultDelegate ResultCallback);

	/** Closes the dialog without a player choice (reports Killed). */
	COMMONGAME_API virtual void KillDialog();

protected:
	/** Build the visuals from Descriptor. */
	UFUNCTION(BlueprintImplementableEvent, Category = Dialog)
	void OnSetupDialog(UCommonGameDialogDescriptor* Descriptor);

	/** Call from a button: reports Result and closes the dialog. */
	UFUNCTION(BlueprintCallable, Category = Dialog)
	COMMONGAME_API void CloseDialogWithResult(ECommonMessagingResult Result);

private:
	FCommonMessagingResultDelegate OnResultCallback;
};
