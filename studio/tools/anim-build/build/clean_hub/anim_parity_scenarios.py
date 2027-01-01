"""Deterministic S01-S11 Multi-Direction & Multi-Angle Parity Scenarios + Input Adapters.

Pure-Python scenario definitions and Round A / Round B logical-intent input adapters
per SPEC.md §§6.1-6.2. Safe to import both inside Unreal Engine 5.8 Python and from
standalone CLI / pytest processes.

All camera pitch/yaw motions use real simulated MouseX / MouseY axis deltas (NEVER
SetControlRotation cheating!). All directional movement uses real W/A/S/D and diagonal
combinations across all 8 directions (0, +45, +90, +135, 180, -135, -90, -45 deg).
"""
from __future__ import annotations

import math
from typing import Any

SAMPLE_DT = 0.015  # ~66.7 Hz target (with t.MaxFPS 120, r.VSync 0) -> reliably >= 30 Hz without boundary dips

# Full skeleton bone lists (SPEC.md §7.1)
HUMAN_BONES = [
    "root", "pelvis", "spine_01", "spine_02", "spine_03", "neck_01", "head",
    "clavicle_l", "upperarm_l", "lowerarm_l", "hand_l",
    "clavicle_r", "upperarm_r", "lowerarm_r", "hand_r",
    "thigh_l", "calf_l", "foot_l", "ball_l",
    "thigh_r", "calf_r", "foot_r", "ball_r",
]

HUMAN_KEY_BONES = ["pelvis", "foot_l", "foot_r", "hand_l", "hand_r", "head"]

DOG_BONES = [
    "RootNode", "PelvisCore", "ChestCore",
    "NeckChain_1", "NeckChain_2", "SkullNode", "JawNode",
    "LimbFL_1", "LimbFL_2", "LimbFL_3",
    "LimbFR_1", "LimbFR_2", "LimbFR_3",
    "LimbBL_1", "LimbBL_2", "LimbBL_3",
    "LimbBR_1", "LimbBR_2", "LimbBR_3",
    "TailChain_1", "TailChain_2", "TailChain_3",
]

DOG_PAW_BONES = ["LimbFL_3", "LimbFR_3", "LimbBL_3", "LimbBR_3"]

FISH_BONES = [
    "OriginBone", "BodyAnt_1", "BodyAnt_2", "HeadNose",
    "SpineMid_1", "SpineMid_2", "SpineMid_3",
    "CaudalTail_1", "CaudalTail_2", "CaudalTail_3", "CaudalTail_4", "FinDorsal",
]

# Reference & CleanHub Target Matrix (SPEC.md §2)
HUMAN_TARGETS: dict[str, dict[str, Any]] = {
    "Human_GASP": {
        "species": "Human",
        "arch": "GASP",
        "round_a": {
            "project": r"D:\AnmationBP\GameAnimationSample\GameAnimationSample.uproject",
            "port": 8011,
            "class_path": "/Game/Blueprints/SandboxCharacter_CMC.SandboxCharacter_CMC_C",
            "abp_path": "/Game/Blueprints/SandboxCharacter_CMC_ABP",
            "source_map": "/Game/Levels/DefaultLevel",
            "parity_map": "/Game/_AnimBuild/Parity/GASP/L_Parity_Test",
            "input_profile": "gasp_orig",
            "scenario_overrides": {
                "S10_": {
                    "class_path": "/Game/Blueprints/SandboxCharacter_Mover.SandboxCharacter_Mover_C",
                    "abp_path": "/Game/Blueprints/SandboxCharacter_Mover_ABP",
                    "input_profile": "gasp_mover_orig",
                },
                "S10b_": {
                    "class_path": "/Game/Blueprints/SandboxCharacter_Mover.SandboxCharacter_Mover_C",
                    "abp_path": "/Game/Blueprints/SandboxCharacter_Mover_ABP",
                    "input_profile": "gasp_mover_orig",
                },
            },
        },
        "round_b": {
            "project": r"D:\AnmationBP\AnimDistillCleanHub\AnimDistillCleanHub.uproject",
            "port": 8017,
            "class_path": "/Game/_AnimBuild/Human_GASP/BP_DistilledGASP.BP_DistilledGASP_C",
            "abp_path": "/Game/_AnimBuild/Human_GASP/ABP_DistilledGASP",
            "source_map": "/Game/_AnimBuild/Hub/L_CleanDistillHub",
            "parity_map": "/Game/_AnimBuild/Hub/L_CleanDistillHub",
            "input_profile": "clean_hub_gasp",
        },
    },
    "Human_ALS": {
        "species": "Human",
        "arch": "ALS",
        "round_a": {
            "project": r"D:\AnmationBP\ALS_UE58\ALS_UE58.uproject",
            "port": 8012,
            "class_path": "/Game/AdvancedLocomotionV4/Blueprints/CharacterLogic/ALS_AnimMan_CharacterBP.ALS_AnimMan_CharacterBP_C",
            "abp_path": "/Game/AdvancedLocomotionV4/CharacterAssets/MannequinSkeleton/ALS_AnimMan_AnimBP",
            "source_map": "/Game/AdvancedLocomotionV4/Levels/ALS_DemoLevel",
            "parity_map": "/Game/_AnimBuild/Parity/ALS/L_Parity_Test",
            "input_profile": "als_orig",
        },
        "round_b": {
            "project": r"D:\AnmationBP\AnimDistillCleanHub\AnimDistillCleanHub.uproject",
            "port": 8017,
            "class_path": "/Game/_AnimBuild/Human_ALS/BP_DistilledALS.BP_DistilledALS_C",
            "abp_path": "/Game/_AnimBuild/Human_ALS/ABP_DistilledALS",
            "source_map": "/Game/_AnimBuild/Hub/L_CleanDistillHub",
            "parity_map": "/Game/_AnimBuild/Hub/L_CleanDistillHub",
            "input_profile": "clean_hub_als",
        },
    },
    "Human_ALS-GASP": {
        "species": "Human",
        "arch": "ALS-GASP",
        "round_a": {
            "project": r"D:\AnmationBP\GASPALS\GASPALS.uproject",
            "port": 8013,
            "class_path": "/GASPALS/Blueprints/CBP_SandboxCharacter.CBP_SandboxCharacter_C",
            "abp_path": "/GASPALS/Blueprints/ABP_SandboxCharacter",
            "source_map": "/GASPALS/Levels/DefaultLevel",
            "parity_map": "/Game/_AnimBuild/Parity/ALSGASP/L_Parity_Test",
            "input_profile": "gaspals_orig",
        },
        "round_b": {
            "project": r"D:\AnmationBP\AnimDistillCleanHub\AnimDistillCleanHub.uproject",
            "port": 8017,
            "class_path": "/Game/_AnimBuild/Human_ALSGASP/BP_DistilledALSGASP.BP_DistilledALSGASP_C",
            "abp_path": "/Game/_AnimBuild/Human_ALSGASP/ABP_DistilledALSGASP",
            "source_map": "/Game/_AnimBuild/Hub/L_CleanDistillHub",
            "parity_map": "/Game/_AnimBuild/Hub/L_CleanDistillHub",
            "input_profile": "clean_hub_alsgasp",
        },
    },
}

DOG_TARGETS: dict[str, dict[str, Any]] = {
    "Dog_GASP": {
        "species": "Dog",
        "arch": "GASP",
        "class_path": "/Game/_AnimBuild/Dog_GASP/BP_Dog_GASP.BP_Dog_GASP_C",
        "abp_path": "/Game/_AnimBuild/Dog_GASP/ABP_Dog_GASP",
        "input_profile": "clean_hub_dog",
    },
    "Dog_ALS": {
        "species": "Dog",
        "arch": "ALS",
        "class_path": "/Game/_AnimBuild/Dog_ALS/BP_Dog_ALS.BP_Dog_ALS_C",
        "abp_path": "/Game/_AnimBuild/Dog_ALS/ABP_Dog_ALS",
        "input_profile": "clean_hub_dog",
    },
    "Dog_ALS-GASP": {
        "species": "Dog",
        "arch": "ALS-GASP",
        "class_path": "/Game/_AnimBuild/Dog_ALSGASP/BP_Dog_ALSGASP.BP_Dog_ALSGASP_C",
        "abp_path": "/Game/_AnimBuild/Dog_ALSGASP/ABP_Dog_ALSGASP",
        "input_profile": "clean_hub_dog",
    },
}

FISH_TARGETS: dict[str, dict[str, Any]] = {
    "Fish_GASP": {
        "species": "Fish",
        "arch": "GASP",
        "class_path": "/Game/_AnimBuild/Fish_GASP/BP_Fish_GASP.BP_Fish_GASP_C",
        "abp_path": "/Game/_AnimBuild/Fish_GASP/ABP_Fish_GASP",
        "input_profile": "clean_hub_fish",
    },
    "Fish_ALS": {
        "species": "Fish",
        "arch": "ALS",
        "class_path": "/Game/_AnimBuild/Fish_ALS/BP_Fish_ALS.BP_Fish_ALS_C",
        "abp_path": "/Game/_AnimBuild/Fish_ALS/ABP_Fish_ALS",
        "input_profile": "clean_hub_fish",
    },
    "Fish_ALS-GASP": {
        "species": "Fish",
        "arch": "ALS-GASP",
        "class_path": "/Game/_AnimBuild/Fish_ALSGASP/BP_Fish_ALSGASP.BP_Fish_ALSGASP_C",
        "abp_path": "/Game/_AnimBuild/Fish_ALSGASP/ABP_Fish_ALSGASP",
        "input_profile": "clean_hub_fish",
    },
}

# Logical-Intent Input Adapter Table (SPEC.md §6.1)
# Under DefaultInput.ini: MouseX/MouseY Sensitivity=0.07, InputYawScale=2.5, InputPitchScale=-2.5
# => ~0.175 deg per unit of MouseX/MouseY axis input (~5.714 units/deg).
MOUSE_UNITS_PER_DEG = 1.0 / (0.07 * 2.5)  # ~5.7143

INPUT_ADAPTERS: dict[str, dict[str, Any]] = {
    "clean_hub_gasp": {
        "move_f": "W", "move_b": "S", "move_l": "A", "move_r": "D",
        "walk": {"key": "LeftControl", "mode": "hold"},
        "sprint": {"key": "LeftShift", "mode": "hold"},
        "crouch": {"key": "C", "mode": "toggle"},
        "slide": {"key": "LeftAlt", "mode": "tap"},
        "roll": None,
        "ragdoll": None,
        "aim": {"key": "RightMouseButton", "mode": "hold"},
        "traverse_jump": {"key": "SpaceBar", "mode": "tap"},
        "next_overlay": None,
        "prev_overlay": None,
        "overlay_menu": None,
        "mouse_x_sign": 1.0,
        "mouse_y_sign": 1.0,
        "mouse_scale": 1.0,
        "mouse_x_scale": 1.0,
        "mouse_y_scale": 1.0,
    },
    "clean_hub_als": {
        "move_f": "W", "move_b": "S", "move_l": "A", "move_r": "D",
        "walk": {"key": "LeftControl", "mode": "toggle"},
        "sprint": {"key": "LeftShift", "mode": "hold"},
        "crouch": {"key": "C", "mode": "toggle"},
        "slide": {"key": "LeftAlt", "mode": "tap"},
        "roll": {"key": "X", "mode": "tap"},
        "ragdoll": {"key": "R", "mode": "tap"},
        "aim": {"key": "RightMouseButton", "mode": "hold"},
        "traverse_jump": {"key": "SpaceBar", "mode": "tap"},
        "next_overlay": {"key": "RightBracket", "mode": "tap"},
        "prev_overlay": {"key": "LeftBracket", "mode": "tap"},
        "overlay_menu": None,
        "mouse_x_sign": 1.0,
        "mouse_y_sign": 1.0,
        "mouse_scale": 1.0,
        "mouse_x_scale": 1.0,
        "mouse_y_scale": 1.0,
    },
    "clean_hub_alsgasp": {
        "move_f": "W", "move_b": "S", "move_l": "A", "move_r": "D",
        "walk": {"key": "LeftControl", "mode": "hold"},
        "sprint": {"key": "LeftShift", "mode": "hold"},
        "crouch": {"key": "C", "mode": "toggle"},
        "slide": {"key": "LeftAlt", "mode": "tap"},
        "roll": None,
        "ragdoll": {"key": "X", "mode": "tap"},
        "aim": {"key": "RightMouseButton", "mode": "hold"},
        "traverse_jump": {"key": "SpaceBar", "mode": "tap"},
        "next_overlay": {"key": "RightBracket", "mode": "tap"},
        "prev_overlay": {"key": "LeftBracket", "mode": "tap"},
        "overlay_menu": None,
        "mouse_x_sign": 1.0,
        "mouse_y_sign": 1.0,
        "mouse_scale": 1.0,
        "mouse_x_scale": 1.0,
        "mouse_y_scale": 1.0,
    },
    "clean_hub_dog": {
        "move_f": "W", "move_b": "S", "move_l": "A", "move_r": "D",
        "walk": {"key": "LeftControl", "mode": "hold"},
        "sprint": {"key": "LeftShift", "mode": "hold"},
        "crouch": {"key": "C", "mode": "toggle"},
        "slide": None,
        "roll": None,
        "ragdoll": None,
        "aim": {"key": "RightMouseButton", "mode": "hold"},
        "traverse_jump": {"key": "SpaceBar", "mode": "tap"},
        "next_overlay": {"key": "RightBracket", "mode": "tap"},
        "prev_overlay": {"key": "LeftBracket", "mode": "tap"},
        "overlay_menu": None,
        "mouse_x_sign": 1.0,
        "mouse_y_sign": 1.0,
        "mouse_scale": 1.0,
        "mouse_x_scale": 1.0,
        "mouse_y_scale": 1.0,
    },
    "clean_hub_fish": {
        "move_f": "W", "move_b": "S", "move_l": "A", "move_r": "D",
        "walk": {"key": "LeftControl", "mode": "hold"},
        "sprint": {"key": "LeftShift", "mode": "hold"},
        "crouch": {"key": "C", "mode": "hold"},
        "slide": None,
        "roll": None,
        "ragdoll": None,
        "aim": {"key": "RightMouseButton", "mode": "hold"},
        "traverse_jump": {"key": "SpaceBar", "mode": "hold"},
        "next_overlay": {"key": "RightBracket", "mode": "tap"},
        "prev_overlay": {"key": "LeftBracket", "mode": "tap"},
        "overlay_menu": None,
        "mouse_x_sign": 1.0,
        "mouse_y_sign": 1.0,
        "mouse_scale": 1.0,
        "mouse_x_scale": 1.0,
        "mouse_y_scale": 1.0,
    },
    "gasp_orig": {
        "move_f": "W", "move_b": "S", "move_l": "A", "move_r": "D",
        "walk": {"key": "LeftControl", "mode": "toggle"},
        "sprint": {"key": "LeftShift", "mode": "hold"},
        "crouch": {"key": "C", "mode": "toggle"},
        "slide": None,
        "roll": None,
        "ragdoll": None,
        "aim": {"key": "RightMouseButton", "mode": "hold"},
        "traverse_jump": {"key": "SpaceBar", "mode": "tap"},
        "next_overlay": None,
        "prev_overlay": None,
        "overlay_menu": None,
        "mouse_x_sign": 1.0,
        "mouse_y_sign": 1.0,
        "mouse_scale": 1.0,
        "mouse_x_scale": 1.0,
        "mouse_y_scale": 1.0,
    },
    "gasp_mover_orig": {
        "move_f": "W", "move_b": "S", "move_l": "A", "move_r": "D",
        "walk": {"key": "LeftControl", "mode": "toggle"},
        "sprint": {"key": "LeftShift", "mode": "hold"},
        "crouch": {"key": "C", "mode": "toggle"},
        "slide": {"key": "C", "mode": "toggle"},
        "roll": None,
        "ragdoll": {"key": "R", "mode": "tap"},
        "aim": {"key": "RightMouseButton", "mode": "hold"},
        "traverse_jump": {"key": "SpaceBar", "mode": "tap"},
        "next_overlay": None,
        "prev_overlay": None,
        "overlay_menu": None,
        "mouse_x_sign": 1.0,
        "mouse_y_sign": 1.0,
        "mouse_scale": 1.0,
        "mouse_x_scale": 1.0,
        "mouse_y_scale": 1.0,
    },
    "als_orig": {
        "move_f": "W", "move_b": "S", "move_l": "A", "move_r": "D",
        "walk": {"key": "LeftAlt", "mode": "toggle"},
        "sprint": {"key": "LeftShift", "mode": "hold"},
        "crouch": {"key": "C", "mode": "toggle"},
        "slide": None,
        "roll": {"key": "X", "mode": "tap"},
        "ragdoll": {"key": "R", "mode": "tap"},
        "aim": {"key": "RightMouseButton", "mode": "hold"},
        "traverse_jump": {"key": "SpaceBar", "mode": "tap"},
        "next_overlay": {"key": "MouseScrollDown", "mode": "tap"},
        "prev_overlay": {"key": "MouseScrollUp", "mode": "tap"},
        "overlay_menu": {"key": "Q", "mode": "hold"},
        "mouse_x_sign": 1.0,
        "mouse_y_sign": 1.0,
        "mouse_scale": 1.0,
        "mouse_x_scale": 0.80,
        "mouse_y_scale": 0.80,
    },
    "gaspals_orig": {
        "move_f": "W", "move_b": "S", "move_l": "A", "move_r": "D",
        "walk": {"key": "LeftControl", "mode": "toggle"},
        "sprint": {"key": "LeftShift", "mode": "hold"},
        "crouch": {"key": "C", "mode": "toggle"},
        "slide": None,
        "roll": None,
        "ragdoll": {"key": "X", "mode": "tap"},
        "aim": {"key": "RightMouseButton", "mode": "hold"},
        "traverse_jump": {"key": "SpaceBar", "mode": "tap"},
        "next_overlay": {"key": "MouseScrollDown", "mode": "tap"},
        "prev_overlay": {"key": "MouseScrollUp", "mode": "tap"},
        "overlay_menu": {"key": "E", "mode": "hold"},
        "mouse_x_sign": 1.0,
        "mouse_y_sign": 1.0,
        "mouse_scale": 1.0,
        "mouse_x_scale": 1.0,
        "mouse_y_scale": 1.0,
    },
}

# 8 Camera-Relative Movement Directions (SPEC.md §6.2 S03)
EIGHT_DIRECTIONS: list[tuple[str, float, tuple[str, ...]]] = [
    ("dir_000_F", 0.0, ("move_f",)),
    ("dir_p045_FR", 45.0, ("move_f", "move_r")),
    ("dir_p090_R", 90.0, ("move_r",)),
    ("dir_p135_BR", 135.0, ("move_b", "move_r")),
    ("dir_180_B", 180.0, ("move_b",)),
    ("dir_m135_BL", -135.0, ("move_b", "move_l")),
    ("dir_m090_L", -90.0, ("move_l",)),
    ("dir_m045_FL", -45.0, ("move_f", "move_l")),
]


def _make_mouse_sweep(t0: float, t1: float, yaw_deg: float = 0.0, pitch_deg: float = 0.0, dt: float = 0.030) -> list[tuple[float, str, Any]]:
    """Emit a continuous mouse_sweep span integrated smoothly per tick so total angle is exact with zero beating spikes."""
    return [(
        round(t0, 4),
        "mouse_sweep",
        {
            "t0": round(float(t0), 4),
            "t1": round(max(float(t0) + 1e-4, float(t1)), 4),
            "yaw_deg": float(yaw_deg),
            "pitch_deg": float(pitch_deg),
        },
    )]


def _make_dir_bursts(
    t_start: float,
    bursts: list[tuple[str, float, tuple[str, ...]]],
    move_dur: float,
    stop_dur: float,
) -> tuple[list[tuple[float, str, Any]], list[dict[str, Any]]]:
    """Build timed move+stop bursts and return (events, window_metadata)."""
    events: list[tuple[float, str, Any]] = []
    windows: list[dict[str, Any]] = []
    cur = t_start
    for label, target_rel_deg, intents in bursts:
        t0 = round(cur, 4)
        t1 = round(cur + move_dur, 4)
        t2 = round(t1 + stop_dur, 4)
        for intent in intents:
            events.append((t0, "intent", (intent, "Pressed")))
        for intent in intents:
            events.append((t1, "intent", (intent, "Released")))
        windows.append({
            "label": label,
            "target_rel_deg": target_rel_deg,
            "t_move_start": t0,
            "t_move_end": t1,
            "t_stop_end": t2,
        })
        cur = t2
    return events, windows


def discover_sites_from_records(actor_records: list[dict[str, Any]], cap_hh: float = 88.0) -> dict[str, Any]:
    """Build site dictionary from UE actor records: [{label, class, loc, rot, origin, extent}, ...]."""
    sites: dict[str, Any] = {
        "flat": {"loc": [0.0, 0.0, max(50.0, cap_hh + 5.0)], "yaw": 0.0},
        "slope": None,
        "slope_30deg": None,
        "vault_1m": None,
        "mantle_1m": None,
        "mantle_2m": None,
        "drop_2m": None,
        "slide_beam": None,
        "swim_volume": None,
    }
    by_lbl = {str(r.get("label", "")): r for r in actor_records}

    for r in actor_records:
        cls = str(r.get("class", ""))
        lbl = str(r.get("label", ""))
        if "PlayerStart" in cls or "PlayerStart" in lbl:
            loc = r.get("loc") or [0.0, 0.0, cap_hh + 5.0]
            rot = r.get("rot") or [0.0, 0.0, 0.0]
            sites["flat"] = {"loc": [float(loc[0]), float(loc[1]), float(loc[2]) + 5.0], "yaw": float(rot[1])}
            break

    # Slope discovery: CleanHub ZoneB_Slope_15deg, GameAnimationSample LevelBlock34/35/36,
    # GASPALS LevelBlock10 (bottom at y=-2260 facing +Y uphill), ALS_DemoLevel Landscape1 (-600,1200 yaw=90).
    slope_cand = None
    for preferred in ("ZoneB_Slope_15deg", "AB_Test_SlopeRamp_20deg", "ZoneB_Slope_30deg"):
        if preferred in by_lbl:
            r = by_lbl[preferred]
            o = r["origin"]
            e = r["extent"]
            rot = r.get("rot") or [0.0, 0.0, 0.0]
            cand_site = {
                "label": preferred,
                "loc": [round(o[0] - e[0] - 40.0, 2), round(o[1], 2), round(max(0.0, o[2] - e[2]) + cap_hh + 5.0, 2)],
                "yaw": 0.0,
                "ang": round(max(abs(rot[0]), abs(rot[2])), 1),
                "aabb": {"min": [o[0] - e[0], o[1] - e[1], o[2] - e[2]], "max": [o[0] + e[0], o[1] + e[1], o[2] + e[2]]},
            }
            if slope_cand is None:
                sites["slope"] = cand_site
                slope_cand = cand_site
            if preferred == "ZoneB_Slope_30deg":
                sites["slope_30deg"] = cand_site
    if slope_cand is None and "LevelBlock35" in by_lbl and "LevelBlock34" in by_lbl:
        # GameAnimationSample DefaultLevel continuous 10->15->20->25deg ramp rising +X at y=1600
        r34, r36 = by_lbl["LevelBlock34"], by_lbl["LevelBlock36"]
        o34, e34 = r34["origin"], r34["extent"]
        o36, e36 = r36["origin"], r36["extent"]
        sites["slope"] = {
            "label": "LevelBlock34_36",
            "loc": [2600.0, round(o34[1], 2), round(35.0 + cap_hh + 2.0, 2)],
            "yaw": 0.0,
            "ang": 15.0,
            "aabb": {
                "min": [round(o34[0] - e34[0], 2), round(o34[1] - e34[1], 2), 0.0],
                "max": [round(o36[0] + e36[0], 2), round(o36[1] + e36[1], 2), round(o36[2] + e36[2], 2)],
            },
        }
        slope_cand = sites["slope"]
    if slope_cand is None and "LevelBlock10" in by_lbl:
        # GASPALS DefaultLevel floor-accessible 10deg ramp rising +Y from (-1700, -2211, 0) to (-1700, -1800, 98.5)
        r = by_lbl["LevelBlock10"]
        o, e = r["origin"], r["extent"]
        sites["slope"] = {
            "label": "LevelBlock10",
            "loc": [round(o[0], 2), -2260.0, round(cap_hh + 2.0, 2)],
            "yaw": 90.0,
            "ang": 10.0,
            "aabb": {"min": [o[0] - e[0], o[1] - e[1], o[2] - e[2]], "max": [o[0] + e[0], o[1] + e[1], o[2] + e[2]]},
        }
        slope_cand = sites["slope"]
    if slope_cand is None and "Landscape1" in by_lbl:
        # ALS_DemoLevel Landscape1 ~17.5deg uphill ridge along +Y at x=-600, y=1200..1750 (z=4..102)
        r = by_lbl["Landscape1"]
        o, e = r["origin"], r["extent"]
        sites["slope"] = {
            "label": "Landscape1",
            "loc": [-600.0, 1200.0, round(4.0 + cap_hh + 2.0, 2)],
            "yaw": 90.0,
            "ang": 17.5,
            "aabb": {"min": [o[0] - e[0], o[1] - e[1], o[2] - e[2]], "max": [o[0] + e[0], o[1] + e[1], o[2] + e[2]]},
        }
        slope_cand = sites["slope"]
    if slope_cand is None:
        for r in actor_records:
            lbl = str(r.get("label", ""))
            rot = r.get("rot") or [0.0, 0.0, 0.0]
            ang = max(abs(float(rot[0])), abs(float(rot[2])))
            o = r.get("origin") or [0.0, 0.0, 0.0]
            e = r.get("extent") or [0.0, 0.0, 0.0]
            if (10.0 <= ang <= 35.0 or "Ramp" in lbl or "Slope" in lbl) and (e[0] > 60.0 or e[1] > 60.0):
                sites["slope"] = {
                    "label": lbl,
                    "loc": [round(o[0], 2), round(o[1], 2), round(o[2] + e[2] + cap_hh + 5.0, 2)],
                    "yaw": float(rot[1]),
                    "ang": round(ang, 1),
                    "aabb": {"min": [o[0] - e[0], o[1] - e[1], o[2] - e[2]], "max": [o[0] + e[0], o[1] + e[1], o[2] + e[2]]},
                }
                if 15.0 <= ang <= 30.0:
                    break

    def _obstacle_site(lbl: str, axis: str = "x", pad: float = 85.0, floor_zero: bool = False) -> dict[str, Any] | None:
        r = by_lbl.get(lbl)
        if not r:
            return None
        o = r["origin"]
        e = r["extent"]
        top_z = o[2] + e[2]
        bot_z = 0.0 if floor_zero else max(0.0, o[2] - e[2])
        if axis == "x":
            start_loc = [round(o[0] - e[0] - pad, 2), round(o[1], 2), round(bot_z + cap_hh + 2.0, 2)]
            yaw = 0.0
        else:
            start_loc = [round(o[0], 2), round(o[1] - e[1] - pad, 2), round(bot_z + cap_hh + 2.0, 2)]
            yaw = 90.0
        return {
            "label": lbl,
            "height": round(top_z - bot_z, 2),
            "top_z": round(top_z, 2),
            "bot_z": round(bot_z, 2),
            "loc": start_loc,
            "yaw": yaw,
            "axis": axis,
            "aabb": {
                "min": [round(o[0] - e[0], 2), round(o[1] - e[1], 2), round(o[2] - e[2], 2)],
                "max": [round(o[0] + e[0], 2), round(o[1] + e[1], 2), round(o[2] + e[2], 2)],
            },
        }

    # Vault barrier: prefer floor-flush thin 1m barrier (never seated Complex_Bench) before Traversable17 / SimpleObjectBuilder10.
    # Unified 180 cm front-face approach distance across CleanHub & DefaultLevel so run-up speed & trigger align.
    thin_barrier_site = None
    for r in actor_records:
        lbl = str(r.get("label", ""))
        if any(bad in lbl.lower() for bad in ("bench", "chair", "stair", "rail", "ramp", "slope", "fence", "glass")):
            continue
        o, e = r["origin"], r["extent"]
        dx, dy, dz = 2.0 * float(e[0]), 2.0 * float(e[1]), 2.0 * float(e[2])
        bot_z = float(o[2]) - float(e[2])
        top_z = float(o[2]) + float(e[2])
        if 90.0 <= top_z <= 112.0 and bot_z <= 5.0 and dz >= 40.0:
            if 35.0 <= dx <= 65.0 and dy >= 150.0:
                thin_barrier_site = _obstacle_site(lbl, axis="x", pad=180.0, floor_zero=True)
                break
            if 35.0 <= dy <= 65.0 and dx >= 150.0:
                thin_barrier_site = _obstacle_site(lbl, axis="y", pad=180.0, floor_zero=True)
                break

    sites["vault_1m"] = (
        _obstacle_site("ZoneC_Vault_1m_Barrier", axis="x", pad=180.0)
        or _obstacle_site("LevelBlock_Traversable15", axis="x", pad=180.0, floor_zero=True)
        or _obstacle_site("LevelBlock_Traversable8", axis="x", pad=180.0, floor_zero=True)
        or thin_barrier_site
        or _obstacle_site("LevelBlock_Traversable17", axis="x", pad=180.0, floor_zero=True)
        or _obstacle_site("SimpleObjectBuilder10", axis="x", pad=180.0, floor_zero=True)
    )
    # Mantle 1m: use 400cm-deep axis="x" on LevelBlock_Traversable4 so character lands on top instead of walking off the 200cm Y side.
    sites["mantle_1m"] = (
        _obstacle_site("ZoneC_Mantle_1m", axis="x", pad=180.0)
        or _obstacle_site("LevelBlock_Traversable4", axis="x", pad=180.0, floor_zero=True)
        or _obstacle_site("SimpleObjectBuilder10", axis="x", pad=180.0, floor_zero=True)
    )
    # Mantle 2m (prefer ~200cm traversable block in DefaultLevel if available before 250cm Traversable24)
    m2_trav_best = None
    m2_best_diff = 1e9
    for r in actor_records:
        lbl = str(r.get("label", ""))
        if lbl.startswith("LevelBlock_Traversable"):
            o, e = r["origin"], r["extent"]
            top_z = o[2] + e[2]
            if 175.0 <= top_z <= 230.0 and abs(top_z - 200.0) < m2_best_diff:
                m2_best_diff = abs(top_z - 200.0)
                axis = "x" if e[0] < e[1] else "y"
                m2_trav_best = _obstacle_site(lbl, axis=axis, pad=180.0, floor_zero=True)
    sites["mantle_2m"] = (
        _obstacle_site("ZoneC_Mantle_2m", axis="x", pad=180.0)
        or m2_trav_best
        or _obstacle_site("LevelBlock_Traversable24", axis="y", pad=180.0)
        or _obstacle_site("SimpleObjectBuilder38", axis="x", pad=180.0)
    )
    # Drop-off 2m platform (S07b): start atop elevated >=180cm platform facing open clear floor drop-off
    drop_cand = sites.get("mantle_2m")
    if drop_cand and isinstance(drop_cand.get("aabb"), dict):
        da = drop_cand["aabb"]
        ax0, ay0, az0 = float(da["min"][0]), float(da["min"][1]), float(da["min"][2])
        ax1, ay1, az1 = float(da["max"][0]), float(da["max"][1]), float(da["max"][2])
        cx, cy = 0.5 * (ax0 + ax1), 0.5 * (ay0 + ay1)
        hx, hy = 0.5 * (ax1 - ax0), 0.5 * (ay1 - ay0)

        def _dir_clear(rx0: float, rx1: float, ry0: float, ry1: float) -> bool:
            for r in actor_records:
                lbl_l = str(r.get("label", "")).lower()
                cls_l = str(r.get("class", "")).lower()
                if any(s in cls_l for s in ("volume", "light", "fog", "sky", "nav", "camera", "character", "playerstart", "decal", "reflection", "postprocess", "wind", "audio")):
                    continue
                if any(s in lbl_l for s in ("floor", "ground", "landscape", "sky", "light", "fog", "volume")):
                    continue
                o, e = r["origin"], r["extent"]
                if e[0] <= 0.0 and e[1] <= 0.0 and e[2] <= 0.0:
                    continue
                bx0, bx1 = o[0] - e[0], o[0] + e[0]
                by0, by1 = o[1] - e[1], o[1] + e[1]
                bz0, bz1 = o[2] - e[2], o[2] + e[2]
                if bz1 <= az0 + 10.0 or bz0 >= az1 + 150.0:
                    continue
                if bx1 >= rx0 and bx0 <= rx1 and by1 >= ry0 and by0 <= ry1:
                    return False
            return True

        # Candidate exits: prefer shorter platform half-extent first so character reaches drop edge quickly
        cand_dirs = [
            (1.0, 0.0, 0.0, hx, ax1, "x"),
            (-1.0, 0.0, 180.0, hx, ax0, "x"),
            (0.0, 1.0, 90.0, hy, ay1, "y"),
            (0.0, -1.0, 270.0, hy, ay0, "y"),
        ]
        # On LevelBlock_Traversable24 (hx=300, hy=100), +Y (yaw=90) exits cleanly; on ZoneC_Mantle_2m, +X (yaw=0) exits cleanly
        if hx > hy + 50.0:
            cand_dirs = [cand_dirs[2], cand_dirs[3], cand_dirs[0], cand_dirs[1]]
        for dx, dy, dyaw, half_d, edge_c, axis_d in cand_dirs:
            if dx > 0:
                ok_exit = _dir_clear(ax1 + 15.0, ax1 + 450.0, cy - 110.0, cy + 110.0)
            elif dx < 0:
                ok_exit = _dir_clear(ax0 - 450.0, ax0 - 15.0, cy - 110.0, cy + 110.0)
            elif dy > 0:
                ok_exit = _dir_clear(cx - 110.0, cx + 110.0, ay1 + 15.0, ay1 + 450.0)
            else:
                ok_exit = _dir_clear(cx - 110.0, cx + 110.0, ay0 - 450.0, ay0 - 15.0)
            if ok_exit:
                # Fixed 75.0 cm approach distance to the drop-off edge across ALL platform sizes (8011/8012/8013/8017)
                d_edge = min(75.0, half_d)
                sx = (edge_c - dx * d_edge) if axis_d == "x" else cx
                sy = (edge_c - dy * d_edge) if axis_d == "y" else cy
                sites["drop_2m"] = {
                    "label": drop_cand.get("label", "drop_2m"),
                    "loc": [round(sx, 2), round(sy, 2), round(az1 + cap_hh + 2.0, 2)],
                    "yaw": dyaw,
                    "top_z": round(az1, 2),
                    "bot_z": round(max(0.0, az0), 2),
                    "drop_edge": round(edge_c, 2),
                    "axis": axis_d,
                    "dir_sign": 1.0 if (dx + dy) > 0 else -1.0,
                    "aabb": drop_cand["aabb"],
                }
                break

    # Slide beam (ZoneD_SlideBeam_Low in CleanHub, else flat runway fallback)
    beam = by_lbl.get("ZoneD_SlideBeam_Low")
    if beam:
        o, e = beam["origin"], beam["extent"]
        sites["slide_beam"] = {
            "label": "ZoneD_SlideBeam_Low",
            "loc": [round(o[0] - 480.0, 2), round(o[1], 2), round(cap_hh + 5.0, 2)],
            "yaw": 0.0,
            "beam_bottom_z": round(o[2] - e[2], 2),
            "beam_far_x": round(o[0] + e[0], 2),
            "aabb": {
                "min": [round(o[0] - e[0], 2), round(o[1] - e[1], 2), round(o[2] - e[2], 2)],
                "max": [round(o[0] + e[0], 2), round(o[1] + e[1], 2), round(o[2] + e[2], 2)],
            },
        }
    else:
        sites["slide_beam"] = {
            "label": "flat_slide_fallback",
            "loc": list(sites["flat"]["loc"]),
            "yaw": float(sites["flat"]["yaw"]),
            "beam_bottom_z": None,
            "beam_far_x": None,
            "aabb": None,
        }

    # Swim volume (ZoneE_SwimVolume)
    swim = by_lbl.get("ZoneE_SwimVolume")
    if swim:
        o = swim["origin"]
        sites["swim_volume"] = {"label": "ZoneE_SwimVolume", "loc": [round(o[0], 2), round(o[1], 2), -60.0], "yaw": 0.0}
    else:
        sites["swim_volume"] = {"label": "swim_default", "loc": [0.0, 2000.0, -60.0], "yaw": 0.0}

    return sites


def build_s01_to_s11_scenarios(
    species: str,
    arch: str,
    sites: dict[str, Any],
    *,
    cap_hh: float = 88.0,
) -> list[dict[str, Any]]:
    """Build deterministic S01-S11 scenarios for Human or Dog (and aquatic scenarios for Fish)."""
    flat = sites.get("flat") or {"loc": [0.0, 0.0, cap_hh + 5.0], "yaw": 0.0}
    if species == "Fish":
        swim = sites.get("swim_volume") or {"loc": [0.0, 2000.0, -60.0], "yaw": 0.0}
        return [
            {
                "id": "Fish_S01_HoverIdle_Pitch",
                "site": swim,
                "dur": 3.0,
                "events": sorted(
                    _make_mouse_sweep(0.4, 1.1, pitch_deg=45.0)
                    + _make_mouse_sweep(1.2, 2.1, pitch_deg=-90.0)
                    + _make_mouse_sweep(2.2, 2.7, pitch_deg=45.0),
                    key=lambda x: x[0],
                ),
            },
            {
                "id": "Fish_S02_SlowFastBurstStop",
                "site": {"loc": [-300.0, 2000.0, -60.0], "yaw": 0.0},
                "dur": 3.2,
                "events": sorted(
                    [(0.05, "intent", ("move_f", "Pressed")), (0.95, "intent", ("sprint", "Pressed"))]
                    + _make_mouse_sweep(1.70, 2.15, yaw_deg=180.0)
                    + [(2.55, "intent", ("move_f", "Released")), (2.60, "intent", ("sprint", "Released"))],
                    key=lambda x: x[0],
                ),
            },
            {
                "id": "Fish_S03_PitchAscendDescend3D",
                "site": {"loc": [0.0, 2000.0, -120.0], "yaw": 0.0},
                "dur": 3.0,
                "events": [
                    (0.05, "intent", ("move_f", "Pressed")),
                    (0.10, "intent", ("traverse_jump", "Pressed")),
                    (1.20, "intent", ("traverse_jump", "Released")),
                    (1.30, "intent", ("crouch", "Pressed")),
                    (2.40, "intent", ("crouch", "Released")),
                    (2.45, "intent", ("move_f", "Released")),
                ],
            },
            {
                "id": "Fish_S04_Overlay_HeadAim",
                "site": {"loc": [-200.0, 2000.0, -60.0], "yaw": 0.0},
                "dur": 2.6,
                "events": sorted(
                    [
                        (0.05, "intent", ("move_f", "Pressed")),
                        (0.40, "intent", ("next_overlay", "Pressed")),
                        (0.45, "intent", ("next_overlay", "Released")),
                        (0.50, "intent", ("aim", "Pressed")),
                    ]
                    + _make_mouse_sweep(0.60, 1.15, yaw_deg=25.0, pitch_deg=15.0)
                    + [
                        (1.20, "intent", ("next_overlay", "Pressed")),
                        (1.25, "intent", ("next_overlay", "Released")),
                    ]
                    + _make_mouse_sweep(1.30, 1.90, yaw_deg=-50.0, pitch_deg=-30.0)
                    + [(2.05, "intent", ("aim", "Released")), (2.10, "intent", ("move_f", "Released"))],
                    key=lambda x: x[0],
                ),
            },
        ]

    # Human & Dog share S01..S09 and S11; S10 is Human-only low-beam slide
    scens: list[dict[str, Any]] = []

    # S01: Idle & Camera Pitch Sweep (SPEC.md §6.2) — +/-45 deg clears >=40 deg while avoiding +/-52 deg clamp
    s01_events = (
        _make_mouse_sweep(0.50, 1.20, pitch_deg=45.0)
        + _make_mouse_sweep(1.25, 2.20, pitch_deg=-90.0)  # +45 -> -45
        + _make_mouse_sweep(2.25, 3.00, yaw_deg=30.0, pitch_deg=45.0)
    )
    scens.append({
        "id": "S01_Idle_And_CameraPitchSweep",
        "site": flat,
        "dur": 4.0,
        "events": sorted(s01_events, key=lambda x: x[0]),
        "meta": {"up_win": (0.50, 1.25), "down_win": (1.25, 2.25), "settle_win": (0.0, 0.48)},
    })

    # S02: TurnInPlace 90 / 180 (SPEC.md §6.2)
    s02_events = (
        _make_mouse_sweep(0.20, 0.60, yaw_deg=90.0)
        + _make_mouse_sweep(1.80, 2.40, yaw_deg=-180.0)
    )
    scens.append({
        "id": "S02_TurnInPlace_90_180",
        "site": flat,
        "dur": 4.8,
        "events": sorted(s02_events, key=lambda x: x[0]),
        "meta": {"turn1_win": (0.20, 2.90), "turn2_win": (1.80, 4.75)},
    })

    # S03: 8-Direction Walk & Run Starts/Stops (SPEC.md §6.2)
    walk_bursts = [
        ("walk_000_F", 0.0, ("move_f",)),
        ("walk_p090_R", 90.0, ("move_r",)),
        ("walk_180_B", 180.0, ("move_b",)),
        ("walk_m090_L", -90.0, ("move_l",)),
    ]
    w_ev, w_win = _make_dir_bursts(0.15, walk_bursts, move_dur=0.65, stop_dur=0.45)
    r_bursts = [(f"run_{lbl}", rel, keys) for lbl, rel, keys in EIGHT_DIRECTIONS]
    r_ev, r_win = _make_dir_bursts(4.70, r_bursts, move_dur=0.64, stop_dur=0.45)
    s03_events = (
        [(0.05, "intent", ("walk", "Pressed"))]
        + w_ev
        + [(4.60, "intent", ("walk", "Released"))]
        + r_ev
    )
    scens.append({
        "id": "S03_8Direction_Walk_And_Run_StartsStops",
        "site": flat,
        "dur": 13.5,
        "events": sorted(s03_events, key=lambda x: x[0]),
        "meta": {"walk_windows": w_win, "run_windows": r_win},
    })

    # S03b: Dedicated Backward Walk (S key, SPEC.md §7.0 Gate P0-G1)
    scens.append({
        "id": "S03b_Backward_Walk",
        "site": flat,
        "dur": 4.0,
        "events": [
            (0.05, "intent", ("walk", "Pressed")),
            (0.15, "intent", ("move_b", "Pressed")),
            (3.40, "intent", ("move_b", "Released")),
            (3.45, "intent", ("walk", "Released")),
        ],
        "meta": {"walk_b_win": (0.15, 3.40), "steady_win": (0.80, 3.30), "stop_win": (3.55, 4.00)},
    })

    # S03c: Walk + Default-Run Camera-Turn Orientation (Fast & Slow 180-deg camera turns, P0-9)
    if species == "Human" and arch in ("GASP", "ALS-GASP"):
        s03c_events = (
            # Part A: LeftControl + W (Walk) fast 180° & slow 180° camera turns
            [
                (0.05, "intent", ("walk", "Pressed")),
                (0.08, "intent", ("move_f", "Pressed")),
            ]
            + _make_mouse_sweep(0.65, 0.95, yaw_deg=180.0)
            + [
                (2.25, "intent", ("move_f", "Released")),
                (2.28, "intent", ("walk", "Released")),
                (2.45, "intent", ("walk", "Pressed")),
                (2.48, "intent", ("move_f", "Pressed")),
            ]
            + _make_mouse_sweep(2.75, 4.25, yaw_deg=180.0)
            + [
                (5.35, "intent", ("move_f", "Released")),
                (5.38, "intent", ("walk", "Released")),
            ]
            # Part B: Default non-Shift W (Run ~500 cm/s) fast 180° & slow 180° camera turns
            + [(5.55, "intent", ("move_f", "Pressed"))]
            + _make_mouse_sweep(6.10, 6.40, yaw_deg=180.0)
            + [
                (7.60, "intent", ("move_f", "Released")),
                (7.80, "intent", ("move_f", "Pressed")),
            ]
            + _make_mouse_sweep(8.05, 9.55, yaw_deg=180.0)
            + [(10.65, "intent", ("move_f", "Released"))]
        )
        scens.append({
            "id": "S03c_Walk_CameraTurn_FastSlow",
            "site": flat,
            "dur": 10.9,
            "events": sorted(s03c_events, key=lambda x: x[0]),
            "meta": {
                "walk_fast_tail": (1.85, 2.20),
                "walk_slow_mid": (3.15, 4.25),
                "walk_slow_tail": (4.30, 4.75),
                "run_fast_tail": (7.20, 7.55),
                "run_slow_mid": (8.45, 9.55),
                "run_slow_tail": (9.75, 10.35),
                "kind": "walk_cam_turn",
            },
        })

        # S03d: Walk & Run Small (±25-30 deg) + Large (±110-135 deg) Mouse Sway Stability (SPEC.md §7.5 P0-28/P0-31)
        s03d_events = (
            [(0.05, "intent", ("walk", "Pressed")), (0.08, "intent", ("move_f", "Pressed"))]
            + _make_mouse_sweep(0.55, 0.90, yaw_deg=25.0)
            + _make_mouse_sweep(0.92, 1.52, yaw_deg=-50.0)
            + _make_mouse_sweep(1.54, 2.14, yaw_deg=50.0)
            + _make_mouse_sweep(2.16, 2.50, yaw_deg=-25.0)
            + _make_mouse_sweep(2.65, 3.15, yaw_deg=110.0)
            + _make_mouse_sweep(3.20, 4.05, yaw_deg=-220.0)
            + _make_mouse_sweep(4.10, 4.60, yaw_deg=110.0)
            + [(4.85, "intent", ("move_f", "Released")), (4.88, "intent", ("walk", "Released"))]
            + [(5.10, "intent", ("move_f", "Pressed"))]
            + _make_mouse_sweep(5.55, 5.90, yaw_deg=30.0)
            + _make_mouse_sweep(5.92, 6.52, yaw_deg=-60.0)
            + _make_mouse_sweep(6.54, 7.14, yaw_deg=60.0)
            + _make_mouse_sweep(7.16, 7.50, yaw_deg=-30.0)
            + _make_mouse_sweep(7.65, 8.20, yaw_deg=135.0)
            + _make_mouse_sweep(8.25, 9.20, yaw_deg=-270.0)
            + _make_mouse_sweep(9.25, 9.80, yaw_deg=135.0)
            + [(10.15, "intent", ("move_f", "Released"))]
        )
        scens.append({
            "id": "S03d_Mouse_Sway_Small_And_Large",
            "site": flat,
            "dur": 10.5,
            "events": sorted(s03d_events, key=lambda x: x[0]),
            "meta": {
                "kind": "mouse_sway_stability",
                "walk_small_win": (0.55, 2.55),
                "walk_large_win": (2.65, 4.65),
                "run_small_win": (5.55, 7.55),
                "run_large_win": (7.65, 9.85),
                "sway_windows": [(0.55, 4.75), (5.55, 10.05)],
            },
        })

    # S04: Sprint 180 Pivots & Stops (SPEC.md §6.2)
    s04_events = (
        [
            (0.05, "intent", ("sprint", "Pressed")),
            (0.10, "intent", ("move_f", "Pressed")),
            (1.80, "intent", ("move_f", "Released")),
            (1.82, "intent", ("move_b", "Pressed")),
        ]
        + _make_mouse_sweep(3.30, 4.15, yaw_deg=180.0)
        + [
            (4.20, "intent", ("move_b", "Released")),
            (4.25, "intent", ("sprint", "Released")),
        ]
    )
    scens.append({
        "id": "S04_Sprint_180Pivots_And_Stops",
        "site": flat,
        "dur": 5.0,
        "events": sorted(s04_events, key=lambda x: x[0]),
        "meta": {"sprint_fwd_win": (0.10, 1.80), "pivot_win": (1.80, 3.30), "stop_win": (4.20, 5.00)},
    })

    # S05: Crouch Multi-Dir & Pure-Pitch Aim + Yaw Sweep (SPEC.md §6.2)
    # Allow 0.75s crouch-stop + aim settle (2.90..3.65s) before pure-pitch window (3.65..4.55s, zero MouseX)
    # so leg isolation verifies stationary crouch-aim pitch without stop momentum or TurnInPlace interference.
    s05_events = (
        [
            (0.08, "intent", ("crouch", "Pressed")),
            (0.50, "intent", ("move_f", "Pressed")),
            (1.50, "intent", ("move_f", "Released")),
            (1.52, "intent", ("move_r", "Pressed")),
            (2.20, "intent", ("move_r", "Released")),
            (2.22, "intent", ("move_b", "Pressed")),
            (2.90, "intent", ("move_b", "Released")),
            (2.95, "intent", ("aim", "Pressed")),
        ]
        + _make_mouse_sweep(3.65, 3.95, yaw_deg=0.0, pitch_deg=-40.0)
        + _make_mouse_sweep(3.97, 4.28, yaw_deg=0.0, pitch_deg=80.0)
        + _make_mouse_sweep(4.30, 4.55, yaw_deg=0.0, pitch_deg=-40.0)
        + _make_mouse_sweep(4.60, 4.88, yaw_deg=30.0, pitch_deg=0.0)
        + _make_mouse_sweep(4.90, 5.15, yaw_deg=-30.0, pitch_deg=0.0)
        + [
            (5.20, "intent", ("aim", "Released")),
            (5.30, "intent", ("crouch", "Released")),
        ]
    )
    scens.append({
        "id": "S05_Crouch_MultiDir_And_PitchAim",
        "site": flat,
        "dur": 5.8,
        "events": sorted(s05_events, key=lambda x: x[0]),
        "meta": {"pure_pitch_win": (3.65, 4.55), "aim_sweep_win": (3.60, 5.15)},
    })

    # S05b: Bidirectional Stand <-> Crouch Transition Smoothness (Idle & Moving, SPEC.md P0-26)
    if species == "Human" and arch in ("GASP", "ALS-GASP"):
        s05b_events = [
            (0.50, "intent", ("crouch", "Pressed")),
            (1.60, "intent", ("crouch", "Released")),
            (2.30, "intent", ("move_f", "Pressed")),
            (3.00, "intent", ("crouch", "Pressed")),
            (4.10, "intent", ("crouch", "Released")),
            (4.75, "intent", ("move_f", "Released")),
        ]
        scens.append({
            "id": "S05b_Stand_Crouch_Bidirectional",
            "site": flat,
            "dur": 5.0,
            "events": sorted(s05b_events, key=lambda x: x[0]),
            "meta": {
                "kind": "stand_crouch_bidirectional",
                "transitions": [
                    {"name": "idle_stand_to_crouch", "t_cmd": 0.50, "to_crouch": True},
                    {"name": "idle_crouch_to_stand", "t_cmd": 1.60, "to_crouch": False},
                    {"name": "move_stand_to_crouch", "t_cmd": 3.00, "to_crouch": True},
                    {"name": "move_crouch_to_stand", "t_cmd": 4.10, "to_crouch": False},
                ],
            },
        })

    # S06: Slopes 15 & 30 Deg + Pitch View (SPEC.md §6.2)
    slope_site = sites.get("slope") or flat
    s06_events = (
        [(0.10, "intent", ("move_f", "Pressed"))]
        + _make_mouse_sweep(0.40, 1.10, pitch_deg=28.0)
        + _make_mouse_sweep(1.20, 1.95, pitch_deg=-56.0)
        + [
            (2.00, "intent", ("move_f", "Released")),
            (2.10, "intent", ("move_b", "Pressed")),
        ]
        + _make_mouse_sweep(2.20, 2.90, pitch_deg=28.0)
        + [(3.20, "intent", ("move_b", "Released"))]
    )
    scens.append({
        "id": "S06_Slopes_15_And_30Deg_PitchView",
        "site": slope_site,
        "dur": 3.5,
        "events": sorted(s06_events, key=lambda x: x[0]),
        "meta": {"pitch_win": (0.40, 2.95)},
    })

    # S07: Jump / Fall / Land (SPEC.md §6.2)
    scens.append({
        "id": "S07_Jump_Fall_Land",
        "site": flat,
        "dur": 2.6,
        "events": [
            (0.10, "intent", ("move_f", "Pressed")),
            (0.60, "intent", ("traverse_jump", "Pressed")),
            (0.75, "intent", ("traverse_jump", "Released")),
            (2.00, "intent", ("move_f", "Released")),
        ],
        "meta": {},
    })

    # S07c: Repeated Jump While Holding W / LeftShift+W (P0-G16: no air Walk/Run float or misfired traversal)
    if species == "Human" and arch in ("GASP", "ALS-GASP"):
        scens.append({
            "id": "S07c_MultiJump_NoAirWalkFloat",
            "site": flat,
            "dur": 5.0,
            "events": [
                (0.05, "intent", ("move_f", "Pressed")),
                # 2 consecutive Walk/Run jumps (W held)
                (0.42, "intent", ("traverse_jump", "Pressed")),
                (0.55, "intent", ("traverse_jump", "Released")),
                (1.28, "intent", ("traverse_jump", "Pressed")),
                (1.42, "intent", ("traverse_jump", "Released")),
                # 3 consecutive Sprint jumps (LeftShift + W held)
                (1.85, "intent", ("sprint", "Pressed")),
                (2.18, "intent", ("traverse_jump", "Pressed")),
                (2.32, "intent", ("traverse_jump", "Released")),
                (3.05, "intent", ("traverse_jump", "Pressed")),
                (3.18, "intent", ("traverse_jump", "Released")),
                (3.92, "intent", ("traverse_jump", "Pressed")),
                (4.05, "intent", ("traverse_jump", "Released")),
                (4.55, "intent", ("move_f", "Released")),
                (4.60, "intent", ("sprint", "Released")),
            ],
            "meta": {"jump_times": [0.42, 1.28, 2.18, 3.05, 3.92], "kind": "multi_jump_no_air_walk"},
        })

    # S08: Traversal Vault 1m Barrier (SPEC.md §§6.2 & 7.2 Defect 7, P0-11, P0-12, P0-13)
    # Primary Run (500 cm/s) + Walk (S08b) + Sprint (S08c) + Stand (S08d) + Crouch (S08e) multi-variant sub-checks.
    # Hold W past vault/mantle completion (2.40s) so P0-11 immediate post-vault movement & P0-13 ALS leg recovery are tested.
    vault_site = sites.get("vault_1m") or flat
    scens.append({
        "id": "S08_Traversal_Vault_1m_Barrier",
        "site": vault_site,
        "dur": 3.4,
        "events": [
            (0.05, "intent", ("move_f", "Pressed")),
            (0.55, "intent", ("traverse_jump", "Pressed")),
            (0.70, "intent", ("traverse_jump", "Released")),
            (2.40, "intent", ("move_f", "Released")),
        ],
        "meta": {"obstacle": vault_site, "kind": "vault", "entry_speed": "run", "w_release_t": 2.40},
    })
    if species == "Human" and arch in ("GASP", "ALS-GASP"):
        scens.append({
            "id": "S08b_Walk_Vault_1m_Barrier",
            "parent_id": "S08_Traversal_Vault_1m_Barrier",
            "site": vault_site,
            "dur": 3.6,
            "events": [
                (0.02, "intent", ("walk", "Pressed")),
                (0.05, "intent", ("move_f", "Pressed")),
                (0.85, "intent", ("traverse_jump", "Pressed")),
                (1.00, "intent", ("traverse_jump", "Released")),
                (3.05, "intent", ("move_f", "Released")),
                (3.10, "intent", ("walk", "Released")),
            ],
            "meta": {"obstacle": vault_site, "kind": "vault", "entry_speed": "walk", "w_release_t": 3.05},
        })
        scens.append({
            "id": "S08c_Sprint_Vault_1m_Barrier",
            "parent_id": "S08_Traversal_Vault_1m_Barrier",
            "site": vault_site,
            "dur": 3.0,
            "events": [
                (0.02, "intent", ("sprint", "Pressed")),
                (0.05, "intent", ("move_f", "Pressed")),
                (0.28, "intent", ("traverse_jump", "Pressed")),
                (0.42, "intent", ("traverse_jump", "Released")),
                (2.25, "intent", ("move_f", "Released")),
                (2.30, "intent", ("sprint", "Released")),
            ],
            "meta": {"obstacle": vault_site, "kind": "vault", "entry_speed": "sprint", "w_release_t": 2.25},
        })
        scens.append({
            "id": "S08d_Stand_Vault_1m_Barrier",
            "parent_id": "S08_Traversal_Vault_1m_Barrier",
            "site": vault_site,
            "dur": 3.2,
            "events": [
                (0.02, "intent", ("walk", "Pressed")),
                (0.05, "intent", ("move_f", "Pressed")),
                (0.82, "intent", ("move_f", "Released")),
                (0.85, "intent", ("walk", "Released")),
                (1.25, "intent", ("traverse_jump", "Pressed")),
                (1.40, "intent", ("traverse_jump", "Released")),
                (1.45, "intent", ("move_f", "Pressed")),
                (2.35, "intent", ("move_f", "Released")),
            ],
            "meta": {"obstacle": vault_site, "kind": "vault", "entry_speed": "stand", "w_release_t": 2.35},
        })
        scens.append({
            "id": "S08e_Crouch_Vault_1m_Barrier",
            "parent_id": "S08_Traversal_Vault_1m_Barrier",
            "site": vault_site,
            "dur": 3.6,
            "events": [
                (0.02, "intent", ("crouch", "Pressed")),
                (0.05, "intent", ("move_f", "Pressed")),
                (0.85, "intent", ("traverse_jump", "Pressed")),
                (1.00, "intent", ("traverse_jump", "Released")),
                (3.05, "intent", ("move_f", "Released")),
                (3.10, "intent", ("crouch", "Released")),
            ],
            "meta": {"obstacle": vault_site, "kind": "vault", "entry_speed": "crouch", "w_release_t": 3.05},
        })

    # S09: Traversal Mantle 1m and 2m (S09b 2m mantle is Human-only per SPEC.md §5.3's 50-130cm Dog limit)
    m1_site = sites.get("mantle_1m") or flat
    w_rel_9a = 2.15 if (species == "Human" and arch == "ALS") else 1.45
    scens.append({
        "id": "S09a_Traversal_Mantle_1m",
        "parent_id": "S09_Traversal_Mantle_1m_And_2m",
        "site": m1_site,
        "dur": 3.2 if (species == "Human" and arch == "ALS") else 2.6,
        "events": [
            (0.05, "intent", ("move_f", "Pressed")),
            (0.55, "intent", ("traverse_jump", "Pressed")),
            (0.70, "intent", ("traverse_jump", "Released")),
            (w_rel_9a, "intent", ("move_f", "Released")),
        ],
        "meta": {"obstacle": m1_site, "kind": "mantle_1m", "w_release_t": w_rel_9a},
    })
    if species == "Human":
        m2_site = sites.get("mantle_2m") or m1_site
        scens.append({
            "id": "S09b_Traversal_Mantle_2m",
            "parent_id": "S09_Traversal_Mantle_1m_And_2m",
            "site": m2_site,
            "dur": 3.3,
            "events": [
                (0.05, "intent", ("move_f", "Pressed")),
                (0.55, "intent", ("traverse_jump", "Pressed")),
                (0.70, "intent", ("traverse_jump", "Released")),
                (2.65, "intent", ("move_f", "Released")),
            ],
            "meta": {"obstacle": m2_site, "kind": "mantle_2m", "w_release_t": 2.65},
        })

    # S10: Slide Under Low Beam (Human only per SPEC.md §§6.2 & 7.3; t=0.68 ensures VSizeXY > 380 for SandboxCharacter_Mover)
    if species == "Human":
        beam_site = sites.get("slide_beam") or flat
        scens.append({
            "id": "S10_Slide_Under_LowBeam",
            "site": beam_site,
            "dur": 3.0,
            "events": [
                (0.05, "intent", ("sprint", "Pressed")),
                (0.08, "intent", ("move_f", "Pressed")),
                (0.68, "intent", ("slide", "Pressed")),
                (1.95, "intent", ("slide", "Released")),
                (2.20, "intent", ("move_f", "Released")),
                (2.25, "intent", ("sprint", "Released")),
            ],
            "meta": {"obstacle": beam_site, "kind": "slide"},
        })

        # S10_SlideCancel_Jump: Sprint -> Slide -> SpaceBar MUST cancel Slide cleanly into Stand/Move WITHOUT Jumping (SPEC.md §7.5 P0-30)
        scens.append({
            "id": "S10_SlideCancel_Jump",
            "site": flat,
            "dur": 2.6,
            "events": [
                (0.05, "intent", ("sprint", "Pressed")),
                (0.08, "intent", ("move_f", "Pressed")),
                (0.68, "intent", ("slide", "Pressed")),
                (0.95, "intent", ("traverse_jump", "Pressed")),
                (1.05, "intent", ("slide", "Released")),
                (1.08, "intent", ("traverse_jump", "Released")),
                (2.10, "intent", ("move_f", "Released")),
                (2.15, "intent", ("sprint", "Released")),
            ],
            "meta": {"slide_trigger_t": 0.68, "cancel_trigger_t": 0.95, "jump_trigger_t": 0.95, "kind": "slide_cancel_to_stand"},
        })

    # S11: Overlay Switch & Left-Hand Grip IK / Crouch-Aim Leg Isolation (Human_ALS 0..12, Human_ALS-GASP 0..8, Dog_*)
    if not (species == "Human" and arch == "GASP"):
        s11_events: list[tuple[float, str, Any]] = []
        if species == "Human" and arch == "ALS":
            n_ov_steps = 12
            ov_t0 = 0.25
            ov_step = 0.38
            t_crouch = 4.90
            t_aim = 5.10
            aim_w = (5.35, 6.40)
            dur_11 = 6.7
            expected_ovs = list(range(13))
        elif species == "Human" and arch == "ALS-GASP":
            n_ov_steps = 8
            ov_t0 = 0.25
            ov_step = 0.38
            t_crouch = 3.35
            t_aim = 3.55
            aim_w = (3.80, 4.85)
            dur_11 = 5.15
            expected_ovs = list(range(9))
        else:
            n_ov_steps = 5
            ov_t0 = 0.25
            ov_step = 0.40
            t_crouch = 2.20
            t_aim = 2.40
            aim_w = (2.80, 3.85)
            dur_11 = 4.1
            expected_ovs = list(range(4))
        for idx in range(n_ov_steps):
            t_ov = round(ov_t0 + idx * ov_step, 3)
            s11_events.append((round(t_ov - 0.04, 3), "intent", ("overlay_menu", "Pressed")))
            s11_events.append((t_ov, "intent", ("next_overlay", "Pressed")))
            s11_events.append((round(t_ov + 0.05, 3), "intent", ("next_overlay", "Released")))
            s11_events.append((round(t_ov + 0.09, 3), "intent", ("overlay_menu", "Released")))
        t_sw1_start, t_sw1_end = aim_w[0], round(aim_w[0] + 0.50, 3)
        t_sw2_start, t_sw2_end = round(aim_w[0] + 0.52, 3), aim_w[1]
        s11_events.extend([
            (t_crouch, "intent", ("crouch", "Pressed")),
            (t_aim, "intent", ("aim", "Pressed")),
        ])
        s11_events.extend(_make_mouse_sweep(t_sw1_start, t_sw1_end, pitch_deg=-30.0))
        s11_events.extend(_make_mouse_sweep(t_sw2_start, t_sw2_end, pitch_deg=55.0))
        s11_events.extend([
            (round(aim_w[1] + 0.05, 3), "intent", ("aim", "Released")),
            (round(aim_w[1] + 0.10, 3), "intent", ("crouch", "Released")),
        ])
        scens.append({
            "id": "S11_Overlay_Switch_And_LeftHandIK",
            "site": flat,
            "dur": dur_11,
            "events": sorted(s11_events, key=lambda x: x[0]),
            "meta": {
                "aim_win": aim_w,
                "expected_overlays": expected_ovs,
                "ov_t0": ov_t0,
                "ov_step_dt": ov_step,
            },
        })

    # S06b: Uphill + Downhill High-Speed Slope Traversal (SPEC.md §§6.2 & 7.2, Human only)
    if species == "Human":
        s06b_events = (
            [(0.10, "intent", ("move_f", "Pressed"))]
            + [(1.40, "intent", ("sprint", "Pressed")), (2.30, "intent", ("sprint", "Released")), (2.30, "intent", ("move_f", "Released"))]
            + _make_mouse_sweep(2.30, 2.70, yaw_deg=180.0, pitch_deg=0.0)
            + [(2.75, "intent", ("move_f", "Pressed")), (3.50, "intent", ("sprint", "Pressed")), (4.20, "intent", ("sprint", "Released")), (4.20, "intent", ("move_f", "Released"))]
        )
        scens.append({
            "id": "S06b_Slope_Run_UpDown",
            "site": slope_site,
            "dur": 5.4,
            "events": sorted(s06b_events, key=lambda x: x[0]),
            "meta": {
                "uphill_win": (0.20, 2.25),
                "turn_win": (2.30, 2.70),
                "turn_ex_win": (2.20, 2.85),
                "downhill_win": (2.80, 4.20),
                "kind": "slope_run_updown",
            },
        })

    # S07b: Elevated Ledge Drop-Off Sustained Fall & Landing (SPEC.md §§6.2 & 7.2, Human only)
    if species == "Human":
        drop_site = sites.get("drop_2m") or sites.get("mantle_2m") or flat
        scens.append({
            "id": "S07b_Fall_DropOff_Land",
            "site": drop_site,
            "dur": 3.5,
            "events": [
                (0.10, "intent", ("move_f", "Pressed")),
                (1.60, "intent", ("move_f", "Released")),
            ],
            "meta": {"platform": drop_site, "kind": "dropoff_fall"},
        })

    # S10b: Slope Slide Uphill & Downhill (SPEC.md §§6.2 & 7.2, Human only)
    if species == "Human":
        s10b_events = (
            [
                (0.05, "intent", ("sprint", "Pressed")),
                (0.08, "intent", ("move_f", "Pressed")),
                (0.75, "intent", ("slide", "Pressed")),
                (1.80, "intent", ("slide", "Released")),
                (1.95, "intent", ("move_f", "Released")),
                (1.98, "intent", ("sprint", "Released")),
            ]
            + _make_mouse_sweep(2.00, 2.35, yaw_deg=180.0, pitch_deg=0.0)
            + [
                (2.40, "intent", ("sprint", "Pressed")),
                (2.42, "intent", ("move_f", "Pressed")),
                (3.05, "intent", ("slide", "Pressed")),
                (4.25, "intent", ("slide", "Released")),
                (4.40, "intent", ("move_f", "Released")),
                (4.45, "intent", ("sprint", "Released")),
            ]
        )
        scens.append({
            "id": "S10b_Slope_Slide_UpDown",
            "site": slope_site,
            "dur": 5.0,
            "events": sorted(s10b_events, key=lambda x: x[0]),
            "meta": {
                "obstacle": slope_site,
                "uphill_slide_win": (0.75, 1.95),
                "downhill_slide_win": (3.05, 4.40),
                "kind": "slope_slide",
            },
        })
        slope30_site = sites.get("slope_30deg") or slope_site
        scens.append({
            "id": "S10b_30deg_Slope_Slide_UpDown",
            "site": slope30_site,
            "dur": 5.0,
            "events": sorted(s10b_events, key=lambda x: x[0]),
            "meta": {
                "obstacle": slope30_site,
                "uphill_slide_win": (0.75, 1.95),
                "downhill_slide_win": (3.05, 4.40),
                "kind": "slope_slide_30deg",
            },
        })

    # S10c: ALS Sprint-Gated Slide & Natural Un-Cancelled Deceleration Exit (P0-14)
    if species == "Human" and arch == "ALS":
        scens.append({
            "id": "S10c_ALS_SprintGate_And_NaturalDecel",
            "site": flat,
            "dur": 4.9,
            "events": [
                # Phase 1a: Walk (LeftControl + W) + LeftAlt -> MUST NOT slide
                (0.05, "intent", ("walk", "Pressed")),
                (0.08, "intent", ("move_f", "Pressed")),
                (0.32, "intent", ("slide", "Pressed")),
                (0.37, "intent", ("slide", "Released")),
                (0.55, "intent", ("move_f", "Released")),
                (0.58, "intent", ("walk", "Released")),
                # Phase 1b: Default non-Shift Run (W only, ~375 cm/s) + LeftAlt -> MUST NOT slide
                (0.65, "intent", ("move_f", "Pressed")),
                (1.05, "intent", ("slide", "Pressed")),
                (1.10, "intent", ("slide", "Released")),
                (1.25, "intent", ("move_f", "Released")),
                # Phase 2: Sprint (LeftShift + W) + LeftAlt -> sustained natural-decel Slide >= 0.45s
                (1.35, "intent", ("sprint", "Pressed")),
                (1.38, "intent", ("move_f", "Pressed")),
                (2.10, "intent", ("slide", "Pressed")),
                (2.15, "intent", ("slide", "Released")),
                (2.18, "intent", ("move_f", "Released")),
                (2.20, "intent", ("sprint", "Released")),
            ],
            "meta": {"walk_run_gate_win": (0.0, 1.32), "sprint_slide_win": (2.05, 4.85), "kind": "als_slide_gate"},
        })

    # S12: Ragdoll & Directional GetUp (Front/Prone & Back/Supine) — BOTH Human_ALS (R) and Human_ALS-GASP (X) (SPEC.md §§6.2 & 7.2)
    if species == "Human" and arch in ("ALS", "ALS-GASP"):
        s12_events = [
            # Phase A: Forward sprint + Ragdoll (Prone / GetUp_Front) + premature move input test + post-GetUp walk
            (0.05, "intent", ("sprint", "Pressed")),
            (0.08, "intent", ("move_f", "Pressed")),
            (0.55, "intent", ("ragdoll", "Pressed")),
            (0.60, "intent", ("ragdoll", "Released")),
            (0.62, "intent", ("move_f", "Released")),
            (0.64, "intent", ("sprint", "Released")),
            (2.20, "intent", ("ragdoll", "Pressed")),
            (2.25, "intent", ("ragdoll", "Released")),
            (2.50, "intent", ("move_f", "Pressed")),
            (2.68, "intent", ("move_f", "Released")),
            (4.00, "intent", ("move_f", "Pressed")),
            (4.45, "intent", ("move_f", "Released")),
            # Phase B: Backward walk/sprint + Ragdoll (Supine / GetUp_Back) + premature move input test + post-GetUp walk.
            # Keep sprint on ALS (8012 already settles [False, True]); on ALS-GASP hold aim lock without sprint so backward velocity
            # drops backward cleanly without -300cm/s shoulder-roll overshoot onto stomach.
            (4.62, "intent", ("move_b", "Pressed")),
            (5.25, "intent", ("ragdoll", "Pressed")),
            (5.30, "intent", ("ragdoll", "Released")),
            (5.32, "intent", ("move_b", "Released")),
            (6.90, "intent", ("ragdoll", "Pressed")),
            (6.95, "intent", ("ragdoll", "Released")),
            (7.20, "intent", ("move_f", "Pressed")),
            (7.38, "intent", ("move_f", "Released")),
            (8.40, "intent", ("move_f", "Pressed")),
            (8.90, "intent", ("move_f", "Released")),
        ]
        if arch == "ALS":
            s12_events.extend([
                (4.60, "intent", ("sprint", "Pressed")),
                (5.34, "intent", ("sprint", "Released")),
            ])
        else:
            s12_events.extend([
                (4.56, "intent", ("walk", "Pressed")),
                (4.58, "intent", ("aim", "Pressed")),
                (5.33, "intent", ("aim", "Released")),
                (5.36, "intent", ("walk", "Released")),
            ])
        scens.append({
            "id": "S12_Ragdoll_GetUp",
            "site": flat,
            "dur": 9.0,
            "events": sorted(s12_events, key=lambda x: x[0]),
            "meta": {
                "ragdoll_wins": [(0.60, 2.15), (5.30, 6.85)],
                "getup_wins": [(2.20, 3.95), (6.90, 8.35)],
                "post_wins": [(4.00, 4.45), (8.40, 8.90)],
                "kind": "ragdoll_getup",
            },
        })

    return scens


def resolve_event_for_profile(kind: str, arg: Any, profile: str, held_toggles: set[str]) -> list[tuple[str, Any]]:
    """Translate a logical-intent event into concrete UE key/mouse commands for `profile`."""
    adapter = INPUT_ADAPTERS[profile]
    if kind == "mouse_delta":
        dx, dy = float(arg[0]), float(arg[1])
        base = float(adapter.get("mouse_scale", 1.0))
        sx = float(adapter.get("mouse_x_scale", base))
        sy = float(adapter.get("mouse_y_scale", base))
        return [("mouse_delta", (dx * float(adapter.get("mouse_x_sign", 1.0)) * sx, dy * float(adapter.get("mouse_y_sign", 1.0)) * sy))]
    if kind != "intent":
        return [(kind, arg)]

    intent, action = str(arg[0]), str(arg[1])
    if intent == "traverse_jump" and action == "Pressed":
        # Jump cancels active toggle-slides (e.g. SandboxCharacter_Mover C); prevent trailing slide Released from re-toggling Crouch.
        held_toggles.discard("slide")
    spec = adapter.get(intent)
    if spec is None:
        return []
    if isinstance(spec, str):
        return [("key", (spec, action))]

    key = spec["key"]
    mode = spec.get("mode", "hold")
    if mode == "toggle":
        # Logical Pressed turns toggle ON if not active; logical Released turns toggle OFF if active.
        if action == "Pressed" and intent not in held_toggles:
            held_toggles.add(intent)
            return [("key", (key, "Pressed")), ("key", (key, "Released"))]
        if action == "Released" and intent in held_toggles:
            held_toggles.discard(intent)
            return [("key", (key, "Pressed")), ("key", (key, "Released"))]
        return []
    # "hold" or "tap"
    return [("key", (key, action))]
