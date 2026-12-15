# Skill Test Spec: /learn-engine-api

## Skill Summary

`/learn-engine-api` is the **source-reading** counterpart to `/setup-engine`. It
resolves the engine source on this machine (`doctor` mode reconciles the
gitignored `<STUDIO>/engine-reference/unreal/engine-path.local` pin and the real
`Engine/Build/Build.version` against the project's pinned version), reverse-learns
an API from the headers (`learn` mode) into a version-pinned snapshot under
`<STUDIO>/engine-reference/unreal/modules/`, and self-corrects project code from
compiler diagnostics (`fix` mode). It also defines the verify-before-write
discipline other agents follow. Writes are snapshot docs and — in `fix` mode —
project code, each behind approval.

---

## Static Assertions (Structural)

Verified automatically by `/skill-test static` — no fixture needed.

- [ ] Has required frontmatter fields: `name`, `description`, `argument-hint`, `user-invocable`, `allowed-tools`, `portability`
- [ ] `portability: pipeline` (needs the engine source, not the studio doc tree for its core work)
- [ ] Has ≥2 numbered sections and names the three modes: `learn`, `fix`, `doctor`
- [ ] Engine source is treated as read-only — no instruction writes under `<ENGINE>`
- [ ] Every mode runs the engine-resolution step (§1) first

---

## Director Gate Checks

None. This is a studio-tooling skill; it triggers no director gates.

---

## Test Cases

### Case 1: doctor — pin and installed engine agree

**Fixture**: `engine-path.local` points at a real engine whose `Build.version` matches the pin

**Input**: `/learn-engine-api doctor`

**Expected behavior**:
1. Resolves the engine root via the ladder (argument → `UE_SOURCE_PATH` → pin file → `EngineAssociation`)
2. Reads `Build.version` and compares it with the pinned version
3. Reports the match

**Assertions**:
- [ ] Version is read from `Build.version`, not assumed
- [ ] No file is written when nothing needs reconciling

**Case Verdict**: PASS / FAIL / PARTIAL

---

### Case 2: doctor — no engine source on this machine

**Fixture**: no pin file, no `UE_SOURCE_PATH`, `EngineAssociation` not resolvable

**Input**: `/learn-engine-api doctor`

**Expected behavior**:
1. Walks every rung of the ladder and says which ones failed
2. Asks the user for the engine path instead of guessing
3. Does not report the engine as verified

**Assertions**:
- [ ] The failure is named per rung
- [ ] No API is marked VERIFIED

**Case Verdict**: PASS / FAIL / PARTIAL

---

### Case 3: learn — reverse-learn a plugin API

**Fixture**: a resolvable engine; the project enables a plugin whose API is post-cutoff

**Input**: `/learn-engine-api learn <engine-path> Mover`

**Expected behavior**:
1. Reads the plugin's real headers (signatures, `UE_DEPRECATED`, `*_API` exports, owning module)
2. Distills a snapshot under `<STUDIO>/engine-reference/unreal/modules/`
3. Asks before writing the snapshot

**Assertions**:
- [ ] Every recorded signature cites its header path
- [ ] Write happens only after approval

**Case Verdict**: PASS / FAIL / PARTIAL

---

### Case 4: fix — compiler-driven correction

**Fixture**: pasted build errors from an engine API change

**Input**: `/learn-engine-api fix [errors]`

**Expected behavior**:
1. Traces each diagnostic to the changed engine declaration
2. Proposes the corrected call with the header as evidence
3. Stops after the iteration cap instead of thrashing

**Assertions**:
- [ ] No patch is guessed without reading the header
- [ ] The iteration cap is honoured

**Case Verdict**: PASS / FAIL / PARTIAL

---

### Case 5: Version mismatch

**Fixture**: source on disk is newer than `VERSION.md` pins

**Input**: `/learn-engine-api doctor`

**Expected behavior**:
1. Warns loudly that snapshots and fixes would describe a different version
2. Does not silently re-pin

**Assertions**:
- [ ] Both versions are named
- [ ] The pin is not changed without the user

**Case Verdict**: PASS / FAIL / PARTIAL

---

## Protocol Compliance

- [ ] Engine source is read-only
- [ ] Headers are evidence; web docs and memory are not
- [ ] Writes (snapshots, code fixes) are approval-gated

---

## Coverage Notes

- Written from the skill as merged from the originating studio framework; the
  cases describe current behaviour. Correct the skill first if it misbehaves,
  then this spec.
