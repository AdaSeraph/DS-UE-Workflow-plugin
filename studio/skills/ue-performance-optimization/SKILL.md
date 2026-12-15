---
name: ue-performance-optimization
description: 'Runtime performance: diagnosing and fixing. Triggers on which thread is the bottleneck, GPU-bound, stat unit, Insights, ShowFlag, PSO stutter, project audit, heavy assets, Significance Manager, actor pooling, spawn hitches, tick cost, frame spikes. 中文触发：性能优化/为什么卡/哪个线程瓶颈/项目体检/哪些资源最占地方/对象池/Tick 开销/卡顿/掉帧。'
user-invocable: true
metadata:
  source: ActionRoguelike (UE 5.6) / Performance
  version: 1.3.0
  provenance: 'references/perf-diagnosis-and-audit.md ported from ueboxai/uebox resources/skills/ue-project-audit (+ performance-diagnosis, experimental-verification, report-format) @ dc7d643, merged 2026-10-21; references/scenario-performance/ from scenario-labs/skills skills/game-engines/unreal/scenario-unreal-performance @ 5a7460b, merged 2026-10-30 — record: docs/engine-reference/unreal/scenario-ue-mcp-merge.md; references/unrealxu-performance-packaging/ from UnrealXu/UnrealEngine5-Skills @ c21bb87, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md'
  upstream-license: Apache-2.0 (ueboxai/uebox); MIT (Copyright (c) 2026 Scenario Inc., scenario-labs/skills) for references/scenario-*/; MIT (Copyright (c) 2026 UnrealXu, UnrealXu/UnrealEngine5-Skills) for references/unrealxu-*/
  verified: 'upstream tools verified against UE 5.5.4; methodology sourced from Epic docs/blog, AMD GPUOpen, StraySpark, Unreal Directive; not re-verified here; references/scenario-*/ are UNVERIFIED: upstream targets UE 5.8 on macOS and ran nothing inside Unreal'
  argument-hint: '[performance question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-performance-optimization/SKILL.md
---

> **DSH invocation:** `/ue-performance-optimization [performance question]`

# UE Performance Optimization (gameplay runtime)

You are an expert at keeping Unreal Engine gameplay frame times low when the actor count
scales — hundreds of minions, thousands of projectiles. The three biggest wins in
gameplay C++ are: **tick less** (significance-based LOD), **allocate less** (pooling), and
**tick together** (aggregate ticking). Measure first with Unreal Insights / `stat game` /
`stat unit`, then apply the pattern that matches the hotspot.

**Build.cs / uproject**: enable the `SignificanceManager` plugin for the first pattern.

## Activation / 何时用

- **前置条件：先测量再优化。** 没有 profiler 数据时先按 `references/perf-diagnosis-and-audit.md` 分级、测量，再回来选模式
- Trigger —— Significance Manager、对象池、聚合 tick、分帧摊销
- Trigger —— 大量同类 Actor 导致帧率下降
- Trigger —— 「为什么卡 / 是 GPU 还是 CPU」的分级与下钻、测量纪律、在关卡副本上做对照实验、项目/关卡体检与报告 → `references/perf-diagnosis-and-audit.md`
- Trigger —— 「优化到 60 帧」「现在 38 帧」、游戏线程 / 渲染线程过长、穿行与 shader（PSO）卡顿、GC 尖峰、切镜尖峰、Lumen / Nanite / VSM / 光追 / 植被 / 人群 / Niagara 太贵、`stat unit` / ProfileGPU / Unreal Insights / TraceQuery、可扩展性与设备配置、动态分辨率与 TSR、流送预算、用前后对照抓帧证明修复 → `references/scenario-performance/`（先读 `overview.md`）
- Trigger —— 打包前检查、Incremental Cooking 与 5.8 打包注意事项 → `references/unrealxu-performance-packaging/overview.md`

**不适用**：GPU 侧瓶颈的**修法** → `ue-gpu-driven-rendering` / `ue-materials-rendering`（分级与确认仍走本 skill 的诊断参考）；动画线程 → `ue-gasp-cpp-performance`；数量级到万的实体 → `ue-mass-entity`。


## 1. Significance Manager — spend cost where the player looks

The Significance Manager scores every registered object by importance (usually distance to
the viewpoint) each frame and gives you a callback to raise/lower detail. Use it to widen
tick intervals, disable ticking, cull VFX, or downgrade behavior for far-away actors.

Wrap it in a component so any actor (even Blueprint-only) can opt in:

```cpp
UENUM() enum class ESignificanceValue : uint8 { Hidden, Lowest, Medium, Highest, Invalid };

// Register on BeginPlay:
if (USignificanceManager* SM = USignificanceManager::Get(GetWorld()))
{
    auto CalcFunc = [this](USignificanceManager::FManagedObjectInfo*, const FTransform& View) -> float
    {
        float DistSqrd = (GetOwner()->GetActorLocation() - View.GetLocation()).SizeSquared();
        return GetSignificanceByDistance(DistSqrd);      // map distance → ESignificanceValue
    };
    auto PostFunc = [this](USignificanceManager::FManagedObjectInfo* Info,
                           float Old, float New, bool bFinal)
    {
        PostSignificanceUpdate(Info, Old, New, bFinal);  // apply the LOD change
    };
    SM->RegisterObject(this, Tag, CalcFunc,
        USignificanceManager::EPostSignificanceType::Concurrent, PostFunc);
}
// UnregisterObject(this) in EndPlay.
```

Drive the mapping from a designer-editable array of distance thresholds (`{Significance,
MaxDistance}`), squared for cheap comparisons:

```cpp
float GetSignificanceByDistance(float DistSqrd) const
{
    for (const FSignificanceDistance& T : Thresholds)      // sorted near→far
        if (DistSqrd <= T.GetMaxDistSqrd()) return (float)T.Significance;
    return (float)ESignificanceValue::Lowest;              // beyond last threshold
}
```

React to changes in the post callback — this is where the savings happen:

```cpp
void PostSignificanceUpdate(..., float Old, float New, bool bFinal)
{
    if (Old == New) return;                                // no-op most frames
    ESignificanceValue S = (ESignificanceValue)New;
    switch (S)
    {
        case ESignificanceValue::Highest: SetActorTickInterval(0.0f); break;   // every frame
        case ESignificanceValue::Medium:  SetActorTickInterval(0.1f); break;   // 10 Hz
        case ESignificanceValue::Lowest:  SetActorTickInterval(0.5f); break;   // 2 Hz
        case ESignificanceValue::Hidden:  SetActorTickEnabled(false); break;
    }
    OnSignificanceChanged.Broadcast(S);                    // AnimBudget, VFX, etc. react too
}
```

`EPostSignificanceType::Concurrent` lets the post-callback run off the game thread — keep
it doing only cheap, thread-safe work (don't spawn/destroy there; queue it). Provide an
interface (`IRogueSignificanceInterface`) so an actor can override its own significance
location (e.g. use the boss's head) or value.

**What to hang off significance:** tick interval/enable, AnimationBudgetAllocator, Niagara
`SignificanceHandler`, AI service intervals, whether to run expensive perception/EQS.

## 2. Actor pooling — avoid spawn and GC hitches

`SpawnActor`/`Destroy` for high-churn actors (projectiles, impact FX, pickups) causes
allocation and later GC spikes. Pool them: reuse a hidden, dormant instance instead of
constructing a new one. Implement as a `UWorldSubsystem` plus an interface the pooled
actor uses to reset itself.

```cpp
UCLASS() class URogueActorPoolingSubsystem : public UWorldSubsystem
{
    template<class T> T* AcquireFromPool(TSubclassOf<AActor> Class, const FTransform& Xf,
                                         FActorSpawnParameters P = {})
    { return Cast<T>(AcquireFromPool_Internal(Class, Xf, P)); }
    bool ReleaseToPool(AActor* Actor);
    void PrimeActorPool(TSubclassOf<AActor> Class, int32 Amount);   // warm up at load
    static bool IsPoolingEnabled(const UObject* WorldContext);      // global toggle
protected:
    UPROPERTY() TMap<UClass*, FActorPool> AvailableActors;          // free list per class
};
```

`Acquire` pops a free instance (or spawns one if the pool is empty), moves it to the new
transform, and re-activates it. `Release` hides it, stops it ticking, and returns it to the
free list instead of destroying it. The pooled actor resets its own state through an
interface so it behaves like a fresh spawn:

```cpp
UINTERFACE() class URogueActorPoolingInterface : public UInterface { GENERATED_BODY() };
class IRogueActorPoolingInterface
{
    UFUNCTION(BlueprintNativeEvent) void PoolBeginPlay();   // called instead of BeginPlay on reuse
    UFUNCTION(BlueprintNativeEvent) void PoolEndPlay();     // called instead of Destroy on release
};
```

A pooled projectile implements `PoolBeginPlay` (re-enable collision/movement/VFX, reset
lifespan) and `PoolEndPlay` (disable collision, stop Niagara, zero velocity). Gate all of
this behind `IsPoolingEnabled` so you can A/B pooling vs. plain spawn. **Multiplayer
caveat:** reused actors keep their net GUID; validate replication carefully or restrict
pooling to cosmetic/local actors until proven stable.

## 3. Aggregate (batched) ticking — one tick to rule many

Thousands of components each with their own `TickComponent` registered to the task graph is
death by a thousand cuts (per-tick-function overhead, cache misses). Instead register a
**single** tick function on a subsystem and iterate your objects inside it — one task-graph
node, tight loop, cache-friendly.

```cpp
USTRUCT() struct FTickablesTickFunction : public FTickFunction
{
    TObjectPtr<URogueTickablesSubsystem> Target;
    virtual void ExecuteTick(float Dt, ELevelTick, ENamedThreads::Type, const FGraphEventRef&) override
    { Target->ExecuteTick(TickGroup, Dt, ...); }
};

class URogueTickablesSubsystem : public UWorldSubsystem
{
    void RegisterComponent(FActorComponentTickFunction* Fn)   { TickableComponents.Add(Fn); }
    void DeRegisterComponent(FActorComponentTickFunction* Fn) { CleanupQueue.Add(Fn); }
    void ExecuteTick(ETickingGroup Group, float Dt, ...)
    {
        for (FActorComponentTickFunction* Fn : TickableComponents) { /* run its work */ }
        FlushCleanupQueue();   // defer removals so we don't mutate during iteration
    }
    FTickablesTickFunction ComponentsTick;   // the ONE registered tick function
};
```

Disable the individual components' own tick (`PrimaryComponentTick.bCanEverTick = false`)
and have them register with the subsystem instead. Crucial detail: **never remove from the
array mid-iteration** — queue de-registrations and flush after the loop, or you'll hit
asserts when an object is destroyed during its own tick. This is the same idea Mass/ECS
formalizes; for a few thousand simple actors a hand-rolled aggregate tick is enough.

## 4. Spread deferred work across frames

For expensive one-off work triggered in bursts (e.g. many actors want to run an async
line trace, or initialize on spawn), queue it and process a budget per frame rather than
all at once. A small deferred-task subsystem holds a queue and drains N items or a time
budget each tick — smoothing a spike into a ramp. Prefer engine async APIs where they
exist (`UE::Tasks`, `AsyncLine`/`AsyncOverlap` traces, `FStreamableManager` async loads —
see `ue-spawning-gamemode`) before hand-rolling.

## Measuring (do this first)

- `stat unit` (frame/game/render/GPU ms), `stat game`, `stat gpu`.
- **Unreal Insights** with `TRACE_CPUPROFILER_EVENT_SCOPE(Name)` / `SCOPED_NAMED_EVENT`
  markers around suspect code — the codebase brackets hot paths this way.
- `dumpticks` to see how many tick functions are registered.
- Console vars to force worst case while profiling (e.g. force all objects to highest
  significance) so you measure the ceiling.

Optimize the measured hotspot; don't pool or aggregate-tick things that aren't hot.

## Common mistakes

- **Spawning/destroying in the significance post-callback** (especially when Concurrent):
  it can run off-thread. Queue actor changes for the game thread.
- **No distance thresholds set** on a significance component → it defaults to highest and
  saves nothing.
- **Pooling replicated gameplay actors carelessly** → net GUID / replication desync. Start
  with cosmetic/local actors.
- **Removing from the aggregate tick list during iteration** → crashes; use a cleanup
  queue flushed after the loop.
- **Optimizing without profiling** → effort spent on cold code. Always measure first, then
  again after, to confirm the win.
- **Leaving per-component ticks enabled** after moving work to the aggregate tick → you pay
  both costs.

## Diagnosing before fixing — the method

The patterns above assume the hotspot is known. `references/perf-diagnosis-and-audit.md` is how
to find and prove it: classify the bottleneck thread from Frame/Game/Render/GPU times, the
measurement discipline (warm-up, noise floor, alternating runs, average vs p95), false
positives (vsync, frame caps), resolution scaling and whole-category `ShowFlag` subtraction,
GPU / game-thread / render-thread branches, before/after experiments on a copy of the level,
and a project / level audit that ends in a conclusion-first report.

## Verification Checklist

- [ ] **先跑了 profiler**（Unreal Insights / `stat` 系列），优化目标是实测热点不是猜测
- [ ] 有 before/after 数据佐证改动确实有效
- [ ] significance 组件设置了距离阈值 —— **不设会默认最高档，等于没优化**
- [ ] 没有在 significance 回调（尤其 Concurrent 模式）里 spawn/destroy
- [ ] 对象池用于**非复制**或已验证 net GUID 安全的 Actor；复制 Actor 入池前确认过同步行为
- [ ] 聚合 tick 的列表在迭代期间不做删除（用延迟清理）
- [ ] 工作挪进聚合 tick 后，**原来的逐组件 tick 已关闭**（否则两份开销一起付）
- [ ] 分帧摊销的任务有明确的每帧预算上限
- [ ] 下结论前分过级（哪个线程最接近 FrameTime），每组数测过两次知道噪声底线；`ShowFlag`/cvar 改动收尾全部还原（ShowFlag 还原为 `2`）
- [ ] 「真正原因」用关卡**副本**上的隐藏/删除前后对照证明，不在原关卡做实验；报告先给一句结论，体积口径（磁盘/常驻/贴图）写明
- [ ] 修之前有一次诚实的抓帧：目标硬件上的 cooked Test / Development 包、固定场景；最长的条若是等待（idle / wait / frame-sync）不算作那条线程的工作
- [ ] 每个功能有预算并按增量测，修复用同一场景的前后抓帧证明；`references/scenario-performance/` 的 cvar 与命令已对项目 pin 的引擎核实（上游标 UNVERIFIED）
- [ ] 用到 `references/unrealxu-performance-packaging/` 里的引擎 API 前，已对项目锁定的引擎版本核实（上游自述已核实，本模板未复核：UNVERIFIED）

## Related skills

- `ue-ai-combat-behavior` — minions implement the significance interface to LOD their AI
- `ue-projectiles` — the prime pooling use case (and an experimental no-actor DOD path)
- `ue-actor-component-architecture` — tick functions, component lifecycle, subsystems
- `ue-cpp-foundations` — `TObjectPtr`, subsystems, task-graph/async basics
