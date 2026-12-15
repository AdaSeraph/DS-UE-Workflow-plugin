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
# GASP's PSS_Default trajectory channel weight (read 2026-11-17). Set it explicitly: the 5.8 channel's constructor
# defaults it to 7, and with 7 the search chased every small trajectory change (a view drifting +-12 deg switched
# Run_Loop_F / F_L_20 / F_R_20 every 0.3-0.5 s: the legs crossfaded over and over, hand test 2026-11-17)
TRAJECTORY_WEIGHT = 1.0
# GASPALS' four schemas (PSS_Default / _Idle / _Stop / _Jump, read 2026-11-19), feet = [left, right]:
# trajectory weight and samples (offset s, flags, weight), then the pose channels. Every database normalized together.
GASP_SCHEMAS = {
    "Default": {"traj_weight": 1.0, "samples": [(-0.05, 32, 0.3), (0.0, 144, 1.0), (0.35, 160, 1.0), (0.7, 176, 1.0), (1.0, 4, 1.5)],
                "channels": [("position", 0, 1, 1.0, "NONE"), ("velocity", 0, None, 0.3, "NONE"), ("velocity", 1, None, 0.3, "NONE"),
                             ("heading", "pelvis", None, 0.1, "STRIP_Z")]},
    "Idle": {"traj_weight": 1.0, "samples": [(-0.05, 32, 0.3), (0.0, 144, 1.0), (0.35, 160, 1.0), (0.7, 176, 1.0)],
             "channels": [("position", 0, 1, 1.0, "NONE"), ("velocity", 0, None, 0.3, "NONE"), ("velocity", 1, None, 0.3, "NONE"),
                          ("pose", None, None, 1.0, "NONE")]},
    "Stop": {"traj_weight": 5.0, "samples": [(-0.05, 32, 0.3), (0.0, 148, 2.0), (0.35, 160, 1.0), (0.7, 176, 1.0)],
             "channels": [("position", 0, 1, 1.0, "NONE"), ("velocity", 0, None, 0.3, "NONE"), ("velocity", 1, None, 0.3, "NONE"),
                          ("heading", "pelvis", None, 0.3, "STRIP_Z")]},
    "Jump": {"traj_weight": 10.0, "samples": [(-0.2, 2, 0.25), (0.0, 12, 1.0), (0.2, 7, 1.0), (0.5, 7, 1.0)],
             "channels": [("position", 0, 1, 1.0, "NONE"), ("velocity", 0, 1, 2.0, "NONE"), ("velocity", 0, None, 0.3, "NONE"),
                          ("velocity", 1, None, 0.3, "STRIP_XY"), ("heading", "pelvis", None, 0.3, "STRIP_Z")]},
}


# GASPALS' normalization set (PSN_Dense_All, read 2026-11-19): the databases normalized together. The others (heavy
# and sprint landings, far jumps, a combined locomotion database) are normalized alone, as there; in the set, the
# 527-clip combined database (arcs, strafes) rescaled every feature and the circling sprint took Sprint_Loop_FR where
# GASPALS keeps Sprint_Loop_F (2026-11-19)
GASP_NORMALIZED = {
    "Crouch_Idles", "Crouch_TurnInPlace", "Crouch_Walk_Loops", "Crouch_Walk_Pivots", "Crouch_Walk_Starts", "Crouch_Walk_Stops",
    "Stand_Jumps", "Stand_Idle_Lands_Light", "Stand_Idles", "Stand_Run_Lands_Light", "Stand_Walk_Lands_Light", "Stand_TurnInPlace",
    "Stand_Run_FromTraversal",
} | {f"Stand_{gait}_{kind}" for gait in ("Walk", "Run", "Sprint") for kind in ("Loops", "Pivots", "Starts", "Stops")}


def gasp_db_settings(group):
    """GASPALS' PSD_Dense_* schema and cost biases by database name (continuing pose, base, looping)."""
    g = group.split("_", 1)[1] if "_" in group else group  # without the stance prefix
    crouch = group.startswith("Crouch")
    if g == "Idles":
        return ("Idle", -0.01, 0.0, -0.005) if crouch else ("Idle", -0.01, 0.1, -0.1)
    if g == "TurnInPlace":
        return ("Default", -0.01, 0.0, -0.005) if crouch else ("Default", -0.05, -0.2, -0.005)
    if g.startswith("Jumps_Far"):
        return ("Jump", -0.3, -0.3, -0.005)
    if g.startswith("Jumps"):
        return ("Jump", -0.5, 0.0, -0.005)
    if "Lands" in g:
        if g.startswith("Idle_"):
            return ("Jump", -0.15, 0.0, -0.005)
        return ("Jump", -0.1 if g.endswith("Light") and not g.startswith("Walk") else -0.01, 0.0, -0.005)
    if g.endswith("Stops") and not crouch:
        return ("Stop", -0.3 if g.startswith("Walk") else -0.2, 0.0, -0.005)
    if (g.endswith("Pivots") or g.endswith("Starts")) and not crouch and not g.startswith("Walk"):
        return ("Default", -0.05, 0.0, -0.005)
    return ("Default", -0.01, 0.0, -0.005)


CONTINUING_BIAS = -0.6  # jumps and pivots; GASP overrides ContinuingPoseCostBias on 97 of 155 databases, -0.3 to -0.6


IDLE_TAKEOFF_SPEED = 20.0  # cm/s: a take-off starting slower than this is a standing jump (build_chooser.py --idle-speed)


def jump_group(a, stance):
    """GASP's L5 jump data (PSD_Dense_Jumps / _Jumps_Far / Stand_<gait>_Lands_<weight>): takeoffs and the fall loop in
    one database searched while in the air (sprint takeoffs apart, they cover far jumps); landings by the gait they
    land into and by weight, searched on the frames after touching down."""
    if a["role"] in ("jump_start", "jump", "fall_loop"):
        if a["gait"] == "sprint":
            return f"{stance}_Jumps_Far"
        # take-offs from a standstill apart (the chooser offers them below the idle speed): a standing jump took the
        # lateral moving take-off Jump_LL_Start_Rfoot at its first frame (feet 690-900 cm/s with the capsule still,
        # 2026-11-09). The fall loop goes in both (groups_from)
        if a["role"] == "jump_start" and (a.get("features") or {}).get("speed_start", 1e9) < IDLE_TAKEOFF_SPEED:
            return f"{stance}_Jumps_Idle"
        return f"{stance}_Jumps"
    if a["role"] == "land":
        weight = "Heavy" if re.search(r"heavy|stumble", a["path"].rsplit("/", 1)[-1], re.I) else "Light"
        return f"{stance}_{(a['gait'] or 'idle').capitalize()}_Lands_{weight}"
    return None


def groups_from(manifest, skeleton, jumps=True):
    """Locomotion groups, and (jumps=True, the pre-contract path) the jump groups of jump_group. With an actions spec
    (--actions) the jump's databases come from its phases instead (build_action.database_groups)."""
    g = defaultdict(list)
    ranges, branch_in, entry_copies = {}, set(), set()
    for a in manifest:
        stance = (a["style"] + "_" if a.get("style") else "") + (a["stance"] or "stand").capitalize()
        if a["skeleton"] == skeleton and a["capability"] == "jump" and not jumps:
            continue
        if a["skeleton"] == skeleton and a["capability"] == "jump" and jump_group(a, stance):
            g[jump_group(a, stance)].append(a["path"])
            if a["role"] == "fall_loop":
                g[f"{stance}_Jumps_Idle"].append(a["path"])
            # the search runs when the capsule leaves the ground: offer a take-off only from its take-off frame on
            takeoff = (a.get("features") or {}).get("takeoff")
            if a["role"] == "jump_start" and takeoff:
                ranges[a["path"]] = [takeoff, a["features"]["length"]]
            # and a landing only from its touch-down frame on (or its authored branch-in): GASP's landings start in
            # the fall, and entered there one foot hung 19 cm up on the ground for 0.17 s (hand test 2026-11-09)
            touchdown = (a.get("features") or {}).get("touchdown")
            if a["role"] == "land" and touchdown:
                ranges[a["path"]] = [touchdown, a["features"]["length"]]
            if a["role"] == "land":
                branch_in.add(a["path"])  # an authored PoseSearchBranchIn wins (posesearch_editor.py)
            continue
        if a["skeleton"] != skeleton or a["capability"] != "locomotion" or a["role"] not in ROLE_GROUP:
            continue
        # Starts are NOT limited to their branch-in (2026-11-14, both tried): a range cut to the window, and a copy
        # blocked after it, each stopped a sprint entering Sprint_Reface_Start_F_L_180 mid-clip but ended every
        # start at its window (Walk_Start_F 2.5 s -> 0.15-0.2 s): blocked frames lose as the continuing pose too
        role = ROLE_GROUP[a["role"]]
        name = a["path"].rsplit("/", 1)[-1].split(".")[0].lower()
        gait = a["gait"]
        # GASP's grouping (PSD_Dense_*, read 2026-11-17). Its loop databases hold, besides the loops, the foot-switch
        # shuffles (Shuffle_LR_to_LL: a strafe changing its leading foot) and the gait transitions into that gait
        # (Transition_Walk_to_Run in Run_Loops): while cruising the search has a clip that changes the feet over,
        # instead of crossfading two loops with the legs in opposite order (crossed legs on fast S runs, hand test
        # 2026-11-17). Arcs and circle strafes are in none of its databases: a held curve outscored the loops on
        # every swing of an S run.
        tr = re.search(r"transition_(walk|run|sprint)_to_(walk|run|sprint)", name)
        if tr:
            role, gait = "Loops", tr.group(2)
        elif "shuffle" in name and role in ("Pivots", "Loops"):
            role = "Loops"
        elif re.search(r"(^|_)(arc|circle|strafe)(_|$)", name):
            # nor its "Strafe" loops (Run_Loop_Strafe_FL / _BR): on a mouse swing the search took them between the
            # forward loops, 18 switches where GASPALS made 9 (real-input comparison, 2026-11-19)
            continue
        if role in ("Idles", "TurnInPlace"):
            key = f"{stance}_{role}"
        elif gait:
            key = f"{stance}_{gait.capitalize()}_{role}"
        else:
            continue
        g[key].append(a["path"])
    # a loop the pack also has as an "_offset" version (GASP's Run_Loop_LR / LR_offset): GASP keeps only the offset
    # one; both made two near-identical candidates the search hopped between
    # GASP's sprint loops are straight only (F / FL / FR and the transitions into a sprint); its walk and run loops
    # keep the 20 deg arcs. Circling at a sprint, Sprint_Loop_F_R_20 played where GASPALS plays Sprint_Loop_F
    # (hand test 2026-11-19: the legs shook)
    for k, v in g.items():
        if k.endswith("_Sprint_Loops"):
            g[k] = [p for p in v if not re.search(r"_[lr]_\d+$", p.rsplit("/", 1)[-1].split(".")[0].lower())]
    for k, v in g.items():
        if k.endswith("_Loops"):
            names = {p.rsplit("/", 1)[-1].split(".")[0].lower() for p in v}
            g[k] = [p for p in v if p.rsplit("/", 1)[-1].split(".")[0].lower() + "_offset" not in names]
    # GASP lets a jump database reselect the clip it is playing (the fall loop continues itself), not any other.
    # Its continuing-pose bias: at the 5.8 default (-0.01) the search flipped between the left- and right-foot
    # take-offs every frame for 0.2 s after leaving the ground (the legs paddled in the air), and a 180-degree turn
    # between the left- and right-foot Turn_180 clips (2026-11-07)
    return [{"name": k, "anims": sorted(v), "disable_reselection": "_Jumps" not in k,
             **({"ranges": {p: ranges[p] for p in v if p in ranges}} if any(p in ranges for p in v) else {}),
             **({"branch_in": sorted(p for p in v if p in branch_in)} if any(p in branch_in for p in v) else {}),
             **({"entry_copies": sorted(p for p in v if p in entry_copies)} if any(p in entry_copies for p in v) else {}),
             **({"continuing_pose_cost_bias": CONTINUING_BIAS} if "_Jumps" in k or k.endswith("_Pivots") else {})}
            for k, v in sorted(g.items())]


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
    ap.add_argument("--actions", help="actions.json: the actions' phase databases (jump, slide ...) come from it (build_action.py)")
    ap.add_argument("--extra-intake", action="append", default=[], help="with --actions: another intake whose clips the actions use")
    ap.add_argument("--url", default="http://127.0.0.1:8000/mcp")
    a = ap.parse_args()
    if not a.folder.startswith("/Game/_AnimBuild/"):
        sys.exit("NOT DONE: builds go under /Game/_AnimBuild/ only")
    prof = next(p for p in json.load(open(os.path.join(a.intake, "profiles.json"), encoding="utf-8"))["profiles"]
                if p["path"] == a.skeleton)
    man = json.load(open(os.path.join(a.intake, "manifest.json"), encoding="utf-8"))["anims"]
    groups = groups_from(man, a.skeleton, jumps=not a.actions)
    if a.actions:
        import build_action
        spec_groups = build_action.database_groups(build_action.load_spec(a.actions),
                                                   build_action.load_manifest(a.intake, a.extra_intake), a.skeleton)
        clash = {g["name"] for g in groups} & {g["name"] for g in spec_groups}
        if clash:
            sys.exit(f"NOT DONE: action databases named like locomotion ones: {sorted(clash)}")
        groups = sorted(groups + spec_groups, key=lambda g: g["name"])
    for prefix in a.combine:
        # one database holding every group under the prefix: what a motion-matching node with a single Database
        # property searches when no Chooser switches databases
        union = sorted({x for g in groups if g["name"].startswith(prefix + "_") for x in g["anims"]})
        if union:
            groups.append({"name": f"{prefix}_Locomotion", "anims": union})
    feet = [f for fs in prof["foot_sets"] for f in fs["feet"]]
    for g in groups:
        if "gasp" not in g:  # an action's database carries its own (actions.json "posesearch")
            g["gasp"] = gasp_db_settings(g["name"])
            g["normalize"] = g["name"] in GASP_NORMALIZED
    params = {"folder": a.folder, "name": a.name, "skeleton": a.skeleton.split(".")[0], "sample_rate": 30, "schemas": GASP_SCHEMAS,
              "trajectory": TRAJECTORY, "trajectory_weight": TRAJECTORY_WEIGHT, "weights": WEIGHTS, "feet": feet, "pelvis": prof["pelvis"],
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
