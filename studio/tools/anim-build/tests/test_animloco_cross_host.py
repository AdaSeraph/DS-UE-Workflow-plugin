"""Cross-Architecture In-Editor Verification Suite for AnimLoco MCP Toolsets (UE 5.8).

Automatically adapts to the open host project:
- ALSV4Host / ALS_UE58 (ALS-Community / ALSV4_CPP: StateMachine + BlendSpace + EALS* C++ enums + 18 Layering curves)
- GameAnimationSample / GameAnimationSample-2 / Unreal-3rd-Person-Parkour (GASP + Mover + Traversal + MultiEnum / OutputColumns)
- GASPALS (ALS + GASP Hybrid: MotionMatching + ABP_LayerBlending + ALI_OverlayPose)
- Init (ALS-Refactored + GASP-Refactored + GASP-ALS-R [GAR] + Mover)

Verifies:
- All 9 Python Toolsets registered & retired C++ AnimLocoCoreToolset absent
- T0: detect_architecture (including GASP-ALS-R / GAR & Mover), get_state_contract, audit_dirty_packages
- T1: profile_skeleton (multi-skeleton aware)
- T2: inspect_character_movement, inspect_mover_modes (C++ + BP Mover classes), compare_cmc_and_mover, write guard
- T3a / T3b: dump_chooser, dump_schema, dump_database
- T4: dump_anim_blueprint, dump_blueprint_structured (BlueprintDumpTool), trace_pose_path, inspect_state_machines, inspect_blend_space
- T5: list_overlay_states, infer_overlay_weights
- T7: audit_project_health
"""
import json
import unreal
from animloco.toolsets import (
    AnimLocoProjectTools,
    AnimLocoSkeletonAssetTools,
    AnimLocoMovementTools,
    AnimLocoChooserTools,
    AnimLocoPoseSearchTools,
    AnimLocoAnimGraphTools,
    AnimLocoLayeringTools,
    AnimLocoActionTools,
    AnimLocoVerifyTools,
)


def run_cross_host_checks() -> dict:
    results = {}
    assertions = {}

    def record_assert(name: str, cond: bool, detail=None):
        assertions[name] = {"passed": bool(cond), "detail": detail}

    # 1. Registry check (9 unified Python toolsets; retired C++ AnimLocoCoreToolset absent)
    has_retired_cpp_toolset = hasattr(unreal, "AnimLocoCoreToolset")
    reg_classes = [
        ("AnimLocoProjectTools", AnimLocoProjectTools),
        ("AnimLocoSkeletonAssetTools", AnimLocoSkeletonAssetTools),
        ("AnimLocoMovementTools", AnimLocoMovementTools),
        ("AnimLocoChooserTools", AnimLocoChooserTools),
        ("AnimLocoPoseSearchTools", AnimLocoPoseSearchTools),
        ("AnimLocoAnimGraphTools", AnimLocoAnimGraphTools),
        ("AnimLocoLayeringTools", AnimLocoLayeringTools),
        ("AnimLocoActionTools", AnimLocoActionTools),
        ("AnimLocoVerifyTools", AnimLocoVerifyTools),
    ]
    reg_map = {
        name: bool(unreal.ToolsetRegistry.is_toolset_class_registered(cls))
        for name, cls in reg_classes
    }
    record_assert(
        "unified_9_python_toolsets_registered",
        (not has_retired_cpp_toolset) and all(reg_map.values()),
        {"has_retired_cpp_toolset": has_retired_cpp_toolset, "registered": reg_map},
    )

    # 2. T0: Architecture detection, State Contract, and Asset Census
    arch_env = json.loads(AnimLocoProjectTools.detect_architecture(None))
    arch_data = arch_env.get("data", {})
    primary_arch = arch_data.get("primary_architecture")
    results["primary_architecture"] = primary_arch
    results["detected_families"] = arch_data.get("detected_families")
    record_assert(
        "T0_detect_architecture_valid",
        arch_env.get("ok") and primary_arch not in (None, "", "Unknown"),
        {
            "primary_architecture": primary_arch,
            "families": arch_data.get("detected_families"),
            "mover_characters": (arch_data.get("entry_assets") or {}).get("mover_characters"),
        },
    )

    contract_env = json.loads(AnimLocoProjectTools.get_state_contract(None))
    contract_data = contract_env.get("data") or {}
    total_enums = len(contract_data.get("user_defined_enums") or {}) + len(contract_data.get("native_cpp_enums") or {})
    record_assert(
        "T0_state_contract_includes_cpp_and_ude_enums",
        contract_env.get("ok") and total_enums >= 3 and len(contract_data.get("native_cpp_enums") or {}) >= 3,
        {
            "user_defined_enums": list((contract_data.get("user_defined_enums") or {}).keys())[:10],
            "native_cpp_enums": list((contract_data.get("native_cpp_enums") or {}).keys())[:15],
        },
    )

    census_env = json.loads(AnimLocoProjectTools.asset_census(None))
    census_data = census_env.get("data") or {}
    skels = (census_data.get("L0_skeletons_and_meshes") or {}).get("Skeleton") or []
    blend_spaces = (
        ((census_data.get("L1_animation_clips") or {}).get("BlendSpace") or [])
        + ((census_data.get("L1_animation_clips") or {}).get("BlendSpace1D") or [])
    )
    chars = (arch_data.get("entry_assets") or {}).get("characters") or census_data.get("L2_characters_and_movement") or []
    mover_chars = (arch_data.get("entry_assets") or {}).get("mover_characters") or []
    choosers = (census_data.get("L3_choosers_and_posesearch") or {}).get("ChooserTable") or []
    schemas = (census_data.get("L3_choosers_and_posesearch") or {}).get("PoseSearchSchema") or []
    psds = (census_data.get("L3_choosers_and_posesearch") or {}).get("PoseSearchDatabase") or []
    abps = (census_data.get("L4_anim_blueprints_and_rigs") or {}).get("AnimBlueprint") or []

    # 3. T1: Profile primary skeleton
    skel_path = ""
    if skels:
        skel_path = next((s for s in skels if "Mannequin" in s or "ALS" in s or "SKM" in s), skels[0])
        skel_env = json.loads(AnimLocoSkeletonAssetTools.profile_skeleton(skel_path))
        skel_data = skel_env.get("data") or {}
        record_assert(
            "T1_profile_skeleton",
            skel_env.get("ok") and skel_data.get("bone_count", 0) > 20,
            {"skeleton": skel_path, "bone_count": skel_data.get("bone_count"), "height": skel_data.get("height")},
        )

    # 4. T2: Inspect character movement, Mover modes (native C++ + BP) & compare_cmc_and_mover
    if chars:
        char_bp = next(
            (c for c in chars if not c.startswith("/Game/_AnimBuild") and "MovementMode" not in c and "MovementTransition" not in c),
            chars[0],
        )
        mov_env = json.loads(AnimLocoMovementTools.inspect_character_movement(char_bp))
        record_assert(
            "T2_inspect_character_movement",
            mov_env.get("ok") and bool((mov_env.get("data") or {}).get("displacement_owner")),
            {
                "character": char_bp,
                "owner": (mov_env.get("data") or {}).get("displacement_owner"),
                "has_cmc": (mov_env.get("data") or {}).get("has_cmc"),
                "has_mover": (mov_env.get("data") or {}).get("has_mover"),
            },
        )
        if not char_bp.startswith("/Game/_AnimBuild") and (mov_env.get("data") or {}).get("has_cmc"):
            illegal = json.loads(
                AnimLocoMovementTools.set_cmc_movement_params(
                    char_bp, json.dumps({"max_walk_speed": 8888.0}), False
                )
            )
            record_assert(
                "T2_write_guard_blocks_host_character",
                (not illegal.get("ok")) and bool((illegal.get("guard") or {}).get("rolled_back")),
                {"character": char_bp, "guard": illegal.get("guard")},
            )

    if mover_chars:
        mover_char_env = json.loads(AnimLocoMovementTools.inspect_character_movement(mover_chars[0]))
        record_assert(
            "T2_inspect_mover_character_deep",
            mover_char_env.get("ok") and bool((mover_char_env.get("data") or {}).get("has_mover")),
            {
                "mover_character": mover_chars[0],
                "mover": (mover_char_env.get("data") or {}).get("mover"),
                "anim_class": (mover_char_env.get("data") or {}).get("anim_class"),
            },
        )

    mover_modes_env = json.loads(AnimLocoMovementTools.inspect_mover_modes(None))
    cmp_mov_env = json.loads(AnimLocoMovementTools.compare_cmc_and_mover("", ""))
    record_assert(
        "T2_mover_modes_and_compare_cmc_and_mover",
        mover_modes_env.get("ok")
        and ((mover_modes_env.get("data") or {}).get("native_mode_count", 0) >= 1)
        and cmp_mov_env.get("ok"),
        {
            "native_mode_count": (mover_modes_env.get("data") or {}).get("native_mode_count"),
            "bp_mode_count": (mover_modes_env.get("data") or {}).get("blueprint_mode_count"),
            "cmc_character": (cmp_mov_env.get("data") or {}).get("cmc_character"),
            "mover_character": (cmp_mov_env.get("data") or {}).get("mover_character"),
        },
    )

    # 5. T3a / T3b: Chooser & PoseSearch (when present in project)
    if choosers:
        cht_path = next((c for c in choosers if "PoseSearch" in c or "Mover" in c or "CHT_" in c), choosers[0])
        cht_dump = json.loads(AnimLocoChooserTools.dump_chooser(cht_path, "markdown_truth_table", True, 100))
        record_assert(
            "T3a_dump_chooser",
            cht_dump.get("ok") and (cht_dump.get("data") or {}).get("row_count", 0) > 0,
            {"chooser": cht_path, "row_count": (cht_dump.get("data") or {}).get("row_count")},
        )
    if schemas:
        sch_env = json.loads(AnimLocoPoseSearchTools.dump_schema(schemas[0]))
        record_assert(
            "T3b_dump_schema",
            sch_env.get("ok"),
            {"schema": schemas[0], "channels": len(((sch_env.get("data") or {}).get("channels") or []))},
        )
    if psds:
        db_env = json.loads(AnimLocoPoseSearchTools.dump_database(psds[0]))
        record_assert(
            "T3b_dump_database",
            db_env.get("ok") and (db_env.get("data") or {}).get("num_indexed_poses", 0) > 0,
            {"database": psds[0], "num_indexed_poses": (db_env.get("data") or {}).get("num_indexed_poses")},
        )

    # 6. T4: AnimBlueprint dump, BlueprintDumpTool structured dump, trace_pose_path, inspect_state_machines, inspect_blend_space
    if abps:
        main_abp = next(
            (a for a in abps if any(k in a for k in ("B_Gar_AnimBP", "SandboxCharacter", "ALS_AnimBP", "ABP_GASP", "Mannequin", "AnimBP"))),
            abps[0],
        )
        abp_dump = json.loads(AnimLocoAnimGraphTools.dump_anim_blueprint(main_abp, "AnimGraph*", "summary", 600, 0))
        bdt_dump = json.loads(AnimLocoAnimGraphTools.dump_blueprint_structured(main_abp, "animbp", "", 0, 50000))
        trace_env = json.loads(AnimLocoAnimGraphTools.trace_pose_path(main_abp, "AnimGraph"))
        sm_env = json.loads(AnimLocoAnimGraphTools.inspect_state_machines(main_abp, "*"))
        record_assert(
            "T4_dump_bdt_trace_and_inspect_state_machines",
            abp_dump.get("ok")
            and bdt_dump.get("ok")
            and (bdt_dump.get("data") or {}).get("total_chars", 0) > 100
            and trace_env.get("ok")
            and (trace_env.get("data") or {}).get("visited_pose_nodes", 0) >= 1
            and sm_env.get("ok"),
            {
                "abp": main_abp,
                "bdt_chars": (bdt_dump.get("data") or {}).get("total_chars"),
                "visited_pose_nodes": (trace_env.get("data") or {}).get("visited_pose_nodes"),
                "state_machine_count": (sm_env.get("data") or {}).get("state_machine_count"),
            },
        )

    if blend_spaces:
        bs_env = json.loads(AnimLocoAnimGraphTools.inspect_blend_space(blend_spaces[0]))
        record_assert(
            "T4_inspect_blend_space",
            bs_env.get("ok") and (bs_env.get("data") or {}).get("sample_count", 0) >= 1,
            {
                "blend_space": blend_spaces[0],
                "is_1d": (bs_env.get("data") or {}).get("is_1d"),
                "sample_count": (bs_env.get("data") or {}).get("sample_count"),
            },
        )

    # 7. T5: Layering, Overlays & infer_overlay_weights
    ov_env = json.loads(AnimLocoLayeringTools.list_overlay_states(None))
    record_assert("T5_list_overlay_states", ov_env.get("ok"), ov_env.get("data"))

    ov_seqs = (ov_env.get("data") or {}).get("overlay_pose_sequences") or []
    if skel_path and len(ov_seqs) >= 2:
        inf_env = json.loads(
            AnimLocoLayeringTools.infer_overlay_weights(skel_path, ov_seqs[0], ov_seqs[1], 0.0, 0.0)
        )
        record_assert(
            "T5_infer_overlay_weights",
            inf_env.get("ok") and "inferred" in (inf_env.get("data") or {}),
            {
                "overlay_seq": ov_seqs[0],
                "has_authored_curves": (inf_env.get("data") or {}).get("has_authored_curves"),
                "agreement": (inf_env.get("data") or {}).get("agreement"),
            },
        )

    # 8. T7: audit_project_health one-call 7-layer audit
    health_env = json.loads(AnimLocoVerifyTools.audit_project_health(None))
    record_assert(
        "T7_audit_project_health",
        health_env.get("ok") and bool((health_env.get("data") or {}).get("primary_architecture")),
        health_env.get("data"),
    )

    # 9. Dirty package audit outside /Game/_AnimBuild/
    dirty_outside = [
        str(p)
        for p in unreal.AnimLocoGuardLibrary.get_dirty_packages()
        if not str(p).startswith("/Game/_AnimBuild/")
    ]
    record_assert("zero_dirty_packages_outside_animbuild", len(dirty_outside) == 0, dirty_outside)

    results["assertions"] = assertions
    results["all_passed"] = all(v["passed"] for v in assertions.values())
    results["passed_count"] = sum(1 for v in assertions.values() if v["passed"])
    results["total_count"] = len(assertions)

    print("ANIMLOCO_CROSS_HOST_JSON:" + json.dumps(results, ensure_ascii=False))
    return results


if __name__ == "__main__":
    run_cross_host_checks()
