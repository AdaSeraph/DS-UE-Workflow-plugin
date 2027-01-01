"""Live MCP introspection of GASPALS via AnimLoco T0/T3a/T3b/T4/T5/T6 toolsets.

Runs inside the UE 5.8 editor on port 8013 via run_editor.py.
Inspects:
- T0: toolset registration check + skeleton asset profiling (SK_UEFN_Mannequin)
- T3a/T3b: MotionMatching, PoseSearch schemas/DBs, ChooserTable summary
- T4: ALI_OverlayBase / ALI_OverlayPose + ABP_SandboxCharacter linked layer nodes
- T5: ABP_LayerBlending layering graph, list_overlay_states, check_leg_isolation on Pose_* clips
- T6: Weapon prop sockets (M4A1, M9, Bow) + AnimSequence counts
"""

import json
import os
import unreal

P = PARAMS
OUT_PATH = P["out_path"]
os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)

ar = unreal.AssetRegistryHelpers.get_asset_registry()
GL = unreal.AnimBuildGraphLibrary

# Verify AnimLoco toolsets are online
toolset_names = [
    "AnimLocoProjectTools",
    "AnimLocoSkeletonAssetsTools",
    "AnimLocoAnimGraphTools",
    "AnimLocoChooserPoseSearchTools",
    "AnimLocoLinkedLayerTools",
    "AnimLocoLayeringTools",
    "AnimLocoHybridOverlayTools",
    "AnimLocoGaspCoreTools",
    "AnimLocoTraversalTools",
    "AnimLocoVerifyTools",
]
toolsets_online = {name: hasattr(unreal, name) for name in toolset_names}

def safe_call(fn, *args, **kwargs):
    try:
        res = fn(*args, **kwargs)
        return json.loads(res) if isinstance(res, str) else res
    except Exception as exc:
        return {"ok": False, "error": str(exc)}

# T0: Skeleton profile
skel_path = "/GASPALS/Characters/UEFN_Mannequin/Meshes/SK_UEFN_Mannequin"
t0_profile = safe_call(unreal.AnimLocoSkeletonAssetsTools.get_skeleton_profile, skel_path) if toolsets_online["AnimLocoSkeletonAssetsTools"] else {}

# T3a/T3b: Discover PoseSearch & Choosers & BlendSpaces under /GASPALS
ps_schemas, ps_dbs, choosers, interfaces, abps = [], [], [], [], []
for ad in ar.get_assets_by_path("/GASPALS", recursive=True):
    cls = str(ad.asset_class_path.asset_name)
    pkg = str(ad.package_name)
    if cls == "PoseSearchSchema":
        ps_schemas.append(pkg)
    elif cls == "PoseSearchDatabase":
        ps_dbs.append(pkg)
    elif cls == "ChooserTable":
        choosers.append(pkg)
    elif cls == "AnimBlueprint":
        if "ALI_" in pkg:
            interfaces.append(pkg)
        abps.append(pkg)

# T3b: Inspect CHT_PoseSearchDatabases, CHT_OverlayBases, CHT_OverlayPoses
t3_abp_nodes = []
main_abp = unreal.load_asset("/GASPALS/Blueprints/ABP_SandboxCharacter")
if main_abp:
    t3_abp_nodes = sorted({nd.get_class().get_name() for nd in (GL.list_graph_nodes(main_abp) or [])})

# T4/T5: Layering & Overlay inspection
t5_layer_blending = safe_call(unreal.AnimLocoLayeringTools.inspect_layering, "/GASPALS/OverlaySystem/ABP_LayerBlending") if toolsets_online["AnimLocoLayeringTools"] else {}
t5_overlay_states = safe_call(unreal.AnimLocoLayeringTools.list_overlay_states, ["/GASPALS"]) if toolsets_online["AnimLocoLayeringTools"] else {}

sample_poses = [
    "/GASPALS/OverlaySystem/Overlays/Poses/Rifle/Pose_Rifle_Stand_Aim_Idle",
    "/GASPALS/OverlaySystem/Overlays/Poses/Rifle/Pose_Rifle_Crouch_Aim",
    "/GASPALS/OverlaySystem/Overlays/Poses/Pistol1H/Pose_Pistol1H_Stand_Aim_Idle",
    "/GASPALS/OverlaySystem/Overlays/Poses/Pistol2H/Pose_Pistol2H_Stand_Aim_Idle",
    "/GASPALS/OverlaySystem/Overlays/Poses/Bow/Pose_Bow_Stand_Aim_Idle",
    "/GASPALS/OverlaySystem/Overlays/Poses/Torch/Pose_Torch_Stand_Aim_Idle",
    "/GASPALS/OverlaySystem/Overlays/Poses/Binoculars/Pose_Binoculars_Stand_Aim_Idle",
]
t5_leg_isolation = safe_call(unreal.AnimLocoLayeringTools.check_leg_isolation, sample_poses) if toolsets_online["AnimLocoLayeringTools"] else {}

# T5b: Inspect ABP_Overlay_Rifle overrides
t5_rifle_ov = safe_call(unreal.AnimLocoHybridOverlayTools.dump_anim_blueprint_asset_overrides, "/GASPALS/OverlaySystem/Overlays/Poses/Rifle/ABP_Overlay_Rifle") if toolsets_online["AnimLocoHybridOverlayTools"] else {}

# T6: Inspect prop meshes and sockets (M4A1, M9, Bow, Torch, Binoculars, Box, Barrel)
prop_info = {}
for ad in sorted(ar.get_assets_by_path("/GASPALS/OverlaySystem/Props/Meshes", recursive=True), key=lambda x: str(x.package_name)):
    cls = str(ad.asset_class_path.asset_name)
    pkg = str(ad.package_name)
    if cls not in ("SkeletalMesh", "StaticMesh"):
        continue
    asset = unreal.load_asset(pkg)
    sockets = []
    if asset and cls == "SkeletalMesh":
        try:
            for i in range(int(asset.num_sockets())):
                sk = asset.get_socket_by_index(i)
                if sk:
                    sockets.append({
                        "name": str(sk.socket_name),
                        "bone": str(sk.bone_name),
                        "loc": [round(float(sk.relative_location.x), 3), round(float(sk.relative_location.y), 3), round(float(sk.relative_location.z), 3)],
                        "rot": [round(float(sk.relative_rotation.pitch), 3), round(float(sk.relative_rotation.yaw), 3), round(float(sk.relative_rotation.roll), 3)],
                    })
        except Exception as exc:
            sockets.append({"error": str(exc)})
    elif asset and cls == "StaticMesh":
        try:
            for s in (asset.get_sockets_by_tag("") or []):
                sockets.append({"name": str(s.socket_name)})
        except Exception:
            pass
    prop_info[pkg] = {"class": cls, "sockets": sockets}

# Inspect SKM_UEFN_Mannequin weapon sockets
skm_sockets = []
skm = unreal.load_asset("/GASPALS/Characters/UEFN_Mannequin/Meshes/SKM_UEFN_Mannequin")
if skm:
    for i in range(int(skm.num_sockets())):
        sk = skm.get_socket_by_index(i)
        if sk:
            skm_sockets.append({
                "name": str(sk.socket_name),
                "bone": str(sk.bone_name),
                "loc": [round(float(sk.relative_location.x), 3), round(float(sk.relative_location.y), 3), round(float(sk.relative_location.z), 3)],
            })

# Also dump CHT_OverlayPoses & CHT_OverlayBases metadata safely
cht_info = {}
for cp in ("/GASPALS/OverlaySystem/CHT_OverlayBases", "/GASPALS/OverlaySystem/CHT_OverlayPoses", "/GASPALS/Characters/UEFN_Mannequin/Animations/MotionMatchingData/CHT_PoseSearchDatabases"):
    obj = unreal.load_asset(cp)
    if obj:
        cht_info[cp] = {"class": obj.get_class().get_name(), "loaded": True}

# Inspect Overlay Pose sequence curves + inventory per folder
overlay_pose_assets = {}
for ad in sorted(ar.get_assets_by_path("/GASPALS/OverlaySystem/Overlays/Poses", recursive=True), key=lambda x: str(x.package_name)):
    cls = str(ad.asset_class_path.asset_name)
    pkg = str(ad.package_name)
    if cls == "AnimSequence":
        folder = pkg.rsplit("/", 2)[-2]
        overlay_pose_assets.setdefault(folder, []).append(pkg)

# Inspect Overlay Base style sequence inventory
overlay_base_assets = {}
for ad in sorted(ar.get_assets_by_path("/GASPALS/OverlaySystem/Overlays/Bases", recursive=True), key=lambda x: str(x.package_name)):
    cls = str(ad.asset_class_path.asset_name)
    pkg = str(ad.package_name)
    if cls == "AnimSequence":
        folder = pkg.rsplit("/", 2)[-2]
        overlay_base_assets.setdefault(folder, []).append(pkg)

# Inspect DefaultLevel actors summary (PlayerStart, slopes, traversable blocks)
les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
cur_world = ues.get_editor_world()
if cur_world and "DefaultLevel" not in cur_world.get_path_name():
    les.load_level("/GASPALS/Levels/DefaultLevel")
trav_blocks = []
for a in unreal.EditorLevelLibrary.get_all_level_actors():
    lbl = str(a.get_actor_label())
    cls = str(a.get_class().get_name())
    if "Traversable" in lbl or "Traversable" in cls:
        orig, ext = a.get_actor_bounds(True)
        trav_blocks.append({
            "label": lbl,
            "class": cls,
            "orig": [round(orig.x, 1), round(orig.y, 1), round(orig.z, 1)],
            "ext": [round(ext.x, 1), round(ext.y, 1), round(ext.z, 1)],
            "height": round(ext.z * 2.0, 1),
            "top_z": round(orig.z + ext.z, 1),
        })

# Check Rifle Pose_Rifle_Stand_Aim_Idle curve names & values
rifle_curves = {}
r_anim = unreal.load_asset("/GASPALS/OverlaySystem/Overlays/Poses/Rifle/Pose_Rifle_Stand_Aim_Idle")
if isinstance(r_anim, unreal.AnimSequence):
    for cn in unreal.AnimationLibrary.get_animation_curve_names(r_anim, unreal.RawCurveTrackTypes.RCT_FLOAT):
        _, vals = unreal.AnimationLibrary.get_float_keys(r_anim, cn)
        if vals:
            rifle_curves[str(cn)] = round(float(vals[0]), 4)

report = {
    "toolsets_online": toolsets_online,
    "all_toolsets_online": all(toolsets_online.values()),
    "t0_skeleton_morphology": (t0_profile.get("data") or {}).get("morphology") if isinstance(t0_profile, dict) else None,
    "gaspals_counts": {
        "pose_search_schemas": len(ps_schemas),
        "pose_search_databases": len(ps_dbs),
        "choosers": len(choosers),
        "anim_layer_interfaces": len(interfaces),
        "anim_blueprints": len(abps),
    },
    "pose_search_schemas": sorted(ps_schemas),
    "choosers": sorted(choosers),
    "interfaces": sorted(interfaces),
    "main_abp_node_classes": t3_abp_nodes,
    "t5_overlay_abp_count": (t5_overlay_states.get("data") or {}).get("overlay_abp_count") if isinstance(t5_overlay_states, dict) else None,
    "t5_leg_isolation": t5_leg_isolation,
    "t5_layer_blending_ok": t5_layer_blending.get("ok") if isinstance(t5_layer_blending, dict) else False,
    "t5_rifle_overrides": t5_rifle_ov,
    "rifle_curves": rifle_curves,
    "props": prop_info,
    "skm_sockets": skm_sockets,
    "cht_info": cht_info,
    "overlay_pose_folders": {k: len(v) for k, v in sorted(overlay_pose_assets.items())},
    "overlay_pose_assets": overlay_pose_assets,
    "overlay_base_assets": overlay_base_assets,
    "traversable_blocks_count": len(trav_blocks),
    "traversable_blocks_sample": sorted(trav_blocks, key=lambda b: b["height"])[:25],
}

with open(OUT_PATH, "w", encoding="utf-8") as f:
    json.dump(report, f, indent=2, ensure_ascii=False)

print(json.dumps({
    "ok": True,
    "out_path": OUT_PATH,
    "all_toolsets_online": report["all_toolsets_online"],
    "missing_toolsets": [k for k, v in toolsets_online.items() if not v],
    "counts": report["gaspals_counts"],
    "overlay_pose_folders": report["overlay_pose_folders"],
    "overlay_base_folders": {k: len(v) for k, v in sorted(overlay_base_assets.items())},
    "traversable_blocks_count": len(trav_blocks),
    "props_with_sockets": {k.rsplit("/", 1)[-1]: [s.get("name") for s in v["sockets"]] for k, v in prop_info.items()},
    "skm_sockets": [s["name"] for s in skm_sockets],
}))
