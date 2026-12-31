"""GASP core authoring tools for Blueprint, AnimGraph, PoseSearch and Control Rig.

The editor-facing implementation is deliberately a thin, validated wrapper around
the ``AnimLocoGaspCoreLibrary`` bridge.  Keeping the public contract here means the
toolset can be imported and unit-tested on a machine without Unreal installed.  In
the editor, all mutating calls are enclosed in :func:`guarded_write`, default to a
dry run, and are restricted to ``/Game/_AnimBuild/``.
"""

from __future__ import annotations

import json
from contextlib import contextmanager
from typing import Any, Mapping, Sequence

try:  # Unreal and ToolsetRegistry are only available in the editor process.
    import toolset_registry  # type: ignore
except Exception:  # pragma: no cover - exercised by standalone unit tests
    class _ToolsetRegistryShim:
        @staticmethod
        def tool_call(function):
            return function

    toolset_registry = _ToolsetRegistryShim()  # type: ignore

try:
    import unreal  # type: ignore
except Exception:  # pragma: no cover - exercised by standalone unit tests
    class _UnrealShim:
        class ToolsetDefinition:
            pass

        @staticmethod
        def uclass():
            return lambda cls: cls

    unreal = _UnrealShim()  # type: ignore

try:
    from animloco.toolsets._helpers import envelope, guarded_write
except Exception:  # pragma: no cover - fallback keeps this module importable off-editor
    def envelope(tool: str, data: Any, ok: bool = True, asset: str = "", detail: str = "summary",
                 warnings: list[str] | None = None, guard: dict[str, Any] | None = None) -> str:
        payload: dict[str, Any] = {
            "ok": bool(ok), "engine": "5.8", "engine_version": "5.8",
            "tool": tool, "detail": detail, "data": data,
        }
        if asset:
            payload["asset"] = asset
        if warnings:
            payload["warnings"] = warnings
        if guard is not None:
            payload["guard"] = guard
        return json.dumps(payload, ensure_ascii=False, indent=2)

    @contextmanager
    def guarded_write(tool: str, allowed_roots: list[str] | None = None,
                      dry_run: bool = True, target_path: str = ""):
        state: dict[str, Any] = {"force_rollback": False, "result": {}}
        try:
            yield state
        except Exception:
            state["force_rollback"] = True
            raise
        finally:
            state["result"] = {
                "ok": not state["force_rollback"],
                "dry_run": bool(dry_run),
                "rolled_back": bool(dry_run or state["force_rollback"]),
                "target_path": target_path,
            }


DEFAULT_ALLOWED_ROOTS = ["/Game/_AnimBuild/"]
_TOOL_PREFIX = "AnimLocoGaspCoreTools"


def _strip_asset_suffix(path: str) -> str:
    return str(path or "").split(".", 1)[0]


def _target(package_path: str, asset_name: str) -> str:
    return f"{str(package_path).rstrip('/')}/{str(asset_name).lstrip('/')}"


def _root_error(path: str, allowed_roots: Sequence[str] | None = None) -> str | None:
    roots = tuple(allowed_roots or DEFAULT_ALLOWED_ROOTS)
    candidate = _strip_asset_suffix(path).rstrip("/") + "/"
    if not any(candidate.startswith(str(root).rstrip("/") + "/") for root in roots):
        return f"Write target must be under one of {list(roots)}: {path}"
    return None


def _json_object(raw: str | Mapping[str, Any] | None, name: str) -> dict[str, Any]:
    if raw is None or raw == "":
        return {}
    value: Any = json.loads(raw) if isinstance(raw, str) else raw
    if not isinstance(value, Mapping):
        raise ValueError(f"{name} must be a JSON object")
    return dict(value)


def _json_list(raw: str | Sequence[Any] | None, name: str) -> list[Any]:
    if raw is None or raw == "":
        return []
    value: Any = json.loads(raw) if isinstance(raw, str) else raw
    if not isinstance(value, list):
        raise ValueError(f"{name} must be a JSON array")
    return list(value)


def _bridge(name: str, *args: Any, **kwargs: Any) -> Any:
    """Call the dedicated bridge when present, returning ``None`` off-editor.

    A small amount of name tolerance keeps the toolset compatible with the
    BlueprintService/AnimGraphService names used by older plugin builds.
    """
    bridge = getattr(unreal, "AnimLocoGaspCoreLibrary", None)
    lookup = {"create_or_update_database": "update_pose_search_database"}.get(name, name)
    pascal_name = "".join(part[:1].upper() + part[1:] for part in lookup.split("_") if part)
    candidates = [lookup, lookup[0].upper() + lookup[1:], pascal_name]
    if bridge:
        for candidate in candidates:
            method = getattr(bridge, candidate, None)
            if callable(method):
                return method(*args, **kwargs)
    for service_name in ("BlueprintService", "AnimGraphService", "ControlRigService", "PoseSearchService"):
        service = getattr(unreal, service_name, None)
        if service:
            for candidate in candidates:
                method = getattr(service, candidate, None)
                if callable(method):
                    return method(*args, **kwargs)
    return None


def _json_result(value: Any, fallback: Any = None) -> Any:
    if value is None:
        return fallback
    if isinstance(value, str):
        try:
            return json.loads(value)
        except Exception:
            return {"raw": value}
    return value


def _has_editor_bridge() -> bool:
    """Return whether the native bridge owns guarded-write lifecycle calls."""
    if getattr(unreal, "AnimLocoGaspCoreLibrary", None) is not None:
        return True
    return any(getattr(unreal, service_name, None) is not None for service_name in (
        "BlueprintService", "AnimGraphService", "ControlRigService", "PoseSearchService",
    ))


def _guarded_call(tool: str, target: str, dry_run: bool, allowed_roots: list[str] | None,
                  bridge_name: str, args: tuple[Any, ...] = (), *, request: Mapping[str, Any] | None = None,
                  data: Any = None) -> str:
    """Shared implementation for validated bridge writes.

    The native Project 01 bridge owns the C++ guarded-write lifecycle.  The
    fallback shim keeps the Python-only contract testable outside Unreal.
    """
    root_problem = _root_error(target, allowed_roots)
    if root_problem:
        return envelope(tool, {"error": root_problem}, ok=False, asset=target)

    bridge_input = json.dumps(dict(request), ensure_ascii=False) if request is not None else None

    if _has_editor_bridge():
        try:
            result = _json_result(
                _bridge(bridge_name, bridge_input) if bridge_input is not None else _bridge(bridge_name, *args),
                {},
            )
            if result is None:
                result = {}
            if not isinstance(result, Mapping):
                result = {"result": result}
            result_map = dict(result)
            bridge_guard = result_map.pop("guard", None)
            result_ok = bool(result_map.pop("ok", True))
            payload = dict(data or {})
            payload.update(result_map)
            guard_payload = _json_result(bridge_guard, None)
            return envelope(
                tool,
                payload,
                ok=result_ok,
                asset=target,
                guard=guard_payload if isinstance(guard_payload, Mapping) else None,
            )
        except Exception as exc:
            return envelope(tool, {"error": str(exc)}, ok=False, asset=target)

    # Standalone fallback.  This path is used by the offline contract tests
    # where Unreal and the native bridge are unavailable.
    try:
        with guarded_write(tool, allowed_roots or DEFAULT_ALLOWED_ROOTS, bool(dry_run), target) as guard:
            result = _json_result(_bridge(bridge_name, bridge_input) if bridge_input is not None else _bridge(bridge_name, *args), {})
            if result is None:
                result = {}
            if isinstance(result, Mapping) and (result.get("error") or result.get("ok") is False):
                guard["force_rollback"] = True
            payload = dict(data or {})
            if isinstance(result, Mapping):
                payload.update(result)
            else:
                payload["result"] = result
    except Exception as exc:
        return envelope(tool, {"error": str(exc)}, ok=False, asset=target)
    guard_result = guard.get("result") or {}
    return envelope(tool, payload, ok=bool(guard_result.get("ok", True)) and not guard.get("force_rollback", False),
                    asset=target, guard=guard_result)


def _read_call(tool: str, asset: str, bridge_name: str, request: Mapping[str, Any], detail: str = "summary") -> str:
    try:
        value = _json_result(_bridge(bridge_name, json.dumps(dict(request), ensure_ascii=False)), {})
        ok = not (isinstance(value, Mapping) and value.get("error"))
        return envelope(tool, value, ok=ok, asset=asset, detail=detail)
    except Exception as exc:
        return envelope(tool, {"error": str(exc)}, ok=False, asset=asset, detail=detail)


@unreal.uclass()
class AnimLocoBlueprintK2Tools(unreal.ToolsetDefinition):
    """Blueprint/K2, AnimGraph, BlendStack and Property Access authoring tools."""

    @toolset_registry.tool_call
    @staticmethod
    def create_blueprint_asset(package_path: str, asset_name: str, blueprint_type: str = "Blueprint",
                                parent_class_path: str = "", skeleton_path: str = "", dry_run: bool = True,
                                allowed_roots: list[str] | None = None) -> str:
        target = _target(package_path, asset_name)
        return _guarded_call(
            f"{_TOOL_PREFIX}.create_blueprint_asset", target, dry_run, allowed_roots,
            "create_blueprint_asset", (package_path, asset_name, blueprint_type, parent_class_path, skeleton_path),
            request={"package_path": package_path, "asset_name": asset_name, "blueprint_type": blueprint_type,
                     "parent_class": parent_class_path, "skeleton": skeleton_path, "target_path": target,
                     "dry_run": bool(dry_run), "allowed_roots": allowed_roots or DEFAULT_ALLOWED_ROOTS},
            data={"asset": target, "blueprint_type": blueprint_type},
        )

    @toolset_registry.tool_call
    @staticmethod
    def manage_blueprint_variables(asset_path: str, variables_json: str = "[]", remove_names_json: str = "[]",
                                    dry_run: bool = True, allowed_roots: list[str] | None = None) -> str:
        try:
            variables = _json_list(variables_json, "variables_json")
            remove_names = _json_list(remove_names_json, "remove_names_json")
        except (ValueError, json.JSONDecodeError) as exc:
            return envelope(f"{_TOOL_PREFIX}.manage_blueprint_variables", {"error": str(exc)}, ok=False, asset=asset_path)
        return _guarded_call(
            f"{_TOOL_PREFIX}.manage_blueprint_variables", asset_path, dry_run, allowed_roots,
            "manage_blueprint_variables", (asset_path, variables, remove_names),
            request={"blueprint": asset_path,
                     "name": (variables[0].get("name", "") if variables and isinstance(variables[0], Mapping) else (variables[0] if variables else (remove_names[0] if remove_names else ""))),
                     "type": (variables[0].get("type", "bool") if variables and isinstance(variables[0], Mapping) else "bool"),
                     "default": (variables[0].get("default", "") if variables and isinstance(variables[0], Mapping) else ""),
                     "remove": bool(remove_names), "variables": variables, "remove_names": remove_names,
                     "target_path": asset_path, "dry_run": bool(dry_run), "allowed_roots": allowed_roots or DEFAULT_ALLOWED_ROOTS},
            data={"variables_requested": len(variables), "remove_names": remove_names},
        )

    @toolset_registry.tool_call
    @staticmethod
    def manage_scs_components(asset_path: str, components_json: str = "[]", dry_run: bool = True,
                              allowed_roots: list[str] | None = None) -> str:
        try:
            components = _json_list(components_json, "components_json")
        except (ValueError, json.JSONDecodeError) as exc:
            return envelope(f"{_TOOL_PREFIX}.manage_scs_components", {"error": str(exc)}, ok=False, asset=asset_path)

        def _item_request(comp: Any) -> dict[str, Any]:
            c = comp if isinstance(comp, Mapping) else {}
            req: dict[str, Any] = {
                "blueprint": asset_path,
                "name": str(c.get("name", "") or ""),
                "component_class": str(c.get("class", c.get("component_class", "")) or ""),
                "parent": str(c.get("parent", "") or ""),
                "attach_socket": str(c.get("attach_socket", c.get("socket", "")) or ""),
                "components": components,
                "target_path": asset_path,
                "dry_run": bool(dry_run),
                "allowed_roots": allowed_roots or DEFAULT_ALLOWED_ROOTS,
            }
            for opt_key in ("action", "properties", "relative_location", "relative_rotation", "relative_scale", "op"):
                if opt_key in c:
                    req[opt_key] = c[opt_key]
            return req

        if len(components) > 1 and _has_editor_bridge():
            root_problem = _root_error(asset_path, allowed_roots)
            if root_problem:
                return envelope(f"{_TOOL_PREFIX}.manage_scs_components", {"error": root_problem}, ok=False, asset=asset_path)
            item_results: list[Any] = []
            all_ok = True
            last_guard: dict[str, Any] | None = None
            for comp in components:
                req = _item_request(comp)
                try:
                    raw = _bridge("manage_scs_components", json.dumps(req, ensure_ascii=False))
                    parsed = _json_result(raw, {})
                    if not isinstance(parsed, Mapping):
                        parsed = {"result": parsed}
                    rmap = dict(parsed)
                    g = _json_result(rmap.pop("guard", None), None)
                    if isinstance(g, Mapping):
                        last_guard = dict(g)
                    item_ok = bool(rmap.pop("ok", True))
                    if not item_ok:
                        all_ok = False
                    item_results.append({"name": req["name"], "attach_socket": req["attach_socket"], "ok": item_ok, **rmap})
                except Exception as exc:
                    all_ok = False
                    item_results.append({"name": req["name"], "attach_socket": req["attach_socket"], "ok": False, "error": str(exc)})
            return envelope(
                f"{_TOOL_PREFIX}.manage_scs_components",
                {"components_requested": len(components), "results": item_results},
                ok=all_ok,
                asset=asset_path,
                guard=last_guard,
            )

        first_req = _item_request(components[0] if components else {})
        return _guarded_call(
            f"{_TOOL_PREFIX}.manage_scs_components", asset_path, dry_run, allowed_roots,
            "manage_scs_components", (asset_path, components),
            request=first_req,
            data={"components_requested": len(components), "attach_socket": first_req.get("attach_socket", "")},
        )

    @toolset_registry.tool_call
    @staticmethod
    def create_or_get_function_graph(asset_path: str, graph_name: str, graph_type: str = "function",
                                     parent_graph: str = "", override: bool = False, dry_run: bool = True,
                                     allowed_roots: list[str] | None = None) -> str:
        return _guarded_call(
            f"{_TOOL_PREFIX}.create_or_get_function_graph", asset_path, dry_run, allowed_roots,
            "create_or_get_function_graph", (asset_path, graph_name, graph_type, parent_graph, bool(override)),
            request={"blueprint": asset_path, "name": graph_name, "graph_type": graph_type,
                     "parent_graph": parent_graph, "override": bool(override), "target_path": asset_path,
                     "dry_run": bool(dry_run), "allowed_roots": allowed_roots or DEFAULT_ALLOWED_ROOTS},
            data={"graph_name": graph_name, "graph_type": graph_type, "override": bool(override)},
        )

    @toolset_registry.tool_call
    @staticmethod
    def spawn_and_wire_k2_nodes(asset_path: str, graph_name: str, nodes_json: str = "[]", links_json: str = "[]",
                                dry_run: bool = True, allowed_roots: list[str] | None = None) -> str:
        try:
            nodes = _json_list(nodes_json, "nodes_json")
            links = _json_list(links_json, "links_json")
        except (ValueError, json.JSONDecodeError) as exc:
            return envelope(f"{_TOOL_PREFIX}.spawn_and_wire_k2_nodes", {"error": str(exc)}, ok=False, asset=asset_path)
        return _guarded_call(
            f"{_TOOL_PREFIX}.spawn_and_wire_k2_nodes", asset_path, dry_run, allowed_roots,
            "spawn_and_wire_k2_nodes", (asset_path, graph_name, nodes, links),
            request={"blueprint": asset_path, "graph": graph_name, "nodes": nodes, "links": links,
                     "target_path": asset_path, "dry_run": bool(dry_run), "allowed_roots": allowed_roots or DEFAULT_ALLOWED_ROOTS},
            data={"graph_name": graph_name, "nodes_requested": len(nodes), "links_requested": len(links)},
        )

    @toolset_registry.tool_call
    @staticmethod
    def create_anim_graph_node(asset_path: str, graph_name: str, node_type: str, node_id: str = "",
                               x: int = 0, y: int = 0, properties_json: str = "{}", dry_run: bool = True,
                               allowed_roots: list[str] | None = None) -> str:
        try:
            properties = _json_object(properties_json, "properties_json")
        except (ValueError, json.JSONDecodeError) as exc:
            return envelope(f"{_TOOL_PREFIX}.create_anim_graph_node", {"error": str(exc)}, ok=False, asset=asset_path)
        return _guarded_call(
            f"{_TOOL_PREFIX}.create_anim_graph_node", asset_path, dry_run, allowed_roots,
            "create_anim_graph_node", (asset_path, graph_name, node_type, node_id, int(x), int(y), properties),
            request={"blueprint": asset_path, "graph": graph_name, "nodes": [{"class": node_type, "id": node_id, "x": int(x), "y": int(y), "properties": properties}],
                     "target_path": asset_path, "dry_run": bool(dry_run), "allowed_roots": allowed_roots or DEFAULT_ALLOWED_ROOTS},
            data={"graph_name": graph_name, "node_type": node_type, "node_id": node_id},
        )

    @toolset_registry.tool_call
    @staticmethod
    def wire_anim_graph_pins(asset_path: str, graph_name: str, links_json: str = "[]", dry_run: bool = True,
                             allowed_roots: list[str] | None = None) -> str:
        try:
            links = _json_list(links_json, "links_json")
        except (ValueError, json.JSONDecodeError) as exc:
            return envelope(f"{_TOOL_PREFIX}.wire_anim_graph_pins", {"error": str(exc)}, ok=False, asset=asset_path)
        return _guarded_call(
            f"{_TOOL_PREFIX}.wire_anim_graph_pins", asset_path, dry_run, allowed_roots,
            "wire_anim_graph_pins", (asset_path, graph_name, links),
            request={"blueprint": asset_path, "graph": graph_name, "links": links,
                     "target_path": asset_path, "dry_run": bool(dry_run), "allowed_roots": allowed_roots or DEFAULT_ALLOWED_ROOTS},
            data={"graph_name": graph_name, "links_requested": len(links)},
        )

    @toolset_registry.tool_call
    @staticmethod
    def set_anim_node_properties(asset_path: str, graph_name: str, node_id: str, properties_json: str = "{}",
                                 pin_defaults_json: str = "{}", dry_run: bool = True,
                                 allowed_roots: list[str] | None = None) -> str:
        try:
            properties = _json_object(properties_json, "properties_json")
            pin_defaults = _json_object(pin_defaults_json, "pin_defaults_json")
        except (ValueError, json.JSONDecodeError) as exc:
            return envelope(f"{_TOOL_PREFIX}.set_anim_node_properties", {"error": str(exc)}, ok=False, asset=asset_path)
        return _guarded_call(
            f"{_TOOL_PREFIX}.set_anim_node_properties", asset_path, dry_run, allowed_roots,
            "set_anim_node_properties", (asset_path, graph_name, node_id, properties, pin_defaults),
            request={"blueprint": asset_path, "graph": graph_name, "node_id": node_id, "properties": properties,
                     "pin_defaults": pin_defaults, "target_path": asset_path, "dry_run": bool(dry_run),
                     "allowed_roots": allowed_roots or DEFAULT_ALLOWED_ROOTS},
            data={"graph_name": graph_name, "node_id": node_id, "properties": properties, "pin_defaults": pin_defaults},
        )

    @toolset_registry.tool_call
    @staticmethod
    def author_blend_stack_sample_graph(asset_path: str, graph_name: str = "AnimGraph", node_id: str = "",
                                         sample_graph_json: str = "{}", dry_run: bool = True,
                                         allowed_roots: list[str] | None = None) -> str:
        try:
            spec = _json_object(sample_graph_json, "sample_graph_json")
        except (ValueError, json.JSONDecodeError) as exc:
            return envelope(f"{_TOOL_PREFIX}.author_blend_stack_sample_graph", {"error": str(exc)}, ok=False, asset=asset_path)
        chain = spec.get("chain") or [
            "BlendStackInput", "LocalToComponent", "OrientationWarping",
            "ResetRoot", "Steering", "Steering", "ComponentToLocal", "Output",
        ]
        spec = {**spec, "chain": chain, "orientation_warping_target_time": spec.get("orientation_warping_target_time", 0.0)}
        return _guarded_call(
            f"{_TOOL_PREFIX}.author_blend_stack_sample_graph", asset_path, dry_run, allowed_roots,
            "author_blend_stack_sample_graph", (asset_path, graph_name, node_id, spec),
            request={"blueprint": asset_path, "graph": graph_name, "node_id": node_id, "sample_graph": spec,
                     "target_path": asset_path, "dry_run": bool(dry_run), "allowed_roots": allowed_roots or DEFAULT_ALLOWED_ROOTS},
            data={"graph_name": graph_name, "node_id": node_id, "chain": chain},
        )

    @toolset_registry.tool_call
    @staticmethod
    def bind_property_access_on_node(asset_path: str, graph_name: str, node_id: str,
                                     bindings_json: str = "{}", dry_run: bool = True,
                                     allowed_roots: list[str] | None = None) -> str:
        try:
            bindings = _json_object(bindings_json, "bindings_json")
        except (ValueError, json.JSONDecodeError) as exc:
            return envelope(f"{_TOOL_PREFIX}.bind_property_access_on_node", {"error": str(exc)}, ok=False, asset=asset_path)
        return _guarded_call(
            f"{_TOOL_PREFIX}.bind_property_access_on_node", asset_path, dry_run, allowed_roots,
            "bind_property_access_on_node", (asset_path, graph_name, node_id, bindings),
            request={"blueprint": asset_path, "graph": graph_name, "node_id": node_id, "bindings": bindings,
                     "pin": bindings.get("pin", ""), "variable": bindings.get("variable", ""),
                     "property_path": bindings.get("property_path", ""), "target_path": asset_path,
                     "dry_run": bool(dry_run), "allowed_roots": allowed_roots or DEFAULT_ALLOWED_ROOTS},
            data={"graph_name": graph_name, "node_id": node_id, "bindings": bindings},
        )

    @toolset_registry.tool_call
    @staticmethod
    def dump_property_access_bindings(asset_path: str, graph_name: str = "", node_id: str = "") -> str:
        return _read_call(
            f"{_TOOL_PREFIX}.dump_property_access_bindings", asset_path,
            "dump_property_access_bindings",
            {"blueprint": asset_path, "graph": graph_name, "node_id": node_id,
             "property_path": ""}, detail="full",
        )

    @toolset_registry.tool_call
    @staticmethod
    def author_pose_search_schema_channels(package_path: str, asset_name: str, skeleton_path: str,
                                            channels_json: str = "[]", sample_rate: int = 30,
                                            trajectory_weight: float = 1.0, dry_run: bool = True,
                                            allowed_roots: list[str] | None = None) -> str:
        target = _target(package_path, asset_name)
        try:
            channels = _json_list(channels_json, "channels_json")
        except (ValueError, json.JSONDecodeError) as exc:
            return envelope(f"{_TOOL_PREFIX}.author_pose_search_schema_channels", {"error": str(exc)}, ok=False, asset=target)
        # Explicitly force trajectory weight to 1.0 unless the caller opts into another value.
        return _guarded_call(
            f"{_TOOL_PREFIX}.author_pose_search_schema_channels", target, dry_run, allowed_roots,
            "author_pose_search_schema_channels", (package_path, asset_name, skeleton_path, channels, int(sample_rate), float(trajectory_weight)),
            request={"schema": target, "skeleton": skeleton_path, "channels": channels, "sample_rate": int(sample_rate),
                     "trajectory_weight": float(trajectory_weight),
                     "properties": {"channels": channels, "sample_rate": int(sample_rate),
                                    "trajectory_weight": float(trajectory_weight)},
                     "target_path": target, "dry_run": bool(dry_run),
                     "allowed_roots": allowed_roots or DEFAULT_ALLOWED_ROOTS},
            data={"schema": target, "channels_requested": len(channels), "trajectory_weight": float(trajectory_weight)},
        )

    @toolset_registry.tool_call
    @staticmethod
    def create_or_update_normalization_set(package_path: str, asset_name: str, databases_json: str = "[]",
                                            dry_run: bool = True, allowed_roots: list[str] | None = None) -> str:
        target = _target(package_path, asset_name)
        try:
            databases = _json_list(databases_json, "databases_json")
        except (ValueError, json.JSONDecodeError) as exc:
            return envelope(f"{_TOOL_PREFIX}.create_or_update_normalization_set", {"error": str(exc)}, ok=False, asset=target)
        return _guarded_call(
            f"{_TOOL_PREFIX}.create_or_update_normalization_set", target, dry_run, allowed_roots,
            "create_or_update_normalization_set", (package_path, asset_name, databases),
            request={"package_path": package_path, "asset_name": asset_name, "databases": databases,
                     "target_path": target, "dry_run": bool(dry_run), "allowed_roots": allowed_roots or DEFAULT_ALLOWED_ROOTS},
            data={"normalization_set": target, "databases": databases},
        )

    @toolset_registry.tool_call
    @staticmethod
    def create_or_update_database(package_path: str, asset_name: str, schema_path: str, entries_json: str = "[]",
                                  continuing_pose_cost_bias: float = 0.0, base_cost_bias: float = 0.0,
                                  looping_cost_bias: float = 0.0, pose_search_mode: str = "BruteForce",
                                  tags_json: str = "[]", build_index: bool = True, dry_run: bool = True,
                                  allowed_roots: list[str] | None = None) -> str:
        target = _target(package_path, asset_name)
        try:
            entries = _json_list(entries_json, "entries_json")
            tags = _json_list(tags_json, "tags_json")
        except (ValueError, json.JSONDecodeError) as exc:
            return envelope(f"{_TOOL_PREFIX}.create_or_update_database", {"error": str(exc)}, ok=False, asset=target)
        # The editor bridge endpoint is named ``UpdatePoseSearchDatabase``.
        return _guarded_call(
            f"{_TOOL_PREFIX}.create_or_update_database", target, dry_run, allowed_roots,
            "UpdatePoseSearchDatabase", (package_path, asset_name, schema_path, entries,
                                            float(continuing_pose_cost_bias), float(base_cost_bias), float(looping_cost_bias),
                                            pose_search_mode, tags, bool(build_index)),
            request={"database": target, "schema": schema_path, "entries": entries, "animations": entries,
                     "continuing_pose_cost_bias": float(continuing_pose_cost_bias), "base_cost_bias": float(base_cost_bias),
                     "looping_cost_bias": float(looping_cost_bias), "pose_search_mode": pose_search_mode, "tags": tags,
                     "build_index": bool(build_index), "target_path": target, "dry_run": bool(dry_run),
                     "allowed_roots": allowed_roots or DEFAULT_ALLOWED_ROOTS},
            data={"database": target, "schema": schema_path, "entries_requested": len(entries),
                  "continuing_pose_cost_bias": float(continuing_pose_cost_bias), "pose_search_mode": pose_search_mode,
                  "tags": tags},
        )

    @toolset_registry.tool_call
    @staticmethod
    def dump_control_rig_graph(control_rig_path: str, graph_name: str = "RigVMModel") -> str:
        return _read_call(
            f"{_TOOL_PREFIX}.dump_control_rig_graph", control_rig_path,
            "dump_control_rig_graph",
            {"asset": control_rig_path, "graph": graph_name}, detail="full",
        )

    @toolset_registry.tool_call
    @staticmethod
    def build_or_edit_control_rig(control_rig_path: str, skeleton_path: str = "",
                                  construction_nodes_json: str = "[]", forward_solve_nodes_json: str = "[]",
                                  links_json: str = "[]", pin_defaults_json: str = "{}", proxy_bones_json: str = "[]",
                                  reference_rig: str = "", compile: bool = True, save: bool = True,
                                  dry_run: bool = True, allowed_roots: list[str] | None = None) -> str:
        try:
            construction_nodes = _json_list(construction_nodes_json, "construction_nodes_json")
            forward_nodes = _json_list(forward_solve_nodes_json, "forward_solve_nodes_json")
            links = _json_list(links_json, "links_json")
            pin_defaults = _json_object(pin_defaults_json, "pin_defaults_json")
            proxy_bones = _json_list(proxy_bones_json, "proxy_bones_json")
        except (ValueError, json.JSONDecodeError) as exc:
            return envelope(f"{_TOOL_PREFIX}.build_or_edit_control_rig", {"error": str(exc)}, ok=False, asset=control_rig_path)
        return _guarded_call(
            f"{_TOOL_PREFIX}.build_or_edit_control_rig", control_rig_path, dry_run, allowed_roots,
            "build_or_edit_control_rig", (control_rig_path, skeleton_path, construction_nodes, forward_nodes),
            request={"asset": control_rig_path, "skeleton": skeleton_path, "construction_nodes": construction_nodes,
                     "forward_solve_nodes": forward_nodes, "links": links, "pin_defaults": pin_defaults,
                     "proxy_bones": proxy_bones, "reference_rig": reference_rig, "compile": bool(compile),
                     "save": bool(save),
                     "target_path": control_rig_path, "dry_run": bool(dry_run),
                     "allowed_roots": allowed_roots or DEFAULT_ALLOWED_ROOTS},
            data={"control_rig": control_rig_path, "skeleton": skeleton_path,
                  "construction_nodes": len(construction_nodes), "forward_solve_nodes": len(forward_nodes),
                  "links": len(links), "proxy_bones": len(proxy_bones),
                  "required_units": ["RigUnit_Locomotor", "RigUnit_PBIK"]},
        )

    @toolset_registry.tool_call
    @staticmethod
    def set_anim_node_function_binding(asset_path: str, graph_name: str, node_id: str,
                                       binding_slot: str, function_name: str,
                                       dry_run: bool = True, allowed_roots: list[str] | None = None) -> str:
        return _guarded_call(
            f"{_TOOL_PREFIX}.set_anim_node_function_binding", asset_path, dry_run, allowed_roots,
            "set_anim_node_function_binding", (),
            request={"blueprint": asset_path, "graph": graph_name, "node_id": node_id,
                     "binding_slot": binding_slot, "function_name": function_name,
                     "target_path": asset_path, "dry_run": bool(dry_run),
                     "allowed_roots": allowed_roots or DEFAULT_ALLOWED_ROOTS},
        )

    @toolset_registry.tool_call
    @staticmethod
    def bind_property_access_path(asset_path: str, graph_name: str, node_id: str,
                                  property_name: str, property_path: str,
                                  is_function: bool = False, is_promotion: bool = False,
                                  dry_run: bool = True, allowed_roots: list[str] | None = None) -> str:
        return _guarded_call(
            f"{_TOOL_PREFIX}.bind_property_access_path", asset_path, dry_run, allowed_roots,
            "bind_property_access_path", (),
            request={"blueprint": asset_path, "graph": graph_name, "node_id": node_id,
                     "property_name": property_name, "property_path": property_path,
                     "is_function": bool(is_function), "is_promotion": bool(is_promotion),
                     "target_path": asset_path, "dry_run": bool(dry_run),
                     "allowed_roots": allowed_roots or DEFAULT_ALLOWED_ROOTS},
        )

    @toolset_registry.tool_call
    @staticmethod
    def add_input_key_event_node(asset_path: str, key: str, graph_name: str = "EventGraph",
                                 x: int = 0, y: int = 0, consume_input: bool = False,
                                 override_parent: bool = True,
                                 dry_run: bool = True, allowed_roots: list[str] | None = None) -> str:
        return _guarded_call(
            f"{_TOOL_PREFIX}.add_input_key_event_node", asset_path, dry_run, allowed_roots,
            "add_input_key_event_node", (),
            request={"blueprint": asset_path, "graph": graph_name, "key": key,
                     "x": int(x), "y": int(y), "consume_input": bool(consume_input),
                     "override_parent": bool(override_parent),
                     "target_path": asset_path, "dry_run": bool(dry_run),
                     "allowed_roots": allowed_roots or DEFAULT_ALLOWED_ROOTS},
        )

    @toolset_registry.tool_call
    @staticmethod
    def get_node_bound_graph_info(asset_path: str, graph_name: str, node_id: str) -> str:
        return _read_call(
            f"{_TOOL_PREFIX}.get_node_bound_graph_info", asset_path,
            "get_node_bound_graph_info",
            {"blueprint": asset_path, "graph": graph_name, "node_id": node_id}, detail="full",
        )

    @toolset_registry.tool_call
    @staticmethod
    def add_k2_call_function_node(asset_path: str, graph_name: str, class_path: str, function_name: str,
                                  x: int = 0, y: int = 0, pin_defaults_json: str = "{}",
                                  dry_run: bool = True, allowed_roots: list[str] | None = None) -> str:
        try:
            pin_defaults = _json_object(pin_defaults_json, "pin_defaults_json")
        except (ValueError, json.JSONDecodeError) as exc:
            return envelope(f"{_TOOL_PREFIX}.add_k2_call_function_node", {"error": str(exc)}, ok=False, asset=asset_path)
        return _guarded_call(
            f"{_TOOL_PREFIX}.add_k2_call_function_node", asset_path, dry_run, allowed_roots,
            "add_k2_call_function_node", (),
            request={"blueprint": asset_path, "graph": graph_name, "class_path": class_path,
                     "function_name": function_name, "x": int(x), "y": int(y),
                     "pin_defaults": pin_defaults,
                     "target_path": asset_path, "dry_run": bool(dry_run),
                     "allowed_roots": allowed_roots or DEFAULT_ALLOWED_ROOTS},
        )

    @toolset_registry.tool_call
    @staticmethod
    def add_k2_variable_node(asset_path: str, graph_name: str, variable: str, is_set: bool = False,
                             class_path: str = "", x: int = 0, y: int = 0, pin_defaults_json: str = "{}",
                             dry_run: bool = True, allowed_roots: list[str] | None = None) -> str:
        try:
            pin_defaults = _json_object(pin_defaults_json, "pin_defaults_json")
        except (ValueError, json.JSONDecodeError) as exc:
            return envelope(f"{_TOOL_PREFIX}.add_k2_variable_node", {"error": str(exc)}, ok=False, asset=asset_path)
        return _guarded_call(
            f"{_TOOL_PREFIX}.add_k2_variable_node", asset_path, dry_run, allowed_roots,
            "add_k2_variable_node", (),
            request={"blueprint": asset_path, "graph": graph_name, "variable": variable,
                     "class_path": class_path, "is_set": bool(is_set), "x": int(x), "y": int(y),
                     "pin_defaults": pin_defaults,
                     "target_path": asset_path, "dry_run": bool(dry_run),
                     "allowed_roots": allowed_roots or DEFAULT_ALLOWED_ROOTS},
        )

    @toolset_registry.tool_call
    @staticmethod
    def split_k2_pin(asset_path: str, graph_name: str, node_id: str, pin_name: str,
                     dry_run: bool = True, allowed_roots: list[str] | None = None) -> str:
        return _guarded_call(
            f"{_TOOL_PREFIX}.split_k2_pin", asset_path, dry_run, allowed_roots,
            "split_k2_pin", (),
            request={"blueprint": asset_path, "graph": graph_name, "node_id": node_id, "pin_name": pin_name,
                     "target_path": asset_path, "dry_run": bool(dry_run),
                     "allowed_roots": allowed_roots or DEFAULT_ALLOWED_ROOTS},
        )

    @toolset_registry.tool_call
    @staticmethod
    def add_k2_break_struct_node(asset_path: str, graph_name: str, struct_path: str,
                                 x: int = 0, y: int = 0,
                                 dry_run: bool = True, allowed_roots: list[str] | None = None) -> str:
        return _guarded_call(
            f"{_TOOL_PREFIX}.add_k2_break_struct_node", asset_path, dry_run, allowed_roots,
            "add_k2_break_struct_node", (),
            request={"blueprint": asset_path, "graph": graph_name, "struct_path": struct_path,
                     "x": int(x), "y": int(y),
                     "target_path": asset_path, "dry_run": bool(dry_run),
                     "allowed_roots": allowed_roots or DEFAULT_ALLOWED_ROOTS},
        )

    @toolset_registry.tool_call
    @staticmethod
    def configure_k2_function_signature(asset_path: str, graph_name: str,
                                        thread_safe: bool | None = None, pure: bool | None = None,
                                        const_function: bool | None = None, param_flags_json: str = "{}",
                                        dry_run: bool = True, allowed_roots: list[str] | None = None) -> str:
        try:
            param_flags = _json_object(param_flags_json, "param_flags_json")
        except (ValueError, json.JSONDecodeError) as exc:
            return envelope(f"{_TOOL_PREFIX}.configure_k2_function_signature", {"error": str(exc)}, ok=False, asset=asset_path)
        req: dict[str, Any] = {
            "blueprint": asset_path, "graph": graph_name, "param_flags": param_flags,
            "target_path": asset_path, "dry_run": bool(dry_run),
            "allowed_roots": allowed_roots or DEFAULT_ALLOWED_ROOTS,
        }
        if thread_safe is not None:
            req["thread_safe"] = bool(thread_safe)
        if pure is not None:
            req["pure"] = bool(pure)
        if const_function is not None:
            req["const_function"] = bool(const_function)
        return _guarded_call(
            f"{_TOOL_PREFIX}.configure_k2_function_signature", asset_path, dry_run, allowed_roots,
            "configure_k2_function_signature", (), request=req,
        )

    @toolset_registry.tool_call
    @staticmethod
    def set_anim_node_tag(asset_path: str, graph_name: str, node_id: str, tag: str,
                          dry_run: bool = True, allowed_roots: list[str] | None = None) -> str:
        return _guarded_call(
            f"{_TOOL_PREFIX}.set_anim_node_tag", asset_path, dry_run, allowed_roots,
            "set_anim_node_tag", (),
            request={"blueprint": asset_path, "graph": graph_name, "node_id": node_id, "tag": tag,
                     "target_path": asset_path, "dry_run": bool(dry_run),
                     "allowed_roots": allowed_roots or DEFAULT_ALLOWED_ROOTS},
        )


# The dedicated class names are part of the MCP contract.  The Blueprint/K2
# class carries the complete core surface for callers that prefer one toolset,
# while ControlRig gets a small independent registration so its two tools are
# discoverable under the explicit ``AnimLocoControlRigTools`` name as well.
@unreal.uclass()
class AnimLocoControlRigTools(unreal.ToolsetDefinition):
    """Dedicated Control Rig graph inspection and authoring toolset."""

    @toolset_registry.tool_call
    @staticmethod
    def dump_control_rig_graph(control_rig_path: str, graph_name: str = "RigVMModel") -> str:
        return AnimLocoBlueprintK2Tools.dump_control_rig_graph(control_rig_path, graph_name)

    @toolset_registry.tool_call
    @staticmethod
    def build_or_edit_control_rig(control_rig_path: str, skeleton_path: str = "",
                                  construction_nodes_json: str = "[]", forward_solve_nodes_json: str = "[]",
                                  links_json: str = "[]", pin_defaults_json: str = "{}", proxy_bones_json: str = "[]",
                                  reference_rig: str = "", compile: bool = True, save: bool = True,
                                  dry_run: bool = True, allowed_roots: list[str] | None = None) -> str:
        return AnimLocoBlueprintK2Tools.build_or_edit_control_rig(
            control_rig_path, skeleton_path, construction_nodes_json, forward_solve_nodes_json,
            links_json, pin_defaults_json, proxy_bones_json, reference_rig, compile, save,
            dry_run, allowed_roots,
        )


AnimLocoGaspCoreTools = AnimLocoBlueprintK2Tools


__all__ = ["AnimLocoBlueprintK2Tools", "AnimLocoControlRigTools", "AnimLocoGaspCoreTools"]
