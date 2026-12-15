---
name: ue-uasset-forensics
description: 'Read .uasset binaries offline: Blueprint call graphs, component trees, struct members, dependencies, AnimNode knobs, serialized tooltips. Triggers on read uasset without the editor, inspect a blueprint offline, reverse-engineer an asset. 中文触发：离线解析 uasset/反推蓝图/批量分析资产/资产取证。'
user-invocable: true
metadata:
  version: 1.1.0
  provenance: 'references/blueprint-reader.md describes ibrews/ue5-mcp skills/blueprint-reader 0.4.0 @ 93c9df2, vendored in the template''s tools/blueprint-reader/, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md'
  upstream-license: MIT (Copyright (c) 2026 Alex Coulombe Presents, ibrews/ue5-mcp)
  verified: 2026-08-14 — 全部命令在 Windows Git Bash 下对 3130 个 .uasset 实测通过
  risk: safe
  argument-hint: '[uasset question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-uasset-forensics/SKILL.md
---

> **DSH invocation:** `/ue-uasset-forensics [uasset question]`

# uasset 离线取证

UE 把 FName 以长度前缀的 ANSI 串存在包里，**并且把 UPROPERTY 的 ToolTip 元数据
也序列化进了 `.uasset`**。用 `grep -a` 就能把 Name 表、Import 表和引擎原文注释全取出来。

适用于：MCP 没有资产 introspection 接口时、要批量分析上千个资产时、
或要确认某个说法是否有资产依据时。

## Activation / 何时用

- Trigger —— 连着的 MCP 服务器只暴露了有限的 toolset，没有资产读取能力
- Trigger —— 要在几十上百个资产上做统计或对比，逐个开编辑器不现实
- Trigger —— 要蒸馏一个第三方/官方示例工程的架构
- Trigger —— 想知道某个引擎节点到底有哪些属性，但不想开编辑器翻 Details 面板
- Trigger —— 要确认一个结论是「资产里写着的」还是「我推断的」
- Trigger —— 要蓝图的**连线与执行流**：手上有 blueprintue.com 链接、`Begin Object … End Object` 剪贴板文本或 `dump_blueprint_graph` 导出的 JSON → `references/blueprint-reader.md`（离线、免安装）

**不适用**：需要图的**连线拓扑**或**浮点数值**时——二进制 `.uasset` 里这两类取不到（见 §6 能力边界）。
那种情况改读图的**文本形式**（编辑器里复制节点，或 MCP 的图导出）→ `references/blueprint-reader.md`。也不适用于需要修改资产的场景，本篇纯只读。

## 1. 基础提取

```bash
# Name/Import 表
grep -aoE '[ -~]{4,}' <asset>.uasset | sort -u

# 模块依赖（告诉你这个资产用了哪些引擎子系统）
grep -aoE '/Script/[A-Za-z0-9_]+' <asset>.uasset | sort -u

# 资产依赖
grep -aoE '/Game/[A-Za-z0-9_/]+' <asset>.uasset | sort -u
```

> Windows Git Bash 下**没有 `strings` 命令**，`grep -aoE '[ -~]{4,}'` 是等价替代。

## 2. 蓝图结构反推

UE 的图节点引脚命名有固定模式，可以反推出调用图：

```bash
# 被调函数（CallFunc_<函数>_<引脚>）
grep -aoE 'CallFunc_[A-Za-z0-9_]+' <bp>.uasset \
  | sed -E 's/^CallFunc_//; s/_(ReturnValue|self_CastInput|ImplicitCast)$//' | sort -u

# 组件树
grep -aoE '[A-Za-z0-9_]+_GEN_VARIABLE' <bp>.uasset | sed 's/_GEN_VARIABLE//' | sort -u

# UserDefinedStruct 成员（成员_序号_GUID）
grep -aoE '[ -~]{3,}' <asset>.uasset \
  | grep -aoE '^[A-Za-z][A-Za-z0-9_ ]+_[0-9]+_[0-9A-F]{32}$' \
  | sed -E 's/_[0-9]+_[0-9A-F]{32}$//' | sort -u

# 输入绑定
grep -aoE 'InpActEvt_[A-Za-z0-9_]+' <bp>.uasset | sort -u
```

**枚举的显示名在尾部 `DisplayNameMap` 区**——用 `tail` 而不是 `head`，否则只看到 `NewEnumerator0/1/2`。

## 3. 最高价值的两条

```bash
# ① AnimNode 完整旋钮清单 —— 不开编辑器就知道每个动画节点有哪些属性
grep -aoE 'AnimNode_[A-Za-z]+:[A-Za-z]+' <abp>.uasset | sort -u

# ② 引擎原文注释与公式 —— UPROPERTY 的 ToolTip 被序列化进了资产
grep -aoE '[ -~]{35,}' <abp>.uasset | grep -iE '<关键词>'
```

第二条能取到的东西超出预期：引擎作者写的公式、阈值语义、
**以及 Epic 自己写的已知缺陷说明**。例如 GASP 的 warping 公式和
「orientation warping 在非直线运动时有问题，所以我们用曲线门控」这段自述，
都是这么取到的。

## 4. 发现未知子系统

按 `/Script/` 模块依赖给 Content 子目录聚类，**出现独有模块的目录就是自成体系的独立子系统**：

```bash
for d in <PROJECT>/Content/*/; do
  echo "== $d"
  for f in $(find "$d" -name "*.uasset" 2>/dev/null); do
    grep -aoE '/Script/[A-Za-z0-9_]+' "$f"
  done | sort -u | tr '\n' ' '; echo
done
```

实战价值：在 GASP 里用这条发现了一整套被忽略的程序化 locomotion 实现
（唯一依赖 `/Script/PBIK` 的目录），此前四轮人工浏览都没注意到。

## 5. 两条判别技巧

```bash
# 这个蓝图是「有逻辑」还是「纯参数实例」？
grep -aoE 'CallFunc_[A-Za-z0-9_]+' <bp>.uasset | wc -l
# 接近 0 → 它只改了默认值，去看它的 ParentClass

# 这个项目实际用了枚举的哪些档位？（而非引擎提供了哪些档位）
grep -aoE 'E<EnumName>[A-Za-z]*::[A-Za-z]+' <asset>.uasset | sort -u
# 枚举的 ::取值 形式只有被实际引用时才进 Name 表
```

第二条尤其有用：它区分「引擎能力」与「项目实际选择」，
这是读别人工程时最容易搞混的一件事。

## 6. 能力边界（必读，写结论前先看）

| | |
|---|---|
| **取得到** | 节点清单、属性名、函数名、变量名、结构体成员、枚举值、依赖图、引擎 ToolTip 原文 |
| **取不到** | 图的**连线拓扑**、**执行顺序**、**浮点数值**（混合时长/阈值/权重/采样点）、Chooser 的**行内容** |

### 6-0. 先问：编辑器能开吗？能开就别用本篇

**本篇是编辑器不可用时的退路，不是首选。** 若编辑器能启动且启用了 `EditorToolset`
（见 `ue-toolset-authoring`），`BlueprintTools.read_graph_dsl` 能把整张图读成
S-expression DSL —— **上表「取不到」那一列全部变成取得到**：

```
read_graph_dsl(graph) → 完整逻辑 + 连线语义 + 执行顺序 + 浮点常量
```

实测对比（同一个工程的同一份数据）：

```
本篇手法    →  知道 AnimBP 有个函数叫 IsStarting
read_graph_dsl → (fn IsStarting ()
                   (return (and (MovementAnalysis|IsMoving)
                                (>= (VectorLengthXY (|GetTrj_FutureVelocity))
                                    (+ (VectorLengthXY (...GetVelocity)) 100.0)))))
                 ← 连 100.0 这个阈值都拿到了
```

**选择判据**：

| 情况 | 用什么 |
|---|---|
| 编辑器可开 + 要精确逻辑/数值 | `read_graph_dsl`（`ue-toolset-authoring`） |
| 编辑器不可开（无引擎/无授权/CI 环境） | 本篇 |
| 要跨上千资产做统计、聚类、依赖分析 | 本篇（批量远快于逐个开图） |
| 要读引擎 tooltip 原文与缺陷说明 | 本篇（那些不在图里） |

两者互补：本篇擅长**广度与批量**，`read_graph_dsl` 擅长**单图的深度与精度**。

> ⚠️ `read_graph_dsl` 的输出偶有节点名解析不干净的情况（实测见过一个变量 getter
> 被渲染成 `(ToolMenus|Get)`）。**拿它当高保真参考，不是当逐字真值**——
> 关键数值仍建议在编辑器里对一眼。

### 6a. 分不清「多参数函数」与「一个结构体参数被 split pin 展开」

**实战踩到的坑**：从 GASP 的 `.uasset` 提取出一个蓝图事件覆写节点，Name 表里看到
`StartState` `TimeStep` 两个字段名，据此写成「`Evaluate(StartState, TimeStep)` 两个参数」。
后来对 UE 5.8 引擎源码核实，真实签名是：

```cpp
FTransitionEvalResult Evaluate(const FSimulationTickParams& Params) const;
// FSimulationTickParams { ... FMoverTickStartData StartState; FMoverTimeStep TimeStep; ... }
```

**只有一个参数**，`StartState`/`TimeStep` 是那个参数结构体的**字段**。蓝图对结构体参数
做「Split Struct Pin」后，图节点上显示的字段名跟「函数本来就有这么多个参数」在
Name 表里留下的痕迹**完全一样**——两种情况都只留下字段名，不留下「这是第几个参数」
「参数总共几个」这类元信息。

**推论**：涉及函数签名的结论，必须验证时明确标注「参数个数未从二进制确认，
仅确认了字段名存在」，或者干脆去读引擎源码核实。**不要在没有源码印证时断言参数个数。**
对照组：同一份数据在另一个函数上（`GenerateMove`）就是真·离散参数——
两种约定在同一个插件里并存，无法只靠资产提取区分该函数属于哪一种。

所以这套手法适合**搭架构、建契约、知道有哪些旋钮**；
**不适合复刻手感**——手感全在取不到的那些浮点数里。

> **写结论时必须区分「从二进制直接提取的事实」与「基于数据流的推断」。**
> 两者混在一起的报告会让后续所有决策都建立在不可靠的地基上。

## 7. 可复用脚本骨架

```bash
#!/bin/bash
# bpdump.sh <blueprint.uasset> — 还原蓝图表面
F="$1"; S=$(grep -aoE '[ -~]{4,}' "$F" | sort -u)
echo "### COMPONENTS";  echo "$S" | grep -oE '^[A-Za-z0-9_]+_GEN_VARIABLE$' | sed 's/_GEN_VARIABLE//'
echo "### CALLED";      echo "$S" | grep -oE '^CallFunc_[A-Za-z0-9_]+$' \
                          | sed -E 's/^CallFunc_//; s/_(ReturnValue|self_CastInput|ImplicitCast)$//' | sort -u
echo "### INPUTS";      echo "$S" | grep -oE '^InpActEvt_[A-Za-z0-9_]+$' | sort -u
echo "### MEMBERS";     echo "$S" | grep -oE '^[A-Za-z][A-Za-z0-9_ ]+_[0-9]+_[0-9A-F]{32}$' \
                          | sed -E 's/_[0-9]+_[0-9A-F]{32}$//' | sort -u
```

## Verification Checklist

- [ ] 报告里区分了「提取事实」与「推断」，推断处有标注
- [ ] 涉及浮点数值的结论**没有**声称来自资产提取（那取不到）
- [ ] 涉及图连线顺序的结论标了推断，或引用了 ToolTip 里的显式顺序陈述
- [ ] 枚举取值用了 tail 而非 head（否则只拿到 `NewEnumerator*`）
- [ ] 批量分析前先跑过 §4 的模块聚类，确认没有遗漏独立子系统
- [ ] 用的是 `grep -aoE '[ -~]{4,}'` 而不是 `strings`（Git Bash 下后者不存在）
- [ ] 连线结论来自 Blueprint Reader 输出里的节点 ID 与引脚，而不是从二进制字符串推断（`references/blueprint-reader.md`）

## Related / 相关

- `ue-gasp-data-contracts` / `ue-gasp-mover-pipeline` / `ue-gasp-motion-matching-data` /
  `ue-gasp-animgraph-warping` —— 用本手法从 Game Animation Sample 提取出的结论
- `ue5-mcp` —— MCP 通道的能力边界与陷阱（本篇是它够不着时的替代路径）
- `ue-mcp-skill-sync` —— 把提取出的知识推回编辑器
