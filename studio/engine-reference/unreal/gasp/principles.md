# GASP 原理篇 — 机制层拆解

> 配套 `distilled.md`（架构篇）。架构篇回答「**怎么组织**」，本篇回答「**为什么必须这样**」。
>
> 本篇引用的公式、阈值语义、缺陷说明，**全部提取自项目资产内嵌的引擎 tooltip 原文**
> （UE 把 `UPROPERTY` 的 `ToolTip` 元数据序列化进了 `.uasset`），非二手转述。

---

## 零、三个第一性矛盾

现代角色动画系统的全部复杂度，可以归约成三个互相冲突的诉求：

```
        ①  响应性                 ②  真实性                ③  确定性
    输入要立刻生效            脚不能滑、姿势要连续       多人下所有端算出同一结果
           │                        │                         │
           └──── 位移所有权 ────────┘                         │
                      │                                       │
                      └───────── 仿真/表现分层 ───────────────┘
```

- ① vs ② → **位移所有权之争**（Part 1）
- ② 本身 → **姿势连续性问题**（Part 2）
- ①③ vs ② → **仿真与表现的分层**（Part 3）

GASP 的每一个技术选择都可以定位到这张图上。下面逐个拆。

---

## Part 1 — 位移所有权：代码驱动 vs 数据驱动

### 1.1 两种范式的根本区别

| | 数据驱动（Root Motion） | 代码驱动（Simulation） |
|---|---|---|
| 位移来源 | 动画片段本身 | 移动仿真 |
| 脚部接触 | 天然完美 | 必然打滑，需事后修 |
| 响应性 | 受片段约束 | 立即 |
| 网络 | 难（要从动画推导/复制） | 易（仿真权威且可预测） |
| 调参 | 重做动画 | 改变量 |

**GASP 选的是代码驱动**（Mover / CMC 拥有位移），因此有三条不可谈判的推论：

1. 动画系统必须被**喂**仿真的速度/状态，不能自己算一份然后指望两边一致。
2. 带 Root Motion 的片段降级为**参考信号**，不是真值来源。
3. **脚滑是预期的默认行为**，必须主动修（Warping / IK），不是动画师的 bug。

这正是 GASP 里存在 `OrientationWarping` + `StrideWarping` + `OffsetRootBone` + `FootPlacement`
四层修正的根本原因——它们全是「为代码驱动位移买单」。

### 1.2 StrideWarping —— 修「速度不匹配」

引擎 tooltip 原文给出的公式：

```
StrideScale = LocomotionSpeed / RootMotionSpeed
```

即：**当前实际移动速度 ÷ 动画自带的根运动速度**。比值 0.5 → 步幅减半；2.0 → 加倍。
通过缩放 IK 足部目标点实现，配套旋钮（均为项目实际配置项）：

```
FootDefinitions (StrideWarpingFootDefinition: IKFootBone / ThighBone / FKFootBone)
PelvisBone · IKFootRootBone · PelvisIKFootSolver
StrideDirection (组件空间) · StrideScaleModifier (可选钳制+插值)
bClampIKUsingFKLimits              ← 用 FK 极限钳 IK，防止腿拉直/穿模
bCompensateIKUsingFKThighRotation  ← 用 FK 大腿旋转补偿
bOrientStrideDirectionUsingFloorNormal  ← 斜坡上按地面法线摆正步幅方向
GravityDirection · FloorNormalDirection
bDisableIfMissingRootMotion / MinRootMotionSpeedThreshold
```

`MinRootMotionSpeedThreshold` 的 tooltip 说明其存在理由：
> *"This is useful to prevent unnatural strides when the animation has a portion with no root motion (i.e starts/stops)"*

**原理**：起步/急停片段中间有若干帧根运动速度≈0，此时 `LocomotionSpeed / 0` 会爆炸。
阈值把这些帧直接跳过。

### 1.3 OrientationWarping —— 修「方向不匹配」

引擎 tooltip 给出的公式：

```
Orientation = RotationBetween(RootMotionDirection, LocomotionDirection)
```

以及 `MaxCorrectionDegrees` 触发后的反相变体：

```
Orientation = RotationBetween(RootMotionDirection, -LocomotionDirection)
```

**原理**：拿一段「向前走」的动画，把下半身整体旋转到实际移动方向去，
就得到了任意角度的 strafe。tooltip 自述：

> *"Apply Orientation Warping (Strafe Warping is a better descriptor) to the animation,
> which causes the feet to move in different directions based on the locomotion direction.
> This can allow a forward walk to 'strafe' at different angles, which reduces foot sliding."*

关键旋钮：

| 旋钮 | 原理 |
|---|---|
| `MaxCorrectionDegrees` | 超过此角度时**反转 locomotion 方向**再 warp，而不是硬转 180°。tooltip: *"Rather than orientation warping by 180 degrees, the system will warp by 0 degrees"* —— 向后走用「倒放式反相」而非扭 180°，避免髋部崩坏。**⚠️ 默认值以源码为准**：资产 tooltip 文案里写「default: 90 degrees」，但 UE 5.8 源码声明 `float MaxCorrectionDegrees = 180.f;`（`AnimNode_OrientationWarping.h:124`）。tooltip 文案已过时，用 90 这个数会得到错误预期 |
| `DistributedBoneOrientationAlpha` + `SpineBones`(spine_01..05) | 下半身转了，上半身要**反向补偿**回来（否则整个人歪着走）。这个 alpha 决定反补偿在 5 节脊椎上的分配比例 |
| `MinRootMotionSpeedThreshold` | 同 StrideWarping：无根运动段不 warp。tooltip: *"prevent unnatural re-orientation when the animation has a portion with no root motion (i.e starts/stops/idles)"* |
| `EOrientationWarpingSpace::RootBoneTransform` | tooltip: *"Orientation Warping uses Offset Root Bone's root orientation as its warping space when it's enabled."* —— **必须在 OffsetRootBone 的空间里 warp**，否则两者互相打架 |
| `bCounterCompenstateInterpolationByRootMotion` + `CounterCompensateInterpSpeed` | tooltip: *"Disable this if your root motion is expected to be jittery, and you want orientation warping to smooth it out."* |
| `TargetTime` + `CurrentAnimAsset` | 取未来 `TargetTime` 秒的方向做匹配，*"to avoid temp orientation warps"* —— 防止瞬时抖动引起的假 warp |

#### GASP 自己承认的缺陷（资产内嵌注释原文）

> *"Currently there is an issue with orientation warping when the animation is not moving
> in a straight line, which is why we use an anim curve to only enable orientation warping
> during sections of the animations where the motion is straight. This should be fixed in
> future releases."*

**这条注释解开了一个谜团**：为什么 `Content/Blueprints/AnimModifiers/` 里有
`AM_OrientationWarpingAlpha`、`AM_RateWarpingAlpha`、`AM_WarpingAlpha`?

答案：它们**自动烘焙一条曲线，标出每段动画中「运动是直线的」区间**，
运行时用这条曲线当 warping 的 alpha 门控。ABP 里对应
`Get_OrientationWarpingWarpingSpace` / `Get_StrideWarpAlpha` / `AllowSlopeWarping`。

```
AnimModifier 离线分析根运动曲率 → 烘焙 WarpingAlpha 曲线到动画资产
                                        ↓
运行时 ABP 采样该曲线 → 喂给 OrientationWarping 的 Alpha
                                        ↓
          曲线动画段自动关闭 warping，直线段全开
```

> **原理蒸馏 A｜用离线烘焙绕过运行时缺陷**
> 引擎节点有已知限制时，不要在运行时写 if/else 判断——**离线把判据烘成曲线**。
> 代价是一次 AnimModifier 批处理，收益是零运行时开销 + 逐帧精度。
> 这是 GASP 里最值得抄的一个手法。

### 1.4 OffsetRootBone —— 解耦「胶囊体」与「网格体」

**要解决的问题**：代码驱动位移下，胶囊体是瞬间转向的（响应性），
但网格体如果跟着瞬转就像溜冰。反过来网格体慢慢转，又会飘出胶囊体。

**机制**：在根骨上维持一个 **offset（胶囊体变换 → 网格体变换的差）**，让网格体
在视觉上滞后/平滑，同时这个 offset 按指数衰减回零。

项目实际配置的旋钮：

```
EOffsetRootBoneMode::Accumulate    ← 累积偏移（转向时用）
EOffsetRootBoneMode::Interpolate   ← 插值收敛
TranslationMode / RotationMode
TranslationHalflife / RotationHalfLife      ← 指数衰减半衰期（核心参数）
TranslationSpeedRatio / RotationSpeedRatio  ← 按速度缩放衰减
TranslationDelta / RotationDelta
EOffsetRootBone_CollisionTestingMode::Disabled
OffsetRootBoneEnabled
```

**半衰期语义**：`offset(t) = offset(0) · 2^(-t / Halflife)`。
半衰期与帧率无关，这是它优于「每帧 Lerp(a, b, 0.1)」的原因（后者帧率相关）。

配套 cvar：`DDCvar.OffsetRootBone.TranslationRadius` —— 限制偏移最大半径，防止漂太远。

**与 Steering 的耦合**（tooltip 原文）：

> *"This node applies additional rotation to the animation's root motion in order to steer
> it toward a target. The root motion is consumed by the Offset Root Bone node, which
> handles the actual rotation of the root."*

即链路是：`Steering 改根运动 → OffsetRootBone 消费并实际执行旋转`。
Steering 自身不转，只改信号。

Steering 旋钮：`TargetOrientation`（目标朝向）、`SteeringTargetTime` / `ProceduralTargetTime`
（多少秒内到位）、`DisableSteeringBelowSpeed`（低速不转向，避免原地抖）。
`S_CharacterPropertiesForAnimation.SteeringTime` 就是 Pawn 传给它的时间预算。

GASP 自述该节点为实验性，且**需要两个 Steering 节点**（原地转身要单独一个，
因为部分属性尚不可 pin）。

---

## Part 2 — 姿势连续性：惯性化的数学

### 2.1 交叉淡入为什么会 pop

交叉淡入在 N 帧内混合两个姿势。两个姿势都是「真的」，但**中间的插值不是**——
它会穿过角色从未经历过的构型，并且**丢弃速度信息**。两个姿势差异越大，pop 越明显。

### 2.2 惯性化做的是完全不同的事

惯性化**不混合姿势**。它在切换瞬间取**姿势差**——连同其**导数**——
然后把这个 offset 叠加在**新动画**上，并衰减到零。

```
交叉淡入:  Pose(t) = lerp(PoseA(t), PoseB(t), α(t))      ← 混两个姿势
惯性化  :  Pose(t) = PoseB(t) + Decay(Δ, Δ', t)          ← 只算一个姿势 + 衰减偏移
                     └ Δ  = PoseA(t₀) - PoseB(t₀)      位置差
                       Δ' = 速度差                      ← 这一项给出 C1 连续
```

三个优势：
1. 切换后**只需求值一个动画** —— 更便宜。
2. 运动是 **C1 连续**的：位置**和速度**都保住了。
3. 过渡时长变成一个**衰减参数**，而不是「两个片段必须保持兼容」的窗口。

引擎的差值结构把 translation / rotation / scale 各自记为
**幅值 + 速度**（`TranslationMagnitude`/`TranslationSpeed`、`RotationAngle`/`RotationSpeed`…），
外加通用的 `Delta` + `Derivative` 对 —— **C1 连续性在数据结构里是显式写出来的**。
`bHasRootMotion` 单独跟踪，因为根运动不能像普通骨骼那样被惯性化。

### 2.3 关键：`InertializationDeficit`

过渡进行中又来一个新请求时，`InertializationDeficit` 累积。
它的作用是**防止快速重复触发把衰减重置**（重置会让动作糊成一团）。
连招/快速转向调试时，这是第一个要看的值。

### 2.4 BlendProfile：全局单一时长几乎总是错的

`DefaultBlendProfile` (`UBlendProfile`) 提供**逐骨骼衰减率**——脊椎快、手指慢。
症状对照：手指/头部滞后或突变 = 缺 BlendProfile。

GASP 实际使用（提取自 ABP）：
- `AnimNode_Inertialization:DefaultBlendProfile` / `FilteredBones` / `FilteredCurves`
- `AnimNode_BlendListByBool` 甚至支持 **true/false 两套 BlendProfile**
  （`bUseSeperateBlendProfileForFalse` + `BlendProfileForFalse`）——进入和退出用不同衰减率
- `GetBlendProfileByName(InBlendProfileName)` —— 运行时按名取，配合 `S_ChooserOutputs.BlendProfile`

`FilteredBones` / `FilteredCurves` 的 tooltip：
> *"List of bones that should not use inertial blending. These bones will change instantly
> when the animation switches."*

**原理**：某些量不该被平滑（例如布尔性质的曲线、武器附着骨），必须瞬变。

### 2.5 DeadBlending：惯性化的兜底

惯性化的软肋是**外插**：姿势差极大时，衰减一个 offset 可能过冲（overshoot）。
DeadBlending 换个思路——**逐步熄灭出旧动画的影响**，让新动画接管。

GASP 配置的 DeadBlending 旋钮全是**外插安全阀**：

```
ExtrapolationHalfLife / ExtrapolationHalfLifeMin / ExtrapolationHalfLifeMax
MaximumTranslationVelocity · MaximumRotationVelocity
MaximumScaleVelocity · MaximumCurveVelocity        ← 速度钳制，防过冲
FilteredBones / FilteredCurves / ExtrapolationFilteredCurves
bLinearlyInterpolateScales · bAlwaysUseDefaultBlendSettings
BlendTimeMultiplier                                 ← 全局缩放所有过渡时长（调手感的总闸）
```

**选择判据**：状态机过渡和蒙太奇打断 → 默认惯性化；姿势差极大处 → DeadBlending。
GASP 两个节点都放在图里，按情况走不同分支。

### 2.6 BlendStack：为什么是「栈」

`AnimNode_BlendStack` 的旋钮：`MaxActiveBlends`、`bUseInertialBlend`、`InertialBlendNodeTag`。

**原理**：Motion Matching 每帧都可能要求切到新片段。传统状态机一次只能持有
「当前 + 目标」两个姿势；MM 需要的是**任意时刻有 N 个正在衰减的过渡叠在一起**。
BlendStack 就是这个 N 层容器——新片段压栈，旧片段按各自的衰减曲线退出。

`InertialBlendNodeTag` 的 tooltip：
> *"Tag to force a specific inertialization / dead blending node to process inertial blend
> requests coming from this blend stack"*

即：BlendStack 只**发出请求**，实际衰减由下游被 tag 指定的 Inertialization/DeadBlending 节点执行。
**请求与执行分离**，所以同一个 AnimGraph 里可以有多套独立的惯性化域（身体/上半身/脸）。

`S_BlendStackInputs { Anim, Loop, BlendTime, BlendProfile, StartTime, Tags }`
就是压栈时的一条记录。

---

## Part 3 — Motion Matching 的实际机制

### 3.1 一句话原理

> 每帧在姿势数据库里**搜索**一个姿势，使其同时最好地匹配
> (a) 当前姿势 和 (b) 期望的未来轨迹，然后（通常用惯性化）混过去。
> 它用一次搜索替换掉整个手写状态机。

### 3.2 特征向量：搜索的度量空间

`PSS_Default` 实际构成（提取自资产）：

```
通道类型: PoseSearchFeatureChannel_{Group, Trajectory, Position, Velocity, Heading}
参与骨骼: pelvis, foot_l, foot_r
分组:     FeetVelZ  (EComponentStrippingVector::StripZ)
朝向轴:   EHeadingAxis::Y
预处理:   EPoseSearchDataPreprocessor::NormalizeWithCommonSchema
每通道:   Weight
轨迹采样: PoseSearchTrajectorySample.Offset  (时间偏移点)
镜像:     MirrorDataTable
```

**为什么要归一化**：位置的单位是 cm，速度是 cm/s，朝向是弧度。
不归一化的话代价函数会被量纲最大的通道主导。`NormalizeWithCommonSchema` +
`Normalization_Sets/PSN_*` 保证**跨数据库使用同一套归一化统计量**——
否则 Dense 库和 Sparse 库算出的代价不可比，切库时会跳。

**为什么 `StripZ`**：足部速度的垂直分量在平地移动中噪声大且信息量低，剥掉降维。

**为什么 20 个 Schema**：不同动作族的特征权重应该不同。
pivot 看轨迹曲率，stop 看速度衰减，idle 看姿势本身。
`PSS_Relaxed_{Pivots, Stops, Starts, StandTurn, RunSpins, WalkSpins, SprintPivots, Slide, SlideExit, Trans, Loops, Idle, Jump}` 就是这个拆分。

### 3.3 两大成本与 GASP 的对策

| 成本 | 原理 | GASP 的对策 |
|---|---|---|
| **数据量** | 质量正比于数据库覆盖度，昂贵 | ① `MMDatabaseLOD` 四档密度（Dense/Sparse/ExtremeSparse/Relaxed）② Chooser 把库切成 ~27 个窄库 |
| **搜索成本** | 每帧对全库算代价 | ① 降维（`StripZ`、通道选择）② Chooser 预筛，实际只搜一个窄库 |

> **原理蒸馏 B｜Chooser 是 MM 的「索引」**
> 数据库领域的类比：MM 是全表扫描，Chooser 是**在离散列上建的索引**。
> `Gait × MovementMode × MovementState × Stance × {IsPivoting, IsStarting, JustLanded_*, InAir, JustTraversed}`
> 这些布尔/枚举列把候选集从「全部动画」降到「几十帧」，MM 再在其中做连续匹配。
> 直接把上千片段丢进一个库让 MM 自己选，既慢又会跨语义选出诡异动画。

### 3.4 轨迹是接口（最关键的一条）

> **A motion-matching system is only as good as the future trajectory it is given,
> and that trajectory must come from the movement simulation.**

`AnimNode_PoseSearchHistoryCollector_Base` 的实际旋钮：

```
PoseCount                      过去保留多少帧姿势
SamplingInterval               历史采样间隔
PredictionSamplingInterval     预测采样间隔
TrajectoryHistoryCount         历史轨迹点数
TrajectoryPredictionCount      未来轨迹点数
TrajectorySpeedMultiplier      速度缩放
bGenerateTrajectory            是否自行生成轨迹
TrajectoryData / TransformTrajectory
RootBoneRecoveryTime
RootBoneTranslationRecoveryRatio / RootBoneRotationRecoveryRatio
bStoreScales / bResetOnBecomingRelevant
```

以及 `PoseSearchTrajectoryPredictorInterface` —— **轨迹预测器接口**，
让移动仿真把自己的预测轨迹注入 MM，而不是让动画层瞎猜。

**这是 Mover 项目上唯一真正重要的集成点**：
Mover 预测轨迹，动画系统消费它。**单位、空间（局部 vs 世界）、时间采样**三者
任一搞错，角色就会有一种「说不清哪里不对」的脱节感，且**无论怎么调动画都修不好**。

`RootBone*RecoveryRatio` 组：MM 切片段时根骨会跳，这组参数控制根骨误差的回收速率。

### 3.5 MotionMatching 节点的控制面

```
DatabasesToSearch              ← Chooser 的输出灌进来
InterruptMode / InterruptOnDatabaseChange / InterruptNotify
PoseReselectHistory            ← 防止反复重选同一批姿势造成抖动
PoseSearchContinuingProperties ← "继续播当前片段" 的优待（避免每帧都跳片段）
PoseSearchFutureProperties + FutureFacingDelta + FutureFacingOnTransitionStart
PlayRateRangeOverride / PlayRateMultiplier   ← 用变速再吸收一部分速度误差
BlendTime / BlendProfile / MaxActiveBlends
PoseSearchInteractionAvailability            ← 多角色互动匹配
```

**`ContinuingProperties` 是手感的隐形关键**：如果每帧都严格选全局最优，
角色会在两个代价接近的片段间反复横跳。给「当前正在播的片段」一个代价折扣，
只有新候选明显更优时才切——这就是 `S_ChooserOutputs.MMCostLimit` 的作用位置。

### 3.6 MM 作为「代价函数」的复用

GASP 把 PoseSearch 当**通用的姿势相似度度量**用，而不只是选 locomotion 帧：

| 用途 | Schema | 输入 | 输出 |
|---|---|---|---|
| Locomotion | `PSS_Default` / `PSS_Relaxed_*` | 姿势 + 轨迹 | 最佳帧 |
| **选穿越 Montage** | `PSS_Traversal_Chooser` | `S_TraversalChooserInputs`(含 PoseHistory) | `ActionType` + **`MontageStartTime`** |
| **选 SmartObject 接近动画** | — | `SmartObjectSelectionInputs{PoseHistoryNode, TargetAngle, TargetDistance}` | **`Cost`** + `StartTime` |

后两者的精髓：**输出里带 `StartTime`** —— 不是从头播 Montage，
而是算出「从这条 Montage 的第 0.37 秒切入，与当前姿势最贴合」。
这让穿越/交互动作的接入几乎无跳变。

SmartObject 更进一步：把 `Cost` 暴露成 StateTree 的转移条件
（GameplayTag `StateTree.SmartObject.MotionMatch.CostSuccess`）——
**代价太高就换个槽位或换个接近动作**，AI 决策直接消费动画匹配质量。

自定义通道 `PSC_DistanceToTraversalObject` / `PSC_Traversal_Pos` / `PSC_Traversal_Head`
就是为这个用途专门加的特征维度。

---

## Part 4 — 仿真确定性：Mover 的网络模型

### 4.1 为什么 Mover 必须重构输入管线

网络预测的核心循环：

```
客户端: ProduceInput → 本地立即仿真 → 显示  ┐
                     └─ 输入上行 ─→ 服务器  │  同一份 InputCmd
服务器: 权威仿真 → 状态下行 ─────────────→  │
客户端: 收到权威状态 ≠ 本地预测 ?           │
          └─ 回滚到权威状态 → 用缓存的输入序列 **重放** 到当前帧
```

**重放要求**：给定相同的 `(StartState, InputCmd, TimeStep)`，必须得出相同的 `EndState`。

推论：**任何影响位移结果的量，必须是 `InputCmd` 的一部分**。
不能来自动画线程（动画不参与回滚）、不能来自随机数、不能来自异步物理。

这解释了三件事：
1. `bTickPhysicsAsync=False`（异步物理破坏确定性）
2. `S_MoverCustomInputs` 里为什么有 `RotationOffset` 和 `MovementDirection`
   —— 它们影响角色朝向 → 影响移动方向 → 必须进仿真输入
3. Mover Pawn 上为什么直接跑 Chooser（`MakeChooserEvaluationContext` /
   `EvaluateObjectChooserBase` / `CHT_RotationOffsetCurve`）
   —— Chooser 求值必须发生在 `ProduceInput` 阶段，不能在动画层

### 4.2 与 CMC 分支的对照实验

**同一个功能，两个落点**：

| | CMC 分支 | Mover 分支 |
|---|---|---|
| `MovementDirection` 算在哪 | **AnimBP 内**（`S_MovementDirectionThresholds` + `E_MovementDirectionBias` 都在 CMC_ABP 依赖里） | **Pawn 内**（`Get_MovementDirectionAndOffset` 在 Pawn 上） |
| 为什么 | CMC 不做输入重放，动画层算无所谓 | 必须进 `InputCmd` |

> **原理蒸馏 C｜分层判据**
> 「这个量该放仿真层还是表现层？」有一个机械的判据：
> **它会不会影响下一帧的位置/速度？**
> 会 → 进 InputCmd（进仿真）；不会 → 留在动画层。
> GASP 把同一个功能在两个分支放在不同层，是把这条判据演示得最清楚的现成例子。

### 4.3 `FMoverDataCollection`：类型擦除的可扩展仿真状态

蓝图里读自定义输入的方式（提取自 `BP_MovementMode_Walking`）：

```
K2_GetMoverComponent
  → K2_GetDataFromCollection(out DidSucceed, out TargetAsRawBytes)
  → 解出 S_MoverCustomInputs
```

注意返回的是 **raw bytes**。`FMoverDataCollection` 是一个类型擦除的数据袋，
自定义的 InputCmd / SyncState / AuxState 以字节块存取。

**为什么要这样设计**：网络预测需要对仿真状态做序列化、插值、比较。
如果状态是硬编码结构，扩展就要改引擎。类型擦除 + 注册机制让**蓝图能扩展仿真状态**，
这是 Mover 相对 CMC 最大的架构进步——CMC 想加一个复制的移动状态需要 C++。

### 4.4 Transition 的求值契约

```
BaseMovementModeTransition::Evaluate(
    MoverTickStartData { InputCmd : MoverInputCmdContext
                       , SyncState : MoverSyncState
                       , AuxState  : MoverAuxStateContext },
    TimeStep : MoverTimeStep
) → TransitionEvalResult

可达上下文: MoverComponent / CharacterMoverComponent · MoverBlackboard
           ProposedMove { LinearVelocity, AngularVelocityDegrees, EMoveMixMode }
```

三段状态的语义分工：
- `InputCmd` —— 本帧的意图（会被复制、会被重放）
- `SyncState` —— 需要在网络上同步且参与回滚的状态（位置、速度、模式）
- `AuxState` —— 辅助状态（不必逐帧同步，但参与仿真）
- `MoverBlackboard` —— **不参与回滚**的临时缓存（如 `TryGetFloorCheckHitResult` 的地面查询结果）

把东西放错格子的后果：放进 SyncState 浪费带宽；该同步的放进 Blackboard 会导致
客户端与服务器分歧。

### 4.5 GASP 的网络配置

```ini
PreferredTickingPolicy=Independent      ; 各客户端独立 tick
FixedTickFrameRate=60                   ; 仿真固定 60Hz（与渲染帧率解耦）
SimulatedProxyNetworkLOD=Interpolated   ; 远端代理走插值，不做预测
FixedTickInputSendCount=6               ; 输入冗余发 6 帧
IndependentTickInputSendCount=6
MaximumRemoteInputFaultLimit=6          ; 容错上限
FixedTickInterpolationBufferedMS=100    ; 插值缓冲
IndependentTickInterpolationMaxBufferedMS=250
bForceEngineFixTickForcePhysics=True
```

`InputSendCount=6` 的原理：**输入是不可重发的**（重发就晚了），
所以每个包冗余携带最近 6 帧输入，丢包时服务器仍能补齐输入序列而不必猜。
这是 UDP 游戏网络的标准手法。

### 4.6 联机化时 GASP 会踩的坑

（GASP 本身是单机样例；以下为联机化时的已知问题）

| 坑 | 原因 | 修法 |
|---|---|---|
| 远端角色抖动 | 原始复制变换直接驱动姿势，MM 会**放大**微小位置修正为姿势跳变 | 先插值再驱动动画（`ENetworkSmoothingMode::Exponential` 或等价方案）——**绝不让原始纠正变换直接进 MM** |
| 瞄准方向在他人端错误 | AO 取自 `GetControlRotation()`，但模拟代理没有 owner 的 controller | 改用 `GetBaseAimRotation()`（服务端权威、已复制） |
| 蒙太奇在代理上卡死/T-pose | 条件式 blend out 等一个永不到来的条件 | `BP_NotifyState_MontageBlendOut` → **Force Blend Out**，保证逻辑闭环 |
| 穿越只在 owner 端播 | 未服务端驱动 | 服务端驱动或 GAS 激活，让所有代理同步播 |
| 以为输入上下文会自己复制 | MM 需要速度/加速度/瞄准，不只是变换 | 显式喂给代理 |

注意项目里已存在 `BP_NotifyState_MontageBlendOut` 和 `E_TraversalBlendOutCondition`——
挂钩点是现成的。

---

## Part 5 — 诊断表（症状 → 机制）

| 症状 | 根因 | 查哪里 |
|---|---|---|
| 状态切换可见 pop | 用了交叉淡入而非惯性化；或时长太短 | `AnimNode_Inertialization` 是否在链路上、`BlendTime` |
| 过渡糊、飘 | 时长太长；或快速重复触发 | `InertializationDeficit` |
| 手指/头部滞后或突变 | 缺逐骨骼 `UBlendProfile` | `DefaultBlendProfile` / `FilteredBones` |
| 脚滑 | 代码驱动位移未做 warping/IK —— **预期行为，必须下游修** | `StrideScale = LocomotionSpeed / RootMotionSpeed` 是否生效 |
| 起步/急停时步幅诡异 | 无根运动段除零 | `MinRootMotionSpeedThreshold` / `bDisableIfMissingRootMotion` |
| 转弯时上半身歪 | 反向补偿分配不对 | `DistributedBoneOrientationAlpha` + `SpineBones` |
| 曲线运动段脚部乱扭 | 已知引擎限制 | Warping Alpha 曲线是否烘上（`AM_OrientationWarpingAlpha`） |
| 动画速度与实际不符 | 速度没从仿真传到动画图 | `S_CharacterPropertiesForAnimation.Velocity` 链路 |
| MM 选出奇怪片段 | 轨迹输入错（空间/单位/采样），或数据库覆盖有洞 | `PoseSearchTrajectoryPredictorInterface`、`TrajectoryPredictionCount` |
| MM 在两个片段间反复横跳 | 缺少继续播的代价折扣 | `PoseSearchContinuingProperties` / `MMCostLimit` / `PoseReselectHistory` |
| 切换密度档位时跳变 | 跨库归一化统计量不一致 | `Normalization_Sets` / `NormalizeWithCommonSchema` |
| 网格体飘出胶囊体 | 根骨偏移未收敛 | `TranslationHalflife` / `DDCvar.OffsetRootBone.TranslationRadius` |
| 原地转身抖 | 低速仍在 steering | `DisableSteeringBelowSpeed` |
| 穿越不触发且无报错 | trace 通道未 Block | `Traversable` (ECC_GameTraceChannel1) 默认 Ignore |

---

## Part 6 — 原理蒸馏总表

| # | 原理 | 判据/公式 |
|---|---|---|
| A | 用离线烘焙绕过运行时缺陷 | 引擎节点有已知限制 → AnimModifier 烘成曲线门控，零运行时开销 |
| B | Chooser 是 MM 的索引 | 离散列建索引 → MM 只在窄库里做连续匹配 |
| C | 仿真/表现分层判据 | **会不会影响下一帧位置/速度？** 会 → InputCmd；不会 → 动画层 |
| D | 位移只能有一个所有者 | 根运动 / LayeredMove / 数据位移不得同时作用于同一段 |
| E | 轨迹是 MM 的唯一接口 | 轨迹必须来自移动仿真；单位/空间/采样错了动画调不回来 |
| F | 惯性化保 C1，交叉淡入只保 C0 | 差值结构显式存 `Delta` + `Derivative` |
| G | 请求与执行分离 | BlendStack 发请求 → tag 指定的 Inertialization 节点执行 |
| H | 归一化让跨库代价可比 | `NormalizeWithCommonSchema` + 共享 `PSN_*` |
| I | 输出 `StartTime` 而非从头播 | 穿越/交互动作零跳变接入的关键 |
| J | 半衰期优于每帧 Lerp | 半衰期与帧率无关，`offset(t) = offset(0)·2^(-t/T½)` |

---

## 附：本篇事实来源

所有公式与 tooltip 原文提取自：

```bash
# UE 把 UPROPERTY 的 ToolTip 元数据序列化进了 .uasset
grep -aoE '[ -~]{20,}' SandboxCharacter_Mover_ABP.uasset | grep -iE '公式关键词'

# AnimNode 属性全表（节点的完整控制面）
grep -aoE 'AnimNode_[A-Za-z]+:[A-Za-z]+' SandboxCharacter_Mover_ABP.uasset | sort -u
```

第二条命令是本次挖掘的关键——`AnimNode_X:Property` 这个命名模式把
每个动画节点的**完整旋钮清单**直接暴露出来，无需打开编辑器。
