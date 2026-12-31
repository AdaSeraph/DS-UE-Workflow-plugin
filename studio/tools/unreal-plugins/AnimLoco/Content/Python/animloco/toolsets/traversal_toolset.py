"""Traversal and Motion Warping authoring tools for project 02.

The toolset intentionally keeps all editor writes behind ``guarded_write``.  It
uses the editor's reflection API for notify inspection so it remains useful for
engine/plugin versions that add properties to Motion Warping or Pose Search
notify states.  Asset paths accepted by mutating calls are restricted by the
guard to ``/Game/_AnimBuild/`` by default.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Any

import toolset_registry
import unreal

from animloco.toolsets._helpers import envelope, guarded_write


DEFAULT_ALLOWED_ROOTS = ["/Game/_AnimBuild/"]


def _path_name(value: Any) -> str | None:
    """Return an Unreal object path without failing on primitive values."""

    if value is None:
        return None
    try:
        return str(value.get_path_name())
    except Exception:
        return None


def _class_name(value: Any) -> str:
    """Return an object's reflected class name."""

    if value is None:
        return ""
    try:
        cls = value.get_class()
        return str(cls.get_name())
    except Exception:
        try:
            return str(value.get_name())
        except Exception:
            return value.__class__.__name__


def _property_names(value: Any) -> list[str]:
    """Read editor-visible property names where the bound Python API exposes them."""

    # UE Python versions differ here.  Some expose the method on each UObject,
    # while a few expose it as a module helper.  Try both before using the
    # stable fields below for FAnimNotifyEvent and common notify payloads.
    for name in ("get_editor_property_names", "get_property_names"):
        try:
            method = getattr(value, name)
            names = method() if callable(method) else method
            if names:
                return sorted({str(item) for item in names})
        except Exception:
            continue
    try:
        helper = getattr(unreal, "get_editor_property_names")
        names = helper(value)
        if names:
            return sorted({str(item) for item in names})
    except Exception:
        pass
    class_name = _class_name(value)
    if class_name in ("AnimNotifyEvent", "FAnimNotifyEvent"):
        return [
            "notify_name", "notify", "notify_state_class", "trigger_time", "duration",
            "trigger_time_offset", "track_index", "montage_tick_type", "notify_color",
            "branching_point_notify_index", "end_link", "link_method",
        ]
    if "MotionWarping" in class_name:
        return [
            "root_motion_modifier", "root_motion_modifiers", "warp_target_name",
            "b_warp_translation", "b_warp_rotation", "b_ignore_z_axis",
            "on_branch_in", "branching_point_notify_index",
        ]
    if "SkewWarp" in class_name:
        return [
            "warp_target_name", "b_warp_translation", "b_warp_rotation", "b_ignore_z_axis",
            "translation_warping_curve", "rotation_warping_curve", "b_enable_steering",
        ]
    if "PoseSearch" in class_name and "NotifyState" in class_name:
        return ["branching_point_notify_index", "duration"]
    return []


def _json_value(value: Any, *, depth: int = 0, seen: set[int] | None = None) -> Any:
    """Convert reflected Unreal values to bounded JSON-compatible data."""

    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if depth > 4:
        return {"class": _class_name(value), "path": _path_name(value), "truncated": True}
    if seen is None:
        seen = set()
    identity = id(value)
    if identity in seen:
        return {"class": _class_name(value), "path": _path_name(value), "cycle": True}
    if isinstance(value, Mapping):
        return {str(key): _json_value(item, depth=depth + 1, seen=seen) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_value(item, depth=depth + 1, seen=seen) for item in value]

    seen.add(identity)
    props: dict[str, Any] = {}
    for prop_name in _property_names(value):
        try:
            props[prop_name] = _json_value(value.get_editor_property(prop_name), depth=depth + 1, seen=seen)
        except Exception as exc:
            props[prop_name] = {"error": str(exc)}
    seen.discard(identity)
    if props:
        result: dict[str, Any] = {"class": _class_name(value), "properties": props}
        path = _path_name(value)
        if path:
            result["path"] = path
        return result
    path = _path_name(value)
    return {"class": _class_name(value), "path": path} if path else str(value)


def _get_property(value: Any, *names: str) -> Any:
    """Get the first readable editor property from a list of spelling variants."""

    for name in names:
        try:
            return value.get_editor_property(name)
        except Exception:
            continue
    return None


def _set_property(value: Any, name: str, prop_value: Any) -> bool:
    """Set one editor property and report whether the binding accepted it."""

    try:
        value.set_editor_property(name, prop_value)
        return True
    except Exception:
        return False


def _notify_object(event: Any) -> Any:
    """Return the notify or notify-state object stored by an FAnimNotifyEvent."""

    state = _get_property(event, "notify_state_class")
    if state:
        return state
    return _get_property(event, "notify")


def _event_data(event: Any, index: int) -> dict[str, Any]:
    notify = _notify_object(event)
    start = unreal.AnimationLibrary.get_anim_notify_event_trigger_time(event)
    duration = unreal.AnimationLibrary.get_anim_notify_event_duration(event)
    data: dict[str, Any] = {
        "index": index,
        "trigger_time": round(float(start), 6),
        "duration": round(float(duration), 6),
        "end_time": round(float(start + duration), 6),
        "notify_class": _class_name(notify),
        "notify_path": _path_name(notify),
        "event": _json_value(event),
        "notify": _json_value(notify),
    }
    for prop in ("track_index", "notify_name", "slot_name"):
        value = _get_property(event, prop)
        if value is not None:
            data[prop] = _json_value(value)

    if notify and "MotionWarp" in _class_name(notify):
        modifier = _get_property(notify, "root_motion_modifier", "root_motion_modifiers", "modifier")
        if isinstance(modifier, (list, tuple)):
            modifier = modifier[0] if modifier else None
        modifier_fields = {
            "WarpTargetName": _get_property(modifier, "warp_target_name", "WarpTargetName") if modifier else None,
            "bWarpTranslation": _get_property(modifier, "b_warp_translation", "bWarpTranslation") if modifier else None,
            "bWarpRotation": _get_property(modifier, "b_warp_rotation", "bWarpRotation") if modifier else None,
            "bIgnoreZAxis": _get_property(modifier, "b_ignore_z_axis", "bIgnoreZAxis") if modifier else None,
        }
        data["motion_warping"] = {
            "notify_properties": _json_value(notify),
            "root_motion_modifiers": _json_value(modifier),
            "root_motion_modifier_properties": {
                name: _json_value(value) for name, value in modifier_fields.items()
            },
        }
    return data


def _resolve_notify_class(spec: Mapping[str, Any]) -> Any:
    """Resolve a notify-state class from a project alias, Unreal binding, or class path."""

    class_path = str(spec.get("class_path") or spec.get("notify_class_path") or "")
    if class_path:
        try:
            cls = unreal.load_class(None, class_path)
            if cls:
                return cls
        except Exception:
            pass

    aliases = {
        "motionwarping": "AnimNotifyState_MotionWarping",
        "motion_warping": "AnimNotifyState_MotionWarping",
        "branchin": "AnimNotifyState_PoseSearchBranchIn",
        "branch_in": "AnimNotifyState_PoseSearchBranchIn",
        "blocktransition": "AnimNotifyState_PoseSearchBlockTransition",
        "block_transition": "AnimNotifyState_PoseSearchBlockTransition",
        "earlytransition": "AnimNotifyState_EarlyTransition",
        "early_transition": "AnimNotifyState_EarlyTransition",
    }
    alias = str(spec.get("type") or spec.get("kind") or "").replace("-", "_").lower()
    class_name = aliases.get(alias, str(spec.get("class_name") or ""))
    if not class_name:
        return None
    cls = getattr(unreal, class_name, None)
    if cls:
        return cls
    for module_name in ("MotionWarping", "PoseSearch", "AnimGraphRuntime"):
        try:
            cls = unreal.load_class(None, f"/Script/{module_name}.{class_name}")
            if cls:
                return cls
        except Exception:
            continue
    return None


def _apply_properties(target: Any, properties: Mapping[str, Any]) -> list[str]:
    """Apply JSON properties to a notify object, returning fields unsupported by this engine."""

    unsupported: list[str] = []
    for name, value in properties.items():
        if isinstance(value, Mapping):
            nested = _get_property(target, name)
            if isinstance(nested, (list, tuple)) and nested:
                nested = nested[-1]
            if nested is not None:
                unsupported.extend(f"{name}.{item}" for item in _apply_properties(nested, value))
                continue
        if _set_property(target, name, value):
            continue
        # Unreal Python uses snake_case for reflected fields.  Accept common
        # JSON spellings used by the traversal contract.
        snake = "".join(f"_{char.lower()}" if char.isupper() else char for char in str(name)).lstrip("_")
        if snake != name and _set_property(target, snake, value):
            continue
        unsupported.append(str(name))
    return unsupported


def _canonical_property_name(name: str) -> str:
    aliases = {
        "root_motion_modifier": "RootMotionModifier",
        "warp_target_name": "WarpTargetName",
        "b_warp_translation": "bWarpTranslation",
        "b_warp_rotation": "bWarpRotation",
        "b_ignore_z_axis": "bIgnoreZAxis",
    }
    return aliases.get(str(name), str(name))


def _canonical_property_payload(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {_canonical_property_name(key): _canonical_property_payload(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_canonical_property_payload(item) for item in value]
    return value


def _ensure_track(asset: Any, track_name: str) -> None:
    if not unreal.AnimationLibrary.is_valid_anim_notify_track_name(asset, track_name):
        unreal.AnimationLibrary.add_animation_notify_track(asset, track_name)


def _remove_track(asset: Any, track_name: str) -> None:
    if unreal.AnimationLibrary.is_valid_anim_notify_track_name(asset, track_name):
        unreal.AnimationLibrary.remove_animation_notify_events_by_track(asset, track_name)


def _write_notifies(asset: Any, track_name: str, specs: Sequence[Mapping[str, Any]], replace_track: bool) -> dict[str, Any]:
    if replace_track:
        _remove_track(asset, track_name)
    _ensure_track(asset, track_name)
    try:
        seq_len = max(0.02, float(asset.get_play_length()))
    except Exception:
        seq_len = 10.0

    bridge = getattr(unreal, "AnimLocoTraversalLibrary", None)
    bridge_set = getattr(bridge, "set_traversal_notify_properties", None) if bridge else None
    has_bridge = callable(bridge_set)

    created: list[dict[str, Any]] = []
    warnings: list[str] = []
    bridge_requests: list[tuple[int, dict[str, Any]]] = []
    try:
        base_event_count = len(unreal.AnimationLibrary.get_animation_notify_events(asset) or [])
    except Exception:
        base_event_count = 0

    for index, spec in enumerate(specs):
        cls = _resolve_notify_class(spec)
        if not cls:
            warnings.append(f"notify {index} has no resolvable class: {spec.get('type') or spec.get('class_name')}")
            continue
        raw_start = float(spec.get("start_time", spec.get("time", 0.0)))
        start = max(0.0, min(raw_start, max(0.0, seq_len - 0.01)))
        raw_duration = float(spec.get("duration", max(0.0, float(spec.get("end_time", start)) - start)))
        duration = max(0.01, min(raw_duration, max(0.01, seq_len - start)))
        event = unreal.AnimationLibrary.add_animation_notify_state_event(asset, track_name, start, duration, cls)
        if not event:
            warnings.append(f"notify {index} could not be added")
            continue
        notify = _notify_object(event)
        properties = spec.get("properties") or {}
        if not isinstance(properties, Mapping):
            warnings.append(f"notify {index} properties must be an object")
            properties = {}
        bridge_properties = dict(properties)
        bridge_properties.update({
            key: spec[key] for key in ("warp_target_name", "b_warp_translation", "b_warp_rotation", "b_ignore_z_axis")
            if key in spec
        })
        if has_bridge:
            # Let the C++ bridge write nested Instanced UObject properties (e.g. RootMotionModifier)
            # cleanly so Python reflection doesn't emit spurious warnings on nested dicts.
            created.append({
                "index": index,
                "class": _class_name(notify or cls),
                "start_time": start,
                "duration": duration,
                "properties_applied": not bridge_properties,
            })
            bridge_requests.append((base_event_count + len(created) - 1, _canonical_property_payload(bridge_properties)))
        else:
            unsupported = _apply_properties(notify, properties) if notify else []
            unsupported.extend(_apply_properties(notify, {
                key: spec[key] for key in ("warp_target_name", "b_warp_translation", "b_warp_rotation", "b_ignore_z_axis")
                if key in spec
            }) if notify else [])
            if unsupported:
                warnings.append(f"notify {index} unsupported properties: {', '.join(unsupported)}")
            created.append({
                "index": index,
                "class": _class_name(notify or cls),
                "start_time": start,
                "duration": duration,
                "properties_applied": not unsupported,
            })

    if has_bridge and bridge_requests:
        try:
            events = unreal.AnimationLibrary.get_animation_notify_events(asset)
            for created_idx, (event_index, bridge_properties) in enumerate(bridge_requests):
                if not bridge_properties:
                    continue
                if event_index >= len(events):
                    warnings.append(f"notify {created[created_idx]['index']} event index {event_index} out of range")
                    created[created_idx]["properties_applied"] = False
                    continue
                bridge_data = json.loads(bridge_set(asset.get_path_name(), event_index, json.dumps(bridge_properties)))
                unsupported = [str(item) for item in bridge_data.get("unsupported", [])]
                if bridge_data.get("ok", False) and not unsupported:
                    created[created_idx]["properties_applied"] = True
                else:
                    err = bridge_data.get("error") or ", ".join(unsupported) or "unknown error"
                    warnings.append(f"notify {created[created_idx]['index']} unsupported properties: {err}")
                    created[created_idx]["properties_applied"] = False
        except Exception as exc:
            warnings.append(f"notify bridge property write failed: {exc}")
    return {"track": track_name, "created": created, "warnings": warnings}


@unreal.uclass()
class AnimLocoTraversalMontageTools(unreal.ToolsetDefinition):
    """Project 02 Traversal montage inspection and guarded notify authoring."""

    @toolset_registry.tool_call
    @staticmethod
    def dump_anim_notifies_detailed(animation_path: str) -> str:
        """Reflect all notify-event and notify-object properties on a sequence or montage."""

        bridge = getattr(unreal, "AnimLocoTraversalLibrary", None)
        bridge_dump = getattr(bridge, "dump_anim_notifies_detailed", None) if bridge else None
        if callable(bridge_dump):
            try:
                raw = bridge_dump(animation_path)
                bridge_data = json.loads(raw) if isinstance(raw, str) else raw
                if isinstance(bridge_data, Mapping) and bridge_data.get("ok") is not False:
                    return envelope(
                        "AnimLocoTraversalMontageTools.dump_anim_notifies_detailed",
                        bridge_data,
                        asset=animation_path,
                        detail="full",
                    )
            except Exception:
                # Keep the Python reflection path as a compatibility fallback
                # for editor sessions where the bridge module is still loading.
                pass
        asset = unreal.load_asset(animation_path.split(".", 1)[0])
        if not asset or not hasattr(unreal.AnimationLibrary, "get_animation_notify_events"):
            return envelope(
                "AnimLocoTraversalMontageTools.dump_anim_notifies_detailed",
                {"error": f"Not a loadable animation asset: {animation_path}"},
                ok=False,
                asset=animation_path,
            )
        try:
            events = unreal.AnimationLibrary.get_animation_notify_events(asset)
            rows = [_event_data(event, index) for index, event in enumerate(events)]
        except Exception as exc:
            return envelope(
                "AnimLocoTraversalMontageTools.dump_anim_notifies_detailed",
                {"error": str(exc)},
                ok=False,
                asset=animation_path,
            )
        return envelope(
            "AnimLocoTraversalMontageTools.dump_anim_notifies_detailed",
            {
                "animation": _path_name(asset) or animation_path,
                "class": _class_name(asset),
                "notify_count": len(rows),
                "notifies": rows,
            },
            asset=animation_path,
            detail="full",
        )

    @toolset_registry.tool_call
    @staticmethod
    def create_or_update_montage_full(
        package_path: str,
        asset_name: str,
        source_animation_path: str,
        slot_name: str = "DefaultSlot",
        blend_in_time: float = 0.2,
        blend_out_time: float = 0.2,
        section_name: str = "",
        notifies_json: str = "[]",
        dry_run: bool = True,
        allowed_roots: list[str] | None = None,
    ) -> str:
        """Create/reuse an AnimMontage, configure slot/blends/section, and author notify states."""

        target = f"{package_path.rstrip('/')}/{asset_name}"
        try:
            notify_specs = json.loads(notifies_json)
            if not isinstance(notify_specs, list):
                raise ValueError("notifies_json must be a JSON array")
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            return envelope("AnimLocoTraversalMontageTools.create_or_update_montage_full", {"error": str(exc)}, ok=False, asset=target)

        # Pre-load source sequence and its skeleton/preview mesh BEFORE entering guarded_write
        # so UE 5.8 first-load / shader-compile side effects never dirty external packages inside
        # the transaction.
        source_pkg = source_animation_path.split(".", 1)[0]
        source = unreal.load_asset(source_pkg)
        if not source or not isinstance(source, unreal.AnimSequence):
            return envelope("AnimLocoTraversalMontageTools.create_or_update_montage_full", {"error": f"Not an AnimSequence: {source_animation_path}"}, ok=False, asset=target)
        try:
            _skel = source.get_editor_property("skeleton")
            if _skel:
                _skel.get_preview_mesh()
        except Exception:
            pass

        with guarded_write("AnimLocoTraversalMontageTools.create_or_update_montage_full", allowed_roots or DEFAULT_ALLOWED_ROOTS, dry_run, target) as guard:
            montage = unreal.load_asset(target) if unreal.EditorAssetLibrary.does_asset_exist(target) else None
            created = montage is None
            if montage is None:
                # Create via AnimMontageFactory inside the guarded transaction without saving
                # prematurely (saving / thumbnail generation runs after the guard commits).
                factory = unreal.AnimMontageFactory()
                factory.set_editor_property("source_animation", source)
                factory.set_editor_property("target_skeleton", source.get_editor_property("skeleton"))
                montage = unreal.AssetToolsHelpers.get_asset_tools().create_asset(asset_name, package_path, unreal.AnimMontage, factory)
            if not montage or not isinstance(montage, unreal.AnimMontage):
                guard["force_rollback"] = True
                return envelope("AnimLocoTraversalMontageTools.create_or_update_montage_full", {"error": f"Could not create AnimMontage: {target}"}, ok=False, asset=target)

            service = getattr(unreal, "AnimMontageService", None)
            if service:
                set_blend_in = getattr(service, "set_blend_in", None)
                set_blend_out = getattr(service, "set_blend_out", None)
                set_slot_name = getattr(service, "set_slot_name", None)
                if callable(set_blend_in):
                    set_blend_in(target, max(0.0, float(blend_in_time)))
                if callable(set_blend_out):
                    set_blend_out(target, max(0.0, float(blend_out_time)))
                if callable(set_slot_name):
                    set_slot_name(target, 0, slot_name)
            else:
                for prop, duration in (("blend_in", blend_in_time), ("blend_out", blend_out_time)):
                    blend = montage.get_editor_property(prop)
                    blend.set_editor_property("blend_time", max(0.0, float(duration)))
                    montage.set_editor_property(prop, blend)

            if section_name:
                try:
                    existing_sec_idx = int(montage.get_section_index(unreal.Name(section_name)))
                except Exception:
                    existing_sec_idx = -1
                if existing_sec_idx < 0:
                    add_section = getattr(service, "add_section", None) if service else None
                    if callable(add_section):
                        add_section(target, section_name, 0.0)
                    else:
                        try:
                            sections = list(montage.get_editor_property("composite_sections") or [])
                            sections = [item for item in sections if str(_get_property(item, "section_name")) != section_name]
                            section = unreal.CompositeSection()
                            section.set_editor_property("section_name", section_name)
                            section.set_editor_property("section_time", 0.0)
                            sections.append(section)
                            montage.set_editor_property("composite_sections", sections)
                        except Exception as exc:
                            guard["force_rollback"] = True
                            return envelope("AnimLocoTraversalMontageTools.create_or_update_montage_full", {"error": f"Could not configure section: {exc}"}, ok=False, asset=target)

            notify_result = _write_notifies(montage, "Traversal", notify_specs, replace_track=True)
            notify_ok = all(bool(item.get("properties_applied", True)) for item in notify_result.get("created", [])) and not notify_result.get("warnings")
            if notify_specs and (not notify_result.get("created") or not notify_ok):
                guard["force_rollback"] = True
            data = {
                "montage": _path_name(montage) or target,
                "created": created,
                "source_animation": _path_name(source),
                "slot": slot_name,
                "blend_in_time": float(blend_in_time),
                "blend_out_time": float(blend_out_time),
                "section": section_name or None,
                "notify_result": notify_result,
            }
        committed_ok = bool(guard["result"].get("ok", False))
        if not dry_run and committed_ok:
            unreal.EditorAssetLibrary.save_asset(target, only_if_is_dirty=False)
        return envelope("AnimLocoTraversalMontageTools.create_or_update_montage_full", data, ok=committed_ok, asset=target, guard=guard["result"])

    @toolset_registry.tool_call
    @staticmethod
    def manage_anim_notifies(
        montage_path: str,
        notifies_json: str,
        track_name: str = "Traversal",
        replace_track: bool = True,
        dry_run: bool = True,
        allowed_roots: list[str] | None = None,
    ) -> str:
        """Replace or append MotionWarping/PoseSearch notify states on an AnimMontage."""

        try:
            specs = json.loads(notifies_json)
            if not isinstance(specs, list) or not all(isinstance(item, Mapping) for item in specs):
                raise ValueError("notifies_json must be a JSON array of objects")
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            return envelope("AnimLocoTraversalMontageTools.manage_anim_notifies", {"error": str(exc)}, ok=False, asset=montage_path)

        montage = unreal.load_asset(montage_path.split(".", 1)[0])
        if not montage or not isinstance(montage, unreal.AnimMontage):
            return envelope("AnimLocoTraversalMontageTools.manage_anim_notifies", {"error": f"Not an AnimMontage: {montage_path}"}, ok=False, asset=montage_path)

        with guarded_write("AnimLocoTraversalMontageTools.manage_anim_notifies", allowed_roots or DEFAULT_ALLOWED_ROOTS, dry_run, montage_path) as guard:
            result = _write_notifies(montage, track_name, specs, replace_track)
            notify_ok = all(bool(item.get("properties_applied", True)) for item in result.get("created", [])) and not result.get("warnings")
            if specs and (not result.get("created") or not notify_ok):
                guard["force_rollback"] = True
            result["notify_count"] = len(unreal.AnimationLibrary.get_animation_notify_events(montage))
        committed_ok = bool(guard["result"].get("ok", False))
        if not dry_run and committed_ok:
            unreal.EditorAssetLibrary.save_asset(montage.get_path_name(), only_if_is_dirty=False)
        return envelope("AnimLocoTraversalMontageTools.manage_anim_notifies", result, ok=committed_ok, asset=montage_path, guard=guard["result"])

    @toolset_registry.tool_call
    @staticmethod
    def build_output_enum_chooser(
        package_path: str,
        asset_name: str,
        context_class_path: str,
        property_name: str,
        enum_path: str,
        rows_json: str,
        dry_run: bool = True,
        allowed_roots: list[str] | None = None,
    ) -> str:
        """Build a guarded Chooser with an OutputEnum column and asset results."""

        target = f"{package_path.rstrip('/')}/{asset_name}"
        try:
            rows = json.loads(rows_json)
            if not isinstance(rows, list) or not all(isinstance(item, Mapping) for item in rows):
                raise ValueError("rows_json must be a JSON array of objects")
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            return envelope("AnimLocoTraversalMontageTools.build_output_enum_chooser", {"error": str(exc)}, ok=False, asset=target)

        bridge = getattr(unreal, "AnimLocoTraversalLibrary", None)
        build = getattr(bridge, "build_output_enum_chooser", None) if bridge else None
        if not callable(build):
            return envelope("AnimLocoTraversalMontageTools.build_output_enum_chooser", {"error": "AnimLocoTraversalLibrary bridge is unavailable"}, ok=False, asset=target)

        with guarded_write("AnimLocoTraversalMontageTools.build_output_enum_chooser", allowed_roots or DEFAULT_ALLOWED_ROOTS, dry_run, target) as guard:
            raw = build(package_path, asset_name, context_class_path, property_name, enum_path, json.dumps(rows))
            try:
                data = json.loads(raw)
            except Exception:
                data = {"raw": raw}
            if not data.get("ok", False):
                guard["force_rollback"] = True
        return envelope(
            "AnimLocoTraversalMontageTools.build_output_enum_chooser",
            data,
            ok=bool(guard["result"].get("ok", False)) and bool(data.get("ok", False)),
            asset=target,
            guard=guard["result"],
        )

    @toolset_registry.tool_call
    @staticmethod
    def build_input_enum_chooser(
        package_path: str,
        asset_name: str,
        context_struct_path: str,
        property_name: str,
        enum_path: str,
        rows_json: str,
        dry_run: bool = True,
        allowed_roots: list[str] | None = None,
    ) -> str:
        """Build a guarded struct-context Chooser keyed by an input enum."""

        target = f"{package_path.rstrip('/')}/{asset_name}"
        try:
            rows = json.loads(rows_json)
            if not isinstance(rows, list) or not all(isinstance(item, Mapping) for item in rows):
                raise ValueError("rows_json must be a JSON array of objects")
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            return envelope("AnimLocoTraversalMontageTools.build_input_enum_chooser", {"error": str(exc)}, ok=False, asset=target)

        bridge = getattr(unreal, "AnimLocoTraversalLibrary", None)
        build = getattr(bridge, "build_input_enum_chooser", None) if bridge else None
        if not callable(build):
            return envelope("AnimLocoTraversalMontageTools.build_input_enum_chooser", {"error": "AnimLocoTraversalLibrary bridge is unavailable"}, ok=False, asset=target)

        with guarded_write("AnimLocoTraversalMontageTools.build_input_enum_chooser", allowed_roots or DEFAULT_ALLOWED_ROOTS, dry_run, target) as guard:
            raw = build(package_path, asset_name, context_struct_path, property_name, enum_path, json.dumps(rows))
            try:
                data = json.loads(raw)
            except Exception:
                data = {"raw": raw}
            if not data.get("ok", False):
                guard["force_rollback"] = True
        return envelope(
            "AnimLocoTraversalMontageTools.build_input_enum_chooser",
            data,
            ok=bool(guard["result"].get("ok", False)) and bool(data.get("ok", False)),
            asset=target,
            guard=guard["result"],
        )

    @toolset_registry.tool_call
    @staticmethod
    def create_user_defined_enum(
        package_path: str,
        asset_name: str,
        values_json: str,
        dry_run: bool = True,
        allowed_roots: list[str] | None = None,
    ) -> str:
        """Create a guarded UserDefinedEnum and add its display values."""

        target = f"{package_path.rstrip('/')}/{asset_name}"
        try:
            values = json.loads(values_json)
            if not isinstance(values, list) or not all(isinstance(item, (str, Mapping)) for item in values):
                raise ValueError("values_json must be an array of strings or objects")
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            return envelope("AnimLocoTraversalMontageTools.create_user_defined_enum", {"error": str(exc)}, ok=False, asset=target)

        service = getattr(unreal, "EnumStructService", None)
        create_enum = getattr(service, "create_enum", None) if service else None
        add_value = getattr(service, "add_enum_value", None) if service else None
        with guarded_write("AnimLocoTraversalMontageTools.create_user_defined_enum", allowed_roots or DEFAULT_ALLOWED_ROOTS, dry_run, target) as guard:
            if not callable(create_enum) or not callable(add_value):
                guard["force_rollback"] = True
                return envelope("AnimLocoTraversalMontageTools.create_user_defined_enum", {"error": "EnumStructService is unavailable"}, ok=False, asset=target)
            if dry_run:
                data = {
                    "enum": target,
                    "values": [
                        str(item.get("name") or item.get("value") or "") if isinstance(item, Mapping) else str(item)
                        for item in values
                    ],
                    "value_count": len(values),
                    "dry_run_plan": True,
                }
            else:
                enum_path = str(create_enum(package_path, asset_name) or target)
                added: list[str] = []
                for item in values:
                    if isinstance(item, Mapping):
                        name = str(item.get("name") or item.get("value") or "")
                        display = str(item.get("display_name") or item.get("display") or name)
                    else:
                        name = str(item)
                        display = name
                    if not name or not bool(add_value(enum_path, name, display)):
                        guard["force_rollback"] = True
                        return envelope("AnimLocoTraversalMontageTools.create_user_defined_enum", {"error": f"Could not add enum value: {name}"}, ok=False, asset=target)
                    added.append(name)
                if not dry_run:
                    unreal.EditorAssetLibrary.save_asset(enum_path, only_if_is_dirty=False)
                data = {"enum": enum_path, "values": added, "value_count": len(added)}
        return envelope("AnimLocoTraversalMontageTools.create_user_defined_enum", data, ok=bool(guard["result"].get("ok", False)), asset=target, guard=guard["result"])

    @toolset_registry.tool_call
    @staticmethod
    def create_user_defined_struct(
        package_path: str,
        asset_name: str,
        properties_json: str,
        dry_run: bool = True,
        allowed_roots: list[str] | None = None,
    ) -> str:
        """Create a guarded UserDefinedStruct and add typed properties."""

        target = f"{package_path.rstrip('/')}/{asset_name}"
        try:
            properties = json.loads(properties_json)
            if not isinstance(properties, list) or not all(isinstance(item, Mapping) for item in properties):
                raise ValueError("properties_json must be an array of objects")
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            return envelope("AnimLocoTraversalMontageTools.create_user_defined_struct", {"error": str(exc)}, ok=False, asset=target)

        service = getattr(unreal, "EnumStructService", None)
        create_struct = getattr(service, "create_struct", None) if service else None
        add_property = getattr(service, "add_struct_property", None) if service else None
        with guarded_write("AnimLocoTraversalMontageTools.create_user_defined_struct", allowed_roots or DEFAULT_ALLOWED_ROOTS, dry_run, target) as guard:
            if not callable(create_struct) or not callable(add_property):
                guard["force_rollback"] = True
                return envelope("AnimLocoTraversalMontageTools.create_user_defined_struct", {"error": "EnumStructService is unavailable"}, ok=False, asset=target)
            if dry_run:
                data = {
                    "struct": target,
                    "properties": [str(item.get("name") or "") for item in properties],
                    "property_count": len(properties),
                    "dry_run_plan": True,
                }
            else:
                struct_path = str(create_struct(package_path, asset_name) or target)
                added: list[str] = []
                for item in properties:
                    name = str(item.get("name") or "")
                    prop_type = str(item.get("type") or item.get("property_type") or "")
                    if not name or not prop_type:
                        guard["force_rollback"] = True
                        return envelope("AnimLocoTraversalMontageTools.create_user_defined_struct", {"error": "Each struct property needs name and type"}, ok=False, asset=target)
                    if not bool(add_property(struct_path, name, prop_type, str(item.get("default") or ""), str(item.get("container") or ""))):
                        guard["force_rollback"] = True
                        return envelope("AnimLocoTraversalMontageTools.create_user_defined_struct", {"error": f"Could not add struct property: {name}"}, ok=False, asset=target)
                    added.append(name)
                if not dry_run:
                    unreal.EditorAssetLibrary.save_asset(struct_path, only_if_is_dirty=False)
                data = {"struct": struct_path, "properties": added, "property_count": len(added)}
        return envelope("AnimLocoTraversalMontageTools.create_user_defined_struct", data, ok=bool(guard["result"].get("ok", False)), asset=target, guard=guard["result"])

    @toolset_registry.tool_call
    @staticmethod
    def build_traversal_trace_function(
        blueprint_path: str,
        function_name: str = "TryTraversalAction",
        spec_json: str = "{}",
        dry_run: bool = True,
        allowed_roots: list[str] | None = None,
    ) -> str:
        """Build and wire a guarded K2 traversal function from a declarative spec.

        ``spec_json`` supports the original ``local_variables`` and ``nodes``
        fields plus ``parameters``, ``member_variables``, ``macros``,
        ``connections``, ``pin_defaults``, and ``configure_nodes``.  Nodes are
        created through BlueprintService.build_graph, while standard macro
        instances are created with add_macro_instance_node and then included in
        the same connection audit.  Connections accept local refs from the
        spec, existing node GUIDs, and macro refs.
        """

        try:
            spec = json.loads(spec_json)
            if not isinstance(spec, Mapping):
                raise ValueError("spec_json must be a JSON object")
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            return envelope("AnimLocoTraversalMontageTools.build_traversal_trace_function", {"error": str(exc)}, ok=False, asset=blueprint_path)

        variables = spec.get("local_variables") or [
            {"name": "TraceStart", "type": "Vector"},
            {"name": "TraceEnd", "type": "Vector"},
            {"name": "TraversalHit", "type": "HitResult"},
        ]
        parameters = list(spec.get("parameters") or [])
        member_variables = list(spec.get("member_variables") or [])
        node_searches = spec.get("nodes") or [
            "ForLoopWithBreak", "CapsuleTraceByChannel", "BreakHitResult", "EvaluateChooser",
            "AddOrUpdateWarpTargetFromLocationAndRotation",
        ]
        macros = list(spec.get("macros") or [])
        connections = list(spec.get("connections") or [])
        pin_defaults = list(spec.get("pin_defaults") or [])
        configure_nodes = list(spec.get("configure_nodes") or [])
        with guarded_write("AnimLocoTraversalMontageTools.build_traversal_trace_function", allowed_roots or DEFAULT_ALLOWED_ROOTS, dry_run, blueprint_path) as guard:
            service = getattr(unreal, "BlueprintService", None)
            create_graph = getattr(service, "create_function_graph", None) if service else None
            add_local = getattr(service, "add_function_local_variable", None) if service else None
            add_parameter = getattr(service, "add_function_parameter", None) if service else None
            add_member = getattr(service, "add_member_variable", None) if service else None
            build_graph = getattr(service, "build_graph", None) if service else None
            create_node = getattr(service, "create_node_by_key", None) if service else None
            add_macro = getattr(service, "add_macro_instance_node", None) if service else None
            connect = getattr(service, "connect_nodes", None) if service else None
            set_pin = getattr(service, "set_node_pin_value", None) if service else None
            configure = getattr(service, "configure_node", None) if service else None
            refresh = getattr(service, "refresh_node", None) if service else None
            discover = getattr(service, "discover_nodes", None) if service else None
            if not callable(create_graph) or not callable(add_local) or not callable(add_parameter) or not callable(add_member) or not callable(build_graph) or not callable(create_node) or not callable(add_macro) or not callable(connect) or not callable(set_pin) or not callable(configure) or not callable(refresh) or not callable(discover):
                guard["force_rollback"] = True
                return envelope("AnimLocoTraversalMontageTools.build_traversal_trace_function", {"error": "BlueprintService graph API is unavailable"}, ok=False, asset=blueprint_path)
            if dry_run:
                data = {
                    "blueprint": blueprint_path,
                    "function": function_name,
                    "local_variables": variables,
                    "parameters": parameters,
                    "member_variables": member_variables,
                    "requested_nodes": node_searches,
                    "macros": macros,
                    "connections": connections,
                    "pin_defaults": pin_defaults,
                    "configure_nodes": configure_nodes,
                    "dry_run_plan": True,
                }
            else:
                graph_name = str(create_graph(blueprint_path, function_name, False) or function_name)
                existing_parameters = {str(getattr(item, "parameter_name", "")) for item in (getattr(service, "get_function_parameters", lambda *_: [])(blueprint_path, graph_name) or [])}
                for item in parameters:
                    name = str(item.get("name") or item.get("parameter_name") or "")
                    if not name or name in existing_parameters:
                        continue
                    if not add_parameter(
                        blueprint_path,
                        graph_name,
                        name,
                        str(item.get("type") or item.get("parameter_type") or ""),
                        bool(item.get("output", item.get("is_output", False))),
                        bool(item.get("reference", item.get("is_reference", False))),
                        str(item.get("default") or item.get("default_value") or ""),
                        bool(item.get("array", item.get("is_array", False))),
                        str(item.get("container") or item.get("container_type") or ""),
                    ):
                        guard["force_rollback"] = True
                        return envelope("AnimLocoTraversalMontageTools.build_traversal_trace_function", {"error": f"Could not add function parameter: {name}"}, ok=False, asset=blueprint_path)
                for item in member_variables:
                    name = str(item.get("name") or item.get("variable_name") or "")
                    if not name:
                        continue
                    if not bool(add_member(
                        blueprint_path,
                        name,
                        str(item.get("type") or item.get("variable_type") or ""),
                        str(item.get("default") or item.get("default_value") or ""),
                        bool(item.get("array", item.get("is_array", False))),
                        str(item.get("container") or item.get("container_type") or ""),
                        bool(item.get("instance_editable", False)),
                    )):
                        # The service is idempotent only for some engine versions.
                        # Existing variables are acceptable and remain untouched.
                        existing = {str(getattr(v, "variable_name", "")) for v in (getattr(service, "list_member_variables", lambda *_: [])(blueprint_path) or [])}
                        if name not in existing:
                            guard["force_rollback"] = True
                            return envelope("AnimLocoTraversalMontageTools.build_traversal_trace_function", {"error": f"Could not add member variable: {name}"}, ok=False, asset=blueprint_path)
                for item in variables:
                    add_local(
                        blueprint_path,
                        graph_name,
                        str(item.get("name")),
                        str(item.get("type")),
                        str(item.get("default") or ""),
                        bool(item.get("array", False)),
                        str(item.get("container") or ""),
                    )

                macro_ids: dict[str, str] = {}
                for index, item in enumerate(macros):
                    ref = str(item.get("ref") or item.get("name") or f"macro_{index}")
                    macro_name = str(item.get("macro") or item.get("name") or "")
                    macro_id = str(add_macro(blueprint_path, graph_name, macro_name, float(item.get("x", index * 320)), float(item.get("y", 0))))
                    if not macro_id:
                        guard["force_rollback"] = True
                        return envelope("AnimLocoTraversalMontageTools.build_traversal_trace_function", {"error": f"Could not add macro: {macro_name}"}, ok=False, asset=blueprint_path)
                    macro_ids[ref] = macro_id

                descriptors: list[dict[str, Any]] = []
                direct_ids: dict[str, str] = {}
                if spec.get("include_function_entry", True):
                    descriptors.append({"ref": "entry", "type": "function_entry", "params": {"existing": "true"}})
                if parameters and any(bool(item.get("output", item.get("is_output", False))) for item in parameters):
                    descriptors.append({"ref": "result", "type": "function_result", "params": {"existing": "true"}})
                for index, item in enumerate(node_searches):
                    if isinstance(item, Mapping):
                        ref = str(item.get("ref") or item.get("name") or f"node_{index}")
                        key = str(item.get("spawner_key") or item.get("key") or "")
                        node_type = str(item.get("type") or "spawner_key")
                        params = dict(item.get("params") or {})
                        params["key"] = key
                    else:
                        ref = str(item)
                        aliases = {
                            "ForLoopWithBreak": "",
                            "CapsuleTraceByChannel": "FUNC KismetSystemLibrary::CapsuleTraceSingleForObjects",
                            "BreakHitResult": "FUNC GameplayStatics::BreakHitResult",
                            "EvaluateChooser": "SPAWN K2Node_EvaluateChooser2|Evaluate Chooser",
                            "AddOrUpdateWarpTargetFromLocationAndRotation": "FUNC MotionWarpingComponent::AddOrUpdateWarpTargetFromLocationAndRotation",
                        }
                        query = aliases.get(ref, ref)
                        options = discover(blueprint_path, query, "", 20) or []
                        keys = [str(getattr(option, "spawner_key", "")) for option in options]
                        key = next((candidate for candidate in keys if candidate), "")
                        node_type = "spawner_key"
                        params = {"key": key}
                    if not key and node_type in ("spawner_key", "node_by_key"):
                        guard["force_rollback"] = True
                        return envelope("AnimLocoTraversalMontageTools.build_traversal_trace_function", {"error": f"No spawner key found for node: {ref}"}, ok=False, asset=blueprint_path)
                    if key.startswith("SPAWN ") or key.startswith("NODE ") or node_type in ("node_by_key", "spawn"):
                        node_id = str(create_node(blueprint_path, graph_name, key, float(index * 320), float((index % 3) * 220)))
                        if not node_id:
                            guard["force_rollback"] = True
                            return envelope("AnimLocoTraversalMontageTools.build_traversal_trace_function", {"error": f"Could not create node by key: {key}"}, ok=False, asset=blueprint_path)
                        direct_ids[ref] = node_id
                    else:
                        descriptors.append({"ref": ref, "type": node_type, "params": params})

                def rewrite_endpoint(endpoint: Any) -> Any:
                    text = str(endpoint)
                    if "." not in text:
                        return text
                    ref, pin = text.split(".", 1)
                    return f"{macro_ids.get(ref, direct_ids.get(ref, ref))}.{pin}"

                rewritten_connections = [
                    {"from_": rewrite_endpoint(item.get("from_", item.get("from", ""))), "to": rewrite_endpoint(item.get("to", ""))}
                    for item in connections
                ]
                descriptor_refs = {str(item.get("ref")) for item in descriptors}
                build_defaults = [
                    item for item in pin_defaults
                    if str(item.get("node_ref") or item.get("ref") or "") in descriptor_refs
                ]
                result = build_graph(blueprint_path, graph_name, descriptors, rewritten_connections, build_defaults, True, False)
                data = {
                    "blueprint": blueprint_path,
                    "function": graph_name,
                    "local_variables": variables,
                    "parameters": parameters,
                    "member_variables": member_variables,
                    "macros": macro_ids,
                    "build_graph": _json_value(result),
                }
                ref_to_node_id = dict(getattr(result, "ref_to_node_id", {}) or {})
                ref_to_node_id.update(macro_ids)
                ref_to_node_id.update(direct_ids)
                configuration_results: list[dict[str, Any]] = []
                for item in configure_nodes:
                    ref = str(item.get("node_ref") or item.get("ref") or "")
                    node_id = ref_to_node_id.get(ref, ref)
                    property_name = str(item.get("property") or item.get("property_name") or "")
                    value = str(item.get("value") or "")
                    ok = bool(configure(blueprint_path, graph_name, node_id, property_name, value))
                    configuration_results.append({"node_ref": ref, "node_id": node_id, "property": property_name, "ok": ok})
                    if not ok:
                        guard["force_rollback"] = True
                default_results: list[dict[str, Any]] = []
                for item in pin_defaults:
                    ref = str(item.get("node_ref") or item.get("ref") or "")
                    node_id = ref_to_node_id.get(ref, ref)
                    ok = bool(set_pin(blueprint_path, graph_name, node_id, str(item.get("pin_name") or item.get("pin") or ""), str(item.get("value") or "")))
                    default_results.append({"node_ref": ref, "node_id": node_id, "pin": str(item.get("pin_name") or item.get("pin") or ""), "ok": ok})
                    if not ok and bool(item.get("required", False)):
                        guard["force_rollback"] = True
                for ref, node_id in ref_to_node_id.items():
                    if ref not in macro_ids:
                        refresh(blueprint_path, graph_name, node_id, False)
                data["configurations"] = configuration_results
                data["defaults"] = default_results
                data["connection_audit"] = {
                    "requested": rewritten_connections,
                    "macro_count": len(macro_ids),
                    "node_count": len(ref_to_node_id),
                }
                compile_fn = getattr(service, "compile_blueprint", None)
                if callable(compile_fn):
                    report = compile_fn(blueprint_path)
                    data["compile"] = _json_value(report)
                unreal.EditorAssetLibrary.save_asset(blueprint_path, only_if_is_dirty=False)
        return envelope("AnimLocoTraversalMontageTools.build_traversal_trace_function", data, ok=bool(guard["result"].get("ok", False)), asset=blueprint_path, guard=guard["result"])

    @toolset_registry.tool_call
    @staticmethod
    def add_traversal_notify_states(
        animation_asset_path: str,
        notify_specs_json: str,
        track_name: str = "Traversal",
        replace_track: bool = True,
        dry_run: bool = True,
        allowed_roots: list[str] | None = None,
    ) -> str:
        """L3: Add guarded traversal AnimNotifyStates onto an AnimSequence or AnimMontage track."""
        roots = allowed_roots or DEFAULT_ALLOWED_ROOTS
        with guarded_write("AnimLocoTraversalMontageTools.add_traversal_notify_states", roots, dry_run, target_path=animation_asset_path) as guard:
            raw = unreal.AnimLocoTraversalLibrary.add_traversal_notify_states(
                animation_asset_path,
                notify_specs_json,
                track_name,
                bool(replace_track),
            )
        parsed = _json_value(raw)
        ok = (parsed.get("ok", True) if isinstance(parsed, dict) else True) and bool(guard["result"].get("ok", False))
        return envelope(
            "AnimLocoTraversalMontageTools.add_traversal_notify_states",
            parsed if isinstance(parsed, dict) else {"result": parsed},
            ok=bool(ok),
            asset=animation_asset_path,
            guard=guard["result"],
        )

    @toolset_registry.tool_call
    @staticmethod
    def evaluate_traversal_chooser(
        chooser_path: str,
        parkour_action: int = 0,
        gait: int = 0,
        obstacle_height: float = 0.0,
        obstacle_depth: float = 0.0,
        speed: float = 0.0,
    ) -> str:
        """L1: Evaluate a traversal MovementChooserParams ChooserTable for (action, gait, height, depth, speed)."""
        chooser = unreal.load_asset(chooser_path)
        if not chooser:
            return envelope("AnimLocoTraversalMontageTools.evaluate_traversal_chooser", {"error": f"Chooser not found: {chooser_path}"}, ok=False, asset=chooser_path)
        picked = unreal.AnimLocoTraversalLibrary.evaluate_traversal_chooser(
            chooser,
            int(parkour_action),
            int(gait),
            float(obstacle_height),
            float(obstacle_depth),
            float(speed),
        )
        picked_path = picked.get_path_name() if picked else ""
        return envelope(
            "AnimLocoTraversalMontageTools.evaluate_traversal_chooser",
            {
                "chooser": chooser_path,
                "parkour_action": int(parkour_action),
                "gait": int(gait),
                "obstacle_height": float(obstacle_height),
                "obstacle_depth": float(obstacle_depth),
                "speed": float(speed),
                "selected_asset": picked_path,
            },
            ok=bool(picked_path),
            asset=chooser_path,
        )


__all__ = ["AnimLocoTraversalMontageTools"]
