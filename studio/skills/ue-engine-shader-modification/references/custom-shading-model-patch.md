# Approach B: a real custom shading model (source patch)

When you need a genuine new shading model — its own ID, its own material pins,
nothing sacrificed — you add one to an engine **source build** and keep the change
as a version-locked `git` patch. A shading model is not one file; the value of
this reference is the map of everything you must touch, drawn from the
`UnrealEngineRetroreflections` "Custom Shading Model" patch (which adds a
"Retro-reflective" model and "Retroreflection Mask/Depth" pins across ~25 files).

## The change surface, by layer

**1. The shading-model identity**
- `Engine/Source/Runtime/Engine/Classes/Engine/EngineTypes.h` — add the
  `EMaterialShadingModel` entry (e.g. `MSM_Retroreflective`).
- `Engine/Source/Runtime/Engine/Public/SceneTypes.h` — the matching enum plumbing.
- `Engine/Shaders/Private/ShadingCommon.ush` — the `SHADINGMODELID_*` define and
  the `GetShadingModelColor`/debug mappings, keeping the max-count in sync.

**2. G-buffer packing (where your custom data lives)**
- `Engine/Shaders/Private/DeferredShadingCommon.ush` — encode/decode your
  parameters into `GBuffer.CustomData` for the new model in
  `EncodeGBuffer`/`DecodeGBuffer`. This is the bridge between the material outputs
  and what the BxDF reads.

**3. The lighting (the BRDF itself)**
- `Engine/Shaders/Private/ShadingModels.ush` — add your `...BxDF` and a `case`
  for it in the dispatch switch.
- `Engine/Shaders/Private/ShadingModelsMaterial.ush` — the material-side glue that
  feeds the model.
- `Engine/Shaders/Private/BRDF.ush` — any new specular/diffuse lobe math the model
  needs (the Retroreflection patch adds ~130 lines here) and `RectLight.ush` for
  area-light support.

**4. Material output pins (exposing artist controls)**
- `Engine/Source/Runtime/Engine/Classes/Materials/Material.h` and
  `Materials/Material.cpp` — the new `MP_CustomData*`-backed properties.
- `Engine/Source/Runtime/Engine/Private/Materials/HLSLMaterialTranslator.cpp` —
  translate the new material inputs into shader code (which `CustomData` slot each
  pin writes).
- `MaterialExpressions.cpp`,
  `MaterialExpressionMakeMaterialAttributes.h`,
  `Engine/Shaders/Private/MaterialTemplate.ush`, `Definitions.usf` — wire the pins
  through the material system and expose the defines.

**5. Editor UI**
- `Editor/MaterialEditor/Private/MaterialEditor.cpp` and `MaterialGraph.cpp` —
  show the new pins on the material output node.
- Pixel Inspector (`PixelInspectorResult.cpp/.h`) — so the new custom data is
  inspectable while debugging.

## Other render paths you must not forget

The BxDF in `ShadingModels.ush` is only the *deferred* path. A new shading model
must be taught to every renderer path that dispatches on shading model, or it
falls back to default (or breaks) in that path. The commonly-forgotten ones:

- **The Path Tracer** — it has a *separate*, self-contained per-shading-model
  BSDF implementation (`PathTracing*.ush`). This is the single most-forgotten
  piece; without it your model renders wrong (or black) in path-traced views and
  bakes.
- **Nanite shading bins / material classification** — recent UE classifies
  materials by shading model for Nanite's deferred material pass; a new ID must be
  registered there or Nanite meshes with your model mis-shade.
- **Lumen** — Lumen's surface cache / material classification also keys off
  shading model; teach it your model so GI treats the surface correctly.
- **Mobile / forward shading** — a separate lighting path (`MobileBasePass*`,
  forward `ShadingModelsMaterial`); handle or explicitly exclude it.
- **Ray tracing (non-path-traced)** — RT material hit shaders may need the model
  too if you use RT reflections/GI.

Keep a per-render-path compatibility matrix, gate the feature behind a cvar while
bringing paths online, and guard the C++↔HLSL numeric `SHADINGMODELID` constants
with a static assert so the two never silently drift.

## Substrate: the alternative worth checking first

Epic's newer **Substrate** material system replaces the fixed shading-model enum
with composable BSDF slabs. If your target engine version has Substrate available
and you can adopt it, a "new look" may be expressible *without* patching the
shading-model enum at all — a mutually-exclusive strategy to this whole patch.
It is the better long-term bet on projects that will span several engine versions;
weigh it before committing to the enum-patch route below.

## Keep it as a version-locked patch

- Produce a `git format-patch` / `.diff` against a **specific** engine version and
  store one per version you support (the Retro repo ships `0001-RetroreflectionSM.patch`
  for 4.26, `UE5Retroreflections_1.patch` for 5.0 EA, etc.).
- Apply with `git apply` / `git am` onto a fresh clone of that exact engine tag,
  then compile the source build.
- Note explicitly which versions it targets; these files churn heavily and the
  patch will reject on a different release or on `ue5-main`. Re-roll on upgrade.

## When to use it

Use B when you need a **first-class model with proper pins and no sacrifice**, and
you already build the engine from source (or can). It's dramatically more robust
and shareable than a drop-in, but it will not apply cleanly across versions and
requires a source build — so don't reach for it if a drop-in (A) or a plugin pass
(`ue-scene-view-extension`) covers the need.
