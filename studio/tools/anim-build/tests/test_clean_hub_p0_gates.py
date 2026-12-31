"""Offline unit & baseline tests for clean_hub Gate P0-G26 (S05b) & Gate P0-G27 / S11 crouch posture (0 UE)."""
from __future__ import annotations

import copy
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLEAN_HUB_DIR = ROOT / "build" / "clean_hub"
sys.path.insert(0, str(CLEAN_HUB_DIR))

import ab_parity_all_frame as apaf  # noqa: E402
import anim_parity_scenarios as scen_lib  # noqa: E402

ROUND_A_DIR = Path(r"D:\AnmationBP\AnimDistillCleanHub\Saved\AnimLoco\round_a")


def _rot_z_quat(deg: float) -> list[float]:
    rad = math.radians(deg) * 0.5
    return [0.0, 0.0, math.sin(rad), math.cos(rad)]


def _make_frame(
    t: float,
    *,
    crouched: bool = False,
    pel_z: float = 92.0,
    cap_hh: float = 86.0,
    ov: int = 0,
    bone_deg: float = 0.0,
    prop_mesh: str = "",
    attach_socket: str = "",
    grip_err: float | None = None,
    enable_hand_ik_l: float | None = None,
    hand_r_loc: list[float] | None = None,
) -> dict:
    return {
        "t": round(float(t), 4),
        "capsule": {
            "loc": [0.0, 0.0, float(cap_hh)],
            "rot": [0.0, 0.0, 0.0],
            "vel": [0.0, 0.0, 0.0],
            "spd2": 0.0,
            "spd3": 0.0,
            "cap_hh": float(cap_hh),
            "cap_r": 34.0,
            "movement_mode": "MOVE_Walking",
            "bIsCrouched": bool(crouched),
            "bIsFalling": False,
            "bIsSwimming": False,
        },
        "camera": {
            "control_rot": [0.0, 0.0, 0.0],
            "active_cam_loc": [-200.0, 0.0, 140.0],
            "active_cam_rot": [0.0, 0.0, 0.0],
            "fov": 90.0,
            "boom_len": 250.0,
        },
        "anim_state": {
            "overlay_index": int(ov),
            "grip_err_cm": grip_err,
            "enable_hand_ik_l": enable_hand_ik_l,
            "held_prop": (
                {
                    "prop_mesh": prop_mesh,
                    "attach_socket": attach_socket,
                    "attach_bone": attach_socket,
                    "world_loc": [0.0, 25.0, float(pel_z)],
                    "hand_rel_loc": [5.0, 0.0, 0.0],
                    "hand_rel_quat": [0.0, 0.0, 0.0, 1.0],
                }
                if prop_mesh
                else {}
            ),
        },
        "bones_comp": {
            "root": {"loc": [0.0, 0.0, 0.0], "rot_quat": [0.0, 0.0, 0.0, 1.0]},
            "pelvis": {"loc": [0.0, 0.0, float(pel_z)], "rot_quat": _rot_z_quat(bone_deg)},
            "hand_l": {"loc": [20.0, 20.0, float(pel_z) + 10.0], "rot_quat": _rot_z_quat(bone_deg)},
            "lowerarm_l": {"loc": [15.0, 10.0, float(pel_z) + 15.0], "rot_quat": _rot_z_quat(bone_deg)},
            "upperarm_l": {"loc": [10.0, 0.0, float(pel_z) + 30.0], "rot_quat": _rot_z_quat(bone_deg)},
            "hand_r": {"loc": list(hand_r_loc or [-20.0, 20.0, float(pel_z) + 10.0]), "rot_quat": [0.0, 0.0, 0.0, 1.0]},
            "head": {"loc": [0.0, 0.0, float(pel_z) + 70.0], "rot_quat": [0.0, 0.0, 0.0, 1.0]},
            "thigh_l": {"loc": [10.0, 0.0, float(pel_z) - 5.0], "rot_quat": [0.0, 0.0, 0.0, 1.0]},
            "calf_l": {"loc": [10.0, 0.0, 40.0], "rot_quat": [0.0, 0.0, 0.0, 1.0]},
            "foot_l": {"loc": [10.0, 0.0, 12.0], "rot_quat": [0.0, 0.0, 0.0, 1.0]},
            "thigh_r": {"loc": [-10.0, 0.0, float(pel_z) - 5.0], "rot_quat": [0.0, 0.0, 0.0, 1.0]},
            "calf_r": {"loc": [-10.0, 0.0, 40.0], "rot_quat": [0.0, 0.0, 0.0, 1.0]},
            "foot_r": {"loc": [-10.0, 0.0, 12.0], "rot_quat": [0.0, 0.0, 0.0, 1.0]},
        },
        "bones_world": {
            "pelvis": [0.0, 0.0, float(pel_z)],
            "foot_l": [10.0, 0.0, 12.0],
            "foot_r": [-10.0, 0.0, 12.0],
        },
        "collision_audit": {},
    }


def _synth_s05b_frames(dt: float, snap_one_frame: bool = False) -> list[dict]:
    trs = [
        (0.50, True),
        (1.60, False),
        (3.00, True),
        (4.10, False),
    ]
    frames: list[dict] = []
    t = 0.0
    while t <= 5.0 + 1e-6:
        crouched = False
        pel_z = 92.0
        bone_deg = 0.0
        for t_cmd, to_c in trs:
            if t >= t_cmd:
                dur = 0.02 if snap_one_frame else 0.30
                alpha = min(1.0, max(0.0, (t - t_cmd) / dur))
                if to_c:
                    crouched = alpha >= 0.5
                    pel_z = 92.0 - 42.0 * alpha
                    bone_deg = 68.0 * (1.0 if snap_one_frame and alpha > 0.0 else alpha)
                else:
                    crouched = alpha < 0.5
                    pel_z = 50.0 + 42.0 * alpha
                    bone_deg = 68.0 * (0.0 if snap_one_frame and alpha > 0.0 else (1.0 - alpha))
        frames.append(_make_frame(t, crouched=crouched, pel_z=pel_z, cap_hh=(55.0 if crouched else 86.0), bone_deg=bone_deg))
        t += dt
    return frames


def _dummy_sites() -> dict:
    return defaultdict(
        lambda: {
            "loc": [0.0, 0.0, 88.0],
            "yaw": 0.0,
            "height": 100.0,
            "top_z": 100.0,
            "aabb": {"min": [-50.0, -50.0, 0.0], "max": [50.0, 50.0, 100.0]},
        }
    )


def _synth_s11_als_frames(*, upright_crouch: bool = False, missing_barrel: bool = False, rifle_grip: float = 0.5, bow_hand_r_offset: float = 0.0) -> tuple[list[dict], dict]:
    scen = next(s for s in scen_lib.build_s01_to_s11_scenarios("Human", "ALS", _dummy_sites()) if s["id"].startswith("S11_"))
    ov_props = {
        5: ("M4A1", "hand_r", rifle_grip, 1.0),
        6: ("M9", "hand_r", 45.0, 0.0),
        7: ("M9", "hand_r", 0.9, 1.0),
        8: ("Bow", "hand_l", None, 0.0),
        9: ("Torch", "hand_l", None, 0.0),
        10: ("Binoculars", "hand_r", None, 1.0),
        11: ("Box", "hand_r", None, 1.0),
        12: ("" if missing_barrel else "Barrel", "" if missing_barrel else "hand_r", None, 0.0),
    }
    frames: list[dict] = []
    dt = 0.030
    t = 0.0
    while t <= 6.60 + 1e-6:
        if t < 4.45:
            ov = min(11, int(t / 0.38))
        else:
            ov = 12
        crouched = 4.92 <= t <= 6.45
        if crouched:
            if upright_crouch:
                pel_z = 92.0
            else:
                alpha = min(1.0, (t - 4.92) / 0.35)
                pel_z = 92.0 - 50.0 * alpha
        else:
            pel_z = 92.0
        pm, ps, ge, eh = ov_props.get(ov, ("", "", None, 0.0))
        hr_loc = [-20.0 + (bow_hand_r_offset if ov == 8 else 0.0), 20.0, pel_z + 10.0]
        frames.append(
            _make_frame(
                t,
                crouched=crouched,
                pel_z=pel_z,
                cap_hh=(55.0 if crouched else 86.0),
                ov=ov,
                prop_mesh=pm,
                attach_socket=ps,
                grip_err=ge,
                enable_hand_ik_l=eh,
                hand_r_loc=hr_loc,
            )
        )
        t += dt
    return frames, scen


class TestCleanHubP0Gates(unittest.TestCase):
    def test_p0_g26_dt_normalized_across_65hz_and_32hz(self) -> None:
        fa_65 = _synth_s05b_frames(0.015, snap_one_frame=False)
        fb_32 = _synth_s05b_frames(0.031, snap_one_frame=False)
        st_a = apaf._measure_p0_26_stance_transition(fa_65, 0.50, True)
        st_b = apaf._measure_p0_26_stance_transition(fb_32, 0.50, True)
        self.assertTrue(st_a["detected"] and st_b["detected"])
        self.assertLess(abs(st_a["max_bone_jump_deg"] - st_b["max_bone_jump_deg"]), 3.0)
        self.assertLess(abs(st_a["max_pel_dz_cm"] - st_b["max_pel_dz_cm"]), 1.5)

        scen = next(s for s in scen_lib.build_s01_to_s11_scenarios("Human", "GASP", _dummy_sites()) if s["id"].startswith("S05b_"))
        res_sa = apaf.evaluate_single_scenario("Human", "GASP", scen, fb_32)
        g26_sa = next(c for c in res_sa["checks"] if c["check"] == "gate_p0_g26_stand_crouch_transition_standalone")
        self.assertTrue(g26_sa["pass"], g26_sa["detail"])

    def test_p0_g26_rejects_one_frame_snap(self) -> None:
        fb_snap = _synth_s05b_frames(0.031, snap_one_frame=True)
        scen = next(s for s in scen_lib.build_s01_to_s11_scenarios("Human", "GASP", _dummy_sites()) if s["id"].startswith("S05b_"))
        res_snap = apaf.evaluate_single_scenario("Human", "GASP", scen, fb_snap)
        g26_sa = next(c for c in res_snap["checks"] if c["check"] == "gate_p0_g26_stand_crouch_transition_standalone")
        self.assertFalse(g26_sa["pass"], g26_sa["detail"])

    def test_p0_g26_real_round_a_baselines_pass_standalone(self) -> None:
        for arch, fn in [("GASP", "round_a_Human_GASP.json"), ("ALS-GASP", "round_a_Human_ALS-GASP.json")]:
            p = ROUND_A_DIR / fn
            if not p.exists():
                continue
            data = json.loads(p.read_text(encoding="utf-8"))
            sc = next(s for s in data["scenarios"] if str((s.get("scenario") or {}).get("id") or "").startswith("S05b_"))
            res = apaf.evaluate_single_scenario("Human", arch, sc["scenario"], sc["frames"])
            g26 = next(c for c in res["checks"] if c["check"] == "gate_p0_g26_stand_crouch_transition_standalone")
            self.assertTrue(g26["pass"], f"{arch}: {g26['detail']}")
            ab = apaf.compare_human_ab({"scenarios": [sc]}, {"scenarios": [sc]}, f"Human_{arch}")
            g26_ab = next(c for c in ab["scenarios"][sc["scenario"]["id"]]["checks"] if c["check"] == "gate_p0_g26_bidirectional_stand_crouch")
            self.assertTrue(g26_ab["pass"], f"{arch} AB: {g26_ab['detail']}")

    def test_p0_g27_barrel_static_mesh_and_ik_failures(self) -> None:
        fa, scen = _synth_s11_als_frames()
        fb_ok = copy.deepcopy(fa)
        chk_ok = apaf._evaluate_p0_27_als_s11(fa, fb_ok, scen)
        self.assertTrue(chk_ok["pass"], chk_ok["detail"])
        self.assertIn("12", chk_ok["detail"])

        fb_nobarrel, _ = _synth_s11_als_frames(missing_barrel=True)
        chk_nb = apaf._evaluate_p0_27_als_s11(fa, fb_nobarrel, scen)
        self.assertFalse(chk_nb["pass"], chk_nb["detail"])
        self.assertIn("ov12(Barrel):missing_prop", chk_nb["detail"])

        fb_badrifle, _ = _synth_s11_als_frames(rifle_grip=4.5)
        chk_br = apaf._evaluate_p0_27_als_s11(fa, fb_badrifle, scen)
        self.assertFalse(chk_br["pass"], chk_br["detail"])
        self.assertIn("ov5(Rifle)", chk_br["detail"])

        fb_badbow, _ = _synth_s11_als_frames(bow_hand_r_offset=5.0)
        chk_bb = apaf._evaluate_p0_27_als_s11(fa, fb_badbow, scen)
        self.assertFalse(chk_bb["pass"], chk_bb["detail"])

        # Unblended ov=5 switch transient (enable_hand_ik_l=0.005) must not pollute steady-state left_hand_grip_ik_le_1_5cm
        fb_only_transient = copy.deepcopy(fa)
        ov5_idxs = [idx for idx, f in enumerate(fb_only_transient) if f["anim_state"]["overlay_index"] == 5]
        for idx in ov5_idxs:
            fb_only_transient[idx]["anim_state"]["enable_hand_ik_l"] = 0.005
            fb_only_transient[idx]["anim_state"]["grip_err_cm"] = 24.9
        res_tr = apaf.evaluate_single_scenario("Human", "ALS", scen, fb_only_transient)
        chk_ik_tr = next(c for c in res_tr["checks"] if c["check"] == "left_hand_grip_ik_le_1_5cm")
        self.assertFalse(chk_ik_tr["pass"])
        self.assertEqual(chk_ik_tr["detail"], "0_grip_ik_samples")

    def test_s11_upright_crouch_caught_everywhere(self) -> None:
        fa, scen = _synth_s11_als_frames(upright_crouch=False)
        fb_upright, _ = _synth_s11_als_frames(upright_crouch=True)

        sa_ok = apaf.evaluate_single_scenario("Human", "ALS", scen, fa)
        sa_bad = apaf.evaluate_single_scenario("Human", "ALS", scen, fb_upright)
        self.assertTrue(next(c for c in sa_ok["checks"] if c["check"] == "s11_crouch_aim_posture_ok")["pass"])
        c_bad = next(c for c in sa_bad["checks"] if c["check"] == "s11_crouch_aim_posture_ok")
        self.assertFalse(c_bad["pass"], c_bad["detail"])

        chk_g27 = apaf._evaluate_p0_27_als_s11(fa, fb_upright, scen)
        self.assertFalse(chk_g27["pass"], chk_g27["detail"])

        ab_rep = apaf.compare_human_ab(
            {"scenarios": [{"scenario": scen, "frames": fa}]},
            {"scenarios": [{"scenario": scen, "frames": fb_upright}]},
            "Human_ALS",
        )
        ab_c = next(c for c in ab_rep["scenarios"][scen["id"]]["checks"] if c["check"] == "ab_s11_crouch_aim_posture_parity")
        self.assertFalse(ab_c["pass"], ab_c["detail"])

    def test_s11_real_round_a_crouch_posture_passes(self) -> None:
        for arch, fn in [("ALS", "round_a_Human_ALS.json"), ("ALS-GASP", "round_a_Human_ALS-GASP.json")]:
            p = ROUND_A_DIR / fn
            if not p.exists():
                continue
            data = json.loads(p.read_text(encoding="utf-8"))
            sc = next(s for s in data["scenarios"] if str((s.get("scenario") or {}).get("id") or "").startswith("S11_"))
            res = apaf.evaluate_single_scenario("Human", arch, sc["scenario"], sc["frames"])
            c_post = next(c for c in res["checks"] if c["check"] == "s11_crouch_aim_posture_ok")
            self.assertTrue(c_post["pass"], f"{arch}: {c_post['detail']}")

    @staticmethod
    def _synth_s03d_frames(
        *,
        thrash_mm: bool = False,
        pel_squat_drop: bool = False,
        leg_spike: bool = False,
        ori_twist_deg: float = 0.0,
    ) -> tuple[list[dict], dict]:
        scen = next(s for s in scen_lib.build_s01_to_s11_scenarios("Human", "GASP", _dummy_sites()) if s["id"].startswith("S03d_"))
        frames: list[dict] = []
        dt = 0.030
        t = 0.0
        idx = 0
        while t <= 10.40 + 1e-6:
            is_walk = t <= 4.90
            spd2 = 165.0 if is_walk else 480.0
            db_n = "PSD_Walk_Loops" if is_walk else "PSD_Run_Loops"
            seq_n = "M_Neutral_Walk_F_Loop" if is_walk else "M_Neutral_Run_F_Loop"
            if thrash_mm and (idx % 2 == 1):
                db_n = "PSD_Pivots"
                seq_n = "M_Neutral_Run_Pivot_180"
            pel_z = 92.0
            if pel_squat_drop and 6.00 <= t <= 6.30:
                pel_z = 72.0  # sudden 20cm squat drop
            leg_deg = 12.0 * math.sin(t * 4.0)
            if leg_spike and abs(t - 6.21) < 0.02:
                leg_deg += 42.0
            f = _make_frame(t, pel_z=pel_z, bone_deg=ori_twist_deg)
            f["capsule"]["spd2"] = spd2
            f["capsule"]["vel"] = [spd2, 0.0, 0.0]
            f["anim_state"]["active_db"] = db_n
            f["anim_state"]["active_seq"] = seq_n
            f["bones_comp"]["thigh_l"]["rot_quat"] = _rot_z_quat(leg_deg)
            f["bones_comp"]["calf_l"]["rot_quat"] = _rot_z_quat(-leg_deg * 0.5)
            f["bones_comp"]["foot_l"]["rot_quat"] = _rot_z_quat(leg_deg * 0.25)
            if ori_twist_deg:
                f["bones_comp"]["root"]["rot_quat"] = [0.0, 0.0, 0.0, 1.0]
                f["bones_comp"]["pelvis"]["rot_quat"] = _rot_z_quat(ori_twist_deg)
            frames.append(f)
            t += dt
            idx += 1
        return frames, scen

    @staticmethod
    def _synth_s10_als_exit_frames(*, snap_exit: bool = False) -> tuple[list[dict], dict]:
        scen = next(s for s in scen_lib.build_s01_to_s11_scenarios("Human", "ALS", _dummy_sites()) if s["id"].startswith("S10_Slide_"))
        frames: list[dict] = []
        dt = 0.030
        t = 0.0
        while t <= 2.95 + 1e-6:
            in_slide = 0.70 <= t < 1.95
            if in_slide:
                sliding = True
                hh = 46.0
                pel_z = 52.0
                mesh_z = -46.0
                bdeg = 25.0
            elif 1.95 <= t < (1.96 if snap_exit else 2.15):
                sliding = False
                alpha = 1.0 if snap_exit else min(1.0, (t - 1.95) / 0.20)
                hh = 46.0 + 44.0 * alpha
                pel_z = 52.0 + 40.0 * alpha
                mesh_z = -46.0 - 44.0 * alpha
                bdeg = 25.0 * (1.0 - alpha)
            else:
                sliding = False
                hh = 90.0
                pel_z = 92.0
                mesh_z = -90.0
                bdeg = 0.0
            f = _make_frame(t, pel_z=pel_z, cap_hh=hh, bone_deg=bdeg)
            f["capsule"]["spd2"] = 500.0 if t <= 2.25 else 0.0
            f["anim_state"]["bIsSliding"] = sliding
            f["anim_state"]["mesh_rel_z"] = round(mesh_z, 2)
            f["bones_world"]["foot_l"][2] = 12.0
            f["bones_world"]["foot_r"][2] = 12.0
            frames.append(f)
            t += dt
        return frames, scen

    @staticmethod
    def _synth_slide_cancel_frames(*, launch_jump: bool = False, smooth_exit: bool = True, pre_cancel_drop: bool = False, exit_step_deg: float = 22.0, bone_snap_exit: bool = False) -> tuple[list[dict], dict]:
        scen = next(s for s in scen_lib.build_s01_to_s11_scenarios("Human", "GASP", _dummy_sites()) if s["id"].startswith("S10_SlideCancel"))
        frames: list[dict] = []
        dt = 0.030
        t = 0.0
        while t <= 2.55 + 1e-6:
            in_slide = 0.68 <= t < 0.95
            if in_slide:
                sliding = True
                hh = 48.0
                if pre_cancel_drop:
                    # Simulate steep Slide_Into entry drop right before t_cancel=0.95 (must NOT taint post-cancel exit_pel_dz30)
                    pel_z = 92.0 - 44.0 * min(1.0, max(0.0, (t - 0.85) / 0.09))
                else:
                    pel_z = 54.0
                mesh_z = -48.0
                bdeg = float(exit_step_deg)
            elif 0.95 <= t < (1.16 if smooth_exit else 0.96):
                sliding = False
                alpha = min(1.0, (t - 0.95) / 0.18) if smooth_exit else 1.0
                pel0 = 48.0 if pre_cancel_drop else 54.0
                hh = (63.0 if bone_snap_exit else 48.0) + (25.0 if bone_snap_exit else 40.0) * alpha
                pel_z = pel0 + (92.0 - pel0) * alpha
                mesh_z = -hh
                bdeg = 0.0 if bone_snap_exit else (float(exit_step_deg) * (1.0 - alpha))
            else:
                sliding = False
                hh = 88.0
                pel_z = 92.0
                mesh_z = -88.0
                bdeg = 0.0
            falling = bool(launch_jump and 0.98 <= t <= 1.45)
            vz = 420.0 if (launch_jump and 0.98 <= t <= 1.12) else 0.0
            f = _make_frame(t, pel_z=pel_z, cap_hh=hh, bone_deg=bdeg)
            f["capsule"]["spd2"] = 500.0 if t <= 2.10 else 0.0
            f["capsule"]["vel"] = [f["capsule"]["spd2"], 0.0, vz]
            f["capsule"]["bIsFalling"] = falling
            f["capsule"]["movement_mode"] = "MOVE_Falling" if falling else ("MOVE_Sliding" if sliding else "MOVE_Walking")
            f["anim_state"]["bIsSliding"] = sliding
            f["anim_state"]["mesh_rel_z"] = round(mesh_z, 2)
            f["anim_state"]["active_db"] = "PSD_Jumps" if falling else ("PSD_Slides" if sliding else "PSD_Run_Loops")
            f["anim_state"]["active_seq"] = "M_Neutral_Jump_Start" if falling else ("M_Neutral_Slide_Loop" if sliding else "M_Neutral_Run_F_Loop")
            frames.append(f)
            t += dt
        return frames, scen

    def test_p0_g28_g31_s03d_mouse_sway_stability(self) -> None:
        self.assertIn("S03d_", [pfx for pfx, _ in apaf.MULTIVIEW_SCENARIO_SCHEDULE])
        gasp_ids = [s["id"] for s in scen_lib.build_s01_to_s11_scenarios("Human", "GASP", _dummy_sites())]
        hyb_ids = [s["id"] for s in scen_lib.build_s01_to_s11_scenarios("Human", "ALS-GASP", _dummy_sites())]
        als_ids = [s["id"] for s in scen_lib.build_s01_to_s11_scenarios("Human", "ALS", _dummy_sites())]
        self.assertIn("S03d_Mouse_Sway_Small_And_Large", gasp_ids)
        self.assertIn("S03d_Mouse_Sway_Small_And_Large", hyb_ids)
        self.assertNotIn("S03d_Mouse_Sway_Small_And_Large", als_ids)

        fa, scen = self._synth_s03d_frames()
        sa_ok = apaf.evaluate_single_scenario("Human", "GASP", scen, fa)
        self.assertTrue(next(c for c in sa_ok["checks"] if c["check"] == "gate_p0_g28_g31_mouse_sway_stability_standalone")["pass"])
        ab_ok = apaf.compare_human_ab({"scenarios": [{"scenario": scen, "frames": fa}]}, {"scenarios": [{"scenario": scen, "frames": copy.deepcopy(fa)}]}, "Human_GASP")
        self.assertTrue(next(c for c in ab_ok["scenarios"][scen["id"]]["checks"] if c["check"] == "gate_p0_g28_g31_mouse_sway_stability")["pass"])

        for kwargs in (
            {"thrash_mm": True},
            {"pel_squat_drop": True},
            {"leg_spike": True},
            {"ori_twist_deg": 18.0},
        ):
            fb_bad, _ = self._synth_s03d_frames(**kwargs)
            ab_bad = apaf.compare_human_ab({"scenarios": [{"scenario": scen, "frames": fa}]}, {"scenarios": [{"scenario": scen, "frames": fb_bad}]}, "Human_GASP")
            chk = next(c for c in ab_bad["scenarios"][scen["id"]]["checks"] if c["check"] == "gate_p0_g28_g31_mouse_sway_stability")
            self.assertFalse(chk["pass"], f"Expected failure for {kwargs}, got {chk['detail']}")

    def test_p0_g28_g31_real_round_a_s03d_baselines_pass(self) -> None:
        for arch, fn in [("GASP", "round_a_Human_GASP.json"), ("ALS-GASP", "round_a_Human_ALS-GASP.json")]:
            p = ROUND_A_DIR / fn
            if not p.exists():
                continue
            data = json.loads(p.read_text(encoding="utf-8"))
            sc = next((s for s in data["scenarios"] if (s.get("scenario") or {}).get("id") == "S03d_Mouse_Sway_Small_And_Large"), None)
            self.assertIsNotNone(sc, f"Missing S03d in {fn}")
            res = apaf.evaluate_single_scenario("Human", arch, sc["scenario"], sc["frames"])
            chk = next(c for c in res["checks"] if c["check"] == "gate_p0_g28_g31_mouse_sway_stability_standalone")
            self.assertTrue(chk["pass"], f"{arch}: {chk['detail']}")
            ab = apaf.compare_human_ab({"scenarios": [sc]}, {"scenarios": [sc]}, f"Human_{arch}")
            chk_ab = next(c for c in ab["scenarios"][sc["scenario"]["id"]]["checks"] if c["check"] == "gate_p0_g28_g31_mouse_sway_stability")
            self.assertTrue(chk_ab["pass"], f"{arch} AB: {chk_ab['detail']}")

    def test_p0_g29_als_slide_exit_smoothness(self) -> None:
        fs_ok, scen = self._synth_s10_als_exit_frames(snap_exit=False)
        res_ok = apaf.evaluate_single_scenario("Human", "ALS", scen, fs_ok)
        chk_ok = next(c for c in res_ok["checks"] if c["check"] == "gate_p0_g29_als_slide_exit_smoothness")
        self.assertTrue(chk_ok["pass"], chk_ok["detail"])

        fs_snap, _ = self._synth_s10_als_exit_frames(snap_exit=True)
        res_snap = apaf.evaluate_single_scenario("Human", "ALS", scen, fs_snap)
        chk_snap = next(c for c in res_snap["checks"] if c["check"] == "gate_p0_g29_als_slide_exit_smoothness")
        self.assertFalse(chk_snap["pass"], chk_snap["detail"])

    def test_p0_g30_slide_cancel_to_stand_no_jump_and_no_g23(self) -> None:
        fa_ok, scen = self._synth_slide_cancel_frames(launch_jump=False, smooth_exit=True)
        fb_ok = copy.deepcopy(fa_ok)
        sa_ok = apaf.evaluate_single_scenario("Human", "GASP", scen, fb_ok)
        self.assertFalse(any(c["check"] == "gate_p0_g23_moving_jump_no_air_walk" for c in sa_ok["checks"]))
        self.assertTrue(next(c for c in sa_ok["checks"] if c["check"] == "gate_p0_g30_slide_cancel_to_stand")["pass"])
        self.assertTrue(next(c for c in sa_ok["checks"] if c["check"] == "gate_p0_g15_slide_cancel_jump")["pass"])

        ab_ok = apaf.compare_human_ab({"scenarios": [{"scenario": scen, "frames": fa_ok}]}, {"scenarios": [{"scenario": scen, "frames": fb_ok}]}, "Human_GASP")
        sc_rep = ab_ok["scenarios"][scen["id"]]
        self.assertFalse(sc_rep["paired_metrics"].get("s10_pre_jump_only", False))
        self.assertTrue(next(c for c in sc_rep["checks"] if c["check"] == "gate_p0_g30_ab_slide_cancel_to_stand")["pass"])
        self.assertTrue(next(c for c in sc_rep["checks"] if c["check"] == "gate_p0_g15_ab_slide_cancel_parity")["pass"])

        fb_jump, _ = self._synth_slide_cancel_frames(launch_jump=True, smooth_exit=True)
        sa_bad = apaf.evaluate_single_scenario("Human", "GASP", scen, fb_jump)
        self.assertFalse(next(c for c in sa_bad["checks"] if c["check"] == "gate_p0_g30_slide_cancel_to_stand")["pass"])
        self.assertFalse(next(c for c in sa_bad["checks"] if c["check"] == "gate_p0_g15_slide_cancel_jump")["pass"])
        ab_bad = apaf.compare_human_ab({"scenarios": [{"scenario": scen, "frames": fa_ok}]}, {"scenarios": [{"scenario": scen, "frames": fb_jump}]}, "Human_ALS-GASP")
        self.assertFalse(next(c for c in ab_bad["scenarios"][scen["id"]]["checks"] if c["check"] == "gate_p0_g30_ab_slide_cancel_to_stand")["pass"])

        # Pre-cancel Slide_Into pelvis drop (t < 0.95) must NOT taint exit_pel_dz30_cm, and 35-deg Mover-like exit passes GASP/Hybrid but stays blocked for ALS (>30 deg)
        fb_predrop, _ = self._synth_slide_cancel_frames(launch_jump=False, smooth_exit=True, pre_cancel_drop=True, exit_step_deg=35.0, bone_snap_exit=True)
        m_pre = apaf._measure_p0_15_slide_cancel_jump(fb_predrop, t_jump=0.95)
        self.assertLessEqual(m_pre["exit_pel_dz30_cm"], 12.0, f"Pre-cancel drop leaked into exit_pel_dz30: {m_pre}")
        sa_gasp_35 = apaf.evaluate_single_scenario("Human", "GASP", scen, fb_predrop)
        self.assertTrue(next(c for c in sa_gasp_35["checks"] if c["check"] == "gate_p0_g30_slide_cancel_to_stand")["pass"])
        sa_als_35 = apaf.evaluate_single_scenario("Human", "ALS", scen, fb_predrop)
        self.assertFalse(next(c for c in sa_als_35["checks"] if c["check"] == "gate_p0_g30_slide_cancel_to_stand")["pass"])
        ab_gasp_35 = apaf.compare_human_ab({"scenarios": [{"scenario": scen, "frames": fb_predrop}]}, {"scenarios": [{"scenario": scen, "frames": copy.deepcopy(fb_predrop)}]}, "Human_GASP")
        self.assertTrue(next(c for c in ab_gasp_35["scenarios"][scen["id"]]["checks"] if c["check"] == "gate_p0_g30_ab_slide_cancel_to_stand")["pass"])

    def test_generate_final_report_snapshot_v4_vs_full_closure_modes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td)
            al = proj / "Saved" / "AnimLoco"
            pie = al / "pie_matrix"
            build_asset = proj / "Content" / "_AnimBuild" / "BP_Dummy.uasset"
            build_asset.parent.mkdir(parents=True, exist_ok=True)
            build_asset.write_text("uasset", encoding="utf-8")
            os.utime(build_asset, (1000.0, 1000.0))
            pie.mkdir(parents=True, exist_ok=True)

            # Build minimal Snapshot v4 Human-only report artifacts with timestamps > 1000.0
            humans = ("Human_GASP", "Human_ALS", "Human_ALS-GASP")
            sv4_1a = {
                "Human_GASP": [
                    ("S03d_Mouse_Sway_Small_And_Large", "gate_p0_g28_g31_mouse_sway_stability_standalone"),
                    ("S10_SlideCancel_Jump", "gate_p0_g15_slide_cancel_jump"),
                    ("S10_SlideCancel_Jump", "gate_p0_g30_slide_cancel_to_stand"),
                ],
                "Human_ALS": [
                    ("S10_Slide_Under_LowBeam", "gate_p0_g29_als_slide_exit_smoothness"),
                    ("S10_SlideCancel_Jump", "gate_p0_g15_slide_cancel_jump"),
                    ("S10_SlideCancel_Jump", "gate_p0_g30_slide_cancel_to_stand"),
                    ("S02_TurnInPlace_90_180", "turn_yaw_span_gt_60"),
                    ("S02_TurnInPlace_90_180", "turn_end_yaw_le_5deg"),
                    ("S02_TurnInPlace_90_180", "gate_p0_g17_als_turnip_footlock_symmetry_standalone"),
                    ("S03_8Direction_Walk_And_Run_StartsStops", "all_walk_and_8dir_run_heading_le_8deg"),
                    ("S03_8Direction_Walk_And_Run_StartsStops", "stance_skate_le_4cm_s"),
                    ("S03_8Direction_Walk_And_Run_StartsStops", "p0_2_als_foot_progression"),
                    ("S08_Traversal_Vault_1m_Barrier", "p0_13_als_post_vault_leg_recovery"),
                    ("S10b_Slope_Slide_UpDown", "slope_slide_uphill_and_downhill_shrink"),
                    ("S10b_Slope_Slide_UpDown", "gate_p0_g14_slide_floor_z_no_clip"),
                    ("S11_Overlay_Switch_And_LeftHandIK", "s11_all_13_overlays_cycled"),
                    ("S11_Overlay_Switch_And_LeftHandIK", "left_hand_grip_ik_le_1_5cm"),
                    ("S11_Overlay_Switch_And_LeftHandIK", "s11_crouch_aim_posture_ok"),
                    ("S11_Overlay_Switch_And_LeftHandIK", "s11_held_prop_attached"),
                    ("S12_Ragdoll_GetUp", "ragdoll_triggered_settled_and_tracked"),
                    ("S12_Ragdoll_GetUp", "gate_p0_g22_ragdoll_getup_smoothness_standalone"),
                ],
                "Human_ALS-GASP": [
                    ("S03d_Mouse_Sway_Small_And_Large", "gate_p0_g28_g31_mouse_sway_stability_standalone"),
                    ("S10_SlideCancel_Jump", "gate_p0_g15_slide_cancel_jump"),
                    ("S10_SlideCancel_Jump", "gate_p0_g30_slide_cancel_to_stand"),
                ],
            }
            sv4_1b = {
                "Human_GASP": [
                    ("S03d_Mouse_Sway_Small_And_Large", "gate_p0_g28_g31_mouse_sway_stability"),
                    ("S10_SlideCancel_Jump", "gate_p0_g15_ab_slide_cancel_parity"),
                    ("S10_SlideCancel_Jump", "gate_p0_g30_ab_slide_cancel_to_stand"),
                ],
                "Human_ALS": [
                    ("S10_SlideCancel_Jump", "gate_p0_g15_ab_slide_cancel_parity"),
                    ("S10_SlideCancel_Jump", "gate_p0_g30_ab_slide_cancel_to_stand"),
                    ("S02_TurnInPlace_90_180", "gate_p0_g17_als_turnip_footlock_symmetry"),
                    ("S03_8Direction_Walk_And_Run_StartsStops", "p0_2_als_foot_world_rmse_le_5cm"),
                    ("S03_8Direction_Walk_And_Run_StartsStops", "gate_p0_g2_als_leg_jerk_and_height"),
                    ("S09b_Traversal_Mantle_2m", "p0_2_als_traversal_z_and_rate"),
                    ("S09b_Traversal_Mantle_2m", "gate_p0_g18_als_mantle_zero_early_z_float"),
                    ("S10b_Slope_Slide_UpDown", "gate_p0_g24_als_slide_pose_and_slope_pitch"),
                    ("S11_Overlay_Switch_And_LeftHandIK", "gate_p0_g27_als_overlay_ik_and_pose"),
                    ("S11_Overlay_Switch_And_LeftHandIK", "ab_s11_crouch_aim_posture_parity"),
                    ("S12_Ragdoll_GetUp", "gate_p0_g22_ragdoll_getup_smoothness"),
                ],
                "Human_ALS-GASP": [
                    ("S03d_Mouse_Sway_Small_And_Large", "gate_p0_g28_g31_mouse_sway_stability"),
                    ("S10_SlideCancel_Jump", "gate_p0_g15_ab_slide_cancel_parity"),
                    ("S10_SlideCancel_Jump", "gate_p0_g30_ab_slide_cancel_to_stand"),
                ],
            }
            pie_results: dict = {}
            hab_out: dict = {}
            for hk in humans:
                pie_results[hk] = {}
                for sid, cn in sv4_1a[hk]:
                    pie_results[hk].setdefault(sid, {"status": "PASS", "hz": 60.0, "max_spd2": 500, "max_spd3": 500, "checks": []})
                    pie_results[hk][sid]["checks"].append({"check": cn, "pass": True, "detail": "ok"})
                hab_out[hk] = {"status": "PASS", "pass_count": 1, "fail_count": 0, "scenarios": {}}
                for sid, cn in sv4_1b[hk]:
                    hab_out[hk]["scenarios"].setdefault(sid, {"status": "PASS", "checks": [], "paired_metrics": {"n_frames": 10}})
                    hab_out[hk]["scenarios"][sid]["checks"].append({"check": cn, "pass": True, "detail": "ok"})
                (pie / f"telemetry_{hk}.json").write_text("{}", encoding="utf-8")

            (al / "clean_room_purity_pre.json").write_text(json.dumps({"status": "PASS"}), encoding="utf-8")
            (pie / "matrix_pie_report.json").write_text(json.dumps({"ok": True, "only_keys": list(humans), "fail_count": 0, "unverified_count": 0, "not_run_count": 0, "log_audit": {"total_errors": 0}, "results": pie_results}), encoding="utf-8")
            (al / "parity_all_frame_report.json").write_text(json.dumps({"status": "PASS", "human_ab_parity": hab_out}), encoding="utf-8")
            (al / "final_audit_gates23.json").write_text(json.dumps({"status": "PASS", "forbidden_hotkeys": {"violation_count": 0}, "zero_crutches": {"animbuild_graph_nodes": 0, "anim_build_layering_nodes": 0, "violation_count": 0}, "compile_sweep": {"error_count": 0, "compiled_count": 50}, "dependency_firewall": {"status": "PASS"}}), encoding="utf-8")
            (al / "cold_boot_audit.json").write_text(json.dumps({"status": "PASS", "counts": {"load_errors": 0, "blueprint_failed_to_compile": 0, "log_blueprint_error": 0}}), encoding="utf-8")

            script = CLEAN_HUB_DIR / "generate_final_report.py"
            r_sv4 = subprocess.run([sys.executable, str(script), "--project-dir", str(proj), "--mode", "snapshot-v4", "--doctor-rc", "0"], capture_output=True, text=True)
            self.assertEqual(r_sv4.returncode, 0, r_sv4.stdout + r_sv4.stderr)
            self.assertTrue((al / "snapshot_v4_verification_report.json").is_file())
            self.assertTrue((al / "snapshot_v4_verification_report.md").is_file())

            # Full-closure mode MUST still fail on partial only_keys / missing Dog & Fish
            r_full = subprocess.run([sys.executable, str(script), "--project-dir", str(proj), "--mode", "full-closure", "--doctor-rc", "0"], capture_output=True, text=True)
            self.assertNotEqual(r_full.returncode, 0)
            full_json = json.loads((al / "final_clean_hub_verification_report.json").read_text(encoding="utf-8"))
            self.assertEqual(full_json["single_build_provenance"]["status"], "FAIL")


if __name__ == "__main__":
    unittest.main(verbosity=2)
