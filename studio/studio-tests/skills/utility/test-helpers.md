# Skill Test Spec: /test-helpers

## Skill Summary

`/test-helpers` generates Unreal Automation test helper utilities for the
project's test suite. Helpers include factory functions (for creating test data
with known state), assertion macros, and test-world setup. Generated helpers
follow the naming and structure conventions in `coding-standards.md` and are
written to `Source/<Module>Tests/Private/Helpers/` so they compile.

Each helper file is gated behind a "May I write" ask. If a helper file already
exists, the skill offers to extend it rather than replace. No director gates
apply. The verdict is COMPLETE when helper files are written.

---

## Static Assertions (Structural)

Verified automatically by `/skill-test static` — no fixture needed.

- [ ] Has required frontmatter fields: `name`, `description`, `argument-hint`, `user-invocable`, `allowed-tools`
- [ ] Has ≥2 phase headings
- [ ] Contains verdict keyword: COMPLETE
- [ ] Contains "May I write" collaborative protocol language before writing helpers
- [ ] Has a next-step handoff (e.g., write a test using the generated helper)

---

## Director Gate Checks

None. `/test-helpers` is a scaffolding utility. No director gates apply.

---

## Fixture Defaults

Every case's `project.yaml` sets `modes.rigor: minimal` and
`modes.automation: collaborative`, with no `project.local.yaml`, unless its own
Fixture says otherwise. Rules: `<STUDIO>/studio-tests/CLAUDE.md` §
Fixture defaults.

---

## Test Cases

### Case 1: Happy Path — Player factory helper generated for Unreal C++

**Fixture:**
- `project.yaml` has `engine.name: Unreal`, `engine.language: C++`
- `Source/MyGameTests/` exists (test-setup has been run)
- `design/gdd/player.md` exists with defined player properties
- No existing helpers in `Source/MyGameTests/Private/Helpers/`

**Input:** `/test-helpers player-factory`

**Expected behavior:**
1. Skill reads engine (Unreal / C++) and player GDD for property context
2. Skill generates a deterministic `PlayerTestFactory.h` helper in C++:
   - `MakePlayer(float Health = 100.0f, float Speed = 600.0f)` returning known state
   - No `IMPLEMENT_SIMPLE_AUTOMATION_TEST` / `BEGIN_DEFINE_SPEC` in the helper
   - Uses dependency injection (no global singletons or `GEngine` lookups in plain-data helpers)
3. Skill asks "May I write to `Source/MyGameTests/Private/Helpers/PlayerTestFactory.h`?"
4. File is written on approval; verdict is COMPLETE

**Assertions:**
- [ ] Generated helper is C++ in the test module (not under `tests/`)
- [ ] Factory function parameters use defaults matching GDD values
- [ ] Helper registers no test (no spec/test macros)
- [ ] Filename follows PascalCase Unreal convention
- [ ] Verdict is COMPLETE

---

### Case 2: No Test Setup Exists — Redirects to /test-setup

**Fixture:**
- No `Source/*Tests/*.Build.cs` test module exists

**Input:** `/test-helpers player-factory`

**Expected behavior:**
1. Skill globs for the Automation test module — not found
2. Skill reports: "No Automation test module found — run /test-setup first"
3. Skill suggests running `/test-setup` before generating helpers
4. No helper file is created

**Assertions:**
- [ ] Error message identifies the missing test module
- [ ] `/test-setup` is suggested as the prerequisite step
- [ ] No write tool is called
- [ ] Verdict is not COMPLETE (blocked state)

---

### Case 3: Helper Already Exists — Offers to extend rather than replace

**Fixture:**
- `Source/MyGameTests/Private/Helpers/PlayerTestFactory.h` already exists with `MakePlayer()`
- User requests a new `MakeEnemy()` function be added to the factory

**Input:** `/test-helpers enemy-factory`

**Expected behavior:**
1. Skill finds an existing `PlayerTestFactory.h` and checks if it's the right file
   to extend (or if a separate `EnemyTestFactory.h` should be created)
2. Skill presents options: add `MakeEnemy()` to existing factory or create
   `Helpers/EnemyTestFactory.h`
3. User selects extend; skill drafts the `MakeEnemy()` function
4. Skill asks "May I extend `Helpers/PlayerTestFactory.h`?"
5. Function is added on approval; verdict is COMPLETE

**Assertions:**
- [ ] Existing helper is detected and surfaced
- [ ] User is given extend vs. new file choice
- [ ] "May I extend" language is used (not "May I write" for replacement)
- [ ] Existing `MakePlayer()` is preserved in the extended file
- [ ] Verdict is COMPLETE

---

### Case 4: System Has No GDD — Notes missing design context in helper

**Fixture:**
- `project.yaml` has Unreal / C++
- The test module exists
- User requests a helper for the "inventory system" but no `design/gdd/inventory.md` exists

**Input:** `/test-helpers inventory-factory`

**Expected behavior:**
1. Skill looks for `design/gdd/inventory.md` — not found
2. Skill notes: "No GDD found for inventory — generating helper with placeholder defaults"
3. Skill generates an `InventoryTestFactory.h` with generic placeholder values
   (ItemCount = 0, MaxCapacity = 20) and a comment: "// TODO: align defaults
   with inventory GDD when written"
4. Skill asks "May I write to `Helpers/InventoryTestFactory.h`?"
5. File is written; verdict is COMPLETE with advisory note

**Assertions:**
- [ ] Skill proceeds without GDD (does not block)
- [ ] Generated helper has placeholder defaults with TODO comment
- [ ] Missing GDD is noted in the output (advisory warning)
- [ ] Verdict is COMPLETE

---

### Case 5: Director Gate Check — No gate; test-helpers is a scaffolding utility

**Fixture:**
- Engine configured, test module exists

**Input:** `/test-helpers player-factory`

**Expected behavior:**
1. Skill generates and writes the helper file
2. No director agents are spawned
3. No gate IDs appear in output

**Assertions:**
- [ ] No director gate is invoked
- [ ] No gate skip messages appear
- [ ] Verdict is COMPLETE without any gate check

---

## Protocol Compliance

- [ ] Reads engine before generating any helper (helpers are engine-specific)
- [ ] Reads GDD for default values when available
- [ ] Notes missing GDD context rather than blocking
- [ ] Detects existing helper files and offers extend rather than replace
- [ ] Asks "May I write" (or "May I extend") before any file operation
- [ ] Verdict is COMPLETE when helper is written

---

## Coverage Notes

- Mock/stub helper generation (for dependencies like save systems or audio buses)
  follows the same pattern as factory helpers and is not separately tested.
- GAS fixtures (attribute sets, effect specs) follow `/ue-gameplay-abilities`
  and are not separately tested here.
- The case where the requested helper type is not recognized is not tested;
  the skill would ask the user to clarify the helper type.
