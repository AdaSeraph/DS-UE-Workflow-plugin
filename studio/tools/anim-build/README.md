# <STUDIO>/tools/anim-build — from an asset pack to a character animation system

Method: [`<STUDIO>/engine-reference/unreal/anim-architecture-method.md`](<STUDIO>/engine-reference/unreal/anim-architecture-method.md).
This folder holds the tooling for its stages.

| Stage | Folder | State |
|---|---|---|
| A intake + B profile | `intake/` | built; offline tests pass; run on real packs (see below) |
| C choose L2–L5 per layer | `intake/decide.py` | a draft table with the reason for each choice; the user signs it off |
| D build | `build/` | procedural branch (Locomotor + PBIK); motion-matching branch (PoseSearch + Chooser + MM ABP + L4); ALS-GASP upper-body overlay (v1): built and PIE-accepted on GASP assets; ALS branch (state machine + cycle blending, `build_als.py`): built from ALS's pack and PIE-accepted against ALS-Community's character |
| E accept (PIE) | `build/pie_test.py` | drives the pawn, judges the gait from recorded bone positions, keeps a screenshot |

## Unified `animloco_cli.py` Entrypoints (Port `8017`, Engine-Native `--force` Clean-Hub Rebuilds & `P0-1..P0-31` Gates)

Always use `D:\UE_5.8\Engine\Binaries\ThirdParty\Python3\Win64\python.exe` (or `py -X utf8`) on Windows and isolate `AnimLoco` editors to `--port 8017` (never default `8000`):

```bash
# 1. Stage pure clean-room RawInputs (0 BPs / 0 ABPs / 0 PoseSearch / 0 Choosers / 0 BlendSpaces)
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" export-raw --source uefn --port 8011
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" export-raw --source als --port 8012
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" export-raw --source gaspals-overlays --port 8013
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" export-raw --source gaspals-ragdoll --port 8013
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" import-raw --project D:\AnmationBP\AnimDistillCleanHub\AnimDistillCleanHub.uproject --port 8017

# 2. One-click clean-room build across Human/Dog/Fish x GASP/ALS/ALS-GASP + L_CleanDistillHub + WBP_CleanDistillHub (--force)
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" build-clean-hub --project D:\AnmationBP\AnimDistillCleanHub\AnimDistillCleanHub.uproject --port 8017 --target all --arch all --force

# Or single recipe / extension targets with --force & --params:
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" reconstruct --arch gasp --project <UPROJECT> --recipe <RECIPE.json> --pairing <PAIRING.json> --target-root /Game/_AnimBuild/Human_GASP --script <BUILDER.py> --force --port 8017
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" extend --arch als --project <UPROJECT> --target-root /Game/_AnimBuild/Human_ALS --spec "$DSH_UE_STUDIO_ROOT/tools/anim-build/recipes/extensions/als-slide.ext.json" --script <EXT_BUILDER.py> --force --port 8017

# 3. Execute live >=30Hz PIE Matrix (S01-S12 + S03d Mouse Sway + 4-view visual sheets), Gate 2/3/4 Audit, and Final P0-1..P0-31 Report
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" verify --run --mode clean-matrix --project D:\AnmationBP\AnimDistillCleanHub\AnimDistillCleanHub.uproject --port 8017
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" audit-clean-hub --project D:\AnmationBP\AnimDistillCleanHub\AnimDistillCleanHub.uproject --port 8017 --require-cold-boot
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" report-final --project D:\AnmationBP\AnimDistillCleanHub\AnimDistillCleanHub.uproject --doctor-rc 0
# Or run all verification gates end-to-end:
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" verify --run --mode full-gate --project D:\AnmationBP\AnimDistillCleanHub\AnimDistillCleanHub.uproject --port 8017
```

### Snapshot v4 Focused Remediation Workflow (`P0-28..31`, `S03d`, & Grounded Slide-Cancel Override)

- **`P0-28` (`Gate P0-G28`, `Human_GASP` mouse sway & VSM/bounds)**: Fixes `FootPlacement.PlantSettings.MaxExtensionRatio = 0.98`, removes the false `ActorYaw` teleport trigger (`gt_dy_tele`), re-enables `Enable_OrientationWarping` / `Enable_TurnInPlaceSteering` curve baking + dynamic `OrientationWarping.Alpha`/`WarpingSpace`, drives `DesiredFacing` from rate-limited `GetTransformTrajectorySampleAtTime(Trajectory, 0.50, false).Facing`, binds `CurrentAnimAsset`/`CurrentAnimAssetTime`/`AnimatedTargetTime = 0.5` on both `BlendStack` `Steering` nodes, restricts `bMMForceInterrupt` strictly to ground mode/state/gait transitions, restores `0.03s` override blend + `FastFeet+Root_Weight`, and verifies skeletal mesh bounds scale.
- **`P0-29` (`Gate P0-G29`, `Human_ALS` smooth `Slide -> Stand` + Zero-Regression `ALS` Guard)**: Replaces the 1-frame `40.5 cm` `CapsuleHalfHeight`/`Mesh.Z` snap in `als_native/stage4_extend_slide.py::StopSlide` with smooth `~0.20s` capsule/mesh/slope interpolation in `TickSlide` + `~0.26–0.28s` `Slide -> Moving/Idle` blend while keeping all existing `ALS` locomotion, TurnInPlace, traversal, overlays/IK, and ragdoll/getup untouched.
- **`P0-30` (`Gate P0-G30` / updated `Gate P0-G15`, Overrides `P0-15`)**: Pressing `SpaceBar` while `bIsSliding == true` on **`Human_GASP`**, **`Human_ALS`**, and **`Human_ALS-GASP`** cancels Slide cleanly into grounded **`Stand/Move`** (or `Crouch` if ceiling-blocked) **without** calling `Jump()`, entering `InAir`, or playing jump animations (`air == False`, `slide_canceled == True`, `jump_frames == 0`).
- **`P0-31` (`Gate P0-G31`, `S03d_Mouse_Sway_Small_And_Large`)**: Applies all `P0-28` fixes to both `gasp_native` and `als_gasp_native`, and evaluates Walk & Run with small (`±15°–35°`) and large (`±90°–180°`) mouse sway vs Round A (`8011`/`8013`) alongside 4-view visual PNG review.
- **R4 `MotionMatching` `BoundGraph` `IsNodeRootSet()` & Subgraph Shadowing Rules**:
  - **Subgraph Shadowing**: Before building `bs_graph` inside `AnimGraphNode_MotionMatching_*`, rename stale `AnimGraphNode_MotionMatching_*.AnimationBlendStackGraph_0` subgraphs and delete non-default nodes so UE does not bind a shadowed empty subgraph.
  - **Mandatory `disconnect_pin` (`IsNodeRootSet()`)**: You **MUST** call `disconnect_pin` on `BlendStackResult.Result` and `BlendStackInput.Pose` before wiring `OrientationWarping -> ResetRoot -> Steering -> ComponentToLocal -> Result`; otherwise `UAnimGraphNode_BlendStackResult::IsNodeRootSet()` returns `false` and UE silently discards the entire `BoundGraph` at compile time, locking `WorldRootYaw == 0.0°`.
  - **Wildcard & Array Pin Resolution**: Use `FUNC KismetArrayLibrary::Array_Contains` (`K2Node_CallArrayFunction`) + `Cast To AnimSequenceBase` + `connect_nodes` (`TryCreateConnection` with `NodeGuid`s) so wildcard pins resolve cleanly without K2 compile warnings.
- **R4 Recipe/Builder/Verifier Parameterization**:
  - `PoseSearch` biases: `Stand_Walk_Loops`, `Stand_Run_Loops`, `Stand_Sprint_Loops`, `Crouch_Walk_Loops` `continuing_pose_cost_bias = -0.12`; `Slide_Exit_*` `-0.50`.
  - `BlendStack` warping/steering: `OrientationWarping.TargetTime = 0.8`; `Steering_Moving` (`ProceduralTargetTime = 0.2`, `AnimatedTargetTime = 2.0`, `DisableSteeringBelowSpeed = 10.0`, `BlendOption = Linear`).
  - `ALS` Slide exit recovery: `InterpSpeed = 10.5` (`~0.18–0.22s` `CapsuleHalfHeight` / `Mesh.Z` / `SlideSlopeAlpha` interpolation).
  - Verifier shader pre-warm: `class_prewarm_overlays` (`12` steps before `S02_`) to pre-compile prop shaders before `S11`.

```bash
# Focused Snapshot v4 human rebuild + verification (--only / --mode snapshot-v4):
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" build-clean-hub --project D:\AnmationBP\AnimDistillCleanHub\AnimDistillCleanHub.uproject --port 8017 --target human --arch all --force
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" verify --run --mode snapshot-v4 --only Human_GASP,Human_ALS,Human_ALS-GASP --project D:\AnmationBP\AnimDistillCleanHub\AnimDistillCleanHub.uproject --port 8017
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" report-final --mode snapshot-v4 --project D:\AnmationBP\AnimDistillCleanHub\AnimDistillCleanHub.uproject --doctor-rc 0
```

Use `--dry-run` on any of the above commands to inspect the exact resolved `PARAMS`, `--may-write` scope, and script invocation order offline without launching Unreal Editor.

## build/ — procedural branch (no locomotion clips, any number of legs)

```bash
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/build_procedural.py" <intake> <skeleton> --folder /Game/_AnimBuild/<N> --name <N>   # Control Rig + ABP
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/build_character.py" <intake> <skeleton> --folder /Game/_AnimBuild/<N> --name <N> --anim-class <ABP_C>
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/compare_rigs.py" <reference CR> /Game/_AnimBuild/<N>/CR_<N>      # optional, against a hand-made rig
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/pie_test.py" <intake> <skeleton> --level /Game/_AnimBuild/<N>/L_<N> --out <dir>
```

Writes only under `/Game/_AnimBuild/`; `mcp_client.Editor.run(may_write=...)` fails the call if any other package is
saved or dirtied. Result on the GASP Mech (2026-11-04):

| Check | Epic `CR_Walker` / `BP_Walker` | built from the profile |
|---|---|---|
| structure (execution order, root control, pelvis, foot sets, PBIK root and effectors, data links) | — | identical (`compare_rigs.py`: MATCH) |
| tuning | rear phase 0.65, StepHeight 100, Bob 20 / stiffness 90, LeadAmount 5 | 0.25, 96.5, 19.3 / 40, 2.0: derived from size, listed by `compare_rigs.py` |
| PIE: each foot planted / swinging, plants in 9 s | 46-51 % / 40-47 %, 11-13 | 45-47 % / 50-54 %, 11-15 |

`pie_test.py` was checked both ways: Epic's level passes, and the first build (whose rig did nothing) failed with
every foot "planted 0 %, swinging 100 %". Swapping parts located the fault: our character with Epic's ABP passed,
our ABP with Epic's rig passed, so the rig was at fault.

**Proxy bones must be added by a construction graph.** Bones placed in the rig's static hierarchy are gone in the
rig the AnimBP runs: Locomotor then drives nothing, with no warning anywhere. `CR_Walker` adds its proxies with
`HierarchyAddBone` in its construction graph; `locomotor_editor.py` does the same.

**Setting the rig class on an AnimGraph Control Rig node (5.8):** `ControlRigClass` is deprecated (writing it
raises), and the new `ControlRigAssetReference.BlueprintRigClass` is not visible to Python. Import it as text:
`s = node.get_editor_property("node"); s.import_text('(ControlRigAssetReference=(BlueprintRigClass="<class path>"))');
node.set_editor_property("node", s)`. The node itself: VibeUE `BlueprintService.create_node_by_key(abp, "AnimGraph",
"NODE AnimGraphNode_ControlRig")` and `AnimGraphService.connect_to_output_pose`.

Other traps: `unreal.Rotator(a, b, c)` is (roll, pitch, yaw): pass keywords. A rig loaded in the session cannot be
deleted (`delete_loaded_asset` and garbage collection do not free it) and clearing its hierarchy in place crashed
5.8.4: rebuild after an editor restart, or under another `--name`.

## intake/

| File | Runs | Does |
|---|---|---|
| `intake.py` | locally | Drives the run; prints `INTAKE RESULT DONE / PARTLY DONE / NOT DONE` |
| `editor_side.py` | inside the editor (sent over Epic's MCP `execute_python_code`, `auto_save: false`) | Reads skeletons (bones, parents via `SkeletonModifier` on a mesh that uses the skeleton, reference pose), then every `AnimSequence`: length, root motion, curves, notifies, and component-space tracks of the key bones |
| `profile_rig.py` | offline | L0: finds legs, arms, spine, neck/head, tail and helper chains **from geometry**; forward/right axes; foot sets for a procedural locomotor. Bone names only cross-check |
| `classify_anims.py` | offline | L1: labels each clip (capability, role, gait, direction) from motion and from its name; disagreements are flagged, not overridden |
| `report.py` | offline | Coverage per L3 choice (motion matching / state machine / procedural) and per requested capability |
| `agreement.py` | offline | On a pack with trusted names: how often motion alone gives the same role and capability |

```bash
# editor running with -ModelContextProtocolStartServer -ModelContextProtocolPort=8000
MSYS_NO_PATHCONV=1 python "$DSH_UE_STUDIO_ROOT/tools/anim-build/intake/intake.py" --roots "/Game/MyPack" --out D:/work/intake --need jump,roll,slide,combat
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/intake/intake.py" --offline D:/work/intake --need jump,roll    # rerun B only
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/tests/test_intake.py"
```

Output in `--out`: `skeletons.json`, `anims_*.json` (raw), `profiles.json`, `manifest.json`, `report.md`.
Raw output is L0 material under the asset's licence: never commit it.

## Measured on real assets (UE 5.8.4, 2026-11-04)

| Rig | Profile from geometry | Checked against |
|---|---|---|
| UE5 Manny (`SK_Mannequin`) | 2 legs thigh→foot, 2 arms clavicle→hand, spine_01→05, head, 4 helpers; sides agree with names | bone names |
| UEFN Mannequin (91 bones) | same; the `calf_twist_01` leaf near the ankle no longer splits the leg | bone names |
| GASP Mech (`SK_Mech`, 152 bones, pistons, cables, a turret) | pelvis `base`; feet `foot_fr_01_l/r`, `foot_bk_01_l/r` in a front and a rear set | Epic's own `CR_Walker`: PBIK root `base`, the same four effectors, the same two foot sets (Epic's rear phase offset 0.65, ours a 0.25 default) |

Labels from **motion alone** on GASP's 1879 UEFN clips, scored against their (well-formed) names with
`intake/agreement.py`: **73 % of roles, 85 % of capabilities**. Loops, stops and pivots 100 %, landings 85 %,
paths 77 %, starts 74 %; weak on traversal 47 %, slides 45 %, attacks 8 % (takedowns and tackles move
like starts and jumps). Names win when present; on a pack with meaningless names expect those rates and
read the flagged list.

## build/ — motion-matching branch, data layer (PoseSearch from nothing but animations)

A new project has animations and no PoseSearch assets. UE 5.8 keeps three things out of Python's reach: the schema
and database factories only create after a picker dialog (an unattended editor cancels it), and a database's
animation list (`DatabaseAnimationAssets`, `AddAnimationAsset`) and its index build are C++-only. The
**`plugin/AnimBuildEditor`** plugin (editor module) exposes them (`CreateSchemaAsset`, `CreateDatabaseAsset`,
`ClearDatabaseAnimations`, `AddDatabaseAnimation`, `BuildDatabaseIndex` (waits, returns the pose count),
`DescribeDatabaseAnimations`). Copy it to `<Project>/Plugins/` and build the editor target once.

```bash
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/build_posesearch.py" <intake> <skeleton> --folder /Game/_AnimBuild/<N> --name <N>        [--reference "Neutral=<db prefix>,Relaxed=<db prefix>"]
```

- Schema from the rig profile: trajectory samples (GASP's measured default: -0.05 s PositionXY, 0 s FacingXY+VelocityXY,
  0.35 / 0.7 s FacingXY+PositionXY(+VelocityXY), 1.0 s VelocityDirection), foot position + velocity for each leg end,
  pelvis heading on the profile's forward axis.
- One database per *style × stance × gait × role* from the manifest; `path` clips go with pivots (GASP does the same).
  The style is detected per pack (`classify_anims.detect_style`: a name-token position with a few large non-gait,
  non-direction values; GASP: Neutral / Relaxed); a pack without one gets no style level.
- Every database is indexed; `POSESEARCH RESULT DONE` needs every index to hold poses.

Measured on GASP's UEFN clips (2026-11-04): 51 databases, 156 840 poses, all indexed. Against GASP's own Dense
(Neutral) databases, by asset membership: **recall 90 %, precision 85 %**; starts, stops and sprint groups match
exactly, pivots 100 % / 85-89 %, loops 60-67 % recall. Against the Relaxed set: 47 % / 15 %, because GASP files
Relaxed turns as separate Spins databases and its Relaxed crouch databases use other clips: an authoring choice, not
something the clips show.

## build/ — motion-matching branch, animation layer

```bash
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/build_posesearch.py" <intake> <skeleton> --folder /Game/_AnimBuild/<N> --name <N> --combine Neutral_Stand
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/build_mm.py" <intake> <skeleton> --folder /Game/_AnimBuild/<N> --name <N> --database /Game/_AnimBuild/<N>/PSD_<N>_Neutral_Stand_Locomotion
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/build_character.py" <intake> <skeleton> --folder /Game/_AnimBuild/<N> --name <N> --anim-class /Game/_AnimBuild/<N>/ABP_<N>.ABP_<N>_C
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/pie_test.py" <intake> <skeleton> --level /Game/_AnimBuild/<N>/L_<N> --out <dir>
```

AnimGraph: Motion Matching (one database) -> Pose History (`bGenerateTrajectory`: the trajectory comes from the movement
component, so no event graph) -> Output Pose; the history collects the schema's bones (leg ends + pelvis, from the
profile). `--combine` puts every group under a prefix into one database, because the node's `Database` is a single
asset; switching databases by state is the Chooser's job (next step).

Measured on GASP's UEFN clips (2026-11-04): combined Neutral/Stand database 503 clips, 44 859 poses. PIE: the character
walks 14 m in 9 s with each foot planted 35-37 % and swinging 47-50 %, 9-17 plants. Negative control: the same
character with an ABP that outputs the reference pose FAILS ("planted 0 %, swinging 100 %").

Traps: the MM node's `Database` is an exposed pin whose default overrides the struct value: set it with
`BlueprintService.set_node_pin_value`. `bUseInertialBlend` needs an Inertialization node downstream; the builder leaves it off.

## build/ — motion-matching branch, database Chooser

```bash
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/build_chooser.py" <intake> <skeleton> --folder /Game/_AnimBuild/<N> --name <N> --prefix Neutral_Stand
```

The plugin's runtime module adds `UAnimBuildMotionMatchingAnimInstance`: each update it computes `Speed2D`, `bIsMoving`
(acceleration present), `bIsStarting`, `bIsPivoting` from the movement component, evaluates `DatabaseChooser` with itself
as context and calls `SetDatabasesToSearch` on the graph's Motion Matching nodes, which is GASP's `Update_MotionMatching`
without a Blueprint graph. The editor module's `UAnimBuildChooserLibrary` builds the table (context, float-range and
bool columns bound by property name, asset rows), which Python cannot reach. `build_chooser.py` writes rows from the
groups: no input and slow -> Idles + TurnInPlace; no input in a gait's band -> Stops; input in a band -> Loops (+ Starts
when starting, + Pivots when pivoting). Gait bands come from the loops' measured speeds (GASP UEFN: walk 180, run 350,
sprint 700 cm/s, close to the CMC speeds GASP's Blueprints set) with boundaries at the midpoints. The ABP is reparented
to the anim instance.

PIE (`pie_test.py` now also records `ChosenDatabases` per frame and checks the phases), GASP UEFN clips, 2026-11-04:

| Run | Feet planted / plants | Chooser phases |
|---|---|---|
| built, walk 214 cm/s | 34-38 % / 11-12 | Idles -> Walk_Starts -> Walk_Loops -> Walk_Stops -> Idles: all 5 checks pass. **PASS** |
| built, run 350 cm/s | 10-15 % / 29-33 | Idles -> Run_Loops -> Stops -> Idles. **FAIL** on foot contact |
| GASP's `SandboxCharacter_CMC`, ~346 cm/s (reference level `/Game/_AnimBuild/GaspRef/L_GaspRefCMC`) | 18-19 % / 13-15 | — . PASS, barely |

At run speed GASP also plants less, but our build slides more: GASP corrects code-driven displacement with stride and
orientation warping and foot placement (the method's L4), which is not built yet. The test stands at the start
for 1.5 s: without it a PIE start-up hitch swallowed the 0.1 s start phase.

## build/ — motion-matching branch, L4 stride warping

```bash
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/build_mm.py" <intake> <skeleton> --folder /Game/_AnimBuild/<N> --name <N>L4 --database <PSD> --warping
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/build_chooser.py" <intake> <skeleton> --folder /Game/_AnimBuild/<N> --name <N>L4 --db-name <N> --prefix Neutral_Stand
```

AnimGraph: Motion Matching -> Local To Component -> Stride Warping -> Component To Local -> Pose History -> Output (the
history records the corrected pose). Stride Warping runs in Graph mode (stride scale = locomotion speed / root-motion
speed); `UAnimBuildMotionMatchingAnimInstance` writes `Speed2D` into each stride-warping node's `LocomotionSpeed` every
update, so no pin binding is needed. Bones from the profile (`build_mm.stride_setup`): each leg's thigh and FK foot,
its IK foot = the helper bone sitting on the FK foot in the reference pose, the IK root = that bone's parent. A rig
with no IK foot bones (the Mech) is refused: it uses the procedural branch.

PIE, GASP UEFN clips (2026-11-04), same chooser:

| Speed | without stride warping | with | GASP's `SandboxCharacter_CMC` |
|---|---|---|---|
| walk 214 cm/s | 34-38 % planted, PASS | 33-41 %, PASS | — |
| run 350 cm/s | 10-15 %, FAIL | **21-24 %, PASS** | 18-19 % (~346 cm/s), PASS |

## build/ — L4 orientation warping and foot placement

```bash
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/build_mm.py" <intake> <skeleton> --folder ... --name <N> --database <PSD> --warping --orientation --foot-placement
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/pie_test.py" <intake> <skeleton> --level ... --out <dir> --strafe     # facing locked: forward / right / back
```

Component-space chain: Orientation Warping (Graph; spine = the profile's spine chain; the anim instance writes the
velocity into `LocomotionDirection`) -> Stride Warping -> Foot Placement (`PlantSpeedMode=Graph`; per leg: FK foot,
IK foot, ball = the leg's tip, bones in limb from the chain). The PIE driver now records capsule yaw and pelvis yaw.

What the tests show (GASP UEFN clips, run speed 350 cm/s, 2026-11-04):

| Database | ABP | straight run | strafe | pelvis turn when strafing right |
|---|---|---|---|---|
| full Neutral/Stand (8 directions) | stride warping only | 18-27 % planted, PASS | 18-22 %, PASS | — |
| full Neutral/Stand | + orientation + foot placement | 21-24 %, PASS | 18-23 %, PASS | — |
| forward clips only (38) | stride warping only | — | 9-12 %, FAIL | 68° |
| forward clips only | + orientation + foot placement | — | 7-14 %, FAIL | **97°** (ideal 90°) |

- Orientation warping works: it turns the lower body toward the movement (+29° on forward-only data). On GASP's
  8-direction data there is little left to correct (swing direction already within ~2° of the movement).
- It does not rescue missing data: strafing on forward-only clips still slides, and backwards both ABPs turn only
  50-60°, nowhere near 180°. A pack without side/back clips needs them, or a procedural layer.
- Foot placement shows no measurable effect on the flat test floor; its job (uneven ground, plant locking) needs a
  slope / step test that does not exist yet.
- The foot-contact and swing-direction metrics do not separate these nodes; pelvis yaw relative to the capsule does.

## PIE continuity check (added after a visual review caught what the gait check missed)

The first gait check only asked whether each foot alternates planted / swinging and stays within its leg's reach. A
character whose body drifts away from the capsule and snaps back passes that: the feet still alternate. The user saw
exactly that ("位置回正", not continuous motion) on a run the tool had passed. `pie_test.py` now also scores
continuity from the same recording, with thresholds scaled by pelvis height and calibrated on GASP's own
`SandboxCharacter_CMC` (0 on every count): pelvis moving against the capsule (> 1.6 x pelvis height per second),
snap-backs (pelvis offset collapsing by > 0.16 x pelvis height within 5 frames), pelvis heading jumping (> 10° in a frame AND
> 600°/s relative to the capsule, heading from the hip line: the pelvis bone's Euler yaw flips, and a fixed
per-frame angle flagged long frames; GASP's own pelvis peaks at ~270°/s), feet faster than any swing (> 3 x body speed + 6.5 x pelvis height per second). Pass: no
snap-back, no yaw jump, at most 0.5 % of frames with a pelvis jump or a foot teleport. `--no-continuity` for the
procedural branch (its pelvis leads the capsule by design; Epic's own Walker scores like a failure).
`--rejudge <track.json>` re-scores a recording without PIE.

Recorded runs re-scored (GASP UEFN clips, 2026-11-04):

| Run | snap-backs | foot teleports | was | now |
|---|---|---|---|---|
| first MM build (one database, no warping), walk | 15 | 29 | PASS | **FAIL** |
| + Chooser, walk | 0 | 0 | PASS | PASS |
| + stride warping, run | 0 | 3 (0.2 %) | PASS | PASS |
| + orientation warping + foot placement, run / strafe | 0 | 6 (0.57 %) | PASS | **FAIL** (just over 0.5 %) |
| forward-only database, strafe | 108 | 34 | FAIL | FAIL |
| GASP `SandboxCharacter_CMC` | 0 | 0 | PASS | PASS |

So the reliable configuration today is Chooser + stride warping. The foot-placement build adds small foot pops;
its settings (plant locking, interpolation) are untuned.

## L4 tuning (2026-11-04)

The foot "teleports" were not foot placement: they came from **stride warping on the first frames of a start**, where
the clip's root-motion speed is near 0 and stride scale = locomotion speed / root-motion speed explodes (feet thrown
~1 m in one frame, also in the stride-only build). GASP's CMC ABP has no stride warping at all (orientation warping
with a per-clip `Enable_Warping` curve, offset root bone, foot placement). Fixes in `build_mm.py`:

- `StrideScaleModifier`: clamp 0.6-1.4, interpolated (5 up / 15 down).
- Foot placement gets GASP's `PlantSettings_Default`, `InterpolationSettings_Default`, pelvis and trace settings
  (Graph plant-speed mode kept: a generic pack has no `contact_l/r` curves; GASP's 1342 UEFN clips do).

Continuity metric fixes found while tuning (each calibrated on GASP's own CMC character, which scores 0):
pelvis heading is taken from the hip line, not the pelvis bone's Euler yaw (it flips), a heading jump is > 15° in
one frame, and the first 0.25 s after spawn is skipped (our builds turn the pelvis ~40° on the spawn frame;
GASP's does not, recorded as a known difference).

| Build | walk | run 350 | strafe 350 | 15° ramp + steps level (`--ground`) |
|---|---|---|---|---|
| GASP `SandboxCharacter_CMC` | — | continuity 0/0/0/0, PASS | — | not run (the editor crashed while duplicating the level) |
| stride warping only (L4) | — | — | — | feet within 2-5 cm (median 2.5, 90 % 4.6), 4 foot teleports, PASS |
| orientation + stride (clamped) + foot placement (L4c) | 0/0/0/0, PASS | 0/0/0/0, PASS | 0/0/0/0, PASS | flat and top 0.7-0.8 cm, **ramp: feet sink ~15 cm**, FAIL |

So on flat ground the tuned build is as continuous as GASP's, but foot placement sinks the feet into a 15° ramp; the
stride-only build stays within 5 cm there. Not explained yet: candidates are the trace channel / sweep against the
ramp's collision and the missing Offset Root Bone stage GASP runs before it. The steps were not reached in the 9 s
route.

## L4 on uneven ground: the working configuration (2026-11-04)

Investigated against GASP's own CMC character on the same 15° ramp + steps level (built from scratch with
`build/levels/slope_level_editor.py`; GASP keeps planted feet at median 1.2 cm, 90 % 3.3 cm from the surface):

1. Foot placement sank the feet ~15 cm into the ramp. Capping `MaxGroundPenetration` (20 -> 2 cm) and planting from
   GASP's contact curves (`Remap Curves` `contact=(1-contact)*100`, `PlantSpeedMode=Manual`, built automatically when
   the pack has `contact_l/r` curves) did not change it.
2. The cause: **no Leg IK after foot placement.** Warping and foot placement move the IK foot bones and the pelvis;
   GASP's chain then runs Leg IK (SoftPercentLength 0.99, 12 iterations). Without it the pelvis was lowered and the
   FK feet followed it into the ramp. `mm_abp_editor.py` now always ends the component-space chain with Leg IK; the
   knee hinge axis comes from the rig (`build_mm.hinge_axis`: normal of the thigh-knee-foot plane in the knee bone's
   frame; UEFN: Z, the value GASP sets by hand).
3. With Leg IK, stride warping **and** foot placement together drift the pelvis ~1 m away from the capsule and snap it
   back once the character stops (each alone with Leg IK is fine). GASP's CMC ABP has no stride warping.

| Build | walk | run 350 | strafe 350 | ramp + top + steps (`--ground --long`) |
|---|---|---|---|---|
| stride warping only, no Leg IK (L4) | — | — | — | median 2.5 / 90 % 4.6 cm, 4 foot teleports, PASS |
| orientation + stride + foot placement, no Leg IK (L4c) | PASS | PASS | PASS | ramp: feet sink ~15 cm, FAIL |
| + Leg IK (L4f) | FAIL: drifts ~1 m when stopped | — | — | FAIL: same drift |
| **orientation + foot placement (contact curves) + Leg IK, no stride (L4j)** | **PASS, all 0** | **PASS** | **PASS** | **PASS, 0.7 / 5.2 cm** |

So the default for a pack with IK foot bones is GASP's own shape: `--warping --orientation --foot-placement --no-stride`.
Stride warping stays available for builds without foot placement. On the steps L4j is weaker than on the ramp
(median 7.6 cm, 14 of 47 planted samples above 9 cm); GASP's run crossed the steps too fast to compare (1 sample).

The heading-jump score was corrected again on this data: a jump is now > 10° in a frame **and** > 600°/s. The two
"jumps" L4j's strafe showed were 279 and 254°/s inside 49 and 73 ms frames, the same rate as GASP's own pelvis.
`--rejudge` now applies `--long` / `--strafe` / `--ground` before scoring.

## build/ — ALS-GASP upper-body overlay, v1 (2026-11-04)

```bash
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/build_mm.py" <intake> <skeleton> ... --warping --orientation --foot-placement --no-stride        --overlay "<AnimSequence path>@<time s>" [--overlay-weight 1.0]
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/pie_test.py" ... --overlay-check "<AnimSequence path>@<time s>"
```

Layered Blend Per Bone right after Motion Matching: base = locomotion, blend pose = the overlay frame (Sequence
Evaluator), one branch at the profile's spine start with depth 0 (spine, head, arms), mesh-space rotation blend, as
ALS / GASPALS blend each part; legs and pelvis keep locomotion (the method's default, §3.3). Curves stay the
locomotion's (`CurveBlendOption=UseBasePose`): the default took the overlay frame's `contact_l/r` and foot placement
then planted at the wrong times (run: planted 16-18 % -> 9-14 %, reproducible).

`--overlay-check`: each hand's offset from the pelvis, in the actor's frame, must stay within 0.15 x pelvis height
of the overlay frame's (read from the intake's sampled tracks). Test overlay: a hands-raised frame picked from the
pack (`M_Neutral_Traversal_Climb_Start_2_5_stand_F_Rfoot` at 0.74 s; GASP has no carry/aim overlays).

| Run | without overlay | with overlay |
|---|---|---|
| walk 214 | hands 111.5 cm from the overlay pose: FAIL (as it should) | **2.2 cm, gait and continuity as without: PASS** |
| run 350 | — | 3.9 cm, planted 17-18 %, PASS |
| strafe 350 | — | 3.4 cm, PASS |
| ramp + steps, long route | — | 2.1 cm, ground 0.7 / 6.5 cm; continuity 2 of 3 runs PASS |

Not yet (ALS's full algorithm, `gasp/gaspals-overlay-5.8.md` §3): per-part weights from `Layering_*` curves (needs
cached poses and one blend per part), the additive "overlay + locomotion delta" that keeps arm swing, the arm
mesh-space / local-space pair, hand IK to a prop.

## Stop drift: a classification fault, not a missing node (2026-11-05)

Symptom, in the overlay and the no-overlay build alike: in about 1 of 3 runs the pelvis drifted up to ~1 m once the
character stood still, and snapped back (the chooser picks Idles + TurnInPlace).

The first suspect was GASP's Offset Root Bone, which L4 lacked. It was not the cause. With the root bone recorded
too (`pie_test.py` now records the root's world and component-space position and the mesh component), the mesh
stayed on the capsule, the pelvis stayed on the root, and **the root bone itself** walked up to exactly 100 cm away
in component space. The clips: 12 `M_Neutral_avoid_idle_move_0_6m/1_0m_*`, named "idle", **root motion disabled**, the
root track travelling 60 / 100 cm. Nothing extracts that root, so the mesh walks off the capsule, and the next
selection snaps it back. GASP's own Idles database does not use them.

Fix, in the classifier (L1): a clip whose root travels more than 0.15 x height while root motion is disabled, and
that is not in place, gets `other/root_motion_disabled` with a flag ("enable root motion to use it"). Poses and
in-place clips are not affected. On the GASP pack it catches 17 clips: the 12 avoid clips, both
`Jump_F_Land_Roll`, two `LookAtPOI_test_*` loops, one crouch path. Regression test in `tests/test_intake.py`,
seen failing on the old classifier (`idle`).

| After re-classifying and rebuilding the databases | slope + steps, long, x3 | flat x3 | strafe x3 |
|---|---|---|---|
| L4j (no Offset Root Bone) | PASS, all 0, max offset 5-7 cm | — | PASS, all 0, 8-9 cm |
| L4k (+ Offset Root Bone) | PASS, all 0, 5-6 cm | PASS (1-2 jumps, 5-6 foot teleports, under the 0.5 % limit), 8-13 cm | PASS, all 0, 8 cm |

Before the fix, L4k still drifted: flat / strafe failed 3 of 6 runs, up to 113 cm.

`--offset-root` stays as an option: GASP's Offset Root Bone (translation radius = the cvar
`DDCvar.OffsetRootBone.TranslationRadius`, default **0**, so only rotation is offset; `RotationMode=Accumulate`). Its
translation mode, halflife and velocity clamp follow GASP's bound functions: moving on ground Interpolate / 0.3 s /
clamp on, otherwise Release / 0.1 s. `UAnimBuildMotionMatchingAnimInstance` switches them each update. The builder marks them
always dynamic (`UAnimBuildGraphLibrary.SetAlwaysDynamicProperties`): a folded node property lives in constant class
data, and a write to the node struct is ignored. Orientation warping then runs in `RootBoneTransform` space. These
tests do not exercise it (no camera-driven turn in place). A 30 cm radius made it worse: the pelvis slid ~1.6 m/s
against the capsule on every turn and stop. It also costs foot teleports on flat: with rotation Accumulate the
mesh turns only by the clip's root rotation, so when the capsule turned 90 degrees to face the movement the lower body
was warped across and the feet jumped (5-6 per flat run; L4j: 0). The L5 builds below leave it off.

## build/ — L5 actions: jump and attack (2026-11-05)

```bash
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/build_posesearch.py" <intake> <skeleton> --folder ... --name <db>   # + jump / land databases
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/build_mm.py" <intake> <skeleton> ... --warping --orientation --foot-placement --no-stride --slot
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/build_chooser.py" <intake> <skeleton> --folder ... --name <N> --db-name <db> --prefix Neutral_Stand
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/build_attack.py" <intake> <skeleton> --folder ... --name <N>      # -> <intake>/attack_<N>.json
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/pie_test.py" ... --jump
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/pie_test.py" ... --attack <intake>/attack_<N>.json
```

**Jump (GASP's shape).** Databases from the intake's jump clips: `<style>_Stand_Jumps` (take-offs, the fall loop;
reselection allowed, as GASP's), `_Jumps_Far` (sprint take-offs), `_<Idle|Walk|Run|Sprint>_Lands_<Light|Heavy>`
(weight from the name: heavy / stumble). Against GASP's PSD_Dense_*: every Lands group 80-100 % precision, 100 %
recall. `UAnimBuildMotionMatchingAnimInstance` adds `bIsInAir` and `bJustLandedLight / Heavy` (held 0.3 s; heavy
from a downward speed of 500 cm/s, GASP's declared threshold); the chooser gets three columns: locomotion rows need
ground and no recent landing, the InAir row offers only Jumps, the landed rows only the Lands of the gait landed into.
The search is interrupted on take-off and on touch-down only. Interrupting when the hold ended too cut the landing
clip and snapped the pelvis ~25 cm back in 40 ms; `DoNotInterrupt` already lets a clip whose database left the set
play out.

**Attack (montages on DefaultSlot).** `build_attack.py` picks two attacker clips: the one that travels least and
the one that travels most. It builds one AnimMontage each (blend 0.2 / 0.25 s). The ABP gets a Slot in GASP's place
relative to warping: orientation warping runs on the locomotion only, then C2L -> **Slot** -> L2C -> foot placement
-> Leg IK. With the Slot before warping, warping bent a root-motion tackle (8-13 cm pelvis pops). Fading warping's
alpha out for the montage instead left its smoothed angle stale, and it turned the pelvis 30 degrees in one frame on
blend-out. The ABP's RootMotionFromMontagesOnly lets the montage own the displacement while it plays (L2 switches).

What the attack step taught (each found by a failing PIE run, each fixed at its level):

| Fault in PIE | Cause | Fix |
|---|---|---|
| 26-80 degree pelvis turn in one frame on blend-out, 2-4 of 4 runs | `M_relaxed_ragdoll_tackle_*` **end lying** (pelvis 9 / -44 cm above the feet, spun ~175 degrees): blending them out to a walk spins the pelvis in 0.25 s. GASP's own run of it never reached that part | L1: `ends_standing` feature; combat / roll clips that end off their feet are flagged terminal, and the attack picker skips them |
| victim clips labelled attack | paired interactions `_A` / `_V` | L1: `pair_interactions`: `_V` -> hit_react, each half names its partner |
| feet springing back at 6-7 m/s at montage start / end (12-26 per run) | the takedown has no contact curves: blending its 0s in and out made foot placement plant at the wrong moments | L5: a clip missing the contact curves foot placement reads gets a copy under `/Game/_AnimBuild/` with them computed from its own foot motion (`AS_<N>_<clip>`); the montage uses the copy |

Tried and not needed (L5e passes without them, so they are not in): pausing the motion-matching search under a
full-weight montage, and the Slot's `bAlwaysUpdateSourcePose`.

PIE acceptance, `--attack`: each montage must start on time and play its length. Hands within 0.15 x pelvis height
of the clip, offsets from the pelvis in the clip root's frame, at the montage's own time. The capsule must travel what
the clip's root travels (within 30 cm / 30 %), and locomotion must resume. `--jump`: four presses (walking forward,
walking left, standing). Each must take off, keep Jumps for >= 90 % of the flight, reach Lands, then locomotion.
Capsule and feet must rise together.

Continuity rules calibrated on GASP's own character doing the same (it scores 0 / passes):
- **Flight and landing:** the pelvis-vs-capsule limit is 3 x pelvis height (GASP peaks at 2.4 x after take-off).
- **During a montage (+0.5 s):** a pop is one frame stepping more than 0.08 x pelvis height (GASP's largest: 4 cm).
  The speed limit doesn't apply here: the clip moves the pelvis, and `judge_attack` checks the pose.
- **PIE hitches:** snap windows and chooser phases no longer span a hitch (a 0.4 s gap compared two unrelated poses).

| L5e (orientation warping + foot placement + Leg IK + Slot) | result |
|---|---|
| attack x4 (shove in place, takedown 616 cm of root motion) | PASS 4/4: hands 0.6-0.8 / 1.2-1.7 cm from the clips, capsule 0 / 658-662 cm, continuity 0-1 |
| jump x2 (4 jumps each) | PASS: air 0.86 s, capsule up 81-86 cm, feet with it, Jumps 100 % of each flight, Lands, back |
| flat / strafe / slope + steps | PASS, all 0 (slope: median 0.9 cm, 90 % 6.7 cm) |

## build/ — ALS-GASP full layering (2026-11-06)

```bash
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/build_overlays.py" <intake> <skeleton> --folder /Game/_AnimBuild/<N> --name <N> \
       [--pose "<AnimSequence>@<t>" ...] [--base "<AnimSequence>@<t>"]          # -> <intake>/overlays_<N>.json
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/build_mm.py" <intake> <skeleton> ... --warping --orientation --foot-placement --no-stride --slot \
       --layering <intake>/overlays_<N>.json [--layering-overlay <pose name>]
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/pie_test.py" ... --layering-check <intake>/overlays_<N>.json [--layering-overlay <name>] \
       [--overlay-switch <name>@<t>] [--aim-yaw <deg> [--aim-input]] [--aim-stand] [--jump-release] [--pivot [--pivot-at <s>]] [--gait run|sprint] [--crouch] [--aim-mode]
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/build_character.py" <intake> <skeleton> --folder /Game/_AnimBuild/<N> --name <N> \
       --anim-class <ABP class> --overlays <intake>/overlays_<N>.json [--update]
```

**Playable by hand.** Built characters derive from `AAnimBuildCharacter` (plugin, runtime module), which makes its
Enhanced Input actions and mapping context in code at possession, so no input assets are written: WASD / left stick
move, mouse / right stick look, Space / A jump, E / Q (shoulders) next / previous overlay from `--overlays`, F overlay
on / off, right mouse / left trigger held aims; the keys and the current overlay are printed on screen. Until
2026-11-07 the character was a bare `Character` with no input at all: every PIE check pushed `AddMovementInput` from
Python, so none of them could catch it. `GetMappedKeys(action)` and `InjectInput(action, value)` let a PIE script go
through the real mapping context (checked: every key maps; W 2 s -> 421 cm, E switches the overlay, right mouse sets
and clears `bAim`, Space jumps 90 cm, mouse turns the view). `--update` reparents an existing build's character.

**Props.** `--prop <word>=<mesh>@<socket>` gives every overlay whose name has a word starting with `<word>` a mesh
on a socket of the character mesh; the character swaps it with the overlay (`OverlayProps`, `PropStatic` /
`PropSkeletal`). GASPALS' own character, read in PIE overlay by overlay: each prop sits on the mesh's
`overlay_<name>` socket with no offset (`M4A1` rifle, `M9` both pistols, Box, Barrel, Torch, Binoculars, Bow; Injured
and HandsTied empty). The match is given, not guessed: the guns are named for what they are. In PIE every prop is on
its socket, the guns / torch / bow 7-10 cm from the hand that grips them. `--start-overlay` is shown at BeginPlay.

**Hand-testing found faults no scripted check had** (2026-11-07, each now has a check that failed first):

| What the tester saw | Cause | Fix |
|---|---|---|
| a jump walks in the air | the in-air search flipped between `Jump_F_Start_Walk_Lfoot` and `_Rfoot` every frame for 0.2 s after take-off (50 switches in 4 jumps); `Jump_F_Off_Walk` / `_Run` (walking off a ledge: strides, then the drop) were in the jump database too | L1: `jump..._off_` / walk-off -> `fall_start`, out of the jump database (a fell-without-jumping state is not built yet). L3: jump databases get `ContinuingPoseCostBias` -0.6 (GASP overrides it on 97 of 155 databases, -0.3 to -0.6): 10 switches in 4 jumps, one per jump. `--jump` now lists the clips played in flight and fails one that is not a take-off or the fall loop |
| a 180-degree turn twitches | pivots were detected from velocity vs input, but braking reverses the velocity in ~0.1 s, and the Pivots row needed walking speed: the turn was made of 7-9 walk loops (forward, back, left, ...) while the capsule spun at 360 deg/s | L2: also pivoting while a character that turns toward its movement faces > 110 deg from the input; the first gait's Pivots row reaches down to 0. Pivot databases get the same bias. `--pivot` (forward, then straight back): Pivots offered, 3 clips across the turn (`Walk_Loop_F > Walk_Turn_L_180_Lfoot > _Rfoot`). The hip's peak turn rate is unchanged (~1000 deg/s for one frame) |
| a jump still walks in the air, and has no take-off (2026-11-08) | GASP's take-off clips open with the last stride and the crouch; the root leaves the ground at 0.07-0.57 s (walk: 0.54 s). The search runs as the capsule leaves the ground and entered `Jump_F_Start_Walk_*` at 0.00 s, so the stride played with the character already rising and the push-off came after it | L1: `features.takeoff`, the last sample before the root rises (else before the first flying frame). L3: a take-off clip's sampling range starts there (Stand_Jumps 1056 -> 963 poses). `--jump` records the clip time and fails a take-off entered before its take-off frame: without the ranges every jump FAILs (entered 0.00 s, takes off 0.54 s); with them each walking jump plays one clip from its take-off (`Jump_F_Start_Across_Rfoot` at 0.00-0.03 s), pelvis jumps 6 -> 4 |
| aiming snaps: camera 90 deg off the body, pressing aim twists the spine 90 deg in one frame; turning the view while aiming jerks (2026-11-08) | `AimYaw` / `AimPitch` were set straight from the view each frame, and the body never turned | `AimInterpSpeed` (ALS' 10) eases them in, out, and through mouse steps; with `bAimFacesView` the character's aim key turns the capsule to the view and back to facing the movement on release (the turn itself: next row). `--aim-yaw` judges the largest one-frame twist step against FInterpTo's (the same recording with the twist snapped: 6.84 of the allowed, FAIL; as recorded 0.81); `--aim-input` holds the real Aim key: body on the view (0 deg off), twist peaks at 42 and returns to 0. The screenshot is taken after the aim settles in aim runs: its 0.2-0.4 s stall made any aim look like a snap |
| aiming turns the body like a plain rotate: any look angle, standing or moving, turned the body onto the view at a constant ~360 deg/s (2026-11-08) | the aim key handed the turn to the movement component (`bUseControllerDesiredRotation`, engine RotationRate): not ALS | `AAnimBuildCharacter::RefreshAimingRotation` ports ALS-Refactored's `RefreshGroundedAimingRotation` / `ConstrainAimingRotation` / `RefreshInAirAimingRotation`: standing, a look within `RotateInPlaceAngle` (50) moves only the spine; past it the body rotates in place (play rate 1.15-3 by view speed, as `UAlsAnimationInstance::RefreshRotateInPlace`) and stops at 50, never past it in one frame; the view never trails the body by more than `AimingYawAngleLimit` (70), eased back with a 0.1 s half-life; moving, the target eases at up to 1000 deg/s and the body follows with a 0.1 s half-life. `RotateInPlaceYawSpeed` (90 deg/s at play rate 1) is a tuning value: ALS reads it from its rotate animations' RotationYawSpeed curve. The view is the controller's (`GetViewRotation`, as ALS' ViewState): `GetBaseAimRotation` reads the camera cache, a frame old, and let the view trail by 71.6. `--aim-stand` (look 40 deg after the stop, press aim, sweep to 110 at 180 deg/s): body moved 0.0 deg, trail at most 70.0, settles 50 off the view; negative control (`--pawn-setup` both angles 180, the body never turns): trail 110, settles 110, FAIL; a simulated constant-rate turn fails the first and last checks |
| PIE "pauses" | not the game: 45 s of PIE kept game time = wall time, no paused frame, worst frame 0.125 s. The log shows the Microsoft Pinyin IME active and Left Shift presses (`DebugManager.CycleToPreviousColumn`); Pinyin's Shift switches it to Chinese input, which takes the WASD keys | none in the tool; switch the IME to English for PIE. Editors also throttle when not in the foreground ("Use Less CPU when in Background") |

`UAnimBuildMotionMatchingAnimInstance.PlayingAnim` (the clip motion matching plays) is recorded by `pie_test.py`
next to the chosen databases.

The v1 overlay (one Layered Blend Per Bone) is replaced by one plugin node, **AnimBuild Layering**
(`FAnimNode_AnimBuildLayering`), which is ALS's algorithm as GASPALS' `ABP_LayerBlending` / ALS-Refactored's
`AB_Als_Layering` implement it, with the parts given as data:

- **Parts from the rig profile's chains** (`build/layering.py`): Legs (every leg), Pelvis, Spine, Head, Arm_L / Arm_R,
  every other chain under its own name. Curve names are ALS's: `Layering_<Part>`, `_Add`, `_LS` (arms),
  `Layering_Hand_<Side>`, `Enable_HandIK_<Side>`, `Enable_SpineRotation`, read from the overlay pose.
- Per part: `Overlay + Add x (Locomotion - Base)` in mesh-space rotation, then `lerp(Locomotion, ., W)`; arms also in
  local space, mixed by `_LS`; fingers from the overlay by `Layering_Hand_*`. Legs and Pelvis have no `_Add` curve in
  ALS / GASPALS and are always additive.
- Then aim (the anim instance's view yaw / pitch relative to the actor, `bAim`, spread over the spine chain) and hand
  IK: the off hand back to its overlay transform relative to the main hand (two-bone IK, pole = current elbow).
- Overlay and base pose are assets on the node; the anim instance's `OverlayPose` switches the overlay at runtime with
  a 0.25 s crossfade (GASPALS links one Linked Layer ABP per overlay instead).

**Overlay poses from a pack.** `build_overlays.py` takes the poses carrying `Layering_*` curves (or `--pose`). A pose
without curves gets weights inferred from where its hands are relative to its chest, and a copy under `--folder` with
those curves keyed (`layering.infer_defaults`, GASPALS' `Create_LayeringCurves` done automatically). L1 now labels
clips with `Layering_*` curves `overlay/overlay_pose`: GASPALS' 83 poses had been labelled idle / path and would have
joined the Idles database (regression test in `tests/test_intake.py`, seen failing on the old classifier).

Inference rules fitted on GASPALS' 12 hand-authored walking overlays (Rifle Aim / Ready / Relax, Pistol 1H / 2H, Box,
Barrel, Torch, Injured, HandsTied, Binoculars, Bow): every arm W 1; a hanging hand (> 0.22 x height below the chest,
within 0.1 front to back) Add 1 + local space; a raised hand (no lower than 0.06 x height below the chest) mesh space,
lower than 0.09 local space, between half; fingers when the hand is > 0.08 x height in front; left-hand IK when both hands
are in front and < 0.27 x height apart. Agreement with the authored curves: **178 / 192 weights within 0.25 (93 %)**,
in-sample (fitted on the same poses); misses are mostly head / spine `_Add`, which GASPALS lowers to 0.25-0.5 on aimed
poses. Legs / Pelvis are not scored: the method keeps them on the locomotion (GASPALS authors Pelvis 1, always additive,
the same while the overlay's pelvis is the base's).

PIE on GASPALS' UEFN pack, `L_AlsGaspL` (orientation warping + foot placement + Leg IK + Slot + layering), walk route:

| Run | gait / chooser / continuity | layering |
|---|---|---|
| Rifle Aim | 36 % planted, all 5 chooser phases, all 0 | right arm holds the overlay 0.0 cm (mesh space); left hand IK 21.5 cm from the right, error 0.0 / 90 % 0.1 cm |
| Rifle Aim -> Torch at 5 s | all 0 | Torch: raised arm 2.6 cm; hanging arm (Add 1) swings 38 cm; switch: largest hand step 3.4 cm / frame (limit 7.4) |
| Rifle Aim, aiming 30 deg off the route from 4.5 s (`--aim-yaw 30`) | all 0 | chest-to-hips twist -6 deg before, 26 after: **turned 31 deg**; arm and hand IK hold before aiming (0.1 / 0.0 cm) |
| negative controls (same recordings judged against other overlays) | — | Box: 30 cm FAIL; Pistol 2H: 35 cm, hand IK 13.8 cm FAIL; no-aim run judged for 30 deg aim: turned 0 FAIL |
| **reference**: GASPALS' `CBP_SandboxCharacter`, Rifle, `/GASPALS/Levels/DefaultLevel`, same route (3 runs) | 20-26 % planted; pelvis jumps 0 / 13 / 12 | judged as Rifle Relax (what it shows unaimed): right arm 5.2-5.4 cm (local space); hand IK error 3.4 / 90 % 3.4 cm, a constant offset (its IK target is not the overlay's hand distance). As Rifle Ready: 14.4 cm, IK 5.6 cm FAIL; as Rifle Aim: 18.1 cm FAIL |

Thresholds from the reference (`judge_layering.py`, fractions of the pelvis height, 93 cm here): arm hold 0.10 (9.3 cm;
the reference uses 0.58 of it), hand IK 0.055 (5.1 cm; the reference's 3.4 cm x 1.5, was 0.04, which the reference
cleared by 0.3 cm). Every negative control above still fails. Reference command:

```bash
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/pie_test.py" <intake> <mesh> --level /GASPALS/Levels/DefaultLevel --out <dir> \
       --layering-check <intake>/overlays_<N>.json --layering-overlay Pose_Rifle_Stand_Relax_Move \
       --pawn-default "/GASPALS/Blueprints/CBP_SandboxCharacter.CBP_SandboxCharacter_C:OverlayPose=Rifle" \
       --pawn-setup "0.1::UpdateOverlayPose"
```

`UpdateOverlayPose` matters: without it the arm still holds (5.4 cm) but GASPALS' hand IK target is stale (14.9 cm).
The pelvis jumps are GASPALS' own (continuity limits are calibrated on GASP, not changed here).

Not yet: crouch overlays and a crouch input (the node takes crouch base poses and blends to them, but the character
cannot crouch and the pack's crouch overlays are not paired), a reference run with aiming. (Prop meshes: done 11-07;
base poses by state: below.)

## Base and overlay poses by state (2026-11-08)

GASPALS measures the locomotion delta against a base pose chosen by state, and shows each overlay's variant for the same
state (`DumpAnimBP`: `ABP_SandboxCharacter` `SM_BasePoses`, `ABP_OverlayPose_Base` `SM_OverlayPose`): Blend Poses
(E_Stance) 1.0 s x Blend Poses (E_MovementState) 0.1 s, both linear, over `Pose_Neutral_{Stand,Crouch}_{Idle,Move}`
and `Pose_<Overlay>_Stand_<Mode>_{Idle,Move}`. The two must switch together: the `_Idle` variants carry
`Layering_Legs` 1 and other `_Add` / `_LS` values than `_Move` (Rifle Aim `Spine_Add` 1.0 idle, 0.5 moving; Torch's
hanging arm `Add` 1 moving, 0 idle), and legs are always additive, so an idle overlay measured against the move base
carries the walk pose's delta into the legs and spine. Until 11-08 a build had one base (`Stand_Move`) and the `_Move`
overlays only, which was consistent but never showed the idle variants.

- Node: `BasePoses` (stand idle, stand move, crouch idle, crouch move; a missing crouch slot falls back to standing),
  `OverlayIdleSequence`, `BaseIndex` (bit 0 moving, bit 1 crouched), `MoveBlendTime` 0.1, `StanceBlendTime` 1.0; one
  pair of weights (`MoveAlpha`, `CrouchAlpha`) drives both the base blend and the overlay's idle / move blend. Overlay
  switches crossfade the pair.
- Anim instance: `BaseState` from `bIsMoving` (movement input = GASP's `IsMoving`, future trajectory velocity) and
  `ACharacter::bIsCrouched`; `OverlayPoseIdle`. Character: `OverlayIdlePoses` by overlay index.
- `build_overlays.py` pairs each overlay with the clip named `_Idle` in place of `_Move` / `_Walk` / `_Run`
  (`--no-idle`: not) and finds the four `Pose_Neutral_*` base poses by name; all 12 GASPALS overlays found theirs.

PIE (`L_AlsGaspL`, walk route, idle 0-1.5 s and 10.6-13 s). The new check: standing, each hand's offset from
`spine_01` in the actor frame against the idle overlay's (limit 0.10 x pelvis height = 9.3 cm, the arm-hold limit):

| run | standing, hands from the idle overlay | other checks |
|---|---|---|
| per-state build, Rifle Aim | 0.1-0.2 cm | all PASS; start / stop hand step 0.3 / 0.7 cm per frame |
| per-state build, Rifle Aim -> Torch Relax at 5 s | Torch 2.2 cm | switch step 3.3 cm per frame (11-06: 3.4); PASS |
| **negative control**: same, every base slot `Stand_Move` | Rifle 3.2 cm; Torch **15.1 cm FAIL** | |
| previous build (one base, no idle variants) judged against the idle overlay | Rifle 1.6 cm | |

Regressions on the per-state build: `--aim-stand`, walking `--aim-yaw 90 --aim-input` with layering, `--jump` (4 jumps)
all PASS, continuity 0. On Rifle Aim the difference is small (its idle and move poses are close); Torch shows it.
A Torch switch at 3.0 s instead FAILed the pop check (20.1 cm in one frame) on both the per-state build and the
negative control: that frame lasted 84-90 ms (10 ms normal) inside the 0.25 s crossfade, below the judge's 0.1 s
hitch cutoff. Not changed here.

## Letting go in the air lands still (2026-11-08, hand test)

Hold W, jump, let go in the air: after touch-down the feet stepped in place for ~0.7 s. The capsule still had ~140 cm/s
at touch-down and braked to 0 within 0.25 s, but the chooser picked the landing database by `Speed2D` alone, so
`Walk_Lands_Light` was searched at touch-down and `M_Neutral_Jump_F_Land_Walk_Light_Rfoot` (a walking landing) played on
under `DoNotInterrupt` with the capsule standing (feet 100-340 cm/s). GASP splits the first chooser level on
`MovementState` (= `IsMoving`, movement input) and keeps the idle landings in its Stand Idles table. Now: idle landings
when there is no input, whatever the speed; the gait landings only with input, the first gait's band reaching down to 0
(a standing jump with W held).

Check: `pie_test.py --jump-release` (walk, jump at 3.5 s, input off at 4.0 s in the air) judges `land still`: once the
capsule stops with no input, each foot travels at most 0.35 x pelvis height (33 cm) in the next 1.5 s.

| run | land still | landing clip |
|---|---|---|
| before (recorded, rejudged) | **151 / 147 cm FAIL** | `Land_Walk_Light_Rfoot`, then an idle turn |
| after, 4 runs | 4 / 7-8 cm, PASS | `Land_Stand_Light_Lfoot` |

The route's chooser check expects `Lands` (not `Stops`) after the input ends. Regressions: `--jump` (4 jumps, input
held) and the walk route with layering PASS.

**The settle window (corrected 2026-11-09).** The first version measured from the moment the capsule stopped, which
includes the landing clip bringing the feet in from the air pose (~300 cm/s for ~0.25 s, 30-60 cm). The first runs
read 4-8 cm only because a hitch over those frames dropped them (frames over 0.1 s are skipped). The window now starts
`LAND_SETTLE` = 0.35 s after touch-down (after the 0.3 s land hold). Re-judged: the buggy recording still FAILs (139 /
107 cm); all seven fixed runs read 0-8 cm.

## Pivot from any foot phase (2026-11-09)

`--pivot` passed at its 5.0 s reversal on the single-base build and failed there on the per-state build; with
`--pivot-at 5.3 / 5.6 / 5.9` the single-base build failed too (6-7 clips across the turn). It passed from one foot
phase only. A CMC reversal brakes through zero and the capsule turns in ~0.2 s, so `bIsPivoting` (acceleration more than
`PivotAngle` from the velocity, or facing reversed) was true for ~0.2 s: a pivot clip entered mid-turn
(`Walk_Turn_L_180_Rfoot` at 1.07 s) lost the Pivots database half way and the loops took over while the capsule spun.
Now `bIsPivoting` holds for `PivotHoldTime` = 0.5 s after the condition was last true (while moving), GASP's figure for
a Pivot-tagged clip before its state machine re-transitions.

| reversal at | before (single-base build) | after (per-state build + hold) |
|---|---|---|
| 5.0 s | 3 clips, PASS (3 of 3) | 3 clips, PASS |
| 5.3 s | 7 clips, FAIL | 2 clips, PASS |
| 5.6 s | 6 clips, FAIL | 3 clips, PASS |
| 5.9 s | 6 clips, FAIL | 3 clips, PASS |

Continuity now counts 1-4 pelvis frames over the speed limit (160-220 cm/s against 149) per pivot run, all 0.47-0.5 s
after the reversal, where the hold ends and the search moves to a `Walk_Spin_LL_to_F` clip; within the judge's allowance
(0.5 % of frames), before it was 0. Regressions PASS: walk with layering, `--jump`, `--jump-release`, walking aim 90.

**Build note.** A full `GASPALSEditor` build now wants to relink the engine's `NetCore` (UHT rewrote
`NetCore.init.gen.cpp`, shared with another project on the same engine; see the evidence README). This change was built
with `-Module=AnimBuildRuntime -NoHotReloadFromIDE`, which compiles and links the plugin module only; the engine DLL is
untouched.

## Landing on an invisible step (2026-11-09, hand test)

Hold W, jump, let go in the air: on landing one foot looked as if it stepped on something unseen, then came down.
GASP's landings start in the fall: `M_Neutral_Jump_F_Land_Stand_Light_Lfoot` drops its root from 4.7 m and touches down
at 0.54 s. The search entered it at 0.37 s, in the fall: with the capsule on the ground the right foot hung 19 cm up
(relative to the root) until the clip reached its touch-down. GASP authors where a landing may be entered: a
`PoseSearchBranchIn` notify state 1-2 frames before touch-down (0.47-0.50 s light, 0.92-0.98 s heavy) and
`PoseSearchBlockTransition` over the rest. Fixing it took four steps, each with a check that failed first:

1. **Landing ranges.** `classify_anims.py` computes `touchdown` (first sample at the root's final height); every land
   clip's database range starts at its authored branch-in (read in the editor by `posesearch_editor.py`), else at the
   touch-down. A range from the computed touch-down alone (0.54 s) left only blocked frames: the search found nothing
   and the pose fell back for 0.3 s. Check: `judge_jump` fails a landing entered before its branch-in (or touch-down
   less 0.05 s). Old recordings: 0.37 s and 0.47 s against 0.48 s, FAIL.
2. **Turn in place only with a turn to make.** With the landing fixed the search took `Idle_turn_*` clips instead: the
   chooser offered TurnInPlace whenever standing. GASP's row needs `ShouldTurnInPlace` (|future facing delta| >= 50 deg,
   Speed2D < 50). Now `bShouldTurnInPlace` (anim instance: rotating in place while aiming, or the controller-desired
   facing >= 50 deg off) gates the TurnInPlace row. Check `idle turns`: every earlier run started with `Idle_turn_*`
   at 1.5 s with the facing still, FAIL; now none.
3. **Poses out of the Idles database.** Standing then picked `Pose_Base_Stand` / `Pose_Neutral_Stand_Idle`, GASPALS'
   one-frame overlay bases labelled idle. A locomotion clip under 2.5 frames is now `other / pose`.
4. **Standing take-offs apart.** A standing jump took `Jump_LL_Start_Rfoot` (a lateral moving take-off, airborne from
   its first frame) at 0.0 s: feet 690-900 cm/s against a still capsule. This predates today; a different standing pose
   made it larger. Take-offs starting below 20 cm/s go to `Jumps_Idle`, offered below the idle speed (by speed, not
   input: letting go in the air keeps the speed, so the database does not change in flight).

The continuity `foot teleports` count is now against the capsule (3D): in the world frame a standing take-off's launch
(~420 cm/s up) counted as foot speed. Re-judged: the lateral take-off runs still FAIL (8-15), the fixed runs read 0.

| run | result |
|---|---|
| `--jump-release` x 5 | PASS: landing at its branch-in, feet 1-8 cm in the 1.5 s after settling, no idle turns |
| `--jump` x 2 | PASS: standing jump takes `Jumps_Idle`, teleports 0; 3 pelvis frames at 163 cm/s (limit 149) at 7.5 s, where the route turns 90 deg while a walk landing plays on (GASP interrupts on a direction change; not ported yet) |
| walk, pivot 5.0 / 5.3, `--aim-stand`, walking aim 90 | PASS |

The manifest was re-classified offline and only the new `touchdown` field and the three single-frame poses' labels
were merged in: a full re-classification also changes the gait of 12 `Transition_*` clips (unrelated, not taken).

## Gaits and GASP's interrupt mode (2026-11-09)

**Gaits.** ALS / GASP have three: walk, run, sprint. The character had one speed (the leg-length walk) and no input for
the others, although the chooser already had gait bands and the pack has run and sprint databases. Now
`AAnimBuildCharacter` has `WalkSpeed` (0: the movement component's at BeginPlay), `RunSpeed`, `SprintSpeed` (the build
writes the pack's loop speeds, 350 / 700 cm/s for GASPALS; 0 = gait not offered), `bWantsRun` (Left Ctrl toggles) and
`bWantsSprint` (Left Shift / left stick held), and sets `MaxWalkSpeed` from `GetGait()` each tick. Walk stays the
default, so every earlier route is unchanged. `pie_test.py --gait run|sprint` asks for the gait at 0.5 s on a straight
3 s route (a sprint left the 52 m floor on the default one) and judges the cruising speed and the gait's loops:
run 350 / 350 cm/s, `Run_Loops` 100 %; sprint 700 / 700 cm/s, `Sprint_Loops` 100 %.

**Interrupt mode.** GASP's `Get_MMInterruptMode` interrupts when the movement mode changes, or on the ground when the
movement state or the gait changes (read from the exported graph; the earlier note here that it included the movement
direction was wrong). We interrupted on take-off and touch-down only. Walking, starts and stops reselect within 30 ms
anyway (the offered databases change), but letting go of a sprint left `Sprint_Loop_F` looping on the spot to the end
of the run with the capsule stopped and Idles offered: under `DoNotInterrupt` a clip outside the offered databases
still competes as the continuing pose. Ported. New check `settled` (all routes): in the last second, with the capsule
still, no loop / start / pivot / path clip plays. The sprint recording FAILs it; after the port both sprint runs pass.

**Not done: run and sprint quality.** Both gaits fail the foot checks (a foot "leaves its leg's reach" at 11-30 cm,
run planted 8-18 %) and the run had pelvis frames over the limit at the route's 90 deg turn. Those limits were
calibrated on GASP's character at walk speed; a run has flight phases and a sprint lifts the knees high. Re-calibrating
needs GASPALS' own character run at the same gaits (its gait input), as continuity was calibrated at walk.

After the port: walk, `--jump-release`, pivot at 5.3 s, walking aim 90, `--aim-stand` PASS. `--jump` failed only "jump at
6.0 s: no take-off": a 0.4 s PIE hitch (5.98-6.38 s) delayed the press; it took off at 6.41 s.

## GASPALS' overlay sets, crouch, lean and movement model (2026-11-14)

Everything below was read from GASPALS itself (`DumpAnimBP`, CDO reads over MCP) and checked in PIE on `L_AlsGaspL`.

**Run speed by direction.** The run slid 120-127 cm/s on contact frames; GASPALS' own character at run, 62-95 (two
runs, `/GASPALS/Levels/DefaultLevel`). The run speed was the median of every run loop (350), while facing the movement
the forward loop plays, authored at 500. GASPALS' `WalkSpeeds` / `RunSpeeds` / `SprintSpeeds` are forward / sideways /
backwards (200/180/150, 500/350/300, 700) picked by the movement-to-facing angle (`StrafeSpeedMap`). Ported
(`build_chooser.directional_speeds` reads them from the loops by direction; the same numbers). Run slide now 45-65.
Foot placement also reads GASP's `FootSpeed_L/R` curves now (`PlantSpeedMode=Manual`, as `ABP_SandboxCharacter`); that
alone did not change the slide.

**Movement model.** `CBP_SandboxCharacter` sets each tick: max acceleration 800 (sprint 800 -> 300 over 300-700 cm/s),
braking 500 with input / 2000 without, braking friction 3 when not accelerating, ground friction 5 (sprint 5 -> 3);
and on its movement component separate braking friction (factor 1), air control 0.25, crouched half height 60/90,
off ledges when crouched. Ported (`bGaspMovementModel`). Not ported: `RotationRate` yaw -1 (instant; our pivot detection
reads the capsule turning).

**Overlay sets and their modes.** GASPALS' overlays are sets, not poses: `ABP_Overlay_<Name>` holds a pose per stance x
movement x mode (relaxed / ready / aiming), and `SM_OverlayPose` picks the mode. `overlay_sets.py` builds the tables
from the pose names; checked against the live `ABP_Overlay_*` defaults: 125 cells, 0 differ. Only Bow and Pistol2H
have own run / sprint poses; Torch and Binoculars have no ready pose (relaxed stands in); one crouched pose per mode.
`AAnimBuildCharacter::OverlaySets` (E / Q step sets) and `UpdateOverlayMode`: aiming on the aim input (0.2 s), back to
ready on release after 0.75 s aiming (0.5 s), relaxed after 3 s ready (0.75 s) or at once when sprinting (0.2 s); gait
poses swap in 0.1 s. Its other ready -> relaxed rule (2 s and a condition the dump shows only as "Value") is not ported.
`build_overlays.py --sets`, `build_character.py --start-overlay <set>`.

**Crouch.** C (gamepad B) toggles; crouched speeds 225 / 200 / 180 from every crouched loop by direction (GASPALS'
`CrouchSpeeds`); the chooser gets a `bIsCrouched` column and the `Crouch_*` databases (`build_chooser.py
--crouch-prefix Crouch`); the layering node blends the set's crouched pose in with the base poses' stance weight (1.0 s).

**Lean.** GASPALS applies `BS1D_Additive_Lean_Run` at `Get_LeanAmount.X` (acceleration across the facing, normalized by
max acceleration / braking, x 0.5..1 over Speed2D 200..500) as a mesh-space additive while moving (0.2 s). The layering
node samples the blend space after the parts (`--lean-blendspace`). Sampled directly, the lean jumped 0 -> 0.48 in one
frame at a 90 deg turn (pelvis 350 cm/s against the capsule); the blend space's `TargetWeightInterpolationSpeedPerSec`
(2.0) eases it now, as its player does.

**Hand IK** is off in the air and under a montage (GASPALS: `IsSlotActive(DefaultSlot) || InAir`, off in 0.1 s, back in
0.2 s); `judge_jump` checks 0 in flight, 1 after landing.

**Checks added or corrected** (each watched failing first, or re-judged against the old recordings):
`--gait`, `--crouch`, `--aim-mode` (`--aim-end`), `slide` (contact-frame foot speed, limit 105 = 1.1 x GASPALS' run max,
flight frames excluded), hand IK in `judge_jump`. Continuity's pelvis limit now adds offset x turn rate (capsule and hip
line): crouched, GASPALS' loops hold the pelvis ~25 cm off the root and a turn swings it round (150-350 cm/s, 16
"jumps"); the lean pops of the unsmoothed build still count (8 in run, 8 in jump). Layering is judged against the pose
the anim instance showed (recorded per frame), so a set's mode, gait and stance changes are followed; a pose switch
on the aim press's frame is left to the aim check (the spine twist moves the hands by itself). The harness polls every
3 s (each poll stalls PIE ~0.4 s; at 1 s they hid a reversal and delayed a jump press) and screenshots after the route.

| run (final) | result |
|---|---|
| walk with layering, Torch switch | PASS; slide 12-18 cm/s; continuity 0 |
| `--aim-mode` | PASS: aiming 1 frame after the key, ready at release (+0.01 s), relaxed 3.01 s later; Relax / Aim / Ready poses shown |
| `--crouch` | PASS: crouched 100 %, crouched databases 100 %, 225 cm/s, Rifle crouched pose, hand IK 0.0 cm |
| `--gait run` | PASS: 500 cm/s, `Run_Loops` 100 %, slide 45-53 |
| `--gait sprint` | 700 cm/s, `Sprint_Loops` 100 %, slide 85-90; **FAIL** leg reach and 4 pelvis frames (below) |
| `--jump`, `--jump-release`, pivot 5.0 / 5.6, walking aim 90, `--aim-stand` | PASS |

**Overlay base styles (OverlayBase).** GASPALS' `ABP_LayerBlending` adds a second additive on every part: the
"Pose Additive", the overlay base style's pose (`ABP_OverlayBase_<Style>`: `Pose_<Style>_Stand_Idle / _Stand_Move /
_Crouch`, by stance x movement) against the neutral `Pose_Base_Stand / _Crouch` (mesh space), scaled by the part's
additive curve (legs / pelvis in full). So ALS / Feminine / Masculine are styles riding on any overlay set, not sets of
their own (the previous build had listed them as sets; now 10 sets, as GASPALS'). The layering node takes
`StylePoses` / `StyleNeutralPoses` and crossfades a style change (0.25 s); `AAnimBuildCharacter::OverlayStyles`, T
(gamepad d-pad up) steps none -> ALS -> Feminine -> Masculine. PIE (walk route, Rifle relaxed): every style PASSes
the checks; against no style the pose moves 0.5-2.5 cm standing, 0.3-1.9 cm walking (pelvis, hands, thigh, spine,
clavicle). Small with Rifle because its arms take the overlay with additive 0, so the style reaches spine, pelvis
and legs only.

**Aim sweep.** In GASPALS' Aiming state the overlay pose gets `AO_<Overlay>_<Stance>_Sweep` as a mesh-space additive at
time `MapRangeClamped(pitch, -90, 90, 1, 0)` (the main graph's AimOffset stays: ours is the procedural spine spread).
Ported on the overlay pose before the layering (alpha in 0.2 s on aiming, out 0.5 s); sweeps found by name for the 6
sets that have them (as GASPALS'). PIE aiming at +40 / -40 deg pitch: sweep alpha 0 before, 1 while aiming; the right
hand 89.8 / 42.0 cm above the capsule; left-hand IK holds (hands 21.3 / 21.9 cm apart, Rifle aim pose 21.5). The
overlay-hold check is judged before a pitched aim only (`--aim-pitch`): a pitched upper body moves the hands.

**Final regression (reverted start databases).** `--aim-mode`, `--crouch`, `--gait run`, `--jump` (4), `--jump-release`,
pivot 5.0 / 5.6, walking aim 90, `--aim-stand`, Torch switch, the three styles and both pitched aims PASS; `--gait
sprint` fails leg reach and 3 pelvis frames (below). One more judge correction: at touch-down the capsule stops while
the landing clip's feet still fall their last frame (entered at the branch-in), so within 0.15 s of landing the
foot-teleport limit adds the fall speed. Re-judged: the landing runs read 0 (were 3-7, all on the touch-down frames);
the lateral standing take-off runs still FAIL (15 and 8).

**Open.**
- Sprint start: from a standstill the search may enter `Sprint_Reface_Start_F_L_180` (a 180 reface start) mid-clip and
  play it out (once: 0.93 s in, 1.7 s, 138 cm/s slide). GASP's starts author a `PoseSearchBranchIn` (entry window at the
  start); 5.8 PoseSearch uses it only for the database the notify names (it adds the clip there with the window as
  its range). Two emulations tried, both reverted: a range cut to the window, and a build-folder copy with
  `PoseSearchBlockTransition` after the window. Both stopped the mid-clip entry and ended every start at its window
  (`Walk_Start_F` 2.5 s -> 0.15-0.2 s): blocked frames lose as the continuing pose as well. The last runs entered
  `Sprint_Loop_F` (slide 81-85, within the limit); the reface entry is not reliably reproduced.
- The leg-reach check is walk-calibrated; a sprint lifts the knee to 11-16 cm from the hip. GASPALS' character could
  not be made to sprint under the harness (its `CanSprint` needs the pending input vector), so there is no reference.
  Sprint also counts 4 pelvis frames over the limit at the stop.
- GASPALS' crouched forward loops are labelled run (froude), the sideways ones walk; the crouched speeds use every
  crouched loop by direction (225 / 200 / 180, GASPALS' own), but the crouched chooser rows still split walk / run bands.

**Scope: not part of the ALS-GASP overlay method, each a subsystem of its own.**
- Traversal (vault / hurdle / mantle): GASPALS' `CBP_SandboxCharacter::TryTraversalAction` (capsule traces for front
  ledge / back ledge / floor), `CHT_TraversalAnims`, montages with Motion Warping targets and a traversal movement
  mode; needs traversable level blocks to test.
- Ragdoll and get-up: physics asset, `bIsRagdolling` state, `GetUpBack_* / GetUpFront_*` montages picked by facing and
  held prop (8).
- Multiplayer (`/ue-gasp-multiplayer-replication`) and the Mover backend (`/ue-gasp-mover-pipeline`): need a
  listen-server PIE setup and a second movement backend.
- Not ported in the movement model: `RotationRate` yaw -1 (instant capsule turns; our pivot detection reads the capsule
  turning).

**Build note (2026-11-14).** The engine's `UnrealEditor.modules` got a new BuildId on 11-13 (only `NetCore.dll` was
relinked, by another project's build; engine source unchanged). A full `GASPALSEditor` build would relink NetCore and
rewrite engine manifests, so the plugins were built with `-Module=AnimBuildRuntime -Module=AnimBuildEditor` and the
BuildId in GASPALS' own manifests (project, AnimBuildEditor, BlueprintDumpTool, VibeUE) set to the engine's
(originals kept as `*.bak-buildid`).

## Hand test 2026-11-15: crouch at a standstill, aim pitch, run reversal

Three findings from playing it by hand, each with a check that failed first (`fb_*` recordings) and passes after (`v10_*`).

**C did not crouch.** Standing still, C shrank the capsule and the chooser offered `Crouch_Idles`, but the standing idle
played on as the continuing pose until the character moved (pelvis 93 cm standing, 89 cm after C). GASP's
`Get_MMInterruptMode` interrupts on a stance change as well as on a movement state or gait change; the stance was
missing here. Added (`bIsCrouched != bWasCrouched`). `pie_test.py --crouch --crouch-key C` presses the key on the player
controller (`AAnimBuildCharacter::PressKey`, the keyboard's path through every mapping context; `--key <t>:<key>` for
any key) and `judge_crouch` now also needs the pelvis below 0.8 of its standing height before the character moves:
89 -> 40 cm (limit 72). The earlier check set `bWantsCrouch` and only looked at the cruise, where the pose was right.

**Aiming pitched too far.** Level, the character shows the aim pose as authored (`Pose_Rifle_Stand_Aim_*`: pelvis 8 cm
lower, spine 15 deg forward, hands level; `AO_Rifle_Stand_Sweep` is a mesh-space additive against its own frame 15, the
middle, which is that pose). Pitched, the view's pitch was spread over the spine and the sweep added on top: at
-40 / +40 deg the hands' line (right to left hand) pitched -48.1 / +49.1 deg where the sweep asset has -27.8 / +26.9, and
the spine leaned 29 deg more than level where the asset has 8. GASPALS layers the arms out of its AimOffset, so the
weapon's pitch is the sweep's alone. Now the spine spread carries no pitch while a sweep is in
(`AimPitch * (1 - AimSweepAlpha)` for sets that have one; sets without a sweep keep it). `--aim-line <deg>` checks the
hands' line against the asset's value: -28.9 / +25.3 / -3.2 level (asset -27.8 / +26.9 / -1.2, limit 8). Not done:
GASPALS' own character could not be made to aim under the harness (its aim comes from the input action), so the
reference is the asset, sampled in the editor, not a recording of it.

**Run reversal hopped between clips** (reported with Torch; the same with Rifle). Two causes:
- The chooser bands on speed. A run reversal brakes 500 -> 0 -> 500 through the walk band (20-265), so it went
  `Run_Pivots` -> `Walk_Pivots` -> `Run_Pivots` (5 clips in 0.4 s). GASP picks by gait, which a reversal does not change.
  The chooser now reads `ChooserSpeed`: `Speed2D`, held at the speed the pivot began at while `bIsPivoting`.
- Within `Run_Pivots` the search still hopped (`Run_Turn_L_135_Lfoot > 135_Rfoot > 180_Lfoot > 135_Rfoot > 180_Rfoot`,
  8 clips): the capsule turns at its rotation rate (GASP's turns at once, `RotationRate` -1, not ported), so the query,
  in the actor's frame, changes every frame. `bHoldPivotSelection`: once a clip of a Pivots database plays during a
  pivot, the node's `bShouldSearch` is off (it still searches when the continuing pose becomes invalid).
`--gait run --pivot` (the pivot route at that gait; `--pivot-at 5.3 / 5.6`): one pivot clip, `Run_Loop_F >
Run_Turn_L_135_Lfoot`, then the loops; walk reversals went from 3 clips to 2.

Judge changes that came with it: `judge_pivot` counts the clips while Pivots is offered (the loops after a held pivot
clip are the turn done); the foot-speed limit uses the capsule's top speed over the last 0.5 s (a reversal brakes the
capsule to zero in 0.25 s while the pivot clip's legs swing at the gait's pace: `Run_Turn_L_135_Lfoot`'s own foot peaks
at 859 cm/s against its root, the limit at the capsule's momentary 20 cm/s was 665); a pelvis-yaw jump is not counted
across a stalled frame (dt > 50 ms, the harness' poll); `continuity at:` lists where the events are. The recordings
from before the fixes still fail the new checks.

Regression (`v10_*`, 19 runs): PASS for the three new cases (run reversal Torch / Rifle / 5.3 / 5.6, crouch by key, aim
line level / up / down) and walk, aim mode, run, jump, jump-release, walk pivots 5.0 / 5.6, aim 90, aim stand, overlay
switch, Masculine style. Sprint FAILs as before (leg reach, walk-calibrated; 7 pelvis frames over the limit at the stop,
3-4 before).

## Hand test 2026-11-16: camera, S-shaped run

**Camera.** Aiming up and down with a rifle, the character covered what it aimed at: the build's camera was one spring
arm behind the capsule centre, 20 deg down, with no shoulder offset. GASPALS' `CBP_SandboxCharacter` uses the Gameplay
Camera system (`CameraAsset_SandboxCharacter`, rigs Far / Balanced / Close x Freecam / Strafe / Aim, plus
`Offset_Crouch`, `Offset_Right` and `CollisionOffset`). Measured in PIE on its own level (`pie_editor.py` now records
the player camera's location, rotation and field of view each frame; `pie_test.py --key <t>:<key>[:<held s>]` presses
keys on any player controller, so its aim and crouch can be driven): standing, 225 cm behind, 60 right, the pivot
120 cm above the feet, field of view 80; running at 500 cm/s, 275 behind; aiming, 42 closer, 65 right, 5 higher, 70;
crouched, the pivot 70 above the feet; the field of view is vertical (80 is 112 across at 16:9). Ported as
`AAnimBuildCharacter` camera rigs (`CameraDefault` / `CameraAim` / `CameraCrouchOffset` / `CameraSpeedArm`,
`bCameraVerticalFOV`), eased at `CameraBlendSpeed`, driving the Blueprint's spring arm and camera; the builder
writes them in pelvis heights (`build_character.py` `camera`). Ours measured on the same route: 225 / 60 / 120,
275 running, aiming 234 / 65 / 126 at 70, crouched 70 above the feet; screenshots side by side frame the character
at the same size (`v13_camera_compare_1116.png`). Not ported: the camera collision rig, Far / Close styles, first
person, the right / left shoulder switch.

**S-shaped run.** `pie_test.py --s-run` (forward, then 45 deg left / right of forward every `--s-period` 0.6 s, four
swings) and `--shots <t,...>` (a screenshot at each time, `<level>_pie_t<cs>.png`). Recorded GASPALS' character and
ours on the same route with shots at each swing and across the run reversal. The difference was the facing, not the
clips: GASPALS strafes by default (`UpdateRotation_PreCMC`: `bUseControllerDesiredRotation` while `WantsToStrafe`,
which its input state starts on), so the body keeps facing the view and the legs run diagonally; ours turned the
capsule to every direction change, 90 deg twice a second, and the legs were wrenched round each time (S-run: 3-7
foot teleports at the swings). Now `bWantsStrafe` (on by default, as GASPALS; Tab toggles it) faces the view through
`RefreshAimingRotation`, the ALS rotation already used for aiming. Not taken: GASPALS' `RotationRate` yaw -1 (an
instant capsule turn, the mesh brought round by its Offset Root Bone node): this build's graph has no such node, and
with -1 every turn snapped the mesh 90 deg in one frame (both feet 40 cm). (Taken on 2026-11-17 with the node added, see below.) The routes written before assume the
character turns to its movement; `--turn-to-movement` runs them that way.

| S-run, run gait (4 swings) | feet: planted / reach | continuity |
|---|---|---|
| GASPALS (strafe) | L 31 % 34-87 cm, R 18 % 30-85 | 2 pelvis jumps, 1 snap-back |
| ours, strafe | L 20 % 37-89, R 12 % 38-86 (R fails "alternates", under 15 %) | all 0 |
| ours, turn to movement | L 18 % 35-86, R 16 % 40-86 | all 0 (was 3-7 teleports) |

The S-route's straight stretch carries the cruise checks; the chooser's phase check is skipped on it (it swings every
0.6 s). Regression (`v12_*`, 28 runs, both facings): every case PASSes but sprint (known, leg reach) and the camera
run's leg reach (`cam`: a 3 s aim while running); the run reversal plays one pivot clip in both.

## Hand test 2026-11-17: legs on fast direction changes, turning to the movement

Feedback: running, fast S-shaped changes and 180 deg reversals still made the legs look wrong ("maybe the chooser?");
Tab (turn to the movement) slid the body round with no step.

**Measured first.** `leg_twist.py` (new: where each knee and the toes point relative to the pelvis' facing, feet
crossing; `pie_test.py --extra-bones calf_l,calf_r,ball_l,ball_r`) and two new route options: `--view-relative`
(the moves follow the view, a player holding W) and `--view-steps <t>:<yaw>:<deg/s>,...` (the view turns like a
mouse). On the key-driven S-run at a 0.4 s period our knees stayed within 25 deg of the pelvis' facing (GASPALS:
41-45); nothing in the chooser's picks was wrong. The differences were in the graph, read from GASPALS'
`ABP_SandboxCharacter` over MCP:

| | GASPALS | ours before |
|---|---|---|
| Motion Matching blends | 0.5 s HermiteCubic, blend profile `FastFeet+Root_Weight`, play rate 0.85-1.15, 0.2 s on landing (`Get_MMBlendTime`) | 0.2 s linear, no profile |
| Orientation warping | reverses past 135 deg, interp 8, root-bone space | 90 deg, 10, component space |
| Offset Root Bone | yes (with two Steering nodes in its blend stack) | no |
| Capsule turning to the movement | at once on the ground (`RotationRate` yaw -1), 200 in the air | the build's rate |

A 0.2 s linear crossfade between loops in opposite foot phases, every bone at the same rate, is the leg crossfade the
eye catches on a fast change; GASP's profile blends the feet faster than the body over a longer window. Now
`build_mm.py` defaults to GASP's node settings (`--blend-time 0.5`, `--blend-profile`), the anim instance writes GASP's
per-state blend time (`GroundBlendTime` / `LandBlendTime` / `JumpBlendTime`, through reflection: the property is
private), orientation warping takes GASP's thresholds, and the character build passes `--offset-root` (inserted into
an existing ABP in front of its first Local To Component; a fresh build lays it out).

**Turning to the movement.** `AAnimBuildCharacter::bInstantTurnToMovement` (default on) turns the capsule at once on
the ground and at `AirRotationRateYaw` 200 in the air, as GASPALS. Offset Root Bone keeps the mesh where the animation
has it, so a reversal plays the turn and pivot clips the search picks from the new facing (`Run_Turn_R_135`,
`Run_Pivot_F_B`) instead of a forward loop swung round. GASP resolves the accumulated root rotation with Steering
nodes inside each blend-stack sample (target: the trajectory's facing, after a Reset Root Transform); this build has
one post-blend chain, and Steering there with the capsule's facing as its target played side loops while walking
forward with the feet sliding ~285 cm/s, so it was taken out again. Instead the anim instance switches the node's
rotation mode: Release while facing the view (strafe, aim: the ALS rotation already turns the capsule smoothly;
Interpolate there made the mesh trail a rotate-in-place by up to ~60 deg and the aimed rifle with it), Accumulate
while a pivot window is open or a Pivots-database clip plays, Interpolate otherwise at 0.2 s (Steering's correction
half-life; the node's own 0.1 swung a 90 deg remainder off at 1000-1400 deg/s). With Accumulate alone the offset
never resolved: after a 90 deg route turn the mesh kept the old facing and the search ping-ponged between
`Walk_Loop_RR_offset` and `Walk_Loop_BR` every 0.1 s.

**Intake.** `M_Neutral_Flail` (0.67 s, root motion off) had been labelled a run loop from its planted feet and sat in
`Stand_Run_Loops`; its standstill trajectory won the search at the brake point of a run reversal.
`classify_anims.drop_in_place_movers`: in a pack whose moving clips mostly carry root motion (80 %, per skeleton), an
in-place loop / start / stop / pivot becomes `other/in_place_mover`; an in-place pack keeps its loops. Regression
test in `tests/test_intake.py`.

**Judge.** The pelvis-yaw check reads the heading relative to the capsule; a capsule turning at once swings that frame
while the mesh holds still, so a frame where the capsule turned more than 10 deg is judged in the world.

| Regression (final build, 22 routes) | result |
|---|---|
| walk / strafe walk / crouch / run / jump / jump-release / style / overlay switch / aim 90 | PASS |
| run reversal, strafe and turn to movement (both pivot phases) | PASS, 2 clips (`Run_Pivot_F_B`, `Run_Turn_R_135`) |
| walk reversal at 5.0 s / 5.6 s | PASS / 2 pelvis-yaw frames (10-13 deg) |
| S-run 0.4 s and 0.6 s, strafe | continuity all 0; right foot "alternates" under 15 % (as on 11-16) |
| S-run 0.4 s, turn to movement | 3 pelvis-yaw frames, 3 foot teleports at the swings |
| mouse-swing run (W held, view +-50 deg every 0.5 s at 400 deg/s, then a 180 deg flick at 900 deg/s) | 404 cm/s (GASPALS 489), feet slide 264-279 cm/s on 15-22 contact frames |
| sprint | leg reach (known) |
| aim mode / aim stand | the aim checks pass; the layering check fails on a stalled 80 ms frame (aim mode) and on the standing aimed hands against the unaimed overlay (aim stand: the judge cannot compare an aimed upper body) |

Screenshots: `v14_srun04_compare_1117.png` (S-run, GASPALS / ours), `v14_run_pivot_compare_1117.png` (run reversal,
GASPALS strafe / ours strafe / ours Tab). Open: on the mouse-swing run our body follows a fast view more slowly than
GASPALS' (the ALS rotation's 0.1 s half-life against its instant capsule) and the speed drops on the swings.

## Hand test 2026-11-17 (second round): the search itself

Feedback: walk, run and sprint legs shake, the fast S run shakes, "the chooser": legs twisted or crossed, the motion
stutters; Tab turns have no step where GASP's character steps.

A route that holds W while the view drifts +-12 deg (`--hold <s> --view-relative --view-steps ...`: a player's mouse
never stands still, and in strafe the body follows it) showed it: the search switched `Walk_Loop_F` / `F_L_20` /
`F_R_20` 15 times in 6 s (run: 7 in 3.3 s), every switch a crossfade of the legs. The databases and schema, compared
with GASPALS' `PSD_Dense_*` / `PSS_Default`:

| | GASPALS | ours before |
|---|---|---|
| Trajectory channel weight | 1.0 | **7.0**: the 5.8 channel's constructor default; the builder never set it |
| Foot position | `foot_l` relative to `foot_r` | each foot on its own |
| Pelvis heading | Z stripped | not |
| Normalization | `NormalizeWithCommonSchema` + one set over all databases (`PSN_Dense_All`) | per database |
| Loop databases | loops + foot-switch shuffles (`Shuffle_LR_to_LL`) + gait transitions into the gait | loops only (shuffles in Pivots, transitions in Starts / Stops) |
| Arcs, circle strafes | in no database | in Pivots |
| `Loop_LR` / `Loop_LR_offset` | the offset one only | both |

(`Run_Loop_F_L` in GASP's databases is `Run_Loop_F_L_20`: an FName keeps a trailing `_20` as its number.) With a 7x
trajectory the search chased every small change of the view and ignored the pose; without the shuffles in the loops a
strafe changing its leading foot could only crossfade two loops with the legs in opposite order. Now
`build_posesearch.py` / `posesearch_editor.py` build GASP's schema (weight 1, relative foot, Z-stripped heading, a
normalization set `PSN_<name>_All` over every database) and group as GASP (shuffles and gait transitions into the
loops, arcs and circles out, a plain loop dropped where its `_offset` version exists).

| Clip switches | before | after |
|---|---|---|
| walk, view drifting, 6 s | 15 | 4 |
| run, view drifting, 3.3 s | 7 | 2 |
| strafe walk route | 6 | 4 |

**Tab.** GASP's `IsPivoting` compares the future and the current velocity, at about 45 deg turning to the movement
(read from the community C++ port's notes; its Blueprint graph could not be read over MCP). Ours asked 110 deg, so a
90 deg turn never offered the Pivots database and Offset Root Bone swung the mesh over a loop.
`UAnimBuildMotionMatchingAnimInstance::TurnToMovementPivotAngle` 45: a 90 deg walk turn now plays `Walk_Turn_R_090`,
a 90 deg run turn `Run_Diamond_FL_FR` then a shuffle, a run reversal `Run_Diamond_B_FR`
(`v15_tab_turn90_1117.png`). The turn clip starts ~0.4 s after the input turns (the pivot test waits for the velocity
to fall 45 deg behind the input), and after a run turn the search plays diagonal / side loops for up to ~1 s before
`Run_Loop_F` while the offset settles.

Regression (13 routes): all continuity checks pass but the jump route (2 pelvis-yaw frames at the 7.5 s route turn);
sprint's leg reach and the standing-aim layering check (aimed hands against the unaimed overlay) fail as before.

## Hand test 2026-11-18: mouse turns on the move, Tab turns against GASPALS

Feedback: walking, running and sprinting while turning the mouse, and the fast S run, shake the legs with a slight
slide; Tab turns do not match GASPALS'; no change from the round before.

**Measured.** A run holding W while the view swings +-40 deg at 120 deg/s (`--hold 4.5 --view-relative --view-steps`),
no screenshots (a `HighResShot` stalls PIE for ~0.4 s and a capsule facing the view swung 53 deg in that one frame:
a 7534 m/s^2 foot spike that was the harness). GASPALS' character on the same route: feet slide 47 / 54 cm/s on
contact, foot shake p95 204 m/s^2, its search stays in `Stand_Run_Loops`. Ours: 140 / 139 cm/s, p95 315, 15 clip
switches in 2.5 s (`Run_Loop_F` / `F_R_20` / `FR`). GASPALS' toggle for strafe is the middle mouse button
(`IA_Strafe`); `pie_editor.py` now records its `CurrentSelectedDatabase` and `MovementDirection`.

Changed, all read from GASPALS:
- Pose History: `RootBoneRecoveryTime` 0.3 (was 0) and the trajectory generation of GASP's
  `TrajectoryGenerationData_Moving` (`RotateTowardsMovementSpeed` 0, `MaxControllerYawRate` 0; the node's defaults 10 /
  70 extrapolated a mouse swing). Clip switches on the swing route 15 -> 9.
- Strafing on the move the capsule faces the view at once, as GASPALS', and Offset Root Bone interpolates the mesh
  round (Release standing, so the ALS rotate in place is unchanged); the aim twist is taken against the mesh
  (`MeshRootYawOffset`, the root bone's component-space yaw).
- Turning to the movement GASPALS keeps its Pivots database alone until the mesh has come round (a 90 deg run turn:
  2 s) and its turn clip turns the mesh. Tried here (`PivotRootYawThreshold`, `bInterruptOnPivotStart`,
  `TurnClipAccumulateTime`, Pivots alone in the chooser): without GASP's per-sample Steering the offset either never
  resolved (Pivots offered for good) or the mesh kept facing the old way while the search took strafe boxes
  (`Run_Box_LL_F`). They stay in the code, off by default; the Tab behaviour is the 11-17 one (`Walk_Turn_R_135` on a
  90 deg walk turn, `Run_Box_LL_F` / `Run_Diamond_B_FR` on run turns).

**Open.** The swing route's feet still slide ~3x GASPALS' (120-190 cm/s), and Tab turns do not lean into a turn clip
as GASPALS' (`w18_t90_compare.png`-style sheets). Both point at the part of GASP's graph this build does not have: per
blend-stack sample, orientation warping with the clip's `Enable_OrientationWarping` curve as alpha and
`LastNonZeroVelocity` as direction, Reset Root Transform, and two Steering nodes targeting the trajectory's desired
facing. A post-blend chain cannot reproduce it (tried twice).

## GASP's per-sample warping chain (2026-11-19)

GASPALS' Motion Matching node has a sample graph (one copy per blend-stack slot): Blend Stack Input -> Local To
Component -> Orientation Warping -> Reset Root -> Steering x2 -> Component To Local -> Result, with every pin bound per
sample: the sample's clip and time, Orientation Warping's alpha from the clip's `Enable_OrientationWarping` curve and
its direction from `LastNonZeroVelocity`, Steering's target from `Get_DesiredFacing`. Two facts read from the engine
source decided the port: the blend stack gives each sample graph copy its player through the Blend Stack Input node
(`FBlendStackAnimPlayer::GetAnimationAsset / GetAccumulatedTime`, exported), and Steering's current orientation is a
world one (`FRootOffsetProvider`, the Offset Root Bone's root, else the component), so its target must be a world
facing. The 11-17 post-blend attempt gave it the identity, "face world +X", hence the side loops and the sliding.

- `FAnimNode_AnimBuildSampleDriver` (runtime) / `UAnimGraphNode_AnimBuildSampleDriver` (editor): last in the sample
  graph, it walks its input chain down to the Blend Stack Input (node types from the instance's anim-node property
  table), reads the sample's clip and time, and writes the warping alpha (the curve, 0 if absent, as GASP), the clip,
  the time, `LastNonZeroVelocity` and the desired facing (the mesh component's world rotation: the capsule's, without
  the root offset) into the warping and steering nodes it passed.
- `build_mm.py --sample-steering` builds the chain into the Motion Matching node's `AnimationBlendStackGraph_0` with
  GASP's node values (warping: target time 0.8, 135 deg, interp 8, counter-compensate 45, half the spine, root-bone
  space; steering: procedural 0.2 s, animated 0.5 s, always on) and sets the post-blend orientation warping's alpha to 0.
- Offset Root Bone's rotation is GASP's again: Accumulate on the ground, Release under a montage (`bSampleSteering`).
- With the steering resolving the offset, GASP's turn handling works: the Pivots database alone while pivoting
  (`build_chooser.py`: the loops' pivot column is false) and an interrupt when a pivot starts
  (`bInterruptOnPivotStart`, GASP interrupts on its MovementDirection changing).
- `AAnimBuildCharacter::MotionMatchingPick(AnimInstance, Time)`: the clip any anim instance's Motion Matching node
  plays; `pie_editor.py` records it for reference characters, so GASPALS' picks are now comparable clip by clip.

| Same route, GASPALS / ours | GASPALS | ours |
|---|---|---|
| Tab, 90 deg run turn (input at 4.5 s) | `Run_Turn_R_090_Lfoot` from 4.52 s | `Run_Turn_R_090_Lfoot` from 4.56 s (was a forward loop until 5.08 s, then `Run_Diamond_FL_FR`) |
| run, view swinging +-40 deg at 120 deg/s: clip switches | 7, `Run_Loop_F` / `F_R_20` / `F_L_20` | 12-13, also `FR` / `FL` |
| same: foot shake p95 | 204 / 181 m/s^2 | 217 / 208 |
| same: planted-foot speed (p50) | 50 / 56 cm/s | 167-210 |

Regression (16 routes) passes as before (the standing-aim layering check and sprint's leg reach fail as before).
`v17_tab_run90_compare_1119.png`: the turn step against GASPALS'. **Open:** on a fast mouse swing our planted feet still
slide ~3-4x GASPALS'. Physics match (velocity 12 deg p50 / 18 p95 off the facing in both); the differences left are
the extra diagonal picks and GASPALS' foot placement, a Control Rig (`Procedural_Feet`, foot pinning) where this
build has the Foot Placement node.

## Locomotion layer redone as GASP's (2026-11-19)

Hand test, after four rounds of fixes: legs still shake, cross and slide when turning the mouse on the move or
reversing at any gait, Tab turns slide round; "no change"; and the question whether the method had been
contaminated. It had. The locomotion layer carried this build's own logic where GASPALS has none: the ALS facing
(rotate in place past 50 deg, eased turns toward the view) driving the capsule, home-made pivot / start / turn rules
(acceleration-against-velocity angles, hold windows, search locks), a chooser on measured speed bands, Offset Root Bone
modes switched to suit them; and the harness drove `AddMovementInput` and the control rotation directly, so what it
measured was not what a player's keys and mouse do.

Redone: every rule read from GASPALS' assets (`<STUDIO>/engine-reference/unreal/gasp/gaspals-locomotion-rules-5.8.md`;
function graphs read node by node over MCP, collapsed graphs followed) and ported as it is. ALS stays in the overlay
layering only.

- Facing: `CBP_SandboxCharacter::UpdateRotation_PreCMC` (controller rotation while strafing or aiming, else the
  movement; instant on the ground, 200 deg/s in the air). `AAnimBuildCharacter::bAlsFacing` (off) keeps the old one.
- States: `UAnimBuildMotionMatchingAnimInstance::bGaspStates`: GASP's trajectory (history 30, 15 predictions every
  0.1 s, its Idle / Moving generation data) fed to the Pose History; IsMoving / IsStarting / IsPivoting /
  ShouldTurnInPlace / interrupt mode as GASP's functions; gait from the input.
- Chooser: `build_chooser.py --gasp`, GASP's `_Dense` structure (movement mode, stance, movement state, gait; Starts,
  Pivots and Loops each alone; stops by GASP's speed thresholds).
- Databases: GASP's four schemas (`PSS_Default / _Idle / _Stop / _Jump`) and each database's cost biases
  (`build_posesearch.py` `GASP_SCHEMAS`, `gasp_db_settings`); no strafe loops.
- Pose History: 2 poses, interval 0, the bones GASP collects. Foot Placement: GASPALS' plant speed threshold 60 (was
  1: a foot was almost never planted), unalignment 200, unplant stiffness 200 / 179.
- Harness: `pie_test.py --input-route <t>:<keys>,...` holds keys on the player controller (Enhanced Input) and
  `--mouse <t0>:<t1>:<x/s>` moves the mouse (`AAnimBuildCharacter::MouseMoveOn`, MouseX axis events), the same for any
  character; `compare_picks.py` lists both characters' clips and planted-foot speeds side by side.

| Same keys and mouse, GASPALS / ours | GASPALS | ours before | ours now |
|---|---|---|---|
| keyboard S run (W + D / A every 0.4 s) | Prism > Diamond x3 > Prism | starts, loops | Prism / Diamond x3 (exit differs) |
| run reversal (W then S) | `Run_Pivot_F_B_Rfoot` > `Run_Loop_B` | | same |
| Tab, run reversal | `Run_Turn_L_180_Rfoot` | | same |
| Tab, 90 deg run turn | `Run_Turn_R_090_Lfoot` | forward loop, then `Run_Diamond_FL_FR` 0.5 s late | `Run_Turn_R_090_Lfoot`, at once |
| run, mouse swinging: planted feet | 35 / 45 cm/s | 127 / 170 | 41-49 / 33-35 |
| same: clip switches | 9 | 18 | 13-17 (also `FL` / `FR`) |
| run reversal: planted feet | 22 / 28 | 44 / 68 | 22 / 32 |

Regression (12 scripted routes): all pass but sprint's leg reach (known). Open: on mouse swings the search still adds
the diagonal loops GASPALS skips, and a turn's exit can take another turn clip (run-to-run variance is of the same
order).

## Hand test 2026-11-19: sideways sprint, Tab removed

Feedback: the Tab strafe / turn-to-movement switch is this build's own (GASPALS' character has none): remove it.
Legs shake and cross on mouse turns, S runs and reversals; quickest repro: standing, hold Shift + A for a second, D for a
second, then A, D, A, D quickly; GASPALS is fine on the same keys.

Recorded both on those keys (`--key 1.4:LeftShift:5.2 --input-route 1.5:A,2.5:D,3.5:A,4.0:D,...`). GASPALS: a run
(350 cm/s), `Run_Start_LL` then `Run_Pivot_LL_RL` / `RL_LL` at each change, 9 switches. Ours: a sprint (up to 590
cm/s) through sprint reface starts and 180 deg turns, 36 switches. GASPALS' `CBP_SandboxCharacter::CanSprint`:
`WantsToSprint` and, strafing, the input within 50 deg of the facing (turning to the movement any direction); its
Sprint databases hold forward clips only. `AAnimBuildCharacter::CanSprint` ports it; the gait asked for by Shift is a
run otherwise. After: the same 9 clips at the same times as GASPALS (planted feet 18 / 11 cm/s, GASPALS' 31 / 16);
W + Shift still sprints and its S-swings play GASPALS' sprint diamonds. Tab is no longer mapped (`ToggleStrafe` stays
callable). Open as before: on mouse swings the search still adds diagonal loops (17 switches, GASPALS' 9).

## Hand test 2026-11-19: circling at a sprint, active turn

Feedback: hold Shift + W and keep moving the mouse one way (a circle): the legs shake too much. And the turn: GASPALS
turns its body with turn animations only when aiming (right mouse) and moving the mouse; ours turns with the mouse
anyway; keep the active turn, but with the same animations as GASPALS' aimed turn (ours was monotonous).

Recorded on the same keys and mouse (`--key 1.4:LeftShift:5.0 --input-route 1.5:W,6.5: --mouse 2.0:6.0:500`).
GASPALS plays `Sprint_Start_F` to its end, then `Sprint_Loop_F` for the whole circle, every run. Ours left the start at
1.06 s for `Sprint_Loop_FR` and stayed there with the legs wrenched round (knees > 60 deg off the hips on 107 frames,
feet crossed on 82, up to 51 cm; GASPALS 4 / 8 / 8 cm).

Found by measuring rather than guessing. `pie_test.py --mm-probe` runs `PoseSearchLibrary.MotionMatch` on the live pose
history (tag `PoseHistory`, now on ours too) at given times and records the best clip and its cost; its trajectory is
recorded beside it. Same clip, same clip time, same trajectory (within cm): best loop cost 0.11 GASPALS, 0.18-0.32
ours, and 0.3-0.45 on the circle; our pose against GASPALS' own database was as far off, so the query, not the
database. A straight sprint matched (0.01 both): only the turn differed. With Orientation Warping off
(`a.AnimNode.OrientationWarping.Enable 0`) both matched (0.10 / 0.10) and ours kept `Sprint_Loop_F`.

The cause: GASPALS' per-sample nodes take several values from exposed pins, and a pin's default overrides the struct
field that `export_text()` shows. Its warping looks 0 s ahead (pin), not 0.8 (struct); ported with 0.8, a constant turn
warped the legs along the clip's future root motion and the query looked like the diagonal loop. Read from the pins
(`get_nodes_in_graph`) and ported:

- Orientation Warping `TargetTime` 0 (written through the struct only: it took effect on 2026-11-20, see below).
- GASP's two Steering nodes: animated look-ahead 0.5 s on both; the first corrects at 0.2 s, off below 10 cm/s of root
  motion and enabled by `EnableSteering` (moving or in the air: a property binding, which the graph links don't show;
  always on, the standing mouse turn was steered round and never reached the 50 deg turn-in-place offset); the second
  (procedural 1e6 s: only the clip's turn scaled) enabled while a `TurnInPlace` database plays. Alphas eased over 0.1 s
  (the sample driver).
- The steering target is the trajectory's facing at 0.5 s (`Get_DesiredFacing`).
- Offset Root Bone as GASP's node: translation half-life 0.2, rotation 0.1, `MaxTranslationError` 30, no velocity
  clamps (`build_mm.py` `OFFSET_ROOT_GASP`).
- The normalization set holds GASPALS' 25 databases only (`build_posesearch.py` `GASP_NORMALIZED`); the 527-clip
  combined database and the heavy / sprint landings are normalized alone, as there.
- `mm_abp_editor.py` found the sample-graph nodes by the first match of an object iterator, which met a stale copy of
  the graph: some sample-node edits had never reached the live chain. It now looks inside the live Motion Matching node.

| Same keys and mouse | GASPALS | ours before | ours now |
|---|---|---|---|
| sprint circle: clips | `Sprint_Start_F` > 3.78 `Sprint_Loop_F` | > 2.59 `Sprint_Loop_FR` | > 3.79 `Sprint_Loop_F` |
| sprint circle: best-loop cost | 0.14-0.21 | 0.30-0.45 | 0.15-0.17 |
| sprint circle: knees > 60 deg, feet crossed | 14 / 10 frames, 8 cm | 107 / 82, 51 cm | 19-23 / 51, 16 cm |
| sprint circle: calf jitter p95 | 236-290 | 330-440 | 219-266 |
| standing mouse turn (GASPALS aiming) | `Stand_Turn_090_R` at 2.08 s | (11-19 a.m.) same | `Stand_Turn_090_R` at 2.10 s, then `_135_R` |
| Shift + A / D | 9 switches, feet crossed 117 frames | | 9 switches, the same clips, 92 frames |

Regression: the 12 scripted routes pass but sprint's leg reach (known); the real-input routes (mouse swings, S run,
reversal, Shift + A / D) keep their clips. Open: on the circle the left foot still crosses more than GASPALS' (16 cm
against 8); on mouse swings the search still adds a diagonal loop or two.

## Hand test 2026-11-20: mouse turns on the run, Shift + A / D with 180 deg mouse turns

Feedback ("better than last time"): W + the mouse moved steadily right, W + the mouse swung back and forth, and Shift
+ A / D with the mouse swung to turn 180 deg: the legs shake, too much leg movement; GASPALS is fine on the same input.

Recorded both on those inputs. Same clips in the first two (`Run_Loop_F_R_20` / `F_L_20` / `F` at the same times), but
our feet swung wider sideways (to +-55 cm against +-36 on a steady turn) and crossed more. The hips, measured against
the root bone, sat 10.8 deg further round than GASPALS' on the same clip, same root, same velocity (the clip's own
hips: 115 deg; GASPALS 114.5, ours 103.7). Lean, overlay layering, foot placement, steering ruled out one by one
(each switched off on ours alone).

`AAnimBuildCharacter::DebugWarpNodes` (new; recorded by the harness as `warp`) reads every Orientation Warping node's
alpha, applied angle, blend weight and measured root-motion direction on any anim instance, GASPALS' included (the
per-sample graph's nodes are per-sample copies held by the anim instance). It showed:

- our post-blend Orientation Warping, meant to be off (alpha 0 in its struct), running at alpha 1 and -23 deg on the
  blended pose: warping twice. Skeletal controls show `Alpha` as a pin; an unconnected pin's default compiles, the
  struct value written by `import_text` does not;
- the same for the values ported last round through the struct: the per-sample warping's `TargetTime` pin stayed
  0.8, both steering nodes' times stayed 0.2 / 2.0. They had never taken effect.

`mm_abp_editor.py` now writes them through the pins (`BlueprintService.set_node_pin_value`): post-blend warping `Alpha`
0, per-sample `TargetTime` 0, steering `ProceduralTargetTime` 0.2 / 1e6 (the node feeding Component To Local is the
turn-in-place one) and `AnimatedTargetTime` 0.5. After: our active warp angle -6.5 deg (GASPALS -7.6), hips 4 deg off
GASPALS' (was 11).

| Same keys and mouse | GASPALS | ours before | ours now |
|---|---|---|---|
| W + mouse steady right: clips | `F_R_20` 2.49 s, `F` 3.80, `F_R_20` 3.87 | `F_R_20` 2.28 s | `F_R_20` 2.49 s, `F` 3.38, `F_R_20` 3.43 |
| same: feet crossed | 55 frames, 16 cm | 84-110, 29 cm | 14, 8 cm |
| W + mouse back and forth: feet crossed | 21 frames, 13 cm | 51, 22 cm | 4, 6 cm |
| same: calf jitter p95 | 173 / 132 | 216 / 155 | 195 / 155 |
| Shift + A + mouse 180s: calf jitter p95 | 127 / 157 | 191 / 252 | 122 / 126 |

The sprint circle now crosses its feet on 0 frames (was 51; GASPALS 10) and keeps `Sprint_Loop_F`; mouse swings
take GASPALS' 10 switches and clips; the standing mouse turn plays `Stand_Turn_090_R` at 2.10 s (GASPALS aiming 2.08);
Shift + A / D keeps GASPALS' 9 clips. Regression: the 12 scripted routes pass but sprint's leg reach (known); aim mode
failed once on a 14 cm hand step at the overlay switch, then passed twice at 2 cm (a hitch). Open: Shift + A with
180 deg mouse turns takes other clips than GASPALS (diamonds and prisms where GASPALS plays 180 deg turns), with
less jitter; an S run ends on a turn clip where GASPALS ends on a prism.

Harness: a reference run sometimes ticks at 3 fps (the editor itself, frame counter in the log; not the route); the
scripts retry a reference run under 300 frames.

## 5.8.4 Python traps (found running this)

- `AnimPoseExtensions.get_anim_pose_at_time_intervals` is not exposed; sample with `get_anim_pose_at_time`.
- The float curve enum is `RawCurveTrackTypes.RCT_FLOAT`, not `RTT_FLOAT`.
- `SkeletonModifier.get_parent_name` on a bone the mesh does not have (a merged Skeleton such as UEFN's has
  more bones than any one mesh) **asserts the editor** (`Array index out of bounds`). Read names, parents and
  transforms from the modifier's own `get_all_bone_names()`.
- `EditorAssetLibrary.duplicate_asset` on a level leaves the copy resident, and the next level load asserts the editor
  ("World Memory Leaks", `EditorServer.cpp:2544`), even after loading another level first: build test levels from
  scratch (`build/levels/`).
- A build interrupted mid-way can leave an engine plugin's `UnrealEditor.modules` with an old BuildId; the editor then
  skips that plugin and exits at startup (here `AnimationLayering`). Rebuilding the editor target rewrites them.
- `unreal.AlphaBlend(blend_time=...)` raises (no constructor arguments): edit the montage's own
  `blend_in` / `blend_out` struct and set it back.
- Folded anim node properties (most of Offset Root Bone's) cannot be changed at runtime by writing the node struct:
  mark them always dynamic on the graph node (`UAnimBuildGraphLibrary.SetAlwaysDynamicProperties`) and write the
  instance's mutable copy (`GetInstanceDataPtr`). A Skeletal Control's `Alpha` is not folded, but at Alpha 0 the node
  is not evaluated, so its smoothed state goes stale.
- Engine structs whose fields Python cannot see (`BoneReference`, `PoseSearchTrajectorySample`,
  `ControlRigAssetStrongReference`) are set with `struct.import_text("(Field=Value,...)")`.
- A Blueprint variable that is not Instance Editable (GASPALS' `OverlayPose`) cannot be set with `set_editor_property`
  on a spawned actor, `SystemLibrary` has no `set_*_property_by_name` in Python, and the console
  `set <Class> <Property> <Value>` leaves it unchanged for every value text tried (`1`, `NewEnumerator1`, `Rifle`, with and
  without the enum prefix). It is editable on the class default: `pie_test.py --pawn-default` sets it there before PIE
  and restores it after. That dirties the Blueprint and its child Blueprints in memory (never saved), so that one folder
  is passed to the MCP client's write guard for the start / stop calls only.
- When the engine's `UnrealEditor.modules` gets a new BuildId (another session rebuilt engine modules, 2026-11-06
  07:49), every project plugin built before it is skipped and the editor exits at frame 0 ("Plugin 'VibeUE' failed to
  load because module 'VibeUE' could not be found"). Rebuilding the project's editor target rewrites the manifests
  (here only metadata, 3 min).
- On this machine an external IDE agent building another project (`Stop-Process -Id <pid> -Force` before its
  `Build.bat`) killed this session's editors three times (2026-11-06). If an editor vanishes with no crash and no
  exit lines in its log, look for that before suspecting the engine.
- After a Python assertion VibeUE reports the session "recovered", but the interpreter can be left broken
  (`SystemError: unknown opcode`, `quit_editor` no longer runs). Kill the editor (this tool never dirties a
  package, so nothing is lost) and relaunch.

## Limits

- A skeleton no SkeletalMesh uses has no parent data: it is reported as not profiled, never guessed.
- Labels from motion need the key bones to move as the root, pelvis and feet: a clip whose motion is baked
  into a non-root bone is labelled in-place and its speed estimated from planted feet.
- Combat clips are recognised by name, or by a fast hand while the body stands; attack vs block vs hit react
  needs the name.
- Thresholds are relative to the rig's height (`SIG_FRAC`, `GROUND_FRAC` in `profile_rig.py`; gait by Froude
  number in `classify_anims.py`), so they hold across sizes but are starting values.

## build/ — ALS branch: state machine + cycle blending (2026-11-06)

Method: [`anim-architecture-method.md` §7](<STUDIO>/engine-reference/unreal/anim-architecture-method.md). Needs the
plugin's ALS runtime classes (`AAnimBuildALSCharacter`, `UAnimBuildALSAnimInstance`: ALS-Community's math, MIT) and the
editor helpers `UAnimBuildGraphLibrary.CreateBlendSpace / BindPinToVariable / FindGraphNode`.

```bash
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/build_als.py" <intake> <skeleton> --folder /Game/_AnimBuild/<N> --name <N> --plan-only   # what the pack supports, and why
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/build_als.py" <intake> <skeleton> --folder /Game/_AnimBuild/<N> --name <N>                # curves, blend spaces, ABP
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/build_character.py" <intake> <skeleton> --folder ... --name <N> --anim-class /Game/_AnimBuild/<N>/ABP_<N>.ABP_<N>_C     --parent /Script/AnimBuildRuntime.AnimBuildALSCharacter --props "$(cat <intake>/als_character_<N>.json)"   # speeds, per-direction speeds: written by build_als.py
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/pie_test.py" <intake> <skeleton> --level /Game/_AnimBuild/<N>/L_<N> --out <dir> [--gait walking | --strafe --rotation-mode looking_direction | --jump | --turn] --tag <t>
# a reference from another pack (another skeleton): add --ref-intake <its intake>@<its skeleton> so the lean is judged beyond each pack's own cycles
# the reference: a flat level with ALS-Community's own game mode
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/run_editor.py" "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/levels/ref_level_editor.py" --may-write /Game/_AnimBuild/AlsRef     --params '{"folder": "/Game/_AnimBuild/AlsRef", "name": "AlsRef", "game_mode": "/ALSV4_CPP/AdvancedLocomotionV4/Blueprints/GameModes/ALS_GameMode_SP.ALS_GameMode_SP_C"}'
```

What it builds (`als_editor.py`): copies of the clips with ALS's curves (FootLock only on turn clips, from the feet;
Enable_FootIK; RotationAmount from the root yaw, root locked; sync markers L / R on the cycles), one blend space per
direction (X gait 1 / 2 / 3, Y stride: 0 = the pack's `<gait>Pose_<dir>` or the idle pose, 1 = the cycle), and an ABP
whose parent is `UAnimBuildALSAnimInstance`: state machine Idle / Moving / InAir (rules on `bGroundedMoving`,
`bGroundedNotMoving`, `bIsInAir`), Moving = Blend(Blend(F, B, DirFB), Blend(L, R, DirLR), DirSide) with each blend
space's gait / stride / play rate bound to the instance, InAir = a fall-speed blend space, then spine lean / look
(ModifyBone), Slot, ALS foot locking (replace, component space), foot offsets and pelvis offset (add, world space), Leg IK.
The character binds WASD / mouse / Space / Shift (sprint) / Alt (walk) / Q (rotation mode; Tab is taken by UE 5.8's debug manager in PIE) for trying it by hand.

ALS-Community's pack (124 clips, UE 5.8.4), every route against ALS's own `ALS_CharacterBP` on the same flat level,
both characters in the same rotation mode (ALS-Community's defaults to looking direction: set it, or a route compares a
strafing reference with a turning build):

| Route | ALS reference | built `AlsL` |
|---|---|---|
| run / walk / strafe | continuity 0; torso lean 13.8 / 6.9 / 6.5 deg | 0; 11.4 / 4.7 / 5.7 deg |
| jump x4 | PASS | PASS |
| turn in place (camera +90 / -90 / 0) | 1.1-1.9 s, planted foot <= 4 cm/frame, shoulder snaps 0 | 1.0-1.4 s, <= 4 cm/frame, 0 |
| start lean peak / landing pelvis dip | 35 deg / 12 cm | 28 deg / 10 cm |

### Transition QA: frame-by-frame against the reference

Numbers alone passed a build whose torso leaned sideways and snapped back at the start of a turn (the user saw it; the
recorder had no head or shoulder tracks). Three checks were added, each first seen failing on that build:

```bash
python build/pie_test.py ... --ref-track <reference *_pie_track.json on the same route>   # torso lean within 4 deg of the reference
python build/pie_test.py ... --capture move|turn                                           # slomo 0.25, side camera, 7 frames around every switch
python build/compare_capture.py <out>/capture/L_<Ref>_<route> <out>/capture/L_<N>_<route> <out>/compare_<N>_<route>
```

Routes: `move` (start, jump, bend, stop), `turn` (standing turns), `bend` (running bends of 90 and 180 degrees), `look` (the
user's test: looking direction, running while the camera turns, then standing sweeps). `--ref-track` also compares leg
twitches (foot velocity resampled at 30 Hz of game time). The continuity check also counts shoulder-line snaps. `--capture` needs a CameraActor in the level (Python cannot spawn
into the PIE world): `levels/add_capture_cam_editor.py`; levels built since carry one. What the frames found and how
each was fixed: method doc §7.6.

Host note: when the engine's `UnrealEditor.modules` build id changes (another session rebuilt an engine module), a
project's older plugin DLLs fail to load ("module could not be found"). A full project build then also relinks the
engine module; build the plugin modules only (`Build.bat UnrealEditor Win64 Development -Project=... -Module=<each>`).

### Generality: the GASP pack (UEFN Mannequin), 2026-11-08

The planner was first run on another skeleton and naming (GASP's `SK_UEFN_Mannequin` pack) and picked 9 clips wrong,
each by a rule fitted to ALS's names. The rules are now measured: style family (`family()`), hip orientation from the
pelvis yaw (`hip_yaw()`), standing idle by pelvis height, stride poses that hold still, `Lfoot`/`Rfoot` stops, no
get-up as roll, per-direction cycle speeds (`DirSpeed*`), root lock only where the root moves, the pack's own sync
markers kept, turn blend-in no longer than the clips' rotation onset. On ALS's pack the plan is unchanged and every
route still passes. On GASP's pack: run / walk / strafe / turn / look pass; bend, move, jump and the turn capture
do not. Their cause is one gap, the pack has no lean poses and the procedural lean is calibrated at ALS's speed
(method doc §7.7). Stops that travel are left out (they need distance matching).

### Stance and actions: crouch, roll, mantle, ragdoll (2026-11-12)

`build_als.py` now also picks, by what the clips do: crouch cycles and the stand <-> crouch clips (pelvis going between
the two idles' heights), mantles (named mantle / climb, the root rises and stays up; the low one that travels least, the
high one that rises most; their root path relative to the end, 30 fps), get-ups by the side lain on, accel additives.
`als_editor.py` adds a second state machine `CrouchLocomotion` blended by `CrouchAlpha`, the accel blend space, a
`RagdollPose` snapshot blend and the montages `AM_<N>_Roll / MantleLow / MantleHigh / GetUpBack / GetUpFront`.
`AAnimBuildALSCharacter` carries ALS-Community's mantle check (ledge range from the pack's own clips, scaled by
`BodyScale`), ragdoll start / update / end and the keys: `C` stance, `Left Ctrl` roll, `R` ragdoll, `Space` mantle
when a ledge is in front, else jump. `build_character.py` places a low and a high ledge at the clips' heights.

```bash
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/pie_test.py" <intake> <skeleton> --level /Game/_AnimBuild/<N>/L_<N> --out <dir> --project-saved <Saved> --action crouch   # roll | mantle_low | mantle_high | ragdoll
```

Last run: ALS pack, 10 routes and 5 actions pass. GASP pack: crouch and both mantles pass (no usable roll or get-up
clip in the pack); jump, look, move and turnmove fail. Per-part overlay (`--overlay`, four layers by `Layering_*`
variables) builds and compiles but fails `--overlay-check` (hands 61 cm from the overlay pose): not working yet.
Findings (ragdoll flung by the physics asset's kinematic root body, signed turn-in-place delay, mantle start frame):
method doc §7.8.

### Layering, judges and the harness itself (2026-11-13)

- `--overlay <AnimSequence>@<t>` now builds ALS's layer blending in full (`build_layering()` in `als_editor.py`): the
  locomotion saved as a cached pose, a base additive (locomotion minus the stance's base pose, mesh space and local
  space), per part `TwoWayBlend(Layering_X)(locomotion, overlay + base additive x Layering_X_Add)`, a Layered Blend
  Per Bone with one branch per part, then the arms' local-space path. The weights are read from the overlay pose's own
  `Layering_*` curves at build time. A pose link feeds one input only: anything used twice goes through Save / Use
  Cached Pose (`AnimBuildGraphLibrary.set_cached_pose_name`, `add_use_cached_pose`); linking one evaluator to four
  inputs is what left the earlier per-part build in the reference pose. Not built: finger layers, hand IK, switching
  overlay states at runtime.
- `pie_test.py --overlay-state Box` puts ALS-Community's character in an overlay state, so a layered build has a
  like-for-like reference. `--action catch | catch_up` are judged (and pass on the reference too). `--rejudge` works
  with `--action`. Every ALS-branch run reports `accel additive` when the pack has accel clips.
- The poll no longer sends the whole recorder script every second (that stalled the game thread 0.2-0.4 s each time, in
  every recording so far). Foot pops are counted by velocity, since samples are not evenly spaced. `HighResShot`
  still costs ~0.4 s where a screenshot is taken: rerun an action route before believing a failure.
- A land clip that starts in the air plays from its touch-down (`land_start()`, `LandClipStart`), and the landing
  additive fades in over 0.1 s.

Last run: ALS pack `AlsQ7`: 9 of 10 routes (turnmove: the start leans 5 deg less than the reference's) and all 7 action
routes; with the Box overlay `AlsQ7ov`: walk and run pass against the reference in the Box state. GASP pack `AlsH4`:
8 of 10 routes (jump passes 1 run in 2: the stop has no stop clip; turnmove: side lean) and its 4 action routes.
What is still unlearned from ALS: method doc 7.10.

### Reading the reference's graph; ALS's states as the graph has them (2026-11-13)

`AnimBuildGraphLibrary.list_graph_nodes(blueprint)` / `describe_node(node)` return every node of every graph of a
blueprint with its properties, pin defaults, links and property-access bindings. ALS_AnimBP (2080 nodes) was read with
them; what had been reconstructed from the C++ alone was then rebuilt to match:

- accel additive: ALS's play rate (1.25) and start positions (0.15 run start, 0.1 walk to run, 0.25 pivot); pivots.
- lean additive weight: W_Gait - 1 clamped 0.5..1 (`LeanAlpha`).
- in the air (`pick_air_detail`, `UpdateAirDetail`): take-off clip by the foot behind and the speed, jump loop, flail,
  fall loops by fall speed, in-air lean, landing pose by land prediction; Land (full clip) / Land Movement (additive x 0.5).
- look (`pick_look_sweeps`): ALS's aim offset from the pack's look sweeps (blend space over the pitch, yaw as time).
- Aiming rotation mode (hold RMB) with rotate in place (`pick_rotates`).
- layer blending exactly as ALS's graph; `--overlays auto` builds every overlay pose sheet of the pack as a state
  (key E cycles them), with a finger layer and hand IK as ALS's virtual bones: each hand aims at the other hand plus
  the sheet's ik-bone offset and rotation relative to it, measured per frame at build time (method doc 7.17).

```bash
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/build_als.py" <intake> <skeleton> --folder ... --name <N> --overlays auto
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/pie_test.py" ... --action fall --ref-track <reference fall track>      # or drop
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/pie_test.py" ... --turn --rotation-mode aiming --ref-track <reference>
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/pie_test.py" ... --overlay-state Box --overlay-check <pose>@0 --ref-track <reference in Box>
```

Read from the graph and not built yet: ALS's stop (plant frames of the walk cycles + foot lock, no stop clips needed),
the weapon overlay states' own machines, right-hand IK, diagonal scale, sprint impulse. Method doc 7.11.

### The rest of ALS's kit: camera, footsteps, multiplayer, AI, debug, weapon sub-states (2026-11-14)

- camera: `intake/camera_states.py` turns a digest of ALS_PlayerCameraBehavior into `camera_states.json` (20 parameter
  sets by rotation mode x stance x gait, plus ragdoll, read off the graph's Modify Curve nodes and their links);
  `AAnimBuildALSCameraManager` runs ALS's algorithm on them (pivot between head and root, per-axis lag, offsets, r15
  sweep, first person). Keys: T swaps shoulders, V first / third person. ALS's velocity-direction camera is centred.
- footsteps: `AnimBuildFootstepNotify` at every plant of every cycle (where the foot enters its lowest tenth), blend
  spaces fire the highest-weighted sample only; sound and decal from `--footstep-sound / --footstep-decal`.
- weapon sub-states: `intake/overlay_layout.py` reads each overlay state's Relaxed / Ready / Aiming frames, aim sweeps and
  secondary-motion weight from the reference's graph; `--overlay-layout` gives them to the builder. Right-hand IK (Barrel,
  Bow) aims `hand_r` at the left hand plus the sheet's `ik_hand_r` offset, measured per frame at build time (ALS uses a
  virtual bone; the pack's skeleton is not ours to change).
- mantles onto moving platforms (the target kept in the platform's space); crouch run 200 / crouch walk 150.
- multiplayer: `Server_*` for input, `Multicast_*` for roll / ragdoll / mantle, replicated overlay state and control
  rotation. `build/net_test.py` runs a PIE listen server with one client and drives the client **by keys**
  (`AnimBuildGraphLibrary.inject_key`): a function called from editor Python runs Server RPCs in place.
- AI: `AAnimBuildALSAIController` wanders (straight moves where the level has no navmesh). Debug: 1 HUD, 2 traces.

```bash
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/intake/graph_dump.py" <camera behavior AnimBP> dump.txt && python "$DSH_UE_STUDIO_ROOT/tools/anim-build/intake/graph_digest.py" dump.txt "AnimGraph*" > digest.txt
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/intake/camera_states.py" digest.txt camera_states.json
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/intake/overlay_layout.py" <ALS_AnimBP dump> overlay_layout.json
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/build_als.py" ... --overlays auto --overlay-layout overlay_layout.json
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/build_character.py" ... --camera-states camera_states.json --footstep-sound <SoundBase> --footstep-decal <material>
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/pie_test.py" ... --action mantle_moving | camera | steps
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/build/net_test.py" /Game/_AnimBuild/<N>/L_<N>
```

Building the plugin while another editor of the same engine has Live Coding on: add `-NoHotReloadFromIDE` (UBT's
Live Coding mutex is named after the engine's `UnrealEditor.exe`, not the project). Method doc 7.12.

### Action rules, overlay variants, sprint impulse, diagonal scale, client prediction (2026-11-14)

- `intake/action_rules.py <digest dir> action_rules.json`: from ALS_CharacterBP / MantleComponent (their
  GetMantleAsset / GetRollAnimation / GetGetUpAnimation switches) and the montages' notify states: each action's end
  (ALS's roll counts as a roll for 0.93 s of its 1.5 s montage), early blend-out (mantles: from 1.0 s on input / air /
  crouch), and per overlay state the montage variant and overlay override. `build_als.py --action-rules` applies them;
  `overlay_layout.py` now also reads each state's override frames.
- sprint impulse (the forward blend space again with the impulse clip as its sprint sample, blended by the forward
  acceleration) and ALS's diagonal scale on the IK foot root.
- footsteps: a clip's own footstep notifies (ALS's) are replaced by ours at the same times (they doubled every step).
- `UAnimBuildALSMovementComponent`: the allowed gait in each saved move's compressed flags and the speeds computed per
  move. `net_test.py` measures it: 150 ms lag, run / sprint / walk, client corrections counted (24 before, 0 after).

Not done: ALS's stop (plant frame + foot lock) needs a step-back for packs without transition clips. Method doc 7.13.

### Stop without stop clips, held objects (2026-11-15)

- ALS's Pre-Stop for packs without stop clips (`bStopHold`, set by the builder): from the input's end the stride, gait
  and play rate are held and the lower foot locked, released over 0.3 s as the state blends to idle. GASP's pack: the
  stop's foot pop (1800 cm/s for 3 frames) is gone, its jump route's teleports 14 -> 5.
- held objects (ALS AttachToHand): `action_rules.py` also reads the props per overlay state; attached to the hand at
  the sheet's `ik_hand_gun` offset. `build/held_check.py <level> --ref-level <ALS character level>` compares each prop's
  place in the hand with ALS's own character (8 states, within 0.1 cm).

Not done: ALS's Plant branch (both feet up: legs to a walk cycle's planted frame) and the step back to the idle; the
bow's string. Method doc 7.14.

### Manual-test fixes: slot before the overlay, overlay stance by BasePose_CLF, footprints (2026-11-16)

- The montage slot now sits before the overlay layering, as ALS's `BaseLayer` / `(N) Turn/Rotate` slots do: turn in
  place, rotate in place (aiming) and stance changes no longer wipe the overlay and its hands for the clip's length.
- The overlay's crouch frame, crouch aim sweep and layering base pose blend by the base pose's `BasePose_CLF` curve
  (`OverlayCrouchAlpha`), so the overlay crouches with the crouch clip instead of after it.
- Footprints at the foot's rotation plus the footstep table's offset, mirrored per notify (`--footstep-table`).
- `build/compare_hands.py <ours> <reference>`: hands against ALS's character on the same route (aiming routes in the
  camera's frame); `build/footprint_check.py <level>`: prints turn with the character.

Remaining: the arms lag ALS's by 0.2-0.5 s after an 80-degree camera jump while aiming. Method doc 7.15.

- Crouched aiming turns play ALS's crouch rotate clips (`(CLF) Rotate`, `ALS_CLF_Rotate_L90 / R90`, planned per stance as
  `rotates_crouch`): with the standing rotate the crouched character stood up while it turned. `build/crouch_turn_probe.py
  <level> --mode AIMING --overlay Box` records a crouched turn frame by frame, for ours and ALS's character. Method doc 7.16.
