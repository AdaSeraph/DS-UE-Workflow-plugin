# <STUDIO>/tools/anim-dump/mcp-live — distill a project's Blueprints through Epic's MCP server

The headless path (`../headless/`) exports assets as T3D but cannot read Blueprint *logic*.
This folder reads it from a **running** editor over Epic's MCP server (UE 5.8+, installed by
`bash <STUDIO>/tools/mcp/setup-mcp.sh install --project <.uproject>`, which also adds VibeUE and
BlueprintDumpTool).

| File | What it does |
|---|---|
| `mcpc.py` | Minimal MCP streamable-HTTP client: `python mcpc.py list` · `python mcpc.py call <tool> '<json>'` (or `@file.json`) |
| `mcp_distill.py` | Every Blueprint / AnimBlueprint / WidgetBlueprint / ControlRigBlueprint under `--roots`: parent, variables, each graph via `BlueprintTools.read_graph_dsl` (Control Rig: `ControlRigTools.list_graphs/list_nodes`), then `DumpBPFolder` + `DumpAnimBP` through the same channel. Writes `<out>/dsl/*.txt` and `<out>/index.json`; prints one `MCP DISTILL RESULT DONE / PARTLY DONE / NOT DONE` line |
| `resolve_enums.py` | Annotates UserDefinedEnum internal names in the DSL (`"NewEnumerator4"` → `"NewEnumerator4«OnGround»"`) from the BlueprintDumpTool enum dumps |

```bash
"<UE>/Engine/Binaries/Win64/UnrealEditor.exe" "<abs .uproject>" -ModelContextProtocolStartServer \
  -ModelContextProtocolPort=8000 -unattended -nosplash -RenderOffScreen -NoSound
python "$DSH_UE_STUDIO_ROOT/tools/anim-dump/mcp-live/mcp_distill.py" --out <dir> --roots "/Game;/MyPlugin"
python "$DSH_UE_STUDIO_ROOT/tools/anim-dump/mcp-live/resolve_enums.py" "<Project>/Saved/BlueprintDumps" <dir>/dsl <dir>/dsl_resolved
bash "$DSH_UE_STUDIO_ROOT/tools/anim-dump/tests/test-resolve-enums.sh"
```

## Rules

- **Read-only.** `execute_python_code` saves every dirty package *before* it runs unless
  `auto_save` is false; every call here passes `false`, and the result's `saved_packages` /
  `dirtied_packages` are checked (a non-empty list prints `WARN`).
- **The server is the full editor, not a commandlet.** `-run=pythonscript` never starts it; the
  auto-start condition is `-ModelContextProtocolStartServer` (5.8.4 `ModelContextProtocolSettings.cpp`).
  One editor per port; never build a project while its editor is open.
- **Three outputs, three blind spots** — read them together:

| Output | Gives | Loses |
|---|---|---|
| DSL (`read_graph_dsl`) | control flow, enum literals, constants | struct Break field names, some member gets (`(ToolMenus\|Get)`), AnimGraph / state-machine / RigVM graphs (empty); fails on `X = InterpTo(X, …)` feedback ("Cycle detected") |
| `DumpBP` / `DumpAnimBP` | field names, state-machine transitions with blend times and priority, pose chain, CDO diffs vs parent | enum literals on Return nodes, defaults of Blueprint-declared variables |
| `execute_python_code` on the CDO | actual variable defaults | — |

- `read_graph_dsl` fails on graphs inside collapsed (composite) nodes in 5.8.4 (`Cannot cast type
  'K2Node_Composite' to 'Blueprint'`, EditorToolset `blueprint.py`); `DumpAnimBP` writes a flat
  `Saved/AnimBPDumps/<Name>_Dump.txt`, so same-named AnimBPs in different folders overwrite each other.
  The per-path `Saved/BlueprintDumps/<path>/` from `DumpBPFolder` is the authoritative copy of both.
- From Git Bash, a lone `/Game` argument is rewritten to `C:/Program Files/Git/Game`; run with
  `MSYS_NO_PATHCONV=1` (the script refuses such a root and reports NOT DONE).
- Dumps are L0 raw material under the asset's licence: distill them into
  `<STUDIO>/engine-reference/` in the studio's words, never commit them.
