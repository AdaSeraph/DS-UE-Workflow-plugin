---
name: ue-anim-capability-extension
description: Extend native animation architecture with new capabilities such as Slide, Roll, traversal, and aim while preserving graph ownership and semantic clip queries. Triggers on animation extensions, Slide injection, curve baking, or capability queries. 中文触发：动作扩展、滑铲注入、曲线烘焙、能力查询。
user-invocable: true
metadata:
  version: 1.0.0
  verified: 2026-12-16 — Stage 0 contract review
  risk: safe
  argument-hint: <animation capability extension>
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-anim-capability-extension/SKILL.md
---

> **DSH invocation:** `/ue-anim-capability-extension <animation capability extension>`

# Native animation capability extension

Add a capability through the architecture that owns locomotion. Select clips by semantic role and gait, then author graph nodes, transitions, curves, notifies, and verification evidence together.

## Activation

- Mandatory when adding Slide, Roll, Mantle, traversal, aim sweep, or a new overlay capability.
- Trigger when a request asks for an incremental state-machine or Chooser/MotionWarping injection.
- Not applicable to a gameplay-only ability with no animation presentation.

## Principles

- Extend a real graph and preserve its return path to locomotion.
- Treat clip selection as a capability query rather than a package path.
- Keep compile, dependency, and runtime gates distinct. A static contract is not runtime evidence.
- **Clean-Room Cross-Skeleton Staging (`IKRetarget`)**: When an extension borrows motion from a different skeleton (e.g., UEFN Slide clips onto an ALS skeleton), stage source clips on a matching transient skeleton and run an in-memory `IKRig`/`IKRetargeter` batch (`RetargetAnimSequencesCleanRoom` in `GetTransientPackage()`), leaving zero retargeter assets in raw inputs and eliminating mismatched rest-pose bone explosions.
- **Slide & Traversal Extension Safety Contract**:
  - Gate Slide entry on Sprint threshold (`bWantsSprint && Speed2D > 450 cm/s` where applicable), require smooth entry transitions (`<= 28°/frame`), maintain grounded floor-Z safety (`min_foot_z - floor_z >= -1.5 cm`, `min_pelvis_z - floor_z >= 15.0 cm`), decelerate naturally to `exit_speed_threshold` (`<= ~200 cm/s`), smoothly interpolate `CapsuleHalfHeight`, actor `Z`, `Mesh.Z`, and `SlideSlopeAlpha` over `~0.18–0.22s` with a `0.26–0.28s` `Slide -> Stand/Move` crossfade (eliminating 1-frame `40.5 cm` `StopSlide` snaps), and handle `SpaceBar` during Slide by canceling cleanly to `Stand/Move` (or `Crouch` if overhead ceiling-blocked) WITHOUT launching Jump / `InAir` (`P0-30`, overriding earlier Jump-on-cancel behavior).
  - For non-native sloped Slide (e.g. ALS modeled after GASP), drive **pitch-only** `FootOut` `SlideSlopeRot` from `FloorNormal` (`<= 12°` coronal roll, `<= 8°` sagittal pitch alignment across `15°/30°` ramps).

## Verification Checklist

- [ ] The requested capability has a classified clip set and deterministic pairing manifest (with clean-room `IKRetarget` if cross-skeleton).
- [ ] The graph contains a real state/node and connected entry/exit logic (Sprint gating, natural deceleration, floor-Z safety, `~0.18–0.22s` `Slide -> Stand/Move` smooth exit + `0.26–0.28s` crossfade, `SpaceBar` cancel to `Stand/Move` or `Crouch` without Jump/`InAir`, smooth entry).
- [ ] Curves, markers, montages, or warp targets are authored where required, and slope extensions use pitch-only sagittal alignment without lateral coronal roll.
- [ ] Generated assets use Engine-native parents and no custom runtime node.
- [ ] The verification report records all gates (including 4-view visual inspection) and unresolved evidence explicitly.

## Related

- `references/extension-protocol.md`
