---
name: ue-mcp-skill-sync
description: Sync local studio skills into the UE editor as AgentSkill assets and back, and author Agent Skills (UAsset or Python @agent_skill). Triggers on AgentSkillToolset, CreateSkill, UpdateSkill, push skills into UE, write an Agent Skill. 中文触发：把 skill 推进编辑器/AgentSkill 资产/skill 同步/写编辑器内 skill。
user-invocable: true
metadata:
  version: 1.1.0
  provenance: '§8 + references/agent-skill-authoring.md from EpicGames/unreal-engine-skills-for-claude-code-plugin 3.1.1 @ a6aa73a (skills/unreal-skill), merged 2026-10-20 — record: docs/engine-reference/unreal/epic-ue-skills-plugin.md'
  upstream-license: MIT (Copyright (c) 2026 Epic Games, Inc.)
  verified: 2026-08-14 — 对 Epic 官方 ModelContextProtocol 插件（UE 5.8 起随引擎发布）实测通过，5 条 skill 创建并回读成功
  risk: caution
  argument-hint: '[push | pull]'
  allowed-tools: Read, Glob, Grep, Bash
  model: sonnet
  portability: pipeline
  source-format: claude-code-skill
  source-path: .claude/skills/ue-mcp-skill-sync/SKILL.md
---

> **DSH invocation:** `/ue-mcp-skill-sync [push | pull]`

# 本地 skill ↔ 编辑器 AgentSkill 同步

`<STUDIO>/skills/` 里的知识只有 DeepSeek Harness 侧能用。UE 编辑器内的 agent
（Epic 的 ModelContextProtocol 插件提供）读的是**工程里的 AgentSkill 资产**。
本篇把两边打通，并保证换一个工程后同样能跑。

**这是把 `<STUDIO>/` 整包移植到新工程后，恢复编辑器内能力的那一步。**

## Activation / 何时用

- Trigger —— 刚把 `<STUDIO>/` 移植到一个新的 UE 工程，要让编辑器内 agent 也具备同样知识
- Trigger —— 本地写了/改了 skill，要同步进编辑器
- Trigger —— 想知道当前编辑器里已经有哪些 AgentSkill
- Trigger —— 用户说「MCP 写回」「推进编辑器」
- Trigger —— 要从零写、修改或评审一条编辑器内 Agent Skill（UAsset 或插件里的 Python 类，§8）

**不适用**：MCP 未连接、或连着的服务器没有 AgentSkill 类 toolset 时——
先跑 §1 探明，探不到就明说并停，不要臆造工具名。
也不适用于**要让 MCP 具备建资产能力**的场景——那是启用/编写 toolset 的事，见
`ue-toolset-authoring`；本篇只管把知识推进编辑器。
**运行时使用**编辑器里已有的 Agent Skill（`ListSkills` → `GetSkills` → 照做）见 `ue5-mcp` §0.4；
编辑 DeepSeek Harness 自己的 `<STUDIO>/skills/` 也不是本篇的事（本篇只在 §5 拉回时补本地格式）。

## 0. 前置：本操作会在工程里新建 `.uasset`

**写入前必须取得用户明确许可**（工具本身的说明也这么要求）。
说清楚：会在 `/Game/Skills/` 下建几个资产、名字是什么。

## 1. 先探明 MCP 表面，不要假设工具名

不同 MCP 服务器包装方式不同，**工具名不可假设**。固定三步：

```
list_toolsets                      → 看有哪些 toolset
describe_toolset(<name>)           → 拿到工具名与 inputSchema
call_tool(toolset_name, tool_name, arguments)
```

**已知坑**：`describe_toolset` 返回的工具名带 toolset 前缀
（如 `ToolsetRegistry.AgentSkillToolset.ListSkills`），
但 `call_tool` 的 `tool_name` 要传**去掉前缀的短名**（`ListSkills`）。
传全名会得到 `Unknown tool <全名>`。

Epic 官方插件的 AgentSkill toolset 提供四个工具：

```
ListSkills()                                            -> { path: description }
GetSkills(skillPaths[])                                 -> { path: { instructions } }
CreateSkill(folderPath, assetName, description, details{instructions}) -> 新建类路径
UpdateSkill(skillPath, description, details{instructions})            -> bool
```

## 2. 同步流程（幂等）

```
1. ListSkills()                          读当前编辑器里已有的
2. 对每条要同步的本地 skill：
     已存在 → UpdateSkill(skillPath = "/Game/Skills/<Name>.<Name>_C", ...)
     不存在 → CreateSkill(folderPath = "/Game/Skills/", assetName = "<Name>", ...)
3. ListSkills() 回读验证         ← 必做，见 §4
4. 提醒用户在编辑器里 Save All   ← 必做，见 §3
```

`skillPath` 要带 **`_C` 后缀**（蓝图生成类路径），`folderPath` 不带。

### 内容取舍

编辑器内 agent 的上下文比 DeepSeek Harness 侧紧张，且 AgentSkill 只有一个
`instructions` 纯文本字段——没有分节、没有 frontmatter、没有附件。所以：

- 只搬**结论与规则**，不搬本地 skill 的 frontmatter、Activation 节、Related 节
- 用纯 ASCII 排版（表格用空格对齐，不用复杂 Markdown）
- 单条控制在 ~4KB 以内；超了就按主题拆成多条
- 保留「为什么」和「违反的后果」——那是规则能被正确应用的前提
- **Agnostic**（Epic 原则）：剥掉 agent 名、斜杠命令、工作室路由、模型名——编辑器内 agent
  不知道这些，留着只会让它去找不存在的东西
- **Novel / Durable**（Epic 原则）：只搬工具探不到的知识；工具名与属性名只在它本身就是
  陷阱时保留（如「`tool_name` 传去前缀短名」），其余写成「先探明工具」
- `description` 一两句，说清**管什么、何时用**——编辑器内 agent 只凭它决定要不要 `GetSkills`

六条原则全文见 `references/agent-skill-authoring.md`。

## 3. 硬限制：MCP 存不了盘

**AgentSkillToolset 没有 Save 接口。** 创建出来的资产**只在内存里**，
`Content/Skills/` 在磁盘上还不存在。编辑器此时崩溃或不保存关闭，全部丢失。

→ 同步完必须明确告诉用户：**在编辑器里 Save All（Ctrl+Shift+S）**。

这不是可选的收尾提示，是防数据丢失的必要步骤。

**例外：工程启用了 `EditorToolset`（或 `AllToolsets`）时**，`AssetTools.save_assets([...])`
能从 MCP 存盘——在蓝图资产上实测过（`ue-toolset-authoring` §2b），**AgentSkill 资产上尚未实测**，
所以存完照样回读确认 `.uasset` 落了盘；没确认就仍按上面提醒 Save All。存盘同样是写文件，
沿用 §0 的许可。若想彻底绕开 `.uasset` 与存盘问题，见 §8 的 Python 类路径。

## 4. 必须回读验证

MCP 调用返回成功不等于写入生效（UE 有多处静默失败边）。
`CreateSkill` 返回类路径、`UpdateSkill` 返回 bool，但都要再跑一次
`ListSkills()`（必要时 `GetSkills()`）确认描述与内容真的落库。

## 5. 反向：从编辑器拉回本地

```
ListSkills() → 挑出要拉的 → GetSkills([paths]) → 写成 "$DSH_UE_STUDIO_ROOT/skills/"<name>/SKILL.md
```

写回本地时**必须补齐本地格式**：frontmatter（`name` / `description` / `portability` /
`metadata`）、`## Activation`、`## Verification Checklist`、`## Related`。
格式约定见 `<STUDIO>/docs/skill-authoring-conventions.md`，
可移植性分级见 `<STUDIO>/docs/skill-portability.md`。

## 6. 移植到新工程的完整步骤

### 只搬 `<STUDIO>/`，**不要**搬 `Content/Skills/`

```
源（唯一真相）              生成物（不搬）
"$DSH_UE_STUDIO_ROOT/skills/*/SKILL.md"   →  Content/Skills/*.uasset
"$DSH_UE_STUDIO_ROOT/skills/ue-mcp-skill-sync/sync-manifest.txt"
```

`Content/Skills/` 里的 `.uasset` 是**本 skill 的输出**，不是输入。三条理由：

1. **会漂移**。`.uasset` 是某一时刻的快照，本地 SKILL.md 改了它不会跟着变。
   搬过去等于把过期副本带进新工程，而新工程又从 `<STUDIO>/` 重新生成一份——
   两份内容不一致，且没有任何机制提示你哪份是新的。
2. **内容要裁剪**。编辑器内 AgentSkill 只有一个纯文本 `instructions` 字段，
   本地 SKILL.md 的 frontmatter / Activation / Related 都要按 §2 剪掉。
   直接拷贝 `.uasset` 等于跳过这一步。
3. **是引擎版本相关的二进制**。跨引擎版本拷贝 `.uasset` 有兼容风险，
   而重新生成没有——`CreateSkill` 由当前编辑器自己写盘。

**正确姿势：`<STUDIO>/` 是源，`Content/Skills/` 每个工程各自生成一份。**

### 复制清单 —— `<STUDIO>/` 不是全部

**DSH MCP 配置在宿主侧（`cordis.patch.yml` / DSH Settings），不在 `<STUDIO>/` 里。** 只搬 `<STUDIO>/` 不会自动启用 MCP 连接，
这是实测确认过的头号失败点。

| 最小可用（只要引擎知识 + MCP 同步能力） | |
|---|---|
| `<STUDIO>/` | skill 库本体 |
| DSH MCP 配置 | **必须**——启用 `cordis.patch.yml` 中预声明的 HTTP 行，或用 `setup-mcp.sh dsh-config` 生成本地 stdio 配置 |

| 完整（另含核实记录与长文档） | 不带的后果 |
|---|---|
| `<STUDIO>/engine-reference/` | 引擎源码核实记录丢失，新工程要重跑 `/learn-engine-api`（换机器/换引擎版本时**本来就该重跑**） |
| 领域长文档（若有） | 只剩 skill 里的浓缩结论，长文深度材料没了 |
| `.gitignore` | 新工程可能重新提交 `engine-path.local` 之类的本机文件 |

**分级决定了搬过去还剩多少能力**（见 `<STUDIO>/docs/skill-portability.md`）：

```
universal  只依赖 <PROJECT> / <UPROJECT> / Config/*.ini / Source/**/*.Build.cs
           → 只搬 "$DSH_UE_STUDIO_ROOT/" 即完全可用
pipeline   还需要引擎源码路径 / 运行中的编辑器 / MCP 端点
           → 使用 "$DSH_UE_STUDIO_ROOT/" + DSH MCP 配置（`cordis.patch.yml` / `dsh-config`），并在新工程现场解析引擎路径
studio     依赖工作室文档树（design/ production/ docs/）
           → 那些不在 "$DSH_UE_STUDIO_ROOT/" 里，只搬 "$DSH_UE_STUDIO_ROOT/" 会降级
```

> ⚠️ Windows 文件系统大小写不敏感：`docs/` 与 `Docs/` 是**同一个目录**。
> 跨平台迁移时注意统一大小写，否则 Linux/macOS 上会分裂成两个目录。

### 步骤

```
1. 在目标工程配置 DSH MCP 连接（启用预声明 HTTP 行或运行 `setup-mcp.sh dsh-config`）
2. 清理工程自己的 `production/` 工作区笔记（DSH 无内置 `agent-memory/` 目录）
3. 删掉 "$DSH_UE_STUDIO_ROOT/engine-reference/unreal/engine-path.local"（若带了 docs/）——那是本机路径，
   新机器上应由 /learn-engine-api doctor 重新生成
4. 确认新工程启用了 MCP 插件（.uproject 的 Plugins 里有 ModelContextProtocol），
   且编辑器正在运行、MCP 端点可达（DSH MCP 配置指向的地址）——首次配置的完整步骤
   （插件、自启、生成 DSH MCP 配置、proxy）见 `"$DSH_UE_STUDIO_ROOT/skills/ue5-mcp/references/epic-server-setup.md"`
5. 在新工程里调用本 skill → 走 §1 探明 → §2 同步 → §3 提醒存盘
6. 跑 "$DSH_UE_STUDIO_ROOT/skills/studio-doctor/gen-index.sh" 重建 skills-index.json
```

第 4 步是最常见的失败点，三个前提**都要现场确认**，不能假设：
DSH MCP 服务已启用且端点正确、`ModelContextProtocol` 插件已启用、编辑器正在运行。
任一不满足时 `list_toolsets` 会直接失败——**明说并停，不要继续臆造工具名**。

## 7. 默认同步清单

见同目录 `sync-manifest.txt`。每行一个本地 skill 目录名，`#` 开头为注释。
用户没指定时以它为准；用户指定了就以用户的为准。

## 8. 撰写编辑器内 Agent Skill（Epic 官方做法）

§1–§7 是**同步**——源头在 `<STUDIO>/skills/`。有些知识从一开始就只属于编辑器侧（工程的
命名约定、资产目录、某个多步流程的标准顺序），这时直接**撰写** Agent Skill。来源是
Epic 的 `unreal-skill`，全文见 `references/agent-skill-authoring.md`。

**动笔前两问**：`ListSkills` → `GetSkills` 看是否已有（有就指给用户，不另建）；
再按它住在哪选路径：

| 路径 | 适合 | 怎么建 | 存盘 |
|---|---|---|---|
| **UAsset** | 工程专属、不属于任何插件 | `CreateSkill(FolderPath, AssetName, Description, Details{Instructions})`；改用 `UpdateSkill(SkillPath=…_C, …)` | 内存资产，见 §3 |
| **Python 类** | 属于某个代码插件，要随插件进版本库 | 插件 Python 包的 `skills/` 子目录里写 `@agent_skill` 装饰、继承 `unreal.AgentSkill` 的类：docstring = 描述，`instructions` 类属性 = 正文；在 `skills/__init__.py` 显式 import，`init_unreal.py` import `skills` 包 | 文本文件，git 可 diff，插件加载即注册；改完要按 references 里的命令重载 |

Python 类路径对本篇的同步场景也有价值：它让「源 → 编辑器」变成**文本文件进版本库**，
没有 §3 的存盘风险、没有 §6 的 `.uasset` 漂移。代价是需要一个编辑器插件
（可参照 `ue-toolset-authoring` §3b 的 editor-only 插件结构）。是否改走这条路由用户决定。

**两个字段**：`description` 在发现阶段就被读——一两句说清管什么、何时用；`instructions`
是正文，按 §2 的取舍原则写。写成「运行时会自己探明工具」，不要列死 toolset 清单。

**收尾**：`GetSkills` 回读，把描述和正文**连起来**按编辑器内 agent 的视角读一遍——只看描述能否
判断该不该激活？正文教的是不是工具教不了的东西？值不值它占的上下文？

## Verification Checklist

- [ ] 新建前查过 `ListSkills`，确认没有同功能的 Agent Skill（§8）
- [ ] 推进编辑器的正文剥掉了 agent 名、斜杠命令、工作室路由与模型名（§2）
- [ ] 选了对的路径：工程专属 → UAsset；随插件版本化 → Python `@agent_skill` 类（§8）
- [ ] 若用 `AssetTools.save_assets` 存盘，回读确认了 `.uasset` 落盘；未确认则提醒 Save All（§3）
- [ ] 写入前取得了用户明确许可，并说清了会建哪些资产
- [ ] 走了 `list_toolsets` → `describe_toolset` 探明，没有假设工具名
- [ ] `call_tool` 的 `tool_name` 用的是去前缀短名
- [ ] `skillPath` 带 `_C` 后缀，`folderPath` 不带
- [ ] 已存在的 skill 走 `UpdateSkill` 而非重复 `CreateSkill`
- [ ] 同步后跑了 `ListSkills()` 回读验证
- [ ] **已提醒用户在编辑器里 Save All**（MCP 存不了盘）
- [ ] 从编辑器拉回本地的 skill 补齐了 frontmatter 与必需小节
- [ ] 新增/重命名 skill 后重跑了 `gen-index.sh`
- [ ] 移植时**配置了 DSH MCP 连接**（`cordis.patch.yml` / `setup-mcp.sh dsh-config`；漏了 MCP 直接连不上）
- [ ] 移植时**没有**搬 `Content/Skills/`（那是生成物，由新工程的编辑器重新生成）
- [ ] 若带了 `<STUDIO>/engine-reference/`，已删掉 `engine-path.local` 并在新机器重跑 doctor

## Related / 相关

- `references/agent-skill-authoring.md` —— Epic `unreal-skill` 全文（改编，MIT）
- `ue5-mcp` —— MCP 通道的通用陷阱与能力边界；§0.4 运行时如何查用工程 Agent Skill
- `ue-uasset-forensics` —— MCP 够不着资产时的替代路径
- `studio-doctor` —— 索引漂移与死链体检
- `<STUDIO>/docs/skill-authoring-conventions.md` —— 本地 skill 格式约定
- `<STUDIO>/docs/skill-portability.md` —— 可移植性分级与 token 契约
