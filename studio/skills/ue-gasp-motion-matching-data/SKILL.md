---
name: ue-gasp-motion-matching-data
description: 'Motion Matching data layer: PoseSearch schema feature design, database splitting, Chooser two-level decisions. Triggers on PoseSearchSchema, PoseSearchDatabase, Chooser table, PoseSearchColumn, MM picks the wrong animation. 中文触发：运动匹配/Schema 设计/数据库切分/Chooser 表/选动画选错。'
user-invocable: true
metadata:
  version: 1.2.0
  verified: 2026-08-16 — 七条规律来自 Epic Game Animation Sample 内 20 张 PSS_* schema 与 27 张 Chooser 表的逐一提取对比；§7b 的 Chooser→BlendStack 流程与混合时长档位由 BlueprintTools.read_graph_dsl 从参考实现原图读出
  risk: safe
  argument-hint: '[PoseSearch or Chooser question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-gasp-motion-matching-data/SKILL.md
---

> **DSH invocation:** `/ue-gasp-motion-matching-data [PoseSearch or Chooser question]`

# Motion Matching 数据层

MM 最常见的误用是「把上千个片段丢进一个大库让它自己选」。那样既慢，
又会跨语义选出诡异动画。本篇给出正确的数据组织方式。

## Activation / 何时用

- **Mandatory** —— 设计 PoseSearch Schema 之前（选错通道/骨骼会稀释代价函数，且症状难归因）
- Trigger —— MM 选出的片段不对，或在两个片段间反复横跳
- Trigger —— 要按性能档位切换 MM 数据库密度
- Trigger —— 要用 Chooser 做动画/Montage 选择
- Trigger —— 要让同一套逻辑在不同角色上代入不同动画资产
- Trigger —— 要把一张现成的 Chooser 表读成结构化数据（列、行、单元格、Fallback、嵌套表），或复刻后核对一致 → `anim-dump` 通道的 `dump_chooser_table` + `<STUDIO>/tools/anim-dump/dump_diff.py chooser`（`/ue5-mcp` `../ue5-mcp/references/blueprint-distillation.md`）

**不适用**：非人形或无动捕数据的角色——那种情况 MM 的前提（覆盖充分的动作库）不成立，
应走程序化步态（ControlRig + PBIK / Locomotor）。
纯手感调参（混合时长、惯性化）见 `ue-gasp-animgraph-warping`。

## 1. 核心架构：Chooser 降维 + MM 连续匹配

```
离散游戏状态 ──Chooser──▶ 一个窄数据库 ──MM──▶ 最佳帧
```

数据库领域的类比：**MM 是全表扫描，Chooser 是在离散列上建的索引。**

收益三条：① 搜索成本随库大小线性下降 ② 语义边界由设计师控制，不会跨状态选出诡异动画
③ 每个库可以配不同 Schema（不同特征权重）。

## 2. 目录组织

```
<PROJECT>/Content/<Character>/Animations/MotionMatchingData/
├── Schemas/             特征向量定义（用什么匹配）
├── Channels/            自定义特征通道
├── Normalization_Sets/  跨库归一化统计量
├── Databases/           按密度分档 + 按状态切分
└── CHT_PoseSearchDatabases{,_Dense,_Sparse,_ExtremeSparse}   选库决策
```

## 3. Schema 是特征工程，不是配置

**七条实证规律**（来自 20 张 schema 的横向对比）：

**① 动态动作只看脚。** Starts / Stops / Pivots / Spins / StandTurn 一律只用 `foot_l` + `foot_r`。
判别信息全在「哪只脚着地、脚处于步态相位的哪一点」。
加 pelvis 或脊椎只引入噪声并抬高搜索维度。

**② Idle 类必须用 `Pose` 通道。** idle 下轨迹约等于 0，**轨迹通道没有判别力**，
只能靠全身姿势匹配。可额外加 `spine_05`（上身朝向）——idle 之间的差异主要在上身。

**③ 循环动作用双采样 `Curve` 相位通道（可省去 Pose 通道）。** 循环动画的匹配本质是**相位对齐**而非姿势对齐：如参考实现的 `PSS_Relaxed_Loops` **不含 Pose 通道**，仅用 `Trajectory + Heading + 两个 Phase 曲线通道`（采样**当前值**与 **`0.033s` 前值**），同时比较相位数值与变化斜率符号（上升段 vs 下降段，配合 `contact_l/r` 曲线），从根本上避免交叉淡入时左右腿互换与滑步。相位曲线由 AnimModifier 从脚步 Notify 时间戳插值烘出。

**④ 特殊动作按语义加骨。** Slide 加 `root`（根骨相对位移是核心判据），
SlideExit 再加 `hand_r`（撑地手）。**加骨骼要有语义理由，不是越多越准。**

**⑤ 分量剥离按动作平面选。** 平地移动 `StripZ`（垂直分量是噪声）；
跳跃可能 `StripXY` 与 `StripZ` 并存（不同通道用不同剥离）；翻越 `StripXY`（主要看垂直剖面）。

**⑥ 轨迹质量够高时姿势特征可以整个省掉。** 参考实现里 Mover 分支的默认 schema
只用 `Curve + Trajectory`，**零骨骼特征**。轨迹来自确定性仿真、质量高，足以单独承担匹配。

**⑦ 独立用途不做归一化。** 归一化的意义是让不同数据库的代价可比以便跨库切换。
只在自己候选集里比大小的用途（如穿越选 Montage）不设 `DataPreprocessor`。

### 归一化为什么重要

位置单位 cm、速度 cm/s、朝向弧度——不归一化的话**代价函数会被量纲最大的通道主导**。
`NormalizeWithCommonSchema` + 共享 Normalization Set 保证跨库统计量一致。
不一致的症状：**切密度档位时姿势跳变**。

## 4. 数据库切分模板

```
{Stand, Crouch} × {Walk, Run, Sprint} × {Loops, Starts, Stops, Pivots, TurnInPlace, SpinTransition}
+ Idles, Jumps{,_Far,_FromTraversal}, Lands_{Heavy,Light}, FromTraversal
```

参考实现的 Dense 档约 27 个窄库。

> **动画集与裁剪纪律（UFSH2026）**：
> - **`Relaxed` vs `Neutral`**：`Relaxed` 动画集（包含 `Slide` 滑铲、任意朝向 `Spins`、六向循环 + `Switch` 过渡、走跑 `GaitTransitions`）是按 **`Mover` 运动模型**创作的；直接接 `CMC` 不保证轨迹匹配，需对齐进入速度、胶囊时机、曲线与 `Interrupt Mode`。
> - **裁剪优先级（`Dense -> Sparse -> Extreme_Sparse`）**：优先砍过渡类库（`SpinTransition`、轻重着地、`FromTraversal`，例如 `35 -> 16` 库），其次削减类内起步角度变体（如 `28 -> 14 -> 3` 并由 `Orientation Warping` 补偿），**绝不优先砍核心 18 条 locomotion 循环**。

## 5. Chooser 列类型全集

| 列 | 用途 | 陷阱 |
|---|---|---|
| `FloatRangeColumn` | 连续量落区间 | **角度类必须开 `bWrapInput`**，否则 350°→10° 的跨零点区间永远匹配不到 |
| `EnumColumn` | 单枚举比较 | — |
| `BoolColumn` | 布尔匹配 | `EBoolColumnCellValue` 有 **Any** 档 = 「这列对本行无所谓」，不要写两行 True/False |
| `MultiEnumColumn` | 一格匹配多个枚举值 | — |
| `PoseSearchColumn` | **用 MM 代价当筛选/排序列**（见 §6） | 配 `PoseSearchColumnNullInputValue` 兜底 |
| `RandomizeColumn` | 同权候选随机选，做变化度 | — |
| `OutputStructColumn` / `OutputEnumColumn` | 行不只选资产，还产出结构体/枚举字段 | — |

选库决策典型是**两级**：顶层 `FloatRangeColumn(LOD)` → `NestedChooser` 分派到密度子表；
子表用 `EnumColumn(Gait/MovementMode/MovementState/Stance)` +
`BoolColumn(InAir/IsPivoting/IsStarting/JustLanded_*/JustTraversed)` 选具体库。

## 6. PoseSearchColumn：MM 是 Chooser 的一列，不在其后

直觉会以为流程是「Chooser 选完 → 再跑 MM」。**实际是 PoseSearch 代价被实现成一种列类型，
和 Bool/Float 列平级参与同一次求值**：

```
硬过滤（几何/状态可行性）        软打分（姿势贴合度）
Bool / Float / MultiEnum 列  →  PoseSearchColumn 列
                             →  输出最佳候选 + StartTime
```

好处：硬约束与软偏好**在同一张表里表达**，设计师看到的是一张表而不是两套割裂系统。

**输出里带 `StartTime` 是精髓**：不是从头播 Montage，而是算出「从第 0.37 秒切入
与当前姿势最贴合」。这让穿越/交互动作的接入几乎无跳变。

同样手法可把 `Cost` 暴露成 AI（StateTree）的转移条件——代价太高就换槽位或换接近动作，
**让 AI 决策直接消费动画匹配质量**。

## 7. ProxyTable：资产层的依赖注入

```
ProxyAsset  （抽象接口）   定义 ProxyType + 输入/输出结构体类型
ProxyTable  （实现绑定表） Entries: { ProxyAsset -> 具体 ChooserTable }
```

调用方引用抽象 ProxyAsset，运行时由当前上下文挂载的 ProxyTable 解析成具体表。
等价于虚函数表 / DI 容器。**一套逻辑，按角色注入不同资产表**——
这是多角色共用同一套交互逻辑的机制。

## 7b. Chooser → BlendStack 的完整桥接（参考实现原文逻辑）

从参考实现的 `SetBlendStackAnimFromChooser` 读出的实际流程（`read_graph_dsl` 取得）：

```
1. MotionMatch(self, ValidAnims, "PoseHistory") → result（含 SearchCost、SelectedAnim）
2. 保存上一帧 BlendStackInputs，重置 NoValidAnim / NotifyTransition 标志
3. EvaluateChooser(CHT_CharacterAnimations) → (S_ChooserOutputs, ValidAnims[])
4. if ValidAnims 为空:
       NoValidAnim = true; return          ← Chooser 没给候选就直接放弃
   else:
       用 ChooserOutputs 填 S_BlendStackInputs（Anim / Loop / BlendTime / BlendProfile / StartTime）
5. if ChooserOutputs.UseMM:
       SearchCost = result.SearchCost
       if 选中的是合法 AnimationAsset
          AND (MMCostLimit > 0 ? SearchCost <= MMCostLimit : true):
            改用 MM 选中的动画覆盖 BlendStackInputs
       else:
            NoValidAnim = true; return      ← MM 代价超限就放弃，不硬用
6. if ForceBlend: ForceBlendOnNextUpdate(BlendStackNode)
```

**要点**：`UseMM` 与 `MMCostLimit` 是**两级闸门**。
Chooser 先无条件给出候选与混合参数；只有 `UseMM` 为真时才让 MM 介入；
即便介入了，`MMCostLimit > 0` 时代价超限仍会退回「无有效动画」而不是强行用一个烂匹配。
在状态机解耦架构中，**状态机仅作纯逻辑控制器（状态内不直接放动画）**，由 `On State Entry` 评估 Chooser + Pose Match（亦可用于起身 `CHT_GetUpMontages` 匹配 `PSD_GetUp`）后交给 **`Blend Stack`** 从指定帧交叉淡入，消除状态重入的权重跳变。

`MMCostLimit = 0` 表示不设上限（表达式里的 `> 0` 判断就是这个用途）。

> 设计意图：**宁可明确报「没有合适动画」，也不要用一个代价很高的匹配糊过去**。
> 上游（状态机/BlendStack）能对 `NoValidAnim` 做兜底，但对一个悄悄选错的动画无能为力。

### 实测的混合时长（参考实现 `Get_MMBlendTime`）

```
当前 OnGround, 上帧 OnGround  → 0.5s
当前 OnGround, 上帧 InAir     → 0.2s    ← 落地要更快，否则脚陷进地面
当前 InAir,    速度 > 100     → 0.15s   ← 高速入空中，快切
当前 InAir,    其他           → 0.5s
```

这些是针对参考实现那套动画调出来的，**换动画必须重调**——但档位结构（落地更快、
高速更快）是可以直接借鉴的。

## 8. MM 反复横跳、手感粘滞与调试

- **防反复横跳**：给「当前正在播的片段」一个代价折扣，只有新候选明显更优时才切：`PoseSearchContinuingProperties`（`Continuing Pose Bias`：`Stand_Walk_Loops`/`Stand_Run_Loops`/`Stand_Sprint_Loops`/`Crouch_Walk_Loops` 设 `continuing_pose_cost_bias = -0.12`，`Slide_Exit_*` 设 `-0.50`）/ `MMCostLimit` / `PoseReselectHistory`，并保持 `MaxBlendInTimeToOverrideAnimation = 0.03` 与 `FastFeet+Root_Weight` 混合档。不设的后果是两个代价接近的片段每帧重选（高频抖动）；但 `Continuing Pose Bias` 过高又会导致操作粘滞。
- **严格限制 `Interrupt Mode`（`InterruptOnDatabaseChange` / `bMMForceInterrupt`）**：仅在 `(MovementMode != Last) || ((MovementState != Last || Gait != Last) && MovementMode == OnGround)` 时打断重选（如连续起跳 `Jump`、`Ground <-> Air`）。**严禁**在正常鼠标摆动转向（`gt_dy_tele`）、`bIsPivoting` 或 `TurnInPlace` 时强行触发 `bMMForceInterrupt`，否则会导致 `Pivot`/`Start`/`Loop`/`Stop` 狂跳与腿部鬼畜抖动（`S03d` 小/大幅度鼠标摆动必测）。
- **`Enable_OrientationWarping` 曲线与 `DesiredFacing`**：稳态循环/横移片段烘 `Enable_OrientationWarping = 1.0`，转身/Pivot/急停/Idle/Jump/Slide 烘 `0.0`；`DesiredFacing` 取 `GetTransformTrajectorySampleAtTime(Trajectory, 0.50, false).Facing`，且 `BlendStack` `BoundGraph`（构建前须清理旧 `AnimationBlendStackGraph_0` 并对 `BlendStackResult.Result`/`BlendStackInput.Pose` 调用 `disconnect_pin` 避免 `IsNodeRootSet() == false`）内设 `OrientationWarping.TargetTime = 0.8` 与 `Steering_Moving`（`ProceduralTargetTime = 0.2`、`AnimatedTargetTime = 2.0`、`DisableSteeringBelowSpeed = 10.0`、`BlendOption = Linear`）并绑定 `CurrentAnimAsset`、`CurrentAnimAssetTime`。
- **调试工具**：先用 **Rewind Debugger** 追踪帧级选择与过渡栈，再用 **Pose Search Debugger** 的 **`Channel Breakdown`** 逐通道检查 Trajectory / Heading / Phase / Pose 的实际代价归因。

## Verification Checklist

- [ ] 每张 Schema 的骨骼选择都有语义理由，不是统一套一份模板
- [ ] Idle 类 schema 用了 `Pose` 通道（而非只靠轨迹）
- [ ] 循环类 schema 用了 `Curve` 通道，且相位曲线已由 AnimModifier 烘出
- [ ] 跨库切换的库共享同一个 Normalization Set
- [ ] 角度类 `FloatRangeColumn` 开了 `bWrapInput`
- [ ] 每张 Chooser 表都设了 `FallbackResult`（全表失配返回 null 会让角色卡住且无报错）
- [ ] 便宜的离散列排在昂贵的 `PoseSearchColumn` 之前
- [ ] 宽表已拆成 `NestedChooser`，行数不是笛卡尔积
- [ ] 用 `DisabledRows` 逐行禁用来定位问题，而不是删行

## Related / 相关

- `ue-gasp-data-contracts` —— Chooser 消费的枚举与结构体定义
- `ue-gasp-animgraph-warping` —— AnimGraph 侧如何消费选出的库
- `ue-gasp-mover-pipeline` —— 轨迹从哪来（MM 的唯一接口）
- `ue-animation-transition-math` —— MM 的数据量与搜索成本原理
- `ue-uasset-forensics` —— 本篇七条规律的提取方法
- 本仓库 `<STUDIO>/engine-reference/unreal/gasp/asset-dump-5.8.md` —— UE 5.8.4 无头导出的 GASP Chooser 决策表 / Schema 通道（`<STUDIO>/tools/anim-dump/headless/run-headless.sh` 可重跑）
- 本仓库 `<STUDIO>/engine-reference/unreal/gasp/blueprint-logic-5.8.md` —— GASP ABP 里 MM 的实际调用：轨迹采样参数、`Get_MMInterruptMode` / `Get_MMBlendTime`、动态播放速率曲线（经官方 MCP 实时读取）
- 本仓库 `<STUDIO>/engine-reference/unreal/gasp/troubleshooting.md` —— 5.8.4 源码核实的 `a.AnimNode.MotionMatching.*` 调试 CVar、故障卡片、术语表
- 本仓库 `<STUDIO>/engine-reference/unreal/gasp/learned-motion-matching.md` —— 把 PSD 蒸馏成网络（仅公开资料）
- `ue5-mcp` `references/blueprint-distillation.md` —— 编辑器在线时导出 Chooser 表 / AnimBP，并用 re-dump + diff 证明复刻一致

## Project 01 MCP execution

Project 01 builds four schemas named `PSS_Default`, `PSS_Idle`, `PSS_Stop`, and `PSS_Jump`, shares `PSN_Dense_All` across databases, and writes `ContinuingPoseCostBias`, `PoseSearchMode`, and semantic tags through the AnimLoco GASP core toolset. Trajectory channel weight is explicit `1.0`. Every database write is guarded and followed by synchronous index verification.
