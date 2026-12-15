"""PIE judges for the ALS-GASP layering (pie_test.py --layering-check). Positions only, from the recorded bones.

Per overlay segment of the run (the built-in overlay, then each --overlay-switch), with that overlay's weights:
- override arm (W >= 0.5, Add < 0.5, mesh space): hand minus clavicle, in the actor's frame, stays at the overlay's;
- local-space arm (LS >= 0.5): the same offset in the chest's frame (clavicle line x spine) stays at the overlay's;
- hand IK (Enable_HandIK >= 0.5): the off hand keeps the overlay's distance to the main hand;
- free arm (W < 0.5) or overlay + walk (Add >= 0.5): the hand still swings with the locomotion (peak-to-peak while walking);
- switch: no hand pops in the 0.6 s after a switch (one frame stepping > 0.08 x pelvis height, the montage limit).
Aim (--aim-yaw): the chest turns from the hips by the aim yaw.
Thresholds are fractions of the pelvis height; HOLD_FRAC / IK_FRAC are calibrated on GASPALS' own character.
"""
import math

# calibrated on GASPALS' CBP_SandboxCharacter with Rifle (Relax), same route (2026-11-06): arm 5.4 cm, hand IK 3.4 cm
# (a constant offset: its IK target is not the overlay's hand distance); pelvis height 93 cm
HOLD_FRAC = 0.10   # override / local-space arm: median offset error (reference 0.058)
IK_FRAC = 0.055    # hand IK: median error of the off-hand to main-hand distance (reference 0.037, x1.5)
SWING_FRAC = 0.08  # a free arm's hand swings at least this much (peak-to-peak) while walking
POP_FRAC = 0.08    # one frame stepping more than this after an overlay switch is a pop
AIM_TOL_DEG = 12.0
STATE_SETTLE = 0.3  # s in one movement state before its overlay variant is judged (blends 0.1 s, speed ramps)
SETTLE = 0.6       # s after an overlay switch (crossfade 0.25 s) before the new overlay's pose is judged


def rot2(v, deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return [v[0] * c - v[1] * s, v[0] * s + v[1] * c, v[2]]


def sub(a, b):
    return [a[i] - b[i] for i in range(3)]


def norm(v):
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


def cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def chest_frame(pos, clav_l, clav_r, spine0, chest):
    """Orthonormal frame on the chest from the clavicle line and the spine direction."""
    x = norm(sub(pos[clav_r], pos[clav_l]))
    up = norm(sub(pos[chest], pos[spine0]))
    y = norm(cross(up, x))
    z = cross(x, y)
    return x, y, z


def in_frame(v, f):
    return [sum(v[i] * f[k][i] for i in range(3)) for k in range(3)]


def bones_needed(ov):
    lay = ov["layout"]
    arms = [p for p in lay["parts"] if p["name"].startswith("Arm_")]
    out = [p["roots"][0] for p in arms] + [x["hand"] for x in lay["hands"]]
    out += lay["aim_bones"][:1] + lay["aim_bones"][-1:]
    return sorted(set(out))


def weights(entry):
    d = entry["defaults"]
    return d["parts"], d["hands"], d["hand_ik"]


def judge(rec, prof, ov, segments, mesh_yaw, walk, aim_yaw=None, aim_start=None, twist_at=None):
    """segments: [(t0, t1, overlay entry)]; walk: (t0, t1) of steady walking."""
    ph = prof.get("pelvis_height") or 90.0
    lay = ov["layout"]
    arms = {p["side"]: p for p in lay["parts"] if p["name"].startswith("Arm_")}
    hand = {x["side"]: x["hand"] for x in lay["hands"]}
    spine0, chest = (lay["aim_bones"][0], lay["aim_bones"][-1]) if lay["aim_bones"] else (None, None)
    ok, obs = True, []

    def actor(r, v):
        return rot2(v, -r.get("yaw", 0.0))

    def state_rows(rows, moving):
        """Rows in one movement state (BaseState bit 0) held for STATE_SETTLE: the base and overlay blends (0.1 s)
        are done. Recordings without base_state count as moving."""
        out, since, last = [], None, None
        for r in rows:
            m = bool(r.get("base_state", 1) & 1)
            if m != last:
                since, last = r["t"], m
            if m == moving and r["t"] - since >= STATE_SETTLE:
                out.append(r)
        return out

    checks = []
    for t0, t1, e in segments:
        rows = [r for r in rec if t0 <= r["t"] <= t1 and all(b in r for b in bones_needed(ov))]
        if not rows:
            obs.append(f"FAIL: layering {e['name']}: no samples in {t0:.1f}-{t1:.1f} s")
            ok = False
            continue
        if e.get("idle") and any("base_state" in r for r in rows):
            # GASPALS shows the overlay's _Idle variant while standing, its _Move one while moving
            checks += [(state_rows(rows, True), e, e["name"]), (state_rows(rows, False), e["idle"], e["idle"]["name"])]
        else:
            checks.append((rows, e, e["name"]))
    # standing still the locomotion is the idle base pose, so the additive delta is ~0 and the whole upper body (spine,
    # head, arms) must sit as the overlay's idle pose: each hand's offset from the spine's root (where the pelvis puts
    # it) in the actor frame. A base
    # pose for the wrong state (one Stand_Move base for every state, before 2026-11-08) leaves the walk pose's delta
    # in it.
    for t0, t1, e in segments:
        rows = [r for r in rec if t0 <= r["t"] <= t1 and all(b in r for b in bones_needed(ov))]
        rest = state_rows(rows, False) if any("base_state" in r for r in rows) else []
        target = e.get("idle") or e
        if not rest or not spine0:
            continue
        pv = target["pose"][spine0]["pos"]
        errs = sorted(math.dist(actor(r, sub(r[h], r[spine0])), rot2(sub(target["pose"][h]["pos"], pv), mesh_yaw))
                      for r in rest for h in hand.values())
        med = errs[len(errs) // 2]
        good = med <= HOLD_FRAC * ph
        ok = ok and good
        obs.append(f"layering {target['name']}: standing, hands {med:.1f} cm (median) from the overlay's, from {spine0} in the actor frame"
                   + ("" if good else f"  FAIL: above {HOLD_FRAC * ph:.1f} cm"))
    for rows, e, label in checks:
        if not rows:
            continue
        parts, hw, ikw = weights(e)
        pose = e["pose"]
        cs = lambda b: pose[b]["pos"]
        for side, p in arms.items():
            w, add, ls = parts.get(p["name"], (0, 0, 0))
            cl, hd = p["roots"][0], hand[side]
            ik_on = ikw.get(side, 0) >= 0.5
            if w >= 0.5 and add < 0.5 and not ik_on:
                if ls >= 0.5 and chest:
                    fo = chest_frame({b: cs(b) for b in pose}, arms["L"]["roots"][0], arms["R"]["roots"][0], spine0, chest)
                    want = in_frame(sub(cs(hd), cs(cl)), fo)
                    errs = sorted(math.dist(in_frame(sub(r[hd], r[cl]), chest_frame(r, arms["L"]["roots"][0], arms["R"]["roots"][0], spine0, chest)), want)
                                  for r in rows)
                    what = "chest frame (local space)"
                else:
                    want = rot2(sub(cs(hd), cs(cl)), mesh_yaw)
                    errs = sorted(math.dist(actor(r, sub(r[hd], r[cl])), want) for r in rows)
                    what = "actor frame (mesh space)"
                med = errs[len(errs) // 2]
                good = med <= HOLD_FRAC * ph
                ok = ok and good
                obs.append(f"layering {label}: {p['name']} holds the overlay, hand-clavicle {med:.1f} cm from it in the {what}"
                           + ("" if good else f"  FAIL: above {HOLD_FRAC * ph:.1f} cm"))
            elif w < 0.5 or add >= 0.5:
                win = [r for r in rows if walk[0] <= r["t"] <= walk[1]]
                if win:
                    fwd = [actor(r, sub(r[hd], r[cl]))[0] for r in win]
                    swing = max(fwd) - min(fwd)
                    good = swing >= SWING_FRAC * ph
                    ok = ok and good
                    obs.append(f"layering {label}: {p['name']} " + ("free" if w < 0.5 else f"overlay + walk (Add {add:.2f})") + f", its hand swings {swing:.1f} cm while walking"
                               + ("" if good else f"  FAIL: below {SWING_FRAC * ph:.1f} cm (the overlay froze it)"))
        for k in lay["hand_ik"]:
            if ikw.get(k["side"], 0) < 0.5:
                continue
            want = math.dist(cs(k["hand"]), cs(k["main"]))
            errs = sorted(abs(math.dist(r[k["hand"]], r[k["main"]]) - want) for r in rows)
            med, p90 = errs[len(errs) // 2], errs[int(0.9 * (len(errs) - 1))]
            good = med <= IK_FRAC * ph
            ok = ok and good
            obs.append(f"layering {label}: hand IK {k['side']}: hands {want:.1f} cm apart in the overlay, error median {med:.1f} / 90% {p90:.1f} cm"
                       + ("" if good else f"  FAIL: above {IK_FRAC * ph:.1f} cm"))
    # starting and stopping switch the base pose and the overlay variant together (0.1 s): no pop in the hands
    seen = [r for r in rec if "base_state" in r]
    for a_, b_ in zip(seen, seen[1:]):
        if (a_["base_state"] ^ b_["base_state"]) & 1:
            win = [r for r in seen if a_["t"] - 0.05 <= r["t"] <= b_["t"] + 0.3]
            steps = [math.dist(actor(y, sub(y[h], y[prof["pelvis"]])), actor(x, sub(x[h], x[prof["pelvis"]])))
                     for x, y in zip(win, win[1:]) if y["t"] - x["t"] <= 0.1 for h in hand.values() if h in x and h in y]
            mx = max(steps, default=0.0)
            good = mx <= POP_FRAC * ph
            ok = ok and good
            obs.append(f"layering: {'starts moving' if b_['base_state'] & 1 else 'stops'} at {b_['t']:.1f} s, largest hand step {mx:.1f} cm/frame"
                       + ("" if good else f"  FAIL: above {POP_FRAC * ph:.1f} cm (a pop)"))
    for t0, _, e in segments[1:]:
        t0 -= SETTLE
        if twist_at is not None and abs(t0 - twist_at) <= 0.3:
            # the aim press switched the pose while the spine twists to the view: the twist moves the hands against the
            # pelvis by itself and is judged by judge_aim (its largest step against the allowed)
            obs.append(f"layering: switch to {e['name']} at {t0:.1f} s comes with the aim twist: judged by the aim check")
            continue  # the segment is judged from SETTLE after the switch; pops are looked for from the switch on
        win = [r for r in rec if t0 <= r["t"] <= t0 + SETTLE]
        steps = []
        for a, b in zip(win, win[1:]):
            if b["t"] - a["t"] > 0.1:
                continue  # a PIE hitch: not one frame
            for h in hand.values():
                if h in a and h in b:
                    steps.append(math.dist(actor(b, sub(b[h], b[prof["pelvis"]])), actor(a, sub(a[h], a[prof["pelvis"]]))))
        mx = max(steps, default=0.0)
        good = mx <= POP_FRAC * ph
        ok = ok and good
        obs.append(f"layering: switch to {e['name']} at {t0:.1f} s, largest hand step {mx:.1f} cm/frame"
                   + ("" if good else f"  FAIL: above {POP_FRAC * ph:.1f} cm (a pop)"))
    if aim_yaw is not None and arms.get("L") and arms.get("R"):
        legs = {c.get("side"): c["start"] for c in prof["chains"] if c["role"] == "leg"}
        hips = [legs.get("L"), legs.get("R")]

        def twist(t0, t1):
            out = []
            for r in rec:
                if t0 <= r["t"] <= t1 and None not in hips and all(b in r for b in hips):
                    cl = sub(r[arms["R"]["roots"][0]], r[arms["L"]["roots"][0]])
                    hp = sub(r[hips[1]], r[hips[0]])
                    d = math.degrees(math.atan2(cl[1], cl[0]) - math.atan2(hp[1], hp[0]))
                    out.append((d + 180) % 360 - 180)
            out.sort()
            return out[len(out) // 2] if out else float("nan")
        # the same walk before and after aiming starts (the overlay pose twists the torso by itself)
        before, after = twist(walk[0], aim_start - 0.1), twist(aim_start + SETTLE, walk[1])
        turn = after - before
        good = abs(turn - aim_yaw) <= AIM_TOL_DEG
        ok = ok and good
        obs.append(f"aim: chest-to-hips twist {before:.0f} deg before aiming, {after:.0f} deg after: turned {turn:.0f} (aim yaw {aim_yaw:.0f})"
                   + ("" if good else f"  FAIL: off by more than {AIM_TOL_DEG:.0f} deg"))
    return ok, obs
