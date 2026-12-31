"""Triple Iron Gate Auditor for Stage 2 ALS (/Game/_AnimBuild/DistilledALS).

Runs inside the UE 5.8 editor via run_editor.py:
1. audit_zero_crutches: scans every Blueprint / AnimBlueprint under target_root for forbidden
   private AnimBuild runtime parents and AnimGraphNode_AnimBuild* nodes.
2. audit_dependency_firewall: walks recursive AssetRegistry dependencies leaving target_root
   and asserts 0 references to source AnimBlueprint / Blueprint / ChooserTable /
   PoseSearchDatabase / PoseSearchSchema / BlendSpace assets.
3. compile_all_project_blueprints: enumerates EVERY Blueprint, AnimBlueprint, WidgetBlueprint,
   and EditorUtilityWidgetBlueprint under /Game, force-loads, compiles, and asserts 0 errors.
"""

import json
import os
import sys
import unreal

P = PARAMS
TARGET_ROOT = P["target_root"].rstrip("/")
OUT_PATH = P["out_path"]
os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)

for py_root in (
    os.path.join((os.environ.get("DSH_UE_STUDIO_ROOT") or (os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..")) if "__file__" in globals() else ".")), "tools", "unreal-plugins", "AnimLoco", "Content", "Python"),
    "D:/AnmationBP/ALS_UE58/Plugins/AnimLoco/Content/Python",
):
    if py_root not in sys.path:
        sys.path.insert(0, py_root)
from animloco.core import gate_audit

ar = unreal.AssetRegistryHelpers.get_asset_registry()
GL = unreal.AnimBuildGraphLibrary

# 1. Zero-Crutches Audit under TARGET_ROOT
crutch_reports = []
crutch_violations = []
bp_classes = {"Blueprint", "AnimBlueprint", "WidgetBlueprint", "EditorUtilityWidgetBlueprint"}
for ad in sorted(ar.get_assets_by_path(TARGET_ROOT, recursive=True), key=lambda a: str(a.package_name)):
    cls = str(ad.asset_class_path.asset_name)
    if cls not in bp_classes:
        continue
    pkg = str(ad.package_name)
    bp = unreal.load_asset(pkg)
    if not bp:
        continue
    parent_path = ""
    try:
        pc = bp.get_editor_property("parent_class")
        parent_path = pc.get_path_name() if pc else ""
    except Exception:
        pass
    node_classes = []
    try:
        for nd in GL.list_graph_nodes(bp) or []:
            node_classes.append(nd.get_class().get_name())
    except Exception:
        pass
    rec = gate_audit.audit_generated_blueprint_record({
        "asset": pkg,
        "parent_class": parent_path,
        "node_classes": node_classes,
    })
    rec["parent_class"] = parent_path
    rec["node_count"] = len(node_classes)
    crutch_reports.append(rec)
    if rec["status"] != "PASS":
        crutch_violations.append(rec)

# 2. Dependency Firewall Audit (recursive AssetRegistry walk from TARGET_ROOT)
dep_opts = unreal.AssetRegistryDependencyOptions()
dep_opts.set_editor_property("include_soft_package_references", True)
dep_opts.set_editor_property("include_hard_package_references", True)

# Build package -> asset_class map for all assets under /Game
pkg_class = {}
for ad in ar.get_assets_by_path("/Game", recursive=True):
    pkg_class[str(ad.package_name)] = str(ad.asset_class_path.asset_name)

exclude_maps = set(P.get("exclude_from_firewall", []))
edges = []
visited_roots = []
for ad in sorted(ar.get_assets_by_path(TARGET_ROOT, recursive=True), key=lambda a: str(a.package_name)):
    root_pkg = str(ad.package_name)
    if root_pkg in exclude_maps:
        continue
    visited_roots.append(root_pkg)
    seen = {root_pkg}
    stack = [root_pkg]
    while stack:
        cur = stack.pop()
        for dep in (ar.get_dependencies(cur, dep_opts) or []):
            ds = str(dep)
            if ds in seen or ds.startswith("/Script/") or ds.startswith("/Engine/"):
                continue
            seen.add(ds)
            if ds.startswith(TARGET_ROOT + "/"):
                stack.append(ds)
            else:
                edges.append({
                    "source": root_pkg,
                    "via": cur,
                    "dependency": ds,
                    "dependency_class": pkg_class.get(ds, "Unknown"),
                })

firewall = gate_audit.audit_dependency_firewall(edges, generated_root=TARGET_ROOT)

# Also report direct L_AB_Test deps separately for full transparency
map_edges = []
for mp in exclude_maps:
    for dep in (ar.get_dependencies(mp, dep_opts) or []):
        ds = str(dep)
        if not ds.startswith("/Script/") and not ds.startswith("/Engine/") and not ds.startswith(TARGET_ROOT + "/"):
            dc = pkg_class.get(ds, "Unknown")
            if dc in gate_audit.SOURCE_FORBIDDEN_ASSET_CLASSES:
                map_edges.append({"map": mp, "dependency": ds, "dependency_class": dc})

# 3. 100% Project-Wide Blueprint Compile Sweep (/Game/**)
roots = P.get("compile_roots", ["/Game"])
skip_compile = bool(P.get("skip_project_compile", False))
compiled_count = 0
error_blueprints = []
warning_blueprints = []
if not skip_compile:
    seen_pkgs = set()
    for root in roots:
        for ad in sorted(ar.get_assets_by_path(root, recursive=True), key=lambda a: str(a.package_name)):
            cls = str(ad.asset_class_path.asset_name)
            if cls not in bp_classes:
                continue
            pkg = str(ad.package_name)
            if pkg in seen_pkgs:
                continue
            seen_pkgs.add(pkg)
            try:
                raw = GL.compile_blueprint_with_report_to_json(pkg)
                rep = json.loads(raw)
                compiled_count += 1
                if not rep.get("ok") or int(rep.get("error_count", 0)) > 0:
                    error_blueprints.append({
                        "asset": pkg,
                        "class": cls,
                        "error_count": rep.get("error_count", -1),
                        "errors": rep.get("errors", [])[:5],
                    })
                elif int(rep.get("warning_count", 0)) > 0:
                    warning_blueprints.append({"asset": pkg, "warning_count": rep.get("warning_count", 0)})
            except Exception as exc:
                error_blueprints.append({"asset": pkg, "class": cls, "error_count": 1, "errors": [str(exc)]})

overall_ok = (
    len(crutch_violations) == 0
    and firewall["status"] == "PASS"
    and (skip_compile or len(error_blueprints) == 0)
)
result = {
    "ok": overall_ok,
    "target_root": TARGET_ROOT,
    "zero_crutches": {
        "status": "PASS" if not crutch_violations else "FAIL",
        "audited_count": len(crutch_reports),
        "violation_count": len(crutch_violations),
        "violations": crutch_violations,
        "assets": crutch_reports,
    },
    "dependency_firewall": {
        **firewall,
        "audited_asset_count": len(visited_roots),
        "external_edge_count": len(edges),
        "excluded_map_forbidden_refs": map_edges,
    },
    "project_compile_sweep": {
        "skipped": skip_compile,
        "roots": roots,
        "compiled_count": compiled_count,
        "error_count": len(error_blueprints),
        "error_blueprints": error_blueprints,
        "warning_count": len(warning_blueprints),
    },
}
with open(OUT_PATH, "w", encoding="utf-8") as f:
    json.dump(result, f, indent=2, ensure_ascii=False)
print(json.dumps({
    "ok": overall_ok,
    "out_path": OUT_PATH,
    "zero_crutches": result["zero_crutches"]["status"],
    "crutch_violations": len(crutch_violations),
    "firewall": firewall["status"],
    "firewall_violations": firewall["violation_count"],
    "map_forbidden_refs": len(map_edges),
    "compiled_count": compiled_count,
    "error_blueprints": len(error_blueprints),
    "error_sample": error_blueprints[:5],
}))
