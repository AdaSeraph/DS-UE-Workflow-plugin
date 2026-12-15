# Runs INSIDE the editor. Overlay poses for the ALS-GASP layering (build_overlays.py prepends PARAMS and MODE).
# MODE "sample": component-space transforms of PARAMS["bones"] and the Layering_* / Enable_* curve values of each
#   pose in PARAMS["poses"] ([[object path, time], ...]) at its time.
# MODE "write": for each [source path, time, {curve: value}, name] in PARAMS["writes"], a copy under PARAMS["folder"]
#   (AS_<build>_<name>) with those curves keyed on every frame, as GASPALS' Create_LayeringCurves modifier does.
# Writes ONLY under /Game/_AnimBuild/.
import json
import unreal

AL = unreal.AnimationLibrary
EA = unreal.EditorAssetLibrary
FLOAT = unreal.RawCurveTrackTypes.RCT_FLOAT
WORLD = unreal.AnimPoseSpaces.WORLD
P = PARAMS


def curve_at(seq, name, t):
    times, vals = AL.get_float_keys(seq, name)
    if not times:
        return None
    i = min(range(len(times)), key=lambda k: abs(times[k] - t))
    return float(vals[i])


if MODE == "sample":
    opts = unreal.AnimPoseEvaluationOptions()
    out = {}
    for path, t in P["poses"]:
        seq = unreal.load_asset(path.split(".")[0])
        if not seq:
            out[path] = {"error": "not found"}
            continue
        pose = unreal.AnimPoseExtensions.get_anim_pose_at_time(seq, float(t), opts)
        names = {str(n) for n in unreal.AnimPoseExtensions.get_bone_names(pose)}
        bones = {}
        for b in P["bones"]:
            if b in names:
                x = unreal.AnimPoseExtensions.get_bone_pose(pose, b, WORLD)
                q = x.rotation
                bones[b] = {"pos": [round(x.translation.x, 2), round(x.translation.y, 2), round(x.translation.z, 2)],
                            "rot": [q.x, q.y, q.z, q.w]}
        curves = {}
        for c in [str(c) for c in AL.get_animation_curve_names(seq, FLOAT)]:
            if c.startswith(("Layering_", "Enable_")):
                v = curve_at(seq, c, float(t))
                if v is not None:
                    curves[c] = round(v, 3)
        out[path] = {"bones": bones, "curves": curves, "length": seq.get_play_length() if hasattr(seq, "get_play_length") else None}
    print(json.dumps(out))
elif MODE == "write":
    F = P["folder"]
    if not F.startswith("/Game/_AnimBuild/"):
        raise RuntimeError(f"refusing to write outside /Game/_AnimBuild/: {F}")
    made = {}
    for src, t, curves, name in P["writes"]:
        path = f"{F}/AS_{P['name']}_{name}"
        if EA.does_asset_exist(path):
            EA.delete_asset(path)
        copy = EA.duplicate_asset(src.split(".")[0], path)
        if not copy:
            raise RuntimeError(f"could not copy {src} to {path}")
        n = max(1, AL.get_num_keys(copy))
        times = sorted({AL.get_time_at_frame(copy, i) for i in range(n)})
        for c, v in curves.items():
            if AL.does_curve_exist(copy, c, FLOAT):
                AL.remove_curve(copy, c, False)
            AL.add_curve(copy, c, FLOAT, False)
            AL.add_float_curve_keys(copy, c, times, [float(v)] * len(times))
        EA.save_asset(path, only_if_is_dirty=False)
        made[name] = copy.get_path_name()
    print(json.dumps(made))
