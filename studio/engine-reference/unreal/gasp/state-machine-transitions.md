# GASP 实验状态机 — 完整转移条件表

> 来源：`SandboxCharacter_Mover_ABP` → `AnimGraph.AnimGraphNode_StateMachine_2`
> 提取方式：`BlueprintTools.find_nodes` + `get_node_infos`，经 `ProgrammaticToolset` 批量执行
> 引擎：UE 5.8 分支 @ `41cc5887dfbf`　提取日期：2026-08-16
>
> **置信度分级**（务必先读）：
> - **[事实]** 节点类型、字面常量、变量名 —— 逐个节点读出来的
> - **[推断]** 布尔运算的**嵌套结构**（哪个 AND 套哪个 OR）—— 工具返回的是扁平节点列表，
>   连线拓扑未逐条还原，多项运算的结合方式按语义合理性推定
> - **[未取得]** 每条转移的**源状态→目标状态** —— 见文末「取不到的部分」

---

## 0. 状态清单（9 个，[事实]）

从图路径读出，与二进制提取的 `E_ExperimentalStateMachineState` 枚举**完全吻合**：

| 节点 | 状态名 |
|---|---|
| `AnimStateNode_0` | Idle Loop |
| `AnimStateNode_1` | Transition to Idle |
| `AnimStateNode_2` | Transition to In Air |
| `AnimStateNode_3` | Transition to Locomotion |
| `AnimStateNode_4` | Locomotion Loop |
| `AnimStateNode_5` | Idle Break |
| `AnimStateNode_6` | Transition to Slide |
| `AnimStateNode_7` | Slide Loop |
| `AnimStateNode_8` | In Air Loop |

**三个 Loop（Idle / Locomotion / In Air）+ 三个 Transition to *（同名过渡态）+ Idle Break
+ Slide 一对。** 这就是 §5 要讲的「过渡态是一等状态」结构。

## 1. 枚举取值对照（解读下表的钥匙，[事实]）

```
E_MovementState : Moving=NewEnumerator0   Idle=NewEnumerator4
E_MovementMode  : OnGround=NewEnumerator4 InAir=NewEnumerator5
                  Sliding=NewEnumerator6  Traversing=NewEnumerator7
E_Stance        : Stand=NewEnumerator0    Crouch=NewEnumerator1
E_Gait          : Walk=0 Run=1 Sprint=2
```

> ⚠️ 枚举内部名是 `NewEnumeratorN`，**N 不等于显示顺序**（`E_MovementMode` 从 4 起跳，
> 因为早期删过值）。读条件时必须用这张对照表，不能按序号猜。

---

## 2. 转移条件全表（21 条）

### 2.1 单条件型 —— 状态/模式判定

| # | 条件 | 说明 |
|---|---|---|
| **0** | `MovementState == Moving` | [事实] |
| **16** | `MovementState == Moving` | [事实] 与 0 同条件，不同源/目标 |
| **1** | `MovementState == Idle` | [事实] |
| **17** | `MovementState == Idle` | [事实] 与 1 同条件 |
| **15** | `MovementMode == OnGround` | [事实] 落地 |
| **14** | `MovementMode == Sliding` | [事实] 进滑铲 |
| **6** | `CurrentStateTime > 3.0` | [事实] 纯计时，很可能是 Idle → Idle Break |

### 2.2 Notify 驱动型 —— 由动画通知翻转的布尔

| # | 条件 | 说明 |
|---|---|---|
| **10** | `NotifyTransition_ToLoop` | [事实] 过渡态动画播到位 → 进 Loop |
| **23** | `NotifyTransition_Re-Transition` | [事实] 要求重新过渡 |

> 这两个变量由 `BPI_SandboxCharacter_ABP::Set_NotifyTransition(ReTransition, ToLoop)`
> 写入——**动画资产里的 Notify 直接驱动状态机转移**，不是靠状态机自己算。
> 对应 `ue-gasp-data-contracts` 里那个反向接口。

### 2.3 有效性守卫

| # | 条件 | 说明 |
|---|---|---|
| **22** | `NOT NoValidAnim` 或 BlendStackInputs 相关 | [推断] 涉及 `GetNoValidAnim` + OR + `BreakSBlendStackInputs`。与 `SetBlendStackAnimFromChooser` 的 `NoValidAnim` 兜底呼应 |
| **18** | `IsAnimationAlmostComplete` AND `CurrentStateTime > x` | [事实]节点 / [推断]结合 |

### 2.4 状态变化检测型 —— 「上一帧 vs 本帧」

这一族是 GASP 状态机的主力，模式统一：**某个量与 `*_LastFrame` 不等 AND 已停留足够时间**。

| # | 条件 | 说明 |
|---|---|---|
| **4** | `Stance != Stance_LastFrame` AND `CurrentStateTime > x` | [事实]节点 |
| **27** | `MovementDirection != MovementDirection_LastFrame` AND `CurrentStateTime > x` | [事实]节点 |
| **29** | 同 27 | [事实] 同条件不同源/目标 |
| **19** | (`Stance` 变 OR `MovementDirection` 变 OR `Gait` 变) AND `CurrentStateTime > x` | [推断]三项 OR 的结合 |

> **`CurrentStateTime > x` 这个乘数几乎无处不在**——它是防抖闸门：
> 状态刚进去还没站稳就不允许再转出。这是整张表最一致的设计纪律。

### 2.5 转向/环绕型 —— 最复杂的一族

| # | 条件 | 关键常量 |
|---|---|---|
| **12** | (`CurrentStateTime > 0.5` AND `NOT Tags.Contains("Pivot")`) OR (`CurrentStateTime > x` AND `IsPivoting`) | **0.5** [推断]结合 |
| **20** | `CurrentStateTime > Select(IsPivoting ? 0.5 : 0.0)` AND `NOT Trj_IsCircling` AND `MovementMode_Recent == OnGround` | **0.5 / 0.0** [事实]常量 |
| **21** | `abs(Delta(Trj_FutureFacing, FutureFacingOnTransitionStart).Yaw) > 60` AND `NOT Trj_IsCircling` AND `… < 0.5` | **60 度 / 0.5** [事实]常量 |
| **25** | `abs(FutureFacingDelta - FutureFacingDelta_LastFrame) > 200` AND `CurrentStateTime > x` | **200** [事实] |
| **26** | `ShouldTurnInPlace` AND ((`Tags.Contains("Spin_L")` AND `FutureFacingDelta > 45`) OR (`Tags.Contains("Spin_R")` AND `FutureFacingDelta < -45`)) AND `GetCurveValue("Enable_TurnInPlaceSteering") < 0.1` | **±45 / 0.1** [事实]常量，[推断]结合 |
| **28** | `Trj_CirclingTime > x` AND `CurrentStateTime > 0.5` AND (`Tags.Contains("Start")` OR `Tags.Contains("Pivot")`) | **0.5** [事实] |

---

## 3. 提炼出的四条设计纪律

### ① `CurrentStateTime > x` 是防抖标配

21 条里至少 11 条带这个乘数。**任何「状态变了就转移」的条件都配了最小停留时间**，
否则状态机会在边界上高频抖动。自己搭状态机时这是第一个该抄的。

### ② `Tags.Contains(...)` —— 用当前动画的标签做转移条件

`Pivot` / `Spin_L` / `Spin_R` / `Start` 这些标签来自
`S_BlendStackInputs.Tags`（Chooser 输出的一部分）。

> **转移条件在问「我现在正在播的是哪一类动画」**，而不只是问游戏状态。
> 这是 Chooser 与状态机的耦合点：Chooser 选完动画顺带打标签，状态机读标签决定能不能走。

### ③ 曲线当门控：`GetCurveValue("Enable_TurnInPlaceSteering") < 0.1`

与 `ue-gasp-animgraph-warping` 里的 Warping Alpha 曲线同一手法——
**动画资产自带曲线，运行时当开关**。转移条件也吃这一套。

### ④ Notify 直接驱动转移

`NotifyTransition_ToLoop` / `_Re-Transition` 由动画 Notify 写入。
**过渡态动画播完自己宣布「我播完了」**，状态机不必猜时长。
这就是为什么需要 `BPI_SandboxCharacter_ABP` 那个反向接口。

---

## 4. 状态机形态：过渡态是一等状态

9 个状态里有 **4 个是过渡态**（Transition to Idle / Locomotion / In Air / Slide）。

传统做法是在两个 Loop 之间连一条带 Blend 的边；GASP 的做法是**把过渡本身做成一个状态**，
里面播专门的过渡动画（starts / stops / pivots），播完由 Notify 宣布进 Loop。

```
Idle Loop ──MovementState==Moving──▶ Transition to Locomotion ──NotifyTransition_ToLoop──▶ Locomotion Loop
```

（上面这条链是 [推断]——条件是事实，串联关系按语义推定，见 §5。）

**收益**：过渡动画能被 Motion Matching 正常选择与混合，而不是被 Blend 曲线糊过去。
**代价**：状态数翻倍，且需要 Notify 回传机制。

---

## 5. 取不到的部分（老实说）

### 源状态 → 目标状态映射：**未取得**

三条路都试过，都不通：

```
read_graph_dsl(State Controller)            → 空字符串（DSL 不覆盖 AnimGraph 类图）
find_nodes(State Controller, title="")      → 0 个节点（在 Transition 子图上却正常）
get_node_infos(AnimStateTransitionNode_N)   → 报错 'AnimStateTransitionNode' object
                                               has no attribute 'get_node_title'
ObjectTools.list_properties(同一节点)        → 只返回**设置**，不含状态链接
```

原因：状态连接存在 `UEdGraphPin` 里，不是 UPROPERTY，当前工具面够不到。

**补齐方式**：在编辑器里打开状态机图，人眼对照本表的 21 个编号抄一遍连线。
条件已经全部在这儿了，只差连线。

### `AnimStateTransitionNode` 的可配置项（反射可读，本次未逐条导出）

```
priorityOrder            多条同时为真时，数字小的优先
crossfadeDuration        交叉淡入时长
blendMode                EAlphaBlendOption（Linear/Cubic/…/Custom）
customBlendCurve         自定义混合曲线
blendProfileWrapper      逐骨骼混合配置
logicType                TLT_StandardBlend / TLT_Inertialization / TLT_Custom
bAutomaticRuleBasedOnSequencePlayerInState + automaticRuleTriggerTime
minTimeBeforeReentry     目标状态可被本转移重新进入的最小间隔（-1 = 无限制）
bAllowInertializationForSelfTransitions
bidirectional / bDisabled / bOnlyEvaluateWhenActive
syncGroupNameToRequireValidMarkersRule
```

**`priorityOrder` 值得单独注意**：本表里有多组同条件转移（0/16、1/17、27/29），
它们的区分很可能就在优先级与源状态上。要复刻手感必须把这些值也读出来
（`ObjectTools.get_properties` 逐条读即可，本次未做）。

### 布尔嵌套结构：**部分推断**

工具返回的是扁平节点列表，`ANDBoolean` / `ORBoolean` / `NOTBoolean` 的**连线关系未还原**。
上表中标 [推断] 的结合方式按语义合理性推定，**落地前应在编辑器里核对**。

---

## 附：复现命令

```
ProgrammaticToolset.execute_tool_script  →  脚本里循环：
    BlueprintTools.list_graphs(ABP)                     筛 .Transition 结尾
    BlueprintTools.find_nodes(graph, title="")          取节点
    BlueprintTools.get_node_infos(nodes)                取类型+引脚字面值
```

沙箱注意：返回的是 `_StrictDict`，**`.get(k, default)` 不支持默认值**，要用
`try: d[k] except` 或 `in` 判断。
