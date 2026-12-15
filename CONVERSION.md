# Conversion notes

This document records how the Claude Code studio was translated into a DSH bundle.
The authoritative inventory is generated into `studio/manifest.json`.

## Summary

| Claude Code studio asset | DSH representation |
|---|---|
| 162 skill directories (`SKILL.md` + resources) | 162 DSH skills in `studio/skills/`, loaded by `dsh-skill-filesystem` |
| 162 user-invocable skills | `/name` DSH skills; argument hints are preserved as a header and in metadata |
| 68 skills with `!` shell preludes | explicit **DSH preflight** command blocks; not auto-run |
| 7 skills using `$ARGUMENTS` | text replaced by "the invocation arguments" |
| 49 agent cards | 49 role presets `ue-studio-<role>` plus root `ue-studio` |
| Claude `Agent` tool with `subagent_type` | official `subagent` tool with `agent_preset: ue-studio-<role>` |
| Claude tool names | mapped once in the preset context section (see below) |
| `.claude/` docs, rules, scripts, hooks and settings | `studio/` runtime with converted framework paths |
| root `CLAUDE.md` | adapted studio charter in `studio/STUDIO.md`, used as the root persona |
| root docs + engine reference | `studio/workflow-docs/`, `studio/engine-reference/` |
| `.mcp.json` entry | disabled DSH MCP server rows (`unreal-mcp`, `animloco`) |
| VibeUE / BlueprintDumpTool / AnimLoco / anim-dump | Unreal plugin sources + adapted installer; still Unreal plugins |

## Skills

- Frontmatter is rewritten to DSH fields: `name`, `description`,
  `user-invocable`, optional `disable-model-invocation`, and `metadata`.
  Claude-specific fields (`argument-hint`, `allowed-tools`, `model`,
  `portability`, source version/date/license) are retained inside `metadata`.
- Every skill keeps its name and description. Names are validated as DSH
  kebab-case and must be unique.
- A DSH invocation line is inserted below the frontmatter, for example
  `> **DSH invocation:** /setup-engine [unreal] [version]`.
- Shell preludes are converted per occurrence to a visible block telling the
  agent to run the command and use its output. The context section repeats this
  rule. Some surrounding prose that referred to the auto-rendered block may
  still say "the config block"; the DSH preflight output is authoritative.
- The source's shell-native arguments (`$ARGUMENTS`, `${ARGUMENTS}`) are replaced
  with "the invocation arguments"; the DSH skill loader does not substitute a
  template variable.
- Framework paths are rewritten to `<STUDIO>/...` in prose and to
  `$DSH_UE_STUDIO_ROOT/...` in shell code fences. `<STUDIO>` is an instruction
  placeholder; the preset prompt gives the actual absolute path.
- `CLAUDE_SKILL_DIR` and `CLAUDE_PROJECT_DIR` references are adapted where they
  occur in converted instructions. `CLAUDE.md` refers to `studio/STUDIO.md`.

### Overridden skills

Two skills are deliberately rewritten after the mechanical pass:

- `setup-mcp` — the installer now returns DSH connection instructions and
  installs Unreal-side channels without creating a project `.mcp.json`.
- `studio-doctor` — checks the DSH runtime, required tools, and project state
  instead of walking the removed Claude `.claude/` layout.

All other skills are mechanically converted. Skills whose maintenance scope
targets the original Claude repository layout remain present, but their checks
should be read with the DSH differences in mind. The plugin's own test suite is
the authority for this bundle's structure.

## Path map

| Source path form | DSH runtime |
|---|---|
| `.claude/skills/...` | `<STUDIO>/skills/...` |
| `.claude/agents/...` | `<STUDIO>/agents/...` |
| `.claude/docs/...` | `<STUDIO>/docs/...` |
| `.claude/hooks/...` | `<STUDIO>/hooks/...` |
| `.claude/scripts/...` | `<STUDIO>/scripts/...` |
| `.claude/rules/...` | `<STUDIO>/rules/...` |
| `docs/engine-reference/...` | `<STUDIO>/engine-reference/...` |
| `docs/WORKFLOW-GUIDE.md`, `docs/COLLABORATIVE-DESIGN-PRINCIPLE.md`, `docs/CLAUDE.md` | `<STUDIO>/workflow-docs/...` |
| `tools/<known tool dirs>/...` | `<STUDIO>/tools/...` |
| `CLAUDE.md` | `<STUDIO>/STUDIO.md` |
| project-owned `design/`, `production/`, `source/`, `project.yaml` and project docs | unchanged |

`studio/tools/` is bulk-copied from the tracked source. Tool code is not
rewritten wholesale: tools that intentionally walk the original `.claude` layout
or modify the source studio remain maintenance/reference tooling. The Unreal MCP
installer, which is part of this bundle's user-facing setup, is adapted
explicitly. Tool Markdown documentation gets the same path conversions.

## Agents

- The root `ue-studio` preset is based on the DSH 0.3.0-rc.2 standard preset's
  tool composition. Its persona is the adapted studio charter; its
  `agent-instructions` row loads only `AGENTS.md` (not a legacy `CLAUDE.md`).
  The root subagent tool lists all 49 role preset ids and uses depth 3.
- Each role preset contains its source role persona, the source description and
  focus skill list, the runtime context, and only the official tool packages its
  source `tools`/`disallowedTools` fields call for:
  - file/read/write tools for all roles (the source role cards all include
    Read/Glob/Grep/Write/Edit);
  - a platform-native shell tool only where Bash was allowed;
  - web tools where WebSearch/WebFetch was allowed;
  - skill access and the studio skill directory;
  - subagent delegation only for the five roles that declared the Agent tool:
    `technical-director`, `technical-artist`, `lead-programmer`,
    `unreal-specialist`, `anim-blueprint-architect`.
- Every role gets its own skill provider, with watching disabled to keep 49
  mounted role revisions cheap. The root provider resolves only the studio
  skill directory from this package; it does not attempt to resolve DSH's
  `dsh-doc` skill from the plugin's own outside-installation location.
- The role presets enforce top-level tool availability by composition. They do
  not reproduce Claude's per-command Bash allow-patterns, model tiers, maxTurns
  or agent memory.
- Both the root and role presets mount the package's `context.js` subpath. It
  registers one system-prompt section containing the absolute runtime path, the
  `<STUDIO>` convention, the tool mapping, and the DSH-vs-Claude differences. The
  section uses `interpolate: false`; no `{{...}}` variables are evaluated there.
- `CLAUDE_SKILLS` / `skills` focus lists are included as a "Studio skills to
  consult for this role" line, not preloading.

## Runtime and CLI

- `index.js` registers one `DSH_*` shell environment variable through
  `ctx.shellEnv` (`DSH_UE_STUDIO_ROOT`). It uses no network and adds no tool.
- The runtime is the installed `studio/` folder. No initializer copies it into
  the project; `<STUDIO>` resolves through the context prompt, and the shell
  variable points there.
- Core helper scripts that contained literal `.claude/...` paths now use
  `$DSH_UE_STUDIO_ROOT` for framework assets while continuing to use the project
  root/cwd for project data. Relative helper-to-helper paths under the runtime
  preserve the original layout.
- The agent-check and compatibility-inventory Python snippets that directly
  joined `.claude` are patched to use the DSH runtime root.
- The project config starter is at `studio/templates/project.yaml`; `/start` can
  create a missing `project.yaml` after asking. `/start` and the other skills
  still consider design/production/project docs as workspace data.
- Claude hooks are not registered. The `studio/hooks/` scripts that other skills
  call as helpers remain runnable with the runtime environment; the 15 Claude
  hook life-cycle runs are not automatically triggered.
- The Unreal installer was adapted to change its default AnimLoco deployment to
  a project copy and to avoid writing `.mcp.json`. It stores channel bookkeeping
  but that file is not read by DSH.

## MCP

- The checked-in `.mcp.json` entry (`unreal-mcp`, HTTP 127.0.0.1:8000/mcp) is
  reproduced as an official DSH `mcp-manager/server` row. A second optional row
  represents AnimLoco's port 8017. Both are disabled by default.
- The DSH row ids are `ue-studio-mcp-unreal` and `ue-studio-mcp-animloco`;
  their server names are `unreal-mcp` and `animloco`.
- The Unreal MCP installer's UI text still contains some inherited
  `.mcp.json` wording. Its actual `MCPJSON` target is a DSH-owned state file
  under `$DSH_HOME`; the `/setup-mcp` skill explains that DSH connections are
  enabled/added separately.
- `ue-mcp` and `anim-dump` are project-specific stdio servers; they need an entry
  added through DSH's MCP settings after the Unreal side is installed.
- Unreal MCP extension plugins stay Unreal plugins. Their tracked source is
  bundled so the installer can deploy it; they are not loaded into DSH.

## Known gaps

1. Claude hooks, deny rules, how a skill's `allowed-tools` is enforced, model tier
   routing, `maxTurns`, and project agent memory are intentionally not emulated.
2. The mechanical conversion cannot make every specialist maintenance workflow
   (for example the Claude repository's ecosystem/distillation scripts) fully
   aware of the DSH layout. The bundle's own tests validate what ships; tools
   whose own scripts assume a Claude checkout remain source-maintenance tools.
3. The 49 role presets and the 162 skills are intentionally comprehensive. This
   adds preset-roster entries and per-preset skill provider overhead.
4. Some inherited reference prose still discusses `.mcp.json`, `/mcp`, Claude
   hooks, or Claude Code; the preset context tells the agent not to follow those
   literally.
5. The uncommitted AnimLoco source change is not published (see [UPSTREAM.md](UPSTREAM.md)).
6. Optional tool packages that need Node dependencies do not include their
   `node_modules`; install them separately if used. The core studio skill runtime
   does not require those packages.

## Verification

`tests/test_bundle.py` checks frontmatter, all preset rows and allowlists,
MCP defaults, required runtime directories, absence of Claude-only placeholders,
license/provenance files, and smoke-runs the YAML/config helpers, project state,
config dry-run, and the Unreal MCP installer's help/status paths in a temporary
project. It never reads or writes the real DSH profile or an Unreal project.
