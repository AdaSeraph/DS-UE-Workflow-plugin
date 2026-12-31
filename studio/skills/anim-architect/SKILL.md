---
name: anim-architect
description: Coordinate cross-architecture AnimLoco work, physical isolation, and the full compile/dependency/PIE matrix. Triggers on AnimLoco, architecture routing, or animation acceptance. 中文触发：动画总控、三架构、蒸馏验收、AnimLoco。
user-invocable: true
metadata:
  version: 2.0.0
  verified: 2026-12-16 — Stage 0 architecture isolation contract
  risk: caution
  argument-hint: '[locomotion|combat-combo] <architecture request>'
  allowed-tools: Read, Glob, Grep, Bash, Agent
  model: sonnet
  portability: studio
  source-format: claude-code-skill
  source-path: .claude/skills/anim-architect/SKILL.md
---

> **DSH invocation:** `/anim-architect [locomotion|combat-combo] <architecture request>`

# AnimLoco animation architect

Use this studio skill to coordinate the AnimLoco MCP toolsets and the Unreal animation specialists. It keeps generated assets under `/Game/_AnimBuild/`, preserves the project’s movement and asset contracts, enforces the `P0-1..P0-31` zero-regression gates on a single final build, and produces evidence that another engineer can review.

## Activation

- **Mandatory** when creating or rebuilding GASP, ALS, or ALS-GASP locomotion through AnimLoco.
- **Mandatory** when adding combat montage slots, combo notifies, or `BPC_CombatComboManager` to an existing AnimBP.
- Trigger when a task asks for a same-position architecture switch, traversal chooser, linked overlay layer, multi-species morphology (Biped/Quadruped/Aquatic), or PIE animation proof.
- **Not applicable** to importing or authoring source animation assets without an architecture change. Route those tasks through the asset-pipeline owner.

## Operating modes

Route architecture-specific work to exactly one isolated lane before authoring.

- GASP requests load `gasp-architect` and reach `gasp-blueprint-architect`.
- ALS requests load `als-architect` and reach `als-blueprint-architect`.
- ALS-GASP requests load `als-gasp-architect` and reach `als-gasp-blueprint-architect`.
- This skill owns the shared intake, semantic recipe, single-build provenance, `100% AssetRegistry` compile, dependency firewall, `0/0/0` cold-boot, 4-view `SceneCapture2D` + `read` visual audit (`Gate P0-G5`), and paired PIE gates.

### `locomotion`

1. Read the project context, `/anim-architect` contract, and the relevant reference under `references/`.
2. Census the skeleton and source sequences with the T0/T1 tools before creating assets (`Dog` fast locomotion loops upsampled at `240 FPS` to eliminate 30 FPS SLERP chord sagitta; `Fish` 3D swimming via `BS_Fish_Swim3D` with zero foot-lock IK).
3. Select the movement backend and pose-selection strategy. Record whether the authority is CMC, Mover, or root-motion montage.
4. Build in dependency order from skeleton and asset roles through movement, chooser/PoseSearch, AnimGraph, layering, traversal, and verification.
5. **Zero Isolated `.uasset` Hot-Edits & Zero Empty Stubs**: Every fix MUST persist in reusable builders, recipes, or MCP tools and regenerate deterministically (`--force`). Empty helper functions, empty state machines, or `0`-pose databases are `FAIL`.
6. **Single-Build Zero-Regression Provenance**: All telemetry, all-frame A/B parity (`>= 30 Hz`, Dog `>= 50 Hz`), `100% AssetRegistry` compile sweep (`error_blueprints == []`), `0/0/0` cold-boot log audit, and 4-view `SceneCapture2D` + `read` visual sheets MUST postdate the latest `/Game/_AnimBuild/**` write on a single build (strictly no `only_keys` stale-round PASS reuse). Snapshot v4 (`P0-28..31`, incl. `S03d_Mouse_Sway_Small_And_Large`, `P0-29` `ALS` smooth `Slide -> Stand/Move` exit with zero regression on verified `ALS` capabilities, and `P0-30` Slide `SpaceBar -> Stand/Move` rule override replacing `P0-15`) remains in implementation/live-verification until confirmed PASS on the live PIE run.

### `combat-combo`

1. Validate the supplied combo JSON and animation skeleton before writing assets.
2. Call `ensure_combat_animgraph_slots` for each target architecture. Preserve PoseHistory and the existing locomotion chain.
3. Call `build_combat_combo_assets` to create Montages, notify windows, combo data, and the reusable component wiring.
4. Verify full-body and upper-body slot groups separately, root-motion policy, cancel windows, and transition back to locomotion.
5. Run PIE regression and hand off the evidence to the owner agent.

## Verification checklist

- [ ] The target project and isolated editor port (`8011..8029`, never `8000`) are identified from the current session.
- [ ] Source assets are separated from generated assets, and no finished target AnimBP was copied into the sandbox.
- [ ] Every mutating AnimLoco call has a preceding dry run, targets `/Game/_AnimBuild/`, and all fixes persist in builders/recipes (zero isolated `.uasset` hot-edits).
- [ ] Chooser and traversal context structs use authored property names and tolerate Blueprint UserDefinedStruct fields.
- [ ] AnimGraph chains contain 100% Engine-native parents and nodes (`AnimGraphNode_AnimBuild* == 0`), with non-empty `EventGraph` / helper functions (`0` A/T-Pose stubs).
- [ ] `100% AssetRegistry` Blueprint compile sweep reports `0` errors across all mounted roots, and cold-boot log audit reports `0` `LoadErrors`, `0` compile failures, `0` `LogBlueprint: Error`.
- [ ] Paired PIE suite covers all characters/scenarios (`S01..S12`, `S03b/c/d`, `S05b`, `S06b`, `S07b/c`, `S08b..e`, `S10_SlideCancel_Jump`, `S10b/30deg`, `S10c`, `P0-1..P0-31`) on the **exact same final build** (all artifact timestamps postdate latest `/Game/_AnimBuild/**` write; `P0-28..31` pending Snapshot v4 live verification).
- [ ] `Gate P0-G5`: 4-view `SceneCapture2D` (`Front / Side / Back / Top-45°-Iso`) comparison sheets across all actions & transitions (including `S11` close-ups, `S05b` crouch transitions, `S09a/b` hand brace, `S10/S10b` slope slide, `S12` early/mid GetUp) are inspected via `read`.
- [ ] Input bindings contain `0` UE Editor conflicts (`F1–F12`, Tilde, Escape, `Shift+F1`).
- [ ] Cross-species pairing manifests use semantic domains, Dog uses `240 FPS` IK upsampling (`<= 14 cm/frame` paw delta at `>= 50 Hz`), and Fish uses `BS_Fish_Swim3D` with zero foot-lock IK.

## Agent handoff

The owner is `anim-blueprint-architect`. Spawn it for implementation and graph review. Route native AnimGraph and montage questions to `ue-animation-specialist`, Blueprint graph questions to `ue-blueprint-specialist`, and gameplay or replication rules to their respective owners. Include the contract, changed asset paths, compile output, PIE report path, and unresolved `UNTESTED` items in the handoff.

## Related

- `CONTRACT.md` — input, output, write boundaries, and failure states.
- `references/locomotion.md` — staged GASP, ALS, and ALS-GASP construction.
- `references/combat-combo.md` — slot, montage, notify, and cancel-window conventions.
- `references/validation.md` — compile, graph, and PIE acceptance evidence.
