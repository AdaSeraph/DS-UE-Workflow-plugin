"""Stage D: character, game mode and test level for a built rig, sized from the rig profile.

python build_character.py <intake_dir> <skeleton path> --folder /Game/_AnimBuild/<Name> --name <Name> --anim-class <ABP class path>
       [--parent <character class> --props <json> --camera-states <json> --footstep-sound/-decal/-table <asset>]
       [--overlays <intake>/overlays_<N>.json [--start-overlay <name>] [--prop <word>=<mesh>@<socket> ...]] [--update]

The character derives from AAnimBuildCharacter (plugin): playable by hand in PIE (WASD, mouse, Space; E / Q / F /
right mouse for the overlays listed by --overlays). --prop puts a mesh on a socket of the character mesh for every
overlay whose name has a word starting with <word> (GASPALS: rifle=.../M4A1@overlay_rifle): props are named for
what they are (M4A1, M9), not for the pose, so the match is given, not guessed. --update reparents and refills an existing build's character
instead of making a new one (the game mode and level are left as they are).
"""
import argparse, json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from mcp_client import Editor  # noqa: E402

G = 980.0


def gait_speeds(a):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import build_chooser
    man = json.load(open(os.path.join(a.intake, "manifest.json"), encoding="utf-8"))["anims"]
    parts = a.prefix.split("_")
    style, stance = (parts[0], parts[1].lower()) if len(parts) > 1 else ("", parts[0].lower())
    out = build_chooser.directional_speeds(man, a.skeleton, style, "stand" if stance == "stand" else stance)
    crouch = build_chooser.directional_speeds(man, a.skeleton, style, "crouch", any_gait=True)
    # crouched: every crouched loop by direction (GASPALS' CrouchSpeeds 225 / 200 / 180)
    if crouch.get("all"):
        out["crouch"] = crouch["all"]
    return out


def sizes(prof):
    leg = prof["pelvis_height"]
    fx, fy = prof["forward"][0], prof["forward"][1]
    return {
        # Character forward is +X: rotate the mesh so the rig's own forward points there
        "mesh_yaw": round(-math.degrees(math.atan2(fy, fx)), 1),
        "capsule_half_height": round(max(0.5 * leg, 40.0), 1),
        "capsule_radius": round(max(0.25 * leg, 20.0), 1),
        # a walk at Froude number 0.5: v = sqrt(Fr * g * leg length)
        "max_walk_speed": round(math.sqrt(0.5 * G * leg), 1),
        "camera_distance": round(3.0 * prof["height"], 1),
        # GASPALS' camera rigs as its camera sits in PIE (CBP_SandboxCharacter, pelvis 93 cm: the pivot 120 cm above
        # the feet, the camera 225 cm back standing and 275 at its 500 cm/s run, 60 right, field of view 80; aiming
        # 42 closer, 65 right, 5 higher, 70; crouched the pivot 70 above the feet), in pelvis heights: over the
        # right shoulder, so the character does not cover what it aims at
        "camera": {"default": {"pivot_up": 1.29, "arm": 2.42, "right": 0.645, "fov": 80.0},
                   "aim": {"pivot_up": 1.35, "arm": 1.97, "right": 0.70, "fov": 70.0},
                   "crouch_up": 0.756, "speed_arm": 0.54, "pelvis_height": prof.get("pelvis_height") or 0.5 * prof["height"]},
        "floor_scale": round(max(50.0, prof["height"] / 4), 1),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("intake")
    ap.add_argument("skeleton")
    ap.add_argument("--folder", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--anim-class", required=True)
    ap.add_argument("--overlays", help="overlays_<N>.json: the poses E / Q step through in PIE")
    ap.add_argument("--start-overlay", help="with --overlays: the overlay shown at BeginPlay (its name; default the first)")
    ap.add_argument("--prop", action="append", default=[], help="<word>=<mesh path>@<socket>: the prop of the overlays named <word>*")
    ap.add_argument("--prefix", default="Stand", help="database group prefix the gait speeds are read for (build_chooser.py --prefix)")
    ap.add_argument("--update", action="store_true", help="reparent and refill the existing BP_<Name>")
    ap.add_argument("--parent", help="character class path (default AnimBuildCharacter), e.g. /Script/AnimBuildRuntime.AnimBuildALSCharacter")
    ap.add_argument("--camera-states", help="camera_states.json: ALS camera parameters per state (intake/camera_states.py)")
    ap.add_argument("--footstep-sound", help="a SoundBase asset path for the default surface's footsteps")
    ap.add_argument("--footstep-decal", help="a decal material for the footprints")
    ap.add_argument("--footstep-table", help="a footstep data table (ALS's FootstepDataTable): the decal's size and its "
                    "rotation / location offset from the foot")
    ap.add_argument("--props", default="{}", help="JSON: class-default properties of the character to set (snake_case)")
    ap.add_argument("--max-walk-speed", type=float, help="override the speed derived from the leg length")
    ap.add_argument("--url", default="http://127.0.0.1:8000/mcp")
    a = ap.parse_args()
    if not a.folder.startswith("/Game/_AnimBuild/"):
        sys.exit("NOT DONE: builds go under /Game/_AnimBuild/ only")
    prof = next(p for p in json.load(open(os.path.join(a.intake, "profiles.json"), encoding="utf-8"))["profiles"]
                if p["path"] == a.skeleton)
    skel = next(s for s in json.load(open(os.path.join(a.intake, "skeletons.json"), encoding="utf-8"))["skeletons"]
                if s["path"] == a.skeleton)
    entries = json.load(open(a.overlays, encoding="utf-8"))["overlays"] if a.overlays else []
    props = [(w.lower(), *ms.rsplit("@", 1)) for w, _, ms in (p.partition("=") for p in a.prop)]
    if any(len(p) != 3 for p in props):
        sys.exit("NOT DONE: --prop is <word>=<mesh path>@<socket>")

    def prop_of(name):
        words = name.lower().split("_")
        return next(([m, s] for w, m, s in props if any(t.startswith(w) for t in words)), [None, None])
    overlays = [[e["anim"], e["time"], *prop_of(e["name"])] for e in entries]
    ov_json = json.load(open(a.overlays, encoding="utf-8")) if a.overlays else {}
    anim_of = {e["name"]: e["anim"] for e in entries}
    # GASPALS-style overlay sets: a pose per mode x slot (overlay_sets.SLOTS), its prop by the set's name
    import overlay_sets
    overlay_set_rows = [{"name": s["name"], "can_aim": s["can_aim"], "prop": prop_of("Pose_" + s["name"]),
                         "poses": [anim_of.get(s["table"].get(f"{m}_{sl}")) for m in overlay_sets.MODES for sl in overlay_sets.SLOTS],
                         "sweep": s.get("sweep") or [None, None]}
                        for s in ov_json.get("sets") or []]
    overlay_styles = ov_json.get("styles") or []
    names = [s["name"] for s in overlay_set_rows] if overlay_set_rows else [e["name"] for e in entries]
    if a.start_overlay and a.start_overlay not in names:
        sys.exit(f"NOT DONE: no overlay {a.start_overlay} in {a.overlays}")
    params = {"folder": a.folder, "name": a.name, "mesh": skel["mesh"], "anim_class": a.anim_class, **sizes(prof),
              "overlays": overlays, "overlay_sets": overlay_set_rows, "overlay_styles": overlay_styles,
              # each overlay's idle variant (build_overlays.py pairs _Move with _Idle), shown while standing still
              "overlay_idles": [[e["idle"]["anim"], e["idle"]["time"]] if e.get("idle") else None for e in entries],
              "start_overlay": names.index(a.start_overlay) if a.start_overlay else 0,
              # walk / run / sprint speeds forward / sideways / backwards: the pack's loops by direction
              # (build_chooser.directional_speeds). A gait without loops gets 0 (not offered); no walk loops: the
              # leg-length walk speed above (an ALS-style build, --parent, sets its gait speeds through --props instead)
              "gait_speeds": gait_speeds(a) if not a.parent else {},
              "update": a.update,
              "parent": a.parent, "props": json.loads(a.props)}
    if a.max_walk_speed:
        params["max_walk_speed"] = a.max_walk_speed
    # the test routes run up to ~15 s straight from the centre: a pack whose run is fast (GASP 500 cm/s) left the 50 m
    # floor mid-route and "never landed" after a jump
    top = max([v for k, v in params["props"].items() if k.endswith("_speed") and isinstance(v, (int, float))] or [0.0])
    params["floor_scale"] = round(max(params["floor_scale"], 2.2 * 15.0 * top / 100.0), 1)
    # ALS crouches its 90 cm capsule to 60: the same share here, never under the radius
    params["crouched_half_height"] = round(max(params["capsule_radius"], params["capsule_half_height"] * 60.0 / 90.0), 1)
    # ledges for the mantle routes, as high as the pack's mantles climb, off the other routes' paths: the low one at -X,
    # the high one at -Y (pie_test.py --action mantle_low / mantle_high walk into them)
    # ALS's kit with an ALS-style character: its camera manager (through the player controller), footstep effects,
    # camera states, an AI character and a moving ledge for the routes that test them
    if (a.parent or "").endswith("AnimBuildALSCharacter"):
        params["player_controller"] = "/Script/AnimBuildRuntime.AnimBuildALSPlayerController"
        params["ai_npc"] = {"x": 900.0, "y": 900.0}
        if a.camera_states:
            params["camera_states"] = json.load(open(a.camera_states))
        if a.footstep_sound or a.footstep_decal:
            params["footstep_fx"] = [{"sound": a.footstep_sound, "decal": a.footstep_decal, "table": a.footstep_table}]
    ledges = []
    for key, at in (("mantle_low_z", (-500.0, 0.0)), ("mantle_high_z", (0.0, -500.0))):
        z = params["props"].get(key)
        if z:
            ledges.append({"x": at[0], "y": at[1], "height": round(-z[0], 1)})
    params["ledges"] = ledges
    if ledges and (a.parent or "").endswith("AnimBuildALSCharacter"):
        # the low ledge's height again, on a 2 m platform pie_test.py moves while it is climbed (between the other two, off every route)
        params["moving_ledge"] = {"x": -500.0, "y": -500.0, "height": ledges[0]["height"]}
    for n, o in zip(names, overlays):
        print(f"overlay {n}: prop {o[2].rsplit('/', 1)[-1] if o[2] else '-'} on {o[3] or '-'}")
    code = f"PARAMS = {json.dumps(params)}\n" + open(os.path.join(HERE, "character_editor.py"), encoding="utf-8").read()
    res = Editor(a.url).run(code, may_write=(a.folder,))
    print(json.dumps(res, indent=1))
    print("BUILD RESULT", "DONE" if res and (res.get("level") or res.get("updated")) else "NOT DONE")


if __name__ == "__main__":
    main()
