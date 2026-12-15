// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "GameFramework/GameplayMessageSubsystem.h"

#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "UObject/ScriptMacros.h"
#include "UObject/Stack.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(GameplayMessageSubsystem)

DEFINE_LOG_CATEGORY_STATIC(LogGameplayMessageSubsystem, Log, All);

void FGameplayMessageListenerHandle::Unregister()
{
	if (UGameplayMessageSubsystem* StrongSubsystem = Subsystem.Get())
	{
		StrongSubsystem->UnregisterListener(*this);
	}
	Subsystem.Reset();
	ID = 0;
}

UGameplayMessageSubsystem& UGameplayMessageSubsystem::Get(const UObject* WorldContextObject)
{
	UWorld* World = GEngine->GetWorldFromContextObject(WorldContextObject, EGetWorldErrorMode::Assert);
	check(World);
	UGameplayMessageSubsystem* Router = UGameInstance::GetSubsystem<UGameplayMessageSubsystem>(World->GetGameInstance());
	check(Router);
	return *Router;
}

bool UGameplayMessageSubsystem::HasInstance(const UObject* WorldContextObject)
{
	UWorld* World = GEngine->GetWorldFromContextObject(WorldContextObject, EGetWorldErrorMode::ReturnNull);
	return World && UGameInstance::GetSubsystem<UGameplayMessageSubsystem>(World->GetGameInstance()) != nullptr;
}

void UGameplayMessageSubsystem::Deinitialize()
{
	ListenerMap.Reset();
	Super::Deinitialize();
}

void UGameplayMessageSubsystem::BroadcastMessageInternal(FGameplayTag Channel, const UScriptStruct* StructType, const void* MessageBytes)
{
	if (!Channel.IsValid() || StructType == nullptr || MessageBytes == nullptr)
	{
		UE_LOG(LogGameplayMessageSubsystem, Warning, TEXT("BroadcastMessage ignored: invalid channel, struct type or payload (channel %s)."), *Channel.ToString());
		return;
	}

	// Walk from the broadcast channel up to its root: exact listeners hear only the first tag,
	// partial listeners hear every ancestor.
	bool bOnBroadcastChannel = true;
	for (FGameplayTag Tag = Channel; Tag.IsValid(); Tag = Tag.RequestDirectParent())
	{
		if (const TArray<FListener>* Listeners = ListenerMap.Find(Tag))
		{
			// Copy: a callback may register or unregister listeners while we iterate.
			const TArray<FListener> ListenersCopy = *Listeners;
			for (const FListener& Listener : ListenersCopy)
			{
				if (!bOnBroadcastChannel && Listener.MatchType == EGameplayMessageMatch::ExactMatch)
				{
					continue;
				}

				if (Listener.bHadValidType)
				{
					const UScriptStruct* ListenerType = Listener.ListenerStructType.Get();
					if (ListenerType == nullptr)
					{
						UE_LOG(LogGameplayMessageSubsystem, Warning, TEXT("Listener on %s expects a struct type that no longer exists; skipped."), *Tag.ToString());
						continue;
					}
					if (!StructType->IsChildOf(ListenerType))
					{
						UE_LOG(LogGameplayMessageSubsystem, Error, TEXT("Message on %s carries %s but a listener expects %s; skipped."),
							*Channel.ToString(), *StructType->GetPathName(), *ListenerType->GetPathName());
						continue;
					}
				}

				Listener.ReceivedCallback(Channel, StructType, MessageBytes);
			}
		}
		bOnBroadcastChannel = false;
	}
}

FGameplayMessageListenerHandle UGameplayMessageSubsystem::RegisterListenerInternal(FGameplayTag Channel, FMessageThunk&& Callback, const UScriptStruct* StructType, EGameplayMessageMatch MatchType)
{
	FListener& Entry = ListenerMap.FindOrAdd(Channel).AddDefaulted_GetRef();
	Entry.ReceivedCallback = MoveTemp(Callback);
	Entry.ListenerStructType = StructType;
	Entry.bHadValidType = StructType != nullptr;
	Entry.HandleID = ++LastHandleID;
	Entry.MatchType = MatchType;

	return FGameplayMessageListenerHandle(this, Channel, Entry.HandleID);
}

void UGameplayMessageSubsystem::UnregisterListener(FGameplayMessageListenerHandle Handle)
{
	if (Handle.IsValid())
	{
		UnregisterListenerInternal(Handle.Channel, Handle.ID);
	}
}

void UGameplayMessageSubsystem::UnregisterListenerInternal(FGameplayTag Channel, int32 HandleID)
{
	if (TArray<FListener>* Listeners = ListenerMap.Find(Channel))
	{
		Listeners->RemoveAll([HandleID](const FListener& Listener) { return Listener.HandleID == HandleID; });
		if (Listeners->IsEmpty())
		{
			ListenerMap.Remove(Channel);
		}
	}
}

DEFINE_FUNCTION(UGameplayMessageSubsystem::execK2_BroadcastMessage)
{
	P_GET_STRUCT(FGameplayTag, Channel);

	Stack.MostRecentPropertyAddress = nullptr;
	Stack.StepCompiledIn<FStructProperty>(nullptr);
	void* MessagePtr = Stack.MostRecentPropertyAddress;
	FStructProperty* MessageProperty = CastField<FStructProperty>(Stack.MostRecentProperty);

	P_FINISH;

	if (ensure(MessageProperty != nullptr && MessageProperty->Struct != nullptr && MessagePtr != nullptr))
	{
		P_THIS->BroadcastMessageInternal(Channel, MessageProperty->Struct, MessagePtr);
	}
}
