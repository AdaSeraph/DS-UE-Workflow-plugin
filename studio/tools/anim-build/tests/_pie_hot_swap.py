import json
import unreal

ST = unreal.__dict__.setdefault("_w04_hot_swap", {})
MODE = PARAMS.get("MODE", "poll")
root = "/Game/_AnimBuild/W04_PureModularALS"
classes = [
    (0.5, "Default"),
    (2.0, "Rifle"),
    (3.5, "Box"),
    (5.0, "Torch"),
    (6.5, "Default"),
]


def game_world():
    return unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()


def tick(_dt):
    world = game_world()
    if not world:
        return
    pc = unreal.GameplayStatics.get_player_controller(world, 0)
    pawn = pc.get_controlled_pawn() if pc else None
    if not pawn:
        return
    if ST["t0"] is None:
        ST["t0"] = unreal.GameplayStatics.get_time_seconds(world)
    now = unreal.GameplayStatics.get_time_seconds(world) - ST["t0"]
    pawn.add_movement_input(unreal.Vector(1.0, 0.0, 0.0), 1.0, True)
    for index, (when, name) in enumerate(classes):
        if now >= when and index not in ST["done"]:
            ST["done"].add(index)
            mesh = pawn.get_component_by_class(unreal.SkeletalMeshComponent)
            anim = mesh.get_anim_instance() if mesh else None
            cls = unreal.load_class(None, root + "/ABP_W04_" + name + ".ABP_W04_" + name + "_C")
            row = {"time": round(now, 3), "layer": name, "class_loaded": bool(cls)}
            if anim and cls:
                try:
                    anim.unlink_anim_class_layers(cls)
                except Exception as exc:
                    row["unlink_error"] = str(exc)
                try:
                    anim.link_anim_class_layers(cls)
                    row["linked"] = True
                except Exception as exc:
                    row["link_error"] = str(exc)
            ST["switches"].append(row)


if MODE == "start":
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    les.load_level(root + "/L_W04_PureModularALS")
    ST.clear()
    ST.update({"done": set(), "switches": [], "t0": None})
    les.editor_request_begin_play()
    ST["handle"] = unreal.register_slate_post_tick_callback(tick)
    print(json.dumps({"started": True}))
elif MODE == "poll":
    world = game_world()
    if ST.get("t0") is None and world:
        ST["t0"] = unreal.GameplayStatics.get_time_seconds(world)
    pc = unreal.GameplayStatics.get_player_controller(world, 0) if world else None
    pawn = pc.get_controlled_pawn() if pc else None
    location = pawn.get_actor_location() if pawn else unreal.Vector(0.0, 0.0, 0.0)
    velocity = pawn.get_velocity().length() if pawn else 0.0
    movement = pawn.get_component_by_class(unreal.CharacterMovementComponent) if pawn else None
    chars = unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Character) if world else []
    print(json.dumps({"pie": bool(world), "switches": ST.get("switches", []), "location": [round(location.x, 1), round(location.y, 1), round(location.z, 1)], "speed": round(velocity, 1), "pawn": pawn.get_class().get_name() if pawn else None, "movement": bool(movement), "movement_mode": str(movement.get_editor_property("movement_mode")) if movement else None, "characters": [[c.get_class().get_name(), [round(c.get_actor_location().x, 1), round(c.get_actor_location().y, 1), round(c.get_actor_location().z, 1)]] for c in chars]}))
elif MODE == "stop":
    if ST.get("handle"):
        unreal.unregister_slate_post_tick_callback(ST.pop("handle"))
    unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).editor_request_end_play()
    print(json.dumps({"stopped": True, "switches": ST.get("switches", [])}))
