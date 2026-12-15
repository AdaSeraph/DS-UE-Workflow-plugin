# Interop with an external native renderer + depth compositing

You can rasterize splats yourself in RDG passes inside the proxy. But MLSLabs shows
the other common route: wrap an **existing native renderer** (here a CUDA/libtorch
`GaussianSplatingRenderer.dll`) that does the sort+rasterize, have it produce a
color and a depth image, and composite those into the UE scene. This reference is
about that bridge and its packaging realities.

## The data flow

1. The native renderer, given the current view matrices, produces two images:
   `img_rgba` (splat color + alpha) and `img_depth` (splat depth).
2. UE shares GPU resources with it through **`D3D12RHI`** (the plugin depends on
   `D3D12RHI` explicitly, and is DX12/NVIDIA-only for this reason). This avoids a
   CPU round-trip of the images.
3. A full-screen pass composites the external images against the engine's
   `SceneColor` / `SceneDepth`, respecting occlusion.

## The depth-correct composite pass

The composite must honor scene depth so splats sit correctly among ordinary
geometry rather than floating on top:

```hlsl
// map the render-target pixel to the (possibly differently sized) scene-depth buffer
float currentSceneDepth = SceneDepthTexture.Load(int3(depthPixel, 0)).r;
float externalDepth     = img_depth.Load(pixelCoordGSR).r;
float4 externalColor    = img_rgba.Load(pixelCoordGSR);

bool bDrawExternal = (externalDepth + DepthCompareBias) > currentSceneDepth;  // depth test
OutColor = bDrawExternal
    ? float4(externalColor.rgb * externalColor.a + currentSceneColor.rgb * (1 - externalColor.a), externalColor.a)
    : currentSceneColor;
```

Practical notes from the MLSLabs shader:
- **Handle view-rect and buffer-size mismatches.** Editor vs PIE and dynamic
  resolution mean the scene-depth buffer size and view rect differ from the splat
  image; map coordinates via `ViewRectMin` / `SceneDepthViewRectMin` /
  `SceneDepthViewRectSize` and clamp to buffer bounds (a real bug they fixed was
  "blending artifacts from depth-buffer resolution mismatch between Editor and
  Play").
- **Expose a `DepthCompareBias`** to fight z-fighting between the two depth sources.
- Composite via a proxy pass or a SceneViewExtension (`ue-scene-view-extension`) —
  the shader is the same either way.

## Packaging & staging gotchas (the part that breaks in shipped builds)

Native DLLs and non-UAsset data don't get staged automatically:

- **Stage every native DLL as a `RuntimeDependency`** — the renderer DLL, its deps
  (`tbb12.dll`), and the whole CUDA/libtorch set (`torch_cuda.dll`, `cudart*.dll`,
  `cublas*.dll`, `cudnn*.dll`, …). Missing one = the plugin loads in editor but
  crashes in a packaged build.
- **Stage loose `.ply` splat data explicitly.** `DirectoriesToAlwaysStageAsNonUFS`
  is unreliable; MLSLabs adds the data via `RuntimeDependencies.Add(path,
  StagedFileType.SystemNonUFS)` so the native library can do real filesystem I/O on
  it in packaged builds. Copy imported PLY into the project and reference it by
  relative path.
- **Consider multi-GPU / non-primary GPU** (render on GPU id > 0) and decouple heavy
  deps (MLSLabs prompts the user to download libtorch on first use rather than
  bundling ~GBs).

## When you don't need any of this

If you write the splat rasterizer yourself with RDG compute + raster inside the
proxy, you skip the native-DLL staging, CUDA lock-in, and D3D12-only constraint
entirely — at the cost of implementing (and optimizing) the sort + ellipsoid
rasterization. See `ue-rdg-compute-shaders` for those passes.
