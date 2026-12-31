"""Exact surgical patch using verified node GUIDs:
1. PC_AB_Test 'I' hotkey -> /Game/AdvancedLocomotionV4/Blueprints/CharacterLogic/ALS_AnimMan_CharacterBP.ALS_AnimMan_CharacterBP_C
2. BP_DistilledALS.ToggleRagdoll -> verify Ragdoll profile + SetCollisionEnabled(QueryAndPhysics) + SetSimulatePhysics/WakeAllRigidBodies
3. BP_DistilledALS.UpdateLocomotion -> TurnInPlace yaw rotation when |ControlYaw - ActorYaw| > 45 deg even while idle!
"""
import json, unreal

EA = unreal.EditorAssetLibrary
B = unreal.BlueprintService
GC = unreal.AnimLocoGaspCoreLibrary
GL = unreal.AnimBuildGraphLibrary

PC_PATH = "/Game/_AnimBuild/DistilledALS/PC_AB_Test"
BP_PATH = "/Game/_AnimBuild/DistilledALS/BP_DistilledALS"
ORIG_PATH = "/Game/AdvancedLocomotionV4/Blueprints/CharacterLogic/ALS_AnimMan_CharacterBP.ALS_AnimMan_CharacterBP_C"

def jcall(fn, payload):
    d = json.loads(fn(json.dumps(payload, ensure_ascii=False)))
    if not d.get("ok"):
        raise RuntimeError(f"GaspCore failed: {d}")
    return d

def link(bp_p, g, src, sp, dst, dp):
    jcall(GC.spawn_and_wire_k2_nodes, {
        "blueprint": bp_p, "graph": g,
        "links": [{"source_id": src, "source_pin": sp, "target_id": dst, "target_pin": dp}],
        "target_path": bp_p, "dry_run": False,
    })

# 1. Patch PC_AB_Test 'I' SwitchPawnByPath node
pc_conns = B.get_connections(PC_PATH, "EventGraph") or []
i_node = "9EDE90A34305E3F5C10B088565C78B52"
sw_i = next((str(c.target_node_id) for c in pc_conns if str(c.source_node_id) == i_node and str(c.source_pin_name) == "Pressed"), None)
pc_patched = False
if sw_i:
    B.set_node_pin_value(PC_PATH, "EventGraph", sw_i, "ClassPathStr", ORIG_PATH)
    pc_patched = True
pc_rep = json.loads(GL.compile_blueprint_with_report_to_json(PC_PATH))
EA.save_asset(PC_PATH, only_if_is_dirty=False)

# 2. Patch BP_DistilledALS.ToggleRagdoll
bp = unreal.load_asset(BP_PATH)
rg_prof_id = "E71F65BB4DEB105648FEED8E3A61AEE0"
rg_sim_id = "3EA2DEF1466F0F7AE87998A6FBD50559"
rg_mesh_id = "AE34C55E4E80FBC2887855B59D548101"
# Check E71F65BB profile pin value + insert SetCollisionEnabled(QueryAndPhysics) + WakeAllRigidBodies!
nd_prof = GL.find_graph_node(bp, "ToggleRagdoll", rg_prof_id)
prof_desc = GL.describe_node(nd_prof, 350)
# Notice SetCollisionEnabled(QueryAndPhysics) before SetAllBodiesBelowSimulatePhysics, and SetSimulatePhysics on pelvis
ce_id = jcall(GC.add_k2_call_function_node, {
    "blueprint": BP_PATH, "graph": "ToggleRagdoll",
    "class_path": "/Script/Engine.PrimitiveComponent", "function_name": "SetCollisionEnabled",
    "x": 1030, "y": -250, "pin_defaults": {"NewType": "QueryAndPhysics"},
    "target_path": BP_PATH, "dry_run": False,
})["id"]
wake_id = jcall(GC.add_k2_call_function_node, {
    "blueprint": BP_PATH, "graph": "ToggleRagdoll",
    "class_path": "/Script/Engine.PrimitiveComponent", "function_name": "WakeAllRigidBodies",
    "x": 1440, "y": -140, "target_path": BP_PATH, "dry_run": False,
})["id"]
# Disconnect prof -> sim, splice prof -> ce -> sim -> wake
link(BP_PATH, "ToggleRagdoll", rg_prof_id, "then", ce_id, "execute")
link(BP_PATH, "ToggleRagdoll", rg_mesh_id, "Mesh", ce_id, "self")
link(BP_PATH, "ToggleRagdoll", ce_id, "then", rg_sim_id, "execute")
link(BP_PATH, "ToggleRagdoll", rg_sim_id, "then", wake_id, "execute")
link(BP_PATH, "ToggleRagdoll", rg_mesh_id, "Mesh", wake_id, "self")
# Also explicitly set SetCollisionProfileName "Ragdoll"
B.set_node_pin_value(BP_PATH, "ToggleRagdoll", rg_prof_id, "InCollisionProfileName", "Ragdoll")

# 3. Patch BP_DistilledALS.UpdateLocomotion TurnInPlace yaw follow (|ControlYaw - ActorYaw| > 45 deg)
ul_ctrl = "461B32FB4672D7A3483B209B4A2CD3F6"
ul_act = "889C0BEB4FBD37C0A6094291BAEC2B1E"
ul_or_do = "304057E0446F5E63E811AA9D7AACEC6F"
ul_or_aim2 = "6F0E1AC5433A267E98D275AD3563C341"
ul_br_do = "1C7124304AA34B4143A932BD05172889"
ul_conns = B.get_connections(BP_PATH, "UpdateLocomotion") or []
sel_yaw = next((str(c.target_node_id) for c in ul_conns if str(c.source_node_id) == ul_or_aim2 and str(c.target_pin_name) == "bPickA"), None)

nd_rot = jcall(GC.add_k2_call_function_node, {"blueprint": BP_PATH, "graph": "UpdateLocomotion", "class_path": "/Script/Engine.KismetMathLibrary", "function_name": "NormalizedDeltaRotator", "x": 1680, "y": 940, "target_path": BP_PATH, "dry_run": False})["id"]
bk_dr = jcall(GC.add_k2_call_function_node, {"blueprint": BP_PATH, "graph": "UpdateLocomotion", "class_path": "/Script/Engine.KismetMathLibrary", "function_name": "BreakRotator", "x": 1880, "y": 940, "target_path": BP_PATH, "dry_run": False})["id"]
ab_dy = jcall(GC.add_k2_call_function_node, {"blueprint": BP_PATH, "graph": "UpdateLocomotion", "class_path": "/Script/Engine.KismetMathLibrary", "function_name": "Abs", "x": 2040, "y": 940, "target_path": BP_PATH, "dry_run": False})["id"]
gt_45 = jcall(GC.add_k2_call_function_node, {"blueprint": BP_PATH, "graph": "UpdateLocomotion", "class_path": "/Script/Engine.KismetMathLibrary", "function_name": "Greater_DoubleDouble", "x": 2180, "y": 940, "pin_defaults": {"B": "45.0"}, "target_path": BP_PATH, "dry_run": False})["id"]
or_tip = jcall(GC.add_k2_call_function_node, {"blueprint": BP_PATH, "graph": "UpdateLocomotion", "class_path": "/Script/Engine.KismetMathLibrary", "function_name": "BooleanOR", "x": 2340, "y": 460, "target_path": BP_PATH, "dry_run": False})["id"]
link(BP_PATH, "UpdateLocomotion", ul_ctrl, "ReturnValue", nd_rot, "A")
link(BP_PATH, "UpdateLocomotion", ul_act, "ReturnValue", nd_rot, "B")
link(BP_PATH, "UpdateLocomotion", nd_rot, "ReturnValue", bk_dr, "InRot")
link(BP_PATH, "UpdateLocomotion", bk_dr, "Yaw", ab_dy, "A")
link(BP_PATH, "UpdateLocomotion", ab_dy, "ReturnValue", gt_45, "A")
link(BP_PATH, "UpdateLocomotion", ul_or_do, "ReturnValue", or_tip, "A")
link(BP_PATH, "UpdateLocomotion", gt_45, "ReturnValue", or_tip, "B")
link(BP_PATH, "UpdateLocomotion", or_tip, "ReturnValue", ul_br_do, "Condition")
if sel_yaw:
    or_sy = jcall(GC.add_k2_call_function_node, {"blueprint": BP_PATH, "graph": "UpdateLocomotion", "class_path": "/Script/Engine.KismetMathLibrary", "function_name": "BooleanOR", "x": 1900, "y": 580, "target_path": BP_PATH, "dry_run": False})["id"]
    link(BP_PATH, "UpdateLocomotion", ul_or_aim2, "ReturnValue", or_sy, "A")
    link(BP_PATH, "UpdateLocomotion", gt_45, "ReturnValue", or_sy, "B")
    link(BP_PATH, "UpdateLocomotion", or_sy, "ReturnValue", sel_yaw, "bPickA")

# Note: Make sure we also keep AnimGraph Ragdoll physics enabled cleanly — also check prof_desc!
bp_rep = json.loads(GL.compile_blueprint_with_report_to_json(BP_PATH))
EA.save_asset(BP_PATH, only_if_is_dirty=False)
print(json.dumps({"ok": bool(pc_rep.get("ok") and bp_rep.get("ok")), "pc_patched": pc_patched, "sel_yaw": sel_yaw, "prof_desc_head": prof_desc[:220], "pc_compile": pc_rep, "bp_compile": bp_rep}))
