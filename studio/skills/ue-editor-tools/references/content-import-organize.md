# Importing and organising content — acceptance checks, renames, redirectors, migration

Scripted content operations an agent runs in the editor: importing external files and checking
what actually arrived, fixing texture settings, third-party packs, generated geometry, renaming
and moving in batches, naming audits, dependencies, migration, redirectors, DataTables and
deletion.

> **Provenance.** Ported from `ueboxai/uebox` `resources/skills/ue-content-import-organize`,
> Apache-2.0, commit `dc7d643`, merged 2026-10-21. Upstream states the whole job (import → find
> → inspect → rename to a convention → audit → clean up) was run end to end on UE 5.5.4 through
> its own plugin; behaviour of that plugin (auto-generated material instances, filename-based
> texture classification, built-in scale defaults) is **left out** — what remains is engine
> behaviour, rewritten for Epic's toolsets and editor Python. Not re-verified here.

## Driving it from this studio

| Job | Epic toolset (`ue5-mcp` §0) | Editor Python |
|---|---|---|
| find / load / save / move / duplicate / delete assets, dependency graph | `AssetTools` | `EditorAssetLibrary`, `AssetToolsHelpers.get_asset_tools()`, `AssetRegistryHelpers.get_asset_registry()` |
| texture / mesh settings | `TextureTools`, `StaticMeshTools`, `SkeletalMeshTools` | `set_editor_property`, `StaticMeshEditorSubsystem` |
| DataTables | `DataTableTools` | `DataTableFunctionLibrary` |
| import files | — | `AssetImportTask` + `AssetTools.import_asset_tasks` |
| migrate | — | `AssetTools.migrate_packages` |

Use absolute source paths you have actually listed on disk; never guess filenames from a folder
name. Show the user what you found, then import.

## Import does more than you asked — check what arrived

`imported` proves the files went in, not that they are usable. Compare the count you asked for with
what came back (meshes bring materials and embedded textures), read the importer's own messages, and
confirm everything new was **saved** — unsaved imports vanish when the editor closes.

**Name on the way in, not afterwards.** Renaming a brand-new asset nothing references leaves no
redirector; renaming later rewrites referencers but leaves a redirector at each old path. A target
name that's taken may be skipped or suffixed — read back the name you got. Rename only when the user
asked for a convention; they may be looking for the original name.

**Scale is an import option, not a fact of life.** glTF / GLB arrive converted from metres to
centimetres; FBX carries its own units; OBJ carries **no unit** — check the size after import and
re-import with a uniform scale rather than telling the user to fix Build Scale by hand.

**Mesh acceptance — read each mesh back:**

| Check | Wrong looks like | Fix |
|---|---|---|
| real-world size (bounds, cm) | a chair 0.9 cm or 9000 cm tall | re-import with scale |
| up axis (longest bounds axis) | a door lying flat | fix in the DCC, re-export |
| pivot (centred / on base / at corner) | a floor prop pivoting from its middle | fix in the DCC — don't compensate on every placed actor |
| collision | the player walks through it | box for crates, convex decomposition for concave shapes |
| lightmap UV channel | dark blotches after a lighting build | only matters with baked lighting |
| Nanite / LODs | a dense non-Nanite mesh with one LOD | Nanite for opaque dense static meshes on desktop/console; classic LODs for translucent / mobile — before anyone decimates LOD0 |
| materials | a Legacy Phong parent, empty slots | third-party packs, below |

Skeletal meshes: confirm the skeleton is the one the user's animations use and that a physics asset
exists.

**Texture acceptance — sRGB and compression:**

| Texture | `SRGB` | `CompressionSettings` |
|---|---|---|
| base colour, emissive | true | `TC_Default` |
| normal | false | `TC_Normalmap` |
| single-channel roughness / metallic / AO / height | false | `TC_Masks` (HDR sources keep `TC_HDR*`) |
| packed ORM / ARM / RMA / MRA / mask | false | `TC_Masks` |

- ORM / ARM = R AO, G roughness, B metallic; RMA and MRA follow their letters; a plain `_Mask` has no
  known order — ask. A packed mask must be wired channel by channel in the material.
- **`bump` is height, not a normal map.**
- **OpenGL vs DirectX normals:** UE expects DirectX (Y−). OpenGL maps (Blender and many free or
  AI-generated sources) render with bumps pushed in — set `bFlipGreenChannel` only after asking where
  the maps came from or looking at a lit surface.
- Changing a texture to data (`SRGB=False`, `TC_Masks`) breaks materials sampling it until their sampler
  type matches (`ue-materials-rendering`, its material-graph-authoring reference).

## Same-named embedded textures silently overwrite each other

FBX and GLB carry textures inside the file, named however the author chose — AI-generated models are
almost always `Color`, `Normal`, `Roughness`, `Metallic`. Import two into one folder and the engine
behaves **asymmetrically**: meshes are deduplicated (`model` → `model_1`), textures are not — the
second file's textures are skipped because the names exist, so every model's material points at the
**first** model's textures, and different UV layouts render scrambled fragments while the import
reports success. **Import each mesh file into its own subfolder** whenever there are two or more mesh
files or the destination already has assets; if textures were reused, re-import into a fresh folder.

## Third-party packs: the materials usually arrive broken

An FBX pack imports "successfully" and renders as red / blue / green candy. That is the normal outcome:
FBX material definitions are Phong, which the engine can't represent, so every material instance is
parented to `FBXLegacyPhongSurfaceMaterial` (a placeholder) and the PBR textures are imported but
**unreferenced**. Nothing in the import result says so. After importing any pack you didn't author:

```python
import unreal
reg = unreal.AssetRegistryHelpers.get_asset_registry()
root = "/Game/Imported"   # the destination you imported into
broken, textures, used = [], [], set()
for data in reg.get_assets_by_path(root, recursive=True):
    asset = data.get_asset()
    if isinstance(asset, unreal.MaterialInstance):
        parent = asset.get_editor_property("parent")
        if parent is None or "Legacy" in parent.get_name():
            broken.append((str(data.package_name), parent.get_name() if parent else "None"))
        for dep in reg.get_dependencies(data.package_name, unreal.AssetRegistryDependencyOptions()) or []:
            used.add(str(dep))
    elif isinstance(asset, unreal.Texture):
        textures.append(str(data.package_name))
print({"broken_materials": broken, "orphan_textures": [t for t in textures if t not in used]})
```

Broken materials mean real materials have to be built (BaseColor / Metallic / Roughness / Normal / AO)
and assigned to the slots — a job of its own; tell the user before they find it in the viewport.
**Material slot names are not a mapping** (Maya exports `blinn2`, `blinn3` …) — assign one set, look at
it, then move on; a guessed mapping looks plausible in the Content Browser and wrong in the game.

## Geometry you generated yourself (OBJ)

Writing an OBJ from a script is a legitimate way to make simple shapes — get the face syntax right or
the import can take the editor down. In `f a/b/c` the slots are **vertex / texcoord / normal**; with
normals but no UVs the middle slot must be empty:

```
vn 0.0 0.0 1.0
f 1//1 2//2 3//3      ← correct: vertex // normal
f 1/1 2/2 3/3         ← wrong: claims UV #1 exists when the file has no vt lines
```

The second form crashed UE 5.5 outright upstream (2026-09-02): the Interchange OBJ translator indexed
an empty UV array and the assertion was fatal — everything unsaved was lost. Indices start at **1**
and must not exceed the `v` / `vt` / `vn` counts; emit `vt` lines if any face references a UV slot;
one `vn` per face corner for flat shading. **If the editor dies during an import, don't resend the same
file** — an identical retry kills it again; inspect the file first.

## `.uasset` files copied in on disk — the registry lags

Packages copied straight into `Content/` (not imported through the editor) aren't necessarily known to
the running editor's asset registry until it rescans those folders (`AssetRegistry.scan_paths_synchronous`).
Until then three readings disagree: a search finds nothing, a mesh lists a material dependency that
"doesn't exist", and the scene renders fine. Don't conclude the import failed — use the assets **by
path**, verify on disk, rescan, and tell the user the index is catching up.

## Packs that demand project settings ("Missing Project Settings")

Some packs (CitySample vehicles and crowds are common) carry an **asset guideline**: "this project needs
virtual textures / 16-bit bone indices / skin cache …". The editor checks it on every load and pops
"Missing Project Settings" per unhappy asset; *Ignore* only silences it until next launch. These are
project-wide settings that apply after a restart (some recompile shaders): tell the user which assets
want them, what skipping costs (wrong rendering, recurring popups) and recommend fixing — they imported
the pack to use it. **Never steer them to the popup's "Remove Guideline" button** — it edits their
asset files to hide the warning while the setting stays wrong.

## Path formats

A search returns a **package path** (`/Game/Art/Textures/wood_normal`); several APIs want the **object
path** (`/Game/Art/Textures/wood_normal.wood_normal`). Append `.` + the asset name when an API refuses
a package path. **Read referencers before moving or deleting anything** — name them and let the user
decide.

## Renaming and moving — always a batch, always a dry list first

- Batch renames / moves (`AssetTools.rename_assets` with a list): the engine loads every referencer of
  the batch once, so ten materials used by the same thirty levels cost one load as a batch and ten one by
  one. Never loop single renames.
- Produce the plan first — per asset: destination, how many referencers, destination taken? — show it,
  then run. On a taken destination the safe default is to move nothing; skip or auto-suffix only when
  the user says so. Read every item back afterwards: an asset not at its destination failed, whatever
  the call claimed.
- Moves leave **redirectors** behind (cleanup below). Levels with external actors (One File Per Actor)
  need a level-aware rename that relocates their external actor packages — don't rename a `World` like
  a plain asset.

## Naming conventions — audit, then batch-rename

Epic's recommended prefixes are the baseline: `T_`, `SM_`, `SK_`, `M_`, `MI_`, `BP_`, `AC_`, `BI_`,
`WBP_`, `ABP_`, `AS_`, `AM_`, `BS_`, `DT_`, `E_`, `F_`, `FXS_` / `FXE_`, `LS_` … An audit can run from
asset-registry data without loading anything.

- For files you are about to import, name them on import instead of auditing afterwards.
- **Classes with no agreed prefix (audio, fonts …) were not checked** — say so, ask the user's
  convention, then audit again.
- **A user's customised prefix replaces Epic's for that class** — audit with it only after confirming,
  and warn that every asset correct under the old prefix will now be listed (`T_Rock` → `TX_T_Rock`).
- A capped listing covers only part of the project — never report a truncated audit as clean. A location
  check with nothing to compare against did not run; say so.
- Feed non-conflicting violations straight into the batch rename (dry list first); list conflicts and ask.

## Dependencies — what breaks, what must come along

- Referencers of a **folder** from outside it: deleting the folder breaks those; moving it is safe
  (redirectors).
- Dependencies of a folder from outside it: the extra baggage a migration must carry.
- References to packages that no longer exist are the "Failed to load" errors on open — report; the fix
  is a human decision.
- **Unreferenced assets are a candidate list, never a delete list** — assets loaded by path from code or
  config are invisible to the registry.

## Migrating to another project

Right-click *Migrate* copies assets plus their dependency closure into another project's `Content`,
preserving folders. Report first: file count, total size, what already exists at the destination
(skipped by default), and plugin content the target can't receive. Unsaved sources need saving first.
It doesn't open or modify the destination project — the user opens it and lets the registry scan;
leftover redirectors are cleaned there.

## Redirectors

Harmless (the engine follows them), so cleanup is optional. List them first with their targets and flag
**broken** ones whose target is gone — those can't be fixed up; deleting them turns "follows a dead link"
into "object not found" for anything still referencing them, so confirm nobody does. Upstream observed
that a real fix-up run on **5.4+ opens a modal report window a human must click** (its default keeps the
redirectors — the user must pick *Delete Unreferenced Redirectors*); warn before running, and if it
times out with nobody clicking, list again instead of repeating. Fix-up saves every rewritten referencer
as-is — referencers with unsaved user edits get committed, so have the user save or revert them first.

## DataTables — read the columns, then change in one batch

Read the columns and their types (enum columns list allowed values) first: column names from Blueprint
structs carry a **hidden GUID suffix**. "All swords +10% attack" = read → compute → one batch of cell
sets; save afterwards. If the table was imported from CSV / JSON, the next reimport overwrites editor
edits — ask whether to edit here or change the source and reimport. Columns belong to the row struct;
composite tables are edited in the parent table that owns the row.

## Auditing texture sizes

Report offending **paths** (and dimensions), not a count — "4 large textures" is not actionable. Loading
every texture is slow on a big project; asset-registry tags answer "which assets are big" without
loading. A full project audit: `ue-performance-optimization`, its diagnosis reference.

## Deleting

- Delete a whole pack as **one batch** (the folder, subfolders included) after showing the user the
  dry list — one garbage-collection pass. Very large folders: split by subfolder.
- **Never loop `EditorAssetLibrary.delete_asset`** in Python or feed search results one at a time — each
  call runs a full GC; on a large level that's seconds per asset and a few hundred assets freeze the
  editor for a quarter of an hour, after which every command times out together. If a delete times out,
  the engine is probably still deleting: don't resend — check the editor is alive, then list the folder.
- Irreversible: name what goes and check referencers first.
