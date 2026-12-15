# ue-ecosystem — the 2026-11 UE skill / MCP merge, reproducible

`port_upstreams.py` rebuilds every mechanically ported file of the 2026-11-02 merge from the
upstream clones. Hand-written parts (the new `/ue-gameplay-cameras` skill, the `/ue5-mcp`
references `mcp-server-landscape.md`, `vibeue.md`, `agent-qa-loop.md`, the Blueprint Reader
note, the inserted `/ue5-mcp` sections and every skill's Activation / checklist / metadata
lines) are not regenerated. Full record:
`<STUDIO>/engine-reference/unreal/ue-ecosystem-merge.md`.

## Re-sync

1. Clone the upstreams into one empty scratch folder, one folder per repository named
   `<owner>_<repo>`, at the commits in the record (or newer, to re-sync):
   `quodsoler_unreal-engine-skills`, `UnrealXu_UnrealEngine5-Skills`, `kevinpbuckley_VibeUE`,
   `ibrews_ue5-mcp`, `blackplume233_UnrealMCPHub`.
2. Review what changed upstream as untrusted content first (`/skill-hunt` §5a–§5c).
3. `python3 -I <STUDIO>/tools/ue-ecosystem/port_upstreams.py <scratch> .` — target folders are replaced,
   never merged, so a re-run is idempotent.
4. Update the commit pins in the script, the banners' wording if upstream's claims changed, the
   record, and run `/studio-doctor` and `/skill-test static` on the touched skills.

| Writes | From |
|---|---|
| `<STUDIO>/skills/<owner>/references/quodsoler-5.8[-<domain>]/` | `quodsoler/unreal-engine-skills` 2.0.0 |
| `<STUDIO>/skills/<owner>/references/unrealxu-<domain>/`, `<STUDIO>/tools/unrealxu/` | `UnrealXu/UnrealEngine5-Skills` |
| `<STUDIO>/tools/unreal-plugins/VibeUE/` | `kevinpbuckley/VibeUE` |
| `<STUDIO>/tools/blueprint-reader/` (keeps `node_modules/`) | `ibrews/ue5-mcp` `skills/blueprint-reader` |
| `/ue5-mcp` `references/unrealhub/`, `/ue-testing-debugging` `references/unrealhub-benchmark/` | `blackplume233/UnrealMCPHub` `skills/` |

## 2026-11-02 knowledge distillation (second merge)

Record: `<STUDIO>/engine-reference/unreal/ue-knowledge-distillation-merge.md`.

| Script | Writes | From |
|---|---|---|
| `monolith_api_map.py <monolith clone>` | `/ue-editor-tools` `references/monolith-editor-api-map/gen-*.md` (hand-written `README.md`, `reflection-layer.md` untouched). Exit 1 when any action's handler is NOT EXTRACTED | `tumourlove/monolith` |
| `subsystem_map.py [--refresh-evidence <monolith clone>]` | `<STUDIO>/engine-reference/unreal/subsystem-module-header-map.md` from `subsystem_map.csv`, evidence tags from `evidence/` and the UnrealXu module index. Exit 1 on a skill that does not exist | hand-curated |

The specifier dictionary and checker live in `<STUDIO>/tools/ue-specifiers/` (its own README).
