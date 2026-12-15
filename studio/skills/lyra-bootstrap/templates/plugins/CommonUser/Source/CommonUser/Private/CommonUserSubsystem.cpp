// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "CommonUserSubsystem.h"

#include "Engine/GameInstance.h"
#include "Engine/LocalPlayer.h"
#include "GenericPlatform/GenericPlatformInputDeviceMapper.h"
#include "Modules/ModuleManager.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(CommonUserSubsystem)

IMPLEMENT_MODULE(FDefaultModuleImpl, CommonUser)

DEFINE_LOG_CATEGORY_STATIC(LogCommonUser, Log, All);

#define LOCTEXT_NAMESPACE "CommonUser"

bool UCommonUserInfo::IsLoggedIn() const
{
	return InitializationState == ECommonUserInitializationState::LoggedInLocalOnly || InitializationState == ECommonUserInitializationState::LoggedInOnline;
}

bool UCommonUserInfo::IsDoingLogin() const
{
	return InitializationState == ECommonUserInitializationState::DoingInitialLogin;
}

FString UCommonUserInfo::GetNickname() const
{
	return FString::Printf(TEXT("Player %d"), LocalPlayerIndex + 1);
}

void UCommonUserSubsystem::Initialize(FSubsystemCollectionBase& Collection)
{
	Super::Initialize(Collection);

	// The first local player exists before any request: record it as the primary user.
	if (const ULocalPlayer* FirstPlayer = GetGameInstance()->GetFirstGamePlayer())
	{
		UCommonUserInfo* Primary = CreateLocalUserInfo(0);
		Primary->PlatformUser = FirstPlayer->GetPlatformUserId();
		Primary->PrimaryInputDevice = IPlatformInputDeviceMapper::Get().GetPrimaryInputDeviceForUser(Primary->PlatformUser);
	}
}

void UCommonUserSubsystem::Deinitialize()
{
	LocalUserInfos.Reset();
	Super::Deinitialize();
}

bool UCommonUserSubsystem::TryToInitializeForLocalPlay(int32 LocalPlayerIndex, FInputDeviceId PrimaryInputDevice, bool bCanUseGuestLogin)
{
	FCommonUserInitializeParams Params;
	Params.LocalPlayerIndex = LocalPlayerIndex;
	Params.PrimaryInputDevice = PrimaryInputDevice;
	Params.bCanUseGuestLogin = bCanUseGuestLogin;
	Params.bCanCreateNewLocalPlayer = true;
	Params.RequestedPrivilege = ECommonUserPrivilege::CanPlay;
	return TryToInitializeUser(Params);
}

bool UCommonUserSubsystem::TryToLoginForOnlinePlay(int32 LocalPlayerIndex)
{
	FCommonUserInitializeParams Params;
	Params.LocalPlayerIndex = LocalPlayerIndex;
	Params.RequestedPrivilege = ECommonUserPrivilege::CanPlayOnline;
	Params.bCanCreateNewLocalPlayer = false;
	HandleUserInitializeFailed(Params, LOCTEXT("OnlineNotAvailable", "Online play is not set up in this project yet."));
	return false;
}

bool UCommonUserSubsystem::TryToInitializeUser(FCommonUserInitializeParams Params)
{
	if (Params.RequestedPrivilege != ECommonUserPrivilege::CanPlay)
	{
		HandleUserInitializeFailed(Params, LOCTEXT("PrivilegeNotAvailable", "Only local play is available in this project."));
		return false;
	}

	if (Params.LocalPlayerIndex < 0 || Params.LocalPlayerIndex >= MaxNumberOfLocalPlayers)
	{
		HandleUserInitializeFailed(Params, LOCTEXT("InvalidIndex", "No free local player slot."));
		return false;
	}

	UGameInstance* GameInstance = GetGameInstance();
	if (!Params.PlatformUser.IsValid())
	{
		Params.PlatformUser = Params.PrimaryInputDevice.IsValid()
			? IPlatformInputDeviceMapper::Get().GetUserForInputDevice(Params.PrimaryInputDevice)
			: IPlatformInputDeviceMapper::Get().GetPrimaryPlatformUser();
	}

	ULocalPlayer* LocalPlayer = GameInstance->GetLocalPlayerByIndex(Params.LocalPlayerIndex);
	if (LocalPlayer == nullptr)
	{
		if (!Params.bCanCreateNewLocalPlayer || Params.LocalPlayerIndex != GameInstance->GetNumLocalPlayers())
		{
			HandleUserInitializeFailed(Params, LOCTEXT("CannotCreatePlayer", "Local players must be added in order."));
			return false;
		}

		FString Error;
		LocalPlayer = GameInstance->CreateLocalPlayer(Params.PlatformUser, Error, /*bSpawnPlayerController*/ true);
		if (LocalPlayer == nullptr)
		{
			HandleUserInitializeFailed(Params, FText::FromString(Error));
			return false;
		}
	}

	UCommonUserInfo* UserInfo = CreateLocalUserInfo(Params.LocalPlayerIndex);
	UserInfo->PlatformUser = Params.PlatformUser;
	UserInfo->PrimaryInputDevice = Params.PrimaryInputDevice;
	HandleUserInitializeSucceeded(Params, UserInfo);
	return true;
}

void UCommonUserSubsystem::ResetUserState()
{
	TObjectPtr<UCommonUserInfo> Primary = LocalUserInfos.FindRef(0);
	LocalUserInfos.Reset();
	if (Primary)
	{
		LocalUserInfos.Add(0, Primary);
	}
}

const UCommonUserInfo* UCommonUserSubsystem::GetUserInfoForLocalPlayerIndex(int32 LocalPlayerIndex) const
{
	return LocalUserInfos.FindRef(LocalPlayerIndex);
}

const UCommonUserInfo* UCommonUserSubsystem::GetUserInfoForPlatformUser(FPlatformUserId PlatformUser) const
{
	for (const TPair<int32, TObjectPtr<UCommonUserInfo>>& Pair : LocalUserInfos)
	{
		if (Pair.Value && Pair.Value->PlatformUser == PlatformUser)
		{
			return Pair.Value;
		}
	}
	return nullptr;
}

const UCommonUserInfo* UCommonUserSubsystem::GetUserInfoForInputDevice(FInputDeviceId InputDevice) const
{
	return GetUserInfoForPlatformUser(IPlatformInputDeviceMapper::Get().GetUserForInputDevice(InputDevice));
}

void UCommonUserSubsystem::SetMaxLocalPlayers(int32 InMaxLocalPlayers)
{
	MaxNumberOfLocalPlayers = FMath::Max(1, InMaxLocalPlayers);
}

int32 UCommonUserSubsystem::GetNumLocalPlayers() const
{
	return GetGameInstance()->GetNumLocalPlayers();
}

void UCommonUserSubsystem::SendSystemMessage(FGameplayTag MessageType, FText TitleText, FText BodyText)
{
	OnHandleSystemMessage.Broadcast(MessageType, TitleText, BodyText);
}

UCommonUserInfo* UCommonUserSubsystem::CreateLocalUserInfo(int32 LocalPlayerIndex)
{
	TObjectPtr<UCommonUserInfo>& Slot = LocalUserInfos.FindOrAdd(LocalPlayerIndex);
	if (Slot == nullptr)
	{
		Slot = NewObject<UCommonUserInfo>(this);
		Slot->LocalPlayerIndex = LocalPlayerIndex;
		Slot->bCanBePrimaryPlayer = LocalPlayerIndex == 0;
	}
	Slot->InitializationState = ECommonUserInitializationState::LoggedInLocalOnly;
	return Slot;
}

void UCommonUserSubsystem::HandleUserInitializeFailed(const FCommonUserInitializeParams& Params, FText Error)
{
	UE_LOG(LogCommonUser, Warning, TEXT("User initialization failed for local player %d: %s"), Params.LocalPlayerIndex, *Error.ToString());
	OnUserInitializeComplete.Broadcast(LocalUserInfos.FindRef(Params.LocalPlayerIndex), false, Error, Params.RequestedPrivilege, Params.OnlineContext);
}

void UCommonUserSubsystem::HandleUserInitializeSucceeded(const FCommonUserInitializeParams& Params, UCommonUserInfo* UserInfo)
{
	OnUserInitializeComplete.Broadcast(UserInfo, true, FText::GetEmpty(), Params.RequestedPrivilege, Params.OnlineContext);
}

#undef LOCTEXT_NAMESPACE
