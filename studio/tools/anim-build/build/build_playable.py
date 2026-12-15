"""Stage D, playable: makes a built character drivable by a player. Reparents its Blueprint to AAnimBuildCharacter
(Enhanced Input actions and key mappings in code: an animation-only project has no input assets), gives it the
pack's gait speeds, the attack montages and the slide component.

python build_playable.py <intake_dir> <skeleton path> --bp /Game/_AnimBuild/<N>/BP_<N> --prefix Neutral_Stand
                         [--attack <intake>/attack_<abp>.json]

Movement: the character's own CMC acceleration / friction / braking, applied every tick (--gasp-movement: GASP's).
Gaits: each takes the pack's loop speeds forward / sideways / backward (GASP's WalkSpeeds / RunSpeeds / SprintSpeeds:
one speed for every direction makes a run that faces its movement as slow as a sideways strafe, and motion matching
then picks strafe loops where GASP picks its turn clips). The character strafes by default, as GASP's; the capsule
turns at once and the animation graph turns the body behind it. Prints the settings and one line:
PLAYABLE RESULT DONE | NOT DONE
"""
import argparse, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
from mcp_client import Editor  # noqa: E402
from build_chooser import gait_speeds  # noqa: E402

# GASP SandboxCharacter_CMC's UpdateMovement_PreCMC. Not the default: with acceleration 800 this build's starts (stride
# warping off) moved the pelvis against the capsule at 150-185 cm/s for ~0.2 s, where GASP's own character (stride
# warping on) does not; the default keeps the character's own movement settings, the ones the PIE checks were run on
GASP_MOVEMENT = {"max_acceleration": 800.0, "ground_friction": 5.0, "braking_deceleration_moving": 500.0,
                 "braking_deceleration_stopping": 2000.0}

EDITOR = r'''
import unreal, json
P = PARAMS
bp = unreal.load_asset(P["bp"])
out = {"bp": P["bp"]}
cls = unreal.AnimBuildCharacter.static_class()
if not isinstance(unreal.get_default_object(bp.generated_class()), unreal.AnimBuildCharacter):
    unreal.BlueprintEditorLibrary.reparent_blueprint(bp, cls)
    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    out["reparented"] = True
sds = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem)
hs = sds.k2_gather_subobject_data_for_blueprint(bp)
objs = [unreal.SubobjectDataBlueprintFunctionLibrary.get_object(unreal.SubobjectDataBlueprintFunctionLibrary.get_data(h)) for h in hs]
if not any(isinstance(o, unreal.AnimBuildSlideComponent) for o in objs):
    h, fail = sds.add_new_subobject(unreal.AddNewSubobjectParams(parent_handle=hs[0], new_class=unreal.AnimBuildSlideComponent, blueprint_context=bp))
    sds.rename_subobject(h, unreal.Text("Slide"))
    out["slide_added"] = True
unreal.BlueprintEditorLibrary.compile_blueprint(bp)
cdo = unreal.get_default_object(bp.generated_class())
for g in ("walk", "run", "sprint"):
    if P["speeds"].get(g):
        cdo.set_editor_property(g + "_speeds", unreal.Vector(*P["speeds"][g]))
cdo.set_editor_property("attack_montages", [unreal.load_asset(m.split(".")[0]) for m in P["montages"]])
cmc = cdo.get_editor_property("character_movement")
mv = P["movement"] or {"max_acceleration": cmc.get_editor_property("max_acceleration"),
                       "ground_friction": cmc.get_editor_property("ground_friction"),
                       "braking_deceleration_moving": cmc.get_editor_property("braking_deceleration_walking"),
                       "braking_deceleration_stopping": cmc.get_editor_property("braking_deceleration_walking")}
for k, v in mv.items():
    if k != "rotation_rate_yaw":
        cdo.set_editor_property(k, v)
out["movement"] = mv
unreal.BlueprintEditorLibrary.compile_blueprint(bp)
out["saved"] = unreal.EditorAssetLibrary.save_asset(P["bp"], only_if_is_dirty=False)
cdo = unreal.get_default_object(bp.generated_class())
out["parent_ok"] = isinstance(cdo, unreal.AnimBuildCharacter)
out["walk"] = cdo.get_editor_property("character_movement").get_editor_property("max_walk_speed")
for g in ("walk", "run", "sprint"):
    v = cdo.get_editor_property(g + "_speeds")
    out[g + "_speeds"] = [v.x, v.y, v.z]
out["strafe"] = cdo.get_editor_property("strafe")
out["montages"] = [m.get_path_name() for m in cdo.get_editor_property("attack_montages") if m]
print(json.dumps(out))
'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("intake")
    ap.add_argument("skeleton")
    ap.add_argument("--bp", required=True)
    ap.add_argument("--prefix", required=True, help="the locomotion set whose gait speeds to use, e.g. Neutral_Stand")
    ap.add_argument("--attack", help="attack_<name>.json from build_attack.py: its montages go on the attack input")
    ap.add_argument("--gasp-movement", action="store_true", help="GASP's per-tick movement settings (acceleration 800, "
                    "friction 5, braking 500 / 2000) instead of the character's own")
    ap.add_argument("--url", default="http://127.0.0.1:8000/mcp")
    a = ap.parse_args()
    if not a.bp.startswith("/Game/_AnimBuild/"):
        sys.exit("NOT DONE: builds go under /Game/_AnimBuild/ only")
    man = json.load(open(os.path.join(a.intake, "manifest.json"), encoding="utf-8"))["anims"]
    parts = a.prefix.split("_")
    style, stance = (parts[0], parts[1].lower()) if len(parts) > 1 else ("", parts[0].lower())
    speeds = gait_speeds(man, a.skeleton, style, stance)
    montages = [m["montage"] for m in json.load(open(a.attack, encoding="utf-8"))["montages"]] if a.attack else []
    params = {"bp": a.bp, "speeds": speeds, "montages": montages,
              "movement": GASP_MOVEMENT if a.gasp_movement else None}
    res = Editor(a.url).run(f"PARAMS = {json.dumps(params)}\n" + EDITOR, may_write=("/Game/_AnimBuild/",))
    print(json.dumps(res, indent=1))
    ok = res.get("parent_ok") and res.get("saved") and len(res.get("montages", [])) == len(montages)
    print("PLAYABLE RESULT", "DONE" if ok else "NOT DONE")


if __name__ == "__main__":
    main()
