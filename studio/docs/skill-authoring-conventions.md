# Skill 撰写约定 / Skill Authoring Conventions

适用于 `<STUDIO>/skills/` 下所有技能文档。**新写的 skill 必须符合；`/skill-improve`
改造存量时按本文对齐。**

约定的来源与理由记在 §5 —— 这不是凭空定的格式，是从
[`mrSutivu/Unreal-Engine-5-C-Expert-Skills`](https://github.com/mrSutivu/Unreal-Engine-5-C-Expert-Skills)
（131 个 skill）和 [`Sophriel/Claude-Code-Skill-for-Unreal-Engine`](https://github.com/Sophriel/Claude-Code-Skill-for-Unreal-Engine)
里提炼、并按本 studio 的情况裁剪过的。

---

## 0. 自动调用与 description 预算 / Auto-invoke and the listing budget

本 studio 跑在**全 skill 自动调用模式**（`<STUDIO>/docs/ue-skill-map.md` §「How a knowledge
skill reaches the work」）：主会话和每个 agent 都靠 `description` 判断该不该加载某个 skill。
所以 `description` 是**检索入口**，不是简介：

- **不写 `disable-model-invocation: true`。** 写了，代理就看不到这条 skill 的描述，永远
  不会自动加载它。需要人把关的副作用放进 skill 正文的审批步骤（"May I write"、方案审批），
  而不是关掉自动调用。
- **≤ 320 字符，触发词打头。** 格式：一句话管什么 + `Triggers on <英文关键词>` +
  `中文触发：<关键词/分隔>` + 可选一句边界（`X → ue-y`）。DeepSeek Harness 把所有 skill 的
  描述塞进一个按上下文比例计算的清单预算（DSH 通过 `dsh-skill-filesystem` 加载清单；上游 `settings.json` 已移除，原
  `skillListingBudgetFraction`）；**超预算时它会静默丢掉最少用的那些 skill 的描述**，
  只剩名字——几乎不会再被自动选中。158 条 skill × 320 字符是这个预算的设计上限。
- **详细的适用条件写进正文 `## Activation`**（§2），不要堆在 description 里。
- 新 agent 的 `tools:` 必须含 `Skill`，否则它在任务中无法自己加载 skill。

`/studio-doctor autoinvoke` 机械检查以上四条（无 `disable-model-invocation`、每个 agent
有 `Skill`、单条 ≤ 320、清单总量在估算预算内）。

---

## 1. 骨架 Skeleton

```markdown
---
name: <kebab-case，与目录名一致>
description: >-
  <一句话说清管什么>。Triggers on <英文关键词>。中文触发：<中文关键词 / 分隔>。
  <可选：与相邻 skill 的边界一句话>
portability: universal | pipeline | studio    # 必填，见 §1b
metadata:                      # 可选，但涉及引擎 API 断言的必须有
  version: 1.0.0
  verified: <YYYY-MM-DD> — <核实依据，例如 "checked against UE 5.8.1 source @ <commit>">
  risk: safe | caution | offensive        # 见 §1a
  provenance: <owner>/<repo> — <来源与日期>   # 外部吸收的必填
  upstream-license: <SPDX or UNKNOWN>        # 外部吸收的必填
  engine: UNVERIFIED (upstream targets UE <ver>)   # 未对锁定引擎版本核实时必填
---

# <标题>

<两三句：这个 skill 解决什么问题，以及它跟隔壁 skill 的分界>

## Activation / 何时用             ← §2，必需
## <正文若干节>                     ← §3
## Verification Checklist / 核对清单 ← §4，必需，放在 Related 之前或文末
## Related / 相关
```

**双语规则**（沿用既定做法）：正文中英双语，frontmatter `description` 里带
`中文触发：` 关键词列表。纯 API 表格、代码、清单项可只用一种语言——别为了双语而
把清单写成两倍长。

## 1a. `risk:` 与出处三件套 —— 外部吸收的 skill 必填

机制取自 `sickn33/agentic-awesome-skills`（2007 条 skill 的目录，每条带 risk 分级 +
provenance）。**为什么值得抄**：库里 145 条 skill 里已有外部 vendor 进来的，
但没有任何字段能回答"这条哪来的、能不能全信、照它做会不会有副作用"。

| `risk` | 含义 | 例 |
|---|---|---|
| `safe` | 读、写文档、给建议。照做的最坏结果是"没用" | 绝大多数 `ue-*` 知识 skill、`studio-doctor` |
| `caution` | 会改代码/配置/构建产物，或其结论错了会**静默**产生错误代码 | 带 `engine: UNVERIFIED` 的任何 skill、改引擎源码的 `ue-engine-shader-modification` |
| `offensive` | 涉及攻击技术。**本 studio 原则上不收**，收则必须写明授权范围 | （当前为 0 条，见 `ue-anti-cheat-surface` §0 的拒收边界） |

出处三件套（`provenance` / `upstream-license` / `engine`）**只对外部吸收的 skill 强制**。
第一方写的 skill 不必填 —— 空缺本身就表示"这是我们自己写的"。

> ⚠️ `engine: UNVERIFIED` 不只是一个标签：**带这个标记的 skill 不得进入
> `code-pipeline.md` 的 Domain→Skill Loading Table**。Loading Table 是 senior 写代码前的
> 必读清单，放未核实内容进去等于把旧版本 API 当契约。核实通道见 `/learn-engine-api`。

当前状态可随时查：`bash <STUDIO>/skills/studio-doctor/gen-index.sh` 生成的
`<STUDIO>/docs/skills-index.json` 里有 `risk` / `provenance` / `engineVerified` 三个字段的全库汇总。

**存量不回填。** 145 条逐个补 `risk:` 是低价值的机械劳动；新 skill 与被改动的 skill
顺手补即可，`studio-doctor` 会持续报缺口。

---

## 1b. `portability:` —— 必填，且约束正文能写什么

本库服务**多个 UE5 工程**，不是本仓库私产。完整契约见
[`skill-portability.md`](skill-portability.md)；这里只放合入前必须知道的三条。

| tier | 含义 | 正文里不得出现 |
|---|---|---|
| `universal` | 任意 UE5 工程零配置可用（纯引擎知识） | 工作室文档树（`design/`、`production/`、`docs/architecture/`、`<STUDIO>/docs/`、`<STUDIO>/agents/`） |
| `pipeline` | 需要构建/引擎环境（UBT、`UnrealEditor-Cmd`、引擎源码根） | 工作室文档树 |
| `studio` | 需要本模板的文档树，随模板整体迁移 | —— |

**三层一律禁止**：具体工程名（如 `MyGame*`）、具体源码路径（`Source/<工程名>/`）、
本作类名当通用例子、绝对机器路径（`D:\UnrealEngine`）。改写成 token
（`<GAME_MODULE>` / `<SOURCE_ROOT>` / `<UPROJECT>` / `<EDITOR_TARGET>` / `<TEST_FILTER>` / `<ENGINE>`），
由 agent 运行时按 `skill-portability.md` §2 的阶梯解析。

**唯一例外**：`metadata:` 里的 provenance 记录（`verified:` / `provenance:` / 核实基准）
可以写真实版本与真实提交——那是**证据**（"我当时确实读了这个版本的这份源码"），
不是给下一个读者执行的**指令**。判据就是这条：**指令要 token，证据留原样。**
证据记**版本与提交**（`UE 5.8.1 source @ 41cc5887dfbf`），不记盘符：盘符只说明是哪台机器，
对下一个读者没有核对价值。

`universal` 需要工程上下文时用这段自足式写法，**不要**指名任何模板私有文件：

```markdown
Read the project context（工程自带的 `CLAUDE.md` / `AGENTS.md` 及其引用链；
没有就现场从 `<UPROJECT>` 与 `Source/*/*.Build.cs` 解析，不阻塞） to determine: <本技能需要的那几项>
```

> **这条约定推翻了 §5 的一个旧决定**：那里以"工程结构固定，每次重探是浪费"为由
> 否决过"现场探测 `*.uproject`"。前提已变——库要跨工程用，结构固定的假设只在本仓库成立。
> 现在的折中是：**只在需要工程事实的那一刻解析，不做无差别全量预探**。

`/studio-doctor` 的 §3b 把上面三条做成了可执行检查（缺标签 / 硬编码身份 / `universal` 越级依赖），
三条都是 FAIL 级——因为硬编码在别的工程**不会报错**，只会静默跑错构建目标或 glob 到空路径。

## 2. `## Activation / 何时用` —— 必需

frontmatter 的 `description` 负责**检索**（决定 skill 会不会被拉进来）；
这一节负责**判断**（拉进来之后，agent 判断该不该按它办）。两件事，不能互相替代。

写成条件句，不是主题词。给出**强度**：

```markdown
## Activation / 何时用

- **Mandatory** —— 新建任何 Actor / Component 时（不是"可以参考"，是必须过一遍）
- Trigger —— 看到 `Tick` 里在轮询状态变化
- Trigger —— 代码 review 发现每帧做距离判断

**不适用**：纯编辑器工具（无运行时 Tick）；已确认走 Mass Entity 的路径（见 `ue-mass-entity`）
```

- 至少 2 条触发条件、至少 1 条**不适用**。
- "不适用"是防误用的，比触发条件更值钱——尤其在相邻 skill 多的域
  （`ue-network-replication` vs `ue-networking-replication`、
  `ue-umg-ui` vs `ue-ui-umg-slate` 这类）。

---

## 3. 正文：规则要带后果 Rules carry consequences

**不要只给规则，给规则 + 违反后果。** 一条没有后果的规则读者会当建议跳过。

不好：

> - 所有 `UObject*` 成员要加 `UPROPERTY()`

好：

> - 所有 `UObject*` / `TObjectPtr<>` 成员必须在 `UPROPERTY()` 里。
>   **漏了 = GC 静默回收 → 下一帧空指针崩溃，且崩在与漏标处无关的调用栈上。**

### BAD / GOOD 成对代码块

**用于正确性关键、且错法很常见的点。不要求每节都有——按需。**
要求两段都是**可编译的真实代码**，不是伪代码，并且**只差要说明的那一点**。

````markdown
**BAD** —— 每帧扫描，1000 个 Actor 就是 1000 次距离计算：
```cpp
void ADoor::Tick(float DeltaTime)
{
    if (FVector::DistSquared(Player->GetActorLocation(), GetActorLocation()) < 10000.f)
        OpenDoor();
}
```

**GOOD** —— 交给物理系统在事件发生时通知，稳态 0 开销：
```cpp
void ADoor::BeginPlay()
{
    Super::BeginPlay();
    TriggerBox->OnComponentBeginOverlap.AddDynamic(this, &ADoor::OnPlayerEnter);
}
```
````

反模式**只描述不给代码**时，用现有的 `❌ / ✅` 行内标记即可，不必强凑成对代码块。

---

## 4. `## Verification Checklist` —— 必需

**这是本约定里最重要的一条。** 它把 skill 从"读物"变成"可核对项"：
实现收尾时逐条打勾，`/code-review` 和 `/dev-story` 也能直接引用。

规则：

1. **每条必须可判定真假。** "注意性能" ❌；"`Cast<T>()` 不在 `Tick`/循环里，已缓存到
   `BeginPlay`" ✅。
2. **每条必须能在代码或编辑器里查到。** 查不到的不是清单项，是愿望。
3. **只放这个 skill 独有的。** 通用 C++ 卫生规则属于 `ue-cpp-foundations`，别每个
   skill 抄一遍。
4. **5–10 条。** 超过 10 条说明 skill 该拆了；少于 5 条说明正文规则没提炼干净。
5. **涉及后截止 API 的条目，写明核实方式**（对 `<ENGINE>` 源码核实，
   见 `/learn-engine-api`）。

```markdown
## Verification Checklist

- [ ] 所有 `FGameplayAttributeData` 都用了 `ATTRIBUTE_ACCESSORS` 宏
- [ ] `DOREPLIFETIME_CONDITION_NOTIFY` 用的是 `REPNOTIFY_Always`
- [ ] `OnRep_` 函数体里调了 `GAMEPLAYATTRIBUTE_REPNOTIFY`
- [ ] 硬钳位在 `PreAttributeChange` 里（不是只在 UI 层钳）
- [ ] Damage 走 meta attribute，在 `PostGameplayEffectExecute` 结算并清零
- [ ] 引擎 API 签名已对 `<ENGINE>` 锁定版本源码核实
```

---

## 5. 来源与裁剪 Provenance

2026-08-09 对两个外部仓库做方法层比对后确立。实测数据：

| 结构特征 | mrSutivu (131) | 本 studio `ue-*` 回填前 (65) | 回填后 (68) |
|---|---|---|---|
| Verification Checklist | 123 | **0** | **68** |
| Activation / When to Use | 123 | 1 | **68** |
| BAD/GOOD 成对代码 | 82 | 4–7 | 按需（不强制全覆盖） |
| 规则附后果说明 | 118 | — | 行内，见 §3 |

回填共产出 **505 条**可核对清单项。审计命令见 §6。

### 回填时顺带发现的缺陷（记下来防再犯）

**32 个 skill 让 agent 去读 `.agents/ue-project-context.md` —— 该文件在本 studio 不存在。**
这批 skill 来自通用 UE skill 生态，那个路径是它们的约定；本 studio 的等价物是
`<STUDIO>/STUDIO.md` 及其引用链。已全部改指真实来源（`ue-project-context` 与
`ue-cpp-foundations` 两处保留提及，是有意的：前者是产出该文件的 skill，
后者明确写了"没有它就别去找"）。

**教训：vendor 外部 skill 时，先查它引用的路径在本 studio 是否存在。**
死链不报错，只是让 agent 白跑一次工具调用，还可能误判为"缺上下文"。

→ **已固化为 `/skill-hunt` 的 §5c 死链 / 外部约定审查（BLOCKING）**，
含实测过的分诊脚本与 (a) 外来约定 / (b) 尚未产出的项目产物 / (c) 引擎·外部·示意
三类判定规则。新吸收的 skill 必须过这道闸。

**采纳**：上表四项。
**裁剪掉的**：

- msutivu 的 `## Impact on Safety` 独立成节 → 本 studio 改为**规则行内带后果**（§3）。
  独立成节会让规则和后果分离两处，反而更容易漏读。
- Sophriel 的 "NEVER autonomously create new UCLASS/USTRUCT files，让用户从编辑器建"
  → **不采纳**。理由：UBT 只认 `Source/` 下的模块，手写建的 `.h/.cpp` 编译与编辑器可见性
  都正常（来源工程 `Source/` 的全部文件都是这样建的）。这条过度保守。
- Sophriel 的 Pre-Flight Discovery Protocol（每次先 `find *.uproject` 探目录结构）
  → **不采纳为 skill 约定**。本 studio 的结构由 `<STUDIO>/docs/directory-structure.md` 固定，
  每次重探是浪费。其"不猜"的内核已落到 `ue-cpp-foundations` 的写码策略里。

**已并入别处的**（不重复放进本约定）：

- Sophriel 的 helper 函数校验 / 不猜引擎 Getter 两条策略 → `ue-cpp-foundations`
- Sophriel 的 Pre-PR 自查 7 条 → `/code-review`

---

## 6. 检查现状 Auditing

```bash
cd "$DSH_UE_STUDIO_ROOT/skills"
# 缺 Verification Checklist 的
grep -L "## Verification Checklist" ue-*/SKILL.md
# 缺 Activation 的
grep -L "## Activation" ue-*/SKILL.md
# 缺 portability 标签的（§1b）
grep -L "^portability:" */SKILL.md
# 硬编码工程身份 / 机器路径（§1b 禁止清单）
grep -rlE 'ProjectZero|Hakoniwa|MyGame|[A-Z]:[\\/][\\/]?(UnrealEngine|Users)' . | grep -v studio-doctor   # MyGame = 你的工程名
```

新 skill 合入前四条命令都应无输出。可移植性三条已固化进 `/studio-doctor` §3b
（含 provenance 豁免的 2 行窗口判定），日常跑那个即可，不必手敲。

死链分诊（外部吸收的 skill 尤其要跑）见 `<STUDIO>/skills/skill-hunt/SKILL.md` §5c ——
那里有实测过的脚本和三类判定规则，不要在这里重复一份会漂移的副本。

---

## 7. 从一次实测沉淀 skill：样本量写在脸上 / Distilling a skill from one verified run

取自 `ueboxai/uebox` 的 `resources/skills/ue-skill-creator`（Apache-2.0，`dc7d643`，2026-10-21
并入；合并记录 `<STUDIO>/engine-reference/unreal/uebox-skills-merge.md`）。它和 §4 的
Verification Checklist 互补：清单管「写出来的每条能判真假」，这里管「这条 skill 见过什么」。

- **先完成用户的活，再提沉淀。** 值得沉淀的门槛：出现了非显然的步骤、决策条件、失败恢复或安全
  边界；结论来自真实文件、工具结果或验收而非猜测；去掉本次专属的名字、路径、资产名后仍有用。
  不满足就不打断用户。
- **负例只写这次真踩过的坑。** 一次成功的运行几乎都踩过几脚（槽位选错、名字没对上、工具返回 0
  个匹配）——那是唯一真实的负例来源。**不要为了看起来完整编一套没跑过的失败模式**：空白只是没帮上
  忙，编错的会让下一次照着走错，而读者分不出哪句验证过、哪句是编的。
- **写一节 `## Coverage`，两行：** `Verified` —— 这次真跑通的情况（会改变结论的条件：资产形态、
  材质类型、引擎版本）；`Not tried` —— 同一工作流里相邻但没碰到的情况。`Not tried` 不能空着，
  空着会被读成「都验过」。样本量靠**用**来涨：照着做完一个新情况，就把它从 Not tried 挪到 Verified。
- **改 skill 的门槛是「被证伪」，不是「我会写得不一样」**：它点名的工具不存在、某一步失败了、某个
  结论被真实工具结果推翻——这三种才动手，且一次只修这次证明的问题，不追加覆盖未来一切的绝对规则。
  照着 skill 干活却和它写的对不上时，**当场提出来**，别绕过去——绕过去的代价是下一个人再踩一遍。
- **不能沉淀的：** 密钥与个人数据、未验证的根因和工具能力、一个人的一次性偏好被写成强制规则、依赖
  当前日期或临时服务状态的结论、为凑完整复制的大段通用文档、暗示「加载了 skill 就等于获得删除/发布
  授权」的句子。

新写的 skill 不必立刻跑完整评测——没验过的写进 `Not tried`；触发错了改 `description`，触发对了但
执行不稳再改正文（`/skill-test`、`/skill-improve`）。
