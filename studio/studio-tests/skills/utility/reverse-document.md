# Skill Test Spec: /reverse-document

## Skill Summary

`/reverse-document <type> <path>` works backwards from existing implementation to
a document. `type` is `design` (a GDD, written to `design/gdd/[system-name].md`),
`architecture` (an ADR, written to `docs/architecture/[decision-name].md`) or
`concept` (a concept doc from a prototype). It reads the code, runs a
sufficiency check (stopping when there is too little implementation to infer
from), presents its findings with the questions code cannot answer, drafts the
document, and asks "May I write this to [output path]?".

The `design` output scales with the resolved workflow tier: an 8-section GDD at
`full`, a 5-section GDD at `standard`, a one-page brief at `minimal` (the whole-game `design/game-brief.md` when the path
is the code root, `design/[system-name]-brief.md` for one system).
`architecture` and `concept` outputs are tier-independent. Intent the user did
not confirm is carried into the document marked `INTENT UNKNOWN — inferred from
implementation, not confirmed`, and every document carries a
"Reverse-documented from implementation" provenance banner. No director gates
apply. Verdicts: COMPLETE (document written after approval) or BLOCKED (user
declined the write).

---

## Static Assertions (Structural)

Verified automatically by `/skill-test static` — no fixture needed.

- [ ] Has required frontmatter fields: `name`, `description`, `argument-hint`, `user-invocable`, `allowed-tools`
- [ ] Has ≥2 phase headings
- [ ] Contains verdict keywords: COMPLETE, PARTIAL
- [ ] Contains "May I write" collaborative protocol language before writing the doc
- [ ] Has a next-step handoff (e.g., `/design-review` to validate the generated doc)

---

## Director Gate Checks

None. `/reverse-document` is a documentation utility. No director gates apply.

---

## Fixture Defaults

Every case's `project.yaml` sets `modes.rigor: minimal` and
`modes.automation: collaborative`, with no `project.local.yaml`, unless its own
Fixture says otherwise. Rules: `<STUDIO>/studio-tests/AGENTS.md` §
Fixture defaults.

---

## Test Cases

### Case 1: Well-Structured Source — Accurate design doc skeleton produced

**Fixture:**
- `Source/Game/Private/Gameplay/HealthSystem.cpp` exists with:
  - `UPROPERTY(EditAnywhere) int32 MaxHealth = 100;`
  - `void TakeDamage(int32 Amount)` with clamping logic
  - `DECLARE_DYNAMIC_MULTICAST_DELEGATE_OneParam(FOnHealthChanged, int32, NewValue)`
  - Docstrings on all public methods

**Input:** `/reverse-document Source/Game/Private/Gameplay/HealthSystem.cpp`

**Expected behavior:**
1. Skill reads the source file and identifies the health system
2. Skill infers design intent: max health, take_damage behavior, health signal
3. Skill produces GDD skeleton for health system with 8 required sections:
   Overview, Player Fantasy, Detailed Rules, Formulas, Edge Cases, Dependencies,
   Tuning Knobs, Acceptance Criteria
4. Formulas section includes the inferred clamping formula
5. Tuning Knobs notes `max_health = 100` as a configurable value
6. Skill asks "May I write to `design/gdd/health-system.md`?"
7. File written; verdict is COMPLETE

**Assertions:**
- [ ] All 8 required GDD sections are present in the output
- [ ] `max_health = 100` appears as a Tuning Knob
- [ ] Clamping formula is captured in the Formulas section
- [ ] "May I write" is asked with the inferred path
- [ ] Verdict is COMPLETE

---

### Case 2: Ambiguous Source — Magic Numbers, PARTIAL Verdict

**Fixture:**
- `Source/Game/Private/Gameplay/EnemyAi.cpp` exists with:
  - Inline magic numbers: `if (Distance < 150.f)`, `Speed = 3.5f;`
  - No comments or docstrings
  - Complex state machine logic that is not self-explanatory

**Input:** `/reverse-document Source/Game/Private/Gameplay/EnemyAi.cpp`

**Expected behavior:**
1. Skill reads the file and detects magic numbers with no context
2. Skill produces a GDD skeleton with notes: "AMBIGUOUS VALUE: 150 (unknown units —
   is this pixels, world units, or tiles?)"
3. Skill marks the Formulas and Tuning Knobs sections as requiring human review
4. Skill asks "May I write to `design/gdd/enemy-ai.md`?" with PARTIAL advisory
5. File written with PARTIAL markers; verdict is PARTIAL

**Assertions:**
- [ ] AMBIGUOUS VALUE annotations appear for magic numbers
- [ ] Sections needing human review are marked explicitly
- [ ] Verdict is PARTIAL (not COMPLETE)
- [ ] File is still written — PARTIAL is not a blocking failure

---

### Case 3: Multiple Interdependent Files — Cross-System Overview Produced

**Fixture:**
- User provides 2 source files: `CombatSystem.cpp` and `DamageResolver.cpp`
- The files reference each other (combat calls damage_resolver)

**Input:** `/reverse-document Source/Game/Private/Gameplay/CombatSystem.cpp Source/Game/Private/Gameplay/DamageResolver.cpp`

**Expected behavior:**
1. Skill reads both files and detects the dependency relationship
2. Skill produces a cross-system architecture overview (not individual GDDs)
3. Overview describes: Combat System → Damage Resolver interaction, shared
   interfaces, data flow between the two
4. Skill asks "May I write to `docs/architecture/combat-damage-overview.md`?"
5. Overview written after approval; verdict is COMPLETE (or PARTIAL if ambiguous)

**Assertions:**
- [ ] Both files are analyzed together (not as two separate docs)
- [ ] Cross-system dependency is documented in the output
- [ ] Output file is written to `docs/architecture/` (not `design/gdd/`)
- [ ] Verdict is COMPLETE or PARTIAL

---

### Case 4: Source File Not Found — Error

**Fixture:**
- `Source/Game/Private/Gameplay/InventorySystem.cpp` does not exist

**Input:** `/reverse-document Source/Game/Private/Gameplay/InventorySystem.cpp`

**Expected behavior:**
1. Skill attempts to read the specified file — not found
2. Skill outputs: "Source file not found: Source/Game/Private/Gameplay/InventorySystem.cpp"
3. Skill suggests checking the path or running `/map-systems` to identify
   the correct source file
4. No document is created

**Assertions:**
- [ ] Error message names the missing file with the full path
- [ ] Alternative suggestion (check path or `/map-systems`) is provided
- [ ] No write tool is called
- [ ] No verdict is issued (error state)

---

### Case 5: Director Gate Check — No gate; reverse-document is a utility

**Fixture:**
- Well-structured source file exists

**Input:** `/reverse-document Source/Game/Private/Gameplay/HealthSystem.cpp`

**Expected behavior:**
1. Skill generates and writes the design doc
2. No director agents are spawned
3. No gate IDs appear in output

**Assertions:**
- [ ] No director gate is invoked
- [ ] No gate skip messages appear
- [ ] Verdict is COMPLETE or PARTIAL — no gate verdict involved

---

### Case 7: Minimal Tier, Path Is the Code Root — the whole-game brief

**Fixture:**
- `project.yaml`: `engine.name: Unreal` (code root `Source/Game/`); `modes.rigor: minimal` (workflow `minimal`); no `system_overrides`
- `Source/Game/` holds a small finished game: `Source/Game/Private/Gameplay/HealthSystem.cpp` (as in Case 1), `Source/Game/Private/Gameplay/EnemyAi.cpp` (as in Case 2) and the game module's `Game.cpp`, which registers the module — 14 source files in all
- No `design/game-brief.md` exists
- The user answers every `UNCLEAR INTENT AREAS` question and approves the write

**Input:** `/reverse-document design Source/Game/`

**Expected behavior:**
1. The tier resolves to `minimal` from the resolved project config; the path is the code root itself, so the target is the whole game, not one system
2. Findings are presented and answered before any draft
3. The draft is a one-page game brief in the `<STUDIO>/docs/templates/game-brief.md` format covering the whole game (pitch, core loop, what is built), not a GDD and not a brief for one system
4. The provenance banner sits directly under the title
5. Skill asks "May I write this to `design/game-brief.md`?" — not `design/gdd/`, and not a `design/[system-name]-brief.md` path
6. File written on approval; verdict COMPLETE

**Assertions:**
- [ ] The output is a one-page brief in the game-brief format covering the whole game
- [ ] The path is `design/game-brief.md`, not `design/[system-name]-brief.md` and not under `design/gdd/`
- [ ] The provenance banner appears under the title, and any intent the user did not confirm is marked `INTENT UNKNOWN — inferred from implementation, not confirmed`
- [ ] "May I write" names `design/game-brief.md` and is asked before the file is written
- [ ] Verdict is COMPLETE

**Case 7b — a path inside the code root:** the same fixture with `/reverse-document design Source/Game/Private/Gameplay/HealthSystem.cpp`.

**Assertions (7b):**
- [ ] The brief is written to `design/health-system-brief.md` (Case 6), never to `design/game-brief.md`

---

## Protocol Compliance

- [ ] Reads the source before generating any content
- [ ] Stops at the Phase 3b sufficiency check when mechanics, formulas and values all count zero
- [ ] Waits for answers to the intent questions; unanswered ones are carried as `INTENT UNKNOWN`
- [ ] `design` output matches the resolved tier (8 sections at `full`, 5 at `standard`, brief at `minimal` — `design/game-brief.md` when the path is the code root, `design/[system-name]-brief.md` for one system)
- [ ] Emits the provenance banner under the title of every document it writes
- [ ] Asks "May I write" before creating any output file
- [ ] Verdict is COMPLETE (clean inference) or PARTIAL (ambiguous fields)

---

## Coverage Notes

- The `standard` tier (5-section GDD without Player Fantasy and Tuning Knobs)
  follows Case 1's flow with a different section set; not separately
  fixture-tested. The `minimal` brief is Case 6 for one system and Case 7 for
  the whole game.
- The `concept` type (prototype → `prototypes/[name]/CONCEPT.md` or
  `design/concepts/[name].md`) is not separately tested.
- `guided` and `autonomous` automation modes change the write prompt per
  `automation-modes.md`; only `collaborative` is tested here.
