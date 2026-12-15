"""Stage E: drive a built character in PIE and judge the gait from recorded bone positions, then keep a
screenshot. Observations are printed with the verdict so a FAIL says what was seen.

python pie_test.py <intake_dir> <skeleton path> --level /Game/_AnimBuild/<Name>/L_<Name> --out <dir>
Prints one line: PIE RESULT PASS | FAIL
"""
import argparse, glob, json, math, os, shutil, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from mcp_client import Editor  # noqa: E402

# stand 1.5 s (PIE start-up hitches pass), forward 6 s, left 3 s, stand 2.5 s
MOVES = [[1.5, 0, 0], [7.5, 1, 0], [10.5, 0, 1], [13.0, 0, 0]]
MOVE_START, MOVE_END = MOVES[0][0], MOVES[2][0]
# --strafe: facing locked forward, then forward 3 s, right 3 s, back 3 s, stand: exercises orientation warping
STRAFE_MOVES = [[1.5, 0, 0], [4.5, 1, 0], [7.5, 0, 1], [10.5, -1, 0], [13.0, 0, 0]]
# --long: stand 1.5 s, forward 10.5 s (crosses the whole slope level: ramp, top, steps), stand
LONG_MOVES = [[1.5, 0, 0], [11.5, 1, 0], [12.0, 1, 0], [14.5, 0, 0]]
# --jump: the default route, jumping while walking forward, while walking left, and standing after the stop
JUMP_MOVES = [[1.5, 0, 0], [7.5, 1, 0], [10.5, 0, 1], [14.0, 0, 0]]
JUMPS = [3.5, 6.0, 9.0, 11.5]
JUMP_ROUTE = False  # set by --jump
# --jump-release: walk forward, jump at 3.5 s, let go of the input in the air (4.0 s; the flight lasts ~0.9 s), land and
# stand (hand test 2026-11-08: the feet kept stepping in place after such a landing)
JUMP_RELEASE_MOVES = [[1.5, 0, 0], [4.0, 1, 0], [8.0, 0, 0]]
JUMP_RELEASE_AT = [3.5]
# --gait: a straight route short enough for a sprint (700 cm/s) to stay on the 52 m test floor
GAIT_MOVES = [[1.5, 0, 0], [4.5, 1, 0], [7.0, 0, 0]]
# --pivot: forward 3.5 s, straight back 3.5 s (a 180-degree reversal at 5.0 s), stand
PIVOT_MOVES = [[1.5, 0, 0], [5.0, 1, 0], [8.5, -1, 0], [11.0, 0, 0]]
PIVOT_AT = 5.0
# --aim-yaw: aiming starts halfway through the forward walk; the chest's turn is the change across that moment
AIM_START = 4.5


# --attack: walk forward, the travelling attack while still walking (input outlasts it, so locomotion resumes moving),
# stop, the attack in place standing
ATTACK_MOVES = [[1.5, 0, 0], [8.5, 1, 0], [8.5, 1, 0], [15.0, 0, 0]]
ATTACK_TIMES = [10.5, 3.0]  # in the order build_attack.py lists them: in place first, travelling second


# --turn (looking-direction mode): stand; the camera turns right 90, left back past 0 to -90, then back to 0 (ALS turn in place)
TURN_MOVES = [[14.0, 0, 0]]
# (the 90 -> -90 jump is exactly 180 deg, a tie: a first turn that stopped at 92.5 deg made the character turn the long
# way round, as ALS's own turn check would, and miss the window. -80 instead fails ALS's own character too (its 180
# turn does not settle within 15 deg), so the route stays as it is and such a run is read as the tie it is)
TURN_YAWS = [[2.0, 90.0], [6.0, -90.0], [10.0, 0.0]]
# the Aiming mode's rotate in place: steps the actor may lag (ALS limits the lag to 100 degrees, and a step past that
# sends its own character the long way round)
AIM_YAWS = [[2.0, 80.0], [6.0, 0.0], [10.0, -80.0]]


# --capture: frames around every action switch, under slomo, from a fixed side camera, to compare with a reference
# character frame by frame (a numeric pass missed a torso that snapped back at the start of a turn in place)
CAPTURE = {
    # stand, run forward (a jump while running), turn left while running, stop
    "move": {"moves": [[1.5, 0, 0], [7.5, 1, 0], [10.5, 0, 1], [13.0, 0, 0]], "jumps": [4.0], "aim_ramps": [], "mode_switches": [],
             "aim_yaws": [], "scripted": [1.5, 4.0, 7.5, 10.5], "offset": [0, 450, 60]},
    # running, velocity direction: bends of 90 (left), 180 (back) and 90 (right), then stop
    "bend": {"moves": [[1.5, 0, 0], [4.0, 1, 0], [6.0, 0, 1], [8.0, -1, 0], [9.5, 0, -1], [11.5, 0, 0]], "jumps": [], "aim_ramps": [],
             "mode_switches": [], "aim_yaws": [], "scripted": [1.5, 4.0, 6.0, 8.0, 9.5], "offset": [0, 450, 60]},
    # the user's test: switch to looking direction, run while the camera turns through every strafe direction, stop, then
    # standing sweeps, slow and fast
    "look": {"moves": [[1.5, 0, 0], [7.5, 1, 0], [13.5, 0, 0]], "jumps": [], "mode_switches": [[1.0, "looking_direction"]], "aim_yaws": [],
             "aim_ramps": [[2.5, 5.0, 0.0, 180.0], [5.0, 7.0, 180.0, -90.0], [9.0, 10.5, -90.0, -20.0], [11.5, 11.8, -20.0, 160.0]],
             "scripted": [1.0, 1.5, 2.5, 5.0, 7.0, 7.5, 9.0, 11.5], "offset": [350, 300, 60]},
    # standing: Tab to looking direction, a camera step right, then a mouse-like sweep left past the front
    "turn": {"moves": [[13.0, 0, 0]], "jumps": [], "mode_switches": [[1.5, "looking_direction"]], "aim_yaws": [[2.5, 90.0]],
             "aim_ramps": [[6.5, 8.0, 90.0, -60.0]], "scripted": [1.5, 2.5, 6.5, 8.0], "offset": [350, 300, 60]},
    # the user's test: looking direction, a camera step starts a turn in place, W pressed as the turn begins (ALS's turn
    # waits ~0.5 s at 90 deg, so W at +0.6 s lands on its first frames)
    "turnmove": {"moves": [[3.1, 0, 0], [5.0, 1, 0], [7.6, 0, 0], [9.0, 1, 0], [11.5, 0, 0]], "jumps": [],  # [until, fwd, right]
                 "mode_switches": [[1.5, "looking_direction"]], "aim_yaws": [[2.5, 90.0], [7.0, -60.0]], "aim_ramps": [],
                 "scripted": [2.5, 3.1, 5.0, 7.0, 7.6, 9.0], "offset": [350, 300, 60]},
}
# --action: ALS's stance and actions on the build. calls: [t, pawn functions (first one it has), condition]; shots: when
# to take the retained screenshots
ACTIONS = {
    # crouch standing, walk forward crouched, stop, walk right, stop, stand up
    "crouch": {"moves": [[3.5, 0, 0], [6.5, 1, 0], [8.0, 0, 0], [10.0, 0, 1], [12.0, 0, 0], [15.0, 0, 0]],
               "calls": [[1.0, "stance_action|crouch", None], [12.0, "stance_action|un_crouch", None]], "shots": [3.2, 5.5]},
    # run, roll, run on, stop
    # (the screenshots before and after the measured part: a HighResShot stalls the editor ~0.4 s, and inside the roll
    # or the flight the stall skipped the roll's lowest frame and cut a flight short, failing the judges on noise)
    "roll": {"moves": [[1.5, 0, 0], [6.5, 1, 0], [8.5, 0, 0]], "calls": [[3.0, "roll_action", None]], "shots": [2.6, 4.6]},
    # walk into the low ledge (at -X) / the high one (at -Y), press jump against it
    "mantle_low": {"moves": [[1.0, 0, 0], [8.0, -1, 0], [9.0, 0, 0]], "calls": [[2.0, "jump_action", "blocked"]], "shots": [0.5, 1.0], "after_call": True},
    "mantle_high": {"moves": [[1.0, 0, 0], [8.0, 0, -1], [10.0, 0, 0]], "calls": [[2.0, "jump_action", "blocked"]], "shots": [0.8, 1.6], "after_call": True},
    # walk into the low ledge, then a plain jump with the input held: the in-air ledge catch (ALS: FallingCatch)
    "catch": {"moves": [[1.0, 0, 0], [8.0, -1, 0], [9.0, 0, 0]], "calls": [[2.0, "jump", "blocked_hold"]], "shots": [0.2, 0.6], "after_call": True},
    # from the top of the low ledge, run and jump toward the high one (the user's case: a plain jump, input held)
    "catch_up": {"moves": [[1.5, 0, 0], [4.5, 1, -1], [5.5, 0, 0]], "teleports": [[0.5, [-400.0, -100.0, 104.0]]],
                 "calls": [[1.8, "jump", None]], "shots": [0.2, 0.6], "after_call": True},
    # from the top of the high ledge, run off its edge and land running (Fall, then Land Movement)
    "fall": {"moves": [[1.5, 0, 0], [4.5, 1, 0], [7.0, 0, 0]], "teleports": [[0.5, [0.0, -500.0, 204.0]]], "calls": [], "shots": [1.2, 6.0]},
    # the same, the input let go at the edge: the landing with no input (Land)
    "drop": {"moves": [[1.5, 0, 0], [2.25, 1, 0], [7.0, 0, 0]], "teleports": [[0.5, [120.0, -500.0, 204.0]]], "calls": [], "shots": [1.2, 4.0]},
    # the low ledge's height on a platform that slides 150 cm sideways while it is climbed (ALS: mantles follow a moving
    # ledge, MantleLedgeLS)
    "mantle_moving": {"moves": [[1.0, 0, 0], [8.0, 0, -1], [9.0, 0, 0]], "teleports": [[0.5, [-500.0, -250.0, 0.0]]],
                      "calls": [[1.5, "jump_action", "blocked"]], "actor_moves": "after_call", "shots": [0.6, 2.2], "after_call": True},
    # (no shot during the approach: a HighResShot stalls ~0.4 s, and the character crossed the 1.3 m to the platform in
    # that one frame without turning to face it, so its forward mantle trace missed: GASP pack, 2026-11-14)
    # ALS's camera: run, swap shoulders, first person, back, then stand with the 2 m ledge right behind (the camera's trace; at
    # 158 cm the camera clears the 1 m one)
    "camera": {"moves": [[1.5, 0, 0], [4.0, 1, 0], [15.0, 0, 0]],
               "calls": [[5.0, "toggle_shoulder", None], [7.0, "toggle_view_mode", None], [8.5, "toggle_view_mode", None],
                         [1.0, "toggle_debug_hud", None]], "teleports": [[9.0, [150.0, -500.0, 0.0]]], "shots": [4.5, 5.8, 7.8],
               "rotation_mode": "looking_direction"},
    # footsteps while walking and running; the AI character wanders meanwhile
    "steps": {"moves": [[1.5, 0, 0], [6.0, 1, 0], [7.5, 0, 0], [12.0, 1, 0], [13.0, 0, 0]], "calls": [], "gait_at": [[1.5, "walking"], [7.5, "running"]],
              "track_npc": True, "shots": [3.0, 9.0]},
    # run, fall into a ragdoll, lie, get up
    "ragdoll": {"moves": [[1.5, 0, 0], [3.0, 1, 0], [12.0, 0, 0]], "calls": [[2.5, "ragdoll_start", None], [6.0, "ragdoll_end", None]],
                "shots": [3.2, 6.6]},
}
CAPTURE_AFTER = [0.0, 0.1, 0.2, 0.35, 0.5, 0.8]
CAPTURE_SLOMO = 0.25


def qconj_rot(q, v):
    x, y, z, w = q
    u = [-x, -y, -z]
    uv = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
    uuv = [u[1] * uv[2] - u[2] * uv[1], u[2] * uv[0] - u[0] * uv[2], u[0] * uv[1] - u[1] * uv[0]]
    return [v[i] + 2 * (w * uv[i] + uuv[i]) for i in range(3)]


EXTRA_INTAKES = []  # the intakes an actions_<N>.json names besides the main one (clips a project supplied)


def clip_tracks(intake, path):
    for d in [intake] + [x for x in EXTRA_INTAKES if x != intake]:
        for f in sorted(glob.glob(os.path.join(d, "anims_*.json"))):
            for a in json.load(open(f, encoding="utf-8"))["anims"]:
                if a["path"] == path:
                    return a
    raise SystemExit(f"NOT DONE: {path} is not in the intake")


def load_attack(arg):
    """--attack: build_attack.py's attack_<N>.json, or build_action.py's actions_<N>.json[@action] (default action
    "attack"): its montages in variant order, triggered through the action component."""
    path, _, action = arg.partition("@")
    d = json.load(open(path, encoding="utf-8"))
    if "actions" not in d:
        return d
    action = action or "attack"
    EXTRA_INTAKES[:] = d.get("intakes", [])
    ms = [m for m in d["montages"] if m["action"] == action]
    if not ms:
        raise SystemExit(f"NOT DONE: {path} has no montages for action {action}")
    return {"montages": ms, "blend_in": ms[0]["blend_in"], "blend_out": ms[0]["blend_out"], "action": action}


def judge_attack(rec, prof, intake, spec, root, mesh_yaw):
    """L5 attack montages: each plays for its length on the slot; while it plays the hands follow the clip (offsets
    from the pelvis in the root's frame, at the montage's own time), the capsule travels what the clip's root motion
    travels (the montage owns the displacement), and locomotion resumes after it."""
    obs, ok = [], True
    ph = prof.get("pelvis_height") or 90.0
    hands = [c["tip"] for c in prof["chains"] if c["role"] == "arm"]
    pel = prof["pelvis"]
    bi, bo = spec["blend_in"], spec["blend_out"]
    c, s_ = math.cos(math.radians(mesh_yaw)), math.sin(math.radians(mesh_yaw))
    for m, tp in zip(spec["montages"], ATTACK_TIMES):
        name, L = m["montage"].rsplit(".", 1)[-1], m["length"]
        on = [r for r in rec if r["t"] >= tp and r.get("montage")]
        first = next((r["t"] for r in rec if r["t"] >= tp), tp)  # a PIE hitch can leave no sample right at tp
        if not on or on[0]["t"] > max(tp, first) + 0.15:
            ok = False
            obs.append(f"FAIL: {name} did not start at {tp:.1f}s")
            continue
        t0 = on[0]["t"]
        run_ = [r for r in rec if r["t"] >= t0]
        end = next((i for i, r in enumerate(run_) if not r.get("montage")), len(run_))
        playing = run_[:end]
        dur = playing[-1]["t"] - t0
        clip = clip_tracks(intake, m["clip"])
        times, tr = clip["times"], clip["tracks"]

        def at(ts):
            return min(range(len(times)), key=lambda k: abs(times[k] - ts))
        errs = []
        for r in playing:
            mp = r.get("mpos")
            if mp is None or not (bi + 0.1 <= mp <= L - bo - 0.1) or any(h not in r for h in hands):
                continue
            k = at(mp)
            cy, sy = math.cos(math.radians(-r["yaw"])), math.sin(math.radians(-r["yaw"]))
            for h in hands:
                d = [tr[h][k][i] - tr[pel][k][i] for i in range(3)]
                d = qconj_rot(tr[root][k][3:], d)  # the clip root's frame: root motion is the capsule's in PIE
                e = [d[0] * c - d[1] * s_, d[0] * s_ + d[1] * c, d[2]]
                w = [r[h][i] - r[pel][i] for i in range(3)]
                errs.append(math.dist([w[0] * cy - w[1] * sy, w[0] * sy + w[1] * cy, w[2]], e))
        errs.sort()
        med = errs[len(errs) // 2] if errs else float("inf")
        i0, i1 = at(0.0), at(min(dur, L))
        clip_travel = hdist(tr[root][i1], tr[root][i0])
        cap_travel = hdist(playing[-1]["pawn"], playing[0]["pawn"])
        travel_ok = abs(cap_travel - clip_travel) <= max(30.0, 0.3 * clip_travel)
        after = [r for r in run_[end:] if r["t"] <= run_[end - 1]["t"] + 1.0] if end < len(run_) else []
        resumed = any(r.get("dbs") and not r.get("montage") for r in after)
        good = abs(dur - L) <= 0.35 and med <= 0.15 * ph and travel_ok and resumed
        ok = ok and good
        obs.append(f"{'ok' if good else 'FAIL'}: {name}: played {dur:.2f} of {L:.2f} s, hands {med:.1f} cm from the clip "
                   f"(median of {len(errs)}), capsule travelled {cap_travel:.0f} cm vs the clip's root {clip_travel:.0f} cm, "
                   f"locomotion after {'yes' if resumed else 'NO'}")
    return ok, obs


def jump_roles(intake):
    """Clip name -> (L1 role, take-off time, earliest allowed landing entry or None), for the jump clips. The landing
    entry is the clip's authored PoseSearchBranchIn where build_posesearch.py found one (GASP's: 1-2 frames before
    touch-down), else the computed touch-down less LAND_ENTRY_TOL."""
    man = json.load(open(os.path.join(intake, "manifest.json"), encoding="utf-8"))["anims"]
    branch_in = {}
    for f in glob.glob(os.path.join(intake, "posesearch_*.json")):
        branch_in.update(json.load(open(f, encoding="utf-8")).get("result", {}).get("branch_in") or {})

    def entry(a):
        name = a["path"].rsplit(".", 1)[-1]
        if name in branch_in:
            return branch_in[name] - 1 / 60
        td = (a.get("features") or {}).get("touchdown")
        return None if td is None else td - LAND_ENTRY_TOL
    return {a["path"].rsplit(".", 1)[-1]: (a["role"], (a.get("features") or {}).get("takeoff"), entry(a))
            for a in man if a.get("capability") == "jump"}


LAND_ENTRY_TOL = 0.05  # s: a landing may be entered one frame before touch-down, where GASP authors its branch-in (0.50 vs 0.54)
AIR_ROLES = ("jump_start", "jump", "fall_loop")  # what may play in flight; a walk-off (fall_start) strides in the air


def judge_jump(rec, prof, jumps, roles=None):
    """L5 jump: each press takes off; in the air the chooser offers the jump databases, after touch-down the landings,
    then locomotion again; the feet leave the ground with the capsule. Continuity is judged over the whole run."""
    obs, ok = [], True
    feet = [f for fs in prof["foot_sets"] for f in fs["feet"]]
    if not any("falling" in r for r in rec):
        return False, ["FAIL: no movement-component readout (falling)"]
    for tj in jumps:
        air = [r for r in rec if tj <= r["t"] <= tj + 3.0]
        up = next((i for i, r in enumerate(air) if r["falling"]), None)
        # a PIE hitch over the press delays the first airborne sample: the window runs 0.3 s past the hitch
        deadline = tj + 0.3
        for a_, b_ in zip(rec, rec[1:]):
            if b_["t"] - a_["t"] > 0.1 and a_["t"] <= deadline and b_["t"] > tj:
                deadline = max(deadline, b_["t"] + 0.3)
        if up is None or air[up]["t"] > deadline:
            ok = False
            obs.append(f"FAIL: jump at {tj:.1f}s: no take-off")
            continue
        down = next((i for i in range(up, len(air)) if not air[i]["falling"]), None)
        if down is None:
            ok = False
            obs.append(f"FAIL: jump at {tj:.1f}s: still in the air after 3 s")
            continue
        flight = air[up:down]
        t_up, t_down = air[up]["t"], air[down]["t"]
        rise = max(r["pawn"][2] for r in flight) - air[up]["pawn"][2]
        foot_rise = max(min(r[f][2] for f in feet) for r in flight) - min(air[up][f][2] for f in feet)
        if any("state" in r for r in flight):
            # ALS-style graph: its state machine's InAir state while flying, a grounded state after
            in_jumps = sum(1 for r in flight if r["t"] >= t_up + 0.1 and r.get("state") == "InAir") / max(
                1, sum(1 for r in flight if r["t"] >= t_up + 0.1))
            lands = True
            back = any(r.get("state") in ("Idle", "Moving_Walk", "Moving_Run", "Moving_Sprint") for r in air[down:] if r["t"] <= t_down + 1.0)
        elif not any("dbs" in r for r in flight):
            # a reference character without a readout: judged from the capsule and the feet only
            in_jumps, lands, back = 1.0, True, True
        else:
            in_jumps = sum(1 for r in flight if r["t"] >= t_up + 0.05 and "Jumps" in r.get("dbs", "")) / max(
                1, sum(1 for r in flight if r["t"] >= t_up + 0.05))
            landed = [r for r in air[down:] if r["t"] <= t_down + 0.3]
            lands = any("Lands" in r.get("dbs", "") for r in landed)
            back = any(r.get("dbs") and "Lands" not in r["dbs"] and "Jumps" not in r["dbs"] for r in air[down:] if r["t"] <= t_down + 1.0)
        played = sorted({r["anim"] for r in flight if r["t"] >= t_up + 0.05 and r.get("anim")})
        wrong = [c for c in played if roles is not None and (roles.get(c) or (None,))[0] not in AIR_ROLES]
        # where each clip was entered in flight: a take-off entered before its take-off frame plays the last stride
        # and the crouch with the capsule already rising (the legs walk in the air)
        entries = [(r["anim"], r["anim_t"]) for i, r in enumerate(flight)
                   if r.get("anim") and "anim_t" in r and (i == 0 or flight[i - 1].get("anim") != r["anim"])]
        early = [(c, t, roles[c][1]) for c, t in entries if roles and (roles.get(c) or (None, None))[1] is not None
                 and roles[c][0] == "jump_start" and t < roles[c][1] - 1 / 30]
        # a landing entered before its touch-down frame plays the end of the fall with the capsule on the ground: the
        # legs hang in the air (one foot 19 cm up for 0.17 s, hand test 2026-11-09)
        after_down = [r for r in air[down:] if r["t"] <= t_down + 1.0]
        land_entries = [(r["anim"], r["anim_t"]) for i, r in enumerate(after_down)
                        if r.get("anim") and "anim_t" in r and (i == 0 or after_down[i - 1].get("anim") != r["anim"])]
        hung = [(c, t, roles[c][2]) for c, t in land_entries if roles and len(roles.get(c) or ()) > 2 and roles[c][0] == "land"
                and roles[c][2] is not None and t < roles[c][2]]
        # GASPALS turns hand IK off in the air (and under a montage): 0 from 0.15 s after take-off to touch-down, back
        # to 1 within 0.4 s on the ground
        ik_air = [r["hand_ik"] for r in flight if r["t"] >= t_up + 0.15 and "hand_ik" in r]
        ik_back = [r["hand_ik"] for r in air[down:] if t_down + 0.4 <= r["t"] <= t_down + 0.6 and "hand_ik" in r]
        ik_ok = not ik_air or (max(ik_air) <= 0.01 and (not ik_back or min(ik_back) >= 0.99))
        good = (rise > 20 and foot_rise > 0.5 * rise and in_jumps >= 0.9 and lands and back and not wrong and not early
                and not hung and ik_ok)
        ok = ok and good
        obs.append(f"{'ok' if good else 'FAIL'}: jump at {tj:.1f}s: air {t_down - t_up:.2f} s, capsule up {rise:.0f} cm, "
                   f"feet up {foot_rise:.0f} cm, jump databases {in_jumps:.0%} of the flight, "
                   f"landing databases {'yes' if lands else 'NO'}, back to locomotion {'yes' if back else 'NO'}; "
                   f"clips in flight: {', '.join(played) or '(not recorded)'}"
                   + (f"; entered at {', '.join(f'{c} {t:.2f}s' for c, t in entries)}" if entries else "")
                   + (f"  FAIL: not take-offs / fall loop: {', '.join(f'{c} ({roles[c][0] if c in roles else None})' for c in wrong)}" if wrong else "")
                   + (f"  FAIL: entered before take-off: {', '.join(f'{c} at {t:.2f}s (takes off {to:.2f}s)' for c, t, to in early)}" if early else "")
                   + (f"; landings entered at {', '.join(f'{c} {t:.2f}s' for c, t in land_entries if (roles.get(c) or (None,))[0] == 'land')}" if roles else "")
                   + (f"; hand IK in the air {max(ik_air):.2f}, back on the ground {min(ik_back) if ik_back else float('nan'):.2f}" if ik_air else "")
                   + ("" if ik_ok else "  FAIL: hand IK should be off in the air and back after landing")
                   + (f"  FAIL: landing entered in its fall: {', '.join(f'{c} at {t:.2f}s (earliest {td:.2f}s)' for c, t, td in hung)}" if hung else ""))
    return ok, obs


def judge_gait(rec, gait, target):
    """--gait run / sprint (AAnimBuildCharacter bWantsRun / bWantsSprint, as Left Ctrl / Left Shift set them): while
    cruising the capsule holds the gait's speed (within 10 %) and the chooser offers that gait's loops (>= 80 %)."""
    win = [r for r in rec if MOVE_START + 1.5 <= r["t"] <= MOVES[1][0]]
    if not win:
        return False, [f"FAIL: gait {gait}: no cruising samples"]
    sp = sorted(r["speed"] for r in win)[len(win) // 2]
    loops = sum(1 for r in win if f"{gait.capitalize()}_Loops" in r.get("dbs", "")) / len(win)
    ok = abs(sp - target) <= 0.1 * target and loops >= 0.8
    return ok, [f"{'ok' if ok else 'FAIL'}: gait {gait}: cruising {sp:.0f} cm/s (target {target:.0f}), {gait.capitalize()}_Loops offered {loops:.0%} of it"]


SLIDE_LIMIT = 105.0  # cm/s: median foot slide on contact frames while cruising; GASPALS' character at run: 62-95


def judge_slide(rec, prof):
    """Feet hold the ground while cruising: on frames where a foot is within 4 cm of its lowest height in the window,
    its horizontal speed (median) stays under SLIDE_LIMIT. Calibrated on GASPALS' own character at run (62-95 cm/s,
    two runs, 2026-11-14); ours ran 120-127 with foot placement in Graph mode."""
    feet = [f for fs in prof["foot_sets"] for f in fs["feet"]]
    air = [r["t"] for r in rec if r.get("falling")]
    # cruising on the ground: no frame within 0.4 s of a flight (a take-off's push and a landing are not slides)
    win = [r for r in rec if MOVE_START + 1.5 <= r["t"] <= MOVES[1][0] and not any(abs(r["t"] - t) <= 0.4 for t in air)]
    obs, ok = [], True
    for f in feet:
        if len(win) < 10:
            continue
        zmin = min(r[f][2] for r in win)
        sp = sorted(math.hypot(b[f][0] - a_[f][0], b[f][1] - a_[f][1]) / (b["t"] - a_["t"])
                    for a_, b in zip(win, win[1:]) if 0 < b["t"] - a_["t"] <= 0.05 and b[f][2] < zmin + 4)
        if not sp:
            continue
        med = sp[len(sp) // 2]
        good = med <= SLIDE_LIMIT
        ok = ok and good
        obs.append(f"slide {f}: {med:.0f} cm/s median on {len(sp)} contact frames" + ("" if good else f"  FAIL: above {SLIDE_LIMIT:.0f}"))
    return ok, obs or ["slide: no contact frames"]


MOVING_ROLES = ("loop", "start", "pivot", "path")


def judge_settled(rec, intake):
    """Stopped means stopped: in the last second, frames with the capsule still (< 5 cm/s, no input, on the ground)
    play no moving clip (loop / start / pivot / path). Letting go of a sprint left Sprint_Loop_F looping on the spot
    to the end of the run while Idles was offered (2026-11-09)."""
    man = json.load(open(os.path.join(intake, "manifest.json"), encoding="utf-8"))["anims"]
    moving = {a["path"].rsplit(".", 1)[-1] for a in man if a.get("capability") == "locomotion" and a.get("role") in MOVING_ROLES}
    end = rec[-1]["t"] if rec else 0
    still = [r for r in rec if r["t"] >= end - 1.0 and r["speed"] < 5 and not (r.get("base_state", 0) & 1) and not r.get("falling")]
    bad = sorted({r["anim"] for r in still if r.get("anim") in moving})
    ok = not bad
    return ok, [f"settled: {'standing clips' if ok else ', '.join(bad)} in the last second with the capsule still"
                + ("" if ok else "  FAIL: a moving clip plays on the spot")]


def judge_aim_mode(rec, press, release):
    """GASPALS' overlay modes (AAnimBuildCharacter::UpdateOverlayMode): relaxed before the aim press, aiming within
    3 frames of it and while it is held, ready within 0.3 s of the release (aiming lasted > 0.75 s), relaxed again
    3 s (+-0.3) after that; the pose shown follows (Relax / Aim / Ready in its name)."""
    modes = [(r["t"], r["overlay_mode"], r.get("overlay") or "") for r in rec if "overlay_mode" in r]
    if not modes:
        return False, ["FAIL: aim mode: no overlay_mode recorded (not an overlay-set build?)"]
    before = {m for t, m, _ in modes if 1.0 <= t < press}
    t_aim = next((t for t, m, _ in modes if t >= press and m == 2), None)
    # within 3 frames of the first frame the key is held (a PIE hitch can sit on the press itself)
    held_rows = [r for r in rec if r.get("aim_on") and r["t"] >= press - 0.05]
    i_aim = next((i for i, r in enumerate(held_rows) if r.get("overlay_mode") == 2), None)
    held = {m for t, m, _ in modes if (t_aim or press) + 0.1 <= t < release}
    t_ready = next((t for t, m, _ in modes if t >= release and m == 1), None)
    t_relax = next((t for t, m, _ in modes if t_ready and t > t_ready and m == 0), None)
    pose = lambda t0, t1: {o for t, _, o in modes if t0 <= t <= t1}
    names_ok = (all("Relax" in o for o in pose(1.0, press - 0.05) if o)
                and t_aim is not None and all("Aim" in o for o in pose(t_aim + 0.05, release - 0.05) if o)
                and t_ready is not None and t_relax is not None and all("Ready" in o for o in pose(t_ready + 0.05, t_relax - 0.05) if o))
    ok = (before == {0} and t_aim is not None and i_aim is not None and i_aim <= 3 and held == {2} and t_ready is not None
          and t_ready - release <= 0.3 and t_relax is not None and abs(t_relax - t_ready - 3.0) <= 0.3 and names_ok)
    fmt = lambda x: "-" if x is None else f"{x:.2f}s"
    return ok, [f"{'ok' if ok else 'FAIL'}: aim mode: relaxed before {press:.1f}s {sorted(before)}, aiming at {fmt(t_aim)} ({i_aim} frames after the key), "
                f"held {sorted(held)}, ready at {fmt(t_ready)} (released {release:.1f}s), relaxed at {fmt(t_relax)}; "
                f"poses {'match the modes' if names_ok else 'do NOT match the modes'}"]


def judge_aim_line(rec, expect, limit=8.0):
    """--aim-line: while aiming with the sweep in, the line from the right hand to the left (the weapon, in the actor
    frame) pitches as the overlay's aim sweep asset has it at this view pitch (sampled from the asset: Rifle 26.9 at
    +40, -1.2 level, -27.8 at -40). A sweep added to a spine already pitched to the view overshoots it."""
    def line(r):
        d = [r["hand_l"][k] - r["hand_r"][k] for k in range(3)]
        return math.degrees(math.atan2(d[2], math.hypot(d[0], d[1])))
    rows = [line(r) for r in rec if r.get("sweep", 0) >= 0.99 and "Aim" in (r.get("overlay") or "") and "hand_l" in r]
    if not rows:
        return False, ["FAIL: aim line: no frames aiming with the sweep in"]
    got = sum(rows) / len(rows)
    ok = abs(got - expect) <= limit
    return ok, [f"{'ok' if ok else 'FAIL'}: aim line: the hands' line pitches {got:.1f} deg over {len(rows)} aiming frames, "
                f"the sweep asset has {expect:.1f} (limit {limit:.0f} off)"]


def judge_crouch(rec, target):
    """--crouch: asked to crouch at 0.5 s, the character is crouched while cruising, holds the crouched forward speed
    (within 10 %) and the chooser offers the crouched databases (>= 80 %)."""
    win = [r for r in rec if MOVE_START + 1.5 <= r["t"] <= MOVES[1][0]]
    if not win:
        return False, ["FAIL: crouch: no cruising samples"]
    crouched = sum(1 for r in win if r.get("crouched")) / len(win)
    dbs = sum(1 for r in win if "_Crouch_" in r.get("dbs", "")) / len(win)
    sp = sorted(r["speed"] for r in win)[len(win) // 2]
    ok = crouched >= 0.99 and dbs >= 0.8 and abs(sp - target) <= 0.1 * target
    out = [f"{'ok' if ok else 'FAIL'}: crouch: crouched {crouched:.0%} of the cruise, crouched databases {dbs:.0%}, "
           f"cruising {sp:.0f} cm/s (target {target:.0f})"]
    # asked at a standstill, the pose itself must go down before the character moves: the capsule and the offered
    # databases did while the standing idle played on (hand test 2026-11-15)
    high = lambda r: r["pelvis"][2] - r["root"][2]
    stand = [high(r) for r in rec if r["t"] < 0.5 and "root" in r]
    still = [high(r) for r in rec if MOVE_START - 0.3 <= r["t"] < MOVE_START and r.get("crouched") and "root" in r]
    if stand and still:
        s0, s1 = sorted(stand)[len(stand) // 2], sorted(still)[len(still) // 2]
        down = s1 <= 0.8 * s0
        ok = ok and down
        out.append(f"{'ok' if down else 'FAIL'}: crouch at a standstill: pelvis {s0:.0f} cm standing, {s1:.0f} cm before moving (limit {0.8 * s0:.0f})")
    return ok, out


def judge_idle_turns(rec, intake):
    """Standing with nothing to turn to plays no turn-in-place clip (GASP offers TurnInPlace only while
    ShouldTurnInPlace). Frames standing (no input, < 5 cm/s) whose actor yaw stays within 5 deg over the next 0.5 s;
    a turn clip entered there turns the legs on the spot (every run started with Idle_turn_right, and a landing stepped
    39 cm on two of them, 2026-11-09)."""
    man = json.load(open(os.path.join(intake, "manifest.json"), encoding="utf-8"))["anims"]
    turns = {a["path"].rsplit(".", 1)[-1] for a in man if a.get("role") == "turn_in_place"}
    bad = []
    for i, r in enumerate(rec):
        if r["t"] < SPAWN_SETTLE or r.get("anim") not in turns or (i and rec[i - 1].get("anim") == r.get("anim")):
            continue
        ahead = [x for x in rec[i:] if x["t"] <= r["t"] + 0.5]
        standing = r["speed"] < 5 and not (r.get("base_state", 0) & 1) and not r.get("falling")
        turned = max(abs((x["yaw"] - r["yaw"] + 180) % 360 - 180) for x in ahead)
        if standing and turned < 5:
            bad.append(f"{r['anim']} at {r['t']:.2f}s")
    ok = not bad
    return ok, [f"idle turns: {'none' if ok else ', '.join(bad)} with nothing to turn to"
                + ("" if ok else "  FAIL: turn-in-place clips while the facing holds")]


LAND_STILL_FRAC = 0.35  # feet travel after a landing with no input, once the capsule stands: one settling step at most
LAND_SETTLE = 0.35      # s after touch-down the landing clip brings the feet in from the air pose (~300 cm/s for ~0.25 s)


def judge_land_still(rec, prof, jumps):
    """A landing with the input let go stands still: once the capsule has stopped (and no input), each foot travels at
    most LAND_STILL_FRAC x pelvis height in the next 1.5 s. A moving landing played on into the standstill steps in
    place (hand test 2026-11-08: 100-340 cm/s of foot speed for 0.7 s with the capsule at 0)."""
    ph = prof.get("pelvis_height") or 90.0
    feet = [f for fs in prof["foot_sets"] for f in fs["feet"]]
    ok, obs = True, []
    for tj in jumps:
        after = [r for r in rec if r["t"] >= tj]
        down = next((i for i in range(1, len(after)) if after[i - 1].get("falling") and not after[i].get("falling")), None)
        if down is None:
            ok = False
            obs.append(f"FAIL: land still after the jump at {tj:.1f}s: no landing")
            continue
        still = next((r["t"] for r in after[down:] if r["speed"] < 5 and not (r.get("base_state", 0) & 1)), None)
        if still is None:
            ok = False
            obs.append(f"FAIL: land still after the jump at {tj:.1f}s: the capsule never stopped")
            continue
        # from when the landing has settled: the feet come in from the air pose first (a hitch over those frames had
        # hidden them, reading 4-8 cm; measured, 30-60 cm, 2026-11-09)
        t0 = max(still, after[down]["t"] + LAND_SETTLE)
        win = [r for r in after[down:] if t0 <= r["t"] <= t0 + 1.5]
        travel = {f: sum(math.dist(b[f][:2], a_[f][:2]) for a_, b in zip(win, win[1:]) if b["t"] - a_["t"] <= 0.1) for f in feet}
        clips = sorted({r["anim"] for r in win if r.get("anim")})
        good = max(travel.values()) <= LAND_STILL_FRAC * ph
        ok = ok and good
        obs.append(f"{'ok' if good else 'FAIL'}: land still after the jump at {tj:.1f}s: landed {after[down]['t']:.2f}s, capsule stopped "
                   f"{still:.2f}s; from {t0:.2f}s feet travel " + ", ".join(f"{f} {v:.0f} cm" for f, v in travel.items()) + f" in 1.5 s; clips {', '.join(clips)}"
                   + ("" if good else f"  FAIL: above {LAND_STILL_FRAC * ph:.0f} cm (stepping in place)"))
    return ok, obs


def judge_aim(rec, aim_yaw, aim_start, faces_view):
    """Aiming eases in: the anim instance's AimYaw follows the view without a jump in one frame (set straight from the
    view, a 90-degree look snapped the spine round in one frame, 2026-11-08). With the aim key held through the input
    (faces_view) the body turns to the view and the spine's twist goes back toward 0; otherwise the twist settles at
    the look angle."""
    after = [r for r in rec if r["t"] >= aim_start - 0.1 and "aim_yaw" in r]
    if len(after) < 3:
        return False, ["FAIL: aim: AimYaw not recorded"]
    worst = 0.0
    for p, r in zip(after, after[1:]):
        dt = max(r["t"] - p["t"], 1e-3)
        # FInterpTo at speed 10 moves 10 * dt of the gap per frame: allow 1.5x that, and 1 degree of mouse noise
        worst = max(worst, abs(r["aim_yaw"] - p["aim_yaw"]) / (abs(aim_yaw) * min(1.0, 15 * dt) + 1.0))
    settle = [r for r in after if r["t"] >= aim_start + 1.5]
    end = settle[-1] if settle else after[-1]
    peak = max(abs(r["aim_yaw"]) for r in after)
    if faces_view:
        body_off = abs((end["yaw"] - aim_yaw + 540) % 360 - 180)
        settled = body_off <= 15 and abs(end["aim_yaw"]) <= 15
        tail = f"body {end['yaw']:.0f} deg at {end['t']:.1f}s ({body_off:.0f} off the view), twist back to {end['aim_yaw']:.0f}"
    else:
        reach = next((r["t"] for r in after if abs(r["aim_yaw"]) >= 0.9 * abs(aim_yaw)), None)
        settled = reach is not None and reach <= aim_start + 0.6
        tail = f"twist reached 90 % at {reach:.2f}s" if reach is not None else "twist never reached 90 %"
    good = worst <= 1.0 and settled
    return good, [f"{'ok' if good else 'FAIL'}: aim {aim_yaw:.0f} deg at {aim_start:.1f}s: largest one-frame twist step "
                  f"{worst:.2f} of the allowed, peak twist {peak:.0f}; {tail}"]


def judge_aim_stand(rec, steps, limit=70.0, rip_angle=50.0):
    """ALS aiming standing still (AAlsCharacter::ConstrainAimingRotation + rotate in place), aim key held through the
    input: a look inside the rotate-in-place angle leaves the body where it is (only the spine turns); a wider look
    drags the body so it never trails the view by more than the limit, and rotate in place brings it back inside
    rip_angle, not onto the view. The engine's controller-desired rotation (2026-11-08) turned the body at a constant
    rate onto the view whatever the angle: it fails the first and the last check."""
    obs, ok = [], True
    aimed = [r for r in rec if r.get("aim_on")]
    if len(aimed) < 10:
        return False, ["FAIL: aim stand: view not recorded"]
    off = lambda r: (r["view_yaw"] - r["yaw"] + 540) % 360 - 180
    _, small, _ = steps[0]
    t1 = steps[1][0]
    base = aimed[0]["yaw"]
    still = [r for r in aimed if r["t"] < t1]
    drift = max(abs((r["yaw"] - base + 540) % 360 - 180) for r in still)
    good = drift <= 3.0
    ok &= good
    obs.append(f"{'ok' if good else 'FAIL'}: aim stand: look {small:.0f} deg (inside {rip_angle:.0f}): body moved {drift:.1f} deg (only the spine turns)")
    wide = [r for r in aimed if r["t"] >= t1 + 0.1]
    trail = max(abs(off(r)) for r in wide)  # view_yaw: the view the character saw that frame (pie_editor)
    good = trail <= limit + 0.5
    ok &= good
    obs.append(f"{'ok' if good else 'FAIL'}: aim stand: wide look: the view trails the body by at most {trail:.1f} deg (limit {limit:.0f})")
    end = wide[-1]
    good = 25.0 <= abs(off(end)) <= rip_angle + 5.0
    ok &= good
    obs.append(f"{'ok' if good else 'FAIL'}: aim stand: settles {abs(off(end)):.0f} deg off the view at {end['t']:.1f}s "
               f"(rotate in place stops inside {rip_angle:.0f}; onto the view would be the engine's turn)")
    step = max((abs((b["yaw"] - a["yaw"] + 540) % 360 - 180) / max(b["t"] - a["t"], 1e-3) for a, b in zip(wide, wide[1:])), default=0.0)
    rip = sum(1 for r in wide if r.get("rip"))
    good = step <= 600.0
    ok &= good
    obs.append(f"{'ok' if good else 'FAIL'}: aim stand: fastest body turn {step:.0f} deg/s; rotating in place {rip} frames")
    return ok, obs


def hdist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def judge(rec, prof, ref_reach):
    feet = [f for fs in prof["foot_sets"] for f in fs["feet"]]
    pel = prof["pelvis"]
    obs, ok = [], True
    # gait statistics on the ground only: in the air and 0.5 s after touch-down the feet neither plant nor swing
    # (ALS's own character "failed" the jump route on planted share before this)
    air_t = [r["t"] for r in rec if r.get("falling")]
    grounded = lambda t: not any(-0.05 <= t - ta <= 0.5 for ta in air_t)
    moving = [r for r in rec if MOVE_START <= r["t"] < MOVE_END and grounded(r["t"])]
    # path length: a there-and-back route (--pivot) ends where it started
    travel = sum(hdist(a["pawn"], b["pawn"]) for a, b in zip(moving, moving[1:]))
    obs.append(f"pawn travelled {travel:.0f} cm in {MOVE_END - MOVE_START:.0f} s of input")
    if travel < 100:
        ok = False
        obs.append("FAIL: the character did not move")
    for f in feet:
        sp = []
        for a, b in zip(moving, moving[1:]):
            dt = max(b["t"] - a["t"], 1e-3)
            sp.append((hdist(a[f], b[f]) / dt, b["speed"]))
        cruise = [(v, s) for v, s in sp if s > 50]
        planted = sum(1 for v, s in cruise if v < 0.25 * s)
        swing = sum(1 for v, s in cruise if v > 0.75 * s)
        onsets = sum(1 for (v0, s0), (v1, s1) in zip(cruise, cruise[1:]) if v0 >= 0.25 * s0 and v1 < 0.25 * s1)
        n = max(1, len(cruise))
        reach = [math.dist(r[f], r[pel]) for r in rec]
        obs.append(f"{f}: planted {planted / n:.0%}, swinging {swing / n:.0%}, {onsets} plants; "
                   f"reach {min(reach):.0f}-{max(reach):.0f} cm (rest {ref_reach[f]:.0f})")
        # 15 % calibrated on GASP's character. With four jumps only ~4 s of ground frames remain and ALS's own character
        # reads 14-17 % depending on the landing window: there the floor is 10 % (gait is judged on the other routes)
        floor = 0.10 if JUMP_ROUTE else 0.15
        if planted / n < floor or swing / n < floor or onsets < 2:
            ok = False
            obs.append(f"FAIL: {f} does not alternate planted and swinging")
        if max(reach) > 1.5 * ref_reach[f] or min(reach) < 0.3 * ref_reach[f]:
            ok = False
            obs.append(f"FAIL: {f} leaves its leg's reach")
    return ok, obs


SPAWN_SETTLE = 0.25  # s; our builds turn the pelvis ~40° on the very first frame after spawn (GASP's does not)


def judge_continuity(rec, prof, share=0.005):
    """Motion must be continuous, not drift-and-snap. Calibrated on GASP's own SandboxCharacter_CMC, which scores 0 on
    all four. Thresholds scale with the rig (pelvis height). Not for procedural gaits: there the pelvis leads the
    capsule and feet step fast by design (Epic's own Walker 'fails' it)."""
    ph = prof.get("pelvis_height") or 90.0
    pel = prof["pelvis"]
    feet = [f for fs in prof["foot_sets"] for f in fs["feet"]]
    legs = sorted((c for c in prof["chains"] if c["role"] == "leg"), key=lambda c: c["side"])
    hips = [c["start"] for c in legs] if len(legs) == 2 else []  # bipeds; other rigs: no yaw score
    arms = sorted((c for c in prof["chains"] if c["role"] == "arm"), key=lambda c: c["side"])
    shoulders = [c["start"] for c in arms] if len(arms) == 2 else []
    jumps = yaw_jumps = teleports = shoulder_snaps = n = 0
    when = []  # where the teleports and yaw jumps are (s)
    recent = []  # (t, capsule speed) over the last 0.5 s
    off = []
    last_air = last_montage = -1e9
    land_vz = 0.0
    # a hitch is long against this run's own frames, not against a fixed 50 ms: with a second editor busy on the machine
    # (2026-11-17) the roll ran 8 ms frames with clusters of 46-49 ms ones, and one read as a 37 deg "shoulder jump"
    # mid-roll (ALS's roll spins ~750 deg/s). 3 x the median frame, kept between 25 and 50 ms
    dts = sorted(b["t"] - a["t"] for a, b in zip(rec, rec[1:]) if b["t"] > a["t"])
    hitch = min(0.05, max(0.025, 3 * dts[len(dts) // 2])) if dts else 0.05
    for a, b in zip(rec, rec[1:]):
        if b.get("falling"):
            last_air = b["t"]
            land_vz = abs(b.get("vz", 0.0))
        if b.get("montage") or b.get("state") in ("Roll", "GetUp", "Mantle"):
            last_montage = b["t"]  # (an ALS action is a montage too: its clip moves the pelvis against the capsule)
        dt = b["t"] - a["t"]
        # a hitch, or the spawn frame (reference pose -> first pose). Over 50 ms a single frame says nothing about
        # continuity: a roll spins ~500 deg/s and one 88 ms frame (three editors on the machine, 2026-11-16) read as a
        # 59 deg "shoulder jump" and a 12 cm "pelvis jump"; the per-frame limits assume the usual ~9 ms frames
        if dt <= 0 or dt > hitch or a["t"] < SPAWN_SETTLE:
            if off and off[-1] is not None:
                off.append(None)  # breaks the snap window
            continue
        n += 1
        ps = math.hypot(b["pawn"][0] - a["pawn"][0], b["pawn"][1] - a["pawn"][1]) / dt
        ra = (a[pel][0] - a["pawn"][0], a[pel][1] - a["pawn"][1])
        rb = (b[pel][0] - b["pawn"][0], b[pel][1] - b["pawn"][1])
        # in the capsule's own frame: a turning actor swings a pelvis that sits off its centre (crouched: ahead of
        # it) without the pose moving at all. A crouched start sideways turned the actor 90 deg in ~0.15 s and that
        # swing alone read as 12 "jumps" (the speed went 150 -> 200, ALS's crouch run, and the turn with it)
        if "yaw" in a and "yaw" in b:
            def _local(v, yaw):
                c_, s_ = math.cos(math.radians(-yaw)), math.sin(math.radians(-yaw))
                return (v[0] * c_ - v[1] * s_, v[0] * s_ + v[1] * c_)
            step_l = math.dist(_local(rb, b["yaw"]), _local(ra, a["yaw"]))
        else:
            step_l = None
        # take-off and landing move the pelvis fast against the capsule by design: GASP's own character peaks at
        # ~214 cm/s (2.4 x pelvis height) right after take-off, so in the air and 0.5 s after touch-down the limit is 3 x
        limit = (3.0 if b["t"] - last_air <= 0.5 else 1.6) * ph
        # a turning capsule swings an offset pelvis round it (offset root bone lets the mesh lag the capsule's yaw):
        # offset x turn rate is the turn, not a jump. Crouched, GASPALS' loops hold the pelvis ~25 cm off the root and
        # a 90 deg turn read 150-350 cm/s against 149 (2026-11-14); standing, the offset is ~9 cm
        turn_rate = math.radians(abs((b.get("yaw", 0.0) - a.get("yaw", 0.0) + 180) % 360 - 180)) / dt
        if hips and all(h in a and h in b for h in hips):
            # the body's own turn (hip line): offset root bone brings the mesh round after the capsule has stopped
            hip = lambda r: math.degrees(math.atan2(r[hips[1]][1] - r[hips[0]][1], r[hips[1]][0] - r[hips[0]][0]))
            turn_rate = max(turn_rate, math.radians(abs((hip(b) - hip(a) + 180) % 360 - 180)) / dt)
        limit += turn_rate * math.hypot(*rb)
        step = math.hypot(rb[0] - ra[0], rb[1] - ra[1]) if step_l is None else step_l
        if b["t"] - last_montage <= 0.5:
            # a montage moves the pelvis against the capsule as its clip does (GASP's character: 10-17 frames over
            # the speed limit on the same montages, the pose itself checked by judge_attack); a pop is one big frame.
            # GASP's largest step on them is 4 cm
            if step > 0.08 * ph:
                jumps += 1
        elif step / dt > limit:  # pelvis moving against the capsule
            jumps += 1
        off.append(math.hypot(*rb))
        if hips and all(h in a and h in b for h in hips):
            # pelvis heading from the hip line (left leg start -> right leg start), relative to the capsule: positions
            # only, so no Euler wrap (the UE5 pelvis bone's X points up; its Euler yaw flips and flagged GASP's own
            # character). A jump is a large turn within one frame; a walking pelvis swings ~±20° per step.
            def heading(r):
                return math.degrees(math.atan2(r[hips[1]][1] - r[hips[0]][1], r[hips[1]][0] - r[hips[0]][0])) - r.get("yaw", 0.0)
            turn = abs((heading(b) - heading(a) + 540) % 360 - 180)
            # a capsule that turns at once (GASPALS' RotationRate yaw -1, turning to the movement) swings the frame the
            # heading is read in; Offset Root Bone holds the mesh where it was, so judge that frame in the world
            # (hand test 2026-11-17: every 90 / 180 deg route turn read as a pelvis-yaw jump)
            if abs((b.get("yaw", 0.0) - a.get("yaw", 0.0) + 540) % 360 - 180) > 10.0:
                turn = abs((heading(b) + b.get("yaw", 0.0) - heading(a) - a.get("yaw", 0.0) + 540) % 360 - 180)
            # a jump turns far AND fast: GASP's own pelvis peaks at ~270°/s; a fixed per-frame angle flagged long frames
            # not across a stalled frame (dt > 50 ms: the harness' poll stalls PIE every 3 s): through a turn the
            # offset root bone settles differently after a 97 ms frame, 73 deg in it (run reversal at 5.6 s, 2026-11-16)
            if turn > 10.0 and turn / dt > 600.0 and dt <= 0.05:
                yaw_jumps += 1
                when.append(f"{b['t']:.2f} pelvis yaw")
        if shoulders and all(h in a and h in b for h in shoulders):
            # the upper body, same rule: a torso that snaps back (a montage wiping the look toward the camera) jumps here
            def sheading(r):
                return math.degrees(math.atan2(r[shoulders[1]][1] - r[shoulders[0]][1], r[shoulders[1]][0] - r[shoulders[0]][0])) - r.get("yaw", 0.0)
            sturn = abs((sheading(b) - sheading(a) + 540) % 360 - 180)
            if sturn > 10.0 and sturn / dt > 600.0:
                shoulder_snaps += 1
        for f in feet:
            # faster than any swing at this speed, against the capsule: in the world frame a standing take-off's
            # launch (~420 cm/s up) counted as foot speed (5-6 false flags per standing jump, 2026-11-09); a roll
            # swings the feet over the body: not counted there
            rel = [(b[f][k] - b["pawn"][k]) - (a[f][k] - a["pawn"][k]) for k in range(3)]
            # at touch-down the capsule stops while the landing clip's feet still fall their last frame (entered at its
            # branch-in, one frame before its touch-down): their speed against the capsule is the fall speed
            touch = land_vz if 0 < b["t"] - last_air <= 0.15 else 0.0
            # the capsule's speed over the last 0.5 s: a reversal brakes it to zero in ~0.25 s while the pivot clip's
            # legs still swing at the gait's pace (Run_Turn_L_135_Lfoot's own foot peaks at 859 cm/s against its
            # root; at the capsule's momentary 20 cm/s the limit was 665, 2026-11-16)
            recent.append((b["t"], ps))
            while recent and recent[0][0] < b["t"] - 0.5:
                recent.pop(0)
            if math.sqrt(sum(x * x for x in rel)) / dt > 3 * max(v for _, v in recent) + 6.5 * ph + touch and b.get("state") != "Roll":
                teleports += 1
                when.append(f"{b['t']:.2f} {f}")
    # over 5 consecutive frames only: a window that spans a PIE hitch (a skipped frame) compares poses ~0.4 s apart
    snaps = sum(1 for i in range(5, len(off)) if off[i] is not None and None not in off[i - 5:i]
                and off[i - 5] - off[i] > 0.16 * ph)
    n = max(n, 1)
    has_hips = bool(hips) and all(h in rec[0] for h in hips)
    obs = [f"continuity: pelvis jumps {jumps}, snap-backs {snaps}, pelvis-yaw jumps {yaw_jumps if has_hips else 'n/a'}, "
           f"shoulder-yaw jumps {shoulder_snaps if shoulders and shoulders[0] in rec[0] else 'n/a'}, foot teleports {teleports} "
           f"in {n} frames; max pelvis offset {max((o for o in off if o is not None), default=0):.0f} cm"]
    if when:
        obs.append("continuity at: " + ", ".join(when[:10]))
    ok = snaps == 0 and yaw_jumps == 0 and shoulder_snaps == 0 and jumps <= share * n and teleports <= share * n
    if not ok:
        obs.append("FAIL: motion is not continuous (drift and snap, or teleports)")
    return ok, obs


def judge_ground(rec, prof, rest_height):
    """On uneven ground a planted foot must rest on the surface: its height above the traced ground should stay
    near its reference-pose height. Reported for slopes / steps (--ground)."""
    feet = [f for fs in prof["foot_sets"] for f in fs["feet"]]
    errs = []
    for a, b in zip(rec, rec[1:]):
        dt = b["t"] - a["t"]
        if dt <= 0 or dt > 0.1:
            continue
        ps = math.hypot(b["pawn"][0] - a["pawn"][0], b["pawn"][1] - a["pawn"][1]) / dt
        for f in feet:
            g = b.get(f + "_ground")
            if g is None or ps < 20:
                continue
            if math.dist(a[f], b[f]) / dt < max(20.0, 0.25 * ps):  # planted
                errs.append(abs(b[f][2] - g - rest_height[f]))
    if not errs:
        return True, ["ground: no planted samples with a ground trace"]
    errs.sort()
    p50, p90 = errs[len(errs) // 2], errs[int(0.9 * (len(errs) - 1))]
    ph = prof.get("pelvis_height") or 90.0
    ok = p90 <= 0.1 * ph
    return ok, [f"ground: planted foot height error median {p50:.1f} cm, 90% {p90:.1f} cm over {len(errs)} samples"
                + ("" if ok else f"  FAIL: above {0.1 * ph:.1f} cm (feet float or sink)")]


def expected_overlay(intake, prof, spec, mesh_yaw):
    """Hand positions relative to the pelvis in the overlay frame (from the intake's sampled tracks), turned into the
    actor's frame (the mesh is yawed by mesh_yaw degrees inside the actor)."""
    path, _, t = spec.partition("@")
    t = float(t or 0.0)
    for f in sorted(glob.glob(os.path.join(intake, "anims_*.json"))):
        for a in json.load(open(f, encoding="utf-8"))["anims"]:
            if a["path"] == path:
                i = min(range(len(a["times"])), key=lambda k: abs(a["times"][k] - t))
                c, s_ = math.cos(math.radians(mesh_yaw)), math.sin(math.radians(mesh_yaw))
                out = {}
                for h in [c_["tip"] for c_ in prof["chains"] if c_["role"] == "arm"]:
                    d = [a["tracks"][h][i][k] - a["tracks"][prof["pelvis"]][i][k] for k in range(3)]
                    out[h] = [d[0] * c - d[1] * s_, d[0] * s_ + d[1] * c, d[2]]
                return out
    raise SystemExit(f"NOT DONE: {path} is not in the intake")


def judge_overlay(rec, prof, expected, ref=None):
    """The upper body holds the overlay pose while the legs keep walking: each hand's offset from the pelvis, in the
    actor's frame, stays near the overlay's. With a reference recording in the same state (ref), against the
    reference's own figure, 3 cm over it allowed: ALS's character itself runs 20.7 cm off its Barrel pose (the sheet
    turns the right hand's IK on crouched only), above the fixed limit."""
    ph = prof.get("pelvis_height") or 90.0
    ref_med = None
    if ref:
        ref_ok, ref_obs = judge_overlay(ref, prof, expected)
        ref_med = float(ref_obs[0].split("hands ")[1].split(" cm")[0]) if ref_obs and "hands " in ref_obs[0] else None
    errs = []
    for r in rec:
        if not (MOVE_START + 1.0 <= r["t"] <= MOVE_END) or any(h not in r for h in expected):
            continue
        c, s_ = math.cos(math.radians(-r.get("yaw", 0.0))), math.sin(math.radians(-r.get("yaw", 0.0)))
        for h, e in expected.items():
            d = [r[h][k] - r[prof["pelvis"]][k] for k in range(3)]
            local = [d[0] * c - d[1] * s_, d[0] * s_ + d[1] * c, d[2]]
            errs.append(math.dist(local, e))
    if not errs:
        return False, ["FAIL: overlay check had no hand samples"]
    errs.sort()
    med = errs[len(errs) // 2]
    limit = max(0.15 * ph, ref_med + 3.0) if ref_med is not None else 0.15 * ph
    ok = med <= limit
    obs = [f"overlay: hands {med:.1f} cm (median) from the overlay pose" + (f" (the reference {ref_med:.1f})" if ref_med is not None else "")
           + ("" if ok else f"  FAIL: above {limit:.1f} cm")]
    # the hands against each other (what hand IK is for: a two-handed pose keeps its grip while the arms are layered apart)
    hs = list(expected)
    if len(hs) == 2:
        want = math.dist(expected[hs[0]], expected[hs[1]])
        gaps = sorted(abs(math.dist(r[hs[0]], r[hs[1]]) - want) for r in rec if MOVE_START + 1.0 <= r["t"] <= MOVE_END and all(h in r for h in hs))
        if gaps:
            g = gaps[len(gaps) // 2]
            obs.append(f"overlay: the hands are {g:.1f} cm (median) off the pose's distance from each other ({want:.0f} cm)")
    return ok, obs


def torso(r, prof):
    """Torso lean in the actor's frame (deg): forward (+) / back, right (+) / left, from the pelvis -> head line."""
    pel, head = prof["pelvis"], prof.get("head")
    if not head or head not in r:
        return None
    d = [r[head][i] - r[pel][i] for i in range(3)]
    c, s_ = math.cos(math.radians(-r["yaw"])), math.sin(math.radians(-r["yaw"]))
    fx, fy = d[0] * c - d[1] * s_, d[0] * s_ + d[1] * c
    return math.degrees(math.atan2(fx, d[2])), math.degrees(math.atan2(fy, d[2]))


def clip_lean(intake, skeleton, gait):
    """The forward lean (deg, head over pelvis) each of the pack's cycles of a gait is authored with, per direction
    {F, B, L, R}, as the ALS builder picks them. GASP's run F leans 28.8 deg, ALS's 11.4; GASP's strafes far less than
    its forward run. Across packs the lean is judged beyond these."""
    import build_als
    man, prof, skel, tracks = build_als.load(intake, skeleton)
    fam = build_als.anchor_family(man, "stand")
    cyc = build_als.pick_cycles(man, "stand", tracks, prof["pelvis"], tuple(prof.get("forward") or (0, 1, 0)), fam)
    by_dir = cyc.get(gait) or cyc.get("run") or next(iter(cyc.values()), {})
    out = {}
    for d in ("F", "B", "L", "R"):
        t = by_dir.get(d) and tracks.get(by_dir[d]["path"], {}).get("tracks")
        if t and "head" in t:
            v = [math.degrees(math.atan2(h[1] - p[1], h[2] - p[2])) for h, p in zip(t["head"], t[prof["pelvis"]])]
            out[d] = sum(v) / len(v)
    return out


def judge_posture(rec, prof, ref, baseline=None):
    """The torso leans like the reference character's on the same route: median forward and sideways lean while
    cruising, within 4 degrees. A lean taken from the input acceleration held the body forward on every route and no
    other check saw it (the user did). baseline = (this pack's, the reference pack's) per-direction authored lean
    (clip_lean): a reference from another pack is compared by how far each leans beyond its own cycle for the
    direction it is moving in, sample by sample."""
    def stats(rr, base):
        fw, sd = [], []
        for q, r in zip(rr, rr[1:]):
            if MOVE_START + 1.5 <= r["t"] <= MOVE_END - 0.5 and r["speed"] > 50 and not r.get("falling"):
                t = torso(r, prof)
                if t:
                    b = 0.0
                    if base:
                        # the direction of travel in the actor's frame picks the cycle whose authored lean is expected
                        vx, vy = r["pawn"][0] - q["pawn"][0], r["pawn"][1] - q["pawn"][1]
                        a = (math.degrees(math.atan2(vy, vx)) - r["yaw"] + 540) % 360 - 180
                        d = "F" if abs(a) <= 45 else ("B" if abs(a) >= 135 else ("R" if a > 0 else "L"))
                        b = base.get(d, base.get("F", 0.0))
                    fw.append(t[0] - b)
                    sd.append(t[1])
        if not fw:
            return None
        fw.sort()
        sd.sort()
        return fw[len(fw) // 2], sd[len(sd) // 2]
    a, b = stats(rec, baseline and baseline[0]), stats(ref, baseline and baseline[1])
    if not a or not b:
        return True, ["posture: no head track to compare (record the head bone)"]
    ok = abs(a[0] - b[0]) <= 4.0 and abs(a[1] - b[1]) <= 4.0
    what = "beyond each pack's own cycles, " if baseline else ""
    return ok, [f"posture: torso lean forward {what}{a[0]:.1f} / side {a[1]:.1f} deg vs the reference's {b[0]:.1f} / {b[1]:.1f}"
                + ("" if ok else "  FAIL: leans unlike the reference (> 4 deg)")]


def settle_roll(rec, prof):
    """Range (deg) of the shoulder line's roll in the 2.5 s after the last stop (speed falls through 30 cm/s)."""
    arms = sorted((c for c in prof["chains"] if c["role"] == "arm"), key=lambda c: c["side"])
    if len(arms) != 2:
        return None
    sl, sr = arms[0]["start"], arms[1]["start"]
    stops = [i for i in range(1, len(rec)) if rec[i - 1]["speed"] > 30 >= rec[i]["speed"] and sl in rec[i]]
    if not stops:
        return None
    t0 = rec[stops[-1]]["t"]
    rr = [math.degrees(math.atan2(r[sr][2] - r[sl][2], math.hypot(r[sr][0] - r[sl][0], r[sr][1] - r[sl][1])))
          for r in rec[stops[-1]:] if r["t"] <= t0 + 2.5]
    return max(rr) - min(rr) if rr else None


def judge_settle(rec, prof, ref):
    """After a stop the upper body settles like the reference's: the shoulder line rolls within the reference's range
    + 6 deg. Stop additives applied in the wrong space rocked ours -12 -> +11.5 deg (ALS +-3) and no check saw it
    (the user did: "like a tumbler")."""
    a, b = settle_roll(rec, prof), settle_roll(ref, prof)
    if a is None or b is None:
        return True, []
    ok = a <= b + 6.0
    return ok, [f"settle: shoulders roll {a:.1f} deg in 2.5 s after the stop vs the reference's {b:.1f}"
                + ("" if ok else "  FAIL: the upper body rocks after stopping")]


def spine_bend(rec, prof):
    """How much a turn bends the spine beyond straight running (deg): median |shoulder-line roll - hip-line roll|
    while turning (yaw rate > 30 deg/s) minus the same while running straight. A pack's own run can carry it (GASP's
    shoulders counter-roll ~7 deg on a straight line, ALS's ~1); a turn should not add to it."""
    arms = sorted((c for c in prof["chains"] if c["role"] == "arm"), key=lambda c: c["side"])
    legs = sorted((c for c in prof["chains"] if c["role"] == "leg"), key=lambda c: c["side"])
    if len(arms) != 2 or len(legs) != 2:
        return None
    def roll(r, a, b):
        return math.degrees(math.atan2(r[b][2] - r[a][2], math.hypot(r[b][0] - r[a][0], r[b][1] - r[a][1])))
    turn, straight = [], []
    for q, r in zip(rec, rec[1:]):
        dt = r["t"] - q["t"]
        if dt <= 0 or dt > 0.1 or r["speed"] < 100 or r.get("falling") or arms[0]["start"] not in r:
            continue
        v = abs(roll(r, arms[0]["start"], arms[1]["start"]) - roll(r, legs[0]["start"], legs[1]["start"]))
        (turn if abs((r["yaw"] - q["yaw"] + 540) % 360 - 180) / dt > 30.0 else straight).append(v)
    if len(turn) < 10 or len(straight) < 10:
        return None
    turn.sort()
    straight.sort()
    return turn[len(turn) // 2] - straight[len(straight) // 2]


def judge_bank(rec, prof, ref):
    """In a turn the body banks like the reference's: what the turn adds to the spine's bend (shoulders against hips)
    stays within the reference's + 2 deg. A procedural lean on the spine alone kept the hips level and bent the
    shoulders into every turn (the user: the upper body tilts oddly; GASP pack, +6 deg)."""
    a, b = spine_bend(rec, prof), spine_bend(ref, prof)
    if a is None or b is None:
        return True, []
    ok = a <= b + 2.0
    return ok, [f"bank: turns bend the spine {a:+.1f} deg beyond straight running (shoulders vs hips) vs the reference's {b:+.1f}"
                + ("" if ok else "  FAIL: the upper body leans over level hips")]


def foot_pops(rec, prof):
    """Single-frame vertical foot pops while the capsule stands (turn in place): a foot whose height changes by more
    than 1 cm against its neighbours' trend within one frame (< 40 ms). ALS's own character: 0 on the turn routes;
    ours 9-18 (the user saw the legs twitch at a turn's start, middle and end)."""
    feet = [f for fs in prof["foot_sets"] for f in fs["feet"]]
    n = 0
    for a, b, c in zip(rec, rec[1:], rec[2:]):
        if c["t"] - a["t"] > 0.04 or b["speed"] > 30 or a["t"] < SPAWN_SETTLE + 0.5:
            continue
        # by velocity: the recorder's samples are not evenly spaced (two in one game frame are 0-3 ms apart, the next
        # 26-35 ms), and a foot moving steadily then shows unequal steps. GASP's fast turn clips read as 4 "pops" that
        # way (steps of 0.2 and 2.4 cm over 3 and 26 ms: 67 and 92 cm/s)
        d1, d2 = b["t"] - a["t"], c["t"] - b["t"]
        if d1 < 1e-4 or d2 < 1e-4:  # the same game frame sampled twice
            continue
        for f in feet:
            if abs((b[f][2] - a[f][2]) / d1 - (c[f][2] - b[f][2]) / d2) * min(d1, d2) > 1.0:
                n += 1
    return n


def judge_pops(rec, prof, ref=None):
    a = foot_pops(rec, prof)
    b = foot_pops(ref, prof) if ref else 0
    ok = a <= b + 2
    return ok, [f"pops: {a} single-frame foot pops while standing vs the reference's {b}"
                + ("" if ok else "  FAIL: the feet twitch while turning in place")]


def _starts(rec):
    """Indices where the character starts moving from a stand of at least 0.3 s."""
    out, still = [], None
    for i, r in enumerate(rec):
        if r["speed"] < 20.0:
            still = r["t"] if still is None else still
        else:
            if still is not None and r["t"] - still >= 0.3 and r["speed"] > 50.0:
                out.append(i)
            if r["speed"] > 50.0:
                still = None
    return out


def _start_lean(rec, prof, i, dur):
    """Forward torso lean while starting (the first `dur` seconds) minus the lean once up to speed, in degrees."""
    t0 = rec[i]["t"]
    first = [torso(r, prof) for r in rec if t0 + 0.1 <= r["t"] <= t0 + dur]
    later = [torso(r, prof) for r in rec if t0 + dur + 0.6 <= r["t"] <= t0 + dur + 1.2 and r["speed"] > 50.0]
    first, later = [x[0] for x in first if x], [x[0] for x in later if x]
    if len(first) < 3 or len(later) < 3:
        return None
    return max(first) - sum(later) / len(later)


def judge_accel(rec, prof, ref=None):
    """ALS's acceleration detail (LocoDetail_Accel: an additive played once as the character starts running): the
    additive plays at each start and ends, and the start leans forward beyond the cycle by about as much as the
    reference's start does."""
    dur = max((r.get("accel_d") or 0.0) for r in rec)
    if dur <= 0.0:
        return True, ["accel additive: not built for this pack"]
    obs, ok = [], True
    # ALS plays it going into a run only (its Walk -> Run and Run Start states): a start that stays a walk has none
    runs = lambda i: any("Run" in r.get("state", "") or "Sprint" in r.get("state", "") for r in rec[i:] if r["t"] <= rec[i]["t"] + 1.0)
    starts = [i for i in _starts(rec) if rec[-1]["t"] - rec[i]["t"] >= dur + 1.3 and runs(i)]
    if not starts:
        return True, ["accel additive: no start into a run on this route"]
    played = held = 0
    for i in starts:
        t0 = rec[i]["t"]
        peak = max((r.get("accel") or 0.0) for r in rec if t0 <= r["t"] <= t0 + 1.0)
        tail = max((r.get("accel") or 0.0) for r in rec if t0 + dur + 0.8 <= r["t"] <= t0 + dur + 1.2 and r["speed"] > 50.0) \
            if any(t0 + dur + 0.8 <= r["t"] <= t0 + dur + 1.2 and r["speed"] > 50.0 for r in rec) else 0.0
        played += peak >= 0.8
        held += tail > 0.1
    good = played == len(starts) and held == 0
    ok = ok and good
    obs.append(f"accel additive: played at {played} of {len(starts)} starts, still on afterwards at {held}" + ("" if good else "  FAIL"))
    ours = [x for x in (_start_lean(rec, prof, i, dur) for i in starts) if x is not None]
    if ours and ref:
        theirs = [x for x in (_start_lean(ref, prof, i, dur) for i in _starts(ref)) if x is not None]
        if theirs:
            a, b = sum(ours) / len(ours), sum(theirs) / len(theirs)
            # no tighter than the reference's own starts differ from each other (ALS on the turn-then-move route:
            # 18.0 and 24.2 deg)
            tol = max(4.0, max(theirs) - min(theirs))
            good = a >= b - tol
            ok = ok and good
            obs.append(f"accel additive: the start leans {a:+.1f} deg beyond the cycle, the reference {b:+.1f} (its starts span "
                       f"{max(theirs) - min(theirs):.1f})" + ("" if good else f"  FAIL: more than {tol:.1f} deg short"))
    elif ours:
        obs.append(f"accel additive: the start leans {sum(ours) / len(ours):+.1f} deg beyond the cycle (no reference given)")
    return ok, obs


def _flights(rec):
    """[(first index in the air, first index back on the ground)] for every flight of at least 0.25 s."""
    out, i0 = [], None
    for i, r in enumerate(rec):
        if r.get("falling") and i0 is None:
            i0 = i
        elif not r.get("falling") and i0 is not None:
            if r["t"] - rec[i0]["t"] >= 0.25:
                out.append((i0, i))
            i0 = None
    return out


def judge_air(rec, prof, feet, ref, limit=12.0):
    """In the air, the body against the reference's on the same route: the pelvis and both feet relative to the capsule,
    flight by flight, at the same time since the take-off, from 0.25 s after it to the landing. RMS distance in cm.
    ALS's states (take-off by foot, loop, flail, fall loops, landing pose) are what this sees; the capsule's own path is
    the movement component's and is not compared. The window is where the reference agrees with itself: two recordings
    of ALS's own character differ by 0.3-2.5 cm there, and by up to 34 cm once the first quarter second (the run cycle's
    phase at the take-off) or the steps after the landing are let in. The build before the in-air states: 30-33 cm."""
    bones = [prof["pelvis"]] + list(feet)
    fa, fb = _flights(rec), _flights(ref)
    if not fa or not fb:
        return True, ["air: no flight to compare"]
    obs, ok = [], True

    # heights above where the capsule is over its own start (both characters start standing on the same floor; their
    # capsules differ in height, so "relative to the capsule's centre" would compare 90 cm with 48)
    za, zb = rec[0]["pawn"][2], ref[0]["pawn"][2]

    def rel(r, b, z0):
        c, s_ = math.cos(math.radians(-r["yaw"])), math.sin(math.radians(-r["yaw"]))
        d = [r[b][0] - r["pawn"][0], r[b][1] - r["pawn"][1], r[b][2] - (r["pawn"][2] - z0)]
        return [d[0] * c - d[1] * s_, d[0] * s_ + d[1] * c, d[2]]
    rows = []
    for (a0, a1), (b0, b1) in zip(fa, fb):
        ta, tb = rec[a0]["t"], ref[b0]["t"]
        end = min(rec[a1]["t"] - ta, ref[b1]["t"] - tb)
        # also against the reference mirrored left / right: which foot takes off depends on the run cycle's phase
        # at the jump, and ALS has a take-off clip per foot
        other = {bones[1]: bones[2], bones[2]: bones[1]} if len(bones) == 3 else {}
        sq, sqm, n, j = 0.0, 0.0, 0, b0
        for r in rec[a0:]:
            t = r["t"] - ta
            if t > end:
                break
            if t < 0.25:
                continue
            while j + 1 < len(ref) and ref[j + 1]["t"] - tb <= t:
                j += 1
            if abs((ref[j]["t"] - tb) - t) > 0.06 or any(b not in r or b not in ref[j] for b in bones):
                continue
            for b in bones:
                mine = rel(r, b, za)
                sq += sum((x - y) ** 2 for x, y in zip(mine, rel(ref[j], b, zb)))
                m = rel(ref[j], other.get(b, b), zb)
                sqm += sum((x - y) ** 2 for x, y in zip(mine, [m[0], -m[1], m[2]]))
                n += 1
        if n:
            rows.append(math.sqrt(min(sq, sqm) / n))
    if not rows:
        return True, ["air: the flights could not be aligned"]
    worst = max(rows)
    ok = worst <= limit
    obs.append(f"air: pelvis and feet {', '.join(f'{x:.1f}' for x in rows)} cm (RMS per flight, 0.25 s after the take-off to the landing) "
               f"from the reference's" + ("" if ok else f"  FAIL: above {limit:.0f} cm"))
    return ok, obs


def judge_turn_cancel(rec):
    """Starting to move ends a turn in place: a turn montage plays on over the run for at most 0.35 s (ALS: its turn slot
    is inside Not Moving, gone with the 0.3 s blend to Moving). Ours played the rest of the clip, ~1.3 s, with its foot
    locks, over the run cycle (the user: W pressed as a turn begins, the legs move strangely)."""
    longest, run = 0.0, None
    for q, r in zip(rec, rec[1:]):
        if r["speed"] > 150 and r.get("state") in ("Turn", "Montage"):
            run = (run or 0.0) + (r["t"] - q["t"])
            longest = max(longest, run)
        else:
            run = None
    ok = longest <= 0.35
    return ok, [f"turn cancel: a turn montage plays {longest:.2f} s over the run" + ("" if ok else "  FAIL: the turn goes on over the run")]


def leg_spikes(rec, prof):
    """Leg twitches: the feet resampled at 30 Hz of game time (so slomo and real time compare), a frame whose horizontal
    velocity changes by more than 2.5 x pelvis height per second in 1/30 s counts. Returns (spikes, samples)."""
    ph = prof.get("pelvis_height") or 90.0
    feet = [f for fs in prof["foot_sets"] for f in fs["feet"]]
    out, t, i, n = [], rec[0]["t"], 0, 0
    while i < len(rec) - 1:
        while i < len(rec) - 1 and rec[i + 1]["t"] < t:
            i += 1
        out.append(rec[i])
        t += 1.0 / 30.0
    spikes = 0
    for a, b, c in zip(out, out[1:], out[2:]):
        if c["t"] - a["t"] > 0.1 or b.get("falling"):
            continue
        n += 1
        for f in feet:
            va = [(b[f][k] - a[f][k]) * 30.0 for k in range(2)]
            vb = [(c[f][k] - b[f][k]) * 30.0 for k in range(2)]
            # cm/s change within 1/30 s. A stride's own foot acceleration grows as v^2 / leg: the limit holds up to
            # ALS's run (~4 pelvis heights / s) and rises with the square beyond it (GASP runs at 5.7 and its clean
            # forward run crossed the fixed limit 3x as often as ALS's)
            lim = 2.5 * ph * max(1.0, (b.get("speed", 0.0) / (4.0 * ph)) ** 2)
            if math.hypot(vb[0] - va[0], vb[1] - va[1]) > lim:
                spikes += 1
    return spikes, n


def judge_legs(rec, prof, ref):
    """The feet twitch no more than the reference's on the same route (both judged at 30 Hz of game time)."""
    a, na = leg_spikes(rec, prof)
    b, nb = leg_spikes(ref, prof)
    ok = a <= max(2 * b, b + 3)
    return ok, [f"legs: {a} foot-velocity spikes in {na} samples vs the reference's {b} in {nb}"
                + ("" if ok else "  FAIL: the legs twitch more than the reference")]


def _above_feet(r, prof, feet):
    return r[prof["pelvis"]][2] - min(r[f][2] for f in feet)


def _clip_above_feet(tracks, path, prof, feet):
    tr = (tracks.get(path) or {}).get("tracks", {})
    if prof["pelvis"] not in tr or any(f not in tr for f in feet):
        return None
    n = len(tr[prof["pelvis"]])
    return sum(tr[prof["pelvis"]][i][2] - min(tr[f][i][2] for f in feet) for i in range(n)) / n


CHAR_PROPS = {}  # the character's properties (als_character_<name>.json), when the level is a build's


def judge_action(rec, prof, feet, action, plan, tracks, called, ledge, prof_rest):
    """ALS's stance and actions, each against what the pack's own clips say: the crouch's pelvis height and speed, the
    roll's travel and dip, the mantle ending on the ledge, the ragdoll lying down and the get-up standing again."""
    obs, ok = [], True

    def check(cond, text):
        nonlocal ok
        ok = ok and cond
        obs.append(text + ("" if cond else "  FAIL"))
    states = [r.get("state", "") for r in rec]
    span = lambda name: [r for r in rec if r.get("state", "") == name]
    stand = _clip_above_feet(tracks, plan["stances"]["stand"]["idle"]["path"], prof, feet)
    at = lambda t0, t1: [r for r in rec if t0 <= r["t"] <= t1]
    mean = lambda rows, f: sum(f(r) for r in rows) / max(1, len(rows))
    end = rec[-1]
    if action == "crouch":
        cr = plan["stances"].get("crouch")
        if not cr:
            return False, ["FAIL: the pack has no crouch set"]
        idle_h = _clip_above_feet(tracks, cr["idle"]["path"], prof, feet)
        cyc = next(iter(cr["cycles"].values()))
        f_clip = cyc.get("F") or next(iter(cyc.values()))
        move_h = _clip_above_feet(tracks, f_clip["path"], prof, feet)
        got_idle = mean(at(3.0, 3.45), lambda r: _above_feet(r, prof, feet))
        got_move = mean(at(4.8, 6.3), lambda r: _above_feet(r, prof, feet))
        got_speed = mean(at(4.8, 6.3), lambda r: r["speed"])
        got_side = mean(at(8.8, 9.9), lambda r: r["speed"])
        got_up = mean(at(14.2, 15.0), lambda r: _above_feet(r, prof, feet))
        # the stance changes themselves: the pelvis goes down, and up, without turning back on the way
        zs = lambda t0, t1: [r[prof["pelvis"]][2] - r["pawn"][2] + (r["pawn"][2] - rec[0]["pawn"][2]) for r in at(t0, t1)]
        down, up = zs(1.0, 3.4), zs(12.0, 14.5)
        back_d = max((b - min(down[:i + 1]) for i, b in enumerate(down)), default=0.0)
        back_u = max((max(up[:i + 1]) - b for i, b in enumerate(up)), default=0.0)
        check(back_d <= 4.0 and back_u <= 4.0, f"stance change: the pelvis turns back {back_d:.1f} cm on the way down, {back_u:.1f} cm on the way up")
        check(abs(got_idle - idle_h) <= 0.12 * stand, f"crouch idle: pelvis {got_idle:.1f} cm above the feet, the pack's crouch idle {idle_h:.1f} (standing {stand:.1f})")
        check(abs(got_move - move_h) <= 0.12 * stand, f"crouch walk: pelvis {got_move:.1f} cm above the feet, the pack's crouch cycle {move_h:.1f}")
        # the route keeps the default gait (running): ALS's movement model crouch-runs at 200 against a 150 crouch
        # walk, the crouch cycle played faster (AnimBuildALSCharacter.CrouchRunRatio)
        cs = f_clip["features"]["speed"] * 200.0 / 150.0
        check(abs(got_speed - cs) <= 0.15 * cs, f"crouch run: {got_speed:.0f} cm/s forward, {got_side:.0f} sideways; the crouch cycle's "
                                                 f"{f_clip['features']['speed']:.0f} x 200 / 150 = {cs:.0f}")
        check(abs(got_up - stand) <= 0.08 * stand, f"stood up again: pelvis {got_up:.1f} cm above the feet, standing {stand:.1f}")
        if any(states):
            check("Crouch_Idle" in states and "Crouch_Moving" in states, f"states seen: {sorted(set(states))}")
    elif action == "roll":
        roll = span("Roll")
        if not roll:
            return False, ["FAIL: no Roll state (the roll montage did not play)"]
        clip = plan["roll"]
        rr = tracks[clip["path"]]["tracks"][plan["root"]]
        travel_clip = math.dist(rr[0][:2], rr[-1][:2])
        dur, travel = roll[-1]["t"] - roll[0]["t"], math.dist(roll[0]["pawn"][:2], roll[-1]["pawn"][:2])
        # (above the floor, not above the feet: in a roll the feet pass over the pelvis)
        floor = min(min(r[f][2] for f in feet) for r in rec[:10]) - min(prof_rest.values())
        low = min(r[prof["pelvis"]][2] - floor for r in roll)
        pz = tracks[clip["path"]]["tracks"][prof["pelvis"]]
        clip_low = min(pz[i][2] - rr[i][2] for i in range(len(pz)))
        # ALS's roll is a roll for its movement action window only (0.93 s of the 1.5 s montage), then the montage blends
        # out while the character moves again: with a rule, that window; else the whole clip
        end_ = ((CHAR_PROPS.get("action_rules") or {}).get("Roll") or {}).get("end_time")
        if end_:
            # where the roll ends, by the montage's own position (a screenshot's 0.4 s stall inside the roll made the
            # wall-clock time 1.16 s): the last Roll sample before the rule's end time, the first one after at or past it
            # (a sample right after a stall shows the anim state of the frame before: the action already over)
            idx_ = {id(r): i for i, r in enumerate(rec)}
            steady = [r for r in roll if r.get("am_pos") is not None and idx_[id(r)] > 0 and r["t"] - rec[idx_[id(r)] - 1]["t"] <= 0.1]
            last_in = max((r["am_pos"] for r in steady), default=None)
            after = next((r for r in rec if r["t"] > roll[-1]["t"]), None)
            out_pos = after.get("am_pos") if after else None
            ok_end = last_in is not None and last_in <= end_ + 0.03 and (out_pos is None or out_pos >= end_ - 0.03)
            check(ok_end, f"roll: the Roll state ends with its montage at {last_in} -> {out_pos} s, the action's end {end_:.2f} s "
                          f"({dur:.2f} s on the clock)")
        else:
            check(abs(dur - clip["features"]["length"] / 1.15) <= 0.3, f"roll: {dur:.2f} s in the Roll state, the clip {clip['features']['length']:.2f} s at ALS's 1.15x")
        check(abs(travel - travel_clip) <= 0.3 * travel_clip, f"roll: the capsule travels {travel:.0f} cm, the clip's root {travel_clip:.0f}")
        check(low <= clip_low + 0.15 * stand, f"roll: pelvis down to {low:.1f} cm above the floor, the clip's lowest {clip_low:.1f}")
        after = at(roll[-1]["t"] + 0.6, roll[-1]["t"] + 1.5)
        check(bool(after) and all(r.get("state", "").startswith("Moving") for r in after), f"after the roll: {sorted(set(r.get('state', '') for r in after))}")
        check(abs(_above_feet(end, prof, feet) - stand) <= 0.08 * stand, f"ends standing: pelvis {_above_feet(end, prof, feet):.1f} cm above the feet")
    elif action.startswith("mantle") and action != "mantle_moving":
        m = span("Mantle")
        if not m:
            return False, [f"FAIL: no Mantle state (jump pressed at {called}); the ledge was not found or the pack has no mantle"]
        key = "low" if action == "mantle_low" else "high"
        clip = plan["mantles"].get(key)
        rise = end["pawn"][2] - rec[0]["pawn"][2]
        # the capsule's speed against the clip's own root (x 1.5, + 100 cm/s for the blend onto the path)
        # (over 0.1 s windows: PIE frames are 8 ms, where the recorded positions' 0.1 cm rounding is 12 cm/s)
        steps = []
        j = 0
        for i in range(len(m)):
            while m[i]["t"] - m[j]["t"] > 0.1:
                j += 1
            if j > 0 and m[i]["t"] - m[j - 1]["t"] <= 0.5:
                steps.append(math.dist(m[i]["pawn"], m[j - 1]["pawn"]) / (m[i]["t"] - m[j - 1]["t"]))
        drops = [a["pawn"][2] - b["pawn"][2] for a, b in zip(m, m[1:])]
        limit = 600.0
        if clip:
            rr, tt = tracks[clip["clip"]["path"]]["tracks"][plan["root"]], tracks[clip["clip"]["path"]]["times"]
            limit = 1.5 * max(math.dist(rr[i][:3], rr[i + 1][:3]) / max(tt[i + 1] - tt[i], 1e-3) for i in range(len(rr) - 1)) + 100.0
        dur = m[-1]["t"] - m[0]["t"]
        check(abs(rise - ledge) <= 4.0, f"mantle: the capsule ends {rise:.1f} cm higher, the ledge is {ledge:.0f}")
        check(max(steps, default=0) <= limit, f"mantle: the capsule moves at most {max(steps, default=0):.0f} cm/s (limit {limit:.0f}, from the clip's root)")
        check(max(drops, default=0) <= 6.0, f"mantle: largest drop on the way up {max(drops, default=0):.1f} cm")
        if clip:
            check(dur <= clip["clip"]["features"]["length"] + 0.3, f"mantle: {dur:.2f} s, the clip {nm_(clip['clip'])} is {clip['clip']['features']['length']:.2f} s (+{clip['rise']:.0f} cm)")
        check(end.get("state") == "Idle" and not end.get("falling"), f"ends {end.get('state')} on the ledge")
        check(abs(_above_feet(end, prof, feet) - stand) <= 0.08 * stand, f"ends standing: pelvis {_above_feet(end, prof, feet):.1f} cm above the feet")
    elif action in ("catch", "catch_up"):
        # the in-air ledge catch, judged on what any character records (movement mode, capsule, pelvis), so the same
        # checks run on the reference: ALS's own character passes them on both routes
        t_jump = next((c[0] for c in (called or {}).values() if c and c[1]), None) if isinstance(called, dict) else None
        # (a jump right against the ledge is caught in the frame it leaves the ground: no falling frame is recorded)
        air = [i for i, r in enumerate(rec) if r.get("mode") in ("MOVE_FALLING", "MOVE_NONE") and (t_jump is None or r["t"] >= t_jump - 0.1)]
        mant = [i for i, r in enumerate(rec) if r.get("mode") == "MOVE_NONE" and air and i >= air[0]]
        if not air:
            return False, ["FAIL: the character never left the ground (no jump)"]
        if not mant:
            return False, ["FAIL: no mantle after the jump: the ledge was not caught in the air"]
        key = "low" if action == "catch" else "high"
        want = (plan["mantles"].get(key) or {}).get("rise")
        m0, m1 = mant[0], mant[-1]
        # (1) between the take-off and the catch the capsule never walks: a jump that falls short must not stand on
        # the ledge's edge (the engine's default perch settings did that)
        walked = [rec[i]["t"] for i in range(air[0], m0) if rec[i].get("mode") == "MOVE_WALKING"]
        check(not walked, "catch: no walking between the take-off and the catch" + (f" (walking at {walked[0]:.2f} s)" if walked else ""))
        # (2) the flight keeps its facing (a bounce off the ledge must not turn the character away from it)
        yaw0 = rec[air[0]]["yaw"]
        turn = max((abs((rec[i]["yaw"] - yaw0 + 180) % 360 - 180) for i in range(air[0], m0)), default=0.0)
        check(turn <= 45.0, f"catch: facing turns at most {turn:.0f} deg in the air")
        # (3) the body hangs from the ledge: when the capsule has reached the top the pelvis is still far below
        # where it stands (ALS: 113 cm; the low mantle played from its start gave 39)
        top = next((i for i in mant if rec[i]["pawn"][2] >= rec[m1]["pawn"][2] - 2.0), m1)
        rel = lambda r: r[prof["pelvis"]][2] - r["pawn"][2]
        hang = rel(end) - min(rel(rec[i]) for i in range(top, min(top + 12, m1 + 1)))
        # against the catch's own clip (the pack's high mantle, else its low one): how far its pelvis is below standing
        # when its root has reached the top. ALS's 2 m mantle: 113 cm; GASP's 2.5 m climb pulls up earlier
        cl = plan["mantles"].get("high") or plan["mantles"].get("low")
        want_hang = None
        if cl and prof["pelvis"] in tracks[cl["clip"]["path"]]["tracks"]:
            tk = tracks[cl["clip"]["path"]]
            rr, pp, tt = tk["tracks"][plan["root"]], tk["tracks"][prof["pelvis"]], tk["times"]
            k0 = next((i for i in range(len(rr)) if rr[i][2] >= rr[-1][2] - 2.0), len(rr) - 1)
            k1 = next((i for i in range(k0, len(rr)) if tt[i] >= tt[k0] + 0.15), len(rr) - 1)
            want_hang = (pp[-1][2] - rr[-1][2]) - min(pp[i][2] - rr[i][2] for i in range(k0, k1 + 1))
        if want_hang is not None:
            check(hang >= 0.7 * want_hang, f"catch: the pelvis hangs {hang:.0f} cm below standing as the capsule reaches the top "
                                           f"(the clip {nm_(cl['clip'])}: {want_hang:.0f})")
        else:
            check(hang >= 0.8 * stand, f"catch: the pelvis hangs {hang:.0f} cm below standing as the capsule reaches the top (standing {stand:.0f})")
        # (4) the mantle ends on the ledge, walking (the route runs on afterwards, off the far side of the low ledge)
        rise = rec[m1]["pawn"][2] - rec[0]["pawn"][2]
        if want:
            check(abs(rise - want) <= 4.0, f"catch: the mantle ends {rise:.1f} cm above the start, the ledge is {want:.0f}")
        after = rec[min(m1 + 1, len(rec) - 1)]
        check(after.get("mode") == "MOVE_WALKING", f"catch: walking on the ledge after the mantle ({after.get('mode')})")
    elif action == "mantle_moving":
        m = span("Mantle")
        if not m:
            return False, [f"FAIL: no Mantle state (jump pressed at {called}): the moving ledge was not found"]
        moved = [r for r in rec if r.get("ledge")]
        if not moved:
            return False, ["FAIL: the ledge did not move (no MovingLedge in the level?)"]
        lx, ly = moved[-1]["ledge"][0], moved[-1]["ledge"][1]
        # ends on the platform where it went, not where it was: inside its 2 m top, and 1.5 m along with it
        check(abs(end["pawn"][0] - lx) <= 100.0 and abs(end["pawn"][1] - ly) <= 100.0,
              f"mantle_moving: ends at ({end['pawn'][0]:.0f}, {end['pawn'][1]:.0f}), the platform's top is at ({lx:.0f}, {ly:.0f}) +- 100")
        travel = moved[-1]["ledge"][0] - moved[0]["ledge"][0]
        check(travel >= 100.0, f"mantle_moving: the platform moved {travel:.0f} cm during the climb")
        rise = end["pawn"][2] - rec[0]["pawn"][2]
        check(abs(rise - ledge) <= 4.0, f"mantle_moving: the capsule ends {rise:.1f} cm higher, the ledge is {ledge:.0f}")
        steps = [math.dist(a_["pawn"], b_["pawn"]) / (b_["t"] - a_["t"]) for a_, b_ in zip(m, m[1:]) if 0.02 <= b_["t"] - a_["t"]]
        check(max(steps, default=0.0) <= 900.0, f"mantle_moving: the capsule moves at most {max(steps, default=0.0):.0f} cm/s (no snap to the moved target)")
    elif action == "camera":
        cams = [r for r in rec if r.get("cam")]
        if not cams:
            return False, ["FAIL: no camera recorded (no ALS camera manager?)"]

        def local(r):
            d = [r["cam"][k] - r["pawn"][k] for k in range(3)]
            c, s_ = math.cos(math.radians(-r["control_yaw"])), math.sin(math.radians(-r["control_yaw"]))
            return [d[0] * c - d[1] * s_, d[0] * s_ + d[1] * c, d[2]]
        stand = [local(r) for r in cams if 3.0 <= r["t"] <= 4.0]
        swapped = [local(r) for r in cams if 5.6 <= r["t"] <= 6.0]
        fp = [r for r in cams if 7.6 <= r["t"] <= 8.4]
        back = [r for r in cams if 13.0 <= r["t"] <= 13.5]
        mean = lambda xs, k: sum(x[k] for x in xs) / max(1, len(xs))
        check(bool(stand) and mean(stand, 0) < -100.0, f"camera: {(-mean(stand, 0)) if stand else 0:.0f} cm behind the character while running")
        check(bool(stand and swapped) and mean(stand, 1) * mean(swapped, 1) < 0.0,
              f"camera: the side offset {mean(stand, 1) if stand else 0:+.0f} cm -> {mean(swapped, 1) if swapped else 0:+.0f} cm after the shoulder swap")
        fpw = max((r.get("cam_fp", 0.0) for r in fp), default=0.0)
        head = prof.get("head")
        near = min((math.dist(r["cam"], r[head]) for r in fp if head in r), default=999.0)
        check(fpw >= 0.9 and near <= 40.0, f"camera: first person weight {fpw:.2f}, the camera {near:.0f} cm from the head")
        check(any(r.get("cam_block") for r in back), f"camera: the trace stops it in front of the ledge behind ({sum(1 for r in back if r.get('cam_block'))} blocked samples)")
        hud = next((r["hud"] for r in rec if r.get("hud")), "")
        check("Mode" in hud and "Gait" in hud, f"debug HUD: {hud[:90] or 'none'}")
    elif action == "steps":
        s0 = next((r["steps"] for r in rec if r.get("steps") is not None and r["t"] >= 2.5), None)
        s1 = next((r["steps"] for r in rec if r.get("steps") is not None and r["t"] >= 5.5), None)
        s2 = next((r["steps"] for r in rec if r.get("steps") is not None and r["t"] >= 8.5), None)
        s3 = next((r["steps"] for r in rec if r.get("steps") is not None and r["t"] >= 11.5), None)
        if None in (s0, s1, s2, s3):
            return False, ["FAIL: no footstep count recorded"]
        walk, run = (s1 - s0) / 3.0, (s3 - s2) / 3.0
        # two plants a cycle: walking ~1.8 steps / s, running ~2.5-3 (ALS's walk 1.13 s, run 0.8 s cycles)
        check(1.0 <= walk <= 3.0, f"footsteps: {walk:.1f} / s walking")
        check(1.5 <= run <= 4.5 and run > walk, f"footsteps: {run:.1f} / s running")
        npc = [r for r in rec if r.get("npc")]
        if not npc:
            check(False, "AI: no NPC recorded")
        else:
            moved = max(math.dist(npc[0]["npc"][:2], r["npc"][:2]) for r in npc)
            check(moved >= 300.0, f"AI: the NPC moved up to {moved:.0f} cm from where it started")
            check(any(r.get("npc_state", "").startswith("Moving") for r in npc), f"AI: its anim graph in {sorted({r.get('npc_state') for r in npc})[:4]}")
    elif action == "ragdoll":
        rg, gu = span("Ragdoll"), span("GetUp")
        if not rg:
            return False, ["FAIL: no Ragdoll state (no physics asset on the mesh, or the pack has no get-ups)"]
        floor = min(min(r[f][2] for f in feet) for r in rec[:10]) - min(prof_rest.values())
        lying = min(r[prof["pelvis"]][2] - floor for r in rg)
        check(lying <= 0.45 * stand, f"ragdoll: pelvis down to {lying:.1f} cm above the floor (standing {stand:.1f})")
        off = max(math.dist(r["pawn"][:2], r[prof["pelvis"]][:2]) for r in rg[len(rg) // 2:])
        check(off <= 30.0, f"ragdoll: the capsule follows the pelvis (at most {off:.1f} cm apart, horizontally)")
        check(bool(gu), f"get-up: {gu[-1]['t'] - gu[0]['t']:.2f} s in the GetUp state" if gu else "get-up: no GetUp state")
        if gu:
            # from the ragdoll's last sample on (the step out of the ragdoll is the one that showed the fault: the
            # body standing in one frame), and no higher than a body that is still getting off the floor
            first = rg[-1:] + at(gu[0]["t"], gu[0]["t"] + 0.3)
            jump = max(abs(a[prof["pelvis"]][2] - b[prof["pelvis"]][2]) for a, b in zip(first, first[1:])) if len(first) > 1 else 0.0
            check(jump <= 12.0, f"get-up: the pelvis moves at most {jump:.1f} cm between samples as the ragdoll ends (the saved pose blends out)")
            rise = max(r[prof["pelvis"]][2] for r in first) - rg[-1][prof["pelvis"]][2]
            check(rise <= 0.25 * stand, f"get-up: the pelvis is at most {rise:.1f} cm above where it lay in the first 0.3 s (standing {stand:.1f})")
        check(end.get("state") == "Idle", f"ends {end.get('state')}")
        check(abs(_above_feet(end, prof, feet) - stand) <= 0.08 * stand, f"ends standing: pelvis {_above_feet(end, prof, feet):.1f} cm above the feet")
        check(abs(end["pawn"][2] - rec[0]["pawn"][2]) <= 4.0, f"ends on the floor: capsule {end['pawn'][2] - rec[0]['pawn'][2]:+.1f} cm from where it started")
    return ok, obs


def nm_(a):
    return a["path"].rsplit(".", 1)[-1]


def judge_states(rec):
    """ALS-style graph (UAnimBuildALSAnimInstance.DebugState): Idle standing, Moving while the input lasts, Idle after."""
    if not any("state" in r for r in rec):
        return True, []
    runs = []
    for r in rec:
        d = r.get("state", "")
        if not runs or runs[-1][0] != d:
            runs.append([d, r["t"], r["t"]])
        else:
            runs[-1][2] = r["t"]
    obs = ["state timeline: " + " | ".join(f"{a:.1f}-{b:.1f}s {d}" for d, a, b in runs if b - a >= 0.1 or len(runs) < 30)]
    seen = lambda pred, t0, t1: any(pred(r.get("state", "")) for r in rec if t0 <= r["t"] <= t1)
    checks = [("Idle while standing at the start", seen(lambda s_: s_ == "Idle", 0.5, MOVE_START)),
              ("Moving while the input lasts", seen(lambda s_: s_.startswith("Moving"), MOVE_START + 1.0, MOVE_END - 0.5)),
              ("Idle at the end", seen(lambda s_: s_ == "Idle", MOVES[-1][0] - 0.5, MOVES[-1][0] + 1.0))]
    ok = all(h for _, h in checks)
    obs += [f"{'ok' if h else 'FAIL'}: {w}" for w, h in checks]
    return ok, obs


def judge_turn_like(rec, ref, yaws, limit=20.0):
    """Standing turns against the reference's on the same camera steps: where the actor faces 3.5 s after each step.
    For the Aiming mode: ALS rotates in place only until the aim is within its threshold and the loop it is in has ended
    (its own character ends 27, 26 and 7 degrees off the camera), so "within 15 degrees" is not the rule there."""
    obs, ok = [], True
    for t, yaw in yaws:
        a = next((r for r in rec if r["t"] >= t + 3.5), rec[-1])
        b = next((r for r in ref if r["t"] >= t + 3.5), ref[-1])
        off = lambda r: (r["yaw"] - yaw + 180.0) % 360.0 - 180.0
        d = abs((off(a) - off(b) + 180.0) % 360.0 - 180.0)
        good = d <= limit
        ok = ok and good
        obs.append(f"{'ok' if good else 'FAIL'}: camera to {yaw:.0f} at {t:.1f}s: the actor ends {off(a):+.0f} deg off it, the reference {off(b):+.0f}")
    return ok, obs


def judge_turn(rec, prof, yaws):
    """ALS turn in place (looking-direction mode, standing): after each camera turn the actor follows within 2.5 s by
    turning in place (it does not walk), and the planted feet do not slide."""
    obs, ok = [], True
    feet = [f for fs in prof["foot_sets"] for f in fs["feet"]]
    ph = prof.get("pelvis_height") or 90.0
    for (ty, target), nxt in zip(yaws, [y[0] for y in yaws[1:]] + [rec[-1]["t"]]):
        win = [r for r in rec if ty <= r["t"] <= nxt]
        if not win:
            continue
        err = lambda r: abs((r["yaw"] - target + 540) % 360 - 180)
        done = next((r["t"] for r in win if err(r) <= 15.0), None)
        travel = max(hdist(r["pawn"], win[0]["pawn"]) for r in win)
        # a sliding foot: horizontal motion of a foot between two frames while it is the lower one (planted)
        slide = 0.0
        for f in feet:
            other = [g for g in feet if g != f]
            for a_, b_ in zip(win, win[1:]):
                if all(a_[f][2] <= a_[g][2] + 2.0 for g in other) and all(b_[f][2] <= b_[g][2] + 2.0 for g in other):
                    slide = max(slide, hdist(a_[f], b_[f]))
        good = done is not None and done - ty <= 2.5 and travel <= 0.2 * ph
        ok = ok and good
        took = f"{done - ty:.2f} s" if done is not None else "never"
        obs.append(f"{'ok' if good else 'FAIL'}: camera to {target:.0f} at {ty:.1f}s: actor within 15 deg after {took}, "
                   f"capsule moved {travel:.0f} cm, largest planted-foot step {slide:.1f} cm/frame")
    return ok, obs


PIVOT_WINDOW = 0.4    # s after the reversal for the Pivots database to be offered
PIVOT_MAX_CLIPS = 3   # clips played across the turn (0.8 s): the twitchy 180 cycled seven walk loops


def judge_pivot(rec, t_rev):
    """--pivot: the reversal offers the Pivots database, and while it is offered the turn plays a few clips, not every
    walk direction."""
    win = [r for r in rec if t_rev <= r["t"] <= t_rev + 0.8]
    offered = any("Pivots" in r.get("dbs", "") for r in win if r["t"] <= t_rev + PIVOT_WINDOW)
    clips = []
    # while the Pivots database is offered (and the clip before it): the loops that follow the pivot clip are the turn
    # done, not the search hopping (a held pivot clip ends ~0.7 s in, then Walk_Loop_F_R_20 > Walk_Loop_F, 2026-11-16)
    seen = False
    for r in win:
        piv = "Pivots" in r.get("dbs", "")
        if seen and not piv:
            break
        seen = seen or piv
        if r.get("anim") and (not clips or clips[-1] != r["anim"]):
            clips.append(r["anim"])
    good = offered and len(clips) <= PIVOT_MAX_CLIPS
    return good, [f"{'ok' if good else 'FAIL'}: 180-degree reversal at {t_rev:.1f}s: Pivots offered {'yes' if offered else 'NO'}; "
                  f"{len(clips)} clips across the turn (limit {PIVOT_MAX_CLIPS}): {' > '.join(c.replace('M_Neutral_', '') for c in clips)}"]


def judge_chooser(rec, stop_word="Stops"):
    """The databases the chooser picked, phase by phase: standing -> starting -> cruising -> stopping -> standing.
    stop_word: what follows the end of the input ("Lands" when it ends in the air, --jump-release)."""
    obs, ok = [], True
    if not any("dbs" in r for r in rec):
        return True, ["no chooser readout (ABP without UAnimBuildMotionMatchingAnimInstance)"]
    runs = []
    for r in rec:
        d = r.get("dbs", "")
        if not runs or runs[-1][0] != d:
            runs.append([d, r["t"], r["t"]])
        else:
            runs[-1][2] = r["t"]
    short = lambda d: ",".join(sorted({x.split("_")[-2] + "_" + x.split("_")[-1] if "_" in x else x for x in d.split(",") if x})) or "-"
    obs.append("chooser timeline: " + " | ".join(f"{a:.1f}-{b:.1f}s {short(d)}" for d, a, b in runs if b - a >= 0.1 or len(runs) < 30))
    seen = lambda word, t0, t1: any(word in r.get("dbs", "") for r in rec if t0 <= r["t"] <= t1)
    checks = [("Idles while standing at the start", seen("Idles", 0.5, MOVE_START)),
              ("Starts while speeding up", seen("Starts", MOVE_START, MOVE_START + 1.0)),
              ("Loops while cruising", seen("Loops", MOVE_START + 1.5, MOVES[1][0])),
              (f"{stop_word} after input ends", seen(stop_word, MOVE_END, MOVE_END + 1.5)),
              ("Idles at the end", seen("Idles", MOVES[-1][0] - 0.5, MOVES[-1][0] + 1.0))]
    windows = {"Idles while standing at the start": (0.5, MOVE_START), "Starts while speeding up": (MOVE_START, MOVE_START + 1.0),
               "Loops while cruising": (MOVE_START + 1.5, MOVES[1][0]), f"{stop_word} after input ends": (MOVE_END, MOVE_END + 1.5),
               "Idles at the end": (MOVES[-1][0] - 0.5, MOVES[-1][0] + 1.0)}
    gaps = [(a["t"], b["t"]) for a, b in zip(rec, rec[1:]) if b["t"] - a["t"] > 0.1]
    for what, hit in checks:
        t0, t1 = windows[what]
        # a short phase (a walk stop lasts ~0.1 s) can fall entirely inside a PIE hitch: not seen is not wrong
        hidden = not hit and any(g0 < t0 + 0.3 and g1 > t0 for g0, g1 in gaps)
        obs.append(f"{'ok' if hit else ('not observed (PIE hitch over it)' if hidden else 'FAIL')}: {what}")
        ok = ok and (hit or hidden)
    return ok, obs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("intake")
    ap.add_argument("skeleton")
    ap.add_argument("--level", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--project-saved", default="D:/AnmationBP/GameAnimationSample/Saved")
    ap.add_argument("--strafe", action="store_true", help="lock facing and move forward / right / back")
    ap.add_argument("--pivot", action="store_true", help="forward, then a 180-degree reversal at 5 s (pivots)")
    ap.add_argument("--long", action="store_true", help="walk forward 10.5 s (the slope level's ramp, top and steps)")
    ap.add_argument("--attack", help="attack_<name>.json from build_attack.py, or actions_<name>.json[@action] from build_action.py "
                    "(triggered through the action component): play its montages and judge them (L5)")
    ap.add_argument("--action-spec", help="actions_<name>.json@<action> (build_action.py): drive the route in the action's "
                    "verify block and run its judges (action_judges.py)")
    ap.add_argument("--pivot-at", type=float, help="with --pivot: reverse at this time instead of 5.0 s (another foot phase)")
    ap.add_argument("--aim-pitch", type=float, default=0.0, help="with --aim-yaw: the view's pitch while aiming")
    ap.add_argument("--aim-line", type=float, help="the aim sweep asset's right-to-left hand line pitch (deg) at this view pitch: the aiming character must show it")
    ap.add_argument("--aim-end", type=float, help="with --aim-input: let go of the aim key at this time")
    ap.add_argument("--aim-mode", action="store_true", help="overlay modes: aim from 3 s to 5 s while walking; judge relaxed / aiming / ready / relaxed")
    ap.add_argument("--crouch", action="store_true", help="ask the character to crouch from 0.5 s (bWantsCrouch)")
    ap.add_argument("--jump-release", action="store_true", help="walk, jump, let go of the input in the air, land and stand")
    ap.add_argument("--jump", action="store_true", help="the default route with four jumps (L5): take-off, flight, landing")
    ap.add_argument("--no-continuity", action="store_true", help="skip the continuity check (procedural gaits)")
    ap.add_argument("--rotation-mode", choices=["velocity_direction", "looking_direction", "aiming"],
                    help="ALS-style characters: set the rotation mode (strafe = looking_direction)")
    ap.add_argument("--gait", choices=["walking", "running", "sprinting", "run", "sprint"],
                    help="ALS-style characters: the desired gait (walking / running / sprinting); run / sprint: the gait route, "
                    "asking an AnimBuildCharacter for that gait from 0.5 s (bWantsRun / bWantsSprint)")
    ap.add_argument("--turn", action="store_true", help="stand in looking-direction mode while the camera turns (turn in place)")
    ap.add_argument("--tag", default="", help="suffix for the recording / screenshot names (several runs on one level)")
    ap.add_argument("--action", choices=sorted(ACTIONS), help="ALS stance / actions on an ALS-branch build: crouch, roll, mantle, ragdoll")
    ap.add_argument("--ledge", type=float, default=100.0, help="--action mantle_*: the ledge's height (cm)")
    ap.add_argument("--capture", choices=sorted(CAPTURE), help="screenshots around every action switch (slomo, side camera) "
                    "into <out>/capture/<level>_<route>/ for compare_capture.py")
    ap.add_argument("--ref-track", help="the reference character's *_pie_track.json on the same route: compare the torso lean")
    ap.add_argument("--ref-intake", help="<intake dir>@<skeleton>: the reference's pack when it is another pack; the lean is "
                    "then judged beyond each pack's own forward cycle")
    ap.add_argument("--rejudge", help="judge a recorded *_pie_track.json instead of running PIE")
    ap.add_argument("--ground", action="store_true", help="trace the ground under the feet and score foot contact (slopes, steps)")
    ap.add_argument("--overlay-check", help="<AnimSequence path>@<time>: the hands must hold this frame's pose while walking")
    ap.add_argument("--overlay-state", help="ALS-Community's character: its overlay state for the run (Box, Rifle ...), "
                    "to record a reference a layered build is compared against")
    ap.add_argument("--layering-check", help="overlays_<N>.json (build_overlays.py): judge the ALS-GASP layering of the built-in overlay")
    ap.add_argument("--layering-overlay", help="with --layering-check: the built-in overlay's name (default the first)")
    ap.add_argument("--overlay-switch", action="append", default=[], help="<overlay name>@<t s>: switch the overlay during the run")
    ap.add_argument("--aim-yaw", type=float, help="ALS aiming: look this many degrees off the route; the chest must turn by it")
    ap.add_argument("--aim-input", action="store_true", help="with --aim-yaw: hold the character's Aim key through its "
                    "input instead of setting the anim instance (AnimBuildCharacter: the body turns to the view)")
    ap.add_argument("--aim-stand", action="store_true", help="ALS aiming standing still (aim key held): after the stop look "
                    "40 deg off the body, then sweep to 110 deg; the body must stay, then trail by at most 70 and settle inside 50")
    ap.add_argument("--crouch-key", help="with --crouch: ask by pressing this key (C) instead of setting the property")
    ap.add_argument("--shots", help="comma-separated times (s): a screenshot at each, <level>_pie_t<time>.png (the moment a pose changes)")
    ap.add_argument("--s-run", action="store_true", help="an S-shaped route: forward, then left / right swings every --s-period s (with --gait run: the run's direction changes)")
    ap.add_argument("--s-period", type=float, default=0.6)
    ap.add_argument("--turn-to-movement", action="store_true", help="the character turns to its movement (bWantsStrafe off) instead of GASPALS' default strafe; the routes written before 2026-11-16 assume it")
    ap.add_argument("--key", action="append", default=[], help="<t>:<key name>[:<seconds held>]: press the key on the player controller (C, LeftControl), released 0.1 s later unless held; the keyboard's path, through every mapping context")
    ap.add_argument("--pawn-setup", action="append", default=[], help="<t>:<property>=<value>[:<function>]: reference characters (GASPALS overlay)")
    ap.add_argument("--pawn-default", action="append", default=[],
                    help="<Blueprint class path>:<property>=<value>: set on the class default for the run, restored after, never saved "
                         "(GASPALS: /GASPALS/Blueprints/CBP_SandboxCharacter.CBP_SandboxCharacter_C:OverlayPose=Rifle)")
    ap.add_argument("--view-steps", help="comma-separated <t>:<yaw>:<deg/s>: turn the view like a mouse (yaw off the body at the first step; 0 deg/s = at once)")
    ap.add_argument("--view-relative", action="store_true", help="the route's moves are relative to the view (a player holding W while turning the mouse)")
    ap.add_argument("--hold", type=float, help="forward from 1.5 s for this many seconds, then stop (a long straight; with --view-steps a player steering by the mouse)")
    ap.add_argument("--input-route", help="comma-separated <t>:<keys held>: drive the character through its real input (keys on the player controller, Enhanced Input), e.g. 1.5:W,3:WD,3.4:WA,5: (empty = let go); replaces the scripted moves")
    ap.add_argument("--mm-probe", help="<t>,<t>...;<db>,<db>...;<continuing db>;<anim folder>: at those times run PoseSearchLibrary.MotionMatch on the "
                    "live pose history (tag PoseHistory) over the databases, without and with the playing clip as the continuing pose; "
                    "records clip, time and cost (why two characters pick differently)")
    ap.add_argument("--mouse", action="append", default=[], help="<t0>:<t1>:<mouse X per second>: move the mouse on the player controller over that span (MouseX axis events)")
    ap.add_argument("--extra-bones", help="comma-separated bones to record as well (leg_twist.py: calf_l,calf_r,ball_l,ball_r)")
    ap.add_argument("--mesh-yaw", type=float, default=-90.0, help="the mesh's yaw inside the actor (build_character.py)")
    ap.add_argument("--url", default="http://127.0.0.1:8011/mcp")
    a = ap.parse_args()
    _cp = os.path.join(a.intake, f"als_character_{a.level.rsplit('/', 1)[-1][2:]}.json") if a.level else ""
    if _cp and os.path.exists(_cp):
        CHAR_PROPS.update(json.load(open(_cp)))
    prof = next(p for p in json.load(open(os.path.join(a.intake, "profiles.json"), encoding="utf-8"))["profiles"]
                if p["path"] == a.skeleton)
    lean_base = None
    if a.ref_intake:
        ri, _, rs = a.ref_intake.partition("@")
        g = "walk" if a.gait == "walking" else "run"
        lean_base = (clip_lean(a.intake, a.skeleton, g), clip_lean(ri, rs, g))
    skel = next(s for s in json.load(open(os.path.join(a.intake, "skeletons.json"), encoding="utf-8"))["skeletons"]
                if s["path"] == a.skeleton)
    pos = {b["name"]: b["pos"] for b in skel["bones"]}
    feet = [f for fs in prof["foot_sets"] for f in fs["feet"]]
    ref_reach = {f: math.dist(pos[f], pos[prof["pelvis"]]) for f in feet}
    zmin = min(p[2] for p in pos.values())
    rest_height = {f: pos[f][2] - zmin for f in feet}
    global MOVES, MOVE_START, MOVE_END, JUMP_ROUTE
    if a.strafe:
        MOVES = STRAFE_MOVES
        MOVE_START, MOVE_END = MOVES[0][0], MOVES[3][0]
    elif a.long:
        MOVES = LONG_MOVES
        MOVE_START, MOVE_END = MOVES[0][0], MOVES[2][0]
    elif a.jump:
        MOVES = JUMP_MOVES
        JUMP_ROUTE = True
    elif a.input_route:
        steps = [(float(x.split(":")[0]), x.split(":")[1] if ":" in x else "") for x in a.input_route.split(",")]
        held = [t for t, k in steps if k]
        MOVES = [[steps[0][0], 0, 0], [max(t for t, _ in steps), 0, 0], [max(t for t, _ in steps) + 2.5, 0, 0]]
        MOVE_START, MOVE_END = (held[0] if held else 1.5), max(t for t, _ in steps)
    elif a.hold:
        MOVES = [[1.5, 0, 0], [1.5 + a.hold, 1, 0], [4.0 + a.hold, 0, 0]]
        MOVE_START, MOVE_END = MOVES[0][0], MOVES[1][0]
    elif a.s_run:
        # forward 1.5 s, then diagonals left / right of forward (45 deg each side: a 90 deg change every period)
        MOVES = [[1.5, 0, 0], [3.0, 1, 0]]
        t, side = 3.0, 1
        while t < 3.0 + 4 * a.s_period - 1e-6:
            t += a.s_period
            MOVES.append([round(t, 3), 1, side])
            side = -side
        MOVES += [[round(t + 0.5, 3), 1, 0], [round(t + 3.0, 3), 0, 0]]
        MOVE_START, MOVE_END = MOVES[0][0], MOVES[1][0]  # the steady-cruise checks look at the straight before the swings
    elif a.gait in ("run", "sprint") and not a.pivot:  # with --pivot: the pivot route at that gait (a run reversal, 2026-11-15)
        MOVES = GAIT_MOVES
        MOVE_START, MOVE_END = MOVES[0][0], MOVES[1][0]
    elif a.jump_release:
        MOVES = JUMP_RELEASE_MOVES
        MOVE_START, MOVE_END = MOVES[0][0], MOVES[1][0]
    elif a.pivot:
        global PIVOT_AT
        if a.pivot_at:
            PIVOT_AT = a.pivot_at
        MOVES = [[1.5, 0, 0], [PIVOT_AT, 1, 0], [PIVOT_AT + 3.5, -1, 0], [PIVOT_AT + 6.0, 0, 0]]
        MOVE_START, MOVE_END = MOVES[0][0], MOVES[2][0]
    elif a.attack:
        MOVES = ATTACK_MOVES
        MOVE_START, MOVE_END = MOVES[0][0], MOVES[2][0]
    elif a.turn:
        MOVES = TURN_MOVES
        a.rotation_mode = a.rotation_mode or "looking_direction"  # or aiming: the rotate in place
        if a.rotation_mode == "aiming":
            TURN_YAWS[:] = AIM_YAWS
    elif a.action:
        MOVES = ACTIONS[a.action]["moves"]
    elif a.capture:
        MOVES = CAPTURE[a.capture]["moves"]
        MOVE_START, MOVE_END = MOVES[0][0], MOVES[-2][0] if len(MOVES) > 1 else MOVES[0][0]
    global AIM_START
    aim_steps = []
    if a.aim_stand:
        # the walk stops at 10.5 s; look 40 deg off the body at 13.5 s, press aim at 14 s, sweep on to 110 deg at
        # 180 deg/s from 16 s
        aim_steps = [[13.5, 40.0, 0.0], [16.0, 110.0, 180.0]]
        AIM_START = 14.0
        MOVES = MOVES + [[19.5, 0, 0]]
        a.aim_yaw, a.aim_input = 110.0, True
    attack = load_attack(a.attack) if a.attack else None
    action_check = None
    if a.action_spec:
        _p, _, _an = a.action_spec.partition("@")
        _d = json.load(open(_p, encoding="utf-8"))
        EXTRA_INTAKES[:] = _d.get("intakes", [])
        _src = json.load(open(_d["spec"], encoding="utf-8"))
        _act = next((x for x in _src["actions"] if x["name"] == _an), None)
        if not _act or not isinstance(_act.get("verify", {}).get("route"), dict):
            raise SystemExit(f"NOT DONE: no verify route for action {_an!r} in {_d['spec']}")
        action_check = {"name": _an, "verify": _act["verify"]}
        rt = _act["verify"]["route"]
        MOVES = [list(m) for m in rt["moves"]] if rt.get("moves") else [[float(rt.get("duration", 8.0)), 0, 0]]
        MOVE_START, MOVE_END = 1.5, MOVES[-1][0]
        a.rotation_mode = a.rotation_mode or rt.get("rotation_mode")
        a.input_route = a.input_route or rt.get("input_route")
        a.key = a.key + rt.get("keys", [])
        if rt.get("shots") and not a.shots:
            a.shots = ",".join(str(x) for x in rt["shots"])
    # ALS-Community's character starts in looking direction, ours in velocity direction: set it explicitly, or the
    # default routes compare a strafing reference with a turning build (the first ALS results did)
    if not a.rotation_mode:
        a.rotation_mode = "velocity_direction"
    jumps = JUMPS if a.jump else (JUMP_RELEASE_AT if a.jump_release else [])
    hip_bones = [c["start"] for c in prof["chains"] if c["role"] == "leg"]
    hip_bones += [c["tip"] for c in prof["chains"] if c["role"] == "arm"] if a.overlay_check or a.attack else []
    # the upper body: head (torso lean) and both shoulders (a torso that snaps)
    hip_bones += ([prof["head"]] if prof.get("head") else []) + [c["start"] for c in prof["chains"] if c["role"] == "arm"]
    ov = json.load(open(a.layering_check, encoding="utf-8")) if a.layering_check else None
    segments, switches = [], []
    if ov:
        import judge_layering as JL
        hip_bones += [b for b in JL.bones_needed(ov) if b not in hip_bones]
        by = {e["name"]: e for e in ov["overlays"]}
        first = by[a.layering_overlay] if a.layering_overlay else ov["overlays"][0]
        seq = [(0.5, first)] + [(float(t), by[n]) for n, _, t in (x.partition("@") for x in a.overlay_switch)]
        ends = [t for t, _ in seq[1:]] + [MOVES[-1][0]]
        # judge each overlay from 0.6 s after it is shown (the crossfade) to the next switch
        if a.aim_yaw is not None:
            ends[0] = min(ends[0], AIM_START)  # the arms turn with the aim: hold the overlay pose before it only
        segments = [(t + (JL.SETTLE if i else 0.0), te, e) for i, ((t, e), te) in enumerate(zip(seq, ends))]
        switches = [[t, e["anim"], e["time"], e["idle"]["anim"] if e.get("idle") else None, e["idle"]["time"] if e.get("idle") else 0.0]
                    for t, e in seq[1:]]
    # aiming through the input turns the body to the view and the spine's twist back to 0: judge_aim checks that, the
    # layering judge's "chest twisted by the aim angle" holds only while the body keeps facing the movement
    layer_aim = None if a.aim_input else a.aim_yaw
    def recorded_segments(rec):
        """Segments from the overlay the anim instance showed (overlay sets pick it themselves: mode, gait, stance):
        each run of one shown pose (and its idle pose), judged from SETTLE after it was shown. None when the
        recording has no overlay names (an older build)."""
        if not any(r.get("overlay") for r in rec):
            return None
        entries = {}
        for e in ov["overlays"]:
            entries[e["name"]] = e
            if e.get("idle"):
                entries.setdefault(e["idle"]["name"], e["idle"])
        runs = []
        for r in rec:
            # crouched, the crouched pose stands for both states (GASPALS' Pose_<Overlay>_Crouch_<Mode>)
            key = ((r.get("overlay_crouch"), r.get("overlay_crouch")) if r.get("crouched") and r.get("overlay_crouch")
                   else (r.get("overlay"), r.get("overlay_idle")))
            if not runs or runs[-1][0] != key:
                runs.append([key, r["t"], r["t"]])
            else:
                runs[-1][2] = r["t"]
        out = []
        for i, ((move, idle), t0, t1) in enumerate(runs):
            if move not in entries:
                continue
            e = dict(entries[move])
            if idle and idle != move and idle in entries:
                e["idle"] = entries[idle]
            out.append((t0 + (JL.SETTLE if i else 0.5), t1, e))
        if a.aim_pitch:
            # a pitched aim tilts the upper body (and the aim sweep the arms): the overlay hold is judged before it
            out = [(t0, min(t1, AIM_START - 0.05), e) for t0, t1, e in out]
        return [x for x in out if x[1] > x[0]]

    layering_judge = (lambda rec: JL.judge(rec, prof, ov, recorded_segments(rec) or segments, a.mesh_yaw,
                                           (MOVE_START + 1.0, MOVES[1][0]), layer_aim, AIM_START,
                                           twist_at=AIM_START if a.aim_input and a.aim_yaw else None)) if ov else None
    if a.aim_mode:
        AIM_START = 3.0
        a.aim_yaw, a.aim_input, a.aim_end = 0.0, True, 5.0
    crouch_target = None
    if a.crouch:
        import build_chooser
        man_c = json.load(open(os.path.join(a.intake, "manifest.json"), encoding="utf-8"))["anims"]
        crouch_target = build_chooser.directional_speeds(man_c, a.skeleton, "", "crouch", any_gait=True)["all"][0]
        if a.crouch_key:  # by the keyboard's path, as a player does (the property alone passed while C did nothing by hand)
            a.key = a.key + [f"0.5:{a.crouch_key}"]
        else:
            a.pawn_setup = a.pawn_setup + ["0.5:wants_crouch=true"]
    if a.turn_to_movement:
        a.pawn_setup = a.pawn_setup + ["0.0:wants_strafe=false"]
    gait_target = None
    if a.gait in ("run", "sprint"):
        import build_chooser
        man_ = json.load(open(os.path.join(a.intake, "manifest.json"), encoding="utf-8"))["anims"]
        gait_target = build_chooser.directional_speeds(man_, a.skeleton, "", "stand")[a.gait][0]  # forward: the route faces its movement
        a.pawn_setup = a.pawn_setup + [f"0.5:{'wants_sprint' if a.gait == 'sprint' else 'wants_run'}=true"]
    if a.rejudge:
        rec = json.load(open(a.rejudge))
        if a.action:
            from build_als import load as als_load, plan as als_plan
            man, _, _, tracks = als_load(a.intake, a.skeleton)
            p, _, _ = als_plan(man, prof, skel, tracks, None)
            if a.action in ("fall", "drop") and a.ref_track:
                ok, obs = judge_air(rec, prof, feet, json.load(open(a.ref_track)))
            else:
                ok, obs = judge_action(rec, prof, feet, a.action, p, tracks, {}, a.ledge, rest_height)
            print(chr(10).join(obs))
            print("PIE RESULT", "PASS" if ok else "FAIL")
            return
        # the chooser's phases (start, cruise on Loops, stop) are a straight route's: an S-run swings every 0.6 s
        res = ([judge_turn(rec, prof, TURN_YAWS)] if a.turn else [judge(rec, prof, ref_reach), judge_states(rec)])
        res += [] if a.s_run else [judge_chooser(rec, "Lands" if a.jump_release else "Stops")]
        res += [] if a.no_continuity else [judge_continuity(rec, prof)]
        res += [judge_posture(rec, prof, json.load(open(a.ref_track)), lean_base)] if a.ref_track and not a.turn else []
        res += [judge_legs(rec, prof, json.load(open(a.ref_track)))] if a.ref_track else []
        res += [judge_settle(rec, prof, json.load(open(a.ref_track)))] if a.ref_track and not a.turn else []
        res += [judge_pops(rec, prof, json.load(open(a.ref_track)) if a.ref_track else None)]
        res += [judge_turn_cancel(rec)] if a.capture == "turnmove" else []
        res += [judge_accel(rec, prof, json.load(open(a.ref_track)) if a.ref_track else None)] if any("accel_d" in r for r in rec) else []
        res += [judge_bank(rec, prof, json.load(open(a.ref_track)))] if a.ref_track and not a.turn else []
        res += [judge_ground(rec, prof, rest_height)] if a.ground else []
        res += [judge_jump(rec, prof, jumps, jump_roles(a.intake))] if jumps else []
        res += [judge_pivot(rec, PIVOT_AT)] if a.pivot else []
        res += [judge_land_still(rec, prof, jumps)] if a.jump_release else []
        res += [judge_gait(rec, a.gait, gait_target)] if a.gait in ("run", "sprint") and not a.pivot and not a.s_run else []
        res += [judge_aim_mode(rec, AIM_START, a.aim_end)] if a.aim_mode else []
        res += [judge_crouch(rec, crouch_target)] if a.crouch else []
        res += [judge_aim_line(rec, a.aim_line)] if a.aim_line is not None else []
        res += [judge_idle_turns(rec, a.intake)] if not a.aim_stand and not a.strafe else []
        res += [judge_settled(rec, a.intake)]
        res += [judge_slide(rec, prof)] if not a.aim_stand else []
        res += [judge_aim(rec, a.aim_yaw, AIM_START, a.aim_input)] if a.aim_yaw is not None and not a.aim_stand and not a.aim_mode else []
        res += [judge_aim_stand(rec, aim_steps)] if a.aim_stand else []
        res += [judge_attack(rec, prof, a.intake, attack, skel["bones"][0]["name"], a.mesh_yaw)] if attack else []
        res += [judge_overlay(rec, prof, expected_overlay(a.intake, prof, a.overlay_check, a.mesh_yaw),
                              json.load(open(a.ref_track)) if a.ref_track else None)] if a.overlay_check else []
        res += [layering_judge(rec)] if layering_judge else []
        print("\n".join(o for _, obs in res for o in obs))
        print("PIE RESULT", "PASS" if all(ok for ok, _ in res) else "FAIL")
        return
    name = a.level.rsplit("/", 1)[-1] + (f"_{a.tag}" if a.tag else "")
    # + the root bone: tells a pose drifting off its root from a root drifting off the capsule
    extra = [x for x in (a.extra_bones or "").split(",") if x and x not in feet + hip_bones]
    params = {"level": a.level, "moves": MOVES, "bones": feet + [prof["pelvis"]] + hip_bones + [skel["bones"][0]["name"]] + extra,
              "shot": f"{name}_pie", "root_bone": skel["bones"][0]["name"],
              "strafe": a.strafe, "yaw_bone": prof["pelvis"], "ground_trace": feet if a.ground else [], "jumps": jumps,
              "montages": [[t, m["montage"], attack.get("action")] for m, t in zip(attack["montages"], ATTACK_TIMES)] if attack else [],
              "action_calls": [[float(c.split(":")[0]), c.split(":")[1]] for c in (action_check["verify"]["route"].get("calls", []) if action_check else [])],
              "rotation_mode": a.rotation_mode, "gait": a.gait if a.gait in ("walking", "running", "sprinting") else None, "aim_yaws": TURN_YAWS if a.turn else [],
              "overlay_state": a.overlay_state,
              "overlay_switch": switches, "aim_yaw": a.aim_yaw, "aim_start": AIM_START, "aim_input": a.aim_input,
              "aim_end": a.aim_end, "aim_pitch": a.aim_pitch,
              "aim_steps": aim_steps or [[float(x) for x in v.split(":")] for v in (a.view_steps.split(",") if a.view_steps else [])],
              "view_relative": a.view_relative,
              "input_route": [[float(x.split(":")[0]), x.split(":")[1] if ":" in x else ""] for x in (a.input_route.split(",") if a.input_route else [])],
              "mouse": [[float(v) for v in m.split(":")] for m in a.mouse],
              "mm_probe": ({"times": [float(v) for v in a.mm_probe.split(";")[0].split(",")], "dbs": a.mm_probe.split(";")[1].split(","),
                            "cont_db": a.mm_probe.split(";")[2], "anim_dir": a.mm_probe.split(";")[3]} if a.mm_probe else None),
              "keys": [[float(k.split(":")[0]), k.split(":")[1]] + [float(x) for x in k.split(":")[2:3]] for k in a.key],
              "shots": [[float(t), f"{name}_pie_t{round(float(t) * 100):04d}.png"] for t in (a.shots.split(",") if a.shots else [])],
              "pawn_setup": [[float(t), pv.partition("=")[0], pv.partition("=")[2], fn or None]
                             for t, pv, fn in ((x.split(":") + [""])[:3] for x in a.pawn_setup)],
              "pawn_default": [[c, pv.partition("=")[0], pv.partition("=")[2]] for c, _, pv in (x.partition(":") for x in a.pawn_default)]}
    if a.capture:
        c = CAPTURE[a.capture]
        params.update({"jumps": c["jumps"], "aim_yaws": c["aim_yaws"], "aim_ramps": c["aim_ramps"], "mode_switches": c["mode_switches"],
                       "capture": {"slomo": CAPTURE_SLOMO, "after": CAPTURE_AFTER, "scripted": c["scripted"], "offset": c["offset"],
                                   "prefix": f"{name}_cap"}})
        if c["mode_switches"]:
            params["rotation_mode"] = "velocity_direction"
    if a.action:
        params["calls"] = ACTIONS[a.action]["calls"]
        params["teleports"] = ACTIONS[a.action].get("teleports", [])
        params["track_npc"] = ACTIONS[a.action].get("track_npc", False)
        if ACTIONS[a.action].get("rotation_mode"):
            # ALS's camera has a side offset in looking direction only (its velocity-direction camera sits centred)
            params["rotation_mode"] = ACTIONS[a.action]["rotation_mode"]
        if ACTIONS[a.action].get("gait_at"):
            params["gait_at"] = ACTIONS[a.action]["gait_at"]
        if ACTIONS[a.action].get("actor_moves") == "after_call":
            params["actor_moves_after_call"] = ["MovingLedge", 150.0, 0.0, 0.0]
    code = open(os.path.join(HERE, "pie_editor.py"), encoding="utf-8").read()
    ed = Editor(a.url)
    # a class default dirties its Blueprint (and its children) in memory: allowed in that folder, never saved
    dirty_ok = tuple(sorted({c.rsplit("/", 1)[0] + "/" for c, _, _ in params["pawn_default"]}))
    # the poll is its own few lines: sending the whole recorder script every second stalled the game thread each time
    # (a hitch of 0.2-0.4 s every ~1.25 s in every recording, long read as "a slow machine")
    poll_code = ("import unreal, json\nST = unreal.__dict__.get('_anim_build_pie', {})\nr = ST.get('rec', [])\n"
                 "print(json.dumps({'samples': len(r), 'last_t': r[-1]['t'] if r else None, "
                 "'pie': bool(unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()), 'shots': ST.get('shots', []), "
                 "'mode_set': ST.get('mode_set'), 'gait_set': ST.get('gait_set'), 'called': ST.get('called', {}), "
                 "'overlay_set': ST.get('overlay_set')}))")
    run = lambda mode: ed.run(poll_code if mode == "poll" else f"PARAMS = {json.dumps(params)}\nMODE = {mode!r}\n" + code,
                              may_write=dirty_ok if mode in ("start", "stop") else ())
    run("start")
    deadline = time.time() + (900 if a.capture else 240)  # (the first PIE after an editor start can take a minute to begin)
    shot_taken = False
    action_shots, called = set(), {}
    # the screenshot stalls the editor for 0.2-0.4 s: across a frame that long a smoothed aim jumps like an unsmoothed
    # one, so an aim run takes it after the twist has settled
    # each poll runs Python on the game thread and stalls PIE ~0.4 s (2026-11-14: hitches every ~1 s hid a reversal
    # and delayed a jump press): poll every 3 s, and take the screenshot after the route, away from its events
    shot_at = ((MOVES[-1][0] - 1.0 if a.aim_stand else AIM_START + 2.0) if a.aim_yaw is not None and not a.aim_mode
               else MOVES[-1][0] - 0.5)
    while time.time() < deadline:
        # every poll still costs the game thread a frame or two: once a second only where a screenshot has to be
        # timed (actions, captures), else every 3 s
        time.sleep(1 if a.action or a.capture else 3)
        st = run("poll")
        if a.action:
            # the retained screenshots, at the action's own moments (after its call, for a call that waits on a wall)
            spec = ACTIONS[a.action]
            t0 = 0.0
            if spec.get("after_call"):
                t0 = st["called"].get("0", [None])[0] if st.get("called") else None
            for i, ts in enumerate(spec["shots"]):
                if t0 is not None and st["last_t"] and st["last_t"] >= t0 + ts and i not in action_shots:
                    params["shot"] = f"{name}_pie{i}"
                    run("shot")
                    action_shots.add(i)
            called = st.get("called") or called
        elif st["last_t"] and st["last_t"] > shot_at and not shot_taken and not a.capture:
            run("shot")
            shot_taken = True
        if st["last_t"] and st["last_t"] >= MOVES[-1][0]:
            break
    if a.capture:
        time.sleep(5)  # the last HighResShot
    rec = run("dump")
    if a.pawn_setup or a.pawn_default:
        print("pawn setup:", run("setup_log"))
    stopped = run("stop")
    if a.pawn_default:
        print("pawn defaults restored:", stopped["log"][-len(a.pawn_default):])
    os.makedirs(a.out, exist_ok=True)
    json.dump(rec, open(os.path.join(a.out, f"{name}_pie_track.json"), "w"))
    if a.action and rec:
        from build_als import load as als_load, plan as als_plan
        man, _, _, tracks = als_load(a.intake, a.skeleton)
        p, _, _ = als_plan(man, prof, skel, tracks, None)
        if a.action in ("fall", "drop"):
            ok, obs = (judge_air(rec, prof, feet, json.load(open(a.ref_track))) if a.ref_track
                       else (bool(_flights(rec)), [f"air: {len(_flights(rec))} flight(s) recorded (no reference given)"]))
            cok, cobs = judge_continuity(rec, prof)
            ok, obs = ok and cok, obs + cobs
        else:
            ok, obs = judge_action(rec, prof, feet, a.action, p, tracks, called, a.ledge, rest_height)
        if a.action in ("crouch", "roll"):
            # a crouch pose carries the pelvis ~25 cm off the root, so a capsule turning under it swings the pelvis
            # faster than the standing limit: ALS's own character peaks at 169 cm/s on this route (limit 155, 1 frame
            # over), the ALS-pack build at 210 (9 frames of ~1450). 1 % of the frames here, 0.5 % elsewhere
            cok, cobs = judge_continuity(rec, prof, 0.01 if a.action == "crouch" else 0.005)
            ok, obs = ok and cok, obs + cobs
        shots = []
        for root, _, files in os.walk(os.path.join(a.project_saved, "Screenshots")):
            for f in files:
                if f.startswith(f"{name}_pie"):
                    shutil.copy2(os.path.join(root, f), os.path.join(a.out, f))
                    shots.append(f)
        obs.append(f"screenshots: {sorted(shots) or 'none found'}")
        print("\n".join(obs))
        print("PIE RESULT", "PASS" if ok and shots else "FAIL")
        return
    if a.turn and rec:
        if a.rotation_mode == "aiming" and a.ref_track:
            ok, obs = judge_turn_like(rec, json.load(open(a.ref_track)), TURN_YAWS)
        else:
            ok, obs = judge_turn(rec, prof, TURN_YAWS)
    elif a.capture in ("turn", "look", "turnmove") and rec:
        ok, obs = True, ["capture route (standing turns): judged by its frames and the continuity check"]
    elif action_check:
        import action_judges
        if not rec:
            ok, obs = False, ["FAIL: nothing recorded (PIE did not start?)"]
        else:
            res_ = action_judges.run(rec, prof, action_check["verify"].get("judges", []), judge_continuity)
            ok, obs = all(o for o, _ in res_), [f"action {action_check['name']} (spec route):"] + [x for _, ob in res_ for x in ob]
        print("\n".join(obs))
        shots = []
        for root, _, files in os.walk(os.path.join(a.project_saved, "Screenshots")):
            for f in files:
                if f.startswith(f"{name}_pie"):
                    shutil.copy2(os.path.join(root, f), os.path.join(a.out, f))
                    shots.append(os.path.join(a.out, f))
        print(f"screenshot: {shots or 'none found'}")
        print("PIE RESULT", "PASS" if ok and shots else "FAIL")
        return
    else:
        ok, obs = judge(rec, prof, ref_reach) if rec else (False, ["FAIL: nothing recorded (PIE did not start?)"])
    if rec:
        if not a.s_run:
            cok, cobs = judge_chooser(rec, "Lands" if a.jump_release else "Stops")
            ok, obs = ok and cok, obs + cobs
        if not a.turn and a.capture not in ("turn", "look", "turnmove"):
            sok, sobs = judge_states(rec)
            ok, obs = ok and sok, obs + sobs
        if not a.no_continuity:
            cok, cobs = judge_continuity(rec, prof)
            ok, obs = ok and cok, obs + cobs
        if a.ref_track and not a.turn and a.capture != "turn":
            pok, pobs = judge_posture(rec, prof, json.load(open(a.ref_track)), lean_base)
            ok, obs = ok and pok, obs + pobs
        if a.ref_track:
            lok, lobs = judge_legs(rec, prof, json.load(open(a.ref_track)))
            ok, obs = ok and lok, obs + lobs
            if a.capture != "turn":
                tok, tobs = judge_settle(rec, prof, json.load(open(a.ref_track)))
                ok, obs = ok and tok, obs + tobs
                bok, bobs = judge_bank(rec, prof, json.load(open(a.ref_track)))
                ok, obs = ok and bok, obs + bobs
            pok, pobs = judge_pops(rec, prof, json.load(open(a.ref_track)))
            ok, obs = ok and pok, obs + pobs
        if a.capture == "turnmove":
            cok, cobs = judge_turn_cancel(rec)
            ok, obs = ok and cok, obs + cobs
        if any("accel_d" in r for r in rec):
            aok, aobs = judge_accel(rec, prof, json.load(open(a.ref_track)) if a.ref_track else None)
            ok, obs = ok and aok, obs + aobs
        if a.ground:
            gok, gobs = judge_ground(rec, prof, rest_height)
            ok, obs = ok and gok, obs + gobs
        if a.pivot:
            pok, pobs = judge_pivot(rec, PIVOT_AT)
            ok, obs = ok and pok, obs + pobs
        if a.gait in ("run", "sprint") and not a.pivot and not a.s_run:
            gok, gobs = judge_gait(rec, a.gait, gait_target)
            ok, obs = ok and gok, obs + gobs
        if a.aim_mode:
            mok, mobs = judge_aim_mode(rec, AIM_START, a.aim_end)
            ok, obs = ok and mok, obs + mobs
        if a.crouch:
            cok, cobs = judge_crouch(rec, crouch_target)
            ok, obs = ok and cok, obs + cobs
        if a.aim_line is not None:
            cok, cobs = judge_aim_line(rec, a.aim_line)
            ok, obs = ok and cok, obs + cobs
        if a.jump_release:
            lok, lobs = judge_land_still(rec, prof, jumps)
            ok, obs = ok and lok, obs + lobs
        if not a.aim_stand and not a.strafe:
            iok, iobs = judge_idle_turns(rec, a.intake)
            ok, obs = ok and iok, obs + iobs
        sok, sobs = judge_settled(rec, a.intake)
        ok, obs = ok and sok, obs + sobs
        if not a.aim_stand:
            lok, lobs = judge_slide(rec, prof)
            ok, obs = ok and lok, obs + lobs
        if jumps:
            jok, jobs = judge_jump(rec, prof, jumps, jump_roles(a.intake))
            ok, obs = ok and jok, obs + jobs
        if a.ref_track and _flights(rec) and not a.ref_intake:  # (another pack's clips are other poses: not compared)
            aok, aobs = judge_air(rec, prof, feet, json.load(open(a.ref_track)))
            ok, obs = ok and aok, obs + aobs
        if a.aim_stand:
            aok, aobs = judge_aim_stand(rec, aim_steps)
            ok, obs = ok and aok, obs + aobs
        elif a.aim_yaw is not None and not a.aim_mode:
            aok, aobs = judge_aim(rec, a.aim_yaw, AIM_START, a.aim_input)
            ok, obs = ok and aok, obs + aobs
        if attack:
            aok, aobs = judge_attack(rec, prof, a.intake, attack, skel["bones"][0]["name"], a.mesh_yaw)
            ok, obs = ok and aok, obs + aobs
        if a.overlay_check:
            ook, oobs = judge_overlay(rec, prof, expected_overlay(a.intake, prof, a.overlay_check, a.mesh_yaw),
                                      json.load(open(a.ref_track)) if a.ref_track else None)
            ok, obs = ok and ook, obs + oobs
        if layering_judge:
            lok, lobs = layering_judge(rec)
            ok, obs = ok and lok, obs + lobs
    if a.capture:
        cap = os.path.join(a.out, "capture", f"{a.level.rsplit('/', 1)[-1]}_{a.capture}")
        os.makedirs(cap, exist_ok=True)
        n = 0
        for root, _, files in os.walk(os.path.join(a.project_saved, "Screenshots")):
            for f in files:
                if f.startswith(f"{name}_cap_"):
                    shutil.move(os.path.join(root, f), os.path.join(cap, f[len(name) + 5:]))
                    n += 1
        obs.append(f"capture: {n} frames in {cap}")
        print("\n".join(obs))
        print("PIE RESULT", "PASS" if ok else "FAIL")
        return
    shots = []
    for root, _, files in os.walk(os.path.join(a.project_saved, "Screenshots")):
        for f in files:
            if f.startswith(f"{name}_pie"):
                src = os.path.join(root, f)
                shutil.copy2(src, os.path.join(a.out, f))
                shots.append(os.path.join(a.out, f))
    obs.append(f"screenshot: {shots or 'none found'}")
    if not shots:
        ok = False
    print("\n".join(obs))
    print("PIE RESULT", "PASS" if ok else "FAIL")


if __name__ == "__main__":
    main()
