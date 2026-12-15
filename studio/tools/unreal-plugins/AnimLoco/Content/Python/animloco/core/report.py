"""Stage B output: per skeleton, what the pack covers for each L3 choice and each requested capability.
Observations, not a verdict on the design: the user decides the architecture (stage C).

python report.py <profiles.json> <manifest.json> <out.md> [--need jump,roll,slide,combat]
"""
import json, sys
from collections import Counter

DIR4 = ["F", "B", "L", "R"]

# L3 choices (anim-architecture-method.md §2): (what, required?, test)
L3 = {
    "motion_matching": [
        ("idle", True, lambda c: c.has("idle")),
        ("walk loops F/B/L/R", True, lambda c: all(c.has("loop", "walk", d) for d in DIR4)),
        ("run loops F/B/L/R", True, lambda c: all(c.has("loop", "run", d) for d in DIR4)),
        ("starts (forward at least)", True, lambda c: c.has("start", d="F") or c.has("start")),
        ("stops", True, lambda c: c.has("stop")),
        ("pivots", False, lambda c: c.has("pivot")),
        ("turn in place", False, lambda c: c.has("turn_in_place")),
        ("diagonal loops", False, lambda c: any(c.has("loop", d=d) for d in ("FL", "FR", "BL", "BR"))),
        ("sprint loop", False, lambda c: c.has("loop", "sprint")),
        ("path clips (turning while moving, GASP's main MM data)", False, lambda c: c.has("path")),
    ],
    "state_machine": [
        ("idle", True, lambda c: c.has("idle")),
        ("one moving loop", True, lambda c: c.has("loop")),
        ("walk + run loops forward", False, lambda c: c.has("loop", "walk", "F") and c.has("loop", "run", "F")),
        ("strafe loops B/L/R", False, lambda c: all(c.has("loop", d=d) for d in ("B", "L", "R"))),
        ("starts / stops", False, lambda c: c.has("start") and c.has("stop")),
    ],
    "procedural_locomotor": [
        ("legs found in the rig", True, lambda c: c.legs > 0),
        ("idle (optional base pose)", False, lambda c: c.has("idle")),
    ],
}
CAPS = {
    "jump": [("take-off or jump", True, lambda c: c.has("jump_start") or c.has("jump")),
             ("fall loop", False, lambda c: c.has("fall_loop")), ("land", True, lambda c: c.has("land"))],
    "roll": [("roll", True, lambda c: c.has("roll"))],
    "slide": [("slide", True, lambda c: c.has("slide"))],
    "combat": [("attack", True, lambda c: c.has("attack")), ("hit react", True, lambda c: c.has("hit_react")),
               ("dodge", False, lambda c: c.has("dodge")), ("block", False, lambda c: c.has("block")),
               ("death", False, lambda c: c.has("death"))],
    "traversal": [("mantle / vault / climb", True, lambda c: c.has("traversal"))],
    "crouch": [("crouch idle or loop", True, lambda c: any(a["stance"] == "crouch" for a in c.anims))],
}


class Cov:
    def __init__(self, anims, prof):
        self.anims = anims
        self.legs = prof.get("counts", {}).get("leg", 0)

    def has(self, role, gait=None, d=None):
        return any(a["role"] == role and (gait is None or a["gait"] == gait) and (d is None or a["direction"] == d)
                   for a in self.anims)


def check(rows, cov):
    res = [(what, req, bool(test(cov))) for what, req, test in rows]
    missing_req = [w for w, r, ok in res if r and not ok]
    return res, missing_req


def coverage(manifest: dict, profs: dict, need: list[str] | None = None) -> dict:
    """Programmatic L3 & capability coverage dictionary used by AnimLoco toolsets."""
    need = need or []
    anims = manifest.get("anims") or manifest.get("clips") or []
    prof = next(iter(profs.values())) if profs else {}
    cov = Cov(anims, prof)
    l3_verdicts = {}
    usable_l3 = []
    for name, rows in L3.items():
        res, miss = check(rows, cov)
        l3_verdicts[name] = {
            "usable": len(miss) == 0,
            "missing_required": miss,
            "checks": [{"item": w, "required": r, "present": ok} for w, r, ok in res],
        }
        if not miss:
            usable_l3.append(name)
    cap_verdicts = {}
    for cap in need:
        if cap in CAPS:
            res, miss = check(CAPS[cap], cov)
            cap_verdicts[cap] = {
                "usable": len(miss) == 0,
                "missing_required": miss,
                "checks": [{"item": w, "required": r, "present": ok} for w, r, ok in res],
            }
    roles = Counter((x.get("capability"), x.get("role")) for x in anims)
    return {
        "usable_l3": usable_l3,
        "l3_matrix": l3_verdicts,
        "capabilities": cap_verdicts,
        "role_counts": {f"{c}/{r}": n for (c, r), n in sorted(roles.items())},
    }


def main():
    a = sys.argv[1:]
    need = []
    if "--need" in a:
        i = a.index("--need")
        need = [x for x in a[i + 1].split(",") if x]
        a = a[:i] + a[i + 2:]
    profs = json.load(open(a[0], encoding="utf-8"))["profiles"]
    man = json.load(open(a[1], encoding="utf-8"))
    L = ["# Asset intake report", ""]
    summary = []
    for p in profs:
        anims = [x for x in man["anims"] if x["skeleton"] == p["path"]]
        L += [f"## {p['path']}", ""]
        if "error" in p:
            L += [f"Not profiled: {p['error']}", ""]
            summary.append((p["path"], "NOT PROFILED"))
            continue
        L += [f"- height {p['height']} cm, pelvis `{p['pelvis']}`, head `{p['head']}`, forward {p['forward']}",
              "- chains: " + ", ".join(f"{k} {v}" for k, v in sorted(p["counts"].items())),
              "- foot sets: " + "; ".join(f"{fs['feet']} @ {fs['phase_offset']}" for fs in p["foot_sets"])]
        L += [f"- note: {n}" for n in p["notes"]]
        L += ["", f"**{len(anims)} animations**", ""]
        if not anims:
            summary.append((p["path"], "rig only"))
            continue
        roles = Counter((x["capability"], x["role"]) for x in anims)
        L += ["| capability | role | count |", "|---|---|---|"]
        L += [f"| {c} | {r} | {n} |" for (c, r), n in sorted(roles.items())]
        loco = Counter((x["gait"] or "-", x["direction"] or "-") for x in anims if x["role"] == "loop")
        if loco:
            L += ["", "Moving loops by gait × direction: " + ", ".join(f"{g}/{d} {n}" for (g, d), n in sorted(loco.items()))]
        cov = Cov(anims, p)
        L += ["", "| L3 choice | requirement | needed | present |", "|---|---|---|---|"]
        usable = []
        for name, rows in L3.items():
            res, miss = check(rows, cov)
            L += [f"| {name} | {w} | {'yes' if r else 'nice to have'} | {'✔' if ok else '✘'} |" for w, r, ok in res]
            if not miss:
                usable.append(name)
        for cap in need:
            if cap not in CAPS:
                L += [f"| {cap} | (no rule for this capability) | — | ? |"]
                continue
            res, miss = check(CAPS[cap], cov)
            L += [f"| capability: {cap} | {w} | {'yes' if r else 'nice to have'} | {'✔' if ok else '✘'} |" for w, r, ok in res]
            if miss:
                usable.append(f"missing {cap}: {', '.join(miss)}")
        flagged = [x for x in anims if x["flags"]]
        unknown = [x for x in anims if x["role"] == "unknown"]
        L += ["", f"L3 choices whose required rows are all present: {', '.join(u for u in usable if not u.startswith('missing')) or 'none'}"]
        L += [f"- {u}" for u in usable if u.startswith("missing")]
        if flagged:
            L += ["", f"### {len(flagged)} clips where name and motion disagree, or that need a look", ""]
            L += [f"- `{x['path'].rsplit('.', 1)[-1]}` — {'; '.join(x['flags'])}" for x in flagged[:60]]
            if len(flagged) > 60:
                L += [f"- … {len(flagged) - 60} more in the manifest"]
        if unknown:
            L += ["", f"### {len(unknown)} clips with no label", ""]
            L += [f"- `{x['path'].rsplit('.', 1)[-1]}`" for x in unknown[:40]]
        L += [""]
        summary.append((p["path"], f"{len(anims)} anims; usable L3: {', '.join(u for u in usable if not u.startswith('missing')) or 'none'}"))
    if man.get("errors"):
        L += ["## Read errors", ""] + [f"- {e}" for e in man["errors"][:100]]
    open(a[2], "w", encoding="utf-8").write("\n".join(L))
    for s in summary:
        print(*s, sep="  ->  ")


if __name__ == "__main__":
    main()
