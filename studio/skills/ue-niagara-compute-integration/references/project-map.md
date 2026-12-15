# Reference project map

From `UE5NiagaraComputeShaderIntegration` (ShaderTech). The project is split into
modules that each show a different integration route; this skill is about the
Niagara Data Interface bridge specifically.

## The Data Interface bridge (this skill)

- **`ST_ComputeCore`** — the shared core. `ST_NiagaraDataInterfaceBoidsExampleBuffer`
  (`.h`/`.cpp`) is the custom NDI; `ST_NDIBoidsExampleBufferFunctionLibrary` is the
  Blueprint-callable `SetData` bridge (`UNiagaraFunctionLibrary::GetDataInterface`).
  `ST_RPCSManager` / `ST_PingPongBuffer` run and persist the compute sim; the shared
  struct + template live under `Shaders/Shared/` (`BoidsStruct.ush`,
  `NDIBoidsExampleBufferTemplate.ush`).
- **`ST_NiagaraExample`** — `ST_NiagaraBoids`, the actor that wires the compute
  output into a Niagara system through the DI and lets Niagara spawn/render.
- **`ST_ComputeRPLegacyExample`** — a legacy NDI variant
  (`ST_NDIBoidsExampleBufferLegacy`) for the older Niagara DI API.

## Adjacent routes (other skills)

- **`ST_ComputeRPExample`** — a full custom compute→raster pipeline (boids sim CS +
  drawer VS/PS via RDG), no Niagara. This is `ue-rdg-compute-shaders` territory: use
  it when you render the result yourself instead of handing it to Niagara.
- **`ST_ComputeRPSUBExample`** — pushes compute data into the *material* system via a
  SceneViewExtension + a custom material expression. See `ue-scene-view-extension`.

## External knowledge base

- Shadertech/UE5NiagaraComputeExample (the reference repo).
- Shadeup — UE5 custom shader/Niagara tutorials: https://unreal.shadeup.dev
- For the underlying compute pass and pooled-buffer persistence, see
  `ue-rdg-compute-shaders`.
