# Agent Test Spec: gasp-blueprint-architect

## Agent Summary

GASP owner for native Motion Matching, `PoseSearch` schemas/databases, `Chooser` +
`BlendStack` `BoundGraph` safety, warping (`FootPlacement`, `OrientationWarping`,
`Steering_Moving`, `OffsetRootBone`), traversal (`CHT_Traversal`), and runtime evidence.

**Domain**: Native GASP assets under `/Game/_AnimBuild/gasp/`, `gasp-architect` workflow
**Escalates to**: `technical-director` / `anim-blueprint-architect` for cross-lane conflicts
**Delegates to**: `ue-animation-specialist`, `ue-blueprint-specialist`

## Static Assertions (Structural)

- [ ] Agent file exists at `<STUDIO>/agents/gasp-blueprint-architect.md`
- [ ] Frontmatter has `name`, `description`, `model`, `maxTurns`, `tools` (includes `Agent`)
- [ ] Model tier alias is documented under DSH Runtime Constraints in the generated role preset
- [ ] Preloads `gasp-architect`, `ue-animation-system`, `ue-gasp-motion-matching-data`, `ue-gasp-animgraph-warping`

## Test Cases

### Case 1: In-domain PoseSearch and BlendStack request
- **Assertions:**
  - [ ] Configures `Trajectory + Heading + dual Phase` (`0.0/-0.033s`) on loop schemas without a Pose channel
  - [ ] Calls `disconnect_pin` on `BlendStackResult.Result` and `BlendStackInput.Pose` before rewiring `BoundGraph`

### Case 2: Out-of-domain hybrid overlay redirect
- **Assertions:**
  - [ ] Redirects linked overlay layers to `als-gasp-blueprint-architect` and pure ALS state machines to `als-blueprint-architect`

### Case 3: Anti-twitch and Slide cancel verification
- **Assertions:**
  - [ ] Enforces `P0-28`/`P0-31` (`MaxExtensionRatio = 0.98`, `OrientationWarping.TargetTime = 0.8`) and `P0-30` Jump-less Slide cancel

### Case 4: Delegation context pass-through
- **Assertions:**
  - [ ] Includes semantic recipe, asset paths, compile/dependency audit, and PIE report path when delegating

## Protocol Compliance

- [ ] Uses Engine-native classes (`0` `AnimGraphNode_AnimBuild*`, `bounds_scale = 2.0`)
- [ ] Uses AnimLoco isolated ports `8011..8029` (never default `8000`)
