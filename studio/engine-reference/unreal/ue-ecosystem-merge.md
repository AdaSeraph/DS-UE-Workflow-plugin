# UE 生态合入记录（2026-11）/ UE Ecosystem Merge Record (2026-11)

本文记录 2026-11-02 一次性审查并合入的 **12 个 UE skill / agent / MCP 仓库**：各自的来源与许可、
落点、机械转换、未吸收部分及原因、安全审查结论、与既有规则的裁决、验证结果，以及跟进上游的方法。

Provenance, destination map, transformations, what was left out and why, security review,
reconciliations, verification and re-sync for twelve Unreal skill / agent / MCP repositories
reviewed on 2026-11-02.

用户的合入指示（2026-11-02）：把这 12 个 UE 相关的 skill、agent、MCP 仓库全量整合、验证、更新进
本知识库体系。方案经用户批准（新建相机 skill、其余三个新 skill 并入；VibeUE 整个移植进仓库，
"不要下载额外的内容"）。Studio 版本 `1.2.0+ue.5`。

---

## 0. 十二个上游 / The twelve upstreams

| # | 仓库 | 提交（日期） | 许可 | 形态 | 结果 |
|---|---|---|---|---|---|
| 1 | `quodsoler/unreal-engine-skills` | `f3742d7b6886`（2026-09-28，"Updated skills for Unreal Engine 5.8. Added new skills."） | MIT © 2025 quodsoler | 31 个 UE C++ skill，2.0.0，自述按 5.8 头文件核实 | **合入**：27 个本地同名 skill 的上游（本地取自 1.0 `231c857`，2026-03）；整份保留为 `references/quodsoler-5.8/`；4 个新 skill 见 §1a |
| 2 | `EpicGames/unreal-engine-skills-for-claude-code-plugin` | `0e27bde2b55c`（2026-10-23，3.1.2） | MIT © 2026 Epic Games, Inc. | Epic 官方 Claude Code 插件 | **增量合入**：本地已有 3.1.1（`epic-ue-skills-plugin.md`），补 3.1.2 的 21 行 |
| 3 | `UnrealXu/UnrealEngine5-Skills` | `c21bb876a128`（2026-08-26） | MIT © 2026 UnrealXu | 11 个 Codex skill，UE 5.6–5.8，自述 API 锚点在 5.7.4 / 5.8.2 源码上校验通过 | **合入**：`references/unrealxu-*/` + `<STUDIO>/tools/unrealxu/` |
| 4 | `damien220/UnrealEngine_Agent` | — | — | — | **无法获取**：克隆要求认证、GitHub 代码/仓库搜索均无此仓库（该用户的公开仓库里没有它）、`add_repo` 返回无权访问。应为私有或已删除。未合入任何内容 |
| 5 | `ibrews/ue5-mcp` | `93c9df2e4dde`（2026-10-29） | MIT © 2026 Alex Coulombe Presents | `ue5-mcp` 现场手册 3.3.0 + Blueprint Reader 0.4.0 | **合入**：`/ue5-mcp` 正文的上游（此前 2026-09 从 3.2.0 的 `skills/` 副本搬入、**未署名**，本次补署名）；补 8 个小节；Blueprint Reader 进 `<STUDIO>/tools/blueprint-reader/` |
| 6 | `per-simmons/unreal-agent-harness` | `bf8dc7a5b138`（2026-06-23） | **无许可证** | 基于 Epic 插件的 agent 闭环、场景 / PCG / Cesium 配方、Python 脚本 | **只改写事实**：`/ue5-mcp` `references/agent-qa-loop.md`；不复制任何文件 |
| 7 | `kevinpbuckley/VibeUE` | `4b0486ef22e3`（2026-10-31，插件 5.0） | MIT © 2025 Kevin Buckley / Buckley Builds LLC | Epic MCP 的扩展插件（C++ 源码，无二进制、无 `.uasset`）：37 个 `U*Service` 工具集、7 个直挂工具、39 个 AgentSkill | **整个移植**：`<STUDIO>/tools/unreal-plugins/VibeUE/`；`setup-mcp.sh vibeue` 安装；`/ue5-mcp` `references/vibeue.md` |
| 8 | `ChiR24/Unreal_mcp`（EngineWire） | `1f64129a5d61`（2026-10-30，0.6.0） | MIT | 编辑器内 C++ 插件自带 MCP 服务 + 可选 Node stdio 网关，UE 5.0–5.8 | **对比记录**：`references/mcp-server-landscape.md`；不接入 |
| 9 | `remiphilippe/mcp-unreal` | `a12bca3be3ec`（2026-02-19） | Apache-2.0 | Go 单文件服务器，49 个工具，Remote Control API + 插件，UE 5.7；附 Epic 文档抓取索引；3 个维护自身的 agent | **对比记录**；不接入 |
| 10 | `RonildoBraga/unreal-mcp` | `c0fafe25cbbf`（2026-06-05） | MIT（fork 自 `chongdashu/unreal-mcp`） | Python 服务器 + C++ 插件 TCP 55557，101 个工具，UE 5.7+ | **对比记录**；不接入 |
| 11 | `blackplume233/UnrealMCPHub` | `f4dffb6f31ed`（2026-03-23，0.3.1） | `pyproject.toml` 与 skill frontmatter 声明 MIT，**仓库无 LICENSE 文件** | 编辑器外的管理中枢（编译、启动、崩溃恢复、多实例）+ 3 个 skill | **合入 2 个 skill**：`/ue5-mcp` `references/unrealhub/`、`/ue-testing-debugging` `references/unrealhub-benchmark/`；服务器只做对比记录 |
| 12 | `BRANDAY/unreal-agent-hub` | `1a48ff861669`（2026-10-29） | **PolyForm Small Business 1.0.0**（源码可见；≥100 人或年收入约 ≥100 万美元的组织需商业许可） | 多 agent 共享编辑器 / 构建 / cook 的锁、队列、看板、hooks、MCP 看门狗代理 | **只记录思路**：对比文档 § Ideas 与协调规则 Parallel Task Protocol 5；不复制任何文件 |

---

## 1. 去向 / Where each piece went

### 1a. quodsoler 2.0

机械转换由 `<STUDIO>/tools/ue-ecosystem/port_upstreams.py` 完成（可复现）。每个上游 skill 的 `SKILL.md` 正文成为
`overview.md`（frontmatter 去掉，`description` 保留为「Upstream triggers」行），`references/*.md` 原名保留。

| 上游 skill | 去向 |
|---|---|
| 27 个同名 skill（`ue-actor-component-architecture` … `ue-world-level-streaming`，含 `ue-project-context`） | 各自 `references/quodsoler-5.8/` |
| `ue-gameplay-cameras` | **新 skill `/ue-gameplay-cameras`**（负责人 `unreal-specialist`）：手写的 studio 格式 `SKILL.md`（选栈、管线、必踩的坑、排查、清单）+ `references/quodsoler-5.8/` 整份上游 |
| `ue-gameplay-tags-messaging` | `/ue-gameplay-abilities` `references/quodsoler-5.8-gameplay-tags-messaging/` |
| `ue-mover` | `/ue-gasp-mover-pipeline` `references/quodsoler-5.8-mover/` |
| `ue-blueprint-cpp-interop` | `/ue-k2node-custom-nodes` `references/quodsoler-5.8-blueprint-cpp-interop/`（该 skill 的范围扩为「Blueprint/C++ 边界 + 自定义节点」，负责人仍是 `ue-blueprint-specialist`） |

共 90 个文件、约 2.1 MB。

### 1b. UnrealXu

| 上游 skill | 去向 |
|---|---|
| `ue5-pcg-building` | `/ue-procedural-generation` `references/unrealxu-pcg-building/` |
| `ue5-blueprint-workflow` | `/ue-k2node-custom-nodes` `references/unrealxu-blueprint-workflow/` |
| `ue5-cpp-gameplay` | `/ue-gameplay-framework` `references/unrealxu-cpp-gameplay/` |
| `ue5-save-load-replication` | `/ue-save-game-system` `references/unrealxu-save-load-replication/` |
| `ue5-world-interaction` | `/ue-lyra-interaction` `references/unrealxu-world-interaction/` |
| `ue5-ui-umg-slate` | `/ue-ui-umg-slate` `references/unrealxu-ui-umg-slate/` |
| `ue5-performance-packaging` | `/ue-performance-optimization` `references/unrealxu-performance-packaging/` |
| `ue5-debug-validation` | `/ue-testing-debugging` `references/unrealxu-debug-validation/` |
| `ue5-architecture`、`ue5-module-router`、`ue5-auto-assistant` | `/ue-module-build-system` `references/unrealxu-architecture/`（含按 5.8.2 源码生成的模块索引 CSV）、`unrealxu-module-router/`、`unrealxu-auto-assistant/` |
| `skills/scripts/*.py` 与各 skill 的 `scripts/` | `<STUDIO>/tools/unrealxu/`（原样 + `LICENSE` + `README.md`） |

共 50 个文件、约 0.9 MB（其中 CSV 约 0.5 MB）。

### 1c. ibrews/ue5-mcp

| 上游 | 去向 |
|---|---|
| `SKILL.md` 3.3.0 的 §2.7、§2.8、§2.9、§5.15、§5.16、§5.17、§8.8、§8.9 | 原文插入 `/ue5-mcp`（版本 3.5.0）；其余小节与本地只差分隔线，或是本地按 Epic 工具搜索做过的有意调整（§8.5、§9.1、§10.4、§12.2、§12.3），保持本地 |
| 署名 | `/ue5-mcp` `metadata.provenance` / `upstream-license` 补上 ibrews（MIT 要求保留版权声明；此前缺失） |
| `skills/blueprint-reader/` | `<STUDIO>/tools/blueprint-reader/`（原样，去掉营销图 `social-card.png` 及其提示词与生成脚本）+ 生产依赖 `node_modules/`（`VENDORED.md`）；用法在 `/ue-uasset-forensics` `references/blueprint-reader.md` |

### 1d. Epic 插件 3.1.2

| 上游改动 | 去向 |
|---|---|
| `setup.md` §5 Several editors at once | `/ue5-mcp` `references/epic-server-setup.md` 第 5 步（**[adapted]**：指向 `setup-mcp.sh epic --port`） |
| `operations.md` Identify the editor + 故障矩阵一句 | `references/epic-server-operations.md` |

### 1e. VibeUE

| 上游 | 去向 |
|---|---|
| `VibeUE.uplugin`、`Source/`、`Config/`、`Resources/`、`Content/`（`Skills/`、`Help/`、`Python/`、`samples/`）、`docs/`、`scripts/`、构建脚本、`LICENSE`、`README.md` | `<STUDIO>/tools/unreal-plugins/VibeUE/`（369 个文件、7.8 MB），逐字节一致，唯一改动见 §3 |
| 安装 | `<STUDIO>/tools/mcp/setup-mcp.sh vibeue` / `remove vibeue`（`lib/mcp-json.mjs` 新增 `uproject-disable`）；离线测试 7 项 |
| 39 个 AgentSkill 的路由 | `/ue5-mcp` `references/vibeue.md` 的对照表（每个 VibeUE skill → 工作室负责 skill）。skill 本身随插件由引擎 `AgentSkillToolset` 提供，离线可直接读插件目录里的文件，不在 `<STUDIO>/skills/` 复制第二份 |

### 1f. UnrealMCPHub

| 上游 skill | 去向 |
|---|---|
| `use-unrealhub` | `/ue5-mcp` `references/unrealhub/use-unrealhub.md` |
| `ue-benchmark` + `scenarios/vampire-survivors-v1.md` | `/ue-testing-debugging` `references/unrealhub-benchmark/overview.md`、`scenario-vampire-survivors-v1.md` |

### 1g. 只做对比 / 只改写的

| 上游 | 去向 |
|---|---|
| EngineWire、mcp-unreal、unreal-mcp、UnrealMCPHub 服务器、Unreal Agent Hub | `/ue5-mcp` `references/mcp-server-landscape.md`（一览、选型规则、安全要点、可借鉴的做法） |
| per-simmons harness | `/ue5-mcp` `references/agent-qa-loop.md`（闭环、三角度、PIE 截图两法、ProgrammaticToolset 沙箱、连接与启动坑、编辑坑）；`<STUDIO>/docs/run-and-observe.md` 加一节指针 |
| Unreal Agent Hub 的锁思路 | `<STUDIO>/docs/coordination-rules.md` Parallel Task Protocol 5 补一句：跨会话、C++ 构建与 cook 同样串行 |

### 1h. Agent

没有吸收任何 agent。十二个上游里只有 `remiphilippe/mcp-unreal` 带 `<STUDIO>/agents/`（`go-mcp-specialist`、
`security-reviwer`、`ue-plugin-developer`），三者都是维护该 Go 服务器及其插件的工具，不是游戏开发角色；
本工作室的等价角色是 `tools-programmer`、`security-engineer`、`unreal-specialist`。UnrealXu 的
`agents/openai.yaml` 是 Codex 界面元数据，Blueprint Reader 的 `agents/openai.yaml` 同理（保留在工具目录内，未使用）。

---

## 2. 机械转换 / Transformations（`<STUDIO>/tools/ue-ecosystem/port_upstreams.py`）

- 每个移植的 Markdown 文件开头加 **Provenance**（仓库、路径、提交、许可、本记录）+ **Engine: UNVERIFIED here**
  + **In this template**（Lyra 优先等工作室裁决）横幅；`overview.md` 是完整版，其余文件是指向它的短版。
- `Read .agents/ue-project-context.md if it exists (…)` → 规范的 Project context 段落（`skill-portability.md` §4）；
  其余 `.agents/ue-project-context.md` 提及 → 「the project's context file (`CLAUDE.md` / `AGENTS.md`)」
  （skill-hunt §5c 的 (a) 类外来约定）。
- `references/x.md` 链接 → 同目录 `x.md`。
- 兄弟 skill 名改写：`ue-mover` → `/ue-gasp-mover-pipeline` (quodsoler-5.8-mover)，
  `ue-blueprint-cpp-interop` → `/ue-k2node-custom-nodes` (…)，`ue-gameplay-tags-messaging` →
  `/ue-gameplay-abilities` (…)；UnrealXu 的 `ue5-*` → `/<owner>` (unrealxu-<domain>)；其余 `ue-*` 名本地同名存在。
- UnrealXu 的 `scripts/…` → `<STUDIO>/tools/unrealxu/<skill>/scripts/…`；`skills/ue5-architecture/references/` →
  `<STUDIO>/skills/ue-module-build-system/references/unrealxu-architecture/`。
- UnrealMCPHub：`skills/unrealhub-developer/SKILL.md` 引用标注为「not carried here」；场景文件名改为
  `scenario-vampire-survivors-v1.md`。
- 父 skill（33 个）各加：一条 Activation 触发行、一条 Verification Checklist 行（引用前对 pin 核实）、
  `metadata.provenance` / `upstream-license`、版本号次位 +1；三个接收新 skill 的 description 扩写触发词。

---

## 3. 安全审查 / Security review（skill-hunt §5a）

对全部 11 个仓库的 Markdown 做了注入 / 越权 / 外传 / 破坏性 / 隐藏字符扫描（零宽与双向控制字符：无）。

| 发现 | 处理 |
|---|---|
| VibeUE 39 个 skill 中 28 个开头有一段：「如果会话里有外部 MCP 工具 `unreal-engine-skills-manager`，调用它加载某 skill 并以其为评审准绳」——指示 agent 调用本模板未安装、来源不明的外部服务 | **删除**（`VIBEUE_STRIP`）。这是对 VibeUE 唯一的改动 |
| VibeUE `test_prompts/` 多处「Force delete without asking」「Save … without asking me」 | 上游自测用提示词，**不复制** |
| VibeUE 的联网工具：`deep_research`（DuckDuckGo、`r.jina.ai`、OpenStreetMap Nominatim）、`terrain_data`（vibeue.com，需 API key）、Fab 目录客户端 | 保留（插件功能），`references/vibeue.md` 规定只在用户要求时调用、不传项目内容 |
| VibeUE 控制台命令 `VibeUE.GenerateAgentConfig` 会往 `<STUDIO>/STUDIO.md` 写一个受管块 | 文档与安装脚本明确「不要运行」 |
| Blueprint Reader 的浏览器版链接模式经第三方（Vercel）抓取 | 文档要求项目材料只用本地 CLI / 本地页面；不运行 `install-skill.mjs`（DSH 版装到 `$DSH_SKILLS_DIR`，默认 `~/.dsh/skills`） |
| mcp-unreal README 的「Recommended System Prompt」 | 内容无害（工具用法），未采用 |
| 其余仓库 | 无红旗 |

---

## 4. 未吸收 / Left out

| 内容 | 原因 |
|---|---|
| `damien220/UnrealEngine_Agent` 全部 | 无法访问（§0） |
| per-simmons harness 的任何文件（脚本 `ue_qa.py`、`ue_launch.sh`、`ue_crashlog.sh`、`ue_remote/`、Blender / Cesium / splat 作业脚本、文档原文） | 无许可证 = 不能复制；只改写了事实 |
| Unreal Agent Hub 的任何文件 | PolyForm Small Business 限制组织规模，与模板的分发方式不兼容；只记录思路 |
| mcp-unreal 的 `docs/ue5.7/`（抓取的 Epic 官方文档） | Epic 版权内容的镜像，且只覆盖 5.7；本模板的引擎参考在 `<STUDIO>/engine-reference/unreal/` |
| EngineWire、mcp-unreal、unreal-mcp、UnrealMCPHub 的服务器 / 插件源码 | 第三、四条 MCP 通道没有对应的工作室规则与检查；需要时走 ADR（`mcp-server-landscape.md` 选型规则） |
| UnrealMCPHub `unrealhub-developer` skill | 维护 Hub 自身仓库的清单 |
| VibeUE `test_prompts/`、`FAB-*.md`、`Content/FabImages/` | §3；商店文案与截图 |
| Blueprint Reader 的 `social-card.png`（1.8 MB）、`social-card-prompt.txt`、`generate-icons.py` | 营销图及其生成物；favicon 保留 |
| Blueprint Reader 的开发依赖 `esbuild` | 只用于重建浏览器包；离线不需要 |

---

## 5. 裁决 / Reconciliations

- **Lyra 优先。** quodsoler 与 UnrealXu 的玩法、GAS、输入、UI、交互、存档内容按通用框架写；横幅写明在 Lyra
  内作为技术参考阅读（ASC 在 PlayerState、输入走 tag、UI 走 CommonUI 层）。VibeUE 的 `gas`、`enhanced-input`、
  `umg-widgets` 同理（`references/vibeue.md`）。
- **新旧两版共存。** 父 skill 由 quodsoler 1.0 演化而来、做过本地核实与改写；`quodsoler-5.8/` 是上游 2.0 全文。
  两者对 API 说法不一致时，以 pin 的引擎源码为准（横幅原文）。
- **相机：新建 skill 而非并入。** 本地对相机无专门覆盖（只有 Lyra 的 CameraMode 栈在
  `/ue-lyra-experiences` `references/camera.md`），属 skill-hunt 的 NONE；新 skill 的 description 指向 Lyra 相机模式，
  正文说明它是 Lyra 相机模式所用的引擎零件。
- **Blueprint/C++ 边界并入 `/ue-k2node-custom-nodes`。** 同一负责人（`ue-blueprint-specialist`），避免近义 skill
  抢路由；description 改为「Blueprint/C++ boundary and custom Blueprint nodes」。
- **Gameplay Tag / 消息并入 `/ue-gameplay-abilities`。** GAS 专员的描述本就含 tags；Lyra 的
  GameplayMessageRouter 由 `/ue-lyra-experiences` 讲用法。
- **`/ue5-mcp` 的本地调整优先。** §8.5、§9.1、§10.4、§12.2、§12.3 按 Epic 工具搜索改过，未用上游覆盖。
- **VibeUE 不进 `<STUDIO>/skills/`。** 它的 skill 是其服务的工具手册，引擎随插件提供；工作室只放路由表，
  避免插件升级后留下过期副本。
- **Loading Table 不变。** 所有新增内容标 UNVERIFIED；`/ue-gameplay-cameras` 写进 `code-pipeline.md` 的
  「Not in this table by design」。
- **计数。** 41 个 agent、160 个 skill（79 个工作流 + 81 个 UE 知识）。`skills-reference.md` 原先写的
  158 / 78 已过时，一并改正。

---

## 6. 验证 / Verification（2026-11-02）

| 项 | 结果 |
|---|---|
| Blueprint Reader 自带测试（Node 22，`<STUDIO>/tools/blueprint-reader/`，离线） | 51 项：49 通过、1 跳过、1 失败——失败项是浏览器包测试，需要开发依赖 `esbuild`，离线预期失败；含 102 个真实节点导出的语料测试通过 |
| Blueprint Reader 实跑 | `--brief` 读一份 12 节点真实导出，输出简报 |
| `<STUDIO>/tools/mcp/tests/test-setup-mcp.sh` | 25 项全过（新增 7 项 VibeUE）；对版本检查做过一次变异（`-lt 8` → `-lt 7`），测试变红，已还原 |
| VibeUE 与上游一致性 | `diff -rq` 仅 28 个 `SKILL.md` 不同，且只差被删的那一段（行尾保持上游的 CRLF） |
| `/studio-doctor` | 160 skills，**0 FAIL**，1 WARN（引擎未 pin——模板出厂状态，合入前即有）；合入中出现的 2 条新死链候选（跨 skill 引用写成相对本 skill 的路径）已改为 `../<skill>/references/…` |
| `skill-lint.sh`（37 个改动或新增的 skill） | frontmatter 完整、`name` 与目录一致；所有 `ue-*` 有 Activation 与 Verification Checklist；description ≤ 320 字符；新增 Markdown 的相对链接全部可解析（修了一处：基准测试场景文件指向上游 `../SKILL.md`） |
| `gen-index.sh` | total 160 / knowledge 81 / workflow 79；`engineUnverified`：`ue-anti-cheat-surface`、`ue-gameplay-cameras` |
| 引擎侧 | **未做**：本环境无引擎。所有引擎 API 断言保持 UNVERIFIED；quodsoler 与 UnrealXu 的「已核实」是上游自述。核实通道：`/learn-engine-api`、`<STUDIO>/tools/unrealxu/scripts/validate_engine_anchors.py --engine-root <ENGINE>` |

---

## 7. 跟进上游 / Re-syncing

1. 把五个被移植的上游克隆到同一个空目录，目录名 `<owner>_<repo>`（见 `<STUDIO>/tools/ue-ecosystem/README.md`）。
2. 对每个上游 `git log <本表提交>..HEAD`，先按 skill-hunt §5a–§5c 审查新增内容。
3. `python3 -I <STUDIO>/tools/ue-ecosystem/port_upstreams.py <dir> .`——目标文件夹整体替换，可重复运行。
4. 手写部分需要人工对照：`/ue-gameplay-cameras` 的 `SKILL.md`、`/ue5-mcp` 插入的小节与四份参考、
   `/ue-uasset-forensics` 的说明、各父 skill 的 Activation / 清单 / 元数据行、本记录。
5. 对比表里的服务器：按 `mcp-server-landscape.md` § 复核，逐行核对引擎范围、传输、鉴权、许可。
6. `bash <STUDIO>/skills/studio-doctor/gen-index.sh`、`/studio-doctor`、改动 skill 的 `/skill-test static`。

---

## 8. 许可 / Licenses

被复制或改编的四个 MIT 上游使用同一份 MIT 文本（逐字比对，仅版权行不同；UnrealXu 文末多一个空行）。
版权行：

- `quodsoler/unreal-engine-skills`：Copyright (c) 2025 quodsoler
- `UnrealXu/UnrealEngine5-Skills`：Copyright (c) 2026 UnrealXu（另见 `<STUDIO>/tools/unrealxu/LICENSE`）
- `ibrews/ue5-mcp`（含 Blueprint Reader）：Copyright (c) 2026 Alex Coulombe Presents（另见 `<STUDIO>/tools/blueprint-reader/LICENSE`）
- `kevinpbuckley/VibeUE`：Copyright (c) 2025 Kevin Buckley / Buckley Builds LLC（另见 `<STUDIO>/tools/unreal-plugins/VibeUE/LICENSE`）
- `EpicGames/unreal-engine-skills-for-claude-code-plugin`：Copyright (c) 2026 Epic Games, Inc.（全文见 `epic-ue-skills-plugin.md` §6）
- `blackplume233/UnrealMCPHub`：作者 BlackPlume，`pyproject.toml` 声明 `license = { text = "MIT" }`，仓库未附许可全文；
  按 MIT 的署名义务在每个移植文件头部保留出处
- Blueprint Reader 的 npm 依赖：MIT / BSD-2-Clause / BSD-3-Clause / ISC，许可文件保留在各包目录（清单见
  `<STUDIO>/tools/blueprint-reader/VENDORED.md`）

```text
MIT License

Copyright (c) <year> <copyright holders — see the list above>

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
