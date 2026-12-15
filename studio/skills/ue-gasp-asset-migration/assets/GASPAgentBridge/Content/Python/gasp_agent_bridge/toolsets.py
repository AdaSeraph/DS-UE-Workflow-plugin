import json

import unreal
import toolset_registry
from toolset_registry.registration import Registration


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


def _profile(value: str) -> str:
    normalized = value.strip().lower()
    if normalized not in PROFILE_ASSETS:
        raise ValueError(f"Unsupported profile '{value}'. Expected Mover or CMC.")
    return normalized


def _package_path(asset_path: str) -> str:
    path = asset_path.strip()
    if not path.startswith("/"):
        raise ValueError(f"Expected a content package path, got '{asset_path}'.")
    leaf = path.rsplit("/", 1)[-1]
    suffix = f".{leaf}"
    return path[:-len(suffix)] if path.endswith(suffix) else path


def _dependency_closure(entry_assets: list[str], include_editor_only: bool) -> list[str]:
    registry = unreal.AssetRegistryHelpers.get_asset_registry()
    options = unreal.AssetRegistryDependencyOptions()
    options.include_soft_package_references = True
    options.include_hard_package_references = True
    options.include_game_package_references = True
    options.include_editor_only_package_references = include_editor_only

    pending = [_package_path(path) for path in entry_assets]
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


def _asset_exists(path: str) -> bool:
    return unreal.EditorAssetLibrary.does_asset_exist(_package_path(path))


def _class_count(root_path: str, class_leaf: str) -> int:
    registry = unreal.AssetRegistryHelpers.get_asset_registry()
    assets = registry.get_assets_by_path(unreal.Name(root_path), recursive=True)
    return sum(1 for asset in assets if str(asset.asset_class_path.asset_name) == class_leaf)


@unreal.uclass()
class GASPProjectTools(unreal.ToolsetDefinition):
    """Audits and validates UE 5.8 Game Animation Sample integrations."""

    @toolset_registry.tool_call
    @staticmethod
    def project_report() -> dict[str, str]:
        """Returns the engine, project and GASP asset summary for the open project."""
        project_file = unreal.Paths.get_project_file_path()
        return {
            "project_file": project_file,
            "project_name": unreal.Paths.get_base_filename(project_file),
            "engine_version": unreal.SystemLibrary.get_engine_version(),
            "mover_anim_blueprint": str(_asset_exists(PROFILE_ASSETS["mover"][0])),
            "cmc_anim_blueprint": str(_asset_exists(PROFILE_ASSETS["cmc"][0])),
            "animation_sequence_count": str(_class_count("/Game/Characters/UEFN_Mannequin/Animations", "AnimSequence")),
            "pose_search_database_count": str(_class_count("/Game/Characters/UEFN_Mannequin/Animations/MotionMatchingData", "PoseSearchDatabase")),
            "pose_search_schema_count": str(_class_count("/Game/Characters/UEFN_Mannequin/Animations/MotionMatchingData", "PoseSearchSchema")),
        }

    @toolset_registry.tool_call
    @staticmethod
    def dependency_closure(entry_assets: list[str], include_editor_only: bool = True) -> list[str]:
        """Returns every /Game package required by the supplied assets.

        Args:
            entry_assets: Package or object paths used as dependency roots.
            include_editor_only: Include editor-only package references while reconstructing.
        """
        return _dependency_closure(entry_assets, include_editor_only)

    @toolset_registry.tool_call
    @staticmethod
    def validate_core(profile: str = "Mover") -> dict[str, str]:
        """Validates the selected GASP profile and returns a structured status map.

        Args:
            profile: Mover for the UE 5.8 path or CMC for compatibility.
        """
        selected = _profile(profile)
        missing_assets = [path for path in PROFILE_ASSETS[selected] if not _asset_exists(path)]
        animation_count = _class_count("/Game/Characters/UEFN_Mannequin/Animations", "AnimSequence")
        database_count = _class_count(
            "/Game/Characters/UEFN_Mannequin/Animations/MotionMatchingData", "PoseSearchDatabase")
        schema_count = _class_count(
            "/Game/Characters/UEFN_Mannequin/Animations/MotionMatchingData", "PoseSearchSchema")
        issues = []
        if missing_assets:
            issues.append("Missing required assets")
        if animation_count == 0:
            issues.append("No AnimSequence assets under the UEFN animation root")
        if database_count == 0:
            issues.append("No PoseSearchDatabase assets under MotionMatchingData")
        if schema_count == 0:
            issues.append("No PoseSearchSchema assets under MotionMatchingData")
        return {
            "status": "PASS" if not issues else "FAIL",
            "profile": selected,
            "missing_assets_json": json.dumps(missing_assets),
            "issues_json": json.dumps(issues),
            "animation_sequence_count": str(animation_count),
            "pose_search_database_count": str(database_count),
            "pose_search_schema_count": str(schema_count),
        }

    @toolset_registry.tool_call
    @staticmethod
    def inspect_anim_blueprint(asset_path: str) -> dict[str, str]:
        """Returns class, skeleton and graph information for a GASP AnimBlueprint.

        Args:
            asset_path: Package or object path for an AnimBlueprint.
        """
        blueprint = unreal.load_asset(_package_path(asset_path))
        if blueprint is None or not isinstance(blueprint, unreal.AnimBlueprint):
            raise ValueError(f"Asset is not an AnimBlueprint: {asset_path}")
        graphs = [graph.get_name() for graph in unreal.BlueprintEditorLibrary.list_graphs(blueprint)]
        skeleton = blueprint.get_editor_property("target_skeleton")
        return {
            "asset": blueprint.get_path_name(),
            "class": blueprint.get_class().get_name(),
            "target_skeleton": skeleton.get_path_name() if skeleton else "",
            "graphs_json": json.dumps(sorted(graphs)),
            "status": str(blueprint.get_editor_property("status")),
        }

    @toolset_registry.tool_call
    @staticmethod
    def validate_attack_assets(
            montage_paths: list[str], skeleton_path: str, required_slot: str = "UpperBody") -> dict[str, str]:
        """Checks montage type, skeleton compatibility and required slot membership.

        Args:
            montage_paths: Attack montage package or object paths.
            skeleton_path: Expected Skeleton asset path.
            required_slot: Slot that each montage must expose.
        """
        expected_skeleton = unreal.load_asset(_package_path(skeleton_path))
        if expected_skeleton is None or not isinstance(expected_skeleton, unreal.Skeleton):
            raise ValueError(f"Expected skeleton not found: {skeleton_path}")
        issues: list[str] = []
        inspected: dict[str, str] = {}
        if not montage_paths:
            issues.append("No montage assets supplied")
        for path in montage_paths:
            asset = unreal.load_asset(_package_path(path))
            if asset is None or not isinstance(asset, unreal.AnimMontage):
                issues.append(f"{path}: not an AnimMontage")
                continue
            montage_skeleton = asset.get_editor_property("skeleton")
            if montage_skeleton != expected_skeleton:
                issues.append(f"{path}: skeleton mismatch")
            slots: list[str] = []
            for track in asset.get_editor_property("slot_anim_tracks"):
                slots.append(str(track.get_editor_property("slot_name")))
            inspected[path] = ",".join(slots)
            if required_slot not in slots:
                issues.append(f"{path}: missing slot {required_slot}")
        return {
            "status": "PASS" if not issues else "FAIL",
            "issues_json": json.dumps(issues),
            "montage_slots_json": json.dumps(inspected, sort_keys=True),
        }


REGISTRATION = Registration([GASPProjectTools])
