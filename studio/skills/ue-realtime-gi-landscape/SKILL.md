---
name: ue-realtime-gi-landscape
description: Real-time GI techniques and where Lumen sits among them — for choosing a GI strategy. Triggers on global illumination, Lumen, ReSTIR, Radiance Cascades, DDGI, probes, VXGI, SSGI, bake vs dynamic, denoiser. 中文触发：全局光照/GI 选型/光照探针/烘焙还是实时。
user-invocable: true
metadata:
  argument-hint: '[GI strategy question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-realtime-gi-landscape/SKILL.md
---

> **DSH invocation:** `/ue-realtime-gi-landscape [GI strategy question]`

# Real-time GI: the family tree and where to place your bet

## Activation / 何时用

- Trigger —— 需要理解实时全局光照的技术版图：ReSTIR、Radiance Cascades、与 Lumen 的关系
- Trigger —— 为风格化项目选 GI 方案

**不适用**：具体实现 → `ue-rdg-compute-shaders` / `ue-engine-shader-modification`。本 skill 是**选型与原理**。注意 5.8 新增 **Lumen Lite**（Irradiance Fields + Probe Occlusion，约 2× 快于 Lumen High）—— 选型时这是新增选项。


## What this is for

GI technique names proliferate faster than the ideas behind them. There are only
about six real families, each defined by **one tradeoff**. This skill is for
choosing a strategy and understanding what Lumen is and isn't — not for tuning
`r.Lumen.*` (that is per-project profiling work).

## The family tree

| Family | Core idea | Buys you | Costs you |
|---|---|---|---|
| **Baked lightmaps** | Precompute irradiance to texture | Zero runtime cost, highest quality | Fully static geometry *and* lights |
| **Probes / irradiance volumes** | Sample irradiance at grid points, interpolate | Dynamic objects receive GI | Coarse; leaks through thin walls |
| **PRT / SH** | Precompute *transfer*, not radiance | Lighting can change at runtime | Geometry must stay static |
| **Screen-space (SSGI/SSAO)** | Reuse the depth+colour buffer | Fully dynamic, cheap | Only what's on screen; edge darkening, view-dependent popping |
| **Voxel (VCT/VXGI)** | Voxelize scene, cone-trace | Whole scene, dynamic | Heavy memory; light leaking; voxel aliasing |
| **Probe + ray (DDGI/RTXGI)** | Trace rays to update probes over time | Good quality, bounded cost | Needs RT hardware or a fast SW tracer; probe placement |
| **Path tracing** | Ground truth | Correct | Noise → needs a denoiser → needs many samples |

**Lumen is a hybrid** of the last three: screen traces first, then a mesh-SDF or
hardware-ray fallback, feeding a probe/radiance-cache structure. Understanding
this explains its artifacts — screen-space fallback popping at frame edges, SDF
representation error on thin geometry, and probe-scale light leaks.

## The two current directions

### ReSTIR — reuse samples instead of casting more

**Already in production** (Cyberpunk 2077).

- **RIS (Resampled Importance Sampling):** reweight a set of candidate samples so
  a cheap sampling distribution behaves like an expensive one — better samples
  without more samples.
- **Reservoir spatiotemporal reuse:** each pixel keeps a small "reservoir" of
  chosen samples and borrows from **neighbouring pixels (spatial)** and the
  **previous frame (temporal)**, with statistically correct reweighting.
- **Cross-domain reuse:** a path computed for one integration context can be
  carried into another with proper weighting.

Result: scenes with **millions of emissive surfaces** resolve cleanly where naive
path tracing is pure noise.

**Bet assessment:** this is the mainstream direction for hardware-RT lighting.
If you are committing to ray-traced lighting long-term, ReSTIR is what the
quality ceiling looks like.

### Radiance Cascades — deterministic, no denoiser

Built on the **penumbra condition** — two requirements that move in opposite
directions:

- **Angular:** the farther a probe is from a light, the *smaller* the angle
  between rays must be to catch small objects → `Δω < w / D`
- **Spatial:** the farther from the object, the *larger* probe spacing can be
  → `Δp ⪅ D`

Since required angular resolution falls as required spatial resolution rises,
you can build **cascades**: each level halves probe count per axis (4× fewer
probes overall) while increasing angular resolution. Stored in 2D textures.

Reconstruction is top-down merging: interval merging (near intervals occlude far
ones via alpha), cone merging (many high-cascade intervals → one low-cascade
interval), then **bilinear spatial interpolation** — nearest-probe lookup
produces grid artifacts and must be avoided.

**Properties:** fully deterministic, **no noise, therefore no denoiser**; smooth
penumbrae; scalable via cascade count. **Weaknesses:** poor at very sharp
shadows; ringing at cascade transitions (mitigated with bilinear + parallax fixes).

## Why this matters specifically for a stylized project

**Denoisers are the enemy of hard-edged art styles.** Every stochastic GI method
(path tracing, most RT-based Lumen configurations, ReSTIR) produces noise that
must be denoised, and denoisers are low-pass filters. They will soften exactly
the crisp shadow terminators and flat colour bands a cel-shaded look depends on,
and they smear thin outlines temporally.

This is a real argument for a **deterministic** GI approach on stylized projects:

- Radiance Cascades produces no noise at all.
- Baked lightmaps + probes produce no noise.
- Flat authored ambient per toon profile produces no noise and costs nothing.

**Decide the indirect-lighting policy before tuning any ramps.** A toon character
lit by noisy, desaturating bounce is a different tuning target than one lit by a
flat authored ambient — and the ramp values you pick will not transfer between them.
See `ue-toon-character-shading`.

## Practical decision guide

1. **Static environment, dynamic characters?** Bake. Nothing beats a lightmap on
   cost or quality, and probes handle the characters.
2. **Dynamic time of day?** You need runtime GI. Then ask whether you need it on
   characters at all — often the answer is no, and that removes the toon conflict.
3. **Stylized look with hard bands?** Bias strongly toward deterministic methods
   and against anything requiring a denoiser.
4. **Committed to hardware RT?** ReSTIR is the ceiling; plan for the denoiser and
   the art-direction consequences.

## Verification Checklist

- [ ] 选型结论写明了**为什么不用现成的 Lumen / Lumen Lite** —— 自建 GI 的门槛极高
- [ ] 若为风格化考虑：确认了 GI 方案与 toon/NPR 管线的相互影响（正文 §Why this matters specifically for a stylized project）
- [ ] ReSTIR 路线：清楚它依赖降噪器，且降噪与风格化可能冲突
- [ ] Radiance Cascades 路线：清楚其角度/空间分辨率权衡
- [ ] 5.8 的 Lumen Lite 已纳入对比（该版本新增的中档 GI 层级）
- [ ] 有目标平台的性能预算，不是纯理论选型


## Sources

- A Gentle Introduction to ReSTIR — https://intro-to-restir.cwyman.org/
- Fundamentals of Radiance Cascades — https://m4xc.dev/articles/fundamental-rc/
- DDGI — https://blog.traverseresearch.nl/dynamic-diffuse-global-illumination-b56dc0525a0a
- Scalable Ambient Obscurance — https://research.nvidia.com/publication/scalable-ambient-obscurance
