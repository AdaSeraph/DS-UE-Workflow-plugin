# anim-dump — read AnimBPs, Blueprints and Chooser Tables as text, and check a rebuild

The studio's read-and-verify kit for Blueprint-family assets. Field guide for agents:
`<STUDIO>/skills/ue5-mcp/references/blueprint-distillation.md`.

| Path | What | Status |
|---|---|---|
| `../unreal-plugins/BlueprintDumpTool/` | knight-scripts' editor plugin (MIT, vendored @ `64a0199`): console commands `DumpAnimBP`, `DumpBP`, `DumpBPFolder` → text in `Saved/AnimBPDumps/`, `Saved/BlueprintDumps/` | upstream reports it verified on GASP, ALS-Refactored and others; not rebuilt here |
| `mcp-extension/Cpp/` | `FUnrealMCPAnimDumpCommands`: TCP commands `dump_anim_bp`, `dump_blueprint` (drive the plugin above), `dump_chooser_table` (reflection-only Chooser dump, JSON `studio.chooser-dump/1`) for chongdashu/unreal-mcp | **written, not built** — `INSTALL.md` step 6 is the gate |
| `mcp-extension/Python/anim_dump_tools.py` | the matching FastMCP tools | written, not run against an editor |
| `headless/` | no-UI export: `run-headless.sh` starts `UnrealEditor-Cmd -run=pythonscript -NullRHI` and writes T3D of every Chooser / PoseSearch / AnimBP asset plus a per-asset report — see `headless/README.md` | run on GASP with UE 5.8.4 on 2026-11-03 (`<STUDIO>/engine-reference/unreal/gasp/asset-dump-5.8.md`) |
| `mcp-live/` | live Blueprint logic over Epic's MCP server (UE 5.8+): `mcp_distill.py` reads every Blueprint / AnimBP / Control Rig graph (`read_graph_dsl`, `ControlRigTools`) and triggers BlueprintDumpTool; `resolve_enums.py` names enum literals — see `mcp-live/README.md` | run on GASP, GASPALS, Init (ALS-Refactored / GASP-ALS-R / GASP-Refactored), the parkour project and ALS V4 on UE 5.8.4 on 2026-11-03 (`<STUDIO>/engine-reference/unreal/gasp/blueprint-logic-5.8.md`, `gaspals-overlay-5.8.md`) |
| `dump_diff.py` | structural diff of two dumps (AnimBP text or Chooser JSON) — the "re-dump and compare" step of a rebuild | tested: `bash <STUDIO>/tools/anim-dump/tests/test-dump-diff.sh` |
| `patch-host.mjs` | applies the extension to a clone at the pinned commit — anchored, idempotent, writes nothing on a drifted anchor | tested on a fixture host (`<STUDIO>/tools/mcp/tests/test-setup-mcp.sh`) and on the real clone |
| `INSTALL.md` | the edits that wire the extension into unreal-mcp; automatic via `bash <STUDIO>/tools/mcp/setup-mcp.sh anim-dump` | — |

Nothing here mutates an asset. Everything reaches the editor only through a channel the user
turned on.
