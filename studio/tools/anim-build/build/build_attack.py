"""Stage D, L5 actions: attacks as AnimMontages on the ABP's DefaultSlot. A montage owns the displacement while it
plays (its root motion drives the capsule: the ABP's RootMotionFromMontagesOnly), motion matching takes over again
when it blends out.

python build_attack.py <intake_dir> <skeleton path> --folder /Game/_AnimBuild/<N> --name <N> [--clip <AnimSequence path> ...]

Without --clip it picks two attacker clips that end on their feet: the one that travels least (an attack in place) and the
one that travels most (a lunge / tackle: root motion moves the capsule). Receiving halves of paired interactions and
clips with root motion disabled are skipped. Writes manifest-side nothing; prints the montages as JSON and one line:
ATTACK RESULT DONE | NOT DONE
"""
import argparse, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from mcp_client import Editor  # noqa: E402

BLEND_IN, BLEND_OUT = 0.2, 0.25  # s; UE's montage defaults are 0.25 / 0.25


def pick(manifest, skeleton):
    # an attack that hands back to locomotion has to end on its feet: GASP's ragdoll_tackle_* end lying, and
    # blending one out to a walk spun the pelvis ~175 degrees in 0.25 s
    cands = [a for a in manifest if a["skeleton"] == skeleton and a["capability"] == "combat" and a["role"] == "attack"
             and a["features"]["root_motion"] is not False and a["features"].get("ends_standing") is not False]
    if not cands:
        return []
    still = min(cands, key=lambda a: (a["features"]["net_travel"], a["features"]["length"]))
    far = max(cands, key=lambda a: a["features"]["net_travel"])
    return [still["path"]] + ([far["path"]] if far is not still else [])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("intake")
    ap.add_argument("skeleton")
    ap.add_argument("--folder", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--clip", action="append", default=[])
    ap.add_argument("--url", default="http://127.0.0.1:8000/mcp")
    a = ap.parse_args()
    if not a.folder.startswith("/Game/_AnimBuild/"):
        sys.exit("NOT DONE: builds go under /Game/_AnimBuild/ only")
    man = json.load(open(os.path.join(a.intake, "manifest.json"), encoding="utf-8"))["anims"]
    clips = a.clip or pick(man, a.skeleton)
    if not clips:
        print("ATTACK RESULT NOT DONE: no attacker clip in the intake")
        return
    # foot placement plants from the pack's per-foot contact curves (build_mm.py): an action clip without them blends
    # their values to 0 in and out of the montage, feet plant at the wrong moments and spring back at 6-7 m/s. Such
    # clips get a copy with the curves computed from their own foot motion.
    prof = next(p for p in json.load(open(os.path.join(a.intake, "profiles.json"), encoding="utf-8"))["profiles"]
                if p["path"] == a.skeleton)
    curves = {c for x in man if x["skeleton"] == a.skeleton for c in x.get("curves", [])}
    contact = {}
    for f in [f for fs in prof["foot_sets"] for f in fs["feet"]]:
        side = "l" if f.lower().endswith(("_l", "l")) else "r"
        name = next((c for c in sorted(curves) if "contact" in c.lower() and c.lower().endswith("_" + side)), None)
        if name:
            contact[f] = name
    params = {"folder": a.folder, "name": a.name, "clips": clips, "slot": "DefaultSlot",
              "blend_in": BLEND_IN, "blend_out": BLEND_OUT, "contact_curves": contact}
    res = Editor(a.url).run(f"PARAMS = {json.dumps(params)}\n" + open(os.path.join(HERE, "montage_editor.py"), encoding="utf-8").read(),
                            may_write=(a.folder,))
    res["blend_in"], res["blend_out"] = BLEND_IN, BLEND_OUT
    # pie_test.py --attack reads this
    json.dump(res, open(os.path.join(a.intake, f"attack_{a.name}.json"), "w", encoding="utf-8"), indent=1)
    print(json.dumps(res, indent=1))
    print("ATTACK RESULT", "DONE" if res["montages"] and all(m["length"] > 0 for m in res["montages"]) else "NOT DONE")


if __name__ == "__main__":
    main()
