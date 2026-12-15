# Runs INSIDE the editor. A flat test level whose GameMode override is a reference project's own game mode (ALS-Community's
# ALS_GameMode_SP spawns its ALS_CharacterBP), so the reference character drives the same PIE route as a built one.
# Same floor, light and start as character_editor.py. Writes ONLY under PARAMS["folder"].
import json
import unreal

EA = unreal.EditorAssetLibrary
P = PARAMS
F = P["folder"]
if not F.startswith("/Game/_AnimBuild/"):
    raise RuntimeError(f"refusing to write outside /Game/_AnimBuild/: {F}")
lvl = f"{F}/L_{P['name']}"
if EA.does_asset_exist(lvl):
    raise RuntimeError(f"{lvl} already exists")
gm = unreal.load_class(None, P["game_mode"])
if not gm:
    raise RuntimeError(f"no game mode class {P['game_mode']}")
les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
les.new_level(lvl)
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
floor = eas.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(0, 0, 0))
floor.static_mesh_component.set_static_mesh(unreal.load_asset("/Engine/BasicShapes/Plane"))
floor.set_actor_scale3d(unreal.Vector(P.get("floor_scale", 50.0), P.get("floor_scale", 50.0), 1))
floor.set_actor_label("Floor")
eas.spawn_actor_from_class(unreal.DirectionalLight, unreal.Vector(0, 0, 1000), unreal.Rotator(roll=0, pitch=-45, yaw=30)).set_actor_label("Sun")
eas.spawn_actor_from_class(unreal.SkyLight, unreal.Vector(0, 0, 500)).set_actor_label("Sky")
eas.spawn_actor_from_class(unreal.SkyAtmosphere, unreal.Vector(0, 0, 0)).set_actor_label("Atmosphere")
eas.spawn_actor_from_class(unreal.PlayerStart, unreal.Vector(0, 0, P.get("start_z", 110.0))).set_actor_label("Start")
# a movable camera for pie_test.py --capture (Python cannot spawn actors into the PIE world)
cap_cam = eas.spawn_actor_from_class(unreal.CameraActor, unreal.Vector(0, 400, 150))
cap_cam.set_actor_label("CaptureCam")
cap_cam.root_component.set_mobility(unreal.ComponentMobility.MOVABLE)
world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
world.get_world_settings().set_editor_property("default_game_mode", gm)
les.save_current_level()
print(json.dumps({"level": lvl, "game_mode": P["game_mode"]}))
