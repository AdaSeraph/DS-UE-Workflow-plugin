"""Stage C draft: per skeleton, a choice for each layer (anim-architecture-method.md §2) with the reason
read from the intake. A draft for the user to sign off, not a decision: every row says what it rests on.

python decide.py <intake_dir> [--network] [--need jump,roll,...]  -> <intake_dir>/decision.json, decision.md
"""
import json, os, sys
from collections import Counter

DIR4 = ("F", "B", "L", "R")


def decide(prof, anims, network, need):
    if "error" in prof:
        return {"skeleton": prof["path"], "error": prof["error"]}
    roles = Counter(a["role"] for a in anims)
    moving = [a for a in anims if a["capability"] == "locomotion" and a["role"] in ("loop", "path", "start", "stop", "pivot")]
    gaits = Counter(a["gait"] for a in moving if a["gait"])
    dirs = {a["direction"] for a in moving if a["direction"]}
    legs = prof["counts"].get("leg", 0)
    rows = []

    # L2 displacement ownership
    rows.append(("L2", "Mover" if network else "CharacterMovementComponent",
                 "network prediction requested" if network else "no network requirement given; CMC is the simpler owner"))

    # L3 pose selection
    mm_ready = (roles["idle"] and len(moving) >= 40 and roles["start"] and roles["stop"]
                and (set(DIR4) <= dirs or roles["path"] >= 10))
    sm_ready = roles["idle"] and (roles["loop"] or roles["path"])
    if not moving and legs:
        l3 = ("procedural_locomotor", f"no moving clips; {legs} legs found -> Locomotor foot sets "
              f"{[fs['feet'] for fs in prof['foot_sets']]}, pelvis {prof['pelvis']}")
    elif mm_ready:
        l3 = ("motion_matching", f"{len(moving)} moving clips, gaits {dict(gaits)}, directions {sorted(dirs)}, "
              f"starts {roles['start']}, stops {roles['stop']}, pivots {roles['pivot']}")
    elif sm_ready:
        l3 = ("state_machine", f"{len(moving)} moving clips: below the motion-matching bar (idle + starts + stops + "
              f"4 directions or paths); gaits {dict(gaits)}")
    else:
        l3 = ("none", "no idle or no moving clip, and no legs to step procedurally")
    rows.append(("L3",) + l3)

    # L4 post-process
    l4 = []
    if l3[0] == "procedural_locomotor":
        l4.append(f"PBIK: root {prof['pelvis']}, effectors pelvis + {sum(len(fs['feet']) for fs in prof['foot_sets'])} feet")
    else:
        if legs:
            l4 += [f"Stride + Orientation warping ({legs} legs)", "Foot placement"]
        if prof["counts"].get("arm"):
            l4.append("Layered blend per body chain (overlay), legs and pelvis weight 0 by default")
    rows.append(("L4", "; ".join(l4) or "none", "from the chains the rig has"))

    # L5 actions
    for cap in need:
        have = [a for a in anims if a["capability"] == cap]
        rows.append(("L5", f"{cap}: {'montages from ' + str(len(have)) + ' clips' if have else 'MISSING'}",
                     "requested capability" + ("" if have else " with no clip in the pack")))
    return {"skeleton": prof["path"], "rows": [{"layer": r[0], "choice": r[1], "because": r[2]} for r in rows]}


def main():
    a = sys.argv[1:]
    d = a[0]
    network = "--network" in a
    need = a[a.index("--need") + 1].split(",") if "--need" in a else []
    profs = json.load(open(os.path.join(d, "profiles.json"), encoding="utf-8"))["profiles"]
    man = json.load(open(os.path.join(d, "manifest.json"), encoding="utf-8"))["anims"]
    out = [decide(p, [x for x in man if x["skeleton"] == p["path"]], network, need) for p in profs]
    json.dump({"decisions": out}, open(os.path.join(d, "decision.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    L = ["# Stage C draft — sign off before building", ""]
    for o in out:
        L += [f"## {o['skeleton']}", ""]
        if "error" in o:
            L += [o["error"], ""]
            continue
        L += ["| layer | choice | because |", "|---|---|---|"] + [f"| {r['layer']} | {r['choice']} | {r['because']} |" for r in o["rows"]] + [""]
    open(os.path.join(d, "decision.md"), "w", encoding="utf-8").write("\n".join(L))
    for o in out:
        print(o["skeleton"], "->", next((r["choice"] for r in o.get("rows", []) if r["layer"] == "L3"), o.get("error")))


if __name__ == "__main__":
    main()
