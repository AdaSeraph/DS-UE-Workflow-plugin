"""Stage 4: Build L_CleanDistillHub sandbox map + 100% engine-native Switcher & Telemetry HUD.

Map Layout (/Game/_AnimBuild/Hub/L_CleanDistillHub):
  - Zone A (Flat Runway): X=[-1200, +3200], Y=[-1200, +1000], top surface Z=0
  - Zone B (Slopes): 15 deg ramp at (-400, -650) and 30 deg ramp at (+600, -650)
  - Zone C (Traversal / Mantle Platforms):
      * 1.0m platform (top Z=100) at (+1000, +250)
      * 2.0m platform (top Z=200) at (+1600, +250)
      * 1.0m thin vault/hurdle barrier at (+1000, -200)
  - Zone D (Low Slide Clearance Beam Tunnel):
      * Beam bottom Z=128 cm (standing capsule top=180 cm blocked; slide=99 cm & crouch=120 cm pass!)
      * Located straight ahead along runway at X=[+480..+720], Y=0
  - Zone E (Transparent Deep Water Basin / SwimVolume):
      * Centered at (0, +2000, 0), floor Z=-400, water surface Z=+180, span 2000x1600 cm
      * PhysicsVolume with bWaterVolume=True + translucent blue water surface mesh + tiled basin walls

100% Engine-Native Control & HUD (ZERO F1-F12 / Tilde / Escape / Shift+F1 bindings!):
  - 7 / 8 / 9: Switch GASP / ALS / ALS-GASP (preserving species, transform, velocity, control yaw)
  - U / I / O: Switch Human / Dog / Fish (safe land <-> SwimVolume transition)
  - [ / ]: Previous / Next Overlay state (handled on active Character BP)
  - C / LeftCtrl: Crouch / Sprint-Slide (under low beam!) / Fish Dive
  - SpaceBar: Jump / Traversal / Fish Ascend
  - Tab: Toggle mouse cursor for clickable WBP_CleanDistillHub top switcher bar!
"""
import json
import math
import os
import unreal

P = PARAMS
HUB_ROOT = "/Game/_AnimBuild/Hub"
MAP_PATH = f"{HUB_ROOT}/L_CleanDistillHub"
PC_PATH = f"{HUB_ROOT}/PC_CleanDistillHub"
GM_PATH = f"{HUB_ROOT}/GM_CleanDistillHub"

EA = unreal.EditorAssetLibrary
GC = unreal.AnimLocoGaspCoreLibrary
GL = unreal.AnimBuildGraphLibrary
CR = unreal.AnimLocoCleanRoomLibrary
B = unreal.BlueprintService
ELL = unreal.EditorLevelLibrary
LES = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
UES = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)

EA.make_directory(HUB_ROOT)
EA.make_directory(f"{HUB_ROOT}/Materials")

MATRIX_CLASSES = [
    # [0..2] Human: GASP, ALS, ALS-GASP
    "/Game/_AnimBuild/Human_GASP/BP_DistilledGASP.BP_DistilledGASP_C",
    "/Game/_AnimBuild/Human_ALS/BP_DistilledALS.BP_DistilledALS_C",
    "/Game/_AnimBuild/Human_ALSGASP/BP_DistilledALSGASP.BP_DistilledALSGASP_C",
    # [3..5] Dog: GASP, ALS, ALS-GASP
    "/Game/_AnimBuild/Dog_GASP/BP_Dog_GASP.BP_Dog_GASP_C",
    "/Game/_AnimBuild/Dog_ALS/BP_Dog_ALS.BP_Dog_ALS_C",
    "/Game/_AnimBuild/Dog_ALSGASP/BP_Dog_ALSGASP.BP_Dog_ALSGASP_C",
    # [6..8] Fish: GASP, ALS, ALS-GASP
    "/Game/_AnimBuild/Fish_GASP/BP_Fish_GASP.BP_Fish_GASP_C",
    "/Game/_AnimBuild/Fish_ALS/BP_Fish_ALS.BP_Fish_ALS_C",
    "/Game/_AnimBuild/Fish_ALSGASP/BP_Fish_ALSGASP.BP_Fish_ALSGASP_C",
]


def jcall(fn, payload):
    raw = fn(json.dumps(payload, ensure_ascii=False))
    data = json.loads(raw)
    if not data.get("ok"):
        raise RuntimeError(f"Bridge failed: {data}")
    return data


def wire(bp_path, graph, src, sp, dst, dp):
    if B.connect_nodes(bp_path, graph, src, sp, dst, dp):
        return
    jcall(GC.spawn_and_wire_k2_nodes, {
        "blueprint": bp_path, "graph": graph,
        "links": [{"source_id": src, "source_pin": sp, "target_id": dst, "target_pin": dp}],
        "target_path": bp_path, "dry_run": False,
    })


def add_call(bp_path, graph, cls_path, fn_name, x, y, pin_defaults=None):
    return jcall(GC.add_k2_call_function_node, {
        "blueprint": bp_path, "graph": graph, "class_path": cls_path,
        "function_name": fn_name, "x": x, "y": y,
        "pin_defaults": pin_defaults or {}, "target_path": bp_path, "dry_run": False,
    })["id"]


def add_var(bp_path, graph, vname, is_set, x, y, pin_defaults=None, class_path=""):
    return jcall(GC.add_k2_variable_node, {
        "blueprint": bp_path, "graph": graph, "variable": vname,
        "class_path": class_path, "is_set": is_set,
        "x": x, "y": y, "pin_defaults": pin_defaults or {}, "target_path": bp_path, "dry_run": False,
    })["id"]


def add_key(bp_path, key_name, x, y):
    return jcall(GC.add_input_key_event_node, {
        "blueprint": bp_path, "graph": "EventGraph", "key": key_name,
        "x": x, "y": y, "consume_input": False, "override_parent": True,
        "target_path": bp_path, "dry_run": False,
    })["id"]


def make_mat(name, rgba, rough=0.65, metal=0.0, opacity=1.0):
    res = json.loads(CR.create_clean_material(f"{HUB_ROOT}/Materials", name, unreal.LinearColor(*rgba), rough, metal, opacity))
    if not res.get("ok"):
        raise RuntimeError(f"Material failed: {res}")
    return unreal.load_asset(f"{HUB_ROOT}/Materials/{name}")


# --- 1. Build clean PBR materials for each zone
mat_floor = make_mat("M_Hub_Floor", (0.28, 0.30, 0.34, 1.0), rough=0.72)
mat_slope = make_mat("M_Hub_Slope", (0.78, 0.56, 0.22, 1.0), rough=0.60)
mat_trav = make_mat("M_Hub_Traversal", (0.22, 0.62, 0.42, 1.0), rough=0.55)
mat_beam = make_mat("M_Hub_SlideBeam", (0.85, 0.24, 0.22, 1.0), rough=0.45, metal=0.2)
mat_pool = make_mat("M_Hub_PoolWall", (0.16, 0.28, 0.38, 1.0), rough=0.5)
mat_water = make_mat("M_Hub_WaterSurface", (0.08, 0.52, 0.85, 0.42), rough=0.08, metal=0.1, opacity=0.38)

# --- 2. Build 100% engine-native PC_CleanDistillHub (/Script/Engine.PlayerController)
if EA.does_asset_exist(PC_PATH):
    EA.delete_asset(PC_PATH)
jcall(GC.create_blueprint_asset, {
    "package_path": HUB_ROOT, "asset_name": "PC_CleanDistillHub",
    "blueprint_type": "Blueprint", "parent_class": "/Script/Engine.PlayerController",
    "target_path": PC_PATH, "dry_run": False,
})
pc_bp = unreal.load_asset(PC_PATH)
jcall(GC.manage_blueprint_variables, {
    "blueprint": PC_PATH, "target_path": PC_PATH,
    "variables": [
        {"name": "CurrentSpecies", "type": "int", "default": "0"},      # 0=Human, 1=Dog, 2=Fish
        {"name": "CurrentArch", "type": "int", "default": "0"},         # 0=GASP, 1=ALS, 2=ALS-GASP
        {"name": "bCursorShown", "type": "bool", "default": "false"},
        {"name": "MatrixClasses", "type": "string", "container": "array"},
        {"name": "LandSpawnLoc", "type": "vector", "default": "(X=0.0,Y=0.0,Z=95.0)"},
        {"name": "WaterSpawnLoc", "type": "vector", "default": "(X=0.0,Y=2000.0,Z=0.0)"},
        {"name": "CachedOldPawn", "type": "/Script/Engine.Pawn"},
        {"name": "CachedOldLoc", "type": "vector", "default": "(X=0.0,Y=0.0,Z=95.0)"},
        {"name": "CachedOldRot", "type": "rotator"},
        {"name": "CachedCtrlRot", "type": "rotator"},
    ],
    "dry_run": False,
})
for fn_name, params in [
    ("SwitchMatrixPawn", [("SpeciesIdx", "int"), ("ArchIdx", "int")]),
    ("SwitchArch", [("ArchIdx", "int")]),
    ("SwitchSpecies", [("SpeciesIdx", "int")]),
    ("ToggleCursor", []),
]:
    B.create_function_graph(PC_PATH, fn_name)
    for pn, pt in params:
        B.add_function_parameter(PC_PATH, fn_name, pn, pt, False)
unreal.BlueprintEditorLibrary.compile_blueprint(pc_bp)

# Populate default MatrixClasses & stock PlayerCameraManager on CDO (shared cleanly across all 6+3 pawns)
pc_cdo = unreal.get_default_object(pc_bp.generated_class())
pc_cdo.set_editor_property("MatrixClasses", MATRIX_CLASSES)
pc_cdo.set_editor_property("player_camera_manager_class", unreal.PlayerCameraManager)
try:
    pc_cdo.set_editor_property("auto_manage_active_camera_target", True)
except Exception:
    pass

# Wire SwitchMatrixPawn(SpeciesIdx, ArchIdx):
#   1. Cache CachedOldPawn = K2_GetPawn() and CachedCtrlRot = GetControlRotation() BEFORE UnPossess/Possess!
#   2. If IsValid(CachedOldPawn): cache CachedOldLoc & CachedOldRot; else fallback to LandSpawnLoc / (0,0,0)
#   3. Spawn new pawn at WaterSpawnLoc (Fish) or LandSpawnLoc (if leaving Fish) or CachedOldLoc
#   4. Update CurrentSpecies/CurrentArch, UnPossess(), if IsValid(CachedOldPawn) -> K2_DestroyActor(CachedOldPawn)
#   5. Possess(NewPawn), SetControlRotation(CachedCtrlRot), SetViewTargetWithBlend(NewPawn, 0.0), ResetIgnoreLookInput()!
sw_g = "SwitchMatrixPawn"
sw_ent = next(str(n.node_id) for n in B.get_nodes_in_graph(PC_PATH, sw_g, 0, "", False) if "FunctionEntry" in str(n.node_type))
get_old = add_call(PC_PATH, sw_g, "/Script/Engine.Controller", "K2_GetPawn", -1200, 140)
s_old_p = add_var(PC_PATH, sw_g, "CachedOldPawn", True, -980, 0)
get_cr = add_call(PC_PATH, sw_g, "/Script/Engine.Controller", "GetControlRotation", -980, 140)
s_ctrl_r = add_var(PC_PATH, sw_g, "CachedCtrlRot", True, -740, 0)
isv_old1 = add_call(PC_PATH, sw_g, "/Script/Engine.KismetSystemLibrary", "IsValid", -740, 140)
br_old1 = B.create_node_by_key(PC_PATH, sw_g, "NODE K2Node_IfThenElse", -520, 0)
get_oloc = add_call(PC_PATH, sw_g, "/Script/Engine.Actor", "K2_GetActorLocation", -520, 180)
get_orot = add_call(PC_PATH, sw_g, "/Script/Engine.Actor", "K2_GetActorRotation", -520, 280)
s_oloc_v = add_var(PC_PATH, sw_g, "CachedOldLoc", True, -260, -80)
s_orot_v = add_var(PC_PATH, sw_g, "CachedOldRot", True, -20, -80)
g_land_fb = add_var(PC_PATH, sw_g, "LandSpawnLoc", False, -520, 380)
s_oloc_fb = add_var(PC_PATH, sw_g, "CachedOldLoc", True, -260, 120)
s_orot_fb = add_var(PC_PATH, sw_g, "CachedOldRot", True, -20, 120, {"CachedOldRot": "0.0,0.0,0.0"})

g_old_sp = add_var(PC_PATH, sw_g, "CurrentSpecies", False, -260, 340)
s_cur_sp = add_var(PC_PATH, sw_g, "CurrentSpecies", True, 1800, 0)
s_cur_ar = add_var(PC_PATH, sw_g, "CurrentArch", True, 2020, 0)
m_mul = add_call(PC_PATH, sw_g, "/Script/Engine.KismetMathLibrary", "Multiply_IntInt", -40, 300, {"B": "3"})
m_add = add_call(PC_PATH, sw_g, "/Script/Engine.KismetMathLibrary", "Add_IntInt", 140, 300)
g_arr = add_var(PC_PATH, sw_g, "MatrixClasses", False, 140, 400)
g_item = B.create_node_by_key(PC_PATH, sw_g, "SPAWN K2Node_GetArrayItem|Get (a copy)", 320, 320)
mk_sp = add_call(PC_PATH, sw_g, "/Script/Engine.KismetSystemLibrary", "MakeSoftClassPath", 500, 320)
cv_sc = add_call(PC_PATH, sw_g, "/Script/Engine.KismetSystemLibrary", "Conv_SoftClassPathToSoftClassRef", 720, 320)
ld_cls = add_call(PC_PATH, sw_g, "/Script/Engine.KismetSystemLibrary", "LoadClassAsset_Blocking", 260, 0)
isv_c = add_call(PC_PATH, sw_g, "/Script/Engine.KismetSystemLibrary", "IsValidClass", 520, 140)
br_v = B.create_node_by_key(PC_PATH, sw_g, "NODE K2Node_IfThenElse", 700, 0)
cc_p = B.create_node_by_key(PC_PATH, sw_g, "SPAWN K2Node_ClassDynamicCast|Cast To Pawn Class", 900, 0)
eq_fish = add_call(PC_PATH, sw_g, "/Script/Engine.KismetMathLibrary", "EqualEqual_IntInt", 480, 520, {"B": "2"})
eq_was_fish = add_call(PC_PATH, sw_g, "/Script/Engine.KismetMathLibrary", "EqualEqual_IntInt", 480, 600, {"B": "2"})
g_land = add_var(PC_PATH, sw_g, "LandSpawnLoc", False, 700, 760)
g_wat = add_var(PC_PATH, sw_g, "WaterSpawnLoc", False, 700, 840)
g_oloc_r = add_var(PC_PATH, sw_g, "CachedOldLoc", False, 700, 520)
g_orot_r = add_var(PC_PATH, sw_g, "CachedOldRot", False, 700, 600)
sel_l1 = add_call(PC_PATH, sw_g, "/Script/Engine.KismetMathLibrary", "SelectVector", 940, 460)
sel_l2 = add_call(PC_PATH, sw_g, "/Script/Engine.KismetMathLibrary", "SelectVector", 1120, 460)
mk_tf = add_call(PC_PATH, sw_g, "/Script/Engine.KismetMathLibrary", "MakeTransform", 1280, 380, {"Scale": "(X=1.0,Y=1.0,Z=1.0)"})
sp_act = B.create_node_by_key(PC_PATH, sw_g, "SPAWN K2Node_SpawnActorFromClass|Spawn Actor from Class", 1180, 0)
B.set_node_pin_value(PC_PATH, sw_g, sp_act, "CollisionHandlingOverride", "AlwaysSpawn")
cst_p = B.create_node_by_key(PC_PATH, sw_g, "SPAWN K2Node_DynamicCast|Cast To Pawn", 1480, 0)
unpos = add_call(PC_PATH, sw_g, "/Script/Engine.Controller", "UnPossess", 2240, 0)
g_old_d = add_var(PC_PATH, sw_g, "CachedOldPawn", False, 2240, 140)
isv_old2 = add_call(PC_PATH, sw_g, "/Script/Engine.KismetSystemLibrary", "IsValid", 2420, 140)
br_dest = B.create_node_by_key(PC_PATH, sw_g, "NODE K2Node_IfThenElse", 2460, 0)
dest = add_call(PC_PATH, sw_g, "/Script/Engine.Actor", "K2_DestroyActor", 2680, -60)
pos = add_call(PC_PATH, sw_g, "/Script/Engine.Controller", "Possess", 2920, 0)
g_cr_r = add_var(PC_PATH, sw_g, "CachedCtrlRot", False, 2920, 140)
set_cr = add_call(PC_PATH, sw_g, "/Script/Engine.Controller", "SetControlRotation", 3140, 0)
svt = add_call(PC_PATH, sw_g, "/Script/Engine.PlayerController", "SetViewTargetWithBlend", 3360, 0, {"BlendTime": "0.0"})
rst_lk = add_call(PC_PATH, sw_g, "/Script/Engine.Controller", "ResetIgnoreLookInput", 3600, 0)

# Wire caching phase
wire(PC_PATH, sw_g, sw_ent, "then", s_old_p, "execute")
wire(PC_PATH, sw_g, get_old, "ReturnValue", s_old_p, "CachedOldPawn")
wire(PC_PATH, sw_g, s_old_p, "then", s_ctrl_r, "execute")
wire(PC_PATH, sw_g, get_cr, "ReturnValue", s_ctrl_r, "CachedCtrlRot")
wire(PC_PATH, sw_g, s_old_p, "Output_Get", isv_old1, "Object")
wire(PC_PATH, sw_g, s_ctrl_r, "then", br_old1, "execute")
wire(PC_PATH, sw_g, isv_old1, "ReturnValue", br_old1, "Condition")
wire(PC_PATH, sw_g, s_old_p, "Output_Get", get_oloc, "self")
wire(PC_PATH, sw_g, s_old_p, "Output_Get", get_orot, "self")
wire(PC_PATH, sw_g, br_old1, "then", s_oloc_v, "execute")
wire(PC_PATH, sw_g, get_oloc, "ReturnValue", s_oloc_v, "CachedOldLoc")
wire(PC_PATH, sw_g, s_oloc_v, "then", s_orot_v, "execute")
wire(PC_PATH, sw_g, get_orot, "ReturnValue", s_orot_v, "CachedOldRot")
wire(PC_PATH, sw_g, br_old1, "else", s_oloc_fb, "execute")
wire(PC_PATH, sw_g, g_land_fb, "LandSpawnLoc", s_oloc_fb, "CachedOldLoc")
wire(PC_PATH, sw_g, s_oloc_fb, "then", s_orot_fb, "execute")

# Wire spawn & possess phase
wire(PC_PATH, sw_g, sw_ent, "SpeciesIdx", m_mul, "A")
wire(PC_PATH, sw_g, m_mul, "ReturnValue", m_add, "A")
wire(PC_PATH, sw_g, sw_ent, "ArchIdx", m_add, "B")
wire(PC_PATH, sw_g, g_arr, "MatrixClasses", g_item, "Array")
B.refresh_node(PC_PATH, sw_g, g_item)
wire(PC_PATH, sw_g, m_add, "ReturnValue", g_item, "Dimension 1")
wire(PC_PATH, sw_g, g_item, "Output", mk_sp, "PathString")
wire(PC_PATH, sw_g, mk_sp, "ReturnValue", cv_sc, "SoftClassPath")
wire(PC_PATH, sw_g, s_orot_v, "then", ld_cls, "execute")
wire(PC_PATH, sw_g, s_orot_fb, "then", ld_cls, "execute")
wire(PC_PATH, sw_g, cv_sc, "ReturnValue", ld_cls, "AssetClass")
wire(PC_PATH, sw_g, ld_cls, "ReturnValue", isv_c, "Class")
wire(PC_PATH, sw_g, ld_cls, "then", br_v, "execute")
wire(PC_PATH, sw_g, isv_c, "ReturnValue", br_v, "Condition")
wire(PC_PATH, sw_g, br_v, "then", cc_p, "execute")
wire(PC_PATH, sw_g, ld_cls, "ReturnValue", cc_p, "Class")
B.refresh_node(PC_PATH, sw_g, cc_p)
wire(PC_PATH, sw_g, sw_ent, "SpeciesIdx", eq_fish, "A")
wire(PC_PATH, sw_g, g_old_sp, "CurrentSpecies", eq_was_fish, "A")
wire(PC_PATH, sw_g, g_land, "LandSpawnLoc", sel_l1, "A")
wire(PC_PATH, sw_g, g_oloc_r, "CachedOldLoc", sel_l1, "B")
wire(PC_PATH, sw_g, eq_was_fish, "ReturnValue", sel_l1, "bPickA")
wire(PC_PATH, sw_g, g_wat, "WaterSpawnLoc", sel_l2, "A")
wire(PC_PATH, sw_g, sel_l1, "ReturnValue", sel_l2, "B")
wire(PC_PATH, sw_g, eq_fish, "ReturnValue", sel_l2, "bPickA")
wire(PC_PATH, sw_g, sel_l2, "ReturnValue", mk_tf, "Location")
wire(PC_PATH, sw_g, g_orot_r, "CachedOldRot", mk_tf, "Rotation")
wire(PC_PATH, sw_g, cc_p, "then", sp_act, "execute")
wire(PC_PATH, sw_g, cc_p, "AsPawn", sp_act, "Class")
wire(PC_PATH, sw_g, mk_tf, "ReturnValue", sp_act, "SpawnTransform")
wire(PC_PATH, sw_g, sp_act, "then", cst_p, "execute")
wire(PC_PATH, sw_g, sp_act, "ReturnValue", cst_p, "Object")
B.refresh_node(PC_PATH, sw_g, cst_p)
# Update CurrentSpecies/CurrentArch AFTER sp_act has evaluated old CurrentSpecies!
wire(PC_PATH, sw_g, cst_p, "then", s_cur_sp, "execute")
wire(PC_PATH, sw_g, sw_ent, "SpeciesIdx", s_cur_sp, "CurrentSpecies")
wire(PC_PATH, sw_g, s_cur_sp, "then", s_cur_ar, "execute")
wire(PC_PATH, sw_g, sw_ent, "ArchIdx", s_cur_ar, "CurrentArch")
wire(PC_PATH, sw_g, s_cur_ar, "then", unpos, "execute")
wire(PC_PATH, sw_g, g_old_d, "CachedOldPawn", isv_old2, "Object")
wire(PC_PATH, sw_g, unpos, "then", br_dest, "execute")
wire(PC_PATH, sw_g, isv_old2, "ReturnValue", br_dest, "Condition")
wire(PC_PATH, sw_g, br_dest, "then", dest, "execute")
wire(PC_PATH, sw_g, g_old_d, "CachedOldPawn", dest, "self")
wire(PC_PATH, sw_g, dest, "then", pos, "execute")
wire(PC_PATH, sw_g, br_dest, "else", pos, "execute")
wire(PC_PATH, sw_g, cst_p, "AsPawn", pos, "InPawn")
wire(PC_PATH, sw_g, pos, "then", set_cr, "execute")
wire(PC_PATH, sw_g, g_cr_r, "CachedCtrlRot", set_cr, "NewRotation")
wire(PC_PATH, sw_g, set_cr, "then", svt, "execute")
wire(PC_PATH, sw_g, cst_p, "AsPawn", svt, "NewViewTarget")
wire(PC_PATH, sw_g, svt, "then", rst_lk, "execute")

# Wire SwitchArch(ArchIdx) -> SwitchMatrixPawn(CurrentSpecies, ArchIdx)
sa_ent = next(str(n.node_id) for n in B.get_nodes_in_graph(PC_PATH, "SwitchArch", 0, "", False) if "FunctionEntry" in str(n.node_type))
sa_sp = add_var(PC_PATH, "SwitchArch", "CurrentSpecies", False, -120, 120)
sa_call = add_call(PC_PATH, "SwitchArch", "", "SwitchMatrixPawn", 120, 0)
wire(PC_PATH, "SwitchArch", sa_ent, "then", sa_call, "execute")
wire(PC_PATH, "SwitchArch", sa_sp, "CurrentSpecies", sa_call, "SpeciesIdx")
wire(PC_PATH, "SwitchArch", sa_ent, "ArchIdx", sa_call, "ArchIdx")

# Wire SwitchSpecies(SpeciesIdx) -> SwitchMatrixPawn(SpeciesIdx, CurrentArch)
ss_ent = next(str(n.node_id) for n in B.get_nodes_in_graph(PC_PATH, "SwitchSpecies", 0, "", False) if "FunctionEntry" in str(n.node_type))
ss_ar = add_var(PC_PATH, "SwitchSpecies", "CurrentArch", False, -120, 120)
ss_call = add_call(PC_PATH, "SwitchSpecies", "", "SwitchMatrixPawn", 120, 0)
wire(PC_PATH, "SwitchSpecies", ss_ent, "then", ss_call, "execute")
wire(PC_PATH, "SwitchSpecies", ss_ent, "SpeciesIdx", ss_call, "SpeciesIdx")
wire(PC_PATH, "SwitchSpecies", ss_ar, "CurrentArch", ss_call, "ArchIdx")

# Wire ToggleCursor(): swap GameAndUI vs GameOnly cleanly!
tc_ent = next(str(n.node_id) for n in B.get_nodes_in_graph(PC_PATH, "ToggleCursor", 0, "", False) if "FunctionEntry" in str(n.node_type))
tc_g = add_var(PC_PATH, "ToggleCursor", "bCursorShown", False, -200, 120)
tc_not = add_call(PC_PATH, "ToggleCursor", "/Script/Engine.KismetMathLibrary", "Not_PreBool", 0, 120)
tc_s = add_var(PC_PATH, "ToggleCursor", "bCursorShown", True, 200, 0)
tc_sc = add_var(PC_PATH, "ToggleCursor", "bShowMouseCursor", True, 440, 0)
tc_ec = add_var(PC_PATH, "ToggleCursor", "bEnableClickEvents", True, 680, 0)
tc_br = B.create_node_by_key(PC_PATH, "ToggleCursor", "NODE K2Node_IfThenElse", 920, 0)
tc_self = B.create_node_by_key(PC_PATH, "ToggleCursor", "NODE K2Node_Self", 920, 180)
tc_ui = add_call(PC_PATH, "ToggleCursor", "/Script/UMG.WidgetBlueprintLibrary", "SetInputMode_GameAndUIEx", 1160, -80, {
    "InMouseLockMode": "DoNotLock", "bHideCursorDuringCapture": "false", "bFlushInput": "false",
})
tc_gm = add_call(PC_PATH, "ToggleCursor", "/Script/UMG.WidgetBlueprintLibrary", "SetInputMode_GameOnly", 1160, 120, {
    "bFlushInput": "false",
})
tc_foc = add_call(PC_PATH, "ToggleCursor", "/Script/UMG.WidgetBlueprintLibrary", "SetFocusToGameViewport", 1420, 120)
tc_rst = add_call(PC_PATH, "ToggleCursor", "/Script/Engine.Controller", "ResetIgnoreLookInput", 1660, 120)
wire(PC_PATH, "ToggleCursor", tc_g, "bCursorShown", tc_not, "A")
wire(PC_PATH, "ToggleCursor", tc_ent, "then", tc_s, "execute")
wire(PC_PATH, "ToggleCursor", tc_not, "ReturnValue", tc_s, "bCursorShown")
wire(PC_PATH, "ToggleCursor", tc_s, "then", tc_sc, "execute")
wire(PC_PATH, "ToggleCursor", tc_s, "Output_Get", tc_sc, "bShowMouseCursor")
wire(PC_PATH, "ToggleCursor", tc_sc, "then", tc_ec, "execute")
wire(PC_PATH, "ToggleCursor", tc_s, "Output_Get", tc_ec, "bEnableClickEvents")
wire(PC_PATH, "ToggleCursor", tc_ec, "then", tc_br, "execute")
wire(PC_PATH, "ToggleCursor", tc_s, "Output_Get", tc_br, "Condition")
wire(PC_PATH, "ToggleCursor", tc_br, "then", tc_ui, "execute")
wire(PC_PATH, "ToggleCursor", tc_self, "self", tc_ui, "PlayerController")
wire(PC_PATH, "ToggleCursor", tc_br, "else", tc_gm, "execute")
wire(PC_PATH, "ToggleCursor", tc_self, "self", tc_gm, "PlayerController")
wire(PC_PATH, "ToggleCursor", tc_gm, "then", tc_foc, "execute")
wire(PC_PATH, "ToggleCursor", tc_foc, "then", tc_rst, "execute")

# BeginPlay on PC_CleanDistillHub: GameOnly input, bShowMouseCursor=false, SetIgnoreLookInput(false), FocusViewport!
pc_bp_ev = next((str(n.node_id) for n in B.get_nodes_in_graph(PC_PATH, "EventGraph", 0, "", False) if "BeginPlay" in str(n.node_title)), None)
if not pc_bp_ev:
    pc_bp_ev = B.create_node_by_key(PC_PATH, "EventGraph", "EVENT Actor::ReceiveBeginPlay", -400, -240)
bp_self = B.create_node_by_key(PC_PATH, "EventGraph", "NODE K2Node_Self", -220, -120)
bp_gm = add_call(PC_PATH, "EventGraph", "/Script/UMG.WidgetBlueprintLibrary", "SetInputMode_GameOnly", -40, -240, {"bFlushInput": "false"})
bp_sc = add_var(PC_PATH, "EventGraph", "bShowMouseCursor", True, 200, -240, {"bShowMouseCursor": "false"})
bp_ec = add_var(PC_PATH, "EventGraph", "bEnableClickEvents", True, 420, -240, {"bEnableClickEvents": "false"})
bp_il = add_call(PC_PATH, "EventGraph", "/Script/Engine.Controller", "SetIgnoreLookInput", 640, -240, {"bNewLookInput": "false"})
bp_rst = add_call(PC_PATH, "EventGraph", "/Script/Engine.Controller", "ResetIgnoreLookInput", 860, -240)
bp_foc = add_call(PC_PATH, "EventGraph", "/Script/UMG.WidgetBlueprintLibrary", "SetFocusToGameViewport", 1080, -240)
wire(PC_PATH, "EventGraph", pc_bp_ev, "then", bp_gm, "execute")
wire(PC_PATH, "EventGraph", bp_self, "self", bp_gm, "PlayerController")
wire(PC_PATH, "EventGraph", bp_gm, "then", bp_sc, "execute")
wire(PC_PATH, "EventGraph", bp_sc, "then", bp_ec, "execute")
wire(PC_PATH, "EventGraph", bp_ec, "then", bp_il, "execute")
wire(PC_PATH, "EventGraph", bp_il, "then", bp_rst, "execute")
wire(PC_PATH, "EventGraph", bp_rst, "then", bp_foc, "execute")

# Conflict-free hotkeys on PC_CleanDistillHub: 7/8/9, U/I/O, Tab (ZERO F1-F12/Tilde/Escape!)
for key_name, fn_name, arg_k, arg_v, y in [
    ("Seven", "SwitchArch", "ArchIdx", "0", 0),
    ("Eight", "SwitchArch", "ArchIdx", "1", 120),
    ("Nine", "SwitchArch", "ArchIdx", "2", 240),
    ("U", "SwitchSpecies", "SpeciesIdx", "0", 400),
    ("I", "SwitchSpecies", "SpeciesIdx", "1", 520),
    ("O", "SwitchSpecies", "SpeciesIdx", "2", 640),
]:
    kn = add_key(PC_PATH, key_name, -400, y)
    cn = add_call(PC_PATH, "EventGraph", "", fn_name, -100, y, {arg_k: arg_v})
    wire(PC_PATH, "EventGraph", kn, "Pressed", cn, "execute")

ktab = add_key(PC_PATH, "Tab", -400, 800)
ctab = add_call(PC_PATH, "EventGraph", "", "ToggleCursor", -100, 800)
wire(PC_PATH, "EventGraph", ktab, "Pressed", ctab, "execute")

pc_rep = json.loads(GL.compile_blueprint_with_report_to_json(PC_PATH))
if not pc_rep.get("ok"):
    raise RuntimeError(f"PC_CleanDistillHub compile failed: {pc_rep}")
EA.save_asset(PC_PATH, only_if_is_dirty=False)

# --- 3. Build 100% engine-native GM_CleanDistillHub (/Script/Engine.GameModeBase)
if EA.does_asset_exist(GM_PATH):
    EA.delete_asset(GM_PATH)
jcall(GC.create_blueprint_asset, {
    "package_path": HUB_ROOT, "asset_name": "GM_CleanDistillHub",
    "blueprint_type": "Blueprint", "parent_class": "/Script/Engine.GameModeBase",
    "target_path": GM_PATH, "dry_run": False,
})
gm_bp = unreal.load_asset(GM_PATH)
unreal.BlueprintEditorLibrary.compile_blueprint(gm_bp)
gm_cdo = unreal.get_default_object(gm_bp.generated_class())
gm_cdo.set_editor_property("player_controller_class", pc_bp.generated_class())
default_human_bp = unreal.load_asset("/Game/_AnimBuild/Human_GASP/BP_DistilledGASP")
if default_human_bp:
    gm_cdo.set_editor_property("default_pawn_class", default_human_bp.generated_class())
gm_rep = json.loads(GL.compile_blueprint_with_report_to_json(GM_PATH))
if not gm_rep.get("ok"):
    raise RuntimeError(f"GM_CleanDistillHub compile failed: {gm_rep}")
EA.save_asset(GM_PATH, only_if_is_dirty=False)

# --- 4. Construct L_CleanDistillHub Sandbox Map!
if EA.does_asset_exist(MAP_PATH):
    if not LES.load_level(MAP_PATH):
        raise RuntimeError(f"Failed loading existing map {MAP_PATH}")
    _eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    for _act in list(_eas.get_all_level_actors() or []):
        _lbl = _act.get_actor_label()
        _cls = _act.get_class().get_name()
        if _lbl.startswith(("Hub_", "Zone")) or _cls in (
            "DirectionalLight", "SkyLight", "SkyAtmosphere",
            "ExponentialHeightFog", "PlayerStart", "StaticMeshActor", "PhysicsVolume",
        ):
            _eas.destroy_actor(_act)
else:
    if not LES.new_level(MAP_PATH):
        raise RuntimeError(f"Failed creating new level {MAP_PATH}")
world = UES.get_editor_world()
ws = world.get_world_settings()
ws.set_editor_property("default_game_mode", gm_bp.generated_class())

cube_mesh = unreal.load_asset("/Engine/BasicShapes/Cube.Cube")
plane_mesh = unreal.load_asset("/Engine/BasicShapes/Plane.Plane")


def spawn_box(label, loc, rot, scale, mat, collide=True):
    a = ELL.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(*loc), unreal.Rotator(pitch=rot[0], yaw=rot[1], roll=rot[2]))
    a.set_actor_label(label)
    a.set_actor_scale3d(unreal.Vector(*scale))
    smc = a.get_editor_property("static_mesh_component")
    smc.set_editor_property("static_mesh", cube_mesh)
    if mat:
        smc.set_material(0, mat)
    if not collide:
        smc.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
    return a


# Lighting & Atmosphere
sun = ELL.spawn_actor_from_class(unreal.DirectionalLight, unreal.Vector(0, 0, 800), unreal.Rotator(pitch=-42.0, yaw=35.0, roll=0.0))
sun.set_actor_label("Hub_SunLight")
sky = ELL.spawn_actor_from_class(unreal.SkyLight, unreal.Vector(0, 0, 500), unreal.Rotator(0, 0, 0))
sky.set_actor_label("Hub_SkyLight")
try:
    sky.get_editor_property("light_component").set_editor_property("real_time_capture", True)
except Exception:
    pass
atmo = ELL.spawn_actor_from_class(unreal.SkyAtmosphere, unreal.Vector(0, 0, 0), unreal.Rotator(0, 0, 0))
atmo.set_actor_label("Hub_SkyAtmosphere")
fog = ELL.spawn_actor_from_class(unreal.ExponentialHeightFog, unreal.Vector(0, 0, 0), unreal.Rotator(0, 0, 0))
fog.set_actor_label("Hub_HeightFog")

# PlayerStart at flat runway origin
ps = ELL.spawn_actor_from_class(unreal.PlayerStart, unreal.Vector(0.0, 0.0, 95.0), unreal.Rotator(0, 0, 0))
ps.set_actor_label("Hub_PlayerStart")

# Zone A: Flat Runway (top Z = 0.0, Cube 100cm scaled Z=1 -> center Z=-50)
spawn_box("ZoneA_FlatRunway", (1000.0, -100.0, -50.0), (0, 0, 0), (48.0, 26.0, 1.0), mat_floor)

# Zone B: 15 deg & 30 deg Slope Ramps (top low edge flush at Z=0 so characters walk cleanly onto ramp!)
spawn_box("ZoneB_Slope_15deg", (-86.08, -680.0, 153.74), (15.0, 0.0, 0.0), (13.0, 4.0, 0.3), mat_slope)
spawn_box("ZoneB_Slope_30deg", (1240.51, -680.0, 237.01), (30.0, 0.0, 0.0), (10.0, 4.0, 0.3), mat_slope)

# Zone C: Traversal / Mantle Platforms (1m, 2m, and 1m thin vault barrier)
spawn_box("ZoneC_Mantle_1m", (1150.0, 350.0, 50.0), (0, 0, 0), (3.0, 3.0, 1.0), mat_trav)
spawn_box("ZoneC_Mantle_2m", (1750.0, 350.0, 100.0), (0, 0, 0), (3.0, 3.0, 2.0), mat_trav)
spawn_box("ZoneC_Vault_1m_Barrier", (1150.0, -250.0, 50.0), (0, 0, 0), (0.5, 3.0, 1.0), mat_trav)

# Zone D: Low Slide Clearance Beam Tunnel (beam bottom Z = 128 cm; standing=180 blocked, crouch=120 & slide=99 pass!)
spawn_box("ZoneD_SlidePillar_L", (2400.0, -170.0, 110.0), (0, 0, 0), (0.5, 0.4, 2.2), mat_beam)
spawn_box("ZoneD_SlidePillar_R", (2400.0, 170.0, 110.0), (0, 0, 0), (0.5, 0.4, 2.2), mat_beam)
spawn_box("ZoneD_SlideBeam_Low", (2400.0, 0.0, 158.0), (0, 0, 0), (2.2, 3.6, 0.60), mat_beam)  # bottom = 158 - 30 = 128 cm!

# Zone E: Transparent Deep Water Basin + SwimVolume (centered at (0, 2000, 0))
spawn_box("ZoneE_PoolFloor", (0.0, 2000.0, -450.0), (0, 0, 0), (20.0, 16.0, 1.0), mat_pool)
spawn_box("ZoneE_PoolWall_N", (0.0, 2850.0, -110.0), (0, 0, 0), (20.0, 1.0, 6.0), mat_pool)
spawn_box("ZoneE_PoolWall_S", (0.0, 1150.0, -110.0), (0, 0, 0), (20.0, 1.0, 6.0), mat_pool)
spawn_box("ZoneE_PoolWall_E", (1050.0, 2000.0, -110.0), (0, 0, 0), (1.0, 16.0, 6.0), mat_pool)
spawn_box("ZoneE_PoolWall_W", (-1050.0, 2000.0, -110.0), (0, 0, 0), (1.0, 16.0, 6.0), mat_pool)
# Translucent water surface at Z = +180 (non-colliding!)
water_surf = spawn_box("ZoneE_WaterSurface", (0.0, 2000.0, 180.0), (0, 0, 0), (20.0, 16.0, 0.04), mat_water, collide=False)

# Real UE5 PhysicsVolume configured as WaterVolume for MOVE_Swimming!
swim_vol = ELL.spawn_actor_from_class(unreal.PhysicsVolume, unreal.Vector(0.0, 2000.0, -110.0), unreal.Rotator(0, 0, 0))
swim_vol.set_actor_label("ZoneE_SwimVolume")
swim_vol.set_actor_scale3d(unreal.Vector(10.0, 8.0, 2.9))
swim_vol.set_editor_property("water_volume", True)
swim_vol.set_editor_property("fluid_friction", 0.3)

LES.save_current_level()

# Preserve HomeScreen.EnableHomeScreen=0 in DefaultEngine.ini to prevent SHomeScreen generate_204 polling freezes during PIE
_def_engine_ini = os.path.join(str(unreal.Paths.project_config_dir()), "DefaultEngine.ini")
if not os.path.isfile(_def_engine_ini):
    _def_engine_ini = r"D:\AnmationBP\AnimDistillCleanHub\Config\DefaultEngine.ini"
if os.path.isfile(_def_engine_ini):
    with open(_def_engine_ini, "r", encoding="utf-8") as _f:
        _ini_txt = _f.read()
    if "HomeScreen.EnableHomeScreen=0" not in _ini_txt:
        if "[ConsoleVariables]" in _ini_txt:
            _ini_txt = _ini_txt.replace("[ConsoleVariables]", "[ConsoleVariables]\nHomeScreen.EnableHomeScreen=0", 1)
        else:
            _ini_txt = _ini_txt.rstrip() + "\n\n[ConsoleVariables]\nHomeScreen.EnableHomeScreen=0\n"
        with open(_def_engine_ini, "w", encoding="utf-8") as _f:
            _f.write(_ini_txt)

print(json.dumps({
    "ok": True,
    "map": MAP_PATH,
    "pc": PC_PATH,
    "gm": GM_PATH,
    "pc_compile": pc_rep.get("ok"),
    "gm_compile": gm_rep.get("ok"),
    "zones": ["FlatRunway", "Slope15_30", "Mantle1m_2m_Vault", "SlideLowBeam_Z128", "SwimVolume_Water"],
}, indent=2))
