# Agent Test Spec: als-gasp-blueprint-architect

## Agent Summary

ALS-GASP hybrid owner for pairing a native GASP Motion Matching base with linked
overlay layers (`ALI_OverlayBase` / `ALI_OverlayPose`, `ABP_LayerBlending`), per-weapon
aim poses (`0..8`), AO sweeps, active Ragdoll/GetUp, and strict leg isolation.

**Domain**: Hybrid ALS-GASP assets under `/Game/_AnimBuild/`, `als-gasp-architect` workflow
**Escalates to**: `technical-director` / `anim-blueprint-architect` for cross-lane conflicts
**Delegates to**: `ue-animation-specialist`, `ue-blueprint-specialist`

## Static Assertions (Structural)

- [ ] Agent file exists at `<STUDIO>/agents/als-gasp-blueprint-architect.md`
- [ ] Frontmatter has `name`, `description`, `model`, `maxTurns`, `tools` (includes `Agent`)
- [ ] Model tier alias is documented under DSH Runtime Constraints in the generated role preset
- [ ] Preloads `als-gasp-architect`, `ue-als-gasp-hybrid-architecture`, `ue-gasp-overlay-layering`, `ue-animation-system`

## Test Cases

### Case 1: In-domain hybrid overlay and leg isolation request
- **Assertions:**
  - [ ] Keeps GASP base locomotion distinct from native linked overlay layers
  - [ ] Verifies `Layering_Legs = 0`, `Layering_Pelvis = 0`, `< 1.0°` crouch-aim drift, and `TwoBoneIK` grip (`<= 1.5 cm`)

### Case 2: Out-of-domain ALS-only redirect
- **Assertions:**
  - [ ] Redirects pure ALS BlendSpace state-machine work to `als-blueprint-architect` and GASP-only work to `gasp-blueprint-architect`

### Case 3: Missing runtime evidence
- **Assertions:**
  - [ ] Reports missing `S03d` / `S10_SlideCancel_Jump` / 4-view visual evidence as explicit unresolved items

### Case 4: Delegation context pass-through
- **Assertions:**
  - [ ] Supplies pairing manifest, leg-isolation metrics, and asset paths when delegating to specialists

## Protocol Compliance

- [ ] Zero `AnimGraphNode_AnimBuildLayering` dependencies
- [ ] Uses AnimLoco isolated ports `8011..8029` (never default `8000`)
