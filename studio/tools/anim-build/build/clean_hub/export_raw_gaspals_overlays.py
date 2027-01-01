"""Export pure GASPALS OverlaySystem AnimSequences (BasePoses, OverlayBases, OverlayPoses, AO sweeps) as raw FBX.

ZERO ABP_LayerBlending, ALI_Overlay*, CHT_Overlay*, DA_Overlay*, or AnimModifiers exported!
"""
import json
import os
import unreal

OUT_ROOT = r"D:\AnmationBP\_distill\clean_room_staging\gaspals_overlays"
os.makedirs(OUT_ROOT, exist_ok=True)
ROOT = "/GASPALS/OverlaySystem"

ar = unreal.AssetRegistryHelpers.get_asset_registry()
ar.scan_paths_synchronous([ROOT], True)


def export_fbx(asset_path: str, fbx_path: str) -> bool:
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


manifest = {"anims": [], "failed": []}
for ad in sorted(ar.get_assets_by_path(ROOT, recursive=True), key=lambda a: str(a.package_name)):
    if str(ad.asset_class_path.asset_name) != "AnimSequence":
        continue
    pkg = str(ad.package_name)
    name = str(ad.asset_name)
    if name.endswith("_NoCurves"):
        continue
    rel = pkg[len(ROOT):].strip("/")
    out_f = os.path.join(OUT_ROOT, "anims", rel.replace("/", os.sep) + ".fbx")
    asset = unreal.load_asset(pkg)
    if not isinstance(asset, unreal.AnimSequence):
        continue
    if export_fbx(pkg, out_f):
        manifest["anims"].append({
            "name": name,
            "rel": rel,
            "fbx": out_f,
            "root_motion": bool(asset.get_editor_property("enable_root_motion")),
            "force_root_lock": bool(asset.get_editor_property("force_root_lock")),
            "length": round(float(unreal.AnimationLibrary.get_sequence_length(asset)), 4),
            "additive": str(asset.get_editor_property("additive_anim_type")),
            "folder": os.path.dirname(rel).replace("\\", "/"),
        })
    else:
        manifest["failed"].append(pkg)

with open(os.path.join(OUT_ROOT, "export_manifest.json"), "w", encoding="utf-8") as f:
    json.dump(manifest, f, indent=2)
unreal.log(f"[export_raw_gaspals_overlays] anims={len(manifest['anims'])} failed={len(manifest['failed'])}")
if manifest["failed"]:
    raise RuntimeError(f"export_raw_gaspals_overlays failed on {len(manifest['failed'])} assets: {manifest['failed'][:10]}")
