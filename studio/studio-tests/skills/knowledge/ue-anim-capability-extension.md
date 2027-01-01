# Skill Test Spec: /ue-anim-capability-extension

## Skill Summary

Read-only, engine-neutral knowledge skill covering how to extend a native animation
architecture with Slide, Roll, Mantle, traversal, aim sweep, or overlay capabilities
while preserving graph ownership, semantic clip queries, and clean-room IK retargeting.

## Static Assertions (Structural)

- [ ] Frontmatter has `name`, `description`, `user-invocable`, `metadata.argument-hint`, `metadata.allowed-tools` (`Read, Glob, Grep`), `metadata.portability: universal`
- [ ] Contains `## Activation`, `## Principles`, and `## Verification Checklist`
- [ ] Covers cross-skeleton `IKRetarget` staging and Slide/traversal safety contracts

## Fixture Defaults

No `AGENTS.md` context required; `*.uproject` optional. Rules:
`<STUDIO>/studio-tests/AGENTS.md` § Fixture defaults.

## Test Cases

### Case 1: Slide extension contract
- **Input:** Request for guidance on adding a Slide extension onto an ALS rig from UEFN clips
- **Assertions:**
  - [ ] Requires clean-room transient `IKRetarget` (`RetargetAnimSequencesCleanRoom`) rather than raw import
  - [ ] Enforces Sprint entry gate (`> 450 cm/s`), floor-Z safety (`>= -1.5 cm`), smooth exit crossfade (`0.26–0.28s`), and Jump-less `SpaceBar` cancel (`P0-30`)

### Case 2: Out-of-scope gameplay-only ability
- **Input:** Request for a server-only cooldown ability with no animation presentation
- **Assertions:**
  - [ ] Notes gameplay-only abilities with no animation presentation are out of scope

### Case 3: Read-only advisory behavior
- **Input:** Any extension question
- **Assertions:**
  - [ ] Keeps compile, dependency, and runtime gates distinct and does not edit assets (`Read, Glob, Grep` only)

## Protocol Compliance

- [ ] Stays engine-neutral and read-only
- [ ] References `references/extension-protocol.md`
