# GASP 蒸馏 — Game Animation Sample 底层逻辑拆解

> 方法：MCP 探明编辑器可达面 → 离线解析 3130 个 `.uasset` 的 Name/Import 表
> （`CallFunc_<函数>_<引脚>`、`Get_<变量>_ReturnValue`、`<组件>_GEN_VARIABLE`、
> `成员_<序号>_<GUID>` 等命名约定可反推出蓝图的调用图、变量表、组件树与结构体契约）。
>
> **置信度说明**：资产清单、依赖图、模块依赖、结构体成员、枚举值、组件树、被调函数集合
> 均为**从二进制直接提取的事实**。AnimGraph / EventGraph 的**节点连线拓扑**无法从 Name 表还原，
> 文中涉及执行顺序处标注为「推断」。

---

## 0. 工程元信息

| 项 | 值 |
|---|---|
| 引擎标记 | 资产混合保存自 `++UE5+Release-5.4` / `5.7` / `++Fortnite+Release-32/38.00` / `++Fortnite+Main` |
| 项目类型 | **纯蓝图**，零 C++ 模块（无 `Source/`，`.uproject` 无 `Modules` 段） |
| 资产总数 | 3130（`.uasset` + `.umap`） |
| 渲染 | Lumen(GI=1) + VSM + Nanite + TSR(AA=4) + MSAA8 + 无静态光照 |
| 蒙皮 | `UnlimitedBoneInfluences` + `SkinCache` 全开 + 16bit 骨骼索引 + 实验性 chunking |
| 物理 | `bTickPhysicsAsync=False`（同步物理，Mover 网络预测的前提） |

### 关键插件（`.uproject` 启用序）

```
AnimationWarping  PoseSearch  AnimationLocomotionLibrary  MotionWarping  Chooser
Mover  NetworkPrediction  Locomotor  CurveExpression  SmartObjects  GameplayInteractions
RigLogic  LiveLink(+ControlRig)  HairStrands  DrawDebugLibrary
ModelContextProtocol  MCPClientToolset  Terminal   ← agent 工具链
```

### 特征开关矩阵（`DefaultEngine.ini` → `DataDrivenConsoleVariableSettings`）

这一段是**读懂整个项目的钥匙**：GASP 不是一套实现，而是**一个由 22 个 cvar 参数化的对照实验台**。

| cvar | 默认 | 控制什么 |
|---|---|---|
| `DDCvar.LocomotionSetupCMC` | 0 | CMC 分支运动参数集 |
| `DDCvar.LocomotionSetupMover` | **1** | Mover 分支运动参数集 |
| `DDCvar.PawnClass` | -1 | 运行时切换 Pawn 实现（CMC ↔ Mover ↔ 重定向角色） |
| `DDCvar.VisualOverride` | -1 | 运行时换骨骼网格体（Manny/Quinn/Echo/Twinblast/Kellan/UE4Mannequin） |
| `DDCvar.MMDatabaseLOD` | 0 | MM 数据库密度档位 → 选 Dense/Sparse/ExtremeSparse/Relaxed |
| `DDCvar.DefaultAnimSet` | 0(bool true) | 动画集切换 |
| `DDCvar.StrafeStyle` / `AimStyle` / `CameraStyle` / `ControlStyle` / `AnalogInputStyle` | 1/0/1/0/0 | 手感对照组 |
| `DDCVar.NewGameplayCameraSystem.Enable` | **true** | 新相机框架 vs 传统 SpringArm |
| `DDCVar.ThreadSafeAnimationUpdate.Enable` | **true** | 动画多线程更新 |
| `DDCVar.ExperimentalStateMachine.Enable` / `.Debug` | false | MM 之外的状态机对照实现 |
| `DDCVar.AttributeBasedRootMotion.Enable` | false | 属性化 RootMotion |
| `DDCvar.OffsetRootBone.TranslationRadius` | 0 | 根骨偏移半径 |
| `DDCvar.FootPlacementMode` | **1** | 0=关 / 1=FootPlacement 节点 / 2=Biped ControlRig |
| `DDCvar.UseUnrealAnimationFramework` | false | 走不走 UAF |
| `DDCvar.Traversal.DrawDebugLevel` / `.DrawDebugDuration` | 0/1.0 | 穿越调试 |
| `DDCvar.DrawCharacterDebug{Shapes,States,Graphs}` | false | 角色调试绘制 |
| `DDCvar.DrawVisLogShapesForFoleySounds` | false | 音效可视化 |

> **蒸馏点 1｜对照实验台模式**
> 官方 Sample 的真正价值不在「实现了什么」，而在**同一套上层逻辑下并排跑两套底层**，
> 用 cvar 热切换做 A/B。要学的是这个骨架：`cvar → 参数集 → 同接口的不同实现`。

### 碰撞与网络

- 新增 Trace 通道 `ECC_GameTraceChannel1 = "Traversable"`（默认 Ignore，只有可穿越体块 opt-in）
- `NetworkPrediction`：`PreferredTickingPolicy=Independent`、`FixedTickFrameRate=60`、
  `SimulatedProxyNetworkLOD=Interpolated`、输入冗余发送 6 帧、容错上限 6
- `p.EnableCharacterAccelerationReplication=1`

---

## 1. 顶层架构：**一个 4 函数接口撑起整个项目**

`BPI_SandboxCharacter_Pawn` —— 全项目的解耦支点，只有四个函数：

```
Getters:
  Get_PropertiesForAnimation()  → S_CharacterPropertiesForAnimation
  Get_PropertiesForCamera()     → S_CharacterPropertiesForCamera
  Get_PropertiesForTraversal()  → S_CharacterPropertiesForTraversal
Setters:
  Set_CharacterInputState(S_PlayerInputState)
```

配套 `BPI_SandboxCharacter_ABP`（标记 `bThreadSafe` / `BlueprintThreadSafe`）：

```
  Get_Gait()                    → E_Gait
  Get_PoseHistory()             → PoseHistoryReference
  Get_/Set_InteractionTransform → Transform
  Set_NotifyTransition(ReTransition, ToLoop)
```

### 为什么这是最重要的一处设计

```
                    ┌──────────────────────────┐
                    │ BPI_SandboxCharacter_Pawn│  ← 唯一的耦合面
                    └────────────┬─────────────┘
        ┌────────────────────────┼────────────────────────┐
        │                        │                        │
  SandboxCharacter_CMC    SandboxCharacter_Mover    （任意第三实现）
   (ACharacter 派生)         (APawn 派生)
        │                        │
        └────────────────────────┴─── 下游全部无感知 ───┐
                                                        │
   AnimBP · GameplayCamera · AC_TraversalLogic · AC_FoleyEvents
   AC_SmartObjectAnimation · AC_VisualOverrideManager · StateTree
```

**接口隔离原则（ISP）在蓝图工程里的教科书级落地**：不是给一个大而全的
`GetCharacterProperties`，而是**按消费者切三份**——动画要 18 个字段、相机只要 4 个、
穿越只要 6 个。好处是任一消费者的需求变化不会污染其他消费者的契约。

> **蒸馏点 2｜结构体即契约**
> 蓝图项目最大的失控源是「到处 Cast 到具体角色类然后拿变量」。GASP 用
> `接口 + UserDefinedStruct` 把跨系统调用压缩成**一次接口调用 + 一次结构体解包**，
> 既消灭了 Cast 依赖，又天然对多线程动画友好（结构体是值拷贝）。

---

## 2. 数据契约层（完整词汇表）

### 枚举（`Content/Blueprints/Data/E_*`）

| 枚举 | 取值 |
|---|---|
| `E_Gait` | Walk, Run, Sprint |
| `E_MovementState` | Moving, Idle |
| `E_MovementMode` | OnGround, InAir, Sliding, Traversing |
| `E_RotationMode` | OrientToMovement, Strafe, Aim |
| `E_Stance` | Stand, Crouch |
| `E_MovementDirection` | F, B, LL, LR, RL, RR |
| `E_MovementDirectionBias` | LeftFootForward, RightFootForward |
| `E_TraversalActionType` | (None), Vault, Hurdle, Mantle |
| `E_AnalogStickBehavior` | Fixed/Variable Speed × Single Gait/Walk-Run |
| `E_ExperimentalStateMachineState` | Idle/Locomotion/InAir Loop、三个 Transition to *、Idle Break、Transition to Slide、Slide Loop |

`E_MovementDirection` 的 **LL/LR/RL/RR** 是理解 GASP 转向的关键：
不是「左/右」而是「**朝左·左脚在前 / 朝左·右脚在前 / 朝右·左脚在前 / 朝右·右脚在前**」——
把**步态相位**编进了方向枚举，这样 Chooser 选动画时能直接避开换脚穿模。
对应六条 `Curve_RotationOffset_{F,B,LL,LR,RL,RR}`。

`E_TraversalActionType` 三种语义（来自资产内嵌 ToolTip 原文）：
- **Vault** — 越过薄障碍并落在相近高度的地面（矮栅栏）
- **Hurdle** — 越过薄障碍并进入下落状态（高栅栏 / 对面无地板）
- **Mantle** — 攀上物体，不越过

### 结构体（`S_*`）

```
S_PlayerInputState          WantsTo{Aim,Crouch,Sprint,Strafe,Walk}          ← 纯意图，5 个 bool
S_MoverCustomInputs         Gait, MovementDirection, RotationMode,
                            RotationOffset, ControlRotationRate, WantsToCrouch ← 进入网络仿真的输入

S_CharacterPropertiesForAnimation (18)
   ActorTransform, Velocity, InputAcceleration, OrientationIntent,
   CurrentMaxAcceleration, CurrentMaxDeceleration, SteeringTime,
   Gait, Stance, RotationMode, MovementMode, MovementDirection, InputState,
   AimingRotation, GroundLocation, GroundNormal, JustLanded, LandVelocity
S_CharacterPropertiesForCamera     CameraMode, CameraStyle, Gait, Stance
S_CharacterPropertiesForTraversal  Capsule, Mesh, MotionWarping, Gait, MovementMode, Speed

S_ChooserOutputs        UseMM, Tags, BlendTime, BlendProfile, StartTime, MMCostLimit
S_BlendStackInputs      Anim, Loop, BlendTime, BlendProfile, StartTime, Tags
S_MovementDirectionThresholds   FL, FR, BL, BR                  ← 四象限角度阈值

S_TraversalCheckInputs   TraceOriginOffset, TraceEndOffset, TraceForwardDirection,
                         TraceForwardDistance, TraceRadius, TraceHalfHeight
S_TraversalCheckResult   ActionType, HasFrontLedge/BackLedge/BackFloor,
                         Front/BackLedgeLocation+Normal, BackFloorLocation, BackLedgeHeight,
                         ObstacleHeight, ObstacleDepth, HitComponent,
                         ChosenMontage, PlayRate, StartTime
S_TraversalChooserInputs ActionType, HasFrontLedge/BackLedge/BackFloor, ObstacleHeight/Depth,
                         BackLedgeHeight, DistanceToLedge, Speed, Gait, MovementMode, PoseHistory
S_TraversalChooserOutputs ActionType, MontageStartTime
```

> **蒸馏点 3｜`S_ChooserOutputs.UseMM`**
> Chooser 的输出里有一个开关决定「这次到底走不走 Motion Matching」。
> 也就是说 **MM 不是唯一路径，而是 Chooser 的一个分支**——需要精确控制的片段
> （过场、交互、穿越）直接指定动画走 BlendStack，其余交给 MM。这是 GASP 最实用的一条经验。

---

## 3. Pawn 层：CMC 与 Mover 的真实差异

### 组件树对比（从 `_GEN_VARIABLE` 提取，均为事实）

| | `SandboxCharacter_CMC` | `SandboxCharacter_Mover` |
|---|---|---|
| 基类 | `ACharacter`（Capsule/Mesh/CMC 为 **native**） | `APawn`（全部 **蓝图自建**） |
| 移动 | 原生 `CharacterMovementComponent` | `CharacterMover` (`UCharacterMoverComponent`) |
| 碰撞/网格 | 继承自 ACharacter | `Capsule` + `SkeletalMesh` 手动添加 |
| 相机 | SpringArm + GameplayCamera | SpringArm + `Camera` + GameplayCamera |
| 导航 | CMC 内建 | **`NavMover`** 独立组件 |
| 特有 | **`AC_PreCMCTick`** | — |
| 共有 | `AC_TraversalLogic` `AC_FoleyEvents` `AC_SmartObjectAnimation` `AC_VisualOverrideManager` `VisualOverride` `MotionWarping` `DefaultSceneRoot` | 同左 |

### `AC_PreCMCTick` —— CMC 架构缺陷的补丁

资产内嵌注释原文：

> *"This is a simple component which allows us to execute certain functions on the CBP
> before the CMC, using the tick pre-requisite system."*

它是一个几乎空的 ActorComponent：只有一个 `Tick` 事件 + 一个 `Tick__DelegateSignature`
多播委托。存在的唯一理由是**借 tick prerequisite 系统抢在 CMC 之前跑**，
让角色蓝图能在 CMC 消费输入之前把输入写好。

**Mover 不需要它**——因为 Mover 有显式的输入生产阶段。这是两套框架最本质的差异：

```
CMC :  Tick 顺序是隐式的 → 需要 tick prerequisite 打补丁 → 输入/移动/动画的时序脆弱
Mover: ProduceInput → SimulationTick → 显式阶段 → 时序是框架保证的
```

> **蒸馏点 4｜从「补丁」反推框架缺陷**
> 一个只有 6 行的空组件，比任何文档都清楚地说明了 CMC 的问题所在。
> 读官方 Sample 时，**找那些「看起来多余的胶水」，它们标记着框架的痛点**。

### 输入绑定

两者共享 `IMC_Sandbox`：`IA_{Move, Look, Look_Gamepad, Jump, Crouch, Sprint, Walk, Strafe, Aim}`
+ 裸键 `Gamepad_DPad_Up/Down`、`MouseScrollUp/Down`。

差异：
- CMC 独有 `IA_Move_WorldSpace`
- Mover 独有 `IA_TwinStick_AimDirection`（对应 `CameraRig_TwinStick`）
- `PC_Sandbox` 额外持有 `IA_NextPawn` / `IA_NextVisualOverride` / `IA_TeleportToTarget`（调试）

---

## 4. Mover 深度解析

### 4.1 输入注入：`MoverCustomInputs_PreSim_*`

Mover Pawn 上存在这一组临时变量（事实提取）：

```
MoverCustomInputs_PreSim_Gait
MoverCustomInputs_PreSim_MovementDirection
MoverCustomInputs_PreSim_RotationMode
MoverCustomInputs_PreSim_RotationOffset
MoverCustomInputs_PreSim_ControlRotationRate
MoverCustomInputs_PreSim_WantsToCrouch
```

配合事件参数 `K2Node_Event_Desired_Input_State` + `K2Node_Event_DeltaSeconds`，
可确认：Pawn 在 **PreSimulationTick / ProduceInput** 阶段把 `S_MoverCustomInputs` 打包进
仿真输入（`MoverInputCmdContext`）。

### 4.2 决定性设计：**动画决策被上移进了仿真层**

对比两个分支计算 `MovementDirection` 的位置：

| | 计算地点 | 依据 |
|---|---|---|
| CMC | **AnimBP 内** | CMC_ABP 依赖 `S_MovementDirectionThresholds` + `E_MovementDirectionBias` |
| Mover | **Pawn 内** | Mover Pawn 上有 `Get_MovementDirectionAndOffset` → (MovementDirection, RotationOffset)、`Get_MovementDirectionFromThresholds`、`Get_MovementDirectionThresholds`，并引用 `CHT_RotationOffsetCurve` |

Mover Pawn 甚至直接调用 Chooser（`MakeChooserEvaluationContext` / `AddChooserStructInput` /
`AddChooserObjectInput` / `EvaluateObjectChooserBase` / `K2Node_EvaluateChooser2`）来求
`RotationOffset`——**Chooser 求值发生在 Pawn 的仿真输入阶段，不是动画层**。

**原因**：Mover 的网络预测要求仿真可**重放（re-simulate）**。任何影响移动结果的量
必须是仿真输入的一部分，而不能来自动画线程（动画不参与回滚）。
`RotationOffset` 会影响角色朝向 → 影响移动 → 必须进 `S_MoverCustomInputs`。

> **蒸馏点 5｜网络预测倒逼架构分层**
> 「什么该进仿真、什么该留在表现层」不是风格问题，是**回滚正确性**问题。
> 判据：**这个量会不会影响下一帧的位置/速度？** 会 → 进 InputCmd；不会 → 留在动画层。
> GASP 用同一个功能在两个分支的不同落点，把这条判据演示得极清楚。

### 4.3 自定义 MovementMode / Transition

```
BP_MovementMode_Walking   ┐
BP_MovementMode_Falling   ├─ 继承 BaseMovementMode
BP_MovementMode_Slide     ┘
BP_MovementTransition_ToSlide    ┐
BP_MovementTransition_FromSlide  ┘ 继承 BaseMovementModeTransition
```

**Transition 契约**（从 `BP_MovementTransition_FromSlide` 提取到的完整类型集）：

```
Evaluate(MoverTickStartData{ InputCmd : MoverInputCmdContext
                           , SyncState : MoverSyncState
                           , AuxState  : MoverAuxStateContext }
        , TimeStep : MoverTimeStep)
   → TransitionEvalResult
上下文可达：MoverComponent / CharacterMoverComponent、MoverBlackboard、
           ProposedMove{ LinearVelocity, AngularVelocityDegrees, EMoveMixMode }
```

**MovementMode 读仿真输入的方式**（事实）：

```
K2_GetMoverComponent → K2_GetDataFromCollection(DidSucceed, TargetAsRawBytes)
                     → 解出 S_MoverCustomInputs {Gait, MovementDirection, RotationMode,
                                                 RotationOffset, ControlRotationRate, WantsToCrouch}
Slide 额外用：TryGetFloorCheckHitResult → OutHitResult   （地面法线求坡度，配 DegAcos）
共用：ComposeRotators / NormalizedDeltaRotator / Quat_Rotator / MapRangeClamped / FClamp
设置类：CommonLegacyMovementSettings、CharacterDefaultInputs、AuxStateCollection
```

注意 `K2_GetDataFromCollection` 返回 **raw bytes** —— Mover 的 `FMoverDataCollection`
是类型擦除的数据袋，自定义输入/状态以字节块存取。这是它能让蓝图扩展仿真状态的机制。

### 4.4 AI 接入

Mover Pawn 上有 `ConsumeNavMovementData → (OutMoveInputIntent, OutMoveInputVelocity, ReturnValue)`，
由 `NavMover` 组件提供。**AI 与玩家走同一条 `ProduceInput` 管线**，只是输入来源不同。
CMC 分支则依赖 `AddMovementInput` 的传统路径。

---

## 5. 动画层

### 5.1 AnimGraph 节点清单（事实提取，`SandboxCharacter_Mover_ABP`）

```
核心 MM 三件套 : MotionMatching · BlendStack(+Input/Result) · PoseSearchHistoryCollector
Warping        : OrientationWarping · StrideWarping · Steering · OffsetRootBone
混合            : Inertialization · DeadBlending · TwoWayBlend
                 BlendListByBool/ByEnum/ByInt · ApplyMeshSpaceAdditive · BlendSpacePlayer
分层            : LinkedAnimLayer · LinkedInputPose · Slot
IK/骨骼        : ControlRig(CR_Biped_FootPlacement) · LegIK · ModifyBone · CopyBone
                 ComponentToLocalSpace / LocalToComponentSpace
状态机          : StateMachine · StateResult · TransitionResult · CustomTransitionResult
                 TransitionPoseEvaluator
其他            : SaveCachedPose/UseCachedPose · ResetRoot · IdentityPose
```

线程安全：`BlueprintThreadSafeUpdateAnimation` + `/Script/PropertyAccessNode`
（对应 `DDCVar.ThreadSafeAnimationUpdate.Enable = true`）。

### 5.2 Motion Matching 数据组织（四层）

```
Content/Characters/UEFN_Mannequin/Animations/MotionMatchingData/
├── Schemas/            20 个 PSS_*   ← 特征向量定义（"用什么匹配"）
├── Channels/            3 个 PSC_*   ← 自定义特征通道
├── Normalization_Sets/  4 个 PSN_*   ← 跨库归一化（Dense/Sparse/ExtremeSparse/Relaxed）
├── Databases/           Dense/ Sparse/ Extreme_Sparse/ Relaxed/ + PSD_Traversal 等
└── CHT_PoseSearchDatabases{,_Dense,_Sparse,_ExtremeSparse,_Relaxed,_Mover}  ← 选库决策
```

**`PSS_Default` 特征向量构成**（事实）：

```
通道类型 : Group / Trajectory / Position / Velocity / Heading
参与骨骼 : pelvis, foot_l, foot_r
分组     : FeetVelZ（含 EComponentStrippingVector::StripZ —— 部分通道剥离 Z 分量）
朝向轴   : EHeadingAxis::Y
预处理   : EPoseSearchDataPreprocessor::NormalizeWithCommonSchema  → 指向 Normalization_Sets
其他     : MirrorDataTable（镜像）· 每通道 Weight · PoseSearchTrajectorySample.Offset（时间采样点）
```

Schema 按语义拆了 20 份（`PSS_Idle` / `_Jump` / `_Relaxed_Pivots` / `_Relaxed_Stops` /
`_Relaxed_SprintPivots` / `_Traversal` …）——**不同动作族用不同的特征权重**。
例如 pivot 更看重轨迹曲率，stop 更看重速度衰减。

### 5.3 Chooser：**离散降维 + 连续匹配** 的两级架构

`CHT_PoseSearchDatabases`（顶层）：
- `ContextObjectTypeClass = SandboxCharacter_CMC_ABP_C`
- 一个 `FloatRangeColumn` 绑定 `MMDatabaseLOD`
- 结果是 **`NestedChooser`** → 分派到 `_Dense` / `_Sparse` / `_ExtremeSparse`
- `OutputObjectType = PoseSearchDatabase`

`CHT_PoseSearchDatabases_Dense`（第二层）决策列（事实）：

```
EnumColumn : Gait · MovementMode · MovementState · Stance
BoolColumn : InAir · IsPivoting · IsStarting · JustLanded_Heavy · JustLanded_Light · JustTraversed
FloatRangeColumn : (速度等连续量)
      ↓
~27 个窄数据库：
  PSD_Dense_Stand_{Run,Sprint}_{Loops,Starts,Stops,Pivots,SpinTransition}
  PSD_Dense_Stand_{Run,Sprint,Idle}_Lands_{Heavy,Light}
  PSD_Dense_Stand_{Idles,TurnInPlace,Run_FromTraversal}
  PSD_Dense_Crouch_{Idles,TurnInPlace,Walk_Loops,Walk_Starts,Walk_Stops,Walk_Pivots}
  PSD_Dense_Jumps{,_Far,_FromTraversal}
```

> **蒸馏点 6｜MM 不是「一个大库搜一切」**
> 正确用法是 **Chooser 先用离散游戏状态把搜索空间砍到一个窄库，MM 再在库内做连续代价匹配**。
> 好处：① 搜索成本随库大小线性下降 ② 语义边界由设计师控制，不会跨状态选出诡异动画
> ③ 每个库可以配不同 Schema（不同特征权重）。
> `MMDatabaseLOD` 那一层则把**性能档位**也做成了 Chooser 的一列——同一套决策表，四种密度。

### 5.4 两个 ABP 的差异（事实）

| | `SandboxCharacter_Mover_ABP` | `SandboxCharacter_CMC_ABP` |
|---|---|---|
| MM 选库 | `CHT_PoseSearchDatabases_Relaxed` | `CHT_PoseSearchDatabases` |
| 实验状态机数据 | `CHT_MoverCharacterAnimations` | `CHT_CMCCharacterAnimations` |
| 方向计算 | 由 Pawn 传入 | 本地算（`S_MovementDirectionThresholds` + `E_MovementDirectionBias`） |
| 特有模块 | `/Script/ControlRig`（`CR_Biped_FootPlacement`） | `/Script/CurveExpression`（`StrafeOffsetCurveContainer`） |
| AimOffset | `BS_Neutral_AO_Stand_NoSmoothing` | `BS_Neutral_AO_Stand` |
| Leans | `BS_Relaxed_{Walk,Run}_Leans` + `BS_Relaxed_Lean_Head` | `BS1D_Additive_Lean_Run` |

两者都依赖 `/Script/Mover` —— 即使 CMC 分支也链接了 Mover 模块（共享类型）。

---

## 6. Traversal 管线（`AC_TraversalLogic`）

模块依赖：`Chooser` `PoseSearch` `MotionWarping` `Mover` `AnimGraphRuntime` `AnimationWarpingRuntime` `PhysicsCore`

**完整调用链**（函数集为事实，顺序为依据数据流的推断）：

```
1. Get_PropertiesForTraversal()          ← BPI，拿 Capsule/Mesh/MotionWarping/Gait/MovementMode/Speed
2. GetTraversalCheckInputs()             ← Pawn 提供 trace 参数（6 个字段）
3. CapsuleTraceSingle(Radius, HalfHeight, ...) → 命中障碍
       ↑ 走 "Traversable" 自定义通道（ECC_GameTraceChannel1）
       ↑ 目标资产：Levels/LevelPrototyping/LevelBlock_Traversable
4. 前缘/后缘/后地板检测 → 填 S_TraversalCheckResult
       (HasFrontLedge / HasBackLedge / HasBackFloor / ObstacleHeight / ObstacleDepth / BackLedgeHeight)
5. Get_PoseHistory()                     ← BPI_ABP（线程安全）
6. 组装 S_TraversalChooserInputs（含 PoseHistory）
   → EvaluateObjectChooserBase(CHT_TraversalMontages_{CMC|Mover})
   → GetChooserStructOutput_Value → S_TraversalChooserOutputs{ActionType, MontageStartTime}
       ↑ Schema: PSS_Traversal_Chooser —— 用 MM 代价给 Montage 打分选最贴合当前姿态的那条
7. GetMotionWarpingWindowsForWarpTargetFromAnimation → OutWindows
   GetCurveValueFromAnimation → OutValue        （配合 AM_DistanceFromLedge 烘的曲线）
   RemoveWarpTarget / 设置 warp target
8. HasAuthority 分支 →
   CreateProxyObjectForPlayMontage(PlayRate, StartingPosition)        ← CMC
   CreateProxyObjectForPlayMoverMontage(PlayRate, StartingPosition)   ← Mover
```

**三个 Chooser 通道**：`PSC_DistanceToTraversalObject` / `PSC_Traversal_Pos` / `PSC_Traversal_Head`
是为穿越专门写的自定义 PoseSearch 特征通道。

> **蒸馏点 7｜用 Motion Matching 做「选片段」而不只是「选姿势」**
> 传统做法是 if/else 挑 Montage。GASP 把候选 Montage 全喂给 PoseSearch，
> 用**当前 PoseHistory 与各 Montage 起始段的匹配代价**来选，并直接得到最佳 `StartTime`
> （从 Montage 中段切入）。这让穿越动作的接入几乎无跳变。
> `S_TraversalCheckResult.StartTime` 和 `SmartObjectSelectionOutputs.Cost/StartTime` 是同一手法。

---

## 7. 外围系统

### 7.1 相机 —— 新 Gameplay Cameras 框架

```
CameraAsset_SandboxCharacter
  ├─ CameraDirector_SandboxCharacter (BlueprintCameraDirector)
  └─ Rigs/
      CameraRig_BaseDefaults · CameraRig_CollisionOffset · CameraRig_CrouchOffset
      CameraRig_{Close,Medium,Far}_{Freecam,Strafe,Aim}   ← 3 距离 × 3 模式 = 9
      CameraRig_TwinStick · CameraRig_DebugView
      CameraRigPrefab_BasicThirdPersonBehavior
  组合机制：CameraRigTransition / EnterTransitions / SmoothBlendCameraNode(ESmoothCameraBlendType)
  参数：InstancedPropertyBag(DefaultParameters)
  决策：CHT_CameraRig（Chooser）+ E_CameraMode / E_CameraStyle
```

`CameraMode × CameraStyle` 二维矩阵由 Chooser 选 Rig，Rig 之间用 Transition 图混合。
**取代了传统 SpringArm + 手写 Lerp 的做法**（`DDCVar.NewGameplayCameraSystem.Enable=true`）。

### 7.2 AI + SmartObject

```
AIC_NPC_SmartObject
ST_NPC_SandboxCharacter_SmartObject          （主 StateTree）
ST_NPC_SandboxCharacter_Patrol_Subtree       （子树）
Tasks: STT_FindSmartObject · STT_ClaimSlot · STT_UseSmartObject
       STT_PlayAnimFromBestCost · STT_PlayAnimMontage · STT_AddCooldown
       STT_FindRandomLocation · STT_FocusToTarget · STT_ClearFocus
       STT_SetCharacterInputState · STT_CharacterIgnoreCollisionsWithOtherActor
Conditions: STC_CheckCooldown        Evaluators: STE_GetAIData
```

`AC_SmartObjectAnimation` 的 Chooser 契约：

```
SmartObjectSelectionInputs  { PoseHistoryNode, TargetAngle, TargetDistance }
SmartObjectSelectionOutputs { Cost, StartTime }
SmartObjectAnimationPayload { MontageToPlay, StartTime, PlayTime, Playrate,
                              NumLoops, RandomPlaytimeVariance,
                              UseWarpTarget, WarpTargetTransform }
```

- 用 `/Script/ProxyTable`（`CHPT_SmartObject_Bench` / `CHPA_SmartObject`）做**按角色的动画间接层**——
  同一个 SmartObject 定义，不同角色代入不同动画表。
- `STT_PlayAnimFromBestCost` + GameplayTag `StateTree.SmartObject.MotionMatch.CostSuccess`：
  **MM 代价作为 StateTree 的转移条件**——代价过高就换一个接近动作/换槽位。
- `Is_Mover_Result` + `IsDedicatedServer` 分支：双后端 + 服务器裁剪。

### 7.3 Foley 音频

`Foley.Event.*` GameplayTag 体系（Walk/Run/RunBackwds/RunStrafe/Jump/Land/Scuff/ScuffPivot/
ScuffWall/Handplant/Tumble/Slide.Loop）+ `BP_AnimNotify_FoleyEvent*` 系列 Notify
+ `AC_FoleyEvents` 组件 + `PlayFoleyEvent`。
配套 AnimModifier 自动烘焙：`AM_FootSteps_{Walk,Run,Modulation}`、`AM_FootSpeed_{L,R}`、
`AM_BakePhaseCurveFromFootstepNotifies`。

> **蒸馏点 8｜AnimModifier 是被严重低估的生产力工具**
> GASP 有 18 个 `AM_*`：自动打脚步 Notify、烘 FootSpeed 曲线、烘 Warping Alpha、
> 烘 DistanceFromLedge、批量改名/重排/删除曲线。
> 上千个动画资产的元数据**没有一个是手工标的**。这是 Sample 里最容易搬走、
> 收益最直接的一块。

---

## 8. 可迁移的设计模式总结

| # | 模式 | 一句话 |
|---|---|---|
| 1 | **接口即唯一耦合面** | 4 个函数的 BPI 让 CMC/Mover 可整体替换，下游零改动 |
| 2 | **按消费者切分数据契约** | 一个消费者一个 Struct，而不是一个大 Struct 供所有人 |
| 3 | **cvar 参数化的对照实验台** | 22 个 DDCvar 把「实现」变成「可热切换的配置」 |
| 4 | **Chooser 降维 + MM 匹配** | 离散状态选窄库，连续代价选帧 |
| 5 | **MM 当代价函数用** | 选 Montage、选 SmartObject 槽位、求最佳切入 StartTime |
| 6 | **仿真/表现分层由回滚正确性决定** | 影响下帧位置的量必须进 InputCmd |
| 7 | **Chooser 输出里带「要不要用 MM」开关** | MM 是分支之一，不是唯一路径 |
| 8 | **AnimModifier 全自动化动画元数据** | 曲线/Notify/相位全部烘焙，不手工标 |
| 9 | **ProxyTable 做角色维度的间接层** | 同一套逻辑，不同角色代入不同资产表 |
| 10 | **把步态相位编进方向枚举** | LL/LR/RL/RR 让 Chooser 天然避开换脚穿模 |

---

## 9. 陷阱与工程边界

1. **`E_MovementMode` 的枚举值从 4 开始**（NewEnumerator4..7）——说明前面删过值。
   蓝图 UserDefinedEnum 删值会留洞，序列化的旧数据可能错位。**改枚举前先确认没有已保存的引用。**
2. **`bTickPhysicsAsync=False` 是硬约束**。Mover 的 NetworkPrediction 依赖同步物理，
   开异步物理会破坏回滚确定性。
3. **`NetworkPrediction` 用的是 Independent ticking + 60Hz 固定帧**，
   `SimulatedProxyNetworkLOD=Interpolated`。改这些会直接影响手感与带宽。
4. **`Traversable` 是自定义 Trace 通道且默认 Ignore**——新加的可穿越几何体必须显式设为 Block，
   否则 trace 静默失败、穿越不触发且无报错。
5. **两个 ABP 都链接 `/Script/Mover`**，不能简单地把 CMC 分支从 Mover 插件解耦。
6. **默认 MCP 面极窄**（蒸馏时的配置）：`unreal-mcp` 只注册了 `AgentSkillToolset`
   （ListSkills / GetSkills / CreateSkill / UpdateSkill），**没有资产读写、蓝图图操作、
   Actor 操作、Python 执行**。任何「用 MCP 改蓝图」的计划在这套配置下都走不通，
   只能靠编辑器 UI 或离线解析。
7. **Montage 的 CompositeSections 与 Notifies、AnimGraph 节点，均无 MCP 接口**（已实测）。

---

## 附：离线解析方法（可复用）

```bash
# 提取任意 .uasset 的 Name/Import 表
grep -aoE '[ -~]{4,}' Foo.uasset | sort -u

# 模块依赖
grep -aoE '/Script/[A-Za-z0-9_]+' Foo.uasset | sort -u
# 资产依赖
grep -aoE '/Game/[A-Za-z0-9_/]+'  Foo.uasset | sort -u

# 蓝图被调函数（CallFunc_<Func>_<Pin> 反推）
grep -aoE 'CallFunc_[A-Za-z0-9_]+' Foo.uasset \
  | sed -E 's/^CallFunc_//; s/_(ReturnValue|self_CastInput|ImplicitCast)$//' | sort -u

# 组件树
grep -aoE '[A-Za-z0-9_]+_GEN_VARIABLE' Foo.uasset | sed 's/_GEN_VARIABLE//' | sort -u

# UserDefinedStruct 成员（成员_序号_GUID）
grep -aoE '^[A-Za-z][A-Za-z0-9_ ]+_[0-9]+_[0-9A-F]{32}$' \
  <(grep -aoE '[ -~]{3,}' Foo.uasset) | sed -E 's/_[0-9]+_[0-9A-F]{32}$//' | sort -u
```

脚本：`scratchpad/uex.sh`（通用提取）、`scratchpad/bpdump.sh`（蓝图结构还原）
