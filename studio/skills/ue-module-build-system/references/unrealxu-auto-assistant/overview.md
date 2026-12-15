> **Provenance.** Ported from `UnrealXu/UnrealEngine5-Skills` `skills/ue5-auto-assistant/SKILL.md` @ `c21bb87` (MIT, © 2026 UnrealXu). Record: `<STUDIO>/engine-reference/unreal/ue-ecosystem-merge.md`.
>
> **Engine: UNVERIFIED here.** Upstream targets UE 5.6–5.8 and states its API anchors pass `validate_engine_anchors.py` on UE 5.7.4 and 5.8.2 source; this template has not re-run it. Run `<STUDIO>/tools/unrealxu/scripts/validate_engine_anchors.py --engine-root <ENGINE>` against the pinned engine before relying on an anchor. Not in the code-pipeline Loading Table.
>
> **In this template.** The compile gate is `/ue-build`. Upstream was written as a Codex skill pack: its routing targets (`ue5-*`) are rewritten to the studio skill that holds each one here, and the studio's own routing is `<STUDIO>/docs/ue-skill-map.md`. Tool names in `recommended_mcp_tools` (`blueprint_query`, `execute_script`, …) belong to the MCP server upstream used, not to this template's channels — on Epic's server, discover the toolset with `list_toolsets` (`/ue5-mcp` §0). Its `agents/openai.yaml` (Codex UI metadata) is not carried.

**Upstream triggers.** UE5.6-UE5.8 automatic assistant entry for beginners. Use when users ask Unreal questions without naming a specific skill. Auto-route to the most precise UE5 skill and recommend dedicated MCP tools.

# Quick Start
- Treat this as the default entry for UE5.6-UE5.8 requests.
- Parse user intent first without requiring module names.
- Route to `/ue-module-build-system` (unrealxu-module-router) when module-level precision is needed.

# Workflow
- Detect request type: Blueprint, C++, UI, save/load, networking, world interaction, PCG/procedural generation, debugging, performance, packaging.
- If module names appear, delegate routing to `/ue-module-build-system` (unrealxu-module-router).
- If module names do not appear, route by intent:
  - Blueprint -> `/ue-k2node-custom-nodes` (unrealxu-blueprint-workflow)
  - C++ gameplay -> `/ue-gameplay-framework` (unrealxu-cpp-gameplay)
  - UI/UMG/Slate -> `/ue-ui-umg-slate` (unrealxu-ui-umg-slate)
  - save/load/replication -> `/ue-save-game-system` (unrealxu-save-load-replication)
  - pickup/spawner/world interaction -> `/ue-lyra-interaction` (unrealxu-world-interaction)
  - PCG/procedural building/shape grammar -> `/ue-procedural-generation` (unrealxu-pcg-building)
  - perf/packaging -> `/ue-performance-optimization` (unrealxu-performance-packaging)
  - debugging/validation -> `/ue-testing-debugging` (unrealxu-debug-validation)
  - architecture/refactor -> `/ue-module-build-system` (unrealxu-architecture)
- Return one primary skill and optional secondary skill for cross-domain requests.
- Return routing payload fields:
  - `primary_skill`
  - `secondary_skill`
  - `recommended_mcp_tools[]`
  - `route_confidence`
  - `route_reason`

# Natural Language To Skill And Tools
- Blueprint requests:
  - target skill: `/ue-k2node-custom-nodes` (unrealxu-blueprint-workflow)
  - recommended tools: `blueprint_feature_build`, `blueprint_modify`, `blueprint_query`
- C++ gameplay/system requests:
  - target skill: `/ue-gameplay-framework` (unrealxu-cpp-gameplay)
  - recommended tools: `blueprint_query`, `asset_search`, `get_output_log`
- UI/UMG/Slate requests:
  - target skill: `/ue-ui-umg-slate` (unrealxu-ui-umg-slate)
  - recommended tools: `blueprint_query`, `blueprint_modify`, `capture_viewport`
- Save/load/replication requests:
  - target skill: `/ue-save-game-system` (unrealxu-save-load-replication)
  - recommended tools: `character_data`, `blueprint_query`, `get_output_log`
- World interaction/pickup/spawner requests:
  - target skill: `/ue-lyra-interaction` (unrealxu-world-interaction)
  - recommended tools: `spawn_actor`, `get_level_actors`, `set_property`, `move_actor`
- PCG/procedural building requests:
  - target skill: `/ue-procedural-generation` (unrealxu-pcg-building)
  - recommended tools: `asset_search`, `blueprint_query`, `get_output_log`, `capture_viewport`
- Performance/packaging requests:
  - target skill: `/ue-performance-optimization` (unrealxu-performance-packaging)
  - recommended tools: `run_console_command`, `get_output_log`, `capture_viewport`, `open_level`
- Debug/validation requests:
  - target skill: `/ue-testing-debugging` (unrealxu-debug-validation)
  - recommended tools: `get_output_log`, `asset_search`, `blueprint_query`, `task_list`
- Architecture/module-boundary requests:
  - target skill: `/ue-module-build-system` (unrealxu-architecture)
  - recommended tools: `asset_search`, `asset_dependencies`, `asset_referencers`

# Constraints
- Do not require users to know skill names.
- Prefer deterministic routing with explicit reason.
- Keep fallback behavior explicit when confidence is low.
- Prefer dedicated MCP tools before `execute_script`.

# Failure Handling
- If intent is ambiguous, return top 2 route candidates and ask one short clarification.
- If request spans many systems, split into staged route steps.
- Clarification template:
  - `Quick check: do you want A(<candidate_1>) or B(<candidate_2>)?`
  - ask once, then continue.

# Escalation
- Escalate when query depends on plugin/engine source outside indexed scope.
- Escalate when org-level coding standards are required but not available in repo.
