# Reference project map

From `MLSLabsGaussianSplattingRenderer-UE` (MaLanShan Audio & Video Laboratory), a
UE5.5 plugin for real-time 3DGS/4DGS.

## Honest grounding note

This plugin ships **precompiled** — the repository contains the built DLLs, the
`.uplugin`, `Build.cs`, one composite `.usf` (`MLSLabs.usf`), and the README, but
**not** the C++ source of the proxy/component classes. This skill therefore distills
the plugin's **architecture** (recovered from the class/object map, the `Build.cs`
dependencies, the composite shader, and the README) combined with UE's standard,
well-documented `FPrimitiveSceneProxy` pattern. Treat the class names as the shape
of a working design, not as copy-paste source.

## Recovered class map

- `GaussianSplattingComponent` (on a `NoPhysicsPrimitiveComponent` base) +
  `GaussianSplattingActor` — the placeable primitive.
- `GaussianSplattingSceneProxy` — the render-thread `FPrimitiveSceneProxy` doing the
  work.
- `AnimatableGaussianSplattingActor` / `AnimatableGaussianSplattingComponent` — 4DGS
  volumetric-video playback, integrated with `LevelSequence`/Sequencer.
- `MLSLabsRendererSubsystem` — shared renderer/device coordination.
- `GaussianSplatingRendererLibrary` — the bridge to the native renderer.
- `Shaders/Private/MLSLabs.usf` — the depth-correct composite pass.
- `Source/ThirdParty/GaussianSplatingRenderer` (native DLL) + `libtorch` — the CUDA
  splat renderer and its dependencies.

## Capabilities (per README)

- 7M+ static gaussians at 50+ FPS, 4DGS at 100+ FPS (RTX 4070Ti); standard `.ply`
  import (static and sequence); Sequencer keyframing; Win64 / DX12 / SM6.x / NVIDIA
  (Turing+); VR/binocular in the Pro build.

## Adjacent skills

- **`ue-rdg-compute-shaders`** — the sort/raster compute passes if you build the
  splat renderer yourself instead of wrapping CUDA.
- **`ue-scene-view-extension`** — the lighter tool if you only need to composite an
  externally-produced image over the finished frame.
- **`ue-niagara-compute-integration`** — for modest counts where Niagara can still
  render, fed by your own compute.
