"""Stage 5 (In-Editor): Duplicate /GASPALS/Levels/DefaultLevel -> L_AB_Test and wire conflict-free 9 / O switcher.

Strictly obeys AGENTS.md §5:
- NEVER binds F1-F12 / Tilde / Escape / Shift+F1!
- Key 'Nine' (9): Possess/Switch to pure-MCP BP_DistilledALSGASP at exact world transform & control yaw.
- Key 'O': Possess/Switch to Original CBP_SandboxCharacter at exact world transform & control yaw.
- Keeps /GASPALS/Levels/DefaultLevel completely clean and untouched.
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

SRC_MAP = "/GASPALS/Levels/DefaultLevel"
DST_MAP = f"{TARGET_ROOT}/L_AB_Test"
BP_DISTILLED = f"{TARGET_ROOT}/BP_DistilledALSGASP"
ORIG_CHAR_CLASS_PATH = "/GASPALS/Blueprints/CBP_SandboxCharacter.CBP_SandboxCharacter_C"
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


def add_key(bp_path, key_name, x, y):
    return jcall(GC.add_input_key_event_node, {
        "blueprint": bp_path, "graph": "EventGraph", "key": key_name,
        "x": x, "y": y, "consume_input": False, "override_parent": True,
        "target_path": bp_path, "dry_run": False,
    })["id"]


# --- 1. Build PC_AB_Test (parent /Script/Engine.PlayerController) with hotkeys 'Nine' (9) and 'O'
if EA.does_asset_exist(PC_PATH):
    pc_bp = unreal.load_asset(PC_PATH)
    pc_compile = json.loads(unreal.AnimBuildGraphLibrary.compile_blueprint_with_report_to_json(PC_PATH))
    if not pc_compile.get("ok"):
        raise RuntimeError(f"Existing PC_AB_Test failed compile: {pc_compile}")
else:
    jcall(GC.create_blueprint_asset, {
        "package_path": TARGET_ROOT, "asset_name": PC_NAME,
        "blueprint_type": "Blueprint", "parent_class": "/Script/Engine.PlayerController",
        "target_path": PC_PATH, "dry_run": False,
    })
    pc_bp = unreal.load_asset(PC_PATH)

    B.create_function_graph(PC_PATH, "SwitchPawnByPath")
    B.add_function_parameter(PC_PATH, "SwitchPawnByPath", "ClassPathStr", "string", False)
    unreal.BlueprintEditorLibrary.compile_blueprint(pc_bp)

    k9 = add_key(PC_PATH, "Nine", -600, 0)
    ko = add_key(PC_PATH, "O", -600, 260)
    c9 = add_call(PC_PATH, "EventGraph", "", "SwitchPawnByPath", -250, 0, {"ClassPathStr": f"{BP_DISTILLED}.BP_DistilledALSGASP_C"})
    co = add_call(PC_PATH, "EventGraph", "", "SwitchPawnByPath", -250, 260, {"ClassPathStr": ORIG_CHAR_CLASS_PATH})
    must_link(PC_PATH, "EventGraph", k9, "Pressed", c9, "execute")
    must_link(PC_PATH, "EventGraph", ko, "Pressed", co, "execute")

    sw_g = "SwitchPawnByPath"
    sw_ent = next(str(n.node_id) for n in B.get_nodes_in_graph(PC_PATH, sw_g, 0, "", False) if "FunctionEntry" in str(n.node_type))
    sw_get_old = add_call(PC_PATH, sw_g, "/Script/Engine.Controller", "K2_GetPawn", -400, 140)
    sw_get_xf = add_call(PC_PATH, sw_g, "/Script/Engine.Actor", "GetTransform", -200, 140)
    sw_get_cr = add_call(PC_PATH, sw_g, "/Script/Engine.Controller", "GetControlRotation", -200, 240)
    sw_mk_sp = add_call(PC_PATH, sw_g, "/Script/Engine.KismetSystemLibrary", "MakeSoftClassPath", -400, -120)
    sw_conv_sc = add_call(PC_PATH, sw_g, "/Script/Engine.KismetSystemLibrary", "Conv_SoftClassPathToSoftClassRef", -160, -120)
    sw_load = add_call(PC_PATH, sw_g, "/Script/Engine.KismetSystemLibrary", "LoadClassAsset_Blocking", 100, 0)
    sw_isv = add_call(PC_PATH, sw_g, "/Script/Engine.KismetSystemLibrary", "IsValidClass", 340, 140)
    sw_br = B.create_node_by_key(PC_PATH, sw_g, "NODE K2Node_IfThenElse", 380, 0)
    sw_cast_cls = B.create_node_by_key(PC_PATH, sw_g, "SPAWN K2Node_ClassDynamicCast|Cast To Actor Class", 540, 0)
    sw_spawn = B.create_node_by_key(PC_PATH, sw_g, "SPAWN K2Node_SpawnActorFromClass|Spawn Actor from Class", 780, 0)
    sw_cast = B.create_node_by_key(PC_PATH, sw_g, "SPAWN K2Node_DynamicCast|Cast To Pawn", 1100, 0)
    sw_unpos = add_call(PC_PATH, sw_g, "/Script/Engine.Controller", "UnPossess", 1380, 0)
    sw_dest = add_call(PC_PATH, sw_g, "/Script/Engine.Actor", "K2_DestroyActor", 1580, 0)
    sw_pos = add_call(PC_PATH, sw_g, "/Script/Engine.Controller", "Possess", 1800, 0)
    sw_set_cr = add_call(PC_PATH, sw_g, "/Script/Engine.Controller", "SetControlRotation", 2040, 0)

    B.set_node_pin_value(PC_PATH, sw_g, sw_spawn, "CollisionHandlingOverride", "AlwaysSpawn")

    must_link(PC_PATH, sw_g, sw_ent, "ClassPathStr", sw_mk_sp, "PathString")
    must_link(PC_PATH, sw_g, sw_mk_sp, "ReturnValue", sw_conv_sc, "SoftClassPath")
    must_link(PC_PATH, sw_g, sw_ent, "then", sw_load, "execute")
    must_link(PC_PATH, sw_g, sw_conv_sc, "ReturnValue", sw_load, "AssetClass")
    must_link(PC_PATH, sw_g, sw_load, "ReturnValue", sw_isv, "Class")
    must_link(PC_PATH, sw_g, sw_load, "then", sw_br, "execute")
    must_link(PC_PATH, sw_g, sw_isv, "ReturnValue", sw_br, "Condition")
    must_link(PC_PATH, sw_g, sw_br, "then", sw_cast_cls, "execute")
    must_link(PC_PATH, sw_g, sw_load, "ReturnValue", sw_cast_cls, "Class")
    must_link(PC_PATH, sw_g, sw_cast_cls, "then", sw_spawn, "execute")
    must_link(PC_PATH, sw_g, sw_cast_cls, "AsActor", sw_spawn, "Class")
    must_link(PC_PATH, sw_g, sw_get_old, "ReturnValue", sw_get_xf, "self")
    must_link(PC_PATH, sw_g, sw_get_xf, "ReturnValue", sw_spawn, "SpawnTransform")
    must_link(PC_PATH, sw_g, sw_spawn, "then", sw_cast, "execute")
    must_link(PC_PATH, sw_g, sw_spawn, "ReturnValue", sw_cast, "Object")
    must_link(PC_PATH, sw_g, sw_cast, "then", sw_unpos, "execute")
    must_link(PC_PATH, sw_g, sw_unpos, "then", sw_dest, "execute")
    must_link(PC_PATH, sw_g, sw_get_old, "ReturnValue", sw_dest, "self")
    must_link(PC_PATH, sw_g, sw_dest, "then", sw_pos, "execute")
    must_link(PC_PATH, sw_g, sw_cast, "AsPawn", sw_pos, "InPawn")
    must_link(PC_PATH, sw_g, sw_pos, "then", sw_set_cr, "execute")
    must_link(PC_PATH, sw_g, sw_get_cr, "ReturnValue", sw_set_cr, "NewRotation")

    pc_compile = json.loads(unreal.AnimBuildGraphLibrary.compile_blueprint_with_report_to_json(PC_PATH))
    EA.save_asset(PC_PATH, only_if_is_dirty=False)

# --- 2. Build GM_AB_Test (parent /Script/Engine.GameModeBase)
if EA.does_asset_exist(GM_PATH):
    gm_bp = unreal.load_asset(GM_PATH)
else:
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
unreal.BlueprintEditorLibrary.compile_blueprint(gm_bp)
EA.save_asset(GM_PATH, only_if_is_dirty=False)

# --- 3. Save a clean copy of DefaultLevel -> /Game/_AnimBuild/DistilledALSGASP/L_AB_Test
# using EditorLoadingAndSavingUtils.save_map (avoids RESIDENT_MAPS stale-world crash from duplicate_asset!).
del gm_cdo, gm_bp, bp_char, pc_bp
gc.collect()
world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
gm_loaded = unreal.load_asset(GM_PATH)
if "DefaultLevel" not in world.get_path_name() and DST_MAP.rsplit("/", 1)[-1] not in world.get_path_name():
    unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).load_level(SRC_MAP)
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
ws = world.get_world_settings()
ws.set_editor_property("default_game_mode", gm_loaded.generated_class())
saved_ok = unreal.EditorLoadingAndSavingUtils.save_map(world, DST_MAP)
if not saved_ok:
    raise RuntimeError(f"save_map failed: {DST_MAP}")

print(json.dumps({
    "ok": bool(pc_compile.get("ok")),
    "map": DST_MAP,
    "gm": GM_PATH,
    "pc": PC_PATH,
    "pc_compile": pc_compile,
    "hotkeys": {"9": BP_DISTILLED, "O": ORIG_CHAR_CLASS_PATH, "[": "PrevOverlay", "]": "NextOverlay"},
}))
