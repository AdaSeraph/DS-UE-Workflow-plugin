// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "CommonUserTypes.h"
#include "CoreMinimal.h"
#include "GameplayTagContainer.h"
#include "Subsystems/GameInstanceSubsystem.h"

#include "CommonUserSubsystem.generated.h"

class UCommonUserInfo;
class ULocalPlayer;

/** One local user, created by UCommonUserSubsystem. */
UCLASS(MinimalAPI, BlueprintType)
class UCommonUserInfo : public UObject
{
	GENERATED_BODY()

public:
	/** Local player index in the game instance, or INDEX_NONE before initialization. */
	UPROPERTY(BlueprintReadOnly, Category = UserInfo)
	int32 LocalPlayerIndex = INDEX_NONE;

	/** Whether this user may become the primary player. */
	UPROPERTY(BlueprintReadOnly, Category = UserInfo)
	bool bCanBePrimaryPlayer = false;

	UPROPERTY(BlueprintReadOnly, Category = UserInfo)
	FPlatformUserId PlatformUser;

	UPROPERTY(BlueprintReadOnly, Category = UserInfo)
	FInputDeviceId PrimaryInputDevice;

	UPROPERTY(BlueprintReadOnly, Category = UserInfo)
	ECommonUserInitializationState InitializationState = ECommonUserInitializationState::Unknown;

	UFUNCTION(BlueprintCallable, Category = UserInfo)
	COMMONUSER_API bool IsLoggedIn() const;

	UFUNCTION(BlueprintCallable, Category = UserInfo)
	COMMONUSER_API bool IsDoingLogin() const;

	/** Display name; the minimal template uses "Player N". */
	UFUNCTION(BlueprintCallable, Category = UserInfo)
	COMMONUSER_API FString GetNickname() const;
};

/** Parameters for TryToInitializeUser. */
USTRUCT(BlueprintType)
struct FCommonUserInitializeParams
{
	GENERATED_BODY()

	/** Local player index to initialize (0 is the primary player, which already exists). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Default)
	int32 LocalPlayerIndex = 0;

	/** Input device that requested the user (the "press start" device). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Default)
	FInputDeviceId PrimaryInputDevice;

	/** Explicit platform user; resolved from PrimaryInputDevice when invalid. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Default)
	FPlatformUserId PlatformUser;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Default)
	ECommonUserPrivilege RequestedPrivilege = ECommonUserPrivilege::CanPlay;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Default)
	ECommonUserOnlineContext OnlineContext = ECommonUserOnlineContext::Game;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Default)
	bool bCanCreateNewLocalPlayer = true;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = Default)
	bool bCanUseGuestLogin = false;
};

DECLARE_DYNAMIC_MULTICAST_DELEGATE_FiveParams(FCommonUserOnUserInitializeCompleteMulticast, const UCommonUserInfo*, UserInfo, bool, bSuccess, FText, Error, ECommonUserPrivilege, RequestedPrivilege, ECommonUserOnlineContext, OnlineContext);
DECLARE_DYNAMIC_MULTICAST_DELEGATE_ThreeParams(FCommonUserHandleSystemMessageDelegate, FGameplayTag, MessageType, FText, TitleText, FText, BodyText);

/**
 * Turns input devices into local users and local players.
 *
 * Minimal-template note: Lyra's CommonUser also logs users into online services (OSS / OSSv2),
 * tracks privileges and hosts sessions (UCommonSessionSubsystem). Here only local play exists:
 * TryToLoginForOnlinePlay reports failure. The online story replaces this plugin's internals
 * following ue-common-user-online; the public names below stay.
 */
UCLASS(MinimalAPI, BlueprintType, Config = Engine)
class UCommonUserSubsystem : public UGameInstanceSubsystem
{
	GENERATED_BODY()

public:
	//~ Begin USubsystem interface
	COMMONUSER_API virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	COMMONUSER_API virtual void Deinitialize() override;
	//~ End USubsystem interface

	/** Fires when an initialization request finishes, successfully or not. */
	UPROPERTY(BlueprintAssignable, Category = CommonUser)
	FCommonUserOnUserInitializeCompleteMulticast OnUserInitializeComplete;

	/** Fires when a system message (error, warning) should be shown to the player. */
	UPROPERTY(BlueprintAssignable, Category = CommonUser)
	FCommonUserHandleSystemMessageDelegate OnHandleSystemMessage;

	/** Initializes LocalPlayerIndex for local play, creating the local player if needed. */
	UFUNCTION(BlueprintCallable, Category = CommonUser)
	COMMONUSER_API bool TryToInitializeForLocalPlay(int32 LocalPlayerIndex, FInputDeviceId PrimaryInputDevice, bool bCanUseGuestLogin);

	/** Online login is not part of the minimal template: reports failure through OnUserInitializeComplete. */
	UFUNCTION(BlueprintCallable, Category = CommonUser)
	COMMONUSER_API bool TryToLoginForOnlinePlay(int32 LocalPlayerIndex);

	/** General entry point used by both of the above. */
	UFUNCTION(BlueprintCallable, Category = CommonUser)
	COMMONUSER_API bool TryToInitializeUser(FCommonUserInitializeParams Params);

	/** Forgets every user except the primary one's local player. */
	UFUNCTION(BlueprintCallable, Category = CommonUser)
	COMMONUSER_API void ResetUserState();

	UFUNCTION(BlueprintCallable, BlueprintPure = false, Category = CommonUser)
	COMMONUSER_API const UCommonUserInfo* GetUserInfoForLocalPlayerIndex(int32 LocalPlayerIndex) const;

	UFUNCTION(BlueprintCallable, BlueprintPure = false, Category = CommonUser)
	COMMONUSER_API const UCommonUserInfo* GetUserInfoForPlatformUser(FPlatformUserId PlatformUser) const;

	UFUNCTION(BlueprintCallable, BlueprintPure = false, Category = CommonUser)
	COMMONUSER_API const UCommonUserInfo* GetUserInfoForInputDevice(FInputDeviceId InputDevice) const;

	UFUNCTION(BlueprintPure, Category = CommonUser)
	int32 GetMaxLocalPlayers() const { return MaxNumberOfLocalPlayers; }

	UFUNCTION(BlueprintCallable, Category = CommonUser)
	COMMONUSER_API void SetMaxLocalPlayers(int32 InMaxLocalPlayers);

	UFUNCTION(BlueprintPure, Category = CommonUser)
	COMMONUSER_API int32 GetNumLocalPlayers() const;

	/** Broadcasts OnHandleSystemMessage. */
	COMMONUSER_API void SendSystemMessage(FGameplayTag MessageType, FText TitleText, FText BodyText);

protected:
	COMMONUSER_API UCommonUserInfo* CreateLocalUserInfo(int32 LocalPlayerIndex);
	COMMONUSER_API void HandleUserInitializeFailed(const FCommonUserInitializeParams& Params, FText Error);
	COMMONUSER_API void HandleUserInitializeSucceeded(const FCommonUserInitializeParams& Params, UCommonUserInfo* UserInfo);

	/** Local users by local player index. */
	UPROPERTY()
	TMap<int32, TObjectPtr<UCommonUserInfo>> LocalUserInfos;

	/** Maximum local players (split screen). */
	UPROPERTY(Config)
	int32 MaxNumberOfLocalPlayers = 4;
};
