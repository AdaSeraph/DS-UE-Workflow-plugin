"""Validate a reconstructed GASP project inside Unreal Editor-Cmd."""

import json
import os
import traceback
from collections import Counter

import unreal


PROFILE_ASSETS = {
    "mover": [
        "/Game/Blueprints/SandboxCharacter_Mover_ABP",
        "/Game/Characters/UEFN_Mannequin/Meshes/SKM_UEFN_Mannequin",
        "/Game/Characters/UEFN_Mannequin/Rigs/ABP_UEFN_Mannequin_PostProcess",
    ],
    "cmc": [
        "/Game/Blueprints/SandboxCharacter_CMC_ABP",
        "/Game/Characters/UEFN_Mannequin/Meshes/SKM_UEFN_Mannequin",
        "/Game/Characters/UEFN_Mannequin/Rigs/ABP_UEFN_Mannequin_PostProcess",
    ],
}


def package_path(path: str) -> str:
    """Normalize an object path (/Game/X.X) to a package path (/Game/X)."""
    leaf = path.rsplit("/", 1)[-1]
    suffix = f".{leaf}"
    return path[:-len(suffix)] if path.endswith(suffix) else path


def dependency_closure(registry, roots: list[str]) -> tuple[list[str], list[str]]:
    options = unreal.AssetRegistryDependencyOptions()
    options.include_soft_package_references = True
    options.include_hard_package_references = True
    options.include_game_package_references = True
    options.include_editor_only_package_references = True
    pending = [package_path(root) for root in roots]
    visited: set[str] = set()
    missing: set[str] = set()
    while pending:
        package = pending.pop()
        if package in visited or not package.startswith("/Game/"):
            continue
        visited.add(package)
        if not registry.get_assets_by_package_name(unreal.Name(package)):
            missing.add(package)
        for dependency in registry.get_dependencies(package, options):
            dep = str(dependency)
            if dep.startswith("/Game/") and dep not in visited:
                pending.append(dep)
    return sorted(visited), sorted(missing)


def main() -> None:
    output_path = os.environ.get("GASP_VALIDATION_OUTPUT", "").strip()
    profile = os.environ.get("GASP_PROFILE", "Mover").strip().lower()
    if not output_path:
        raise RuntimeError("GASP_VALIDATION_OUTPUT is required")
    if profile not in PROFILE_ASSETS:
        raise RuntimeError(f"Unsupported GASP_PROFILE '{profile}'")

    issues: list[str] = []
    roots = PROFILE_ASSETS[profile]
    registry = unreal.AssetRegistryHelpers.get_asset_registry()
    registry.search_all_assets(True)
    missing_roots = [root for root in roots if not unreal.EditorAssetLibrary.does_asset_exist(root)]
    if missing_roots:
        issues.append(f"Missing entry assets: {missing_roots}")

    closure, missing_dependencies = dependency_closure(registry, roots)
    if missing_dependencies:
        issues.append(f"Missing dependency packages: {missing_dependencies[:50]}")

    class_counts: Counter[str] = Counter()
    animation_root = unreal.Name("/Game/Characters/UEFN_Mannequin/Animations")
    for asset_data in registry.get_assets_by_path(animation_root, recursive=True):
        class_counts[str(asset_data.asset_class_path.asset_name)] += 1
    if class_counts["AnimSequence"] == 0:
        issues.append("No AnimSequence assets found")
    if class_counts["PoseSearchDatabase"] == 0:
        issues.append("No PoseSearchDatabase assets found")
    if class_counts["PoseSearchSchema"] == 0:
        issues.append("No PoseSearchSchema assets found")

    compile_succeeded = False
    blueprint_status = "missing"
    graph_names: list[str] = []
    if not missing_roots:
        anim_blueprint = unreal.load_asset(roots[0])
        if not isinstance(anim_blueprint, unreal.AnimBlueprint):
            issues.append(f"Entry is not an AnimBlueprint: {roots[0]}")
        else:
            graph_names = sorted(
                graph.get_name() for graph in unreal.BlueprintEditorLibrary.list_graphs(anim_blueprint))
            try:
                compile_succeeded = bool(unreal.BlueprintEditorLibrary.compile_blueprint(anim_blueprint))
                blueprint_status = str(anim_blueprint.get_editor_property("status"))
            except Exception as exc:
                issues.append(f"AnimBlueprint compile raised: {exc}")
            if not compile_succeeded:
                issues.append(f"AnimBlueprint compile failed with status {blueprint_status}")

    bridge_loaded = False
    try:
        import gasp_agent_bridge.toolsets  # noqa: F401
        bridge_loaded = True
    except Exception:
        issues.append("GASPAgentBridge Python module did not load")
        unreal.log_error(traceback.format_exc())

    report = {
        "schema_version": 1,
        "status": "PASS" if not issues else "FAIL",
        "profile": profile,
        "engine_version": unreal.SystemLibrary.get_engine_version(),
        "project_file": unreal.Paths.get_project_file_path(),
        "entry_assets": roots,
        "missing_entry_assets": missing_roots,
        "dependency_package_count": len(closure),
        "missing_dependency_packages": missing_dependencies,
        "class_counts": dict(sorted(class_counts.items())),
        "anim_blueprint_compile_succeeded": compile_succeeded,
        "anim_blueprint_status": blueprint_status,
        "anim_blueprint_graphs": graph_names,
        "gasp_agent_bridge_loaded": bridge_loaded,
        "issues": issues,
    }
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, sort_keys=True)
    if issues:
        unreal.log_error(f"GASP validation failed: {issues}")
    else:
        unreal.log(f"GASP validation passed: {output_path}")


main()

