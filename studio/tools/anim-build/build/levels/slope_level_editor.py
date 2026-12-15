# Runs INSIDE the editor. Test level for foot contact on uneven ground: floor, a 15 degree ramp (~200 cm rise), a top,
# then 15 cm steps back down along +X. PARAMS: level (path), gm (GameMode asset). Built from scratch: duplicating a
# level leaves the copy resident and the next level load asserts the editor ("World Memory Leaks").
import unreal, json
EA = unreal.EditorAssetLibrary
lvl = PARAMS.get("level", "/Game/_AnimBuild/UEFN_MM2/L_UEFNSlope")
les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
if not EA.does_asset_exist(lvl):
    les.new_level(lvl)
    def box(label, loc, scale, rot=unreal.Rotator(roll=0, pitch=0, yaw=0), mesh="/Engine/BasicShapes/Cube"):
        a = eas.spawn_actor_from_class(unreal.StaticMeshActor, loc, rot)
        a.static_mesh_component.set_static_mesh(unreal.load_asset(mesh)); a.set_actor_scale3d(scale); a.set_actor_label(label)
    box("Floor", unreal.Vector(0, 0, 0), unreal.Vector(100, 100, 1), mesh="/Engine/BasicShapes/Plane")
    # a 15° ramp from x=300 to x=1070 (rises ~200 cm), a flat top, then 6 steps of 15 cm going back down
    import math
    th = math.radians(15); L = 800.0
    box("Ramp", unreal.Vector(300 + L / 2 * math.cos(th), 0, L / 2 * math.sin(th) - 10), unreal.Vector(L / 100, 4, 0.2),
        unreal.Rotator(roll=0, pitch=15, yaw=0))
    top = L * math.sin(th)
    box("Top", unreal.Vector(1070 + 150, 0, top / 2), unreal.Vector(3, 4, top / 100))
    for i in range(int(top // 15)):
        h = top - 15 * (i + 1)
        if h > 0:
            box(f"Step{i}", unreal.Vector(1370 + 30 * i + 15, 0, h / 2), unreal.Vector(0.3, 4, h / 100))
    eas.spawn_actor_from_class(unreal.DirectionalLight, unreal.Vector(0, 0, 1000), unreal.Rotator(roll=0, pitch=-45, yaw=30))
    eas.spawn_actor_from_class(unreal.SkyLight, unreal.Vector(0, 0, 500))
    eas.spawn_actor_from_class(unreal.SkyAtmosphere, unreal.Vector(0, 0, 0))
    eas.spawn_actor_from_class(unreal.PlayerStart, unreal.Vector(0, 0, 120))
else:
    les.load_level(lvl)
gm = unreal.load_asset(PARAMS.get("gm", "/Game/_AnimBuild/UEFN_MM2/GM_UEFNAuto"))
unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world().get_world_settings().set_editor_property("default_game_mode", gm.generated_class())
les.save_current_level()
print(json.dumps({"level": lvl}))
