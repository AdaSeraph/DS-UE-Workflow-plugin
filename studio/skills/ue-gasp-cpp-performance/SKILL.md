---
name: ue-gasp-cpp-performance
description: Move GASP / Motion Matching animation off the game thread; rewrite the Blueprint AnimBP as thread-safe C++. Triggers on AnimGameThreadTime, NativeThreadSafeUpdateAnimation, Property Access, hitching with many GASP characters. 中文触发：动画蓝图性能/线程安全动画更新/GASP 卡顿。
user-invocable: true
metadata:
  version: 1.1.0
  argument-hint: '[animation performance question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-gasp-cpp-performance/SKILL.md
---

> **DSH invocation:** `/ue-gasp-cpp-performance [animation performance question]`

# GASP C++ Performance (Thread-Safe Animation)

You are an expert in making Unreal Engine's Game Animation Sample (GASP) cheap enough
to run at scale, using the C++ rewrite strategy from
**CoffeeVampir3/Unreal-3rd-Person-Parkour** (a ~95% C++ rewrite of the sample).

## Activation / 何时用

- Trigger —— GASP 的蓝图 AnimBP 成为性能瓶颈，要迁到 C++
- Trigger —— 需要理解 GASP 的两条更新路径（游戏线程 vs worker 线程）与 Property Access 桥
- Trigger —— 动画线程安全告警、或 `NativeThreadSafeUpdateAnimation` 相关问题

**不适用**：GASP 的叠加/分层 → `ue-gasp-overlay-layering`；多人复制 → `ue-gasp-multiplayer-replication`。动手前先确认工程的 AnimInstance 是否**已经**是 C++ 厚实现（grep `Source/**` 里的 `UAnimInstance` 子类与 `NativeThreadSafeUpdateAnimation` 覆写）——已经是的话，本 skill 是增量优化，不是迁移，先读那个类再改。


## The Problem

Epic's GASP ships as Blueprint. Its heavy per-frame work — updating essential values,
generating the Motion Matching trajectory, updating states — hangs off
**Event Blueprint Update Animation**, which runs on the **game thread**. One hero
character is fine. Thirty or a hundred AI on screen serialize all of that anim math on
the one thread that also runs gameplay, and the frame collapses.

The fix is not "optimize the math" — it's **move the math to a worker thread** so the
cost parallelizes across cores instead of queueing behind everything else.

## Context Check

Read the project context（工程自带的 `<STUDIO>/STUDIO.md` / `AGENTS.md` 及其引用链；没有就现场从 `<UPROJECT>` 与 `Source/*/*.Build.cs` 解析，不阻塞）. Note UE version, whether the project still uses
the stock Blueprint `ABP_SandboxCharacter`, how many animated characters are expected
on screen, and current `stat anim` / `stat animation` numbers if profiling has been
done.

## Information to Gather

1. Are we profiling an existing bottleneck, or rewriting the AnimBP into C++ up front?
2. Target character count on screen (drives how much this matters)?
3. C++20 available in the toolchain? (The parkour repo uses coroutines for async traversal.)
4. Which values does the AnimGraph actually read? (Only those need to be thread-safe members.)

---

## The Two Update Paths

Every `UAnimInstance` has two update entry points. The whole optimization is about
moving work from the first to the second.

```
NativeUpdateAnimation(dt)            // GAME THREAD  — Event Blueprint Update Animation
  • safe to read the pawn, movement component, world, gameplay state
  • do the MINIMUM: copy needed values into UPROPERTY members, then stop

NativeThreadSafeUpdateAnimation(dt)  // WORKER THREAD — BlueprintThreadSafeUpdateAnimation
  • runs in parallel across characters on the task graph
  • may ONLY touch data already copied to members; no arbitrary UObject calls
  • put the expensive math here: essential values, trajectory, state selection
```

In Blueprint terms: anything under **Event Blueprint Update Animation** is game-thread;
anything under **BlueprintThreadSafeUpdateAnimation** is worker-thread. The parkour
project's core move is dragging `Update Essential Values`, `Generate Trajectory`, and
`Update States` out of the former and into the latter.

---

## Property Access — the bridge

You cannot call `TryGetPawnOwner()->GetVelocity()` from the worker thread; it is not
thread-safe. **Property Access** is UE's mechanism for safely reading owner properties
during the thread-safe update. The engine copies the accessed properties at a safe
sync point, so the worker thread reads a stable snapshot.

- In Blueprint: use a **Property Access** node (not a raw `Get Owner` → cast chain)
  inside `BlueprintThreadSafeUpdateAnimation`.
- In C++: copy the values yourself on the game thread, then read the copies:

```cpp
// Header — everything the AnimGraph/threadsafe update needs is a cached member.
UPROPERTY(Transient) TWeakObjectPtr<ACharacter> Character;
UPROPERTY(Transient) TWeakObjectPtr<UCharacterMovementComponent> Movement;

UPROPERTY(Transient, BlueprintReadOnly, Category="Essential") FVector Velocity = FVector::ZeroVector;
UPROPERTY(Transient, BlueprintReadOnly, Category="Essential") FVector Acceleration = FVector::ZeroVector;
UPROPERTY(Transient, BlueprintReadOnly, Category="Essential") float   Speed = 0.f;
UPROPERTY(Transient, BlueprintReadOnly, Category="Essential") bool    bHasVelocity = false;
```

```cpp
void UGaspAnimInstance::NativeUpdateAnimation(float DeltaSeconds)  // GAME THREAD
{
    Super::NativeUpdateAnimation(DeltaSeconds);
    if (!Character.IsValid()) { Character = Cast<ACharacter>(TryGetPawnOwner());
        if (Character.IsValid()) Movement = Character->GetCharacterMovement(); return; }

    // ONLY copy — no heavy math on this thread.
    Velocity     = Movement->Velocity;
    Acceleration = Movement->GetCurrentAcceleration();
}

void UGaspAnimInstance::NativeThreadSafeUpdateAnimation(float DeltaSeconds)  // WORKER THREAD
{
    Super::NativeThreadSafeUpdateAnimation(DeltaSeconds);
    // Heavy work, now parallelized across all characters:
    UpdateEssentialValues(DeltaSeconds);   // Speed, bHasVelocity, lean, etc.
    GenerateTrajectory(DeltaSeconds);       // Motion Matching query trajectory
    UpdateStates();                         // gait / stance / movement-state selection
}
```

The rule that keeps this correct: **the worker-thread functions read only members that
the game-thread pass already wrote.** No `GetWorld()`, no `GetOwningActor()`, no line
traces from the worker thread. If a value comes from the world, snapshot it in
`NativeUpdateAnimation` first.

---

## What the payoff looks like

Moving the essential-values / trajectory / state work off the game thread is a
structural win, not a micro-optimization: the reported `AnimGameThreadTime` for the
sample drops sharply (the parkour author cites roughly ~200µs → ~85µs on the game
thread), because per-character anim cost now spreads across worker threads instead of
serializing on the main thread. The absolute numbers depend on hardware and character
count — the point is the *shape*: game-thread time stops scaling linearly with
character count, so crowds and dense AI stop tanking the frame. Verify your own gains
with `stat anim`, `stat animation`, and Unreal Insights before and after.

---

## Async traversal with C++20 coroutines

Parkour/traversal (vault, mantle, climb) is inherently multi-step and asynchronous:
trace for a ledge, pick an animation, warp to it, wait for the montage, hand control
back. The parkour repo models this with **C++20 coroutines** so the traversal flow
reads as straight-line code instead of a delegate/timer maze.

Keep the *decision* (which traversal, target transforms) as thread-safe math where
possible, but keep anything that spawns/plays/mutates actors on the game thread — a
coroutine that co_awaits a montage still resumes on the game thread. Treat coroutines
as control-flow sugar over latent actions, not as a license to touch the world from a
worker thread.

---

## Migration Checklist (Blueprint AnimBP → C++)

1. List every variable the **AnimGraph** reads. Those become `UPROPERTY(Transient,
   BlueprintReadOnly)` members. Nothing else needs to be exposed.
2. Reparent `ABP_SandboxCharacter` to your C++ `UAnimInstance`.
3. Move value *copies* into `NativeUpdateAnimation` (game thread).
4. Move value *computation* (essential values, trajectory, states) into
   `NativeThreadSafeUpdateAnimation` (worker thread).
5. Delete the corresponding nodes from **Event Blueprint Update Animation**; leave the
   AnimGraph itself alone — it already evaluates on a worker thread.
6. Profile with `stat anim` and Unreal Insights; confirm `AnimGameThreadTime` fell.

---

## Common Mistakes

| Anti-Pattern | Fix |
|---|---|
| Heavy math under Event Blueprint Update Animation | Move it to `BlueprintThreadSafeUpdateAnimation` / `NativeThreadSafeUpdateAnimation` |
| `GetOwner()`/`GetWorld()`/traces in the thread-safe update | Snapshot into members on the game thread; read the snapshot on the worker |
| Marking the whole AnimBP "thread-safe" and hoping | Only functions that touch cached members are safe; audit each node |
| Optimizing the anim math instead of moving it | Parallelizing across cores beats shaving cycles on one thread |
| Line-tracing for foot IK on the worker thread | Foot IK traces belong in the game-thread pass (`NativeUpdateAnimation`) |
| Coroutine touching actors from a resumed worker context | Ensure latent traversal steps resume on the game thread |

---

## Build.cs

```csharp
PublicDependencyModuleNames.AddRange(new[] {
    "Core", "CoreUObject", "Engine",
    "AnimGraphRuntime", "PoseSearch",
    "MotionWarping"     // traversal warping, if used
});
// Enable C++20 for coroutine-based traversal:
// CppStandard = CppStandardVersion.Cpp20;  (in the module rules ctor)
```

---

## Verification Checklist

- [ ] 明确了每个数据项走**哪条更新路径**（游戏线程 `NativeUpdateAnimation` vs 线程安全 `NativeThreadSafeUpdateAnimation`）
- [ ] 线程安全路径里**没有任何 UObject 访问**，只读游戏线程已拷好的 POD
- [ ] Property Access 绑定的属性确实标记为线程安全可读
- [ ] 迁移后跑过正文 §Migration Checklist 全项
- [ ] 有 before/after 的实测数据（Insights 或 `stat anim`），不是「感觉快了」
- [ ] `Build.cs` 依赖按正文补齐
- [ ] 工程原有的 worker 线程段（如轨迹预测生成）未被本次改动破坏


## Related Skills

- this template's `<STUDIO>/engine-reference/unreal/gasp/community-ports.md` §2 — GASP-Refactored (Anaylan, MIT, UE 5.8): every ABP_SandboxCharacter helper ported to `UGASPAnimInstance` + proxy — read it before porting by hand.
- `ue-animation-system` — the canonical game-thread vs worker-thread AnimInstance
  contract, `FAnimInstanceProxy`, and why thread-safe updates must read cached copies.
- `ue-gasp-overlay-layering` — overlay state selection that should also run thread-safe.
- `ue-gasp-multiplayer-replication` — pairing thread-safe anim with networked GASP.
- `ue-cpp-foundations` — `UPROPERTY` specifiers, `TWeakObjectPtr`, module C++ standard.
