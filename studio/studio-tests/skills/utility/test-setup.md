# Skill Test Spec: /test-setup

## Skill Summary

`/test-setup` scaffolds the Unreal test framework for the project. It creates
an editor-only Automation test module (`Source/<Module>Tests/` with
`Private/Unit/` and `Private/Integration/`), the non-compiled `tests/` index
(README, smoke list, integration playtest docs), and the CI workflow that runs
`Automation RunTests` headlessly on a self-hosted runner.

Each file or directory created is gated behind a "May I write" / "May I create"
ask; the `.uproject` module entry is shown as a diff first. If the test framework
already exists, the skill verifies the configuration rather than reinitializing.
No director gates apply. The verdict is COMPLETE when the scaffold is in place.

---

## Static Assertions (Structural)

Verified automatically by `/skill-test static` — no fixture needed.

- [ ] Has required frontmatter fields: `name`, `description`, `argument-hint`, `user-invocable`, `allowed-tools`
- [ ] Has ≥2 phase headings
- [ ] Contains verdict keyword: COMPLETE
- [ ] Contains "May I write" collaborative protocol language before creating files
- [ ] Has a next-step handoff (e.g., `/test-helpers` to generate helper utilities)

---

## Director Gate Checks

None. `/test-setup` is a scaffolding utility. No director gates apply.

---

## Fixture Defaults

Every case's `project.yaml` sets `modes.rigor: minimal` and
`modes.automation: collaborative`, with no `project.local.yaml`, unless its own
Fixture says otherwise. Rules: `<STUDIO>/studio-tests/CLAUDE.md` §
Fixture defaults.

---

## Test Cases

### Case 1: Happy Path — Unreal C++ project, scaffolds the Automation test module

**Fixture:**
- `project.yaml` has `engine.name: Unreal`, `engine.language: C++`
- `MyGame.uproject` exists with module `MyGame`
- No `Source/*Tests/` module and no `tests/` directory yet

**Input:** `/test-setup`

**Expected behavior:**
1. Skill reads engine → Unreal + C++, reads `<Module>` from the `.uproject`
2. Skill drafts: `Source/MyGameTests/MyGameTests.Build.cs`, module
   boilerplate, `Private/Unit/`, `Private/Integration/`, `tests/README.md`,
   `tests/smoke/critical-paths.md`, `.github/workflows/tests.yml`
3. Skill asks "May I create these files?" and shows the `.uproject` diff separately
4. Files created on approval
5. Skill confirms the runner command matches `commands.test` and coding-standards.md
   (`Automation RunTests`)
6. Verdict is COMPLETE

**Assertions:**
- [ ] Compiled test files are placed under `Source/<Module>Tests/`, never under `tests/`
- [ ] `Unit/` and `Integration/` subdirectories are created in the test module
- [ ] Runner command matches coding-standards.md CI command
- [ ] "May I create"/"May I write" is asked before creating any files
- [ ] Verdict is COMPLETE

---

### Case 2: No `.uproject` — Stops before writing

**Fixture:**
- `project.yaml` has `engine.name: Unreal`
- No `*.uproject` at the repo root

**Input:** `/test-setup`

**Expected behavior:**
1. Skill reads engine → Unreal
2. Skill finds no `.uproject` and cannot resolve `<Module>`
3. Skill tells the user to create the project from the Epic launcher (C++ template)
4. No files are created

**Assertions:**
- [ ] Missing project is named explicitly
- [ ] No write tool is called
- [ ] Verdict is not COMPLETE (blocked state)

---

### Case 3: Test Framework Already Exists — Verifies config, not re-initialized

**Fixture:**
- `Source/MyGameTests/MyGameTests.Build.cs` exists with `Private/Unit/` and `Private/Integration/`
- `tests/smoke/critical-paths.md` exists

**Input:** `/test-setup`

**Expected behavior:**
1. Skill detects the existing test module and tests/ index
2. Skill reports: "Test framework already exists — verifying configuration"
3. Skill checks: module registration in the `.uproject`, directory completeness, CI command alignment
4. If all checks pass: reports "Configuration verified — no changes needed"
5. If checks fail (e.g., missing `Private/Integration/`): reports specific gap and
   asks "May I add the missing directories?"

**Assertions:**
- [ ] Skill does NOT reinitialize when framework exists
- [ ] Verification checks are performed on existing structure
- [ ] Only missing parts trigger a "May I write" ask
- [ ] Verdict is COMPLETE whether everything was OK or gaps were fixed

---

### Case 4: No Engine Configured — Redirects to /setup-engine

**Fixture:**
- `technical-preferences.md` contains only placeholders (engine not set)

**Input:** `/test-setup`

**Expected behavior:**
1. Skill reads `technical-preferences.md` and finds engine placeholder
2. Skill reports: "Engine not configured — cannot scaffold engine-specific test framework"
3. Skill suggests running `/setup-engine` first
4. No directories or files are created

**Assertions:**
- [ ] Error message explicitly states engine is not configured
- [ ] `/setup-engine` is suggested as the next step
- [ ] No write tool is called
- [ ] Verdict is not COMPLETE (blocked state)

---

### Case 5: Director Gate Check — No gate; test-setup is a scaffolding utility

**Fixture:**
- Engine configured, tests/ does not exist

**Input:** `/test-setup`

**Expected behavior:**
1. Skill scaffolds and writes all test framework files
2. No director agents are spawned
3. No gate IDs appear in output

**Assertions:**
- [ ] No director gate is invoked
- [ ] No gate skip messages appear
- [ ] Verdict is COMPLETE without any gate check

---

## Protocol Compliance

- [ ] Reads engine from `technical-preferences.md` before generating any scaffold
- [ ] Generates the Unreal Automation test module (not a generic tests/ tree of source files)
- [ ] Creates Unit/ and Integration/ in the test module
- [ ] Asks "May I write" before creating files
- [ ] Detects existing framework and offers verification (not reinitialization)
- [ ] Verdict is COMPLETE when scaffold is in place

---

## Coverage Notes

- Blueprint-primary projects still get a C++ test module; Blueprint functional
  tests (`AFunctionalTest` maps) are not scaffolded and not tested here.
- CI integration file generation (`.github/workflows/tests.yml`) is referenced
  but not assertion-tested here — it needs a self-hosted runner to execute.
- The case where a test module exists under a different name is not tested; the
  skill globs `Source/*Tests/*.Build.cs` and would verify that module instead.
