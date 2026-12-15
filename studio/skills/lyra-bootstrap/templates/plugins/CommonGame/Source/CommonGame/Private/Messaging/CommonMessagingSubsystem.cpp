// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "Messaging/CommonMessagingSubsystem.h"

#include "Engine/GameInstance.h"
#include "Engine/LocalPlayer.h"
#include "Messaging/CommonGameDialog.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(CommonMessagingSubsystem)

DEFINE_LOG_CATEGORY_STATIC(LogCommonMessaging, Log, All);

bool UCommonMessagingSubsystem::ShouldCreateSubsystem(UObject* Outer) const
{
	const ULocalPlayer* LocalPlayer = Cast<ULocalPlayer>(Outer);
	const UGameInstance* GameInstance = LocalPlayer ? LocalPlayer->GetGameInstance() : nullptr;
	if (GameInstance && GameInstance->IsDedicatedServerInstance())
	{
		return false;
	}

	// Only the most-derived subclass is created, so the project's class replaces this one.
	TArray<UClass*> ChildClasses;
	GetDerivedClasses(GetClass(), ChildClasses, false);
	return ChildClasses.Num() == 0;
}

void UCommonMessagingSubsystem::ShowConfirmation(UCommonGameDialogDescriptor* DialogDescriptor, FCommonMessagingResultDelegate ResultCallback)
{
	UE_LOG(LogCommonMessaging, Warning, TEXT("No messaging subclass shows dialogs; confirmation '%s' closed as Killed."),
		DialogDescriptor ? *DialogDescriptor->Header.ToString() : TEXT("<null>"));
	ResultCallback.ExecuteIfBound(ECommonMessagingResult::Killed);
}

void UCommonMessagingSubsystem::ShowError(UCommonGameDialogDescriptor* DialogDescriptor, FCommonMessagingResultDelegate ResultCallback)
{
	UE_LOG(LogCommonMessaging, Error, TEXT("No messaging subclass shows dialogs; error '%s: %s' closed as Killed."),
		DialogDescriptor ? *DialogDescriptor->Header.ToString() : TEXT("<null>"),
		DialogDescriptor ? *DialogDescriptor->Body.ToString() : TEXT(""));
	ResultCallback.ExecuteIfBound(ECommonMessagingResult::Killed);
}
