"""Leg twist in a recorded PIE run (pie_test.py --extra-bones calf_l,calf_r,ball_l,ball_r): per frame and leg, where
the knee and the toes point, relative to the pelvis' facing (thigh_l -> thigh_r crossed with up), in the horizontal
plane. A leg wrenched round shows as a knee pointing far off the pelvis' facing, or toes pointing far off the knee
(the ankle twisted). Observations only, to compare a run against a reference character's run on the same route.

python leg_twist.py <track.json> [<track.json> ...] [--window t0 t1] [--worst 8]
"""
import argparse, json, math

LEGS = (("l", "thigh_l", "calf_l", "foot_l", "ball_l"), ("r", "thigh_r", "calf_r", "foot_r", "ball_r"))


def sub(a, b):
    return [a[i] - b[i] for i in range(3)]


def ang(v, f):
    """signed horizontal angle (deg) from f to v"""
    return math.degrees(math.atan2(f[0] * v[1] - f[1] * v[0], f[0] * v[0] + f[1] * v[1]))


def frame(r):
    if not all(b in r for _, *bs in LEGS for b in bs):
        return None
    R = sub(r["thigh_r"], r["thigh_l"])
    F = [R[1], -R[0], 0.0]  # R x up
    out = {}
    for side, th, ca, fo, ba in LEGS:
        hip, knee, foot, ball = r[th], r[ca], r[fo], r[ba]
        hf = sub(foot, hip)
        L2 = sum(x * x for x in hf) or 1.0
        k = sub(knee, hip)
        t = sum(k[i] * hf[i] for i in range(3)) / L2
        perp = [k[i] - t * hf[i] for i in range(3)]
        bend = math.hypot(perp[0], perp[1])
        knee_a = ang(perp, F) if bend > 4.0 else None  # a straight leg has no knee direction
        toe = sub(ball, foot)
        toe_a = ang(toe, F)
        out[side] = {"knee": knee_a, "toe": toe_a, "bend": bend,
                     "ankle": None if knee_a is None else (toe_a - knee_a + 180) % 360 - 180}
    # feet crossed: the left foot right of the right foot, along the pelvis' right axis
    Rn = math.hypot(R[0], R[1]) or 1.0
    out["cross"] = ((r["foot_l"][0] - r["foot_r"][0]) * R[0] + (r["foot_l"][1] - r["foot_r"][1]) * R[1]) / Rn
    return out


def pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))] if xs else float("nan")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tracks", nargs="+")
    ap.add_argument("--window", nargs=2, type=float, default=(0.0, 1e9))
    ap.add_argument("--worst", type=int, default=6)
    a = ap.parse_args()
    for path in a.tracks:
        rec = [r for r in json.load(open(path)) if a.window[0] <= r["t"] <= a.window[1] and r.get("speed", 0) > 50]
        fr = [(r, frame(r)) for r in rec]
        fr = [(r, f) for r, f in fr if f]
        if not fr:
            print(f"{path}: no frames with calf / ball bones (record with --extra-bones calf_l,calf_r,ball_l,ball_r)")
            continue
        print(f"{path}: {len(fr)} moving frames")
        for side in "lr":
            knee = [abs(f[side]["knee"]) for _, f in fr if f[side]["knee"] is not None]
            ankle = [abs(f[side]["ankle"]) for _, f in fr if f[side]["ankle"] is not None]
            toe = [abs(f[side]["toe"]) for _, f in fr]
            print(f"  {side}: knee off the pelvis' facing p50 {pct(knee, .5):.0f} p95 {pct(knee, .95):.0f} max {max(knee, default=0):.0f} deg"
                  f" (>60: {sum(k > 60 for k in knee)} frames); toes off the knee p50 {pct(ankle, .5):.0f} p95 {pct(ankle, .95):.0f}"
                  f" max {max(ankle, default=0):.0f}; toes off the facing p95 {pct(toe, .95):.0f} max {max(toe):.0f}")
        cross = [f["cross"] for _, f in fr]
        print(f"  feet crossed (left foot right of the right one by > 5 cm): {sum(c > 5 for c in cross)} frames, most {max(cross):.0f} cm")
        score = lambda f: max([abs(f[s]["knee"]) for s in "lr" if f[s]["knee"] is not None] + [abs(f[s]["ankle"]) for s in "lr" if f[s]["ankle"] is not None] + [0])
        worst = sorted(fr, key=lambda x: -score(x[1]))[: a.worst]
        for r, f in sorted(worst, key=lambda x: x[0]["t"]):
            print(f"    t {r['t']:.2f}: " + ", ".join(f"{s} knee {f[s]['knee'] if f[s]['knee'] is None else round(f[s]['knee'])} toe {round(f[s]['toe'])}" for s in "lr")
                  + f", yaw {r.get('yaw', 0):.0f}, speed {r.get('speed', 0):.0f}" + (f", {r['anim']}" if r.get("anim") else ""))


if __name__ == "__main__":
    main()
