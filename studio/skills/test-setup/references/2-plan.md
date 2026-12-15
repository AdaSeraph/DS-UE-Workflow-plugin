# /test-setup — Phase 2: Present Plan

> Part of `/test-setup`. `SKILL.md` names when to read this file; the settings it
> resolved and the rules under its later headings still apply here.

## Phase 2: Present Plan

Based on the engine detected and the existing state, present a plan:

```
## Test Setup Plan — Unreal Engine [version]

I will create the following (skipping any that already exist):

Source/<Module>Tests/
  <Module>Tests.Build.cs     — editor-only test module (depends on <Module>)
  Private/Unit/              — Automation Specs for formulas, state, and logic
  Private/Integration/       — Cross-system specs and save/load round-trips

tests/
  smoke/          — Critical path test list (15-minute manual gate)
  README.md       — Test framework documentation

production/qa/
  evidence/       — Screenshot and manual test sign-off records

[<Project>.uproject — add the <Module>Tests module entry (shown as a diff first)]

.github/workflows/tests.yml  — CI: run tests on every push to main

Estimated time: ~5 minutes to create all files.
```

Ask: "May I create these files? I will not overwrite any test files that
already exist at these paths."

**At `collaborative` and `guided`** — do not proceed without approval. These are
**new** files, and `automation-modes.md:81` gates new-file writes in `guided` too,
so the answer is the same in both modes. **At `autonomous`** — create them and log
the decision; do not block.


**Unreal knowledge skills.** Match the work against the *Trigger* column of
`<STUDIO>/docs/ue-skill-map.md` and apply its § Selection rules: pass the
matching `/ue-*` skill paths (at most 3) to the agents spawned here, add a
selected skill's owner if it is not already spawned, and print
`Knowledge skills: <list>` — or `Knowledge skills: none matched`. Test setup usually selects `/ue-testing-debugging` and `/ue-build` (the runner the scaffold should call).

---
