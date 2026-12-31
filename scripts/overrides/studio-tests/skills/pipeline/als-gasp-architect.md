# Skill Test Spec: /als-gasp-architect

## Skill Summary

`/als-gasp-architect` owns the native ALS-GASP hybrid lane: a GASP Motion Matching
base (trajectory, `PSS_Loops`, `BlendStack`, warping, `CHT_Traversal`, `Slide`) paired
with a native `AnimLayerInterface` (`ALI_OverlayBase` / `ALI_OverlayPose`) and linked
overlay `ABP_LayerBlending` supplying weapon poses (`0..8`) and strict leg isolation.
Owner: `als-gasp-blueprint-architect`.

## Static Assertions (Structural)

- [ ] Frontmatter has `name`, `description`, `user-invocable`, `metadata.argument-hint`, `metadata.allowed-tools`
- [ ] Explicitly separates GASP base locomotion from native linked overlay layers
- [ ] Requires `Layering_Legs = 0` and `Layering_Pelvis = 0` with `< 1.0°` crouch-aim leg drift
- [ ] Specifies `als-gasp-blueprint-architect` as owner in `## Agent handoff`

## Director Gate Checks

None directly; enforced via `Gate P0-G5` visual/PIE audits and `P0-1..P0-31` checks.

## Fixture Defaults

`modes.rigor: minimal`, `modes.automation: collaborative`, isolated AnimLoco port in
`8011..8029`. Rules: `<STUDIO>/studio-tests/AGENTS.md` § Fixture defaults.

## Test Cases

### Case 1: Happy path — hybrid GASP base with linked weapon overlay
- **Input:** `/als-gasp-architect` requesting Motion Matching base plus Rifle/Pistol/Bow overlays
- **Assertions:**
  - [ ] Builds and verifies GASP base first (`PSS_Loops` dual Phase `0.0/-0.033s`, `PoseCount >= 6`, `bounds_scale = 2.0`)
  - [ ] Uses native `AnimLayerInterface` + `LayeredBoneBlend` at `spine_01` (`Layering_Legs = 0`, `Layering_Pelvis = 0`)
  - [ ] Uses native `TwoBoneIK` left-hand grip (`<= 1.5 cm`) and hands off to `als-gasp-blueprint-architect`

### Case 2: Lane redirect — ALS-only or GASP-only request
- **Input:** Request for pure ALS BlendSpace state machine with no Motion Matching
- **Assertions:**
  - [ ] Declines and routes to `/als-architect` (or `/gasp-architect` for GASP-only)

### Case 3: Active Ragdoll and GetUp invariants (`P0-22`)
- **Input:** Adding Ragdoll/GetUp to hybrid character
- **Assertions:**
  - [ ] Preserves `X = ToggleRagdoll` / `R = bWantsToReady`, calls `SavePoseSnapshot("RagdollPose")` + `OverridePoseHistoryFromOwningMesh` before disabling physics, and uses `CHT_GetUpMontages`

### Case 4: Mouse-sway and Slide-cancel parity (`P0-28`/`P0-30`/`P0-31`)
- **Input:** Hybrid locomotion verification request
- **Assertions:**
  - [ ] Checks `FootPlacement.PlantSettings.MaxExtensionRatio = 0.98`, zero `gt_dy_tele` normal-yaw teleport resets, and Jump-less Slide cancel on `SpaceBar`

## Protocol Compliance

- [ ] No `AnimGraphNode_AnimBuildLayering` or private runtime parent dependencies
- [ ] Enforces single-build provenance (`0` isolated `.uasset` hot-edits) and `read` visual audit
