---
name: als-architect
description: Build native ALS locomotion state machines, curves, BlendSpaces, overlays, IK, camera, and action extensions. Triggers on ALS, Slide, foot lock, TurnInPlace, or ALS/滑铲/脚锁 requests.
user-invocable: true
metadata:
  version: 1.0.0
  verified: 2026-12-16 — Stage 0 contract review
  risk: caution
  argument-hint: <ALS architecture request>
  allowed-tools: Read, Glob, Grep, Bash, Skill, Agent
  model: sonnet
  portability: studio
  source-format: claude-code-skill
  source-path: .claude/skills/als-architect/SKILL.md
---

> **DSH invocation:** `/als-architect <ALS architecture request>`

# ALS blueprint architect

This workflow owns the ALS lane. It provides native state-machine construction and curve-driven locomotion without borrowing GASP Motion Matching nodes.

## Activation

- **Mandatory** for ALS state machines, BlendSpaces, TurnInPlace, foot locking, pelvis offset, overlay states, or camera behavior.
- Trigger for an ALS-native action extension such as Slide, Roll, Mantle, or Ragdoll transitions.
- **Not applicable** to a GASP Motion Matching base or an ALS-GASP linked overlay. Route those to the matching architecture skill.

## Workflow

1. Profile the rig and classify clips from motion, with names used only as a cross-check.
2. Bake ALS curves (`Weight_Gait`, `BasePose_N/CLF`, `Enable_Transition`, `RotationAmount`, `FootLock_L/R`, `Layering_*`, `Enable_HandIK_L/R`, `MantleCurves`) and `Left`/`Right` sync markers into generated sequence copies under `/Game/_AnimBuild/als/`. When importing external/UEFN clips (such as `M_Neutral_Slide_FootOut_*`), **always** import onto the source skeleton and run clean-room `RetargetAnimSequencesCleanRoom` onto the target skeleton—never raw-import mismatched rest-pose FBXs (`Z=500 cm` bone explosion).
3. Build native Grounded, InAir, Mantle, Ragdoll, Conduit, and StateAlias graphs with explicit transition ASTs (`0` empty helper stubs, `0` isolated `.uasset` hot-edits).
4. Add six-direction BlendSpaces, symmetric `TurnInPlace`/`RotateInPlace` (`FootLock_L/R` clean release, zero moving `TurnIP`), forward foot progression (`FootLock` release on move, `thigh/calf` rotational jerk `P0-G2`, `15°/30°` uphill/downhill leg splay `<= 6°` `P0-G7`), `PelvisOffset` + `LegIK`, `PCM` camera pitch/yaw (`ControlRotation`), 13 distinct overlays (`0..12`, with `LeftHandIK` / `JointTarget` / arm-twist / `30Hz+` steady jitter / held-prop parity — **`P0-27`**, verified clean by user Snapshot v3 playtest; protect with zero regression), and `CreatePhysicsAsset` + `RagdollUpdate` capsule-to-pelvis tracking + prone/supine `bRagdollFaceUp` + `SavePoseSnapshot("RagdollPose")` + `30 Hz+` GetUp smoothness (`P0-22`).
5. Author `Mantle` (`PositionCorrectionCurve` `XY`-vs-`Z` parity preventing pre-ledge vertical float `P0-18`, post-vault `Grounded` leg-swing recovery `P0-13`, non-premature input restoration `P0-G4`) and `Slide` (`P0-14` Sprint-only `> 450 cm/s` gate + natural decel + `>= -1.5 cm` floor-Z guard, **`P0-29`** smooth `~0.18–0.22s` `Slide -> Stand/Move` `CapsuleHalfHeight`/actor `Z`/`Mesh.Z`/`SlideSlopeAlpha` interpolation with `InterpSpeed = 10.5` + `0.26–0.28s` crossfade without 1-frame `40.5 cm` `StopSlide` snap [strictly protecting all other verified ALS behaviors], **`P0-30`** ceiling-checked `SpaceBar` Jump-less cancel to `Stand/Move` or `Crouch` without `InAir`/Jump [overrides `P0-15`], `P0-19` smooth entry `<= 28°/frame`, `P0-24` pitch-only `FootOut` slope alignment with `<= 12°` coronal roll & `15°/30°` sagittal pitch tracking).
6. Compile (`100% AssetRegistry`), run dependency firewall, `0/0/0` cold-boot log audit, paired PIE (`>= 30 Hz`, running `class_prewarm_overlays` 12 steps before `S02_` to pre-compile prop shaders before `S11`), and 4-view `SceneCapture2D` + `read` visual audits (`Gate P0-G5`, including `S11` weapon close-ups & `S10`/`S10b` slopes) on the **single final build**.

## Verification Checklist

- [ ] Required ALS curves, `MantleCurves`, and `Left`/`Right` sync markers are present on generated sequence copies; external Slide FBXs were IK-retargeted cleanly (no raw rest-pose import).
- [ ] Grounded, InAir, Mantle, Slide, and Ragdoll state machines have real states, Conduits, StateAliases, and connected transition ASTs (`0` empty stubs, `0` isolated `.uasset` hot-edits).
- [ ] Walk/Run/Slope (`S03`/`S03b`/`S04`/`S06`/`S06b`): `0` moving `TurnIP`, forward foot progression (`P0-2`), `thigh/calf` jerk (`P0-G2`), `15°/30°` uphill/downhill leg splay `<= 6°` (`P0-G7`), and `S02` symmetric `FootLock_L/R` release (`P0-17`).
- [ ] Vault/Mantle (`S08*`/`S09a`/`S09b`): `Z`-lift & rate parity (`P0-2`), `0.0 cm` clipping (`P0-G3`), non-premature input restore (`P0-G4`), post-vault leg swing (`P0-13`), and 2m Mantle `XY-Z` curve parity (`P0-18`).
- [ ] Slide (`S10`/`S10b`/`S10b_30deg`/`S10c`/`S10_SlideCancel_Jump`): Sprint-only `> 450 cm/s` gate + natural decel + floor-Z guard (`P0-14`), smooth `~0.18–0.22s` `Slide -> Stand/Move` exit + `0.26–0.28s` crossfade without 1-frame `40.5 cm` snap (`P0-29`, pending live verification), ceiling-checked `SpaceBar` cancel to `Stand/Move` (or `Crouch`) WITHOUT Jump/`InAir` (`P0-30` rule override — pending live verification), smooth entry `<= 28°/frame` (`P0-19`), and pitch-only `FootOut` slope alignment (`P0-24`).
- [ ] Ragdoll (`S12`): `CreatePhysicsAsset` + `RagdollUpdate` capsule tracking + prone/supine `bRagdollFaceUp` + `SavePoseSnapshot` + `30 Hz+` GetUp smoothness (`P0-22`).
- [ ] Overlays (`S11`, `P0-27`): all `0..12` overlays use distinct clips, `Rifle`/`Pistol2H`/`Barrel` `HandIK_Left` (`<= 1.5/2.0 cm`), `Bow` `HandIK_Right`, `<= 6°` arm twist, `>= 30 Hz` steady jitter, and held-prop transform parity (strictly protected against regression).
- [ ] Generated parents are Engine-native (`0` `AnimGraphNode_AnimBuild*`), and single-build provenance + `100%` compile + `0/0/0` cold boot + 4-view `read` visual confirmation (`Gate P0-G5`) all pass.

## Agent handoff

The owner is `als-blueprint-architect`. Spawn it via `Agent` for ALS state-machine, curve, BlendSpace, overlay, IK, and extension implementation and review. Route native AnimGraph/transition-math questions to `ue-animation-specialist` and Blueprint graph questions to `ue-blueprint-specialist`. Include the semantic recipe, pairing manifest, changed asset paths, curve/marker report, compile output, dependency audit, cold-boot log audit, and PIE report path in the handoff.

## Related

- `CONTRACT.md`
- `references/als-state-machine.md`
- `/anim-architect`
