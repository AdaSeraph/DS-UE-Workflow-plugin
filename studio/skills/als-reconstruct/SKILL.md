---
name: als-reconstruct
description: Rebuild ALS-Refactored 4.18 (b754d6f) in a clean UE 5.8.3 project from declared inputs through the ALSAgentBridge MCP toolsets, then verify it against the reference. Triggers on reconstruct ALS, rebuild ALS from spec, ALS reconstruction pipeline, ALSAgentBridge. 中文触发：重建 ALS/复刻 ALS 架构/ALS 重构流水线。
user-invocable: true
metadata:
  version: 0.6.0
  verified: '2026-10-07 — delivery e0c8fd8 (fix R16 cbebad5 + H tooling R17), bridge 1fd963a0ded1be1c, UE 5.8.3-58210709: H attempt-5 fresh session PASS (verify 264, acceptance checks, idempotence, derived-data check 0/128, package smoke 10/10 — a smoke test); operator runs on a copy of the H target''s own cache: runtime + 4 exact pools, isolation, core protocol v4, D-12 protocol v3 PASS; source guard PASS; 195 tests, 96/96 mutants. Default-thread timing and performance equivalence not established. History: references/deviations.md.'
  provenance: first-party (this repo); ALS source Sixze/ALS-Refactored @ b754d6f0f2bb03741d301f8fb88077ebfe561e17 (MIT)
  risk: caution
  argument-hint: '[target project dir] [stage | all | verify]'
  allowed-tools: Read, Glob, Grep, Bash, Write, Edit
  portability: pipeline
  source-format: claude-code-skill
  source-path: .claude/skills/als-reconstruct/SKILL.md
---

> **DSH invocation:** `/als-reconstruct [target project dir] [stage | all | verify]`

# ALS reconstruction

Rebuilds ALS-Refactored **from a specification**, never by copying ALS Blueprints, AnimBPs, Control Rigs, blend spaces,
montages or MetaSounds. Inputs are only the files in `<STUDIO>/tools/als-reconstruction/inputs/reconstruction-inputs.json` (raw
art and audio, ALS metadata stripped) and the declared data in `inputs/extracted-inputs.json` (landscape height
samples); everything else is constructed by `ALSAgentBridge` tools over MCP and verified by semantic diff against the
recipe.

## Before you start (read, do not skip)

1. `<STUDIO>/tools/als-reconstruction/procedures/README.md` — the non-MCP steps (project bootstrap, UBT, editor launch/stop).
2. Target project state: `<Target>/Saved/ALSR/pipeline-state.json` (checkpoint; re-runs skip built items). A new target
   has none: everything is built and verified in this run. Results of other targets are not evidence for this one.
3. `references/deviations.md` — engine-level deviations, and `<STUDIO>/tools/als-reconstruction/spec/accepted-deviations.json`,
   the user's decisions the comparison applies: D-7 and D-11 accepted as narrow exceptions (exact asset, object and
   field, each with its rule); D-10's proposal rejected and the heightmap data rebuilt exactly (no exception); D-12
   decided by the predeclared protocol `procedures/d12-protocol-v3.json` (v1, v2 and their sets kept); the core runtime
   scenario by `procedures/core-protocol-v4.json` (v1-v3 and their sets kept). Never edit that file during a run: a difference outside
   an entry is a FAIL to report.

## Stop conditions

- The ALS checkout is not at the pin, or `reconstruction-inputs.json` sha256 checks fail → stop (bootstrap refuses).
- Any item's diff is non-empty → the item is FAIL, unless every difference carries a documented deviation tag
  (status `OPEN DEVIATION`: built and compared, not PASS). Report it; never edit a graph by hand to make it pass.
- An editor crash → `run_resilient.py` relaunches, records the item and keeps the crash report; the same item is not
  retried with the same recipe and bridge build until the cause is fixed (`--retry-crashed` overrides).
- Never write to `<ALS_SOURCE>` (read-only ALS-Refactored checkout), the Reference project's `Content`, or `D:/ALSRecon/inputs/original`.

## The pipeline (one command per step)

```
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/pipeline/bootstrap_project.py" target <ProjectDir> <Module>      (ALSR_BUNDLE=<bundle> for a bundle)
<Engine>/Engine/Binaries/DotNET/UnrealBuildTool/UnrealBuildTool.exe <Module>Editor Win64 Development -Project=<ProjectDir>/<Module>.uproject -WaitMutex -NoHotReload
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/pipeline/launch_editor.py" <ProjectDir>/<Module>.uproject <port> --wait --build-cache
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/pipeline/pipeline.py" sanitize --project <ProjectDir> --port <port>
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/pipeline/pipeline.py" retire-inputs --project <ProjectDir> --port <port>   (existing targets after a scope change)
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/pipeline/run_resilient.py" <ProjectDir> <uproject> <port> S2 S3 S4 S5 S6 S7 S8 S9 S10 ...
(stop the editor; launch it again WITHOUT --build-cache: the build's cache is thrown away)
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/pipeline/pipeline.py" verify --project <ProjectDir> --port <port> --stage S2 ...
(stop the editor; relaunch it with ALSR_DDC=<a new, empty directory>; verify again)
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/acceptance/derived_data_check.py" <first verify's evidence dir> <second verify's evidence dir>
```

Stages and what each builds: `references/stages.md`. Recipe format and diff rules: `references/recipe-format.md`.
Known engine-level deviations the pipeline applies and reports: `references/deviations.md`.

## Evidence you must produce

- Per item: construct + compile + save + reload + export + diff results (pipeline state and `<Target>/Saved/ALSR/evidence/`),
  then `pipeline.py verify` over all stages after an editor restart (Blueprints compiled, levels reloaded, strict diff).
- Behaviour: `runtime_tests.py footsteps locomotion transitions core playground multiplayer --repeat 3` in two editor
  sessions, then `--pool` (exact scenarios) and `--envelope` (core, multiplayer) over both (both editors running;
  blend spaces, curves, camera, compiled transitions, footstep and ambient MetaSound playback, network roles; see the
  procedures README §7). Run these with the target's own build cache (a copy of it): a target's derived data must not
  depend on the cache it was built with. Network replication: the D-12 protocol v3 (`scripts/acceptance/d12_protocol_v3.py`
  manifest, 16 `session`s with editor restarts, `evaluate`; procedures README §7b); INCONCLUSIVE is reported as a
  limitation, never as equivalence.
- Derived data: build only in an editor started with `--build-cache` (the pipeline refuses others), then
  `derived_data_check.py` PASS — every sequence's compiled curves identical between a verify with the cache the target
  uses and one with a new cache (references/deviations.md § Found and fixed: stale animation derived data).
- Acceptance: `acceptance_checks.py coverage|config|references|idempotence`, `package_smoke.py` (no bridge in the build;
  a smoke test, not a packaged comparison), `source_guard.py verify ALSRefactored`.
- Write the run's report to `<Target>/Saved/ALSR/report.md`: PASS / OPEN DEVIATION / FAIL / BLOCKED / UNTESTED per
  requirement, each linked to its evidence and the bridge source hash it was produced with.
