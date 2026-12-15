// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "Engine/CancellableAsyncAction.h"
#include "GameFramework/GameplayMessageSubsystem.h"

#include "AsyncAction_ListenForGameplayMessage.generated.h"

class UScriptStruct;
class UWorld;

DECLARE_DYNAMIC_MULTICAST_DELEGATE_TwoParams(FAsyncGameplayMessageDelegate, UAsyncAction_ListenForGameplayMessage*, ProxyObject, FGameplayTag, ActualChannel);

/**
 * Blueprint node that listens on a channel until cancelled.
 *
 * Minimal-template note: Lyra wraps this in an editor-only K2 node that adds a typed Payload pin.
 * Here, call GetPayload on the ProxyObject inside OnMessageReceived and connect a variable of the
 * payload struct type.
 */
UCLASS(MinimalAPI, BlueprintType)
class UAsyncAction_ListenForGameplayMessage : public UCancellableAsyncAction
{
	GENERATED_BODY()

public:
	/** Listens on Channel for messages of PayloadType until the returned action is cancelled. */
	UFUNCTION(BlueprintCallable, Category = Messaging, meta = (WorldContext = "WorldContextObject"))
	static GAMEPLAYMESSAGERUNTIME_API UAsyncAction_ListenForGameplayMessage* ListenForGameplayMessages(UObject* WorldContextObject, FGameplayTag Channel, UScriptStruct* PayloadType, EGameplayMessageMatch MatchType = EGameplayMessageMatch::ExactMatch);

	/** Copies the message being delivered into OutPayload. Valid only inside OnMessageReceived. */
	UFUNCTION(BlueprintCallable, CustomThunk, Category = Messaging, meta = (CustomStructureParam = "OutPayload"))
	GAMEPLAYMESSAGERUNTIME_API bool GetPayload(UPARAM(ref) int32& OutPayload);

	DECLARE_FUNCTION(execGetPayload);

	//~ Begin UBlueprintAsyncActionBase interface
	GAMEPLAYMESSAGERUNTIME_API virtual void Activate() override;
	GAMEPLAYMESSAGERUNTIME_API virtual void SetReadyToDestroy() override;
	//~ End UBlueprintAsyncActionBase interface

	/** Fires for each message received. */
	UPROPERTY(BlueprintAssignable)
	FAsyncGameplayMessageDelegate OnMessageReceived;

private:
	void HandleMessageReceived(FGameplayTag Channel, const UScriptStruct* StructType, const void* Payload);

	const void* ReceivedMessagePayloadPtr = nullptr;

	TWeakObjectPtr<UWorld> WorldPtr;
	FGameplayTag ChannelToRegister;
	TWeakObjectPtr<UScriptStruct> MessageStructType;
	EGameplayMessageMatch MessageMatchType = EGameplayMessageMatch::ExactMatch;

	FGameplayMessageListenerHandle ListenerHandle;
};
