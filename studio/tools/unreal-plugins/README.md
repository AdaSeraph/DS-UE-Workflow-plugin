# unreal-plugins — editor plugins shipped with the template (opt-in)

Plugins here are **not** built into a project by default. UnrealBuildTool only compiles what sits
under the project's `Plugins/`, so a plugin in this folder is inert until a developer installs it.

| Plugin | Upstream @ commit · license | Needs | Install | Agent guide |
|---|---|---|---|---|
| `AnimLoco/` | first-party (`Claude-Code-Game-Studios`) · MIT | UE **5.8+**, `ModelContextProtocol`, `PythonScriptPlugin`, `PoseSearch`, `Chooser`, `AnimationWarping`, `ControlRig`, `IKRig`, `Mover` (`BlueprintDumpTool` optional) | `python <STUDIO>/tools/anim-build/sync_animloco_plugin.py --all --junction` (creates NTFS directory junctions in `<project>/Plugins/AnimLoco`), then build target | `<STUDIO>/tools/unreal-plugins/AnimLoco/README.md`; `AgentSkills` `animloco-*` |
| `BlueprintDumpTool/` | `knight-scripts/ue5-blueprint-dump-tool` @ `64a0199` (plugin 1.0.0) · MIT, © 2026 knight-scripts | UE 5.4–5.8 (version guards in its source), editor only; no MCP needed | copy or junction to `<project>/Plugins/BlueprintDumpTool`, regenerate project files, build (ask first) | `<STUDIO>/skills/ue5-mcp/references/blueprint-distillation.md`; integrated into `AnimLocoAnimGraphTools.dump_blueprint_structured` |
| `VibeUE/` | `kevinpbuckley/VibeUE` @ `4b0486e` (plugin 5.0) · MIT, © 2025 Kevin Buckley / Buckley Builds LLC | UE **5.8+**, Epic's `ModelContextProtocol` server enabled (`setup-mcp.sh epic`) | `bash <STUDIO>/tools/mcp/setup-mcp.sh vibeue` (copies to `<project>/Plugins/VibeUE`, enables it in the `.uproject`; asks first, `--dry-run` shows the plan) | `<STUDIO>/skills/ue5-mcp/references/vibeue.md` |

## VibeUE: what differs from upstream

- 28 of its 39 skills (`Content/Skills/*/SKILL.md`) had a blockquote telling the agent to call an
  external MCP tool (`unreal-engine-skills-manager`) that this template does not install; it was
  removed (skill-hunt §5a). Nothing else was changed; line endings are upstream's.
- Not copied: `test_prompts/` (upstream's QA prompt fixtures — several say "force delete without
  asking"), `FAB-*.md` (store listing copy), `Content/FabImages/` (store screenshots).
- **Do not run `VibeUE.GenerateAgentConfig`**: it writes a managed block into the project's legacy `CLAUDE.md` (whereas DSH reads `AGENTS.md`).
- Network-reaching tools (`deep_research`, `terrain_data`, the Fab client) run only when the user
  asked for that lookup.

Re-sync: `python3 -I <STUDIO>/tools/ue-ecosystem/port_upstreams.py <hunt-dir> .` (see
`<STUDIO>/tools/ue-ecosystem/README.md`). Merge record: `<STUDIO>/engine-reference/unreal/ue-ecosystem-merge.md`.

## BlueprintDumpTool: what differs from upstream

Nothing: `BlueprintDumpTool.uplugin`, `Source/`, `README.md`, `IMPROVEMENT_PLAN.md` and `LICENSE`
are upstream's files at `64a0199`, unchanged. Read-only by construction (no `Modify`, no save;
it writes text files under `<project>/Saved/`). Its dumper classes are not exported, so other
modules (the `anim-dump` extension) drive its console commands. Merge record:
`<STUDIO>/engine-reference/unreal/mcp-blueprint-introspection-merge.md`.
