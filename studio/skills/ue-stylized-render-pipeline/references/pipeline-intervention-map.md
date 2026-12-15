# The UE5 deferred frame, annotated for stylization

This is the pass-by-pass anatomy of `FDeferredShadingSceneRenderer::Render()`
with the stylization hook at each stage called out. Use it to answer *"where in
the frame does my feature belong, and what code owns that stage?"* The pass list
is grounded in `ue5-main`'s `DeferredShadingRenderer.cpp`; exact ordering shifts
between engine versions, so confirm against your version's source.

## How to find the stage in source (do this once)

The fastest way into the renderer is a RenderDoc capture: take a frame capture
(RenderDoc plugin), filter the event browser by `draw`, pick a distinctively
named pass (e.g. `BasePassParallel`), and global-search that string in your
engine solution. Set a breakpoint, walk the callstack up to
`FDeferredShadingSceneRenderer::Render`, and you are standing exactly where the
pass is issued. Passes are scoped with `RDG_EVENT_SCOPE(GraphBuilder, "Name")`,
so those names are your search keys.

## The stages, in frame order

**PrePass / Depth (`RenderPrePass`).** Early-Z depth. Nothing to restyle, but it
establishes depth used by every screen-space effect downstream.

**CustomDepth / CustomStencil (`RenderCustomDepthPass`).** The masking stage.
Objects with "Render CustomDepth Pass" enabled write depth and a stencil value
here. This is how you tell later passes *which objects* get stylized — read the
stencil in your outline/post pass and gate on it. If your style is per-object
(characters toon, world realistic), you will consume this. It can run before or
after the base pass depending on `CustomDepthPassLocation`.

**Base Pass (`RenderBasePass`).** Objects draw their G-buffer: base color,
world normal, metallic/roughness/specular, and — critically — the **Shading
Model ID** plus per-model `CustomData`. Two stylization hooks live here:
- *Material-level* looks (posterized albedo, ramp lookups, emissive "unlit"
  tricks) are just the material output written into the G-buffer.
- A **custom shading model** writes its ID and packs its parameters into
  `CustomData` here, to be read back in the lighting stage. The pack/unpack lives
  in `DeferredShadingCommon.ush`. (Building that model → `ue-engine-shader-modification`.)

**Custom mesh passes (inserted around/after Base Pass).** Any extra per-object
geometry pass you add — the backface-extrude outline, hatching geometry, a
stylized proxy draw — is issued here as its own `EMeshPass`. This is the stage
`references/custom-mesh-draw-pass.md` builds. It is object-space and view-stable
because it is real geometry going through the rasterizer.

**Lighting (`RenderLights`, `RenderDeferredReflectionsAndSkyLighting`).** The
deferred light loop reads the G-buffer and shades. A custom shading model's BxDF
runs here (via the `switch (GBuffer.ShadingModelID)` in `ShadingModels.ush`).
This is where a toon ramp is applied to the light response — and where you must
decide direct-vs-indirect handling (next row).

**Lumen GI (`RenderDiffuseIndirectAndAmbientOcclusion`, `UpdateLumenScene`,
`RenderLumenSceneLighting`).** Indirect diffuse/specular. The toon "anti-flat
fill" problem lives at the seam between this and direct lighting: quantize the
direct term against the real Virtual Shadow Map, keep Lumen's indirect smooth,
composite. Flattening or preserving GI is a deliberate choice made here.
(→ `ue-engine-shader-modification`, `references/toon-reference.md`.)

**Translucency (`RenderTranslucency`).** Transparent objects shade in their own
forward pass with their own lighting path — a custom shading model in the
deferred loop does *not* automatically apply to translucents. If your style must
cover hair, glass, or particles, budget separate translucency work.

**Velocity (`RenderVelocities`).** Motion vectors for TAA/motion blur. You rarely
touch it, but it is why screen-space patterns flicker: TAA reprojects using
velocity and fights any pattern locked to screen space.

**Post-processing (`AddPostProcessingPasses`).** The screen-space world. This is
where a `SceneViewExtension` injects passes and where post-process materials run:
edge-detect outlines, Kuwahara/oil, halftone/comic, watercolor pigment & paper,
posterize, color grade. The exact injection point within post (before DOF, before
or after tonemap) matters — inject too late and your effect gets tonemapped
twice or blurred by DOF. (→ `ue-scene-view-extension`, which catalogs the hook
points.)

## Choosing a stage from this map

- The feature is **how a surface responds to light** → Base Pass (write) +
  Lighting (read): a custom shading model.
- The feature is **a line or extra marks locked to geometry** → a custom mesh
  pass.
- The feature is **which objects get styled** → CustomDepth/Stencil, consumed
  elsewhere.
- The feature is **a filter over the finished image** → post-processing via SVE.
- The feature is **indirect-light behavior** → the Lumen/direct seam.
- The feature needs **precomputed GPU data** for a post pass → a standalone
  compute pass whose output the SVE samples.

Cross-reference every choice with the object-space vs screen-space axis in
SKILL.md — the same feature can sometimes be done in two stages, and that axis is
how you break the tie.
