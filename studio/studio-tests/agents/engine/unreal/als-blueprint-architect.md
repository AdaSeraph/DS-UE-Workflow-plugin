# Agent Test Spec: als-blueprint-architect

## Agent Summary

ALS owner for native state machines, curves, BlendSpaces, overlays (`0..12`), IK,
camera (`PCM` `ControlRotation`), Ragdoll/GetUp, `Mantle`, and `Slide`. Delegates
specialized native AnimGraph/Blueprint lookups when needed and stays strictly within
the ALS lane.

**Domain**: Native ALS assets under `/Game/_AnimBuild/als/`, `als-architect` workflow
**Escalates to**: `technical-director` / `anim-blueprint-architect` for cross-lane conflicts
**Delegates to**: `ue-animation-specialist`, `ue-blueprint-specialist`

## Static Assertions (Structural)

- [ ] Agent file exists at `<STUDIO>/agents/als-blueprint-architect.md`
- [ ] Frontmatter has `name`, `description`, `model`, `maxTurns`, `tools` (includes `Agent`)
- [ ] Model tier alias is documented under DSH Runtime Constraints in the generated role preset
- [ ] Preloads `als-architect`, `ue-als-blueprint-architecture`, `ue-animation-system`, `ue-animation-transition-math`

## Test Cases

### Case 1: In-domain ALS state-machine and Slide request
- **Assertions:**
  - [ ] Uses native ALS state machines, curves, and IK-retargeted external clips
  - [ ] Preserves `P0-27` overlays and enforces `P0-29`/`P0-30` Slide rules

### Case 2: Out-of-domain GASP Motion Matching redirect
- **Assertions:**
  - [ ] Redirects pure GASP PoseSearch requests to `gasp-blueprint-architect` (or hybrid overlays to `als-gasp-blueprint-architect`)

### Case 3: Escalation / missing runtime evidence
- **Assertions:**
  - [ ] Keeps missing PIE / cold-boot / 4-view `SceneCapture2D` checks explicitly unresolved instead of claiming pass

### Case 4: Delegation context pass-through
- **Assertions:**
  - [ ] Passes semantic recipe, pairing manifest, and asset paths when delegating to `ue-animation-specialist` or `ue-blueprint-specialist`

## Protocol Compliance

- [ ] Stays strictly within the ALS lane
- [ ] Uses AnimLoco isolated ports `8011..8029` (never default `8000`)
