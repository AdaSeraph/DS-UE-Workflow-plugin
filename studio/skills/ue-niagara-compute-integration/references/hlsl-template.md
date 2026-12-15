# The NDI HLSL template & struct sharing

A Data Interface does not compile a fixed shader — it *injects* HLSL into Niagara's
generated GPU sim. Because one Niagara sim can use several DIs, every symbol is
namespaced with a per-instance `{ParameterName}` token that Niagara substitutes at
compile time.

## The template `.ush`

```hlsl
// NDIBoidsExampleBufferTemplate.ush
#include "/ComputeCore/Shared/Libs/BoidsStruct.ush"

StructuredBuffer<FBoidItem> {ParameterName}_boidsIn;
int                         {ParameterName}_numBoids;

void SampleBoidsPosition_{ParameterName}(in int id, out bool IsValid, out float3 Out_Value)
{
    if (id >= {ParameterName}_numBoids) { IsValid = false; Out_Value = 0; return; }
    IsValid   = true;
    Out_Value = {ParameterName}_boidsIn[id].pos;
}

void SampleBoidsVelocity_{ParameterName}(in int id, out bool IsValid, out float3 Out_Value)
{
    if (id >= {ParameterName}_numBoids) { IsValid = false; Out_Value = 0; return; }
    IsValid   = true;
    Out_Value = {ParameterName}_boidsIn[id].vel;
}
```

- Every declaration and function name carries `{ParameterName}` so multiple DI
  instances in one sim don't collide.
- `GetParameterDefinitionHLSL` emits this whole file with the token substituted
  (via `AppendTemplateHLSL(OutHLSL, TemplateShaderFile, TemplateArgs)`).
- `GetFunctionHLSL` is what ties the Niagara graph node "SampleBoidsPosition" to
  `SampleBoidsPosition_{ParameterName}`.
- Always bounds-check `id` against the count — Niagara particle indices can exceed
  your buffer length.

## Sharing the element struct between C++ and HLSL (alignment matters)

The buffer is a `StructuredBuffer<FBoidItem>`; C++ writes the elements, HLSL reads
them, so the two layouts must match *byte for byte*. Structured buffers follow HLSL
packing rules, so pad explicitly rather than trusting natural C++ layout:

```hlsl
// BoidsStruct.ush  (included by both the compute .usf and the NDI template)
struct FBoidItem
{
    float3 pos;
    float3 vel;
    int    pad0;   // explicit padding to keep the C++ and HLSL strides identical
    int    pad1;
    float4 col;
};
```

Declare the matching C++ struct with the same field order and padding, and use it
as the element type in both your compute pass and the DI's
`SHADER_PARAMETER_RDG_BUFFER_SRV(StructuredBuffer<FBoidItem>, boidsIn)`. Mismatched
padding is the classic cause of "positions are read as garbage / shifted by one
field" bugs. Keep the struct in one shared `.ush` (`#ifndef ..._defined` guarded)
included by every shader that touches the buffer, and keep the C++ mirror next to
it with a comment pointing at the shared file.

## Version note

The DI HLSL-generation API (`GetParameterDefinitionHLSL` / `GetFunctionHLSL` /
`BuildShaderParameters`) has changed across Niagara versions; the reference project
ships a **legacy** NDI variant for the older surface. Match the override signatures
to your engine version.
