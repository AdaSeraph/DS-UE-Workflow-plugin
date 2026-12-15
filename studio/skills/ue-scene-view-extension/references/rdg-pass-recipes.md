# RDG pass recipes (inside an SVE hook)

Copy-ready passes for the body of a SceneViewExtension hook. All assume you have
a `FRDGBuilder& GraphBuilder`, the `FSceneView& View`, and scene inputs. For the
shader-class declaration and the parameter-macro reference, see
`ue-rdg-compute-shaders`; this file is about wiring passes into a scene render.

Always scope your passes so they show up in tooling:

```cpp
RDG_EVENT_SCOPE(GraphBuilder, "MyEffect");
RDG_GPU_STAT_SCOPE(GraphBuilder, Stat_MyEffect);   // needs a DECLARE_GPU_STAT_NAMED
```

## 1. Full-screen pixel pass (the workhorse)

For image transforms and screen-space effects. `FPixelShaderUtils::AddFullscreenPass`
supplies the fullscreen triangle vertex shader for you.

```cpp
FRDGTextureDesc Desc = SceneColor.Texture->Desc;
Desc.Flags |= TexCreate_RenderTargetable;
FRDGTextureRef Output = GraphBuilder.CreateTexture(Desc, TEXT("MyEffect_Output"));

FMyEffectPS::FParameters* P = GraphBuilder.AllocParameters<FMyEffectPS::FParameters>();
P->View         = View.ViewUniformBuffer;
P->SceneTextures = CreateSceneTextureShaderParameters(GraphBuilder, View, ESceneTextureSetupMode::All);
P->InSceneColor = SceneColor.Texture;
P->InSceneColorSampler = TStaticSamplerState<SF_Bilinear, AM_Clamp, AM_Clamp, AM_Clamp>::GetRHI();
P->RenderTargets[0] = FRenderTargetBinding(Output, ERenderTargetLoadAction::ENoAction);

TShaderMapRef<FMyEffectPS> PixelShader(GetGlobalShaderMap(View.GetFeatureLevel()));
FPixelShaderUtils::AddFullscreenPass(
    GraphBuilder, GetGlobalShaderMap(View.GetFeatureLevel()),
    RDG_EVENT_NAME("MyEffect_Fullscreen"), PixelShader, P, SceneColor.ViewRect);
```

To draw **onto** an existing target instead of a fresh one (the
`PrePostProcessPass` style), bind it with `ELoad` and set an appropriate blend
state; `AddDrawScreenPass(GraphBuilder, RDG_EVENT_NAME(...), View, OutputViewport,
InputViewport, PixelShader, P)` is the helper for that variant.

## 2. Multiple render targets (MRT)

Write several outputs from one pass (e.g. separate diffuse + specular GI). Bind
one `RenderTargets[i]` per output; the shader writes `SV_Target0..N`:

```cpp
P->RenderTargets[0] = FRenderTargetBinding(Diffuse,  ERenderTargetLoadAction::ENoAction);
P->RenderTargets[1] = FRenderTargetBinding(Specular, ERenderTargetLoadAction::ENoAction);
P->RenderTargets[2] = FRenderTargetBinding(Extra,    ERenderTargetLoadAction::ENoAction);
```
```hlsl
void MainPS(in float4 SvPosition : SV_Position,
            out float4 OutDiffuse  : SV_Target0,
            out float4 OutSpecular : SV_Target1,
            out float4 OutExtra    : SV_Target2) { ... }
```
The SSGI ray-march pass emits noisy diffuse+specular this way; the final pass
uses a 3-way MRT to output composited color plus the two history buffers.

## 3. Chaining passes

Each pass's output texture is the next pass's input — RDG tracks the dependency
and orders/barriers them automatically. Just create intermediates and thread
them through:

```cpp
FRDGTextureRef Noisy   = GraphBuilder.CreateTexture(Desc, TEXT("Noisy"));
// Pass 1 writes Noisy...
FRDGTextureRef Blurred = GraphBuilder.CreateTexture(Desc, TEXT("Blurred"));
Pass2Params->InputTexture = Noisy;         // read pass 1 output
Pass2Params->RenderTargets[0] = FRenderTargetBinding(Blurred, ERenderTargetLoadAction::ENoAction);
// ...and so on. No manual barriers needed.
```

## 4. Compute pass writing a UAV

When the work is not naturally a full-screen raster (histogram, reduction,
prefix sum, simulation). Declare `SHADER_PARAMETER_RDG_TEXTURE_UAV` /
`SHADER_PARAMETER_RDG_BUFFER_UAV` in the struct, then:

```cpp
FRDGTextureRef OutTex = GraphBuilder.CreateTexture(
    FRDGTextureDesc::Create2D(Extent, PF_FloatRGBA, FClearValueBinding::Black,
        TexCreate_ShaderResource | TexCreate_UAV), TEXT("MyCompute_Out"));
P->OutTexture = GraphBuilder.CreateUAV(OutTex);

TShaderMapRef<FMyComputeCS> CS(GetGlobalShaderMap(View.GetFeatureLevel()));
FComputeShaderUtils::AddPass(
    GraphBuilder, RDG_EVENT_NAME("MyCompute"), CS, P,
    FComputeShaderUtils::GetGroupCount(Extent, FIntPoint(8, 8)));  // match [numthreads]
```

The group count must match the shader's `[numthreads(X,Y,Z)]`. `UE5-Noise-Generation`
runs a compute shader from an SVE this way to fill a noise texture.

## 5. Temporal history (data that survives to next frame)

RDG resources die at the end of the frame. To keep a texture as history, extract
it into an engine-owned pooled render target and register it back next frame.

```cpp
// End of this frame: hand the RDG texture to a persistent pointer.
GraphBuilder.QueueTextureExtraction(FinalHistory, &History->Buffer);   // TRefCountPtr<IPooledRenderTarget>

// Next frame: register it (or a black dummy if missing / resized).
FRDGTextureRef Prev;
if (History->Buffer.IsValid() && History->Buffer->GetDesc().Extent == Desc.Extent)
    Prev = GraphBuilder.RegisterExternalTexture(History->Buffer);
else {
    Prev = GraphBuilder.CreateTexture(Desc, TEXT("DummyHistory"));
    AddClearRenderTargetPass(GraphBuilder, Prev, FLinearColor::Black);
}
```

Two correctness rules the SSGI sample follows and you should too:

- **Key history per view.** Editor + PIE + split-screen render multiple views;
  one shared history buffer causes them to fight and ghost. Store
  `TMap<uint32, TUniquePtr<FViewHistory>>` keyed by `View.GetViewKey()`.
- **Prune stale views** (e.g. `LastUsedFrame + 300 < GFrameCounterRenderThread`)
  and reset on resolution change, or GPU memory leaks as viewports open/close.
  Holding the value in a `TUniquePtr` also keeps the pointer passed to
  `QueueTextureExtraction` valid even if another view rehashes the map that frame.

## 6. From-scratch raster pass (custom geometry)

When you need to draw actual primitives, not a full-screen quad — a debug
overlay, procedural geometry, a custom mesh pass. This is the low-level RHI path:
you build the PSO by hand inside an `ERDGPassFlags::Raster` pass. Requires your
own vertex/index buffers and a vertex declaration (see `UE5HelloTriangle` for the
`FVertexBuffer`/`FIndexBuffer`/`FVertexDeclaration` global resources).

```cpp
GraphBuilder.AddPass(RDG_EVENT_NAME("MyRaster"), PixelShaderParams, ERDGPassFlags::Raster,
    [PixelShaderParams, ViewRect, VertexShader, PixelShader](FRHICommandList& RHICmdList)
    {
        FGraphicsPipelineStateInitializer PSOInit;
        PSOInit.BlendState        = TStaticBlendState<>::GetRHI();
        PSOInit.RasterizerState   = TStaticRasterizerState<>::GetRHI();
        PSOInit.DepthStencilState = TStaticDepthStencilState<>::GetRHI();
        PSOInit.PrimitiveType     = PT_TriangleList;
        PSOInit.BoundShaderState.VertexShaderRHI      = VertexShader.GetVertexShader();
        PSOInit.BoundShaderState.PixelShaderRHI       = PixelShader.GetPixelShader();
        PSOInit.BoundShaderState.VertexDeclarationRHI = GMyVertexDecl.VertexDeclarationRHI;

        RHICmdList.ApplyCachedRenderTargets(PSOInit);
        RHICmdList.SetViewport(ViewRect.Min.X, ViewRect.Min.Y, 0.f, ViewRect.Max.X, ViewRect.Max.Y, 1.f);
        SetGraphicsPipelineState(RHICmdList, PSOInit, 0);
        SetShaderParameters(RHICmdList, PixelShader, PixelShader.GetPixelShader(), *PixelShaderParams);
        RHICmdList.SetStreamSource(0, GMyVertexBuffer.VertexBufferRHI, 0);
        RHICmdList.DrawIndexedPrimitive(GMyIndexBuffer.IndexBufferRHI, 0, 0, NumVerts, 0, NumTris, 1);
    });
```

Note the parameter struct passed to `AddPass` must have its render targets set,
and call `ClearUnusedGraphResources(PixelShader, PixelShaderParams)` before the
pass if the struct carries members the shader doesn't use.

## Shader-side essentials (`.usf`)

```hlsl
#include "/Engine/Public/Platform.ush"
#include "/Engine/Private/Common.ush"
#include "/Engine/Private/DeferredShadingCommon.ush"   // G-buffer access

// Full-screen UV from SV_Position:
float2 UV = SvPosition.xy * View.BufferSizeAndInvSize.zw;

// Reconstruct position/normal from depth + G-buffer:
float  DeviceZ = LookupDeviceZ(UV);
float3 TranslatedWorldPos = SvPositionToTranslatedWorld(float4(SvPosition.xy, DeviceZ, 1.0)).xyz;
FGBufferData GBuffer = GetScreenSpaceData(UV, false).GBuffer;   // .WorldNormal, .BaseColor, .Roughness...
```

For a compute shader, declare the thread group and index with
`[numthreads(THREADS_X, THREADS_Y, 1)]` and `SV_DispatchThreadID`, and set those
`THREADS_*` defines from `ModifyCompilationEnvironment` on the C++ side.
