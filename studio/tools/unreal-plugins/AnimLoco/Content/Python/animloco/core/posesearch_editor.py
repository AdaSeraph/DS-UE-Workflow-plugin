# Runs INSIDE the editor (needs the AnimBuildEditor plugin). Creates a PoseSearch schema from an L0 rig profile and
# one database per clip group, fills them, builds every index. Writes ONLY under PARAMS["folder"]; re-running
# refills the same assets (schema properties reset, database entries cleared first).
import json
import unreal

EA = unreal.EditorAssetLibrary
AT = unreal.AssetToolsHelpers.get_asset_tools()
L = unreal.AnimBuildPoseSearchLibrary
P = PARAMS
F = P["folder"]
if not F.startswith("/Game/_AnimBuild/"):
    raise RuntimeError(f"refusing to write outside /Game/_AnimBuild/: {F}")
log = {"schema": None, "databases": [], "steps": []}


# the editor factories for schemas and databases only create after a picker dialog (cancelled when unattended),
# so the AnimBuildEditor plugin creates them


def struct_from_text(cls, text):
    s = cls()
    if not s.import_text(text):
        raise RuntimeError(f"could not import {cls.__name__} from {text}")
    return s


# ---- schema
schema_path = f"{F}/PSS_{P['name']}"
schema = L.create_schema_asset(F, f"PSS_{P['name']}", unreal.load_asset(P["skeleton"]))
if not schema:
    raise RuntimeError(f"could not create {schema_path}")
rs = unreal.PoseSearchRoledSkeleton()
rs.set_editor_property("skeleton", unreal.load_asset(P["skeleton"]))
schema.set_editor_property("skeletons", [rs])
schema.set_editor_property("sample_rate", P["sample_rate"])
# GASP: every database normalized together (NormalizeWithCommonSchema + a normalization set of all of them), so a
# cost means the same in each; per-database normalization stretched the small differences inside one database
schema.set_editor_property("data_preprocessor", unreal.PoseSearchDataPreprocessor.NORMALIZE_WITH_COMMON_SCHEMA)

traj = unreal.new_object(unreal.PoseSearchFeatureChannel_Trajectory, outer=schema)
traj.set_editor_property("weight", P.get("trajectory_weight", 1.0))
traj.set_editor_property("samples", [struct_from_text(unreal.PoseSearchTrajectorySample,
                                                      f"(Offset={o},Flags={fl},Weight={w})") for o, fl, w in P["trajectory"]])
group = unreal.new_object(unreal.PoseSearchFeatureChannel_Group, outer=schema)
subs = []


def bone_channel(cls, bone, weight, group_name=None, **extra):
    c = unreal.new_object(cls, outer=group)
    c.set_editor_property("bone", struct_from_text(unreal.BoneReference, f'(BoneName="{bone}")'))
    c.set_editor_property("weight", weight)
    c.set_editor_property("input_query_pose", unreal.InputQueryPose.USE_CONTINUING_POSE)
    if group_name:
        c.set_editor_property("normalization_group", group_name)
    for k, v in extra.items():
        c.set_editor_property(k, v)
    return c


# GASP's PSS_Default: one foot's position relative to the other (the stride's phase and spread, not where the feet sit
# under the root), each foot's velocity, the pelvis heading in the ground plane
feet = P["feet"]
if len(feet) == 2:
    subs.append(bone_channel(unreal.PoseSearchFeatureChannel_Position, feet[0], P["weights"]["foot_position"],
                             origin_bone=struct_from_text(unreal.BoneReference, f'(BoneName="{feet[1]}")')))
else:
    for foot in feet:
        subs.append(bone_channel(unreal.PoseSearchFeatureChannel_Position, foot, P["weights"]["foot_position"]))
for foot in feet:
    subs.append(bone_channel(unreal.PoseSearchFeatureChannel_Velocity, foot, P["weights"]["foot_velocity"], "FeetVel"))
subs.append(bone_channel(unreal.PoseSearchFeatureChannel_Heading, P["pelvis"], P["weights"]["pelvis_heading"],
                         heading_axis=getattr(unreal.HeadingAxis, P["heading_axis"]),
                         component_stripping=unreal.ComponentStrippingVector.STRIP_Z))
group.set_editor_property("sub_channels", subs)
schema.set_editor_property("channels", [traj, group])
EA.save_asset(schema_path, only_if_is_dirty=False)
# GASP's other schemas (Idle / Stop / Jump), and the Default one rebuilt from the same table when given
schemas = {"Default": schema}
for kind, spec in (P.get("schemas") or {}).items():
    sc_name = f"PSS_{P['name']}" if kind == "Default" else f"PSS_{P['name']}_{kind}"
    sc_path = f"{F}/{sc_name}"
    sc = unreal.load_asset(sc_path) if EA.does_asset_exist(sc_path) else L.create_schema_asset(F, sc_name, unreal.load_asset(P["skeleton"]))
    rs_ = unreal.PoseSearchRoledSkeleton()
    rs_.set_editor_property("skeleton", unreal.load_asset(P["skeleton"]))
    sc.set_editor_property("skeletons", [rs_])
    sc.set_editor_property("sample_rate", P["sample_rate"])
    sc.set_editor_property("data_preprocessor", unreal.PoseSearchDataPreprocessor.NORMALIZE_WITH_COMMON_SCHEMA)
    tr = unreal.new_object(unreal.PoseSearchFeatureChannel_Trajectory, outer=sc)
    tr.set_editor_property("weight", spec["traj_weight"])
    tr.set_editor_property("samples", [struct_from_text(unreal.PoseSearchTrajectorySample, f"(Offset={o},Flags={fl},Weight={w})")
                                       for o, fl, w in spec["samples"]])
    grp = unreal.new_object(unreal.PoseSearchFeatureChannel_Group, outer=sc)
    subs_ = []
    for kind_, bone_i, origin_i, weight, strip in spec["channels"]:
        cls = {"position": unreal.PoseSearchFeatureChannel_Position, "velocity": unreal.PoseSearchFeatureChannel_Velocity,
               "heading": unreal.PoseSearchFeatureChannel_Heading, "pose": unreal.PoseSearchFeatureChannel_Pose}[kind_]
        c = unreal.new_object(cls, outer=grp)
        c.set_editor_property("weight", weight)
        if kind_ != "pose":
            bone_name = P["pelvis"] if bone_i == "pelvis" else P["feet"][bone_i]
            c.set_editor_property("bone", struct_from_text(unreal.BoneReference, f'(BoneName="{bone_name}")'))
            c.set_editor_property("input_query_pose", unreal.InputQueryPose.USE_CONTINUING_POSE)
            c.set_editor_property("component_stripping", getattr(unreal.ComponentStrippingVector, strip))
            if origin_i is not None:
                c.set_editor_property("origin_bone", struct_from_text(unreal.BoneReference, f'(BoneName="{P["feet"][origin_i]}")'))
            if kind_ == "velocity":
                c.set_editor_property("use_character_space_velocities", True)
            if kind_ == "heading":
                c.set_editor_property("heading_axis", getattr(unreal.HeadingAxis, P["heading_axis"]))
        subs_.append(c)
    grp.set_editor_property("sub_channels", subs_)
    sc.set_editor_property("channels", [tr, grp])
    EA.save_asset(sc_path, only_if_is_dirty=False)
    schemas[kind] = sc
log["schemas"] = sorted(schemas)
log["schema"] = schema_path
log["steps"].append(f"schema: {len(P['trajectory'])} trajectory samples, feet {P['feet']}, heading {P['pelvis']}.{P['heading_axis']}")

# ---- databases
built = []
for g in P["groups"]:
    db_path = f"{F}/PSD_{P['name']}_{g['name']}"
    kind, cont, base, loop = g.get("gasp") or ("Default", None, None, None)
    db = L.create_database_asset(F, f"PSD_{P['name']}_{g['name']}", schemas.get(kind, schema))
    if db and g.get("gasp"):
        # GASPALS' per-database schema and cost biases (PSD_Dense_*)
        db.set_editor_property("schema", schemas.get(kind, schema))
        db.set_editor_property("continuing_pose_cost_bias", cont)
        db.set_editor_property("base_cost_bias", base)
        db.set_editor_property("looping_cost_bias", loop)
    if not db:
        raise RuntimeError(f"could not create {db_path}")
    L.clear_database_animations(db)
    if "continuing_pose_cost_bias" in g and not g.get("gasp"):
        db.set_editor_property("continuing_pose_cost_bias", g["continuing_pose_cost_bias"])
    added = 0
    for a in g["anims"]:
        asset = unreal.load_asset(a.split(".")[0])
        lo, hi = g.get("ranges", {}).get(a, (0.0, 0.0))  # 0..0: the whole clip
        if asset and a in g.get("branch_in", []):
            # a clip that authors where it may be entered (PoseSearchBranchIn; GASP's landings, one frame before
            # touch-down, with PoseSearchBlockTransition over the rest): its range starts there. A range from the
            # computed touch-down left only blocked frames and the search found nothing (2026-11-09)
            starts = [unreal.AnimationLibrary.get_anim_notify_event_trigger_time(e)
                      for e in unreal.AnimationLibrary.get_animation_notify_events(asset)
                      if e.get_editor_property("notify_state_class")
                      and e.get_editor_property("notify_state_class").get_class().get_name() == "AnimNotifyState_PoseSearchBranchIn"]
            if starts:
                lo = min(starts)
                log.setdefault("branch_in", {})[a.rsplit(".", 1)[-1]] = round(lo, 3)
                # GASP's own databases take such a clip with the branch-in window as its sampling range (PoseSearch
                # SynchronizeWithExternalDependencies). Where no PoseSearchBlockTransition follows the window the
                # range would be the window itself, but that ended every start at its window (Walk_Start_F 2.5 s
                # -> 0.15 s, 2026-11-14): starts get a blocked copy instead (entry_copies)
                evs = unreal.AnimationLibrary.get_animation_notify_events(asset)
                kind = lambda e: e.get_editor_property("notify_state_class").get_class().get_name() if e.get_editor_property("notify_state_class") else ""
                win_end = max(unreal.AnimationLibrary.get_anim_notify_event_trigger_time(e) + unreal.AnimationLibrary.get_anim_notify_event_duration(e)
                              for e in evs if kind(e) == "AnimNotifyState_PoseSearchBranchIn")
                blocked = any(kind(e) == "AnimNotifyState_PoseSearchBlockTransition"
                              and unreal.AnimationLibrary.get_anim_notify_event_trigger_time(e) <= win_end + 0.05 for e in evs)
                if not blocked and a in g.get("entry_copies", []):
                    # a start: entered only in its window but played out after it. A copy under the build folder
                    # gets PoseSearchBlockTransition from the window's end (blocked frames still play as the
                    # continuing pose, the landings showed it); a range cut to the window ended every start there
                    name = a.rsplit(".", 1)[-1]
                    dst = f"{F}/EntryWindow/{name}"
                    track = "AnimBuild_EntryWindow"
                    if EA.does_asset_exist(dst):
                        # a copy from an earlier build (still referenced by its databases): refresh its block
                        copy = unreal.load_asset(dst)
                        if unreal.AnimationLibrary.is_valid_anim_notify_track_name(copy, track):
                            unreal.AnimationLibrary.remove_animation_notify_events_by_track(copy, track)
                    else:
                        copy = EA.duplicate_asset(a.split(".")[0], dst)
                    if not copy:
                        raise RuntimeError(f"could not copy {a} to {dst}")
                    if not unreal.AnimationLibrary.is_valid_anim_notify_track_name(copy, track):
                        unreal.AnimationLibrary.add_animation_notify_track(copy, track)
                    unreal.AnimationLibrary.add_animation_notify_state_event(
                        copy, track, win_end, max(0.01, copy.get_play_length() - win_end), unreal.AnimNotifyState_PoseSearchBlockTransition)
                    EA.save_asset(dst, only_if_is_dirty=False)
                    asset, lo, hi = copy, 0.0, 0.0
                    log.setdefault("entry_copies", {})[name] = round(win_end, 3)
                elif not blocked:
                    hi = win_end
                    log.setdefault("branch_in_window", {})[a.rsplit(".", 1)[-1]] = [round(lo, 3), round(hi, 3)]
        if asset and L.add_database_animation(db, asset, unreal.PoseSearchMirrorOption.UNMIRRORED_ONLY,
                                              g.get("disable_reselection", True), lo, hi):
            added += 1
    built.append((db, db_path, g["name"], added, g.get("normalize", True)))

# one normalization set over every database (GASP's PSN_Dense_All), then index them against it
ns_path = f"{F}/PSN_{P['name']}_All"
ns = unreal.load_asset(ns_path) if EA.does_asset_exist(ns_path) else None
if not ns:
    fac = unreal.DataAssetFactory()
    fac.set_editor_property("data_asset_class", unreal.PoseSearchNormalizationSet)
    ns = unreal.AssetToolsHelpers.get_asset_tools().create_asset(ns_path.rsplit("/", 1)[-1], F, unreal.PoseSearchNormalizationSet, fac)
if not ns:
    raise RuntimeError(f"could not create {ns_path}")
# GASP's membership (build_posesearch.py GASP_NORMALIZED); a database outside it is normalized alone
ns.set_editor_property("databases", [db for db, _, _, _, norm in built if norm])
EA.save_asset(ns_path, only_if_is_dirty=False)
log["normalization_set"] = ns_path
log["normalized_alone"] = [gname for _, _, gname, _, norm in built if not norm]
for db, db_path, gname, added, norm in built:
    db.set_editor_property("normalization_set", ns if norm else None)
    poses = L.build_database_index(db)
    EA.save_asset(db_path, only_if_is_dirty=False)
    log["databases"].append({"path": db_path, "group": gname, "anims": added, "poses": poses})
print(json.dumps(log))
