# Directory Structure

```text
/
├── $DSH_UE_STUDIO_ROOT/STUDIO.md                    # Master configuration
├── project.yaml                 # Machine-readable project config — engine, modes, stage (source of truth)
├── $DSH_UE_STUDIO_ROOT/                     # Agent definitions, skills, hooks, rules, docs
├── Source/<Module>/             # Game C++ source — THE CODE ROOT (UnrealBuildTool modules), see below
├── Content/                     # Unreal assets (.uasset/.umap) — editor-owned, never hand-written
├── Config/                      # Unreal .ini config (DefaultEngine.ini, DefaultGame.ini, ...)
├── Plugins/                     # Project plugins (GameFeatures, CommonUser, ...)
├── <Project>.uproject           # Created by the Unreal editor, not by CCGS
├── assets/                      # Source art/audio/data before import (DCC files, JSON data, shader sources)
├── design/                      # Game design documents (gdd, narrative, levels, balance)
├── docs/                        # Technical documentation (architecture, api, postmortems)
│   └── engine-reference/        # Curated engine API snapshots (version-pinned)
├── tests/                       # Game test suites (unit, integration, performance, playtest)
├── tools/                       # Build and pipeline tools (ci, build, asset-pipeline)
├── prototypes/                  # Throwaway prototypes (isolated from Source/)
├── production/                  # Production management (sprints, milestones, releases)
│   ├── session-state/           # Ephemeral session state (active.md — gitignored)
│   └── session-logs/            # Session audit trail (gitignored)
└── $DSH_UE_STUDIO_ROOT/studio-tests/                # QA for the skills/agents themselves — /skill-test, /skill-improve
```

## The code root is `Source/<Module>/`

**UnrealBuildTool only builds modules it discovers under `Source/`.** A C++ file
placed anywhere else is never compiled and never appears in the editor, so the work
is silently inert. Content (`.uasset`, `.umap`) lives in `Content/` and is created
by the editor, never hand-written.

| Path | Holds | Owner |
|---|---|---|
| `Source/<Module>/` | Game module C++ (`<Module>.Build.cs`, `Public/`, `Private/`) | programmers + `unreal-specialist` |
| `Source/<Module>/<System>/` | One gameplay system (e.g. `Source/MyGame/Combat/`) | the story's programmer agent |
| `Source/<Module>Editor/` | Editor-only module (tools, detail customizations) | `tools-programmer` |
| `Source/<Module>Tests/` | Editor-only Automation test module (`Private/Unit/`, `Private/Integration/`) | `qa-tester` (created by `/test-setup`) |
| `Plugins/<Plugin>/Source/` | Plugin and GameFeature modules | `unreal-specialist` |
| `Content/` | Blueprints, maps, materials, widgets | editor only — agents describe, never write |

**Every project starts on Lyra** (`/setup-engine` § 7.5): either the Lyra Starter
Game, where `<Module>` is `LyraGame` and Lyra's own files are upstream, or a blank
C++ project into which `/lyra-bootstrap` writes the Lyra architecture (framework
plugins under `Plugins/`, the core in `Source/<Module>/`, class map in
`docs/architecture/lyra-baseline.md`).
`<STUDIO>/docs/code-root-resolution.md` § Lyra projects says where new code goes.

**Resolve `<Module>` before writing any source file** — read it from the
`.uproject` `Modules` array (or the single directory under `Source/`), per
`<STUDIO>/docs/code-root-resolution.md`. Where a skill, rule or template says
"the code root", substitute `Source/<Module>/`.

**Tests follow the same rule** — UBT decides what they see. Automation tests
compile only inside a module: `Source/<Module>Tests/Private/` (the editor-only
test module `/test-setup` creates — `Unit/[System]/`, `Integration/[System]/`).
A test anywhere else is never built: "No automation tests matched". `tests/`
holds the smoke list and test documentation, never compiled code; read
`tests/unit/[system]/` anywhere as the test module plus `[System]/`.
