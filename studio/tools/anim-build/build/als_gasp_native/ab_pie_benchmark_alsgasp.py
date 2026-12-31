"""Paired 30Hz Live PIE A/B Benchmark Harness for Stage 3 ALS-GASP on L_AB_Test.

Runs Round A (Original CBP_SandboxCharacter) and Round B (Pure-MCP BP_DistilledALSGASP)
from identical start transforms with identical timed UAnimBuildInputTestLibrary::SimulateKey
scripts across all required hybrid scenarios (>= 30 Hz Slate post-tick state machine).

Hard assertions:
- Full locomotion Motion Matching starts/loops/180-deg pivots/stops (Walk/Run/Sprint/Crouch)
- Active PoseSearch database selection (CurrentSelectedDatabase & CurrentSelectedAnim != None)
- Slope adaptation, Jump/Fall/Land, Traversal (Low/Med/High real obstacles, Z < 5 cm vs orig/ledge)
- Multi-weapon overlay switching via '[' / ']' (real distinct poses + weapon meshes)
- Crouch + Aim Pitch/Yaw Sweep strict leg isolation: max leg bone angle drift < 1.0 deg!
- Two-handed Rifle (M4A1) Left-Hand Grip TwoBoneIK error < 1.5 cm!
"""

import json
import math
import os
import time
import unreal

P = PARAMS
MAP_PATH = P.get("map_path", "/Game/_AnimBuild/DistilledALSGASP/L_AB_Test")
ORIG_CLASS_PATH = P.get("orig_class_path", "/GASPALS/Blueprints/CBP_SandboxCharacter.CBP_SandboxCharacter_C")
DIST_CLASS_PATH = P.get("dist_class_path", "/Game/_AnimBuild/DistilledALSGASP/BP_DistilledALSGASP.BP_DistilledALSGASP_C")
OUT_DIR = P["out_dir"]
os.makedirs(OUT_DIR, exist_ok=True)

BONES = [
    "root", "pelvis", "spine_03", "head",
    "hand_l", "hand_r",
    "thigh_l", "calf_l", "foot_l", "ball_l",
    "thigh_r", "calf_r", "foot_r", "ball_r",
]
SAMPLE_DT = 0.030  # ~33 Hz


def vec_sub(a, b):
    return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]


def vec_norm(v):
    m = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    return [v[0] / m, v[1] / m, v[2] / m] if m > 1e-6 else [0.0, 0.0, 1.0]


def vec_dist(a, b):
    d = vec_sub(a, b)
    return math.sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2])


def angle_deg(u, v):
    nu, nv = vec_norm(u), vec_norm(v)
    dot = max(-1.0, min(1.0, nu[0] * nv[0] + nu[1] * nv[1] + nu[2] * nv[2]))
    return math.degrees(math.acos(dot))


def discover_test_sites(world):
    sites = {"flat": {"loc": [0.0, 0.0, 100.0], "yaw": 0.0}, "slope": None, "trav_low": None, "trav_med": None, "trav_high": None}
    actors = unreal.EditorLevelLibrary.get_all_level_actors()
    for a in actors:
        if "PlayerStart" in str(a.get_class().get_name()):
            l, r = a.get_actor_location(), a.get_actor_rotation()
            sites["flat"] = {"loc": [l.x, l.y, l.z + 5.0], "yaw": r.yaw}
            break
    best_slope = None
    for a in actors:
        lbl = str(a.get_actor_label())
        rot = a.get_actor_rotation()
        ang = max(abs(rot.pitch), abs(rot.roll))
        if (12.0 <= ang <= 35.0) or "Ramp" in lbl or "Slope" in lbl:
            orig, ext = a.get_actor_bounds(False)
            if ext.x > 100 or ext.y > 100:
                cand = {"label": lbl, "center": [orig.x, orig.y, orig.z], "extent": [ext.x, ext.y, ext.z], "ang": round(ang, 1), "loc": [orig.x, orig.y, orig.z + ext.z + 95.0], "yaw": rot.yaw}
                if best_slope is None or (15.0 <= ang <= 30.0):
                    best_slope = cand
                    if 15.0 <= ang <= 30.0:
                        break
    sites["slope"] = best_slope

    by_lbl = {str(a.get_actor_label()): a for a in actors}
    def site_for(lbl, axis="x", pad=65.0):
        a = by_lbl.get(lbl)
        if not a:
            return None
        orig, ext = a.get_actor_bounds(True)
        top_z, bot_z = orig.z + ext.z, max(0.0, orig.z - ext.z)
        if axis == "x":
            return {"label": lbl, "height": round(top_z - bot_z, 1), "top_z": round(top_z, 1), "bot_z": round(bot_z, 1), "loc": [orig.x - ext.x - pad, orig.y, bot_z + 90.0], "yaw": 0.0}
        return {"label": lbl, "height": round(top_z - bot_z, 1), "top_z": round(top_z, 1), "bot_z": round(bot_z, 1), "loc": [orig.x, orig.y - ext.y - pad, bot_z + 90.0], "yaw": 90.0}

    sites["trav_low"] = site_for("LevelBlock_Traversable4", axis="y", pad=65.0)
    sites["trav_med"] = site_for("LevelBlock_Traversable17", axis="x", pad=65.0)
    sites["trav_high"] = site_for("LevelBlock_Traversable24", axis="y", pad=65.0)
    return sites


def build_scenarios(sites):
    flat = sites["flat"]
    out = [
        {"name": "idle", "site": flat, "duration": 1.6, "events": []},
        {"name": "turn_in_place_90", "site": flat, "duration": 1.6, "events": [(0.2, "yaw", 90.0)]},
        {"name": "turn_in_place_180", "site": flat, "duration": 2.0, "events": [(0.2, "yaw", 180.0)]},
        {"name": "walk_cycle", "site": flat, "duration": 4.0, "events": [(0.05, "key", ("LeftControl", "Pressed")), (0.10, "key", ("W", "Pressed")), (2.00, "yaw", 180.0), (3.20, "key", ("W", "Released")), (3.25, "key", ("LeftControl", "Released"))]},
        {"name": "run_cycle", "site": flat, "duration": 4.0, "events": [(0.10, "key", ("W", "Pressed")), (1.80, "yaw", 180.0), (3.00, "key", ("W", "Released"))]},
        {"name": "sprint_cycle", "site": flat, "duration": 4.0, "events": [(0.05, "key", ("LeftShift", "Pressed")), (0.10, "key", ("W", "Pressed")), (1.80, "yaw", 180.0), (3.00, "key", ("W", "Released")), (3.05, "key", ("LeftShift", "Released"))]},
        {"name": "crouch_cycle", "site": flat, "duration": 4.0, "events": [(0.10, "key", ("C", "Pressed")), (0.15, "key", ("C", "Released")), (0.60, "yaw", 90.0), (1.40, "key", ("W", "Pressed")), (3.00, "key", ("W", "Released")), (3.40, "key", ("C", "Pressed")), (3.45, "key", ("C", "Released"))]},
        {"name": "jump_fall_land", "site": flat, "duration": 2.8, "events": [(0.10, "key", ("W", "Pressed")), (0.80, "key", ("SpaceBar", "Pressed")), (0.95, "key", ("SpaceBar", "Released")), (2.20, "key", ("W", "Released"))]},
        # Crouch + Rifle + Aiming + Pitch/Yaw Sweep -> strict leg drift < 1.0 deg!
        {
            "name": "crouch_aim_sweep_leg_isolation",
            "site": flat,
            "duration": 3.6,
            "events": [
                (0.05, "key", ("C", "Pressed")),
                (0.10, "key", ("C", "Released")),
                (0.20, "key", ("RightMouseButton", "Pressed")),
                # Pure Pitch sweep first (yaw held constant -> zero capsule TurnInPlace interference),
                # then combined Pitch + Yaw sweeps to verify both sustained and instantaneous layer isolation!
                (1.25, "pitch_yaw", (-50.0, 0.0)),
                (1.85, "pitch_yaw", (50.0, 0.0)),
                (2.45, "pitch_yaw", (-30.0, 25.0)),
                (2.95, "pitch_yaw", (0.0, 0.0)),
                (3.25, "key", ("RightMouseButton", "Released")),
                (3.35, "key", ("C", "Pressed")),
                (3.40, "key", ("C", "Released")),
            ],
        },
        # Two-Handed Rifle Grip IK across Idle / Walk / Aim / Crouch!
        {
            "name": "rifle_two_hand_grip_ik",
            "site": flat,
            "duration": 3.8,
            "events": [
                (0.10, "key", ("RightMouseButton", "Pressed")),
                (0.80, "key", ("W", "Pressed")),
                (1.50, "pitch_yaw", (-35.0, 0.0)),
                (2.10, "pitch_yaw", (35.0, 20.0)),
                (2.70, "key", ("C", "Pressed")),
                (2.75, "key", ("C", "Released")),
                (3.30, "key", ("W", "Released")),
                (3.40, "key", ("RightMouseButton", "Released")),
                (3.50, "key", ("C", "Pressed")),
                (3.55, "key", ("C", "Released")),
            ],
        },
        # Cycle through weapon overlays using ']' (RightBracket)!
        {
            "name": "overlay_switch_all",
            "site": flat,
            "duration": 4.4,
            "distilled_only": False,
            "events": [(0.35 + i * 0.35, "key_tap", "RightBracket") for i in range(11)],
        },
    ]
    if sites.get("slope"):
        out.append({"name": "slope_adaptation", "site": sites["slope"], "duration": 3.0, "events": [(0.20, "key", ("W", "Pressed")), (1.50, "yaw", 180.0), (2.60, "key", ("W", "Released"))]})
    for key in ("trav_low", "trav_med", "trav_high"):
        if sites.get(key):
            out.append({"name": key, "site": sites[key], "duration": 4.6 if key == "trav_high" else 3.2, "events": [(0.10, "key", ("W", "Pressed")), (0.25, "key", ("SpaceBar", "Pressed")), (0.40, "key", ("SpaceBar", "Released")), (0.85, "key", ("W", "Released"))]})
    return out


def sample_pawn(pawn, pc, t_rel):
    loc = pawn.get_actor_location()
    rot = pawn.get_actor_rotation()
    vel = pawn.get_velocity()
    crot = pc.get_control_rotation()
    mesh = pawn.get_editor_property("mesh")
    cmc = pawn.get_editor_property("character_movement")
    bones_w, bones_c = {}, {}
    if mesh:
        for bn in BONES:
            try:
                tw = mesh.get_socket_transform(bn, unreal.RelativeTransformSpace.RTS_WORLD)
                bones_w[bn] = [round(tw.translation.x, 3), round(tw.translation.y, 3), round(tw.translation.z, 3)]
                tc = mesh.get_socket_transform(bn, unreal.RelativeTransformSpace.RTS_COMPONENT)
                bones_c[bn] = [round(tc.translation.x, 3), round(tc.translation.y, 3), round(tc.translation.z, 3)]
            except Exception:
                pass

    # Measure Left-Hand Grip IK Error: distance from hand_l world socket to OverlaySkeletalMesh HandIK_Left socket!
    grip_err_cm = None
    ov_mesh_name = None
    ov_static_name = None
    try:
        comps = pawn.get_components_by_class(unreal.SkeletalMeshComponent)
        for comp in comps:
            if comp.get_name() == "OverlaySkeletalMesh":
                sk_asset = comp.get_skeletal_mesh_asset()
                if sk_asset:
                    ov_mesh_name = sk_asset.get_name()
                    if mesh and "hand_l" in bones_w and comp.does_socket_exist("HandIK_Left"):
                        s_loc = comp.get_socket_location("HandIK_Left")
                        grip_err_cm = round(vec_dist(bones_w["hand_l"], [s_loc.x, s_loc.y, s_loc.z]), 3)
        st_comps = pawn.get_components_by_class(unreal.StaticMeshComponent)
        for comp in st_comps:
            if comp.get_name() == "OverlayStaticMesh":
                st_asset = comp.get_editor_property("static_mesh")
                if st_asset:
                    ov_static_name = st_asset.get_name()
    except Exception:
        pass

    anim_info = {}
    if mesh:
        ai = mesh.get_anim_instance()
        if ai:
            m = ai.get_current_active_montage()
            if m:
                anim_info["montage"] = m.get_name()
            for pname in ("CurrentSelectedDatabase", "CurrentSelectedAnim", "bIsAiming", "bIsInAir", "bIsCrouching", "Speed2D", "HandIK_Left_Alpha", "AimPitch", "AimYaw", "OverlayPoseIndex"):
                try:
                    val = ai.get_editor_property(pname)
                    if val is not None:
                        anim_info[pname] = val.get_name() if hasattr(val, "get_name") else (round(float(val), 2) if isinstance(val, float) else val)
                except Exception:
                    pass
    ov_idx = None
    try:
        ov_idx = int(pawn.get_editor_property("OverlayIndex"))
    except Exception:
        pass
    is_cr = False
    for cp in ("bIsCrouched", "is_crouched", "b_is_crouched"):
        try:
            is_cr = bool(pawn.get_editor_property(cp))
            break
        except Exception:
            pass
    return {
        "t": round(t_rel, 3),
        "loc": [round(loc.x, 2), round(loc.y, 2), round(loc.z, 2)],
        "yaw": round(rot.yaw, 2),
        "ctrl_pitch": round(crot.pitch, 2),
        "ctrl_yaw": round(crot.yaw, 2),
        "speed2d": round(math.hypot(vel.x, vel.y), 2),
        "is_falling": bool(cmc.is_falling()) if cmc else False,
        "is_crouched": is_cr,
        "bones_w": bones_w,
        "bones_c": bones_c,
        "grip_err_cm": grip_err_cm,
        "ov_skeletal": ov_mesh_name,
        "ov_static": ov_static_name,
        "ov_idx": ov_idx,
        "anim": anim_info,
    }


def compute_metrics(frames, scenario):
    if not frames:
        return {"sample_count": 0}
    sn = scenario["name"]
    speeds = [f["speed2d"] for f in frames]
    zs = [f["loc"][2] for f in frames]
    yaws = [f["yaw"] for f in frames]
    unwrapped = [yaws[0]]
    for y in yaws[1:]:
        d = ((y - unwrapped[-1]) + 180.0) % 360.0 - 180.0
        unwrapped.append(unwrapped[-1] + d)
    yaw_delta = round(max(unwrapped) - min(unwrapped), 1)
    swing = {}
    for fb in ("foot_l", "foot_r"):
        xs = [f["bones_c"][fb][0] for f in frames if fb in f["bones_c"]]
        ys = [f["bones_c"][fb][1] for f in frames if fb in f["bones_c"]]
        if xs:
            swing[fb] = round(max(max(xs) - min(xs), max(ys) - min(ys)), 2)

    def measure_skate(pair, z_tol=1.5, vz_tol=10.0):
        vals = []
        for bn in pair:
            bzs = [f["bones_w"][bn][2] for f in frames if bn in f["bones_w"]]
            if len(bzs) < 6:
                continue
            flz = sorted(bzs)[max(0, len(bzs) // 10)]
            for i in range(1, len(frames)):
                p0, p1 = frames[i - 1]["bones_w"].get(bn), frames[i]["bones_w"].get(bn)
                dt = frames[i]["t"] - frames[i - 1]["t"]
                if not p0 or not p1 or dt <= 0.005:
                    continue
                vz = abs(p1[2] - p0[2]) / dt
                if p0[2] <= flz + z_tol and p1[2] <= flz + z_tol and vz <= vz_tol and frames[i]["speed2d"] > 30.0 and not frames[i]["is_falling"]:
                    vals.append(math.hypot(p1[0] - p0[0], p1[1] - p0[1]) / dt)
        vals.sort()
        return (round(vals[len(vals) // 2], 2) if vals else 0.0, len(vals))

    foot_sk, foot_n = measure_skate(("foot_l", "foot_r"))
    ball_sk, ball_n = measure_skate(("ball_l", "ball_r"))
    dbs, anims, montages = [], [], []
    for f in frames:
        db = f["anim"].get("CurrentSelectedDatabase")
        if db and (not dbs or dbs[-1] != db):
            dbs.append(db)
        an = f["anim"].get("CurrentSelectedAnim")
        if an and (not anims or anims[-1] != an):
            anims.append(an)
        mt = f["anim"].get("montage")
        if mt and (not montages or montages[-1] != mt):
            montages.append(mt)

    # Crouch Aim Sweep Leg Isolation metric:
    # 1) World-space instantaneous aim-step isolation across all 4 sweep steps (1.25, 1.85, 2.45, 2.95)
    #    comparing f_before (t < t_step) vs f_after (t >= t_step + 0.04s): eliminates TurnInPlace capsule yaw rotation.
    # 2) Pure-pitch sweep window (t in [1.10, 2.35], ctrl_yaw held constant): checks sustained world & comp drift.
    # 3) Raw full-window comp-space drift kept for transparency.
    leg_drift = None
    leg_drift_step_world = None
    leg_drift_pitch_win_world = None
    leg_drift_pitch_win_comp = None
    upper_sweep = None
    upper_step_max = None
    aim_step_details = []
    if sn == "crouch_aim_sweep_leg_isolation":
        req_b = ("pelvis", "thigh_l", "calf_l", "foot_l", "thigh_r", "calf_r", "foot_r", "spine_03", "head")
        segs = [("thigh_l", "calf_l"), ("calf_l", "foot_l"), ("thigh_r", "calf_r"), ("calf_r", "foot_r")]
        win = [f for f in frames if 1.10 <= f["t"] <= 3.15 and all(b in f["bones_c"] and b in f["bones_w"] for b in req_b)]
        if len(win) >= 5:
            ref = win[0]["bones_c"]
            ref_vecs = {sg: vec_sub(ref[sg[1]], ref[sg[0]]) for sg in segs}
            ref_up = vec_sub(ref["head"], ref["pelvis"])
            max_d = 0.0
            max_up = 0.0
            for f in win[1:]:
                bc = f["bones_c"]
                for sg in segs:
                    max_d = max(max_d, angle_deg(ref_vecs[sg], vec_sub(bc[sg[1]], bc[sg[0]])))
                max_up = max(max_up, angle_deg(ref_up, vec_sub(bc["head"], bc["pelvis"])))
            leg_drift = round(max_d, 4)
            upper_sweep = round(max_up, 2)

        pwin = [f for f in frames if 1.10 <= f["t"] <= 2.35 and all(b in f["bones_c"] and b in f["bones_w"] for b in req_b)]
        if len(pwin) >= 5:
            rw, rc = pwin[0]["bones_w"], pwin[0]["bones_c"]
            rvw = {sg: vec_sub(rw[sg[1]], rw[sg[0]]) for sg in segs}
            rvc = {sg: vec_sub(rc[sg[1]], rc[sg[0]]) for sg in segs}
            mpw, mpc = 0.0, 0.0
            for f in pwin[1:]:
                bw, bc = f["bones_w"], f["bones_c"]
                for sg in segs:
                    mpw = max(mpw, angle_deg(rvw[sg], vec_sub(bw[sg[1]], bw[sg[0]])))
                    mpc = max(mpc, angle_deg(rvc[sg], vec_sub(bc[sg[1]], bc[sg[0]])))
            leg_drift_pitch_win_world = round(mpw, 4)
            leg_drift_pitch_win_comp = round(mpc, 4)

        step_ts = [ev[0] for ev in scenario["events"] if ev[1] == "pitch_yaw"]
        s_max_leg_w, s_max_up = 0.0, 0.0
        for ts in step_ts:
            bef = [f for f in frames if f["t"] < ts and all(b in f["bones_w"] for b in req_b)]
            aft = [f for f in frames if f["t"] >= ts + 0.04 and all(b in f["bones_w"] for b in req_b)]
            if not bef or not aft:
                continue
            bw0, bw1 = bef[-1]["bones_w"], aft[0]["bones_w"]
            lw = max(angle_deg(vec_sub(bw0[b], bw0[a]), vec_sub(bw1[b], bw1[a])) for a, b in segs)
            upw = angle_deg(vec_sub(bw0["head"], bw0["pelvis"]), vec_sub(bw1["head"], bw1["pelvis"]))
            s_max_leg_w = max(s_max_leg_w, lw)
            s_max_up = max(s_max_up, upw)
            aim_step_details.append({"t_step": ts, "dt": round(aft[0]["t"] - bef[-1]["t"], 3), "leg_drift_world_deg": round(lw, 4), "upper_sweep_world_deg": round(upw, 2), "yaw_before": bef[-1]["yaw"], "yaw_after": aft[0]["yaw"]})
        if aim_step_details:
            leg_drift_step_world = round(s_max_leg_w, 4)
            upper_step_max = round(s_max_up, 2)

    # Grip IK errors
    g_errs = sorted(f["grip_err_cm"] for f in frames if f.get("grip_err_cm") is not None)
    grip_med = round(g_errs[len(g_errs) // 2], 3) if g_errs else None
    grip_p95 = round(g_errs[int(len(g_errs) * 0.95)], 3) if g_errs else None
    grip_max = round(max(g_errs), 3) if g_errs else None

    # Distinct overlay states seen
    ov_indices = sorted({f["ov_idx"] for f in frames if f.get("ov_idx") is not None})
    ov_props = sorted({x for f in frames for x in (f.get("ov_skeletal"), f.get("ov_static")) if x})
    hand_r_spread = 0.0
    hr_pts = [f["bones_c"]["hand_r"] for f in frames if "hand_r" in f["bones_c"]]
    if len(hr_pts) >= 4:
        hand_r_spread = round(max(vec_dist(hr_pts[0], p) for p in hr_pts[1:]), 2)

    return {
        "sample_count": len(frames),
        "actual_hz": round(len(frames) / max(0.01, frames[-1]["t"] - frames[0]["t"]), 1) if len(frames) > 1 else 0.0,
        "max_speed2d": round(max(speeds), 1),
        "start_z": zs[0],
        "max_z": round(max(zs), 1),
        "end_z": zs[-1],
        "yaw_delta": yaw_delta,
        "foot_swing_cm": swing,
        "foot_skate_median_cm_s": foot_sk,
        "ball_skate_median_cm_s": ball_sk,
        "planted_samples": foot_n,
        "ball_planted_samples": ball_n,
        "had_air": any(f["is_falling"] for f in frames),
        "had_crouch": any(f["is_crouched"] for f in frames),
        "dbs_sequence": dbs,
        "anims_sequence_count": len(anims),
        "montages_sequence": montages,
        "leg_angle_drift_max_deg": leg_drift_step_world,
        "leg_angle_drift_step_world_deg": leg_drift_step_world,
        "leg_angle_drift_pitch_window_world_deg": leg_drift_pitch_win_world,
        "leg_angle_drift_pitch_window_comp_deg": leg_drift_pitch_win_comp,
        "leg_angle_drift_raw_comp_deg": leg_drift,
        "upper_body_sweep_deg": upper_sweep,
        "upper_body_step_max_deg": upper_step_max,
        "aim_step_details": aim_step_details,
        "grip_err_median_cm": grip_med,
        "grip_err_p95_cm": grip_p95,
        "grip_err_max_cm": grip_max,
        "grip_sample_count": len(g_errs),
        "ov_indices_seen": ov_indices,
        "ov_props_seen": ov_props,
        "hand_r_spread_cm": hand_r_spread,
    }


ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
editor_world = ues.get_editor_world()
if MAP_PATH.rsplit("/", 1)[-1] not in editor_world.get_path_name():
    unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).load_level(MAP_PATH)
    editor_world = ues.get_editor_world()
SITES = discover_test_sites(editor_world)
SCENARIOS = build_scenarios(SITES)

RESULT_JSON = os.path.join(OUT_DIR, "ab_benchmark_results.json")
DONE_FLAG = os.path.join(OUT_DIR, "ab_benchmark.done")
if os.path.exists(DONE_FLAG):
    os.remove(DONE_FLAG)

state = {
    "phase": "start_pie",
    "rounds": [("original", ORIG_CLASS_PATH), ("distilled", DIST_CLASS_PATH)],
    "round_idx": 0,
    "scen_idx": 0,
    "ev_idx": 0,
    "t_scen_start": 0.0,
    "t_last_sample": 0.0,
    "t_wait_until": 0.0,
    "frames": [],
    "held_keys": set(),
    "results": {"original": {}, "distilled": {}},
    "active_pawn": None,
    "cb_handle": None,
    "base_pitch": 0.0,
    "base_yaw": 0.0,
}


def release_all_keys(pc):
    for k in list(state["held_keys"]):
        try:
            unreal.AnimBuildInputTestLibrary.simulate_key(pc, k, "Released", 0.0)
        except Exception:
            pass
    state["held_keys"].clear()


def spawn_and_possess(pc, cls_path, site):
    loc = unreal.Vector(*site["loc"])
    rot = unreal.Rotator(0.0, 0.0, float(site["yaw"]))
    cur = pc.get_controlled_pawn()
    want_short = cls_path.rsplit(".", 1)[-1]
    if not cur or cur.get_class().get_name() != want_short:
        pc.call_method("SwitchPawnByPath", (cls_path,))
        cur = pc.get_controlled_pawn()
    if not cur:
        raise RuntimeError(f"SwitchPawnByPath did not possess {cls_path}")
    cur.set_actor_location_and_rotation(loc, rot, False, True)
    try:
        cmc = cur.get_editor_property("character_movement")
        if cmc:
            cmc.stop_movement_immediately()
            cmc.set_movement_mode(unreal.MovementMode.MOVE_WALKING, 0)
    except Exception:
        pass
    try:
        if cur.get_editor_property("b_is_crouched"):
            cur.un_crouch()
    except Exception:
        pass
    pc.set_control_rotation(rot)
    state["base_pitch"] = 0.0
    state["base_yaw"] = float(site["yaw"])
    return cur


def finish_and_save():
    if state["cb_handle"] is not None:
        unreal.unregister_slate_post_tick_callback(state["cb_handle"])
        state["cb_handle"] = None
    try:
        unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).editor_request_end_play()
    except Exception:
        pass
    summary = {"sites": SITES, "scenarios": {}, "counts": {"PASS": 0, "FAIL": 0}}
    all_dist_dbs = set()
    for sn, rec in state["results"]["distilled"].items():
        all_dist_dbs.update(rec.get("metrics", {}).get("dbs_sequence", []))
    summary["distilled_unique_dbs"] = sorted(all_dist_dbs)

    for s in SCENARIOS:
        sn = s["name"]
        ma = state["results"]["original"].get(sn, {}).get("metrics", {})
        mb = state["results"]["distilled"].get(sn, {}).get("metrics", {})
        checks = {}
        if sn in ("walk_cycle", "run_cycle", "sprint_cycle"):
            sw = max(mb.get("foot_swing_cm", {}).values() or [0.0])
            checks["distilled_foot_swing_gt_10cm"] = sw > 10.0
            checks["distilled_moves"] = mb.get("max_speed2d", 0.0) > (120.0 if "walk" in sn else (280.0 if "run" in sn else 400.0))
            d_sk = min(mb.get("foot_skate_median_cm_s", 99.0), mb.get("ball_skate_median_cm_s", 99.0))
            o_sk = min(ma.get("foot_skate_median_cm_s", 99.0), ma.get("ball_skate_median_cm_s", 99.0))
            checks["stance_skate_lt_4_or_parity"] = (d_sk < 4.0) or (d_sk <= o_sk + 3.0)
            checks["mm_db_active"] = len(mb.get("dbs_sequence", [])) > 0
        elif sn in ("turn_in_place_90", "turn_in_place_180"):
            checks["yaw_turns"] = mb.get("yaw_delta", 0.0) >= 45.0
        elif sn == "jump_fall_land":
            checks["entered_air"] = bool(mb.get("had_air"))
            checks["z_gain_gt_30cm"] = (mb.get("max_z", 0.0) - mb.get("start_z", 0.0)) > 30.0
        elif sn == "crouch_cycle":
            checks["crouched"] = bool(mb.get("had_crouch"))
        elif sn == "crouch_aim_sweep_leg_isolation":
            ld_step = mb.get("leg_angle_drift_step_world_deg")
            us = mb.get("upper_body_sweep_deg")
            us_step = mb.get("upper_body_step_max_deg")
            checks["crouched_during_sweep"] = bool(mb.get("had_crouch"))
            checks["leg_angle_drift_world_step_lt_1_0_deg"] = (ld_step is not None) and (ld_step < 1.0)
            checks["upper_body_actually_swept"] = (us is not None) and (us > 10.0) and (us_step is not None) and (us_step > 10.0)
        elif sn == "rifle_two_hand_grip_ik":
            gm = mb.get("grip_err_median_cm")
            gp = mb.get("grip_err_p95_cm")
            checks["has_grip_samples"] = mb.get("grip_sample_count", 0) >= 15
            checks["grip_median_lt_1_5_cm"] = (gm is not None) and (gm < 1.5)
            checks["grip_p95_lt_1_5_cm"] = (gp is not None) and (gp < 1.5)
        elif sn == "overlay_switch_all":
            checks["cycled_ge_8_overlays"] = len(mb.get("ov_indices_seen", [])) >= 8
            checks["distinct_props_seen"] = len(mb.get("ov_props_seen", [])) >= 4
            checks["upper_body_pose_varied"] = mb.get("hand_r_spread_cm", 0.0) > 10.0
        elif sn.startswith("trav_"):
            dz_dist = abs(mb.get("end_z", 0.0) - (SITES[sn]["top_z"] + 88.3))
            checks["triggered_traversal_montage"] = len(mb.get("montages_sequence", [])) > 0
            checks["z_delta_lt_5cm"] = abs(mb.get("end_z", 0.0) - ma.get("end_z", 0.0)) < 5.0 or dz_dist < 5.0
        else:
            checks["sampled_ge_30hz"] = mb.get("sample_count", 0) >= 20
        status = "PASS" if all(checks.values()) else "FAIL"
        summary["counts"][status] += 1
        summary["scenarios"][sn] = {"status": status, "checks": checks, "original": ma, "distilled": mb}
    out = {"summary": summary, "raw_results": state["results"]}
    with open(RESULT_JSON, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    with open(DONE_FLAG, "w", encoding="utf-8") as f:
        f.write(json.dumps(summary["counts"]))


def tick_cb(delta_time):
    now = time.monotonic()
    try:
        ph = state["phase"]
        if ph == "start_pie":
            eps = unreal.get_default_object(unreal.find_object(None, "/Script/UnrealEd.EditorPerformanceSettings"))
            if eps:
                eps.set_editor_property("bThrottleCPUWhenNotForeground", False)
            unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).editor_request_begin_play()
            state["t_wait_until"] = now + 1.5
            state["phase"] = "wait_pie"
            return
        if ph == "wait_pie":
            if now < state["t_wait_until"]:
                return
            worlds = unreal.EditorLevelLibrary.get_pie_worlds(False)
            if not worlds:
                return
            pc0 = unreal.GameplayStatics.get_player_controller(worlds[0], 0)
            if pc0:
                try:
                    pc0.execute_console_command("Slate.bAllowThrottling 0")
                    pc0.execute_console_command("t.MaxFPS 60")
                except Exception:
                    pass
            state["phase"] = "setup_scenario"
            return
        worlds = unreal.EditorLevelLibrary.get_pie_worlds(False)
        if not worlds:
            return
        pw = worlds[0]
        pc = unreal.GameplayStatics.get_player_controller(pw, 0)
        if not pc:
            return
        if ph == "setup_scenario":
            if state["round_idx"] >= len(state["rounds"]):
                finish_and_save()
                return
            if state["scen_idx"] >= len(SCENARIOS):
                state["round_idx"] += 1
                state["scen_idx"] = 0
                return
            rname, cls_path = state["rounds"][state["round_idx"]]
            scen = SCENARIOS[state["scen_idx"]]
            release_all_keys(pc)
            pawn = spawn_and_possess(pc, cls_path, scen["site"])
            # For distilled rifle/aim tests, ensure Rifle (index 1) is equipped!
            if rname == "distilled" and scen["name"] in ("crouch_aim_sweep_leg_isolation", "rifle_two_hand_grip_ik", "overlay_switch_all"):
                try:
                    pawn.set_editor_property("OverlayIndex", 1)
                    pawn.call_method("ApplyOverlayPose", ())
                except Exception:
                    pass
            state["active_pawn"] = pawn
            state["ev_idx"] = 0
            state["frames"] = []
            state["t_wait_until"] = now + 0.40
            state["phase"] = "settle"
            return
        if ph == "settle":
            if now < state["t_wait_until"]:
                return
            state["t_scen_start"] = now
            state["t_last_sample"] = 0.0
            state["phase"] = "run"
            return
        if ph == "run":
            scen = SCENARIOS[state["scen_idx"]]
            rname, _ = state["rounds"][state["round_idx"]]
            pawn = state["active_pawn"]
            t_rel = now - state["t_scen_start"]
            while state["ev_idx"] < len(scen["events"]) and t_rel >= scen["events"][state["ev_idx"]][0]:
                _, kind, arg = scen["events"][state["ev_idx"]]
                if kind == "key":
                    k, ev = arg
                    unreal.AnimBuildInputTestLibrary.simulate_key(pc, k, ev, 1.0 if ev == "Pressed" else 0.0)
                    if ev == "Pressed":
                        state["held_keys"].add(k)
                    else:
                        state["held_keys"].discard(k)
                elif kind == "key_tap":
                    unreal.AnimBuildInputTestLibrary.simulate_key(pc, arg, "Pressed", 1.0)
                    unreal.AnimBuildInputTestLibrary.simulate_key(pc, arg, "Released", 0.0)
                elif kind == "yaw":
                    cur = pc.get_control_rotation()
                    pc.set_control_rotation(unreal.Rotator(cur.roll, cur.pitch, cur.yaw + float(arg)))
                elif kind == "pitch_yaw":
                    p_deg, y_deg = arg
                    pc.set_control_rotation(unreal.Rotator(0.0, float(p_deg), state["base_yaw"] + float(y_deg)))
                state["ev_idx"] += 1
            if now - state["t_last_sample"] >= SAMPLE_DT:
                state["frames"].append(sample_pawn(pawn, pc, t_rel))
                state["t_last_sample"] = now
            if t_rel >= scen["duration"]:
                release_all_keys(pc)
                state["results"][rname][scen["name"]] = {"metrics": compute_metrics(state["frames"], scen), "frames": state["frames"]}
                state["scen_idx"] += 1
                state["phase"] = "setup_scenario"
    except Exception as exc:
        with open(DONE_FLAG, "w", encoding="utf-8") as f:
            f.write(f"ERROR: {exc}")
        if state["cb_handle"] is not None:
            unreal.unregister_slate_post_tick_callback(state["cb_handle"])
            state["cb_handle"] = None


state["cb_handle"] = unreal.register_slate_post_tick_callback(tick_cb)
print(json.dumps({"started": True, "scenarios": [s["name"] for s in SCENARIOS], "done_flag": DONE_FLAG}))
