<p align="center">
  <img src="icon.svg" width="72" height="72" alt="UE Studio 工作流图标">
</p>

<h1 align="center">面向 DeepSeek Harness 的 UE Studio 工作流</h1>

<p align="center">
  一个 DSH 插件包，可将 DeepSeek Harness 会话变成 Unreal Engine 5 游戏工作室。
  <br>
  162 个技能 · 49 个角色代理 · 1 个根预设 · 可选的 Unreal MCP 连接
</p>

<p align="center"><a href="README.md">English</a> · <b>简体中文</b></p>

---

UE Studio 移植自 Claude Code Game Studios 工作室的 Unreal 版，以**官方 DSH 插件包格式**打包。它通过本仓库的插件索引分发，而非 DeepSeek 的官方插件目录。

根预设为 **UE Studio**。它让工作室技能以斜杠命令的形式可用，为主代理提供一套可用的工作室角色设定，并允许其将工作委派给 49 个具名角色预设。技能所依赖的辅助脚本、文档、模板、引擎参考、Unreal 工具和 MCP 扩展源码均打包在插件的 `studio/` 目录下。

## 安装

要求：

- DSH `0.3.0-rc.2`（支持代理预设的 Web 或 Desktop profile）。
- 运行 DSH 的主机上已安装 Git（插件索引会从固定的 Git 提交安装）。
- 在 Windows 上，工作室的 POSIX 辅助脚本需要 Git Bash。
- Python 3，用于工作室的辅助脚本和工具。
- Node.js 20+，用于 Unreal MCP 安装器，以及随包提供且使用 Node 的工具。
- Unreal Engine 5.4–5.8，用于 Unreal 侧工具。

### 通过插件索引安装（推荐）

1. 在 DSH 中打开 **插件**，并在实验性插件下启用 **自定义插件索引**。
2. 打开 **发现** → **添加索引源**，然后输入：

   ```text
   https://raw.githubusercontent.com/AdaSeraph/DS-UE-Workflow-plugin/main/index.json
   ```

3. 从索引中安装 **UE Studio 工作流**。索引会从本仓库的固定提交安装该插件包。
4. 启动一个**新会话**，并选择 **UE Studio** 代理预设。现有会话会保留各自当前的预设；插件不会更改默认预设。

### 从本地检出安装

克隆本仓库，然后使用 **插件** → **添加插件** 并选择检出目录。本地目录以链接方式接入，因此后续 `git pull` 更新会在下一次组合（composition）时生效。

本包是一个 DSH 插件包；它不会在 `.claude/` 中放置任何文件，也不要求安装 Claude Code。

## 首次运行

1. 在 **UE Studio** 预设中新建会话，并运行 `/start`。如果缺少 `project.yaml`，该技能可以在询问后根据随包提供的起始配置创建它；未经批准，不会写入其他项目文件。
2. 运行 `/setup-engine unreal 5.8`，以固定项目所用的引擎和参考。
3. 随时运行 `/help`，查找下一步工作流。
4. 使用 `/settings` 查看或更改工作室偏好设置。

移植版中的 162 个技能均可由用户调用，因此会出现在 `/` 建议中。原始工作室的参数提示保留在每个技能的头部信息和元数据中。

## 代理

49 张源代理卡片会转换为 49 个 DSH 代理预设，外加根预设：

- 根预设：`ue-studio` — **UE Studio**。
- 角色预设：`ue-studio-<role>`，例如 `ue-studio-creative-director`、`ue-studio-lead-programmer`、`ue-studio-unreal-specialist`。
- 根预设的 `subagent` 工具通过 `agent_preset` 暴露角色预设。工作室说明中指定 Claude 风格 `subagent_type` 的内容，会直接映射到 `agent_preset: ue-studio-<role>`。
- 声明使用 Agent 工具的 5 个源角色可以继续委派：`technical-director`、`technical-artist`、`lead-programmer`、`unreal-specialist` 和 `anim-blueprint-architect`。委派深度上限为 3，与 director → lead → specialist 的层级结构一致。

你也可以直接在某个角色预设中启动会话。完整名单是有意全部展示的；如果 49 个角色预设对你的工作流来说过多，可以编辑本地插件包副本，以获得更精简的选择。

角色预设会挂载每个源角色所需的官方 DSH 工具包（文件、搜索、shell、Web、技能，以及在允许时使用的 subagent）。`disallowedTools` 通过省略相应的工具包来生效。工作室通用的角色与运行时指引由插件的上下文部分提供，不会在 49 份副本中重复。

Claude 专属的模型层级（`opus`/`sonnet`/`haiku`）、`maxTurns` 和项目级代理记忆在 DSH 中没有直接对应项，也不会被强制执行。模型层级仍记录在 `studio/agents/` 的角色卡片中。

## 运行时与 CLI 辅助工具

转换后的技能会调用工作室的 POSIX shell 辅助脚本。运行时位于已安装的插件包内：

- `studio/skills/` — 162 个 DSH 技能文件。
- `studio/agents/` — 供参考和跨技能链接使用的角色卡片。
- `studio/docs/`、`studio/workflow-docs/`、`studio/rules/` — 工作室文档与规则。
- `studio/scripts/`、`studio/hooks/`、`studio/tools/` — CLI 辅助脚本、校验辅助工具和 Unreal 侧工具。
- `studio/engine-reference/` — 随包提供的 UE 5.3–5.8 引擎参考。
- `studio/templates/project.yaml` — 起始项目配置。

每个工作室预设都会注入一段提示词，向代理提供运行时的绝对路径。在转换后的说明中，`<STUDIO>` 就指该路径。DSH shell 环境还提供 `DSH_UE_STUDIO_ROOT`：

```bash
# bash
bash "$DSH_UE_STUDIO_ROOT/scripts/project-state.sh"
```

```powershell
# PowerShell
bash "$env:DSH_UE_STUDIO_ROOT/scripts/project-state.sh"
```

运行时属于已安装数据。在项目工作中请将其视为只读；插件维护请使用源仓库。过去会读取 `.claude/...` 路径的 shell 辅助脚本，现在会从运行时解析框架资产；而 `design/`、`production/`、`docs/`、`project.yaml` 及其他项目文件仍保留在工作区内。

现在，一些 Claude Code 行为被有意改为显式操作：

- 技能加载时，其以 `!` 开头的 shell 前置段不会自动运行。转换后的技能包含一个 **DSH preflight** 块；请用 shell 工具运行该命令并使用其输出。
- `$ARGUMENTS` 会被替换为一条指令，要求解读调用参数。
- `allowed-tools` 仅作为元数据记录，不会按技能强制执行。DSH 的权限与审批，以及角色所挂载的工具，共同决定工具是否可用。
- Claude hooks 和拒绝规则列表未启用。它们的辅助脚本随包提供，供参考或手动使用，但不会注册为自动 hooks。请使用 DSH 的沙箱与审批设置实施强制约束。

运行时不会将自身复制到项目中，项目也不需要 `.claude/` 目录树。核心技能与辅助脚本的路径转换使用 DSH 运行时；部分可选源码维护工具仍保留其原始仓库假设。工作室预设不会加载 `CLAUDE.md`；适配后的工作室章程承载于根预设中，项目指令则使用 `AGENTS.md`。

插件包不包含 `studio/tools/**/node_modules`。诸如 `blueprint-reader` 的可选工具需先按其随包清单安装依赖才能使用；核心技能运行时不依赖这些可选包。

## Unreal MCP

MCP 默认关闭，需主动启用。插件包会在 Host 配置中插入两个已禁用的 DSH MCP 服务器条目：

| DSH 条目 ID | 服务器名称 | 传输方式 | 端点 |
|---|---|---|---|
| `ue-studio-mcp-unreal` | `unreal-mcp` | Streamable HTTP | `http://127.0.0.1:8000/mcp` |
| `ue-studio-mcp-animloco` | `animloco` | Streamable HTTP | `http://127.0.0.1:8017/mcp` |

启动 Unreal Editor 及其 MCP 服务器，然后在 **插件** 中启用对应的条目。DSH 会以通常的 `mcp__<serverName>__*` 名称暴露其工具。如果你使用其他 Epic 服务器端口或代理，请改为在 DSH 的 MCP 设置中添加一个等效服务器。

`ue-mcp` 和 `anim-dump` 需要针对具体项目的命令和路径。它们没有在本插件中被硬编码为服务器条目。工作室的 `/setup-mcp` 技能会安装 Unreal 侧通道，并告知你需要添加哪个 DSH MCP 服务器条目。Unreal 安装器不再写入 `.mcp.json`；它将自身状态保存在 `$DSH_HOME/ue-studio-mcp-installer-state.json` 下。继承而来的文档中对 `.mcp.json` 和 `/mcp` 的引用是 Claude Code 的历史用法，并非 DSH 指令。

Unreal 侧的 MCP 扩展插件以纳入版本跟踪的源码形式随包提供，而非作为 DSH 工具：

- `studio/tools/unreal-plugins/VibeUE/`
- `studio/tools/unreal-plugins/BlueprintDumpTool/`
- `studio/tools/unreal-plugins/AnimLoco/`
- `studio/tools/anim-dump/`（用于 `chongdashu/unreal-mcp` 的扩展/补丁程序）

它们仍是 Unreal Editor 插件，因为 Unreal C++ 插件无法作为 DSH 宿主插件运行。在 DSH 移植版中，AnimLoco 默认会被复制到项目中，而不是通过目录联接（junction）指向已安装的插件数据。Unreal 安装器在每次写入前都会询问；请先执行它的 `--dry-run` 计划。本地 MCP 端点和 Unreal 插件源码保留了原有的安全注意事项：本地 MCP 服务器没有身份验证，并且能够修改编辑器状态。

## 转换内容

| 源 | 本插件包中的对应内容 |
|---|---|
| 162 个技能目录 | 162 个使用文件系统技能提供器的 DSH 技能 |
| 49 张 Claude 代理卡片 | 根 `ue-studio` 预设 + 49 个 `ue-studio-<role>` 预设 |
| Claude 斜杠命令 / 动态技能内容 | `/` 技能；preflight shell 命令改为显式执行；参数从调用中读取 |
| `.claude/scripts`、`.claude/hooks`、`.claude/docs`、规则、模板 | 位于 `studio/` 下并做了路径适配的 DSH 运行时 |
| UE 引擎参考 | `studio/engine-reference/` |
| `.mcp.json` | 已禁用的 DSH MCP 服务器条目，外加针对项目特定通道的配置说明 |
| VibeUE、BlueprintDumpTool、AnimLoco、anim-dump | 随包提供的 Unreal 插件源码和适配后的安装器；不会作为 DSH 插件加载 |

源码树在提交 `39466ca5d3767b3a203c83dede276c8933919db4` 处截取了快照（该仓库目前标注了 162 个技能目录和 49 个代理文件，但部分上游文字仍写作 161 和 48）。工作树中未提交的 AnimLoco 源码改动被有意排除在外。

详细的字段与路径映射请参见 [CONVERSION.md](CONVERSION.md)，源版本请参见 [UPSTREAM.md](UPSTREAM.md)，归属信息请参见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

## 限制与已知缺口

- Claude hooks、会话启动时的自动校验、按技能强制执行 `allowed-tools`、自动选择模型层级以及按代理区分的记忆，均未迁移为运行时行为。
- 技能的动态 preflight 现在需要由模型执行。部分转换后的说明文字可能仍会提到“解析后的值”或“配置块”；应以 DSH preflight 块为准。
- 用于操作原始 Claude 仓库布局的维护工作流角色预设被保留供参考，但可能需要检出插件源码。本包自带的测试检查的是 DSH 插件包；`/studio-doctor` 已针对 DSH 布局做了适配。
- Unreal MCP 安装器中依赖具体项目的通道（`ue-mcp`、`anim-dump`）在安装后仍需要手动配置 DSH MCP 服务器条目。只有固定端点的通道是预先声明的。
- 49 个角色预设全部预先声明。如果预设选择器中的预设过多，可以在本地变体中移除团队不使用的角色。
- DSH 尚未达到 1.0。本插件包将 `engines.dsh` 固定为 `^0.3.0-rc.2`；如果 DSH 更改预设或插件包名称，就需要发布新的插件版本。
- 源仓库包含用于维护 Claude Code 工作室的工具。保留这些工具是为了追溯来源，并供需要它们的工作流使用；它们并不保证此宿主机上已安装 Claude Code。

## 仓库布局

```text
package.json                 DSH 插件包清单
index.js / context.js        运行时环境注册与预设提示词上下文
cordis.patch.yml             Host 配置行：运行时 + 可选的 MCP 服务器
presets/                     根预设与角色代理预设
studio/                      转换后的运行时与 Unreal 工具
locale/                      插件标题与描述（en、zh）
docs/                        详细文档与预览图
index.json                   DSH 插件索引
scripts/build.py             可复现的快照转换
tests/                       结构、路径、预设与脚本检查
```

## 开发

```sh
python scripts/build.py --source /path/to/Claude-Code-Game-Studios
python tests/test_bundle.py
```

`build.py` 通过 `git archive` 读取固定的提交，从不读取工作树，并重新生成 `studio/` 和 `presets/`。生成的文件已被提交，因此无需 Python 或源仓库也能安装本插件包。测试对构建后的目录树只做只读检查。

贡献应保留上游归属信息并遵守 DSH schema 规则。不要添加安装时脚本，也不要添加仅因插件安装就运行的网络调用；运行时插件有意只注册一个 shell 环境变量。上下文部分只在工作室预设内注册一个提示词段落。

## 许可证

本转换与 DSH 集成采用 MIT 许可证。原始工作室由 Donchitos 以 MIT 许可证授权；请参见 [LICENSE](LICENSE) 和 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。插件包中保留的第三方技能和 Unreal 插件许可证仍适用于这些文件。

UE Studio 并非 DeepSeek 官方插件，也与 Epic Games 没有关联。Unreal Engine 是 Epic Games 的商标。
