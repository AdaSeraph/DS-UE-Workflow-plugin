"""held_check.py <level> [--states Rifle,Box,...] [--ref-level <ALS character's level>] [--url ...] [--shots <prefix>]

ALS's held objects (AttachToHand per overlay state) on a built character, in PIE: for each overlay state, the object
in the hand (mesh name, which hand) and where it is: a two-handed prop (the box, the barrel, the rifle) sits between
the hands, so its bounds centre is compared with the hands' midpoint, and a one-handed one with its hand. A screenshot
per state. With --ref-level (ALS's own character), the judge is the reference instead: where ALS's held-object root sits
in the holding hand's space, the same state, standing (ALS attaches it to its virtual bone; ours to the hand at the
sheet's offset), within 5 cm. Prints observations and "HELD RESULT PASS|FAIL".
"""
import argparse
import json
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

SET = r'''
import unreal, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
p = unreal.GameplayStatics.get_player_controller(w, 0).get_controlled_pawn()
ai = p.get_component_by_class(unreal.SkeletalMeshComponent).get_anim_instance()
names = [str(n) for n in ai.get_editor_property("overlay_names")]
p.set_overlay_index(names.index(STATE) if STATE in names else 0)
print(json.dumps(names))
'''

READ = r'''
import unreal, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
p = unreal.GameplayStatics.get_player_controller(w, 0).get_controlled_pawn()
body = p.get_editor_property("mesh")
st = p.get_editor_property("held_static_mesh")
sk = p.get_editor_property("held_skeletal_mesh")
row = {"static": st.static_mesh.get_name() if st and st.static_mesh else None,
       "skeletal": sk.get_skeletal_mesh_asset().get_name() if sk and sk.get_skeletal_mesh_asset() else None}
comp = st if row["static"] else (sk if row["skeletal"] else None)
if comp:
    o, e, r = unreal.SystemLibrary.get_component_bounds(comp)
    row["centre"] = [round(o.x, 1), round(o.y, 1), round(o.z, 1)]
    row["extent"] = round(max(e.x, e.y, e.z), 1)
    row["parent_bone"] = str(p.get_editor_property("held_object_root").get_attach_socket_name())
for b in ("hand_l", "hand_r"):
    v = body.get_socket_location(b)
    row[b] = [round(v.x, 1), round(v.y, 1), round(v.z, 1)]
if SHOT:
    unreal.SystemLibrary.execute_console_command(w, "HighResShot 1280x720 filename=" + SHOT)
print(json.dumps(row))
'''

# the held-object root in the holding hand's space (both characters, standing in the state)
REL = r'''
import unreal, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
p = unreal.GameplayStatics.get_player_controller(w, 0).get_controlled_pawn()
body = p.get_editor_property("mesh")
root = p.get_editor_property("held_object_root")
hand = str(root.get_attach_socket_name())
hand = "hand_l" if ("LHS" in hand or hand.endswith("_l")) else "hand_r"
rel = root.get_world_location() - body.get_socket_location(hand)
loc = body.get_socket_transform(hand, unreal.RelativeTransformSpace.RTS_WORLD).inverse_transform_location(root.get_world_location())
print(json.dumps({"hand": hand, "local": [round(loc.x, 1), round(loc.y, 1), round(loc.z, 1)]}))
'''

SET_REF = r'''
import unreal
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
p = unreal.GameplayStatics.get_player_controller(w, 0).get_controlled_pawn()
p.set_overlay_state(getattr(unreal.ALS_OverlayState, ENUM))
print(1)
'''

ENUMS = {"Rifle": "RIFLE", "Pistol 1H": "PISTOL_ONE_HANDED", "Pistol 2H": "PISTOL_TWO_HANDED", "Bow": "BOW", "Torch": "TORCH",
         "Binoculars": "BINOCULARS", "Box": "BOX", "Barrel": "BARREL"}


def reference(ed, level, states):
    """{state: {"hand", "local"}} from ALS's own character."""
    ed.run(f"LEVEL = {level!r}" + chr(10) + START)
    time.sleep(6)
    out = {}
    try:
        for st in states:
            if st not in ENUMS:
                continue
            ed.run(f"ENUM = {ENUMS[st]!r}" + chr(10) + SET_REF)
            time.sleep(1.5)
            out[st] = ed.run(REL)
    finally:
        ed.run(STOP)
    time.sleep(3)
    return out


STOP = r'''
import unreal
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).editor_request_end_play()
print(1)
'''

TWO_HANDED = {"Box", "Barrel", "Rifle", "Pistol 2H", "Bow"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("level")
    ap.add_argument("--states", default="Default,Rifle,Pistol 1H,Pistol 2H,Bow,Torch,Binoculars,Box,Barrel")
    ap.add_argument("--url", default="http://127.0.0.1:8001/mcp")
    ap.add_argument("--shots", default="")
    ap.add_argument("--ref-level", help="a level with ALS's own character: compare the prop's place in the hand with it")
    a = ap.parse_args()
    ed = Editor(a.url)
    ref = reference(ed, a.ref_level, a.states.split(",")) if a.ref_level else {}
    ed.run(f"LEVEL = {a.level!r}\n" + START)
    time.sleep(6)
    ok, obs = True, []
    try:
        for state in a.states.split(","):
            ed.run(f"STATE = {state!r}\n" + SET)
            time.sleep(1.5)
            shot = f"{a.shots}_{state.replace(' ', '')}" if a.shots else ""
            r = ed.run(f"SHOT = {shot!r}\n" + READ)
            obj = r.get("static") or r.get("skeletal")
            if state == "Default":
                good = obj is None
                obs.append(f"{'ok' if good else 'FAIL'}: {state}: hands empty ({obj})")
            elif not obj:
                good = False
                obs.append(f"FAIL: {state}: nothing in the hand")
            elif state in ref:
                ours = ed.run(REL)
                d = sum((ours["local"][k] - ref[state]["local"][k]) ** 2 for k in range(3)) ** 0.5
                good = ours["hand"] == ref[state]["hand"] and d <= 5.0
                obs.append(f"{'ok' if good else 'FAIL'}: {state}: {obj} in {ours['hand']} (ALS: {ref[state]['hand']}), the prop's root "
                           f"{d:.1f} cm from where ALS's sits in the hand ({ours['local']} vs {ref[state]['local']})")
            else:
                mid = [(r["hand_l"][k] + r["hand_r"][k]) / 2 for k in range(3)]
                hand = r["hand_l"] if r.get("parent_bone", "").endswith("_l") else r["hand_r"]
                ref = mid if state in TWO_HANDED else hand
                d = sum((r["centre"][k] - ref[k]) ** 2 for k in range(3)) ** 0.5
                # within the object's own half size (a rifle's centre lies along it, a box's between the palms)
                good = d <= max(r["extent"], 10.0) + 5.0
                obs.append(f"{'ok' if good else 'FAIL'}: {state}: {obj} on {r.get('parent_bone')}, centre {d:.1f} cm from "
                           f"{'the hands midpoint' if state in TWO_HANDED else 'the hand'} (half size {r['extent']:.0f})")
            ok = ok and good
    finally:
        ed.run(STOP)
    print("\n".join(obs))
    print("HELD RESULT", "PASS" if ok else "FAIL")


if __name__ == "__main__":
    main()
