"""compare_hands.py <our track> <reference track> [--hands hand_l,hand_r] [--pelvis pelvis] [--limit 6]
                   [--windows 2.0:5.0,6.0:9.0]

The hands against a reference recording of the same route (ALS's own character in the same overlay state): each
hand's offset from the pelvis in the actor's frame, time-aligned (nearest sample; the hands are the arm chains' tips, ALS's middle_03_l / _r), over the whole route or the given
windows. An overlay that the turn / crouch clips wipe out shows up as tens of centimetres while they play.
Prints the median and the 95th percentile, and "HANDS RESULT PASS|FAIL" (95th percentile within --limit cm).
"""
import argparse
import bisect
import json
import math


def local(r, bone, pelvis):
    d = [r[bone][k] - r[pelvis][k] for k in range(3)]
    c, s = math.cos(math.radians(-r.get("yaw", 0.0))), math.sin(math.radians(-r.get("yaw", 0.0)))
    return [d[0] * c - d[1] * s, d[0] * s + d[1] * c, d[2]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ours")
    ap.add_argument("ref")
    ap.add_argument("--hands", default="middle_03_l,middle_03_r")
    ap.add_argument("--pelvis", default="pelvis")
    ap.add_argument("--limit", type=float, default=6.0)
    ap.add_argument("--windows", default="")
    a = ap.parse_args()
    ours, ref = json.load(open(a.ours)), json.load(open(a.ref))
    hands = a.hands.split(",")
    rt = [r["t"] for r in ref]
    wins = [tuple(float(x) for x in w.split(":")) for w in a.windows.split(",") if w] or [(ours[0]["t"] + 1.0, ours[-1]["t"])]
    errs = []
    worst = (0.0, None)
    for r in ours:
        if not any(t0 <= r["t"] <= t1 for t0, t1 in wins) or any(h not in r for h in hands) or a.pelvis not in r:
            continue
        i = min(max(bisect.bisect_left(rt, r["t"]), 1), len(rt) - 1)
        q = ref[i] if abs(rt[i] - r["t"]) < abs(rt[i - 1] - r["t"]) else ref[i - 1]
        if abs(q["t"] - r["t"]) > 0.05 or any(h not in q for h in hands):
            continue
        e = max(math.dist(local(r, h, a.pelvis), local(q, h, a.pelvis)) for h in hands)
        errs.append(e)
        if e > worst[0]:
            worst = (e, r["t"])
    if not errs:
        print("FAIL: no comparable samples")
        print("HANDS RESULT FAIL")
        return
    errs.sort()
    med, p95 = errs[len(errs) // 2], errs[int(len(errs) * 0.95)]
    ok = p95 <= a.limit
    print(f"hands vs the reference: median {med:.1f} cm, 95th percentile {p95:.1f} cm, worst {worst[0]:.1f} cm at {worst[1]:.2f} s "
          f"({len(errs)} samples)" + ("" if ok else f"  FAIL: above {a.limit:.0f} cm"))
    print("HANDS RESULT", "PASS" if ok else "FAIL")


if __name__ == "__main__":
    main()
