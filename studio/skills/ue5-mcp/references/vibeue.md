# VibeUE — Epic MCP expansion, shipped in this repository / 随仓库提供的 Epic MCP 扩展

> **Provenance.** `kevinpbuckley/VibeUE` @ `4b0486e` (plugin 5.0, `EngineVersion` 5.8.0; MIT,
> © 2025 Kevin Buckley / Buckley Builds LLC), vendored whole in `<STUDIO>/tools/unreal-plugins/VibeUE/`
> on 2026-11-02 at the user's request ("port it into my own system; no extra downloads").
> One change from upstream: a blockquote telling the agent to call an external MCP tool
> (`unreal-engine-skills-manager`) was removed from 28 of its skills (skill-hunt §5a).
> `test_prompts/`, `FAB-*.md` and the Fab screenshots were not copied. Record:
> `<STUDIO>/engine-reference/unreal/ue-ecosystem-merge.md`.
>
> **Engine: UNVERIFIED here.** Upstream targets UE 5.8+; nothing was compiled or run in this
> template. The plugin needs Epic's `ModelContextProtocol` + `ToolsetRegistry`, which exist from
> 5.8 only — **on a pin below 5.8 do not install it.**

## What it is / 是什么

VibeUE is not a separate MCP server. It is an editor plugin that registers into Epic's own
server (§0), so it appears on the same endpoint (`http://127.0.0.1:8000/mcp`) beside Epic's
toolsets:

1. **Toolsets** — 37 `U*Service` classes registered as `UToolsetDefinition`s
   (`LandscapeService`, `MetaSoundService`, `AnimMontageService`, `BehaviorTreeService`,
   `TransactionService`, `PerformanceService`, …). Each method is an AICallable tool through
   `call_tool`, and also `BlueprintCallable`, so Python reaches it as
   `unreal.<Name>Service.<method>()`.
2. **Utility tools on the endpoint** — `execute_python_code`, `discover_python_module`,
   `discover_python_class`, `discover_python_function`, `list_python_subsystems`,
   `deep_research`, `terrain_data`.
3. **AgentSkills** — 39 skill packs under `Content/Skills/<name>/SKILL.md`, registered as native
   `UAgentSkill`s and served by Epic's `AgentSkillToolset` (`ListSkills`, then `GetSkills`), the
   same mechanism §0.4 describes for project Agent Skills.

What it adds over Epic's toolsets: landscape and foliage, landscape materials and RVT, map
blockout, real-world terrain; MetaSound and SoundCue graphs; AnimSequence keyframes, Montages,
AnimBP state machines, Skeleton edits; Niagara colour curves and scratch-pad HLSL; UMG with MVVM;
Behavior Tree and Blackboard editing; UserDefined enums/structs; UV channels; Mutable
Customizable Objects; editor transactions with checkpoints and rollback; a task journal and
resumable bulk maintenance; **profiling** (`frame_timing()` CPU-vs-GPU verdict, Insights traces,
`analyse()`).

## Install (opt-in) / 安装（按需开启）

1. Pin ≥ 5.8 and Epic's server set up: `bash <STUDIO>/tools/mcp/setup-mcp.sh epic`.
2. `bash <STUDIO>/tools/mcp/setup-mcp.sh vibeue` — copies `<STUDIO>/tools/unreal-plugins/VibeUE/` into
   `<project>/Plugins/VibeUE/` and enables it in the `.uproject` (asks before each write;
   `--dry-run` shows the plan). Nothing is downloaded.
3. Build the editor target (`/ue-build`) and restart the editor. The Output Log shows VibeUE's
   toolsets registering; `list_toolsets` lists the `*Service` toolsets.
4. **Do not run `VibeUE.GenerateAgentConfig`.** It writes VibeUE's agent guide into a managed
   block in `<STUDIO>/STUDIO.md` (or `AGENTS.md`). This template's `<STUDIO>/STUDIO.md` is the studio's
   configuration; the guide's content is in this file and in
   `<STUDIO>/tools/unreal-plugins/VibeUE/Content/samples/AGENTS.md.sample`.
5. A free vibeue.com API key (Editor Preferences → Plugins → VibeUE) unlocks only
   `terrain_data`; everything else works without it.

`setup-mcp.sh remove vibeue` disables the plugin in the `.uproject`; delete
`Plugins/VibeUE/` by hand if it should go.

## How to call it / 调用约定

- Discover before calling: `discover_python_class('unreal.<Name>Service', method_filter='…')`
  gives exact signatures; skills say *what* and *why*, discovery says *how*.
- Batch with `execute_python_code`: one round-trip can run a whole multi-step edit through the
  `*Service` classes and the `unreal.*` API. Use `call_tool` for skills and the engine toolsets
  that have no Python path (screenshots).
- Load a skill only when the task needs it:
  `call_tool(toolset_name="ToolsetRegistry.AgentSkillToolset", tool_name="ListSkills")`, then
  `GetSkills` with the skill paths it returns. Offline, read the same file at
  `<STUDIO>/tools/unreal-plugins/VibeUE/Content/Skills/<name>/SKILL.md` (and its sibling `*.md`).
- Group edits in a transaction (`TransactionService`) so a failed batch can be rolled back, and
  read back after every write (§1, §9.3).

## Studio rules on this channel / 本工作室规则

- §0.3 safety rules and §1 session checklist apply unchanged: one mutation at a time, save before
  reading from disk, never hand-write `.uasset`.
- **Network tools only on request.** `deep_research` (DuckDuckGo, `r.jina.ai`, OpenStreetMap
  Nominatim), `terrain_data` (vibeue.com) and the Fab client reach the internet. Call them only
  when the user asked for that lookup, and never pass project content to them.
- **Lyra first.** VibeUE's `gas`, `enhanced-input` and `umg-widgets` skills author assets
  generically; in this template abilities are granted through Lyra ability sets with the ASC on
  the PlayerState (`/ue-gameplay-abilities`), input is tag-routed (`/ue-lyra-input`) and UI goes
  on CommonUI layers (`/ue-lyra-ui`).
- VibeUE's skills are tool manuals for its services. Engine knowledge stays with the studio skill
  that owns each domain (table below); where they disagree on an engine fact, the pinned engine's
  source decides.

## Skill routing / skill 对照表

`<name>` = `<STUDIO>/tools/unreal-plugins/VibeUE/Content/Skills/<name>/SKILL.md`.

| VibeUE skill | Studio owner skill |
|---|---|
| `vibeue` (master guide: Python API, discovery, batching) | `/ue5-mcp` (this file) |
| `level-actors`, `viewport` | `/ue5-mcp` (`references/editor-scene-ops.md`) |
| `blueprints`, `blueprint-graphs` | `/ue5-mcp` (`references/blueprint-graph-editing.md`), `/ue-k2node-custom-nodes` |
| `asset-management`, `bulk-maintenance`, `fab`, `engine-settings`, `project-settings` | `/ue-editor-tools` |
| `enum-struct` | `/ue-data-assets-tables` |
| `materials` | `/ue-materials-rendering` |
| `landscape`, `landscape-materials`, `landscape-auto-material`, `foliage`, `terrain-data`, `map-blockout`, `pcg`, `uv-mapping`, `customizable-object` | `/ue-procedural-generation` |
| `animation-blueprint`, `animation-editing`, `animation-montage`, `animsequence`, `skeleton` | `/ue-animation-system` |
| `niagara-systems`, `niagara-emitters` | `/ue-niagara-effects` |
| `metasounds`, `sound-cues` | `/ue-audio-system` |
| `behavior-trees` | `/ue-ai-navigation` |
| `state-trees` | `/ue-state-trees` |
| `gas`, `gameplay-tags` | `/ue-gameplay-abilities` |
| `enhanced-input` | `/ue-lyra-input`, `/ue-input-system` |
| `umg-widgets` | `/ue-lyra-ui`, `/ue-ui-umg-slate` |
| `pie-testing` | `/ue-testing-debugging` |
| `profiling`, `frame-rate` | `/ue-performance-optimization` |

## Verification / 验证

- [ ] Pin ≥ 5.8 and Epic's server answers `list_toolsets` before VibeUE is installed
- [ ] After install and restart, `list_toolsets` shows the `*Service` toolsets and `ListSkills`
      lists VibeUE's skills
- [ ] `<STUDIO>/STUDIO.md` was not modified by VibeUE (`git diff <STUDIO>/STUDIO.md` empty)
- [ ] No network tool was called without a user request
