"""T5b: native ALS-GASP overlay construction tools for Worker 05.

The toolset keeps the orchestration in Python and delegates editor-only asset and
graph operations to ``AnimLocoHybridOverlayLibrary``.  Every mutating entry point
uses the same guarded-write contract as the other AnimLoco toolsets.  Generated
assets are intentionally restricted to ``/Game/_AnimBuild/`` so a failed dry run
cannot dirty the supplied GASPALS pack.
"""
from __future__ import annotations

import json
from typing import Any

import toolset_registry
import unreal

from animloco.core import layering, profile_rig
from animloco.toolsets._helpers import envelope, guarded_write, get_ready_asset_registry
from animloco.toolsets.skeleton_assets_toolset import extract_single_skeleton


_DEFAULT_ROOTS = ["/Game/_AnimBuild/"]
_FLOAT = unreal.RawCurveTrackTypes.RCT_FLOAT
_WORLD = unreal.AnimPoseSpaces.WORLD


def _as_dict(value: Any, default: Any = None) -> Any:
    if value is None:
        return default
    if isinstance(value, (dict, list)):
        return value
    if isinstance(value, str):
        try:
            return json.loads(value)
        except (TypeError, ValueError):
            return default
    return default


def _roots(allowed_roots: list[str] | None) -> list[str]:
    roots = allowed_roots or _DEFAULT_ROOTS
    return [str(x).rstrip("/") + "/" for x in roots]


def _assert_write_path(path: str, allowed_roots: list[str] | None) -> None:
    if not path:
        raise ValueError("asset path is required")
    norm = str(path).replace("\\", "/")
    if not any(norm.startswith(root) for root in _roots(allowed_roots)):
        raise ValueError(f"refusing to write outside /Game/_AnimBuild/: {path}")


def _asset_path(folder_or_path: str, name: str) -> str:
    folder = str(folder_or_path or "").rstrip("/")
    return f"{folder}/{name}" if name else folder


def _bridge() -> Any:
    return getattr(unreal, "AnimLocoHybridOverlayLibrary", None)


def _bridge_call(names: tuple[str, ...], *args: Any) -> Any:
    bridge = _bridge()
    if bridge is None:
        return None
    for name in names:
        fn = getattr(bridge, name, None)
        if fn is None:
            continue
        try:
            return fn(*args)
        except TypeError:
            # Keep the Python layer tolerant of minor UE reflection signature
            # differences between 5.8 preview builds.
            continue
    return None


def _raw_json(value: Any) -> dict[str, Any]:
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, dict) else {"value": parsed}
        except (TypeError, ValueError):
            return {"raw": value}
    return value if isinstance(value, dict) else {"value": value}


def _profile(skeleton_path: str) -> tuple[dict[str, Any], dict[str, Any]]:
    raw = extract_single_skeleton(skeleton_path)
    return raw, profile_rig.profile_skeleton(raw)


def _pose_dict(pose: Any, bone_names: list[str]) -> dict[str, dict[str, list[float]]]:
    out: dict[str, dict[str, list[float]]] = {}
    for bone in bone_names:
        transform = unreal.AnimPoseExtensions.get_bone_pose(pose, bone, _WORLD)
        v, q = transform.translation, transform.rotation
        out[bone] = {
            "pos": [float(v.x), float(v.y), float(v.z)],
            "rot": [float(q.x), float(q.y), float(q.z), float(q.w)],
        }
    return out


def _curve_values(layout: dict[str, Any], inferred: dict[str, Any]) -> dict[str, float]:
    values: dict[str, float] = {}
    for part, weights in (inferred.get("parts") or {}).items():
        vals = list(weights) + [0.0, 0.0, 0.0]
        values[f"Layering_{part}"] = float(vals[0])
        values[f"Layering_{part}_Add"] = float(vals[1])
        values[f"Layering_{part}_LS"] = float(vals[2])
    for side, weight in (inferred.get("hands") or {}).items():
        values[f"Layering_Hand_{side}"] = float(weight)
    for side, weight in (inferred.get("hand_ik") or {}).items():
        values[f"Enable_HandIK_{side}"] = float(weight)
    # The native graph reads this curve for the spine rotation branch.  It is
    # enabled for an inferred overlay, matching the existing GASPALS convention.
    values.setdefault("Enable_SpineRotation", 1.0)
    # The method contract requires these values even if a profile omitted legs.
    values["Layering_Legs"] = 0.0
    values["Layering_Legs_Add"] = 1.0
    values["Layering_Legs_LS"] = 0.0
    values["Layering_Pelvis"] = 0.0
    values["Layering_Pelvis_Add"] = 1.0
    values["Layering_Pelvis_LS"] = 0.0
    return values


def _write_constant_curves(anim: Any, curves: dict[str, float]) -> int:
    frames = max(1, int(unreal.AnimationLibrary.get_num_frames(anim)))
    times = [float(unreal.AnimationLibrary.get_time_at_frame(anim, i)) for i in range(frames)]
    written = 0
    for name, value in curves.items():
        try:
            if unreal.AnimationLibrary.does_curve_exist(anim, name, _FLOAT):
                unreal.AnimationLibrary.remove_curve(anim, name, False)
            unreal.AnimationLibrary.add_curve(anim, name, _FLOAT, False)
            unreal.AnimationLibrary.add_float_curve_keys(anim, name, times, [float(value)] * len(times))
            written += 1
        except Exception:
            # Some UE builds expose curve APIs through the sequence object only.
            # A failed optional curve is reported to the caller rather than
            # silently changing the source animation.
            continue
    return written


def _node_class_names(bp: Any) -> list[str]:
    if not bp:
        return []
    try:
        return sorted({str(node.get_class().get_name()) for node in unreal.AnimBuildGraphLibrary.list_graph_nodes(bp)})
    except Exception:
        return []


@unreal.uclass()
class AnimLocoHybridOverlayTools(unreal.ToolsetDefinition):
    """Native-node overlay construction and curve baking for GASPALS Worker 05."""

    @toolset_registry.tool_call
    @staticmethod
    def create_child_anim_blueprint_and_override_assets(
        parent_abp_path: str,
        child_package_path: str,
        child_name: str,
        overrides_json: str = "{}",
        dry_run: bool = True,
        allowed_roots: list[str] | None = None,
    ) -> str:
        """Create a derived AnimBlueprint and round-trip ParentAssetOverrides."""
        child_path = _asset_path(child_package_path, child_name)
        try:
            _assert_write_path(child_path, allowed_roots)
            overrides = _as_dict(overrides_json, {}) or {}
            with guarded_write(
                "AnimLocoHybridOverlayTools.create_child_anim_blueprint_and_override_assets",
                _roots(allowed_roots),
                dry_run,
                child_path,
            ) as guard:
                raw = _bridge_call(
                    ("create_child_anim_blueprint", "create_child_anim_blueprint_and_set_overrides"),
                    parent_abp_path,
                    child_package_path,
                    child_name,
                    json.dumps(overrides, ensure_ascii=False),
                )
                if raw is None:
                    guard["force_rollback"] = True
                    return envelope(
                        "AnimLocoHybridOverlayTools.create_child_anim_blueprint_and_override_assets",
                        {"error": "AnimLocoHybridOverlayLibrary is unavailable"},
                        ok=False,
                    )
                data = _raw_json(raw)
            return envelope(
                "AnimLocoHybridOverlayTools.create_child_anim_blueprint_and_override_assets",
                {"child": child_path, "parent": parent_abp_path, "overrides": overrides, "bridge": data},
                ok=bool(guard["result"].get("ok", True)),
                asset=child_path,
                guard=guard["result"],
            )
        except Exception as exc:
            return envelope(
                "AnimLocoHybridOverlayTools.create_child_anim_blueprint_and_override_assets",
                {"error": str(exc), "child": child_path},
                ok=False,
                asset=child_path,
            )

    @toolset_registry.tool_call
    @staticmethod
    def dump_anim_blueprint_asset_overrides(abp_path: str) -> str:
        """Return ParentAssetOverrides and the generated class defaults for an AnimBlueprint."""
        try:
            raw = _bridge_call(("dump_anim_blueprint_asset_overrides", "get_anim_blueprint_asset_overrides"), abp_path)
            if raw is not None:
                return envelope(
                    "AnimLocoHybridOverlayTools.dump_anim_blueprint_asset_overrides",
                    _raw_json(raw),
                    asset=abp_path,
                )
            bp = unreal.load_asset(abp_path)
            if not bp:
                return envelope(
                    "AnimLocoHybridOverlayTools.dump_anim_blueprint_asset_overrides",
                    {"error": f"Could not load AnimBlueprint: {abp_path}"},
                    ok=False,
                    asset=abp_path,
                )
            result: dict[str, Any] = {"asset": abp_path, "class": str(bp.get_class().get_name())}
            for prop_name in ("parent_asset_overrides", "ParentAssetOverrides"):
                try:
                    result["parent_asset_overrides"] = str(bp.get_editor_property(prop_name))
                    break
                except Exception:
                    continue
            return envelope("AnimLocoHybridOverlayTools.dump_anim_blueprint_asset_overrides", result, asset=abp_path)
        except Exception as exc:
            return envelope(
                "AnimLocoHybridOverlayTools.dump_anim_blueprint_asset_overrides",
                {"error": str(exc)},
                ok=False,
                asset=abp_path,
            )

    @toolset_registry.tool_call
    @staticmethod
    def bake_inferred_layering_curves_to_copy(
        skeleton_path: str,
        source_anim_path: str,
        base_anim_path: str = "",
        output_folder: str = "/Game/_AnimBuild/W05_OverlayCurves",
        output_name: str = "",
        sample_time: float = 0.0,
        dry_run: bool = True,
        allowed_roots: list[str] | None = None,
    ) -> str:
        """Duplicate a curve-less overlay and bake geometrically inferred curves into every frame."""
        out_name = output_name or f"{str(source_anim_path).rsplit('/', 1)[-1].split('.')[0]}_W05_Native"
        out_path = _asset_path(output_folder, out_name)
        try:
            _assert_write_path(out_path, allowed_roots)
            source = unreal.load_asset(source_anim_path.split(".", 1)[0])
            if not isinstance(source, unreal.AnimSequence):
                raise ValueError(f"Not an AnimSequence: {source_anim_path}")
            base = unreal.load_asset((base_anim_path or source_anim_path).split(".", 1)[0])
            if not isinstance(base, unreal.AnimSequence):
                raise ValueError(f"Not an AnimSequence: {base_anim_path}")
            _, prof = _profile(skeleton_path)
            layout = layering.parts_from_profile(prof)
            opts = unreal.AnimPoseEvaluationOptions()
            opts.set_editor_property("extract_root_motion", False)
            opts.set_editor_property("incorporate_root_motion_into_pose", True)
            opts.set_editor_property("should_retarget", False)
            ov_pose = unreal.AnimPoseExtensions.get_anim_pose_at_time(source, float(sample_time), opts)
            bs_pose = unreal.AnimPoseExtensions.get_anim_pose_at_time(base, float(sample_time), opts)
            names = [str(x) for x in unreal.AnimPoseExtensions.get_bone_names(ov_pose)]
            inferred = layering.infer_defaults(layout, prof, _pose_dict(ov_pose, names), _pose_dict(bs_pose, names))
            curves = _curve_values(layout, inferred)
            with guarded_write(
                "AnimLocoHybridOverlayTools.bake_inferred_layering_curves_to_copy",
                _roots(allowed_roots),
                dry_run,
                out_path,
            ) as guard:
                if unreal.EditorAssetLibrary.does_asset_exist(out_path):
                    unreal.EditorAssetLibrary.delete_asset(out_path)
                copy = unreal.EditorAssetLibrary.duplicate_asset(source.get_path_name(), out_path)
                if not copy:
                    guard["force_rollback"] = True
                    return envelope(
                        "AnimLocoHybridOverlayTools.bake_inferred_layering_curves_to_copy",
                        {"error": f"Could not duplicate {source_anim_path} to {out_path}"},
                        ok=False,
                    )
                written = _write_constant_curves(copy, curves)
                unreal.EditorAssetLibrary.save_asset(out_path, only_if_is_dirty=False)
            return envelope(
                "AnimLocoHybridOverlayTools.bake_inferred_layering_curves_to_copy",
                {
                    "source": source_anim_path,
                    "copy": out_path,
                    "curves": curves,
                    "curve_count": written,
                    "inferred": inferred,
                    "leg_isolation": {"Layering_Legs": 0.0, "Layering_Pelvis": 0.0},
                },
                ok=bool(guard["result"].get("ok", True)),
                asset=out_path,
                guard=guard["result"],
            )
        except Exception as exc:
            return envelope(
                "AnimLocoHybridOverlayTools.bake_inferred_layering_curves_to_copy",
                {"error": str(exc), "source": source_anim_path, "copy": out_path},
                ok=False,
                asset=out_path,
            )

    @toolset_registry.tool_call
    @staticmethod
    def build_native_layer_blending_abp(
        skeleton_path: str,
        package_path: str,
        asset_name: str,
        profile_json: str = "",
        dry_run: bool = True,
        allowed_roots: list[str] | None = None,
    ) -> str:
        """Build a native-node LayerBlending AnimBlueprint from a geometric skeleton profile."""
        abp_path = _asset_path(package_path, asset_name)
        try:
            _assert_write_path(abp_path, allowed_roots)
            _, prof = _profile(skeleton_path)
            profile = _as_dict(profile_json, prof) or prof
            with guarded_write(
                "AnimLocoHybridOverlayTools.build_native_layer_blending_abp",
                _roots(allowed_roots),
                dry_run,
                abp_path,
            ) as guard:
                raw = _bridge_call(
                    ("build_native_layer_blending_abp", "create_native_layer_blending_graph"),
                    skeleton_path,
                    package_path,
                    asset_name,
                    json.dumps(profile, ensure_ascii=False),
                )
                if raw is None:
                    guard["force_rollback"] = True
                    return envelope(
                        "AnimLocoHybridOverlayTools.build_native_layer_blending_abp",
                        {"error": "AnimLocoHybridOverlayLibrary is unavailable"},
                        ok=False,
                    )
                data = _raw_json(raw)
                bp = unreal.load_asset(abp_path)
                classes = _node_class_names(bp)
                custom = [x for x in classes if "AnimBuildLayering" in x]
                if custom:
                    guard["force_rollback"] = True
                    return envelope(
                        "AnimLocoHybridOverlayTools.build_native_layer_blending_abp",
                        {"error": "custom layering node present", "node_classes": classes},
                        ok=False,
                    )
            return envelope(
                "AnimLocoHybridOverlayTools.build_native_layer_blending_abp",
                {"asset": abp_path, "profile": profile, "node_classes": classes, "bridge": data},
                ok=bool(guard["result"].get("ok", True)),
                asset=abp_path,
                guard=guard["result"],
            )
        except Exception as exc:
            return envelope(
                "AnimLocoHybridOverlayTools.build_native_layer_blending_abp",
                {"error": str(exc), "asset": abp_path},
                ok=False,
                asset=abp_path,
            )

    @toolset_registry.tool_call
    @staticmethod
    def build_overlay_pose_abp_from_set(
        parent_abp_path: str,
        package_path: str,
        asset_name: str,
        overlay_set_json: str = "{}",
        dry_run: bool = True,
        allowed_roots: list[str] | None = None,
    ) -> str:
        """Build an OverlayPose AnimBlueprint with native state and additive nodes."""
        abp_path = _asset_path(package_path, asset_name)
        try:
            _assert_write_path(abp_path, allowed_roots)
            overlay_set = _as_dict(overlay_set_json, {}) or {}
            with guarded_write(
                "AnimLocoHybridOverlayTools.build_overlay_pose_abp_from_set",
                _roots(allowed_roots),
                dry_run,
                abp_path,
            ) as guard:
                raw = _bridge_call(
                    ("build_overlay_pose_abp_from_set", "create_overlay_pose_anim_graph"),
                    parent_abp_path,
                    package_path,
                    asset_name,
                    json.dumps(overlay_set, ensure_ascii=False),
                )
                if raw is None:
                    guard["force_rollback"] = True
                    return envelope(
                        "AnimLocoHybridOverlayTools.build_overlay_pose_abp_from_set",
                        {"error": "AnimLocoHybridOverlayLibrary is unavailable"},
                        ok=False,
                    )
                data = _raw_json(raw)
                bp = unreal.load_asset(abp_path)
                classes = _node_class_names(bp)
                custom = [x for x in classes if "AnimBuildLayering" in x]
                if custom:
                    guard["force_rollback"] = True
                    return envelope(
                        "AnimLocoHybridOverlayTools.build_overlay_pose_abp_from_set",
                        {"error": "custom layering node present", "node_classes": classes},
                        ok=False,
                    )
            return envelope(
                "AnimLocoHybridOverlayTools.build_overlay_pose_abp_from_set",
                {
                    "asset": abp_path,
                    "parent": parent_abp_path,
                    "states": ["Relaxed", "Ready", "Aiming"],
                    "overlay_set": overlay_set,
                    "node_classes": classes,
                    "bridge": data,
                },
                ok=bool(guard["result"].get("ok", True)),
                asset=abp_path,
                guard=guard["result"],
            )
        except Exception as exc:
            return envelope(
                "AnimLocoHybridOverlayTools.build_overlay_pose_abp_from_set",
                {"error": str(exc), "asset": abp_path},
                ok=False,
                asset=abp_path,
            )


__all__ = ["AnimLocoHybridOverlayTools"]
