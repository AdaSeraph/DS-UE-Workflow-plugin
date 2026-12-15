---
name: ue-megalights
description: MegaLights many-light rendering (stochastic sampling + denoise). Triggers on MegaLights, r.MegaLights.*, many shadow-casting lights, light complexity, adding lights tanks framerate, MegaLights vs Lumen vs shadow maps. 中文触发：多光源/大量灯光/灯光性能/光源太多掉帧。
user-invocable: true
metadata:
  version: 1.0.0
  verified: 2026-08-09 — cvar surface and module layout read from UE 5.8.1 engine source, Engine/Source/Runtime/Renderer/Private/MegaLights/
  argument-hint: '[MegaLights question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-megalights/SKILL.md
---

> **DSH invocation:** `/ue-megalights [MegaLights question]`

# Megalights — 多光源渲染 / the many-light path

传统延迟渲染里，**每个投影光源的成本随光源数量线性增长**（每盏都要一遍阴影渲染 +
一遍着色）。几十盏就到顶了。

Megalights 换了个模型：**随机采样 + 降噪**。每像素只对少数几盏光求值，
再用时空降噪补回来。结果是成本大致**由预算决定而非由光源数量决定**——
数百到数千盏投影光源变得可行。

UE 5.8 把它标为 **production-ready**（5.5 引入，5.8 完成降噪与性能收尾，目标 60fps）。

Classic deferred pays per shadow-casting light. Megalights samples a few lights per
pixel stochastically and denoises, so cost tracks a **budget** rather than the light
count. Shipped production-ready in 5.8.

## Activation / 何时用

- Trigger —— 场景光源数量成为帧率瓶颈，尤其**投影**光源
- Trigger —— 想做「每盏灯都能投影」的场景（霓虹街道、烛光大厅、大量点光的室内）
- Trigger —— 需要判断该用 Megalights / Lumen / 传统阴影贴图
- Trigger —— 出现 Megalights 特有的噪点、拖影、漏光

**不适用**：全局光照方案选择 → `ue-realtime-gi-landscape`（Megalights 管**直接光**，
不是 GI 替代品）；阴影贴图本身的机制 → `ue-virtual-shadow-maps`；
风格化渲染的介入点 → `ue-stylized-render-pipeline`。

**先确认瓶颈真的在光源**：用 profiler 确认，不要因为"听说很快"就开。

---

## 心智模型 The mental model

三个阶段，对应源码里的文件（`Source/Runtime/Renderer/Private/MegaLights/`）：

| 阶段 | 做什么 | 源文件 |
|---|---|---|
| **Sampling** | 每像素随机挑少量光源，按重要性加权 | `MegaLightsSampling.cpp` |
| **Tracing** | 对选中的光源求可见性（屏幕空间 / 世界空间 / 光追） | `MegaLightsRayTracing.cpp` |
| **Denoise + Resolve** | 时空降噪，把稀疏采样补成完整光照 | `MegaLightsDenoising.cpp` / `MegaLightsResolve.cpp` |

**关键推论：Megalights 的画质问题基本都是采样/降噪问题，不是"光照算错了"。**
噪点 → 采样数不够；拖影/糊 → 降噪时域权重过重；漏光 → 追踪方式选错。
按这三段去定位，比乱调总开关有效。

---

## 开关与关键 cvar

> 以下 cvar 名**逐条来自 5.8.1 源码**（`MegaLights/` 目录 grep），不是文档抄的。

**项目级启用**：`r.MegaLights.EnableForProject`（`MegaLights.cpp:27`）。
另有 `r.MegaLights.Allowed` 作为运行时总闸。

按用途分组的主要旋钮：

- **阴影方式**：`r.MegaLights.DefaultShadowMethod`（源码默认 `0`，
  `MegaLights.cpp:372-375`）。逐光源也可覆盖——**这是画质/性能的主要杠杆**。
- **追踪方式**：`r.MegaLights.WorldSpaceTraces`、`r.MegaLights.DistantScreenTraces`
  （+ `.Length` / `.DepthThreshold`）。屏幕空间便宜但会漏屏幕外遮挡；
  世界空间准但贵。
- **降噪**：`r.MegaLights.Denoiser`。噪点与拖影的权衡在这里。
- **方向光**：`r.MegaLights.DirectionalLights`、
  `r.MegaLights.Directional.LightSampleFraction`、`.MinSampleClampingWeight`。
- **体积光**：`r.MegaLights.Volume.*`（`NumSamplesPerVoxel`、`GridPixelSize`、
  `GridSizeZ`、`GuideByHistory`、`HZBOcclusionTest`、`Unified` 等）。
- **异步计算**：`r.MegaLights.AsyncCompute.GenerateSamples` /
  `.Volume` —— 与其他 GPU 工作重叠，通常是免费收益。
- **降采样**：`r.MegaLights.DownsampleMode`、`r.MegaLights.Volume.DownsampleMode`。

---

## 诊断：先看可视化，再调参数

5.8 的可视化工具很完整，**遇到问题先开它们**：

- `r.MegaLights.Visualize.LightComplexity` —— 每像素采样成本热力图。
  配套 `.MaxLightSamplingCost`、`.MaxLightsToDisplay`、`.Freeze`、`.Dump`。
  **这是找"哪盏灯在烧钱"的主力工具。**
- `r.MegaLights.Visualize.ShadowCasterQuality` —— 阴影投射者质量，
  `.MissingProxyDistanceThreshold` / `.PoorQualityDistanceThreshold` 划分档位。
  用来找**缺代理几何**导致阴影错误的物体。
- `r.MegaLights.Visualize.TileClassification` —— 分块分类结果。
- `r.MegaLights.VisualizeRays`（`.Heatmap.Min/Max`、`.MinIterations`）—— 追踪迭代次数。
- `r.MegaLights.Debug.*` —— 单光源调试（`.LightId`、`.CursorX/Y`、`.TraceStats`、
  `.VisualizeLight`、`.VisualizeTraces`、`.VolumeSliceIndex`）。

**方法**：LightComplexity 找热点 → Debug.LightId 锁定那盏 → VisualizeTraces 看它的追踪行为
→ 才动 ShadowMethod / 追踪 cvar。反过来（先调参数）基本是浪费时间。

---

## 与风格化项目的关系

项目走**风格化（三渲二）方向**、尤其是自定义了 ShadingModel 时（见项目的渲染方向 ADR），
两条注意：

1. **Megalights 与自定义 ShadingModel 的兼容性必须实测。** 它改变了直接光的求值路径，
   自定义 BRDF 未必被正确调用。这属于 `ue-engine-shader-modification` 里
   「Lumen / VSM / 光追阴影兼容性验证」的同类项——**把 Megalights 加进那份验证清单**。
2. **卡通渲染常需要"可控的光"而非"很多光"。** 上千盏灯与风格化的硬边光照分级
   往往目标相反。引入前先确认风格上真的需要，别为了技术而技术。

---

## Verification Checklist

- [ ] 已用 profiler 确认瓶颈**确实是投影光源数量**，不是着色复杂度或 draw call
- [ ] 项目级开关 `r.MegaLights.EnableForProject` 与运行时 `r.MegaLights.Allowed` 状态明确
- [ ] 出问题时**先跑可视化**（LightComplexity → Debug.LightId → VisualizeTraces），再调参数
- [ ] 噪点 / 拖影 / 漏光 已按「采样 / 降噪 / 追踪」三段定位，不是盲调总开关
- [ ] 世界空间与屏幕空间追踪的选择有理由（屏幕空间会漏屏幕外遮挡）
- [ ] `AsyncCompute.*` 已评估（通常是低风险收益）
- [ ] **与项目自定义 ShadingModel（若有）的兼容性已实测**，并记入引擎改动的验证清单
- [ ] 有 before/after 实测帧时间，不是「感觉更快」
- [ ] 用到的 cvar 已对 `<ENGINE>` 5.8 源码确认存在（cvar 名跨版本会变）

## Related skills

- `ue-realtime-gi-landscape` — GI 方案版图；Megalights 管直接光，与 GI 正交
- `ue-virtual-shadow-maps` — VSM 机制与性能；与 Megalights 的阴影方式选择相关
- `ue-stylized-render-pipeline` — 风格化介入点；引入 Megalights 前的风格判断
- `ue-engine-shader-modification` — 自定义 ShadingModel 的兼容性验证清单
- `ue-gpu-driven-rendering` — 若瓶颈其实在 draw 提交而非光源
