# Scenario UE skills + ue-mcp 合入记录 / Scenario Unreal Skills and ue-mcp Merge Record

本文记录两个上游合入本 studio 的**来源、去向、转换、未吸收部分及原因、与既有规则的裁决、
以及跟进上游的方法**：

1. **Scenario 的 Unreal 专家 skill**（`scenario-labs/skills` 的 `skills/game-engines/unreal/`，10 个
   `scenario-unreal-*` skill 及其 Python 工具包）；
2. **ue-mcp**（`db-lyon/ue-mcp`，社区 MCP 服务器 + C++ 桥接插件）的 MCP 通道、6 个 skill，以及 agent 相关部分。

Provenance, destination map, transformations, what was left out and why, reconciliations and
re-sync procedure for both upstreams.

| 字段 | Scenario skills | ue-mcp |
|---|---|---|
| 上游仓库 | https://github.com/scenario-labs/skills | https://github.com/db-lyon/ue-mcp |
| 上游提交 | `5a7460b`（2026-10-29） | `6dbf59a`（2026-10-28；npm `ue-mcp` **1.4.11**） |
| 许可 | MIT，© 2026 Scenario Inc.（根 `LICENSE`）；Scenario 自述移植自 `edemaistre/unreal-expert-skills` v0.1 | MIT，© 2026 David Bingham |
| 上游形态 | 10 个 skill（1 个主 skill + 9 个专项），每个带 `references/`（procedures、expert-notes、critique、gui-paths、sources）与一个 `ue_<domain>.py` 模块；主 skill 的 `scripts/` 是共享工具包 | TypeScript MCP 服务器（`npx ue-mcp`）↔ 本地 WebSocket ↔ C++ 编辑器插件 `UE_MCP_Bridge`；30 个分类工具、2,114+ 动作；6 个 DeepSeek Harness skill；`init` 可选安装 PostToolUse 反馈 hook |
| 上游自述核实 | **在 Unreal 里一次都没跑过**（引擎未安装）；只跑过离线层（系统 Python + 假 `unreal` 模块，1,534 项检查在作者的构建工程里，不在仓库中）；目标 UE 5.8 / macOS Apple Silicon | 支持 UE 5.4–5.8（Windows）、5.6+（Linux / macOS）；`epic` 类需 5.8+；有自己的冒烟 / 自动化测试 |
| 合入日期 | 2026-10-30（studio `1.2.0+ue.3`） | 同左 |
| 合入方式 | 按 `/skill-hunt` 的 PARTIAL 规则：**整份保留为所属 skill 下的 `references/scenario-<domain>/` 文件夹**（不新建近义 skill、不新建 agent），机械转换路径与兄弟 skill 名，并补告示；Python 工具包原样放进 `<STUDIO>/tools/scenario-unreal/` | MCP 通道以**可选第二通道**接入（配置模板 + 安装参数 + 权限拒绝 + SessionStart 检查），6 个 skill 合进 `/ue5-mcp`、`/ue-niagara-effects`、`/ue-animation-system`；服务器与插件**不 vendor**，由 npm 按固定版本交付 |

用户的合入指示（2026-10-30）：把 scenario-labs/skills 里 UE 相关的内容合并提取到项目中；把
db-lyon/ue-mcp 的 MCP、skill、agent 等也移植；保留原始项目结构。

---

## 1. 去向 / Where each upstream piece went

### 1a. Scenario 的 10 个 Unreal skill

每个上游 skill 的 `SKILL.md` 正文成为 `overview.md`，其 `references/*.md` 原名保留；全部放在负责该领域的
studio skill 之下。领域 skill 的 `description`、`Activation`、`Verification Checklist`、`metadata`
同步更新，`<STUDIO>/studio-tests/skills/knowledge/<skill>.md` 各加一条手写用例。

| 上游 skill | 去向 | 归属 |
|---|---|---|
| `scenario-unreal-expert`（channels、expert loop、toolkit-map、ue-5.8-traps、python-reliability） | `/ue-editor-tools` `references/scenario-expert/` | `tools-programmer` |
| `scenario-unreal-pipeline-automation` | `/ue-editor-tools` `references/scenario-pipeline-automation/` | `tools-programmer` |
| `scenario-unreal-animation` | `/ue-animation-system` `references/scenario-animation/` | `ue-animation-specialist` |
| `scenario-unreal-cinematics` | `/ue-sequencer-cinematics` `references/scenario-cinematics/` | `technical-artist` |
| `scenario-unreal-gameplay` | `/ue-gameplay-framework` `references/scenario-gameplay/` | `unreal-specialist` |
| `scenario-unreal-materials` | `/ue-materials-rendering` `references/scenario-materials/` | `technical-artist` |
| `scenario-unreal-lighting-rendering` | `/ue-materials-rendering` `references/scenario-lighting-rendering/` | `technical-artist` |
| `scenario-unreal-performance` | `/ue-performance-optimization` `references/scenario-performance/` | `performance-analyst` |
| `scenario-unreal-vfx` | `/ue-niagara-effects` `references/scenario-vfx/` | `technical-artist` |
| `scenario-unreal-world-building` | `/ue-world-level-streaming` `references/scenario-world-building/`（`/ue-procedural-generation` 加一条指针） | `engine-programmer` |
| 10 个 `scripts/` 文件夹（`ue_env`、`ue_run`、`ue_remote`、`ue_review`、`ue_audit`、`ue_stat` + 各领域模块） | `<STUDIO>/tools/scenario-unreal/scenario-unreal-<domain>/scripts/`（保留家族布局：专项按 `../../scenario-unreal-expert/scripts` 找主工具包）+ `<STUDIO>/tools/scenario-unreal/` 下的 `LICENSE`、`README.md`、`port_from_upstream.py` 与 `tests/test_family_imports.py`（即 `<STUDIO>/tools/scenario-unreal/tests/test_family_imports.py`） | `tools-programmer` |

机械转换（`<STUDIO>/tools/scenario-unreal/port_from_upstream.py` 全部可复现）：

- 每个文件开头加 Provenance + **Engine: UNVERIFIED** + 本模板规则告示（`overview.md` 是完整版，其余文件是指向它的短版）。
- `scripts/…`、`<skills>/scenario-unreal-*/scripts` → `<STUDIO>/tools/scenario-unreal/scenario-unreal-<domain>/scripts/…`；`references/X.md` → `references/scenario-<domain>/X.md`。
- 兄弟 skill 名 `scenario-unreal-<d>` → `` `/<studio skill>` (scenario-<d>) ``。
- 上游「缺兄弟 skill 就用 `skill_get`（Scenario MCP）或让用户安装」那句（§5c (a) 类外来约定）→ 改为指向本模板的 reference 文件夹。
- 上游作者构建工程里的路径（`tests/code/…`、`tests/grading/…`、`notes/…`、`sources/…`）→ 前缀 `<upstream-build>/`，只作出处。
- `FIXUPS` 两处手工分诊：主 skill 的「各领域 `critique.md`」、一个漏了前缀的构建工程测试路径。
- `scenario-maya-*`、`scenario-blender-*`、`scenario-zbrush-*`、`scenario-3d` 保持原名，告示里注明是 Scenario 的 DCC skill（§5c (c) 类外部引用）。

### 1b. ue-mcp

| 上游内容 | 去向 |
|---|---|
| MCP 服务器接入（README、`docs/getting-started.md`、`config-file.md`、`configuration.md`、`feedback.md`、`plugins-guards.md`、`checkpoints.md`、`flows.md`、`troubleshooting.md`） | `/ue5-mcp` **§0b**（调用约定与工作室规则）+ `references/ue-mcp-server.md`（何时选它、要求、带工作室参数的安装、`ue-mcp.yml`、运维、安全边界） |
| `ue-mcp.yml` | 模板 `<STUDIO>/docs/templates/ue-mcp.yml`（`disable: [feedback]`、`checkpoints: on`、`nativeTools`、`context: micro`、`locking` 默认关） |
| `skills/ue-mcp-workflow` + `ue-mcp-epic-routing` + `ue-mcp-native-cpp` | `/ue5-mcp` `references/ue-mcp-workflow.md`（调用写法、状态检查、读→写→读回、无原生动作时的阶梯、Epic vs 原生路由表、原生 C++ 与代码管线的裁决） |
| `skills/ue-mcp-blueprint` | `/ue5-mcp` `references/ue-mcp-blueprint.md`（上游正文原样 + 本模板一节） |
| `skills/ue-mcp-niagara` | `/ue-niagara-effects` `references/ue-mcp-niagara.md`（同上） |
| `skills/ue-mcp-animation` | `/ue-animation-system` `references/ue-mcp-control-rig.md`（同上） |
| `init` 写 `.mcp.json` / 装反馈 hook / 拷 skill 的行为 | `<STUDIO>/hooks/detect-gaps.sh` **Check 0f**：报告 `ue-mcp` 条目、是否锁定版本、`Plugins/UE_MCP_Bridge` 与 `ue-mcp.yml` 是否存在、反馈是否关闭、`<STUDIO>/skills/` 里有没有 6 个副本、`<STUDIO>/settings*.json` 里有没有反馈 hook；只观察不改动 |
| `feedback` 工具 | `<STUDIO>/settings.json` 拒绝 `mcp__ue-mcp__feedback`（lean / full 策略下的工具名；micro 策略靠 `ue-mcp.yml` 的 `disable: [feedback]`） |
| `ue-mcp.local.yml`、`.ue-mcp/`（flow 的 git 快照） | `.gitignore` |

### 1c. Agent

两个上游都**没有可移植的 UE agent 定义**：

- ue-mcp 公开仓库没有 `<STUDIO>/agents/`。它的编辑器内 agent 属于付费、私有的 **UE-MCP Studio**（`db-lyon/ue-mcp-studio`），不在本仓库里。仓库里与 agent 行为相关的只有 6 个 skill（已合入）和 PostToolUse 反馈 hook（不吸收，见 §2）。
- Scenario 的 `<STUDIO>/agents/skill-files-reviewer.md`、`skill-tester.md` 与 `.agents/skills/skill-creator/agents/*` 是维护它自己 skill 仓库的工具（审 skill 文件、跑评测），与 UE 无关；本 studio 的等价物是 `/skill-test`、`/skill-improve`、`/studio-doctor`。

工作因此路由到既有 owner（上表「归属」列与 `ue-skill-map.md`）：MCP 通道与编辑器工具包归 `tools-programmer`，各领域 reference 归该领域 skill 的 owner。41 个 agent 不变。

## 2. 未吸收的上游内容 / Left out

| 上游内容 | 原因 |
|---|---|
| ue-mcp 的 TypeScript 服务器源码（`src/`，5.8 MB）与 C++ 桥接插件源码（`plugin/`，13 MB） | npm 包本身携带插件，`npx ue-mcp init` 把它部署进**游戏工程**的 `Plugins/UE_MCP_Bridge/`；`--pin` 让服务器与插件同版本前进。在模板里 vendor 一份会把 2,114 个动作冻结在一个版本、要自己维护一个分叉，而模板此时还没有 `.uproject`。需要源码级分叉时另行决定（仍可放 `tools/` 下，`<STUDIO>/tools/als-reconstruction/ALSAgentBridge` 是先例） |
| 已提交的根 `.mcp.json` | `.mcp.json` 由编辑器（Epic）或 `init`（ue-mcp）按本机工程路径生成，参数里是 `.uproject` 的绝对路径；模板里写死会在每个会话启动一个连不上的服务器 |
| PostToolUse 反馈 hook（`npx ue-mcp hook post-tool-use`）、`feedback(submit)`、`npx ue-mcp auth` | 往 `db-lyon/ue-mcp` 或插件仓库提 GitHub issue —— 协作规则 7「Nothing Goes Upstream」禁止。工具缺口写成 `/bug-report` 草稿，由用户提交 |
| `init` 拷进 `<STUDIO>/skills/` 的 6 个 skill 副本 | 已合入本 studio；副本会绕开路由、owner 与裁决同时触发（与 Epic 插件同理，见 `epic-ue-skills-plugin.md`）。安装用 `--no-skills` |
| ue-mcp 仓库自身的 `<STUDIO>/STUDIO.md`、`<STUDIO>/settings.json`（`defaultMode: bypassPermissions`）、release / handler-conventions / plugin-authoring 等开发文档、`tests/ue_mcp` 测试工程 | 是维护 ue-mcp 本身的规则；`bypassPermissions` 与本 studio 的先问后写相冲突 |
| ue-mcp 的 Neon Shrine 演示、`tool-reference.md`（882 KB） | 通过服务器的 `demo` 工具与 https://ue-mcp.com/docs/ 获取；参考文件只链过去 |
| Scenario 的非 UE 内容：Blender / Maya / ZBrush DCC skill、Unity / Godot / Roblox skill、`scenario-*` 生成类 skill（图像、视频、3D、音频，依赖 Scenario 平台） | 不在「UE 相关」范围。DCC skill 里「导出给 Unreal」的段落属于 DCC 一侧；接收一侧（导入、单位、轴向、sidecar）在 `scenario-pipeline-automation` 里 |
| Scenario 的仓库维护件（`.agents/skills/*`、`<STUDIO>/agents/*`、`scripts/`、CI 工作流、`skills.sh.json`、插件 marketplace） | 维护 Scenario 自己的 skill 仓库 |
| 上游作者构建工程（`tests/code/…` 的 1,534 项离线检查、`notes/`、`sources/` 原始资料） | 不在上游仓库里；只保留为 `<upstream-build>/` 出处。本仓库只有 `<STUDIO>/tools/scenario-unreal/tests/test_family_imports.py`（导入与家族布局） |

## 3. 裁决 / Reconciliations

| 冲突 | 裁决 |
|---|---|
| Scenario gameplay：「要不要 GAS」「ASC 放 Pawn（属性跨重生才放 PlayerState）」、UMG / `AddToViewport`、普通 Character 模板 | **Lyra 架构恒定**（`code-pipeline.md` § Lyra baseline）：Experience / PawnData、GameFeature、InputTag、CommonUI 层，GAS 走 Lyra 方式且 ASC 在 PlayerState。上游这些写法只作 Lyra 内的技法参考（告示 + 检查项 + 用例断言） |
| Scenario 的完成标准「数字 + 一张你看过的画面」 | 与 `run-and-observe.md` 一致并更严：玩家可见的改动要在 `production/qa/evidence/` 留截图 |
| Scenario 的 `BuildCookRun` / 工具包任务通过 | 门禁仍是 `/ue-build`（冷编辑器目标构建 + Automation 测试）；打包配方是打包，不是故事门禁 |
| Scenario 全部「not yet run in Unreal」 | 所有 `scenario-*` 文件夹标 **Engine: UNVERIFIED**，不进 Domain → Skill Loading Table；依赖前用 `/learn-engine-api` 对锁定引擎核实 |
| Scenario 以 macOS 为目标 | 工具包本身也解析 Windows / Linux 引擎路径；macOS 专属段落只在 Mac 上适用；本 studio 的 Python 调用写法（Windows 上 `py -X utf8`）见 `<STUDIO>/tools/scenario-unreal/README.md` |
| ue-mcp `ue-mcp-native-cpp`：`create_cpp_class` → `write_cpp_file` → `live_coding_compile` 即完成 | C++ 走代码管线（`/dev-story` 的实施计划审批、`code-root-resolution.md`、Lyra 基座）；`live_coding_compile` / `project(build)` 只是迭代，门禁是 `/ue-build`；`read_engine_header` 等只是 API 核实的证据，持久记录仍是 `/learn-engine-api` 快照 |
| ue-mcp `ue-mcp-workflow` 第 4 步「用 `feedback(submit)` 提 issue」 | 规则 7 禁止；改为 `/bug-report` 草稿，或按计划写 toolset / guard |
| ue-mcp 与 Epic 官方服务器并存 | 默认一个工程一个通道：5.8 且 Epic toolset 够用 → Epic（§0）；5.4–5.7 或需要 Epic 覆盖不到的能力 → ue-mcp（§0b）。两者都配时按 §0b 路由，同一步里不经两个服务器改同一资产 |
| ue-mcp 默认 `@latest` 每次启动拉新版本 | 安装用 `--pin`，版本升级是工程决定（本文 §4 记录 pin） |
| ue-mcp 动画 skill 的 QA 输出目录 `Saved/Codex/AnimationQA` | 保留上游路径并注明 `Saved/` 下任意目录均可（已 gitignore） |
| ue-mcp Blueprint：在普通父类上 `create` 蓝图 | 生产结构是 Lyra C++ 基类的纯数据子类；AnimBlueprint 不用 `AnimInstance` 父类新建，而是迁移已验证模板（`/ue5-mcp` §12.10） |

## 4. Pins 与跟进上游 / Pins and re-syncing

| 上游 | 当前 pin | 记在 |
|---|---|---|
| `scenario-labs/skills` | `5a7460b` | 本文抬头；每个 `scenario-*` 文件的 Provenance 行；`<STUDIO>/tools/scenario-unreal/README.md`；`port_from_upstream.py` 的 `UPSTREAM_COMMIT` |
| `db-lyon/ue-mcp`（npm `ue-mcp`） | `6dbf59a` / `1.4.11` | 本文抬头；`references/ue-mcp-*.md` 抬头；模板 `ue-mcp.yml` 与 `ue-mcp-server.md` §3 的安装命令 |

**Scenario：**

1. `git clone --depth 1 https://github.com/scenario-labs/skills <dir>`，`git -C <dir> diff 5a7460b -- skills/game-engines/unreal`。
2. 变化先过 `/skill-hunt` §5a（注入 / 越权 / 外传；脚本里只允许本机网络）。
3. `python3 -I <STUDIO>/tools/scenario-unreal/port_from_upstream.py <dir>/skills/game-engines/unreal .`（改 `UPSTREAM_COMMIT`）—— 重写 reference 文件夹并整体替换 `scripts/`。
4. 对新文件跑 §5c 死链分诊（脚本见 `/skill-hunt`，同时按仓库根、文件目录、skill 根解析）；新的 (a) 类加进 `FIXUPS`。
5. `python3 -I <STUDIO>/tools/scenario-unreal/tests/test_family_imports.py`；上游新增或改名领域 → 先改 `port_from_upstream.py` 的 `MAP` / `PRECEDENCE`，再更新本文 §1a 与 `ue-skill-map.md`。
6. 跑 `/studio-doctor`。

**ue-mcp：**

1. `git -C <dir> diff 6dbf59a -- skills docs/getting-started.md docs/config-file.md docs/configuration.md docs/feedback.md`。
2. `skills/` 的变化：三份原样正文的 reference（`ue-mcp-blueprint.md`、`ue-mcp-niagara.md`、`ue-mcp-control-rig.md`）替换「---」以下的上游正文，保留抬头与本模板一节；`ue-mcp-workflow.md` 是合并改写，逐条对照。
3. 新增 skill → 按 §1b 选所属 skill，并把名字加进 `detect-gaps.sh` Check 0f 的列表与 `ue-mcp-server.md` §3。
4. 新的 `init` 参数、会写进 `<STUDIO>/` 的新行为、新的「往外发」能力 → 先按规则 7 与先问后写裁决，再更新模板与 §0b.4。
5. 升 pin：改模板与 `ue-mcp-server.md` 的版本号、本文 §4 表；跑 `/studio-doctor` 与 `/skill-test static ue5-mcp`。

## 5. 上游许可 / Upstream licenses

两个上游都以 MIT 发布。Scenario 的 reference 与脚本是**原文移植**（机械转换见 §1a），保留出处：
每个文件的 Provenance 行、`<STUDIO>/tools/scenario-unreal/LICENSE` 与本文 §6（上游 `LICENSE` 原文）、各 skill 的
`metadata.provenance` / `upstream-license`。ue-mcp 的三份原样 reference 在「---」以下保留上游正文，
`ue-mcp-server.md` 与 `ue-mcp-workflow.md` 是改写；版权声明见各文件抬头与 `/ue5-mcp` 的
`metadata.upstream-license`，许可全文见 §6。两个上游都未附 `NOTICE` 文件。

## 6. 上游许可全文 / Upstream licenses (full text)

### scenario-labs/skills (`LICENSE` @ `5a7460b`; also `<STUDIO>/tools/scenario-unreal/LICENSE`)

```text
MIT License

Copyright (c) 2026 Scenario Inc.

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

### db-lyon/ue-mcp (`LICENSE` @ `6dbf59a`)

```text
MIT License

Copyright (c) 2026 David Bingham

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
