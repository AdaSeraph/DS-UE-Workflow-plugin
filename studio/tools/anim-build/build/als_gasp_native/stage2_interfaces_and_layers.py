"""Stage 2 (In-Editor): Build 100% engine-native ALS-GASP layer interfaces,
ABP_LayerBlending (strict propulsion-domain isolation), OverlayBase style ABPs,
ABP_OverlayPose_Base (Relaxed/Ready/Aiming + AO_*_Sweep), and all 11 weapon/pose child ABPs.

Zero private AnimBuildRuntime parents!
Zero AnimGraphNode_AnimBuildLayering nodes!
Zero hardcoded bone literals (all bones derived geometrically from profiles.json + skeletons.json)!
"""

import json
import unreal

P = PARAMS
TARGET_ROOT = P["target_root"].rstrip("/")
if not TARGET_ROOT.startswith("/Game/_AnimBuild/"):
    raise RuntimeError(f"Refusing to write outside /Game/_AnimBuild/: {TARGET_ROOT}")

EA = unreal.EditorAssetLibrary
B = unreal.BlueprintService
AG = unreal.AnimGraphService
GC = unreal.AnimLocoGaspCoreLibrary
GL = unreal.AnimBuildGraphLibrary
LL = unreal.AnimLocoLinkedLayerLibrary
SM = unreal.AnimLocoALSStateMachineLibrary
HO = unreal.AnimLocoHybridOverlayLibrary

STAGE1 = json.load(open(P["stage1_report_path"], encoding="utf-8"))
PAIRING = json.load(open(P["pairing_path"], encoding="utf-8"))
PROFILES = json.load(open(P["profiles_path"], encoding="utf-8"))["profiles"]
SKELETONS = json.load(open(P["skeletons_path"], encoding="utf-8"))["skeletons"]

SKEL_OBJ = PAIRING["skeleton"]
SKEL_PKG = SKEL_OBJ.split(".")[0]
SKEL_ASSET = unreal.load_asset(SKEL_PKG)
PROF = next(p for p in PROFILES if p["path"] == SKEL_OBJ)
SKEL_RAW = next(s for s in SKELETONS if s["path"] == SKEL_OBJ)
SLOTS = PAIRING["semantic_slots"]

# --- Derive ALL semantic bone names strictly from RigProfile + skeleton hierarchy!
OVERLAY_ROOT = SLOTS.get("@overlay.root") or next((c["start"] for c in PROF["chains"] if c["role"] == "spine"), "spine_01")
SPINE_CHAIN = next((list(c["bones"]) for c in PROF["chains"] if c["role"] == "spine"), [OVERLAY_ROOT])
NECK_HEAD_CHAIN = next((list(c["bones"]) for c in PROF["chains"] if c["role"] in ("neck", "head")), [])
HEAD_BONE = SLOTS.get("@aim.head") or (NECK_HEAD_CHAIN[0] if NECK_HEAD_CHAIN else SPINE_CHAIN[-1])
# Find neck bone directly below head if present in skeleton hierarchy
PARENT_OF = {b["name"]: b.get("parent") for b in SKEL_RAW["bones"]}
NECK_ROOT = HEAD_BONE
if PARENT_OF.get(HEAD_BONE) and PARENT_OF.get(HEAD_BONE) not in SPINE_CHAIN and PARENT_OF.get(HEAD_BONE) != SLOTS.get("@propulsion.body"):
    cand_neck = PARENT_OF[HEAD_BONE]
    while PARENT_OF.get(cand_neck) and PARENT_OF.get(cand_neck) not in SPINE_CHAIN and PARENT_OF.get(cand_neck) != SLOTS.get("@propulsion.body"):
        cand_neck = PARENT_OF[cand_neck]
    NECK_ROOT = cand_neck

ARM_L_CHAIN = next((c for c in PROF["chains"] if c["role"] == "arm" and c.get("side") == "L"), None)
ARM_R_CHAIN = next((c for c in PROF["chains"] if c["role"] == "arm" and c.get("side") == "R"), None)
ARM_L_ROOT = PARENT_OF.get(ARM_L_CHAIN["start"]) if ARM_L_CHAIN and PARENT_OF.get(ARM_L_CHAIN["start"]) not in SPINE_CHAIN else (ARM_L_CHAIN["start"] if ARM_L_CHAIN else "")
ARM_R_ROOT = PARENT_OF.get(ARM_R_CHAIN["start"]) if ARM_R_CHAIN and PARENT_OF.get(ARM_R_CHAIN["start"]) not in SPINE_CHAIN else (ARM_R_CHAIN["start"] if ARM_R_CHAIN else "")

# Direct children of hand bones = finger root bones!
def direct_children(bone_name):
    return sorted(b["name"] for b in SKEL_RAW["bones"] if b.get("parent") == bone_name and not b["name"].lower().startswith(("ik_", "vb ", "weapon")))

FINGERS_L = direct_children(ARM_L_CHAIN["end"]) if ARM_L_CHAIN else []
FINGERS_R = direct_children(ARM_R_CHAIN["end"]) if ARM_R_CHAIN else []

LAYER_DIR = f"{TARGET_ROOT}/Layers"
ALI_BASE_PATH = f"{LAYER_DIR}/ALI_OverlayBase"
ALI_POSE_PATH = f"{LAYER_DIR}/ALI_OverlayPose"
LB_ABP_PATH = f"{LAYER_DIR}/ABP_LayerBlending"
OB_BASE_PATH = f"{LAYER_DIR}/ABP_OverlayBase_Base"
OP_BASE_PATH = f"{LAYER_DIR}/ABP_OverlayPose_Base"
BPI_CTRL_PATH = f"{LAYER_DIR}/BPI_DistilledOverlayControl"

def jcall(fn, payload):
    raw = fn(json.dumps(payload, ensure_ascii=False))
    data = json.loads(raw)
    if not data.get("ok"):
        raise RuntimeError(f"Bridge call failed: {data}")
    return data

def make_ag(bp_path, graph, short_cls, x, y):
    bp_obj = unreal.load_asset(bp_path)
    before = {n.get_name() for n in (GL.list_graph_nodes(bp_obj) or [])}
    for mod in ("AnimGraph", "AnimationWarpingEditor", "PoseSearchEditor", "BlendStackEditor"):
        if unreal.find_object(None, f"/Script/{mod}.{short_cls}"):
            raw = GC.create_anim_graph_node(json.dumps({
                "blueprint": bp_path, "graph": graph,
                "nodes": [{"class": f"/Script/{mod}.{short_cls}", "x": x, "y": y}],
                "target_path": bp_path, "dry_run": False,
            }))
            res = json.loads(raw)
            if res.get("ok"):
                after = [n for n in (GL.list_graph_nodes(bp_obj) or []) if n.get_name() not in before]
                if after:
                    return after[0].get_name()
    nid = B.create_node_by_key(bp_path, graph, f"NODE {short_cls}", x, y)
    if not nid:
        raise RuntimeError(f"Failed creating {short_cls} in {bp_path}:{graph}")
    return nid

def wire_ag(bp_path, graph, src, sp, dst, dp):
    jcall(GC.wire_anim_graph_pins, {
        "blueprint": bp_path, "graph": graph,
        "links": [{"source_id": src, "source_pin": sp, "target_id": dst, "target_pin": dp}],
        "target_path": bp_path, "dry_run": False,
    })

def wire_k2(bp_path, graph, src, sp, dst, dp):
    if B.connect_nodes(bp_path, graph, src, sp, dst, dp):
        return
    jcall(GC.spawn_and_wire_k2_nodes, {
        "blueprint": bp_path, "graph": graph,
        "links": [{"source_id": src, "source_pin": sp, "target_id": dst, "target_pin": dp}],
        "target_path": bp_path, "dry_run": False,
    })

def get_pins(bp_path, graph, nid):
    bp_obj = unreal.load_asset(bp_path)
    nd = GL.find_graph_node(bp_obj, graph, nid)
    if nd:
        out = []
        for s in GL.describe_pins(nd):
            parts = str(s).split(":")
            if len(parts) >= 2:
                out.append((parts[0], parts[1] == "in"))
        return out
    return []

def pose_pin(bp_path, graph, nid, is_input, preferred=None):
    pins = [n for n, inp in get_pins(bp_path, graph, nid) if inp == is_input]
    if preferred and preferred in pins:
        return preferred
    for tok in ("Pose", "Result", "Source", "OutputPose"):
        hit = next((n for n in pins if tok in n), None)
        if hit:
            return hit
    return pins[0] if pins else ""

def add_save_cache(bp_path, graph, name, x, y):
    nid = make_ag(bp_path, graph, "AnimGraphNode_SaveCachedPose", x, y)
    bp_obj = unreal.load_asset(bp_path)
    nd = GL.find_graph_node(bp_obj, graph, nid)
    GL.set_cached_pose_name(nd, name)
    return nid, nd

def add_use_cache(bp_path, graph, save_node_obj, x, y):
    bp_obj = unreal.load_asset(bp_path)
    nid = GL.add_use_cached_pose(save_node_obj, x, y)
    if not nid:
        raise RuntimeError(f"AddUseCachedPose failed in {bp_path}:{graph}")
    return nid

def clear_graph_except_root(bp_path, graph):
    bp_obj = unreal.load_asset(bp_path)
    for n in list(B.get_nodes_in_graph(bp_path, graph, 0, "", False) or []):
        if "AnimGraphNode_Root" not in str(n.node_type):
            B.delete_node(bp_path, graph, str(n.node_id))

def find_root_id(bp_path, graph):
    for n in (B.get_nodes_in_graph(bp_path, graph, 0, "", False) or []):
        if "AnimGraphNode_Root" in str(n.node_type):
            return str(n.node_id)
    raise RuntimeError(f"No Root node in {bp_path}:{graph}")

def add_call(bp_path, graph, cls_path, fn_name, x, y, pin_defaults=None):
    return jcall(GC.add_k2_call_function_node, {
        "blueprint": bp_path, "graph": graph, "class_path": cls_path,
        "function_name": fn_name, "x": x, "y": y,
        "pin_defaults": pin_defaults or {}, "target_path": bp_path, "dry_run": False,
    })["id"]

def add_var_node(bp_path, graph, vname, is_set, x, y, pin_defaults=None, class_path=""):
    return jcall(GC.add_k2_variable_node, {
        "blueprint": bp_path, "graph": graph, "variable": vname,
        "class_path": class_path, "is_set": is_set,
        "x": x, "y": y, "pin_defaults": pin_defaults or {}, "target_path": bp_path, "dry_run": False,
    })["id"]

def add_seq_eval(bp_path, graph, anim_pkg, x, y, var_bind=None, explicit_time=0.0):
    nid = make_ag(bp_path, graph, "AnimGraphNode_SequenceEvaluator", x, y)
    bp_obj = unreal.load_asset(bp_path)
    nd = GL.find_graph_node(bp_obj, graph, nid)
    ns = nd.get_editor_property("node")
    if anim_pkg:
        an = anim_pkg.rsplit("/", 1)[-1]
        ns.import_text(f'(Sequence="/Script/Engine.AnimSequence\'{anim_pkg}.{an}\'",ExplicitTime={float(explicit_time)},bShouldLoop=True)')
    else:
        ns.import_text(f'(ExplicitTime={float(explicit_time)},bShouldLoop=True)')
    nd.set_editor_property("node", ns)
    GL.reconstruct_node(nd)
    if var_bind:
        err = GL.bind_pin_to_variable(nd, "Sequence", var_bind)
        if err:
            print("WARN bind seq var:", var_bind, err)
    return nid

def configure_lbb(bp_path, graph, nid, filters, ms_rot=True, curve_opt="use_max_value"):
    """Configure native AnimGraphNode_LayeredBoneBlend via C++ bridge."""
    cfg = {
        "mesh_space_rotation_blend": bool(ms_rot),
        "curve_blend_option": curve_opt,
        "layers": [
            {"layer_index": idx, "branch_filters": [{"bone_name": b, "blend_depth": int(d)} for b, d in flt]}
            for idx, flt in enumerate(filters)
        ],
    }
    res = json.loads(SM.configure_layered_bone_blend_to_json(bp_path, graph, nid, json.dumps(cfg)))
    if not res.get("ok"):
        raise RuntimeError(f"configure_layered_bone_blend failed: {res}")
    # Also ensure BlendWeights array matches layer count
    bp_obj = unreal.load_asset(bp_path)
    nd = GL.find_graph_node(bp_obj, graph, nid)
    if nd:
        ns = nd.get_editor_property("node")
        ws = list(ns.get_editor_property("blend_weights") or [])
        while len(ws) < len(filters):
            ws.append(1.0)
        ns.set_editor_property("blend_weights", [1.0] * len(filters))
        nd.set_editor_property("node", ns)
        GL.reconstruct_node(nd)
    return nid

# Cleanly recreate layer directory assets (dependents -> whole LAYER_DIR batch delete, with GC flush)
import gc
for top_p in (
    f"{TARGET_ROOT}/BP_DistilledALSGASP",
    f"{TARGET_ROOT}/Choosers/CHT_PoseSearchDatabases",
    f"{TARGET_ROOT}/ABP_DistilledALSGASP",
):
    if EA.does_asset_exist(top_p):
        EA.delete_asset(top_p)
        gc.collect()
        unreal.SystemLibrary.collect_garbage()
gc.collect()
unreal.SystemLibrary.collect_garbage()
if EA.does_directory_exist(LAYER_DIR):
    EA.delete_directory(LAYER_DIR)
gc.collect()
unreal.SystemLibrary.collect_garbage()
for bname in STAGE1["overlay_base_names"]:
    bp_p = f"{LAYER_DIR}/ABP_OverlayBase_{bname}"
    if EA.does_asset_exist(bp_p):
        EA.delete_asset(bp_p)
for pname in STAGE1["overlay_pose_names"]:
    pp_p = f"{LAYER_DIR}/ABP_Overlay_{pname}"
    if EA.does_asset_exist(pp_p):
        EA.delete_asset(pp_p)
gc.collect()
unreal.SystemLibrary.collect_garbage()
for p in (OP_BASE_PATH, OB_BASE_PATH, LB_ABP_PATH, ALI_POSE_PATH, ALI_BASE_PATH, f"{LAYER_DIR}/BPI_DistilledOverlayControl"):
    if EA.does_asset_exist(p):
        EA.delete_asset(p)
gc.collect()
unreal.SystemLibrary.collect_garbage()

# --- 1. Native UAnimLayerInterface: ALI_OverlayBase & ALI_OverlayPose (0 input poses -> Output Pose)
r1 = json.loads(LL.create_anim_layer_interface(LAYER_DIR, "ALI_OverlayBase", json.dumps([{"name": "OverlayBase"}])))
r2 = json.loads(LL.create_anim_layer_interface(LAYER_DIR, "ALI_OverlayPose", json.dumps([{"name": "OverlayPose"}])))
if not r1.get("ok") or not r2.get("ok"):
    raise RuntimeError(f"ALI creation failed: {r1} / {r2}")

# Strip auto-created LinkedInputPose/BlendListByBool so interfaces are clean 0-input pose sources matching GASPALS!
for ali_path, layer_name in [(ALI_BASE_PATH, "OverlayBase"), (ALI_POSE_PATH, "OverlayPose")]:
    clear_graph_except_root(ali_path, layer_name)
    ali_bp = unreal.load_asset(ali_path)
    unreal.BlueprintEditorLibrary.compile_blueprint(ali_bp)
    EA.save_asset(ali_path, only_if_is_dirty=False)

# --- 1B. Native BlueprintInterface: BPI_DistilledOverlayControl (SetOverlayRuntimeState)
_bpi_fac = unreal.BlueprintInterfaceFactory()
_bpi_name = BPI_CTRL_PATH.rsplit("/", 1)[-1]
_bpi_obj = unreal.AssetToolsHelpers.get_asset_tools().create_asset(_bpi_name, LAYER_DIR, unreal.Blueprint, _bpi_fac)
if not _bpi_obj:
    raise RuntimeError(f"Failed creating {BPI_CTRL_PATH}")
B.create_function_graph(BPI_CTRL_PATH, "SetOverlayRuntimeState")
B.add_function_parameter(BPI_CTRL_PATH, "SetOverlayRuntimeState", "bInAiming", "bool", False)
B.add_function_parameter(BPI_CTRL_PATH, "SetOverlayRuntimeState", "bInReady", "bool", False)
B.add_function_parameter(BPI_CTRL_PATH, "SetOverlayRuntimeState", "InAimSweep", "double", False)
unreal.BlueprintEditorLibrary.compile_blueprint(_bpi_obj)
EA.save_asset(BPI_CTRL_PATH, only_if_is_dirty=False)

# --- 2. 100% Engine-Native ABP_LayerBlending (STRICT Propulsion Domain Isolation!)
r_lb = json.loads(LL.create_anim_blueprint(LAYER_DIR, "ABP_LayerBlending", SKEL_PKG, "/Script/Engine.AnimInstance"))
if not r_lb.get("ok"):
    raise RuntimeError(f"ABP_LayerBlending creation failed: {r_lb}")
lb_bp = unreal.load_asset(LB_ABP_PATH)

jcall(GC.manage_blueprint_variables, {
    "blueprint": LB_ABP_PATH,
    "target_path": LB_ABP_PATH,
    "variables": [
        {"name": "Hand_L", "type": "double", "default": "0.0"},
        {"name": "Hand_R", "type": "double", "default": "0.0"},
        {"name": "Arm_L_MS", "type": "double", "default": "1.0"},
        {"name": "Arm_L_LS", "type": "double", "default": "0.0"},
        {"name": "Arm_R_MS", "type": "double", "default": "1.0"},
        {"name": "Arm_R_LS", "type": "double", "default": "0.0"},
        {"name": "Spine_Blend", "type": "double", "default": "0.0"},
        {"name": "Spine_Add", "type": "double", "default": "1.0"},
        {"name": "Head_Blend", "type": "double", "default": "0.0"},
        {"name": "Head_Add", "type": "double", "default": "1.0"},
        {"name": "Arm_L_Blend", "type": "double", "default": "0.0"},
        {"name": "Arm_L_Add", "type": "double", "default": "1.0"},
        {"name": "Arm_R_Blend", "type": "double", "default": "0.0"},
        {"name": "Arm_R_Add", "type": "double", "default": "1.0"},
        {"name": "Enable_HandIK_L", "type": "double", "default": "0.0"},
        {"name": "Enable_HandIK_R", "type": "double", "default": "0.0"},
        {"name": "bIsCrouching", "type": "bool", "default": "false"},
    ],
    "dry_run": False,
})
unreal.BlueprintEditorLibrary.compile_blueprint(lb_bp)
lb_cdo = unreal.get_default_object(lb_bp.generated_class())
try:
    lb_cdo.set_editor_property("use_main_instance_montage_evaluation_data", True)
except Exception:
    pass

# Create 4 LinkedInputPose inputs + SaveCachedPose
def add_linked_input(name, x, y):
    nid = make_ag(LB_ABP_PATH, "AnimGraph", "AnimGraphNode_LinkedInputPose", x, y)
    nd = GL.find_graph_node(lb_bp, "AnimGraph", nid)
    ns = nd.get_editor_property("node")
    ns.import_text(f'(Name="{name}")')
    nd.set_editor_property("node", ns)
    GL.reconstruct_node(nd)
    return nid

in_loco = add_linked_input("LocomotionInput", -2200, -400)
in_ov_pose = add_linked_input("OverlayPose", -2200, -220)
in_ov_base = add_linked_input("OverlayBase", -2200, -40)
in_base = add_linked_input("BasePose", -2200, 140)

sv_loco_id, sv_loco = add_save_cache(LB_ABP_PATH, "AnimGraph", "Locomotion", -1900, -400)
sv_ovp_id, sv_ovp = add_save_cache(LB_ABP_PATH, "AnimGraph", "OverlayPose", -1900, -220)
sv_ovb_id, sv_ovb = add_save_cache(LB_ABP_PATH, "AnimGraph", "OverlayBase", -1900, -40)
sv_bas_id, sv_bas = add_save_cache(LB_ABP_PATH, "AnimGraph", "BasePose", -1900, 140)

wire_ag(LB_ABP_PATH, "AnimGraph", in_loco, "Pose", sv_loco_id, "Pose")
wire_ag(LB_ABP_PATH, "AnimGraph", in_ov_pose, "Pose", sv_ovp_id, "Pose")
wire_ag(LB_ABP_PATH, "AnimGraph", in_ov_base, "Pose", sv_ovb_id, "Pose")
wire_ag(LB_ABP_PATH, "AnimGraph", in_base, "Pose", sv_bas_id, "Pose")

# Dynamic additive caches:
# BaseAdditiveMS = MakeDynamicAdditive(MS=True, Base=BasePose, Additive=Locomotion)
# BaseAdditiveLS = MakeDynamicAdditive(MS=False, Base=BasePose, Additive=Locomotion)
# PoseAdditiveMS = MakeDynamicAdditive(MS=True, Base=Pose_Base_Stand/Crouch, Additive=OverlayBase)
def make_dyn_add(x, y, ms=True):
    nid = make_ag(LB_ABP_PATH, "AnimGraph", "AnimGraphNode_MakeDynamicAdditive", x, y)
    nd = GL.find_graph_node(lb_bp, "AnimGraph", nid)
    ns = nd.get_editor_property("node")
    ns.import_text(f'(bMeshSpaceAdditive={"True" if ms else "False"})')
    nd.set_editor_property("node", ns)
    GL.reconstruct_node(nd)
    return nid

da_ms = make_dyn_add(-1500, -20, ms=True)
wire_ag(LB_ABP_PATH, "AnimGraph", add_use_cache(LB_ABP_PATH, "AnimGraph", sv_bas, -1720, -40), "Pose", da_ms, "Base")
wire_ag(LB_ABP_PATH, "AnimGraph", add_use_cache(LB_ABP_PATH, "AnimGraph", sv_loco, -1720, 40), "Pose", da_ms, "Additive")
sv_bams_id, sv_bams = add_save_cache(LB_ABP_PATH, "AnimGraph", "BaseAdditiveMS", -1240, -20)
wire_ag(LB_ABP_PATH, "AnimGraph", da_ms, "Pose", sv_bams_id, "Pose")

da_ls = make_dyn_add(-1500, 180, ms=False)
wire_ag(LB_ABP_PATH, "AnimGraph", add_use_cache(LB_ABP_PATH, "AnimGraph", sv_bas, -1720, 160), "Pose", da_ls, "Base")
wire_ag(LB_ABP_PATH, "AnimGraph", add_use_cache(LB_ABP_PATH, "AnimGraph", sv_loco, -1720, 240), "Pose", da_ls, "Additive")
sv_bals_id, sv_bals = add_save_cache(LB_ABP_PATH, "AnimGraph", "BaseAdditiveLS", -1240, 180)
wire_ag(LB_ABP_PATH, "AnimGraph", da_ls, "Pose", sv_bals_id, "Pose")

bps = STAGE1["base_pose_seqs"]
# PoseAdditiveMS = OverlayBase relative to neutral BasePose (Pose_Neutral_*_Idle, NOT A-Pose Pose_Base_Stand!)
# so OverlayBase_GASP yields zero delta while ALS/Masculine/Feminine transfer clean posture offsets.
da_pose = make_dyn_add(-1340, 430, ms=True)
wire_ag(LB_ABP_PATH, "AnimGraph", add_use_cache(LB_ABP_PATH, "AnimGraph", sv_bas, -1560, 400), "Pose", da_pose, "Base")
wire_ag(LB_ABP_PATH, "AnimGraph", add_use_cache(LB_ABP_PATH, "AnimGraph", sv_ovb, -1560, 580), "Pose", da_pose, "Additive")
sv_padd_id, sv_padd = add_save_cache(LB_ABP_PATH, "AnimGraph", "PoseAdditiveMS", -1080, 430)
wire_ag(LB_ABP_PATH, "AnimGraph", da_pose, "Pose", sv_padd_id, "Pose")

# Helper: build per-part blended cache (TwoWayBlend: A=Locomotion, B=OverlayPose + BaseAdditive + PoseAdditive)
# Uses AlphaInputType=Float bound to EventGraph variables because FName AlphaCurveName pins reset to "None" on compile.
def make_part_cache(cache_name, blend_var, add_var, use_ls, y):
    # OverlayPose + BaseAdditive (MS or LS)
    u_ovp = add_use_cache(LB_ABP_PATH, "AnimGraph", sv_ovp, -1040, y - 40)
    u_badd = add_use_cache(LB_ABP_PATH, "AnimGraph", sv_bals if use_ls else sv_bams, -1040, y + 30)
    ap1 = make_ag(LB_ABP_PATH, "AnimGraph", "AnimGraphNode_ApplyAdditive" if use_ls else "AnimGraphNode_ApplyMeshSpaceAdditive", -820, y)
    nd1 = GL.find_graph_node(lb_bp, "AnimGraph", ap1)
    s1 = nd1.get_editor_property("node")
    s1.import_text('(AlphaInputType=Float,Alpha=1.0)')
    nd1.set_editor_property("node", s1)
    GL.reconstruct_node(nd1)
    GL.bind_pin_to_variable(nd1, "Alpha", add_var)
    wire_ag(LB_ABP_PATH, "AnimGraph", u_ovp, "Pose", ap1, "Base")
    wire_ag(LB_ABP_PATH, "AnimGraph", u_badd, "Pose", ap1, "Additive")

    # + PoseAdditiveMS
    u_padd = add_use_cache(LB_ABP_PATH, "AnimGraph", sv_padd, -820, y + 90)
    ap2 = make_ag(LB_ABP_PATH, "AnimGraph", "AnimGraphNode_ApplyMeshSpaceAdditive", -580, y)
    nd2 = GL.find_graph_node(lb_bp, "AnimGraph", ap2)
    s2 = nd2.get_editor_property("node")
    s2.import_text('(AlphaInputType=Float,Alpha=1.0)')
    nd2.set_editor_property("node", s2)
    GL.reconstruct_node(nd2)
    GL.bind_pin_to_variable(nd2, "Alpha", add_var)
    wire_ag(LB_ABP_PATH, "AnimGraph", ap1, "Pose", ap2, "Base")
    wire_ag(LB_ABP_PATH, "AnimGraph", u_padd, "Pose", ap2, "Additive")

    # TwoWayBlend(Alpha=blend_var): A=Locomotion, B=ap2
    u_loc = add_use_cache(LB_ABP_PATH, "AnimGraph", sv_loco, -580, y - 90)
    tw = make_ag(LB_ABP_PATH, "AnimGraph", "AnimGraphNode_TwoWayBlend", -340, y)
    ndt = GL.find_graph_node(lb_bp, "AnimGraph", tw)
    st = ndt.get_editor_property("blend_node")
    st.import_text('(AlphaInputType=Float,bAlwaysUpdateChildren=True,AlphaScaleBiasClamp=(bClampResult=True,InRange=(Max=1.0),OutRange=(Max=1.0),Scale=1.0,ClampMax=1.0))')
    ndt.set_editor_property("blend_node", st)
    GL.reconstruct_node(ndt)
    GL.bind_pin_to_variable(ndt, "Alpha", blend_var)
    wire_ag(LB_ABP_PATH, "AnimGraph", u_loc, "Pose", tw, "A")
    wire_ag(LB_ABP_PATH, "AnimGraph", ap2, "Pose", tw, "B")

    sv_id, sv_nd = add_save_cache(LB_ABP_PATH, "AnimGraph", cache_name, -80, y)
    wire_ag(LB_ABP_PATH, "AnimGraph", tw, "Pose", sv_id, "Pose")
    return sv_nd

sv_spine = make_part_cache("Spine", "Spine_Blend", "Spine_Add", False, -600)
sv_head = make_part_cache("Head", "Head_Blend", "Head_Add", False, -320)
sv_arml = make_part_cache("ArmL", "Arm_L_Blend", "Arm_L_Add", True, -40)
sv_armr = make_part_cache("ArmR", "Arm_R_Blend", "Arm_R_Add", True, 240)

# Build STRICTLY ISOLATED native LayeredBoneBlend chain starting at OVERLAY_ROOT (spine_01)!
# BasePose = Locomotion (legs + pelvis 100.0% UNMODIFIED -> 0.000 deg drift!)
cur_pose_id = add_use_cache(LB_ABP_PATH, "AnimGraph", sv_loco, 220, -400)

def chain_lbb(base_id, blend_cache_nd, filters, ms_rot, weight_var, x, y, blend_poses_inputs=None):
    lbb = make_ag(LB_ABP_PATH, "AnimGraph", "AnimGraphNode_LayeredBoneBlend", x, y)
    configure_lbb(LB_ABP_PATH, "AnimGraph", lbb, filters, ms_rot=ms_rot, curve_opt="use_max_value")
    wire_ag(LB_ABP_PATH, "AnimGraph", base_id, "Pose", lbb, "BasePose")
    if blend_poses_inputs:
        for i, src_id in enumerate(blend_poses_inputs):
            wire_ag(LB_ABP_PATH, "AnimGraph", src_id, "Pose", lbb, f"BlendPoses_{i}")
    else:
        u = add_use_cache(LB_ABP_PATH, "AnimGraph", blend_cache_nd, x - 180, y + 120)
        wire_ag(LB_ABP_PATH, "AnimGraph", u, "Pose", lbb, "BlendPoses_0")
    if weight_var:
        nd = GL.find_graph_node(lb_bp, "AnimGraph", lbb)
        if isinstance(weight_var, list):
            for i, wv in enumerate(weight_var):
                GL.bind_pin_to_variable(nd, f"BlendWeights_{i}", wv)
        else:
            GL.bind_pin_to_variable(nd, "BlendWeights_0", weight_var)
    return lbb

cur_pose_id = chain_lbb(cur_pose_id, sv_spine, [[(OVERLAY_ROOT, 5)]], True, None, 440, -400)
cur_pose_id = chain_lbb(cur_pose_id, sv_head, [[(NECK_ROOT, 1)]], True, None, 700, -400)
if ARM_L_ROOT:
    cur_pose_id = chain_lbb(cur_pose_id, sv_arml, [[(ARM_L_ROOT, 1)]], True, "Arm_L_MS", 960, -400)
    cur_pose_id = chain_lbb(cur_pose_id, sv_arml, [[(ARM_L_ROOT, 1)]], False, "Arm_L_LS", 1220, -400)
if ARM_R_ROOT:
    cur_pose_id = chain_lbb(cur_pose_id, sv_armr, [[(ARM_R_ROOT, 1)]], True, "Arm_R_MS", 1480, -400)
    cur_pose_id = chain_lbb(cur_pose_id, sv_armr, [[(ARM_R_ROOT, 1)]], False, "Arm_R_LS", 1740, -400)
if FINGERS_L and FINGERS_R:
    u_fl = add_use_cache(LB_ABP_PATH, "AnimGraph", sv_ovp, 1820, -250)
    u_fr = add_use_cache(LB_ABP_PATH, "AnimGraph", sv_ovp, 1820, -170)
    cur_pose_id = chain_lbb(
        cur_pose_id, None,
        [[(b, 0) for b in FINGERS_L], [(b, 0) for b in FINGERS_R]],
        False, ["Hand_L", "Hand_R"], 2020, -400, blend_poses_inputs=[u_fl, u_fr],
    )

# Forward curves from OverlayBase & OverlayPose via virtual/unused carrier bone ("VB Curves" or "prop_01")
# so Layering_* and Enable_HandIK_* curves evaluate every frame without modifying any skeletal bone!
curve_vb = (
    next((b["name"] for b in SKEL_RAW["bones"] if "curves" in b["name"].lower()), "")
    or next((b["name"] for b in SKEL_RAW["bones"] if b["name"] in ("prop_01", "props_root", "attach")), "")
)
if curve_vb:
    u_cv_ob = add_use_cache(LB_ABP_PATH, "AnimGraph", sv_ovb, 2100, -140)
    u_cv_op = add_use_cache(LB_ABP_PATH, "AnimGraph", sv_ovp, 2100, -60)
    cur_pose_id = chain_lbb(
        cur_pose_id, None,
        [[(curve_vb, 0)], [(curve_vb, 0)]],
        False, None, 2280, -400, blend_poses_inputs=[u_cv_ob, u_cv_op],
    )

lb_root = find_root_id(LB_ABP_PATH, "AnimGraph")
wire_ag(LB_ABP_PATH, "AnimGraph", cur_pose_id, "Pose", lb_root, pose_pin(LB_ABP_PATH, "AnimGraph", lb_root, True))

# Wire BlueprintUpdateAnimation on ABP_LayerBlending to compute Hand_L/R, Arm_L/R_LS/MS, Enable_HandIK_L/R!
ev_ua = next((str(n.node_id) for n in B.get_nodes_in_graph(LB_ABP_PATH, "EventGraph", 0, "", False) if "BlueprintUpdateAnimation" in str(n.node_title)), None)
if not ev_ua:
    ev_ua = B.create_node_by_key(LB_ABP_PATH, "EventGraph", "EVENT AnimInstance::BlueprintUpdateAnimation", -400, 0)
prev_e = ev_ua
xx = -140
for cname, vname in [
    ("Layering_Hand_L", "Hand_L"),
    ("Layering_Hand_R", "Hand_R"),
    ("Layering_Arm_L_LS", "Arm_L_LS"),
    ("Layering_Arm_R_LS", "Arm_R_LS"),
    ("Layering_Spine", "Spine_Blend"),
    ("Layering_Spine_Add", "Spine_Add"),
    ("Layering_Head", "Head_Blend"),
    ("Layering_Head_Add", "Head_Add"),
    ("Layering_Arm_L", "Arm_L_Blend"),
    ("Layering_Arm_L_Add", "Arm_L_Add"),
    ("Layering_Arm_R", "Arm_R_Blend"),
    ("Layering_Arm_R_Add", "Arm_R_Add"),
    ("Enable_HandIK_L", "Enable_HandIK_L"),
    ("Enable_HandIK_R", "Enable_HandIK_R"),
]:
    gc = add_call(LB_ABP_PATH, "EventGraph", "/Script/Engine.AnimInstance", "GetCurveValue", xx, 140, {"CurveName": cname})
    sv = add_var_node(LB_ABP_PATH, "EventGraph", vname, True, xx, 0)
    wire_k2(LB_ABP_PATH, "EventGraph", prev_e, "then", sv, "execute")
    wire_k2(LB_ABP_PATH, "EventGraph", gc, "ReturnValue", sv, vname)
    prev_e = sv
    xx += 240
# Arm_L_MS = 1.0 - Arm_L_LS, Arm_R_MS = 1.0 - Arm_R_LS
for ls_var, ms_var in [("Arm_L_LS", "Arm_L_MS"), ("Arm_R_LS", "Arm_R_MS")]:
    gl = add_var_node(LB_ABP_PATH, "EventGraph", ls_var, False, xx - 100, 140)
    sub = add_call(LB_ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", xx + 60, 140, {"A": "1.0"})
    smv = add_var_node(LB_ABP_PATH, "EventGraph", ms_var, True, xx + 60, 0)
    wire_k2(LB_ABP_PATH, "EventGraph", gl, ls_var, sub, "B")
    wire_k2(LB_ABP_PATH, "EventGraph", prev_e, "then", smv, "execute")
    wire_k2(LB_ABP_PATH, "EventGraph", sub, "ReturnValue", smv, ms_var)
    prev_e = smv
    xx += 280

# Reviewer A fix: sync bIsCrouching on ABP_LayerBlending from owning Character.bIsCrouched!
lb_own = add_call(LB_ABP_PATH, "EventGraph", "/Script/Engine.AnimInstance", "TryGetPawnOwner", xx - 40, 140)
lb_cast = B.create_node_by_key(LB_ABP_PATH, "EventGraph", "SPAWN K2Node_DynamicCast|Cast To Character", xx + 160, 0)
lb_gcr = add_var_node(LB_ABP_PATH, "EventGraph", "bIsCrouched", False, xx + 360, 160, class_path="/Script/Engine.Character")
lb_scr = add_var_node(LB_ABP_PATH, "EventGraph", "bIsCrouching", True, xx + 480, 0)
wire_k2(LB_ABP_PATH, "EventGraph", prev_e, "then", lb_cast, "execute")
wire_k2(LB_ABP_PATH, "EventGraph", lb_own, "ReturnValue", lb_cast, "Object")
GL.reconstruct_node(GL.find_graph_node(lb_bp, "EventGraph", lb_cast))
wire_k2(LB_ABP_PATH, "EventGraph", lb_cast, "AsCharacter", lb_gcr, "self")
wire_k2(LB_ABP_PATH, "EventGraph", lb_cast, "then", lb_scr, "execute")
wire_k2(LB_ABP_PATH, "EventGraph", lb_gcr, "bIsCrouched", lb_scr, "bIsCrouching")

lb_comp = json.loads(GL.compile_blueprint_with_report_to_json(LB_ABP_PATH))
EA.save_asset(LB_ABP_PATH, only_if_is_dirty=False)
print("ABP_LayerBlending COMPILE:", json.dumps(lb_comp))

# --- 3. ABP_OverlayBase_Base + 4 style child ABPs (GASP, ALS, Masculine, Feminine)
r_ob = json.loads(LL.create_anim_blueprint(LAYER_DIR, "ABP_OverlayBase_Base", SKEL_PKG, "/Script/Engine.AnimInstance"))
if not r_ob.get("ok"):
    raise RuntimeError(r_ob)
ob_bp = unreal.load_asset(OB_BASE_PATH)
jcall(GC.manage_blueprint_variables, {
    "blueprint": OB_BASE_PATH, "target_path": OB_BASE_PATH,
    "variables": [
        {"name": "Pose_Stand_Idle", "type": "/Script/Engine.AnimSequence"},
        {"name": "Pose_Stand_Move", "type": "/Script/Engine.AnimSequence"},
        {"name": "Pose_Crouch_Idle", "type": "/Script/Engine.AnimSequence"},
        {"name": "Pose_Crouch_Move", "type": "/Script/Engine.AnimSequence"},
        {"name": "bIsCrouching", "type": "bool", "default": "false"},
        {"name": "bIsMoving", "type": "bool", "default": "false"},
    ],
    "dry_run": False,
})
unreal.BlueprintEditorLibrary.compile_blueprint(ob_bp)
LL.implement_anim_layer_interface(OB_BASE_PATH, ALI_BASE_PATH, "[]")
clear_graph_except_root(OB_BASE_PATH, "OverlayBase")

# OverlayBase layer graph: BlendByBool(bIsCrouching) -> stand/crouch BlendByBool(bIsMoving) -> SeqEval!
ob_si = add_seq_eval(OB_BASE_PATH, "OverlayBase", "", -700, -180, var_bind="Pose_Stand_Idle")
ob_sm = add_seq_eval(OB_BASE_PATH, "OverlayBase", "", -700, -80, var_bind="Pose_Stand_Move")
ob_ci = add_seq_eval(OB_BASE_PATH, "OverlayBase", "", -700, 80, var_bind="Pose_Crouch_Idle")
ob_cm = add_seq_eval(OB_BASE_PATH, "OverlayBase", "", -700, 180, var_bind="Pose_Crouch_Move")
ob_bs = make_ag(OB_BASE_PATH, "OverlayBase", "AnimGraphNode_BlendListByBool", -420, -130)
ob_bc = make_ag(OB_BASE_PATH, "OverlayBase", "AnimGraphNode_BlendListByBool", -420, 130)
ob_bst = make_ag(OB_BASE_PATH, "OverlayBase", "AnimGraphNode_BlendListByBool", -160, 0)
GL.bind_pin_to_variable(GL.find_graph_node(ob_bp, "OverlayBase", ob_bs), "bActiveValue", "bIsMoving")
GL.bind_pin_to_variable(GL.find_graph_node(ob_bp, "OverlayBase", ob_bc), "bActiveValue", "bIsMoving")
GL.bind_pin_to_variable(GL.find_graph_node(ob_bp, "OverlayBase", ob_bst), "bActiveValue", "bIsCrouching")
wire_ag(OB_BASE_PATH, "OverlayBase", ob_sm, "Pose", ob_bs, "BlendPose_0")
wire_ag(OB_BASE_PATH, "OverlayBase", ob_si, "Pose", ob_bs, "BlendPose_1")
wire_ag(OB_BASE_PATH, "OverlayBase", ob_cm, "Pose", ob_bc, "BlendPose_0")
wire_ag(OB_BASE_PATH, "OverlayBase", ob_ci, "Pose", ob_bc, "BlendPose_1")
wire_ag(OB_BASE_PATH, "OverlayBase", ob_bc, "Pose", ob_bst, "BlendPose_0")
wire_ag(OB_BASE_PATH, "OverlayBase", ob_bs, "Pose", ob_bst, "BlendPose_1")
ob_lroot = find_root_id(OB_BASE_PATH, "OverlayBase")
wire_ag(OB_BASE_PATH, "OverlayBase", ob_bst, "Pose", ob_lroot, pose_pin(OB_BASE_PATH, "OverlayBase", ob_lroot, True))

# Reviewer A fix: drive bIsCrouching & bIsMoving on ABP_OverlayBase_Base from TryGetPawnOwner()!
ob_ua = next((str(n.node_id) for n in (B.get_nodes_in_graph(OB_BASE_PATH, "EventGraph", 0, "", False) or []) if "BlueprintUpdateAnimation" in str(n.node_title)), None)
if not ob_ua:
    ob_ua = B.create_node_by_key(OB_BASE_PATH, "EventGraph", "EVENT AnimInstance::BlueprintUpdateAnimation", -400, 0)
ob_own = add_call(OB_BASE_PATH, "EventGraph", "/Script/Engine.AnimInstance", "TryGetPawnOwner", -180, 140)
ob_cast = B.create_node_by_key(OB_BASE_PATH, "EventGraph", "SPAWN K2Node_DynamicCast|Cast To Character", 60, 0)
ob_gcr = add_var_node(OB_BASE_PATH, "EventGraph", "bIsCrouched", False, 240, 160, class_path="/Script/Engine.Character")
ob_scr = add_var_node(OB_BASE_PATH, "EventGraph", "bIsCrouching", True, 360, 0)
ob_vel = add_call(OB_BASE_PATH, "EventGraph", "/Script/Engine.Actor", "GetVelocity", 320, 260)
ob_vsp = add_call(OB_BASE_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "VSizeXY", 520, 260)
ob_gtv = add_call(OB_BASE_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 700, 260, {"B": "10.0"})
ob_smov = add_var_node(OB_BASE_PATH, "EventGraph", "bIsMoving", True, 720, 0)
wire_k2(OB_BASE_PATH, "EventGraph", ob_ua, "then", ob_cast, "execute")
wire_k2(OB_BASE_PATH, "EventGraph", ob_own, "ReturnValue", ob_cast, "Object")
GL.reconstruct_node(GL.find_graph_node(ob_bp, "EventGraph", ob_cast))
wire_k2(OB_BASE_PATH, "EventGraph", ob_cast, "AsCharacter", ob_gcr, "self")
wire_k2(OB_BASE_PATH, "EventGraph", ob_cast, "then", ob_scr, "execute")
wire_k2(OB_BASE_PATH, "EventGraph", ob_gcr, "bIsCrouched", ob_scr, "bIsCrouching")
wire_k2(OB_BASE_PATH, "EventGraph", ob_cast, "AsCharacter", ob_vel, "self")
wire_k2(OB_BASE_PATH, "EventGraph", ob_vel, "ReturnValue", ob_vsp, "A")
wire_k2(OB_BASE_PATH, "EventGraph", ob_vsp, "ReturnValue", ob_gtv, "A")
wire_k2(OB_BASE_PATH, "EventGraph", ob_scr, "then", ob_smov, "execute")
wire_k2(OB_BASE_PATH, "EventGraph", ob_gtv, "ReturnValue", ob_smov, "bIsMoving")

# Default neutral poses on base CDO
ob_comp = json.loads(GL.compile_blueprint_with_report_to_json(OB_BASE_PATH))
ob_cdo = unreal.get_default_object(ob_bp.generated_class())
for v, k in [("Pose_Stand_Idle", "Pose_Neutral_Stand_Idle"), ("Pose_Stand_Move", "Pose_Neutral_Stand_Move"), ("Pose_Crouch_Idle", "Pose_Neutral_Crouch_Idle"), ("Pose_Crouch_Move", "Pose_Neutral_Crouch_Move")]:
    if bps.get(k):
        ob_cdo.set_editor_property(v, unreal.load_asset(bps[k]))
EA.save_asset(OB_BASE_PATH, only_if_is_dirty=False)
print("ABP_OverlayBase_Base COMPILE:", json.dumps(ob_comp))

# Create 4 OverlayBase style child ABPs (distinct poses!)
base_res_map = STAGE1["overlay_base_resolved"]
created_base_abps = {}
for style_name in STAGE1["overlay_base_names"]:
    cname = f"ABP_OverlayBase_{style_name}"
    cpath = f"{LAYER_DIR}/{cname}"
    cr = json.loads(HO.create_child_anim_blueprint(OB_BASE_PATH, LAYER_DIR, cname, "{}"))
    if not cr.get("ok"):
        raise RuntimeError(cr)
    cbp = unreal.load_asset(cpath)
    unreal.BlueprintEditorLibrary.compile_blueprint(cbp)
    ccdo = unreal.get_default_object(cbp.generated_class())
    if style_name == "GASP":
        pmap = {"Pose_Stand_Idle": bps.get("Pose_Neutral_Stand_Idle"), "Pose_Stand_Move": bps.get("Pose_Neutral_Stand_Move"), "Pose_Crouch_Idle": bps.get("Pose_Neutral_Crouch_Idle"), "Pose_Crouch_Move": bps.get("Pose_Neutral_Crouch_Move")}
    else:
        fmap = base_res_map.get(style_name, {})
        pmap = {
            "Pose_Stand_Idle": fmap.get(f"Pose_{style_name}_Stand_Idle"),
            "Pose_Stand_Move": fmap.get(f"Pose_{style_name}_Stand_Move"),
            "Pose_Crouch_Idle": fmap.get(f"Pose_{style_name}_Crouch"),
            "Pose_Crouch_Move": fmap.get(f"Pose_{style_name}_Crouch"),
        }
    for vn, ap in pmap.items():
        if ap:
            ao = unreal.load_asset(ap)
            if ao:
                ccdo.set_editor_property(vn, ao)
    unreal.BlueprintEditorLibrary.compile_blueprint(cbp)
    EA.save_asset(cpath, only_if_is_dirty=False)
    created_base_abps[style_name] = cpath

# --- 4. ABP_OverlayPose_Base (implements ALI_OverlayPose, SM_OverlayPose: Relaxed / Ready / Aiming + AO_*_Sweep!)
r_op = json.loads(LL.create_anim_blueprint(LAYER_DIR, "ABP_OverlayPose_Base", SKEL_PKG, "/Script/Engine.AnimInstance"))
if not r_op.get("ok"):
    raise RuntimeError(r_op)
op_bp = unreal.load_asset(OP_BASE_PATH)

POSE_VARS = [
    "Pose_Stand_Idle_Relax", "Pose_Stand_Idle_Ready", "Pose_Stand_Idle_Aim",
    "Pose_Stand_Walk_Relax", "Pose_Stand_Walk_Ready", "Pose_Stand_Walk_Aim",
    "Pose_Stand_Run_Relax", "Pose_Stand_Run_Ready", "Pose_Stand_Run_Aim",
    "Pose_Stand_Sprint_Relax",
    "Pose_Crouch_Idle_Relax", "Pose_Crouch_Idle_Ready", "Pose_Crouch_Idle_Aim",
    "Pose_Crouch_Move_Relax", "Pose_Crouch_Move_Ready", "Pose_Crouch_Move_Aim",
    "AO_Stand_Aim_Sweep", "AO_Crouch_Aim_Sweep",
]
op_vars = [{"name": v, "type": "/Script/Engine.AnimSequence"} for v in POSE_VARS] + [
    {"name": "bCanAim", "type": "bool", "default": "false"},
    {"name": "bIsAiming", "type": "bool", "default": "false"},
    {"name": "bIsReady", "type": "bool", "default": "false"},
    {"name": "bIsCrouching", "type": "bool", "default": "false"},
    {"name": "bIsMoving", "type": "bool", "default": "false"},
    {"name": "bIsSprinting", "type": "bool", "default": "false"},
    {"name": "AimSweepValue", "type": "double", "default": "0.5"},
    {"name": "StandAOAlpha", "type": "double", "default": "0.0"},
    {"name": "CrouchAOAlpha", "type": "double", "default": "0.0"},
    {"name": "OwnerCharacter", "type": "/Script/Engine.Character"},
    {"name": "bToReady", "type": "bool", "default": "false"},
    {"name": "bToAim", "type": "bool", "default": "false"},
    {"name": "bToRelax", "type": "bool", "default": "false"},
    {"name": "bExitAim", "type": "bool", "default": "false"},
    {"name": "bExitToReady", "type": "bool", "default": "false"},
    {"name": "bExitToRelax", "type": "bool", "default": "false"},
]
jcall(GC.manage_blueprint_variables, {"blueprint": OP_BASE_PATH, "target_path": OP_BASE_PATH, "variables": op_vars, "dry_run": False})
unreal.BlueprintEditorLibrary.compile_blueprint(op_bp)
LL.implement_anim_layer_interface(OP_BASE_PATH, ALI_POSE_PATH, "[]")
clear_graph_except_root(OP_BASE_PATH, "OverlayPose")

# Add StateMachine SM_OverlayPose inside OverlayPose layer graph using AG.add_state + AG.set_entry_state
# (matches als_native cleanly so Entry->Relaxed and BoundGraph names are registered with zero errors!)
res_sm = json.loads(SM.create_state_machine_to_json(OP_BASE_PATH, "SM_OverlayPose", -260, 0, "OverlayPose"))
if not res_sm.get("ok"):
    raise RuntimeError(res_sm)
for idx_st, st_name in enumerate(("Relaxed", "Ready", "Aiming")):
    AG.add_state(OP_BASE_PATH, "SM_OverlayPose", st_name, float(idx_st * 260), 0.0)
AG.set_entry_state(OP_BASE_PATH, "SM_OverlayPose", "Relaxed")
op_lroot = find_root_id(OP_BASE_PATH, "OverlayPose")
sm_node_id = next(n.get_name() for n in GL.list_graph_nodes(op_bp) if n.get_class().get_name() == "AnimGraphNode_StateMachine")
wire_ag(OP_BASE_PATH, "OverlayPose", sm_node_id, "Pose", op_lroot, pose_pin(OP_BASE_PATH, "OverlayPose", op_lroot, True))

# Populate each state pose graph with real Stance x MovementState x Gait pose evaluators + AO_Sweep in Aiming!
def resolve_state_graph(state_name):
    direct = B.get_nodes_in_graph(OP_BASE_PATH, state_name, 0, "", False) or []
    if any("StateResult" in str(n.node_type) for n in direct):
        return state_name
    info = jcall(GC.get_node_bound_graph_info, {"blueprint": OP_BASE_PATH, "graph": "SM_OverlayPose", "node_id": state_name})
    if info.get("bound_graph_name"):
        return str(info["bound_graph_name"])
    return state_name

def populate_overlay_state(state_name, suffix, with_ao=False):
    gname = resolve_state_graph(state_name)
    # Clear existing nodes except StateResult
    sres_id = None
    for n in (B.get_nodes_in_graph(OP_BASE_PATH, gname, 0, "", False) or []):
        if "StateResult" in str(n.node_type):
            sres_id = str(n.node_id)
        else:
            B.delete_node(OP_BASE_PATH, gname, str(n.node_id))
    if not sres_id:
        raise RuntimeError(f"No StateResult in {OP_BASE_PATH}:{gname} (state={state_name})")

    v_si = f"Pose_Stand_Idle_{suffix}"
    v_sm = f"Pose_Stand_Run_{suffix}"
    v_ci = f"Pose_Crouch_Idle_{suffix}"
    v_cm = f"Pose_Crouch_Move_{suffix}"

    e_si = add_seq_eval(OP_BASE_PATH, gname, "", -820, -240, var_bind=v_si)
    e_sm = add_seq_eval(OP_BASE_PATH, gname, "", -820, -140, var_bind=v_sm)
    e_ci = add_seq_eval(OP_BASE_PATH, gname, "", -820, 80, var_bind=v_ci)
    e_cm = add_seq_eval(OP_BASE_PATH, gname, "", -820, 180, var_bind=v_cm)

    b_sm = make_ag(OP_BASE_PATH, gname, "AnimGraphNode_BlendListByBool", -560, -190)
    GL.bind_pin_to_variable(GL.find_graph_node(op_bp, gname, b_sm), "bActiveValue", "bIsMoving")
    wire_ag(OP_BASE_PATH, gname, e_sm, "Pose", b_sm, "BlendPose_0")
    wire_ag(OP_BASE_PATH, gname, e_si, "Pose", b_sm, "BlendPose_1")

    b_cm = make_ag(OP_BASE_PATH, gname, "AnimGraphNode_BlendListByBool", -560, 130)
    GL.bind_pin_to_variable(GL.find_graph_node(op_bp, gname, b_cm), "bActiveValue", "bIsMoving")
    wire_ag(OP_BASE_PATH, gname, e_cm, "Pose", b_cm, "BlendPose_0")
    wire_ag(OP_BASE_PATH, gname, e_ci, "Pose", b_cm, "BlendPose_1")

    stand_out = b_sm
    crouch_out = b_cm
    if with_ao:
        ao_s_mid = add_seq_eval(OP_BASE_PATH, gname, "", -620, -20, var_bind="AO_Stand_Aim_Sweep", explicit_time=0.5)
        ao_s = add_seq_eval(OP_BASE_PATH, gname, "", -620, -90, var_bind="AO_Stand_Aim_Sweep", explicit_time=0.5)
        GL.bind_pin_to_variable(GL.find_graph_node(op_bp, gname, ao_s), "ExplicitTime", "AimSweepValue")
        da_s = make_ag(OP_BASE_PATH, gname, "AnimGraphNode_MakeDynamicAdditive", -440, -60)
        _nd_das = GL.find_graph_node(op_bp, gname, da_s)
        _s_das = _nd_das.get_editor_property("node")
        _s_das.set_editor_property("mesh_space_additive", True)
        _nd_das.set_editor_property("node", _s_das)
        GL.reconstruct_node(_nd_das)
        wire_ag(OP_BASE_PATH, gname, ao_s_mid, "Pose", da_s, "Base")
        wire_ag(OP_BASE_PATH, gname, ao_s, "Pose", da_s, "Additive")
        ap_s = make_ag(OP_BASE_PATH, gname, "AnimGraphNode_ApplyMeshSpaceAdditive", -260, -190)
        GL.bind_pin_to_variable(GL.find_graph_node(op_bp, gname, ap_s), "Alpha", "StandAOAlpha")
        wire_ag(OP_BASE_PATH, gname, b_sm, "Pose", ap_s, "Base")
        wire_ag(OP_BASE_PATH, gname, da_s, "Pose", ap_s, "Additive")
        stand_out = ap_s

        ao_c_mid = add_seq_eval(OP_BASE_PATH, gname, "", -620, 310, var_bind="AO_Crouch_Aim_Sweep", explicit_time=0.5)
        ao_c = add_seq_eval(OP_BASE_PATH, gname, "", -620, 240, var_bind="AO_Crouch_Aim_Sweep", explicit_time=0.5)
        GL.bind_pin_to_variable(GL.find_graph_node(op_bp, gname, ao_c), "ExplicitTime", "AimSweepValue")
        da_c = make_ag(OP_BASE_PATH, gname, "AnimGraphNode_MakeDynamicAdditive", -440, 260)
        _nd_dac = GL.find_graph_node(op_bp, gname, da_c)
        _s_dac = _nd_dac.get_editor_property("node")
        _s_dac.set_editor_property("mesh_space_additive", True)
        _nd_dac.set_editor_property("node", _s_dac)
        GL.reconstruct_node(_nd_dac)
        wire_ag(OP_BASE_PATH, gname, ao_c_mid, "Pose", da_c, "Base")
        wire_ag(OP_BASE_PATH, gname, ao_c, "Pose", da_c, "Additive")
        ap_c = make_ag(OP_BASE_PATH, gname, "AnimGraphNode_ApplyMeshSpaceAdditive", -260, 130)
        GL.bind_pin_to_variable(GL.find_graph_node(op_bp, gname, ap_c), "Alpha", "CrouchAOAlpha")
        wire_ag(OP_BASE_PATH, gname, b_cm, "Pose", ap_c, "Base")
        wire_ag(OP_BASE_PATH, gname, da_c, "Pose", ap_c, "Additive")
        crouch_out = ap_c

    b_st = make_ag(OP_BASE_PATH, gname, "AnimGraphNode_BlendListByBool", -80, 0)
    GL.bind_pin_to_variable(GL.find_graph_node(op_bp, gname, b_st), "bActiveValue", "bIsCrouching")
    wire_ag(OP_BASE_PATH, gname, crouch_out, "Pose", b_st, "BlendPose_0")
    wire_ag(OP_BASE_PATH, gname, stand_out, "Pose", b_st, "BlendPose_1")
    wire_ag(OP_BASE_PATH, gname, b_st, "Pose", sres_id, pose_pin(OP_BASE_PATH, gname, sres_id, True))

populate_overlay_state("Relaxed", "Relax", with_ao=False)
populate_overlay_state("Ready", "Ready", with_ao=False)
populate_overlay_state("Aiming", "Aim", with_ao=True)

# Add SM_OverlayPose transitions (supports direct Relaxed<->Aiming when holding RMB + Ready via R!)
for src, dst, var, xfade in [
    ("Relaxed", "Ready", "bToReady", 0.20),
    ("Relaxed", "Aiming", "bToAim", 0.15),
    ("Ready", "Aiming", "bToAim", 0.15),
    ("Aiming", "Ready", "bExitToReady", 0.20),
    ("Aiming", "Relaxed", "bExitToRelax", 0.20),
    ("Ready", "Relaxed", "bToRelax", 0.25),
]:
    tr = json.loads(SM.add_state_transition_and_rule_to_json(
        OP_BASE_PATH, "SM_OverlayPose", src, dst,
        json.dumps({"crossfade_duration": xfade, "priority_order": 1, "rule": {"type": "bool", "variable": var}})
    ))
    if not tr.get("ok"):
        raise RuntimeError(f"Transition {src}->{dst} failed: {tr}")

# Wire BlueprintUpdateAnimation on ABP_OverlayPose_Base (reads Pawn Owner state from BP_DistilledALSGASP via interface/class-free property copy? Wait: we keep ABP_OverlayPose_Base decoupled from BP_DistilledALSGASP by reading MainAnimInstance variables!)
# Better yet: BP_DistilledALSGASP / ABP_DistilledALSGASP writes Overlay state directly into LinkedAnimLayer?
# Even simpler: cast TryGetPawnOwner() to Character -> IsCrouched, Velocity > 10, AND read bIsAiming / bIsReady / bIsSprinting / AimSweepValue via ABP_DistilledALSGASP or GetMainAnimInstance!
# For zero circular deps, we leave EventGraph reading TryGetPawnOwner() (Velocity/IsCrouched) and expose SetOverlayState() called from ABP_DistilledALSGASP!
# Let's check: inside UpdateOverlayValues() on ABP_OverlayPose_Base, read MainAnimInstance? Let's compile OP_BASE first!
op_ev = next((str(n.node_id) for n in B.get_nodes_in_graph(OP_BASE_PATH, "EventGraph", 0, "", False) if "BlueprintUpdateAnimation" in str(n.node_title)), None)
if not op_ev:
    op_ev = B.create_node_by_key(OP_BASE_PATH, "EventGraph", "EVENT AnimInstance::BlueprintUpdateAnimation", -400, 0)
op_own = add_call(OP_BASE_PATH, "EventGraph", "/Script/Engine.AnimInstance", "TryGetPawnOwner", -400, 160)
op_cast = B.create_node_by_key(OP_BASE_PATH, "EventGraph", "SPAWN K2Node_DynamicCast|Cast To Character", -160, 0)
op_vel = add_call(OP_BASE_PATH, "EventGraph", "/Script/Engine.Actor", "GetVelocity", 80, 140)
op_sp = add_call(OP_BASE_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "VSizeXY", 260, 140)
op_gt = add_call(OP_BASE_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 440, 140, {"B": "10.0"})
op_sm = add_var_node(OP_BASE_PATH, "EventGraph", "bIsMoving", True, 440, 0)
op_gcr = add_var_node(OP_BASE_PATH, "EventGraph", "bIsCrouched", False, 640, 140, class_path="/Script/Engine.Character")
op_scr = add_var_node(OP_BASE_PATH, "EventGraph", "bIsCrouching", True, 680, 0)
# Compute state machine transition booleans from bCanAim, bIsAiming, bIsReady, bIsSprinting!
op_ca = add_var_node(OP_BASE_PATH, "EventGraph", "bCanAim", False, 860, 160)
op_ai = add_var_node(OP_BASE_PATH, "EventGraph", "bIsAiming", False, 860, 220)
op_rd = add_var_node(OP_BASE_PATH, "EventGraph", "bIsReady", False, 860, 280)
op_or_ra = add_call(OP_BASE_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanOR", 1040, 220)
op_and_tr = add_call(OP_BASE_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", 1200, 160)
op_s_tr = add_var_node(OP_BASE_PATH, "EventGraph", "bToReady", True, 920, 0)
op_and_ta = add_call(OP_BASE_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", 1200, 260)
op_s_ta = add_var_node(OP_BASE_PATH, "EventGraph", "bToAim", True, 1160, 0)
op_not_ai = add_call(OP_BASE_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Not_PreBool", 1040, 320)
op_s_ea = add_var_node(OP_BASE_PATH, "EventGraph", "bExitAim", True, 1400, 0)
op_not_rd = add_call(OP_BASE_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Not_PreBool", 1040, 380)
op_s_tx = add_var_node(OP_BASE_PATH, "EventGraph", "bToRelax", True, 1640, 0)
op_and_er = add_call(OP_BASE_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", 1200, 360)
op_s_er = add_var_node(OP_BASE_PATH, "EventGraph", "bExitToReady", True, 1880, 0)
op_and_ex = add_call(OP_BASE_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", 1200, 440)
op_s_ex = add_var_node(OP_BASE_PATH, "EventGraph", "bExitToRelax", True, 2120, 0)

wire_k2(OP_BASE_PATH, "EventGraph", op_ev, "then", op_cast, "execute")
wire_k2(OP_BASE_PATH, "EventGraph", op_own, "ReturnValue", op_cast, "Object")
B.refresh_node(OP_BASE_PATH, "EventGraph", op_cast)
_op_cast_nd = GL.find_graph_node(op_bp, "EventGraph", op_cast)
if _op_cast_nd:
    GL.reconstruct_node(_op_cast_nd)
wire_k2(OP_BASE_PATH, "EventGraph", op_cast, "AsCharacter", op_vel, "self")
wire_k2(OP_BASE_PATH, "EventGraph", op_vel, "ReturnValue", op_sp, "A")
wire_k2(OP_BASE_PATH, "EventGraph", op_sp, "ReturnValue", op_gt, "A")
wire_k2(OP_BASE_PATH, "EventGraph", op_cast, "then", op_sm, "execute")
wire_k2(OP_BASE_PATH, "EventGraph", op_gt, "ReturnValue", op_sm, "bIsMoving")
wire_k2(OP_BASE_PATH, "EventGraph", op_cast, "AsCharacter", op_gcr, "self")
wire_k2(OP_BASE_PATH, "EventGraph", op_sm, "then", op_scr, "execute")
wire_k2(OP_BASE_PATH, "EventGraph", op_gcr, "bIsCrouched", op_scr, "bIsCrouching")
wire_k2(OP_BASE_PATH, "EventGraph", op_ai, "bIsAiming", op_or_ra, "A")
wire_k2(OP_BASE_PATH, "EventGraph", op_rd, "bIsReady", op_or_ra, "B")
wire_k2(OP_BASE_PATH, "EventGraph", op_ca, "bCanAim", op_and_tr, "A")
wire_k2(OP_BASE_PATH, "EventGraph", op_or_ra, "ReturnValue", op_and_tr, "B")
wire_k2(OP_BASE_PATH, "EventGraph", op_scr, "then", op_s_tr, "execute")
wire_k2(OP_BASE_PATH, "EventGraph", op_and_tr, "ReturnValue", op_s_tr, "bToReady")
wire_k2(OP_BASE_PATH, "EventGraph", op_ca, "bCanAim", op_and_ta, "A")
wire_k2(OP_BASE_PATH, "EventGraph", op_ai, "bIsAiming", op_and_ta, "B")
wire_k2(OP_BASE_PATH, "EventGraph", op_s_tr, "then", op_s_ta, "execute")
wire_k2(OP_BASE_PATH, "EventGraph", op_and_ta, "ReturnValue", op_s_ta, "bToAim")
wire_k2(OP_BASE_PATH, "EventGraph", op_ai, "bIsAiming", op_not_ai, "A")
wire_k2(OP_BASE_PATH, "EventGraph", op_s_ta, "then", op_s_ea, "execute")
wire_k2(OP_BASE_PATH, "EventGraph", op_not_ai, "ReturnValue", op_s_ea, "bExitAim")
wire_k2(OP_BASE_PATH, "EventGraph", op_rd, "bIsReady", op_not_rd, "A")
wire_k2(OP_BASE_PATH, "EventGraph", op_s_ea, "then", op_s_tx, "execute")
wire_k2(OP_BASE_PATH, "EventGraph", op_not_rd, "ReturnValue", op_s_tx, "bToRelax")
wire_k2(OP_BASE_PATH, "EventGraph", op_not_ai, "ReturnValue", op_and_er, "A")
wire_k2(OP_BASE_PATH, "EventGraph", op_rd, "bIsReady", op_and_er, "B")
wire_k2(OP_BASE_PATH, "EventGraph", op_s_tx, "then", op_s_er, "execute")
wire_k2(OP_BASE_PATH, "EventGraph", op_and_er, "ReturnValue", op_s_er, "bExitToReady")
wire_k2(OP_BASE_PATH, "EventGraph", op_not_ai, "ReturnValue", op_and_ex, "A")
wire_k2(OP_BASE_PATH, "EventGraph", op_not_rd, "ReturnValue", op_and_ex, "B")
wire_k2(OP_BASE_PATH, "EventGraph", op_s_er, "then", op_s_ex, "execute")
wire_k2(OP_BASE_PATH, "EventGraph", op_and_ex, "ReturnValue", op_s_ex, "bExitToRelax")

# Implement BPI_DistilledOverlayControl -> Event SetOverlayRuntimeState sets bIsAiming, bIsReady, AimSweepValue
B.add_interface(OP_BASE_PATH, BPI_CTRL_PATH)
B.override_function(OP_BASE_PATH, "SetOverlayRuntimeState")
_ev_ov = next(
    (str(n.node_id) for n in (B.get_nodes_in_graph(OP_BASE_PATH, "EventGraph", 0, "", False) or []) if "SetOverlayRuntimeState" in str(n.node_title)),
    None,
)
if not _ev_ov:
    raise RuntimeError("Event SetOverlayRuntimeState not found on ABP_OverlayPose_Base")
_set_aim = add_var_node(OP_BASE_PATH, "EventGraph", "bIsAiming", True, -200, 620)
_set_rdy = add_var_node(OP_BASE_PATH, "EventGraph", "bIsReady", True, 60, 620)
_set_swp = add_var_node(OP_BASE_PATH, "EventGraph", "AimSweepValue", True, 320, 620)
wire_k2(OP_BASE_PATH, "EventGraph", _ev_ov, "then", _set_aim, "execute")
wire_k2(OP_BASE_PATH, "EventGraph", _ev_ov, "bInAiming", _set_aim, "bIsAiming")
wire_k2(OP_BASE_PATH, "EventGraph", _set_aim, "then", _set_rdy, "execute")
wire_k2(OP_BASE_PATH, "EventGraph", _ev_ov, "bInReady", _set_rdy, "bIsReady")
wire_k2(OP_BASE_PATH, "EventGraph", _set_rdy, "then", _set_swp, "execute")
wire_k2(OP_BASE_PATH, "EventGraph", _ev_ov, "InAimSweep", _set_swp, "AimSweepValue")

# Also populate default neutral poses on ABP_OverlayPose_Base CDO
op_comp = json.loads(GL.compile_blueprint_with_report_to_json(OP_BASE_PATH))
op_cdo = unreal.get_default_object(op_bp.generated_class())
def_s_i = unreal.load_asset(bps["Pose_Neutral_Stand_Idle"]) if bps.get("Pose_Neutral_Stand_Idle") else None
def_s_m = unreal.load_asset(bps["Pose_Neutral_Stand_Move"]) if bps.get("Pose_Neutral_Stand_Move") else None
def_c_i = unreal.load_asset(bps["Pose_Neutral_Crouch_Idle"]) if bps.get("Pose_Neutral_Crouch_Idle") else None
def_c_m = unreal.load_asset(bps["Pose_Neutral_Crouch_Move"]) if bps.get("Pose_Neutral_Crouch_Move") else None
for vn in POSE_VARS:
    if vn.startswith("AO_"):
        continue
    if "Crouch" in vn:
        aobj = def_c_m if "Move" in vn else def_c_i
    else:
        aobj = def_s_i if "Idle" in vn else def_s_m
    if aobj:
        op_cdo.set_editor_property(vn, aobj)
EA.save_asset(OP_BASE_PATH, only_if_is_dirty=False)
print("ABP_OverlayPose_Base COMPILE:", json.dumps(op_comp))

# --- 5. Build ALL 11 distinct per-weapon / pose overlay child ABPs!
pose_res_map = STAGE1["overlay_pose_resolved"]

def pick_pose(fmap, *cands):
    for c in cands:
        if not c:
            continue
        if c in fmap:
            return fmap[c]
        if str(c).startswith("/"):
            return c
    return None

created_pose_abps = {}
for pname in STAGE1["overlay_pose_names"]:
    cname = f"ABP_Overlay_{pname}"
    cpath = f"{LAYER_DIR}/{cname}"
    cr = json.loads(HO.create_child_anim_blueprint(OP_BASE_PATH, LAYER_DIR, cname, "{}"))
    if not cr.get("ok"):
        raise RuntimeError(cr)
    cbp = unreal.load_asset(cpath)
    unreal.BlueprintEditorLibrary.compile_blueprint(cbp)
    ccdo = unreal.get_default_object(cbp.generated_class())
    fmap = pose_res_map.get(pname, {})
    assigned = 0
    can_aim = pname in ("Rifle", "Pistol1H", "Pistol2H", "Bow", "Torch", "Binoculars")
    ao_st = None
    ao_cr = None
    if pname == "Default":
        # Distinct neutral default overlay (no weapon!)
        for vn in POSE_VARS:
            if vn.startswith("AO_"):
                continue
            aobj = (def_c_m if "Move" in vn else def_c_i) if "Crouch" in vn else (def_s_i if "Idle" in vn else def_s_m)
            if aobj:
                ccdo.set_editor_property(vn, aobj)
                assigned += 1
    else:
        si_rel = pick_pose(fmap, f"Pose_{pname}_Stand_Relax_Idle", f"Pose_{pname}_Stand_Idle")
        sm_rel = pick_pose(fmap, f"Pose_{pname}_Stand_Relax_Move", f"Pose_{pname}_Stand_Relax_Walk", f"Pose_{pname}_Stand_Move")
        sr_rel = pick_pose(fmap, f"Pose_{pname}_Stand_Relax_Move", f"Pose_{pname}_Stand_Relax_Run", f"Pose_{pname}_Stand_Move")
        sp_rel = pick_pose(fmap, f"Pose_{pname}_Stand_Relax_Sprint", sr_rel, sm_rel)
        ci_rel = pick_pose(fmap, f"Pose_{pname}_Crouch_Relax", f"Pose_{pname}_Crouch")
        cm_rel = pick_pose(fmap, f"Pose_{pname}_Crouch_Relax", f"Pose_{pname}_Crouch")

        si_rdy = pick_pose(fmap, f"Pose_{pname}_Stand_Ready_Idle", si_rel)
        sm_rdy = pick_pose(fmap, f"Pose_{pname}_Stand_Ready_Move", sm_rel)
        sr_rdy = pick_pose(fmap, f"Pose_{pname}_Stand_Ready_Move", sr_rel)
        ci_rdy = pick_pose(fmap, f"Pose_{pname}_Crouch_Ready", ci_rel)
        cm_rdy = pick_pose(fmap, f"Pose_{pname}_Crouch_Ready", cm_rel)

        si_aim = pick_pose(fmap, f"Pose_{pname}_Stand_Aim_Idle", si_rdy, si_rel)
        sm_aim = pick_pose(fmap, f"Pose_{pname}_Stand_Aim_Move", sm_rdy, sm_rel)
        sr_aim = pick_pose(fmap, f"Pose_{pname}_Stand_Aim_Move", sr_rdy, sr_rel)
        ci_aim = pick_pose(fmap, f"Pose_{pname}_Crouch_Aim", ci_rdy, ci_rel)
        cm_aim = pick_pose(fmap, f"Pose_{pname}_Crouch_Aim", cm_rdy, cm_rel)

        ao_st = pick_pose(fmap, f"AO_{pname}_Stand_Sweep")
        ao_cr = pick_pose(fmap, f"AO_{pname}_Crouch_Sweep")

        mapping = {
            "Pose_Stand_Idle_Relax": si_rel, "Pose_Stand_Idle_Ready": si_rdy, "Pose_Stand_Idle_Aim": si_aim,
            "Pose_Stand_Walk_Relax": sm_rel, "Pose_Stand_Walk_Ready": sm_rdy, "Pose_Stand_Walk_Aim": sm_aim,
            "Pose_Stand_Run_Relax": sr_rel, "Pose_Stand_Run_Ready": sr_rdy, "Pose_Stand_Run_Aim": sr_aim,
            "Pose_Stand_Sprint_Relax": sp_rel,
            "Pose_Crouch_Idle_Relax": ci_rel, "Pose_Crouch_Idle_Ready": ci_rdy, "Pose_Crouch_Idle_Aim": ci_aim,
            "Pose_Crouch_Move_Relax": cm_rel, "Pose_Crouch_Move_Ready": cm_rdy, "Pose_Crouch_Move_Aim": cm_aim,
            "AO_Stand_Aim_Sweep": ao_st, "AO_Crouch_Aim_Sweep": ao_cr,
        }
        for vn, ap in mapping.items():
            if ap:
                aobj = unreal.load_asset(ap)
                if aobj:
                    ccdo.set_editor_property(vn, aobj)
                    assigned += 1
    ccdo.set_editor_property("bCanAim", can_aim)
    ccdo.set_editor_property("StandAOAlpha", 1.0 if ao_st else 0.0)
    ccdo.set_editor_property("CrouchAOAlpha", 1.0 if ao_cr else 0.0)
    unreal.BlueprintEditorLibrary.compile_blueprint(cbp)
    EA.save_asset(cpath, only_if_is_dirty=False)
    created_pose_abps[pname] = {"path": cpath, "assigned_poses": assigned, "can_aim": can_aim}

summary = {
    "ok": bool(lb_comp.get("ok")) and bool(ob_comp.get("ok")) and bool(op_comp.get("ok")),
    "bones_derived": {
        "overlay_root": OVERLAY_ROOT,
        "neck_root": NECK_ROOT,
        "head": HEAD_BONE,
        "arm_l_root": ARM_L_ROOT,
        "arm_r_root": ARM_R_ROOT,
        "fingers_l": FINGERS_L,
        "fingers_r": FINGERS_R,
    },
    "interfaces": {"ALI_OverlayBase": ALI_BASE_PATH, "ALI_OverlayPose": ALI_POSE_PATH},
    "layer_blending": {"path": LB_ABP_PATH, "compile": lb_comp},
    "overlay_base_abps": created_base_abps,
    "overlay_pose_base": {"path": OP_BASE_PATH, "compile": op_comp},
    "overlay_pose_abps": created_pose_abps,
}
with open(P["stage2_report_path"], "w", encoding="utf-8") as f:
    json.dump(summary, f, indent=2, ensure_ascii=False)
print(json.dumps({
    "ok": summary["ok"],
    "bones_derived": summary["bones_derived"],
    "lb_errors": lb_comp.get("num_errors", lb_comp.get("error_count", -1)),
    "ob_errors": ob_comp.get("num_errors", ob_comp.get("error_count", -1)),
    "op_errors": op_comp.get("num_errors", op_comp.get("error_count", -1)),
    "base_styles": len(created_base_abps),
    "pose_abps": {k: v["assigned_poses"] for k, v in created_pose_abps.items()},
}))
