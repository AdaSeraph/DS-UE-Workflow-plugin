"""Stage D, motion-matching branch, data layer: a PoseSearch schema from the rig profile and one database per
clip group from the intake manifest, indexed. Optionally compares each database with a reference one (same
group name under --reference, e.g. GASP's PSD_Dense_<group>) by asset membership.

python build_posesearch.py <intake_dir> <skeleton path> --folder /Game/_AnimBuild/<N> --name <N>
                           [--reference <prefix> | --reference "Neutral=<prefix>,Relaxed=<prefix>"]  (per detected style)
Prints one line: POSESEARCH RESULT DONE | PARTLY DONE | NOT DONE
"""
import argparse, json, os, re, sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from mcp_client import Editor  # noqa: E402

# path clips (direction changes while moving) go with pivots, as in GASP's databases; straight loops stay Loops
ROLE_GROUP = {"loop": "Loops", "path": "Pivots", "start": "Starts", "stop": "Stops", "pivot": "Pivots",
              "idle": "Idles", "turn_in_place": "TurnInPlace"}
# trajectory samples (offset s, flags, weight): the motion-matching default measured on GASP's PSS_Default.
# flags: 32 PositionXY | 144 FacingXY+VelocityXY | 160 FacingXY+PositionXY | 176 FacingXY+PositionXY+VelocityXY | 4 VelocityDirection
TRAJECTORY = [(-0.05, 32, 0.3), (0.0, 144, 1.0), (0.35, 160, 1.0), (0.7, 176, 1.0), (1.0, 4, 1.5)]
WEIGHTS = {"foot_position": 1.0, "foot_velocity": 0.3, "pelvis_heading": 0.1}
SLIDE_LEAD = 0.2  # s of a slide entry kept before its pelvis drop


def jump_group(a, stance):
    """GASP's L5 jump data (PSD_Dense_Jumps / _Jumps_Far / Stand_<gait>_Lands_<weight>): takeoffs and the fall loop in
    one database searched while in the air (sprint takeoffs apart, they cover far jumps); landings by the gait they
    land into and by weight, searched on the frames after touching down."""
    if a["role"] in ("jump_start", "jump", "fall_loop"):
        return f"{stance}_Jumps_Far" if a["gait"] == "sprint" else f"{stance}_Jumps"
    if a["role"] == "land":
        weight = "Heavy" if re.search(r"heavy|stumble", a["path"].rsplit("/", 1)[-1], re.I) else "Light"
        return f"{stance}_{(a['gait'] or 'idle').capitalize()}_Lands_{weight}"
    return None


SLIDE_PHASE_WORDS = {"into", "in", "enter", "start", "loop", "cycle", "trans", "out", "exit", "end"}


def slide_family(path):
    """The slide pose a clip ends in: the name token after "Slide" (GASP: FootOut / KneesOut), for a pose switch the
    token after "trans" (trans_KneesOut ends knees out). None when the names carry no pose."""
    toks = path.rsplit(".", 1)[-1].split("_")
    low = [t.lower() for t in toks]
    for key in ("trans", "slide"):
        if key in low and low.index(key) + 1 < len(toks) and low[low.index(key) + 1] not in SLIDE_PHASE_WORDS:
            return toks[low.index(key) + 1]
    return None


def slide_group(a, stance):
    """GASP's L5 slide data (PSD_Relaxed_Slide_<pose> / _Slide_FeetOut_ExitTo<target>): one database per slide pose
    (its drops in, its loop and the switch into it from the other pose: GASP never blends one pose's loop into the
    other's, the leg sweeps through the pelvis), searched while sliding; the exits by what they rise into (idle or a
    gait, standing or crouched), searched on the frames after the slide ends."""
    if a["role"] in ("slide_start", "slide_loop", "slide_trans"):
        fam = slide_family(a["path"])
        return f"{stance}_Slide_{fam}" if fam else f"{stance}_Slide"
    if a["role"] == "slide_exit":
        moving = a["gait"] or ("Moving" if a["features"]["speed_end"] > 0.25 * max(a["features"]["speed_start"], 1) else "Idle")
        return f"{stance}_Slide_Exit_{moving.capitalize()}"
    return None


def groups_from(manifest, skeleton):
    g = defaultdict(list)
    for a in manifest:
        stance = (a["style"] + "_" if a.get("style") else "") + (a["stance"] or "stand").capitalize()
        if a["skeleton"] == skeleton and a["capability"] == "jump" and jump_group(a, stance):
            g[jump_group(a, stance)].append(a["path"])
            continue
        if a["skeleton"] == skeleton and a["capability"] == "slide" and slide_group(a, stance):
            g[slide_group(a, stance)].append(a["path"])
            continue
        if a["skeleton"] != skeleton or a["capability"] != "locomotion" or a["role"] not in ROLE_GROUP:
            continue
        role = ROLE_GROUP[a["role"]]
        if role in ("Idles", "TurnInPlace"):
            key = f"{stance}_{role}"
        elif a["gait"]:
            key = f"{stance}_{a['gait'].capitalize()}_{role}"
        else:
            continue
        g[key].append(a["path"])
    # GASP lets a jump database reselect the clip it is playing (the fall loop continues itself), not any other; its
    # slide databases do not either (reselected, a slide entry went back to its run-up mid-slide)
    out = [{"name": k, "anims": sorted(v), "disable_reselection": "_Jumps" not in k} for k, v in sorted(g.items())]
    # a slide entry is sampled from just before its drop: its run-up is running, which locomotion covers, and searched
    # in the slide database it started the slide standing (GASP's Into_*: 0.6-0.8 s of run-up)
    by_path = {a["path"]: a for a in manifest}
    for grp in out:
        if re.search(r"_Slide(_[A-Za-z]+)?$", grp["name"]) and "_Exit_" not in grp["name"]:
            # (min, max): PoseSearch reads (0, 0) as the whole clip but caps any other max, so the length goes in
            grp["ranges"] = {p: [round(max(0.0, by_path[p]["features"]["pelvis_drop_t"] - SLIDE_LEAD), 3),
                                 by_path[p]["features"]["length"]] for p in grp["anims"]
                             if by_path[p]["role"] == "slide_start" and by_path[p]["features"].get("pelvis_drop_t")}
    return out


def heading_axis(forward):
    ax = max(range(3), key=lambda i: abs(forward[i]))
    return "XYZ"[ax]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("intake")
    ap.add_argument("skeleton")
    ap.add_argument("--folder", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--reference")
    ap.add_argument("--combine", action="append", default=[], help="also build <prefix>_Locomotion, e.g. Neutral_Stand")
    ap.add_argument("--url", default="http://127.0.0.1:8011/mcp")
    a = ap.parse_args()
    if not a.folder.startswith("/Game/_AnimBuild/"):
        sys.exit("NOT DONE: builds go under /Game/_AnimBuild/ only")
    prof = next(p for p in json.load(open(os.path.join(a.intake, "profiles.json"), encoding="utf-8"))["profiles"]
                if p["path"] == a.skeleton)
    man = json.load(open(os.path.join(a.intake, "manifest.json"), encoding="utf-8"))["anims"]
    groups = groups_from(man, a.skeleton)
    for prefix in a.combine:
        # one database holding every group under the prefix: what a motion-matching node with a single Database
        # property searches when no Chooser switches databases
        union = sorted({x for g in groups if g["name"].startswith(prefix + "_") for x in g["anims"]})
        if union:
            groups.append({"name": f"{prefix}_Locomotion", "anims": union})
    feet = [f for fs in prof["foot_sets"] for f in fs["feet"]]
    params = {"folder": a.folder, "name": a.name, "skeleton": a.skeleton.split(".")[0], "sample_rate": 30,
              "trajectory": TRAJECTORY, "weights": WEIGHTS, "feet": feet, "pelvis": prof["pelvis"],
              "heading_axis": heading_axis(prof["forward"]), "groups": groups}
    ed = Editor(a.url)
    res = ed.run(f"PARAMS = {json.dumps(params)}\n" + open(os.path.join(HERE, "posesearch_editor.py"), encoding="utf-8").read(),
                 may_write=(a.folder,))
    lines = [f"# PoseSearch built from the intake: {a.name}", ""] + [f"- {s}" for s in res["steps"]] + [""]
    ok_idx = [d for d in res["databases"] if d["poses"] and d["poses"] > 0]
    ref_rows = []
    if a.reference:
        refmap = dict(x.split("=", 1) for x in a.reference.split(",")) if "=" in a.reference else {"": a.reference}

        def ref_name(group):
            style, _, rest = group.partition("_")
            return f"{refmap[style]}{rest}" if style in refmap else (f"{refmap['']}{group}" if "" in refmap else None)

        names = [n for n in (ref_name(d["group"]) for d in res["databases"]) if n]
        code = ("import unreal, json\nL = unreal.AnimBuildPoseSearchLibrary\nout = {}\n"
                f"for p in {json.dumps(names)}:\n"
                "    d = unreal.load_asset(p) if unreal.EditorAssetLibrary.does_asset_exist(p) else None\n"
                "    out[p] = [l.split('|')[0] for l in L.describe_database_animations(d)] if d else None\n"
                "print(json.dumps(out))")
        ref = ed.run(code)
        mine = {d["group"]: set(g["anims"]) for d, g in zip(res["databases"], groups)}
        lines += ["| group | built: clips / poses | reference clips | recall | precision | extra clips by style token |",
                  "|---|---|---|---|---|---|"]
        for d in res["databases"]:
            r = ref.get(ref_name(d["group"])) if ref_name(d["group"]) else None
            ours = mine[d["group"]]
            if r is None:
                lines.append(f"| {d['group']} | {d['anims']} / {d['poses']} | (no reference) | | | |")
                continue
            r = set(r)
            hit = ours & r
            extra = Counter((re.findall(r"\.M_([A-Za-z]+)_", x) or ["?"])[0] for x in ours - r)
            rec, prec = len(hit) / max(1, len(r)), len(hit) / max(1, len(ours))
            ref_rows.append((d["group"], rec, prec))
            lines.append(f"| {d['group']} | {d['anims']} / {d['poses']} | {len(r)} | {rec:.0%} | {prec:.0%} | "
                         f"{dict(extra) or '-'} |")
    else:
        lines += ["| group | clips | poses |", "|---|---|---|"] + [f"| {d['group']} | {d['anims']} | {d['poses']} |"
                                                                for d in res["databases"]]
    text = "\n".join(lines)
    open(os.path.join(a.intake, f"posesearch_{a.name}.md"), "w", encoding="utf-8").write(text)
    json.dump({"params": params, "result": res, "reference": ref_rows},
              open(os.path.join(a.intake, f"posesearch_{a.name}.json"), "w"), indent=1)
    print(text)
    state = "NOT DONE" if not ok_idx else ("DONE" if len(ok_idx) == len(res["databases"]) else "PARTLY DONE")
    print(f"\n{len(ok_idx)}/{len(res['databases'])} databases indexed")
    print("POSESEARCH RESULT", state)


if __name__ == "__main__":
    main()
