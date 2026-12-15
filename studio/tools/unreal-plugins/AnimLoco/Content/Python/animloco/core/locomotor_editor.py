# Runs INSIDE the editor (sent by build_procedural.py). Builds a procedural-gait Control Rig from an L0 rig
# profile: Locomotor (foot sets, pelvis) + PBIK, the structure of Epic's CR_Walker, with every bone taken
# from the profile. Writes ONLY under PARAMS["folder"]; an existing asset there is replaced.
# build_procedural.py prepends PARAMS = {...}.
import json
import unreal

EA = unreal.EditorAssetLibrary
P = PARAMS
log = {"created": [], "steps": []}


def bone(name):
    return unreal.RigElementKey(type=unreal.RigElementType.BONE, name=name)


def tf_str(t):
    q, v = t.rotation, t.translation
    return (f"(Rotation=(X={q.x},Y={q.y},Z={q.z},W={q.w}),Translation=(X={v.x},Y={v.y},Z={v.z}),"
            f"Scale3D=(X=1.0,Y=1.0,Z=1.0))")


cr_path = f"{P['folder']}/CR_{P['name']}"
if not cr_path.startswith(P["folder"] + "/"):
    raise RuntimeError(f"refusing to write outside {P['folder']}: {cr_path}")
if EA.does_asset_exist(cr_path):
    # recreating at the same path hands back the old object; clearing its hierarchy in place crashed 5.8.4
    # (access violation). Delete it, the loaded way if it is loaded, or stop.
    old = unreal.find_object(None, f"{cr_path}.CR_{P['name']}")
    gone = EA.delete_loaded_asset(old) if old else EA.delete_asset(cr_path)
    if not gone:
        del old
        unreal.SystemLibrary.collect_garbage()  # drop what the previous build in this session still holds
        gone = EA.delete_asset(cr_path)
    if not gone or EA.does_asset_exist(cr_path):
        raise RuntimeError(f"{cr_path} exists and could not be deleted (open in an editor tab?); "
                           "close it, or restart the editor, or build with another --name")
    log["steps"].append("previous build deleted")
cr = unreal.ControlRigBlueprintFactory.create_new_control_rig_asset(desired_package_path=cr_path)
mesh = unreal.load_asset(P["mesh"])
cr.set_preview_mesh(mesh)
hc = cr.get_hierarchy_controller()
hc.import_bones_from_asset(P["mesh"], "None", True, True, False, False)
h = cr.get_hierarchy()
log["steps"].append(f"imported {len([k for k in h.get_all_keys() if k.type == unreal.RigElementType.BONE])} bones")

# proxy bones the Locomotor drives, added by a construction graph as Epic's CR_Walker does: bones put in the
# static hierarchy do not survive into the rig the AnimBP runs (built that way, the gait never moved)
pelvis, root = P["pelvis"], P["root"]
pelvis_proxy = f"{pelvis}_locomotor"
foot_proxy = {f: f"locomotor_{f}" for fs in P["foot_sets"] for f in fs["feet"]}
cg = cr.add_model("RigVMModel Construction", False, False)
cc = cr.get_controller(cg)
prep = cc.add_unit_node_from_struct_path("/Script/ControlRig.RigUnit_PrepareForExecution", "Execute",
                                         unreal.Vector2D(0, 0), "PrepareForExecution").get_name()
prev, y = prep, 0
for proxy, src, parent in [(pelvis_proxy, pelvis, root)] + [(foot_proxy[f], f, pelvis_proxy) for f in foot_proxy]:
    y += 250
    g = cc.add_unit_node_from_struct_path("/Script/ControlRig.RigUnit_GetTransform", "Execute",
                                          unreal.Vector2D(200, y), f"Get_{src}").get_name()
    cc.set_pin_default_value(f"{g}.Item", f"(Type=Bone,Name=\"{src}\")", True, False, False, False)
    add = cc.add_unit_node_from_struct_path("/Script/ControlRig.RigUnit_HierarchyAddBone", "Execute",
                                            unreal.Vector2D(500, y), f"Add_{proxy}").get_name()
    cc.set_pin_default_value(f"{add}.Parent", f"(Type=Bone,Name=\"{parent}\")", True, False, False, False)
    cc.set_pin_default_value(f"{add}.Name", proxy, True, False, False, False)
    cc.set_pin_default_value(f"{add}.Space", "GlobalSpace", True, False, False, False)
    if not cc.add_link(f"{g}.Transform", f"{add}.Transform", False):
        raise RuntimeError(f"construction link {g} -> {add}")
    if not cc.add_link(f"{prev}.ExecutePin", f"{add}.ExecutePin", False):
        raise RuntimeError(f"construction exec {prev} -> {add}")
    prev = add
h = cr.get_hierarchy()

cs = unreal.RigControlSettings()
cs.control_type = unreal.RigControlType.EULER_TRANSFORM
cs.animation_type = unreal.RigControlAnimationType.ANIMATION_CONTROL
hc.add_control("RootCtrl", unreal.RigElementKey(), cs,
               unreal.RigHierarchy.make_control_value_from_euler_transform(unreal.EulerTransform()), False, False)
log["steps"].append(f"construction graph adds {pelvis_proxy} + {len(foot_proxy)} foot proxies; control RootCtrl")

c = cr.get_controller_by_name("RigVMModel")
graph = c.get_graph()
begin = next((n.get_name() for n in graph.get_nodes() if isinstance(n, unreal.RigVMUnitNode)
              and n.get_script_struct().get_name() == "RigUnit_BeginExecution"), None)
if not begin:
    begin = c.add_unit_node_from_struct_path("/Script/ControlRig.RigUnit_BeginExecution", "Execute",
                                             unreal.Vector2D(0, 0), "BeginExecution").get_name()


def unit(struct, name, x, y):
    return c.add_unit_node_from_struct_path(struct, "Execute", unreal.Vector2D(x, y), name).get_name()


def setp(pin, value):
    if not c.set_pin_default_value(pin, value, True, False, False, False):
        raise RuntimeError(f"could not set {pin} = {value[:120]}")


def link(a, b):
    if not c.add_link(a, b, False):
        raise RuntimeError(f"could not link {a} -> {b}")


get_root = unit("/Script/ControlRig.RigUnit_GetTransform", "GetRootCtrl", 200, 300)
setp(f"{get_root}.Item", "(Type=Control,Name=\"RootCtrl\")")
set_root = unit("/Script/ControlRig.RigUnit_SetTransform", "SetRoot", 400, 0)
setp(f"{set_root}.Item", f"(Type=Bone,Name=\"{root}\")")
link(f"{get_root}.Transform", f"{set_root}.Value")

S = P["settings"]
loco = unit("/Script/Locomotor.RigUnit_Locomotor", "Locomotor", 800, 0)
setp(f"{loco}.RootControl", "RootCtrl")
sets = ",".join(
    "(Feet=(" + ",".join(f"(AnkleBone=(Type=Bone,Name=\"{foot_proxy[f]}\"),CollisionRadius={S['collision_radius']},"
                         f"MaxHeelPeel=(X=0,Y=0,Z=0),StaticLocalOffset=(X=0,Y=0,Z=0))" for f in fs["feet"])
    + f"),PhaseOffset={fs['phase_offset']})" for fs in P["foot_sets"])
setp(f"{loco}.FootSets", f"({sets})")
setp(f"{loco}.Pelvis.PelvisBone", f"(Type=Bone,Name=\"{pelvis_proxy}\")")
for k, v in S["movement"].items():
    setp(f"{loco}.Movement.{k}", str(v))
for k, v in S["stepping"].items():
    setp(f"{loco}.Stepping.{k}", str(v))
for k, v in S["pelvis"].items():
    setp(f"{loco}.Pelvis.{k}", str(v))

get_pp = unit("/Script/ControlRig.RigUnit_GetTransform", "GetPelvisProxy", 1200, 300)
setp(f"{get_pp}.Item", f"(Type=Bone,Name=\"{pelvis_proxy}\")")
set_pel = unit("/Script/ControlRig.RigUnit_SetTransform", "SetPelvis", 1400, 0)
setp(f"{set_pel}.Item", f"(Type=Bone,Name=\"{pelvis}\")")
link(f"{get_pp}.Transform", f"{set_pel}.Value")

feet = [f for fs in P["foot_sets"] for f in fs["feet"]]
pbik = unit("/Script/PBIK.RigUnit_PBIK", "PBIK", 1800, 0)
setp(f"{pbik}.Root", pelvis)
eff = [f"(Bone=\"{pelvis}\",PositionAlpha=1.0,RotationAlpha=1.0,StrengthAlpha=1.0,PullChainAlpha=0.0,PinRotation=1.0)"]
eff += [f"(Bone=\"{f}\",PositionAlpha=1.0,RotationAlpha=1.0,StrengthAlpha=1.0,PullChainAlpha=1.0,PinRotation=1.0)" for f in feet]
setp(f"{pbik}.Effectors", "(" + ",".join(eff) + ")")
setp(f"{pbik}.Settings.Iterations", str(S["pbik_iterations"]))
# the pelvis effector stays unlinked, as in CR_Walker: PBIK's RootBehavior PinToInput holds the root at the input pose
for i, f in enumerate(feet):
    at = c.add_template_node("DISPATCH_RigVMDispatch_ArrayGetAtIndex(in Array,in Index,out Element)",
                             unreal.Vector2D(1500, 300 + 150 * i), f"FootAt_{i}").get_name()
    link(f"{loco}.FeetTransforms", f"{at}.Array")
    setp(f"{at}.Index", str(i))
    link(f"{at}.Element", f"{pbik}.Effectors.{i + 1}.Transform")

for a, b in ((begin, set_root), (set_root, loco), (loco, set_pel), (set_pel, pbik)):
    link(f"{a}.ExecutePin" if a != begin else f"{a}.ExecutePin", f"{b}.ExecutePin")

cr.recompile_vm()
unreal.BlueprintEditorLibrary.compile_blueprint(cr)
EA.save_asset(cr_path, only_if_is_dirty=False)
log["created"].append(cr_path)
log["nodes"] = [n.get_name() for n in graph.get_nodes()]
print(json.dumps(log))
