---
name: ue-als-blueprint-architecture
description: Engine-neutral guidance for native ALS Blueprint state machines, curves, BlendSpaces, overlays, IK, and action extensions. Triggers on ALS architecture, Slide, TurnInPlace, or state-machine animation. 中文触发：ALS、滑铲、状态机、脚锁。
user-invocable: true
metadata:
  version: 1.0.0
  verified: 2026-12-16 — Stage 0 contract review
  risk: safe
  argument-hint: <ALS architecture question>
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-als-blueprint-architecture/SKILL.md
---

> **DSH invocation:** `/ue-als-blueprint-architecture <ALS architecture question>`

# Native ALS Blueprint architecture

Use the project’s native `AnimInstance`, `AnimLayerInterface`, `BlendSpace`, and state-machine assets. Resolve skeleton roles from geometry and motion so a rig does not depend on names such as `foot_l`.

## Activation

- Mandatory when an ALS state machine, curve bake, overlay, foot lock, or action extension is designed.
- Trigger when a locomotion graph needs a native Slide state or transition AST.
- Not applicable to GASP Motion Matching data or engine-specific editor authoring APIs.

## Principles

- Keep propulsion, stance, overlay, and aim as explicit domains; compute camera pitch/yaw from `GetOwningPlayerController().GetControlRotation()` in `PlayerCameraManager` so pitch is never zeroed.
- Treat curves and sync markers as authored data with a deterministic source-to-copy manifest. When bringing clips from another skeleton (e.g., UEFN Slide), **always** perform a clean-room `IK-Retarget` in transient staging rather than raw-importing onto mismatched rest-pose bones.
- Make every transition condition inspectable and testable. Empty graphs and implicit fallback poses are invalid.
- Prevent backward foot pinning (`FootLock_L/R`), moving `TurnInPlace`, `15°/30°` slope lateral leg splay (`LegIK` hinge/pole limits), and premature post-mantle locomotion restore. Drive 2m Mantle with `PositionCorrectionCurve` `XY`-vs-`Z` alphas so vertical lift does not precede horizontal approach.
- Orient non-native sloped Slide with **pitch-only** `FootOut` alignment (`<= 12°` coronal roll), Sprint-only entry gating (`> 450 cm/s`), natural deceleration exit, floor-Z safety (`>= -1.5 cm`), and ceiling-checked Jump cancel.
- Gate `LeftHandIK` (`TwoBoneIK` / `VB hand_r->hand_l`) strictly by `Enable_HandIK_L` (active on two-handed Rifle/Pistol2H/Barrel, inactive on 1H/Torch/Binoculars/Box; `Bow` uses `HandIK_R`), aligning `JointTarget` pole vectors to prevent wrist twist or `30 Hz+` jitter across all overlays.

## Verification Checklist

- [ ] Curves (`MantleCurves`, `Weight_Gait`, `FootLock_L/R`, `Enable_HandIK_L/R`, `Layering_*`) and sync markers are present on the generated sequence copies; cross-skeleton imports used clean-room IK retargeting.
- [ ] State machines contain states, Conduits, and connected transition ASTs (`0` empty stubs).
- [ ] Walk/Slope/Mantle preserve forward foot progression, `<= 6°` uphill/downhill leg splay, symmetric `TurnInPlace` `FootLock` release, `XY-Z` Mantle curve parity, and post-vault leg swing recovery.
- [ ] Slide and other extensions have authored clips, Sprint-only + natural-decel + floor-Z guards, ceiling-checked Jump cancel, smooth entry (`<= 28°/frame`), and pitch-only slope orientation.
- [ ] Ragdoll uses a valid `PhysicsAsset`, capsule-to-pelvis tracking, `SavePoseSnapshot`, prone/supine `bRagdollFaceUp`, and smooth `30 Hz+` GetUp blending.
- [ ] Overlays verify `LeftHandIK`/`JointTarget`/elbow-twist/steady-jitter (`P0-27` active R44 repair gate) and held-prop attachment across every overlay index.
- [ ] The graph compiles on the pinned engine with zero errors and passes 4-view visual inspection.

## Related

- `references/curve-contract.md`
