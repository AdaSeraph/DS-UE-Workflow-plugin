<p align="center">
  <img src="icon.svg" width="72" height="72" alt="UE Studio 工作流图标">
</p>

<h1 align="center">面向 DeepSeek Harness 的 UE Studio 工作流</h1>

<p align="center">
  一个 DSH 插件包（<strong>v2.0.0</strong>，Snapshot v4），可将 DeepSeek Harness 会话变成 Unreal Engine 5 游戏工作室。
  <br>
  169 个技能 · 52 个角色代理（8 个可委派） · 1 个根预设 · 3 条可选 HTTP MCP 连接 + stdio 配置 CLI
</p>

<p align="center"><a href="README.md">English</a> · <b>简体中文</b> · <a href="docs/CLI-WORKFLOW.zh-CN.md">CLI 开发流程指南</a></p>

---

UE Studio 是对 `AdaSeraph/Claude-Code-Game-Studios`（`main` @ `ec31413a5fffbe2ba1cb1066751a54332b1cc03f`）的全量 DSH 转换版本，以**官方 DSH 插件包格式**（`engines.dsh: ^0.3.0-rc.2`）打包。它通过本仓库的插件索引分发，而非 DeepSeek 官方插件目录。

根预设为 **UE Studio**，可将全部 **169** 个工作室技能暴露为斜杠命令，并将工作委派给 **52** 个具名角色预设（其中 **8** 个可继续委派）。辅助脚本、独立 CLI 护栏、适配后的 `studio-tests/`、文档、模板、引擎参考、Unreal 工具及 MCP 扩展源码均打包在 `studio/` 目录下。

> **全流程 CLI 指南：** 详见 [docs/CLI-WORKFLOW.zh-CN.md](docs/CLI-WORKFLOW.zh-CN.md)（[English](docs/CLI-WORKFLOW.md)），包含阶段 0–7 的完整 CLI 使用步骤与全量 CLI → 技能 / 代理 / MCP / 触发方式交叉引用矩阵。
> 由 `scripts/gen_cli_workflow_doc.py` 基于仓库实时元数据可重复生成（`tests/test_bundle.py` 自动执行 `--check` 校验）。

## 安装

要求：

- DSH `^0.3.0-rc.2`（支持代理预设的 Web 或 Desktop profile）。
- 主机已安装 Git（插件索引从固定 Git 提交安装）。
- Windows 上工作室 POSIX 辅助脚本需要 Git Bash。
- Python 3，用于辅助脚本、AnimLoco CLI 与测试套件。
- Node.js 20+（CI 使用 22），用于 Unreal MCP 安装器 / `dsh-config` CLI 与随包 Node 工具。
- Unreal Engine 5.4–5.8，用于 Unreal 侧工具。

### 通过插件索引安装（推荐）

1. 在 DSH 中打开 **插件**，在实验性插件下启用 **自定义插件索引**。
2. 打开 **发现** → **添加索引源**，输入：

   ```text
   https://raw.githubusercontent.com/AdaSeraph/DS-UE-Workflow-plugin/main/index.json
   ```

3. 从索引安装 **UE Studio 工作流**。索引从本仓库固定提交安装插件包。*（维护提示：发布合并提交合入 `main` 后，请在包提交上重新运行 `python3 -B scripts/make_index.py`，使 `index.json` 精确固定该发布提交 SHA，而非合并前提交。）*
4. 启动**新会话**并选择 **UE Studio** 代理预设。现有会话保持原有预设；插件不会修改默认预设。

### 从本地检出安装

克隆本仓库后，使用 **插件** → **添加插件** 选择检出目录。本包不会在 `.claude/` 中放置任何文件，也不要求安装 Claude Code。

## 首次运行

1. 在 **UE Studio** 预设中新建会话，运行 `/start`。若缺少 `project.yaml`，该技能会在询问后根据 `studio/templates/project.yaml` 创建；未经批准不会写入其他项目文件。
2. 运行 `/setup-engine unreal 5.8`，在 `AGENTS.md` 中固定项目引擎版本与参考。
3. 随时运行 `/help` 查找下一步工作流，或运行 `/studio-doctor` 检查 DSH 运行时（动态读取 `studio/manifest.json` 计数）。
4. 使用 `/settings` 查看或更改工作室偏好设置。

全部 169 个技能均可由用户通过 `/` 调用。68 个带上游 shell 前置段的技能已转为显式 **DSH preflight** 命令块。

## 代理

**52** 张源代理卡片转换为 52 个 DSH 角色预设及 1 个根预设：

- 根预设：`ue-studio` — **UE Studio**。
- 角色预设：`ue-studio-<role>`，例如 `ue-studio-creative-director`、`ue-studio-lead-programmer`、`ue-studio-als-blueprint-architect`、`ue-studio-gasp-blueprint-architect`。
- 根预设的 `subagent` 工具通过 `agent_preset` 暴露角色预设（`maxDepth: 3`）。
- **8** 个声明 `Agent` 工具并挂载 `tool-subagent` 的委派角色：`als-blueprint-architect`、`als-gasp-blueprint-architect`、`anim-blueprint-architect`、`gasp-blueprint-architect`、`lead-programmer`、`technical-artist`、`technical-director` 和 `unreal-specialist`。
- 每个角色预设末尾都会附加结构化 `## DSH Runtime Constraints` 段落，如实记录上游 `model`、`maxTurns`、`memory`、`isolation`、`disallowedTools: Bash`（通过省略 `tool-bash`/`tool-pwsh` 落实）以及按技能 `Bash(...)` 白名单限制，不输出不受支持的 YAML 字段。

## 运行时、独立 CLI 护栏与 `studio-tests/`

运行时位于 `studio/`：

- `studio/skills/` — **169** 个 DSH 技能（含 Snapshot v4 ALS/GASP/形态学泛化技能）。
- `studio/agents/` — **52** 张角色卡片。
- `studio/hooks/` — **19** 个兼容 DSH 的独立 CLI 护栏脚本（纯 Claude 宿主的 `settings.json`、`settings.local.json`、`statusline.sh` 已在 v2.0.0 **移除**）。
- `studio/scripts/` — **34** 个适配 DSH 的 CLI 辅助脚本（引号保护环境变量，移除插件根目录回退）。
- `studio/studio-tests/` — 已适配 DSH 布局（`AGENTS.md`、`catalog.yaml` 含 **221** 份规范，覆盖 169 技能 + 52 代理，零漂移）。
- `studio/docs/`、`studio/workflow-docs/`（含 `P0_TRACEABILITY_MATRIX.md` 与 `DOCS-CONVENTIONS.md`）、`studio/rules/`、`studio/templates/`、`studio/engine-reference/`。
- `studio/upstream-docs/` — 原样保留的 MIT 上游历史文件（`LICENSE`、`CHANGELOG.md`、`UPGRADING.md`、`CONTRIBUTING.md`、`SECURITY.md`）。
- `studio/tools/` — `anim-build/`、`mcp/`、`blueprint-reader/`（保留 PR #1 `htmlparser2@12.0.0` / `domutils@4.1.2`，不打包 `node_modules/`）、`anim-dump/`、`als-reconstruction/`、`migration/`、`scenario-unreal/`、`ue-ecosystem/`、`ue-specifiers/`、`unreal-plugins/`（`VibeUE`、`BlueprintDumpTool`、`AnimLoco`）。

```bash
# bash
bash "$DSH_UE_STUDIO_ROOT/scripts/project-state.sh"
bash "$DSH_UE_STUDIO_ROOT/hooks/validate-animloco-mcp.sh" --command "UnrealEditor.exe Game.uproject -ModelContextProtocolPort=8017"
```

```powershell
# PowerShell
bash "$env:DSH_UE_STUDIO_ROOT/scripts/project-state.sh"
```

`validate-animloco-mcp.sh` 强制校验隔离后的 AnimLoco MCP 端口范围 `8011..8029`（拦截 `8000` 及越界端口），并支持 `--command` 参数。

## Unreal MCP

MCP 默认关闭，需按需启用。`cordis.patch.yml` 预声明了**三条**已禁用的 Streamable HTTP 服务器行：

| DSH 条目 ID | 服务器名称 | 传输方式 | 端点 |
|---|---|---|---|
| `ue-studio-mcp-unreal` | `unreal-mcp` | Streamable HTTP | `http://127.0.0.1:8000/mcp` |
| `ue-studio-mcp-animloco` | `animloco` | Streamable HTTP | `http://127.0.0.1:8017/mcp` |
| `ue-studio-mcp-als-bridge` | `als-agent-bridge` | Streamable HTTP | `http://127.0.0.1:8012/mcp` |

依赖本机路径的 stdio 通道（`ue-mcp`、`anim-dump`、`unreal-mcp-proxy`）及自定义端口可通过重写后的 `setup-mcp.sh dsh-config` 生成（绝不写入 `.mcp.json`）：

```bash
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" --help
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" status --project /path/to/Game.uproject
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" dsh-config --format yaml --project /path/to/Game.uproject
```

安装器仅将自身状态记录在 `$DSH_HOME/ue-studio-mcp-installer-state.json`。本地 MCP 服务无鉴权且可修改编辑器状态，部署前请先执行 `--dry-run`。

## 保留的仓库改进与边界说明

- **PR #1（`domutils` 升级）**：`scripts/overrides/tools/blueprint-reader/{package.json,package-lock.json}` 在每次重建后保留 `htmlparser2@12.0.0`、`domutils@4.1.2` 和 `dom-serializer@3.2.0`；仍不打包 `node_modules/`。
- **PR #2（`.agents/environment.json`）**：完整保留。
- **DSH `^0.3.0-rc.2` 诚实边界**：`index.js` 仅通过 `ctx.shellEnv` 注册 `DSH_UE_STUDIO_ROOT`，不挂载未经验证的 `tools/pre-execute` 监听器；`studio/hooks/*.sh` 以独立 CLI 护栏方式运行。
- **不模拟的宿主行为**：按技能 `allowed-tools`、自动模型层级、`maxTurns` 和按代理记忆以 `## DSH Runtime Constraints` 文档化说明，而非宿主自动拦截。
- 详见 [docs/CLI-WORKFLOW.zh-CN.md](docs/CLI-WORKFLOW.zh-CN.md)（[English](docs/CLI-WORKFLOW.md)）、[CONVERSION.md](CONVERSION.md)、[UPSTREAM.md](UPSTREAM.md)、[CHANGELOG.md](CHANGELOG.md) 与 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

## 开发与验证

```sh
python3 -B scripts/build.py --source /path/to/Claude-Code-Game-Studios
python3 -B scripts/gen_cli_workflow_doc.py --check
python3 -B tests/test_bundle.py
python3 -B scripts/make_index.py --check
```

`scripts/build.py` 通过 `git archive` 读取固定的 `ec31413a5fffbe2ba1cb1066751a54332b1cc03f` 提交，依次调用 `convert_hooks_and_scripts.py`、`convert_studio_tests.py` 和 `convert_tools_and_mcp.py`，叠加 `scripts/overrides/`，并重新生成 `studio/`、`presets/` 与 `THIRD_PARTY_NOTICES.md`。

`tests/test_bundle.py` 从 `studio/manifest.json` 动态读取全部数量，运行“零 Claude 残留门禁”（附反空洞自测），校验 PR #1/#2、`cordis.patch.yml`、`studio-tests/catalog.yaml`、Python AST / `bash -n` / `node --check`、离线工具测试套件*（注：`test_clean_hub_p0_gates.py` 中 11 个测试有 3 个在 Linux 缺少 Windows `ROUND_A_DIR` 时空洞通过，其余 8 个合成 P0 测试均执行真实断言）*、`setup-mcp.sh` / `dsh-config`，以及在含空格临时目录中验证独立 hooks。

## 反馈与建议

欢迎每一位使用 UE Studio 的朋友反馈体验和问题，这将直接帮助我持续调整和迭代插件。欢迎前往 [GitHub Issues](https://github.com/AdaSeraph/DS-UE-Workflow-plugin/issues)（[新建 Issue](https://github.com/AdaSeraph/DS-UE-Workflow-plugin/issues/new)）提交：

- Bug 反馈与运行时 / 脚本报错
- 工作流、CLI 或 MCP 的使用体验与痛点
- DSH 转换遗留问题（例如异常路径、命令或提示词）
- 新功能、技能、代理或文档改进建议

为了让问题更容易复现和定位，提交时建议附上（如适用）：

- 插件版本（如 `v2.0.0` 或提交 SHA）
- DSH 版本
- 操作系统与 Shell（Linux / macOS / Windows Git Bash 或 PowerShell）
- Unreal Engine 版本
- 涉及的 MCP 通道（如适用）
- 复现步骤，以及预期结果与实际结果
- 脱敏后的 `/studio-doctor` 输出（请**不要**粘贴 Token 或私有凭据）

## 许可证

本转换与 DSH 集成采用 MIT 许可证。原始工作室由 Donchitos 以 MIT 许可证授权，详见 [LICENSE](LICENSE) 与 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。原有限制声明技能的公开授权已由 AdaSeraph 于 2026-12-15 确认。

UE Studio 并非 DeepSeek 官方插件，也与 Epic Games 没有关联。Unreal Engine 是 Epic Games 的商标。
