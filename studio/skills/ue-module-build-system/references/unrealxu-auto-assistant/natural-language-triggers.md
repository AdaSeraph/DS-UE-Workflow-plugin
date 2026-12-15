> **Provenance.** Ported from `UnrealXu/UnrealEngine5-Skills` `skills/ue5-auto-assistant/references/natural-language-triggers.md` @ `c21bb87` (MIT, © 2026 UnrealXu). Record: `<STUDIO>/engine-reference/unreal/ue-ecosystem-merge.md`. **Engine: UNVERIFIED here.** Upstream targets UE 5.6–5.8 and states its API anchors pass `validate_engine_anchors.py` on UE 5.7.4 and 5.8.2 source; this template has not re-run it. Run `<STUDIO>/tools/unrealxu/scripts/validate_engine_anchors.py --engine-root <ENGINE>` against the pinned engine before relying on an anchor. Not in the code-pipeline Loading Table. Precedence and sibling mapping: `overview.md` in this folder.

# Natural Language Triggers

## Example User Prompts
- How do I add a keyboard hotkey in Blueprint?
- Why is my inventory data empty after loading save data?
- How do I write a reusable UE5 C++ component?
- Tooltip goes off-screen in UMG. How should I fix it?
- How do I generate deterministic modular buildings with PCG and Shape Grammar?
- What should I check before packaging?

## Expected Routing
- Blueprint behavior -> `/ue-k2node-custom-nodes` (unrealxu-blueprint-workflow)
- C++ / class design -> `/ue-gameplay-framework` (unrealxu-cpp-gameplay)
- UI / UMG / Slate -> `/ue-ui-umg-slate` (unrealxu-ui-umg-slate)
- save/load / replication -> `/ue-save-game-system` (unrealxu-save-load-replication)
- world interaction / pickup -> `/ue-lyra-interaction` (unrealxu-world-interaction)
- PCG / procedural building / Shape Grammar -> `/ue-procedural-generation` (unrealxu-pcg-building)
- performance / packaging -> `/ue-performance-optimization` (unrealxu-performance-packaging)
- debugging / validation -> `/ue-testing-debugging` (unrealxu-debug-validation)
- module boundary / architecture -> `/ue-module-build-system` (unrealxu-architecture)
- if module names appear, route through `/ue-module-build-system` (unrealxu-module-router) first
