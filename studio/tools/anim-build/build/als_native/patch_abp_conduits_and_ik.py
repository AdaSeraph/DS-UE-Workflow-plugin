"""Patch the 4 Conduit entry rules (MovementStateRouter, ToInAir, ToLand, StanceRouter)
and fix ik_foot_r (exact match instead of ik_foot_root) on ABP_DistilledALS.
"""
import json, unreal

TARGET_ROOT = (globals().get("PARAMS") or {}).get("target_root", "/Game/_AnimBuild/DistilledALS").rstrip("/")
ABP_PATH = f"{TARGET_ROOT}/ABP_DistilledALS"
abp = unreal.load_asset(ABP_PATH)
GL = unreal.AnimBuildGraphLibrary
GC = unreal.AnimLocoGaspCoreLibrary
SM = unreal.AnimLocoALSStateMachineLibrary
B = unreal.BlueprintService
EA = unreal.EditorAssetLibrary

# 1. Fix ik_foot_r on mb_fr (ModifyBone) and LegIK
fixed_mb = False
fixed_li = False
for nd in GL.list_graph_nodes(abp) or []:
    cn = nd.get_class().get_name()
    outer = nd.get_outer()
    if not outer or outer.get_name() != "AnimGraph":
        continue
    if cn == "AnimGraphNode_ModifyBone":
        s = nd.get_editor_property("node")
        txt = s.export_text()
        if 'BoneName="ik_foot_root"' in txt:
            SM.configure_skeletal_control_and_curve_nodes_to_json(ABP_PATH, "AnimGraph", json.dumps({
                "node_id": nd.get_name(),
                "properties": {"BoneToModify": {"bone_name": "ik_foot_r"}},
                "reconstruct": True,
            }))
            GL.bind_pin_to_variable(nd, "Translation", "FootOffsetR")
            GL.bind_pin_to_variable(nd, "Rotation", "FootRotR")
            GL.bind_pin_to_variable(nd, "Alpha", "FootIKAlpha")
            fixed_mb = True
    elif cn == "AnimGraphNode_LegIK":
        s = nd.get_editor_property("node")
        txt = s.export_text()
        if 'ik_foot_root' in txt:
            new_txt = txt.replace('BoneName="ik_foot_root"', 'BoneName="ik_foot_r"')
            s.import_text(new_txt)
            nd.set_editor_property("node", s)
            fixed_li = True

# 2. Wire all 4 Conduit internal BoundGraphs (CanEnterTransition)!
CONDUIT_VARS = {
    "MovementStateRouter": "bIsNotGrounded",
    "ToInAir": "bIsInAir",
    "ToLand": "bIsGrounded",
    "StanceRouter": "bIsCrouched",
}
patched_conduits = []
for nd in GL.list_graph_nodes(abp) or []:
    if nd.get_class().get_name() == "AnimGraphNode_TransitionResult":
        g = nd.get_outer()
        if not g:
            continue
        gn = g.get_name()
        if gn in CONDUIT_VARS:
            var_name = CONDUIT_VARS[gn]
            existing_conns = [c for c in (B.get_connections(ABP_PATH, gn) or []) if str(c.target_pin_name) == "bCanEnterTransition"]
            if len(existing_conns) == 1:
                patched_conduits.append(f"{gn}={var_name}(ok)")
                continue
            for n in list(B.get_nodes_in_graph(ABP_PATH, gn, 0, "", False) or []):
                if "TransitionResult" not in str(n.node_type):
                    B.delete_node(ABP_PATH, gn, str(n.node_id))
            res = json.loads(GC.add_k2_variable_node(json.dumps({
                "blueprint": ABP_PATH, "graph": gn, "variable": var_name,
                "is_set": False, "x": -220, "y": 0,
                "target_path": ABP_PATH, "dry_run": False,
            })))
            if res.get("ok"):
                GC.spawn_and_wire_k2_nodes(json.dumps({
                    "blueprint": ABP_PATH, "graph": gn,
                    "links": [{"source_id": res["id"], "source_pin": var_name, "target_id": nd.get_name(), "target_pin": "bCanEnterTransition"}],
                    "target_path": ABP_PATH, "dry_run": False,
                }))
                patched_conduits.append(f"{gn}={var_name}")

# Re-check compile!
rep = json.loads(GL.compile_blueprint_with_report_to_json(ABP_PATH))
EA.save_asset(ABP_PATH, only_if_is_dirty=False)
print(json.dumps({"ok": bool(rep.get("ok")), "fixed_mb": fixed_mb, "fixed_li": fixed_li, "patched_conduits": patched_conduits, "compile": rep}))
