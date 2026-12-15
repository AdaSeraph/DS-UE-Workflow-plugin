"""High-frequency shake in a recorded PIE run: each foot's and knee's position against the pelvis, its second
difference per frame (cm / frame^2, frames of 5-20 ms only), over a time window. A smooth stride bends slowly; a
pose hopping between clips or a play rate hunting each frame shows as spikes. Observations only, to compare runs.

python jitter.py <track.json> [...] --window t0 t1
"""
import argparse, json, math


def rel(r, b):
    return [r[b][i] - r["pelvis"][i] for i in range(3)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tracks", nargs="+")
    ap.add_argument("--window", nargs=2, type=float, default=(2.5, 4.4))
    ap.add_argument("--bones", default="foot_l,foot_r,calf_l,calf_r")
    a = ap.parse_args()
    for path in a.tracks:
        rec = [r for r in json.load(open(path)) if a.window[0] <= r["t"] <= a.window[1]]
        out = []
        for b in a.bones.split(","):
            if not all(b in r for r in rec):
                continue
            acc = []
            for p, q, r in zip(rec, rec[1:], rec[2:]):
                d1, d2 = q["t"] - p["t"], r["t"] - q["t"]
                if not (0.005 <= d1 <= 0.02 and 0.005 <= d2 <= 0.02):
                    continue
                v1 = [(rel(q, b)[i] - rel(p, b)[i]) / d1 for i in range(3)]
                v2 = [(rel(r, b)[i] - rel(q, b)[i]) / d2 for i in range(3)]
                acc.append(math.dist(v1, v2) / ((d1 + d2) / 2) / 100.0)  # m/s^2
            acc.sort()
            if acc:
                out.append(f"{b} p50 {acc[len(acc)//2]:.0f} p95 {acc[int(.95*len(acc))]:.0f} max {acc[-1]:.0f}")
        print(f"{path.split('/')[-2]} ({len(rec)} frames, m/s^2 against the pelvis): " + "; ".join(out))


if __name__ == "__main__":
    main()
