"""Stage D, ALS-GASP layer: the pack's overlay poses for the AnimBuild Layering node.

python build_overlays.py <intake_dir> <skeleton> --folder /Game/_AnimBuild/<N> --name <N>
       [--pose "<AnimSequence path>@<time>" ...] [--base "<AnimSequence path>@<time>"]

Overlay poses are the --pose arguments, else every clip of the skeleton that carries Layering_* curves (a pack
authored for ALS / GASPALS). Each pose's layering comes from its curves; a pose without them gets weights inferred
from the pose against the base pose (layering.infer_defaults) and a copy under --folder with those curves keyed, so
the node reads every overlay the same way (GASPALS' Create_LayeringCurves). For authored poses the inference is
also run and scored against the curves (`agreement`). Each overlay takes its _Idle variant along (GASPALS pairs
Pose_<O>_Stand_<Mode>_Move with _Idle), shown while standing still (--no-idle: not). The base pose: --base, else the skeleton's shortest neutral
standing idle. Base poses by state (stand / crouch x idle / move, GASPALS' SM_BasePoses): the pack's
Pose_Neutral_<Stance>_<State> clips, found by name. Writes <intake>/overlays_<N>.json for build_mm.py --layering.
"""
import argparse, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
from mcp_client import Editor  # noqa: E402
import layering  # noqa: E402
import overlay_sets  # noqa: E402


def pick_base(man, skeleton):
    idles = [x for x in man if x["skeleton"] == skeleton and x.get("role") in ("idle", "pose") and x.get("stance", "stand") == "stand"]
    idles.sort(key=lambda x: (0 if "neutral" in x["path"].lower() else 1, len(x["path"])))
    return (idles[0]["path"], 0.0) if idles else None


STATES = (("stand", "idle"), ("stand", "move"), ("crouch", "idle"), ("crouch", "move"))


def pick_base_poses(man, skeleton, base):
    """GASPALS' SM_BasePoses: one neutral pose per stance x movement state, in the node's order (stand idle, stand
    move, crouch idle, crouch move), found by name (Pose_Neutral_<Stance>_<State>); None where the pack has none.
    The stand idle slot falls back to the base pose."""
    out = []
    for stance, state in STATES:
        hits = [x["path"] for x in man if x["skeleton"] == skeleton and "neutral" in short(x["path"]).lower()
                and stance in short(x["path"]).lower() and state in short(x["path"]).lower()]
        hits.sort(key=len)
        out.append([hits[0], 0.0] if hits else None)
    if not out[0]:
        out[0] = list(base)
    return out


IDLE_FROM = ("_Move", "_Walk", "_Run")


def idle_sibling(man, skeleton, path):
    """GASPALS pairs each overlay's moving pose with an idle one (Pose_Rifle_Stand_Aim_Move / _Idle): the clip of the
    same skeleton whose name has _Idle where this one has _Move / _Walk / _Run, or None."""
    name = short(path)
    for tag in IDLE_FROM:
        if tag in name:
            want = name.replace(tag, "_Idle")
            hit = next((x["path"] for x in man if x["skeleton"] == skeleton and short(x["path"]) == want), None)
            if hit:
                return hit
    return None


def short(path):
    return path.rsplit("/", 1)[-1].split(".")[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("intake")
    ap.add_argument("skeleton")
    ap.add_argument("--folder", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--pose", action="append", default=[], help="<AnimSequence object path>@<time s>")
    ap.add_argument("--base", help="<AnimSequence object path>@<time s>: the neutral pose the locomotion delta is measured from")
    ap.add_argument("--sets", action="store_true", help="overlay sets as GASPALS lays them out (overlay_sets.py): every pose "
                    "they name is processed and the sets' tables are written ('sets')")
    ap.add_argument("--no-idle", action="store_true", help="do not pair overlays with their _Idle variants")
    ap.add_argument("--url", default="http://127.0.0.1:8000/mcp")
    a = ap.parse_args()
    if not a.folder.startswith("/Game/_AnimBuild/"):
        sys.exit("NOT DONE: builds go under /Game/_AnimBuild/ only")
    prof = next(p for p in json.load(open(os.path.join(a.intake, "profiles.json"), encoding="utf-8"))["profiles"]
                if p["path"] == a.skeleton)
    man = json.load(open(os.path.join(a.intake, "manifest.json"), encoding="utf-8"))["anims"]
    layout = layering.parts_from_profile(prof)
    poses = []
    sets = []
    if a.sets:
        # styles (OverlayBase, under a Bases folder) are not overlay sets: they ride on every set as an additive
        named = {overlay_sets.short(x["path"]): x["path"] for x in man if x["skeleton"] == a.skeleton
                 and any(c.startswith("Layering_") for c in x.get("curves", [])) and overlay_sets.STYLE_DIR not in x["path"]}
        sets = overlay_sets.sets_from(named)
        all_paths = [x["path"] for x in man if x["skeleton"] == a.skeleton]
        sweeps = overlay_sets.sweeps_from(all_paths)
        for s_ in sets:
            s_["sweep"] = sweeps.get(s_["name"], [None, None])
        used = sorted({n for s in sets for n in s["table"].values()})
        poses = [(named[n], 0.0) for n in used]
        a.no_idle = True  # a set names its idle poses itself
    for spec in a.pose:
        path, _, t = spec.partition("@")
        poses.append((path, float(t or 0.0)))
    if not poses:
        poses = [(x["path"], 0.0) for x in man if x["skeleton"] == a.skeleton
                 and any(c.startswith("Layering_") for c in x.get("curves", []))]
        # an idle variant rides with its moving pose, not as an overlay of its own
        idles = {idle_sibling(man, a.skeleton, p) for p, _ in poses}
        poses = [(p, t) for p, t in poses if p not in idles]
    if not poses:
        sys.exit("NOT DONE: no overlay poses (none given with --pose, no clip with Layering_* curves)")
    base = None
    if a.base:
        bp, _, bt = a.base.partition("@")
        base = (bp, float(bt or 0.0))
    else:
        base = pick_base(man, a.skeleton)
    if not base:
        sys.exit("NOT DONE: no base pose (no standing idle in the manifest; give --base)")
    bones = sorted({b for p in layout["parts"] for b in p.get("chain", [])} | {x["hand"] for x in layout["hands"]}
                   | set(layout["aim_bones"]) | {prof["pelvis"]})
    base_poses = pick_base_poses(man, a.skeleton, base)
    idle_of = {}
    for path, t in ([] if a.no_idle else poses):
        sib = idle_sibling(man, a.skeleton, path)
        if sib:
            idle_of[path] = (sib, t)
    sample = poses + list(idle_of.values()) + [base] + [tuple(base_poses[0])]
    ed = Editor(a.url)
    code = open(os.path.join(HERE, "overlay_editor.py"), encoding="utf-8").read()
    got = ed.run(f"PARAMS = {json.dumps({'poses': [list(p) for p in sample], 'bones': bones})}\nMODE = 'sample'\n" + code)
    bs = got[base[0]]
    if "error" in bs:
        sys.exit(f"NOT DONE: base pose {base[0]}: {bs['error']}")
    # an idle variant's inferred layering is measured against the idle base
    bs_idle = got.get(base_poses[0][0], bs)
    out, writes, scores = [], [], []

    def one(path, t, against):
        g = got[path]
        if "error" in g:
            print(f"skip {path}: {g['error']}")
            return None
        inferred = layering.infer_defaults(layout, prof, g["bones"], against)
        entry = {"name": short(path), "source": path, "time": t, "pose": g["bones"], "curve_values": g["curves"]}
        if any(c.startswith("Layering_") for c in g["curves"]):
            authored = layering.from_curves(layout, g["curves"])
            hit, tot, rows = layering.agreement(inferred, authored)
            scores.append((hit, tot))
            entry.update({"anim": path, "curves": "authored", "defaults": authored, "inferred": inferred,
                          "agreement": f"{hit}/{tot}", "disagree": rows})
        else:
            curves = {}
            for p in layout["parts"]:
                w, ad, ls = inferred["parts"][p["name"]]
                curves[layering.CURVE["weight"].format(p["name"])] = w
                curves[layering.CURVE["add"].format(p["name"])] = ad
                if p["ls"]:
                    curves[layering.CURVE["ls"].format(p["name"])] = ls
            for s, v in inferred["hands"].items():
                curves[layering.HAND_CURVE.format(s)] = v
            for s, v in inferred["hand_ik"].items():
                curves[layering.IK_CURVE.format(s)] = v
            curves[layering.AIM_CURVE] = 1.0
            writes.append([path, t, curves, short(path)])
            entry.update({"curves": "inferred", "defaults": inferred})
        return entry

    for path, t in poses:
        entry = one(path, t, bs["bones"])
        if not entry:
            continue
        if path in idle_of:
            entry["idle"] = one(*idle_of[path], bs_idle.get("bones", bs["bones"]))
        out.append(entry)
    if writes:
        made = ed.run(f"PARAMS = {json.dumps({'writes': writes, 'folder': a.folder, 'name': a.name})}\nMODE = 'write'\n" + code,
                      may_write=(a.folder,))
        for e in out + [x["idle"] for x in out if x.get("idle")]:
            if e["curves"] == "inferred":
                e["anim"] = made[e["name"]]
    res = {"skeleton": a.skeleton, "base": list(base), "base_poses": base_poses, "base_pose": bs["bones"], "layout": layout,
           "sets": sets,
           "styles": overlay_sets.styles_from([x["path"] for x in man if x["skeleton"] == a.skeleton]) if a.sets else [],
           "neutral": overlay_sets.neutral_from([x["path"] for x in man if x["skeleton"] == a.skeleton]) if a.sets else [],
           "overlays": out}
    dst = os.path.join(a.intake, f"overlays_{a.name}.json")
    json.dump(res, open(dst, "w", encoding="utf-8"), indent=1)
    for (stance, state), bp in zip(STATES, base_poses):
        print(f"base {stance} {state}: {short(bp[0]) if bp else '- (falls back to stand)'}")
    for e in out:
        print(f"{e['name']}: {e['curves']}" + (f", inference agrees {e['agreement']}" if "agreement" in e else "")
              + (f"; idle {e['idle']['name']}: {e['idle']['curves']}" if e.get("idle") else "; no idle variant"))
        for w in e["defaults"].get("why", [])[:6]:
            print("   ", w)
    if scores:
        h, t = sum(x for x, _ in scores), sum(y for _, y in scores)
        print(f"inference vs authored curves: {h}/{t} weights within 0.25 ({100 * h / max(1, t):.0f} %)")
    print(f"wrote {dst}")
    print("OVERLAYS RESULT", "DONE" if out else "NOT DONE")


if __name__ == "__main__":
    main()
