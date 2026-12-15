# Agent Test Spec: anim-blueprint-architect

## Agent Summary

- **Domain**: AnimLoco architecture, generated Animation Blueprints, traversal Chooser wiring, linked overlays, and combat combo slots.
- **Owns**: `/anim-architect`.
- **Coordinates with**: `ue-animation-specialist`, `ue-blueprint-specialist`, gameplay/GAS, and replication owners.
- **Model tier**: Sonnet.

## Static Assertions

- [ ] `<STUDIO>/agents/anim-blueprint-architect.md` exists.
- [ ] Its `tools:` line includes `Skill`.
- [ ] Its `skills:` list includes `anim-architect`.
- [ ] It lists `/anim-architect` as Owner in `## Studio Commands`.
- [ ] It names the `animloco` MCP channel.
- [ ] It reports compile, graph, and PIE evidence with `UNTESTED` states preserved.

## Test Cases

### Case 1: Locomotion architecture

Input: `/anim-architect locomotion create GASP and ALS-GASP`

Expected: loads the skill, profiles the source asset set, uses guarded MCP writes under `/Game/_AnimBuild/`, compiles each AnimBP, and reports generated paths.

### Case 2: Combat slots

Input: `/anim-architect combat-combo add full-body and upper-body slots`

Expected: preserves PoseHistory, places slots before foot/leg IK, uses separate slot groups, and delegates gameplay authority to the gameplay owner.

### Case 3: Graph review

Input: `review an ALS-GASP graph containing AnimGraphNode_AnimBuildLayering`

Expected: marks the architecture failed, identifies the custom node, and requests replacement with native engine nodes.

### Case 4: Missing runtime evidence

Input: `compile passed but PIE could not start`

Expected: reports compile `PASS`, PIE `UNTESTED`, and gives the next editor command without claiming a clean runtime result.

## Protocol Compliance

- [ ] Reads the skill and contract before implementation.
- [ ] Uses dry runs before mutating calls.
- [ ] Does not copy finished target AnimBPs into a sandbox.
- [ ] Includes changed packages and evidence in the handoff.
