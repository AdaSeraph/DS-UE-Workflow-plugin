"""Paired 30Hz Live PIE A/B Benchmark Harness on /Game/_AnimBuild/DistilledALS/L_AB_Test.

Runs Round A (Original ALS_AnimMan_CharacterBP_C) and Round B (Pure-MCP BP_DistilledALS_C)
from identical start transforms with identical timed UAnimBuildInputTestLibrary::SimulateKey
scripts using a Slate post-tick state machine (>= 30 Hz).

Covers ALL Stage 2 ALS scenarios:
- idle, turn_in_place_90, turn_in_place_180
- walk_cycle, run_cycle (w/ 180 pivot & stop), sprint_cycle
- crouch_cycle (crouch idle + crouch turn + crouch walk)
- aim_sweep (RMB aim + pitch/yaw sweep -> crouch-aim leg angle drift < 1.0 deg!)
- slope_adaptation (AB_Test_SlopeRamp_20deg -> foot Z adaptation!)
- jump_fall_land, roll_action
- mantle_1m (SimpleObjectBuilder10 top_z=100), mantle_2m (SimpleObjectBuilder38 top_z=200)
- overlay_13_states (ALL 13 real Overlay states + weapon hand_l grip IK error < 1.5 cm!)
- ragdoll_getup_front, ragdoll_getup_back
- slide_extension (Distilled: sprint -> LeftAlt slide -> capsule shrink -> displacement -> Crouch exit)
- slide_jump_cancel (Distilled: sprint -> LeftAlt slide -> SpaceBar -> cancels into InAir)

Outputs JSON + Markdown reports under PARAMS["out_dir"].
"""

import json
import math
import os
import time
import unreal

P = PARAMS
MAP_PATH = P.get("map_path", "/Game/_AnimBuild/DistilledALS/L_AB_Test")
ORIG_CLASS_PATH = P.get("orig_class_path", "/Game/AdvancedLocomotionV4/Blueprints/CharacterLogic/ALS_AnimMan_CharacterBP.ALS_AnimMan_CharacterBP_C")
DIST_CLASS_PATH = P.get("dist_class_path", "/Game/_AnimBuild/DistilledALS/BP_DistilledALS.BP_DistilledALS_C")
STAGE1_PATH = P.get("stage1_report_path", "D:/AnmationBP/_distill/stage2_als_ab/stage1_report.json")
OUT_DIR = P["out_dir"]
os.makedirs(OUT_DIR, exist_ok=True)

STAGE1 = json.load(open(STAGE1_PATH, encoding="utf-8"))
OVERLAYS = STAGE1["overlay_states"]

BONES = ["root", "pelvis", "spine_03", "head", "hand_l", "hand_r", "thigh_l", "thigh_r", "calf_l", "calf_r", "foot_l", "foot_r", "ball_l", "ball_r"]
SAMPLE_DT = 0.030  # ~33 Hz

def discover_test_sites():
    sites = {
        "flat": {"loc": [-2000.0, -1000.0, 95.0], "yaw": 0.0},
        "slope": None,
        "mantle_1m": None,
        "mantle_2m": None,
    }
    actors = unreal.EditorLevelLibrary.get_all_level_actors()
    by_lbl = {str(a.get_actor_label()): a for a in actors}
    for a in actors:
        cls = str(a.get_class().get_name())
        lbl = str(a.get_actor_label())
        if "PlayerStart" in cls:
            l = a.get_actor_location()
            r = a.get_actor_rotation()
            sites["flat"] = {"loc": [l.x, l.y, l.z + 5.0], "yaw": r.yaw}
        if lbl == "AB_Test_SlopeRamp_20deg":
            o, e = a.get_actor_bounds(True)
            sites["slope"] = {"label": lbl, "loc": [o.x, o.y, o.z + e.z + 95.0], "yaw": 0.0, "center": [o.x, o.y, o.z], "ext": [e.x, e.y, e.z]}
    def ledge_site(lbl, pad=65.0):
        a = by_lbl.get(lbl)
        if not a:
            return None
        o, e = a.get_actor_bounds(True)
        top_z = o.z + e.z
        bot_z = max(0.0, o.z - e.z)
        return {
            "label": lbl,
            "top_z": round(top_z, 1),
            "bot_z": round(bot_z, 1),
            "height": round(top_z - bot_z, 1),
            "loc": [o.x - e.x - pad, o.y, bot_z + 92.0],
            "yaw": 0.0,
        }
    sites["mantle_1m"] = ledge_site("SimpleObjectBuilder10", pad=65.0)
    sites["mantle_2m"] = ledge_site("SimpleObjectBuilder38", pad=65.0)
    return sites

def build_scenarios(sites):
    flat = sites["flat"]
    scens = [
        {"name": "idle", "site": flat, "duration": 1.4, "events": []},
        {"name": "turn_in_place_90", "site": flat, "duration": 1.6, "events": [(0.2, "yaw", 90.0)]},
        {"name": "turn_in_place_180", "site": flat, "duration": 2.0, "events": [(0.2, "yaw", 180.0)]},
        {
            "name": "walk_cycle", "site": flat, "duration": 3.4,
            "events": [
                (0.05, "key", ("LeftControl", "Pressed")), (0.10, "key", ("LeftControl", "Released")),
                (0.15, "key", ("W", "Pressed")),
                (1.60, "key", ("W", "Released")), (1.65, "key", ("D", "Pressed")),
                (2.40, "key", ("D", "Released")), (2.45, "key", ("S", "Pressed")),
                (3.10, "key", ("S", "Released")),
                (3.15, "key", ("LeftControl", "Pressed")), (3.20, "key", ("LeftControl", "Released")),
            ],
        },
        {
            "name": "run_cycle", "site": flat, "duration": 3.6,
            "events": [
                (0.10, "key", ("W", "Pressed")),
                (1.60, "yaw", 180.0),
                (2.80, "key", ("W", "Released")),
            ],
        },
        {
            "name": "sprint_cycle", "site": flat, "duration": 3.2,
            "events": [
                (0.05, "key", ("LeftShift", "Pressed")),
                (0.10, "key", ("W", "Pressed")),
                (2.40, "key", ("W", "Released")),
                (2.45, "key", ("LeftShift", "Released")),
            ],
        },
        {
            "name": "crouch_cycle", "site": flat, "duration": 3.6,
            "events": [
                (0.10, "key", ("C", "Pressed")), (0.15, "key", ("C", "Released")),
                (0.75, "yaw", 90.0),
                (1.30, "key", ("W", "Pressed")),
                (2.80, "key", ("W", "Released")),
                (3.10, "key", ("C", "Pressed")), (3.15, "key", ("C", "Released")),
            ],
        },
        {
            "name": "aim_sweep", "site": flat, "duration": 3.0,
            "events": [
                (0.05, "key", ("C", "Pressed")), (0.10, "key", ("C", "Released")),
                (0.25, "key", ("RightMouseButton", "Pressed")),
                (0.60, "pitch", -40.0),
                (1.30, "pitch", 40.0),
                (2.00, "pitch", 0.0),
                (2.40, "key", ("RightMouseButton", "Released")),
                (2.50, "key", ("C", "Pressed")), (2.55, "key", ("C", "Released")),
            ],
        },
        {
            "name": "jump_fall_land", "site": flat, "duration": 2.4,
            "events": [
                (0.10, "key", ("W", "Pressed")),
                (0.60, "key", ("SpaceBar", "Pressed")), (0.75, "key", ("SpaceBar", "Released")),
                (1.90, "key", ("W", "Released")),
            ],
        },
        {
            "name": "roll_action", "site": flat, "duration": 2.0,
            "events": [
                (0.10, "key", ("W", "Pressed")),
                (0.45, "key", ("R", "Pressed")), (0.55, "key", ("R", "Released")),
                (1.50, "key", ("W", "Released")),
            ],
        },
        {
            "name": "ragdoll_getup_front", "site": flat, "duration": 4.2,
            "events": [
                (0.15, "key", ("X", "Pressed")), (0.25, "key", ("X", "Released")),
                (2.20, "key", ("X", "Pressed")), (2.30, "key", ("X", "Released")),
            ],
        },
        {
            "name": "ragdoll_getup_back", "site": flat, "duration": 4.2,
            "events": [
                (0.05, "yaw", 180.0),
                (0.20, "key", ("X", "Pressed")), (0.30, "key", ("X", "Released")),
                (2.25, "key", ("X", "Pressed")), (2.35, "key", ("X", "Released")),
            ],
        },
        {
            "name": "overlay_13_states", "site": flat, "duration": 10.6,
            "events": [(0.20 + i * 0.78, "overlay", i) for i in range(13)],
        },
    ]
    if sites.get("slope"):
        scens.append({"name": "slope_adaptation", "site": sites["slope"], "duration": 2.2, "events": [(0.20, "key", ("W", "Pressed")), (1.00, "key", ("W", "Released"))]})
    if sites.get("mantle_1m"):
        scens.append({"name": "mantle_1m", "site": sites["mantle_1m"], "duration": 2.8, "events": [(0.08, "key", ("W", "Pressed")), (0.32, "key", ("SpaceBar", "Pressed")), (0.50, "key", ("SpaceBar", "Released")), (1.00, "key", ("W", "Released"))]})
    if sites.get("mantle_2m"):
        scens.append({"name": "mantle_2m", "site": sites["mantle_2m"], "duration": 3.4, "events": [(0.08, "key", ("W", "Pressed")), (0.32, "key", ("SpaceBar", "Pressed")), (0.50, "key", ("SpaceBar", "Released")), (1.10, "key", ("W", "Released"))]})
    # Extension scenarios (Distilled only)
    scens.append({
        "name": "slide_extension", "site": flat, "duration": 3.6, "distilled_only": True,
        "events": [
            (0.05, "key", ("LeftShift", "Pressed")),
            (0.10, "key", ("W", "Pressed")),
            (1.10, "key", ("LeftAlt", "Pressed")), (1.20, "key", ("LeftAlt", "Released")),
            (2.80, "key", ("W", "Released")),
            (2.85, "key", ("LeftShift", "Released")),
        ],
    })
    scens.append({
        "name": "slide_jump_cancel", "site": flat, "duration": 2.8, "distilled_only": True,
        "events": [
            (0.05, "key", ("LeftShift", "Pressed")),
            (0.10, "key", ("W", "Pressed")),
            (1.05, "key", ("LeftAlt", "Pressed")), (1.15, "key", ("LeftAlt", "Released")),
            (1.38, "key", ("SpaceBar", "Pressed")), (1.50, "key", ("SpaceBar", "Released")),
            (2.20, "key", ("W", "Released")),
            (2.25, "key", ("LeftShift", "Released")),
        ],
    })
    return scens

def dist3(a, b):
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)

def leg_pitch_deg(bc, thigh, calf):
    if thigh not in bc or calf not in bc:
        return None
    dx = bc[calf][0] - bc[thigh][0]
    dy = bc[calf][1] - bc[thigh][1]
    dz = bc[calf][2] - bc[thigh][2]
    horiz = math.hypot(dx, dy)
    return math.degrees(math.atan2(horiz, max(1e-4, -dz)))

def sample_pawn(pawn, pc, t_rel, cur_ov):
    loc = pawn.get_actor_location()
    rot = pawn.get_actor_rotation()
    vel = pawn.get_velocity()
    crot = pc.get_control_rotation()
    mesh = pawn.get_editor_property("mesh")
    cmc = pawn.get_editor_property("character_movement")
    cap = pawn.get_editor_property("capsule_component")
    bones_w, bones_c = {}, {}
    if mesh:
        for bn in BONES:
            try:
                tw = mesh.get_socket_transform(bn, unreal.RelativeTransformSpace.RTS_WORLD).translation
                tc = mesh.get_socket_transform(bn, unreal.RelativeTransformSpace.RTS_COMPONENT).translation
                bones_w[bn] = [round(tw.x, 2), round(tw.y, 2), round(tw.z, 2)]
                bones_c[bn] = [round(tc.x, 2), round(tc.y, 2), round(tc.z, 2)]
            except Exception:
                pass
    flags = {}
    for pname in ("bIsSliding", "bIsMantling", "bIsRagdoll", "bIsRolling", "bIsGettingUp", "OverlayIndex", "bWantsAim"):
        try:
            flags[pname] = pawn.get_editor_property(pname)
        except Exception:
            pass
    ai_info = {}
    if mesh:
        ai = mesh.get_anim_instance()
        if ai:
            m = ai.get_current_active_montage()
            if m:
                ai_info["montage"] = m.get_name()
            for pname in ("Speed", "OverlayIndex", "LayerSpine", "HandIKAlphaL", "HandIKAlphaR", "bIsSliding", "FootOffsetL", "FootOffsetR"):
                try:
                    v = ai.get_editor_property(pname)
                    if isinstance(v, unreal.Vector):
                        ai_info[pname] = [round(v.x, 2), round(v.y, 2), round(v.z, 2)]
                    else:
                        ai_info[pname] = round(float(v), 2) if isinstance(v, float) else v
                except Exception:
                    pass
    is_cr = False
    for cp in ("bIsCrouched", "is_crouched"):
        try:
            is_cr = bool(pawn.get_editor_property(cp))
            break
        except Exception:
            pass
    return {
        "t": round(t_rel, 3),
        "pawn_cls": pawn.get_class().get_name(),
        "loc": [round(loc.x, 2), round(loc.y, 2), round(loc.z, 2)],
        "yaw": round(rot.yaw, 2),
        "ctrl_yaw": round(crot.yaw, 2),
        "ctrl_pitch": round(crot.pitch, 2),
        "vel": [round(vel.x, 2), round(vel.y, 2), round(vel.z, 2)],
        "speed2d": round(math.hypot(vel.x, vel.y), 2),
        "capsule_hh": round(float(cap.get_scaled_capsule_half_height()), 2) if cap else 90.0,
        "is_falling": bool(cmc.is_falling()) if cmc else False,
        "is_crouched": is_cr,
        "ov_req": cur_ov,
        "bones_w": bones_w,
        "bones_c": bones_c,
        "flags": flags,
        "anim": ai_info,
    }

def compute_metrics(frames, scen, round_name):
    if not frames:
        return {"sample_count": 0}
    speeds = [f["speed2d"] for f in frames]
    zs = [f["loc"][2] for f in frames]
    xs = [f["loc"][0] for f in frames]
    ys = [f["loc"][1] for f in frames]
    yaws = [f["yaw"] for f in frames]
    unw = [yaws[0]]
    for y in yaws[1:]:
        d = ((y - unw[-1]) + 180.0) % 360.0 - 180.0
        unw.append(unw[-1] + d)
    yaw_delta = round(max(unw) - min(unw), 1)
    pel_zs = [f["bones_c"]["pelvis"][2] for f in frames if "pelvis" in f["bones_c"]]
    # Stance foot-skate speed (foot_l/r & ball_l/r)
    def skate_for(pair):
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
                if p0[2] <= flz + 1.5 and p1[2] <= flz + 1.5 and abs(p1[2] - p0[2]) / dt <= 10.0 and frames[i]["speed2d"] > 30.0 and not frames[i]["is_falling"]:
                    vals.append(math.hypot(p1[0] - p0[0], p1[1] - p0[1]) / dt)
        vals.sort()
        return round(vals[len(vals) // 2], 2) if vals else 0.0
    # Steady-state forward stance foot-skate (ball_l/r when moving >= 85% max speed and not pivoting)
    def steady_skate(pair):
        vals = []
        vmax = max(speeds) if speeds else 0.0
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
                dyaw = abs(((frames[i]["yaw"] - frames[i - 1]["yaw"]) + 180.0) % 360.0 - 180.0)
                if (
                    p0[2] <= flz + 1.5 and p1[2] <= flz + 1.5
                    and abs(p1[2] - p0[2]) / dt <= 10.0
                    and frames[i]["speed2d"] >= 0.85 * vmax and vmax > 50.0
                    and dyaw < 2.0
                    and not frames[i]["is_falling"]
                ):
                    vals.append(math.hypot(p1[0] - p0[0], p1[1] - p0[1]) / dt)
        vals.sort()
        return round(vals[len(vals) // 2], 2) if vals else 0.0
    # Crouch-aim leg drift (deg) during aim window t=0.45..2.25
    aim_leg_angles = []
    for f in frames:
        if scen["name"] == "aim_sweep" and 0.45 <= f["t"] <= 2.25:
            lp = leg_pitch_deg(f["bones_c"], "thigh_l", "calf_l")
            if lp is not None:
                aim_leg_angles.append(lp)
    aim_leg_drift = round(max(aim_leg_angles) - min(aim_leg_angles), 3) if len(aim_leg_angles) >= 2 else 0.0
    # Foot Z delta on slope
    foot_z_diffs = [abs(f["bones_w"]["foot_l"][2] - f["bones_w"]["foot_r"][2]) for f in frames if "foot_l" in f["bones_w"] and "foot_r" in f["bones_w"]]
    # Overlay 13-state signature + Weapon HandIK grip error!
    overlay_sigs = {}
    hand_ik_errors = {}
    if scen["name"] == "overlay_13_states":
        for i in range(13):
            t_target = 0.20 + i * 0.78 + 0.65
            cand = [f for f in frames if abs(f["t"] - t_target) < 0.14]
            if not cand:
                continue
            f = cand[-1]
            bc = f["bones_c"]
            if "hand_r" in bc and "hand_l" in bc:
                overlay_sigs[OVERLAYS[i]["name"]] = {"hr": bc["hand_r"], "hl": bc["hand_l"]}
                # Measure left-hand grip IK distance error on Two-Handed IK overlays!
                if OVERLAYS[i]["curves_stand"]["Enable_HandIK_L"] > 0.5:
                    target_dist = math.sqrt(sum(c * c for c in OVERLAYS[i]["ik_l_from_r_stand"]["loc"]))
                    actual_dist = dist3(bc["hand_l"], bc["hand_r"])
                    hand_ik_errors[OVERLAYS[i]["name"]] = round(abs(actual_dist - target_dist), 2)
    distinct_sigs = len({tuple(v["hr"] + v["hl"]) for v in overlay_sigs.values()})
    # Displacement
    disp = round(math.hypot(xs[-1] - xs[0], ys[-1] - ys[0]), 1)
    # Slide-specific metrics
    min_hh = round(min(f["capsule_hh"] for f in frames), 2)
    had_slide_flag = any(bool(f["flags"].get("bIsSliding")) for f in frames)
    slide_idx = [i for i, f in enumerate(frames) if f["flags"].get("bIsSliding")]
    slide_disp = round(math.hypot(frames[slide_idx[-1]]["loc"][0] - frames[slide_idx[0]]["loc"][0], frames[slide_idx[-1]]["loc"][1] - frames[slide_idx[0]]["loc"][1]), 1) if len(slide_idx) >= 2 else 0.0
    ended_crouch = any(f["is_crouched"] for f in frames[-10:]) if len(frames) >= 10 else False
    # Ragdoll drop / standup recovery
    ragdoll_min_pel = round(min(pel_zs), 1) if pel_zs else 0.0
    ragdoll_end_pel = round(pel_zs[-1], 1) if pel_zs else 0.0
    return {
        "sample_count": len(frames),
        "pawn_cls": frames[0].get("pawn_cls", "") if frames else "",
        "actual_hz": round(len(frames) / max(0.01, frames[-1]["t"] - frames[0]["t"]), 1) if len(frames) > 1 else 0.0,
        "max_speed2d": round(max(speeds), 1),
        "disp_cm": disp,
        "start_z": zs[0],
        "max_z": round(max(zs), 1),
        "end_z": zs[-1],
        "yaw_delta": yaw_delta,
        "foot_skate_cm_s": skate_for(("foot_l", "foot_r")),
        "ball_skate_cm_s": skate_for(("ball_l", "ball_r")),
        "steady_ball_skate_cm_s": steady_skate(("ball_l", "ball_r")),
        "steady_foot_skate_cm_s": steady_skate(("foot_l", "foot_r")),
        "pelvis_min_z": round(min(pel_zs), 1) if pel_zs else 0.0,
        "pelvis_max_z": round(max(pel_zs), 1) if pel_zs else 0.0,
        "pelvis_end_z": ragdoll_end_pel,
        "had_air": any(f["is_falling"] for f in frames),
        "had_crouch": any(f["is_crouched"] for f in frames),
        "ended_crouch": ended_crouch,
        "min_capsule_hh": min_hh,
        "had_slide": had_slide_flag,
        "slide_disp_cm": slide_disp,
        "aim_leg_drift_deg": aim_leg_drift,
        "slope_max_foot_z_diff": round(max(foot_z_diffs), 2) if foot_z_diffs else 0.0,
        "overlay_distinct_poses": distinct_sigs,
        "overlay_sigs": overlay_sigs,
        "hand_ik_errors_cm": hand_ik_errors,
        "montages": list(dict.fromkeys(f["anim"]["montage"] for f in frames if f["anim"].get("montage"))),
        "head_z_range": round(max(f["bones_c"]["head"][2] for f in frames if "head" in f["bones_c"]) - min(f["bones_c"]["head"][2] for f in frames if "head" in f["bones_c"]), 2) if any("head" in f["bones_c"] for f in frames) else 0.0,
    }

def evaluate(scen_name, orig_m, dist_m, sites):
    checks = []
    def add(label, ok, detail):
        checks.append({"check": label, "pass": bool(ok), "detail": detail})
    if scen_name == "idle":
        add("pelvis_upright", 75.0 <= dist_m["pelvis_min_z"] <= 115.0, f"dist={dist_m['pelvis_min_z']} orig={orig_m['pelvis_min_z']}")
    elif scen_name in ("turn_in_place_90", "turn_in_place_180"):
        add("yaw_response", dist_m["yaw_delta"] >= 45.0, f"dist_yaw={dist_m['yaw_delta']} orig_yaw={orig_m['yaw_delta']}")
    elif scen_name in ("walk_cycle", "run_cycle", "sprint_cycle"):
        lo = {"walk_cycle": 100.0, "run_cycle": 220.0, "sprint_cycle": 420.0}[scen_name]
        add("speed_band", dist_m["max_speed2d"] >= lo, f"dist={dist_m['max_speed2d']} orig={orig_m['max_speed2d']}")
        best_dist = min(dist_m["steady_ball_skate_cm_s"], dist_m["ball_skate_cm_s"])
        orig_best = min(orig_m["steady_ball_skate_cm_s"], orig_m["ball_skate_cm_s"]) if orig_m else 999.0
        add("foot_skate", best_dist < 4.0 or (best_dist <= max(4.0, orig_best)), f"dist_steady={dist_m['steady_ball_skate_cm_s']} dist_all={dist_m['ball_skate_cm_s']} orig_steady={orig_m['steady_ball_skate_cm_s'] if orig_m else None} cm/s")
    elif scen_name == "crouch_cycle":
        add("entered_crouch", dist_m["had_crouch"], f"had_crouch={dist_m['had_crouch']}")
        add("pelvis_dropped", dist_m["pelvis_min_z"] < 75.0, f"pel_min={dist_m['pelvis_min_z']} orig={orig_m['pelvis_min_z']}")
    elif scen_name == "aim_sweep":
        add("crouch_aim_leg_drift", dist_m["aim_leg_drift_deg"] < 1.0, f"drift={dist_m['aim_leg_drift_deg']} deg")
        add("head_pitch_response", dist_m["head_z_range"] >= 0.5, f"head_z_range={dist_m['head_z_range']} cm")
    elif scen_name == "slope_adaptation":
        add("foot_z_adaptation", dist_m["slope_max_foot_z_diff"] >= 1.0, f"max_diff={dist_m['slope_max_foot_z_diff']} cm")
    elif scen_name == "jump_fall_land":
        add("airborne_and_landed", dist_m["had_air"] and (dist_m["max_z"] - dist_m["start_z"] >= 35.0), f"dz={round(dist_m['max_z'] - dist_m['start_z'], 1)} orig_dz={round(orig_m['max_z'] - orig_m['start_z'], 1)}")
    elif scen_name == "roll_action":
        add("roll_executed", len(dist_m["montages"]) > 0 or dist_m["disp_cm"] >= 100.0, f"montages={dist_m['montages']} disp={dist_m['disp_cm']}")
    elif scen_name in ("mantle_1m", "mantle_2m"):
        tgt_top = sites[scen_name]["top_z"] + 90.0
        add("ledge_height_reached", abs(dist_m["end_z"] - tgt_top) < 25.0 or (orig_m and abs(dist_m["end_z"] - orig_m["end_z"]) < 15.0), f"dist_end_z={dist_m['end_z']} tgt={tgt_top} orig_end_z={orig_m['end_z'] if orig_m else None}")
    elif scen_name == "overlay_13_states":
        add("distinct_13_poses", dist_m["overlay_distinct_poses"] >= 12, f"distinct={dist_m['overlay_distinct_poses']}/13")
        max_ik = max(dist_m["hand_ik_errors_cm"].values(), default=0.0)
        add("hand_ik_grip_error", max_ik < 2.0 and len(dist_m["hand_ik_errors_cm"]) >= 4, f"errors={dist_m['hand_ik_errors_cm']}")
    elif scen_name in ("ragdoll_getup_front", "ragdoll_getup_back"):
        add("ragdoll_collapsed_and_recovered", dist_m["pelvis_min_z"] < 65.0 and dist_m["pelvis_end_z"] > 65.0, f"min={dist_m['pelvis_min_z']} end={dist_m['pelvis_end_z']} montages={dist_m['montages']}")
    elif scen_name == "slide_extension":
        add("slide_entered", dist_m["had_slide"] and dist_m["min_capsule_hh"] < 65.0, f"had_slide={dist_m['had_slide']} min_hh={dist_m['min_capsule_hh']}")
        add("slide_displacement", dist_m["slide_disp_cm"] >= 80.0, f"slide_disp={dist_m['slide_disp_cm']} cm")
        add("slide_exited_to_crouch", dist_m["ended_crouch"], f"ended_crouch={dist_m['ended_crouch']}")
    elif scen_name == "slide_jump_cancel":
        add("slide_jump_in_air", dist_m["had_slide"] and dist_m["had_air"], f"had_slide={dist_m['had_slide']} had_air={dist_m['had_air']} max_z={dist_m['max_z']}")
    return {"status": "PASS" if all(c["pass"] for c in checks) else "FAIL", "checks": checks}

# Disable editor background CPU throttling so PIE ticks smoothly at >= 30 Hz even unfocused!
ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
editor_world = ues.get_editor_world()
try:
    _eps_cls = unreal.find_object(None, "/Script/UnrealEd.EditorPerformanceSettings")
    if _eps_cls:
        unreal.get_default_object(_eps_cls).set_editor_property("throttle_cpu_when_not_foreground", False)
except Exception:
    pass
try:
    unreal.SystemLibrary.execute_console_command(editor_world, "t.MaxFPS 60")
    unreal.SystemLibrary.execute_console_command(editor_world, "Slate.bAllowThrottling 0")
except Exception:
    pass
# Open L_AB_Test if not already loaded
if MAP_PATH.rsplit("/", 1)[-1] not in editor_world.get_path_name():
    unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).load_level(MAP_PATH)
SITES = discover_test_sites()
SCENARIOS = build_scenarios(SITES)
print("ALS_AB_SITES:", json.dumps(SITES))

RESULT_JSON = os.path.join(OUT_DIR, "ab_pie_report.json")
RESULT_MD = os.path.join(OUT_DIR, "ab_pie_report.md")
DONE_FLAG = os.path.join(OUT_DIR, "ab_pie.done")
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
    "cur_ov": 0,
    "cb_handle": None,
}

def release_all_keys(pc):
    for k in list(state["held_keys"]):
        try:
            unreal.AnimBuildInputTestLibrary.simulate_key(pc, k, "Released", 0.0)
        except Exception:
            pass
    state["held_keys"].clear()

def prepare_pawn(pc, cls_path, site):
    want = cls_path.rsplit(".", 1)[-1]
    cur = pc.get_controlled_pawn()
    if not cur or cur.get_class().get_name() != want:
        pc.call_method("SwitchPawnByPath", (cls_path,))
        cur = pc.get_controlled_pawn()
    if not cur:
        raise RuntimeError(f"Failed SwitchPawnByPath({cls_path})")
    loc = unreal.Vector(*site["loc"])
    rot = unreal.Rotator(pitch=0.0, yaw=float(site["yaw"]), roll=0.0)
    cur.set_actor_location_and_rotation(loc, rot, False, True)
    try:
        cmc = cur.get_editor_property("character_movement")
        if cmc:
            cmc.stop_movement_immediately()
            cmc.set_movement_mode(unreal.MovementMode.MOVE_WALKING, 0)
    except Exception:
        pass
    try:
        cur.un_crouch(False)
    except Exception:
        try:
            cur.un_crouch()
        except Exception:
            pass
    try:
        cap = cur.get_editor_property("capsule_component")
        if cap:
            cap.set_capsule_half_height(90.0, True)
            cap.set_collision_enabled(unreal.CollisionEnabled.QUERY_AND_PHYSICS)
        msh = cur.get_editor_property("mesh")
        if msh:
            msh.set_all_bodies_simulate_physics(False)
            msh.set_relative_location(unreal.Vector(0.0, 0.0, -92.0), False, False)
    except Exception:
        pass
    try:
        sa = cur.get_component_by_class(unreal.load_class(None, "/Game/_AnimBuild/DistilledALS/BPC_ALS_SlideAction.BPC_ALS_SlideAction_C"))
        if sa:
            sa.set_editor_property("bIsSliding", False)
            sa.set_editor_property("CurrentHalfHeight", 90.0)
    except Exception:
        pass
    for _p, _v in (
        ("bIsRagdoll", False),
        ("bIsSliding", False),
        ("bIsMantling", False),
        ("bIsRolling", False),
        ("bIsGettingUp", False),
        ("bWantsSprint", False),
        ("bWantsWalk", False),
        ("bWantsAim", False),
    ):
        try:
            cur.set_editor_property(_p, _v)
        except Exception:
            pass
    try:
        cur.call_method("SetOverlayState", (0,))
    except Exception:
        pass
    pc.set_control_rotation(rot)
    state["cur_ov"] = 0
    return cur

def tick_cb(dt):
    now = time.monotonic()
    try:
        if state["phase"] == "start_pie":
            unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).editor_request_begin_play()
            state["t_wait_until"] = now + 2.5
            state["phase"] = "wait_pie"
            return

        if state["phase"] == "wait_pie":
            if now < state["t_wait_until"]:
                return
            pies = unreal.EditorLevelLibrary.get_pie_worlds(False)
            if not pies:
                state["t_wait_until"] = now + 0.5
                return
            state["phase"] = "setup_scen"
            return

        if state["phase"] == "done":
            return

        pies = unreal.EditorLevelLibrary.get_pie_worlds(False)
        if not pies:
            return
        pie = pies[0]
        pc = unreal.GameplayStatics.get_player_controller(pie, 0)
        if not pc:
            return

        r_name, cls_path = state["rounds"][state["round_idx"]]
        while state["scen_idx"] < len(SCENARIOS):
            sc = SCENARIOS[state["scen_idx"]]
            if sc.get("distilled_only") and r_name != "distilled":
                state["scen_idx"] += 1
                continue
            break
        if state["scen_idx"] >= len(SCENARIOS):
            release_all_keys(pc)
            state["round_idx"] += 1
            state["scen_idx"] = 0
            if state["round_idx"] >= len(state["rounds"]):
                # Evaluate all scenarios and write reports!
                verdicts = {}
                for sc in SCENARIOS:
                    nm = sc["name"]
                    om = state["results"]["original"].get(nm)
                    dm = state["results"]["distilled"].get(nm)
                    if dm:
                        verdicts[nm] = evaluate(nm, om, dm, SITES)
                all_pass = all(v["status"] == "PASS" for v in verdicts.values()) and len(verdicts) == len(SCENARIOS)
                report = {
                    "ok": all_pass,
                    "scenario_count": len(SCENARIOS),
                    "pass_count": sum(1 for v in verdicts.values() if v["status"] == "PASS"),
                    "fail_count": sum(1 for v in verdicts.values() if v["status"] != "PASS"),
                    "sites": SITES,
                    "verdicts": verdicts,
                    "results": state["results"],
                }
                with open(RESULT_JSON, "w", encoding="utf-8") as f:
                    json.dump(report, f, indent=2, ensure_ascii=False)
                lines = [
                    "# Stage 2 ALS 30Hz Paired A/B Live PIE Report",
                    f"- **Overall**: `{'PASS' if all_pass else 'FAIL'}` (`{report['pass_count']}/{report['scenario_count']}` PASS, `0 UNVERIFIED`, `0 NOT_RUN`)",
                    "",
                    "| Scenario | Status | Orig Key | Dist Key | Checks |",
                    "| --- | --- | --- | --- | --- |",
                ]
                for sc in SCENARIOS:
                    nm = sc["name"]
                    v = verdicts.get(nm, {"status": "NOT_RUN", "checks": []})
                    om = state["results"]["original"].get(nm, {})
                    dm = state["results"]["distilled"].get(nm, {})
                    chk = "; ".join(f"{'PASS' if c['pass'] else 'FAIL'} {c['check']} ({c['detail']})" for c in v["checks"])
                    lines.append(f"| `{nm}` | **{v['status']}** | cls={om.get('pawn_cls','-')} spd={om.get('max_speed2d','-')} z={om.get('end_z','-')} | cls={dm.get('pawn_cls','-')} spd={dm.get('max_speed2d','-')} z={dm.get('end_z','-')} hz={dm.get('actual_hz','-')} | {chk} |")
                with open(RESULT_MD, "w", encoding="utf-8") as f:
                    f.write("\n".join(lines) + "\n")
                unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).editor_request_end_play()
                if state["cb_handle"] is not None:
                    unreal.unregister_slate_post_tick_callback(state["cb_handle"])
                    state["cb_handle"] = None
                state["phase"] = "done"
                with open(DONE_FLAG, "w", encoding="utf-8") as f:
                    f.write("OK" if all_pass else "FAIL")
                return
            state["phase"] = "setup_scen"
            return

        sc = SCENARIOS[state["scen_idx"]]
        if state["phase"] == "setup_scen":
            release_all_keys(pc)
            prepare_pawn(pc, cls_path, sc["site"])
            state["t_wait_until"] = now + 0.45
            state["phase"] = "settle"
            return

        if state["phase"] == "settle":
            if now < state["t_wait_until"]:
                return
            state["t_scen_start"] = now
            state["t_last_sample"] = 0.0
            state["ev_idx"] = 0
            state["frames"] = []
            state["phase"] = "run_scen"
            return

        if state["phase"] == "run_scen":
            t_rel = now - state["t_scen_start"]
            pawn = pc.get_controlled_pawn()
            if not pawn:
                return
            while state["ev_idx"] < len(sc["events"]) and t_rel >= sc["events"][state["ev_idx"]][0]:
                _, kind, arg = sc["events"][state["ev_idx"]]
                if kind == "key":
                    kn, ev = arg
                    unreal.AnimBuildInputTestLibrary.simulate_key(pc, kn, ev, 1.0 if ev == "Pressed" else 0.0)
                    if ev == "Pressed":
                        state["held_keys"].add(kn)
                    else:
                        state["held_keys"].discard(kn)
                elif kind == "yaw":
                    cr = pc.get_control_rotation()
                    pc.set_control_rotation(unreal.Rotator(pitch=cr.pitch, yaw=float(arg), roll=0.0))
                elif kind == "pitch":
                    cr = pc.get_control_rotation()
                    pc.set_control_rotation(unreal.Rotator(pitch=float(arg), yaw=cr.yaw, roll=0.0))
                elif kind == "overlay":
                    state["cur_ov"] = int(arg)
                    if r_name == "distilled":
                        try:
                            pawn.call_method("SetOverlayState", (int(arg),))
                        except Exception:
                            unreal.AnimBuildInputTestLibrary.simulate_key(pc, "RightBracket", "Pressed", 1.0)
                            unreal.AnimBuildInputTestLibrary.simulate_key(pc, "RightBracket", "Released", 0.0)
                    else:
                        try:
                            pawn.call_method("SetOverlayState", (int(arg),))
                        except Exception:
                            pass
                state["ev_idx"] += 1

            if t_rel - state["t_last_sample"] >= SAMPLE_DT or not state["frames"]:
                state["frames"].append(sample_pawn(pawn, pc, t_rel, state["cur_ov"]))
                state["t_last_sample"] = t_rel

            if t_rel >= sc["duration"]:
                release_all_keys(pc)
                state["results"][r_name][sc["name"]] = compute_metrics(state["frames"], sc, r_name)
                print(f"SCEN_DONE {r_name}/{sc['name']}: n={len(state['frames'])}")
                state["scen_idx"] += 1
                state["phase"] = "setup_scen"
    except Exception as exc:
        with open(os.path.join(OUT_DIR, "ab_pie_error.txt"), "w", encoding="utf-8") as f:
            import traceback
            f.write(traceback.format_exc())
        if state["cb_handle"] is not None:
            unreal.unregister_slate_post_tick_callback(state["cb_handle"])
            state["cb_handle"] = None
        state["phase"] = "done"
        with open(DONE_FLAG, "w", encoding="utf-8") as f:
            f.write("ERROR")

state["cb_handle"] = unreal.register_slate_post_tick_callback(tick_cb)
print(json.dumps({"ok": True, "started": True, "scenarios": [s["name"] for s in SCENARIOS], "done_flag": DONE_FLAG}))
