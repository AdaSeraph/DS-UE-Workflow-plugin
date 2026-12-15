"""Project 05 GASPALS HybridOverlay in-editor verification suite."""

import json
import os
import subprocess
import time
from pathlib import Path
from typing import Any

import unreal

from animloco.toolsets import AnimLocoHybridOverlayTools
from animloco.toolsets import AnimLocoLayeringTools, AnimLocoVerifyTools

ROOT = "/Game/_AnimBuild/"
OUT_ROOT = "/Game/_AnimBuild/W05_PureNativeGASPALS/"
LOCK_PATH = r"D:\AnmationBP\_distill\.locks\ubt_compile.lock"
BUILD_BAT = r"D:\UE_5.8\Engine\Build\BatchFiles\Build.bat"
HOST_PROJECT = r"D:\AnmationBP\GASPALS\GASPALS.uproject"


def _json_call(fn, *args, **kwargs) -> dict[str, Any]:
    try:
        result = fn(*args, **kwargs)
        return result if isinstance(result, dict) else json.loads(str(result))
    except Exception as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


def _asset_paths(class_name: str, root: str = "/GASPALS") -> list[str]:
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    if ar.is_loading_assets():
        ar.wait_for_completion()
    return sorted(
        str(ad.package_name)
        for ad in ar.get_assets_by_path(root, True)
        if str(ad.asset_class_path.asset_name) == class_name
    )


def _first_asset(class_name: str, tokens: tuple[str, ...]) -> str:
    paths = _asset_paths(class_name)
    for path in paths:
        if all(token.lower() in path.lower() for token in tokens):
            return path
    return paths[0] if paths else ""


def _node_classes(asset_path: str) -> list[str]:
    asset = unreal.load_asset(asset_path)
    if not asset:
        return []
    try:
        return [str(node.get_class().get_name()) for node in unreal.AnimBuildGraphLibrary.list_graph_nodes(asset)]
    except Exception:
        return []


def _dirty_outside_root() -> list[str]:
    return [
        str(package)
        for package in unreal.AnimLocoGuardLibrary.get_dirty_packages()
        if not str(package).startswith(ROOT)
    ]


def acquire_compile_lock(path: str = LOCK_PATH, timeout_seconds: int = 45 * 60):
    """Acquire the shared Windows one-byte lock for a Build.bat invocation."""
    import msvcrt

    lock_file = Path(path)
    lock_file.parent.mkdir(parents=True, exist_ok=True)
    handle = open(lock_file, "a+b")
    handle.seek(0)
    handle.write(b"0")
    handle.flush()
    deadline = time.monotonic() + timeout_seconds
    while True:
        try:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            return handle
        except OSError:
            if time.monotonic() >= deadline:
                handle.close()
                raise TimeoutError(f"timed out waiting for {path}")
            time.sleep(10)


def run_locked_build(
    target: str = "GASPALSEditor",
    project: str = HOST_PROJECT,
    build_bat: str = BUILD_BAT,
    max_retries: int = 12,
) -> dict[str, Any]:
    """Run the module-scoped build with retry-on-occupancy and always release the lock."""
    import msvcrt

    command = [
        build_bat, target, "Win64", "Development", f"-Project={project}",
        "-Module=AnimBuildRuntime", "-Module=AnimBuildEditor",
        "-WaitMutex", "-NoHotReloadFromIDE",
    ]
    last: dict[str, Any] = {}
    for attempt in range(max_retries):
        lock = acquire_compile_lock()
        try:
            result = subprocess.run(command, text=True, capture_output=True)
            last = {
                "attempt": attempt + 1,
                "returncode": result.returncode,
                "stdout": result.stdout[-4000:],
                "stderr": result.stderr[-4000:],
            }
            occupied = any(
                marker in (result.stdout + result.stderr).lower()
                for marker in ("mutex", "lnk1104", "being used by another process", "ubaserver")
            )
            if result.returncode == 0 or not occupied:
                return last
            time.sleep(10)
        finally:
            try:
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
            finally:
                lock.close()
    return last


def run_all_checks() -> dict[str, Any]:
    results: dict[str, Any] = {}
    assertions: dict[str, dict[str, Any]] = {}

    def check(name: str, condition: bool, detail: Any = None) -> None:
        assertions[name] = {"passed": bool(condition), "detail": detail}

    try:
        registered = bool(unreal.ToolsetRegistry.is_toolset_class_registered(AnimLocoHybridOverlayTools))
    except Exception as exc:
        registered = False
        results["registry_error"] = str(exc)
    check("hybrid_overlay_toolset_registered", registered)

    illegal = _json_call(
        AnimLocoHybridOverlayTools.create_child_anim_blueprint_and_override_assets,
        "/GASPALS/OverlaySystem/ABP_OverlayPose_Base",
        "/Engine/Transient",
        "W05_Illegal",
        "{}",
        False,
    )
    check("write_guard_rejects_non_animbuild_root", not illegal.get("ok", False), illegal)

    parent = _first_asset("AnimBlueprint", ("ABP_OverlayPose_Base",))
    skeleton = _first_asset("Skeleton", ("UEFN_Mannequin",))
    source_anim = _first_asset("AnimSequence", ("Pose_",))
    base_anim = _first_asset("AnimSequence", ("Base",))
    results["inputs"] = {
        "parent": parent, "skeleton": skeleton,
        "source_anim": source_anim, "base_anim": base_anim,
    }

    dry_run_path = f"{OUT_ROOT}DryRun/ABP_W05_DryRun"
    dry_run = _json_call(
        AnimLocoHybridOverlayTools.create_child_anim_blueprint_and_override_assets,
        parent, f"{OUT_ROOT}DryRun", "ABP_W05_DryRun", "{}", True,
    )
    dry_guard = dry_run.get("guard") or {}
    check(
        "dry_run_rolls_back_without_asset",
        dry_run.get("ok", False)
        and dry_guard.get("dry_run", False)
        and dry_guard.get("rolled_back", False)
        and not unreal.EditorAssetLibrary.does_asset_exist(dry_run_path),
        dry_run,
    )

    child = _json_call(
        AnimLocoHybridOverlayTools.create_child_anim_blueprint_and_override_assets,
        parent, OUT_ROOT, "ABP_W05_OverlayChild", "{}", False,
    )
    child_path = str(child.get("asset") or (child.get("data") or {}).get("asset") or "")
    check("child_anim_blueprint_created", child.get("ok", False) and child_path.startswith(OUT_ROOT), child)

    overrides = _json_call(AnimLocoHybridOverlayTools.dump_anim_blueprint_asset_overrides, child_path)
    check("asset_overrides_roundtrip_readable", overrides.get("ok", False), overrides)

    baked = _json_call(
        AnimLocoHybridOverlayTools.bake_inferred_layering_curves_to_copy,
        skeleton, source_anim, base_anim or source_anim,
        f"{OUT_ROOT}Baked", "W05_NoCurve", 0.0, False,
    )
    baked_path = str(baked.get("asset") or (baked.get("data") or {}).get("asset") or "")
    leg_check = _json_call(AnimLocoLayeringTools.check_leg_isolation, [baked_path] if baked_path else [])
    check(
        "curve_bake_forces_leg_and_pelvis_isolation",
        baked.get("ok", False) and leg_check.get("ok", False)
        and (leg_check.get("data") or {}).get("verdict") == "DONE",
        {"bake": baked, "leg_check": leg_check},
    )

    native = _json_call(
        AnimLocoHybridOverlayTools.build_native_layer_blending_abp,
        skeleton, OUT_ROOT, "ABP_W05_LayerBlending", "", False,
    )
    native_path = str(native.get("asset") or (native.get("data") or {}).get("asset") or "")
    native_classes = _node_classes(native_path)
    custom_nodes = [name for name in native_classes if "AnimBuildLayering" in name]
    check(
        "native_layering_graph_has_no_custom_layering_node",
        native.get("ok", False) and not custom_nodes,
        {"asset": native_path, "node_classes": native_classes, "custom_nodes": custom_nodes},
    )

    overlay = _json_call(
        AnimLocoHybridOverlayTools.build_overlay_pose_abp_from_set,
        parent, OUT_ROOT, "ABP_W05_OverlayPose",
        json.dumps({"states": ["Relaxed", "Ready", "Aiming"]}), False,
    )
    overlay_path = str(overlay.get("asset") or (overlay.get("data") or {}).get("asset") or "")
    overlay_classes = _node_classes(overlay_path)
    check(
        "overlay_pose_abp_contains_native_nodes",
        overlay.get("ok", False)
        and any("StateMachine" in name or "ApplyMeshSpaceAdditive" in name for name in overlay_classes)
        and not any("AnimBuildLayering" in name for name in overlay_classes),
        {"asset": overlay_path, "node_classes": overlay_classes},
    )

    compile_paths = [path for path in (child_path, native_path, overlay_path) if path]
    compile_report = _json_call(AnimLocoVerifyTools.compile_and_report, compile_paths)
    reports = (compile_report.get("data") or {}).get("reports") or []
    check(
        "w05_assets_compile_cleanly",
        bool(compile_paths) and compile_report.get("ok", False)
        and all(report.get("ok", False) for report in reports),
        compile_report,
    )
    dirty = _dirty_outside_root()
    check("zero_dirty_packages_outside_animbuild", not dirty, dirty)

    negative_fn = getattr(AnimLocoHybridOverlayTools, "verify_overlay_switch", None)
    if negative_fn:
        negative = _json_call(negative_fn, "Box", "Rifle", True)
        negative_pass = (negative.get("data") or {}).get("verdict") == "FAIL"
    else:
        # Existing layering judge is intentionally fed a Box segment with no Rifle samples.
        # A healthy negative path must report FAIL instead of accepting the mismatched state.
        try:
            from animloco.core import judge_layering
            negative_ok, observations = judge_layering.judge(
                [],
                {"pelvis_height": 90.0, "chains": []},
                {"name": "Box", "layout": {"parts": [], "hands": [], "hand_ik": [], "aim_bones": []}},
                [(0.0, 1.0, {"name": "Box", "pose": {}, "layout": {"parts": [], "hands": [], "hand_ik": [], "aim_bones": []}})],
                0.0,
                (0.0, 1.0),
            )
            negative = {"ok": negative_ok, "observations": observations, "verdict": "DONE" if negative_ok else "FAIL"}
            negative_pass = not negative_ok and any("FAIL" in str(item) for item in observations)
        except Exception as exc:
            negative = {"ok": False, "error": str(exc)}
            negative_pass = False
    check("negative_box_mismatch_returns_fail", negative_pass, negative)

    results["assertions"] = assertions
    results["all_passed"] = all(item["passed"] for item in assertions.values())
    results["passed_count"] = sum(item["passed"] for item in assertions.values())
    results["total_count"] = len(assertions)
    print("ANIMLOCO_W05_RESULTS_JSON:" + json.dumps(results, ensure_ascii=False))
    return results


if __name__ == "__main__":
    run_all_checks()
