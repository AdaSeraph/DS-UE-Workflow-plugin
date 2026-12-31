---
name: ue-gasp-mover-pipeline
description: 'Mover plugin: PreSim/PostSim input loop, MovementMode and Transition contracts, layered moves, modifiers, FMoverDataCollection. Triggers on MoverComponent, custom movement mode, ProduceInput, MoverSyncState, rollback, CMC to Mover. 中文触发：Mover 插件/自定义移动模式/网络预测回滚/滑铲模式/叠加移动。'
user-invocable: true
metadata:
  upstream-license: MIT (Copyright (c) 2025 quodsoler, quodsoler/unreal-engine-skills) for references/quodsoler-5.8*/
  provenance: 'references/quodsoler-5.8-mover/ from quodsoler/unreal-engine-skills 2.0.0 @ f3742d7, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md'
  version: 2.3.0
  verified: 2026-08-14 — 契约与类型集从 Epic Game Animation Sample 的 Mover 分支 .uasset 提取；核心 API（三段状态字段、MovementMode/Transition 基类、FProposedMove、CommonLegacyMovementSettings、输入生产 canonical 用法）已对 UE 5.8 源码（branch 5.8 @ 41cc5887dfbf）逐条核实，完整清单见 docs/engine-reference/unreal/plugins/mover.md
  risk: caution
  argument-hint: '[Mover question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-gasp-mover-pipeline/SKILL.md
---

> **DSH invocation:** `/ue-gasp-mover-pipeline [Mover question]`

# Mover 仿真层

Mover 与 CharacterMovementComponent 的差别不是「新一点的移动组件」，
而是**有没有显式的输入生产阶段**。这一条差异决定了后面所有架构选择。

## Activation / 何时用

- **Mandatory** —— 决定某个量放仿真层还是动画层之前（判据见 §5，判错会静默产生网络分歧）
- Trigger —— 写自定义 `MovementMode` 或 `MovementModeTransition`
- Trigger —— 要把自定义数据塞进 Mover 的仿真状态（输入 / SyncState / AuxState）
- Trigger —— 从 CMC 迁移到 Mover，或要在同一工程并存两套后端
- Trigger —— 多人下角色位置对不上、动画与实际移动分歧
- Trigger —— Mover 插件的通用写法：movement mode、layered move、modifier、instant effect、transition、输入生产与回滚（上游 quodsoler 2.0） → `references/quodsoler-5.8-mover/overview.md`

**不适用**：单机且确定不做网络预测的项目——那种情况下 CMC 更省事，
Mover 的全部复杂度都来自「仿真必须可重放」。纯动画侧问题见 `ue-gasp-animgraph-warping`。

## 1. Pawn 构成

Mover 角色派生 **`APawn`**（不是 `ACharacter`），组件全部手动添加：

```
DefaultSceneRoot, Capsule, SkeletalMesh, SpringArm, Camera, GameplayCamera,
CharacterMover (UCharacterMoverComponent), NavMover, MotionWarping, VisualOverride
```

Pawn 实现 `MoverInputProducerInterface`。

**对比 CMC 分支**：派生 `ACharacter`，Capsule/Mesh/CharacterMovement 是 native 组件，
但额外需要一个「PreCMCTick」组件——用 tick prerequisite 系统抢在 CMC 之前跑，
好让蓝图在 CMC 消费输入前把输入写好。

> 参考实现里那个组件的内嵌注释原文：
> *"This is a simple component which allows us to execute certain functions on the CBP
> before the CMC, using the tick pre-requisite system."*

**Mover 不需要这个补丁**，因为它有显式的 `ProduceInput` 阶段。
一个只有 6 行的空组件，比任何文档都清楚地标出了 CMC 的痛点。

> **重要动画集差异（UFSH2026）**：GASP 的 **`Relaxed`** 动画集（含 `Slide` 滑铲、任意朝向 `Spins`、六向循环 + `Switch` 过渡、走跑 `GaitTransitions`）是按 **`Mover`** 运动模型创作的（`Neutral` 集不含这些动作）。将 `Relaxed` 动画接到 `CMC` 时不保证轨迹天然一致，必须对齐进入速度、胶囊时机、曲线及 `Interrupt Mode`。
>
> **Mover 下的贴地与防抖**：`Mover` 角色无 `CMC`，贴地由 Control Rig **`CR_Biped_FootPlacement`** 替代旧版 CMC 绑定 `Foot Placement`；台阶/落差防抖采用世界空间沿地面法线的 `Root Damping`，并将 **Camera 挂接在 `Root` 骨（而非 Actor 胶囊体）**，配合 **`Critical Spring Damp`**（`Smoothing Time = 0.2`）。

## 2. 输入闭环是双向的

```
PreSim  : Pawn::ProduceInput(SimTimeMs, InputCmdResult)               （写）
              InputCmdResult.InputCollection.FindOrAddMutableDataByType<T>() 直接改字段
Sim     : MovementMode::GenerateMove / MovementModeTransition::Evaluate 消费
PostSim : UMoverComponent::GetSyncState() / GetLastInputCmd() / GetLastTimeStep()   （读，[V]）
             -> 填 S_CharacterPropertiesForAnimation -> 动画层
```

**动画层必须读 `GetSyncState()` / `GetLastInputCmd()` 这组「PostSim」查询函数，
不是自己缓存的 PreSim 请求值。**

理由：网络回滚修正仿真结果时，`GetSyncState()` 返回**修正后的真实状态**，
而不是客户端最初的请求。这是「动画永不与仿真分歧」的实际保证机制——
不是约定，是这两个函数字面上返回不同的东西。

只写不读（只用自己缓存的 PreSim 值）的后果：客户端预测被服务器纠正后，动画仍在演最初的意图，
表现为角色位置被拉回但动作没变——比单纯的位置跳变更难看也更难查。

**C++ 侧写入是引用语义，不需要「构造后写回」**（对照官方 `MoverExamplesCharacter.cpp` 的 canonical 用法）：

```cpp
void AMyCharacter::ProduceInput_Implementation(int32 SimTimeMs, FMoverInputCmdContext& InputCmdResult)
{
    FCharacterDefaultInputs& Inputs = InputCmdResult.InputCollection.FindOrAddMutableDataByType<FCharacterDefaultInputs>();
    Inputs.SetMoveInput(EMoveInputType::DirectionalIntent, MoveIntentWorldSpace);
    Inputs.OrientationIntent = MoveIntentWorldSpace.GetSafeNormal();
}
```

蓝图侧没有引用语义，所以走的是 `K2_AddDataToCollection` / `K2_GetDataFromCollection` 一对
显式读写函数（`CustomThunk` 万能结构体技巧）——这不是蓝图版本功能弱化，只是两种语言的对称实现。

## 3. MovementModeMap —— 必须自己建的翻译层

Mover 的模式注册本身是原生的 `FName` 键值系统（[V]，见下），不需要项目补一层才能「工作」：

```cpp
UBaseMovementMode* AddMovementModeFromClass(FName ModeName, TSubclassOf<UBaseMovementMode>);
void QueueNextMode(FName DesiredModeName, bool bShouldReenter = false);
FName GetMovementModeName() const;
namespace DefaultModeNames { extern const FName Walking, Falling, Flying, Swimming; }
```

引擎原生只给 `Walking/Falling/Flying/Swimming` 四个默认名；GASP 的 `Sliding`/`Traversing`
是项目用 `AddMovementModeFromClass` 注册的自定义模式，机制上和默认模式完全对等。

**但项目自己的 `E_MovementMode` 是枚举，不是 FName。** Pawn 仍需要一张 Map 做
「枚举 ↔ FName」双向翻译（`GetMovementModeName` / `Get_CurrentMovementMode`）——
翻译的是**项目类型系统**，不是给引擎注册机制打补丁。不建的话，下游要么直接比字符串（脆），
要么把 Mover 的模式名泄漏进动画层（破坏 `ue-gasp-data-contracts` 的契约）。

> **待验证**：`FCharacterDefaultInputs::SuggestedMovementMode`（[V] 字段存在，注释原文
> *"Used to force the Mover actor into a different movement mode"*）看起来是比
> `QueueNextMode` 更合适的强制切模式路径——它是**输入数据**，会进 `InputCollection`
> 参与复制和重放；`QueueNextMode` 是组件方法调用，立即执行，不走输入管线。
> 按 §6 判据，涉及重放正确性的模式切换应该优先用前者。这条尚未在 GASP 资产里找到
> 使用痕迹，下次开编辑器时确认 GASP 实际走的是哪一条，再回填本节。

## 4. 两个基类的契约

### MovementMode（继承 `UBaseMovementMode`，[V] 对 5.8 源码确认）

```cpp
// 移动生成 —— 离散参数，不是打包结构体
void GenerateMove(const FMoverSimContext&, const FMoverTickStartData& StartState,
                   const FMoverTimeStep& TimeStep, FProposedMove& OutProposedMove) const;
// 仿真推进 —— 打包成 FSimulationTickParams
void SimulationTick(const FSimulationTickParams& Params, FMoverTickEndData& OutputState);
```

读自定义输入的方式：

```
K2_GetMoverComponent
  -> K2_GetDataFromCollection(out DidSucceed, out TargetAsRawBytes)   // [V] 蓝图签名对上
  -> 解出 S_MoverCustomInputs
```

C++ 侧等价写法是 `StartState.InputCmd.InputCollection.FindMutableDataByType<T>()`，
直接拿指针/引用，不必经过蓝图那套 raw-bytes 万能结构体技巧。

**这是 Mover 相对 CMC 最大的架构进步**——CMC 想加一个复制的移动状态需要改 C++，
Mover 让蓝图就能扩展仿真状态。蓝图路径的代价是取值要解字节，且 `DidSucceed` 必须判。

地面相关模式（如 Slide）用 `UMoverComponent::TryGetFloorCheckHitResult(FHitResult&) -> bool`
（[V]，是组件上的方法，不是自由函数）求地面法线算坡度。
共用数学：`ComposeRotators` / `NormalizedDeltaRotator` / `Quat_Rotator` / `MapRangeClamped` / `FClamp`。

### MovementModeTransition（继承 `UBaseMovementModeTransition`）

```cpp
FTransitionEvalResult Evaluate(const FSimulationTickParams& Params) const;   // [V] 一个参数，不是两个
void Trigger(const FSimulationTickParams& Params);

struct FSimulationTickParams {
    FMoverSimContext SimContext;  FMovingComponentSet MovingComps;
    TObjectPtr<UMoverBlackboard> SimBlackboard;   // 旧式访问口，新代码用 GetSimBlackboard()
    FMoverTickStartData StartState;   // .InputCmd / .SyncState / .AuxState 都在这里面
    FMoverTimeStep TimeStep;
    FProposedMove ProposedMove;
};
struct FTransitionEvalResult { FName NextMode = NAME_None; };   // 就这一个字段
```

> ⚠️ **上一版本这里写的是「`Evaluate(MoverTickStartData, MoverTimeStep)` 两个参数」，是错的。**
> 真实签名只有一个 `FSimulationTickParams` 参数，`StartState`/`TimeStep` 是它的**字段**。
> 错误来源：从 GASP 资产的蓝图 Name 表反推时，把「结构体参数被 split pin 展开显示的字段名」
> 误读成了「函数的多个参数」——**二进制反推分不清这两种情况**，是 `ue-uasset-forensics`
> 里补的新能力边界。`GenerateMove` 才是真正的离散参数版本（见上）。

`ProposedMove` 的真实形状（[V]）：
```cpp
struct FProposedMove {
    FName PreferredMode = NAME_None;   // 只在 layered move 起始时生效一次，不持续
    FVector DirectionIntent; FVector LinearVelocity; FVector AngularVelocityDegrees;
    bool bHasDirIntent;
    EMoveMixMode MixMode = EMoveMixMode::AdditiveVelocity;
    // AdditiveVelocity(相加) / OverrideVelocity / OverrideAll / OverrideAllExceptVerticalVelocity(常用于下落)
};
```

## 4b. 两套并行的 Layered Move 系统（架构级事实）

Mover 同时提供两套不共享基类的分层移动机制，选错会导致「明明查了文档却找不到对应函数」：

| | 旧式 `FLayeredMoveBase` | 新式 `ULayeredMoveLogic` |
|---|---|---|
| 类型 | 纯结构体 | `UCLASS(Blueprintable)` + `FLayeredMoveInstancedData` |
| 蓝图可扩展 | 否，C++ only | 是 |
| 入队 | `QueueLayeredMove(TSharedPtr<FLayeredMoveBase>)` | `RegisterMove` 注册类 + `QueueLayeredMoveActivation(Class)` 触发 |
| 异步 | — | `SupportsAsync()` + `GenerateMove_Async` 等 |
| 引擎内建位移 | 根运动 / 多段跳 / 发射（`AnimRootMotionLayeredMove` / `MultiJumpLayeredMove` / `LaunchMove`） | 主要给项目自定义用 |

判断当前项目在用哪套：看 `QueueLayeredMove(TSharedPtr<...>)` 还是
`RegisterMove` + `QueueLayeredMoveActivation`。GASP 资产此前提取到的信息不足以确定
用了哪套，属于待补项。

## 5. 四段状态的分工 —— 放错格子后果严重

| 格子 | 语义 | 放错的后果 |
|---|---|---|
| `InputCmd` | 本帧意图，会被复制、会被重放 | — |
| `SyncState` | 需网络同步且参与回滚（位置、速度、模式） | 放多了浪费带宽 |
| `AuxState` | 辅助状态，不必逐帧同步但参与仿真 | — |
| `MoverBlackboard` | **不参与回滚**的临时缓存（如地面查询结果） | 该同步的放这里 → **客户端与服务器分歧** |

访问方式（[V]）：`UMoverComponent::GetSimBlackboard()` / `GetSimBlackboard_Mutable()`。
`FSimulationTickParams.SimBlackboard` 也能拿到同一个对象，但源码注释标了
*"old style, soon to be removed"*——新代码走组件方法，不要依赖 `Params.SimBlackboard`。

## 6. 分层判据（本篇最重要的一条）

网络预测要求重放：给定相同的 `(StartState, InputCmd, TimeStep)` 必须得出相同 `EndState`。

> **判据：这个量会不会影响下一帧的位置/速度？**
> 会 → 必须进 `InputCmd`（进仿真，参与重放）
> 不会 → 留在动画层

推论：`RotationOffset` 和 `MovementDirection` 影响角色朝向 → 影响移动方向 →
**必须进仿真输入**。所以参考实现的 Mover 分支把 Chooser 求值（选 RotationOffset 曲线）
放在 Pawn 的 `ProduceInput` 阶段，而 CMC 分支放在 AnimBP 里。

**同一个功能两个落点，是这条判据最好的现成演示。**

违反的后果：该量来自动画线程 → 动画不参与回滚 → 重放时取不到相同的值 →
客户端与服务器算出不同结果 → 持续的位置纠正抖动。

## 7. 硬约束

- **`bTickPhysicsAsync=False`**。异步物理破坏回滚确定性。
- NetworkPrediction 典型配置：`Independent` ticking、`FixedTickFrameRate=60`、
  `SimulatedProxyNetworkLOD=Interpolated`、`InputSendCount=6`。
  输入不可重发（重发就晚了），靠每包冗余携带最近 6 帧输入抗丢包。
- 根运动驱动的动作（穿越、交互）期间需 `bIgnoreClientMovementErrorChecksAndCorrection`，
  否则服务器误差检查会认为客户端作弊并把角色中途拽回。
- AI 走 `NavMover` + `ConsumeNavMovementData` -> `(OutMoveInputIntent, OutMoveInputVelocity)`，
  与玩家共用同一条 `ProduceInput` 管线。代价是 AI 只能表达意图（「想向前+想跑」），
  不能下命令（「走到那里」）——导航路径要先翻译成意图。
- `bGatherInputFromAllInputProducerComponents`（[V]）：owner 上任意实现
  `IMoverInputProducerInterface` 的组件都会在 BeginPlay 被收集、依次调 `ProduceInput`——
  玩家输入/AI输入/调试注入可以拆成独立组件，不必都挤进 Pawn 一个函数。
- 5.8 的 `MoverStandaloneLiaison` 支持 `bUseAsyncProduceInput`：开启后 `ProduceInput`
  可能跑在 worker 线程，其内部逻辑（含 GASP 那段 Chooser 求值）必须线程安全。

## 8. 与 Motion Matching 的官方桥接（不必自己搭）

`UMoverTrajectoryPredictor`（`MoverPoseSearchTrajectoryPredictor.h`，[V]）直接实现了
`IPoseSearchTrajectoryPredictorInterface` 并包一层 `UMoverComponent`：

```cpp
class UMoverTrajectoryPredictor : public UObject, public IPoseSearchTrajectoryPredictorInterface {
    void Setup(UMoverComponent* InMoverComponent);
    // Predict / GetGravity / GetCurrentState / GetVelocity / GetAngularVelocity 全部已实现
    FFrameRate MoverSamplingFrameRate = FFrameRate(60, 1);   // 查询频率，可独立于轨迹输出采样率
};
```

「轨迹必须来自移动仿真」不是需要项目自己搭桥的原则——`Setup(MoverComponent)` 之后
就是一个可用的 `IPoseSearchTrajectoryPredictorInterface` 实现。详见 `ue-gasp-motion-matching-data`。

## Verification Checklist

- [ ] 动画层读的是 `GetSyncState()` / `GetLastInputCmd()`，不是自己缓存的 PreSim 请求值
- [ ] 每个进 `S_MoverCustomInputs` 的字段都过了 §6 判据，且写明了理由
- [ ] `MoverBlackboard` 里没有放需要网络同步的量；访问走 `GetSimBlackboard()`，不是 `Params.SimBlackboard`
- [ ] `K2_GetDataFromCollection` 的 `DidSucceed` 有判，不是直接用返回值
- [ ] 建了 `E_MovementMode` ↔ Mover `FName` 的双向翻译层（原生注册用 `AddMovementModeFromClass`）
- [ ] `MovementMode::GenerateMove` 用离散参数覆写，`Transition::Evaluate` 用单个 `FSimulationTickParams`——两者签名约定不同，没有弄反
- [ ] 确认了项目用的是哪套 Layered Move 系统（`FLayeredMoveBase` 还是 `ULayeredMoveLogic`），没有混用产生的优先级歧义
- [ ] `bTickPhysicsAsync` 为 False
- [ ] 根运动驱动的动作期间关掉了客户端移动误差纠正
- [ ] 若开启 `bUseAsyncProduceInput`，`ProduceInput` 内的求值逻辑已确认线程安全
- [ ] 用 PIE 多客户端实测过，不是只在单机验证
- [ ] 用到 `references/quodsoler-5.8-mover/` 里的引擎 API 前，已对项目锁定的引擎版本核实（上游自述已核实，本模板未复核：UNVERIFIED）

## Related / 相关

- 本仓库 `<STUDIO>/engine-reference/unreal/gasp/community-ports.md` —— GASP-ALS-R / GASP-Refactored / FGMovement / GameCoreFramework 的 Mover 实现（基类经头文件核实；Independent ticking 修抖动）
- 本仓库 `<STUDIO>/engine-reference/unreal/gasp/blueprint-logic-5.8.md` §1–2 —— GASP `ProduceInput` 组装的两份输入、步态 / 朝向 / 方向阈值、`BP_MovementMode_Walking` 参数表与 CMC 版速度对照（经官方 MCP 实时读取）
- 本仓库 `<STUDIO>/engine-reference/unreal/gasp/troubleshooting.md` §1.2 —— `Mover.LocalPlayer.ShowTrajectory` 等 5.8.4 调试命令；`Mover.Is*` 是 GameplayTag 不是命令
- `ue-gasp-data-contracts` —— `S_MoverCustomInputs` 等结构体定义
- `ue-gasp-animgraph-warping` —— 动画侧如何消费 PostSim 状态
- `ue-gasp-motion-matching-data` —— `UMoverTrajectoryPredictor` 如何喂给 PoseSearch
- `ue-uasset-forensics` —— 「split-pin 结构体参数 vs 多参数函数」二进制反推的能力边界
- `ue-character-movement` —— CMC 侧对照
- `ue-network-replication` / `ue-networking-replication` —— 通用复制原理
- `/learn-engine-api` —— 本篇断言的 verified 记录与 provenance；若本仓库维护了 engine-reference 快照（不是所有工程都有），见 `<STUDIO>/engine-reference/unreal/plugins/mover.md`
