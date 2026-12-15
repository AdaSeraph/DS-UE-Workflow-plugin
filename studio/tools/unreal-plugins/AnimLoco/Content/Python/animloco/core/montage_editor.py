# Runs INSIDE the editor. One AnimMontage per clip in PARAMS["clips"], on PARAMS["slot"], with the given blend times.
# A clip missing the contact curves foot placement reads (PARAMS["contact_curves"]) is copied and given them first.
# Writes ONLY under /Game/_AnimBuild/. Re-running updates the same montages in place: deleting an existing montage
# (EditorAssetLibrary.delete_asset) hung the 5.8.4 editor's game thread twice in a row (2026-11-20, right after
# "Force Deleting 1 Package"), so an asset that exists is reused, never deleted.
import json
import unreal

EA = unreal.EditorAssetLibrary
P = PARAMS
F = P["folder"]
if not F.startswith("/Game/_AnimBuild/"):
    raise RuntimeError(f"refusing to write outside /Game/_AnimBuild/: {F}")
AL = unreal.AnimationLibrary
FLOAT = unreal.RawCurveTrackTypes.RCT_FLOAT
RATE = 30.0


def contacts(seq, feet):
    """Per-foot contact (1 planted, 0 swinging) from the clip's own foot motion, root motion included: a planted
    foot sits near its lowest and barely moves. Same rule as the intake's foot contacts."""
    L = seq.get_play_length()
    n = max(2, int(L * RATE) + 1)
    times = [L * i / (n - 1) for i in range(n)]
    opts = unreal.AnimPoseEvaluationOptions()
    pos = {f: [] for f in feet}
    for t in times:
        pose = unreal.AnimPoseExtensions.get_anim_pose_at_time(seq, t, opts)
        for f in feet:
            p = unreal.AnimPoseExtensions.get_bone_pose(pose, f, unreal.AnimPoseSpaces.WORLD).translation
            pos[f].append((p.x, p.y, p.z))
    first, last = pos[feet[0]][0], pos[feet[0]][-1]
    v_avg = ((last[0] - first[0]) ** 2 + (last[1] - first[1]) ** 2) ** 0.5 / max(L, 1e-3)
    dt = L / (n - 1)
    out = {}
    for f, p in pos.items():
        zs = [x[2] for x in p]
        zlo, zrng = min(zs), max(zs) - min(zs)
        vals = []
        for i in range(n):
            j = min(i, n - 2)
            v = sum((p[j + 1][k] - p[j][k]) ** 2 for k in range(3)) ** 0.5 / dt
            vals.append(1.0 if v <= max(20.0, 0.25 * v_avg) and zs[i] - zlo <= 0.3 * zrng + 2.0 else 0.0)
        out[f] = (times, vals)
    return out


def with_contact_curves(seq, clip_name):
    """The clip itself if it has every contact curve, else a copy under F with them added."""
    need = P.get("contact_curves") or {}
    if not need or all(AL.does_curve_exist(seq, c, FLOAT) for c in need.values()):
        return seq, None
    path = f"{F}/AS_{P['name']}_{clip_name}"
    copy = unreal.load_asset(path) if EA.does_asset_exist(path) else EA.duplicate_asset(seq.get_path_name().split(".")[0], path)
    if not copy:
        raise RuntimeError(f"could not copy {seq.get_path_name()} to {path}")
    planted = {}
    for foot, (times, vals) in contacts(copy, list(need)).items():
        c = need[foot]
        if not AL.does_curve_exist(copy, c, FLOAT):
            AL.add_curve(copy, c, FLOAT, False)
        AL.add_float_curve_keys(copy, c, times, vals)
        planted[c] = round(sum(vals) / len(vals), 2)
    EA.save_asset(path, only_if_is_dirty=False)
    return copy, planted


out = []
for clip in P["clips"]:
    seq = unreal.load_asset(clip.split(".")[0])
    if not isinstance(seq, unreal.AnimSequence):
        raise RuntimeError(f"not an AnimSequence: {clip}")
    seq, planted = with_contact_curves(seq, clip.rsplit(".", 1)[-1].strip("_"))
    name = "AM_" + P["name"] + "_" + clip.rsplit(".", 1)[-1].strip("_")
    path = f"{F}/{name}"
    m = unreal.load_asset(path) if EA.does_asset_exist(path) else None
    if m is not None:
        # reuse it if it already plays this clip; another clip under the same name would need a new name
        srcs = [seg.get_editor_property("anim_reference") for t in m.get_editor_property("slot_anim_tracks")
                for seg in t.get_editor_property("anim_track").get_editor_property("anim_segments")]
        if not srcs or srcs[0] != seq:
            raise RuntimeError(f"{path} exists and plays {srcs[0].get_path_name() if srcs and srcs[0] else None}, not {seq.get_path_name()}")
    else:
        f = unreal.AnimMontageFactory()
        f.set_editor_property("source_animation", seq)
        f.set_editor_property("target_skeleton", seq.get_editor_property("skeleton"))
        m = unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, F, unreal.AnimMontage, f)
    if not m:
        raise RuntimeError(f"could not create {path}")
    for prop, t in (("blend_in", P["blend_in"]), ("blend_out", P["blend_out"])):
        ab = m.get_editor_property(prop)  # unreal.AlphaBlend takes no constructor arguments: edit the montage's own
        ab.set_editor_property("blend_time", t)
        m.set_editor_property(prop, ab)
    # the factory's single slot track is named DefaultGroup.DefaultSlot; set it explicitly
    tracks = m.get_editor_property("slot_anim_tracks")
    for t in tracks:
        t.set_editor_property("slot_name", P["slot"])
    m.set_editor_property("slot_anim_tracks", tracks)
    EA.save_asset(path, only_if_is_dirty=False)
    out.append({"montage": f"{path}.{name}", "clip": clip, "length": round(m.get_play_length(), 3),
                "slots": [str(t.get_editor_property("slot_name")) for t in m.get_editor_property("slot_anim_tracks")],
                "root_motion": bool(seq.get_editor_property("enable_root_motion")),
                "source": seq.get_path_name(), "contact_curves_added": planted})
print(json.dumps({"montages": out}))
