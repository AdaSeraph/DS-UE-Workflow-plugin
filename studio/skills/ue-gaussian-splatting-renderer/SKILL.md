---
name: ue-gaussian-splatting-renderer
description: Render 3D/4D Gaussian Splatting or massive point data via a custom scene primitive instead of Niagara. Triggers on 3DGS, 4DGS, splats, point cloud, FPrimitiveSceneProxy, GetDynamicMeshElements, volumetric video. 中文触发：高斯泼溅/点云渲染/自定义图元渲染/绕过 Niagara。
user-invocable: true
metadata:
  argument-hint: '[splatting renderer question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-gaussian-splatting-renderer/SKILL.md
---

> **DSH invocation:** `/ue-gaussian-splatting-renderer [splatting renderer question]`

# A custom primitive render pipeline for Gaussian Splatting (bypassing Niagara)

## Activation / 何时用

- Trigger —— 要在 UE 里渲染 3DGS / 4DGS 高斯泼溅数据
- Trigger —— 需要自定义 `FPrimitiveSceneProxy` 承载海量持久图元
- Trigger —— 与外部原生渲染器互操作、深度正确合成

**不适用**：作者化 VFX → `ue-niagara-effects`；后处理钩子 → `ue-scene-view-extension`（正文明确说明为何**不**用它）。这是探索性技术，进主线前先确认需求真实存在。


## What this is for

Rendering **3D/4D Gaussian Splatting (3DGS/4DGS)** — millions of splats, or a
volumetric-video sequence — inside UE5 at real-time frame rates. The naive route,
a Niagara particle system, collapses at this scale: per-frame CPU↔GPU sync and
per-object lifecycle management for millions of ellipsoids is a catastrophic
bottleneck. The workable route is a **custom low-level render pipeline** built on
UE's own primitive extension point, the `FPrimitiveSceneProxy`, so your splats are
drawn as part of the scene render with none of Niagara's per-particle overhead.

This same architecture applies to any *massive, self-managed point/geometry
dataset* you want rendered as part of the scene — point clouds, custom particle
renderers, external-simulation output. Gaussian Splatting is the driving example
(from the `MLSLabsGaussianSplattingRenderer-UE` plugin). Note: that plugin ships
precompiled, so this skill distills its **architecture** (the class structure,
`Build.cs`, the composite shader, and the standard UE proxy pattern), not its
proprietary internals.

## Why FPrimitiveSceneProxy, not SVE or Niagara

Three ways to get pixels into a UE frame — pick by what you're doing:

- **Niagara** — great for authored VFX, wrong for millions of persistent splats:
  the sim/render object model doesn't scale to that count without stalling.
- **SceneViewExtension** (`ue-scene-view-extension`) — a post-process hook that
  reads the *finished* frame; it can composite but it isn't a way to *render your
  own geometry as a scene primitive* with correct depth from the start.
- **`FPrimitiveSceneProxy`** — the engine's supported render-thread representation
  of a primitive component. This is where custom in-scene rendering belongs: your
  proxy is asked to draw each frame, participates in visibility/depth, and can
  issue whatever RDG compute + raster passes it needs. This is the Gaussian route.

## The architecture

A component/proxy/actor trio plus a subsystem, mirroring the MLSLabs class map:

- **`UGaussianSplattingComponent`** (a custom `UPrimitiveComponent`; MLSLabs uses a
  `NoPhysicsPrimitiveComponent` base since splats need no collision) — the
  game-thread object that owns the splat asset and transform, and creates the proxy.
- **`FGaussianSplattingSceneProxy : public FPrimitiveSceneProxy`** — the
  render-thread twin. Created in `UPrimitiveComponent::CreateSceneProxy()`. This is
  where the actual per-frame rendering happens: sort the splats by depth, run the
  compute/raster that rasterizes ellipsoids, and produce the splat image. It
  reports bounds so the engine can cull it.
- **`AGaussianSplattingActor`** — a thin actor wrapping the component for placement;
  an **`AAnimatableGaussianSplattingActor`** variant drives 4DGS sequences.
- **`UMLSLabsRendererSubsystem`** — a subsystem coordinating shared renderer state,
  device setup, and asset lifetime across instances.

The critical idea: the heavy work lives on the render thread inside the proxy, and
the splat data lives in GPU buffers that persist across frames — never round-
tripped through the game thread per frame. See `references/primitive-scene-proxy.md`.

## Interop with an external native renderer + depth-correct compositing

MLSLabs offloads the actual splat sort+rasterize to a **native third-party
renderer** (`GaussianSplatingRenderer.dll`) built on CUDA/libtorch, which produces
an **RGBA color image and a depth image**. UE then composites that external output
into the scene with a full-screen pass that respects scene occlusion:

```hlsl
// MLSLabs.usf (composite): external splat image vs. the engine's scene depth
float currentSceneDepth = SceneDepthTexture.Load(int3(depthPixel, 0)).r;
float externalDepth     = img_depth.Load(pixelCoordGSR).r;
float4 externalColor    = img_rgba.Load(pixelCoordGSR);

bool bDrawExternal = (externalDepth + DepthCompareBias) > currentSceneDepth;   // depth test
OutColor = bDrawExternal
    ? float4(externalColor.rgb * externalColor.a + currentSceneColor.rgb * (1 - externalColor.a), externalColor.a)
    : currentSceneColor;                                                        // alpha blend where visible
```

That depth comparison is what makes splats occlude and be occluded by ordinary
scene geometry correctly, instead of floating on top. The interop path (sharing GPU
resources via `D3D12RHI`, staging the native DLLs and loose `.ply` data so packaged
builds can load them) is covered in `references/external-renderer-interop.md`.
You do *not* need an external renderer — you can rasterize splats in your own RDG
compute/raster passes inside the proxy — but if you wrap an existing CUDA
implementation, this is the bridge.

## Build.cs and platform reality

```csharp
PublicDependencyModuleNames.AddRange(new[] {
    "Core","CoreUObject","Engine","RenderCore","RHI","Renderer","Projects","D3D12RHI" });
// Private renderer paths for FPrimitiveSceneProxy internals:
PrivateIncludePaths.Add(EngineDirectory + "/Source/Runtime/Renderer/Private");
PrivateIncludePaths.Add(EngineDirectory + "/Source/Runtime/Renderer/Internal");
// LevelSequence for 4DGS playback; stage native DLLs + loose PLY as RuntimeDependencies.
```

Be honest about the constraints this architecture carries: MLSLabs is Win64 / DX12
/ Shader Model 6.x / NVIDIA-only precisely because it leans on a CUDA renderer and
`D3D12RHI` interop, and it depends on private/internal renderer headers (upgrade-
fragile). A pure-RHI proxy (no CUDA) is more portable but you write the splat
rasterizer yourself. `references/external-renderer-interop.md` covers the staging
and packaging gotchas (loose `.ply` via `SystemNonUFS`, bundling the CUDA/libtorch
DLLs).

## 4DGS / Sequencer

Volumetric video is a sequence of per-frame splat sets. The `Animatable` actor +
`LevelSequence` integration lets a Sequencer track keyframe which frame is live,
streaming GPU buffers per frame while keeping the render-thread proxy stable.

## Verification Checklist

- [ ] 确认了为何用 `FPrimitiveSceneProxy` 而非 Niagara / SVE（正文 §Why 的三条判据）
- [ ] Proxy 的生命周期与组件正确配对，渲染线程无悬垂引用
- [ ] 所有游戏线程 → 渲染线程的数据传递走 `ENQUEUE_RENDER_COMMAND`，没有跨线程直接读组件状态
- [ ] 深度写入正确，与场景其他几何的合成顺序符合预期
- [ ] 与外部原生渲染器互操作时，资源所有权与同步点写明
- [ ] 平台/RHI 限制按正文 §Build.cs and platform reality 核对过
- [ ] 渲染 API 已对 `<ENGINE>` 5.8 源码核实（渲染层跨版本变动大）


## Reference files

- `references/primitive-scene-proxy.md` — the component→proxy pattern in depth:
  `CreateSceneProxy`, the render-thread lifecycle, bounds/culling, issuing RDG
  passes from a proxy, and why this scales where Niagara doesn't.
- `references/external-renderer-interop.md` — wrapping a native CUDA/libtorch
  renderer: producing color+depth, `D3D12RHI` resource sharing, the depth-composite
  pass, and staging DLLs + loose `.ply` for packaged builds.
- `references/project-map.md` — the MLSLabs class map and what each piece does, plus
  the honest note on precompiled grounding.

## Related skills

- **`ue-rdg-compute-shaders`** — the compute/raster passes you issue from inside the
  proxy to sort and rasterize splats yourself (the no-CUDA route).
- **`ue-scene-view-extension`** — if instead you only need to composite an
  externally-produced image over the finished frame, an SVE post-process pass is the
  lighter tool; use it when you don't need true in-scene primitive rendering.
- **`ue-niagara-compute-integration`** — when the data volume is modest enough that
  you *do* want Niagara to render, fed by your own compute.
