# Custom MeshDrawPass, backface outlines, and material-parameter passing

This is the mechanism the sibling skills don't cover: adding your own *per-object
geometry pass* to the renderer. The canonical use is a backface-extrude outline
(外描边), but the same machinery serves hatching geometry, stylized proxy draws,
and per-object ID/mask passes. It is the **object-space** answer to lines and
marks — view-stable and temporally stable in a way screen-space edge detection is
not.

## Contents

- When you actually need a mesh pass (and the two cheaper alternatives)
- The mental model: Processor → DrawCommand → dispatch
- Route A: inverted-hull outline with **no engine code** (start here)
- Route B: a real custom `FMeshPassProcessor` (engine source)
- Passing per-material parameters into the pass (the part people get stuck on)
- Verifying and debugging

## When you actually need a mesh pass

A custom mesh pass is real geometry re-drawn through the rasterizer. Reach for it
when a screen-space post pass can't give you what you need: **per-object control**
(this character has a 2px red line, that prop has none), **view stability** (the
line doesn't shimmer or break at depth discontinuities), and **thickness that
respects perspective**. If a uniform screen-space outline is acceptable, do that
instead — it's far cheaper and needs no geometry pass (see
`ue-scene-view-extension` for depth/normal edge detect).

There are two cheaper rungs before a full engine-integrated pass, and most
projects should try them first.

## The mental model: Processor → DrawCommand → dispatch

UE5 draws meshes by turning each visible `FMeshBatch` into an `FMeshDrawCommand`
(a fully-baked draw: shaders + PSO + bound resources), then submitting those
commands for a given `EMeshPass`. To add a pass you provide three things:

1. **An `EMeshPass` slot** — the identity of your pass (an enum entry).
2. **An `FMeshPassProcessor`** — visits each mesh batch, decides whether it
   participates, picks your vertex/pixel shaders and render state, and calls
   `BuildMeshDrawCommands` to bake the command.
3. **A dispatch site in the renderer** — where in `Render()` the pass's baked
   commands actually execute, with the right render targets bound.

Almost every "my pass does nothing" bug is one of these three missing: the
processor never registered, no batch passed its filter, or the dispatch site
was never added.

## Route A: inverted-hull outline with no engine code (start here)

You can get a per-object backface outline **without touching engine source** by
letting the material system do the second draw. This is the pragmatic first
choice and ships on many titles.

- Give the mesh a **second material slot** (or a second mesh component) whose
  material is: **unlit**, emissive = your outline color, and **World Position
  Offset = `Normal * OutlineWidth`** to push the shell outward.
- Set the material's **cull mode to render front faces away** — use a
  **two-sided** material and cull the front (in UE, a material with
  `Two Sided` off draws front faces; to show the *shell's* backfaces you invert:
  extrude along normal and rely on the front faces being hidden by the real mesh,
  or set the material to render only back faces). The practical setup: extrude
  outward, draw the shell, and the original mesh (drawn normally, on top)
  occludes the shell everywhere except the silhouette, leaving a rim.
- **Per-object width/color** comes free via **Custom Primitive Data** (below) —
  no engine changes.

Cost and caveats: it **doubles the draw** of the outlined mesh, and on meshes
with hard/split normals the shell tears at UV seams. The standard fix is to bake
**smoothed normals** into vertex color or a spare UV channel and extrude along
*those* instead of the hard normal. This route can't do everything (it draws a
shell, not an arbitrary pass), but for outlines it is usually enough.

If Route A can express your effect, stop here. Descend to Route B only when you
need a genuine renderer pass (custom depth/stencil interaction, reading G-buffer
during the pass, integrating with the frame in ways a material shell can't).

## Route B: a real custom `FMeshPassProcessor` (engine source)

This gives you a first-class pass. It requires an engine source build because you
extend engine enums and the renderer. The surface, file by file:

**1. Declare the pass slot.** Add an entry to `EMeshPass::Type` in
`MeshPassProcessor.h` (before `Num`), and a matching name in the
`GetMeshPassName` mapping. This enlarges per-view pass arrays engine-wide, which
is why it needs a source build.

**2. Write the processor.** Subclass `FMeshPassProcessor` and implement
`AddMeshBatch`:

```cpp
class FOutlineMeshPassProcessor : public FMeshPassProcessor
{
public:
    FOutlineMeshPassProcessor(const FScene* Scene, const FSceneView* InView,
                              FMeshPassDrawListContext* InDrawListContext);

    virtual void AddMeshBatch(const FMeshBatch& RESTRICT MeshBatch,
                              uint64 BatchElementMask,
                              const FPrimitiveSceneProxy* RESTRICT PrimitiveSceneProxy,
                              int32 StaticMeshId = -1) override;

private:
    bool TryAddMeshBatch(const FMeshBatch&, uint64, const FPrimitiveSceneProxy*,
                         int32, const FMaterialRenderProxy&, const FMaterial&);
    FMeshPassProcessorRenderState PassDrawRenderState;
};
```

In `AddMeshBatch` you: pick the material, decide whether this object opts into
the pass (e.g. a material flag, a custom material domain, or a component tag),
choose your `TMeshMaterialShader` VS/PS, set render state, and bake the command:

```cpp
void FOutlineMeshPassProcessor::AddMeshBatch(...)
{
    const FMaterialRenderProxy* MaterialProxy = MeshBatch.MaterialRenderProxy;
    const FMaterial& Material = MaterialProxy->GetIncompleteMaterialWithFallback(FeatureLevel, MaterialProxy);

    // Opt-in filter: only materials that requested the outline pass.
    if (!ShouldDrawOutline(Material)) return;

    // Render backfaces only: cull front faces so the extruded shell shows.
    PassDrawRenderState.SetDepthStencilState(
        TStaticDepthStencilState<true, CF_DepthNearOrEqual>::GetRHI());
    const ERasterizerCullMode CullMode = CM_CCW; // invert vs the base pass

    TMeshProcessorShaders<FOutlineVS, FOutlinePS> Shaders;
    Shaders.VertexShader = ...; Shaders.PixelShader = ...;

    FMeshMaterialShaderElementData ShaderElementData;
    ShaderElementData.InitializeMeshMaterialData(ViewIfDynamicMeshCommand, PrimitiveSceneProxy, MeshBatch, -1, false);

    BuildMeshDrawCommands(MeshBatch, BatchElementMask, PrimitiveSceneProxy,
        *MaterialProxy, Material, PassDrawRenderState, Shaders,
        FM_Solid, CullMode, FMeshDrawCommandSortKey(), EMeshPassFeatures::Default,
        ShaderElementData);
}
```

**3. The shaders.** `FOutlineVS`/`FOutlinePS` are `TMeshMaterialShader`
subclasses (`.usf` under a material shader path). The vertex shader extrudes:

```hlsl
// Outline VS core: push the vertex out along its (smoothed) normal.
float3 WorldNormal = normalize(mul(Input.TangentZ.xyz, (float3x3)Primitive.LocalToWorld));
float  Width = GetOutlineWidth(Parameters);      // from material / custom primitive data
WorldPosition.xyz += WorldNormal * Width;        // world-space width; screen-space needs a depth scale
```

The pixel shader outputs the outline color (also fetched per-material). For a
uniform screen-space thickness independent of distance, scale `Width` by the
clip-space `w` or a depth factor instead of a raw world offset.

**4. Register the processor** so the renderer can create it per view:

```cpp
FMeshPassProcessor* CreateOutlinePassProcessor(ERHIFeatureLevel::Type, const FScene* Scene,
    const FSceneView* View, FMeshPassDrawListContext* Ctx)
{ return new FOutlineMeshPassProcessor(Scene, View, Ctx); }

REGISTER_MESHPASSPROCESSOR_AND_PSOCOLLECTOR(OutlinePass, CreateOutlinePassProcessor,
    EShadingPath::Deferred, EMeshPass::OutlinePass, EMeshPassFlags::MainView);
```

**5. Set up and dispatch the pass in the renderer.** In `SceneVisibility.cpp`'s
`SetupMeshPass`, add a `case EMeshPass::OutlinePass` that configures
`View.ParallelMeshDrawCommandPasses[EMeshPass::OutlinePass]`. Then in
`FDeferredShadingSceneRenderer::Render`, add an RDG pass (after Base Pass,
typically) that binds scene color + depth as render targets and calls:

```cpp
View.ParallelMeshDrawCommandPasses[EMeshPass::OutlinePass].DispatchDraw(
    nullptr, RHICmdList, &InstanceCullingDrawParams);
```

That closes the loop: batches filtered in the processor become commands, and the
dispatch draws them into the frame at the stage you chose.

## Passing per-material parameters into the pass

Outline **width** and **color** (and "does this object outline at all") must be
art-directable per object, and this is where most tutorials go quiet. Three
mechanisms, cheapest first:

**Custom Primitive Data (no engine code, works with Route A and B).** Every
`UPrimitiveComponent` carries a small float array you set from
Blueprint/C++ and read in the shader:

```cpp
MyMeshComp->SetCustomPrimitiveDataFloat(0, OutlineWidth);          // index 0
MyMeshComp->SetCustomPrimitiveDataVector4(1, OutlineColorAsVec4);  // indices 1..4
```

In a material graph, the **Custom Primitive Data** node reads index 0 → wire to
World Position Offset scale; indices 1–4 → emissive color. In raw HLSL for a
custom pass shader, read `GetPrimitiveData(Parameters).CustomPrimitiveData[Index]`.
This is the right default: per-instance, no engine changes, animatable.

**A custom material output node (engine source).** For a *first-class* "Outline
Width" / "Outline Color" pin on the material (like how Anisotropy or Clear Coat
pins exist), you add a material output expression and thread it through the
material translator — the same file surface as adding a shading model
(`Material.h/.cpp`, `HLSLMaterialTranslator.cpp`, `MaterialExpressions.cpp`,
`MaterialTemplate.ush`). Heaviest, but gives designers a real pin. See
`ue-engine-shader-modification` for that file-by-file surface; the technique is
identical, only the pin's meaning differs.

**A dedicated outline material's attributes.** If the outline pass runs a
specific material, encode width/color in ordinary material parameters (scalar
`OutlineWidth`, vector `OutlineColor`) and drive them via a Material Instance
Dynamic per object. Simple, but every distinct look needs an MID.

Pick Custom Primitive Data unless you specifically need a designer-facing pin.

## Verifying and debugging

- **RenderDoc first.** Capture a frame; your pass should appear as its own event
  scope with the expected draw count. Zero draws → the processor filter rejected
  every batch (or the processor never registered). Draws present but nothing
  visible → wrong cull mode (you're drawing front faces the real mesh covers),
  extrusion width zero, or depth test rejecting the shell.
- **Seams/tears on the shell** → hard normals; bake and extrude along smoothed
  normals stored in vertex color/UV.
- **Line thickness wrong at distance** → you extruded in world space but wanted
  screen-space constant width (scale by depth), or vice versa.
- **Per-object params ignored** → the Custom Primitive Data index in the material
  doesn't match the `SetCustomPrimitiveDataFloat` index, or the component has no
  data set (defaults to 0 → zero width → invisible).
- **Nothing after an engine upgrade** → `EMeshPass`/renderer signatures changed;
  re-apply as a version-locked patch (these files churn between 5.x releases).

## Related

- `references/toon-reference.md` — how the outline pass fits with the toon shading
  model and GI adaptation in a complete look.
- `ue-engine-shader-modification` — the material-output-pin file surface, and any
  in-lighting shading the outline pass sits alongside.
- `ue-scene-view-extension` — the screen-space alternative (depth/normal edge
  detect) when per-object stability isn't required.
