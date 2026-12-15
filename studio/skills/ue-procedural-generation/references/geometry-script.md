# Editing mesh geometry with Geometry Script (editor Python)

Changing a Static Mesh's geometry itself — boolean union / subtract, plane cuts, simplification,
remeshing, hole filling, welding, UV projection, collision from geometry — and writing the result
back safely. ("把这两个模型合并成一个"、"在墙上开个洞"、"面数太高减一下"、"补破面"、"生成碰撞".)

> **Provenance.** Ported from `ueboxai/uebox` `resources/skills/ue-geometry-editing`
> (+ `api.md`), Apache-2.0, commit `dc7d643`, merged 2026-10-21. Upstream states signatures and
> fields were checked in a live UE **5.5.4** Python environment; read/write, simplification and
> subtract-boolean were run, remesh and new-asset creation only signature-checked. Other versions:
> confirm with `help(...)` before use. Upstream's own `mesh_describe` / `mesh_optimize` /
> property tools are mapped below to Epic's toolsets and the editor subsystems. Not re-verified
> here — the pinned engine wins on conflict.

## Pick the lightest tool

| Need | Use | Writes Python? |
|---|---|---|
| Mesh **settings** — Nanite on/off, collision complexity (`BodySetup.CollisionTraceFlag`), LOD group | Epic `StaticMeshTools` / `ObjectTools`, or `set_editor_property` | no |
| Auto LODs, simple collision (box / sphere / capsule / convex decomposition) | Epic `StaticMeshTools`, or `unreal.StaticMeshEditorSubsystem` (LOD and convex-collision calls — `help()` for names) | minimal |
| The geometry itself | Geometry Script through `ProgrammaticToolset.execute_tool_script` or the editor Python console | yes |

## Step one is always the plugin check

`GeometryScripting` is **off by default**. Without it every `unreal.GeometryScript_*` is an
`AttributeError`, which looks like a misspelled API:

```python
import unreal
available = hasattr(unreal, "GeometryScript_MeshBooleans")
```

`False` → enable the `GeometryScripting` plugin, save, **restart the editor**. Don't retry without
restarting.

## "Too many triangles" — don't touch LOD0 first

The user usually means "make it cheaper", not "damage the model". From lightest to heaviest:

1. Inspect: is Nanite on, how many LODs, imported or generated?
2. **Enable Nanite** — first choice for static, opaque meshes; geometry untouched, reversible.
   Translucent materials don't go through Nanite; masked and WPO materials aren't supported on 5.0
   (supported from 5.1, at a cost); platforms without Nanite (mobile) go to step 3.
3. **Generate LODs** — LOD0 stays, distant views swap. If imported LODs exist, ask: keep them and
   append, or replace them (below).
4. Only when the user explicitly wants LOD0 itself lighter (export elsewhere, mobile top tier,
   collision proxy) — simplify **a copy** with the round trip below.

Settings changes apply to the asset itself and every level using it — list referencers and tell the
user. Afterwards read the settings and per-LOD triangle counts back and screenshot close-ups for
broken silhouettes. Once Nanite is on, don't call the mesh "heavy" by raw triangle count — Nanite
cost lives in materials (masked, WPO) and overdraw.

## The standard round trip

- **Keep the original.** `copy_mesh_to_static_mesh` modifies its target; don't rely on undo as a
  backup. Default: `EditorAssetLibrary.duplicate_asset`, then write into the copy.
- **Duplicate, don't create blank.** `create_new_static_mesh_asset_from_mesh` loses material slots,
  collision and lighting settings — keep it for procedural meshes with no source asset. Compare
  material slots, collision, LODs and lighting between original and copy afterwards; don't clear
  collision or swap materials unasked.
- **The boolean stop condition comes before the operation:** if any input read back has
  `closed == False`, **don't run the boolean, don't write, don't save.** Tell the user the inputs are
  not closed so a solid boolean is unreliable (holes, missing faces, inside-out results) and offer
  thickening / repair or a plane cut. Naming a plane as the input is not consent to an unreliable
  result or to turning it into a solid — ask separately. If they still want it, do it on a copy and
  report `closed` and the damage honestly.

Example — subtract boolean saved to a copy (replace the three paths, set the cutter transform):

```python
import unreal, math

if not hasattr(unreal, "GeometryScript_MeshBooleans"):
    raise RuntimeError("GeometryScripting not enabled; enable the plugin and restart")

source_path = "/Game/Meshes/SM_Wall"
tool_path = "/Game/Meshes/SM_DoorHole"
destination_path = "/Game/Meshes/SM_Wall_Holed"
if not destination_path.startswith("/Game/") or unreal.EditorAssetLibrary.does_asset_exist(destination_path):
    raise RuntimeError("destination must be a new asset under /Game; never overwrite the original")

def read_mesh(asset):
    if not isinstance(asset, unreal.StaticMesh):
        raise RuntimeError("input is not a StaticMesh")
    mesh, outcome = unreal.GeometryScript_AssetUtils.copy_mesh_from_static_mesh(
        asset, unreal.DynamicMesh(), unreal.GeometryScriptCopyMeshFromAssetOptions(),
        unreal.GeometryScriptMeshReadLOD(lod_type=unreal.GeometryScriptLODType.SOURCE_MODEL, lod_index=0))
    if outcome != unreal.GeometryScriptOutcomePins.SUCCESS or mesh.get_triangle_count() == 0:
        raise RuntimeError("read failed: " + str(outcome))
    return mesh

def stats(mesh):
    area, volume = unreal.GeometryScript_MeshQueries.get_mesh_volume_area(mesh)   # area first
    return {"triangles": mesh.get_triangle_count(), "volume": volume,
            "closed": unreal.GeometryScript_MeshQueries.get_is_closed_mesh(mesh)}

source = unreal.load_asset(source_path)
mesh = read_mesh(source)
tool = read_mesh(unreal.load_asset(tool_path))
before = stats(mesh)
if not before["closed"] or not stats(tool)["closed"]:
    raise RuntimeError("inputs not closed — boolean unreliable; nothing written")

unreal.GeometryScript_MeshBooleans.apply_mesh_boolean(
    mesh, unreal.Transform(), tool, unreal.Transform(),
    unreal.GeometryScriptBooleanOperation.SUBTRACT, unreal.GeometryScriptMeshBooleanOptions())
after = stats(mesh)
if (not after["closed"] or after["triangles"] == 0 or not 0 < after["volume"] < before["volume"]
        or math.isclose(after["volume"], before["volume"], rel_tol=1e-6)):
    raise RuntimeError("no valid subtract result confirmed; nothing written")

destination = unreal.EditorAssetLibrary.duplicate_asset(source_path, destination_path)
if destination is None:
    raise RuntimeError("duplicate failed")
_, outcome = unreal.GeometryScript_AssetUtils.copy_mesh_to_static_mesh(
    mesh, destination, unreal.GeometryScriptCopyMeshToAssetOptions(),
    unreal.GeometryScriptMeshWriteLOD(lod_index=0))
if outcome != unreal.GeometryScriptOutcomePins.SUCCESS:
    raise RuntimeError("write failed: " + str(outcome))

# Read back into a NEW DynamicMesh from the destination — the in-memory mesh is not a read-back.
readback = stats(read_mesh(destination))
if (not readback["closed"] or readback["triangles"] != after["triangles"]
        or not math.isclose(readback["volume"], after["volume"], rel_tol=1e-5)):
    raise RuntimeError("destination read-back disagrees — not done")
print({"before": before, "after": after, "readback": readback, "save_required": True})
```

This proves the geometry only; materials, UVs, collision and the look still need checking. The
write changes the asset in memory — **save it**. A later `load_asset` in the same editor usually
returns the memory copy, so it is not "re-read from disk"; persistence acceptance needs a fresh
editor process.

**The copy inherits the original's collision and imported LODs.** After a boolean or plane cut:

1. Inspect collision primitives and each LOD's source.
2. Rebuild collision for the new geometry — convex decomposition (more hulls if one still seals the
   hole: 1–64 hulls, 6–32 verts per hull), or `CollisionTraceFlag = CTF_UseComplexAsSimple`
   ("Use Complex Collision As Simple"). The original's single box would block the doorway.
3. Generated LODs rebuild from the new LOD0; **imported LOD1+ keep the old geometry** (walk away and
   the hole disappears). Replacing them can't be undone except by undo — only with the user's
   explicit yes; otherwise stop and ask.
4. Read back, then prove the doorway is passable in PIE (walk a character through, or ask the user).

## Common functions (class names are the Python names)

| Job | Call |
|---|---|
| union / subtract / intersect | `GeometryScript_MeshBooleans.apply_mesh_boolean` (UNION / SUBTRACT / INTERSECTION) |
| plane cut / mirror | `GeometryScript_MeshBooleans.apply_mesh_plane_cut` / `apply_mesh_mirror` |
| simplify to a triangle count / tolerance | `GeometryScript_MeshSimplification.apply_simplify_to_triangle_count` / `apply_simplify_to_tolerance` |
| uniform remesh | `GeometryScript_Remeshing.apply_uniform_remesh` |
| voxel solidify / morphology | `GeometryScript_MeshVoxelProcessing.apply_mesh_solidify` / `apply_mesh_morphology` |
| fill holes / weld / fix degenerates | `GeometryScript_MeshRepair.fill_all_mesh_holes` / `weld_mesh_edges` / `repair_mesh_degenerate_geometry` |
| recompute normals | `GeometryScript_Normals.recompute_normals` |
| auto UVs | `GeometryScript_UVs.auto_generate_x_atlas_mesh_uvs` |
| collision from a custom shape | `GeometryScript_Collision.set_static_mesh_collision_from_mesh` |
| stats | `GeometryScript_MeshQueries.get_mesh_info_string` / `get_is_closed_mesh` |
| new asset (procedural only) | `GeometryScript_NewAssetUtils.create_new_static_mesh_asset_from_mesh` |

Unsure of parameters: `help(unreal.GeometryScript_MeshBooleans.apply_mesh_boolean)` — don't guess.

### Signatures and options (5.5.4)

- **Read / write:** `copy_mesh_from_static_mesh(static_mesh, dynamic_mesh, CopyMeshFromAssetOptions,
  MeshReadLOD)` and `copy_mesh_to_static_mesh(dynamic_mesh, static_mesh, CopyMeshToAssetOptions,
  MeshWriteLOD)` both return **(DynamicMesh, outcome)** — not a StaticMesh. Check `outcome ==
  GeometryScriptOutcomePins.SUCCESS` every time; read and write the **same LOD** before comparing
  counts. Write options include `replace_materials` (+ `new_materials`, `new_material_slot_names` —
  don't enable it with an empty list), `enable_recompute_normals/tangents`,
  `use_original_vertex_order`, `apply_nanite_settings`.
- **Boolean** returns only the mesh — **no success outcome**. Verify closed inputs, a non-empty
  closed output, a real volume decrease, and the destination read-back yourself. The transforms set
  the relative placement; asset-local coordinates are not the level actor's position. Options:
  `allow_empty_result`, `fill_holes`, `simplify_output`, `simplify_planar_tolerance`.
- **Simplify** targets a **triangle** count; constraints may stop short — report the real
  before/after and whether the target was reached. Don't loosen seam constraints or re-unwrap UVs to
  hit the number.
- **Uniform remesh takes two option structs** (`GeometryScriptRemeshOptions` and
  `GeometryScriptUniformRemeshOptions` — target type, edge length or triangle count). Edge length is
  in model units: read the size and current count to estimate the work first. `discard_attributes`
  throws away UVs — never on by default.
- **Volume query** returns **(area, volume)** in that order. `closed` checks topological boundary
  only — not self-intersection or normals.

## Five things that bite

1. **Triangle count is not on MeshQueries.** `GeometryScript_MeshQueries.get_triangle_count` doesn't
   exist (commented out in the engine); use `mesh.get_triangle_count()`.
2. **Confirm closed before any boolean** — the engine may not raise on open inputs. Closed doesn't
   rule out self-intersection either; check the result.
3. **Don't use `copy_mesh_from_static_mesh_v2`** — 5.5+ only. The un-suffixed function exists on all
   nine versions (on 5.5+ it forwards to V2).
4. **Check UVs after simplifying.** Whether seams survive depends on method and options. Don't
   auto-unwrap existing UVs — that changes texture mapping; inspect distortion first.
5. **Keep the original** (above).

## Failure handling

- `AttributeError: module 'unreal' has no attribute 'GeometryScript_...'` — plugin off or not
  restarted.
- **A long-running script** is normal: execution is synchronous and the editor is frozen meanwhile. A
  caller timeout doesn't stop UE — read back before resending, never fire a second copy mid-run.
- **"The triangle count didn't change"** proves nothing on its own: transforms, normals and UV edits
  don't change it. Judge simplify by the target count, subtract by closure + volume decrease, UVs /
  normals by their data and the look. Evidence missing → say "not confirmed"; a script that didn't
  raise is not a pass.
- **Interactive modeling tools** (sculpt, PolyEdit, CubeGrid) have no scripting interface — they take
  mouse input only. Say it's manual work; don't approximate it with Python.
