---
name: ue-niagara-compute-integration
description: Feed your own GPU compute results into Niagara via a custom Data Interface. Triggers on UNiagaraDataInterface, custom NDI, GetFunctionHLSL, FNiagaraDataInterfaceProxy, StructuredBuffer to Niagara, boids/SPH sims. 中文触发：Niagara 数据接口/自定义 NDI/计算着色器接入 Niagara。
user-invocable: true
metadata:
  argument-hint: '[Niagara compute question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-niagara-compute-integration/SKILL.md
---

> **DSH invocation:** `/ue-niagara-compute-integration [Niagara compute question]`

# Bridging your own GPU compute into Niagara (custom Data Interface)

## Activation / 何时用

- Trigger —— 要把自己的 compute shader 输出喂给 Niagara 模拟（自定义 Data Interface）
- Trigger —— GPU 数据在 compute pass 与粒子系统之间传递

**不适用**：普通 Niagara 用法 → `ue-niagara-effects`；纯 compute pass → `ue-rdg-compute-shaders`；既模拟又渲染海量点 → `ue-gaussian-splatting-renderer`。


## What this is for

Sometimes you want Niagara to *render* and *spawn* particles, but the simulation
itself is something Niagara's per-particle graph can't express cheaply — a boids
flock (all-to-all neighbor reads), an SPH/fluid sim, an externally-computed data
set. The pattern: run that simulation in **your own RDG compute pass** (see
`ue-rdg-compute-shaders`), then expose the resulting GPU buffer to Niagara through
a **custom `UNiagaraDataInterface` (NDI)** so emitters can *sample* it on the GPU.

The NDI is a read bridge: your compute owns the sim and produces a buffer; Niagara
owns spawning/rendering and reads positions/velocities out of your buffer via
HLSL functions the NDI generates. Reach here specifically when you need Niagara to
consume data computed *outside* its own graph. If you just need to run a compute
shader with no Niagara involvement, you only need `ue-rdg-compute-shaders`.
Grounded in the `UE5NiagaraComputeShaderIntegration` project (boids example).

## The mental model

Three cooperating pieces, each on its own thread/timeline:

1. **Your compute pipeline** (render thread) simulates the data into an RDG buffer
   and keeps it alive across frames as a `TRefCountPtr<FRDGPooledBuffer>`.
2. **The NDI object** (game thread) receives that pooled buffer via a `SetData(...)`
   call and carries it, plus per-instance bookkeeping, toward the render thread.
3. **The NDI proxy** (render thread) holds per-Niagara-system-instance data,
   registers your pooled buffer into each frame's graph, and binds it as an SRV so
   the generated HLSL functions can read it inside Niagara's GPU sim.

Get the threading and the per-instance data right and the rest is boilerplate the
engine calls for you.

## The Data Interface class

A custom NDI is a `UNiagaraDataInterface` with a shader-parameter struct and a
specific set of overrides. From the reference boids NDI:

```cpp
UCLASS(EditInlineNew, Category = "Rendering", meta = (DisplayName = "BoidsExampleBuffer"))
class UST_NiagaraDataInterfaceBoidsExampleBuffer : public UNiagaraDataInterface
{
    GENERATED_UCLASS_BODY()

    BEGIN_SHADER_PARAMETER_STRUCT(FShaderParameters, )
        SHADER_PARAMETER_RDG_BUFFER_SRV(StructuredBuffer<FST_BoidItem>, boidsIn)  // your sim buffer
        SHADER_PARAMETER(int32, numBoids)
    END_SHADER_PARAMETER_STRUCT()

public:
    // The compute side hands its pooled buffer + count in here (via a BP function library).
    void SetData(int32 _numBoids, TRefCountPtr<FRDGPooledBuffer> _ReadPooled);

    // GPU sim only — this DI has no CPU-sim implementation.
    virtual bool CanExecuteOnTarget(ENiagaraSimTarget Target) const override
    { return Target == ENiagaraSimTarget::GPUComputeSim; }

    virtual void GetFunctions(TArray<FNiagaraFunctionSignature>& OutFunctions) override;      // graph nodes
    virtual void BuildShaderParameters(FNiagaraShaderParametersBuilder&) const override;      // declare params
    virtual void SetShaderParameters(const FNiagaraDataInterfaceSetShaderParametersContext&) const override; // bind SRV/frame

#if WITH_EDITORONLY_DATA
    virtual bool AppendCompileHash(FNiagaraCompileHashVisitor*) const override;               // hash template -> recompile
    virtual void GetParameterDefinitionHLSL(const FNiagaraDataInterfaceGPUParamInfo&, FString&) override; // emit decls
    virtual bool GetFunctionHLSL(const FNiagaraDataInterfaceGPUParamInfo&, const FNiagaraDataInterfaceGeneratedFunction&, int, FString&) override; // map calls
#endif

    virtual bool HasPreSimulateTick() const override { return true; }
    virtual bool  PerInstanceTick(void*, FNiagaraSystemInstance*, float) override;
    virtual int32 PerInstanceDataSize() const override;
    virtual bool  InitPerInstanceData(void*, FNiagaraSystemInstance*) override;
    virtual void  DestroyPerInstanceData(void*, FNiagaraSystemInstance*) override;
};
```

What each group does, and the per-instance data + proxy structs, are detailed in
`references/data-interface-anatomy.md` — read it before implementing, because the
game-thread → render-thread hand-off is where these break.

## The generated HLSL (what Niagara actually calls)

The NDI doesn't ship a fixed shader; it *generates* HLSL into Niagara's compiled
sim from a template `.ush`, substituting a unique `{ParameterName}` per DI instance
so multiple DIs don't collide:

```hlsl
// NDIBoidsExampleBufferTemplate.ush
#include "/ComputeCore/Shared/Libs/BoidsStruct.ush"

StructuredBuffer<FBoidItem> {ParameterName}_boidsIn;
int {ParameterName}_numBoids;

void SampleBoidsPosition_{ParameterName}(in int id, out bool IsValid, out float3 Out_Value)
{
    if (id >= {ParameterName}_numBoids) { IsValid = false; Out_Value = 0; return; }
    IsValid = true;
    Out_Value = {ParameterName}_boidsIn[id].pos;
}
```

`GetParameterDefinitionHLSL` emits this template (via `AppendTemplateHLSL`), and
`GetFunctionHLSL` maps each Niagara graph function call to the right
`_{ParameterName}` function. `AppendCompileHash` must hash the template file so
editing the `.ush` forces a Niagara recompile. Full mechanics + the struct-sharing
and alignment gotchas are in `references/hlsl-template.md`.

## Wiring the compute output to the DI at runtime

Your compute pipeline produces a pooled buffer; a Blueprint-callable function
library pushes it into the DI on the named override:

```cpp
if (auto* DI = UNiagaraFunctionLibrary::GetDataInterface<UST_NiagaraDataInterfaceBoidsExampleBuffer>(
        NiagaraComponent, OverrideName))
{
    DI->SetData(numBoids, InPooledBuffer);   // hand over this frame's sim buffer
}
```

In the Niagara system, add the Data Interface as a user parameter with that
override name, then in the emitter's GPU update call `SampleBoidsPosition` /
`SampleBoidsVelocity` with the particle's index to place/steer it.

## When to use this vs. rolling everything yourself

- Use the **NDI bridge** when you want Niagara's spawning, rendering (sprites,
  meshes, ribbons), events, and designer-facing graph — but the *simulation* must
  live in your own compute. The DI keeps the sim in C++/HLSL and the presentation
  in Niagara.
- If you also want to render the result yourself (custom raster of millions of
  points), you don't need Niagara at all — that's `ue-rdg-compute-shaders` plus a
  custom primitive (`ue-gaussian-splatting-renderer` shows that route).
- Note the project ships a **legacy** NDI variant too; the DI API changed across
  Niagara versions, so match the override signatures to your engine version.

## Verification Checklist

- [ ] 自定义 DI 的 HLSL 声明与 C++ 侧参数绑定**逐字段对齐**（不匹配是静默错值）
- [ ] GPU buffer 的生命周期覆盖 Niagara 的整个模拟窗口，没有提前释放
- [ ] 运行时绑定发生在渲染线程正确时机，没有跨线程直接写
- [ ] 确认了这条路比「全部自己写」更划算（正文 §When to use this vs. rolling everything yourself）
- [ ] shader 参数结构体的 padding / 对齐符合 RHI 要求


## Reference files

- `references/data-interface-anatomy.md` — every override explained, the
  game-thread/render-thread per-instance data structs, the `FNiagaraDataInterfaceProxy`,
  and the `SetData` → proxy hand-off.
- `references/hlsl-template.md` — the `{ParameterName}` template system,
  `GetParameterDefinitionHLSL`/`GetFunctionHLSL`/`AppendCompileHash`, and sharing a
  struct between C++ and HLSL with correct padding/alignment.
- `references/project-map.md` — the modules in the reference project and what each
  demonstrates.

## Related skills

- **`ue-rdg-compute-shaders`** — the compute pass that produces the buffer this DI
  exposes, and the pooled-buffer persistence it relies on.
- **`ue-gaussian-splatting-renderer`** — when you want to both simulate *and* render
  massive data yourself, bypassing Niagara entirely.
