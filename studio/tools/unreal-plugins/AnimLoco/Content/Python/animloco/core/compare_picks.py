"""Side by side: a reference character's run and ours on the same real-input route (pie_test.py --input-route /
--mouse; the reference's Motion Matching picks recorded through AnimBuildCharacter.MotionMatchingPick). Per run: the
clips in order with their start times, the clip switches, how fast a planted foot moves (foot within 4 cm of its lowest
height against the capsule), and the facing against the velocity. Observations only.

python compare_picks.py <ref track> <our track> [--window t0 t1]
"""
import argparse, json, math


def picks(rec, t0, t1):
    out, last = [], None
    for r in rec:
        if t0 <= r["t"] <= t1 and r.get("anim") != last:
            last = r.get("anim")
            out.append(f"{r['t']:.2f} {(last or '-').replace('M_Neutral_', '')}")
    return out


def planted_speed(rec, t0, t1):
    rec = [r for r in rec if t0 <= r["t"] <= t1]
    res = []
    for b in ("foot_l", "foot_r"):
        if not rec or b not in rec[0]:
            continue
        low = min(r[b][2] - r["pawn"][2] for r in rec)
        sp = []
        for p, q in zip(rec, rec[1:]):
            dt = q["t"] - p["t"]
            if 0.004 < dt < 0.03 and q[b][2] - q["pawn"][2] - low < 4 and p[b][2] - p["pawn"][2] - low < 4:
                sp.append(math.hypot(q[b][0] - p[b][0], q[b][1] - p[b][1]) / dt)
        sp.sort()
        res.append(f"{b} {sp[len(sp) // 2]:.0f} cm/s on {len(sp)}" if sp else f"{b} -")
    return "; ".join(res)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ref")
    ap.add_argument("ours")
    ap.add_argument("--window", nargs=2, type=float, default=(1.5, 9.0))
    a = ap.parse_args()
    for label, path in (("reference", a.ref), ("ours", a.ours)):
        rec = json.load(open(path))
        p = picks(rec, *a.window)
        print(f"{label}: {len(p) - 1} switches; planted feet {planted_speed(rec, *a.window)}")
        print("   " + " > ".join(p[:24]))


if __name__ == "__main__":
    main()
