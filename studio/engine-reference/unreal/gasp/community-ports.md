# GASP 社区移植版蒸馏 — GASP-ALS-R / GASP-Refactored / FGMovement / GameCoreFramework

> **Span.** Facts below were read from local clones on 2026-11-03 (commits in the table) and
> checked against the **UE 5.8.4** source build at `D:/UE_5.8` (`Build.version` 5.8.4, branch
> `UE5`). Class bases are `source-verified` (read from the repo headers); a line marked
> *repo docs* repeats the project's own documentation and was **not** checked against code.
> These are community projects, not Epic API — copy their *patterns*, verify their APIs with
> `/learn-engine-api` on the pinned engine before coding.

| Repo | Commit (date) | Licence | Engine | Role in the distillation |
|---|---|---|---|---|
| `SAM-tak/GASP-ALS-R` | `a227dfe` (2026-09-13) | C++: MIT (`LICENSE-for-cpp-source-codes`); content: Epic Content Licence | 5.8 | **四合一参照**：GASP 全 C++ 化 + ALS-Refactored 分层 + Mover + GAS + Modular Gameplay |
| `Anaylan/GASP-Refactored` | `698585f` (2026-10-29) | MIT | 5.5 → 5.8 (tags 1.3/1.11/1.12/2.0) | GASP 的 C++ 插件化；MM 与状态机双管线可切换 |
| `PolygonHive/GASPALS` | `a6d3812` (2026-01-16) | Epic Content Licence | — | 蓝图版 ALS Overlay over GASP（已有 `/ue-gasp-overlay-layering`） |
| `daftsoftware/DaftMover` (FGMovement) | `100676b` (2024-06-09) | see repo `LICENSE` | 5.4+ | 最小自定义 Mover：Pawn + Walk/Air mode + Crouch LayeredMove |
| `munimaru62o/GameCoreFramework-Docs` | `07878a1` (2026-04-28) | MIT (docs only; source is in a private Epic-network fork) | 5.7+ | 无 ACharacter 的 Pawn + Mover 输入架构 |
| `CoffeeVampir3/Unreal-3rd-Person-Parkour` | `aba88f8` (2024-06-24) | see repo | 5.4 | 已有 `/ue-gasp-cpp-performance` |

---

## 1. GASP-ALS-R（`Source/Gar*`）

### 1.1 模块

`Gar`（运行时：角色、Mover、动画、GAS）· `GarCamera`（`UGarGameplayCameraStateComponent`）·
`GarEditor`（迁移库 `UGarBlueprintMigrationLibrary`、`UGarPoseSearchUtility`、
`UGarAnimationModifier_CreateLayeringCurves` 等）· `GarUncookedOnly`（AnimGraph 节点的编辑器侧）·
`GarExtras`（AI、投射物）。

### 1.2 Mover 层（source-verified）

| Class | Base | Notes |
|---|---|---|
| `UGarCharacterMoverComponent` | `UMoverComponent` | 复制 `RotationMode` / `Stance` / `Gait`（都是 `FGameplayTag`）与 `bFacingUpward`；持有 `UMoverTrajectoryPredictor* TrajectoryPredictor` 和 `UMotionWarpingMoverAdapter*`；钩子 `OnMoverPreSimulationTick(FMoverTimeStep, FMoverInputCmdContext)`、`OnMoverPostFinalize(FMoverSyncState, FMoverAuxStateContext)` |
| `UGarSimpleWalkingMode` → `UGarSmoothWalkingMode` → `UGarMoverWalkingMode` / `UGarMoverSlidingMode` | `UWalkingMode` | 平滑行走（弹簧式）以继承链实现，滑铲复用它 |
| `UGarMoverFallingMode`, `UGarMoverTraversalMode`, `UGarMoverRagdollingMode` | `UBaseMovementMode` | Traversal / Ragdoll 是**独立 MovementMode**，不是 LayeredMove |
| `FGarMoverModifier` + Walking/Running/Sprinting/ViewDirection/VelocityDirection/Aiming/Standing/Crouching/Lying | `FMovementModifierBase` | 步态、旋转模式、姿态都是 Modifier，叠在当前 Mode 上 |
| `FGarLayeredMove_TurnTo` | `FLayeredMoveBase` | 原地转身用 LayeredMove |
| `FGarMoverCapsuleResizeEffect` | `FInstantMovementEffect` | 蹲/趴胶囊变化在仿真内完成，不 teleport |
| `FGarCharacterMoverInputs` | `FCharacterDefaultInputs` | 自定义输入 |
| `FGarCharacterMoverSyncState`, `FGarMoverStanceState`, `FGarSlidingState`, `FGarSmoothWalkingState` | `FMoverDataStructBase` | 自定义 Sync State |

> ⚠ **Repo docs are wrong here.** `Documents/Mover.md` says the modes derive from
> `FLayeredMoveBase / UMoverDataSourceBase`; the headers say `UBaseMovementMode` / `UWalkingMode`
> (table above). Trust the headers.

引擎侧：`UMoverTrajectoryPredictor` 在 `Engine/Plugins/Experimental/Mover/Source/Mover/Public/MoverPoseSearchTrajectoryPredictor.h`，
`UMotionWarpingMoverAdapter` 在同目录 `MotionWarpingMoverAdapter.h`（UE 5.8.4，source-verified）——
这两个是「Mover → PoseSearch 轨迹」与「Mover → Motion Warping」的官方桥。

### 1.3 动画层（source-verified）

- `UGarAnimationInstance : UAnimInstance`，代理 `FGarAnimationInstanceProxy : FAnimInstanceProxy`
  ——状态在 proxy 上算，GT 只拷贝。
- 所有 Linked Layer 继承 `UGarLinkedAnimationInstance`：`UGarLayeringAnimInstance`（总分层图）、
  `UGarOverlayAnimInstance`（ALS Overlay）、`UGarDeltaOverlayAnimInstance`（Overlay 之上的加性修正）、
  `UGarOverrideAnimInstance`（上半身完全覆盖，如瞄准/交互）、`UGarRagdollingAnimInstance`、
  `UGarRagdollingOverrideAnimInstance : UGarOverrideAnimInstance`。
- Overlay / DeltaOverlay 由 Pawn 组件 `UGarOverlayModeComponent` / `UGarDeltaOverlayModeComponent`
  在运行时 link/unlink（*repo docs*），并由 GAS 能力 `UGarGameplayAbility_OverlayMode` /
  `_DeltaOverlay` 驱动。
- 自定义 AnimNode：`FGarAnimNode_GameplayTagsBlend : FAnimNode_BlendListBase`（按 Tag 容器选分支，
  替代 ALS 的枚举 Blend Poses）、`FGarAnimNode_CurvesBlend`、`FGarAnimNode_RemoveCurves`。
- Control Rig 单元：`FGarRigUnit_HandIkRetargeting`、`FGarRigUnit_CalculatePoleVector`。

### 1.4 动作 = GAS 能力

Traversal、Sliding、Rolling、Ragdolling、Landing、Montage、MotionMatch 都是
`UGarGameplayAbility_*`（`Abilities/Actions/`）。这正好对上本工作室的 Lyra + GAS 基线：
**动作走 Ability，移动状态走 Mover Mode/Modifier，表现走 Linked Layer。**

---

## 2. GASP-Refactored（Anaylan，`Source/GASP*`）

- `UGASPMoverComponent`、Modes：`MovementMode_Walking/Falling/Sliding/Ragdolling/Smoothing`，
  Transitions：`UMovementModeTransition_ToSlide` / `_FromSlide : UBaseMovementModeTransition`
  （source-verified）。
- `UGASPAnimInstance` 覆写 `NativeThreadSafeUpdateAnimation` / `NativeUpdateAnimation` /
  `NativePostUpdateAnimation`，proxy 覆写 `PreUpdate / Update / PostUpdate`。它把 GASP ABP 里
  的蓝图纯函数**一一 C++ 化**：`IsStarting`、`IsPivoting`、`ShouldTurnInPlace`、
  `ShouldSpinTransition`、`JustLanded_Light/Heavy`、`GetTrajectoryTurnAngle`、`GetLeanAmount`、
  `AllowFootPinning`、`GetMatchingInterruptMode`、`GetOffsetRootRotationMode/TranslationMode`、
  `GetOrientationWarpingSpace`、`GetMatchingBlendTime`、`GetMatchingPlayRate`、`GetAOValue`……
  → 想知道 ABP_SandboxCharacter 某个函数的语义，**先读这里的 C++，再回资产核对**。
- 双管线（*repo docs*，`CONSOLE_COMMANDS.md`）：`gasp.locomotion.style` 0 = Motion Matching
  (BlendStack)，1 = State Machine；`gasp.offsetrootbone.enabled`、`gasp.footplacement.enabled`、
  `gasp.motionmatching.LOD`、`gasp.traversal.DrawDebugLevel`。这些是**插件自己的** CVar，不是引擎的。
- Interaction：`UGASPCharacterInteractionComponent`，服务器权威 Chooser + 多角色 Pose Search。

## 3. FGMovement（DaftMover）—— 最小 Mover 骨架

`FGPawn` + `FGMoverComponent` + `FGWalkMode` / `FGAirMode` + `FGLayeredMove_Crouch` +
`FGCrouchCheck`（Transition）+ `FGDataModel`。约 1k 行 C++，是「从零写 Mover Mode」的最短模板。

## 4. GameCoreFramework —— 无 ACharacter 的 Mover 输入链（*repo docs*）

源码不在公开仓库（Epic 网络私有 fork），只有架构文档。可借鉴的两点：

1. **Push → Cache → Pull**：输入层把意图推给 Pawn（接口默认实现让不支持的动作静默忽略），
   Pawn 缓存，Mover 的 `UGCFLocomotionInputProducer` 每帧通过 `IGCFLocomotionInputProvider` 拉取。
   事件驱动输入与 Mover 的 tick 预测在 Pawn 处解耦。
2. **CMC 与 Mover 共存的时钟饥饿**：玩家操控 CMC 时，其他 Mover（NPP）包被当作「未来数据」丢弃
   而冻结；GCF 在 PlayerController 上挂一个无物理的 dummy Mover 维持 NPP 时钟。

## 5. 两条共同配置（两个仓库各自独立给出）

GASP-Refactored 与 FGMovement 都要求 `Config/DefaultNetworkPrediction.ini` 用 Independent ticking
来消除抖动（数值不同：前者 `SimulatedProxyNetworkLOD=Interpolated`，后者 `ForwardPredict`）：

```ini
[/Script/NetworkPrediction.NetworkPredictionSettingsObject]
Settings=(PreferredTickingPolicy=Independent,FixedTickFrameRate=60,bForceEngineFixTickForcePhysics=True,SimulatedProxyNetworkLOD=Interpolated,IndependentTickInterpolationBufferedMS=100,IndependentTickInterpolationMaxBufferedMS=250)
```

字段名需在 pinned engine 的 `NetworkPredictionSettings.h` 中核对。多人抖动排查见
[`troubleshooting.md`](troubleshooting.md) 与 `/ue-gasp-multiplayer-replication`。

## 6. 选型

| 目标 | 先读 |
|---|---|
| GASP + Overlay + GAS + Mover 全栈 C++ | GASP-ALS-R §1 |
| 只要 GASP 本体的 C++ 版，ABP 函数语义 | GASP-Refactored §2 |
| 第一次写自定义 Mover Mode | FGMovement §3 → `/ue-gasp-mover-pipeline` |
| 非人形 Pawn / 载具也走 Mover | GCF §4 |
| 蓝图 Overlay | GASPALS → `/ue-gasp-overlay-layering` |

## 7. 蓝图层 —— 在 UE 5.8.4 里经官方 MCP 实时读取（2026-11-03）

前 6 节读的是 C++ 头文件；这一节读**内容**。三个插件放在同一个宿主工程 `Init`（5.8.4 编译通过）里，
带 `-ModelContextProtocolStartServer` 启动，用 `<STUDIO>/tools/anim-dump/mcp-live/` 读取：

| 插件（挂载点） | 蓝图 | 其中 AnimBP / Control Rig | 图读取 |
|---|---|---|---|
| ALS-Refactored（`/ALS`） | 43 | 26 / 1 | 458 |
| GASP-ALS-R（`/GAR`） | 95 | 26 / 4 | 438 |
| GASP-Refactored（`/GASP`） | 101 | 27 / 7 | 489 |
| 合计 | 239 | | 1385 / 1391（6 个失败：InterpTo 自反馈或复合节点，DumpBP 补齐） |

**编译状况（5.8.4）**：ALS-Refactored、GASP-ALS-R、GASP-Refactored 无改动通过。ALS-Community（`ALSV4_CPP`）
与 ALS-Refactored **头文件同名**（`AlsCharacter.h` 等），UHT 拒绝同工程，单独放进宿主 `ALSV4Host` 后无改动通过。
FGMovement（DaftMover）**不通过**：它基于 5.6 之前的 Mover API（`OnGenerateMove` / `OnSimulationTick` / `OnEvaluate` / `OnTrigger`
在 5.8.4 为 `final` 且已弃用，`FProposedMove::AngularVelocity`、`bHasTargetLocation`、`FSimulationTickParams::UpdatedComponent`、
`UFloorQueryUtils::FindFloor` / `UMovementUtils::TrySafeMoveUpdatedComponent` 的签名均已变化），需要整体移植，未做。

### 7.1 姿态链对比 —— Pose History 放在哪里

| 工程 | 从输出往回 | Pose History 记录的是 |
|---|---|---|
| GASP 本体 | Output ← **Pose History** ← Procedural_FullBody ← Feet ← OffsetRoot ← DeadBlending ← Slot ← Ragdoll SM ← AimOffset ← … | 所有程序化层之后的最终姿势 |
| GASPALS | Output ← 武器骨骼层 ← Ragdoll ← **Pose History** ← Hand IK ← AimOffset ← Lean ← LayerBlending(Overlay) ← locomotion | Overlay + Hand IK 之后 |
| GASP-ALS-R（`AB_Gar`） | Output ← **Pose History** ← `AB_Gar_Ragdolling` ← ViewOffset 加性 ← Control Rig ← Procedural_Feet ← OffsetRoot ← `AB_Gar_Layering` ← `ALI_Gar_Override` ← DeadBlending ← Slot ← 状态机 | 含 Ragdoll 在内的一切 |
| GASP-Refactored（`ABP_GASP_Character`） | Output ← `ALI_Action.ActionLayer` ← Inertialization ← Slot `Traversal` ← **Pose History** ← Slot `FullBody` ← 加性 ← Procedural_FullBody ← Feet ← OffsetRoot ← DeadBlending ← … | **不含** Traversal 蒙太奇与 Action 层 |

四个工程里四种放法。共同点：所有工程的 Pose History 都采集 `foot_l/r` + `thigh_l/r`（及更多），所以凡是放在 Pose History 之前的层都**不能动腿**。
GASP-Refactored 把 Traversal 槽与 Action 层放到 Pose History 之后，等于让蒙太奇 / 动作层不污染 MM 的历史 —— 代价是退出蒙太奇时
MM 看到的历史是「没播蒙太奇的姿势」，需要靠 Inertialization 兜住。

### 7.2 分层（Overlay）的三种实现

| | 权重来源 | 结构 |
|---|---|---|
| ALS-Refactored `AB_Als_Layering` | C++ `UAlsAnimationInstance` 的 `LayeringState.*BlendAmount`（`GetParent.LayeringState.ArmLeftLocalSpaceBlendAmount` …） | Locomotion 加性（MS + LS）对 `Base Poses` 求差，逐部位（Legs/Pelvis/Spine(depth 3)/Head/Arm L/R/Hand）叠到 Overlay |
| GASP-ALS-R `AB_Gar_Layering` | 同上，C++ 状态，且每只手臂再分 `Blend / Additive / Slot / LocalSpace / MeshSpace` 五种权重 | 同 ALS-R |
| GASPALS `ABP_LayerBlending` | ABP 内直接读 `Layering_*` 曲线 | 同算法，spine depth 5（[`gaspals-overlay-5.8.md`](gaspals-overlay-5.8.md) §3） |

ALS-Refactored 的主 ABP `AB_Als`（父类 `AlsAnimationInstance`）本身几乎不含图：Ragdolling → Control Rig → Head → Layering → Slot `PostLocomotion` →
Locomotion → Slot `Transition` → Grounded → Standing / Crouching，全部是 **Linked Anim Graph**，Overlay 走 `ALI_Overlay` Linked Layer。

### 7.3 GASP-ALS-R 的状态机改用 GameplayTag

`AB_Gar` 的 `State Controller` 是 GASP 实验状态机的扩展：转换条件从 enum 比较换成 `HasTag(CurrentGameplayTags, Gar.LocomotionMode.Grounded / InAir)`、
`Gar.LocomotionAction.Sliding`、`Gar.Stance.Lying`，并增加 `Prone` / `UnProne` 状态；`Idle Loop → Idle Break` 在停留 > 3 s 后触发。
这与 §1.2 的 Mover Modifier（Tag 表示步态 / 姿态 / 旋转模式）一一对应：**Tag 同时是 Mover 状态、Chooser 列和 ABP 转换条件**。

## 8. Unreal-3rd-Person-Parkour（`CoffeeVampir3`，@ `aba88f8`，2024-06）—— GASP（CMC 版）的 C++ 重写

5.4 时代的 GASP 被改写成 C++ 模块 `GameAnimationSample`：`UParkourComponent`（Traversal）、`CoroStateMachine`（C++20 协程状态机，
`std::coroutine` + `TaskAwaiter`，状态之间用 `ContinueWith` 串接）、`UEnhancedPlayerInputComponent`、`ATraversableActor`。
蓝图只剩 50 个（172 / 175 个图，经 MCP 读取），角色 `CBP_SandboxCharacter` 仍是 `ACharacter` + CMC。

**移植到 5.8.4 需要的改动**（已在本地副本做完，编译通过）：
1. Target 的 `DefaultBuildSettings = V5` → `V7` + `IncludeOrderVersion = Unreal5_8`（否则 UBT 拒绝与 UnrealEditor 共享编译环境）。
2. `CoroStateMachine.h` 补 `#include <functional>`（5.8 不再间接带入）。
3. `UPoseSearchLibrary::MotionMatch(AnimInstance, Assets, PoseHistoryName, FPoseSearchContinuingProperties{}, FPoseSearchFutureProperties{}, Result)` —— 5.8 多了 ContinuingProperties 参数、去掉了末尾的调试 id；
   `FPoseSearchBlueprintResult::SelectedAnimation` → `SelectedAnim`。
4. `FMovementChooserParams` 里 `GetVelocity().Size2D()`（double）需显式转 `float`（花括号初始化禁止收窄）。
5. `.uproject` 里的 `DazToUnreal`（商城插件，本机无）设为禁用。

**可借鉴的 C++ 写法**：在 C++ 里评估 Chooser 并对结果做 Motion Matching ——
`FChooserEvaluationContext Ctx; Ctx.AddStructParam(Params); UChooserTable::EvaluateChooser(Ctx, Table, FObjectChooserIteratorCallback::CreateLambda(...))`
收集全部候选蒙太奇，再 `UPoseSearchLibrary::MotionMatch(..., "PoseHistory", ...)` 选出动画、起始时间与播放速率。
与 GASP 蓝图的差异：Traversal 检测距离 `TraceRange = 75–180`（GASP 为 75–350，[`blueprint-logic-5.8.md`](blueprint-logic-5.8.md) §5），
`CrouchSpeeds = 200/175/150`（GASP CMC 为 225/200/180），`WalkSpeeds` 侧向 175（GASP 180）。
