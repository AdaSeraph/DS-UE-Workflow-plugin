# Runs INSIDE the editor. Adds a movable CameraActor ("CaptureCam") to a test level, for pie_test.py --capture (Python
# cannot spawn actors into the PIE world, so the camera is placed in the level and moved during PIE). Writes ONLY the
# level, which must be under /Game/_AnimBuild/.
import json
import unreal

lvl = PARAMS["level"]
if not lvl.startswith("/Game/_AnimBuild/"):
    raise RuntimeError(f"refusing to write outside /Game/_AnimBuild/: {lvl}")
les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
les.load_level(lvl)
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
have = [a for a in eas.get_all_level_actors() if isinstance(a, unreal.CameraActor)]
if not have:
    cam = eas.spawn_actor_from_class(unreal.CameraActor, unreal.Vector(0, 400, 150))
    cam.set_actor_label("CaptureCam")
    cam.root_component.set_mobility(unreal.ComponentMobility.MOVABLE)
    les.save_current_level()
print(json.dumps({"level": lvl, "camera": "existing" if have else "added"}))
