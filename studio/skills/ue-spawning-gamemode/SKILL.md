---
name: ue-spawning-gamemode
description: GameMode-driven spawning and data-driven content (ActionRoguelike model). Triggers on spawn director, waves, weighted random from a DataTable, RandomStream, EQS spawn points, Asset Manager, PrimaryDataAsset, async load. 中文触发：刷怪/波次/生成逻辑/加权随机/异步加载配置。
user-invocable: true
metadata:
  version: 1.0.0
  source: ActionRoguelike (UE 5.6) / Core + GameRules
  argument-hint: '[spawning question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-spawning-gamemode/SKILL.md
---

> **DSH invocation:** `/ue-spawning-gamemode [spawning question]`

# UE Spawning & Data-Driven GameMode

You are an expert at building a GameMode that spawns content over time using a **spend
economy**, **weighted DataTable selection**, **EQS placement**, and **async-loaded
DataAssets**. This is the ActionRoguelike bot-spawning pipeline: the GameMode accrues
points and spends them to spawn enemies, choosing what and where from data — so designers
tune the game without touching C++.

**Build.cs**: `AIModule` (EQS), and the Asset Manager is in `Engine`. Configure primary
asset types in Project Settings → Asset Manager.

## Activation / 何时用

- Trigger —— 敌人/波次生成系统、生成导演、信用点经济、加权表选择、EQS 选点、按需异步加载敌人资源
- Trigger —— 需要可重现的随机生成（回放、联机确定性）

**在 Lyra 架构里的位置**：生成导演做成由 Experience / GameFeature Action 挂到 GameState 上的组件，不写进 GameMode 子类（`ue-lyra-experiences`）。

**不适用**：GameMode 的职责划分 → `ue-gameplay-framework`；AI 行为本身 → `ue-ai-combat-behavior`。


## The pipeline

```
GameMode Tick / Timer
  → Director accrues CurrentCredits over time
  → TrySpawnMonster(Director)
      1. cap check (max alive enemies)
      2. weighted pick a row from the Director's DataTable  (RandomStream)
      3. affordability check (row.SpawnCost <= credits), deduct cost
      4. EQS query for a spawn location  (async)
  → SpawnQueryCompleted(result, row)
      5. LoadPrimaryAsset(row.MonsterId)  via Asset Manager  (async)
  → OnMonsterLoaded(id, location)
      6. SpawnActor(MonsterData->MonsterClass) + grant MonsterData->Actions
```

Each arrow that says "async" means the frame is not blocked — placement and asset loading
complete via delegates. That's what keeps spawning hitch-free.

## Spawn directors and the credit economy

A "director" is a data struct that owns a budget, a DataTable of what it can spawn, and an
EQS query for where. Multiple directors let you run parallel systems (combat enemies, loot,
events) with independent budgets.

```cpp
USTRUCT(BlueprintType)
struct FRogueDirectorData
{
    GENERATED_BODY()
    UPROPERTY(EditAnywhere) FString EditorDisplayName;
    UPROPERTY(EditAnywhere) TObjectPtr<UDataTable> MonsterTable;      // FMonsterInfoRow rows
    UPROPERTY(EditAnywhere) TObjectPtr<UEnvQuery> SpawnLocationQuery; // where to place
    float CurrentCredits = 0.f;                                       // budget accrued
    FRandomStream RandomStream_MonsterSelection;                      // seeded per run
};
```

Credits accrue over time (e.g. in `Tick` or a repeating timer); a unit only spawns if the
director can afford its `SpawnCost`, and the cost is deducted immediately. This naturally
paces difficulty: cheap units early, expensive units once the budget grows. Cap concurrent
enemies (`NrMaxEnemies`) so pooling/AI cost stays bounded.

## Deterministic runs with RandomStream

For a roguelike you often want a *reproducible* run from a seed (debugging, daily
challenges, replays). Never use global `FMath::Rand` for gameplay randomness — it isn't
reproducible or network-consistent. Seed one master `FRandomStream` from a run seed and
derive per-director streams from it:

```cpp
UPROPERTY(EditAnywhere, Category=SpawnLogic) float StartingSeed = 0;
// On StartPlay: seed the master stream, then each director's stream from it.
```

Use `Director.RandomStream_MonsterSelection.FRandRange(0, TotalWeight)` for selection so a
given seed always produces the same wave.

## Weighted DataTable selection

Define the row as an `FTableRowBase` so designers edit a spreadsheet-like table. Include a
relative `Weight`, the `SpawnCost`, a `KillReward`, and — critically — a `FPrimaryAssetId`
rather than a hard `TSubclassOf`, so the heavy monster assets aren't all force-loaded:

```cpp
USTRUCT(BlueprintType)
struct FMonsterInfoRow : public FTableRowBase
{
    GENERATED_BODY()
    UPROPERTY(EditAnywhere) FPrimaryAssetId MonsterId;   // resolved via Asset Manager
    UPROPERTY(EditAnywhere) float Weight     = 1.f;      // relative pick chance
    UPROPERTY(EditAnywhere) float SpawnCost  = 5.f;      // director credits to spawn
    UPROPERTY(EditAnywhere) float KillReward = 20.f;
};
```

Weighted pick = sum all weights, roll in `[0, total)`, walk rows accumulating until you pass
the roll:

```cpp
TArray<FMonsterInfoRow*> Rows; Table->GetAllRows("", Rows);
float Total = 0; for (auto* R : Rows) Total += R->Weight;
float Roll = Stream.FRandRange(0.f, Total);
float Acc = 0; FMonsterInfoRow* Picked = nullptr;
for (auto* R : Rows) { Acc += R->Weight; if (Roll <= Acc) { Picked = R; break; } }
```

## EQS for spawn placement (async)

Ask EQS where to put the unit — e.g. "on navmesh, near players but not too near, in view or
not." Run it async and continue in the callback, passing the chosen row along:

```cpp
FEnvQueryRequest Request(Director.SpawnLocationQuery, this);
Request.Execute(EEnvQueryRunMode::RandomBest5Pct,
    FQueryFinishedSignature::CreateUObject(this, &ThisClass::SpawnQueryCompleted, PickedRow));

void ARoguePrimaryGameMode::SpawnQueryCompleted(TSharedPtr<FEnvQueryResult> Result, FMonsterInfoRow* Row)
{
    if (!Result->IsSuccessful()) return;
    TArray<FVector> Locations; Result->GetAllAsLocations(Locations);
    if (Locations.IsValidIndex(0))
        UAssetManager::Get().LoadPrimaryAsset(Row->MonsterId, {},
            FStreamableDelegate::CreateUObject(this, &ThisClass::OnMonsterLoaded, Row->MonsterId, Locations[0]));
}
```

`RandomBest5Pct` keeps placement varied but good. See `ue-ai-navigation` for writing the
EQS generators/tests and `ue-ai-combat-behavior` for the query-context that resolves
players as the reference points.

## Async loading via the Asset Manager

The Asset Manager loads assets by `FPrimaryAssetId` on demand, so a big roster of enemies
isn't all in memory. A `UPrimaryDataAsset` advertises its id; `LoadPrimaryAsset` streams it
in and calls you back:

```cpp
void ARoguePrimaryGameMode::OnMonsterLoaded(FPrimaryAssetId LoadedId, FVector SpawnLocation)
{
    URogueMonsterData* Data = CastChecked<URogueMonsterData>(
        UAssetManager::Get().GetPrimaryAssetObject(LoadedId));   // now resident
    if (AActor* Bot = GetWorld()->SpawnActor<AActor>(Data->MonsterClass, SpawnLocation, FRotator::ZeroRotator))
    {
        URogueActionComponent* AC = URogueActionComponent::GetActionComponent(Bot);
        for (TSubclassOf<URogueAction> Ability : Data->Actions)   // data-driven grants
            AC->AddAction(Bot, Ability);
    }
}
```

The DataAsset overrides `GetPrimaryAssetId` to register itself under a type + name:

```cpp
UCLASS() class URogueMonsterData : public UPrimaryDataAsset
{
    UPROPERTY(EditDefaultsOnly) TSubclassOf<AActor> MonsterClass;
    UPROPERTY(EditDefaultsOnly) TArray<TSubclassOf<URogueAction>> Actions;   // granted on spawn
    UPROPERTY(EditDefaultsOnly) TObjectPtr<UTexture2D> Icon;                 // async-loadable for UI
    // ...mesh overlay, hit-react anims, etc.
    virtual FPrimaryAssetId GetPrimaryAssetId() const override
    { return FPrimaryAssetId("Monsters", GetFName()); }
};
```

**Bundles**: use asset bundles (the `TArray<FName>` arg to `LoadPrimaryAsset`) to load only
what a context needs — e.g. a "UI" bundle for just the icon on a menu, the full asset when
actually spawning. Soft references (`TSoftObjectPtr`, `FPrimaryAssetId`) are the key: they
let content stay unloaded until required.

## Spawn actor validity

`SpawnActor` can fail (colliding with geometry), so always null-check the result. Set an
appropriate `ESpawnActorCollisionHandlingMethod` (e.g. `AdjustIfPossibleButAlwaysSpawn`)
when you'd rather nudge than fail. On the server only — spawning is authoritative; the
actor replicates to clients (see `ue-network-replication`).

## Common mistakes

- **Global RNG for gameplay.** Breaks reproducibility and multiplayer determinism. Use a
  seeded `FRandomStream`.
- **Hard `TSubclassOf` references in the DataTable.** Force-loads every enemy. Use
  `FPrimaryAssetId` + async `LoadPrimaryAsset`.
- **Blocking synchronous loads on the spawn frame.** Causes hitches. Load async and spawn
  in the callback.
- **Not deducting/capping credits.** Runaway spawns; deduct cost on commit and cap alive
  count.
- **Ignoring `SpawnActor` returning null.** Colliding spawns silently vanish; validate and
  choose a collision-handling method.
- **Spawning on clients.** Spawn on the server; let replication propagate.

## Verification Checklist

- [ ] gameplay 随机用 **`FRandomStream`** 且种子可记录，**没有用全局 RNG** —— 全局 RNG 破坏可重现性与联机确定性
- [ ] DataTable 里敌人类用 `TSoftClassPtr`，**不是硬 `TSubclassOf`**（后者会强制加载全部敌人）
- [ ] 资源异步加载后再生成，**生成帧没有同步阻塞加载**
- [ ] 信用点在提交时扣除，且有存活数量上限 —— 漏了会失控刷怪
- [ ] EQS 选点走异步查询，回调里校验查询与请求者仍有效
- [ ] 生成前校验目标位置有效（正文 §Spawn actor validity）
- [ ] 生成只在服务端


## Related skills

- `ue-ai-combat-behavior` — behavior of the spawned minions; EQS target contexts
- `ue-ai-navigation` — writing the EQS generators/tests used for placement
- `ue-action-system` — the abilities granted from `MonsterData->Actions`
- `ue-performance-optimization` — pooling spawned actors, capping tick cost at scale
- `ue-cpp-foundations` — `FStreamableManager`, delegates, `FPrimaryAssetId`, DataAssets
