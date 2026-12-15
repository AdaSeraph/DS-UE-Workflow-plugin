"""Combat combo authoring for AnimLoco architectures.

The toolset keeps combo data and montage authoring deterministic.  It uses the
native ``UAnimBuildCombatComboComponent`` for runtime state and the existing
AnimMontageService for sections and notify states.
"""
from __future__ import annotations

import json
from typing import Any

import toolset_registry
import unreal

from animloco.toolsets._helpers import envelope, guarded_write


_TOOL_PREFIX = "AnimLocoCombatComboTools"
_DEFAULT_ROOTS = ["/Game/_AnimBuild/"]
_NOTIFY_CLASSES = {
    "input": "/Script/AnimBuildRuntime.AnimBuildANS_ComboInputWindow",
    "move_cancel": "/Script/AnimBuildRuntime.AnimBuildANS_EarlyMoveCancel",
    "hit_trace": "/Script/AnimBuildRuntime.AnimBuildANS_HitTraceWindow",
}


def _json_object(value: str, label: str) -> dict[str, Any]:
    result = json.loads(value or "{}")
    if not isinstance(result, dict):
        raise ValueError(f"{label} must be a JSON object")
    return result


def _json_list(value: str, label: str) -> list[Any]:
    result = json.loads(value or "[]")
    if not isinstance(result, list):
        raise ValueError(f"{label} must be a JSON array")
    return result


def _value(item: dict[str, Any], *names: str, default: Any = None) -> Any:
    for name in names:
        if name in item:
            return item[name]
    return default


def _set_editor_property(obj: Any, name: str, value: Any) -> None:
    """Set a reflected property while accepting the JSON spelling used by callers."""
    try:
        obj.set_editor_property(name, value)
    except Exception:
        # A malformed optional field should be reported by the caller.  This
        # fallback handles UE bindings that expose a Name as a string property.
        obj.set_editor_property(name, unreal.Name(str(value)))


def _montage_info(montage_path: str) -> dict[str, Any]:
    try:
        info = unreal.AnimMontageService.get_montage_info(montage_path)
        return {
            "duration": float(info.get_editor_property("duration")),
            "sections": int(info.get_editor_property("section_count")),
            "notifies": int(info.get_editor_property("notify_count")),
        }
    except Exception:
        montage = unreal.load_asset(montage_path)
        return {"duration": float(montage.get_editor_property("sequence_length")) if montage else 0.0}


def _add_combo_notify(montage_path: str, notify_kind: str, start: float, duration: float,
                      combo_id: str, window_frames: int, trace_profile: str = "Combat") -> bool:
    notify_class = _NOTIFY_CLASSES[notify_kind]
    index = unreal.AnimMontageService.add_notify_state(
        montage_path, notify_class, max(0.0, float(start)), max(0.01, float(duration)),
        f"ANS_{'ComboInputWindow' if notify_kind == 'input' else 'EarlyMoveCancel' if notify_kind == 'move_cancel' else 'HitTraceWindow'}",
    )
    if int(index) < 0:
        return False
    # The service intentionally keeps notify object construction small.  The
    # traversal reflection bridge sets our BlueprintReadWrite payload fields.
    if hasattr(unreal, "AnimLocoTraversalLibrary"):
        props = {"ComboId": combo_id, "WindowFrames": int(window_frames)}
        if notify_kind == "hit_trace":
            props["TraceProfile"] = trace_profile
        try:
            raw = unreal.AnimLocoTraversalLibrary.set_traversal_notify_properties(
                montage_path, int(index), json.dumps(props)
            )
            return bool(json.loads(raw).get("ok", False))
        except Exception:
            return True
    return True


def _ensure_component(character_path: str, combo_data: Any) -> dict[str, Any]:
    if not character_path:
        return {"character": None, "wired": False, "warning": "character path not provided"}
    bp = unreal.load_asset(character_path)
    if not bp:
        return {"character": character_path, "wired": False, "warning": "character asset not found"}
    if not hasattr(unreal, "SubobjectDataSubsystem") or not hasattr(unreal, "AnimBuildCombatComboComponent"):
        return {"character": character_path, "wired": False, "warning": "SubobjectDataSubsystem or combo component unavailable"}
    sds = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem)
    handles = sds.k2_gather_subobject_data_for_blueprint(bp)
    component = None
    for handle in handles:
        obj = unreal.SubobjectDataBlueprintFunctionLibrary.get_object(
            unreal.SubobjectDataBlueprintFunctionLibrary.get_data(handle)
        )
        if isinstance(obj, unreal.AnimBuildCombatComboComponent):
            component = obj
            break
    if component is None and handles:
        params = unreal.AddNewSubobjectParams(
            parent_handle=handles[0], new_class=unreal.AnimBuildCombatComboComponent, blueprint_context=bp
        )
        handle, failure = sds.add_new_subobject(params)
        if failure and str(failure):
            return {"character": character_path, "wired": False, "warning": str(failure)}
        sds.rename_subobject(handle, unreal.Text("BPC_CombatComboManager"))
        component = unreal.SubobjectDataBlueprintFunctionLibrary.get_object(
            unreal.SubobjectDataBlueprintFunctionLibrary.get_data(handle)
        )
    if component is None:
        return {"character": character_path, "wired": False, "warning": "no Blueprint root subobject"}
    component.set_editor_property("combo_data", combo_data)
    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    unreal.EditorAssetLibrary.save_asset(character_path, only_if_is_dirty=False)
    return {"character": character_path, "wired": True, "component": "BPC_CombatComboManager"}


@unreal.uclass()
class AnimLocoCombatComboTools(unreal.ToolsetDefinition):
    """Author combo data, montage sections, notify windows, and runtime wiring."""

    @toolset_registry.tool_call
    @staticmethod
    def ensure_combat_animgraph_slots(
        anim_bp_path: str,
        fullbody_slot: str = "FullBodyCombatSlot",
        upperbody_slot: str = "UpperBodyCombatSlot",
        spine_bone: str = "spine_01",
        dry_run: bool = True,
        allowed_roots: list[str] | None = None,
    ) -> str:
        """Ensure full-body and mesh-space upper-body slot nodes exist in AnimGraph."""
        if not anim_bp_path.startswith("/Game/"):
            return envelope(f"{_TOOL_PREFIX}.ensure_combat_animgraph_slots", {"error": "anim_bp_path must be a /Game path"}, ok=False)
        graph = "AnimGraph"
        nodes = [
            {"id": "FullBodyCombatSlot", "class": "/Script/AnimGraph.AnimGraphNode_Slot", "x": 760, "y": 40},
            {"id": "UpperBodyCombatSlot", "class": "/Script/AnimGraph.AnimGraphNode_Slot", "x": 940, "y": 40},
            {"id": "CombatLayeredBoneBlend", "class": "/Script/AnimGraph.AnimGraphNode_LayeredBoneBlend", "x": 1120, "y": 40},
        ]
        data = {
            "anim_blueprint": anim_bp_path,
            "graph": graph,
            "fullbody_slot": fullbody_slot,
            "upperbody_slot": upperbody_slot,
            "spine_bone": spine_bone,
            "nodes_requested": [n["id"] for n in nodes],
            "pose_order": "RootOffset->CombatSlots->StrideWarping->OrientationWarping->FootPlacement->LegIK",
            "pose_history_required": True,
            "foot_ik_curve": "Disable_FootIK",
        }
        target = anim_bp_path
        try:
            request = json.dumps({
                "blueprint": anim_bp_path,
                "graph": graph,
                "nodes": nodes,
                "links": [],
                "dry_run": bool(dry_run),
                "target_path": anim_bp_path,
                "allowed_roots": allowed_roots or _DEFAULT_ROOTS,
            })
            native = json.loads(unreal.AnimLocoGaspCoreLibrary.create_anim_graph_node(request))
            data["native_result"] = native
            if not native.get("ok", False):
                return envelope(f"{_TOOL_PREFIX}.ensure_combat_animgraph_slots", {**data, "error": native.get("error", "native graph authoring failed")}, ok=False, asset=target)
            if not dry_run:
                for node_id, slot_name in (("FullBodyCombatSlot", fullbody_slot), ("UpperBodyCombatSlot", upperbody_slot)):
                    set_raw = unreal.AnimLocoGaspCoreLibrary.set_anim_node_properties(json.dumps({
                        "blueprint": anim_bp_path, "graph": graph, "node_id": node_id,
                        "properties": {"SlotName": slot_name}, "target_path": anim_bp_path,
                        "dry_run": False, "allowed_roots": allowed_roots or _DEFAULT_ROOTS,
                    }))
                    if not json.loads(set_raw).get("ok", False):
                        data.setdefault("warnings", []).append(f"could not set SlotName on {node_id}")
                set_raw = unreal.AnimLocoGaspCoreLibrary.set_anim_node_properties(json.dumps({
                    "blueprint": anim_bp_path, "graph": graph, "node_id": "CombatLayeredBoneBlend",
                    "properties": {"LayerSetup": f"((BranchFilter=(BoneName=\"{spine_bone}\",BlendDepth=0)))"},
                    "target_path": anim_bp_path, "dry_run": False, "allowed_roots": allowed_roots or _DEFAULT_ROOTS,
                }))
                if not json.loads(set_raw).get("ok", False):
                    data.setdefault("warnings", []).append("could not set upper-body spine branch")
                unreal.BlueprintEditorLibrary.compile_blueprint(unreal.load_asset(anim_bp_path))
            return envelope(f"{_TOOL_PREFIX}.ensure_combat_animgraph_slots", data, ok=True, asset=target,
                            guard=native.get("guard"))
        except Exception as exc:
            return envelope(f"{_TOOL_PREFIX}.ensure_combat_animgraph_slots", {**data, "error": str(exc)}, ok=False, asset=target)

    @toolset_registry.tool_call
    @staticmethod
    def build_combat_combo_assets(
        combo_spec_json: str,
        output_folder: str,
        dry_run: bool = True,
        allowed_roots: list[str] | None = None,
    ) -> str:
        """Build combo montages, sections, notify windows, data, and character component wiring."""
        try:
            parsed_spec = json.loads(combo_spec_json or "{}")
            spec = {"combos": parsed_spec} if isinstance(parsed_spec, list) else _json_object(combo_spec_json, "combo_spec_json")
            combos = spec.get("combos", spec.get("entries", spec.get("attacks", spec.get("montages", []))))
            if not isinstance(combos, list) or not combos:
                raise ValueError("combo_spec_json.combos must be a non-empty array")
        except (ValueError, json.JSONDecodeError) as exc:
            return envelope(f"{_TOOL_PREFIX}.build_combat_combo_assets", {"error": str(exc)}, ok=False)
        target = f"{output_folder.rstrip('/')}/DA_CombatComboData"
        created: list[dict[str, Any]] = []
        component_result: dict[str, Any] = {}
        with guarded_write(f"{_TOOL_PREFIX}.build_combat_combo_assets", allowed_roots, dry_run, target) as guard:
            data_asset = None
            if not dry_run:
                factory = unreal.DataAssetFactory()
                data_asset = unreal.load_asset(target) if unreal.EditorAssetLibrary.does_asset_exist(target) else unreal.AssetToolsHelpers.get_asset_tools().create_asset(
                    "DA_CombatComboData", output_folder, unreal.AnimBuildCombatComboData, factory
                )
                if not data_asset:
                    guard["force_rollback"] = True
                    return envelope(f"{_TOOL_PREFIX}.build_combat_combo_assets", {"error": f"could not create {target}"}, ok=False)
            rows = []
            for index, entry in enumerate(combos):
                if not isinstance(entry, dict):
                    guard["force_rollback"] = True
                    return envelope(f"{_TOOL_PREFIX}.build_combat_combo_assets", {"error": f"combo entry {index} is not an object"}, ok=False)
                combo_id = str(_value(entry, "combo_id", "ComboId", default=f"Combo{index + 1}"))
                montage_path = str(_value(entry, "montage", "Montage", default="") or "")
                animation_path = str(_value(entry, "animation", "anim", "AnimSequence", default="") or "")
                if not dry_run and not montage_path and animation_path:
                    montage_name = f"AM_{combo_id}"
                    montage_path = unreal.AnimMontageService.create_montage_from_animation(animation_path, output_folder, montage_name)
                duration = float(_value(entry, "duration", default=0.0) or 0.0)
                if montage_path and not dry_run:
                    info = _montage_info(montage_path)
                    duration = duration or info.get("duration", 0.0)
                    section_name = str(_value(entry, "section", "montage_section", default=combo_id))
                    unreal.AnimMontageService.add_section(montage_path, section_name, 0.0)
                    input_start = float(_value(entry, "input_window_start", default=max(0.0, duration * 0.5)) or 0.0)
                    input_duration = float(_value(entry, "input_window_duration", default=max(0.01, duration * 0.2)) or 0.01)
                    move_start = float(_value(entry, "move_cancel_start", default=max(0.0, duration * 0.75)) or 0.0)
                    move_duration = float(_value(entry, "move_cancel_duration", default=max(0.01, duration * 0.15)) or 0.01)
                    hit_start = float(_value(entry, "hit_trace_start", default=max(0.0, duration * 0.25)) or 0.0)
                    hit_duration = float(_value(entry, "hit_trace_duration", default=max(0.01, duration * 0.2)) or 0.01)
                    _add_combo_notify(montage_path, "input", input_start, input_duration, combo_id, int(_value(entry, "input_pre_buffer_window_frames", "InputPreBufferWindowFrames", default=0) or 0))
                    _add_combo_notify(montage_path, "move_cancel", move_start, move_duration, combo_id, int(_value(entry, "early_move_cancel_window_frames", "EarlyMoveCancelWindowFrames", default=0) or 0))
                    _add_combo_notify(montage_path, "hit_trace", hit_start, hit_duration, combo_id, int(_value(entry, "hit_trace_window_frames", "HitTraceWindowFrames", default=0) or 0), str(_value(entry, "trace_profile", default="Combat")))
                    unreal.EditorAssetLibrary.save_asset(montage_path, only_if_is_dirty=False)
                row = {
                    "combo_id": combo_id,
                    "next_light": str(_value(entry, "next_light", "NextLight", default="") or ""),
                    "next_heavy": str(_value(entry, "next_heavy", "NextHeavy", default="") or ""),
                    "input_pre_buffer_window_frames": int(_value(entry, "input_pre_buffer_window_frames", "InputPreBufferWindowFrames", default=0) or 0),
                    "early_move_cancel_window_frames": int(_value(entry, "early_move_cancel_window_frames", "EarlyMoveCancelWindowFrames", default=0) or 0),
                    "hit_trace_window_frames": int(_value(entry, "hit_trace_window_frames", "HitTraceWindowFrames", default=0) or 0),
                    "root_motion_scale": float(_value(entry, "root_motion_scale", "RootMotionScale", default=1.0) or 1.0),
                    "montage": montage_path,
                    "montage_section": str(_value(entry, "section", "montage_section", default=combo_id)),
                    "slot_name": str(_value(entry, "slot_name", "SlotName", default="FullBodyCombatSlot")),
                }
                rows.append(row)
                created.append({"combo_id": combo_id, "montage": montage_path, "duration": duration})
            # When several steps share one montage, make the authored table
            # executable through montage section links as well as the runtime
            # component's cross-montage playback path.
            if not dry_run:
                by_id = {row["combo_id"]: row for row in rows}
                for row in rows:
                    for next_id in (row["next_light"], row["next_heavy"]):
                        target_row = by_id.get(next_id)
                        if target_row and target_row["montage"] and target_row["montage"] == row["montage"]:
                            unreal.AnimMontageService.set_next_section(
                                row["montage"], row["montage_section"], target_row["montage_section"]
                            )
            if not dry_run:
                data_asset.set_editor_property("combos", [
                    _make_combo_row(row) for row in rows
                ])
                data_asset.set_editor_property("frames_per_second", int(spec.get("frames_per_second", 60)))
                initial = str(spec.get("initial_combo_id", rows[0]["combo_id"]))
                data_asset.set_editor_property("initial_combo_id", initial)
                unreal.EditorAssetLibrary.save_asset(target, only_if_is_dirty=False)
                component_result = _ensure_component(str(spec.get("character", "")), data_asset)
            else:
                component_result = {"wired": False, "planned": True}
        result = {"combo_data": target, "combos": created, "component": component_result, "dry_run": dry_run}
        return envelope(
            f"{_TOOL_PREFIX}.build_combat_combo_assets", result,
            ok=bool(guard["result"].get("ok", False)), asset=target, guard=guard["result"]
        )


def _make_combo_row(row: dict[str, Any]) -> Any:
    combo = unreal.AnimBuildComboSpec()
    for name in ("combo_id", "next_light", "next_heavy", "input_pre_buffer_window_frames",
                 "early_move_cancel_window_frames", "hit_trace_window_frames", "root_motion_scale",
                 "montage_section", "slot_name"):
        value = row[name]
        if name == "montage":
            continue
        _set_editor_property(combo, name, unreal.load_asset(value) if name == "montage" and value else value)
    if row.get("montage"):
        combo.set_editor_property("montage", unreal.load_asset(row["montage"]))
    return combo


__all__ = ["AnimLocoCombatComboTools"]
