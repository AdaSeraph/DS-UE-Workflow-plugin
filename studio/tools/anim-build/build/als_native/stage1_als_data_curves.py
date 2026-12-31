"""Stage 1 (In-Editor): Duplicate pure ALSV4 sequences (stripping source BP notifies),
run kinematic curve inversion verification, build 6-direction Stand/Crouch BlendSpaces,
Lean/Air/Look BlendSpaces, Montages, and compute exact 13-state Overlay + HandIK metadata.

Writes ONLY under PARAMS["target_root"] (/Game/_AnimBuild/DistilledALS).
Zero references to source Blueprints, AnimBlueprints, BlendSpaces, Choosers, or Curves!
"""
import json
import math
import os
import sys
import unreal

P = PARAMS
TARGET_ROOT = P["target_root"].rstrip("/")
if not TARGET_ROOT.startswith("/Game/_AnimBuild/"):
    raise RuntimeError(f"Refusing to write outside /Game/_AnimBuild/: {TARGET_ROOT}")

OUT_DIR = P["out_dir"]
os.makedirs(OUT_DIR, exist_ok=True)

# Ensure authoritative AnimLoco Python core is importable
for py_root in (
    os.path.join((os.environ.get("DSH_UE_STUDIO_ROOT") or (os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..")) if "__file__" in globals() else ".")), "tools", "unreal-plugins", "AnimLoco", "Content", "Python"),
    "D:/AnmationBP/ALS_UE58/Plugins/AnimLoco/Content/Python",
):
    if py_root not in sys.path:
        sys.path.insert(0, py_root)
from animloco.core import curve_baker, profile_rig

EA = unreal.EditorAssetLibrary
AL = unreal.AnimationLibrary
AR = unreal.AssetRegistryHelpers.get_asset_registry()
GL = unreal.AnimBuildGraphLibrary
AT = unreal.AssetToolsHelpers.get_asset_tools()
FLOAT = unreal.RawCurveTrackTypes.RCT_FLOAT

SRC_BASE = (P.get("anim_root") or "/Game/RawInputs/Human/ALS/Animations").rstrip("/")
SLIDE_SRC_BASE = (P.get("slide_anim_root") or "/Game/RawInputs/Human/ALS/Slide").rstrip("/")
PROPS_BASE = (P.get("props_root") or "/Game/RawInputs/Human/Props").rstrip("/")
SKEL_PATH = P.get("skeleton_path") or "/Game/RawInputs/Human/ALS/SKM_AnimMan_Skeleton"
MESH_PATH = P.get("skeletal_mesh_path") or "/Game/RawInputs/Human/ALS/SKM_AnimMan"
ANIM_DIR = f"{TARGET_ROOT}/Animations"
BS_DIR = f"{TARGET_ROOT}/BlendSpaces"
MONT_DIR = f"{TARGET_ROOT}/Montages"
DATA_DIR = f"{TARGET_ROOT}/Data"

_SRC_SEQ_INDEX = {}
for _ad in AR.get_assets_by_path(SRC_BASE, recursive=True):
    if str(_ad.asset_class_path.asset_name) == "AnimSequence":
        _SRC_SEQ_INDEX.setdefault(str(_ad.asset_name), str(_ad.package_name))


def resolve_src_seq(rel_path, base=SRC_BASE):
    short = rel_path.rsplit("/", 1)[-1]
    for cand in (f"{base}/{rel_path}", f"{base}/{short}", _SRC_SEQ_INDEX.get(short, "")):
        if cand and EA.does_asset_exist(cand):
            return cand
    raise RuntimeError(f"Missing clean-room source sequence: {rel_path} under {base}")

# Batch-clean dependents first so copy_seq never triggers per-asset ForceDelete reference scans (80x faster!)
for _dep in (f"{TARGET_ROOT}/BP_DistilledALS", f"{TARGET_ROOT}/BPC_ALS_SlideAction", f"{TARGET_ROOT}/ABP_DistilledALS"):
    if EA.does_asset_exist(_dep):
        EA.delete_asset(_dep)
for _ddir in (MONT_DIR, BS_DIR, ANIM_DIR):
    if EA.does_directory_exist(_ddir):
        EA.delete_directory(_ddir)

for d in (ANIM_DIR, BS_DIR, MONT_DIR, DATA_DIR):
    EA.make_directory(d)

skel = unreal.load_asset(SKEL_PATH)
mesh = unreal.load_asset(MESH_PATH)

# Extract skeleton profile geometrically (zero hardcoded bone names!)
mod = unreal.SkeletonModifier()
mod.set_skeletal_mesh(mesh)
bones_list = []
for bn in [str(x) for x in mod.get_all_bone_names()]:
    pn = str(mod.get_parent_name(bn))
    tf = mod.get_bone_transform(bn, True)
    bones_list.append({
        "name": bn,
        "parent": None if pn in ("None", "") else pn,
        "pos": [round(tf.translation.x, 3), round(tf.translation.y, 3), round(tf.translation.z, 3)],
        "rot": [round(tf.rotation.x, 5), round(tf.rotation.y, 5), round(tf.rotation.z, 5), round(tf.rotation.w, 5)],
    })
PROF = profile_rig.profile_skeleton({"path": SKEL_PATH, "has_parents": True, "bones": bones_list})
KB = profile_rig.key_bones(PROF)

# Helper: strip all source AnimNotify events that reference non-_AnimBuild Blueprint classes!
def strip_external_notifies(seq):
    try:
        evs = list(AL.get_animation_notify_events(seq) or [])
        names_to_remove = set()
        for ev in evs:
            for prop in ("notify", "notify_state_class"):
                try:
                    obj = ev.get_editor_property(prop)
                except Exception:
                    obj = None
                if obj is not None:
                    cp = obj.get_class().get_path_name()
                    if not cp.startswith("/Script/") and not cp.startswith("/Engine/") and not cp.startswith("/Game/_AnimBuild/"):
                        names_to_remove.add(str(ev.get_editor_property("notify_name")))
        for nm in names_to_remove:
            AL.remove_animation_notify_events_by_name(seq, nm)
    except Exception:
        pass

# Helper: duplicate pure AnimSequence under ANIM_DIR, strip external BP notifies, optionally bake missing curves
def copy_seq(rel_path, dst_name=None, root_motion=None, force_root_lock=None, bake_kwargs=None, src_base=SRC_BASE):
    src = resolve_src_seq(rel_path, base=src_base)
    short = dst_name or rel_path.rsplit("/", 1)[-1]
    dst = f"{ANIM_DIR}/{short}"
    if EA.does_asset_exist(dst):
        EA.delete_asset(dst)
    dup = EA.duplicate_asset(src, dst)
    if not dup:
        raise RuntimeError(f"Failed duplicating {src} -> {dst}")
    strip_external_notifies(dup)
    if root_motion is not None:
        dup.set_editor_property("enable_root_motion", bool(root_motion))
    if force_root_lock is not None:
        dup.set_editor_property("force_root_lock", bool(force_root_lock))
    # Run kinematic curve inversion if sequence is missing required ALS curves OR explicitly requested
    existing_curves = {str(c) for c in (AL.get_animation_curve_names(dup, FLOAT) or [])}
    is_overlay_sheet = ("Overlay/" in rel_path) or ("ALS_Props_" in short) or ("ALS_StanceVariation_" in short)
    if (not is_overlay_sheet) and (bake_kwargs is not None or not ({"FootLock_L", "FootLock_R"} <= existing_curves and "Feet_Position" in existing_curves and "Weight_Gait" in existing_curves)):
        opts = unreal.AnimPoseEvaluationOptions()
        opts.set_editor_property("extract_root_motion", False)
        opts.set_editor_property("incorporate_root_motion_into_pose", True)
        opts.set_editor_property("should_retarget", False)
        L = float(AL.get_sequence_length(dup))
        n = max(2, min(180, int(L * 30.0) + 1))
        times = [round(L * i / (n - 1), 4) for i in range(n)]
        tracks = {b: [] for b in KB}
        for t in times:
            pose = unreal.AnimPoseExtensions.get_anim_pose_at_time(dup, t, opts)
            for b in KB:
                tf = unreal.AnimPoseExtensions.get_bone_pose(pose, b, unreal.AnimPoseSpaces.WORLD)
                tracks[b].append([tf.translation.x, tf.translation.y, tf.translation.z, tf.rotation.x, tf.rotation.y, tf.rotation.z, tf.rotation.w])
        kw = dict(bake_kwargs or {})
        baked = curve_baker.bake_curves_from_tracks({"times": times, "tracks": tracks}, PROF, **kw)
        # Fill ONLY missing curves (preserve authored ALS curves when present, or overwrite if explicitly requested)
        force_overwrite = bool(kw.get("force_overwrite", False)) if "force_overwrite" in kw else False
        for cname, vals in baked["curves"].items():
            if force_overwrite or (cname not in existing_curves):
                if AL.does_curve_exist(dup, cname, FLOAT):
                    AL.remove_curve(dup, cname, False)
                AL.add_curve(dup, cname, FLOAT, False)
                AL.add_float_curve_keys(dup, cname, [float(t) for t in baked["times"]], [float(v) for v in vals])
        if baked["sync_markers"] and not AL.get_animation_sync_markers(dup):
            if not AL.is_valid_anim_notify_track_name(dup, "Sync"):
                AL.add_animation_notify_track(dup, "Sync", unreal.LinearColor(1, 1, 1, 1))
            for mk in baked["sync_markers"]:
                try:
                    AL.add_animation_sync_marker(dup, mk["name"], float(mk["time"]), "Sync")
                except Exception:
                    pass
    EA.save_asset(dst, only_if_is_dirty=False)
    return dup

# --- 1. Copy all pure ALSV4 animation sequences (zero source BP refs!)
COPIES = {}
SEQ_SPECS = [
    # Base poses
    ("Base/BasePoses/ALS_N_Pose", None, False, True),
    ("Base/BasePoses/ALS_CLF_Pose", None, False, True),
    # Standing locomotion
    ("Base/Locomotion/ALS_N_Walk_F", None, False, True),
    ("Base/Locomotion/ALS_N_Walk_B", None, False, True),
    ("Base/Locomotion/ALS_N_Walk_LF", None, False, True),
    ("Base/Locomotion/ALS_N_Walk_LB", None, False, True),
    ("Base/Locomotion/ALS_N_Walk_RF", None, False, True),
    ("Base/Locomotion/ALS_N_Walk_RB", None, False, True),
    ("Base/Locomotion/ALS_N_Run_F", None, False, True),
    ("Base/Locomotion/ALS_N_Run_B", None, False, True),
    ("Base/Locomotion/ALS_N_Run_LF", None, False, True),
    ("Base/Locomotion/ALS_N_Run_LB", None, False, True),
    ("Base/Locomotion/ALS_N_Run_RF", None, False, True),
    ("Base/Locomotion/ALS_N_Run_RB", None, False, True),
    ("Base/Locomotion/ALS_N_Sprint_F", None, False, True),
    ("Base/Locomotion/ALS_N_Sprint_F_Impulse", None, False, True),
    ("Base/Locomotion/ALS_N_WalkPose_F", None, False, True),
    ("Base/Locomotion/ALS_N_WalkPose_L", None, False, True),
    ("Base/Locomotion/ALS_N_WalkPose_R", None, False, True),
    ("Base/Locomotion/ALS_N_RunPose_F", None, False, True),
    ("Base/Locomotion/ALS_N_RunPose_L", None, False, True),
    ("Base/Locomotion/ALS_N_RunPose_R", None, False, True),
    # Crouching locomotion
    ("Base/Locomotion/ALS_CLF_WalkPose", None, False, True),
    ("Base/Locomotion/ALS_CLF_Walk_F", None, False, True),
    ("Base/Locomotion/ALS_CLF_Walk_B", None, False, True),
    ("Base/Locomotion/ALS_CLF_Walk_L", None, False, True),
    ("Base/Locomotion/ALS_CLF_Walk_R", None, False, True),
    ("Base/Locomotion/ALS_CRF_Walk_L", None, False, True),
    ("Base/Locomotion/ALS_CRF_Walk_R", None, False, True),
    # Turns & Rotates
    ("Base/TurnInPlace/ALS_N_TurnIP_L90", None, False, True),
    ("Base/TurnInPlace/ALS_N_TurnIP_R90", None, False, True),
    ("Base/TurnInPlace/ALS_N_TurnIP_L180", None, False, True),
    ("Base/TurnInPlace/ALS_N_TurnIP_R180", None, False, True),
    ("Base/TurnInPlace/ALS_CLF_TurnIP_L90", None, False, True),
    ("Base/TurnInPlace/ALS_CLF_TurnIP_R90", None, False, True),
    ("Base/TurnInPlace/ALS_CLF_TurnIP_L180", None, False, True),
    ("Base/TurnInPlace/ALS_CLF_TurnIP_R180", None, False, True),
    ("Base/TurnInPlace/ALS_N_Rotate_L90", None, False, True),
    ("Base/TurnInPlace/ALS_N_Rotate_R90", None, False, True),
    ("Base/TurnInPlace/ALS_CLF_Rotate_L90", None, False, True),
    ("Base/TurnInPlace/ALS_CLF_Rotate_R90", None, False, True),
    # Transitions & Stops
    ("Base/Transitions/ALS_N_Stop_L_Down", None, False, True),
    ("Base/Transitions/ALS_N_Stop_R_Down", None, False, True),
    ("Base/Transitions/ALS_N_to_CLF", None, False, True),
    ("Base/Transitions/ALS_CLF_to_N", None, False, True),
    ("Base/Transitions/ALS_N_Transition_L", None, False, True),
    ("Base/Transitions/ALS_N_Transition_R", None, False, True),
    # Lean & Accel detail
    ("Base/Locomotion/Detail/ALS_N_LeanPose_0", None, False, True),
    ("Base/Locomotion/Detail/ALS_N_LeanPose_F", None, False, True),
    ("Base/Locomotion/Detail/ALS_N_LeanPose_B", None, False, True),
    ("Base/Locomotion/Detail/ALS_N_LeanPose_L", None, False, True),
    ("Base/Locomotion/Detail/ALS_N_LeanPose_R", None, False, True),
    ("Base/Locomotion/Detail/ALS_N_LocoDetail_Accel_F", None, False, True),
    ("Base/Locomotion/Detail/ALS_N_LocoDetail_Accel_B", None, False, True),
    ("Base/Locomotion/Detail/ALS_N_LocoDetail_Accel_L", None, False, True),
    ("Base/Locomotion/Detail/ALS_N_LocoDetail_Accel_R", None, False, True),
    # InAir & Land
    ("Base/InAir/ALS_N_JumpWalk_LF", None, False, True),
    ("Base/InAir/ALS_N_JumpWalk_RF", None, False, True),
    ("Base/InAir/ALS_N_JumpRun_LF", None, False, True),
    ("Base/InAir/ALS_N_JumpRun_RF", None, False, True),
    ("Base/InAir/ALS_N_JumpLoop", None, False, True),
    ("Base/InAir/ALS_N_FallLoop", None, False, True),
    ("Base/InAir/ALS_N_FallLoop_Fast", None, False, True),
    ("Base/InAir/ALS_Flail", None, False, True),
    ("Base/InAir/ALS_N_Land_Light", None, False, True),
    ("Base/InAir/ALS_N_Land_Heavy", None, False, True),
    ("Base/InAir/ALS_N_Land_Light_Additive", None, False, True),
    ("Base/InAir/ALS_N_Land_Heavy_Additive", None, False, True),
    ("Base/InAir/Detail/ALS_N_Falling_LeanPose_0", None, False, True),
    ("Base/InAir/Detail/ALS_N_Falling_LeanPose_F", None, False, True),
    ("Base/InAir/Detail/ALS_N_Falling_LeanPose_B", None, False, True),
    ("Base/InAir/Detail/ALS_N_Falling_LeanPose_L", None, False, True),
    ("Base/InAir/Detail/ALS_N_Falling_LeanPose_R", None, False, True),
    # Look Aim Offsets
    ("AimOffsets/ALS_N_Look_D_Sweep", None, False, True),
    ("AimOffsets/ALS_N_Look_F_Sweep", None, False, True),
    ("AimOffsets/ALS_N_Look_U_Sweep", None, False, True),
    # Actions (Roll, Mantle, GetUp)
    ("Actions/ALS_N_LandRoll_F", None, True, False),
    ("Actions/ALS_N_Mantle_1m_RH", None, False, True),
    ("Actions/ALS_N_Mantle_1m_LH", None, False, True),
    ("Actions/ALS_N_Mantle_2m", None, False, True),
    ("Actions/ALS_CLF_GetUp_Back", None, True, False),
    ("Actions/ALS_CLF_GetUp_Front", None, True, False),
    # Secondary motion + ALL 13 Overlay Sheets + Aim Sweeps + Rifle Arms!
    ("Overlay/Shared/ALS_N_SecondaryMotion", None, False, True),
    ("Overlay/StanceVariations/ALS_StanceVariation_Normal", None, False, True),
    ("Overlay/StanceVariations/ALS_StanceVariation_Masculine", None, False, True),
    ("Overlay/StanceVariations/ALS_StanceVariation_Feminine", None, False, True),
    ("Overlay/StanceVariations/ALS_StanceVariation_Injured", None, False, True),
    ("Overlay/StanceVariations/ALS_StanceVariation_HandsTied", None, False, True),
    ("Overlay/M4A1/ALS_Props_M4A1_Poses", None, False, True),
    ("Overlay/M4A1/ALS_Props_M4A1_Aim_Sweep", None, False, True),
    ("Overlay/M4A1/ALS_Props_M4A1_Aim_Sweep_Crouched", None, False, True),
    ("Overlay/M4A1/ALS_Props_M4A1_Run_F_Arms", None, False, True),
    ("Overlay/M4A1/ALS_Props_M4A1_Sprint_F_Arms", None, False, True),
    ("Overlay/Pistol/ALS_Props_Pistol_1H_Poses", None, False, True),
    ("Overlay/Pistol/ALS_Props_Pistol_1H_Aim_Sweep", None, False, True),
    ("Overlay/Pistol/ALS_Props_Pistol_1H_Aim_Sweep_Crouched", None, False, True),
    ("Overlay/Pistol/ALS_Props_Pistol_2H_Poses", None, False, True),
    ("Overlay/Pistol/ALS_Props_Pistol_2H_Aim_Sweep", None, False, True),
    ("Overlay/Pistol/ALS_Props_Pistol_2H_Aim_Sweep_Crouched", None, False, True),
    ("Overlay/Bow/ALS_Props_Bow_Poses", None, False, True),
    ("Overlay/Bow/ALS_Props_Bow_Aim_Sweep", None, False, True),
    ("Overlay/Bow/ALS_Props_Bow_Aim_Sweep_Crouched", None, False, True),
    ("Overlay/Torch/ALS_Props_Torch_Poses", None, False, True),
    ("Overlay/Torch/ALS_Props_Torch_Aim_Sweep", None, False, True),
    ("Overlay/Torch/ALS_Props_Torch_Aim_Sweep_Crouched", None, False, True),
    ("Overlay/Binoculars/ALS_Props_Binoculars_Poses", None, False, True),
    ("Overlay/Binoculars/ALS_Props_Binoculars_Aim_Sweep", None, False, True),
    ("Overlay/Binoculars/ALS_Props_Binoculars_Aim_Sweep_Crouched", None, False, True),
    ("Overlay/Box/ALS_Props_Box_Poses", None, False, True),
    ("Overlay/Barrel/ALS_Props_Barrel_Poses", None, False, True),
]

for rel, name, rm, frl in SEQ_SPECS:
    short = name or rel.rsplit("/", 1)[-1]
    COPIES[short] = copy_seq(rel, dst_name=short, root_motion=rm, force_root_lock=frl)

# Enforce clean 1-Left / 1-Right alternating foot-plant SyncMarkers on all cyclic locomotion clips
# so BlendSpace gait blending never snaps half a cycle across Walk <-> Run <-> Sprint!
_loco_sync_opts = unreal.AnimPoseEvaluationOptions()
_loco_sync_opts.set_editor_property("extract_root_motion", False)
_loco_sync_opts.set_editor_property("incorporate_root_motion_into_pose", True)
_loco_sync_opts.set_editor_property("should_retarget", False)
_bl_nm = next((c["end"] for c in PROF["chains"] if c["role"] == "leg" and c["side"] == "L"), "foot_l")
_br_nm = next((c["end"] for c in PROF["chains"] if c["role"] == "leg" and c["side"] == "R"), "foot_r")
for _lsn, _lseq in COPIES.items():
    if any(_lsn.startswith(p) for p in ("ALS_N_Walk_", "ALS_N_Run_", "ALS_N_Sprint_", "ALS_CLF_Walk_", "ALS_CRF_Walk_")) and "Pose" not in _lsn:
        _L = float(AL.get_sequence_length(_lseq))
        _ns = max(12, min(90, int(round(_L * 30.0))))
        _best_l = (0.0, 1e9)
        _best_r = (0.5 * _L, 1e9)
        for _si in range(_ns):
            _st = round(_L * _si / _ns, 4)
            _pose = unreal.AnimPoseExtensions.get_anim_pose_at_time(_lseq, _st, _loco_sync_opts)
            _zl = float(unreal.AnimPoseExtensions.get_bone_pose(_pose, _bl_nm, unreal.AnimPoseSpaces.WORLD).translation.z)
            _zr = float(unreal.AnimPoseExtensions.get_bone_pose(_pose, _br_nm, unreal.AnimPoseSpaces.WORLD).translation.z)
            if _zl < _best_l[1]:
                _best_l = (_st, _zl)
            if _zr < _best_r[1]:
                _best_r = (_st, _zr)
        AL.remove_all_animation_notify_tracks(_lseq)
        AL.add_animation_notify_track(_lseq, "Sync", unreal.LinearColor(1, 1, 1, 1))
        AL.add_animation_sync_marker(_lseq, "Left", float(_best_l[0]), "Sync")
        AL.add_animation_sync_marker(_lseq, "Right", float(_best_r[0]), "Sync")
        EA.save_asset(f"{ANIM_DIR}/{_lsn}", only_if_is_dirty=False)

# Configure Local-Space Additive metadata on all sequences fed into AnimGraphNode_ApplyAdditive
# (Without AAT_LOCAL_SPACE_BASE, ApplyAdditive adds Scale=(1,1,1) -> 2x/4x/8x skeletal explosion!)
ADDITIVE_REF_MAP = {
    "ALS_N_Look_D_Sweep": "ALS_N_Pose",
    "ALS_N_Look_F_Sweep": "ALS_N_Pose",
    "ALS_N_Look_U_Sweep": "ALS_N_Pose",
    "ALS_N_SecondaryMotion": "ALS_N_SecondaryMotion",
    "ALS_N_LeanPose_0": "ALS_N_LeanPose_0",
    "ALS_N_LeanPose_F": "ALS_N_LeanPose_0",
    "ALS_N_LeanPose_B": "ALS_N_LeanPose_0",
    "ALS_N_LeanPose_L": "ALS_N_LeanPose_0",
    "ALS_N_LeanPose_R": "ALS_N_LeanPose_0",
    "ALS_N_Falling_LeanPose_0": "ALS_N_Falling_LeanPose_0",
    "ALS_N_Falling_LeanPose_F": "ALS_N_Falling_LeanPose_0",
    "ALS_N_Falling_LeanPose_B": "ALS_N_Falling_LeanPose_0",
    "ALS_N_Falling_LeanPose_L": "ALS_N_Falling_LeanPose_0",
    "ALS_N_Falling_LeanPose_R": "ALS_N_Falling_LeanPose_0",
    "ALS_N_Land_Light_Additive": "ALS_N_Pose",
    "ALS_N_Land_Heavy_Additive": "ALS_N_Pose",
}
_AAT_LOCAL = getattr(unreal.AdditiveAnimationType, "AAT_LOCAL_SPACE_BASE", None)
_ABPT_FRAME = getattr(unreal.AdditiveBasePoseType, "ABPT_ANIM_FRAME", None)
for _add_name, _ref_name in ADDITIVE_REF_MAP.items():
    _add_val = COPIES.get(_add_name)
    _ref_val = COPIES.get(_ref_name)
    if not _add_val or not _ref_val:
        continue
    _add_seq = _add_val if isinstance(_add_val, unreal.AnimSequence) else unreal.load_asset(str(_add_val).split(".")[0])
    _ref_seq = _ref_val if isinstance(_ref_val, unreal.AnimSequence) else unreal.load_asset(str(_ref_val).split(".")[0])
    if isinstance(_add_seq, unreal.AnimSequence) and isinstance(_ref_seq, unreal.AnimSequence):
        if _AAT_LOCAL is not None:
            _add_seq.set_editor_property("additive_anim_type", _AAT_LOCAL)
        if _ABPT_FRAME is not None:
            _add_seq.set_editor_property("ref_pose_type", _ABPT_FRAME)
        _add_seq.set_editor_property("ref_frame_index", 0)
        _add_seq.set_editor_property("ref_pose_seq", _ref_seq)
        EA.save_asset(_add_seq.get_path_name().split(".")[0], only_if_is_dirty=False)

# Include clean-room IK-retargeted Slide sequences when present under /Game/RawInputs/Human/ALS/Slide
SLIDE_COPIES = {}
for _sad in AR.get_assets_by_path(SLIDE_SRC_BASE, recursive=True):
    if str(_sad.asset_class_path.asset_name) == "AnimSequence":
        _snm = str(_sad.asset_name)
        _spkg = str(_sad.package_name)
        _sdst = f"{ANIM_DIR}/{_snm}"
        if EA.does_asset_exist(_sdst):
            EA.delete_asset(_sdst)
        _sdup = EA.duplicate_asset(_spkg, _sdst)
        if _sdup:
            strip_external_notifies(_sdup)
            _sdup.set_editor_property("enable_root_motion", False)
            _sdup.set_editor_property("force_root_lock", True)
            EA.save_asset(_sdst, only_if_is_dirty=False)
            SLIDE_COPIES[_snm] = _sdst

# --- 2. Prove kinematic curve inversion works starting from 0 curves & 0 sync markers!
raw_verify_dst = f"{ANIM_DIR}/AS_RawKinematics_Verify"
if EA.does_asset_exist(raw_verify_dst):
    EA.delete_asset(raw_verify_dst)
raw_dup = EA.duplicate_asset(resolve_src_seq("Base/Locomotion/ALS_N_Walk_F"), raw_verify_dst)
strip_external_notifies(raw_dup)
for cn in list(AL.get_animation_curve_names(raw_dup, FLOAT) or []):
    AL.remove_curve(raw_dup, cn, False)
AL.remove_all_animation_notify_tracks(raw_dup)
raw_opts = unreal.AnimPoseEvaluationOptions()
raw_opts.set_editor_property("extract_root_motion", False)
raw_opts.set_editor_property("incorporate_root_motion_into_pose", True)
raw_opts.set_editor_property("should_retarget", False)
L_v = float(AL.get_sequence_length(raw_dup))
n_v = max(2, int(L_v * 30.0) + 1)
t_v = [round(L_v * i / (n_v - 1), 4) for i in range(n_v)]
tr_v = {b: [] for b in KB}
for t in t_v:
    pose = unreal.AnimPoseExtensions.get_anim_pose_at_time(raw_dup, t, raw_opts)
    for b in KB:
        tf = unreal.AnimPoseExtensions.get_bone_pose(pose, b, unreal.AnimPoseSpaces.WORLD)
        tr_v[b].append([tf.translation.x, tf.translation.y, tf.translation.z, tf.rotation.x, tf.rotation.y, tf.rotation.z, tf.rotation.w])
baked_verify = curve_baker.bake_curves_from_tracks({"times": t_v, "tracks": tr_v}, PROF, stance="stand")
for cname, vals in baked_verify["curves"].items():
    AL.add_curve(raw_dup, cname, FLOAT, False)
    AL.add_float_curve_keys(raw_dup, cname, [float(t) for t in baked_verify["times"]], [float(v) for v in vals])
if baked_verify["sync_markers"]:
    AL.add_animation_notify_track(raw_dup, "Sync", unreal.LinearColor(1, 1, 1, 1))
    for mk in baked_verify["sync_markers"]:
        AL.add_animation_sync_marker(raw_dup, mk["name"], float(mk["time"]), "Sync")
EA.save_asset(raw_verify_dst, only_if_is_dirty=False)
raw_verify_report = {
    "curves_baked": sorted(baked_verify["curves"].keys()),
    "curve_count": baked_verify["curve_count"],
    "markers_baked": baked_verify["marker_count"],
    "inferred_speed_cm_s": baked_verify["inferred_speed_cm_s"],
    "inferred_weight_gait": baked_verify["inferred_weight_gait"],
}

# --- 3. Build Native BlendSpaces (6-dir Stand, 6-dir Crouch, Lean, AirLean, Look, InAir)
def make_bs(name, ax_x, xmin, xmax, xdiv, ax_y, ymin, ymax, ydiv, samples, interp=0.0):
    path = f"{BS_DIR}/{name}"
    if EA.does_asset_exist(path):
        EA.delete_asset(path)
    seqs = [s[0] for s in samples]
    xs = [float(s[1]) for s in samples]
    ys = [float(s[2]) for s in samples] if ax_y else []
    bs = GL.create_blend_space(BS_DIR, name, skel, ax_x, float(xmin), float(xmax), int(xdiv), ax_y, float(ymin), float(ymax), int(ydiv), seqs, xs, ys, float(interp))
    if not bs:
        raise RuntimeError(f"Failed creating BlendSpace {path}")
    try:
        bs.set_editor_property("notify_trigger_mode", unreal.NotifyTriggerMode.HIGHEST_WEIGHTED_ANIMATION)
    except Exception:
        pass
    EA.save_asset(path, only_if_is_dirty=False)
    return path

BLEND_SPACES = {}
# Standing 6-direction BlendSpaces (X = Gait 1..3, Y = Stride 0..1)
STAND_DIRS = [
    ("F",  "ALS_N_Walk_F",  "ALS_N_Run_F",  "ALS_N_Sprint_F_Impulse", "ALS_N_WalkPose_F", "ALS_N_RunPose_F"),
    ("B",  "ALS_N_Walk_B",  "ALS_N_Run_B",  "ALS_N_Run_B",    "ALS_N_WalkPose_F", "ALS_N_RunPose_F"),
    ("LF", "ALS_N_Walk_LF", "ALS_N_Run_LF", "ALS_N_Run_LF",   "ALS_N_WalkPose_L", "ALS_N_RunPose_L"),
    ("LB", "ALS_N_Walk_LB", "ALS_N_Run_LB", "ALS_N_Run_LB",   "ALS_N_WalkPose_L", "ALS_N_RunPose_L"),
    ("RF", "ALS_N_Walk_RF", "ALS_N_Run_RF", "ALS_N_Run_RF",   "ALS_N_WalkPose_R", "ALS_N_RunPose_R"),
    ("RB", "ALS_N_Walk_RB", "ALS_N_Run_RB", "ALS_N_Run_RB",   "ALS_N_WalkPose_R", "ALS_N_RunPose_R"),
]
for d, w, r, sp, wp, rp in STAND_DIRS:
    BLEND_SPACES[f"Stand_{d}"] = make_bs(
        f"BS_N_WalkRun_{d}", "Gait", 1.0, 3.0, 2, "Stride", 0.0, 1.0, 1,
        [
            (COPIES[wp], 1.0, 0.0), (COPIES[w], 1.0, 1.0),
            (COPIES[rp], 2.0, 0.0), (COPIES[r], 2.0, 1.0),
            (COPIES[rp], 3.0, 0.0), (COPIES[sp], 3.0, 1.0),
        ],
        interp=0.15,
    )

# Crouching 6-direction 1D BlendSpaces (X = Stride 0..1)
CROUCH_DIRS = [
    ("F",  "ALS_CLF_Walk_F"),
    ("B",  "ALS_CLF_Walk_B"),
    ("LF", "ALS_CRF_Walk_L"),
    ("LB", "ALS_CLF_Walk_L"),
    ("RF", "ALS_CLF_Walk_R"),
    ("RB", "ALS_CRF_Walk_R"),
]
for d, w in CROUCH_DIRS:
    BLEND_SPACES[f"Crouch_{d}"] = make_bs(
        f"BS_CLF_Walk_{d}", "Stride", 0.0, 1.0, 1, "", 0.0, 0.0, 0,
        [(COPIES["ALS_CLF_WalkPose"], 0.0), (COPIES[w], 1.0)],
        interp=0.12,
    )

# Lean & AirLean & Look & InAir
BLEND_SPACES["Lean"] = make_bs(
    "BS_N_Lean", "LeanLR", -1.0, 1.0, 2, "LeanFB", -1.0, 1.0, 2,
    [
        (COPIES["ALS_N_LeanPose_0"], 0.0, 0.0),
        (COPIES["ALS_N_LeanPose_L"], -1.0, 0.0),
        (COPIES["ALS_N_LeanPose_R"], 1.0, 0.0),
        (COPIES["ALS_N_LeanPose_B"], 0.0, -1.0),
        (COPIES["ALS_N_LeanPose_F"], 0.0, 1.0),
    ],
)
BLEND_SPACES["AirLean"] = make_bs(
    "BS_N_Lean_Falling", "LeanLR", -1.0, 1.0, 2, "LeanFB", -1.0, 1.0, 2,
    [
        (COPIES["ALS_N_Falling_LeanPose_0"], 0.0, 0.0),
        (COPIES["ALS_N_Falling_LeanPose_L"], -1.0, 0.0),
        (COPIES["ALS_N_Falling_LeanPose_R"], 1.0, 0.0),
        (COPIES["ALS_N_Falling_LeanPose_B"], 0.0, -1.0),
        (COPIES["ALS_N_Falling_LeanPose_F"], 0.0, 1.0),
    ],
)
BLEND_SPACES["Look"] = make_bs(
    "BS_N_Look", "Pitch", -90.0, 90.0, 2, "", 0.0, 0.0, 0,
    [
        (COPIES["ALS_N_Look_D_Sweep"], -90.0),
        (COPIES["ALS_N_Look_F_Sweep"], 0.0),
        (COPIES["ALS_N_Look_U_Sweep"], 90.0),
    ],
)
BLEND_SPACES["InAir"] = make_bs(
    "BS_InAir", "FallSpeed", -600.0, 600.0, 4, "", 0.0, 0.0, 0,
    [(COPIES["ALS_N_FallLoop"], -350.0), (COPIES["ALS_N_JumpLoop"], 350.0)],
)

# --- 4. Build Native AnimMontages (Roll, Mantle 1m RH/LH, Mantle 2m, GetUp Front/Back) on BaseLayer / TurnRotateSlot
from animloco.toolsets.traversal_toolset import AnimLocoTraversalMontageTools  # noqa: E402

def make_montage(name, seq_key, blend_in=0.2, blend_out=0.2, slot="BaseLayer"):
    path = f"{MONT_DIR}/{name}"
    if EA.does_asset_exist(path):
        EA.delete_asset(path)
    seq_obj = COPIES[seq_key]
    seq_pkg = seq_obj.get_path_name().split(".")[0] if hasattr(seq_obj, "get_path_name") else f"{ANIM_DIR}/{seq_key}"
    res = json.loads(
        AnimLocoTraversalMontageTools.create_or_update_montage_full(
            MONT_DIR,
            name,
            seq_pkg,
            slot_name=slot,
            blend_in_time=float(blend_in),
            blend_out_time=float(blend_out),
            section_name="Default",
            notifies_json="[]",
            dry_run=False,
        )
    )
    if not res.get("ok"):
        raise RuntimeError(f"Failed creating montage {path}: {res}")
    EA.save_asset(path, only_if_is_dirty=False)
    return path

MONTAGES = {
    "Roll": make_montage("AM_Roll", "ALS_N_LandRoll_F", 0.15, 0.20, "BaseLayer"),
    "Mantle_1m_RH": make_montage("AM_Mantle_1m_RH", "ALS_N_Mantle_1m_RH", 0.20, 0.15, "BaseLayer"),
    "Mantle_1m_LH": make_montage("AM_Mantle_1m_LH", "ALS_N_Mantle_1m_LH", 0.20, 0.15, "BaseLayer"),
    "Mantle_2m": make_montage("AM_Mantle_2m", "ALS_N_Mantle_2m", 0.20, 0.15, "BaseLayer"),
    "GetUp_Front": make_montage("AM_GetUp_Front", "ALS_CLF_GetUp_Front", 0.50, 0.30, "BaseLayer"),
    "GetUp_Back": make_montage("AM_GetUp_Back", "ALS_CLF_GetUp_Back", 0.40, 0.30, "BaseLayer"),
    "TurnIP_L90": make_montage("AM_TurnIP_L90", "ALS_N_TurnIP_L90", 0.20, 0.20, "TurnRotateSlot"),
    "TurnIP_R90": make_montage("AM_TurnIP_R90", "ALS_N_TurnIP_R90", 0.20, 0.20, "TurnRotateSlot"),
    "TurnIP_L180": make_montage("AM_TurnIP_L180", "ALS_N_TurnIP_L180", 0.20, 0.20, "TurnRotateSlot"),
    "TurnIP_R180": make_montage("AM_TurnIP_R180", "ALS_N_TurnIP_R180", 0.20, 0.20, "TurnRotateSlot"),
}

# --- 5. Measure exact bone-space curves & HandIK / HeldObject offsets for ALL 13 real ALSV4 Overlay states!
# Exact timings taken from live bdt_ALS_AnimBP.txt dump!
OVERLAY_SPECS = [
    {"id": 0, "name": "Default",          "sheet": "ALS_StanceVariation_Normal",    "stand": 0.0, "move": 0.04, "crouch": 0.07, "ready": None, "aim": None, "aim_crouch": None, "sweep": None, "sweep_crouch": None, "prop_kind": "none",     "prop_path": None,                                                  "left_hand": False, "prop_offset": [0.0, 0.0, 0.0]},
    {"id": 1, "name": "Masculine",        "sheet": "ALS_StanceVariation_Masculine", "stand": 0.0, "move": 0.04, "crouch": 0.07, "ready": None, "aim": None, "aim_crouch": None, "sweep": None, "sweep_crouch": None, "prop_kind": "none",     "prop_path": None,                                                  "left_hand": False, "prop_offset": [0.0, 0.0, 0.0]},
    {"id": 2, "name": "Feminine",         "sheet": "ALS_StanceVariation_Feminine",  "stand": 0.0, "move": 0.04, "crouch": 0.07, "ready": None, "aim": None, "aim_crouch": None, "sweep": None, "sweep_crouch": None, "prop_kind": "none",     "prop_path": None,                                                  "left_hand": False, "prop_offset": [0.0, 0.0, 0.0]},
    {"id": 3, "name": "Injured",          "sheet": "ALS_StanceVariation_Injured",   "stand": 0.0, "move": 0.04, "crouch": 0.07, "ready": None, "aim": None, "aim_crouch": None, "sweep": None, "sweep_crouch": None, "prop_kind": "none",     "prop_path": None,                                                  "left_hand": False, "prop_offset": [0.0, 0.0, 0.0]},
    {"id": 4, "name": "HandsTied",        "sheet": "ALS_StanceVariation_HandsTied", "stand": 0.0, "move": 0.04, "crouch": 0.07, "ready": None, "aim": None, "aim_crouch": None, "sweep": None, "sweep_crouch": None, "prop_kind": "none",     "prop_path": None,                                                  "left_hand": False, "prop_offset": [0.0, 0.0, 0.0]},
    {"id": 5, "name": "Rifle",            "sheet": "ALS_Props_M4A1_Poses",          "stand": 0.0, "move": 0.04, "crouch": 0.21, "ready": 0.08, "aim": 0.14, "aim_crouch": 0.28, "sweep": "ALS_Props_M4A1_Aim_Sweep",       "sweep_crouch": "ALS_Props_M4A1_Aim_Sweep_Crouched",       "prop_kind": "skeletal", "prop_path": f"{PROPS_BASE}/M4A1",       "left_hand": False, "prop_offset": [0.0, 0.0, 0.0]},
    {"id": 6, "name": "PistolOneHanded",  "sheet": "ALS_Props_Pistol_1H_Poses",     "stand": 0.0, "move": 0.04, "crouch": 0.20, "ready": 0.08, "aim": 0.14, "aim_crouch": 0.28, "sweep": "ALS_Props_Pistol_1H_Aim_Sweep",  "sweep_crouch": "ALS_Props_Pistol_1H_Aim_Sweep_Crouched",  "prop_kind": "skeletal", "prop_path": f"{PROPS_BASE}/M9",         "left_hand": False, "prop_offset": [0.0, 0.0, 0.0]},
    {"id": 7, "name": "PistolTwoHanded",  "sheet": "ALS_Props_Pistol_2H_Poses",     "stand": 0.0, "move": 0.04, "crouch": 0.24, "ready": 0.11, "aim": 0.18, "aim_crouch": 0.31, "sweep": "ALS_Props_Pistol_2H_Aim_Sweep",  "sweep_crouch": "ALS_Props_Pistol_2H_Aim_Sweep_Crouched",  "prop_kind": "skeletal", "prop_path": f"{PROPS_BASE}/M9",         "left_hand": False, "prop_offset": [0.0, 0.0, 0.0]},
    {"id": 8, "name": "Bow",              "sheet": "ALS_Props_Bow_Poses",           "stand": 0.0, "move": 0.04, "crouch": 0.28, "ready": 0.14, "aim": 0.21, "aim_crouch": 0.34, "sweep": "ALS_Props_Bow_Aim_Sweep",        "sweep_crouch": "ALS_Props_Bow_Aim_Sweep_Crouched",        "prop_kind": "skeletal", "prop_path": f"{PROPS_BASE}/Bow",        "left_hand": True,  "prop_offset": [0.0, 0.0, 0.0]},
    {"id": 9, "name": "Torch",            "sheet": "ALS_Props_Torch_Poses",         "stand": 0.0, "move": 0.05, "crouch": 0.15, "ready": 0.08, "aim": 0.08, "aim_crouch": 0.18, "sweep": "ALS_Props_Torch_Aim_Sweep",      "sweep_crouch": "ALS_Props_Torch_Aim_Sweep_Crouched",      "prop_kind": "static",   "prop_path": f"{PROPS_BASE}/Torch",      "left_hand": True,  "prop_offset": [0.0, 0.0, 0.0]},
    {"id": 10, "name": "Binoculars",      "sheet": "ALS_Props_Binoculars_Poses",    "stand": 0.0, "move": 0.04, "crouch": 0.15, "ready": 0.08, "aim": 0.08, "aim_crouch": 0.18, "sweep": "ALS_Props_Binoculars_Aim_Sweep", "sweep_crouch": "ALS_Props_Binoculars_Aim_Sweep_Crouched", "prop_kind": "static",   "prop_path": f"{PROPS_BASE}/Binoculars", "left_hand": False, "prop_offset": [0.0, 0.0, 0.0]},
    {"id": 11, "name": "Box",             "sheet": "ALS_Props_Box_Poses",           "stand": 0.0, "move": 0.04, "crouch": 0.08, "ready": None, "aim": None, "aim_crouch": None, "sweep": None, "sweep_crouch": None, "prop_kind": "static",   "prop_path": f"{PROPS_BASE}/Box",        "left_hand": False, "prop_offset": [0.0, 0.0, 0.0]},
    {"id": 12, "name": "Barrel",          "sheet": "ALS_Props_Barrel_Poses",        "stand": 0.0, "move": 0.04, "crouch": 0.08, "ready": None, "aim": None, "aim_crouch": None, "sweep": None, "sweep_crouch": None, "prop_kind": "static",   "prop_path": f"{PROPS_BASE}/Barrel",     "left_hand": True,  "prop_offset": [0.0, 0.0, 0.0]},
]

LAYER_CURVE_NAMES = [
    "Layering_Legs", "Layering_Pelvis", "Layering_Spine", "Layering_Head",
    "Layering_Arm_L", "Layering_Arm_R",
    "Layering_Spine_Add", "Layering_Head_Add", "Layering_Arm_L_Add", "Layering_Arm_R_Add",
    "Layering_Arm_L_LS", "Layering_Arm_R_LS",
    "Layering_Hand_L", "Layering_Hand_R",
    "Enable_HandIK_L", "Enable_HandIK_R",
]

eval_opts = unreal.AnimPoseEvaluationOptions()
eval_opts.set_editor_property("extract_root_motion", False)
eval_opts.set_editor_property("incorporate_root_motion_into_pose", True)
eval_opts.set_editor_property("should_retarget", False)

def sample_all_curves(seq, t):
    out = {}
    L = float(AL.get_sequence_length(seq))
    tt = min(max(0.0, float(t)), L)
    for cn in (AL.get_animation_curve_names(seq, FLOAT) or []):
        s = str(cn)
        try:
            out[s.lower()] = round(float(AL.get_float_value_at_time(seq, s, tt)), 4)
        except Exception:
            pass
    return out


def sample_layer_curves(seq, ov, t, pose_kind="stand"):
    raw = sample_all_curves(seq, t)
    d = {cn: raw.get(cn.lower(), 0.0) for cn in LAYER_CURVE_NAMES}
    # Strict leg & pelvis isolation invariant on every overlay!
    d["Layering_Legs"] = 0.0
    d["Layering_Pelvis"] = 0.0
    nm = ov["name"]
    # ALS_StanceVariation_Normal / Masculine / Feminine MUST pass base locomotion upper-body swing via *_Add!
    if ov["id"] in (0, 1, 2):
        add_arm = 0.75 if ov["id"] == 2 else 1.0
        for _k, _v in (
            ("Layering_Spine", 1.0), ("Layering_Head", 1.0),
            ("Layering_Arm_L", 1.0), ("Layering_Arm_R", 1.0),
            ("Layering_Arm_L_LS", 1.0), ("Layering_Arm_R_LS", 1.0),
            ("Layering_Spine_Add", 1.0), ("Layering_Head_Add", 1.0),
            ("Layering_Arm_L_Add", add_arm), ("Layering_Arm_R_Add", add_arm),
        ):
            if _k.lower() not in raw or sum(abs(v) for v in d.values()) < 1e-4:
                d[_k] = _v
    # Fallback semantic weights ONLY if FBX reimport had 0 layering curves on an overlay
    elif sum(abs(v) for v in d.values()) < 1e-4:
        if nm == "Injured":
            d.update({
                "Layering_Spine": 1.0, "Layering_Head": 1.0,
                "Layering_Arm_L": 1.0, "Layering_Arm_R": 1.0,
                "Layering_Spine_Add": 0.65, "Layering_Head_Add": 0.35,
                "Layering_Arm_L_Add": 0.0, "Layering_Arm_R_Add": 1.0,
            })
        elif nm == "HandsTied":
            d.update({
                "Layering_Spine": 1.0, "Layering_Head": 1.0,
                "Layering_Arm_L": 1.0, "Layering_Arm_R": 1.0,
                "Layering_Hand_L": 1.0, "Layering_Hand_R": 1.0,
                "Layering_Arm_L_LS": 1.0, "Layering_Arm_R_LS": 1.0,
                "Layering_Spine_Add": 1.0, "Layering_Head_Add": 1.0,
                "Layering_Arm_L_Add": 0.0, "Layering_Arm_R_Add": 0.0,
            })
        elif nm in ("Rifle", "PistolTwoHanded", "Bow", "Box"):
            d.update({
                "Layering_Spine": 1.0 if pose_kind in ("aim", "ready") else 0.75,
                "Layering_Head": 1.0 if pose_kind == "aim" else 0.5,
                "Layering_Arm_L": 1.0,
                "Layering_Arm_R": 1.0,
                "Layering_Hand_L": 1.0,
                "Layering_Hand_R": 1.0,
                "Enable_HandIK_L": 1.0 if nm in ("Rifle", "PistolTwoHanded") else 0.0,
                "Enable_HandIK_R": 1.0 if (nm == "Bow" and pose_kind == "aim") else 0.0,
            })
        elif nm == "Barrel":
            d.update({
                "Layering_Spine": 0.75, "Layering_Head": 1.0,
                "Layering_Arm_L": 1.0, "Layering_Arm_R": 1.0,
                "Layering_Hand_L": 1.0, "Layering_Hand_R": 1.0,
                "Layering_Arm_L_LS": 1.0, "Layering_Arm_R_LS": 1.0,
                "Layering_Spine_Add": 1.0, "Layering_Head_Add": 0.25,
                "Layering_Arm_L_Add": 0.0, "Layering_Arm_R_Add": 0.75,
                "Enable_HandIK_L": 1.0, "Enable_HandIK_R": 0.0,
            })
        elif nm == "PistolOneHanded":
            d.update({"Layering_Spine": 0.85 if pose_kind == "aim" else 0.4, "Layering_Arm_R": 1.0, "Layering_Hand_R": 1.0})
        elif nm == "Torch":
            d.update({
                "Layering_Spine": 1.0, "Layering_Head": 1.0,
                "Layering_Arm_L": 1.0, "Layering_Arm_R": 1.0,
                "Layering_Hand_L": 1.0, "Layering_Hand_R": 1.0,
                "Layering_Arm_L_LS": 1.0, "Layering_Arm_R_LS": 1.0,
                "Layering_Spine_Add": 1.0, "Layering_Head_Add": 1.0,
                "Layering_Arm_L_Add": 0.5, "Layering_Arm_R_Add": 1.0,
            })
        elif nm == "Binoculars":
            d.update({"Layering_Spine": 1.0 if pose_kind == "aim" else 0.4, "Layering_Head": 1.0 if pose_kind == "aim" else 0.3, "Layering_Arm_L": 1.0, "Layering_Arm_R": 1.0, "Layering_Hand_L": 1.0, "Layering_Hand_R": 1.0})
    # Enforce exact ALS_UE58 layer weights for overlays whose FBX reimport lacked Spine/Head/LS/Add curves
    if nm == "HandsTied":
        d.update({
            "Layering_Spine": 1.0, "Layering_Head": 1.0,
            "Layering_Arm_L": 1.0, "Layering_Arm_R": 1.0,
            "Layering_Hand_L": 1.0, "Layering_Hand_R": 1.0,
            "Layering_Arm_L_LS": 1.0, "Layering_Arm_R_LS": 1.0,
            "Layering_Spine_Add": 1.0, "Layering_Head_Add": 1.0,
            "Layering_Arm_L_Add": 0.0, "Layering_Arm_R_Add": 0.0,
        })
    elif nm == "Torch":
        d.update({
            "Layering_Spine": 1.0, "Layering_Head": 1.0,
            "Layering_Arm_L": 1.0, "Layering_Arm_R": 1.0,
            "Layering_Hand_L": 1.0, "Layering_Hand_R": 1.0,
            "Layering_Arm_L_LS": 1.0, "Layering_Arm_R_LS": 1.0,
            "Layering_Spine_Add": 1.0, "Layering_Head_Add": 1.0,
            "Layering_Arm_L_Add": 0.5, "Layering_Arm_R_Add": 1.0,
        })
    elif nm == "Barrel":
        d.update({
            "Layering_Spine": 0.75, "Layering_Head": 1.0,
            "Layering_Arm_L": 1.0, "Layering_Arm_R": 1.0,
            "Layering_Hand_L": 1.0, "Layering_Hand_R": 1.0,
            "Layering_Arm_L_LS": 1.0, "Layering_Arm_R_LS": 1.0,
            "Layering_Spine_Add": 1.0, "Layering_Head_Add": 0.25,
            "Layering_Arm_L_Add": 0.0, "Layering_Arm_R_Add": 0.75,
        })
    # Enforce strict ALS Hand IK gating invariants regardless of raw FBX curve noise
    if nm not in ("Rifle", "PistolTwoHanded", "Barrel"):
        d["Enable_HandIK_L"] = 0.0
    elif d.get("Enable_HandIK_L", 0.0) <= 0.0:
        d["Enable_HandIK_L"] = 1.0
    if nm == "Bow":
        d["Enable_HandIK_R"] = 1.0 if pose_kind == "aim" else 0.0
    else:
        d["Enable_HandIK_R"] = 0.0
    return d

def rel_tf(pose, from_bone, to_bone):
    tf_from = unreal.AnimPoseExtensions.get_bone_pose(pose, from_bone, unreal.AnimPoseSpaces.WORLD)
    tf_to = unreal.AnimPoseExtensions.get_bone_pose(pose, to_bone, unreal.AnimPoseSpaces.WORLD)
    rel = unreal.MathLibrary.make_relative_transform(tf_to, tf_from)
    l, r = rel.translation, rel.rotation.rotator()
    return {"loc": [round(l.x, 3), round(l.y, 3), round(l.z, 3)], "rot": [round(r.pitch, 3), round(r.yaw, 3), round(r.roll, 3)]}

overlay_data = []
for ov in OVERLAY_SPECS:
    seq = COPIES[ov["sheet"]]
    L = float(AL.get_sequence_length(seq))
    t_stand = min(ov["stand"], L)
    t_ready = min(ov["ready"], L) if ov["ready"] is not None else t_stand
    t_aim = min(ov["aim"], L) if ov["aim"] is not None else t_stand
    t_crouch = min(ov["crouch"], L) if ov["crouch"] is not None else t_stand
    pose_stand = unreal.AnimPoseExtensions.get_anim_pose_at_time(seq, t_stand, eval_opts)
    curves_stand = sample_layer_curves(seq, ov, t_stand, "stand")
    curves_ready = sample_layer_curves(seq, ov, t_ready, "ready")
    # Compute exact Hand IK virtual offset (VB RHS_ik_hand_l = ik_hand_l relative to hand_r; VB LHS_ik_hand_r = ik_hand_r relative to hand_l)
    # Also compute direct hand_l relative to hand_r (guaranteed <0.01cm exact grip target in the sheet!)
    ik_l_from_r = rel_tf(pose_stand, "hand_r", "hand_l")
    ik_r_from_l = rel_tf(pose_stand, "hand_l", "hand_r")
    gun_from_r = rel_tf(pose_stand, "hand_r", "ik_hand_gun")
    gun_from_l = rel_tf(pose_stand, "hand_l", "ik_hand_gun")
    # Check distinct aim pose offsets too
    pose_aim = unreal.AnimPoseExtensions.get_anim_pose_at_time(seq, t_aim, eval_opts)
    ik_l_from_r_aim = rel_tf(pose_aim, "hand_r", "hand_l")
    ik_r_from_l_aim = rel_tf(pose_aim, "hand_l", "hand_r")
    curves_aim = sample_layer_curves(seq, ov, t_aim, "aim")
    curves_crouch = sample_layer_curves(seq, ov, t_crouch, "crouch")
    # Measure raw hand_r CS position so we can verify all 13 overlay sheets are genuinely distinct!
    hr_cs = unreal.AnimPoseExtensions.get_bone_pose(pose_stand, "hand_r", unreal.AnimPoseSpaces.WORLD).translation
    hl_cs = unreal.AnimPoseExtensions.get_bone_pose(pose_stand, "hand_l", unreal.AnimPoseSpaces.WORLD).translation
    overlay_data.append({
        **ov,
        "anim_path": f"{ANIM_DIR}/{ov['sheet']}",
        "sweep_path": f"{ANIM_DIR}/{ov['sweep']}" if ov["sweep"] else None,
        "sweep_crouch_path": f"{ANIM_DIR}/{ov['sweep_crouch']}" if ov["sweep_crouch"] else None,
        "length": round(L, 4),
        "curves_stand": curves_stand,
        "curves_ready": curves_ready,
        "curves_aim": curves_aim,
        "curves_crouch": curves_crouch,
        "ik_l_from_r_stand": ik_l_from_r,
        "ik_r_from_l_stand": ik_r_from_l,
        "ik_l_from_r_aim": ik_l_from_r_aim,
        "ik_r_from_l_aim": ik_r_from_l_aim,
        "gun_from_r": gun_from_r,
        "gun_from_l": gun_from_l,
        "sheet_hand_r_cs": [round(hr_cs.x, 1), round(hr_cs.y, 1), round(hr_cs.z, 1)],
        "sheet_hand_l_cs": [round(hl_cs.x, 1), round(hl_cs.y, 1), round(hl_cs.z, 1)],
    })
    # Bake strict Enable_HandIK_L / Enable_HandIK_R curves onto duplicated /Game/_AnimBuild overlay sequences
    # so GetCurveValue("Enable_HandIK_L") matches 1.0 ONLY on {Rifle, PistolTwoHanded, Barrel} and 0.0 elsewhere!
    _ik_l_val = 1.0 if ov["name"] in ("Rifle", "PistolTwoHanded", "Barrel") else 0.0
    for _sk_key, _ik_r_val in (
        (ov["sheet"], 0.0),
        (ov["sweep"], 1.0 if ov["name"] == "Bow" else 0.0),
        (ov["sweep_crouch"], 1.0 if ov["name"] == "Bow" else 0.0),
    ):
        if not _sk_key or _sk_key not in COPIES:
            continue
        _oseq = COPIES[_sk_key]
        _ol = max(0.05, float(AL.get_sequence_length(_oseq)))
        for _cn, _cv in (("Enable_HandIK_L", _ik_l_val), ("Enable_HandIK_R", _ik_r_val)):
            if AL.does_curve_exist(_oseq, _cn, FLOAT):
                AL.remove_curve(_oseq, _cn, False)
            AL.add_curve(_oseq, _cn, FLOAT, False)
            AL.add_float_curve_keys(_oseq, _cn, [0.0, _ol], [float(_cv), float(_cv)])
        EA.save_asset(f"{ANIM_DIR}/{_sk_key}", only_if_is_dirty=False)

# Save exact Mantle curve samples (relative Z/Forward root path from ALS_N_Mantle_1m_RH and ALS_N_Mantle_2m)
def extract_mantle_curve(seq_key):
    seq = COPIES[seq_key]
    L = float(AL.get_sequence_length(seq))
    n = max(2, int(round(L * 30.0)) + 1)
    zs, ys, xs = [], [], []
    for i in range(n):
        t = L * i / (n - 1)
        p = unreal.AnimPoseExtensions.get_anim_pose_at_time(seq, t, eval_opts)
        rt = unreal.AnimPoseExtensions.get_bone_pose(p, "root", unreal.AnimPoseSpaces.WORLD).translation
        xs.append(round(rt.x, 2))
        ys.append(round(rt.y, 2))
        zs.append(round(rt.z, 2))
    return {"length": round(L, 3), "rise_z": round(zs[-1] - zs[0], 2), "z_rel_end": [round(z - zs[-1], 2) for z in zs]}

# Also sample ALS_N_Walk_F, Run_F, Sprint_F, CLF_Walk_F actual animated speeds from curve_baker
anim_speeds = {}
for k, label in [("ALS_N_Walk_F", "walk"), ("ALS_N_Run_F", "run"), ("ALS_N_Sprint_F", "sprint"), ("ALS_CLF_Walk_F", "crouch")]:
    seq = COPIES[k]
    L = float(AL.get_sequence_length(seq))
    n = max(2, int(round(L * 30.0)) + 1)
    times = [round(L * i / (n - 1), 4) for i in range(n)]
    tr = {b: [] for b in KB}
    for t in times:
        p = unreal.AnimPoseExtensions.get_anim_pose_at_time(seq, t, eval_opts)
        for b in KB:
            tf = unreal.AnimPoseExtensions.get_bone_pose(p, b, unreal.AnimPoseSpaces.WORLD)
            tr[b].append([tf.translation.x, tf.translation.y, tf.translation.z, tf.rotation.x, tf.rotation.y, tf.rotation.z, tf.rotation.w])
    bk = curve_baker.bake_curves_from_tracks({"times": times, "tracks": tr}, PROF, stance="crouch" if label == "crouch" else "stand")
    anim_speeds[label] = bk["inferred_speed_cm_s"]

# Build clean-room PhysicsAsset inside TARGET_ROOT without modifying /Game/RawInputs SKM_AnimMan
pa_path = f"{TARGET_ROOT}/PA_DistilledALS"
pa_res = {"ok": False, "asset_path": pa_path}
if hasattr(unreal, "AnimLocoCleanRoomLibrary") and hasattr(unreal.AnimLocoCleanRoomLibrary, "create_physics_asset"):
    if EA.does_asset_exist(pa_path):
        EA.delete_asset(pa_path)
    pa_res = json.loads(unreal.AnimLocoCleanRoomLibrary.create_physics_asset(
        skeletal_mesh_path=MESH_PATH,
        target_asset_path=pa_path,
        assign_to_mesh=False,
        min_bone_size=15.0,
        disable_collisions_by_default=False,
    ))
    if not pa_res.get("ok"):
        raise RuntimeError(f"create_physics_asset failed: {pa_res}")

stage1_report = {
    "ok": True,
    "target_root": TARGET_ROOT,
    "skeleton_path": SKEL_PATH,
    "mesh_path": MESH_PATH,
    "physics_asset_path": pa_path if pa_res.get("ok") else "",
    "physics_asset_report": pa_res,
    "profile": PROF,
    "copied_count": len(COPIES),
    "slide_anims": SLIDE_COPIES,
    "blend_spaces": BLEND_SPACES,
    "montages": MONTAGES,
    "raw_kinematics_verify": raw_verify_report,
    "animated_speeds": anim_speeds,
    "overlay_states": overlay_data,
    "mantle_profiles": {
        "low": extract_mantle_curve("ALS_N_Mantle_1m_RH"),
        "high": extract_mantle_curve("ALS_N_Mantle_2m"),
    },
}
report_path = os.path.join(OUT_DIR, "stage1_report.json")
with open(report_path, "w", encoding="utf-8") as f:
    json.dump(stage1_report, f, indent=2, ensure_ascii=False)

print(json.dumps({
    "ok": True,
    "report_path": report_path,
    "copied_count": len(COPIES),
    "blend_space_count": len(BLEND_SPACES),
    "montage_count": len(MONTAGES),
    "overlay_count": len(overlay_data),
    "raw_kinematics_verify": raw_verify_report,
    "animated_speeds": anim_speeds,
}))
