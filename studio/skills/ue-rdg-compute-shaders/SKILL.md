---
name: ue-rdg-compute-shaders
description: Run your own compute/global shaders through RDG. Triggers on compute shader, FGlobalShader, BEGIN_SHADER_PARAMETER_STRUCT, RDG buffer UAV/SRV, FComputeShaderUtils::AddPass, .usf dispatch, GPU readback. 中文触发：计算着色器/RDG/参数绑定宏/GPU 回读。
user-invocable: true
metadata:
  argument-hint: '[compute shader or readback question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-rdg-compute-shaders/SKILL.md
---

> **DSH invocation:** `/ue-rdg-compute-shaders [compute shader or readback question]`

# UE5 RDG compute shaders: running your own HLSL on the GPU

## Activation / 何时用

- **TA 权限阶梯第 4 级** —— 材质与 SVE 表达不了、需要通用 GPU 计算时
- Trigger —— RDG、compute shader、`FGlobalShader`、GPU buffer 读回
- Trigger —— 需要在 GPU 上做大规模并行计算并把结果给游戏线程或 Niagara

**不适用**：需要嵌入渲染管线特定位置的 pass → `ue-scene-view-extension`；改引擎着色 → `ue-engine-shader-modification`；喂给 Niagara → `ue-niagara-compute-integration`。


## What this is for

This skill is for running **your own compute (or global) shader** on the GPU
through Unreal's Render Dependency Graph (RDG): GPGPU work — image processing,
blurs and convolutions, simulations, reductions, histograms, prefix sums,
light/visibility analysis, particle or fluid sims — expressed as an HLSL `.usf`
dispatched from C++, with no material and no editor node graph.

The dividing line from its sibling skill: reach here when the computation stands
on its own and you drive it yourself (from the game thread, a subsystem, or a
tick). If instead you need to read what the engine already rendered (the
G-buffer, scene color) and composite a result back into the frame, the pass
belongs inside a SceneViewExtension — see `ue-scene-view-extension`. The shader
*authoring* below is identical either way; this skill owns the standalone
dispatch and, crucially, getting results **back to the CPU without stalling**.

## The mental model: four moving parts

1. **The shader class is the C++↔HLSL contract.** A `FGlobalShader` subclass
   with a `BEGIN_SHADER_PARAMETER_STRUCT` declares every input/output; each line
   has a matching declaration in the `.usf`. `IMPLEMENT_GLOBAL_SHADER` ties the
   class to a virtual shader path + entry point + frequency (`SF_Compute`).
2. **The engine must be told where your `.usf` lives** — a virtual path mapped
   in `StartupModule`, or the shader silently fails to compile/bind.
3. **You build and dispatch an RDG pass** — allocate the parameter struct,
   create/bind RDG buffers and textures, and dispatch with a group count that
   matches the shader's `[numthreads]`.
4. **If you need the result on the CPU, read it back asynchronously.** Naively
   reading a render target or buffer on the game thread forces a CPU↔GPU sync
   point that tanks the frame rate. Enqueue a GPU copy and poll it over later
   frames instead. This is the single most important thing this skill teaches —
   see `references/gpu-readback.md`.

## Minimal end-to-end example

A compute shader that reads an input buffer and writes an output buffer.
(Grounded in the `ComputeShaderDemo` reference project.)

**1. Map the shader directory (module startup).**

```cpp
void FMyShaderModule::StartupModule()
{
    const FString Dir = FPaths::Combine(
        IPluginManager::Get().FindPlugin(TEXT("MyPlugin"))->GetBaseDir(), TEXT("Shaders/Private"));
    AddShaderSourceDirectoryMapping(TEXT("/MyShaders"), Dir);   // virtual path -> disk
}
```

**2. Declare the shader (the contract).** Each `SHADER_PARAMETER*` maps to one
HLSL declaration; `ModifyCompilationEnvironment` pushes the thread-group size to
the shader as defines so C++ and HLSL never disagree on it:

```cpp
class FMyCS : public FGlobalShader
{
    DECLARE_GLOBAL_SHADER(FMyCS);
    SHADER_USE_PARAMETER_STRUCT(FMyCS, FGlobalShader);

    BEGIN_SHADER_PARAMETER_STRUCT(FParameters, )
        SHADER_PARAMETER_RDG_BUFFER_SRV(Buffer<int>,   Input)   // HLSL: Buffer<int> Input;
        SHADER_PARAMETER_RDG_BUFFER_UAV(RWBuffer<int>, Output)  // HLSL: RWBuffer<int> Output;
    END_SHADER_PARAMETER_STRUCT()

    static bool ShouldCompilePermutation(const FGlobalShaderPermutationParameters&) { return true; }
    static void ModifyCompilationEnvironment(const FGlobalShaderPermutationParameters& P, FShaderCompilerEnvironment& Env)
    {
        FGlobalShader::ModifyCompilationEnvironment(P, Env);
        Env.SetDefine(TEXT("THREADS_X"), 64);
        Env.SetDefine(TEXT("THREADS_Y"), 1);
        Env.SetDefine(TEXT("THREADS_Z"), 1);
    }
};
IMPLEMENT_GLOBAL_SHADER(FMyCS, "/MyShaders/MyCompute.usf", "MainCS", SF_Compute);
```

**3. Build and dispatch the RDG pass.** The group count is
`ceil(problem_size / numthreads)` — `FComputeShaderUtils::GetGroupCount` does the
division for you:

```cpp
FRDGBuilder GraphBuilder(RHICmdList);
{
    RDG_EVENT_SCOPE(GraphBuilder, "MyCompute");

    FRDGBufferRef InputBuf = CreateUploadBuffer(GraphBuilder, TEXT("Input"),
        sizeof(int), NumInputs, RawData, sizeof(int) * NumInputs);
    FRDGBufferRef OutputBuf = GraphBuilder.CreateBuffer(
        FRDGBufferDesc::CreateBufferDesc(sizeof(int32), NumOutputs), TEXT("Output"));

    FMyCS::FParameters* P = GraphBuilder.AllocParameters<FMyCS::FParameters>();
    P->Input  = GraphBuilder.CreateSRV(FRDGBufferSRVDesc(InputBuf,  PF_R32_SINT));
    P->Output = GraphBuilder.CreateUAV(FRDGBufferUAVDesc(OutputBuf, PF_R32_SINT));

    TShaderMapRef<FMyCS> ComputeShader(GetGlobalShaderMap(GMaxRHIFeatureLevel));
    FComputeShaderUtils::AddPass(GraphBuilder, RDG_EVENT_NAME("MyCompute"),
        ComputeShader, P, FComputeShaderUtils::GetGroupCount(NumInputs, 64));

    // ... enqueue an async readback here if you need OutputBuf on the CPU (see below) ...
}
GraphBuilder.Execute();   // nothing runs until this
```

**4. The shader** (`Shaders/Private/MyCompute.usf`):

```hlsl
#include "/Engine/Public/Platform.ush"

Buffer<int>   Input;
RWBuffer<int> Output;

[numthreads(THREADS_X, THREADS_Y, THREADS_Z)]
void MainCS(uint3 DispatchThreadId : SV_DispatchThreadID)
{
    const uint i = DispatchThreadId.x;
    Output[i] = Input[i] * 2;
}
```

**5. Build.cs:**

```csharp
PublicDependencyModuleNames.AddRange(new[] { "Core", "Engine" });
PrivateDependencyModuleNames.AddRange(new[] {
    "CoreUObject", "RenderCore", "RHI", "Renderer", "Projects" });
```

`Renderer` and a `PrivateIncludePaths` entry into `Runtime/Renderer/Private` are
only needed if you touch private renderer types (e.g. `FSceneTextures`); a
self-contained buffer/texture compute pass usually needs just `RenderCore` +
`RHI`. Isolate any private-path dependency — it is the main upgrade-fragility
point.

## Dispatching from the game thread

Shaders run on the render thread. Expose a small interface and route the call
based on where you are, so callers don't have to care (the `ComputeShaderDemo`
`FSimpleComputeShaderInterface` pattern):

```cpp
static void Dispatch(FMyDispatchParams Params, TFunction<void(FResult)> OnDone)
{
    if (IsInRenderingThread())
        DispatchRenderThread(GetImmediateCommandList_ForRenderCommand(), Params, OnDone);
    else
        ENQUEUE_RENDER_COMMAND(MyDispatch)(
            [Params, OnDone](FRHICommandListImmediate& RHICmdList)
            { DispatchRenderThread(RHICmdList, Params, OnDone); });
}
```

For Blueprint-facing work, wrap this in a `UBlueprintAsyncActionBase` whose
`Activate()` calls `Dispatch` and broadcasts a delegate when the readback
completes — that gives designers an async "compute → result" node.

## Getting results back to the CPU (the part people get wrong)

If your compute output only feeds later GPU work (another pass, a texture you
sample in a material), you never touch the CPU — just thread the RDG resource
along. But when the CPU needs the numbers (a detected light level, a histogram,
a picked ID), **do not** `Lock` the buffer or read the render target inline: that
inserts a CPU↔GPU sync point and stalls the whole frame — exactly the failure the
`LXR` light-detection project was built to avoid.

Instead: enqueue a copy of the GPU buffer into a readback object during the
graph, then poll it on later frames and marshal the result to the game thread
when ready. There are two flavors — a compact self-polling lambda for one-shot
work, and a fence-guarded, ring-buffered version for something that runs every
frame. Both, and when to use each, are in `references/gpu-readback.md`. Read it
before writing any GPU→CPU path.

## Verifying and debugging

- Scope passes with `RDG_EVENT_SCOPE` + `RDG_GPU_STAT_SCOPE` (needs a
  `DECLARE_GPU_STAT`) so they appear in `stat gpu`, the GPU Visualizer, RDG
  Insights, and RenderDoc captures where you can inspect buffer contents.
- Nothing computes / output is zero: confirm the virtual `.usf` path in
  `IMPLEMENT_GLOBAL_SHADER` matches the `AddShaderSourceDirectoryMapping` prefix
  exactly; confirm the group count covers the problem size (a too-small group
  count silently processes only part of the data); confirm the shader is valid
  (`ComputeShader.IsValid()`) before dispatch, and that you called
  `GraphBuilder.Execute()`.
- UAV race / garbage output: clear a UAV you accumulate into with
  `AddClearUAVPass` before the pass, and remember RDG orders passes by resource
  dependency — if two passes look unordered, it's usually a missing dependency in
  the parameter struct.

## Verification Checklist

- [ ] shader 文件放在有 `.usf` 虚拟映射的目录，`IMPLEMENT_GLOBAL_SHADER` 路径与实际一致
- [ ] 参数结构体的 `SHADER_PARAMETER_*` 声明与 HLSL 端**逐字段对齐**（不匹配是静默错值）
- [ ] 派发从游戏线程经 `ENQUEUE_RENDER_COMMAND` 进渲染线程，**没有跨线程直接调 RDG**
- [ ] 需要 CPU 读回时用了正确的 readback 机制并处理了**延迟若干帧**（正文 §the part people get wrong）—— 没有当帧同步等待
- [ ] 线程组尺寸与数据尺寸的边界处理正确（越界读写是 GPU 崩溃/TDR 主因）
- [ ] 用 RenderDoc 或正文 §Verifying 的手段实际验证过输出，不是「编过就算对」
- [ ] `Build.cs` 加了 `RenderCore` / `RHI` 等依赖


## Reference files

- `references/shader-parameters.md` — the `BEGIN_SHADER_PARAMETER_STRUCT` macro
  catalog: buffers, textures, UAV/SRV, samplers, struct refs/includes, arrays,
  and shader permutations. What each macro looks like on the HLSL side.
- `references/dispatch-and-buffers.md` — creating and binding RDG buffers and
  textures (upload buffers, structured buffers, PF_ formats), group-count math,
  `AddPass` vs `Dispatch`, and async-compute passes.
- `references/gpu-readback.md` — the sync-point problem and the two non-blocking
  readback patterns (one-shot poll and production fence/ring). Read before any
  GPU→CPU readback.
- `references/project-map.md` — which reference project shows each pattern, the
  Niagara-integration route, and the external tutorial knowledge base.

## Related skills

- **`ue-scene-view-extension`** — when the compute/pixel pass must run *inside*
  the scene render, read the G-buffer, or composite back into the frame.
- **`ue-engine-shader-modification`** — when you must change the engine's own
  shading source rather than dispatch your own separate shader.
