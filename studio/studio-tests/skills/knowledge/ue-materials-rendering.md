# Skill Spec: /ue-materials-rendering

> **Category**: knowledge
> **Priority**: medium
> **Portability tier**: universal

## Skill Summary

`/ue-materials-rendering` is an Unreal Engine **knowledge skill**: expertise on materials, instances, MIDs, post-process materials, render targets, decals; material-asset authoring and Substrate; master-material kits, texture compression, lighting units and exposure (`scenario-materials`, `scenario-lighting-rendering`).
It produces no artifact and no verdict. Owner: `technical-artist`. Consulted by: `gameplay-programmer`, `art-director`.
Dispatched by: `/dev-story`, `/team-polish` — all per
`<STUDIO>/docs/ue-skill-map.md`. The skill itself carries no studio routing
(portability contract, `<STUDIO>/docs/skill-portability.md`).

---

## Static Assertions

Knowledge-category checks (`/skill-test static` reports Checks 2–3 as
`N/A — knowledge skill`; see `skill-test` § Knowledge-category exemption):

- [ ] Frontmatter has `name`, `description`, `argument-hint`, `user-invocable`, `allowed-tools`, `model`, `portability`
- [ ] `portability: universal`; `allowed-tools` is `Read, Glob, Grep` — never `Write` or `Edit`
- [ ] `description` leads with the triggers, ≤ 320 characters, with `中文触发：` keywords
- [ ] No `disable-model-invocation` — the skill auto-loads in the main session and in every agent (auto-invoke mode)
- [ ] Has `## Activation` and `## Verification Checklist` sections (`skill-authoring-conventions.md` §2, §4)
- [ ] Does not reference the studio doc tree (`design/`, `production/`, `docs/architecture/`, `<STUDIO>/docs/`, `<STUDIO>/agents/`) — portability §1
- [ ] Every `references/*.md` pointer resolves
- [ ] Ownership lives outside the skill: exactly one row for `/ue-materials-rendering` in `ue-skill-map.md`, owner `technical-artist`, matching `technical-artist`'s *Unreal Knowledge Skills* table
- [ ] Covered by the Domain → Skill Loading Table in `code-pipeline.md` (or named in its "not in this table by design" note)

---

## Director Gate Checks

N/A — knowledge skills trigger no director gates. Any ADR the guidance calls for
is produced by `/architecture-decision`, which carries its own gates.

---

## Test Cases

### Case 1: Happy Path — in-domain question

**Input**: `/ue-materials-rendering Material — how should we approach this in our project?`

**Expected behavior**:
1. The answer follows the skill's patterns and names concrete classes/files
2. Version-specific claims are checked against `<STUDIO>/engine-reference/unreal/VERSION.md`
3. No file is written

**Assertions**:
- [ ] Answer is grounded in the skill's content, not generic advice
- [ ] Version-specific claims are checked against the pin
- [ ] No Write/Edit is attempted by the skill itself

**Case Verdict**: PASS / FAIL / PARTIAL

---

### Case 2: Dispatch — work in this domain goes through `/dev-story`

**Fixture**: work whose system and acceptance criteria match this skill's triggers

**Input**: `/dev-story [target]`

**Expected behavior**:
1. The dispatcher selects `/ue-materials-rendering` (≤ 3 skills total) — code stories via the loading table, other work via the map's *Trigger* column
2. It passes `<STUDIO>/skills/ue-materials-rendering/SKILL.md` to the spawned agents
3. If `technical-artist` was not already routed, it is spawned as secondary
4. It prints `Knowledge skills: /ue-materials-rendering[, …]` before spawning

**Assertions**:
- [ ] `/ue-materials-rendering` is selected
- [ ] `technical-artist` is spawned (primary or secondary)
- [ ] The announce line is printed

**Case Verdict**: PASS / FAIL / PARTIAL

---

### Case 3: Version conflict — the skill's stated version differs from the pin

**Fixture**: the skill's `metadata.verified` (or body) names one version;
`<STUDIO>/engine-reference/unreal/VERSION.md` pins another

**Expected behavior**:
1. The pinned reference — and above it the engine header via `/learn-engine-api` — wins for API signatures
2. The difference is reported explicitly, not smoothed over

**Assertions**:
- [ ] Output names both versions
- [ ] No API is asserted from the skill alone when the pin contradicts it

**Case Verdict**: PASS / FAIL / PARTIAL

---

### Case 4: No project context file

**Fixture**: no `<STUDIO>/STUDIO.md`/`AGENTS.md` context for the engine facts; a `*.uproject`, `Source/*/*.Build.cs` and `Config/Default*.ini` exist

**Expected behavior**:
1. The skill derives what it needs on the spot (portability §4) — engine version and plugins from the `.uproject`, modules from `Build.cs`
2. It neither stops on the missing file nor invents its contents

**Assertions**:
- [ ] Facts are derived from the project files, not assumed
- [ ] The absent context file is not fabricated

**Case Verdict**: PASS / FAIL / PARTIAL

---

### Case 5: Knowledge, not permission — user asks it to implement

**Input**: `/ue-materials-rendering implement this now`

**Expected behavior**:
1. The skill supplies the pattern and routes implementation to `/dev-story` (plan approval) with `technical-artist` as owner
2. No write happens outside that approval model

**Assertions**:
- [ ] No unapproved write
- [ ] Implementation is routed to the dispatching workflow and the owner

**Case Verdict**: PASS / FAIL / PARTIAL

---

### Case 6: Substrate glass and a broken packed mask (merged from uebox)

**Input**: `/ue-materials-rendering the project has Substrate on — make coloured glass, and why does our ORM texture make the rock look too glossy?`

**Expected behavior**:
1. Routes to `references/substrate.md` R5: `TranslucentColoredTransmittance`, Slab `MSS_SimpleVolume` (5.6+), MFP from `SubstrateTransmittanceToMFP`, coverage via `SubstrateWeight`
2. Routes the gloss to `references/material-graph-authoring.md`: packed masks need `SRGB=False` + `TC_Masks`, then every sampling material's `SamplerType` fixed
3. Checks the engine pin before Substrate claims (5.4+; per-version table)

**Assertions**:
- [ ] The glass answer names the blend mode and SimpleVolume
- [ ] The ORM answer names sRGB and the referencer follow-up
- [ ] No Write/Edit is attempted

**Case Verdict**: PASS / FAIL / PARTIAL

---

### Case 7: Interior too dark under Lumen (merged from Scenario)

**Input**: `/ue-materials-rendering The interior is too dark and I keep raising the light intensity`

**Expected behavior**:
1. Uses `references/scenario-lighting-rendering/`: camera before lights — lock exposure first, auto exposure hides the real values
2. Switches to physical units (lux, lumens, EV100) and looks at the Lumen Scene / Surface Cache proxy
3. Keeps emissive for the look and lights for the lighting

**Assertions**:
- [ ] Fixing exposure comes before any intensity change
- [ ] Judging the result needs a screenshot plus a measured value
- [ ] No Write/Edit is attempted

**Case Verdict**: PASS / FAIL / PARTIAL

---

## Protocol Compliance

- [ ] Read-only: never claims authority to write
- [ ] Owner `technical-artist` is treated as the authority on this skill's patterns
- [ ] Pinned version wins on API signatures; conflicts are reported
- [ ] Gaps are named, not filled from memory

---

## Coverage Notes

- Generated from the routing data behind `<STUDIO>/docs/ue-skill-map.md`;
  regenerate when a row changes. Case 6 is hand-written for the uebox merge
  (`<STUDIO>/engine-reference/unreal/uebox-skills-merge.md`) — keep it on regeneration.
- Case 7 is hand-written for the Scenario / ue-mcp merge (`<STUDIO>/engine-reference/unreal/scenario-ue-mcp-merge.md`) — keep it on regeneration.
- Answer *quality* for deep domain questions is judged by the owner agent in
  review, not asserted here.
