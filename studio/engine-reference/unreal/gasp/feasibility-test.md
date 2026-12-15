# 可行性验证：当前蒸馏深度能否支撑「有动画资产 → 实现 MM + Mover」

> **测试方法**：不做主观评估，而是把「从零实现一套 GASP 式 MM+Mover locomotion」
> 拆成 14 个必须完成的构建步骤，逐条判定当前蒸馏结果能否支撑，并标注等级：
>
> - ✅ **可直接执行** —— 结构、契约、API 形状全部已知，照做即可
> - ⚠️ **需经验调参** —— 结构已知，但具体数值要针对自己的动画实测（GASP 的值也不适用）
> - ❌ **阻塞缺口** —— 缺少必要信息，必须开编辑器或查引擎源码才能推进

---

## 一、验证前补充的两个新事实

本轮验证过程中又挖到两条，修正了此前的理解：

### 1. Mover 输入是**双向**的，不只是 PreSim

```
MoverCustomInputs_PreSim  / MoverCustomInputs_PostSim
MoverDefaultInputs_PreSim / MoverDefaultInputs_PostSim
CacheInputsFromMover
```

此前只发现 `_PreSim`，据此描述为「Pawn 单向写入仿真输入」。**不完整。**
完整循环是：

```
PreSim  : Pawn 打包 S_MoverCustomInputs → MoverInputCmdContext   （写）
Sim     : MovementMode / Transition 消费
PostSim : CacheInputsFromMover 读回仿真实际使用的值               （读）
          ↓
      S_CharacterPropertiesForAnimation → 动画层
```

**这一点很重要**：动画层读的是 **PostSim** 值，不是 PreSim 值。
所以当网络回滚修正了仿真结果时，**动画自动跟随修正后的真实状态**，
而不是跟随客户端最初的请求。这是「动画永远不与仿真分歧」的保证机制。

### 2. `MovementModeMap` —— 枚举与 Mover 模式名的翻译层

```
MovementModeMap · MovementModeMap_Value · GetMovementModeName · Get_CurrentMovementMode
MoverInputProducerInterface   ← Pawn 实现此接口
```

Mover 的模式用 `FName` 标识（字符串键），项目自己的 `E_MovementMode` 是枚举。
Pawn 维护一张 Map 做双向翻译。**这是必须自己建的一层**，不是 Mover 自带。

### 3. AnimGraph 宏结构：分层前后各有一段程序化处理

```
Procedural_PreLayering  (缓存姿势)
Post Layering Procedural Layer
Locomotion Setup / Locomotion States / Locomotion Loop / Locomotion to Idle
BodyLeans / AdditiveLeans / Base / Output
```

即结构为：`Locomotion 生成 → 前置程序化 → 分层(LinkedAnimLayer) → 后置程序化 → Output`。

---

## 二、14 步构建清单与判定

### 阶段 A：数据契约（先建，后面全依赖它）

| # | 步骤 | 判定 | 依据 / 缺口 |
|---|---|---|---|
| 1 | 建 10 个枚举 `E_Gait/MovementState/MovementMode/RotationMode/Stance/MovementDirection/DirectionBias/AnalogStickBehavior/TraversalActionType` | ✅ | 全部取值已提取，含 `LL/LR/RL/RR` 的步态相位语义与 ToolTip 原文 |
| 2 | 建 `S_PlayerInputState` / `S_MoverCustomInputs` / 三个 `S_CharacterPropertiesFor*` / `S_ChooserOutputs` / `S_BlendStackInputs` | ✅ | 全部成员名已提取（18/6/4/6/6/6 字段），类型可从用法推定 |
| 3 | 建 `BPI_SandboxCharacter_Pawn`（4 函数）+ `BPI_SandboxCharacter_ABP`（6 函数，标 `bThreadSafe`） | ✅ | 函数名、参数结构、线程安全标记均已确认 |

**阶段 A 判定：完全可执行。** 这是整个系统的地基，且是纯结构性工作。

---

### 阶段 B：Mover 仿真层

| # | 步骤 | 判定 | 依据 / 缺口 |
|---|---|---|---|
| 4 | Pawn 派生 `APawn`，装 `Capsule + SkeletalMesh + CharacterMoverComponent + NavMover + MotionWarping`，实现 `MoverInputProducerInterface` | ✅ | 组件树已从 `_GEN_VARIABLE` 完整提取；基类为 `APawn` 而非 `ACharacter` 已确认 |
| 5 | 实现 PreSim 打包 / PostSim 回读 + `MovementModeMap` 翻译层 | ✅ | 本轮新确认；`CacheInputsFromMover` + `MoverCustomInputs_PreSim/PostSim` 命名即证据 |
| 6 | 写自定义 `MovementMode`（Walking/Falling/Slide），用 `K2_GetMoverComponent → K2_GetDataFromCollection` 读自定义输入 | ✅ | 读取模式已确认（返回 raw bytes 的类型擦除数据袋）；Slide 用 `TryGetFloorCheckHitResult` 求坡度已确认 |
| 7 | 写 `MovementModeTransition`，实现 `Evaluate(MoverTickStartData, MoverTimeStep) → TransitionEvalResult` | ✅ | 完整签名与上下文类型集（`InputCmd/SyncState/AuxState/Blackboard/ProposedMove/EMoveMixMode`）已提取 |
| 8 | 在 MoverComponent 上注册 `MovementModes` / `Transitions` / `SharedSettings` / `CommonLegacyMovementSettings` | ⚠️ | 配置**字段**已确认；**具体数值**（速度、加速度、摩擦、跳跃力）未知 —— 但这些本来就要按自己的动画调 |
| 9 | 决定哪些量进 `S_MoverCustomInputs` | ✅ | 有机械判据：**会不会影响下一帧位置/速度？** 会→进；不会→留动画层。GASP 用 CMC/Mover 两个分支的不同落点做了对照演示 |

**阶段 B 判定：可执行。** 唯一的 ⚠️ 是运动参数数值，属于必然要自己调的部分。

---

### 阶段 C：Motion Matching 数据层

| # | 步骤 | 判定 | 依据 / 缺口 |
|---|---|---|---|
| 10 | 设计 PoseSearch Schema（选通道 / 选骨骼 / 剥分量 / 归一化） | ✅ | **有 20 张表的横向对比作为设计指南**：动态动作只用双脚 / Idle 必须用 `Pose` 通道 / 循环用 `Curve`+pelvis / Slide 加 root / 按运动平面选 Strip / 独立用途不归一化 |
| 11 | 切分数据库 + 建 Normalization Set | ✅ | GASP 的 ~27 库切法（`{Stand,Crouch} × {Run,Sprint,Walk} × {Loops,Starts,Stops,Pivots,TurnInPlace,Lands}`）可直接照搬为模板 |
| 12 | 建两级 Chooser：LOD 层（`FloatRangeColumn` + `NestedChooser`）→ 状态层（Enum/Bool/MultiEnum 列） | ✅ | 列类型全集、绑定方式、`FallbackResult`、`bWrapInput`、`EBoolColumnCellValue::Any` 等均已确认 |
| — | Chooser 的**行内容**（哪个状态组合 → 哪个库） | ⚠️ | 列**结构**已知；行值是自己的设计决策，且必然随自己的动画库而变 |
| — | Schema 的**轨迹采样时间点**与**通道权重** | ⚠️ | 是浮点数，Name 表提取不到。**必须实测调** —— 但这本就是 MM 最需要针对性调的部分 |

**阶段 C 判定：可执行。** 两个 ⚠️ 都落在「本来就必须自己调」的范畴。

---

### 阶段 D：AnimGraph

| # | 步骤 | 判定 | 依据 / 缺口 |
|---|---|---|---|
| 13 | 搭 AnimGraph：`PoseSearchHistoryCollector → MotionMatching → BlendStack → Warping → OffsetRootBone → 分层 → FootPlacement/ControlRig → Output` | ⚠️ | 节点**清单**完整（41 种）；**部分顺序约束**已由 tooltip 确认（见下）；但**完整连线拓扑未知** |
| 14 | 配置各节点旋钮 | ✅结构 / ⚠️数值 | **每个节点的完整属性名清单已提取**（`AnimNode_X:Property` 模式），知道有哪些旋钮、语义是什么；具体数值需调 |

**已确认的顺序约束**（来自资产内嵌 tooltip 原文，非推测）：

```
1. Steering 改根运动 → 由 OffsetRootBone 消费并实际执行旋转
   "The root motion is consumed by the Offset Root Bone node, which handles the actual rotation of the root"
2. OrientationWarping 必须在 OffsetRootBone 的空间里做
   "Orientation Warping uses Offset Root Bone's root orientation as its warping space when it's enabled"
3. IK 骨复制必须在任何程序化节点之前
   "It is important to do this before any procedural nodes that could modify the IK bones,
    e.g. the orientation warping"
4. 宏结构：Locomotion → Procedural_PreLayering → 分层 → Post Layering Procedural Layer → Output
```

**剩余缺口**：`StrideWarping` 与 `OrientationWarping` 的相对先后、
各 cached pose 的具体分叉点。这两项**不阻塞**——标准顺序（Orientation 在前、Stride 在后）
可用，且可在编辑器里试出来。

---

### 阶段 E：生产管线

| # | 步骤 | 判定 | 依据 |
|---|---|---|---|
| — | 建 AnimModifier 烘焙链 | ✅ | 分类（8 个是引擎 modifier 参数实例 / 8 个手写）、每个手写 modifier 的算法、**依赖顺序**均已还原 |
| — | Warping Alpha 曲线门控 | ✅ | 算法已还原：逐帧采样根骨 → `Vector_IsNearlyZero` → 钳制 → 写曲线；且知道**为什么需要**（引擎已知缺陷原文） |
| — | 相位曲线 → `PoseSearchFeatureChannel_Curve` | ✅ | 从 Notify 时间戳插值出相位，供循环动画匹配。生产端与消费端两头都已确认 |
| — | 多角色运行时重定向 | ✅ | `ABP_GenericRetarget` 只含一个 `RetargetPoseFromMesh` 节点；`RTG_*` + `IK_*_Retarget` 资产结构已确认 |

---

## 三、判定汇总

| 等级 | 数量 | 分布 |
|---|---|---|
| ✅ 可直接执行 | 14 项 | 数据契约、BPI、Pawn/Mover 全链路、Schema 设计、数据库切分、Chooser 两级结构、烘焙链、重定向 |
| ⚠️ 需经验调参 | 5 项 | Mover 运动数值、Chooser 行内容、Schema 采样点与权重、AnimGraph 部分连线、节点旋钮数值 |
| ❌ 阻塞缺口 | **0 项** | — |

### 结论：**通过，但有明确边界**

**能做到**：从零搭出一套**结构正确、机制正确**的 MM + Mover locomotion 系统。
所有架构决策、契约设计、数据组织、管线拓扑都有依据，不需要猜。

**做不到**：字节级复刻 GASP 的手感。

**为什么这个边界是可接受的**：所有 ⚠️ 项都是**必须针对自己的动画重新确定的值**。
GASP 的混合时长、轨迹采样点、通道权重、速度阈值全部是针对 UEFN Mannequin
那套特定动画调出来的——**换一套动画，这些值本来就必须重调**。
蒸馏的价值在于「知道有哪些旋钮、每个旋钮的语义、调错了会出现什么症状」，
这三样都已具备（含 14 条症状→根因诊断表）。

### 唯一的真实风险

**引擎 API 签名未对本地源码构建做过验证。** GASP 资产保存自
`UE5 Release-5.7` / `Fortnite Release-38.00` 混合分支，而实际编辑器是源码构建。
`AnimNode_*` 的属性名、`Mover` 的接口在不同分支间可能有差异。

→ 缓解：动手前用 `/learn-engine-api` 对着本地引擎源码核一遍
`UCharacterMoverComponent` / `FAnimNode_MotionMatching` / `FPoseSearchSchema` 的实际签名。
这是写代码前的标准动作，不是本次蒸馏的缺口。

---

## 四、给实施者的最短路径

```
1. 阶段 A（契约）        —— 纯结构，照抄即可，半天
2. 阶段 B（Mover）       —— 先只做 Walking 模式跑通 PreSim/PostSim 闭环
3. 阶段 C 最小版         —— 先做 3 个库（Idle / Loops / Starts+Stops），单层 Chooser
4. 阶段 D 最小版         —— PoseHistoryCollector → MotionMatching → BlendStack → Output
                            先不加任何 Warping，确认 MM 本身在选对片段
5. 逐个加 Warping        —— 每加一个就跑一遍诊断表，确认没引入新症状
6. 最后加 OffsetRootBone + FootPlacement
7. 补 AnimModifier 烘焙链，回头把 Warping Alpha 门控接上
8. 数据库细分 + 加 LOD 层 Chooser
```

**关键**：第 4 步「先不加 Warping」很重要。
Warping 会掩盖 MM 选错片段的症状（脚滑被 warp 修掉了，但选的片段是错的）。
先确认 MM 裸跑正确，再叠修正层。
