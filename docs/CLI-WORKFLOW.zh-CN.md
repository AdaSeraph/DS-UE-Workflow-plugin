# UE Studio CLI 开发流程与交叉引用指南

<p align="center"><a href="CLI-WORKFLOW.md">English</a> · <b>简体中文</b> · <a href="../README.zh-CN.md">README</a></p>

> **插件包：** `@adaseraph/dsh-ue-studio` **`v2.0.0`** · **DSH：** `^0.3.0-rc.2` · **上游提交：** `ec31413a5fffbe2ba1cb1066751a54332b1cc03f`
>
> 本文档由 `scripts/gen_cli_workflow_doc.py` 基于仓库实时文件确定性生成（`studio/manifest.json`、`package.json`、`cordis.patch.yml`、`studio/docs/workflow-skill-map.md`、`studio/skills/*/`、`studio/agents/*.md`、`presets/*.patch.yml`）。运行 `python3 -B scripts/gen_cli_workflow_doc.py --check` 校验零漂移。

## 目录

- [覆盖率总览](#覆盖率总览)
- [1. 快速环境准备](#1-快速环境准备)
- [2. 端到端开发流程 CLI 步骤与方法（阶段 0–7）](#2-端到端开发流程-cli-步骤与方法阶段-07)
- [3. 全量 CLI → 技能 / 代理 / MCP / 触发方式矩阵](#3-全量-cli--技能--代理--mcp--触发方式矩阵)
- [4. 反向索引（MCP 通道、可委派代理、技能 → CLI）](#4-反向索引mcp-通道可委派代理技能--cli)

## 覆盖率总览

| 指标 | 实时统计 | 数据来源 |
|---|---|---|
| 技能总数 / 含 DSH preflight | 169 / 68 | `studio/manifest.json` |
| 角色代理 / 可委派代理 | 52 / 8 | `studio/manifest.json` |
| `studio-tests` 规范数（技能 + 代理） | 221 (169 + 52) | `studio/studio-tests/catalog.yaml` |
| 预声明 HTTP MCP 行 | 3 | `cordis.patch.yml` |
| MCP 安装与配置 CLI | 5 | `studio/tools/mcp/` |
| AnimLoco / `anim-build` 根脚本 | 10 | `studio/tools/anim-build/*.py` |
| `anim-build` 分组模块（`intake` / `build` / `recipes` / `tests`） | 12 / 89 / 2 py + 7 json / 16 | `studio/tools/anim-build/` |
| `blueprint-reader` CLI | 7 | `studio/tools/blueprint-reader/` |
| `anim-dump` CLI 与测试 | 10 + 3 | `studio/tools/anim-dump/` |
| `als-reconstruction` 脚本与测试 | 55 | `studio/tools/als-reconstruction/` |
| 迁移 / 场景 / 生态 / 说明符 / unrealxu CLI | 1 + 21 + 3 + 4 + 5 | `studio/tools/` |
| `studio-doctor` CLI | 3 | `studio/skills/studio-doctor/*.sh` |
| 独立 CLI 护栏钩子 | 19 | `studio/hooks/*.sh` |
| 辅助脚本（含 `yaml-get.awk`） | 34 | `studio/scripts/*` |
| 仓库维护与测试 CLI | 8 | `scripts/`, `tests/` |
| **第 3 节逐行建档 CLI 条目 / 含分组脚本总计** | **133 / 307** | dynamic scan |
| 被 CLI 交叉引用的唯一技能数 | 97 | scanned across `studio/skills/*/` |
| 被直接引用 / 经工作流映射可达的唯一代理数 | 1 / 52 | body scan vs `workflow-skill-map.md` |

- `package.json` 的 `files` 是否包含 `"docs"`：**`是`**。
- `blueprint-reader` PR #1 固定版本（不打包 `node_modules/`）：`htmlparser2@12.0.0`、`domutils@4.1.2`、`dom-serializer@3.2.0`。
- **DSH 运行时诚实边界：** `index.js` 仅通过 `ctx.shellEnv` 注册 `DSH_UE_STUDIO_ROOT`，**不**挂载自动事件监听；`studio/hooks/*.sh` 全部作为**独立 CLI 护栏脚本**运行（手动、git hook、CI 或显式 shell 调用）。旧版纯宿主配置与状态栏脚本已在 `v2.0.0` 移除；各代理的 `model`、`maxTurns`、`memory`、`isolation`、`disallowedTools` 说明均写在对应角色预设的 `## DSH Runtime Constraints` 段落中。

## 1. 快速环境准备

### 环境变量与优先级

| 变量 | 用途 | Shell 语法 / 优先级 |
|---|---|---|
| `DSH_UE_STUDIO_ROOT` | 随包 `studio/` 运行时绝对路径（由 `index.js` `ctx.shellEnv` 注册） | Bash：`"$DSH_UE_STUDIO_ROOT/..."`；PowerShell：`"$env:DSH_UE_STUDIO_ROOT/..."` |
| `DSH_PROJECT_DIR` | 独立护栏钩子可选的游戏工程根目录 | 优先级：`--project-root <dir>` > `DSH_PROJECT_DIR` > `$PWD`（不向上查找） |
| `DSH_HOME` | 存放 MCP 安装器账本（`$DSH_HOME/ue-studio-mcp-installer-state.json`）的目录 | 默认 `~/.dsh` |
| `CCGS_SOURCE` | `scripts/build.py` 读取上游仓库检出的可选环境变量 | 可被 `--source <path>` 覆盖 |
| `PYTHONDONTWRITEBYTECODE` | 设为 `1`（或传 `python3 -B`），避免在仓库内生成 `__pycache__` / `.pyc` | 建议所有离线检查启用 |

### 必备工具与工程文件

- **工具链：** Git、DSH `^0.3.0-rc.2`、Bash（Windows 需 Git Bash）、Python 3 + PyYAML（PR #2 `.agents/environment.json` 会在缺少时自动安装 `pyyaml`）、Node.js 20+（CI 使用 22）、可选 `jq`，以及用于 Unreal 侧工具的 Unreal Engine 5.4–5.8。
- **工程指令与配置文件：**
  - `AGENTS.md` — 工程级指令与引擎版本固定（通过 `@deepseek-ai/dsh-agent-instructions` 加载）。
  - `AGENTS.local.md` — 个人未提交覆盖项（可从 `"$DSH_UE_STUDIO_ROOT/docs/AGENTS-local-template.md"` 复制）。
  - `project.yaml` / `project.local.yaml` — 主配置存储，经由 `yaml-helper.sh resolve_config` 解析。
  - `cordis.patch.yml` 与 `setup-mcp.sh dsh-config` — `cordis.patch.yml` 预声明可确定参数的禁用 HTTP MCP 行；`dsh-config` 负责按需生成本机路径 stdio 通道与自定义端口配置。

```bash
# 检查本地工具链（bash / Git Bash）
git --version && bash --version && node --version && python3 --version
printf "DSH_UE_STUDIO_ROOT=%s\n" "${DSH_UE_STUDIO_ROOT:-<unset>}"
```

```powershell
# Windows PowerShell：经由 Git Bash 运行 POSIX 脚本
bash "$env:DSH_UE_STUDIO_ROOT/scripts/project-state.sh"
```

## 2. 端到端开发流程 CLI 步骤与方法（阶段 0–7）

### 阶段 0 — 环境与工作室健康检查

在 **UE Studio** 预设（`ue-studio`）新建会话，运行 `/studio-doctor` 并执行只读检查：

```bash
# 对照 manifest.json 动态校验运行时结构、格式、索引、连线与工作区缺口
bash "$DSH_UE_STUDIO_ROOT/skills/studio-doctor/doctor.sh" structure
bash "$DSH_UE_STUDIO_ROOT/skills/studio-doctor/doctor.sh" format
bash "$DSH_UE_STUDIO_ROOT/skills/studio-doctor/doctor.sh" index
bash "$DSH_UE_STUDIO_ROOT/skills/studio-doctor/doctor.sh" wiring
bash "$DSH_UE_STUDIO_ROOT/hooks/detect-gaps.sh" --project-root "$PWD"
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" status
```

### 阶段 1 — 工程初始化、引擎版本固定与配置

在 DSH 中运行 `/start`、`/setup-engine unreal 5.8`、`/settings` 或 `/adopt`。对应底层 CLI：

```bash
# 解析当前项目配置（绝不回退到插件目录）
bash "$DSH_UE_STUDIO_ROOT/hooks/yaml-helper.sh" --project-root "$PWD" resolve_config --keys workflow,rigor,engine_values

# 检查项目状态及 project.yaml / AGENTS.md 一致性
bash "$DSH_UE_STUDIO_ROOT/scripts/project-state.sh" --root "$PWD"
bash "$DSH_UE_STUDIO_ROOT/scripts/project-coherence.sh"

# 预览并更新配置或项目阶段
bash "$DSH_UE_STUDIO_ROOT/scripts/config-set.sh" modes.rigor standard --dry-run --root "$PWD"
bash "$DSH_UE_STUDIO_ROOT/scripts/set-stage.sh" "Systems Design" --dry-run

# 旧工程迁移（默认 dry-run）
bash "$DSH_UE_STUDIO_ROOT/tools/migration/merge-local-extensions.sh" --from /path/to/old-checkout
bash "$DSH_UE_STUDIO_ROOT/scripts/migrate-v1-config.sh"
```

### 阶段 2 — MCP 通道与 `dsh-config` YAML/JSON 生成

MCP 默认关闭、按需启用。`cordis.patch.yml` 预声明了以下三条已禁用的 Streamable HTTP 行：

| DSH 条目 ID | `serverName` | 传输方式 | 端点 URL | 默认状态 |
|---|---|---|---|---|
| `ue-studio-mcp-unreal` | `unreal-mcp` | `streamable-http` | `http://127.0.0.1:8000/mcp` | 禁用 (`disabled: true`) |
| `ue-studio-mcp-animloco` | `animloco` | `streamable-http` | `http://127.0.0.1:8017/mcp` | 禁用 (`disabled: true`) |
| `ue-studio-mcp-als-bridge` | `als-agent-bridge` | `streamable-http` | `http://127.0.0.1:8012/mcp` | 禁用 (`disabled: true`) |

配合 `/setup-mcp` 与 `/ue5-mcp`（或直接运行 CLI）安装 Unreal 侧插件、将账本记录到 `$DSH_HOME/ue-studio-mcp-installer-state.json`，并为依赖本机路径的 stdio 通道（`ue-mcp`、`anim-dump`、`unreal-mcp-proxy`）或 `8011..8029` 自定义端口生成 DSH YAML/JSON：

```bash
# 1. 查看现状与默认安装计划（务必先 --dry-run）
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" status --project /path/to/Game.uproject
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/install-studio-mcp.sh" --dry-run --project /path/to/Game.uproject

# 2. 按批准列表安装（UE 5.8+: epic,vibeue,blueprint-dump,animloco；5.4-5.7: ue-mcp,blueprint-dump）
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" install --project /path/to/Game.uproject --channels epic,vibeue,blueprint-dump,animloco --copy

# 3. 向 stdout 输出 DSH Cordis patch YAML 或 Settings JSON（不写文件）
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" dsh-config --format yaml --project /path/to/Game.uproject --channels all
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" dsh-config --format json --project /path/to/Game.uproject --channels ue-mcp,anim-dump --host-dir /path/to/unreal-mcp
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" dsh-config --format yaml --project /path/to/Game.uproject --channels epic --proxy --engine /path/to/UE_5.8
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" dsh-config --format yaml --channels animloco,als-agent-bridge --animloco-port 8019 --als-port 8013

# 直接调用纯 Node.js 标准库后端
node "$DSH_UE_STUDIO_ROOT/tools/mcp/lib/dsh-mcp-config.mjs" --help
node "$DSH_UE_STUDIO_ROOT/tools/mcp/lib/mcp-json.mjs" uproject-status /path/to/Game.uproject ModelContextProtocol VibeUE AnimLoco
```

> **安全提示：** 本地 MCP 服务无鉴权且可修改实时编辑器状态。写入前先执行 `--dry-run`，保持工程受 Git 管理，并避免运行 `VibeUE.GenerateAgentConfig`（它会写入旧版指令文件名而非 DSH 的 `AGENTS.md`）。

### 阶段 3 — 设计、架构与生产辅助脚本

`studio/scripts/` 遵循“**只输出观察，不下结论**”原则（`STUDIO.md` § Context Management）：

```bash
# 设计与评审检查（供 /design-review、/map-systems、/review-all-gdds、/gate-check 调用）
bash "$DSH_UE_STUDIO_ROOT/scripts/gdd-structure-check.sh" design/gdd/combat.md
bash "$DSH_UE_STUDIO_ROOT/scripts/review-scope.sh"
bash "$DSH_UE_STUDIO_ROOT/scripts/review-receipts.sh" hash design/gdd/combat.md
bash "$DSH_UE_STUDIO_ROOT/scripts/registry.sh"

# 架构与 ADR 依赖（/architecture-review、/create-epics、/create-stories、/dev-story）
bash "$DSH_UE_STUDIO_ROOT/scripts/adr-status.sh"
bash "$DSH_UE_STUDIO_ROOT/scripts/adr-dep-graph.sh"
bash "$DSH_UE_STUDIO_ROOT/scripts/artifact-check.sh"
bash "$DSH_UE_STUDIO_ROOT/scripts/inputs-check.sh"

# 故事、会话状态与质量/债务统计（/sprint-status、/story-done、/asset-audit、/smoke-check）
bash "$DSH_UE_STUDIO_ROOT/scripts/story-status.sh"
bash "$DSH_UE_STUDIO_ROOT/scripts/story-facts.sh" --lint
bash "$DSH_UE_STUDIO_ROOT/scripts/session-state.sh"
bash "$DSH_UE_STUDIO_ROOT/scripts/asset-scan.sh"
bash "$DSH_UE_STUDIO_ROOT/scripts/content-count.sh"
bash "$DSH_UE_STUDIO_ROOT/scripts/code-markers.sh"
bash "$DSH_UE_STUDIO_ROOT/scripts/bug-stats.sh"
bash "$DSH_UE_STUDIO_ROOT/scripts/debt-register.sh"

# C++ UHT 反射说明符离线检查（/ue-cpp-foundations、/ue-k2node-custom-nodes）
python3 -B "$DSH_UE_STUDIO_ROOT/tools/ue-specifiers/check_specifiers.py" Source/MyGame
```

### 阶段 4 — 玩法与 AnimLoco Snapshot v4 蒸馏流水线

隔离端口硬约束：**必须使用 `8011..8029`**（AnimLoco 默认 `8017`，源/目标/H 桥接使用 `8011`/`8012`/`8013`，**禁止**使用默认 `8000`）。建议先加 `--dry-run` 检查解析出的 `PARAMS` 与 `--may-write` 范围。

```bash
# 1. 部署 AnimLoco 插件（DSH 推荐 --copy）并加锁编译模块
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/sync_animloco_plugin.py" --hosts /path/to/HostProject --plugins AnimLoco --copy
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/safe_ubt_build.py" --project /path/to/Game.uproject --engine /path/to/UE_5.8 --port 8017 --module AnimBuildRuntime --module AnimBuildEditor

# 2. 导出纯净原始 FBX（隔离端口）并导入 CleanHub
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" export-raw --source uefn --port 8011
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" export-raw --source als --port 8012
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" export-raw --source gaspals-overlays --port 8013
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" export-raw --source gaspals-ragdoll --port 8013
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" import-raw --project /path/to/CleanHub.uproject --port 8017

# 3. 摄取 -> 蒸馏通用配方 -> 重建 / 扩展 -> 一键构建 CleanHub（--force）
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" intake --project /path/to/CleanHub.uproject --port 8017 --out /path/to/intake --dry-run
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" distill --arch gasp --project /path/to/CleanHub.uproject --port 8017 --dry-run
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" build-clean-hub --project /path/to/CleanHub.uproject --port 8017 --target all --arch all --force --dry-run
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" extend --arch als --project /path/to/CleanHub.uproject --target-root /Game/_AnimBuild/Human_ALS --spec "$DSH_UE_STUDIO_ROOT/tools/anim-build/recipes/extensions/als-slide.ext.json" --force --port 8017 --dry-run

# 4. Snapshot v4 聚焦验证、Gate 2/3/4 审计、最终报告与 golden manifest
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" verify --run --mode snapshot-v4 --only Human_GASP,Human_ALS,Human_ALS-GASP --project /path/to/CleanHub.uproject --port 8017 --dry-run
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" audit-clean-hub --project /path/to/CleanHub.uproject --port 8017 --require-cold-boot --dry-run
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" report-final --mode snapshot-v4 --project /path/to/CleanHub.uproject --doctor-rc 0 --dry-run
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" golden --port 8017 --output /path/to/v4-golden.json

# 5. 无头 AnimBP/Chooser 导出与结构差异对比（anim-dump）
bash "$DSH_UE_STUDIO_ROOT/tools/anim-dump/headless/run-headless.sh" --engine /path/to/UE_5.8 --project /path/to/Game.uproject
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-dump/dump_diff.py" anim expected.txt actual.txt
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-dump/dump_diff.py" chooser expected.json actual.json
```

**随包配方与能力扩展（`studio/tools/anim-build/recipes/`）：**

| 配方 / 扩展文件 | 类型 | 用途 |
|---|---|---|
| `studio/tools/anim-build/recipes/als-gasp-universal.recipe.json` | 主配方 / 规范 | Zero-path-coupling, cross-species universal true-hybrid recipe combining a GASP Motion Matching + Warping + Traversal propulsion base with native UAnimLayerInterface linked overlay layers and 100% engine-native LayeredBoneBlend upper-domain isolation plus TwoBoneIK weapon grip. |
| `studio/tools/anim-build/recipes/als-universal.recipe.json` | 主配方 / 规范 | Zero-path-coupling, cross-species universal semantic recipe distilled from ALS V4 state-machine, curve-driven, multi-overlay, foot-locking, and smooth-camera architecture. Includes automatic kinematic curve inversion for raw external sequences lacking pre-baked ALS curves. |
| `studio/tools/anim-build/recipes/biped_traversal_specs.json` | 主配方 / 规范 | 双足攀越蒙太奇 / MotionWarping 规格（34 个蒙太奇条目） |
| `studio/tools/anim-build/recipes/extensions/als-gasp-combat-overlay.ext.json` | 扩展 (`.ext.json`) | Layered combat combo and aiming overlay extension for the ALS-GASP hybrid architecture. Runs combo montages and aim transitions strictly inside the overlay domain rooted at @overlay.root using native LayeredBoneBlend, keeping the GASP Motion Matching propulsion domain and PoseHistory uncontaminated. |
| `studio/tools/anim-build/recipes/extensions/als-slide.ext.json` | 扩展 (`.ext.json`) | Official ALS-standard capability extension injecting a pure external Slide animation into the native Grounded state machine with bidirectional compound boolean transition ASTs and an engine-native ActorComponent (BPC_ALS_SlideAction). |
| `studio/tools/anim-build/recipes/extensions/gasp-traversal-and-slide.ext.json` | 扩展 (`.ext.json`) | Standard GASP extension recipe for Sprint, Slide (entry/loop/exit pose groups), and MotionWarping Traversal (Hurdle, Vault, Mantle, Climb). |
| `studio/tools/anim-build/recipes/gasp-universal.recipe.json` | 主配方 / 规范 | Zero-path-coupling, cross-species universal semantic recipe distilled from GASP Motion Matching architecture. |

### 阶段 5 — 独立 CLI 护栏钩子

在手动命令、git hooks 或 CI 中调用 `"$DSH_UE_STUDIO_ROOT/hooks/"`。项目目录解析优先级为 `--project-root <dir>` > `DSH_PROJECT_DIR` > `$PWD`（绝不回退到插件目录）：

```bash
# AnimLoco 端口隔离护栏（支持 --command 与 stdin JSON；0=放行，2=拦截）
bash "$DSH_UE_STUDIO_ROOT/hooks/validate-animloco-mcp.sh" --command "UnrealEditor.exe Game.uproject -ModelContextProtocolPort=8017"
printf '{"tool_input":{"command":"UnrealEditor.exe Game.uproject -ModelContextProtocolPort=8017"}}' | bash "$DSH_UE_STUDIO_ROOT/hooks/validate-animloco-mcp.sh"

# 缺口检测、会话启动摘要与配置解析
bash "$DSH_UE_STUDIO_ROOT/hooks/detect-gaps.sh" --project-root "$PWD"
bash "$DSH_UE_STUDIO_ROOT/hooks/session-start.sh" --project-root "$PWD"
bash "$DSH_UE_STUDIO_ROOT/hooks/yaml-helper.sh" --project-root "$PWD" resolve_config --keys workflow,rigor

# 提交/推送/读写/资产/注册表/产物/技能变更护栏（stdin JSON）
printf '{"tool_input":{"command":"git commit -m \"feat: example\""}}' | bash "$DSH_UE_STUDIO_ROOT/hooks/validate-commit.sh" --project-root "$PWD"
printf '{"tool_input":{"file_path":"design/gdd/combat.md"}}' | bash "$DSH_UE_STUDIO_ROOT/hooks/validate-read.sh" --project-root "$PWD"
printf '{"tool_input":{"file_path":"project.yaml"}}' | bash "$DSH_UE_STUDIO_ROOT/hooks/validate-write.sh" --project-root "$PWD"
```

### 阶段 6 — 验证与离线测试

```bash
# 工作室健康检查与连线校验（配套 studio-tests/AGENTS.md + catalog.yaml）
bash "$DSH_UE_STUDIO_ROOT/skills/studio-doctor/doctor.sh" all
bash "$DSH_UE_STUDIO_ROOT/skills/studio-doctor/gen-wiring.sh" --check

# 3 个 Snapshot v4 离线 AnimLoco 测试套件（使用 python3 -B 避免 __pycache__）
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/tests/test_stage0_foundation.py"
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/tests/test_m1_wrappers_and_cli.py"
python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/tests/test_clean_hub_p0_gates.py"

# 其他离线工具测试套件
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/tests/test-setup-mcp.sh"
bash "$DSH_UE_STUDIO_ROOT/tools/anim-dump/tests/test-chooser-t3d.sh"
bash "$DSH_UE_STUDIO_ROOT/tools/anim-dump/tests/test-dump-diff.sh"
bash "$DSH_UE_STUDIO_ROOT/tools/anim-dump/tests/test-resolve-enums.sh"
python3 -B "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/tests/test_gates.py"

# 仓库级全量验证（manifest 计数、零残留门禁、AST、bash -n、node --check、冒烟与文档漂移检测）
python3 -B tests/test_bundle.py
node tests/js_smoke.mjs
```

> **Linux 基线透明披露：** `test_clean_hub_p0_gates.py` 共含 11 个测试方法——8 个在 Linux 上执行真实合成 P0 断言，另有 **3/11** 在缺少 Windows `ROUND_A_DIR`（`D:\AnmationBP\AnimDistillCleanHub\Saved\AnimLoco\round_a`）时于 Linux 空洞通过。
> **`studio-tests/` 清单：** `studio/studio-tests/AGENTS.md` 与 `catalog.yaml` 追踪 **221** 份规范（169 个技能 + 52 个代理），由 `tests/test_bundle.py` 校验零漂移。

### 阶段 7 — 上游同步、重建与发布

```bash
# 从固定上游提交可重复全量重建
python3 -B scripts/build.py --source /path/to/upstream-checkout

# 仅重建角色预设（字节幂等）
python3 -B scripts/build.py --presets-only

# 重新生成并校验本 CLI 工作流文档
python3 -B scripts/gen_cli_workflow_doc.py
python3 -B scripts/gen_cli_workflow_doc.py --check

# 仅包维护时使用：重新生成 studio/docs/skills-index.json（会写入文件，非只读检查）
bash "$DSH_UE_STUDIO_ROOT/skills/studio-doctor/gen-index.sh"

# 校验 / 更新插件索引 index.json
python3 -B scripts/make_index.py --check
python3 -B scripts/make_index.py --expect-commit <40-hex-release-sha>
```

> **发布提交固定提醒：** 在包提交完成后（以及合并进 `main` 的最终发布提交上）务必重新运行 `python3 -B scripts/make_index.py`，使 `index.json` 精确固定发布提交 SHA 而非合并前 SHA。

## 3. 全量 CLI → 技能 / 代理 / MCP / 触发方式矩阵

> **引用判定说明（严禁臆造）：**
> - **引用/触发技能：** `studio/skills/<skill>/` 下任意文本文件（`*.md`、`*.sh`、`*.py`、`*.mjs`、`*.js`）精确匹配该脚本文件名或路径键。
> - **直接引用代理：** 角色卡片（`studio/agents/<role>.md`）在自动生成的 `## Studio Commands` 页脚*之上*的正文中提及该脚本。页脚中的维护链接（`doctor.sh wiring`、`setup-mcp.sh`）单独标注，避免误报为代理主动调用。
> - 无直接技能/代理引用的独立工具或维护脚本统一标注 `—`。

### 3.1 MCP 与安装器 CLI（`studio/tools/mcp/`）

| CLI 脚本 / 路径 | 子命令与参数（源码校验） | 引用/触发技能 | 直接引用代理 | MCP 通道 | 触发/使用方式 |
|---|---|---|---|---|---|
| `studio/tools/mcp/setup-mcp.sh` | subcmds: `status`, `dsh-config`, `epic`, `ue-mcp`, `uemcp`, `vibeue`, `blueprint-dump`, `bpdump`, `anim-dump`, `animloco`, `install`, `remove`; flags: `--project`, `--port`, `--als-port`, `--animloco-port`, `--engine`, `--version`, `--format`, `--proxy`, `--ue`, `--channels`, `--with-anim-dump`, `--copy` (+5) | `/setup-engine`, `/setup-mcp`, `/studio-doctor`, `/ue-editor-tools`, `/ue-mcp-skill-sync`, `/ue5-mcp` | — *（12 个代理的 `## Studio Commands` MCP 行提及）* | `als-agent-bridge`, `anim-dump`, `animloco`, `blueprint-dump`, `ue-mcp`, `unreal-mcp`, `vibeue` | 手动 CLI / `/setup-mcp`；生成 DSH YAML/JSON（`dsh-config`），绝不写入旧版客户端配置；内部调用方：`hooks/detect-gaps.sh` |
| `studio/tools/mcp/install-studio-mcp.sh` | flags: `--with-anim-dump`, `--dry-run`, `--yes`, `--copy`, `--junction`, `--ue`, `--channels`, `--project`, `--animloco-port`, `--format` | `/ue5-mcp` | — | `anim-dump`, `animloco`, `blueprint-dump`, `ue-mcp`, `unreal-mcp`, `vibeue` | 转发至 `setup-mcp.sh install`（UE 5.8+：epic、vibeue、blueprint-dump、animloco；5.4–5.7：ue-mcp、blueprint-dump） |
| `studio/tools/mcp/lib/dsh-mcp-config.mjs` | flags: `--format`, `--project`, `--channels`, `--proxy`, `--port`, `--als-port`, `--animloco-port`, `--host-dir`, `--engine`, `--pin-file`, `--state`, `--ue-mcp-version`, `--platform`, `--arch` | — | — | `als-agent-bridge`, `anim-dump`, `animloco`, `ue-mcp`, `unreal-mcp` | 由 `setup-mcp.sh dsh-config` 调用的纯 Node.js 标准库后端；向 stdout 输出 YAML/JSON |
| `studio/tools/mcp/lib/mcp-json.mjs` | subcmds: `uproject-status`, `uproject-enable`, `uproject-disable`, `mcp-list`, `mcp-get`, `mcp-set`, `mcp-remove`; flag: `--dry-run` | — | — | `als-agent-bridge`, `anim-dump`, `animloco`, `ue-mcp`, `unreal-mcp` | 由 `setup-mcp.sh` 调用的 JSON 辅助工具，维护 `.uproject` 与 `$DSH_HOME/ue-studio-mcp-installer-state.json` |
| `studio/tools/mcp/tests/test-setup-mcp.sh` | offline bash test suite | — | — | — | 由 `tests/test_bundle.py` 与 CI 运行的离线 bash 测试套件 |

### 3.2 AnimLoco / `anim-build` CLI、分组模块与测试（`studio/tools/anim-build/`）

#### 根目录入口脚本

| CLI 脚本 / 路径 | 子命令与参数（源码校验） | 引用/触发技能 | 直接引用代理 | MCP 通道 | 触发/使用方式 |
|---|---|---|---|---|---|
| `studio/tools/anim-build/animloco_cli.py` | top: `--port`; subcmds (22): `status`, `launch`, `build`, `deploy-plugin`, `editor`, `build-plugin`, `intake`, `distill`, `reconstruct`, `extend`, `export-raw`, `import-raw`, `build-clean-hub`, `bootstrap-clean-hub`, `scaffold-sandbox`, `inject-combo`, `synthesize`, `verify`, `audit-clean-hub`, `report-final`, `golden`, `manifest`; nested: `editor {start\|stop\|status}` | `/ue-animation-system`, `/ue-animation-transition-math`, `/ue5-mcp` | — | `animloco` | Snapshot v4 多端口主 CLI（`8011..8029`；`--dry-run` 离线可用，实时步骤需 UE 编辑器） |
| `studio/tools/anim-build/editor_port_Guard.py` | subcmds: `start`, `stop`, `status` | `/ue5-mcp` | — | `animloco` | AnimLoco 编辑器隔离端口启动与保护辅助脚本（`8011..8029`） |
| `studio/tools/anim-build/extract_v4_golden.py` | flags: `--output`, `-o`, `--check` | — | — | `animloco` | 提取或 `--check` v4 golden manifest（需连接实时编辑器 MCP 端口） |
| `studio/tools/anim-build/mcp_client.py` | module / positional args | — | — | `animloco`, `unreal-mcp` | 供 `anim-build` 构建/验证脚本导入的 Python HTTP MCP 客户端库 |
| `studio/tools/anim-build/run_editor.py` | flags: `--may-write`, `--params`, `--url` | — | — | `animloco` | 通过 MCP 在编辑器内执行 Python 脚本（`--port`） |
| `studio/tools/anim-build/safe_ubt_build.py` | flags: `--engine`, `--project`, `--target`, `--module`, `--modules`, `--port`, `--lock-dir`, `--host-lock`, `--dll`, `--wait-timeout`, `--poll-seconds`, `--retries`, `--retry-delay`, `--extra-arg` | `/ue-gasp-rebuild`, `/ue5-mcp` | — | `animloco` | 带全局/宿主锁与编辑器退出等待的 UBT 串行编译封装；内部调用方：`hooks/validate-animloco-mcp.sh` |
| `studio/tools/anim-build/sync_animloco_plugin.py` | flags: `--hosts`, `--all`, `--plugins`, `--all-plugins`, `--junction`, `--copy` | `/ue5-mcp` | — | `animloco`, `blueprint-dump`, `vibeue` | 部署 `AnimLoco`/`BlueprintDumpTool`/`VibeUE` 插件（DSH 推荐 `--copy`） |
| `studio/tools/anim-build/traversal_synthesizer.py` | flags: `--output`, `--port`, `--forward-axis`, `--reverse`, `--tolerance-cm`, `--pretty` | `/ue-procedural-terrain-animation` | — | — | 通过 `animloco_cli.py synthesize` 调用的离线攀爬/翻越几何合成器 |
| `studio/tools/anim-build/verify_w03_pie_als.py` | flags: `--url` | — | — | — | ALS W03 基准的实时 PIE 验证脚本 |
| `studio/tools/anim-build/verify_w03_pure_als.py` | module / positional args | — | — | — | 纯 ALS W03 验证脚本（编辑器/MCP） |

#### `intake/` 模块

| 分组目录 | 数量 | 脚本列表 | 引用技能 | 直接引用代理 |
|---|---|---|---|---|
| `studio/tools/anim-build/intake` | 12 | `action_rules.py`, `agreement.py`, `camera_states.py`, `classify_anims.py`, `decide.py`, `editor_side.py`, `graph_digest.py`, `graph_dump.py`, `intake.py`, `overlay_layout.py`, `profile_rig.py`, `report.py` | — | — |

#### `build/` 模块（按架构分组）

| 分组目录 | 数量 | 脚本列表 | 引用技能 | 直接引用代理 |
|---|---|---|---|---|
| `studio/tools/anim-build/build` | 39 | `abp_controlrig_editor.py`, `als_editor.py`, `build_als.py`, `build_attack.py`, `build_character.py`, `build_chooser.py`, `build_mm.py`, `build_overlays.py`, `build_playable.py`, `build_posesearch.py`, `build_procedural.py`, `character_editor.py`, `chooser_editor.py`, `compare_capture.py`, `compare_hands.py`, `compare_picks.py`, `compare_rigs.py`, `compare_runs.py`, `crouch_turn_probe.py`, `footprint_check.py`, `held_check.py`, `jitter.py`, `judge_layering.py`, `layering.py`, `leg_twist.py`, `locomotor_editor.py`, `mm_abp_editor.py`, `montage_editor.py`, `net_test.py`, `overlay_editor.py`, `overlay_sets.py`, `pie_editor.py`, `pie_test.py`, `posesearch_editor.py`, `prepare_showcase_maps.py`, `rig_shape_editor.py`, `runtime_host_editor.py`, `verify_w01_editor.py`, `w01_pure_suite.py` | — | — |
| `studio/tools/anim-build/build/als_gasp_native` | 8 | `ab_pie_benchmark_alsgasp.py`, `audit_all_gates.py`, `introspect_gaspals.py`, `stage1_data_and_curves.py`, `stage2_interfaces_and_layers.py`, `stage3_main_abp_native.py`, `stage4_character_native.py`, `stage5_ab_map.py` | — | — |
| `studio/tools/anim-build/build/als_native` | 18 | `ab_pie_benchmark_als.py`, `audit_all_gates.py`, `inspect_slide_import.py`, `introspect_als_v4.py`, `patch_abp_conduits_and_ik.py`, `patch_camera_third_person.py`, `patch_parity_polish.py`, `patch_stage3_fixes.py`, `refresh_overlay_curves.py`, `stage0_import_slide.py`, `stage1_als_data_curves.py`, `stage2_als_abp.py`, `stage2b_als_abp_k2.py`, `stage3_als_character_and_camera.py`, `stage3b_bind_abp_to_char.py`, `stage4_extend_slide.py`, `stage5_ab_map.py`, `stage5b_setup_map.py` | — | — |
| `studio/tools/anim-build/build/clean_hub` | 14 | `ab_parity_all_frame.py`, `anim_parity_scenarios.py`, `audit_final_clean_hub.py`, `build_clean_hub_map.py`, `build_creature_matrix.py`, `build_hub_widget.py`, `build_human_matrix.py`, `clean_room_matrix_pie_gate.py`, `export_raw_als.py`, `export_raw_gaspals_overlays.py`, `export_raw_gaspals_ragdoll.py`, `export_raw_uefn.py`, `generate_final_report.py`, `import_all_raw_inputs.py` | `/ue5-mcp` | — |
| `studio/tools/anim-build/build/gasp_native` | 7 | `ab_pie_benchmark.py`, `stage1_data_posesearch.py`, `stage2_abp_native.py`, `stage2b_abp_k2.py`, `stage3_character_native.py`, `stage3b_character_k2.py`, `stage4_ab_map.py` | — | — |
| `studio/tools/anim-build/build/levels` | 3 | `add_capture_cam_editor.py`, `ref_level_editor.py`, `slope_level_editor.py` | — | — |

#### `recipes/schema.py` 与配方校验

| CLI 脚本 / 路径 | 子命令与参数（源码校验） | 引用/触发技能 | 直接引用代理 | MCP 通道 | 触发/使用方式 |
|---|---|---|---|---|---|
| `studio/tools/anim-build/recipes/schema.py` | module / positional args | — | — | `animloco` | 零路径耦合语义槽位与 `@clip(...)` 查询校验器 |

#### `tests/*.py` 测试分类

| 分类 | 数量 | 测试脚本 | 说明 |
|---|---|---|---|
| 离线纯 Python 单元/冒烟测试 | 6 | `test_codex_01_gasp_core.py`, `test_codex_02_gasp_parkour.py`, `test_intake.py`, `test_layering.py`, `test_m1_wrappers_and_cli.py`, `test_stage0_foundation.py` | 可直接 `python3 -B` 离线运行（无需 Unreal Editor） |
| 离线 + Windows 基线依赖测试 | 1 | `test_clean_hub_p0_gates.py` | 共 11 个测试方法；其中 8 个执行合成 P0 断言，3 个在缺少 Windows `ROUND_A_DIR` 时在 Linux 上空洞通过 |
| 需实时 Unreal Editor 测试 | 9 | `_build_w04_fixture.py`, `_pie_hot_swap.py`, `test_animloco_cross_host.py`, `test_animloco_in_editor.py`, `test_codex_02_gasp_parkour_in_editor.py`, `test_codex_03_als_full.py`, `test_codex_04_linked_layers.py`, `test_codex_05_gaspals_hybrid.py`, `test_codex_06_mover_gas.py` | 源码导入 `unreal`，仅在编辑器会话中运行 |

### 3.3 其他工具 CLI 与测试

#### `blueprint-reader`（`studio/tools/blueprint-reader/` — 不打包 `node_modules/`；PR #1 固定 `htmlparser2@12.0.0`、`domutils@4.1.2`、`dom-serializer@3.2.0`）

| CLI 脚本 / 路径 | 子命令与参数（源码校验） | 引用/触发技能 | 直接引用代理 | MCP 通道 | 触发/使用方式 |
|---|---|---|---|---|---|
| `studio/tools/blueprint-reader/scripts/install-skill.mjs` | `[codex\|dsh\|both] [--allow-system-drive]` | `/ue-uasset-forensics` | — | `blueprint-reader` | 独立技能安装器（需本地执行 `npm ci --ignore-scripts`；不随包分发 `node_modules`） |
| `studio/tools/blueprint-reader/web/build.mjs` | no flags (bundles `dist/`) | — | — | — | 通过 esbuild 构建浏览器版（需本地执行 `npm ci --ignore-scripts`） |
| `studio/tools/blueprint-reader/scripts/read-blueprint.mjs` | `<file\|URL> [more files...] [options]` | `/ue-uasset-forensics` | — | `blueprint-reader` | 离线蓝图图解析与精简摘要 CLI（不随包分发 `node_modules`） |
| `studio/tools/blueprint-reader/scripts/fetch-blueprint.mjs` | module (`fetchBlueprint(input)`) | — | — | — | BlueprintUE 链接抓取模块（不随包分发 `node_modules`） |
| `studio/tools/blueprint-reader/scripts/native-parity.mjs` | `<paired-dump.json>` | — | — | — | 对比原生 `dump_blueprint_graph` JSON 与配对剪贴板文本 |
| `studio/tools/blueprint-reader/scripts/serve.mjs` | local HTTP reader server | — | — | — | 交互式 Blueprint Reader 本地 HTTP 服务 |
| `studio/tools/blueprint-reader/helper/build.mjs` | no flags (builds fetch helper) | — | — | — | 通过 esbuild 构建抓取辅助服务（不随包分发 `node_modules`） |

#### `anim-dump`（`studio/tools/anim-dump/`）

| CLI 脚本 / 路径 | 子命令与参数（源码校验） | 引用/触发技能 | 直接引用代理 | MCP 通道 | 触发/使用方式 |
|---|---|---|---|---|---|
| `studio/tools/anim-dump/dump_diff.py` | subcmds: `anim`, `chooser` | `/ue-gasp-motion-matching-data`, `/ue5-mcp` | — | `anim-dump`, `blueprint-dump` | 离线对比 AnimBP 导出文本与 Chooser JSON 结构差异 |
| `studio/tools/anim-dump/headless/chooser_t3d_to_md.py` | `[--enums <dir>] <file.t3d>` | — | — | — | AnimBP / Chooser 导出辅助脚本 |
| `studio/tools/anim-dump/headless/dump_animbp_graphs.py` | module / positional args | — | — | — | AnimBP / Chooser 导出辅助脚本 |
| `studio/tools/anim-dump/headless/export_anim_assets.py` | module / positional args | — | — | — | AnimBP / Chooser 导出辅助脚本 |
| `studio/tools/anim-dump/headless/run-headless.sh` | flags: `--engine`, `--project`, `--out`, `--roots`, `--script` | `/ue-gasp-motion-matching-data` | — | `anim-dump`, `blueprint-dump` | 无头 UE commandlet 封装，运行 `export_anim_assets.py` 或 `dump_animbp_graphs.py` |
| `studio/tools/anim-dump/mcp-extension/Python/anim_dump_tools.py` | module / positional args | — | — | — | AnimBP / Chooser 导出辅助脚本 |
| `studio/tools/anim-dump/mcp-live/mcp_distill.py` | flags: `--out`, `--url`, `--roots`, `--skip`, `--no-dump`, `--classes` | — | — | — | AnimBP / Chooser 导出辅助脚本 |
| `studio/tools/anim-dump/mcp-live/mcpc.py` | module / positional args | — | — | — | AnimBP / Chooser 导出辅助脚本 |
| `studio/tools/anim-dump/mcp-live/resolve_enums.py` | module / positional args | — | — | — | AnimBP / Chooser 导出辅助脚本 |
| `studio/tools/anim-dump/patch-host.mjs` | `<unreal-mcp clone> [--dry-run]` | — | — | `anim-dump` | 针对 `chongdashu/unreal-mcp` 克隆的锚点幂等补丁器（由 `setup-mcp.sh anim-dump` 调用） |
| `studio/tools/anim-dump/tests/test-chooser-t3d.sh` | offline bash test suite | — | — | — | 离线 bash 测试套件 |
| `studio/tools/anim-dump/tests/test-dump-diff.sh` | offline bash test suite | — | — | — | 离线 bash 测试套件 |
| `studio/tools/anim-dump/tests/test-resolve-enums.sh` | offline bash test suite | — | — | — | 离线 bash 测试套件 |

#### `als-reconstruction`（`studio/tools/als-reconstruction/` — 分组汇总）

| 分组目录 | 数量 | 脚本列表 | 引用技能 | 直接引用代理 |
|---|---|---|---|---|
| `studio/tools/als-reconstruction/scripts/acceptance` | 20 | `audit_h_session.py`, `core_protocol.py`, `core_protocol_v2.py`, `core_protocol_v3.py`, `core_protocol_v4.py`, `core_trace_first_divergence.py`, `d10_captures.py`, `d10_cooked_texels.py`, `d10_interior_texels.py`, `d10_lit_sessions.py`, `d10_mips.py`, `d10_render_effect.py`, `d12_protocol.py`, `d12_protocol_v2.py`, `d12_protocol_v3.py`, `derived_data_check.py`, `footstep_audio_identify.py`, `identity_check.py`, `prepare_h_workspace.py`, `run_h_session.py` | `/als-reconstruct` | — |
| `studio/tools/als-reconstruction/scripts/manifest` | 2 | `build_inputs_manifest.py`, `build_scope_manifest.py` | — | — |
| `studio/tools/als-reconstruction/scripts/offline` | 9 | `abp_report.py`, `alsr_paths.py`, `anim_report.py`, `bp_report.py`, `cr_report.py`, `deps_report.py`, `dump_all.py`, `skeleton_report.py`, `uasset_read.py` | — | — |
| `studio/tools/als-reconstruction/scripts/pipeline` | 22 | `acceptance_checks.py`, `backfill_build_sha.py`, `bootstrap_project.py`, `build_plan.py`, `export_reference.py`, `landscape_audit.py`, `launch_editor.py`, `mcp_client.py`, `normalize_levels.py`, `normalize_metasound.py`, `normalize_recipes.py`, `package_smoke.py`, `pipeline.py`, `rediff_exports.py`, `reference_compile.py`, `run_m1.py`, `run_resilient.py`, `runtime_tests.py`, `semantic_diff.py`, `source_guard.py`, `stop_editor.py`, `ue_text.py` | `/als-reconstruct` | `ue-studio-als-reconstruction-engineer` |
| `studio/tools/als-reconstruction/tests` | 2 | `mutation_check.py`, `test_gates.py` | `/als-reconstruct` | — |

#### `migration`、`ue-specifiers`、`ue-ecosystem`、`scenario-unreal`、`unrealxu`

| CLI 脚本 / 路径 | 子命令与参数（源码校验） | 引用/触发技能 | 直接引用代理 | MCP 通道 | 触发/使用方式 |
|---|---|---|---|---|---|
| `studio/tools/migration/merge-local-extensions.sh` | flags: `--from`, `--apply`, `--report` | — | — | — | 手动迁移 CLI，将本地自定义扩展合并至 DSH 布局（默认 dry-run） |
| `studio/tools/ue-specifiers/check_specifiers.py` | flags: `--yaml-dir`, `--engine-root`, `--json`, `--strict`, `--uht` | `/ue-cpp-foundations`, `/ue-k2node-custom-nodes` | — | — | 离线 C++ 反射说明符与 `meta=(...)` 检查器 |
| `studio/tools/ue-specifiers/extract_uht_specifiers.py` | flags: `--engine-root`, `--out` | `/ue-cpp-foundations` | — | — | 从 Unreal Engine 源码根目录提取裸 UHT 说明符表 |
| `studio/tools/ue-specifiers/gen_specifier_docs.py` | module / positional args | `/ue-cpp-foundations` | — | — | 从 `yaml/` 重新生成 `benui-specifiers/` 参考文档 |
| `studio/tools/ue-specifiers/tests/test_check_specifiers.py` | module / positional args | — | — | — | 离线样例测试（由 `tests/test_bundle.py` 沙箱运行） |
| `studio/tools/ue-ecosystem/monolith_api_map.py` | `<monolith clone>` | `/ue-editor-tools` | — | — | 从 monolith 克隆重新生成 `ue-editor-tools` `monolith-editor-api-map/gen-*.md` |
| `studio/tools/ue-ecosystem/port_upstreams.py` | `<hunt-dir> <repo-root>` | — | — | — | 从上游克隆批量重建 UE 生态技能与工具文件 |
| `studio/tools/ue-ecosystem/subsystem_map.py` | `[--refresh-evidence <monolith clone>]` | — | — | — | 从 CSV 与证据生成 `engine-reference/unreal/subsystem-module-header-map.md` |
| `studio/tools/scenario-unreal/port_from_upstream.py` | `python3 -I tools/scenario-unreal/port_from_upstream.py <upstream>/skills/game-engines/unreal .` | — | — | — | 从上游克隆重新同步 `scenario-unreal` 模块与参考文档 |
| `studio/tools/scenario-unreal/scenario-unreal-animation/scripts/ue_anim.py` | module / positional args | `/ue-animation-system` | — | `anim-dump`, `animloco`, `blueprint-dump`, `ue-mcp` | — |
| `studio/tools/scenario-unreal/scenario-unreal-cinematics/scripts/cine_render_callbacks.py` | module / positional args | `/ue-sequencer-cinematics` | — | `epic` | — |
| `studio/tools/scenario-unreal/scenario-unreal-cinematics/scripts/ue_cine.py` | module / positional args | `/ue-sequencer-cinematics` | — | `epic` | — |
| `studio/tools/scenario-unreal/scenario-unreal-expert/scripts/ue_audit.py` | module / positional args | `/ue-editor-tools` | — | `epic`, `ue-mcp` | — |
| `studio/tools/scenario-unreal/scenario-unreal-expert/scripts/ue_env.py` | module / positional args | `/ue-editor-tools` | — | `epic`, `ue-mcp` | — |
| `studio/tools/scenario-unreal/scenario-unreal-expert/scripts/ue_remote.py` | module / positional args | `/ue-editor-tools` | — | `epic`, `ue-mcp` | — |
| `studio/tools/scenario-unreal/scenario-unreal-expert/scripts/ue_review.py` | module / positional args | `/ue-editor-tools` | — | `epic`, `ue-mcp` | — |
| `studio/tools/scenario-unreal/scenario-unreal-expert/scripts/ue_run.py` | module / positional args | `/ue-editor-tools` | — | `epic`, `ue-mcp` | — |
| `studio/tools/scenario-unreal/scenario-unreal-expert/scripts/ue_stat.py` | module / positional args | `/ue-editor-tools` | — | `epic`, `ue-mcp` | — |
| `studio/tools/scenario-unreal/scenario-unreal-gameplay/scripts/ue_gameplay.py` | module / positional args | `/ue-gameplay-framework` | — | `epic` | — |
| `studio/tools/scenario-unreal/scenario-unreal-gameplay/scripts/ue_gameplay_cpp.py` | module / positional args | `/ue-gameplay-framework` | — | `epic` | — |
| `studio/tools/scenario-unreal/scenario-unreal-lighting-rendering/scripts/ue_light.py` | subcmds: `exposure`, `units`, `frame`, `compare`, `still-plan`, `lint-lights`, `lint-ini`, `budget`, `albedo` | `/ue-materials-rendering` | — | `epic` | — |
| `studio/tools/scenario-unreal/scenario-unreal-materials/scripts/ue_materials.py` | module / positional args | `/ue-materials-rendering` | — | `epic` | — |
| `studio/tools/scenario-unreal/scenario-unreal-performance/scripts/ue_perf.py` | subcmds: `budgets`, `plan`, `diagnose`, `trace`, `schema`, `gpu`, `resolution`, `report`, `check` | `/ue-performance-optimization` | — | `epic` | — |
| `studio/tools/scenario-unreal/scenario-unreal-pipeline-automation/scripts/ue_contact_sheet_job.py` | module / positional args | `/ue-editor-tools` | — | `epic`, `ue-mcp` | — |
| `studio/tools/scenario-unreal/scenario-unreal-pipeline-automation/scripts/ue_pipeline.py` | subcmds: `plan`, `diff`, `package`, `compare-launcher`, `verdict`, `parse-uat`, `automation-report`, `problems` | `/ue-editor-tools` | — | `epic`, `ue-mcp` | — |
| `studio/tools/scenario-unreal/scenario-unreal-pipeline-automation/scripts/ue_pipeline_job.py` | module / positional args | `/ue-editor-tools` | — | `epic`, `ue-mcp` | — |
| `studio/tools/scenario-unreal/scenario-unreal-vfx/scripts/ue_vfx.py` | module / positional args | `/ue-niagara-effects` | — | `epic`, `ue-mcp` | — |
| `studio/tools/scenario-unreal/scenario-unreal-world-building/scripts/ue_world.py` | subcmds: `plan-landscape`, `check-spec`, `tiles`, `heightmap`, `builds` | `/ue-world-level-streaming` | — | — | — |
| `studio/tools/scenario-unreal/tests/test_family_imports.py` | module / positional args | — | — | — | 离线布局与导入测试（由 `tests/test_bundle.py` 沙箱运行） |
| `studio/tools/unrealxu/scripts/validate_engine_anchors.py` | flags: `--engine-root` | `/ue-gameplay-framework`, `/ue-k2node-custom-nodes`, `/ue-lyra-interaction`, `/ue-module-build-system`, `/ue-performance-optimization`, `/ue-procedural-generation`, `/ue-save-game-system`, `/ue-testing-debugging`, `/ue-ui-umg-slate` | — | — | 对照 UE 引擎源码根目录校验技能文档引用的引擎锚点 |
| `studio/tools/unrealxu/scripts/validate_skills.py` | module / positional args | — | — | — | `unrealxu` 技能参考离线校验脚本 |
| `studio/tools/unrealxu/ue5-architecture/scripts/generate_module_index_v2.py` | flags: `--engine-source`, `--out-dir`, `--engine-version` | `/ue-module-build-system` | — | — | 从引擎源码目录生成 UE 模块索引 JSON/Markdown |
| `studio/tools/unrealxu/ue5-debug-validation/scripts/quick_asset_check.py` | flags: `--root`, `--asset` | — | — | — | `unrealxu/ue5-debug-validation` 快速资产检查脚本 |
| `studio/tools/unrealxu/ue5-debug-validation/scripts/scan_output_log.py` | flags: `--log`, `--top` | — | — | — | 汇总 Unreal Output Log 日志中的错误与警告 |

### 3.4 `studio-doctor` CLI（`studio/skills/studio-doctor/`）

| CLI 脚本 / 路径 | 子命令与参数（源码校验） | 引用/触发技能 | 直接引用代理 | MCP 通道 | 触发/使用方式 |
|---|---|---|---|---|---|
| `studio/skills/studio-doctor/doctor.sh` | subcmds: `all`, `structure`, `conventions`, `deadpaths`, `format`, `engine`, `hooks`, `index`, `routing`, `wiring`, `autoinvoke`, `lyra` | `/studio-doctor` | — *（52 个代理的 `## Studio Commands` 页脚提及 `wiring`）* | `anim-dump`, `animloco`, `epic`, `ue-mcp` | 手动 / CI 健康检查（`structure`、`format`、`index`、`wiring` 等） |
| `studio/skills/studio-doctor/gen-index.sh` | no flags (reads cwd / args) | `/studio-doctor`, `/ue-mcp-skill-sync` | — | — | 重新生成 `studio/docs/skills-index.json`（需要 Node.js） |
| `studio/skills/studio-doctor/gen-wiring.sh` | flags: `--check` | `/studio-doctor` | — | — | 同步或 `--check` `workflow-skill-map.md` 与代理 `## Studio Commands` |

### 3.5 独立 CLI 护栏钩子（`studio/hooks/*.sh`，共 19 个）

| CLI 脚本 / 路径 | 子命令与参数（源码校验） | 引用/触发技能 | 直接引用代理 | MCP 通道 | 触发/使用方式 |
|---|---|---|---|---|---|
| `studio/hooks/detect-gaps.sh` | flags: `--project-root` | `/studio-doctor`, `/ue5-mcp` | — | `anim-dump`, `animloco`, `blueprint-dump`, `blueprint-reader`, `epic`, `ue-mcp`, `vibeue` | DSH 独立 CLI 护栏（不由 `index.js` 自动挂载） |
| `studio/hooks/log-agent-stop.sh` | flags: `--project-root` | — | — | — | DSH 独立 CLI 护栏（不由 `index.js` 自动挂载） |
| `studio/hooks/log-agent.sh` | flags: `--project-root` | — | — | — | DSH 独立 CLI 护栏（不由 `index.js` 自动挂载） |
| `studio/hooks/log-instructions.sh` | flags: `--project-root` | — | — | — | DSH 独立 CLI 护栏（不由 `index.js` 自动挂载） |
| `studio/hooks/notify.sh` | flags: `--project-root` | — | — | — | DSH 独立 CLI 护栏（不由 `index.js` 自动挂载） |
| `studio/hooks/pre-compact.sh` | flags: `--project-root` | — | — | — | DSH 独立 CLI 护栏（不由 `index.js` 自动挂载） |
| `studio/hooks/session-start.sh` | flags: `--project-root` | `/settings` | — | — | DSH 独立 CLI 护栏（不由 `index.js` 自动挂载）；内部调用方：`scripts/session-state.sh` |
| `studio/hooks/session-stop.sh` | flags: `--project-root` | — | — | — | DSH 独立 CLI 护栏（不由 `index.js` 自动挂载） |
| `studio/hooks/update-check.sh` | flags: `--project-root`, `--check` | — | — | — | DSH 独立 CLI 护栏（不由 `index.js` 自动挂载）；内部调用方：`hooks/session-start.sh`, `scripts/set-stage.sh` |
| `studio/hooks/validate-agent-artifact.sh` | flags: `--project-root` | — | — | — | DSH 独立 CLI 护栏（不由 `index.js` 自动挂载） |
| `studio/hooks/validate-animloco-mcp.sh` | flags: `--command` | `/studio-doctor` | — | `animloco` | DSH 独立 CLI 护栏（不由 `index.js` 自动挂载）；内部调用方：`hooks/detect-gaps.sh` |
| `studio/hooks/validate-assets.sh` | flags: `--project-root` | — | — | — | DSH 独立 CLI 护栏（不由 `index.js` 自动挂载） |
| `studio/hooks/validate-commit.sh` | flags: `--project-root` | — | — | — | DSH 独立 CLI 护栏（不由 `index.js` 自动挂载） |
| `studio/hooks/validate-push.sh` | flags: `--project-root` | — | — | — | DSH 独立 CLI 护栏（不由 `index.js` 自动挂载） |
| `studio/hooks/validate-read.sh` | flags: `--project-root` | — | — | — | DSH 独立 CLI 护栏（不由 `index.js` 自动挂载） |
| `studio/hooks/validate-registry.sh` | flags: `--project-root` | — | — | — | DSH 独立 CLI 护栏（不由 `index.js` 自动挂载） |
| `studio/hooks/validate-skill-change.sh` | flags: `--project-root` | `/skill-hunt` | — | — | DSH 独立 CLI 护栏（不由 `index.js` 自动挂载） |
| `studio/hooks/validate-write.sh` | flags: `--project-root` | — | — | — | DSH 独立 CLI 护栏（不由 `index.js` 自动挂载） |
| `studio/hooks/yaml-helper.sh` | subcmds: `resolve_config`; flags: `--project-root`, `--local` | **69 个技能**（见下方 [完整列表](#yaml-helper-skills)） | — | — | DSH 独立 CLI 护栏（不由 `index.js` 自动挂载）；内部调用方：`hooks/detect-gaps.sh`, `hooks/log-agent-stop.sh`, `hooks/log-agent.sh`, `hooks/pre-compact.sh`, `hooks/session-start.sh` (+9) |

<a id="yaml-helper-skills"></a>
**引用 `yaml-helper.sh` 的完整技能列表（共 69 个）：**

`/adopt`, `/architecture-decision`, `/architecture-review`, `/art-bible`, `/asset-spec`, `/balance-check`, `/brainstorm`, `/bug-report`, `/bug-triage`, `/changelog`, `/code-review`, `/consistency-check`, `/content-audit`, `/create-architecture`, `/create-control-manifest`, `/create-epics`, `/create-stories`, `/design-review`, `/design-system`, `/dev-story`, `/gate-check`, `/help`, `/launch-checklist`, `/localize`, `/lyra-bootstrap`, `/map-systems`, `/milestone-review`, `/onboard`, `/patch-notes`, `/perf-profile`, `/playtest-report`, `/project-stage-detect`, `/propagate-design-change`, `/prototype`, `/qa-plan`, `/quick-design`, `/regression-suite`, `/release-checklist`, `/retrospective`, `/reverse-document`, `/review-all-gdds`, `/security-audit`, `/settings`, `/setup-engine`, `/skill-improve`, `/skill-test`, `/smoke-check`, `/soak-test`, `/sprint-plan`, `/sprint-status`, `/story-done`, `/story-readiness`, `/team-audio`, `/team-combat`, `/team-level`, `/team-live-ops`, `/team-narrative`, `/team-polish`, `/team-qa`, `/team-release`, `/team-ui`, `/tech-debt`, `/test-evidence-review`, `/test-flakiness`, `/test-helpers`, `/test-setup`, `/ux-design`, `/ux-review`, `/vertical-slice`

### 3.6 辅助脚本（`studio/scripts/*`，共 34 个）

| CLI 脚本 / 路径 | 子命令与参数（源码校验） | 引用/触发技能 | 直接引用代理 | MCP 通道 | 触发/使用方式 |
|---|---|---|---|---|---|
| `studio/scripts/adr-dep-graph.sh` | no flags (reads cwd / args) | `/architecture-review`, `/gate-check` | `ue-studio`（`STUDIO.md`） | — | 独立 POSIX 辅助脚本（`$DSH_UE_STUDIO_ROOT/scripts/`） |
| `studio/scripts/adr-status.sh` | flags: `--root` | `/create-control-manifest`, `/create-epics`, `/create-stories`, `/dev-story`, `/propagate-design-change`, `/story-done`, `/story-readiness` | — | — | 独立 POSIX 辅助脚本（`$DSH_UE_STUDIO_ROOT/scripts/`） |
| `studio/scripts/agent-check.sh` | flags: `--agent`, `--skill` | `/skill-test` | — | — | 独立 POSIX 辅助脚本（`$DSH_UE_STUDIO_ROOT/scripts/`） |
| `studio/scripts/artifact-check.sh` | flags: `--phase`, `--path` | `/gate-check`, `/help`, `/project-stage-detect` | `ue-studio`（`STUDIO.md`） | — | 独立 POSIX 辅助脚本（`$DSH_UE_STUDIO_ROOT/scripts/`） |
| `studio/scripts/asset-scan.sh` | flags: `--root`, `--engine`, `--category`, `--budget`, `--max-dim`, `--sample-rates`, `--name-regex`, `--files` | — | — | — | 独立 POSIX 辅助脚本（`$DSH_UE_STUDIO_ROOT/scripts/`） |
| `studio/scripts/bug-stats.sh` | flags: `--today`, `--root` | — | — | — | 独立 POSIX 辅助脚本（`$DSH_UE_STUDIO_ROOT/scripts/`）；内部调用方：`hooks/session-start.sh` |
| `studio/scripts/code-markers.sh` | flags: `--root`, `--long`, `--exclude` | — | — | — | 独立 POSIX 辅助脚本（`$DSH_UE_STUDIO_ROOT/scripts/`） |
| `studio/scripts/compat-inventory.sh` | flags: `--skill`, `--agent` | `/skill-test` | — | — | 独立 POSIX 辅助脚本（`$DSH_UE_STUDIO_ROOT/scripts/`） |
| `studio/scripts/config-set.sh` | flags: `--local`, `--dry-run`, `--root` | `/settings`, `/start` | — | — | 独立 POSIX 辅助脚本（`$DSH_UE_STUDIO_ROOT/scripts/`） |
| `studio/scripts/content-count.sh` | flags: `--root`, `--engine`, `--files` | — | — | — | 独立 POSIX 辅助脚本（`$DSH_UE_STUDIO_ROOT/scripts/`） |
| `studio/scripts/debt-register.sh` | flags: `--root`, `--register`, `--today`, `--since`, `--until`, `--older-than`, `--file`, `--category` | — | — | — | 独立 POSIX 辅助脚本（`$DSH_UE_STUDIO_ROOT/scripts/`） |
| `studio/scripts/flaky-stats.sh` | flags: `--root`, `--format`, `--runs`, `--all` | — | — | — | 独立 POSIX 辅助脚本（`$DSH_UE_STUDIO_ROOT/scripts/`） |
| `studio/scripts/gdd-structure-check.sh` | no flags (reads cwd / args) | `/adopt`, `/create-epics`, `/design-review`, `/gate-check`, `/map-systems` | — | — | 独立 POSIX 辅助脚本（`$DSH_UE_STUDIO_ROOT/scripts/`） |
| `studio/scripts/hook-input.sh` | flags: `--root`, `--new` | — | — | — | 独立 POSIX 辅助脚本（`$DSH_UE_STUDIO_ROOT/scripts/`）；内部调用方：`hooks/validate-read.sh`, `hooks/validate-registry.sh`, `hooks/validate-write.sh` |
| `studio/scripts/inputs-check.sh` | flags: `--root`, `--from` | — | — | — | 独立 POSIX 辅助脚本（`$DSH_UE_STUDIO_ROOT/scripts/`） |
| `studio/scripts/md-section.sh` | flags: `--body`, `--after` | `/create-control-manifest`, `/create-epics`, `/create-stories`, `/dev-story`, `/propagate-design-change`, `/story-done` | — | — | 独立 POSIX 辅助脚本（`$DSH_UE_STUDIO_ROOT/scripts/`） |
| `studio/scripts/migrate-v1-config.sh` | flags: `--dry-run`, `--finalize` | `/adopt` | — | — | 独立 POSIX 辅助脚本（`$DSH_UE_STUDIO_ROOT/scripts/`）；内部调用方：`hooks/detect-gaps.sh` |
| `studio/scripts/plan-math.sh` | flags: `--root`, `--today`, `--places` | — | — | — | 独立 POSIX 辅助脚本（`$DSH_UE_STUDIO_ROOT/scripts/`） |
| `studio/scripts/project-coherence.sh` | no flags (reads cwd / args) | `/setup-engine`, `/smoke-check` | — | — | 独立 POSIX 辅助脚本（`$DSH_UE_STUDIO_ROOT/scripts/`） |
| `studio/scripts/project-state.sh` | flags: `--stage`, `--root` | `/start`, `/studio-doctor` | — | — | 独立 POSIX 辅助脚本（`$DSH_UE_STUDIO_ROOT/scripts/`）；内部调用方：`scripts/asset-scan.sh`, `scripts/code-markers.sh`, `scripts/content-count.sh`, `scripts/set-stage.sh` |
| `studio/scripts/read-guard.sh` | flags: `--root`, `--bounded` | — | — | — | 独立 POSIX 辅助脚本（`$DSH_UE_STUDIO_ROOT/scripts/`）；内部调用方：`hooks/validate-read.sh` |
| `studio/scripts/registry.sh` | subcmds: `entities`, `tr`, `architecture`; flags: `--root`, `--system` | `/architecture-decision`, `/architecture-review`, `/consistency-check`, `/create-architecture`, `/design-system` | — | — | 独立 POSIX 辅助脚本（`$DSH_UE_STUDIO_ROOT/scripts/`）；内部调用方：`hooks/validate-registry.sh`, `scripts/content-count.sh`, `scripts/debt-register.sh` |
| `studio/scripts/review-receipts.sh` | subcmds: `hash`, `check`, `sections-hash`, `sections-check` | `/architecture-review`, `/design-review`, `/dev-story`, `/story-done`, `/test-evidence-review` | — | — | 独立 POSIX 辅助脚本（`$DSH_UE_STUDIO_ROOT/scripts/`） |
| `studio/scripts/review-scope.sh` | flags: `--porcelain` | `/map-systems`, `/review-all-gdds` | — | — | 独立 POSIX 辅助脚本（`$DSH_UE_STUDIO_ROOT/scripts/`） |
| `studio/scripts/rotate-session-state.sh` | flags: `--dry-run` | — | — | — | 独立 POSIX 辅助脚本（`$DSH_UE_STUDIO_ROOT/scripts/`）；内部调用方：`hooks/session-start.sh` |
| `studio/scripts/session-state.sh` | flags: `--root` | `/dev-story`, `/story-done` | — | — | 独立 POSIX 辅助脚本（`$DSH_UE_STUDIO_ROOT/scripts/`） |
| `studio/scripts/set-stage.sh` | flags: `--dry-run`, `--root` | `/gate-check`, `/start` | — | — | 独立 POSIX 辅助脚本（`$DSH_UE_STUDIO_ROOT/scripts/`）；内部调用方：`scripts/config-set.sh` |
| `studio/scripts/skill-lint.sh` | flags: `--root` | — | — | — | 独立 POSIX 辅助脚本（`$DSH_UE_STUDIO_ROOT/scripts/`） |
| `studio/scripts/story-facts.sh` | flags: `--all`, `--sprint`, `--lint`, `--root`, `--granularity` | `/dev-story`, `/story-done`, `/story-readiness` | — | — | 独立 POSIX 辅助脚本（`$DSH_UE_STUDIO_ROOT/scripts/`） |
| `studio/scripts/story-status.sh` | no flags (reads cwd / args) | `/help`, `/sprint-status`, `/story-done` | — | — | 独立 POSIX 辅助脚本（`$DSH_UE_STUDIO_ROOT/scripts/`） |
| `studio/scripts/test-run.sh` | flags: `--dry-run`, `--no-build`, `--cmd`, `--exe`, `--platform`, `--timeout`, `--os`, `--filter`, `--log`, `--root`, `--tool` | — | — | — | 独立 POSIX 辅助脚本（`$DSH_UE_STUDIO_ROOT/scripts/`） |
| `studio/scripts/test-scaffold.sh` | subcmds: `godot`, `unity`, `unreal`; flags: `--dry-run`, `--list`, `--root`, `--module`, `--project`, `--date` | — | — | — | 独立 POSIX 辅助脚本（`$DSH_UE_STUDIO_ROOT/scripts/`）；内部调用方：`scripts/write-guard.sh` |
| `studio/scripts/write-guard.sh` | flags: `--root`, `--tool`, `--agent`, `--existed`, `--abort`, `--quit` | `/create-epics` | — | — | 独立 POSIX 辅助脚本（`$DSH_UE_STUDIO_ROOT/scripts/`）；内部调用方：`hooks/validate-agent-artifact.sh`, `hooks/validate-push.sh`, `hooks/validate-write.sh` |
| `studio/scripts/yaml-get.awk` | `YG_PATH=<key> awk -f ... <file>` | — | — | — | 独立 POSIX 辅助脚本（`$DSH_UE_STUDIO_ROOT/scripts/`）；内部调用方：`scripts/asset-scan.sh`, `scripts/config-set.sh`, `scripts/content-count.sh`, `scripts/project-state.sh`, `scripts/read-guard.sh` (+3) |

### 3.7 仓库维护与测试 CLI（共 8 个）

| CLI 脚本 / 路径 | 子命令与参数（源码校验） | 引用/触发技能 | 直接引用代理 | MCP 通道 | 触发/使用方式 |
|---|---|---|---|---|---|
| `scripts/build.py` | flags: `--source`, `--commit`, `--force-snapshot`, `--keep-snapshot`, `--presets-only` | — | — | — | 可重复的上游转 DSH 构建器（`--source` 或 `CCGS_SOURCE`） |
| `scripts/make_index.py` | flags: `--check`, `--expect-commit` | — | — | — | 生成或 `--check` 固定精确提交 SHA 的插件索引 `index.json` |
| `scripts/gen_cli_workflow_doc.py` | flags: `--check` | — | — | — | `docs/CLI-WORKFLOW*.md` 的确定性生成器与 `--check` 漂移检测器 |
| `scripts/convert_hooks_and_scripts.py` | library module (`build.py`) | — | — | — | 由 `scripts/build.py` 调用的转换模块（独立 hooks 与 scripts） |
| `scripts/convert_studio_tests.py` | library module (`build.py`) | — | — | — | 由 `scripts/build.py` 调用的转换模块（`studio-tests/` 与 `catalog.yaml`） |
| `scripts/convert_tools_and_mcp.py` | `<studio_root> [snapshot_root]` | — | — | — | 由 `scripts/build.py` 调用的转换模块（亦可独立运行：`<studio_root> [snapshot_root]`） |
| `tests/test_bundle.py` | no flags (read-only suite) | `/studio-doctor` | — | — | 主离线测试套件：结构、零残留门禁、AST/`bash -n`/`node --check`、hook/MCP/工具冒烟 |
| `tests/js_smoke.mjs` | no flags (Node ESM smoke) | — | — | — | `index.js` 与 `context.js` 的 Node.js ESM 冒烟测试（由 `tests/test_bundle.py` 调用） |

### 3.8 技能内局部辅助脚本与随技能附带插件 Python

- **技能内辅助脚本（4 个）：** `studio/skills/lyra-bootstrap/lyra-source.sh`, `studio/skills/lyra-bootstrap/render-template.sh`, `studio/skills/ue-gasp-asset-migration/scripts/unreal_gasp_audit.py`, `studio/skills/ue-gasp-asset-migration/scripts/unreal_gasp_validate.py`
- **随技能附带插件 Python（3 个）：** `studio/skills/ue-gasp-asset-migration/assets/GASPAgentBridge/Content/Python/gasp_agent_bridge/__init__.py`, `studio/skills/ue-gasp-asset-migration/assets/GASPAgentBridge/Content/Python/gasp_agent_bridge/toolsets.py`, `studio/skills/ue-gasp-asset-migration/assets/GASPAgentBridge/Content/Python/init_unreal.py`

## 4. 反向索引（MCP 通道、可委派代理、技能 → CLI）

### 4.1 MCP 通道 → 安装命令、操作代理与关联技能

| 通道 | 安装命令（`workflow-skill-map.md`） | 操作代理 | 关联技能数 | 关联技能 |
|---|---|---|---|---|
| `als-agent-bridge` | `$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/procedures/README.md` (bootstrap) | `ue-studio-als-reconstruction-engineer` | 2 | `/als-reconstruct`, `/setup-mcp` |
| `anim-dump` | `bash $DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh anim-dump` (after `blueprint-dump`; clones chongdashu/unreal-mcp at its pin and patches it — `$DSH_UE_STUDIO_ROOT/tools/anim-dump/INSTALL.md`; opt-in, read-only, UNTESTED until its step 6) | `ue-studio-tools-programmer`, `ue-studio-ue-animation-specialist`, `ue-studio-ue-blueprint-specialist` | 5 | `/setup-mcp`, `/studio-doctor`, `/ue-animation-system`, `/ue-gasp-motion-matching-data`, `/ue5-mcp` |
| `animloco` | `bash $DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh animloco --project <UPROJECT> --port <port> (copy or junction)` | `ue-studio-als-blueprint-architect`, `ue-studio-als-gasp-blueprint-architect`, `ue-studio-anim-blueprint-architect`, `ue-studio-gasp-blueprint-architect`, `ue-studio-ue-animation-specialist`, `ue-studio-ue-blueprint-specialist` | 14 | `/als-architect`, `/als-gasp-architect`, `/anim-architect`, `/gasp-architect`, `/setup-mcp`, `/studio-doctor`, `/ue-als-blueprint-architecture`, `/ue-animation-system`, `/ue-animation-transition-math`, `/ue-gasp-animgraph-warping`, `/ue-gasp-data-contracts`, `/ue-gasp-motion-matching-data`, `/ue-gasp-rebuild`, `/ue5-mcp` |
| `blueprint-dump` | `bash $DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh blueprint-dump` (copies `$DSH_UE_STUDIO_ROOT/tools/unreal-plugins/BlueprintDumpTool`; console commands, reached by hand, by Epic's Python or by `anim-dump`) | `ue-studio-tools-programmer`, `ue-studio-ue-animation-specialist`, `ue-studio-ue-blueprint-specialist` | 3 | `/setup-mcp`, `/ue-animation-system`, `/ue5-mcp` |
| `blueprint-reader` | nothing to set up — offline, `$DSH_UE_STUDIO_ROOT/tools/blueprint-reader/` | `ue-studio-tools-programmer`, `ue-studio-ue-blueprint-specialist` | 2 | `/ue-uasset-forensics`, `/ue5-mcp` |
| `epic` | `bash $DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh epic` | `ue-studio-tools-programmer`, `ue-studio-ue-asset-pipeline-specialist`, `ue-studio-ue-blueprint-specialist`, `ue-studio-unreal-specialist` | 20 | `/setup-mcp`, `/studio-doctor`, `/ue-editor-tools`, `/ue-gameplay-framework`, `/ue-gasp-asset-migration`, `/ue-gasp-rebuild`, `/ue-k2node-custom-nodes`, `/ue-lyra-interaction`, `/ue-materials-rendering`, `/ue-mcp-skill-sync`, `/ue-module-build-system`, `/ue-niagara-effects`, `/ue-performance-optimization`, `/ue-procedural-generation`, `/ue-save-game-system`, `/ue-sequencer-cinematics`, `/ue-testing-debugging`, `/ue-toolset-authoring`, `/ue-ui-umg-slate`, `/ue5-mcp` |
| `ue-mcp` | `bash $DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh ue-mcp` | `ue-studio-technical-artist`, `ue-studio-tools-programmer`, `ue-studio-ue-animation-specialist`, `ue-studio-ue-asset-pipeline-specialist`, `ue-studio-ue-blueprint-specialist`, `ue-studio-ue-niagara-specialist`, `ue-studio-unreal-specialist` | 8 | `/setup-engine`, `/setup-mcp`, `/studio-doctor`, `/ue-animation-system`, `/ue-editor-tools`, `/ue-niagara-effects`, `/ue-testing-debugging`, `/ue5-mcp` |
| `vibeue` | `bash $DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh vibeue` (after `epic`) | `ue-studio-tools-programmer`, `ue-studio-unreal-specialist` | 2 | `/setup-mcp`, `/ue5-mcp` |

### 4.2 可委派角色代理（`ue-studio-<role>`，共 8 个）→ 负责技能与 CLI

| 角色预设 ID | 源角色 | 负责工作流技能（`workflow-skill-map.md`） | 关联 MCP 通道 | 所属技能触发的 CLI |
|---|---|---|---|---|
| `ue-studio-als-blueprint-architect` | `als-blueprint-architect` | `/als-architect` | `animloco` | — |
| `ue-studio-als-gasp-blueprint-architect` | `als-gasp-blueprint-architect` | `/als-gasp-architect` | `animloco` | — |
| `ue-studio-anim-blueprint-architect` | `anim-blueprint-architect` | `/anim-architect` | `animloco` | — |
| `ue-studio-gasp-blueprint-architect` | `gasp-blueprint-architect` | `/gasp-architect` | `animloco` | — |
| `ue-studio-lead-programmer` | `lead-programmer` | `/code-review`, `/dev-story`, `/hotfix`, `/lyra-bootstrap`, `/reverse-document`, `/story-done`, `/tech-debt` | — | `scripts/adr-status.sh`, `scripts/md-section.sh`, `scripts/review-receipts.sh`, `scripts/session-state.sh`, `scripts/story-facts.sh`, `scripts/story-status.sh` |
| `ue-studio-technical-artist` | `technical-artist` | `/asset-audit` | `ue-mcp` | — |
| `ue-studio-technical-director` | `technical-director` | `/architecture-decision`, `/architecture-review`, `/create-architecture`, `/create-control-manifest`, `/map-systems`, `/propagate-design-change` | — | `scripts/adr-dep-graph.sh`, `scripts/adr-status.sh`, `scripts/gdd-structure-check.sh`, `scripts/md-section.sh`, `scripts/registry.sh`, `scripts/review-receipts.sh`, `scripts/review-scope.sh` |
| `ue-studio-unreal-specialist` | `unreal-specialist` | `/learn-engine-api`, `/setup-engine` | `epic`, `ue-mcp`, `vibeue` | `scripts/project-coherence.sh`, `tools/mcp/setup-mcp.sh` |

### 4.3 核心工作流与管线技能 → 主要 CLI

| 技能 | 归属代理 | 关联 MCP 通道 | 引用的 CLI / 脚本 | 含 `yaml-helper.sh` preflight |
|---|---|---|---|---|
| `/adopt` | `ue-studio-producer` | — | `scripts/gdd-structure-check.sh`, `scripts/migrate-v1-config.sh` | 是 |
| `/als-reconstruct` | `ue-studio-als-reconstruction-engineer` | `als-agent-bridge` | `tools/als-reconstruction/scripts/acceptance/core_protocol.py`, `tools/als-reconstruction/scripts/acceptance/core_protocol_v2.py`, `tools/als-reconstruction/scripts/acceptance/core_protocol_v4.py`, `tools/als-reconstruction/scripts/acceptance/core_trace_first_divergence.py`, `tools/als-reconstruction/scripts/acceptance/d10_captures.py`, `tools/als-reconstruction/scripts/acceptance/d10_cooked_texels.py`, `tools/als-reconstruction/scripts/acceptance/d10_interior_texels.py`, `tools/als-reconstruction/scripts/acceptance/d10_lit_sessions.py`, `tools/als-reconstruction/scripts/acceptance/d12_protocol.py`, `tools/als-reconstruction/scripts/acceptance/d12_protocol_v2.py` (+22) | — |
| `/architecture-decision` | `ue-studio-technical-director` | — | `scripts/registry.sh` | 是 |
| `/architecture-review` | `ue-studio-technical-director` | — | `scripts/adr-dep-graph.sh`, `scripts/registry.sh`, `scripts/review-receipts.sh` | 是 |
| `/consistency-check` | `ue-studio-game-designer` | — | `scripts/registry.sh` | 是 |
| `/create-architecture` | `ue-studio-technical-director` | — | `scripts/registry.sh` | 是 |
| `/create-control-manifest` | `ue-studio-technical-director` | — | `scripts/adr-status.sh`, `scripts/md-section.sh` | 是 |
| `/create-epics` | `ue-studio-producer` | — | `scripts/adr-status.sh`, `scripts/gdd-structure-check.sh`, `scripts/md-section.sh`, `scripts/write-guard.sh` | 是 |
| `/create-stories` | `ue-studio-qa-lead` | — | `scripts/adr-status.sh`, `scripts/md-section.sh` | 是 |
| `/design-review` | `ue-studio-game-designer` | — | `scripts/gdd-structure-check.sh`, `scripts/review-receipts.sh` | 是 |
| `/design-system` | `ue-studio-game-designer` | — | `scripts/registry.sh` | 是 |
| `/dev-story` | `ue-studio-lead-programmer` | — | `scripts/adr-status.sh`, `scripts/md-section.sh`, `scripts/review-receipts.sh`, `scripts/session-state.sh`, `scripts/story-facts.sh` | 是 |
| `/gate-check` | `ue-studio-producer` | — | `scripts/adr-dep-graph.sh`, `scripts/artifact-check.sh`, `scripts/gdd-structure-check.sh`, `scripts/set-stage.sh` | 是 |
| `/help` | `ue-studio-producer` | — | `scripts/artifact-check.sh`, `scripts/story-status.sh` | 是 |
| `/map-systems` | `ue-studio-technical-director` | — | `scripts/gdd-structure-check.sh`, `scripts/review-scope.sh` | 是 |
| `/project-stage-detect` | `ue-studio-producer` | — | `scripts/artifact-check.sh` | 是 |
| `/propagate-design-change` | `ue-studio-technical-director` | — | `scripts/adr-status.sh`, `scripts/md-section.sh` | 是 |
| `/review-all-gdds` | `ue-studio-game-designer` | — | `scripts/review-scope.sh` | 是 |
| `/settings` | `ue-studio-devops-engineer` | — | `hooks/session-start.sh`, `scripts/config-set.sh` | 是 |
| `/setup-engine` | `ue-studio-unreal-specialist` | `ue-mcp` | `scripts/project-coherence.sh`, `tools/mcp/setup-mcp.sh` | 是 |
| `/setup-mcp` | `ue-studio-tools-programmer` | `als-agent-bridge`, `anim-dump`, `animloco`, `blueprint-dump`, `epic`, `ue-mcp`, `vibeue` | `tools/mcp/setup-mcp.sh` | — |
| `/skill-hunt` | `ue-studio-tools-programmer` | — | `hooks/validate-skill-change.sh` | — |
| `/skill-test` | `ue-studio-tools-programmer` | — | `scripts/agent-check.sh`, `scripts/compat-inventory.sh` | 是 |
| `/smoke-check` | `ue-studio-qa-lead` | — | `scripts/project-coherence.sh` | 是 |
| `/sprint-status` | `ue-studio-producer` | — | `scripts/story-status.sh` | 是 |
| `/start` | `ue-studio-producer` | — | `scripts/config-set.sh`, `scripts/project-state.sh`, `scripts/set-stage.sh` | — |
| `/story-done` | `ue-studio-lead-programmer` | — | `scripts/adr-status.sh`, `scripts/md-section.sh`, `scripts/review-receipts.sh`, `scripts/session-state.sh`, `scripts/story-facts.sh`, `scripts/story-status.sh` | 是 |
| `/story-readiness` | `ue-studio-qa-lead` | — | `scripts/adr-status.sh`, `scripts/story-facts.sh` | 是 |
| `/studio-doctor` | `ue-studio-tools-programmer` | `anim-dump`, `animloco`, `epic`, `ue-mcp` | `hooks/detect-gaps.sh`, `hooks/validate-animloco-mcp.sh`, `scripts/project-state.sh`, `skills/studio-doctor/doctor.sh`, `skills/studio-doctor/gen-index.sh`, `skills/studio-doctor/gen-wiring.sh`, `tests/test_bundle.py`, `tools/mcp/setup-mcp.sh` | — |
| `/test-evidence-review` | `ue-studio-qa-lead` | — | `scripts/review-receipts.sh` | 是 |
| `/ue-animation-system` | *知识/管线技能* | `anim-dump`, `animloco`, `blueprint-dump`, `ue-mcp` | `tools/anim-build/animloco_cli.py`, `tools/scenario-unreal/scenario-unreal-animation/scripts/ue_anim.py` | — |
| `/ue-animation-transition-math` | *知识/管线技能* | `animloco` | `tools/anim-build/animloco_cli.py` | — |
| `/ue-cpp-foundations` | *知识/管线技能* | — | `tools/ue-specifiers/check_specifiers.py`, `tools/ue-specifiers/extract_uht_specifiers.py`, `tools/ue-specifiers/gen_specifier_docs.py` | — |
| `/ue-editor-tools` | *知识/管线技能* | `epic`, `ue-mcp` | `tools/mcp/setup-mcp.sh`, `tools/scenario-unreal/scenario-unreal-expert/scripts/ue_audit.py`, `tools/scenario-unreal/scenario-unreal-expert/scripts/ue_env.py`, `tools/scenario-unreal/scenario-unreal-expert/scripts/ue_remote.py`, `tools/scenario-unreal/scenario-unreal-expert/scripts/ue_review.py`, `tools/scenario-unreal/scenario-unreal-expert/scripts/ue_run.py`, `tools/scenario-unreal/scenario-unreal-expert/scripts/ue_stat.py`, `tools/scenario-unreal/scenario-unreal-pipeline-automation/scripts/ue_contact_sheet_job.py`, `tools/scenario-unreal/scenario-unreal-pipeline-automation/scripts/ue_pipeline.py`, `tools/scenario-unreal/scenario-unreal-pipeline-automation/scripts/ue_pipeline_job.py` (+1) | — |
| `/ue-gameplay-framework` | *知识/管线技能* | `epic` | `tools/scenario-unreal/scenario-unreal-gameplay/scripts/ue_gameplay.py`, `tools/scenario-unreal/scenario-unreal-gameplay/scripts/ue_gameplay_cpp.py`, `tools/unrealxu/scripts/validate_engine_anchors.py` | — |
| `/ue-gasp-motion-matching-data` | *知识/管线技能* | `anim-dump`, `animloco` | `tools/anim-dump/dump_diff.py`, `tools/anim-dump/headless/run-headless.sh` | — |
| `/ue-gasp-rebuild` | *知识/管线技能* | `animloco`, `epic` | `tools/anim-build/safe_ubt_build.py` | — |
| `/ue-k2node-custom-nodes` | *知识/管线技能* | `epic` | `tools/ue-specifiers/check_specifiers.py`, `tools/unrealxu/scripts/validate_engine_anchors.py` | — |
| `/ue-lyra-interaction` | *知识/管线技能* | `epic` | `tools/unrealxu/scripts/validate_engine_anchors.py` | — |
| `/ue-materials-rendering` | *知识/管线技能* | `epic` | `tools/scenario-unreal/scenario-unreal-lighting-rendering/scripts/ue_light.py`, `tools/scenario-unreal/scenario-unreal-materials/scripts/ue_materials.py` | — |
| `/ue-mcp-skill-sync` | *知识/管线技能* | `epic` | `skills/studio-doctor/gen-index.sh`, `tools/mcp/setup-mcp.sh` | — |
| `/ue-module-build-system` | *知识/管线技能* | `epic` | `tools/unrealxu/scripts/validate_engine_anchors.py`, `tools/unrealxu/ue5-architecture/scripts/generate_module_index_v2.py` | — |
| `/ue-niagara-effects` | *知识/管线技能* | `epic`, `ue-mcp` | `tools/scenario-unreal/scenario-unreal-vfx/scripts/ue_vfx.py` | — |
| `/ue-performance-optimization` | *知识/管线技能* | `epic` | `tools/scenario-unreal/scenario-unreal-performance/scripts/ue_perf.py`, `tools/unrealxu/scripts/validate_engine_anchors.py` | — |
| `/ue-procedural-generation` | *知识/管线技能* | `epic` | `tools/unrealxu/scripts/validate_engine_anchors.py` | — |
| `/ue-procedural-terrain-animation` | *知识/管线技能* | — | `tools/anim-build/traversal_synthesizer.py` | — |
| `/ue-save-game-system` | *知识/管线技能* | `epic` | `tools/unrealxu/scripts/validate_engine_anchors.py` | — |
| `/ue-sequencer-cinematics` | *知识/管线技能* | `epic` | `tools/scenario-unreal/scenario-unreal-cinematics/scripts/cine_render_callbacks.py`, `tools/scenario-unreal/scenario-unreal-cinematics/scripts/ue_cine.py` | — |
| `/ue-testing-debugging` | *知识/管线技能* | `epic`, `ue-mcp` | `tools/unrealxu/scripts/validate_engine_anchors.py` | — |
| `/ue-uasset-forensics` | *知识/管线技能* | `blueprint-reader` | `tools/blueprint-reader/scripts/install-skill.mjs`, `tools/blueprint-reader/scripts/read-blueprint.mjs` | — |
| `/ue-ui-umg-slate` | *知识/管线技能* | `epic` | `tools/unrealxu/scripts/validate_engine_anchors.py` | — |
| `/ue-world-level-streaming` | *知识/管线技能* | — | `tools/scenario-unreal/scenario-unreal-world-building/scripts/ue_world.py` | — |
| `/ue5-mcp` | *知识/管线技能* | `anim-dump`, `animloco`, `blueprint-dump`, `blueprint-reader`, `epic`, `ue-mcp`, `vibeue` | `hooks/detect-gaps.sh`, `tools/anim-build/animloco_cli.py`, `tools/anim-build/build/clean_hub/ab_parity_all_frame.py`, `tools/anim-build/build/clean_hub/audit_final_clean_hub.py`, `tools/anim-build/build/clean_hub/clean_room_matrix_pie_gate.py`, `tools/anim-build/build/clean_hub/generate_final_report.py`, `tools/anim-build/editor_port_Guard.py`, `tools/anim-build/safe_ubt_build.py`, `tools/anim-build/sync_animloco_plugin.py`, `tools/anim-build/tests/test_codex_01_gasp_core.py` (+3) | — |

> 另有 **44** 个技能仅引用 `hooks/yaml-helper.sh` 做 DSH preflight 配置解析，详见 [第 3.5 节 `yaml-helper.sh` 完整列表](#yaml-helper-skills)。
