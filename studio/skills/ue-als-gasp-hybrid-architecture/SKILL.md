---
name: ue-als-gasp-hybrid-architecture
description: Engine-neutral guidance for the ALS-GASP hybrid boundary between Motion Matching locomotion and native linked overlay layers. Triggers on hybrid animation, linked layers, weapon overlays, or leg isolation. 中文触发：ALS-GASP、混合动画、链接层、武器覆盖。
user-invocable: true
metadata:
  version: 1.0.0
  verified: 2026-12-16 — Stage 0 contract review
  risk: safe
  argument-hint: <hybrid architecture question>
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-als-gasp-hybrid-architecture/SKILL.md
---

> **DSH invocation:** `/ue-als-gasp-hybrid-architecture <hybrid architecture question>`

# ALS-GASP hybrid architecture

Keep the GASP base responsible for trajectory, Motion Matching, warping, and traversal. Keep overlay pose and aim presentation in a native linked layer with a declared interface.

## Activation

- Mandatory when a GASP base must accept ALS-style weapon or aim overlays.
- Trigger when a task mentions linked layers, `LayeredBoneBlend`, `Layering_Legs`, or per-weapon aim states.
- Not applicable to an ALS-only state machine or a GASP-only locomotion graph.

## Principles

- Keep the GASP base responsible for trajectory, Motion Matching, warping, and traversal (including pure-logic State Machine `On State Entry` Chooser Pose Match -> `Blend Stack` with `Interrupt Mode`, `PSS_Relaxed_Loops` `Trajectory + Heading + dual Phase` `0.0/-0.033s` curve matching with `PoseHistory` `PoseCount >= 6 / SamplingInterval <= 0.016s`, ground-normal `VectorSpringInterp` Root Damping / `SpringArm` attached to `Mesh:root` with safe ragdoll detach/re-attach, multi-variant `CHT_Traversal` with `FrontLedge` hand-brace, valid `Stand <-> Crouch` blend duration, and Active Ragdoll `Override Pose History from Owning Mesh` + `CHT_GetUpMontages` `SelectedTime` + `0.4` speed recovery before the layer boundary).
- Blend only the semantic overlay domain (`LayeredBoneBlend` at `spine_01` with `Mesh Space Rotation Blend`, `Layering_Legs = 0`, `Layering_Pelvis = 0`). Lower-body isolation (`< 1.0°` crouch-aim drift) is an explicit value and a graph invariant.
- Use native interface and AnimInstance classes, ensuring `Update_MotionMatching` / `ABP_LayerBlending` never freeze in Idle and `DefaultSlot` does not bypass `PoseSnapshot` blend on Ragdoll GetUp frame 0.
- Match held-prop mesh, attachment socket, and relative transform alongside left-hand `TwoBoneIK` grip (`<= 1.5 cm`) across every overlay state.
- Verify the base and overlay independently before paired runtime comparison (`>= 30 Hz`) and 4-view visual inspection.

## Verification Checklist

- [ ] Base graph contains native Motion Matching (`PSS_Loops` dual `Phase`, `PoseCount >= 6`), `SpringArm -> Mesh:root`, and multi-variant `CHT_Traversal` nodes (`0` idle-freeze).
- [ ] Linked overlay implements the native animation layer interface (`0` `AnimGraphNode_AnimBuildLayering`).
- [ ] `Layering_Legs = 0` and `Layering_Pelvis = 0` where strict isolation is required (`< 1.0°` crouch-aim leg drift).
- [ ] Weapon grip uses native `TwoBoneIK` (`<= 1.5 cm`), authored aim poses (`0..8`), and matching held-prop attachment transforms.
- [ ] Active Ragdoll executes `CreatePhysicsAsset` + `OverridePoseHistoryFromOwningMesh` + `CHT_GetUpMontages` (`0.4` mult / `0.04s`) with `30 Hz+` GetUp smoothness.
- [ ] Dependency audit finds no private runtime parent or custom layering node, and 4-view visual inspection passes.

## Related

- `references/layer-boundary.md`
