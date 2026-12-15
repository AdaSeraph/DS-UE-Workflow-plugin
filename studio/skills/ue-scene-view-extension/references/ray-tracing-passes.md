# Hooking hardware ray tracing through an SVE

A SceneViewExtension is also how you add a *custom hardware ray tracing* pass to
the deferred renderer without forking it. The `CustomRaytracingShader` reference
project implements the same effect (a simple ray-traced shadow term composited
onto scene color) two ways, and the two approaches answer different needs. Both
run inside `PrePostProcessPass_RenderThread`, both are gated behind their own
`r.Raytracing.Custom*.Enable` console variable, and both must guard on ray
tracing being available:

```cpp
if (!Scene || !InView.IsRayTracingAllowedForView()) return;
```

Wrap all RT shader code in `#if RHI_RAYTRACING ... #endif` so non-RT platforms
still compile.

## Paradigm A — inline ray tracing (RayQuery in a pixel shader)

The lighter-weight path. You trace rays *inside an ordinary pixel shader* using
HLSL `RayQuery`, with no ray-tracing pipeline, no hit shaders, no shader binding
table. You only need the acceleration structure (TLAS) bound as a parameter.

```cpp
class FSimpleShadowPS : public FGlobalShader
{
    DECLARE_GLOBAL_SHADER(FSimpleShadowPS)
    SHADER_USE_PARAMETER_STRUCT(FSimpleShadowPS, FGlobalShader)
    BEGIN_SHADER_PARAMETER_STRUCT(FParameters, )
        SHADER_PARAMETER_STRUCT_INCLUDE(FSceneTextureShaderParameters, SceneTextures)
        SHADER_PARAMETER_RDG_BUFFER_SRV(RaytracingAccelerationStructure, TLAS)
        SHADER_PARAMETER_STRUCT_REF(FViewUniformShaderParameters, ViewUniformBuffer)
        RENDER_TARGET_BINDING_SLOTS()
    END_SHADER_PARAMETER_STRUCT()
};
IMPLEMENT_GLOBAL_SHADER(FSimpleShadowPS, "/Plugin/CustomRaytracingShader/SimpleShadow.usf", "SimpleShadowPS", SF_Pixel);
```

Bind the TLAS from the render scene and run it as a normal full-screen draw:

```cpp
const FRayTracingScene& RayTracingScene = Scene->RayTracingScene;
P->TLAS = RayTracingScene.GetLayerView(ERayTracingSceneLayer::Base, View.GetRayTracingSceneViewHandle());
P->RenderTargets[0] = FRenderTargetBinding(SceneColor.Texture, ERenderTargetLoadAction::ELoad);
AddDrawScreenPass(GraphBuilder, RDG_EVENT_NAME("SimpleShadowPS"), InView,
                  OutputViewport, InputViewport, PixelShader, P);
```

**When to choose it:** self-contained visibility/occlusion queries — shadows,
AO, a stealth-style "is this point lit" test. Cheapest to integrate, no
pipeline-state management, easy to reason about. It cannot invoke the scene's
material hit shaders, so it can't gather surface shading at hit points.

## Paradigm B — full ray-generation pipeline (SF_RayGen)

The heavyweight path. A real ray-generation shader dispatched through the
engine's ray tracing pipeline, so it can hit scene geometry with the engine's
material shader binding table. Note the differences from a normal global shader:

```cpp
class FSimpleShadowRG : public FGlobalShader
{
    DECLARE_GLOBAL_SHADER(FSimpleShadowRG)
    SHADER_USE_ROOT_PARAMETER_STRUCT(FSimpleShadowRG, FGlobalShader)  // root, not the plain macro
    BEGIN_SHADER_PARAMETER_STRUCT(FParameters, )
        SHADER_PARAMETER_RDG_TEXTURE_UAV(RWTexture2D<float4>, OutputTexture)  // raygen writes a UAV
        SHADER_PARAMETER_STRUCT_INCLUDE(FSceneTextureShaderParameters, SceneTextures)
        SHADER_PARAMETER_RDG_UNIFORM_BUFFER(FSceneUniformParameters, Scene)
        SHADER_PARAMETER_RDG_UNIFORM_BUFFER(FNaniteRayTracingUniformParameters, NaniteRayTracing)
        SHADER_PARAMETER_RDG_BUFFER_SRV(RaytracingAccelerationStructure, TLAS)
        SHADER_PARAMETER_STRUCT_REF(FViewUniformShaderParameters, ViewUniformBuffer)
    END_SHADER_PARAMETER_STRUCT()

    static void ModifyCompilationEnvironment(const FGlobalShaderPermutationParameters& Params, FShaderCompilerEnvironment& Env)
    {
        FGlobalShader::ModifyCompilationEnvironment(Params, Env);
        Env.SetDefine(TEXT("RAY_TRACING_PAYLOAD_TYPE"), 0);
    }
    static ERayTracingPayloadType GetRayTracingPayloadType(const int32) { return ERayTracingPayloadType::RayTracingMaterial; }
    static const FShaderBindingLayout* GetShaderBindingLayout(const FShaderPermutationParameters& Params)
    { return RayTracing::GetShaderBindingLayout(Params.Platform); }
};
IMPLEMENT_GLOBAL_SHADER(FSimpleShadowRG, "/Plugin/CustomRaytracingShader/SimpleShadow.usf", "SimpleShadowRG", SF_RayGen);
```

Dispatch it as a compute-flagged, never-culled RDG pass that reuses the engine's
material pipeline and shader binding table:

```cpp
GraphBuilder.AddPass(RDG_EVENT_NAME("SimpleShadowRG"), P,
    ERDGPassFlags::Compute | ERDGPassFlags::NeverCull,
    [P, RayGenerationShader, TextureSize, &View](FRHICommandList& RHICmdList)
    {
        if (!View.MaterialRayTracingData.PipelineState) return;

        // Bind Scene + Nanite ray tracing uniform buffers so the root signature matches.
        TOptional<FScopedUniformBufferStaticBindings> Scope = RayTracing::BindStaticUniformBufferBindings(
            View, P->Scene->GetRHI(), P->NaniteRayTracing->GetRHI(), RHICmdList);

        FRayTracingPipelineState* Pipeline = View.MaterialRayTracingData.PipelineState;   // engine's PSO
        FShaderBindingTableRHIRef SBT      = View.MaterialRayTracingData.ShaderBindingTable;

        FRHIBatchedShaderParameters& GlobalResources = RHICmdList.GetScratchShaderParameters();
        SetShaderParameters(GlobalResources, RayGenerationShader, *P);
        RHICmdList.RayTraceDispatch(Pipeline, RayGenerationShader.GetRayTracingShader(), SBT,
                                    GlobalResources, TextureSize.X, TextureSize.Y);
    });
AddCopyTexturePass(GraphBuilder, OutputRDGTexture, SceneColor.Texture);  // UAV result -> scene color
```

You must also register the raygen shader for pipeline creation by overriding:

```cpp
void FSimpleShadowViewExtension::OnPrepareRayTracing(const FViewInfo& View, TArray<FRHIRayTracingShader*>& OutRayGenShaders)
{
    TShaderMapRef<FSimpleShadowRG> RayGenerationShader(GetGlobalShaderMap(GMaxRHIFeatureLevel));
    OutRayGenShaders.Add(RayGenerationShader.GetRayTracingShader());
}
```

**When to choose it:** you need to shade at hit points using scene materials,
spawn secondary rays, or otherwise participate in the material pipeline —
reflections, GI, path-traced elements. It costs pipeline-state and binding-table
plumbing, and it reaches into private renderer types (`FViewInfo`,
`Scene->RayTracingScene`, `View.MaterialRayTracingData`), so expect the Renderer
`Private` include-path dependency and version churn.

## Choosing between them

Start with **inline (A)** unless you specifically need scene-material hits.
Inline is dramatically less integration surface and far more stable across engine
versions. Escalate to the **raygen pipeline (B)** only when the effect genuinely
needs the material shader binding table (shading at hits, recursive rays). This
mirrors the two paradigms the `CustomRaytracingShader` project deliberately keeps
side by side for comparison.
