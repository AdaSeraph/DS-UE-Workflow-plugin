---
name: ue-k2node-custom-nodes
description: Blueprint/C++ boundary and custom Blueprint nodes. Triggers on BlueprintCallable, BlueprintPure, BlueprintNativeEvent, meta specifiers, latent action, UBlueprintAsyncActionBase, K2Node, ExpandNode, wildcard pins, multiple exec outputs. 中文触发：蓝图与 C++ 互操作/暴露给蓝图/自定义蓝图节点/K2Node/动态引脚/蓝图异步节点。
user-invocable: true
metadata:
  upstream-license: MIT (Copyright (c) 2025 quodsoler, quodsoler/unreal-engine-skills) for references/quodsoler-5.8*/; MIT (Copyright (c) 2026 UnrealXu, UnrealXu/UnrealEngine5-Skills) for references/unrealxu-*/
  provenance: 'references/quodsoler-5.8-blueprint-cpp-interop/ from quodsoler/unreal-engine-skills 2.0.0 @ f3742d7; references/unrealxu-blueprint-workflow/ from UnrealXu/UnrealEngine5-Skills @ c21bb87, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md'
  version: 1.2.0
  verified: 2026-08-09 — API surface read from UE 5.8.1 engine source Source/Editor/BlueprintGraph/Classes/K2Node.h and EdGraph/EdGraphNode.h
  argument-hint: '[custom Blueprint node question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-k2node-custom-nodes/SKILL.md
---

> **DSH invocation:** `/ue-k2node-custom-nodes [custom Blueprint node question]`

# 自定义蓝图节点 / Custom Blueprint nodes (UK2Node)

绝大多数「给蓝图加个功能」的需求，答案是 **`UFUNCTION(BlueprintCallable)`**，不是 K2Node。
K2Node 的开发成本高一个数量级，且只在**编辑器模块**里活。

真正需要 K2Node 的只有一类：**节点的形状本身要随上下文变化**——
引脚类型跟着选中的类型/资产变、多个执行输出、通配符引脚、编译期展开成一串节点。
`Get Data Table Row`、`Switch on Enum`、`Spawn Actor from Class` 都属于这类。

Most "expose this to Blueprint" needs are a `BlueprintCallable` UFUNCTION. Reach for
`UK2Node` only when **the node's shape must change with context** — pins that follow a
selected type/asset, multiple exec outputs, wildcard pins, or compile-time expansion
into several nodes.

## Activation / 何时用

- Trigger —— 引脚需要随选中的类型 / 资产 / 枚举**动态变化**
- Trigger —— 需要多个执行输出引脚（成功/失败/未找到）
- Trigger —— 通配符引脚（接什么类型就变什么类型）
- Trigger —— 需要在编译期展开成一串节点，而不是单纯调一个函数
- Trigger —— Blueprint/C++ 边界：BlueprintCallable / Pure / NativeEvent / ImplementableEvent、latent 与 async action、meta 说明符（上游 quodsoler 2.0） → `references/quodsoler-5.8-blueprint-cpp-interop/overview.md`
- Trigger —— 蓝图功能实现流程：节点模式、快捷键速通、阶段契约 → `references/unrealxu-blueprint-workflow/overview.md`

**不适用（先考虑这些，成本低得多）**：
- 普通功能暴露 → `UFUNCTION(BlueprintCallable)`
- 异步操作要「等待并有多个完成分支」→ **`UBlueprintAsyncActionBase`**（不需要 K2Node，
  却能给出多个执行输出，是 90% 「异步节点」需求的正解）
- 只是想要个漂亮的节点名/分类 → `meta = (DisplayName, Keywords, CompactNodeTitle)`
- Trigger —— 蓝图侧说明符与 meta（`BlueprintPure`、`ExpandEnumAsExecs`、`AutoCreateRefTerm`、`WorldContext`、`DeterminesOutputType` …）是否存在、怎么组合 → `/ue-cpp-foundations` `../ue-cpp-foundations/references/benui-specifiers/ufunction.md`、`uparam.md`

编辑器扩展的其他形态 → `ue-editor-tools`；模块配置 → `ue-module-build-system`。

---

## 先选对路：三档成本

| 需求 | 用什么 | 成本 |
|---|---|---|
| 调用一个函数 | `UFUNCTION(BlueprintCallable)` | 极低 |
| 异步 + 多个完成分支（成功/失败/超时） | `UBlueprintAsyncActionBase` | 低 |
| 引脚形状随上下文变、编译期展开 | `UK2Node` | **高** |

**从上往下选，不要跳级。** 我见过的大多数 K2Node 实现，用 `UBlueprintAsyncActionBase`
就能解决，且不需要编辑器模块。

---

## K2Node 的四个必须覆写点

基类 `UK2Node`（`Source/Editor/BlueprintGraph/Classes/K2Node.h`），
它继承自 `UEdGraphNode`（`Runtime/Engine/Classes/EdGraph/EdGraphNode.h`）。

### 1. `AllocateDefaultPins()` — 节点长什么样

`UEdGraphNode::AllocateDefaultPins()`（`EdGraphNode.h:704`，虚函数默认空实现）。
在这里 `CreatePin()` 出所有引脚。执行引脚、输入、输出都在这里定。

引脚的**类别**（`PC_Exec` / `PC_Object` / `PC_Real`+`PC_Double` / `PC_Wildcard` …）
决定了它能连什么。参考引擎自己的实现比看文档快——
`Engine/Plugins/EnhancedInput/Source/InputBlueprintNodes/Private/K2Node_EnhancedInputAction.cpp`
是个结构清晰的活例子（它 `CreatePin` 出 exec、value、两个 double、一个 object 引脚）。

### 2. `ExpandNode(FKismetCompilerContext&, UEdGraph*)` — 编译成什么

`K2Node.h:295`。**这是 K2Node 的核心**：你的节点在编译期被替换成一串真实节点
（函数调用、临时变量、赋值、分支）。

关键动作：
- `CompilerContext.SpawnIntermediateNode<T>(this, SourceGraph)` 生成中间节点
- `Schema->TryCreateConnection(A, B)` 连线
- `CompilerContext.MovePinLinksToIntermediate(*FindPin(X), *TargetPin)` **把用户在你节点上
  连的线搬到中间节点上** —— 漏了这步就是"节点连了但没效果"
- 最后 `BreakAllNodeLinks()` 断开自己

### 3. `GetMenuActions(FBlueprintActionDatabaseRegistrar&)` — 怎么被搜到

`K2Node.h:399`，默认空实现 —— **不覆写节点就不会出现在右键菜单里**（最常见的
"我写了节点但找不到"）。用 `UBlueprintNodeSpawner::Create(GetClass())` 注册。

### 4. `GetMenuCategory()` / `GetNodeTitle()` / `GetTooltipText()` — 怎么显示

`GetNodeTitle(ENodeTitleType::Type)` 要按 title type 分支（列表里显示的和节点上显示的
可以不同）。**标题依赖动态状态时要缓存**，否则每帧重算会拖慢编辑器。

### 重构：`ReallocatePinsDuringReconstruction`

`K2Node.h:237` 说明：默认忽略旧引脚直接调 `AllocateDefaultPins()`。
**引脚形状依赖外部状态（选中的资产/类型）时必须处理这个** —— 否则重新编译/重开蓝图后
用户的连线会丢。

---

## 模块与打包

K2Node 是**编辑器专有**：

- 放在 Editor 类型模块里，依赖 `BlueprintGraph`、`KismetCompiler`、`UnrealEd`
- **绝不能被 Runtime 模块引用** —— Shipping 构建里 `BlueprintGraph` 不存在
- 节点在编译期展开成的是 Runtime 代码；节点类本身不进包

这是 `ue-module-build-system` 的标准 Editor/Runtime 分离问题，按那里的规则做。

---

## Verification Checklist

- [ ] **先确认 `UFUNCTION(BlueprintCallable)` 或 `UBlueprintAsyncActionBase` 真的不够** ——
      K2Node 成本高一个数量级，跳级是最常见的浪费
- [ ] 覆写了 `GetMenuActions()` 并用 `UBlueprintNodeSpawner` 注册 ——
      **漏了节点不会出现在右键菜单**
- [ ] `ExpandNode` 里用 `MovePinLinksToIntermediate` 把用户连线搬到中间节点上 ——
      漏了就是「连上了但没效果」
- [ ] `ExpandNode` 结尾 `BreakAllNodeLinks()` 断开自身
- [ ] 引脚形状依赖外部状态时，处理了 `ReallocatePinsDuringReconstruction` ——
      漏了重编译后用户连线丢失
- [ ] `GetNodeTitle` 按 `ENodeTitleType` 分支，动态标题有缓存（不缓存会拖慢编辑器）
- [ ] 节点类在 **Editor 模块**里，无任何 Runtime 模块引用它
- [ ] `Build.cs` 依赖含 `BlueprintGraph` / `KismetCompiler` / `UnrealEd`
- [ ] 实测过：新建蓝图放节点 → 连线 → 编译 → 重开蓝图 → 连线仍在
- [ ] API 已对 `<ENGINE>` 5.8 源码核实（`K2Node.h` / `EdGraphNode.h`）
- [ ] 用到 `references/quodsoler-5.8-blueprint-cpp-interop/`、`references/unrealxu-blueprint-workflow/` 里的引擎 API 前，已对项目锁定的引擎版本核实（上游自述已核实，本模板未复核：UNVERIFIED）
- [ ] 暴露给蓝图的 `meta=` 键都能在 benui 字典或引擎源码里找到（`<STUDIO>/tools/ue-specifiers/check_specifiers.py`）

## Related skills

- `ue-editor-tools` — 编辑器扩展的其他形态（Utility Widget、细节面板、Blutility）
- `ue-module-build-system` — Editor/Runtime 模块分离与 Build.cs
- `ue-cpp-foundations` — 反射宏与 `UFUNCTION` 元数据（先考虑的低成本路径）
- `ue-unlua` — 若目标是「让蓝图层更好写」，Lua 脚本层是另一条路（注意其 5.8 闸门）
