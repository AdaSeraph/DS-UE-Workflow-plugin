# Skill Test Spec: /studio-doctor

## Skill Summary

`/studio-doctor` is the repo-wide health check for the agent layer itself: skill
directory structure, foreign-convention regressions, dead paths (differenced
against a baseline), format and portability compliance, the engine pin (derived
from `project.yaml` / `VERSION.md`), hook wiring, registration drift, and
knowledge-skill **routing** (map ↔ agent tables ↔ code-pipeline loading table).
It runs `doctor.sh`, reports PASS/WARN/FAIL per section, and exits non-zero when a
FAIL is present. It diagnoses; it does not rewrite the library.

---

## Static Assertions (Structural)

Verified automatically by `/skill-test static` — no fixture needed.

- [ ] Has required frontmatter fields: `name`, `description`, `argument-hint`, `user-invocable`, `allowed-tools`, `portability`
- [ ] `argument-hint` lists every section `doctor.sh` implements, including `routing`
- [ ] Documents each section and why it exists
- [ ] The engine section derives the pin — no literal version in `doctor.sh`
- [ ] Has `## Activation` and `## Verification Checklist` sections

---

## Director Gate Checks

None. This is a studio-tooling skill; it triggers no director gates.

---

## Test Cases

### Case 1: Healthy tree

**Fixture**: the repository as shipped

**Input**: `/studio-doctor`

**Expected behavior**:
1. Runs every section
2. Reports 0 FAIL

**Assertions**:
- [ ] Summary line printed with counts
- [ ] Exit status 0

**Case Verdict**: PASS / FAIL / PARTIAL

---

### Case 2: Unrouted knowledge skill

**Fixture**: a new `ue-*` skill with no row in `ue-skill-map.md`

**Input**: `/studio-doctor routing`

**Expected behavior**:
1. The routing section names the skill as FAIL

**Assertions**:
- [ ] The skill name appears in the output
- [ ] Exit status non-zero

**Case Verdict**: PASS / FAIL / PARTIAL

---

### Case 3: UNVERIFIED skill in the loading table

**Fixture**: an `engine: UNVERIFIED` skill added to a `code-pipeline.md` table row

**Input**: `/studio-doctor routing`

**Expected behavior**:
1. FAIL naming the skill

**Assertions**:
- [ ] The rule it breaks is cited

**Case Verdict**: PASS / FAIL / PARTIAL

---

### Case 4: No engine pin

**Fixture**: neither `project.yaml` `engine.version` nor a `VERSION.md` Engine Version row

**Input**: `/studio-doctor engine`

**Expected behavior**:
1. Warns that the comparison could not be made — never reports a match

**Assertions**:
- [ ] Output says the check could not compare
- [ ] No PASS for the version comparison

**Case Verdict**: PASS / FAIL / PARTIAL

---

### Case 5: Nested skill directory

**Fixture**: a `SKILL.md` one level too deep

**Input**: `/studio-doctor structure`

**Expected behavior**:
1. FAIL naming the path and the fix

**Assertions**:
- [ ] The invisible skill is named

**Case Verdict**: PASS / FAIL / PARTIAL

---

## Protocol Compliance

- [ ] Diagnoses, never silently rewrites the library
- [ ] A check that could not run says so
- [ ] Derived sets, not hand-kept lists

---

## Coverage Notes

- Written from the skill as merged from the originating studio framework; the
  cases describe current behaviour. Correct the skill first if it misbehaves,
  then this spec.
