"""Project 04 in-editor verification for ALS-Refactored linked animation layers.

Run through ``tools/anim-build/run_editor.py`` against the 8014 MCP editor.  The
test keeps every real write below ``/Game/_AnimBuild/`` and deliberately probes
the write guard with an existing ``/ALS`` asset so an accidental host mutation
is reported as a failed assertion.
"""

import json
import os
from typing import Any, Callable

import unreal

from animloco.toolsets import (
    AnimLocoAnimGraphTools,
    AnimLocoLinkedLayerTools,
    AnimLocoProjectTools,
    AnimLocoVerifyTools,
)


WORK_ROOT = "/Game/_AnimBuild/W04_PureModularALS"
INTERFACE_PATH = f"{WORK_ROOT}/ALI_W04_Overlay"
MAIN_ABP = f"{WORK_ROOT}/ABP_W04_Main"
EXTERNAL_ABP = "/ALS/Character/AB_Als"


def _env(raw: str) -> dict[str, Any]:
    try:
        return json.loads(raw)
    except Exception as exc:
        return {"ok": False, "error": f"invalid JSON response: {exc}", "raw": str(raw)}


def _run(
    assertions: dict[str, dict[str, Any]],
    name: str,
    fn: Callable[[], Any],
    predicate: Callable[[dict[str, Any]], bool],
) -> dict[str, Any]:
    try:
        value = fn()
        result = _env(value) if isinstance(value, str) else value
    except Exception as exc:
        result = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    passed = False
    try:
        passed = bool(predicate(result))
    except Exception as exc:
        result = {"ok": False, "error": f"assertion error: {exc}", "result": result}
    assertions[name] = {"passed": passed, "detail": result}
    return result


def _rolled_back(result: dict[str, Any]) -> bool:
    guard = result.get("guard") or {}
    return bool(guard.get("rolled_back") or guard.get("dry_run"))


def run_all_checks() -> dict[str, Any]:
    assertions: dict[str, dict[str, Any]] = {}

    registered = _run(
        assertions,
        "linked_layer_toolset_registered",
        lambda: {"ok": unreal.ToolsetRegistry.is_toolset_class_registered(AnimLocoLinkedLayerTools)},
        lambda r: bool(r.get("ok")),
    )

    signatures = json.dumps(
        [
            {"name": name, "pose_input": "BasePose", "output_pose_name": "OutputPose"}
            for name in ("Overlay", "Grounded", "InAir", "Layering")
        ]
    )
    dry_interface = _run(
        assertions,
        "create_interface_dry_run_rolls_back",
        lambda: AnimLocoLinkedLayerTools.create_anim_layer_interface(
            WORK_ROOT, "ALI_W04_Overlay", signatures, True
        ),
        lambda r: bool(r.get("ok")) and _rolled_back(r),
    )

    real_interface = _run(
        assertions,
        "create_interface_commits_under_animbuild",
        lambda: AnimLocoLinkedLayerTools.create_anim_layer_interface(
            WORK_ROOT, "ALI_W04_Overlay", signatures, False
        ),
        lambda r: bool(r.get("ok")) and INTERFACE_PATH in json.dumps(r),
    )

    _run(
        assertions,
        "gameplay_tags_query_als_namespace",
        lambda: AnimLocoLinkedLayerTools.list_gameplay_tags("Als."),
        lambda r: bool(r.get("ok")) and any(
            str(tag).startswith("Als.")
            for tag in (r.get("data") or {}).get("tags", [])
        ),
    )

    # Existing ALS assets are intentionally outside the permitted write root.
    # These calls must be rejected before touching the host package.
    _run(
        assertions,
        "external_interface_implementation_blocked",
        lambda: AnimLocoLinkedLayerTools.implement_anim_layer_interface(
            EXTERNAL_ABP, INTERFACE_PATH, False
        ),
        lambda r: not bool(r.get("ok")) and bool((r.get("guard") or {}).get("violations")),
    )
    _run(
        assertions,
        "external_linked_node_write_blocked",
        lambda: AnimLocoLinkedLayerTools.add_and_bind_linked_anim_node(
            EXTERNAL_ABP,
            "AnimGraph",
            "layer",
            INTERFACE_PATH,
            "Overlay",
            "",
            "{}",
            False,
            True,
        ),
        lambda r: not bool(r.get("ok")) and bool((r.get("guard") or {}).get("violations")),
    )
    _run(
        assertions,
        "external_gameplay_tag_pin_write_blocked",
        lambda: AnimLocoLinkedLayerTools.configure_gameplay_tag_pins(
            EXTERNAL_ABP, "AnimGraph", "MissingNode", json.dumps({"WeaponTag": "Als.Weapon.Rifle"}), True
        ),
        lambda r: not bool(r.get("ok")) and bool((r.get("guard") or {}).get("violations")),
    )

    # Generic DataAsset creation exercises recursive property conversion without
    # depending on a project-specific ALS class.  The dry-run is always safe.
    _run(
        assertions,
        "data_asset_dry_run_rolls_back",
        lambda: AnimLocoLinkedLayerTools.create_or_update_data_asset(
            WORK_ROOT,
            "DA_W04_LinkedLayerConfig",
            "/Script/Engine.DataAsset",
            json.dumps({"AssetLabel": "W04 Linked Layers"}),
            True,
        ),
        lambda r: bool(r.get("ok")) and _rolled_back(r),
    )

    if real_interface.get("ok"):
        _run(
            assertions,
            "interface_compiles",
            lambda: AnimLocoVerifyTools.compile_and_report([INTERFACE_PATH]),
            lambda r: bool(r.get("ok")) and str((r.get("data") or {}).get("verdict", "")).upper() in {"DONE", "OK"},
        )

    _run(
        assertions,
        "main_cross_blueprint_pose_trace",
        lambda: AnimLocoAnimGraphTools.trace_pose_path(MAIN_ABP, "AnimGraph"),
        lambda r: bool(r.get("ok")) and EXTERNAL_ABP not in json.dumps(r)
        and any("ABP_W04_Default" in str(path) for path in (r.get("data") or {}).get("penetrated_linked_abps", [])),
    )
    required_assets = [
        INTERFACE_PATH,
        *(f"{WORK_ROOT}/ABP_W04_{name}" for name in ("Default", "Rifle", "Box", "Torch", "Grounded", "InAir", "Layering", "Main")),
        f"{WORK_ROOT}/BP_W04_ModularChar",
        f"{WORK_ROOT}/L_W04_PureModularALS",
    ]
    _run(
        assertions,
        "w04_fixture_assets_exist",
        lambda: {"ok": all(unreal.EditorAssetLibrary.does_asset_exist(path) for path in required_assets)},
        lambda r: bool(r.get("ok")),
    )
    dirty = _run(
        assertions,
        "no_dirty_packages_outside_animbuild",
        lambda: AnimLocoProjectTools.audit_dirty_packages(),
        lambda r: bool(r.get("ok")),
    )
    dirty_data = dirty.get("data") or {}
    if isinstance(dirty_data, dict):
        outside = dirty_data.get("outside_allowed_root") or dirty_data.get("dirty_outside") or []
    else:
        outside = []
    assertions["no_dirty_packages_outside_animbuild"]["passed"] = (
        assertions["no_dirty_packages_outside_animbuild"]["passed"] and not outside
    )

    results = {
        "project": "04",
        "port": int(os.environ.get("ANIM_BUILD_MCP_PORT", "8014")),
        "assertions": assertions,
        "all_passed": all(item["passed"] for item in assertions.values()),
        "passed_count": sum(item["passed"] for item in assertions.values()),
        "total_count": len(assertions),
    }
    print("ANIMLOCO_TEST_RESULTS_JSON:" + json.dumps(results, ensure_ascii=False))
    return results


if __name__ == "__main__":
    run_all_checks()
