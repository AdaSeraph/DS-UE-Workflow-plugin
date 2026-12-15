"""Stage D, motion-matching branch: a Chooser that picks databases by locomotion state, and the ABP switched to
UAnimBuildMotionMatchingAnimInstance so the chooser drives its Motion Matching node every update.

python build_chooser.py <intake_dir> <skeleton path> --folder /Game/_AnimBuild/<N> --name <N> --prefix Neutral_Stand

Rows (several may match; the node searches the union, as GASP's choosers do):
  standing (no input), Speed2D <= idle_speed   -> Idles, TurnInPlace
  no input, Speed2D in a gait's band           -> that gait's Stops
  input, the chosen gait (GaitIndex)           -> Loops; + Starts if starting; + Pivots if pivoting (GASP: by Gait,
                                                  not by speed; IsStarting / IsPivoting from the trajectory)
  L5: in the air -> Jumps (+ Jumps_Far from the sprint band); just landed -> <gait>_Lands_<weight>;
  sliding -> Slide; just out of a slide -> Slide_Exit_Idle (no input) or Slide_Exit_<gait of TargetSpeed>
Gait bands come from the measured speed of each gait's loops in the manifest (boundaries at the midpoints).
"""
import argparse, json, os, statistics, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from mcp_client import Editor  # noqa: E402
from build_posesearch import groups_from  # noqa: E402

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


def gait_speeds(manifest, skeleton, style, stance):
    """Per gait [forward, sideways, backward] speed (cm/s) of the pack's loops, by the direction each loop moves in
    relative to its facing (GASP's WalkSpeeds / RunSpeeds / SprintSpeeds: 200/180/150, 500/350/300, 700). Forward is
    the fastest loop within 45 degrees; a direction the pack has no loop for is 0 (the character then uses forward)."""
    out = {}
    for g in GAITS:
        v = [(abs(a["features"].get("move_dir") or 0.0), a["features"]["speed"]) for a in manifest
             if a["skeleton"] == skeleton and a["gait"] == g and a["role"] == "loop" and (a.get("style") or "") == style
             and (a["stance"] or "stand") == stance]
        fwd = [s for d, s in v if d <= 45.0]
        side = [s for d, s in v if 45.0 < d < 135.0]
        back = [s for d, s in v if d >= 135.0]
        if v:
            out[g] = [max(fwd) if fwd else statistics.median(s for _, s in v),
                      statistics.median(side) if side else 0.0, statistics.median(back) if back else 0.0]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("intake")
    ap.add_argument("skeleton")
    ap.add_argument("--folder", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--prefix", required=True, help="database group prefix, e.g. Neutral_Stand")
    ap.add_argument("--idle-speed", type=float, default=20.0)
    ap.add_argument("--db-name", help="the --name the databases were built with, if not this ABP's name")
    ap.add_argument("--slide-pose", help="the slide pose database to search (GASP: FootOut / KneesOut); default: the "
                    "first the pack has")
    ap.add_argument("--url", default="http://127.0.0.1:8011/mcp")
    a = ap.parse_args()
    man = json.load(open(os.path.join(a.intake, "manifest.json"), encoding="utf-8"))["anims"]
    parts = a.prefix.split("_")
    style, stance = (parts[0], parts[1].lower()) if len(parts) > 1 else ("", parts[0].lower())
    speeds, bands = gait_bands(man, a.skeleton, style, stance, a.idle_speed)
    db = lambda group: f"{a.folder}/PSD_{a.db_name or a.name}_{a.prefix}_{group}"
    cols = [{"type": "float", "property": "Speed2D"}, {"type": "bool", "property": "bIsMoving"},
            {"type": "bool", "property": "bIsStarting"}, {"type": "bool", "property": "bIsPivoting"},
            {"type": "bool", "property": "bIsInAir"}, {"type": "bool", "property": "bJustLandedLight"},
            {"type": "bool", "property": "bJustLandedHeavy"}, {"type": "bool", "property": "bIsSliding"},
            {"type": "bool", "property": "bJustExitedSlide"}, {"type": "float", "property": "TargetSpeed"},
            {"type": "float", "property": "GaitIndex"}]
    ground = ["false", "false", "false", "false", "false", "*,*"]  # on the ground, not landing or sliding: locomotion
    idle = f"*,{a.idle_speed}"
    rows = [{"database": db("Idles"), "cells": [idle, "false", "any", "any"] + ground},
            {"database": db("TurnInPlace"), "cells": [idle, "false", "any", "any"] + ground}]
    for g, (lo, hi) in bands.items():
        G = g.capitalize()
        band = f"{lo},{hi}"
        gi = GAITS.index(g)
        gait = [f"{gi},{gi}"]
        rows += [{"database": db(f"{G}_Stops"), "cells": [band, "false", "any", "any"] + ground + ["*,*"]},
                 {"database": db(f"{G}_Loops"), "cells": ["*,*", "true", "any", "any"] + ground + gait},
                 {"database": db(f"{G}_Starts"), "cells": ["*,*", "true", "true", "any"] + ground + gait},
                 {"database": db(f"{G}_Pivots"), "cells": ["*,*", "true", "any", "true"] + ground + gait}]
    rows[:2] = [dict(r, cells=r["cells"] + ["*,*"]) for r in rows[:2]]
    # L5 jump (GASP's InAir row and Lands rows): in the air only the jump databases (far jumps from the sprint band),
    # on the frames after touch-down only the landings of the gait landed into. Optional: a pack without jump clips
    # has none of these databases.
    no_slide = ["false", "false", "*,*"]
    jump = [{"database": db("Jumps"), "cells": ["*,*", "any", "any", "any", "true", "false", "false"] + no_slide, "optional": True}]
    if "sprint" in bands:
        jump.append({"database": db("Jumps_Far"), "cells": [f"{bands['sprint'][0]},*", "any", "any", "any", "true", "false", "false"] + no_slide,
                     "optional": True})
    for weight, cells in (("Light", ["true", "false"]), ("Heavy", ["false", "true"])):
        jump.append({"database": db(f"Idle_Lands_{weight}"), "cells": [idle, "any", "any", "any", "false"] + cells + no_slide, "optional": True})
        for g, (lo, hi) in bands.items():
            jump.append({"database": db(f"{g.capitalize()}_Lands_{weight}"), "cells": [f"{lo},{hi}", "any", "any", "any", "false"] + cells + no_slide,
                         "optional": True})
    rows += [dict(r, cells=r["cells"] + ["*,*"]) for r in jump]
    # L5 slide (GASP: MovementMode Sliding -> the slide databases; leaving it -> ExitTo<Gait> / ExitToStandIdle). An
    # exit is picked by the gait the input heads for (TargetSpeed); a gait without exit clips takes the nearest one's
    slide_air = ["false", "false", "false"]
    have = {g["name"] for g in groups_from(man, a.skeleton)}
    exits = [g for g in GAITS if f"{a.prefix}_Slide_Exit_{g.capitalize()}" in have]
    poses = sorted(g[len(f"{a.prefix}_Slide_"):] for g in have if g.startswith(f"{a.prefix}_Slide_") and "_Exit_" not in g)
    slide_db = f"Slide_{a.slide_pose or poses[0]}" if poses else "Slide"
    slide = [{"database": db(slide_db), "cells": ["*,*", "any", "any", "any"] + slide_air + ["true", "false", "*,*"], "optional": True},
             {"database": db("Slide_Exit_Idle"), "cells": ["*,*", "false", "any", "any"] + slide_air + ["false", "true", "*,*"],
              "optional": True}]
    for g, (lo, hi) in bands.items():
        if exits:
            to = min(exits, key=lambda e: abs(GAITS.index(e) - GAITS.index(g)))
            slide.append({"database": db(f"Slide_Exit_{to.capitalize()}"),
                          "cells": ["*,*", "true", "any", "any"] + slide_air + ["false", "true", f"{lo},{hi}"], "optional": True})
    rows += [dict(r, cells=r["cells"] + ["*,*"]) for r in slide]
    params = {"folder": a.folder, "name": a.name, "columns": cols, "rows": rows,
              "skip_optional_columns": True,
              "gait_speeds": [speeds[g] for g in GAITS if g in speeds]}
    res = Editor(a.url).run(f"PARAMS = {json.dumps(params)}\n" + open(os.path.join(HERE, "chooser_editor.py"), encoding="utf-8").read(),
                            may_write=(a.folder,))
    res["gait_speeds"] = speeds
    res["gait_bands"] = bands
    print(json.dumps(res, indent=1))
    ok = res["rows"] > 0 and all("NOT COMPILED" not in c for c in res["columns"])
    print("CHOOSER RESULT", "DONE" if ok and not res["missing"] else ("PARTLY DONE" if ok else "NOT DONE"))


if __name__ == "__main__":
    main()
