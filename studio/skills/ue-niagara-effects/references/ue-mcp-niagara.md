# ue-mcp — Niagara authoring (`niagara` tool)

> **Provenance.** Ported from `db-lyon/ue-mcp` `skills/ue-mcp-niagara/SKILL.md` @ `6dbf59a` (npm `ue-mcp`
> 1.4.11, MIT, © 2026 David Bingham). Upstream body kept as written below the rule; cross-references
> point at the studio's copies, and the closing **In this template** section reconciles it. Record:
> `<STUDIO>/engine-reference/unreal/scenario-ue-mcp-merge.md`. Channel setup and call spelling:
> `<STUDIO>/skills/ue5-mcp/references/ue-mcp-server.md`, `ue-mcp-workflow.md` §1 (these calls are
> written lean-style; under the default `micro` strategy send them through `tools(action="call", …)`).
>
> **Engine: upstream-verified, not verified against this studio's pin.** Version tags such as "(v0.7.14)" below are
> ue-mcp releases, not engine versions.

---

The `niagara` tool covers systems, emitters, modules, renderers, and HLSL authoring.

## Create and inspect

- `niagara(action="create", name, packagePath?)` - stand up a blank `UNiagaraSystem`.
- `niagara(action="create_system_from_spec", name, packagePath?, emitters=[{path}])` - declaratively create a system with emitters in one call.
- `niagara(action="list_emitters", systemPath)` / `niagara(action="get_info", assetPath)` - inspect shape.
- `niagara(action="inspect_data_interfaces", systemPath)` - enumerate user-scope data interfaces.
- `niagara(action="list_system_parameters", systemPath)` - user-exposed parameters (with isDataInterface flag).

## Renderers

- `niagara(action="list_renderers", systemPath, emitterName?)` - current renderer stack.
- `niagara(action="add_renderer", systemPath, rendererType="sprite"|"mesh"|"ribbon", emitterName?)` - or pass a full class name.
- `niagara(action="set_renderer_property", systemPath, rendererIndex, propertyName, value, emitterName?)` - bool / numeric / string properties via reflection.
- `niagara(action="remove_renderer", systemPath, rendererIndex, emitterName?)`.

## Module inputs + static switches (v0.7.14)

- `niagara(action="list_module_inputs", systemPath, emitterName?, emitterIndex?, stackContext?, moduleName?)` - lists each module's settable inputs (name, qualifiedName, type, settable flag). `inputs` are the override-map inputs; compile-time switches and enums come back separately under `switchPins`. **Current values are not returned**: NiagaraEditor does not export the reader, so only names and types are readable.
- `niagara(action="set_module_input", systemPath, moduleName, inputName, value, emitterName?, emitterIndex?, stackContext?)` - writes through the stack override map when the input is bound there, otherwise the pin default, and reports which in `writePath`. **Limitation:** the override-map path cannot read the previous value, so it offers no rollback; set the value again to undo.
- `niagara(action="list_static_switches", systemPath, moduleName?, emitterName?, stackContext?)` - uses `UNiagaraGraph::FindStaticSwitchInputs` on each module's function script, cross-referenced against pins on the calling node.
- `niagara(action="set_static_switch", systemPath, moduleName, switchName, value, emitterName?, stackContext?)` - format the `value` per the switch type: `"true"`/`"false"` for bool, integer literal for int/byte/enum.

## HLSL module authoring (v0.7.14)

- `niagara(action="create_module_from_hlsl", name, hlsl, packagePath?)` - creates a `UNiagaraScript` module and injects a `UNiagaraNodeCustomHlsl` carrying the supplied HLSL body. Pin signatures are re-parsed from the HLSL body the first time the asset is opened.
- `niagara(action="get_compiled_hlsl", systemPath, emitterName?)` - introspect the GPU compute script for a system's emitter.

## Batching (v0.7.14)

- `niagara(action="batch", ops=[{action, params}])` - run a sequence of niagara sub-actions fail-fast in order. Returns per-step results plus `stoppedAt` (null on full success, index of the first failure otherwise). Nested batches are rejected.

## Typical authoring flow

1. Create the system + emitters (`create_system_from_spec` or step-by-step).
2. Inspect the stack: `list_module_inputs` to see what you're working with.
3. Tune: `set_module_input` / `set_static_switch` for literal values; `set_renderer_property` for visual output.
4. For custom HLSL behavior: `create_module_from_hlsl` to produce a reusable module, then `add_emitter` / reference it from your stack.
5. Optional: wrap a long sequence in `batch` so a mid-sequence failure gets reported as a single result.

## Pitfalls

- **Emitter references are version-pinned.** When using `create_system_from_spec`, the handler uses the source emitter's current exposed version - save the emitter first if you've been editing it.
- **`set_emitter_property` uses reflection on `FVersionedNiagaraEmitterData`.** Not all properties are writable this way (some require the stack editor's validators). If `success: false`, the response lists available properties so you can pick the right one.
- **GPU emitters** expose `get_compiled_hlsl` results only when `simTarget == GPU`. CPU emitters return a note explaining no HLSL is available.

## In this template (studio routing)

- **Start from a template.** A system built from nothing compiles clean and never emits
  (`/ue5-mcp` §5.3): prefer `create_system_from_spec` with emitters from a saved, working template
  (or duplicate `/Niagara/DefaultAssets/DefaultSystem`), then tune.
- **Module identity includes the stack** (`/ue5-mcp` §5.4): always pass `stackContext` /
  `emitterName` so the same module name in another stage is not the one changed.
- **No rollback on override-map writes** — note the previous value yourself before
  `set_module_input`, since the response cannot give it back.
- **Editor screenshots are not proof** of emission (`/ue5-mcp` §3.5): verify `is_active`, then PIE.
  Save before every PIE test of a Niagara change (§3.3).
- Gameplay-triggered effects are Gameplay Cues (`/ue-gameplay-abilities`); the spawning code
  pattern is this skill's main body. The `scenario-vfx` references hold the effect-design rubric
  and budgets (`references/scenario-vfx/critique.md`).
