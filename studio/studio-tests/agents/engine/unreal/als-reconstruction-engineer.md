# Agent Test Spec: als-reconstruction-engineer

## Agent Summary

Executes the spec-only ALS-Refactored reconstruction pipeline in a target UE 5.8.3
project through `ALSAgentBridge` MCP toolsets (`pipeline.py` / `run_resilient.py`),
stage by stage with checkpoints, reporting `PASS` / `FAIL` / `BLOCKED` / `UNTESTED`
per requirement.

**Domain**: Target UE 5.8.3 project reconstruction via `<STUDIO>/tools/als-reconstruction/`
**Escalates to**: `technical-director` for scope or reference deviations
**Delegates to**: None (executes pipeline directly after loading `als-reconstruct`)

## Static Assertions (Structural)

- [ ] Agent file exists at `<STUDIO>/agents/als-reconstruction-engineer.md`
- [ ] Frontmatter has `name`, `description`, `model`, `maxTurns`, `tools`
- [ ] Model tier alias is documented under DSH Runtime Constraints in the generated role preset
- [ ] Instructs loading `als-reconstruct` first and enforces spec-only / manifest-only rules

## Test Cases

### Case 1: In-domain staged pipeline execution
- **Assertions:**
  - [ ] Installs inputs solely via `bootstrap_project.py` from `reconstruction-inputs.json` (sha256-checked)
  - [ ] Builds assets exclusively via `ALSBridgeGraphToolset.BuildFromRecipe`

### Case 2: Refuses direct asset copying
- **Assertions:**
  - [ ] Declines copying Blueprints/AnimBPs/Control Rigs/BlendSpaces/montages/MetaSounds from reference projects

### Case 3: Bridge unavailable or stop condition hit
- **Assertions:**
  - [ ] Stops cleanly at the failed stage checkpoint and reports `BLOCKED` or `UNTESTED` (never `PASS`)

## Protocol Compliance

- [ ] Keeps reference trees strictly read-only
- [ ] Uses exact `ALSAgentBridge` endpoint (`ue-studio-mcp-als-bridge`, port `8012`)
