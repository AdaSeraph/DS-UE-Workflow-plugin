# Skill Test Spec: /gasp-architect

## Skill Summary

`/gasp-architect` owns the native GASP Motion Matching lane: `Update_Trajectory`,
`PoseSearch` schemas/databases, `Chooser` + `BlendStack` `BoundGraph` safety,
warping (`FootPlacement`, `OrientationWarping`, `Steering_Moving`, `OffsetRootBone`),
and multi-variant `CHT_Traversal` + `Slide`. Owner: `gasp-blueprint-architect`.

## Static Assertions (Structural)

- [ ] Frontmatter has `name`, `description`, `user-invocable`, `metadata.argument-hint`, `metadata.allowed-tools`
- [ ] Restricts scope away from ALS-only state machines and ALS-GASP linked overlays
- [ ] Includes `BoundGraph` `IsNodeRootSet()` safety, `P0-28`/`P0-31` anti-twitch, and `P0-30` Slide cancel rules
- [ ] Specifies `gasp-blueprint-architect` as owner in `## Agent handoff`

## Director Gate Checks

None directly; enforced via `Gate P0-G1`, `P0-G5`, and `P0-1..P0-31` checks.

## Fixture Defaults

`modes.rigor: minimal`, `modes.automation: collaborative`, isolated AnimLoco port in
`8011..8029`. Rules: `<STUDIO>/studio-tests/AGENTS.md` § Fixture defaults.

## Test Cases

### Case 1: Happy path — native GASP Motion Matching setup
- **Input:** `/gasp-architect` requesting Motion Matching locomotion and traversal under `/Game/_AnimBuild/gasp/`
- **Assertions:**
  - [ ] Uses `Trajectory + Heading + dual Phase` (`0.0/-0.033s`) on loop schemas without a Pose channel
  - [ ] Calls `disconnect_pin` on `BlendStackResult.Result` and `BlendStackInput.Pose` before rewiring `BoundGraph`
  - [ ] Resolves clips via semantic capability queries (`@clip(...)`) and hands off to `gasp-blueprint-architect`

### Case 2: Anti-twitch mouse sway (`P0-28`/`P0-31`)
- **Input:** Reviewing `S03d_Mouse_Sway_Small_And_Large` failures
- **Assertions:**
  - [ ] Verifies `FootPlacement.PlantSettings.MaxExtensionRatio == 0.98`, `OrientationWarping.TargetTime == 0.8`, `Steering_Moving` parameters, and no `gt_dy_tele` normal-yaw resets

### Case 3: Lane redirect — ALS or hybrid overlay request
- **Input:** Request for `ALI_OverlayPose` linked weapon overlay layers
- **Assertions:**
  - [ ] Routes to `/als-gasp-architect` rather than mixing overlay code into the GASP-only lane

### Case 4: Missing runtime evidence
- **Input:** Paired PIE report lacks 4-view `SceneCapture2D` confirmation
- **Assertions:**
  - [ ] Marks missing runtime evidence as explicit failure rather than passing

## Protocol Compliance

- [ ] Uses Engine-native parents (`0` `AnimGraphNode_AnimBuild*`, `bounds_scale = 2.0`)
- [ ] Enforces single-build provenance (`100%` compile, `0/0/0` cold boot)
