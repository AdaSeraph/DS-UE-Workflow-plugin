---
name: lyra-bootstrap
description: 'Write the Lyra architecture into a new project: Lyra''s framework plugins, Experiences/PawnData/init chain, input, UI layers, then GAS the Lyra way, stage by stage with /ue-build gates. Triggers on new project on Lyra, bootstrap Lyra. 中文触发：新建项目写 Lyra 架构/Lyra 基座代码/搭 Lyra 框架。'
user-invocable: true
metadata:
  argument-hint: '[status | stage <n>]'
  allowed-tools: Read, Glob, Grep, Write, Edit, Bash, Agent, AskUserQuestion, Bash(bash "*/.claude/skills/lyra-bootstrap/../../hooks/yaml-helper.sh" resolve_config *)
  model: sonnet
  portability: studio
  source-format: claude-code-skill
  source-path: .claude/skills/lyra-bootstrap/SKILL.md
---

> **DSH invocation:** `/lyra-bootstrap [status | stage <n>]`

> **DSH preflight — run this before continuing.** DSH does not execute Claude Code's shell preludes when a skill loads. Run the command below with the shell tool and use its output wherever this skill refers to resolved values.
>
> ```bash
> bash "$DSH_UE_STUDIO_ROOT/hooks/yaml-helper.sh" resolve_config --keys automation
> ```

**Automation mode**: Resolve `modes.automation` (`project.local.yaml` →
`project.yaml` → default `collaborative`). Every `AskUserQuestion` call and
every file write follows `<STUDIO>/docs/automation-modes.md`
(collaborative asks always · guided major-only · autonomous logs and proceeds;
`automation_always_ask` categories always prompt).

# Lyra Bootstrap — write the Lyra architecture into a new project

Every project starts on Lyra (`<STUDIO>/docs/code-pipeline.md` § Lyra baseline).
**Route A** creates the project from the Lyra Starter Game and the architecture
arrives with it. **Route B** starts from a blank C++ project, and this skill
**writes the Lyra architecture into it** when the project is created, before any
game story is planned. Nothing is downloaded: the code comes from the studio's own
template, `templates/` next to this file (`templates/README.md`). When it finishes,
the project has Lyra's shape:

- Lyra's 11 framework plugins under `Plugins/`;
- the Lyra core in `Source/<Module>/`;
- GAS layered on top the Lyra way;
- GameFeature plugins for everything after.

Run it from `/setup-engine` § 7.5 (route B), from `/adopt` for a project that
lacks the baseline, or directly. Re-running is safe: pieces already present are
reported, not rewritten.

**Output**

| What | Where | Class names |
|---|---|---|
| Framework plugins — ModularGameplayActors, GameplayMessageRouter, AsyncMixin, GameSubtitles, PocketWorlds, CommonUser, CommonGame, UIExtension, CommonLoadingScreen, CommonStartupLoadingScreen, GameSettings | `Plugins/<Plugin>/` (`<Plugin>.uplugin`, `Source/<ModuleName>/<ModuleName>.Build.cs`, `Public/`, `Private/`) | Lyra's framework names (`AModularCharacter`, `UGameplayMessageSubsystem`, `UCommonUserSubsystem`, `UPrimaryGameLayout`, `UUIExtensionSubsystem`, `ULoadingScreenManager`, `UGameSettingRegistry`). They carry no `Lyra` prefix, so the ★ skills apply to them verbatim |
| Lyra core (layer 1) — Experiences, PawnData, init-state chain, input, UI glue, GameFeature actions | `Source/<Module>/<System>/` | The project prefix in place of `Lyra` (`ULyraExperienceDefinition` → `U<Prefix>ExperienceDefinition`) |
| Lyra + GAS (layer 2) | `Source/<Module>/AbilitySystem/` | Same prefix rule |
| Engine config the architecture needs | `Config/DefaultEngine.ini`, `DefaultGame.ini`, `DefaultInput.ini` | — |
| The class map | `docs/architecture/lyra-baseline.md` | Lyra name → project name for every piece written |

**Never written here:** `.uasset` / `.umap` files, which the editor creates from the
Phase 5 checklist. The project scaffold is also off limits: the `.uproject` itself,
`Target.cs`, and the creation of the primary module. This skill *edits* only the
module's `Build.cs` (dependency list and include path) and the `.uproject` `Plugins`
array, and it shows both as diffs.

---

## Phase 1: Preconditions, route, source and inventory

1. **Engine pinned** — `engine.version` in `project.yaml` (else `VERSION.md`).
   Unpinned → stop: "Run `/setup-engine` first."
2. **Project exists** — a `*.uproject` at the repo root. None → stop and tell the
   user to create a **blank C++ project** in the editor at the repo root (route B),
   then re-run. Do not create one.
3. **Route** — `Source/LyraGame/` exists → **route A**: the Lyra Starter Game
   already carries the architecture. Report `Lyra baseline: route A — nothing to
   write` and stop with verdict COMPLETE.
4. **Module** — resolve `<Module>` per `<STUDIO>/docs/code-root-resolution.md`.
   Unresolved → stop; never guess where code goes.
5. **Prefix** — on a re-run, read it from `docs/architecture/lyra-baseline.md`.
   Otherwise ask for the project's class prefix (the short name that replaces
   `Lyra`, e.g. `MG` for `UMGExperienceDefinition`); propose one derived from
   `<Module>`. It must be 1–8 alphanumerics starting with a capital, and not `Lyra`.
6. **Lyra source** — run `bash <STUDIO>/skills/lyra-bootstrap/lyra-source.sh` and
   record its summary lines. `template_matches_pin` and `lyra_matches_pin` pick the
   row of `<STUDIO>/docs/lyra-source-resolution.md` § Version gap that Phase 3 follows.
   `lyra_source: none` is a normal result (a Launcher install): the template alone is
   used.
7. **Inventory** — run the renderer as a dry run:
   `bash <STUDIO>/skills/lyra-bootstrap/render-template.sh --project . --module <Module> --prefix <Prefix> --dry-run`.
   Each file is `would-write` (missing), `present` (identical) or `present-differs`.
   Present pieces are not rewritten. A differing piece is reported for the lead to
   reconcile, never overwritten. `missing-template` or `unlisted` lines mean the
   template itself is broken: stop and report them.

`/lyra-bootstrap status` stops here and prints the inventory.

## Phase 2: The baseline — stages

The stages follow compile dependencies, and each one builds green on its own
before the next starts. The architecture is still **Lyra, then Lyra + GAS**:
stage 3 only defines the GAS data types the core points at, and stage 5 wires them
the Lyra way, with the ASC on the player state and ability sets granted through
PawnData and Experience actions.

| Stage | Writes (from `templates/manifest.yaml`) | Read first (≤ 3) | Implementer (+ reviewer) |
|---|---|---|---|
| **0 — Module wiring** | `Build.cs`: `PublicIncludePaths.Add(ModuleDirectory)` and the manifest's `module_dependencies`; `.uproject` `Plugins`: the manifest's `engine_plugins` plus the 11 framework plugins; `<Prefix>LogChannels`, `<Prefix>GameplayTags` (init states, native input tags, UI layer tags) | `ue-game-features`, `ue-module-build-system` | `unreal-specialist` |
| **1 — Framework plugins A** | ModularGameplayActors (modular GameMode, GameState, PlayerController, PlayerState, Character, Pawn, AIController); GameplayMessageRouter (`UGameplayMessageSubsystem`, async listen node); AsyncMixin; GameSubtitles; PocketWorlds | `ue-game-features`, `ue-lyra-experiences` | `gameplay-programmer` (+ `unreal-specialist`) |
| **2 — Framework plugins B** | CommonUser (local users); CommonGame (UI manager and policy, `UPrimaryGameLayout` and its layer stacks, common local player, player controller and game instance, messaging dialogs, UI extensions library); UIExtension (subsystem, handles, point widget); CommonLoadingScreen; CommonStartupLoadingScreen; GameSettings (registry, settings, edit conditions, data sources, list widgets) | `ue-lyra-ui`, `ue-common-user-online` | `ui-programmer` + `network-programmer` (+ `ue-umg-specialist`, `ue-replication-specialist`) |
| **3 — Ability and input data** | ASC subclass (input-tag processing, activation groups, tag relationships); GameplayAbility base (activation policy and group); AbilitySet (grant and remove with handles); ability tag relationship mapping; AttributeSet base; InputConfig (InputAction → InputTag) | `ue-gameplay-abilities`, `ue-lyra-input` | `gameplay-programmer` (+ `ue-gas-specialist`) |
| **4 — Experiences and UI** | PawnData; Experience definition, action set, manager component (on the GameState) and plugin ref-counting; experience settings; WorldSettings; GameState; `AsyncAction_ExperienceReady`; AssetManager; GameInstance (registers the init states); local player; HUD; activatable widget; UI manager subsystem; UI messaging; GameFeature action base and the AddWidgets action | `ue-lyra-experiences`, `ue-game-features`, `ue-lyra-ui` | `gameplay-programmer` (+ `unreal-specialist`) |
| **5 — Pawn, controller, input and GAS wiring** | PawnExtension component (init-state chain); Hero component; Character; PlayerController; PlayerState (owns the ASC, grants PawnData's ability sets); GameMode (experience selection, spawn from PawnData); input component; AddInputMapping, AddInputBinds and AddAbilities GameFeature actions; then the `templates/config/` fragments merged into `Config/` | `ue-lyra-experiences`, `ue-lyra-input`, `ue-gameplay-abilities` | `gameplay-programmer` (+ `ue-gas-specialist`) |

**Written later, by stories, on the same patterns.** Stories add the rest of Lyra
through `/dev-story` when the game's design needs it:

- camera modes, teams, indicators, local/shared settings and settings screens;
- inventory and equipment, interaction;
- health and damage attribute sets, the gameplay cue manager, game phases;
- online login and sessions (CommonUser's online half).

`templates/README.md` § Minimal versus Lyra lists what each template leaves out.
The bootstrap is the minimum that boots a pawn through an Experience, with input,
the UI layers and GAS in place.

## Phase 3: One plan, one approval

Spawn `lead-programmer` to write one Implementation Plan covering every missing
piece. The plan includes:

- the file list per stage — the Phase 1 dry run, by stage;
- the class map (Lyra name → project name);
- the `Build.cs`, `.uproject` and `.ini` diffs (the `.ini` diffs are
  `templates/config/` rendered with the prefix and module, against the project's files);
- the sourcing for each piece;
- the risks.

Knowledge skills are selected per stage from the table above and announced per
`<STUDIO>/docs/ue-skill-map.md` (`Knowledge skills: /ue-lyra-experiences,
/ue-lyra-input`).

**Sourcing.** The template is the code source for every piece. Engine APIs are
verified by `unreal-specialist` against the installed engine headers (Source
Verification Protocol in `code-pipeline.md`), with `/learn-engine-api` for anything
past the knowledge cutoff. Plan §4 labels each piece by the Version gap row
Phase 1 picked (`<STUDIO>/docs/lyra-source-resolution.md`):

- **Template matches the pin** — `template <ver>`.
- **Gap, version-matched Lyra on disk** — `template <ver> + Lyra <ver> reference`.
  `lyra-source.sh counterparts --lyra <LYRA>` maps each template file to the Lyra
  file to read when porting.
- **Gap, no matching Lyra** — `template <ver> — NOT SOURCEABLE: Lyra <pin> idioms`.
  The build gate and `/learn-engine-api fix` carry the proof. Say so in the plan
  and in the report.

Never copy a file from `<LYRA>` into the project or into the template: `<LYRA>` is
read, never copied (`lyra-source-resolution.md` § Licensing).

Show the plan and ask: **"May I write these files?"** Approval covers exactly the
plan's file list and diffs. Any file outside it gets its own ask.

## Phase 4: Write, stage by stage

For each stage, in order:

1. Render it:
   `bash <STUDIO>/skills/lyra-bootstrap/render-template.sh --project . --module <Module> --prefix <Prefix> --stage <n>`.
   Stage 0 also applies the approved `Build.cs` and `.uproject` diffs. Stage 5 ends
   by merging the approved `.ini` diffs. Every `written` path must be in the approved
   plan; a `present-differs` path goes to the lead and is not overwritten.
2. Spawn the implementer with that stage's plan section and its `Knowledge skills:`
   line. The implementer reviews the rendered files against the plan and ports any
   version delta the plan named. The skill owner reviews, as in `/dev-story`.
3. Run `/ue-build` after the stage.
   - Compile must be green.
   - If `/test-setup` has run, stage 5 adds unit tests to `Source/<Module>Tests/`:
     init-state ordering, and AbilitySet grant and remove. Otherwise report
     `tests: NOT ASSESSED — no test module` for that stage.
4. Record the stage in `docs/architecture/lyra-baseline.md` (see Phase 6).

A red build stops the run at that stage: the implementer fixes it inside the
`/ue-build` loop. If it is still red, report the stage and resume later with
`/lyra-bootstrap stage <n>`. Never start the next stage on a red build. If no
build toolchain is available, the stage is written but its build is `NOT
ASSESSED`, and the report says so by stage.

## Phase 5: Editor checklist and boot check

Agents never write `.uasset`. Print the assets the user creates in the editor, with
the project's class names. The paths match `templates/config/DefaultGame.ini`:

- a GameFeature plugin `<Prefix>Core` (Edit → Plugins → Add → Game Feature (with C++
  if needed)) — the first home for game features;
- input actions `IA_Move`, `IA_Look_Mouse`, `IA_Look_Stick` (Axis2D) and a mapping
  context `IMC_Default`;
- an input config data asset (`<Prefix>InputConfig`) with native actions tagged
  `InputTag.Move`, `InputTag.Look.Mouse`, `InputTag.Look.Stick`;
- an AbilitySet (it may start empty);
- a pawn Blueprint `B_<Prefix>Hero` (parent `<Prefix>Character`) with a
  `<Prefix>HeroComponent` whose `DefaultInputMappings` holds `IMC_Default`; add a
  spring arm and camera until the camera story;
- the PawnData `/Game/Characters/PD_<Prefix>Hero` (pawn class, ability sets, input
  config);
- the default Experience `/Game/System/Experiences/B_<Prefix>DefaultExperience`
  (Blueprint class, parent `<Prefix>ExperienceDefinition`, DefaultPawnData set);
- the layout widget `W_<Prefix>PrimaryLayout` (parent `PrimaryGameLayout`) with four
  `CommonActivatableWidgetStack`s registered as `UI.Layer.Game`, `UI.Layer.GameMenu`,
  `UI.Layer.Menu`, `UI.Layer.Modal` (`RegisterLayer` in its construction), and the UI
  policy `/Game/UI/B_<Prefix>UIPolicy` (parent `GameUIPolicy`) that names it;
- optionally the dialog `/Game/UI/W_<Prefix>ConfirmationDialog` (parent
  `CommonGameDialog`);
- a test map whose world settings `DefaultGameplayExperience` names the default
  Experience.

Then run the boot check per `<STUDIO>/docs/run-and-observe.md`:

- PIE on the test map;
- the Experience loads (`EXPERIENCE: Loaded` in the log);
- the pawn spawns through PawnData and moves on input;
- the layout's layers exist.

Retain the screenshot as `production/qa/evidence/lyra-bootstrap-<date>.png`. If
the check cannot run here (no editor), mark it `NOT ASSESSED` and hand the steps to
the user.

## Phase 6: Record and report

Write (create or update) **`docs/architecture/lyra-baseline.md`**. It is the class
map every later skill reads:

- `/setup-engine` § 7.5 uses it for route detection;
- `lead-programmer` and `/dev-story` use its names in plans;
- `/code-review` checks new code against it;
- `/create-architecture` and `/adopt` read it for the baseline.

It contains:

- route B, the pinned engine version, the prefix, `<Module>`, the template version,
  and the Phase 1 `lyra_source` / `lyra_version` lines;
- one row per piece: Lyra name → project name, file, stage, status (written,
  present or missing), sourcing label;
- the stage build results, the checklist state, the evidence path.

Then report:

```
Lyra Bootstrap — route B (template 5.8, pin <ver>, Lyra reference <path|none>)
Stage 0 Module wiring                 written   build green
Stage 1 Framework plugins A           written   build green
...
Stage 5 Pawn, controller, input, GAS  written   build green
Boot check                            observed  production/qa/evidence/lyra-bootstrap-<date>.png
Class map                             docs/architecture/lyra-baseline.md
```

**Verdict** (a failure outranks a gap, and a gap outranks a pass):

- **INCOMPLETE** — a stage failed its build or was not written. Name the stage and
  the resume command.
- **NOT ASSESSED** — every stage is written, but a build or the boot check could not
  run. Name each gate that did not run.
- **COMPLETE** — every stage is written with a green build, and the boot check was
  observed with a retained screenshot. A `NOT SOURCEABLE` sourcing label is listed
  under the verdict; it does not lower it.

**Next steps:** `/test-setup` if it has not run (then re-run `/lyra-bootstrap stage
5` to add its tests). After that, `/create-architecture` maps the game's systems onto
this baseline, and `/dev-story` builds each system through GameFeature plugins. The first
GFP + Experience recipe (UE 5.8.4-verified) is `/ue-lyra-experiences` →
`references/lyra-distill-5.8/07-howto-create-gfp-and-experience.md`.

## Rules

- **Route A is never written over.** The Lyra Starter Game already is the
  baseline.
- **The template is the only code source.** Never copy from `<LYRA>` (Epic's Lyra
  on disk) into the project or the template; read it to port version changes.
- **Framework plugins keep Lyra's framework names; game-module classes take the
  project prefix.** Never name a class `Lyra*`.
- **Lyra, then Lyra + GAS.** GAS lives on the Lyra base (ASC on the player state,
  sets granted through PawnData and actions). Stage 5 never starts before stages 0–4
  build green.
- **Idempotent.** Present pieces are reported, not rewritten. A differing piece goes
  to the lead, never overwritten.
- **No `.uasset`, no project scaffold.** Assets come from the Phase 5 checklist, and
  the `.uproject` and primary module come from the editor.
