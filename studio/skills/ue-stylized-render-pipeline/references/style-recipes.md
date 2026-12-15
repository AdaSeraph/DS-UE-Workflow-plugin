# Style recipes: feature decomposition per art style

Each style below is broken into its visual features, and each feature is routed
to a pipeline stage, a mechanism, and the sibling skill that builds it. Read the
SKILL.md mental model first — these tables *are* step 3 (map) of that model,
worked out for common styles. Columns: **Feature** · **Space** (object/screen) ·
**Stage / mechanism** · **Skill**.

A style is a *combination*; you rarely need every row, and you can ship a
convincing look with two or three. Prototype cheapest-rung-first (SKILL.md
ladder) and add features until it reads right.

## Toon / cel / 三渲二

| Feature | Space | Stage / mechanism | Skill |
|---|---|---|---|
| Banded 2–3 tone diffuse | object | Custom shading model: ramp `NoL` (step or ramp-texture) | `ue-engine-shader-modification` |
| Quantized specular / hard highlight | object | Custom BxDF specular threshold | `ue-engine-shader-modification` |
| Rim / fresnel light | object | Custom BxDF rim term (or material fresnel) | shading model / material |
| Clean outline | object *or* screen | Backface mesh pass (stable) *or* depth/normal edge detect (cheap) | this skill / `ue-scene-view-extension` |
| Per-object outline width & color | object | Custom Primitive Data → outline pass | this skill |
| GI stays non-flat | object | Ramp direct vs VSM, keep Lumen indirect smooth, composite | `ue-engine-shader-modification` |

Full detail in `references/toon-reference.md`. Toon is the base the next three
build on.

## American comic / 美漫

Comic = toon's flat color and bold lines, plus print-reproduction artifacts.

| Feature | Space | Stage / mechanism | Skill |
|---|---|---|---|
| Flat, tightly limited palette | object/screen | Posterize albedo (material) or posterize in post | material / `ue-scene-view-extension` |
| Bold black ink outline | object/screen | Thick backface pass, or heavier post edge detect | this skill / `ue-scene-view-extension` |
| Halftone / Ben-Day dots in shadow | screen | SVE post pass: dot pattern keyed on shadow mask / luminance | `ue-scene-view-extension` |
| Screentone in midtones | screen | SVE post pass, pattern by tonal band | `ue-scene-view-extension` |
| Cross-hatching (optional) | object/screen | Hatching texture blended by lit value (TAM on geometry to avoid swim) | `ue-scene-view-extension` / mesh |

Key gotcha: the halftone pattern is the classic temporal offender — anchor it or
it crawls. Consider driving dot density from the toon shadow mask (CustomStencil
or the shading model's shadow term) so dots appear only where the artist expects.

## Oil painting / 油画

Almost entirely screen-space abstraction — the payoff case for "reach for post
before you fork the engine."

| Feature | Space | Stage / mechanism | Skill |
|---|---|---|---|
| Brushstroke abstraction | screen | **Kuwahara / anisotropic Kuwahara** filter as SVE post pass | `ue-scene-view-extension` |
| Strokes follow image structure | screen | Structure tensor precompute feeding the Kuwahara orientation | `ue-rdg-compute-shaders` |
| Reduced detail / painterly edges | screen | Edge-aware smoothing in the same/adjacent pass | `ue-scene-view-extension` |
| Canvas / impasto texture | screen | Overlay a canvas normal/bump; relight or multiply in post | `ue-scene-view-extension` |
| Palette abstraction | screen | Color quantization / posterize | material / `ue-scene-view-extension` |

Little to no shading-model work. The anisotropic Kuwahara is the heart of the
look; feeding it a structure tensor (eigenvector of the smoothed gradient) makes
strokes follow contours instead of forming blobby circles.

## Watercolor / 水彩

Screen-space and multi-pass; the softest and least temporally forgiving.

| Feature | Space | Stage / mechanism | Skill |
|---|---|---|---|
| Pigment edge-darkening (color pools at edges) | screen | SVE post: darken toward luminance/gradient edges | `ue-scene-view-extension` |
| Paper grain | screen | Multiply a paper texture; add tooth to lights/darks | `ue-scene-view-extension` |
| Turbulence / edge wobble | screen | Noise-driven UV distortion (Perlin/flow) | `ue-scene-view-extension` |
| Wet-in-wet bleeding | screen | Diffusion / blur, optionally a real diffusion sim | `ue-scene-view-extension` / `ue-rdg-compute-shaders` |
| Desaturated, soft tone | screen | Color grade / desaturate | material / `ue-scene-view-extension` |

Gotchas: keep the paper texture anchored (screen-locked paper "swims"); the edge
wobble and bleeding must be tuned gently or the frame boils in motion. This is a
style where you seriously weigh whether motion is acceptable at all.

## Sketch / hatching / ink / 素描 / 线稿

| Feature | Space | Stage / mechanism | Skill |
|---|---|---|---|
| Contour / silhouette lines | object/screen | Backface outline pass, or post edge detect | this skill / `ue-scene-view-extension` |
| Tonal cross-hatching | object | **Tonal Art Maps** on geometry, blended by lit value (stable) | mesh / material |
| Tonal hatching (cheap) | screen | Hatching texture in post, blended by luminance | `ue-scene-view-extension` |
| Paper / pencil-tooth grain | screen | Paper texture multiply | `ue-scene-view-extension` |

Hatching is the textbook object-vs-screen decision: screen-space hatching is easy
but swims under motion; TAMs on geometry stay locked to the surface and read as
truly drawn-on, at the cost of authoring the maps and UVs.

## Template for a style not listed

Fill this in for any new target (pastel, cel-noir, gouache, blueprint/技术图,
pixel-diorama, etc.):

| Feature (from your references) | Space (object/screen?) | Needs real light loop? | Stage / mechanism | Skill |
|---|---|---|---|---|
| edges: … |  |  |  |  |
| color treatment: … |  |  |  |  |
| lighting response: … |  |  |  |  |
| surface/texture: … |  |  |  |  |
| GI/ambient behavior: … |  |  |  |  |
| temporal stability need: … |  |  |  |  |

Then: prototype cheapest rung first, mask per-object with CustomStencil, and
solve temporal stability for any repeating screen-space pattern before you polish.
