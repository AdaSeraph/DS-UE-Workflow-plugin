# Runs INSIDE the Unreal Editor (sent by intake.py through Epic's MCP execute_python_code, auto_save=false).
# intake.py prepends `PARAMS = {...}` and a `MODE = "..."` line. Read-only: nothing is saved or modified;
# SkeletonModifier only copies the mesh's reference skeleton and is never committed.
import json, os
import unreal

AR = unreal.AssetRegistryHelpers.get_asset_registry()
WORLD = unreal.AnimPoseSpaces.WORLD  # component space


def cls(ad):
    return str(ad.asset_class_path.asset_name)


def obj_path(ad):
    return str(ad.package_name) + "." + str(ad.asset_name)


def assets_under(root, classes):
    ads = AR.get_assets_by_path(root, recursive=True)
    return [ad for ad in ads if cls(ad) in classes]


def vec(t):
    v = t.translation
    return [round(v.x, 3), round(v.y, 3), round(v.z, 3)]


def quat(t):
    q = t.rotation
    return [round(q.x, 5), round(q.y, 5), round(q.z, 5), round(q.w, 5)]


def mesh_for(skel_path):
    """A SkeletalMesh using this skeleton with the most bones (avoids 1-bone Proxy meshes)."""
    in_pack = [ad for r in PARAMS["roots"] for ad in assets_under(r, {"SkeletalMesh"})]
    anywhere = AR.get_assets_by_class(unreal.TopLevelAssetPath("/Script/Engine", "SkeletalMesh"))
    best_mesh, best_bones = None, -1
    seen = set()
    for ad in in_pack + list(anywhere):
        p = obj_path(ad)
        if p in seen:
            continue
        seen.add(p)
        if skel_path in str(ad.get_tag_value("Skeleton") or ""):
            try:
                m = unreal.load_asset(p)
                mod = unreal.SkeletonModifier()
                mod.set_skeletal_mesh(m)
                nb = len(mod.get_all_bone_names())
            except Exception:
                nb = 0
            if nb > best_bones:
                best_mesh, best_bones = p, nb
    return best_mesh


def write(name, data):
    os.makedirs(PARAMS["out"], exist_ok=True)
    with open(os.path.join(PARAMS["out"], name), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)


def extract_skeletons():
    skel_paths = set(obj_path(ad) for r in PARAMS["roots"] for ad in assets_under(r, {"Skeleton"}))
    # skeletons referenced by animations in the pack, even if the skeleton lives elsewhere
    for r in PARAMS["roots"]:
        for ad in assets_under(r, {"AnimSequence"}):
            tag = str(ad.get_tag_value("Skeleton") or "")
            if tag and tag != "None":
                skel_paths.add(tag.split("'")[1] if "'" in tag else tag)
    out, errors = [], []
    for sp in sorted(skel_paths):
        try:
            skel = unreal.load_asset(sp)
            mesh = mesh_for(sp)
            bones = []
            if mesh:
                # the mesh's own reference skeleton: asking it about a bone only the Skeleton asset has
                # (merged skeletons such as UEFN's) asserts out of bounds in 5.8.4
                mod = unreal.SkeletonModifier()
                mod.set_skeletal_mesh(unreal.load_asset(mesh))
                for n in [str(x) for x in mod.get_all_bone_names()]:
                    p = str(mod.get_parent_name(n))
                    t = mod.get_bone_transform(n, True)
                    bones.append({"name": n, "parent": None if p in ("None", "") else p, "pos": vec(t), "rot": quat(t)})
            else:
                pose = unreal.AnimPoseExtensions.get_reference_pose(skel)
                for n in [str(x) for x in unreal.AnimPoseExtensions.get_bone_names(pose)]:
                    t = unreal.AnimPoseExtensions.get_ref_bone_pose(pose, n, WORLD)
                    bones.append({"name": n, "parent": None, "pos": vec(t), "rot": quat(t)})
            out.append({"path": sp, "mesh": mesh, "has_parents": bool(mesh), "bones": bones})
            if not mesh:
                errors.append(f"{sp}: no SkeletalMesh uses it, bone parents unknown")
        except Exception as e:  # report and continue: one bad asset must not hide the rest
            errors.append(f"{sp}: {e}")
    write("skeletons.json", {"skeletons": out, "errors": errors})
    print(json.dumps({"skeletons": len(out), "errors": len(errors)}))


def extract_anims():
    ads = sorted((ad for r in PARAMS["roots"] for ad in assets_under(r, {"AnimSequence"})), key=obj_path)
    lo, hi = PARAMS["batch"]
    rate = PARAMS["rate"]
    opts = unreal.AnimPoseEvaluationOptions()
    opts.set_editor_property("extract_root_motion", False)
    opts.set_editor_property("incorporate_root_motion_into_pose", True)
    opts.set_editor_property("should_retarget", False)
    res, errors = [], []
    for ad in ads[lo:hi]:
        p = obj_path(ad)
        try:
            a = unreal.load_asset(p)
            skel = a.get_editor_property("skeleton")
            sp = skel.get_path_name() if skel else None
            bones = PARAMS["bones"].get(sp, [])
            length = unreal.AnimationLibrary.get_sequence_length(a)
            n = max(2, min(PARAMS["max_samples"], int(length * rate) + 1))
            times = [length * i / (n - 1) for i in range(n)]
            # GetAnimPoseAtTimeIntervals is not exposed to Python in 5.8.4; one call per sample
            poses = [unreal.AnimPoseExtensions.get_anim_pose_at_time(a, t, opts) for t in times]
            tracks = {b: [] for b in bones}
            for pose in poses:
                for b in bones:
                    t = unreal.AnimPoseExtensions.get_bone_pose(pose, b, WORLD)
                    tracks[b].append(vec(t) + quat(t))
            res.append({
                "path": p, "skeleton": sp, "length": round(length, 4),
                "frames": unreal.AnimationLibrary.get_num_frames(a),
                "root_motion": bool(unreal.AnimationLibrary.is_root_motion_enabled(a)),
                "additive": str(a.get_editor_property("additive_anim_type")),
                "curves": [str(c) for c in unreal.AnimationLibrary.get_animation_curve_names(
                    a, unreal.RawCurveTrackTypes.RCT_FLOAT)],
                "notifies": sorted(set(str(x) for x in unreal.AnimationLibrary.get_animation_notify_event_names(a))),
                "times": [round(t, 4) for t in times], "tracks": tracks})
        except Exception as e:
            errors.append(f"{p}: {e}")
    write(f"anims_{lo:05d}.json", {"anims": res, "errors": errors})
    print(json.dumps({"total": len(ads), "batch": [lo, hi], "anims": len(res), "errors": len(errors)}))


{"skeletons": extract_skeletons, "anims": extract_anims}[MODE]()
