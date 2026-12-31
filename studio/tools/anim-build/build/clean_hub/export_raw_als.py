"""Export pure ALS V4 Human SkeletalMesh, Props, and AnimSequences as raw FBX files.

ZERO Blueprints, AnimBlueprints, BlendSpaces, Montages, or Bow_AnimBP exported!
"""
import json
import os
import unreal

OUT_ROOT = r"D:\AnmationBP\_distill\clean_room_staging\als"
os.makedirs(OUT_ROOT, exist_ok=True)
SRC_BASE = "/Game/AdvancedLocomotionV4/CharacterAssets/MannequinSkeleton/AnimationExamples"
ANIM_MAN = "/Game/AdvancedLocomotionV4/CharacterAssets/MannequinSkeleton/Meshes/AnimMan"

SEQ_RELS = [
    "Base/BasePoses/ALS_N_Pose",
    "Base/BasePoses/ALS_CLF_Pose",
    "Base/Locomotion/ALS_N_Walk_F",
    "Base/Locomotion/ALS_N_Walk_B",
    "Base/Locomotion/ALS_N_Walk_LF",
    "Base/Locomotion/ALS_N_Walk_LB",
    "Base/Locomotion/ALS_N_Walk_RF",
    "Base/Locomotion/ALS_N_Walk_RB",
    "Base/Locomotion/ALS_N_Run_F",
    "Base/Locomotion/ALS_N_Run_B",
    "Base/Locomotion/ALS_N_Run_LF",
    "Base/Locomotion/ALS_N_Run_LB",
    "Base/Locomotion/ALS_N_Run_RF",
    "Base/Locomotion/ALS_N_Run_RB",
    "Base/Locomotion/ALS_N_Sprint_F",
    "Base/Locomotion/ALS_N_Sprint_F_Impulse",
    "Base/Locomotion/ALS_N_WalkPose_F",
    "Base/Locomotion/ALS_N_WalkPose_L",
    "Base/Locomotion/ALS_N_WalkPose_R",
    "Base/Locomotion/ALS_N_RunPose_F",
    "Base/Locomotion/ALS_N_RunPose_L",
    "Base/Locomotion/ALS_N_RunPose_R",
    "Base/Locomotion/ALS_CLF_WalkPose",
    "Base/Locomotion/ALS_CLF_Walk_F",
    "Base/Locomotion/ALS_CLF_Walk_B",
    "Base/Locomotion/ALS_CLF_Walk_L",
    "Base/Locomotion/ALS_CLF_Walk_R",
    "Base/Locomotion/ALS_CRF_Walk_L",
    "Base/Locomotion/ALS_CRF_Walk_R",
    "Base/TurnInPlace/ALS_N_TurnIP_L90",
    "Base/TurnInPlace/ALS_N_TurnIP_R90",
    "Base/TurnInPlace/ALS_N_TurnIP_L180",
    "Base/TurnInPlace/ALS_N_TurnIP_R180",
    "Base/TurnInPlace/ALS_CLF_TurnIP_L90",
    "Base/TurnInPlace/ALS_CLF_TurnIP_R90",
    "Base/TurnInPlace/ALS_CLF_TurnIP_L180",
    "Base/TurnInPlace/ALS_CLF_TurnIP_R180",
    "Base/TurnInPlace/ALS_N_Rotate_L90",
    "Base/TurnInPlace/ALS_N_Rotate_R90",
    "Base/TurnInPlace/ALS_CLF_Rotate_L90",
    "Base/TurnInPlace/ALS_CLF_Rotate_R90",
    "Base/Transitions/ALS_N_Stop_L_Down",
    "Base/Transitions/ALS_N_Stop_R_Down",
    "Base/Transitions/ALS_N_to_CLF",
    "Base/Transitions/ALS_CLF_to_N",
    "Base/Transitions/ALS_N_Transition_L",
    "Base/Transitions/ALS_N_Transition_R",
    "Base/Locomotion/Detail/ALS_N_LeanPose_0",
    "Base/Locomotion/Detail/ALS_N_LeanPose_F",
    "Base/Locomotion/Detail/ALS_N_LeanPose_B",
    "Base/Locomotion/Detail/ALS_N_LeanPose_L",
    "Base/Locomotion/Detail/ALS_N_LeanPose_R",
    "Base/Locomotion/Detail/ALS_N_LocoDetail_Accel_F",
    "Base/Locomotion/Detail/ALS_N_LocoDetail_Accel_B",
    "Base/Locomotion/Detail/ALS_N_LocoDetail_Accel_L",
    "Base/Locomotion/Detail/ALS_N_LocoDetail_Accel_R",
    "Base/InAir/ALS_N_JumpWalk_LF",
    "Base/InAir/ALS_N_JumpWalk_RF",
    "Base/InAir/ALS_N_JumpRun_LF",
    "Base/InAir/ALS_N_JumpRun_RF",
    "Base/InAir/ALS_N_JumpLoop",
    "Base/InAir/ALS_N_FallLoop",
    "Base/InAir/ALS_N_FallLoop_Fast",
    "Base/InAir/ALS_Flail",
    "Base/InAir/ALS_N_Land_Light",
    "Base/InAir/ALS_N_Land_Heavy",
    "Base/InAir/ALS_N_Land_Light_Additive",
    "Base/InAir/ALS_N_Land_Heavy_Additive",
    "Base/InAir/Detail/ALS_N_Falling_LeanPose_0",
    "Base/InAir/Detail/ALS_N_Falling_LeanPose_F",
    "Base/InAir/Detail/ALS_N_Falling_LeanPose_B",
    "Base/InAir/Detail/ALS_N_Falling_LeanPose_L",
    "Base/InAir/Detail/ALS_N_Falling_LeanPose_R",
    "AimOffsets/ALS_N_Look_D_Sweep",
    "AimOffsets/ALS_N_Look_F_Sweep",
    "AimOffsets/ALS_N_Look_U_Sweep",
    "Actions/ALS_N_LandRoll_F",
    "Actions/ALS_N_Mantle_1m_RH",
    "Actions/ALS_N_Mantle_1m_LH",
    "Actions/ALS_N_Mantle_2m",
    "Actions/ALS_CLF_GetUp_Back",
    "Actions/ALS_CLF_GetUp_Front",
    "Overlay/Shared/ALS_N_SecondaryMotion",
    "Overlay/StanceVariations/ALS_StanceVariation_Normal",
    "Overlay/StanceVariations/ALS_StanceVariation_Masculine",
    "Overlay/StanceVariations/ALS_StanceVariation_Feminine",
    "Overlay/StanceVariations/ALS_StanceVariation_Injured",
    "Overlay/StanceVariations/ALS_StanceVariation_HandsTied",
    "Overlay/M4A1/ALS_Props_M4A1_Poses",
    "Overlay/M4A1/ALS_Props_M4A1_Aim_Sweep",
    "Overlay/M4A1/ALS_Props_M4A1_Aim_Sweep_Crouched",
    "Overlay/M4A1/ALS_Props_M4A1_Run_F_Arms",
    "Overlay/M4A1/ALS_Props_M4A1_Sprint_F_Arms",
    "Overlay/Pistol/ALS_Props_Pistol_1H_Poses",
    "Overlay/Pistol/ALS_Props_Pistol_1H_Aim_Sweep",
    "Overlay/Pistol/ALS_Props_Pistol_1H_Aim_Sweep_Crouched",
    "Overlay/Pistol/ALS_Props_Pistol_2H_Poses",
    "Overlay/Pistol/ALS_Props_Pistol_2H_Aim_Sweep",
    "Overlay/Pistol/ALS_Props_Pistol_2H_Aim_Sweep_Crouched",
    "Overlay/Bow/ALS_Props_Bow_Poses",
    "Overlay/Bow/ALS_Props_Bow_Aim_Sweep",
    "Overlay/Bow/ALS_Props_Bow_Aim_Sweep_Crouched",
    "Overlay/Torch/ALS_Props_Torch_Poses",
    "Overlay/Torch/ALS_Props_Torch_Aim_Sweep",
    "Overlay/Torch/ALS_Props_Torch_Aim_Sweep_Crouched",
    "Overlay/Binoculars/ALS_Props_Binoculars_Poses",
    "Overlay/Binoculars/ALS_Props_Binoculars_Aim_Sweep",
    "Overlay/Binoculars/ALS_Props_Binoculars_Aim_Sweep_Crouched",
    "Overlay/Box/ALS_Props_Box_Poses",
    "Overlay/Barrel/ALS_Props_Barrel_Poses",
]

PROPS = [
    ("M4A1", "/Game/AdvancedLocomotionV4/Props/Meshes/M4A1", "skeletal"),
    ("M9", "/Game/AdvancedLocomotionV4/Props/Meshes/M9", "skeletal"),
    ("Bow", "/Game/AdvancedLocomotionV4/Props/Meshes/Bow", "skeletal"),
    ("Torch", "/Game/AdvancedLocomotionV4/Props/Meshes/Torch", "static"),
    ("Binoculars", "/Game/AdvancedLocomotionV4/Props/Meshes/Binoculars", "static"),
    ("Box", "/Game/AdvancedLocomotionV4/Props/Meshes/Box", "static"),
    ("Barrel", "/Game/AdvancedLocomotionV4/Props/Meshes/Barrel", "static"),
]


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


ar = unreal.AssetRegistryHelpers.get_asset_registry()
ar.scan_paths_synchronous([
    SRC_BASE,
    "/Game/AdvancedLocomotionV4/CharacterAssets",
    "/Game/AdvancedLocomotionV4/Props",
], True)

UEFN_STAGING = r"D:\AnmationBP\_distill\clean_room_staging\uefn"
SUPPLIED_SLIDE_DIR = r"D:\AnmationBP\_distill\supplied\fbx"
manifest = {
    "mesh": None,
    "skeleton": "/Game/AdvancedLocomotionV4/CharacterAssets/MannequinSkeleton/ALS_Mannequin_Skeleton",
    "props": [],
    "anims": [],
    "failed": [],
    "slide_retarget_sources": {
        "uefn_mesh_fbx": os.path.join(UEFN_STAGING, "meshes", "SKM_UEFN_Mannequin.fbx"),
        "uefn_slide_dirs": [os.path.join(UEFN_STAGING, "anims", "Slide"), SUPPLIED_SLIDE_DIR],
    },
}

mesh_out = os.path.join(OUT_ROOT, "meshes", "SKM_AnimMan.fbx")
if export_fbx(ANIM_MAN, mesh_out):
    manifest["mesh"] = mesh_out
else:
    manifest["failed"].append(ANIM_MAN)

for pname, ppath, kind in PROPS:
    out_p = os.path.join(OUT_ROOT, "props", f"{pname}.fbx")
    if export_fbx(ppath, out_p):
        manifest["props"].append({"name": pname, "kind": kind, "fbx": out_p})
    else:
        manifest["failed"].append(ppath)

for rel in SEQ_RELS:
    name = rel.rsplit("/", 1)[-1]
    ap = f"{SRC_BASE}/{rel}"
    asset = unreal.load_asset(ap)
    if not isinstance(asset, unreal.AnimSequence):
        manifest["failed"].append(ap)
        continue
    out_f = os.path.join(OUT_ROOT, "anims", f"{name}.fbx")
    if export_fbx(ap, out_f):
        manifest["anims"].append({
            "name": name,
            "fbx": out_f,
            "rel": rel,
            "root_motion": bool(asset.get_editor_property("enable_root_motion")),
            "force_root_lock": bool(asset.get_editor_property("force_root_lock")),
            "length": round(float(unreal.AnimationLibrary.get_sequence_length(asset)), 4),
            "additive": str(asset.get_editor_property("additive_anim_type")),
        })
    else:
        manifest["failed"].append(ap)

mpath = os.path.join(OUT_ROOT, "export_manifest.json")
with open(mpath, "w", encoding="utf-8") as f:
    json.dump(manifest, f, indent=2)
unreal.log(f"[export_raw_als] mesh={bool(manifest['mesh'])} props={len(manifest['props'])} anims={len(manifest['anims'])} failed={len(manifest['failed'])}")
if manifest["failed"]:
    raise RuntimeError(f"export_raw_als failed on {len(manifest['failed'])} assets: {manifest['failed'][:10]}")
