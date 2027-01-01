"""Assemble Stage 4 Final Clean-Room & All-Frame A/B Parity Verification Report (.json and .md)."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any


REQUIRED_ALL_9 = (
    "Human_GASP",
    "Human_ALS",
    "Human_ALS-GASP",
    "Dog_GASP",
    "Dog_ALS",
    "Dog_ALS-GASP",
    "Fish_GASP",
    "Fish_ALS",
    "Fish_ALS-GASP",
)
REQUIRED_SNAPSHOT_V4_CHARS = (
    "Human_GASP",
    "Human_ALS",
    "Human_ALS-GASP",
)


def load_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"status": "MISSING", "path": str(path)}
    return json.loads(path.read_text(encoding="utf-8"))


def _iso_utc(ts: float | None) -> str:
    if not ts:
        return "-"
    return datetime.fromtimestamp(float(ts), tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _verify_single_build_provenance(
    proj: Path,
    al_dir: Path,
    pie_rep: dict[str, Any],
    *,
    mode: str = "full-closure",
    pie_dir_name: str = "pie_matrix",
    parity_path: Path | None = None,
) -> dict[str, Any]:
    """SPEC.md §7.0/§7.5/§9.4: Reject partial runs (in full-closure) or stale artifacts older than latest /Game/_AnimBuild/**."""
    build_root = proj / "Content" / "_AnimBuild"
    latest_mtime = 0.0
    latest_file = ""
    asset_count = 0
    if build_root.is_dir():
        for p in build_root.rglob("*"):
            if p.is_file() and p.suffix.lower() in (".uasset", ".umap"):
                asset_count += 1
                mt = p.stat().st_mtime
                if mt > latest_mtime:
                    latest_mtime = mt
                    latest_file = str(p.relative_to(proj))

    pie_dir = Path(pie_dir_name) if Path(pie_dir_name).is_absolute() else (al_dir / pie_dir_name)
    cold_path = al_dir / "cold_boot_audit.json"
    if not cold_path.is_file():
        # Inline cold-boot audit inside final_audit_gates23.json
        cold_path = al_dir / "final_audit_gates23.json"

    req_chars = REQUIRED_SNAPSHOT_V4_CHARS if mode == "snapshot-v4" else REQUIRED_ALL_9
    required_files = {
        "matrix_pie_report.json": pie_dir / "matrix_pie_report.json",
        "parity_all_frame_report.json": parity_path or (al_dir / "parity_all_frame_report.json"),
        "final_audit_gates23.json": al_dir / "final_audit_gates23.json",
        "cold_boot_audit": cold_path,
    }
    for ck in req_chars:
        required_files[f"telemetry_{ck}.json"] = pie_dir / f"telemetry_{ck}.json"

    artifact_times: dict[str, dict[str, Any]] = {}
    missing_artifacts: list[str] = []
    stale_artifacts: list[str] = []
    for name, fpath in required_files.items():
        if not fpath.is_file():
            missing_artifacts.append(name)
            artifact_times[name] = {"exists": False, "mtime": None, "iso_utc": "-", "postdates_build": False}
            continue
        mt = fpath.stat().st_mtime
        fresh = (asset_count > 0) and (mt >= latest_mtime)
        if not fresh:
            stale_artifacts.append(name)
        artifact_times[name] = {
            "exists": True,
            "mtime": round(mt, 3),
            "iso_utc": _iso_utc(mt),
            "postdates_build": fresh,
        }

    only_keys = list(pie_rep.get("only_keys") or [])
    only_scenarios = list(pie_rep.get("only_scenarios") or [])
    res_keys = set((pie_rep.get("results") or {}).keys())
    missing_chars = [ck for ck in req_chars if ck not in res_keys]
    not_run_cnt = int(pie_rep.get("not_run_count", 0) or 0) + int(pie_rep.get("unverified_count", 0) or 0)

    partial_ok = True if mode == "snapshot-v4" else (not only_keys and not only_scenarios)
    ok = bool(
        asset_count > 0
        and not missing_artifacts
        and not stale_artifacts
        and partial_ok
        and not missing_chars
        and not_run_cnt == 0
    )
    return {
        "mode": mode,
        "status": "PASS" if ok else "FAIL",
        "ok": ok,
        "animbuild_asset_count": asset_count,
        "latest_build_mtime": round(latest_mtime, 3) if latest_mtime else None,
        "latest_build_iso_utc": _iso_utc(latest_mtime) if latest_mtime else "-",
        "latest_build_file": latest_file,
        "only_keys": only_keys,
        "only_scenarios": only_scenarios,
        "missing_characters": missing_chars,
        "missing_artifacts": missing_artifacts,
        "stale_artifacts": stale_artifacts,
        "artifact_timestamps": artifact_times,
    }


def _collect_checks_map(pie_rep: dict[str, Any], parity_rep: dict[str, Any]) -> dict[tuple[str, str], list[dict[str, Any]]]:
    """Index all check dicts by (source_key, check_name) for deterministic P0-1..P0-27 lookup."""
    by_key: dict[tuple[str, str], list[dict[str, Any]]] = {}

    def _add(src: str, sid: str, chk: dict[str, Any]) -> None:
        cname = str(chk.get("check") or "")
        if not cname:
            return
        entry = {
            "sid": sid,
            "pass": bool(chk.get("pass")),
            "detail": str(chk.get("detail") or ""),
        }
        by_key.setdefault((src, cname), []).append(entry)

    for ckey, sdict in (pie_rep.get("results") or {}).items():
        if not isinstance(sdict, dict):
            continue
        for sid, res in sdict.items():
            for chk in (res.get("checks") or []):
                _add(f"1a:{ckey}", sid, chk)

    for hkey, hrep in (parity_rep.get("human_ab_parity") or {}).items():
        for sid, srep in (hrep.get("scenarios") or {}).items():
            for chk in (srep.get("checks") or []):
                _add(f"1b:{hkey}", sid, chk)
            for chk in ((srep.get("distilled_summary") or {}).get("checks") or []):
                _add(f"1a:{hkey}", sid, chk)

    dog_cross = parity_rep.get("dog_cross_arch_parity") or pie_rep.get("dog_cross_arch_parity") or {}
    if dog_cross:
        for pair_name, pdict in (dog_cross.get("pairs") or {}).items():
            if not isinstance(pdict, dict):
                continue
            for sid, srep in pdict.items():
                for chk in (srep.get("checks") or []):
                    _add("1c:Dog", f"{pair_name}/{sid}", chk)

    s10b_cross = parity_rep.get("s10b_slope_normal_cross_arch") or pie_rep.get("s10b_slope_normal_cross_arch") or {}
    if s10b_cross:
        _add("cross:s10b", "S10b", {"check": "s10b_slope_normal_cross_arch", "pass": s10b_cross.get("status") == "PASS", "detail": str(s10b_cross.get("status", "-"))})

    return by_key


P0_SPEC_ROWS: list[tuple[str, str, list[tuple[str, tuple[str, ...]]]]] = [
    ("P0-1", "GASP S08* Vault Speed/Lift & S09b/S03b", [
        ("1b:Human_GASP", ("p0_1_s08_vault_speed_and_lift", "gate_p0_g3_multi_limb_aabb_clipping", "ab_s09b_climb_duration_and_rate_parity", "gate_p0_g1_backward_walk_ab_parity")),
        ("1a:Human_GASP", ("p0_s08_no_velocity_teleport", "s08_hurdle_montage_selected")),
    ]),
    ("P0-2", "ALS Vault/Mantle Lift, Walk Foot Progress & Jitter", [
        ("1b:Human_ALS", ("p0_2_als_traversal_z_and_rate", "p0_2_als_foot_world_rmse_le_5cm", "gate_p0_g2_als_leg_jerk_and_height", "gate_p0_g4_post_traversal_restore_timing", "als_upper_body_hand_motion_ab_parity")),
        ("1a:Human_ALS", ("p0_2_als_foot_progression", "p0_2_als_no_moving_turnip")),
    ]),
    ("P0-3", "ALS-GASP S08* Vault Speed/Lift & Clipping", [
        ("1b:Human_ALS-GASP", ("p0_3_s08_vault_speed_and_lift", "gate_p0_g3_multi_limb_aabb_clipping", "ab_s09b_climb_duration_and_rate_parity", "gate_p0_g1_backward_walk_ab_parity")),
        ("1a:Human_ALS-GASP", ("p0_s08_no_velocity_teleport", "s08_hurdle_montage_selected")),
    ]),
    ("P0-4", "S08* & ALS Vault/Climb Camera & Root Stability", [
        ("1b:Human_GASP", ("p0_4_s08_camera_and_root_stability",)),
        ("1b:Human_ALS", ("p0_4_s08_camera_and_root_stability", "p0_4_als_s09_camera_and_root_stability")),
        ("1b:Human_ALS-GASP", ("p0_4_s08_camera_and_root_stability",)),
    ]),
    ("P0-5", "Gate P0-G5 Multi-Angle 4-View Visual Sheets (S01..S12)", [
        ("1b:Human_GASP", ("gate_p0_g5_multiview_ab_visual_sheets",)),
        ("1b:Human_ALS", ("gate_p0_g5_multiview_ab_visual_sheets",)),
        ("1b:Human_ALS-GASP", ("gate_p0_g5_multiview_ab_visual_sheets",)),
    ]),
    ("P0-6", "Gate P0-G6 GASP/Hybrid Slide Entry Transition", [
        ("1b:Human_GASP", ("gate_p0_g6_slide_entry_transition", "gate_p0_g6_s10b_uphill_slide_entry_parity")),
        ("1b:Human_ALS-GASP", ("gate_p0_g6_slide_entry_transition", "gate_p0_g6_s10b_uphill_slide_entry_parity")),
    ]),
    ("P0-7", "Gate P0-G7 ALS 15/30deg Uphill Coronal Leg Splay", [
        ("1b:Human_ALS", ("gate_p0_g7_als_s06_uphill_leg_splay",)),
    ]),
    ("P0-8", "GASP/Hybrid Grounded Slide Contact (No Hover)", [
        ("1a:Human_GASP", ("p0_8_slide_ground_contact_no_float",)),
        ("1b:Human_GASP", ("p0_8_ab_slide_ground_contact_le_6cm",)),
        ("1a:Human_ALS-GASP", ("p0_8_slide_ground_contact_no_float",)),
        ("1b:Human_ALS-GASP", ("p0_8_ab_slide_ground_contact_le_6cm",)),
    ]),
    ("P0-9", "GASP/Hybrid S03c Walk/Run Camera-Turn Orientation", [
        ("1a:Human_GASP", ("p0_9_walk_cam_turn_fast_and_slow",)),
        ("1b:Human_GASP", ("p0_9_walk_cam_turn_ab_yaw_parity",)),
        ("1a:Human_ALS-GASP", ("p0_9_walk_cam_turn_fast_and_slow",)),
        ("1b:Human_ALS-GASP", ("p0_9_walk_cam_turn_ab_yaw_parity",)),
    ]),
    ("P0-10", "GASP/Hybrid Multi-Variant S08* Vault Diversity (>=2)", [
        ("1b:Human_GASP", ("s08_multi_variant_diversity_ge_2",)),
        ("1b:Human_ALS-GASP", ("s08_multi_variant_diversity_ge_2",)),
    ]),
    ("P0-11", "GASP/Hybrid Post-Vault Immediate Walk Resume", [
        ("1a:Human_GASP", ("p0_11_immediate_post_vault_walk",)),
        ("1b:Human_GASP", ("p0_11_ab_post_vault_resume_le_0_15s",)),
        ("1a:Human_ALS-GASP", ("p0_11_immediate_post_vault_walk",)),
        ("1b:Human_ALS-GASP", ("p0_11_ab_post_vault_resume_le_0_15s",)),
    ]),
    ("P0-12", "GASP/Hybrid Crouch-Vault & Walk-Vault Grounded Exit", [
        ("1a:Human_GASP", ("p0_12_crouch_vault_zero_float",)),
        ("1a:Human_ALS-GASP", ("p0_12_crouch_vault_zero_float",)),
    ]),
    ("P0-13", "ALS W+Space Post-Vault Leg Locomotion Recovery", [
        ("1a:Human_ALS", ("p0_13_als_post_vault_leg_recovery",)),
        ("1b:Human_ALS", ("p0_13_als_post_vault_leg_recovery_ab",)),
    ]),
    ("P0-14", "ALS Sprint-Gated Decel Slide & Floor-Z Guard (All 3)", [
        ("1a:Human_ALS", ("p0_14_als_sprint_gate_and_natural_decel", "gate_p0_g14_slide_floor_z_no_clip")),
        ("1a:Human_GASP", ("gate_p0_g14_slide_floor_z_no_clip",)),
        ("1a:Human_ALS-GASP", ("gate_p0_g14_slide_floor_z_no_clip",)),
    ]),
    ("P0-15", "All 3 Human SpaceBar Slide Cancel -> Stand/Move (Overrides P0-15 via P0-30)", [
        ("1a:Human_GASP", ("gate_p0_g15_slide_cancel_jump", "gate_p0_g30_slide_cancel_to_stand")),
        ("1b:Human_GASP", ("gate_p0_g15_ab_slide_cancel_parity", "gate_p0_g30_ab_slide_cancel_to_stand")),
        ("1a:Human_ALS", ("gate_p0_g15_slide_cancel_jump", "gate_p0_g30_slide_cancel_to_stand")),
        ("1b:Human_ALS", ("gate_p0_g15_ab_slide_cancel_parity", "gate_p0_g30_ab_slide_cancel_to_stand")),
        ("1a:Human_ALS-GASP", ("gate_p0_g15_slide_cancel_jump", "gate_p0_g30_slide_cancel_to_stand")),
        ("1b:Human_ALS-GASP", ("gate_p0_g15_ab_slide_cancel_parity", "gate_p0_g30_ab_slide_cancel_to_stand")),
    ]),
    ("P0-16", "GASP/Hybrid S07c Multi-Jump Zero Air-Walk Float", [
        ("1a:Human_GASP", ("gate_p0_g16_multi_jump_no_air_walk_float",)),
        ("1b:Human_GASP", ("gate_p0_g16_ab_multi_jump_parity",)),
        ("1a:Human_ALS-GASP", ("gate_p0_g16_multi_jump_no_air_walk_float",)),
        ("1b:Human_ALS-GASP", ("gate_p0_g16_ab_multi_jump_parity",)),
    ]),
    ("P0-17", "ALS S02 TurnInPlace Symmetric FootLock Release", [
        ("1a:Human_ALS", ("gate_p0_g17_als_turnip_footlock_symmetry_standalone",)),
        ("1b:Human_ALS", ("gate_p0_g17_als_turnip_footlock_symmetry",)),
    ]),
    ("P0-18", "ALS S09b 2m Mantle XY-Z Curve Parity", [
        ("1b:Human_ALS", ("gate_p0_g18_als_mantle_zero_early_z_float",)),
    ]),
    ("P0-19", "ALS S10/S10b/S10c Smooth Slide Entry Transition", [
        ("1a:Human_ALS", ("gate_p0_g19_als_slide_entry_smoothness",)),
    ]),
    ("P0-20", "GASP/Hybrid S10/S10b Mover-Matched Slide Entry", [
        ("1b:Human_GASP", ("gate_p0_g20_slide_entry_smoothness_ab",)),
        ("1b:Human_ALS-GASP", ("gate_p0_g20_slide_entry_smoothness_ab",)),
    ]),
    ("P0-21", "ALS-GASP Zero Idle-Freeze Across All Scenarios", [
        ("1a:Human_ALS-GASP", ("gate_p0_g21_alsgasp_no_idle_freeze",)),
    ]),
    ("P0-22", "ALS & ALS-GASP S12 Ragdoll->GetUp Smoothness", [
        ("1a:Human_ALS", ("gate_p0_g22_ragdoll_getup_smoothness_standalone",)),
        ("1b:Human_ALS", ("gate_p0_g22_ragdoll_getup_smoothness",)),
        ("1a:Human_ALS-GASP", ("gate_p0_g22_ragdoll_getup_smoothness_standalone",)),
        ("1b:Human_ALS-GASP", ("gate_p0_g22_ragdoll_getup_smoothness",)),
    ]),
    ("P0-23", "GASP/Hybrid Frame-0 Moving Jump Entry (Zero Air Walk)", [
        ("1a:Human_GASP", ("gate_p0_g23_moving_jump_no_air_walk",)),
        ("1a:Human_ALS-GASP", ("gate_p0_g23_moving_jump_no_air_walk",)),
    ]),
    ("P0-24", "ALS Pitch-Only Slope Slide & 15/30deg Cross-Arch", [
        ("1a:Human_ALS", ("gate_p0_g24_als_slide_pose_and_slope_pitch_standalone",)),
        ("1b:Human_ALS", ("gate_p0_g24_als_slide_pose_and_slope_pitch",)),
        ("cross:s10b", ("s10b_slope_normal_cross_arch",)),
    ]),
    ("P0-25", "GASP/Hybrid S09a/S09b Wall-Climb Ledge Hand Contact", [
        ("1a:Human_GASP", ("gate_p0_g25_climb_hand_ledge_contact_standalone",)),
        ("1b:Human_GASP", ("gate_p0_g25_climb_hand_ledge_contact",)),
        ("1a:Human_ALS-GASP", ("gate_p0_g25_climb_hand_ledge_contact_standalone",)),
        ("1b:Human_ALS-GASP", ("gate_p0_g25_climb_hand_ledge_contact",)),
    ]),
    ("P0-26", "GASP/Hybrid S05b Bidirectional Stand<->Crouch Smoothness", [
        ("1a:Human_GASP", ("gate_p0_g26_stand_crouch_transition_standalone", "s05b_bidirectional_crouch_reached")),
        ("1b:Human_GASP", ("gate_p0_g26_bidirectional_stand_crouch",)),
        ("1a:Human_ALS-GASP", ("gate_p0_g26_stand_crouch_transition_standalone", "s05b_bidirectional_crouch_reached")),
        ("1b:Human_ALS-GASP", ("gate_p0_g26_bidirectional_stand_crouch",)),
    ]),
    ("P0-27", "ALS All 0..12 & Hybrid 0..8 Overlay IK/Twist/Jitter/Props", [
        ("1a:Human_ALS", ("s11_all_13_overlays_cycled", "left_hand_grip_ik_le_1_5cm", "s11_crouch_aim_posture_ok", "s11_held_prop_attached")),
        ("1b:Human_ALS", ("gate_p0_g27_als_overlay_ik_and_pose", "ab_s11_prop_mesh_match", "ab_s11_prop_socket_match", "ab_s11_prop_transform_parity", "ab_s11_crouch_aim_posture_parity")),
        ("1a:Human_ALS-GASP", ("s11_all_9_overlays_cycled", "left_hand_grip_ik_le_1_5cm", "s11_crouch_aim_posture_ok", "s11_held_prop_attached")),
        ("1b:Human_ALS-GASP", ("ab_s11_prop_mesh_match", "ab_s11_prop_socket_match", "ab_s11_prop_transform_parity", "ab_s11_crouch_aim_posture_parity")),
    ]),
    ("P0-28", "Human_GASP S03d Mouse Sway Leg Stability & Bounds", [
        ("1a:Human_GASP", ("gate_p0_g28_g31_mouse_sway_stability_standalone",)),
        ("1b:Human_GASP", ("gate_p0_g28_g31_mouse_sway_stability",)),
    ]),
    ("P0-29", "Human_ALS Smooth Slide -> Stand/Move Exit", [
        ("1a:Human_ALS", ("gate_p0_g29_als_slide_exit_smoothness",)),
    ]),
    ("P0-30", "All 3 Humans SpaceBar Slide-Cancel -> Stand/Move (No Jump)", [
        ("1a:Human_GASP", ("gate_p0_g30_slide_cancel_to_stand",)),
        ("1b:Human_GASP", ("gate_p0_g30_ab_slide_cancel_to_stand",)),
        ("1a:Human_ALS", ("gate_p0_g30_slide_cancel_to_stand",)),
        ("1b:Human_ALS", ("gate_p0_g30_ab_slide_cancel_to_stand",)),
        ("1a:Human_ALS-GASP", ("gate_p0_g30_slide_cancel_to_stand",)),
        ("1b:Human_ALS-GASP", ("gate_p0_g30_ab_slide_cancel_to_stand",)),
    ]),
    ("P0-31", "GASP & Hybrid S03d Small/Large Mouse Sway Parity", [
        ("1a:Human_GASP", ("gate_p0_g28_g31_mouse_sway_stability_standalone",)),
        ("1b:Human_GASP", ("gate_p0_g28_g31_mouse_sway_stability",)),
        ("1a:Human_ALS-GASP", ("gate_p0_g28_g31_mouse_sway_stability_standalone",)),
        ("1b:Human_ALS-GASP", ("gate_p0_g28_g31_mouse_sway_stability",)),
    ]),
]

SNAPSHOT_V4_SPEC_ROWS: list[tuple[str, str, list[tuple[str, tuple[str, ...]]]]] = [
    ("P0-28", "Human_GASP S03d Mouse Sway Leg Stability", [
        ("1a:Human_GASP", ("gate_p0_g28_g31_mouse_sway_stability_standalone",)),
        ("1b:Human_GASP", ("gate_p0_g28_g31_mouse_sway_stability",)),
    ]),
    ("P0-29", "Human_ALS Smooth Slide -> Stand/Move Exit", [
        ("1a:Human_ALS", ("gate_p0_g29_als_slide_exit_smoothness",)),
    ]),
    ("P0-30", "All 3 Humans SpaceBar Slide-Cancel -> Stand/Move (Overrides P0-15, No Jump)", [
        ("1a:Human_GASP", ("gate_p0_g15_slide_cancel_jump", "gate_p0_g30_slide_cancel_to_stand")),
        ("1b:Human_GASP", ("gate_p0_g15_ab_slide_cancel_parity", "gate_p0_g30_ab_slide_cancel_to_stand")),
        ("1a:Human_ALS", ("gate_p0_g15_slide_cancel_jump", "gate_p0_g30_slide_cancel_to_stand")),
        ("1b:Human_ALS", ("gate_p0_g15_ab_slide_cancel_parity", "gate_p0_g30_ab_slide_cancel_to_stand")),
        ("1a:Human_ALS-GASP", ("gate_p0_g15_slide_cancel_jump", "gate_p0_g30_slide_cancel_to_stand")),
        ("1b:Human_ALS-GASP", ("gate_p0_g15_ab_slide_cancel_parity", "gate_p0_g30_ab_slide_cancel_to_stand")),
    ]),
    ("P0-31", "Human_GASP & Hybrid S03d Small/Large Mouse Sway Parity", [
        ("1a:Human_GASP", ("gate_p0_g28_g31_mouse_sway_stability_standalone",)),
        ("1b:Human_GASP", ("gate_p0_g28_g31_mouse_sway_stability",)),
        ("1a:Human_ALS-GASP", ("gate_p0_g28_g31_mouse_sway_stability_standalone",)),
        ("1b:Human_ALS-GASP", ("gate_p0_g28_g31_mouse_sway_stability",)),
    ]),
    ("ALS-ZERO-REG-S02", "ALS Zero-Regression: S02 TurnInPlace & FootLock", [
        ("1a:Human_ALS", ("turn_yaw_span_gt_60", "turn_end_yaw_le_5deg", "gate_p0_g17_als_turnip_footlock_symmetry_standalone")),
        ("1b:Human_ALS", ("gate_p0_g17_als_turnip_footlock_symmetry",)),
    ]),
    ("ALS-ZERO-REG-S03", "ALS Zero-Regression: S03 8-Dir Walk/Run & Leg Smoothness", [
        ("1a:Human_ALS", ("all_walk_and_8dir_run_heading_le_8deg", "stance_skate_le_4cm_s", "p0_2_als_foot_progression")),
        ("1b:Human_ALS", ("p0_2_als_foot_world_rmse_le_5cm", "gate_p0_g2_als_leg_jerk_and_height")),
    ]),
    ("ALS-ZERO-REG-S08-S09b", "ALS Zero-Regression: S08/S09b Vault & 2m Mantle", [
        ("1a:Human_ALS", ("p0_13_als_post_vault_leg_recovery",)),
        ("1b:Human_ALS", ("p0_2_als_traversal_z_and_rate", "gate_p0_g18_als_mantle_zero_early_z_float")),
    ]),
    ("ALS-ZERO-REG-S10b", "ALS Zero-Regression: S10b Slope Slide & Pitch Pose", [
        ("1a:Human_ALS", ("slope_slide_uphill_and_downhill_shrink", "gate_p0_g14_slide_floor_z_no_clip")),
        ("1b:Human_ALS", ("gate_p0_g24_als_slide_pose_and_slope_pitch",)),
    ]),
    ("ALS-ZERO-REG-S11", "ALS Zero-Regression: S11 Overlays 0..12, HandIK & Crouch Posture", [
        ("1a:Human_ALS", ("s11_all_13_overlays_cycled", "left_hand_grip_ik_le_1_5cm", "s11_crouch_aim_posture_ok", "s11_held_prop_attached")),
        ("1b:Human_ALS", ("gate_p0_g27_als_overlay_ik_and_pose", "ab_s11_crouch_aim_posture_parity")),
    ]),
    ("ALS-ZERO-REG-S12", "ALS Zero-Regression: S12 Ragdoll -> GetUp Smoothness", [
        ("1a:Human_ALS", ("ragdoll_triggered_settled_and_tracked", "gate_p0_g22_ragdoll_getup_smoothness_standalone")),
        ("1b:Human_ALS", ("gate_p0_g22_ragdoll_getup_smoothness",)),
    ]),
]


def _build_p0_checklist(
    pie_rep: dict[str, Any],
    parity_rep: dict[str, Any],
    *,
    spec_rows: list[tuple[str, str, list[tuple[str, tuple[str, ...]]]]] = P0_SPEC_ROWS,
    cov_chars: tuple[str, ...] = REQUIRED_ALL_9,
) -> dict[str, Any]:
    by_key = _collect_checks_map(pie_rep, parity_rep)
    rows: list[dict[str, Any]] = []
    pass_rows = 0
    for p0_id, desc, specs in spec_rows:
        total_cnt = 0
        pass_cnt = 0
        missing_srcs: list[str] = []
        fail_details: list[str] = []
        pass_samples: list[str] = []
        for src, cnames in specs:
            for cn in cnames:
                hits = by_key.get((src, cn)) or []
                if not hits:
                    missing_srcs.append(f"{src}/{cn}")
                    continue
                for h in hits:
                    total_cnt += 1
                    if h["pass"]:
                        pass_cnt += 1
                        if len(pass_samples) < 2:
                            pass_samples.append(f"{src} {h['sid']}: {h['detail'][:65]}")
                    else:
                        fail_details.append(f"{src} {h['sid']} {cn}: {h['detail'][:80]}")
        ok = (total_cnt > 0) and (pass_cnt == total_cnt) and (not missing_srcs)
        if ok:
            pass_rows += 1
        rows.append({
            "id": p0_id,
            "description": desc,
            "status": "PASS" if ok else "FAIL",
            "passed": pass_cnt,
            "total": total_cnt,
            "missing": missing_srcs,
            "failures": fail_details[:4],
            "sample": pass_samples[0] if pass_samples else "",
        })

    # Also summarize character coverage across required scope
    char_summary: dict[str, dict[str, Any]] = {}
    res_map = pie_rep.get("results") or {}
    for ck in cov_chars:
        sdict = res_map.get(ck)
        if not isinstance(sdict, dict) or not sdict:
            char_summary[ck] = {"status": "NOT_RUN", "pass": 0, "total": 0}
            continue
        tot = len(sdict)
        p_n = sum(1 for r in sdict.values() if r.get("status") == "PASS")
        char_summary[ck] = {"status": "PASS" if p_n == tot else "FAIL", "pass": p_n, "total": tot}

    return {
        "status": "PASS" if pass_rows == len(rows) else "FAIL",
        "pass_count": pass_rows,
        "total_count": len(rows),
        "rows": rows,
        "character_coverage_9": char_summary,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--project-dir", default=r"D:\AnmationBP\AnimDistillCleanHub")
    ap.add_argument("--doctor-rc", type=int, default=-1)
    ap.add_argument("--doctor-summary", default="")
    ap.add_argument("--mode", choices=("full-closure", "snapshot-v4"), default="full-closure")
    ap.add_argument("--pie-dir", default="pie_matrix", help="PIE output dir relative to Saved/AnimLoco (or absolute)")
    ap.add_argument("--parity-json", default="", help="Optional path to parity_all_frame_report.json")
    ap.add_argument("--allow-no-ab-parity", action="store_true", help="Allow report generation without paired Human Round A vs B file")
    args = ap.parse_args()

    proj = Path(args.project_dir)
    al_dir = proj / "Saved" / "AnimLoco"
    pie_dir_path = Path(args.pie_dir) if Path(args.pie_dir).is_absolute() else (al_dir / args.pie_dir)
    if args.parity_json:
        parity_path = Path(args.parity_json)
    elif (pie_dir_path / "parity_all_frame_report.json").is_file() and args.pie_dir != "pie_matrix":
        parity_path = pie_dir_path / "parity_all_frame_report.json"
    else:
        parity_path = al_dir / "parity_all_frame_report.json"
    purity_pre = load_json(al_dir / "clean_room_purity_pre.json")
    pie_rep = load_json(pie_dir_path / "matrix_pie_report.json")
    parity_rep = load_json(parity_path)
    audit23 = load_json(al_dir / "final_audit_gates23.json")
    cold_boot = load_json(al_dir / "cold_boot_audit.json")
    if cold_boot.get("status") == "MISSING" and isinstance(audit23.get("cold_boot_log_audit"), dict):
        cold_boot = audit23["cold_boot_log_audit"]
    intake_info = load_json(al_dir / "raw_import_report.json")

    is_sv4 = args.mode == "snapshot-v4"
    spec_rows = SNAPSHOT_V4_SPEC_ROWS if is_sv4 else P0_SPEC_ROWS
    cov_chars = REQUIRED_SNAPSHOT_V4_CHARS if is_sv4 else REQUIRED_ALL_9
    provenance = _verify_single_build_provenance(
        proj, al_dir, pie_rep, mode=args.mode, pie_dir_name=args.pie_dir, parity_path=parity_path
    )
    p0_checklist = _build_p0_checklist(pie_rep, parity_rep, spec_rows=spec_rows, cov_chars=cov_chars)

    pre_ok = (purity_pre.get("data", purity_pre).get("status") == "PASS")
    pie_ok = (
        bool(pie_rep.get("ok"))
        and pie_rep.get("fail_count", 1) == 0
        and pie_rep.get("unverified_count", 0) == 0
        and pie_rep.get("not_run_count", 0) == 0
        and (pie_rep.get("log_audit") or {}).get("total_errors", 0) == 0
    )

    human_ab = parity_rep.get("human_ab_parity") or {}
    required_humans = ("Human_GASP", "Human_ALS", "Human_ALS-GASP")
    has_all_humans = all(k in human_ab and human_ab[k].get("status") == "PASS" for k in required_humans)
    dog_cross = parity_rep.get("dog_cross_arch_parity") or pie_rep.get("dog_cross_arch_parity") or {}
    dog_cross_ok = True if is_sv4 else (dog_cross.get("status") == "PASS")
    s10b_cross = parity_rep.get("s10b_slope_normal_cross_arch") or pie_rep.get("s10b_slope_normal_cross_arch") or {}
    s10b_cross_ok = (not s10b_cross) or (s10b_cross.get("status") == "PASS")
    if args.allow_no_ab_parity:
        parity_ok = (parity_rep.get("status") in ("PASS", "MISSING")) and dog_cross_ok and s10b_cross_ok
    else:
        parity_ok = (parity_rep.get("status") == "PASS") and has_all_humans and dog_cross_ok and s10b_cross_ok

    fh = audit23.get("forbidden_hotkeys") or {}
    zc = audit23.get("zero_crutches") or {}
    cs = audit23.get("compile_sweep") or {}
    fw = audit23.get("dependency_firewall") or {}
    g23_ok = (
        audit23.get("status") == "PASS"
        and fh.get("violation_count", 1) == 0
        and zc.get("animbuild_graph_nodes", 1) == 0
        and zc.get("anim_build_layering_nodes", 1) == 0
        and zc.get("violation_count", 1) == 0
        and cs.get("error_count", 1) == 0
        and fw.get("status") == "PASS"
    )
    cb_cnt = cold_boot.get("counts") or cold_boot
    cb_ok = (
        cold_boot.get("status") == "PASS"
        and cb_cnt.get("load_errors", 1) == 0
        and cb_cnt.get("blueprint_failed_to_compile", 1) == 0
        and cb_cnt.get("log_blueprint_error", 1) == 0
    )
    doc_ok = True if (is_sv4 and args.doctor_rc == -1) else (args.doctor_rc == 0)
    prov_ok = bool(provenance.get("ok"))
    p0_ok = (p0_checklist.get("status") == "PASS")

    overall_pass = all([pre_ok, pie_ok, parity_ok, g23_ok, cb_ok, doc_ok, prov_ok, p0_ok])
    checklist_key = "snapshot_v4_checklist" if is_sv4 else "p0_1_to_p0_31_checklist"
    final = {
        "report_mode": args.mode,
        "overall_status": "PASS" if overall_pass else "FAIL",
        "project": str(proj / "AnimDistillCleanHub.uproject"),
        "mcp_port": 8017,
        "startup_map": "/Game/_AnimBuild/Hub/L_CleanDistillHub",
        "single_build_provenance": provenance,
        checklist_key: p0_checklist,
        "gates": {
            "gate0_clean_room_purity_pre": purity_pre.get("data", purity_pre),
            "gate1_live_pie_9combo_s01_s12": {
                "status": "PASS" if pie_ok else "FAIL",
                "pass_count": pie_rep.get("pass_count", 0),
                "fail_count": pie_rep.get("fail_count", 0),
                "unverified_count": pie_rep.get("unverified_count", 0),
                "not_run_count": pie_rep.get("not_run_count", 0),
                "log_audit": pie_rep.get("log_audit"),
                "results": pie_rep.get("results", {}),
            },
            "gate1b_all_frame_ab_parity": {
                "status": "PASS" if parity_ok else "FAIL",
                "human_ab_parity": human_ab,
                "dog_cross_arch_parity": dog_cross,
                "s10b_slope_normal_cross_arch": s10b_cross,
                "ab_multiview_sheets": parity_rep.get("ab_multiview_sheets") or {},
            },
            "gate2_native_purity_and_firewall": {
                "clean_room_purity_post": audit23.get("clean_room_purity"),
                "zero_crutches": zc,
                "forbidden_hotkeys": fh,
                "dependency_firewall": fw,
                "abp_evidence": audit23.get("abp_evidence"),
            },
            "gate3_project_wide_compile_sweep": cs,
            "gate4_cold_boot_log_audit": cold_boot,
            "studio_doctor": {"returncode": args.doctor_rc, "summary": args.doctor_summary},
        },
        "raw_import_summary": intake_info,
    }

    out_stem = "snapshot_v4_verification_report" if is_sv4 else "final_clean_hub_verification_report"
    out_json = al_dir / f"{out_stem}.json"
    out_md = al_dir / f"{out_stem}.md"
    out_json.write_text(json.dumps(final, indent=2, ensure_ascii=False), encoding="utf-8")

    pp_data = purity_pre.get("data", purity_pre)
    pie_log_errs = (pie_rep.get("log_audit") or {}).get("total_errors", -1)
    hdr_title = (
        "# Snapshot v4 Focused & ALS Zero-Regression Verification Report (`AnimDistillCleanHub`)"
        if is_sv4
        else "# Stage 4 Final Clean-Room & All-Frame Parity Verification Report (`AnimDistillCleanHub`)"
    )
    chk_title = (
        "## 1b. Snapshot v4 (`P0-28..31`, Updated `P0-15`/`P0-30`) & `ALS` Zero-Regression Checklist"
        if is_sv4
        else "## 1b. Single-Build `P0-1..P0-31` Zero-Regression Checklist"
    )
    p0_label = "Snapshot v4 + ALS Zero-Reg" if is_sv4 else "`P0-1..P0-31` Zero-Regression Iron Law"
    cov_title = "### Snapshot v4 Human Coverage (Same Build)" if is_sv4 else "### 9-Character Coverage (Same Build)"

    lines = [
        hdr_title,
        "",
        f"- **Report Mode**: `{args.mode}`",
        f"- **Overall Status**: **`{final['overall_status']}`**",
        f"- **Project**: `{final['project']}`",
        f"- **MCP Port**: `8017`",
        f"- **Default Startup Map**: `/Game/_AnimBuild/Hub/L_CleanDistillHub`",
        "",
        "## 1. Hard Gates & Single-Build Provenance Summary",
        "| Gate | Status | Key Metrics |",
        "| --- | --- | --- |",
        f"| **Single-Build Provenance ({'3 Humans' if is_sv4 else '9 Chars'}, Post-Build)** | `{'PASS' if prov_ok else 'FAIL'}` | build=`{provenance['latest_build_iso_utc']}` (`{provenance['animbuild_asset_count']}` assets), `only_keys={provenance['only_keys']}`, `only_scenarios={provenance['only_scenarios']}`, `missing_chars={provenance['missing_characters']}`, `stale={provenance['stale_artifacts']}` |",
        f"| **{p0_label}** | `{'PASS' if p0_ok else 'FAIL'}` | `{p0_checklist['pass_count']}/{p0_checklist['total_count']}` P0 gates PASS |",
        f"| **T0 Clean-Room Pre-Purity** | `{'PASS' if pre_ok else 'FAIL'}` | `raw_count={pp_data.get('allowed_asset_count', pp_data.get('scanned_count', pp_data.get('raw_asset_count', '-')))}`, forbidden=`{pp_data.get('forbidden_total', pp_data.get('violation_count', 0))}`, outside_BPs=`{pp_data.get('outside_animbuild_blueprint_count', 0)}` |",
        f"| **Gate 1: {'Human S01-S12' if is_sv4 else '9-Combo S01-S12'} >=30Hz PIE** | `{'PASS' if pie_ok else 'FAIL'}` | `{pie_rep.get('pass_count', 0)}` PASS, `{pie_rep.get('fail_count', 0)}` FAIL, `{pie_rep.get('unverified_count', 0)} UNVERIFIED`, `{pie_rep.get('not_run_count', 0)} NOT_RUN`, `log_errors={pie_log_errs}` |",
        f"| **Gate 1b: All-Frame A/B Parity** | `{'PASS' if parity_ok else 'FAIL'}` | human_chars=`{sorted(human_ab.keys())}`, dog_cross_arch=`{dog_cross.get('status', '-')}` (`{dog_cross.get('pass_count', 0)}` PASS / `{dog_cross.get('fail_count', 0)}` FAIL), s10b_cross=`{s10b_cross.get('status', '-')}` |",
        f"| **Gate 2: Native Purity & Firewall** | `{'PASS' if g23_ok else 'FAIL'}` | checked_BPs=`{zc.get('checked_blueprints', 0)}`, `AnimBuild*={zc.get('animbuild_graph_nodes', -1)}`, `AnimBuildLayering={zc.get('anim_build_layering_nodes', -1)}`, hotkeys=`{fh.get('violation_count', -1)}`, firewall=`{fw.get('status', '-')}` |",
        f"| **Gate 3: 100% AssetRegistry Compile Sweep** | `{'PASS' if cs.get('error_count', 1) == 0 else 'FAIL'}` | compiled=`{cs.get('compiled_count', 0)}`, `error_blueprints={cs.get('error_count', -1)}` |",
        f"| **Gate 4: Cold-Boot Log Audit** | `{'PASS' if cb_ok else 'FAIL'}` | `LoadErrors={cb_cnt.get('load_errors', -1)}`, `Blueprint failed to compile={cb_cnt.get('blueprint_failed_to_compile', -1)}`, `LogBlueprint: Error={cb_cnt.get('log_blueprint_error', -1)}` |",
        f"| **`studio-doctor` (`doctor.sh`)** | `{'PASS' if doc_ok else 'FAIL'}` | exit=`{args.doctor_rc}` `{args.doctor_summary}` |",
        "",
        chk_title,
        "| ID | Defect / Gate | Status | Checks | Evidence / Failures |",
        "| --- | --- | --- | --- | --- |",
    ]
    for r in p0_checklist["rows"]:
        ev_str = "; ".join(r["failures"]) if r["failures"] else (f"MISSING={r['missing']}" if r["missing"] else r["sample"])
        lines.append(f"| **{r['id']}** | {r['description']} | `{r['status']}` | `{r['passed']}/{r['total']}` | {ev_str} |")

    lines.extend([
        "",
        cov_title,
        "| Character | Status | Gate 1a Scenarios |",
        "| --- | --- | --- |",
    ])
    for ck in cov_chars:
        cs_row = p0_checklist["character_coverage_9"][ck]
        lines.append(f"| `{ck}` | `{cs_row['status']}` | `{cs_row['pass']}/{cs_row['total']}` |")

    lines.extend([
        "",
        "## 2. Paired All-Frame Human A/B Parity (Round A Reference vs Round B Distilled)",
    ])

    if human_ab:
        for hkey in required_humans:
            hrep = human_ab.get(hkey)
            if not hrep:
                lines.append(f"### `{hkey}` — `NOT_RUN`")
                continue
            lines.append(f"### `{hkey}` — **{hrep.get('status')}** (`{hrep.get('pass_count', 0)}` PASS, `{hrep.get('fail_count', 0)}` FAIL)")
            lines.append("| Scenario | Status | N | CtrlPitch RMSE | CamRot RMSE | KeyBone Pos RMSE (P99) | KeyBone Rot RMSE | CapZ Max | Anim Mismatch |")
            lines.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
            for sid, srep in (hrep.get("scenarios") or {}).items():
                pm = srep.get("paired_metrics") or {}
                lines.append(
                    f"| `{sid}` | **{srep.get('status')}** | {pm.get('n_frames', 0)} | "
                    f"{pm.get('e_ctrl_pitch_rmse_deg', '-')}° | {pm.get('e_cam_rot_rmse_deg', '-')}° | "
                    f"{pm.get('key_bones_pos_comp_rmse_cm', '-')} ({pm.get('key_bones_pos_comp_p99_cm', '-')}) cm | "
                    f"{pm.get('key_bones_rot_comp_rmse_deg', '-')}° | {pm.get('e_cap_z_max_cm', '-')} cm | "
                    f"{pm.get('anim_state_mismatch_rate', '-')} |"
                )
            lines.append("")
        mv_all = parity_rep.get("ab_multiview_sheets") or {k: v.get("ab_multiview_sheets", {}) for k, v in human_ab.items() if v.get("ab_multiview_sheets")}
        if mv_all:
            lines.append("### Synchronized 4-View Visual A/B Sheets (`Gate P0-G5`: Front / Side-Ortho / Back / Top-45-Iso)")
            for hkey in required_humans:
                sheets_by_sid = mv_all.get(hkey) or {}
                for sid_mv, inst_map in sorted(sheets_by_sid.items()):
                    for inst_n, spath in sorted(inst_map.items()):
                        lines.append(f"- `{hkey} / {sid_mv} / {inst_n}`: `{spath}`")
            lines.append("")
    else:
        lines.append("_No paired Human Round A vs Round B report found._")
        lines.append("")

    lines.append("## 3. 9-Combination x S01-S12 >= 30 Hz Live PIE Telemetry")
    for ckey, sdict in (pie_rep.get("results") or {}).items():
        lines.append(f"### `{ckey}`")
        lines.append("| Scenario | Status | Hz | MaxSpd 2D/3D | ActiveDBs | Checks |")
        lines.append("| --- | --- | --- | --- | --- | --- |")
        for sname, res in sdict.items():
            chk = "; ".join(f"{'PASS' if c['pass'] else 'FAIL'} `{c['check']}` ({c['detail']})" for c in res.get("checks", []))
            lines.append(f"| `{sname}` | **{res['status']}** | {res['hz']} | {res['max_spd2']}/{res['max_spd3']} | {res.get('dbs', [])} | {chk} |")
        lines.append("")

    lines.extend([
        "## 4. Native Architecture Graph Evidence",
        "| AnimBlueprint | Parent Class | MotionMatching | StateMachine | LayeredBoneBlend | IK | AnimBuildNodes | Nodes |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ])
    for pkg, ev in sorted((audit23.get("abp_evidence") or {}).items()):
        lines.append(
            f"| `{pkg}` | `{ev.get('parent_class')}` | {ev.get('has_mm')} | {ev.get('has_sm')} | "
            f"{ev.get('has_lbb')} | {ev.get('has_ik')} | {ev.get('animbuild_nodes', 0)} | {ev.get('node_count')} |"
        )

    lines.extend([
        "",
        "## 5. Human Playtest Controls (`L_CleanDistillHub` — Open `.uproject` and press PIE)",
        "Zero conflict with UE Editor keys (NO `F1-F12`, `` ` ``, `Escape`, or `Shift+F1` bindings).",
        "",
        "| Key | Action |",
        "| --- | --- |",
        "| `WASD` | Move / Swim forward-back-strafe |",
        "| `Mouse` | Look Yaw / Pitch |",
        "| `Shift` | Sprint / Gallop / Swim Burst |",
        "| `Space` | Jump / Traversal / Fish Ascend (+Z) |",
        "| `C` / `Left Ctrl` / `Left Alt` | Crouch / Walk-toggle (`Left Ctrl`) / Sprint-Slide (`Left Alt` across GASP/ALS/ALS-GASP) / Fish Dive (-Z) |",
        "| `R` / `X` | Ragdoll + Front/Back GetUp (`R` on ALS, `X` on ALS-GASP) / ALS Roll (`X`) / ALS-GASP Ready (`R`) |",
        "| `RMB` | Aim / Strafe |",
        "| `7` / `8` / `9` | Switch Architecture **`GASP` / `ALS` / `ALS-GASP`** (preserves species, transform & yaw) |",
        "| `U` / `I` / `O` | Switch Species **`Human` / `Dog` / `Fish`** (safe land <-> `SwimVolume` transition) |",
        "| `[` / `]` | Previous / Next Overlay Pose (13 Human ALS / 9 ALS-GASP / Dog / Fish) |",
        "| `Tab` | Toggle mouse cursor to click the top UMG switcher bar (`WBP_CleanDistillHub`) |",
        "",
    ])
    out_md.write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({"ok": overall_pass, "json": str(out_json), "md": str(out_md)}, indent=2))
    return 0 if overall_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
