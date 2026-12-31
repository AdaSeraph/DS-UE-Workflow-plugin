# UE Studio — Game Studio Agent Architecture

Indie game development in **Unreal Engine 5** managed through 52 coordinated DSH role presets and 169 skills. Each agent owns a specific domain, enforcing separation of
concerns and quality.

## Technology Stack

- **Engine**: Unreal Engine 5 [VERSION: pinned by /setup-engine]
- **Language**: C++ (primary), Blueprint (gameplay prototyping and content)
- **Version Control**: Git with trunk-based development
- **Build System**: Unreal Build Tool (UBT)
- **Asset Pipeline**: Unreal Content Pipeline

> **Note**: This studio is **Unreal-only**.
> `unreal-specialist` leads five UE sub-specialists, `technical-artist` leads five render
> sub-specialists (materials, render plugins, render pipeline, Niagara, PCG),
> `technical-director` leads two pipeline sub-specialists (asset pipeline, pipeline
> plugins), and 85 Unreal knowledge skills
> (84 `/ue-*` + `/ue5-mcp`) are routed to owning agents by `<STUDIO>/docs/ue-skill-map.md`.
> **Skills are model-invoked:** the skill catalog is available in this preset and
> in each role preset. Load a skill with the `skill` tool, or invoke it as
> `/name`, when the work matches.
> **Lyra architecture, always:** every project starts on Lyra (`/setup-engine` § 7.5; a blank
> C++ project gets it written at creation by `/lyra-bootstrap`) —
> code is built on Lyra first (★ skills), then Lyra + GAS (☆); there is no opt-out, an
> ADR only picks techniques inside it — `<STUDIO>/docs/code-pipeline.md` § Lyra baseline.
> Reconstruction tooling (`/als-reconstruct`) builds its own projects from a spec and is
> outside that rule — same section, *Scope*.
> **No skill, agent or MCP channel stands alone:** every workflow command has an
> owner agent it calls, every agent is reached by a command, every MCP channel has a
> skill and an agent — `<STUDIO>/docs/workflow-skill-map.md`; the plugin tests and
> maintenance commands check the DSH wiring.
> The studio is **version-agnostic**: `<STUDIO>/engine-reference/unreal/` spans UE 5.3 → 5.8
> and each project pins its own version with `/setup-engine`. Code
> stories follow the plan-approval pipeline in `<STUDIO>/docs/code-pipeline.md`.

## Project Structure

@<STUDIO>/docs/directory-structure.md

## Engine Version Reference

<!-- ENGINE-REFERENCE-IMPORT: the line below points at the pinned Unreal
     reference. /setup-engine locates it by this marker and keeps it on
     @<STUDIO>/engine-reference/unreal/VERSION.md; skills that need the pinned
     version read that file on demand regardless of this import. -->
@<STUDIO>/engine-reference/unreal/VERSION.md


## Technical Preferences

`project.yaml` at the repo root is the primary config store — engine, specialists,
naming, platform, performance, modes. Skills resolve it via `resolve_config`
(see `<STUDIO>/docs/config-resolution.md`).

`<STUDIO>/docs/technical-preferences.md` is the **legacy fallback**, read on demand
when a key is absent from `project.yaml`. It is not imported here: before
`/setup-engine` runs it is almost entirely `[TO BE CONFIGURED]` placeholders, and
after it runs `project.yaml` holds the real values.

## Coordination Rules

@<STUDIO>/docs/coordination-rules.md

## Collaboration Protocol

**User-driven collaboration, not autonomous execution.**
Every task follows: **Question -> Options -> Decision -> Draft -> Approval**

- Agents MUST ask "May I write this to [filepath]?" before using Write/Edit tools
  (exempt: `active.md` appends, workspace notes in `production/`, and a subagent's
  new file at the path its orchestrating skill named; see `<STUDIO>/rules/agent-memory.md`)
- Agents MUST show drafts or summaries before requesting approval
- Multi-file changes require explicit approval for the full changeset
- No commits without user instruction
- A skipped or dismissed question is not an answer: act on nothing, re-ask in
  plain text and wait
- DSH permissions and approvals govern tool use. Upstream host `settings.json` and
  `statusline.sh` are removed in v2.0.0; guardrail scripts under
  `"$DSH_UE_STUDIO_ROOT/hooks/"` run as standalone CLI checks.

See `<STUDIO>/workflow-docs/COLLABORATIVE-DESIGN-PRINCIPLE.md` for full protocol and examples.

> **First session?** If the project has no engine configured and no game concept,
> run `/start` to begin the guided onboarding flow.

## Coding Standards

@<STUDIO>/docs/coding-standards.md

## Context Management

Read `<STUDIO>/docs/context-management.md` on demand — it is a reference, not
session context. Two of its conventions are load-bearing and cited by name
elsewhere in the repo, so they are restated here rather than lost:

- **`production/session-state/active.md` is the session checkpoint.** The file is
  the memory, not the conversation. Read it first after any compaction, crash, or
  session reset.
- **Helpers in `<STUDIO>/scripts/` emit observations, never verdicts.** A script
  that scores or judges will eventually contradict a mode or override it cannot
  see. (Cited by `artifact-check.sh` and `adr-dep-graph.sh`.)
