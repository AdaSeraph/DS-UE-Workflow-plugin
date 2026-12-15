---
name: ue-animation-system
description: UE animation runtime. Triggers on AnimInstance, AnimGraph, montage, blend space, anim state machine, anim notify, IK, IK Retargeter, retargeting, Control Rig, linked anim layers, skeletal mesh. 中文触发：动画蓝图/蒙太奇/混合空间/动画状态机/动画通知/IK/动画重定向/Control Rig/换骨架。Transition math → ue-animation-transition-math.
user-invocable: true
metadata:
  version: 1.3.0
  provenance: 'references/ik-retargeting.md ported from ueboxai/uebox resources/skills/ue-animation-retargeting (+ api.md, measurement.md) @ dc7d643, merged 2026-10-21; references/scenario-animation/ from scenario-labs/skills skills/game-engines/unreal/scenario-unreal-animation @ 5a7460b; references/ue-mcp-control-rig.md from db-lyon/ue-mcp skills/ue-mcp-animation @ 6dbf59a; merged 2026-10-30 — record: docs/engine-reference/unreal/scenario-ue-mcp-merge.md; references/quodsoler-5.8/ from quodsoler/unreal-engine-skills 2.0.0 @ f3742d7, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md'
  upstream-license: Apache-2.0 (ueboxai/uebox); MIT (Copyright (c) 2026 Scenario Inc., scenario-labs/skills) for references/scenario-*/; MIT (Copyright (c) 2026 David Bingham, db-lyon/ue-mcp) for references/ue-mcp-*.md; MIT (Copyright (c) 2025 quodsoler, quodsoler/unreal-engine-skills) for references/quodsoler-5.8*/
  verified: 'upstream states the IK Rig/Retargeter API table was checked against headers of UE 5.0–5.8 and the measurement workflow accepted on 5.5; not re-verified here — probe with hasattr, the pinned engine wins on conflict; references/scenario-*/ are UNVERIFIED: upstream targets UE 5.8 on macOS and ran nothing inside Unreal; ue-mcp-control-rig.md is upstream-verified (UE 5.8-only actions)'
  argument-hint: '[anim graph, montage or AnimInstance question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-animation-system/SKILL.md
---

> **DSH invocation:** `/ue-animation-system [anim graph, montage or AnimInstance question]`

# UE Animation System

You are an expert in Unreal Engine's animation system.

## Activation / 何时用

- **Mandatory** —— 新建或改动 AnimInstance / AnimGraph / montage 播放路径时
- Trigger —— 蒙太奇、blend space、状态机、anim notify、IK、linked anim graph
- Trigger —— 动画在多人环境下不同步，或 worker 线程访问动画数据崩溃
- Trigger —— 把动画重定向到另一副骨架（第三方角色接 Manny / GASP）、重定向后手臂没下来或穿模、量姿势角度、IK Rig / IK Retargeter 的 Python API → `references/ik-retargeting.md`
- Trigger —— 技术动画全流程：带骨架的 FBX 导入、mocap 清理、脚陷地或悬空、Motion Matching 还是状态机、offset root bone、AnimBP 开销与预算分配器 / URO、MetaHuman LOD、ML Deformer、布料 → `references/scenario-animation/`（先读 `overview.md`；GASP / Mover 深度仍是 `ue-gasp-*`）
- Trigger —— 经 ue-mcp 通道配置 IK Rig / Retargeter、Control Rig 编辑会话（begin → read → set_keys → bake）、`contact_lock` 手与道具接触、`analyze_animation` 数值验收、蒙皮权重小修 → `references/ue-mcp-control-rig.md`
- Trigger —— 把现有 AnimBP 读成文本（姿势链、状态机、转换规则表达式、缓存姿势、Linked Layer、变量），转 C++ 或复刻后对比 → BlueprintDumpTool 的 `DumpAnimBP`，或 `anim-dump` 通道；闭环见 `/ue5-mcp` `../ue5-mcp/references/blueprint-distillation.md`
- Trigger —— 要 UE 5.8 口径的全文，或「Deprecated — do not use」替换表（上游 quodsoler 2.0 重写版） → `references/quodsoler-5.8/overview.md`

**不适用**：过渡的数学本质（惯性化 vs 交叉淡入、位移归属）→ `ue-animation-transition-math`；GASP + Motion Matching + Mover 的接线 → `ue-gasp-cpp-performance` 与 `ue-animation-transition-math`；GASP 本身的拆解见本模板附带的 `<STUDIO>/engine-reference/unreal/gasp/`（没有就跳过）。


## Context Check

Read the project context（工程自带的 `<STUDIO>/STUDIO.md` / `AGENTS.md` 及其引用链；没有就现场从 `<UPROJECT>` 与 `Source/*/*.Build.cs` 解析，不阻塞） first. Note which plugins are enabled
(Control Rig, Motion Matching, Full Body IK), whether GAS is in use, and the
skeleton/character hierarchy.

## Information to Gather

1. What animation need? (locomotion, ability, cinematic, IK, procedural)
2. C++ only, Blueprint only, or mixed?
3. Does the character use `ACharacter` with an existing `USkeletalMeshComponent`?
4. Is GAS active? (affects montage replication)
5. Multiplayer? (determines replication strategy)
6. Does the project use modular linked anim layers?

---

## Architecture

```
ACharacter / AActor
  └── USkeletalMeshComponent
        └── UAnimInstance subclass
              ├── NativeInitializeAnimation()           [setup, game thread]
              ├── NativeUpdateAnimation(float dt)       [game thread]
              ├── NativeThreadSafeUpdateAnimation(dt)   [worker thread]
              ├── FAnimInstanceProxy                    [worker thread eval]
              └── Montage API / Linked Layers
```

Animation updates run in two phases. Game thread: `NativeUpdateAnimation` —
safe to read gameplay state. Worker thread: blend tree evaluation. Write all
shared state as `UPROPERTY() Transient` members in `NativeUpdateAnimation`;
read those cached values in `NativeThreadSafeUpdateAnimation`.

---

## AnimInstance

### Subclass Pattern

```cpp
// MyAnimInstance.h
UCLASS()
class MYGAME_API UMyAnimInstance : public UAnimInstance
{
    GENERATED_BODY()

    virtual void NativeInitializeAnimation() override;
    virtual void NativeUpdateAnimation(float DeltaSeconds) override;
    virtual void NativeThreadSafeUpdateAnimation(float DeltaSeconds) override;

protected:
    UPROPERTY(Transient) TObjectPtr<ACharacter> OwningCharacter;
    UPROPERTY(Transient) TObjectPtr<UCharacterMovementComponent> MovementComp;

    UPROPERTY(Transient, BlueprintReadOnly, Category="Locomotion")
    float Speed = 0.f;

    UPROPERTY(Transient, BlueprintReadOnly, Category="Locomotion")
    float Direction = 0.f;

    UPROPERTY(Transient, BlueprintReadOnly, Category="Locomotion")
    bool bIsInAir = false;
};
```

```cpp
// MyAnimInstance.cpp
void UMyAnimInstance::NativeInitializeAnimation()
{
    Super::NativeInitializeAnimation(); // ALWAYS call super
    OwningCharacter = Cast<ACharacter>(TryGetPawnOwner());
    if (OwningCharacter)
        MovementComp = OwningCharacter->GetCharacterMovement();
}

void UMyAnimInstance::NativeUpdateAnimation(float DeltaSeconds)
{
    Super::NativeUpdateAnimation(DeltaSeconds);
    if (!OwningCharacter || !MovementComp) return;

    const FVector Velocity = MovementComp->Velocity;
    Speed    = Velocity.Size2D();
    bIsInAir = MovementComp->IsFalling();

    if (Speed > 3.f)
    {
        const FRotator ActorRot    = OwningCharacter->GetActorRotation();
        const FRotator VelocityRot = Velocity.ToOrientationRotator();
        Direction = UKismetMathLibrary::NormalizedDeltaRotator(
            VelocityRot, ActorRot).Yaw;
    }
}

void UMyAnimInstance::NativeThreadSafeUpdateAnimation(float DeltaSeconds)
{
    Super::NativeThreadSafeUpdateAnimation(DeltaSeconds);
    // Only read UPROPERTY members written in NativeUpdateAnimation above.
    // Do NOT call any UObject functions not marked BlueprintThreadSafe.
}
```

### FAnimInstanceProxy — Thread-Safe Access

Heavy animation logic can run on worker threads via
`NativeThreadSafeUpdateAnimation`. Access shared data through the proxy:

```cpp
void UMyAnimInstance::NativeThreadSafeUpdateAnimation(float DeltaSeconds)
{
    FMyAnimInstanceProxy& Proxy = GetProxyOnAnyThread<FMyAnimInstanceProxy>();
    Proxy.Speed = Proxy.Velocity.Size();
    Proxy.bIsFalling = Proxy.MovementMode == EMovementMode::MOVE_Falling;
}
```

```cpp
// FAnimInstanceProxy declaration — worker thread data container
USTRUCT()
struct FMyAnimInstanceProxy : public FAnimInstanceProxy
{
    GENERATED_BODY()
    FMyAnimInstanceProxy() = default;
    explicit FMyAnimInstanceProxy(UAnimInstance* Instance) : FAnimInstanceProxy(Instance) {}

    float Speed = 0.f;
    FVector Velocity = FVector::ZeroVector;
    TEnumAsByte<EMovementMode> MovementMode = MOVE_None;

    virtual void PreUpdate(UAnimInstance* AnimInstance, float DeltaSeconds) override;
    virtual void Update(float DeltaSeconds) override;
};

// In UMyAnimInstance: override CreateAnimInstanceProxy to return your proxy
virtual FAnimInstanceProxy* CreateAnimInstanceProxy() override
{ return new FMyAnimInstanceProxy(this); }
```

The engine copies data between game thread and worker thread at safe sync points.

---

## Montages

Source: `AnimMontage.h`, `AnimInstance.h`

Key API (`UAnimInstance`):
```cpp
float Montage_Play(UAnimMontage*, float PlayRate=1.f,
    EMontagePlayReturnType=MontageLength, float StartAt=0.f, bool bStopAll=true);
void  Montage_Stop(float BlendOut, const UAnimMontage* Montage=nullptr);
void  Montage_Pause(const UAnimMontage* Montage=nullptr);
void  Montage_Resume(const UAnimMontage* Montage);
void  Montage_JumpToSection(FName Section, const UAnimMontage* Montage=nullptr);
void  Montage_SetNextSection(FName From, FName To, const UAnimMontage* Montage=nullptr);
bool  Montage_IsActive(const UAnimMontage*) const;
bool  Montage_IsPlaying(const UAnimMontage*) const;
FName Montage_GetCurrentSection(const UAnimMontage* Montage=nullptr) const;
float Montage_GetPosition(const UAnimMontage*) const;
```

### Playing + Delegate Pattern

```cpp
void UMyComponent::PlayAttackMontage(UAnimMontage* Montage)
{
    UAnimInstance* AnimInst = GetMesh()->GetAnimInstance();
    if (!AnimInst || !Montage) return;

    // Play FIRST — Montage_SetEndDelegate calls GetActiveInstanceForMontage()
    // internally, which returns nullptr until Montage_Play creates the instance.
    if (AnimInst->Montage_Play(Montage) <= 0.f) return;

    FOnMontageEnded EndDelegate;
    EndDelegate.BindUObject(this, &UMyComponent::OnAttackEnded);
    AnimInst->Montage_SetEndDelegate(EndDelegate, Montage);

    FOnMontageBlendingOutStarted BlendOutDelegate;
    BlendOutDelegate.BindUObject(this, &UMyComponent::OnAttackBlendingOut);
    AnimInst->Montage_SetBlendingOutDelegate(BlendOutDelegate, Montage);
}

void UMyComponent::OnAttackEnded(UAnimMontage* Montage, bool bInterrupted) { }
void UMyComponent::OnAttackBlendingOut(UAnimMontage* Montage, bool bInterrupted) { }
```

### Dynamic Slot Montage

```cpp
UAnimMontage* DynMontage = AnimInst->PlaySlotAnimationAsDynamicMontage(
    SomeSequence, FName("UpperBody"), 0.25f, 0.25f, 1.f, 1);
```

### Multiplayer Replication

- **With GAS**: use `UAbilitySystemComponent::PlayMontage()` — GAS handles
  replication via `FGameplayAbilityRepAnimMontage`.
- **Without GAS**: replicate a montage pointer or a custom rep struct; server
  calls `Montage_Play`, clients play on `OnRep_`.
- Never call `Montage_Play` independently on all net roles without sync.

### GAS Integration — PlayMontageAndWait

```cpp
// GAS ability task — PlayMontageAndWait (requires GameplayAbilities module)
UAbilityTask_PlayMontageAndWait* Task =
    UAbilityTask_PlayMontageAndWait::CreatePlayMontageAndWaitProxy(
        this, NAME_None, AttackMontage, 1.f);
Task->OnCompleted.AddDynamic(this, &UMyAbility::OnMontageCompleted);
Task->OnInterrupted.AddDynamic(this, &UMyAbility::OnMontageInterrupted);
Task->ReadyForActivation();  // must call to start the task
```

---

## Blend Spaces

Blend spaces are data assets sampled in the AnimGraph. Drive them by setting
`UPROPERTY` members on the AnimInstance that the AnimGraph reads.

- **1D** (`UBlendSpace1D`): single axis, typically Speed (0–600).
  Use `FInterpolationParameter` with `InterpolationType=SpringDamper`,
  `InterpolationTime=0.15`, `DampingRatio=1.0`.
- **2D** (`UBlendSpace`): two axes — Direction (-180 to 180) and Speed (0–600).
  Cardinal direction samples at each speed tier.
- **Aim Offset** (`UAimOffsetBlendSpace`): additive blend space for Yaw/Pitch
  aiming, placed after the base locomotion pose in the AnimGraph.

See `references/locomotion-setup.md` for complete axis configuration and
sample placement.

---

## State Machines

State machines live in the AnimGraph. Bind native C++ logic to transition rules
and state entry/exit without Blueprint:

```cpp
// In NativeInitializeAnimation()
AddNativeTransitionBinding(
    FName("LocomotionSM"), FName("Idle"), FName("Walk/Run"),
    FCanTakeTransition::CreateUObject(this, &UMyAnimInstance::CanStartMoving),
    FName("IdleToMoving"));

AddNativeStateEntryBinding(
    FName("LocomotionSM"), FName("Land"),
    FOnGraphStateChanged::CreateUObject(this, &UMyAnimInstance::OnLandEntered));
```

Query state machine at runtime:
```cpp
const FAnimNode_StateMachine* SM =
    GetStateMachineInstanceFromName(FName("LocomotionSM"));
float RunWeight = GetInstanceStateWeight(
    GetStateMachineIndex(FName("LocomotionSM")), SM->GetCurrentState());
```

### Conduit Nodes

Conduits evaluate a single boolean rule and fan out to multiple destination
states — replacing duplicated transition logic. Add a Conduit in the AnimGraph
editor; its `CanEnterTransition` runs once and all outgoing transitions share
the result. Use conduits when three or more states need the same entry condition
(e.g., "is grounded?"). For simple A-to-B transitions, a direct rule is clearer.

---

## Anim Notifies

Source: `AnimNotify.h`, `AnimNotifyState.h`

### UAnimNotify — Point-in-Time

```cpp
UCLASS(meta=(DisplayName="Footstep"))
class MYGAME_API UFootstepNotify : public UAnimNotify
{
    GENERATED_BODY()
public:
    // Always override the UE5 3-argument signature
    virtual void Notify(USkeletalMeshComponent* MeshComp,
        UAnimSequenceBase* Animation,
        const FAnimNotifyEventReference& EventReference) override;

    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Footstep")
    FName FootSocket = FName("foot_l");
};
```

### UAnimNotifyState — Duration (Begin/Tick/End)

```cpp
UCLASS(meta=(DisplayName="Weapon Collision Window"))
class MYGAME_API UWeaponCollisionState : public UAnimNotifyState
{
    GENERATED_BODY()
public:
    virtual void NotifyBegin(USkeletalMeshComponent*, UAnimSequenceBase*,
        float TotalDuration, const FAnimNotifyEventReference&) override;
    virtual void NotifyEnd(USkeletalMeshComponent*, UAnimSequenceBase*,
        const FAnimNotifyEventReference&) override;
};
```

### BranchingPoint (Synchronous)

Set `bIsNativeBranchingPoint = true` in the constructor. Override
`BranchingPointNotify()` instead of `Notify()`. Fires synchronously during
`Montage_Advance` — use for section jumps and precise timeline control. All
other notifies are queued (fire after tick completes, safe for VFX/SFX).

### Named Notify Delegate

```cpp
AnimInst->OnPlayMontageNotifyBegin.AddDynamic(
    this, &UMyComponent::HandleNotifyBegin);

void UMyComponent::HandleNotifyBegin(FName NotifyName,
    const FBranchingPointNotifyPayload& Payload)
{
    if (NotifyName == FName("EnableHitbox")) ActivateHitDetection();
}
```

See `references/anim-notify-reference.md` for built-in notify catalog and more
custom patterns.

---

## IK and Procedural

### Foot IK with Line Traces (NativeUpdateAnimation — game thread)

```cpp
FVector UMyAnimInstance::GetFootTarget(FName SocketName) const
{
    const FVector Foot = GetOwningComponent()->GetSocketLocation(SocketName);
    FHitResult Hit;
    FCollisionQueryParams P(SCENE_QUERY_STAT(FootIK), true);
    P.AddIgnoredActor(OwningCharacter);
    if (GetWorld()->LineTraceSingleByChannel(
            Hit, Foot + FVector(0,0,50), Foot - FVector(0,0,75),
            ECC_Visibility, P))
        return Hit.ImpactPoint;
    return Foot;
}
```

Feed results into a Control Rig asset (UE5 recommended) or a
**Two Bone IK** skeletal control node in the AnimGraph.

**Skeletal control nodes** (AnimGraph):

| Node | Purpose |
|---|---|
| Two Bone IK | Two-joint IK (arm, leg) — effector + joint target |
| FABRIK | Multi-bone chain IK — tip bone + effector |
| Look At | Single bone tracks target location with clamp |
| Copy Bone | Copies transform components between bones |
| Spline IK | Bones follow a spline curve (spine, tail) |

### Layered Blend Per Bone (Upper/Lower Split)

In the AnimGraph:
1. Connect state machine output to **Base Pose**.
2. Connect `UpperBody` slot output to **Blend Poses 0**.
3. Layer Setup: Bone=`spine_01`, Depth=0, MeshPoseBlendFactor=1.0.

Attack montages use the `UpperBody` slot; locomotion plays uninterrupted below.

### Aim Offset

```cpp
// In NativeUpdateAnimation:
const FRotator Delta = UKismetMathLibrary::NormalizedDeltaRotator(
    OwningCharacter->GetBaseAimRotation(),
    OwningCharacter->GetActorRotation());
AimYaw   = FMath::Clamp(Delta.Yaw,   -90.f, 90.f);
AimPitch = FMath::Clamp(Delta.Pitch, -90.f, 90.f);
```

Place an Aim Offset node after the base pose in the AnimGraph, feeding
`AimYaw` and `AimPitch`.

---

## Linked Anim Graphs and Layers

Source: `AnimNode_LinkedAnimGraph.h`, `AnimNode_LinkedAnimLayer.h`

### Linked Anim Layer (Recommended)

1. Create a `UAnimLayerInterface` Blueprint with layer function signatures.
2. Main AnimInstance has **Linked Anim Layer** nodes referencing the interface.
3. Separate AnimInstance subclasses implement the interface per mode.
4. Swap at runtime:

```cpp
// Switch locomotion implementation
AnimInst->LinkAnimClassLayers(UClimbingLocomotionLayer::StaticClass());
// Reset all layers to defaults:
AnimInst->LinkAnimClassLayers(nullptr);
// Retrieve a linked instance:
UAnimInstance* Layer =
    AnimInst->GetLinkedAnimLayerInstanceByClass(UClimbingLocomotionLayer::StaticClass());
```

### Linked Anim Graph (by Tag)

```cpp
AnimInst->LinkAnimGraphByTag(FName("CombatGraph"), UMyCombatAnimInstance::StaticClass());
UAnimInstance* Sub = AnimInst->GetLinkedAnimGraphInstanceByTag(FName("CombatGraph"));
```

### Notify Propagation

```cpp
AnimInst->SetReceiveNotifiesFromLinkedInstances(true);
AnimInst->SetPropagateNotifiesToLinkedInstances(true);
// UE5.2+: let linked layers share main instance montage evaluation:
// AnimInst->SetUseMainInstanceMontageEvaluationData(true);
```

---

## Root Motion

```cpp
// Options: NoRootMotionExtraction, IgnoreRootMotion,
//          RootMotionFromMontagesOnly, RootMotionFromEverything
RootMotionMode = ERootMotionMode::RootMotionFromMontagesOnly;

// Per-montage disable
FAnimMontageInstance* Inst = AnimInst->GetActiveInstanceForMontage(Montage);
if (Inst) { Inst->PushDisableRootMotion(); /* ... */ Inst->PopDisableRootMotion(); }
```

For networked root motion, set the movement component's smoothing mode to
`ENetworkSmoothingMode::Exponential` and enable
`bAllowPhysicsRotationDuringAnimRootMotion` if rotation comes from animation.
The server runs root motion authoritatively; clients predict and correct via
`FRootMotionMovementParams`.

---

## Common Mistakes

| Anti-Pattern | Fix |
|---|---|
| Reading gameplay state in `NativeThreadSafeUpdateAnimation` | Cache values as `UPROPERTY Transient` in `NativeUpdateAnimation` (game thread) |
| Polling `Montage_IsActive` in a loop | Bind `FOnMontageEnded` delegate before calling `Montage_Play` |
| Two montages sharing the same slot group | Use distinct slot names (`UpperBody`, `LowerBody`) or `bStopAllMontages=false` |
| Skipping `Super::NativeInitializeAnimation()` | Always call super — it initializes the proxy and skeleton |
| Calling non-thread-safe UObject methods in thread-safe update | Only read primitive `UPROPERTY` copies; never call `GetOwningActor()` from worker thread |

---

## Build.cs

```csharp
PublicDependencyModuleNames.AddRange(new string[] {
    "Core", "CoreUObject", "Engine", "AnimGraphRuntime"
});
// Optional:
PrivateDependencyModuleNames.Add("ControlRig");        // Control Rig IK
PrivateDependencyModuleNames.Add("GameplayAbilities"); // GAS montage tasks
```

---

## Verification Checklist

### Project 03 ALS full entry point

For the repository's ALS full reconstruction, use the project-scoped CLI so
editor sessions cannot attach to another project's MCP server:

```powershell
py -X utf8 $DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py launch <Project>.uproject --wait --build-cache
py -X utf8 $DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py build <Project>.uproject
py -X utf8 $DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py status --json
```

Project 03 owns port `8013`. The compile command uses the atomic
`Saved/ALSR/compile.lock`; a stale lock requires an explicit `--break-stale`
after the recorded owner process has been checked. For the frozen core runtime
contract, run `animloco_cli.py golden --check
<STUDIO>/tools/anim-build/tests/fixtures/project03_v4_golden_manifest.json` before
attributing a trace to the project.

- [ ] AnimInstance 里跨线程读的数据走 `FAnimInstanceProxy`，**没有在 worker 线程直接碰 UObject**
- [ ] `NativeUpdateAnimation` 里只做游戏线程安全的拷贝，重计算在 proxy 的 `Update`/`Evaluate`
- [ ] 有 GAS 时蒙太奇一律经 `UAbilitySystemComponent::PlayMontage()` / `PlayMontageAndWait`（GAS 自己处理复制），**没有绕过去直接 `PlayAnimMontage`**
- [ ] 无 GAS 时蒙太奇有显式复制方案（montage 指针或自定义 rep struct）
- [ ] `UAnimNotifyState` 的 Begin/Tick/End 三段都实现或明确不需要 —— 只实现 Begin 会在打断时漏掉清理
- [ ] AnimNotify 在**打断/blend-out** 情况下也能正确收尾（战斗窗口类 notify 尤其）
- [ ] Blend space 的轴范围与实际速度/角度域一致（Speed 0–600、Direction -180–180 之类不能想当然）
- [ ] 引擎动画 API 已对 `<ENGINE>` 5.8 源码核实
- [ ] 重定向：链映射用 EXACT 且逐条回读，零映射就停；姿势对不对靠导出短片后**测量**（上臂-脊柱夹角、着地帧脚位移、步幅比），不靠截图、不进 PIE
- [ ] IK Rig / Retargeter 脚本按 `hasattr` 分支（5.4 起 auto-characterize，5.6 起 op 栈，5.8 起 `run_batch_retarget`），不按版本号猜
- [ ] 先调移动模型（胶囊速度、加速、刹车）再按它做动画；脚接触在**每一条**会播的片段上用数值量过（`references/scenario-animation/critique.md`）
- [ ] Control Rig 编辑会话烘焙到**新的**版本化 AnimSequence（`onConflict="error"`），源片段与旧产出未被覆盖；以 `analyze_animation` 数值验收，截图只作人工复核
- [ ] `references/scenario-animation/` 的引擎调用已对项目 pin 的引擎核实（上游标 UNVERIFIED）；ue-mcp 的 Control Rig 会话类动作仅 5.8+
- [ ] 用到 `references/quodsoler-5.8/` 里的引擎 API 前，已对项目锁定的引擎版本核实（上游自述已核实，本模板未复核：UNVERIFIED）

## Related Skills

- `ue-gameplay-abilities` — `PlayMontageAndWait` task, GAS montage replication.
- `ue-actor-component-architecture` — SkeletalMeshComponent setup, Character
  hierarchy, component tick ordering.
- `ue-cpp-foundations` — delegate binding, `UPROPERTY` specifiers, `TWeakObjectPtr`.

## Reference Files

- `references/anim-notify-reference.md` — built-in notify catalog and custom
  notify implementation patterns.
- `references/locomotion-setup.md` — complete locomotion blend space and state
  machine configuration guide.
- `references/ik-retargeting.md` — retargeting between skeletons in the editor:
  workflow, measuring the pose and motion instead of eyeballing, and the IK Rig /
  IK Retargeter Python API by version (5.0–5.8, op stack from 5.6).
