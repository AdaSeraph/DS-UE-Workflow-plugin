---
name: ue-gasp-rebuild
description: 'Build order for GASP-style locomotion (Motion Matching + Mover): six stages, each with a runnable check. Triggers on rebuild GASP, motion matching from scratch, build a Mover character, where do I start. 中文触发：复刻 GASP/从零搭 MotionMatching/locomotion 施工顺序/从哪开始做。'
user-invocable: true
metadata:
  version: 1.2.0
  verified: 2026-08-14 — 顺序与验证点基于 Epic Game Animation Sample 的实际资产依赖关系推导；所涉引擎 API 已对 UE 5.8 源码核实（详见各 ue-gasp-* skill 的 verified 字段）
  risk: caution
  argument-hint: '[GASP rebuild step question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-gasp-rebuild/SKILL.md
---

> **DSH invocation:** `/ue-gasp-rebuild [GASP rebuild step question]`

# GASP 复刻施工顺序

`ue-gasp-*` 四篇讲的是**为什么这么设计**。本篇讲**按什么顺序做、每步做完怎么确认没做错**。

前提：你已经有一套自己的动画资产（至少 idle / walk / run 的 loops、starts、stops、pivots）。
没有动画资产时 MM 的前提不成立，见 §0 的选型判据。

> **如果你打算直接搬 Epic Game Animation Sample 的现成资产**（而不是自己建数据层），
> 那是另一件事，走 `ue-gasp-asset-migration`：依赖闭包、包路径纪律、无头验收闸门。
> 搬完之后再回本篇的阶段 D–G 做接入与扩展。

> **资产不是 Manny/Quinn，或者骨架不是人形**（四足、多足、机械）：先跑本仓库的资产接收 `<STUDIO>/tools/anim-build/intake/`（骨架画像 + 动画分类 + 缺口表），再按本仓库 `<STUDIO>/engine-reference/unreal/anim-architecture-method.md` §2 选每层实现；本篇的阶段顺序只在选了 MM 时适用。

## Activation / 何时用

- **Mandatory** —— 开始动手复刻 GASP 式 locomotion 之前（顺序错了会让后面所有归因失效，见 §4）
- Trigger —— 读完 `ue-gasp-*` 系列但不知道从哪一步开始
- Trigger —— 做到一半卡住，想知道当前应该处于哪个阶段、下一个验证点是什么
- Trigger —— 要评估「我这套动画资产够不够做 MM」

**不适用**：只想改现有 GASP 工程的某个局部（直接查对应的 `ue-gasp-*` 篇）；
非人形/无动捕数据的角色（见 §0，那种情况应走程序化步态而非 MM）。

## 0. 开工前的三个判断

**① 我该用 MM 吗？**

```
有人形动捕数据 + 要精确手感         → Motion Matching
  └ 需要多人网络预测                → Mover 后端
  └ 单机 / 已有 CMC 代码资产         → CMC 后端（仍可用 MM）
非人形 / 多足 / 无动捕数据          → 程序化步态（ControlRig + PBIK），不是本篇范围
```

**② 我的动画资产够吗？** 最小可用集：

```
必需：Idle × 1+、Walk/Run Loops（前后左右各一或用镜像）、Starts、Stops
强烈建议：Pivots（转向）、TurnInPlace
可后补：Jumps、Lands、Crouch 全套、Sprint
注意：`Relaxed` 动画集（Slide / 任意朝向 Spins / 六向循环 + Switch / GaitTransitions）按 Mover 模型创作；用于 CMC 时需对齐入场速度、曲线与 Interrupt Mode。
```

覆盖不足的症状是 MM 靠外插硬凑，表现为动作僵硬、方向不对——**这不是调参能修的，是数据缺口**。

**③ 引擎 API 是否核实过？** 本篇涉及的 Mover / PoseSearch API 在版本间会变。
动手前跑一次核实（若本仓库维护了 engine-reference 快照，结果落在那里）：

```
/learn-engine-api learn <engine-path> Mover
/learn-engine-api learn <engine-path> PoseSearch
```

**跳过这步的后果**：按记忆写的签名在编译期或链接期才暴露，且 `MinimalAPI` 类的错误
表现为 LNK2019 链接错误而非编译错误，归因困难。

---

## 阶段 A — 数据契约（半天，纯结构性工作）

**做什么**：建 `ue-gasp-data-contracts` 里列的 10 个枚举、8 个结构体、2 个蓝图接口。

**顺序**：枚举 → 结构体 → 接口。反过来会因为类型不存在而反复返工。

**关键不要偷懒的两处**：
- `E_MovementDirection` 必须是 6 值（F/B/LL/LR/RL/RR），**不是 4 值也不是 L/R 两值**。
  步态相位编进方向枚举是后面 Chooser 能避开换脚穿模的前提。
- ABP 侧接口必须标 `bThreadSafe`。漏了在多线程动画更新下会崩或数据竞争。

**验证点 A**：编译通过，且能在一个空 Pawn 上实现 `BPI_..._Pawn` 四个函数返回默认值。
此时还没有任何行为，只验类型系统立住了。

**失败症状**：后续阶段频繁出现「找不到类型」「结构体成员对不上」→ 回来补这一层，不要在下游打补丁。

---

## 阶段 B — Mover 仿真层（先只做 Walking 一个模式）

**做什么**：
1. Pawn 派生 `APawn`，装 Capsule + SkeletalMesh + `CharacterMoverComponent` + NavMover + MotionWarping
2. 实现 `IMoverInputProducerInterface::ProduceInput`
3. 建 `E_MovementMode` ↔ Mover `FName` 的翻译层
4. 只注册一个 Walking 模式（用引擎的 `DefaultModeNames::Walking` 或自建）
5. 配 `CommonLegacyMovementSettings`

**先不做**：Falling / Slide / 自定义 Transition。它们会引入状态切换，让「走不动」这类问题
多一个可能来源。

**验证点 B**：角色能用键盘走动，`GetSyncState()` / `GetLastInputCmd()` 在调试里能读到合理值。
**这一步就要确认动画层读的是 PostSim 查询函数，不是自己缓存的 PreSim 值**——
后面加了网络才发现读错地方，改动面会大得多。

**失败症状**：
- 角色不动 → 检查 `ProduceInput` 里有没有真的调 `SetMoveInput`
- 输入有值但不移动 → 检查模式是否注册成功（`GetMovementModeName()` 返回什么）
- 走起来但方向不对 → `ControlRotation` 没设或 `OrientationIntent` 算错

**查**：`ue-gasp-mover-pipeline`

---

## 阶段 C — MM 数据层最小版（3 个库，单层 Chooser）

**做什么**：
1. 建 1 个 PoseSearch Schema（先用通用配置：Trajectory + Position + Velocity，骨骼 pelvis/foot_l/foot_r）
2. 切 3 个数据库：`Idles` / `Loops` / `Starts+Stops`
3. 建 1 张 Chooser 表，用 `EnumColumn(MovementState)` + `BoolColumn(IsStarting)` 选库
4. 建 1 个 Normalization Set，三个库共享

**先不做**：LOD 分档、20 张 schema 的精细拆分、`PoseSearchColumn`。
那些是优化，不是跑通的前提。日后按 `Dense -> Sparse -> Extreme_Sparse` 精简时，优先砍过渡库（`SpinTransition` / 轻重着地 / `FromTraversal`）和多余起步角度（由 `Orientation Warping` 补偿），保留核心 18 条循环。循环库建议采用 `Trajectory + Heading + 双 Phase 曲线采样`（当前值与 `0.033s` 前值，可省去 Pose 通道）防换腿滑步。

> ⚠️ **选择 MCP 通道前先区分两套工具链**：
> - 若仅启用引擎自带 `Experimental` Toolsets（`ObjectTools` / `BlueprintTools`），可读写列定义（绑定链、每行的区间值、`bWrapInput`），但原生无反射的 `resultsStructs` / `disabledRows` 无法直接增删结果行——需先在编辑器搭骨架或复制模板。
> - **使用 `AnimLoco` 插件（`AnimBuildChooserLibrary` + `AnimLocoChooserTools`）时，Chooser 表全自动可编程构建**：通过 `create_chooser_table` / `create_chooser_table_with_struct`、`add_float_range_column`、`add_enum_column`、`add_bool_column`、`add_chooser_row` 与 `build_or_update_chooser` 即可端到端创建并写入结果行、Fallback 与嵌套表，**无需手工打开编辑器 UI 搭表**。

**验证点 C**：Chooser 在不同游戏状态下返回不同的库（用 Chooser 编辑器的调试面板看）。
**此时还没接 AnimGraph，只验决策层。**

**失败症状**：
- 全表失配返回 null → 没设 `FallbackResult`
- 角度类列永远匹配不到 → 没开 `bWrapInput`
- 切库时姿势跳 → 三个库没共享同一个 Normalization Set

**查**：`ue-gasp-motion-matching-data`

---

## 阶段 D — AnimGraph 最小版（**关键：先不加任何 Warping**）

**做什么**：

```
PoseSearchHistoryCollector → MotionMatching → BlendStack → Output
```

轨迹来源接 `UMoverTrajectoryPredictor`（`Setup(MoverComponent)` 后它就是一个可用的
`IPoseSearchTrajectoryPredictorInterface` 实现，不需要自己写转换）。

**先不做**：OrientationWarping / StrideWarping / OffsetRootBone / Steering / FootPlacement / 分层。

**验证点 D（本篇最重要的一个）**：角色移动时 MM 选出的片段**语义正确**——
起步时播起步、停下时播停止、转向时播转向。**脚会滑，这是预期的，不要现在修。**

> ### 为什么必须在这里停一下
>
> Warping 会**掩盖 MM 选错片段的症状**：脚滑被 warp 修掉了，但选的片段是错的。
> 一旦先叠了 warping，后面所有「动作不对」的归因都不可靠——
> 你分不清是 MM 选错了还是 warping 参数不对。
>
> **这一步不通过，不要进入阶段 E。**

**失败症状**：
- MM 选出奇怪片段 → 轨迹输入错（空间/单位/采样），或数据库覆盖有洞
- 在两个片段间反复横跳 → 缺 `PoseSearchContinuingProperties` / `MMCostLimit` / `PoseReselectHistory`
- 完全不动或卡在一帧 → PoseHistory 没接上，或 Chooser 返回了 null

**查**：`ue-gasp-motion-matching-data`（选片段问题，用 **Pose Search Debugger `Channel Breakdown`** 查逐通道代价）、`ue-gasp-animgraph-warping`（节点问题，用 **Rewind Debugger** 追帧）

---

## 阶段 E — 逐层叠加修正（**一次只加一个，每加一个跑一遍诊断表**）

推荐顺序（每一步之后都回到 `ue-gasp-animgraph-warping` 的诊断表对一遍）：

```
E1. Inertialization + BlendProfile     → 修「切换 pop」
E2. OrientationWarping                 → 修「方向不匹配」
E3. StrideWarping                      → 修「速度不匹配 / 脚滑」
E4. OffsetRootBone                     → 修「网格体与胶囊体解耦」
E5. Steering                           → 修「转向生硬」
E6. FootPlacement / ControlRig         → 修「脚不贴地」
E7. 分层（LinkedAnimLayer）            → 上半身叠加
```

**顺序有硬约束**（来自引擎 tooltip，不是偏好）：
- OrientationWarping 必须在 OffsetRootBone 的空间里做 → E2 配置时要指向 E4 的节点
- Steering 只改根运动，由 OffsetRootBone 实际执行 → E5 依赖 E4 已就位
- IK 骨复制必须在所有程序化节点之前

**E2/E3 之后必做**：烘 Warping Alpha 曲线（见阶段 F），否则曲线运动段脚部会乱扭。
这是引擎已知缺陷，不是你配错了。

**查**：`ue-gasp-animgraph-warping`

---

## 阶段 F — 生产管线（AnimModifier 烘焙链）

**做什么**（有依赖顺序，反了会静默产出全零曲线）：

```
1. AM_FootSpeed_L/R          烘 FootSpeed 曲线      ┐
2. AM_FootSteps_Walk/Run     打脚步 Notify          ┤
3. AM_FootSteps_Modulation   读 1+2，算脚步音量      ┘
4. AM_BakePhaseCurveFromFootstepNotifies  读 2，烘相位曲线
5. AM_WarpingAlpha           烘 warping 门控曲线（回填给阶段 E2/E3）
```

**先查引擎有没有现成的**：`/Script/AnimationModifierLibrary` 里的 MotionExtractor /
CopyBones / Footstep 生成器能覆盖大部分需求——参考实现 18 个 modifier 里有 8 个只是
引擎 modifier 换一组参数。

**验证点 F**：批量跑完后随机抽查几个动画资产，确认曲线非全零、Notify 数量合理。
**modifier 必须幂等**（先 Remove 再重建），否则重复运行会叠加出重复 Notify。

**查**：`ue-gasp-animgraph-warping` §9

---

## 阶段 G — 扩展（跑通之后再做）

按需加，每项都是独立的：

```
Falling / Slide 等自定义 MovementMode + Transition   → ue-gasp-mover-pipeline
LOD 分档 + 20 张精细 Schema + NestedChooser           → ue-gasp-motion-matching-data
Traversal（trace → PoseSearchColumn 选 Montage → warp）→ ue-gasp-motion-matching-data §6
Active Ragdoll 4 步起身（Override Pose History + CHT_GetUpMontages / PSD_GetUp + 0.4 倍率/0.04s 恢复）→ ue-gasp-animgraph-warping §6b
多角色运行时重定向（ABP_GenericRetarget + RTG 资产）    → 见 GASP 蒸馏文档
网络化（transform smoothing / GetBaseAimRotation / force blend out）→ ue-gasp-multiplayer-replication
```

### G1. 非 locomotion 动画的接入判据（攻击 / 交互 / 受击 / 持械）

**第一个决定不是"怎么做"，是"接在哪一层"。** 接错层的症状是可预测的：
放进 MM 库的一次性动作会污染选片段代价；该走全身的却走了上半身 slot，
下半身就会继续跑步。

| 动画需求 | 接入方式 | 为什么 |
|---|---|---|
| 走/跑/冲刺/蹲行覆盖 | PoseSearch 数据库 + Chooser 行 | 是**持续**运动，每帧被选 |
| 移动中的轻攻击 | `UpperBody` slot + Layered Blend Per Bone | 腿的权威留给 MM |
| 重击 / 全身攻击 | 全身 slot 蒙太奇，常带根运动 | 动作拥有完整姿势与时序 |
| 冲刺/突进对位目标 | 根运动蒙太奇 + Motion Warping | gameplay 给 warp 目标，动画给authored 运动 |
| 持枪/持火把的常驻姿态 | Linked Additive Anim Layer | **不要**为每把武器建一套 MM 库 |
| 受击反馈 | 方向/强度 Chooser → 蒙太奇/叠加 | 一次性，按 gameplay 上下文选 |
| 双人处决 / 交互 | Chooser 或 PoseSearchColumn 辅助选蒙太奇 | 入场姿势与对位比持续运动更重要 |

**根运动蒙太奇期间必须处理 OffsetRootBone**（最容易漏的一条）：
蒙太奇拥有旋转/位移时，ORB 的修正会和它抢控制权 → 网格与 capsule 互相拉扯。
按当前 GASP 的 helper 函数**释放或锁定** ORB，退出时用惯性化/DeadBlending 回到 MM，
并确保 Pose History 有效——否则退出瞬间会选到一个不相干的姿势（pose pop）。
数学与节点顺序见 `ue-gasp-animgraph-warping` §4/§5。

**时序与伤害权威**：蒙太奇 section 表达 combo 分支；AnimNotifyState 定义
输入缓冲窗、取消窗、武器 trace 窗、无敌帧；点 notify 触发视听事件。
**伤害与权威留在 gameplay 侧（server/ability/component），AnimBP 只呈现状态与姿势。**
绑定蒙太奇结束/中断委托，不要每帧轮询 `Montage_IsActive`。

**新增动画资产检查表**（每条漏了都是静默失败）：

- [ ] 骨架与 retarget source 一致
- [ ] additive 类型与参考姿势是有意选的
- [ ] 需要的 curve 与 notify 在重定向/导入后仍在
- [ ] 蒙太奇的 slot 与 slot group 正确（上半身与全身别共用一个 group）
- [ ] 只有 gameplay 真的消费根运动时才开根运动
- [ ] PoseSearch 数据库条目的采样/排除区间与元数据合适
- [ ] Chooser 行互相可理解，且有 fallback
- [ ] 攻击退出从 idle / 起步 / 循环 / pivot / 蹲 / 落地 / traversal 边界都测过

---

## MCP 在这个流程里能做什么

**先跑 `list_toolsets` 看当前实际能力**——不同工程配置差异极大，不要照搬别处的结论。

### 默认配置（只有 `AgentSkillToolset`）

只能读写编辑器内的 AgentSkill 资产，即把本篇与 `ue-gasp-*` 的知识送进编辑器。
**A–G 每一步的实际操作都要手做。**

### 但这是配置限制，不是平台限制

UE 5.8 自带 28 个 toolset 插件（`Engine/Plugins/Experimental/Toolsets/`），
改 `.uproject` 启用即可获得施工能力；还可以用 Python 写自定义 toolset，
**纯蓝图项目也不必引入 C++**。详见 `ue-toolset-authoring`。

对本篇 A–G 的实际影响（实测：启用 7 个插件后 toolset 从 1 → 33）：

| 阶段 | 可用工具 |
|---|---|
| A 数据契约 | 蓝图接口用 `BlueprintTools`（create / add_function_graph / add_function_param）；枚举与结构体走 `AssetTools.duplicate` + `ObjectTools.set_properties` |
| B Mover | `BlueprintTools` 全覆盖：建 Pawn 蓝图、加组件、写 `ProduceInput` 图、`compile_blueprint` |
| C MM 数据层 | **引擎原生 Toolsets**：走 `duplicate` 模板 + `ObjectTools.set_properties`（仅列可读写）。**`AnimLoco` 插件**：通过 `AnimBuildChooserLibrary`（`CreateChooserTableWithStruct` / `AddChooserRow` / `Add*Column`）与 `AnimLocoChooserTools.build_or_update_chooser` + `AnimLocoPoseSearchTools`（含 `AddSchemaCurveChannel` / `ClearSchemaChannels`）**全自动构建**。 |
| D/E AnimGraph | 可达但**成本更高**：`read/write_graph_dsl` 对 AnimGraph 类图返回空，必须逐个 `create_node` + `connect_pins` + `set_pin_value`。读取分析无损失（`find_nodes` / `get_node_infos` 完整可用） |
| F 烘焙链 | AnimModifier 批跑未验证；`EditorToolset` 可辅助选资产/开编辑器 |
| 全程验证点 | `EditorAppToolset` 的 PIE 启停 + 截图 + CVar，`AutomationTestToolset` 跑测试 —— 阶段验证点可自动化 |

**`write_graph_dsl`** 是 K2 图（EventGraph / 函数图）的效率关键：整张图一段 DSL 生成并编译。
先 `get_graph_dsl_docs` 拿语法，再 `read_graph_dsl` 读现成图当范本。
**但它对 AnimGraph / 状态机 / Transition 图无效（返回空）**——那部分只能逐节点拼。

**实际影响**：阶段 A/B（数据契约、Mover Pawn 逻辑）几乎全是 K2 图 → DSL 高效自动化；
阶段 D/E（AnimGraph 搭建）→ 逐节点 API，写起来啰嗦但可行。
若时间有限，**优先自动化 A/B，D/E 手做**——那也正好契合阶段 D 需要人眼判断
「MM 选片段是否语义正确」的检查点。

> **结论**：启用 toolset 后，A/B/D/E 大部分可自动化；C 阶段走通用属性编辑路径；
> F 阶段待验证。但**顺序纪律依然成立**——尤其阶段 D 那个「先不加 Warping」检查点，
> 自动化只会让你更快地把错误顺序执行完，不会替你判断该不该继续。

调用约定：`describe_toolset` 返回的工具名带前缀，`call_tool` 要传去前缀短名。见 `ue5-mcp`。

---

## Verification Checklist

- [ ] 开工前确认过动画资产覆盖了实际会用到的速度/方向域，不是靠 MM 外插
- [ ] 引擎 API 已对本机源码核实（Mover / PoseSearch 至少各跑一次 `/learn-engine-api`）
- [ ] 阶段 A 的 `E_MovementDirection` 是 6 值且编码了步态相位，ABP 接口标了 `bThreadSafe`
- [ ] 阶段 B 只注册了一个模式就先验证，没有一次性把所有模式都建完
- [ ] 阶段 B 确认了动画层读 `GetSyncState()` / `GetLastInputCmd()`，不是自己缓存的 PreSim 值
- [ ] 阶段 C 的多个数据库共享同一个 Normalization Set，Chooser 设了 `FallbackResult`
- [ ] **阶段 D 在未加任何 Warping 的状态下验证过 MM 选片段语义正确**（本清单最关键一条）
- [ ] 阶段 E 每加一层修正都跑了一遍诊断表，不是一次性全加完
- [ ] 阶段 E 的节点顺序满足三条硬约束（Orientation 在 OffsetRootBone 空间内 / Steering 依赖 OffsetRootBone / IK 骨复制最先）
- [ ] 阶段 F 的 AnimModifier 按依赖顺序执行且每个都幂等
- [ ] 清楚 MCP 只能送知识、不能建资产，没有等着 MCP 自动完成施工

## Related / 相关

- 本仓库 `<STUDIO>/engine-reference/unreal/gasp/asset-dump-5.8.md` —— 阶段 C 的参照：GASP 实际的 Chooser / Schema 配置（无头导出）
- 本仓库 `<STUDIO>/engine-reference/unreal/gasp/als-gasp-mapping.md` —— 从 ALS 项目迁来时哪些保留
- `ue-gasp-data-contracts` —— 阶段 A 的完整定义
- `ue-gasp-mover-pipeline` —— 阶段 B 的契约与分层判据
- `ue-gasp-motion-matching-data` —— 阶段 C 的 Schema 与 Chooser 设计
- `ue-gasp-animgraph-warping` —— 阶段 D/E/F 的节点、公式、诊断表
- `ue-gasp-multiplayer-replication` —— 阶段 G 的网络化
- `ue-gasp-asset-migration` —— 不自己建、直接搬 Epic sample 的动画栈（闭包 + 验收）
- `ue-uasset-forensics` —— 想从现成工程里挖参考实现时
- `ue-mcp-skill-sync` —— 把本篇推进编辑器
- `ue5-mcp` —— MCP 能力边界与陷阱
- `/learn-engine-api` —— §0 第三条的核实入口

## AnimLoco MCP execution

For GASP distillation workstreams, use the AnimLoco toolsets through the task's assigned isolated MCP port `<PORT>` in `8011..8029` (passed via `-ModelContextProtocolPort=<PORT>`, **never** default port `8000`). Keep generated assets under `/Game/_AnimBuild/`, run mutating calls with `dry_run=True` first, and use `<STUDIO>/tools/anim-build/safe_ubt_build.py` for the module-only `AnimBuildRuntime` and `AnimBuildEditor` build (`--modules AnimBuildRuntime AnimBuildEditor`). The AnimLoco tool contract is documented in `../ue5-mcp/references/animloco-gasp-tools.md`.
