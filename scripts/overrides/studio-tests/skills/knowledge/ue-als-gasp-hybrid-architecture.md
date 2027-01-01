# Skill Test Spec: /ue-als-gasp-hybrid-architecture

## Skill Summary

Read-only, engine-neutral knowledge skill defining the boundary between a GASP Motion
Matching locomotion base and native linked ALS-style overlay layers, including leg
isolation, weapon aim poses, held-prop sockets, and Ragdoll/GetUp ordering.

## Static Assertions (Structural)

- [ ] Frontmatter has `name`, `description`, `user-invocable`, `metadata.argument-hint`, `metadata.allowed-tools` (`Read, Glob, Grep`), `metadata.portability: universal`
- [ ] Contains `## Activation`, `## Principles`, and `## Verification Checklist`
- [ ] Trigger-first description covers hybrid animation, linked layers, and leg isolation

## Fixture Defaults

No `AGENTS.md` context required; `*.uproject` optional. Rules:
`<STUDIO>/studio-tests/AGENTS.md` § Fixture defaults.

## Test Cases

### Case 1: Layer boundary and leg isolation
- **Input:** Question on keeping lower-body locomotion unaffected during crouch-aim overlays
- **Assertions:**
  - [ ] Recommends `LayeredBoneBlend` at `spine_01` with `Mesh Space Rotation Blend`, `Layering_Legs = 0`, `Layering_Pelvis = 0`, and `< 1.0°` drift target

### Case 2: Out-of-scope ALS-only or GASP-only request
- **Input:** Question about pure ALS BlendSpace state machines with no linked overlay
- **Assertions:**
  - [ ] Explicitly marks ALS-only and GASP-only locomotion as out of scope

### Case 3: Read-only advisory behavior
- **Input:** Any hybrid boundary question
- **Assertions:**
  - [ ] Does not modify assets (`Read, Glob, Grep` only)

## Protocol Compliance

- [ ] Stays engine-neutral and read-only
- [ ] References `references/layer-boundary.md`
