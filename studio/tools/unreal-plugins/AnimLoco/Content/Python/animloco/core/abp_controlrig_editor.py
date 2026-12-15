# Runs INSIDE the editor. An AnimBlueprint whose AnimGraph is one Control Rig node -> Output Pose (the shape of
# Epic's ABP_Walker). Creates the ABP if missing, otherwise only points its node at PARAMS["rig_class"].
# Writes ONLY under PARAMS["folder"].
import json, re
import unreal

EA = unreal.EditorAssetLibrary
P = PARAMS
name = f"ABP_{P['name']}"
path = f"{P['folder']}/{name}"
if not path.startswith("/Game/_AnimBuild/"):
    raise RuntimeError(f"refusing to write outside /Game/_AnimBuild/: {path}")
log = {"steps": []}
if not EA.does_asset_exist(path):
    f = unreal.AnimBlueprintFactory()
    f.set_editor_property("target_skeleton", unreal.load_asset(P["skeleton"]))
    f.set_editor_property("parent_class", unreal.AnimInstance)
    unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, P["folder"], unreal.AnimBlueprint, f)
    nid = unreal.BlueprintService.create_node_by_key(path, "AnimGraph", "NODE AnimGraphNode_ControlRig", -300, 0)
    if not unreal.AnimGraphService.connect_to_output_pose(path, "AnimGraph", nid, "Pose"):
        raise RuntimeError("could not connect the Control Rig node to Output Pose")
    log["steps"].append("created ABP with a Control Rig node")
abp = unreal.load_asset(path)
node = next((n for n in (unreal.find_object(None, f"{path}.{name}:AnimGraph.AnimGraphNode_ControlRig_{i}")
                         for i in range(8)) if n), None)
if not node:
    raise RuntimeError(f"{path} has no AnimGraphNode_ControlRig")
s = node.get_editor_property("node")
# ControlRigClass is deprecated in 5.8 and ControlRigAssetReference is hidden from Python: import it as text
s.import_text('(ControlRigAssetReference=(BlueprintRigClass="' + P["rig_class"] + '"))')
node.set_editor_property("node", s)
unreal.BlueprintEditorLibrary.compile_blueprint(abp)
EA.save_asset(path, only_if_is_dirty=False)
log["rig_class"] = re.findall(r"BlueprintRigClass=([^,)]*)", node.get_editor_property("node").export_text())[:1]
log["abp"] = path
print(json.dumps(log))
