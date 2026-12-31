"""Stage 5b (In-Editor): Duplicate ALS_DemoLevel -> L_AB_Test, set GM_AB_Test, clean NPCs, add PlayerStart & 20-deg ramp."""
import json
import unreal

DST_MAP = "/Game/_AnimBuild/DistilledALS/L_AB_Test"
SRC_MAP = "/Game/AdvancedLocomotionV4/Levels/ALS_DemoLevel"
GM_PATH = "/Game/_AnimBuild/DistilledALS/GM_AB_Test"
EA = unreal.EditorAssetLibrary

world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
if "L_AB_Test" not in world.get_path_name():
    if not EA.duplicate_asset(SRC_MAP, DST_MAP):
        raise RuntimeError(f"Failed duplicating {SRC_MAP} -> {DST_MAP}")
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    if not les.load_level(DST_MAP):
        raise RuntimeError(f"Failed loading {DST_MAP}")
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
ws = world.get_world_settings()
gm_loaded = unreal.load_asset(GM_PATH)
ws.set_editor_property("default_game_mode", gm_loaded.generated_class())

ell = unreal.EditorLevelLibrary
removed = []
has_ps = False
has_ramp = False
for a in list(ell.get_all_level_actors() or []):
    cls = str(a.get_class().get_name())
    lbl = str(a.get_actor_label())
    if "PlayerStart" in cls:
        has_ps = True
    if lbl == "AB_Test_SlopeRamp_20deg":
        has_ramp = True
    if "ALS_AnimMan_CharacterBP" in cls or "ALS_Base_CharacterBP" in cls:
        removed.append(lbl)
        ell.destroy_actor(a)

if not has_ps:
    ps = ell.spawn_actor_from_class(unreal.PlayerStart, unreal.Vector(-2000.0, -1000.0, 92.0), unreal.Rotator(pitch=0.0, yaw=0.0, roll=0.0))
    if ps:
        ps.set_actor_label("AB_Test_PlayerStart")

if not has_ramp:
    ramp_mesh = unreal.load_asset("/Engine/BasicShapes/Cube.Cube")
    if ramp_mesh:
        ramp = ell.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(-2000.0, -400.0, 35.0), unreal.Rotator(pitch=20.0, yaw=0.0, roll=0.0))
        if ramp:
            ramp.set_actor_label("AB_Test_SlopeRamp_20deg")
            ramp.set_actor_scale3d(unreal.Vector(5.0, 2.5, 0.25))
            smc = ramp.get_editor_property("static_mesh_component")
            smc.set_editor_property("static_mesh", ramp_mesh)

ell.save_current_level()
print(json.dumps({"ok": True, "map": DST_MAP, "removed_npcs": removed, "has_ps_created": not has_ps, "has_ramp_created": not has_ramp}))
