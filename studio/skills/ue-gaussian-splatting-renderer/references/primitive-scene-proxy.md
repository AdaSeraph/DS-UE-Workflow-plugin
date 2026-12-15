# The component → scene-proxy pattern

`FPrimitiveSceneProxy` is UE's supported render-thread representation of a
primitive. It is the right extension point for drawing *your own geometry as part
of the scene* — it participates in visibility and depth, and you control exactly
what RDG work it issues each frame. For massive splat/point data it beats Niagara
because there is no per-particle engine object and no per-frame game-thread round
trip: the data lives in GPU buffers and the proxy just draws it.

## The trio

- **Component** (`UPrimitiveComponent` subclass; MLSLabs uses a no-collision
  `NoPhysicsPrimitiveComponent`). Game-thread. Owns the splat asset + transform.
  Override `CreateSceneProxy()` to spawn the proxy, and `CalcBounds()` to report a
  bounding box so the engine can cull the primitive.
- **Scene proxy** (`FPrimitiveSceneProxy` subclass). Render-thread twin, created
  from `CreateSceneProxy()`. Holds render resources and does the drawing.
- **Actor** — a thin wrapper for placement; an animatable variant for 4DGS.

```cpp
FPrimitiveSceneProxy* UGaussianSplattingComponent::CreateSceneProxy()
{
    return new FGaussianSplattingSceneProxy(this);   // hand game-thread data to the RT twin
}
FBoxSphereBounds UGaussianSplattingComponent::CalcBounds(const FTransform& X) const
{
    return FBoxSphereBounds(SplatBounds.TransformBy(X));   // computed from the loaded splats
}
```

Anything the proxy needs from the component must be *copied* into the proxy at
construction (or pushed via a thread-safe update) — the proxy runs on the render
thread and must not read game-thread `UObject` state directly.

## Where the rendering happens

Depending on engine version and how "custom" you go, a proxy renders through one
of:

- `GetDynamicMeshElements(...)` — the standard hook to submit mesh batches for the
  views being rendered. Fine when you can express splats as mesh batches.
- A deeper custom pass — for a bespoke sort+rasterize (or an external renderer),
  the proxy issues its own RDG compute + raster passes when its views are drawn.
  This is the heavy Gaussian path: the proxy sorts splats by view depth and
  rasterizes ellipsoids into a target, then that target is composited into the
  scene (see `external-renderer-interop.md`).

Whichever you use, the splat buffers are created once and persist across frames
(pooled/registered into each frame's graph), so per-frame cost is draw + sort, not
upload.

## Lifecycle & threading rules

- Create the proxy in `CreateSceneProxy`, and call `MarkRenderStateDirty()` on the
  component when the data changes so the engine recreates/refreshes the proxy.
- Never touch the component/`UObject`s from proxy code; marshal updates via
  `ENQUEUE_RENDER_COMMAND` or the proxy-update mechanisms.
- Release GPU resources on the render thread when the proxy is destroyed.
- Report accurate bounds — wrong bounds cause the primitive to be culled (vanishes)
  or never culled (wasted work).

## Why this scales where Niagara doesn't

Niagara models each particle within its sim/render graph; millions of persistent
splats mean millions of managed elements plus per-frame CPU↔GPU synchronization —
the bottleneck the MLSLabs README calls out. A scene proxy has *one* engine object
regardless of splat count; the count only affects GPU buffer size and the
sort/raster cost, which stay on the GPU. That is the whole performance argument for
this architecture.
