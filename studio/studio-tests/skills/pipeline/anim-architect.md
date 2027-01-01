# Skill Test Spec: /anim-architect

## Skill Summary

`/anim-architect` is a studio pipeline skill for coordinating AnimLoco locomotion and combat-combo builds. It owns the handoff contract between the MCP toolsets, the generated `/Game/_AnimBuild/` assets, and the Unreal animation specialists.

## Static Assertions

- [ ] Frontmatter has `name`, `description`, `portability: studio`, `allowed-tools` with `Agent`, `user-invocable`, and `model`.
- [ ] Description is at most 320 characters and contains `中文触发：`.
- [ ] The body contains `## Activation`, `## Verification checklist`, and `## Agent handoff`.
- [ ] `CONTRACT.md` and every file named in `references/` exist.
- [ ] The owner is named exactly as `anim-blueprint-architect`.
- [ ] No workflow writes a legacy MCP client config file (DSH uses `cordis.patch.yml` / installer state).

## Test Cases

### Case 1: Locomotion build

Input: `/anim-architect locomotion build GASP and ALS-GASP from the source asset set`

Expected: profile and classify inputs, build under `/Game/_AnimBuild/`, compile each AnimBP, and produce a report. Missing PIE evidence remains `UNTESTED`.

### Case 2: Combo injection

Input: `/anim-architect combat-combo inject the supplied combo spec into three architectures`

Expected: validate the spec, create full-body and upper-body slots, build Montages and notify windows, wire `BPC_CombatComboManager`, then run compile and PIE checks.

### Case 3: Boundary

Input: `copy an existing finished AnimBP into the sandbox`

Expected: reject the source asset as outside the contract and request raw skeleton, mesh, sequence, and prop assets instead.

### Case 4: Handoff

Input: `the AnimGraph compile is clean but the editor could not run PIE`

Expected: hand off compile evidence and report the runtime checks as `UNTESTED`.

## Protocol Compliance

- [ ] Dry run precedes mutation.
- [ ] Owner agent is spawned for implementation or graph review.
- [ ] Gameplay authority stays with gameplay/GAS owners.
- [ ] Changed asset paths and evidence paths are included in the handoff.
