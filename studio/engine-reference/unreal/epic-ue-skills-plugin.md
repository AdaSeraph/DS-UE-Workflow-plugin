# Epic DeepSeek Harness 插件合入记录 / Epic DeepSeek Harness Plugin Merge Record

本文记录 Epic 官方 DeepSeek Harness 插件 **Unreal Engine Skills for DeepSeek Harness** 合入本 studio 的
**来源、去向、与既有 skill 的冲突裁决、重复加载的处理、以及跟进上游的方法**。
Provenance, destination map, reconciliations and re-sync procedure for Epic's official
DeepSeek Harness plugin, merged into this studio instead of being installed beside it.

| 字段 | 值 |
|---|---|
| 上游仓库 | https://github.com/EpicGames/unreal-engine-skills-for-claude-code-plugin |
| 上游版本 | `3.1.1`（`<STUDIO>-plugin/plugin.json`）；2026-11-02 补入 `3.1.2`（`0e27bde`，2026-10-23：多编辑器端口、确认应答的编辑器——`references/epic-server-setup.md` 第 5 步、`epic-server-operations.md` § Identify the editor；记录见 `ue-ecosystem-merge.md`） |
| 上游提交 | `a6aa73ada02a9fb1f5415bec491f9942c519b297`（2026-09-17，"[MCP] Permit safe concurrent tool calls"） |
| 许可 | MIT — Copyright (c) 2026 Epic Games, Inc.（全文见 §6） |
| 插件 id | `unreal-engine-skills-for-claude-code@claude-plugins-official`（Anthropic 官方插件市场） |
| 目标引擎 | UE 5.8+，Epic `ModelContextProtocol` 插件（Experimental） |
| 合入日期 | 2026-10-20（studio `1.1.3+ue.2`） |
| 合入方式 | 按 `/skill-hunt` 的 PARTIAL 规则：**并入已有 skill 的正文与 `references/`，不新建近义 skill**；DeepSeek Harness 侧在本工程禁用该插件，避免两套 skill 同时触发 |

---

## 1. 去向 / Where each upstream file went

上游共 12 个文件；本 studio 已有三条同域 skill（`/ue5-mcp`、`/ue-toolset-authoring`、
`/ue-mcp-skill-sync`，均归 `tools-programmer`），所以三条上游 skill 都判为 **PARTIAL**。

| 上游文件 | 去向 | 方式 |
|---|---|---|
| `skills/unreal-mcp/SKILL.md` | `<STUDIO>/skills/ue5-mcp/SKILL.md` **§0**（调用约定、安全规则、工程 Agent Skill 优先级） | 改写 + 冲突裁决（§3） |
| `skills/unreal-mcp/references/setup.md` | `<STUDIO>/skills/ue5-mcp/references/epic-server-setup.md` | 改编，差异标 **[adapted]** |
| `skills/unreal-mcp/references/operations.md` | `<STUDIO>/skills/ue5-mcp/references/epic-server-operations.md` | 改编，差异标 **[adapted]** |
| `README.md` § Security / § What's Available | 同上 `epic-server-operations.md` 的安全与覆盖面两节 | 改编 |
| `skills/create-toolset/SKILL.md` | `<STUDIO>/skills/ue-toolset-authoring/SKILL.md` **§6** + `references/epic-toolset-conventions.md` | 摘要进正文，全文进 references |
| `skills/unreal-skill/SKILL.md` | `<STUDIO>/skills/ue-mcp-skill-sync/SKILL.md` **§8**（+ §2、§3 增补）+ `references/agent-skill-authoring.md` | 摘要进正文，全文进 references |
| `hooks/unreal-context.sh` | `<STUDIO>/hooks/detect-gaps.sh` **Check 0e**（Unreal MCP 就绪度） | 重写为 studio 风格（只报观察，不下结论） |
| `hooks/hooks.json` | `<STUDIO>/settings.json` 既有的 SessionStart 链 | 不另挂 hook |
| `LICENSE` | 本文 §6 | 全文保留 |
| `<STUDIO>-plugin/plugin.json`、`CODEOWNERS`、`.gitignore` | —— | 未合入：本 studio 不是插件；元数据记在本文表头 |

### 未照搬的上游内容

- **安装说明**（`/plugin install …`、团队 `enabledPlugins: true`）：本 studio 已携带全部内容，
  不需要再装插件（§4）。
- **`unreal-context.sh` 的上溯查找**：上游从 `$PWD` 向上找 `.uproject`；studio 的 hook 刻意只看
  工程根（`detect-gaps.sh` 顶部的优先级说明——上溯会把嵌套工程解析成父工程）。
- **"引擎源码树"检测**：studio 是游戏工程模板；源码构建下 `.mcp.json` 写在工作区根这一点
  改写进了 `epic-server-setup.md` §3。

## 2. 结构决定 / Why merge instead of install

1. **单一 owner 路由**（`<STUDIO>/docs/ue-skill-map.md`）：每条知识 skill 恰好一个 Tier-3 owner。
   插件的三条 skill 不在路由表里，`/dev-story` 选不到它们，`tools-programmer` 也不会随行评审。
2. **描述预算**：近义 skill 稀释 description 路由；studio 已有 159 条，按 320 字符设计上限。
3. **冲突要被裁决，而不是并存**：上游规范与 studio 实测有六处不一致（§3），两套同时加载会让
   agent 随机按其中一套办事。
4. **审批模型**：上游写的是"直接改编辑器状态，别让用户手动做"；studio 的协作协议要求写入前取得
   许可。合入时把安全规则改写成与审批模型一致的形式。

## 3. 冲突与裁决 / Reconciliations

| # | 冲突 | 上游 | studio 原写法 | 裁决（落点） |
|---|---|---|---|---|
| 1 | 工具发现 | tool search 默认开：`tools/list` 只有三个元工具，经 `call_tool` 分派 | `/ue5-mcp` §1/§9.1/§12：「`tools/list` 一次并缓存」 | Epic 服务器上走 `list_toolsets` → `describe_toolset` → `call_tool`；`tools/list` 只在收到 `notifications/tools/list_changed` 时重取（`/ue5-mcp` §0.1、§1、§9.1、§12.2–12.3、§13） |
| 2 | 失败的表达 | 正常返回 = 成功，抛异常 = 失败；不返回状态 | `/ue-toolset-authoring` §3b：返回 PASS/FAIL + issues，不抛异常 | 做不成事 → 抛异常；职责就是报告发现的校验工具 → PASS/FAIL + issues 是返回**数据**（`/ue-toolset-authoring` §6.1） |
| 3 | 结构化返回 | 用真实类型；工具内转 JSON 字符串是坏味道 | §3b：`dict[str, str]` + `*_json` 字段 | 新工具先用真实类型；schema 确实表达不了时才退回 `*_json` 并写明编码（§6.1） |
| 4 | 测试命名 | `AI.<Toolset>` | 工程测试过滤器是 `<Project>.` | 工程自有 toolset 用 `<TEST_FILTER>.Toolsets.<Toolset>`，否则常规测试运行跑不到（§6.1、references） |
| 5 | `AllToolsets` 撑长上下文 | tool search 下不成立 | §5：全开会让 `tools/list` 很长 | 只在 `bEnableToolSearch=False` 时成立（§5） |
| 6 | 成功判定 | 非显式成功一律停 | §2b 实测：`write_graph_dsl` / `compile_blueprint` 成功返回 `null` | 显式失败 / `isError` 是停；`null` 只表示没抛异常，回读确认后再继续（`/ue5-mcp` §0.3） |
| 7 | MCP 能否存盘 | 提到用 `AssetTools` 存盘 | `/ue-mcp-skill-sync` §3：MCP 存不了盘 | `AgentSkillToolset` 本身没有 Save；启用 `EditorToolset` 时 `AssetTools.save_assets` 可存（蓝图上实测，AgentSkill 上未测），存完回读，否则仍提醒 Save All（§3） |
| 8 | 编辑器内 skill 与本地 skill 谁优先 | 相关的工程 skill 优先于通用默认 | `<STUDIO>/` 是源，`Content/Skills/` 是生成物 | 工程 skill 优先于通用默认，但不高于工程自身的 <STUDIO>/STUDIO.md / AGENTS.md；由本地生成的副本与源不一致时**以本地源为准**并报告漂移（`/ue5-mcp` §0.4） |
| 9 | 提交 | "长会话前保存并提交" | 无用户指示不提交 | 请用户提交或搁置，agent 不自行 commit（`/ue5-mcp` §0.3、operations § Security） |
| 10 | 编译 | 编辑器开着时用 `LiveCodingToolset.CompileLiveCoding` | `/ue-build` §2：编辑器开着就请用户按 Live Coding 快捷键 | 迭代走 `CompileLiveCoding`；构建闸门的结论仍要求关掉编辑器后的冷编译 + 测试，未跑则报"未运行"而非"通过"（`/ue-build` §2） |
| 11 | 并发 | 同一编辑器可多 agent，冲突改动有害 | 编排 skill 会并行派 agent | 并行 agent 可同时读编辑器，同一时刻只有一个改它（`coordination-rules.md` Parallel Task Protocol #5） |

另有两处**纯工具适配**：上游的 `python reload_remote.py` 在本 studio 写作 `py -X utf8 …`
（Windows 上 `python` 可能是商店残桩）；上游的 `UnrealEditor-Cmd.exe <Project>.uproject` 改为
编辑器全路径 + 绝对 `.uproject` + `-stdout -FullStdOutLogOutput`（UE 5.7 找不到相对路径）。

## 4. 重复加载的处理 / Duplicate skills

**实测（DeepSeek Harness 2.1.304，读会话 `init` 消息里的 `skills` 列表，2026-10-20）：**

| 设置 | 结果 |
|---|---|
| 插件经 `--plugin-dir` 加载 | 列出 `unreal-engine-skills-for-claude-code:unreal-mcp`、`…:create-toolset`、`…:unreal-skill` |
| `skillOverrides`：`"unreal-engine-skills-for-claude-code:<skill>": "off"` | **无效**——三条仍在列 |
| `skillOverrides`：裸名 `"unreal-mcp": "off"` | 无效 |
| 同一文件里 `"<project-skill>": "off"`、`"anthropic-skills:docx": "off"` | 生效（对照组：机制本身是好的，只是管不到插件 skill） |
| `"bio-research:scvi-tools": "off"`（账号同步插件） | 无效 |
| `enabledPlugins`：`"<plugin>@inline": false` / `"bio-research@synced": false`（工程级） | **生效**——该插件的全部 skill 消失 |

所以：

- `<STUDIO>/settings.json` 带 `"enabledPlugins": { "unreal-engine-skills-for-claude-code@claude-plugins-official": false }`。
  插件不提供 MCP 连接本身（上游不带 `.mcp.json`），禁用它不损失任何能力。
- 从**别的来源**装的（账号同步 `@synced`、其他市场）不被这条键覆盖。`detect-gaps.sh` Check 0d
  在会话开始时从 `~/.claude/plugins` 里实际安装的清单推导，点名任何未被禁用的副本，并给出要加进
  `<STUDIO>/settings.local.json` 的键。
- **未实测**：用户级 `enabledPlugins: true` 与工程级 `false` 同时存在时的优先级——同步插件没有
  用户级开关，上面的实测覆盖不到这一组合。若 Check 0d 静默而 `/plugin` 仍显示该插件在本工程启用，
  以 `/plugin` 为准，并修正本节。

## 5. 跟进上游 / Re-syncing with upstream

上游仍在迭代（3.0.0 把 `load_toolset` 换成 `call_tool` 分派，3.1.x 改了并发规则）。合入是
快照，不会自动更新。跟进步骤：

```bash
git clone --depth 50 https://github.com/EpicGames/unreal-engine-skills-for-claude-code-plugin.git <scratch>/epic-ue-skills
cd <scratch>/epic-ue-skills
git log --oneline a6aa73ada02a9fb1f5415bec491f9942c519b297..HEAD     # 自本次合入以来的提交
git diff --stat a6aa73ada02a9fb1f5415bec491f9942c519b297 HEAD -- skills hooks README.md
```

1. 逐个读 diff，按 §1 的去向表找到落点；**新冲突按 §3 的格式裁决**，不要整段覆盖。
2. 更新三条 skill 的 `metadata.provenance`、三份 references 顶部的版本与提交、本文表头。
3. 上游新增 skill → 先过 `/skill-hunt` 的本地覆盖检查（COVERED / PARTIAL / NONE）。
4. 收尾：`bash <STUDIO>/skills/studio-doctor/gen-index.sh`、`/studio-doctor`、对改动的 skill 跑
   `/skill-test static <name>`。

上游文件 SHA-256 前缀（`a6aa73a`，用于判断哪些文件变过）：

```
5aa984848f0fd48c  $DSH_UE_STUDIO_ROOT-plugin/plugin.json
5b337be051359edc  LICENSE
483693ad0e14d027  README.md
259124f0631b7d4b  hooks/hooks.json
d3f1c871cd4edd52  hooks/unreal-context.sh
e9d050087f36de51  skills/create-toolset/SKILL.md
7ef8b991a82f591c  skills/unreal-mcp/SKILL.md
dbed002b4a46ab10  skills/unreal-mcp/references/operations.md
bd16206ea142dc9c  skills/unreal-mcp/references/setup.md
7a0af781c458c7d1  skills/unreal-skill/SKILL.md
```

## 6. 上游许可全文 / Upstream license

```
MIT License

Copyright (c) 2026 Epic Games, Inc.

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
