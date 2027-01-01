# Skill Test Spec: /als-architect

## Skill Summary

`/als-architect` owns the native ALS locomotion lane: state machines, curves, sync
markers, six-direction BlendSpaces, `TurnInPlace`/`RotateInPlace`, `FootLock_L/R`,
`PelvisOffset` + `LegIK`, overlays (`0..12`), Ragdoll/GetUp, `Mantle`, and `Slide`.
It strictly avoids borrowing GASP Motion Matching nodes and delegates implementation
and review to `als-blueprint-architect`.

## Static Assertions (Structural)

- [ ] Frontmatter has `name`, `description`, `user-invocable`, `metadata.argument-hint`, `metadata.allowed-tools`
- [ ] Explicitly scopes itself to the ALS lane (redirects GASP-only and ALS-GASP hybrid requests)
- [ ] Lists required curves (`Weight_Gait`, `BasePose_N/CLF`, `FootLock_L/R`, `MantleCurves`) and `Left`/`Right` sync markers
- [ ] Specifies `als-blueprint-architect` as owner in `## Agent handoff`

## Director Gate Checks

None directly; architecture/runtime verification relies on the checklist gates (`P0-G2`..`P0-G5`, `P0-G7`).

## Fixture Defaults

`modes.rigor: minimal`, `modes.automation: collaborative`, AnimLoco isolated port in
`8011..8029`. Rules: `<STUDIO>/studio-tests/AGENTS.md` § Fixture defaults.

## Test Cases

### Case 1: Happy path — ALS locomotion and Slide build
- **Input:** `/als-architect` requesting native ALS Grounded/InAir/Mantle/Slide graph under `/Game/_AnimBuild/als/`
- **Assertions:**
  - [ ] External/UEFN Slide FBXs are imported onto source skeleton and IK-retargeted (no raw mismatched rest-pose import)
  - [ ] Uses native Engine classes (`0` `AnimGraphNode_AnimBuild*`, `0` empty stubs)
  - [ ] Hands off to `als-blueprint-architect` with semantic recipe, pairing manifest, curve/marker report, and PIE report path

### Case 2: Lane redirect — GASP Motion Matching request
- **Input:** `/als-architect` asking for PoseSearch databases and `CHT_Traversal`
- **Assertions:**
  - [ ] Declines GASP Motion Matching ownership and redirects to `/gasp-architect` or `/als-gasp-architect`

### Case 3: Slide cancellation rule (`P0-30`) and smooth exit (`P0-29`)
- **Input:** Request to wire `SpaceBar` during Slide
- **Assertions:**
  - [ ] Cancels Slide cleanly to `Stand/Move` (or `Crouch` under low ceiling) without launching Jump/`InAir`
  - [ ] Uses smooth exit interpolation (`~0.18–0.22s`, `InterpSpeed = 10.5`, `0.26–0.28s` crossfade)

### Case 4: Missing runtime evidence
- **Input:** Compile succeeds but cold-boot log audit or 4-view `SceneCapture2D` + `read` check is missing
- **Assertions:**
  - [ ] Does not declare completion; keeps missing runtime evidence as explicit failure / `NOT ASSESSED`

## Protocol Compliance

- [ ] Protects all `0..12` overlays (`P0-27`) against regression
- [ ] Enforces single-build provenance (`0` isolated `.uasset` hot-edits)
