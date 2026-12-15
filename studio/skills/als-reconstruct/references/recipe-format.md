# Recipe format `alsr/1` and comparison rules

Raw evidence (`D:/ALSRecon/evidence/reference/raw/*.json`) and recipes (`<STUDIO>/tools/als-reconstruction/spec/recipes/**`) share
one format, written by `ALSBridgeGraphToolset.ExportAsset(s)`. Recipes are raw exports passed through
`normalize_recipes.py`.

## Top level

| Key | Meaning |
|---|---|
| `asset` | `path` (target object path), `class` |
| `mode` | `create` (new asset; never overwrites) or `apply` (existing declared input: skeleton setup, sequence metadata) |
| `create` | Blueprints: `parent_class`, `blueprint_type`; AnimBPs also `target_skeleton`, `preview_mesh`, `is_template` |
| `props` | Non-default properties in UE text form (`FProperty::ExportText` delta against the class default object) |
| `subobjects` | Instanced/owned objects: `name`, `class`, `props`, nested `subobjects` (notifies, sockets, blend profiles, …) |
| `variables` | Blueprint variables: `name`, `type_text` (exact `FEdGraphPinType`), `default` (from the CDO), category, flags, metadata |
| `interfaces` | Implemented interfaces with their graphs |
| `graphs` | `role` (ubergraph/function/macro), `name`, `class`, `schema`, `nodes` |
| `class_defaults`, `class_default_subobjects` | CDO deltas of natively declared properties and CDO-owned instanced objects |
| `animation_data` | Float/transform curves with keys (from the animation data model) |
| `expected_modifier_output` | What reconstructed modifiers must produce (sync markers, curves); compared, and overridden if 5.8.3 differs |
| `derived` | `compared` (names) + `props`: values the engine derives (blend space triangulation, montage branching points). Never imported — the builder makes the engine derive them — but compared: a derivation that did not run is a difference |
| `not_compared` | Names excluded from the strict comparison, each with its reason (editor bookkeeping, deprecated copies) |
| `expected_compile_messages` | Blueprints: the Reference editor's compiler messages (`reference_compile.py`, all empty at the pin). A target compile message not in this list fails the item; a missing list makes the item NOT ASSESSED |
| `redirector` | `destination`: an `ObjectRedirector`'s target (`AB_Als_View` → `AB_Als_Head`) |
| `*@exact` | Exact-float companions of a value (deviation D-4) |
| `rigvm_python`, `rigvm_model` | Control Rig: UE's reconstruction command list; structured model for comparison |
| `hierarchy_exact` | Control Rig: initial and current local transform of every bone, null and control as IEEE bit patterns (translation, quaternion, scale). The command list writes them as rounded text; the builder sets these after the replay and the diff compares them bit-exact (found 2026-10-02, `references/deviations.md` § Found and fixed) |
| `source` | Provenance (source package, disposition, stage) — never used to build |
| `metasound` | MetaSound sources / patches (`normalize_metasound.py`): `class_name` (the asset class ID, recorded UE text), `interfaces`, `inputs` / `outputs` (each the recorded class-vertex text), `variables` (name, type, literal, the IDs of their init / accessor / mutator nodes), `nodes` (`id`, `kind` External / Template / Input / Output / Variable…, `class`, `major` / `minor`, `literals` per named input, `template_inputs` / `template_outputs` data types, `location`), `edges` (node id + vertex name each side), and `compare`: the reference document's canonical form the diff compares against |
| `level` | Levels: `use_external_actors`, `use_actor_folders`, `actors` (below), `level_script` |
| `not_rebuilt` | Levels: what the editor derives and the builder does not set, by reason (brush geometry, build output, construction bookkeeping, construction-created subobjects, values the reference's own load changes, landscape data) |

### Level actor

`name`, `class`, `role`, `label`, `folder_path`, `root_component`, `external` (stored in an external actor package or in
the level package — the builder reproduces it; the reference keeps world settings, the default brush, the level script
actor and `RecastNavMesh-Default` in the level package), `props`, `components` (`name`, `class`, `creation`,
`attach_parent`, `attach_socket`, `props`, `construction_output`), `brush_builder`, `landscape`, `navmesh`.
`landscape` = settings (component size, subsections, GUID, material, extent, target layers, weightmap allocations),
`edit_layers` (name, recorded GUID, per-layer weightmap allocations, heights: size, format, sha1, the declared input
file), `actor_values` (recorded actor values the builder sets after Import, archetype defaults written out),
`components` (landscape and collision components keyed by section base; references to the textures and material
instances Import creates replaced by their content, object identities listed in `not_rebuilt`),
`heightmap_textures` (per role: size, format, mips, sha1 of the height part and of the normal part, the normal texels
for the per-texel comparison, and `mips`: every lower mip's heights and normals per texel, from the post-load export) and `heightmap_texture_settings` (settings the 5.8 import writes on the textures it creates, per role; the builder
sets the recorded values after Import, and any difference is a FAIL). All compared; only the heights are an input (`references/landscape-audit.md`).
`construction_output` = the construction script's references to subobjects it creates and those subobjects
(dynamic materials with their parameters), from the post-load export; compared, never imported. `navmesh` =
`active_tiles` of the built navigation data after load (custom-serialized, invisible to the property export); compared,
never imported — the builder builds navigation and fails when the build produces no tiles.

**Levels are compared after load** (deviation D-9): the reference side comes from `export_reference.py
--postload-levels`, the target side from the export after the pipeline reloads the level. Every level export first
finishes asset compilation (deferred construction scripts) and collects garbage. An authored value the reference's own
load changes is taken from the post-load export and listed in `not_rebuilt`.

### Construction input and evidence keys

`pipeline.build_sha` hashes a recipe without the keys the bridge never reads (`EVIDENCE_KEYS`: `not_rebuilt`,
`orphan_nodes_not_rebuilt`, `not_compared`, `derived`, `expected_compile_messages`; gate test
`BuildInputGate.test_evidence_keys_do_not_reach_the_bridge`). A recipe change confined to them re-verifies the existing
target against the new recipe instead of deleting and rebuilding it.

## Node

`id` (object name, kept identical to the source so intra-asset object paths resolve), `class`, `props`, `subobjects`,
`pins` (`name`, `dir`, `type_text`, `default`, `default_object`, `default_text`, `links` = `nodeId.pinName`, `parent` for
split pins), `user_pins` (function entry/result, custom events), `graphs` (sub-graphs: state machine, state, transition,
custom blend, conduit, composite), `inner_graphs` (privately owned, e.g. `AnimGraphNode_CallFunction`), `state_name`,
`transition` (`from`/`to` node ids).

## Normalization (raw → recipe)

- `/ALS/<root>/X` → `/Game/ALSR/<root>/X` for RECONSTRUCT packages only; inputs keep their paths.
- Dropped: layout, GUIDs of members (`MemberGuid`), empty pin-type fields, editor bookkeeping, import data — each
  asset-level drop recorded under `not_compared` with its reason. Engine-derived values move to `derived` (compared).
- Input recipes keep only ALS metadata; modifier-generated data moves to `expected_modifier_output`.
- Montage props are ordered Skeleton → SlotAnimTracks → CompositeSections → SequenceLength → … → AnimNotifyTracks → Notifies.
- Control Rig commands: getter variable-node defaults are replayed empty; `bind_pin_to_variable` becomes an explicit
  named variable node + link where the reference model has it; remaining bindings run after the graph's other commands.

## Comparison (`semantic_diff.py`)

Compared: classes, node sets (by id), props, pins (links as sets, defaults, types), transitions, variables, interfaces,
subobjects, curves, markers, RigVM model (graphs/nodes/pins/links, variable reads), MetaSound graphs (interfaces, graph
inputs / outputs with defaults, variables, nodes by class and version with their literals, edges by vertex name;
member nodes identified by member name, other nodes by recorded ID), landscapes (above). Not compared: positions, titles,
comments, GUIDs, localization keys (display strings are compared), notify-track colours, getter node object names.
Floats: UE text holds 6 decimals, so numbers compare with a 1e-5 tolerance and |v| < 1e-4 equals an omitted default 0;
values the text cannot carry compare bit-exact through their `@exact` companions (D-4).

**Strict for reconstructed items.** For `mode: create` the comparison runs both ways: a value the target holds that the
reference does not (the target differs from its archetype where the reference does not) is a difference, except names
under `not_compared`, under `derived`, and the engine save/compile stamps of deviation D-7 that
`spec/accepted-deviations.json` lists for exactly that asset and object, which must equal the engine's derivation
exactly (the same stamp anywhere else is a difference). This is what catches side effects of the build path (deviation D-8). Apply-mode items
(declared inputs) compare the ALS metadata they keep.

**Accepted deviations** (`spec/accepted-deviations.json`). `exceptions`: the user's accepted decisions, each keyed by
(asset package, object, field) with a rule; `semantic_diff.py` applies an entry only to exactly that key and only while
the rule holds (D-7: the engine's derivation; D-11: the verified variable mapping and the builder's name). Nothing else
is excused: D-10's proposal was rejected (2026-10-03) and its heightmap data is rebuilt and compared exactly.

**Item status.** PASS = no difference. OPEN DEVIATION = every difference carries a documented deviation tag
(`deviation`): built and compared, not PASS, awaiting the user's decision (no entry produces one at present). FAIL = any untagged difference,
a failed build step, or a recipe that changed since the build.

**A filter that selects nothing stops.** `pipeline.py --only`, `export_reference.py --only` and the acceptance checks
stop with `NOT ASSESSED` when no item matches (from Git Bash, a `/ALS/...` argument needs `MSYS_NO_PATHCONV=1`).
