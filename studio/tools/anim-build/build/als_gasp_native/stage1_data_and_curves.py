"""Stage 1 (In-Editor): Recipe- and intake-driven ALS-GASP hybrid data layer builder.

Creates strictly under PARAMS["target_root"] (/Game/_AnimBuild/DistilledALSGASP):
- Fresh UserDefinedEnums (E_Hybrid_Gait, E_Hybrid_Stance, E_Hybrid_MovementMode,
  E_Hybrid_MovementState, E_Hybrid_RotationMode, E_Hybrid_OverlayBase,
  E_Hybrid_OverlayPose, E_Hybrid_TraversalAction)
- Fresh UserDefinedStruct (F_Hybrid_TraversalInput)
- PoseSearchSchemas (PSS_Default, PSS_Idle, PSS_Stop, PSS_Jump) derived purely from
  pairing-manifest.json semantic slots (zero literal bone names!)
- PoseSearchNormalizationSet (PSN_Default_All)
- Populated PoseSearchDatabases (all stand/crouch locomotion, turn-in-place, jump, land; poses > 0)
- Fresh Traversal AnimMontages (Hurdle/Vault/Mantle/Climb) with MotionWarping notify states
  (FrontLedge, BackLedge, BackFloor) + CHT_Traversal
- Pure Overlay Pose isolation check/bake: verifies every overlay pose has Layering_Legs=0
  and Layering_Pelvis=0 (duplicates to target_root/OverlayPoses if curves are missing or nonzero!)
- Computes exact weapon HandIK_Left grip transform in primary hand/weapon bone space from
  pure pose kinematics + weapon mesh sockets.
"""

import glob
import json
import math
import os
import re
from collections import defaultdict

import unreal

from animloco.core import curve_baker
from animloco.toolsets.traversal_toolset import AnimLocoTraversalMontageTools

P = PARAMS
TARGET_ROOT = P["target_root"].rstrip("/")
if not TARGET_ROOT.startswith("/Game/_AnimBuild/"):
    raise RuntimeError(f"Refusing to write outside /Game/_AnimBuild/: {TARGET_ROOT}")

EA = unreal.EditorAssetLibrary
PS = unreal.AnimBuildPoseSearchLibrary
CH = unreal.AnimBuildChooserLibrary
ES = unreal.EnumStructService

RECIPE = json.load(open(P["recipe_path"], encoding="utf-8"))
EXT_PATH = P.get("ext_path") or os.path.join(os.path.dirname(P["recipe_path"]), "extensions", "gasp-traversal-and-slide.ext.json")
EXT = json.load(open(EXT_PATH, encoding="utf-8")) if os.path.exists(EXT_PATH) else {}
PAIRING = json.load(open(P["pairing_path"], encoding="utf-8"))
PROFILES = json.load(open(P["profiles_path"], encoding="utf-8"))["profiles"]
MANIFEST = json.load(open(P["manifest_path"], encoding="utf-8"))["anims"]
INTROSPECT = json.load(open(P["introspect_path"], encoding="utf-8"))

SKEL_OBJ_PATH = PAIRING["skeleton"]
SKEL_PKG_PATH = SKEL_OBJ_PATH.split(".")[0]
SKEL_ASSET = unreal.load_asset(SKEL_PKG_PATH)
if not SKEL_ASSET:
    raise RuntimeError(f"Skeleton not found: {SKEL_PKG_PATH}")

PROF = next(p for p in PROFILES if p["path"] == SKEL_OBJ_PATH)
SLOTS = PAIRING["semantic_slots"]
MORPH = PAIRING["morphology"]
BODY_BONE = SLOTS["@propulsion.body"]
LIMB_ENDS = list(SLOTS.get("@propulsion.limb[*].end") or [])
WAVE_BONES = list(SLOTS.get("@propulsion.wave[*]") or [])
OVERLAY_ROOT = SLOTS.get("@overlay.root") or BODY_BONE
FWD = PROF.get("forward") or [0.0, 1.0, 0.0]
HEADING_AXIS = "XYZ"[max(range(3), key=lambda i: abs(FWD[i]))]

BASE_MM = RECIPE["base_locomotion_motion_matching"]


def struct_from_text(cls, text):
    obj = cls()
    if not obj.import_text(text):
        raise RuntimeError(f"import_text failed for {cls.__name__}: {text}")
    return obj


def ensure_enum(name, values):
    pkg = f"{TARGET_ROOT}/Data/{name}"
    if EA.does_asset_exist(pkg):
        return unreal.load_asset(pkg)
    ep = ES.create_enum(f"{TARGET_ROOT}/Data", name)
    for v in values:
        ES.add_enum_value(ep, v, v)
    EA.save_asset(pkg, only_if_is_dirty=False)
    return unreal.load_asset(pkg)


def ensure_struct(name, props):
    pkg = f"{TARGET_ROOT}/Data/{name}"
    if EA.does_asset_exist(pkg):
        try:
            info = ES.get_struct_info(pkg)
            existing = {str(p.name) for p in (info.properties or [])}
        except Exception:
            existing = set()
        want = {p["name"] for p in props}
        if want.issubset(existing):
            return unreal.load_asset(pkg)
        EA.delete_asset(pkg)
    sp = ES.create_struct(f"{TARGET_ROOT}/Data", name)
    for prop in props:
        ES.add_struct_property(sp, prop["name"], prop["type"], prop.get("default", ""), prop.get("container", ""))
    EA.save_asset(pkg, only_if_is_dirty=False)
    return unreal.load_asset(pkg)


# --- 1. Fresh Enums & Structs
OVERLAY_BASE_NAMES = ["GASP", "ALS", "Masculine", "Feminine"]
OVERLAY_POSE_NAMES = [
    "Default",
    "Rifle",
    "Pistol1H",
    "Pistol2H",
    "Bow",
    "Torch",
    "Binoculars",
    "Box",
    "Barrel",
    "Injured",
    "HandsTied",
]

enums_created = {
    "E_Hybrid_Gait": ensure_enum("E_Hybrid_Gait", RECIPE["state_dimensions"]["gait_bands_by_morphology"][MORPH]),
    "E_Hybrid_Stance": ensure_enum("E_Hybrid_Stance", RECIPE["state_dimensions"]["stance"]),
    "E_Hybrid_MovementMode": ensure_enum("E_Hybrid_MovementMode", RECIPE["state_dimensions"]["movement_mode"]),
    "E_Hybrid_MovementState": ensure_enum("E_Hybrid_MovementState", RECIPE["state_dimensions"]["movement_state"]),
    "E_Hybrid_RotationMode": ensure_enum("E_Hybrid_RotationMode", RECIPE["state_dimensions"]["rotation_mode"]),
    "E_Hybrid_OverlayBase": ensure_enum("E_Hybrid_OverlayBase", OVERLAY_BASE_NAMES),
    "E_Hybrid_OverlayPose": ensure_enum("E_Hybrid_OverlayPose", OVERLAY_POSE_NAMES),
    "E_Hybrid_TraversalAction": ensure_enum("E_Hybrid_TraversalAction", BASE_MM["traversal"]["action_types"]),
}

trav_struct = ensure_struct(
    "F_Hybrid_TraversalInput",
    [
        {"name": "HasFrontLedge", "type": "bool", "default": "false"},
        {"name": "HasBackLedge", "type": "bool", "default": "false"},
        {"name": "HasBackFloor", "type": "bool", "default": "false"},
        {"name": "bIsInAir", "type": "bool", "default": "false"},
        {"name": "bLeftFoot", "type": "bool", "default": "false"},
        {"name": "bIsSprinting", "type": "bool", "default": "false"},
        {"name": "ObstacleHeight", "type": "float", "default": "0.0"},
        {"name": "ObstacleDepth", "type": "float", "default": "0.0"},
        {"name": "BackLedgeHeight", "type": "float", "default": "0.0"},
        {"name": "Speed", "type": "float", "default": "0.0"},
    ],
)

# --- 2. Build PoseSearch Schemas from recipe + semantic slots
def make_schema(name, spec):
    folder = f"{TARGET_ROOT}/PoseSearch"
    path = f"{folder}/{name}"
    schema = PS.create_schema_asset(folder, name, SKEL_ASSET)
    if not schema:
        raise RuntimeError(f"Failed creating schema {path}")
    rs = unreal.PoseSearchRoledSkeleton()
    rs.set_editor_property("skeleton", SKEL_ASSET)
    schema.set_editor_property("skeletons", [rs])
    schema.set_editor_property("sample_rate", int(spec.get("sample_rate", 30)))
    schema.set_editor_property("data_preprocessor", unreal.PoseSearchDataPreprocessor.NORMALIZE_WITH_COMMON_SCHEMA)

    traj = unreal.new_object(unreal.PoseSearchFeatureChannel_Trajectory, outer=schema)
    traj.set_editor_property("weight", float(spec.get("trajectory_weight", 1.0)))
    traj_samples = spec.get("trajectory_samples") or []
    if not traj_samples and "trajectory_offsets" in spec:
        traj_samples = [{"offset": o, "flags": 48, "weight": 1.0} for o in spec["trajectory_offsets"]]
    traj.set_editor_property(
        "samples",
        [
            struct_from_text(
                unreal.PoseSearchTrajectorySample,
                f"(Offset={float(s['offset'])},Flags={int(s['flags'])},Weight={float(s['weight'])})",
            )
            for s in traj_samples
        ],
    )

    group = unreal.new_object(unreal.PoseSearchFeatureChannel_Group, outer=schema)
    subs = []

    def add_bone_ch(cls, bone_name, weight, origin_bone=None, norm_group=None, strip=None):
        ch = unreal.new_object(cls, outer=group)
        ch.set_editor_property("bone", struct_from_text(unreal.BoneReference, f'(BoneName="{bone_name}")'))
        if origin_bone:
            ch.set_editor_property("origin_bone", struct_from_text(unreal.BoneReference, f'(BoneName="{origin_bone}")'))
        ch.set_editor_property("weight", float(weight))
        ch.set_editor_property("input_query_pose", unreal.InputQueryPose.USE_CONTINUING_POSE)
        if norm_group:
            ch.set_editor_property("normalization_group", norm_group)
        if strip:
            ch.set_editor_property("component_stripping", getattr(unreal.ComponentStrippingVector, strip))
        subs.append(ch)

    if MORPH == "aquatic_limbless":
        for wb in WAVE_BONES[:4]:
            add_bone_ch(unreal.PoseSearchFeatureChannel_Position, wb, 1.0)
        add_bone_ch(unreal.PoseSearchFeatureChannel_Heading, BODY_BONE, 0.3)
        curve_templates = []
    else:
        curve_templates = []
        for tmpl in spec.get("channel_templates") or []:
            ctype = tmpl["type"]
            if ctype == "curve":
                curve_templates.append(tmpl)
                continue
            w = float(tmpl.get("weight", 1.0))
            ng = tmpl.get("normalization_group")
            strip_map = {"StripZ": "STRIP_Z", "StripXY": "STRIP_XY"}
            strip = strip_map.get(tmpl.get("component_stripping"))
            if ctype == "position_relative":
                if len(LIMB_ENDS) == 2:
                    add_bone_ch(unreal.PoseSearchFeatureChannel_Position, LIMB_ENDS[0], w, LIMB_ENDS[1], ng, strip)
                else:
                    for b in LIMB_ENDS:
                        add_bone_ch(unreal.PoseSearchFeatureChannel_Position, b, w, BODY_BONE, ng, strip)
            elif ctype == "velocity_relative":
                if len(LIMB_ENDS) == 2:
                    add_bone_ch(unreal.PoseSearchFeatureChannel_Velocity, LIMB_ENDS[0], w, LIMB_ENDS[1], ng, strip)
                else:
                    for b in LIMB_ENDS:
                        add_bone_ch(unreal.PoseSearchFeatureChannel_Velocity, b, w, BODY_BONE, ng, strip)
            elif ctype == "velocity":
                for b in LIMB_ENDS:
                    add_bone_ch(unreal.PoseSearchFeatureChannel_Velocity, b, w, None, ng, strip)
            elif ctype == "position_bone":
                add_bone_ch(unreal.PoseSearchFeatureChannel_Position, tmpl["bone"], w, tmpl.get("origin_bone"), ng, strip)
            elif ctype == "heading":
                hb = tmpl.get("bone") or BODY_BONE
                add_bone_ch(unreal.PoseSearchFeatureChannel_Heading, hb, w, None, ng, strip)
                haxis = tmpl.get("heading_axis") or HEADING_AXIS
                subs[-1].set_editor_property("heading_axis", getattr(unreal.HeadingAxis, haxis))
            elif ctype == "pose":
                try:
                    pose_ch = unreal.new_object(unreal.PoseSearchFeatureChannel_Pose, outer=group)
                    try:
                        pose_ch.import_text(f'(Weight={w},SampledBones=((Reference=(BoneName="{BODY_BONE}"),Flags=6)),InputQueryPose=UseContinuingPose)')
                    except Exception:
                        pass
                    pose_ch.set_editor_property("weight", w)
                    pose_ch.set_editor_property("input_query_pose", unreal.InputQueryPose.USE_CONTINUING_POSE)
                    if BODY_BONE in pose_ch.export_text():
                        subs.append(pose_ch)
                    else:
                        add_bone_ch(unreal.PoseSearchFeatureChannel_Position, BODY_BONE, w, None, None, None)
                        add_bone_ch(unreal.PoseSearchFeatureChannel_Velocity, BODY_BONE, 0.5 * w, None, None, None)
                except Exception:
                    add_bone_ch(unreal.PoseSearchFeatureChannel_Position, BODY_BONE, w, None, None, None)
                    add_bone_ch(unreal.PoseSearchFeatureChannel_Velocity, BODY_BONE, 0.5 * w, None, None, None)

    group.set_editor_property("sub_channels", subs)
    schema.set_editor_property("channels", [traj, group] if subs else [traj])
    for ct in curve_templates:
        PS.add_schema_curve_channel(
            schema,
            unreal.Name(str(ct["curve_name"])),
            float(ct.get("weight", 1.0)),
            float(ct.get("sample_time_offset", 0.0)),
            bool(ct.get("b_use_character_pose", False)),
            unreal.Name(str(ct.get("normalization_group") or "None")),
        )
    EA.save_asset(path, only_if_is_dirty=False)
    return path, schema


schemas = {}
schema_keys = [("default", "PSS_Default"), ("idle", "PSS_Idle"), ("stop", "PSS_Stop"), ("jump", "PSS_Jump")]
if MORPH == "biped" and "loops" in (BASE_MM.get("pose_search_schemas") or {}):
    schema_keys.append(("loops", "PSS_Loops"))
for key, sname in schema_keys:
    schemas[key] = make_schema(sname, BASE_MM["pose_search_schemas"][key])
slide_ps = (EXT.get("slide") or {}).get("pose_search_schema") or {}
if slide_ps.get("entry_loop"):
    el_ps = slide_ps["entry_loop"]
    schemas["slide"] = make_schema(
        "PSS_Slide",
        {
            "sample_rate": el_ps["sample_rate"],
            "trajectory_weight": el_ps["trajectory_weight"],
            "trajectory_offsets": el_ps["trajectory_offsets"],
            "channel_templates": [
                {"type": "position_relative", "weight": el_ps["tip_position_weight"]},
                {"type": "velocity", "weight": el_ps["tip_velocity_weight"], "normalization_group": "TipVelZ"},
                {"type": "heading", "weight": 0.2, "component_stripping": "StripZ"},
            ],
        },
    )
else:
    schemas["slide"] = make_schema("PSS_Slide", BASE_MM["pose_search_schemas"].get("slide") or BASE_MM["pose_search_schemas"]["stop"])
if slide_ps.get("exit"):
    ex_ps = slide_ps["exit"]
    schemas["slide_exit"] = make_schema(
        "PSS_SlideExit",
        {
            "sample_rate": ex_ps["sample_rate"],
            "trajectory_weight": ex_ps["trajectory_weight"],
            "trajectory_offsets": ex_ps["trajectory_offsets"],
            "channel_templates": [
                {"type": "position_relative", "weight": ex_ps["tip_position_weight"]},
                {"type": "velocity", "weight": ex_ps["tip_velocity_weight"], "normalization_group": "TipVelZ"},
                {"type": "heading", "weight": 0.2, "component_stripping": "StripZ"},
            ],
        },
    )
else:
    schemas["slide_exit"] = make_schema("PSS_SlideExit", BASE_MM["pose_search_schemas"].get("slide_exit") or BASE_MM["pose_search_schemas"]["stop"])

# --- 3. Group pure locomotion AnimSequences from intake manifest (Neutral primary)
ROLE_GROUP = {
    "loop": "Loops",
    "path": "Loops",
    "start": "Starts",
    "stop": "Stops",
    "pivot": "Pivots",
    "idle": "Idles",
    "turn_in_place": "TurnInPlace",
}

grouped = defaultdict(list)
for a in MANIFEST:
    if a.get("skeleton") != SKEL_OBJ_PATH:
        continue
    pkg = a["path"].split(".")[0]
    # Exclude OverlaySystem pose snapshots from locomotion PoseSearch databases!
    if "/OverlaySystem/" in pkg or "/AimOffset/" in pkg or "/Flail/" in pkg or "/GetUp/" in pkg:
        continue
    style = a.get("style") or "Neutral"
    base_name = pkg.rsplit("/", 1)[-1]
    stance = (a.get("stance") or "stand").capitalize()
    cap = a.get("capability")
    role = a.get("role")
    gait = (a.get("gait") or "").capitalize()

    if cap == "slide":
        low = base_name.lower()
        if style != "Neutral" or "relaxed" in low:
            continue
        pose_key = "KneesOut" if "kneesout" in low else "FootOut"
        if "_out_" in low:
            if pose_key != "FootOut":
                continue
            gk_out = "Slide_Exit_Run" if "run" in low else ("Slide_Exit_Walk" if "walk" in low else ("Slide_Exit_Sprint" if "sprint" in low else "Slide_Exit_Idle"))
            grouped[gk_out].append(a["path"])
            alen_out = float((a.get("features") or {}).get("length") or a.get("length") or 0.0)
            if alen_out > 0.55:
                grouped.setdefault("_ranges", {})[(gk_out, a["path"])] = (0.0, 0.55)
        elif "_into" in low:
            if ("into_rfoot" in low or "into_lfoot" in low or "into_sprint" in low or low.endswith("_into")) and pose_key == "FootOut":
                grouped.setdefault("Slide_Into", []).append(a["path"])
                alen_into = float((a.get("features") or {}).get("length") or a.get("length") or 0.0)
                if alen_into > 1.35:
                    grouped.setdefault("_ranges", {})[("Slide_Into", a["path"])] = (0.75, 2.20)
        elif "_loop" in low:
            gk = f"Slide_{pose_key}"
            grouped[gk].append(a["path"])
        continue

    if style != "Neutral":
        continue

    if cap == "jump":
        if "across" in base_name.lower():
            continue
        if role in ("jump_start", "jump", "fall_start", "fall_loop"):
            j_gk = "Jumps_Far" if gait == "Sprint" else "Jumps"
            grouped[j_gk].append(a["path"])
            low_j = base_name.lower()
            if "loop_fall" not in low_j:
                try:
                    _jseq = unreal.load_asset(pkg)
                    _jlen = float(unreal.AnimationLibrary.get_sequence_length(_jseq))
                    _jopts = unreal.AnimPoseEvaluationOptions()
                    _jopts.set_editor_property("extract_root_motion", False)
                    _n_js = max(12, int(_jlen * 25) + 1)
                    _fzs = []
                    for _ji in range(_n_js):
                        _jt = min(_jlen, _ji * _jlen / (_n_js - 1))
                        _jp = unreal.AnimPoseExtensions.get_anim_pose_at_time(_jseq, _jt, _jopts)
                        _flz = float(unreal.AnimPoseExtensions.get_bone_pose(_jp, "foot_l", unreal.AnimPoseSpaces.WORLD).translation.z)
                        _frz = float(unreal.AnimPoseExtensions.get_bone_pose(_jp, "foot_r", unreal.AnimPoseSpaces.WORLD).translation.z)
                        _fzs.append((_jt, min(_flz, _frz), max(_flz, _frz)))
                    if "_off_" in low_j:
                        _t_air = next((_t for _t, _mn, _mx in _fzs if _mn < 6.0), _jlen * 0.45)
                        _j_lo = max(0.0, _t_air - 0.02)
                    else:
                        _t_air = next((_t for _t, _mn, _mx in _fzs if _mn > 18.0 or _mx > 30.0), 0.35 if ("_run" in low_j or "_sprint" in low_j or "_stand" in low_j) else 0.15)
                        _j_lo = max(0.0, _t_air - 0.03)
                    _j_hi = max(_j_lo + 0.15, _jlen)
                    grouped.setdefault("_ranges", {})[(j_gk, a["path"])] = (round(_j_lo, 3), round(_j_hi, 3))
                except Exception:
                    pass
        elif role == "land":
            if "roll" in base_name.lower():
                try:
                    _lr_seq = unreal.load_asset(pkg)
                    if isinstance(_lr_seq, unreal.AnimSequence) and not _lr_seq.get_editor_property("enable_root_motion"):
                        _lr_seq.set_editor_property("enable_root_motion", True)
                        EA.save_asset(pkg, only_if_is_dirty=False)
                except Exception:
                    pass
            w = "Heavy" if re.search(r"heavy|stumble", base_name, re.I) else "Light"
            g_lbl = gait if gait in ("Walk", "Run", "Sprint") else "Idle"
            grouped[f"Stand_{g_lbl}_Lands_{w}"].append(a["path"])
        continue

    if cap == "locomotion" and role in ROLE_GROUP:
        rg = ROLE_GROUP[role]
        low_b = base_name.lower()
        if "additive" in low_b or (rg == "Idles" and "break" in low_b):
            continue
        if "transition_" in low_b:
            if "_to_sprint" in low_b:
                grouped["Stand_Sprint_Starts"].append(a["path"])
            elif "_to_run" in low_b:
                grouped["Stand_Run_Starts"].append(a["path"])
            elif "_to_walk" in low_b:
                pass
            elif "stand_to_crouch" in low_b:
                grouped["Crouch_Idles"].append(a["path"])
                grouped.setdefault("_ranges", {})[("Crouch_Idles", a["path"])] = (0.14, 0.66)
            elif "crouch_to_stand" in low_b:
                grouped["Stand_Idles"].append(a["path"])
                grouped.setdefault("_ranges", {})[("Stand_Idles", a["path"])] = (0.0, 0.25)
            continue
        if any(k in low_b for k in ("prism", "_spin_", "circle")):
            continue
        if "box" in low_b:
            if stance == "Crouch":
                grouped["Crouch_Walk_Pivots"].append(a["path"])
            elif gait in ("Walk", "Run"):
                grouped[f"Stand_{gait}_Pivots"].append(a["path"])
            continue
        if "diamond" in low_b:
            if stance != "Crouch" and gait == "Sprint":
                grouped["Stand_Sprint_Pivots"].append(a["path"])
            continue
        if rg == "Loops" and "_turn_" in low_b:
            if stance != "Crouch" and gait in ("Walk", "Run", "Sprint"):
                pk = f"Stand_{gait}_Pivots"
                grouped[pk].append(a["path"])
                try:
                    _tseq = unreal.load_asset(pkg)
                    _tlen = float(unreal.AnimationLibrary.get_sequence_length(_tseq))
                    _topts = unreal.AnimPoseEvaluationOptions()
                    _topts.set_editor_property("extract_root_motion", False)
                    _n_ts = max(5, int(_tlen / 0.1) + 1)
                    _ys = []
                    for _ti in range(_n_ts):
                        _tt = min(_tlen, _ti * _tlen / (_n_ts - 1))
                        _tp = unreal.AnimPoseExtensions.get_anim_pose_at_time(_tseq, _tt, _topts)
                        _yw = float(unreal.AnimPoseExtensions.get_bone_pose(_tp, "root", unreal.AnimPoseSpaces.WORLD).rotation.rotator().yaw)
                        _ys.append((_tt, _yw))
                    _y0, _y1 = _ys[0][1], _ys[-1][1]
                    def _adiff(ya, yb):
                        return abs(((ya - yb + 180.0) % 360.0) - 180.0)
                    _t_lo = next((_t for _t, _y in _ys if _adiff(_y, _y0) >= 4.0), _tlen * 0.2)
                    _t_hi = next((_t for _t, _y in reversed(_ys) if _adiff(_y, _y1) >= 4.0), _tlen * 0.6)
                    _t_lo = round(max(0.0, _t_lo - 0.10), 3)
                    _t_hi = round(min(_tlen, max(_t_lo + 0.35, _t_hi + 0.10)), 3)
                    grouped.setdefault("_ranges", {})[(pk, a["path"])] = (_t_lo, _t_hi)
                except Exception:
                    pass
            continue
        if rg == "Loops" and any(k in low_b for k in ("hourglass", "_arc_", "_135_", "_180_", "shuffle")):
            continue
        if stance == "Crouch" and rg not in ("Idles", "TurnInPlace"):
            gait = "Walk"
        if rg in ("Idles", "TurnInPlace"):
            grouped[f"{stance}_{rg}"].append(a["path"])
        elif gait:
            gk = f"{stance}_{gait}_{rg}"
            grouped[gk].append(a["path"])
        elif stance == "Crouch" and rg == "Stops":
            grouped["Crouch_Walk_Stops"].append(a["path"])

slide_ranges = grouped.pop("_ranges", {})
if not grouped.get("Slide_Exit_Sprint") and grouped.get("Slide_Exit_Run"):
    grouped["Slide_Exit_Sprint"] = list(grouped["Slide_Exit_Run"])
    for ap in grouped["Slide_Exit_Sprint"]:
        if ("Slide_Exit_Run", ap) in slide_ranges:
            slide_ranges[("Slide_Exit_Sprint", ap)] = slide_ranges[("Slide_Exit_Run", ap)]

# --- 4. Build PoseSearchDatabases + NormalizationSet + Sync Indexing
recipe_db_specs = {d["id"]: d for d in BASE_MM["database_groups"]}
db_folder = f"{TARGET_ROOT}/PoseSearch/Databases"
ns_path = f"{TARGET_ROOT}/PoseSearch/PSN_Default_All"
unreal.AnimLocoGaspCoreLibrary.create_or_update_normalization_set(
    json.dumps({"package_path": f"{TARGET_ROOT}/PoseSearch", "asset_name": "PSN_Default_All", "target_path": ns_path, "dry_run": False, "databases": []})
)
norm_set = unreal.load_asset(ns_path)

# Pre-load cached intake bone tracks for clean-room biped footspeed_l/r curve baking
TRACKS_BY_PKG = {}
if MORPH == "biped":
    for _tf in sorted(glob.glob(os.path.join(os.path.dirname(P["manifest_path"]), "anims_*.json"))):
        try:
            for _e in json.load(open(_tf, encoding="utf-8")).get("anims", []):
                _epkg = str(_e.get("path", "")).split(".")[0]
                if _epkg and _e.get("times") and _e.get("tracks"):
                    TRACKS_BY_PKG[_epkg] = _e
        except Exception:
            pass

LOCO_DUP_CACHE = {}


def get_loco_anim_obj(ap, gid):
    src_pkg = ap.split(".")[0]
    if MORPH != "biped":
        return unreal.load_asset(src_pkg), src_pkg
    if src_pkg in LOCO_DUP_CACHE:
        return LOCO_DUP_CACHE[src_pkg]
    anim_name = src_pkg.rsplit("/", 1)[-1]
    dst_pkg = f"{TARGET_ROOT}/Animations/Locomotion/{anim_name}"
    dup = unreal.load_asset(dst_pkg) if EA.does_asset_exist(dst_pkg) else EA.duplicate_asset(src_pkg, dst_pkg)
    if not dup:
        return unreal.load_asset(src_pkg), src_pkg
    changed = False
    if isinstance(dup, unreal.AnimSequence):
        try:
            if not dup.get_editor_property("enable_root_motion"):
                dup.set_editor_property("enable_root_motion", True)
                changed = True
            if "roll" not in anim_name.lower() and not dup.get_editor_property("force_root_lock"):
                dup.set_editor_property("force_root_lock", True)
                changed = True
            low_n = anim_name.lower()
            target_rs = 1.13 if "stand_to_crouch" in low_n else (0.95 if "crouch_to_stand" in low_n else None)
            if target_rs is not None and abs(float(dup.get_editor_property("rate_scale")) - target_rs) > 1e-3:
                dup.set_editor_property("rate_scale", target_rs)
                changed = True
        except Exception:
            pass
        is_unplanted = ("Jumps" in gid) or (gid.startswith("Slide_") and not gid.startswith("Slide_Exit_"))
        is_idle = gid.endswith("_Idles")
        low_n = anim_name.lower()
        entry = TRACKS_BY_PKG.get(src_pkg)
        _al = unreal.AnimationLibrary
        _fc = unreal.RawCurveTrackTypes.RCT_FLOAT
        if (
            not P.get("force")
            and _al.does_curve_exist(dup, "Phase", _fc)
            and _al.does_curve_exist(dup, "footspeed_l", _fc)
            and _al.does_curve_exist(dup, "Enable_OrientationWarping", _fc)
            and _al.does_curve_exist(dup, "Enable_TurnInPlaceSteering", _fc)
        ):
            LOCO_DUP_CACHE[src_pkg] = (dup, dst_pkg)
            return dup, dst_pkg
        root_max_dy = 0.0
        if entry and entry.get("tracks") and entry["tracks"].get("root"):
            _r_samples = entry["tracks"]["root"]
            _yaws = [
                math.degrees(math.atan2(2.0 * (r[6] * r[5] + r[3] * r[4]), 1.0 - 2.0 * (r[4] * r[4] + r[5] * r[5])))
                for r in _r_samples if len(r) >= 7
            ]
            if _yaws:
                _y0 = _yaws[0]
                root_max_dy = max(abs((((_y - _y0) + 180.0) % 360.0) - 180.0) for _y in _yaws)
        is_ow_off = (
            any(k in low_n for k in ("turn", "reface", "pivot", "stop", "idle", "jump", "fall", "land", "slide", "transition_", "box", "diamond", "arc", "spin", "circle", "shuffle", "flail", "getup"))
            or any(sfx in gid for sfx in ("_Idles", "_TurnInPlace", "_Stops", "_Pivots", "Jumps", "_Lands_", "Slide_"))
            or (root_max_dy > 15.0)
        )
        ow_val = 0.0 if is_ow_off else 1.0
        tip_st_val = 1.0 if (("TurnInPlace" in gid) or ("idle_turn" in low_n)) else 0.0
        if is_unplanted:
            times = [0.0, max(0.1, float(dup.get_play_length()))]
            fl_vals = [100.0, 100.0]
            fr_vals = [100.0, 100.0]
            phase_vals = [0.0, 0.0]
        elif is_idle:
            times = [0.0, max(0.1, float(dup.get_play_length()))]
            fl_vals = [0.0, 0.0]
            fr_vals = [0.0, 0.0]
            phase_vals = [0.0, 0.0]
        elif entry:
            st_hint = "crouch" if "crouch" in gid.lower() else "stand"
            baked = curve_baker.bake_curves_from_tracks(
                {"times": entry["times"], "tracks": entry["tracks"]}, PROF, stance=st_hint
            )
            times = [float(t) for t in baked["times"]]
            lock_l = [float(v) for v in baked["curves"].get("FootLock_L", [1.0] * len(times))]
            lock_r = [float(v) for v in baked["curves"].get("FootLock_R", [1.0] * len(times))]
            fl_vals = [round((1.0 - v) * 100.0, 3) for v in lock_l]
            fr_vals = [round((1.0 - v) * 100.0, 3) for v in lock_r]
            def _stance_centers(locks, spds):
                segs = []
                in_seg = False
                s0 = 0
                for idx, lv in enumerate(locks):
                    if lv >= 0.5 and not in_seg:
                        in_seg, s0 = True, idx
                    elif lv < 0.5 and in_seg:
                        segs.append((s0, idx - 1))
                        in_seg = False
                if in_seg:
                    segs.append((s0, len(locks) - 1))
                if segs:
                    return [0.5 * (times[a0] + times[a1]) for a0, a1 in segs]
                if spds:
                    mi = min(range(len(spds)), key=lambda k: spds[k])
                    return [times[mi]]
                return []
            c_l = _stance_centers(lock_l, fl_vals)
            c_r = _stance_centers(lock_r, fr_vals)
            anchors = sorted([(t, 0.0) for t in c_l] + [(t, 1.0) for t in c_r], key=lambda x: x[0])
            merged = []
            for at, av in anchors:
                if merged and merged[-1][1] == av:
                    merged[-1] = (0.5 * (merged[-1][0] + at), av)
                else:
                    merged.append((at, av))
            span = max(0.2, times[-1] - times[0]) if len(times) >= 2 else 0.8
            if len(merged) >= 2:
                ext = []
                if merged[0][0] > times[0]:
                    ext.append((merged[-1][0] - span, merged[-1][1]))
                ext.extend(merged)
                if merged[-1][0] < times[-1]:
                    ext.append((merged[0][0] + span, merged[0][1]))
                phase_vals = []
                j = 0
                for tt in times:
                    while j + 1 < len(ext) - 1 and ext[j + 1][0] < tt:
                        j += 1
                    t0, v0 = ext[j]
                    t1, v1 = ext[j + 1]
                    alpha = 0.0 if abs(t1 - t0) < 1e-5 else max(0.0, min(1.0, (tt - t0) / (t1 - t0)))
                    phase_vals.append(round(v0 + alpha * (v1 - v0), 4))
            else:
                phase_vals = [round(1.0 - abs(2.0 * (((tt - times[0]) / span) % 1.0) - 1.0), 4) for tt in times]
        else:
            times = [0.0, max(0.1, float(dup.get_play_length()))]
            fl_vals = [0.0, 0.0]
            fr_vals = [0.0, 0.0]
            phase_vals = [0.0, 0.0]
        ow_vals = [ow_val] * len(times)
        tip_st_vals = [tip_st_val] * len(times)
        _ctrl = dup.get_editor_property("controller") if hasattr(dup, "get_editor_property") else None
        _br_open = False
        try:
            if _ctrl and hasattr(_ctrl, "open_bracket"):
                _ctrl.open_bracket("BakeCurves", False)
                _br_open = True
            for cname, vals in (
                ("footspeed_l", fl_vals),
                ("footspeed_r", fr_vals),
                ("Phase", phase_vals),
                ("Enable_OrientationWarping", ow_vals),
                ("Enable_TurnInPlaceSteering", tip_st_vals),
            ):
                if _al.does_curve_exist(dup, cname, _fc):
                    _al.remove_curve(dup, cname, False)
                _al.add_curve(dup, cname, _fc, False)
                _al.add_float_curve_keys(dup, cname, times, vals)
        finally:
            if _br_open:
                _ctrl.close_bracket(False)
        changed = True
    if changed:
        EA.save_asset(dst_pkg, only_if_is_dirty=False)
    LOCO_DUP_CACHE[src_pkg] = (dup, dst_pkg)
    return dup, dst_pkg


db_report = []
norm_db_paths = []
for gid, anims in sorted(grouped.items()):
    if not anims:
        continue
    rspec = recipe_db_specs.get(gid, {})
    if gid.startswith("Slide_Exit_"):
        s_key = "slide_exit"
    elif gid.startswith("Slide_"):
        s_key = "slide"
    elif "Jumps" in gid or "_Lands_" in gid:
        s_key = "jump"
    elif gid.endswith("_Stops"):
        s_key = "stop"
    elif gid.endswith("_Idles"):
        s_key = "idle"
    elif MORPH == "biped" and gid.endswith("_Loops") and "loops" in schemas:
        s_key = "loops"
    else:
        s_key = rspec.get("schema", "default")
    db_name = f"PSD_{gid}"
    db_path = f"{db_folder}/{db_name}"
    _, schema_obj = schemas[s_key]
    db = PS.create_database_asset(db_folder, db_name, schema_obj)
    if not db:
        raise RuntimeError(f"Failed creating DB {db_path}")
    PS.clear_database_animations(db)
    added = 0
    disable_res = bool(rspec.get("disable_reselection", True))
    for ap in sorted(set(anims)):
        anim_obj, anim_pkg = get_loco_anim_obj(ap, gid)
        if not anim_obj:
            continue
        # RootMotionFromMontagesOnly AnimInstances only lock root at (0,0,0) when enable_root_motion && force_root_lock are set.
        if MORPH != "biped" and isinstance(anim_obj, unreal.AnimSequence) and "roll" not in anim_pkg.rsplit("/", 1)[-1].lower():
            try:
                changed = False
                if not anim_obj.get_editor_property("enable_root_motion"):
                    anim_obj.set_editor_property("enable_root_motion", True)
                    changed = True
                if not anim_obj.get_editor_property("force_root_lock"):
                    anim_obj.set_editor_property("force_root_lock", True)
                    changed = True
                if changed:
                    EA.save_asset(anim_pkg, only_if_is_dirty=False)
            except Exception:
                pass
        st_t, en_t = slide_ranges.get((gid, ap), (0.0, 0.0))
        if PS.add_database_animation(db, anim_obj, unreal.PoseSearchMirrorOption.UNMIRRORED_ONLY, disable_res, st_t, en_t):
            added += 1
    db.set_editor_property("continuing_pose_cost_bias", -10.0 if gid == "Slide_Into" else (-0.50 if gid.startswith("Slide_") else (-1.50 if "Jumps" in gid else float(rspec.get("continuing_pose_cost_bias", -0.01)))))
    db.set_editor_property("base_cost_bias", float(rspec.get("base_cost_bias", 0.0)))
    db.set_editor_property("looping_cost_bias", float(rspec.get("looping_cost_bias", -0.005)))
    tags = list(rspec.get("tags", ["TurnInPlace"] if "TurnInPlace" in gid else (["Stops"] if gid.endswith("_Stops") else (["Pivots"] if gid.endswith("_Pivots") else (["Loops"] if gid.endswith("_Loops") else [])))))
    db.set_editor_property("tags", [unreal.Name(t) for t in tags])
    db.set_editor_property("pose_search_mode", unreal.PoseSearchMode.PCAKD_TREE if added >= 2 else unreal.PoseSearchMode.BRUTE_FORCE)
    if norm_set:
        db.set_editor_property("normalization_set", norm_set)
    poses = PS.build_database_index(db)
    if poses <= 0:
        db.set_editor_property("pose_search_mode", unreal.PoseSearchMode.BRUTE_FORCE)
        poses = PS.build_database_index(db)
    EA.save_asset(db_path, only_if_is_dirty=False)
    norm_db_paths.append(db_path)
    db_report.append({"id": gid, "path": db_path, "schema": s_key, "anims": added, "poses": poses, "tags": tags})

if norm_set:
    unreal.AnimLocoGaspCoreLibrary.create_or_update_normalization_set(
        json.dumps({
            "package_path": f"{TARGET_ROOT}/PoseSearch",
            "asset_name": "PSN_Default_All",
            "target_path": ns_path,
            "dry_run": False,
            "databases": norm_db_paths,
        })
    )
    EA.save_asset(ns_path, only_if_is_dirty=False)
    for _dbp in norm_db_paths:
        _dbo = unreal.load_asset(_dbp)
        if _dbo:
            _p = PS.build_database_index(_dbo)
            if _p <= 0:
                _dbo.set_editor_property("pose_search_mode", unreal.PoseSearchMode.BRUTE_FORCE)
                _p = PS.build_database_index(_dbo)
            EA.save_asset(_dbp, only_if_is_dirty=False)
            for _row in db_report:
                if _row["path"] == _dbp:
                    _row["poses"] = _p

# --- 4b. Native AimOffset 2D BlendSpaces (BS_Neutral_AO_Stand / BS_Neutral_AO_Crouch) from pure M_Neutral_AO_* AnimSequences!
aim_offset_meta = {}
if MORPH == "biped":
    ao_clips = [a for a in MANIFEST if a.get("skeleton") == SKEL_OBJ_PATH and "_neutral_ao_" in a["path"].lower()]
    for stance_tok, bs_name in (("stand", "BS_Neutral_AO_Stand"), ("crouch", "BS_Neutral_AO_Crouch")):
        samples = []
        base_seq_path = ""
        for a in ao_clips:
            bname = a["path"].rsplit("/", 1)[-1].split(".")[0]
            m = re.match(rf"^M_Neutral_AO_{stance_tok}_X([+-]?\d+)_Y([+-]?\d+)$", bname, re.IGNORECASE)
            if not m:
                continue
            x_yaw, y_pitch = float(m.group(1)), float(m.group(2))
            seq_pkg = a["path"].split(".")[0]
            seq_obj = unreal.load_asset(seq_pkg)
            if seq_obj:
                samples.append((seq_obj, x_yaw, y_pitch))
                if abs(x_yaw) < 0.1 and abs(y_pitch) < 0.1:
                    base_seq_path = seq_pkg
        if samples and base_seq_path:
            bs_dir = f"{TARGET_ROOT}/BlendSpaces"
            bs_path = f"{bs_dir}/{bs_name}"
            if EA.does_asset_exist(bs_path):
                EA.delete_asset(bs_path)
            bs_obj = unreal.AnimBuildGraphLibrary.create_blend_space(
                bs_dir, bs_name, SKEL_ASSET,
                "Yaw", -135.0, 135.0, 6,
                "Pitch", -90.0, 90.0, 2,
                [s[0] for s in samples], [s[1] for s in samples], [s[2] for s in samples], 0.12,
            )
            if bs_obj:
                EA.save_asset(bs_path, only_if_is_dirty=False)
                aim_offset_meta[stance_tok] = {
                    "blend_space": bs_path,
                    "base_seq": base_seq_path,
                    "sample_count": len(samples),
                }

# --- 5. Fresh Traversal Montages with MotionWarping targets (from pure AnimSequences!)
trav_clips = sorted(
    [a for a in MANIFEST if a.get("skeleton") == SKEL_OBJ_PATH and a.get("capability") == "traversal"],
    key=lambda x: x["path"],
)


def pick_trav(patterns):
    for allow_catch in (False, True):
        for pat in patterns:
            for a in trav_clips:
                b = a["path"].rsplit("/", 1)[-1].split(".")[0].lower()
                if (not allow_catch) and "catch" in b:
                    continue
                if re.search(pat, b):
                    return a
    return None


montage_specs = [
    ("AM_Traversal_Catch_Hurdle_Low", [r"neutral.*catch_hurdle.*low.*stand", r"catch_hurdle.*low"]),
    ("AM_Traversal_Catch_Hurdle_Med", [r"neutral.*catch_hurdle.*med.*stand", r"catch_hurdle.*med"]),
    ("AM_Traversal_Catch_Hurdle_High", [r"neutral.*catch_hurdle.*high.*stand", r"catch_hurdle.*high"]),
    ("AM_Traversal_Hurdle_Low", [r"neutral.*hurdle.*1_0.*stand", r"neutral.*hurdle.*low.*stand", r"hurdle.*low"]),
    ("AM_Traversal_Hurdle_Med", [r"neutral.*hurdle.*1_5.*stand", r"neutral.*hurdle.*1_0.*stand", r"neutral.*hurdle.*med.*stand", r"hurdle.*med"]),
    ("AM_Traversal_Hurdle_High", [r"neutral.*hurdle.*2_0.*stand", r"neutral.*hurdle.*1_0.*stand", r"neutral.*hurdle.*high.*stand", r"hurdle.*high"]),
    ("AM_Traversal_Vault_Low", [r"neutral.*vault.*1_0.*stand", r"neutral.*vault.*low", r"vault.*low"]),
    ("AM_Traversal_Vault_High", [r"neutral.*vault.*1_0.*stand", r"neutral.*vault.*high", r"vault.*1_5", r"vault"]),
    ("AM_Traversal_Mantle_Low", [r"neutral.*mantle.*1_0.*stand", r"neutral.*mantle.*low.*stand", r"mantle.*low"]),
    ("AM_Traversal_Mantle_Med", [r"neutral.*mantle.*1_5.*stand", r"neutral.*mantle.*1_0.*stand", r"neutral.*mantle.*med.*stand", r"mantle.*med"]),
    ("AM_Traversal_Mantle_High", [r"neutral.*mantle.*2_0.*stand", r"neutral.*climb.*2_5.*stand", r"neutral.*climb.*stand", r"neutral.*mantle.*high.*stand"]),
    ("AM_Traversal_Climb_High", [r"neutral.*climb.*2_5.*stand", r"neutral.*climb.*stand", r"neutral.*climb.*2_5", r"climb"]),
]

montage_folder = f"{TARGET_ROOT}/Montages"
created_montages = {}
traversal_montage_meta = []
biped_spec_path = os.path.join(os.path.dirname(P["recipe_path"]), "biped_traversal_specs.json")
use_biped_spec = (MORPH == "biped" and os.path.exists(biped_spec_path))

if use_biped_spec:
    bspec = json.load(open(biped_spec_path, encoding="utf-8"))
    trav_by_base = {a["path"].rsplit("/", 1)[-1].split(".")[0].lower(): a for a in trav_clips}
    for mname, mcfg in bspec["montages"].items():
        clip = trav_by_base.get(mcfg["anim"].lower())
        if not clip:
            raise RuntimeError(f"Missing biped traversal clip {mcfg['anim']} for {mname}")
        length = max(0.4, float(clip["features"].get("length", mcfg["seq_len"])))
        scale = length / max(0.2, float(mcfg["seq_len"]))
        notifies = []
        for w in mcfg["mw"]:
            st = round(max(0.0, min(length - 0.03, float(w["start"]) * scale)), 4)
            dw = round(max(0.02, min(length - st, (float(w["end"]) - float(w["start"])) * scale)), 4)
            notifies.append({
                "type": "motion_warping",
                "start_time": st,
                "duration": dw,
                "properties": {
                    "root_motion_modifier": {
                        "warp_target_name": str(w["target"]),
                        "b_warp_translation": True,
                        "b_warp_rotation": bool(w["warp_rot"]),
                        "b_ignore_z_axis": False,
                        "bWarpToFeetLocation": True,
                        "WarpPointAnimProvider": str(w["provider"]),
                        "WarpPointAnimBoneName": str(w["bone"]),
                        "WarpRotationTimeMultiplier": float(w["rot_mult"]),
                        "RotationType": "Default",
                        "RotationMethod": "Slerp",
                        "AddTranslationEasingFunc": "Linear",
                    }
                },
            })
        mpath = f"{montage_folder}/{mname}"
        if EA.does_asset_exist(mpath):
            EA.delete_asset(mpath)
        res = json.loads(
            AnimLocoTraversalMontageTools.create_or_update_montage_full(
                montage_folder,
                mname,
                clip["path"].split(".")[0],
                slot_name="DefaultSlot",
                blend_in_time=float(mcfg["blend_in"]),
                blend_out_time=float(mcfg["blend_out"]),
                section_name="Default",
                notifies_json=json.dumps(notifies),
                dry_run=False,
            )
        )
        if not res.get("ok"):
            raise RuntimeError(f"Traversal montage {mname} failed: {res}")
        _eff_len = float(mcfg.get("eff_len") or length) * scale
        if 0.3 < _eff_len < length - 0.04:
            try:
                unreal.AnimMontageService.set_segment_end_position(mpath, 0, 0, float(_eff_len))
            except Exception:
                pass
        EA.save_asset(mpath, only_if_is_dirty=False)
        st_time = round(float(mcfg["start_time"]) * scale, 4)
        dur_time = round(max(0.35, float(mcfg["dur"]) * scale), 4)
        _fd_raw = mcfg.get("full_dur")
        if _fd_raw is None:
            _eff_s = float(mcfg.get("eff_len") or mcfg["seq_len"])
            _fd_raw = max(float(mcfg["dur"]), (_eff_s - float(mcfg["start_time"])) / max(0.2, float(mcfg.get("play_rate", 1.0))))
        full_dur_time = round(max(dur_time, float(_fd_raw) * scale), 4)
        pr_val = float(mcfg.get("play_rate", 1.0))
        entry = {
            "path": mpath,
            "source": clip["path"].split(".")[0],
            "ok": res.get("ok"),
            "length": length,
            "start_time": st_time,
            "dur": dur_time,
            "full_dur": full_dur_time,
            "play_rate": pr_val,
        }
        created_montages[mname] = entry
        traversal_montage_meta.append({"name": mname, **entry})
    for alias_name, target_name in bspec["legacy_aliases"].items():
        if target_name in created_montages:
            created_montages[alias_name] = dict(created_montages[target_name])
else:
    for mname, pats in montage_specs:
        clip = pick_trav(pats)
        if not clip:
            raise RuntimeError(f"Missing traversal source clip for {mname} (patterns={pats})")
        length = max(0.6, float(clip["features"].get("length", 1.2)))
        is_catch_hurdle = "Catch_Hurdle" in mname
        is_hurdle = "Hurdle" in mname
        is_vault = "Vault" in mname
        if is_catch_hurdle:
            sc = length / 4.0
            notifies = [
                {
                    "type": "motion_warping",
                    "start_time": round(0.8377 * sc, 4),
                    "duration": round((0.9713 - 0.8377) * sc, 4),
                    "properties": {
                        "root_motion_modifier": {
                            "warp_target_name": "FrontLedge",
                            "b_warp_translation": True,
                            "b_warp_rotation": True,
                            "b_ignore_z_axis": False,
                        }
                    },
                },
                {
                    "type": "motion_warping",
                    "start_time": round(1.38 * sc, 4),
                    "duration": round((1.56 - 1.38) * sc, 4),
                    "properties": {
                        "root_motion_modifier": {
                            "warp_target_name": "BackLedge",
                            "b_warp_translation": True,
                            "b_warp_rotation": False,
                            "b_ignore_z_axis": False,
                        }
                    },
                },
                {
                    "type": "motion_warping",
                    "start_time": round(1.57 * sc, 4),
                    "duration": round((1.78 - 1.57) * sc, 4),
                    "properties": {
                        "root_motion_modifier": {
                            "warp_target_name": "BackFloor",
                            "b_warp_translation": True,
                            "b_warp_rotation": False,
                            "b_ignore_z_axis": False,
                        }
                    },
                },
            ]
        else:
            notifies = [
                {
                    "type": "motion_warping",
                    "start_time": 0.0,
                    "duration": round(length * 0.42, 3),
                    "properties": {
                        "root_motion_modifier": {
                            "warp_target_name": "FrontLedge",
                            "b_warp_translation": True,
                            "b_warp_rotation": True,
                            "b_ignore_z_axis": False,
                        }
                    },
                },
                {
                    "type": "motion_warping",
                    "start_time": round(length * 0.43, 3),
                    "duration": round(length * (0.28 if (is_vault or is_hurdle) else 0.50), 3),
                    "properties": {
                        "root_motion_modifier": {
                            "warp_target_name": "BackLedge",
                            "b_warp_translation": True,
                            "b_warp_rotation": False,
                            "b_ignore_z_axis": False,
                        }
                    },
                },
            ]
            if is_hurdle or is_vault:
                notifies.append({
                    "type": "motion_warping",
                    "start_time": round(length * 0.72, 3),
                    "duration": round(length * 0.24, 3),
                    "properties": {
                        "root_motion_modifier": {
                            "warp_target_name": "BackFloor",
                            "b_warp_translation": True,
                            "b_warp_rotation": False,
                            "b_ignore_z_axis": False,
                        }
                    },
                })
        mpath = f"{montage_folder}/{mname}"
        if EA.does_asset_exist(mpath):
            EA.delete_asset(mpath)
        res = json.loads(
            AnimLocoTraversalMontageTools.create_or_update_montage_full(
                montage_folder,
                mname,
                clip["path"].split(".")[0],
                slot_name="DefaultSlot",
                blend_in_time=0.15,
                blend_out_time=0.20,
                section_name="Default",
                notifies_json=json.dumps(notifies),
                dry_run=False,
            )
        )
        if not res.get("ok"):
            raise RuntimeError(f"Traversal montage {mname} failed: {res}")
        EA.save_asset(mpath, only_if_is_dirty=False)
        created_montages[mname] = {"path": mpath, "source": clip["path"].split(".")[0], "ok": res.get("ok"), "length": length}

# --- 6. Build CHT_Traversal
cht_trav_path = f"{TARGET_ROOT}/Choosers/CHT_Traversal"
trav_sinfo = ES.get_struct_info(f"{TARGET_ROOT}/Data/F_Hybrid_TraversalInput")
resolved_trav_names = {}
tmp_cht = CH.create_chooser_table_with_struct(f"{TARGET_ROOT}/Choosers", "_tmp_resolve", trav_struct)
for p in trav_sinfo.properties:
    pname, pguid, ptype = str(p.name), str(p.guid), str(p.type)
    hit = None
    for cand in [pname] + [f"{pname}_{n}_{pguid}" for n in range(1, 30)]:
        CH.create_chooser_table_with_struct(f"{TARGET_ROOT}/Choosers", "_tmp_resolve", trav_struct)
        (CH.add_bool_column if ptype == "bool" else CH.add_float_range_column)(tmp_cht, cand)
        cl = [str(x) for x in CH.compile_chooser(tmp_cht)]
        if cl and "NOT COMPILED" not in cl[0] and "compiled" in cl[0]:
            hit = cand
            break
    resolved_trav_names[pname] = hit or pname
if EA.does_asset_exist(f"{TARGET_ROOT}/Choosers/_tmp_resolve"):
    EA.delete_asset(f"{TARGET_ROOT}/Choosers/_tmp_resolve")

cht_trav = CH.create_chooser_table_with_struct(f"{TARGET_ROOT}/Choosers", "CHT_Traversal", trav_struct)
if cht_trav:
    CH.add_bool_column(cht_trav, resolved_trav_names["HasFrontLedge"])
    CH.add_bool_column(cht_trav, resolved_trav_names["HasBackLedge"])
    CH.add_bool_column(cht_trav, resolved_trav_names["HasBackFloor"])
    CH.add_bool_column(cht_trav, resolved_trav_names["bIsInAir"])
    CH.add_bool_column(cht_trav, resolved_trav_names["bLeftFoot"])
    CH.add_bool_column(cht_trav, resolved_trav_names["bIsSprinting"])
    CH.add_float_range_column(cht_trav, resolved_trav_names["ObstacleHeight"])
    CH.add_float_range_column(cht_trav, resolved_trav_names["ObstacleDepth"])
    CH.add_float_range_column(cht_trav, resolved_trav_names["BackLedgeHeight"])
    CH.add_float_range_column(cht_trav, resolved_trav_names["Speed"])

    def add_trow(mkey, cells):
        if mkey in created_montages:
            obj = unreal.load_asset(created_montages[mkey]["path"])
            row_cells = list(cells)
            if len(row_cells) == 9:
                row_cells = row_cells[:5] + ["any"] + row_cells[5:]
            CH.add_chooser_row(cht_trav, obj, row_cells)

    if use_biped_spec:
        # Match GASPALS multi-variant Hurdle selection:
        # - bIsSprinting=true -> walk_F_V2 (S08c)
        # - bIsSprinting=false, 0..245 -> stand_F_V2 (S08b/S08e)
        # - bIsSprinting=false, 245..350 -> walk_F_V2
        # - 350..* -> run_F_V2 (S08)
        add_trow("AM_M_Neutral_Traversal_Hurdle_1_0_walk_F_V2_Lfoot", ["true", "true", "true", "false", "true", "true", "50,150", "0,60", "50,*", "0,*"])
        add_trow("AM_M_Neutral_Traversal_Hurdle_1_0_walk_F_V2_Rfoot", ["true", "true", "true", "false", "false", "true", "50,150", "0,60", "50,*", "0,*"])
        add_trow("AM_M_Neutral_Traversal_Hurdle_1_0_stand_F_V2_Lfoot", ["true", "true", "true", "false", "true", "false", "50,150", "0,60", "50,*", "0,245"])
        add_trow("AM_M_Neutral_Traversal_Hurdle_1_0_stand_F_V2_Rfoot", ["true", "true", "true", "false", "false", "false", "50,150", "0,60", "50,*", "0,245"])
        add_trow("AM_M_Neutral_Traversal_Hurdle_1_0_walk_F_V2_Lfoot", ["true", "true", "true", "false", "true", "false", "50,150", "0,60", "50,*", "245,350"])
        add_trow("AM_M_Neutral_Traversal_Hurdle_1_0_walk_F_V2_Rfoot", ["true", "true", "true", "false", "false", "false", "50,150", "0,60", "50,*", "245,350"])
        add_trow("AM_M_Neutral_Traversal_Hurdle_1_0_run_F_V2_Lfoot", ["true", "true", "true", "false", "true", "any", "50,150", "0,60", "50,*", "350,*"])
        add_trow("AM_M_Neutral_Traversal_Hurdle_1_0_run_F_V2_Rfoot", ["true", "true", "true", "false", "false", "any", "50,150", "0,60", "50,*", "350,*"])
        for crow in bspec["chooser_rows"]:
            add_trow(crow["montage"], crow["cells"])
    else:
        add_trow("AM_Traversal_Catch_Hurdle_Low", ["true", "true", "true", "any", "any", "0,80", "0,59", "50,*", "*,*"])
        add_trow("AM_Traversal_Catch_Hurdle_Med", ["true", "true", "true", "any", "any", "80,150", "0,59", "50,*", "*,*"])
        add_trow("AM_Traversal_Catch_Hurdle_High", ["true", "true", "true", "any", "any", "150,250", "0,59", "50,*", "*,*"])
        add_trow("AM_Traversal_Vault_Low", ["true", "true", "false", "any", "any", "0,140", "0,59", "*,*", "*,*"])
        add_trow("AM_Traversal_Vault_High", ["true", "true", "false", "any", "any", "140,250", "0,59", "*,*", "*,*"])
        add_trow("AM_Traversal_Mantle_Low", ["true", "any", "any", "any", "any", "0,130", "*,*", "*,*", "*,*"])
        add_trow("AM_Traversal_Mantle_Med", ["true", "any", "any", "any", "any", "130,185", "*,*", "*,*", "*,*"])
        add_trow("AM_Traversal_Mantle_High", ["true", "any", "any", "any", "any", "185,240", "*,*", "*,*", "*,*"])
        add_trow("AM_Traversal_Climb_High", ["true", "any", "any", "any", "any", "240,*", "*,*", "*,*", "*,*"])
    cht_trav.set_editor_property("output_object_type", unreal.AnimMontage)
    trav_compile = [str(x) for x in CH.compile_chooser(cht_trav)]
    EA.save_asset(cht_trav_path, only_if_is_dirty=False)
else:
    trav_compile = ["ERROR: could not create CHT_Traversal"]

# --- 7. Overlay Pose & Base Curve Isolation + Layering Curve Baking (strictly Layering_Legs == 0.0 and Layering_Pelvis == 0.0!)
FLOAT_CURVE = unreal.RawCurveTrackTypes.RCT_FLOAT

# Per-overlay Layering_* profiles matching GASPALS (Legs/Pelvis strictly 0.0; upper-body / arms / hands driven by overlay)
_OVERLAY_CURVE_PROFILES = {
    "Rifle":      {"Layering_Spine": 0.65, "Layering_Spine_Add": 1.0, "Layering_Head": 0.50, "Layering_Head_Add": 1.0, "Layering_Arm_L": 1.0, "Layering_Arm_L_Add": 1.0, "Layering_Arm_L_LS": 1.0, "Layering_Arm_R": 1.0, "Layering_Arm_R_Add": 1.0, "Layering_Arm_R_LS": 1.0, "Layering_Hand_L": 1.0, "Layering_Hand_R": 1.0, "Enable_HandIK_L": 1.0, "Enable_HandIK_R": 0.0},
    "Pistol2H":   {"Layering_Spine": 0.65, "Layering_Spine_Add": 1.0, "Layering_Head": 0.50, "Layering_Head_Add": 1.0, "Layering_Arm_L": 1.0, "Layering_Arm_L_Add": 1.0, "Layering_Arm_L_LS": 1.0, "Layering_Arm_R": 1.0, "Layering_Arm_R_Add": 1.0, "Layering_Arm_R_LS": 1.0, "Layering_Hand_L": 1.0, "Layering_Hand_R": 1.0, "Enable_HandIK_L": 1.0, "Enable_HandIK_R": 0.0},
    "Pistol1H":   {"Layering_Spine": 0.25, "Layering_Spine_Add": 1.0, "Layering_Head": 0.25, "Layering_Head_Add": 1.0, "Layering_Arm_L": 0.0, "Layering_Arm_L_Add": 1.0, "Layering_Arm_L_LS": 0.0, "Layering_Arm_R": 1.0, "Layering_Arm_R_Add": 1.0, "Layering_Arm_R_LS": 1.0, "Layering_Hand_L": 0.0, "Layering_Hand_R": 1.0, "Enable_HandIK_L": 0.0, "Enable_HandIK_R": 0.0},
    "Bow":        {"Layering_Spine": 0.65, "Layering_Spine_Add": 1.0, "Layering_Head": 0.50, "Layering_Head_Add": 1.0, "Layering_Arm_L": 1.0, "Layering_Arm_L_Add": 1.0, "Layering_Arm_L_LS": 1.0, "Layering_Arm_R": 1.0, "Layering_Arm_R_Add": 1.0, "Layering_Arm_R_LS": 1.0, "Layering_Hand_L": 1.0, "Layering_Hand_R": 1.0, "Enable_HandIK_L": 0.0, "Enable_HandIK_R": 0.0},
    "Torch":      {"Layering_Spine": 0.25, "Layering_Spine_Add": 1.0, "Layering_Head": 0.25, "Layering_Head_Add": 1.0, "Layering_Arm_L": 1.0, "Layering_Arm_L_Add": 1.0, "Layering_Arm_L_LS": 1.0, "Layering_Arm_R": 0.0, "Layering_Arm_R_Add": 1.0, "Layering_Arm_R_LS": 0.0, "Layering_Hand_L": 1.0, "Layering_Hand_R": 0.0, "Enable_HandIK_L": 0.0, "Enable_HandIK_R": 0.0},
    "Binoculars": {"Layering_Spine": 0.50, "Layering_Spine_Add": 1.0, "Layering_Head": 0.50, "Layering_Head_Add": 1.0, "Layering_Arm_L": 1.0, "Layering_Arm_L_Add": 1.0, "Layering_Arm_L_LS": 1.0, "Layering_Arm_R": 1.0, "Layering_Arm_R_Add": 1.0, "Layering_Arm_R_LS": 1.0, "Layering_Hand_L": 1.0, "Layering_Hand_R": 1.0, "Enable_HandIK_L": 0.0, "Enable_HandIK_R": 0.0},
    "Box":        {"Layering_Spine": 0.65, "Layering_Spine_Add": 1.0, "Layering_Head": 0.50, "Layering_Head_Add": 1.0, "Layering_Arm_L": 1.0, "Layering_Arm_L_Add": 1.0, "Layering_Arm_L_LS": 1.0, "Layering_Arm_R": 1.0, "Layering_Arm_R_Add": 1.0, "Layering_Arm_R_LS": 1.0, "Layering_Hand_L": 1.0, "Layering_Hand_R": 1.0, "Enable_HandIK_L": 0.0, "Enable_HandIK_R": 0.0},
    "Barrel":     {"Layering_Spine": 0.65, "Layering_Spine_Add": 1.0, "Layering_Head": 0.50, "Layering_Head_Add": 1.0, "Layering_Arm_L": 1.0, "Layering_Arm_L_Add": 1.0, "Layering_Arm_L_LS": 1.0, "Layering_Arm_R": 1.0, "Layering_Arm_R_Add": 1.0, "Layering_Arm_R_LS": 1.0, "Layering_Hand_L": 1.0, "Layering_Hand_R": 1.0, "Enable_HandIK_L": 0.0, "Enable_HandIK_R": 0.0},
    "Injured":    {"Layering_Spine": 0.50, "Layering_Spine_Add": 0.50, "Layering_Head": 0.50, "Layering_Head_Add": 0.50, "Layering_Arm_L": 1.0, "Layering_Arm_L_Add": 0.0, "Layering_Arm_L_LS": 1.0, "Layering_Arm_R": 1.0, "Layering_Arm_R_Add": 1.0, "Layering_Arm_R_LS": 1.0, "Layering_Hand_L": 1.0, "Layering_Hand_R": 0.0, "Enable_HandIK_L": 0.0, "Enable_HandIK_R": 0.0},
    "HandsTied":  {"Layering_Spine": 0.50, "Layering_Spine_Add": 1.0, "Layering_Head": 0.50, "Layering_Head_Add": 1.0, "Layering_Arm_L": 1.0, "Layering_Arm_L_Add": 0.0, "Layering_Arm_L_LS": 1.0, "Layering_Arm_R": 1.0, "Layering_Arm_R_Add": 0.0, "Layering_Arm_R_LS": 1.0, "Layering_Hand_L": 1.0, "Layering_Hand_R": 1.0, "Enable_HandIK_L": 0.0, "Enable_HandIK_R": 0.0},
}

def ensure_isolated_overlay_clip(src_pkg, folder_tag):
    """Return an AnimSequence path guaranteed to have Layering_Legs=0, Layering_Pelvis=0, and all Layering_* curves."""
    anim = unreal.load_asset(src_pkg)
    if not isinstance(anim, unreal.AnimSequence):
        return None, {"status": "missing"}
    cnames = {str(c) for c in unreal.AnimationLibrary.get_animation_curve_names(anim, FLOAT_CURVE)}
    vals = {}
    ok = ("Layering_Arm_R" in cnames and "Layering_Spine" in cnames)
    for cname in ("Layering_Legs", "Layering_Pelvis"):
        if cname not in cnames:
            ok = False
        else:
            _, vs = unreal.AnimationLibrary.get_float_keys(anim, cname)
            mv = max([abs(float(x)) for x in vs], default=0.0)
            vals[cname] = round(mv, 4)
            if mv > 0.001:
                ok = False
    if ok:
        return src_pkg, {"status": "source_clean", "curves": vals}
    # Duplicate into /Game/_AnimBuild/DistilledALSGASP/OverlayPoses/<folder_tag>/ and bake strict curves!
    dst_name = src_pkg.rsplit("/", 1)[-1] + "_Iso"
    dst_pkg = f"{TARGET_ROOT}/OverlayPoses/{folder_tag}/{dst_name}"
    if EA.does_asset_exist(dst_pkg):
        EA.delete_asset(dst_pkg)
    dup = EA.duplicate_asset(src_pkg, dst_pkg)
    if not dup:
        return src_pkg, {"status": "dup_failed"}
    frames = max(1, int(unreal.AnimationLibrary.get_num_frames(dup)))
    times = [float(unreal.AnimationLibrary.get_time_at_frame(dup, i)) for i in range(frames)]
    prof = dict(_OVERLAY_CURVE_PROFILES.get(folder_tag, {}))
    if folder_tag == "Bow" and "_relax_" in src_pkg.lower():
        prof.update({"Layering_Arm_R": 0.0, "Layering_Hand_R": 0.0})
    if ("_aim" in src_pkg.lower() or "_ready" in src_pkg.lower()) and folder_tag in ("Rifle", "Pistol2H", "Pistol1H", "Bow", "Torch"):
        prof.update({"Layering_Arm_L_LS": 0.0, "Layering_Arm_R_LS": 0.0})
    curve_items = [("Layering_Legs", 0.0), ("Layering_Pelvis", 0.0)] + sorted(prof.items())
    for cname, cval in curve_items:
        if unreal.AnimationLibrary.does_curve_exist(dup, cname, FLOAT_CURVE):
            unreal.AnimationLibrary.remove_curve(dup, cname, False)
        unreal.AnimationLibrary.add_curve(dup, cname, FLOAT_CURVE, False)
        unreal.AnimationLibrary.add_float_curve_keys(dup, cname, times, [float(cval)] * len(times))
    # Strip editor-only AnimationModifiersAssetUserData so duplicated pure clips carry zero source AnimModifier BP refs.
    try:
        dup.set_editor_property("asset_user_data", [])
    except Exception:
        pass
    EA.save_asset(dst_pkg, only_if_is_dirty=False)
    return dst_pkg, {"status": "baked_copy", "source": src_pkg, "baked_legs_pelvis": 0.0, "baked_curves": len(curve_items)}

overlay_pose_assets = INTROSPECT.get("overlay_pose_assets") or {}
overlay_base_assets = INTROSPECT.get("overlay_base_assets") or {}

overlay_pose_resolved = {}
isolation_stats = {"source_clean": 0, "baked_copy": 0, "missing": 0}
for folder, paths in sorted(overlay_pose_assets.items()):
    clean_map = {}
    for p in paths:
        name = p.rsplit("/", 1)[-1]
        if name.startswith("AO_"):
            clean_map[name] = p
        else:
            rp, info = ensure_isolated_overlay_clip(p, folder)
            if rp:
                clean_map[name] = rp
            st = info.get("status", "missing")
            isolation_stats[st] = isolation_stats.get(st, 0) + 1
    overlay_pose_resolved[folder] = clean_map

overlay_base_resolved = {}
for folder, paths in sorted(overlay_base_assets.items()):
    clean_map = {}
    for p in paths:
        name = p.rsplit("/", 1)[-1]
        clean_map[name] = p
    overlay_base_resolved[folder] = clean_map

# Also resolve pure neutral base pose sequences cleanly from RawInputs (zero /GASPALS/ refs!)
OV_RAW_ROOT = (P.get("overlay_raw_root") or "/Game/RawInputs/Human/UEFN_Overlays").rstrip("/")
PROPS_RAW_ROOT = (P.get("props_root") or "/Game/RawInputs/Human/Props").rstrip("/")
base_pose_seqs = {}
for bname in ("Pose_Base_Stand", "Pose_Base_Crouch", "Pose_Neutral_Stand_Idle", "Pose_Neutral_Stand_Move", "Pose_Neutral_Crouch_Idle", "Pose_Neutral_Crouch_Move"):
    bp_pkg = f"{OV_RAW_ROOT}/BasePoses/{bname}"
    if not EA.does_asset_exist(bp_pkg):
        bp_pkg = f"{OV_RAW_ROOT}/Bases/{bname}"
    if EA.does_asset_exist(bp_pkg):
        base_pose_seqs[bname] = bp_pkg

# --- 8. Check AimOffset / Weapon grip calibration from pure Rifle pose in bone space!
opts = unreal.AnimPoseEvaluationOptions()
opts.set_editor_property("extract_root_motion", False)
opts.set_editor_property("incorporate_root_motion_into_pose", True)
opts.set_editor_property("should_retarget", False)

def measure_left_grip_in_bone(anim_pkg, hand_l_name, target_bone_name):
    anim = unreal.load_asset(anim_pkg)
    if not isinstance(anim, unreal.AnimSequence):
        return None
    pose = unreal.AnimPoseExtensions.get_anim_pose_at_time(anim, 0.0, opts)
    tl = unreal.AnimPoseExtensions.get_bone_pose(pose, hand_l_name, unreal.AnimPoseSpaces.WORLD)
    tr = unreal.AnimPoseExtensions.get_bone_pose(pose, target_bone_name, unreal.AnimPoseSpaces.WORLD)
    rel = unreal.MathLibrary.make_relative_transform(tl, tr)
    return {
        "loc": [round(float(rel.translation.x), 4), round(float(rel.translation.y), 4), round(float(rel.translation.z), 4)],
        "rot": [round(float(rel.rotation.rotator().pitch), 3), round(float(rel.rotation.rotator().yaw), 3), round(float(rel.rotation.rotator().roll), 3)],
    }

hand_l_bone = next((c["tip"] for c in PROF["chains"] if c["role"] == "arm" and c.get("side") == "L"), "hand_l")
# Actually chain["end"] is wrist/hand on biped; check arm chains:
arm_l = next((c for c in PROF["chains"] if c["role"] == "arm" and c.get("side") == "L"), None)
arm_r = next((c for c in PROF["chains"] if c["role"] == "arm" and c.get("side") == "R"), None)
hl_bone = arm_l["end"] if arm_l else "hand_l"
hr_bone = arm_r["end"] if arm_r else "hand_r"
grip_cal = {}
for k, pkg in [
    ("Rifle_Aim", f"{OV_RAW_ROOT}/Overlays/Poses/Rifle/Pose_Rifle_Stand_Aim_Idle"),
    ("Rifle_Ready", f"{OV_RAW_ROOT}/Overlays/Poses/Rifle/Pose_Rifle_Stand_Ready_Idle"),
    ("Pistol2H_Aim", f"{OV_RAW_ROOT}/Overlays/Poses/Pistol2H/Pose_Pistol2H_Stand_Aim_Idle"),
    ("Bow_Aim", f"{OV_RAW_ROOT}/Overlays/Poses/Bow/Pose_Bow_Stand_Aim_Idle"),
]:
    g = measure_left_grip_in_bone(pkg, hl_bone, hr_bone)
    if g:
        grip_cal[k] = g

# Also resolve pure weapon prop meshes (zero AnimBP references!) with exact GASPALS overlay_* sockets
weapon_props = {
    "Default": {"skeletal": "", "static": "", "socket": "", "attach_bone": hr_bone},
    "Rifle": {"skeletal": f"{PROPS_RAW_ROOT}/M4A1", "static": "", "socket": "overlay_rifle", "attach_bone": hr_bone},
    "Pistol1H": {"skeletal": f"{PROPS_RAW_ROOT}/M9", "static": "", "socket": "overlay_pistol", "attach_bone": hr_bone},
    "Pistol2H": {"skeletal": f"{PROPS_RAW_ROOT}/M9", "static": "", "socket": "overlay_pistol", "attach_bone": hr_bone},
    "Bow": {"skeletal": f"{PROPS_RAW_ROOT}/Bow", "static": "", "socket": "overlay_bow", "attach_bone": hl_bone},
    "Torch": {"skeletal": "", "static": f"{PROPS_RAW_ROOT}/Torch", "socket": "overlay_torch", "attach_bone": hl_bone},
    "Binoculars": {"skeletal": "", "static": f"{PROPS_RAW_ROOT}/Binoculars", "socket": "overlay_binoculars", "attach_bone": hr_bone},
    "Box": {"skeletal": "", "static": f"{PROPS_RAW_ROOT}/Box", "socket": "overlay_box", "attach_bone": hr_bone},
    "Barrel": {"skeletal": "", "static": f"{PROPS_RAW_ROOT}/Barrel", "socket": "overlay_barrel", "attach_bone": hl_bone},
    "Injured": {"skeletal": "", "static": "", "socket": "", "attach_bone": hr_bone},
    "HandsTied": {"skeletal": "", "static": "", "socket": "", "attach_bone": hr_bone},
}

# --- 9. Hybrid Chaos Ragdoll Assets (SPEC.md §5.4.1): PA_DistilledALSGASP + Flail + AM_GetUp_Front/Back!
pa_path = f"{TARGET_ROOT}/PA_DistilledALSGASP"
pa_res = {"ok": False, "asset_path": pa_path}
skm_override_src = P.get("skeletal_mesh_path") or "/Game/RawInputs/Human/UEFN/SKM_UEFN_Mannequin"
if hasattr(unreal, "AnimLocoCleanRoomLibrary") and hasattr(unreal.AnimLocoCleanRoomLibrary, "create_physics_asset"):
    if EA.does_asset_exist(pa_path):
        EA.delete_asset(pa_path)
    pa_res = json.loads(unreal.AnimLocoCleanRoomLibrary.create_physics_asset(
        skeletal_mesh_path=skm_override_src,
        target_asset_path=pa_path,
        assign_to_mesh=False,
        min_bone_size=8.0,
        disable_collisions_by_default=False,
    ))
    if not pa_res.get("ok"):
        raise RuntimeError(f"create_physics_asset failed: {pa_res}")

def _find_uefn_anim(prefer_names, fallback_substrs):
    ar_reg = unreal.AssetRegistryHelpers.get_asset_registry()
    ads = list(ar_reg.get_assets_by_path("/Game/RawInputs/Human/UEFN", recursive=True) or [])
    for pref in prefer_names:
        for ad in ads:
            if str(ad.asset_class_path.asset_name) == "AnimSequence" and str(ad.asset_name).lower() == pref.lower():
                return str(ad.package_name)
    for sub in fallback_substrs:
        for ad in ads:
            if str(ad.asset_class_path.asset_name) == "AnimSequence" and sub.lower() in str(ad.asset_name).lower():
                return str(ad.package_name)
    return ""

flail_seq_pkg = _find_uefn_anim(["M_Neutral_Flail"], ["Jump_Loop_Fall", "Fall_Loop"])
stand_idle_seq_pkg = _find_uefn_anim(["M_Neutral_Stand_Idle_Loop"], ["Stand_Idle_Loop", "Idle_Loop"])
getup_front_seq = _find_uefn_anim(["M_Neutral_GetUp_Front"], ["Jump_F_Land_Roll_Lfoot", "Crouch_Idle_Loop"])
getup_back_seq = _find_uefn_anim(["M_Neutral_GetUp_Back"], ["Jump_F_Land_Roll_Rfoot", "Crouch_Idle_Loop"])
getup_montages = {}
for gk, gseq in (("Front", getup_front_seq), ("Back", getup_back_seq)):
    if gseq:
        gm_name = f"AM_GetUp_{gk}"
        gm_path = f"{montage_folder}/{gm_name}"
        if EA.does_asset_exist(gm_path):
            EA.delete_asset(gm_path)
        gres = json.loads(AnimLocoTraversalMontageTools.create_or_update_montage_full(
            montage_folder,
            gm_name,
            gseq,
            slot_name="DefaultSlot",
            blend_in_time=0.52,
            blend_out_time=0.25,
            section_name="Default",
            notifies_json="[]",
            dry_run=False,
        ))
        if not gres.get("ok"):
            raise RuntimeError(f"GetUp montage {gm_name} failed: {gres}")
        EA.save_asset(gm_path, only_if_is_dirty=False)
        getup_montages[gk] = {"path": gm_path, "source": gseq, "length": float(gres.get("length", 1.2))}

pss_getup_path = ""
psd_getup_path = ""
psd_getup_poses = 0
if MORPH == "biped" and getup_montages.get("Front") and getup_montages.get("Back"):
    _gu_bones = sorted(set(LIMB_ENDS + [hl_bone, hr_bone, BODY_BONE]))
    _gu_templates = [{"type": "position_bone", "bone": b, "origin_bone": BODY_BONE if b != BODY_BONE else None, "weight": 1.0} for b in _gu_bones]
    _gu_templates.extend([
        {"type": "heading", "bone": BODY_BONE, "heading_axis": "Z", "weight": 0.6},
        {"type": "heading", "bone": BODY_BONE, "heading_axis": "Y", "weight": 0.6},
    ])
    pss_getup_path, pss_getup_obj = make_schema("PSS_GetUp", {
        "sample_rate": 30,
        "trajectory_weight": 0.0,
        "trajectory_samples": [
            {"offset": -0.5, "flags": 48, "weight": 0.0},
            {"offset": 0.0, "flags": 48, "weight": 0.0},
        ],
        "channel_templates": _gu_templates,
    })
    psd_getup_path = f"{TARGET_ROOT}/PoseSearch/Databases/PSD_GetUp"
    _gu_db = PS.create_database_asset(f"{TARGET_ROOT}/PoseSearch/Databases", "PSD_GetUp", pss_getup_obj)
    if _gu_db:
        PS.clear_database_animations(_gu_db)
        for _gk in ("Front", "Back"):
            _gm_obj = unreal.load_asset(getup_montages[_gk]["path"])
            if _gm_obj:
                PS.add_database_animation(_gu_db, _gm_obj, unreal.PoseSearchMirrorOption.UNMIRRORED_ONLY, True, 0.0, 0.45)
        _gu_db.set_editor_property("pose_search_mode", unreal.PoseSearchMode.BRUTE_FORCE)
        psd_getup_poses = int(PS.build_database_index(_gu_db))
        if psd_getup_poses <= 0:
            PS.clear_database_animations(_gu_db)
            for _gseq in (getup_front_seq, getup_back_seq):
                _gso = unreal.load_asset(_gseq)
                if _gso:
                    PS.add_database_animation(_gu_db, _gso, unreal.PoseSearchMirrorOption.UNMIRRORED_ONLY, True, 0.0, 0.45)
            psd_getup_poses = int(PS.build_database_index(_gu_db))
        EA.save_asset(psd_getup_path, only_if_is_dirty=False)

summary = {
    "ok": all(d["poses"] > 0 for d in db_report),
    "target_root": TARGET_ROOT,
    "morphology": MORPH,
    "physics_asset_path": pa_path if pa_res.get("ok") else "",
    "physics_asset_report": pa_res,
    "flail_seq": flail_seq_pkg,
    "stand_idle_seq": stand_idle_seq_pkg,
    "getup_montages": getup_montages,
    "pss_getup": pss_getup_path,
    "psd_getup": psd_getup_path,
    "psd_getup_poses": psd_getup_poses,
    "overlay_root_bone": OVERLAY_ROOT,
    "arm_bones": {"L": hl_bone, "R": hr_bone, "arm_L_chain": arm_l["bones"] if arm_l else [], "arm_R_chain": arm_r["bones"] if arm_r else []},
    "enums": {k: f"{TARGET_ROOT}/Data/{k}" for k in enums_created},
    "schemas": {k: v[0] for k, v in schemas.items()},
    "normalization_set": ns_path,
    "database_count": len(db_report),
    "zero_pose_dbs": [d["id"] for d in db_report if d["poses"] <= 0],
    "databases": db_report,
    "montages": created_montages,
    "traversal_montage_meta": traversal_montage_meta,
    "cht_traversal": cht_trav_path,
    "cht_traversal_compile": trav_compile,
    "overlay_base_names": OVERLAY_BASE_NAMES,
    "overlay_pose_names": OVERLAY_POSE_NAMES,
    "contact_curves": {"foot_l": "footspeed_l", "foot_r": "footspeed_r"} if MORPH == "biped" else {},
    "overlay_base_resolved": overlay_base_resolved,
    "overlay_pose_resolved": overlay_pose_resolved,
    "base_pose_seqs": base_pose_seqs,
    "isolation_stats": isolation_stats,
    "grip_calibration": grip_cal,
    "weapon_props": weapon_props,
    "aim_offset": aim_offset_meta,
}

out_path = P.get("stage1_report_path")
if out_path:
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)

print(json.dumps({
    "ok": summary["ok"],
    "database_count": len(db_report),
    "zero_pose_dbs": summary["zero_pose_dbs"],
    "montages": len(created_montages),
    "isolation_stats": isolation_stats,
    "overlay_pose_folders": {k: len(v) for k, v in sorted(overlay_pose_resolved.items())},
    "grip_calibration": grip_cal,
}))
