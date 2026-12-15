# Creating resources and dispatching

## RDG lifecycle

```cpp
FRDGBuilder GraphBuilder(RHICmdList);   // 1. build
// ... create resources, AllocParameters, AddPass ...   // 2. record
GraphBuilder.Execute();                 // 3. run — nothing happens before this
```

RDG resources (`FRDGBufferRef`, `FRDGTextureRef`) live only until `Execute()`.
To keep data past the frame, extract it (`QueueBufferExtraction` /
`QueueTextureExtraction`) into a pooled resource, or copy it into a readback
object (see `gpu-readback.md`).

## Buffers

```cpp
// Upload CPU data into a GPU buffer in one call:
FRDGBufferRef In = CreateUploadBuffer(GraphBuilder, TEXT("In"),
    sizeof(int), Count, RawPtr, sizeof(int) * Count);

// A GPU-only output buffer:
FRDGBufferRef Out = GraphBuilder.CreateBuffer(
    FRDGBufferDesc::CreateBufferDesc(sizeof(int32), Count), TEXT("Out"));

// A structured buffer of a custom element:
FRDGBufferRef Particles = GraphBuilder.CreateBuffer(
    FRDGBufferDesc::CreateStructuredDesc(sizeof(FParticle), NumParticles), TEXT("Particles"));

// Views bind buffers to SRV/UAV parameters (format must match the HLSL element):
P->In  = GraphBuilder.CreateSRV(FRDGBufferSRVDesc(In,  PF_R32_SINT));
P->Out = GraphBuilder.CreateUAV(FRDGBufferUAVDesc(Out, PF_R32_SINT));
```

Clear a UAV you accumulate into before the pass, or you read stale GPU memory:
`AddClearUAVPass(GraphBuilder, P->Out, 0);`

## Textures

```cpp
FRDGTextureRef Tex = GraphBuilder.CreateTexture(
    FRDGTextureDesc::Create2D(Extent, PF_FloatRGBA, FClearValueBinding::Black,
        TexCreate_ShaderResource | TexCreate_UAV), TEXT("MyTex"));
P->OutTex = GraphBuilder.CreateUAV(Tex);   // for RWTexture2D
```

## Group count — must match `[numthreads]`

You dispatch *thread groups*, each running `[numthreads(X,Y,Z)]` threads. The
group count is the problem size divided by the group size, rounded up. Get it
wrong low and you silently process only part of the data.

```cpp
// 1D over N elements, groups of 64 (matches [numthreads(64,1,1)]):
FIntVector Groups = FComputeShaderUtils::GetGroupCount(N, 64);

// 2D over a texture, groups of 8x8 (matches [numthreads(8,8,1)]):
FIntVector Groups = FComputeShaderUtils::GetGroupCount(Extent, FIntPoint(8, 8));

// Or by hand:
FIntVector Groups(FMath::DivideAndRoundUp(Size.X, 8),
                  FMath::DivideAndRoundUp(Size.Y, 8), 1);
```

Always bounds-check inside the shader, because the rounded-up group count spawns
threads past the edge:

```hlsl
[numthreads(8,8,1)]
void MainCS(uint3 Id : SV_DispatchThreadID)
{
    uint w, h; OutTex.GetDimensions(w, h);
    if (Id.x >= w || Id.y >= h) return;
    // ...
}
```

## AddPass vs Dispatch

```cpp
TShaderMapRef<FMyCS> CS(GetGlobalShaderMap(GMaxRHIFeatureLevel));

// Highest level — records a compute pass for you:
FComputeShaderUtils::AddPass(GraphBuilder, RDG_EVENT_NAME("MyCompute"), CS, P, Groups);

// Manual pass (when you need custom flags such as async compute):
GraphBuilder.AddPass(RDG_EVENT_NAME("MyCompute"), P, ERDGPassFlags::AsyncCompute,
    [P, CS, Groups](FRHIComputeCommandList& RHICmdList)
    { FComputeShaderUtils::Dispatch(RHICmdList, CS, *P, Groups); });
```

`ERDGPassFlags::AsyncCompute` lets the work overlap graphics on hardware that
supports async compute queues; `ERDGPassFlags::Compute` runs on the graphics
queue. Use `NeverCull` for a pass whose only effect is a side output (e.g. a
readback copy) that RDG might otherwise prune.
