import unreal

root = "/Game/_AnimBuild/W04_PureModularALS"
character_path = root + "/BP_W04_ModularChar"
game_mode_path = root + "/GM_W04_PureModularALS"
level_path = root + "/L_W04_PureModularALS"
EA = unreal.EditorAssetLibrary
AT = unreal.AssetToolsHelpers.get_asset_tools()


def asset_or_create(path, name, cls, factory):
    if EA.does_asset_exist(path):
        return unreal.load_asset(path)
    return AT.create_asset(name, root, cls, factory)


char_factory = unreal.BlueprintFactory()
char_factory.set_editor_property("parent_class", unreal.AnimBuildCharacter)
char_bp = asset_or_create(character_path, "BP_W04_ModularChar", unreal.Blueprint, char_factory)
char_cdo = unreal.get_default_object(char_bp.generated_class())
mesh_component = char_cdo.get_editor_property("mesh")
mesh_component.set_editor_property("skeletal_mesh_asset", unreal.load_asset("/ALS/ALS/Character/SKM_Als"))
mesh_component.set_editor_property("anim_class", unreal.load_class(None, root + "/ABP_W04_Main.ABP_W04_Main_C"))
mesh_component.set_editor_property("relative_location", unreal.Vector(0.0, 0.0, -88.0))
mesh_component.set_editor_property("relative_rotation", unreal.Rotator(0.0, 0.0, 90.0))
mesh_component.set_editor_property("bounds_scale", 5.0)
unreal.BlueprintEditorLibrary.compile_blueprint(char_bp)
EA.save_asset(character_path, only_if_is_dirty=False)


gm_factory = unreal.BlueprintFactory()
gm_factory.set_editor_property("parent_class", unreal.GameModeBase)
gm_bp = asset_or_create(game_mode_path, "GM_W04_PureModularALS", unreal.Blueprint, gm_factory)
gm_cdo = unreal.get_default_object(gm_bp.generated_class())
gm_cdo.set_editor_property("default_pawn_class", char_bp.generated_class())
unreal.BlueprintEditorLibrary.compile_blueprint(gm_bp)
EA.save_asset(game_mode_path, only_if_is_dirty=False)


if not EA.does_asset_exist(level_path):
    unreal.EditorLevelLibrary.new_level(level_path)
else:
    unreal.EditorLevelLibrary.load_level(level_path)
world = unreal.EditorLevelLibrary.get_editor_world()
settings = world.get_world_settings()
settings.set_editor_property("default_game_mode", gm_bp.generated_class())

actors = list(unreal.GameplayStatics.get_all_actors_of_class(world, unreal.PlayerStart))
if not actors:
    start = unreal.EditorLevelLibrary.spawn_actor_from_class(unreal.PlayerStart, unreal.Vector(0.0, 0.0, 120.0), unreal.Rotator(0.0, 0.0, 0.0))
    start.set_actor_label("W04_PlayerStart")

lights = list(unreal.GameplayStatics.get_all_actors_of_class(world, unreal.DirectionalLight))
if not lights:
    light = unreal.EditorLevelLibrary.spawn_actor_from_class(unreal.DirectionalLight, unreal.Vector(0.0, 0.0, 400.0), unreal.Rotator(-45.0, -35.0, 0.0))
    light.set_actor_label("W04_KeyLight")

floor = list(unreal.GameplayStatics.get_all_actors_of_class(world, unreal.StaticMeshActor))
if not floor:
    floor_actor = unreal.EditorLevelLibrary.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(0.0, 0.0, -10.0), unreal.Rotator(0.0, 0.0, 0.0))
    floor_actor.set_actor_label("W04_Floor")
    floor_actor.get_component_by_class(unreal.StaticMeshComponent).set_static_mesh(unreal.load_asset("/Engine/BasicShapes/Cube"))
    floor_actor.set_actor_scale3d(unreal.Vector(20.0, 20.0, 0.1))

unreal.EditorLevelLibrary.save_current_level()
print({"character": character_path, "game_mode": game_mode_path, "level": level_path})
