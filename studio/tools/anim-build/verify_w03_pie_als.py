"""Pure-MCP PIE smoke test for movement, turn-in-place, crouch, and aim."""

import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mcp_client import Editor  # noqa: E402


SETUP = r'''
import unreal
les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
les.load_level(LEVEL)
unreal.AnimBuildGraphLibrary.set_play_net_mode(0, 1)
les.editor_request_begin_play()
print("started")
'''

PROBE = r'''
import json, unreal
worlds = unreal.EditorLevelLibrary.get_pie_worlds(False)
rows = []
for world in worlds:
    for pawn in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Character):
        if pawn.get_actor_label() == "NPC":
            continue
        mesh = pawn.get_component_by_class(unreal.SkeletalMeshComponent)
        anim = mesh.get_anim_instance() if mesh else None
        rows.append({
            "world": world.get_name(),
            "name": pawn.get_name(),
            "location": [round(pawn.get_actor_location().x, 1), round(pawn.get_actor_location().y, 1), round(pawn.get_actor_location().z, 1)],
            "rotation_mode": str(pawn.get_editor_property("rotation_mode")).split(".")[-1].split(":")[0],
            "stance": str(pawn.get_editor_property("stance")).split(".")[-1].split(":")[0],
            "gait": str(pawn.get_editor_property("gait")).split(".")[-1].split(":")[0],
            "aim_yaw": round(float(anim.get_editor_property("aim_yaw")), 1) if anim else 0.0,
            "state": str(anim.get_editor_property("debug_state")) if anim else "",
        })
print(json.dumps(rows))
'''

DRIVE = r'''
import unreal
worlds = unreal.EditorLevelLibrary.get_pie_worlds(False)
for world in worlds:
    for pawn in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Character):
        if pawn.get_actor_label() == "NPC":
            continue
        pc = unreal.GameplayStatics.get_player_controller(world, 0)
        if ACTION == "move":
            pawn.add_movement_input(pawn.get_actor_forward_vector(), 1.0)
        elif ACTION == "turn":
            pawn.set_rotation_mode(unreal.AnimBuildRotationMode.LOOKING_DIRECTION)
            if pc:
                pc.set_control_rotation(unreal.Rotator(yaw=90.0))
        elif ACTION == "crouch":
            pawn.crouch()
        elif ACTION == "aim":
            pawn.aim_pressed()
            if pc:
                pc.set_control_rotation(unreal.Rotator(yaw=45.0))
print(ACTION)
'''

STOP = r'''
import unreal
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).editor_request_end_play()
unreal.AnimBuildGraphLibrary.set_play_net_mode(0, 1)
print("stopped")
'''


def parse(raw):
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError:
            return []
    return raw if isinstance(raw, list) else []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("level")
    ap.add_argument("--url", default="http://127.0.0.1:8013/mcp")
    args = ap.parse_args()
    editor = Editor(args.url)
    editor.run(f"LEVEL = {args.level!r}\n" + SETUP)
    observations = {}
    try:
        time.sleep(2.0)
        observations["initial"] = parse(editor.run(PROBE))
        for action in ("move", "turn", "crouch", "aim"):
            editor.run(f"ACTION = {action!r}\n" + DRIVE)
            time.sleep(1.0)
            observations[action] = parse(editor.run(PROBE))
    finally:
        editor.run(STOP)

    initial = observations.get("initial", [])
    moved = observations.get("move", [])
    turned = observations.get("turn", [])
    crouched = observations.get("crouch", [])
    aimed = observations.get("aim", [])
    checks = {
        "movement": bool(initial and moved and moved[0]["location"] != initial[0]["location"]),
        "turn": bool(turned and turned[0]["rotation_mode"] == "LOOKING_DIRECTION"),
        "crouch": bool(crouched and crouched[0]["stance"] == "CROUCHING"),
        "aim": bool(aimed and abs(aimed[0]["aim_yaw"]) > 1.0),
    }
    print(json.dumps({"observations": observations, "checks": checks, "result": "PASS" if all(checks.values()) else "FAIL"}, indent=2))
    raise SystemExit(0 if all(checks.values()) else 1)


if __name__ == "__main__":
    main()
