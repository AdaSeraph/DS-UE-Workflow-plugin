# Toon / 三渲二: the worked reference to generalize from

Toon is the fully worked example because it touches every interception point. Get
this one straight and comic/oil/watercolor become recombinations of its parts.
Three subsystems: the **ramp shading model** (light response), the **Toon-Lumen
GI adaptation** (protecting indirect light), and the **outline** (covered in
`references/custom-mesh-draw-pass.md`). This file is the shading and GI half.

## 1. The ramp shading model (light response)

The defining toon feature is a hard-banded light-to-dark transition instead of a
smooth `NoL` falloff. This is a *lighting response*, so it belongs in a custom
shading model inside the deferred light loop — not in post, which can't see the
per-light term. Build the model with `ue-engine-shader-modification`; the
toon-specific shape is here.

**Base-pass side.** Add `SHADINGMODELID_TOON`, and pack toon controls into the
model's `CustomData` in `DeferredShadingCommon.ush` — typically a **shadow/tone
threshold**, a **band count** or ramp-texture selector, and a **rim strength**.
The material exposes these as pins (or reads them from Custom Primitive Data).

**Lighting side.** In `ShadingModels.ush`, the `switch (GBuffer.ShadingModelID)`
dispatches to your `ToonBxDF`. The core is remapping the diffuse term:

```hlsl
// Smooth lambert -> quantized toon ramp.
float NoL   = saturate(dot(N, L));
float Ramp  = ToonRampTexture.SampleLevel(RampSampler, float2(NoL, 0.5), 0).r; // or step()
float3 Diffuse = GBuffer.DiffuseColor * Ramp;
```

Two ways to shape the ramp:
- **Step / smoothstep bands** — cheap, fully procedural, band count and edge
  softness from `CustomData`. Good default.
- **Ramp-texture lookup** — an artist paints a 1D gradient (warm shadow, cool
  core, etc.); index it by `NoL`. More art control, one texture per look.

**Physically-based toon** (from the "基于物理的卡通渲染管线" approach): don't throw
the BRDF away. Keep the energy-conserving base response and quantize the *result*
— ramp the computed diffuse rather than replacing lambert wholesale. Materials
then still read plausibly under different lights, and metals/roughness don't
break, which matters if toon objects share a world with realistic ones.

**Specular and rim.** Quantize specular to a hard highlight (threshold the spec
term to on/off, or a 2-step ramp) and add a fresnel rim (`pow(1 - NoV, k)`)
gated by `CustomData` rim strength. These small terms are most of what separates
"flat and cheap" from "polished cel."

## 2. Toon-Lumen: keeping GI from going flat (the anti-flat fill)

The trap: quantizing **total** lighting (direct + Lumen indirect) makes the
indirect diffuse band and wash out — shadows read as dead flat gray and the scene
loses depth. Lumen's whole value (smooth, physically-plausible bounce) fights a
naive toon ramp applied on top of it.

The fix (the "Toon Lumen GI" approach) is to **split the light and quantize only
the direct term**:

1. Compute the **direct** lighting against the engine's *real* shadowing —
   Virtual Shadow Maps — and apply the toon ramp to *that* term only. This gives
   the crisp two-tone terminator on directly lit surfaces.
2. Let **Lumen's indirect diffuse** stay smooth and unquantized, used as a
   **fill** that lifts the shadow side without banding it.
3. **Composite** direct-ramped + indirect-smooth. The result has hard toon
   shading in the light and soft, believable bounce in shadow — stylized but not
   flat.

Concretely this is a targeted edit at the direct/indirect seam in deferred
lighting (`RenderLights` output vs `RenderDiffuseIndirectAndAmbientOcclusion`),
which is why it lives in `ue-engine-shader-modification` as a scoped engine patch
rather than a full fork. The payoff is that you keep Lumen, VSM, and RT shadows
working while the *direct* response is stylized. Most shipped anime-styled UE
titles do exactly this bounded patch, not a divergent engine.

Tuning knobs that matter: how much indirect fill to admit (too much and the toon
banding disappears; too little and shadows go flat/dead), and whether ambient
occlusion is applied before or after the ramp (before → AO darkens within a band;
after → AO can push pixels across a band boundary and reintroduce softness).

## 3. Outline, and how the pieces fit

The outline is object-space geometry — see `references/custom-mesh-draw-pass.md`
for the backface pass and per-object width/color. In a complete toon look the
outline pass runs after the base pass and reads the same Custom Primitive Data
the shading model uses, so one set of per-object knobs (tone threshold, band
count, outline width/color) drives the whole character's style.

## 4. Masking: toon characters in a grounded world

Rarely is the whole frame toon. Use CustomDepth/CustomStencil to tag the toon
objects, and gate both the outline pass and any screen-space comic/ink post on
that stencil, so the environment keeps its realistic lighting while characters
get the cel treatment. Decide this early — it shapes the shading model's opt-in
filter and every downstream pass.

## The generalization, made explicit

- **Comic** = this toon stack + a screen-space halftone pass gated on the toon
  shadow term.
- **Oil / watercolor** = mostly *drop* the shading-model work and lean on
  screen-space abstraction, but reuse the **masking** and **temporal-stability**
  lessons wholesale.
- **Sketch** = this outline + tonal hatching driven by the same lit value the
  ramp uses.

Every one of those is "swap which features you keep, reuse the placement logic."
That reuse is the reason to learn toon from the pipeline rather than as a recipe.

## Related

- `ue-engine-shader-modification` — builds the shading model and the GI patch
  (the toon shape above is the "what"; that skill is the "how" and the file map).
- `references/custom-mesh-draw-pass.md` — the outline mechanism.
- `references/style-recipes.md` — the recombination tables for other styles.
