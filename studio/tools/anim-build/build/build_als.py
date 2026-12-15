"""Stage C + D, ALS branch (state machine + cycle blending, anim-architecture-method.md §7): from an intake, decide which
ALS pieces the pack supports, then build them under /Game/_AnimBuild/<N>/:

  curves     copies of the clips with ALS's curves added (FootLock_L/R from the clip's own foot contacts,
             Enable_FootIK_L/R = 1, RotationAmount on turn-in-place clips) — ALS's Create_Curves modifiers
  blend spaces  one per stance x direction: X = gait (1 walk, 2 run, 3 sprint), Y = stride (0 = the zero-stride pose,
             1 = the cycle) — ALS's walk/run/stride cycle blending
  ABP        parent UAnimBuildALSAnimInstance: state machine Idle / Moving / InAir, Moving = Blend Multi of the
             directions by VelocityBlend; then lean + spine rotation, the overlay layered per part, Slot, foot locking,
             foot offsets, pelvis offset and two-bone IK
  character  parent AAnimBuildALSCharacter: gait speeds = the cycles' measured speeds, ALS rotation modes

python build_als.py <intake_dir> <skeleton path> --folder /Game/_AnimBuild/<N> --name <N> [--plan-only]
          [--overlay <AnimSequence path>@<time>] [--url http://127.0.0.1:8001/mcp]
Prints the plan (what the pack supports and why), then one line: ALS BUILD RESULT DONE | PARTLY DONE | NOT DONE
"""
import argparse, glob, json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from mcp_client import Editor  # noqa: E402

DIRS = {"F": 0.0, "R": 90.0, "B": 180.0, "L": -90.0}
GAITS = {"walk": 1, "run": 2, "sprint": 3}
RATE = 30.0


def angdiff(a, b):
    return abs((a - b + 540) % 360 - 180)


def load(intake, skeleton):
    man = [a for a in json.load(open(os.path.join(intake, "manifest.json"), encoding="utf-8"))["anims"] if a["skeleton"] == skeleton]
    prof = next(p for p in json.load(open(os.path.join(intake, "profiles.json"), encoding="utf-8"))["profiles"] if p["path"] == skeleton)
    skel = next(s for s in json.load(open(os.path.join(intake, "skeletons.json"), encoding="utf-8"))["skeletons"] if s["path"] == skeleton)
    tracks = {}
    for f in sorted(glob.glob(os.path.join(intake, "anims_*.json"))):
        for a in json.load(open(f, encoding="utf-8"))["anims"]:
            if a["skeleton"] == skeleton:
                tracks[a["path"]] = a
    return man, prof, skel, tracks


def travel_deg(a):
    ft = a["features"]
    t = a.get("travel_deg")
    if t is None:
        t = ft.get("slide_dir") if ft.get("in_place") else ft.get("move_dir")
    if t is None and a.get("direction") in DIRS:
        t = DIRS[a["direction"]]
    return t


def nm(a):
    return a["path"].rsplit(".", 1)[-1]


# name tokens that end a clip's family prefix (M_Neutral_Walk_Loop_F -> m_neutral, ALS_N_Walk_F -> als_n)
FAMILY_END = {"walk", "run", "sprint", "jog", "stand", "crouch", "jump", "idle", "turn", "stop", "land", "pose", "poses",
              "lean", "loop", "start", "fall", "transition", "ao", "additive", "pivot", "stumble"}


def family(a):
    """The clip's style family: the name tokens before its first gait / action token. A pack can carry several full
    sets (GASP: Neutral and Relaxed); mixing them gave one character a neutral run and a relaxed crouch, lean and idle."""
    out = []
    for t in nm(a).lower().split("_"):
        if t in FAMILY_END:
            break
        out.append(t)
    return "_".join(out)


def nearest_dir(deg):
    if deg is None:
        return None
    d = min(DIRS, key=lambda k: angdiff(DIRS[k], deg))
    return d if angdiff(DIRS[d], deg) <= 30 else None


def anchor_family(man, stance):
    """The family to keep a stance's picks in: the one whose loops cover the most gait x direction cells, then the one
    with the most clips in the pack (its stops, jumps and turns come with it)."""
    from collections import Counter
    cover = {}
    for a in loops_of(man, stance):
        d = nearest_dir(travel_deg(a))
        if d:
            cover.setdefault(family(a), set()).add((gait_of(a, stance), d))
    count = Counter(family(a) for a in man)
    return max(cover, key=lambda f: (len(cover[f]), count[f])) if cover else None


def fam_key(a, fam):
    return 0 if fam is not None and family(a) == fam else 1


def _qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz)


def _qrot(q, v):
    inv = (-q[0], -q[1], -q[2], q[3])
    return _qmul(_qmul(q, (v[0], v[1], v[2], 0.0)), inv)[:3]


def hip_yaw(track, pelvis, q0, fwd):
    """Mean yaw (deg) of the pelvis over a clip, relative to rotation q0, about the up axis; None without rotations."""
    rows = (track or {}).get("tracks", {}).get(pelvis)
    if not rows or len(rows[0]) < 7:
        return None
    inv0 = (-q0[0], -q0[1], -q0[2], q0[3])
    sx = sy = 0.0
    for r in rows:
        f = _qrot(_qmul(r[3:7], inv0), fwd)
        a = math.atan2(f[0] * fwd[1] - f[1] * fwd[0], f[0] * fwd[0] + f[1] * fwd[1])
        sx, sy = sx + math.cos(a), sy + math.sin(a)
    return math.degrees(math.atan2(sy, sx))


def pelvis_z(track, pelvis):
    rows = (track or {}).get("tracks", {}).get(pelvis)
    return sum(r[2] for r in rows) / len(rows) if rows else None


def usable(a):
    # the capsule owns displacement (L2): cycles must be in place or carry root motion the graph discards
    return a["role"] != "root_motion_disabled" and not a["features"].get("additive")


def gait_of(a, stance):
    # ALS's crouch has one gait: a pack's slow and fast crouch loops are one set (GASP files its F crouch as a run)
    return "walk" if stance == "crouch" else a.get("gait")


def loops_of(man, stance):
    return [a for a in man if usable(a) and a["capability"] == "locomotion" and a["role"] == "loop" and a.get("gait") in GAITS
            and (a.get("stance") or "stand") == stance and a["features"]["speed"] > 20]


def pick_cycles(man, stance, tracks=None, pelvis=None, fwd=(0.0, 1.0, 0.0), fam=None):
    """Per gait and direction the best cycle: a locomotion loop of that stance whose body travels within 30 degrees of
    the direction (from the motion; names alone call ALS's sideways LF / RF cycles diagonals), in the stance's family.
    A side direction takes the hips-forward cycle, and the hips-back one at the same travel as <side>B (ALS's hip
    orientation; without it a back-left move blended the backward cycle with a hips-forward side cycle and the legs
    crossed). Which is which is measured: hips forward = the pelvis yaws against the travel, relative to the F cycle
    (ALS LF +46 deg moving left, LB -46; GASP calls the same pair LR / LL)."""
    loops = loops_of(man, stance)
    out = {}
    for gait in GAITS:
        gl = [a for a in loops if gait_of(a, stance) == gait]
        ref = None
        for d, deg in DIRS.items():  # F first: it is the hip reference
            c = [a for a in gl if travel_deg(a) is not None and angdiff(travel_deg(a), deg) <= 30]
            if not c:
                continue
            key = lambda a: (round(angdiff(travel_deg(a), deg) / 10), fam_key(a, fam), a["features"].get("cyclic_err") or 1)
            if d in ("L", "R") and ref:
                q0, y0 = ref
                ys = {a["path"]: hip_yaw(tracks.get(a["path"]), pelvis, q0, fwd) for a in c}
                if all(v is not None for v in ys.values()):
                    sign = 1 if deg > 0 else -1
                    fwd_c = [a for a in c if (ys[a["path"]] - y0) * sign < 0]
                    back_c = [a for a in c if (ys[a["path"]] - y0) * sign >= 0 and angdiff(travel_deg(a), deg) <= 10]
                    out.setdefault(gait, {})[d] = min(fwd_c or c, key=key)
                    back_c = [a for a in back_c if a is not out[gait][d]]
                    if back_c:
                        out[gait][d + "B"] = min(back_c, key=lambda a: (fam_key(a, family(out[gait][d])), key(a)))
                    continue
            if d in ("L", "R"):
                # no pelvis rotations in the intake: the names decide (ALS keeps LF / RF as the default hip
                # orientation, LB / RB for its hip-swap states)
                hips = lambda a: 0 if a.get("direction") == d else (1 if (a.get("direction") or "").startswith("F") else 2)
                c.sort(key=lambda a: (key(a)[0], key(a)[1], hips(a), key(a)[2]))
                out.setdefault(gait, {})[d] = c[0]
                back = [a for a in c if "B" in (a.get("direction") or "") and a is not c[0]]
                if back:
                    out[gait][d + "B"] = back[0]
                continue
            c.sort(key=key)
            out.setdefault(gait, {})[d] = c[0]
            if d == "F" and tracks is not None and pelvis:
                rows = (tracks.get(c[0]["path"]) or {}).get("tracks", {}).get(pelvis)
                if rows and len(rows[0]) >= 7:
                    q0 = rows[0][3:7]
                    ref = (q0, hip_yaw(tracks[c[0]["path"]], pelvis, q0, fwd))
    return out


def pick_idle(man, stance, fam=None, tracks=None, pelvis=None, pelvis_ref=None):
    """A named idle loop, else the stillest in-place idle, else the stance's base pose (ALS has no idle loop: its idle
    is the static ALS_N_Pose / ALS_CLF_Pose, with the overlay's idle on top). In the stance's family, and standing as
    high as the stance's cycles: a pack's sitting idle (GASP: M_interaction_bench_idle_loop) is filed as an idle too."""
    c = [a for a in man if usable(a) and a["capability"] == "locomotion" and a["role"] == "idle"
         and (a.get("stance") or "stand") == stance and a["features"]["in_place"] and a.get("gait") is None]
    if pelvis_ref and stance == "stand":
        # standing idles stand as high as the walk (GASP's bench idle sits at about half of it); a crouch idle may sit
        # lower than the crouch walk (GASP: 43 vs 68 cm)
        c = [a for a in c if (pelvis_z(tracks.get(a["path"]), pelvis) or pelvis_ref) >= 0.7 * pelvis_ref]
    c.sort(key=lambda a: (fam_key(a, fam), 0 if "idle" in a["path"].rsplit(".", 1)[-1].lower() else 1, 0 if a["features"]["length"] >= 0.5 else 1,
                          abs(a["features"].get("turn") or 0), a["features"]["net_travel"], -a["features"]["length"]))
    if c:
        return c[0]
    poses = [a for a in man if a["role"] == "additive_or_pose" and not a["features"].get("additive") and a.get("gait") is None
             and (a.get("stance") or "stand") == stance and a.get("direction") is None and a["features"]["in_place"]
             and a["path"].rsplit(".", 1)[-1].lower().endswith("pose")]
    poses.sort(key=lambda a: len(a["path"]))
    return poses[0] if poses else None


def foot_spread(track, feet):
    """(min, max) horizontal distance between the two feet over a clip, and how far either foot moves (cm)."""
    tr = (track or {}).get("tracks", {})
    if len(feet) != 2 or any(f not in tr for f in feet):
        return None
    a, b = tr[feet[0]], tr[feet[1]]
    d = [math.hypot(x[0] - y[0], x[1] - y[1]) for x, y in zip(a, b)]
    move = max(max(math.dist(a[0][:3], p[:3]) for p in a), max(math.dist(b[0][:3], p[:3]) for p in b))
    return min(d), max(d), move


def pick_stride_poses(man, stance, cycles, fam=None, tracks=None, feet=()):
    """ALS's zero-stride poses (ALS_N_WalkPose_F, _RunPose_L ...): the stride axis's 0 end for a gait and direction.
    A direction without one uses the stance's idle pose. A stride pose holds still with the feet closer than the
    cycle's widest step: GASP files lean poses (M_Relaxed_Walk_Poses_Lean_L_R, 0.67 s, moving) as walk poses too."""
    poses = [a for a in man if a["role"] == "additive_or_pose" and not a["features"].get("additive") and a.get("gait") in GAITS
             and (a.get("stance") or "stand") == stance and a["features"]["in_place"]]
    out = {}
    for g, by_dir in cycles.items():
        for d, cyc in by_dir.items():
            p = [a for a in poses if a["gait"] == g and a.get("direction") == d]
            if not p and stance == "crouch":
                # ALS's crouch has one zero-stride pose for every direction (ALS_CLF_WalkPose)
                p = [a for a in poses if a["gait"] == g and a.get("direction") is None]
            if tracks is not None and feet:
                cs = foot_spread(tracks.get(cyc["path"]), feet)

                def ok(a):
                    s = foot_spread(tracks.get(a["path"]), feet)
                    return s is None or cs is None or (s[2] < 3.0 and s[1] <= 0.6 * cs[1])
                p = [a for a in p if ok(a)]
            if p:
                out.setdefault(g, {})[d] = min(p, key=lambda a: (fam_key(a, fam), len(a["path"])))
    return out


def signed_turn(a):
    """The clip's turn in degrees, + right. A half turn reads as +-180 from the motion: the name's side decides."""
    t = a["features"].get("turn") or 0.0
    nm = a["path"].rsplit(".", 1)[-1].lower()
    if abs(abs(t) - 180) < 30:
        if re_side(nm) == "R":
            t = abs(t)
        elif re_side(nm) == "L":
            t = -abs(t)
    return t


def re_side(nm):
    import re
    m = re.search(r"(^|_)(l|r|left|right)(?:foot)?(?=90|180|_|$)", nm)
    return None if not m else ("L" if m.group(2) in ("l", "left") else "R")


def pick_turns(man, stance, fam=None):
    """ALS TurnInPlaceValues: a 90 and a 180 clip per side. ALS's own turn-in-place clips are TurnIP_*; its Rotate_*
    clips loop for the aiming mode's rotate in place, so clips named as turns come first."""
    c = [a for a in man if usable(a) and a["role"] == "turn_in_place" and (a.get("stance") or "stand") == stance]
    out = {}
    for key, lo, hi in (("TurnLeft90", -135, -45), ("TurnRight90", 45, 135), ("TurnLeft180", -225, -135), ("TurnRight180", 135, 225)):
        k = [a for a in c if lo <= signed_turn(a) <= hi]
        if k:
            out[key] = min(k, key=lambda a: (fam_key(a, fam), 0 if "turn" in a["path"].rsplit(".", 1)[-1].lower() else 1,
                                             abs(abs(signed_turn(a)) - (90 if key.endswith("90") else 180))))
    return out


def pick_stops(man, stance, fam=None, tracks=None, root=None):
    """ALS (N) Stop: a stop clip per foot (ALS_N_Stop_L_Down / _R_Down, authored as additives over the base pose).
    Full-pose stop clips work too (GASP: M_Neutral_Run_Stop_F_Lfoot, per gait and direction): the forward one, from
    the run (ALS stops every gait with one clip, and its default gait is the run), in the stance's family. The graph
    plays an additive over the idle pose and a full pose as it is, root-locked."""
    order = {None: 0, "run": 1, "walk": 2}

    def travels(a):
        # a stop whose root travels needs its playback matched to the capsule's remaining distance (GASP: distance
        # matching); ALS has none. Played against a braking capsule, GASP's Run_Stop_F (362 cm at a near-constant
        # 500 cm/s, then halting in 0.3 s) slid and popped: 10-50 foot teleports and 12+ pelvis jumps per stop, where
        # ALS's in-place additive stops score 0. Such stops are left out; the cycle blends to idle (ALS without stops)
        rr = (tracks or {}).get(a["path"], {}).get("tracks", {}).get(root)
        return bool(rr) and max(math.dist(rr[0][:3], x[:3]) for x in rr) > 20.0
    c = [a for a in man if a["role"] != "root_motion_disabled" and "stop" in nm(a).lower() and not travels(a)
         and (a.get("stance") or "stand") == stance and a.get("gait") in order
         and (a["features"].get("additive") or a.get("direction") in (None, "F"))]
    out = {}
    for side in ("L", "R"):
        k = [a for a in c if re_side(nm(a).lower()) == side]
        if k:
            out[side] = min(k, key=lambda a: (fam_key(a, fam), order[a.get("gait")], len(a["path"])))
    return out if len(out) == 2 else {}


def pick_lean_poses(man, fam=None):
    """ALS's lean: full-body additive poses (ALS_N_LeanPose_0 / F / B / L / R) in a blend space driven by the lean amount.
    A spine-only procedural lean bent the upper body over an upright pelvis in a turn, where ALS banks the whole body."""
    nm = lambda a: a["path"].rsplit(".", 1)[-1].lower()
    c = [a for a in man if a["features"].get("additive") and "lean" in nm(a) and "fall" not in nm(a) and "air" not in nm(a)]
    c.sort(key=lambda a: fam_key(a, fam))
    out = {}
    for a in c:
        d = a.get("direction") or ("0" if nm(a).endswith("_0") or nm(a).endswith("pose") else None)
        if d in ("F", "B", "L", "R", "0") and d not in out:
            out[d] = a
    return out if {"L", "R", "F", "B"} <= set(out) else {}


def pick_transitions(man, fam=None):
    """ALS's dynamic-transition clips (ALS_N_Transition_L / _R): in-place, one per side, named as transitions; a stance
    change (GASP: Transition_Stand_to_Crouch) is not one. Played from their second half, one foot steps over."""
    c = [a for a in man if "transition" in nm(a).lower() and a["features"].get("in_place")
         and "crouch" not in nm(a).lower() and "stand" not in nm(a).lower() and (a.get("stance") or "stand") == "stand"]
    out = {}
    for side in ("L", "R"):
        k = [a for a in c if re_side(nm(a).lower()) == side]
        if k:
            out[side] = min(k, key=lambda a: (fam_key(a, fam), len(a["path"])))
    return out if len(out) == 2 else {}


def _track(tracks, a, bone):
    return ((tracks or {}).get(a["path"]) or {}).get("tracks", {}).get(bone)


def land_start(tracks, a, root):
    """Where a landing clip touches down (s): the first key whose root is within 2 cm of the height it ends at. ALS's
    landing clips start on the ground (0). GASP's start in the air (its light landing: 4.7 m up, down at 0.6 s): played
    from 0 as the landing reaction, the airborne pose lifted the feet 15 cm in the frame of the touch-down."""
    rr, tt = _track(tracks, a, root), ((tracks or {}).get(a["path"]) or {}).get("times")
    if not rr or not tt:
        return 0.0
    k = next((i for i in range(len(rr)) if abs(rr[i][2] - rr[-1][2]) <= 2.0), 0)
    return round(float(tt[k]), 3)


def pick_stance_changes(man, tracks, pelvis, root, stand_z, crouch_z):
    """ALS's (N)->(CLF) / (CLF)->(N) transition clips (ALS_N_to_CLF, ALS_CLF_to_N), found by what they do: an in-place
    clip of at most 2.5 s whose pelvis goes from the standing idle's height to the crouch idle's, or back."""
    out = {}
    if not stand_z or not crouch_z or crouch_z > 0.85 * stand_z:
        return out
    tol = 0.15 * (stand_z - crouch_z)
    for a in man:
        pz, rr = _track(tracks, a, pelvis), _track(tracks, a, root)
        # (a pose asset with one frame per pose also "moves" between heights: ALS_Props_Barrel_Poses)
        if not pz or a["features"].get("additive") or a["features"]["length"] > 2.5 or a["role"] in ("loop", "additive_or_pose"):
            continue
        if rr and max(math.dist(rr[0][:3], x[:3]) for x in rr) > 20.0:
            continue
        z0, z1 = pz[0][2], pz[-1][2]
        key = "down" if abs(z0 - stand_z) < tol and abs(z1 - crouch_z) < tol else ("up" if abs(z0 - crouch_z) < tol and abs(z1 - stand_z) < tol else None)
        # a locomotion clip before a prop's pose sheet that happens to hold both heights (ALS_Props_Box_Poses)
        rank = lambda x: (0 if x["capability"] == "locomotion" else 1, -x["features"]["length"])
        if key and (key not in out or rank(a) < rank(out[key])):
            out[key] = a
    return out


def pick_accel(man, fam=None):
    """ALS's acceleration detail (ALS_N_LocoDetail_Accel_F / B / L / R): additive clips named accel, one per direction."""
    c = sorted((a for a in man if a["features"].get("additive") and "accel" in nm(a).lower()), key=lambda a: fam_key(a, fam))
    out = {}
    for a in c:
        if a.get("direction") in DIRS and a["direction"] not in out:
            out[a["direction"]] = a
    return out if set(out) == set(DIRS) else {}


def pick_mantles(man, tracks, root, fwd):
    """ALS's mantles (ALS_N_Mantle_1m / _2m): clips named mantle or climb whose root climbs onto a ledge and stays there.
    By the root's rise, a low and a high one; of several with one rise, the one that travels least (from standing:
    GASP has a stand / walk / run start for each). The root's path relative to its end, resampled at 30 fps, is what
    the character follows (ALS authors it as Position / Correction curves)."""
    c = []
    for a in man:
        n, rr = nm(a).lower(), _track(tracks, a, root)
        if not rr or a["features"].get("additive") or not ("mantle" in n or "climb" in n):
            continue
        rise = rr[-1][2] - rr[0][2]
        if rise < 40.0 or max(x[2] for x in rr) - rr[-1][2] > 0.15 * rise:
            continue
        ahead = sum((rr[-1][k] - rr[0][k]) * fwd[k] for k in range(2))
        c.append((round(rise / 25.0), abs(ahead), len(n), a))
    if not c:
        return {}
    c.sort(key=lambda x: x[:3])
    low = c[0]
    high = next((x for x in sorted(c, key=lambda x: (-x[0], x[1], x[2])) if x[0] >= 1.4 * low[0]), None)
    out = {}
    for key, pick in (("low", low), ("high", high)):
        if not pick:
            continue
        a = pick[3]
        tr = tracks[a["path"]]
        rr, times = tr["tracks"][root], tr["times"]
        n30 = int(round(tr["length"] * 30.0)) + 1
        z, f = [], []
        for i in range(n30):
            t = min(i / 30.0, times[-1])
            j = max(0, min(len(times) - 2, next((k for k in range(len(times) - 1) if times[k + 1] >= t), len(times) - 2)))
            u = (t - times[j]) / max(times[j + 1] - times[j], 1e-6)
            pos = [rr[j][k] + (rr[j + 1][k] - rr[j][k]) * u for k in range(3)]
            z.append(round(pos[2] - rr[-1][2], 2))
            f.append(round(sum((pos[k] - rr[-1][k]) * fwd[k] for k in range(2)), 2))
        out[key] = {"clip": a, "rise": round(rr[-1][2] - rr[0][2], 1), "z": z, "forward": f}
    return out


def pick_get_ups(man, tracks, pelvis, head, mesh_yaw):
    """ALS's get-ups after a ragdoll (ALS_CLF_GetUp_Back / _Front): lying on the back (face up) or on the front, by the
    name. With each the yaw from pelvis to head in its first frame, in the actor's frame: the ragdoll's own lie is
    measured the same way and the actor turned to match."""
    out = {}
    for a in man:
        n = nm(a).lower()
        if a["role"] != "get_up" and "getup" not in n.replace("_", ""):
            continue
        side = "back" if any(t in n for t in ("back", "faceup", "supine")) else ("front" if any(t in n for t in ("front", "facedown", "prone", "belly")) else None)
        pz, hd = _track(tracks, a, pelvis), _track(tracks, a, head)
        if not side or side in out or not pz or not hd or a["features"].get("additive"):
            continue
        yaw = math.degrees(math.atan2(hd[0][1] - pz[0][1], hd[0][0] - pz[0][0])) + mesh_yaw
        out[side] = {"clip": a, "head_yaw": round((yaw + 180.0) % 360.0 - 180.0, 1)}
    return out if len(out) == 2 else {}


def pick_land(man, fam=None):
    """ALS Land: a light landing clip; the graph adds it over the locomotion as an additive made against the idle pose,
    as strong as the fall was fast (ALS: Land_Light / _Heavy). Full-pose clips only: the additive is built here."""
    nm = lambda a: a["path"].rsplit(".", 1)[-1].lower()
    c = [a for a in man if a["capability"] == "jump" and a["role"] == "land" and not a["features"].get("additive")
         and "roll" not in nm(a) and a["features"].get("ends_standing") is not False]
    # a standing, forward (or undirected), light landing: GASP has one per gait and direction (Jump_B_Land_Run_Light
    # is a backward jump's) and stumbles; the slowest of the rest travels least once root-locked
    c.sort(key=lambda a: (0 if a.get("gait") is None else 1, 0 if a.get("direction") in (None, "F") else 1,
                          0 if "stumble" not in nm(a) else 1, 0 if "light" in nm(a) else 1, 0 if "heavy" not in nm(a) else 1,
                          fam_key(a, fam), a["features"].get("speed") or 0, len(nm(a))))
    return c[0] if c else None


def pick_air(man, fam=None):
    """ALS's in-air poses: a rising loop (ALS_N_JumpLoop) and a falling loop (ALS_N_FallLoop), blended by the
    vertical speed. Without a rising loop, a take-off clip."""
    jumps = [a for a in man if usable(a) and a["capability"] == "jump"]
    nm = lambda a: a["path"].rsplit(".", 1)[-1].lower()
    loops = [a for a in jumps if a["role"] == "fall_loop" and "fast" not in nm(a)]
    fall = [a for a in loops if "jump" not in nm(a)] or loops
    # a rising loop (ALS_N_JumpLoop); without one the fall loop is held through the rise too. A take-off clip (GASP's
    # Jump_F_Start_*) plays its run-up and crouch in the air
    rise = [a for a in loops if "jump" in nm(a) and "fall" not in nm(a)] or fall
    land = [a for a in jumps if a["role"] == "land"]
    pick = lambda c: min(c, key=lambda a: (fam_key(a, fam), a.get("stance") is not None, len(nm(a)), a["features"]["length"])) if c else None
    return {"fall": pick(fall), "rise": pick(rise), "land": pick(land)}


def apply_layout(states, man, layout):
    """Each state's sub-states from a reference's overlay layout (intake/overlay_layout.py): matched by sheet name; the
    aim sweeps by name in this pack."""
    if not layout:
        return states
    by_sheet = {v["sheet"]: (k, v) for k, v in layout.items()}
    sweeps = {nm(a): a["path"] for a in man if "sweep" in nm(a).lower()}
    for st_ in states:
        hit = by_sheet.get(nm({"path": st_["anim"]}))
        if not hit:
            continue
        subs = {}
        for kind in ("Relaxed", "Ready", "Aiming"):
            v = hit[1]["subs"].get(kind)
            if not v:
                continue
            subs[kind] = {"times": [v["stand"] or 0.0, v["move"] if v["move"] is not None else (v["stand"] or 0.0),
                                    v["crouch"] if v["crouch"] is not None else (v["stand"] or 0.0)],
                          "sweep": sweeps.get(v.get("sweep") or ""), "sweep_crouch": sweeps.get(v.get("sweep_crouch") or ""),
                          "secondary": v.get("secondary")}
        if "Relaxed" in subs:
            st_["subs"] = subs
            st_["times"] = subs["Relaxed"]["times"]
            st_["reference_name"] = hit[0]
            # ALS OverlayOverrideState frames (1 mantling, 2 rolling, 3 getting up)
            st_["override"] = hit[1].get("override") or {}
    return states


def pick_secondary_motion(man):
    """ALS_N_SecondaryMotion: an additive loop of small body motion every overlay state plays on its pose (x 0.75)."""
    c = [a for a in man if a["features"].get("additive") and "secondary" in nm(a).lower()]
    return min(c, key=lambda a: len(nm(a))) if c else None


def pick_overlay_sheets(man):
    """ALS's overlay states: pose sheets (ALS_StanceVariation_*, ALS_Props_*_Poses), full poses of a few frames that carry
    Layering_* curves. Frame 0 stands, the next one moves, the next crouches (ALS reads them at 0 / 0.04 / 0.08 s).
    The plain one (Normal / Default) first: ALS's Default state."""
    out = []
    for a in man:
        curves = [c if isinstance(c, str) else c.get("name") for c in (a.get("curves") or [])]
        if a["features"].get("additive") or a["features"]["length"] > 0.5 or not any(str(c).startswith("Layering_") for c in curves):
            continue
        n = nm(a)
        label = n.split("_Props_")[-1].split("StanceVariation_")[-1].replace("_Poses", "").replace("ALS_", "")
        ln = a["features"]["length"]
        out.append({"name": label, "anim": a["path"], "times": [0.0, min(0.04, ln), min(0.08, ln)]})
    out.sort(key=lambda s_: (0 if s_["name"].lower() in ("normal", "default") else 1, s_["name"]))
    return out


def pick_look_sweeps(man, fam=None):
    """ALS's aim offset: additive look sweeps, up / forward / down (ALS_N_Look_U / F / D_Sweep), each sweeping the yaw
    from fully left to fully right over its length. A blend space over the pitch, evaluated at a time for the yaw.
    A prop's own aim sweeps (ALS_Props_*_Aim_Sweep) belong to its overlay state, not here."""
    low = lambda a: nm(a).lower()
    out = {}
    for a in sorted((a for a in man if a["features"].get("additive") and "sweep" in low(a) and "look" in low(a) and "props" not in low(a)),
                    key=lambda a: (fam_key(a, fam), len(low(a)))):
        k = next((k for k, t in (("U", "_u_"), ("D", "_d_"), ("F", "_f_")) if t in low(a)), None)
        if k and k not in out:
            out[k] = a
    return out if set(out) == {"U", "F", "D"} else {}


def pick_rotates(man, turns, fam=None, stance="stand"):
    """ALS RotateInPlace (Aiming): a looping rotate clip per side (ALS_N_Rotate_L90 / R90; crouched, (CLF) Rotate:
    ALS_CLF_Rotate_L90 / R90), not one of the turn-in-place clips already picked."""
    used = {t["path"] for t in turns.values()}
    c = [a for a in man if usable(a) and a["role"] == "turn_in_place" and (a.get("stance") or "stand") == stance and a["path"] not in used
         and "rotate" in nm(a).lower()]
    out = {}
    for side, lo, hi in (("L", -135, -45), ("R", 45, 135)):
        k = [a for a in c if lo <= signed_turn(a) <= hi]
        if k:
            out[side] = min(k, key=lambda a: (fam_key(a, fam), abs(abs(signed_turn(a)) - 90)))
    return out if set(out) == {"L", "R"} else {}


def pick_air_detail(man, tracks, ik, fwd, air, flail, fam=None):
    """ALS's in-air and landing states (Main Movement States: Jump / Fall / Land / Land Movement, read from ALS_AnimBP):
      starts     take-off clips by the foot that is behind as they begin (Jump Left / Right Foot), a walk and a run one
      fall_fast  a faster fall loop, blended in by the fall speed
      land_light / land_heavy   full-body landings in place (Land: no input), also the pose the fall blends toward
      land_add_light / _heavy   additive landings (Land Movement: input held)
      lean       additive in-air lean poses (0 / F / B / L / R)
    {} unless the pack has take-offs for both feet and a rise and a fall loop: then the simple fall-speed blend stays."""
    low = lambda a: nm(a).lower()
    if not ik or not air.get("rise") or not air.get("fall"):
        return {}
    starts = {}
    c = [a for a in man if usable(a) and a["capability"] == "jump" and a["role"] == "jump" and not a["features"].get("additive")]
    for a in sorted(c, key=lambda a: (fam_key(a, fam), 0 if a.get("direction") in (None, "F", "FL", "FR") else 1, len(low(a)))):
        tl, tr = _track(tracks, a, ik["l"]["fk"]), _track(tracks, a, ik["r"]["fk"])
        if not tl or not tr:
            continue
        ahead = lambda p_: sum(p_[i] * fwd[i] for i in range(3))
        side = "L" if ahead(tl[0]) < ahead(tr[0]) else "R"
        starts.setdefault(side, {}).setdefault("walk" if a.get("gait") == "walk" else "run", a)
    if set(starts) != {"L", "R"}:
        return {}
    for side in starts:
        one = starts[side].get("run") or starts[side].get("walk")
        starts[side] = {"walk": starts[side].get("walk") or one, "run": starts[side].get("run") or one}
    falls = [a for a in man if usable(a) and a["capability"] == "jump" and a["role"] == "fall_loop" and "fast" in low(a)]
    lands = [a for a in man if a["capability"] == "jump" and a["role"] == "land" and not a["features"].get("additive") and "roll" not in low(a)
             and a.get("gait") is None and (a["features"].get("net_travel") or 0.0) < 30.0]
    light = sorted(lands, key=lambda a: (fam_key(a, fam), 0 if "light" in low(a) else 1, "heavy" in low(a), len(low(a))))
    heavy = sorted(lands, key=lambda a: (fam_key(a, fam), 0 if "heavy" in low(a) else 1, len(low(a))))
    adds = [a for a in man if a["features"].get("additive") and "land" in low(a)]
    add_light = sorted(adds, key=lambda a: (fam_key(a, fam), 0 if "light" in low(a) else 1, len(low(a))))
    add_heavy = sorted(adds, key=lambda a: (fam_key(a, fam), 0 if "heavy" in low(a) else 1, len(low(a))))
    lean = {}
    for a in sorted((a for a in man if a["features"].get("additive") and "lean" in low(a) and ("fall" in low(a) or "air" in low(a))),
                    key=lambda a: fam_key(a, fam)):
        d = a.get("direction") or ("0" if low(a).endswith("_0") or low(a).endswith("pose") else None)
        if d in ("F", "B", "L", "R", "0") and d not in lean:
            lean[d] = a
    return {"starts": starts, "length": round(min(a["features"]["length"] for s_ in starts.values() for a in s_.values()), 3),
            "paired": any(s_["walk"] is not s_["run"] for s_ in starts.values()),
            "loop": air["rise"], "fall": air["fall"], "fall_fast": falls[0] if falls else air["fall"], "flail": flail,
            "land_light": light[0] if light else None, "land_heavy": heavy[0] if heavy else (light[0] if light else None),
            "land_add_light": add_light[0] if add_light else None, "land_add_heavy": add_heavy[0] if add_heavy else None,
            "lean": lean if {"L", "R", "F", "B"} <= set(lean) else {}}


def contacts(track, feet, root, pivot=False):
    """ALS FootLock curve per foot from the clip's own motion: 1 while the foot is planted (low and still; in place:
    low and sliding back at the body speed), as intake's foot contacts. pivot: a turn in place, whose root stays put
    while the feet step around it without lifting much; a planted foot there must also keep still horizontally (a
    height-only test locked both feet through ALS's TurnIP_R90, whose own FootLock drops to 0 mid-turn, and ALS's lock
    logic then toggled every frame)."""
    tr, times = track["tracks"], track["times"]
    n = len(times)
    if n < 2:
        return {f: ([0.0], [1.0]) for f in feet}
    dt = max(track["length"], 1e-3) / (n - 1)
    rp = [p[:3] for p in tr.get(root, [[0, 0, 0]] * n)]
    out = {}
    for f in feet:
        p = [x[:3] for x in tr[f]]
        zs = [x[2] for x in p]
        zlo, zrng = min(zs), max(zs) - min(zs)
        vals = []
        for i in range(n):
            j = min(i, n - 2)
            rel_v = math.dist([p[j + 1][k] - rp[j + 1][k] for k in range(3)], [p[j][k] - rp[j][k] for k in range(3)]) / dt
            vz = abs(p[j + 1][2] - p[j][2]) / dt
            low = zs[i] - zlo <= 0.3 * zrng + 1.0
            still = math.hypot(p[j + 1][0] - p[j][0], p[j + 1][1] - p[j][1]) / dt < 15.0 if pivot else True
            vals.append(1.0 if low and vz < 15.0 and still else 0.0)
        # a single planted / lifted frame between others is noise
        for i in range(1, n - 1):
            if vals[i - 1] == vals[i + 1] != vals[i]:
                vals[i] = vals[i - 1]
        if pivot:
            # ALS's turn clips release the lock over a ramp (TurnIP_R90: keys 1 -> 0 -> 1 across the clip), and ALS's
            # lock alpha follows the curve down: a 0/1 step let the foot jump ~2 cm to the animation in one frame.
            # Ramp each release / re-plant over 0.25 s, keeping 1 only where the foot is planted on both sides
            k = max(1, int(round(0.125 / dt)))
            vals = [round(sum(vals[max(0, i - k):i + k + 1]) / len(vals[max(0, i - k):i + k + 1]), 3) for i in range(n)]
        out[f] = (times, vals)
    return out


PLANT_STOP = False


def pick_plants(stance, tracks, ik, root):
    """ALS's (N) Stop States need no stop clips: when the movement ends with both feet off the ground, the legs go to a
    planted pose, a single frame of the walk cycles (ALS: Walk_F @0.133 for the left foot ...). Here: the frame of the
    slowest gait's forward cycle in the middle of each foot's plant, from the clip's own foot contacts."""
    cyc = stance["cycles"]
    g = "walk" if "walk" in cyc else next(iter(cyc), None)
    clip = g and (cyc[g].get("F") or next(iter(cyc[g].values()), None))
    tr = clip and tracks.get(clip["path"])
    if not tr or not ik:
        return {}
    con = contacts(tr, [ik[s_]["fk"] for s_ in ("l", "r")], root)
    out = {}
    for s_ in ("l", "r"):
        times, vals = con[ik[s_]["fk"]]
        # the longest run of planted keys (a loop: the run may wrap)
        n = len(vals)
        best, start = 0, None
        for i0 in range(n):
            if vals[i0] >= 0.5 and vals[i0 - 1] < 0.5:
                k = 0
                while k < n and vals[(i0 + k) % n] >= 0.5:
                    k += 1
                if k > best:
                    best, start = k, i0
        if start is None:
            return {}
        out[s_.upper()] = round(times[(start + best // 2) % n], 3)
    return {"clip": clip, "times": out}


def pick_sprint_impulse(man, stances):
    """ALS_N_Sprint_F_Impulse: the forward sprint leaning into the acceleration, blended over the sprint by the forward
    acceleration (BaseLayer's Two Way Blend by RelativeAccelerationAmount.X). A full-body clip named sprint + impulse,
    not an arms layer."""
    f = ((stances.get("stand") or {}).get("cycles") or {}).get("sprint", {}).get("F")
    if not f:
        return None
    c = [a for a in man if "impulse" in nm(a).lower() and "sprint" in nm(a).lower()
         and not any(k in nm(a).lower() for k in ("arm", "prop")) and not a["features"].get("additive") and a["path"] != f["path"]]
    return min(c, key=lambda a: len(nm(a))) if c else None


# intake/action_rules.py's action names -> this character's
ACTION_KEYS = {"Mantle_1m": "MantleLow", "Mantle_2m": "MantleHigh", "LandRoll": "Roll", "GetUpFront": "GetUpFront", "GetUpBack": "GetUpBack"}


def overlay_enum(name):
    """An overlay state's name as ALS's EALSOverlayState spells it ("Pistol 1H" -> "PistolOneHanded")."""
    return name.replace(" ", "").replace("1H", "OneHanded").replace("2H", "TwoHanded").replace("_", "").lower()


def action_rules(rules, man, p, states, a):
    """From a reference's action rules (intake/action_rules.py): each action's end time and early blend-out (scaled to
    this pack's clip length), and per overlay state the montage variant (a clip of this pack with the reference's
    variant's sequence name) and the overlay override. Returns (rules, variants, extra montages {key: clip path})."""
    by_name = {nm(c): c for c in man}
    ours = {"Roll": p["roll"], "MantleLow": (p["mantles"].get("low") or {}).get("clip"), "MantleHigh": (p["mantles"].get("high") or {}).get("clip"),
            "GetUpFront": (p["get_ups"].get("front") or {}).get("clip"), "GetUpBack": (p["get_ups"].get("back") or {}).get("clip")}
    out_rules, out_variants, extra = {}, {}, {}
    short = lambda path: (path or "").rsplit("/", 1)[-1].split(".")[0]
    for ref_action, rows in rules.get("montages", {}).items():
        key = ACTION_KEYS.get(ref_action)
        clip = ours.get(key) if key else None
        base = rows.get("Default") or next(iter(rows.values()))
        if not clip or not base or not base.get("length"):
            continue
        k = clip["features"]["length"] / base["length"]
        r = {"end_time": round((base.get("action_end") or 0.0) * k, 3)}
        eo = base.get("early_out")
        if eo:
            r.update({"early_out_start": round(eo["start"] * k, 3), "early_out_blend": eo["blend"], "early_out_in_air": eo["in_air"],
                      "early_out_crouched": eo["crouch"], "early_out_input": eo["input"]})
        out_rules[key] = r
        for st_ in states:
            ov = overlay_enum(st_.get("reference_name") or st_["name"])
            variant = next((v for o, v in rules.get("variants", {}).get(ref_action, {}).items() if o.lower() == ov), None)
            row = rows.get(variant) if variant else None
            if not row:
                continue
            seq = short(row.get("sequence"))
            montage = None
            if seq and seq != short(base.get("sequence")) and seq in by_name:
                # the variant has its own clip in this pack (ALS's left-handed 1 m mantle)
                vkey = f"{key}_{variant}"
                extra[vkey] = by_name[seq]["path"]
                montage = f"{a.folder}/AM_{a.name}_{vkey}.AM_{a.name}_{vkey}"
            if montage or row.get("overlay_override"):
                out_variants[f"{key}.{st_.get('reference_name') or st_['name']}"] = {"montage": montage, "override": int(row.get("overlay_override") or 0)}
    return out_rules, out_variants, extra


def plan(man, prof, skel, tracks, overlay):
    rows, gaps = [], []
    legs = [c for c in prof["chains"] if c["role"] == "leg"]
    feet = [f for fs in prof["foot_sets"] for f in fs["feet"]]
    pos = {b["name"]: b["pos"] for b in skel["bones"]}
    helpers = {b for c in prof["chains"] if c["role"] == "helper" for b in c["bones"]}
    parent = {b["name"]: b["parent"] for b in skel["bones"]}
    zmin = min(p[2] for p in pos.values())
    stances = {}
    fwd = tuple(prof.get("forward") or (0.0, 1.0, 0.0))
    fams = {}
    for stance in ("stand", "crouch"):
        fam = fams[stance] = anchor_family(man, stance)
        cyc = pick_cycles(man, stance, tracks, prof["pelvis"], fwd, fam)
        main_f = next((by_dir["F"] for by_dir in cyc.values() if "F" in by_dir), None)
        idle = pick_idle(man, stance, fam, tracks, prof["pelvis"], main_f and pelvis_z(tracks.get(main_f["path"]), prof["pelvis"]))
        if cyc and idle:
            stances[stance] = {"cycles": cyc, "idle": idle, "turns": pick_turns(man, stance, fam),
                               "stride_poses": pick_stride_poses(man, stance, cyc, fam, tracks, feet)}
    if "stand" not in stances:
        return None, [("L3", "none", "no standing idle + loops: nothing to cycle-blend")], ["no standing cycles"]
    st = stances["stand"]
    speeds, dir_speed = {}, {}
    for g, by_dir in st["cycles"].items():
        main = by_dir.get("F") or next(iter(by_dir.values()))
        speeds[g] = round(main["features"]["speed"], 1)
        # each direction's own speed over the forward one: GASP strafes slower than it runs forward (run F 500, L 350,
        # B 300) where ALS's cycles share one speed; the play rate and the strafe speed follow the blend of these
        dir_speed[g] = [round((by_dir[d]["features"]["speed"] if d in by_dir else main["features"]["speed"]) / max(main["features"]["speed"], 1.0), 3)
                        for d in ("F", "B", "L", "R")]
        # ALS's own cycles differ by up to 17 % (run B 0.835) and ALS plays them at one speed: below 20 % keep that
        if min(dir_speed[g]) >= 0.8:
            dir_speed[g] = [1.0, 1.0, 1.0, 1.0]
    dirs_all = set.intersection(*[{d for d in v if d in DIRS} for v in st["cycles"].values()])
    rows.append(("L3 family", f"stand: {fams.get('stand')}, crouch: {fams.get('crouch')}",
                 "the name family whose loops cover the most gait x direction cells; every pick prefers it"))
    rows.append(("L3 cycles", "; ".join(f"{g}: " + ", ".join(f"{d} {nm(c)}" for d, c in sorted(v.items())) + f" @ {speeds[g]} cm/s"
                                        + ("" if all(abs(x - 1) < 0.1 for x in dir_speed[g]) else f" (F/B/L/R speed x {dir_speed[g]})")
                                        for g, v in st["cycles"].items()),
                 "loops of the standing set, picked by the direction the feet travel"))
    rows.append(("L3 idle", st["idle"]["path"].rsplit(".", 1)[-1], "a named idle loop, else the stillest idle, else the base pose"))
    sp = st["stride_poses"]
    rows.append(("L3 stride", ", ".join(f"{g}: {sorted(v)}" for g, v in sp.items()) or "none",
                 "zero-stride poses for the stride axis (ALS *Pose_<dir>); other directions blend toward the idle pose"))
    stance_changes = {}
    if "crouch" in stances:
        cr = stances["crouch"]
        stance_changes = pick_stance_changes(man, tracks, prof["pelvis"], skel["bones"][0]["name"],
                                            pelvis_z(tracks.get(st["idle"]["path"]), prof["pelvis"]), pelvis_z(tracks.get(cr["idle"]["path"]), prof["pelvis"]))
        rows.append(("L3 crouch", f"idle {nm(cr['idle'])}; " + ", ".join(f"{d} {nm(c)}" for v in cr["cycles"].values() for d, c in sorted(v.items()))
                     + (f"; turns {sorted(cr['turns'])}" if cr["turns"] else "")
                     + (f"; stance change {', '.join(nm(v) for v in stance_changes.values())}" if stance_changes else ""),
                     "a second locomotion machine blended in by the stance (ALS Main Grounded States); the stance-change clips "
                     "are found by the pelvis going between the two idles' heights"))
    else:
        gaps.append("crouch: no crouch idle + loops")
    rot_modes = ["VelocityDirection"]
    # sprinting always faces the velocity (ALS UpdateGroundedRotation), so strafing needs every direction only below it
    strafe_gaits = [g for g in st["cycles"] if g != "sprint"] or list(st["cycles"])
    dirs_strafe = set.intersection(*[{d for d in st["cycles"][g] if d in DIRS} for g in strafe_gaits])
    hips = sorted({d for g in strafe_gaits for d in st["cycles"][g] if d in ("LB", "RB")})
    rows.append(("L3 hip orientation", ", ".join(hips) or "none",
                 "ALS's LB / RB: side cycles with the hips turned back, used while moving backward-sideways"
                 if hips else "no hips-back side cycles: back-diagonal moves blend the backward and side cycles directly"))
    if {"F", "B", "L", "R"} <= dirs_strafe:
        rot_modes.append("LookingDirection")
    else:
        gaps.append(f"looking-direction (strafe) mode: walk / run cycles cover only {sorted(dirs_strafe)}")
    rows.append(("L2 rotation modes", ", ".join(rot_modes), "LookingDirection needs F/B/L/R cycles in every gait below sprint"))
    # foot IK: ALS moves IK foot bones (helpers sitting on the feet) and solves two-bone IK to them
    ik = {}
    for c in legs:
        fk = c["end"]
        h = min(helpers, key=lambda b: math.dist(pos[b], pos[fk]), default=None)
        if h and math.dist(pos[h], pos[fk]) <= 1.0:
            ik[c["side"].lower()] = {"ik": h, "fk": fk, "thigh": c["start"], "ball": c["tip"]}
    if set(ik) >= {"l", "r"} and len(legs) == 2:
        rows.append(("L4 foot IK", f"lock + offsets + pelvis + two-bone IK to {ik['l']['ik']} / {ik['r']['ik']}",
                     "IK foot bones found on both feet (ALS ik_foot_l / _r)"))
    else:
        ik = {}
        gaps.append("foot IK / foot locking: no IK foot bones on two legs (ALS needs ik_foot_l / _r or virtual bones)")
    # ALS's diagonal scale works on the IK feet's common parent (ik_foot_root)
    parent_ = {b_["name"]: b_.get("parent") for b_ in skel["bones"]}
    ik_root = parent_.get(ik["l"]["ik"]) if ik else None
    if ik_root and (ik_root != parent_.get(ik["r"]["ik"]) or ik_root == skel["bones"][0]["name"]):
        ik_root = None
    fam = fams.get("stand")
    lean_poses = pick_lean_poses(man, fam)
    spine = next((c["bones"] for c in prof["chains"] if c["role"] == "spine"), [])
    # the look toward the camera is head-led (ALS's look sweeps): neck chain + the head bone
    head_bones = [b for c in prof["chains"] if c["role"] == "neck_head" for b in c["bones"]]
    if prof.get("head") and prof["head"] not in head_bones and any(b["name"] == prof["head"] for b in skel["bones"]):
        head_bones.append(prof["head"])
    if lean_poses:
        rows.append(("L4 lean", "additive blend space of " + ", ".join(sorted(v["path"].rsplit(".", 1)[-1] for v in lean_poses.values())),
                     "ALS's lean poses: the whole body banks into a turn and leans into a start"))
    else:
        rows.append(("L4 lean", f"procedural, over {len(spine)} spine bones", "no full-body lean poses in the pack (ALS: ALS_N_LeanPose_*)"))
    air = pick_air(man, fam)
    if air["fall"] or air["rise"]:
        rows.append(("L3 in air", f"rise {air['rise'] and air['rise']['path'].rsplit('.', 1)[-1]}, fall {air['fall'] and air['fall']['path'].rsplit('.', 1)[-1]}",
                     "blend space over the fall speed (ALS's jump / fall poses)"))
    else:
        gaps.append("in air: no jump / fall clips (the idle pose is held in the air)")
    if st["turns"]:
        rows.append(("L5 turn in place", ", ".join(f"{k}: {v['path'].rsplit('.', 1)[-1]} ({signed_turn(v):.0f} deg)" for k, v in st["turns"].items()),
                     "RotationAmount curve from the clip's root yaw; looking-direction mode only"))
    else:
        gaps.append("turn in place: no turn clips")
    # a roll that ends standing; ALS's is a landing roll (ALS_N_LandRoll_F), which the names file under landings
    # it must hand back to locomotion: end on its feet, or still rising (ALS's ends at 0.75 x the standing pelvis height
    # and blends out into the run); a roll that ends lying is a terminal action (method §3.8)
    def starts_upright(a):
        # a landing roll starts on its feet; a get-up roll (GASP: M_ragdoll_getup_roll_L) starts lying
        tr = tracks.get(a["path"])
        if not tr or prof["pelvis"] not in tr["tracks"]:
            return True
        ph = prof.get("pelvis_height") or tr["tracks"][prof["pelvis"]][0][2]
        return tr["tracks"][prof["pelvis"]][0][2] >= 0.6 * ph

    def rises_at_end(a):
        tr = tracks.get(a["path"])
        if not tr or prof["pelvis"] not in tr["tracks"]:
            return False
        z = [x[2] for x in tr["tracks"][prof["pelvis"]]]
        ph = prof.get("pelvis_height") or z[0]
        return z[-1] >= 0.6 * ph and z[-1] > min(z) + 0.3 * ph
    stops = pick_stops(man, "stand", fam, tracks, skel["bones"][0]["name"])
    transitions = pick_transitions(man, fam) if ik else {}
    if transitions:
        rows.append(("L5 dynamic transitions", ", ".join(f"{k}: {nm(v)}" for k, v in transitions.items()),
                     "ALS: standing feet locked; a foot left > 8 cm from the idle pose steps over with a one-foot transition"))
    else:
        gaps.append("dynamic transitions: no one-foot transition clips (standing feet stay unlocked)")
    if stops:
        rows.append(("L3 stop", ", ".join(f"{k}: {v['path'].rsplit('.', 1)[-1]}" for k, v in stops.items()),
                     "ALS (N) Stop: the clip of the foot that is down when the input ends"))
    else:
        gaps.append("stop: no in-place stop clip per foot (the cycle blends straight to idle; a pack's travelling stops "
                    "need distance matching, which ALS does not have)")
    land = pick_land(man, fam)
    if land:
        rows.append(("L4 landing", land["path"].rsplit(".", 1)[-1], "additive against the idle pose, weight from the fall speed (ALS Land)"))
    else:
        gaps.append("landing reaction: no full-pose land clip")
    roll = [a for a in man if usable(a) and (a["capability"] == "roll" or "roll" in a["path"].rsplit(".", 1)[-1].lower())
            and "montage" not in a["path"].lower() and a["role"] not in ("get_up", "ragdoll") and starts_upright(a)
            and (a["features"].get("ends_standing") is not False or rises_at_end(a))]
    if roll:
        rows.append(("L5 roll", roll[0]["path"].rsplit(".", 1)[-1], "on landing faster than 700 cm/s (ALS-Refactored)"))
    else:
        gaps.append("roll: no roll clip that ends standing")
    accel = pick_accel(man, fam)
    if accel:
        rows.append(("L4 acceleration detail", ", ".join(nm(v) for v in accel.values()),
                     "additive, once from the start of a run, by the direction of travel (ALS Locomotion Detail)"))
    else:
        gaps.append("acceleration detail: no additive accel clips per direction (the lean alone shows a start)")
    mantles = pick_mantles(man, tracks, skel["bones"][0]["name"], fwd)
    if mantles:
        rows.append(("L5 mantle", ", ".join(f"{k}: {nm(v['clip'])} (+{v['rise']:.0f} cm)" for k, v in mantles.items()),
                     "ledge traces as ALS's; the actor follows the clip's own root path onto the ledge"))
    else:
        gaps.append("mantle: no clip whose root climbs onto a ledge")
    mesh_yaw = -math.degrees(math.atan2(fwd[1], fwd[0]))
    get_ups = pick_get_ups(man, tracks, prof["pelvis"], prof.get("head"), mesh_yaw) if prof.get("head") else {}
    flail = min((a for a in man if "flail" in nm(a).lower() and not a["features"].get("additive")), key=lambda a: len(nm(a)), default=None)
    if get_ups:
        rows.append(("L5 ragdoll", ", ".join(f"get up {k}: {nm(v['clip'])}" for k, v in get_ups.items()) + (f"; flail {nm(flail)}" if flail else ""),
                     "the mesh simulates from the pelvis; the saved pose blends into the get-up for how the body lies"))
    else:
        gaps.append("ragdoll: no get-up clips for lying on the back and on the front (the ragdoll would have no way back)")
    if overlay:
        rows.append(("L4 overlay", overlay, "Layered Blend Per Bone per part, weights = Layering_* curves or 1 (legs, pelvis 0)"))
    root = skel["bones"][0]["name"]
    foot_height = round(sum(pos[ik[s]["ik"]][2] - zmin for s in ik) / max(1, len(ik)), 1) if ik else 13.5
    look_sweeps = pick_look_sweeps(man, fam)
    if look_sweeps:
        rows.append(("L4 aim offset", ", ".join(f"{k}: {nm(v)}" for k, v in sorted(look_sweeps.items())),
                     "ALS's AimOffsetBehaviors: blend space over the pitch, the yaw as the sweeps' time, added in mesh space"))
    rotates = pick_rotates(man, stances["stand"]["turns"], fam)
    rotates_crouch = pick_rotates(man, stances["crouch"]["turns"], fams.get("crouch"), "crouch") if "crouch" in stances else {}
    if rotates:
        rows.append(("L5 rotate in place", f"L: {nm(rotates['L'])}, R: {nm(rotates['R'])}", "Aiming mode: looping while the aim is past +-50 deg"))
    # off unless asked for (PLANT_STOP): as a whole-body pose without ALS's foot lock it made the GASP pack worse in PIE
    # (run: pelvis jumps 0 -> 5; strafe: foot teleports 1 -> 11). ALS layers it onto the legs only and locks the foot
    plants = pick_plants(stances["stand"], tracks, ik, skel["bones"][0]["name"]) if PLANT_STOP and not stops else {}
    if plants:
        rows.append(("L3 stop (no stop clips)", f"{nm(plants['clip'])} @ L {plants['times']['L']} s / R {plants['times']['R']} s",
                     "ALS (N) Stop States, Plant Left / Right Foot: the walk cycle's planted frame, then idle"))
    air_detail = pick_air_detail(man, tracks, ik, fwd, air, flail, fam)
    if air_detail:
        ad = air_detail
        rows.append(("L3 in air (ALS states)",
                     f"take-off, foot behind L: {nm(ad['starts']['L']['walk'])} / {nm(ad['starts']['L']['run'])}, R: {nm(ad['starts']['R']['walk'])} / "
                     f"{nm(ad['starts']['R']['run'])}; loop {nm(ad['loop'])}; fall {nm(ad['fall'])} -> {nm(ad['fall_fast'])}"
                     + (f"; flail {nm(ad['flail'])}" if ad["flail"] else "") + (f"; land {nm(ad['land_light'])} / {nm(ad['land_heavy'])}" if ad["land_light"] else "")
                     + (f"; land additive {nm(ad['land_add_light'])}" if ad["land_add_light"] else "") + ("; in-air lean poses" if ad["lean"] else ""),
                     "Jump (take-off by foot and speed -> loop -> flail) / Fall (by fall speed) / landing pose by land prediction / Land / Land Movement"))
    return {"stances": stances, "speeds": speeds, "dir_speed": dir_speed, "dirs": sorted(dirs_all), "air": air, "air_detail": air_detail, "look_sweeps": look_sweeps, "rotates": rotates, "rotates_crouch": rotates_crouch, "plants": plants,
            "roll": roll[0] if roll else None,
            "stops": stops, "land": land, "lean_poses": lean_poses, "transitions": transitions,
            "stance_changes": stance_changes, "accel": accel, "mantles": mantles, "get_ups": get_ups, "flail": flail,
            "pelvis_height": prof.get("pelvis_height") or 96.75, "head": prof.get("head"),
            "ik": ik, "spine": spine, "head_bones": head_bones, "root": root, "foot_height": foot_height, "feet": feet, "pelvis": prof["pelvis"],
            "rot_modes": rot_modes, "ik_root": ik_root,
            "sprint_impulse": pick_sprint_impulse(man, stances)}, rows, gaps


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("intake")
    ap.add_argument("skeleton")
    ap.add_argument("--folder", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--mesh", help="skeletal mesh for the character (default: the intake's first mesh of the skeleton)")
    ap.add_argument("--overlay", help="<AnimSequence path>@<time s>: an upper-body overlay pose, layered by part")
    ap.add_argument("--plant-stop", action="store_true", help="experimental: stop on the walk cycle's planted frame when the pack "
                    "has no stop clips (ALS's Plant Left / Right Foot, without its leg layering and foot lock)")
    ap.add_argument("--overlay-layout", help="overlay_layout.json from intake/overlay_layout.py (a reference AnimBP's overlay states): "
                    "each sheet's Relaxed / Ready / Aiming frames and aim sweeps")
    ap.add_argument("--overlays", choices=["auto"], help="auto: every overlay pose sheet of the pack as a state (key E cycles them)")
    ap.add_argument("--action-rules", help="action_rules.json from intake/action_rules.py (a reference's action montages): each "
                    "action's end and early blend-out, and per overlay state its montage variant and overlay override")
    ap.add_argument("--plan-only", action="store_true")
    ap.add_argument("--url", default="http://127.0.0.1:8001/mcp")
    a = ap.parse_args()
    if not a.folder.startswith("/Game/_AnimBuild/"):
        sys.exit("NOT DONE: builds go under /Game/_AnimBuild/ only")
    man, prof, skel, tracks = load(a.intake, a.skeleton)
    global PLANT_STOP
    PLANT_STOP = a.plant_stop
    p, rows, gaps = plan(man, prof, skel, tracks, a.overlay)
    print("| layer | choice | because |\n|---|---|---|")
    for r in rows:
        print(f"| {r[0]} | {r[1]} | {r[2]} |")
    print("gaps: " + ("; ".join(gaps) or "none"))
    if not p:
        print("ALS BUILD RESULT NOT DONE")
        return
    json.dump({"rows": rows, "gaps": gaps}, open(os.path.join(a.intake, f"als_plan_{a.name}.json"), "w", encoding="utf-8"), indent=1)
    if a.plan_only:
        return
    # curves for the clips the graph plays: computed here from the intake's tracks, written into copies in the editor
    st = p["stances"]
    clips = {}
    for stance, s in st.items():
        for g, by_dir in s["cycles"].items():
            for d, c in by_dir.items():
                clips[c["path"]] = {"role": "cycle"}
        clips[s["idle"]["path"]] = {"role": "idle", "stance": stance}
        for g, by_dir in s["stride_poses"].items():
            for d, c in by_dir.items():
                clips[c["path"]] = {"role": "pose"}  # blended into the moving cycles: never locks
        for k, t in s["turns"].items():
            clips[t["path"]] = {"role": "turn", "turn": signed_turn(t)}
    for k in ("rise", "fall"):
        if p["air"][k]:
            clips[p["air"][k]["path"]] = {"role": "air"}
    if p.get("sprint_impulse"):
        clips[p["sprint_impulse"]["path"]] = {"role": "cycle"}
    if p["roll"]:
        clips[p["roll"]["path"]] = {"role": "roll"}
    for side, c in p["stops"].items():
        clips[c["path"]] = {"role": "stop"}  # keeps its own curves (ALS's stops carry FootLock)
    if p["land"]:
        clips[p["land"]["path"]] = {"role": "land"}
    for d, c in p["lean_poses"].items():
        clips[c["path"]] = {"role": "lean"}
    for side, c in p["transitions"].items():
        clips[c["path"]] = {"role": "transition"}  # keeps the pack's own FootLock (ALS's release one foot)
    for c in p["stance_changes"].values():
        clips.setdefault(c["path"], {"role": "stance"})  # keeps its own curves
    for c in p["accel"].values():
        clips[c["path"]] = {"role": "accel"}
    for v in p["mantles"].values():
        clips[v["clip"]["path"]] = {"role": "mantle"}  # root-locked: the actor follows the root's path
    for v in p["get_ups"].values():
        clips[v["clip"]["path"]] = {"role": "getup"}
    if p["flail"]:
        clips[p["flail"]["path"]] = {"role": "flail"}
    for clip_ in (p.get("look_sweeps") or {}).values():
        clips.setdefault(clip_["path"], {"role": "lean"})  # additives kept as the pack has them
    for clip_ in list((p.get("rotates") or {}).values()) + list((p.get("rotates_crouch") or {}).values()):
        clips.setdefault(clip_["path"], {"role": "turn", "turn": signed_turn(clip_)})
    ad = p.get("air_detail") or {}
    if ad:
        for s_ in ad["starts"].values():
            for clip_ in s_.values():
                clips.setdefault(clip_["path"], {"role": "air"})
        # the landings play as full poses here: not the copy the simple landing reaction turns into an additive
        # (role "land": played as a pose it put the whole body on the floor just before every landing)
        for k in ("fall_fast", "land_light", "land_heavy"):
            if ad.get(k):
                clips[ad[k]["path"]] = {"role": "air"}
        for k in ("land_add_light", "land_add_heavy"):
            if ad.get(k):
                clips.setdefault(ad[k]["path"], {"role": "lean"})  # an additive kept as the pack has it
        for clip_ in ad["lean"].values():
            clips.setdefault(clip_["path"], {"role": "lean"})
    side_curve = {"l": "FootLock_L", "r": "FootLock_R"}
    for path, c in clips.items():
        tr = tracks.get(path)
        c["curves"] = {}
        # root lock only where the root moves: GASP's clips carry root motion (the capsule owns displacement); ALS's
        # roots stay at identity, and locking them anyway changed its run (leg spikes 43 -> 68, strafe teleports 0 -> 17)
        rr = tr and tr["tracks"].get(p["root"])
        c["root_lock"] = c["role"] == "mantle" or c["role"] not in ("roll", "getup") and bool(rr) and (max(math.dist(rr[0][:3], x[:3]) for x in rr) > 1.0
                                       or (len(rr[0]) >= 7 and max(abs(abs(sum(a * b for a, b in zip(rr[0][3:7], x[3:7]))) - 1.0) for x in rr) > 1e-4))
        # ALS's turn clips carry FootLock too: the planted foot stays locked while the other steps. Without it the lock
        # dropped from 1 to 0 in one frame as a turn started and the feet jumped 18-21 cm (7 teleports, ALS's own: 3)
        # a full-pose stop (GASP's) carries no FootLock: its planted feet lock like ALS's stops (whose additives carry it)
        # (the intake records the additive type as text, "...AAT_NONE..." for a full pose)
        full_stop = (c["role"] == "stop" and tr and "AAT_NONE" in str(tr.get("additive") or "AAT_NONE")
                     and not any(k.startswith("FootLock") for k in (tr.get("curves") or {})))
        # a turn clip that carries the pack's own FootLock keeps it (ALS's TurnIP_*): ours replaced ALS's and the feet
        # popped ~2 cm up / down in one frame at each release and plant (9-18 pops per route, ALS's own 0)
        authored = any(k.startswith("FootLock") for k in ((tr or {}).get("curves") or []))
        if p["ik"] and tr and (c["role"] in ("cycle", "idle", "pose") or (c["role"] == "turn" and not authored) or full_stop):
            con = contacts(tr, [p["ik"][s_]["fk"] for s_ in ("l", "r")], p["root"], pivot=c["role"] == "turn")
            for s_ in ("l", "r"):
                times, vals = con[p["ik"][s_]["fk"]]
                if c["role"] == "pose":
                    vals = [0.0] * len(vals)
                if c["role"] == "idle":
                    # ALS's Not Moving state sets FootLock 1 on its idle pose: standing feet stay where they are, and
                    # its dynamic transitions step a foot that ends up far from the pose. Without transition clips a
                    # locked foot would never be stepped back (the lock re-reads itself), so then the idle stays 0
                    # (standing only: the transitions are standing clips, a crouch idle's feet stay unlocked)
                    lock = bool(p["transitions"]) and c.get("stance", "stand") == "stand"
                    vals = [1.0 if lock else 0.0] * len(vals)
                    if lock:
                        c["curves"]["Enable_Transition"] = [times, [1.0] * len(times)]
                if c["role"] == "cycle":
                    # ALS's cycles carry no FootLock (only Feet_Position, W_Gait): moving feet are kept from sliding by
                    # the play rate and the stride, never locked. The contacts only place the sync markers. Locking
                    # them too made each foot lock and release every step (walk: 40 "plants" in 9 s, ALS's 25)
                    c.setdefault("markers", {})[side_curve[s_][-1]] = [times, vals]
                    # ALS AnimNotifyFootstep: one at each plant
                    # (where the foot comes down: entering its lowest tenth from above. The plant test above needs the
                    # foot nearly still, which a running foot never is: ALS's run cycles got no footsteps)
                    fz = [x[2] for x in tr["tracks"][p["ik"][s_]["fk"]]]
                    lo_, rng_ = min(fz), max(fz) - min(fz)
                    down = [z_ <= lo_ + 0.1 * rng_ for z_ in fz]
                    c.setdefault("steps", {})[p["ik"][s_]["fk"]] = [round(times[i], 3) for i in range(len(down))
                                                                   if down[i] and not down[i - 1]] if rng_ > 1.0 else []
                else:
                    c["curves"][side_curve[s_]] = [times, vals]
        if p["ik"]:
            if c["role"] in ("stop", "land", "lean", "transition", "stance", "accel", "flail"):
                continue  # an additive / a reaction: the pose under it decides foot IK
            on = 0.0 if c["role"] in ("air", "roll", "mantle", "getup") else 1.0
            n = len(tr["times"]) if tr else 2
            times = tr["times"] if tr else [0.0, 1.0]
            c["curves"]["Enable_FootIK_L"] = [times, [on] * n]
            c["curves"]["Enable_FootIK_R"] = [times, [on] * n]
    # a stop that travels: the capsule brakes so that it stops where the clip does (constant deceleration v0^2 / 2d)
    stop_braking = 0.0
    for c in p["stops"].values():
        tr = tracks.get(c["path"])
        rows = tr and tr["tracks"].get(p["root"])
        if not rows or len(rows) < 4:
            continue
        dt = tr["length"] / (len(rows) - 1)
        k = max(1, int(round(0.1 / dt)))
        v0 = math.hypot(rows[k][0] - rows[0][0], rows[k][1] - rows[0][1]) / (k * dt)
        end = next((i for i in range(len(rows) - 1, 0, -1)
                    if math.hypot(rows[i][0] - rows[i - 1][0], rows[i][1] - rows[i - 1][1]) / dt > 10.0), 0)
        d = math.hypot(rows[end][0] - rows[0][0], rows[end][1] - rows[0][1])
        if d > 20.0 and v0 > 50.0:
            stop_braking = max(stop_braking, round(v0 * v0 / (2.0 * d), 1))
    # ALS's movement curve (acceleration, braking, friction at mapped speed 0..3) is tuned at ALS's speeds (walk 165,
    # run 375, sprint 600). Its lean is the relative acceleration, and a turn's lateral acceleration is v x the turn
    # rate: at GASP's 500 cm/s the same curve gave 1.33x the lean input and the body banked twice as far (median 8-10
    # deg vs ALS's 3-5). In the pack's speeds the curve scales with them: lean, start and stop times stay ALS's.
    # Within 20 % (ALS's own pack: 0.9) the curve is kept as it is
    als_speed = {"walk": 165.0, "run": 375.0, "sprint": 600.0}
    ratio = {g: p["speeds"][g] / als_speed[g] for g in als_speed if p["speeds"].get(g)}
    movement_curve = None
    if ratio and any(abs(r - 1.0) > 0.2 for r in ratio.values()):
        base = [(2000.0, 2000.0, 8.0), (2000.0, 2000.0, 8.0), (800.0, 800.0, 6.0), (800.0, 800.0, 6.0)]
        k = [ratio.get("walk", ratio.get("run", 1.0)), ratio.get("walk", 1.0), ratio.get("run", 1.0), ratio.get("sprint", ratio.get("run", 1.0))]
        movement_curve = [{"x": round(b[0] * f, 1), "y": round(b[1] * f, 1), "z": b[2]} for b, f in zip(base, k)]
    char_props = {"walk_speed": p["speeds"].get("walk", 0.0), "run_speed": p["speeds"].get("run", 0.0),
                  "sprint_speed": p["speeds"].get("sprint", 0.0),
                  "direction_speed_walk": p["dir_speed"].get("walk", [1.0] * 4), "direction_speed_run": p["dir_speed"].get("run", [1.0] * 4),
                  "stop_braking_deceleration": stop_braking}
    if movement_curve:
        char_props["movement_curve"] = movement_curve
    am = lambda key: f"{a.folder}/AM_{a.name}_{key}.AM_{a.name}_{key}"
    char_props.update({"pelvis_bone": p["pelvis"], "body_scale": round(p["pelvis_height"] / 96.75, 3)})
    if "crouch" in st:
        cc = st["crouch"]["cycles"]
        g = "walk" if "walk" in cc else next(iter(cc))
        char_props["crouch_speed"] = round((cc[g].get("F") or next(iter(cc[g].values())))["features"]["speed"], 1)
    if p["roll"]:
        char_props["roll_montage"] = am("Roll")
    for key, v in p["mantles"].items():
        K = key.capitalize()
        char_props.update({f"mantle_{key}_montage": am(f"Mantle{K}"), f"mantle_{key}_z": v["z"], f"mantle_{key}_forward": v["forward"]})
    if p["get_ups"]:
        char_props.update({"head_bone": p["head"], "get_up_front_montage": am("GetUpFront"), "get_up_back_montage": am("GetUpBack"),
                           "get_up_front_head_yaw": p["get_ups"]["front"]["head_yaw"], "get_up_back_head_yaw": p["get_ups"]["back"]["head_yaw"]})
    json.dump(char_props, open(os.path.join(a.intake, f"als_character_{a.name}.json"), "w"), indent=1)
    print("character --props " + json.dumps(char_props))
    params = {"folder": a.folder, "name": a.name, "skeleton": a.skeleton.split(".")[0], "clips": clips,
              "plan": {"stances": {s: {"cycles": {g: {d: c["path"] for d, c in v.items()} for g, v in x["cycles"].items()},
                                       "idle": x["idle"]["path"], "turns": {k: t["path"] for k, t in x["turns"].items()},
                                       "stride_poses": {g: {d: c["path"] for d, c in v.items()} for g, v in x["stride_poses"].items()},
                                       "turn_angles": {k: signed_turn(t) for k, t in x["turns"].items()}}
                                   for s, x in st.items()},
                       "speeds": p["speeds"], "dir_speed": p["dir_speed"], "air": {k: v and v["path"] for k, v in p["air"].items()},
                       "roll": p["roll"] and p["roll"]["path"],
                       "stops": {k: v["path"] for k, v in p["stops"].items()},
                       "lean_poses": {k: v["path"] for k, v in p["lean_poses"].items()},
                       "transitions": {k: v["path"] for k, v in p["transitions"].items()},
                       "stance_changes": {k: v["path"] for k, v in p["stance_changes"].items()},
                       "accel": {k: v["path"] for k, v in p["accel"].items()},
                       "montages": dict(([("Roll", p["roll"]["path"])] if p["roll"] else [])
                                        + [(f"Mantle{k.capitalize()}", v["clip"]["path"]) for k, v in p["mantles"].items()]
                                        + [(f"GetUp{k.capitalize()}", v["clip"]["path"]) for k, v in p["get_ups"].items()]),
                       "flail": p["flail"] and p["flail"]["path"],
                       "plants": (lambda pl: pl and {"clip": pl["clip"]["path"], "times": pl["times"]})(p.get("plants") or {}),
                       "look_sweeps": {k: v["path"] for k, v in (p.get("look_sweeps") or {}).items()},
                       "rotates": {k: v["path"] for k, v in (p.get("rotates") or {}).items()},
                       "rotates_crouch": {k: v["path"] for k, v in (p.get("rotates_crouch") or {}).items()},
                       "air_detail": (lambda ad: ad and {
                           "starts": {s_: {g: c_["path"] for g, c_ in v.items()} for s_, v in ad["starts"].items()}, "length": ad["length"],
                           "paired": ad["paired"], "loop": ad["loop"]["path"], "fall": ad["fall"]["path"], "fall_fast": ad["fall_fast"]["path"],
                           "flail": ad["flail"] and ad["flail"]["path"],
                           "land_light": ad["land_light"] and ad["land_light"]["path"], "land_heavy": ad["land_heavy"] and ad["land_heavy"]["path"],
                           "land_length": ad["land_light"] and round(ad["land_light"]["features"]["length"], 3),
                           "land_add_light": ad["land_add_light"] and ad["land_add_light"]["path"],
                           "land_add_heavy": (ad["land_add_heavy"] or ad["land_add_light"]) and (ad["land_add_heavy"] or ad["land_add_light"])["path"],
                           "land_add_length": ad["land_add_light"] and round(ad["land_add_light"]["features"]["length"], 3),
                           "lean": {d: c_["path"] for d, c_ in ad["lean"].items()}})(p.get("air_detail") or {}),
                       # the idle pose's IK feet in component space (ALS VB foot_target_l / _r), and ALS's 8 cm threshold
                       # scaled from its mannequin's pelvis height (96.75 cm)
                       "idle_feet": {s_: (tracks.get(st["stand"]["idle"]["path"]) or {}).get("tracks", {}).get(p["ik"][s_]["fk"], [[0, 0, 0]])[0][:3]
                                     for s_ in ("l", "r")} if p["ik"] else {},
                       "transition_threshold": round(8.0 * (prof.get("pelvis_height") or 96.75) / 96.75, 2),
                       "land": p["land"] and {"path": p["land"]["path"], "length": p["land"]["features"]["length"],
                                              "start": land_start(tracks, p["land"], p["root"])}, "ik": p["ik"], "spine": p["spine"], "head_bones": p["head_bones"], "root": p["root"],
                       "pelvis": p["pelvis"], "foot_height": p["foot_height"],
                       "sprint_impulse": p.get("sprint_impulse") and p["sprint_impulse"]["path"], "ik_root": p.get("ik_root"),
                       "crouch_speed": None}}
    if "crouch" in st:
        cc = st["crouch"]["cycles"]
        g = "walk" if "walk" in cc else next(iter(cc))
        params["plan"]["crouch_speed"] = round((cc[g].get("F") or next(iter(cc[g].values())))["features"]["speed"], 1)
    if a.overlay or a.overlays:
        anim, _, t = (a.overlay or "").partition("@")
        # the parts ALS layers separately, each from its first bone: spine, head, each arm (legs and pelvis stay the
        # locomotion's). A later part overrides the spine's weight on its own bones
        arms = {c["side"].upper(): c["start"] for c in prof["chains"] if c["role"] == "arm"}
        parts = [["LayerSpine", p["spine"][0] if p["spine"] else None], ["LayerHead", p["head_bones"][0] if p["head_bones"] else None],
                 ["LayerArmL", arms.get("L")], ["LayerArmR", arms.get("R")]]
        legs = [c["start"] for c in prof["chains"] if c["role"] == "leg"]
        t = float(t or 0.0)
        states = pick_overlay_sheets(man) if a.overlays else [{"name": nm({"path": anim}), "anim": anim, "times": [t, t + 0.04, t + 0.08]}]
        states = apply_layout(states, man, json.load(open(a.overlay_layout)) if a.overlay_layout else None)
        sec = pick_secondary_motion(man)
        if not states:
            raise SystemExit("NOT DONE: the pack has no overlay pose sheets (full poses with Layering_* curves)")
        kids = {}
        for b_ in skel["bones"]:
            kids.setdefault(b_.get("parent"), []).append(b_["name"])
        names = {b_["name"] for b_ in skel["bones"]}
        # the hand: the arm chain's bone the fingers hang from (three or more children)
        hands = {s_: next((b_ for b_ in next(c["bones"] for c in prof["chains"] if c["role"] == "arm" and c["side"].upper() == s_)
                           if len(kids.get(b_, [])) >= 3), None)
                 for s_ in ("L", "R") if arms.get(s_)}
        fingers = {s_: [k for k in kids.get(h, []) if "ik" not in k.lower()] for s_, h in hands.items() if h}
        # hand IK the stock way (ALS uses virtual bones): ik_hand_gun follows the right hand, ik_hand_l keeps the overlay
        # pose's offset from it, the left hand is put there
        hand_ik = None
        if {"ik_hand_root", "ik_hand_gun", "ik_hand_l"} <= names and hands.get("L") and hands.get("R"):
            parent = {b_["name"]: b_.get("parent") for b_ in skel["bones"]}
            hand_ik = {"root": "ik_hand_root", "gun": "ik_hand_gun", "target": "ik_hand_l", "hand": hands["L"], "other": hands["R"],
                       "elbow": parent.get(hands["L"])}
            if "ik_hand_r" in names:
                # ALS's right hand (Barrel, Bow: Enable_HandIK_R) goes to "VB LHS_ik_hand_r", ik_hand_r as seen from the
                # left hand. A pose sheet frame is a still pose, so that offset is a constant per frame: the editor
                # script measures it in each frame and the right hand's IK aims at the left hand plus it
                chain_ = lambda b_: ([b_] + chain_(parent[b_])) if parent.get(b_) else [b_]
                hand_ik.update({"target_r": "ik_hand_r", "elbow_r": parent.get(hands["R"]),
                                # (+ both hands and ik_hand_gun: where ALS's held objects sit, "VB LHS / RHS_ik_hand_gun")
                                "chains": {b_: chain_(b_) for b_ in (hands["L"], hands["R"], "ik_hand_l", "ik_hand_r", "ik_hand_gun")}})
        params["plan"]["overlay"] = {"states": states, "secondary": sec and sec["path"], "spine_start": p["spine"][0] if p["spine"] else None,
                                     "parts": [x for x in parts if x[1]], "pelvis": prof["pelvis"], "legs": legs,
                                     "fingers": fingers, "hand_ik": hand_ik}
        print("overlay states:", ", ".join(s_["name"] for s_ in states), "| hand IK:", bool(hand_ik))
    if a.action_rules:
        ov_states = (params["plan"].get("overlay") or {}).get("states") or []
        rules_, variants_, extra_ = action_rules(json.load(open(a.action_rules)), man, p, ov_states, a)
        for vkey, path in extra_.items():
            clips[path] = {"role": "mantle" if vkey.startswith("Mantle") else ("roll" if vkey.startswith("Roll") else "getup")}
            params["plan"]["montages"][vkey] = path
        char_props["action_rules"] = rules_
        char_props["action_variants"] = variants_
        # ALS AttachToHand per overlay state (the reference's props, by its EALSOverlayState entries)
        held_rules = json.load(open(a.action_rules)).get("held") or {}
        held_ = {}
        for st_ in ov_states:
            ov = overlay_enum(st_.get("reference_name") or st_["name"])
            row = next((v for o, v in held_rules.items() if o.lower() == ov), None)
            if row:
                held_[st_.get("reference_name") or st_["name"]] = row
        if held_:
            char_props["held_objects"] = held_
            hik_ = (params["plan"].get("overlay") or {}).get("hand_ik") or {}
            if hik_:
                char_props["held_hand_bone_l"], char_props["held_hand_bone_r"] = hik_["hand"], hik_["other"]
        json.dump(char_props, open(os.path.join(a.intake, f"als_character_{a.name}.json"), "w"), indent=1)
        print("action rules:", json.dumps(rules_), "| variants:", len(variants_), "| extra montages:", sorted(extra_))
    ed = Editor(a.url)
    res = ed.run(f"PARAMS = {json.dumps(params)}\n" + open(os.path.join(HERE, "als_editor.py"), encoding="utf-8").read(), may_write=(a.folder,))
    print(json.dumps(res, indent=1))
    ok = res and res.get("abp") and not res.get("errors")
    print("ALS BUILD RESULT", "DONE" if ok and not gaps else ("PARTLY DONE" if ok else "NOT DONE"))


if __name__ == "__main__":
    main()
