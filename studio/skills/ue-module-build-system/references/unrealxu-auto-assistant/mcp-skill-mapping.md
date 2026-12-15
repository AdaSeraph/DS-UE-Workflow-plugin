> **Provenance.** Ported from `UnrealXu/UnrealEngine5-Skills` `skills/ue5-auto-assistant/references/mcp-skill-mapping.md` @ `c21bb87` (MIT, © 2026 UnrealXu). Record: `<STUDIO>/engine-reference/unreal/ue-ecosystem-merge.md`. **Engine: UNVERIFIED here.** Upstream targets UE 5.6–5.8 and states its API anchors pass `validate_engine_anchors.py` on UE 5.7.4 and 5.8.2 source; this template has not re-run it. Run `<STUDIO>/tools/unrealxu/scripts/validate_engine_anchors.py --engine-root <ENGINE>` against the pinned engine before relying on an anchor. Not in the code-pipeline Loading Table. Precedence and sibling mapping: `overview.md` in this folder.

# MCP Skill Mapping (UE5.6-UE5.8)

This file defines skill-to-tool mapping for deterministic routing.

## `/ue-module-build-system` (unrealxu-auto-assistant)
- whitelist:
  - `status`, `get_ue_context`, `task_list`, `task_status`
- graylist:
  - `get_output_log`, `capture_viewport`
- avoid:
  - `execute_script` as first action

## `/ue-module-build-system` (unrealxu-module-router)
- whitelist:
  - `asset_search`, `asset_dependencies`, `asset_referencers`, `blueprint_query`, `get_output_log`
- graylist:
  - `task_submit`, `task_status`, `task_result`
- avoid:
  - direct world mutation before route confidence is established

## `/ue-k2node-custom-nodes` (unrealxu-blueprint-workflow)
- whitelist:
  - `blueprint_feature_build`, `blueprint_modify`, `blueprint_query`, `enhanced_input`
- graylist:
  - `asset_search`, `get_output_log`
- avoid:
  - `execute_script` unless Blueprint tools cannot express the operation

## `/ue-gameplay-framework` (unrealxu-cpp-gameplay)
- whitelist:
  - `blueprint_query`, `asset_search`, `get_output_log`, `get_ue_context`
- graylist:
  - `blueprint_modify`
- avoid:
  - editor-world mutation tools for pure C++ design requests

## `/ue-ui-umg-slate` (unrealxu-ui-umg-slate)
- whitelist:
  - `blueprint_query`, `blueprint_modify`, `asset_search`, `capture_viewport`, `get_output_log`
- graylist:
  - `material`, `asset`
- avoid:
  - `execute_script` for routine UMG/Slate wiring

## `/ue-save-game-system` (unrealxu-save-load-replication)
- whitelist:
  - `character_data`, `blueprint_query`, `blueprint_modify`, `asset`, `asset_search`, `get_output_log`
- graylist:
  - `task_submit`, `task_status`, `task_result`
- avoid:
  - client-side-only mutation assumptions without authority checks

## `/ue-lyra-interaction` (unrealxu-world-interaction)
- whitelist:
  - `spawn_actor`, `get_level_actors`, `set_property`, `move_actor`, `delete_actors`, `open_level`, `capture_viewport`
- graylist:
  - `material`, `character`
- avoid:
  - `run_console_command` for level switching when `open_level` exists

## `/ue-procedural-generation` (unrealxu-pcg-building)
- whitelist:
  - `asset_search`, `blueprint_query`, `get_output_log`, `capture_viewport`
- graylist:
  - `task_submit`, `task_status`, `task_result`
- avoid:
  - `execute_script` before PCG graph, asset, and log inspection paths are exhausted

## `/ue-testing-debugging` (unrealxu-debug-validation)
- whitelist:
  - `get_output_log`, `asset_search`, `blueprint_query`, `get_level_actors`, `capture_viewport`, `task_list`, `task_status`, `task_result`
- graylist:
  - `run_console_command`
- avoid:
  - broad state-changing operations during diagnosis

## `/ue-performance-optimization` (unrealxu-performance-packaging)
- whitelist:
  - `run_console_command`, `get_output_log`, `capture_viewport`, `open_level`, `asset_dependencies`, `asset_referencers`, `asset_search`
- graylist:
  - `task_submit`, `task_status`, `task_result`
- avoid:
  - `execute_script` before standard profiling/validation tools are exhausted

## `/ue-module-build-system` (unrealxu-architecture)
- whitelist:
  - `asset_search`, `asset_dependencies`, `asset_referencers`, `blueprint_query`, `get_ue_context`
- graylist:
  - `get_output_log`
- avoid:
  - direct mutation tools unless explicitly requested
