// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "GameFramework/AsyncAction_ListenForGameplayMessage.h"

#include "Engine/Engine.h"
#include "Engine/World.h"
#include "UObject/ScriptMacros.h"
#include "UObject/Stack.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(AsyncAction_ListenForGameplayMessage)

UAsyncAction_ListenForGameplayMessage* UAsyncAction_ListenForGameplayMessage::ListenForGameplayMessages(UObject* WorldContextObject, FGameplayTag Channel, UScriptStruct* PayloadType, EGameplayMessageMatch MatchType)
{
	UWorld* World = GEngine->GetWorldFromContextObject(WorldContextObject, EGetWorldErrorMode::LogAndReturnNull);
	if (World == nullptr)
	{
		return nullptr;
	}

	UAsyncAction_ListenForGameplayMessage* Action = NewObject<UAsyncAction_ListenForGameplayMessage>();
	Action->WorldPtr = World;
	Action->ChannelToRegister = Channel;
	Action->MessageStructType = PayloadType;
	Action->MessageMatchType = MatchType;
	Action->RegisterWithGameInstance(World);
	return Action;
}

void UAsyncAction_ListenForGameplayMessage::Activate()
{
	UWorld* World = WorldPtr.Get();
	if (World != nullptr && UGameplayMessageSubsystem::HasInstance(World))
	{
		TWeakObjectPtr<UAsyncAction_ListenForGameplayMessage> WeakThis(this);
		ListenerHandle = UGameplayMessageSubsystem::Get(World).RegisterListenerInternal(
			ChannelToRegister,
			[WeakThis](FGameplayTag Channel, const UScriptStruct* StructType, const void* Payload)
			{
				if (UAsyncAction_ListenForGameplayMessage* StrongThis = WeakThis.Get())
				{
					StrongThis->HandleMessageReceived(Channel, StructType, Payload);
				}
			},
			MessageStructType.Get(),
			MessageMatchType);
		return;
	}

	SetReadyToDestroy();
}

void UAsyncAction_ListenForGameplayMessage::SetReadyToDestroy()
{
	ListenerHandle.Unregister();
	Super::SetReadyToDestroy();
}

void UAsyncAction_ListenForGameplayMessage::HandleMessageReceived(FGameplayTag Channel, const UScriptStruct* StructType, const void* Payload)
{
	const UScriptStruct* Expected = MessageStructType.Get();
	if (Expected == nullptr || StructType->IsChildOf(Expected))
	{
		ReceivedMessagePayloadPtr = Payload;
		OnMessageReceived.Broadcast(this, Channel);
		ReceivedMessagePayloadPtr = nullptr;
	}

	// Nobody is bound any more (the owning graph went away): stop listening.
	if (!OnMessageReceived.IsBound())
	{
		SetReadyToDestroy();
	}
}

DEFINE_FUNCTION(UAsyncAction_ListenForGameplayMessage::execGetPayload)
{
	Stack.MostRecentPropertyAddress = nullptr;
	Stack.StepCompiledIn<FStructProperty>(nullptr);
	void* OutPayloadPtr = Stack.MostRecentPropertyAddress;
	FStructProperty* OutPayloadProperty = CastField<FStructProperty>(Stack.MostRecentProperty);

	P_FINISH;

	bool bSuccess = false;
	const UScriptStruct* Expected = P_THIS->MessageStructType.Get();
	if (OutPayloadProperty != nullptr && OutPayloadProperty->Struct != nullptr && OutPayloadPtr != nullptr
		&& P_THIS->ReceivedMessagePayloadPtr != nullptr
		&& (Expected == nullptr || OutPayloadProperty->Struct == Expected))
	{
		OutPayloadProperty->Struct->CopyScriptStruct(OutPayloadPtr, P_THIS->ReceivedMessagePayloadPtr);
		bSuccess = true;
	}

	*(bool*)RESULT_PARAM = bSuccess;
}
