"""Stage 4 Gates 2, 3 & Cold-Boot/Hotkey Auditor (runs inside UE 5.8 port 8017 via run_editor.py):

- Gate 2a: Clean-room purity under /Game/RawInputs (0 BP/ABP/ALI/WBP/Chooser/PoseSearch/BlendSpace/Montage)
           AND 0 Blueprints outside /Game/_AnimBuild/.
- Gate 2b: Zero-crutches native parent check under /Game/_AnimBuild/ (0 AnimBuild* parents,
           0 AnimGraphNode_AnimBuild* nodes across ALL 6 target ABPs + ABP_LayerBlending,
           and zero SCS Camera-in-RootNodes corruption).
- Gate 2c: Dependency firewall under /Game/_AnimBuild/ (0 refs to forbidden source classes).
- Gate 2d: Zero forbidden editor hotkeys (F1-F12, Tilde, Escape, Shift+F1) across all /Game Blueprints & DefaultInput.ini.
- Gate 3:  100% Project-wide AssetRegistry Blueprint compile sweep across ["/Game"]
           asserting error_blueprints == [].
- Gate 4 (optional/inline): Cold-boot log audit on Saved/Logs/AnimDistillCleanHub.log
           asserting LoadErrors == 0, Blueprint failed to compile == 0, LogBlueprint: Error == 0.
"""
import json
import os
import re
import sys
import unreal

P = PARAMS  # type: ignore[name-defined]
OUT_PATH = P["out_path"]
PROJECT_DIR = P.get("project_dir") or r"D:\AnmationBP\AnimDistillCleanHub"
COLD_BOOT_LOG_PATH = P.get("cold_boot_log_path") or os.path.join(PROJECT_DIR, "Saved", "Logs", "AnimDistillCleanHub.log")
REQUIRE_COLD_BOOT = bool(P.get("require_cold_boot_log", False))
os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)

for py_root in (
    os.path.join((os.environ.get("DSH_UE_STUDIO_ROOT") or (os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..")) if "__file__" in globals() else ".")), "tools", "unreal-plugins", "AnimLoco", "Content", "Python"),
    r"D:\AnmationBP\AnimDistillCleanHub\Plugins\AnimLoco\Content\Python",
):
    if py_root not in sys.path:
        sys.path.insert(0, py_root)
from animloco.core import gate_audit  # noqa: E402

AR = unreal.AssetRegistryHelpers.get_asset_registry()
GL = unreal.AnimBuildGraphLibrary
BP_CLASSES = {"Blueprint", "AnimBlueprint", "WidgetBlueprint", "EditorUtilityWidgetBlueprint"}

REQUIRED_ABPS = [
    "/Game/_AnimBuild/Human_GASP/ABP_DistilledGASP",
    "/Game/_AnimBuild/Human_ALS/ABP_DistilledALS",
    "/Game/_AnimBuild/Human_ALSGASP/ABP_DistilledALSGASP",
    "/Game/_AnimBuild/Human_ALSGASP/Layers/ABP_LayerBlending",
    "/Game/_AnimBuild/Dog_GASP/ABP_Dog_GASP",
    "/Game/_AnimBuild/Dog_ALS/ABP_Dog_ALS",
    "/Game/_AnimBuild/Dog_ALSGASP/ABP_Dog_ALSGASP",
    "/Game/_AnimBuild/Dog_ALSGASP/Layers/ABP_LayerBlending",
]

REQUIRED_CHARACTERS = [
    "/Game/_AnimBuild/Human_GASP/BP_DistilledGASP",
    "/Game/_AnimBuild/Human_ALS/BP_DistilledALS",
    "/Game/_AnimBuild/Human_ALSGASP/BP_DistilledALSGASP",
    "/Game/_AnimBuild/Dog_GASP/BP_Dog_GASP",
    "/Game/_AnimBuild/Dog_ALS/BP_Dog_ALS",
    "/Game/_AnimBuild/Dog_ALSGASP/BP_Dog_ALSGASP",
]

FORBIDDEN_KEYS = {f"F{i}" for i in range(1, 13)} | {"Tilde", "Escape", "`"}


def _resolve_parent_path(bp, ad):
    parent_path = ""
    try:
        pc = bp.get_editor_property("parent_class")
        parent_path = pc.get_path_name() if pc else ""
    except Exception:
        pass
    if not parent_path:
        try:
            gc = unreal.BlueprintEditorLibrary.generated_class(bp) if hasattr(unreal.BlueprintEditorLibrary, "generated_class") else bp.generated_class()
            sc = gc.get_super_class() if gc and hasattr(gc, "get_super_class") else None
            if sc:
                parent_path = sc.get_path_name()
        except Exception:
            pass
    for tag in ("ParentClass", "NativeParentClass"):
        if parent_path:
            break
        try:
            tv = ad.get_tag_value(tag)
            if tv:
                parent_path = str(tv)
        except Exception:
            pass
    return parent_path


# Gate 2a: Clean-room RawInputs purity + outside /Game/_AnimBuild check
raw_records = []
class_histogram = {}
for ad in AR.get_assets_by_path("/Game/RawInputs", recursive=True):
    cls = str(ad.asset_class_path.asset_name)
    pkg = str(ad.package_name)
    raw_records.append({"package": pkg, "class": cls})
    class_histogram[cls] = class_histogram.get(cls, 0) + 1
clean_room = gate_audit.audit_clean_room_records(raw_records, raw_root="/Game/RawInputs")
clean_room["class_histogram"] = dict(sorted(class_histogram.items()))

outside_bps = []
all_bp_cls = BP_CLASSES | {"AnimLayerInterface"}
for ad in AR.get_assets_by_path("/Game", recursive=True):
    pkg = str(ad.package_name)
    cls = str(ad.asset_class_path.asset_name)
    if cls in all_bp_cls and not pkg.startswith("/Game/_AnimBuild/"):
        outside_bps.append({"package": pkg, "class": cls})
clean_room["outside_animbuild_blueprints"] = outside_bps
clean_room["outside_animbuild_blueprint_count"] = len(outside_bps)
if outside_bps:
    clean_room["status"] = "FAIL"

# Gate 2b & 2d: Zero-crutches, SCS attachment, Required ABPs/BPs, and Forbidden Hotkey audit
crutch_violations = []
crutch_count = 0
animbuild_node_count = 0
layering_nodes = 0
scs_camera_violations = []
hotkey_violations = []
abp_evidence = {}

for ad in sorted(AR.get_assets_by_path("/Game", recursive=True), key=lambda a: str(a.package_name)):
    cls = str(ad.asset_class_path.asset_name)
    if cls not in BP_CLASSES:
        continue
    pkg = str(ad.package_name)
    bp = unreal.load_asset(pkg)
    if not bp:
        continue

    nodes = []
    try:
        nodes = list(GL.list_graph_nodes(bp) or [])
    except Exception:
        pass

    node_classes = [nd.get_class().get_name() for nd in nodes]

    # Forbidden hotkey scan across all /Game Blueprints
    for nd in nodes:
        nc = nd.get_class().get_name()
        if "InputKey" in nc or "InputAction" in nc:
            key_hit = None
            try:
                ik = nd.get_editor_property("input_key")
                kname = str(ik.get_editor_property("key_name")) if hasattr(ik, "get_editor_property") else str(ik)
                if kname in FORBIDDEN_KEYS:
                    key_hit = kname
            except Exception:
                pass
            if not key_hit:
                try:
                    title = str(nd.get_node_title(unreal.NodeTitleType.FULL_TITLE)) if hasattr(nd, "get_node_title") else ""
                    m = re.search(r"\b(F1[0-2]?|F[2-9]|Tilde|Escape)\b", title)
                    if m:
                        key_hit = m.group(1)
                except Exception:
                    pass
            if key_hit:
                hotkey_violations.append({"asset": pkg, "node": nc, "key": key_hit})

    if not pkg.startswith("/Game/_AnimBuild/"):
        continue

    crutch_count += 1
    parent_path = _resolve_parent_path(bp, ad)
    animbuild_node_count += sum(1 for nc in node_classes if nc.startswith("AnimGraphNode_AnimBuild"))
    layering_nodes += sum(1 for nc in node_classes if "AnimBuildLayering" in nc)

    rec = gate_audit.audit_generated_blueprint_record({
        "asset": pkg, "parent_class": parent_path, "node_classes": node_classes,
    })
    if rec["status"] != "PASS":
        crutch_violations.append(rec)

    # Check Character SCS camera attachment (Camera/FollowCamera must NOT be in RootNodes!)
    if pkg in REQUIRED_CHARACTERS or ("/BP_" in pkg and "Character" in parent_path):
        try:
            scs = bp.get_editor_property("simple_construction_script")
            if scs:
                root_names = {str(rn.get_variable_name()) for rn in (scs.get_root_nodes() or [])}
                for cam_nm in ("Camera", "FollowCamera"):
                    if cam_nm in root_names:
                        scs_camera_violations.append({"asset": pkg, "reason": f"{cam_nm} present in SCS RootNodes"})
        except Exception:
            pass

    if cls == "AnimBlueprint":
        u = set(node_classes)
        abp_evidence[pkg] = {
            "parent_class": parent_path,
            "has_mm": "AnimGraphNode_MotionMatching" in u,
            "has_lbb": "AnimGraphNode_LayeredBoneBlend" in u,
            "has_sm": "AnimGraphNode_StateMachine" in u,
            "has_ik": ("AnimGraphNode_TwoBoneIK" in u or "AnimGraphNode_LegIK" in u or "AnimGraphNode_FootPlacement" in u),
            "animbuild_nodes": sum(1 for nc in node_classes if nc.startswith("AnimGraphNode_AnimBuild")),
            "node_count": len(node_classes),
        }

# Also scan Config/DefaultInput.ini for forbidden Action/Axis mappings
ini_path = os.path.join(PROJECT_DIR, "Config", "DefaultInput.ini")
if os.path.isfile(ini_path):
    ini_text = open(ini_path, "r", encoding="utf-8", errors="replace").read()
    for line in ini_text.splitlines():
        if "ActionMappings=" in line or "AxisMappings=" in line:
            m = re.search(r"Key\s*=\s*([A-Za-z0-9_]+)", line)
            if m and m.group(1) in FORBIDDEN_KEYS:
                hotkey_violations.append({"asset": "Config/DefaultInput.ini", "node": "InputSettings", "key": m.group(1)})

missing_required_abps = [p for p in REQUIRED_ABPS if p not in abp_evidence]
missing_required_chars = [p for p in REQUIRED_CHARACTERS if not unreal.EditorAssetLibrary.does_asset_exist(p)]

# Gate 2c: Dependency firewall under /Game/_AnimBuild
dep_opts = unreal.AssetRegistryDependencyOptions()
dep_opts.set_editor_property("include_soft_package_references", True)
dep_opts.set_editor_property("include_hard_package_references", True)
pkg_cls = {str(ad.package_name): str(ad.asset_class_path.asset_name) for ad in AR.get_assets_by_path("/Game", recursive=True)}
edges = []
for ad in sorted(AR.get_assets_by_path("/Game/_AnimBuild", recursive=True), key=lambda a: str(a.package_name)):
    root_pkg = str(ad.package_name)
    seen = {root_pkg}
    stack = [root_pkg]
    while stack:
        cur = stack.pop()
        for dep in (AR.get_dependencies(cur, dep_opts) or []):
            ds = str(dep)
            if ds in seen or ds.startswith("/Script/") or ds.startswith("/Engine/"):
                continue
            seen.add(ds)
            if ds.startswith("/Game/_AnimBuild/"):
                stack.append(ds)
            else:
                edges.append({"source": root_pkg, "via": cur, "dependency": ds, "dependency_class": pkg_cls.get(ds, "Unknown")})
firewall = gate_audit.audit_dependency_firewall(edges, generated_root="/Game/_AnimBuild")

# Gate 3: 100% Project-wide AssetRegistry Blueprint Compile Sweep
compiled_count = 0
error_blueprints = []
for ad in sorted(AR.get_assets_by_path("/Game", recursive=True), key=lambda a: str(a.package_name)):
    if str(ad.asset_class_path.asset_name) not in BP_CLASSES:
        continue
    pkg = str(ad.package_name)
    rep = json.loads(GL.compile_blueprint_with_report_to_json(pkg))
    compiled_count += 1
    if not rep.get("ok"):
        error_blueprints.append({"asset": pkg, "errors": rep.get("errors") or rep})

# Gate 4 (Cold-boot log audit when available)
cold_boot_audit = None
if os.path.isfile(COLD_BOOT_LOG_PATH):
    log_txt = open(COLD_BOOT_LOG_PATH, "r", encoding="utf-8", errors="replace").read()
    cold_boot_audit = gate_audit.audit_cold_boot_log(log_txt)
    cold_boot_audit["log_path"] = COLD_BOOT_LOG_PATH

cold_boot_ok = (not REQUIRE_COLD_BOOT) or (cold_boot_audit is not None and cold_boot_audit.get("status") == "PASS")

ok = (
    clean_room.get("status") == "PASS"
    and len(crutch_violations) == 0
    and animbuild_node_count == 0
    and layering_nodes == 0
    and len(scs_camera_violations) == 0
    and len(missing_required_abps) == 0
    and len(missing_required_chars) == 0
    and len(hotkey_violations) == 0
    and firewall.get("status") == "PASS"
    and len(error_blueprints) == 0
    and cold_boot_ok
)

report = {
    "status": "PASS" if ok else "FAIL",
    "clean_room_purity": clean_room,
    "zero_crutches": {
        "checked_blueprints": crutch_count,
        "animbuild_graph_nodes": animbuild_node_count,
        "anim_build_layering_nodes": layering_nodes,
        "violation_count": len(crutch_violations),
        "violations": crutch_violations,
        "scs_camera_violations": scs_camera_violations,
        "missing_required_abps": missing_required_abps,
        "missing_required_chars": missing_required_chars,
    },
    "forbidden_hotkeys": {
        "status": "PASS" if len(hotkey_violations) == 0 else "FAIL",
        "violation_count": len(hotkey_violations),
        "violations": hotkey_violations,
    },
    "dependency_firewall": firewall,
    "compile_sweep": {
        "compiled_count": compiled_count,
        "error_count": len(error_blueprints),
        "error_blueprints": error_blueprints,
    },
    "cold_boot_log_audit": cold_boot_audit,
    "abp_evidence": abp_evidence,
}
with open(OUT_PATH, "w", encoding="utf-8") as f:
    json.dump(report, f, indent=2, ensure_ascii=False)
print(json.dumps({k: v for k, v in report.items() if k != "abp_evidence"}, indent=2))
