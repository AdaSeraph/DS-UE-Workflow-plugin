"""Create W01 runtime hosts and deterministic test levels inside Unreal.

The script is delivered through the project-01 MCP session.  It keeps runtime
host setup separate from the graph/data builders so each step can be retried
without rebuilding the Pose Search index.
"""

import json
import math
import unreal


EA = unreal.EditorAssetLibrary
AT = unreal.AssetToolsHelpers.get_asset_tools()
P = PARAMS
F = P["folder"]
if not F.startswith("/Game/_AnimBuild/"):
    raise RuntimeError(f"refusing to write outside /Game/_AnimBuild/: {F}")

log = {"folder": F, "created": [], "steps": []}


def asset_path(name):
    return f"{F}/{name}"


def load_class(path, fallback):
    if path:
        cls = unreal.load_class(None, path)
        if cls:
            return cls
    return fallback


def ensure_blueprint(name, parent_class):
    path = asset_path(name)
    bp = unreal.load_asset(path) if EA.does_asset_exist(path) else None
    if bp:
        return bp, path
    factory = unreal.BlueprintFactory()
    factory.set_editor_property("parent_class", parent_class)
    bp = AT.create_asset(name, F, unreal.Blueprint, factory)
    if not bp:
        raise RuntimeError(f"could not create {path}")
    log["created"].append(path)
    return bp, path


def set_character_defaults(bp, mesh_path, anim_class_path):
    cdo = unreal.get_default_object(bp.generated_class())
    mesh = unreal.load_asset(mesh_path)
    anim_class = unreal.load_class(None, anim_class_path)
    mesh_component = cdo.get_editor_property("mesh")
    mesh_component.set_editor_property("skeletal_mesh_asset", mesh)
    if anim_class:
        mesh_component.set_editor_property("anim_class", anim_class)
    mesh_component.set_editor_property("bounds_scale", 5.0)
    if P.get("mesh_relative_location") is not None:
        mesh_component.set_editor_property("relative_location", unreal.Vector(*P["mesh_relative_location"]))
    if P.get("mesh_yaw") is not None:
        mesh_component.set_editor_property("relative_rotation", unreal.Rotator(0, 0, float(P["mesh_yaw"])))
    capsule = cdo.get_editor_property("capsule_component")
    if P.get("capsule_half_height") is not None:
        capsule.set_editor_property("capsule_half_height", float(P["capsule_half_height"]))
    if P.get("capsule_radius") is not None:
        capsule.set_editor_property("capsule_radius", float(P["capsule_radius"]))
    movement = cdo.get_editor_property("character_movement")
    if P.get("max_walk_speed") is not None:
        movement.set_editor_property("max_walk_speed", float(P["max_walk_speed"]))
    if hasattr(cdo, "get_editor_property"):
        try:
            cdo.set_editor_property("use_controller_rotation_yaw", False)
        except Exception:
            pass
    unreal.BlueprintEditorLibrary.compile_blueprint(bp)


def ensure_game_mode(name, pawn_class):
    bp, path = ensure_blueprint(name, unreal.GameModeBase)
    cdo = unreal.get_default_object(bp.generated_class())
    cdo.set_editor_property("default_pawn_class", pawn_class)
    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    EA.save_asset(path, only_if_is_dirty=False)
    return path


def spawn_environment(include_slope=False):
    actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)

    def box(label, location, scale, rotation=None, mesh="/Engine/BasicShapes/Cube"):
        actor = actors.spawn_actor_from_class(
            unreal.StaticMeshActor,
            unreal.Vector(*location),
            rotation or unreal.Rotator(0, 0, 0),
        )
        actor.static_mesh_component.set_static_mesh(unreal.load_asset(mesh))
        actor.set_actor_scale3d(unreal.Vector(*scale))
        actor.set_actor_label(label)
        return actor

    box("Floor", (0, 0, 0), (100, 100, 1), mesh="/Engine/BasicShapes/Plane")
    if include_slope:
        theta = math.radians(15.0)
        length = 800.0
        box(
            "Ramp15",
            (300 + length * 0.5 * math.cos(theta), 0, length * 0.5 * math.sin(theta) - 10),
            (length / 100, 4, 0.2),
            unreal.Rotator(0, 15, 0),
        )
        top = length * math.sin(theta)
        box("RampTop", (1370, 0, top / 2), (3, 4, top / 100))
        for index in range(int(top // 15)):
            height = top - 15 * (index + 1)
            if height > 0:
                box(f"Step{index:02d}", (1400 + 30 * index, 0, height / 2), (0.3, 4, height / 100))
    actors.spawn_actor_from_class(
        unreal.DirectionalLight, unreal.Vector(0, 0, 1000), unreal.Rotator(0, -45, 30)
    )
    actors.spawn_actor_from_class(unreal.SkyLight, unreal.Vector(0, 0, 500))
    actors.spawn_actor_from_class(unreal.SkyAtmosphere, unreal.Vector(0, 0, 0))
    actors.spawn_actor_from_class(unreal.PlayerStart, unreal.Vector(0, 0, float(P.get("start_z", 120))))


def ensure_level(name, game_mode_path, include_slope=False):
    path = asset_path(name)
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    if not EA.does_asset_exist(path):
        les.new_level(path)
        spawn_environment(include_slope)
        log["created"].append(path)
    else:
        les.load_level(path)
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    gm = unreal.load_asset(game_mode_path)
    if gm:
        world.get_world_settings().set_editor_property("default_game_mode", gm.generated_class())
    les.save_current_level()
    return path


def ensure_control_rig(name, skeletal_mesh_path):
    path = asset_path(name)
    rig = unreal.load_asset(path) if EA.does_asset_exist(path) else None
    if rig and not hasattr(rig, "set_preview_mesh"):
        EA.delete_asset(path)
        rig = None
    if not rig:
        rig = unreal.ControlRigBlueprintFactory.create_new_control_rig_asset(desired_package_path=path)
    if not rig:
        raise RuntimeError(f"could not create {path}")
    mesh = unreal.load_asset(skeletal_mesh_path)
    if mesh:
        rig.set_preview_mesh(mesh)
        hierarchy = rig.get_hierarchy()
        has_bones = bool(hierarchy and hierarchy.get_all_keys())
        if not has_bones:
            rig.get_hierarchy_controller().import_bones_from_asset(skeletal_mesh_path, "None", True, True, False, False)
    unreal.BlueprintEditorLibrary.compile_blueprint(rig)
    EA.save_asset(path, only_if_is_dirty=False)
    if path not in log["created"]:
        log["created"].append(path)
    return path


def ensure_empty_anim_blueprint(name, skeleton_path):
    path = asset_path(name)
    if EA.does_asset_exist(path):
        return path
    factory = unreal.AnimBlueprintFactory()
    factory.set_editor_property("target_skeleton", unreal.load_asset(skeleton_path))
    factory.set_editor_property("parent_class", unreal.AnimInstance)
    abp = AT.create_asset(name, F, unreal.AnimBlueprint, factory)
    if not abp:
        raise RuntimeError(f"could not create {path}")
    EA.save_asset(path, only_if_is_dirty=False)
    log["created"].append(path)
    return path


def call_native_control_rig_bridge(path, skeleton_path, reference_rig):
    bridge = getattr(unreal, "AnimLocoGaspCoreLibrary", None)
    if not bridge:
        return None
    request = {
        "asset": path,
        "skeleton": skeleton_path,
        "reference_rig": reference_rig,
        "construction_nodes": [],
        "forward_solve_nodes": [],
        "links": [],
        "proxy_bones": [],
        "target_path": path,
        "dry_run": False,
        "allowed_roots": ["/Game/_AnimBuild/"],
        "compile": True,
        "save": True,
    }
    bridge_call = getattr(bridge, "build_or_edit_control_rig", None) or getattr(bridge, "BuildOrEditControlRig", None)
    if not bridge_call:
        return None
    result = bridge_call(json.dumps(request, ensure_ascii=False))
    report = json.loads(result) if isinstance(result, str) else result
    if isinstance(report, dict) and report.get("ok") is False:
        raise RuntimeError(f"Control Rig bridge failed for {path}: {report}")
    return report


mesh = P["mesh"]
anim_class = P["anim_class"]
parent_class = load_class(P.get("parent_class", ""), unreal.Character)
bp, bp_path = ensure_blueprint(P["blueprint_name"], parent_class)
set_character_defaults(bp, mesh, anim_class)
EA.save_asset(bp_path, only_if_is_dirty=False)
gm_path = ensure_game_mode(P["game_mode_name"], bp.generated_class())
for level in P.get("levels", []):
    ensure_level(level["name"], gm_path, bool(level.get("slope")))

if P.get("empty_anim_blueprint_name"):
    ensure_empty_anim_blueprint(P["empty_anim_blueprint_name"], P["skeleton"])
if P.get("empty_blueprint_name"):
    empty_parent = load_class(P.get("parent_class", ""), unreal.Character)
    empty_bp, empty_path = ensure_blueprint(P["empty_blueprint_name"], empty_parent)
    set_character_defaults(empty_bp, mesh, P["empty_anim_class"])
    EA.save_asset(empty_path, only_if_is_dirty=False)

if P.get("control_rig_name"):
    call_native_control_rig_bridge(
        asset_path(P["control_rig_name"]), P["skeleton_mesh"], P.get("reference_rig", "")
    )
    ensure_control_rig(P["control_rig_name"], P["skeleton_mesh"])

print(json.dumps(log))
