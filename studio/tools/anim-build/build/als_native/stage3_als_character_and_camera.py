"""Stage 3 (In-Editor): Build 100% engine-native PCM_DistilledALS and BP_DistilledALS.

Parent classes:
- PCM_DistilledALS -> /Script/Engine.PlayerCameraManager
- BP_DistilledALS  -> /Script/Engine.Character

ZERO private AnimBuildRuntime parents! ZERO AnimGraphNode_AnimBuild*!
ZERO F1-F12 / Tilde / Escape / Shift+F1 key bindings!
Includes:
- Smooth axis-independent pivot lag, rotation lag, stance/aiming/ragdoll offsets, and SphereTrace collision
  in PCM_DistilledALS::BlueprintUpdateCamera.
- Full K2 gameplay graphs on BP_DistilledALS:
  * WASD movement + Mouse Yaw/Pitch look
  * Walk (LCtrl toggle), Sprint (LShift hold), Crouch (C toggle), Aim/Strafe (RMB hold)
  * Jump / 1m & 2m Mantle (SpaceBar) with ledge height detection & smooth curve interpolation
  * Roll (R) on BaseLayer slot
  * Ragdoll / GetUp (X) with SavePoseSnapshot("RagdollPose") + pelvis face-up/down -> AM_GetUp_Back/Front
  * 13-state real Overlay switcher ([ / ] + SetOverlayState(int)) attaching real ALSV4 prop meshes (zero Bow_AnimBP!)
"""

import json
import unreal

P = PARAMS
TARGET_ROOT = P["target_root"].rstrip("/")
if not TARGET_ROOT.startswith("/Game/_AnimBuild/"):
    raise RuntimeError(f"Refusing to write outside /Game/_AnimBuild/: {TARGET_ROOT}")

STAGE1 = json.load(open(P["stage1_report_path"], encoding="utf-8"))
RECIPE = json.load(open(P["recipe_path"], encoding="utf-8"))

EA = unreal.EditorAssetLibrary
B = unreal.BlueprintService
GC = unreal.AnimLocoGaspCoreLibrary
GL = unreal.AnimBuildGraphLibrary

ABP_PATH = f"{TARGET_ROOT}/ABP_DistilledALS"
PCM_NAME = "PCM_DistilledALS"
PCM_PATH = f"{TARGET_ROOT}/{PCM_NAME}"
BP_NAME = "BP_DistilledALS"
BP_PATH = f"{TARGET_ROOT}/{BP_NAME}"
MESH_PATH = STAGE1["mesh_path"]
MONT = STAGE1["montages"]
MV = RECIPE["movement_defaults"]["ground_2d"]
CAM = RECIPE["camera_system"]

PROPS_BASE = (P.get("props_root") or "/Game/RawInputs/Human/Props").rstrip("/")
PROPS = {
    "M4A1": f"{PROPS_BASE}/M4A1",
    "M9": f"{PROPS_BASE}/M9",
    "Bow": f"{PROPS_BASE}/Bow",
    "Torch": f"{PROPS_BASE}/Torch",
    "Binoculars": f"{PROPS_BASE}/Binoculars",
    "Box": f"{PROPS_BASE}/Box",
    "Barrel": f"{PROPS_BASE}/Barrel",
}

def jcall(fn, payload):
    raw = fn(json.dumps(payload, ensure_ascii=False))
    data = json.loads(raw)
    if not data.get("ok"):
        raise RuntimeError(f"GaspCore call failed: {data}")
    return data

def mk_helpers(bp_path):
    def link(graph, src, sp, dst, dp):
        raw = GC.spawn_and_wire_k2_nodes(json.dumps({
            "blueprint": bp_path, "graph": graph,
            "links": [{"source_id": src, "source_pin": sp, "target_id": dst, "target_pin": dp}],
            "target_path": bp_path, "dry_run": False,
        }, ensure_ascii=False))
        data = json.loads(raw)
        if not data.get("ok"):
            raise RuntimeError(f"Link failed [{bp_path}::{graph}] {src}.{sp} -> {dst}.{dp}: {data}")
        return data

    def call_fn(graph, cls_path, fn_name, x, y, pin_defaults=None):
        return jcall(GC.add_k2_call_function_node, {
            "blueprint": bp_path, "graph": graph, "class_path": cls_path,
            "function_name": fn_name, "x": x, "y": y,
            "pin_defaults": pin_defaults or {}, "target_path": bp_path, "dry_run": False,
        })["id"]

    def vnode(graph, vname, is_set, x, y, pin_defaults=None, class_path=""):
        if class_path == "/Script/Engine.Character" and bp_path == BP_PATH:
            class_path = ""
        return jcall(GC.add_k2_variable_node, {
            "blueprint": bp_path, "graph": graph, "variable": vname,
            "class_path": class_path, "is_set": is_set,
            "x": x, "y": y, "pin_defaults": pin_defaults or {}, "target_path": bp_path, "dry_run": False,
        })["id"]

    def spawn_key(graph, key, x, y):
        nid = B.create_node_by_key(bp_path, graph, key, x, y)
        if not nid:
            raise RuntimeError(f"create_node_by_key failed: {bp_path} {graph} {key}")
        return nid

    def add_key(key_name, x, y):
        return jcall(GC.add_input_key_event_node, {
            "blueprint": bp_path, "graph": "EventGraph", "key": key_name,
            "x": x, "y": y, "consume_input": False, "override_parent": True,
            "target_path": bp_path, "dry_run": False,
        })["id"]

    def entry_id(graph):
        return next(str(n.node_id) for n in B.get_nodes_in_graph(bp_path, graph, 0, "", False) if "FunctionEntry" in str(n.node_type))

    def return_id(graph):
        return next((str(n.node_id) for n in B.get_nodes_in_graph(bp_path, graph, 0, "", False) if "FunctionResult" in str(n.node_type)), None)

    def find_ev(graph, substr):
        for n in B.get_nodes_in_graph(bp_path, graph, 0, "", False):
            if substr in str(n.node_title) or substr in str(n.node_type):
                return str(n.node_id)
        return None

    return link, call_fn, vnode, spawn_key, add_key, entry_id, return_id, find_ev

# ==============================================================================
# PART 1: PCM_DistilledALS (100% engine-native /Script/Engine.PlayerCameraManager)
# ==============================================================================
if EA.does_asset_exist(PCM_PATH):
    pcm_bp = unreal.load_asset(PCM_PATH)
    for _pg in ("ComputeSmoothCamera", "BlueprintUpdateCamera"):
        _kept_res = False
        for _n in list(B.get_nodes_in_graph(PCM_PATH, _pg, 0, "", False) or []):
            _nt_p = str(_n.node_type)
            _nid_p = str(_n.node_id)
            if "FunctionEntry" in _nt_p:
                B.disconnect_pin(PCM_PATH, _pg, _nid_p, "then")
            elif "FunctionResult" in _nt_p and not _kept_res:
                _kept_res = True
                for _dp in ("execute", "OutLoc", "OutRot", "OutFOV", "NewCameraLocation", "NewCameraRotation", "NewCameraFOV", "ReturnValue"):
                    try:
                        B.disconnect_pin(PCM_PATH, _pg, _nid_p, _dp)
                    except Exception:
                        pass
            else:
                B.delete_node(PCM_PATH, _pg, _nid_p)
else:
    jcall(GC.create_blueprint_asset, {
        "package_path": TARGET_ROOT,
        "asset_name": PCM_NAME,
        "blueprint_type": "Blueprint",
        "parent_class": "/Script/Engine.PlayerCameraManager",
        "target_path": PCM_PATH,
        "dry_run": False,
    })
    pcm_bp = unreal.load_asset(PCM_PATH)
pcm_link, pcm_call, pcm_var, pcm_spawn, _, pcm_entry, pcm_ret, pcm_ev = mk_helpers(PCM_PATH)

PCM_VARS = [
    {"name": "bCamInit", "type": "bool", "default": "false"},
    {"name": "SmoothedPivot", "type": "vector"},
    {"name": "SmoothedCamRot", "type": "rotator"},
    {"name": "SmoothedFOV", "type": "double", "default": str(CAM["tp_fov"])},
    {"name": "PivotLagSpeed", "type": "double", "default": "15.0"},
    {"name": "RotLagSpeed", "type": "double", "default": "20.0"},
    {"name": "TargetOffsetZ", "type": "double", "default": "61.3"},
    {"name": "CameraOffset", "type": "vector", "default": f"(X={CAM['camera_offset_looking_dir'][0]},Y={CAM['camera_offset_looking_dir'][1]},Z={CAM['camera_offset_looking_dir'][2]})"},
    {"name": "TraceRadius", "type": "double", "default": str(CAM["sphere_trace_radius_cm"])},
]
jcall(GC.manage_blueprint_variables, {"blueprint": PCM_PATH, "target_path": PCM_PATH, "variables": PCM_VARS, "dry_run": False})
if not B.get_nodes_in_graph(PCM_PATH, "ComputeSmoothCamera", 0, "", False):
    B.create_function_graph(PCM_PATH, "ComputeSmoothCamera")
_pcm_params = {str(p.parameter_name) for p in (B.get_function_parameters(PCM_PATH, "ComputeSmoothCamera") or [])}
for _pn, _pt, _po in [
    ("TargetActor", "/Script/Engine.Actor", False),
    ("DeltaTime", "double", False),
    ("OutLoc", "vector", True),
    ("OutRot", "rotator", True),
    ("OutFOV", "double", True),
]:
    if _pn not in _pcm_params:
        B.add_function_parameter(PCM_PATH, "ComputeSmoothCamera", _pn, _pt, _po)
unreal.BlueprintEditorLibrary.compile_blueprint(pcm_bp)

# Wire ComputeSmoothCamera: IsValid guard, ControlRotation pitch+yaw, bCamInit snap, ignore TargetActor
g = "ComputeSmoothCamera"
ent = pcm_entry(g)
ret = pcm_ret(g)
B.disconnect_pin(PCM_PATH, g, ent, "then")
r_bad = pcm_spawn(g, "NODE K2Node_FunctionResult", -400, 420)
isv = pcm_call(g, "/Script/Engine.KismetSystemLibrary", "IsValid", -820, 120)
br_v = pcm_spawn(g, "NODE K2Node_IfThenElse", -620, 0)
pcm_link(g, ent, "TargetActor", isv, "Object")
pcm_link(g, ent, "then", br_v, "execute")
pcm_link(g, isv, "ReturnValue", br_v, "Condition")
pcm_link(g, br_v, "else", r_bad, "execute")

loc = pcm_call(g, "/Script/Engine.Actor", "K2_GetActorLocation", -620, 180)
cst_ch = pcm_spawn(g, "SPAWN K2Node_DynamicCast|Cast To Character", -440, 0)
ch_msh = pcm_var(g, "Mesh", False, -440, 120, class_path="/Script/Engine.Character")
pel_loc = pcm_call(g, "/Script/Engine.SceneComponent", "GetSocketLocation", -260, 120, {"InSocketName": "pelvis"})
oz = pcm_var(g, "TargetOffsetZ", False, -620, 280)
mkz = pcm_call(g, "/Script/Engine.KismetMathLibrary", "MakeVector", -440, 280, {"X": "0.0", "Y": "0.0"})
piv = pcm_call(g, "/Script/Engine.KismetMathLibrary", "Add_VectorVector", -100, 160)
piv_fb = pcm_call(g, "/Script/Engine.KismetMathLibrary", "Add_VectorVector", -260, 260, {"B": "0.000000,0.000000,64.800000"})
pcm_link(g, ent, "TargetActor", loc, "self")
pcm_link(g, ent, "TargetActor", cst_ch, "Object")
B.refresh_node(PCM_PATH, g, cst_ch)
pcm_link(g, br_v, "then", cst_ch, "execute")
pcm_link(g, cst_ch, "AsCharacter", ch_msh, "self")
pcm_link(g, ch_msh, "Mesh", pel_loc, "self")
pcm_link(g, oz, "TargetOffsetZ", mkz, "Z")
pcm_link(g, pel_loc, "ReturnValue", piv, "A")
pcm_link(g, mkz, "ReturnValue", piv, "B")
pcm_link(g, loc, "ReturnValue", piv_fb, "A")

opc = pcm_call(g, "/Script/Engine.PlayerCameraManager", "GetOwningPlayerController", -620, 480)
crot = pcm_call(g, "/Script/Engine.Controller", "GetControlRotation", -380, 480)
pcm_link(g, opc, "ReturnValue", crot, "self")

g_init = pcm_var(g, "bCamInit", False, -260, 340)
sp_cur = pcm_var(g, "SmoothedPivot", False, -260, 420)
plag = pcm_var(g, "PivotLagSpeed", False, -260, 500)
vi = pcm_call(g, "/Script/Engine.KismetMathLibrary", "VInterpTo", -40, 260)
sel_p = pcm_call(g, "/Script/Engine.KismetMathLibrary", "SelectVector", 180, 220)
s_piv = pcm_var(g, "SmoothedPivot", True, 380, 0)
s_piv_fb = pcm_var(g, "SmoothedPivot", True, 380, 280)
sp_out = pcm_var(g, "SmoothedPivot", False, 1100, 180)

sr_cur = pcm_var(g, "SmoothedCamRot", False, -40, 480)
rlag = pcm_var(g, "RotLagSpeed", False, -40, 560)
ri = pcm_call(g, "/Script/Engine.KismetMathLibrary", "RInterpTo", 180, 480)
br_init = pcm_spawn(g, "NODE K2Node_IfThenElse", 620, 0)
s_rot_s = pcm_var(g, "SmoothedCamRot", True, 860, -100)
s_rot_i = pcm_var(g, "SmoothedCamRot", True, 860, 120)
s_init_t = pcm_var(g, "bCamInit", True, 1100, -100, {"bCamInit": "true"})

pcm_link(g, sp_cur, "SmoothedPivot", vi, "Current")
pcm_link(g, piv, "ReturnValue", vi, "Target")
pcm_link(g, ent, "DeltaTime", vi, "DeltaTime")
pcm_link(g, plag, "PivotLagSpeed", vi, "InterpSpeed")
pcm_link(g, g_init, "bCamInit", sel_p, "bPickA")
pcm_link(g, vi, "ReturnValue", sel_p, "A")
pcm_link(g, piv, "ReturnValue", sel_p, "B")
pcm_link(g, cst_ch, "then", s_piv, "execute")
pcm_link(g, sel_p, "ReturnValue", s_piv, "SmoothedPivot")
pcm_link(g, cst_ch, "CastFailed", s_piv_fb, "execute")
pcm_link(g, piv_fb, "ReturnValue", s_piv_fb, "SmoothedPivot")
pcm_link(g, s_piv_fb, "then", br_init, "execute")

pcm_link(g, sr_cur, "SmoothedCamRot", ri, "Current")
pcm_link(g, crot, "ReturnValue", ri, "Target")
pcm_link(g, ent, "DeltaTime", ri, "DeltaTime")
pcm_link(g, rlag, "RotLagSpeed", ri, "InterpSpeed")
pcm_link(g, s_piv, "then", br_init, "execute")
pcm_link(g, g_init, "bCamInit", br_init, "Condition")
pcm_link(g, br_init, "then", s_rot_i, "execute")
pcm_link(g, ri, "ReturnValue", s_rot_i, "SmoothedCamRot")
pcm_link(g, br_init, "else", s_rot_s, "execute")
pcm_link(g, crot, "ReturnValue", s_rot_s, "SmoothedCamRot")
pcm_link(g, s_rot_s, "then", s_init_t, "execute")

sr_out = pcm_var(g, "SmoothedCamRot", False, 1100, 260)
coff = pcm_var(g, "CameraOffset", False, 1100, 340)
grv = pcm_call(g, "/Script/Engine.KismetMathLibrary", "GreaterGreater_VectorRotator", 1320, 260)
des = pcm_call(g, "/Script/Engine.KismetMathLibrary", "Add_VectorVector", 1520, 200)
trad = pcm_var(g, "TraceRadius", False, 1520, 320)
mkarr = pcm_spawn(g, "NODE K2Node_MakeArray", 1320, 400)
strace = pcm_call(g, "/Script/Engine.KismetSystemLibrary", "SphereTraceSingle", 1740, 0, {"TraceChannel": "TraceTypeQuery1", "DrawDebugType": "None", "bIgnoreSelf": "true"})
bhit = pcm_call(g, "/Script/Engine.GameplayStatics", "BreakHitResult", 2000, 180)
selv = pcm_call(g, "/Script/Engine.KismetMathLibrary", "SelectVector", 2240, 180)
sfov = pcm_var(g, "SmoothedFOV", False, 2240, 320)

pcm_link(g, s_rot_i, "then", strace, "execute")
pcm_link(g, s_init_t, "then", strace, "execute")
pcm_link(g, coff, "CameraOffset", grv, "A")
pcm_link(g, sr_out, "SmoothedCamRot", grv, "B")
pcm_link(g, sp_out, "SmoothedPivot", des, "A")
pcm_link(g, grv, "ReturnValue", des, "B")
_mkarr_nd = GL.find_graph_node(pcm_bp, g, mkarr)
_mkarr_desc = GL.describe_node(_mkarr_nd, 200)
_arr_in = "[0]"
for _ln in _mkarr_desc.splitlines():
    if "PIN in " in _ln and "0" in _ln:
        _arr_in = _ln.split("PIN in ", 1)[1].split(" ", 1)[0]
        break
pcm_link(g, ent, "TargetActor", mkarr, _arr_in)
B.refresh_node(PCM_PATH, g, mkarr)
pcm_link(g, s_piv, "Output_Get", strace, "Start")
pcm_link(g, des, "ReturnValue", strace, "End")
pcm_link(g, trad, "TraceRadius", strace, "Radius")
pcm_link(g, mkarr, "Array", strace, "ActorsToIgnore")
pcm_link(g, strace, "OutHit", bhit, "Hit")
pcm_link(g, bhit, "Location", selv, "A")
pcm_link(g, des, "ReturnValue", selv, "B")
pcm_link(g, strace, "ReturnValue", selv, "bPickA")
pcm_link(g, strace, "then", ret, "execute")
pcm_link(g, selv, "ReturnValue", ret, "OutLoc")
pcm_link(g, sr_out, "SmoothedCamRot", ret, "OutRot")
pcm_link(g, sfov, "SmoothedFOV", ret, "OutFOV")

if not B.get_nodes_in_graph(PCM_PATH, "BlueprintUpdateCamera", 0, "", False):
    B.override_function(PCM_PATH, "BlueprintUpdateCamera")
if B.get_nodes_in_graph(PCM_PATH, "BlueprintUpdateCamera", 0, "", False):
    unreal.BlueprintEditorLibrary.compile_blueprint(pcm_bp)
    ov_g = "BlueprintUpdateCamera"
    for _n in list(B.get_nodes_in_graph(PCM_PATH, ov_g, 0, "", False) or []):
        if "FunctionEntry" not in str(_n.node_type) and "FunctionResult" not in str(_n.node_type):
            B.delete_node(PCM_PATH, ov_g, str(_n.node_id))
    ov_ent = pcm_entry(ov_g)
    ov_ret = pcm_ret(ov_g)
    B.disconnect_pin(PCM_PATH, ov_g, ov_ent, "then")
    ov_dt = pcm_call(ov_g, "/Script/Engine.GameplayStatics", "GetWorldDeltaSeconds", -260, 140)
    ov_csc = pcm_call(ov_g, "", "ComputeSmoothCamera", 20, 0)
    pcm_link(ov_g, ov_ent, "then", ov_csc, "execute")
    pcm_link(ov_g, ov_ent, "CameraTarget", ov_csc, "TargetActor")
    pcm_link(ov_g, ov_dt, "ReturnValue", ov_csc, "DeltaTime")
    pcm_link(ov_g, ov_csc, "then", ov_ret, "execute")
    pcm_link(ov_g, ov_csc, "OutLoc", ov_ret, "NewCameraLocation")
    pcm_link(ov_g, ov_csc, "OutRot", ov_ret, "NewCameraRotation")
    pcm_link(ov_g, ov_csc, "OutFOV", ov_ret, "NewCameraFOV")
    B.set_node_pin_value(PCM_PATH, ov_g, ov_ret, "ReturnValue", "true")

pcm_cdo = unreal.get_default_object(pcm_bp.generated_class())
pcm_cdo.set_editor_property("view_pitch_min", -75.0)
pcm_cdo.set_editor_property("view_pitch_max", 75.0)
pcm_cdo.set_editor_property("RotLagSpeed", 20.0)

pcm_rep = json.loads(GL.compile_blueprint_with_report_to_json(PCM_PATH))
if not pcm_rep.get("ok"):
    raise RuntimeError(f"PCM_DistilledALS compile failed: {pcm_rep}")
EA.save_asset(PCM_PATH, only_if_is_dirty=False)

# ==============================================================================
# PART 2: BP_DistilledALS (100% engine-native /Script/Engine.Character)
# ==============================================================================
# Safe reuse if BP_DistilledALS already in memory from an aborted run
if EA.does_asset_exist(BP_PATH):
    bp = unreal.load_asset(BP_PATH)
    for _g in ("UpdateLocomotion", "SetOverlayState", "TryMantle", "ToggleRagdoll", "TriggerRoll"):
        _kept_res = False
        for _n in list(B.get_nodes_in_graph(BP_PATH, _g, 0, "", False) or []):
            _nt_b = str(_n.node_type)
            _nid_b = str(_n.node_id)
            if "FunctionEntry" in _nt_b:
                B.disconnect_pin(BP_PATH, _g, _nid_b, "then")
            elif "FunctionResult" in _nt_b and not _kept_res:
                _kept_res = True
                for _dp in ("execute", "bStarted", "ReturnValue"):
                    try:
                        B.disconnect_pin(BP_PATH, _g, _nid_b, _dp)
                    except Exception:
                        pass
            else:
                B.delete_node(BP_PATH, _g, _nid_b)
    _kept_bp, _kept_tk = False, False
    for _n in list(B.get_nodes_in_graph(BP_PATH, "EventGraph", 0, "", False) or []):
        _nt = str(_n.node_title)
        _ny = str(_n.node_type)
        if ("BeginPlay" in _nt or "BeginPlay" in _ny) and not _kept_bp:
            _kept_bp = True
            B.disconnect_pin(BP_PATH, "EventGraph", str(_n.node_id), "then")
        elif ("Tick" in _nt or "Tick" in _ny) and "Input" not in _ny and not _kept_tk:
            _kept_tk = True
            B.disconnect_pin(BP_PATH, "EventGraph", str(_n.node_id), "then")
        else:
            B.delete_node(BP_PATH, "EventGraph", str(_n.node_id))
else:
    jcall(GC.create_blueprint_asset, {
        "package_path": TARGET_ROOT,
        "asset_name": BP_NAME,
        "blueprint_type": "Blueprint",
        "parent_class": "/Script/Engine.Character",
        "target_path": BP_PATH,
        "dry_run": False,
    })
    bp = unreal.load_asset(BP_PATH)
    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    EA.save_asset(BP_PATH, only_if_is_dirty=False)
    bp = unreal.load_asset(BP_PATH)
link, call_fn, vnode, spawn_key, add_key, entry_id, return_id, find_ev = mk_helpers(BP_PATH)

# SCS Components: SpringArm -> Camera, HeldSkeletalMesh, HeldStaticMesh (idempotent + persisted!)
_existing_scs = {str(c.component_name) for c in (B.list_components(BP_PATH) or [])}
for _nm, _cls, _par in [
    ("SpringArm", "/Script/Engine.SpringArmComponent", None),
    ("Camera", "/Script/Engine.CameraComponent", "SpringArm"),
    ("HeldSkeletalMesh", "/Script/Engine.SkeletalMeshComponent", "Mesh"),
    ("HeldStaticMesh", "/Script/Engine.StaticMeshComponent", "Mesh"),
]:
    if _nm not in _existing_scs:
        _pay = {"blueprint": BP_PATH, "name": _nm, "component_class": _cls, "target_path": BP_PATH, "dry_run": False}
        if _par:
            _pay["parent"] = _par
        jcall(GC.manage_scs_components, _pay)
unreal.BlueprintEditorLibrary.compile_blueprint(bp)
EA.save_asset(BP_PATH, only_if_is_dirty=False)

BP_VARS = [
    {"name": "bMoveF", "type": "bool", "default": "false"},
    {"name": "bMoveB", "type": "bool", "default": "false"},
    {"name": "bMoveL", "type": "bool", "default": "false"},
    {"name": "bMoveR", "type": "bool", "default": "false"},
    {"name": "bWantsSprint", "type": "bool", "default": "false"},
    {"name": "bWantsWalk", "type": "bool", "default": "false"},
    {"name": "bWantsAim", "type": "bool", "default": "false"},
    {"name": "bIsSliding", "type": "bool", "default": "false"},
    {"name": "bIsMantling", "type": "bool", "default": "false"},
    {"name": "bBaseLayerBlendOutRequested", "type": "bool", "default": "false"},
    {"name": "bIsRagdoll", "type": "bool", "default": "false"},
    {"name": "bIsRolling", "type": "bool", "default": "false"},
    {"name": "bIsGettingUp", "type": "bool", "default": "false"},
    {"name": "bRagdollFaceUp", "type": "bool", "default": "false"},
    {"name": "bJumped", "type": "bool", "default": "false"},
    {"name": "TargetRagdollLocation", "type": "vector", "default": "0,0,0"},
    {"name": "TargetRagdollRotation", "type": "rotator", "default": "0,0,0"},
    {"name": "RagdollOnGround", "type": "bool", "default": "false"},
    {"name": "LastRagdollVelocity", "type": "vector", "default": "0,0,0"},
    {"name": "OverlayIndex", "type": "int", "default": "0"},
    {"name": "GaitTarget", "type": "double", "default": "2.0"},
    {"name": "WalkSpeed", "type": "double", "default": str(MV["walk_speed"])},
    {"name": "RunSpeed", "type": "double", "default": str(MV["run_speed"])},
    {"name": "SprintSpeed", "type": "double", "default": str(MV["sprint_speed"])},
    {"name": "CrouchSpeed", "type": "double", "default": str(MV["crouch_speed"])},
    {"name": "bTurningInPlace", "type": "bool", "default": "false"},
    {"name": "MantleElapsed", "type": "double", "default": "0.0"},
    {"name": "MantleDuration", "type": "double", "default": "1.0"},
    {"name": "MantleStartLoc", "type": "vector"},
    {"name": "MantleApexLoc", "type": "vector"},
    {"name": "MantleAnimStartLoc", "type": "vector"},
    {"name": "MantleTargetLoc", "type": "vector"},
    {"name": "MantleStartRot", "type": "rotator"},
    {"name": "MantleTargetRot", "type": "rotator"},
    {"name": "MantleStartPos", "type": "double", "default": "0.0"},
    {"name": "MantlePlayRate", "type": "double", "default": "1.0"},
    {"name": "MantleIsHigh", "type": "bool", "default": "false"},
    {"name": "MantleHitActor", "type": "/Script/Engine.Actor"},
    {"name": "ActionTimer", "type": "double", "default": "0.0"},
    {"name": "ActionDuration", "type": "double", "default": "0.0"},
    {"name": "CachedDelta", "type": "double", "default": "0.016667"},
    {"name": "AM_Roll", "type": "/Script/Engine.AnimMontage"},
    {"name": "AM_Mantle_1m_RH", "type": "/Script/Engine.AnimMontage"},
    {"name": "AM_Mantle_2m", "type": "/Script/Engine.AnimMontage"},
    {"name": "AM_GetUp_Front", "type": "/Script/Engine.AnimMontage"},
    {"name": "AM_GetUp_Back", "type": "/Script/Engine.AnimMontage"},
    {"name": "Mesh_M4A1", "type": "/Script/Engine.SkeletalMesh"},
    {"name": "Mesh_M9", "type": "/Script/Engine.SkeletalMesh"},
    {"name": "Mesh_Bow", "type": "/Script/Engine.SkeletalMesh"},
    {"name": "Mesh_Torch", "type": "/Script/Engine.StaticMesh"},
    {"name": "Mesh_Binoculars", "type": "/Script/Engine.StaticMesh"},
    {"name": "Mesh_Box", "type": "/Script/Engine.StaticMesh"},
    {"name": "Mesh_Barrel", "type": "/Script/Engine.StaticMesh"},
]
jcall(GC.manage_blueprint_variables, {"blueprint": BP_PATH, "target_path": BP_PATH, "variables": BP_VARS, "dry_run": False})

for fn_name in ("UpdateLocomotion", "SetOverlayState", "TryMantle", "ToggleRagdoll", "TriggerRoll"):
    if not B.get_nodes_in_graph(BP_PATH, fn_name, 0, "", False):
        B.create_function_graph(BP_PATH, fn_name)
def _add_p_once(fn_n, p_n, p_t, p_o):
    _ep = {str(p.parameter_name) for p in (B.get_function_parameters(BP_PATH, fn_n) or [])}
    if p_n not in _ep:
        B.add_function_parameter(BP_PATH, fn_n, p_n, p_t, p_o)
_add_p_once("UpdateLocomotion", "DeltaTime", "double", False)
_add_p_once("SetOverlayState", "NewIndex", "int", False)
_add_p_once("TryMantle", "bStarted", "bool", True)
unreal.BlueprintEditorLibrary.compile_blueprint(bp)

# Configure CDO defaults (ALSV4 AnimMan metrics!)
cdo = unreal.get_default_object(bp.generated_class())
cdo.set_editor_property("use_controller_rotation_yaw", False)
cap = cdo.get_editor_property("capsule_component")
cap.set_editor_property("capsule_half_height", 90.0)
cap.set_editor_property("capsule_radius", 30.0)
mesh = cdo.get_editor_property("mesh")
abp = unreal.load_asset(ABP_PATH)
mesh.set_editor_property("skeletal_mesh_asset", unreal.load_asset(MESH_PATH))
if STAGE1.get("physics_asset_path"):
    _pa_obj = unreal.load_asset(STAGE1["physics_asset_path"])
    if _pa_obj:
        mesh.set_editor_property("physics_asset_override", _pa_obj)
mesh.set_editor_property("anim_class", abp.generated_class())
mesh.set_editor_property("relative_location", unreal.Vector(0.0, 0.0, -90.0))
mesh.set_editor_property("relative_rotation", unreal.Rotator(pitch=0.0, yaw=-90.0, roll=0.0))
mesh.set_editor_property("visibility_based_anim_tick_option", unreal.VisibilityBasedAnimTickOption.ALWAYS_TICK_POSE_AND_REFRESH_BONES)
try:
    mesh.set_editor_property("physics_transform_update_mode", unreal.PhysicsTransformUpdateMode.COMPONENT_TRANSFORM_IS_KINEMATIC)
except Exception:
    pass
try:
    mesh.set_editor_property("update_joints_from_animation", True)
except Exception:
    pass

cmc = cdo.get_editor_property("character_movement")
cmc.set_editor_property("max_walk_speed", float(MV["run_speed"]))
cmc.set_editor_property("max_walk_speed_crouched", float(MV["crouch_speed"]))
cmc.set_editor_property("max_acceleration", float(MV["max_acceleration_run"]))
cmc.set_editor_property("braking_deceleration_walking", float(MV["braking_deceleration_walking"]))
cmc.set_editor_property("braking_friction_factor", float(MV["braking_friction_factor"]))
cmc.set_editor_property("use_separate_braking_friction", False)
cmc.set_editor_property("ground_friction", float(MV["ground_friction"]))
cmc.set_editor_property("jump_z_velocity", float(MV["jump_z_velocity"]))
cmc.set_editor_property("air_control", float(MV["air_control"]))
cmc.set_walkable_floor_z(float(MV["walkable_floor_z"]))
cmc.set_editor_property("walkable_floor_angle", 45.0)
cmc.set_editor_property("max_step_height", 60.0)
cmc.set_editor_property("crouched_half_height", 60.0)
cmc.set_editor_property("can_walk_off_ledges_when_crouching", True)
cmc.set_editor_property("orient_rotation_to_movement", False)
cmc.set_editor_property("rotation_rate", unreal.Rotator(pitch=0.0, yaw=float(MV["rotation_rate_yaw"]), roll=0.0))
nav_props = cmc.get_editor_property("nav_agent_props")
nav_props.set_editor_property("can_crouch", True)
cmc.set_editor_property("nav_agent_props", nav_props)

# Assign Montage & Prop mesh defaults
for vname, mpath in (
    ("AM_Roll", MONT["Roll"]),
    ("AM_Mantle_1m_RH", MONT["Mantle_1m_RH"]),
    ("AM_Mantle_2m", MONT["Mantle_2m"]),
    ("AM_GetUp_Front", MONT["GetUp_Front"]),
    ("AM_GetUp_Back", MONT["GetUp_Back"]),
):
    _m_obj = unreal.load_asset(mpath)
    if _m_obj and vname in ("AM_GetUp_Front", "AM_GetUp_Back"):
        _bi = _m_obj.get_editor_property("blend_in")
        _bi.set_editor_property("blend_time", 0.52)
        _m_obj.set_editor_property("blend_in", _bi)
        EA.save_asset(mpath, only_if_is_dirty=False)
    cdo.set_editor_property(vname, _m_obj)
for k, ppath in PROPS.items():
    cdo.set_editor_property(f"Mesh_{k}", unreal.load_asset(ppath))

# Configure SpringArm & Camera defaults via BlueprintService.set_component_property (SCS-safe!)
B.set_component_property(BP_PATH, "SpringArm", "TargetArmLength", "325.0")
B.set_component_property(BP_PATH, "SpringArm", "SocketOffset", "(X=0.0,Y=55.0,Z=40.0)")
B.set_component_property(BP_PATH, "SpringArm", "bUsePawnControlRotation", "true")
B.set_component_property(BP_PATH, "SpringArm", "bInheritPitch", "true")
B.set_component_property(BP_PATH, "SpringArm", "bInheritYaw", "true")
B.set_component_property(BP_PATH, "SpringArm", "bInheritRoll", "false")
B.set_component_property(BP_PATH, "SpringArm", "bDoCollisionTest", "true")
B.set_component_property(BP_PATH, "SpringArm", "bEnableCameraLag", "true")
B.set_component_property(BP_PATH, "SpringArm", "CameraLagSpeed", "8.0")
B.set_component_property(BP_PATH, "SpringArm", "bEnableCameraRotationLag", "true")
B.set_component_property(BP_PATH, "SpringArm", "CameraRotationLagSpeed", "75.0")
B.set_component_property(BP_PATH, "Camera", "bUsePawnControlRotation", "false")
B.set_component_property(BP_PATH, "Camera", "RelativeLocation", "(X=0.0,Y=0.0,Z=0.0)")
B.set_component_property(BP_PATH, "Camera", "RelativeRotation", "(Pitch=0.0,Yaw=0.0,Roll=0.0)")
for _hcomp in ("HeldSkeletalMesh", "HeldStaticMesh"):
    jcall(GC.manage_scs_components, {
        "blueprint": BP_PATH, "name": _hcomp, "attach_socket": "hand_r",
        "target_path": BP_PATH, "dry_run": False,
    })
    B.set_component_property(BP_PATH, _hcomp, "CollisionEnabled", "NoCollision")

# --- Wire Function 1: UpdateLocomotion(DeltaTime)
g = "UpdateLocomotion"
ent = entry_id(g)
s_dt = vnode(g, "CachedDelta", True, -420, 0)
link(g, ent, "then", s_dt, "execute")
link(g, ent, "DeltaTime", s_dt, "CachedDelta")

# 1a. Compute GaitTarget, CanSprint forward check, & CMC.MaxWalkSpeed / MaxAcceleration (unless sliding!)
g_cmc = vnode(g, "CharacterMovement", False, -200, 140, class_path="/Script/Engine.Character")
g_ws = vnode(g, "bWantsSprint", False, -420, 180)
g_ww = vnode(g, "bWantsWalk", False, -420, 260)
g_cr = vnode(g, "bIsCrouched", False, -420, 340, class_path="/Script/Engine.Character")
g_wsp = vnode(g, "WalkSpeed", False, -200, 220)
g_rsp = vnode(g, "RunSpeed", False, -200, 300)
g_ssp = vnode(g, "SprintSpeed", False, -200, 380)

# CanSprint forward alignment: bWantsSprint && (Dot2D(Normal2D(InputOrAccel), Forward2D) > 0.6428)
cs_pend = call_fn(g, "/Script/Engine.Pawn", "GetPendingMovementInputVector", -620, 440)
cs_acc = call_fn(g, "/Script/Engine.CharacterMovementComponent", "GetCurrentAcceleration", -620, 520)
cs_psz = call_fn(g, "/Script/Engine.KismetMathLibrary", "VSizeXY", -440, 440)
cs_hpi = call_fn(g, "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", -280, 440, {"B": "0.01"})
cs_dir = call_fn(g, "/Script/Engine.KismetMathLibrary", "SelectVector", -120, 460)
cs_fwd = call_fn(g, "/Script/Engine.Actor", "GetActorForwardVector", -440, 580)
cs_d2d = call_fn(g, "/Script/Engine.KismetMathLibrary", "Conv_VectorToVector2D", 40, 460)
cs_f2d = call_fn(g, "/Script/Engine.KismetMathLibrary", "Conv_VectorToVector2D", -240, 580)
cs_nd2 = call_fn(g, "/Script/Engine.KismetMathLibrary", "Normal2D", 180, 460)
cs_nf2 = call_fn(g, "/Script/Engine.KismetMathLibrary", "Normal2D", -80, 580)
cs_dot = call_fn(g, "/Script/Engine.KismetMathLibrary", "DotProduct2D", 340, 520)
cs_fwdok = call_fn(g, "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 480, 520, {"B": "0.6428"})
and_cansp = call_fn(g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 620, 440)
link(g, g_cmc, "CharacterMovement", cs_acc, "self")
link(g, cs_pend, "ReturnValue", cs_psz, "A")
link(g, cs_psz, "ReturnValue", cs_hpi, "A")
link(g, cs_hpi, "ReturnValue", cs_dir, "bPickA")
link(g, cs_pend, "ReturnValue", cs_dir, "A")
link(g, cs_acc, "ReturnValue", cs_dir, "B")
link(g, cs_dir, "ReturnValue", cs_d2d, "InVector")
link(g, cs_fwd, "ReturnValue", cs_f2d, "InVector")
link(g, cs_d2d, "ReturnValue", cs_nd2, "A")
link(g, cs_f2d, "ReturnValue", cs_nf2, "A")
link(g, cs_nd2, "ReturnValue", cs_dot, "A")
link(g, cs_nf2, "ReturnValue", cs_dot, "B")
link(g, cs_dot, "ReturnValue", cs_fwdok, "A")
link(g, g_ws, "bWantsSprint", and_cansp, "A")
link(g, cs_fwdok, "ReturnValue", and_cansp, "B")

# Select walk/run then sprint, then respect bIsSliding (zero accel while sliding so character coasts/decelerates!)
sel_wr = call_fn(g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 0, 220)
sel_wrs = call_fn(g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 180, 220)
sel_g1 = call_fn(g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 0, 360, {"A": "1.0", "B": "2.0"})
sel_g2 = call_fn(g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 180, 360, {"A": "3.0"})
s_gt = vnode(g, "GaitTarget", True, 360, 0)
g_sl_sp = vnode(g, "bIsSliding", False, 360, 140)
br_not_sl = spawn_key(g, "NODE K2Node_IfThenElse", 520, 0)
s_mws = vnode(g, "MaxWalkSpeed", True, 680, -80, class_path="/Script/Engine.CharacterMovementComponent")
s_acc_n = vnode(g, "MaxAcceleration", True, 680, 20, class_path="/Script/Engine.CharacterMovementComponent")
s_bdec_n = vnode(g, "BrakingDecelerationWalking", True, 880, 20, class_path="/Script/Engine.CharacterMovementComponent")
s_gf_n = vnode(g, "GroundFriction", True, 1080, 20, class_path="/Script/Engine.CharacterMovementComponent")
s_acc_sl = vnode(g, "MaxAcceleration", True, 680, 120, {"MaxAcceleration": "0.0"}, class_path="/Script/Engine.CharacterMovementComponent")

# NormalMovement CurveVector mapped by VSizeXY(Velocity):
#   0..175 -> (2000, 1500, 5.0), 375 -> (2000, 1250, 4.0), 512.5 -> (750, 875, 2.25), 650 -> (750, 500, 0.5)
nm_vel = call_fn(g, "/Script/Engine.Actor", "GetVelocity", 420, 260)
nm_spd = call_fn(g, "/Script/Engine.KismetMathLibrary", "VSizeXY", 560, 260)
nm_le375 = call_fn(g, "/Script/Engine.KismetMathLibrary", "LessEqual_DoubleDouble", 700, 260, {"B": "375.0"})
nm_acc_hi = call_fn(g, "/Script/Engine.KismetMathLibrary", "MapRangeClamped", 700, 340, {"InRangeA": "375.0", "InRangeB": "512.5", "OutRangeA": "1200.0", "OutRangeB": "500.0"})
nm_acc_sel = call_fn(g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 880, 280, {"A": "1200.0"})
nm_bd_lo = call_fn(g, "/Script/Engine.KismetMathLibrary", "MapRangeClamped", 700, 420, {"InRangeA": "175.0", "InRangeB": "375.0", "OutRangeA": "1500.0", "OutRangeB": "1250.0"})
nm_bd_hi = call_fn(g, "/Script/Engine.KismetMathLibrary", "MapRangeClamped", 700, 500, {"InRangeA": "375.0", "InRangeB": "650.0", "OutRangeA": "1250.0", "OutRangeB": "500.0"})
nm_bd_sel = call_fn(g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 880, 420)
nm_gf_lo = call_fn(g, "/Script/Engine.KismetMathLibrary", "MapRangeClamped", 700, 580, {"InRangeA": "175.0", "InRangeB": "375.0", "OutRangeA": "5.0", "OutRangeB": "4.0"})
nm_gf_hi = call_fn(g, "/Script/Engine.KismetMathLibrary", "MapRangeClamped", 700, 660, {"InRangeA": "375.0", "InRangeB": "650.0", "OutRangeA": "4.0", "OutRangeB": "0.5"})
nm_gf_sel = call_fn(g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 880, 580)
link(g, nm_vel, "ReturnValue", nm_spd, "A")
link(g, nm_spd, "ReturnValue", nm_le375, "A")
link(g, nm_spd, "ReturnValue", nm_acc_hi, "Value")
link(g, nm_le375, "ReturnValue", nm_acc_sel, "bPickA")
link(g, nm_acc_hi, "ReturnValue", nm_acc_sel, "B")
link(g, nm_spd, "ReturnValue", nm_bd_lo, "Value")
link(g, nm_spd, "ReturnValue", nm_bd_hi, "Value")
link(g, nm_le375, "ReturnValue", nm_bd_sel, "bPickA")
link(g, nm_bd_lo, "ReturnValue", nm_bd_sel, "A")
link(g, nm_bd_hi, "ReturnValue", nm_bd_sel, "B")
link(g, nm_spd, "ReturnValue", nm_gf_lo, "Value")
link(g, nm_spd, "ReturnValue", nm_gf_hi, "Value")
link(g, nm_le375, "ReturnValue", nm_gf_sel, "bPickA")
link(g, nm_gf_lo, "ReturnValue", nm_gf_sel, "A")
link(g, nm_gf_hi, "ReturnValue", nm_gf_sel, "B")

link(g, g_ww, "bWantsWalk", sel_wr, "bPickA")
link(g, g_wsp, "WalkSpeed", sel_wr, "A")
link(g, g_rsp, "RunSpeed", sel_wr, "B")
link(g, and_cansp, "ReturnValue", sel_wrs, "bPickA")
link(g, g_ssp, "SprintSpeed", sel_wrs, "A")
link(g, sel_wr, "ReturnValue", sel_wrs, "B")
link(g, g_ww, "bWantsWalk", sel_g1, "bPickA")
link(g, and_cansp, "ReturnValue", sel_g2, "bPickA")
link(g, sel_g1, "ReturnValue", sel_g2, "B")
# Update PCM_DistilledALS PivotLagSpeed dynamically (3.0 HighMantle, 5.0 LowMantle, 15.0 Grounded — ALS_PlayerCameraBehavior parity!)
pcm_get = call_fn(g, "/Script/Engine.GameplayStatics", "GetPlayerCameraManager", 180, -140, {"PlayerIndex": "0"})
pcm_cst = spawn_key(g, "SPAWN K2Node_DynamicCast|Cast To PCM_DistilledALS", 400, -140)
pcm_mn = vnode(g, "bIsMantling", False, 180, -240)
pcm_mhi = vnode(g, "MantleIsHigh", False, 180, -300)
pcm_sel_hl = call_fn(g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 400, -260, {"A": "3.0", "B": "5.0"})
pcm_sel_pl = call_fn(g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 580, -240, {"B": "15.0"})
pcm_set_pl = vnode(g, "PivotLagSpeed", True, 660, -140, class_path=f"{PCM_PATH}.PCM_DistilledALS_C")
link(g, s_dt, "then", pcm_cst, "execute")
link(g, pcm_get, "ReturnValue", pcm_cst, "Object")
B.refresh_node(BP_PATH, g, pcm_cst)
_nd_pc = GL.find_graph_node(bp, g, pcm_cst)
if _nd_pc:
    GL.reconstruct_node(_nd_pc)
_pcm_as = next((str(p.pin_name) for p in (B.get_node_pins(BP_PATH, g, pcm_cst) or []) if not p.is_input and str(p.pin_name).startswith("As")), "AsPCM Distilled ALS")
link(g, pcm_mhi, "MantleIsHigh", pcm_sel_hl, "bPickA")
link(g, pcm_mn, "bIsMantling", pcm_sel_pl, "bPickA")
link(g, pcm_sel_hl, "ReturnValue", pcm_sel_pl, "A")
link(g, pcm_cst, "then", pcm_set_pl, "execute")
link(g, pcm_cst, _pcm_as, pcm_set_pl, "self")
link(g, pcm_sel_pl, "ReturnValue", pcm_set_pl, "PivotLagSpeed")
link(g, pcm_set_pl, "then", s_gt, "execute")
link(g, pcm_cst, "CastFailed", s_gt, "execute")
link(g, sel_g2, "ReturnValue", s_gt, "GaitTarget")
link(g, s_gt, "then", br_not_sl, "execute")
link(g, g_sl_sp, "bIsSliding", br_not_sl, "Condition")
link(g, br_not_sl, "else", s_mws, "execute")
link(g, g_cmc, "CharacterMovement", s_mws, "self")
link(g, sel_wrs, "ReturnValue", s_mws, "MaxWalkSpeed")
link(g, s_mws, "then", s_acc_n, "execute")
link(g, g_cmc, "CharacterMovement", s_acc_n, "self")
link(g, nm_acc_sel, "ReturnValue", s_acc_n, "MaxAcceleration")
link(g, s_acc_n, "then", s_bdec_n, "execute")
link(g, g_cmc, "CharacterMovement", s_bdec_n, "self")
link(g, nm_bd_sel, "ReturnValue", s_bdec_n, "BrakingDecelerationWalking")
link(g, s_bdec_n, "then", s_gf_n, "execute")
link(g, g_cmc, "CharacterMovement", s_gf_n, "self")
link(g, nm_gf_sel, "ReturnValue", s_gf_n, "GroundFriction")
link(g, br_not_sl, "then", s_acc_sl, "execute")
link(g, g_cmc, "CharacterMovement", s_acc_sl, "self")

# 1b. Handle Mantle using exact ALS_UE58 CurveVector (Mantle_1m / Mantle_2m) PositionAlpha + XY/ZCorrectionAlpha!
g_mn = vnode(g, "bIsMantling", False, 580, 140)
br_mn = spawn_key(g, "NODE K2Node_IfThenElse", 820, 0)
g_me = vnode(g, "MantleElapsed", False, 820, 180)
add_me = call_fn(g, "/Script/Engine.KismetMathLibrary", "Add_DoubleDouble", 980, 180)
s_me = vnode(g, "MantleElapsed", True, 1140, -140)
g_md = vnode(g, "MantleDuration", False, 1140, 120)
g_msp = vnode(g, "MantleStartPos", False, 1140, 200)
g_mpr = vnode(g, "MantlePlayRate", False, 1140, 260)
g_mhi = vnode(g, "MantleIsHigh", False, 1140, 320)
mul_mp = call_fn(g, "/Script/Engine.KismetMathLibrary", "Multiply_DoubleDouble", 1320, 180)
add_tc = call_fn(g, "/Script/Engine.KismetMathLibrary", "Add_DoubleDouble", 1480, 180)

def _wire_smoothstep(y_off, hi_a, hi_b, lo_a, lo_b):
    sa = call_fn(g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 1360, y_off, {"A": str(hi_a), "B": str(lo_a)})
    sb = call_fn(g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 1360, y_off + 80, {"A": str(hi_b), "B": str(lo_b)})
    mr = call_fn(g, "/Script/Engine.KismetMathLibrary", "MapRangeClamped", 1560, y_off, {"OutRangeA": "0.0", "OutRangeB": "1.0"})
    m2 = call_fn(g, "/Script/Engine.KismetMathLibrary", "Multiply_DoubleDouble", 1740, y_off)
    m2t = call_fn(g, "/Script/Engine.KismetMathLibrary", "Multiply_DoubleDouble", 1740, y_off + 60, {"A": "2.0"})
    s3 = call_fn(g, "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 1880, y_off + 60, {"A": "3.0"})
    ss = call_fn(g, "/Script/Engine.KismetMathLibrary", "Multiply_DoubleDouble", 2040, y_off)
    link(g, g_mhi, "MantleIsHigh", sa, "bPickA")
    link(g, g_mhi, "MantleIsHigh", sb, "bPickA")
    link(g, add_tc, "ReturnValue", mr, "Value")
    link(g, sa, "ReturnValue", mr, "InRangeA")
    link(g, sb, "ReturnValue", mr, "InRangeB")
    link(g, mr, "ReturnValue", m2, "A")
    link(g, mr, "ReturnValue", m2, "B")
    link(g, mr, "ReturnValue", m2t, "B")
    link(g, m2t, "ReturnValue", s3, "B")
    link(g, m2, "ReturnValue", ss, "A")
    link(g, s3, "ReturnValue", ss, "B")
    return ss

# MantleUpdate smoothsteps: synchronize 2m Z and XY progression matching ALS_UE58 Mantle_2m PositionAlpha (0.333..1.00) and Mantle_1m Z (0.35..0.73)!
ss_xy = _wire_smoothstep(380, 0.00, 0.30, 0.12, 0.44)
ss_z = _wire_smoothstep(560, 0.19, 0.51, 0.38, 0.72)
ss_z_pos = _wire_smoothstep(740, 0.32, 0.98, 0.35, 0.72)
ss_xy_pos = _wire_smoothstep(920, 0.40, 1.02, 0.56, 0.86)

g_ms = vnode(g, "MantleStartLoc", False, 1640, 160)
g_mas = vnode(g, "MantleAnimStartLoc", False, 1640, 220)
g_mt = vnode(g, "MantleTargetLoc", False, 1640, 280)
g_msr = vnode(g, "MantleStartRot", False, 1640, 330)
g_mtr = vnode(g, "MantleTargetRot", False, 1640, 370)
vlrp_xy = call_fn(g, "/Script/Engine.KismetMathLibrary", "VLerp", 2200, 120)
brk_xy = call_fn(g, "/Script/Engine.KismetMathLibrary", "BreakVector", 2360, 120)
brk_ms = call_fn(g, "/Script/Engine.KismetMathLibrary", "BreakVector", 2200, 240)
brk_mas = call_fn(g, "/Script/Engine.KismetMathLibrary", "BreakVector", 2200, 300)
lerp_z = call_fn(g, "/Script/Engine.KismetMathLibrary", "Lerp", 2360, 240)
mk_ist = call_fn(g, "/Script/Engine.KismetMathLibrary", "MakeVector", 2520, 160)
vlrp_pos_xy = call_fn(g, "/Script/Engine.KismetMathLibrary", "VLerp", 2680, 120)
brk_pxy = call_fn(g, "/Script/Engine.KismetMathLibrary", "BreakVector", 2820, 120)
brk_ist = call_fn(g, "/Script/Engine.KismetMathLibrary", "BreakVector", 2680, 240)
brk_mt = call_fn(g, "/Script/Engine.KismetMathLibrary", "BreakVector", 2680, 300)
lerp_pz = call_fn(g, "/Script/Engine.KismetMathLibrary", "Lerp", 2820, 240)
vlrp_pos = call_fn(g, "/Script/Engine.KismetMathLibrary", "MakeVector", 2960, 160)
rlrp_m = call_fn(g, "/Script/Engine.KismetMathLibrary", "RLerp", 2680, 380, {"bShortestPath": "true"})
set_loc = call_fn(g, "/Script/Engine.Actor", "K2_SetActorLocationAndRotation", 3120, -140, {"bSweep": "false", "bTeleport": "true"})
ge_m = call_fn(g, "/Script/Engine.KismetMathLibrary", "GreaterEqual_DoubleDouble", 3120, 120)
br_md = spawn_key(g, "NODE K2Node_IfThenElse", 3320, -140)
s_mn_f = vnode(g, "bIsMantling", True, 3540, -140, {"bIsMantling": "false"})
stop_m = call_fn(g, "/Script/Engine.MovementComponent", "StopMovementImmediately", 3650, -140)
set_walk = call_fn(g, "/Script/Engine.CharacterMovementComponent", "SetMovementMode", 3780, -140, {"NewMovementMode": "MOVE_Walking"})
g_cap_m = vnode(g, "CapsuleComponent", False, 3780, 40, class_path="/Script/Engine.Character")
set_ce = call_fn(g, "/Script/Engine.PrimitiveComponent", "SetCollisionEnabled", 4020, -140, {"NewType": "QueryAndPhysics"})
me_msh = vnode(g, "Mesh", False, 4020, 120, class_path="/Script/Engine.Character")
me_ai = call_fn(g, "/Script/Engine.SkeletalMeshComponent", "GetAnimInstance", 4180, 120)
me_stop_flag = vnode(g, "bBaseLayerBlendOutRequested", True, 4160, -140, {"bBaseLayerBlendOutRequested": "true"})
me_stop = call_fn(g, "/Script/Engine.AnimInstance", "Montage_Stop", 4280, -140, {"InBlendOutTime": "0.06"})
# Stop lingering BaseLayer mantle montage ONCE if character walks off ledge or starts moving on top after mantle ends!
bl_is_fall = call_fn(g, "/Script/Engine.NavMovementComponent", "IsFalling", 600, 420)
bl_vel = call_fn(g, "/Script/Engine.Actor", "GetVelocity", 460, 360)
bl_spd = call_fn(g, "/Script/Engine.KismetMathLibrary", "VSizeXY", 600, 360)
bl_mv = call_fn(g, "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 740, 360, {"B": "5.0"})
bl_or_fm = call_fn(g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 880, 380)
bl_g_mn = vnode(g, "bIsMantling", False, 600, 480)
bl_g_rl = vnode(g, "bIsRolling", False, 600, 540)
bl_g_gu = vnode(g, "bIsGettingUp", False, 600, 600)
bl_g_bor = vnode(g, "bBaseLayerBlendOutRequested", False, 600, 660)
bl_n_mn = call_fn(g, "/Script/Engine.KismetMathLibrary", "Not_PreBool", 740, 480)
bl_n_rl = call_fn(g, "/Script/Engine.KismetMathLibrary", "Not_PreBool", 740, 540)
bl_n_gu = call_fn(g, "/Script/Engine.KismetMathLibrary", "Not_PreBool", 740, 600)
bl_n_bor = call_fn(g, "/Script/Engine.KismetMathLibrary", "Not_PreBool", 740, 660)
bl_and0 = call_fn(g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 880, 440)
bl_and1 = call_fn(g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 880, 560)
bl_and2 = call_fn(g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 1020, 480)
bl_and_nb = call_fn(g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 1020, 620)
bl_msh = vnode(g, "Mesh", False, 600, 720)
bl_ai = call_fn(g, "/Script/Engine.SkeletalMeshComponent", "GetAnimInstance", 740, 720)
bl_isa = call_fn(g, "/Script/Engine.AnimInstance", "IsSlotActive", 880, 720, {"SlotNodeName": "BaseLayer"})
bl_and3 = call_fn(g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 1160, 520)
bl_br = spawn_key(g, "NODE K2Node_IfThenElse", 760, -240)
bl_set_bor = vnode(g, "bBaseLayerBlendOutRequested", True, 920, -240, {"bBaseLayerBlendOutRequested": "true"})
bl_stop = call_fn(g, "/Script/Engine.AnimInstance", "StopSlotAnimation", 1120, -240, {"InBlendOutTime": "0.06", "SlotNodeName": "BaseLayer"})
link(g, g_cmc, "CharacterMovement", bl_is_fall, "self")
link(g, bl_vel, "ReturnValue", bl_spd, "A")
link(g, bl_spd, "ReturnValue", bl_mv, "A")
link(g, bl_is_fall, "ReturnValue", bl_or_fm, "A")
link(g, bl_mv, "ReturnValue", bl_or_fm, "B")
link(g, bl_g_mn, "bIsMantling", bl_n_mn, "A")
link(g, bl_g_rl, "bIsRolling", bl_n_rl, "A")
link(g, bl_g_gu, "bIsGettingUp", bl_n_gu, "A")
link(g, bl_g_bor, "bBaseLayerBlendOutRequested", bl_n_bor, "A")
link(g, bl_or_fm, "ReturnValue", bl_and0, "A")
link(g, bl_n_mn, "ReturnValue", bl_and0, "B")
link(g, bl_n_rl, "ReturnValue", bl_and1, "A")
link(g, bl_n_gu, "ReturnValue", bl_and1, "B")
link(g, bl_and0, "ReturnValue", bl_and2, "A")
link(g, bl_and1, "ReturnValue", bl_and2, "B")
link(g, bl_and2, "ReturnValue", bl_and_nb, "A")
link(g, bl_n_bor, "ReturnValue", bl_and_nb, "B")
link(g, bl_msh, "Mesh", bl_ai, "self")
link(g, bl_ai, "ReturnValue", bl_isa, "self")
link(g, bl_and_nb, "ReturnValue", bl_and3, "A")
link(g, bl_isa, "ReturnValue", bl_and3, "B")
link(g, bl_and3, "ReturnValue", bl_br, "Condition")
link(g, bl_ai, "ReturnValue", bl_stop, "self")

link(g, s_gf_n, "then", bl_br, "execute")
link(g, s_acc_sl, "then", bl_br, "execute")
link(g, bl_br, "then", bl_set_bor, "execute")
link(g, bl_set_bor, "then", bl_stop, "execute")
link(g, bl_stop, "then", br_mn, "execute")
link(g, bl_br, "else", br_mn, "execute")
link(g, g_mn, "bIsMantling", br_mn, "Condition")
link(g, br_mn, "then", s_me, "execute")
link(g, g_me, "MantleElapsed", add_me, "A")
link(g, ent, "DeltaTime", add_me, "B")
link(g, add_me, "ReturnValue", s_me, "MantleElapsed")
link(g, s_me, "Output_Get", mul_mp, "A")
link(g, g_mpr, "MantlePlayRate", mul_mp, "B")
link(g, g_msp, "MantleStartPos", add_tc, "A")
link(g, mul_mp, "ReturnValue", add_tc, "B")
link(g, g_ms, "MantleStartLoc", vlrp_xy, "A")
link(g, g_mas, "MantleAnimStartLoc", vlrp_xy, "B")
link(g, ss_xy, "ReturnValue", vlrp_xy, "Alpha")
link(g, vlrp_xy, "ReturnValue", brk_xy, "InVec")
link(g, g_ms, "MantleStartLoc", brk_ms, "InVec")
link(g, g_mas, "MantleAnimStartLoc", brk_mas, "InVec")
link(g, brk_ms, "Z", lerp_z, "A")
link(g, brk_mas, "Z", lerp_z, "B")
link(g, ss_z, "ReturnValue", lerp_z, "Alpha")
link(g, brk_xy, "X", mk_ist, "X")
link(g, brk_xy, "Y", mk_ist, "Y")
link(g, lerp_z, "ReturnValue", mk_ist, "Z")
link(g, mk_ist, "ReturnValue", vlrp_pos_xy, "A")
link(g, g_mt, "MantleTargetLoc", vlrp_pos_xy, "B")
link(g, ss_xy_pos, "ReturnValue", vlrp_pos_xy, "Alpha")
link(g, vlrp_pos_xy, "ReturnValue", brk_pxy, "InVec")
link(g, mk_ist, "ReturnValue", brk_ist, "InVec")
link(g, g_mt, "MantleTargetLoc", brk_mt, "InVec")
link(g, brk_ist, "Z", lerp_pz, "A")
link(g, brk_mt, "Z", lerp_pz, "B")
link(g, ss_z_pos, "ReturnValue", lerp_pz, "Alpha")
link(g, brk_pxy, "X", vlrp_pos, "X")
link(g, brk_pxy, "Y", vlrp_pos, "Y")
link(g, lerp_pz, "ReturnValue", vlrp_pos, "Z")
link(g, g_msr, "MantleStartRot", rlrp_m, "A")
link(g, g_mtr, "MantleTargetRot", rlrp_m, "B")
link(g, ss_xy, "ReturnValue", rlrp_m, "Alpha")
link(g, s_me, "then", set_loc, "execute")
link(g, vlrp_pos, "ReturnValue", set_loc, "NewLocation")
link(g, rlrp_m, "ReturnValue", set_loc, "NewRotation")
link(g, s_me, "Output_Get", ge_m, "A")
link(g, g_md, "MantleDuration", ge_m, "B")
link(g, set_loc, "then", br_md, "execute")
link(g, ge_m, "ReturnValue", br_md, "Condition")
link(g, br_md, "then", s_mn_f, "execute")
link(g, s_mn_f, "then", stop_m, "execute")
link(g, g_cmc, "CharacterMovement", stop_m, "self")
link(g, stop_m, "then", set_walk, "execute")
link(g, g_cmc, "CharacterMovement", set_walk, "self")
link(g, set_walk, "then", set_ce, "execute")
link(g, g_cap_m, "CapsuleComponent", set_ce, "self")
link(g, set_ce, "then", me_stop_flag, "execute")
link(g, me_stop_flag, "then", me_stop, "execute")
link(g, me_msh, "Mesh", me_ai, "self")
link(g, me_ai, "ReturnValue", me_stop, "self")

# 1c. Smooth Actor Yaw Rotation + TurnInPlace hysteresis (>45 deg start, <4 deg stop) — blocked during Ragdoll/GetUp/Roll!
g_rg = vnode(g, "bIsRagdoll", False, 820, 320)
g_gu_r = vnode(g, "bIsGettingUp", False, 820, 380)
g_rl_r = vnode(g, "bIsRolling", False, 820, 440)
or_blk_r0 = call_fn(g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 940, 350)
or_blk_r1 = call_fn(g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 980, 400)
not_rg = call_fn(g, "/Script/Engine.KismetMathLibrary", "Not_PreBool", 1040, 320)
br_rot = spawn_key(g, "NODE K2Node_IfThenElse", 1140, 260)
get_vel = call_fn(g, "/Script/Engine.Actor", "GetVelocity", 1140, 420)
spd_xy = call_fn(g, "/Script/Engine.KismetMathLibrary", "VSizeXY", 1320, 420)
is_mov = call_fn(g, "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 1480, 420, {"B": "25.0"})
g_aim = vnode(g, "bWantsAim", False, 1320, 520)
g_ovi = vnode(g, "OverlayIndex", False, 1320, 600)
has_wp = call_fn(g, "/Script/Engine.KismetMathLibrary", "GreaterEqual_IntInt", 1480, 600, {"B": "5"})
or_aim = call_fn(g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 1660, 520)
or_aim2 = call_fn(g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 1820, 520)
ctrl_r = call_fn(g, "/Script/Engine.Pawn", "GetControlRotation", 1480, 720)
brk_cr = call_fn(g, "/Script/Engine.KismetMathLibrary", "BreakRotator", 1680, 720)
vel_r = call_fn(g, "/Script/Engine.KismetMathLibrary", "Conv_VectorToRotator", 1480, 820)
brk_vr = call_fn(g, "/Script/Engine.KismetMathLibrary", "BreakRotator", 1680, 820)
cur_r = call_fn(g, "/Script/Engine.Actor", "K2_GetActorRotation", 1480, 920)
d_rot = call_fn(g, "/Script/Engine.KismetMathLibrary", "NormalizedDeltaRotator", 1680, 920)
brk_dr = call_fn(g, "/Script/Engine.KismetMathLibrary", "BreakRotator", 1860, 920)
abs_dy = call_fn(g, "/Script/Engine.KismetMathLibrary", "Abs", 2040, 920)
gt_45 = call_fn(g, "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 2180, 880, {"B": "45.0"})
gt_4 = call_fn(g, "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 2180, 980, {"B": "4.0"})
g_tip = vnode(g, "bTurningInPlace", False, 2180, 1060)
and_cont = call_fn(g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 2340, 1000)
or_tip_lat = call_fn(g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 2500, 940)
not_mov_tip = call_fn(g, "/Script/Engine.KismetMathLibrary", "Not_PreBool", 2340, 760)
not_lock_tip = call_fn(g, "/Script/Engine.KismetMathLibrary", "Not_PreBool", 2340, 820)
and_nl1 = call_fn(g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 2500, 780)
and_tip_fin = call_fn(g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 2680, 860)
s_tip = vnode(g, "bTurningInPlace", True, 1980, 320)
or_aim_mov = call_fn(g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 1820, 460)
or_ctrl_yaw = call_fn(g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 1980, 560)
sel_yaw = call_fn(g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 2160, 620)
mk_tr = call_fn(g, "/Script/Engine.KismetMathLibrary", "MakeRotator", 2320, 620, {"Roll": "0.0", "Pitch": "0.0"})
rint = call_fn(g, "/Script/Engine.KismetMathLibrary", "RInterpTo", 2500, 620, {"InterpSpeed": "4.5"})
or_do_r = call_fn(g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 2160, 420)
br_do_r = spawn_key(g, "NODE K2Node_IfThenElse", 2340, 320)
set_ar = call_fn(g, "/Script/Engine.Actor", "K2_SetActorRotation", 2680, 320, {"bTeleportPhysics": "false"})

link(g, br_mn, "else", br_rot, "execute")
link(g, g_rg, "bIsRagdoll", or_blk_r0, "A")
link(g, g_gu_r, "bIsGettingUp", or_blk_r0, "B")
link(g, or_blk_r0, "ReturnValue", or_blk_r1, "A")
link(g, g_rl_r, "bIsRolling", or_blk_r1, "B")
link(g, or_blk_r1, "ReturnValue", not_rg, "A")
link(g, not_rg, "ReturnValue", br_rot, "Condition")
link(g, get_vel, "ReturnValue", spd_xy, "A")
link(g, spd_xy, "ReturnValue", is_mov, "A")
link(g, g_aim, "bWantsAim", or_aim, "A")
link(g, g_cr, "bIsCrouched", or_aim, "B")
link(g, g_ovi, "OverlayIndex", has_wp, "A")
link(g, or_aim, "ReturnValue", or_aim2, "A")
link(g, has_wp, "ReturnValue", or_aim2, "B")
link(g, ctrl_r, "ReturnValue", brk_cr, "InRot")
link(g, get_vel, "ReturnValue", vel_r, "InVec")
link(g, vel_r, "ReturnValue", brk_vr, "InRot")
link(g, ctrl_r, "ReturnValue", d_rot, "A")
link(g, cur_r, "ReturnValue", d_rot, "B")
link(g, d_rot, "ReturnValue", brk_dr, "InRot")
link(g, brk_dr, "Yaw", abs_dy, "A")
link(g, abs_dy, "ReturnValue", gt_45, "A")
link(g, abs_dy, "ReturnValue", gt_4, "A")
link(g, g_tip, "bTurningInPlace", and_cont, "A")
link(g, gt_4, "ReturnValue", and_cont, "B")
link(g, gt_45, "ReturnValue", or_tip_lat, "A")
link(g, and_cont, "ReturnValue", or_tip_lat, "B")
link(g, is_mov, "ReturnValue", not_mov_tip, "A")
link(g, or_aim2, "ReturnValue", not_lock_tip, "A")
link(g, not_mov_tip, "ReturnValue", and_nl1, "A")
link(g, not_lock_tip, "ReturnValue", and_nl1, "B")
link(g, and_nl1, "ReturnValue", and_tip_fin, "A")
link(g, or_tip_lat, "ReturnValue", and_tip_fin, "B")
link(g, br_rot, "then", s_tip, "execute")
link(g, and_tip_fin, "ReturnValue", s_tip, "bTurningInPlace")
link(g, or_aim2, "ReturnValue", or_aim_mov, "A")
link(g, is_mov, "ReturnValue", or_aim_mov, "B")
link(g, or_aim_mov, "ReturnValue", or_ctrl_yaw, "A")
link(g, s_tip, "Output_Get", or_ctrl_yaw, "B")
link(g, or_aim2, "ReturnValue", sel_yaw, "bPickA")
link(g, brk_cr, "Yaw", sel_yaw, "A")
link(g, brk_cr, "Yaw", sel_yaw, "B")
link(g, sel_yaw, "ReturnValue", mk_tr, "Yaw")
link(g, cur_r, "ReturnValue", rint, "Current")
link(g, mk_tr, "ReturnValue", rint, "Target")
link(g, ent, "DeltaTime", rint, "DeltaTime")
link(g, is_mov, "ReturnValue", or_do_r, "A")
link(g, or_aim2, "ReturnValue", or_do_r, "B")
link(g, s_tip, "then", br_do_r, "execute")
link(g, or_do_r, "ReturnValue", br_do_r, "Condition")
link(g, br_do_r, "then", set_ar, "execute")
link(g, rint, "ReturnValue", set_ar, "NewRotation")

# 1d. ActionTimer countdown for Roll / GetUp
g_at = vnode(g, "ActionTimer", False, 2340, 120)
gt_at = call_fn(g, "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 2520, 120, {"B": "0.0"})
br_at = spawn_key(g, "NODE K2Node_IfThenElse", 2720, 120)
sub_at = call_fn(g, "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 2720, 260)
s_at = vnode(g, "ActionTimer", True, 2940, 120)
le_at = call_fn(g, "/Script/Engine.KismetMathLibrary", "LessEqual_DoubleDouble", 3140, 220, {"B": "0.0"})
br_at0 = spawn_key(g, "NODE K2Node_IfThenElse", 3320, 120)
s_rl_f = vnode(g, "bIsRolling", True, 3540, 120, {"bIsRolling": "false"})
s_gu_f = vnode(g, "bIsGettingUp", True, 3760, 120, {"bIsGettingUp": "false"})
link(g, br_do_r, "else", br_at, "execute")
link(g, set_ar, "then", br_at, "execute")

# 1c-ragdoll. RagdollUpdate() ONLY when bIsRagdoll == true (NOT when bIsGettingUp or bIsRolling on br_rot -> else!):
ru_br_is_rg = spawn_key(g, "NODE K2Node_IfThenElse", 1140, 520)
ru_msh = vnode(g, "Mesh", False, 1100, 560, class_path="/Script/Engine.Character")
ru_pvel = call_fn(g, "/Script/Engine.PrimitiveComponent", "GetPhysicsLinearVelocity", 1300, 520, {"BoneName": "root"})
ru_spv = vnode(g, "LastRagdollVelocity", True, 1520, 520)
ru_vlen = call_fn(g, "/Script/Engine.KismetMathLibrary", "VSize", 1520, 420)
ru_mspr = call_fn(g, "/Script/Engine.KismetMathLibrary", "MapRangeClamped", 1680, 420, {"InRangeA": "0.0", "InRangeB": "1000.0", "OutRangeA": "0.0", "OutRangeB": "25000.0"})
ru_mdmp = call_fn(g, "/Script/Engine.KismetMathLibrary", "MapRangeClamped", 1680, 470, {"InRangeA": "50.0", "InRangeB": "600.0", "OutRangeA": "0.0", "OutRangeB": "400.0"})
ru_mdrv = call_fn(g, "/Script/Engine.SkeletalMeshComponent", "SetAllMotorsAngularDriveParams", 1860, 420, {"InForceLimit": "0.0", "bSkipCustomPhysicsType": "false"})
ru_brv = call_fn(g, "/Script/Engine.KismetMathLibrary", "BreakVector", 1520, 320)
ru_gtg = call_fn(g, "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 1680, 320, {"B": "-4000.0"})
ru_sgrav = call_fn(g, "/Script/Engine.PrimitiveComponent", "SetEnableGravity", 2100, 420)
ru_ploc = call_fn(g, "/Script/Engine.SceneComponent", "GetSocketLocation", 1300, 620, {"InSocketName": "pelvis"})
ru_prot = call_fn(g, "/Script/Engine.SceneComponent", "GetSocketRotation", 1300, 700, {"InSocketName": "pelvis"})
ru_subz = call_fn(g, "/Script/Engine.KismetMathLibrary", "Subtract_VectorVector", 1480, 620, {"B": "0,0,120"})
ru_tr = call_fn(g, "/Script/Engine.KismetSystemLibrary", "LineTraceSingle", 1720, 520, {"TraceChannel": "TraceTypeQuery1", "DrawDebugType": "None", "bIgnoreSelf": "true"})
ru_sgnd = vnode(g, "RagdollOnGround", True, 1980, 520)
ru_bh = call_fn(g, "/Script/Engine.GameplayStatics", "BreakHitResult", 1720, 680)
ru_bpl = call_fn(g, "/Script/Engine.KismetMathLibrary", "BreakVector", 1920, 640)
ru_bi = call_fn(g, "/Script/Engine.KismetMathLibrary", "BreakVector", 1920, 720)
ru_iz90 = call_fn(g, "/Script/Engine.KismetMathLibrary", "Add_DoubleDouble", 2100, 720, {"B": "92.2"})
ru_selz = call_fn(g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 2260, 680)
ru_mkl = call_fn(g, "/Script/Engine.KismetMathLibrary", "MakeVector", 2420, 640)
ru_sloc = vnode(g, "TargetRagdollLocation", True, 2560, 520)
ru_brp = call_fn(g, "/Script/Engine.KismetMathLibrary", "BreakRotator", 1500, 780)
ru_fup = call_fn(g, "/Script/Engine.KismetMathLibrary", "Less_DoubleDouble", 1840, 860, {"B": "0.0"})
ru_y180 = call_fn(g, "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 1840, 780, {"B": "180.0"})
ru_syaw = call_fn(g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 2040, 820)
ru_mkr = call_fn(g, "/Script/Engine.KismetMathLibrary", "MakeRotator", 2240, 820, {"Roll": "0.0", "Pitch": "0.0"})
ru_srot = vnode(g, "TargetRagdollRotation", True, 2760, 520)
ru_s_fu = vnode(g, "bRagdollFaceUp", True, 2860, 640)
ru_low_z = call_fn(g, "/Script/Engine.KismetMathLibrary", "Less_DoubleDouble", 2480, 740, {"B": "38.0"})
ru_sdamp_v = call_fn(g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 2660, 720, {"A": "12.0", "B": "1.60"})
ru_sldmp_v = call_fn(g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 2660, 800, {"A": "2.0", "B": "0.05"})
ru_sdamp = call_fn(g, "/Script/Engine.PrimitiveComponent", "SetAngularDamping", 2860, 740)
ru_sldmp = call_fn(g, "/Script/Engine.PrimitiveComponent", "SetLinearDamping", 2860, 840)
ru_setact = call_fn(g, "/Script/Engine.Actor", "K2_SetActorLocationAndRotation", 2980, 520, {"bSweep": "false", "bTeleport": "false"})
link(g, ru_msh, "Mesh", ru_pvel, "self")
link(g, ru_msh, "Mesh", ru_ploc, "self")
link(g, ru_msh, "Mesh", ru_prot, "self")
link(g, br_rot, "else", ru_br_is_rg, "execute")
link(g, g_rg, "bIsRagdoll", ru_br_is_rg, "Condition")
link(g, ru_br_is_rg, "then", ru_pvel, "execute")
link(g, ru_br_is_rg, "else", br_at, "execute")
link(g, ru_pvel, "then", ru_spv, "execute")
link(g, ru_pvel, "ReturnValue", ru_spv, "LastRagdollVelocity")
link(g, ru_ploc, "ReturnValue", ru_subz, "A")
link(g, ru_spv, "Output_Get", ru_vlen, "A")
link(g, ru_vlen, "ReturnValue", ru_mspr, "Value")
link(g, ru_vlen, "ReturnValue", ru_mdmp, "Value")
link(g, ru_spv, "then", ru_mdrv, "execute")
link(g, ru_msh, "Mesh", ru_mdrv, "self")
link(g, ru_mspr, "ReturnValue", ru_mdrv, "InSpring")
link(g, ru_mdmp, "ReturnValue", ru_mdrv, "InDamping")
link(g, ru_spv, "Output_Get", ru_brv, "InVec")
link(g, ru_brv, "Z", ru_gtg, "A")
link(g, ru_mdrv, "then", ru_sgrav, "execute")
link(g, ru_msh, "Mesh", ru_sgrav, "self")
link(g, ru_gtg, "ReturnValue", ru_sgrav, "bGravityEnabled")
link(g, ru_sgrav, "then", ru_tr, "execute")
link(g, ru_ploc, "ReturnValue", ru_tr, "Start")
link(g, ru_subz, "ReturnValue", ru_tr, "End")
link(g, ru_tr, "then", ru_sgnd, "execute")
link(g, ru_tr, "ReturnValue", ru_sgnd, "RagdollOnGround")
link(g, ru_tr, "OutHit", ru_bh, "Hit")
link(g, ru_ploc, "ReturnValue", ru_bpl, "InVec")
link(g, ru_bh, "ImpactPoint", ru_bi, "InVec")
link(g, ru_bi, "Z", ru_iz90, "A")
link(g, ru_sgnd, "Output_Get", ru_selz, "bPickA")
link(g, ru_iz90, "ReturnValue", ru_selz, "A")
link(g, ru_bpl, "Z", ru_selz, "B")
link(g, ru_bpl, "X", ru_mkl, "X")
link(g, ru_bpl, "Y", ru_mkl, "Y")
link(g, ru_selz, "ReturnValue", ru_mkl, "Z")
link(g, ru_sgnd, "then", ru_sloc, "execute")
link(g, ru_mkl, "ReturnValue", ru_sloc, "TargetRagdollLocation")
link(g, ru_prot, "ReturnValue", ru_brp, "InRot")
link(g, ru_brp, "Roll", ru_fup, "A")
link(g, ru_brp, "Yaw", ru_y180, "A")
link(g, ru_fup, "ReturnValue", ru_syaw, "bPickA")
link(g, ru_y180, "ReturnValue", ru_syaw, "A")
link(g, ru_brp, "Yaw", ru_syaw, "B")
link(g, ru_syaw, "ReturnValue", ru_mkr, "Yaw")
link(g, ru_sloc, "then", ru_srot, "execute")
link(g, ru_mkr, "ReturnValue", ru_srot, "TargetRagdollRotation")
link(g, ru_srot, "then", ru_s_fu, "execute")
link(g, ru_fup, "ReturnValue", ru_s_fu, "bRagdollFaceUp")
link(g, ru_bpl, "Z", ru_low_z, "A")
link(g, ru_low_z, "ReturnValue", ru_sdamp_v, "bPickA")
link(g, ru_low_z, "ReturnValue", ru_sldmp_v, "bPickA")
link(g, ru_s_fu, "then", ru_sdamp, "execute")
link(g, ru_msh, "Mesh", ru_sdamp, "self")
link(g, ru_sdamp_v, "ReturnValue", ru_sdamp, "InDamping")
link(g, ru_sdamp, "then", ru_sldmp, "execute")
link(g, ru_msh, "Mesh", ru_sldmp, "self")
link(g, ru_sldmp_v, "ReturnValue", ru_sldmp, "InDamping")
link(g, ru_sldmp, "then", ru_setact, "execute")
link(g, ru_sloc, "Output_Get", ru_setact, "NewLocation")
link(g, ru_srot, "Output_Get", ru_setact, "NewRotation")
link(g, ru_setact, "then", br_at, "execute")
link(g, g_at, "ActionTimer", gt_at, "A")
link(g, gt_at, "ReturnValue", br_at, "Condition")
link(g, g_at, "ActionTimer", sub_at, "A")
link(g, ent, "DeltaTime", sub_at, "B")
link(g, br_at, "then", s_at, "execute")
link(g, sub_at, "ReturnValue", s_at, "ActionTimer")
link(g, s_at, "Output_Get", le_at, "A")
link(g, s_at, "then", br_at0, "execute")
link(g, le_at, "ReturnValue", br_at0, "Condition")
link(g, br_at0, "then", s_rl_f, "execute")
link(g, s_rl_f, "then", s_gu_f, "execute")

# --- Wire Function 2: SetOverlayState(NewIndex) — wraps 0..12, updates held skeletal/static prop mesh!
ov_g = "SetOverlayState"
ov_ent = entry_id(ov_g)
ov_add = call_fn(ov_g, "/Script/Engine.KismetMathLibrary", "Add_IntInt", -480, 140, {"B": "13"})
ov_mod = call_fn(ov_g, "/Script/Engine.KismetMathLibrary", "Percent_IntInt", -300, 140, {"B": "13"})
ov_add2 = call_fn(ov_g, "/Script/Engine.KismetMathLibrary", "Add_IntInt", -120, 140, {"B": "13"})
ov_mod2 = call_fn(ov_g, "/Script/Engine.KismetMathLibrary", "Percent_IntInt", 60, 140, {"B": "13"})
s_ovi = vnode(ov_g, "OverlayIndex", True, 240, 0)
g_hsk = vnode(ov_g, "HeldSkeletalMesh", False, 240, 160)
g_hst = vnode(ov_g, "HeldStaticMesh", False, 240, 240)
g_msh_o = vnode(ov_g, "Mesh", False, 240, 320, class_path="/Script/Engine.Character")
clr_sk = call_fn(ov_g, "/Script/Engine.SkeletalMeshComponent", "SetSkeletalMeshAsset", 480, 0)
clr_st = call_fn(ov_g, "/Script/Engine.StaticMeshComponent", "SetStaticMesh", 720, 0)
link(ov_g, ov_ent, "NewIndex", ov_add, "A")
link(ov_g, ov_add, "ReturnValue", ov_mod, "A")
link(ov_g, ov_mod, "ReturnValue", ov_add2, "A")
link(ov_g, ov_add2, "ReturnValue", ov_mod2, "A")
link(ov_g, ov_ent, "then", s_ovi, "execute")
link(ov_g, ov_mod2, "ReturnValue", s_ovi, "OverlayIndex")
link(ov_g, s_ovi, "then", clr_sk, "execute")
link(ov_g, g_hsk, "HeldSkeletalMesh", clr_sk, "self")
link(ov_g, clr_sk, "then", clr_st, "execute")
link(ov_g, g_hst, "HeldStaticMesh", clr_st, "self")

# Chain of branches for props 5..12 attached to hand_r/hand_l with exact SKM_AnimMan relative transforms from ALS_UE58!
prop_chain = [
    (5,  "skeletal", "Mesh_M4A1",       "hand_r", "-12.248000,4.156000,0.069000",   "22.461274,75.525734,14.752650"),
    (6,  "skeletal", "Mesh_M9",         "hand_r", "-9.008000,3.989000,0.840000",    "2.521264,72.807479,7.718318"),
    (7,  "skeletal", "Mesh_M9",         "hand_r", "-9.007000,3.989000,0.840000",    "2.518677,72.807018,7.717819"),
    (8,  "skeletal", "Mesh_Bow",        "hand_l", "11.129000,-5.627000,-0.136000",  "3.351116,85.593216,-165.361032"),
    (9,  "static",   "Mesh_Torch",      "hand_l", "9.581000,-4.931000,-0.955000",   "0.291361,77.045441,-156.018510"),
    (10, "static",   "Mesh_Binoculars", "hand_r", "-15.327000,14.623000,1.096000",  "6.948422,119.170612,120.403395"),
    (11, "static",   "Mesh_Box",        "hand_r", "-6.315000,28.029000,-3.317000",  "-8.381591,77.157056,-63.526877"),
    (12, "static",   "Mesh_Barrel",     "hand_l", "11.606000,-24.229000,17.824000", "-4.618212,95.573589,156.604807"),
]
prev_exec = (clr_st, "then")
bx = 980
for idx, kind, mesh_var, sock, rel_loc_s, rel_rot_s in prop_chain:
    eq = call_fn(ov_g, "/Script/Engine.KismetMathLibrary", "EqualEqual_IntInt", bx, 200, {"B": str(idx)})
    br = spawn_key(ov_g, "NODE K2Node_IfThenElse", bx, 0)
    link(ov_g, s_ovi, "Output_Get", eq, "A")
    link(ov_g, prev_exec[0], prev_exec[1], br, "execute")
    link(ov_g, eq, "ReturnValue", br, "Condition")
    gm = vnode(ov_g, mesh_var, False, bx + 200, -120)
    if kind == "skeletal":
        setter = call_fn(ov_g, "/Script/Engine.SkeletalMeshComponent", "SetSkeletalMeshAsset", bx + 240, -220)
        att = call_fn(ov_g, "/Script/Engine.SceneComponent", "K2_AttachToComponent", bx + 520, -220, {"SocketName": sock, "LocationRule": "SnapToTarget", "RotationRule": "SnapToTarget", "ScaleRule": "KeepRelative", "bWeldSimulatedBodies": "false"})
        rel_set = call_fn(ov_g, "/Script/Engine.SceneComponent", "K2_SetRelativeLocationAndRotation", bx + 780, -220, {"NewLocation": rel_loc_s, "NewRotation": rel_rot_s, "bSweep": "false", "bTeleport": "true"})
        link(ov_g, g_hsk, "HeldSkeletalMesh", setter, "self")
        link(ov_g, g_hsk, "HeldSkeletalMesh", att, "self")
        link(ov_g, g_hsk, "HeldSkeletalMesh", rel_set, "self")
    else:
        setter = call_fn(ov_g, "/Script/Engine.StaticMeshComponent", "SetStaticMesh", bx + 240, -220)
        att = call_fn(ov_g, "/Script/Engine.SceneComponent", "K2_AttachToComponent", bx + 520, -220, {"SocketName": sock, "LocationRule": "SnapToTarget", "RotationRule": "SnapToTarget", "ScaleRule": "KeepRelative", "bWeldSimulatedBodies": "false"})
        rel_set = call_fn(ov_g, "/Script/Engine.SceneComponent", "K2_SetRelativeLocationAndRotation", bx + 780, -220, {"NewLocation": rel_loc_s, "NewRotation": rel_rot_s, "bSweep": "false", "bTeleport": "true"})
        link(ov_g, g_hst, "HeldStaticMesh", setter, "self")
        link(ov_g, g_hst, "HeldStaticMesh", att, "self")
        link(ov_g, g_hst, "HeldStaticMesh", rel_set, "self")
    link(ov_g, br, "then", setter, "execute")
    link(ov_g, gm, mesh_var, setter, "NewMesh")
    link(ov_g, setter, "then", att, "execute")
    link(ov_g, g_msh_o, "Mesh", att, "Parent")
    link(ov_g, att, "then", rel_set, "execute")
    prev_exec = (br, "else")
    bx += 280

# --- Wire Function 3: TryMantle() -> bStarted (100% ALS_UE58 MantleCheck + MantleParams + MantleStart)
mt_g = "TryMantle"
mt_ent = entry_id(mt_g)
mt_ret_t = return_id(mt_g)
mt_ret_f = spawn_key(mt_g, "NODE K2Node_FunctionResult", 600, 340)
mt_ret_f2 = spawn_key(mt_g, "NODE K2Node_FunctionResult", 1800, 340)
mt_ret_f0 = spawn_key(mt_g, "NODE K2Node_FunctionResult", -360, 260)
mt_g_busy = vnode(mt_g, "bIsMantling", False, -600, 40)
mt_br0 = spawn_key(mt_g, "NODE K2Node_IfThenElse", -400, 0)
mt_loc = call_fn(mt_g, "/Script/Engine.Actor", "K2_GetActorLocation", -600, 140)
mt_rot = call_fn(mt_g, "/Script/Engine.Actor", "K2_GetActorRotation", -600, 260)
mt_fwd = call_fn(mt_g, "/Script/Engine.Actor", "GetActorForwardVector", -600, 220)
mt_s_off = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "MakeVector", -420, 300, {"X": "0.0", "Y": "0.0", "Z": "62.0"})
mt_st = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "Add_VectorVector", -240, 180)
mt_fd = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "Multiply_VectorFloat", -420, 200, {"B": "90.0"})
mt_end = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "Add_VectorVector", -60, 180)
mt_ctr = call_fn(mt_g, "/Script/Engine.KismetSystemLibrary", "CapsuleTraceSingle", 160, 0, {"Radius": "30.0", "HalfHeight": "101.0", "TraceChannel": "TraceTypeQuery1", "DrawDebugType": "None", "bIgnoreSelf": "true"})
mt_br1 = spawn_key(mt_g, "NODE K2Node_IfThenElse", 440, 0)
mt_bk1 = call_fn(mt_g, "/Script/Engine.GameplayStatics", "BreakHitResult", 440, 200)
mt_bn1 = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "BreakVector", 580, 340)
mt_inxy = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "MakeVector", 720, 340, {"Z": "0.0"})
mt_nxy_n = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "Normal", 860, 340)
mt_in25 = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "Multiply_VectorFloat", 1000, 340, {"B": "-22.0"})
mt_xy = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "Add_VectorVector", 1140, 220)
mt_up = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "MakeVector", 1140, 320, {"X": "0.0", "Y": "0.0", "Z": "220.0"})
mt_dn = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "MakeVector", 1140, 400, {"X": "0.0", "Y": "0.0", "Z": "-100.0"})
mt_ts = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "Add_VectorVector", 1320, 220)
mt_te = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "Add_VectorVector", 1320, 320)
mt_ltr = call_fn(mt_g, "/Script/Engine.KismetSystemLibrary", "SphereTraceSingle", 1500, 0, {"Radius": "30.0", "TraceChannel": "TraceTypeQuery1", "DrawDebugType": "None", "bIgnoreSelf": "true"})
mt_bk2 = call_fn(mt_g, "/Script/Engine.GameplayStatics", "BreakHitResult", 1500, 200)
mt_bl = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "BreakVector", 1680, 280)
mt_ba = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "BreakVector", 1680, 380)
mt_foot = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 1840, 380, {"B": "90.0"})
mt_lh = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 1980, 280)
mt_ge50 = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "GreaterEqual_DoubleDouble", 2120, 220, {"B": "50.0"})
mt_le250 = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "LessEqual_DoubleDouble", 2120, 300, {"B": "250.0"})
mt_ok1 = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 2280, 240)
mt_ok2 = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 2440, 200)
mt_br2 = spawn_key(mt_g, "NODE K2Node_IfThenElse", 1860, 0)
# Commit Mantle (ALS_AnimMan_CharacterBP MantleParams)
mt_high = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 2120, 120, {"B": "125.0"})
mt_sp_hi = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "MapRangeClamped", 2260, 400, {"InRangeA": "125.0", "InRangeB": "200.0", "OutRangeA": "0.60", "OutRangeB": "0.0"})
mt_sp_lo = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "MapRangeClamped", 2260, 500, {"InRangeA": "50.0", "InRangeB": "100.0", "OutRangeA": "0.50", "OutRangeB": "0.0"})
mt_sp = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 2440, 420)
mt_pr = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 2440, 520, {"A": "1.2", "B": "1.0"})
mt_max_t = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 2440, 620, {"A": "2.25", "B": "0.94"})
mt_sub_d = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 2600, 560)
mt_dur = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "Divide_DoubleDouble", 2760, 540)
mt_t_off = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "MakeVector", 2120, -140, {"X": "0.0", "Y": "0.0", "Z": "92.6"})
mt_tloc = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "Add_VectorVector", 2280, -140)
mt_inv_n = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "Multiply_VectorFloat", 2120, -240, {"B": "-1.0"})
mt_r_fwd = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "Conv_VectorToRotator", 2280, -240)
mt_brk_r = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "BreakRotator", 2440, -240)
mt_trot = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "MakeRotator", 2600, -240, {"Roll": "0.0", "Pitch": "0.0"})
mt_tfwd = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "GetForwardVector", 2760, -240)
mt_off65 = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "Multiply_VectorFloat", 2920, -240, {"B": "70.0"})
mt_offz = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 2760, -140, {"A": "200.0", "B": "100.0"})
mt_offvz = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "MakeVector", 2920, -140, {"X": "0.0", "Y": "0.0"})
mt_sub1 = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "Subtract_VectorVector", 3080, -200)
mt_anim_st = call_fn(mt_g, "/Script/Engine.KismetMathLibrary", "Subtract_VectorVector", 3240, -200)

mt_s_ms = vnode(mt_g, "MantleStartLoc", True, 2100, 0)
mt_s_msr = vnode(mt_g, "MantleStartRot", True, 2280, 0)
mt_s_mt = vnode(mt_g, "MantleTargetLoc", True, 2460, 0)
mt_s_mtr = vnode(mt_g, "MantleTargetRot", True, 2640, 0)
mt_s_mas = vnode(mt_g, "MantleAnimStartLoc", True, 2820, 0)
mt_s_hi = vnode(mt_g, "MantleIsHigh", True, 3000, 0)
mt_s_sp = vnode(mt_g, "MantleStartPos", True, 3180, 0)
mt_s_pr = vnode(mt_g, "MantlePlayRate", True, 3360, 0)
mt_s_me = vnode(mt_g, "MantleElapsed", True, 3540, 0, {"MantleElapsed": "0.0"})
mt_s_md = vnode(mt_g, "MantleDuration", True, 3720, 0)
mt_s_fl = vnode(mt_g, "bIsMantling", True, 3900, 0, {"bIsMantling": "true"})
mt_s_bor = vnode(mt_g, "bBaseLayerBlendOutRequested", True, 4000, -140, {"bBaseLayerBlendOutRequested": "false"})
mt_cmc = vnode(mt_g, "CharacterMovement", False, 3900, 140, class_path="/Script/Engine.Character")
mt_fly = call_fn(mt_g, "/Script/Engine.CharacterMovementComponent", "SetMovementMode", 4120, 0, {"NewMovementMode": "MOVE_None"})
mt_cap = vnode(mt_g, "CapsuleComponent", False, 4120, 140, class_path="/Script/Engine.Character")
mt_nce = call_fn(mt_g, "/Script/Engine.PrimitiveComponent", "SetCollisionEnabled", 4340, 0, {"NewType": "NoCollision"})
mt_msh = vnode(mt_g, "Mesh", False, 4340, 140, class_path="/Script/Engine.Character")
mt_ai = call_fn(mt_g, "/Script/Engine.SkeletalMeshComponent", "GetAnimInstance", 4520, 140)
mt_m1 = vnode(mt_g, "AM_Mantle_1m_RH", False, 4520, 260)
mt_m2 = vnode(mt_g, "AM_Mantle_2m", False, 4520, -120)
mt_br_pm = spawn_key(mt_g, "NODE K2Node_IfThenElse", 4540, 0)
mt_play_hi = call_fn(mt_g, "/Script/Engine.AnimInstance", "Montage_Play", 4820, -120, {"ReturnValueType": "MontageLength", "bStopAllMontages": "true"})
mt_play_lo = call_fn(mt_g, "/Script/Engine.AnimInstance", "Montage_Play", 4820, 120, {"ReturnValueType": "MontageLength", "bStopAllMontages": "true"})

link(mt_g, mt_loc, "ReturnValue", mt_st, "A")
link(mt_g, mt_s_off, "ReturnValue", mt_st, "B")
link(mt_g, mt_fwd, "ReturnValue", mt_fd, "A")
link(mt_g, mt_st, "ReturnValue", mt_end, "A")
link(mt_g, mt_fd, "ReturnValue", mt_end, "B")
link(mt_g, mt_ent, "then", mt_br0, "execute")
link(mt_g, mt_g_busy, "bIsMantling", mt_br0, "Condition")
link(mt_g, mt_br0, "then", mt_ret_f0, "execute")
B.set_node_pin_value(BP_PATH, mt_g, mt_ret_f0, "bStarted", "false")
link(mt_g, mt_br0, "else", mt_ctr, "execute")
link(mt_g, mt_st, "ReturnValue", mt_ctr, "Start")
link(mt_g, mt_end, "ReturnValue", mt_ctr, "End")
link(mt_g, mt_ctr, "then", mt_br1, "execute")
link(mt_g, mt_ctr, "ReturnValue", mt_br1, "Condition")
link(mt_g, mt_br1, "else", mt_ret_f, "execute")
B.set_node_pin_value(BP_PATH, mt_g, mt_ret_f, "bStarted", "false")
link(mt_g, mt_ctr, "OutHit", mt_bk1, "Hit")
link(mt_g, mt_bk1, "ImpactNormal", mt_bn1, "InVec")
link(mt_g, mt_bn1, "X", mt_inxy, "X")
link(mt_g, mt_bn1, "Y", mt_inxy, "Y")
link(mt_g, mt_inxy, "ReturnValue", mt_nxy_n, "A")
link(mt_g, mt_nxy_n, "ReturnValue", mt_in25, "A")
link(mt_g, mt_bk1, "ImpactPoint", mt_xy, "A")
link(mt_g, mt_in25, "ReturnValue", mt_xy, "B")
link(mt_g, mt_xy, "ReturnValue", mt_ts, "A")
link(mt_g, mt_up, "ReturnValue", mt_ts, "B")
link(mt_g, mt_xy, "ReturnValue", mt_te, "A")
link(mt_g, mt_dn, "ReturnValue", mt_te, "B")
link(mt_g, mt_br1, "then", mt_ltr, "execute")
link(mt_g, mt_ts, "ReturnValue", mt_ltr, "Start")
link(mt_g, mt_te, "ReturnValue", mt_ltr, "End")
link(mt_g, mt_ltr, "OutHit", mt_bk2, "Hit")
link(mt_g, mt_bk2, "ImpactPoint", mt_bl, "InVec")
link(mt_g, mt_loc, "ReturnValue", mt_ba, "InVec")
link(mt_g, mt_ba, "Z", mt_foot, "A")
link(mt_g, mt_bl, "Z", mt_lh, "A")
link(mt_g, mt_foot, "ReturnValue", mt_lh, "B")
link(mt_g, mt_lh, "ReturnValue", mt_ge50, "A")
link(mt_g, mt_lh, "ReturnValue", mt_le250, "A")
link(mt_g, mt_ge50, "ReturnValue", mt_ok1, "A")
link(mt_g, mt_le250, "ReturnValue", mt_ok1, "B")
link(mt_g, mt_ltr, "ReturnValue", mt_ok2, "A")
link(mt_g, mt_ok1, "ReturnValue", mt_ok2, "B")
link(mt_g, mt_ltr, "then", mt_br2, "execute")
link(mt_g, mt_ok2, "ReturnValue", mt_br2, "Condition")
link(mt_g, mt_br2, "else", mt_ret_f2, "execute")
B.set_node_pin_value(BP_PATH, mt_g, mt_ret_f2, "bStarted", "false")

link(mt_g, mt_lh, "ReturnValue", mt_high, "A")
link(mt_g, mt_lh, "ReturnValue", mt_sp_hi, "Value")
link(mt_g, mt_lh, "ReturnValue", mt_sp_lo, "Value")
link(mt_g, mt_high, "ReturnValue", mt_sp, "bPickA")
link(mt_g, mt_sp_hi, "ReturnValue", mt_sp, "A")
link(mt_g, mt_sp_lo, "ReturnValue", mt_sp, "B")
link(mt_g, mt_high, "ReturnValue", mt_pr, "bPickA")
link(mt_g, mt_high, "ReturnValue", mt_max_t, "bPickA")
link(mt_g, mt_max_t, "ReturnValue", mt_sub_d, "A")
link(mt_g, mt_sp, "ReturnValue", mt_sub_d, "B")
link(mt_g, mt_sub_d, "ReturnValue", mt_dur, "A")
link(mt_g, mt_pr, "ReturnValue", mt_dur, "B")
link(mt_g, mt_bk2, "ImpactPoint", mt_tloc, "A")
link(mt_g, mt_t_off, "ReturnValue", mt_tloc, "B")
link(mt_g, mt_nxy_n, "ReturnValue", mt_inv_n, "A")
link(mt_g, mt_inv_n, "ReturnValue", mt_r_fwd, "InVec")
link(mt_g, mt_r_fwd, "ReturnValue", mt_brk_r, "InRot")
link(mt_g, mt_brk_r, "Yaw", mt_trot, "Yaw")
link(mt_g, mt_trot, "ReturnValue", mt_tfwd, "InRot")
link(mt_g, mt_tfwd, "ReturnValue", mt_off65, "A")
link(mt_g, mt_high, "ReturnValue", mt_offz, "bPickA")
link(mt_g, mt_offz, "ReturnValue", mt_offvz, "Z")
link(mt_g, mt_tloc, "ReturnValue", mt_sub1, "A")
link(mt_g, mt_off65, "ReturnValue", mt_sub1, "B")
link(mt_g, mt_sub1, "ReturnValue", mt_anim_st, "A")
link(mt_g, mt_offvz, "ReturnValue", mt_anim_st, "B")

link(mt_g, mt_br2, "then", mt_s_ms, "execute")
link(mt_g, mt_loc, "ReturnValue", mt_s_ms, "MantleStartLoc")
link(mt_g, mt_s_ms, "then", mt_s_msr, "execute")
link(mt_g, mt_rot, "ReturnValue", mt_s_msr, "MantleStartRot")
link(mt_g, mt_s_msr, "then", mt_s_mt, "execute")
link(mt_g, mt_tloc, "ReturnValue", mt_s_mt, "MantleTargetLoc")
link(mt_g, mt_s_mt, "then", mt_s_mtr, "execute")
link(mt_g, mt_trot, "ReturnValue", mt_s_mtr, "MantleTargetRot")
link(mt_g, mt_s_mtr, "then", mt_s_mas, "execute")
link(mt_g, mt_anim_st, "ReturnValue", mt_s_mas, "MantleAnimStartLoc")
link(mt_g, mt_s_mas, "then", mt_s_hi, "execute")
link(mt_g, mt_high, "ReturnValue", mt_s_hi, "MantleIsHigh")
link(mt_g, mt_s_hi, "then", mt_s_sp, "execute")
link(mt_g, mt_sp, "ReturnValue", mt_s_sp, "MantleStartPos")
link(mt_g, mt_s_sp, "then", mt_s_pr, "execute")
link(mt_g, mt_pr, "ReturnValue", mt_s_pr, "MantlePlayRate")
link(mt_g, mt_s_pr, "then", mt_s_me, "execute")
link(mt_g, mt_s_me, "then", mt_s_md, "execute")
link(mt_g, mt_dur, "ReturnValue", mt_s_md, "MantleDuration")
link(mt_g, mt_s_md, "then", mt_s_fl, "execute")
link(mt_g, mt_s_fl, "then", mt_s_bor, "execute")
link(mt_g, mt_s_bor, "then", mt_fly, "execute")
link(mt_g, mt_cmc, "CharacterMovement", mt_fly, "self")
link(mt_g, mt_fly, "then", mt_nce, "execute")
link(mt_g, mt_cap, "CapsuleComponent", mt_nce, "self")
link(mt_g, mt_nce, "then", mt_br_pm, "execute")
link(mt_g, mt_high, "ReturnValue", mt_br_pm, "Condition")
link(mt_g, mt_br_pm, "then", mt_play_hi, "execute")
link(mt_g, mt_msh, "Mesh", mt_ai, "self")
link(mt_g, mt_ai, "ReturnValue", mt_play_hi, "self")
link(mt_g, mt_m2, "AM_Mantle_2m", mt_play_hi, "MontageToPlay")
link(mt_g, mt_pr, "ReturnValue", mt_play_hi, "InPlayRate")
link(mt_g, mt_sp, "ReturnValue", mt_play_hi, "InTimeToStartMontageAt")
link(mt_g, mt_br_pm, "else", mt_play_lo, "execute")
link(mt_g, mt_ai, "ReturnValue", mt_play_lo, "self")
link(mt_g, mt_m1, "AM_Mantle_1m_RH", mt_play_lo, "MontageToPlay")
link(mt_g, mt_pr, "ReturnValue", mt_play_lo, "InPlayRate")
link(mt_g, mt_sp, "ReturnValue", mt_play_lo, "InTimeToStartMontageAt")
link(mt_g, mt_play_hi, "then", mt_ret_t, "execute")
link(mt_g, mt_play_lo, "then", mt_ret_t, "execute")
B.set_node_pin_value(BP_PATH, mt_g, mt_ret_t, "bStarted", "true")

# --- Wire Function 4: ToggleRagdoll()
rg_g = "ToggleRagdoll"
rg_ent = entry_id(rg_g)
rg_is = vnode(rg_g, "bIsRagdoll", False, -320, 140)
rg_br = spawn_key(rg_g, "NODE K2Node_IfThenElse", -120, 0)
rg_cmc = vnode(rg_g, "CharacterMovement", False, 100, 140, class_path="/Script/Engine.Character")
rg_cap = vnode(rg_g, "CapsuleComponent", False, 100, 220, class_path="/Script/Engine.Character")
rg_msh = vnode(rg_g, "Mesh", False, 100, 300, class_path="/Script/Engine.Character")
# False -> Enter Ragdoll: Save EntryVel BEFORE MOVE_None zeroes CMC velocity, preserve linear momentum (0.55x) + natural whole-body pitch tumble (forward->prone, backward->supine) + angular damping
r_in_vel = call_fn(rg_g, "/Script/Engine.Actor", "GetVelocity", 160, -340)
r_save_v = vnode(rg_g, "LastRagdollVelocity", True, 260, -140)
r_in_fwd = call_fn(rg_g, "/Script/Engine.Actor", "GetActorForwardVector", 160, -420)
r_in_rgt = call_fn(rg_g, "/Script/Engine.Actor", "GetActorRightVector", 160, -500)
r_vdot = call_fn(rg_g, "/Script/Engine.KismetMathLibrary", "Dot_VectorVector", 360, -420)
r_ge0 = call_fn(rg_g, "/Script/Engine.KismetMathLibrary", "GreaterEqual_DoubleDouble", 520, -480, {"B": "0.0"})
r_sp_spd = call_fn(rg_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 680, -480, {"A": "40.0", "B": "-150.0"})
r_sp_vec = call_fn(rg_g, "/Script/Engine.KismetMathLibrary", "Multiply_VectorFloat", 840, -520)
r_sp_imp = call_fn(rg_g, "/Script/Engine.KismetMathLibrary", "Add_VectorVector", 1020, -520, {"B": "0.0,0.0,-40.0"})
r_ft_spd = call_fn(rg_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 680, -400, {"A": "0.0", "B": "70.0"})
r_ft_imp = call_fn(rg_g, "/Script/Engine.KismetMathLibrary", "Multiply_VectorFloat", 840, -420)
r_lin_v = call_fn(rg_g, "/Script/Engine.KismetMathLibrary", "Multiply_VectorFloat", 840, -340, {"B": "0.75"})
r_lin_dn = call_fn(rg_g, "/Script/Engine.KismetMathLibrary", "Add_VectorVector", 1020, -340, {"B": "0.0,0.0,-135.0"})
r_ai_in = call_fn(rg_g, "/Script/Engine.SkeletalMeshComponent", "GetAnimInstance", 160, -260)
r_mstop = call_fn(rg_g, "/Script/Engine.AnimInstance", "Montage_Stop", 360, -260, {"InBlendOutTime": "0.05"})
r_s_tip0 = vnode(rg_g, "bTurningInPlace", True, 480, -260, {"bTurningInPlace": "false"})
r_s_t = vnode(rg_g, "bIsRagdoll", True, 640, -140, {"bIsRagdoll": "true"})
r_none = call_fn(rg_g, "/Script/Engine.CharacterMovementComponent", "SetMovementMode", 760, -140, {"NewMovementMode": "MOVE_None"})
r_nc = call_fn(rg_g, "/Script/Engine.PrimitiveComponent", "SetCollisionEnabled", 960, -140, {"NewType": "NoCollision"})
r_obj = call_fn(rg_g, "/Script/Engine.PrimitiveComponent", "SetCollisionObjectType", 1120, -140, {"Channel": "ECC_PhysicsBody"})
r_prof = call_fn(rg_g, "/Script/Engine.PrimitiveComponent", "SetCollisionProfileName", 1280, -140, {"InCollisionProfileName": "Ragdoll", "bUpdateOverlaps": "true"})
r_mce = call_fn(rg_g, "/Script/Engine.PrimitiveComponent", "SetCollisionEnabled", 1460, -140, {"NewType": "QueryAndPhysics"})
r_pel_lit = call_fn(rg_g, "/Script/Engine.KismetSystemLibrary", "MakeLiteralName", 1300, -260, {"Value": "pelvis"})
r_sim = call_fn(rg_g, "/Script/Engine.SkeletalMeshComponent", "SetAllBodiesBelowSimulatePhysics", 1660, -140, {"bNewSimulate": "true", "bIncludeSelf": "true"})
r_wake = call_fn(rg_g, "/Script/Engine.PrimitiveComponent", "WakeAllRigidBodies", 1920, -140)
r_damp = call_fn(rg_g, "/Script/Engine.PrimitiveComponent", "SetAngularDamping", 2040, -140, {"InDamping": "2.2"})
r_apvel = call_fn(rg_g, "/Script/Engine.PrimitiveComponent", "SetAllPhysicsLinearVelocity", 2180, -140, {"bAddToCurrent": "false"})
r_imp_sp = call_fn(rg_g, "/Script/Engine.PrimitiveComponent", "AddImpulse", 2400, -140, {"BoneName": "spine_03", "bVelChange": "true"})
r_imp_fl = call_fn(rg_g, "/Script/Engine.PrimitiveComponent", "AddImpulse", 2620, -140, {"BoneName": "foot_l", "bVelChange": "true"})
r_imp_fr = call_fn(rg_g, "/Script/Engine.PrimitiveComponent", "AddImpulse", 2840, -140, {"BoneName": "foot_r", "bVelChange": "true"})
link(rg_g, rg_ent, "then", rg_br, "execute")
link(rg_g, rg_is, "bIsRagdoll", rg_br, "Condition")
link(rg_g, rg_msh, "Mesh", r_ai_in, "self")
link(rg_g, r_in_vel, "ReturnValue", r_save_v, "LastRagdollVelocity")
link(rg_g, r_save_v, "Output_Get", r_vdot, "A")
link(rg_g, r_save_v, "Output_Get", r_lin_v, "A")
link(rg_g, r_lin_v, "ReturnValue", r_lin_dn, "A")
link(rg_g, r_in_fwd, "ReturnValue", r_vdot, "B")
link(rg_g, r_vdot, "ReturnValue", r_ge0, "A")
link(rg_g, r_ge0, "ReturnValue", r_sp_spd, "bPickA")
link(rg_g, r_in_fwd, "ReturnValue", r_sp_vec, "A")
link(rg_g, r_sp_spd, "ReturnValue", r_sp_vec, "B")
link(rg_g, r_sp_vec, "ReturnValue", r_sp_imp, "A")
link(rg_g, r_ge0, "ReturnValue", r_ft_spd, "bPickA")
link(rg_g, r_in_fwd, "ReturnValue", r_ft_imp, "A")
link(rg_g, r_ft_spd, "ReturnValue", r_ft_imp, "B")
link(rg_g, rg_br, "else", r_save_v, "execute")
link(rg_g, r_save_v, "then", r_mstop, "execute")
link(rg_g, r_ai_in, "ReturnValue", r_mstop, "self")
link(rg_g, r_mstop, "then", r_s_tip0, "execute")
link(rg_g, r_s_tip0, "then", r_s_t, "execute")
link(rg_g, r_s_t, "then", r_none, "execute")
link(rg_g, rg_cmc, "CharacterMovement", r_none, "self")
link(rg_g, r_none, "then", r_nc, "execute")
link(rg_g, rg_cap, "CapsuleComponent", r_nc, "self")
link(rg_g, r_nc, "then", r_obj, "execute")
link(rg_g, rg_msh, "Mesh", r_obj, "self")
link(rg_g, r_obj, "then", r_prof, "execute")
link(rg_g, rg_msh, "Mesh", r_prof, "self")
link(rg_g, r_prof, "then", r_mce, "execute")
link(rg_g, rg_msh, "Mesh", r_mce, "self")
link(rg_g, r_mce, "then", r_sim, "execute")
link(rg_g, rg_msh, "Mesh", r_sim, "self")
link(rg_g, r_pel_lit, "ReturnValue", r_sim, "InBoneName")
link(rg_g, r_sim, "then", r_wake, "execute")
link(rg_g, rg_msh, "Mesh", r_wake, "self")
link(rg_g, r_wake, "then", r_damp, "execute")
link(rg_g, rg_msh, "Mesh", r_damp, "self")
link(rg_g, r_damp, "then", r_apvel, "execute")
link(rg_g, rg_msh, "Mesh", r_apvel, "self")
link(rg_g, r_lin_dn, "ReturnValue", r_apvel, "NewVel")
link(rg_g, r_apvel, "then", r_imp_sp, "execute")
link(rg_g, rg_msh, "Mesh", r_imp_sp, "self")
link(rg_g, r_sp_imp, "ReturnValue", r_imp_sp, "Impulse")
link(rg_g, r_imp_sp, "then", r_imp_fl, "execute")
link(rg_g, rg_msh, "Mesh", r_imp_fl, "self")
link(rg_g, r_ft_imp, "ReturnValue", r_imp_fl, "Impulse")
link(rg_g, r_imp_fl, "then", r_imp_fr, "execute")
link(rg_g, rg_msh, "Mesh", r_imp_fr, "self")
link(rg_g, r_ft_imp, "ReturnValue", r_imp_fr, "Impulse")

# True -> Exit Ragdoll: SavePoseSnapshot("RagdollPose") -> determine face up -> stop physics -> re-center Mesh -> RagdollOnGround ? GetUp : Falling!
r_ai = call_fn(rg_g, "/Script/Engine.SkeletalMeshComponent", "GetAnimInstance", 160, 420)
r_snap = call_fn(rg_g, "/Script/Engine.AnimInstance", "SavePoseSnapshot", 360, 220, {"SnapshotName": "RagdollPose"})
r_srot = call_fn(rg_g, "/Script/Engine.SceneComponent", "GetSocketRotation", 360, 520, {"InSocketName": "pelvis"})
r_brrot = call_fn(rg_g, "/Script/Engine.KismetMathLibrary", "BreakRotator", 580, 520)
r_fu = call_fn(rg_g, "/Script/Engine.KismetMathLibrary", "Less_DoubleDouble", 940, 520, {"B": "0.0"})
r_s_fu = vnode(rg_g, "bRagdollFaceUp", True, 640, 220)
r_stop = call_fn(rg_g, "/Script/Engine.SkeletalMeshComponent", "SetAllBodiesSimulatePhysics", 880, 220, {"bNewSimulate": "false"})
r_mrel = call_fn(rg_g, "/Script/Engine.SceneComponent", "K2_SetRelativeLocationAndRotation", 1040, 220, {"NewLocation": "0,0,-92", "NewRotation": "0,-90,0", "bSweep": "false", "bTeleport": "true"})
r_obj2 = call_fn(rg_g, "/Script/Engine.PrimitiveComponent", "SetCollisionObjectType", 1220, 220, {"Channel": "ECC_Pawn"})
r_prof2 = call_fn(rg_g, "/Script/Engine.PrimitiveComponent", "SetCollisionProfileName", 1380, 220, {"InCollisionProfileName": "CharacterMesh", "bUpdateOverlaps": "true"})
r_mce2 = call_fn(rg_g, "/Script/Engine.PrimitiveComponent", "SetCollisionEnabled", 1540, 220, {"NewType": "QueryOnly"})
r_ce2 = call_fn(rg_g, "/Script/Engine.PrimitiveComponent", "SetCollisionEnabled", 1700, 220, {"NewType": "QueryAndPhysics"})
r_s_f = vnode(rg_g, "bIsRagdoll", True, 1880, 220, {"bIsRagdoll": "false"})
r_gnd = vnode(rg_g, "RagdollOnGround", False, 1880, 360)
r_br_gnd = spawn_key(rg_g, "NODE K2Node_IfThenElse", 2060, 220)
r_fall = call_fn(rg_g, "/Script/Engine.CharacterMovementComponent", "SetMovementMode", 2260, 420, {"NewMovementMode": "MOVE_Falling"})
r_lvel = vnode(rg_g, "LastRagdollVelocity", False, 2260, 540)
r_svel = vnode(rg_g, "Velocity", True, 2480, 420, class_path="/Script/Engine.MovementComponent")
r_walk = call_fn(rg_g, "/Script/Engine.CharacterMovementComponent", "SetMovementMode", 2260, 220, {"NewMovementMode": "MOVE_Walking"})
r_s_gu = vnode(rg_g, "bIsGettingUp", True, 2460, 220, {"bIsGettingUp": "true"})
r_br_fu = spawn_key(rg_g, "NODE K2Node_IfThenElse", 2680, 220)
r_gb = vnode(rg_g, "AM_GetUp_Back", False, 2680, 380)
r_gf = vnode(rg_g, "AM_GetUp_Front", False, 2680, 440)
r_pb = call_fn(rg_g, "/Script/Engine.Character", "PlayAnimMontage", 2920, 140, {"InPlayRate": "1.0", "StartSectionName": "None"})
r_pf = call_fn(rg_g, "/Script/Engine.Character", "PlayAnimMontage", 2920, 320, {"InPlayRate": "1.0", "StartSectionName": "None"})
r_seld = call_fn(rg_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 3180, 240)
r_subl = call_fn(rg_g, "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 3360, 240, {"B": "0.30"})
r_fmaxl = call_fn(rg_g, "/Script/Engine.KismetMathLibrary", "FMax", 3520, 240, {"B": "0.6"})
r_s_at = vnode(rg_g, "ActionTimer", True, 3700, 220)

link(rg_g, rg_msh, "Mesh", r_ai, "self")
link(rg_g, rg_br, "then", r_snap, "execute")
link(rg_g, r_ai, "ReturnValue", r_snap, "self")
link(rg_g, rg_msh, "Mesh", r_srot, "self")
link(rg_g, r_srot, "ReturnValue", r_brrot, "InRot")
link(rg_g, r_brrot, "Roll", r_fu, "A")
link(rg_g, r_snap, "then", r_s_fu, "execute")
link(rg_g, r_fu, "ReturnValue", r_s_fu, "bRagdollFaceUp")
link(rg_g, r_s_fu, "then", r_stop, "execute")
link(rg_g, rg_msh, "Mesh", r_stop, "self")
link(rg_g, r_stop, "then", r_mrel, "execute")
link(rg_g, rg_msh, "Mesh", r_mrel, "self")
link(rg_g, r_mrel, "then", r_obj2, "execute")
link(rg_g, rg_msh, "Mesh", r_obj2, "self")
link(rg_g, r_obj2, "then", r_prof2, "execute")
link(rg_g, rg_msh, "Mesh", r_prof2, "self")
link(rg_g, r_prof2, "then", r_mce2, "execute")
link(rg_g, rg_msh, "Mesh", r_mce2, "self")
link(rg_g, r_mce2, "then", r_ce2, "execute")
link(rg_g, rg_cap, "CapsuleComponent", r_ce2, "self")
link(rg_g, r_ce2, "then", r_s_f, "execute")
link(rg_g, r_s_f, "then", r_br_gnd, "execute")
link(rg_g, r_gnd, "RagdollOnGround", r_br_gnd, "Condition")
link(rg_g, r_br_gnd, "else", r_fall, "execute")
link(rg_g, rg_cmc, "CharacterMovement", r_fall, "self")
link(rg_g, r_fall, "then", r_svel, "execute")
link(rg_g, rg_cmc, "CharacterMovement", r_svel, "self")
link(rg_g, r_lvel, "LastRagdollVelocity", r_svel, "Velocity")
link(rg_g, r_br_gnd, "then", r_walk, "execute")
link(rg_g, rg_cmc, "CharacterMovement", r_walk, "self")
link(rg_g, r_walk, "then", r_s_gu, "execute")
link(rg_g, r_s_gu, "then", r_br_fu, "execute")
link(rg_g, r_s_fu, "Output_Get", r_br_fu, "Condition")
link(rg_g, r_br_fu, "then", r_pb, "execute")
link(rg_g, r_gb, "AM_GetUp_Back", r_pb, "AnimMontage")
link(rg_g, r_br_fu, "else", r_pf, "execute")
link(rg_g, r_gf, "AM_GetUp_Front", r_pf, "AnimMontage")
link(rg_g, r_s_fu, "Output_Get", r_seld, "bPickA")
link(rg_g, r_pb, "ReturnValue", r_seld, "A")
link(rg_g, r_pf, "ReturnValue", r_seld, "B")
link(rg_g, r_seld, "ReturnValue", r_subl, "A")
link(rg_g, r_subl, "ReturnValue", r_fmaxl, "A")
link(rg_g, r_pb, "then", r_s_at, "execute")
link(rg_g, r_pf, "then", r_s_at, "execute")
link(rg_g, r_fmaxl, "ReturnValue", r_s_at, "ActionTimer")

# --- Wire Function 5: TriggerRoll()
rl_g = "TriggerRoll"
rl_ent = entry_id(rl_g)
rl_s = vnode(rl_g, "bIsRolling", True, 0, 0, {"bIsRolling": "true"})
rl_t = vnode(rl_g, "ActionTimer", True, 220, 0, {"ActionTimer": "0.95"})
rl_m = vnode(rl_g, "AM_Roll", False, 220, 140)
rl_p = call_fn(rl_g, "/Script/Engine.Character", "PlayAnimMontage", 460, 0, {"InPlayRate": "1.1", "StartSectionName": "None"})
link(rl_g, rl_ent, "then", rl_s, "execute")
link(rl_g, rl_s, "then", rl_t, "execute")
link(rl_g, rl_t, "then", rl_p, "execute")
link(rl_g, rl_m, "AM_Roll", rl_p, "AnimMontage")

# --- Wire EventGraph (conflict-free inputs ONLY! Zero F1-F12 / Tilde / Escape / Shift+F1!)
eg = "EventGraph"
# WASD Pressed/Released -> bMoveF/B/L/R
for y_idx, (key, var) in enumerate([("W", "bMoveF"), ("S", "bMoveB"), ("A", "bMoveL"), ("D", "bMoveR")]):
    kn = add_key(key, -900, y_idx * 220)
    sp = vnode(eg, var, True, -620, y_idx * 220, {var: "true"})
    sr = vnode(eg, var, True, -620, y_idx * 220 + 95, {var: "false"})
    link(eg, kn, "Pressed", sp, "execute")
    link(eg, kn, "Released", sr, "execute")

# LeftShift Sprint (hold)
k_sh = add_key("LeftShift", -900, 920)
link(eg, k_sh, "Pressed", vnode(eg, "bWantsSprint", True, -620, 920, {"bWantsSprint": "true"}), "execute")
link(eg, k_sh, "Released", vnode(eg, "bWantsSprint", True, -620, 1015, {"bWantsSprint": "false"}), "execute")

# LeftControl Walk toggle
k_lc = add_key("LeftControl", -900, 1140)
lc_g = vnode(eg, "bWantsWalk", False, -720, 1200)
lc_n = call_fn(eg, "/Script/Engine.KismetMathLibrary", "Not_PreBool", -540, 1200)
lc_s = vnode(eg, "bWantsWalk", True, -360, 1140)
link(eg, lc_g, "bWantsWalk", lc_n, "A")
link(eg, k_lc, "Pressed", lc_s, "execute")
link(eg, lc_n, "ReturnValue", lc_s, "bWantsWalk")

# RightMouseButton Aim/Strafe (hold)
k_rmb = add_key("RightMouseButton", -320, 920)
link(eg, k_rmb, "Pressed", vnode(eg, "bWantsAim", True, -40, 920, {"bWantsAim": "true"}), "execute")
link(eg, k_rmb, "Released", vnode(eg, "bWantsAim", True, -40, 1015, {"bWantsAim": "false"}), "execute")

# C Crouch toggle
k_c = add_key("C", -320, 1140)
c_gc = vnode(eg, "bIsCrouched", False, -120, 1240, class_path="/Script/Engine.Character")
c_br = spawn_key(eg, "NODE K2Node_IfThenElse", 60, 1140)
c_unc = call_fn(eg, "/Script/Engine.Character", "UnCrouch", 300, 1100, {"bClientSimulation": "false"})
c_cr = call_fn(eg, "/Script/Engine.Character", "Crouch", 300, 1220, {"bClientSimulation": "false"})
link(eg, k_c, "Pressed", c_br, "execute")
link(eg, c_gc, "bIsCrouched", c_br, "Condition")
link(eg, c_br, "then", c_unc, "execute")
link(eg, c_br, "else", c_cr, "execute")

# SpaceBar: TryMantle -> else Jump
k_sp = add_key("SpaceBar", 600, 1140)
sp_tm = call_fn(eg, "", "TryMantle", 840, 1140)
sp_br = spawn_key(eg, "NODE K2Node_IfThenElse", 1080, 1140)
sp_jp = call_fn(eg, "/Script/Engine.Character", "Jump", 1320, 1180)
link(eg, k_sp, "Pressed", sp_tm, "execute")
link(eg, sp_tm, "then", sp_br, "execute")
link(eg, sp_tm, "bStarted", sp_br, "Condition")
link(eg, sp_br, "else", sp_jp, "execute")

# R Ragdoll / GetUp (matching ALS_UE58!)
k_r = add_key("R", 600, 920)
link(eg, k_r, "Pressed", call_fn(eg, "", "ToggleRagdoll", 860, 920), "execute")

# X Roll (matching ALS_UE58!)
k_x = add_key("X", 600, 740)
link(eg, k_x, "Pressed", call_fn(eg, "", "TriggerRoll", 860, 740), "execute")

# [ / ] Overlay switcher (wraps 0..12! ] cycles 0->1->2->3->4->5 Rifle for S11 LeftHandIK, [ cycles backward)
k_lb = add_key("LeftBracket", 600, 480)
lb_g = vnode(eg, "OverlayIndex", False, 760, 560)
lb_sub = call_fn(eg, "/Script/Engine.KismetMathLibrary", "Subtract_IntInt", 940, 560, {"B": "1"})
lb_set = call_fn(eg, "", "SetOverlayState", 1140, 480)
link(eg, lb_g, "OverlayIndex", lb_sub, "A")
link(eg, k_lb, "Pressed", lb_set, "execute")
link(eg, lb_sub, "ReturnValue", lb_set, "NewIndex")

k_rb = add_key("RightBracket", 600, 260)
rb_g = vnode(eg, "OverlayIndex", False, 760, 340)
rb_add = call_fn(eg, "/Script/Engine.KismetMathLibrary", "Add_IntInt", 940, 340, {"B": "1"})
rb_set = call_fn(eg, "", "SetOverlayState", 1140, 260)
link(eg, rb_g, "OverlayIndex", rb_add, "A")
link(eg, k_rb, "Pressed", rb_set, "execute")
link(eg, rb_add, "ReturnValue", rb_set, "NewIndex")

# ReceiveTick: UpdateLocomotion(DeltaSeconds) + AddMovementInput from WASD + ControlRotation!
ev_tk = find_ev(eg, "Tick")
if ev_tk:
    tk_ul = call_fn(eg, "", "UpdateLocomotion", 220, 0)
    tk_cr = call_fn(eg, "/Script/Engine.Pawn", "GetControlRotation", 220, 140)
    tk_br = call_fn(eg, "/Script/Engine.KismetMathLibrary", "BreakRotator", 400, 140)
    tk_yr = call_fn(eg, "/Script/Engine.KismetMathLibrary", "MakeRotator", 580, 140, {"Roll": "0.0", "Pitch": "0.0"})
    tk_fv = call_fn(eg, "/Script/Engine.KismetMathLibrary", "GetForwardVector", 760, 100)
    tk_rv = call_fn(eg, "/Script/Engine.KismetMathLibrary", "GetRightVector", 760, 220)
    gf_b = vnode(eg, "bMoveF", False, 580, 320)
    gb_b = vnode(eg, "bMoveB", False, 580, 400)
    gl_b = vnode(eg, "bMoveL", False, 580, 480)
    gr_b = vnode(eg, "bMoveR", False, 580, 560)
    sf_f = call_fn(eg, "/Script/Engine.KismetMathLibrary", "SelectFloat", 760, 320, {"A": "1.0", "B": "0.0"})
    sb_f = call_fn(eg, "/Script/Engine.KismetMathLibrary", "SelectFloat", 760, 400, {"A": "1.0", "B": "0.0"})
    sub_fb = call_fn(eg, "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 940, 360)
    sr_f = call_fn(eg, "/Script/Engine.KismetMathLibrary", "SelectFloat", 760, 480, {"A": "1.0", "B": "0.0"})
    sl_f = call_fn(eg, "/Script/Engine.KismetMathLibrary", "SelectFloat", 760, 560, {"A": "1.0", "B": "0.0"})
    sub_rl = call_fn(eg, "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 940, 520)
    ami_f = call_fn(eg, "/Script/Engine.Pawn", "AddMovementInput", 1140, 0, {"bForce": "false"})
    ami_r = call_fn(eg, "/Script/Engine.Pawn", "AddMovementInput", 1400, 0, {"bForce": "false"})
    link(eg, ev_tk, "then", tk_ul, "execute")
    link(eg, ev_tk, "DeltaSeconds", tk_ul, "DeltaTime")
    link(eg, tk_cr, "ReturnValue", tk_br, "InRot")
    link(eg, tk_br, "Yaw", tk_yr, "Yaw")
    link(eg, tk_yr, "ReturnValue", tk_fv, "InRot")
    link(eg, tk_yr, "ReturnValue", tk_rv, "InRot")
    link(eg, gf_b, "bMoveF", sf_f, "bPickA")
    link(eg, gb_b, "bMoveB", sb_f, "bPickA")
    link(eg, sf_f, "ReturnValue", sub_fb, "A")
    link(eg, sb_f, "ReturnValue", sub_fb, "B")
    link(eg, gr_b, "bMoveR", sr_f, "bPickA")
    link(eg, gl_b, "bMoveL", sl_f, "bPickA")
    link(eg, sr_f, "ReturnValue", sub_rl, "A")
    link(eg, sl_f, "ReturnValue", sub_rl, "B")
    tk_g_rg = vnode(eg, "bIsRagdoll", False, 920, -140)
    tk_g_gu = vnode(eg, "bIsGettingUp", False, 920, -80)
    tk_blk_mv = call_fn(eg, "/Script/Engine.KismetMathLibrary", "BooleanOR", 1080, -110)
    tk_can_mv = call_fn(eg, "/Script/Engine.KismetMathLibrary", "Not_PreBool", 1220, -110)
    tk_br_mv = spawn_key(eg, "NODE K2Node_IfThenElse", 1080, 0)
    link(eg, tk_g_rg, "bIsRagdoll", tk_blk_mv, "A")
    link(eg, tk_g_gu, "bIsGettingUp", tk_blk_mv, "B")
    link(eg, tk_blk_mv, "ReturnValue", tk_can_mv, "A")
    link(eg, tk_ul, "then", tk_br_mv, "execute")
    link(eg, tk_can_mv, "ReturnValue", tk_br_mv, "Condition")
    link(eg, tk_br_mv, "then", ami_f, "execute")
    link(eg, tk_fv, "ReturnValue", ami_f, "WorldDirection")
    link(eg, sub_fb, "ReturnValue", ami_f, "ScaleValue")
    link(eg, ami_f, "then", ami_r, "execute")
    link(eg, tk_rv, "ReturnValue", ami_r, "WorldDirection")
    link(eg, sub_rl, "ReturnValue", ami_r, "ScaleValue")
    # Mouse Look (DeltaX -> Yaw, DeltaY * -1.0 -> Pitch)
    m_gpc = call_fn(eg, "/Script/Engine.GameplayStatics", "GetPlayerController", 1640, 140, {"PlayerIndex": "0"})
    m_gmd = call_fn(eg, "/Script/Engine.PlayerController", "GetInputMouseDelta", 1860, 140)
    m_neg = call_fn(eg, "/Script/Engine.KismetMathLibrary", "Multiply_DoubleDouble", 2080, 220, {"B": "-1.0"})
    m_acy = call_fn(eg, "/Script/Engine.Pawn", "AddControllerYawInput", 1880, 0)
    m_acp = call_fn(eg, "/Script/Engine.Pawn", "AddControllerPitchInput", 2140, 0)
    link(eg, m_gpc, "ReturnValue", m_gmd, "self")
    link(eg, m_gmd, "DeltaY", m_neg, "A")
    link(eg, ami_r, "then", m_acy, "execute")
    link(eg, tk_br_mv, "else", m_acy, "execute")
    link(eg, m_gmd, "DeltaX", m_acy, "Val")
    link(eg, m_acy, "then", m_acp, "execute")
    link(eg, m_neg, "ReturnValue", m_acp, "Val")

ev_bp = find_ev(eg, "BeginPlay")
if not ev_bp:
    ev_bp = spawn_key(eg, "SPAWN K2Node_Event|Event BeginPlay", -900, 1450)
if ev_bp:
    bp_warm5 = call_fn(eg, "", "SetOverlayState", -660, 1350, {"NewIndex": "5"})
    bp_warm9 = call_fn(eg, "", "SetOverlayState", -440, 1350, {"NewIndex": "9"})
    bp_warm0 = call_fn(eg, "", "SetOverlayState", -220, 1350, {"NewIndex": "0"})
    bp_rst_rg = vnode(eg, "bIsRagdoll", True, -220, 1260, {"bIsRagdoll": "false"})
    bp_rst_gu = vnode(eg, "bIsGettingUp", True, -20, 1260, {"bIsGettingUp": "false"})
    bp_rst_at = vnode(eg, "ActionTimer", True, 180, 1260, {"ActionTimer": "0.0"})
    bp_gpc = call_fn(eg, "/Script/Engine.GameplayStatics", "GetPlayerController", -660, 1540, {"PlayerIndex": "0"})
    bp_pcm = vnode(eg, "PlayerCameraManager", False, -420, 1540, class_path="/Script/Engine.PlayerController")
    bp_isv = call_fn(eg, "/Script/Engine.KismetSystemLibrary", "IsValid", -200, 1540)
    bp_br = spawn_key(eg, "NODE K2Node_IfThenElse", 20, 1450)
    bp_vmin = vnode(eg, "ViewPitchMin", True, 260, 1450, {"ViewPitchMin": "-75.0"}, class_path="/Script/Engine.PlayerCameraManager")
    bp_vmax = vnode(eg, "ViewPitchMax", True, 500, 1450, {"ViewPitchMax": "75.0"}, class_path="/Script/Engine.PlayerCameraManager")
    bp_msh = vnode(eg, "Mesh", False, 500, 1580, class_path="/Script/Engine.Character")
    bp_slf = spawn_key(eg, "NODE K2Node_Self", 500, 1660)
    bp_prq = call_fn(eg, "/Script/Engine.ActorComponent", "AddTickPrerequisiteActor", -100, 1350)
    link(eg, bp_gpc, "ReturnValue", bp_pcm, "self")
    link(eg, bp_pcm, "PlayerCameraManager", bp_isv, "Object")
    link(eg, ev_bp, "then", bp_warm5, "execute")
    link(eg, bp_warm5, "then", bp_warm9, "execute")
    link(eg, bp_warm9, "then", bp_warm0, "execute")
    link(eg, bp_warm0, "then", bp_rst_rg, "execute")
    link(eg, bp_rst_rg, "then", bp_rst_gu, "execute")
    link(eg, bp_rst_gu, "then", bp_rst_at, "execute")
    link(eg, bp_rst_at, "then", bp_prq, "execute")
    link(eg, bp_msh, "Mesh", bp_prq, "self")
    link(eg, bp_slf, "self", bp_prq, "PrerequisiteActor")
    link(eg, bp_prq, "then", bp_br, "execute")
    link(eg, bp_isv, "ReturnValue", bp_br, "Condition")
    link(eg, bp_br, "then", bp_vmin, "execute")
    link(eg, bp_pcm, "PlayerCameraManager", bp_vmin, "self")
    link(eg, bp_vmin, "then", bp_vmax, "execute")
    link(eg, bp_pcm, "PlayerCameraManager", bp_vmax, "self")

bp_rep = json.loads(GL.compile_blueprint_with_report_to_json(BP_PATH))
if not bp_rep.get("ok"):
    raise RuntimeError(f"BP_DistilledALS compile failed: {bp_rep}")
EA.save_asset(BP_PATH, only_if_is_dirty=False)

print(json.dumps({
    "ok": True,
    "pcm": PCM_PATH,
    "pcm_compile": pcm_rep,
    "bp": BP_PATH,
    "bp_compile": bp_rep,
}))
