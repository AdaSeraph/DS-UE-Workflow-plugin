# GameplayMessageSubsystem (GameplayMessageRouter plugin)

Location: `Plugins/GameplayMessageRouter/`

Decoupled pub/sub: channel = `FGameplayTag`, payload = any `USTRUCT`. No hard references between sender and receiver — Lyra uses it for eliminations, ammo changes, quickbar changes, interaction duration, ability failure messages, etc. 发送方和接收方零耦合，只约定 tag + struct。

## API

```cpp
// Get
UGameplayMessageSubsystem& Msg = UGameplayMessageSubsystem::Get(WorldContextObject);

// Broadcast
FLyraVerbMessage Payload; // any USTRUCT
Msg.BroadcastMessage(TAG_Lyra_Elimination_Message, Payload);

// Listen (C++)
FGameplayMessageListenerHandle Handle = Msg.RegisterListener(
    TAG_Lyra_Elimination_Message, this, &UMyClass::OnElimination);
void OnElimination(FGameplayTag Channel, const FLyraVerbMessage& Payload);
// Cleanup: Handle.Unregister();

// Partial tag matching (listen to a parent tag and receive child-tag broadcasts)
Msg.RegisterListener<FMyStruct>(ParentTag, Lambda, EGameplayMessageMatch::PartialMatch);
```

BP: `Listen For Gameplay Messages` async node (`UAsyncAction_ListenForGameplayMessage`) + `Broadcast Message` (CustomThunk — accepts any struct pin).

## Lyra conventions

- Message structs live near their system: `FLyraVerbMessage` (`Source/LyraGame/Messages/LyraVerbMessage.h`) is the generic "Instigator did Verb to Target" struct (Verb tag, Instigator, Target, InstigatorTags, TargetTags, Magnitude).
- `ULyraVerbMessageReplication` / `GameplayMessageProcessor` handle replicating verb messages to clients (messages themselves are process-local; replication is explicit).
- Channel tags are defined with `UE_DEFINE_GAMEPLAY_TAG*` next to the broadcasting system.

## Gotchas

- Broadcaster and listeners must agree exactly on the struct type (checked at runtime; mismatch logs an error).
- Listener call order is not guaranteed.
- Messages are **not replicated** by default — broadcast on the machine that should react, or use an explicit replication path (see `LyraVerbMessageReplication`).
- Unregister handles on EndPlay; the handle is not a UObject and won't auto-clean.
