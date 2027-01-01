"""T2/T5: Mover 2.0 and Gameplay Ability authoring helpers.

The editor-side implementation lives in ``UAnimLocoMoverGasLibrary``.  This
module keeps the MCP surface JSON based and applies the same guarded-write
policy as the other AnimLoco toolsets.  The bridge is deliberately discovered
at call time so the Python package can still be imported in hosts that have an
older AnimLoco binary loaded.
"""

import json
from typing import Any

import toolset_registry
import unreal

from animloco.toolsets._helpers import envelope, guarded_write


_DEFAULT_ROOTS = ["/Game/_AnimBuild/"]


def _roots(allowed_roots: list[str] | None) -> list[str]:
    """Return normalized package roots for the write guard."""
    values = allowed_roots or _DEFAULT_ROOTS
    normalized: list[str] = []
    for root in values:
        value = str(root or "").strip()
        if not value:
            continue
        if not value.startswith("/"):
            value = "/" + value
        if not value.endswith("/"):
            value += "/"
        normalized.append(value)
    return normalized or list(_DEFAULT_ROOTS)


def _is_allowed(path: str, roots: list[str]) -> bool:
    """Check an Unreal package/object path before entering the write guard."""
    value = str(path or "").strip()
    if not value.startswith("/"):
        return False
    return any(value == root[:-1] or value.startswith(root) for root in roots)


def _json_value(value: Any, default: Any) -> Any:
    """Decode a JSON argument while accepting already-decoded MCP values."""
    if value is None or value == "":
        return default
    if isinstance(value, (dict, list, tuple, int, float, bool)):
        return value
    try:
        return json.loads(str(value))
    except (TypeError, ValueError, json.JSONDecodeError):
        raise ValueError("Expected valid JSON") from None


def _gameplay_tag_text(value: Any) -> Any:
    """Convert a JSON tag list to UE's FGameplayTagContainer import text."""
    if not isinstance(value, list):
        return value
    tags = []
    for item in value:
        tag = str(item or "").strip()
        if tag:
            tags.append(f'(TagName="{tag}")')
    return "(GameplayTags=(" + ",".join(tags) + "))"


def _movement_mode_map(value: Any) -> Any:
    """Normalize list-form movement modes to the bridge's name-keyed map."""
    if not isinstance(value, list):
        return value
    normalized: dict[str, Any] = {}
    for item in value:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        if not name:
            continue
        normalized[name] = {key: entry for key, entry in item.items() if key != "name"}
    return normalized


def _bridge_call(function_name: str, *args: Any) -> tuple[dict[str, Any], str | None]:
    """Call a reflected C++ bridge method and normalize its JSON result."""
    bridge = getattr(unreal, "AnimLocoMoverGasLibrary", None)
    function = getattr(bridge, function_name, None) if bridge else None
    if function is None:
        return {}, f"AnimLocoMoverGasLibrary.{function_name} is unavailable"
    try:
        raw = function(*args)
    except Exception as exc:
        return {}, f"{function_name} failed: {exc}"
    if isinstance(raw, dict):
        return raw, None
    try:
        parsed = json.loads(str(raw))
    except (TypeError, ValueError, json.JSONDecodeError):
        return {"raw": str(raw)}, None
    if isinstance(parsed, dict):
        return parsed, None
    return {"result": parsed}, None


def _invalid_path(tool: str, path: str, roots: list[str]) -> str:
    return envelope(
        tool,
        {"error": f"Write target must be under an allowed root: {path}", "allowed_roots": roots},
        ok=False,
        asset=path,
    )


@unreal.uclass()
class AnimLocoMoverGasTools(unreal.ToolsetDefinition):
    """MCP tools for reflection-only Mover 2.0 and GAS Blueprint authoring."""

    @toolset_registry.tool_call
    @staticmethod
    def configure_mover_component(
        character_bp_path: str,
        movement_modes_json: str = "[]",
        shared_settings_json: str = "[]",
        starting_movement_mode: str = "Walking",
        dry_run: bool = True,
        allowed_roots: list[str] | None = None,
    ) -> str:
        """Configure a Pawn/Character Mover component through reflected properties.

        ``movement_modes_json`` is a list or map of mode specifications.  Each
        item may contain ``name``, ``class`` and a ``properties`` dictionary.
        ``shared_settings_json`` follows the same shape and is applied to the
        component's ``SharedSettings`` array.  The bridge never includes a
        compile-time Mover dependency.
        """
        tool = "AnimLocoMoverGasTools.configure_mover_component"
        roots = _roots(allowed_roots)
        if not _is_allowed(character_bp_path, roots):
            return _invalid_path(tool, character_bp_path, roots)
        try:
            modes = _json_value(movement_modes_json, [])
            settings = _json_value(shared_settings_json, [])
        except ValueError as exc:
            return envelope(tool, {"error": str(exc)}, ok=False, asset=character_bp_path)
        with guarded_write(tool, roots, dry_run, character_bp_path) as guard:
            modes = _movement_mode_map(modes)
            configuration = {
                "movement_modes": modes,
                "shared_settings": settings,
                "starting_movement_mode": str(starting_movement_mode or "Walking"),
            }
            result, error = _bridge_call(
                "configure_mover_component",
                character_bp_path,
                json.dumps(configuration, ensure_ascii=False),
                bool(dry_run),
            )
            if error:
                guard["force_rollback"] = True
                result = {"error": error}
        ok = not result.get("error") and bool(guard["result"].get("ok", False))
        return envelope(
            tool,
            {
                "character_blueprint": character_bp_path,
                "movement_modes": modes,
                "shared_settings": settings,
                "starting_movement_mode": starting_movement_mode,
                "bridge": result,
            },
            ok=ok,
            asset=character_bp_path,
            guard=guard["result"],
        )

    @toolset_registry.tool_call
    @staticmethod
    def create_mover_mode_or_transition_blueprint(
        package_path: str,
        asset_name: str,
        parent_class_path: str = "/Script/Mover.BaseMovementMode",
        graph_spec_json: str = "{}",
        dry_run: bool = True,
        allowed_roots: list[str] | None = None,
    ) -> str:
        """Create a Blueprint derived from ``UBaseMovementMode`` or a transition.

        ``graph_spec_json`` describes optional graph overrides and links.  The
        C++ bridge accepts the JSON unchanged, allowing new Mover 2.0 engine
        versions to add pins without changing this MCP schema.
        """
        tool = "AnimLocoMoverGasTools.create_mover_mode_or_transition_blueprint"
        roots = _roots(allowed_roots)
        target = f"{package_path.rstrip('/')}/{asset_name}"
        if not _is_allowed(target, roots):
            return _invalid_path(tool, target, roots)
        try:
            graph_spec = _json_value(graph_spec_json, {})
        except ValueError as exc:
            return envelope(tool, {"error": str(exc)}, ok=False, asset=target)
        with guarded_write(tool, roots, dry_run, target) as guard:
            is_transition = "transition" in str(parent_class_path).lower()
            result, error = _bridge_call(
                "create_mover_mode_or_transition_blueprint",
                package_path,
                asset_name,
                str(parent_class_path),
                bool(is_transition),
                json.dumps(graph_spec, ensure_ascii=False),
                bool(dry_run),
            )
            if error:
                guard["force_rollback"] = True
                result = {"error": error}
        ok = not result.get("error") and bool(guard["result"].get("ok", False))
        return envelope(
            tool,
            {"asset": target, "parent_class": parent_class_path, "graph_spec": graph_spec, "bridge": result},
            ok=ok,
            asset=target,
            guard=guard["result"],
        )

    @toolset_registry.tool_call
    @staticmethod
    def create_gameplay_ability_blueprint(
        package_path: str,
        asset_name: str,
        parent_class_path: str = "/Script/GameplayAbilities.GameplayAbility",
        ability_config_json: str = "{}",
        dry_run: bool = True,
        allowed_roots: list[str] | None = None,
    ) -> str:
        """Create a ``UGameplayAbility`` Blueprint with tag and instancing settings."""
        tool = "AnimLocoMoverGasTools.create_gameplay_ability_blueprint"
        roots = _roots(allowed_roots)
        target = f"{package_path.rstrip('/')}/{asset_name}"
        if not _is_allowed(target, roots):
            return _invalid_path(tool, target, roots)
        try:
            config = _json_value(ability_config_json, {})
        except ValueError as exc:
            return envelope(tool, {"error": str(exc)}, ok=False, asset=target)
        with guarded_write(tool, roots, dry_run, target) as guard:
            config = dict(config) if isinstance(config, dict) else {"config": config}
            for key in ("ability_tags", "cancel_abilities_with_tag", "activation_owned_tags"):
                if key in config:
                    config[key] = _gameplay_tag_text(config[key])
            if parent_class_path:
                config.setdefault("parent_class_path", str(parent_class_path))
            result, error = _bridge_call(
                "create_gameplay_ability_blueprint",
                package_path,
                asset_name,
                json.dumps(config, ensure_ascii=False),
                bool(dry_run),
            )
            if error:
                guard["force_rollback"] = True
                result = {"error": error}
        ok = not result.get("error") and bool(guard["result"].get("ok", False))
        return envelope(
            tool,
            {"asset": target, "parent_class": parent_class_path, "ability_config": config, "bridge": result},
            ok=ok,
            asset=target,
            guard=guard["result"],
        )

    @toolset_registry.tool_call
    @staticmethod
    def spawn_latent_task_node(
        ability_bp_path: str,
        graph_name: str = "EventGraph",
        task_class_path: str = "/Script/GameplayAbilities.AbilityTask_PlayMontageAndWait",
        node_title: str = "PlayMontageAndWait",
        x: int = 0,
        y: int = 0,
        delegate_links_json: str = "{}",
        dry_run: bool = True,
        allowed_roots: list[str] | None = None,
    ) -> str:
        """Add a latent GAS task and wire its completion delegates in EventGraph."""
        tool = "AnimLocoMoverGasTools.spawn_latent_task_node"
        roots = _roots(allowed_roots)
        if not _is_allowed(ability_bp_path, roots):
            return _invalid_path(tool, ability_bp_path, roots)
        try:
            delegate_links = _json_value(delegate_links_json, {})
        except ValueError as exc:
            return envelope(tool, {"error": str(exc)}, ok=False, asset=ability_bp_path)
        with guarded_write(tool, roots, dry_run, ability_bp_path) as guard:
            configuration = {
                "graph_name": str(graph_name or "EventGraph"),
                "node_title": str(node_title or "PlayMontageAndWait"),
                "x": int(x),
                "y": int(y),
                "delegate_links": delegate_links,
            }
            result, error = _bridge_call(
                "spawn_latent_task_node",
                ability_bp_path,
                str(task_class_path),
                str(node_title or "PlayMontageAndWait"),
                json.dumps(configuration, ensure_ascii=False),
                bool(dry_run),
            )
            if error:
                guard["force_rollback"] = True
                result = {"error": error}
        ok = not result.get("error") and bool(guard["result"].get("ok", False))
        return envelope(
            tool,
            {
                "ability_blueprint": ability_bp_path,
                "graph": graph_name,
                "task_class": task_class_path,
                "node_title": node_title,
                "position": {"x": int(x), "y": int(y)},
                "delegate_links": delegate_links,
                "bridge": result,
            },
            ok=ok,
            asset=ability_bp_path,
            guard=guard["result"],
        )

    @toolset_registry.tool_call
    @staticmethod
    def resolve_reflected_class_path(candidate_class_path: str) -> str:
        """L1: Resolve a Mover 2.0 or GameplayAbilities UClass path via runtime reflection without compile-time plugin dependency."""
        bridge = getattr(unreal, "AnimLocoMoverGasLibrary", None)
        if bridge is None or not hasattr(bridge, "resolve_reflected_class_path"):
            return envelope(
                "AnimLocoMoverGasTools.resolve_reflected_class_path",
                {"candidate": candidate_class_path, "resolved": "", "error": "AnimLocoMoverGasLibrary.resolve_reflected_class_path unavailable"},
                ok=False,
            )
        resolved = str(bridge.resolve_reflected_class_path(candidate_class_path) or "")
        return envelope(
            "AnimLocoMoverGasTools.resolve_reflected_class_path",
            {"candidate": candidate_class_path, "resolved": resolved},
            ok=bool(resolved),
        )


__all__ = ["AnimLocoMoverGasTools"]
