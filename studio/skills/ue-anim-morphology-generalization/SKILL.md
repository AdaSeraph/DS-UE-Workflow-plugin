---
name: ue-anim-morphology-generalization
description: Generalize animation tooling across biped, quadruped or multileg, and limbless aquatic morphology from geometry and motion. Triggers on species-agnostic rigs, semantic bones, dog/fish packs, or morphology classification. 中文触发：跨物种、双足、四足、无足鱼、骨骼泛化。
user-invocable: true
metadata:
  version: 1.0.0
  verified: 2026-12-16 — Stage 0 contract review
  risk: safe
  argument-hint: <morphology question>
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-anim-morphology-generalization/SKILL.md
---

> **DSH invocation:** `/ue-anim-morphology-generalization <morphology question>`

# Animation morphology generalization

Infer functional chains from parent hierarchy, reference-pose geometry, and sampled motion. Names can improve confidence but cannot be the only source of truth.

## Activation

- Mandatory when a builder must support more than one skeletal naming convention or species.
- Trigger for biped/quadruped/multileg/aquatic-limbless classification or semantic propulsion and overlay domains.
- Not applicable when a task is intentionally limited to a single authored skeleton and names are part of its public contract.

## Principles

- Derive root, body, spine, limb chains, contacts, and tail from geometry.
- Represent semantic slots as queries such as `@propulsion.limb[*].tip`, `@overlay.root`, and `@aim.head`.
- Keep the output deterministic, include confidence and notes, and preserve disagreements for review.
- **Quadruped (`Dog_*`) 240 FPS Analytical IK Upsampling**: Fast quadruped Trot/Gallop loops authored at `30 FPS` suffer SLERP chord sagitta (`~-0.48 cm` / `29 cm/s` Z-dip on limb midpoints), creating paw snap/twitch during `LegIK` / `FootPlacement`. Upsample quadruped locomotion loops to **`240 FPS`** using two-bone analytical IK before baking curves; drive 4-paw IK (`PawTarget_0..3`, `PawIKAlpha`) from terrain traces, quantize `GaitIndex` piecewise (`1.0 / 2.0 / 3.0`), include `Start / Pivot_180 / Stop / Fall / Turn90 / Turn180 / Vault_Low / Mantle_1m`, wire `MotionWarping` + `DefaultSlot` for Dog traversal, and assert `<= 14.0 cm/frame` component-space paw delta at `>= 50 Hz` plus `<= 4.0 cm/s` stance skate.
- **Aquatic Limbless (`Fish_*`) 3D Swimming**: Never force ground foot-lock IK or biped capsule assumptions onto aquatic limbless rigs. Drive 3D swimming via `BS_Fish_Swim3D` `(Speed3D, PitchDeg)` with `Hover <-> Swimming` transitions, pitch/yaw 3D steering, and an anterior-only overlay branch filter (`Head`/`Fin`) that leaves `SpineMid`/`CaudalTail` wave motion untouched.

## Verification Checklist

- [ ] Non-standard names produce the same semantic roles as named fixtures.
- [ ] Biped, quadruped/multileg, and limbless profiles have distinct morphology labels.
- [ ] Propulsion and overlay/aim domains are present in the profile.
- [ ] Quadruped loops use `240 FPS` analytical IK upsampling, 4-paw `PawTarget_0..3` terrain IK, quantized `GaitIndex`, `MotionWarping` traversal, `<= 14.0 cm/frame` paw delta (`>= 50 Hz`), and `<= 4.0 cm/s` stance skate.
- [ ] Aquatic limbless (`Fish`) uses `BS_Fish_Swim3D` `(Speed3D, PitchDeg)` 3D swimming, anterior-only overlay branch filter, and zero ground foot-lock IK.
- [ ] Pairing manifests are deterministic under stable input ordering and contain no hard-coded `foot_l` slot.

## Related

- `references/morphology-fixtures.md`
