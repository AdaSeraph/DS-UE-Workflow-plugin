# Landscapes and landscape runtime virtual textures

Creating a landscape (flat or from a heightmap), adding colour / height **runtime virtual
textures** (RVT) to it, and working out why an RVT shows nothing.

> **Provenance.** Ported from `ueboxai/uebox` `resources/skills/ue-landscape`, Apache-2.0,
> commit `dc7d643`, merged 2026-10-21. Upstream drove the editor through its own plugin tools
> (`landscape_list`, `landscape_create`, `landscape_setup_rvt`); rewritten here for editor
> Python / Epic's MCP toolsets. Not re-verified here — the pinned engine wins on conflict.
> Scattering on terrain: `pcg-editor-authoring.md`.

## Driving it from this studio

Epic's toolsets have no landscape-creation tool. Landscape creation and RVT wiring are editor
Python (through `ProgrammaticToolset.execute_tool_script` when MCP is connected — `ue5-mcp` §0) or
the editor's *New Landscape* panel; the RVT volume and the landscape's RVT list are actor and
property edits (`ActorTools` / `ObjectTools`); the landscape material's RVT output is material
authoring (`ue-materials-rendering`, its material-graph-authoring reference). Refuse to write
while PIE runs.

## Sizes are rounded — say so

A landscape can only be built from the fixed section / component combinations in the editor's New
Landscape panel: asking for 1000 m gives 1008 m. Report **what was asked and what was built** —
never repeat the requested size as the result. Up to 8,160 quads per side; bigger terrain needs a
larger quad size or a split.

- A **height range** is the drop between pure black and pure white in the heightmap (mid-grey = 0),
  not the terrain's actual height. Leave it out for flat terrain.
- A heightmap whose size is not a legal landscape size is resampled to the nearest legal one — say
  so.
- `.raw` / `.r16` have no header; if the engine had to guess between several sizes, ask for a
  16-bit PNG instead. 8-bit PNGs import with visible terracing — a 16-bit source gives smooth
  slopes.
- No sculpting or layer painting from script: to reshape, rebuild from a new heightmap. Hand-authored
  landscape materials (layer blends, auto-slope) are material work.

## RVT works only when five things line up

Missing any one gives **no error** — just black patches or no blending ("RVT 是黑的"、
"草和地面融合没效果"、"地形边缘发黑").

| # | What | Notes |
|---|---|---|
| 1 | Project setting: virtual texture support (`r.VirtualTextures=True` under `[/Script/Engine.RendererSettings]`) | whole project + editor restart — ask first |
| 2 | An RVT asset of the right type (colour vs height) | |
| 3 | The landscape **and every streaming proxy** draw into it | proxies are easy to miss in World Partition |
| 4 | An RVT volume covering the whole landscape (height RVT: full height too) | on 5.0–5.4 in a WP level the engine measured only loaded cells — load the whole landscape (World Partition window → select all → Load) and size the volume again |
| 5 | The landscape material has a **Runtime Virtual Texture Output** node with BaseColor (colour) or WorldHeight (height) connected | the landscape material is often shared by several landscapes and levels — list referencers first and say what else changes. A check of the graph doesn't see inside Material Layers: say so if the material uses layer stacks |

Setup that wrote 2–4 while 1 or 5 is unmet means **RVT does not work yet** — never report it as
done. All five met is still a check of the wiring, not the picture: screenshot where meshes meet
the ground and near the landscape edge before saying the blend works.

For "RVT is black / blending does nothing": walk the five items in order and name the first one
that fails.

New landscapes and RVT assets are left unsaved until the user asks to save.
