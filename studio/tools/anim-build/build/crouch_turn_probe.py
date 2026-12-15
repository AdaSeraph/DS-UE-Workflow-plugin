"""crouch_turn_probe.py <level> [--url ...] [--yaw 90]

Crouch, then turn the camera: the character should turn in place crouched (ALS (CLF) Turn/Rotate). Records, frame by
frame, the pelvis height above the feet, the actor yaw, the active montage and the stance values, for ours and for
ALS's character alike (prints JSON lines: t, pelvis_above_feet, yaw, montage, crouch).
"""
import argparse, json, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from mcp_client import Editor  # noqa: E402

SETUP = r'''
import unreal, json
les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
les.load_level(LEVEL)
les.editor_request_begin_play()
print(1)
'''
CROUCH = r'''
import unreal
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
p = unreal.GameplayStatics.get_player_controller(w, 0).get_controlled_pawn()
if OVERLAY:
    if hasattr(p, "set_overlay_state") and hasattr(unreal, "ALS_OverlayState"):
        p.set_overlay_state(getattr(unreal.ALS_OverlayState, OVERLAY_ENUM))
    elif hasattr(p, "set_overlay_index"):
        names = [str(n) for n in p.get_editor_property("mesh").get_anim_instance().get_editor_property("overlay_names")]
        p.set_overlay_index(names.index(OVERLAY))
if not STAND:
    p.crouch()
if not hasattr(p, "set_overlay_state") and hasattr(unreal, "AnimBuildRotationMode"):  # ours (ALS's starts in looking direction)
    p.set_rotation_mode(getattr(unreal.AnimBuildRotationMode, MODE))
elif MODE != "LOOKING_DIRECTION" and hasattr(unreal, "ALS_RotationMode"):
    p.set_rotation_mode(getattr(unreal.ALS_RotationMode, MODE))
print(1)
'''
ARM = r'''
import unreal, json
ST = unreal.__dict__.setdefault("_ct_probe", {})
ST["rec"] = []
ST["t0"] = None
def _tick(dt):
    w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
    if not w:
        return
    pc = unreal.GameplayStatics.get_player_controller(w, 0)
    p = pc.get_controlled_pawn()
    t = unreal.GameplayStatics.get_time_seconds(w)
    if ST["t0"] is None:
        ST["t0"] = t
        pc.set_control_rotation(unreal.Rotator(roll=0, pitch=0, yaw=YAW))
    m = p.get_editor_property("mesh")
    ai = m.get_anim_instance()
    fz = min(m.get_socket_location("foot_l").z, m.get_socket_location("foot_r").z)
    hz = round(m.get_socket_location("head").z - fz, 1)
    am = ai.get_current_active_montage()
    row = {"t": round(t - ST["t0"], 3), "pelvis": round(m.get_socket_location("pelvis").z - fz, 1), "head": hz, "yaw": round(p.get_actor_rotation().yaw, 1),
           "montage": am.get_name() if am else None, "crouched": bool(p.is_crouched) if hasattr(p, "is_crouched") else None}
    row["gap"] = round((m.get_socket_location("middle_03_l") - m.get_socket_location("middle_03_r")).length(), 1)
    loc_ = lambda b: m.get_socket_location(b)
    row["palm_gap"] = round((loc_("hand_l") - loc_("hand_r")).length(), 1)
    row["l_to_ik"] = round((loc_("hand_l") - loc_("ik_hand_l")).length(), 1)
    row["ik_gap"] = round((loc_("ik_hand_l") - loc_("hand_r")).length(), 1)
    row["gun_to_r"] = round((loc_("ik_hand_gun") - loc_("hand_r")).length(), 1)
    for k in ("crouch_alpha", "overlay_crouch_alpha", "debug_state", "hand_ik_alpha_l", "layer_arm_l", "layer_hand_l"):
        try:
            row[k] = ai.get_editor_property(k) if k == "debug_state" else round(ai.get_editor_property(k), 2)
        except Exception:
            pass
    if hasattr(ai, "get_curve_value"):
        try:
            row["clf"] = round(ai.get_curve_value("BasePose_CLF"), 2)
        except Exception:
            pass
    ST["rec"].append(row)
ST["h"] = unreal.register_slate_post_tick_callback(_tick)
print(1)
'''
DONE = r'''
import unreal, json
ST = unreal.__dict__.setdefault("_ct_probe", {})
unreal.unregister_slate_post_tick_callback(ST.pop("h"))
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).editor_request_end_play()
print(json.dumps(ST["rec"]))
'''

ap = argparse.ArgumentParser()
ap.add_argument("level")
ap.add_argument("--url", default="http://127.0.0.1:8001/mcp")
ap.add_argument("--yaw", type=float, default=90.0)
ap.add_argument("--out")
ap.add_argument("--stand", action="store_true", help="turn standing instead of crouched")
ap.add_argument("--overlay", default="", help="overlay state (our name, e.g. Box, Hands Tied)")
ap.add_argument("--mode", default="LOOKING_DIRECTION", help="our character's rotation mode (ALS's starts in looking direction)")
a = ap.parse_args()
ed = Editor(a.url)
ed.run(f"LEVEL = {a.level!r}" + chr(10) + SETUP)
time.sleep(5)
enum_ = (a.overlay or "").upper().replace(" ", "_").replace("1H", "ONE_HANDED").replace("2H", "TWO_HANDED")
ed.run(f"STAND = {a.stand!r}" + chr(10) + f"MODE = {a.mode!r}" + chr(10) + f"OVERLAY = {a.overlay!r}" + chr(10) + f"OVERLAY_ENUM = {enum_!r}" + chr(10) + CROUCH)
time.sleep(2.0)
ed.run(f"YAW = {a.yaw}" + chr(10) + ARM)
time.sleep(3.5)
rec = ed.run(DONE)
if a.out:
    json.dump(rec, open(a.out, "w"))
last = -9
for r in rec:
    if r["t"] - last >= 0.1:
        last = r["t"]
        print(json.dumps(r))
