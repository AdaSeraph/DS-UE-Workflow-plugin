"""Clean-room material, raw FBX batch I/O, synthetic skeleton/sequence, retarget, and PhysicsAsset MCP tools."""
from __future__ import annotations

import json
from typing import Any, Mapping

try:
    import toolset_registry  # type: ignore
except ImportError:  # pragma: no cover - offline stub support
    class _ShimRegistry:
        @staticmethod
        def tool_call(fn):
            return fn

    toolset_registry = _ShimRegistry()  # type: ignore

try:
    import unreal  # type: ignore
except ImportError:  # pragma: no cover - offline stub support
    unreal = None  # type: ignore

try:
    from animloco.toolsets._helpers import envelope, guarded_write
except ImportError:  # pragma: no cover - offline direct import fallback
    from contextlib import contextmanager

    def envelope(tool: str, data: Any, ok: bool = True, asset: str = "", detail: str = "summary",
                 warnings: list[str] | None = None, guard: dict[str, Any] | None = None,
                 errors: list[str] | None = None) -> str:
        payload: dict[str, Any] = {"ok": ok, "engine": "5.8", "engine_version": "5.8", "tool": tool, "detail": detail, "data": data}
        if asset:
            payload["asset"] = asset
        if warnings:
            payload["warnings"] = warnings
        if errors:
            payload["errors"] = errors
        if guard is not None:
            payload["guard"] = guard
        return json.dumps(payload, ensure_ascii=False, indent=2)

    @contextmanager
    def guarded_write(tool: str, allowed_roots: list[str] | None = None, dry_run: bool = True, target_path: str = ""):
        yield {"force_rollback": False, "result": {"ok": True, "dry_run": bool(dry_run), "allowed_roots": allowed_roots or ["/Game/_AnimBuild/"], "target_path": target_path}}


DEFAULT_ALLOWED_ROOTS = ["/Game/_AnimBuild/"]


def _parse_json_obj(raw: str, label: str) -> dict[str, Any]:
    val = json.loads(raw or "{}")
    if not isinstance(val, dict):
        raise ValueError(f"{label} must decode to a JSON object")
    return val


def _infer_target_path(payload: Mapping[str, Any], explicit: str = "") -> str:
    if explicit and explicit.strip():
        return explicit.strip()
    for key in ("target_path", "target_asset_path", "asset_path", "destination_path", "dest_path", "output_root"):
        v = str(payload.get(key) or "").strip()
        if v.startswith("/Game/"):
            return v
    pkg = str(payload.get("package_path") or "").strip().rstrip("/")
    name = str(payload.get("asset_name") or "").strip()
    if pkg.startswith("/Game"):
        return f"{pkg}/{name}" if name else pkg
    items = payload.get("items") or payload.get("jobs") or payload.get("entries")
    if isinstance(items, list) and items and isinstance(items[0], Mapping):
        for key in ("dest_path", "destination_path", "target_path", "asset_path", "package_path"):
            v = str(items[0].get(key) or "").strip()
            if v.startswith("/Game/"):
                return v
    return ""


def _parse_library_json(tool: str, raw: Any, fallback_asset: str = "", guard_res: dict[str, Any] | None = None) -> str:
    try:
        parsed = json.loads(str(raw)) if isinstance(raw, str) else raw
    except json.JSONDecodeError:
        parsed = {"raw": str(raw)}
    if isinstance(parsed, dict):
        ok = bool(parsed.get("ok", True))
        data = parsed
    else:
        ok = bool(parsed)
        data = {"result": parsed}
    if guard_res is not None:
        ok = ok and bool(guard_res.get("ok", False))
    return envelope(tool, data, ok=ok, asset=fallback_asset, guard=guard_res)


class AnimLocoCleanRoomTools:
    """Generic clean-room asset authoring, FBX batch transfer, retargeting, and PhysicsAsset generation."""

    @toolset_registry.tool_call
    @staticmethod
    def create_clean_material(
        package_path: str,
        asset_name: str,
        base_color_rgba_json: str = "[0.6, 0.6, 0.6, 1.0]",
        roughness: float = 0.55,
        metallic: float = 0.0,
        opacity: float = 1.0,
        dry_run: bool = True,
        allowed_roots: list[str] | None = None,
    ) -> str:
        """Create a clean PBR material (with optional opacity) inside UE under allowed_roots."""
        target = f"{package_path.rstrip('/')}/{asset_name}"
        try:
            rgba = json.loads(base_color_rgba_json or "[0.6, 0.6, 0.6, 1.0]")
            if not isinstance(rgba, list) or len(rgba) not in (3, 4):
                raise ValueError("base_color_rgba_json must be a 3- or 4-element JSON float list")
            r, g, b = float(rgba[0]), float(rgba[1]), float(rgba[2])
            a = float(rgba[3]) if len(rgba) == 4 else 1.0
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            return envelope("AnimLocoCleanRoomTools.create_clean_material", {"error": str(exc)}, ok=False, asset=target)

        roots = allowed_roots or DEFAULT_ALLOWED_ROOTS
        color = unreal.LinearColor(r, g, b, a) if unreal is not None else (r, g, b, a)
        with guarded_write("AnimLocoCleanRoomTools.create_clean_material", roots, dry_run, target_path=target) as guard:
            raw = unreal.AnimLocoCleanRoomLibrary.create_clean_material(
                package_path, asset_name, color, float(roughness), float(metallic), float(opacity)
            )
        return _parse_library_json("AnimLocoCleanRoomTools.create_clean_material", raw, target, guard["result"])

    @toolset_registry.tool_call
    @staticmethod
    def create_synthetic_skeletal_asset(
        spec_json: str,
        target_path: str = "",
        dry_run: bool = True,
        allowed_roots: list[str] | None = None,
    ) -> str:
        """Create a synthetic USkeleton + USkeletalMesh from a JSON joint/mesh specification."""
        try:
            spec = _parse_json_obj(spec_json, "spec_json")
        except (ValueError, json.JSONDecodeError) as exc:
            return envelope("AnimLocoCleanRoomTools.create_synthetic_skeletal_asset", {"error": str(exc)}, ok=False, asset=target_path)
        target = _infer_target_path(spec, target_path)
        roots = allowed_roots or DEFAULT_ALLOWED_ROOTS
        with guarded_write("AnimLocoCleanRoomTools.create_synthetic_skeletal_asset", roots, dry_run, target_path=target) as guard:
            raw = unreal.AnimLocoCleanRoomLibrary.create_synthetic_skeletal_asset_from_json(spec_json)
        return _parse_library_json("AnimLocoCleanRoomTools.create_synthetic_skeletal_asset", raw, target, guard["result"])

    @toolset_registry.tool_call
    @staticmethod
    def create_or_update_anim_sequence(
        spec_json: str,
        target_path: str = "",
        dry_run: bool = True,
        allowed_roots: list[str] | None = None,
    ) -> str:
        """Create or update a procedural keyframed AnimSequence from a JSON track specification."""
        try:
            spec = _parse_json_obj(spec_json, "spec_json")
        except (ValueError, json.JSONDecodeError) as exc:
            return envelope("AnimLocoCleanRoomTools.create_or_update_anim_sequence", {"error": str(exc)}, ok=False, asset=target_path)
        target = _infer_target_path(spec, target_path)
        roots = allowed_roots or DEFAULT_ALLOWED_ROOTS
        with guarded_write("AnimLocoCleanRoomTools.create_or_update_anim_sequence", roots, dry_run, target_path=target) as guard:
            raw = unreal.AnimLocoCleanRoomLibrary.create_or_update_anim_sequence_from_json(spec_json)
        return _parse_library_json("AnimLocoCleanRoomTools.create_or_update_anim_sequence", raw, target, guard["result"])

    @toolset_registry.tool_call
    @staticmethod
    def import_raw_fbx_batch(
        batch_json: str,
        target_path: str = "",
        dry_run: bool = True,
        allowed_roots: list[str] | None = None,
    ) -> str:
        """Batch-import raw FBX meshes/animations into UE content folders (pass allowed_roots=['/Game/RawInputs/'] for raw intake)."""
        try:
            payload = _parse_json_obj(batch_json, "batch_json")
        except (ValueError, json.JSONDecodeError) as exc:
            return envelope("AnimLocoCleanRoomTools.import_raw_fbx_batch", {"error": str(exc)}, ok=False, asset=target_path)
        target = _infer_target_path(payload, target_path)
        roots = allowed_roots or DEFAULT_ALLOWED_ROOTS
        with guarded_write("AnimLocoCleanRoomTools.import_raw_fbx_batch", roots, dry_run, target_path=target) as guard:
            raw = unreal.AnimLocoCleanRoomLibrary.import_raw_fbx_batch(batch_json)
        return _parse_library_json("AnimLocoCleanRoomTools.import_raw_fbx_batch", raw, target, guard["result"])

    @toolset_registry.tool_call
    @staticmethod
    def export_fbx_batch(batch_json: str) -> str:
        """Read-only batch export of UE SkeletalMeshes / AnimSequences to raw FBX files on disk."""
        try:
            _parse_json_obj(batch_json, "batch_json")
        except (ValueError, json.JSONDecodeError) as exc:
            return envelope("AnimLocoCleanRoomTools.export_fbx_batch", {"error": str(exc)}, ok=False)
        raw = unreal.AnimLocoCleanRoomLibrary.export_fbx_batch(batch_json)
        return _parse_library_json("AnimLocoCleanRoomTools.export_fbx_batch", raw)

    @toolset_registry.tool_call
    @staticmethod
    def sanitize_raw_asset(
        asset_path: str,
        dry_run: bool = True,
        allowed_roots: list[str] | None = None,
    ) -> str:
        """Strip notifies/curves/modifier metadata from an imported raw AnimSequence or SkeletalMesh."""
        roots = allowed_roots or DEFAULT_ALLOWED_ROOTS
        with guarded_write("AnimLocoCleanRoomTools.sanitize_raw_asset", roots, dry_run, target_path=asset_path) as guard:
            raw = unreal.AnimLocoCleanRoomLibrary.sanitize_raw_asset(asset_path)
        return _parse_library_json("AnimLocoCleanRoomTools.sanitize_raw_asset", raw, asset_path, guard["result"])

    @toolset_registry.tool_call
    @staticmethod
    def save_asset_package(
        package_path: str,
        dry_run: bool = True,
        allowed_roots: list[str] | None = None,
    ) -> str:
        """Save a UE asset package explicitly under allowed_roots (write-guarded)."""
        roots = allowed_roots or DEFAULT_ALLOWED_ROOTS
        with guarded_write("AnimLocoCleanRoomTools.save_asset_package", roots, dry_run, target_path=package_path) as guard:
            saved = bool(unreal.AnimLocoCleanRoomLibrary.save_asset_package(package_path))
        ok = saved and bool(guard["result"].get("ok", False))
        return envelope("AnimLocoCleanRoomTools.save_asset_package", {"package_path": package_path, "saved": saved}, ok=ok, asset=package_path, guard=guard["result"])

    @toolset_registry.tool_call
    @staticmethod
    def retarget_anim_sequences_clean_room(
        request_json: str,
        target_path: str = "",
        dry_run: bool = True,
        allowed_roots: list[str] | None = None,
    ) -> str:
        """Create temporary clean-room IK rigs/retargeter, retarget AnimSequences, and clean up intermediates."""
        try:
            payload = _parse_json_obj(request_json, "request_json")
        except (ValueError, json.JSONDecodeError) as exc:
            return envelope("AnimLocoCleanRoomTools.retarget_anim_sequences_clean_room", {"error": str(exc)}, ok=False, asset=target_path)
        target = _infer_target_path(payload, target_path)
        roots = allowed_roots or DEFAULT_ALLOWED_ROOTS
        with guarded_write("AnimLocoCleanRoomTools.retarget_anim_sequences_clean_room", roots, dry_run, target_path=target) as guard:
            raw = unreal.AnimLocoCleanRoomLibrary.retarget_anim_sequences_clean_room(request_json)
        return _parse_library_json("AnimLocoCleanRoomTools.retarget_anim_sequences_clean_room", raw, target, guard["result"])

    @toolset_registry.tool_call
    @staticmethod
    def create_physics_asset(
        skeletal_mesh_path: str,
        target_asset_path: str,
        assign_to_mesh: bool = False,
        min_bone_size: float = 15.0,
        disable_collisions_by_default: bool = False,
        dry_run: bool = True,
        allowed_roots: list[str] | None = None,
    ) -> str:
        """Create and populate a clean native UPhysicsAsset with rigid bodies & constraints for a SkeletalMesh."""
        roots = allowed_roots or DEFAULT_ALLOWED_ROOTS
        with guarded_write("AnimLocoCleanRoomTools.create_physics_asset", roots, dry_run, target_path=target_asset_path) as guard:
            raw = unreal.AnimLocoCleanRoomLibrary.create_physics_asset(
                skeletal_mesh_path,
                target_asset_path,
                bool(assign_to_mesh),
                float(min_bone_size),
                bool(disable_collisions_by_default),
            )
        return _parse_library_json("AnimLocoCleanRoomTools.create_physics_asset", raw, target_asset_path, guard["result"])


__all__ = ["AnimLocoCleanRoomTools"]
