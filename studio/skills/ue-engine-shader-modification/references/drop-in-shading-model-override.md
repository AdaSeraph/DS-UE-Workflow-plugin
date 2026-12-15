# Approach A: drop-in `.ush` shading-model hijack

The cheapest way to add custom lighting: replace one engine shader file and
repurpose an existing shading model. No source build, no C++, ships as a single
file — at the cost of sacrificing the model you hijack. Grounded in the
`UnrealEngineRetroreflections` "Drop In" option.

## How it works

The engine's per-pixel lighting dispatches on shading model in
`Engine/Shaders/Private/ShadingModels.ush`:

```hlsl
FDirectLighting IntegrateBxDF(FGBufferData GBuffer, half3 N, half3 V, half3 L, ...)
{
    switch (GBuffer.ShadingModelID)
    {
        case SHADINGMODELID_DEFAULT_LIT:   return DefaultLitBxDF(...);
        case SHADINGMODELID_CLEAR_COAT:    return ClearCoatBxDF(GBuffer, N, V, L, Falloff, NoL, AreaLight, Shadow);
        // ...
    }
}
```

You keep the dispatch, but **rewrite the body of the chosen model's BxDF** and
**read your parameters from that model's G-buffer custom-data channels**. Each
shading model gets a few `GBuffer.CustomData` slots; the ones Clear Coat uses are
where its "Clear Coat" and "Clear Coat Roughness" material pins land.

## The Retroreflection example

`ClearCoatBxDF` is replaced with a retroreflection BRDF that reinterprets the
Clear Coat inputs:

```hlsl
FDirectLighting ClearCoatBxDF(FGBufferData GBuffer, half3 N, half3 V, half3 L, float Falloff, float NoL, ...)
{
    const float ClearCoat          = GBuffer.CustomData.x;              // repurposed: retroreflection MASK
    const float ClearCoatRoughness = max(GBuffer.CustomData.y, 0.02f);  // repurposed: depth / intensity
    // ... compute retroreflective specular toward the viewer instead of a coat lobe ...
    float3 RetroreflectionColor = lerp(GBuffer.DiffuseColor, SpecColorMult, ClearCoatRoughness);
    Lighting.Specular = lerp(DefaultSpecular, RetroRectSpecular, ClearCoat);   // mask blends retro vs normal
    return Lighting;
}
```

## Material setup (what the artist does)

- Set the material's **Shading Model = Clear Coat**.
- The **Clear Coat** pin now carries the retroreflection **mask** (black = normal
  reflection, white = fully retroreflective — lets you mask parts of the surface).
- The **Clear Coat Roughness** pin now carries **depth / falloff intensity**.

No new pins appear — you are overloading the meaning of existing ones, so the
convention only lives in your head and your docs. Document it clearly next to the
material.

## Installation

1. Locate the stock file: `<Engine>/Engine/Shaders/Private/ShadingModels.ush`.
2. **Back it up** — copy it aside. On a binary engine this backup is your only
   way to undo.
3. Drop the modified `ShadingModels.ush` in its place and launch. Expect a shader
   recompile on first start.

## When to use it, and its hard limits

Use it for a **self-contained effect you want to ship as one file on a binary
engine**, where sacrificing the hijacked model is acceptable. Its ceiling:

- **You lose the hijacked shading model** (here, real Clear Coat) project-wide.
- **You are capped at that model's existing `CustomData` channels** — you can't
  pass more parameters than fit, and can't add real named pins.
- **It is version-specific.** `ShadingModels.ush` changes between engine versions
  (and does not match the `ue5-main` branch); a drop-in built for 5.0 won't be
  correct on 5.3. Keep one file per engine version and re-verify on upgrade.

If any of those limits bite — you need the sacrificed model, more parameters, or
proper pins — step up to Approach B (`custom-shading-model-patch.md`).
