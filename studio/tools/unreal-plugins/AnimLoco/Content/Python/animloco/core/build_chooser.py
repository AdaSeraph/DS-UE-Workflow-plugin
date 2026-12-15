"""Stage D, motion-matching branch: a Chooser that picks databases by locomotion state, and the ABP switched to
UAnimBuildMotionMatchingAnimInstance so the chooser drives its Motion Matching node every update.

python build_chooser.py <intake_dir> <skeleton path> --folder /Game/_AnimBuild/<N> --name <N> --prefix Neutral_Stand

Rows (several may match; the node searches the union, as GASP's choosers do):
  standing (no input), Speed2D <= idle_speed   -> Idles, + TurnInPlace when bShouldTurnInPlace
  no input, Speed2D in a gait's band           -> that gait's Stops
  input, Speed2D in a gait's band              -> Loops; + Starts if starting; + Pivots if pivoting
Gait bands come from the measured speed of each gait's loops in the manifest (boundaries at the midpoints).
"""
import argparse, json, os, statistics, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from mcp_client import Editor  # noqa: E402

GAITS = ["walk", "run", "sprint"]


def gait_bands(manifest, skeleton, style, stance, idle_speed):
    speeds = {}
    for g in GAITS:
        v = [a["features"]["speed"] for a in manifest if a["skeleton"] == skeleton and a["gait"] == g
             and a["role"] == "loop" and (a.get("style") or "") == style and (a["stance"] or "stand") == stance]
        if v:
            speeds[g] = statistics.median(v)
    order = [g for g in GAITS if g in speeds]
    bands = {}
    for i, g in enumerate(order):
        lo = idle_speed if i == 0 else round((speeds[order[i - 1]] + speeds[g]) / 2)
        hi = "*" if i == len(order) - 1 else round((speeds[g] + speeds[order[i + 1]]) / 2)
        bands[g] = (lo, hi)
    return speeds, bands


def directional_speeds(manifest, skeleton, style, stance, any_gait=False):
    """Per gait, the loops' speed forward / sideways / backwards (GASPALS' WalkSpeeds / RunSpeeds / SprintSpeeds:
    run 500 / 350 / 300). A missing direction takes the one before it. any_gait: one entry "all" over every loop
    (a crouch is one gait; GASPALS' crouched loops are labelled run forward, walk sideways: 225 / 200 / 180)."""
    out = {}
    for g in (("all",) if any_gait else GAITS):
        loops = [a for a in manifest if a["skeleton"] == skeleton and (any_gait or a["gait"] == g) and a["role"] == "loop"
                 and (a.get("style") or "") == style and (a["stance"] or "stand") == stance]
        by = lambda dirs: [a["features"]["speed"] for a in loops if a.get("direction") in dirs]
        f, s, b = by(("F",)), by(("L", "R", "LL", "RR")), by(("B",))
        if not f:
            continue
        fv = statistics.median(f)
        sv = statistics.median(s) if s else fv
        out[g] = [fv, sv, statistics.median(b) if b else sv]
    return out


# GASPALS' CHT_PoseSearchDatabases_Dense (read 2026-11-19), its stop thresholds by gait (Stand Idles table)
GASP_STOP_SPEED = {"walk": 20.0, "run": 100.0, "sprint": 550.0}


def gasp_rows(a, db, cdb, spec=None):
    """GASP's chooser as it is: first by movement mode, stance and movement state (UAnimBuildMotionMatchingAnimInstance's
    GASP states), then by gait (from the input, not the speed); while moving, a start offers the Starts, a pivot the
    Pivots, and only neither the Loops (GASPALS offers each alone, recorded 2026-11-18). Standing still: the idles below
    the idle speed, the turn in place when ShouldTurnInPlace, and each gait's stops above its threshold."""
    cols = [{"type": "float", "property": "Speed2D"}] + [{"type": "bool", "property": p} for p in (
        "bIsInAir", "bIsCrouched", "bIsMoving", "bGaitWalk", "bGaitRun", "bGaitSprint", "bIsStarting", "bIsPivoting",
        "bJustLandedLight", "bJustLandedHeavy", "bShouldTurnInPlace")]
    if spec:
        # actions (build_action.py): the active phase's id; the locomotion rows need none (0)
        cols.append({"type": "float", "property": "ActionPhase"})
    names = [c["property"] for c in cols]

    def row(database, optional=True, **cells):
        out = ["*,*"] + ["any"] * (len(cols) - 1)
        if spec:
            out[names.index("ActionPhase")] = "*,0.5"
        for k, v in cells.items():
            out[names.index(k)] = v
        return {"database": database, "cells": out, "optional": optional}
    idle = f"*,{a.idle_speed}"
    T, F = "true", "false"
    rows = []
    gaits = {"walk": "bGaitWalk", "run": "bGaitRun", "sprint": "bGaitSprint"}
    # standing, on the ground
    ground = dict(bIsInAir=F, bIsCrouched=F)
    if not spec:  # the pre-contract jump rows; with a spec they are the jump phases' rows (appended below)
        rows.append(row(db("Idle_Lands_Light"), **ground, bIsMoving=F, bJustLandedLight=T))
        rows.append(row(db("Idle_Lands_Heavy"), **ground, bIsMoving=F, bJustLandedHeavy=T))
    still = dict(ground, bIsMoving=F, bJustLandedLight=F, bJustLandedHeavy=F)
    rows.append(row(db("Idles"), False, Speed2D=idle, **still))
    rows.append(row(db("TurnInPlace"), **still, bShouldTurnInPlace=T))
    for g, lo in GASP_STOP_SPEED.items():
        rows.append(row(db(f"{g.capitalize()}_Stops"), Speed2D=f"{lo},*", **still))
    for g, flag in gaits.items():
        G = g.capitalize()
        moving = dict(ground, bIsMoving=T, **{flag: T})
        if not spec:
            rows.append(row(db(f"{G}_Lands_Light"), **moving, bJustLandedLight=T))
            rows.append(row(db(f"{G}_Lands_Heavy"), **moving, bJustLandedHeavy=T))
        on = dict(moving, bJustLandedLight=F, bJustLandedHeavy=F)
        rows.append(row(db(f"{G}_Starts"), **on, bIsStarting=T))
        rows.append(row(db(f"{G}_Pivots"), **on, bIsPivoting=T))
        rows.append(row(db(f"{G}_Loops"), g == "run", **on, bIsStarting=F, bIsPivoting=F))
    # crouched (GASP's Crouch Idle / Crouch Moving tables): any gait walks
    if cdb:
        cg = dict(bIsInAir=F, bIsCrouched=T)
        rows.append(row(cdb("Idles"), Speed2D=idle, **cg, bIsMoving=F))
        rows.append(row(cdb("TurnInPlace"), **cg, bIsMoving=F, bShouldTurnInPlace=T))
        rows.append(row(cdb("Walk_Stops"), Speed2D=f"{a.idle_speed},*", **cg, bIsMoving=F))
        cm = dict(cg, bIsMoving=T)
        rows.append(row(cdb("Walk_Starts"), **cm, bIsStarting=T))
        rows.append(row(cdb("Walk_Pivots"), **cm, bIsPivoting=T))
        rows.append(row(cdb("Walk_Loops"), **cm, bIsStarting=F, bIsPivoting=F))
        rows.append(row(cdb("Run_Loops"), **cm, bIsStarting=F, bIsPivoting=F))
    if spec:
        # every action phase's rows (the jump's in the air and landed, the slide's ...), from actions.json
        import build_action
        # the whole group name (the template's {stance} filled with the prefix), not db()'s prefix + group
        rows += build_action.chooser_rows(spec, lambda name: f"{a.folder}/PSD_{a.db_name or a.name}_{name}", cols, a.prefix)
        return cols, rows
    # in the air: standing take-offs below the idle speed, moving ones above it, far ones sprinting
    rows.append(row(db("Jumps_Idle"), Speed2D=idle, bIsInAir=T))
    rows.append(row(db("Jumps"), Speed2D=f"{a.idle_speed},*", bIsInAir=T))
    rows.append(row(db("Jumps_Far"), bIsInAir=T, bGaitSprint=T))
    return cols, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("intake")
    ap.add_argument("skeleton")
    ap.add_argument("--folder", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--prefix", required=True, help="database group prefix, e.g. Neutral_Stand")
    ap.add_argument("--idle-speed", type=float, default=20.0)
    ap.add_argument("--crouch-prefix", help="the crouched database group prefix (e.g. Crouch): adds a bIsCrouched column and those rows")
    ap.add_argument("--db-name", help="the --name the databases were built with, if not this ABP's name")
    ap.add_argument("--gasp", action="store_true", help="GASP's chooser structure (CHT_PoseSearchDatabases_Dense) over the anim instance's GASP states, instead of speed bands")
    ap.add_argument("--actions", help="with --gasp: actions.json; its phases' rows replace the built-in jump rows (build_action.py)")
    ap.add_argument("--url", default="http://127.0.0.1:8000/mcp")
    a = ap.parse_args()
    man = json.load(open(os.path.join(a.intake, "manifest.json"), encoding="utf-8"))["anims"]
    parts = a.prefix.split("_")
    style, stance = (parts[0], parts[1].lower()) if len(parts) > 1 else ("", parts[0].lower())
    speeds, bands = gait_bands(man, a.skeleton, style, stance, a.idle_speed)
    db = lambda group: f"{a.folder}/PSD_{a.db_name or a.name}_{a.prefix}_{group}"
    cols = [{"type": "float", "property": "ChooserSpeed"}, {"type": "bool", "property": "bIsMoving"},
            {"type": "bool", "property": "bIsStarting"}, {"type": "bool", "property": "bIsPivoting"},
            {"type": "bool", "property": "bIsInAir"}, {"type": "bool", "property": "bJustLandedLight"},
            {"type": "bool", "property": "bJustLandedHeavy"}, {"type": "bool", "property": "bShouldTurnInPlace"}]
    if a.crouch_prefix:
        cols.append({"type": "bool", "property": "bIsCrouched"})
    ground = ["false", "false", "false"]  # on the ground, not just landed: the locomotion rows
    idle = f"*,{a.idle_speed}"
    rows = [{"database": db("Idles"), "cells": [idle, "false", "any", "any"] + ground},
            # GASP's TurnInPlace row needs ShouldTurnInPlace: offered whenever standing, the search picked turn clips with
            # nothing to turn to (the feet stepped in place after a landing, 2026-11-09)
            {"database": db("TurnInPlace"), "cells": [idle, "false", "any", "any"] + ground + ["true"]}]
    for g, (lo, hi) in bands.items():
        G = g.capitalize()
        band = f"{lo},{hi}"
        rows += [{"database": db(f"{G}_Stops"), "cells": [band, "false", "any", "any"] + ground},
                 # GASPALS offers its Pivots alone while pivoting (recorded 2026-11-18: a 90 deg run turn enters
                 # Run_Turn_R_090 at once); with the loops in the union a forward loop played on 0.5 s into the turn.
                 # Needs the per-sample steering chain (build_mm.py --sample-steering) to resolve the turn
                 {"database": db(f"{G}_Loops"), "cells": [band, "true", "any", "false"] + ground},
                 # starts begin at a standstill: the first gait's band reaches down to 0
                 {"database": db(f"{G}_Starts"), "cells": [f"*,{hi}" if lo == a.idle_speed else band, "true", "true", "any"] + ground},
                 # a reversal brakes through a standstill: the first gait's pivots reach down to 0 as its starts do
                 {"database": db(f"{G}_Pivots"), "cells": [f"*,{hi}" if lo == a.idle_speed else band, "true", "any", "true"] + ground}]
    stand_rows = len(rows)
    if a.crouch_prefix:
        # GASP's first chooser level splits on E_Stance: crouched, only the crouched databases (Crouch Idle / Moving
        # tables), with their own gait bands (GASPALS' crouched loops: 225 forward, 200 sideways, 180 back). Optional:
        # a pack may have no crouched stops or pivots for a band
        cparts = a.crouch_prefix.split("_")
        cstyle, cstance = (cparts[0], cparts[1].lower()) if len(cparts) > 1 else ("", cparts[0].lower())
        _, cbands = gait_bands(man, a.skeleton, cstyle, cstance, a.idle_speed)
        cdb = lambda group: f"{a.folder}/PSD_{a.db_name or a.name}_{a.crouch_prefix}_{group}"
        crows = [{"database": cdb("Idles"), "cells": [idle, "false", "any", "any"] + ground},
                 {"database": cdb("TurnInPlace"), "cells": [idle, "false", "any", "any"] + ground + ["true"]}]
        for g, (lo, hi) in cbands.items():
            G = g.capitalize()
            band = f"{lo},{hi}"
            low = f"*,{hi}" if lo == a.idle_speed else band
            crows += [{"database": cdb(f"{G}_Stops"), "cells": [band, "false", "any", "any"] + ground},
                      {"database": cdb(f"{G}_Loops"), "cells": [band, "true", "any", "false"] + ground},
                      {"database": cdb(f"{G}_Starts"), "cells": [low, "true", "true", "any"] + ground},
                      {"database": cdb(f"{G}_Pivots"), "cells": [low, "true", "any", "true"] + ground}]
        for r in crows:
            r["optional"] = True
            r["cells"] += ["any"] * (len(cols) - 1 - len(r["cells"])) + ["true"]
        for r in rows[:stand_rows]:
            r["cells"] += ["any"] * (len(cols) - 1 - len(r["cells"])) + ["false"]
        rows += crows
    # L5 jump (GASP's InAir row and Lands rows): in the air only the jump databases (far jumps from the sprint band),
    # on the frames after touch-down only the landings of the gait landed into. Optional: a pack without jump clips
    # has none of these databases.
    # standing take-offs below the idle speed, moving ones above it (by speed, not input: letting go in the air keeps
    # the speed, so the database does not change in flight)
    jump = [{"database": db("Jumps_Idle"), "cells": [idle, "any", "any", "any", "true", "false", "false"], "optional": True},
            {"database": db("Jumps"), "cells": [f"{a.idle_speed},*", "any", "any", "any", "true", "false", "false"], "optional": True}]
    if "sprint" in bands:
        jump.append({"database": db("Jumps_Far"), "cells": [f"{bands['sprint'][0]},*", "any", "any", "any", "true", "false", "false"],
                     "optional": True})
    # Idle or moving landing by the movement input, not by the speed (GASP: the first chooser level splits on
    # MovementState = IsMoving, and the Stand Idles table has the idle landings): letting go in the air lands still
    # with speed left over, and a walk landing then stepped in place for 0.7 s (hand test 2026-11-08). With input,
    # the landings of the gait landed into; the first gait's reach down to 0 as its starts do (a standing jump).
    for weight, cells in (("Light", ["true", "false"]), ("Heavy", ["false", "true"])):
        jump.append({"database": db(f"Idle_Lands_{weight}"), "cells": ["*,*", "false", "any", "any", "false"] + cells, "optional": True})
        for g, (lo, hi) in bands.items():
            band = f"*,{hi}" if lo == a.idle_speed else f"{lo},{hi}"
            jump.append({"database": db(f"{g.capitalize()}_Lands_{weight}"), "cells": [band, "true", "any", "any", "false"] + cells,
                         "optional": True})
    rows += jump
    for r in rows:  # the turn-in-place column matters to the TurnInPlace row only
        r["cells"] += ["any"] * (len(cols) - len(r["cells"]))
    if a.gasp:
        cdb_ = (lambda group: f"{a.folder}/PSD_{a.db_name or a.name}_{a.crouch_prefix}_{group}") if a.crouch_prefix else None
        spec = None
        if a.actions:
            import build_action
            spec = build_action.load_spec(a.actions)
        cols, rows = gasp_rows(a, db, cdb_, spec)
    params = {"folder": a.folder, "name": a.name, "columns": cols, "rows": rows}
    res = Editor(a.url).run(f"PARAMS = {json.dumps(params)}\n" + open(os.path.join(HERE, "chooser_editor.py"), encoding="utf-8").read(),
                            may_write=(a.folder,))
    res["gait_speeds"] = speeds
    res["gait_bands"] = bands
    print(json.dumps(res, indent=1))
    ok = res["rows"] > 0 and all("NOT COMPILED" not in c for c in res["columns"])
    print("CHOOSER RESULT", "DONE" if ok and not res["missing"] else ("PARTLY DONE" if ok else "NOT DONE"))


if __name__ == "__main__":
    main()
