# scenario-unreal — Scenario's Unreal expert toolkit (vendored)

The Python modules behind the ten `scenario-unreal-*` skills of
[`scenario-labs/skills`](https://github.com/scenario-labs/skills/tree/main/skills/game-engines/unreal),
vendored verbatim. Their knowledge (workflows, procedures, expert notes, review rubrics, editor
paths, sources) lives in the studio skills that own each domain; this folder only holds the code
those references call.

| Field | Value |
|---|---|
| Upstream | `scenario-labs/skills` @ `5a7460b` (2026-10-29), `skills/game-engines/unreal/*/scripts/` |
| Origin | ported by Scenario from `edemaistre/unreal-expert-skills` v0.1 (built 2026-09-24) |
| License | MIT, © 2026 Scenario Inc. — `LICENSE` in this folder |
| Upstream target | UE 5.8 on macOS Apple Silicon; engine-path discovery also covers Windows and Linux |
| **Engine status** | **UNVERIFIED.** Upstream states nothing ran inside Unreal: every `unreal.*` call, cvar and command is "not yet run in Unreal". Only the offline layers (system Python, fake `unreal` module) were tested — in the upstream author's build project, which is not here |
| Merge record | `<STUDIO>/engine-reference/unreal/scenario-ue-mcp-merge.md` |

## Layout

The family layout is kept on purpose: the specialists find the lead's shared toolkit through
`../../scenario-unreal-expert/scripts`, so moving a folder breaks their imports.

| Folder | Module(s) | Knowledge lives in |
|---|---|---|
| `scenario-unreal-expert/scripts/` | `ue_env`, `ue_run`, `ue_remote`, `ue_review`, `ue_audit`, `ue_stat` (shared toolkit) | `/ue-editor-tools` `references/scenario-expert/` |
| `scenario-unreal-pipeline-automation/scripts/` | `ue_pipeline`, `ue_pipeline_job`, `ue_contact_sheet_job` | `/ue-editor-tools` `references/scenario-pipeline-automation/` |
| `scenario-unreal-animation/scripts/` | `ue_anim` | `/ue-animation-system` `references/scenario-animation/` |
| `scenario-unreal-cinematics/scripts/` | `ue_cine`, `cine_render_callbacks` | `/ue-sequencer-cinematics` `references/scenario-cinematics/` |
| `scenario-unreal-gameplay/scripts/` | `ue_gameplay`, `ue_gameplay_cpp` | `/ue-gameplay-framework` `references/scenario-gameplay/` |
| `scenario-unreal-lighting-rendering/scripts/` | `ue_light` | `/ue-materials-rendering` `references/scenario-lighting-rendering/` |
| `scenario-unreal-materials/scripts/` | `ue_materials` | `/ue-materials-rendering` `references/scenario-materials/` |
| `scenario-unreal-performance/scripts/` | `ue_perf` | `/ue-performance-optimization` `references/scenario-performance/` |
| `scenario-unreal-vfx/scripts/` | `ue_vfx` | `/ue-niagara-effects` `references/scenario-vfx/` |
| `scenario-unreal-world-building/scripts/` | `ue_world` | `/ue-world-level-streaming` `references/scenario-world-building/` |

Findings and docstrings inside the modules still name the upstream skills (`scenario-unreal-*`);
read them through this table.

## Using it

```bash
py -X utf8 -c "import os, sys; sys.path.insert(0, os.environ['DSH_UE_STUDIO_ROOT'] + '/tools/scenario-unreal/scenario-unreal-expert/scripts'); import ue_env; print(ue_env.find_engine())"
```

On Windows use `py -X utf8` (the studio's Python, see `/skill-hunt` Step 2); elsewhere `python3`.
The channels (Epic MCP, Editor Python over Remote Execution, headless `-run=pythonscript`,
Remote Control, console, UAT) and the call each toolkit function makes are in
`<STUDIO>/skills/ue-editor-tools/references/scenario-expert/toolkit-map.md`.

Studio rules that apply to every call:

- **Not a gate.** `/ue-build` is the compile and test gate; a toolkit job passing is not a build.
- **Engine APIs are unverified.** Before a story relies on a call, confirm it against the pinned
  engine with `/learn-engine-api` (`<STUDIO>/engine-reference/unreal/VERSION.md` names the pin).
- **Python in the editor is a privileged write** (`/ue5-mcp` §0.3): give each job the approval
  the edit it performs would need; save before, one mutating agent per editor.
- **Evidence.** A player-observable change still needs a retained screenshot in
  `production/qa/evidence/` (`<STUDIO>/docs/run-and-observe.md`).

## Checks

```bash
python3 -I "$DSH_UE_STUDIO_ROOT/tools/scenario-unreal/tests/test_family_imports.py" -v
```

Every module imports with system Python (a module that needs the editor's `unreal` is skipped,
by name), and every `scenario-unreal-*` path a module builds names a folder here. It guards the
layout, nothing in-engine.

## Re-syncing

```bash
git clone --depth 1 https://github.com/scenario-labs/skills <dir>
python3 -I "$DSH_UE_STUDIO_ROOT/tools/scenario-unreal/port_from_upstream.py" <dir>/skills/game-engines/unreal .
python3 -I "$DSH_UE_STUDIO_ROOT/tools/scenario-unreal/tests/test_family_imports.py"
```

`port_from_upstream.py` rewrites the reference folders and replaces the `scripts/` folders here
wholesale; review the diff, re-run the §5c dead-path triage it documents (`FIXUPS`), then follow
the merge record's re-sync steps.
