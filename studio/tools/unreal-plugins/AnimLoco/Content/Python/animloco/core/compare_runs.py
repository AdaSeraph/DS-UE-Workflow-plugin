"""Compare recorded PIE runs bone by bone (pie_test.py *_pie_track.json): how far each tracked bone sits from the
reference run, relative to the capsule in the actor frame, over a time window. For changes that have no absolute
target (an overlay base style, an aim sweep): they must move the pose, the other checks keep it continuous.

python compare_runs.py <reference track> <track> [<track> ...] [--window t0 t1] [--moving | --standing]
"""
import argparse, json, math


def local(r, bone):
    dx, dy, dz = (r[bone][k] - r["pawn"][k] for k in range(3))
    c, s = math.cos(math.radians(-r.get("yaw", 0.0))), math.sin(math.radians(-r.get("yaw", 0.0)))
    return dx * c - dy * s, dx * s + dy * c, dz


def mean_pose(rec, bones, t0, t1, state):
    rows = [r for r in rec if t0 <= r["t"] <= t1 and all(b in r for b in bones)
            and (state is None or bool(r.get("base_state", 0) & 1) == (state == "moving"))]
    if not rows:
        return None, 0
    out = {b: [sum(local(r, b)[k] for r in rows) / len(rows) for k in range(3)] for b in bones}
    return out, len(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tracks", nargs="+")
    ap.add_argument("--window", nargs=2, type=float, default=(0.5, 1e9))
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--moving", action="store_true")
    g.add_argument("--standing", action="store_true")
    ap.add_argument("--bones", default="pelvis,hand_l,hand_r,thigh_l,spine_05")
    a = ap.parse_args()
    state = "moving" if a.moving else ("standing" if a.standing else None)
    bones = a.bones.split(",")
    ref, n0 = mean_pose(json.load(open(a.tracks[0])), bones, *a.window, state)
    print(f"reference {a.tracks[0]} ({n0} frames)")
    for t in a.tracks[1:]:
        cur, n = mean_pose(json.load(open(t)), bones, *a.window, state)
        if not cur or not ref:
            print(f"{t}: no frames")
            continue
        print(f"{t} ({n} frames): " + ", ".join(f"{b} {math.dist(cur[b], ref[b]):.1f} cm" for b in bones))


if __name__ == "__main__":
    main()
