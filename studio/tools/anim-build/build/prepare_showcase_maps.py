"""Prepare the phase-seven showcase maps and per-architecture game modes.

Run inside the 8017 editor through ``run_editor.py``. Every created or edited
asset stays below ``/Game/_AnimBuild/``.
"""

import json
import unreal


ROOT = "/Game/_AnimBuild"
MAP_ROOT = ROOT + "/Maps"
SOURCE_MAPS = {
    "DefaultLevel": "/Game/Levels/DefaultLevel",
    "LocomotorLevel": "/Game/Levels/LocomotorLevel",
    "LookAtPOI_Level": "/Game/Levels/LookAtPOI_Level",
    "RagdollLevel": "/Game/Levels/RagdollLevel",
}
EA = unreal.EditorAssetLibrary
AT = unreal.AssetToolsHelpers.get_asset_tools()


def ensure_blueprint(name, folder, parent_class):
    path = f"{folder}/{name}"
    bp = unreal.load_asset(path) if EA.does_asset_exist(path) else None
    if bp:
        return bp, path
    factory = unreal.BlueprintFactory()
    factory.set_editor_property("parent_class", parent_class)
    bp = AT.create_asset(name, folder, unreal.Blueprint, factory)
    if not bp:
        raise RuntimeError(f"could not create {path}")
    return bp, path


def prepare_game_modes():
    character_classes = {
        "GASP": unreal.load_class(None, "/Game/_AnimBuild/Showcase_GASP/BP_GASP_Showcase.BP_GASP_Showcase_C"),
        "ALS": unreal.load_class(None, "/Game/_AnimBuild/Showcase_ALS/BP_ALS_Showcase.BP_ALS_Showcase_C"),
        "ALS_GASP": unreal.load_class(None, "/Game/_AnimBuild/Showcase_ALS_GASP/BP_ALS_GASP_Showcase.BP_ALS_GASP_Showcase_C"),
    }
    modes = {}
    for architecture in ("GASP", "ALS", "ALS_GASP", "Hub"):
        name = "GM_Showcase_Hub" if architecture == "Hub" else f"GM_Showcase_{architecture}"
        bp, path = ensure_blueprint(name, MAP_ROOT, unreal.AnimBuildHubGameMode)
        cdo = unreal.get_default_object(bp.generated_class())
        cdo.set_editor_property("initial_architecture", "GASP" if architecture == "Hub" else architecture)
        cdo.set_editor_property("gasp_character_class", character_classes["GASP"])
        cdo.set_editor_property("als_character_class", character_classes["ALS"])
        cdo.set_editor_property("alsgasp_character_class", character_classes["ALS_GASP"])
        unreal.BlueprintEditorLibrary.compile_blueprint(bp)
        EA.save_asset(path, only_if_is_dirty=False)
        modes[architecture] = (bp, path)
    return modes


def ensure_source_maps():
    """Copy the four original maps once, preserving each source package name."""
    created = []
    for name, source in SOURCE_MAPS.items():
        target = f"{MAP_ROOT}/{name}"
        if EA.does_asset_exist(target):
            continue
        duplicate = EA.duplicate_asset(source, target)
        if not duplicate:
            raise RuntimeError(f"could not duplicate {source} to {target}")
        created.append(target)
    return created


def duplicate_maps(modes):
    # Duplicate each source map at its original name before editing any world.
    # Deleting/reduplicating resident UWorld packages triggers the UE stale-world
    # guard and can take the editor down. Existing destinations are retained.
    created = []
    map_modes = {
        "L_GASP_Showcase": modes["GASP"][0],
        "L_ALS_Showcase": modes["ALS"][0],
        "L_ALS_GASP_Showcase": modes["ALS_GASP"][0],
        "L_Arch_Playtest_Hub": modes["Hub"][0],
    }
    source_for = {
        "L_GASP_Showcase": SOURCE_MAPS["DefaultLevel"],
        "L_ALS_Showcase": SOURCE_MAPS["DefaultLevel"],
        "L_ALS_GASP_Showcase": SOURCE_MAPS["DefaultLevel"],
        "L_Arch_Playtest_Hub": SOURCE_MAPS["DefaultLevel"],
    }
    for name, game_mode in map_modes.items():
        target = f"{MAP_ROOT}/{name}"
        source = source_for[name]
        if not EA.does_asset_exist(target):
            duplicate = EA.duplicate_asset(source, target)
            if not duplicate:
                raise RuntimeError(f"could not duplicate {source} to {target}")
            created.append(target)

        # Setting WorldSettings through the loaded World object avoids a level
        # switch and keeps all five map packages from becoming resident worlds.
        world = unreal.load_asset(target)
        if not world:
            raise RuntimeError(f"could not load map asset {target}")
        settings = world.get_world_settings()
        settings.set_editor_property("default_game_mode", game_mode.generated_class())
        EA.save_asset(target, only_if_is_dirty=False)
    return created


modes = prepare_game_modes()
source_maps = ensure_source_maps()
created_maps = duplicate_maps(modes)
print(json.dumps({
    "game_modes": {key: path for key, (_, path) in modes.items()},
    "source_maps": source_maps,
    "duplicated_maps": created_maps,
    "hub": f"{MAP_ROOT}/L_Arch_Playtest_Hub",
}, ensure_ascii=False))
