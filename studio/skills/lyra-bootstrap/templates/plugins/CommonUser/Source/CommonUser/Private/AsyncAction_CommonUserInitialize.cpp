// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "AsyncAction_CommonUserInitialize.h"

#include "Engine/GameInstance.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(AsyncAction_CommonUserInitialize)

UAsyncAction_CommonUserInitialize* UAsyncAction_CommonUserInitialize::InitializeForLocalPlay(UGameInstance* GameInstance, int32 LocalPlayerIndex, FInputDeviceId PrimaryInputDevice, bool bCanUseGuestLogin)
{
	UAsyncAction_CommonUserInitialize* Action = NewObject<UAsyncAction_CommonUserInitialize>();
	if (GameInstance != nullptr)
	{
		Action->Subsystem = GameInstance->GetSubsystem<UCommonUserSubsystem>();
		Action->RegisterWithGameInstance(GameInstance);
	}
	Action->Params.LocalPlayerIndex = LocalPlayerIndex;
	Action->Params.PrimaryInputDevice = PrimaryInputDevice;
	Action->Params.bCanUseGuestLogin = bCanUseGuestLogin;
	Action->Params.bCanCreateNewLocalPlayer = true;
	return Action;
}

void UAsyncAction_CommonUserInitialize::Activate()
{
	UCommonUserSubsystem* UserSubsystem = Subsystem.Get();
	if (UserSubsystem == nullptr)
	{
		OnInitializationComplete.Broadcast(nullptr, false, NSLOCTEXT("CommonUser", "NoSubsystem", "No user subsystem."), Params.RequestedPrivilege, Params.OnlineContext);
		SetReadyToDestroy();
		return;
	}

	UserSubsystem->OnUserInitializeComplete.AddDynamic(this, &ThisClass::HandleInitializationComplete);
	UserSubsystem->TryToInitializeUser(Params);
}

void UAsyncAction_CommonUserInitialize::HandleInitializationComplete(const UCommonUserInfo* UserInfo, bool bSuccess, FText Error, ECommonUserPrivilege RequestedPrivilege, ECommonUserOnlineContext OnlineContext)
{
	if (UserInfo != nullptr && UserInfo->LocalPlayerIndex != Params.LocalPlayerIndex)
	{
		return;
	}

	if (UCommonUserSubsystem* UserSubsystem = Subsystem.Get())
	{
		UserSubsystem->OnUserInitializeComplete.RemoveAll(this);
	}

	OnInitializationComplete.Broadcast(UserInfo, bSuccess, Error, RequestedPrivilege, OnlineContext);
	SetReadyToDestroy();
}
