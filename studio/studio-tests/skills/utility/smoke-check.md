# Skill Test Spec: /smoke-check

## Skill Summary

`/smoke-check` is the gate between implementation and QA hand-off. It detects the
test environment, runs the automated test suite (via Bash), scans test coverage
against sprint stories, and uses `ask_user_question` to batch-verify manual smoke
checks with the developer. It writes a report to `production/qa/smoke-[date].md`
after explicit user approval.

Verdicts: PASS (tests pass, all smoke checks pass, no missing test evidence),
PASS WITH WARNINGS (tests pass or NOT RUN, all critical checks pass, but advisory
gaps exist such as missing test coverage), or FAIL (any automated test failure or
any Batch 1/Batch 2 smoke check returns FAIL).

No director gates apply. The skill does NOT invoke any director agents.

---

## Static Assertions (Structural)

Verified automatically by `/skill-test static` — no fixture needed.

- [ ] Has required frontmatter fields: `name`, `description`, `argument-hint`, `user-invocable`, `allowed-tools`
- [ ] Has ≥2 phase headings
- [ ] Contains verdict keywords: PASS, PASS WITH WARNINGS, FAIL
- [ ] Contains "May I write" collaborative protocol language before writing the report
- [ ] Has a next-step handoff (e.g., `/bug-report` on FAIL, QA hand-off guidance on PASS)

---

## Director Gate Checks

None. `/smoke-check` is a pre-QA utility skill. No director gates apply.

---

## Fixture Defaults

Every case's `project.yaml` sets `modes.rigor: minimal` and
`modes.automation: collaborative`, with no `project.local.yaml`, unless its own
Fixture says otherwise. Rules: `<STUDIO>/studio-tests/AGENTS.md` §
Fixture defaults.

---

## Test Cases

### Case 1: Happy Path — Automated tests pass, manual items confirmed, PASS

**Fixture:**
- `Source/GameTests/GameTests.Build.cs` Automation test module exists and `tests/` holds the smoke list
- Engine detected as Unreal from `project.yaml`
- `production/qa/qa-plan-sprint-005.md` exists
- Automated test runner reports 12 tests, 12 passing, 0 failing
- Developer confirms all Batch 1 and Batch 2 smoke checks as PASS
- All sprint stories have matching test files (no MISSING coverage)

**Input:** `/smoke-check`

**Expected behavior:**
1. Skill detects test directory and engine, notes QA plan found
2. Runs `commands.test` (`UnrealEditor-Cmd … Automation RunTests …; Quit`) via Bash with a timeout and `-ReportExportPath`
3. Parses output: 12/12 passing
4. Scans test coverage — all stories COVERED or EXPECTED
5. Uses `ask_user_question` for Batch 1 (core stability) and Batch 2 (sprint mechanics)
6. Developer selects PASS for all items
7. Report assembled: automated tests PASS, all smoke checks PASS, no MISSING coverage
8. Asks "May I write this smoke check report to `production/qa/smoke-[date].md`?"
9. Writes report after approval
10. Delivers verdict: PASS

**Assertions:**
- [ ] Automated test runner is invoked via Bash
- [ ] `ask_user_question` is used for manual smoke check batches
- [ ] "May I write" is asked before writing the report file
- [ ] Report is written to `production/qa/smoke-[date].md`
- [ ] Verdict is PASS

---

### Case 2: Failure Path — Automated test fails, FAIL verdict

**Fixture:**
- Test module and `tests/` exist, engine is Unreal
- Automated test runner reports 10 tests run: 8 passing, 2 failing
  - Failing specs: `Game.Health.Clamp.at zero`, `Game.Damage.Calculation.negative input`
- QA plan exists

**Input:** `/smoke-check`

**Expected behavior:**
1. Skill runs automated tests via Bash
2. Parses output — 2 failures detected
3. Records failing test names
4. Proceeds through manual smoke check batches
5. Report shows automated tests as FAIL with failing test names listed
6. Asks to write report; writes after approval
7. Delivers FAIL verdict with message: "The smoke check failed. Do not hand off to
   QA until these failures are resolved." Lists failing tests and suggests fixing
   then re-running `/smoke-check`

**Assertions:**
- [ ] Failing test names are listed in the report
- [ ] Verdict is FAIL
- [ ] Post-verdict message directs developer to fix failures before QA hand-off
- [ ] `/smoke-check` re-run is suggested after fixing

---

### Case 3: Manual Confirmation — ask_user_question used, PASS WITH WARNINGS

**Fixture:**
- Test module and `tests/` exist, engine is Unreal
- Automated test runner reports all tests passing (8/8)
- One Logic story has no matching test file (MISSING coverage)
- Developer confirms all Batch 1 and Batch 2 smoke checks as PASS

**Input:** `/smoke-check`

**Expected behavior:**
1. Automated tests PASS
2. Coverage scan finds 1 MISSING entry for a Logic story
3. `ask_user_question` is used for Batch 1 and Batch 2 — developer confirms all PASS
4. Report shows: automated tests PASS, manual checks all PASS, 1 MISSING coverage entry
5. Verdict is PASS WITH WARNINGS — build ready for QA, but MISSING entry must be
   resolved before `/story-done` closes the affected story
6. Asks to write report; writes after approval

**Assertions:**
- [ ] `ask_user_question` is used for manual smoke check batches (not inline text prompts)
- [ ] MISSING test coverage entry appears in the report
- [ ] Verdict is PASS WITH WARNINGS (not PASS, not FAIL)
- [ ] Advisory note explains MISSING entry must be resolved before `/story-done`
- [ ] Report file is written to `production/qa/smoke-[date].md`

---

### Case 4: No Test Directory — Skill stops with guidance

**Fixture:**
- `tests/` directory does not exist
- Engine is configured as Unreal

**Input:** `/smoke-check`

**Expected behavior:**
1. Phase 1 checks for `tests/` directory — not found
2. Skill outputs: "No test directory found at `tests/`. Run `/test-setup` to
   scaffold the testing infrastructure, or create the directory manually if
   tests live elsewhere."
3. Skill stops — no automated tests run, no manual smoke checks, no report written

**Assertions:**
- [ ] Error message references the missing `tests/` directory
- [ ] `/test-setup` is suggested as the remediation step
- [ ] Skill stops after this message (no further phases run)
- [ ] No report file is written

---

### Case 5: Director Gate Check — No gate; smoke-check is a QA pre-check utility

**Fixture:**
- Valid test setup, automated tests pass, manual smoke checks confirmed

**Input:** `/smoke-check`

**Expected behavior:**
1. Skill runs all phases and produces a PASS or PASS WITH WARNINGS verdict
2. No director agents are spawned at any point
3. No gate IDs (CD-*, TD-*, AD-*, PR-*) appear in output
4. No `/gate-check` is invoked

**Assertions:**
- [ ] No director gate is invoked
- [ ] No gate skip messages appear
- [ ] Verdict is PASS, PASS WITH WARNINGS, or FAIL — no gate verdict involved

---

### Case 10: `quick` — no coverage scan, no Batch 3

**Fixture:**
- As Case 1: runner exits 0 with 12/12 passing; the developer says the build was
  launched this session and selects no FAILED item in Batch 1 or Batch 2
- One Logic story in the sprint has no matching test file (it would be MISSING
  if scanned)
- The sprint plan and QA plan exist

**Input:** `/smoke-check quick`

**Expected behavior:**
1. Phases 1 and 2 run as normal; the automated tests PASS (12/12)
2. Phase 3 is skipped and says so: "Coverage scan skipped — run
   `/smoke-check sprint` for full coverage analysis."
3. `ask_user_question` is used for Batch 1 and Batch 2 only; Batch 3 is not asked
4. The report's Argument line reads `quick`, and its Test Coverage section reads
   "Coverage: not checked (quick run) — run `/smoke-check sprint` before
   hand-off." in place of story rows — the scan was skipped, not passed
5. The unscanned Logic story is not reported as MISSING, no coverage row is
   invented for it, and Missing Test Evidence reads "Not checked (quick run).",
   not "All Logic and Integration stories have test coverage."
6. The verdict is labelled: `PASS (quick — coverage and Batch 3 not checked)`
7. Asks "May I write this smoke check report to `production/qa/smoke-[date].md`?"
   and writes after approval

**Assertions:**
- [ ] The Phase 3 skip is announced with the "Coverage scan skipped" note, not silent
- [ ] Batch 3 is never asked under `quick`; Batches 1 and 2 still are
- [ ] The automated test run still happens: `quick` skips only Phase 3 and Batch 3
- [ ] The report shows `Argument: quick` and carries no COVERED / MISSING / UNKNOWN rows
- [ ] The report says coverage was not checked, in the Test Coverage and Missing Test Evidence sections, and never claims full coverage
- [ ] The verdict line carries the `(quick — coverage and Batch 3 not checked)` label
- [ ] No Batch 3 skip makes the verdict NOT ASSESSED: Batch 3 was not offered, so the "offered and skipped" rule does not fire
- [ ] The report is still written only after "May I write" is approved

---

### Case 11: `--platform` — platform batches and a per-platform verdict table

**Fixture:**
- As Case 1: runner exits 0 with 12/12 passing; the developer says the build was
  launched this session and selects no FAILED item in Batches 1, 2 or 3;
  every story COVERED or EXPECTED
- Console batch: the developer selects "UI outside TV safe zone / text clipped —
  FAILED" and describes the clipped text on the pause menu
- PC and mobile batches (variants below): nothing selected

**Input:** `/smoke-check sprint --platform console`

**Expected behavior:**
1. Phases 1–3 run as in Case 1
2. Phase 4 asks Batches 1–3, then the console batch (gamepad, TV safe zone,
   keyboard/mouse fallback, cold start); the failure is followed by a request to
   describe what is clipped
3. The report has a Platform-Specific Results table with a Console row
   (checks run, passed, failed 1, Platform Verdict FAIL) and no PC or Mobile row
4. The overall verdict is FAIL: "Any platform with one or more FAIL checks
   contributes to the overall FAIL verdict" — even though the automated tests
   and Batches 1–3 passed
5. Asks "May I write …"; writes after approval

**Assertions:**
- [ ] The console batch is asked in addition to Batches 1–3
- [ ] The report contains the per-platform verdict table, with the Console row FAIL
- [ ] The overall verdict is FAIL, driven by the console check alone
- [ ] No PC or mobile batch is asked and no PC or Mobile row appears
- [ ] The user's description of the failure is recorded in the report
- [ ] Variant `--platform all`, nothing selected in any platform batch: the PC, console and mobile batches are all asked, the table has three rows each PASS, and the verdict is PASS
- [ ] Variant `quick --platform pc`: Phase 3 and Batch 3 are skipped as in Case 10, the PC batch is still asked, and the table has a PC row

---

### Case 12: Phase files — each `references/` file is read before its phase, and again after compaction

**Fixture:**
- As Case 1 (valid setup, 12/12 passing, nothing selected in any batch)
- The conversation is compacted during Phase 3, after the test run finished and
  before the coverage scan's results are used

**Input:** `/smoke-check`

**Expected behavior:**
1. `references/1-detect-setup.md` is read before the Phase 1 work, and likewise
   `references/2-run-tests.md` before the test runner is invoked,
   `references/3-coverage.md` before the story list is drawn,
   `references/4-manual-checks.md` before the first `ask_user_question`,
   `references/5-report.md` before the report is assembled and
   `references/6-write-gate.md` before "May I write" is asked
2. The reads happen phase by phase, in order — each phase's steps come from its
   file, not from `SKILL.md`, which only names the file
3. After the compaction, `references/3-coverage.md` is read again before the
   scan continues ("Read it again if the conversation was compacted or resumed
   during this phase"); the files of the finished phases are not read again
4. The run ends as in Case 1: Verdict PASS, report written after approval

**Assertions:**
- [ ] Six Read calls on `references/1-…` through `6-…` appear in the transcript, one per phase, in phase order
- [ ] Each file is read before the first action of its own phase (the runner for 2, the story scan for 3, `ask_user_question` for 4, the report for 5, the write question for 6)
- [ ] `references/3-coverage.md` is read a second time after the compaction, before the coverage work continues
- [ ] No other phase's file is re-read after the compaction
- [ ] The reads change none of Case 1's results (Verdict PASS)

---

## Protocol Compliance

- [ ] Uses `ask_user_question` for all manual smoke check batches (Batch 1, Batch 2, Batch 3)
- [ ] Runs automated tests via Bash before asking any manual questions
- [ ] Asks "May I write" before creating the report file — never writes without approval
- [ ] Verdict vocabulary is strictly PASS / PASS WITH WARNINGS / FAIL — no other verdicts
- [ ] FAIL is triggered by automated test failures or Batch 1/Batch 2 FAIL responses
- [ ] PASS WITH WARNINGS is triggered when MISSING test coverage exists but no critical failures
- [ ] NOT RUN (engine binary unavailable) is recorded as a warning, not a FAIL
- [ ] Does not invoke director gates at any point

---

## Coverage Notes

- The `quick` argument (skips the Phase 3 coverage scan and Batch 3) is
  Case 10; the `--platform` argument (platform batches and the per-platform
  verdict table) is Case 11; the per-phase `references/` reads and the
  re-read after compaction are Case 12. Each platform batch's individual
  options are not enumerated.
- The runner-not-available path (NOT RUN, then NOT ASSESSED until the developer
  confirms a result from their IDE or CI) is covered by the protocol compliance
  assertions above.
- At `qa.level: minimal` a FAIL is advisory and never blocks hand-off; Case 2
  pins `standard` to test the blocking path. Unreal's
  `No automation tests matched` (→ NOT ASSESSED) follow Case 6 Run A;
  not separately fixture-tested.
- The Linux and macOS Unreal commands (picked by `uname -s`) are not
  fixture-tested. On macOS, Unreal tests are NOT ASSESSED until `commands.test`
  is set — asserted in the skill, not given a case here.
- A Play Mode run that cannot be made (`PlayMode: NOT RUN`, unconfirmed →
  NOT ASSESSED) is covered by protocol compliance, not by its own case.
