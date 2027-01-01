"""Stage 4 (In-Editor): Duplicate DefaultLevel -> L_AB_Test and wire conflict-free 7 / U switcher.

Never touches /Game/Levels/DefaultLevel or any source package.
NEVER binds F1-F12 / Tilde / Escape / Shift+F1!
- Key 'Seven' (7): Possess/spawn BP_DistilledGASP at exact world transform & control yaw.
- Key 'U': Possess/spawn SandboxCharacter_CMC (resolved via runtime class path) at exact world transform & control yaw.
"""

import json

import unreal

P = PARAMS
TARGET_ROOT = P["target_root"].rstrip("/")
if not TARGET_ROOT.startswith("/Game/_AnimBuild/"):
    raise RuntimeError(f"Refusing to write outside /Game/_AnimBuild/: {TARGET_ROOT}")

EA = unreal.EditorAssetLibrary
GC = unreal.AnimLocoGaspCoreLibrary
B = unreal.BlueprintService

SRC_MAP = "/Game/Levels/DefaultLevel"
DST_MAP = f"{TARGET_ROOT}/L_AB_Test"
BP_DISTILLED = f"{TARGET_ROOT}/BP_DistilledGASP"
ORIG_CHAR_CLASS_PATH = "/Game/Blueprints/SandboxCharacter_CMC.SandboxCharacter_CMC_C"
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


def add_key(bp_path, key_name, x, y):
    return jcall(GC.add_input_key_event_node, {
        "blueprint": bp_path, "graph": "EventGraph", "key": key_name,
        "x": x, "y": y, "consume_input": False, "override_parent": True,
        "target_path": bp_path, "dry_run": False,
    })["id"]


# --- 1. Build PC_AB_Test (parent /Script/Engine.PlayerController) with hotkeys 'Seven' and 'U'
if EA.does_asset_exist(PC_PATH):
    EA.delete_asset(PC_PATH)
jcall(GC.create_blueprint_asset, {
    "package_path": TARGET_ROOT, "asset_name": PC_NAME,
    "blueprint_type": "Blueprint", "parent_class": "/Script/Engine.PlayerController",
    "target_path": PC_PATH, "dry_run": False,
})
pc_bp = unreal.load_asset(PC_PATH)

# Build a clean helper function SwitchPawnBySoftPath(SoftClassPathString)
B.create_function_graph(PC_PATH, "SwitchPawnByPath")
B.add_function_parameter(PC_PATH, "SwitchPawnByPath", "ClassPathStr", "string", False)
unreal.BlueprintEditorLibrary.compile_blueprint(pc_bp)

# Add 'Seven' -> console/switch via LoadClassAsset_Blocking or stored var (keep PC clean, runtime string path!)
k7 = add_key(PC_PATH, "Seven", -600, 0)
ku = add_key(PC_PATH, "U", -600, 260)
c7 = add_call(PC_PATH, "EventGraph", "", "SwitchPawnByPath", -250, 0, {"ClassPathStr": f"{BP_DISTILLED}.BP_DistilledGASP_C"})
cu = add_call(PC_PATH, "EventGraph", "", "SwitchPawnByPath", -250, 260, {"ClassPathStr": ORIG_CHAR_CLASS_PATH})
must_link(PC_PATH, "EventGraph", k7, "Pressed", c7, "execute")
must_link(PC_PATH, "EventGraph", ku, "Pressed", cu, "execute")

# Wire SwitchPawnByPath completely (zero stubs, zero hard ref to SandboxCharacter_CMC!):
# OldPawn = K2_GetPawn() -> Transform, ControlRot -> SoftClassPath -> LoadClassAsset_Blocking ->
# IsValidClass -> SpawnActorFromClass -> Cast To Pawn -> UnPossess -> Destroy(OldPawn) -> Possess(NewPawn) -> SetControlRotation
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
sw_spawn = B.create_node_by_key(PC_PATH, sw_g, "SPAWN K2Node_SpawnActorFromClass|Spawn Actor from Class", 620, 0)
sw_cast = B.create_node_by_key(PC_PATH, sw_g, "SPAWN K2Node_DynamicCast|Cast To Pawn", 940, 0)
sw_unpos = add_call(PC_PATH, sw_g, "/Script/Engine.Controller", "UnPossess", 1220, 0)
sw_dest = add_call(PC_PATH, sw_g, "/Script/Engine.Actor", "K2_DestroyActor", 1420, 0)
sw_pos = add_call(PC_PATH, sw_g, "/Script/Engine.Controller", "Possess", 1640, 0)
sw_set_cr = add_call(PC_PATH, sw_g, "/Script/Engine.Controller", "SetControlRotation", 1880, 0)

# Set AlwaysSpawn on SpawnActorFromClass
B.set_node_pin_value(PC_PATH, sw_g, sw_spawn, "CollisionHandlingOverride", "AlwaysSpawn")

must_link(PC_PATH, sw_g, sw_ent, "ClassPathStr", sw_mk_sp, "PathString")
must_link(PC_PATH, sw_g, sw_mk_sp, "ReturnValue", sw_conv_sc, "SoftClassPath")
must_link(PC_PATH, sw_g, sw_ent, "then", sw_load, "execute")
must_link(PC_PATH, sw_g, sw_conv_sc, "ReturnValue", sw_load, "AssetClass")
must_link(PC_PATH, sw_g, sw_load, "ReturnValue", sw_isv, "Class")
must_link(PC_PATH, sw_g, sw_load, "then", sw_br, "execute")
must_link(PC_PATH, sw_g, sw_isv, "ReturnValue", sw_br, "Condition")
must_link(PC_PATH, sw_g, sw_br, "then", sw_spawn, "execute")
must_link(PC_PATH, sw_g, sw_load, "ReturnValue", sw_spawn, "Class")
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
print("PC_COMPILE:", json.dumps(pc_compile))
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
unreal.BlueprintEditorLibrary.compile_blueprint(gm_bp)
EA.save_asset(GM_PATH, only_if_is_dirty=False)

# --- 3. Duplicate DefaultLevel -> /Game/_AnimBuild/DistilledGASP/L_AB_Test (keep DefaultLevel untouched!)
import gc
del gm_cdo, gm_bp, bp_char, pc_bp
gc.collect()
if EA.does_asset_exist(DST_MAP):
    EA.delete_asset(DST_MAP)
if not EA.duplicate_asset(SRC_MAP, DST_MAP):
    raise RuntimeError(f"Failed duplicating {SRC_MAP} -> {DST_MAP}")

# Load L_AB_Test and override GameMode to GM_AB_Test
les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
les.load_level(DST_MAP)
world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
ws = world.get_world_settings()
gm_loaded = unreal.load_asset(GM_PATH)
ws.set_editor_property("default_game_mode", gm_loaded.generated_class())

# List actors to spot any original characters / slopes / traversable blocks
actors_summary = []
slope_actors = []
trav_blocks = []
for a in unreal.EditorLevelLibrary.get_all_level_actors():
    lbl = str(a.get_actor_label())
    cls = str(a.get_class().get_name())
    loc = a.get_actor_location()
    rot = a.get_actor_rotation()
    if "SandboxCharacter" in cls or "SandboxCharacter" in lbl or "PlayerStart" in cls:
        actors_summary.append({"label": lbl, "class": cls, "loc": [round(loc.x, 1), round(loc.y, 1), round(loc.z, 1)], "rot": [round(rot.pitch, 1), round(rot.yaw, 1), round(rot.roll, 1)]})
    if "Ramp" in lbl or "Slope" in lbl or (abs(rot.pitch) > 10.0 and abs(rot.pitch) < 40.0) or (abs(rot.roll) > 10.0 and abs(rot.roll) < 40.0):
        slope_actors.append({"label": lbl, "class": cls, "loc": [round(loc.x, 1), round(loc.y, 1), round(loc.z, 1)], "rot": [round(rot.pitch, 1), round(rot.yaw, 1), round(rot.roll, 1)]})
    if "Traversable" in cls or "LevelBlock_Traversable" in cls:
        trav_blocks.append({"label": lbl, "class": cls, "loc": [round(loc.x, 1), round(loc.y, 1), round(loc.z, 1)], "scale": [round(a.get_actor_scale3d().x, 2), round(a.get_actor_scale3d().y, 2), round(a.get_actor_scale3d().z, 2)]})

unreal.EditorLevelLibrary.save_current_level()

# Inspect L_AB_Test direct AssetRegistry dependencies so we can verify firewall cleanliness!
ar = unreal.AssetRegistryHelpers.get_asset_registry()
opts = unreal.AssetRegistryDependencyOptions()
opts.set_editor_property("include_soft_package_references", True)
opts.set_editor_property("include_hard_package_references", True)
lvl_deps = sorted(str(d) for d in (ar.get_dependencies(DST_MAP, opts) or []) if not str(d).startswith(("/Script/", "/Engine/")))

print(json.dumps({
    "ok": True,
    "map": DST_MAP,
    "gm": GM_PATH,
    "pc": PC_PATH,
    "key_actors": actors_summary[:20],
    "slope_actors": slope_actors[:15],
    "trav_blocks_count": len(trav_blocks),
    "trav_blocks_sample": trav_blocks[:15],
    "level_deps_count": len(lvl_deps),
    "level_suspicious_deps": [d for d in lvl_deps if any(k in d for k in ("PSD_", "CHT_", "Sandbox", "ABP_", "Character"))],
}))
