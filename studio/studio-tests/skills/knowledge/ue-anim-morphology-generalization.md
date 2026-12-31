# Skill Test Spec: /ue-anim-morphology-generalization

## Skill Summary

Read-only, engine-neutral knowledge skill explaining how to classify biped,
quadruped/multileg, and limbless aquatic rigs from hierarchy, geometry, and motion
rather than hardcoded bone names such as `foot_l`.

## Static Assertions (Structural)

- [ ] Frontmatter has `name`, `description`, `user-invocable`, `metadata.argument-hint`, `metadata.allowed-tools` (`Read, Glob, Grep`), `metadata.portability: universal`
- [ ] Contains `## Activation`, `## Principles`, and `## Verification Checklist`
- [ ] Distinguishes biped, quadruped (`240 FPS` analytical IK upsampling), and aquatic limbless (`BS_Fish_Swim3D`) morphologies

## Fixture Defaults

No `AGENTS.md` context required; `*.uproject` optional. Rules:
`<STUDIO>/studio-tests/AGENTS.md` § Fixture defaults.

## Test Cases

### Case 1: Quadruped locomotion guidance
- **Input:** Question about paw twitch/snap on a 30 FPS quadruped rig
- **Assertions:**
  - [ ] Recommends `240 FPS` two-bone analytical IK upsampling, 4-paw `PawTarget_0..3` terrain IK, `<= 14.0 cm/frame` paw delta (`>= 50 Hz`), and `<= 4.0 cm/s` stance skate

### Case 2: Aquatic limbless rig guidance
- **Input:** Question about rigging a swimming fish without ground foot-lock IK
- **Assertions:**
  - [ ] Recommends `BS_Fish_Swim3D` `(Speed3D, PitchDeg)` with anterior-only overlay filtering and zero ground foot-lock IK

### Case 3: Semantic bone independence
- **Input:** Rig using non-standard bone naming
- **Assertions:**
  - [ ] Uses semantic queries (`@propulsion.limb[*].tip`, `@overlay.root`, `@aim.head`) with zero hardcoded `foot_l` assumptions

## Protocol Compliance

- [ ] Stays engine-neutral and read-only
- [ ] References `references/morphology-fixtures.md`
