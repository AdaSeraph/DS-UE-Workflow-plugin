"""Stage 4 Clean-Room Human Matrix Wrapper (runs inside UE 5.8 port 8017 via animloco_cli.py).

Executes the proven Stage 1-3 Human builders in-memory with strict clean-room path remapping
so ZERO references to any original project (/Game/AdvancedLocomotionV4, /GASPALS, etc.) ever exist!
Supports:
  - arch="gasp"     -> /Game/_AnimBuild/Human_GASP     (from /Game/RawInputs/Human/UEFN)
  - arch="als"      -> /Game/_AnimBuild/Human_ALS      (from /Game/RawInputs/Human/ALS + /Game/RawInputs/Human/Props)
  - arch="als-slide"-> /Game/_AnimBuild/Human_ALS      (extension: injects Slide from /Game/RawInputs/Human/ALS/Slide)
  - arch="als-gasp" -> /Game/_AnimBuild/Human_ALSGASP  (from /Game/RawInputs/Human/UEFN + UEFN_Overlays + Props)
"""
import json
import os
import sys
import unreal

P = PARAMS
ARCH = (P.get("arch") or P.get("architecture") or "").lower()
FORCE = bool(P.get("force", False)) or ("--force" in sys.argv)
TARGET_ROOT = P["target_root"].rstrip("/")
if not TARGET_ROOT.startswith("/Game/_AnimBuild/"):
    raise RuntimeError(f"Refusing to write outside /Game/_AnimBuild/: {TARGET_ROOT}")

EXT_DIR = os.path.join((os.environ.get("DSH_UE_STUDIO_ROOT") or (os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..")) if "__file__" in globals() else ".")), "tools", "anim-build", "recipes", "extensions")
DEFAULT_INTAKE = r"D:\AnmationBP\AnimDistillCleanHub\Saved\AnimLoco\intake\human_uefn"

BUILD_ROOT = os.path.join((os.environ.get("DSH_UE_STUDIO_ROOT") or (os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..")) if "__file__" in globals() else ".")), "tools", "anim-build", "build")
EA = unreal.EditorAssetLibrary
AR = unreal.AssetRegistryHelpers.get_asset_registry()


def find_skeleton_under(folder):
    cands = [
        str(ad.package_name)
        for ad in AR.get_assets_by_path(folder, recursive=True)
        if str(ad.asset_class_path.asset_name) == "Skeleton"
    ]
    if not cands:
        raise RuntimeError(f"No Skeleton found under {folder}")
    return cands[0]


CHAR_WEAPON_SOCKETS = [
    ("overlay_rifle", "hand_r", (-7.605176, 1.430003, -0.044383), (0.0, 74.999998, 0.0)),
    ("overlay_pistol", "hand_r", (-7.259728, 1.209174, 1.462892), (0.0, 74.999955, 7.649487)),
    ("overlay_binoculars", "hand_r", (-15.277144, 13.012889, 1.393421), (0.0, 129.999998, 110.0)),
    ("overlay_torch", "hand_l", (8.252889, -1.911054, 0.635714), (-15.0, 180.0, -180.0)),
    ("overlay_bow", "hand_l", (9.302586, -2.411054, 0.381081), (0.0, -77.499861, -13.407302)),
    ("overlay_box", "hand_r", (-6.800707, 23.589017, -8.424352), (-58.0, -23.500003, 26.500001)),
    ("overlay_barrel", "hand_l", (14.802586, -23.411054, 23.381080), (20.0, -180.0, -180.0)),
]

PROP_SOCKETS = {
    "/Game/RawInputs/Human/Props/M4A1": ("SkeletalMesh", "HandIK_Left", "root", (9.283135, 17.924074, 2.662323), (0.0, -179.999954, -179.999588)),
    "/Game/RawInputs/Human/Props/M9": ("SkeletalMesh", "HandIK_Left", "root", (8.279116, -1.973002, -4.133859), (0.001047, 120.000002, -179.999396)),
    "/Game/RawInputs/Human/Props/Bow": ("SkeletalMesh", "HandIK_Right", "string_mid", (4.401966, -11.597952, -0.000205), (-0.000996, -89.999859, -179.999997)),
    "/Game/RawInputs/Human/Props/Binoculars": ("StaticMesh", "HandIK_Left", "", (17.695509, 2.373993, -7.582177), (67.731255, 207.273170, 295.505550)),
}


def _rotator_pyr(rot):
    return unreal.Rotator(pitch=float(rot[0]), yaw=float(rot[1]), roll=float(rot[2]))


def _rot_diff(r1, r2):
    return max(
        abs(float(r1.pitch) - float(r2.pitch)),
        abs(float(r1.yaw) - float(r2.yaw)),
        abs(float(r1.roll) - float(r2.roll)),
    )


def _upsert_skeletal_socket(mesh, sname, bone_name, loc, rot):
    if not isinstance(mesh, unreal.SkeletalMesh):
        return False
    want_rot = _rotator_pyr(rot)
    tf = unreal.Transform(
        location=unreal.Vector(*loc),
        rotation=want_rot,
        scale=unreal.Vector(1.0, 1.0, 1.0),
    )
    changed = False
    # Clean any unnamed ("None") or bone-shadowing ("weapon_r"/"weapon_l") leftover sockets
    for _idx in range(mesh.num_sockets() - 1, -1, -1):
        _ex = mesh.get_socket_by_index(_idx)
        if _ex and str(_ex.socket_name) in ("None", "weapon_r", "weapon_l"):
            mesh.remove_socket(_ex.socket_name)
            changed = True
    sock = None
    try:
        sock = mesh.find_socket(sname)
    except Exception:
        sock = None
    if sock is None:
        sock = unreal.SkeletalMeshSocket(mesh)
        mesh.add_socket(sock, True)
        mesh.rename_socket(sock.socket_name, sname)
        sock = mesh.find_socket(sname) or sock
        sock.set_socket_parent(mesh, bone_name)
        sock.set_socket_local_transform(tf)
        changed = True
    else:
        try:
            cur_tf = sock.get_socket_local_transform()
            cur_rot = cur_tf.rotation.rotator() if cur_tf is not None else None
            cur_bone = str(sock.bone_name)
        except Exception:
            cur_tf = None
            cur_rot = None
            cur_bone = ""
        if cur_bone != bone_name:
            sock.set_socket_parent(mesh, bone_name)
            changed = True
        if (
            cur_tf is None
            or cur_rot is None
            or (cur_tf.translation - tf.translation).length() > 0.05
            or _rot_diff(cur_rot, want_rot) > 0.05
        ):
            sock.set_socket_local_transform(tf)
            changed = True
    return changed


def _upsert_static_socket(sm, sname, loc, rot):
    if not isinstance(sm, unreal.StaticMesh):
        return False
    want_loc = unreal.Vector(*loc)
    want_rot = _rotator_pyr(rot)
    existing = None
    try:
        existing = sm.find_socket(sname)
    except Exception:
        existing = None
    changed = False
    if existing is None:
        existing = unreal.StaticMeshSocket(sm)
        existing.set_editor_property("socket_name", sname)
        existing.set_editor_property("relative_location", want_loc)
        existing.set_editor_property("relative_rotation", want_rot)
        sm.add_socket(existing)
        changed = True
    else:
        try:
            cl = existing.get_editor_property("relative_location")
            cr = existing.get_editor_property("relative_rotation")
            if (cl - want_loc).length() > 0.05 or _rot_diff(cr, want_rot) > 0.05:
                existing.set_editor_property("relative_location", want_loc)
                existing.set_editor_property("relative_rotation", want_rot)
                changed = True
        except Exception:
            pass
    return changed


def ensure_weapon_sockets(mesh_pkg, skel_pkg):
    """Ensure clean-room weapon/overlay sockets on UEFN & ALS SKMs and HandIK_Left/Right sockets on weapon props."""
    mesh_pkgs = set()
    if mesh_pkg and EA.does_asset_exist(mesh_pkg):
        mesh_pkgs.add(mesh_pkg)
    for raw_dir in ("/Game/RawInputs/Human/UEFN", "/Game/RawInputs/Human/ALS"):
        for ad in AR.get_assets_by_path(raw_dir, recursive=True):
            if str(ad.asset_class_path.asset_name) == "SkeletalMesh" and str(ad.asset_name).startswith("SKM_"):
                mesh_pkgs.add(str(ad.package_name))
    for mp in sorted(mesh_pkgs):
        m = unreal.load_asset(mp)
        if not isinstance(m, unreal.SkeletalMesh):
            continue
        dirty = False
        for sname, bname, loc, rot in CHAR_WEAPON_SOCKETS:
            if _upsert_skeletal_socket(m, sname, bname, loc, rot):
                dirty = True
        if dirty:
            EA.save_asset(mp, only_if_is_dirty=False)
    for prop_pkg, (kind, sname, bname, loc, rot) in PROP_SOCKETS.items():
        if not EA.does_asset_exist(prop_pkg):
            continue
        asset = unreal.load_asset(prop_pkg)
        if kind == "SkeletalMesh" and isinstance(asset, unreal.SkeletalMesh):
            if _upsert_skeletal_socket(asset, sname, bname, loc, rot):
                EA.save_asset(prop_pkg, only_if_is_dirty=False)
        elif kind == "StaticMesh" and isinstance(asset, unreal.StaticMesh):
            if _upsert_static_socket(asset, sname, loc, rot):
                EA.save_asset(prop_pkg, only_if_is_dirty=False)


def _stage1_needs_rebuild(report_path, dep_paths):
    if FORCE or not os.path.isfile(report_path):
        return True
    try:
        rep_mtime = os.path.getmtime(report_path)
        for dp in dep_paths:
            if dp and os.path.isfile(dp) and os.path.getmtime(dp) > rep_mtime:
                return True
        rep = json.load(open(report_path, encoding="utf-8"))
        if not rep.get("ok"):
            return True
        if rep.get("zero_pose_dbs"):
            return True
        if len(rep.get("montages", {})) < 9:
            return True
    except Exception:
        return True
    return False


def exec_patched(script_path, params_dict, replacements=None):
    code = open(script_path, encoding="utf-8").read()
    for old, new in (replacements or []):
        code = code.replace(old, new)
    env = {"__name__": "__main__", "__file__": script_path, "PARAMS": dict(params_dict)}
    exec(compile(code, script_path, "exec"), env, env)
    return env


mode = P.get("mode") or ("als-slide" if "slide" in str(P.get("extension") or "").lower() else ARCH)
step_out = P.get("out_dir") or r"D:\AnmationBP\AnimDistillCleanHub\Saved\AnimLoco\human_build"
os.makedirs(step_out, exist_ok=True)
summary = {"ok": True, "mode": mode, "target_root": TARGET_ROOT, "steps": []}

# Unload hub level before modifying / recreating any Blueprint, AnimBlueprint, or Montage assets
try:
    _ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
    _les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    _w = _ues.get_editor_world()
    if _w and "L_CleanDistillHub" in _w.get_path_name():
        _les.load_level("/Engine/Maps/Templates/Template_Default")
except Exception:
    pass

def _unload_and_gc(*asset_paths):
    for _ap in asset_paths:
        if EA.does_asset_exist(_ap):
            EA.delete_asset(_ap)
    try:
        import gc as _gc
        _gc.collect()
        unreal.SystemLibrary.collect_garbage()
    except Exception:
        pass

if mode == "gasp":
    skel_pkg = find_skeleton_under("/Game/RawInputs/Human/UEFN")
    mesh_pkg = "/Game/RawInputs/Human/UEFN/SKM_UEFN_Mannequin"
    ensure_weapon_sockets(mesh_pkg, skel_pkg)
    intake_dir = P.get("intake_dir") or DEFAULT_INTAKE
    p_base = {
        "target_root": TARGET_ROOT,
        "recipe_path": P["recipe_path"],
        "ext_path": P.get("ext_path") or os.path.join(EXT_DIR, "gasp-traversal-and-slide.ext.json"),
        "pairing_path": os.path.join(intake_dir, "pairing-manifest.json"),
        "profiles_path": os.path.join(intake_dir, "profiles.json"),
        "skeletons_path": os.path.join(intake_dir, "skeletons.json"),
        "manifest_path": os.path.join(intake_dir, "manifest.json"),
        "skeletal_mesh_path": mesh_pkg,
        "out_dir": os.path.join(step_out, "human_gasp"),
        "stage1_report_path": os.path.join(step_out, "human_gasp", "stage1_report.json"),
        "stage2_report_path": os.path.join(step_out, "human_gasp", "stage2_report.json"),
    }
    os.makedirs(p_base["out_dir"], exist_ok=True)
    reps = [("/Game/_AnimBuild/DistilledGASP", TARGET_ROOT)]
    s1_script = os.path.join(BUILD_ROOT, "gasp_native", "stage1_data_posesearch.py")
    s1_deps = [s1_script, P["recipe_path"], p_base["ext_path"], p_base["pairing_path"], p_base["manifest_path"]]
    _gasp_stages = P.get("stages", ["stage1_data_posesearch.py", "stage2_abp_native.py", "stage3_character_native.py", "stage2b_abp_k2.py", "stage3b_character_k2.py"])
    if "stage1_data_posesearch.py" in _gasp_stages and _stage1_needs_rebuild(p_base["stage1_report_path"], s1_deps):
        _unload_and_gc(f"{TARGET_ROOT}/BP_DistilledGASP", f"{TARGET_ROOT}/ABP_DistilledGASP", f"{TARGET_ROOT}/Choosers/CHT_Traversal", f"{TARGET_ROOT}/Choosers/CHT_PoseSearchDatabases")
    for fn in _gasp_stages:
        if fn == "stage1_data_posesearch.py" and not _stage1_needs_rebuild(p_base["stage1_report_path"], s1_deps):
            summary["steps"].append(f"{fn}(cached)")
            continue
        sp = os.path.join(BUILD_ROOT, "gasp_native", fn)
        stage_reps = list(reps)
        if fn == "stage2b_abp_k2.py":
            stage_reps.append((
                'clear_graph_non_entry(um_g)',
                'for _fn in (um_g, "Update_MotionMatching_PostSelection"):\n'
                '    for _p in list(B.get_function_parameters(ABP_PATH, _fn) or []):\n'
                '        if str(_p.parameter_name) not in ("Context", "Node"):\n'
                '            B.remove_function_parameter(ABP_PATH, _fn, str(_p.parameter_name))\n'
                'unreal.BlueprintEditorLibrary.compile_blueprint(abp)\n'
                'clear_graph_non_entry(um_g)',
            ))
        env = exec_patched(sp, p_base, stage_reps)
        if fn == "stage1_data_posesearch.py" and "summary" in env:
            with open(p_base["stage1_report_path"], "w", encoding="utf-8") as f:
                json.dump(env["summary"], f, indent=2, ensure_ascii=False)
        elif fn == "stage2_abp_native.py" and "summary" in env:
            with open(p_base["stage2_report_path"], "w", encoding="utf-8") as f:
                json.dump(env["summary"], f, indent=2, ensure_ascii=False)
        summary["steps"].append(fn)

elif mode == "als":
    skel_pkg = find_skeleton_under("/Game/RawInputs/Human/ALS")
    mesh_pkg = "/Game/RawInputs/Human/ALS/SKM_AnimMan"
    ensure_weapon_sockets(mesh_pkg, skel_pkg)
    out_d = os.path.join(step_out, "human_als")
    os.makedirs(out_d, exist_ok=True)
    p_base = {
        "target_root": TARGET_ROOT,
        "recipe_path": P["recipe_path"],
        "out_dir": out_d,
        "stage1_report_path": os.path.join(out_d, "stage1_report.json"),
        "skeletal_mesh_path": mesh_pkg,
    }
    reps = [
        ("/Game/AdvancedLocomotionV4/CharacterAssets/MannequinSkeleton/AnimationExamples", "/Game/RawInputs/Human/ALS/Animations"),
        ("/Game/AdvancedLocomotionV4/CharacterAssets/MannequinSkeleton/ALS_Mannequin_Skeleton", skel_pkg),
        ("/Game/AdvancedLocomotionV4/CharacterAssets/MannequinSkeleton/Meshes/AnimMan", mesh_pkg),
        ("/Game/AdvancedLocomotionV4/Props/Meshes/", "/Game/RawInputs/Human/Props/"),
        ("/Game/_AnimBuild/DistilledALS", TARGET_ROOT),
    ]
    default_als_stages = [
        "stage1_als_data_curves.py",
        "stage2_als_abp.py",
        "stage3_als_character_and_camera.py",
        "stage2b_als_abp_k2.py",
        "stage3b_bind_abp_to_char.py",
        "patch_abp_conduits_and_ik.py",
        "patch_camera_third_person.py",
        "patch_parity_polish.py",
    ]
    retired_als = {"patch_stage3_fixes.py", "refresh_overlay_curves.py"}
    _als_stages = P.get("stages", default_als_stages)
    if "stage2_als_abp.py" in _als_stages and "stage1_als_data_curves.py" not in _als_stages:
        _unload_and_gc(f"{TARGET_ROOT}/BP_DistilledALS", f"{TARGET_ROOT}/BPC_ALS_SlideAction", f"{TARGET_ROOT}/ABP_DistilledALS")
    for fn in _als_stages:
        if fn in retired_als:
            summary["steps"].append(f"{fn}(retired)")
            continue
        sp = os.path.join(BUILD_ROOT, "als_native", fn)
        # Flatten subfolder lookup in stage1_als_data_curves.py since FBX import placed all ALS seqs flat in /Animations/
        extra = list(reps)
        if fn == "stage1_als_data_curves.py":
            extra.append(('src = f"{SRC_BASE}/{rel_path}"', 'src = f"{SRC_BASE}/{rel_path.rsplit(\'/\', 1)[-1]}"'))
            extra.append(('src = f"{SRC_BASE}/{rel}"', 'src = f"{SRC_BASE}/{rel.rsplit(\'/\', 1)[-1]}"'))
        exec_patched(sp, p_base, extra)
        summary["steps"].append(fn)

elif mode == "als-slide":
    skel_pkg = find_skeleton_under("/Game/RawInputs/Human/ALS")
    mesh_pkg = "/Game/RawInputs/Human/ALS/SKM_AnimMan"
    slide_src_root = (P.get("anim_roots") or "/Game/RawInputs/Human/ALS/Slide").rstrip("/")
    if P.get("refresh_slide_raw", True):
        s0_sp = os.path.join(BUILD_ROOT, "als_native", "stage0_import_slide.py")
        exec_patched(s0_sp, {"target_root": TARGET_ROOT, "dest_dir": slide_src_root, "target_mesh": mesh_pkg, "target_skeleton": skel_pkg}, [])
        summary["steps"].append("stage0_import_slide.py")
    slide_dst_root = f"{TARGET_ROOT}/Extensions/Slide"
    EA.make_directory(slide_dst_root)
    for ad in AR.get_assets_by_path(slide_src_root, recursive=True):
        if str(ad.asset_class_path.asset_name) == "AnimSequence":
            nm = str(ad.asset_name)
            dst = f"{slide_dst_root}/{nm}"
            if nm == "AS_Slide_Baked":
                continue
            if EA.does_asset_exist(dst):
                EA.delete_asset(dst)
            EA.duplicate_asset(str(ad.package_name), dst)
            EA.save_asset(dst, only_if_is_dirty=False)
    out_d = os.path.join(step_out, "human_als")
    os.makedirs(out_d, exist_ok=True)
    reps = [
        ("/Game/AdvancedLocomotionV4/CharacterAssets/MannequinSkeleton/ALS_Mannequin_Skeleton", skel_pkg),
        ("/Game/AdvancedLocomotionV4/CharacterAssets/MannequinSkeleton/Meshes/AnimMan", mesh_pkg),
        ("/Game/_AnimBuild/DistilledALS", TARGET_ROOT),
    ]
    sp = os.path.join(BUILD_ROOT, "als_native", "stage4_extend_slide.py")
    exec_patched(sp, {"target_root": TARGET_ROOT, "out_dir": out_d}, reps)
    summary["steps"].append("stage4_extend_slide.py")

elif mode == "als-gasp":
    skel_pkg = find_skeleton_under("/Game/RawInputs/Human/UEFN")
    mesh_pkg = "/Game/RawInputs/Human/UEFN/SKM_UEFN_Mannequin"
    ensure_weapon_sockets(mesh_pkg, skel_pkg)
    out_d = os.path.join(step_out, "human_alsgasp")
    os.makedirs(out_d, exist_ok=True)
    # Build clean-room overlay introspection JSON strictly from /Game/RawInputs/Human/UEFN_Overlays/
    ov_pose_assets = {}
    ov_base_assets = {}
    for ad in sorted(AR.get_assets_by_path("/Game/RawInputs/Human/UEFN_Overlays", recursive=True), key=lambda a: str(a.package_name)):
        if str(ad.asset_class_path.asset_name) != "AnimSequence":
            continue
        pkg = str(ad.package_name)
        if "/Overlays/Poses/" in pkg:
            rel = pkg.split("/Overlays/Poses/", 1)[1]
            folder = rel.split("/", 1)[0]
            ov_pose_assets.setdefault(folder, []).append(pkg)
        elif "/Overlays/Bases/" in pkg:
            rel = pkg.split("/Overlays/Bases/", 1)[1]
            folder = rel.split("/", 1)[0]
            ov_base_assets.setdefault(folder, []).append(pkg)
    introspect_path = os.path.join(out_d, "introspect.json")
    with open(introspect_path, "w", encoding="utf-8") as f:
        json.dump({"overlay_pose_assets": ov_pose_assets, "overlay_base_assets": ov_base_assets}, f, indent=2)
    intake_dir = P.get("intake_dir") or DEFAULT_INTAKE
    p_base = {
        "target_root": TARGET_ROOT,
        "recipe_path": P["recipe_path"],
        "pairing_path": os.path.join(intake_dir, "pairing-manifest.json"),
        "profiles_path": os.path.join(intake_dir, "profiles.json"),
        "skeletons_path": os.path.join(intake_dir, "skeletons.json"),
        "manifest_path": os.path.join(intake_dir, "manifest.json"),
        "introspect_path": introspect_path,
        "skeletal_mesh_path": mesh_pkg,
        "out_dir": out_d,
        "stage1_report_path": os.path.join(out_d, "stage1_report.json"),
        "stage2_report_path": os.path.join(out_d, "stage2_report.json"),
        "stage3_report_path": os.path.join(out_d, "stage3_report.json"),
    }
    reps = [
        ("/GASPALS/OverlaySystem/BasePoses/", "/Game/RawInputs/Human/UEFN_Overlays/BasePoses/"),
        ("/GASPALS/OverlaySystem/Overlays/Poses/", "/Game/RawInputs/Human/UEFN_Overlays/Overlays/Poses/"),
        ("/GASPALS/OverlaySystem/Props/Meshes/", "/Game/RawInputs/Human/Props/"),
        ("/Game/_AnimBuild/DistilledALSGASP", TARGET_ROOT),
    ]
    _ag_stages = P.get("stages", ["stage1_data_and_curves.py", "stage2_interfaces_and_layers.py", "stage3_main_abp_native.py", "stage4_character_native.py"])
    if "stage1_data_and_curves.py" in _ag_stages or "stage3_main_abp_native.py" in _ag_stages:
        _unload_and_gc(f"{TARGET_ROOT}/BP_DistilledALSGASP", f"{TARGET_ROOT}/ABP_DistilledALSGASP")
    for fn in _ag_stages:
        sp = os.path.join(BUILD_ROOT, "als_gasp_native", fn)
        exec_patched(sp, p_base, reps)
        summary["steps"].append(fn)
else:
    raise RuntimeError(f"Unknown mode: {mode}")

print(json.dumps(summary, indent=2))
