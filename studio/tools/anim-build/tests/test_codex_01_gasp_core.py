"""Offline contract checks for project 01, GASP core authoring.

The editor implementation is exercised by the in-editor suite.  This file is
safe to run on a machine without Unreal because it imports the Python toolset
through its fallback shims and checks the public contract, input validation,
write guard defaults, and project-01 endpoint wiring.

    python tools/anim-build/tests/test_codex_01_gasp_core.py

The C++ bridge and its Unreal module dependencies are part of the project-01
contract, so their absence is reported as a failure even though no compiler is
required to run this test.
"""

from __future__ import annotations

import argparse
import ast
import importlib.util
import inspect
import json
import os
from pathlib import Path
from types import ModuleType
from typing import Any, Callable


ROOT = Path(__file__).resolve().parents[3]
TOOLSET_PATH = ROOT / "tools" / "unreal-plugins" / "AnimLoco" / "Content" / "Python" / "animloco" / "toolsets" / "gasp_core_toolset.py"
INIT_PATH = TOOLSET_PATH.parent / "__init__.py"
MCP_JSON = Path(os.environ.get("DSH_MCP_STATE_JSON") or (Path(os.environ.get("DSH_HOME") or (Path.home() / ".dsh")) / "ue-studio-mcp-installer-state.json"))
RUN_EDITOR = ROOT / "tools" / "anim-build" / "run_editor.py"
MCP_CLIENT = ROOT / "tools" / "anim-build" / "mcp_client.py"
BUILD_CS = (
    ROOT / "tools" / "unreal-plugins" / "AnimLoco" / "Source" / "AnimBuildEditor" / "AnimBuildEditor.Build.cs",
    ROOT / "tools" / "unreal-plugins" / "AnimLoco" / "Source" / "AnimBuildRuntime" / "AnimBuildRuntime.Build.cs",
)
BRIDGE_HEADER = ROOT / "tools" / "unreal-plugins" / "AnimLoco" / "Source" / "AnimBuildEditor" / "Public" / "AnimLocoGaspCoreLibrary.h"
BRIDGE_SOURCE = ROOT / "tools" / "unreal-plugins" / "AnimLoco" / "Source" / "AnimBuildEditor" / "Private" / "AnimLocoGaspCoreLibrary.cpp"

FAILURES: list[str] = []
WARNINGS: list[str] = []


def check(name: str, condition: bool, detail: Any = None) -> None:
    if condition:
        print(f"PASS {name}")
        return
    suffix = f"   got: {detail}" if detail is not None else ""
    print(f"FAIL {name}{suffix}")
    FAILURES.append(name)


def warn(name: str, detail: Any = None) -> None:
    suffix = f"   got: {detail}" if detail is not None else ""
    print(f"WARN {name}{suffix}")
    WARNINGS.append(name)


def load_toolset() -> ModuleType | None:
    if not TOOLSET_PATH.is_file():
        check("gasp_core_toolset.py exists", False, str(TOOLSET_PATH))
        return None
    try:
        spec = importlib.util.spec_from_file_location("codex_01_gasp_core_toolset", TOOLSET_PATH)
        if spec is None or spec.loader is None:
            raise ImportError("could not create an import spec")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        check("gasp_core_toolset imports without Unreal", True)
        return module
    except Exception as exc:  # pragma: no cover - the assertion is the useful output
        check("gasp_core_toolset imports without Unreal", False, repr(exc))
        return None


def parse_envelope(raw: str) -> dict[str, Any]:
    try:
        value = json.loads(raw)
    except (TypeError, json.JSONDecodeError) as exc:
        check("tool returns JSON envelope", False, repr(exc))
        return {}
    check("tool returns JSON envelope", isinstance(value, dict), value)
    return value if isinstance(value, dict) else {}


def call(method: Callable[..., str], *args: Any, **kwargs: Any) -> dict[str, Any]:
    return parse_envelope(method(*args, **kwargs))


def check_static_sources() -> None:
    """Check syntax and the project-specific endpoint wiring without side effects."""
    for path in (TOOLSET_PATH, INIT_PATH, RUN_EDITOR, MCP_CLIENT):
        if not path.is_file():
            check(f"required source exists: {path.name}", False, str(path))
            continue
        try:
            ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            check(f"Python syntax: {path.name}", True)
        except SyntaxError as exc:
            check(f"Python syntax: {path.name}", False, str(exc))

    endpoint_text = "\n".join(
        path.read_text(encoding="utf-8")
        for path in (RUN_EDITOR, MCP_CLIENT)
        if path.is_file()
    )
    check("project 01 endpoint uses port 8011", "8011" in endpoint_text)
    check("project 01 endpoint has no default port 8000", "8000" not in endpoint_text)

    bridge_files_exist = BRIDGE_HEADER.is_file() and BRIDGE_SOURCE.is_file()
    check("GASP core C++ bridge files exist", bridge_files_exist, [str(BRIDGE_HEADER), str(BRIDGE_SOURCE)])
    if bridge_files_exist:
        source = BRIDGE_HEADER.read_text(encoding="utf-8") + "\n" + BRIDGE_SOURCE.read_text(encoding="utf-8")
        check("GASP core C++ bridge declares the expected class", "AnimLocoGaspCoreLibrary" in source)
        required_bridge_methods = (
            "CreateBlueprintAsset", "ManageBlueprintVariables", "ManageSCSComponents",
            "CreateOrGetFunctionGraph", "SpawnAndWireK2Nodes", "CreateAnimGraphNode",
            "WireAnimGraphPins", "SetAnimNodeProperties", "AuthorBlendStackSampleGraph",
            "BindPropertyAccessOnNode", "DumpPropertyAccessBindings", "AuthorPoseSearchSchemaChannels",
            "CreateOrUpdateNormalizationSet", "UpdatePoseSearchDatabase", "DumpControlRigGraph",
            "BuildOrEditControlRig",
        )
        missing_bridge_methods = [name for name in required_bridge_methods if name not in source]
        check("GASP core C++ bridge exposes all authoring entry points", not missing_bridge_methods, missing_bridge_methods)
        python_text = TOOLSET_PATH.read_text(encoding="utf-8")
        check(
            "Python database writer maps to the C++ database writer",
            "UpdatePoseSearchDatabase" in python_text or "CreateOrUpdateDatabase" in source,
            "create_or_update_database -> UpdatePoseSearchDatabase/CreateOrUpdateDatabase",
        )

    build_text = "\n".join(path.read_text(encoding="utf-8") for path in BUILD_CS if path.is_file())
    required_dependencies = (
        "PoseSearch", "Chooser", "ControlRig", "RigVMDeveloper", "AnimGraph",
        "BlueprintGraph", "KismetCompiler", "AnimationWarpingRuntime", "BlendStack",
    )
    missing_dependencies = [name for name in required_dependencies if f'"{name}"' not in build_text]
    check("AnimLoco Build.cs declares GASP core dependencies", not missing_dependencies, missing_dependencies)


def check_toolset_contract(module: ModuleType) -> None:
    required_methods = {
        "create_blueprint_asset",
        "manage_blueprint_variables",
        "manage_scs_components",
        "create_or_get_function_graph",
        "spawn_and_wire_k2_nodes",
        "create_anim_graph_node",
        "wire_anim_graph_pins",
        "set_anim_node_properties",
        "author_blend_stack_sample_graph",
        "bind_property_access_on_node",
        "dump_property_access_bindings",
        "author_pose_search_schema_channels",
        "create_or_update_normalization_set",
        "create_or_update_database",
        "dump_control_rig_graph",
        "build_or_edit_control_rig",
    }
    cls = getattr(module, "AnimLocoBlueprintK2Tools", None)
    check("AnimLocoBlueprintK2Tools is exported", cls is not None)
    if cls is None:
        return

    missing = sorted(name for name in required_methods if not callable(getattr(cls, name, None)))
    check("GASP core tool surface is complete", not missing, missing)
    control_rig_cls = getattr(module, "AnimLocoControlRigTools", None)
    check("Control Rig toolset is exported", control_rig_cls is not None)
    if control_rig_cls is not None:
        check("Control Rig toolset exposes its two entry points",
              all(callable(getattr(control_rig_cls, name, None)) for name in ("dump_control_rig_graph", "build_or_edit_control_rig")))
    check("GASP core aggregate toolset alias is exported", getattr(module, "AnimLocoGaspCoreTools", None) is cls)

    write_methods = required_methods - {"dump_property_access_bindings", "dump_control_rig_graph"}
    bad_defaults: dict[str, Any] = {}
    for name in sorted(write_methods):
        signature = inspect.signature(getattr(cls, name))
        dry_run = signature.parameters.get("dry_run")
        allowed_roots = signature.parameters.get("allowed_roots")
        if dry_run is None or dry_run.default is not True:
            bad_defaults[name] = "dry_run must default to True"
        elif allowed_roots is None or allowed_roots.default is not None:
            bad_defaults[name] = "allowed_roots must default to None"
    check("all mutating tools default to dry-run and guarded roots", not bad_defaults, bad_defaults)

    # Boundary validation must run before Unreal is consulted.
    outside = call(cls.create_blueprint_asset, "/Game/Host", "BP_Forbidden")
    check("write outside /Game/_AnimBuild is rejected", not outside.get("ok"), outside)
    malformed = call(cls.spawn_and_wire_k2_nodes, "/Game/_AnimBuild/W01_Test", "EventGraph", "{", "[]")
    check("malformed K2 node JSON is rejected", not malformed.get("ok"), malformed)
    malformed_schema = call(
        cls.author_pose_search_schema_channels,
        "/Game/_AnimBuild/W01_Test",
        "PSS_Default",
        "/Game/Skeletons/SK_UEFN_Mannequin",
        "{",
    )
    check("malformed PoseSearch channel JSON is rejected", not malformed_schema.get("ok"), malformed_schema)

    dry_run = call(cls.create_blueprint_asset, "/Game/_AnimBuild/W01_Test", "BP_DryRun")
    check("default write is dry-run", dry_run.get("ok") and (dry_run.get("guard") or {}).get("rolled_back"), dry_run)
    sample = call(cls.author_blend_stack_sample_graph, "/Game/_AnimBuild/W01_Test", "AnimGraph", "MM")
    sample_data = sample.get("data") or {}
    expected_chain = [
        "BlendStackInput", "LocalToComponent", "OrientationWarping", "ResetRoot",
        "Steering", "Steering", "ComponentToLocal", "Output",
    ]
    check("BlendStack sample graph has the canonical chain", sample_data.get("chain") == expected_chain, sample_data)
    check("BlendStack orientation target time defaults to zero", sample_data.get("orientation_warping_target_time", 0.0) == 0.0, sample_data)
    schema = call(
        cls.author_pose_search_schema_channels,
        "/Game/_AnimBuild/W01_Test",
        "PSS_Default",
        "/Game/Skeletons/SK_UEFN_Mannequin",
    )
    check("PoseSearch trajectory weight defaults to 1.0", (schema.get("data") or {}).get("trajectory_weight") == 1.0, schema)


def check_registration(module: ModuleType) -> None:
    """The package initializer must expose the new classes to ToolsetRegistry."""
    if not INIT_PATH.is_file():
        return
    text = INIT_PATH.read_text(encoding="utf-8")
    for symbol in ("AnimLocoBlueprintK2Tools", "AnimLocoControlRigTools", "AnimLocoGaspCoreTools"):
        check(f"toolset initializer exports {symbol}", symbol in text)
    check("toolset initializer imports gasp_core_toolset", "gasp_core_toolset" in text)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()

    check_static_sources()
    module = load_toolset()
    if module is not None:
        check_toolset_contract(module)
        check_registration(module)
    print(f"\n{len(FAILURES)} failed, {len(WARNINGS)} warnings" if FAILURES else f"\nall offline checks passed ({len(WARNINGS)} warnings)")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
