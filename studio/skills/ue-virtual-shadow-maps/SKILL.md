---
name: ue-virtual-shadow-maps
description: How Virtual Shadow Maps work and how to diagnose them. Triggers on VSM, r.Shadow.Virtual.*, page pool, clipmap, cache invalidation, slow shadows when the sun rotates, page pool overflow, shadow flicker, VSM vs CSM. 中文触发：虚拟阴影贴图/阴影缓存失效/阴影性能/阴影闪烁。
user-invocable: true
metadata:
  argument-hint: '[VSM question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-virtual-shadow-maps/SKILL.md
---

> **DSH invocation:** `/ue-virtual-shadow-maps [VSM question]`

# Virtual Shadow Maps: the mental model and the failure modes

## Activation / 何时用

- Trigger —— VSM 相关的性能问题：页失效、动态几何导致的重建、方向光旋转掉帧
- Trigger —— 需要理解 clipmap 而非 cascade 的阴影结构
- Trigger —— 自定义渲染/风格化改动后阴影异常

**不适用**：阴影的美术表现调整 → `ue-toon-character-shading` / `ue-stylized-render-pipeline`。本 skill 是**性能与机制**。


## What this is for

VSM performance is *not* mysterious once you know it is a **sparse virtual
texture with a cache**. Almost every VSM performance complaint reduces to "you
invalidated the cache." This skill gives you the algorithm, then the specific
things that invalidate it.

## The algorithm

VSM renders a very high virtual resolution shadow map but only allocates
physical memory for the pages actually sampled this frame.

1. **Depth analysis** — take screen depth samples, transform to world space,
   project through the light's view-projection to get *virtual* texel coordinates.
   This marks which virtual pages are actually needed.
2. **Page table lookup** — is that virtual page currently backed by physical
   memory? If not, request an allocation.
3. **Allocation** — CPU allocates/frees based on GPU readback; GPU clears dirty pages.
4. **Screen bounds** — compute which regions need rendering, from the dirty pages
   in each clipmap's viewport.
5. **Culling** — cull scene geometry against those bounds, per clipmap, via AABB projection.
6. **Rasterize** into physical memory.

### Page geometry (verified, UE 5.8.1)

From `Engine/Shaders/Shared/VirtualShadowMapDefinitions.h`:

```
VSM_LOG2_PAGE_SIZE  = 7      →  VSM_PAGE_SIZE = 128     (128×128 texel pages)
VSM_LEVEL0_DIM_PAGES_XY      →  VSM_VIRTUAL_MAX_RESOLUTION_XY = LEVEL0_DIM_PAGES_XY * 128
VSM_PAGE_TABLE_TEX2D_SIZE_Y  =  LEVEL0_DIM_PAGES_XY + LEVEL0_DIM_PAGES_XY / 2   (mip chain)
```

A page-table entry encodes physical page X/Y, which memory pool holds it,
residency, valid/dirty state, and a **frame marker** used for incremental
eviction across frames.

### Clipmaps, not cascades

Directional lights use **clipmaps** — concentric rings around the camera where
**each ring covers 2× the area of the previous**. Two matrices are maintained:

- **Sample matrix**, origin pinned at world (0,0,0) → gives *stable* virtual
  addressing, so a page keeps its identity as the camera moves.
- **Render matrix**, origin at the camera → moves each frame, enabling
  incremental update.

Because addressing is stable, camera motion only invalidates **border pages** —
data streams in and out at the edges instead of the whole map rebuilding. This is
why VSM can afford 10–20 clipmap levels where classic CSM runs 3–4 cascades:
**clipmaps containing no geometry cost essentially nothing.**

Relevant cvars: `r.Shadow.Virtual.Clipmap.FirstLevel`, `.LastLevel`,
`.FirstCoarseLevel`, `.LastCoarseLevel`, `.ZRangeScale`,
`.MinCameraViewportWidth`, `.CullDynamicTightly`.

## The two things that destroy your frame

### 1. Directional light rotation → total invalidation

Rotating the sun changes the **sample matrix itself**, so *every page invalidates
at once*. There is no incremental path. This is the root cause of "my day/night
cycle tanks the framerate."

Mitigations, in order of preference:

- **Rotate in discrete steps, not continuously.** A sun that updates every N
  frames amortizes the rebuild; a sun that moves every frame never caches.
- **Lower the virtual resolution** during rotation (drop to 8K or 4K). This is
  the documented Fortnite approach.
- Lean on Nanite/meshlet culling so the forced re-render is cheaper.
- `r.Shadow.Virtual.Cache.ForceInvalidateDirectional` exists to *force* this —
  useful for measuring the worst case deliberately.

### 2. Dynamic and deforming geometry → page dirtying

Moving objects mark overlapping pages dirty. Two strategies:

- Render dynamics into the static clipmap and accept the dirtying, or
- Maintain **separate dynamic clipmaps** updated every frame.

Deforming meshes are the expensive case, controlled by
`r.Shadow.Virtual.Cache.DeformableMeshesInvalidate`. **World Position Offset is
the classic trap**: foliage with WPO invalidates its pages continuously. UE 5.8
provides `r.Shadow.Virtual.Clipmap.WPODisableDistance` (plus `.LodBias` and
`.InvalidateOnScaleChange`) precisely to stop distant WPO from thrashing the cache.

## Diagnosing

Useful verified cvars (UE 5.8.1, `Runtime/Renderer/Private/VirtualShadowMaps/`):

| Concern | Cvar |
|---|---|
| Master toggle | `r.Shadow.Virtual.Cache` |
| Stats | `r.Shadow.Virtual.AccumulateStats`, `r.Shadow.Virtual.DumpLightNaniteStats` |
| Pool overflow warnings | `r.Shadow.Virtual.AllowScreenOverflowMessages` |
| Pool allocation strategy | `r.Shadow.Virtual.AllocatePagePoolAsReservedResource`, `r.Shadow.Virtual.Cache.AllocateViaLRU` |
| Cache aging | `r.Shadow.Virtual.Cache.MaxPageAgeSinceLastRequest`, `.MaxLightAgeSinceLastRequest`, `.FramesStaticThreshold` |
| Invalidation cost control | `r.Shadow.Virtual.DeferredInvalidationBudget`, `.Cache.InvalidateUseHZB`, `.Cache.CPUCullInvalidationsOutsideLightRadius` |
| Dynamic resolution | `r.Shadow.Virtual.DynamicRes.LoadBudget`, `.MaxPagePoolLoadFactor`, `.MaxComputeResolutionLodBiasDirectional`, `.MaxComputeResolutionLodBiasLocal` |
| Coarse page thresholds | `r.Shadow.Virtual.CoarsePagePixelThresholdStatic`, `...Dynamic`, `...DynamicNanite` |
| Isolate a cause | `.Cache.DebugSkipDynamicPageInvalidation`, `.Cache.DebugSkipRevealedPrimitivesInvalidation`, `.DebugSkipMergePhysical` |

**Method:** if you suspect the cache, use the `DebugSkip*` cvars to disable one
invalidation source at a time and watch the cost move. That isolates *which*
invalidation is expensive far faster than guessing.

## Filtering at page borders

Hardware PCF assumes neighbouring texels exist, which is false at page
boundaries. The three known solutions are: add a 1-texel border per page, mix
software filtering only at boundaries, or drop hardware filtering entirely.
Relevant when authoring custom shadow sampling — including stylized shadows,
where you may want a *hard* boundary anyway and can sidestep the issue.

## Budgeting

VSM supports limiting per-frame shadow work: during depth analysis, mark both the
finest-mip pages *and* their coarse-mip counterparts, so a coarse level can serve
as fallback while finer levels resolve over several frames. This trades **shadow
pop-in for a stable frame time** — usually the right trade in an action game.

## When VSM is the wrong tool

VSM assumes caching pays off. If your scene has a continuously rotating key light,
mostly dynamic geometry, and a short view distance, classic CSM can win. Measure
with `r.Shadow.Virtual.Cache 0` to see what you're actually getting from the cache.

## Verification Checklist

- [ ] 已用 `r.Shadow.Virtual.ShowStats` 或正文 §Diagnosing 的手段定位到**具体的失效来源**
- [ ] 方向光**没有每帧连续旋转** —— 连续旋转导致全量页失效，是 VSM 最大的帧率杀手
- [ ] 需要动态日照时：改为离散步进更新，或旋转期间降低虚拟分辨率
- [ ] 大面积形变几何（布料、植被风动）的页脏化成本已评估
- [ ] 风格化/自定义 pass 与 VSM 的兼容性已验证（`ue-engine-shader-modification` 的硬性要求之一）
- [ ] 页几何参数已对 `<ENGINE>` 5.8 源码核实（正文标注 verified, UE 5.8.1）


## Sources

- Sparse Virtual Shadow Maps (StratusGFX) — https://ktstephano.github.io/rendering/stratusgfx/svsm
- UE 5.8 source: `Engine/Shaders/Shared/VirtualShadowMapDefinitions.h`,
  `Engine/Source/Runtime/Renderer/Private/VirtualShadowMaps/`
