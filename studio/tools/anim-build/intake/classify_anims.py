"""L1 asset roles: label every animation of a pack from its MOTION (root / pelvis / feet / hands tracks)
and its NAME, on any rig profiled by profile_rig.py. Where the two disagree the clip is flagged, never
silently relabelled.

python classify_anims.py <profiles.json> <anims_dir_or_json> <out_manifest.json>
"""
import glob, json, math, os, re, sys
from collections import Counter, defaultdict

G = 980.0  # cm/s^2
FLOOR_FRAC = 0.3  # pelvis below this share of its standing height is "on the floor" (GASP: slides 0.06-0.22, crouches >= 0.36)

# name keyword -> (capability, role); first match wins, order matters (more specific first)
NAME_RULES = [
    # actions before locomotion words: "Jump_F_Start" is a take-off, "Jump_Land_Roll" a landing
    (r"mantle|vault|climb|hurdle|traverse|traversal|ledge", ("traversal", "traversal")),
    (r"jump.*land|land", ("jump", "land")),
    # walking / running off a ledge ("Jump_F_Off_Walk"): strides, then the drop. Not a take-off: in the jump database
    # the in-air search reselected it after the apex and the legs walked in the air (2026-11-07)
    (r"jump.*(^|_)off(_|$)|walk.?off|step.?off|run.?off", ("jump", "fall_start")),
    (r"jump.*start|jump.?up|takeoff|take.?off", ("jump", "jump_start")),
    (r"apex|jump.?loop|fall.?loop|falling|_fall\b|inair|in_air", ("jump", "fall_loop")),
    (r"jump", ("jump", "jump")),
    # ALS: TurnIP_L90 (CamelCase split gives turn_ip_l90) and generic Turn_L90 / Turn_R90
    (r"turn.?in.?place|tip_|_tip\b|turninplace|turn_?ip(_|$)|(stand|crouch|idle)_turn|turn_?[lr](45|90|135|180)\b", ("locomotion", "turn_in_place")),
    (r"overlay", ("overlay", "overlay_pose")),
    (r"pivot", ("locomotion", "pivot")),
    (r"\bstart|_start|starts", ("locomotion", "start")),
    (r"\bstop|_stop|stops", ("locomotion", "stop")),
    (r"roll|tumble|flip", ("roll", "roll")),
    (r"slide|sliding|slip", ("slide", "slide")),
    (r"dodge|evade|dash|sidestep", ("combat", "dodge")),
    (r"block|parry|guard", ("combat", "block")),
    (r"hit.?react|_hit\b|hurt|damage|stagger|knockback|knock.?down", ("combat", "hit_react")),
    (r"death|die\b|dying|dead", ("combat", "death")),
    (r"attack|atk|combo|slash|swing|punch|kick|stab|strike|shoot|fire|bite|claw|thrust|takedown|tackle|shove|grab", ("combat", "attack")),
    (r"getup|get_up|stand.?up", ("other", "get_up")),
    (r"ragdoll", ("other", "ragdoll")),
    (r"idle|breath|stand\b", ("locomotion", "idle")),
    (r"(^|_)(box|hourglass|diamond|quad|prism|spin|arc|circle|figure8|zigzag|path|dance|shuffle|turn|reface|transition)(_|$)",
     ("locomotion", "path")),
    (r"loop|cycle|(^|_)cyc(_|$)", ("locomotion", "loop")),
    (r"lean|(^|_)ao(_|$)|aim|additive|_add\b|pose|offset", ("other", "additive_or_pose")),
]
GAIT_WORDS = {"walk": "walk", "jog": "run", "run": "run", "sprint": "sprint", "trot": "trot",
              "canter": "canter", "gallop": "gallop", "crawl": "crawl"}
# ALS names its crouch sets CLF / CRF ("crouch, left / right foot forward") and its standing set N
STANCE_WORDS = {"crouch": "crouch", "clf": "crouch", "crf": "crouch", "prone": "prone", "swim": "swim", "fly": "fly"}


def sub(a, b):
    return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def hlen(a):
    return math.hypot(a[0], a[1])


def qrot(q, v):
    x, y, z, w = q
    u = [x, y, z]
    uv = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
    uuv = [u[1] * uv[2] - u[2] * uv[1], u[2] * uv[0] - u[0] * uv[2], u[0] * uv[1] - u[1] * uv[0]]
    return [v[i] + 2 * (w * uv[i] + uuv[i]) for i in range(3)]


def heading(vec, forward, right):
    return math.degrees(math.atan2(dot(vec, right), dot(vec, forward)))


def dir8(deg):
    names = ["F", "FR", "R", "BR", "B", "BL", "L", "FL"]
    return names[int(((deg + 22.5) % 360) // 45)]


DIR_TOKENS = {
    "fwd": "F", "forward": "F", "f": "F",
    "bwd": "B", "back": "B", "backward": "B", "b": "B",
    "left": "L", "l": "L",
    "right": "R", "r": "R",
    "fl": "FL", "lf": "FL",
    "fr": "FR", "rf": "FR",
    "bl": "BL", "lb": "BL",
    "br": "BR", "rb": "BR",
}
DIR_DEG = {"F": 0.0, "FR": 45.0, "R": 90.0, "BR": 135.0, "B": 180.0, "BL": -135.0, "L": -90.0, "FL": -45.0}


def by_name(path):
    base = path.rsplit(".", 1)[-1]
    n = re.sub(r"([a-z])([A-Z])", r"\1_\2", base).lower()
    cap = role = None
    for rx, (c, r) in NAME_RULES:
        if re.search(rx, n):
            cap, role = c, r
            break
    toks = set(re.split(r"[_\s\-.]+", n))
    gait = next((GAIT_WORDS[t] for t in toks if t in GAIT_WORDS), None)
    stance = next((STANCE_WORDS[t] for t in toks if t in STANCE_WORDS), None)
    # Strip turn/bank angle suffixes (_l_20, _r_090, _l_180, etc.) so turn-side tokens do not mask travel direction
    n_dir = re.sub(r"_(?:l|r)_(?:0?20|0?45|0?90|135|180|270|360)(?=_|$)", "", n)
    toks_ord = [t for t in re.split(r"[_\s\-.]+", n_dir) if t]
    dirs = [DIR_TOKENS[t] for t in toks_ord if t in DIR_TOKENS]
    d = dirs[0] if dirs else None
    ang = re.search(r"(?<!\d)0?(45|90|135|180|270|360)(?!\d)", n)
    return {"capability": cap, "role": role, "gait": gait, "stance": stance, "direction": d,
            "angle": int(ang.group(1)) if ang else None, "is_reface": "reface" in toks}


def features(anim, prof):
    tr, times = anim["tracks"], anim["times"]
    n, T = len(times), max(anim["length"], 1e-3)
    H = prof["height"]
    fwd, right = prof["forward"], prof["right"]
    root = [p[:3] for p in tr.get(prof["root"], [])] or [[0, 0, 0]] * n
    rq = [p[3:] for p in tr.get(prof["root"], [])] or [[0, 0, 0, 1]] * n
    pel = [p[:3] for p in tr.get(prof["pelvis"], [])]
    feet = {f: [p[:3] for p in tr[f]] for fs in prof["foot_sets"] for f in fs["tips"] if f in tr}
    hands = {c["tip"]: [p[:3] for p in tr[c["tip"]]] for c in prof["chains"] if c["role"] == "arm" and c["tip"] in tr}
    head = [p[:3] for p in tr.get(prof["head"] or "", [])]
    leg_len = prof.get("pelvis_height") or 0.5 * H

    disp = sub(root[-1], root[0])
    f0 = qrot(rq[0], fwd)
    r0 = qrot(rq[0], right)
    yaw0 = math.degrees(math.atan2(dot(f0, right), dot(f0, fwd)))
    f1 = qrot(rq[-1], fwd)
    yaw1 = math.degrees(math.atan2(dot(f1, right), dot(f1, fwd)))
    turn = (yaw1 - yaw0 + 540) % 360 - 180
    # cumulative yaw (turns past 180 degrees)
    cum = 0.0
    prev = yaw0
    for q in rq[1:]:
        fq = qrot(q, fwd)
        y = math.degrees(math.atan2(dot(fq, right), dot(fq, fwd)))
        cum += (y - prev + 540) % 360 - 180
        prev = y

    dt = T / max(1, n - 1)
    sp = [hlen(sub(root[i + 1], root[i])) / dt for i in range(n - 1)] or [0.0]
    travelled = sum(sp) * dt
    v_avg = travelled / T  # along the path: a pivot or a circle that returns home still travelled
    # ends of the clip: a quarter second, not a third (GASP starts run 2-4 s from a standstill)
    k = max(1, min(len(sp) // 3, int(round(0.25 / dt))))
    v_first, v_last = sum(sp[:k]) / k, sum(sp[-k:]) / k
    v_min, v_max = min(sp), max(sp)
    # direction of travel (not facing): a pivot reverses it with the body still facing forward
    vel = [sub(root[i + 1], root[i]) for i in range(n - 1)]
    moving = [i for i in range(n - 1) if sp[i] > 0.1 * H]
    hd = [math.degrees(math.atan2(vel[i][1], vel[i][0])) for i in moving]
    heading_change = sum(abs((hd[i + 1] - hd[i] + 540) % 360 - 180) for i in range(len(hd) - 1))
    reversal = abs((hd[-1] - hd[0] + 540) % 360 - 180) if len(hd) > 1 else 0.0

    pel_moves = hlen(sub(pel[-1], pel[0])) if pel else 0.0  # net: idle sway adds up over a long path
    in_place = travelled < 0.05 * H and pel_moves < 0.05 * H

    # foot contacts. Root-motion clips: a planted foot barely moves in the world. In-place clips: a planted
    # foot sits at the bottom of its own height range and slides back relative to the root (that speed is
    # the body speed the clip implies)
    planted_any = [False] * n
    steps, slide_speeds, slide_vecs = 0, [], []
    for f, p in feet.items():
        zs = [x[2] for x in p]
        zlo, zrng = min(zs), max(zs) - min(zs)
        c = []
        for i in range(n):
            j = min(i, n - 2)
            if in_place:
                near_floor = (zs[i] - root[i][2]) <= max(3.0, 0.10 * H)
                c.append(near_floor and (zs[i] - zlo <= 0.3 * zrng + 1.0))
            else:
                c.append(math.dist(p[j + 1], p[j]) / dt <= max(20.0, 0.25 * v_avg))
            planted_any[i] = planted_any[i] or c[i]
        steps += sum(1 for i in range(1, n) if c[i] and not c[i - 1]) + (1 if c[0] else 0)
        for i in range(n - 1):
            if c[i] and c[i + 1]:
                rel0, rel1 = sub(p[i], root[i]), sub(p[i + 1], root[i + 1])
                slide_speeds.append(hlen(sub(rel1, rel0)) / dt)
                slide_vecs.append(sub(rel0, rel1))  # the body moves opposite to the planted foot's slide
    v_inplace = sorted(slide_speeds)[len(slide_speeds) // 2] if slide_speeds else 0.0
    v_body = v_inplace if in_place else v_avg
    # in place, the travel direction is the planted feet's slide reversed (0 = forward, 90 = right). ALS's LF / RF
    # cycles move sideways with the hips turned: the name reads as a diagonal, the feet say left / right
    slide_dir = None
    if in_place and slide_vecs:
        sx, sy = sum(v[0] for v in slide_vecs), sum(v[1] for v in slide_vecs)
        if math.hypot(sx, sy) > 0.3 * sum(hlen(v) for v in slide_vecs):
            slide_dir = heading([sx, sy, 0], [f0[0], f0[1], 0], [r0[0], r0[1], 0])

    # flight: no foot planted while the pelvis falls ballistically (vertical acceleration near -g)
    air_time, run_air, air_at_start, air_at_end = 0.0, 0, False, False
    if pel and feet and n >= 3:
        pz = [x[2] for x in pel]
        acc = [0.0] + [(pz[i + 1] - 2 * pz[i] + pz[i - 1]) / (dt * dt) for i in range(1, n - 1)] + [0.0]
        sm = [sum(acc[max(0, i - 1):i + 2]) / len(acc[max(0, i - 1):i + 2]) for i in range(n)]
        pel_vz = ([(pz[1] - pz[0]) / dt]
                  + [(pz[i + 1] - pz[i - 1]) / (2.0 * dt) for i in range(1, n - 1)]
                  + [(pz[-1] - pz[-2]) / dt])
        falling_clip = disp[2] < -0.5 * H
        flying = [not planted_any[i] and (sm[i] < -0.4 * G or (falling_clip and pel_vz[i] < -0.8 * H)) for i in range(n)]
        for i in range(n):
            run_air = run_air + 1 if flying[i] else 0
            air_time = max(air_time, run_air * dt)
        edge = max(1, int(round(0.15 / dt)))
        air_at_start, air_at_end = any(flying[:edge + 1]), any(flying[-edge - 1:])
    # take-off: the last sample before the root leaves its starting height (GASP's jumps carry the height on the
    # root), else before the first frame of flight. A jump start begins with the last stride and the crouch (GASP
    # walk: 0.57 s); entered at its first frame once the character is already airborne, the legs walked in the air
    # (2026-11-08)
    up = next((i for i in range(n) if root[i][2] - root[0][2] > 0.02 * H), None)
    if up is None and pel and feet and n >= 3:
        up = next((i for i in range(n) if flying[i]), None)
    takeoff = None if up is None else times[max(0, up - 1)]
    # touch-down, the landing's mirror: the first sample at the root's final height (GASP's landings start in the fall,
    # M_Neutral_Jump_F_Land_Stand_Light_Lfoot 0.54 s of it from 4.7 m). The search runs when the capsule lands: entered
    # in the fall part the legs hung in the air on the ground, one foot 19 cm up for 0.17 s (hand test 2026-11-09)
    down = next((i for i in range(n) if root[i][2] - root[-1][2] <= 0.02 * H), None) if root[0][2] - root[-1][2] > 0.02 * H else None
    if down is None and air_at_start and feet and n >= 3:
        down = next((i for i in range(n) if not flying[i]), None)
    touchdown = None if not down else times[down]

    # a hand held still in the world while the body travels: vaulting, mantling, climbing
    hand_plant, slow_h = 0.0, 0.1 * H
    for p in hands.values():
        run = 0
        for i in range(n - 1):
            still = math.dist(p[i + 1], p[i]) / dt < 30.0 and sp[i] > slow_h
            run = run + 1 if still else 0
            hand_plant = max(hand_plant, run * dt)

    # pelvis height above the lowest foot, not above the clip origin: a drop off a ledge moves both
    low_feet = [min(p[i][2] for p in feet.values()) for i in range(n)] if feet else [0.0] * n
    pel_z = [pel[i][2] - low_feet[i] for i in range(n)] if pel else [0.0]
    pel_ref = prof.get("pelvis_height") or (pel_z[0] or 1)
    pel_low = min(pel_z) / pel_ref if pel_ref else 1
    pel_low_share = sum(1 for z in pel_z if z < 0.65 * pel_ref) / len(pel_z)
    pel_floor_share = sum(1 for z in pel_z if z < FLOOR_FRAC * pel_ref) / len(pel_z)
    edge_n = max(1, len(pel_z) // 6)
    pel_rise = (len(pel_z) > 2 and max(pel_z[:edge_n]) < FLOOR_FRAC * pel_ref and min(pel_z[-edge_n:]) > 0.8 * pel_ref)
    head_below_pelvis = bool(head and pel and any(head[i][2] < pel[i][2] for i in range(min(len(head), len(pel)))))
    hand_peak = 0.0
    for p in hands.values():
        for i in range(n - 1):
            hand_peak = max(hand_peak, math.dist(sub(p[i + 1], root[i + 1]), sub(p[i], root[i])) / dt)

    # head/jaw peak velocity (relative to root) for arm-less creatures (dog bark/bite, fish bite)
    head_peak = 0.0
    if head:
        for i in range(n - 1):
            head_peak = max(head_peak, math.dist(sub(head[i + 1], root[i + 1]), sub(head[i], root[i])) / dt)

    # 3D speed / vertical velocity (critical for aquatic_limbless / swimming rigs)
    sp3d = [math.dist(root[i + 1], root[i]) / dt for i in range(n - 1)] or [0.0]
    v_avg_3d = sum(sp3d) * dt / T
    vz_avg = disp[2] / T
    vz_abs_max = max((abs(root[i + 1][2] - root[i][2]) / dt for i in range(n - 1)), default=0.0)
    # spine / tail lateral wave amplitude for aquatic propulsion
    wave_bones = (prof.get("semantic_slots") or {}).get("@propulsion.wave[*]") or []
    wave_amp = 0.0
    for wb in wave_bones:
        wtr = tr.get(wb)
        if wtr:
            lats = [dot(sub(p[:3], root[min(i, n - 1)]), right) for i, p in enumerate(wtr)]
            wave_amp = max(wave_amp, max(lats) - min(lats))

    cyc = None
    if feet:
        err = [math.dist(sub(p[0], root[0]), sub(p[-1], root[-1])) for p in feet.values()]
        cyc = max(err) / H
    move_dir = heading([disp[0], disp[1], 0], [f0[0], f0[1], 0], [r0[0], r0[1], 0]) if hlen(disp) > 0.05 * H else None
    froude = v_body ** 2 / (G * leg_len) if leg_len else 0
    net_travel = max(hlen(disp), pel_moves)
    # does the clip end on its feet? A montage hands back to locomotion only from a standing pose; GASP's
    # ragdoll_tackle_* end lying (pelvis 9 / -44 cm above the feet) and blending them out spun the pelvis ~175 degrees
    ends_standing = None
    if pel and feet:
        xs = [p[-1][0] for p in feet.values()]
        ys = [p[-1][1] for p in feet.values()]
        margin = 0.25 * pel_ref
        if len(prof.get("foot_sets", [])) > 1:
            in_support = (min(xs) - margin <= pel[-1][0] <= max(xs) + margin) and (min(ys) - margin <= pel[-1][1] <= max(ys) + margin)
            ends_standing = bool(pel_z[-1] >= 0.7 * pel_ref and in_support)
        else:
            mid = [sum(xs) / len(xs), sum(ys) / len(ys)]
            ends_standing = bool(pel_z[-1] >= 0.8 * pel_ref and math.hypot(pel[-1][0] - mid[0], pel[-1][1] - mid[1]) <= margin)
    return {"length": round(T, 3), "root_motion": anim["root_motion"], "in_place": in_place, "net_travel": round(net_travel, 1),
            "ends_standing": ends_standing, "slide_dir": None if slide_dir is None else round(slide_dir, 1),
            "speed": round(v_body, 1), "speed_start": round(v_first, 1), "speed_end": round(v_last, 1),
            "dz": round(disp[2], 1), "move_dir": None if move_dir is None else round(move_dir, 1),
            "turn": round(cum if abs(cum) > abs(turn) + 30 else turn, 1), "cyclic_err": None if cyc is None else round(cyc, 3),
            "speed_min": round(v_min, 1), "speed_max": round(v_max, 1), "heading_change": round(heading_change, 1),
            "reversal": round(reversal, 1), "air_at_start": air_at_start, "air_at_end": air_at_end,
            "hand_plant": round(hand_plant, 3), "additive": bool(anim.get("additive")) and "NONE" not in str(anim.get("additive")).upper(),
            "air_time": round(air_time, 3), "takeoff": None if takeoff is None else round(takeoff, 3),
            "touchdown": None if touchdown is None else round(touchdown, 3), "steps": steps, "froude": round(froude, 3),
            "pelvis_min": round(pel_low, 2), "pelvis_low_share": round(pel_low_share, 2),
            "pelvis_floor_share": round(pel_floor_share, 2), "pelvis_rise": pel_rise,
            "head_below_pelvis": head_below_pelvis, "hand_peak": round(hand_peak, 1),
            "head_peak": round(head_peak, 1), "speed_3d": round(v_avg_3d, 1),
            "vz_avg": round(vz_avg, 1), "vz_abs_max": round(vz_abs_max, 1),
            "wave_amp": round(wave_amp, 2)}


def by_motion(ft, prof):
    """A label from motion alone. None when motion is not conclusive."""
    v, H = ft["speed"], prof["height"]
    slow = 0.08 * H  # cm/s under which the body is standing (~15 cm/s for a 180 cm biped)
    v0, v1, vmin, vmax = ft["speed_start"], ft["speed_end"], ft["speed_min"], ft["speed_max"]
    if ft["additive"]:
        return "other", "additive_or_pose"  # asset data, not a name: additive clips are not motion

    # Aquatic limbless / 3D swimming morphology branch
    if prof.get("morphology") == "aquatic_limbless" or prof.get("locomotion_domain") == "aquatic_3d":
        v3 = ft.get("speed_3d", v)
        vz_max = ft.get("vz_abs_max", 0.0)
        head_pk = ft.get("head_peak", 0.0)
        if abs(ft.get("turn", 0.0)) > 60 and vmax < 3 * slow:
            return "locomotion", "turn_in_place"
        if vz_max > 0.35 * H and abs(ft.get("dz", 0.0)) > 0.15 * H:
            return "swim_vertical", "ascend_descend"
        if v3 < slow and v < slow and vmax < slow:
            if head_pk > 1.2 * H:
                return "combat", "attack"
            return "locomotion", "idle"
        if v0 < 0.35 * v1 and v1 > slow:
            return "locomotion", "start"
        if v1 < 0.35 * v0 and v0 > slow:
            return "locomotion", "stop"
        if ft.get("wave_amp", 0.0) > 0.05 * H or (v3 >= slow and abs(v0 - v1) < 0.3 * max(v3, 1.0)):
            return "locomotion", "loop"
        return "locomotion", "path"

    if ft["head_below_pelvis"] and ft["pelvis_min"] < 0.6 and ft["length"] < 3:
        return "roll", "roll"
    if ((ft["hand_plant"] > 0.25 and ft["dz"] >= -0.2 * H)
            or (ft["hand_plant"] > 0.1 and ft["dz"] >= -0.2 * H and (ft["air_time"] > 0.15 or ft["dz"] > 0.2 * H))
            or (ft["dz"] > 0.4 * H and (ft["hand_plant"] > 0.05 or ft["hand_peak"] > 2.0 * H or (not prof.get("arms") and prof.get("morphology") == "quadruped")))):
        return "traversal", "traversal"
    if (ft["pelvis_floor_share"] > 0.5 or (ft["pelvis_min"] < FLOOR_FRAC and max(v, v0) > 2 * slow and ft["air_time"] <= 0.22)) and max(v, v0) > 2 * slow and not ft["in_place"] and abs(ft["dz"]) < 0.5 * H:
        return "slide", "slide"   # pelvis near the floor while travelling or exiting slide (a crouch walk keeps it ~0.6)
    if ft["pelvis_rise"]:
        return "other", "get_up"
    if ft["reversal"] > 120 and v0 > slow and v1 > slow and vmin < 0.35 * vmax and abs(ft["dz"]) < 0.2 * H and ft["air_time"] < 0.35:
        return "locomotion", "pivot"
    if ft["air_time"] > 0.2:
        if ft["hand_plant"] > 0.05 and ft["dz"] >= -0.2 * H:
            return "traversal", "traversal"
        if ft["air_at_start"] and not ft["air_at_end"]:
            return "jump", "land"
        if ft["air_at_end"] and not ft["air_at_start"]:
            return "jump", "jump_start"
        if (ft["air_at_start"] and ft["air_at_end"]) or ft.get("vz_avg", 0.0) < -0.25 * H or ft.get("dz", 0.0) < -0.5 * H:
            return "jump", "fall_loop"
        return "jump", "jump"
    if ft.get("dz", 0.0) < -0.5 * H and ft.get("vz_avg", 0.0) < -0.4 * H and ft["hand_plant"] <= 0.05:
        return "jump", "fall_loop"
    if abs(ft["turn"]) > 60 and vmax < 3 * slow:
        return "locomotion", "turn_in_place"
    if v < slow and (ft["in_place"] or vmax < slow or (v0 < slow and v1 < slow)):
        if ft["hand_peak"] > 2.5 * H:
            return "combat", "attack"
        if not prof.get("arms") and ft.get("head_peak", 0.0) > 1.2 * H:
            return "combat", "attack"
        return "locomotion", "idle"
    if ft["reversal"] > 120 and v0 > slow and v1 > slow and vmin < 0.35 * vmax:
        return "locomotion", "pivot"
    if v0 < 0.35 * v1 and v1 > slow:
        return "locomotion", "start"
    if v1 < 0.35 * v0 and v0 > slow:
        return "locomotion", "stop"
    if (ft["cyclic_err"] is not None and ft["cyclic_err"] < 0.06 and abs(v0 - v1) < 0.25 * max(v, 1)
            and ft["heading_change"] < 30):
        return "locomotion", "loop"
    if ft["heading_change"] > 45 or abs(ft["turn"]) > 45:
        return "locomotion", "path"
    return None, None


def gait_of(ft, prof=None):
    fr = ft["froude"]
    spd = ft.get("speed_3d", ft["speed"]) if (prof and prof.get("morphology") == "aquatic_limbless") else ft["speed"]
    if spd < 1:
        return None
    if prof and prof.get("morphology") == "quadruped":
        return "walk" if fr < 0.35 else ("trot" if fr < 1.2 else "gallop")
    if prof and prof.get("morphology") == "aquatic_limbless":
        h = max(float(prof.get("height") or 100.0), 1.0)
        rel = spd / h
        return "walk" if rel < 1.8 else "run"
    return "walk" if fr < 0.5 else ("run" if fr < 2.5 else "sprint")


def classify(anim, prof):
    nm = by_name(anim["path"])
    ft = features(anim, prof)
    mc, mr = by_motion(ft, prof)
    cap, role = nm["capability"] or mc, nm["role"] or mr
    flags = []
    if nm["role"] and mr and nm["capability"] != mc and not (
        nm["capability"] == "combat"
        or mc == "combat"
        or nm["capability"] == "overlay"
        or (nm["role"] == "additive_or_pose" and mc == "locomotion" and mr == "idle")
        or (nm["capability"] == "jump" and nm["role"] == "land" and mc == "roll")
        or (nm["capability"] == "traversal" and mc == "jump")
    ):
        flags.append(f"name says {nm['capability']}/{nm['role']}, motion says {mc}/{mr}")
    if nm["role"] == "loop" and mr == "idle":
        flags.append("named as a moving loop but the body does not move")
    if ft["in_place"] and cap == "locomotion" and role in ("loop", "start", "stop", "pivot", "path"):
        flags.append("in-place clip: no root motion; speed estimated from planted feet")
    if any(c.startswith("Layering_") for c in anim.get("curves") or []):
        # ALS / GASPALS overlay or base pose: it carries per-part layering curves, so it is layered over the
        # locomotion (L4), never searched by it. GASPALS' 83 poses were labelled idle / path from their motion.
        cap, role = "overlay", "overlay_pose"
    elif ft["additive"]:
        cap, role = "other", "additive_or_pose"
    elif cap == "locomotion" and ft["length"] < 2.5 / 30:
        # a single-frame pose (GASPALS' Pose_Base_Stand / Pose_Neutral_*_Idle, 0.033 s): an overlay's base, not a
        # motion. In the Idles database the search stood on it (a reference-like pose) and a standing jump blended out
        # of it with the feet at 700-890 cm/s (2026-11-09)
        flags.append(f"{ft['length']:.3f} s: a pose, not a motion: excluded from locomotion")
        cap, role = "other", "pose"
    elif (ft["root_motion"] is False and not ft["in_place"] and ft["net_travel"] > 0.15 * prof["height"]
          and cap != "other"):  # poses and other non-motion assets keep their label
        # the root track travels but root motion is off: nothing extracts it, so under a capsule-owned displacement
        # (L2) the mesh walks off the capsule and snaps back on the next selection. GASP's avoid_idle_move_* clips
        # (0.6-1 m, named "idle") did that ~1 m after every stop. Unusable until root motion is enabled on the asset.
        flags.append(f"root travels {ft['net_travel']:.0f} cm with root motion disabled: excluded (enable root motion to use it)")
        cap, role = "other", "root_motion_disabled"
    if cap in ("combat", "roll") and ft["ends_standing"] is False:
        flags.append("ends off its feet (ragdoll / knock-down): a terminal action, it cannot hand back to locomotion")
    d = nm["direction"] or (dir8(ft["move_dir"]) if ft["move_dir"] is not None and role in ("loop", "start", "stop", "pivot", "path") else None)
    # where the body travels, from the motion alone (root, or in place the planted feet): ALS's "LF" cycle is named
    # like a diagonal and travels left. Kept beside the name's direction; a cycle blender picks by this one
    tdeg = ft["slide_dir"] if ft["in_place"] else ft["move_dir"]
    travel = dir8(tdeg) if tdeg is not None and cap == "locomotion" and role in ("loop", "start", "stop", "pivot") else None
    if travel and d and role != "pivot" and not nm.get("is_reface"):
        ang_diff = abs(((tdeg - DIR_DEG[d] + 180.0) % 360.0) - 180.0) if d in DIR_DEG else 180.0
        if ang_diff > 28.0 and travel != d and not (len(d) == 2 and travel in d):
            flags.append(f"name says direction {d}, the feet travel {travel} ({tdeg:.0f} deg)")
    return {"path": anim["path"], "skeleton": anim["skeleton"], "capability": cap or "unknown",
            "role": role or "unknown", "gait": nm["gait"] or (gait_of(ft, prof) if cap == "locomotion" and role != "idle" else None),
            "stance": nm["stance"] or ("swim" if prof.get("locomotion_domain") == "aquatic_3d" else None), "direction": d, "travel_dir": travel, "travel_deg": tdeg, "angle": nm["angle"],
            "source": "name+motion" if nm["role"] and mr and nm["capability"] == mc else ("name" if nm["role"] else ("motion" if mr else "none")),
            "flags": flags, "motion": [mc, mr], "name": [nm["capability"], nm["role"]], "features": ft, "curves": anim["curves"], "notifies": anim["notifies"]}


MOVING_ROLES = ("loop", "start", "stop", "pivot", "path")


def drop_in_place_movers(manifest):
    """In a pack whose moving locomotion clips carry root motion, an in-place one cannot be matched: its trajectory is
    a standstill, so the search takes it whenever the capsule brakes. GASPALS' M_Neutral_Flail (0.67 s, root motion
    off, labelled a run loop from its planted feet) played in every run reversal (hand test 2026-11-17). An in-place
    pack (every mover in place) keeps them: that is how its loops come. Per skeleton, by majority."""
    by_skel = {}
    for a in manifest:
        if a["capability"] == "locomotion" and a["role"] in MOVING_ROLES:
            by_skel.setdefault(a["skeleton"], []).append(a)
    for movers in by_skel.values():
        rooted = sum(1 for a in movers if not a["features"].get("in_place"))
        if rooted < 0.8 * len(movers):
            continue
        for a in movers:
            if a["features"].get("in_place"):
                a["flags"].append(f"in place among {rooted} root-motion movers: excluded from locomotion (its trajectory is a standstill)")
                a["capability"], a["role"], a["gait"], a["direction"] = "other", "in_place_mover", None, None


def detect_style(manifest):
    """A pack-level name dimension that is neither gait, direction, role nor stance: the name-token position whose
    values split the pack into a few large groups (GASP: M_<Neutral|Relaxed>_...). Sets a["style"] (None if none)."""
    known = set(GAIT_WORDS) | set(STANCE_WORDS) | {"f", "b", "l", "r", "fl", "fr", "bl", "br", "ll", "lr", "rl", "rr",
                                                    "loop", "start", "stop", "pivot", "idle", "jump", "land", "turn"}
    toks = [re.split(r"[_\s\-]+", a["path"].rsplit(".", 1)[-1].lower()) for a in manifest]
    best = None
    for pos in range(3):
        col = Counter(t[pos] for t in toks if len(t) > pos)
        big = {v: n for v, n in col.items() if n >= 0.15 * len(toks) and not v.isdigit() and v not in known}
        if 2 <= len(big) <= 6 and sum(big.values()) >= 0.8 * len(toks):
            best = (pos, set(big))
            break
    for a, t in zip(manifest, toks):
        a["style"] = t[best[0]].capitalize() if best and len(t) > best[0] and t[best[0]] in best[1] else None
    return best


PAIR_SIDES = {"a": "attack", "attacker": "attack", "instigator": "attack",
              "v": "hit_react", "victim": "hit_react", "target": "hit_react", "receiver": "hit_react"}


def pair_interactions(manifest):
    """Paired interactions (takedowns, shoves, tackles) ship as two clips that differ only by a last side token:
    GASP's M_relaxed_takedown_stand_F_A_ / _V_. The name rule calls both an attack; the receiving side is a
    hit reaction, and each half records its partner (the two play together, aligned)."""
    def split(path):
        toks = [t for t in re.split(r"[_\s\-]+", path.rsplit(".", 1)[-1].lower()) if t]
        return ("_".join(toks[:-1]), toks[-1]) if toks and toks[-1] in PAIR_SIDES else (None, None)
    by_key = defaultdict(dict)
    for a in manifest:
        if a["capability"] == "combat":
            key, side = split(a["path"])
            if key:
                by_key[(a["skeleton"], key)][PAIR_SIDES[side]] = a
    pairs = 0
    for halves in by_key.values():
        if len(halves) == 2:
            pairs += 1
            for role, a in halves.items():
                other = halves["hit_react" if role == "attack" else "attack"]
                a["role"], a["partner"] = role, other["path"]
                a["flags"].append(f"{'attacker' if role == 'attack' else 'receiving'} half of a paired interaction")
    return pairs


def load_anims(src):
    files = sorted(glob.glob(os.path.join(src, "anims_*.json"))) if os.path.isdir(src) else [src]
    anims, errors = [], []
    for f in files:
        d = json.load(open(f, encoding="utf-8"))
        anims += d["anims"]
        errors += d.get("errors", [])
    return anims, errors


def classify_anim(anim: dict, prof: dict) -> dict:
    """Entry-point alias for single-clip classification used by AnimLoco toolsets."""
    return classify(anim, prof)


def classify_pack(raw_anims: list[dict], profs: dict) -> dict:
    """Entry-point alias for folder/pack classification used by AnimLoco toolsets."""
    out = []
    errors = []
    for a in raw_anims:
        p = profs.get(a.get("skeleton"))
        if not p and profs:
            p = next(iter(profs.values()))
        if not p or "error" in p:
            errors.append(f"{a.get('path')}: skeleton {a.get('skeleton')} not profiled")
            continue
        out.append(classify(a, p))
    detect_style(out)
    drop_in_place_movers(out)
    pair_interactions(out)
    return {"clips": out, "anims": out, "errors": errors}


def build_pairing_manifest(prof: dict, classified_clips: list[dict], *, species_hint: str | None = None) -> dict:
    """Build a deterministic, zero-hardcoded-bone-name pairing manifest for reconstruction recipes."""
    sorted_clips = sorted(classified_clips, key=lambda c: str(c.get("path", "")))
    cap_index: dict[str, list[str]] = defaultdict(list)
    manifest_clips = []
    for c in sorted_clips:
        role = c.get("role") or "unknown"
        cap = c.get("capability") or "unknown"
        gait = c.get("gait")
        stance = c.get("stance")
        direction = c.get("direction")
        queries = [f"role={role}", f"capability={cap},role={role}"]
        if gait:
            queries.append(f"role={role},gait={gait}")
        if stance:
            queries.append(f"role={role},stance={stance}")
        if gait and direction:
            queries.append(f"role={role},gait={gait},direction={direction}")
        for q in sorted(set(queries)):
            cap_index[q].append(c["path"])
        manifest_clips.append({
            "path": c["path"],
            "skeleton": c.get("skeleton"),
            "capability": cap,
            "role": role,
            "gait": gait,
            "stance": stance,
            "direction": direction,
            "angle": c.get("angle"),
            "source": c.get("source"),
            "flags": list(c.get("flags") or []),
            "queries": sorted(set(queries)),
        })
    return {
        "schema": "animloco.pairing-manifest/1",
        "species": species_hint or prof.get("morphology", "unknown"),
        "skeleton": prof.get("path"),
        "morphology": prof.get("morphology", "unknown"),
        "locomotion_domain": prof.get("locomotion_domain", "ground_2d"),
        "confidence": prof.get("confidence", 0.0),
        "height": prof.get("height"),
        "forward": prof.get("forward"),
        "right": prof.get("right"),
        "domains": prof.get("domains", {}),
        "semantic_slots": prof.get("semantic_slots", {}),
        "clips": manifest_clips,
        "capability_index": {k: sorted(v) for k, v in sorted(cap_index.items())},
        "coverage_summary": {
            "total_clips": len(manifest_clips),
            "roles": dict(sorted(Counter(c["role"] for c in manifest_clips).items())),
            "gaits": dict(sorted(Counter(c["gait"] for c in manifest_clips if c["gait"]).items())),
            "capabilities": dict(sorted(Counter(c["capability"] for c in manifest_clips).items())),
        },
    }


def main():
    profs = {p["path"]: p for p in json.load(open(sys.argv[1], encoding="utf-8"))["profiles"]}
    anims, errors = load_anims(sys.argv[2])
    out = []
    for a in anims:
        p = profs.get(a["skeleton"])
        if not p or "error" in p:
            errors.append(f"{a['path']}: skeleton {a['skeleton']} not profiled")
            continue
        out.append(classify(a, p))
    detect_style(out)
    drop_in_place_movers(out)
    pair_interactions(out)
    json.dump({"anims": out, "errors": errors}, open(sys.argv[3], "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print(f"classified {len(out)}, errors {len(errors)}")


if __name__ == "__main__":
    main()
