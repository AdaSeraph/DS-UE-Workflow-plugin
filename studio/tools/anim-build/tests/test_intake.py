"""Offline checks for tools/anim-build/intake: rig profiling on synthetic biped / quadruped / hexapod
skeletons with NEUTRAL bone names (geometry only), and motion-only labelling of synthetic clips.

python tools/anim-build/tests/test_intake.py      (exit 1 on any failure)
"""
import math, os, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "intake"))
import profile_rig, classify_anims  # noqa: E402

FAILS = []


def check(name, cond, got=None):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"   got: {got}"))
    if not cond:
        FAILS.append(name)


class Rig:
    def __init__(self):
        self.bones, self.ids = [], {}

    def add(self, key, parent, pos):
        name = f"B{len(self.bones):02d}"  # neutral names: nothing to read from them
        self.ids[key] = name
        self.bones.append({"name": name, "parent": self.ids.get(parent), "pos": list(pos)})

    def skel(self, path):
        return {"path": path, "has_parents": True, "bones": self.bones}


def biped():
    r = Rig()
    r.add("root", None, (0, 0, 0))
    r.add("pelvis", "root", (0, 0, 95))
    r.add("sp1", "pelvis", (0, 0, 110)); r.add("sp2", "sp1", (0, 0, 130)); r.add("sp3", "sp2", (0, 0, 145))
    r.add("neck", "sp3", (0, 0, 155)); r.add("head", "neck", (0, 2, 165)); r.add("head_end", "head", (0, 2, 180))
    for s, x in (("l", 1), ("r", -1)):  # forward +Y => right is -X, left is +X
        r.add("clav_" + s, "sp3", (5 * x, 0, 148)); r.add("up_" + s, "clav_" + s, (18 * x, 0, 145))
        r.add("lo_" + s, "up_" + s, (45 * x, 0, 145)); r.add("hand_" + s, "lo_" + s, (70 * x, 0, 145))
        r.add("fing_" + s, "hand_" + s, (78 * x, 0, 145))
        # attachments as on UE5 Manny: a twist chain along the upper arm, a pec leaf, a corrective root
        r.add("twist_" + s, "up_" + s, (35 * x, 1, 145)); r.add("tricep_" + s, "twist_" + s, (40 * x, -2, 144))
        r.add("pec_" + s, "sp3", (14 * x, 6, 135))
        r.add("corr_" + s, "up_" + s, (18 * x, 0, 145)); r.add("corr2_" + s, "corr_" + s, (30 * x, 3, 145))
        r.add("thigh_" + s, "pelvis", (10 * x, 0, 92)); r.add("calf_" + s, "thigh_" + s, (10 * x, 2, 50))
        r.add("foot_" + s, "calf_" + s, (10 * x, 0, 8)); r.add("ball_" + s, "foot_" + s, (10 * x, 14, 2))
        r.add("ctwist_" + s, "calf_" + s, (10 * x, 1, 16))  # UEFN: a calf twist leaf just above the ankle
    r.add("ikroot", "root", (0, 0, 0)); r.add("ikf_l", "ikroot", (10, 0, 8)); r.add("ikf_r", "ikroot", (-10, 0, 8))
    return r


def quadruped():
    r = Rig()
    r.add("root", None, (0, 0, 0))
    r.add("pelvis", "root", (-40, 0, 90))
    r.add("sp1", "pelvis", (-20, 0, 92)); r.add("sp2", "sp1", (0, 0, 94)); r.add("chest", "sp2", (20, 0, 95))
    r.add("neck", "chest", (40, 0, 105)); r.add("head", "neck", (60, 0, 115)); r.add("nose", "head", (75, 0, 110))
    for s, y in (("l", -1), ("r", 1)):  # forward +X => right is +Y
        r.add("sh_" + s, "chest", (25, 12 * y, 88)); r.add("fu_" + s, "sh_" + s, (25, 12 * y, 60))
        r.add("fl_" + s, "fu_" + s, (25, 12 * y, 30)); r.add("ff_" + s, "fl_" + s, (25, 12 * y, 5))
        r.add("ft_" + s, "ff_" + s, (30, 12 * y, 0))
        r.add("ftw_" + s, "fl_" + s, (25, 12 * y, 5))      # Mech: a twist leaf sitting on the foot bone
        r.add("cab_" + s, "ff_" + s, (24, 12 * y, 9))      # Mech: a cable above the toe, still "near" the ground
        r.add("cab2_" + s, "cab_" + s, (22, 12 * y, 12))
        r.add("hip_" + s, "pelvis", (-45, 12 * y, 85)); r.add("ru_" + s, "hip_" + s, (-45, 12 * y, 55))
        r.add("rl_" + s, "ru_" + s, (-45, 12 * y, 30)); r.add("rf_" + s, "rl_" + s, (-45, 12 * y, 5))
        r.add("rt_" + s, "rf_" + s, (-40, 12 * y, 0))
    r.add("t1", "pelvis", (-55, 0, 92)); r.add("t2", "t1", (-75, 0, 90)); r.add("t3", "t2", (-95, 0, 85))
    return r


def hexapod():
    r = Rig()
    r.add("root", None, (0, 0, 0))
    r.add("body", "root", (0, 0, 40))
    r.add("head", "body", (45, 0, 45)); r.add("jaw", "head", (55, 0, 40))
    for x in (30, 0, -30):
        for y in (-1, 1):
            k = f"{x}_{y}"
            r.add("cx" + k, "body", (x, 15 * y, 40)); r.add("fe" + k, "cx" + k, (x, 40 * y, 50))
            r.add("ti" + k, "fe" + k, (x, 60 * y, 0))
    return r


# ---------------------------------------------------------------- rig profiles
B, Q, X = biped(), quadruped(), hexapod()
pb, pq, px = (profile_rig.profile(r.skel(n)) for r, n in ((B, "/T/Biped"), (Q, "/T/Quad"), (X, "/T/Hexa")))

check("biped: 2 legs, 2 arms, 1 spine, 1 neck_head, 1 helper",
      pb["counts"] == {"leg": 2, "arm": 2, "spine": 1, "neck_head": 1, "helper": 1}, pb["counts"])
check("biped: pelvis found", pb["pelvis"] == B.ids["pelvis"], pb["pelvis"])
check("biped: forward is +Y", pb["forward"] == [0.0, 1.0, 0.0], pb["forward"])
legs = {c["side"]: c for c in pb["chains"] if c["role"] == "leg"}
check("biped: left leg is the +X one", set(legs) == {"L", "R"} and legs["L"]["start"] == B.ids["thigh_l"],
      {k: v["start"] for k, v in legs.items()})
check("biped: one foot set of two feet", len(pb["foot_sets"]) == 1 and len(pb["foot_sets"][0]["feet"]) == 2, pb["foot_sets"])
check("biped: head chain ends at the head top", pb["head"] == B.ids["head_end"], pb["head"])
check("biped: legs end at the foot despite an ankle twist leaf",
      sorted(pb["foot_sets"][0]["feet"]) == sorted([B.ids["foot_l"], B.ids["foot_r"]]), pb["foot_sets"])

check("quadruped: 4 legs, tail, neck_head, spine, no arms",
      pq["counts"] == {"leg": 4, "tail": 1, "neck_head": 1, "spine": 1}, pq["counts"])
check("quadruped: forward is +X", pq["forward"] == [1.0, 0.0, 0.0], pq["forward"])
check("quadruped: two foot sets, front first", len(pq["foot_sets"]) == 2 and
      set(pq["foot_sets"][0]["feet"]) == {Q.ids["ff_l"], Q.ids["ff_r"]} and set(pq["foot_sets"][0]["tips"]) == {Q.ids["ft_l"], Q.ids["ft_r"]}, pq["foot_sets"])
check("quadruped: front feet end at the foot bone, tips are the toes (not the cable)",
      set(pq["foot_sets"][0]["feet"]) == {Q.ids["ff_l"], Q.ids["ff_r"]}, pq["foot_sets"])
check("quadruped: rear set has a phase offset", pq["foot_sets"][1]["phase_offset"] > 0, pq["foot_sets"])
check("quadruped: left legs are at -Y", all(c["side"] == ("L" if c["start"] in (Q.ids["sh_l"], Q.ids["hip_l"]) else "R")
                                            for c in pq["chains"] if c["role"] == "leg"))

check("hexapod: 6 legs, neck_head", px["counts"] == {"leg": 6, "neck_head": 1}, px["counts"])
check("hexapod: forward is +X (towards the head)", px["forward"] == [1.0, 0.0, 0.0], px["forward"])
check("hexapod: three foot sets", len(px["foot_sets"]) == 3, px["foot_sets"])
check("missing parents is reported, not guessed",
      "error" in profile_rig.profile({"path": "/T/NoMesh", "has_parents": False, "bones": B.bones}))

# ---------------------------------------------------------------- motion labels (biped, neutral clip names)
HZ = 15
P = {k: B.ids[k] for k in ("root", "pelvis", "head_end", "ball_l", "ball_r", "hand_l", "hand_r")}
P["hand_l"], P["hand_r"] = B.ids["fing_l"], B.ids["fing_r"]  # arm chains end at the finger tip


def clip(name, T, fn):
    n = int(T * HZ) + 1
    times = [T * i / (n - 1) for i in range(n)]
    tracks = {b: [] for b in P.values()}
    for t in times:
        pose = fn(t)
        for k, b in P.items():
            tracks[b].append(list(pose[k]) + [0, 0, 0, 1])
    return {"path": f"/T/Anims/{name}.{name}", "skeleton": "/T/Biped", "length": T, "frames": n,
            "root_motion": True, "additive": "AAT_NONE", "curves": [], "notifies": [], "times": times, "tracks": tracks}


def stand(root=(0, 0, 0), pel_z=95, head_z=180, hand_r=None):
    x, y, z = root
    return {"root": root, "pelvis": (x, y, pel_z), "head_end": (x, y + 2, head_z),
            "ball_l": (x + 10, y + 14, 2), "ball_r": (x - 10, y + 14, 2),
            "hand_l": (x + 70, y, 145), "hand_r": hand_r or (x - 70, y, 145)}


def gait(v, T, move_root):
    A, w = v * T / (2 * math.pi), 2 * math.pi / T

    def fn(t):
        ry = v * t if move_root else 0.0
        p = stand((0, ry, 0))
        for k, x, ph in (("ball_l", 10, 0.0), ("ball_r", -10, math.pi)):
            s = math.sin(w * t + ph)
            p[k] = (x, ry + 14 + A * s, 2 + max(0.0, 10 * math.cos(w * t + ph)))
        return p
    return fn


def lbl(c):
    m = classify_anims.classify(c, pb)
    return m["capability"], m["role"], m["gait"], m["direction"], m


cases = [
    ("walk loop", clip("Clip_01", 1.0, gait(150, 1.0, True)), ("locomotion", "loop", "walk", "F")),
    ("in-place run loop", clip("Clip_02", 0.7, gait(375, 0.7, False)), ("locomotion", "loop", "run", None)),
    ("idle", clip("Clip_03", 2.0, lambda t: stand()), ("locomotion", "idle", None, None)),
]
for name, c, (cap, role, g, d) in cases:
    got = lbl(c)
    check(f"motion: {name} -> {cap}/{role}/{g}/{d}", got[:4] == (cap, role, g, d), got[:4] + (got[4]["features"],))


def jump(t):
    p = stand()
    if 0.3 <= t <= 0.9:
        up = 40 * math.sin(math.pi * (t - 0.3) / 0.6)
        p = stand(pel_z=95 + up, head_z=180 + up)
        p["ball_l"] = (10, 14, 25 + up)
        p["ball_r"] = (-10, 14, 25 + up)
    return p


def roll(t):
    dip = math.sin(math.pi * t)
    return stand((0, 300 * t, 0), pel_z=95 - 55 * dip, head_z=180 - 150 * dip)


def slide(t):
    return stand((0, 400 * t - 100 * t * t, 0), pel_z=25, head_z=80)  # GASP slides: pelvis at 0.06-0.22 of standing


def attack(t):
    reach = min(1.0, max(0.0, (t - 0.4) / 0.1))
    return stand(hand_r=(-70, 60 * reach, 145))


for name, fn, T, exp in (("jump", jump, 1.2, ("jump", "jump")), ("roll", roll, 1.0, ("roll", "roll")),
                         ("slide", slide, 1.5, ("slide", "slide")), ("attack", attack, 1.0, ("combat", "attack"))):
    got = lbl(clip("Clip_1" + str(len(name)), T, fn))
    check(f"motion: {name} -> {exp[0]}/{exp[1]}", got[:2] == exp, got[:2] + (got[4]["features"],))

def along(xy_of_t):
    """Body travelling along a path; feet carried with the root (no planted foot, no flight)."""
    def fn(t):
        x, y = xy_of_t(t)
        return stand((x, y, 0))
    return fn


def ramp(t, t0, t1):
    return min(1.0, max(0.0, (t - t0) / (t1 - t0)))


def start_xy(t):   # standing 0.4 s, then accelerating to 300 cm/s
    return 0.0, sum(300 * ramp(i / 100, 0.4, 0.9) / 100 for i in range(int(t * 100)))


def stop_xy(t):    # 300 cm/s, braking to a standstill by 1.0 s, standing to 1.6 s
    return 0.0, sum(300 * (1 - ramp(i / 100, 0.4, 1.0)) / 100 for i in range(int(t * 100)))


def pivot_xy(t):   # forward at 150, brake to 0 at 1.2 s, back the other way, facing unchanged
    return 0.0, sum(150 * (1 - 2 * ramp(i / 100, 0.8, 1.6)) / 100 for i in range(int(t * 100)))


def path_xy(t):    # constant 200 cm/s along a 150 cm radius arc: ~150 degrees of heading change
    a = 200 * t / 150
    return 150 * (1 - math.cos(a)), 150 * math.sin(a)


def land(t):       # falling from 100 cm above standing, touching down at ~0.45 s, then still
    tl = math.sqrt(200 / 980)
    up = max(0.0, 100 - 0.5 * 980 * t * t) if t < tl else 0.0
    p = stand(pel_z=95 + up, head_z=180 + up)
    p["ball_l"], p["ball_r"] = (10, 14, 2 + up), (-10, 14, 2 + up)
    return p


for name, fn, T, exp in (("start", along(start_xy), 2.0, "start"), ("stop", along(stop_xy), 1.6, "stop"),
                         ("pivot", along(pivot_xy), 2.4, "pivot"), ("path (arc)", along(path_xy), 2.0, "path"),
                         ("land", land, 1.2, "land")):
    got = lbl(clip("Clip_2" + str(len(name)), T, fn))
    check(f"motion: {name} -> {exp}", got[1] == exp, got[:2] + (got[4]["features"],))

m = classify_anims.classify(clip("Walk_Fwd_Loop", 2.0, lambda t: stand()), pb)
check("name says a moving loop, body does not move -> flagged",
      any("does not move" in f for f in m["flags"]), m["flags"])
m = classify_anims.classify(clip("Run_Fwd_Loop", 0.7, gait(375, 0.7, False)), pb)
check("named in-place run keeps the name's gait and is flagged in-place",
      m["gait"] == "run" and m["direction"] == "F" and any("in-place" in f for f in m["flags"]), (m["gait"], m["direction"], m["flags"]))


# root travels with root motion off (GASP's avoid_idle_move_0_6m_*, named "idle"): nothing extracts the root, the mesh
# walks off the capsule and snaps back -> excluded. An in-place clip with root motion off stays usable.
c = clip("Avoid_Idle_Move_B", 2.5, along(lambda t: (0.0, -60 * ramp(t, 0.5, 2.0))))
c["root_motion"] = False
m = classify_anims.classify(c, pb)
check("root travels 60 cm with root motion disabled -> excluded, flagged",
      m["role"] == "root_motion_disabled" and any("root motion disabled" in f for f in m["flags"]), (m["role"], m["flags"]))
c = clip("Run_Fwd_Loop", 0.7, gait(375, 0.7, False))
c["root_motion"] = False
m = classify_anims.classify(c, pb)
check("in-place loop with root motion disabled -> still a loop", m["role"] == "loop", (m["role"], m["flags"]))

# an ALS / GASPALS overlay pose (Layering_* curves) is layered over the locomotion, never searched by it: GASPALS'
# Pose_*_Stand_Idle were labelled idle and would have joined the Idles database. The same clip without curves stays idle.
c = clip("Pose_Rifle_Stand_Idle", 1.0, along(lambda t: (0.0, 0.0)))
c["curves"] = ["Layering_Spine", "Layering_Arm_L", "Enable_HandIK_L"]
m = classify_anims.classify(c, pb)
check("pose with Layering_* curves -> overlay_pose", (m["capability"], m["role"]) == ("overlay", "overlay_pose"), (m["capability"], m["role"]))
c["curves"] = []
m = classify_anims.classify(c, pb)
check("the same pose without layering curves -> not an overlay pose", m["role"] != "overlay_pose", m["role"])

# walking off a ledge is not a take-off: GASP's Jump_F_Off_Walk / _Run joined the jump database, and the in-air search
# picked it after the apex (the legs walked in the air, 2026-11-07). Real take-offs and the fall loop are unchanged.
for n, want in (("M_Neutral_Jump_F_Off_Walk_Lfoot", "fall_start"), ("M_Neutral_Jump_F_Off_Run_Rfoot", "fall_start"),
                ("M_Neutral_Jump_F_Start_Walk_Lfoot", "jump_start"), ("M_Neutral_Jump_Loop_Fall", "fall_loop")):
    m = classify_anims.classify(clip(n, 1.0, jump), pb)
    check(f"{n} -> jump/{want}", (m["capability"], m["role"]) == ("jump", want), (m["capability"], m["role"]))


# a take-off clip starts with the last stride and the crouch, the height on the root (GASP walk: root leaves the
# ground at 0.57 s). Searched from its first frame, it played the stride with the capsule already rising (the legs
# walked in the air, 2026-11-08): L1 records the take-off so L3 can start the clip's sampling range there
def walk_jump(t):
    rz = 0.0 if t < 0.5 else 100 * math.sin(math.pi * min(1.0, (t - 0.5) / 0.9))
    crouch = 20 * math.sin(math.pi * min(1.0, t / 0.5))
    p = stand((0, 150 * t, rz), pel_z=95 - crouch + rz, head_z=180 - crouch + rz)
    if rz:
        p["ball_l"], p["ball_r"] = (10, 150 * t + 14, 2 + rz), (-10, 150 * t + 14, 2 + rz)
    return p


m = classify_anims.classify(clip("M_Neutral_Jump_F_Start_Walk_Lfoot", 1.6, walk_jump), pb)
to = m["features"].get("takeoff")
check("jump start: take-off is the last sample before the root rises (0.5 s here), not the clip start",
      to is not None and 0.4 <= to < 0.5, to)


# paired interaction: attacker and receiving halves differ only by the last side token (GASP's takedown_*_A_ / _V_)
pair = [classify_anims.classify(clip(n, 1.5, attack), pb) for n in ("Takedown_Stand_F_A_", "Takedown_Stand_F_V_", "Takedown_Walk_F_A_")]
classify_anims.pair_interactions(pair)
check("paired interaction: _A attack, _V hit_react, each names its partner; a lone _A stays attack",
      [m["role"] for m in pair] == ["attack", "hit_react", "attack"] and pair[1].get("partner", "").endswith("Takedown_Stand_F_A_")
      and "partner" not in pair[2], [(m["role"], m.get("partner")) for m in pair])


# an attack that ends lying (GASP's ragdoll_tackle_*) cannot hand back to locomotion: flagged; one ending standing is not
def tackle(t):
    if t <= 1.0:
        return stand((0, 300 * t, 0))
    drop = min(1.0, (t - 1.0) / 0.5)
    p = stand((0, 300 * t, 0), pel_z=95 - 85 * drop, head_z=180 - 170 * drop)
    p["ball_l"], p["ball_r"] = (10, 300 * t - 70 * drop, 2), (-10, 300 * t - 70 * drop, 2)
    return p


m = classify_anims.classify(clip("Tackle_Run_F", 1.5, tackle), pb)
m2 = classify_anims.classify(clip("Takedown_Stand_F", 1.5, attack), pb)
check("attack ending lying -> ends_standing False and flagged; one ending standing is not",
      m["features"]["ends_standing"] is False and any("off its feet" in f for f in m["flags"])
      and m2["features"]["ends_standing"] is True and not any("off its feet" in f for f in m2["flags"]),
      (m["features"]["ends_standing"], m["flags"], m2["features"]["ends_standing"]))

# GASPALS' M_Neutral_Flail: in place, labelled a run loop, among root-motion loops -> excluded (2026-11-17); an
# in-place pack keeps its loops
_mk = lambda name, ip: {"path": f"/P/{name}.{name}", "skeleton": "S", "capability": "locomotion", "role": "loop",
                        "gait": "run", "direction": None if ip else "F", "flags": [], "features": {"in_place": ip}}
_pack = [_mk(f"Run_{i}", False) for i in range(9)] + [_mk("Flail", True)]
classify_anims.drop_in_place_movers(_pack)
_inplace = [_mk(f"Walk_{i}", True) for i in range(5)]
classify_anims.drop_in_place_movers(_inplace)
check("in-place mover among root-motion loops -> other/in_place_mover; an in-place pack keeps its loops",
      _pack[-1]["role"] == "in_place_mover" and all(a["role"] == "loop" for a in _pack[:-1])
      and all(a["role"] == "loop" for a in _inplace))
# ALS cycles are in place and named by hip orientation: "ALS_N_Walk_LF" walks LEFT with the hips turned forward. The name
# reads as a forward-left diagonal; the planted feet slide right, so the body travels left. The ALS builder picks by travel.
def side_gait(v, T, side):
    A, w = v * T / (2 * math.pi), 2 * math.pi / T

    def fn(t):
        p = stand()
        for k, x, ph in (("ball_l", 10, 0.0), ("ball_r", -10, math.pi)):
            s_ = math.sin(w * t + ph)
            p[k] = (x + side * A * s_, 14, 2 + max(0.0, 10 * math.cos(w * t + ph)))
        return p
    return fn


lf = classify_anims.classify(clip("ALS_N_Walk_LF", 1.0, side_gait(150, 1.0, 1)), pb)  # left = +X on this rig
rb = classify_anims.classify(clip("ALS_N_Walk_RB", 1.0, side_gait(150, 1.0, -1)), pb)
check("in-place sideways cycle named LF: direction FL from the name, travel L from the feet; RB travels R",
      lf["direction"] == "FL" and lf["travel_dir"] == "L" and rb["travel_dir"] == "R",
      (lf["direction"], lf["travel_dir"], lf["features"].get("slide_dir"), rb["travel_dir"]))
check("ALS's CLF names the crouch set", classify_anims.by_name("/T/ALS_CLF_Walk_F.ALS_CLF_Walk_F")["stance"] == "crouch")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "build"))
import build_als  # noqa: E402

fw = classify_anims.classify(clip("ALS_N_Walk_F", 1.0, gait(150, 1.0, False)), pb)
picked = build_als.pick_cycles([fw, lf, rb], "stand")
check("ALS builder: cycles picked by where the feet travel (F, L, R; no B)",
      sorted(picked.get("walk", {})) == ["F", "L", "R"] and picked["walk"]["L"] is lf, {k: sorted(v) for k, v in picked.items()})
con = build_als.contacts(clip("ALS_N_Walk_F", 1.0, gait(150, 1.0, False)), [P["ball_l"], P["ball_r"]], P["root"])
share = [sum(v) / len(v) for _, v in con.values()]
check("ALS builder: FootLock curve from the clip's feet, each foot planted about half the cycle, out of phase",
      all(0.3 <= x <= 0.7 for x in share), share)

# generality: rules that held on ALS's pack and failed on GASP's (UEFN skeleton, Epic naming)
fam = lambda n: build_als.family({"path": f"/T/{n}.{n}"})
check("ALS builder: a clip's family is its name before the gait / action token",
      (fam("M_Neutral_Walk_Loop_F"), fam("M_Relaxed_Run_Loop_LL"), fam("ALS_N_Walk_F"), fam("M_interaction_bench_idle_loop"))
      == ("m_neutral", "m_relaxed", "als_n", "m_interaction_bench"))
check("ALS builder: a stop's foot from Lfoot / Rfoot as well as ALS's _L_ / _R_",
      (build_als.re_side("m_neutral_run_stop_f_lfoot"), build_als.re_side("m_neutral_run_stop_f_rfoot"),
       build_als.re_side("als_n_stop_l_down"), build_als.re_side("m_neutral_stand_turn_090_l")) == ("L", "R", "L", "L"))


def yaw_q(deg):
    h = math.radians(deg) / 2
    return [0.0, 0.0, math.sin(h), math.cos(h)]


def hip_clip(name, travel, hip_deg):
    a = {"path": f"/T/{name}.{name}", "role": "loop", "capability": "locomotion", "gait": "walk", "stance": None,
         "direction": None, "travel_deg": travel, "features": {"speed": 150.0, "in_place": True, "cyclic_err": 0.01}}
    t = {"length": 1.0, "times": [0.0, 1.0], "tracks": {"pelvis": [[0, 0, 90] + yaw_q(hip_deg)] * 2}}
    return a, t


# quaternion yaw -40 reads as hip yaw +40 in hip_yaw's convention (as ALS's LF: +46 while travelling at -90)
hc = [hip_clip("X_F", 0.0, 0.0), hip_clip("X_L1", -90.0, 25.0), hip_clip("X_L2", -90.0, -40.0)]
picked = build_als.pick_cycles([a for a, _ in hc], "stand", {a["path"]: t for a, t in hc}, "pelvis", (0.0, 1.0, 0.0))
check("ALS builder: hips-forward side cycle by the pelvis yaw against the travel, the other as LB (names say nothing)",
      build_als.nm(picked["walk"]["L"]) == "X_L2" and build_als.nm(picked["walk"].get("LB", {"path": "x.x"})) == "X_L1",
      {k: build_als.nm(v) for k, v in picked["walk"].items()})

# ALS actions and stance: picked by what the clips do
def path_clip(name, pts, role="traversal", capability="traversal", pelvis=None, head=None):
    """A clip whose root follows pts = [(t, forward, z)]; pelvis / head: [(x, y, z)] per key, when given."""
    times = [q[0] for q in pts]
    a = {"path": f"/T/{name}.{name}", "role": role, "capability": capability, "gait": None, "stance": None, "direction": None,
         "features": {"length": times[-1], "additive": False}}
    tr = {"root": [[0.0, q[1], q[2], 0.0, 0.0, 0.0, 1.0] for q in pts]}
    for bone, rows in (("pelvis", pelvis), ("head", head)):
        if rows:
            tr[bone] = [list(r) + [0.0, 0.0, 0.0, 1.0] for r in rows]
    return a, {"length": times[-1], "times": times, "tracks": tr}


mc = [path_clip("M_Mantle_1_0_stand", [(0.0, -60, 0), (0.5, -40, 0), (1.0, -10, 100), (1.5, 0, 100)]),
      path_clip("M_Mantle_1_0_run", [(0.0, -900, 0), (1.0, -100, 0), (1.5, -10, 100), (2.0, 0, 100)]),
      path_clip("M_Climb_2_5_stand", [(0.0, -120, 0), (1.0, -60, 100), (2.0, -10, 250), (3.0, 0, 250)]),
      path_clip("M_Vault_1_0", [(0.0, -300, 0), (0.5, -150, 100), (1.0, 0, 0)])]
mt = build_als.pick_mantles([a for a, _ in mc], {a["path"]: t for a, t in mc}, "root", (0.0, 1.0, 0.0))
check("ALS builder: mantles by the root's climb: the low one that travels least, the high one, no vault",
      build_als.nm(mt.get("low", {}).get("clip", {"path": "x.x"})) == "M_Mantle_1_0_stand"
      and build_als.nm(mt.get("high", {}).get("clip", {"path": "x.x"})) == "M_Climb_2_5_stand", {k: build_als.nm(v["clip"]) for k, v in mt.items()})
check("ALS builder: a mantle's path is relative to its end, at 30 fps",
      mt["low"]["z"][0] == -100 and mt["low"]["z"][-1] == 0 and mt["low"]["forward"][0] == -60 and mt["low"]["forward"][-1] == 0
      and len(mt["low"]["z"]) == 46, (mt["low"]["z"][0], mt["low"]["forward"][0], len(mt["low"]["z"])))

still = [(0.0, 0, 0), (1.0, 0, 0)]
sc = [path_clip("X_N_to_C", still, "idle", "locomotion", pelvis=[(0, 0, 95), (0, 0, 45)]),
      path_clip("X_C_to_N", still, "idle", "locomotion", pelvis=[(0, 0, 45), (0, 0, 95)]),
      path_clip("X_Props_Poses", [(0.0, 0, 0), (0.1, 0, 0)], "other", "other", pelvis=[(0, 0, 95), (0, 0, 45)]),
      path_clip("X_Sit_Down", still, "idle", "locomotion", pelvis=[(0, 0, 95), (0, 0, 70)])]
got = build_als.pick_stance_changes([a for a, _ in sc], {a["path"]: t for a, t in sc}, "pelvis", "root", 95.0, 45.0)
check("ALS builder: stance-change clips by the pelvis going between the two idles' heights (not a prop's pose sheet)",
      {k: build_als.nm(v) for k, v in got.items()} == {"down": "X_N_to_C", "up": "X_C_to_N"}, {k: build_als.nm(v) for k, v in got.items()})

gu = [path_clip("X_GetUp_Back", still, "get_up", "other", pelvis=[(0, 0, 14)] * 2, head=[(0, -69, 14)] * 2),
      path_clip("X_GetUp_Front", still, "get_up", "other", pelvis=[(0, 0, 14)] * 2, head=[(0, 68, 14)] * 2)]
got = build_als.pick_get_ups([a for a, _ in gu], {a["path"]: t for a, t in gu}, "pelvis", "head", -90.0)
check("ALS builder: get-ups by the side lain on, with the pelvis-to-head yaw in the actor's frame (mesh yawed -90)",
      got and got["front"]["head_yaw"] == 0.0 and abs(got["back"]["head_yaw"]) == 180.0, got and {k: v["head_yaw"] for k, v in got.items()})

print(f"\n{len(FAILS)} failed" if FAILS else "\nall passed")
sys.exit(1 if FAILS else 0)

