---
name: setup-engine
description: Configure the Unreal Engine version, language balance and specialists. Pins it in CLAUDE.md; WebSearch fills reference docs when the version is beyond LLM training data.
user-invocable: true
metadata:
  argument-hint: '[unreal] [version] | refresh | upgrade [old-version] [new-version] | no args for guided setup'
  allowed-tools: Read, Glob, Grep, Write, Edit, WebSearch, WebFetch, Agent, AskUserQuestion, Bash(bash "*/.claude/skills/setup-engine/../../hooks/yaml-helper.sh" resolve_config *), Bash(uname -s), Bash(bash .claude/scripts/project-coherence.sh*)
  model: sonnet
  portability: studio
  source-format: claude-code-skill
  source-path: .claude/skills/setup-engine/SKILL.md
---

> **DSH invocation:** `/setup-engine [unreal] [version] | refresh | upgrade [old-version] [new-version] | no args for guided setup`

# Setup Engine — Unreal Engine version pin & maintenance

> **This studio is Unreal-only.** The engine is not a choice here: this skill
> **pins, refreshes and upgrades** the Unreal version, and sets the C++/Blueprint
> balance, the specialists and the commands.
>
> 本工作室只用 Unreal。本 skill 只管**版本 pin / 刷新 / 升级**，以及 C++/蓝图比重、专家路由和命令。

**Division of labour** — two skills, two evidence sources:

| Skill | Evidence | Answers |
|---|---|---|
| `/setup-engine` (this one) | **Web** — release notes, migration guides, changelogs | "What version are we on, what changed between releases, what's the risk?" |
| `/learn-engine-api` | **Local engine source** — real headers under the engine root | "What is this API's actual signature in *our* build?" |

Source beats web. When the two disagree, `/learn-engine-api` wins and this skill's notes get corrected.

---

> **DSH preflight — run this before continuing.** DSH does not execute Claude Code's shell preludes when a skill loads. Run the command below with the shell tool and use its output wherever this skill refers to resolved values.
>
> ```bash
> bash "$DSH_UE_STUDIO_ROOT/hooks/yaml-helper.sh" resolve_config --keys workflow
> ```

**Tier awareness.** The `workflow` tier resolved above governs which design
artifact this skill expects and the finish path it recommends in §12:
- **`minimal`** — the design artifact is the one-page `design/game-brief.md`
  (no GDDs, systems decomposition, or per-system design at this tier).
  `/setup-engine` runs *first* in the minimal path, so a missing brief here is
  normal, not a gap. The finish path is the 4-step floor.
- **`standard` / `full`** — the design artifact is `design/gdd/game-concept.md`
  and the finish path is the full pipeline.

If the preflight command produced no output (shell preprocessing disabled), assume `minimal` (the default).

## 1. Parse Arguments

This studio is **Unreal-only** — the engine is fixed; this skill pins the version,
the C++/Blueprint balance, the specialists and the commands. Modes:

- **Full spec**: `/setup-engine unreal 5.8` (or `/setup-engine 5.8`) — version provided
- **Engine only**: `/setup-engine unreal` — version will be looked up
- **No args**: `/setup-engine` — guided mode (project shape + version)
- **Refresh**: `/setup-engine refresh` — update reference docs (see Section 10)
- **Upgrade**: `/setup-engine upgrade [old-version] [new-version]` — migrate to a new engine version (see Section 11)

**Any other engine name** (e.g. `/setup-engine <other-engine>`): do not configure
it. Output *"This studio is configured for Unreal Engine 5 only — its agents,
skills, reference docs and hooks target Unreal. Run `/setup-engine unreal` to
continue."* and stop. Never write a non-Unreal `engine.name`: the enum in
`yaml-helper.sh` rejects it, so every later config read would hard-error.

---

## 2. Guided Setup (Project Shape and Language)

**Read `references/2-guided-mode.md` now and follow it** — this phase's steps are in that file, not here. Read it again if the conversation was compacted or resumed during this phase.

## 3. Look Up Current Version

**Read `references/3-version.md` now and follow it** — this phase's steps are in that file, not here. Read it again if the conversation was compacted or resumed during this phase.

## 4. Update <STUDIO>/STUDIO.md Technology Stack

**Read `references/4-claude-md-stack.md` now and follow it** — this phase's steps are in that file, not here. Read it again if the conversation was compacted or resumed during this phase.

## 5. Populate Technical Preferences

**Read `references/5-technical-preferences.md` now and follow it** — this phase's steps are in that file, not here. Read it again if the conversation was compacted or resumed during this phase.

## 5.5 Populate `project.yaml` (Primary Config Store)

**Read `references/5.5-project-yaml.md` now and follow it** — this phase's steps are in that file, not here. Read it again if the conversation was compacted or resumed during this phase.

## 6. Determine Knowledge Gap

**Read `references/6-knowledge-gap.md` now and follow it** — this phase's steps are in that file, not here. Read it again if the conversation was compacted or resumed during this phase.

## 7. Populate Engine Reference Docs

**Read `references/7-reference-docs.md` now and follow it** — this phase's steps are in that file, not here. Read it again if the conversation was compacted or resumed during this phase.

## 7.5 Check for the Unreal Project — on the Lyra baseline

**Read `references/7.5-scaffold.md` now and follow it** — this phase's steps are in that file, not here. Read it again if the conversation was compacted or resumed during this phase.

## 8. Verify the <STUDIO>/STUDIO.md Import (and 8.5 Read Back)

**Read `references/8-verify.md` now and follow it** — this phase's steps are in that file, not here. Read it again if the conversation was compacted or resumed during this phase.

## 9. Update Agent Instructions

Ask: "May I add a Version Awareness section to the engine specialist agent files?" before making any edits.

For `unreal-specialist` and every `ue-*-specialist` agent, verify it has a
"Version Awareness" section (all seven ship with one). If one is missing, add it
following the pattern in `unreal-specialist.md`.

The section should instruct the agent to:
1. Read `<STUDIO>/engine-reference/unreal/VERSION.md`
2. Check deprecated APIs before suggesting code
3. Check breaking changes for relevant version transitions
4. Say so and mark an API unverified when the reference does not cover it —
   or verify it against the installed engine's headers (`/learn-engine-api`)

---

## 10. Refresh Subcommand

If invoked as `/setup-engine refresh`:

1. Read the existing `<STUDIO>/engine-reference/unreal/VERSION.md` to get
   the current version
2. Use WebSearch to check for:
   - New engine releases since last verification
   - Updated migration guides
   - Newly deprecated APIs
3. Update all reference docs with new findings (sourcing rule: Section 7)
4. Update "Last verified" dates on all modified files
5. Report what changed

---

## 11. Upgrade Subcommand

**Read `references/11-upgrade.md` now and follow it** — this phase's steps are in that file, not here. Read it again if the conversation was compacted or resumed during this phase.

## 12. Output Summary

**Read `references/12-output-summary.md` now and follow it** — this phase's steps are in that file, not here. Read it again if the conversation was compacted or resumed during this phase.

## Guardrails

- NEVER guess an engine version — always verify via WebSearch or user confirmation
- `project.yaml` is the primary config store (v1.1). Always dual-write engine
  config to BOTH `project.yaml` (primary) and `technical-preferences.md` (legacy
  mirror). If the two ever diverge, `project.yaml` is authoritative.
- NEVER overwrite existing reference docs without asking — append or update
- If reference docs already exist for a different engine, ask before replacing
- Always show the user what you're about to change before making <STUDIO>/STUDIO.md edits
- If WebSearch returns ambiguous results, show the user and let them decide
- NEVER write an `engine.name` other than `Unreal` — this studio's agents, skills,
  hooks and reference docs are Unreal-only, and the config enum rejects any other
  value.
- NEVER hand-write a `.uproject`, `.Target.cs` or `.Build.cs` scaffold — the
  editor generates them (Section 7.5).
- NEVER direct a new project onto anything but the Lyra baseline (route A, or
  route B through `/lyra-bootstrap`, Section 7.5) — the studio's code architecture
  is Lyra, then Lyra + GAS.
- **Source beats web.** Web notes are leads, not contracts: anything code will depend on
  gets source-verified via `/learn-engine-api` before it is relied upon, and when the two
  disagree `/learn-engine-api` wins and this skill's notes get corrected. Prefer
  `Engine/Build/Build.version` on disk over any web claim about the installed version.
- Audit the code root, `Config/` and `Plugins/`, never a `src/` that does not exist — a
  zero-hit grep on a nonexistent path is a false all-clear, not a pass.
