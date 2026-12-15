# Game Animation Sample (GASP) — Distilled Reference

Epic's **Game Animation Sample Project** (free on Fab) is the reference implementation of
Motion Matching + Mover locomotion. This series takes it apart: the asset graph, the
mechanisms behind it, and the subsystems it leans on. It is engine knowledge, not a
project's design; any UE5 project adopting MM + Mover can use it.

> **Version span.** Extracted from GASP assets opened in a **UE 5.8 branch** source build
> (`41cc5887dfbf`, `Build.version` 5.8.1). The assets themselves were saved from 5.4, 5.7
> and Fortnite branches, so property names and tooltips reflect the engine that *saved*
> them. Before coding against a claim here, confirm it in the pinned engine's headers
> (`../VERSION.md` § Traps; `/learn-engine-api learn <ENGINE> <plugin>`). Source-verified
> API surfaces live in `../plugins/mover.md` and `../plugins/animation-warping.md`.

| Read in this order | Answers |
|---|---|
| [`distilled.md`](distilled.md) | Architecture — how GASP is organised (Blueprints, components, data contracts) |
| [`principles.md`](principles.md) | Mechanisms — why it must be built this way (formulas, thresholds, networking notes) |
| [`deep-dive.md`](deep-dive.md) | Chooser evaluation, PoseSearch schema reduction, the camera system, StateTree selection |
| [`deep-dive-2.md`](deep-dive-2.md) | The four parts the first three skip, including the Locomotor procedural gait |
| [`state-machine-transitions.md`](state-machine-transitions.md) | Full transition-condition table of the experimental AnimGraph state machine |
| [`feasibility-test.md`](feasibility-test.md) | 14 build steps for a GASP-style MM + Mover locomotion, each graded for whether this distillation is enough to execute it |
| [`asset-dump-5.8.md`](asset-dump-5.8.md) | Headless export of GASP's Chooser / PoseSearch / AnimBP assets on UE 5.8.4 — what was dumped, the Chooser decision tables, Schema channels |
| [`blueprint-logic-5.8.md`](blueprint-logic-5.8.md) | GASP Blueprint logic read live over Epic's MCP on 5.8.4 — Mover input assembly, gait / orientation / direction thresholds, Walking-mode and CMC speed tables, ABP update chain, experimental state-machine transitions, Traversal, foot-placement Control Rig, GASP's own CVars |
| [`gaspals-overlay-5.8.md`](gaspals-overlay-5.8.md) | GASPALS overlay system read live over MCP — Linked Layer interfaces, the ALS layering algorithm as a Linked Graph, the 17 layering curves, where Pose History sits |
| [`als-gasp-mapping.md`](als-gasp-mapping.md) | ALS V4 / ALS-Refactored state model ↔ GASP enums; what Motion Matching replaces, what must be kept (overlay, layering curves, IK, aim) |
| [`community-ports.md`](community-ports.md) | GASP-ALS-R, GASP-Refactored, FGMovement (DaftMover), GameCoreFramework — class bases verified from headers, what to borrow |
| [`troubleshooting.md`](troubleshooting.md) | 5.8.4 source-verified debug CVars / commands, symptom → cause → fix cards, glossary, version matrix, what Epic's MCP covers |
| [`learned-motion-matching.md`](learned-motion-matching.md) | Model distillation (Learned MM → NNE) — public notes only |

Knowledge skills that build on this series: `/ue-gasp-rebuild`, `/ue-gasp-mover-pipeline`,
`/ue-gasp-motion-matching-data`, `/ue-gasp-animgraph-warping`, `/ue-gasp-data-contracts`,
`/ue-gasp-overlay-layering`, `/ue-gasp-cpp-performance`, `/ue-gasp-multiplayer-replication`,
`/ue-gasp-asset-migration` (owner: `ue-animation-specialist`, see `<STUDIO>/docs/ue-skill-map.md`).
