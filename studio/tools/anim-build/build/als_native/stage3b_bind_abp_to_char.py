"""Stage 3b (In-Editor): Bind ABP_DistilledALS directly to BP_DistilledALS gameplay state
(bIsMantling, bIsRagdoll, bIsRolling, bIsGettingUp, bIsSliding, OverlayIndex, bWantsAim -> bIsAiming)
and wire the live SpaceBar slide-jump-cancel check + Crouch-while-sprinting slide trigger once
BPC_ALS_SlideAction is mounted (or safely read BP_DistilledALS properties every frame).

Runs right after stage3_als_character_and_camera.py (before stage4 or re-run after stage4).
"""

import json
import unreal

P = PARAMS
TARGET_ROOT = P["target_root"].rstrip("/")
ABP_PATH = f"{TARGET_ROOT}/ABP_DistilledALS"
BP_PATH = f"{TARGET_ROOT}/BP_DistilledALS"

EA = unreal.EditorAssetLibrary
B = unreal.BlueprintService
GC = unreal.AnimLocoGaspCoreLibrary
GL = unreal.AnimBuildGraphLibrary

abp = unreal.load_asset(ABP_PATH)
bp_char = unreal.load_asset(BP_PATH)
if not abp or not bp_char:
    raise RuntimeError("Missing ABP_DistilledALS or BP_DistilledALS")

def jcall(fn, payload):
    raw = fn(json.dumps(payload, ensure_ascii=False))
    data = json.loads(raw)
    if not data.get("ok"):
        raise RuntimeError(f"GaspCore call failed: {data}")
    return data

def link(graph, src, sp, dst, dp):
    jcall(GC.spawn_and_wire_k2_nodes, {
        "blueprint": ABP_PATH, "graph": graph,
        "links": [{"source_id": src, "source_pin": sp, "target_id": dst, "target_pin": dp}],
        "target_path": ABP_PATH, "dry_run": False,
    })

def vnode(graph, vname, is_set, x, y, pin_defaults=None, class_path=""):
    return jcall(GC.add_k2_variable_node, {
        "blueprint": ABP_PATH, "graph": graph, "variable": vname,
        "class_path": class_path, "is_set": is_set,
        "x": x, "y": y, "pin_defaults": pin_defaults or {}, "target_path": ABP_PATH, "dry_run": False,
    })["id"]

def entry_id(graph):
    return next(str(n.node_id) for n in B.get_nodes_in_graph(ABP_PATH, graph, 0, "", False) if "FunctionEntry" in str(n.node_type))

def call_fn(graph, cls_path, fn_name, x, y, pin_defaults=None):
    return jcall(GC.add_k2_call_function_node, {
        "blueprint": ABP_PATH, "graph": graph, "class_path": cls_path,
        "function_name": fn_name, "x": x, "y": y,
        "pin_defaults": pin_defaults or {}, "target_path": ABP_PATH, "dry_run": False,
    })["id"]

# Create SyncFromCharacter() helper on ABP_DistilledALS
fn = "SyncFromCharacter"
existing_fns = [str(getattr(n, "graph_name", n)) for n in (B.list_graphs(ABP_PATH) or [])] if hasattr(B, "list_graphs") else []
if fn not in existing_fns:
    B.create_function_graph(ABP_PATH, fn)
    unreal.BlueprintEditorLibrary.compile_blueprint(abp)
else:
    for n in list(B.get_nodes_in_graph(ABP_PATH, fn, 0, "", False)):
        if "FunctionEntry" not in str(n.node_type):
            B.delete_node(ABP_PATH, fn, str(n.node_id))

ent = entry_id(fn)
g_ow = vnode(fn, "OwnerChar", False, -560, 120)
cst = B.create_node_by_key(ABP_PATH, fn, "SPAWN K2Node_DynamicCast|Cast To BP_DistilledALS", -320, 0)
if not cst:
    raise RuntimeError("Could not spawn Cast To BP_DistilledALS")
link(fn, ent, "then", cst, "execute")
link(fn, g_ow, "OwnerChar", cst, "Object")
B.refresh_node(ABP_PATH, fn, cst)

char_cls = f"{BP_PATH}.BP_DistilledALS_C"
prev = (cst, "then")
fields = [
    ("bIsMantling", "bIsMantling"),
    ("bIsRagdoll", "bIsRagdoll"),
    ("bIsRolling", "bIsRolling"),
    ("bIsGettingUp", "bIsGettingUp"),
    ("bIsSliding", "bIsSliding"),
    ("OverlayIndex", "OverlayIndex"),
    ("bWantsAim", "bIsAiming"),
]
for i, (src_v, dst_v) in enumerate(fields):
    x = 40 + i * 260
    gv = vnode(fn, src_v, False, x - 40, 160, class_path=char_cls)
    sv = vnode(fn, dst_v, True, x, 0)
    link(fn, cst, "AsBP Distilled ALS", gv, "self")
    link(fn, prev[0], prev[1], sv, "execute")
    link(fn, gv, src_v, sv, dst_v)
    prev = (sv, "then")

# Live HandIK_Left socket tracking from BP_DistilledALS.HeldSkeletalMesh -> Mesh.TransformToBoneSpace("hand_r")
xb = 40 + len(fields) * 260
g_hsk = vnode(fn, "HeldSkeletalMesh", False, xb, 160, class_path=char_cls)
g_msh = vnode(fn, "Mesh", False, xb, 240, class_path="/Script/Engine.Character")
isv_hsk = call_fn(fn, "/Script/Engine.KismetSystemLibrary", "IsValid", xb + 180, 160)
br_vld = B.create_node_by_key(ABP_PATH, fn, "NODE K2Node_IfThenElse", xb + 180, 0)
s_bhl_f = vnode(fn, "bHasLiveHandIKL", True, xb + 380, 100, {"bHasLiveHandIKL": "false"})
has_sock = call_fn(fn, "/Script/Engine.SceneComponent", "DoesSocketExist", xb + 380, 260, {"InSocketName": "HandIK_Left"})
s_bhl = vnode(fn, "bHasLiveHandIKL", True, xb + 560, 0)
br_ik = B.create_node_by_key(ABP_PATH, fn, "NODE K2Node_IfThenElse", xb + 780, 0)
wxf = call_fn(fn, "/Script/Engine.SceneComponent", "GetSocketTransform", xb + 980, 160, {"InSocketName": "HandIK_Left", "TransformSpace": "RTS_World"})
bxf = call_fn(fn, "/Script/Engine.KismetMathLibrary", "BreakTransform", xb + 1200, 160)
t2b = call_fn(fn, "/Script/Engine.SkinnedMeshComponent", "TransformToBoneSpace", xb + 1420, 160, {"BoneName": "hand_r"})
s_vhl = vnode(fn, "LiveHandIKTargetL", True, xb + 1660, 0)

link(fn, cst, "AsBP Distilled ALS", g_hsk, "self")
link(fn, cst, "AsBP Distilled ALS", g_msh, "self")
link(fn, g_hsk, "HeldSkeletalMesh", isv_hsk, "Object")
link(fn, prev[0], prev[1], br_vld, "execute")
link(fn, isv_hsk, "ReturnValue", br_vld, "Condition")
link(fn, br_vld, "else", s_bhl_f, "execute")
link(fn, br_vld, "then", s_bhl, "execute")
link(fn, g_hsk, "HeldSkeletalMesh", has_sock, "self")
link(fn, has_sock, "ReturnValue", s_bhl, "bHasLiveHandIKL")
link(fn, s_bhl, "then", br_ik, "execute")
link(fn, s_bhl, "Output_Get", br_ik, "Condition")
link(fn, g_hsk, "HeldSkeletalMesh", wxf, "self")
link(fn, wxf, "ReturnValue", bxf, "InTransform")
link(fn, g_msh, "Mesh", t2b, "self")
link(fn, bxf, "Location", t2b, "InPosition")
link(fn, bxf, "Rotation", t2b, "InRotation")
link(fn, br_ik, "then", s_vhl, "execute")
link(fn, t2b, "OutPosition", s_vhl, "LiveHandIKTargetL")

# Insert call to SyncFromCharacter right after OwnerChar is set inside EventGraph.BlueprintUpdateAnimation!
# Cleanest: rebuild EventGraph execution sequence so order is exact:
# BlueprintUpdateAnimation -> CachedDelta -> CastToChar -> OwnerChar -> SyncFromCharacter -> UpdateEssentialValues -> UpdateOverlayAndHandIK -> UpdateFootIK
eg = "EventGraph"
for n in list(B.get_nodes_in_graph(ABP_PATH, eg, 0, "", False)):
    if "Event" not in str(n.node_type):
        B.delete_node(ABP_PATH, eg, str(n.node_id))

_upd_cands = [
    str(n.node_id)
    for n in B.get_nodes_in_graph(ABP_PATH, eg, 0, "", False)
    if "BlueprintUpdateAnimation" in str(n.node_title) or "Blueprint Update Animation" in str(n.node_title)
]
for _dup in _upd_cands[1:]:
    B.delete_node(ABP_PATH, eg, _dup)
ev_upd = _upd_cands[0] if _upd_cands else B.create_node_by_key(ABP_PATH, eg, "SPAWN K2Node_Event|Event Blueprint Update Animation", -600, 0)
B.disconnect_pin(ABP_PATH, eg, ev_upd, "then")
s_dt = vnode(eg, "CachedDelta", True, -320, 0)
own_p = call_fn(eg, "/Script/Engine.AnimInstance", "TryGetPawnOwner", -320, 140)
cst_c = B.create_node_by_key(ABP_PATH, eg, "SPAWN K2Node_DynamicCast|Cast To Character", -80, 0)
s_ow = vnode(eg, "OwnerChar", True, 180, 0)
c_sy = call_fn(eg, "", "SyncFromCharacter", 420, 0)
c_ev = call_fn(eg, "", "UpdateEssentialValues", 680, 0)
c_ov = call_fn(eg, "", "UpdateOverlayAndHandIK", 940, 0)
c_fk = call_fn(eg, "", "UpdateFootIK", 1200, 0)
link(eg, ev_upd, "then", s_dt, "execute")
link(eg, ev_upd, "DeltaTimeX", s_dt, "CachedDelta")
link(eg, s_dt, "then", cst_c, "execute")
link(eg, own_p, "ReturnValue", cst_c, "Object")
B.refresh_node(ABP_PATH, eg, cst_c)
link(eg, cst_c, "then", s_ow, "execute")
link(eg, cst_c, "AsCharacter", s_ow, "OwnerChar")
link(eg, s_ow, "then", c_sy, "execute")
link(eg, c_sy, "then", c_ev, "execute")
link(eg, c_ev, "then", c_ov, "execute")
link(eg, c_ov, "then", c_fk, "execute")

rep = json.loads(GL.compile_blueprint_with_report_to_json(ABP_PATH))
if not rep.get("ok"):
    raise RuntimeError(f"ABP_DistilledALS bind compile failed: {rep}")
EA.save_asset(ABP_PATH, only_if_is_dirty=False)
print(json.dumps({"ok": True, "abp": ABP_PATH, "compile": rep}))
