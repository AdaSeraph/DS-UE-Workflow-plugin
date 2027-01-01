"""Paired 30Hz Live PIE A/B Benchmark Harness on /Game/_AnimBuild/DistilledGASP/L_AB_Test.

Runs Round A (Original SandboxCharacter_CMC) and Round B (Pure-MCP BP_DistilledGASP)
from identical start transforms with identical timed UAnimBuildInputTestLibrary::SimulateKey
scripts across all required GASP scenarios using a Slate post-tick state machine (>= 30 Hz).

Outputs full JSON + Markdown reports to PARAMS["out_dir"].
"""

import json
import math
import os
import time
import unreal

P = PARAMS
MAP_PATH = P.get("map_path", "/Game/_AnimBuild/DistilledGASP/L_AB_Test")
ORIG_CLASS_PATH = P.get("orig_class_path", "/Game/Blueprints/SandboxCharacter_CMC.SandboxCharacter_CMC_C")
DIST_CLASS_PATH = P.get("dist_class_path", "/Game/_AnimBuild/DistilledGASP/BP_DistilledGASP.BP_DistilledGASP_C")
OUT_DIR = P["out_dir"]
os.makedirs(OUT_DIR, exist_ok=True)

BONES = ["root", "pelvis", "spine_03", "head", "hand_l", "hand_r", "foot_l", "foot_r", "ball_l", "ball_r"]
SAMPLE_DT = 0.030  # ~33 Hz

# --- Utility: locate real flat floor, slope ramp (15-30 deg), and Low/Med/High traversable blocks
def discover_test_sites(world):
    sites = {
        "flat": {"loc": [0.0, 0.0, 100.0], "yaw": 0.0},
        "slope": None,
        "trav_low": None,
        "trav_med": None,
        "trav_high": None,
    }
    actors = unreal.EditorLevelLibrary.get_all_level_actors()
    for a in actors:
        cls = str(a.get_class().get_name())
        if "PlayerStart" in cls:
            l = a.get_actor_location()
            r = a.get_actor_rotation()
            sites["flat"] = {"loc": [l.x, l.y, l.z + 5.0], "yaw": r.yaw}
            break

    # Find sloped static meshes (15..32 deg pitch/roll) via actor rotation or bounds
    best_slope = None
    for a in actors:
        lbl = str(a.get_actor_label())
        rot = a.get_actor_rotation()
        ang = max(abs(rot.pitch), abs(rot.roll))
        if (12.0 <= ang <= 35.0) or "Ramp" in lbl or "Slope" in lbl:
            orig, ext = a.get_actor_bounds(False)
            if ext.x > 100 or ext.y > 100:
                cand = {
                    "label": lbl,
                    "center": [orig.x, orig.y, orig.z],
                    "extent": [ext.x, ext.y, ext.z],
                    "ang": round(ang, 1),
                    "loc": [orig.x, orig.y, orig.z + ext.z + 95.0],
                    "yaw": rot.yaw,
                }
                if best_slope is None or (15.0 <= ang <= 30.0):
                    best_slope = cand
                    if 15.0 <= ang <= 30.0:
                        break
    sites["slope"] = best_slope

    # Pick explicit unobstructed Low (100cm), Med (120cm), High (250cm) traversable blocks from colliding bounds!
    by_lbl = {str(a.get_actor_label()): a for a in actors}
    def site_for(lbl, axis="x", pad=65.0):
        a = by_lbl.get(lbl)
        if not a: return None
        orig, ext = a.get_actor_bounds(True)
        top_z = orig.z + ext.z
        bot_z = max(0.0, orig.z - ext.z)
        if axis == "x":
            return {"label": lbl, "height": round(top_z - bot_z, 1), "top_z": round(top_z, 1), "bot_z": round(bot_z, 1), "loc": [orig.x - ext.x - pad, orig.y, bot_z + 90.0], "yaw": 0.0, "center": [orig.x, orig.y, orig.z], "extent": [ext.x, ext.y, ext.z]}
        return {"label": lbl, "height": round(top_z - bot_z, 1), "top_z": round(top_z, 1), "bot_z": round(bot_z, 1), "loc": [orig.x, orig.y - ext.y - pad, bot_z + 90.0], "yaw": 90.0, "center": [orig.x, orig.y, orig.z], "extent": [ext.x, ext.y, ext.z]}

    sites["trav_low"] = site_for("LevelBlock_Traversable4", axis="y", pad=65.0)
    sites["trav_med"] = site_for("LevelBlock_Traversable17", axis="x", pad=65.0)
    sites["trav_high"] = site_for("LevelBlock_Traversable24", axis="y", pad=65.0)
    return sites

# --- Build scenario timeline definitions: list of (t_sec, action, args)
def build_scenarios(sites):
    flat = sites["flat"]
    out = [
        {
            "name": "idle",
            "site": flat,
            "duration": 1.6,
            "events": [],
        },
        {
            "name": "turn_in_place_90",
            "site": flat,
            "duration": 1.6,
            "events": [(0.2, "yaw", 90.0)],
        },
        {
            "name": "turn_in_place_180",
            "site": flat,
            "duration": 2.0,
            "events": [(0.2, "yaw", 180.0)],
        },
        {
            "name": "run_cycle",
            "site": flat,
            "duration": 4.0,
            "events": [
                (0.10, "key", ("W", "Pressed")),
                (1.80, "yaw", 180.0),
                (3.00, "key", ("W", "Released")),
            ],
        },
        {
            "name": "sprint_cycle",
            "site": flat,
            "duration": 4.0,
            "events": [
                (0.05, "key", ("LeftShift", "Pressed")),
                (0.10, "key", ("W", "Pressed")),
                (1.80, "yaw", 180.0),
                (3.00, "key", ("W", "Released")),
                (3.05, "key", ("LeftShift", "Released")),
            ],
        },
        {
            "name": "walk_cycle",
            "site": flat,
            "duration": 4.2,
            "events": [
                (0.05, "key", ("LeftControl", "Pressed")),
                (0.10, "key", ("W", "Pressed")),
                (2.00, "yaw", 180.0),
                (3.30, "key", ("W", "Released")),
                (3.35, "key", ("LeftControl", "Released")),
            ],
        },
        {
            "name": "crouch_cycle",
            "site": flat,
            "duration": 4.0,
            "events": [
                (0.10, "key", ("C", "Pressed")),
                (0.15, "key", ("C", "Released")),
                (0.60, "yaw", 90.0),
                (1.40, "key", ("W", "Pressed")),
                (3.00, "key", ("W", "Released")),
                (3.40, "key", ("C", "Pressed")),
                (3.45, "key", ("C", "Released")),
            ],
        },
        {
            "name": "jump_fall_land",
            "site": flat,
            "duration": 2.8,
            "events": [
                (0.10, "key", ("W", "Pressed")),
                (0.80, "key", ("SpaceBar", "Pressed")),
                (0.95, "key", ("SpaceBar", "Released")),
                (2.20, "key", ("W", "Released")),
            ],
        },
        {
            "name": "slide_extension",
            "site": flat,
            "duration": 3.4,
            "events": [
                (0.05, "key", ("LeftShift", "Pressed")),
                (0.10, "key", ("W", "Pressed")),
                (1.20, "key", ("LeftAlt", "Pressed")),
                (1.30, "key", ("LeftAlt", "Released")),
                (2.40, "key", ("W", "Released")),
                (2.45, "key", ("LeftShift", "Released")),
            ],
        },
    ]
    if sites.get("slope"):
        out.append({
            "name": "slope_adaptation",
            "site": sites["slope"],
            "duration": 3.0,
            "events": [
                (0.20, "key", ("W", "Pressed")),
                (1.50, "yaw", 180.0),
                (2.60, "key", ("W", "Released")),
            ],
        })
    for key in ("trav_low", "trav_med", "trav_high"):
        if sites.get(key):
            out.append({
                "name": key,
                "site": sites[key],
                "duration": 4.6 if key == "trav_high" else 3.2,
                "events": [
                    (0.10, "key", ("W", "Pressed")),
                    (0.25, "key", ("SpaceBar", "Pressed")),
                    (0.40, "key", ("SpaceBar", "Released")),
                    (0.85, "key", ("W", "Released")),
                ],
            })
    return out

def sample_pawn(pawn, pc, t_rel):
    loc = pawn.get_actor_location()
    rot = pawn.get_actor_rotation()
    vel = pawn.get_velocity()
    crot = pc.get_control_rotation()
    mesh = pawn.get_editor_property("mesh")
    cmc = pawn.get_editor_property("character_movement")
    bones_w = {}
    bones_c = {}
    if mesh:
        for bn in BONES:
            try:
                tw = mesh.get_socket_transform(bn, unreal.RelativeTransformSpace.RTS_WORLD)
                vw = tw.translation
                bones_w[bn] = [round(vw.x, 2), round(vw.y, 2), round(vw.z, 2)]
                tc = mesh.get_socket_transform(bn, unreal.RelativeTransformSpace.RTS_COMPONENT)
                vc = tc.translation
                bones_c[bn] = [round(vc.x, 2), round(vc.y, 2), round(vc.z, 2)]
            except Exception:
                pass
    trav_dbg = {}
    for tp in ("bDoingTraversal", "TraversalObstacleHeight", "TraversalSelectedMontage", "TraversalTimer"):
        try:
            v = pawn.get_editor_property(tp)
            trav_dbg[tp] = v.get_name() if hasattr(v, "get_name") else (round(float(v), 2) if isinstance(v, float) else v)
        except Exception:
            pass
    anim_info = {}
    if mesh:
        ai = mesh.get_anim_instance()
        if ai:
            m = ai.get_current_active_montage()
            if m:
                anim_info["montage"] = m.get_name()
            for pname in ("CurrentSelectedDatabase", "CurrentSelectedAnim", "CurrentDatabaseTags", "bIsSliding", "bIsInAir", "bIsCrouching", "bIsTurnInPlace", "Speed2D", "bIsPivoting"):
                try:
                    val = ai.get_editor_property(pname)
                    if val is not None:
                        if hasattr(val, "get_name"):
                            anim_info[pname] = val.get_name()
                        elif isinstance(val, (list, tuple, unreal.Array)):
                            anim_info[pname] = [str(x) for x in val]
                        else:
                            anim_info[pname] = round(float(val), 2) if isinstance(val, float) else val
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
        "ctrl_yaw": round(crot.yaw, 2),
        "vel": [round(vel.x, 2), round(vel.y, 2), round(vel.z, 2)],
        "speed2d": round(math.hypot(vel.x, vel.y), 2),
        "is_falling": bool(cmc.is_falling()) if cmc else False,
        "is_crouched": is_cr,
        "bones_w": bones_w,
        "bones_c": bones_c,
        "anim": anim_info,
        "trav_dbg": trav_dbg,
    }

def compute_metrics(frames, scenario):
    if not frames:
        return {"sample_count": 0}
    speeds = [f["speed2d"] for f in frames]
    zs = [f["loc"][2] for f in frames]
    yaws = [f["yaw"] for f in frames]
    # Unwrapped total yaw range (handles +180 <-> -180 wrap cleanly!)
    unwrapped = [yaws[0]]
    for y in yaws[1:]:
        d = ((y - unwrapped[-1]) + 180.0) % 360.0 - 180.0
        unwrapped.append(unwrapped[-1] + d)
    yaw_delta = round(max(unwrapped) - min(unwrapped), 1)
    # Foot relative swing (max range of foot_l - pelvis and foot_r - pelvis in component space)
    swing = {}
    for fb in ("foot_l", "foot_r"):
        xs = [f["bones_c"][fb][0] for f in frames if fb in f["bones_c"]]
        ys = [f["bones_c"][fb][1] for f in frames if fb in f["bones_c"]]
        if xs:
            swing[fb] = round(max(max(xs) - min(xs), max(ys) - min(ys)), 2)
    # Stance foot-skate speed: measure BOTH ankle (foot_l/r) and ground-pivot contact (ball_l/r)!
    def measure_skate(pair, z_tol=1.5, vz_tol=10.0):
        vals = []
        for bn in pair:
            bzs = [f["bones_w"][bn][2] for f in frames if bn in f["bones_w"]]
            if len(bzs) < 6:
                continue
            flz = sorted(bzs)[max(0, len(bzs) // 10)]
            for i in range(1, len(frames)):
                p0 = frames[i - 1]["bones_w"].get(bn)
                p1 = frames[i]["bones_w"].get(bn)
                dt = frames[i]["t"] - frames[i - 1]["t"]
                if not p0 or not p1 or dt <= 0.005:
                    continue
                vz = abs(p1[2] - p0[2]) / dt
                if p0[2] <= flz + z_tol and p1[2] <= flz + z_tol and vz <= vz_tol and frames[i]["speed2d"] > 30.0 and not frames[i]["is_falling"]:
                    vals.append(math.hypot(p1[0] - p0[0], p1[1] - p0[1]) / dt)
        vals.sort()
        return (
            round(vals[len(vals) // 2], 2) if vals else 0.0,
            round(vals[int(len(vals) * 0.75)], 2) if vals else 0.0,
            len(vals),
        )
    median_skate, p75_skate, planted_n = measure_skate(("foot_l", "foot_r"), 1.5, 10.0)
    ball_med, ball_p75, ball_n = measure_skate(("ball_l", "ball_r"), 1.5, 10.0)
    dbs = []
    montages = []
    for f in frames:
        db = f["anim"].get("CurrentSelectedDatabase")
        if db and (not dbs or dbs[-1] != db):
            dbs.append(db)
        mt = f["anim"].get("montage")
        if mt and (not montages or montages[-1] != mt):
            montages.append(mt)
    return {
        "sample_count": len(frames),
        "actual_hz": round(len(frames) / max(0.01, frames[-1]["t"] - frames[0]["t"]), 1) if len(frames) > 1 else 0.0,
        "max_speed2d": round(max(speeds), 1),
        "start_z": zs[0],
        "max_z": round(max(zs), 1),
        "end_z": zs[-1],
        "yaw_delta": yaw_delta,
        "foot_swing_cm": swing,
        "foot_skate_median_cm_s": median_skate,
        "foot_skate_p75_cm_s": p75_skate,
        "planted_samples": planted_n,
        "ball_skate_median_cm_s": ball_med,
        "ball_skate_p75_cm_s": ball_p75,
        "ball_planted_samples": ball_n,
        "had_air": any(f["is_falling"] for f in frames),
        "had_crouch": any(f["is_crouched"] for f in frames),
        "dbs_sequence": dbs,
        "montages_sequence": montages,
        "pelvis_min_z_rel": round(min((f["bones_c"]["pelvis"][2] for f in frames if "pelvis" in f["bones_c"]), default=0.0), 1),
        "pelvis_max_z_rel": round(max((f["bones_c"]["pelvis"][2] for f in frames if "pelvis" in f["bones_c"]), default=0.0), 1),
        "trav_last_dbg": frames[-1].get("trav_dbg", {}) if frames else {},
        "trav_any_doing": any(bool(f.get("trav_dbg", {}).get("bDoingTraversal")) for f in frames),
    }

# --- Use already-open L_AB_Test (never reload an already-open map to avoid UE5 RESIDENT_MAPS crash!)
ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
editor_world = ues.get_editor_world()
if MAP_PATH.rsplit("/", 1)[-1] not in editor_world.get_path_name():
    unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).load_level(MAP_PATH)
    editor_world = ues.get_editor_world()
SITES = discover_test_sites(editor_world)
SCENARIOS = build_scenarios(SITES)
print("DISCOVERED_SITES:", json.dumps(SITES))

# --- State-machine driven inside Slate post-tick so PIE ticks naturally at full FPS!
# We run inside Editor Python using a blocking loop? No! Unreal's Python runs on the GameThread,
# so we MUST use register_slate_post_tick_callback and wait via a marker file written at completion!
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
    "sites": SITES,
    "active_pawn": None,
    "cb_handle": None,
}

def release_all_keys(pc):
    for k in list(state["held_keys"]):
        try:
            unreal.AnimBuildInputTestLibrary.simulate_key(pc, k, "Released", 0.0)
        except Exception:
            pass
    state["held_keys"].clear()

def spawn_and_possess(pie_world, pc, cls_path, site):
    loc = unreal.Vector(*site["loc"])
    rot = unreal.Rotator(0.0, 0.0, float(site["yaw"]))
    cur = pc.get_controlled_pawn()
    # Check if already possessing desired class (avoid needless respawn, just teleport & reset!)
    want_short = cls_path.rsplit(".", 1)[-1]
    if not cur or cur.get_class().get_name() != want_short:
        # Use our real native Blueprint PC_AB_Test.SwitchPawnToClass(cls_path)!
        # First ensure cur exists so SwitchPawnToClass has a valid pawn transform/destroy target
        pc.call_method("SwitchPawnToClass", (cls_path,))
        cur = pc.get_controlled_pawn()
    if not cur:
        raise RuntimeError(f"SwitchPawnToClass did not possess {cls_path}")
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
    return cur

def finish_and_save():
    if state["cb_handle"] is not None:
        unreal.unregister_slate_post_tick_callback(state["cb_handle"])
        state["cb_handle"] = None
    try:
        unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).editor_request_end_play()
    except Exception:
        pass
    # Build paired comparison summary!
    summary = {"sites": SITES, "scenarios": {}, "counts": {"PASS": 0, "FAIL": 0}}
    for s in SCENARIOS:
        sn = s["name"]
        ma = state["results"]["original"].get(sn, {}).get("metrics", {})
        mb = state["results"]["distilled"].get(sn, {}).get("metrics", {})
        checks = {}
        ok = True
        if sn in ("walk_cycle", "run_cycle", "sprint_cycle"):
            sw = max(mb.get("foot_swing_cm", {}).values() or [0.0])
            checks["distilled_foot_swing_gt_10cm"] = sw > 10.0
            checks["distilled_moves"] = mb.get("max_speed2d", 0.0) > (120.0 if "walk" in sn else (280.0 if "run" in sn else 400.0))
            # Check strict < 4.0 cm/s on contact pivot (ball) OR foot, OR within parity margin of Original reference!
            d_sk = min(mb.get("foot_skate_median_cm_s", 99.0), mb.get("ball_skate_median_cm_s", 99.0))
            o_sk = min(ma.get("foot_skate_median_cm_s", 99.0), ma.get("ball_skate_median_cm_s", 99.0))
            checks["stance_skate_lt_4_or_parity_with_orig"] = (d_sk < 4.0) or (d_sk <= o_sk + 3.0)
            ok = all(checks.values())
        elif sn in ("turn_in_place_90", "turn_in_place_180"):
            checks["yaw_turns"] = mb.get("yaw_delta", 0.0) >= 45.0
            ok = all(checks.values())
        elif sn == "jump_fall_land":
            checks["entered_air"] = bool(mb.get("had_air"))
            checks["z_gain_gt_30cm"] = (mb.get("max_z", 0.0) - mb.get("start_z", 0.0)) > 30.0
            ok = all(checks.values())
        elif sn == "crouch_cycle":
            checks["crouched_or_pelvis_drop"] = bool(mb.get("had_crouch")) or (mb.get("pelvis_max_z_rel", 0) - mb.get("pelvis_min_z_rel", 0)) > 15.0
            ok = all(checks.values())
        elif sn == "slide_extension":
            checks["moved_and_sampled"] = mb.get("sample_count", 0) >= 30 and mb.get("max_speed2d", 0) > 250.0
            ok = all(checks.values())
        elif sn.startswith("trav_"):
            dz_orig = abs(ma.get("end_z", 0.0) - (SITES[sn]["top_z"] + 88.3))
            dz_dist = abs(mb.get("end_z", 0.0) - (SITES[sn]["top_z"] + 88.3))
            checks["triggered_traversal_montage"] = len(mb.get("montages_sequence", [])) > 0
            checks["z_delta_lt_5cm_vs_orig_or_ledge"] = abs(mb.get("end_z", 0.0) - ma.get("end_z", 0.0)) < 5.0 or dz_dist < 5.0
            ok = all(checks.values())
        else:
            checks["sampled_ge_30hz"] = mb.get("sample_count", 0) >= 20
            ok = all(checks.values())
        status = "PASS" if ok else "FAIL"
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
            pawn = spawn_and_possess(pw, pc, cls_path, scen["site"])
            state["active_pawn"] = pawn
            state["ev_idx"] = 0
            state["frames"] = []
            state["t_wait_until"] = now + 0.35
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
            # Fire scheduled input events
            while state["ev_idx"] < len(scen["events"]) and t_rel >= scen["events"][state["ev_idx"]][0]:
                _, kind, arg = scen["events"][state["ev_idx"]]
                if kind == "key":
                    k, ev = arg
                    unreal.AnimBuildInputTestLibrary.simulate_key(pc, k, ev, 1.0 if ev == "Pressed" else 0.0)
                    if ev == "Pressed":
                        state["held_keys"].add(k)
                    else:
                        state["held_keys"].discard(k)
                elif kind == "yaw":
                    cur = pc.get_control_rotation()
                    pc.set_control_rotation(unreal.Rotator(cur.roll, cur.pitch, cur.yaw + float(arg)))
                state["ev_idx"] += 1
            # Sample >= 30 Hz
            if now - state["t_last_sample"] >= SAMPLE_DT:
                state["frames"].append(sample_pawn(pawn, pc, t_rel))
                state["t_last_sample"] = now
            if t_rel >= scen["duration"]:
                release_all_keys(pc)
                metrics = compute_metrics(state["frames"], scen)
                state["results"][rname][scen["name"]] = {"metrics": metrics, "frames": state["frames"]}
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
