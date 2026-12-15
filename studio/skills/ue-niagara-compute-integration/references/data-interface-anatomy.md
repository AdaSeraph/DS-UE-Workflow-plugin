# Anatomy of a custom Niagara Data Interface

A `UNiagaraDataInterface` (NDI) that feeds a GPU buffer to Niagara has three
concerns: declaring what it exposes, moving data game-thread → render-thread, and
binding it into Niagara's compiled sim each frame. Miss the threading and you get
crashes or stale/garbage buffers. Grounded in the boids NDI from
`UE5NiagaraComputeShaderIntegration`.

## Declaration & capabilities

- `UCLASS(EditInlineNew, Category="Rendering", meta=(DisplayName="..."))` +
  `GENERATED_UCLASS_BODY()`.
- `CanExecuteOnTarget` → return `Target == ENiagaraSimTarget::GPUComputeSim`. A DI
  that only exposes a GPU buffer has no CPU path; declaring GPU-only avoids Niagara
  trying to run it on the CPU sim.
- `BEGIN_SHADER_PARAMETER_STRUCT(FShaderParameters, )` — the params Niagara binds
  into its sim shader for this DI: the buffer SRV and any scalars (`numBoids`).

## Exposed functions (the graph nodes)

- `GetFunctions(TArray<FNiagaraFunctionSignature>&)` — declare each callable
  function (name, inputs, outputs) that shows up as a node in the Niagara module
  graph, e.g. `SampleBoidsPosition(int id) -> (bool IsValid, float3 Value)`. The
  signature here must match the generated HLSL in `references/hlsl-template.md`.

## Shader parameters (bind the buffer each frame)

- `BuildShaderParameters(FNiagaraShaderParametersBuilder&)` — register the
  `FShaderParameters` struct type with Niagara.
- `SetShaderParameters(const FNiagaraDataInterfaceSetShaderParametersContext&)` —
  called per system instance per frame: pull that instance's render-thread data,
  fill `FShaderParameters` (bind the SRV, set `numBoids`). This is where your
  registered RDG SRV actually reaches Niagara's shader.

## Editor-only HLSL generation

Under `#if WITH_EDITORONLY_DATA`:
- `AppendCompileHash(FNiagaraCompileHashVisitor*)` — hash the template `.ush`
  (`InVisitor->UpdateShaderFile(TemplateShaderFile)`) so editing it forces a
  Niagara recompile. Forgetting this = your HLSL edits silently don't take effect.
- `GetParameterDefinitionHLSL(...)` — emit the buffer/scalar declarations and
  functions (via `AppendTemplateHLSL` with the template file).
- `GetFunctionHLSL(...)` — map each Niagara function call to the generated
  `_{ParameterName}` HLSL function.

## Per-instance data & the game→render hand-off

The buffer must travel from the game thread (where `SetData` is called) to the
render thread (where Niagara's sim runs), per Niagara system instance:

- **Game-thread struct** — holds `TRefCountPtr<FRDGPooledBuffer> ReadPooled` and
  `int32 numBoids`. Lifecycle via `InitPerInstanceData` / `PerInstanceTick` /
  `DestroyPerInstanceData` / `PerInstanceDataSize`, with `HasPreSimulateTick()` →
  true so you get a tick to update it.
- **Render-thread struct** — holds the pooled buffer plus the per-frame
  `FRDGBufferRef` and `FRDGBufferSRVRef` you register into the graph.
- **The proxy** — a `FNiagaraDataInterfaceProxy` subclass with
  `TMap<FNiagaraSystemInstanceID, RenderThreadData>`. Niagara owns the proxy on the
  render thread; `SetShaderParameters` reads from it.

`SetData(numBoids, ReadPooled)` (called from your compute side via a BP function
library) updates the game-thread per-instance data; the engine marshals it to the
proxy's render-thread map, where each frame you register the pooled buffer into the
graph and expose its SRV. Keeping the buffer as a `FRDGPooledBuffer` is what lets
it survive between the frame it was produced and the frame Niagara reads it.

## Checklist

- GPU-only target set; buffer + count in the shader-param struct.
- `GetFunctions` signatures match the template HLSL function names/params.
- `AppendCompileHash` hashes the template file.
- Per-instance data released in `DestroyPerInstanceData` (no leaked pooled buffers).
- The Niagara system exposes the DI as a user parameter under the override name
  your `SetData` call targets.
