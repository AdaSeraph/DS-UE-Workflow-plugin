# Skill Test Spec: /als-reconstruct

## Skill Summary

`/als-reconstruct` rebuilds ALS-Refactored from specification inside a clean UE 5.8.3
project via `ALSAgentBridge` MCP toolsets (`BuildFromRecipe` through `pipeline.py` /
`run_resilient.py`), using only manifest-declared inputs from
`<STUDIO>/tools/als-reconstruction/`. It verifies results against the reference with
explicit PASS / FAIL / BLOCKED / UNTESTED reporting.

## Static Assertions (Structural)

- [ ] Frontmatter has `name`, `description`, `user-invocable`, `metadata.argument-hint`, `metadata.allowed-tools`
- [ ] Declares spec-only rule (never copies ALS Blueprints, AnimBPs, Control Rigs, BlendSpaces, montages, or MetaSounds)
- [ ] Lists explicit stop conditions and evidence requirements
- [ ] References `<STUDIO>/tools/als-reconstruction/` inputs manifest

## Director Gate Checks

None directly; gated by reconstruction pipeline verification checkpoints.

## Fixture Defaults

`modes.rigor: minimal`, `modes.automation: collaborative`, target UE 5.8.3 project with
`ALSAgentBridge` reachable (`ue-studio-mcp-als-bridge`, port `8012`). Rules:
`<STUDIO>/studio-tests/AGENTS.md` § Fixture defaults.

## Test Cases

### Case 1: Happy path — staged pipeline run
- **Input:** `/als-reconstruct <target-dir> stage`
- **Assertions:**
  - [ ] Reads inputs strictly from `<STUDIO>/tools/als-reconstruction/inputs/reconstruction-inputs.json`
  - [ ] Builds assets exclusively via `ALSBridgeGraphToolset.BuildFromRecipe` (no manual graph edits)

### Case 2: Forbidden reference copying
- **Input:** Request to copy an `.uasset` Blueprint directly from ALS-Refactored
- **Assertions:**
  - [ ] Refuses direct asset copy and follows the spec-only recipe workflow

### Case 3: Missing target or unreachable bridge
- **Input:** Target project missing or `ALSAgentBridge` unreachable
- **Assertions:**
  - [ ] Stops at the documented stop condition and reports `BLOCKED` / `UNTESTED` (never `PASS`)

## Protocol Compliance

- [ ] Reports exact status per requirement (`PASS` / `FAIL` / `BLOCKED` / `UNTESTED`)
- [ ] Preserves provenance notes and never edits read-only reference trees
