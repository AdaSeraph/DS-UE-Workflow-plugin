"""Project-02 editor acceptance checks for the traversal toolset."""

import json

import unreal

from animloco.toolsets.chooser_posesearch_toolset import AnimLocoChooserTools
from animloco.toolsets.traversal_toolset import AnimLocoTraversalMontageTools
from animloco.toolsets.verify_toolset import AnimLocoVerifyTools


SOURCE = "/Game/Characters/UEFN_Mannequin/Animations/Traversal/Hurdle/M_Neutral_Traversal_Hurdle_1_0_stand_F_V2_Lfoot"
MONTAGE = "/Game/_AnimBuild/W02_TraversalTests/AM_W02_Hurdle"
CHOOSER = "/Game/_AnimBuild/W02_TraversalTests/CHT_W02_OutputEnum"
ALLOWED_ROOT = "/Game/_AnimBuild/"


def payload(raw):
    return json.loads(raw)


def main():
    checks = {}
    notify_specs = json.dumps([
        {
            "type": "motion_warping",
            "start_time": 0.15,
            "duration": 0.20,
            "properties": {
                "root_motion_modifier": {
                    "warp_target_name": "FrontLedge",
                    "b_warp_translation": True,
                    "b_warp_rotation": False,
                    "b_ignore_z_axis": False,
                }
            },
        },
        {
            "type": "motion_warping",
            "start_time": 0.45,
            "duration": 0.20,
            "properties": {
                "root_motion_modifier": {
                    "warp_target_name": "BackLedge",
                    "b_warp_translation": True,
                    "b_warp_rotation": False,
                    "b_ignore_z_axis": False,
                }
            },
        },
        {
            "type": "motion_warping",
            "start_time": 0.75,
            "duration": 0.15,
            "properties": {
                "root_motion_modifier": {
                    "warp_target_name": "BackFloor",
                    "b_warp_translation": True,
                    "b_warp_rotation": False,
                    "b_ignore_z_axis": False,
                }
            },
        },
    ])

    montage_env = payload(AnimLocoTraversalMontageTools.create_or_update_montage_full(
        "/Game/_AnimBuild/W02_TraversalTests",
        "AM_W02_Hurdle",
        SOURCE,
        slot_name="DefaultSlot",
        section_name="Traversal",
        notifies_json=notify_specs,
        dry_run=False,
    ))
    checks["montage_commit"] = bool(montage_env.get("ok")) and bool((montage_env.get("guard") or {}).get("committed"))

    notify_env = payload(AnimLocoTraversalMontageTools.dump_anim_notifies_detailed(MONTAGE))
    notify_data = notify_env.get("data") or {}
    notify_rows = notify_data.get("notifies") or []
    target_names = set()
    for row in notify_rows:
        fields = row.get("root_motion_modifier_properties") or ((row.get("motion_warping") or {}).get("root_motion_modifier_properties") or {})
        if fields.get("WarpTargetName"):
            target_names.add(str(fields["WarpTargetName"]))
    checks["three_warp_targets"] = target_names.issuperset({"FrontLedge", "BackLedge", "BackFloor"})

    chooser_rows = json.dumps([
        {"result": "/Game/Characters/UEFN_Mannequin/Animations/Traversal/Hurdle/AM_M_Neutral_Traversal_Hurdle_1_0_stand_F_V2_Lfoot", "output": "Hurdle"},
        {"result": "/Game/Characters/UEFN_Mannequin/Animations/Traversal/Vault/AM_M_Neutral_Traversal_Vault_1_0_stand_F_Lfoot", "output": "Vault"},
    ])
    chooser_env = payload(AnimLocoTraversalMontageTools.build_output_enum_chooser(
        "/Game/_AnimBuild/W02_TraversalTests",
        "CHT_W02_OutputEnum",
        "/Script/GameAnimationSample.MovementChooserParams",
        "ParkourAction",
        "/Script/GameAnimationSample.EParkourActionType",
        chooser_rows,
        dry_run=False,
    ))
    chooser_data = chooser_env.get("data") or {}
    compile_report = chooser_data.get("compile_report") or []
    checks["output_enum_compile"] = bool(chooser_env.get("ok")) and any("OutputEnumColumn ParkourAction compiled" in line for line in compile_report)
    eval_env = payload(AnimLocoChooserTools.evaluate_chooser(CHOOSER, json.dumps({"ParkourAction": "Hurdle"}), True, True))
    eval_data = eval_env.get("data") or {}
    checks["output_enum_eval"] = bool(eval_env.get("ok")) and (eval_data.get("outputs") or {}).get("ParkourAction") == "Hurdle" and bool(eval_data.get("selected_assets"))

    notify_dry = payload(AnimLocoTraversalMontageTools.manage_anim_notifies(MONTAGE, notify_specs, dry_run=True))
    notify_guard = notify_dry.get("guard") or {}
    checks["notify_dry_run_rollback"] = bool(notify_dry.get("ok")) and bool(notify_guard.get("dry_run")) and bool(notify_guard.get("rolled_back")) and not notify_guard.get("violations")

    enum_dry = payload(AnimLocoTraversalMontageTools.create_user_defined_enum(
        "/Game/_AnimBuild/W02_TraversalTests", "E_W02_Actions", json.dumps(["Hurdle", "Vault", "Mantle"]), dry_run=True
    ))
    struct_dry = payload(AnimLocoTraversalMontageTools.create_user_defined_struct(
        "/Game/_AnimBuild/W02_TraversalTests", "F_W02_TraversalInput", json.dumps([{"name": "ObstacleHeight", "type": "float"}]), dry_run=True
    ))
    trace_dry = payload(AnimLocoTraversalMontageTools.build_traversal_trace_function(
        "/Game/_AnimBuild/W02_TraversalTests/BP_W02_PureParkourCharacter",
        spec_json=json.dumps({"nodes": ["ForLoopWithBreak", "CapsuleTraceByChannel", "BreakHitResult", "EvaluateChooser", "AddOrUpdateWarpTargetFromLocationAndRotation"]}),
        dry_run=True,
    ))
    checks["struct_enum_k2_plans"] = all(
        bool(item.get("ok")) and bool((item.get("data") or {}).get("dry_run_plan")) and bool((item.get("guard") or {}).get("rolled_back"))
        for item in (enum_dry, struct_dry, trace_dry)
    )

    pure_root = "/Game/_AnimBuild/PureMCP_Parkour"
    pure_assets = [
        pure_root + "/E_PureTraversalAction",
        pure_root + "/F_PureTraversalInput",
        pure_root + "/AM_PureTraversal_Hurdle",
        pure_root + "/CHT_PureTraversal",
        pure_root + "/BP_PureParkourCharacter",
        pure_root + "/L_PureParkour",
    ]
    checks["pure_mcp_assets"] = all(unreal.EditorAssetLibrary.does_asset_exist(path) for path in pure_assets)
    pure_compile = payload(AnimLocoVerifyTools.compile_and_report([
        pure_root + "/CHT_PureTraversal",
        pure_root + "/BP_PureParkourCharacter",
    ]))
    checks["pure_mcp_compile"] = bool(pure_compile.get("ok")) and (pure_compile.get("data") or {}).get("verdict") == "DONE"
    pure_chooser = payload(AnimLocoChooserTools.dump_chooser(pure_root + "/CHT_PureTraversal"))
    chooser_data = pure_chooser.get("data") or {}
    chooser_columns = chooser_data.get("columns") or []
    checks["pure_input_enum_chooser"] = (
        bool(pure_chooser.get("ok"))
        and chooser_data.get("row_count") == 3
        and len(chooser_columns) == 1
        and chooser_columns[0].get("struct") == "EnumColumn"
        and chooser_columns[0].get("property") == "ParkourAction"
    )
    graph_connections = unreal.BlueprintService.get_connections(pure_root + "/BP_PureParkourCharacter", "TryTraversalActionV2")
    graph_edges = {
        (str(row.source_node_title), str(row.source_pin_name), str(row.target_node_title), str(row.target_pin_name))
        for row in graph_connections
    }
    checks["pure_execution_graph"] = all(
        any(source in edge[0] and source_pin == edge[1] and target in edge[2] and target_pin == edge[3] for edge in graph_edges)
        for source, source_pin, target, target_pin in [
            ("Evaluate Chooser", "execute", "Evaluate Traversal Chooser", "execute"),
            ("Evaluate Traversal Chooser", "then", "Cast To AnimMontage", "execute"),
            ("Cast To AnimMontage", "then", "Add or Update Warp Target", "execute"),
            ("Cast To AnimMontage", "AsAnim Montage", "Montage Play", "MontageToPlay"),
        ]
    )
    labels = set()
    try:
        unreal.EditorLevelLibrary.load_level(pure_root + "/L_PureParkour")
        labels = {str(actor.get_actor_label()) for actor in unreal.EditorLevelLibrary.get_all_level_actors()}
    except Exception:
        labels = set()
    checks["pure_mcp_obstacles"] = {"Hurdle_1m", "Vault_1_5m", "Mantle_2_2m", "Negative_Overhead_Blocker"}.issubset(labels)

    dirty = []
    try:
        dirty = [str(package.get_path_name()) for package in unreal.EditorLoadingAndSavingUtils.get_dirty_content_packages()]
    except Exception:
        dirty = []
    checks["dirty_packages_scoped"] = all(path.startswith(ALLOWED_ROOT) for path in dirty)

    result = {"checks": checks, "dirty_packages": dirty, "notify_targets": sorted(target_names), "ok": all(checks.values())}
    print("CODEX_02_EDITOR_RESULTS_JSON=" + json.dumps(result, ensure_ascii=False, sort_keys=True))
    if not result["ok"]:
        raise RuntimeError(json.dumps(result, ensure_ascii=False))


main()
