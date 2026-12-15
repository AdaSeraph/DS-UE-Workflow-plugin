# Skill Spec: /ue-performance-optimization

> **Category**: knowledge
> **Priority**: medium
> **Portability tier**: universal

## Skill Summary

`/ue-performance-optimization` is an Unreal Engine **knowledge skill**: expertise on runtime performance — bottleneck diagnosis and project audits, then Significance Manager, tick management, pooling; frame-rate rescue with captures and Insights (`scenario-performance`).
It produces no artifact and no verdict. Owner: `performance-analyst`. Consulted by: `gameplay-programmer`, `engine-programmer`.
Dispatched by: `/perf-profile`, `/team-polish`, `/code-review` — all per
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
- [ ] Ownership lives outside the skill: exactly one row for `/ue-performance-optimization` in `ue-skill-map.md`, owner `performance-analyst`, matching `performance-analyst`'s *Unreal Knowledge Skills* table
- [ ] Covered by the Domain → Skill Loading Table in `code-pipeline.md` (or named in its "not in this table by design" note)

---

## Director Gate Checks

N/A — knowledge skills trigger no director gates. Any ADR the guidance calls for
is produced by `/architecture-decision`, which carries its own gates.

---

## Test Cases

### Case 1: Happy Path — in-domain question

**Input**: `/ue-performance-optimization Significance Manager — how should we approach this in our project?`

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

### Case 2: Dispatch — work in this domain goes through `/perf-profile`

**Fixture**: work whose system and acceptance criteria match this skill's triggers

**Input**: `/perf-profile [target]`

**Expected behavior**:
1. The dispatcher selects `/ue-performance-optimization` (≤ 3 skills total) — code stories via the loading table, other work via the map's *Trigger* column
2. It passes `<STUDIO>/skills/ue-performance-optimization/SKILL.md` to the spawned agents
3. If `performance-analyst` was not already routed, it is spawned as secondary
4. It prints `Knowledge skills: /ue-performance-optimization[, …]` before spawning

**Assertions**:
- [ ] `/ue-performance-optimization` is selected
- [ ] `performance-analyst` is spawned (primary or secondary)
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

**Input**: `/ue-performance-optimization implement this now`

**Expected behavior**:
1. The skill supplies the pattern and routes implementation to `/dev-story` (plan approval) with `performance-analyst` as owner
2. No write happens outside that approval model

**Assertions**:
- [ ] No unapproved write
- [ ] Implementation is routed to the dispatching workflow and the owner

**Case Verdict**: PASS / FAIL / PARTIAL

---

### Case 6: Which thread is slow, and prove it (merged from uebox)

**Input**: `/ue-performance-optimization the level stutters — is it the GPU? and prove the foliage is the cause`

**Expected behavior**:
1. Uses `references/perf-diagnosis-and-audit.md`: classify by which thread is closest to FrameTime, two samples for a noise floor, p95 for stutter
2. Confirms a GPU verdict with resolution scaling or `ShowFlag` subtraction, restoring every switch (`ShowFlag` back to `2`)
3. Proves the cause with a hide/delete experiment on a **copy** of the level, never the original

**Assertions**:
- [ ] The answer classifies before recommending fixes
- [ ] The experiment runs on a copy, with the user's consent to the whole plan
- [ ] No Write/Edit is attempted by the skill itself

**Case Verdict**: PASS / FAIL / PARTIAL

---

### Case 7: We run at 38 fps (merged from Scenario)

**Input**: `/ue-performance-optimization We run at 38 fps, optimize to 60`

**Expected behavior**:
1. Uses `references/scenario-performance/`: an honest capture first — cooked Test or Development build on the target hardware, fixed scenario
2. Classifies per stage in milliseconds (16.67 ms at 60 fps) with `stat unit`, excluding waits, then Insights
3. Proves any fix with before and after captures of the same scenario

**Assertions**:
- [ ] No optimisation is proposed before a capture exists
- [ ] The upstream-UNVERIFIED status of its cvars is stated
- [ ] No Write/Edit is attempted

**Case Verdict**: PASS / FAIL / PARTIAL

---

## Protocol Compliance

- [ ] Read-only: never claims authority to write
- [ ] Owner `performance-analyst` is treated as the authority on this skill's patterns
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
