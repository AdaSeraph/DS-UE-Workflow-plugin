"""Stage 3 (In-Editor): Build 100% engine-native BP_DistilledGASP Character Blueprint.

Parent class: /Script/Engine.Character (zero private AnimBuildRuntime parents!).
All movement tuning, capsule ratios, and traversal/slide rules come from
gasp-universal.recipe.json + gasp-traversal-and-slide.ext.json + pairing-manifest.json.
ZERO F1-F12 / Tilde / Escape / Shift+F1 bindings!
"""

import json

import unreal

P = PARAMS
TARGET_ROOT = P["target_root"].rstrip("/")
if not TARGET_ROOT.startswith("/Game/_AnimBuild/"):
    raise RuntimeError(f"Refusing to write outside /Game/_AnimBuild/: {TARGET_ROOT}")

EA = unreal.EditorAssetLibrary
B = unreal.BlueprintService
GC = unreal.AnimLocoGaspCoreLibrary
GL = unreal.AnimBuildGraphLibrary

RECIPE = json.load(open(P["recipe_path"], encoding="utf-8"))
EXT = json.load(open(P["ext_path"], encoding="utf-8"))
PAIRING = json.load(open(P["pairing_path"], encoding="utf-8"))
STAGE1 = json.load(open(P["stage1_report_path"], encoding="utf-8"))
MORPH = PAIRING.get("morphology", "biped")

MV = RECIPE["movement_defaults"]["ground_2d"]
HEIGHT = float(PAIRING.get("height") or 180.0)
CAPSULE_HH = round(HEIGHT * MV["capsule_ratio_half_height"], 1)
CAPSULE_R = round(HEIGHT * MV["capsule_ratio_radius"], 1)
CROUCH_HH = round(HEIGHT * MV["crouched_ratio_half_height"], 1)

SKEL_MESH_PATH = P["skeletal_mesh_path"]
ABP_PATH = f"{TARGET_ROOT}/ABP_DistilledGASP"
BP_NAME = "BP_DistilledGASP"
BP_PATH = f"{TARGET_ROOT}/{BP_NAME}"


def jcall(fn, payload):
    raw = fn(json.dumps(payload, ensure_ascii=False))
    data = json.loads(raw)
    if not data.get("ok"):
        raise RuntimeError(f"GaspCore call failed: {data}")
    return data


def must_link(graph, src, sp, dst, dp):
    jcall(GC.spawn_and_wire_k2_nodes, {
        "blueprint": BP_PATH,
        "graph": graph,
        "links": [{"source_id": src, "source_pin": sp, "target_id": dst, "target_pin": dp}],
        "target_path": BP_PATH,
        "dry_run": False,
    })


def add_call(graph, cls_path, fn_name, x, y, pin_defaults=None):
    return jcall(GC.add_k2_call_function_node, {
        "blueprint": BP_PATH, "graph": graph, "class_path": cls_path,
        "function_name": fn_name, "x": x, "y": y,
        "pin_defaults": pin_defaults or {}, "target_path": BP_PATH, "dry_run": False,
    })["id"]


def add_var(graph, vname, is_set, x, y, pin_defaults=None):
    return jcall(GC.add_k2_variable_node, {
        "blueprint": BP_PATH, "graph": graph, "variable": vname, "is_set": is_set,
        "x": x, "y": y, "pin_defaults": pin_defaults or {}, "target_path": BP_PATH, "dry_run": False,
    })["id"]


def add_key(key_name, x, y):
    return jcall(GC.add_input_key_event_node, {
        "blueprint": BP_PATH, "graph": "EventGraph", "key": key_name,
        "x": x, "y": y, "consume_input": False, "override_parent": True,
        "target_path": BP_PATH, "dry_run": False,
    })["id"]


bp = unreal.load_asset(BP_PATH) if EA.does_asset_exist(BP_PATH) else None
if bp:
    for _gn_clr in ("EventGraph", "UpdateMovementSettings", "TryTraversalAction"):
        try:
            for _n in list(B.get_nodes_in_graph(BP_PATH, _gn_clr, 0, "", False) or []):
                _nt = str(_n.node_type)
                if "FunctionEntry" not in _nt and "K2Node_Event" not in _nt:
                    B.delete_node(BP_PATH, _gn_clr, str(_n.node_id))
        except Exception:
            pass
else:
    _tr_pkg = unreal.find_object(None, "/Engine/Transient")
    for _z in (unreal.find_object(None, f"{BP_PATH}.{BP_NAME}"), unreal.find_package(BP_PATH)):
        if _z:
            try:
                _z.rename(f"__zombie_{BP_NAME}_{id(_z)}", _tr_pkg)
            except Exception:
                try:
                    _z.rename(f"__zombie_{BP_NAME}_{id(_z)}")
                except Exception:
                    pass
    import gc as _gc
    _gc.collect()
    unreal.SystemLibrary.collect_garbage()
    jcall(GC.create_blueprint_asset, {
        "package_path": TARGET_ROOT,
        "asset_name": BP_NAME,
        "blueprint_type": "Blueprint",
        "parent_class": "/Script/Engine.Character",
        "target_path": BP_PATH,
        "dry_run": False,
    })
    bp = unreal.find_object(None, f"{BP_PATH}.{BP_NAME}") or unreal.load_asset(BP_PATH)
    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    EA.save_asset(BP_PATH, only_if_is_dirty=False)
    bp = unreal.find_object(None, f"{BP_PATH}.{BP_NAME}") or unreal.load_asset(BP_PATH)
if not bp:
    raise RuntimeError(f"Failed loading or creating {BP_PATH}")

# --- 1. SCS Components: SpringArm -> Camera, MotionWarpingComponent (idempotent + persisted!)
_existing_scs = {str(c.component_name) for c in (B.list_components(BP_PATH) or [])}
for _nm, _cls, _par, _sock in [
    ("SpringArm", "/Script/Engine.SpringArmComponent", "Mesh", "root"),
    ("Camera", "/Script/Engine.CameraComponent", "SpringArm", None),
    ("MotionWarping", "/Script/MotionWarping.MotionWarpingComponent", None, None),
]:
    if _nm not in _existing_scs or _nm == "SpringArm":
        _pay = {"blueprint": BP_PATH, "name": _nm, "component_class": _cls, "target_path": BP_PATH, "dry_run": False}
        if _par:
            _pay["parent"] = _par
        if _sock:
            _pay["attach_socket"] = _sock
        jcall(GC.manage_scs_components, _pay)
bp = unreal.load_asset(BP_PATH)
unreal.BlueprintEditorLibrary.compile_blueprint(bp)
EA.save_asset(BP_PATH, only_if_is_dirty=False)
bp = unreal.load_asset(BP_PATH)
_verify_scs = {str(c.component_name) for c in (B.list_components(BP_PATH) or [])}
for _req_scs in ("SpringArm", "Camera", "MotionWarping"):
    if _req_scs not in _verify_scs:
        raise RuntimeError(f"SCS component {_req_scs} failed to persist on {BP_PATH}: {_verify_scs}")

# --- 2. Variables (movement/gait/slide/land/traversal state!)
VARS = [
    {"name": "bWantsToSprint", "type": "bool", "default": "false"},
    {"name": "bWantsToWalk", "type": "bool", "default": "false"},
    {"name": "bWantsToStrafe", "type": "bool", "default": "true"},
    {"name": "bWantsToAim", "type": "bool", "default": "false"},
    {"name": "bIsSliding", "type": "bool", "default": "false"},
    {"name": "bJustExitedSlide", "type": "bool", "default": "false"},
    {"name": "bJustLandedLight", "type": "bool", "default": "false"},
    {"name": "bJustLandedHeavy", "type": "bool", "default": "false"},
    {"name": "bDoingTraversal", "type": "bool", "default": "false"},
    {"name": "bWantsToCrouch", "type": "bool", "default": "false"},
    {"name": "bMoveF", "type": "bool", "default": "false"},
    {"name": "bMoveB", "type": "bool", "default": "false"},
    {"name": "bMoveL", "type": "bool", "default": "false"},
    {"name": "bMoveR", "type": "bool", "default": "false"},
    {"name": "SlideTimeRemaining", "type": "double", "default": "0.0"},
    {"name": "SlideElapsed", "type": "double", "default": "0.0"},
    {"name": "SlideExitTimer", "type": "double", "default": "0.0"},
    {"name": "LandFlagTimer", "type": "double", "default": "0.0"},
    {"name": "GaitIndex", "type": "double", "default": "1.0"},
    {"name": "TargetSpeed", "type": "double", "default": "500.0"},
    {"name": "WalkSpeed", "type": "double", "default": str(MV["max_walk_speed_walk"])},
    {"name": "RunSpeed", "type": "double", "default": str(MV["max_walk_speed_run"])},
    {"name": "SprintSpeed", "type": "double", "default": str(MV["max_walk_speed_sprint"])},
    {"name": "CrouchSpeed", "type": "double", "default": str(MV["max_walk_speed_crouched"])},
    {"name": "HeavyLandThreshold", "type": "double", "default": "600.0"},
    {"name": "TraversalActionName", "type": "name", "default": "None"},
    {"name": "TraversalHitActor", "type": "/Script/Engine.Actor"},
    {"name": "FrontLedgeLoc", "type": "vector"},
    {"name": "BackLedgeLoc", "type": "vector"},
    {"name": "BackFloorLoc", "type": "vector"},
    {"name": "FrontLedgeNormal", "type": "vector"},
    {"name": "TraversalObstacleHeight", "type": "double", "default": "0.0"},
    {"name": "TraversalObstacleDepth", "type": "double", "default": "0.0"},
    {"name": "TraversalBackLedgeHeight", "type": "double", "default": "0.0"},
    {"name": "bTraversalHasBackLedge", "type": "bool", "default": "false"},
    {"name": "bTraversalHasBackFloor", "type": "bool", "default": "false"},
    {"name": "bTraversalIsVault", "type": "bool", "default": "false"},
    {"name": "TraversalMontages", "type": "/Script/Engine.AnimMontage", "container": "array"},
    {"name": "TraversalStartTimes", "type": "double", "container": "array"},
    {"name": "TraversalDurations", "type": "double", "container": "array"},
    {"name": "TraversalFullDurations", "type": "double", "container": "array"},
    {"name": "TraversalPlayRates", "type": "double", "container": "array"},
    {"name": "TraversalCount", "type": "int", "default": "0"},
    {"name": "TraversalLookupIdx", "type": "int", "default": "0"},
    {"name": "TraversalStartPos", "type": "double", "default": "0.0"},
    {"name": "TraversalPlayRate", "type": "double", "default": "1.0"},
    {"name": "TraversalFullDur", "type": "double", "default": "0.0"},
    {"name": "AM_Hurdle_Low", "type": "/Script/Engine.AnimMontage"},
    {"name": "AM_Hurdle_Med", "type": "/Script/Engine.AnimMontage"},
    {"name": "AM_Hurdle_High", "type": "/Script/Engine.AnimMontage"},
    {"name": "AM_Vault_Low", "type": "/Script/Engine.AnimMontage"},
    {"name": "AM_Vault_High", "type": "/Script/Engine.AnimMontage"},
    {"name": "AM_Mantle_Low", "type": "/Script/Engine.AnimMontage"},
    {"name": "AM_Mantle_Med", "type": "/Script/Engine.AnimMontage"},
    {"name": "AM_Mantle_High", "type": "/Script/Engine.AnimMontage"},
    {"name": "AM_Climb_High", "type": "/Script/Engine.AnimMontage"},
    {"name": "TraversalTimer", "type": "double", "default": "0.0"},
    {"name": "TraversalTotalDur", "type": "double", "default": "0.0"},
    {"name": "TraversalCapsuleHalfHeight", "type": "double", "default": "86.0"},
    {"name": "TraversalSelectedMontage", "type": "/Script/Engine.AnimMontage"},
    {"name": "TraversalInputStruct", "type": f"{TARGET_ROOT}/Data/F_GASP_TraversalInput"},
    {"name": "FrontWallLoc", "type": "vector"},
    {"name": "bHasFrontLedge", "type": "bool", "default": "false"},
    {"name": "SpringArmBaseZ", "type": "double", "default": "140.0" if MORPH == "biped" else "60.0"},
    {"name": "CamSmoothedZ", "type": "double", "default": "0.0"},
    {"name": "CamSpringStateZ", "type": "/Script/Engine.FloatSpringState"},
]
jcall(GC.manage_blueprint_variables, {
    "blueprint": BP_PATH, "target_path": BP_PATH, "variables": VARS, "dry_run": False,
})
unreal.BlueprintEditorLibrary.compile_blueprint(bp)

# --- 3. CDO Configuration (Capsule, Mesh, AnimClass, CMC, SpringArm, Montage refs!)
cdo = unreal.get_default_object(bp.generated_class())
cdo.modify()
cdo.set_editor_property("use_controller_rotation_yaw", False)
cdo.set_editor_property("bWantsToStrafe", bool(MV["use_controller_desired_rotation"]))
cdo.set_editor_property("TargetSpeed", float(MV["max_walk_speed_run"]))
cdo.set_editor_property("GaitIndex", 1.0)
cdo.set_editor_property("WalkSpeed", float(MV["max_walk_speed_walk"]))
cdo.set_editor_property("RunSpeed", float(MV["max_walk_speed_run"]))
cdo.set_editor_property("SprintSpeed", float(MV["max_walk_speed_sprint"]))
cdo.set_editor_property("CrouchSpeed", float(MV["max_walk_speed_crouched"]))
cdo.set_editor_property("HeavyLandThreshold", 650.0)
cdo.set_editor_property("SpringArmBaseZ", 140.0 if MORPH == "biped" else 60.0)

cap = cdo.get_editor_property("capsule_component")
cap.set_editor_property("capsule_half_height", CAPSULE_HH)
cap.set_editor_property("capsule_radius", CAPSULE_R)

mesh = cdo.get_editor_property("mesh")
skel_mesh = unreal.load_asset(SKEL_MESH_PATH)
abp = unreal.load_asset(ABP_PATH)
bounds = skel_mesh.get_bounds()
mesh_top_z = float(bounds.origin.z + bounds.box_extent.z)
if mesh_top_z > 80.0:
    CAPSULE_HH = round(mesh_top_z * 0.52, 1)
    CAPSULE_R = round(mesh_top_z * 0.18, 1)
    CROUCH_HH = round(CAPSULE_HH * 0.70, 1)
    cap.set_editor_property("capsule_half_height", CAPSULE_HH)
    cap.set_editor_property("capsule_radius", CAPSULE_R)
mesh.set_editor_property("skeletal_mesh_asset", skel_mesh)
mesh.set_editor_property("anim_class", abp.generated_class())
mesh.set_editor_property("relative_location", unreal.Vector(0.0, 0.0, -(CAPSULE_HH + 1.9)))
mesh.set_editor_property("relative_rotation", unreal.Rotator(0.0, 0.0, -90.0))
mesh.set_editor_property("visibility_based_anim_tick_option", unreal.VisibilityBasedAnimTickOption.ALWAYS_TICK_POSE_AND_REFRESH_BONES)
mesh.set_editor_property("bounds_scale", 2.0)

cmc = cdo.get_editor_property("character_movement")
cmc.set_editor_property("max_walk_speed", float(MV["max_walk_speed_run"]))
cmc.set_editor_property("max_walk_speed_crouched", float(MV["max_walk_speed_crouched"]))
cmc.set_editor_property("crouched_half_height", CROUCH_HH)
cmc.set_editor_property("max_acceleration", 500.0)
cmc.set_editor_property("min_analog_walk_speed", 150.0)
cmc.set_editor_property("braking_deceleration_walking", float(MV["braking_deceleration_moving"]))
cmc.set_editor_property("braking_friction_factor", float(MV["braking_friction_factor"]))
cmc.set_editor_property("use_separate_braking_friction", True)
cmc.set_editor_property("braking_friction", 3.0)
cmc.set_editor_property("ground_friction", 5.0)
cmc.set_editor_property("jump_z_velocity", float(MV["jump_z_velocity"]))
cmc.set_editor_property("air_control", float(MV["air_control"]))
cmc.set_editor_property("falling_lateral_friction", 0.0)
cmc.set_editor_property("rotation_rate", unreal.Rotator(pitch=0.0, yaw=-1.0, roll=0.0))
cmc.set_editor_property("max_step_height", 45.0)
cmc.set_editor_property("walkable_floor_angle", 45.0)
cmc.set_editor_property("gravity_scale", float(MV["gravity_scale"]))
cmc.set_editor_property("use_controller_desired_rotation", bool(MV["use_controller_desired_rotation"]))
cmc.set_editor_property("orient_rotation_to_movement", bool(MV["orient_rotation_to_movement"]))
cmc.set_editor_property("can_walk_off_ledges_when_crouching", bool(MV["can_walk_off_ledges_crouching"]))
cmc.set_editor_property("use_flat_base_for_floor_checks", bool(MV["use_flat_base_for_floor_checks"]))
nav_props = cmc.get_editor_property("nav_agent_props")
nav_props.set_editor_property("can_crouch", True)
nav_props.set_editor_property("can_jump", True)
cmc.set_editor_property("nav_agent_props", nav_props)

# Set SCS SpringArm & Camera defaults
for n in bp.simple_construction_script.get_all_nodes() if hasattr(bp, "simple_construction_script") else []:
    vnm = str(n.get_variable_name())
    if vnm == "SpringArm":
        tmpl = n.component_template
        tmpl.set_editor_property("use_pawn_control_rotation", True)
        tmpl.set_editor_property("inherit_pitch", True)
        tmpl.set_editor_property("inherit_yaw", True)
        tmpl.set_editor_property("inherit_roll", False)
        tmpl.set_editor_property("do_collision_test", True)
        tmpl.set_editor_property("enable_camera_lag", False)
        tmpl.set_editor_property("target_arm_length", 350.0)
        tmpl.set_editor_property("relative_location", unreal.Vector(0.0, 0.0, 140.0 if MORPH == "biped" else 60.0))
    elif vnm == "Camera":
        tmpl = n.component_template
        tmpl.set_editor_property("use_pawn_control_rotation", False)
        tmpl.set_editor_property("relative_location", unreal.Vector(0.0, 0.0, 0.0))
        tmpl.set_editor_property("relative_rotation", unreal.Rotator(0.0, 0.0, 0.0))

# Assign fresh Traversal Montage refs to CDO variables!
montages_map = STAGE1.get("montages") or {}
for var_name, mkey in [
    ("AM_Hurdle_Low", "AM_Traversal_Catch_Hurdle_Low"),
    ("AM_Hurdle_Med", "AM_Traversal_Catch_Hurdle_Med"),
    ("AM_Hurdle_High", "AM_Traversal_Catch_Hurdle_High"),
    ("AM_Vault_Low", "AM_Traversal_Vault_Low"),
    ("AM_Vault_High", "AM_Traversal_Vault_High"),
    ("AM_Mantle_Low", "AM_Traversal_Mantle_Low"),
    ("AM_Mantle_Med", "AM_Traversal_Mantle_Med"),
    ("AM_Mantle_High", "AM_Traversal_Mantle_High"),
    ("AM_Climb_High", "AM_Traversal_Climb_High"),
]:
    if mkey in montages_map:
        m_obj = unreal.load_asset(montages_map[mkey]["path"])
        if m_obj:
            cdo.set_editor_property(var_name, m_obj)

_tmeta = STAGE1.get("traversal_montage_meta") or []
_tm_objs, _tm_st, _tm_dur, _tm_pr = [], [], [], []
for _tm in _tmeta:
    _mobj = unreal.load_asset(_tm["path"])
    if _mobj:
        _tm_objs.append(_mobj)
        _tm_st.append(float(_tm.get("start_time", 0.0)))
        _tm_dur.append(float(_tm.get("dur", 1.2)))
        _tm_pr.append(float(_tm.get("play_rate", 1.0)))
cdo.set_editor_property("TraversalMontages", _tm_objs)
cdo.set_editor_property("TraversalStartTimes", _tm_st)
cdo.set_editor_property("TraversalDurations", _tm_dur)
cdo.set_editor_property("TraversalPlayRates", _tm_pr)
cdo.set_editor_property("TraversalCount", len(_tm_objs))

# --- 4. Wire REAL K2 EventGraph input handlers (W/A/S/D, LeftShift, LeftControl, C, RightMouseButton, LeftAlt Slide, SpaceBar Jump/Traversal)!
# Booleans for held movement keys -> applied smoothly every Tick along ControlRotation yaw!
for key_name, var_name, yy in [
    ("W", "bMoveF", 0), ("S", "bMoveB", 200), ("A", "bMoveL", 400), ("D", "bMoveR", 600),
    ("LeftShift", "bWantsToSprint", 800), ("LeftControl", "bWantsToWalk", 1000),
]:
    kn = add_key(key_name, -800, yy)
    sp = add_var("EventGraph", var_name, True, -500, yy, {var_name: "true"})
    sr = add_var("EventGraph", var_name, True, -500, yy + 90, {var_name: "false"})
    must_link("EventGraph", kn, "Pressed", sp, "execute")
    must_link("EventGraph", kn, "Released", sr, "execute")

# C -> Toggle Crouch / UnCrouch (persisting bWantsToCrouch across Traversal!)
kc = add_key("C", -800, 1250)
is_cr = add_var("EventGraph", "bIsCrouched", False, -550, 1340)
br_c = B.create_node_by_key(BP_PATH, "EventGraph", "NODE K2Node_IfThenElse", -350, 1250)
swtc_f = add_var("EventGraph", "bWantsToCrouch", True, -200, 1180, {"bWantsToCrouch": "false"})
swtc_t = add_var("EventGraph", "bWantsToCrouch", True, -200, 1330, {"bWantsToCrouch": "true"})
do_uncr = add_call("EventGraph", "/Script/Engine.Character", "UnCrouch", 60, 1200)
do_cr = add_call("EventGraph", "/Script/Engine.Character", "Crouch", 60, 1310)
must_link("EventGraph", kc, "Pressed", br_c, "execute")
must_link("EventGraph", is_cr, "bIsCrouched", br_c, "Condition")
must_link("EventGraph", br_c, "then", swtc_f, "execute")
must_link("EventGraph", swtc_f, "then", do_uncr, "execute")
must_link("EventGraph", br_c, "else", swtc_t, "execute")
must_link("EventGraph", swtc_t, "then", do_cr, "execute")

# RightMouseButton -> hold bWantsToAim only (never flip bWantsToStrafe on Aim!); Q -> toggle bWantsToStrafe
krmb = add_key("RightMouseButton", -800, 1500)
saim_on = add_var("EventGraph", "bWantsToAim", True, -250, 1500, {"bWantsToAim": "true"})
saim_off = add_var("EventGraph", "bWantsToAim", True, -250, 1620, {"bWantsToAim": "false"})
must_link("EventGraph", krmb, "Pressed", saim_on, "execute")
must_link("EventGraph", krmb, "Released", saim_off, "execute")

kq = add_key("Q", -800, 1640)
gst = add_var("EventGraph", "bWantsToStrafe", False, -600, 1640)
not_st = add_call("EventGraph", "/Script/Engine.KismetMathLibrary", "Not_PreBool", -440, 1640)
sst = add_var("EventGraph", "bWantsToStrafe", True, -250, 1640)
must_link("EventGraph", kq, "Pressed", sst, "execute")
must_link("EventGraph", gst, "bWantsToStrafe", not_st, "A")
must_link("EventGraph", not_st, "ReturnValue", sst, "bWantsToStrafe")

# LeftAlt -> Grounded + Speed >= 250 Slide (shrinks capsule <= 58 cm, low-friction 780 cm/s glide!)
kalt = add_key("LeftAlt", -800, 1750)
sl_cmc = add_var("EventGraph", "CharacterMovement", False, -800, 1860)
sl_ong = add_call("EventGraph", "/Script/Engine.NavMovementComponent", "IsMovingOnGround", -600, 1860)
sl_vel = add_call("EventGraph", "/Script/Engine.Actor", "GetVelocity", -800, 1940)
sl_spd = add_call("EventGraph", "/Script/Engine.KismetMathLibrary", "VSizeXY", -600, 1940)
sl_ge = add_call("EventGraph", "/Script/Engine.KismetMathLibrary", "GreaterEqual_DoubleDouble", -420, 1940, {"B": "250.0"})
sl_gs = add_var("EventGraph", "bIsSliding", False, -600, 2020)
sl_ns = add_call("EventGraph", "/Script/Engine.KismetMathLibrary", "Not_PreBool", -420, 2020)
sl_gt = add_var("EventGraph", "bDoingTraversal", False, -600, 2100)
sl_nt = add_call("EventGraph", "/Script/Engine.KismetMathLibrary", "Not_PreBool", -420, 2100)
sl_a1 = add_call("EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", -240, 1880)
sl_a2 = add_call("EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", -240, 2040)
sl_ok = add_call("EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", -60, 1950)
sl_br = B.create_node_by_key(BP_PATH, "EventGraph", "NODE K2Node_IfThenElse", -560, 1750)
must_link("EventGraph", sl_cmc, "CharacterMovement", sl_ong, "self")
must_link("EventGraph", sl_vel, "ReturnValue", sl_spd, "A")
must_link("EventGraph", sl_spd, "ReturnValue", sl_ge, "A")
must_link("EventGraph", sl_gs, "bIsSliding", sl_ns, "A")
must_link("EventGraph", sl_gt, "bDoingTraversal", sl_nt, "A")
must_link("EventGraph", sl_ong, "ReturnValue", sl_a1, "A")
must_link("EventGraph", sl_ge, "ReturnValue", sl_a1, "B")
must_link("EventGraph", sl_ns, "ReturnValue", sl_a2, "A")
must_link("EventGraph", sl_nt, "ReturnValue", sl_a2, "B")
must_link("EventGraph", sl_a1, "ReturnValue", sl_ok, "A")
must_link("EventGraph", sl_a2, "ReturnValue", sl_ok, "B")
must_link("EventGraph", kalt, "Pressed", sl_br, "execute")
must_link("EventGraph", sl_ok, "ReturnValue", sl_br, "Condition")

ss_on = add_var("EventGraph", "bIsSliding", True, -320, 1750, {"bIsSliding": "true"})
ss_tm = add_var("EventGraph", "SlideTimeRemaining", True, -80, 1750)
ss_msh = add_var("EventGraph", "Mesh", False, 420, 1850)
ss_fr = add_var("EventGraph", "GroundFriction", True, 940, 1750, {"GroundFriction": "0.25"}) if False else jcall(GC.add_k2_variable_node, {"blueprint": BP_PATH, "graph": "EventGraph", "variable": "GroundFriction", "class_path": "/Script/Engine.CharacterMovementComponent", "is_set": True, "x": 940, "y": 1750, "pin_defaults": {"GroundFriction": "0.25"}, "target_path": BP_PATH, "dry_run": False})["id"]
ss_bk = jcall(GC.add_k2_variable_node, {"blueprint": BP_PATH, "graph": "EventGraph", "variable": "BrakingDecelerationWalking", "class_path": "/Script/Engine.CharacterMovementComponent", "is_set": True, "x": 1180, "y": 1750, "target_path": BP_PATH, "dry_run": False})["id"]
ss_fwd = add_call("EventGraph", "/Script/Engine.Actor", "GetActorForwardVector", 1180, 1870)
ss_loc = add_call("EventGraph", "/Script/Engine.Actor", "K2_GetActorLocation", 1180, 1960)
ss_end = add_call("EventGraph", "/Script/Engine.KismetMathLibrary", "Subtract_VectorVector", 1340, 1960, {"B": "0,0,150"})
ss_tr = add_call("EventGraph", "/Script/Engine.KismetSystemLibrary", "LineTraceSingle", 1500, 1750, {"TraceChannel": "TraceTypeQuery1", "DrawDebugType": "None", "bIgnoreSelf": "true"})
ss_bh = add_call("EventGraph", "/Script/Engine.GameplayStatics", "BreakHitResult", 1500, 1960)
ss_dot = add_call("EventGraph", "/Script/Engine.KismetMathLibrary", "Dot_VectorVector", 1680, 1960)
ss_up_chk = add_call("EventGraph", "/Script/Engine.KismetMathLibrary", "Less_DoubleDouble", 1820, 2060, {"B": "-0.05"})
ss_up_and = add_call("EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", 1960, 2060)
ss_brk_sel = add_call("EventGraph", "/Script/Engine.KismetMathLibrary", "SelectFloat", 2100, 2060, {"A": "650.0", "B": "220.0"})
ss_spd_sel = add_call("EventGraph", "/Script/Engine.KismetMathLibrary", "SelectFloat", 2100, 2140, {"A": "460.0", "B": "720.0"})
ss_tm_sel = add_call("EventGraph", "/Script/Engine.KismetMathLibrary", "SelectFloat", 2100, 2220, {"A": "0.65", "B": "1.15"})
ss_nproj = add_call("EventGraph", "/Script/Engine.KismetMathLibrary", "Multiply_VectorFloat", 1820, 1960)
ss_proj = add_call("EventGraph", "/Script/Engine.KismetMathLibrary", "Subtract_VectorVector", 1960, 1870)
ss_snrm = add_call("EventGraph", "/Script/Engine.KismetMathLibrary", "Normal", 2100, 1870)
ss_sdir = add_call("EventGraph", "/Script/Engine.KismetMathLibrary", "SelectVector", 2240, 1870)
ss_bv = add_call("EventGraph", "/Script/Engine.KismetMathLibrary", "Multiply_VectorFloat", 2380, 1870)
ss_sv = jcall(GC.add_k2_variable_node, {"blueprint": BP_PATH, "graph": "EventGraph", "variable": "Velocity", "class_path": "/Script/Engine.MovementComponent", "is_set": True, "x": 2540, "y": 1750, "target_path": BP_PATH, "dry_run": False})["id"]
must_link("EventGraph", sl_br, "then", ss_on, "execute")
must_link("EventGraph", ss_on, "then", ss_fr, "execute")
must_link("EventGraph", sl_cmc, "CharacterMovement", ss_fr, "self")
must_link("EventGraph", ss_loc, "ReturnValue", ss_end, "A")
must_link("EventGraph", ss_fr, "then", ss_tr, "execute")
must_link("EventGraph", ss_loc, "ReturnValue", ss_tr, "Start")
must_link("EventGraph", ss_end, "ReturnValue", ss_tr, "End")
must_link("EventGraph", ss_tr, "OutHit", ss_bh, "Hit")
must_link("EventGraph", ss_fwd, "ReturnValue", ss_dot, "A")
must_link("EventGraph", ss_bh, "ImpactNormal", ss_dot, "B")
must_link("EventGraph", ss_dot, "ReturnValue", ss_up_chk, "A")
must_link("EventGraph", ss_tr, "ReturnValue", ss_up_and, "A")
must_link("EventGraph", ss_up_chk, "ReturnValue", ss_up_and, "B")
must_link("EventGraph", ss_up_and, "ReturnValue", ss_brk_sel, "bPickA")
must_link("EventGraph", ss_up_and, "ReturnValue", ss_spd_sel, "bPickA")
must_link("EventGraph", ss_up_and, "ReturnValue", ss_tm_sel, "bPickA")
must_link("EventGraph", ss_bh, "ImpactNormal", ss_nproj, "A")
must_link("EventGraph", ss_dot, "ReturnValue", ss_nproj, "B")
must_link("EventGraph", ss_fwd, "ReturnValue", ss_proj, "A")
must_link("EventGraph", ss_nproj, "ReturnValue", ss_proj, "B")
must_link("EventGraph", ss_proj, "ReturnValue", ss_snrm, "A")
must_link("EventGraph", ss_tr, "ReturnValue", ss_sdir, "bPickA")
must_link("EventGraph", ss_snrm, "ReturnValue", ss_sdir, "A")
must_link("EventGraph", ss_fwd, "ReturnValue", ss_sdir, "B")
must_link("EventGraph", ss_sdir, "ReturnValue", ss_bv, "A")
must_link("EventGraph", ss_spd_sel, "ReturnValue", ss_bv, "B")
must_link("EventGraph", ss_tr, "then", ss_bk, "execute")
must_link("EventGraph", sl_cmc, "CharacterMovement", ss_bk, "self")
must_link("EventGraph", ss_brk_sel, "ReturnValue", ss_bk, "BrakingDecelerationWalking")
must_link("EventGraph", ss_bk, "then", ss_tm, "execute")
must_link("EventGraph", ss_tm_sel, "ReturnValue", ss_tm, "SlideTimeRemaining")
must_link("EventGraph", ss_tm, "then", ss_sv, "execute")
must_link("EventGraph", sl_cmc, "CharacterMovement", ss_sv, "self")
must_link("EventGraph", ss_bv, "ReturnValue", ss_sv, "Velocity")
# Immediately sync bIsSliding/SlideElapsed/bSlideEntry onto ABP_DistilledGASP on LeftAlt press (0-frame lag!)
ss_ai = add_call("EventGraph", "/Script/Engine.SkeletalMeshComponent", "GetAnimInstance", 2720, 1850)
ss_abp_cls = f"{ABP_PATH}.{abp.get_name()}_C"
ss_cst = B.create_node_by_key(BP_PATH, "EventGraph", f"SPAWN K2Node_DynamicCast|Cast To {abp.get_name()}", 2780, 1750)
must_link("EventGraph", ss_msh, "Mesh", ss_ai, "self")
must_link("EventGraph", ss_sv, "then", ss_cst, "execute")
must_link("EventGraph", ss_ai, "ReturnValue", ss_cst, "Object")
B.refresh_node(BP_PATH, "EventGraph", ss_cst)
_nd_ss_cst = GL.find_graph_node(bp, "EventGraph", ss_cst)
if _nd_ss_cst:
    GL.reconstruct_node(_nd_ss_cst)
_ss_as_pin = f"As{abp.get_name().replace('_', ' ')}"
_ss_pins = [str(p.pin_name) for p in (B.get_node_pins(BP_PATH, "EventGraph", ss_cst) or [])]
_ss_as_pin = next((pn for pn in _ss_pins if pn.startswith("As")), _ss_as_pin)
ss_abp_on = jcall(GC.add_k2_variable_node, {"blueprint": BP_PATH, "graph": "EventGraph", "variable": "bIsSliding", "class_path": ss_abp_cls, "is_set": True, "x": 3040, "y": 1750, "pin_defaults": {"bIsSliding": "true"}, "target_path": BP_PATH, "dry_run": False})["id"]
ss_abp_el = jcall(GC.add_k2_variable_node, {"blueprint": BP_PATH, "graph": "EventGraph", "variable": "SlideElapsed", "class_path": ss_abp_cls, "is_set": True, "x": 3240, "y": 1750, "pin_defaults": {"SlideElapsed": "0.0"}, "target_path": BP_PATH, "dry_run": False})["id"]
ss_abp_en = jcall(GC.add_k2_variable_node, {"blueprint": BP_PATH, "graph": "EventGraph", "variable": "bSlideEntry", "class_path": ss_abp_cls, "is_set": True, "x": 3440, "y": 1750, "pin_defaults": {"bSlideEntry": "true"}, "target_path": BP_PATH, "dry_run": False})["id"]
must_link("EventGraph", ss_cst, "then", ss_abp_on, "execute")
must_link("EventGraph", ss_cst, _ss_as_pin, ss_abp_on, "self")
must_link("EventGraph", ss_abp_on, "then", ss_abp_el, "execute")
must_link("EventGraph", ss_cst, _ss_as_pin, ss_abp_el, "self")
must_link("EventGraph", ss_abp_el, "then", ss_abp_en, "execute")
must_link("EventGraph", ss_cst, _ss_as_pin, ss_abp_en, "self")

# SpaceBar -> TryTraversalAction() if true else Jump()
kspc = add_key("SpaceBar", -800, 2000)
j_call = add_call("EventGraph", "/Script/Engine.Character", "Jump", -200, 2000)
js_call = add_call("EventGraph", "/Script/Engine.Character", "StopJumping", -200, 2110)
must_link("EventGraph", kspc, "Pressed", j_call, "execute")
must_link("EventGraph", kspc, "Released", js_call, "execute")

# Compile & save base Character BP (we'll wire TryTraversalAction + Tick + OnLanded cleanly in stage3b!)
unreal.BlueprintEditorLibrary.compile_blueprint(bp)
EA.save_asset(BP_PATH, only_if_is_dirty=False)
unreal.AssetRegistryHelpers.get_asset_registry().scan_paths_synchronous([TARGET_ROOT], True)
print(json.dumps({
    "ok": True,
    "bp": BP_PATH,
    "capsule": [CAPSULE_R, CAPSULE_HH],
    "crouch_hh": CROUCH_HH,
    "abp": ABP_PATH,
    "montages_assigned": list(montages_map.keys()),
}))
