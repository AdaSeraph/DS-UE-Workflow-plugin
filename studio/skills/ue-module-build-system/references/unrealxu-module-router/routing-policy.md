> **Provenance.** Ported from `UnrealXu/UnrealEngine5-Skills` `skills/ue5-module-router/references/routing-policy.md` @ `c21bb87` (MIT, © 2026 UnrealXu). Record: `<STUDIO>/engine-reference/unreal/ue-ecosystem-merge.md`. **Engine: UNVERIFIED here.** Upstream targets UE 5.6–5.8 and states its API anchors pass `validate_engine_anchors.py` on UE 5.7.4 and 5.8.2 source; this template has not re-run it. Run `<STUDIO>/tools/unrealxu/scripts/validate_engine_anchors.py --engine-root <ENGINE>` against the pinned engine before relying on an anchor. Not in the code-pipeline Loading Table. Precedence and sibling mapping: `overview.md` in this folder.

# Routing Policy (UE5.6-UE5.8)

## Priority Order
1. Exact module name match in routing table.
2. Exact Build.cs path segment match.
3. Alias/keyword match from routing table.
4. Domain fallback from module index v2.

## Confidence Levels
- High: `route_reason=module_override` or exact module hit with stable mapping.
- Medium: `route_reason=domain_mapping` with non-`General` domain.
- Low: fallback on `General` domain + weak alias evidence.

## Output Contract
- `primary_skill`
- `secondary_skill` (if present)
- `recommended_mcp_tools[]`
- `matched_modules[]`
- `route_reason`
- `route_confidence`

## Tool Priority Matrix
- Blueprint requests:
  - Prefer: `blueprint_feature_build`, `blueprint_modify`, `blueprint_query`
  - Then: `enhanced_input`, `get_output_log`
  - Last resort: `execute_script`
- World interaction requests:
  - Prefer: `spawn_actor`, `get_level_actors`, `set_property`, `move_actor`, `delete_actors`, `open_level`
  - Then: `capture_viewport`, `get_output_log`
  - Last resort: `execute_script`
- Save/load/network requests:
  - Prefer: `character_data`, `blueprint_query`, `blueprint_modify`, `asset`, `asset_search`
  - Then: `get_output_log`, `task_*`
  - Last resort: `execute_script`
- Performance/packaging requests:
  - Prefer: `run_console_command`, `get_output_log`, `capture_viewport`, `open_level`, `asset_dependencies`, `asset_referencers`
  - Then: `task_*`
  - Last resort: `execute_script`
- Debug/validation requests:
  - Prefer: `get_output_log`, `asset_search`, `blueprint_query`, `get_level_actors`, `task_list`, `task_status`, `task_result`
  - Then: `capture_viewport`
  - Last resort: `execute_script`

## execute_script Fallback Conditions
Use `execute_script` only when all conditions are met:
1. No dedicated tool supports the required operation.
2. The request cannot be decomposed into existing MCP tool calls.
3. The reason is explicitly stated in the response.
4. Script scope is minimal and reversible where possible.
