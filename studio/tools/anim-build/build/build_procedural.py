"""Stage D, procedural branch: build a Locomotor + PBIK Control Rig, and the ABP that runs it, for one profiled rig.

python build_procedural.py <intake_dir> <skeleton path> --folder /Game/_AnimBuild/<Name> --name <Name>

Gait settings come from the rig's size (pelvis height), never from a reference rig, so a comparison with a
hand-made rig shows what still needs tuning.
"""
import argparse, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from mcp_client import Editor  # noqa: E402


def settings_for(prof):
    ph = prof["pelvis_height"]
    return {
        "collision_radius": round(0.05 * ph, 1),
        "pbik_iterations": 20,
        # Values are centimeters per second in the Locomotor unit.  Keep the
        # procedural test pawn in the same scale as the sample CMC.
        "movement": {"SpeedMax": 350.0, "SpeedMin": 350.0, "PhaseSpeedMax": 1.3, "PhaseSpeedMin": 1.3,
                     "Acceleration": 600.0, "Deceleration": 1000.0, "MinimumStepLength": round(0.05 * ph, 1)},
        "stepping": {"StepHeight": round(0.5 * ph, 1), "MaxCollisionHeight": round(0.5 * ph, 1),
                     "bEnableFootCollision": "True", "bEnableGroundCollision": "True"},
        "pelvis": {"BobOffset": round(0.1 * ph, 1), "LeadAmount": 2.0, "OrientToGroundPitch": 1.0, "OrientToGroundRoll": 1.0},
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("intake")
    ap.add_argument("skeleton")
    ap.add_argument("--folder", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--url", default="http://127.0.0.1:8011/mcp")
    a = ap.parse_args()
    if not a.folder.startswith("/Game/_AnimBuild/"):
        sys.exit("NOT DONE: builds go under /Game/_AnimBuild/ only")
    prof = next(p for p in json.load(open(os.path.join(a.intake, "profiles.json"), encoding="utf-8"))["profiles"]
                if p["path"] == a.skeleton)
    skel = next(s for s in json.load(open(os.path.join(a.intake, "skeletons.json"), encoding="utf-8"))["skeletons"]
                if s["path"] == a.skeleton)
    params = {"folder": a.folder, "name": a.name, "mesh": skel["mesh"], "root": prof["root"], "pelvis": prof["pelvis"],
              "foot_sets": prof["foot_sets"], "settings": settings_for(prof)}
    code = f"PARAMS = {json.dumps(params)}\n" + open(os.path.join(HERE, "locomotor_editor.py"), encoding="utf-8").read()
    ed = Editor(a.url)
    res = ed.run(code, may_write=(a.folder,))
    rig_class = f"/Script/ControlRig.ControlRigBlueprintGeneratedClass'{a.folder}/CR_{a.name}.CR_{a.name}_C'"
    abp = {"folder": a.folder, "name": a.name, "skeleton": a.skeleton, "rig_class": rig_class}
    abp_code = open(os.path.join(HERE, "abp_controlrig_editor.py"), encoding="utf-8").read()
    res["abp"] = ed.run(f"PARAMS = {json.dumps(abp)}\n" + abp_code, may_write=(a.folder,))
    print(json.dumps(res, indent=1))
    json.dump({"params": params, "result": res}, open(os.path.join(a.intake, f"build_{a.name}.json"), "w"), indent=1)
    print("BUILD RESULT", "DONE" if res and res.get("created") else "NOT DONE")


if __name__ == "__main__":
    main()
