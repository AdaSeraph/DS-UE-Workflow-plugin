# /dev-story — Phase 4: Engine specialist and knowledge skills

> Part of `/dev-story`. `SKILL.md` names when to read this file (Phase 4, after the
> programmer agent is chosen from its table); the settings it resolved and the rules
> under its later headings still apply here.

### Engine specialist — always spawn as secondary for code stories

**Use the `specialists` line `resolve_config` printed at the top of the skill.**
`/setup-engine` writes the block, and it is the project's own answer to "which
specialist implements here" — resolved from the engine *and the language
balance*, which `engine.name` alone cannot tell you. Resolve in this order:

1. **`specialists.code`** — the language/code specialist, and the right secondary
   for an implementation story. This is the value that distinguishes a
   Blueprint-primary project (`ue-blueprint-specialist`) from a C++-primary one
   (`unreal-specialist`); `engine.name` is `Unreal` for both.
2. **`specialists.shader`** when the story touches shaders or materials, and
   **`specialists.ui`** when the story's Type is `UI` — in addition to, not
   instead of, `specialists.code`.
3. **The subsystem sub-specialist** from `<STUDIO>/docs/ue-skill-map.md` when the
   story's system falls in its domain — GAS/abilities/attributes →
   `ue-gas-specialist`; AnimBP/montage/Motion Matching → `ue-animation-specialist`;
   replication/sessions → `ue-replication-specialist` — in addition to
   `specialists.code`. Render work does not route to `unreal-specialist`'s
   sub-specialists: it goes to `technical-artist` as the primary (table above),
   which dispatches its own render sub-specialists — materials / toon shading →
   `ue-materials-specialist`; SceneViewExtension, RDG compute, GPU-driven →
   `ue-render-plugin-specialist`; stylized route, engine shading, GI / VSM /
   MegaLights → `ue-render-pipeline-specialist`; Niagara → `ue-niagara-specialist`;
   PCG / procedural content → `ue-pcg-specialist`. When a selected render skill's
   owner is one of these, spawn it as secondary only if `technical-artist` is not
   the primary — otherwise `technical-artist` dispatches it.
   Module / plugin / Build.cs work and third-party libraries →
   `ue-pipeline-plugin-specialist`; asset import, migration, redirectors and
   pipeline scripts → `ue-asset-pipeline-specialist` (both under
   `technical-director`, which signs off any new plugin, library or tool — spawn
   them as secondary like any other skill owner).
4. **`unreal-specialist`** — for architecture-level and broad engine concerns,
   and as the fallback when the `specialists` block is absent.
5. If `engine.name` is also absent or empty, read the Primary line of the
   `## Engine Specialists` section of `<STUDIO>/docs/technical-preferences.md`.

**A value of `null` (or `unset` on the `specialists` line) means UNSET — treat that key as absent and fall through to
the generic specialist. Never spawn it as an agent name.** The config reader
returns the four-character string `"null"`, which is not empty and therefore
reads as configured; `null`, empty and missing are the same state here. (This is
the same caveat `/code-review` Phase 2 carries, for the same reason.)

Spawn the resolved specialist alongside the primary agent when the story involves
engine-specific APIs, patterns, or the ADR has HIGH engine risk.

The full roster, for reference when no `specialists` block exists:

| Engine | Specialist agents available |
|--------|----------------------------|
| Unreal Engine | `unreal-specialist`, `ue-gas-specialist`, `ue-blueprint-specialist`, `ue-umg-specialist`, `ue-replication-specialist`, `ue-animation-specialist`; render, under `technical-artist`: `ue-materials-specialist`, `ue-render-plugin-specialist`, `ue-render-pipeline-specialist`, `ue-niagara-specialist`, `ue-pcg-specialist`; pipeline, under `technical-director`: `ue-asset-pipeline-specialist`, `ue-pipeline-plugin-specialist` |

> **Do not pick the code specialist from this table when `specialists` is set.**
> The table lists what *exists*; the block records what this project *chose*.
> Reading the table instead of the block is how a Blueprint-primary project ends
> up implemented by a C++-only specialist.

### Unreal knowledge skills — brief the agents with the matching `/ue-*` skills

Two tables, two questions — read one row of each, never the whole file:

- **Which skills does this story need?** Match the story's domains (system name,
  Type, ADR) against the **Domain → Skill Loading Table** in
  `<STUDIO>/docs/code-pipeline.md`. Select the skills that apply — usually 1–2,
  **never more than 3**. Skills marked `engine: UNVERIFIED` are not in that
  table by design; do not add them here.
- **Lyra, then Lyra + GAS.** The code architecture is always Lyra. Rows list the ★
  Lyra skill first — take it first; a ☆ skill (GAS the Lyra way) comes after it. A
  ⊘ skill (`ue-action-system`, `ue-cpp-shooter-framework`) is reference only: select
  it only to port one technique into the Lyra pattern, and say so in the pre-spawn
  note (`Knowledge skills: /ue-lyra-inventory-equipment, /ue-cpp-shooter-framework
  (⊘ recoil math only)`). There is no opt-out — a plan that builds outside the Lyra
  architecture is returned at plan approval (`code-pipeline.md` § Lyra baseline).
- **Who owns each selected skill?** Look the skill up in
  `<STUDIO>/docs/ue-skill-map.md` (owner + consumers).

For each selected skill:

- pass its path (`<STUDIO>/skills/<skill>/SKILL.md`) to every spawned agent,
  with the instruction *"Read this skill before proposing an implementation;
  follow its patterns unless the ADR overrides them"*;
- if its owner is not already being spawned (e.g. the story touches GAS but only
  `gameplay-programmer` was routed), spawn the owner as secondary — owners
  verify and consult, the primary programmer implements.

Say which skills were selected in the one-line pre-spawn note
(`Knowledge skills: /ue-gameplay-abilities, /ue-lyra-input`), and say
`Knowledge skills: none matched` when none did — a silent omission and a
deliberate one must not look the same. A domain the loading table does not
cover is a **skill-library gap**: say so in the same line
(`Knowledge skills: none matched — gap: <domain>`) and carry it into the plan's
§5 (Phase 4.5, `plan-approval.md` step 2.5). A skill's facts are pinned to the version it states;
when that differs from `<STUDIO>/engine-reference/unreal/VERSION.md`, the engine
reference wins for API signatures.

**When engine risk is HIGH** (from the ADR or VERSION.md): always spawn the engine
specialist, even for non-engine-facing stories. High risk means the ADR records
assumptions about post-cutoff engine APIs that need expert verification.

> **Read the risk, do not trust the story card alone.** If the story's `Risk`
> field is absent, or says `NOT ASSESSED`, **or disagrees with
> `<STUDIO>/engine-reference/unreal/VERSION.md`, the VERSION.md rating wins** and an
> unknown counts as HIGH. At `minimal` there is no ADR, so VERSION.md is the only
> source; a story card carrying an improvised `MEDIUM` against a VERSION.md
> rating of HIGH would skip this spawn without saying so. `/create-stories` now derives the field
> from the same file, so the two should agree; this check is what catches it when
> they do not.

**Routing rule of thumb**: primary programmer agents *implement*;
`unreal-specialist` and the `ue-*-specialist`s *verify and consult* (Source
Verification Protocol). Render-pipeline stories (materials, custom passes, compute, engine shading) are
implemented by `technical-artist`, not a programmer — see `<STUDIO>/docs/code-pipeline.md` § Roles.
