# The shader parameter macro system

`BEGIN_SHADER_PARAMETER_STRUCT(FParameters, ) ... END_SHADER_PARAMETER_STRUCT()`
declares the typed contract between your C++ shader class and the `.usf`. Every
macro line has exactly one matching HLSL declaration; if they disagree in name or
type, the shader binds nothing (or fails validation). This is the same macro
system used for pixel and ray-tracing shaders, so it transfers directly to
`ue-scene-view-extension`.

## Scalar and vector constants

| C++ macro | HLSL side |
|-----------|-----------|
| `SHADER_PARAMETER(uint32, MyUint)` | `uint MyUint;` |
| `SHADER_PARAMETER(float, MyFloat)` | `float MyFloat;` |
| `SHADER_PARAMETER(FVector3f, MyVec)` | `float3 MyVec;` |
| `SHADER_PARAMETER(FIntPoint, Size)` | `int2 Size;` |
| `SHADER_PARAMETER_ARRAY(float, Kernel, [9])` | `float Kernel[9];` |

Constants are packed into a uniform buffer automatically — no manual constant
buffer management.

## Buffers (structured / typed)

| C++ macro | HLSL side | Notes |
|-----------|-----------|-------|
| `SHADER_PARAMETER_RDG_BUFFER_SRV(Buffer<int>, In)` | `Buffer<int> In;` | read-only, RDG-tracked |
| `SHADER_PARAMETER_RDG_BUFFER_UAV(RWBuffer<int>, Out)` | `RWBuffer<int> Out;` | read-write |
| `SHADER_PARAMETER_RDG_BUFFER_SRV(StructuredBuffer<FFoo>, In)` | `StructuredBuffer<FFoo> In;` | struct elements |
| `SHADER_PARAMETER_RDG_BUFFER_UAV(RWStructuredBuffer<FFoo>, Out)` | `RWStructuredBuffer<FFoo> Out;` | |

Bind them from RDG buffers via `GraphBuilder.CreateSRV(FRDGBufferSRVDesc(Buf, PF_R32_SINT))`
and `GraphBuilder.CreateUAV(FRDGBufferUAVDesc(Buf, PF_R32_UINT))`. For a shared
struct, declare it once in a `.ush` and include it from both C++ (as a `USTRUCT`
or matching layout) and HLSL.

## Textures and samplers

| C++ macro | HLSL side |
|-----------|-----------|
| `SHADER_PARAMETER_RDG_TEXTURE(Texture2D, InTex)` | `Texture2D<float4> InTex;` |
| `SHADER_PARAMETER_RDG_TEXTURE_UAV(RWTexture2D<float4>, OutTex)` | `RWTexture2D<float4> OutTex;` |
| `SHADER_PARAMETER_SAMPLER(SamplerState, InTexSampler)` | `SamplerState InTexSampler;` |

Provide samplers from static state, e.g.
`TStaticSamplerState<SF_Bilinear, AM_Clamp, AM_Clamp, AM_Clamp>::GetRHI()`.

## Uniform buffers and grouped includes

| C++ macro | Purpose |
|-----------|---------|
| `SHADER_PARAMETER_STRUCT_REF(FViewUniformShaderParameters, View)` | bind the camera/view uniform (`View.*` helpers in HLSL) |
| `SHADER_PARAMETER_STRUCT_INCLUDE(FSceneTextureShaderParameters, SceneTextures)` | fold in the whole G-buffer bundle |
| `SHADER_PARAMETER_RDG_UNIFORM_BUFFER(FMyUB, MyUB)` | an RDG-tracked uniform buffer |
| `RENDER_TARGET_BINDING_SLOTS()` | required for raster/pixel passes that write render targets (not needed for pure compute) |

## Permutations (compile-time variants)

When you need variants of one shader (feature on/off, quality levels), use a
permutation domain instead of duplicating the class:

```cpp
class FMyCS : public FGlobalShader
{
    DECLARE_GLOBAL_SHADER(FMyCS);
    SHADER_USE_PARAMETER_STRUCT(FMyCS, FGlobalShader);

    class FUseFastPath : SHADER_PERMUTATION_BOOL("USE_FAST_PATH");
    class FQuality      : SHADER_PERMUTATION_INT("QUALITY", 3);
    using FPermutationDomain = TShaderPermutationDomain<FUseFastPath, FQuality>;

    BEGIN_SHADER_PARAMETER_STRUCT(FParameters, ) /* ... */ END_SHADER_PARAMETER_STRUCT()
};
```

Select at dispatch time:

```cpp
FMyCS::FPermutationDomain PermVector;
PermVector.Set<FMyCS::FUseFastPath>(true);
PermVector.Set<FMyCS::FQuality>(2);
TShaderMapRef<FMyCS> Shader(GetGlobalShaderMap(GMaxRHIFeatureLevel), PermVector);
```

`SHADER_PERMUTATION_BOOL("USE_FAST_PATH")` exposes `#if USE_FAST_PATH` in the
`.usf`. Gate which permutations actually compile with `ShouldCompilePermutation`.

## Compile-time configuration hooks

- `static bool ShouldCompilePermutation(const FGlobalShaderPermutationParameters&)`
  — return false to skip building a permutation (e.g. RT-only variants on
  non-RT platforms).
- `static void ModifyCompilationEnvironment(const FGlobalShaderPermutationParameters&, FShaderCompilerEnvironment& Env)`
  — call the base, then `Env.SetDefine(TEXT("THREADS_X"), N)` to feed the
  `[numthreads]` size to HLSL from a single C++ source of truth. Add
  `Env.CompilerFlags.Add(CFLAG_AllowTypedUAVLoads)` when you need typed UAV loads.
