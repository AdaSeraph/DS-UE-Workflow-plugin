---
name: ue-stylized-render-pipeline
description: 'Director skill for any stylized/NPR look built in the render pipeline: decompose the style, route each feature to material, shading model, MeshDrawPass, GI or post. Triggers on NPR, toon/cel, outline, halftone, watercolor, art style. 中文触发：风格化渲染/画风/三渲二/描边/美漫/油画/水彩。'
user-invocable: true
metadata:
  argument-hint: '[stylized look question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-stylized-render-pipeline/SKILL.md
---

> **DSH invocation:** `/ue-stylized-render-pipeline [stylized look question]`

# UE5 stylized (NPR) render pipeline: choosing where to intervene

## Activation / 何时用

- **Mandatory** —— 任何风格化渲染工作的**入口**。先在这里定「在管线哪一层介入」，再去具体 skill 实现
- Trigger —— NPR / 三渲二 / 卡通 / 描边 / 屏幕空间效果 的**方案选择**
- Trigger —— 需要判断某个风格点该用物体空间还是屏幕空间

**不适用**：角色级的脸/描边/ramp 手艺 → `ue-toon-character-shading`。本 skill 决定**在哪介入**，那个决定**怎么画好看**。

方向一旦选定（例如引擎 fork 扩展 Substrate Toon），用 `/architecture-decision` 记成 ADR；后续选型以该 ADR 为准。


## What this is for

This is the **director** skill for non-photorealistic / stylized rendering in
Unreal Engine 5. Its job is not to hand you one shader — it is to answer the
question *"I want my game to look like `<toon / American comic / oil painting /
watercolor / ink wash / …>` — where in the pipeline do I attack, and with which
mechanism?"* and then send you to the skill that implements that mechanism.

The trap most people fall into is treating every style as its own bespoke
problem, or reaching straight for the most invasive tool (forking the engine)
when a post-process pass would have done. The insight this skill is built around
is the opposite: **almost every art style is a small set of visual features, and
each feature has a natural home in the frame.** Learn to decompose a look into
features and place each feature at the right pipeline stage, and "make it look
like an oil painting" stops being mysterious and becomes a routing problem.

Toon / cel shading (三渲二) is the worked example throughout, because it is the
most documented NPR pipeline and it exercises *every* interception point — a
custom shading model, a custom mesh pass for outlines, a GI adaptation, and
optional post. Once you can build toon from the pipeline, the same moves rebuild
comic, oil, watercolor, and anything else. That generalization is the whole point.

## The core idea: stylization is pipeline interception

A frame in UE5's deferred renderer is a fixed sequence of passes (depth →
base pass / G-buffer → lighting → translucency → post-processing). "Stylizing"
means changing *what one of those passes produces* or *inserting a pass of your
own*. There is no single "make it stylized" knob — there is a menu of stages,
each of which can express some looks cheaply and others not at all.

So the skill you actually need is the ability to look at a target style and know
which stage owns each part of it. The rest of this document builds that ability.

## The mental model: decompose → classify → map → implement

Work every stylization request through these four steps. Do not skip to code.

1. **Decompose the look into visual features.** Gather 3–5 reference images and
   name the concrete "tells": the edges (thick black ink? thin colored line? no
   line?), the color treatment (flat quantized bands? posterized palette?
   smooth?), the lighting response (hard terminator? two-tone? soft?), the
   surface/texture (visible brushstrokes? paper grain? halftone dots? clean?),
   and the ambient/GI behavior (does indirect light stay realistic or get
   flattened?). A style is the *sum* of these tells, and they usually live in
   different stages.

2. **Classify each feature as object-space or screen-space.** This is the single
   most important decision and it gets its own section below. Roughly:
   does the feature need to know about geometry, surface normals, material
   identity, or real lighting (→ object-space, done in shading or a mesh pass),
   or is it a filter over the finished image (→ screen-space, done in post)?

3. **Map each feature to a pipeline stage and mechanism** using the intervention
   map below.

4. **Implement, cheapest stage first.** Prototype each feature at the least
   invasive stage that can express it (the escalation ladder below), and only
   climb to a more invasive stage when the cheaper one provably can't do it.

## The pipeline intervention map

These are the stages where stylization actually happens, ordered roughly by
where they sit in the frame. Each row is a place you can change the look and the
mechanism (and sibling skill) that lives there.

| Stage / hook | What you can restyle here | Mechanism → skill |
|---|---|---|
| **Material (Base Pass input)** | Flat/quantized base color, posterized albedo, ramp lookups, per-object tint, emissive-driven "unlit" looks, custom-primitive-data params | Material graph (+ Custom Primitive Data). No code. |
| **Custom shading model (in-lighting)** | How a surface responds to light: toon ramp, banded diffuse, quantized/anisotropic specular, rim light — anything needing the *real* light loop and G-buffer | `ue-engine-shader-modification` |
| **Custom MeshDrawPass (extra geometry pass)** | Backface-extrude outlines, hatching/overlay geometry, per-object ID/mask passes, a second draw of stylized proxies — view-stable, per-object | **This skill** → `references/custom-mesh-draw-pass.md` |
| **Lumen / GI adaptation** | Keeping indirect light smooth while direct light is quantized (the "anti-flat fill"), or flattening GI on purpose | `ue-engine-shader-modification` (`references/toon-reference.md` for the toon case) |
| **CustomDepth / CustomStencil (masking)** | Not a look itself — the mask that says *which objects* get stylized (characters toon, world realistic) | Material + stencil; consumed by later passes |
| **Post-process / SceneViewExtension (screen-space)** | Edge-detect outlines, Kuwahara/oil abstraction, halftone & screentone, watercolor pigment/paper, posterize, color grade, sketch overlays — any *image filter* | `ue-scene-view-extension` |
| **Standalone GPU compute** | Precomputation feeding a post pass (structure tensors for stroke orientation, flow fields, histogram/palette extraction) | `ue-rdg-compute-shaders` |

If you want the full pass-by-pass anatomy of `FDeferredShadingSceneRenderer`
(where CustomDepth, Base Pass, RenderLights, Lumen, Translucency, and
PostProcessing actually sit, so you know *where* to insert or read), see
`references/pipeline-intervention-map.md`.

## The central axis: object-space vs screen-space

Every NPR feature is implemented in one of two worlds, and choosing wrong is the
most common and most expensive mistake in the whole field. Internalize the
tradeoff before you pick a stage.

**Object-space** (custom shading model, custom mesh pass, material) means the
effect is computed *on the geometry*, with access to normals, material identity,
world position, and the real lighting. It is **view-stable and temporally
stable** (no crawling under camera motion or TAA), resolution-independent, and
supports per-object control. The cost: it needs geometry passes and often
engine-source integration, so it is more work and harder to iterate.

**Screen-space** (SceneViewExtension post pass) means the effect is a filter over
the finished 2D image plus the G-buffer. It is **cheap, uniform, and fast to
iterate** — you can prototype an oil-paint look in an afternoon. The cost: it has
**no object identity** unless you feed it a stencil/ID buffer, it produces
**edge artifacts at depth discontinuities**, and it is prone to **temporal
flicker** under TAA (a hatching or halftone pattern that "swims" as the camera
moves is the classic screen-space failure).

The rule of thumb: features that must stay locked to the surface (outlines that
shouldn't shimmer, hatching that should feel painted-on, anything a player will
scrutinize up close) lean **object-space**; broad tonal/color abstraction over
the whole frame (painterly smoothing, pigment washes, color grading) leans
**screen-space**. Many finished styles use both — object-space where stability
matters, screen-space for the cheap wide-area treatment — and gate the
screen-space part per-object with a stencil mask so it doesn't smear the sky.

## The escalation ladder: cheapest → most invasive

For each feature, start at the top and only descend when the current rung
genuinely cannot express it. Every rung down buys capability at a real cost in
build complexity and per-engine-version maintenance, so descending "just in
case" is how projects end up with an unmaintainable engine fork they didn't need.

1. **Post-process material** — a `Post Process Volume` + material. Zero code.
   Good for color grade, posterize, simple edge detect. Try this first for any
   screen-space feature.
2. **SceneViewExtension post pass** (`ue-scene-view-extension`) — when the
   screen-space effect needs multiple passes, the raw G-buffer, compute, or
   temporal history that a single post-process material can't do (Kuwahara,
   multi-pass watercolor, custom SSGI-style work).
3. **Custom MeshDrawPass** (this skill, `references/custom-mesh-draw-pass.md`) —
   when you need a *per-object, view-stable* effect that post can't do cleanly:
   the classic backface-extrude outline, or hatching geometry.
4. **Custom shading model** (`ue-engine-shader-modification`) — when the look is
   *how light hits the surface* and therefore must live inside the lighting loop
   with the real G-buffer (toon ramp, banded diffuse). Needs a source build.
5. **GI adaptation / engine fork** (`ue-engine-shader-modification`) — when the
   stylization must pervade indirect lighting, translucency, AA, and exposure
   (keeping Lumen smooth under a toon direct term; a fully divergent look).
   The most invasive and the last resort.

This ladder mirrors the one in `ue-engine-shader-modification` — the two agree on
purpose. This skill's job is to tell you *which rung a given feature needs*; that
skill's job is to build rungs 4–5.

## Worked example: toon / 三渲二 (the method to generalize)

Toon is worth studying in full because every other style reuses its parts. Run
it through the mental model and four features fall out, each landing on a
different stage:

- **Flat, banded diffuse** (hard light/dark terminator, 2–3 tone bands). This is
  a *lighting response*, so it is object-space and lives in a **custom shading
  model**: replace the diffuse BxDF with a ramp — either a step function or a
  ramp-texture lookup indexed by `NoL`. Physically-based toon keeps the
  energy-conserving base and quantizes the *result* rather than throwing the
  BRDF away, so materials still read correctly. → `ue-engine-shader-modification`,
  and `references/toon-reference.md` for the ramp specifics.
- **Clean outlines.** Two valid homes, and the choice is the object/screen axis
  in miniature. The **backface-extrude mesh pass** (render backfaces, push
  vertices out along the normal by an outline width, shade them the outline
  color) gives view-stable, per-object, art-directable lines — the object-space
  answer, and the reason this skill owns `references/custom-mesh-draw-pass.md`.
  The **post-process depth/normal edge-detect** answer is cheaper and needs no
  geometry, but it is uniform and can shimmer. Pick per your stability needs.
- **Outline width/color as art-directable per-material parameters.** Feeding
  per-object knobs (line thickness, line color, whether this object even gets a
  line) into that custom pass is its own real problem — via Custom Primitive Data
  or a custom material output. It is covered in
  `references/custom-mesh-draw-pass.md` because most tutorials skip it and it is
  where people get stuck.
- **GI that doesn't go flat.** Naively quantizing *total* lighting makes Lumen's
  indirect diffuse band and wash out. The fix is to ramp only the **direct**
  light (against the real Virtual Shadow Map term) and let Lumen's indirect stay
  smooth as a fill, then composite — the "anti-flat fill." This is a targeted GI
  adaptation. → `ue-engine-shader-modification`; the toon case is in
  `references/toon-reference.md`.

That is the entire method: a shading-model change for the light response, a mesh
pass for the outline, a parameter-passing mechanism for art direction, and a GI
adaptation to protect indirect light. **Every other style below is a
recombination of exactly these moves plus one or two screen-space filters.**

## Generalizing to any style

The payoff: once toon is decomposed, other styles are the same skeleton with
different features swapped in. Full per-feature tables (which stage, which
mechanism, which sibling skill, and the gotchas) live in
`references/style-recipes.md`. The shape of each:

- **American comic (美漫).** Toon's banded color and bold outlines, *plus*
  screen-space **halftone / screentone / Ben-Day dots** keyed on the shadow mask
  or luminance (a SceneViewExtension pass), *plus* a tightly limited posterized
  palette. Mostly toon object-space work + one comic-specific post pass.
- **Oil painting (油画).** Almost entirely screen-space: a **Kuwahara / anisotropic
  Kuwahara** abstraction filter for brushstrokes (a SceneViewExtension pass,
  often fed a structure tensor from an `ue-rdg-compute-shaders` pass so strokes
  follow image gradients), plus a canvas/impasto texture and edge-aware
  smoothing. Little to no shading-model work — this is where "reach for post
  first" pays off.
- **Watercolor (水彩).** Screen-space and multi-pass: **pigment edge-darkening**
  (color pools at edges), **paper-grain** multiply + noise-driven UV wobble, and
  **wet-in-wet bleeding** (diffusion). A SceneViewExtension pass with a paper
  texture and noise; heavier bleeding can use an `ue-rdg-compute-shaders`
  diffusion pass. Soft, desaturated, unstable-if-careless — mind temporal
  stability.
- **Sketch / hatching / ink (素描 / 线稿).** Contour lines from an outline pass
  (object- or screen-space), plus tonal **cross-hatching** driven by lighting
  (Tonal Art Maps, or hatching textures blended by the lit value), plus paper.
  Hatching is the poster child for the object/screen tradeoff — screen-space
  hatching swims; TAM-on-geometry stays put.

**The general recipe for a style not listed here:**

1. Collect references; list the visual tells (edges, color, lighting response,
   surface texture, GI behavior, and how temporally stable each must be).
2. Classify each tell object-space vs screen-space (the axis section).
3. For object-space tells, decide whether they need the real light loop
   (→ shading model) or just extra geometry (→ mesh pass) or just the material.
   For screen-space tells, decide post-process material vs full SVE pass, and
   whether they need a compute precomputation.
4. Map each to the mechanism/skill via the intervention map.
5. Prototype cheapest-rung-first; escalate only on a proven wall.
6. Solve masking (which objects) with CustomStencil, and solve temporal
   stability up front for any patterned screen-space feature.

## Cross-cutting concerns (don't discover these late)

- **Masking with CustomDepth / CustomStencil.** Real games rarely stylize the
  whole frame uniformly — characters get the toon look, the environment stays
  grounded, or vice versa. Write a stencil value from the objects you want
  styled and read it in your pass to gate the effect. Decide this early; it
  changes how you author every screen-space pass.
- **Temporal stability under TAA.** Any repeating screen-space pattern (halftone,
  hatching, stipple) will crawl/flicker under camera motion and TAA. Options:
  anchor the pattern in world/object space, run the pass at a stage where TAA
  won't fight it, or accept it and choose a low-contrast pattern. This is the
  number-one reason a screen-space NPR look that "looked great in a screenshot"
  falls apart in motion.
- **Performance & where the cost lands.** An extra mesh pass costs a full draw of
  the affected objects; a heavy SVE filter costs full-screen bandwidth every
  frame; a shading-model change recompiles large parts of the shader cache. Budget
  per feature, and prefer folding multiple screen-space features into one pass.
- **Version-locking.** Shading-model and mesh-pass work touches engine-version-
  sensitive code; keep it as a patch against a named engine version (see the
  sibling skills). A drop-in for 5.3 will not cleanly apply to 5.5.

## Verification Checklist

- [ ] 走过了「分解 → 归类 → 映射 → 实现」四步（正文 §mental model），不是直接跳到实现
- [ ] 每个风格点在**物体空间 / 屏幕空间**轴上有明确归位（正文 §central axis）
- [ ] 升级阶梯逐级论证：材质 → 后处理 → SVE → RDG → 改引擎，**每升一级说明了下级为何不够**（<STUDIO>/STUDIO.md 硬性要求）
- [ ] 描边方案的选择理由写明（背面外扩 vs 屏幕空间边缘检测各有适用面）
- [ ] 与 Lumen 的冲突已规划 —— **没有天真地量化「总光照」**（会把 Lumen 的间接光压平）
- [ ] 与 Style Bible 的验收点对齐（`game-designer` 产出）
- [ ] 改引擎的部分有 ADR 记录，Lumen / VSM / 光追阴影兼容性已验证


## Reference files

- `references/pipeline-intervention-map.md` — the pass-by-pass anatomy of the UE5
  deferred frame (CustomDepth, Base Pass/G-buffer, RenderLights, Lumen,
  Translucency, PostProcessing) and exactly where each stylization hooks in.
  Read it when you need to locate a stage in source or decide *where* to inject.
- `references/custom-mesh-draw-pass.md` — **the mechanism this skill owns**:
  adding a custom `FMeshPassProcessor` / mesh draw pass, the backface-extrude
  outline pass, and passing per-material parameters (outline width/color) into
  the pass via Custom Primitive Data or a custom material output. Read for any
  object-space outline or per-object extra pass.
- `references/style-recipes.md` — per-style feature-decomposition tables for
  toon, American comic, oil, watercolor, sketch/hatching, and a fill-in template
  for new styles. Read when you have a target style and need the routing.
- `references/toon-reference.md` — the worked toon case in depth: the ramp
  shading model, the Toon-Lumen anti-flat-fill GI adaptation, and how the outline
  and shading pieces fit together. Read for the reference implementation you
  generalize from.

## Related skills (the mechanisms this skill routes to)

- **`ue-scene-view-extension`** — build any screen-space pass (edge-detect
  outline, Kuwahara/oil, halftone/comic, watercolor, posterize, color grade).
  Most oil/watercolor/comic work lands here.
- **`ue-engine-shader-modification`** — build custom shading models (toon ramp,
  banded diffuse), G-buffer repacking, and the GI/Lumen adaptations. Where the
  "how light hits the surface" features live.
- **`ue-rdg-compute-shaders`** — standalone GPU compute feeding a post pass
  (structure tensors for stroke orientation, flow fields, palette/histogram
  extraction, diffusion for watercolor bleeding).
