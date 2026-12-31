# GASP 资产无头导出 — UE 5.8.4 实测（Chooser 决策表 / Schema 通道 / Database 偏置）

> **How this was made (2026-11-03).** Game Animation Sample project (last opened in 5.8.3,
> `EngineAssociation` repointed to the `D:/UE_5.8` source build, `Build.version` **5.8.4**),
> `PythonScriptPlugin` + `EditorScriptingUtilities` enabled, engine plugin modules built once
> (`Build.bat UnrealEditor Win64 Development -Project=…`). Then:
>
> ```bash
> bash <STUDIO>/tools/anim-dump/headless/run-headless.sh --engine D:/UE_5.8 --project <abs>/GameAnimationSample.uproject
> # → DONE — ANIM_DUMP RESULT exported=268 failed=0
> ANIM_DUMP_CLASSES="UserDefinedEnum;UserDefinedStruct" bash <STUDIO>/tools/anim-dump/headless/run-headless.sh … --out <dir>
> # → DONE — exported=63 failed=0
> python -I <STUDIO>/tools/anim-dump/headless/chooser_t3d_to_md.py --enums <dir>/t3d/UserDefinedEnum <dump>/t3d/ChooserTable/*.t3d
> # → 162 tables (15 assets + nested), 0 columns with unparsed rows
> ```
>
> The raw dump stays in the project's `Saved/` (Epic content licence); this page records the
> **structure** in the studio's words. T3D omits any value equal to its default, so every
> "unset" below was resolved against the 5.8.4 header named next to it.

## 1. 清单

| Class | Count | | Class | Count |
|---|---|---|---|---|
| `PoseSearchDatabase` | 155 | | `ChooserTable` | 15（嵌套共 162 张表） |
| `PoseSearchSchema` | 33 | | `BlendSpace` / `BlendSpace1D` | 12 / 3 |
| `PoseSearchInteractionAsset` | 24 | | `PoseSearchNormalizationSet` | 4 |
| `AnimBlueprint` | 20 | | `ProxyTable` / `ProxyAsset` | 1 / 1 |

## 2. 两套 locomotion 选择表，分属两个 ABP（新发现）

每张 Chooser 的 `ContextData` 绑定了它服务的类：

| Root chooser | Context | 角色 |
|---|---|---|
| `CHT_PoseSearchDatabases` → `_Dense` / `_Sparse` / `_ExtremeSparse` | `SandboxCharacter_CMC_ABP_C` | CMC 角色的 MM 库选择，**按 LOD 分三套** |
| `CHT_PoseSearchDatabases_Relaxed` | `SandboxCharacter_Mover_ABP_C` | Mover 角色的 MM 库选择（多一行 `Sliding`） |
| `CHT_MoverCharacterAnimations_PoseMatch` | `SandboxCharacter_Mover_ABP_C` + `S_CHT_MoverCharacterAnimations_OUT` + `PoseHistoryReference` | 实验状态机（`E_ExperimentalStateMachineState`）每个状态挑动画 |
| `CHT_CMCCharacterAnimations` | `SandboxCharacter_CMC_ABP_C` + `S_ChooserOutputs` | CMC 角色的状态机版 |
| `CHT_TraversalMontages_Mover` / `_CMC`, `CHT_TraversalAnims` | `S_CHT_TraversalMontages_IN/OUT` | 翻越 Montage 选择 |
| `CHT_GetUpMontages`, `CHT_CharacterInteractionPSDs`, `CHT_SmartObject_BenchAnim`, `CHT_RotationOffsetCurve`, `CHT_CameraRig` | 各自 IN/OUT 结构体 | 起身、多人交互、长椅、旋转偏移曲线、相机 |

### 2.1 LOD 根表（CMC）

`CHT_PoseSearchDatabases`：一列 `FloatRangeColumn: MMDatabaseLOD`，行 0 = Any → `_Dense`、
行 1 = [1,1] → `_Sparse`、行 2 = [2,2] → `_ExtremeSparse`，`FallbackResult` = `_Dense`。
**数据库 LOD 是一个 Chooser 列，不是 PoseSearch 的内置功能**——想做 MM LOD，照这个做。

### 2.2 `_Dense` 的两级结构（CMC，LOD 0）

第一级（4 个 `EnumColumn`：MovementMode × Stance × MovementState × Gait）：

| MovementMode | Stance | MovementState | Gait | → 子表 |
|---|---|---|---|---|
| OnGround | Stand | Idle | Any | Stand Idles |
| OnGround | Stand | Moving | Walk / Run / Sprint | Stand Walks / Runs / Sprint |
| InAir | Any | Any | Any | InAir |
| OnGround | Crouch | Idle / Moving | Any | Crouch Idle / Moving |

第二级（`BoolColumn` / `FloatRangeColumn`，**行可重叠**——多行同时命中时 MM 在命中库的并集里搜，
见 [`deep-dive.md`](deep-dive.md) §1.2）：

| 子表 | 列 | 关键阈值 |
|---|---|---|
| Stand Idles | `Speed2D`, `JustLanded_Light`, `JustLanded_Heavy`, `ShouldTurnInPlace` | Idles `Speed2D ∈ [0,20]`；Walk/Run/Sprint Stops 分别 `≥20 / ≥100 / ≥550` cm/s；TurnInPlace 单独一行 |
| Stand Walks / Runs | `IsStarting`, `IsPivoting`, `JustTraversed`, `JustLanded_*`, `ShouldSpinTransition` | Starts / Loops / Pivots / SpinTransition / FromTraversal / Lands_Light / Lands_Heavy 七个库 |
| Stand Sprint | `IsStarting`, `IsPivoting`, `JustLanded_*` | 无 FromTraversal、无 Spin |
| InAir | `TrajectoryCollision.TimeToLand`, `JustTraversed` | Jumps `[0,999]`、Jumps_Far `[1.2,999]` s、Jumps_FromTraversal |
| Crouch Idle | `Speed2D`, `ShouldTurnInPlace` | Idles `[0,20]`、Walk_Stops `[20,999]` |
| Crouch Moving | `IsStarting`, `IsPivoting` | Starts / Loops / Pivots |

列名就是 ABP 上的变量/函数名（`IsStarting`、`ShouldSpinTransition`…），C++ 语义对照
GASP-Refactored `UGASPAnimInstance`（[`community-ports.md`](community-ports.md) §2）。

### 2.3 `_Relaxed`（Mover）比 `_Dense` 多了什么

- 第一级多 `Sliding → Slide` 一行（Mover 才有滑铲）。
- 第二级按 **`E_MovementDirection`（F / B / LL / RL）拆库**，并加入**上一帧**列：
  `Gait_LastFrame`（MultiEnum）、`MovementDirection_Recent`（MultiEnum）、`MovementMode_LastFrame`，
  用于 GaitTransitions / Turns 这类「从 A 变到 B」的库。例：Stand Runs 有 10 列 × 26 行。
- 有 `DisabledRows`（结果为 `AssetChooser` 的禁用占位行）——导出器读到了禁用标志，表格里标 `(disabled)`。

### 2.4 Traversal 路由（`CHT_TraversalMontages_Mover`）

| HasFrontLedge | HasBackLedge | HasBackFloor | ObstacleDepth | BackLedgeHeight | → ActionType（`OutputEnumColumn`） |
|---|---|---|---|---|---|
| true | true | true | [0,59] | [50,+∞) | Hurdle |
| true | true | true | [0,59] | [0,10] | Mantle |
| true | true | false | [0,59] | Any | Vault |
| true | Any | Any | [59,+∞) | Any | Mantle |

子表 Hurdles / Mantles / Vaults 再按 `ObstacleHeight`、`Speed`（[0,100] stand、[100,250] walk、
[250,+∞) run）、`MovementMode`（MultiEnum 掩码：1 = 地面起跳的 `_stand/_walk/_run_F_{L,R}foot`，
2 / 10 = 空中 `Catch_*`）挑 Montage；Hurdles 还有一列 `PoseSearchColumn: PoseHistory`
（在候选 Montage 间做姿势匹配，挑左右脚）。Mantle 高度分档：`[0,150]` Mantle_1_0、`[150,275]`
Climb_Start_2_5。这些值是 [`deep-dive-2.md`](deep-dive-2.md) §2 几何检测的下游。

### 2.5 实验状态机的动画选择（`CHT_MoverCharacterAnimations_PoseMatch`）

根表一列 `ChooserNameColumn: StateName`，10 行：Idle Loop / Idle Break / Idle Transition /
Locomotion Loop / Locomotion Transition / In Air Loop / In Air Transition / Slide Loop /
Slide Transition / Debug Flying Loop → 对应子表（Loops / Breaks / Transitions）。状态名与
[`state-machine-transitions.md`](state-machine-transitions.md) 的状态一一对应——**状态机决定"哪类"，
Chooser + PoseHistory 决定"哪一段"**。

## 3. Schema 通道（PoseSearchSchema）

| | `PSS_Default`（CMC 库的主力） | `PSS_Default_Mover` |
|---|---|---|
| 轨迹采样（sub-channel `SampleTimeOffset`） | Position −0.05 s（w 0.3）；Velocity/Heading 0；Position+Heading +0.35；Position+Velocity+Heading +0.70；Velocity +1.0（w 1.5，`bNormalize`=方向） | Position/Velocity/Heading −0.5；0；Heading +0.75、+1.0；Velocity/Heading +1.5 |
| 姿势通道（Group） | `foot_l` 相对 `foot_r` 的位置；`foot_l`/`foot_r` 速度 w 0.3（`NormalizationGroup="FeetVelZ"`）；`pelvis` Heading w 0.1（`HeadingAxis=Y`） | **无骨骼通道**，只有两个 `Curve` 通道 `Phase`（0 与 −0.0333 s） |
| `ComponentStripping` | 轨迹全部 `StripZ` | 同 |
| `DataPreprocessor` | `NormalizeWithCommonSchema` | 同 |

`PSS_Default_Mover` 不做姿势匹配这一点与 [`deep-dive.md`](deep-dive.md) §2.3 的离线结论一致——
现在由 5.8.4 编辑器导出再次确认。轨迹 `Samples(n).Flags` 位定义（`PoseSearchFeatureChannel_Trajectory.h`，
5.8.4）：Velocity 1、Position 2（默认）、VelocityDirection 4、FacingDirection 8、VelocityXY 16、
PositionXY 32、VelocityDirectionXY 64、FacingDirectionXY 128；`PSS_Default_Mover` 的 224 =
PositionXY | VelocityDirectionXY | FacingDirectionXY。

Schema 引用分布（155 个库）：`PSS_Default` 47、`PSS_Relaxed_Loops` 16、`PSS_Jump` 13、
`PSS_Relaxed_Pivots` 12、`PSS_Relaxed_Jump` 11、`PSS_Relaxed_Starts` 10、`PSS_Relaxed_SlideExit` 6、
`PSS_Default_Mover` 5、`PSS_CharacterInteraction` 5，其余 ≤ 4。**Relaxed（Mover）一侧按动作类型
各配一个 Schema**，CMC 一侧几乎全用 `PSS_Default`。

## 4. Database 偏置与搜索模式

5.8.4 默认值（`PoseSearchDatabase.h`）：`ContinuingPoseCostBias = -0.01`、`BaseCostBias = 0`、
`LoopingCostBias = -0.005`、`PoseSearchMode = PCAKDTree`。GASP 的覆写：

| 属性 | 覆写的库数 | 最常见取值 |
|---|---|---|
| `ContinuingPoseCostBias` | 97 / 155 | −0.3（23）、−0.05（18）、−0.5（15）、−0.1（10）、−0.6（6） |
| `BaseCostBias` | 39 | −0.1（17）、−0.05（11）；正值只有 2 个：`PSD_Dense_Stand_Idles` +0.1、`PSD_Relaxed_Stand_Sprint_Stops` +0.05（正偏置 = 该库整体更难被选中） |
| `LoopingCostBias` | 10 | −0.0075（7） |
| `PoseSearchMode = BruteForce` | 10 | 交互（Shove/Tackle/Takedown）、`PSD_Ragdoll`、`PSD_SM_CMC_*`、`PSD_Traversal`——小库或要求精确的库 |

其余 145 个库用 `PCAKDTree`。

## 5. 资产卫生（导出时发现）

两个库同名 `PSD_Dense_Stand_Walk_Stops`：一个在 `Databases/Dense/`，一个在
`Databases/Extreme_Sparse/`（后者显然是复制后未改名）。按名字查找资产、或按名字落盘的工具会
静默丢一个——第一次导出就是 155 个资产只落了 154 个文件，`export_anim_assets.py` 已改为按包路径命名。

## 6. 重跑与对比

同一命令在另一版本 / 另一工程上重跑，用 `<STUDIO>/tools/anim-dump/dump_diff.py` 或直接 diff 两次
`chooser_t3d_to_md.py` 的输出。已知局限：AnimBP 的 T3D（84 MB，20 个）不是可读的姿态链——
AnimGraph 拓扑走 §7；MultiEnum 列只打印掩码值（`mask 5`），位含义需对照对应 `E_*` 枚举顺序。

## 7. AnimGraph 姿态链（`SandboxCharacter_Mover_ABP`，DumpAnimBP 无头导出）

```bash
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" blueprint-dump --project <abs .uproject>   # 装 BlueprintDumpTool，然后 Build.bat 一次
bash "$DSH_UE_STUDIO_ROOT/tools/anim-dump/headless/run-headless.sh" --engine D:/UE_5.8 --project <abs .uproject> --script dump_animbp_graphs.py
# → DONE — ANIM_DUMP RESULT exported=20 failed=0   (Saved/AnimBPDumps/<ABP>_Dump.txt)
```

从 `Output Pose` 往回：

| # | Node | 要点 |
|---|---|---|
| 1 | Pose History | `Trajectory` 绑定到 ABP 变量；收集 `foot_r`/`foot_l`/`thigh_r`/… —— **在链的最末端** |
| 2 | Linked Anim Layer `Procedural_FullBody` | 自链接层（Hand IK 等） |
| 3 | Linked Anim Layer `Procedural_Feet` | 按 `E_MovementMode` 分支；Foot Placement Control Rig（`Enable Foot Pinning = AllowFootPinning()`） |
| 4 | Offset Root Bone | Translation/Rotation Mode 与 Halflife 全部绑定到 `Get_OffsetRoot*` 函数 |
| 5 | Dead Blending | 过滤 `Ragdoll_Strength_*` 曲线 |
| 6 | Slot `DefaultSlot` | Montage（Traversal 等）在此注入 |
| 7 | State Machine `Ragdoll` | NoRagdoll → 用 cached `PreRagdoll`；`MovementMode == Ragdoll` 以 0.2 s Inertialization 进入 |
| — | cached `PreRagdoll` | `AimOffset` ← `AdditiveLeans` ← `Procedural_PreLayering` ← **Blend Poses by int (`Locomotion Setup`)** |
| 0 号分支 | Motion Matching → BlendStack 子图 | Orientation Warping（alpha 取动画曲线）→ Steering ×2（`TurnInPlace` 标签 / `EnableSteering()`）→ Copy Bone `foot→ik_foot`；**此分支无 Stride Warping** |
| 1 号分支 | Inertialization ← SM `State Controller` | 实验状态机：Blend Stack + Orientation Warping + Stride Warping + Steering |

函数侧：`Update_MotionMatching` 里 `Evaluate Chooser: CHT_PoseSearchDatabases_Relaxed` →
`SetDatabasesToSearch(MotionMatchingNode, ValidDatabases)`；`SetBlendStackAnimFromChooser` 用
`GetPoseHistoryReference(...)` 求值 `CHT_MoverCharacterAnimations_PoseMatch`，再 `ForceBlendNextUpdate`。
**Chooser 不是 AnimGraph 节点**——它在函数里求值，结果写进 MM 节点 / Blend Stack 输入。
