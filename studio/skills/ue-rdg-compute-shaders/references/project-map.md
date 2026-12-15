# Reference project map

Working code for every pattern in this skill, from the TA project collection it
was distilled from. Point at these for a complete, compiling implementation.

## Compute + parameter macros + readback

**`ComputeShaderDemo/`** — the canonical minimal compute shader. Shows the whole
chain: `AddShaderSourceDirectoryMapping` in `StartupModule`, the `FGlobalShader`
subclass with `BEGIN_SHADER_PARAMETER_STRUCT` (SRV in / UAV out), `numthreads`
via `ModifyCompilationEnvironment` defines, `FComputeShaderUtils` dispatch, the
`Dispatch`/`DispatchGameThread`/`DispatchRenderThread` interface that routes by
`IsInRenderingThread()`, a `UBlueprintAsyncActionBase` wrapper for a Blueprint
node, and **Pattern A** one-shot readback. Also `CS_ImageEdit.usf` — a texture
convolution (`Texture2D` in, `RWTexture2D` out) with a bounds check. Files under
`Plugins/CS_Plugin/Source/ShaderModule/` and `Plugins/CS_Plugin/Shaders/Private/`.

## Production per-frame analysis + non-blocking readback

**`LXR/` and `LXR-Flux/`** — a real-time environment light-detection system for
stealth gameplay. The reference for **Pattern B**: a `FLXRBufferReadback` wrapper
that hides the 5.5 `FRHIGPUBufferReadback` vs older staging-buffer difference, a
GPU fence, an in-flight atomic, and float-as-scaled-uint accumulation in the
compute shader. `LXR-Flux/Plugins/LXRFlux/Source/LXRFlux/Private/LXRFluxAnalyze.cpp`
and `Shaders/LXRFlux/Analyze.usf`. Study this when a compute readback must run
every frame without a sync stall.

## Compute writing a texture, driven by the renderer

**`UE5-Noise-Generation/`** — a compute shader that fills a noise texture,
dispatched from a SceneViewExtension. Bridges this skill and
`ue-scene-view-extension`: the shader authoring is identical; only the dispatch
site differs.

## Compute inside Niagara

**`UE5NiagaraComputeShaderIntegration/`** — custom compute wired into Niagara via
a Niagara Data Interface and simulation stages (boids example). Reach for this
route when the GPU work should live inside a Niagara system (per-particle sim,
GPU emitters) rather than a standalone dispatch. It reuses the same shader
parameter macro system, plus Niagara-specific data-interface plumbing
(`NDI...ExampleBufferTemplate.ush`, shared `.ush` structs).

## External knowledge base

Provided with this collection (not fetched here — go direct):

- Epic official — "Creating a compute shader in C++":
  https://dev.epicgames.com/community/learning/tutorials/MP6x/unreal-engine-creating-a-compute-shader-c
- Eyez_CG — fast/clean custom compute and raster shaders in UE5:
  https://eyezdomain.com/blog/161n/fast-and-clean-custom-compute-shader-and-raster-shader-in-ue5
- Shadeup — UE5 custom shader tutorials: https://unreal.shadeup.dev
- Reference repos: ysh11o-2020/ComputeShaderDemo, brohaooo/ComputeShaderDemo
  (UE5.3 RDG), Shadertech/UE5NiagaraComputeExample.
- GPU-sim theory for fluid/particle work: Jos Stam, "Stable Fluids" /
  "Real-Time Fluid Dynamics for Games"; GPU Gems Ch.38, "Fast Fluid Dynamics
  Simulation on the GPU".
