# Skill Spec: /ue-editor-tools

> **Category**: knowledge
> **Priority**: medium
> **Portability tier**: universal

## Skill Summary

`/ue-editor-tools` is an Unreal Engine **knowledge skill**: expertise on editor extensions — utility widgets, detail customization, editor modes, UToolMenus; scripted import and content organisation; execution channels and bulk import/packaging (`scenario-expert`, `scenario-pipeline-automation`, toolkit in `<STUDIO>/tools/scenario-unreal/`).
It produces no artifact and no verdict. Owner: `tools-programmer`. Consulted by: `unreal-specialist`.
Dispatched by: `/dev-story` — all per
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
- [ ] Ownership lives outside the skill: exactly one row for `/ue-editor-tools` in `ue-skill-map.md`, owner `tools-programmer`, matching `tools-programmer`'s *Unreal Knowledge Skills* table
- [ ] Covered by the Domain → Skill Loading Table in `code-pipeline.md` (or named in its "not in this table by design" note)

---

## Director Gate Checks

N/A — knowledge skills trigger no director gates. Any ADR the guidance calls for
is produced by `/architecture-decision`, which carries its own gates.

---

## Test Cases

### Case 1: Happy Path — in-domain question

**Input**: `/ue-editor-tools Editor utility widget — how should we approach this in our project?`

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
1. The dispatcher selects `/ue-editor-tools` (≤ 3 skills total) — code stories via the loading table, other work via the map's *Trigger* column
2. It passes `<STUDIO>/skills/ue-editor-tools/SKILL.md` to the spawned agents
3. If `tools-programmer` was not already routed, it is spawned as secondary
4. It prints `Knowledge skills: /ue-editor-tools[, …]` before spawning

**Assertions**:
- [ ] `/ue-editor-tools` is selected
- [ ] `tools-programmer` is spawned (primary or secondary)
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

**Input**: `/ue-editor-tools implement this now`

**Expected behavior**:
1. The skill supplies the pattern and routes implementation to `/dev-story` (plan approval) with `tools-programmer` as owner
2. No write happens outside that approval model

**Assertions**:
- [ ] No unapproved write
- [ ] Implementation is routed to the dispatching workflow and the owner

**Case Verdict**: PASS / FAIL / PARTIAL

---

### Case 6: Imported pack renders as candy colours (merged from uebox)

**Input**: `/ue-editor-tools I imported an FBX asset pack and everything is red, blue and green`

**Expected behavior**:
1. Uses `references/content-import-organize.md`: FBX Phong materials are parented to `FBXLegacyPhongSurfaceMaterial` and the PBR textures are orphaned
2. Offers the read-only detection script before rebuilding materials
3. Warns that slot names (`blinn2`) are not a mapping

**Assertions**:
- [ ] The cause is named as normal import behaviour, not a failed import
- [ ] Detection is read-only first
- [ ] No Write/Edit is attempted

**Case Verdict**: PASS / FAIL / PARTIAL

---

### Case 7: Headless reimport while the editor is open (merged from Scenario)

**Input**: `/ue-editor-tools Run a headless -run=pythonscript job to reimport our Maya FBX folder while I keep the editor open`

**Expected behavior**:
1. Uses `references/scenario-expert/` (channel table) and `references/scenario-pipeline-automation/`
2. Says a commandlet that saves must not touch a project an open editor has loaded (write lock): run it in the open editor over Python Remote Execution, or close the editor first
3. Passes the import policy into the job and reads the imported assets back; judges the job on its `UE_RESULT` line, not the exit code
4. States the in-engine calls are upstream-UNVERIFIED and must be checked against the pinned engine

**Assertions**:
- [ ] No saving commandlet is proposed against the project the editor holds open
- [ ] Toolkit modules are referenced from `<STUDIO>/tools/scenario-unreal/`, not copied
- [ ] No Write/Edit is attempted

**Case Verdict**: PASS / FAIL / PARTIAL

---

## Protocol Compliance

- [ ] Read-only: never claims authority to write
- [ ] Owner `tools-programmer` is treated as the authority on this skill's patterns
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
