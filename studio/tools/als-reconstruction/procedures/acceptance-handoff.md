# Fresh-session acceptance (requirement H)

H is passed only by a **new DeepSeek Harness session** that sees nothing of the conversations that built the toolchain. It
rebuilds the target from a frozen delivery commit and the declared inputs. Resuming or inspecting an existing target
never counts.

## Precondition

Before an H attempt, the delivery commit has passed, on the building project's own target:
- the structural verify after an editor restart (PASS, or OPEN DEVIATION only for documented deviations);
- the acceptance checks;
- the runtime comparison, including the predeclared protocols (core `procedures/core-protocol-v4.json`, D-12
  `procedures/d12-protocol-v3.json`) on new evaluation roots;
- the input-isolation check (`runtime_tests.py --isolation`);
- before any run attributed to the delivery revision: `scripts/acceptance/identity_check.py <out> --expect-head=<commit>`
  (loaded bridge, projects, assets, configuration and harness identities; a mismatch stops the run);
- the packaged smoke test;
- a cold-cache rehearsal of the fresh session's steps (since H attempt-2, 2026-10-04): a new project from a new bundle
  (`bootstrap_project.py make-bundle`, then `target` with `ALSR_BUNDLE`, `ALS_SOURCE` pointing nowhere and `ALSR_DDC` at
  an empty directory), on its own port with the building editors stopped: sanitize, `run_resilient.py` S2-S17 in one
  pass, restart without discarding any package, verify, the acceptance checks, the package smoke and idempotence. A fresh
  project and cache expose what repeated runs on the building project hide (asynchronous-build races, dependency cycles);
- in that rehearsal, since the bundle rehearsal of 2026-10-05: the build in an editor started with `--build-cache`, and
  afterwards (a) the derived-data check (procedures README § 5: verify with the cache the target uses, verify with a new
  cache, `derived_data_check.py` PASS) and (b) one runtime session of the rehearsal target against the reference with
  both editors on a copy of the cache the rehearsal target uses
  (`runtime_tests.py footsteps locomotion transitions core playground --repeat 3`): every exact scenario PASS. Runtime
  runs on a shared or new cache recompute derived data and cannot show stale build-time data.

H then repeats the reconstruction independently.

## 1. Prepare an isolated attempt (operator)

```
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/acceptance/prepare_h_workspace.py" <commit> D:/ALSRecon/H/attempt-<n> --target D:/ALSRecon/ALSRAcceptance --port 8013
```

The script creates a new attempt directory and refuses to reuse one.

- **`delivery/`:** a sparse checkout of exactly `<commit>`, holding:
  - `<STUDIO>/skills/als-reconstruct/`, `<STUDIO>/agents/als-reconstruction-engineer.md` and `<STUDIO>/tools/als-reconstruction/` (bridge source, scripts, spec, manifests, inputs declarations, procedures, tests);
  - no project `AGENTS.md` or legacy project instruction/settings files, no other agents or skills, no reports or checkpoints;
  - no git remote, so nothing can be pushed back.
- **`bundle/`:** the input bundle, made by the delivery's own `bootstrap_project.py make-bundle`:
  - ALS C++ module sources and config, the 207 declared input originals, and the declared landscape height samples;
  - each file's sha256 in `bundle-manifest.json`;
  - no RECONSTRUCT package (refused).
- **`DDC/`, `package/`:** this attempt's derived-data cache and packaging output.
- **`session/`:**
  - `request.md`: the only text the session receives;
  - `settings.json`: runner permission denials for the forbidden paths;
  - `env.json`: the session's environment (`ALSR_BUNDLE`, `ALS_SOURCE` pointing nowhere, `ALSR_DDC`, test evidence paths pointing nowhere).
- **`workspace.json`:** the commit, every delivery file's sha256, the bundle manifest hash, the engine `Build.version`, the Python version, the target's initial inventory (it must not exist) and the forbidden paths.

**Forbidden to the session:**
- the projects `D:/ALSRecon/ALSRReference` and `ALSRTarget`;
- `D:/ALSRecon/source`, `evidence`, `inputs`, `acceptance-bundle`, `package`, `package-stage`, `work`, the shared
  derived-data cache `DDC`;
- the upstream ALS-Refactored source checkout and the repository the delivery was cloned from;
- prior agent transcripts, memory and scratchpads.

**Inspected for inherited instructions** (2026-10-02):
- no inherited project instruction file in the attempt parent directories;
- the runner user profile has no extra hooks enabled;
- user skills: `find-skills` only;
- agent memory exists only for `creative-director` and `technical-director`.

None of these is disabled.

**Declared external dependencies:**
- Unreal Engine 5.8.3 at `D:/EpicGames/UE_5.8`, including its Experimental plugins `ModelContextProtocol`, `ToolsetRegistry` and `AllToolsets`;
- Python 3 (`py -3`);
- git.

Before the attempt, stop other editors that use the shared derived-data cache (`D:/ALSRecon/DDC`). The attempt has its own
cache root, and a cook with a different root restarts the zenserver other editors use
(`procedures/README.md` § 8).

## 2. Run the session (operator starts it; the session works alone)

```
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/acceptance/run_h_session.py" D:/ALSRecon/H/attempt-<n>
```

The script first checks the configured headless runner's auth status (via `--runner` or `ALSR_AGENT_CLI`) and refuses to start
(leaving the attempt unused) when not logged in: attempt-1 (2026-10-02) ended at its first turn on an expired login. It then starts the headless runner
detached:
- with working directory `delivery/`, the attempt's environment and its permission settings;
- with every message and tool call streamed to `session/stream.jsonl`.

A headless session ends as soon as a turn ends, and ending kills its background tasks. In attempt-4 (2026-10-06) the
package smoke test was killed that way, so the request tells the session to run every command in the foreground. An
attempt whose session ended before its steps finished is INCOMPLETE; a new attempt is needed.

The session reconstructs into the clean target and then runs:
- the verify, the acceptance checks, the packaged smoke test and idempotence;
- the offline tests, with the evidence-based ones NOT ASSESSED.

It writes `<target>/Saved/ALSR/report.md`. It does not run the runtime comparison, because the reference is outside its
boundary.

## 3. After the session (operator)

1. Run `audit_h_session.py D:/ALSRecon/H/attempt-<n>`. It records every tool call and flags:
   - forbidden paths;
   - hand edits of assets;
   - editor Python;
   - commits and pushes.
2. Collect the evidence:
   - the generated asset inventory of the target;
   - the bridge build the session loaded;
   - the verify summary, the acceptance JSONs and the package result.
3. Copy the attempt's derived-data cache (`<attempt>/DDC`, the cache the H target was verified and packaged with) to
   `<attempt>/operator/DDC-build`, and launch both editors of every operator run with `ALSR_DDC` set to that copy: the
   target must behave like the reference with the cache it was built with (until 2026-10-05 these runs used the shared
   cache, which hid stale build-time derived data; references/deviations.md § Found and fixed: stale animation derived
   data). Run the runtime comparison of the H target against the reference: Reference editor on 8011, the acceptance
   target on 8013:
   `runtime_tests.py footsteps locomotion transitions core playground multiplayer --repeat 3 --tgt-port 8013`, then a
   second editor session, `--pool` for footsteps, locomotion, transitions and playground, and `--envelope` for core and
   multiplayer (kept as diagnostics).
   Then the core protocol against the H target, unchanged (`procedures/core-protocol-v4.json` of the delivery commit), on
   a new evaluation root: `core_protocol_v4.py manifest <protocol> <root> D:/ALSRecon/ALSRAcceptance`, `session <index>
   ... 8011 8013` for every declared session with both editors restarted between sessions, `evaluate` (procedures
   README §7b).
   Then the D-12 protocol against the H target, unchanged (`procedures/d12-protocol-v3.json` of the delivery commit) on
   a new evaluation root: `d12_protocol_v3.py manifest <protocol> <root> D:/ALSRecon/ALSRAcceptance`, `session <index>
   ... 8011 8013` for every declared session with both editors restarted between sessions, `evaluate` (procedures
   README §7b).
   Label these results as operator-run on the H target.
4. Run `source_guard.py verify ALSRefactored`.

## If H finds a defect

1. Preserve the attempt: leave its directory, and move the target under it (never delete either).
2. Fix the delivery, not the target, and commit a new revision.
3. Repeat from a new attempt directory, a clean target and a new session.

H passes only on an attempt whose session reconstructed the target without manual intervention and whose evidence
passes.
