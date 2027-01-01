---
name: gasp-architect
description: Build native GASP Motion Matching, PoseSearch, warping, traversal, and verification workflows. Triggers on GASP, Motion Matching, PoseSearch, traversal, or 运动匹配/GASP/攀爬 requests.
user-invocable: true
metadata:
  version: 1.0.0
  verified: 2026-12-16 — Stage 0 contract review
  risk: caution
  argument-hint: <GASP architecture request>
  allowed-tools: Read, Glob, Grep, Bash, Skill, Agent
  model: sonnet
  portability: studio
  source-format: claude-code-skill
  source-path: .claude/skills/gasp-architect/SKILL.md
---

> **DSH invocation:** `/gasp-architect <GASP architecture request>`

# GASP blueprint architect

This workflow owns the GASP lane. It keeps Motion Matching and traversal authoring isolated from ALS state-machine work while sharing only the generic AnimLoco editor tools.

## Activation

- **Mandatory** for a GASP character, PoseSearch schema/database, Chooser, trajectory, warping, or traversal graph.
- Trigger when a request names Motion Matching, PoseHistory, BlendStack, OffsetRootBone, StrideWarping, OrientationWarping, or GASP traversal.
- **Not applicable** to an ALS-only state machine or an ALS-GASP linked overlay. Route those to the matching architecture skill.

## Workflow

1. Profile the skeleton geometrically and record semantic propulsion and aim domains.
2. Resolve clips by capability queries such as `@clip(role=loop, gait=run)` rather than package paths; preserve `M_Relaxed_Slide_*`, `M_Neutral_Transition_Stand_to_Crouch` / `Crouch_to_Stand`, `fall_start`, `Land_Roll`, and all short-barrier Vault/Hurdle/`Catch_Hurdle` & Climb variants. Bake `Enable_OrientationWarping` / `Enable_TurnInPlaceSteering` (`1.0` steady loops/strafes, `0.0` turns/pivots/stops/idles/jumps/slides).
3. Build native Engine `Character`/`AnimInstance` assets under `/Game/_AnimBuild/<architecture>/` (`0` empty stub functions, `0` isolated `.uasset` hot-edits, `bounds_scale = 2.0` on skeletal mesh to guard VSM dynamic shadows).
4. Require a real trajectory node (`Update_Trajectory` switching Idle vs Moving), populated PoseSearch data (`PSS_Loops` using `Trajectory + Heading + dual Phase` `0.0/-0.033s` without a Pose channel; `PoseHistory` `PoseCount >= 6, SamplingInterval <= 0.016s`; `Stand_Walk_Loops`/`Stand_Run_Loops`/`Stand_Sprint_Loops`/`Crouch_Walk_Loops` `continuing_pose_cost_bias = -0.12`, `Slide_Exit_* = -0.50`), Chooser + `On State Entry` Pose Match feeding `Blend Stack` (pure-logic State Machine restricting `InterruptOnDatabaseChange` / `bMMForceInterrupt` strictly to mode/state/gait changes on ground—never `bIsPivoting`/`TurnInPlace` or normal `ActorYaw` `gt_dy_tele` false teleport resets—with `MaxBlendInTimeToOverrideAnimation = 0.03`, `FastFeet+Root_Weight` profile, and valid `Inertialization` / `BlendTime >= 0.15s` for bidirectional `Stand <-> Crouch`), `BlendStack` `BoundGraph` safety (**rename stale `AnimGraphNode_MotionMatching_*.AnimationBlendStackGraph_0` subgraphs, prune non-default nodes, and call `disconnect_pin` on `BlendStackResult.Result` and `BlendStackInput.Pose` before wiring** so `IsNodeRootSet()` is `true` and `WorldRootYaw` is not locked at `0.0°`; wire K2 array lookups via `FUNC KismetArrayLibrary::Array_Contains` + `Cast To AnimSequenceBase` + `connect_nodes` `NodeGuid`s), warping (`FootPlacement.PlantSettings.MaxExtensionRatio = 0.98`—never `0.50`; `OrientationWarping.Alpha` & dynamic `WarpingSpace` bound with `TargetTime = 0.8`; rate-limited `GetTransformTrajectorySampleAtTime(Trajectory, 0.50, false).Facing` feeding `DesiredFacing`; `Steering_Moving` `ProceduralTargetTime = 0.2`, `AnimatedTargetTime = 2.0`, `DisableSteeringBelowSpeed = 10.0`, `BlendOption = Linear`, `CurrentAnimAsset`, `CurrentAnimAssetTime` bound; `OffsetRootBone` released in Air/Traversal/Idle), ground-normal `VectorSpringInterp` Root Damping with `SpringArm` attached to `Mesh` socket `"root"` (`AttachToName="root"`, `RelativeLocation.Z ~130–140 cm`, `bInheritPitch/Yaw=true`), and multi-variant `CHT_Traversal` + `MotionWarping` (`FrontLedge`/`BackLedge`/`BackFloor`, full-duration timer with clearance check, `UnCrouch` + `Mesh.Z` ground sync, and `S09a/b` `FrontLedge` hand brace). On Slide (`S10_SlideCancel_Jump`), pressing `SpaceBar` cancels Slide cleanly into `Stand/Move` WITHOUT launching Jump / `InAir` (`P0-30`).
5. Run compile (`100% AssetRegistry`), dependency firewall, `0/0/0` cold-boot, paired PIE (`>= 30 Hz`, running `class_prewarm_overlays` 12 steps before `S02_` to pre-compile prop shaders before `S11`, covering `S03b`, `S03c`, `S03d_Mouse_Sway_Small_And_Large` Walk & Run `±15°–35°` / `±90°–180°`, `S05b`, `S07c`, `S08..S08e`, `S09a/b`, `S10`/`S10b` vs `Mover`, `S10_SlideCancel_Jump` [`P0-30`]), and 4-view `SceneCapture2D` + `read` visual audits (`Gate P0-G5`) on the **single final build** (diagnosing with Rewind Debugger and Pose Search Debugger `Channel Breakdown`). Missing runtime evidence remains an explicit failure.

## Verification Checklist

- [ ] Generated character and AnimInstance parents resolve to Engine-native classes (`0` `AnimGraphNode_AnimBuild*`, `0` empty graphs, `bounds_scale = 2.0`).
- [ ] PoseSearch databases contain `> 0` poses, loop schemas use `Trajectory + Heading + dual Phase` (`0.0/-0.033s`) curve channels instead of Pose channels, `Stand_*_Loops`/`Crouch_Walk_Loops` have `continuing_pose_cost_bias = -0.12` (`Slide_Exit_* = -0.50`), `PoseHistory` has `PoseCount >= 6` (`<= 0.016s`), and pruning preserves core 18-clip loops.
- [ ] `BoundGraph` (`bs_graph`) renamed stale `AnimationBlendStackGraph_0`, pruned non-default nodes, called `disconnect_pin` on `BlendStackResult.Result` & `BlendStackInput.Pose` (`IsNodeRootSet() == true`), and wired K2 array wildcards via `Array_Contains` + `Cast To AnimSequenceBase` + `connect_nodes` (`NodeGuid`s).
- [ ] Mouse sway anti-twitch (`P0-28`/`P0-31`): `FootPlacement.MaxExtensionRatio == 0.98`, zero `gt_dy_tele` normal-yaw teleport resets, `Enable_OrientationWarping` baked + bound, `OrientationWarping.TargetTime == 0.8`, `DesiredFacing` fed from `GetTransformTrajectorySampleAtTime(..., 0.50, false).Facing`, `Steering_Moving` (`ProceduralTargetTime=0.2`, `AnimatedTargetTime=2.0`, `DisableSteeringBelowSpeed=10.0`, `BlendOption=Linear`) + `CurrentAnimAsset`/`CurrentAnimAssetTime` bound, `InterruptOnDatabaseChange` restricted to mode/state/gait changes, and `S03d_Mouse_Sway_Small_And_Large` passes Walk/Run parity (`P0-28` open metric deltas closed).
- [ ] Pure-logic State Machine triggers `On State Entry` Chooser Pose Match -> `Blend Stack` with `Interrupt Mode` on frame-0 moving `Jump` (`0` airborne walk frames, `P0-23`/`P0-16`), non-zero blend duration on bidirectional `Stand <-> Crouch` (`S05b`, `P0-26`), and `SpaceBar` during Slide cancels to `Stand/Move` WITHOUT Jump/`InAir` (`P0-30` rule override — pending live verification).
- [ ] Root damping applies only along the ground normal (`VectorSpringInterp`), `SpringArm` attaches to `Mesh:root` (`AttachToName="root"`) with pitch/yaw parity (`P0-1`/`P0-4`), and Active Ragdoll GetUp follows the 4-step `Override Pose History from Owning Mesh` + `CHT_GetUpMontages` (`0.4` mult / `0.04s`) flow when enabled.
- [ ] `CHT_Traversal` selects `>= 2` discrete short-barrier variants (`P0-10`), `W+Space` resumes walk immediately (`P0-11`), `C+W+Space` / `LeftControl+W+Space` exits grounded (`P0-12`), `S09a/b` hands brace solidly on `FrontLedge` (`P0-25`), and `S10`/`S10b` slides stay grounded and match `Mover` entry (`P0-6`/`P0-8`/`P0-20`).
- [ ] `S03b` backward walk advances monotonically (`P0-G1`) and `S03c` fast/slow camera turns re-orient cleanly (`P0-9`).
- [ ] Verification report contains `100%` compile, dependency, `0/0/0` cold-boot, single-build provenance, 4-view `read` visual confirmation, and paired PIE result fields.

## Agent handoff

The owner is `gasp-blueprint-architect`. Spawn it via `Agent` for GASP Motion Matching implementation and graph review. Route native AnimGraph/PoseSearch questions to `ue-animation-specialist` and Blueprint graph questions to `ue-blueprint-specialist`. Include the semantic recipe, pairing manifest, changed asset paths, compile output, dependency audit, cold-boot log audit, and PIE report path in the handoff.

## Related

- `CONTRACT.md`
- `references/gasp-topology.md`
- `/anim-architect`
