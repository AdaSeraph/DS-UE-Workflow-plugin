"""T4-ALS: state-machine introspection and authoring for classic ALS AnimBPs.

The VibeUE ``AnimGraphService`` owns the editor operations.  This module keeps the
MCP surface small and returns the same JSON envelope as the other AnimLoco
ToolsetDefinitions.  All authoring entry points run through ``guarded_write`` so a
request cannot dirty packages outside its explicitly allowed content roots.
"""
from __future__ import annotations

import json
from typing import Any, Iterable

import toolset_registry
import unreal

from animloco.toolsets._helpers import envelope, guarded_write


_SERVICE = "AnimGraphService"


def _value(obj: Any, name: str, default: Any = None) -> Any:
    """Read a reflected field from a UE struct across Python API versions."""
    if obj is None:
        return default
    try:
        value = getattr(obj, name)
    except Exception:
        try:
            value = obj.get_editor_property(name)
        except Exception:
            return default
    try:
        return value() if callable(value) else value
    except Exception:
        return default


def _text(value: Any, default: str = "") -> str:
    if value is None:
        return default
    return str(value)


def _struct_dict(obj: Any, fields: Iterable[str]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for field in fields:
        value = _value(obj, field)
        if value is None:
            continue
        if isinstance(value, (str, int, float, bool)):
            out[field] = value
        elif isinstance(value, (list, tuple)):
            out[field] = [_text(item) for item in value]
        else:
            out[field] = _text(value)
    return out


def _service() -> Any:
    service = getattr(unreal, _SERVICE, None)
    if service is None:
        raise RuntimeError("AnimGraphService is unavailable. Enable the VibeUE plugin in the editor.")
    return service


def _load_spec(spec_json: str) -> dict[str, Any]:
    if not spec_json or not spec_json.strip():
        raise ValueError("spec_json must be a JSON object")
    spec = json.loads(spec_json)
    if not isinstance(spec, dict):
        raise ValueError("spec_json must decode to a JSON object")
    return spec


def _guard_result(guard: dict[str, Any]) -> dict[str, Any]:
    result = guard.get("result")
    return result if isinstance(result, dict) else {}


def _roots_for_target(target_path: str) -> list[str]:
    normalized = str(target_path or "").replace("\\", "/")
    prefix = "/Game/_AnimBuild/"
    if normalized.startswith(prefix):
        first = normalized[len(prefix):].split("/", 1)[0]
        if first.startswith("W03_"):
            return [prefix + first]
    return [prefix]


def _bridge_json_call(method_names: tuple[str, ...], *args: Any) -> dict[str, Any]:
    """Call the optional AnimLoco C++ bridge and normalize its JSON result.

    The editor plugin is built in two configurations.  The full configuration
    exposes ``AnimLocoALSStateMachineLibrary`` while a minimal host may expose
    the same functions on ``AnimLocoAdapterLibrary``.  Keeping discovery here
    lets the Python toolset use either build without changing its JSON contract.
    """
    bridges = [
        getattr(unreal, "ALSBridgeStateMachineToolset", None),
        getattr(unreal, "AnimLocoALSStateMachineLibrary", None),
        getattr(unreal, "AnimLocoStateMachineLibrary", None),
        getattr(unreal, "AnimLocoGraphLibrary", None),
        getattr(unreal, "AnimLocoAdapterLibrary", None),
    ]
    for bridge in bridges:
        if bridge is None:
            continue
        for method_name in method_names:
            method = getattr(bridge, method_name, None)
            if method is None:
                continue
            try:
                raw = method(*args)
            except TypeError as positional_error:
                # Some bridge builds expose a single JSON payload entry point.
                # Preserve the original exception if that compatibility shape
                # is not implemented by the loaded bridge.
                try:
                    raw = method(json.dumps({"args": list(args)}))
                except TypeError:
                    raise positional_error
            if isinstance(raw, str):
                parsed = json.loads(raw)
                return parsed if isinstance(parsed, dict) else {"result": parsed}
            if isinstance(raw, dict):
                return raw
            return {"result": raw}
    raise RuntimeError(f"AnimLoco C++ bridge method unavailable: {method_names[0]}")


def _bridge_failure(tool: str, asset: str, exc: Exception) -> str:
    return envelope(tool, {"error": str(exc)}, ok=False, asset=asset, errors=[str(exc)])


@unreal.uclass()
class AnimLocoALSStateMachineTools(unreal.ToolsetDefinition):
    """Classic ALS state-machine inspection and guarded authoring (L3/L4)."""

    @toolset_registry.tool_call
    @staticmethod
    def list_state_machines(abp_path: str) -> str:
        """List state machines and their containing graph names."""
        try:
            machines = _service().list_state_machines(abp_path)
            rows = [_struct_dict(m, ("machine_name", "node_id", "state_count", "parent_graph_name")) for m in machines]
            return envelope(
                "AnimLocoALSStateMachineTools.list_state_machines",
                {"state_machine_count": len(rows), "state_machines": rows},
                asset=abp_path,
            )
        except Exception as exc:
            return envelope("AnimLocoALSStateMachineTools.list_state_machines", {"error": str(exc)}, ok=False, asset=abp_path)

    @toolset_registry.tool_call
    @staticmethod
    def inspect_state_machine(abp_path: str, state_machine_name: str = "") -> str:
        """Return states, transitions, entry metadata, and rule summaries for one or all machines."""
        try:
            if state_machine_name:
                # Prefer the bridge's bounded probe when the full ALS editor
                # module is present.  The service path below remains compatible
                # with VibeUE-only hosts and supports the wildcard form.
                try:
                    probe = _bridge_json_call(("probe_state_machine_to_json", "probe_state_machine", "ProbeStateMachine"), abp_path, state_machine_name)
                    return envelope(
                        "AnimLocoALSStateMachineTools.inspect_state_machine",
                        probe,
                        ok=bool(probe.get("ok", True)),
                        asset=abp_path,
                        detail="full",
                    )
                except Exception:
                    pass
            service = _service()
            machine_rows = service.list_state_machines(abp_path)
            if state_machine_name:
                machine_rows = [m for m in machine_rows if _text(_value(m, "machine_name")).lower() == state_machine_name.lower()]
                if not machine_rows:
                    return envelope(
                        "AnimLocoALSStateMachineTools.inspect_state_machine",
                        {"error": f"State machine not found: {state_machine_name}"},
                        ok=False,
                        asset=abp_path,
                    )
            machines: list[dict[str, Any]] = []
            for machine in machine_rows:
                name = _text(_value(machine, "machine_name"))
                states = service.list_states_in_machine(abp_path, name)
                transitions = service.get_state_transitions(abp_path, name)
                machines.append({
                    **_struct_dict(machine, ("machine_name", "node_id", "state_count", "parent_graph_name")),
                    "states": [_struct_dict(s, ("state_name", "node_id", "state_type", "is_end_state", "pos_x", "pos_y")) for s in states],
                    "transitions": [
                        _struct_dict(t, (
                            "transition_name", "node_id", "source_state", "dest_state", "priority",
                            "blend_duration", "is_automatic", "rule_type", "rule_variable", "rule_summary", "has_rule",
                        ))
                        for t in transitions
                    ],
                })
            return envelope(
                "AnimLocoALSStateMachineTools.inspect_state_machine",
                {"state_machine_count": len(machines), "state_machines": machines},
                asset=abp_path,
            )
        except Exception as exc:
            return envelope("AnimLocoALSStateMachineTools.inspect_state_machine", {"error": str(exc)}, ok=False, asset=abp_path)

    @toolset_registry.tool_call
    @staticmethod
    def describe_anim_blueprint(abp_path: str) -> str:
        """Return the bridge's bounded AnimBlueprint description as JSON."""
        tool = "AnimLocoALSStateMachineTools.describe_anim_blueprint"
        try:
            data = _bridge_json_call(("describe_anim_blueprint_to_json", "describe_anim_blueprint", "DescribeAnimBlueprint"), abp_path)
            return envelope(tool, data, ok=bool(data.get("ok", True)), asset=abp_path, detail="full")
        except Exception as exc:
            return _bridge_failure(tool, abp_path, exc)

    @toolset_registry.tool_call
    @staticmethod
    def probe_state_machine(abp_path: str, state_machine_name: str = "") -> str:
        """Return a bridge probe of state-machine wiring and transition metadata."""
        tool = "AnimLocoALSStateMachineTools.probe_state_machine"
        try:
            data = _bridge_json_call(("probe_state_machine_to_json", "probe_state_machine", "ProbeStateMachine"), abp_path, state_machine_name)
            return envelope(tool, data, ok=bool(data.get("ok", True)), asset=abp_path, detail="full")
        except Exception as exc:
            return _bridge_failure(tool, abp_path, exc)

    @toolset_registry.tool_call
    @staticmethod
    def sample_sequence_curves(anim_path: str, curve_names_json: str = "[]") -> str:
        """Sample authored ALS sequence curves through the C++ bridge."""
        tool = "AnimLocoALSStateMachineTools.sample_sequence_curves"
        try:
            curves = json.loads(curve_names_json) if curve_names_json else []
            if not isinstance(curves, list):
                raise ValueError("curve_names_json must decode to a JSON list")
            curve_args = (anim_path,) if not curves else (anim_path, json.dumps(curves))
            data = _bridge_json_call(("sample_sequence_curves_to_json", "sample_sequence_curves", "SampleSequenceCurves"), *curve_args)
            return envelope(tool, data, ok=bool(data.get("ok", True)), asset=anim_path, detail="full")
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            return _bridge_failure(tool, anim_path, exc)
        except Exception as exc:
            return _bridge_failure(tool, anim_path, exc)

    @toolset_registry.tool_call
    @staticmethod
    def get_transitions(abp_path: str, state_machine_name: str, state_name: str = "") -> str:
        """Return transition metadata, optionally filtered by source state."""
        try:
            transitions = _service().get_state_transitions(abp_path, state_machine_name, state_name)
            rows = [_struct_dict(t, (
                "transition_name", "node_id", "source_state", "dest_state", "priority", "blend_duration",
                "is_automatic", "rule_type", "rule_variable", "rule_summary", "has_rule",
            )) for t in transitions]
            return envelope(
                "AnimLocoALSStateMachineTools.get_transitions",
                {"transition_count": len(rows), "transitions": rows},
                asset=abp_path,
            )
        except Exception as exc:
            return envelope("AnimLocoALSStateMachineTools.get_transitions", {"error": str(exc)}, ok=False, asset=abp_path)

    @toolset_registry.tool_call
    @staticmethod
    def validate_state_machine(abp_path: str, state_machine_name: str) -> str:
        """Validate entry state, animation wiring, reachability, and inert transition rules."""
        try:
            result = _service().validate_state_machine(abp_path, state_machine_name)
            data = _struct_dict(result, ("is_valid", "state_count", "transition_count", "errors", "warnings"))
            for key in ("errors", "warnings"):
                value = _value(result, key)
                if value is not None:
                    data[key] = [_text(item) for item in value]
            return envelope(
                "AnimLocoALSStateMachineTools.validate_state_machine",
                data,
                ok=bool(data.get("is_valid", False)),
                asset=abp_path,
                warnings=data.get("warnings") or None,
            )
        except Exception as exc:
            return envelope("AnimLocoALSStateMachineTools.validate_state_machine", {"error": str(exc)}, ok=False, asset=abp_path)

    @toolset_registry.tool_call
    @staticmethod
    def build_state_machine(
        abp_path: str,
        state_machine_name: str,
        spec_json: str,
        pos_x: float = 0.0,
        pos_y: float = 0.0,
        dry_run: bool = True,
        allowed_roots: list[str] | None = None,
    ) -> str:
        """Build or extend an ALS machine from a declarative JSON spec in a guarded transaction."""
        try:
            spec = _load_spec(spec_json)
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            return envelope("AnimLocoALSStateMachineTools.build_state_machine", {"error": str(exc)}, ok=False, asset=abp_path)

        with guarded_write(
            "AnimLocoALSStateMachineTools.build_state_machine",
            allowed_roots,
            dry_run,
            abp_path,
        ) as guard:
            try:
                raw = _service().build_state_machine(abp_path, state_machine_name, json.dumps(spec), float(pos_x), float(pos_y))
                report = json.loads(raw) if isinstance(raw, str) else raw
                if not isinstance(report, dict):
                    report = {"result": report}
                success = bool(report.get("success", report.get("ok", False)))
            except Exception as exc:
                guard["force_rollback"] = True
                return envelope("AnimLocoALSStateMachineTools.build_state_machine", {"error": str(exc)}, ok=False, asset=abp_path)

        return envelope(
            "AnimLocoALSStateMachineTools.build_state_machine",
            report,
            ok=success and bool(_guard_result(guard).get("ok", False)),
            asset=abp_path,
            guard=_guard_result(guard),
        )

    @toolset_registry.tool_call
    @staticmethod
    def set_state_animation(
        abp_path: str,
        state_machine_name: str,
        state_name: str,
        animation_path: str,
        loop: bool = True,
        play_rate: float = 1.0,
        dry_run: bool = True,
        allowed_roots: list[str] | None = None,
    ) -> str:
        """Assign an animation sequence to an ALS state in a guarded transaction."""
        with guarded_write(
            "AnimLocoALSStateMachineTools.set_state_animation",
            allowed_roots,
            dry_run,
            abp_path,
        ) as guard:
            try:
                node_id = _service().set_state_animation(
                    abp_path, state_machine_name, state_name, animation_path, bool(loop), float(play_rate)
                )
                success = bool(node_id)
            except Exception as exc:
                guard["force_rollback"] = True
                return envelope("AnimLocoALSStateMachineTools.set_state_animation", {"error": str(exc)}, ok=False, asset=abp_path)
        return envelope(
            "AnimLocoALSStateMachineTools.set_state_animation",
            {"state": state_name, "animation": animation_path, "node_id": _text(node_id)},
            ok=success and bool(_guard_result(guard).get("ok", False)),
            asset=abp_path,
            guard=_guard_result(guard),
        )

    @toolset_registry.tool_call
    @staticmethod
    def set_transition_rule(
        abp_path: str,
        state_machine_name: str,
        source_state: str,
        dest_state: str,
        rule_json: str,
        dry_run: bool = True,
        allowed_roots: list[str] | None = None,
    ) -> str:
        """Set a bool, comparison, automatic, or always transition rule in one guarded call."""
        try:
            rule = json.loads(rule_json) if rule_json else {}
            if not isinstance(rule, dict):
                raise ValueError("rule_json must decode to a JSON object")
            rule_type = str(rule.get("type", "")).lower()
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            return envelope("AnimLocoALSStateMachineTools.set_transition_rule", {"error": str(exc)}, ok=False, asset=abp_path)

        with guarded_write(
            "AnimLocoALSStateMachineTools.set_transition_rule",
            allowed_roots,
            dry_run,
            abp_path,
        ) as guard:
            try:
                service = _service()
                if rule_type == "bool":
                    applied = service.set_transition_rule_from_bool(
                        abp_path, state_machine_name, source_state, dest_state,
                        str(rule["variable"]), bool(rule.get("invert", False)),
                    )
                elif rule_type in ("comparison", "compare"):
                    applied = service.set_transition_rule_comparison(
                        abp_path, state_machine_name, source_state, dest_state,
                        str(rule["variable"]), str(rule.get("op", "greater")), float(rule.get("value", 0.0)),
                    )
                elif rule_type == "automatic":
                    applied = service.set_transition_rule_automatic(
                        abp_path, state_machine_name, source_state, dest_state, float(rule.get("trigger_time", -1.0))
                    )
                elif rule_type == "always":
                    # The service has no dedicated always rule.  A bool rule with an
                    # inverted constant is not equivalent, so leave this explicit.
                    raise ValueError("AnimGraphService does not expose an always rule")
                else:
                    raise ValueError("rule.type must be bool, comparison, or automatic")
                success = bool(applied)
            except Exception as exc:
                guard["force_rollback"] = True
                return envelope("AnimLocoALSStateMachineTools.set_transition_rule", {"error": str(exc)}, ok=False, asset=abp_path)
        return envelope(
            "AnimLocoALSStateMachineTools.set_transition_rule",
            {"from": source_state, "to": dest_state, "rule": rule, "applied": success},
            ok=success and bool(_guard_result(guard).get("ok", False)),
            asset=abp_path,
            guard=_guard_result(guard),
        )

    @toolset_registry.tool_call
    @staticmethod
    def create_state_machine(
        abp_path: str,
        state_machine_name: str,
        pos_x: float = 0.0,
        pos_y: float = 0.0,
        dry_run: bool = True,
        graph_name: str = "AnimGraph",
    ) -> str:
        """Create the top-level state-machine node through the C++ bridge."""
        tool = "AnimLocoALSStateMachineTools.create_state_machine"
        with guarded_write(tool, _roots_for_target(abp_path), dry_run, abp_path) as guard:
            try:
                data = _bridge_json_call(
                    ("create_state_machine_to_json", "create_state_machine"),
                    abp_path, state_machine_name, int(pos_x), int(pos_y), graph_name,
                )
            except Exception as exc:
                guard["force_rollback"] = True
                return _bridge_failure(tool, abp_path, exc)
        return envelope(tool, data, ok=bool(data.get("ok", data.get("success", False))) and bool(_guard_result(guard).get("ok", False)), asset=abp_path, guard=_guard_result(guard))

    @toolset_registry.tool_call
    @staticmethod
    def add_state_or_conduit_or_alias(
        abp_path: str,
        state_machine_name: str,
        node_type: str = "",
        node_name: str = "",
        spec_json: str = "{}",
        dry_run: bool = True,
    ) -> str:
        """Add an ALS state, conduit, or state alias from one JSON descriptor."""
        tool = "AnimLocoALSStateMachineTools.add_state_or_conduit_or_alias"
        try:
            spec = _load_spec(spec_json)
            kind = str(node_type).strip().lower()
            node_name = str(node_name)
            if kind not in ("state", "conduit", "alias", "state_alias"):
                raise ValueError("node_type must be state, conduit, or alias")
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            return _bridge_failure(tool, abp_path, exc)
        with guarded_write(tool, _roots_for_target(abp_path), dry_run, abp_path) as guard:
            try:
                data = _bridge_json_call(
                    ("add_state_or_conduit_or_alias_to_json", "add_state_or_conduit_or_alias"),
                    abp_path, state_machine_name, kind, node_name, json.dumps(spec),
                )
            except Exception as exc:
                guard["force_rollback"] = True
                return _bridge_failure(tool, abp_path, exc)
        return envelope(tool, data, ok=bool(data.get("ok", data.get("success", False))) and bool(_guard_result(guard).get("ok", False)), asset=abp_path, guard=_guard_result(guard))

    @toolset_registry.tool_call
    @staticmethod
    def add_state_transition_and_rule(
        abp_path: str,
        state_machine_name: str,
        source_state: str,
        dest_state: str,
        transition_json: str = "{}",
        dry_run: bool = True,
    ) -> str:
        """Add an ALS transition and atomically author its rule and blend settings."""
        tool = "AnimLocoALSStateMachineTools.add_state_transition_and_rule"
        try:
            transition = _load_spec(transition_json)
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            return _bridge_failure(tool, abp_path, exc)
        with guarded_write(tool, _roots_for_target(abp_path), dry_run, abp_path) as guard:
            try:
                data = _bridge_json_call(
                    ("add_state_transition_and_rule_to_json", "add_state_transition_and_rule"),
                    abp_path, state_machine_name, source_state, dest_state, json.dumps(transition),
                )
            except Exception as exc:
                guard["force_rollback"] = True
                return _bridge_failure(tool, abp_path, exc)
        return envelope(tool, data, ok=bool(data.get("ok", data.get("success", False))) and bool(_guard_result(guard).get("ok", False)), asset=abp_path, guard=_guard_result(guard))

    @toolset_registry.tool_call
    @staticmethod
    def populate_state_pose_graph(
        abp_path: str,
        state_machine_name: str,
        state_name: str,
        pose_graph_json: str,
        dry_run: bool = True,
    ) -> str:
        """Populate an ALS state's pose graph through the C++ graph-authoring bridge."""
        tool = "AnimLocoALSStateMachineTools.populate_state_pose_graph"
        try:
            pose_graph = _load_spec(pose_graph_json)
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            return _bridge_failure(tool, abp_path, exc)
        with guarded_write(tool, _roots_for_target(abp_path), dry_run, abp_path) as guard:
            try:
                data = _bridge_json_call(
                    ("populate_state_pose_graph_to_json", "populate_state_pose_graph"),
                    abp_path, state_machine_name, state_name, json.dumps(pose_graph),
                )
            except Exception as exc:
                guard["force_rollback"] = True
                return _bridge_failure(tool, abp_path, exc)
        return envelope(tool, data, ok=bool(data.get("ok", data.get("success", False))) and bool(_guard_result(guard).get("ok", False)), asset=abp_path, guard=_guard_result(guard))

    @toolset_registry.tool_call
    @staticmethod
    def configure_layered_bone_blend(
        abp_path: str,
        graph_name: str,
        node_id: str,
        config_json: str,
        dry_run: bool = True,
    ) -> str:
        """Configure ALS LayeredBoneBlend branch filters and blend depths."""
        tool = "AnimLocoALSStateMachineTools.configure_layered_bone_blend"
        try:
            config = _load_spec(config_json)
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            return _bridge_failure(tool, abp_path, exc)
        with guarded_write(tool, _roots_for_target(abp_path), dry_run, abp_path) as guard:
            try:
                data = _bridge_json_call(
                    ("configure_layered_bone_blend_to_json", "configure_layered_bone_blend"),
                    abp_path, graph_name, node_id, json.dumps(config),
                )
            except Exception as exc:
                guard["force_rollback"] = True
                return _bridge_failure(tool, abp_path, exc)
        return envelope(tool, data, ok=bool(data.get("ok", data.get("success", False))) and bool(_guard_result(guard).get("ok", False)), asset=abp_path, guard=_guard_result(guard))

    @toolset_registry.tool_call
    @staticmethod
    def configure_skeletal_control_and_curve_nodes(
        abp_path: str,
        graph_name: str,
        config_json: str,
        dry_run: bool = True,
    ) -> str:
        """Configure ALS skeletal-control and curve-driven nodes from JSON."""
        tool = "AnimLocoALSStateMachineTools.configure_skeletal_control_and_curve_nodes"
        try:
            config = _load_spec(config_json)
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            return _bridge_failure(tool, abp_path, exc)
        with guarded_write(tool, _roots_for_target(abp_path), dry_run, abp_path) as guard:
            try:
                data = _bridge_json_call(
                    ("configure_skeletal_control_and_curve_nodes_to_json", "configure_skeletal_control_and_curve_nodes"),
                    abp_path, graph_name, json.dumps(config),
                )
            except Exception as exc:
                guard["force_rollback"] = True
                return _bridge_failure(tool, abp_path, exc)
        return envelope(tool, data, ok=bool(data.get("ok", data.get("success", False))) and bool(_guard_result(guard).get("ok", False)), asset=abp_path, guard=_guard_result(guard))

    @toolset_registry.tool_call
    @staticmethod
    def duplicate_and_author_anim_sequence(
        source_sequence_path: str,
        package_path: str,
        asset_name: str,
        recipe_json: str = "{}",
        dry_run: bool = True,
    ) -> str:
        """Duplicate an authored ALS sequence and apply curves, notifies, and root settings."""
        tool = "AnimLocoALSStateMachineTools.duplicate_and_author_anim_sequence"
        target = f"{package_path.rstrip('/')}/{asset_name}"
        try:
            recipe = _load_spec(recipe_json)
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            return _bridge_failure(tool, target, exc)
        with guarded_write(tool, _roots_for_target(target), dry_run, target) as guard:
            try:
                data = _bridge_json_call(
                    ("duplicate_and_author_anim_sequence_to_json", "duplicate_and_author_anim_sequence"),
                    source_sequence_path, target, json.dumps(recipe),
                )
            except Exception as exc:
                guard["force_rollback"] = True
                return _bridge_failure(tool, target, exc)
        return envelope(tool, data, ok=bool(data.get("ok", data.get("success", False))) and bool(_guard_result(guard).get("ok", False)), asset=target, guard=_guard_result(guard))

    @toolset_registry.tool_call
    @staticmethod
    def create_or_update_curve_and_datatable(
        package_path: str,
        asset_name: str,
        curves_json: str,
        datatable_json: str = "{}",
        dry_run: bool = True,
    ) -> str:
        """Create/update ALS curves and optional footstep data-table rows."""
        tool = "AnimLocoALSStateMachineTools.create_or_update_curve_and_datatable"
        target = f"{package_path.rstrip('/')}/{asset_name}"
        try:
            curves = json.loads(curves_json) if curves_json else {}
            table = _load_spec(datatable_json)
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            return _bridge_failure(tool, target, exc)
        with guarded_write(tool, _roots_for_target(target), dry_run, target) as guard:
            try:
                data = _bridge_json_call(
                    ("create_or_update_curve_and_datatable_to_json", "create_or_update_curve_and_datatable"),
                    package_path, asset_name, json.dumps(curves), json.dumps(table),
                )
            except Exception as exc:
                guard["force_rollback"] = True
                return _bridge_failure(tool, target, exc)
        return envelope(tool, data, ok=bool(data.get("ok", data.get("success", False))) and bool(_guard_result(guard).get("ok", False)), asset=target, guard=_guard_result(guard))

    @toolset_registry.tool_call
    @staticmethod
    def bake_kinematic_curves_and_sync_markers(
        source_sequence_path: str,
        target_package_path: str,
        target_asset_name: str,
        stance: str = "stand",
        gait: str = "",
        is_overlay: bool = False,
        is_turn_in_place: bool = False,
        enable_transition: float = 0.0,
        enable_foot_ik: bool = True,
        hand_ik_l: float = 0.0,
        hand_ik_r: float = 0.0,
        layering_overrides_json: str = "{}",
        extra_curves_json: str = "{}",
        dry_run: bool = True,
    ) -> str:
        """T6: Invert contact velocity minima, torso speed, and root yaw rate to bake ALS curves & sync markers onto a copy under /Game/_AnimBuild/."""
        from animloco.core import curve_baker, profile_rig
        from animloco.toolsets.skeleton_assets_toolset import _sample_anim_dict, extract_single_skeleton

        tool = "AnimLocoALSStateMachineTools.bake_kinematic_curves_and_sync_markers"
        target = f"{target_package_path.rstrip('/')}/{target_asset_name}"
        if not target.startswith("/Game/_AnimBuild/"):
            return _bridge_failure(tool, target, ValueError(f"target must be under /Game/_AnimBuild/, got {target}"))

        src = unreal.load_asset(source_sequence_path)
        if not isinstance(src, unreal.AnimSequence):
            return _bridge_failure(tool, source_sequence_path, ValueError(f"Not an AnimSequence: {source_sequence_path}"))
        skel = src.get_editor_property("skeleton")
        if not skel:
            return _bridge_failure(tool, source_sequence_path, ValueError("Source AnimSequence has no USkeleton"))
        prof = profile_rig.profile_skeleton(extract_single_skeleton(skel.get_path_name()))
        kb = profile_rig.key_bones(prof)
        sampled = _sample_anim_dict(src, key_bones=kb, rate=30, max_samples=360)
        try:
            layering_overrides = json.loads(layering_overrides_json) if layering_overrides_json else {}
            extra_curves = json.loads(extra_curves_json) if extra_curves_json else {}
        except Exception as exc:
            return _bridge_failure(tool, target, exc)
        baked = curve_baker.bake_curves_from_tracks(
            sampled,
            prof,
            stance=stance,
            gait=gait or None,
            is_overlay=is_overlay,
            is_turn_in_place=is_turn_in_place,
            enable_transition=enable_transition,
            enable_foot_ik=enable_foot_ik,
            hand_ik_l=hand_ik_l,
            hand_ik_r=hand_ik_r,
            layering_overrides=layering_overrides,
            extra_curves=extra_curves,
        )

        written_curves = 0
        written_markers = 0
        with guarded_write(tool, _roots_for_target(target), dry_run, target) as guard:
            try:
                ea = unreal.EditorAssetLibrary
                if ea.does_asset_exist(target):
                    ea.delete_asset(target)
                copy = ea.duplicate_asset(src.get_path_name(), target)
                if not copy:
                    guard["force_rollback"] = True
                    return _bridge_failure(tool, target, RuntimeError(f"Failed to duplicate {source_sequence_path} -> {target}"))
                flt = unreal.RawCurveTrackTypes.RCT_FLOAT
                times = [float(t) for t in baked["times"]]
                for cname, vals in baked["curves"].items():
                    try:
                        if unreal.AnimationLibrary.does_curve_exist(copy, cname, flt):
                            unreal.AnimationLibrary.remove_curve(copy, cname, False)
                        unreal.AnimationLibrary.add_curve(copy, cname, flt, False)
                        unreal.AnimationLibrary.add_float_curve_keys(copy, cname, times, [float(v) for v in vals])
                        written_curves += 1
                    except Exception:
                        continue
                if baked["sync_markers"] and not unreal.AnimationLibrary.get_animation_sync_markers(copy):
                    if not unreal.AnimationLibrary.is_valid_anim_notify_track_name(copy, "Sync"):
                        unreal.AnimationLibrary.add_animation_notify_track(copy, "Sync", unreal.LinearColor(1.0, 1.0, 1.0, 1.0))
                    for mk in baked["sync_markers"]:
                        try:
                            unreal.AnimationLibrary.add_animation_sync_marker(copy, mk["name"], float(mk["time"]), "Sync")
                            written_markers += 1
                        except Exception:
                            continue
                if not dry_run:
                    ea.save_asset(target, only_if_is_dirty=False)
            except Exception as exc:
                guard["force_rollback"] = True
                return _bridge_failure(tool, target, exc)
        return envelope(
            tool,
            {
                "source": source_sequence_path,
                "target": target,
                "morphology": baked["morphology"],
                "inferred_speed_cm_s": baked.get("inferred_speed_cm_s"),
                "inferred_weight_gait": baked.get("inferred_weight_gait"),
                "total_yaw_deg": baked.get("total_yaw_deg"),
                "auto_turn_in_place": baked.get("auto_turn_in_place"),
                "curves_computed": baked["curve_count"],
                "curves_written": written_curves,
                "markers_computed": baked["marker_count"],
                "markers_written": written_markers,
                "curve_names": sorted(baked["curves"].keys()),
            },
            ok=bool(_guard_result(guard).get("ok", False)),
            asset=target,
            guard=_guard_result(guard),
        )

    @toolset_registry.tool_call
    @staticmethod
    def bake_kinematic_curves_to_copy(
        source_sequence_path: str,
        target_package_path: str,
        target_asset_name: str,
        stance: str = "stand",
        gait: str = "walk",
        is_overlay: bool = False,
        enable_transition: float = 0.0,
        dry_run: bool = True,
    ) -> str:
        """T6: Duplicate an AnimSequence under /Game/_AnimBuild/ and bake ALS kinematic curves & sync markers from bone motion."""
        return AnimLocoALSStateMachineTools.bake_kinematic_curves_and_sync_markers(
            source_sequence_path=source_sequence_path,
            target_package_path=target_package_path,
            target_asset_name=target_asset_name,
            stance=stance,
            gait=gait,
            is_overlay=is_overlay,
            enable_transition=enable_transition,
            dry_run=dry_run,
        )

    @toolset_registry.tool_call
    @staticmethod
    def inject_als_state_extension(
        abp_path: str,
        state_machine_name: str,
        extension_spec_json: str,
        dry_run: bool = True,
    ) -> str:
        """T6: Incrementally inject a native ALS state (e.g. Slide) plus its entry/exit transitions and pose graph."""
        tool = "AnimLocoALSStateMachineTools.inject_als_state_extension"
        try:
            spec = _load_spec(extension_spec_json)
            state_name = str(spec.get("state_name") or spec.get("name") or "").strip()
            if not state_name:
                raise ValueError("extension spec requires 'state_name' or 'name'")
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            return _bridge_failure(tool, abp_path, exc)
        if not str(abp_path).startswith("/Game/_AnimBuild/"):
            return _bridge_failure(tool, abp_path, ValueError("abp_path must be under /Game/_AnimBuild/"))

        with guarded_write(tool, _roots_for_target(abp_path), dry_run, abp_path) as guard:
            try:
                try:
                    ag_svc = _service()
                    nid = str(ag_svc.add_state(abp_path, state_machine_name, state_name, 520.0, 220.0))
                    node_res = {"ok": bool(nid), "node": state_name, "node_id": nid, "via": "AnimGraphService.add_state"}
                except Exception:
                    node_res = _bridge_json_call(
                        ("add_state_or_conduit_or_alias_to_json", "add_state_or_conduit_or_alias"),
                        abp_path, state_machine_name, "state", state_name, json.dumps(spec.get("state_spec") or {}),
                    )
                pose_res = None
                if spec.get("pose_graph"):
                    pose_res = _bridge_json_call(
                        ("populate_state_pose_graph_to_json", "populate_state_pose_graph"),
                        abp_path, state_machine_name, state_name, json.dumps(spec["pose_graph"]),
                    )
                transitions_res = []
                for tr in spec.get("transitions") or []:
                    src = str(tr.get("from") or tr.get("source_state") or "")
                    dst = str(tr.get("to") or tr.get("dest_state") or "")
                    if not src or not dst:
                        continue
                    transitions_res.append(_bridge_json_call(
                        ("add_state_transition_and_rule_to_json", "add_state_transition_and_rule"),
                        abp_path, state_machine_name, src, dst, json.dumps(tr),
                    ))
            except Exception as exc:
                guard["force_rollback"] = True
                return _bridge_failure(tool, abp_path, exc)
        return envelope(
            tool,
            {
                "state_name": state_name,
                "state_machine": state_machine_name,
                "state_result": node_res,
                "pose_result": pose_res,
                "transitions": transitions_res,
            },
            ok=bool(_guard_result(guard).get("ok", False)),
            asset=abp_path,
            guard=_guard_result(guard),
        )


# Short alias keeps callers that refer to the generic T4 name source-compatible.
AnimLocoStateMachineTools = AnimLocoALSStateMachineTools

__all__ = ["AnimLocoALSStateMachineTools", "AnimLocoStateMachineTools"]
