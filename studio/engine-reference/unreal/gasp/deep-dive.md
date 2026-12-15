# GASP 深挖篇 — 四个子系统的内部机制

> 系列第三篇。`distilled.md`（架构层）→ `principles.md`（机制层）→ 本篇（子系统内部）。
>
> 本篇覆盖：**Chooser 求值机制** / **PoseSearch Schema 的降维策略** /
> **新相机系统的变量表混合** / **StateTree 的选择语义**。

---

## 一、Chooser：不是 if/else 表，是一个列式过滤管线

### 1.1 完整列类型清单（跨项目全部 27 张 Chooser 表统计）

| 列类型 | 出现次数 | 作用 |
|---|---|---|
| `FloatRangeColumn` | 10 | 连续量落区间（速度、高度、深度、LOD） |
| `EnumColumn` | 8 | 单枚举相等/比较（`EEnumColumnCellValueComparison`） |
| `BoolColumn` | 8 | 布尔匹配（`EBoolColumnCellValue`：True/False/**Any**） |
| `MultiEnumColumn` | 5 | **一格匹配多个枚举值**（位掩码语义） |
| `PoseSearchColumn` | **3** | **用 Motion Matching 代价当筛选/排序列** |
| `RandomizeColumn` | 2 | 随机化（同权候选里随机选，做变化度） |
| `OutputStructColumn` / `OutputEnumColumn` | 2 / 2 | 输出列——行不只选资产，还产出结构体/枚举字段 |
| `ProxyTable` | 2 | 间接层（见 §1.4） |

对应的上下文绑定类型：
`FloatContextProperty` · `EnumContextProperty` · `BoolContextProperty` ·
`StructContextProperty` · `RandomizeContextProperty` · **`PoseHistoryContextProperty`**

### 1.2 求值模型

Chooser 是**行优先的列式过滤器**：

```
输入上下文 (ContextObjectTypeClass 或 ContextObjectTypeStruct)
      │
      ├─ 通过 ChooserPropertyBinding / ChooserEnumPropertyBinding 绑定到列
      ▼
  ┌──────────────────────────────────────────────┐
  │  Row 0 │ Col A │ Col B │ Col C │ → Result 0  │
  │  Row 1 │ Col A │ Col B │ Col C │ → Result 1  │  逐行判定：
  │  Row 2 │  ...                                │  所有列都命中 → 该行胜出
  └──────────────────────────────────────────────┘
      │  没有行命中 → FallbackResult
      ▼
  Result（可以是资产、NestedChooser、或结构体输出）
```

三个容易忽略的点：

1. **`DisabledRows` / `bDisabled`** —— 行可以被禁用而不删除。调试时逐行关掉定位问题。
2. **`bWrapInput` / `bNoMin` / `bNoMax`**（`FloatRangeColumn`）—— 支持开区间和角度环绕。
   角度列必须开 `bWrapInput`，否则 350°→10° 的跨零点区间永远匹配不到。
3. **`NestedChooser`** —— 结果可以是另一张表。这让 Chooser 可以做**分层决策树**，
   而不是一张宽表爆炸成 N×M×K 行。

### 1.3 `PoseSearchColumn` —— GASP最精妙的一处设计

只在三张表里出现，且全部是「选 Montage」场景：

```
CHT_TraversalMontages_Mover
CHT_TraversalMontages_CMC
CHT_SmartObject_BenchAnim
```

以 `CHT_TraversalMontages_Mover` 为例，其完整列构成（提取自资产）：

```
输入 : S_TraversalChooserInputs
  BoolColumn        ← HasFrontLedge / HasBackLedge / HasBackFloor
  FloatRangeColumn  ← ObstacleHeight / ObstacleDepth / Speed / DistanceToLedge / BackLedgeHeight
  MultiEnumColumn   ← E_MovementMode / E_TraversalActionType
  PoseSearchColumn  ← PoseHistoryContextProperty + PSS_Traversal_Chooser
                      EPoseSearchMode · EPoseSearchMirrorOption · PoseSearchColumnNullInputValue
输出 : S_TraversalChooserOutputs { ActionType, MontageStartTime }
  OutputEnumColumn  ← ActionType
```

**机制**：

```
硬过滤（几何可行性）            软打分（姿势贴合度）
Bool/Float/MultiEnum 列    →    PoseSearchColumn 列
「这个 Montage 在几何上         「在活下来的候选里，
  能不能完成这次翻越」            哪条与我当前姿势最接近，
                                  且从第几秒切入最顺」
                                          │
                                          ▼
                              ActionType + MontageStartTime
```

> **深挖点 1｜MM 不在 Chooser 之后，而是 Chooser 的一列**
> 直觉上会以为流程是「Chooser 选完 → 再跑 MM」。实际是
> **PoseSearch 代价被实现成一种列类型，和 Bool/Float 列平级参与同一次求值**。
> 好处：硬约束（几何可行）与软偏好（姿势贴合）在**同一张表里表达**，
> 设计师看到的是一张表，不是两套割裂的系统。
>
> `PoseSearchColumnNullInputValue` 是配套的兜底——PoseHistory 不可用时（刚 spawn、
> 刚切换 LOD）该列取什么值，避免整表失配。

`CHT_SmartObject_BenchAnim` 同理：输入 `{PoseHistoryNode, TargetAngle, TargetDistance}`，
输出 `{Cost, StartTime}`。而 `Cost` 被 `STT_PlayAnimFromBestCost` 拿去当 StateTree 的转移条件
（GameplayTag `StateTree.SmartObject.MotionMatch.CostSuccess`）——
**动画匹配质量直接反馈给 AI 决策**。

### 1.4 `ProxyTable` —— 资产层的依赖注入

```
CHPA_SmartObject   (ProxyAsset)   ← 「抽象接口」
   ProxyType             : AnimMontage / AnimInstance
   ContextObjectTypeStruct : SmartObjectSelectionInputs → SmartObjectSelectionOutputs

CHPT_SmartObject_Bench (ProxyTable) ← 「实现绑定表」
   Entries: { Key = CHPA_SmartObject → Value = CHT_SmartObject_BenchAnim }
```

调用方引用的是**抽象的 `CHPA_SmartObject`**；运行时由当前上下文挂载的 ProxyTable
把它解析成具体的 `CHT_SmartObject_BenchAnim`。

**等价物**：C++ 的虚函数表 / DI 容器。
**收益**：`AC_SmartObjectAnimation` 里一行逻辑不改，换个角色挂另一张 ProxyTable
就得到完全不同的一套交互动画。这是 GASP 支持 6 种角色（Manny/Quinn/Echo/Twinblast/
Kellan/UE4Mannequin）共用同一套 SmartObject 逻辑的机制。

### 1.5 `RandomizeColumn` —— 变化度

只在 `CHT_MoverCharacterAnimations` / `CHT_CMCCharacterAnimations` 出现
（实验状态机的动画选择）。作用：多条同等适用的行之间随机选，
避免 idle break、转身等动作每次一模一样。

配 `OutputStructColumn` → 直接产出 `S_ChooserOutputs {UseMM, Tags, BlendTime, BlendProfile, StartTime, MMCostLimit}`——
**一行不仅选动画，还带出这次过渡该怎么混**。

### 1.6 实践清单

- 列的**排序影响性能**：便宜的离散列（Bool/Enum）放前面做硬过滤，
  昂贵的 `PoseSearchColumn` 放最后只对幸存候选打分。
- 角度类 `FloatRangeColumn` 必须 `bWrapInput`。
- 宽表拆 `NestedChooser`，不要让行数 = 笛卡尔积。
- 加 `FallbackResult`，否则全表失配返回 null，表现为角色卡住且无报错。
- `EBoolColumnCellValue` 有 **Any** 档——这是「这一列对本行无所谓」的写法，
  不是写两行 True/False。

---

## 二、PoseSearch Schema：20 张表的降维策略

### 2.1 全表对比（提取自资产）

| Schema | 特征通道 | 参与骨骼 | 分量剥离 | 归一化 |
|---|---|---|---|---|
| `PSS_Default` | Group, Heading, Position, Trajectory, Velocity | pelvis, foot_l/r | **StripZ** | ✔ |
| **`PSS_Default_Mover`** | **Curve, Trajectory** | **（无）** | — | ✔ |
| `PSS_Idle` | Group, **Pose**, Position, Trajectory, Velocity | pelvis, foot_l/r | — | ✔ |
| `PSS_Jump` | Group, Heading, Position, Trajectory, Velocity | pelvis, foot_l/r | **StripXY + StripZ** | ✔ |
| `PSS_Stop` | Group, Heading, Position, Trajectory, Velocity | pelvis, foot_l/r | **StripZ** | ✔ |
| `PSS_Relaxed_Idle` | **Pose**, Trajectory | pelvis, foot_l/r, **spine_05** | — | ✔ |
| `PSS_Relaxed_Loops` | **Curve**, Heading, Trajectory | **pelvis only** | — | ✔ |
| `PSS_Relaxed_Slide` | Group, Position, Trajectory, Velocity | pelvis, foot_l/r, **root** | — | ✔ |
| `PSS_Relaxed_SlideExit` | Group, Position, Trajectory, Velocity | pelvis, foot_l/r, root, **hand_r** | — | ✔ |
| `PSS_Relaxed_{Starts, Stops, Pivots, SprintPivots, StandTurn, RunSpins, WalkSpins, Jump}` | Group, Position, Trajectory, Velocity | **仅 foot_l/r** | — | ✔ |
| `PSS_Traversal` / `PSS_Traversal_Chooser` | Group, Position, Trajectory, Velocity | foot_l/r | **StripXY** | **✘ 无** |
| `PSS_Relaxed_Trans` | （空） | — | — | — |

### 2.2 五条可提炼的规律

**① 动态动作只看脚**
`Starts / Stops / Pivots / Spins / StandTurn` 一律只用 `foot_l` + `foot_r`。
判别信息全在「哪只脚着地、脚处于步态相位的哪一点」。
加入 pelvis 或脊椎只会引入噪声并抬高搜索维度。

**② Idle 类必须用 `Pose` 通道**
`PSS_Idle` / `PSS_Relaxed_Idle` 是唯二使用 `PoseSearchFeatureChannel_Pose` 的。
原因：idle 状态下轨迹≈0，**轨迹通道没有判别力**，只能靠全身姿势本身匹配。
`PSS_Relaxed_Idle` 额外加 `spine_05`（上身朝向）——idle 之间的差异主要在上身。

**③ 循环动作用 `Curve` 通道 + 单骨骼**
`PSS_Relaxed_Loops` 只用 `Curve, Heading, Trajectory` + 仅 `pelvis`。
`Curve` 通道读的是动画曲线（典型是相位曲线，由
`AM_BakePhaseCurveFromFootstepNotifies` 烘出来的）。
**循环动画的匹配本质是「相位对齐」，不是「姿势对齐」**——用一个标量相位比用一堆骨骼位置又准又便宜。

**④ 特殊动作按语义加骨**
- `Slide` 加 `root` —— 滑铲时根骨相对位移是核心判据
- `SlideExit` 再加 `hand_r` —— 起身撑地的手是判别特征
即：**加骨骼要有语义理由，不是加得越多越准**。

**⑤ 分量剥离按动作平面选**
- `PSS_Default` / `PSS_Stop`：`StripZ` —— 平地移动，垂直分量是噪声
- `PSS_Jump`：`StripXY` **和** `StripZ` 同时存在（不同通道用不同剥离）
  —— 跳跃时垂直分量是主信号，水平分量在某些通道里反而是干扰
- `PSS_Traversal`：`StripXY` —— 翻越主要看垂直剖面

### 2.3 两个反直觉的发现

#### `PSS_Default_Mover` 完全不做姿势匹配

```
CH[Curve, Trajectory]   BONES[]   ← 零骨骼特征
```

Mover 分支的默认 schema **只用曲线 + 轨迹**。这意味着 Mover 分支的
locomotion 匹配是**纯轨迹/相位驱动**，不比对骨骼位置。

推测原因（合理但未被资产直接证实）：Mover 的轨迹来自确定性仿真、质量高得多，
足以单独承担匹配；去掉骨骼通道则大幅降低每帧搜索成本与内存。
这与 §Part 3「轨迹是接口」互相印证——**轨迹够好时，姿势特征可以省掉**。

#### Traversal 系列不做归一化

`PSS_Traversal` / `PSS_Traversal_Chooser` 是仅有的两个 **没有 `DataPreprocessor`** 的 schema。

原因：归一化（`NormalizeWithCommonSchema` + 共享 `PSN_*` 统计量）的意义是
**让不同数据库的代价可比**，从而能跨库切换。而 Traversal 是独立用途——
它只在自己的候选集里比大小，从不与 locomotion 库的代价相比较。
不归一化省掉了一次统计量查表。

> **深挖点 2｜Schema 是特征工程，不是配置**
> 20 张 schema 不是「同一套特征换不同权重」，而是**每个动作族独立做的一次特征选择**：
> 用哪些骨骼、用哪些通道、剥哪个分量、要不要归一化，四个维度都变。
> 这是把机器学习里的特征工程思路搬进动画系统——
> **降维不是为了省性能，首先是为了提高判别力**（无关维度会稀释代价函数）。

---

## 三、新相机系统：节点树 + 变量表混合

### 3.1 节点类型全集（跨全部 Rig 资产统计）

| 节点 | 作用 |
|---|---|
| `BoomArmCameraNode` | 摇臂（SpringArm 的等价物） |
| `OffsetCameraNode` | 位置偏移 |
| `DampenPositionCameraNode` | 位置阻尼（`ForwardDampingFactor` / `LateralDampingFactor` 分轴） |
| `FieldOfViewCameraNode` | FOV |
| `CollisionPushCameraNode` | 碰撞推挤 |
| `ClippingPlanesCameraNode` | 近远裁剪面 |
| `PostProcessCameraNode` | 后处理 |
| `ArrayCameraNode` | 串联多个子节点 |
| `SmoothBlendCameraNode` | 平滑混合（`ESmoothCameraBlendType`） |
| **`CameraRigCameraNode`** | **把另一个 Rig 当节点嵌进来** ← 组合的关键 |

### 3.2 组合机制

`CameraRig_Close_Strafe` 的实际构成（提取自资产）：

```
CameraRig_Close_Strafe
  └─ CameraRigCameraNode → CameraRigPrefab_BasicThirdPersonBehavior   ← 嵌入预制体
  暴露参数 (InstancedOverridablePropertyBag / CameraRigInterfaceParameter):
     BoomArmOffset · CameraOffset · FieldOfView
     ForwardDampingFactor · LateralDampingFactor
```

即：**共同行为抽成 Prefab，各个 Rig 只是同一个 Prefab 的不同参数实例**。
11 个 Rig（3 距离 × 3 模式 + TwinStick + DebugView）共享一份行为定义。

修饰性 Rig 单独存在并叠加：`CameraRig_CollisionOffset`、`CameraRig_CrouchOffset`、
`CameraRig_BaseDefaults`（在 `CameraAsset_SandboxCharacter` 里被引用）。

### 3.3 关键：混合发生在**变量表**，不是最终变换

每个 Rig 携带一张类型化变量表：

```
CameraVariableDefinition { VariableName, VariableID, ECameraVariableType }
CameraVariableTableAllocationInfo   ← 编译期算好的表布局
OverrideVariableID / OverrideDataID ← 参数覆盖链
FloatCameraParameter · BlendableStructType
```

> **深挖点 3｜混参数，不混结果**
> 传统做法：算出相机 A 的变换、算出相机 B 的变换、Lerp 两个变换。
> 问题：Lerp 两个变换会穿墙、会产生物理上不可能的中间位姿，
> 且两边各自的碰撞推挤/阻尼结果被平均掉，等于失效。
>
> 新系统：**混合的是变量表里的参数**（BoomArmOffset、FOV、DampingFactor…），
> 然后**用混合后的参数跑一次节点树**。中间态永远是一个物理上合法的相机配置，
> 碰撞推挤在混合后的参数上正常工作。
>
> 这与惯性化「只求值一个动画 + 衰减偏移」是**同一个思想**：
> 不要混结果，要混输入或混偏移。

### 3.4 决策层

```
CHT_CameraRig:  EnumColumn(E_CameraMode) × EnumColumn(E_CameraStyle) → CameraRigAsset
CameraAsset_SandboxCharacter:
    CameraDirector_SandboxCharacter (BlueprintCameraDirector)
    + CameraRigTransition / EnterTransitions / SmoothBlendCameraNode
```

`S_CharacterPropertiesForCamera {CameraMode, CameraStyle, Gait, Stance}` 是 Pawn 喂进来的输入——
又是那 4 个字段的接口。

---

## 四、StateTree：选择语义，不是转移语义

### 4.1 与行为树的根本区别

**行为树**：每 tick 从根遍历，节点返回 Success/Failure/Running，靠遍历决定执行什么。
**StateTree**：状态机 + 层级选择。核心枚举是 `EStateTreeStateSelectionBehavior`，
GASP实际使用值：

```
EStateTreeStateSelectionBehavior::TrySelectChildrenInOrder
EStateTreeSelectionFallback::None
```

语义：**进入一个状态 = 从它开始向下「选择」，按顺序试每个子状态，
选中第一个 `EnterConditions` 通过的，一路下探到叶子。**

```
State A  ──选择──▶  Child A1 (EnterConditions 失败)
                    Child A2 (EnterConditions 通过) ──▶ 继续下探 A2 的子状态
                    Child A3 (不再考虑)
                    ↓ 全部失败
                    EStateTreeSelectionFallback::None → 选择失败，回溯
```

这就是为什么 StateTree 的条件叫 **`EnterConditions`** 而不是 `Conditions`——
它们是**准入判据**，在选择阶段求值，不是每帧求值的守卫。

### 4.2 转移语义

```
EStateTreeTransitionTrigger::OnStateCompleted     ← GASP使用
EStateTreeTransitionPriority::Normal / None
EStateTreeTransitionType
EStateTreeTaskCompletionType::Any                 ← GASP使用
```

`EStateTreeTaskCompletionType::Any` + `CompletionTasksMask` / `CompletionTasksControl` /
`CompletionGlobalTasksMask`：

> 一个状态可以挂多个 Task。**掩码决定哪些 Task 的完成才算「状态完成」**，
> `Any` 表示任一完成即触发。这比 BT 的「Sequence 必须全部成功」灵活得多——
> 例如「播动画」和「超时计时器」并挂，谁先完成都算结束。

### 4.3 值得注意的机制

| 机制 | 说明 |
|---|---|
| **`CustomTickRate`** | **逐状态可配 tick 频率**。巡逻状态可以 5Hz，交互状态 30Hz。BT 做不到 |
| `EStateTreeExpressionOperand` | 条件支持表达式组合（AND/OR），不是只能一串 AND |
| `EStateTreeConditionEvaluationMode` | 条件求值模式（可强制真/假，调试用） |
| `LinkedAsset` / `LinkedState` / `LinkType` | **子树链接**——`ST_NPC_SandboxCharacter_Patrol_Subtree` 就是被主树链进去的独立资产 |
| `StateTreeDelegateDispatcher` / `DelegateListener` / `StateTreeTransitionDelegateListener` | **事件驱动转移**，不必轮询 |
| `GameplayTag` / `GameplayTagContainer` + `StateTreeEventDesc` | 用 Tag 发事件（`StateTree.SmartObject.MotionMatch.CostSuccess`、`Statetree.Task.Climb`） |
| `StateTreeRandomTimeDuration` | 内建随机时长（巡逻停留、idle 等待） |
| `EStateTreeDataSourceType` / `StateTreePropertyBindings` / `StateTreeBindableStructDesc` | **属性绑定系统**——Task 的输入直接绑到外部数据，不用写取值代码 |
| `EStateTreeExternalDataRequirement` / `StateTreeExternalDataHandle` | 声明式外部依赖（如需要 SmartObjectSubsystem） |

### 4.4 编译产物

```
CompactStateTreeState · CompactStateTransition · CompactStateTreeFrame
CompactStateTreeParameters · CompactEventDesc
IDToStateMappings · IDToTransitionMappings · StateTreeStateIdToHandle · StateTreeNodeIdToIndex
BindingsBatch / BindingsBegin / BindingsEnd
ConditionsBegin / ConditionsNum · EnterConditionsBegin / EnterConditionsNum
```

编辑期是 `StateTreeEditorData` + `StateTreeEditorNode`（对象图），
编译后压成 **`Compact*` 的扁平数组 + 索引区间**（`XxxBegin` / `XxxNum` 成对出现）。

**这是数据导向设计的标准做法**：运行时遍历的是连续数组切片，不是指针追逐。
`StateTreeInstanceData` + `StateTreeDataHandle` 则把实例数据与静态结构分离——
同一棵编译好的树可以被 N 个 AI 共享，各自只带一份 InstanceData。

### 4.5 GASP的 Task 清单

```
SmartObject 流程 : STT_FindSmartObject → STT_ClaimSlot → STT_UseSmartObject
                   STT_PlayAnimFromBestCost / STT_PlayAnimMontage → STT_AddCooldown
巡逻             : STT_FindRandomLocation · STT_FocusToTarget · STT_ClearFocus
桥接             : STT_SetCharacterInputState   ← 写 S_PlayerInputState，AI 走玩家同一条输入管线
                   STT_CharacterIgnoreCollisionsWithOtherActor
条件/求值器      : STC_CheckCooldown · STE_GetAIData
```

`STT_SetCharacterInputState` 是整个 AI 设计的枢纽：**AI 不直接驱动移动，
而是写 `S_PlayerInputState`**，然后走与玩家完全相同的
`Set_CharacterInputState → ProduceInput → 仿真` 管线。

> **深挖点 4｜AI 与玩家共用输入管线**
> 收益有三：① 移动手感对 AI 和玩家一致 ② Mover 的网络预测对 AI 同样成立
> ③ 想让 AI 接管玩家角色（或反之）不需要任何额外代码。
> 代价是 AI 必须用「意图」表达而非「命令」——不能说「走到那里」，
> 只能说「我想向前 + 想跑」。这也是 `NavMover` + `ConsumeNavMovementData`
> 存在的原因：把导航路径翻译成意图。

---

## 五、本篇深挖点汇总

| # | 深挖点 | 一句话 |
|---|---|---|
| 1 | MM 是 Chooser 的一列，不在其后 | 硬约束与软偏好在同一张表里表达 |
| 2 | Schema 是特征工程 | 降维首先为了提高判别力，其次才是性能 |
| 3 | 相机混参数不混结果 | 与惯性化同源思想：中间态必须合法 |
| 4 | AI 与玩家共用输入管线 | AI 表达意图而非命令 |
| 5 | ProxyTable = 资产层依赖注入 | 一套逻辑，按角色注入不同资产表 |
| 6 | StateTree 是选择语义 | `EnterConditions` 是准入判据，不是每帧守卫 |
| 7 | 编译成 `Compact*` 扁平数组 | 静态结构与实例数据分离，N 个 AI 共享一棵树 |
| 8 | 轨迹够好时姿势特征可省 | `PSS_Default_Mover` 零骨骼特征 |

---

## 附：本篇提取命令

```bash
# 跨全部 Chooser 统计列类型分布
for f in $(find . -name "CHT_*.uasset" -o -name "CHPT_*.uasset"); do
  grep -aoE '[ -~]{4,}' "$f"; done \
  | grep -oE '^([A-Za-z]+Column|[A-Za-z]+ContextProperty|Chooser[A-Za-z]+)$' \
  | sort | uniq -c | sort -rn

# 定位某种列类型用在哪些表
for f in $(find . -name "CHT_*.uasset"); do
  grep -aq "PoseSearchColumn" "$f" && basename "$f"; done

# Schema 横向对比（通道 / 骨骼 / 剥离 / 归一化）
for f in Schemas/*.uasset; do
  S=$(grep -aoE '[ -~]{3,}' "$f" | sort -u)
  echo "$(basename $f) CH[$(echo "$S" | grep -oE '^PoseSearchFeatureChannel_[A-Za-z]+$' | tr '\n' ',')]"
done

# 引擎枚举的实际取值（会把项目真正用到的值也序列化进去）
grep -aoE 'EStateTree[A-Za-z]+::[A-Za-z]+' ST_Foo.uasset | sort -u
```

最后一条尤其有用：**枚举的 `::取值` 形式只有在被实际引用时才进 Name 表**，
所以它直接告诉你「这个项目实际用了哪些档位」，而不是「引擎提供了哪些档位」。
