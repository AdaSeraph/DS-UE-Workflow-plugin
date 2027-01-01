"""Export curated pure UEFN Human SkeletalMesh and Neutral AnimSequences as raw FBX files.

ZERO Blueprints, AnimBlueprints, Choosers, PoseSearchDatabases/Schemas, or BlendSpaces exported!
"""
import json
import os
import re
import unreal

OUT_ROOT = r"D:\AnmationBP\_distill\clean_room_staging\uefn"
os.makedirs(OUT_ROOT, exist_ok=True)
UEFN_MESH = "/Game/Characters/UEFN_Mannequin/Meshes/SKM_UEFN_Mannequin"
ANIM_ROOT = "/Game/Characters/UEFN_Mannequin/Animations"

INCLUDE_SUBFOLDERS = ("Idle", "Walk", "Run", "Sprint", "Crouch", "Jump", "Traversal", "Slide", "Turn", "AimOffset")
_PARAMS = globals().get("PARAMS") or {}
SKIP_EXISTING = bool(_PARAMS.get("skip_existing", False))


def export_fbx(asset_path: str, fbx_path: str) -> bool:
    if SKIP_EXISTING and os.path.isfile(fbx_path):
        return True
    os.makedirs(os.path.dirname(fbx_path), exist_ok=True)
    asset = unreal.load_asset(asset_path)
    if not asset:
        return False
    task = unreal.AssetExportTask()
    task.object = asset
    task.filename = fbx_path
    task.selected = False
    task.replace_identical = True
    task.prompt = False
    task.automated = True
    opt = unreal.FbxExportOption()
    opt.fbx_export_compatibility = unreal.FbxExportCompatibility.FBX_2020
    opt.export_local_time = True
    opt.export_morph_targets = False
    opt.export_preview_mesh = False
    opt.level_of_detail = False
    opt.collision = False
    task.options = opt
    return bool(unreal.Exporter.run_asset_export_task(task)) and os.path.isfile(fbx_path)


ar = unreal.AssetRegistryHelpers.get_asset_registry()
ar.scan_paths_synchronous([ANIM_ROOT], True)

selected = []
seen_pkgs = set()
bucket_counts = {}
for sub in INCLUDE_SUBFOLDERS:
    folder = f"{ANIM_ROOT}/{sub}"
    ads = sorted(
        [ad for ad in ar.get_assets_by_path(folder, recursive=True)
         if str(ad.asset_class_path.asset_name) == "AnimSequence"],
        key=lambda a: str(a.asset_name),
    )
    for ad in ads:
        name = str(ad.asset_name)
        pkg = str(ad.package_name)
        if pkg in seen_pkgs:
            continue
        if any(bad in name for bad in ("_Old", "Break", "POI", "Shove", "Takedown")):
            continue
        is_neutral = name.startswith("M_Neutral_")
        is_relaxed_trav = (sub == "Traversal" and name.startswith("M_Relaxed_Traversal_"))
        is_relaxed_slide = (sub == "Slide" and name.startswith("M_Relaxed_Slide_"))
        is_breath = (sub == "Idle" and name == "M_Additive_Stand_Breath")
        if not (is_neutral or is_relaxed_trav or is_relaxed_slide or is_breath):
            continue
        keep = True
        if keep:
            seen_pkgs.add(pkg)
            bucket_counts[sub] = bucket_counts.get(sub, 0) + 1
            selected.append((sub, name, pkg))

# Guarantee critical traversal, jump/fall, stops, and stand/crouch idle clips are included
manifest = {"mesh": None, "anims": [], "failed": [], "buckets": bucket_counts}
mesh_out = os.path.join(OUT_ROOT, "meshes", "SKM_UEFN_Mannequin.fbx")
if export_fbx(UEFN_MESH, mesh_out):
    manifest["mesh"] = mesh_out
else:
    manifest["failed"].append(UEFN_MESH)

for sub, name, pkg in selected:
    asset = unreal.load_asset(pkg)
    if not isinstance(asset, unreal.AnimSequence):
        manifest["failed"].append(pkg)
        continue
    out_f = os.path.join(OUT_ROOT, "anims", sub, f"{name}.fbx")
    if export_fbx(pkg, out_f):
        rm = bool(asset.get_editor_property("enable_root_motion"))
        frl = bool(asset.get_editor_property("force_root_lock"))
        if "land_roll" in name.lower() or sub == "Traversal" or re.search(r"(Hurdle|Vault|Mantle|Climb)", name, re.I):
            rm = True
            frl = False
        manifest["anims"].append({
            "name": name,
            "subfolder": sub,
            "fbx": out_f,
            "root_motion": rm,
            "force_root_lock": frl,
            "length": round(float(unreal.AnimationLibrary.get_sequence_length(asset)), 4),
            "additive": str(asset.get_editor_property("additive_anim_type")),
        })
    else:
        manifest["failed"].append(pkg)

with open(os.path.join(OUT_ROOT, "export_manifest.json"), "w", encoding="utf-8") as f:
    json.dump(manifest, f, indent=2)
unreal.log(f"[export_raw_uefn] mesh={bool(manifest['mesh'])} anims={len(manifest['anims'])} failed={len(manifest['failed'])} buckets={bucket_counts}")
