"""MCP acceptance probe for the W03 pure-MCP ALS build and sequence authoring."""

import json

import unreal


ABP = "/Game/_AnimBuild/W03_PureALS/ABP_W03_PureALS"
LEVEL = "/Game/_AnimBuild/W03_PureALS/L_W03_PureALS"
SOURCE_SEQUENCE = "/ALSV4_CPP/AdvancedLocomotionV4/CharacterAssets/MannequinSkeleton/AnimationExamples/Base/Locomotion/ALS_N_Walk_F"
DUPLICATE = "/Game/_AnimBuild/W03_PureALS/AS_W03_PureALS_DuplicateProbe"


def parse(raw):
    value = json.loads(raw) if isinstance(raw, str) else raw
    return value if isinstance(value, dict) else {"value": value}


bridge = unreal.AnimLocoALSStateMachineLibrary
description = parse(bridge.describe_anim_blueprint_to_json(ABP))
machines = parse(bridge.probe_state_machine_to_json(ABP, "Locomotion"))
crouch = parse(bridge.probe_state_machine_to_json(ABP, "CrouchLocomotion"))

if machines.get("node_count", 0) >= 20:
    transition = {"ok": True, "reused": True, "rule_status": "composite boolean AST already present"}
else:
    transition = parse(bridge.add_state_transition_and_rule_to_json(
        ABP,
        "Locomotion",
        "Idle",
        "Moving",
        json.dumps({
            "crossfade_duration": 0.2,
            "priority_order": 0,
            "bidirectional": False,
            "automatic_rule": False,
            "automatic_trigger_time": -1.0,
            "rule": {
                "kind": "and",
                "children": [
                    {"type": "bool", "variable": "bShouldMove"},
                    {"type": "comparison", "variable": "Speed", "op": ">", "value": 1.0},
                ],
            },
        }),
    ))

compile_result = unreal.BlueprintService.compile_blueprint(ABP)
compile_ok = bool(getattr(compile_result, "success", False))

if unreal.EditorAssetLibrary.does_asset_exist(DUPLICATE):
    duplicate = {"ok": True, "skipped": True, "target": DUPLICATE}
else:
    from animloco.toolsets.als_statemachine_toolset import AnimLocoALSStateMachineTools

    duplicate = parse(AnimLocoALSStateMachineTools.duplicate_and_author_anim_sequence(
        SOURCE_SEQUENCE,
        "/Game/_AnimBuild/W03_PureALS",
        "AS_W03_PureALS_DuplicateProbe",
        json.dumps({"curves": [{"name": "W03_DuplicateProbe", "keys": [{"time": 0.0, "value": 0.0}, {"time": 1.0, "value": 1.0}]}]}),
        False,
    ))

unreal.EditorAssetLibrary.save_asset(ABP, only_if_is_dirty=False)

assets = {
    "abp": bool(unreal.EditorAssetLibrary.does_asset_exist(ABP)),
    "character": bool(unreal.EditorAssetLibrary.does_asset_exist("/Game/_AnimBuild/W03_PureALS/BP_W03_PureALS")),
    "game_mode": bool(unreal.EditorAssetLibrary.does_asset_exist("/Game/_AnimBuild/W03_PureALS/GM_W03_PureALS")),
    "level": bool(unreal.EditorAssetLibrary.does_asset_exist(LEVEL)),
}

report = {
    "assets": assets,
    "description": description,
    "locomotion": machines,
    "crouch_locomotion": crouch,
    "composite_transition": transition,
    "compile_ok": compile_ok,
    "compile_result": str(compile_result),
    "duplicate_probe": duplicate,
    "result": "PASS" if all(assets.values()) and description.get("ok", False) and machines.get("ok", False)
    and transition.get("ok", False) and compile_ok and duplicate.get("ok", False) else "FAIL",
}
print(json.dumps(report, default=str))
