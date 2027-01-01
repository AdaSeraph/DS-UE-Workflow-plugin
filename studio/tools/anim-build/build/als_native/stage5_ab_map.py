"""Stage 5 (In-Editor): Duplicate ALS_DemoLevel -> /Game/_AnimBuild/DistilledALS/L_AB_Test
and wire conflict-free '8' / 'I' / 'Tab' switcher.

NEVER touches /Game/AdvancedLocomotionV4/Levels/ALS_DemoLevel or any source package.
NEVER binds F1-F12 / Tilde / Escape / Shift+F1!
- Key 'Eight' (8): Possess/spawn BP_DistilledALS at exact world transform & control yaw.
- Key 'I': Possess/spawn ALS_AnimMan_CharacterBP (via soft class path string) at exact world transform & control yaw.
- Key 'Tab': Toggle mouse cursor visibility for human playtesting.
"""

import gc
import json
import unreal

P = PARAMS
TARGET_ROOT = P["target_root"].rstrip("/")
if not TARGET_ROOT.startswith("/Game/_AnimBuild/"):
    raise RuntimeError(f"Refusing to write outside /Game/_AnimBuild/: {TARGET_ROOT}")

EA = unreal.EditorAssetLibrary
GC = unreal.AnimLocoGaspCoreLibrary
B = unreal.BlueprintService

SRC_MAP = "/Game/AdvancedLocomotionV4/Levels/ALS_DemoLevel"
DST_MAP = f"{TARGET_ROOT}/L_AB_Test"
BP_DISTILLED = f"{TARGET_ROOT}/BP_DistilledALS"
PCM_DISTILLED = f"{TARGET_ROOT}/PCM_DistilledALS"
ORIG_CHAR_CLASS_PATH = "/Game/AdvancedLocomotionV4/Blueprints/CharacterLogic/ALS_AnimMan_CharacterBP.ALS_AnimMan_CharacterBP_C"
GM_NAME = "GM_AB_Test"
PC_NAME = "PC_AB_Test"
GM_PATH = f"{TARGET_ROOT}/{GM_NAME}"
PC_PATH = f"{TARGET_ROOT}/{PC_NAME}"


def jcall(fn, payload):
    raw = fn(json.dumps(payload, ensure_ascii=False))
    data = json.loads(raw)
    if not data.get("ok"):
        raise RuntimeError(f"GaspCore call failed: {data}")
    return data


def must_link(bp_path, graph, src, sp, dst, dp):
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


# --- 1. Build PC_AB_Test (parent /Script/Engine.PlayerController)
if EA.does_asset_exist(PC_PATH):
    EA.delete_asset(PC_PATH)
if unreal.find_object(None, f"{PC_PATH}.{PC_NAME}"):
    pc_bp = unreal.load_asset(PC_PATH)
    for _g in ("EventGraph", "SwitchPawnByPath"):
        for _n in list(B.get_nodes_in_graph(PC_PATH, _g, 0, "", False) or []):
            if "FunctionEntry" not in str(_n.node_type):
                B.delete_node(PC_PATH, _g, str(_n.node_id))
else:
    jcall(GC.create_blueprint_asset, {
        "package_path": TARGET_ROOT, "asset_name": PC_NAME,
        "blueprint_type": "Blueprint", "parent_class": "/Script/Engine.PlayerController",
        "target_path": PC_PATH, "dry_run": False,
    })
    pc_bp = unreal.load_asset(PC_PATH)

_pc_vars = []
try:
    jcall(GC.manage_blueprint_variables, {
        "blueprint": PC_PATH, "target_path": PC_PATH,
        "variables": [{"name": "bCursorShown", "type": "bool", "default": "false"}],
        "dry_run": False,
    })
except Exception:
    pass

if not (B.get_nodes_in_graph(PC_PATH, "SwitchPawnByPath", 0, "", False) or []):
    B.create_function_graph(PC_PATH, "SwitchPawnByPath")
    B.add_function_parameter(PC_PATH, "SwitchPawnByPath", "ClassPathStr", "string", False)
unreal.BlueprintEditorLibrary.compile_blueprint(pc_bp)

# Conflict-free hotkeys: 'Eight' (8), 'I', 'Tab'
k8 = add_key(PC_PATH, "Eight", -600, 0)
ki = add_key(PC_PATH, "I", -600, 260)
ktab = add_key(PC_PATH, "Tab", -600, 560)
c8 = add_call(PC_PATH, "EventGraph", "", "SwitchPawnByPath", -250, 0, {"ClassPathStr": f"{BP_DISTILLED}.BP_DistilledALS_C"})
ci = add_call(PC_PATH, "EventGraph", "", "SwitchPawnByPath", -250, 260, {"ClassPathStr": ORIG_CHAR_CLASS_PATH})
must_link(PC_PATH, "EventGraph", k8, "Pressed", c8, "execute")
must_link(PC_PATH, "EventGraph", ki, "Pressed", ci, "execute")

# Tab toggles mouse cursor visibility
tab_get = add_var(PC_PATH, "EventGraph", "bCursorShown", False, -380, 620)
tab_not = add_call(PC_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Not_PreBool", -180, 620)
tab_set = add_var(PC_PATH, "EventGraph", "bCursorShown", True, 40, 560)
tab_sc = add_var(PC_PATH, "EventGraph", "bShowMouseCursor", True, 320, 560)
must_link(PC_PATH, "EventGraph", tab_get, "bCursorShown", tab_not, "A")
must_link(PC_PATH, "EventGraph", ktab, "Pressed", tab_set, "execute")
must_link(PC_PATH, "EventGraph", tab_not, "ReturnValue", tab_set, "bCursorShown")
must_link(PC_PATH, "EventGraph", tab_set, "then", tab_sc, "execute")
must_link(PC_PATH, "EventGraph", tab_set, "Output_Get", tab_sc, "bShowMouseCursor")

# Wire SwitchPawnByPath (soft class path string -> zero hard dep on original ALSV4 Character BP!)
sw_g = "SwitchPawnByPath"
sw_ent = next(str(n.node_id) for n in B.get_nodes_in_graph(PC_PATH, sw_g, 0, "", False) if "FunctionEntry" in str(n.node_type))
sw_get_old = add_call(PC_PATH, sw_g, "/Script/Engine.Controller", "K2_GetPawn", -400, 140)
sw_get_xf = add_call(PC_PATH, sw_g, "/Script/Engine.Actor", "GetTransform", -200, 140)
sw_get_cr = add_call(PC_PATH, sw_g, "/Script/Engine.Controller", "GetControlRotation", -200, 240)
sw_mk_sp = add_call(PC_PATH, sw_g, "/Script/Engine.KismetSystemLibrary", "MakeSoftClassPath", -400, -120)
sw_conv_sc = add_call(PC_PATH, sw_g, "/Script/Engine.KismetSystemLibrary", "Conv_SoftClassPathToSoftClassRef", -160, -120)
sw_load = add_call(PC_PATH, sw_g, "/Script/Engine.KismetSystemLibrary", "LoadClassAsset_Blocking", 100, 0)
sw_ccast = B.create_node_by_key(PC_PATH, sw_g, "SPAWN K2Node_ClassDynamicCast|Cast To Pawn Class", 280, -80)
sw_isv = add_call(PC_PATH, sw_g, "/Script/Engine.KismetSystemLibrary", "IsValidClass", 340, 140)
sw_br = B.create_node_by_key(PC_PATH, sw_g, "NODE K2Node_IfThenElse", 380, 0)
sw_spawn = B.create_node_by_key(PC_PATH, sw_g, "SPAWN K2Node_SpawnActorFromClass|Spawn Actor from Class", 620, 0)
sw_cast = B.create_node_by_key(PC_PATH, sw_g, "SPAWN K2Node_DynamicCast|Cast To Pawn", 940, 0)
sw_unpos = add_call(PC_PATH, sw_g, "/Script/Engine.Controller", "UnPossess", 1220, 0)
sw_dest = add_call(PC_PATH, sw_g, "/Script/Engine.Actor", "K2_DestroyActor", 1420, 0)
sw_pos = add_call(PC_PATH, sw_g, "/Script/Engine.Controller", "Possess", 1640, 0)
sw_set_cr = add_call(PC_PATH, sw_g, "/Script/Engine.Controller", "SetControlRotation", 1880, 0)
B.set_node_pin_value(PC_PATH, sw_g, sw_spawn, "CollisionHandlingOverride", "AlwaysSpawn")

must_link(PC_PATH, sw_g, sw_ent, "ClassPathStr", sw_mk_sp, "PathString")
must_link(PC_PATH, sw_g, sw_mk_sp, "ReturnValue", sw_conv_sc, "SoftClassPath")
must_link(PC_PATH, sw_g, sw_ent, "then", sw_load, "execute")
must_link(PC_PATH, sw_g, sw_conv_sc, "ReturnValue", sw_load, "AssetClass")
must_link(PC_PATH, sw_g, sw_load, "ReturnValue", sw_isv, "Class")
must_link(PC_PATH, sw_g, sw_load, "then", sw_br, "execute")
must_link(PC_PATH, sw_g, sw_isv, "ReturnValue", sw_br, "Condition")
must_link(PC_PATH, sw_g, sw_br, "then", sw_ccast, "execute")
must_link(PC_PATH, sw_g, sw_load, "ReturnValue", sw_ccast, "Class")
B.refresh_node(PC_PATH, sw_g, sw_ccast)
must_link(PC_PATH, sw_g, sw_ccast, "then", sw_spawn, "execute")
must_link(PC_PATH, sw_g, sw_ccast, "AsPawn", sw_spawn, "Class")
must_link(PC_PATH, sw_g, sw_get_old, "ReturnValue", sw_get_xf, "self")
must_link(PC_PATH, sw_g, sw_get_xf, "ReturnValue", sw_spawn, "SpawnTransform")
must_link(PC_PATH, sw_g, sw_spawn, "then", sw_cast, "execute")
must_link(PC_PATH, sw_g, sw_spawn, "ReturnValue", sw_cast, "Object")
B.refresh_node(PC_PATH, sw_g, sw_cast)
must_link(PC_PATH, sw_g, sw_cast, "then", sw_unpos, "execute")
must_link(PC_PATH, sw_g, sw_unpos, "then", sw_dest, "execute")
must_link(PC_PATH, sw_g, sw_get_old, "ReturnValue", sw_dest, "self")
must_link(PC_PATH, sw_g, sw_dest, "then", sw_pos, "execute")
must_link(PC_PATH, sw_g, sw_cast, "AsPawn", sw_pos, "InPawn")
must_link(PC_PATH, sw_g, sw_pos, "then", sw_set_cr, "execute")
must_link(PC_PATH, sw_g, sw_get_cr, "ReturnValue", sw_set_cr, "NewRotation")

# Bind PCM_DistilledALS as PlayerCameraManagerClass if it exists
unreal.BlueprintEditorLibrary.compile_blueprint(pc_bp)
pc_cdo = unreal.get_default_object(pc_bp.generated_class())
if EA.does_asset_exist(PCM_DISTILLED):
    pcm_bp = unreal.load_asset(PCM_DISTILLED)
    pc_cdo.set_editor_property("player_camera_manager_class", pcm_bp.generated_class())
pc_compile = json.loads(unreal.AnimBuildGraphLibrary.compile_blueprint_with_report_to_json(PC_PATH))
if not pc_compile.get("ok"):
    raise RuntimeError(f"PC_AB_Test compile failed: {pc_compile}")
EA.save_asset(PC_PATH, only_if_is_dirty=False)

# --- 2. Build GM_AB_Test (parent /Script/Engine.GameModeBase)
if EA.does_asset_exist(GM_PATH):
    EA.delete_asset(GM_PATH)
jcall(GC.create_blueprint_asset, {
    "package_path": TARGET_ROOT, "asset_name": GM_NAME,
    "blueprint_type": "Blueprint", "parent_class": "/Script/Engine.GameModeBase",
    "target_path": GM_PATH, "dry_run": False,
})
gm_bp = unreal.load_asset(GM_PATH)
unreal.BlueprintEditorLibrary.compile_blueprint(gm_bp)
gm_cdo = unreal.get_default_object(gm_bp.generated_class())
bp_char = unreal.load_asset(BP_DISTILLED)
gm_cdo.set_editor_property("default_pawn_class", bp_char.generated_class())
gm_cdo.set_editor_property("player_controller_class", pc_bp.generated_class())
gm_compile = json.loads(unreal.AnimBuildGraphLibrary.compile_blueprint_with_report_to_json(GM_PATH))
if not gm_compile.get("ok"):
    raise RuntimeError(f"GM_AB_Test compile failed: {gm_compile}")
EA.save_asset(GM_PATH, only_if_is_dirty=False)

# --- 3. Duplicate ALS_DemoLevel -> /Game/_AnimBuild/DistilledALS/L_AB_Test
del gm_cdo, gm_bp, bp_char, pc_cdo, pc_bp
gc.collect()
if EA.does_asset_exist(DST_MAP):
    EA.delete_asset(DST_MAP)
if not EA.duplicate_asset(SRC_MAP, DST_MAP):
    raise RuntimeError(f"Failed duplicating {SRC_MAP} -> {DST_MAP}")

les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
les.load_level(DST_MAP)
world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
ws = world.get_world_settings()
gm_loaded = unreal.load_asset(GM_PATH)
ws.set_editor_property("default_game_mode", gm_loaded.generated_class())

# Add a PlayerStart at (-2000, -1000, 92) matching ALS_AnimMan_CharacterBP start transform,
# and move/remove any auto-possessed actor interference ONLY inside L_AB_Test.
ell = unreal.EditorLevelLibrary
placed_chars = []
has_player_start = False
for a in ell.get_all_level_actors():
    cls = str(a.get_class().get_name())
    lbl = str(a.get_actor_label())
    if "PlayerStart" in cls:
        has_player_start = True
    if "ALS_AnimMan_CharacterBP" in cls or "ALS_Base_CharacterBP" in cls:
        loc = a.get_actor_location()
        placed_chars.append({"label": lbl, "class": cls, "loc": [round(loc.x, 1), round(loc.y, 1), round(loc.z, 1)]})
        # Remove placed original NPC character copies from L_AB_Test so A/B sites are unobstructed
        # and L_AB_Test stays clean of source character BP actors (Round A spawns dynamically via soft path).
        ell.destroy_actor(a)

if not has_player_start:
    ps = ell.spawn_actor_from_class(unreal.PlayerStart, unreal.Vector(-2000.0, -1000.0, 92.0), unreal.Rotator(pitch=0.0, yaw=0.0, roll=0.0))
    if ps:
        ps.set_actor_label("AB_Test_PlayerStart")

# Clean 20-degree slope test ramp inside L_AB_Test (non-intrusive open area near start)
ramp_mesh = unreal.load_asset("/Engine/BasicShapes/Cube.Cube")
if ramp_mesh:
    ramp = ell.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(-2000.0, -400.0, 35.0), unreal.Rotator(pitch=20.0, yaw=0.0, roll=0.0))
    if ramp:
        ramp.set_actor_label("AB_Test_SlopeRamp_20deg")
        ramp.set_actor_scale3d(unreal.Vector(5.0, 2.5, 0.25))
        smc = ramp.get_editor_property("static_mesh_component")
        smc.set_editor_property("static_mesh", ramp_mesh)

ell.save_current_level()

print(json.dumps({
    "ok": True,
    "map": DST_MAP,
    "gm": GM_PATH,
    "pc": PC_PATH,
    "placed_chars_disabled_autopossess": placed_chars,
    "has_player_start_created": not has_player_start,
    "slope_ramp_added": bool(ramp_mesh),
}))
