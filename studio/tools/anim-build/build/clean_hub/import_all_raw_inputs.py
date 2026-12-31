"""Import all pure clean-room RawInputs into AnimDistillCleanHub (port 8017):

1. Human/ALS: SK_ALS_Mannequin + SKM_AnimMan + pure PBR materials + pure AnimSequences
   + IK-Retargeted UEFN Slide FBXs onto SKM_AnimMan (/Game/RawInputs/Human/ALS/Slide/AS_Slide_*)
   + pure weapon/prop meshes (M4A1, M9, Bow, Torch, Binoculars, Box, Barrel).
2. Human/UEFN: SK_UEFN_Mannequin + SKM_UEFN_Mannequin + pure PBR material + full Neutral
   locomotion/crouch/jump/traversal/slide/aimoffset AnimSequences.
3. Human/UEFN_Overlays: pure GASPALS OverlaySystem BasePoses, OverlayBases, OverlayPoses, AO sweeps.
4. Dog (/Game/RawInputs/Dog/): synthesized non-standard-bone SK_CleanDog + SKM_CleanDog + expanded
   30Hz keyframed AnimSequences (or --external-dog-dir FBXs when provided!).
5. Fish (/Game/RawInputs/Fish/): synthesized non-standard-bone SK_CleanFish + SKM_CleanFish + 13 real
   30Hz keyframed 3D-swimming AnimSequences (or --external-fish-dir FBXs when provided!).

ZERO Blueprints, AnimBlueprints, AnimLayerInterfaces, WidgetBlueprints, ChooserTables,
PoseSearchSchemas/Databases/NormalizationSets, BlendSpaces, IKRigs, IKRetargeters, or AnimMontages!
"""
import json
import os
import re
import sys
import unreal

P = PARAMS
CR = unreal.AnimLocoCleanRoomLibrary
EA = unreal.EditorAssetLibrary

STAGING = P.get("staging_root", r"D:\AnmationBP\_distill\clean_room_staging")
SLIDE_FBX_DIR = P.get("slide_fbx_dir", r"D:\AnmationBP\_distill\supplied\fbx")
SYNTH_DIR = P.get("synth_dir", r"D:\AnmationBP\AnimDistillCleanHub\SyntheticManifests")
EXT_DOG_DIR = P.get("external_dog_dir") or ""
EXT_FISH_DIR = P.get("external_fish_dir") or ""

FORBIDDEN_PATH_TOKENS = ("/Game/AdvancedLocomotionV4", "/GASPALS", "/Game/Blueprints", "/Game/Characters/UEFN_Mannequin")
FORBIDDEN_RAW_CLASSES = {
    "Blueprint", "AnimBlueprint", "AnimLayerInterface", "WidgetBlueprint",
    "ChooserTable", "PoseSearchSchema", "PoseSearchDatabase", "PoseSearchNormalizationSet",
    "BlendSpace", "BlendSpace1D", "AimOffsetBlendSpace", "AimOffsetBlendSpace1D",
    "AnimMontage", "IKRigDefinition", "IKRetargeter",
}

results = {"human_als": {}, "human_uefn": {}, "human_overlays": {}, "human_ragdoll": {}, "dog": {}, "fish": {}}


def assert_clean_dest(dest_path: str):
    norm = dest_path.replace("\\", "/")
    if not norm.startswith("/Game/RawInputs/"):
        raise RuntimeError(f"Clean-room violation: destination must reside under /Game/RawInputs/, got {dest_path}")
    for bad in FORBIDDEN_PATH_TOKENS:
        if bad in norm:
            raise RuntimeError(f"Clean-room violation: forbidden path token {bad} in {dest_path}")


def make_mat(pkg, name, rgba, rough=0.55, metal=0.0, opacity=1.0):
    assert_clean_dest(pkg)
    res = json.loads(CR.create_clean_material(pkg, name, unreal.LinearColor(*rgba), rough, metal, opacity))
    if not res.get("ok"):
        raise RuntimeError(f"create_clean_material failed for {pkg}/{name}: {res}")
    return f"{pkg}/{name}"


def apply_mat_to_mesh(mesh_path, mat_path):
    mesh = unreal.load_asset(mesh_path)
    mat = unreal.load_asset(mat_path)
    if not mesh or not mat:
        return
    if isinstance(mesh, unreal.SkeletalMesh):
        mats = list(mesh.get_editor_property("materials") or [])
        for sm in mats:
            sm.set_editor_property("material_interface", mat)
        mesh.set_editor_property("materials", mats)
        mesh.set_editor_property("post_process_anim_blueprint", None)
    elif isinstance(mesh, unreal.StaticMesh):
        for i in range(max(1, len(mesh.get_editor_property("static_materials") or []))):
            mesh.set_material(i, mat)
    EA.save_asset(mesh_path, only_if_is_dirty=False)


def batch_import(items, chunk_size=25):
    for it in items:
        assert_clean_dest(it["dest_path"])
    ok_n, fail_n, fails = 0, 0, []
    for i in range(0, len(items), chunk_size):
        chunk = items[i:i + chunk_size]
        res = json.loads(CR.import_raw_fbx_batch(json.dumps({"items": chunk})))
        ok_n += int(res.get("ok_count", 0))
        fail_n += int(res.get("fail_count", 0))
        for r in res.get("results", []):
            if not r.get("ok"):
                fails.append(r)
    return {"ok_count": ok_n, "fail_count": fail_n, "fails": fails[:20]}


def find_imported_skel(folder, preferred_substr=""):
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    cands = [str(ad.package_name) for ad in ar.get_assets_by_path(folder, recursive=True)
             if str(ad.asset_class_path.asset_name) == "Skeleton"]
    if preferred_substr:
        for c in cands:
            if preferred_substr.lower() in c.lower():
                return c
    return cands[0] if cands else ""


def set_anim_rm_by_kinematics(seq_path, root_motion_hint=None):
    assert_clean_dest(seq_path)
    seq = unreal.load_asset(seq_path)
    if not isinstance(seq, unreal.AnimSequence):
        return
    if root_motion_hint is None:
        # Pure kinematic root-motion detection: check if root travels > 6 cm
        opts = unreal.AnimPoseEvaluationOptions()
        opts.set_editor_property("extract_root_motion", False)
        opts.set_editor_property("incorporate_root_motion_into_pose", True)
        opts.set_editor_property("should_retarget", False)
        L = float(unreal.AnimationLibrary.get_sequence_length(seq))
        rname = "root"
        try:
            p0 = unreal.AnimPoseExtensions.get_anim_pose_at_time(seq, 0.0, opts)
            bnames = [str(b) for b in unreal.AnimPoseExtensions.get_bone_names(p0)]
            rname = bnames[0] if bnames else "root"
            t0 = unreal.AnimPoseExtensions.get_bone_pose(p0, rname, unreal.AnimPoseSpaces.WORLD).translation
            p1 = unreal.AnimPoseExtensions.get_anim_pose_at_time(seq, L, opts)
            t1 = unreal.AnimPoseExtensions.get_bone_pose(p1, rname, unreal.AnimPoseSpaces.WORLD).translation
            dist = ((t1.x - t0.x) ** 2 + (t1.y - t0.y) ** 2 + (t1.z - t0.z) ** 2) ** 0.5
            root_motion_hint = dist > 6.0
        except Exception:
            root_motion_hint = False
    seq.set_editor_property("enable_root_motion", bool(root_motion_hint))
    seq.set_editor_property("force_root_lock", not bool(root_motion_hint))
    CR.sanitize_raw_asset(seq_path)
    EA.save_asset(seq_path, only_if_is_dirty=False)


def validate_slide_pose_elevation(seq_path: str) -> dict:
    """Verify retargeted ALS Slide AnimSequences have physically valid pelvis/foot Z (zero 500 cm explosion)."""
    seq = unreal.load_asset(seq_path)
    if not isinstance(seq, unreal.AnimSequence):
        raise RuntimeError(f"Missing retargeted slide sequence: {seq_path}")
    opts = unreal.AnimPoseEvaluationOptions()
    opts.set_editor_property("extract_root_motion", False)
    opts.set_editor_property("incorporate_root_motion_into_pose", True)
    opts.set_editor_property("should_retarget", False)
    L = max(0.033, float(unreal.AnimationLibrary.get_sequence_length(seq)))
    pelvis_zs, foot_l_zs, foot_r_zs = [], [], []
    n_samples = 15
    for i in range(n_samples):
        t = L * i / max(1, n_samples - 1)
        pose = unreal.AnimPoseExtensions.get_anim_pose_at_time(seq, t, opts)
        pz = float(unreal.AnimPoseExtensions.get_bone_pose(pose, "pelvis", unreal.AnimPoseSpaces.WORLD).translation.z)
        flz = float(unreal.AnimPoseExtensions.get_bone_pose(pose, "foot_l", unreal.AnimPoseSpaces.WORLD).translation.z)
        frz = float(unreal.AnimPoseExtensions.get_bone_pose(pose, "foot_r", unreal.AnimPoseSpaces.WORLD).translation.z)
        pelvis_zs.append(round(pz, 2))
        foot_l_zs.append(round(flz, 2))
        foot_r_zs.append(round(frz, 2))
    foot_max = max(max(foot_l_zs), max(foot_r_zs))
    foot_min = min(min(foot_l_zs), min(foot_r_zs))
    pel_min, pel_max = min(pelvis_zs), max(pelvis_zs)
    if foot_max > 75.0 or foot_min < -15.0 or pel_max > 105.0 or pel_min < 15.0:
        raise RuntimeError(
            f"Retargeted slide {seq_path} failed bone elevation sanity check: "
            f"pelvis_z=[{pel_min}, {pel_max}], foot_z=[{foot_min}, {foot_max}] (expected pelvis ~15..68/105 cm, feet <= 75 cm)"
        )
    if "loop" in seq_path.lower() and (pel_min < 15.0 or pel_max > 68.0):
        raise RuntimeError(
            f"Retargeted AS_Slide_Loop {seq_path} pelvis_z=[{pel_min}, {pel_max}] outside expected slide band [15, 68] cm"
        )
    return {
        "path": seq_path,
        "length": round(L, 3),
        "pelvis_z_min": pel_min,
        "pelvis_z_max": pel_max,
        "foot_l_z_min": min(foot_l_zs),
        "foot_l_z_max": max(foot_l_zs),
        "foot_r_z_min": min(foot_r_zs),
        "foot_r_z_max": max(foot_r_zs),
    }


def resolve_slide_fbx(filename: str) -> str:
    for d in (os.path.join(STAGING, "uefn", "anims", "Slide"), SLIDE_FBX_DIR):
        cand = os.path.join(d, filename)
        if os.path.isfile(cand):
            return cand
    return ""


def retarget_als_slide_sequences(uefn_mesh_path: str, als_mesh_path: str, als_skel_path: str) -> dict:
    """IK-Retarget UEFN Slide FBXs onto SKM_AnimMan (/Game/RawInputs/Human/ALS/Slide/AS_Slide_*).

    Uses M1's AnimLocoCleanRoomLibrary IK-retarget helper (purely in-memory/staging so zero
    IKRig/IKRetargeter assets remain under /Game/RawInputs/**) and validates bone elevations.
    """
    slide_defs = [
        ("M_Neutral_Slide_KneesOut_Into_Lfoot.fbx", "AS_Slide_Into"),
        ("M_Neutral_Slide_KneesOut_Loop.fbx", "AS_Slide_Loop"),
        ("M_Neutral_Slide_KneesOut_Out_Idle_Crouch.fbx", "AS_Slide_Exit_Crouch"),
    ]
    items = []
    for fn, dn in slide_defs:
        fbx_p = resolve_slide_fbx(fn)
        if not fbx_p:
            raise RuntimeError(f"Missing UEFN Slide FBX {fn} in staging/uefn/anims/Slide or {SLIDE_FBX_DIR}")
        items.append({
            "fbx_path": fbx_p,
            "dest_path": "/Game/RawInputs/Human/ALS/Slide",
            "dest_name": dn,
            "root_motion": False,
            "force_root_lock": True,
        })

    retarget_fn = getattr(CR, "retarget_anim_sequences_clean_room", None)
    if retarget_fn is None:
        raise RuntimeError(
            "AnimLocoCleanRoomLibrary.retarget_anim_sequences_clean_room not found. "
            "Sync M1's updated AnimLoco plugin before running Phase 2 live import."
        )

    payload = {
        "source_mesh_path": uefn_mesh_path,
        "target_mesh_path": als_mesh_path,
        "auto_align": True,
        "items": items,
    }
    ret_res = json.loads(retarget_fn(json.dumps(payload)))
    if not ret_res.get("ok"):
        raise RuntimeError(f"IK-retarget for ALS Slide failed: {ret_res}")

    validations = []
    for _, dn in slide_defs:
        seq_pkg = f"/Game/RawInputs/Human/ALS/Slide/{dn}"
        set_anim_rm_by_kinematics(seq_pkg, False)
        validations.append(validate_slide_pose_elevation(seq_pkg))
    return {"retarget": ret_res, "validations": validations}


# --- 1. Human / UEFN (import first so SKM_UEFN_Mannequin exists for ALS Slide IK-retargeting!)
uefn_man_file = os.path.join(STAGING, "uefn", "export_manifest.json")
uefn_mesh_pkg = "/Game/RawInputs/Human/UEFN/SKM_UEFN_Mannequin"
uefn_skel = find_imported_skel("/Game/RawInputs/Human/UEFN", "SKM_UEFN_Mannequin")
if (not P.get("skip_uefn")) and os.path.isfile(uefn_man_file):
    uefn_m = json.load(open(uefn_man_file, encoding="utf-8"))
    if not P.get("skip_uefn_base"):
        only_missing = bool(P.get("only_missing_uefn", False))
        if not only_missing:
            mat_uefn = make_mat("/Game/RawInputs/Human/Materials", "M_RawHuman_UEFN", (0.72, 0.75, 0.79, 1.0), rough=0.42, metal=0.15)
            mesh_imp = batch_import([{"fbx_path": uefn_m["mesh"], "dest_path": "/Game/RawInputs/Human/UEFN", "dest_name": "SKM_UEFN_Mannequin", "kind": "skeletal"}])
            uefn_skel = find_imported_skel("/Game/RawInputs/Human/UEFN", "SKM_UEFN_Mannequin")
            apply_mat_to_mesh(uefn_mesh_pkg, mat_uefn)
            CR.sanitize_raw_asset(uefn_mesh_pkg)
            target_anims = uefn_m["anims"]
        else:
            mesh_imp = {"skipped_existing": True}
            target_anims = [
                a for a in uefn_m["anims"]
                if not EA.does_asset_exist(f"/Game/RawInputs/Human/UEFN/Animations/{a['subfolder']}/{a['name']}")
            ]
        anim_items = [
            {"fbx_path": a["fbx"], "dest_path": f"/Game/RawInputs/Human/UEFN/Animations/{a['subfolder']}", "dest_name": a["name"], "kind": "anim", "skeleton_path": uefn_skel}
            for a in target_anims
        ]
        anim_imp = batch_import(anim_items, chunk_size=20)
        for a in target_anims:
            nm = a["name"]
            sub = a["subfolder"]
            rm = a.get("root_motion")
            if "land_roll" in nm.lower() or sub == "Traversal" or re.search(r"(Hurdle|Vault|Mantle|Climb)", nm, re.I):
                rm = True
            set_anim_rm_by_kinematics(f"/Game/RawInputs/Human/UEFN/Animations/{sub}/{nm}", rm)
        results["human_uefn"] = {"skeleton": uefn_skel, "mesh": mesh_imp, "imported_count": len(target_anims), "anims": anim_imp}
    else:
        results["human_uefn"] = {"skeleton": uefn_skel, "skipped_base": True}

    # --- 2. Human / UEFN_Overlays (pure GASPALS OverlaySystem AnimSequences onto clean SKM_UEFN_Mannequin skeleton)
    ov_man_file = os.path.join(STAGING, "gaspals_overlays", "export_manifest.json")
    if (not P.get("skip_overlays")) and os.path.isfile(ov_man_file):
        ov_m = json.load(open(ov_man_file, encoding="utf-8"))
        ov_items = [
            {
                "fbx_path": a["fbx"],
                "dest_path": f"/Game/RawInputs/Human/UEFN_Overlays/{a['folder']}" if a["folder"] else "/Game/RawInputs/Human/UEFN_Overlays",
                "dest_name": a["name"],
                "kind": "anim",
                "skeleton_path": uefn_skel,
            }
            for a in ov_m["anims"]
        ]
        ov_imp = batch_import(ov_items, chunk_size=20)
        for a in ov_m["anims"]:
            dest_p = (f"/Game/RawInputs/Human/UEFN_Overlays/{a['folder']}/{a['name']}" if a["folder"] else f"/Game/RawInputs/Human/UEFN_Overlays/{a['name']}")
            set_anim_rm_by_kinematics(dest_p, False)
        results["human_overlays"] = {"skeleton": uefn_skel, "anims": ov_imp}

# --- 2b. Human / UEFN GetUp & Flail (pure GASPALS Ragdoll AnimSequences onto SKM_UEFN_Mannequin skeleton)
rag_man_file = os.path.join(STAGING, "gaspals_ragdoll", "export_manifest.json")
if (not P.get("skip_ragdoll")) and os.path.isfile(rag_man_file) and uefn_skel:
    rag_m = json.load(open(rag_man_file, encoding="utf-8"))
    only_missing_rag = bool(P.get("only_missing_ragdoll", P.get("only_missing_uefn", False)))
    rag_targets = [
        a for a in rag_m["anims"]
        if (not only_missing_rag) or (not EA.does_asset_exist(f"/Game/RawInputs/Human/UEFN/{a['subfolder']}/{a['name']}"))
    ]
    rag_items = [
        {
            "fbx_path": a["fbx"],
            "dest_path": f"/Game/RawInputs/Human/UEFN/{a['subfolder']}",
            "dest_name": a["name"],
            "kind": "anim",
            "skeleton_path": uefn_skel,
        }
        for a in rag_targets
    ]
    rag_imp = batch_import(rag_items, chunk_size=20)
    for a in rag_targets:
        dest_p = f"/Game/RawInputs/Human/UEFN/{a['subfolder']}/{a['name']}"
        rm = True if a["subfolder"] == "GetUp" else bool(a.get("root_motion", False))
        set_anim_rm_by_kinematics(dest_p, rm)
    results["human_ragdoll"] = {"skeleton": uefn_skel, "imported_count": len(rag_targets), "anims": rag_imp}

# --- 3. Human / ALS (with IK-Retargeted Slide onto SKM_AnimMan!)
als_man_file = os.path.join(STAGING, "als", "export_manifest.json")
if (not P.get("skip_als")) and os.path.isfile(als_man_file):
    als_m = json.load(open(als_man_file, encoding="utf-8"))
    mat_als = make_mat("/Game/RawInputs/Human/Materials", "M_RawHuman_ALS", (0.26, 0.44, 0.68, 1.0), rough=0.45, metal=0.1)
    mat_prop = make_mat("/Game/RawInputs/Human/Materials", "M_RawProp", (0.20, 0.22, 0.25, 1.0), rough=0.4, metal=0.75)
    als_mesh_pkg = "/Game/RawInputs/Human/ALS/SKM_AnimMan"
    mesh_imp = batch_import([{"fbx_path": als_m["mesh"], "dest_path": "/Game/RawInputs/Human/ALS", "dest_name": "SKM_AnimMan", "kind": "skeletal"}])
    als_skel = find_imported_skel("/Game/RawInputs/Human/ALS", "SKM_AnimMan")
    apply_mat_to_mesh(als_mesh_pkg, mat_als)
    CR.sanitize_raw_asset(als_mesh_pkg)
    prop_items = [
        {"fbx_path": p["fbx"], "dest_path": "/Game/RawInputs/Human/Props", "dest_name": p["name"], "kind": p["kind"]}
        for p in als_m["props"]
    ]
    prop_imp = batch_import(prop_items)
    for p in als_m["props"]:
        apply_mat_to_mesh(f"/Game/RawInputs/Human/Props/{p['name']}", mat_prop)
    anim_items = [
        {"fbx_path": a["fbx"], "dest_path": "/Game/RawInputs/Human/ALS/Animations", "dest_name": a["name"], "kind": "anim", "skeleton_path": als_skel}
        for a in als_m["anims"]
    ]
    anim_imp = batch_import(anim_items, chunk_size=20)
    for a in als_m["anims"]:
        set_anim_rm_by_kinematics(f"/Game/RawInputs/Human/ALS/Animations/{a['name']}", a.get("root_motion"))
    slide_ret = retarget_als_slide_sequences(uefn_mesh_pkg, als_mesh_pkg, als_skel)
    results["human_als"] = {"skeleton": als_skel, "mesh": mesh_imp, "props": prop_imp, "anims": anim_imp, "slide": slide_ret}
elif P.get("retarget_als_slide_only"):
    als_mesh_pkg = "/Game/RawInputs/Human/ALS/SKM_AnimMan"
    als_skel = find_imported_skel("/Game/RawInputs/Human/ALS", "SKM_AnimMan")
    slide_ret = retarget_als_slide_sequences(uefn_mesh_pkg, als_mesh_pkg, als_skel)
    results["human_als"] = {"skeleton": als_skel, "slide_retarget_only": slide_ret}


# --- 4 & 5. Dog & Fish (synthetic non-standard rigs OR external FBX override!)
def materialize_creature(sp, ext_dir):
    dest_root = f"/Game/RawInputs/{sp.capitalize()}"
    assert_clean_dest(dest_root)
    if ext_dir and os.path.isdir(ext_dir):
        fbxs = sorted(f for f in os.listdir(ext_dir) if f.lower().endswith(".fbx"))
        mesh_fbx = next((f for f in fbxs if "skm" in f.lower() or "mesh" in f.lower()), fbxs[0] if fbxs else "")
        out = {}
        if mesh_fbx:
            out["mesh"] = batch_import([{"fbx_path": os.path.join(ext_dir, mesh_fbx), "dest_path": dest_root, "dest_name": f"SKM_External{sp.capitalize()}", "kind": "skeletal"}])
            sk = find_imported_skel(dest_root)
            aims = [
                {"fbx_path": os.path.join(ext_dir, f), "dest_path": f"{dest_root}/Animations", "dest_name": os.path.splitext(f)[0], "kind": "anim", "skeleton_path": sk}
                for f in fbxs if f != mesh_fbx
            ]
            out["anims"] = batch_import(aims)
            out["skeleton"] = sk
            out["source"] = "external"
        return out

    spec = json.load(open(os.path.join(SYNTH_DIR, f"{sp}-pack-spec.json"), encoding="utf-8"))
    mat_pri = make_mat(f"{dest_root}/Materials", f"M_{sp.capitalize()}_Primary", tuple(spec["primary_color"]), rough=0.48, metal=0.05)
    mat_acc = make_mat(f"{dest_root}/Materials", f"M_{sp.capitalize()}_Accent", tuple(spec["accent_color"]), rough=0.38, metal=0.15)
    skel_spec = {
        "package_path": dest_root,
        "skeleton_name": spec["skeleton_name"],
        "mesh_name": spec["mesh_name"],
        "material_path": mat_pri,
        "accent_material_path": mat_acc,
        "bones": spec["skeleton"]["bones"],
        "mesh_parts": spec["mesh_parts"],
    }
    sk_res = json.loads(CR.create_synthetic_skeletal_asset_from_json(json.dumps(skel_spec)))
    if not sk_res.get("ok"):
        raise RuntimeError(f"Synthetic {sp} skeletal build failed: {sk_res}")
    # Remove any stale synthetic AnimSequences not in the current spec so re-intake stays exact
    wanted_names = {clip["name"] for clip in spec["clips"]}
    ar_reg = unreal.AssetRegistryHelpers.get_asset_registry()
    for ad in list(ar_reg.get_assets_by_path(f"{dest_root}/Animations", recursive=True)):
        if str(ad.asset_class_path.asset_name) == "AnimSequence" and str(ad.asset_name) not in wanted_names:
            EA.delete_asset(str(ad.package_name))
    anim_res = []
    for clip in spec["clips"]:
        c_spec = {
            "package_path": f"{dest_root}/Animations",
            "asset_name": clip["name"],
            "skeleton_path": sk_res["skeleton_path"],
            "root_motion": bool(clip.get("root_motion", False)),
            "force_root_lock": not bool(clip.get("root_motion", False)),
            "sample_rate": 30,
            "times": clip["times"],
            "tracks": clip["tracks"],
        }
        ar_item = json.loads(CR.create_or_update_anim_sequence_from_json(json.dumps(c_spec)))
        if not ar_item.get("ok"):
            raise RuntimeError(f"Synthetic {sp} clip {clip['name']} failed: {ar_item}")
        anim_res.append(ar_item)
    return {"source": "synthetic", "skeleton": sk_res, "anim_count": len(anim_res), "anims": anim_res}


if not P.get("skip_creatures"):
    results["dog"] = materialize_creature("dog", EXT_DOG_DIR)
    results["fish"] = materialize_creature("fish", EXT_FISH_DIR)

# --- 6. Purity verification across /Game/RawInputs/**
ar_check = unreal.AssetRegistryHelpers.get_asset_registry()
ar_check.scan_paths_synchronous(["/Game/RawInputs"], True)
disallowed = []
for ad in ar_check.get_assets_by_path("/Game/RawInputs", recursive=True):
    cls_name = str(ad.asset_class_path.asset_name)
    if cls_name in FORBIDDEN_RAW_CLASSES:
        disallowed.append({"path": str(ad.package_name), "class": cls_name})
if disallowed:
    raise RuntimeError(f"Clean-room /Game/RawInputs purity violation: {disallowed[:10]}")

print(json.dumps({"ok": True, "disallowed_raw_count": 0, "results": results}, indent=2))
