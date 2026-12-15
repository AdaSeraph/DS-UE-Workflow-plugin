"""Generate a dependency-complete GASP package manifest inside Unreal Editor-Cmd."""

import json
import os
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
    leaf = path.rsplit("/", 1)[-1]
    suffix = f".{leaf}"
    return path[:-len(suffix)] if path.endswith(suffix) else path


def dependency_closure(registry, roots: list[str]) -> list[str]:
    options = unreal.AssetRegistryDependencyOptions()
    options.include_soft_package_references = True
    options.include_hard_package_references = True
    options.include_game_package_references = True
    options.include_editor_only_package_references = True

    pending = [package_path(root) for root in roots]
    visited: set[str] = set()
    while pending:
        package = pending.pop()
        if package in visited or not package.startswith("/Game/"):
            continue
        visited.add(package)
        for dependency in registry.get_dependencies(package, options):
            dep = str(dependency)
            if dep.startswith("/Game/") and dep not in visited:
                pending.append(dep)
    return sorted(visited)


def package_file(package: str) -> str | None:
    relative = package.removeprefix("/Game/").replace("/", os.sep)
    base = os.path.join(unreal.Paths.project_content_dir(), relative)
    for extension in (".uasset", ".umap"):
        candidate = base + extension
        if os.path.isfile(candidate):
            return os.path.relpath(candidate, unreal.Paths.project_dir()).replace("\\", "/")
    return None


def main() -> None:
    output_path = os.environ.get("GASP_MANIFEST_OUTPUT", "").strip()
    profile = os.environ.get("GASP_PROFILE", "Mover").strip().lower()
    if not output_path:
        raise RuntimeError("GASP_MANIFEST_OUTPUT is required")
    if profile not in PROFILE_ASSETS:
        raise RuntimeError(f"Unsupported GASP_PROFILE '{profile}'")

    registry = unreal.AssetRegistryHelpers.get_asset_registry()
    registry.search_all_assets(True)
    roots = PROFILE_ASSETS[profile]
    missing_roots = [root for root in roots if not unreal.EditorAssetLibrary.does_asset_exist(root)]
    packages = dependency_closure(registry, roots)

    files: list[str] = []
    missing_package_files: list[str] = []
    class_counts: Counter[str] = Counter()
    for package in packages:
        found_file = package_file(package)
        if found_file:
            files.append(found_file)
        else:
            missing_package_files.append(package)
        for asset_data in registry.get_assets_by_package_name(unreal.Name(package)):
            class_counts[str(asset_data.asset_class_path.asset_name)] += 1

    anim_blueprint = unreal.load_asset(roots[0])
    graph_names: list[str] = []
    target_skeleton = ""
    if isinstance(anim_blueprint, unreal.AnimBlueprint):
        graph_names = sorted(
            graph.get_name() for graph in unreal.BlueprintEditorLibrary.list_graphs(anim_blueprint))
        skeleton = anim_blueprint.get_editor_property("target_skeleton")
        target_skeleton = skeleton.get_path_name() if skeleton else ""

    manifest = {
        "schema_version": 1,
        "engine_version": unreal.SystemLibrary.get_engine_version(),
        "project_file": unreal.Paths.get_project_file_path(),
        "profile": profile,
        "entry_assets": roots,
        "package_count": len(packages),
        "packages": packages,
        "files": sorted(files),
        "missing_entry_assets": missing_roots,
        "missing_package_files": missing_package_files,
        "class_counts": dict(sorted(class_counts.items())),
        "anim_blueprint_graphs": graph_names,
        "target_skeleton": target_skeleton,
    }

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2, sort_keys=True)
    unreal.log(f"GASP manifest written to {output_path}: {len(packages)} packages")


main()

