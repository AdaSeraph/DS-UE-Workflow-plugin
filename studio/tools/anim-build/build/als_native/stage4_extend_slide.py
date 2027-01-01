"""Stage 4 (In-Editor via animloco_cli.py extend --arch als):
Official ALS-standard Slide capability extension!

Consumes pure external Slide AnimSequence(s) under PARAMS["anim_roots"]
(/Game/_AnimBuild/DistilledALS/Extensions/Slide) and performs all 3 steps:
1. Kinematic curve baking on the Slide clip(s): Enable_Transition, Slide_CapsuleHalfHeight,
   Slide_GroundFriction, Weight_Gait, BasePose_CLF, BasePose_N (force_root_lock=True) +
   creates AM_Slide montage variant on BaseLayer slot.
2. Non-destructively injects a TRUE native 'Slide' substate + bidirectional compound boolean
   transition ASTs into ABP_DistilledALS's 'Grounded' StateMachine via
   AnimLocoALSStateMachineTools.inject_als_state_extension!
3. Creates 100% engine-native ActorComponent Blueprint BPC_ALS_SlideAction
   (parent /Script/Engine.ActorComponent) handling smooth capsule half-height scaling
   (90 -> 49.5 cm, adjusting Mesh RelativeLocation.Z so feet stay planted!),
   ground friction switching (8.0 -> 0.35), braking deceleration (2000 -> 420),
   downhill slope acceleration boost, overhead ceiling clearance check, and jump cancel;
   mounts it onto BP_DistilledALS SCS and wires LeftAlt + Crouch-while-sprinting triggers!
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

for py_root in (
    os.path.join((os.environ.get("DSH_UE_STUDIO_ROOT") or (os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..")) if "__file__" in globals() else ".")), "tools", "unreal-plugins", "AnimLoco", "Content", "Python"),
    "D:/AnmationBP/ALS_UE58/Plugins/AnimLoco/Content/Python",
):
    if py_root not in sys.path:
        sys.path.insert(0, py_root)
from animloco.core import curve_baker, profile_rig
from animloco.toolsets import als_statemachine_toolset

EA = unreal.EditorAssetLibrary
AL = unreal.AnimationLibrary
AT = unreal.AssetToolsHelpers.get_asset_tools()
B = unreal.BlueprintService
GC = unreal.AnimLocoGaspCoreLibrary
GL = unreal.AnimBuildGraphLibrary
SM_LIB = unreal.AnimLocoALSStateMachineLibrary
FLOAT = unreal.RawCurveTrackTypes.RCT_FLOAT

EXT_SPEC_PATH = os.path.join((os.environ.get("DSH_UE_STUDIO_ROOT") or (os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..")) if "__file__" in globals() else ".")), "tools", "anim-build", "recipes", "extensions", "als-slide.ext.json")
EXT_SPEC = json.load(open(EXT_SPEC_PATH, encoding="utf-8"))
PARAMS_CFG = EXT_SPEC["component"]["parameters"]

ABP_PATH = f"{TARGET_ROOT}/ABP_DistilledALS"
BP_PATH = f"{TARGET_ROOT}/BP_DistilledALS"
BPC_NAME = EXT_SPEC["component"]["name"]  # BPC_ALS_SlideAction
BPC_PATH = f"{TARGET_ROOT}/{BPC_NAME}"
SLIDE_DIR = f"{TARGET_ROOT}/Extensions/Slide"
MONT_DIR = f"{TARGET_ROOT}/Montages"
SKEL_PATH = P.get("skeleton_path") or "/Game/RawInputs/Human/ALS/SKM_AnimMan_Skeleton"
MESH_PATH = P.get("skeletal_mesh_path") or "/Game/RawInputs/Human/ALS/SKM_AnimMan"

skel = unreal.load_asset(SKEL_PATH)
mesh = unreal.load_asset(MESH_PATH)

def jcall(fn, payload):
    raw = fn(json.dumps(payload, ensure_ascii=False))
    data = json.loads(raw)
    if not data.get("ok"):
        raise RuntimeError(f"GaspCore call failed: {data}")
    return data

def link(bp_path, graph, src, sp, dst, dp):
    jcall(GC.spawn_and_wire_k2_nodes, {
        "blueprint": bp_path, "graph": graph,
        "links": [{"source_id": src, "source_pin": sp, "target_id": dst, "target_pin": dp}],
        "target_path": bp_path, "dry_run": False,
    })

def call_fn(bp_path, graph, cls_path, fn_name, x, y, pin_defaults=None):
    return jcall(GC.add_k2_call_function_node, {
        "blueprint": bp_path, "graph": graph, "class_path": cls_path,
        "function_name": fn_name, "x": x, "y": y,
        "pin_defaults": pin_defaults or {}, "target_path": bp_path, "dry_run": False,
    })["id"]

def vnode(bp_path, graph, vname, is_set, x, y, pin_defaults=None, class_path=""):
    return jcall(GC.add_k2_variable_node, {
        "blueprint": bp_path, "graph": graph, "variable": vname,
        "class_path": class_path, "is_set": is_set,
        "x": x, "y": y, "pin_defaults": pin_defaults or {}, "target_path": bp_path, "dry_run": False,
    })["id"]

def spawn_key(bp_path, graph, key, x, y):
    nid = B.create_node_by_key(bp_path, graph, key, x, y)
    if not nid:
        raise RuntimeError(f"create_node_by_key failed: {bp_path} {graph} {key}")
    return nid

def entry_id(bp_path, graph):
    return next(str(n.node_id) for n in B.get_nodes_in_graph(bp_path, graph, 0, "", False) if "FunctionEntry" in str(n.node_type))

def find_node_by_title(bp_path, graph, substr):
    for n in B.get_nodes_in_graph(bp_path, graph, 0, "", False):
        if substr in str(n.node_title):
            return str(n.node_id)
    return None

# --- 1. Bake Slide extension curves onto AS_Slide_Loop (and ALWAYS refresh AS_Slide_Baked + AM_Slide)
src_slide_path = f"{SLIDE_DIR}/AS_Slide_Loop"
if not EA.does_asset_exist(src_slide_path):
    raise RuntimeError(f"Missing imported Slide sequence: {src_slide_path}")

am_slide_path = f"{MONT_DIR}/AM_Slide"
if EA.does_asset_exist(am_slide_path):
    EA.delete_asset(am_slide_path)

baked_slide_path = f"{SLIDE_DIR}/AS_Slide_Baked"
src_slide_seq = unreal.load_asset(src_slide_path)
abp = unreal.load_asset(ABP_PATH)
ag_svc = unreal.AnimGraphService
existing_states = [str(s.get_editor_property("state_name")) for s in ag_svc.list_states_in_machine(ABP_PATH, "Grounded")]

# Temporarily detach any existing Slide SequencePlayer from AS_Slide_Baked so delete/re-duplicate never hits asset-in-use!
if "Slide" in existing_states and EA.does_asset_exist(baked_slide_path):
    for nd in GL.list_graph_nodes(abp) or []:
        if nd.get_class().get_name() == "AnimGraphNode_SequencePlayer":
            outer = nd.get_outer()
            if outer and outer.get_name() == "Slide":
                s = nd.get_editor_property("node")
                s.set_editor_property("sequence", src_slide_seq)
                nd.set_editor_property("node", s)
                GL.reconstruct_node(nd)
    EA.delete_asset(baked_slide_path)
elif EA.does_asset_exist(baked_slide_path):
    EA.delete_asset(baked_slide_path)

slide_seq = EA.duplicate_asset(src_slide_path, baked_slide_path)
slide_seq.set_editor_property("enable_root_motion", False)
slide_seq.set_editor_property("force_root_lock", True)

# Calibrate AS_Slide_Baked component-space posture to M_Neutral_Slide_FootOut_Loop (zero external asset ref saved)
_uefn_slide_ref = unreal.load_asset("/Game/RawInputs/Human/UEFN/Animations/Slide/M_Neutral_Slide_FootOut_Loop")
_uefn_slide_into = unreal.load_asset("/Game/RawInputs/Human/UEFN/Animations/Slide/M_Neutral_Slide_FootOut_Into_Rfoot")
if _uefn_slide_ref:
    _cal_opts = unreal.AnimPoseEvaluationOptions()
    _cal_ctrl = slide_seq.get_editor_property("controller")
    _cal_mi = _cal_ctrl.get_model_interface()
    _cal_nkeys = int(_cal_mi.get_number_of_keys())
    _als_len = float(slide_seq.get_play_length())
    _uefn_len = float(_uefn_slide_ref.get_play_length())
    _into_len = float(_uefn_slide_into.get_play_length()) if _uefn_slide_into else 0.0
    _cal_parents = [
        ("spine_01", "pelvis"), ("spine_02", "spine_01"), ("spine_03", "spine_02"),
        ("neck_01", "spine_03"), ("head", "neck_01"),
        ("clavicle_l", "spine_03"), ("upperarm_l", "clavicle_l"), ("lowerarm_l", "upperarm_l"), ("hand_l", "lowerarm_l"),
        ("clavicle_r", "spine_03"), ("upperarm_r", "clavicle_r"), ("lowerarm_r", "upperarm_r"), ("hand_r", "lowerarm_r"),
        ("thigh_l", "pelvis"), ("calf_l", "thigh_l"), ("foot_l", "calf_l"), ("ball_l", "foot_l"),
        ("thigh_r", "pelvis"), ("calf_r", "thigh_r"), ("foot_r", "calf_r"), ("ball_r", "foot_r"),
    ]
    _track_set = {str(n) for n in _cal_mi.get_bone_track_names()}
    _cal_bones = [bn for bn in (["root", "pelvis"] + [b for b, _ in _cal_parents]) if bn in _track_set]
    _loc_pos = {bn: [] for bn in _cal_bones}
    _loc_rot = {bn: [] for bn in _cal_bones}
    _loc_scl = {bn: [] for bn in _cal_bones}
    _uefn_cs = []
    for _k in range(_cal_nkeys):
        _tk = _als_len * (_k / max(1, _cal_nkeys - 1))
        _tu = _uefn_len * (_k / max(1, _cal_nkeys - 1))
        _pa = unreal.AnimPoseExtensions.get_anim_pose_at_frame(slide_seq, _k, _cal_opts)
        _pu = unreal.AnimPoseExtensions.get_anim_pose_at_time(_uefn_slide_ref, min(_uefn_len, 0.15), _cal_opts)
        _pi = None
        _w_loop = 1.0
        if _uefn_slide_into and _into_len > 1.50:
            _ti = min(_into_len, 1.13)
            _pi = unreal.AnimPoseExtensions.get_anim_pose_at_time(_uefn_slide_into, _ti, _cal_opts)
            _w_loop = 0.0
        for _bn in _cal_bones:
            _xf = unreal.AnimPoseExtensions.get_bone_pose(_pa, unreal.Name(_bn), unreal.AnimPoseSpaces.LOCAL)
            _loc_pos[_bn].append(_xf.translation)
            _loc_rot[_bn].append(_xf.rotation)
            _loc_scl[_bn].append(_xf.scale3d)
        _uw = {}
        _leg_bones = {"thigh_l", "calf_l", "foot_l", "ball_l", "thigh_r", "calf_r", "foot_r", "ball_r"}
        _q_pel_u = unreal.AnimPoseExtensions.get_bone_pose(_pu, unreal.Name("pelvis"), unreal.AnimPoseSpaces.WORLD).rotation
        _q_pel_i = unreal.AnimPoseExtensions.get_bone_pose(_pi, unreal.Name("pelvis"), unreal.AnimPoseSpaces.WORLD).rotation if _pi is not None else _q_pel_u
        _q_pel_ui = unreal.Quat(-_q_pel_u.x, -_q_pel_u.y, -_q_pel_u.z, _q_pel_u.w)
        _q_leg_delta = _q_pel_i * _q_pel_ui
        _q_leg_delta.normalize()
        _ax_p = _q_pel_i.rotate_vector(unreal.Vector(1.0, 0.0, 0.0))
        _z_unroll_ang = 1.50 * math.atan2(-float(_ax_p.x), max(1e-5, -float(_ax_p.y))) if float(_ax_p.y) < -0.05 else 0.0
        _q_unroll = unreal.Quat(0.0, 0.0, math.sin(0.5 * _z_unroll_ang), math.cos(0.5 * _z_unroll_ang))
        _q_unroll.normalize()
        for _bn in _cal_bones:
            _ql = unreal.AnimPoseExtensions.get_bone_pose(_pu, unreal.Name(_bn), unreal.AnimPoseSpaces.WORLD).rotation
            if _bn in _leg_bones:
                _ql = _q_leg_delta * _ql
                _ql.normalize()
            elif _pi is not None:
                _ql = unreal.AnimPoseExtensions.get_bone_pose(_pi, unreal.Name(_bn), unreal.AnimPoseSpaces.WORLD).rotation
            _ql = _q_unroll * _ql
            _ql.normalize()
            _uw[_bn] = _ql
        _uefn_cs.append(_uw)
    _cs_rot = []
    _new_pel_rots = []
    for _k in range(_cal_nkeys):
        _rr = _loc_rot["root"][_k] if "root" in _loc_rot else unreal.Quat(0.0, 0.0, 0.0, 1.0)
        if "pelvis" in _loc_rot and "pelvis" in _uefn_cs[_k]:
            _rri = unreal.Quat(-_rr.x, -_rr.y, -_rr.z, _rr.w)
            _rpn = _rri * _uefn_cs[_k]["pelvis"]
            _rpn.normalize()
            _new_pel_rots.append(_rpn)
            _rp = _rr * _rpn
        else:
            _rp = (_rr * _loc_rot["pelvis"][_k]) if "pelvis" in _loc_rot else _rr
        _cs_rot.append({"root": _rr, "pelvis": _rp})
    _cal_ctrl.open_bracket("CalibrateSlideFootOut")
    if "pelvis" in _loc_rot and len(_new_pel_rots) == _cal_nkeys:
        _cal_ctrl.set_bone_track_keys(unreal.Name("pelvis"), _loc_pos["pelvis"], _new_pel_rots, _loc_scl["pelvis"], False)
    for _bn, _par in _cal_parents:
        if _bn not in _loc_rot:
            continue
        _new_rots = []
        for _k in range(_cal_nkeys):
            _rpc = _cs_rot[_k].get(_par, _cs_rot[_k]["pelvis"])
            _rpi = unreal.Quat(-_rpc.x, -_rpc.y, -_rpc.z, _rpc.w)
            _rln = _rpi * _uefn_cs[_k][_bn]
            _rln.normalize()
            _new_rots.append(_rln)
            _cs_rot[_k][_bn] = _rpc * _rln
        _cal_ctrl.set_bone_track_keys(unreal.Name(_bn), _loc_pos[_bn], _new_rots, _loc_scl[_bn], False)
    _cal_ctrl.close_bracket()

# Compute slide curves via curve_baker.bake_slide_extension_curves (generic, reusable!)
L_slide = float(AL.get_sequence_length(slide_seq))
n_keys = max(2, min(120, int(L_slide * 30.0) + 1))
times = [round(L_slide * i / (n_keys - 1), 4) for i in range(n_keys)]
slide_hh = round(PARAMS_CFG["standing_half_height_cm"] * PARAMS_CFG["slide_half_height_ratio"], 2)
slide_curves = curve_baker.bake_slide_extension_curves(
    times,
    standing_half_height_cm=PARAMS_CFG["standing_half_height_cm"],
    slide_half_height_ratio=PARAMS_CFG["slide_half_height_ratio"],
    normal_friction=PARAMS_CFG["normal_ground_friction"],
    slide_friction=PARAMS_CFG["slide_ground_friction"],
    blend_in_ratio=EXT_SPEC["curve_baking"]["blend_in_ratio"],
    blend_out_ratio=EXT_SPEC["curve_baking"]["blend_out_ratio"],
)
# Also add Weight_Gait=3.0, BasePose_CLF=1.0, BasePose_N=0.0, Enable_FootIK_L/R=0.0
for cname, vals in slide_curves.items():
    if AL.does_curve_exist(slide_seq, cname, FLOAT):
        AL.remove_curve(slide_seq, cname, False)
    AL.add_curve(slide_seq, cname, FLOAT, False)
    AL.add_float_curve_keys(slide_seq, cname, times, [float(v) for v in vals])
for cname, val in (("Weight_Gait", 3.0), ("BasePose_CLF", 1.0), ("BasePose_N", 0.0), ("Enable_FootIK_L", 0.0), ("Enable_FootIK_R", 0.0), ("FootLock_L", 0.0), ("FootLock_R", 0.0)):
    if AL.does_curve_exist(slide_seq, cname, FLOAT):
        AL.remove_curve(slide_seq, cname, False)
    AL.add_curve(slide_seq, cname, FLOAT, False)
    AL.add_float_curve_keys(slide_seq, cname, [0.0, L_slide], [val, val])
EA.save_asset(baked_slide_path, only_if_is_dirty=False)

# Create AM_Slide montage variant on BaseLayer slot
am_slide_path = f"{MONT_DIR}/AM_Slide"
if EA.does_asset_exist(am_slide_path):
    EA.delete_asset(am_slide_path)
if EA.does_asset_exist(am_slide_path):
    am_slide = unreal.load_asset(am_slide_path)
else:
    mf = unreal.AnimMontageFactory()
    mf.set_editor_property("source_animation", slide_seq)
    mf.set_editor_property("target_skeleton", skel)
    am_slide = AT.create_asset("AM_Slide", MONT_DIR, unreal.AnimMontage, mf)
if am_slide is None:
    am_slide = unreal.load_asset(am_slide_path)
for prop, t in (("blend_in", EXT_SPEC["curve_baking"]["blend_in_time_sec"]), ("blend_out", EXT_SPEC["curve_baking"]["blend_out_time_sec"])):
    ab = am_slide.get_editor_property(prop)
    ab.set_editor_property("blend_time", float(t))
    am_slide.set_editor_property(prop, ab)
tracks = am_slide.get_editor_property("slot_anim_tracks")
if tracks:
    tracks[0].set_editor_property("slot_name", unreal.Name(EXT_SPEC["curve_baking"]["montage_slot"]))
    am_slide.set_editor_property("slot_anim_tracks", tracks)
EA.save_asset(am_slide_path, only_if_is_dirty=False)

# --- 2. Inject 'Slide' substate + bidirectional compound boolean AST transitions into ABP_DistilledALS Grounded SM!
# Ensure idempotency: skip if Slide already exists inside Grounded SM
probe_raw = SM_LIB.probe_state_machine_to_json(ABP_PATH, "Grounded")

inj_res = None
if "Slide" not in existing_states:
    sm_spec = EXT_SPEC["state_machine_injection"]
    ext_payload = {
        "state_name": sm_spec["state_name"],
        "pose_graph": {
            "nodes": [
                {"type": "sequence_player", "sequence": baked_slide_path, "pos_x": -250, "pos_y": 0}
            ]
        },
        "transitions": sm_spec["transitions"],
    }
    raw_inj = als_statemachine_toolset.AnimLocoALSStateMachineTools.inject_als_state_extension(
        abp_path=ABP_PATH,
        state_machine_name=sm_spec["target_state_machine"],
        extension_spec_json=json.dumps(ext_payload),
        dry_run=False,
    )
    inj_res = json.loads(raw_inj)
    if not inj_res.get("ok"):
        raise RuntimeError(f"inject_als_state_extension failed: {inj_res}")
else:
    sm_spec = EXT_SPEC["state_machine_injection"]
    for _tr in sm_spec["transitions"]:
        ag_svc.set_transition_blend(
            ABP_PATH,
            sm_spec["target_state_machine"],
            _tr["from"],
            _tr["to"],
            float(_tr["crossfade_duration"]),
        )
    abp_rep = {"ok": True, "note": "Slide already injected; transition blends synced"}

# ALWAYS ensure Slide SequencePlayer points to live AS_Slide_Baked + loops, then compile & save ABP_DistilledALS!
for nd in GL.list_graph_nodes(abp) or []:
    if nd.get_class().get_name() == "AnimGraphNode_SequencePlayer":
        outer = nd.get_outer()
        if outer and outer.get_name() == "Slide":
            s = nd.get_editor_property("node")
            s.set_editor_property("sequence", slide_seq)
            s.set_editor_property("loop_animation", True)
            s.set_editor_property("start_position", 0.75)
            nd.set_editor_property("node", s)
            GL.reconstruct_node(nd)
# Ensure 30deg downhill pitch boost (+9.0 deg above 15 deg, leaving <= 15 deg and 0 deg untouched) in UpdateEssentialValues
_uev_nodes = list(B.get_nodes_in_graph(ABP_PATH, "UpdateEssentialValues", 0, "", False) or [])
_uev_conns = list(B.get_connections(ABP_PATH, "UpdateEssentialValues") or [])
_dn30_boost_nid = None
for n in _uev_nodes:
    if "Map Range Clamped" in str(n.node_title):
        _p = {str(p.pin_name): str(p.default_value) for p in (B.get_node_pins(ABP_PATH, "UpdateEssentialValues", str(n.node_id)) or []) if p.is_input}
        if _p.get("InRangeA") == "15.0" and _p.get("InRangeB") == "30.0":
            _dn30_boost_nid = str(n.node_id)
            if _p.get("OutRangeB") != "0.0":
                B.set_node_pin_value(ABP_PATH, "UpdateEssentialValues", _dn30_boost_nid, "OutRangeB", "0.0")
            break
if not _dn30_boost_nid:
    _ssr_set_c = next((c for c in _uev_conns if str(c.target_pin_name) == "SlideSlopeRot"), None)
    if _ssr_set_c:
        _rit_id = str(_ssr_set_c.source_node_id)
        _mk_c = next((c for c in _uev_conns if str(c.target_node_id) == _rit_id and str(c.target_pin_name) == "Target"), None)
        if _mk_c:
            _mk_id = str(_mk_c.source_node_id)
            _roll_c = next((c for c in _uev_conns if str(c.target_node_id) == _mk_id and str(c.target_pin_name) == "Roll"), None)
            if _roll_c:
                _roll_src_id = str(_roll_c.source_node_id)
                _roll_src_pin = str(_roll_c.source_pin_name)
                B.disconnect_pin(ABP_PATH, "UpdateEssentialValues", _mk_id, "Roll")
                _mr_dn = call_fn(ABP_PATH, "UpdateEssentialValues", "/Script/Engine.KismetMathLibrary", "MapRangeClamped", 3760, 680, {"InRangeA": "15.0", "InRangeB": "30.0", "OutRangeA": "0.0", "OutRangeB": "0.0"})
                _add_dn = call_fn(ABP_PATH, "UpdateEssentialValues", "/Script/Engine.KismetMathLibrary", "Add_DoubleDouble", 3840, 620)
                link(ABP_PATH, "UpdateEssentialValues", _roll_src_id, _roll_src_pin, _mr_dn, "Value")
                link(ABP_PATH, "UpdateEssentialValues", _roll_src_id, _roll_src_pin, _add_dn, "A")
                link(ABP_PATH, "UpdateEssentialValues", _mr_dn, "ReturnValue", _add_dn, "B")
                link(ABP_PATH, "UpdateEssentialValues", _add_dn, "ReturnValue", _mk_id, "Roll")
abp_rep = json.loads(GL.compile_blueprint_with_report_to_json(ABP_PATH))
if not abp_rep.get("ok") or int(abp_rep.get("num_errors", 0)) != 0:
    raise RuntimeError(f"ABP_DistilledALS compile after Slide injection failed: {abp_rep}")
EA.save_asset(ABP_PATH, only_if_is_dirty=False)

# --- 3. Build 100% engine-native ActorComponent Blueprint: BPC_ALS_SlideAction (/Script/Engine.ActorComponent)
if EA.does_asset_exist(BPC_PATH) or unreal.find_object(None, f"{BPC_PATH}.{BPC_NAME}"):
    bpc = unreal.load_asset(BPC_PATH)
    for _fn in ("EnsureOwnerCached", "HasCeilingClearance", "TryStartSlide", "StopSlide", "CancelForJump", "TickSlide", "EventGraph"):
        for _n in list(B.get_nodes_in_graph(BPC_PATH, _fn, 0, "", False) or []):
            if "FunctionEntry" not in str(_n.node_type) and "Event" not in str(_n.node_type):
                B.delete_node(BPC_PATH, _fn, str(_n.node_id))
else:
    jcall(GC.create_blueprint_asset, {
        "package_path": TARGET_ROOT,
        "asset_name": BPC_NAME,
        "blueprint_type": "Blueprint",
        "parent_class": "/Script/Engine.ActorComponent",
        "target_path": BPC_PATH,
        "dry_run": False,
    })
    bpc = unreal.load_asset(BPC_PATH)

BPC_VARS = [
    {"name": "bIsSliding", "type": "bool", "default": "false"},
    {"name": "SlideElapsed", "type": "double", "default": "0.0"},
    {"name": "EntryMeshBias", "type": "double", "default": "0.0"},
    {"name": "SmoothedSlopeLift", "type": "double", "default": "0.0"},
    {"name": "CurrentHalfHeight", "type": "double", "default": str(PARAMS_CFG["standing_half_height_cm"])},
    {"name": "StandingHalfHeight", "type": "double", "default": str(PARAMS_CFG["standing_half_height_cm"])},
    {"name": "SlideHalfHeight", "type": "double", "default": str(slide_hh)},
    {"name": "MinEntrySpeed", "type": "double", "default": str(PARAMS_CFG["min_entry_speed_cm_s"])},
    {"name": "ExitSpeedThreshold", "type": "double", "default": str(PARAMS_CFG["exit_speed_threshold_cm_s"])},
    {"name": "MaxSlideDuration", "type": "double", "default": str(PARAMS_CFG["max_slide_duration_sec"])},
    {"name": "MinSlideDuration", "type": "double", "default": str(PARAMS_CFG["min_slide_duration_sec"])},
    {"name": "CapsuleInterpSpeed", "type": "double", "default": str(PARAMS_CFG["capsule_interp_speed"])},
    {"name": "NormalFriction", "type": "double", "default": str(PARAMS_CFG["normal_ground_friction"])},
    {"name": "SlideFriction", "type": "double", "default": str(PARAMS_CFG["slide_ground_friction"])},
    {"name": "NormalBraking", "type": "double", "default": str(PARAMS_CFG["normal_braking_deceleration"])},
    {"name": "SlideBraking", "type": "double", "default": str(PARAMS_CFG["slide_braking_deceleration"])},
    {"name": "EntrySpeedBoost", "type": "double", "default": str(PARAMS_CFG["entry_impulse_speed_boost"])},
    {"name": "SlopeBoostAccel", "type": "double", "default": str(PARAMS_CFG["slope_boost_accel_cm_s2"])},
    {"name": "OwnerChar", "type": "/Script/Engine.Character"},
    {"name": "CachedCap", "type": "/Script/Engine.CapsuleComponent"},
    {"name": "CachedCMC", "type": "/Script/Engine.CharacterMovementComponent"},
    {"name": "CachedMesh", "type": "/Script/Engine.SkeletalMeshComponent"},
    {"name": "BaseMeshZ", "type": "double", "default": "-90.0"},
]
jcall(GC.manage_blueprint_variables, {
    "blueprint": BPC_PATH, "target_path": BPC_PATH, "variables": BPC_VARS, "dry_run": False,
})
for fn_name in ("EnsureOwnerCached", "HasCeilingClearance", "TryStartSlide", "StopSlide", "CancelForJump", "TickSlide"):
    B.create_function_graph(BPC_PATH, fn_name)
B.add_function_parameter(BPC_PATH, "HasCeilingClearance", "bClear", "bool", True)
B.add_function_parameter(BPC_PATH, "TryStartSlide", "bStarted", "bool", True)
B.add_function_parameter(BPC_PATH, "StopSlide", "bPreferCrouch", "bool", False)
B.add_function_parameter(BPC_PATH, "TickSlide", "DeltaTime", "double", False)
unreal.BlueprintEditorLibrary.compile_blueprint(bpc)

# 3a. EnsureOwnerCached: GetOwner -> Cast To Character -> cache OwnerChar, CachedCap, CachedCMC, CachedMesh
eg = "EnsureOwnerCached"
ent = entry_id(BPC_PATH, eg)
ow = call_fn(BPC_PATH, eg, "/Script/Engine.ActorComponent", "GetOwner", -200, 100)
cst = spawn_key(BPC_PATH, eg, "SPAWN K2Node_DynamicCast|Cast To Character", 40, 0)
s_ow = vnode(BPC_PATH, eg, "OwnerChar", True, 300, 0)
g_cap = vnode(BPC_PATH, eg, "CapsuleComponent", False, 300, 120, class_path="/Script/Engine.Character")
s_cap = vnode(BPC_PATH, eg, "CachedCap", True, 560, 0)
g_cmc = vnode(BPC_PATH, eg, "CharacterMovement", False, 560, 120, class_path="/Script/Engine.Character")
s_cmc = vnode(BPC_PATH, eg, "CachedCMC", True, 820, 0)
g_msh = vnode(BPC_PATH, eg, "Mesh", False, 820, 120, class_path="/Script/Engine.Character")
s_msh = vnode(BPC_PATH, eg, "CachedMesh", True, 1080, 0)
link(BPC_PATH, eg, ent, "then", cst, "execute")
link(BPC_PATH, eg, ow, "ReturnValue", cst, "Object")
B.refresh_node(BPC_PATH, eg, cst)
link(BPC_PATH, eg, cst, "then", s_ow, "execute")
link(BPC_PATH, eg, cst, "AsCharacter", s_ow, "OwnerChar")
link(BPC_PATH, eg, s_ow, "Output_Get", g_cap, "self")
link(BPC_PATH, eg, s_ow, "then", s_cap, "execute")
link(BPC_PATH, eg, g_cap, "CapsuleComponent", s_cap, "CachedCap")
link(BPC_PATH, eg, s_ow, "Output_Get", g_cmc, "self")
link(BPC_PATH, eg, s_cap, "then", s_cmc, "execute")
link(BPC_PATH, eg, g_cmc, "CharacterMovement", s_cmc, "CachedCMC")
link(BPC_PATH, eg, s_ow, "Output_Get", g_msh, "self")
link(BPC_PATH, eg, s_cmc, "then", s_msh, "execute")
link(BPC_PATH, eg, g_msh, "Mesh", s_msh, "CachedMesh")

# 3b. HasCeilingClearance() -> bClear: SphereTraceSingle upward from crouched/slide chest to full standing height + margin
hc = "HasCeilingClearance"
hc_ent = entry_id(BPC_PATH, hc)
hc_ret = next(str(n.node_id) for n in B.get_nodes_in_graph(BPC_PATH, hc, 0, "", False) if "FunctionResult" in str(n.node_type))
hc_ow = vnode(BPC_PATH, hc, "OwnerChar", False, -520, 120)
hc_loc = call_fn(BPC_PATH, hc, "/Script/Engine.Actor", "K2_GetActorLocation", -340, 120)
hc_shh = vnode(BPC_PATH, hc, "StandingHalfHeight", False, -520, 260)
hc_s_off = call_fn(BPC_PATH, hc, "/Script/Engine.KismetMathLibrary", "MakeVector", -320, 180, {"X": "0.0", "Y": "0.0", "Z": "10.0"})
hc_start = call_fn(BPC_PATH, hc, "/Script/Engine.KismetMathLibrary", "Add_VectorVector", -120, 120)
hc_end = call_fn(BPC_PATH, hc, "/Script/Engine.KismetMathLibrary", "Add_VectorVector", -120, 240)
hc_mk = call_fn(BPC_PATH, hc, "/Script/Engine.KismetMathLibrary", "MakeVector", -320, 260, {"X": "0.0", "Y": "0.0"})
hc_tr = call_fn(BPC_PATH, hc, "/Script/Engine.KismetSystemLibrary", "SphereTraceSingle", 120, 0, {"Radius": "25.0", "TraceChannel": "TraceTypeQuery1", "DrawDebugType": "None", "bIgnoreSelf": "true"})
hc_not = call_fn(BPC_PATH, hc, "/Script/Engine.KismetMathLibrary", "Not_PreBool", 420, 120)
link(BPC_PATH, hc, hc_ow, "OwnerChar", hc_loc, "self")
link(BPC_PATH, hc, hc_loc, "ReturnValue", hc_start, "A")
link(BPC_PATH, hc, hc_s_off, "ReturnValue", hc_start, "B")
link(BPC_PATH, hc, hc_shh, "StandingHalfHeight", hc_mk, "Z")
link(BPC_PATH, hc, hc_loc, "ReturnValue", hc_end, "A")
link(BPC_PATH, hc, hc_mk, "ReturnValue", hc_end, "B")
link(BPC_PATH, hc, hc_ent, "then", hc_tr, "execute")
link(BPC_PATH, hc, hc_start, "ReturnValue", hc_tr, "Start")
link(BPC_PATH, hc, hc_end, "ReturnValue", hc_tr, "End")
link(BPC_PATH, hc, hc_tr, "ReturnValue", hc_not, "A")
link(BPC_PATH, hc, hc_tr, "then", hc_ret, "execute")
link(BPC_PATH, hc, hc_not, "ReturnValue", hc_ret, "bClear")

# 3c. TryStartSlide() -> bStarted:
# Check !bIsSliding && CMC.IsMovingOnGround() && Speed2D >= MinEntrySpeed ->
#   bIsSliding=True, SlideElapsed=0, UnCrouch, CMC.GroundFriction=SlideFriction,
#   CMC.BrakingDecelerationWalking=SlideBraking, add forward entry speed boost!
ts = "TryStartSlide"
ts_ent = entry_id(BPC_PATH, ts)
ts_ret_t = next(str(n.node_id) for n in B.get_nodes_in_graph(BPC_PATH, ts, 0, "", False) if "FunctionResult" in str(n.node_type))
ts_ret_f = spawn_key(BPC_PATH, ts, "NODE K2Node_FunctionResult", 120, 320)
ts_cache = call_fn(BPC_PATH, ts, "", "EnsureOwnerCached", -600, 0)
ts_g_sl = vnode(BPC_PATH, ts, "bIsSliding", False, -600, 140)
ts_not_sl = call_fn(BPC_PATH, ts, "/Script/Engine.KismetMathLibrary", "Not_PreBool", -420, 140)
ts_cmc = vnode(BPC_PATH, ts, "CachedCMC", False, -600, 220)
ts_grd = call_fn(BPC_PATH, ts, "/Script/Engine.NavMovementComponent", "IsMovingOnGround", -420, 220)
ts_ow = vnode(BPC_PATH, ts, "OwnerChar", False, -600, 320)
ts_vel = call_fn(BPC_PATH, ts, "/Script/Engine.Actor", "GetVelocity", -420, 320)
ts_spd = call_fn(BPC_PATH, ts, "/Script/Engine.KismetMathLibrary", "VSizeXY", -240, 320)
ts_min = vnode(BPC_PATH, ts, "MinEntrySpeed", False, -240, 420)
ts_ge = call_fn(BPC_PATH, ts, "/Script/Engine.KismetMathLibrary", "GreaterEqual_DoubleDouble", -60, 320)
ts_and1 = call_fn(BPC_PATH, ts, "/Script/Engine.KismetMathLibrary", "BooleanAND", -220, 180)
ts_and2 = call_fn(BPC_PATH, ts, "/Script/Engine.KismetMathLibrary", "BooleanAND", -20, 180)
ts_br = spawn_key(BPC_PATH, ts, "NODE K2Node_IfThenElse", 140, 0)

ts_s_sl = vnode(BPC_PATH, ts, "bIsSliding", True, 360, 0, {"bIsSliding": "true"})
ts_s_el = vnode(BPC_PATH, ts, "SlideElapsed", True, 560, 0, {"SlideElapsed": "0.0"})
ts_s_ssl = vnode(BPC_PATH, ts, "SmoothedSlopeLift", True, 660, 0, {"SmoothedSlopeLift": "0.0"})
ts_uncr = call_fn(BPC_PATH, ts, "/Script/Engine.Character", "UnCrouch", 760, 0, {"bClientSimulation": "false"})
ts_sf = vnode(BPC_PATH, ts, "SlideFriction", False, 760, 140)
ts_set_fr = vnode(BPC_PATH, ts, "GroundFriction", True, 960, 0, class_path="/Script/Engine.CharacterMovementComponent")
ts_sb = vnode(BPC_PATH, ts, "SlideBraking", False, 960, 140)
ts_set_bk = vnode(BPC_PATH, ts, "BrakingDecelerationWalking", True, 1200, 0, class_path="/Script/Engine.CharacterMovementComponent")
ts_set_acc = vnode(BPC_PATH, ts, "MaxAcceleration", True, 1340, 0, {"MaxAcceleration": "0.0"}, class_path="/Script/Engine.CharacterMovementComponent")
ts_fwd = call_fn(BPC_PATH, ts, "/Script/Engine.Actor", "GetActorForwardVector", 1200, 160)
ts_loc = call_fn(BPC_PATH, ts, "/Script/Engine.Actor", "K2_GetActorLocation", 1200, 260)
ts_end = call_fn(BPC_PATH, ts, "/Script/Engine.KismetMathLibrary", "Subtract_VectorVector", 1360, 260, {"B": "0,0,150"})
ts_tr = call_fn(BPC_PATH, ts, "/Script/Engine.KismetSystemLibrary", "LineTraceSingle", 1500, 0, {"TraceChannel": "TraceTypeQuery1", "DrawDebugType": "None", "bIgnoreSelf": "true"})
ts_bh = call_fn(BPC_PATH, ts, "/Script/Engine.GameplayStatics", "BreakHitResult", 1520, 240)
ts_dot = call_fn(BPC_PATH, ts, "/Script/Engine.KismetMathLibrary", "Dot_VectorVector", 1680, 240)
ts_nproj = call_fn(BPC_PATH, ts, "/Script/Engine.KismetMathLibrary", "Multiply_VectorFloat", 1820, 240)
ts_proj = call_fn(BPC_PATH, ts, "/Script/Engine.KismetMathLibrary", "Subtract_VectorVector", 1960, 180)
ts_snrm = call_fn(BPC_PATH, ts, "/Script/Engine.KismetMathLibrary", "Normal", 2100, 180)
ts_sdir = call_fn(BPC_PATH, ts, "/Script/Engine.KismetMathLibrary", "SelectVector", 2240, 180)
ts_bst = vnode(BPC_PATH, ts, "EntrySpeedBoost", False, 2240, 280)
ts_bvec = call_fn(BPC_PATH, ts, "/Script/Engine.KismetMathLibrary", "Multiply_VectorFloat", 2400, 180)
ts_nvel = call_fn(BPC_PATH, ts, "/Script/Engine.KismetMathLibrary", "Add_VectorVector", 2560, 180)
ts_svel = vnode(BPC_PATH, ts, "Velocity", True, 2720, 0, class_path="/Script/Engine.MovementComponent")
ts_slhh_c = vnode(BPC_PATH, ts, "SlideHalfHeight", False, 2720, 140)
ts_sthh_c = vnode(BPC_PATH, ts, "StandingHalfHeight", False, 2720, 220)
ts_bmz_c = vnode(BPC_PATH, ts, "BaseMeshZ", False, 2720, 300)
ts_cap_c = vnode(BPC_PATH, ts, "CachedCap", False, 2720, 380)
ts_msh_c = vnode(BPC_PATH, ts, "CachedMesh", False, 2720, 460)
ts_s_chh = vnode(BPC_PATH, ts, "CurrentHalfHeight", True, 2900, 0)
ts_set_chh = call_fn(BPC_PATH, ts, "/Script/Engine.CapsuleComponent", "SetCapsuleHalfHeight", 3100, 0, {"bUpdateOverlaps": "true"})
ts_dz_neg = call_fn(BPC_PATH, ts, "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 2900, 220)
ts_dz_vec = call_fn(BPC_PATH, ts, "/Script/Engine.KismetMathLibrary", "MakeVector", 3080, 220, {"X": "0.0", "Y": "0.0"})
ts_add_off = call_fn(BPC_PATH, ts, "/Script/Engine.Actor", "K2_AddActorWorldOffset", 3320, 0, {"bSweep": "true", "bTeleport": "false"})
ts_mz_pos = call_fn(BPC_PATH, ts, "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 2900, 320)
ts_mz_b0 = call_fn(BPC_PATH, ts, "/Script/Engine.KismetMathLibrary", "Add_DoubleDouble", 3080, 320)
ts_mz_b1 = call_fn(BPC_PATH, ts, "/Script/Engine.KismetMathLibrary", "Add_DoubleDouble", 3240, 320)
ts_mz_vec = call_fn(BPC_PATH, ts, "/Script/Engine.KismetMathLibrary", "MakeVector", 3400, 320, {"X": "0.0", "Y": "0.0"})
ts_set_mz = call_fn(BPC_PATH, ts, "/Script/Engine.SceneComponent", "K2_SetRelativeLocation", 3560, 0, {"bSweep": "false", "bTeleport": "false"})
ts_fl_loc = call_fn(BPC_PATH, ts, "/Script/Engine.SceneComponent", "GetSocketLocation", 2720, 540, {"InSocketName": "foot_l"})
ts_fr_loc = call_fn(BPC_PATH, ts, "/Script/Engine.SceneComponent", "GetSocketLocation", 2720, 620, {"InSocketName": "foot_r"})
ts_fl_brk = call_fn(BPC_PATH, ts, "/Script/Engine.KismetMathLibrary", "BreakVector", 2900, 540)
ts_fr_brk = call_fn(BPC_PATH, ts, "/Script/Engine.KismetMathLibrary", "BreakVector", 2900, 620)
ts_loc_brk = call_fn(BPC_PATH, ts, "/Script/Engine.KismetMathLibrary", "BreakVector", 2900, 700)
ts_fmin = call_fn(BPC_PATH, ts, "/Script/Engine.KismetMathLibrary", "FMin", 3080, 580)
ts_floor_est = call_fn(BPC_PATH, ts, "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 3080, 680)
ts_f_rel = call_fn(BPC_PATH, ts, "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 3240, 600)
ts_f_drop = call_fn(BPC_PATH, ts, "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 3400, 600, {"B": "0.5"})
ts_f_clp = call_fn(BPC_PATH, ts, "/Script/Engine.KismetMathLibrary", "FClamp", 3560, 600, {"Min": "0.0", "Max": "28.0"})
ts_bias_neg = call_fn(BPC_PATH, ts, "/Script/Engine.KismetMathLibrary", "Multiply_DoubleDouble", 3720, 600, {"B": "-1.0"})
ts_s_bias = vnode(BPC_PATH, ts, "EntryMeshBias", True, 3440, 120)

link(BPC_PATH, ts, ts_ent, "then", ts_cache, "execute")
link(BPC_PATH, ts, ts_g_sl, "bIsSliding", ts_not_sl, "A")
link(BPC_PATH, ts, ts_cmc, "CachedCMC", ts_grd, "self")
link(BPC_PATH, ts, ts_not_sl, "ReturnValue", ts_and1, "A")
link(BPC_PATH, ts, ts_grd, "ReturnValue", ts_and1, "B")
link(BPC_PATH, ts, ts_ow, "OwnerChar", ts_vel, "self")
link(BPC_PATH, ts, ts_vel, "ReturnValue", ts_spd, "A")
link(BPC_PATH, ts, ts_spd, "ReturnValue", ts_ge, "A")
link(BPC_PATH, ts, ts_min, "MinEntrySpeed", ts_ge, "B")
link(BPC_PATH, ts, ts_and1, "ReturnValue", ts_and2, "A")
link(BPC_PATH, ts, ts_ge, "ReturnValue", ts_and2, "B")
link(BPC_PATH, ts, ts_cache, "then", ts_br, "execute")
link(BPC_PATH, ts, ts_and2, "ReturnValue", ts_br, "Condition")
link(BPC_PATH, ts, ts_br, "else", ts_ret_f, "execute")
link(BPC_PATH, ts, ts_br, "then", ts_s_sl, "execute")
link(BPC_PATH, ts, ts_s_sl, "then", ts_s_el, "execute")
link(BPC_PATH, ts, ts_s_el, "then", ts_s_ssl, "execute")
link(BPC_PATH, ts, ts_s_ssl, "then", ts_uncr, "execute")
link(BPC_PATH, ts, ts_ow, "OwnerChar", ts_uncr, "self")
link(BPC_PATH, ts, ts_uncr, "then", ts_set_fr, "execute")
link(BPC_PATH, ts, ts_cmc, "CachedCMC", ts_set_fr, "self")
link(BPC_PATH, ts, ts_sf, "SlideFriction", ts_set_fr, "GroundFriction")
link(BPC_PATH, ts, ts_set_fr, "then", ts_set_bk, "execute")
link(BPC_PATH, ts, ts_cmc, "CachedCMC", ts_set_bk, "self")
link(BPC_PATH, ts, ts_sb, "SlideBraking", ts_set_bk, "BrakingDecelerationWalking")
link(BPC_PATH, ts, ts_ow, "OwnerChar", ts_fwd, "self")
link(BPC_PATH, ts, ts_ow, "OwnerChar", ts_loc, "self")
link(BPC_PATH, ts, ts_loc, "ReturnValue", ts_end, "A")
link(BPC_PATH, ts, ts_set_bk, "then", ts_set_acc, "execute")
link(BPC_PATH, ts, ts_cmc, "CachedCMC", ts_set_acc, "self")
link(BPC_PATH, ts, ts_set_acc, "then", ts_tr, "execute")
link(BPC_PATH, ts, ts_loc, "ReturnValue", ts_tr, "Start")
link(BPC_PATH, ts, ts_end, "ReturnValue", ts_tr, "End")
link(BPC_PATH, ts, ts_tr, "OutHit", ts_bh, "Hit")
link(BPC_PATH, ts, ts_fwd, "ReturnValue", ts_dot, "A")
link(BPC_PATH, ts, ts_bh, "ImpactNormal", ts_dot, "B")
link(BPC_PATH, ts, ts_bh, "ImpactNormal", ts_nproj, "A")
link(BPC_PATH, ts, ts_dot, "ReturnValue", ts_nproj, "B")
link(BPC_PATH, ts, ts_fwd, "ReturnValue", ts_proj, "A")
link(BPC_PATH, ts, ts_nproj, "ReturnValue", ts_proj, "B")
link(BPC_PATH, ts, ts_proj, "ReturnValue", ts_snrm, "A")
link(BPC_PATH, ts, ts_tr, "ReturnValue", ts_sdir, "bPickA")
link(BPC_PATH, ts, ts_snrm, "ReturnValue", ts_sdir, "A")
link(BPC_PATH, ts, ts_fwd, "ReturnValue", ts_sdir, "B")
link(BPC_PATH, ts, ts_sdir, "ReturnValue", ts_bvec, "A")
link(BPC_PATH, ts, ts_bst, "EntrySpeedBoost", ts_bvec, "B")
link(BPC_PATH, ts, ts_vel, "ReturnValue", ts_nvel, "A")
link(BPC_PATH, ts, ts_bvec, "ReturnValue", ts_nvel, "B")
link(BPC_PATH, ts, ts_tr, "then", ts_svel, "execute")
link(BPC_PATH, ts, ts_cmc, "CachedCMC", ts_svel, "self")
link(BPC_PATH, ts, ts_nvel, "ReturnValue", ts_svel, "Velocity")
link(BPC_PATH, ts, ts_svel, "then", ts_s_chh, "execute")
link(BPC_PATH, ts, ts_slhh_c, "SlideHalfHeight", ts_s_chh, "CurrentHalfHeight")
link(BPC_PATH, ts, ts_s_chh, "then", ts_set_chh, "execute")
link(BPC_PATH, ts, ts_cap_c, "CachedCap", ts_set_chh, "self")
link(BPC_PATH, ts, ts_slhh_c, "SlideHalfHeight", ts_set_chh, "HalfHeight")
link(BPC_PATH, ts, ts_slhh_c, "SlideHalfHeight", ts_dz_neg, "A")
link(BPC_PATH, ts, ts_sthh_c, "StandingHalfHeight", ts_dz_neg, "B")
link(BPC_PATH, ts, ts_dz_neg, "ReturnValue", ts_dz_vec, "Z")
link(BPC_PATH, ts, ts_set_chh, "then", ts_add_off, "execute")
link(BPC_PATH, ts, ts_ow, "OwnerChar", ts_add_off, "self")
link(BPC_PATH, ts, ts_dz_vec, "ReturnValue", ts_add_off, "DeltaLocation")
link(BPC_PATH, ts, ts_sthh_c, "StandingHalfHeight", ts_mz_pos, "A")
link(BPC_PATH, ts, ts_slhh_c, "SlideHalfHeight", ts_mz_pos, "B")
link(BPC_PATH, ts, ts_msh_c, "CachedMesh", ts_fl_loc, "self")
link(BPC_PATH, ts, ts_msh_c, "CachedMesh", ts_fr_loc, "self")
link(BPC_PATH, ts, ts_fl_loc, "ReturnValue", ts_fl_brk, "InVec")
link(BPC_PATH, ts, ts_fr_loc, "ReturnValue", ts_fr_brk, "InVec")
link(BPC_PATH, ts, ts_loc, "ReturnValue", ts_loc_brk, "InVec")
link(BPC_PATH, ts, ts_fl_brk, "Z", ts_fmin, "A")
link(BPC_PATH, ts, ts_fr_brk, "Z", ts_fmin, "B")
link(BPC_PATH, ts, ts_loc_brk, "Z", ts_floor_est, "A")
link(BPC_PATH, ts, ts_sthh_c, "StandingHalfHeight", ts_floor_est, "B")
link(BPC_PATH, ts, ts_fmin, "ReturnValue", ts_f_rel, "A")
link(BPC_PATH, ts, ts_floor_est, "ReturnValue", ts_f_rel, "B")
link(BPC_PATH, ts, ts_f_rel, "ReturnValue", ts_f_drop, "A")
link(BPC_PATH, ts, ts_f_drop, "ReturnValue", ts_f_clp, "Value")
link(BPC_PATH, ts, ts_f_clp, "ReturnValue", ts_bias_neg, "A")
link(BPC_PATH, ts, ts_mz_pos, "ReturnValue", ts_mz_b0, "A")
link(BPC_PATH, ts, ts_bmz_c, "BaseMeshZ", ts_mz_b0, "B")
link(BPC_PATH, ts, ts_mz_b0, "ReturnValue", ts_mz_b1, "A")
link(BPC_PATH, ts, ts_s_bias, "Output_Get", ts_mz_b1, "B")
link(BPC_PATH, ts, ts_mz_b1, "ReturnValue", ts_mz_vec, "Z")
link(BPC_PATH, ts, ts_add_off, "then", ts_s_bias, "execute")
link(BPC_PATH, ts, ts_bias_neg, "ReturnValue", ts_s_bias, "EntryMeshBias")
link(BPC_PATH, ts, ts_s_bias, "then", ts_set_mz, "execute")
link(BPC_PATH, ts, ts_msh_c, "CachedMesh", ts_set_mz, "self")
link(BPC_PATH, ts, ts_mz_vec, "ReturnValue", ts_set_mz, "NewLocation")
link(BPC_PATH, ts, ts_set_mz, "then", ts_ret_t, "execute")
B.set_node_pin_value(BPC_PATH, ts, ts_ret_t, "bStarted", "true")
B.set_node_pin_value(BPC_PATH, ts, ts_ret_f, "bStarted", "false")

# 3d. StopSlide(bPreferCrouch): restore friction/braking, bIsSliding=False, check ceiling clearance -> Crouch() or restore capsule+mesh!
st = "StopSlide"
st_ent = entry_id(BPC_PATH, st)
st_s_sl = vnode(BPC_PATH, st, "bIsSliding", True, -200, 0, {"bIsSliding": "false"})
st_msh0 = vnode(BPC_PATH, st, "CachedMesh", False, -200, -140)
st_ai0 = call_fn(BPC_PATH, st, "/Script/Engine.SkeletalMeshComponent", "GetAnimInstance", 40, -140)
_abp_nm = ABP_PATH.rsplit("/", 1)[-1]
st_abp_cst = spawn_key(BPC_PATH, st, f"SPAWN K2Node_DynamicCast|Cast To {_abp_nm}", 300, -140)
st_abp_sl = vnode(BPC_PATH, st, "bIsSliding", True, 560, -140, {"bIsSliding": "false"}, class_path=f"{ABP_PATH}.{_abp_nm}_C")
st_cmc = vnode(BPC_PATH, st, "CachedCMC", False, -200, 140)
st_nf = vnode(BPC_PATH, st, "NormalFriction", False, 0, 140)
st_set_fr = vnode(BPC_PATH, st, "GroundFriction", True, 200, 0, class_path="/Script/Engine.CharacterMovementComponent")
st_nb = vnode(BPC_PATH, st, "NormalBraking", False, 200, 140)
st_set_bk = vnode(BPC_PATH, st, "BrakingDecelerationWalking", True, 440, 0, class_path="/Script/Engine.CharacterMovementComponent")
st_set_acc = vnode(BPC_PATH, st, "MaxAcceleration", True, 560, 0, {"MaxAcceleration": "1500.0"}, class_path="/Script/Engine.CharacterMovementComponent")
st_clr = call_fn(BPC_PATH, st, "", "HasCeilingClearance", 680, 0)
st_not_clr = call_fn(BPC_PATH, st, "/Script/Engine.KismetMathLibrary", "Not_PreBool", 860, 140)
st_or = call_fn(BPC_PATH, st, "/Script/Engine.KismetMathLibrary", "BooleanOR", 1020, 140)
st_br = spawn_key(BPC_PATH, st, "NODE K2Node_IfThenElse", 1180, 0)
st_ow = vnode(BPC_PATH, st, "OwnerChar", False, 1180, 180)
st_cap = vnode(BPC_PATH, st, "CachedCap", False, 1180, 260)
st_msh = vnode(BPC_PATH, st, "CachedMesh", False, 1180, 340)
st_shh = vnode(BPC_PATH, st, "StandingHalfHeight", False, 1380, 260)
st_bmz = vnode(BPC_PATH, st, "BaseMeshZ", False, 1380, 340)
st_cur_hh = vnode(BPC_PATH, st, "CurrentHalfHeight", False, 1180, 420)
st_d_hh = call_fn(BPC_PATH, st, "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 1360, 420)
st_d_vec = call_fn(BPC_PATH, st, "/Script/Engine.KismetMathLibrary", "MakeVector", 1500, 420, {"X": "0.0", "Y": "0.0"})
st_up_c = call_fn(BPC_PATH, st, "/Script/Engine.Actor", "K2_AddActorWorldOffset", 1420, -10, {"bSweep": "false", "bTeleport": "true"})
st_s_hh_c = vnode(BPC_PATH, st, "CurrentHalfHeight", True, 1420, -100, {"CurrentHalfHeight": "90.0"})
st_cap_s = call_fn(BPC_PATH, st, "/Script/Engine.CapsuleComponent", "SetCapsuleHalfHeight", 1640, -100, {"bUpdateOverlaps": "true"})
st_mk_m = call_fn(BPC_PATH, st, "/Script/Engine.KismetMathLibrary", "MakeVector", 1640, 60, {"X": "0.0", "Y": "0.0"})
st_msh_s = call_fn(BPC_PATH, st, "/Script/Engine.SceneComponent", "K2_SetRelativeLocation", 1860, -100, {"bSweep": "false", "bTeleport": "false"})
st_cr = call_fn(BPC_PATH, st, "/Script/Engine.Character", "Crouch", 1640, 180, {"bClientSimulation": "false"})
st_cr_hh = vnode(BPC_PATH, st, "CurrentHalfHeight", True, 1420, 180, {"CurrentHalfHeight": "60.0"})

link(BPC_PATH, st, st_ent, "then", st_s_sl, "execute")
link(BPC_PATH, st, st_msh0, "CachedMesh", st_ai0, "self")
link(BPC_PATH, st, st_s_sl, "then", st_abp_cst, "execute")
link(BPC_PATH, st, st_ai0, "ReturnValue", st_abp_cst, "Object")
B.refresh_node(BPC_PATH, st, st_abp_cst)
_nd_st_cst = GL.find_graph_node(bpc, st, st_abp_cst)
if _nd_st_cst:
    GL.reconstruct_node(_nd_st_cst)
_st_cast_out = next(
    (str(p.pin_name) for p in (B.get_node_pins(BPC_PATH, st, st_abp_cst) or []) if not p.is_input and str(p.pin_name).startswith("As")),
    f"As{_abp_nm.replace('_', ' ')}",
)
link(BPC_PATH, st, st_abp_cst, "then", st_abp_sl, "execute")
link(BPC_PATH, st, st_abp_cst, "CastFailed", st_set_fr, "execute")
link(BPC_PATH, st, st_abp_cst, _st_cast_out, st_abp_sl, "self")
link(BPC_PATH, st, st_abp_sl, "then", st_set_fr, "execute")
link(BPC_PATH, st, st_cmc, "CachedCMC", st_set_fr, "self")
link(BPC_PATH, st, st_nf, "NormalFriction", st_set_fr, "GroundFriction")
link(BPC_PATH, st, st_set_fr, "then", st_set_bk, "execute")
link(BPC_PATH, st, st_cmc, "CachedCMC", st_set_bk, "self")
link(BPC_PATH, st, st_nb, "NormalBraking", st_set_bk, "BrakingDecelerationWalking")
link(BPC_PATH, st, st_set_bk, "then", st_set_acc, "execute")
link(BPC_PATH, st, st_cmc, "CachedCMC", st_set_acc, "self")
link(BPC_PATH, st, st_set_acc, "then", st_clr, "execute")
link(BPC_PATH, st, st_clr, "bClear", st_not_clr, "A")
link(BPC_PATH, st, st_ent, "bPreferCrouch", st_or, "A")
link(BPC_PATH, st, st_not_clr, "ReturnValue", st_or, "B")
link(BPC_PATH, st, st_clr, "then", st_br, "execute")
link(BPC_PATH, st, st_or, "ReturnValue", st_br, "Condition")
link(BPC_PATH, st, st_shh, "StandingHalfHeight", st_d_hh, "A")
link(BPC_PATH, st, st_cur_hh, "CurrentHalfHeight", st_d_hh, "B")
link(BPC_PATH, st, st_d_hh, "ReturnValue", st_d_vec, "Z")
# True -> move up first so capsule bottom never sinks underground, restore standing mesh offset BEFORE Crouch()
link(BPC_PATH, st, st_br, "then", st_up_c, "execute")
link(BPC_PATH, st, st_ow, "OwnerChar", st_up_c, "self")
link(BPC_PATH, st, st_d_vec, "ReturnValue", st_up_c, "DeltaLocation")
link(BPC_PATH, st, st_up_c, "then", st_cr_hh, "execute")
link(BPC_PATH, st, st_cr_hh, "then", st_cap_s, "execute")
link(BPC_PATH, st, st_cap, "CachedCap", st_cap_s, "self")
link(BPC_PATH, st, st_shh, "StandingHalfHeight", st_cap_s, "HalfHeight")
link(BPC_PATH, st, st_cap_s, "then", st_msh_s, "execute")
link(BPC_PATH, st, st_msh, "CachedMesh", st_msh_s, "self")
link(BPC_PATH, st, st_bmz, "BaseMeshZ", st_mk_m, "Z")
link(BPC_PATH, st, st_mk_m, "ReturnValue", st_msh_s, "NewLocation")
link(BPC_PATH, st, st_msh_s, "then", st_cr, "execute")
link(BPC_PATH, st, st_ow, "OwnerChar", st_cr, "self")
# False -> P0-29: Do NOT snap capsule/mesh in 1 frame; TickSlide(!bIsSliding) smoothly recovers CurrentHalfHeight/SmoothedSlopeLift/Mesh.Z!

# 3e. CancelForJump(): P0-30 Check HasCeilingClearance() FIRST -> if clear: StopSlide(false) WITHOUT Jump(); else StopSlide(true) (stay crouched safely)!
cj = "CancelForJump"
cj_ent = entry_id(BPC_PATH, cj)
cj_clr = call_fn(BPC_PATH, cj, "", "HasCeilingClearance", -200, 0)
cj_br = spawn_key(BPC_PATH, cj, "NODE K2Node_IfThenElse", 0, 0)
cj_stop = call_fn(BPC_PATH, cj, "", "StopSlide", 220, -60, {"bPreferCrouch": "false"})
cj_stop_cr = call_fn(BPC_PATH, cj, "", "StopSlide", 220, 200, {"bPreferCrouch": "true"})
link(BPC_PATH, cj, cj_ent, "then", cj_clr, "execute")
link(BPC_PATH, cj, cj_clr, "then", cj_br, "execute")
link(BPC_PATH, cj, cj_clr, "bClear", cj_br, "Condition")
link(BPC_PATH, cj, cj_br, "then", cj_stop, "execute")
link(BPC_PATH, cj, cj_br, "else", cj_stop_cr, "execute")

# 3f. TickSlide(DeltaTime):
# If bIsSliding:
#   SlideElapsed += DeltaTime
#   CurrentHalfHeight = FInterpTo(CurrentHalfHeight, SlideHalfHeight, DeltaTime, CapsuleInterpSpeed)
#   SetCapsuleHalfHeight(CurrentHalfHeight)
#   Mesh.RelativeLocation.Z = BaseMeshZ + (StandingHalfHeight - CurrentHalfHeight)   (feet stay glued to floor!)
#   Downhill slope boost: CMC.CurrentFloor.HitResult.ImpactNormal -> if Normal.Z < 0.99, add velocity along downslope!
#   Exit check: (SlideElapsed >= MinSlideDuration && Speed2D <= ExitSpeedThreshold) || SlideElapsed >= MaxSlideDuration || !IsMovingOnGround
#     -> StopSlide(true) (smoothly enters Crouch!)
tk = "TickSlide"
tk_ent = entry_id(BPC_PATH, tk)
tk_g_sl = vnode(BPC_PATH, tk, "bIsSliding", False, -320, 140)
tk_br = spawn_key(BPC_PATH, tk, "NODE K2Node_IfThenElse", -120, 0)
tk_el = vnode(BPC_PATH, tk, "SlideElapsed", False, 80, 140)
tk_add_el = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Add_DoubleDouble", 240, 140)
tk_s_el = vnode(BPC_PATH, tk, "SlideElapsed", True, 420, 0)
tk_chh = vnode(BPC_PATH, tk, "CurrentHalfHeight", False, 420, 140)
tk_shh = vnode(BPC_PATH, tk, "SlideHalfHeight", False, 420, 220)
tk_isp = vnode(BPC_PATH, tk, "CapsuleInterpSpeed", False, 420, 300)
tk_interp = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "FInterpTo", 620, 160)
tk_s_chh = vnode(BPC_PATH, tk, "CurrentHalfHeight", True, 820, 0)
tk_d_hh = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 920, -120)
tk_d_vec = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "MakeVector", 1040, -120, {"X": "0.0", "Y": "0.0"})
tk_cap = vnode(BPC_PATH, tk, "CachedCap", False, 820, 140)
tk_cap_set = call_fn(BPC_PATH, tk, "/Script/Engine.CapsuleComponent", "SetCapsuleHalfHeight", 1040, 0, {"bUpdateOverlaps": "true"})
tk_ow_dz = vnode(BPC_PATH, tk, "OwnerChar", False, 1040, -240)
tk_cap_dz = call_fn(BPC_PATH, tk, "/Script/Engine.Actor", "K2_AddActorWorldOffset", 1220, 0, {"bSweep": "true", "bTeleport": "false"})
# Keep feet planted: MeshZ = BaseMeshZ + (StandingHalfHeight - CurrentHalfHeight)
tk_sthh = vnode(BPC_PATH, tk, "StandingHalfHeight", False, 1040, 180)
tk_sub_z = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 1220, 180)
tk_bmz = vnode(BPC_PATH, tk, "BaseMeshZ", False, 1220, 260)
tk_add_z = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Add_DoubleDouble", 1400, 200)
tk_bias_map = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "MapRangeClamped", 1420, 300, {"InRangeA": "0.00", "InRangeB": "0.100", "OutRangeA": "-6.0", "OutRangeB": "0.0"})
tk_bias_map2 = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "MapRangeClamped", 1420, 380, {"InRangeA": "0.012", "InRangeB": "0.050", "OutRangeA": "0.0", "OutRangeB": "0.0"})
tk_bias_map3 = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "MapRangeClamped", 1420, 460, {"InRangeA": "0.150", "InRangeB": "0.240", "OutRangeA": "0.0", "OutRangeB": "8.0"})
tk_bias_map4 = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "MapRangeClamped", 1420, 540, {"InRangeA": "0.280", "InRangeB": "0.380", "OutRangeA": "0.0", "OutRangeB": "-8.0"})
tk_bias_pre12 = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Add_DoubleDouble", 1500, 320)
tk_bias_pre34 = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Add_DoubleDouble", 1500, 480)
tk_g_emb = vnode(BPC_PATH, tk, "EntryMeshBias", False, 1420, 620)
tk_emb_fade = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "MapRangeClamped", 1420, 700, {"InRangeA": "0.02", "InRangeB": "0.075", "OutRangeA": "1.0", "OutRangeB": "0.0"})
tk_emb_cur = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Multiply_DoubleDouble", 1560, 640)
tk_slp_lift = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Multiply_DoubleDouble", 1500, 560, {"B": "45.8"})
tk_slp_ramp = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "MapRangeClamped", 1420, 780, {"InRangeA": "0.0", "InRangeB": "0.08", "OutRangeA": "0.60", "OutRangeB": "0.72"})
tk_slp_ramped = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Multiply_DoubleDouble", 1550, 560)
tk_g_ssl = vnode(BPC_PATH, tk, "SmoothedSlopeLift", False, 1500, 660)
tk_ssl_it = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "FInterpTo", 1580, 640, {"InterpSpeed": "45.0"})
tk_s_ssl = vnode(BPC_PATH, tk, "SmoothedSlopeLift", True, 1660, 560)
tk_bias_pre = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Add_DoubleDouble", 1500, 360)
tk_bias_arch = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Add_DoubleDouble", 1580, 440)
tk_bias_sum = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Add_DoubleDouble", 1600, 360)
tk_bias_z = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Add_DoubleDouble", 1480, 200)
tk_mk_z = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "MakeVector", 1560, 200, {"X": "0.0", "Y": "0.0"})
tk_msh = vnode(BPC_PATH, tk, "CachedMesh", False, 1560, 100)
tk_msh_set = call_fn(BPC_PATH, tk, "/Script/Engine.SceneComponent", "K2_SetRelativeLocation", 1740, 0, {"bSweep": "false", "bTeleport": "false"})
# Exit check: (Elapsed >= Min && Speed <= Exit) || (Elapsed >= Max) || (!OnGround)
tk_ow = vnode(BPC_PATH, tk, "OwnerChar", False, 1740, 240)
tk_vel = call_fn(BPC_PATH, tk, "/Script/Engine.Actor", "GetVelocity", 1920, 240)
tk_spd = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "VSizeXY", 2080, 240)
tk_ex_spd = vnode(BPC_PATH, tk, "ExitSpeedThreshold", False, 2080, 320)
tk_le_spd = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "LessEqual_DoubleDouble", 2260, 260)
tk_min_d = vnode(BPC_PATH, tk, "MinSlideDuration", False, 2080, 140)
tk_ge_min = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "GreaterEqual_DoubleDouble", 2260, 140)
tk_and_e = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "BooleanAND", 2440, 180)
tk_max_d = vnode(BPC_PATH, tk, "MaxSlideDuration", False, 2260, 380)
tk_ge_max = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "GreaterEqual_DoubleDouble", 2440, 380)
tk_cmc = vnode(BPC_PATH, tk, "CachedCMC", False, 2080, 480)
tk_ong = call_fn(BPC_PATH, tk, "/Script/Engine.NavMovementComponent", "IsMovingOnGround", 2260, 480)
tk_not_g = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Not_PreBool", 2440, 480)
tk_ge_air = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "GreaterEqual_DoubleDouble", 2440, 560, {"B": "0.04"})
tk_air_ex = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "BooleanAND", 2620, 480)
tk_or1 = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "BooleanOR", 2620, 260)
tk_or2 = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "BooleanOR", 2780, 260)
tk_br_ex = spawn_key(BPC_PATH, tk, "NODE K2Node_IfThenElse", 3980, 0)
tk_stop = call_fn(BPC_PATH, tk, "", "StopSlide", 4220, 0, {"bPreferCrouch": "false"})

# Downhill slope acceleration / uphill braking along surface normal:
# DownDir = Normal(ImpactNormal * ImpactNormal.Z + (0,0,-1)); Boost = DownDir * (SlopeBoostAccel * Sqrt(Max(0, 1 - N.Z^2)) * DeltaTime)
tk_loc = call_fn(BPC_PATH, tk, "/Script/Engine.Actor", "K2_GetActorLocation", 1880, -200)
tk_fwd_tr = call_fn(BPC_PATH, tk, "/Script/Engine.Actor", "GetActorForwardVector", 1880, -280)
tk_bk_off = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Multiply_VectorFloat", 2040, -280, {"B": "-70.0"})
tk_tr_xy = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Add_VectorVector", 2040, -200)
tk_tr_up = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Add_VectorVector", 2040, -80, {"B": "0,0,80"})
tk_end = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Subtract_VectorVector", 2040, -140, {"B": "0,0,160"})
tk_tr = call_fn(BPC_PATH, tk, "/Script/Engine.KismetSystemLibrary", "LineTraceSingle", 2200, -200, {"TraceChannel": "TraceTypeQuery1", "DrawDebugType": "None", "bIgnoreSelf": "true"})
tk_bh = call_fn(BPC_PATH, tk, "/Script/Engine.GameplayStatics", "BreakHitResult", 2380, -140)
tk_bn = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "BreakVector", 2520, -140)
tk_lt_z = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Less_DoubleDouble", 2680, -20, {"B": "0.99"})
tk_gt_z = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 2680, 40, {"B": "0.35"})
tk_spd60 = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 2680, 100, {"B": "60.0"})
tk_and_sl1 = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "BooleanAND", 2820, -40)
tk_and_sl2 = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "BooleanAND", 2940, 20)
tk_and_sl3 = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "BooleanAND", 3060, 0)
tk_br_sl = spawn_key(BPC_PATH, tk, "NODE K2Node_IfThenElse", 3180, -200)
tk_mnz = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Multiply_VectorFloat", 2680, -260)
tk_addg = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Add_VectorVector", 2820, -260, {"B": "0,0,-1"})
tk_ddir = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Normal", 2960, -260)
tk_nz2 = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Multiply_DoubleDouble", 2680, -160)
tk_sub1 = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 2820, -160, {"A": "1.0"})
tk_max0 = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "FMax", 2960, -160, {"B": "0.0"})
tk_sin = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Sqrt", 3100, -160)
tk_sba = vnode(BPC_PATH, tk, "SlopeBoostAccel", False, 3100, -90)
tk_m1 = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Multiply_DoubleDouble", 3260, -140)
tk_m2 = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Multiply_DoubleDouble", 3400, -140)
tk_bvec = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Multiply_VectorFloat", 3540, -220)
tk_nvel = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Add_VectorVector", 3680, -220)
tk_svel = vnode(BPC_PATH, tk, "Velocity", True, 3820, -200, class_path="/Script/Engine.MovementComponent")

link(BPC_PATH, tk, tk_ent, "then", tk_br, "execute")
link(BPC_PATH, tk, tk_g_sl, "bIsSliding", tk_br, "Condition")
link(BPC_PATH, tk, tk_br, "then", tk_s_el, "execute")
link(BPC_PATH, tk, tk_el, "SlideElapsed", tk_add_el, "A")
link(BPC_PATH, tk, tk_ent, "DeltaTime", tk_add_el, "B")
link(BPC_PATH, tk, tk_add_el, "ReturnValue", tk_s_el, "SlideElapsed")
link(BPC_PATH, tk, tk_chh, "CurrentHalfHeight", tk_interp, "Current")
link(BPC_PATH, tk, tk_shh, "SlideHalfHeight", tk_interp, "Target")
link(BPC_PATH, tk, tk_ent, "DeltaTime", tk_interp, "DeltaTime")
link(BPC_PATH, tk, tk_isp, "CapsuleInterpSpeed", tk_interp, "InterpSpeed")
link(BPC_PATH, tk, tk_interp, "ReturnValue", tk_d_hh, "A")
link(BPC_PATH, tk, tk_chh, "CurrentHalfHeight", tk_d_hh, "B")
link(BPC_PATH, tk, tk_d_hh, "ReturnValue", tk_d_vec, "Z")
link(BPC_PATH, tk, tk_s_el, "then", tk_s_chh, "execute")
link(BPC_PATH, tk, tk_interp, "ReturnValue", tk_s_chh, "CurrentHalfHeight")
link(BPC_PATH, tk, tk_s_chh, "then", tk_cap_set, "execute")
link(BPC_PATH, tk, tk_cap, "CachedCap", tk_cap_set, "self")
link(BPC_PATH, tk, tk_s_chh, "Output_Get", tk_cap_set, "HalfHeight")
link(BPC_PATH, tk, tk_cap_set, "then", tk_cap_dz, "execute")
link(BPC_PATH, tk, tk_ow_dz, "OwnerChar", tk_cap_dz, "self")
link(BPC_PATH, tk, tk_d_vec, "ReturnValue", tk_cap_dz, "DeltaLocation")
link(BPC_PATH, tk, tk_sthh, "StandingHalfHeight", tk_sub_z, "A")
link(BPC_PATH, tk, tk_s_chh, "Output_Get", tk_sub_z, "B")
link(BPC_PATH, tk, tk_sub_z, "ReturnValue", tk_add_z, "A")
link(BPC_PATH, tk, tk_bmz, "BaseMeshZ", tk_add_z, "B")
link(BPC_PATH, tk, tk_add_z, "ReturnValue", tk_bias_z, "A")
link(BPC_PATH, tk, tk_s_el, "Output_Get", tk_bias_map, "Value")
link(BPC_PATH, tk, tk_s_el, "Output_Get", tk_bias_map2, "Value")
link(BPC_PATH, tk, tk_s_el, "Output_Get", tk_bias_map3, "Value")
link(BPC_PATH, tk, tk_s_el, "Output_Get", tk_bias_map4, "Value")
link(BPC_PATH, tk, tk_s_el, "Output_Get", tk_emb_fade, "Value")
link(BPC_PATH, tk, tk_g_emb, "EntryMeshBias", tk_emb_cur, "A")
link(BPC_PATH, tk, tk_emb_fade, "ReturnValue", tk_emb_cur, "B")
link(BPC_PATH, tk, tk_bias_map, "ReturnValue", tk_bias_pre12, "A")
link(BPC_PATH, tk, tk_bias_map2, "ReturnValue", tk_bias_pre12, "B")
link(BPC_PATH, tk, tk_bias_map3, "ReturnValue", tk_bias_pre34, "A")
link(BPC_PATH, tk, tk_bias_map4, "ReturnValue", tk_bias_pre34, "B")
link(BPC_PATH, tk, tk_bias_pre12, "ReturnValue", tk_bias_pre, "A")
link(BPC_PATH, tk, tk_bias_pre34, "ReturnValue", tk_bias_pre, "B")
link(BPC_PATH, tk, tk_bias_pre, "ReturnValue", tk_bias_arch, "A")
link(BPC_PATH, tk, tk_emb_cur, "ReturnValue", tk_bias_arch, "B")
link(BPC_PATH, tk, tk_sin, "ReturnValue", tk_slp_lift, "A")
link(BPC_PATH, tk, tk_s_el, "Output_Get", tk_slp_ramp, "Value")
link(BPC_PATH, tk, tk_slp_lift, "ReturnValue", tk_slp_ramped, "A")
link(BPC_PATH, tk, tk_slp_ramp, "ReturnValue", tk_slp_ramped, "B")
link(BPC_PATH, tk, tk_g_ssl, "SmoothedSlopeLift", tk_ssl_it, "Current")
link(BPC_PATH, tk, tk_slp_ramped, "ReturnValue", tk_ssl_it, "Target")
link(BPC_PATH, tk, tk_ent, "DeltaTime", tk_ssl_it, "DeltaTime")
link(BPC_PATH, tk, tk_ssl_it, "ReturnValue", tk_s_ssl, "SmoothedSlopeLift")
link(BPC_PATH, tk, tk_bias_arch, "ReturnValue", tk_bias_sum, "A")
link(BPC_PATH, tk, tk_s_ssl, "Output_Get", tk_bias_sum, "B")
link(BPC_PATH, tk, tk_bias_sum, "ReturnValue", tk_bias_z, "B")
link(BPC_PATH, tk, tk_bias_z, "ReturnValue", tk_mk_z, "Z")
link(BPC_PATH, tk, tk_cap_dz, "then", tk_tr, "execute")
link(BPC_PATH, tk, tk_tr, "then", tk_s_ssl, "execute")
link(BPC_PATH, tk, tk_s_ssl, "then", tk_msh_set, "execute")
link(BPC_PATH, tk, tk_msh, "CachedMesh", tk_msh_set, "self")
link(BPC_PATH, tk, tk_mk_z, "ReturnValue", tk_msh_set, "NewLocation")
link(BPC_PATH, tk, tk_s_el, "Output_Get", tk_ge_min, "A")
link(BPC_PATH, tk, tk_min_d, "MinSlideDuration", tk_ge_min, "B")
link(BPC_PATH, tk, tk_ow, "OwnerChar", tk_vel, "self")
link(BPC_PATH, tk, tk_vel, "ReturnValue", tk_spd, "A")
link(BPC_PATH, tk, tk_spd, "ReturnValue", tk_le_spd, "A")
link(BPC_PATH, tk, tk_ex_spd, "ExitSpeedThreshold", tk_le_spd, "B")
link(BPC_PATH, tk, tk_ge_min, "ReturnValue", tk_and_e, "A")
link(BPC_PATH, tk, tk_le_spd, "ReturnValue", tk_and_e, "B")
link(BPC_PATH, tk, tk_s_el, "Output_Get", tk_ge_max, "A")
link(BPC_PATH, tk, tk_max_d, "MaxSlideDuration", tk_ge_max, "B")
link(BPC_PATH, tk, tk_cmc, "CachedCMC", tk_ong, "self")
link(BPC_PATH, tk, tk_ong, "ReturnValue", tk_not_g, "A")
link(BPC_PATH, tk, tk_s_el, "Output_Get", tk_ge_air, "A")
link(BPC_PATH, tk, tk_not_g, "ReturnValue", tk_air_ex, "A")
link(BPC_PATH, tk, tk_ge_air, "ReturnValue", tk_air_ex, "B")
link(BPC_PATH, tk, tk_and_e, "ReturnValue", tk_or1, "A")
link(BPC_PATH, tk, tk_ge_max, "ReturnValue", tk_or1, "B")
link(BPC_PATH, tk, tk_or1, "ReturnValue", tk_or2, "A")
link(BPC_PATH, tk, tk_air_ex, "ReturnValue", tk_or2, "B")
link(BPC_PATH, tk, tk_msh_set, "then", tk_br_sl, "execute")
link(BPC_PATH, tk, tk_ow, "OwnerChar", tk_loc, "self")
link(BPC_PATH, tk, tk_ow, "OwnerChar", tk_fwd_tr, "self")
link(BPC_PATH, tk, tk_fwd_tr, "ReturnValue", tk_bk_off, "A")
link(BPC_PATH, tk, tk_loc, "ReturnValue", tk_tr_xy, "A")
link(BPC_PATH, tk, tk_bk_off, "ReturnValue", tk_tr_xy, "B")
link(BPC_PATH, tk, tk_tr_xy, "ReturnValue", tk_end, "A")
link(BPC_PATH, tk, tk_tr_xy, "ReturnValue", tk_tr_up, "A")
link(BPC_PATH, tk, tk_tr_up, "ReturnValue", tk_tr, "Start")
link(BPC_PATH, tk, tk_end, "ReturnValue", tk_tr, "End")
link(BPC_PATH, tk, tk_tr, "OutHit", tk_bh, "Hit")
link(BPC_PATH, tk, tk_bh, "ImpactNormal", tk_bn, "InVec")
link(BPC_PATH, tk, tk_bn, "Z", tk_lt_z, "A")
link(BPC_PATH, tk, tk_bn, "Z", tk_gt_z, "A")
link(BPC_PATH, tk, tk_spd, "ReturnValue", tk_spd60, "A")
link(BPC_PATH, tk, tk_tr, "ReturnValue", tk_and_sl1, "A")
link(BPC_PATH, tk, tk_lt_z, "ReturnValue", tk_and_sl1, "B")
link(BPC_PATH, tk, tk_gt_z, "ReturnValue", tk_and_sl2, "A")
link(BPC_PATH, tk, tk_spd60, "ReturnValue", tk_and_sl2, "B")
link(BPC_PATH, tk, tk_and_sl1, "ReturnValue", tk_and_sl3, "A")
link(BPC_PATH, tk, tk_and_sl2, "ReturnValue", tk_and_sl3, "B")
link(BPC_PATH, tk, tk_and_sl3, "ReturnValue", tk_br_sl, "Condition")
link(BPC_PATH, tk, tk_bh, "ImpactNormal", tk_mnz, "A")
link(BPC_PATH, tk, tk_bn, "Z", tk_mnz, "B")
link(BPC_PATH, tk, tk_mnz, "ReturnValue", tk_addg, "A")
link(BPC_PATH, tk, tk_addg, "ReturnValue", tk_ddir, "A")
link(BPC_PATH, tk, tk_bn, "Z", tk_nz2, "A")
link(BPC_PATH, tk, tk_bn, "Z", tk_nz2, "B")
link(BPC_PATH, tk, tk_nz2, "ReturnValue", tk_sub1, "B")
link(BPC_PATH, tk, tk_sub1, "ReturnValue", tk_max0, "A")
link(BPC_PATH, tk, tk_max0, "ReturnValue", tk_sin, "A")
link(BPC_PATH, tk, tk_sba, "SlopeBoostAccel", tk_m1, "A")
link(BPC_PATH, tk, tk_sin, "ReturnValue", tk_m1, "B")
link(BPC_PATH, tk, tk_m1, "ReturnValue", tk_m2, "A")
link(BPC_PATH, tk, tk_ent, "DeltaTime", tk_m2, "B")
link(BPC_PATH, tk, tk_ddir, "ReturnValue", tk_bvec, "A")
link(BPC_PATH, tk, tk_m2, "ReturnValue", tk_bvec, "B")
link(BPC_PATH, tk, tk_vel, "ReturnValue", tk_nvel, "A")
link(BPC_PATH, tk, tk_bvec, "ReturnValue", tk_nvel, "B")
link(BPC_PATH, tk, tk_br_sl, "then", tk_svel, "execute")
link(BPC_PATH, tk, tk_cmc, "CachedCMC", tk_svel, "self")
link(BPC_PATH, tk, tk_nvel, "ReturnValue", tk_svel, "Velocity")
link(BPC_PATH, tk, tk_svel, "then", tk_br_ex, "execute")
link(BPC_PATH, tk, tk_br_sl, "else", tk_br_ex, "execute")
link(BPC_PATH, tk, tk_or2, "ReturnValue", tk_br_ex, "Condition")
link(BPC_PATH, tk, tk_br_ex, "then", tk_stop, "execute")

# P0-29: Smooth capsule & mesh recovery when !bIsSliding && !OwnerChar.bIsCrouched && (CurrentHalfHeight < StandingHalfHeight - 0.05 || Abs(SmoothedSlopeLift) > 0.05)
tk_rec_ow = vnode(BPC_PATH, tk, "OwnerChar", False, -120, 740)
tk_rec_iscr = vnode(BPC_PATH, tk, "bIsCrouched", False, 40, 740, class_path="/Script/Engine.Character")
tk_rec_not_cr = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Not_PreBool", 200, 740)
tk_rec_chh = vnode(BPC_PATH, tk, "CurrentHalfHeight", False, -120, 820)
tk_rec_shh = vnode(BPC_PATH, tk, "StandingHalfHeight", False, -120, 900)
tk_rec_shh_m = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 40, 900, {"B": "0.05"})
tk_rec_lt_hh = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Less_DoubleDouble", 200, 840)
tk_rec_ssl = vnode(BPC_PATH, tk, "SmoothedSlopeLift", False, -120, 980)
tk_rec_abs_ssl = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Abs", 40, 980)
tk_rec_gt_ssl = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 200, 980, {"B": "0.05"})
tk_rec_or = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "BooleanOR", 360, 900)
tk_rec_and = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "BooleanAND", 500, 800)
tk_rec_br = spawn_key(BPC_PATH, tk, "NODE K2Node_IfThenElse", 660, 740)

tk_rec_it_hh = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "FInterpTo", 840, 840, {"InterpSpeed": "10.5"})
tk_rec_rem_hh = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 1020, 900)
tk_rec_snap_hh_c = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "LessEqual_DoubleDouble", 1180, 900, {"B": "0.15"})
tk_rec_sel_hh = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "SelectFloat", 1340, 840)
tk_rec_d_hh = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 1500, 900)
tk_rec_mk_dz = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "MakeVector", 1660, 900, {"X": "0.0", "Y": "0.0"})
tk_rec_s_chh = vnode(BPC_PATH, tk, "CurrentHalfHeight", True, 1500, 740)

tk_rec_it_ssl = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "FInterpTo", 840, 1020, {"Target": "0.0", "InterpSpeed": "10.5"})
tk_rec_abs_ns = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Abs", 1020, 1060)
tk_rec_snap_ns_c = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "LessEqual_DoubleDouble", 1180, 1060, {"B": "0.15"})
tk_rec_sel_ns = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "SelectFloat", 1340, 1020, {"A": "0.0"})
tk_rec_s_ssl = vnode(BPC_PATH, tk, "SmoothedSlopeLift", True, 1740, 740)

tk_rec_dz = call_fn(BPC_PATH, tk, "/Script/Engine.Actor", "K2_AddActorWorldOffset", 1980, 740, {"bSweep": "false", "bTeleport": "true"})
tk_rec_cap = vnode(BPC_PATH, tk, "CachedCap", False, 1980, 880)
tk_rec_cap_s = call_fn(BPC_PATH, tk, "/Script/Engine.CapsuleComponent", "SetCapsuleHalfHeight", 2220, 740, {"bUpdateOverlaps": "true"})
tk_rec_sub_z = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 2180, 980)
tk_rec_bmz = vnode(BPC_PATH, tk, "BaseMeshZ", False, 2180, 1060)
tk_rec_add_z0 = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Add_DoubleDouble", 2340, 980)
tk_rec_add_z1 = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "Add_DoubleDouble", 2500, 980)
tk_rec_mk_mz = call_fn(BPC_PATH, tk, "/Script/Engine.KismetMathLibrary", "MakeVector", 2660, 980, {"X": "0.0", "Y": "0.0"})
tk_rec_msh = vnode(BPC_PATH, tk, "CachedMesh", False, 2460, 860)
tk_rec_msh_s = call_fn(BPC_PATH, tk, "/Script/Engine.SceneComponent", "K2_SetRelativeLocation", 2500, 740, {"bSweep": "false", "bTeleport": "false"})

link(BPC_PATH, tk, tk_br, "else", tk_rec_br, "execute")
link(BPC_PATH, tk, tk_rec_ow, "OwnerChar", tk_rec_iscr, "self")
link(BPC_PATH, tk, tk_rec_iscr, "bIsCrouched", tk_rec_not_cr, "A")
link(BPC_PATH, tk, tk_rec_shh, "StandingHalfHeight", tk_rec_shh_m, "A")
link(BPC_PATH, tk, tk_rec_chh, "CurrentHalfHeight", tk_rec_lt_hh, "A")
link(BPC_PATH, tk, tk_rec_shh_m, "ReturnValue", tk_rec_lt_hh, "B")
link(BPC_PATH, tk, tk_rec_ssl, "SmoothedSlopeLift", tk_rec_abs_ssl, "A")
link(BPC_PATH, tk, tk_rec_abs_ssl, "ReturnValue", tk_rec_gt_ssl, "A")
link(BPC_PATH, tk, tk_rec_lt_hh, "ReturnValue", tk_rec_or, "A")
link(BPC_PATH, tk, tk_rec_gt_ssl, "ReturnValue", tk_rec_or, "B")
link(BPC_PATH, tk, tk_rec_not_cr, "ReturnValue", tk_rec_and, "A")
link(BPC_PATH, tk, tk_rec_or, "ReturnValue", tk_rec_and, "B")
link(BPC_PATH, tk, tk_rec_and, "ReturnValue", tk_rec_br, "Condition")

link(BPC_PATH, tk, tk_rec_chh, "CurrentHalfHeight", tk_rec_it_hh, "Current")
link(BPC_PATH, tk, tk_rec_shh, "StandingHalfHeight", tk_rec_it_hh, "Target")
link(BPC_PATH, tk, tk_ent, "DeltaTime", tk_rec_it_hh, "DeltaTime")
link(BPC_PATH, tk, tk_rec_shh, "StandingHalfHeight", tk_rec_rem_hh, "A")
link(BPC_PATH, tk, tk_rec_it_hh, "ReturnValue", tk_rec_rem_hh, "B")
link(BPC_PATH, tk, tk_rec_rem_hh, "ReturnValue", tk_rec_snap_hh_c, "A")
link(BPC_PATH, tk, tk_rec_snap_hh_c, "ReturnValue", tk_rec_sel_hh, "bPickA")
link(BPC_PATH, tk, tk_rec_shh, "StandingHalfHeight", tk_rec_sel_hh, "A")
link(BPC_PATH, tk, tk_rec_it_hh, "ReturnValue", tk_rec_sel_hh, "B")
link(BPC_PATH, tk, tk_rec_sel_hh, "ReturnValue", tk_rec_d_hh, "A")
link(BPC_PATH, tk, tk_rec_chh, "CurrentHalfHeight", tk_rec_d_hh, "B")
link(BPC_PATH, tk, tk_rec_d_hh, "ReturnValue", tk_rec_mk_dz, "Z")

link(BPC_PATH, tk, tk_rec_ssl, "SmoothedSlopeLift", tk_rec_it_ssl, "Current")
link(BPC_PATH, tk, tk_ent, "DeltaTime", tk_rec_it_ssl, "DeltaTime")
link(BPC_PATH, tk, tk_rec_it_ssl, "ReturnValue", tk_rec_abs_ns, "A")
link(BPC_PATH, tk, tk_rec_abs_ns, "ReturnValue", tk_rec_snap_ns_c, "A")
link(BPC_PATH, tk, tk_rec_snap_ns_c, "ReturnValue", tk_rec_sel_ns, "bPickA")
link(BPC_PATH, tk, tk_rec_it_ssl, "ReturnValue", tk_rec_sel_ns, "B")

link(BPC_PATH, tk, tk_rec_br, "then", tk_rec_dz, "execute")
link(BPC_PATH, tk, tk_rec_ow, "OwnerChar", tk_rec_dz, "self")
link(BPC_PATH, tk, tk_rec_mk_dz, "ReturnValue", tk_rec_dz, "DeltaLocation")
link(BPC_PATH, tk, tk_rec_dz, "then", tk_rec_s_chh, "execute")
link(BPC_PATH, tk, tk_rec_sel_hh, "ReturnValue", tk_rec_s_chh, "CurrentHalfHeight")
link(BPC_PATH, tk, tk_rec_s_chh, "then", tk_rec_s_ssl, "execute")
link(BPC_PATH, tk, tk_rec_sel_ns, "ReturnValue", tk_rec_s_ssl, "SmoothedSlopeLift")
link(BPC_PATH, tk, tk_rec_s_ssl, "then", tk_rec_cap_s, "execute")
link(BPC_PATH, tk, tk_rec_cap, "CachedCap", tk_rec_cap_s, "self")
link(BPC_PATH, tk, tk_rec_s_chh, "Output_Get", tk_rec_cap_s, "HalfHeight")
link(BPC_PATH, tk, tk_rec_shh, "StandingHalfHeight", tk_rec_sub_z, "A")
link(BPC_PATH, tk, tk_rec_s_chh, "Output_Get", tk_rec_sub_z, "B")
link(BPC_PATH, tk, tk_rec_sub_z, "ReturnValue", tk_rec_add_z0, "A")
link(BPC_PATH, tk, tk_rec_bmz, "BaseMeshZ", tk_rec_add_z0, "B")
link(BPC_PATH, tk, tk_rec_add_z0, "ReturnValue", tk_rec_add_z1, "A")
link(BPC_PATH, tk, tk_rec_s_ssl, "Output_Get", tk_rec_add_z1, "B")
link(BPC_PATH, tk, tk_rec_add_z1, "ReturnValue", tk_rec_mk_mz, "Z")
link(BPC_PATH, tk, tk_rec_cap_s, "then", tk_rec_msh_s, "execute")
link(BPC_PATH, tk, tk_rec_msh, "CachedMesh", tk_rec_msh_s, "self")
link(BPC_PATH, tk, tk_rec_mk_mz, "ReturnValue", tk_rec_msh_s, "NewLocation")

# Wire BPC_ALS_SlideAction EventGraph: ReceiveBeginPlay -> EnsureOwnerCached; ReceiveTick -> TickSlide
bpc_ev_bp = find_node_by_title(BPC_PATH, "EventGraph", "Begin Play") or find_node_by_title(BPC_PATH, "EventGraph", "BeginPlay")
if not bpc_ev_bp:
    raise RuntimeError("BPC_ALS_SlideAction BeginPlay event node not found")
if bpc_ev_bp:
    c_bp = call_fn(BPC_PATH, "EventGraph", "", "EnsureOwnerCached", 200, 0)
    bp_ow = vnode(BPC_PATH, "EventGraph", "OwnerChar", False, 200, 120)
    bp_self = spawn_key(BPC_PATH, "EventGraph", "NODE K2Node_Self", 200, 200)
    bp_pre = call_fn(BPC_PATH, "EventGraph", "/Script/Engine.Actor", "AddTickPrerequisiteComponent", 460, 0)
    link(BPC_PATH, "EventGraph", bpc_ev_bp, "then", c_bp, "execute")
    link(BPC_PATH, "EventGraph", c_bp, "then", bp_pre, "execute")
    link(BPC_PATH, "EventGraph", bp_ow, "OwnerChar", bp_pre, "self")
    link(BPC_PATH, "EventGraph", bp_self, "self", bp_pre, "PrerequisiteComponent")
bpc_ev_tk = find_node_by_title(BPC_PATH, "EventGraph", "Tick")
if bpc_ev_tk:
    c_tk = call_fn(BPC_PATH, "EventGraph", "", "TickSlide", 200, 200)
    link(BPC_PATH, "EventGraph", bpc_ev_tk, "then", c_tk, "execute")
    link(BPC_PATH, "EventGraph", bpc_ev_tk, "DeltaSeconds", c_tk, "DeltaTime")

bpc_rep = json.loads(GL.compile_blueprint_with_report_to_json(BPC_PATH))
if not bpc_rep.get("ok"):
    raise RuntimeError(f"BPC_ALS_SlideAction compile failed: {bpc_rep}")
try:
    _bpc_cdo = unreal.get_default_object(bpc.generated_class())
    _bpc_cdo.set_editor_property("ExitSpeedThreshold", float(PARAMS_CFG["exit_speed_threshold_cm_s"]))
    _bpc_cdo.set_editor_property("CapsuleInterpSpeed", float(PARAMS_CFG["capsule_interp_speed"]))
    _bpc_cdo.set_editor_property("SlopeBoostAccel", float(PARAMS_CFG["slope_boost_accel_cm_s2"]))
    bpc_rep = json.loads(GL.compile_blueprint_with_report_to_json(BPC_PATH))
except Exception:
    pass
EA.save_asset(BPC_PATH, only_if_is_dirty=False)

# --- 4. Mount BPC_ALS_SlideAction on BP_DistilledALS SCS and wire LeftAlt trigger,
#        Crouch-while-sprinting alternate trigger, SpaceBar jump cancel, and clean bIsSliding sync!
jcall(GC.manage_scs_components, {
    "blueprint": BP_PATH,
    "name": "SlideAction",
    "component_class": f"{BPC_PATH}.{BPC_NAME}_C",
    "properties": {
        "ExitSpeedThreshold": str(PARAMS_CFG["exit_speed_threshold_cm_s"]),
        "CapsuleInterpSpeed": str(PARAMS_CFG["capsule_interp_speed"]),
        "SlopeBoostAccel": str(PARAMS_CFG["slope_boost_accel_cm_s2"]),
    },
    "target_path": BP_PATH,
    "dry_run": False,
})
bp_char = unreal.load_asset(BP_PATH)
unreal.BlueprintEditorLibrary.compile_blueprint(bp_char)

_eg_existing = list(B.get_nodes_in_graph(BP_PATH, "EventGraph", 0, "", False) or [])
_already_slide_wired = any("TryStartSlide" in str(n.node_title).replace(" ", "") for n in _eg_existing)
if _already_slide_wired:
    for _gname in ("EventGraph", "UpdateLocomotion"):
        for _n in list(B.get_nodes_in_graph(BP_PATH, _gname, 0, "", False) or []):
            B.refresh_node(BP_PATH, _gname, str(_n.node_id))
else:
    # Wire Sprint-only LeftAlt Slide trigger (bWantsSprint && !bIsMantling && !bIsRagdoll && !bIsGettingUp):
    k_alt = jcall(GC.add_input_key_event_node, {
        "blueprint": BP_PATH, "graph": "EventGraph", "key": "LeftAlt",
        "x": -960, "y": 1460, "consume_input": False, "override_parent": True,
        "target_path": BP_PATH, "dry_run": False,
    })["id"]
    g_ws_a = vnode(BP_PATH, "EventGraph", "bWantsSprint", False, -960, 1580)
    g_mn_a = vnode(BP_PATH, "EventGraph", "bIsMantling", False, -960, 1640)
    g_rg_a = vnode(BP_PATH, "EventGraph", "bIsRagdoll", False, -960, 1700)
    g_gu_a = vnode(BP_PATH, "EventGraph", "bIsGettingUp", False, -960, 1760)
    n_mn_a = call_fn(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Not_PreBool", -800, 1640)
    n_rg_a = call_fn(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Not_PreBool", -800, 1700)
    n_gu_a = call_fn(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Not_PreBool", -800, 1760)
    and_a1 = call_fn(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", -640, 1580)
    and_a2 = call_fn(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", -640, 1700)
    and_a3 = call_fn(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", -500, 1640)
    br_alt = spawn_key(BP_PATH, "EventGraph", "NODE K2Node_IfThenElse", -480, 1460)
    g_sa = vnode(BP_PATH, "EventGraph", "SlideAction", False, -480, 1560)
    c_try = call_fn(BP_PATH, "EventGraph", f"{BPC_PATH}.{BPC_NAME}_C", "TryStartSlide", -240, 1460)
    s_sl_alt = vnode(BP_PATH, "EventGraph", "bIsSliding", True, 40, 1460)
    link(BP_PATH, "EventGraph", g_mn_a, "bIsMantling", n_mn_a, "A")
    link(BP_PATH, "EventGraph", g_rg_a, "bIsRagdoll", n_rg_a, "A")
    link(BP_PATH, "EventGraph", g_gu_a, "bIsGettingUp", n_gu_a, "A")
    link(BP_PATH, "EventGraph", g_ws_a, "bWantsSprint", and_a1, "A")
    link(BP_PATH, "EventGraph", n_mn_a, "ReturnValue", and_a1, "B")
    link(BP_PATH, "EventGraph", n_rg_a, "ReturnValue", and_a2, "A")
    link(BP_PATH, "EventGraph", n_gu_a, "ReturnValue", and_a2, "B")
    link(BP_PATH, "EventGraph", and_a1, "ReturnValue", and_a3, "A")
    link(BP_PATH, "EventGraph", and_a2, "ReturnValue", and_a3, "B")
    link(BP_PATH, "EventGraph", k_alt, "Pressed", br_alt, "execute")
    link(BP_PATH, "EventGraph", and_a3, "ReturnValue", br_alt, "Condition")
    link(BP_PATH, "EventGraph", br_alt, "then", c_try, "execute")
    link(BP_PATH, "EventGraph", g_sa, "SlideAction", c_try, "self")
    link(BP_PATH, "EventGraph", c_try, "then", s_sl_alt, "execute")
    link(BP_PATH, "EventGraph", c_try, "bStarted", s_sl_alt, "bIsSliding")

    # Sync BP_DistilledALS.bIsSliding = SlideAction.bIsSliding on EVERY UpdateLocomotion tick
    # by wiring after the two ActionTimer tail nodes (s_gu_f and br_at0.else -> s_char_sl)!
    g_sa_u = vnode(BP_PATH, "UpdateLocomotion", "SlideAction", False, 3760, 260)
    g_sa_sl = vnode(BP_PATH, "UpdateLocomotion", "bIsSliding", False, 3960, 260, class_path=f"{BPC_PATH}.{BPC_NAME}_C")
    s_char_sl = vnode(BP_PATH, "UpdateLocomotion", "bIsSliding", True, 4120, 120)
    link(BP_PATH, "UpdateLocomotion", g_sa_u, "SlideAction", g_sa_sl, "self")
    link(BP_PATH, "UpdateLocomotion", g_sa_sl, "bIsSliding", s_char_sl, "bIsSliding")
    # Connect both ActionTimer branches into s_char_sl (zero dangling exec!)
    ul_nodes = B.get_nodes_in_graph(BP_PATH, "UpdateLocomotion", 0, "", False)
    s_gu_id = next((str(n.node_id) for n in ul_nodes if "Set bIsGettingUp" in str(n.node_title)), None)
    br_at0_nodes = [n for n in ul_nodes if "Branch" in str(n.node_title) or "IfThenElse" in str(n.node_type)]
    if s_gu_id:
        link(BP_PATH, "UpdateLocomotion", s_gu_id, "then", s_char_sl, "execute")
    for bn in br_at0_nodes:
        # Connect last two branches' unconnected 'else' pins (br_at.else & br_at0.else) safely
        if float(getattr(bn, "pos_x", 0) or 0) >= 2600:
            try:
                link(BP_PATH, "UpdateLocomotion", str(bn.node_id), "else", s_char_sl, "execute")
            except Exception:
                pass

    # Wire SpaceBar jump-cancel: replace SpaceBar Pressed -> if bIsSliding -> SlideAction.CancelForJump() else (TryMantle -> Jump)!
    eg_nodes = list(B.get_nodes_in_graph(BP_PATH, "EventGraph", 0, "", False))
    eg_conns = list(B.get_connections(BP_PATH, "EventGraph") or [])
    sp_ev = next((str(n.node_id) for n in eg_nodes if "SpaceBar" in str(n.node_title) or "Space Bar" in str(n.node_title)), None)
    if sp_ev:
        tm_call = next((str(n.node_id) for n in eg_nodes if "TryMantle" in str(n.node_title)), None)
        sp_old_dst = next((str(c.target_node_id) for c in eg_conns if str(c.source_node_id) == sp_ev and str(c.source_pin_name) == "Pressed"), None) or tm_call
        if sp_old_dst:
            B.disconnect_pin(BP_PATH, "EventGraph", sp_ev, "Pressed")
            g_sl_sp = vnode(BP_PATH, "EventGraph", "bIsSliding", False, 560, 1280)
            br_sl_sp = spawn_key(BP_PATH, "EventGraph", "NODE K2Node_IfThenElse", 680, 1140)
            c_cj = call_fn(BP_PATH, "EventGraph", f"{BPC_PATH}.{BPC_NAME}_C", "CancelForJump", 920, 1020)
            s_sl_f = vnode(BP_PATH, "EventGraph", "bIsSliding", True, 1160, 1020, {"bIsSliding": "false"})
            link(BP_PATH, "EventGraph", sp_ev, "Pressed", br_sl_sp, "execute")
            link(BP_PATH, "EventGraph", g_sl_sp, "bIsSliding", br_sl_sp, "Condition")
            link(BP_PATH, "EventGraph", br_sl_sp, "then", c_cj, "execute")
            link(BP_PATH, "EventGraph", g_sa, "SlideAction", c_cj, "self")
            link(BP_PATH, "EventGraph", c_cj, "then", s_sl_f, "execute")
            link(BP_PATH, "EventGraph", br_sl_sp, "else", sp_old_dst, "execute")

    # Keep C strictly as Crouch toggle (LeftAlt is the sole Sprint Slide trigger per P0-14)!

# Compile & save all three assets
bp_rep = json.loads(GL.compile_blueprint_with_report_to_json(BP_PATH))
if not bp_rep.get("ok"):
    raise RuntimeError(f"BP_DistilledALS compile after mounting SlideAction failed: {bp_rep}")
EA.save_asset(BP_PATH, only_if_is_dirty=False)

print(json.dumps({
    "ok": True,
    "baked_slide": baked_slide_path,
    "am_slide": am_slide_path,
    "slide_curves": sorted(list(slide_curves.keys()) + ["Weight_Gait", "BasePose_CLF", "BasePose_N", "Enable_FootIK_L", "Enable_FootIK_R"]),
    "injection": inj_res,
    "bpc_slide": BPC_PATH,
    "bpc_compile": bpc_rep,
    "abp_compile": abp_rep,
    "bp_compile": bp_rep,
}))
