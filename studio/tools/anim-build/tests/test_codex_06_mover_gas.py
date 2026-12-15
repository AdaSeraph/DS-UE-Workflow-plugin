"""Project 06 checks for the reflection-only Mover + GAS AnimLoco toolset.

The file is runnable in plain CPython and through ``run_editor.py``. Plain
CPython performs source, registration, guard, and syntax checks. The editor
path adds a dry-run smoke test and verifies the generic compile/report and
dirty-package contracts when those APIs are available.
"""
from __future__ import annotations

import ast
import json
import py_compile
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
PLUGIN = ROOT / "tools" / "unreal-plugins" / "AnimLoco"
TOOLSET = PLUGIN / "Content" / "Python" / "animloco" / "toolsets" / "mover_gas_toolset.py"
TOOLSET_INIT = PLUGIN / "Content" / "Python" / "animloco" / "toolsets" / "__init__.py"
CPP_HEADER = PLUGIN / "Source" / "AnimBuildEditor" / "Public" / "AnimLocoMoverGasLibrary.h"
CPP_SOURCE = PLUGIN / "Source" / "AnimBuildEditor" / "Private" / "AnimLocoMoverGasLibrary.cpp"

FAILS: list[str] = []


def check(name: str, condition: bool, detail: object = None) -> None:
    if condition:
        print(f"PASS {name}")
    else:
        print(f"FAIL {name}   got: {detail!r}")
        FAILS.append(name)


def source_text(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def static_checks() -> None:
    py = source_text(TOOLSET)
    init = source_text(TOOLSET_INIT)
    header = source_text(CPP_HEADER)
    cpp = source_text(CPP_SOURCE)

    check("mover_gas_toolset_exists", TOOLSET.is_file(), str(TOOLSET))
    check("mover_gas_header_exists", CPP_HEADER.is_file(), str(CPP_HEADER))
    check("mover_gas_source_exists", CPP_SOURCE.is_file(), str(CPP_SOURCE))

    if py:
        try:
            tree = ast.parse(py, filename=str(TOOLSET))
            classes = [node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "AnimLocoMoverGasTools"]
            methods = {
                node.name
                for cls in classes
                for node in cls.body
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            }
            check("toolset_python_parses", True)
            check("toolset_class_name", bool(classes), [node.name for node in tree.body if isinstance(node, ast.ClassDef)])
            for method in (
                "configure_mover_component",
                "create_mover_mode_or_transition_blueprint",
                "create_gameplay_ability_blueprint",
                "spawn_latent_task_node",
            ):
                check(f"toolset_method_{method}", method in methods, sorted(methods))
            check("toolset_uses_guarded_write", "guarded_write" in py)
            check("toolset_defaults_dry_run", bool(re.search(r"dry_run\s*:\s*bool\s*=\s*True", py)))
            check("toolset_restricts_animbuild", "/Game/_AnimBuild/" in py)
            check("toolset_normalizes_gameplay_tags", "_gameplay_tag_text" in py)
            check("toolset_normalizes_movement_mode_lists", "_movement_mode_map" in py)
        except SyntaxError as exc:
            check("toolset_python_parses", False, str(exc))
    else:
        check("toolset_python_parses", False, "missing source")
        check("toolset_class_name", False, "missing source")

    check("toolset_registered_in_init", "AnimLocoMoverGasTools" in init and "mover_gas_toolset" in init, init)
    check("cpp_reflection_only_no_mover_include", not re.search(r'#include\s*[<\"](?:Mover|GameplayAbilities)/', header + cpp))
    check("cpp_declares_library", "AnimLocoMoverGasLibrary" in header)
    check(
        "cpp_exports_required_operations",
        all(token in header + cpp for token in (
            "ConfigureMoverComponent",
            "CreateMoverModeOrTransitionBlueprint",
            "CreateGameplayAbilityBlueprint",
            "SpawnLatentTaskNode",
        )),
    )
    check(
        "cpp_latent_prefers_factory_function",
        'StartsWith(TEXT("Create")' in cpp and "CreatePlayMontageAndWaitProxy" in cpp,
    )
    check("cpp_latent_nodes_have_guid", "CreateNewGuid()" in cpp)
    try:
        py_compile.compile(str(TOOLSET), doraise=True)
        check("toolset_py_compile", True)
    except (OSError, py_compile.PyCompileError) as exc:
        check("toolset_py_compile", False, str(exc))


def _json_result(value: object) -> dict:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            return {"raw": value}
    return value if isinstance(value, dict) else {"value": value}


def live_checks() -> None:
    try:
        import unreal  # type: ignore
        from animloco.toolsets import AnimLocoMoverGasTools  # type: ignore
    except Exception as exc:
        print(f"SKIP live Unreal checks: {exc}")
        return

    check("live_toolset_import", AnimLocoMoverGasTools is not None)
    target = "/Game/_AnimBuild/W06_PureMoverGAS/BP_W06_MoverPawn"
    try:
        result = _json_result(
            AnimLocoMoverGasTools.configure_mover_component(
                target,
                json.dumps({"Walking": {"class": "/Script/Mover.WalkingMode"}}),
                json.dumps({"max_speed": 600.0, "acceleration": 2400.0}),
                "Walking",
                True,
            )
        )
        guard = result.get("guard") or {}
        check("live_configure_mover_dry_run", result.get("ok") is True and guard.get("rolled_back") is True, result)
    except Exception as exc:
        check("live_configure_mover_dry_run", False, repr(exc))

    try:
        from animloco.toolsets import AnimLocoVerifyTools  # type: ignore
        if hasattr(AnimLocoVerifyTools, "compile_and_report"):
            report = _json_result(AnimLocoVerifyTools.compile_and_report([target]))
            data = report.get("data") or {}
            status = data.get("status") or data.get("verdict") or report.get("status")
            check("live_compile_report_done_contract", status == "DONE" or report.get("ok") is True, report)
        else:
            print("SKIP live compile_and_report: method unavailable")
    except Exception as exc:
        check("live_compile_report_done_contract", False, repr(exc))

    try:
        if hasattr(unreal, "AnimLocoGuardLibrary"):
            dirty = [str(path) for path in unreal.AnimLocoGuardLibrary.get_dirty_packages()]
            check("live_no_dirty_packages_outside_animbuild", not [p for p in dirty if not p.startswith("/Game/_AnimBuild/")], dirty)
    except Exception as exc:
        check("live_no_dirty_packages_outside_animbuild", False, repr(exc))


def main() -> int:
    static_checks()
    live_checks()
    print(f"\n{len(FAILS)} failed" if FAILS else "\nall passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    raise SystemExit(main())
