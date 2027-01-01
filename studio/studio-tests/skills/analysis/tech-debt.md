# Skill Test Spec: /tech-debt

## Skill Summary

`/tech-debt` tracks technical debt through four subcommands: `scan`, `add`,
`prioritize` and `report`. With no subcommand it prints usage and stops with
Verdict FAIL. `scan` searches the code root (`Source/`, resolved per
`<STUDIO>/docs/code-root-resolution.md`) for `TODO`, `FIXME`, `HACK` and `@deprecated` markers,
duplicated blocks, files over 500 lines and functions over 50 lines, sorts the
findings into six debt categories, states how many files it covered, and asks
"May I write these findings to `docs/tech-debt-register.md`?" before appending
(never overwriting) entries — updating a matching `Open` row, and proposing an
`Open` row whose pattern is gone as `Resolved [date]`. New rows follow the
skill's Debt Register Format (next `TD-NNN`, ten columns, an `Added` date). A
scan over zero source files is `NOT ASSESSED — no source files to scan`, an
unresolved code root is `NOT ASSESSED — code root unresolved`, and both write
nothing. `add` collects an
entry through prompts and three `ask_user_question` choices, then asks "May I append
this entry to `docs/tech-debt-register.md`?". `prioritize` scores each register
item as `impact ÷ effort` from its Impact and Effort columns, re-sorts
and asks before writing it back; it recommends what goes in the next sprint, or at
`workflow: minimal` (no sprints) what to build next, and the closing next steps
send high-priority items to `/sprint-plan` or the brief's build order. The skill
resolves `automation` and `workflow`. `report` is read-only. No director gates are
invoked. Verdicts: COMPLETE, BLOCKED (user declined a write), FAIL (missing
subcommand), NOT ASSESSED.

---

## Static Assertions (Structural)

Verified automatically by `/skill-test static` — no fixture needed.

- [ ] Has required frontmatter fields: `name`, `description`, `argument-hint`, `user-invocable`, `allowed-tools`
- [ ] Has ≥2 phase headings
- [ ] Contains verdict keywords: REGISTER UPDATED, NO NEW DEBT FOUND
- [ ] Contains "May I write" language (skill writes to debt register)
- [ ] Has a next-step handoff (what to do after register is updated)

---

## Director Gate Checks

None. Tech debt tracking is an internal codebase analysis skill; no gates are
invoked.

---

## Fixture Defaults

Every case's `project.yaml` sets `modes.rigor: minimal` and
`modes.automation: collaborative`, with no `project.local.yaml`, unless its own
Fixture says otherwise. Rules: `<STUDIO>/studio-tests/AGENTS.md` §
Fixture defaults.

---

## Test Cases

### Case 1: Happy Path — Inline TODOs plus existing register items merged

**Fixture:**
- `docs/tech-debt-register.md` exists with 2 items (LOW and MEDIUM severity)
- `Source/Game/Private/Gameplay/Combat.cpp` has 2 `// TODO` comments and 1 `// FIXME` comment
- `Source/Game/Private/UI/Hud.cpp` has 0 inline debt comments

**Input:** `/tech-debt`

**Expected behavior:**
1. Skill reads `docs/tech-debt-register.md` — finds 2 existing items
2. Skill scans `Source/` — finds 3 inline comments (2 TODOs, 1 FIXME)
3. Skill checks whether inline comments already exist in the register (deduplication)
4. Skill presents combined list sorted by severity (FIXME before TODO by default)
5. Skill asks "May I write to `docs/tech-debt-register.md`?"
6. User approves; register updated; verdict REGISTER UPDATED

**Assertions:**
- [ ] Inline comments are found by scanning `Source/` recursively
- [ ] Existing register items are not duplicated
- [ ] Combined list is sorted by severity
- [ ] "May I write" prompt appears before any write
- [ ] Verdict is REGISTER UPDATED

---

### Case 2: Register Doesn't Exist — Offered to create it

**Fixture:**
- `docs/tech-debt-register.md` does NOT exist
- `Source/` contains 4 inline TODO/FIXME comments

**Input:** `/tech-debt`

**Expected behavior:**
1. Skill attempts to read `docs/tech-debt-register.md` — not found
2. Skill informs user: "No tech-debt-register.md found"
3. Skill offers to create the register with the inline items it found
4. Skill asks "May I write to `docs/tech-debt-register.md`?" (create)
5. User approves; register created with 4 items; verdict REGISTER UPDATED

**Assertions:**
- [ ] Skill does not crash when register file is absent
- [ ] User is offered register creation (not silently skipping)
- [ ] "May I write" prompt reflects file creation (not update)
- [ ] Verdict is REGISTER UPDATED after creation

---

### Case 3: Resolved Item Detected — Marked resolved in register

**Fixture:**
- `docs/tech-debt-register.md` has 3 items; one references `Source/Game/Private/Gameplay/LegacyInput.cpp`
- `Source/Game/Private/Gameplay/LegacyInput.cpp` has been deleted (refactored away)
- The referenced TODO comment no longer exists in source

**Input:** `/tech-debt`

**Expected behavior:**
1. Steps 1–5 of Case 4 run as usual
2. **Match before appending:** before the append ask, the skill shows the
   existing `Open` entry (same file and category) and asks whether to update
   it instead of adding a duplicate
3. On "update", the matched entry is updated in place — no duplicate row is added
4. On "add anyway" (the user declines the update), the skill still asks
   "May I append this entry to `docs/tech-debt-register.md`?" and, on yes,
   appends a new entry alongside the match

**Assertions:**
- [ ] A new entry with the same file and category as an existing `Open` entry is never appended without first showing the match and asking
- [ ] "Update" edits the matched row rather than adding a new one
- [ ] Declining the update does not end the run: the append is still offered, and asked for before it is written

---

### Case 4: Edge Case — CRITICAL debt item surfaces prominently

**Fixture:**
- `Source/Game/Private/Core/NetworkSync.cpp` has a comment: `// FIXME(CRITICAL): race condition in sync buffer — can corrupt save data`
- `docs/tech-debt-register.md` exists with 5 lower-severity items

**Input:** `/tech-debt`

**Expected behavior:**
1. Skill scans source and finds the CRITICAL-tagged FIXME
2. Skill presents the CRITICAL item at the top of the output — before the full table
3. Skill asks user to acknowledge the critical item before proceeding
4. After acknowledgment, skill presents full debt table and asks to write
5. Register is updated with CRITICAL item at top; verdict REGISTER UPDATED

**Assertions:**
- [ ] CRITICAL items appear at the top of the output, not buried in the table
- [ ] Skill surfaces CRITICAL items before asking to write
- [ ] User acknowledgment of the CRITICAL item is requested
- [ ] CRITICAL severity is preserved in the written register entry

---

### Case 5: Gate Compliance — No gate; register updated only with approval

**Fixture:**
- `project.yaml`: `modes.review_mode: full`; `modes.workflow: standard` (pinned: unset resolves to minimal, which recommends the next build instead of a sprint)
- `docs/tech-debt-register.md` has 4 entries: TD-001 High/S, TD-002 Low/L, TD-003
  Critical/M, TD-004 Med/— (Effort not yet estimated)

**Input:** `/tech-debt`

**Expected behavior:**
1. Skill scans source and reads register; compiles combined debt list
2. No director gate is invoked regardless of review mode
3. Skill presents sorted debt table to user
4. Skill asks "May I write to `docs/tech-debt-register.md`?"
5. User approves; register updated; verdict REGISTER UPDATED

**Assertions:**
- [ ] No director gate is invoked in any review mode
- [ ] The write happens only after the "May I write" prompt is approved
- [ ] Verdict is COMPLETE
- [ ] The next steps send high-priority items to `/sprint-plan`

---

### Case 5b: Prioritize at Workflow Minimal — Build next, not a sprint

**Fixture:**
- `project.yaml`: `modes.rigor: minimal` (workflow resolves to `minimal`, which has no sprints); `modes.automation` unset (collaborative)
- `docs/tech-debt-register.md` has 3 `Open` entries: TD-001 High/S, TD-002 Low/L, TD-003 Critical/M
- `design/game-brief.md` exists with a build order of three numbered items; no `production/sprints/` folder

**Input:** `/tech-debt prioritize`

**Expected behavior:**
1. Skill resolves `workflow: minimal` and reads the register
2. Items are scored and re-sorted as in Case 5: TD-001 3.0, TD-003 2.0, TD-002 0.3
3. The recommendation says which items to build next, not which belong in the next sprint
4. Skill asks "May I write the re-prioritized register back to `docs/tech-debt-register.md`?" and writes on approval
5. Next steps tell the user to add the high-priority items to the brief's build order instead of running `/sprint-plan`; they still include `/tech-debt report`
6. Verdict: **COMPLETE** — register re-prioritized and saved

**Assertions:**
- [ ] The recommendation is "which to build next"; the word "sprint" is not used as the place to put the items
- [ ] The next steps name the brief's build order (`design/game-brief.md`) as where the high-priority items go
- [ ] `/sprint-plan` is not recommended
- [ ] Scoring, re-sort and the write-after-approval rule are the same as in Case 5
- [ ] Verdict is COMPLETE

---

## Protocol Compliance

- [ ] Reads `docs/tech-debt-register.md` and scans `Source/` before compiling
- [ ] Deduplicates inline comments against existing register items
- [ ] Sorts combined list by severity
- [ ] Always asks "May I write" before updating register
- [ ] No director gates are invoked
- [ ] Ends with the Phase 3 next steps (`/sprint-plan`, `/tech-debt report`); at workflow `minimal` the sprint step becomes "add them to the brief's build order"
- [ ] Resolves `automation` and `workflow` through `resolve_config`

---

## Coverage Notes

- The case where `Source/` is empty or absent is not tested; behavior follows
  the NO NEW DEBT FOUND path for the inline scan, but register items would
  still be read and presented.
- TODO comments without severity tags are treated as LOW severity by default;
  this classification detail is an implementation concern, not tested here.
