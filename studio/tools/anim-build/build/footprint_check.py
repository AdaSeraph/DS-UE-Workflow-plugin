"""footprint_check.py <level> [--url http://127.0.0.1:8001/mcp] [--shot <name>]

Footprint decals turn with the feet (ALS AnimNotifyFootstep: the decal at the foot's rotation plus the table's offset).
In PIE the character walks along one direction, turns 90 degrees and walks on (keys injected as a player's); then the
decals on the ground are read: the prints laid on the second leg must be rotated ~90 degrees from those of the first
(a print at a fixed rotation shows 0). Prints "FOOTPRINT RESULT PASS|FAIL".
"""
import argparse
import json
import math
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from mcp_client import Editor  # noqa: E402

START = r'''
import unreal
les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
les.load_level(LEVEL)
les.editor_request_begin_play()
print(1)
'''

DRIVE = r'''
import unreal, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
pc = unreal.GameplayStatics.get_player_controller(w, 0)
pc.set_control_rotation(unreal.Rotator(roll=0, pitch=0, yaw=YAW))
for key, down in KEYS:
    unreal.AnimBuildGraphLibrary.inject_key(pc, key, down)
l = pc.get_controlled_pawn().get_actor_location()
print(json.dumps([round(l.x, 1), round(l.y, 1)]))
'''

READ = r'''
import unreal, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
out = []
seen = set()
for cls in (unreal.DecalComponent,):
    for a in unreal.GameplayStatics.get_all_actors_of_class(w, unreal.Actor):
        for c in a.get_components_by_class(cls):
            if c.get_name() in seen:
                continue
            seen.add(c.get_name())
            l = c.get_world_location()
            r = c.get_world_rotation()
            # the print's own heading on the ground: its Z axis (the decal projects along X, downwards)
            fz = c.get_up_vector()
            fy = c.get_right_vector()
            out.append({"loc": [round(l.x, 1), round(l.y, 1), round(l.z, 1)], "rot": [round(r.pitch, 1), round(r.yaw, 1), round(r.roll, 1)],
                        "up": [round(fz.x, 3), round(fz.y, 3), round(fz.z, 3)], "right": [round(fy.x, 3), round(fy.y, 3), round(fy.z, 3)]})
if SHOT:
    unreal.SystemLibrary.execute_console_command(w, "HighResShot 1280x720 filename=" + SHOT)
print(json.dumps(out))
'''

STOP = r'''
import unreal
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).editor_request_end_play()
print(1)
'''


def heading(d):
    """The print's heading on the ground (deg): of whichever of its up / right axes lies flattest."""
    best = max((d["up"], d["right"]), key=lambda v: math.hypot(v[0], v[1]))
    return math.degrees(math.atan2(best[1], best[0]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("level")
    ap.add_argument("--url", default="http://127.0.0.1:8001/mcp")
    ap.add_argument("--shot", default="")
    ap.add_argument("--verbose", action="store_true")
    a = ap.parse_args()
    ed = Editor(a.url)
    ed.run(f"LEVEL = {a.level!r}" + chr(10) + START)
    time.sleep(6)
    try:
        start = ed.run("YAW = 0.0\nKEYS = [['W', True], ['LeftAlt', True]]\n" + DRIVE)  # walk along +X
        time.sleep(3.0)
        # (the prints last a few seconds: the first leg's are read at the corner, the second's at the end)
        at_corner = ed.run("SHOT = ''" + chr(10) + READ)
        corner = ed.run("YAW = 90.0\nKEYS = []\n" + DRIVE)  # turn toward +Y and walk on
        time.sleep(3.5)
        end = ed.run("YAW = 90.0\nKEYS = [['W', False], ['LeftAlt', False]]\n" + DRIVE)
        time.sleep(0.3)
        at_end = ed.run(f"SHOT = {a.shot!r}" + chr(10) + READ)
    finally:
        ed.run(STOP)
    # only the prints along the character's own path (the wandering AI character leaves its own)
    first = [d for d in at_corner if abs(d["loc"][1] - start[1]) < 40.0 and start[0] - 30.0 < d["loc"][0] < corner[0] + 30.0]
    second = [d for d in at_end if abs(d["loc"][0] - corner[0]) < 60.0 and corner[1] + 80.0 < d["loc"][1] < end[1] + 30.0]
    if a.verbose:
        for nm_, ds_ in (("first", first), ("second", second)):
            for d in ds_:
                print(nm_, d["loc"][:2], "rot", d["rot"], "up", d["up"], "right", d["right"], "heading", round(heading(d)))
    if not first or not second:
        print(f"FAIL: prints on the first leg {len(first)}, on the second {len(second)} (of {len(at_corner)} / {len(at_end)})")
        print("FOOTPRINT RESULT FAIL")
        return
    mean = lambda ds: math.degrees(math.atan2(sum(math.sin(math.radians(heading(d))) for d in ds), sum(math.cos(math.radians(heading(d))) for d in ds)))
    h1, h2 = mean(first), mean(second)
    turn = abs((h2 - h1 + 540.0) % 360.0 - 180.0)
    # (a print's axis is a line, not a direction: 90 either way)
    turn = min(turn, 180.0 - turn) if turn > 90.0 else turn
    good = abs(turn - 90.0) <= 25.0
    print(f"footprints: {len(first)} on the first leg (heading {h1:.0f}), {len(second)} after the 90 deg turn (heading {h2:.0f}): "
          f"they turned {turn:.0f} deg" + ("" if good else "  FAIL: the prints do not turn with the feet"))
    print("FOOTPRINT RESULT", "PASS" if good else "FAIL")


if __name__ == "__main__":
    main()
