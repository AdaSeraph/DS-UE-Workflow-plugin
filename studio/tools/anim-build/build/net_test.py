"""net_test.py <level> [--url http://127.0.0.1:8001/mcp]

ALS's replication on a built character, in PIE with a listen server and one client (two worlds in one editor):
the client's own character is driven from the client world (rotation mode, gait, overlay state, ragdoll, roll), and
the same character as the server and the other machine see it is read back. Prints observations and
"NET RESULT PASS|FAIL". Nothing is saved; the editor's play settings are put back.
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from mcp_client import Editor  # noqa: E402

SETUP = r'''
import unreal, json
les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
ST = unreal.__dict__.setdefault("_anim_build_net", {})
les.load_level(LEVEL)
unreal.SystemLibrary.execute_console_command(None, "p.NetShowCorrections 1")
# the play settings are private to Python: the plugin's helper (1 = listen server, 2 players)
ST["old"] = list(unreal.AnimBuildGraphLibrary.set_play_net_mode(1, 2))
les.editor_request_begin_play()
print("started")
'''

PROBE = r'''
import unreal, json
ST = unreal.__dict__.setdefault("_anim_build_net", {})
worlds = unreal.EditorLevelLibrary.get_pie_worlds(False)
out = []
for w in worlds:
    row = {"world": w.get_name(), "net": str(unreal.SystemLibrary.is_server(w)), "pawns": []}
    for p in unreal.GameplayStatics.get_all_actors_of_class(w, unreal.Character):
        if not hasattr(p, "rotation_mode") or p.get_actor_label() == "NPC":
            continue
        ai = p.get_component_by_class(unreal.SkeletalMeshComponent).get_anim_instance()
        row["pawns"].append({"name": p.get_name(), "local": bool(p.is_locally_controlled()), "role": str(p.get_local_role()).split(".")[-1].split(":")[0],
                             "mode": str(p.get_editor_property("rotation_mode")).split(".")[-1].split(":")[0],
                             "gait": str(p.get_editor_property("desired_gait")).split(".")[-1].split(":")[0],
                             "overlay": int(p.get_editor_property("overlay_index")),
                             "anim_overlay": int(ai.get_editor_property("overlay_index")) if ai else -1,
                             "overlays": len(ai.get_editor_property("overlay_names")) if ai else 0,
                             "action": str(p.get_editor_property("action")).split(".")[-1].split(":")[0],
                             "aim_yaw": round(p.get_editor_property("replicated_control_rotation").yaw, 1),
                             "state": str(ai.get_editor_property("debug_state")) if ai else ""})
    out.append(row)
print(json.dumps(out))
'''

DRIVE = r'''
import unreal
# by the keyboard, as a player: InjectKey queues the key on the client's controller and its bindings run in the game's
# own input tick. A function called from editor script runs actors' Server RPCs in place (the editor's script
# execution guard): driven by calls, the client changed itself and the server never heard of it
done = []
for w in unreal.EditorLevelLibrary.get_pie_worlds(False):
    if unreal.SystemLibrary.is_server(w):
        continue
    pc = unreal.GameplayStatics.get_player_controller(w, 0)
    if not pc:
        continue
    for key, down in KEYS:
        unreal.AnimBuildGraphLibrary.inject_key(pc, key, down)
    LOOK
    done.append(pc.get_name())
print(done)
'''

# simulated latency for the movement step (PIE net emulation, both ways): with none, the gait RPC lands at once and
# an unpredicted gait change is never caught
LAG_MS = 150
LAG = r'''
import unreal
for w in unreal.EditorLevelLibrary.get_pie_worlds(False):
    unreal.SystemLibrary.execute_console_command(w, "NetEmulation.PktLag MS")
print(1)
'''

CORRECTIONS = r'''
import unreal, os, json
f = os.path.join(unreal.Paths.project_log_dir(), os.path.basename(unreal.Paths.get_project_file_path()).replace(".uproject", ".log"))
t = open(f, encoding="utf-8", errors="ignore").read()
print(json.dumps([t.count("*** Client: Error for"), t.count("*** Server: Error for")]))
'''

STOP = r'''
import unreal
ST = unreal.__dict__.setdefault("_anim_build_net", {})
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).editor_request_end_play()
if ST.get("old"):
    unreal.AnimBuildGraphLibrary.set_play_net_mode(ST["old"][0], ST["old"][1])
print("stopped")
'''

# [name, keys [[key, pressed]], look yaw or None, what must match on the client and the server]
STEPS = [
    ("rotation mode (Q)", [["Q", True], ["Q", False]], None, "mode"),
    ("walk gait (LeftAlt held)", [["LeftAlt", True]], None, "gait"),
    ("next overlay state (E)", [["E", True], ["E", False]], None, "overlay"),
    ("look 90 deg right", [], 90.0, "aim_yaw"),
    ("ragdoll (R)", [["R", True], ["R", False]], None, "action"),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("level")
    ap.add_argument("--url", default="http://127.0.0.1:8001/mcp")
    a = ap.parse_args()
    ed = Editor(a.url)
    ed.run(f"LEVEL = {a.level!r}\n" + SETUP)
    probe = lambda: ed.run(PROBE) or []
    obs, ok = [], True
    try:
        for _ in range(90):
            time.sleep(2)
            ws = probe()
            if len(ws) >= 2 and all(len(w_["pawns"]) >= 2 for w_ in ws):
                break
        else:
            print("NET RESULT FAIL: the client never joined (worlds: %s)" % ws)
            return
        time.sleep(3)
        client_pawn = None
        before = None
        # moving with gait changes (run -> sprint -> walk): the client's moves predicted, or corrected by the server
        # (ALS's movement component sends the allowed gait with each move). Corrections counted from the log
        # (p.NetShowCorrections: "*** Client: Error for ...")
        ed.run(LAG.replace("MS", str(LAG_MS)))
        time.sleep(1.0)
        c0 = ed.run(CORRECTIONS)
        for keys, wait in (([["W", True]], 1.5), ([["LeftShift", True]], 1.5), ([["LeftShift", False], ["LeftAlt", True]], 1.5),
                           ([["LeftAlt", False], ["W", False]], 1.5)):
            ed.run(DRIVE.replace("KEYS", json.dumps(keys).replace("true", "True").replace("false", "False")).replace("LOOK", "pass"))
            time.sleep(wait)
        c1 = ed.run(CORRECTIONS)
        ed.run(LAG.replace("MS", "0"))
        ws = probe()
        moved = [w_["pawns"] for w_ in ws]
        n_corr = c1[0] - c0[0]
        good = n_corr <= 3
        ok = ok and good
        obs.append(f"{'ok' if good else 'FAIL'}: moving with gait changes (run, sprint, walk), {LAG_MS} ms lag: {n_corr} server corrections on the client "
                   f"(server-side errors {c1[1] - c0[1]})")
        for name, keys, look, field in STEPS:
            look_code = "pc.set_control_rotation(unreal.Rotator(roll=0, pitch=0, yaw=%s))" % look if look is not None else "pass"
            ws = probe()
            client = next(w_ for w_ in ws if w_["net"] == "False")
            before = next((p_ for p_ in client["pawns"] if p_["local"]), {})
            ed.run(DRIVE.replace("KEYS", json.dumps(keys).replace("true", "True").replace("false", "False")).replace("LOOK", look_code))
            time.sleep(2.5)
            ws = probe()
            client = next(w_ for w_ in ws if w_["net"] == "False")
            mine = next((p_ for p_ in client["pawns"] if p_["local"]), None)
            server = next(w_ for w_ in ws if w_["net"] == "True")
            # the client's character as the server sees it: the one not controlled there
            theirs = next((p_ for p_ in server["pawns"] if not p_["local"]), None)
            if not mine or not theirs:
                ok = False
                obs.append(f"FAIL: {name}: pawns not found ({ws})")
                continue
            if field == "aim_yaw":
                good = abs(((theirs["aim_yaw"] - look) + 180.0) % 360.0 - 180.0) <= 5.0
            else:
                good = mine[field] != before.get(field) and theirs[field] == mine[field]
                if field == "overlay":
                    good = good and theirs["anim_overlay"] == mine[field]
                    if mine.get("overlays", 0) < 2:
                        obs.append(f"skipped: {name}: the build has no overlay states")
                        continue
            ok = ok and good
            obs.append(f"{'ok' if good else 'FAIL'}: {name}: {field} {before.get(field)} -> client {mine[field]}, server {theirs[field]}"
                       f" (server state {theirs['state']}, client state {mine['state']})")
        # the other way: the server's own character as the client sees it (a simulated proxy) plays its anim graph
        ws = probe()
        client = next(w_ for w_ in ws if w_["net"] == "False")
        proxy = next((p_ for p_ in client["pawns"] if not p_["local"]), None)
        good = bool(proxy and proxy["role"].startswith("ROLE_SIMULATED") and proxy["state"])
        ok = ok and good
        obs.append(f"{'ok' if good else 'FAIL'}: the server's character on the client: {proxy}")
    finally:
        ed.run(STOP)
    print("\n".join(obs))
    print("NET RESULT", "PASS" if ok else "FAIL")


if __name__ == "__main__":
    main()
