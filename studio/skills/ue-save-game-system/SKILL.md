---
name: ue-save-game-system
description: Save/load game progress and world state in C++ (ActionRoguelike model). Triggers on SaveGame subsystem, USaveGame, UPROPERTY(SaveGame), FMemoryWriter, SaveGameToSlot, persisting actors, checkpoint, saved variables not restoring. 中文触发：存档/读档/保存进度/存档恢复失败。
user-invocable: true
metadata:
  upstream-license: MIT (Copyright (c) 2026 UnrealXu, UnrealXu/UnrealEngine5-Skills) for references/unrealxu-*/
  provenance: 'references/unrealxu-save-load-replication/ from UnrealXu/UnrealEngine5-Skills @ c21bb87, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md'
  version: 1.1.0
  source: ActionRoguelike (UE 5.6) / SaveSystem
  argument-hint: '[save system question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-save-game-system/SKILL.md
---

> **DSH invocation:** `/ue-save-game-system [save system question]`

# UE SaveGame System

You are an expert at persisting game state in Unreal Engine C++. The robust pattern is a
`UGameInstanceSubsystem` that owns a `USaveGame` object, serializes any actor's
`UPROPERTY(SaveGame)` fields into a byte array, and restores them by matching actor
`FName`. This survives level reloads and app restarts, works for both player data and
placed world actors, and needs almost no per-actor boilerplate.

**Build.cs**: no extra module — `SaveGame` lives in `Engine`/`CoreUObject`.

## Activation / 何时用

- Trigger —— 存档/读档、玩家进度持久化、关卡状态保存
- Trigger —— 存档读回后数据不对、或对象引用丢失
- Trigger —— 存档结构模式与复制核对清单 → `references/unrealxu-save-load-replication/overview.md`

**不适用**：配置项持久化（`GConfig`）→ `ue-serialization-savegames` 的 config 部分；网络同步 → 复制系统（存档不是同步方案）。


## Architecture

```
URogueSaveGameSubsystem (UGameInstanceSubsystem)  ← persists across level travel
  └── URogueSaveGame (USaveGame)                   ← the serialized blob on disk
        ├── TArray<FPlayerSaveData> SavedPlayers          (credits, records, transform)
        └── TMap<FName, FActorSaveData> SavedActorMap     (per-actor bytes + transform)

FActorSaveData { FName ActorName; FTransform Transform; TArray<uint8> ByteData; }
```

Use the **GameInstance** subsystem (not World) so the save object outlives level loads —
you save on the way out and restore after the new level's actors exist.

## Marking what to save

Tag only the fields you want persisted with the `SaveGame` UPROPERTY specifier. The
archive filters on this flag, so untagged fields are ignored:

```cpp
UPROPERTY(SaveGame)
int32 CreditsAtCheckpoint;

UPROPERTY(SaveGame, BlueprintReadOnly)
bool bIsChestOpened;      // e.g. on a treasure chest actor
```

Decide which actors participate via an interface check rather than saving everything.
ActionRoguelike reuses its `RogueGameplayInterface` (any actor implementing it opts in);
a dedicated `ISaveableActor` interface is cleaner if you're starting fresh.

## Writing a save

Iterate the world, and for each opted-in actor serialize its `SaveGame` properties into a
byte array through a proxy archive. The proxy stores object/name references as strings so
they survive across sessions where raw pointers would be meaningless:

```cpp
void URogueSaveGameSubsystem::WriteSaveGame()
{
    // Player state(s) first (their own SavePlayerState fills SavedPlayers)
    AGameStateBase* GS = GetWorld()->GetGameState();
    for (APlayerState* PS : GS->PlayerArray) { CastChecked<ARoguePlayerState>(PS)->SavePlayerState(CurrentSaveGame); }

    CurrentSaveGame->SavedActorMap.Empty();
    for (AActor* Actor : TActorRange<AActor>(GetWorld()))
    {
        if (!IsValid(Actor) || !Actor->Implements<URogueGameplayInterface>())
            continue;                              // only 'savable' gameplay actors

        FActorSaveData ActorData;
        ActorData.ActorName = Actor->GetFName();   // the match key on load
        ActorData.Transform = Actor->GetActorTransform();

        FMemoryWriter MemWriter(ActorData.ByteData);
        FObjectAndNameAsStringProxyArchive Ar(MemWriter, /*bLoadIfFindFails*/ true);
        Ar.ArIsSaveGame = true;                    // <-- serialize only SaveGame-flagged props
        Actor->Serialize(Ar);                      // fills ByteData

        CurrentSaveGame->SavedActorMap.Add(Actor->GetFName(), ActorData);
    }
    UGameplayStatics::SaveGameToSlot(CurrentSaveGame, CurrentSlotName, /*UserIndex*/ 0);
    OnSaveGameWritten.Broadcast(CurrentSaveGame);
}
```

The two non-obvious lines are the whole trick: `Ar.ArIsSaveGame = true` makes
`Actor->Serialize` walk only `SaveGame` properties, and `FObjectAndNameAsStringProxyArchive`
turns object/name refs into strings so they resolve on load.

## Reading a save

Load the blob, then walk the world again and restore each actor found in the map by its
`FName`. Restore the transform for movable actors, deserialize the bytes back into the
actor's properties, and finally notify the actor so it can react (rebuild derived state,
update materials/UI):

```cpp
void URogueSaveGameSubsystem::LoadSaveGame(FString InSlotName)
{
    SetSlotName(InSlotName);
    if (!UGameplayStatics::DoesSaveGameExist(CurrentSlotName, 0))
    {
        CurrentSaveGame = CastChecked<URogueSaveGame>(
            UGameplayStatics::CreateSaveGameObject(URogueSaveGame::StaticClass()));
        return;                                    // fresh game
    }
    CurrentSaveGame = Cast<URogueSaveGame>(UGameplayStatics::LoadGameFromSlot(CurrentSlotName, 0));

    for (AActor* Actor : TActorRange<AActor>(GetWorld()))
    {
        if (!Actor->Implements<URogueGameplayInterface>()) continue;
        if (FActorSaveData* Data = CurrentSaveGame->SavedActorMap.Find(Actor->GetFName()))
        {
            Actor->SetActorTransform(Data->Transform);
            FMemoryReader MemReader(Data->ByteData);
            FObjectAndNameAsStringProxyArchive Ar(MemReader, true);
            Ar.ArIsSaveGame = true;
            Actor->Serialize(Ar);                  // bytes → properties
            IRogueGameplayInterface::Execute_OnActorLoaded(Actor);  // let it react
        }
    }
    OnSaveGameLoaded.Broadcast(CurrentSaveGame);
}
```

`OnActorLoaded` is important: a chest whose `bIsOpened` just got restored needs to swap its
mesh/disable its collision — do that in the callback, not in the setter, because the setter
runs during binary deserialization before the actor is fully set up.

## Player data and spawn transform

Players don't have a stable placed `FName`, so store them in `SavedPlayers` keyed by an
online player id (Steam/EOS) — or index for single player. Persist credits, a personal
record, and optionally the last location. On respawn, override the spawn transform:

```cpp
bool URogueSaveGameSubsystem::OverrideSpawnTransform(AController* NewPlayer)
{
    ARoguePlayerState* PS = NewPlayer->GetPlayerState<ARoguePlayerState>();
    FPlayerSaveData* Data = CurrentSaveGame->GetPlayerData(PS);
    if (Data && Data->bResumeAtTransform)
    {
        NewPlayer->GetPawn()->SetActorLocationAndRotation(Data->Location, Data->Rotation);
        return true;
    }
    return false;
}
```

Hook `HandleStartingNewPlayer`/`OverrideSpawnTransform` from the GameMode's
`HandleStartingNewPlayer`/`RestartPlayer` so restore happens right as each player enters.

Keep a **base value vs. persisted value** distinction: things re-applied on load (buffs
from equipped items) shouldn't be serialized — save the `Base` attribute, let items
re-add their `Modifier` after load (see `ue-action-system`).

## Slots and settings

Read the default slot name from a `UDeveloperSettings` config object in the subsystem's
`Initialize`, and allow the GameMode to override it (per-profile saves). `UserIndex 0` is
the standard single-user index; use it consistently for save and load.

## Common mistakes

- **Forgetting `Ar.ArIsSaveGame = true`.** Without it either nothing or *everything*
  serializes, and loads corrupt/mismatch. It's required on both writer and reader.
- **Raw `FArchive` instead of the proxy archive.** Object and name references won't
  survive a session; use `FObjectAndNameAsStringProxyArchive`.
- **Reacting in the property setter instead of `OnActorLoaded`.** During deserialization
  the actor isn't fully initialized; do side effects (mesh swap, collision) in the load
  callback.
- **Using a World subsystem.** It's destroyed on level travel; the save object must live
  on the GameInstance to bridge levels.
- **Matching actors by pointer or label.** Use `GetFName()` — stable for placed actors —
  as the map key. Runtime-spawned actors need their own scheme (spawn them on load).
- **Saving derived/transient values.** Only mark the source of truth `SaveGame`; recompute
  the rest on load.

## Verification Checklist

- [ ] 序列化时设了 **`Ar.ArIsSaveGame = true`** —— 漏了会存空或存全部
- [ ] 用了代理归档（proxy archive）而非裸 `FArchive` —— 裸的存不了对象与名称引用
- [ ] 反序列化后的反应逻辑写在 **`OnActorLoaded`**，不是属性 setter 里（反序列化期间 setter 会被逐个触发，状态不完整）
- [ ] 存档管理器**不是 World Subsystem**（关卡切换时会被销毁）
- [ ] Actor 匹配用 `GetFName()`，不是指针或显示名
- [ ] 只标记**事实来源**为 `SaveGame`，派生/瞬时值读档后重算
- [ ] 存档版本号与迁移路径存在（老存档不会直接崩）
- [ ] 用到 `references/unrealxu-save-load-replication/` 里的引擎 API 前，已对项目锁定的引擎版本核实（上游自述已核实，本模板未复核：UNVERIFIED）

## Related skills

- `ue-action-system` — Base vs. Modifier attribute split governs what to persist
- `ue-cpp-foundations` — `UPROPERTY` specifiers, interfaces, `TActorRange`, subsystems
- `ue-actor-component-architecture` — actor lifecycle and where load fits
