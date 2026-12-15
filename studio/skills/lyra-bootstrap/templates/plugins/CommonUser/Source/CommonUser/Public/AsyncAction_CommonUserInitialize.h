// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "CommonUserSubsystem.h"
#include "Engine/CancellableAsyncAction.h"

#include "AsyncAction_CommonUserInitialize.generated.h"

class UGameInstance;

/** Blueprint node for "press start": initializes a local user and fires once with the result. */
UCLASS(MinimalAPI)
class UAsyncAction_CommonUserInitialize : public UCancellableAsyncAction
{
	GENERATED_BODY()

public:
	/** Initializes LocalPlayerIndex for local play from PrimaryInputDevice. */
	UFUNCTION(BlueprintCallable, Category = CommonUser, meta = (BlueprintInternalUseOnly = "true"))
	static COMMONUSER_API UAsyncAction_CommonUserInitialize* InitializeForLocalPlay(UGameInstance* GameInstance, int32 LocalPlayerIndex, FInputDeviceId PrimaryInputDevice, bool bCanUseGuestLogin);

	//~ Begin UBlueprintAsyncActionBase interface
	COMMONUSER_API virtual void Activate() override;
	//~ End UBlueprintAsyncActionBase interface

	UPROPERTY(BlueprintAssignable)
	FCommonUserOnUserInitializeCompleteMulticast OnInitializationComplete;

private:
	UFUNCTION()
	void HandleInitializationComplete(const UCommonUserInfo* UserInfo, bool bSuccess, FText Error, ECommonUserPrivilege RequestedPrivilege, ECommonUserOnlineContext OnlineContext);

	TWeakObjectPtr<UCommonUserSubsystem> Subsystem;
	FCommonUserInitializeParams Params;
};
