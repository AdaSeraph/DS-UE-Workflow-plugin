"""T4 project 04 tools for ALS-Refactored linked animation layers.

The heavy editor work lives in ``UAnimLocoLinkedLayerLibrary``.  This module
keeps the MCP surface predictable and applies the same write guard used by the
other AnimLoco toolsets.  All mutating calls default to a transaction rollback
and may only target ``/Game/_AnimBuild/``.
"""
import json
from typing import Any

import toolset_registry
import unreal

from animloco.toolsets._helpers import envelope, guarded_write


_DEFAULT_ROOTS = ["/Game/_AnimBuild/"]


def _decode_bridge_result(raw: Any) -> dict[str, Any]:
    """Decode a bridge JSON result while preserving useful raw diagnostics."""
    if isinstance(raw, str):
        try:
            value = json.loads(raw)
            return value if isinstance(value, dict) else {"data": value}
        except (TypeError, ValueError):
            return {"raw": raw}
    if isinstance(raw, dict):
        return raw
    return {"raw": str(raw)}


def _bridge_error(tool: str, message: str, asset: str = "") -> str:
    return envelope(tool, {"error": message}, ok=False, asset=asset)


def _json_object(value: str, label: str) -> tuple[Any | None, str | None]:
    try:
        decoded = json.loads(value) if isinstance(value, str) else value
    except (TypeError, ValueError) as exc:
        return None, f"{label} must be valid JSON: {exc}"
    return decoded, None


@unreal.uclass()
class AnimLocoLinkedLayerTools(unreal.ToolsetDefinition):
    """ALS-Refactored AnimLayerInterface, LinkedAnimGraph and GameplayTag tools."""

    @toolset_registry.tool_call
    @staticmethod
    def create_anim_layer_interface(
        package_path: str,
        asset_name: str,
        layer_signatures_json: str,
        dry_run: bool = True,
        allowed_roots: list[str] | None = None,
    ) -> str:
        """Create an AnimLayerInterface and return pose/parameter signature metadata.

        ``layer_signatures_json`` is a list of objects with ``name``, optional
        ``inputs`` and optional ``output_pose_name`` fields.  Each input has a
        ``name``, ``type`` (``pose``, ``float``, ``bool``, ``int``, ``tag`` or
        ``tag_container``), and optional ``default`` value.
        """
        tool = "AnimLocoLinkedLayerTools.create_anim_layer_interface"
        signatures, error = _json_object(layer_signatures_json, "layer_signatures_json")
        if error:
            return _bridge_error(tool, error)
        if not isinstance(signatures, list) or not signatures:
            return _bridge_error(tool, "layer_signatures_json must be a non-empty JSON list")
        target = f"{package_path.rstrip('/')}/{asset_name}"
        with guarded_write(tool, allowed_roots or _DEFAULT_ROOTS, dry_run, target) as guard:
            if dry_run:
                result = {
                    "ok": True,
                    "data": {
                        "package": target,
                        "requested_layers": signatures,
                        "note": "Dry run planned only. No interface package or layer graph was created.",
                    },
                }
            else:
                raw = unreal.AnimLocoLinkedLayerLibrary.create_anim_layer_interface(
                    package_path, asset_name, json.dumps(signatures, ensure_ascii=False)
                )
                result = _decode_bridge_result(raw)
                if not result.get("ok", bool(result.get("asset"))):
                    guard["force_rollback"] = True
        return envelope(
            tool,
            result.get("data", result),
            ok=bool(result.get("ok", False)) and bool(guard["result"].get("ok", False)),
            asset=target,
            guard=guard["result"],
        )

    @toolset_registry.tool_call
    @staticmethod
    def implement_anim_layer_interface(
        target_abp_path: str,
        interface_path: str,
        dry_run: bool = True,
        allowed_roots: list[str] | None = None,
        layer_graphs_json: str = "[]",
    ) -> str:
        """Implement an AnimLayerInterface and materialize LinkedInputPose/Blend/Root layer graphs."""
        tool = "AnimLocoLinkedLayerTools.implement_anim_layer_interface"
        graphs, error = _json_object(layer_graphs_json, "layer_graphs_json")
        if error:
            return _bridge_error(tool, error, target_abp_path)
        if not isinstance(graphs, list):
            return _bridge_error(tool, "layer_graphs_json must be a JSON list", target_abp_path)
        guard_roots = list(allowed_roots or _DEFAULT_ROOTS)
        if target_abp_path.startswith("/Game/_AnimBuild/") and "/ALS/" not in guard_roots:
            guard_roots.append("/ALS/")
        with guarded_write(tool, guard_roots, dry_run, target_abp_path) as guard:
            if dry_run:
                result = {
                    "ok": True,
                    "data": {
                        "target": target_abp_path,
                        "interface": interface_path,
                        "planned_layer_graphs": graphs,
                        "note": "Dry run planned only. No interface graph or node was created.",
                    },
                }
            else:
                raw = unreal.AnimLocoLinkedLayerLibrary.implement_anim_layer_interface(
                    target_abp_path, interface_path, json.dumps(graphs, ensure_ascii=False)
                )
                result = _decode_bridge_result(raw)
                if not result.get("ok", False):
                    guard["force_rollback"] = True
        return envelope(
            tool,
            result.get("data", result),
            ok=bool(result.get("ok", False)) and bool(guard["result"].get("ok", False)),
            asset=target_abp_path,
            guard=guard["result"],
        )

    @toolset_registry.tool_call
    @staticmethod
    def add_and_bind_linked_anim_node(
        abp_path: str,
        graph_name: str,
        node_kind: str,
        interface_path: str = "",
        layer_name: str = "",
        instance_class_path: str = "",
        pin_bindings_json: str = "{}",
        dynamic_switch: bool = False,
        dry_run: bool = True,
        allowed_roots: list[str] | None = None,
        dynamic_switch_json: str = "{}",
    ) -> str:
        """Add a LinkedAnimLayer or LinkedAnimGraph and apply literal pin defaults.

        ``node_kind`` accepts ``layer`` or ``graph``.  ``pin_bindings_json`` is
        a map from destination pin names to source pin/variable names.  When
        ``dynamic_switch`` is true the bridge also emits Link/Unlink K2 calls.
        """
        tool = "AnimLocoLinkedLayerTools.add_and_bind_linked_anim_node"
        bindings, error = _json_object(pin_bindings_json, "pin_bindings_json")
        if error:
            return _bridge_error(tool, error, abp_path)
        if not isinstance(bindings, dict):
            return _bridge_error(tool, "pin_bindings_json must be a JSON object", abp_path)
        switches, error = _json_object(dynamic_switch_json, "dynamic_switch_json")
        if error:
            return _bridge_error(tool, error, abp_path)
        if not isinstance(switches, dict):
            return _bridge_error(tool, "dynamic_switch_json must be a JSON object", abp_path)
        kind = str(node_kind).strip().lower()
        if kind not in ("layer", "linked_layer", "graph", "linked_graph"):
            return _bridge_error(tool, "node_kind must be layer or graph", abp_path)
        with guarded_write(tool, allowed_roots or _DEFAULT_ROOTS, dry_run, abp_path) as guard:
            raw = unreal.AnimLocoLinkedLayerLibrary.add_and_bind_linked_anim_node(
                abp_path,
                graph_name,
                kind,
                interface_path,
                layer_name,
                instance_class_path,
                json.dumps(bindings, ensure_ascii=False),
                bool(dynamic_switch),
                json.dumps(switches, ensure_ascii=False),
            )
            result = _decode_bridge_result(raw)
            if not result.get("ok", False):
                guard["force_rollback"] = True
        return envelope(
            tool,
            result.get("data", result),
            ok=bool(result.get("ok", False)) and bool(guard["result"].get("ok", False)),
            asset=abp_path,
            guard=guard["result"],
        )

    @toolset_registry.tool_call
    @staticmethod
    def create_anim_blueprint(
        package_path: str,
        asset_name: str,
        skeleton_path: str,
        parent_class_path: str = "/Script/Engine.AnimInstance",
        dry_run: bool = True,
        allowed_roots: list[str] | None = None,
    ) -> str:
        """Create a guarded AnimBlueprint for a generated linked-layer fixture."""
        tool = "AnimLocoLinkedLayerTools.create_anim_blueprint"
        target = f"{package_path.rstrip('/')}/{asset_name}"
        guard_roots = list(allowed_roots or _DEFAULT_ROOTS)
        if "/ALS/" not in guard_roots:
            guard_roots.append("/ALS/")
        with guarded_write(tool, guard_roots, dry_run, target) as guard:
            if dry_run:
                result = {
                    "ok": True,
                    "data": {
                        "blueprint": target,
                        "skeleton": skeleton_path,
                        "parent_class": parent_class_path,
                        "note": "Dry run planned only. No AnimBlueprint was created.",
                    },
                }
            else:
                try:
                    asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
                    blueprint = unreal.load_asset(target) if unreal.EditorAssetLibrary.does_asset_exist(target) else None
                    if not blueprint:
                        factory = unreal.AnimBlueprintFactory()
                        parent = unreal.load_class(None, parent_class_path)
                        skeleton = unreal.load_asset(skeleton_path)
                        factory.set_editor_property("parent_class", parent)
                        factory.set_editor_property("target_skeleton", skeleton)
                        blueprint = asset_tools.create_asset(asset_name, package_path, unreal.AnimBlueprint, factory)
                        if not blueprint:
                            blueprint = unreal.load_asset(target)
                    if not blueprint:
                        raise RuntimeError("AnimBlueprintFactory returned no asset")
                    unreal.BlueprintEditorLibrary.compile_blueprint(blueprint)
                    result = {
                        "ok": True,
                        "data": {
                            "blueprint": blueprint.get_path_name(),
                            "class": blueprint.generated_class().get_path_name() if blueprint.generated_class() else "",
                            "skeleton": skeleton_path,
                            "parent_class": parent_class_path,
                        },
                    }
                except Exception as exc:
                    result = {"ok": False, "data": {"error": str(exc)}}
                    guard["force_rollback"] = True
        return envelope(
            tool,
            result.get("data", result),
            ok=bool(result.get("ok", False)) and bool(guard["result"].get("ok", False)),
            asset=target,
            guard=guard["result"],
        )

    @toolset_registry.tool_call
    @staticmethod
    def list_gameplay_tags(prefix: str = "Als.") -> str:
        """List registered GameplayTags, optionally filtered by prefix."""
        tool = "AnimLocoLinkedLayerTools.list_gameplay_tags"
        raw = unreal.AnimLocoLinkedLayerLibrary.list_gameplay_tags(prefix or "")
        result = _decode_bridge_result(raw)
        return envelope(tool, result.get("data", result), ok=bool(result.get("ok", False)))

    @toolset_registry.tool_call
    @staticmethod
    def configure_gameplay_tag_pins(
        abp_path: str,
        graph_name: str,
        node_id: str,
        pin_values_json: str,
        dry_run: bool = True,
        allowed_roots: list[str] | None = None,
    ) -> str:
        """Set FGameplayTag and FGameplayTagContainer pin literals on a node."""
        tool = "AnimLocoLinkedLayerTools.configure_gameplay_tag_pins"
        values, error = _json_object(pin_values_json, "pin_values_json")
        if error:
            return _bridge_error(tool, error, abp_path)
        if not isinstance(values, dict):
            return _bridge_error(tool, "pin_values_json must be a JSON object", abp_path)
        with guarded_write(tool, allowed_roots or _DEFAULT_ROOTS, dry_run, abp_path) as guard:
            raw = unreal.AnimLocoLinkedLayerLibrary.configure_gameplay_tag_pins(
                abp_path, graph_name, node_id, json.dumps(values, ensure_ascii=False)
            )
            result = _decode_bridge_result(raw)
            if not result.get("ok", False):
                guard["force_rollback"] = True
        return envelope(
            tool,
            result.get("data", result),
            ok=bool(result.get("ok", False)) and bool(guard["result"].get("ok", False)),
            asset=abp_path,
            guard=guard["result"],
        )

    @toolset_registry.tool_call
    @staticmethod
    def create_or_update_data_asset(
        package_path: str,
        asset_name: str,
        class_path: str,
        properties_json: str,
        dry_run: bool = True,
        allowed_roots: list[str] | None = None,
    ) -> str:
        """Create or update a DataAsset and recursively apply JSON properties."""
        tool = "AnimLocoLinkedLayerTools.create_or_update_data_asset"
        properties, error = _json_object(properties_json, "properties_json")
        if error:
            return _bridge_error(tool, error)
        if not isinstance(properties, dict):
            return _bridge_error(tool, "properties_json must be a JSON object")
        target = f"{package_path.rstrip('/')}/{asset_name}"
        with guarded_write(tool, allowed_roots or _DEFAULT_ROOTS, dry_run, target) as guard:
            if dry_run:
                result = {
                    "ok": True,
                    "data": {
                        "asset": target,
                        "properties_applied": 0,
                        "properties_requested": len(properties),
                        "note": "Dry run planned only. No DataAsset was created or modified.",
                    },
                }
            else:
                raw = unreal.AnimLocoLinkedLayerLibrary.create_or_update_data_asset(
                    package_path,
                    asset_name,
                    class_path,
                    json.dumps(properties, ensure_ascii=False),
                )
                result = _decode_bridge_result(raw)
                if not result.get("ok", False):
                    guard["force_rollback"] = True
        return envelope(
            tool,
            result.get("data", result),
            ok=bool(result.get("ok", False)) and bool(guard["result"].get("ok", False)),
            asset=target,
            guard=guard["result"],
        )


__all__ = ["AnimLocoLinkedLayerTools"]
