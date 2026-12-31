# GASP 蓝图逻辑 — 经官方 MCP 实时读取（UE 5.8.4）

> **来源（2026-11-03）.** `GameAnimationSample` 在 `D:/UE_5.8`（5.8.4）里带界面启动，加
> `-ModelContextProtocolStartServer`；通过 Epic MCP（`AllToolsets` + VibeUE）逐个读取：
> `BlueprintTools.read_graph_dsl`（函数与事件图）、`ControlRigTools.list_graphs/list_nodes`
> （RigVM 图）、`execute_python_code`（`auto_save=false`，CDO 默认值），并通过同一通道调用
> BlueprintDumpTool 的 `DumpBPFolder` / `DumpAnimBP`（姿态链、状态机转换、结构体字段）。
> 工具：[`<STUDIO>/tools/anim-dump/mcp-live/`](<STUDIO>/tools/anim-dump/mcp-live/README.md)。
> 资产结构（Chooser / Schema / Database）见 [`asset-dump-5.8.md`](asset-dump-5.8.md)；本文只记
> **蓝图里的逻辑与数值**。原始导出不入库（Epic Content Licence），只记录结构与数字。

## 0. 覆盖与读法

| 项 | 结果 |
|---|---|
| 蓝图资产（`/Game`，排除 MetaHumans / StarterContent / LevelPrototyping） | 129 个：Blueprint 102、AnimBlueprint 15、ControlRigBlueprint 8、WidgetBlueprint 4 |
| `read_graph_dsl` | 704 / 715 个图；失败的 11 个全部是「变量 = InterpTo(变量, …)」自反馈，DSL 报 *Cycle detected*，由 `DumpBP` / `DumpAnimBP` 补齐 |
| Control Rig | 131 / 131 个图（节点列表） |
| 写入 | 0 —— 每次 `execute_python_code` 回报 `saved_packages=[]`、`dirtied_packages=[]` |

**三种输出各缺一块，必须对照读：**

| 输出 | 强项 | 丢失的东西 |
|---|---|---|
| MCP DSL | 控制流、函数调用链、enum 字面量、数值常量 | 结构体 Break 的**字段名**（渲染成 `BreakSXxx(...)`），部分成员 Get 渲染成 `(ToolMenus\|Get)`；AnimGraph / 状态机 / RigVM 图为空 |
| `DumpBP` / `DumpAnimBP` | 字段名（`TraversalCheckResult.BackLedgeLocation`）、状态机转换条件与混合时间、姿态链、相对父类的默认值差异 | Return 节点的 enum 字面量（`-> Return` 空）、蓝图自定义变量的默认值 |
| `execute_python_code` 读 CDO | 蓝图变量的实际默认值 | —— |

**枚举陷阱**：GASP 的 UserDefinedEnum 内部名与显示顺序无关。DSL / T3D 里出现的是内部名：

| 枚举 | 内部名 → 显示名 |
|---|---|
| `E_MovementMode` | 4=OnGround, 5=InAir, 6=Sliding, 7=Traversing, 9=Ragdoll, 10=Flying |
| `E_MovementState` | 4=Idle, 0=Moving |
| `E_Gait` | 0=Walk, 1=Run, 2=Sprint |
| `E_RotationMode` | 0=OrientToMovement, 1=Strafe, 2=Aim |
| `E_Stance` | 0=Stand, 1=Crouch |
| `E_MovementDirection` | 0=F, 1=B, 3=LL, 2=LR, 4=RL, 5=RR |
| `E_TraversalActionType` | 0=None, 1=Vault, 2=Hurdle, 3=Mantle |
| `E_ExperimentalStateMachineState` | 0=Idle Loop, 3=Transition to Idle Loop, 1=Locomotion Loop, 4=Transition to Locomotion Loop, 2=In Air Loop, 5=Transition to In Air Loop, 6=Idle Break, … |

（「NewEnumerator4」= OnGround，不是第 5 项。`resolve_enums.py` 按此表给 DSL 加 `«显示名»` 注记。）

## 1. 角色 → Mover 输入（`SandboxCharacter_Mover`）

`ProduceInput(SimTimeMs)` 每个模拟帧组装两份输入并放进 `MoverInputCmdContext.InputCollection`：

| 结构 | 字段 ← 来源 |
|---|---|
| `CharacterDefaultInputs` | `MoveInput ← Get_MoveInput`；`ControlRotation ← Get_AimingRotation`；`bIsJumpJustPressed`；`OrientationIntent ← Get_OrientationIntent` |
| `S_MoverCustomInputs`（项目自定义） | `RotationMode ← Get_RotationMode`；`Gait ← Get_Gait`；`ControlRotationRate`；`WantsToCrouch …`（来自 `S_PlayerInputState`）；`MovementDirection, RotationOffset ← Get_MovementDirectionAndOffset` |

**步态（`Get_Gait`）**：
- `WantsToSprint` → 按 RotationMode：OrientToMovement → Sprint；Strafe → `dot(MoveInput, OrientationIntent) > {0.5, -0.1, -0.1}[DDCvar.StrafeStyle]` 时 Sprint，否则 Run；Aim → Run。
- 否则 `WantsToWalk` → Walk。
- 否则读 `DDCvar.AnalogInputStyle`：0 → Run；1 → `SmoothedAnalogInputAmount > 0.7` 为 Run，否则 Walk。

**朝向意图（`Get_OrientationIntent`）**：Mover 标签 `Mover.AnimRootMotion` 存在时朝演员前向；否则按 MovementMode × RotationMode：
OnGround/InAir + OrientToMovement → 输入方向；Strafe → 瞄准旋转前向；Aim → 与瞄准差 > 60° 时转向瞄准，否则输入方向；Sliding → 速度方向；Traversing → 演员前向；Flying → 瞄准前向。

**移动方向离散化（`Get_MovementDirectionAndOffset`）**：输入与运动方向夹角 → `Get_MovementDirectionFromThresholds` → `E_MovementDirection`；然后 Chooser `CHT_RotationOffsetCurve`（输入：MovementMode、MovementDirection）选一条曲线，用夹角查曲线得到 `RotationOffset`，写进 custom input，Walking 模式里用来偏转期望朝向。阈值（`DDCvar.StrafeStyle=0`，OrientToMovement）：
F/B 时 FL/FR = ±60°、BL/BR = ±120°；处于 LL/LR/RL/RR 时 ±40° / ±140°（**滞回**，防止在 90° 附近来回翻）。StrafeStyle=1 时放宽到 ±140° / ±120°。

**Traversal 入口（`CanDoTraversal`）**：仅 OnGround，且 `DefaultSlot` 无蒙太奇、`AC_TraversalLogic` 不在动作中。

## 2. Mover 行走模式（`BP_MovementMode_Walking`，父类 `SmoothWalkingMode`）

| 参数 | 值 | 参数 | 值 |
|---|---|---|---|
| WalkSpeed / Accel | 165 / 500 | Walk/Run TurnStrength | 8 |
| RunSpeed / Accel | 375 / 800 | Sprint TurnStrength | 4 |
| SprintSpeed / Accel | 585 / 300 | GaitChangeDeceleration | 300 |
| CrouchSpeed | 165 | StoppingDeceleration | 1000（落地瞬间 20000） |
| FacingTime Walk/Run · Sprint · Idle | 0.4 · 0.8 · 0.2 | 类默认覆盖 | Acceleration 1000、FacingSmoothingTime 0.5、`bSmoothFacingWithDoubleSpring=false` |

`GenerateWalkMove` 每帧：`RotationOffset` 夹到当前偏差 ±179° 后叠加到期望朝向；有 `Mover.AnimRootMotion` 时用当前速度（根运动驱动）；
`SlopeRelativeVelocity` 时把期望速度旋到地面法线；`MaxSpeedOverride = Crouch ? CrouchSpeed : {Walk,Run,Sprint}[Gait]`；
Sprint 加速度只在速度已超过 RunSpeed 后才用 Sprint 值（先用 Run 加速度起步）。`Transitions[0] = BP_MovementTransition_ToSlide`。

### CMC 版本（`SandboxCharacter_CMC`）的不同

速度是 **向量（前 / 侧 / 后）**，由 `Curve_StrafeSpeedMap` 按速度方向插值（仅 `bUseControllerDesiredRotation` 时）：
Walk 200/180/150，Run 500/350/300，Sprint 700/700/700，Crouch 225/200/180。`MaxAcceleration` Walk/Run 800，Sprint 在 300→700 速度区间从 800 降到 300；
`BrakingDecelerationWalking` 有输入 500 / 无输入 2000；`GroundFriction` Sprint 时 5→3。Strafe/Aim 时 `bUseControllerDesiredRotation=true`，空中 `RotationRate.Yaw=200`，地面 `-1`（无限）。
**同一个 Sample 里 CMC 与 Mover 的手感数值不同**，对比两套角色时不要假设一致。

## 3. AnimBP 更新链（`SandboxCharacter_Mover_ABP`）

`BlueprintThreadSafeUpdateAnimation` → `Update_Logic` = `Update_Trajectory` → `Update_EssentialValues` → `Update_States` → `Update_AimOffset` → `Update_AdditiveLean`。
`InitializeMoverPredictor`：拿到 `MoverComponent` 后构造 `UMoverTrajectoryPredictor` 并 `Setup(Mover)`。
`Update_CVarDrivenVariables` 读 `a.animnode.offsetrootbone.enable`、`DDCvar.MMDatabaseLOD`、`DDCVar.LocomotionSetupMover`（0 = Motion Matching，1 = 实验状态机；组件标签 `Force MM Setup` / `Force SM Setup` 覆盖）、`DDCVar.FootPlacementMode`、`a.AnimNode.FootPlacement.Enable/Debug`。

**轨迹**：`PoseSearchGenerateTransformTrajectoryWithPredictor(HistorySamplingInterval 0.033, HistoryCount 15, PredictionSamplingInterval 0.1, PredictionCount 15)` —— 过去约 0.5 s、未来 1.5 s。派生量：

| 量 | 定义 |
|---|---|
| `Trj_PastVelocity` / `NearFuture` / `Future` | 轨迹速度在 [-0.3,-0.2] / [0.1,0.2] / [0.4,0.5] s |
| `Trj_FutureFacing` | t = 1.5 s 的朝向 |
| `FutureFacingDelta` | 采样 0 / 0.25 / 0.75 / 1.5 s 的累计偏航（相对 OffsetRoot）；单帧跳变 > 200° → 方向强制设为 B |
| `Trj_IsCircling` | 过去与当前角速度 Z 同号且 \|ω\| > 200°/s，且 \|TurnAngle\| > 50°；累计 `Trj_CirclingTime` |

**状态判定（数值即 GASP 默认手感）**：

| 函数 | 条件 |
|---|---|
| `IsMoving` | 轨迹 [0.9,1.0] s 速度 ≠ 0（容差 10） |
| `IsStarting` | 移动中且未来速度 ≥ 当前速度 + 100 |
| `ShouldTurnInPlace` | \|FutureFacingDelta\| ≥ 50° 且 Speed2D < 50 |
| `ShouldSpinTransition` | \|FutureFacingDelta\| ≥ 130° 且 Speed2D ≥ 150 |
| `JustLanded_Light/Heavy` | 本帧 OnGround、上帧 InAir —— **5.8.4 里两个函数条件完全相同**；`HeavyLandSpeedThreshold = -500` 已声明但这两个函数都没读它（要在 ABP 里区分轻 / 重落地需自己补速度条件） |
| `JustTeleported` | 位移 > `TeleportThreshold = 50` |
| `Update_States` | 每个状态（MovementMode / RotationMode / MovementState / Gait / Stance / MovementDirection）都维护 `_LastFrame / _Recent / _Time / _LastStateTime`，「最近」窗口 0.2 s（MovementMode）或 0.1 s；Sprint 且 `Trj_IsCircling` 时 Gait 降为 Run |

**Motion Matching 节点回调**：`Update_MotionMatching` 评估 `CHT_PoseSearchDatabases_Relaxed` → `SetDatabasesToSearch(…, Get_MMInterruptMode)`；
InterruptMode = MovementMode 变化、或（Moving 时）MovementDirection 变化 → `InterruptOnDatabaseChange`，否则 `DoNotInterrupt`。
`Get_MMBlendTime`：OnGround←OnGround 0.5 s，OnGround←InAir 0.2 s；InAir 时上升速度 > 100 为 0.15 s，否则 0.5 s。
`Update_MotionMatching_PostSelection` 记录选中的动画、数据库、`DatabaseTags` 与搜索代价（供调试面板）。

**动态播放速率（`Get_DynamicPlayRate`）**：从当前 BlendStack 动画读曲线 `Enable_Warping`、`MoveData_Speed`、`Max/MinDynamicPlayRate`（缺省 1.25 / 1.0）；
`rate = lerp(1, clamp(Speed2D / MoveData_Speed, Min, Max), Enable_Warping) × lerp(1, map(|ω|,100→400 : 1→1.2), map(CirclingTime, 0→0.5 : 0→1))`。

**Offset Root Bone**：旋转模式 OnGround = Accumulate（有蒙太奇时 Release），Ragdoll = Release；平移模式 有蒙太奇 / InAir = Release，OnGround 移动中 Interpolate、静止 Release；
平移半衰期 Idle 0.1、Moving 0.3。`OrientationWarping` 空间：OffsetRoot 开启时 `RootBoneTransform`，否则 `ComponentTransform`。
`Get_StrafeWarpDirection = lerp(LastNonZeroVelocity, Trj_NearFutureVelocity, map(|ω_z|, 20→100))`。

**AimOffset**：`CriticalSpringDampRotator` 平滑瞄准目标；`AO = (Yaw, Pitch)` 相对 RootTransform；仅 Strafe/Aim 且偏差 ≤ 180°（Moving 时 110°）启用。

## 4. 实验状态机（`LocomotionSetup = 1`）

状态：Idle Loop / Idle Transition / Locomotion Transition / Locomotion Loop / In Air Transition / In Air Loop / Idle Break / Slide Transition / Slide Loop / Debug Flying Loop。
每个状态的 `OnStateEntry_*` 调 `SetBlendStackAnimFromChooser(StateName, E_ExperimentalStateMachineState)` → 评估 `CHT_MoverCharacterAnimations_PoseMatch`（带 Pose History 引用）→ 写 `BlendStackInputs`；无结果置 `NoValidAnim`。
转换（全部 Std 0.20 s，P = 优先级）：

| 从 → 到 | 条件 |
|---|---|
| 任意 → In Air / Slide Transition | MovementMode == InAir / Sliding |
| Conduit / Idle → Locomotion Transition | MovementState == Moving |
| Locomotion → Idle Transition | MovementState == Idle |
| * Transition → * Loop | `NoValidAnim \|\| BlendStackInputs.Loop`，或 `IsAnimationAlmostComplete()`（剩余 ≤ 0.75 s 且非循环） |
| Locomotion Transition → Loop | 坡度 \|Y\| > 15° 且 > 0.75 s；`Trj_CirclingTime > 0.25`；Notify `ToLoop`（Custom 0.2 s） |
| Re-Enter → Locomotion Transition | `IsPivoting()`；MovementDirection 或 Stance 变化；Notify `Re-Transition`；未来朝向偏离起始 > 60°；FacingDelta 跳变 > 200°（P3） |
| Re-Enter → Idle Transition | Stance 变化；`ShouldTurnInPlace()`（P2） |

`OnUpdate_LocomotionTransition`：`FutureFacingOnTransitionStart = RInterpTo(…, Trj_FutureFacing, dt, 4)`。

## 5. Traversal（`AC_TraversalLogic`）

`TryTraversalAction(Inputs)`：
1. 前向胶囊扫掠：起点 `ActorLocation + TraceOriginOffset`，距离由角色给（CMC：`map(前向速度 0→500 : 75→350)`，空中 75，半径 30、半高 86）；命中必须是 `LevelBlock_Traversable`，否则失败。
2. `GetLedgeTransforms` 取前沿 / 后沿；从角色到「前沿 + 法线 × (半径 + 2)」做胶囊「有空间」检测；再从前沿到后沿做顶部扫掠，计算 `ObstacleDepth`；再向下找后方地面 → `HasBackFloor`、`BackLedgeHeight`。
3. 结果写入 Pose History 交互变换（`Set_InteractionTransform`），然后按角色类型评估 **`CHT_TraversalMontages_Mover`** 或 **`_CMC`**（输入：ActionType、HasFrontLedge、HasBackLedge、HasBackFloor、ObstacleHeight、ObstacleDepth、BackLedgeHeight、Speed、MovementMode、Gait），得到 ActionType 与蒙太奇。
4. ActionType ≠ None → 本地 `PerformTraversalAction` + `PerformTraversalAction_Server` → `_Clients`（多播，客户端重放同一结果）；Mover 与 CMC 各有执行分支。

调试：`DDCvar.Traversal.DrawDebugLevel`（≥1 画点、≥3 画胶囊）、`DDCvar.Traversal.DrawDebugDuration`。

## 6. Control Rig `CR_Biped_FootPlacement`

主图节点顺序：`PrepareForExecution` → `Calculate Limb Length`（左右）→ `Init Leg` → `Do Scene Query`（射线）→ `Update Floor Control` → `Update Leg Controls` → `Solve Leg IK` → `Update Pelvis Control`。
变量：腿长、`Ground Normal`、`Roll Limit Degrees`、脚钉住（`LeftFootPinned`/`PinWeight`/`PinTransformWorldSpace`、`MaxFootPinRadius`、`PinYawLimitDegrees`、`FootContactLockThreshold`）、`Enable Slope Warping`、`Pelvis Offset`。
ABP 侧开关：`AllowFootPinning` / `AllowSlopeWarping`（按 MovementMode）、`Biped_FootPlacement_OnBecomeRelevant` 置 `ForceFootPlacementReset`。

## 7. 运行期开关（GASP 自定义 CVar，蓝图里实际读取的）

`DDCvar.MMDatabaseLOD` · `DDCVar.LocomotionSetupMover` / `LocomotionSetupCMC` · `DDCVar.ExperimentalStateMachine.Enable` · `DDCVar.FootPlacementMode` ·
`DDCVar.ThreadSafeAnimationUpdate.Enable` · `DDCvar.OffsetRootBone.TranslationRadius` · `DDCvar.StrafeStyle` · `DDCvar.AnalogInputStyle` · `DDCvar.AimStyle` · `DDCvar.ControlStyle` ·
`DDCvar.DrawCharacterDebugStates/Graphs/Shapes` · `DDCvar.Traversal.DrawDebugLevel/Duration` · `DDCvar.PawnClass` · `DDCvar.VisualOverride` · `DDCVar.NewGameplayCameraSystem.Enable` · `DDCVar.CharacterPhysics.DefaultProfile/DrawDebug`。
（引擎 CVar 见 [`troubleshooting.md`](troubleshooting.md) §1。）

## 8. 重跑

```bash
"D:/UE_5.8/Engine/Binaries/Win64/UnrealEditor.exe" <abs .uproject> -ModelContextProtocolStartServer -ModelContextProtocolPort=8000 -unattended -nosplash -RenderOffScreen -NoSound
python "$DSH_UE_STUDIO_ROOT/tools/anim-dump/mcp-live/mcp_distill.py" --out <dir> --roots /Game
python "$DSH_UE_STUDIO_ROOT/tools/anim-dump/mcp-live/resolve_enums.py" <Project>/Saved/BlueprintDumps <dir>/dsl <dir>/dsl_resolved
```
