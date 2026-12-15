# UEBox UE skill 合入记录 / UEBox UE Skills Merge Record

本文记录 **虚幻盒子（UEBox，`ueboxai/uebox`）** 的 UE skill 与 agent 合入本 studio 的
**来源、去向、工具映射、未吸收部分及原因、与既有内容的裁决、以及跟进上游的方法**。
Provenance, destination map, tool mapping, what was left out and why, reconciliations and
re-sync procedure for UEBox's Unreal skills, merged into the studio's existing skills.

| 字段 | 值 |
|---|---|
| 上游仓库 | https://github.com/ueboxai/uebox |
| 上游分支 | `claude/token-reduction-algorithm-insights-b7ac31` |
| 上游提交 | `dc7d643`（"style(team): 删掉 teamTools.ts 里多余的空行，全量 lint 棘轮恢复通过"） |
| 许可 | Apache-2.0（仓库根 `LICENSE`）；`plugin/UnrealAgentLink` 为 MIT，未吸收 |
| 上游形态 | Electron 桌面应用；skill 驱动它自家的 UE 插件 UnrealAgentLink 暴露的工具（`material_apply_graph`、`sequence_audit`、`anim_measure` …） |
| 上游自述核实 | 多数 skill 标注 "Verified against UE 5.5.4"；Substrate 对 5.4–5.8 源码核对且在 5.4 / 5.8 编辑器编译；IK Retarget API 表逐版本核对 5.0–5.8 头文件；Sequencer 覆盖 5.0–5.8 |
| 合入日期 | 2026-10-21（studio `1.2.0+ue.2`） |
| 合入方式 | 按 `/skill-hunt` 的 PARTIAL 规则：**改写后并入已有 skill 的 `references/` 与正文，不新建近义 skill、不新建 agent**；UEBox 工具步骤**转换**为本 studio 的通道（Epic MCP toolsets / 编辑器 Python / 控制台命令 / `/ue-build`），引擎事实与实测陷阱原样保留为证据 |

用户的合入指示（2026-10-21）：围绕 UEBox 自家工具的内容也转化为本工作室的做法；对
5.4–5.8 源码 / 实机核对过的引擎事实和陷阱进行移植和合并。

---

## 1. 去向 / Where each upstream skill went

上游 `resources/skills/` 下 19 个 `ue-*` skill。本 studio 对每个域都已有归属 skill，全部判为
**PARTIAL**——补 `references/`，不新建。

| 上游 skill（+ references） | 去向 | 归属 |
|---|---|---|
| `ue-material-substrate`（nodes、recipes、pitfalls、versions） | `ue-materials-rendering/references/substrate.md` | `technical-artist` |
| `ue-material-authoring`（wiring、graph-editing、instances-and-apply、diagnosing、reuse-and-scale） | `ue-materials-rendering/references/material-graph-authoring.md` | `technical-artist` |
| `ue-sequencer`（black-screen-causes、frame-boundaries、engine-version-matrix、red-lines） | `ue-sequencer-cinematics/references/sequencer-editor-workflow.md` | `technical-artist` |
| `ue-animation-retargeting`（api、measurement） | `ue-animation-system/references/ik-retargeting.md` | `ue-animation-specialist` |
| `ue-pcg-scattering`（wiring） | `ue-procedural-generation/references/pcg-editor-authoring.md` | `technical-artist` |
| `ue-landscape` | `ue-procedural-generation/references/landscape-rvt.md` | `technical-artist` |
| `ue-geometry-editing`（api） | `ue-procedural-generation/references/geometry-script.md` | `technical-artist` |
| `ue-project-audit`（performance-diagnosis、experimental-verification、report-format） | `ue-performance-optimization/references/perf-diagnosis-and-audit.md` | `performance-analyst` |
| `ue-system-diagnostics` | `ue-testing-debugging/references/editor-diagnostics.md` | `qa-tester` |
| `ue-actor-placement` + `ue-level-organize` + `ue-editor-inspection` | `ue5-mcp/references/editor-scene-ops.md` | `tools-programmer` |
| `ue-blueprint-graph-editing`（writing-graphs、node-types-and-traps、members-and-events、anim-blueprints） | `ue5-mcp/references/blueprint-graph-editing.md`（`ue-blueprint-specialist` 加为 consulted） | `tools-programmer` |
| `ue-content-import-organize` | `ue-editor-tools/references/content-import-organize.md` | `tools-programmer` |
| `ue-widget-umg-layout` | `ue-ui-umg-slate/references/widget-blueprint-authoring.md` | `ue-umg-specialist` |
| `ue-cpp-workflow` | `ue-module-build-system/references/common-build-errors.md`（LNK2005 / MinimalAPI、UHT 报错表、`CoreRedirects`、打包才暴露的编辑器依赖、只修第一条）+ `ue-build` §2（Live Coding 带不过去的改动） | `unreal-specialist` / `devops-engineer` |
| `ue-ai-render-from-blockout` | `asset-spec/references/blockout-reference-capture.md`（白盒截图作构图参考；本 studio 只写提示词，生成仍需用户确认） | `art-director` |
| `ue-skill-creator`（authoring-standard 等） | `<STUDIO>/docs/skill-authoring-conventions.md` §7（`## Coverage` 两行、负例只写真踩过的坑、「被证伪」才改） | — |

每个被改动的 skill：`description` 补触发词（≤ 320 字符）、`Activation` 加一条指向新参考、
`Verification Checklist` 补可判真假的条目、`metadata` 记 `provenance` / `upstream-license` /
`verified`；`<STUDIO>/studio-tests/skills/knowledge/<skill>.md` 加一条手写用例（重生成时保留）。
**Loading Table（`code-pipeline.md`）未改**——吸收内容未对锁定引擎核实（`/skill-hunt` §5b）。

### 未吸收的上游内容 / Left out

| 上游内容 | 原因 |
|---|---|
| `packages/cli/claude-plugin/agents/uebox-member.md`、`uebox-acceptor.md`、`skills/uebox-team` | 完全建在 UEBox 本地 HTTP MCP 服务（`127.0.0.1:17861`、`team_join` / `team_report` / 资产锁 / 快照）上，脱离 UEBox 无法运行。本 studio 的等价物已存在：制作人 / 编排 = `producer` 与 `team-*` skill；队员 = 41 个专职 agent；独立验收员 = `qa-lead` / `qa-tester` 经 `/story-done`、`/smoke-check`（PASS / FAIL / NOT ASSESSED）；「一个编辑器同一时刻只有一个 agent 写」= 协作规则 Parallel Task Protocol 第 5 条。其可取原则（验收者不建造、不修复、只读、改动后旧 PASS 作废）已由这些流程覆盖，不新建 agent |
| `packages/cli/skills/uebox` | UEBox CLI 使用说明 |
| `.agents/skills/unreal-box-*` | UEBox 应用自身的开发流程（feature / ship / verify / support） |
| 非 UE skill（`deep-research`、`image-generation`、`task-to-video`、`sound-effects`、`blender-ue-pipeline`、`ai-3d-asset-production` 等） | 不在「UE skill」范围；依赖 UEBox 的 AIGC / 资产库服务 |
| `plugin/UnrealAgentLink`（MIT） | 另一个编辑器插件；本 studio 走 Epic `ModelContextProtocol` |
| 分支本身的改动（大结果存档 / `result_query` 按需查询） | 应用层 TypeScript，不是 skill |
| 上游插件自身行为：图片导入自动生成 PBR 材质实例、按文件名猜贴图类型、OBJ 默认 ×100、`restore_all` 记账、`arrange` 排布、`snap_to_floor` 回执措辞等 | 属于 UnrealAgentLink 实现而非引擎行为；只保留其背后的引擎事实（例：贴图 sRGB/压缩对照、按包围盒排布而非按枢轴算） |

## 2. 工具映射 / How UEBox tools were converted

UEBox 工具名在参考文件里一律不出现；每份参考开头有「Driving it from this studio」表，按**能力**映射
（确切工具名以 `describe_toolset` 为准）：

| UEBox 工具族 | 本 studio 通道 |
|---|---|
| `material_*` | Epic 材质 toolset；`unreal.MaterialEditingLibrary` |
| `sequence_*` | `AnimationAssistantToolset` 的 Sequencer 工具；MovieScene Python；MRQ（`MoviePipelineQueueSubsystem`） |
| `anim_retarget` / `anim_measure` / `anim_preview` | `IKRigController` / `IKRetargeterController` / `IKRetargetBatchOperation`；`AnimationLibrary` 取骨骼姿势后自行合成组件空间 |
| `pcg_*` | `PCGToolset`；`unreal.PCGGraph` |
| `landscape_*` | 编辑器 Python / New Landscape 面板；RVT 体积与属性走 `ActorTools` / `ObjectTools` |
| `mesh_describe` / `mesh_optimize` / `ue_content_set_properties` | `StaticMeshTools` / `ObjectTools`；`StaticMeshEditorSubsystem`；Geometry Script |
| `ue_capture_perf_trace` / `ue_insights_trace` / `ue_find_heavy_assets` / `ue_project_asset_ranking` | CSV Profiler（`CsvProfile Start/Stop`）、Unreal Insights（`Trace.Start/Stop`）、资产注册表标签、Size Map |
| `ue_run_console_command` / `ue_run_python_script` / `ue_manage_plugin` / `ue_get_crash_logs` / `ue_zen_server` | `EditorAppToolset` CVar、`ProgrammaticToolset.execute_tool_script`、`PluginToolset`、`Saved/Crashes/`、ZenServer HTTP（`127.0.0.1:8558`） |
| `ue_spawn_actor` / `ue_set_transform` / `ue_get_actor` / `level_organize_actors` / `ue_screenshot` / `ue_focus_viewport` / `ue_get_levels` / `ue_*_config` | `ActorTools` / `SceneTools` / `EditorAppToolset` / `ConfigSettingsToolset`；`EditorActorSubsystem`、`set_folder_path` |
| `blueprint_*` | `BlueprintTools`（`write_graph_dsl`、`add_component_bound_event`、`add_event_dispatcher`、`set_variable_*`、`set_parent`、`compile_blueprint`…；AnimGraph 走逐节点 API） |
| `ue_content_*` / `ue_datatable_*` / `ue_fixup_redirectors` | `AssetTools` / `TextureTools` / `DataTableTools`；`AssetImportTask`、`rename_assets`、`migrate_packages` |
| `widget_*` | `UMGToolSet` / `SlateInspectorToolset`；上屏走 Lyra UI 层（`ue-lyra-ui`），不照搬 `AddToViewport` |
| `cpp_*` | `/ue-build` 门禁 + `LiveCodingToolset.CompileLiveCoding`（迭代，不替代门禁） |
| `generate_image` | 无等价工具；`/asset-spec` 只写提示词，生成始终需用户确认 |

凡映射里写到但本仓库未实测的 Python 调用（如 `MP_FRONT_MATERIAL` 的脚本暴露、`AnimationLibrary`
的确切函数名、`StaticMeshEditorSubsystem` 的 LOD / 凸包调用），参考文件里都写明「先 `hasattr` /
`help()` 核对」，不当成已核实。

## 3. 裁决 / Reconciliations

| 冲突 | 裁决 |
|---|---|
| 上游 `ue-widget-umg-layout` 在玩家蓝图 BeginPlay 里 `CreateWidget` + `AddToViewport` | 本 studio Lyra 架构强制：游戏 UI 进 Lyra UI 层；`AddToViewport` 只用于一次性原型 |
| 上游「按 E 交互先绑旧式输入映射」 | Lyra 项目走 input config + InputTag（`ue-lyra-input`） |
| 上游 `cpp_compile` 热补丁可作为完成 | Live Coding 只是迭代；门禁仍是 `/ue-build` 冷编辑器目标构建（与 Epic 合并裁决一致） |
| 上游性能工具自动 `restore_all` | 本 studio 无此记账：参考里改为「记下原值、收尾全部还原、`ShowFlag` 还原为 `2`」 |
| 上游 `ue-ai-render-from-blockout` 直接调用生图 | `/asset-spec` 规则：只产出提示词，调用外部生图始终需确认 |
| 上游 `ue-skill-creator` 写入应用数据目录、「自动沉淀」模式 | 本 studio 写 skill 一律走审批（<STUDIO>/STUDIO.md 协作协议）；只吸收方法论 |
| CSV Profiler 输出目录（上游未写；本地 `profiling-commands.md` 写 `Saved/Profiling/CSVStats/`） | 新参考写「`Saved/Profiling/` 下，见 profiling-commands」，不另立一个可能冲突的路径 |
| `GetActorBounds` 半尺寸 vs 上游工具返回全尺寸 | 参考写明「先确认工具返回的是哪种再决定是否翻倍」 |

## 4. 跟进上游 / Re-syncing

1. `GIT_LFS_SKIP_SMUDGE=1 git clone --depth 1 --branch <branch> https://github.com/ueboxai/uebox <dir>`
2. `git -C <dir> diff dc7d643 -- resources/skills/ue-*` —— 只看 UE skill 的变化。
3. 每处变化先过 `/skill-hunt` §5a（注入 / 越权）→ §5c（死链与外来约定：UEBox 工具名、
   `ue-*` 兄弟 skill 名、`.agents/` 路径都是外来约定，必须转换）→ 判断是引擎事实还是插件行为。
4. 引擎事实合进 §1 表里对应的参考文件，更新该 skill `metadata.provenance` 的提交号与本文抬头。
5. 跑 `/studio-doctor` 与 `/skill-test static <skill>`。

## 5. 上游许可 / Upstream license

上游以 Apache License 2.0 发布（https://www.apache.org/licenses/LICENSE-2.0）。本 studio 的参考文件为
**改写**并保留出处（每份参考开头的 Provenance 块、各 skill `metadata.provenance` /
`upstream-license`）；改动性质：工具步骤转换为本 studio 通道、删去上游插件专有行为、按本 studio
格式重组并补核对清单。上游仓库未附 `NOTICE` 文件。
