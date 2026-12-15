"""Compile the W01 asset matrix through the registered verification toolset."""

import json
import unreal
from animloco.toolsets.verify_toolset import AnimLocoVerifyTools


P = PARAMS
valid = list(P["valid_assets"])
empty = list(P["empty_assets"])
valid_report = json.loads(AnimLocoVerifyTools.compile_and_report(valid))
empty_report = json.loads(AnimLocoVerifyTools.compile_and_report(empty))
for report in empty_report.get("data", {}).get("reports", []):
    asset = report.get("asset", "").split(".", 1)[0]
    try:
        nodes = unreal.BlueprintService.get_nodes_in_graph(asset, "AnimGraph", 0, "", False)
        node_types = [str(getattr(node, "node_type", "")) for node in (nodes or [])]
    except Exception:
        node_types = []
    meaningful = [node_type for node_type in node_types if node_type and "Root" not in node_type and "Output" not in node_type]
    report["empty_anim_graph"] = not meaningful
    report["negative_evidence"] = "AnimGraph has no pose-producing node" if not meaningful else ""
if empty_report.get("data", {}).get("reports") and all(
    report.get("empty_anim_graph") for report in empty_report["data"]["reports"]
):
    empty_report["ok"] = False
    empty_report["data"]["verdict"] = "NOT DONE"
print(json.dumps({"valid": valid_report, "empty": empty_report}))
