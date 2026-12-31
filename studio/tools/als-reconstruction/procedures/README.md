# Procedures (non-MCP steps) and version constraints

Asset construction happens only through MCP (`ALSAgentBridge` toolsets). The steps below are file-system, build and
process operations; they are listed separately as the reconstruction requirements ask.

## Version constraints

| Item | Value |
|---|---|
| Engine | UE **5.8.3** (`Build.version` 5.8.3, CL 58210709). Other versions are not verified |
| ALS source | `Sixze/ALS-Refactored` @ `b754d6f0f2bb03741d301f8fb88077ebfe561e17` (VersionName 4.18, Version 19, EngineVersion 5.8.0) |
| Engine plugins | ModelContextProtocol, ToolsetRegistry, AllToolsets (MCP); PythonScriptPlugin (Control Rig replay); ControlRig, RigVM, PropertyAccessNode, AnimationModifierLibrary; plus the ALS plugin's own dependencies (ACLPlugin, EngineCameras, EnhancedInput, GameplayTagsEditor, Metasound, Niagara) |
| Python (host) | 3.10+ for `<STUDIO>/tools/als-reconstruction/scripts/**` (tested with 3.14) |
| Platform | Win64 editor |

## 1. Pinned source

```
git clone https://github.com/Sixze/ALS-Refactored D:/ALSRecon/source/ALS-Refactored
git -C D:/ALSRecon/source/ALS-Refactored checkout b754d6f0f2bb03741d301f8fb88077ebfe561e17
```
Override the location with `ALS_SOURCE`. Scripts refuse a checkout at another commit or with local changes.

## 2. Manifests (already committed; regenerate only after changing rules)

```
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/offline/dump_all.py"
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/offline/deps_report.py"
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/offline/anim_report.py"
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/manifest/build_scope_manifest.py"
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/manifest/build_inputs_manifest.py"
```

## 3. Target project

```
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/pipeline/bootstrap_project.py" target D:/ALSRecon/<Name> <Module>
"D:/EpicGames/UE_5.8/Engine/Binaries/DotNET/UnrealBuildTool/UnrealBuildTool.exe" <Module>Editor Win64 Development -Project="D:/ALSRecon/<Name>/<Module>.uproject" -WaitMutex -NoHotReload
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/pipeline/launch_editor.py" D:/ALSRecon/<Name>/<Module>.uproject <port> --wait --build-cache   (for sanitize and the build stages)
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/pipeline/launch_editor.py" D:/ALSRecon/<Name>/<Module>.uproject <port> --wait                 (everything else, after the build)
```
`bootstrap_project.py` copies from the pin only `Source/`, `Config/`, `Resources/`, `ALS.uplugin`, `LICENSE.md`, the
declared inputs (sha256-verified, originals kept in `D:/ALSRecon/inputs/original`), the declared data inputs listed in
`inputs/extracted-inputs.json` (landscape height samples with origin, dimensions, precision, interpretation and hash;
user decision 2026-10-02; into `<ProjectDir>/ALSRInputs/`; also `bootstrap_project.py
install-extracted <ProjectDir>` for an existing project), and the bridge source. It never overwrites a differing file. After changing bridge code: `bootstrap_project.py sync-bridge <ProjectDir>`, stop the
editor, rebuild with UBT, relaunch.

`launch_editor.py` sets `UE-LocalDataCachePath` to `D:/ALSRecon/DDC`, passes `-ModelContextProtocolStartServer
-ModelContextProtocolPort=<port> -unattended`, archives stale package-restore data, and refuses to start a second editor
on a port that already answers. `--map=<long package name>` opens that map at startup (the editor's command-line map,
ahead of the project's `EditorStartupMap`; no config is changed): the target opens the reconstructed Playground at
startup (`spec/project-config.json`), the reference host project has no startup map, so evidence that depends on how a
level was loaded starts both editors with the same `--map`. On this machine every editor waits 30 s for its local
zenserver at `[::1]:8558` and falls back to the file-system cache `D:/ALSRecon/DDC` (TCP to `::1` is refused, see § 8). Once (2026-10-05, the
first R13 suite run) a target editor hung there instead: its log stopped on the zen message and its MCP server never
started, so `launch_editor.py --wait` timed out and the identity check failed; stop such an editor with
`stop_editor.py <port> <uproject> --force` (its PID is checked against the project), record it, and relaunch.
Stop with `stop_editor.py <port> <uproject>`: it checks that the process serving the
port is that project's editor, asks `QuitEditor` without discarding, and when packages are unsaved prints every one and
stops. `--discard-unsaved=<prefix>[,<prefix>]` discards only when every unsaved package is under the given prefixes
(generated target assets: `/Game/ALSR/`, `/Game/__ExternalActors__/ALSR/...`; the Reference project's content is never
saved, so its load-time changes are discarded with the narrowest prefix); record the reason. `--force` only terminates
that project's PID. From Git Bash, prefixes need `MSYS_NO_PATHCONV=1`. After a relaunch, confirm the bridge build with
`ALSBridgeAssetToolset.GetBridgeInfo` (module file, size, modification time, project) and record it with the bridge
source hash (`D:/ALSRecon/evidence/restarts/`).

## 4. Reference evidence (only when the exporter or the spec rules change)

```
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/pipeline/bootstrap_project.py" reference D:/ALSRecon/ALSRReference ALSRReference
(build + launch on port 8011)
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/pipeline/export_reference.py" 8011 D:/ALSRecon/evidence/reference/raw
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/pipeline/export_reference.py" 8011 --postload-levels
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/pipeline/reference_compile.py" 8011
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/pipeline/normalize_recipes.py"
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/pipeline/build_plan.py"
```
The export run hashes the Reference project's content before and after and compares it with the pinned checkout. A
`--only` export writes its own `_export_run.only.<time>.json` and never replaces the full run's record.
`reference_compile.py` compiles every Blueprint in the Reference editor's memory (never saved; content hashed before and
after) and records the compiler messages that become each recipe's `expected_compile_messages`. `--postload-levels`
opens each level in the Reference editor (construction scripts run, nothing saved) and exports it: the reference side of
the after-load level comparison (deviation D-9). Stop the Reference editor with `stop_editor.py`, discarding its
in-memory changes with the narrowest `--discard-unsaved=` prefix (its content is never saved).

## 5. Build stages

See `<STUDIO>/skills/als-reconstruct/references/stages.md`. Checkpoint: `<Target>/Saved/ALSR/pipeline-state.json`.

```
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/pipeline/pipeline.py" sanitize --project <ProjectDir> --port <port>
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/pipeline/pipeline.py" retire-inputs --project <ProjectDir> --port <port>
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/pipeline/run_resilient.py" <ProjectDir> <uproject> <port> S2 S3 S4 S5 S6 S7 S8 S9 S10 S11 S12 S13 S14 S15 S16 S17
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/pipeline/pipeline.py" status --project <ProjectDir>
```
`retire-inputs` is for an existing target after a scope change: it removes the working copies of items the manifest no
longer lists as inputs (2026-10-02: the three MetaSounds and `SA_Als_Footstep`), through the bridge's
`RetireInputCopies`, which refuses anything but `/ALS/` asset files of that project's `Plugins/ALS/Content` in a
pipeline target. A new target never has them.

Item status: PASS, FAIL, or OPEN DEVIATION when every difference carries a documented deviation tag (built and compared,
not PASS; repeat runs skip it like a PASS item; the acceptance checks list it).

A target the pipeline built is replaced automatically when its construction input changed (`build_sha`); a recipe
change confined to evidence keys re-verifies the target instead; `--rebuild` replaces every item. A filter that selects
no item stops with `NOT ASSESSED` (from Git Bash, `--only =/ALS/...` needs `MSYS_NO_PATHCONV=1`). Levels are built in the
editor world (the editor's current map changes); S17 writes `Config/DefaultEngine.ini` through the settings objects.

Replacing a Blueprint class that other classes' defaults hold as a component (`B_Als_CameraComponent` in
`B_Als_Character` / `B_Als_AICharacter`): `DeleteAssets` refuses and names the holders (`blocked_by`); the pipeline
deletes them first, children before parents, only when each is a pipeline-built target with a recipe, after marking it
and everything built against it STALE; their own stages rebuild them. An item that crashed the editor is not retried with
the same recipe and bridge build (`--retry-crashed` overrides); `run_resilient.py` keeps the crash report under
`<ProjectDir>/Saved/ALSR/evidence/crashes/`. Dependency-cycle partners (`B_Als_PlayerController` ↔ `W_Als_Hud`) do not mark
each other stale; the verification pass after an editor restart checks them.

```
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/pipeline/pipeline.py" verify --project <ProjectDir> --port <port> --stage S2 ... --stage S17
```
**Derived data** (since the bundle rehearsal of 2026-10-05): a target's animation derived data must not depend on the
cache it was built with.
- Build in an editor started with `launch_editor.py ... --build-cache`. Its derived-data cache, `<ALSR_DDC>/build-session`,
  is thrown away. `pipeline.py sanitize`, and `build` before it builds anything, refuse any other editor (bridge
  `GetBridgeInfo` `ddc_root`); `run_resilient.py` relaunches with the flag.
- After the build, stop that editor and launch it without the flag before verify, the acceptance checks, packaging and
  any runtime use. That session computes the derived data from the saved, finished assets and is the first to write it.
- R14 and R15 tried `a.SkipDDC`, which stops only the read, not the write; see references/deviations.md.

Check it after building:
```
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/pipeline/pipeline.py" verify --project <ProjectDir> --port <port> --stage S2 ... --stage S17      (the cache the target uses)
(stop the editor; relaunch it with ALSR_DDC=<a new, empty directory>; verify again)
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/acceptance/derived_data_check.py" <first verify's evidence dir> <second verify's evidence dir>
```
It compares every sequence's compiled curve values (`evaluated_curves`) between the two verifies; any difference is a
FAIL (references/deviations.md § Found and fixed: stale animation derived data).

`verify` builds nothing: it exports every target as loaded (levels after reloading them into the editor world), then
compiles every Blueprint and compares its messages with the reference compile, checks project settings read-only in
`Config/*.ini`, and diffs against the current recipes. Run it after restarting the editor so everything comes from disk.
`rediff_exports.py <verify export dir>` re-compares an earlier verify's exports with the current recipes and diff rules
offline (after a rule change that does not touch built assets; not a verify). `landscape_audit.py <reference level
export> <target level export>` reports a landscape's edit layers, weightmap allocations, heightmap textures per texel
(heights and normals) and components, reference against target (`<STUDIO>/skills/als-reconstruct/references/landscape-audit.md`).
`backfill_build_sha.py` records `build_sha` on items built before it existed, only after regenerating the exact recipe
they were built from out of preserved raw evidence (sha must match the recorded `recipe_sha`).

## 6. Gate tests (offline, no editor)

```
py -3 -m unittest discover -s "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/tests" -v
```
Plants one defect per kind (changed value, missing node, broken link, VM constant, level actor, landscape heights,
construction output, actor packaging, navigation data, runtime blend-space weights, curves, camera settings, compiled
transitions, …) into a copy of real or recorded data and asserts the comparison reports it; also the pipeline's
lifecycle rules (dependency-ordered delete, crash guard, cycle partners, construction input). The raw-evidence tests
report NOT ASSESSED when the evidence is absent. `ALSR_RAW_EVIDENCE` and `ALSR_RAW_POSTLOAD_EVIDENCE` override its
location; a session that may not read the evidence (fresh-session acceptance) points both at a path that does not
exist, and those tests are skipped with NOT ASSESSED.

```
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/tests/mutation_check.py"
```
Reverts each rule in a temporary copy of the package and requires the tests to fail (exit code 1 if a mutant survives).

## 7. Runtime behaviour (Reference vs Target, both editors running)

```
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/pipeline/runtime_tests.py" footsteps locomotion transitions core playground multiplayer --repeat 3
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/pipeline/runtime_tests.py" --pool <scenario> <session run dir> <session run dir> ...
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/pipeline/runtime_tests.py" --envelope <scenario> <session run dir> <session run dir> ...
```
Each scenario is one Play In Editor session per editor with a fixed 1/60 s time step, driven by Enhanced Input injection of
the project's own input actions; results and the comparison go to `D:/ALSRecon/evidence/runtime/<timestamp>/`. The run
also checks that the Reference content is unchanged and still equal to the pin. Before each session the bridge loads every
animation asset of the content roots and finishes asset compilation, so a freshly launched editor starts in the same
state as a warmed-up one. Each run of `runtime_tests.py` first plays one discarded warm-up session per editor
(`scenario_warmup`, results under `<run dir>/warmup/`, never compared): the first play session of an editor process
draws the player one frame later, and ALS evaluates the player's pose only once it has been rendered, so without it the
first measured run of a fresh editor lands one frame out of phase (found 2026-10-03, footsteps pool FAIL at revision
620aa9d; diagnostic `D:/ALSRecon/evidence/runtime/diag_first_run_20261003`). **Harness 2** (2026-10-03, core
diagnosis; `HARNESS_VERSION`): every scenario this script runs, and its warm-up, counts frames as world ticks (an engine
iteration in which the play world did not tick is skipped and counted in `skipped_engine_frames`), reseeds the engine's
random generators with `rng_seed + frame` before every frame (the sprint camera shake draws a random phase), and plays
the two editors one after the other (both playing at once skipped ticks and glitched kinematic body velocities).
Scenarios of the frozen D-12 v1 protocol carry no harness marker and keep harness 1 (`RuntimeHarnessGate`). **Input
isolation** (2026-10-04, core batch C1): while a timeline runs, every play world's viewport ignores the operating
system's input (`UGameViewportClient::SetIgnoreInput`; injected Enhanced Input actions do not pass through it), every
track row records the controller's control rotation (`cr`), and a run whose control rotation changes without a step
that explains it (`control_rotation`, `respawn_players`, a look action) gets an issue; real mouse movement over an
exposed editor window had turned the player's view in some runs. `--isolation` checks it on both editors (a mouse-axis
event through the viewport client must not change the control rotation; the negative control with
`allow_viewport_input` must). `--root=<dir>` writes a run outside the acceptance runtime evidence (diagnostic batches).
Timeline options of revision R4 (2026-10-04): track `steps` adds a per-physics-step record (`phys_steps`: the frame,
step delta, hashes of the kinematic targets sent to physics and of the pose at the step, simulating bodies; taken at
`OnPhysScenePreTick`) and the per-frame fields `pk`, `mce`, `bsim`, `rm`, `wc` (scenario `core_trace_steps`); timeline
`pace_hz` holds the engine loop to that real-time rate, and every run records its real-time frame intervals
(`frame_wall_ms`) and the net drivers' packet simulation settings in effect (`net_effective`).
`locomotion`: all 9 blend spaces (8 directions run/walk/crouch, in air, look) plus a runtime
sweep of every blend space over its input domain; `transitions`: re-entries faster than the blend times (compiled
transitions compared exactly); `core`: actions, overlays, mantle, ragdoll (ragdoll poses not compared: physics is not
deterministic run to run, see `pose_not_compared`); `playground`: platforms, AI wandering (behavioural), landscape;
`multiplayer`: listen server + client, every network role required; `footsteps`: run, walk and crouch walk on
`L_Als_Grid` with a plate that blocks Visibility 1 cm below the floor (the pinned grid floor ignores Visibility, so ALS's
footstep trace finds nothing there in either project), every footstep sound and decal compared. `compare.json` records
the maxima of every metric. A project can land, per editor session, on one of a few discrete outcomes (a one-frame
phase offset, a head-pose outcome of about 0.1 cm): `--repeat 3` matches each target run to a reference run of the same
session, and `--pool` over two or more sessions requires every target run to equal, with no difference, some reference
run of any session (scenarios reproduced exactly: footsteps, locomotion, transitions, playground). `--envelope` is for
core (ragdoll physics) and multiplayer (network timing): every difference must be of a kind, and no larger than, the
reference's own variation between its runs across sessions. Its core FAIL (revisions 620aa9d, 6fd88ca, harness 1) and
multiplayer FAIL stay on record; acceptance uses the predeclared protocols of § 7b (core v4, D-12 v3; v1-v3 and v1-v2 kept).
Audio: the bridge logs every audio component a play world spawns, on its first frame (sound, `FootstepType` and other
instance parameters, multipliers, attachment, location, playing then and 5 frames later); `compare` requires the same
events in the same order at the same frames, and each scenario's `require_sounds` must play on both sides (footsteps:
the reconstructed `MS_Als_Footstep`; playground: the ambient `MS_Als_Background`, compared alone there because AI
footsteps follow random destinations). `--ref-port` / `--tgt-port` select the editors (default 8011 / 8012).

Diagnostic scenarios (no pass/fail of their own): `diverge` (first frame and value at which two projects differ, idle),
`curves` (run forward; every curve per anim instance, each state machine's current state and relevant asset player).
`--control` runs one side twice to prove determinism. Bit-level diagnostics (added 2026-10-02 for the multiplayer
ragdoll divergence, see `<STUDIO>/skills/als-reconstruct/references/deviations.md` § "Found and fixed: rounded Control
Rig hierarchy"): `pose_exact` (animation output pose, every double as its bit pattern, idle and walking), `ragdoll_frames`
(every frame around the first ground contact: rigid-body states, joint drive targets and the animation pose, bit-exact;
physics particle inventory with mass, inertia, damping, materials and collision responses), `ragdoll_floor` /
`ragdoll_box` (a fresh ragdoll on the grid floor / on an engine box), `ragdoll_frozen_targets` / `ragdoll_frozen_long`
(the same with the animation-driven joint targets frozen after the start), `ragdoll_frames_det` / `ragdoll_det` (Chaos
deterministic mode for the run), `cube_drop` (two engine cubes, no ALS content), `mp_ragdoll_diag` / `mp_ragdoll_bones`
(the multiplayer timeline around the host's ragdoll). The bridge observe step takes `bodies_exact`, `pose_exact`
(also writes the joint drive targets) and the ops `physics_inventory`, `set_mesh_props`, `spawn_box` with `simulate`;
`ALSBridgeAssetToolset.DumpRigVM` writes a Control Rig's compiled byte code and default memory (exact bytes) for a
two-project diff. Two findings from them: within a project the fresh-respawn ragdoll is bit-deterministic; and the
pose comparison's 1e-6 rounding hides last-digit differences, which a ragdoll (physics driven by the animation pose)
amplifies to centimetres, so a scenario that feeds animation into physics needs the exact diagnostics, not the rounded
pose, to locate a cause.

## 7b. Deviation checks (user decisions of 2026-10-03; `<STUDIO>/skills/als-reconstruct/references/deviations.md`)

`spec/accepted-deviations.json` is part of the spec: `exceptions` (accepted, applied by `semantic_diff.py` to exactly the
listed asset package, object and field, and only when the value satisfies the entry's rule). Entries change only on the
user's decision, never during a run.

- **D-7** (engine stamps): `ALSBridgeAssetToolset.ProbeEngineStamps(SplineOwners, StructPaths, DataOwner, ForeignFile,
  OutputFile)` in each project (spline samples and `LastAuthority`; struct member resolution and tagged round trips;
  with `ForeignFile` the other project's bytes are loaded and compared).
- **D-11** (MetaSound variable init nodes): `normalize_metasound.variable_mapping` runs inside every comparison. Audio:
  `ALSBridgeAssetToolset.ExportSoundWavePCM` (input waves) and `RenderMetaSound(<MS_Als_Footstep>, FootstepType, <0|1|2>,
  30, 4.0, <dir>)` in each project, then `py -3 scripts/acceptance/footstep_audio_identify.py <dir with reference/ and
  target/>`.
- **D-10** (landscape heightmap; proposal rejected, repaired: the builder writes the recorded texels). Diagnosis of the
  differences before the repair: `py -3 scripts/acceptance/d10_interior_texels.py <reference post-load export> <target
  export> <out>` (normals vs the 5.8.3 formula), `d10_mips.py` (lower mips). Survival: `ALSBridgeAssetToolset.
  ExportLandscapeHeightmapData(<level>, true, <file>)` in each project (source and rebuilt platform mips, sha1);
  `py -3 scripts/acceptance/d10_cooked_texels.py D:/ALSRecon/package-stage/<Project> <reference level export> <out json>`
  (cooks the staged target, searches the cooked level for the bytes the recorded texels must give). Rendering:
  `py -3 scripts/acceptance/d10_captures.py <reference|target> <port> <dir> [--lod=<n>] [--lit]` in each project, then
  `d10_render_effect.py <dir>` (a view whose captures are not bit-identical is NOT ASSESSED); `CaptureView` reads its
  show flags back and forces every texture of the level fully resident (either not in effect = FAIL). Full lighting
  depends on how the level was loaded (the sky light's load-time capture): `d10_lit_sessions.py capture <root> <label>`
  right after both editors started with the same `launch_editor.py --map`, in several sessions, then `compare <root>`.
- **D-12 protocol v3** (`procedures/d12-protocol-v3.json`; decides D-12 acceptance; v1, v2 and their sets are kept):
  v2's analysis on runs paced to 60 Hz whose effective network conditions are verified per run, plus the `phase_early`
  endpoint (references/deviations.md § D-12). Development `py -3 scripts/acceptance/d12_protocol_v3.py develop
  procedures/d12-protocol-v3.json <out json>`; evaluation: as v2 below with `d12_protocol_v3.py` and the v3 protocol
  (`manifest`, `session` per index with both editors restarted, `evaluate`; runs whose conditions are not verified are
  invalid and listed).
- **D-12 protocol v2** (`procedures/d12-protocol-v2.json`; superseded for acceptance by v3, its set kept): development
  `py -3 scripts/acceptance/d12_protocol_v2.py develop procedures/d12-protocol-v2.json <out json>` (reference-versus-
  reference stability of the design from existing reference sessions, and injected regressions); evaluation
  ```
  py -3 scripts/acceptance/d12_protocol_v2.py manifest procedures/d12-protocol-v2.json <eval root>   (before the first run)
  py -3 scripts/acceptance/d12_protocol_v2.py session  procedures/d12-protocol-v2.json <eval root> <index> 8011 <target port>
  (stop both editors with stop_editor.py, relaunch; every index 0 .. sessions - 1)
  py -3 scripts/acceptance/d12_protocol_v2.py evaluate procedures/d12-protocol-v2.json <eval root>
  ```
- **Identity of a tested revision**: `py -3 scripts/acceptance/identity_check.py <out json> --expect-head=<commit>`
  before runs attributed to a revision (git HEAD and clean delivery paths, bridge source identity of the delivery and
  both projects, each editor's loaded bridge module and whether it was built from that source, project files, target
  content, reference plugin content, harness and protocol hashes; exit 1 on any mismatch). The toolchain keeps LF line
  endings in every checkout (`.gitattributes`): the identities are byte hashes.
- **Core runtime scenario, protocol v4** (`procedures/core-protocol-v4.json`; decides core acceptance; v1, v2, v3 and
  their sets are kept): v2's comparison under harness 4 (`runtime_tests.HARNESS_VERSION`: world-tick frames, reseeded
  random generators, input isolation, `render_ready`, `game_thread_anim`; references/deviations.md § Core protocol v2,
  § Footsteps: first-render race). Commands as below with `core_protocol_v4.py` and the v4 protocol.
- **Core runtime scenario, protocol v2** (`procedures/core-protocol-v2.json`; superseded for acceptance by v4):
  scenario `core_trace_steps`, every compared value of every frame and physics step identical to a reference
  run; a non-simulating body's velocity outside physics contacts and transition windows is recorded and listed as an
  anomaly, not compared (references/deviations.md § Core: velocity classification, § Core protocol v2):
  ```
  py -3 scripts/acceptance/core_protocol_v2.py develop  procedures/core-protocol-v2.json <out json> <run dir> ...   (existing data)
  py -3 scripts/acceptance/core_protocol_v2.py manifest procedures/core-protocol-v2.json <eval root> [<target project>]   (before the first run)
  py -3 scripts/acceptance/core_protocol_v2.py session  procedures/core-protocol-v2.json <eval root> <index> 8011 <target port>
  (stop both editors with stop_editor.py, relaunch, identity_check; every index 0 .. sessions - 1)
  py -3 scripts/acceptance/core_protocol_v2.py evaluate procedures/core-protocol-v2.json <eval root>
  ```
- **Core runtime scenario, protocol v1** (`procedures/core-protocol-v1.json`, kept with its FAIL; scenario
  `core_trace_bodies`, harness 2; every compared field of every frame identical to a reference run):
  ```
  py -3 scripts/acceptance/core_protocol.py manifest procedures/core-protocol-v1.json <eval root>   (before the first run)
  py -3 scripts/acceptance/core_protocol.py session  procedures/core-protocol-v1.json <eval root> s1 8011 <target port>
  (stop both editors with stop_editor.py, relaunch; repeat for s2, s3)
  py -3 scripts/acceptance/core_protocol.py evaluate procedures/core-protocol-v1.json <eval root>
  ```
  Diagnostics: `runtime_tests.py core_trace | core_trace_bodies | core_trace_seeded --repeat 3 [--only-reference |
  --only-target]`, then `scripts/acceptance/core_trace_first_divergence.py <run dir>/<scenario> [field ...]`.
- **D-12** (network replication), predeclared protocol `procedures/d12-protocol-v1.json`:
  ```
  py -3 scripts/acceptance/d12_protocol.py manifest procedures/d12-protocol-v1.json <eval root>     (before the first run)
  py -3 scripts/acceptance/d12_protocol.py session  procedures/d12-protocol-v1.json <eval root> s1 8011 <target port>
  (stop both editors with stop_editor.py, relaunch; repeat for s2, s3)
  py -3 scripts/acceptance/d12_protocol.py evaluate procedures/d12-protocol-v1.json <eval root>
  ```
  `session` and `evaluate` refuse a protocol or script whose sha256 differs from the manifest. A changed protocol is a
  new version with a new evaluation set; thresholds are never changed after target results are seen. Development used
  reference runs only (`run`, `metrics`, `calibrate`, `draft-protocol`). The `multiplayer` envelope of § 7 stays a
  diagnostic; its 2026-10-02 FAIL is kept on record.

## 8. Acceptance checks (requirement H)

```
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/pipeline/acceptance_checks.py" coverage <ProjectDir>
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/pipeline/acceptance_checks.py" references <ProjectDir> <port>
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/pipeline/acceptance_checks.py" config <ProjectDir>
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/pipeline/acceptance_checks.py" idempotence <ProjectDir> <uproject> <port>
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/acceptance/derived_data_check.py" <verify dir, build cache> <verify dir, new cache>   (§ 5)
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/pipeline/package_smoke.py" <ProjectDir>
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/acceptance/core_protocol_v4.py" evaluate "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/procedures/core-protocol-v4.json" <eval root>
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/acceptance/d12_protocol_v3.py" evaluate "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/procedures/d12-protocol-v3.json" <eval root>
```
`config`: every line of `Config/*.ini` comes from the bootstrap templates, the S17 spec sections (values checked) or a
section the editor writes on first launch (listed with its reason). `package_smoke.py` packages a staging copy
(`D:/ALSRecon/package-stage/<Project>`) whose `.uproject` omits the toolchain plugins, so the cook and the game run
without the bridge, MCP and GameFeatures. `--envelope` evaluates scenarios a project does not reproduce exactly (core:
ragdoll physics; multiplayer: network timing) against the reference's own run-to-run variation across sessions (original
records; acceptance uses the core v4 and D-12 v3 protocols, § 7b).
Fresh-session acceptance (requirement H): `procedures/acceptance-handoff.md`. `scripts/acceptance/prepare_h_workspace.py`
builds an isolated attempt (sparse checkout of the frozen commit, input bundle from `bootstrap_project.py make-bundle`,
the session's request, environment and permission settings, hashes), `run_h_session.py` starts the new headless
session, `audit_h_session.py` records and flags its tool calls.
`coverage`: every scope-manifest item accounted for (built PASS, retained source with the pinned sha256, input installed or
sanitized, level external package's actor/folder present in its level's recipe). `references`: no undeclared reference
(asset registry dependencies resolve to engine packages, pipeline outputs, level packages or declared inputs), no target
file naming the reference projects, no stray content file, no target file byte-identical to a pinned RECONSTRUCT asset.
`idempotence`: the whole pipeline run again skips every item and leaves every content/config file byte-identical.
`package_smoke.py`: BuildCookRun without the editor bridge, then the packaged game started with audio and checked (map,
ALS character possessed and grounded, the reconstructed ambient MetaSound held by an active audio component, no error
lines, screenshot, stays up); the archive's launcher starts the game as a child, so the whole process tree is stopped by
the launcher's id and no process of the archive may be left. It is a smoke test of the packaged target; it
does not compare packaged behaviour with the reference. The cook runs with the editors' DDC root
(`UE-LocalDataCachePath`, as `launch_editor.py`): with another root it shuts down the editors' zenserver, a running
editor restarts it on its own data dir, and the cook's oplog is gone before staging ("Failed reading oplog from Zen …
HTTP NotFound"). The result records any zenserver restart the cook still causes as an issue. UE 5.8 reaches an
auto-launched local zenserver only at `[::1]` (`ZenServerInterface.cpp`); on a host where TCP connections to `::1` are
refused (diagnosed 2026-10-03: WSAEACCES for every port and process, `D:/ALSRecon/evidence/package/diagnosis_20261003/`)
the cook and IoStore staging cannot reach it, so `package_smoke.py` passes the engine setting
`-NoZenAutoLaunch=127.0.0.1:8558` to UAT, the cooker and IoStore (project-scoped command-line options; no host setting is
changed); without a zenserver answering at `127.0.0.1:8558` (started by the running editors) the result is NOT ASSESSED.
The acceptance checks write `<ProjectDir>/Saved/ALSR/acceptance/<check>.json`, `package_smoke.py` writes
`D:/ALSRecon/evidence/package/<time>/result.json`; each with PASS, FAIL or NOT ASSESSED.

## 9. Projects that must not change

```
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/pipeline/source_guard.py" snapshot <name> <root>
py -3 "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/scripts/pipeline/source_guard.py" verify <name>
```
Snapshots live in `D:/ALSRecon/evidence/guard/` (`ALSRefactored` taken 2026-09-30T23:54).
