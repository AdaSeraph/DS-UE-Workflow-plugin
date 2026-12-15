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
schema.set_editor_property("data_preprocessor", unreal.PoseSearchDataPreprocessor.NORMALIZE)

traj = unreal.new_object(unreal.PoseSearchFeatureChannel_Trajectory, outer=schema)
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


for foot in P["feet"]:
    subs.append(bone_channel(unreal.PoseSearchFeatureChannel_Position, foot, P["weights"]["foot_position"]))
    subs.append(bone_channel(unreal.PoseSearchFeatureChannel_Velocity, foot, P["weights"]["foot_velocity"], "FeetVel"))
subs.append(bone_channel(unreal.PoseSearchFeatureChannel_Heading, P["pelvis"], P["weights"]["pelvis_heading"],
                         heading_axis=getattr(unreal.HeadingAxis, P["heading_axis"])))
group.set_editor_property("sub_channels", subs)
schema.set_editor_property("channels", [traj, group])
EA.save_asset(schema_path, only_if_is_dirty=False)
log["schema"] = schema_path
log["steps"].append(f"schema: {len(P['trajectory'])} trajectory samples, feet {P['feet']}, heading {P['pelvis']}.{P['heading_axis']}")

# ---- databases
for g in P["groups"]:
    db_path = f"{F}/PSD_{P['name']}_{g['name']}"
    db = L.create_database_asset(F, f"PSD_{P['name']}_{g['name']}", schema)
    if not db:
        raise RuntimeError(f"could not create {db_path}")
    L.clear_database_animations(db)
    added = 0
    for a in g["anims"]:
        asset = unreal.load_asset(a.split(".")[0])
        lo, hi = g.get("ranges", {}).get(a, (0.0, 0.0))  # sampling range (s); 0, 0 = the whole clip
        if asset and L.add_database_animation(db, asset, unreal.PoseSearchMirrorOption.UNMIRRORED_ONLY,
                                              g.get("disable_reselection", True), lo, hi):
            added += 1
    poses = L.build_database_index(db)
    EA.save_asset(db_path, only_if_is_dirty=False)
    log["databases"].append({"path": db_path, "group": g["name"], "anims": added, "poses": poses})
print(json.dumps(log))
