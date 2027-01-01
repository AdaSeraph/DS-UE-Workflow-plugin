---
name: learn-engine-api
description: 'Learn, fix and reconcile engine APIs against the installed engine source: LEARN distills a version-pinned snapshot from headers, FIX corrects code from deprecation/API errors, DOCTOR reconciles engine path and version. Triggers on verify engine API, API changed, deprecation warning. 中文触发：核实引擎 API/读引擎源码/API 变了/弃用警告。'
user-invocable: true
metadata:
  argument-hint: learn <engine-path> [plugin-or-class] (default) | fix [paste build warnings/errors] | doctor. Engine path is per-machine — asked, or read from a local gitignored hint.
  allowed-tools: Read, Glob, Grep, Write, Edit, Bash, ask_user_question
  model: sonnet
  portability: pipeline
  source-format: claude-code-skill
  source-path: .claude/skills/learn-engine-api/SKILL.md
---

> **DSH invocation:** `/learn-engine-api learn <engine-path> [plugin-or-class] (default) | fix [paste build warnings/errors] | doctor. Engine path is per-machine — asked, or read from a local gitignored hint.`

When this skill is invoked:

This skill confirms and maintains a post-cutoff engine API by **reading the installed engine source**,
then caches findings into the version-pinned `<STUDIO>/engine-reference/` library. It is the source-reading
sibling of `/setup-engine` (which uses WebSearch). Prefer this skill whenever a source-built engine is
available — actual headers beat web docs (which often serve a *newer* version's page) and beat the
model's pre-cutoff memory.

**Why this exists:** this project pins an engine version beyond the model's training data (see
`<STUDIO>/engine-reference/unreal/VERSION.md`) and bets on experimental plugins whose APIs change between
versions. Guessing API from memory is a known failure mode. This skill makes "read the real source
first" a repeatable flow — for learning a new API, for fixing code when the engine version moves, and
for keeping the engine reference honest across machines.

---

## 0. Modes & Argument Parsing

| Mode | Invocation | Purpose |
|---|---|---|
| **learn** (default) | `learn <engine-path> [plugin-or-class]` | Reverse-learn a plugin/class → write a snapshot. |
| **fix** | `fix` then paste build warnings/errors | Self-correct project code from compiler diagnostics by tracing each to the changed engine source. |
| **doctor** | `doctor` | Reconcile engine path + version against the project's pinned settings. No project-code writes. |

If the first token is `fix` or `doctor`, run that mode. Otherwise treat it as `learn`.
**Section 1 (resolve + reconcile the engine) runs first in EVERY mode.**

---

## 1. Resolve & reconcile the engine source (runs first, every mode)

The engine path differs per machine and must never be committed.

**Resolve the path:**
1. If passed as an argument, use it.
2. Else check for a local hint: read `<STUDIO>/engine-reference/unreal/engine-path.local` (gitignored) or
   an `UE_SOURCE_PATH` env var if present.
3. Else **ask** for it (the user runs a source build and wants the location confirmed per run).
4. Validate it is an engine root: Glob `<path>/Engine/Build/Build.version` or
   `<path>/Engine/Plugins/**/*.uplugin`. If nothing matches, report and re-ask.
5. If the user wants it remembered on this machine, write it to
   `<STUDIO>/engine-reference/unreal/engine-path.local` **and ensure that file is in `.gitignore`** (add
   the entry if missing). Never commit the path; on a new machine this hint is absent → step 3 asks.

**Reconcile the version via git** (the engine checkout is its own git repo):
- `git -C <path> rev-parse --abbrev-ref HEAD` → branch (e.g. `5.7`, `ue5-main`, `release`).
- `git -C <path> describe --tags --always` → nearest tag/commit (e.g. `5.7.0-release-...`).
- `git -C <path> rev-parse --short HEAD` → commit.
- Read the project's pin: `.uproject` `EngineAssociation` and `<STUDIO>/engine-reference/unreal/VERSION.md`
  (Engine Version + Project Pinned date).
- **Compare and surface drift:** if the engine source's branch/tag does not match the pinned version
  (e.g. source is on `ue5-main` or `5.8` but VERSION.md pins 5.7), warn loudly — snapshots and fixes
  must be labelled with the version actually read, and a mismatch means the project may be validating
  against the wrong API. Ask whether to proceed, re-point, or update the pin.
- **Unpinned template:** a VERSION.md whose Engine Version reads `NOT PINNED` is the multi-version
  template before `/setup-engine` has run. Say so, label every snapshot with the version actually read
  from `Build.version` + the commit, and point the user to `/setup-engine unreal <that version>` —
  never write the pin yourself.

**Engine source is READ-ONLY.** Never Write/Edit anything under the engine path.

---

## 2. Read the project's enabled API surface  *(learn mode)*

- Read `<project>.uproject` → parse `Plugins`; keep `"Enabled": true` entries.
- Glob `Source/**/*.Build.cs` → collect `PublicDependencyModuleNames` / `PrivateDependencyModuleNames`
  (the C++ modules actually linked). A plugin can be enabled but not yet linked — note that.
- The intersection (enabled **and** linked, or enabled + post-cutoff) is the priority menu.

---

## 3. Select the target — one per run  *(learn mode)*

If `[plugin-or-class]` was passed, use it. Otherwise list the enabled plugins, flag the
post-cutoff/experimental/HIGH-risk ones per `VERSION.md`, and `ask_user_question` which to learn.
**One plugin per run** — depth per plugin is the point; do several in sequence if asked.

---

## 4. Locate the plugin/module source

- Glob `<EnginePath>/Engine/Plugins/**/<Plugin>.uplugin` to find the plugin root (may be under
  `Experimental/`, `Runtime/`, `Marketplace/`, … — don't hard-code the subfolder).
- Headers: `<PluginRoot>/Source/<Module>/Public`. Canonical usage: `<PluginRoot>/Source/<Module>/Private`
  and any `*Examples*` module. Record exact resolved paths — they become the snapshot's Sources.

---

## 5. Reverse-learn the API from source — the probe  *(learn mode)*

Read the headers for the types the project will actually call. Extract, in order:

1. **Primary classes / components** — the `class X : public Y` line gives the base + the **include path**
   (derive it from the file's location under `Public/`).
2. **Public methods (the verbs)** — setters, queries, action functions, queue/apply calls. Exact names,
   parameter types, `const`/`virtual`.
3. **Structs (data shapes)** — full body: field names, types, **units** (`ForceUnits`, `cm/s`, ms-vs-s
   comments), and which fields are on the base vs the leaf.
4. **Enums (options)** — full body: exact enumerators and values.
5. **Delegates / events** — names and signatures.
6. **Canonical call patterns** — Grep the plugin's own `Private`/examples `.cpp` for real usage and copy
   the working pattern rather than inventing one.

**Tagging discipline (carry into the snapshot):** **[V]** = directly verified in source, safe to code
against; **runtime-open** = cannot be settled by headers, needs a built/running actor (does it
simulate, does it feel right, does subsystem Y drive translation at runtime). Keep them separate.

An empty search is signal (renamed/removed in this version) — widen the pattern; never paper over a
miss with a remembered name.

---

## 6. FIX mode — compiler-driven self-correction loop

Use when a build (often after an engine update) emits deprecation **warnings** or API-change **errors**.
The engine source is the ground truth for what the API became.

For each diagnostic in the pasted build output:

1. **Parse** it → symbol, file, line, and message. Open the project file at that line.
2. **Classify:**
   - **Deprecation** (`warning ... deprecated`, UE `UE_DEPRECATED`) — the message usually names the
     replacement.
   - **Removed / renamed member** (`no member named`, `use of undeclared identifier`).
   - **Signature change** (`no matching function`, `cannot convert`, wrong arg count).
   - **Moved include / missing type** (`incomplete type`, `cannot open include file`).
3. **Trace to engine source:** Grep the engine for the symbol. For deprecations, read the
   `UE_DEPRECATED(<version>, "<message>")` line — it states the version it changed and the replacement.
   For renames/signature changes, read the current declaration in the header. Confirm the new include
   path from the declaring file's location.
4. **Propose the project-code fix** grounded in what the source now says (the new name/signature/include).
   Apply via Edit **only after asking** (collaboration protocol). Note the engine version the API
   changed in.
5. **Update the snapshot:** flip the affected `[V]` entry in
   `<STUDIO>/engine-reference/unreal/plugins/<plugin>.md` to the new signature and add a one-line
   "changed in `<version>`" note, so the reference tracks the migration.
6. **Loop** to the next diagnostic. End with a summary: fixed, still-open, and any that need a rebuild to
   re-surface. The skill does not compile — hand back to the user's IDE build loop and iterate on the
   new output.

---

## 7. Distill into the engine-reference snapshot  *(learn + fix)*

Per project rule, **all engine API knowledge routes through `<STUDIO>/engine-reference/`** — never leave it
only in chat.

- Write/update `<STUDIO>/engine-reference/unreal/plugins/<plugin>.md` in the existing snapshot format (see
  `plugins/mover.md` as the reference): Overview/Status → Core Concepts → Components → code patterns →
  integration notes → **Verification checklist split into _source-confirmed_ vs _runtime-open_** →
  Sources (real `file:line` paths) → a `Source-confirmed against <engine-path> <branch/tag> on <date>`
  stamp.
- Add/refresh the index row in `<STUDIO>/engine-reference/unreal/PLUGINS.md`.
- Update in place if the snapshot exists (flip prior items to `[V]`, bump the verified date/version)
  rather than duplicating.

---

## 8. Verify-before-write protocol (the authoring discipline)

This rule applies whenever **any** code is written against an engine API — in this skill, in `/dev-story`,
in ad-hoc coding, and as the basis of `/code-review`'s Phase 6.5 (Engine API Verification), which
confirms engine-API calls in reviewed code against the snapshot or source:

> **If you are not 100% sure how an engine API is called, read its source declaration first, then write.
> Do not write from memory and discover the truth at compile time.**

- Before writing a call to an uncertain class/method/struct, resolve the engine path (Section 1) and
  Read/Grep the declaring header (and a Private `.cpp` for a usage example).
- Write the call to match the source exactly; cite the `file:line` in a code comment or the snapshot.
- If the API is post-cutoff and not yet in `<STUDIO>/engine-reference/`, capture it there (Section 7) so the
  next author doesn't re-derive it.
- Reserve a `TODO[<engine>-<version>-verify]` marker only for things that genuinely cannot be settled
  from source (runtime-open) — not as a substitute for reading a header you could have read.

---

## 9. Collaboration protocol & guardrails

- Follow the project Collaboration Protocol: present findings/draft and **ask before Write/Edit** to
  project files. Bundle the snapshot + PLUGINS.md row into one approval; in fix mode, confirm each set
  of code edits.
- **Read-only engine:** never modify files under the engine path.
- **Per-machine path:** ask/confirm each run; store only in a gitignored local hint; never commit it.
- **Version honesty:** label every snapshot/fix with the engine branch/tag actually read; surface any
  drift from the project's pin.
- Keep header-verifiable **[V]** claims separate from runtime-only ones; a remembered name is not [V].
- This skill never compiles or runs — it reads source and writes docs/code edits. Pair it with the
  user's IDE build loop to close runtime-open items and to re-surface fix-mode diagnostics.

---

## Worked reference example (the quality bar)

`<STUDIO>/engine-reference/unreal/plugins/mover.md` was produced by the learn flow and is the output-quality
reference:

- Path resolved to the engine root; plugin found at `Engine/Plugins/Experimental/Mover`.
- Headers read: `CharacterMoverComponent.h`, `MoverComponent.h`, `LayeredMove.h`,
  `MoverDataModelTypes.h`, `MoverSimulationTypes.h`, `MoveLibrary/MovementUtilsTypes.h`.
- Verified the queue verb (`UMoverComponent::QueueLayeredMove(TSharedPtr<FLayeredMoveBase>)`), velocity
  getter (`GetVelocity()`), layered-move fields (`Velocity` on the leaf; `MixMode`/`DurationMs` on the
  base, with >0/0/<0 duration semantics), `EMoveMixMode` values, and the input pattern copied from a
  Private `.cpp` (`InputCollection.FindOrAddMutableDataByType<FCharacterDefaultInputs>()` →
  `SetMoveInput(...)`).
- Tagged runtime-open items (mode config actually simulating; feel validation; whether
  `FLayeredMove_AnimRootMotion` drives translation) separately from the `[V]` surface.

Reproduce that depth, that source-citation, and that [V]-vs-runtime-open split on every run.
