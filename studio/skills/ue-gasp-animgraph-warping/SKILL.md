---
name: ue-gasp-animgraph-warping
description: GASP AnimGraph topology and warping math. Triggers on OrientationWarping, StrideWarping, OffsetRootBone, Steering, Inertialization, DeadBlending, BlendStack, AnimModifier, foot sliding, animation pop. 中文触发：脚滑/动画跳变/步幅不对/转弯上半身歪/惯性化/动画节点顺序。
user-invocable: true
metadata:
  version: 1.1.0
  verified: 2026-08-14 — 公式与阈值语义提取自 Epic Game Animation Sample 资产内嵌的 UPROPERTY ToolTip 原文；StrideScale 公式与 MaxCorrectionDegrees / MinRootMotionSpeedThreshold / DistributedBoneOrientationAlpha / bClampIKUsingFKLimits 的默认值已对 UE 5.8 分支源码（commit 41cc5887dfbf）逐条核实，标 [V]
  risk: safe
  argument-hint: '[AnimGraph or warping question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-gasp-animgraph-warping/SKILL.md
---

> **DSH invocation:** `/ue-gasp-animgraph-warping [AnimGraph or warping question]`

# AnimGraph 与 Warping

脚滑不是动画师的 bug，是代码驱动位移的必然结果。本篇讲怎么修，以及为什么是这么修。

## Activation / 何时用

- **Mandatory** —— 出现脚滑、动画跳变、过渡发飘时（先查 §7 诊断表再动手改数值）
- Trigger —— 搭 MM locomotion 的 AnimGraph，需要确定节点顺序
- Trigger —— 配 Warping 节点的参数，不确定某个旋钮做什么
- Trigger —— 要建 AnimModifier 烘焙管线
- Trigger —— 转弯时上半身姿态不对、曲线运动段脚部乱扭

**不适用**：MM 选错片段的问题——那是数据层，见 `ue-gasp-motion-matching-data`。
**先确认 MM 裸跑选对了片段，再叠 warping**（见 §8）。

## 1. 先理解位移所有权

代码驱动位移（Mover / CMC 拥有位移）有三条不可谈判的推论：

1. 动画系统必须**被喂**仿真的速度/状态，不能自己算一份然后指望两边一致
2. 带 Root Motion 的片段降级为**参考信号**，不是真值来源
3. **脚滑是预期的默认行为**，必须主动修（Warping / IK）

这就是为什么需要 OrientationWarping + StrideWarping + OffsetRootBone + FootPlacement 四层修正。

## 2. 公式（引擎 ToolTip 原文）

```
StrideScale = LocomotionSpeed / RootMotionSpeed
    0.5 → 步幅减半；2.0 → 加倍。通过缩放 IK 足部目标点实现。

Orientation  = RotationBetween(RootMotionDirection,  LocomotionDirection)
    超 MaxCorrectionDegrees 时反相（默认 180.f，见 §3 注）：
Orientation  = RotationBetween(RootMotionDirection, -LocomotionDirection)
    即向后走用「倒放式反相」而非扭 180°，避免髋部崩坏。

OffsetRootBone: offset(t) = offset(0) · 2^(-t / Halflife)
    半衰期与帧率无关——这是它优于每帧 Lerp(a, b, 0.1) 的原因。
```

## 3. 关键旋钮与它们存在的理由

> **默认值必须以源码为准，不要信资产里的 tooltip 文案。**
> 实例：`MaxCorrectionDegrees` 的 tooltip 写「default: 90 degrees」，
> 但 UE 5.8 源码声明 `float MaxCorrectionDegrees = 180.f;`
> （`Engine/Plugins/Animation/AnimationWarping/Source/Runtime/Public/BoneControllers/AnimNode_OrientationWarping.h:124`）。
> tooltip 是人写的散文，会过时；`= <值>` 的声明才是真值。

| 旋钮 | 为什么存在 |
|---|---|
| `MaxCorrectionDegrees` | 超过此角度时**反转 locomotion 方向**再 warp，而不是硬转 180°，避免髋部崩坏。5.8 默认 `180.f` [V] |
| `MinRootMotionSpeedThreshold`（Stride 与 Orientation 都有，5.8 默认均为 `10.0f` [V]） | 起步/急停片段中间有若干帧根运动速度≈0，`LocomotionSpeed / 0` 会爆炸。阈值跳过这些帧 |
| `DistributedBoneOrientationAlpha` + `SpineBones` | 下半身转了，上半身要**反向补偿**回来，否则整个人歪着走。alpha 决定补偿在脊椎各节的分配 |
| `bClampIKUsingFKLimits` / `bCompensateIKUsingFKThighRotation` | 用 FK 极限钳 IK，防止腿拉直/穿模 |
| `bOrientStrideDirectionUsingFloorNormal` | 斜坡上按地面法线摆正步幅方向 |
| `DisableSteeringBelowSpeed` | 低速不转向，避免原地抖 |
| `EOrientationWarpingSpace::RootBoneTransform` | OrientationWarping 必须在 OffsetRootBone 的空间里做，否则两者互相打架 |

## 4. 已确认的拓扑约束（来自 ToolTip 原文，非推测）

1. **Steering 只改根运动，不自己转**；由 OffsetRootBone 消费并实际执行旋转
2. **OrientationWarping 必须在 OffsetRootBone 的空间里做**
3. **IK 骨复制（CopyBone）必须在任何程序化节点之前**
   —— 原文：*"It is important to do this before any procedural nodes that could modify
   the IK bones, e.g. the orientation warping"*
4. 宏结构：`Locomotion 生成 → 前置程序化 → 分层(LinkedAnimLayer) → 后置程序化 → Output`

推荐节点链：

```
PoseSearchHistoryCollector → MotionMatching → BlendStack
  → OrientationWarping → StrideWarping → OffsetRootBone
  → 分层 → CR_Biped_FootPlacement (ControlRig) / FootPlacement → Output
```

> **纯粹逻辑状态机 + BlendStack**：用状态机作纯逻辑控制器（内不放动画资产），在 `On State Entry` 通过 Chooser + Pose Match 选出片段与起始帧后推入 `Blend Stack`，配合按移动/步态切换配置的 `Interrupt Mode` 与调优后的 `Continuing Pose Bias`（以及恢复 `MaxBlendInTimeToOverrideAnimation = 0.03`、`FastFeet+Root_Weight` 混合档），可同时根治状态重入权重跳变与 `Slide -> Stand` / 连跳粘滞。**严禁**把正常鼠标转向的 `ActorYaw` 增量（`gt_dy_tele`）当成瞬移复位去清零 `OffsetRootBone` / `FootPlacement` / `StrideWarping` 或强触发 `bMMForceInterrupt`；`InterruptOnDatabaseChange` 仅允许在 `MovementMode` 变更或接地态 `MovementState` / `Gait` 切换时触发。

### 4d. 鼠标摆动防腿抖与 VSM 阴影铁律（`P0-28` / `P0-31`）

- **`FootPlacement.PlantSettings.MaxExtensionRatio = 0.98`**：绝不可硬编码成 `0.50`（会强行折膝蹲缩并导致剧烈 `pelvis.Z` 跳变）。
- **`Enable_OrientationWarping` 曲线门控与动态空间**：在稳态循环/平移片段烘 `Enable_OrientationWarping = 1.0`、在转身/Pivot/急停/Idle/Jump/Slide 片段烘 `0.0`，并将 `OrientationWarping.Alpha` 与动态 `WarpingSpace`（`RootBoneTransform` / `ComponentSpace`）绑定到曲线与状态，而非写死常量 `1.0`。
- **`Steering` 与 `DesiredFacing` 绑定**：`DesiredFacing` 必须读取限速预测后的 `GetTransformTrajectorySampleAtTime(Trajectory, 0.50, false).Facing`（而非原始 `ControlRotation.Yaw`），且 `BlendStack` `BoundGraph` 内的双 `Steering` 节点必须绑定 `CurrentAnimAsset` 与 `CurrentAnimAssetTime`，并设置 `OrientationWarping.TargetTime = 0.8` 与 `Steering_Moving`（`ProceduralTargetTime = 0.2`、`AnimatedTargetTime = 2.0`、`DisableSteeringBelowSpeed = 10.0`、`BlendOption = Linear`）。
- **`MotionMatching` `BoundGraph` `IsNodeRootSet()` 与子图遮蔽防线**：构建 `bs_graph` 前必须重命名旧 `AnimGraphNode_MotionMatching_*.AnimationBlendStackGraph_0` 子图并清空非默认节点；连接 `OrientationWarping → ResetRoot → Steering → ComponentToLocal → Result` 前**必须对 `BlendStackResult.Result` 与 `BlendStackInput.Pose` 调用 `disconnect_pin`**，否则 `UAnimGraphNode_BlendStackResult::IsNodeRootSet()` 返回 `false` 会导致 UE 编译期丢弃整张 `BoundGraph`，将 `WorldRootYaw` 锁死在 `0.0°`！K2 数组查找与转换须用 `FUNC KismetArrayLibrary::Array_Contains`（`K2Node_CallArrayFunction`）+ `Cast To AnimSequenceBase` + `connect_nodes`（传 `NodeGuid`），保证通配引脚正确解析。
- **VSM 动态阴影防撕裂**：骨骼网格体组件设 `bounds_scale = 2.0`，避免高动态动作下包围盒裁切产生地面鞋/小腿阴影碎片。

### 4c. 程序化修正、Root Damping 与相机防抖

- **`CR_Biped_FootPlacement`（Control Rig / RigVM）**：在 `Mover`（无 CMC）或通用骨骼管线中替代依赖 `CMC` 的旧黑盒 `Foot Placement` 节点；采用 **`Null`（程序写入）+ `Control`（零偏移人工微调）成对模式**，避免人工修正被程序化节点覆盖。
- **世界空间 Root Damping（仅沿地面法线）**：在世界空间对 `Root` 骨施加弹簧平滑时**仅沿地面法线方向生效**（吸收台阶与翻越瞬时高度跳变，避免上坡时把角色拖进地面）。
- **相机挂接 `Root` 骨 + 新弹簧函数库**：将相机（`SpringArm`/Camera）挂接在骨骼网格体 **`Root` 骨** 而非 Actor 胶囊体上以消除台阶/落差抖动；使用 **`Critical Spring Damp`**（保留速度动量）或 **`Damp`**（无记忆，`Smoothing Time = 0.2`，帧率无关，首帧无 `FInterp`/`VInterp` 硬启动尖峰）。

### 4b. 第五条约束：根运动蒙太奇播放期间，OffsetRootBone 必须让位

上面四条讲的是节点**空间顺序**。还有一条**时间上的**互斥约束，它不在 ToolTip 里，
但漏了的症状极典型：**播放根运动蒙太奇时网格与 capsule 互相拉扯、动作结束后角色位置漂了**。

原因：蒙太奇此刻拥有旋转与位移的权威，而 OffsetRootBone 仍在按
`offset(t) = offset(0) · 2^(-t / Halflife)` 往回收它自己记的偏移——**两个东西同时在写根**。

规则：

1. 蒙太奇接管期间，按当前 GASP 的 helper **释放或锁定** ORB（`Get_OffsetRootTranslationMode` /
   `Get_OffsetRootRotationMode` 这组访问器就是给这件事用的开关）。
2. 全身动作用**独立的全身 slot**，别和 `UpperBody`、traversal 共用 slot group
   ——同 group 的蒙太奇会互相打断，表现为"攻击播一半没了"。
3. 需要对位时，**在蒙太奇进入 warp 窗口之前**由 gameplay 侧写好 Motion Warping 目标；
   窗口开始后再写等于没写。
4. 退出蒙太奇走惯性化 / DeadBlending 回 MM，并确认 **Pose History 有效**。
   Pose History 断了 → 退出瞬间 MM 用一段无效历史去查询 → 选到不相干片段（pose pop）。

接入层的选择判据（该走 slot 还是走 MM 库还是走 additive layer）见 `ue-gasp-rebuild` §G1。

## 5. Warping Alpha 门控（必须做）

引擎已知缺陷，原文：
> *"there is an issue with orientation warping when the animation is not moving in a
> straight line, which is why we use an anim curve to only enable orientation warping
> during sections of the animations where the motion is straight."*

**解法**：用 AnimModifier 离线烘一条 alpha 曲线标出「运动是直线的区间」，运行时当 warping 的 alpha。
算法：逐帧采样根骨姿势 → 判断根运动位移向量是否近似为零 → 钳制 → 写曲线。

> **通用原则**：引擎节点有已知限制时，不要在运行时写 if/else，
> 而是**离线把判据烘成曲线**。代价是一次批处理，收益是零运行时开销 + 逐帧精度。

## 6. 混合机制

### 惯性化 vs 交叉淡入

```
交叉淡入: Pose(t) = lerp(PoseA(t), PoseB(t), α)      混两个姿势，丢弃速度，只保 C0
惯性化  : Pose(t) = PoseB(t) + Decay(Δ, Δ', t)       只求值一个动画 + 衰减偏移，保 C1
```

优势：便宜（只算一个动画）、位置**和速度**都保住、时长变成衰减参数而非兼容窗口。

- **必须配逐骨骼 `BlendProfile`**（脊椎快、手指慢）。全局单一时长几乎总是错的。
- `FilteredBones` / `FilteredCurves`：某些量不该被平滑（布尔性质的曲线、武器附着骨），必须瞬变。
- `InertializationDeficit`：过渡中又来新请求时累积，**防止快速重复触发把衰减重置**。调连招时先看它。

### DeadBlending 是兜底

姿势差极大时惯性化外插会**过冲**。DeadBlending 改为逐步熄灭旧动画影响。
它的旋钮全是外插安全阀：`ExtrapolationHalfLife{,Min,Max}`、
`Maximum{Translation,Rotation,Scale,Curve}Velocity`。

### BlendStack 为什么是栈

MM 每帧都可能要求切新片段。传统状态机只能持有「当前 + 目标」两个姿势；
MM 需要**任意时刻 N 个正在衰减的过渡叠加**。

BlendStack **只发请求**，实际衰减由 `InertialBlendNodeTag` 指定的下游节点执行。
请求与执行分离 → 同一个图里可以有多套独立惯性化域（身体 / 上半身 / 脸）。

### 6b. Active Ragdoll 倒下与 4 步无缝起身

基于 `Physics Control` Profile 解耦 `Kinematic` / `PhysicalAnimation` / `Ragdoll` 后，无缝起身按 4 步执行：

1. 关闭 `CharacterCapsule` 物理 Profile（切换回碰撞/运动前准备）。
2. `Set Physics Instance` + `Set Pose Snapshot (Ragdoll)` + **`Override Pose History from Owning Mesh`**（把当前布娃娃姿态注入 `PoseHistory`，保证后续 Pose Match 与惯性化零跳变）。
3. 评估 `CHT_GetUpMontages`（Pose Match `PSD_GetUp`：`stand_F/B`, `roll_R/L`）→ `Play Montage`。
4. `Set Control Datas in Set`（线/角速度倍率 `0.4`）→ Delay `0.04s` → 恢复移动模式与默认物理 Profile。

## 7. 诊断表

| 症状 | 根因 |
|---|---|
| 状态切换可见 pop | 用了交叉淡入而非惯性化；或时长太短 |
| 过渡糊、飘 | 时长太长；或快速重复触发（查 `InertializationDeficit`） |
| 手指/头部滞后或突变 | 缺逐骨骼 `BlendProfile` |
| 脚滑 | 代码驱动位移未做 warping/IK —— **预期行为，必须下游修** |
| 起步/急停时步幅诡异 | 无根运动段除零（`MinRootMotionSpeedThreshold` / `bDisableIfMissingRootMotion`） |
| 转弯时上半身歪 | `DistributedBoneOrientationAlpha` + `SpineBones` 分配不对 |
| 曲线运动段脚部乱扭 | Warping Alpha 曲线没烘上 |
| 动画速度与实际不符 | 速度没从仿真传到动画图 |
| MM 选出奇怪片段 | 轨迹输入错（空间/单位/采样），或数据库覆盖有洞 |
| MM 反复横跳 | 缺 `PoseSearchContinuingProperties` / `MMCostLimit` / `PoseReselectHistory` |
| 切密度档位时跳变 | 跨库归一化统计量不一致 |
| 网格体飘出胶囊体 | 根骨偏移未收敛（`TranslationHalflife`） |
| 原地转身抖 | 低速仍在 steering（`DisableSteeringBelowSpeed`） |
| 多人下远端角色抖 | 原始复制变换直接驱动姿势——MM 会**放大**微小位置修正为姿势跳变，必须先插值 |

## 8. 实施顺序与调试（重要）

**先不加任何 Warping，让 MM 裸跑，确认选对片段；再逐个叠修正层，每加一个跑一遍诊断表。**

理由：Warping 会掩盖 MM 选错片段的症状——脚滑被 warp 修掉了，但选的片段是错的。
先叠 warping 会让后面所有归因都不可靠。精简数据库时优先砍过渡库与冗余起步角度（由 `Orientation Warping` 补偿），保留核心 18 条循环。

**调试组合**：用 **Rewind Debugger** 逐帧核对 `PoseSearchStackTransition`、`OffsetRootBone`、`OrientationWarping`、`Steering`，并用 **Pose Search Debugger（`Channel Breakdown`）** 拆解 Trajectory / Heading / Phase / Pose 通道代价。

## 9. AnimModifier 烘焙链（有依赖顺序）

```
AM_FootSpeed_L/R       烘 FootSpeed 曲线   ┐
AM_FootSteps_Walk/Run  打脚步 Notify       ┤
                                           ├→ Modulation（读上面两者，算脚步音量）
                                           └→ PhaseCurve（从 Notify 时间戳插值出相位曲线）
                                                 → PoseSearchFeatureChannel_Curve
```

- **顺序错了会静默产出全零曲线。** modifier 必须幂等（先 Remove 再重建），
  并用 `DoesCurveExist` 做前置检查。
- 写自定义 modifier 前**先查 `/Script/AnimationModifierLibrary` 有没有现成的**——
  参考实现 18 个 AnimModifier 里有 8 个只是引擎 modifier 换一组参数
  （MotionExtractor / CopyBones / Footstep 生成器）。

## Verification Checklist

- [ ] 每处过渡都明确选了惯性化或 DeadBlending，并写明理由（不是沿用默认）
- [ ] 配了逐骨骼 `BlendProfile`，不是单一全局时长
- [ ] Warping Alpha 曲线已烘并接上（否则曲线运动段脚部会乱扭）
- [ ] IK 骨复制排在所有程序化节点之前
- [ ] OrientationWarping 的 warping space 设为 OffsetRootBone 的根朝向
- [ ] `MinRootMotionSpeedThreshold` 已设，起步/急停段不做 warping
- [ ] 位移只有一个所有者——根运动 / LayeredMove / 数据驱动位移没有同时作用于同一段
- [ ] AnimModifier 烘焙链的执行顺序已确认，且每个 modifier 幂等
- [ ] `FootPlacement.PlantSettings.MaxExtensionRatio == 0.98`（非 `0.50`），未把正常 `ActorYaw` 转向误判为 `gt_dy_tele` 瞬移复位，且 `bounds_scale = 2.0`
- [ ] `Enable_OrientationWarping` 曲线按稳态循环(`1.0`)/转向急停(`0.0`)烘焙并绑定动态 `WarpingSpace`；`OrientationWarping.TargetTime == 0.8`，`DesiredFacing` 接 `GetTransformTrajectorySampleAtTime(..., 0.50, false).Facing`，`Steering_Moving` 配 `ProceduralTargetTime=0.2` / `AnimatedTargetTime=2.0` / `DisableSteeringBelowSpeed=10.0` / `BlendOption=Linear` 并绑定 `CurrentAnimAsset` / `CurrentAnimAssetTime`
- [ ] 构建 `BoundGraph` 前已重命名旧 `AnimationBlendStackGraph_0`、清空非默认节点并对 `BlendStackResult.Result` / `BlendStackInput.Pose` 执行 `disconnect_pin`（保证 `IsNodeRootSet() == true`、非 `WorldRootYaw == 0.0°`）
- [ ] `InterruptOnDatabaseChange` 仅限接地模式/状态/步态切换，不因 `TurnInPlace` / `bIsPivoting` / 鼠标摆动狂切片段
- [ ] MM 在**未加 warping** 的状态下先验证过选片段正确，并补跑 Walk & Run 小/大鼠标摆动（`±15°–35°` / `±90°–180°`）核验

## Related / 相关

- `ue-gasp-motion-matching-data` —— 数据库与 Chooser 决策层
- `ue-gasp-mover-pipeline` —— 速度/状态从仿真传到动画的链路
- `ue-animation-transition-math` —— 惯性化与位移所有权的原理推导
- `ue-animation-system` —— AnimGraph / 蒙太奇 / notify 的具体写法
- `ue-uasset-forensics` —— 本篇公式的提取方法
- 本仓库 `<STUDIO>/engine-reference/unreal/gasp/blueprint-logic-5.8.md` §3 —— GASP 的 Offset Root Bone 模式、Orientation Warping 空间、Strafe warp 方向与动态播放速率的实际公式（经官方 MCP 实时读取）

## AnimLoco MCP execution

When authoring the GASP BlendStack Sample subgraph (`bs_graph`) through AnimLoco, rename stale `AnimGraphNode_MotionMatching_*.AnimationBlendStackGraph_0` subgraphs, prune non-default nodes, call `disconnect_pin` on `BlendStackResult.Result` and `BlendStackInput.Pose` (required for `IsNodeRootSet()`), and wire `BlendStackInput → LocalToComponent → OrientationWarping(TargetTime=0.8) → ResetRoot → Steering ×2 (ProceduralTargetTime=0.2, AnimatedTargetTime=2.0, DisableSteeringBelowSpeed=10.0, BlendOption=Linear) → ComponentToLocal → Result`. Use `FUNC KismetArrayLibrary::Array_Contains` + `Cast To AnimSequenceBase` + `connect_nodes` (`NodeGuid`s) for K2 array wildcards, then compile and dump the graph back through the assigned isolated MCP port `<PORT>` (`8011..8029`).
