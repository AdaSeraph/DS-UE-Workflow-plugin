> **Provenance.** Ported from `UnrealXu/UnrealEngine5-Skills` `skills/ue5-module-router/SKILL.md` @ `c21bb87` (MIT, © 2026 UnrealXu). Record: `<STUDIO>/engine-reference/unreal/ue-ecosystem-merge.md`.
>
> **Engine: UNVERIFIED here.** Upstream targets UE 5.6–5.8 and states its API anchors pass `validate_engine_anchors.py` on UE 5.7.4 and 5.8.2 source; this template has not re-run it. Run `<STUDIO>/tools/unrealxu/scripts/validate_engine_anchors.py --engine-root <ENGINE>` against the pinned engine before relying on an anchor. Not in the code-pipeline Loading Table.
>
> **In this template.** The compile gate is `/ue-build`. Upstream was written as a Codex skill pack: its routing targets (`ue5-*`) are rewritten to the studio skill that holds each one here, and the studio's own routing is `<STUDIO>/docs/ue-skill-map.md`. Tool names in `recommended_mcp_tools` (`blueprint_query`, `execute_script`, …) belong to the MCP server upstream used, not to this template's channels — on Epic's server, discover the toolset with `list_toolsets` (`/ue5-mcp` §0). Its `agents/openai.yaml` (Codex UI metadata) is not carried.

**Upstream triggers.** Route UE5.6-UE5.8 questions to the most precise skill using module names, aliases, intent keywords, and layer context. Works for explicit module prompts (RenderCore, AIModule, AssetRegistry) and natural language requests.

# Quick Start
- Extract explicit module names from user prompt first.
- If module is found, route by exact module mapping before keyword heuristics.
- If module is not found, use aliases and layer context.

# Workflow
- Parse prompt for module candidates (for example `RenderCore`, `AIModule`, `AssetRegistry`).
- Lookup module in `ue5-module-routing-table-final.csv`.
- If multiple hits, prioritize:
  1. exact module name match
  2. Build.cs path similarity
  3. alias overlap with prompt keywords
- Return routing payload:
  - `primary_skill`
  - `secondary_skill`
  - `recommended_mcp_tools[]`
  - `route_confidence`
  - `route_reason`
- Use `secondary_skill` when request spans multiple concerns in one module context.

# Constraints
- Prefer deterministic routing; avoid broad guesses if exact module match exists.
- Keep one primary target skill unless user explicitly asks cross-module analysis.
- If module maps to `/ue-module-build-system` (unrealxu-architecture), answer module-boundary/design first.
- Prefer dedicated MCP tools before `execute_script`.

# Failure Handling
- If no module is recognized, fallback to closest capability skill and state reason.
- If confidence is low, provide top 2 candidates and request module confirmation.
- Use `execute_script` only when dedicated MCP tools are insufficient and explain why.
- If mapping is outdated, regenerate from `<STUDIO>/tools/unrealxu/ue5-architecture/scripts/generate_module_index_v2.py`.

# Escalation
- Escalate for large cross-cutting refactors across many modules.
- Escalate when requested module belongs to plugin source outside indexed scope.
