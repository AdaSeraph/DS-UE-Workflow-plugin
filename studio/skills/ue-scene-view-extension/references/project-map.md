# Reference project map

Working code for every pattern this skill describes, from the TA project
collection this skill was distilled from. Point at these when you want a
complete, compiling implementation rather than a snippet. Paths are relative to
the collection root.

## The flagship: multi-pass screen-space effect

**`ue5_custom_ssgi/`** — screen-space global illumination as a plugin. The most
complete SVE example: a 3-pass RDG pipeline (ray-march → horizontal bilateral
blur → vertical blur + temporal accumulate + composite) injected at
`EPostProcessingPass::BeforeDOF` via `SubscribeToPostProcessingPass`. Study it
for: MRT outputs, per-view temporal history keyed by `View.GetViewKey()` with
stale-view pruning, `QueueTextureExtraction` for cross-frame data, CVar-driven
tuning (`r.CustomSSGI.*`), `RDG_GPU_STAT_SCOPE` profiling, and reconstructing
world position/normal from the G-buffer in the `.usf`.
Key files: `Plugins/CustomSSGI/Source/CustomSSGI/Private/CustomSSGIViewExtension.cpp`,
`Plugins/CustomSSGI/Shaders/CustomSSGI.usf`, and the module's `StartupModule`
(shader-path mapping + `OnPostEngineInit` registration).

## Foundations: passes from scratch, no material system

**`UE5HelloTriangle/`** — the minimal from-scratch raster pass. Draws a triangle
into scene color from `PrePostProcessPass_RenderThread` using a hand-built
`FGraphicsPipelineStateInitializer`, custom vertex/index buffers, and a vertex
declaration. Also the reference for **safe SVE teardown** (neutralize
`IsActiveThisFrameFunctions`, `Reset` inside `ENQUEUE_RENDER_COMMAND`,
`FlushRenderingCommands`). Files:
`HelloTriangle/Source/HelloTriangle/Private/HelloTriangleViewExtension.cpp`,
`HelloTriangleSubSystem.cpp`, `Shaders/Private/HelloTriangle.usf`.

**`SceneViewExtTest/`** — a compact SVE with vertex + pixel + compute shaders,
registered from a component. Good for seeing the override set and the shorter
`SubscribeToPostProcessingPass` signature. Files under
`Plugins/SceneVETestPlugin/Source/SceneVETesting/Private/`.

**`UE5-Noise-Generation/`** — runs a compute shader from an SVE to fill a noise
texture; a clean minimal compute-in-SVE example.

## Hardware ray tracing via SVE

**`CustomRaytracingShader/`** — the same ray-traced shadow implemented two ways:
inline `RayQuery` in a pixel shader vs. a full `SF_RayGen` pipeline reusing the
engine's material SBT. See `references/ray-tracing-passes.md`. Files:
`Source/CustomRaytracingShader/Public/SimpleShadowViewExtension.cpp`,
`Shaders/SimpleShadow.usf`.

## Related but different mechanisms (other skills)

These live in the same collection but are covered by sibling skills — noted here
so you can find them and route correctly:

- **`ComputeShaderDemo/`, `LXR/`, `LXR-Flux/`** — GPGPU compute, the shader
  parameter macro system, and async GPU→CPU readback (`FRHIGPUBufferReadback`,
  poll `IsReady()`, `AsyncTask` to the game thread) without a sync stall. When a
  task is pure computation with no scene inputs, it needs a compute dispatch, not
  an SVE. → **`ue-rdg-compute-shaders`**.
- **`UnrealEngineRetroreflections/`** — drop-in override of engine
  `ShadingModels.ush` to smuggle data through the Clear Coat shading model, no
  plugin. **`MooaToon/`** — full engine fork integrating toon shading into the
  `DeferredShadingRenderer` with Lumen/VSM/RT-shadow compatibility. Both modify
  engine shading source rather than adding a plugin pass. →
  **`ue-engine-shader-modification`**.
- **`MLSLabsGaussianSplattingRenderer-UE/`** — a custom compute+raster dual
  pipeline that bypasses the built-in renderer to sort and draw millions of
  Gaussian splats. An advanced application combining compute and raster; uses SVE
  concepts but is its own architecture.
- **`UE5NiagaraComputeShaderIntegration/`** — custom compute wired into Niagara
  via a data interface; relevant when the compute work should live in a Niagara
  system. → **`ue-rdg-compute-shaders`**.

## External knowledge base

Further reading provided with this collection (not fetched here — go direct):

- Shadeup — end-to-end UE5 custom shader tutorials: https://unreal.shadeup.dev
- Eyez_CG — "fast and clean custom compute and raster shader in UE5":
  https://eyezdomain.com/blog/161n/fast-and-clean-custom-compute-shader-and-raster-shader-in-ue5
- Epic official — "Creating a compute shader in C++":
  https://dev.epicgames.com/community/learning/tutorials/MP6x/unreal-engine-creating-a-compute-shader-c
- Reference compute-shader repos: ysh11o-2020/ComputeShaderDemo,
  brohaooo/ComputeShaderDemo (UE5.3 RDG), Shadertech/UE5NiagaraComputeExample.
