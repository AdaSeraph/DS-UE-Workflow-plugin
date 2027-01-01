# Agent QA loop through Epic's MCP / 经 Epic MCP 的「看—改—验」闭环

> **Provenance.** Facts distilled on 2026-11-02 from `per-simmons/unreal-agent-harness` @
> `bf8dc7a` (README, `docs/TROUBLESHOOTING.md`, `docs/pie-qa-capture.md`,
> `docs/programmatic-toolset-capabilities.md`, `docs/lighting-safety-review.md`). **That
> repository has no license**, so nothing is copied: this file restates the findings in this
> template's words and its scripts (`ue_qa.py`, `ue_launch.sh`, `ue_crashlog.sh`) are not
> vendored. Upstream measured on UE 5.8 / macOS with Epic's `ModelContextProtocol` plugin; its
> source references point into the 5.8 `EditorAppToolset` and `EditorToolset` code. Record:
> `<STUDIO>/engine-reference/unreal/ue-ecosystem-merge.md`.
>
> **Engine: UNVERIFIED here.** Re-check each behaviour on the pinned engine; toolset and tool
> names are discovered with `list_toolsets` / `describe_toolset` (§0.1), never assumed.

Story evidence still follows `<STUDIO>/docs/run-and-observe.md` (a retained screenshot in
`production/qa/evidence/`). This file is how an agent *sees* its own editor work between edits.

## The loop / 闭环

1. **Act** — one mutation through `call_tool` (§0.3: one at a time).
2. **Capture** — `EditorAppToolset.CaptureViewport` with a `captureTransform` (shoots from a pose
   without moving the user's camera), `annotations` on (coordinate grid + actor labels), UI off.
3. **Decode** — the result is a multi-megabyte base64 PNG. Never paste it into context: let the
   client save the large tool result to a file (DeepSeek Harness does), extract the `data` field to a
   `.png`, and keep the camera pose and labelled actor positions as JSON beside it.
4. **Read** — open the PNG; reason about space from the JSON, not from pixels alone.
5. **Correct** and repeat. Read errors through the log toolset; check overlaps with a bounds
   query or a world trace rather than by eye.

Per build step, shoot **three angles**: top-down (layout, overlap), eye level (look), player eye
(gameplay feel). A single beauty shot hides overlap and scale errors.

## Capturing the real play camera / 截到真正的游戏相机

- `CaptureViewport` reports the **editor viewport client's** camera, but its pixels are the
  framebuffer of that viewport widget. In **in-viewport PIE** the game renders into that widget,
  so the image is the possessed game camera even though the returned camera metadata is the
  editor's. In **Simulate**, the editor flycam is the view: you get the editor camera.
- **Method 1 (preferred):** start PIE in the viewport with `warmupSeconds: 0`, so `StartPIE`
  returns on the first tick after PIE starts, then capture immediately. "PIE ended before warmup
  completed" means PIE really tore down inside the warmup window (the error comes from a
  teardown branch, not a detection bug); find out why before retrying.
- **Method 2 (fallback):** in Simulate, find the *Simulate-world* pawn (not the editor-world
  one), read its runtime world transform, compute `pawn transform × camera offset` (the spring-arm
  pose, `/ue-gameplay-cameras`), and pass that pose as the capture transform. It reconstructs the
  view; it is not the engine's camera.
- A desynchronised MCP camera (captures identical wherever you set the camera) is common after
  the user moved the viewport or after PIE: capture from an explicit transform, or reset by
  framing an actor.

## What Epic's ProgrammaticToolset cannot do / 程序化工具集的边界

`execute_tool_script` is an orchestration sandbox, not Python: no `unreal` module, imports
limited to a short allowlist (`json`, `math`, `datetime`, `copy`, `re`, `time`), `exec`/`eval`/
`compile` removed, read-only project-scoped `open()`, and the only door to the engine is
`execute_tool("<Toolset>.<Tool>", json)`. No registered stock tool calls an arbitrary UFUNCTION
on an actor. To call one, expose it yourself as an AICallable tool (`/ue-toolset-authoring`) or
use a channel with real Python (`execute_python` where enabled, VibeUE's
`execute_python_code`, ue-mcp).

## Connection and boot traps / 连接与启动

| Symptom | Cause → fix |
|---|---|
| "Unable to connect" | The server is not running in the project that is open now: plugin not enabled in *this* project, `bAutoStartServer` false (enabling the plugin alone does not start it), editor not fully restarted, or another editor already holds the port |
| Only `AgentSkillToolset` in `list_toolsets` | `AllToolsets` not enabled in the `.uproject` (the building toolsets ship disabled) |
| Port 8000 taken | Another app owns it: set `ServerPortNumber` (`setup-mcp.sh epic --port <n>`) and emit the matching DSH row via `setup-mcp.sh dsh-config --port <n>` |
| Right tool, wrong project | A stale editor answers: identify it (`epic-server-operations.md` § Identify the editor) and quit it |
| Port dead after a crash | The crash reporter process can keep the port: end it, then relaunch |
| macOS editor hangs at boot, no log | `bRemoteExecution=True` (Python remote execution's multicast listener) — turn it off for that machine |

## Editing traps seen through MCP / 经 MCP 编辑时的坑

- **Imports at the wrong scale** (×10 or ×100, Y-up vs Z-up): read the bounds of every import
  before placing it. A "shadow with no mesh" is usually the camera inside a giant mesh, or
  `bOwnerNoSee` on the pawn.
- **Material node property names differ per node class** (a `Constant` uses `r`, a
  `Constant3Vector` uses `constant`): list the properties first.
- **Growing an array by several entries in one `set_properties` call** fails as ambiguous:
  append one entry per call.
- **PCG:** execution state is shared per graph asset — run graph execution and data-view reads
  for one volume at a time (concurrent calls freeze the editor). A Grid with
  `bCullPointsOutsideVolume` can return zero points on the first execute; clip with a real
  surface or a cull-outside-bounds node instead. Static Mesh Spawner meshes live on the
  spawner's mesh selector subobject, and mesh references need the `.AssetName` suffix.
- **Lighting:** an extreme manual `AutoExposureBias` (e.g. +10 EV) blows the view out white;
  stay near 0–2. A sky with black gaps is missing a SkyAtmosphere / SkyLight or a directional
  light flagged as the atmosphere sun. Change lights in the normal editor, not inside PIE or
  Simulate, and add plugin-supplied sky actors only after checking they are safe in that
  plugin's version.

## Related / 相关

- `<STUDIO>/docs/run-and-observe.md` — the evidence rule and the `-game` + `HighResShot` path
- `references/editor-scene-ops.md` — placement, rotation, screenshots
- `references/epic-server-operations.md` — recovery, identify the editor
- `/ue-gameplay-cameras` — the camera offset Method 2 reconstructs
