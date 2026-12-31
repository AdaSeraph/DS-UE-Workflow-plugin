---
name: als-gasp-architect
description: Build the native ALS-GASP hybrid with a GASP Motion Matching base, linked overlay layers, weapon aim poses, and strict leg isolation. Triggers on ALS-GASP, hybrid overlay, linked layer, or ALS-GASP/混合层 requests.
user-invocable: true
metadata:
  version: 1.0.0
  verified: 2026-12-16 — Stage 0 contract review
  risk: caution
  argument-hint: <ALS-GASP hybrid request>
  allowed-tools: Read, Glob, Grep, Bash, Skill, Agent
  model: sonnet
  portability: studio
  source-format: claude-code-skill
  source-path: .claude/skills/als-gasp-architect/SKILL.md
---

> **DSH invocation:** `/als-gasp-architect <ALS-GASP hybrid request>`

# ALS-GASP hybrid architect

This workflow owns the hybrid lane. GASP supplies locomotion and traversal. A native AnimLayerInterface and linked overlay AnimInstance supply weapon and aim presentation.

## Activation

- **Mandatory** for ALS-GASP, GASP base plus ALS overlay, linked animation layers, weapon aim poses, or AO sweep requests.
- Trigger when leg isolation, `ALI_OverlayBase`, `ALI_OverlayPose`, or per-weapon Relaxed/Ready/Aiming states are requested.
- **Not applicable** to an ALS-only BlendSpace state machine or a GASP-only character.

## Workflow

1. Build and verify the GASP base first (`PSS_Loops` with `Trajectory + Heading + dual Phase` `0.0/-0.033s` and no Pose channel; `PoseHistory` `PoseCount >= 6, SamplingInterval <= 0.016s`; `Stand_Walk_Loops`/`Stand_Run_Loops`/`Stand_Sprint_Loops`/`Crouch_Walk_Loops` `continuing_pose_cost_bias = -0.12`, `Slide_Exit_* = -0.50`; `SpringArm -> Mesh:root` `AttachToName="root"`, `RelativeLocation.Z ~130–140 cm`; `bounds_scale = 2.0` on skeletal mesh; `OffsetRootBone` released in Air/Traversal/Idle; **`BoundGraph` `IsNodeRootSet()` guard**: rename stale `AnimationBlendStackGraph_0`, prune non-default nodes, call `disconnect_pin` on `BlendStackResult.Result` & `BlendStackInput.Pose` before wiring so `WorldRootYaw` is not locked at `0.0°`, and wire K2 arrays via `Array_Contains` + `Cast To AnimSequenceBase` + `connect_nodes` `NodeGuid`s; **`P0-28`/`P0-31` mouse-sway parity**: `FootPlacement.PlantSettings.MaxExtensionRatio = 0.98`, zero `gt_dy_tele` normal-yaw teleport reset, `Enable_OrientationWarping` baked & bound + dynamic `WarpingSpace` + `TargetTime = 0.8`, rate-limited `GetTransformTrajectorySampleAtTime(..., 0.50, false).Facing` -> `DesiredFacing`, `Steering_Moving` `ProceduralTargetTime = 0.2`, `AnimatedTargetTime = 2.0`, `DisableSteeringBelowSpeed = 10.0`, `BlendOption = Linear` + `CurrentAnimAsset`/`CurrentAnimAssetTime` bound, `InterruptOnDatabaseChange` restricted to mode/state/gait changes on ground, `MaxBlendInTimeToOverrideAnimation = 0.03` + `FastFeet+Root_Weight`; multi-variant `CHT_Traversal` with `FrontLedge` hand-brace `P0-25`; `P0-21` zero idle-freeze across Walk/Run/Sprint/Jump/Traversal/Slide/Overlays; frame-0 moving jump `P0-23`/`P0-16`; `Mover`-matched Slide entry & ground contact `P0-8`/`P0-20`; `SpaceBar` during Slide canceling cleanly to `Stand/Move` WITHOUT Jump/`InAir` [`P0-30`]; and valid `Inertialization`/`BlendTime >= 0.15s` on bidirectional `Stand <-> Crouch` `S05b` [`P0-26`, `10/10 PASS`]).
2. Author a native `AnimLayerInterface` (`ALI_OverlayBase` / `ALI_OverlayPose`), linked overlay `ABP_LayerBlending` (`UAnimInstance`), and per-weapon pose assets (`0..8`, `Relaxed/Ready/Aiming` + `AO_*_Sweep`).
3. Use `LayeredBoneBlend` at `spine_01` with `Layering_Legs = 0`, `Layering_Pelvis = 0`, `Mesh Space Rotation Blend`, and native `TwoBoneIK` for left-hand weapon grip (`<= 1.5 cm`), keeping `Overlay` `HeldObjectRoot`/socket relative transforms matching reference (`P0-27`).
4. Author active Ragdoll + 4-step UFSH2026 GetUp (`P0-22`): `CreatePhysicsAsset` (`PA_*`), `X = ToggleRagdoll` preserving `R = bWantsToReady`, `SavePoseSnapshot("RagdollPose")` + `OverridePoseHistoryFromOwningMesh` **before** disabling physics/resetting mesh, `CHT_GetUpMontages` (`PSD_GetUp` `MotionMatch` passing `SelectedTime`), `0.4` velocity multiplier / `0.04s` restore, and non-zero `PoseSnapshot` blend not bypassed on frame 0 by `DefaultSlot` (`30 Hz+` GetUp smoothness). Detach/track `SpringArm` safely during ragdoll and re-attach cleanly on `StopRagdoll`.
5. Validate overlay, aim sweeps (`< 1.0°` crouch-aim leg drift), ragdoll, **`S03d_Mouse_Sway_Small_And_Large`** (Walk & Run, `±15°–35°` small & `±90°–180°` large sway — `P0-28`/`P0-31` pending Snapshot v4 live verification), **`S10_SlideCancel_Jump`** (`P0-30` pending live verification), and locomotion on the **single final build** (`100% AssetRegistry` compile, dependency firewall, `0/0/0` cold boot, `>= 30 Hz` paired PIE, and 4-view `SceneCapture2D` + `read` visual audits `Gate P0-G5`, `0` isolated `.uasset` hot-edits).

## Verification Checklist

- [ ] The base uses real PoseSearch Motion Matching (`PSS_Loops` dual `Phase`, `PoseCount >= 6`), `SpringArm -> Mesh:root`, `bounds_scale = 2.0`, and multi-variant `CHT_Traversal` (`0` idle-freeze `P0-21`, `0` empty stubs).
- [ ] Mouse sway anti-twitch (`P0-28`/`P0-31` — pending Snapshot v4 live verification): `MaxExtensionRatio == 0.98`, zero `gt_dy_tele` normal-yaw teleport resets, `Enable_OrientationWarping` baked + bound, `DesiredFacing` fed from `GetTransformTrajectorySampleAtTime(..., 0.50, false).Facing`, both `Steering` nodes bound (`AnimatedTargetTime=0.5`, `CurrentAnimAsset`, `CurrentAnimAssetTime`), `InterruptOnDatabaseChange` restricted to mode/state/gait changes, and `S03d_Mouse_Sway_Small_And_Large` passes Walk/Run parity.
- [ ] Overlay assets inherit from Engine `AnimInstance` and implement the native layer interface (`0` `AnimGraphNode_AnimBuildLayering`, `0` ALS BlendSpace-only substitute).
- [ ] `Layering_Legs = 0` and `Layering_Pelvis = 0` (`< 1.0°` crouch-aim leg drift), and `TwoBoneIK` left-hand grip (`<= 1.5 cm`) + held-prop socket/transform parity (`P0-27`) are verified.
- [ ] Every requested weapon (`0..8`) exposes Relaxed, Ready, and Aiming poses with authored AO sweeps.
- [ ] Traversal (`S08*`/`S09a/b`) matches `>= 2` variants (`P0-10`), `0.0 cm` clipping (`P0-G3`), immediate `W+Space` walk (`P0-11`), grounded `C+W+Space` exit (`P0-12`), and solid `FrontLedge` hand-brace (`P0-25`).
- [ ] Slide (`S10`/`S10b`/`S10_SlideCancel_Jump`) stays grounded (`P0-8`), matches `Mover` entry (`P0-20`), and `SpaceBar` cancels cleanly to `Stand/Move` WITHOUT Jump/`InAir` (`P0-30` rule override — pending live verification); moving jumps emit `0` airborne walk frames (`P0-16`/`P0-23`); `S05b` `Stand <-> Crouch` (`P0-26`) blends smoothly (`10/10` in `pie_snapshot_v3_fast`).
- [ ] Ragdoll (`S12`, `P0-22`) uses `CreatePhysicsAsset`, `OverridePoseHistoryFromOwningMesh` + `PSD_GetUp` `MotionMatch`, `X=Ragdoll / R=Ready` split, and canonical `30 Hz+` GetUp smoothness.
- [ ] Single-build provenance, `100%` compile, `0/0/0` cold boot, `0` isolated `.uasset` hot-edits, and 4-view `read` visual confirmation (`Gate P0-G5`) all pass.

## Agent handoff

The owner is `als-gasp-blueprint-architect`. Spawn it via `Agent` for ALS-GASP hybrid Motion Matching base, linked overlay layers, weapon aim poses, and strict leg-isolation implementation and review. Route native AnimGraph/layering questions to `ue-animation-specialist` and Blueprint graph questions to `ue-blueprint-specialist`. Include the semantic recipe, pairing manifest, changed asset paths, leg-isolation check, compile output, dependency audit, cold-boot log audit, and PIE report path in the handoff.

## Related

- `CONTRACT.md`
- `references/hybrid-layering.md`
- `/anim-architect`
