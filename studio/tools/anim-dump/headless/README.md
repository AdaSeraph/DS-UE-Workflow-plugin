# <STUDIO>/tools/anim-dump/headless — no-editor-UI export of animation-decision assets

The live MCP channels (`anim-dump`, Epic's server) need a running editor. This folder is the
**offline** path for the same L0 material: it starts `UnrealEditor-Cmd` with `-run=pythonscript`
and `-NullRHI`, exports every Chooser / PoseSearch / AnimBP asset as T3D text, and quits.

| File | What it does |
|---|---|
| `run-headless.sh` | Checks the editor, project and `PythonScriptPlugin`, runs the export, prints one result line (`DONE` / `PARTLY DONE` / `NOT DONE`), exits 0 only on `DONE` |
| `export_anim_assets.py` | Runs **inside** the editor: asset registry scan, `ObjectExporterT3D` per asset (files named by package path), `manifest.json` + `report.json` (each failure recorded by asset) |
| `dump_animbp_graphs.py` | Runs inside the editor (`--script dump_animbp_graphs.py`): `DumpAnimBP` for every AnimBlueprint, checks each `Saved/AnimBPDumps/<ABP>_Dump.txt` was written by this run. Needs BlueprintDumpTool (`setup-mcp.sh blueprint-dump` + one build) |
| `chooser_t3d_to_md.py` | Offline: ChooserTable T3D → Markdown decision tables (nested choosers, enum display names via `--enums`, Bool `RowValuesWithAny`); test: `bash <STUDIO>/tools/anim-dump/tests/test-chooser-t3d.sh` |

```bash
bash "$DSH_UE_STUDIO_ROOT/tools/anim-dump/headless/run-headless.sh" --engine D:/UE_5.8 --project D:/AnmationBP/GameAnimationSample/GameAnimationSample.uproject
```

Options: `--out <dir>` (default `<Project>/Saved/AnimDistill`, gitignored by every UE project),
`--roots "/Game;/GASPALS"` (content roots to scan). Env `ANIM_DUMP_CLASSES` overrides the class
list in `export_anim_assets.py`.

## Preconditions (each is checked and named on failure)

1. **The project opens in that engine.** A content-only project on a source build needs the
   engine's plugin modules built for it once:
   `Engine/Build/BatchFiles/Build.bat UnrealEditor Win64 Development -Project=<abs .uproject>`.
   Symptom when skipped: `LogPluginManager: Error: Plugin 'Chooser' failed to load because module
   'ChooserUncooked' could not be found` — the wrapper prints it.
2. `PythonScriptPlugin` (and `EditorScriptingUtilities`) enabled in the `.uproject`.
3. The `.uproject` `EngineAssociation` points at the engine you pass, or you always pass
   `--engine` (the wrapper never relies on the association).

## What the output is — and is not

- T3D is the engine's own reflection text of each UObject: Chooser `ColumnsStructs` /
  `ResultsStructs` / `FallbackResult`, Schema channels, Database animation lists all come through
  as `Name=Value` text. It is **L0 raw material**; distill it into `<STUDIO>/engine-reference/` in
  the studio's words, never commit the dump (Epic content licence — the GASP assets are
  licensed, the facts about their structure are what the studio records).
- AnimBP T3D carries the *class defaults and graph objects* but is not a readable pose chain;
  for the AnimGraph topology run `--script dump_animbp_graphs.py` (BlueprintDumpTool's `DumpAnimBP`).
- Compare two dumps of a rebuilt asset with `../dump_diff.py`.

Results of the first run against GASP on UE 5.8.4:
`<STUDIO>/engine-reference/unreal/gasp/asset-dump-5.8.md`.
