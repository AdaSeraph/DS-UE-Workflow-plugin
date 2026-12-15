# Upgrading DeepSeek Harness Game Studios

This guide covers upgrading your existing game project repo from one version
of the template to the next.

**Find your current version** — use the first of these that applies:

- **Cloned the template, or merged it:** `git describe --tags --abbrev=0` prints
  the newest release tag in your history, for example `v1.1.2`.
- **`framework.version` in `project.yaml`:** the version the file was last stamped
  with. It can lag behind after an upgrade that kept your own `project.yaml`, and a
  project from before 1.1 has no `project.yaml`.
- **`CHANGELOG.md`:** `grep -m1 '^## \[' CHANGELOG.md` prints the newest release it
  lists, which is your version while that file is still the template's.

---

## Table of Contents

- [v1.2.0+ue.5 → v1.2.0+ue.6](#v120ue5--v120ue6) (Unreal-only edition)
- [v1.2.0+ue.4 → v1.2.0+ue.5](#v120ue4--v120ue5) (Unreal-only edition)
- [v1.2.0+ue.3 → v1.2.0+ue.4](#v120ue3--v120ue4) (Unreal-only edition)
- [v1.2.0+ue.2 → v1.2.0+ue.3](#v120ue2--v120ue3) (Unreal-only edition)
- [v1.2.0+ue.1 → v1.2.0+ue.2](#v120ue1--v120ue2) (Unreal-only edition)
- [v1.1.3+ue.2 → v1.2.0+ue.1](#v113ue2--v120ue1) (Unreal-only edition)
- [v1.1.3+ue.1 → v1.1.3+ue.2](#v113ue1--v113ue2) (Unreal-only edition)
- [v1.1.1+ue.1 → v1.1.3+ue.1](#v111ue1--v113ue1) (Unreal-only edition)
- [Unreal-only fork — upgrading a UE project from an older CCGS](#unreal-only-fork--upgrading-a-ue-project-from-an-older-ccgs)
- [Upgrade Strategies](#upgrade-strategies)
- [v1.1.3 → v1.2.0](#v113--v120)
- [v1.1.2 → v1.1.3](#v112--v113)
- [v1.1.1 → v1.1.2](#v111--v112)
- [v1.1.0 → v1.1.1](#v110--v111)
- [v1.0 → v1.1](#v10--v11)
- [v1.0.0-beta → v1.0](#v100-beta--v10)
- [v0.4.x → v1.0](#v04x--v10)
- [v0.4.0 → v0.4.1](#v040--v041)
- [v0.3.0 → v0.4.0](#v030--v040)
- [v0.2.0 → v0.3.0](#v020--v030)
- [v0.1.0 → v0.2.0](#v010--v020)

---

## v1.2.0+ue.5 → v1.2.0+ue.6

**Version:** `1.2.0+ue.6` — command wiring: no skill, agent or MCP channel stands alone.
Released 2026-11-02. What changed, for you: [CHANGELOG.md § 1.2.0+ue.6](CHANGELOG.md).

### What changed

- New `<STUDIO>/docs/workflow-skill-map.md` and `<STUDIO>/skills/studio-doctor/gen-wiring.sh`;
  `doctor.sh` gains the `wiring` section.
- 36 workflow skills gain a closing `## Agent handoff` section (and `Agent` in `allowed-tools`);
  five more gain `Agent` only. `/prototype` (`references/5-implement.md`, `spike-mode.md`) and
  `/vertical-slice` spawn `prototyper` and add `SendMessage` to their allowed tools.
- All 41 agents gain a generated `## Studio Commands` section (before *Unreal Knowledge Skills*
  where they have one, else at the end).
- Docs: `<STUDIO>/STUDIO.md` (one note), `coordination-rules.md`, `ue-skill-map.md`, `agent-roster.md`,
  `skills-reference.md`; five `<STUDIO>/studio-tests` specs restate the handoff.

### Steps for an existing UE project

1. **Merge the framework** (`<STUDIO>/`, `<STUDIO>/studio-tests/`, root docs). If you changed an agent
   file, keep your text and let the generator rewrite only its `## Studio Commands` section.
2. **Your own workflow skills or agents:** add a row per skill to
   `<STUDIO>/docs/workflow-skill-map.md` (choose the owner), make each `studio`-tier skill name
   its owner (an `## Agent handoff` section is enough), then run
   `bash <STUDIO>/skills/studio-doctor/gen-wiring.sh`.
3. **Stamp the version:** set `framework.version: 1.2.0+ue.6` and
   `framework.last_upgraded` in `project.yaml`.
4. Run `/studio-doctor` — `wiring` must report no FAIL.

---

## v1.2.0+ue.4 → v1.2.0+ue.5

**Version:** `1.2.0+ue.5` — twelve UE skill, agent and MCP repositories merged. Released
2026-11-02. What changed, for you: [CHANGELOG.md § 1.2.0+ue.5](CHANGELOG.md).

### What changed

- New skill `/ue-gameplay-cameras` (41 agents, 160 skills: 79 workflow + 81 knowledge).
- 33 knowledge skills gain `references/quodsoler-5.8*/` and/or `references/unrealxu-*/` folders
  plus one Activation line and one checklist line each; `/ue-gameplay-abilities`,
  `/ue-gasp-mover-pipeline` and `/ue-k2node-custom-nodes` have wider descriptions.
- `/ue5-mcp` 3.5.0 (eight sections, four new references), `/ue-uasset-forensics`
  (`references/blueprint-reader.md`), `/ue-testing-debugging` (`references/unrealhub-benchmark/`).
- New in `tools/`: `unreal-plugins/VibeUE/`, `blueprint-reader/` (with `node_modules/`),
  `unrealxu/`, `ue-ecosystem/` (the port script). `<STUDIO>/tools/mcp/setup-mcp.sh` gains `vibeue` and
  `remove vibeue`; `<STUDIO>/tools/mcp/lib/mcp-json.mjs` gains `uproject-disable`.
- `.gitignore`: a last block re-includes `<STUDIO>/tools/blueprint-reader/node_modules/**`.
- Routing: `ue-skill-map.md`, `skills-reference.md`, `skills-index.json`, the agents' tables
  (`unreal-specialist` owns the new skill), `code-pipeline.md` (the new skill is named in the
  "not in this table by design" note), `coordination-rules.md` (Parallel Task Protocol 5),
  `run-and-observe.md`.

### Steps for an existing UE project

1. **Merge the framework** as in the earlier edition sections (`<STUDIO>/`, `tools/`, root docs).
   If your `.gitignore` is your own, add its last block (the `<STUDIO>/tools/blueprint-reader/node_modules`
   re-include) or the reader's dependencies are not committed.
2. **If `<STUDIO>/settings.json` hides claude.ai copies** (`skillOverrides`) and your account has a
   `ue-gameplay-cameras` skill, add `"anthropic-skills:ue-gameplay-cameras": "off"`.
3. **Optional, UE 5.8+:** `bash <STUDIO>/tools/mcp/setup-mcp.sh vibeue` after `epic`. Do not run
   `VibeUE.GenerateAgentConfig` in the editor (it writes into `<STUDIO>/STUDIO.md`).
4. **Stamp the version:** set `framework.version: 1.2.0+ue.5` and
   `framework.last_upgraded` in `project.yaml`.
5. Run `/studio-doctor`.

---

## v1.2.0+ue.3 → v1.2.0+ue.4

**Version:** `1.2.0+ue.4` — MCP is opt-in, with one command to turn it on. Released 2026-10-30.
What changed, for you: [CHANGELOG.md § 1.2.0+ue.4](CHANGELOG.md).

### What changed

- New `<STUDIO>/tools/mcp/` (`setup-mcp.sh`, `lib/mcp-json.mjs`, `tests/`, `README.md`).
- `.gitignore`: `.mcp.json` is now ignored.
- `<STUDIO>/hooks/detect-gaps.sh`: Checks 0e and 0f name the command as the fix.
- `/ue5-mcp` § 0.5 and its two setup references, `/setup-engine` § 12, READMEs: pointers to it.
- No new skills or agents; no settings change.

### Steps for an existing UE project

1. **Merge the framework** as in the earlier edition sections (`<STUDIO>/`, `<STUDIO>/tools/mcp/`, root docs).
2. **If your repository already tracks `.mcp.json`**, the new ignore rule does not untrack it.
   Keep it tracked (nothing changes), or untrack it so each machine keeps its own:
   `git rm --cached .mcp.json`, then commit.
3. **Stamp the version:** set `framework.version: 1.2.0+ue.4` and
   `framework.last_upgraded` in `project.yaml`.
4. Run `/studio-doctor`; optionally `bash <STUDIO>/tools/mcp/setup-mcp.sh status`.

---

## v1.2.0+ue.2 → v1.2.0+ue.3

**Version:** `1.2.0+ue.3` — Scenario's Unreal expert skills and the ue-mcp server merged in.
Released 2026-10-30. What changed, for you: [CHANGELOG.md § 1.2.0+ue.3](CHANGELOG.md).

### What changed

- Eight knowledge skills (`/ue-editor-tools`, `/ue-animation-system`,
  `/ue-sequencer-cinematics`, `/ue-gameplay-framework`, `/ue-materials-rendering`,
  `/ue-performance-optimization`, `/ue-niagara-effects`, `/ue-world-level-streaming`) gain
  `references/scenario-<domain>/` folders; `/ue-animation-system` and `/ue-niagara-effects`
  also gain a `references/ue-mcp-*.md` file; `/ue5-mcp` gains §0b and three
  `references/ue-mcp-*.md` files; `/ue-procedural-generation` gains one Related pointer.
- New `<STUDIO>/tools/scenario-unreal/` (Scenario's Python toolkit, MIT) and template
  `<STUDIO>/docs/templates/ue-mcp.yml`.
- `<STUDIO>/settings.json`: one new deny entry, `mcp__ue-mcp__feedback`.
- `<STUDIO>/hooks/detect-gaps.sh`: new Check 0f (ue-mcp readiness); `.gitignore`: two lines.
- Routing (`ue-skill-map.md`, `skills-reference.md`, `skills-index.json`, agent skill
  tables, knowledge specs, READMEs) carries the wider domains.
- No new skills or agents (41 agents, 159 skills).

### Steps for an existing UE project

1. **Merge the framework** as in the earlier edition sections (`<STUDIO>/`, `<STUDIO>/studio-tests/`,
   `<STUDIO>/engine-reference/`, `<STUDIO>/tools/scenario-unreal/`, root docs).
2. **If you edited one of the touched `SKILL.md` files locally**, merge rather than replace:
   the changes are the `description`, `metadata`, one or two `Activation` lines and two to
   four checklist items (`/ue5-mcp` also gains §0b and a version-history row).
3. **If you customised `<STUDIO>/settings.json`**, add `"mcp__ue-mcp__feedback"` to
   `permissions.deny` by hand.
4. **Only if you want ue-mcp:** follow `/ue5-mcp` `references/ue-mcp-server.md` §3 (copy the
   template, run `init` with the studio flags, restart the editor). If you already ran
   `npx ue-mcp init` without them, run `npx ue-mcp uninstall-hooks`, delete the six
   `<STUDIO>/skills/ue-mcp-*` copies it made (keep the studio's own `ue-mcp-skill-sync`), and
   add `feedback` to `ue-mcp.disable` — the next session's Check 0f lists what is left.
5. **Stamp the version:** set `framework.version: 1.2.0+ue.3` and
   `framework.last_upgraded` in `project.yaml`.
6. Run `/studio-doctor`.

---

## v1.2.0+ue.1 → v1.2.0+ue.2

**Version:** `1.2.0+ue.2` — UEBox's UE skills merged in. Released 2026-10-22. What
changed, for you: [CHANGELOG.md § 1.2.0+ue.2](CHANGELOG.md).

### What changed

- Ten knowledge skills (`/ue-materials-rendering`, `/ue-sequencer-cinematics`,
  `/ue-animation-system`, `/ue-procedural-generation`, `/ue-performance-optimization`,
  `/ue-testing-debugging`, `/ue5-mcp`, `/ue-editor-tools`, `/ue-ui-umg-slate`,
  `/ue-module-build-system`) gain new `references/` files and wider triggers; `/ue-build`
  § 2 lists what a Live Coding patch cannot carry; `/asset-spec` gains a blockout-capture
  reference; `skill-authoring-conventions.md` gains § 7.
- Routing (`ue-skill-map.md`, `skills-reference.md`, agent skill tables, knowledge specs)
  carries the updated domains; `ue-blueprint-specialist` now consults `/ue5-mcp`.
- No new skills or agents (41 agents, 159 skills). No hook or settings change.

### Steps for an existing UE project

1. **Merge the framework** as in the earlier edition sections (`<STUDIO>/`, `<STUDIO>/studio-tests/`,
   `<STUDIO>/engine-reference/`, root docs).
2. **If you edited one of the ten skills' `SKILL.md` locally**, merge rather than replace:
   the changes are the `description`, `metadata`, one `Activation` line, a pointer section
   and two or three checklist items.
3. **Stamp the version:** set `framework.version: 1.2.0+ue.2` and
   `framework.last_upgraded` in `project.yaml`.
4. Run `/studio-doctor`.

---

## v1.1.3+ue.2 → v1.2.0+ue.1

**Version:** `1.2.0+ue.1` — upstream v1.2.0, Unreal-only edition. Released
2026-10-20. What changed, for you: [CHANGELOG.md § 1.2.0+ue.1](CHANGELOG.md).

### What changed

- Everything in [v1.1.3 → v1.2.0](#v113--v120) that applies to Unreal: the rebuilt
  story skills and their helper scripts, the read and write guards, the update
  notice, narrowed `allowed-tools`, `worktree.baseRef`, the `story.md` template and
  the `<STUDIO>/studio-tests/` rename.
- Not shipped: `<STUDIO>/rules/scene-files.md`, `production/.gdignore` and the Godot
  and Unity engine references.
- `/dev-story`'s phase files are renamed: `references/3.5-plan.md` →
  `plan-approval.md` (Phase 4.5), `references/4.5-build-test.md` →
  `build-test.md` (Phase 5.5); `3-route.md` → `unreal-routing.md`;
  `4-implement.md` and `6-collect.md` are gone (their steps are in `SKILL.md`).
- No new skills or agents (41 agents, 159 skills). Hooks: 15 wired (four new,
  `post-compact.sh` removed).

### Steps for an existing UE project

1. **Merge the framework** as in the earlier edition sections, taking
   `<STUDIO>/hooks/` and `<STUDIO>/scripts/` whole (the hooks call the new helpers).
2. **`<STUDIO>/settings.json`** — follow upstream's
   [Merge Carefully](#v113--v120) list for the hook entries (`PostCompact` out,
   `validate-read.sh`, `validate-write.sh`, `validate-registry.sh` and
   `validate-agent-artifact.sh` in) and the permission changes. Keep the
   edition's `enabledPlugins` block and the `Edit(**/*.uasset)` /
   `Edit(**/*.umap)` deny rules.
3. **Rename `CCGS Skill Testing Framework/` to `<STUDIO>/studio-tests/`**, moving any specs
   you wrote, as upstream describes.
4. **If you wrote stories before this version**, they have no `## Files` section;
   unless the session checkpoint lists the files in progress, `/story-done`
   reports `Scope: NOT ASSESSED` for them until you add one.
5. **Stamp the version:** set `framework.version: 1.2.0+ue.1` and
   `framework.last_upgraded` in `project.yaml`.
6. Run `/studio-doctor`.

---

## v1.1.3+ue.1 → v1.1.3+ue.2

**Version:** `1.1.3+ue.2` — Epic's DeepSeek Harness plugin merged in. Released
2026-10-20. What changed, for you: [CHANGELOG.md § 1.1.3+ue.2](CHANGELOG.md).

### What changed

- `/ue5-mcp`, `/ue-toolset-authoring` and `/ue-mcp-skill-sync` carry Epic's
  `unreal-mcp`, `create-toolset` and `unreal-skill`, reconciled with the studio's
  notes; four new `references/` files.
- `detect-gaps.sh` adds two session-start checks (Epic plugin duplicate, Unreal MCP
  readiness); `/ue-build` § 2 and coordination rule 5 cover a connected editor.
- `<STUDIO>/settings.json` gains `enabledPlugins` (Epic's plugin off for the project).
- No new skills or agents (41 agents, 159 skills).

### Steps for an existing UE project

1. **Merge the framework** as in the previous section (`<STUDIO>/`,
   `CCGS Skill Testing Framework/`, `<STUDIO>/engine-reference/`, root docs).
2. **If you installed Epic's plugin** (`/plugin install
   unreal-engine-skills-for-claude-code@claude-plugins-official`), it is now off in this
   project — the studio skills carry its content. Keep it for other projects if you
   like. If the next session start still reports `DUPLICATE MCP SKILLS`, the copy came
   from another source; add the key it prints to `<STUDIO>/settings.local.json`.
3. **If your settings keep their own `enabledPlugins`**, merge the key rather than
   replacing the block.
4. **Project toolset tests** named `AI.<Toolset>` are not run by the
   `<Project>.` test filter; rename them `<Project>.Toolsets.<Toolset>`
   (`/ue-toolset-authoring` § 6.1).
5. **Stamp the version:** set `framework.version: 1.1.3+ue.2` and
   `framework.last_upgraded` in `project.yaml`.
6. Run `/studio-doctor`.

---

## v1.1.1+ue.1 → v1.1.3+ue.1

**Version:** `1.1.3+ue.1` — upstream v1.1.3, Unreal-only edition. Released
2026-10-16. What changed, for you: [CHANGELOG.md § 1.1.3+ue.1](CHANGELOG.md).

### What changed

- Upstream 1.1.2 and 1.1.3 are merged, keeping only what applies to Unreal (the
  Godot and Unity halves of those releases are not shipped).
- 14 long skills keep each phase in `references/` (they stay correct through a
  compaction). In this edition `/dev-story` adds `references/3.5-plan.md` and
  `references/4.5-build-test.md`; `/setup-engine` and `/test-setup` are split from
  their Unreal-only text.
- Unreal commands use the editor's full path, an absolute `.uproject`, and
  `AutomationTool.exe` for the Windows build; the test filter is `<Project>.`.
- `project-coherence.sh` and `/setup-engine` read `Engine/Build/Build.version`
  instead of starting the editor to ask its version.
- Test templates use `EditorContext | ProductFilter` and `WITH_DEV_AUTOMATION_TESTS`.
- New: `/als-reconstruct` and `als-reconstruction-engineer` (41 agents, 159 skills).

### Steps for an existing UE project

1. **Merge the framework.** With this repository as a remote (Strategy A below),
   `git fetch template && git merge template/main`. The framework-owned paths are
   `<STUDIO>/`, `CCGS Skill Testing Framework/`, `<STUDIO>/engine-reference/`,
   `<STUDIO>/STUDIO.md`, and the docs at the root; `project.yaml` is yours.
2. **Update `commands.*` in `project.yaml`** — the old bare forms
   (`UnrealEditor-Cmd.exe <project>.uproject …`) fail on UE 5.7 because the
   `.uproject` must be absolute, and they assume the editor is on `PATH`. Re-run
   `/setup-engine` (it rewrites the `commands` block after asking), or edit them to
   the Windows / Linux / macOS block in
   `<STUDIO>/skills/setup-engine/references/5.5-project-yaml.md` § 5.5.1, and record
   `engine.path`. Keep `; Quit` inside `-ExecCmds`, and `-stdout -FullStdOutLogOutput`.
3. **Check the test filter.** `Automation RunTests <Project>.` matches every test
   whose name *contains* `<Project>.`; name tests `<Project>.[System].[Feature]`.
   If your project name is also an engine area (`Audio`, `Core`, `Input`, …), pick
   a distinct root and use it in both the test names and the filter.
4. **Update existing test sources** that use `EAutomationTestFlags::EngineFilter`
   for game tests to `EditorContext | ProductFilter`, and wrap each file in
   `#if WITH_DEV_AUTOMATION_TESTS`. There is no `GameFilter`.
5. **CI.** If you scaffolded `.github/workflows/tests.yml` with an earlier
   `/test-setup`, compare it with `<STUDIO>/skills/test-setup/references/4-ci.md`:
   the job now runs on `[self-hosted, windows]`, builds the editor target before
   the tests, quotes the shell with `"{0}"`, and reads `UE_ROOT` (was
   `UE_EDITOR_PATH`).
6. **Stamp the version:** set `framework.version: 1.1.3+ue.1` and
   `framework.last_upgraded` in `project.yaml`.
7. Run `/studio-doctor` and `bash <STUDIO>/scripts/project-coherence.sh`.

---

## Unreal-only fork — upgrading a UE project from an older CCGS

**Version:** `1.1.1+ue.1` — upstream v1.1.1, Unreal-only edition.

> **Reading the sections below this one.** They describe upstream releases and
> are kept as history. Where they list Godot or Unity files (agents, reference
> docs, `src/`), those files do not exist in this fork — skip those rows.

### What changed

| Area | Change |
|---|---|
| **Engine scope** | Unreal Engine 5 only. The Godot and Unity agents, engine references, setup paths, test runners and code-root rows were removed. `engine.name` accepts only `Unreal`. |
| **Code root** | `Source/<Module>/` everywhere (was `src/` by default). Path-scoped rules match `Source/**/Gameplay/**`, `Source/**/Abilities/**` etc. |
| **Tests** | Compiled Automation Specs live in `Source/<Module>Tests/Private/{Unit,Integration}/`; `tests/` keeps the smoke list. `/test-setup` scaffolds the module. |
| **Code pipeline** | Code stories follow `<STUDIO>/docs/code-pipeline.md`: `lead-programmer` writes an Implementation Plan, **one** approval, then the senior programmers implement and `/ue-build` gates compile + tests; runs are journaled in `production/runs/` (`<STUDIO>/docs/run-journal.md`). |
| **Agents (40)** | New `ue-animation-specialist`. `lead-programmer` is the code chief; the programmers are the senior implementation tier; `unreal-specialist` is the API Verification Service; `technical-artist` owns the render pipeline (full engine-shading authority, ADR-recorded). |
| **Skills (158)** | 80 Unreal knowledge skills (`/ue-*`), each with one Tier-3 owner — `<STUDIO>/docs/ue-skill-map.md`; plus `/learn-engine-api`, `/studio-doctor`, `/skill-hunt`. Every skill carries a `portability:` tier (`<STUDIO>/docs/skill-portability.md`). |
| **Dispatch** | `/dev-story` selects knowledge skills from the loading table in `code-pipeline.md`; `/code-review`, the architecture commands, `/perf-profile`, `/security-audit`, `/prototype`, `/ux-*`, `/test-*`, `/onboard`, `/reverse-document` and every `team-*` pipeline select from `ue-skill-map.md` and bring in the owner. |
| **Specialists** | `specialists.shader` is now `technical-artist`; `ue-animation-specialist` joins `specialists.additional`. |
| **QA of the framework** | `knowledge` category in `/skill-test` (Checks 2–3 N/A, rubric K1–K5); catalog covers all 158 skills and 40 agents; `/studio-doctor routing` checks the map, agent tables and loading table against the skills on disk. |
| **Auto-invoke mode** | Every skill is model-invocable (no `disable-model-invocation`); descriptions are trigger-first and ≤ 320 characters; `<STUDIO>/settings.json` sets `skillListingBudgetFraction: 0.08`; every agent's `tools:` includes `Skill`. Agents you carry over from an old tree need `Skill` added — `/studio-doctor autoinvoke` lists them. |
| **Engine reference** | Version-agnostic: `<STUDIO>/engine-reference/unreal/` spans 5.3 → 5.8 by version span and ships `NOT PINNED`; `/setup-engine` pins the project's version. Includes the 5.8 source-verified Mover / AnimationWarping snapshots, the `gasp/` distillation and `xg-course-distillation.md`. |
| **Generic first** | No project data ships in the template: project-specific decisions in skills were rewritten as conditional guidance, and `/studio-doctor` derives your project's identity from `*.uproject` to keep it out of portable skills. |

### Upgrading a UE project forked from an older CCGS (e.g. projectzero)

Run everything in **Git Bash** from the project root, on a clean working tree.

**1. Back up the old framework files.**

```bash
cd /e/Projects/MyGame
git status                                  # must be clean
git checkout -b ccgs-ue-upgrade
mv $DSH_UE_STUDIO_ROOT $DSH_UE_STUDIO_ROOT.pre-ue-upgrade        # moved, not copied: see step 2
cp $DSH_UE_STUDIO_ROOT/STUDIO.md CLAUDE.pre-ue-upgrade.md
```

**2. Copy the framework in.** From a checkout of this fork (branch with the
Unreal-only edition), copy these into the project, replacing what is there.
`<STUDIO>/` goes into the now-empty slot — copying it *over* the old directory
would leave the retired Godot/Unity agents behind, and they would keep being
offered as subagents.

| Copy (replace) | Merge by hand | Never copy (project content) |
|---|---|---|
| `<STUDIO>/` | `project.yaml` — keep your `project`, `modes`, `engine.version`, `commands`; apply the `specialists` change above | `design/`, `production/`, `docs/architecture/` |
| `<STUDIO>/STUDIO.md` | `.gitignore` — keep your own rules, take the new Unreal block | `Source/<Module>/` code, `Content/`, `Config/` |
| `<STUDIO>/studio-tests/` (was `CCGS Skill Testing Framework/` before 1.2.0) | `<STUDIO>/engine-reference/unreal/` — take the template's multi-version files, keep any extra snapshots you generated, then re-pin with `/setup-engine` (the template ships `NOT PINNED`) | `.agents/` (keep yours) |
| `<STUDIO>/tools/migration/` | | |
| `Source/CLAUDE.md` (new) | | |

Then remove what the fork retired: `<STUDIO>/engine-reference/godot/`,
`<STUDIO>/engine-reference/unity/`, and `src/CLAUDE.md` if the project never used
`src/`.

**3. Merge the local extras back in** — anything in the old `<STUDIO>/` that this
edition does not already carry, plus your personal files:

```bash
bash $DSH_UE_STUDIO_ROOT/tools/migration/merge-local-extensions.sh --from $DSH_UE_STUDIO_ROOT.pre-ue-upgrade           # dry run
bash $DSH_UE_STUDIO_ROOT/tools/migration/merge-local-extensions.sh --from $DSH_UE_STUDIO_ROOT.pre-ue-upgrade --apply   # copy
```

It never overwrites or deletes, restores `<STUDIO>/settings.local.json` and
`<STUDIO>/agent-memory/` from the backup, and writes
`production/migration/local-extensions-report.md`, marking every row that needs a
person as **decide** or **integrate**. Legacy commands are converted to
`<STUDIO>/skills/<name>/SKILL.md`.

> **projectzero specifically:** every skill, agent, rule and doc from its `<STUDIO>/`
> (as of 2026-09-24) is already merged into this edition, so the report should show
> nothing to integrate. What it cannot carry is project data: `agent-memory/`
> (restored by the tool) and the values in the old `technical-preferences.md`.
> Copy that file back over the template one and run
> `bash <STUDIO>/scripts/migrate-v1-config.sh --dry-run` — it converts the values
> into `project.yaml`. The template now carries the 5.8 snapshots the skills cite
> (`plugins/mover.md`, `plugins/animation-warping.md`, `gasp/`,
> `xg-course-distillation.md`), so re-pin with `/setup-engine unreal 5.8` instead of
> keeping the old directory; keep your gitignored `engine-path.local`.

**4. Integrate what was copied.** For each **integrate** row, follow
`<STUDIO>/docs/ue-skill-map.md` § *Adding a new Unreal knowledge skill*: the
authoring conventions and a portability tier, one owner from the hierarchy, a
routing-table row, the owner's *Unreal Knowledge Skills* table, a loading-table
row in `code-pipeline.md`, a `catalog.yaml` entry and spec. In a DeepSeek Harness
session you can hand this over directly:

> *Integrate every row marked **integrate** in
> `production/migration/local-extensions-report.md`, following the checklist in
> `<STUDIO>/docs/ue-skill-map.md`. Ask me before assigning an owner outside the
> Unreal hierarchy.*

Then run `/studio-doctor` — its routing section fails on any skill left unrouted.

**5. Move compiled tests.** Any `.cpp` test under `tests/` never compiled; move
it into `Source/<Module>Tests/Private/Unit/<System>/` (run `/test-setup` first if
the module does not exist).

**6. Verify.**

```bash
bash $DSH_UE_STUDIO_ROOT/scripts/project-coherence.sh     # observations, no verdict
```

Then in DeepSeek Harness: `/learn-engine-api doctor` (reconciles the engine path and
version), `/setup-engine unreal <version>` (reads your `.uproject` and pins the
version), `/studio-doctor`, `/skill-test static all`, and `/help`.

---

## Upgrade Strategies

There are four ways to pull in template updates. Choose based on how your
repo is set up.

### Strategy A — Git Remote Merge (recommended)

Best when: you cloned the template and have your own commits on top of it —
your repo shares history with the template.

```bash
# Add the template as a remote (one-time setup; skip this if `git remote -v` already lists template)
git remote add template https://github.com/Donchitos/Claude-Code-Game-Studios.git

# Fetch the new version and its release tag
git fetch --tags template main

# Merge into your branch
git merge template/main
```

Git will flag conflicts only in files that both the template *and* you have
changed. Resolve each one — your game content goes in, structural improvements
come along for the ride. Then commit the merge.

**Tip:** The files most likely to conflict are `<STUDIO>/STUDIO.md`, `project.yaml`, and
`<STUDIO>/docs/technical-preferences.md`, because you've filled them in with
your engine and project settings. Keep your content; accept the structural changes.

**If git refuses with `fatal: refusing to merge unrelated histories`**, your
repo did not start as a clone of the template (zip download, `git init` from
scratch). Do **not** force it with `--allow-unrelated-histories` — with no
common ancestor, git flags *every* template file as a conflict and you'll be
resolving hundreds of files by hand. Use Strategy A2 instead.

### Strategy A2 — Selective checkout (no shared history)

Best when: your repo has no common history with the template but you do use git.

> **First, check whether you have edited any framework files.** The checkout
> below **replaces** everything under `<STUDIO>/`. Files *you added* survive, but
> your edits to files the framework also ships are overwritten — agent
> definitions and director gates are the ones people customise most.
>
> ```bash
> git log --oneline -- <STUDIO>    # commits here mean you have customisations
> ```
>
> If that lists anything beyond your initial import, work through the restore
> step below rather than skipping it.

```bash
# One-time setup; skip it if `git remote -v` already lists template
git remote add template https://github.com/Donchitos/Claude-Code-Game-Studios.git
git fetch template main

# Take the framework-owned paths wholesale from the new version.
# This overwrites/adds template files but never deletes files you added.
git checkout template/main -- $DSH_UE_STUDIO_ROOT UPGRADING.md CHANGELOG.md $DSH_UE_STUDIO_ROOT/workflow-docs/migration-guide-v1.1.md

# The checkout is STAGED, not committed — so nothing is lost yet, and this
# lists every framework file it changed:
git diff --cached --stat -- $DSH_UE_STUDIO_ROOT

# Restore any file whose local edits you want to keep. This is one command per
# file, deliberately: each is a decision between your version and the new one.
git checkout HEAD -- $DSH_UE_STUDIO_ROOT/docs/technical-preferences.md   # v1.0 config; v1.1 keeps config in project.yaml
git checkout HEAD -- <any other file you customised>

git status   # review what changed before committing
```

> **Restoring a file keeps your version of it in full — including whatever the
> new release changed there.** For a file you edited lightly, it is usually
> better to take the new version and re-apply your change on top than to keep
> the old one wholesale. `git diff HEAD template/main -- <file>` shows what you
> would be giving up.

For `<STUDIO>/STUDIO.md`, don't checkout — diff and merge by hand, keeping your
engine/project content:

```bash
git diff HEAD template/main -- $DSH_UE_STUDIO_ROOT/STUDIO.md
```

`project.yaml` depends on where you are coming from, and the two cases need
opposite actions:

- **Upgrading from v1.0** (the case this section is about): you have no
  `project.yaml` — it did not exist in v1.0. There is nothing to merge by hand,
  and the checkout above deliberately does not fetch it. Build it from your
  legacy files instead, which is what the converter is for:

  ```bash
  bash $DSH_UE_STUDIO_ROOT/scripts/migrate-v1-config.sh --dry-run   # preview
  bash $DSH_UE_STUDIO_ROOT/scripts/migrate-v1-config.sh             # writes project.yaml
  ```

  If you skip this, `detect-gaps.sh` will nudge you at the next session start —
  but do it here rather than discovering it later.

- **Upgrading from v1.1 or later:** you already have a `project.yaml` holding
  your settings. Treat it like `<STUDIO>/STUDIO.md` — diff and merge by hand, never
  checkout, or you will overwrite your own configuration:

  ```bash
  git diff HEAD template/main -- project.yaml
  ```

---

### Strategy B — Cherry-pick specific commits

Best when: you only want one specific feature (e.g., just the new skill, not
the full update).

```bash
# One-time setup; skip it if `git remote -v` already lists template
git remote add template https://github.com/Donchitos/Claude-Code-Game-Studios.git
git fetch template main

# Cherry-pick the specific commit(s) you want
git cherry-pick <commit-sha>
```

Commit SHAs for each version are listed in the version sections below.

---

### Strategy C — Manual file copy

Best when: you didn't use git to set up the template (just downloaded a zip).

1. Download or clone the new version alongside your repo.
2. Copy the files listed under **"Safe to overwrite"** directly — except any
   file the list marks as yours, such as `<STUDIO>/docs/technical-preferences.md`.
3. For files under **"Merge carefully"**, open both versions side-by-side
   and manually merge the structural changes while keeping your content.

---

## v1.1.3 → v1.2.0

**Released:** 2026-10-19
**Commit range:** `v1.1.3..v1.2.0`
**Key themes:** The story skills rebuilt around shared helper scripts; a read
guard for large design docs; Godot 4.7 and Unreal Engine 5.8 references; skills
pre-approve only the commands they run

### What Changed

| Category | Changes |
|----------|---------|
| **Config helper** | `yaml-helper.sh` runs six read-only lookups directly (`bash <STUDIO>/hooks/yaml-helper.sh resolve_setting <key>` and five more), from the project root; `/settings` and `/perf-profile` call it that way |
| **Hooks** | `post-compact.sh` removed: its output never reached Claude. `pre-compact.sh` only logs the compaction. `session-stop.sh` runs in the background and prints nothing. `notify.sh` fires for permission and idle prompts only |
| **New hooks** | `validate-read.sh` refuses a whole-file read of a design doc over 40 KB and answers with its headings, so the retry reads one section (`features.read_guard: off` turns it off, `features.read_guard_kb` sets the size). `validate-write.sh` and `validate-registry.sh` warn, never block, when a write would break a rule the skills state (a file they never overwrite, the prototype boundary, an append-only registry). `validate-agent-artifact.sh` warns when a subagent stops without writing the file its brief named |
| **Update alert** | Session start prints one line when a newer release is out. It asks GitHub at most once a day, in the background, and never waits; `updates.check: false` in `project.yaml` or `project.local.yaml` turns it off, and CI runs never ask |
| **Worktrees** | `settings.json` sets `worktree.baseRef` to `"head"`, so a worktree (the prototyper's, an isolated subagent's, `claude --worktree`) starts from your current commit, not the remote's default branch. The new `.worktreeinclude` copies `project.local.yaml`, `CLAUDE.local.md` and `<STUDIO>/settings.local.json` into each one. The prototyper names uncommitted files its worktree can't see, and says which of its checks it could not run |
| **Rules** | New `<STUDIO>/rules/scene-files.md`: engine scene and asset files (`.tscn`, `.tres`, `.unity`, `.prefab`, `Assets/**/*.asset`) are changed in the editor where possible |
| **Templates** | New layouts in `<STUDIO>/docs/templates/`: bug reports, launch and certification checklists, patch notes, start paths and more. `/create-stories` writes stories from `story.md`; the other skills do not use the new layouts yet |
| **Permissions** | `settings.json`: the three Bash `.env` deny rules removed; `Read(**/.env*)` and `Edit(**/.env*)` already cover them. No skill pre-approves bare `Bash` any more: 34 skills now pre-approve only the commands their text runs (framework scripts, `git log` and the like). A command a skill does not name, such as your `commands.test`, asks first; approve it once, or add `Bash(<your command> *)` to `<STUDIO>/settings.local.json` |
| **Git** | `.gitignore` ignores `<STUDIO>/worktrees/` |
| **Docs** | `settings-local-template.md` uses the current permission mode names and narrower example rules |
| **Skill testing** | `CCGS Skill Testing Framework/` is renamed `<STUDIO>/studio-tests/`. `/skill-test`, `/skill-improve` and the `spec:` paths in its `catalog.yaml` use the new name; the two skills say so while the old folder is still there |
| **Skills** | `/create-stories`, `/story-readiness`, `/create-epics`, `/dev-story`, `/story-done` and `/start` are rebuilt: shorter, with rarely used branches moved to each skill's `references/` folder (`/start` stays one `SKILL.md`) and fixed steps handed to scripts in `<STUDIO>/scripts/`. `/dev-story` and `/story-done` replace 1.1.3's numbered phase files with fewer, named ones. `/start` works out the rigor from what you describe and shows it on one card with a single save question, instead of asking for it. `/brainstorm`'s full concept path moved to `references/full-concept.md` |
| **Stories** | New story template `<STUDIO>/docs/templates/story.md` with a `## Files` section: `/create-stories` lists the planned files, `/dev-story` replaces the list with the files it changed, and `/story-done` checks scope against it. `/create-stories` proposes an estimate (`S`, `M` or `L`) for each story, which you can change before it writes them |
| **Evidence** | `/dev-story` writes `stamp.txt` beside a story's screenshots. `/story-done` names any of the story's files that changed after the evidence was captured; it reports this and never blocks on it |
| **Gates** | The Technical Setup → Pre-Production gate reads each `/architecture-review` report's `Mode:` line and counts the report only for what that mode checked. Reports written by 1.1.3 have no `Mode:` line and count for nothing, so run `/architecture-review` once after upgrading, before that gate |
| **Engine references** | `<STUDIO>/engine-reference/` now covers Godot 4.7 (was 4.6) and Unreal Engine 5.8 (was 5.7). Unity stays on 6.3 LTS, the newest LTS, and records 6.4 to 6.6 and the 6.7 beta. Release timelines carry vendor-sourced dates |
| **CI templates** | `/test-setup` writes `actions/checkout@v7` and `actions/upload-artifact@v7` (was `@v4`), names Godot 4.7.2 and gdUnit4 6.2, and `game-ci/unity-test-runner@v4` now resolves to v4.4.0 |

---

### Files: Safe to Overwrite

**Existing files to overwrite (no user content), and new files to add:**
```
$DSH_UE_STUDIO_ROOT/hooks/*.sh                           ← take the whole folder: 13 hooks
                                               changed, yaml-helper.sh among
                                               them, and 5 are new. Take
                                               $DSH_UE_STUDIO_ROOT/scripts/ in the same
                                               step: the hooks call its helpers
$DSH_UE_STUDIO_ROOT/scripts/**                           ← 25 new helper scripts, 7 changed
$DSH_UE_STUDIO_ROOT/statusline.sh
$DSH_UE_STUDIO_ROOT/skills/**                            ← if you edited a skill, see
                                               Merge Carefully
$DSH_UE_STUDIO_ROOT/agents/*.md                          ← all 49 changed; if you edited
                                               one, see Merge Carefully
$DSH_UE_STUDIO_ROOT/docs/**                              ← EXCEPT technical-preferences.md,
                                               which is yours and unchanged in
                                               1.2.0
$DSH_UE_STUDIO_ROOT/rules/scene-files.md                 ← new
$DSH_UE_STUDIO_ROOT/workflow-docs/WORKFLOW-GUIDE.md
$DSH_UE_STUDIO_ROOT/engine-reference/<engine>/              ← unless your project stays on
                                               Godot 4.6 or Unreal 5.7; see
                                               Merge Carefully
README.md, CHANGELOG.md, UPGRADING.md        ← keep your README if it is your
                                               game's
$DSH_UE_STUDIO_ROOT/studio-tests/                                ← renamed from CCGS Skill Testing
                                               Framework/; if you wrote specs
                                               there, see Merge Carefully
production/.gdignore                         ← new: Godot skips production/
```

In a Godot project, after adding `production/.gdignore`, delete the .import files Godot made under `production/`
(`find production -name '*.import' -delete`): Godot imported the evidence screenshots there as game resources,
and a default export packed them into the game.

With Strategy A2, also check out what this release changes outside `<STUDIO>`
(your README aside): `git checkout template/main -- <STUDIO>/studio-tests production/.gdignore .worktreeinclude <STUDIO>/workflow-docs/WORKFLOW-GUIDE.md`.

Take `<STUDIO>/hooks/` whole, not only its new files: a 1.1.3 `yaml-helper.sh`
answers the new lookups (`resolve_setting modes.rigor` and the rest) with its
usage line, so `/settings`, `/perf-profile` and the command the update notice
prints stop working, and the rebuilt skills lose their review and gate lines.

---

### Files: Merge Carefully

**Strategy A:** the merge has already made these changes wherever git could,
which is every file you never edited. Check each item instead of making it
again (a hook entry added twice runs twice). The steps are for files that
conflicted, and for Strategies A2 and C.

**`<STUDIO>/settings.json`** — if you have not edited it, overwrite it with the
shipped file. If you have:

- Delete the `"PostCompact"` entry under `hooks`, and delete
  `<STUDIO>/hooks/post-compact.sh`. Do both: an entry left pointing at the
  deleted script fails on every compaction.
- Under `"Stop"`, add `"async": true` to the `session-stop.sh` hook.
- Under `"Notification"`, change `"matcher": ""` to
  `"matcher": "permission_prompt|idle_prompt"`.
- Remove `Bash(*>.env*)`, `Bash(cat *.env*)` and `Bash(type *.env*)` from
  `deny`. Keep `Read(**/.env*)` and `Edit(**/.env*)`, which cover Bash file
  commands and redirects to `.env` files, and keep the two PowerShell `.env`
  rules.
- Add `Edit(**/*.uasset)` and `Edit(**/*.umap)` to `deny`. They stop Unreal's
  binary assets being edited or overwritten as text, which corrupts them; an
  `Edit(...)` rule covers writes too.
- Add the four new hooks, copying each entry from the shipped file: under
  `"PreToolUse"`, a `"Write|Edit"` entry running `validate-registry.sh` and
  `validate-write.sh`, and a `"Read"` entry running `validate-read.sh`; under
  `"SubagentStop"`, `validate-agent-artifact.sh` after `log-agent-stop.sh`.
  Take `<STUDIO>/hooks/` and `<STUDIO>/scripts/` (Safe to Overwrite) first: an
  entry pointing at a missing script fails every time it fires, and the four
  hooks call helpers in `<STUDIO>/scripts/`, so without them every Read and
  Write prints "guard skipped".
- Add `"worktree": { "baseRef": "head" }` at the top level. Without it, Claude
  Code makes each worktree from the remote's default branch, so a prototype or
  isolated subagent works on code without your local commits.

**`.gitignore`** — add `<STUDIO>/worktrees/`. Without it, a worktree made by the
prototyper, an isolated subagent or `claude --worktree` shows up as untracked
files, and `git add -A` stages it as an embedded repository.

**`.worktreeinclude`** (new, at the root) — take it. It lists the gitignored
local config DeepSeek Harness copies into each new worktree. If you add lines, add
only local config, never secrets such as `.env` or keys.

**`.gitattributes`** — add `*.awk text eol=lf` and `.worktreeinclude text eol=lf`.
They keep both LF on every checkout, including `core.autocrlf=true` on Windows:
mawk and BWK awk may misread an awk program with carriage returns, and a CRLF
`.worktreeinclude` leaves every pattern ending in one, so nothing is copied.

**`project.yaml`** — optionally set `framework.version: 1.2.0`. Nothing reads it
for this release: the update alert compares against the version stamp in
`<STUDIO>/hooks/update-check.sh`, which arrives with the hooks folder. Leave
`updates.check` and `features.read_guard` unset to keep their defaults (on).

**`<STUDIO>/STUDIO.md`** — one wording change in the Technical Preferences paragraph;
nothing to do if you edited the file.

**`<STUDIO>/settings.local.json`** — if you copied `Bash(git *)` from the old
`settings-local-template.md`, it approves every git command, `git push`
included. Narrow it to the commands you mean, such as `Bash(git add *)` and
`Bash(git commit *)`.

**`<STUDIO>/studio-tests/`** — the renamed `CCGS Skill Testing Framework/`, same layout.
If you never changed anything in the old folder, take the new one and delete
the old one. If you wrote or edited specs there, move them to the same path
under `<STUDIO>/studio-tests/`, and in `<STUDIO>/studio-tests/catalog.yaml` change their `spec:`
paths from `CCGS Skill Testing Framework/` to `<STUDIO>/studio-tests/`. Then delete the
old folder: `/skill-test` and `/skill-improve` only read the new one.

**`<STUDIO>/skills/` and `<STUDIO>/scripts/`** — take the rebuilt skill folders
whole (`create-stories`, `story-readiness`, `create-epics`, `dev-story`,
`story-done`, `start`, `brainstorm`), and take `<STUDIO>/scripts/` with them: they
call scripts 1.1.3 did not have (`adr-status.sh`, `story-facts.sh`,
`md-section.sh`, `session-state.sh`, `write-guard.sh`, `project-state.sh`,
`set-stage.sh`, `config-set.sh`). If you edited one of these skills, make your
edit again on the new text; the step it changed may now be in the skill's
`references/` folder.

If you keep your own copy of any other skill, take the shipped `allowed-tools:`
line into it: 34 skills replaced a bare `Bash` grant there, and a kept copy
still pre-approves every shell command while it runs.

**`<STUDIO>/engine-reference/<engine>/`** — take the folder if your project uses
the newer engine (Godot 4.7, Unreal 5.8) or has not pinned one yet. If your
project stays on Godot 4.6 or Unreal 5.7, keep your current folder for that
engine: the new one describes APIs your editor does not have. With Strategy A
the merge takes the new folder without asking; only a file you edited (usually
`VERSION.md`) conflicts. To keep yours, run `git checkout HEAD -- <STUDIO>/engine-reference/<engine>/` before you commit the merge. Either way, run
`/setup-engine` again afterwards so `Installed at pin time` records your editor.

**`.github/workflows/`** — a workflow `/test-setup` already wrote is not changed.
To move it to the current actions, change `actions/checkout@v4` and
`actions/upload-artifact@v4` to `@v7`. On a self-hosted runner (the Unreal
template), update the runner to 2.327.1 or newer first: v7 runs on Node.js 24.

**`<STUDIO>/agents/`** — all 49 agent files changed: an agent ends its turn with
its question instead of waiting for a yes it cannot receive, the GDScript, Unity,
Unreal and Blueprint specialists leave scene and asset files to the editor, the engine agents follow the
new engine versions, and the prototyper checks what its worktree cannot see. Take
the folder; if you edited an agent, make your edit again on the new text.

**Your registries** (`design/registry/entities.yaml`,
`docs/architecture/tr-registry.yaml`, `docs/registry/architecture.yaml`) — keep
yours: they hold your project's entries. The shipped files gained `# LAYOUT:`
comment lines in their headers describing the shape `<STUDIO>/scripts/registry.sh`
reads; copy them into your header if you like. Nothing reads the comment.
1.1.3's `/architecture-decision` wrote a replaced entry in
`docs/registry/architecture.yaml` as `status: superseded_by: ADR-NNNN`, without
quotes. Quote each one: `status: "superseded_by: ADR-NNNN"`. Unquoted, the second
colon makes the file invalid YAML. `registry.sh` still reads the old form and
prints an `UNQUOTED` row naming each line to change.

**`<STUDIO>/docs/templates/sprint-plan.md`** — take it. It gains a
`## Goal Prerequisites` section that `/sprint-plan` fills; sprint plans you
already wrote need no change.

**Your existing stories and evidence** need no change. A story written before
1.2.0 has no `## Files` section, so `/story-done` checks its scope against the
session checkpoint's files in progress, or reports scope as NOT ASSESSED. Add
the section by hand (one changed file per line) to get the check. Evidence
captured before 1.2.0 has no `stamp.txt`, and `/story-done` says "no stamp"
instead of whether the code changed after it.

---

### Files: Delete

```
$DSH_UE_STUDIO_ROOT/hooks/post-compact.sh      → removed; delete its PostCompact entry in settings.json too
CCGS Skill Testing Framework/      → renamed $DSH_UE_STUDIO_ROOT/studio-tests/; move any specs you wrote first (above)
$DSH_UE_STUDIO_ROOT/skills/dev-story/references/2-load-context.md, 3-route.md, 4-implement.md,
  5-test-evidence.md, 6-collect.md, 7-session-state.md
                                   → replaced by engine-checks.md and version-mismatch.md
$DSH_UE_STUDIO_ROOT/skills/story-done/references/1-find-story.md, 2-read-story.md, 3-verify-criteria.md,
  4-deviations.md, 5-code-review-gate.md, 6-completion-report.md, 7-update-status.md,
  8-next-story.md                  → replaced by review-gates.md, sprint-next.md and tech-debt-row.md
```

---

## v1.1.2 → v1.1.3

**Released:** 2026-10-08
**Commit range:** `v1.1.2..v1.1.3`
**Key themes:** Long skills keep their later phases after a compaction; a
question nobody answered is never an answer; the shipped allow rules approve
less; settings read the same from a subfolder

### What Changed

| Category | Changes |
|----------|---------|
| **Long skills (14)** | `/adopt`, `/architecture-decision`, `/architecture-review`, `/create-architecture`, `/design-system`, `/dev-story`, `/gate-check`, `/prototype`, `/review-all-gdds`, `/setup-engine`, `/smoke-check`, `/story-done`, `/test-setup` and `/ux-design` keep each phase in `references/<phase>.md`; their steps are unchanged. `/skill-test` and `/skill-improve` read a skill's `references/` files too |
| **Questions** | `automation-modes.md` and `effects-map.md`: a skipped, dismissed or empty answer is never an answer; 14 agents return options as a list for the skill to ask; `<STUDIO>/STUDIO.md` and `agent-memory.md` name the three writes that need no "May I write?" |
| **Settings** | `yaml-helper.sh` reads every setting under the project root when started from a subfolder; the local `platform.cert_tier` cannot override the lock; invalid `cert_tier` and `testing.strict` values count as unset |
| **Hooks and scripts** | `validate-commit.sh` checks files a `git add` in the same command stages, skips non-system files in `design/gdd/`, checks a project in a subfolder of a larger repository, and reads Git LFS-stored JSON through its working copy; `project-coherence.sh` reads Unreal's `Build.version` |
| **Permissions** | `settings.json`: seven allow rules removed, the two pytest rules narrowed, `Edit(**/.env*)` denied |
| **Other skills** | Thirteen skills name the minimal route as a next step; registry lookups in `/design-system`, `/create-stories`, `/dev-story`, `/story-done`, `/consistency-check`, `/architecture-review`; `team-polish`, `team-ui`, `/scope-check`; `/start` writes one `modes:` block; every skill opens with a title |

No setting changes meaning, and nothing is migrated automatically.

---

### Files: Safe to Overwrite

**Existing files to overwrite (no user content):**
```
$DSH_UE_STUDIO_ROOT/skills/**                            ← 14 skills gain a references/
                                               folder; if you edited one of
                                               them, see Merge Carefully. 39
                                               skills gain a title line
$DSH_UE_STUDIO_ROOT/hooks/validate-commit.sh, validate-push.sh, yaml-helper.sh,
pre-compact.sh, session-stop.sh
$DSH_UE_STUDIO_ROOT/scripts/project-coherence.sh
$DSH_UE_STUDIO_ROOT/agents/*.md                          ← 15 agents changed; merge any
                                               you edited
$DSH_UE_STUDIO_ROOT/docs/**                              ← EXCEPT technical-preferences.md,
                                               which is yours and unchanged in
                                               1.1.3
$DSH_UE_STUDIO_ROOT/workflow-docs/WORKFLOW-GUIDE.md, $DSH_UE_STUDIO_ROOT/workflow-docs/CLAUDE.md, $DSH_UE_STUDIO_ROOT/workflow-docs/COLLABORATIVE-DESIGN-PRINCIPLE.md,
$DSH_UE_STUDIO_ROOT/engine-reference/unreal/plugins/gameplay-ability-system.md
README.md, CHANGELOG.md, UPGRADING.md        ← keep your README if it is your
                                               game's
CCGS Skill Testing Framework/
```

---

### Files: Merge Carefully

**`<STUDIO>/settings.json`** — if you have not edited it, overwrite it with the
shipped file. If you have, remove these from `allow`: `Bash(git status*)`,
`Bash(git diff*)`, `Bash(git log*)`, `Bash(git branch*)`, `Bash(git rev-parse*)`,
`Bash(ls *)` and `Bash(python -m json.tool*)`; change `Bash(python -m pytest*)`
and `Bash(py -m pytest*)` to `Bash(python -m pytest *)` and
`Bash(py -m pytest *)`; and add `Edit(**/.env*)` to `deny`. Read-only git
commands still run without a prompt after the change. **If you copied any of
the removed rules into `<STUDIO>/settings.local.json`, remove them there too:** a
copy keeps approving `git branch -D`, `--output` files and `json.tool` writes
without asking.

**`<STUDIO>/STUDIO.md`** — if you have not edited it outside the Technology Stack, take
the shipped Collaboration Protocol section. If you have, copy its three new
lines: the exemptions under "May I write", "A skipped or dismissed question is
not an answer", and "Started outside this file's folder? Warn first".

**`<STUDIO>/rules/agent-memory.md`, `<STUDIO>/rules/skill-authoring.md`** — if you
have not edited them, overwrite them with the shipped files.

**One of the 14 long skills, if you edited it** — its `SKILL.md` now holds the
settings line, the always-apply rules and one heading per phase; each phase's
steps moved word for word into `references/<phase>.md`. Take the shipped skill,
then make your change again in the phase file that now holds that text.

**`design/registry/entities.yaml`, `docs/architecture/tr-registry.yaml`** —
these are your project's data; keep yours. Only the header comments changed.
If your TR registry has an unquoted `status: superseded-by: TR-...`, quote the
value (`status: "superseded-by: TR-combat-001"`): unquoted, the second colon
makes the file invalid YAML. `/story-readiness` reads either form.

**`project.yaml`** — optionally set `framework.version: 1.1.3`. Nothing reads it
for this release. If it has two `modes:` blocks — `/start` could write a second
one — merge them into one.

---

## v1.1.1 → v1.1.2

**Released:** 2026-09-29
**Commit range:** `v1.1.1..v1.1.2`
**Key themes:** The default minimal path end to end; engine test, build and
parse commands that report the right result; Unity and Unreal treated like
Godot; hook warnings you can see; skills that read the whole argument

### What Changed

| Category | Changes |
|----------|---------|
| **Minimal path** | `/help`, `/story-done`, `/sprint-status` and the status line follow the minimal route; about 25 default labels corrected; 10 skills and 4 director gates read `design/game-brief.md` when there is no concept doc; `/dev-story` and `/story-done` write the session checkpoint |
| **Engine commands** | `/setup-engine`, `/test-setup`, `/dev-story`, `/smoke-check`, the `qa-tester` agent and `run-and-observe.md` use commands run on Windows with Godot 4.6.1, Unity 6000.3.23f1 and Unreal 5.7; Unreal's Linux and macOS commands come from Epic's documentation |
| **Unity / Unreal** | Eight rules gain Unity (`Assets/`) and Unreal (`Source/`, `Content/`, `.usf`/`.ush`) globs; the commit and asset hooks check every engine's data folder; the status line and three checklists find the code root |
| **Hooks** | Warnings arrive as hook JSON (`hook_warn` in `yaml-helper.sh`); the commit and push checks find `git` anywhere in a command, skip quoted here-doc text, and run for the PowerShell tool; the commit check validates the staged copy of each data file; session start caps the checkpoint it prints |
| **Skills (7)** | `/adopt`, `/balance-check`, `/gate-check`, `/review-all-gdds`, `/scope-check`, `/sprint-status`, `/story-readiness` read `$ARGUMENTS`, not its first word |
| **Agents** | Nearly every agent file changed: directors answer each gate in the verdict words its definition file gives; `creative-director`, `producer` and `technical-director` keep memory in the project; `devops-engineer` is trunk-based and, with `community-manager`, runs on Sonnet; `qa-tester`'s Unity and Unreal templates compile; Unity and Unreal agents check their engine reference; agents that don't write code draft and ask before writing |

No setting changes meaning, and nothing is migrated automatically.

---

### Files: Safe to Overwrite

**Existing files to overwrite (no user content):**
```
$DSH_UE_STUDIO_ROOT/skills/**                            ← nearly every skill changed, including
                                               gate-check/references/gate-production.md
$DSH_UE_STUDIO_ROOT/hooks/*.sh                           ← validate-commit, validate-push,
                                               validate-assets, validate-skill-change,
                                               session-start, detect-gaps, pre-compact,
                                               post-compact, log-agent, log-agent-stop,
                                               log-instructions, yaml-helper
$DSH_UE_STUDIO_ROOT/statusline.sh
$DSH_UE_STUDIO_ROOT/scripts/artifact-check.sh, project-coherence.sh, migrate-v1-config.sh,
                                               gdd-structure-check.sh, review-scope.sh
$DSH_UE_STUDIO_ROOT/scripts/review-receipts.sh           ← falls back to shasum, which every Mac has
$DSH_UE_STUDIO_ROOT/scripts/godot-parse-check.gd         ← new: /dev-story's Godot parse check
$DSH_UE_STUDIO_ROOT/scripts/story-status.sh              ← new: the story list /help and
                                               /sprint-status route from
$DSH_UE_STUDIO_ROOT/agents/*.md                          ← nearly every agent changed (see Agents
                                               above); merge any you edited, and see
                                               Director agents' memory below
$DSH_UE_STUDIO_ROOT/docs/**                              ← EXCEPT technical-preferences.md, which
                                               is yours and unchanged in 1.1.2.
                                               Includes templates/game-brief.md
                                               (new Reference game line)
$DSH_UE_STUDIO_ROOT/workflow-docs/WORKFLOW-GUIDE.md, $DSH_UE_STUDIO_ROOT/workflow-docs/skill-flow-diagrams.md,
$DSH_UE_STUDIO_ROOT/workflow-docs/COLLABORATIVE-DESIGN-PRINCIPLE.md, $DSH_UE_STUDIO_ROOT/engine-reference/README.md
$DSH_UE_STUDIO_ROOT/engine-reference/godot/current-best-practices.md, breaking-changes.md,
deprecated-apis.md, modules/rendering.md;
$DSH_UE_STUDIO_ROOT/engine-reference/unity/current-best-practices.md,
plugins/addressables.md;
$DSH_UE_STUDIO_ROOT/engine-reference/unreal/modules/networking.md,
$DSH_UE_STUDIO_ROOT/engine-reference/unreal/current-best-practices.md,
plugins/gameplay-ability-system.md
                                             ← corrected examples; the Godot, Unity
                                               and Unreal references gain Command Line
                                               sections (build and test commands per
                                               platform, with sources). If /setup-engine
                                               has updated your copy of one, merge
                                               that file instead
README.md, CHANGELOG.md, UPGRADING.md        ← keep your README if it is your game's
CCGS Skill Testing Framework/
```

---

### Files: Merge Carefully

**`<STUDIO>/settings.json`** — if you have not edited it, overwrite it with the
shipped file. If you have, change the `matcher` of the
`PreToolUse` entry that runs `validate-commit.sh` and `validate-push.sh` from
`"Bash"` to `"Bash|PowerShell"`, and copy the new `deny` rules: the
`PowerShell(…)` ones, `Bash(git push *--force*)` / `Bash(git push * -f*)`, and
the variants of recursive delete, `git clean`, `git reset --hard` and force push
(`rm -fr`, `rm -rf*` with no space, the `--recursive` / `--force` spellings such
as `rm -r --force`, `git clean* -f*`, `git clean* -df*` and the other `git clean`
force forms, the `git *clean* …`, `git *push* -f*` / `-uf*` / `+*` and
`git *reset *--hard*` forms that also catch git options before the subcommand
(`git -C x clean -f`), `git push * +*`, `git * push *--force*`,
`Remove-Item * -r*`). The `git clean` rules name the common force forms rather
than `git clean -*f*`, which would also deny a dry run such as
`git clean -n config/`, and no allow rule can undo a deny. The `git` rules match
anywhere after `git`, so a git command whose text fits one of them is denied even
when nothing dangerous runs: a commit message that mentions one of these
commands, or plain prose such as `git commit -m "push + pull"` (`push` then ` +`)
— reword the message. A dry run written with `-f` first,
`git clean -fn`, is denied too; write it `git clean -n`. 1.1.1's
`Bash(git clean -f*)` is covered by the new rules and can go.

**`<STUDIO>/rules/*.md`** — if you have not edited a rule, overwrite it with the
shipped file. If you have, keep your text, copy
every `paths:` line from the shipped file — they changed in eight rules — and
merge the five changed bodies named below. Without
the Unity (`Assets/**`) and Unreal (`Source/**`, `Content/**`) globs the rule
never loads on those engines. Keep each glob in double quotes — an unquoted
`*` breaks the frontmatter, and a rule whose frontmatter does not parse loads
on every file. The code-rule globs now name their file types (`*.cs`,
`*.{h,cpp}`), `data-files.md`'s end in `*.json`, and five rule bodies changed:
`test-standards.md` names tests per engine, `shader-code.md`,
`gameplay-code.md` and `engine-code.md` give Unity and Unreal examples, and
`agent-memory.md` names every engine's code root.

**`src/CLAUDE.md`** — if you have not edited it, overwrite it with the shipped
file. If you have, merge: its File Routing section now
points to the `specialists` block of `project.yaml` instead of `<STUDIO>/STUDIO.md`.

**`.gitignore`** — add `/reports/` and `/test-results/` (gdUnit4 and Unity test
output), and `!addons/gdUnit4/bin/` on the line after `bin/`: without it the
`bin/` rule keeps gdUnit4's test runner out of your commits, and a fresh clone
or CI has no runner.

**Your `project.yaml` `commands:` block** — `/setup-engine` wrote these into your
project, so updating the template does not change them. If you set up an engine
on 1.1.0 or 1.1.1:

| Engine | Key | Old (1.1.1) | New |
|---|---|---|---|
| Godot | `test` | `godot --headless --script tests/gdunit4_runner.gd` | `godot --headless -s -d --remote-debug tcp://127.0.0.1:0 res://addons/gdUnit4/bin/GdUnitCmdTool.gd -a res://tests --ignoreHeadlessMode` |
| Unity | `build` | `Unity -batchmode -quit -projectPath . -buildTarget <TARGET>` | `"<Unity editor>" -batchmode -quit -projectPath . -buildTarget <TARGET> -build<PLATFORM>Player Builds/<Target>/<Game>.exe` (e.g. `-buildWindows64Player`) |
| Unity | `test` | `Unity -runTests -projectPath . -testPlatform PlayMode` | `"<Unity editor>" -batchmode -runTests -projectPath . -testPlatform EditMode -testResults test-results/editmode.xml` |
| Unity | `smoke` | `Unity -batchmode -quit -projectPath . -executeMethod SmokeCheck.Run` | `"<Unity editor>" -batchmode -quit -projectPath . -logFile -` |
| Unreal | `build` | `RunUAT.bat BuildCookRun -project=<project>.uproject -platform=Win64 -build -cook` | `"<UE root>/Engine/Binaries/DotNET/AutomationTool/AutomationTool.exe" BuildCookRun -project="$(pwd -W 2>/dev/null || pwd)/<project>.uproject" -platform=Win64 -build -cook` |
| Unreal | `test` | `UnrealEditor-Cmd.exe <project>.uproject -ExecCmds="Automation RunTests <project>; Quit" -unattended -nullrhi` | `"<UE root>/Engine/Binaries/Win64/UnrealEditor-Cmd.exe" "$(pwd -W 2>/dev/null || pwd)/<project>.uproject" -ExecCmds="Automation RunTests <project>.; Quit" -unattended -nullrhi -stdout -FullStdOutLogOutput` |
| Unreal | `smoke` | `UnrealEditor-Cmd.exe <project>.uproject -game -nullrhi -unattended -ExecCmds="Quit"` | `"<UE root>/Engine/Binaries/Win64/UnrealEditor-Cmd.exe" "$(pwd -W 2>/dev/null || pwd)/<project>.uproject" -game -nullrhi -unattended -stdout -ExecCmds="Quit"` |
| Unreal | `run` | `UnrealEditor.exe <project>.uproject -game -windowed -ResX=1280 -ResY=720` | `"<UE root>/Engine/Binaries/Win64/UnrealEditor.exe" "$(pwd -W 2>/dev/null || pwd)/<project>.uproject" -game -windowed -ResX=1280 -ResY=720` |

Godot also needs gdUnit4 installed under `addons/gdUnit4/`. If `godot` is not
on your `PATH` (the default on Windows and macOS), `/setup-engine` now writes the
editor's full path instead: put it, double-quoted, at the start of each Godot
`commands.*` value, make the value a single-quoted YAML scalar, and record the
same path as `engine.path` —
`build: '"C:/Program Files/Godot/Godot_v4.6.1-stable_win64.exe" --headless --export-debug "Windows Desktop"'`.
For Unity,
`<Unity editor>` is the editor's full path, quoted — bare `Unity` can resolve to
Unity's separate CLI, which rejects `-batchmode` with exit 2, the same code as a
failed test. The quoted path needs a single-quoted YAML value:
`test: '"C:/Program Files/Unity/Hub/Editor/<version>/Editor/Unity.exe" -batchmode …'`.

The Unreal rows are the Windows commands. On Linux, `build` is
`"<UE root>/Engine/Build/BatchFiles/RunUAT.sh" BuildCookRun … -platform=Linux -build -cook`
and `test`, `run` and `smoke` use `"<UE root>/Engine/Binaries/Linux/UnrealEditor"`
with the same arguments. On macOS keep only `build` (`RunUAT.sh … -platform=Mac`)
and set the other three yourself: Epic documents no command-line editor inside
`UnrealEditor.app`. `/setup-engine`'s Unreal section has the exact lines.

For Unreal, `<UE root>` is the engine folder (`engine.path`) — no editor binary
is on `PATH` — and the project path must be absolute: UE 5.7 does not find a
relative `<project>.uproject` and exits 1 before running anything.
`$(pwd -W 2>/dev/null || pwd)` gives the `C:/…` form in Git Bash, even with
`MSYS_NO_PATHCONV` set. These values contain double quotes, so they take
single-quoted YAML scalars too.

**`.github/workflows/tests.yml` (Godot)** — if `/test-setup` wrote it, add
`permissions:` with `contents: read` and `checks: write` to the `test` job, as
the shipped template now does. The gdUnit4 action publishes a check run, and a
new repository's token is read-only, so without it the job fails even when
every test passes. In the test step, copy the shipped `uses:` line
(`godot-gdunit-labs/gdUnit4-action@v1`), set `godot-version` to the full release
`godot --version` prints (e.g. `4.6.1`; 1.1.1 filled in VERSION.md's `4.6`,
which is not one), and add `version: 'installed'`: without it the action deletes
the gdUnit4 you commit under `addons/` and installs the latest release. If you
protect `main`, require the `Run GdUnit4 Tests` job's check, not `test-results`,
which passes even when a test fails.

**`.github/workflows/tests.yml` (Unreal)** — if `/test-setup` wrote it, add the
`Build Editor Target` step from the shipped `/test-setup` before the test step,
set `UE_ROOT` on the runner, and replace `-log` with
`-stdout -FullStdOutLogOutput` so the results reach the CI log. The 1.1.1
template ran `Automation RunTests MyGame.`; change the filter to your project's
test root (`<Project>.`, as in `commands.test`), or no test matches. A fresh checkout
has no compiled game module, so without the build the editor quits before
running a test. Change `runs-on: self-hosted` to `runs-on: [self-hosted, windows]`:
with the bare label, GitHub can give the job to any self-hosted runner the
repository has, including a Linux one with no Unreal on it. Change each
`shell: bash` to `shell: bash --noprofile --norc -eo pipefail "{0}"`: the
Windows runner passes bash its script path unquoted, so every step fails when
the runner's folder has a space in it.

**Tests written on 1.1.x** — Unity never compiled tests under `tests/`: move them
to `Assets/Tests/EditMode/` or `Assets/Tests/PlayMode/`, each with an assembly
definition (`/test-setup` shows the layout). Unreal never built `Source/Tests/`:
move tests to `Source/<Module>/Private/Tests/`, and replace
`EAutomationTestFlags::GameFilter` with
`EAutomationTestFlags::EditorContext | EAutomationTestFlags::ProductFilter`.

**Director agents' memory** — `creative-director`, `producer` and
`technical-director` now declare `memory: project`, so they read and write
`<STUDIO>/agent-memory/<agent>/` in this project. Notes they saved before are in
`~/.claude/agent-memory/<agent>/` and are no longer read; copy the ones that
belong to this project across. If you edited those agent files, change
`memory: user` to `memory: project` in their frontmatter.

**`production/session-state/active.md`** — no action. The first `/dev-story` or
`/story-done` adds the STATUS and CHECKPOINT blocks at the top of an older file
and leaves the rest alone.

**`design/game-brief.md`** — optional: add a `**Reference game:**` line (see the
template).

**Python 3** — now listed as required. If you ran without it, every setting was
silently at its default; install it and your `project.yaml` takes effect.

**`modes.review_mode` / `production/review-mode.txt`** — 1.1.x's `/sprint-plan`
wrote a review mode into `project.yaml` and `production/review-mode.txt` the first
time it ran, which pinned it over `modes.rigor` for good. If you did not choose
that value yourself, remove both so `modes.rigor` applies again (`/settings`
shows where each value comes from).

**`project.yaml`** — optionally set `framework.version: 1.1.2`. Nothing reads it
for this release.

---

## v1.1.0 → v1.1.1

**Released:** 2026-09-24
**Commit range:** `d056997..v1.1.1`
**Key themes:** Fix for skills and agents failing to start outside auto mode ([#128](https://github.com/Donchitos/Claude-Code-Game-Studios/issues/128))

### What Changed

| Category | Changes |
|----------|---------|
| **Skill fix (66 skills)** | The config line at the top of each skill is now one plain `bash` command, pre-approved in that skill's own `allowed-tools`. The 1.1.0 line aborted the skill outside auto mode |
| **Helper** | `<STUDIO>/hooks/yaml-helper.sh` can be run directly as `bash yaml-helper.sh resolve_config …`, and finds the project root from its own location |
| **Docs** | `<STUDIO>/docs/config-resolution.md` documents the required form and why |

No settings, config files or agents change. Your `project.yaml` and
`project.local.yaml` are untouched apart from the version stamp.

---

### Files: Safe to Overwrite

**Existing files to overwrite (no user content):**
```
$DSH_UE_STUDIO_ROOT/skills/*/SKILL.md                 ← all skills with a config line (66)
$DSH_UE_STUDIO_ROOT/hooks/yaml-helper.sh              ← direct-execution entry point
$DSH_UE_STUDIO_ROOT/docs/config-resolution.md         ← corrected "why this command" section
$DSH_UE_STUDIO_ROOT/docs/director-gates.md            ← example line updated
```

---

### Files: Merge Carefully

**Skills you have edited yourself.** If you customised a skill, keep your
version and change two lines in it — the config line and the `allowed-tools`
entry — to this form, with your skill's folder name in place of `<name>`:

```markdown
allowed-tools: …, Bash(bash "*/.claude/skills/<name>/../../hooks/yaml-helper.sh" resolve_config *)
```
```markdown
!`bash "${CLAUDE_SKILL_DIR}/../../hooks/yaml-helper.sh" resolve_config --keys <same keys as before>`
```

Both halves are needed: the line without the grant still aborts. The same
applies to any skill you wrote yourself that copied the 1.1.0 line.

**`project.yaml`** — optionally set `framework.version: 1.1.1`. Nothing reads it
for this release.

---

## v1.0 → v1.1

**Released:** 2026-09-23
**Key themes:** `project.yaml` as the single source of truth, a modes system
(`modes.rigor` fronting `workflow`/`docs.density`/`qa.level`/`story_granularity`,
plus `review_mode` and `automation`), `/settings`, `project.local.yaml`
per-developer overrides, migration tooling, token-efficiency cuts.

This is the biggest config change since the template's `production/stage.txt`
/ `production/review-mode.txt` era. Read
[CHANGELOG.md](CHANGELOG.md#110--2026-09-23) for the full list of additions —
this section covers what to do about it.

### What Changed

See [CHANGELOG.md](CHANGELOG.md#110--2026-09-23) for the complete list. The
short version: `project.yaml` replaces `production/stage.txt`,
`production/review-mode.txt`, and `<STUDIO>/docs/technical-preferences.md` as
the primary config store (all three still work as a fallback — nothing is
force-deleted), a new `modes` block controls how much process the project
carries (`modes.rigor: minimal | standard | full`), and a new `/settings`
skill views and edits any of it, including a gitignored
`project.local.yaml` for settings that should vary per developer.

### Heads-up: the process level you get by default has changed

`modes.rigor` now defaults to **`minimal`**, not `standard`. If your
`project.yaml` sets `modes.rigor` explicitly, nothing changes for you and you
can skip this.

If it does not, the upgrade is visible: any of the six knobs `rigor` fronts that
you never set moves from the `standard` row to the `minimal` row. In practice
that means fewer required GDD sections, terser writing, coarser stories, no
director review panels, and `qa.level` dropping from `standard` to `minimal`.
Knobs you *did* set explicitly are untouched.

**To keep the old behaviour, pin it in one line:**

```yaml
modes:
  rigor: standard
```

We changed the default because `standard` costs more to reach working code
without producing a better result, and gives nothing back when someone new
picks the project up. Most projects were paying for process that did not repay.
If yours is one that does -- several interacting systems, or a design someone
else has to implement -- `standard` and `full` are one `/settings` call away,
and `/help` and `/gate-check` will suggest raising it as your project grows.

### Files: Safe to Overwrite

**Take `<STUDIO>/` as a whole. Do not copy a subset.** v1.1 adds around 73 new
files under that directory — `automation-modes.md`, `workflow-modes.md`,
`config-resolution.md`, `effects-map.md`, 28 director gates, the game-brief
template, 7 guidance templates, 8 scripts, 6 gate-check references, 10
`CONTRACT.md` files — and the skills cross-reference each other across all of
them. A partial copy leaves skills pointing at documents you do not have, which
fails at the moment you run them rather than at the moment you copy. That is why
there is no short file list here.

```
$DSH_UE_STUDIO_ROOT/          (the whole directory — new and changed files alike)
                  EXCEPT $DSH_UE_STUDIO_ROOT/docs/technical-preferences.md — see the note below.
                  The template ships a placeholder copy of that file; overwriting
                  yours silently discards your Forbidden Patterns and Allowed
                  Libraries, which have no project.yaml equivalent. Back it up
                  before you copy and restore it afterwards.
README.md
CHANGELOG.md
UPGRADING.md
.gitignore        (adds project.local.yaml)
```

> **Strategy A (git merge) protects you here automatically** — git flags that file
> as a conflict because you both changed it. The manual-copy strategies do not:
> a recursive copy overwrites it without a word.

Your own tests under `tests/` and any tooling under `tools/` are yours; the
template ships nothing into either, so nothing there is at risk.

Copying is additive: files *you* added under `<STUDIO>/` survive, because nothing
is deleted. Only files the template also ships get replaced.

All 74 `SKILL.md` files changed in v1.1, and 66 of them now resolve config via
`resolve_config`. If you have not hand-edited any skill file, taking them all is
safe.

> **Two things under `<STUDIO>/` are yours — check them before you copy.**
>
> - `<STUDIO>/docs/technical-preferences.md` still holds your Forbidden Patterns
>   and Allowed Libraries, which have no `project.yaml` equivalent. Keep your
>   copy; see [Merge Carefully](#claudedocstechnical-preferencesmd) below.
> - Anything else you customised — agent definitions and director gates are the
>   usual ones. If your project is in git, `git log --oneline -- <STUDIO>` lists
>   whether you have any. Re-apply your edits on top of the new version rather
>   than keeping your old file wholesale; the new version almost certainly
>   changed there too.

(`project.yaml` itself is not copied from the template — `/start` generates it
for new projects, and `<STUDIO>/scripts/migrate-v1-config.sh` builds it from
your legacy config files for existing ones.)

### Files: Merge Carefully

#### `project.yaml` (new — this is YOUR data, not template infrastructure)

This file does not exist in v1.0. If you have an existing project with
`production/stage.txt`, `production/review-mode.txt`, or a filled-in
`<STUDIO>/docs/technical-preferences.md`, **do not hand-author
`project.yaml`** — those files hold your project's actual configuration and
migrating them by hand risks transcription errors the tooling is built to
avoid. Follow the dedicated
[migration guide](<STUDIO>/workflow-docs/migration-guide-v1.1.md) instead, which walks
`<STUDIO>/scripts/migrate-v1-config.sh` end to end.

If you're starting fresh (no legacy files with real values), just run
`/start` — it writes a complete `project.yaml` for you.

#### `<STUDIO>/docs/technical-preferences.md`

Stays in place. Most of its content (engine, naming, performance budgets,
testing framework, specialists) has a `project.yaml` equivalent now and is
read from there first. Two sections — Forbidden Patterns and Allowed
Libraries — have no `project.yaml` equivalent and this file remains their
home permanently; `--finalize` migration never deletes it.

### After Upgrading

1. If you have an existing project (not starting fresh), read
   [<STUDIO>/workflow-docs/migration-guide-v1.1.md](<STUDIO>/workflow-docs/migration-guide-v1.1.md) and run
   `<STUDIO>/scripts/migrate-v1-config.sh --dry-run` to see what migration
   would do before committing to it.
2. Run `/settings` to see your effective configuration once `project.yaml`
   exists — it shows you the value, source, and whether each setting is
   locally overridable.
3. Consider setting `modes.rigor` explicitly if your project doesn't match
   the `minimal` default — `/settings modes.rigor=standard` to keep the
   process level v1.0 had, `modes.rigor=full` for a project that wants every
   gate. The migration report says this too.
4. If you customised any skill, re-read it against the new version before
   relying on it — a skill that resolves config differently from the rest of
   the framework fails quietly, by taking a default branch rather than by
   erroring.

---

## v0.4.1

**Released:** 2026-04-02
**Key themes:** Art direction integration, asset specification pipeline

### What Changed

| Category | Changes |
|----------|---------|
| **New skill** | `/art-bible` — guided section-by-section visual identity authoring (9 sections). Mandatory art-director Task spawn per section. AD-ART-BIBLE sign-off gate. Required at Technical Setup phase. |
| **New skill** | `/asset-spec` — per-asset visual spec and AI generation prompt generator. Reads art bible + GDD/level/character docs. Writes `design/assets/specs/` files and `design/assets/asset-manifest.md`. Full/lean/solo modes. |
| **New director gates (3)** | `AD-CONCEPT-VISUAL` (brainstorm Phase 4), `AD-ART-BIBLE` (art bible sign-off), `AD-PHASE-GATE` (gate-check panel) |
| **`/brainstorm` update** | Added `Task` to allowed-tools (was missing — blocked all director spawning). Art-director now spawns in parallel with creative-director after pillars lock. Visual Identity Anchor written to game-concept.md. |
| **`/gate-check` update** | Art-director added as 4th parallel director (AD-PHASE-GATE). Visual artifact checks: Visual Identity Anchor (Concept gate), art bible (Technical Setup gate), AD-ART-BIBLE sign-off + character visual profiles (Pre-Production gate). |
| **`/team-level` update** | Art-director added to Step 1 parallel spawn (visual direction before layout). Level-designer now receives art-director targets as explicit constraints. Step 4 art-director role corrected to production-concepts only. |
| **`/team-narrative` update** | Art-director added to Phase 2 parallel spawn (character visual design, environmental storytelling, cinematic tone). |
| **`/design-system` update** | Routing table expanded with art-director + technical-artist for Combat, UI, Dialogue, Animation/VFX, Character categories. Visual/Audio section now mandatory (with art-director Task spawn) for 7 system categories. |
| **`workflow-catalog.yaml`** | `/art-bible` added to Technical Setup (required). `/asset-spec` added to Pre-Production (optional, repeatable). |

### Files: Safe to Overwrite

**New files to add:**
```
$DSH_UE_STUDIO_ROOT/skills/art-bible/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/asset-spec/SKILL.md
$DSH_UE_STUDIO_ROOT/docs/director-gates.md
```

**Existing files to overwrite (no user content):**
```
$DSH_UE_STUDIO_ROOT/skills/brainstorm/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/gate-check/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/team-level/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/team-narrative/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/design-system/SKILL.md
$DSH_UE_STUDIO_ROOT/docs/workflow-catalog.yaml
README.md
UPGRADING.md
```

### Files: Merge Carefully

None — all changes are to infrastructure files with no user content.

---

## v1.0.0-beta → v1.0

**Released:** 2026-05-13
**Commit range:** `49d1e45..HEAD`
**Key themes:** New `/vertical-slice` gate, skill polish & bug fixes, contributor docs

### What Changed

| Category | Changes |
|----------|---------|
| **New skill** | `/vertical-slice` — Pre-Production gate that validates the full game loop with a production-quality end-to-end build before Production. Pairs with the overhauled `/prototype` (concept validation right after `/brainstorm`). |
| **New flow** | Entity inventory step in `/map-systems` — surfaces all named entities up front for cleaner downstream GDD authoring. |
| **UX polish** | Added missing `AskUserQuestion` widgets to 7 skills; comprehensive skill audit for consistency, prompts, and flow gaps; exposed `--review` flag in `argument-hints` for all `team-*` skills. |
| **Bug fixes** | log-agent hooks logged "unknown" `agent_type`; missing `allowed-tools` in `/architecture-decision` and `/story-done`; `rg --type gdscript` is invalid (now uses `--glob *.gd`); session-start preview showed oldest state instead of newest; duplicate `## 0.` heading and broken step numbering in `/architecture-decision`. |
| **Project docs** | Added `CONTRIBUTING.md` (framework contribution guidelines) and `SECURITY.md` (coordinated disclosure policy). |
| **Counts/refs** | Synced agent/skill/hook counts across `WORKFLOW-GUIDE.md`, `README.md`, and agent rosters; fixed stale agent names and skill model-tier fields. |

---

### Files: Safe to Overwrite

**New files to add:**
```
$DSH_UE_STUDIO_ROOT/skills/vertical-slice/SKILL.md
CONTRIBUTING.md
SECURITY.md
```

**Existing files to overwrite (no user content):**
- All files under `<STUDIO>/skills/` modified in the commit range (skill audit + AskUserQuestion widgets + `--review` argument-hints)
- `<STUDIO>/hooks/log-agent.sh` (`agent_type` logging fix)
- `README.md`, `<STUDIO>/workflow-docs/WORKFLOW-GUIDE.md`, `<STUDIO>/workflow-docs/skill-flow-diagrams.md`
- `UPGRADING.md`

---

### Files: Merge Carefully

None — all changes are to infrastructure files with no user content.

---

## v0.4.x → v1.0

**Released:** 2026-03-29
**Commit range:** `6c041ac..HEAD`
**Key themes:** Director gates system, gate intensity modes, Godot C# specialist

### What Changed

| Category | Changes |
|----------|---------|
| **New system** | Director gates — named review checkpoints shared across all workflow skills. Defined in `<STUDIO>/docs/director-gates.md` |
| **New feature** | Gate intensity modes: `full` (all director gates), `lean` (phase gates only), `solo` (no directors). Set globally via `production/review-mode.txt` during `/start`, or override per-run with `--review [mode]` on any gate-using skill |
| **New agent** | `godot-csharp-specialist` — C# code quality in Godot 4 projects |
| **Skill updates (13)** | All gate-using skills now parse `--review [full\|lean\|solo]` and include it in their argument-hint: `brainstorm`, `map-systems`, `design-system`, `architecture-decision`, `create-architecture`, `create-epics`, `create-stories`, `sprint-plan`, `milestone-review`, `playtest-report`, `prototype`, `story-done`, `gate-check` |
| **`/start` update** | Added Phase 3b — sets review mode during onboarding, writes `production/review-mode.txt` |
| **`/setup-engine` update** | Language selection step for Godot (GDScript vs C#) |
| **Docs** | `director-gates.md` — full gate catalog; `WORKFLOW-GUIDE.md` — Director Review Modes section; `README.md` — review intensity customization |

---

### Files: Safe to Overwrite

**New files to add:**
```
$DSH_UE_STUDIO_ROOT/agents/godot-csharp-specialist.md
$DSH_UE_STUDIO_ROOT/docs/director-gates.md
```

**Existing files to overwrite (no user content):**
```
$DSH_UE_STUDIO_ROOT/skills/brainstorm/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/map-systems/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/design-system/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/architecture-decision/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/create-architecture/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/create-epics/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/create-stories/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/sprint-plan/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/milestone-review/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/playtest-report/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/prototype/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/story-done/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/gate-check/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/start/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/quick-design/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/setup-engine/SKILL.md
README.md
$DSH_UE_STUDIO_ROOT/workflow-docs/WORKFLOW-GUIDE.md
UPGRADING.md
```

---

### Files: Merge Carefully

No files require manual merging in this release. All changes are to infrastructure files with no user content.

---

### New Features

#### Director Gates System

All major workflow skills now reference named gate checkpoints defined in
`<STUDIO>/docs/director-gates.md`. Gates are identified by domain prefix and name
(e.g., `CD-CONCEPT`, `TD-ARCHITECTURE`, `LP-CODE-REVIEW`). Each gate defines
which director to spawn, what inputs to pass, what verdicts mean, and how
lean/solo modes affect it.

Skills spawn gates using `Task` with the gate ID and documented inputs, rather
than embedding director prompts inline. This keeps skill bodies clean and makes
gate behavior consistent across all workflow phases.

#### Gate Intensity Modes

Three modes let you control how much director review you get:

- **`full`** (default) — all director gates run at every review checkpoint
- **`lean`** — per-skill director reviews are skipped; phase gates at `/gate-check` still run
- **`solo`** — no director gates anywhere; `/gate-check` checks artifact existence only

Set globally during `/start` (writes `production/review-mode.txt`). Override any
individual run with `--review [mode]` on any gate-using skill:

```
/design-system combat --review lean
/gate-check systems-design --review full
/brainstorm my-game-idea --review solo
```

---

### After Upgrading

1. Run `/start` once to set your preferred review mode — or create `production/review-mode.txt` manually with `full`, `lean`, or `solo`.
2. If you're mid-project, review `<STUDIO>/docs/director-gates.md` to understand which gates apply to your current phase.
3. Run `/skill-test static all` to verify all skills pass structural checks.

---

## v0.4.0 → v0.4.1

**Released:** 2026-03-26
**Commit range:** `04ed5d5..HEAD`
**Key themes:** Genre-agnostic agents, new skills, skill fixes

### What Changed

| Category | Changes |
|----------|---------|
| **New skills (1)** | `/consistency-check` — cross-GDD entity consistency scanner |
| **Skill fixes (all team-*)** | Added no-argument guards, formal `Verdict: COMPLETE / BLOCKED` keywords, per-step AskUserQuestion gates, adjacent area dependency checks (team-level), ethics enforcement (team-live-ops), NO-GO path with Phase skip (team-release) |
| **Agent fixes (4)** | Genre-agnostic language in game-designer, systems-designer, economy-designer, live-ops-designer — removed RPG-specific terms |

---

### Files: Safe to Overwrite

**New files to add:**
```
$DSH_UE_STUDIO_ROOT/skills/consistency-check/SKILL.md
```

**Existing files to overwrite (no user content):**
```
$DSH_UE_STUDIO_ROOT/skills/team-combat/SKILL.md      ← no-arg guard, verdict keywords, gate improvements
$DSH_UE_STUDIO_ROOT/skills/team-narrative/SKILL.md   ← no-arg guard, verdict keywords, gate improvements
$DSH_UE_STUDIO_ROOT/skills/team-ui/SKILL.md          ← no-arg guard, verdict keywords, gate improvements
$DSH_UE_STUDIO_ROOT/skills/team-release/SKILL.md     ← no-arg guard, verdict keywords, NO-GO path
$DSH_UE_STUDIO_ROOT/skills/team-polish/SKILL.md      ← no-arg guard, verdict keywords, gate improvements
$DSH_UE_STUDIO_ROOT/skills/team-audio/SKILL.md       ← no-arg guard, verdict keywords, gate improvements
$DSH_UE_STUDIO_ROOT/skills/team-level/SKILL.md       ← no-arg guard, verdict keywords, adjacent area checks
$DSH_UE_STUDIO_ROOT/skills/team-live-ops/SKILL.md    ← no-arg guard, verdict keywords, ethics enforcement
$DSH_UE_STUDIO_ROOT/skills/team-qa/SKILL.md          ← no-arg guard, verdict keywords, gate improvements
$DSH_UE_STUDIO_ROOT/skills/map-systems/SKILL.md      ← verdict keywords
$DSH_UE_STUDIO_ROOT/skills/create-epics/SKILL.md     ← "May I write" protocol fix, verdict keywords
$DSH_UE_STUDIO_ROOT/skills/create-stories/SKILL.md   ← verdict keywords
$DSH_UE_STUDIO_ROOT/agents/game-designer.md          ← genre-agnostic language
$DSH_UE_STUDIO_ROOT/agents/systems-designer.md       ← genre-agnostic language
$DSH_UE_STUDIO_ROOT/agents/economy-designer.md       ← genre-agnostic language
$DSH_UE_STUDIO_ROOT/agents/live-ops-designer.md      ← genre-agnostic language
```

---

### Files: Merge Carefully

No files require manual merging in this release. All changes are to infrastructure files with no user content.

---

### After Upgrading

1. Run `/skill-test catalog` to verify all skills are indexed.
2. Run `/skill-test lint [skill-name]` after any skill edits to check structural compliance.
3. If you've customized any team-* skills, review the updated versions — no-argument guard and `Verdict:` keywords are now required for all team-* skills.

---

## v0.3.0 → v0.4.0

**Released:** 2026-03-21
**Commit range:** `b1cad29..HEAD`
**Key themes:** Full UX/UI pipeline, complete story lifecycle, brownfield adoption, comprehensive QA/testing framework, pipeline integrity, 29 new skills

### What Changed

| Category | Changes |
|----------|---------|
| **New skills (17)** | `/ux-design`, `/ux-review`, `/help`, `/quick-design`, `/review-all-gdds`, `/story-readiness`, `/story-done`, `/sprint-status`, `/adopt`, `/create-architecture`, `/create-control-manifest`, `/create-epics`, `/create-stories`, `/dev-story`, `/propagate-design-change`, `/content-audit`, `/architecture-review` |
| **New skills QA (12)** | `/qa-plan`, `/smoke-check`, `/soak-test`, `/regression-suite`, `/test-setup`, `/test-helpers`, `/test-evidence-review`, `/test-flakiness`, `/skill-test`, `/bug-triage`, `/team-live-ops`, `/team-qa` |
| **New hooks (4)** | `log-agent-stop.sh` — agent audit trail stop; `notify.sh` — Windows toast notifications; `post-compact.sh` — session recovery reminder after compaction; `validate-skill-change.sh` — advises `/skill-test` after skill edits |
| **New templates (8)** | `ux-spec.md`, `hud-design.md`, `accessibility-requirements.md`, `interaction-pattern-library.md`, `player-journey.md`, `difficulty-curve.md`, and 2 adoption plan templates |
| **New infrastructure** | `workflow-catalog.yaml` (7-phase pipeline, read by `/help`), `docs/architecture/tr-registry.yaml` (stable TR-IDs), `production/sprint-status.yaml` schema |
| **Skill updates** | `/gate-check` — 3 gates now require UX artifacts; Pre-Production gate requires vertical slice (HARD gate) |
| **Skill updates** | `/sprint-plan` — writes `sprint-status.yaml`; `/sprint-status` reads it |
| **Skill updates** | `/story-done` — 8-phase completion review, updates story file, surfaces next ready story |
| **Skill updates** | `/design-review` — removed architecture gap check (wrong stage) |
| **Skill updates** | `/team-ui` — full UX pipeline (ux-design → ux-review → team phases) |
| **Agent updates** | 14 specialist agents — `memory: project` added |
| **Agent updates** | `prototyper` — `isolation: worktree` (throwaway work in isolated git branch) |
| **Model routing** | Haiku/Sonnet/Opus tier assignments documented in coordination rules; skills declare their tier in frontmatter |
| **Directory <STUDIO>/STUDIO.md** | Scaffolded `design/CLAUDE.md`, `src/CLAUDE.md`, `<STUDIO>/workflow-docs/CLAUDE.md` — path-scoped instructions for each directory |
| **Pipeline integrity** | TR-ID stability, manifest versioning, ADR status gates, TR-ID reference not quote |
| **GDD template** | `## Game Feel` section added (input responsiveness, animation targets, impact moments) |

---

### Files: Safe to Overwrite

**New files to add:**
```
$DSH_UE_STUDIO_ROOT/skills/ux-design/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/ux-review/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/help/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/quick-design/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/review-all-gdds/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/story-readiness/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/story-done/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/sprint-status/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/adopt/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/create-architecture/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/create-control-manifest/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/create-epics/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/create-stories/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/dev-story/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/propagate-design-change/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/content-audit/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/architecture-review/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/qa-plan/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/smoke-check/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/soak-test/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/regression-suite/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/test-setup/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/test-helpers/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/test-evidence-review/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/test-flakiness/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/skill-test/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/bug-triage/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/team-live-ops/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/team-qa/SKILL.md
$DSH_UE_STUDIO_ROOT/hooks/log-agent-stop.sh
$DSH_UE_STUDIO_ROOT/hooks/notify.sh
$DSH_UE_STUDIO_ROOT/hooks/post-compact.sh
$DSH_UE_STUDIO_ROOT/hooks/validate-skill-change.sh
$DSH_UE_STUDIO_ROOT/docs/workflow-catalog.yaml
$DSH_UE_STUDIO_ROOT/docs/templates/ux-spec.md
$DSH_UE_STUDIO_ROOT/docs/templates/hud-design.md
$DSH_UE_STUDIO_ROOT/docs/templates/accessibility-requirements.md
$DSH_UE_STUDIO_ROOT/docs/templates/interaction-pattern-library.md
$DSH_UE_STUDIO_ROOT/docs/templates/player-journey.md
$DSH_UE_STUDIO_ROOT/docs/templates/difficulty-curve.md
design/CLAUDE.md
src/CLAUDE.md
$DSH_UE_STUDIO_ROOT/workflow-docs/CLAUDE.md
```

**Existing files to overwrite (no user content):**
```
$DSH_UE_STUDIO_ROOT/skills/gate-check/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/sprint-plan/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/sprint-status/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/design-review/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/team-ui/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/story-readiness/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/story-done/SKILL.md
$DSH_UE_STUDIO_ROOT/docs/templates/game-design-document.md    ← adds Game Feel section
README.md
$DSH_UE_STUDIO_ROOT/workflow-docs/WORKFLOW-GUIDE.md
UPGRADING.md
```

**Agent files to overwrite** (if you haven't written custom prompts into them):
```
$DSH_UE_STUDIO_ROOT/agents/prototyper.md         ← adds isolation: worktree
$DSH_UE_STUDIO_ROOT/agents/art-director.md       ← adds memory: project
$DSH_UE_STUDIO_ROOT/agents/audio-director.md     ← adds memory: project
$DSH_UE_STUDIO_ROOT/agents/economy-designer.md   ← adds memory: project
$DSH_UE_STUDIO_ROOT/agents/game-designer.md      ← adds memory: project
$DSH_UE_STUDIO_ROOT/agents/gameplay-programmer.md ← adds memory: project
$DSH_UE_STUDIO_ROOT/agents/lead-programmer.md    ← adds memory: project
$DSH_UE_STUDIO_ROOT/agents/level-designer.md     ← adds memory: project
$DSH_UE_STUDIO_ROOT/agents/narrative-director.md ← adds memory: project
$DSH_UE_STUDIO_ROOT/agents/systems-designer.md   ← adds memory: project
$DSH_UE_STUDIO_ROOT/agents/technical-artist.md   ← adds memory: project
$DSH_UE_STUDIO_ROOT/agents/ui-programmer.md      ← adds memory: project
$DSH_UE_STUDIO_ROOT/agents/ux-designer.md        ← adds memory: project
$DSH_UE_STUDIO_ROOT/agents/world-builder.md      ← adds memory: project
```

---

### Files: Merge Carefully

#### `<STUDIO>/settings.json`

Four new hooks are registered in this version. If you haven't customized `settings.json`, overwriting is safe. Otherwise, add the following hook entries manually:

- `log-agent-stop.sh` — `SubagentStop` event (agent audit trail stop)
- `notify.sh` — `Notification` event (Windows toast notification)
- `post-compact.sh` — `PostCompact` event (session recovery reminder)
- `validate-skill-change.sh` — `PostToolUse` event filtered to `<STUDIO>/skills/` writes

#### Customized agent files

If you've added project-specific knowledge to agent `.md` files, do a diff and manually add the `memory: project` line to the YAML frontmatter where appropriate. Creative and technical director agents intentionally keep `memory: user` — only specialist agents get `memory: project`.

---

### New Features

#### Complete Story Lifecycle

Stories now have a formal lifecycle enforced by two skills:

- **`/story-readiness`** — validates a story is implementation-ready before a developer picks it up. Checks Design (GDD req linked), Architecture (ADR accepted), Scope (criteria testable), and DoD (manifest version current). Verdict: READY / NEEDS WORK / BLOCKED.
- **`/story-done`** — 8-phase completion review after implementation. Verifies each acceptance criterion, checks for GDD/ADR deviations, prompts code review, updates the story file to `Status: Complete`, and surfaces the next ready story.

Flow: `/story-readiness` → implement → `/story-done` → next story

#### Full UX/UI Pipeline

- **`/ux-design`** — guided section-by-section UX spec authoring. Three modes: screen/flow, HUD, or interaction pattern library. Reads GDD UI requirements and player journey. Output to `design/ux/`.
- **`/ux-review`** — validates UX specs against GDD alignment, accessibility tier, and pattern library. Verdict: APPROVED / NEEDS REVISION / MAJOR REVISION.
- **`/team-ui`** updated: Phase 1 now runs `/ux-design` + `/ux-review` as a hard gate before visual design begins.

#### Brownfield Adoption

**`/adopt`** onboards existing projects to the template format. Audits internal structure of GDDs, ADRs, stories, systems-index, and infra. Classifies gaps (BLOCKING/HIGH/MEDIUM/LOW). Builds an ordered migration plan. Never regenerates existing artifacts — only fills gaps.

Argument modes: `full | gdds | adrs | stories | infra`

Also: `/design-system retrofit [path]` and `/architecture-decision retrofit [path]` detect existing files and add only missing sections.

#### Sprint Tracking YAML

`production/sprint-status.yaml` is now the authoritative story tracking format:
- Written by `/sprint-plan` (initializes all stories) and `/story-done` (sets status to `done`)
- Read by `/sprint-status` (fast snapshot) and `/help` (per-story status in production phase)
- Status values: `backlog | ready-for-dev | in-progress | review | done | blocked`
- Falls back gracefully to markdown scanning if file doesn't exist

#### `/help` — Context-Aware Next Step

`/help` reads your current stage and in-progress work, checks which artifacts are complete, and tells you exactly what to do next — one primary required step, plus optional opportunities. Distinct from `/start` (first-time only) and `/project-stage-detect` (full audit).

#### Comprehensive QA and Testing Framework

Nine new QA/testing skills covering the full testing lifecycle:

- **`/test-setup`** — scaffolds the test framework and CI/CD pipeline for your engine
- **`/test-helpers`** — generates engine-specific test helper libraries (GDUnit4, NUnit, etc.)
- **`/qa-plan`** — generates a QA test plan for a sprint or feature, classifying stories by test type
- **`/smoke-check`** — runs the critical path smoke test gate before QA hand-off
- **`/soak-test`** — generates a soak test protocol for extended play sessions (stability, memory leaks)
- **`/regression-suite`** — maps test coverage to GDD critical paths, identifies fixed bugs lacking regression tests
- **`/test-evidence-review`** — quality review of test files and manual evidence documents
- **`/test-flakiness`** — detects non-deterministic tests by reading CI run logs
- **`/skill-test`** — validates skill files for structural compliance and behavioral correctness (three modes: lint, spec, catalog)

Also new: **`/bug-triage`** re-evaluates all open bugs for priority, severity, and ownership.

#### Skill Validator (`/skill-test`)

`/skill-test` is a meta-skill for validating the harness itself. Run it after editing any skill file. Three modes:
- `lint` — validates YAML frontmatter and required fields
- `spec [skill-name]` — runs behavioral spec tests against a specific skill
- `catalog` — checks that all skills in `<STUDIO>/skills/` are indexed in the catalog

The new `validate-skill-change.sh` hook reminds you to run `/skill-test` automatically when a skill file is modified.

#### Team Live-Ops and Team QA Orchestration

- **`/team-live-ops`** — coordinates live-ops-designer + economy-designer + community-manager + analytics-engineer for post-launch content planning (seasonal events, battle pass, retention)
- **`/team-qa`** — orchestrates qa-lead + qa-tester + gameplay-programmer + producer through a full QA cycle: strategy, execution, coverage, and sign-off

#### Model Tier Routing

Skills are now explicitly assigned to Haiku, Sonnet, or Opus tiers based on task complexity. Read-only status checks use Haiku; complex multi-document synthesis uses Opus; everything else defaults to Sonnet. Tier assignments are documented in `<STUDIO>/docs/coordination-rules.md`.

#### Directory <STUDIO>/STUDIO.md Files

Three new directory-scoped <STUDIO>/STUDIO.md files (`design/`, `src/`, `docs/`) provide path-specific instructions to agents working in those directories. These load automatically when DeepSeek Harness reads files in that directory.

---

### After Upgrading

1. **Verify new hooks** are registered in `<STUDIO>/settings.json` — check for all four: `log-agent-stop.sh`, `notify.sh`, `post-compact.sh`, `validate-skill-change.sh`.

2. **Test the audit trail** by spawning any subagent — both start and stop events should appear in `production/session-logs/`.

3. **Generate sprint-status.yaml** if you're in active production:
   ```
   /sprint-plan status
   ```

4. **Run `/adopt`** if you have existing GDDs or ADRs that predate this template version — it will identify which sections need to be added without overwriting your content.

5. **Validate your skills** after any skill edits with `/skill-test` — the new `validate-skill-change.sh` hook will automatically remind you to do this.

---

## v0.2.0 → v0.3.0

**Released:** 2026-03-09
**Commit range:** `e289ce9..HEAD`
**Key themes:** `/design-system` GDD authoring, `/map-systems` rename, custom status line

### Breaking Changes

#### `/design-systems` renamed to `/map-systems`

The `/design-systems` skill was renamed to `/map-systems` for clarity
(decomposing = *mapping*, not *designing*).

**Action required:** Update any documentation, notes, or scripts that invoke
`/design-systems`. The new invocation is `/map-systems`.

### What Changed

| Category | Changes |
|----------|---------|
| **New skills** | `/design-system` (guided GDD authoring, section-by-section) |
| **Renamed skills** | `/design-systems` → `/map-systems` (breaking rename) |
| **New files** | `<STUDIO>/statusline.sh`, `<STUDIO>/settings.json` statusline config |
| **Skill updates** | `/gate-check` — writes `production/stage.txt` on PASS, new phase definitions |
| **Skill updates** | `brainstorm`, `start`, `design-review`, `project-stage-detect`, `setup-engine` — cross-reference fixes |
| **Bug fixes** | `log-agent.sh`, `validate-commit.sh` — hook execution fixed |
| **Docs** | `UPGRADING.md` added, `README.md` updated, `WORKFLOW-GUIDE.md` updated |

---

### Files: Safe to Overwrite

**New files to add:**
```
$DSH_UE_STUDIO_ROOT/skills/design-system/SKILL.md
$DSH_UE_STUDIO_ROOT/statusline.sh
```

**Existing files to overwrite (no user content):**
```
$DSH_UE_STUDIO_ROOT/skills/map-systems/SKILL.md      ← was design-systems/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/gate-check/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/brainstorm/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/start/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/design-review/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/project-stage-detect/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/setup-engine/SKILL.md
$DSH_UE_STUDIO_ROOT/hooks/log-agent.sh
$DSH_UE_STUDIO_ROOT/hooks/validate-commit.sh
README.md
$DSH_UE_STUDIO_ROOT/workflow-docs/WORKFLOW-GUIDE.md
UPGRADING.md
```

**Delete (replaced by rename):**
```
$DSH_UE_STUDIO_ROOT/skills/design-systems/   ← entire directory; replaced by map-systems/
```

---

### Files: Merge Carefully

#### `<STUDIO>/settings.json`

The new version adds a `statusLine` configuration block pointing to
`<STUDIO>/statusline.sh`. If you haven't customized `settings.json`, overwriting
is safe. Otherwise, add this block manually:

```json
"statusLine": {
  "script": "$DSH_UE_STUDIO_ROOT/statusline.sh"
}
```

---

### New Features

#### Custom Status Line

`<STUDIO>/statusline.sh` displays a 7-stage production pipeline breadcrumb in
the terminal status line:

```
ctx: 42% | claude-sonnet-5 | Systems Design
```

In Production/Polish/Release stages, it also shows the active Epic/Feature/Task
from `production/session-state/active.md` if a `<!-- STATUS -->` block is present:

```
ctx: 42% | claude-sonnet-5 | Production | Combat System > Melee Combat > Hitboxes
```

The current stage is auto-detected from project artifacts, or can be pinned by
writing a stage name to `production/stage.txt`.

#### `/gate-check` Stage Advancement

When a gate PASS verdict is confirmed, `/gate-check` now writes the new stage
name to `production/stage.txt`. This immediately updates the status line for all
future sessions without requiring manual file edits.

---

### After Upgrading

1. **Delete the old skill directory:**
   ```bash
   rm -rf $DSH_UE_STUDIO_ROOT/skills/design-systems/
   ```

2. **Test the status line** by starting a DeepSeek Harness session — you should see
   the stage breadcrumb in the terminal footer.

3. **Verify hook execution** still works:
   ```bash
   bash $DSH_UE_STUDIO_ROOT/hooks/log-agent.sh '{}' '{}'
   bash $DSH_UE_STUDIO_ROOT/hooks/validate-commit.sh '{}' '{}'
   ```

---

## v0.1.0 → v0.2.0

**Released:** 2026-02-21
**Commit range:** `ad540fe..e289ce9`
**Key themes:** Context Resilience, AskUserQuestion integration, `/map-systems` skill

### What Changed

| Category | Changes |
|----------|---------|
| **New skills** | `/start` (onboarding), `/map-systems` (systems decomposition), `/design-system` (guided GDD authoring) |
| **New hooks** | `session-start.sh` (recovery), `detect-gaps.sh` (gap detection) |
| **New templates** | `systems-index.md`, 3 collaborative-protocol templates |
| **Context management** | Major rewrite — file-backed state strategy added |
| **Agent updates** | 14 design/creative agents — AskUserQuestion integration |
| **Skill updates** | All 7 `team-*` skills + `brainstorm` — AskUserQuestion at phase transitions |
| **<STUDIO>/STUDIO.md** | Slimmed from ~159 to ~60 lines; 5 doc imports instead of 10 |
| **Hook updates** | All 8 hooks — Windows compatibility fixes, new features |
| **Docs removed** | `docs/IMPROVEMENTS-PROPOSAL.md`, `docs/MULTI-STAGE-DOCUMENT-WORKFLOW.md` |

---

### Files: Safe to Overwrite

These are pure infrastructure — you have not customized them. Copy the new
versions directly with no risk to your project content.

**New files to add:**
```
$DSH_UE_STUDIO_ROOT/skills/start/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/map-systems/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/design-system/SKILL.md
$DSH_UE_STUDIO_ROOT/docs/templates/systems-index.md
$DSH_UE_STUDIO_ROOT/hooks/detect-gaps.sh
$DSH_UE_STUDIO_ROOT/hooks/session-start.sh
production/session-state/.gitkeep
docs/examples/README.md
.github/ISSUE_TEMPLATE/bug_report.md
.github/ISSUE_TEMPLATE/feature_request.md
.github/PULL_REQUEST_TEMPLATE.md
```

**Existing files to overwrite (no user content):**
```
$DSH_UE_STUDIO_ROOT/skills/brainstorm/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/design-review/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/gate-check/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/project-stage-detect/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/setup-engine/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/team-audio/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/team-combat/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/team-level/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/team-narrative/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/team-polish/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/team-release/SKILL.md
$DSH_UE_STUDIO_ROOT/skills/team-ui/SKILL.md
$DSH_UE_STUDIO_ROOT/hooks/log-agent.sh
$DSH_UE_STUDIO_ROOT/hooks/pre-compact.sh
$DSH_UE_STUDIO_ROOT/hooks/session-stop.sh
$DSH_UE_STUDIO_ROOT/hooks/validate-assets.sh
$DSH_UE_STUDIO_ROOT/hooks/validate-commit.sh
$DSH_UE_STUDIO_ROOT/hooks/validate-push.sh
$DSH_UE_STUDIO_ROOT/rules/design-docs.md
$DSH_UE_STUDIO_ROOT/docs/hooks-reference.md
$DSH_UE_STUDIO_ROOT/docs/skills-reference.md
$DSH_UE_STUDIO_ROOT/docs/quick-start.md
$DSH_UE_STUDIO_ROOT/docs/directory-structure.md
$DSH_UE_STUDIO_ROOT/docs/context-management.md
$DSH_UE_STUDIO_ROOT/workflow-docs/COLLABORATIVE-DESIGN-PRINCIPLE.md
$DSH_UE_STUDIO_ROOT/workflow-docs/WORKFLOW-GUIDE.md
README.md
```

**Agent files to overwrite** (if you haven't written custom prompts into them):
```
$DSH_UE_STUDIO_ROOT/agents/art-director.md
$DSH_UE_STUDIO_ROOT/agents/audio-director.md
$DSH_UE_STUDIO_ROOT/agents/creative-director.md
$DSH_UE_STUDIO_ROOT/agents/economy-designer.md
$DSH_UE_STUDIO_ROOT/agents/game-designer.md
$DSH_UE_STUDIO_ROOT/agents/level-designer.md
$DSH_UE_STUDIO_ROOT/agents/live-ops-designer.md
$DSH_UE_STUDIO_ROOT/agents/narrative-director.md
$DSH_UE_STUDIO_ROOT/agents/producer.md
$DSH_UE_STUDIO_ROOT/agents/systems-designer.md
$DSH_UE_STUDIO_ROOT/agents/technical-director.md
$DSH_UE_STUDIO_ROOT/agents/ux-designer.md
$DSH_UE_STUDIO_ROOT/agents/world-builder.md
$DSH_UE_STUDIO_ROOT/agents/writer.md
```

If you *have* customized agent prompts, see "Merge carefully" below.

---

### Files: Merge Carefully

These files contain both template structure and your project-specific content.
Do **not** overwrite them — merge the changes manually.

#### `<STUDIO>/STUDIO.md`

The template version was slimmed from ~159 lines to ~60 lines. The key
structural change: 5 doc imports were removed because they're auto-loaded
by DeepSeek Harness anyway (agent-roster, skills-reference, hooks-reference,
rules-reference, review-workflow).

**What to keep from your version:**
- The `## Technology Stack` section (your engine/language choices)
- Any project-specific additions you made

**What to adopt from the new version:**
- Slimmer imports list (drop the 5 redundant `@` imports if present)
- Updated collaboration protocol wording

#### `<STUDIO>/docs/technical-preferences.md`

If you ran `/setup-engine`, this file has your engine config, naming
conventions, and performance budgets. Keep all of it. The template version
is just the empty placeholder.

#### `<STUDIO>/docs/templates/game-concept.md`

Minor structural update — a `## Next Steps` section was added pointing to
`/map-systems`. Add that section to your copy if you want the updated
guidance, but it's not required.

#### `<STUDIO>/settings.json`

Check whether the new version adds any permission rules you want. The change
was minor (schema update). If you haven't customized your `settings.json`,
overwriting is safe.

#### Customized agent files

If you've added project-specific knowledge or custom behavior to any agent
`.md` file, do a diff and manually add the new AskUserQuestion integration
sections rather than overwriting. The change in each agent is a standardized
collaborative protocol block at the end of the system prompt.

---

### Files: Delete

These files were removed in v0.2.0. If present in your repo, you can safely
delete them — they're replaced by better-organized alternatives.

```
docs/IMPROVEMENTS-PROPOSAL.md      → superseded by WORKFLOW-GUIDE.md
docs/MULTI-STAGE-DOCUMENT-WORKFLOW.md → content merged into context-management.md
```

---

### After Upgrading

1. **Run `/project-stage-detect`** to verify the system reads your project
   correctly with the new detection logic.

2. **Run `/start`** once if you haven't used it — it now correctly identifies
   your stage and skips onboarding steps you've already done.

3. **Check `production/session-state/`** exists and is gitignored:
   ```bash
   ls production/session-state/
   cat .gitignore | grep session-state
   ```

4. **Test hook execution** — if you're on Windows, verify the new hooks run
   without errors in Git Bash:
   ```bash
   bash $DSH_UE_STUDIO_ROOT/hooks/detect-gaps.sh '{}' '{}'
   bash $DSH_UE_STUDIO_ROOT/hooks/session-start.sh '{}' '{}'
   ```

---

*Each future version will have its own section in this file.*
