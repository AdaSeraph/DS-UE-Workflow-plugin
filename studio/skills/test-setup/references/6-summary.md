# /test-setup — Phase 6: Post-Setup Summary

> Part of `/test-setup`. `SKILL.md` names when to read this file; the settings it
> resolved and the rules under its later headings still apply here.

## Phase 6: Post-Setup Summary

After writing all files, report:

```
Test infrastructure created for Unreal Engine [version].

Files created:
- Source/<Module>Tests/<Module>Tests.Build.cs
- Source/<Module>Tests/Private/<Module>Tests.cpp
- Source/<Module>Tests/Private/Unit/ and Integration/ (directories)
- tests/README.md
- tests/smoke/critical-paths.md
- production/qa/evidence/.gitkeep
- .github/workflows/tests.yml
- <Project>.uproject — <Module>Tests module entry [added | skipped by user]

Next steps:
1. Regenerate project files and build the editor target so <Module>Tests compiles
2. Write your first spec: Source/<Module>Tests/Private/Unit/[System]/[System][Feature]Test.cpp
3. Run `/qa-plan sprint` before your first sprint to classify stories and set
   test evidence requirements. At `workflow: minimal` — the default — skip
   this: there are no sprints. At `qa.level: minimal`, also the default, tests
   are waived, so `/dev-story` writes none. Raise `qa.level` with `/settings`
   to have it write them
4. `/smoke-check` before every QA hand-off

Gate note: /gate-check Technical Setup → Pre-Production now requires:
- a test module (Source/<Module>Tests/) with Unit/ and Integration/ subdirectories
- .github/workflows/tests.yml
- At least one example test file
Run /test-setup and write one example test before advancing.
(At `workflow: minimal` that gate requires only the engine.)

Verdict: **COMPLETE** — test framework scaffolded and CI/CD wired up.
```

---
