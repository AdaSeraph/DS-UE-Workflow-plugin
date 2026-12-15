// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "CommonGameInstance.h"

#include "CommonLocalPlayer.h"
#include "CommonUserSubsystem.h"
#include "Engine/LocalPlayer.h"
#include "GameUIManagerSubsystem.h"
#include "Messaging/CommonGameDialog.h"
#include "Messaging/CommonMessagingSubsystem.h"
#include "Modules/ModuleManager.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(CommonGameInstance)

IMPLEMENT_MODULE(FDefaultModuleImpl, CommonGame)

DEFINE_LOG_CATEGORY_STATIC(LogCommonGame, Log, All);

UCommonGameInstance::UCommonGameInstance(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
}

void UCommonGameInstance::Init()
{
	Super::Init();

	if (UCommonUserSubsystem* UserSubsystem = GetSubsystem<UCommonUserSubsystem>())
	{
		UserSubsystem->OnHandleSystemMessage.AddDynamic(this, &ThisClass::HandleSystemMessage);
		UserSubsystem->OnUserInitializeComplete.AddDynamic(this, &ThisClass::HandleUserInitialized);
	}
}

int32 UCommonGameInstance::AddLocalPlayer(ULocalPlayer* NewPlayer, FPlatformUserId UserId)
{
	const int32 PlayerIndex = Super::AddLocalPlayer(NewPlayer, UserId);
	if (PlayerIndex != INDEX_NONE)
	{
		if (!PrimaryPlayer.IsValid())
		{
			PrimaryPlayer = NewPlayer;
		}

		UCommonLocalPlayer* CommonLocalPlayer = Cast<UCommonLocalPlayer>(NewPlayer);
		UGameUIManagerSubsystem* UIManager = GetSubsystem<UGameUIManagerSubsystem>();
		if (CommonLocalPlayer && UIManager)
		{
			UIManager->NotifyPlayerAdded(CommonLocalPlayer);
		}
		else if (CommonLocalPlayer == nullptr)
		{
			UE_LOG(LogCommonGame, Warning, TEXT("Local player %s is not a UCommonLocalPlayer; it gets no root UI layout. Set LocalPlayerClassName."), *GetNameSafe(NewPlayer));
		}
	}
	return PlayerIndex;
}

bool UCommonGameInstance::RemoveLocalPlayer(ULocalPlayer* ExistingPlayer)
{
	if (PrimaryPlayer == ExistingPlayer)
	{
		PrimaryPlayer.Reset();
	}

	if (UGameUIManagerSubsystem* UIManager = GetSubsystem<UGameUIManagerSubsystem>())
	{
		UIManager->NotifyPlayerDestroyed(Cast<UCommonLocalPlayer>(ExistingPlayer));
	}
	return Super::RemoveLocalPlayer(ExistingPlayer);
}

void UCommonGameInstance::HandleSystemMessage(FGameplayTag MessageType, FText Title, FText Message)
{
	ULocalPlayer* FirstPlayer = GetFirstGamePlayer();
	UCommonMessagingSubsystem* Messaging = FirstPlayer ? FirstPlayer->GetSubsystem<UCommonMessagingSubsystem>() : nullptr;
	if (Messaging && (!Title.IsEmpty() || !Message.IsEmpty()))
	{
		Messaging->ShowError(UCommonGameDialogDescriptor::CreateConfirmationOk(Title, Message));
	}
	else
	{
		UE_LOG(LogCommonGame, Warning, TEXT("System message [%s] %s: %s"), *MessageType.ToString(), *Title.ToString(), *Message.ToString());
	}
}

void UCommonGameInstance::HandleUserInitialized(const UCommonUserInfo* UserInfo, bool bSuccess, FText Error, ECommonUserPrivilege RequestedPrivilege, ECommonUserOnlineContext OnlineContext)
{
	if (!bSuccess)
	{
		UE_LOG(LogCommonGame, Warning, TEXT("User initialization failed: %s"), *Error.ToString());
	}
}
