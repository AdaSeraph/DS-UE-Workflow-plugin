"""Export pure GASPALS UEFN_Mannequin Ragdoll/GetUp AnimSequences (GetUp, Flail) as raw FBX from port 8013.

Exports ONLY pure AnimSequence assets (M_Neutral_GetUp_Front, M_Neutral_GetUp_Back, M_Neutral_Flail).
ZERO AnimMontages (*_Montage_*), Blueprints, AnimBlueprints, PhysicsAssets, or AnimModifiers exported!
"""
import json
import os
import unreal

OUT_ROOT = r"D:\AnmationBP\_distill\clean_room_staging\gaspals_ragdoll"
os.makedirs(OUT_ROOT, exist_ok=True)
BASE_ROOT = "/GASPALS/Characters/UEFN_Mannequin/Animations"
INCLUDE_SUBFOLDERS = ("GetUp", "Flail")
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
ar.scan_paths_synchronous([f"{BASE_ROOT}/{sub}" for sub in INCLUDE_SUBFOLDERS], True)

manifest = {"anims": [], "failed": [], "buckets": {}}
for sub in INCLUDE_SUBFOLDERS:
    folder = f"{BASE_ROOT}/{sub}"
    ads = sorted(
        [ad for ad in ar.get_assets_by_path(folder, recursive=True)
         if str(ad.asset_class_path.asset_name) == "AnimSequence"],
        key=lambda a: str(a.asset_name),
    )
    for ad in ads:
        name = str(ad.asset_name)
        pkg = str(ad.package_name)
        if "montage" in name.lower():
            continue
        if not (name.startswith("M_Neutral_GetUp_") or name.startswith("M_Neutral_Flail")):
            continue
        asset = unreal.load_asset(pkg)
        if not isinstance(asset, unreal.AnimSequence):
            continue
        out_f = os.path.join(OUT_ROOT, "anims", sub, f"{name}.fbx")
        if export_fbx(pkg, out_f):
            rm = True if sub == "GetUp" else bool(asset.get_editor_property("enable_root_motion"))
            frl = False if sub == "GetUp" else bool(asset.get_editor_property("force_root_lock"))
            manifest["buckets"][sub] = manifest["buckets"].get(sub, 0) + 1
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
unreal.log(f"[export_raw_gaspals_ragdoll] anims={len(manifest['anims'])} failed={len(manifest['failed'])} buckets={manifest['buckets']}")
if manifest["failed"]:
    raise RuntimeError(f"export_raw_gaspals_ragdoll failed on {len(manifest['failed'])} assets: {manifest['failed'][:10]}")
