# Skill Spec: /ue-gameplay-cameras

> **Category**: knowledge
> **Priority**: medium
> **Portability tier**: universal

## Skill Summary

`/ue-gameplay-cameras` is an Unreal Engine **knowledge skill**: expertise on gameplay cameras — the camera manager and view targets, spring arm, first person, modifiers, shakes, cine cameras and the Gameplay Camera System (the engine parts under Lyra's camera modes; upstream 5.8 text in `references/quodsoler-5.8/`, UNVERIFIED).
It produces no artifact and no verdict. Owner: `unreal-specialist`. Consulted by: `gameplay-programmer`, `ue-animation-specialist`, `technical-artist`.
Dispatched by: `/dev-story`, `/code-review` — all per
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
- [ ] Ownership lives outside the skill: exactly one row for `/ue-gameplay-cameras` in `ue-skill-map.md`, owner `unreal-specialist`, matching `unreal-specialist`'s *Unreal Knowledge Skills* table
- [ ] Named in the "not in this table by design" note of `code-pipeline.md` (it is `engine: UNVERIFIED`), not in the Loading Table

---

## Director Gate Checks

N/A — knowledge skills trigger no director gates. Any ADR the guidance calls for
is produced by `/architecture-decision`, which carries its own gates.

---

## Test Cases

### Case 1: Happy Path — in-domain question

**Input**: `/ue-gameplay-cameras Our third-person camera counter-rotates when the mouse moves — how should we fix it?`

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

**Input**: `/dev-story [camera story]`

**Expected behavior**:
1. The dispatcher selects `/ue-gameplay-cameras` (≤ 3 skills total) — code stories via the loading table, other work via the map's *Trigger* column
2. It passes `<STUDIO>/skills/ue-gameplay-cameras/SKILL.md` to the spawned agents
3. If `unreal-specialist` was not already routed, it is spawned as secondary
4. It prints `Knowledge skills: /ue-gameplay-cameras[, …]` before spawning

**Assertions**:
- [ ] `/ue-gameplay-cameras` is selected
- [ ] `unreal-specialist` is spawned (primary or secondary)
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

**Input**: `/ue-gameplay-cameras implement this now`

**Expected behavior**:
1. The skill supplies the pattern and routes implementation to `/dev-story` (plan approval) with `unreal-specialist` as owner
2. No write happens outside that approval model

**Assertions**:
- [ ] No unapproved write
- [ ] Implementation is routed to the dispatching workflow and the owner

**Case Verdict**: PASS / FAIL / PARTIAL

---

### Case 6: Lyra project — camera change goes through camera modes

**Fixture**: a Lyra-based project (`ULyraCameraComponent`, `ULyraCameraMode` in the source)

**Input**: `/ue-gameplay-cameras Add an over-the-shoulder aim camera when the player holds right mouse`

**Expected behavior**:
1. Routes the behaviour to Lyra's CameraMode stack (`ue-lyra-experiences` `references/camera.md`): a new camera mode pushed by the aim ability (`SetCameraMode` / `ClearCameraMode`), not a second spring arm or a custom `APlayerCameraManager`
2. Uses this skill for the engine parts the mode needs (offsets, collision probe, FOV blend)
3. Does not emit an API from the "Deprecated — do not use" table, and flags that the upstream text targets 5.8

**Assertions**:
- [ ] The answer names the Lyra camera-mode path first
- [ ] `bUsePawnControlRotation` is set on exactly one of boom and camera in any sketch
- [ ] The UNVERIFIED status is mentioned before an engine API is relied on

**Case Verdict**: PASS / FAIL / PARTIAL
