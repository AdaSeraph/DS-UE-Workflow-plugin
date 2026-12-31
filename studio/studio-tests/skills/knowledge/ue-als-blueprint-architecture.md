# Skill Test Spec: /ue-als-blueprint-architecture

## Skill Summary

Read-only, engine-neutral knowledge skill providing guidance on native ALS Blueprint
state machines, curves, sync markers, BlendSpaces, overlays, IK, and action extensions
(such as Slide, Roll, Mantle, and Ragdoll).

## Static Assertions (Structural)

- [ ] Frontmatter has `name`, `description`, `user-invocable`, `metadata.argument-hint`, `metadata.allowed-tools` (`Read, Glob, Grep`), `metadata.portability: universal`
- [ ] Contains `## Activation`, `## Principles`, and `## Verification Checklist`
- [ ] Trigger-first description covers ALS architecture, Slide, and TurnInPlace

## Fixture Defaults

No `AGENTS.md` context required; `*.uproject` optional. Rules:
`<STUDIO>/studio-tests/AGENTS.md` § Fixture defaults.

## Test Cases

### Case 1: ALS curve and cross-skeleton import guidance
- **Input:** Question about importing external Slide FBXs into an ALS project
- **Assertions:**
  - [ ] Recommends clean-room IK retargeting onto the target skeleton (never raw import onto mismatched rest poses)
  - [ ] Names curves (`MantleCurves`, `Weight_Gait`, `FootLock_L/R`, `Enable_HandIK_L/R`, `Layering_*`) and sync markers

### Case 2: Out-of-scope GASP Motion Matching question
- **Input:** Question asking for PoseSearch schema channel design
- **Assertions:**
  - [ ] Notes GASP Motion Matching authoring is out of scope for this skill

### Case 3: Read-only advisory behavior
- **Input:** Any architecture guidance query
- **Assertions:**
  - [ ] Does not edit project assets directly (`Read, Glob, Grep` only)

## Protocol Compliance

- [ ] Stays engine-neutral and read-only
- [ ] References `references/curve-contract.md`
