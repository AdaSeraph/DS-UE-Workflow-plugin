// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#pragma once

#include "GameplayTagContainer.h"
#include "Subsystems/GameInstanceSubsystem.h"

#include "GameplayMessageSubsystem.generated.h"

class UAsyncAction_ListenForGameplayMessage;
class UGameplayMessageSubsystem;

/** How a listener matches the channel a message is broadcast on. */
UENUM(BlueprintType)
enum class EGameplayMessageMatch : uint8
{
	/** Only messages broadcast on exactly this channel. */
	ExactMatch,

	/** Messages broadcast on this channel or any channel under it (A.B hears A.B.C). */
	PartialMatch
};

/** Handle returned when registering a listener; call Unregister() (or let the owner do it) to stop listening. */
USTRUCT(BlueprintType)
struct GAMEPLAYMESSAGERUNTIME_API FGameplayMessageListenerHandle
{
	GENERATED_BODY()

	FGameplayMessageListenerHandle() = default;

	/** Removes the listener. Safe to call more than once. */
	void Unregister();

	bool IsValid() const { return ID != 0; }

private:
	friend UGameplayMessageSubsystem;

	FGameplayMessageListenerHandle(UGameplayMessageSubsystem* InSubsystem, FGameplayTag InChannel, int32 InID)
		: Subsystem(InSubsystem), Channel(InChannel), ID(InID)
	{
	}

	UPROPERTY(Transient)
	TWeakObjectPtr<UGameplayMessageSubsystem> Subsystem;

	UPROPERTY(Transient)
	FGameplayTag Channel;

	UPROPERTY(Transient)
	int32 ID = 0;
};

/** Options for RegisterListener: match type plus the typed callback. */
template <typename FMessageStructType>
struct FGameplayMessageListenerParams
{
	EGameplayMessageMatch MatchType = EGameplayMessageMatch::ExactMatch;

	TFunction<void(FGameplayTag, const FMessageStructType&)> OnMessageReceivedCallback;

	/** Binds the callback to a member function; the object is held weakly. */
	template <typename TOwner = UObject>
	void SetMessageReceivedCallback(TOwner* Object, void (TOwner::*Function)(FGameplayTag, const FMessageStructType&))
	{
		TWeakObjectPtr<TOwner> WeakObject(Object);
		OnMessageReceivedCallback = [WeakObject, Function](FGameplayTag Channel, const FMessageStructType& Payload)
		{
			if (TOwner* StrongObject = WeakObject.Get())
			{
				(StrongObject->*Function)(Channel, Payload);
			}
		};
	}
};

/**
 * Lyra's message bus: systems broadcast USTRUCT payloads on GameplayTag channels and
 * listeners subscribe by channel, so neither side holds a reference to the other.
 *
 * Messages are local to the game instance — they are not replicated. Each listener names the
 * payload struct it expects; a broadcast with an incompatible struct is reported and skipped.
 */
UCLASS(MinimalAPI)
class UGameplayMessageSubsystem : public UGameInstanceSubsystem
{
	GENERATED_BODY()

	friend UAsyncAction_ListenForGameplayMessage;

public:
	/** The router for the game instance that owns WorldContextObject's world. Asserts if there is none. */
	static GAMEPLAYMESSAGERUNTIME_API UGameplayMessageSubsystem& Get(const UObject* WorldContextObject);

	/** True if WorldContextObject's game instance has a router. */
	static GAMEPLAYMESSAGERUNTIME_API bool HasInstance(const UObject* WorldContextObject);

	//~ Begin USubsystem interface
	GAMEPLAYMESSAGERUNTIME_API virtual void Deinitialize() override;
	//~ End USubsystem interface

	/** Broadcasts Message on Channel to every matching listener. */
	template <typename FMessageStructType>
	void BroadcastMessage(FGameplayTag Channel, const FMessageStructType& Message)
	{
		BroadcastMessageInternal(Channel, TBaseStructure<FMessageStructType>::Get(), &Message);
	}

	/** Registers a callback for messages of type FMessageStructType on Channel. */
	template <typename FMessageStructType>
	FGameplayMessageListenerHandle RegisterListener(FGameplayTag Channel, TFunction<void(FGameplayTag, const FMessageStructType&)>&& Callback, EGameplayMessageMatch MatchType = EGameplayMessageMatch::ExactMatch)
	{
		auto Thunk = [InnerCallback = MoveTemp(Callback)](FGameplayTag ActualChannel, const UScriptStruct* /*SenderStructType*/, const void* SenderPayload)
		{
			InnerCallback(ActualChannel, *reinterpret_cast<const FMessageStructType*>(SenderPayload));
		};
		return RegisterListenerInternal(Channel, MoveTemp(Thunk), TBaseStructure<FMessageStructType>::Get(), MatchType);
	}

	/** Registers a member-function callback; the object is held weakly. */
	template <typename FMessageStructType, typename TOwner = UObject>
	FGameplayMessageListenerHandle RegisterListener(FGameplayTag Channel, TOwner* Object, void (TOwner::*Function)(FGameplayTag, const FMessageStructType&))
	{
		TWeakObjectPtr<TOwner> WeakObject(Object);
		return RegisterListener<FMessageStructType>(Channel, [WeakObject, Function](FGameplayTag ActualChannel, const FMessageStructType& Payload)
		{
			if (TOwner* StrongObject = WeakObject.Get())
			{
				(StrongObject->*Function)(ActualChannel, Payload);
			}
		});
	}

	/** Registers a listener described by Params. */
	template <typename FMessageStructType>
	FGameplayMessageListenerHandle RegisterListener(FGameplayTag Channel, FGameplayMessageListenerParams<FMessageStructType>& Params)
	{
		if (!Params.OnMessageReceivedCallback)
		{
			return FGameplayMessageListenerHandle();
		}
		TFunction<void(FGameplayTag, const FMessageStructType&)> Callback = Params.OnMessageReceivedCallback;
		return RegisterListener<FMessageStructType>(Channel, MoveTemp(Callback), Params.MatchType);
	}

	/** Removes a listener. Equivalent to Handle.Unregister(). */
	GAMEPLAYMESSAGERUNTIME_API void UnregisterListener(FGameplayMessageListenerHandle Handle);

protected:
	/** Blueprint entry point: broadcasts any struct on Channel. */
	UFUNCTION(BlueprintCallable, CustomThunk, Category = Messaging, meta = (CustomStructureParam = "Message", AllowAbstract = "false", DisplayName = "Broadcast Message"))
	GAMEPLAYMESSAGERUNTIME_API void K2_BroadcastMessage(FGameplayTag Channel, const int32& Message);

	DECLARE_FUNCTION(execK2_BroadcastMessage);

private:
	using FMessageThunk = TFunction<void(FGameplayTag, const UScriptStruct*, const void*)>;

	struct FListener
	{
		FMessageThunk ReceivedCallback;
		TWeakObjectPtr<const UScriptStruct> ListenerStructType;
		bool bHadValidType = false;
		int32 HandleID = 0;
		EGameplayMessageMatch MatchType = EGameplayMessageMatch::ExactMatch;
	};

	GAMEPLAYMESSAGERUNTIME_API void BroadcastMessageInternal(FGameplayTag Channel, const UScriptStruct* StructType, const void* MessageBytes);
	GAMEPLAYMESSAGERUNTIME_API FGameplayMessageListenerHandle RegisterListenerInternal(FGameplayTag Channel, FMessageThunk&& Callback, const UScriptStruct* StructType, EGameplayMessageMatch MatchType);
	GAMEPLAYMESSAGERUNTIME_API void UnregisterListenerInternal(FGameplayTag Channel, int32 HandleID);

	TMap<FGameplayTag, TArray<FListener>> ListenerMap;

	/** Handle IDs are unique across channels for the subsystem's lifetime, so a stale handle never removes a newer listener. */
	int32 LastHandleID = 0;
};
