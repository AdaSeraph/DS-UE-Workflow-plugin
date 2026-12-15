# /dev-story — Phase 5.5: Build & Test Verification

> Part of `/dev-story`. `SKILL.md` names when to read this file; the settings it
> resolved and the rules under its later headings still apply here.

## Phase 5.5: Build & Test Verification

The implementer agent runs the `/ue-build` loop (`<STUDIO>/skills/ue-build/SKILL.md`)
as part of its brief (Phase 5); the orchestrator confirms the results before Phase 6:

1. **Compile** `<EDITOR_TARGET> Win64 Development` — triage errors per the
   skill's classification table, ≤3 fix iterations. Engine-API errors go
   through the header-reading fix protocol (`/learn-engine-api` fix) — never
   guessed patches. `-SingleFile` for fast iteration, full build to confirm links.
2. **Run tests** with the plan's automation filter — failures triaged under the
   same cap.
3. **Record findings**: engine-API discoveries land in
   `<STUDIO>/engine-reference/unreal/modules/*.md` and the plan's verification table.
4. If the build reveals the approved plan was wrong (planned API doesn't exist,
   module can't link): STOP, amend the plan, re-approve only the amendment.

The four gates are computable, not advisory — `compile` (0 errors), `tests` (100%),
`api-verified` (0 PENDING), `scope` (0 out-of-plan files). Definitions and thresholds:
`/ue-build` §5.5 and `<STUDIO>/docs/run-journal.md` §3. Each verdict appends a
`{"event":"gate",…}` line to `production/runs/<STORY-ID>.run.jsonl`, so a resumed
session skips gates that already passed on unchanged files.

**Mandatory stop**: `VERIFY` may only go to `CLOSE` with every gate green, or back to
`PLAN` as an amendment (which needs approval). Skipping `VERIFY`, or closing on a red
gate, is an illegal transition — stop and surface it (`run-journal.md` §2).

A code story is not complete until compile is green and the plan's tests pass —
or the iteration cap was hit and the failure analysis appears in the Phase 7
summary. Nothing downstream re-runs the compile: `/story-done` checks that the
test file exists, not that it passes, so the gate lines in the run journal are the
record — keep them honest.
