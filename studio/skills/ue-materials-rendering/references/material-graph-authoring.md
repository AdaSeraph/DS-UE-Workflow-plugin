# Authoring and repairing material assets in the editor

The main `SKILL.md` covers materials **at runtime from C++** (MIDs, MPC instances, render
targets). This file covers the other half: **building, rewiring, diagnosing and scaling the
material asset itself** in the editor — over MCP or the editor's Python API.

> **Provenance.** Ported from `ueboxai/uebox` `resources/skills/ue-material-authoring`
> (+ `wiring.md`, `graph-editing.md`, `instances-and-apply.md`, `diagnosing.md`,
> `reuse-and-scale.md`), Apache-2.0, commit `dc7d643`, merged 2026-10-21. Upstream states it
> was verified against UE 5.5.4 (instance / property / value parts compiled but not run
> live). Upstream drove the editor through its own plugin tools; the workflow is rewritten
> here for Epic's MCP toolsets and `unreal.MaterialEditingLibrary`. Not re-verified here —
> the pinned engine wins on conflict. Substrate graphs: `substrate.md`.

## Driving it from this studio

| Job | Epic MCP (`ue5-mcp` §0) | Editor Python fallback |
|---|---|---|
| Discover node types and their pins | the material toolset's node-type / pin listing (`describe_toolset` first) | `help(unreal.MaterialExpression<Type>)`, or read a node already in the graph |
| Create a master material | the material toolset's create tool | `AssetToolsHelpers.get_asset_tools().create_asset(name, folder, unreal.Material, unreal.MaterialFactoryNew())` |
| Add nodes and wires | the toolset's graph-write tools; batch many into one `ProgrammaticToolset.execute_tool_script` | `MaterialEditingLibrary.create_material_expression`, `connect_material_expressions`, `connect_material_property` |
| Compile and read cost | the toolset's compile tool | `MaterialEditingLibrary.recompile_material`, `get_statistics(material)` (blocks until shaders finish) |
| Instances and parameters | the `material_instance` toolset | `MaterialEditingLibrary.set_material_instance_*_parameter_value`, `update_material_instance` |
| Who uses this asset | `AssetTools` dependency graph | `AssetRegistry.get_referencers` |
| Look at the result | `EditorAppToolset` screenshot | — |

Confirm tool names with `describe_toolset` — the table maps **capabilities**, not exact tool
names. Every mutating call is a write: save before a bulk change and after it.

## Build the whole graph in one go

Decide the full shape first, then write it in as few calls as the channel allows (one
`execute_tool_script` batch when the toolset has no whole-graph write). Node-at-a-time
editing costs a round trip per node, loses track of what is already there, and — in
upstream's experience — leaves overlapping, unreadable graphs. Lay the nodes out
(`MaterialEditingLibrary.layout_material_expressions` or the toolset's arrange tool) before
saving.

**Pin names are per node and not guessable.** `Sine` takes `Input`, `Lerp` takes
`A`/`B`/`Alpha`, `TextureSample`'s UV input is **`Coordinates`**, not `UVs`. Read the
signature before wiring — never build a scratch node, or a probe material, to read pins back
(junk assets in the user's project, a round trip per type).

- **Multi-output nodes are addressed by channel:** `TextureSample` → `RGB`/`R`/`G`/`B`/`A`/`RGBA`;
  `Constant3Vector` → `RGB`/`R`/`G`/`B`. Single-output math nodes have one output (empty
  name over Python).
- **One channel out of a vector is a `ComponentMask`** with its channel bits set — not a
  `DotProduct` against `(1,0)`. A ComponentMask with no bits set compiles to a constant zero
  and looks normal on the graph.
- Material output pins: `BaseColor`, `Metallic`, `Roughness`, `Specular`, `Normal`,
  `EmissiveColor`, `Opacity`, `OpacityMask`, `AmbientOcclusion`, `WorldPositionOffset`
  (+ `FrontMaterial` under Substrate).
- **Read the graph back after writing** — a graph that compiles clean can still have nothing
  connected.

## Editing a graph that already exists

- **Read before you write.** Node identities are not guessable; read the graph (and the
  material's master/instance status, blend mode, shading model, two-sided, parent and every
  parameter's current value) first.
- **Positional ids shift; GUIDs do not.** An id of the form `ClassName_<index>` is an array
  position — delete one node and every later node shifts; undo a creation and the next new
  node reuses the freed id. Anything spanning a delete or undo must address nodes by the
  expression's `MaterialExpressionGuid`. Upstream hit "same id, different node" three times in
  one test session.
- **Rewire by disconnecting the input end.** An input holds exactly one wire, so naming the
  input identifies the wire; an output can fan out. Do not delete and rebuild a node to fix
  one wire — that discards its correct connections too.
- **Clean up before finishing.** Expressions that reach no output don't affect rendering but
  read as unfinished work. `MaterialEditingLibrary.delete_material_expression` them after
  listing what will go — a dry list first, then delete.
- **Large masters (hundreds of nodes):** walk upstream from the one output you care about
  instead of dumping the whole graph, and follow **named reroutes** (a usage node continues at
  its declaration node).
- **The graph is not readable through `UMaterial.expressions`** in Python — it is protected —
  and `get_material_property_input_node` returns `None` on materials built around attribute
  chains. Use the toolset's graph read, or `MaterialEditingLibrary.get_inputs_for_material_expression`
  / `get_material_property_input_node` on plain graphs.
- Compile after any change — nothing is live until you do.

## Diagnosing a material that renders wrong — the order matters

1. **Compile first; do not start by reading the graph.** `errors > 0` means the viewport is
   not showing what the graph says, and **no experiment on the level tells you anything**
   until it compiles. Compiles but wrong → now the wiring is suspect. A compile names the
   broken node directly; a 176-node graph dump does not.
2. **The compile names the node.** Take the failing expression to the graph. An error whose
   node is not in this material lives inside a **MaterialFunction**.
3. **Read pin types, not just wires.** The classic failure in a graph that looks right is a
   `float3` feeding a pin that wants `float`. Compare both ends' types; engine coercion has
   enough special cases that guessing compatibility misleads.
4. **Two states that make a graph look disconnected when it is not:**
   - `bUseMaterialAttributes` on → the output's individual pins are inert; the only live input
     is `MaterialAttributes`. Wiring `BaseColor` succeeds, compiles, and changes nothing. Any
     material built around `MakeMaterialAttributes` is in this mode.
   - **Named reroutes** — the chain continues above the matching declaration; a usage with a
     broken declaration fails to compile.
5. **One wire at a time, recompile after each.** `4 → 3 → 2 → 1 → 0` errors is a verified
   repair; four changes and one compile tells you nothing about which mattered.
6. **Zero errors is not the goal — the picture is.** Screenshot the thing the user complained
   about. "Compiles clean, grass still not green" is a useful report; "fixed" is not.
7. **Wiring right, surface wrong → check the textures before the graph** (sRGB below).
8. **Before touching a master, list its referencers.** Rewiring a master changes every
   instance under it. Bypassing a broken node with a flat colour is not a repair — it removes
   the feature and hides the cause. If a material that used to work broke, something upstream
   changed (a MaterialFunction, a missing texture, a stricter shader model). Find that.

## Failures that look like success

- **A packed mask texture left on sRGB.** ORM / ARM / roughness / metallic / AO maps hold
  data, not colour. With sRGB on everything compiles, roughness and metallic come out darker
  than stored, and the surface reads too glossy. Colour maps (base colour, emissive): sRGB on.
  Data maps: `SRGB=False`, `CompressionSettings=TC_Masks`. **That change breaks every
  material sampling the texture** with "Sampler type is …, should be …" until each
  `TextureSample`'s `SamplerType` is set to `SAMPLERTYPE_Masks` — so list the texture's
  referencers first and fix and recompile every material on the list, not only the one in
  front of you.
- **Translucency is two steps.** `BlendMode = Translucent` without wiring `Opacity` stays fully
  opaque, and nothing reports an error.
- **Parameter names are never validated.** Setting a misspelled parameter on an instance
  stores a record nothing reads and reports success. Take names from the instance's parameter
  listing, never from memory.
- **A `MaterialFunctionCall` without its function, or a `CollectionParameter` without its
  collection + parameter name, is created anyway** — greyed out or with no pins; the failure
  shows up as a missing-pin error two wires later, or "Missing Parameter Collection" at
  compile.
- **Referencer queries see saved packages only.** "Nothing references this" is not a safe
  basis for deleting while unsaved packages exist — save first.

## Variants are instances, not copies

One master with `ScalarParameter` / `VectorParameter` nodes plus one
`MaterialInstanceConstant` per variant — three masters means three compiled shaders. Only
parameter nodes become adjustable: a `Constant` wired into `Roughness` is baked in. An
instance with an empty parameter list has no knobs — say so rather than setting values that
do nothing.

- **Blend mode and shading model live on the master** (an instance can override blend mode in
  the editor, but change it on the parent when scripting); recompile afterwards.
- **Duplicating** is for forking into a genuinely different material, or keeping a copy before
  a risky rewire — never for "five colours of the same material". A name clash gets a suffix:
  trust the returned path, not the name you asked for.
- **Applying to level actors:** match actors by their **Outliner label**, not their internal
  object name. Actors without a mesh component, or with no mesh assigned, are matched but
  skipped — report "applied to 1 of 4", never "applied".

## Reuse and scale

| The ask | Answer |
|---|---|
| "全场景下雨"、"昼夜切换整体变暗" — the whole level changes together | **Material Parameter Collection** (`CollectionParameter` node in each material). It is global: put a hit flash in it and every character flashes. Capped at **16 scalars and 16 vectors** per collection |
| "受击闪白"、"选中的单位发光" — one object at runtime | **Dynamic Material Instance** on that actor's mesh component (runtime C++ in `SKILL.md` §1) |
| hundreds of actors sharing one material, each with its own value | **Custom Primitive Data**: the parameter node with `bUseCustomPrimitiveData=true` and a `PrimitiveDataIndex`; at runtime `SetCustomPrimitiveDataFloat(index, value)` on the component. No per-object material, so they still batch. Per component — instances inside one ISM share it |
| team colours fixed for the match | one instance asset per team |
| the same node chain in three materials | **MaterialFunction** — edit once, all follow |

**Filling a MaterialFunction over Python:** `create_material_expression_in_function` for each
node (including `MaterialExpressionFunctionInput` / `MaterialExpressionFunctionOutput`),
`connect_material_expressions` for wires, then `update_material_function`. A script's own
printout is not proof — read the function's expressions back before reporting it done.

Verify per-object effects in PIE — hit one enemy and check only that one flashes — not by
reading the graph.

## Cost — read the compile statistics

`get_statistics` (or the toolset's compile result) reports pixel and vertex shader
instructions, samplers against the platform maximum, texture samples and static switch
parameters. Compare **before and after** a change; never judge against a number from memory.

- The counts are for the editor's shader platform, not mobile or console. "n/a" means the
  engine did not report it, not that it is free. A compile with errors has no stats.
- **Past the sampler maximum the material stops compiling** — set texture nodes'
  `SamplerSource` to `SSM_Wrap_WorldGroupSettings` (shared samplers).
- **Each static switch can double shader permutations** — every distinct combination of
  switch values across instances is one more shader to compile and ship. Count how many
  instances override a switch before adding another.
