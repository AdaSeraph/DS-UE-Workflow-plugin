"""Static checks and optional Unreal Editor smoke tests for Codex-03 ALS.

The static suite runs with the repository Python interpreter.  Editor checks are
opt-in because importing ``unreal`` requires an Unreal Editor Python session:

    ANIMLOCO_EDITOR_TESTS=1 UnrealEditor-Cmd.exe ... -ExecutePythonScript=...
"""
from __future__ import annotations

import ast
import os
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[4]
PY_ROOT = ROOT / "tools" / "unreal-plugins" / "AnimLoco" / "Content" / "Python"
TOOLSET = PY_ROOT / "animloco" / "toolsets" / "als_statemachine_toolset.py"
HELPERS = PY_ROOT / "animloco" / "toolsets" / "_helpers.py"
REGISTRATION = PY_ROOT / "animloco" / "toolsets" / "__init__.py"
BRIDGE_CPP = ROOT / "tools" / "unreal-plugins" / "AnimLoco" / "Source" / "AnimBuildEditor" / "Private" / "AnimLocoALSStateMachineLibrary.cpp"
GUARD_CPP = ROOT / "tools" / "unreal-plugins" / "AnimLoco" / "Source" / "AnimBuildEditor" / "Private" / "AnimLocoGuardLibrary.cpp"


class StaticALSStateMachineTests(unittest.TestCase):
    def test_toolset_is_valid_python(self):
        ast.parse(TOOLSET.read_text(encoding="utf-8"), filename=str(TOOLSET))

    def test_helpers_are_valid_python(self):
        ast.parse(HELPERS.read_text(encoding="utf-8"), filename=str(HELPERS))

    def test_toolset_registration_is_present(self):
        text = REGISTRATION.read_text(encoding="utf-8")
        self.assertIn("als_statemachine_toolset", text)
        self.assertIn("AnimLocoALSStateMachineTools", text)

    def test_toolset_exposes_guarded_authoring_entry_points(self):
        tree = ast.parse(TOOLSET.read_text(encoding="utf-8"), filename=str(TOOLSET))
        names = {
            node.name
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }
        self.assertTrue({"build_state_machine", "set_state_animation", "set_transition_rule"} <= names)
        self.assertTrue({"inspect_state_machine", "validate_state_machine"} <= names)
        self.assertTrue({"describe_anim_blueprint", "probe_state_machine", "sample_sequence_curves"} <= names)
        self.assertTrue({
            "create_state_machine", "add_state_or_conduit_or_alias", "add_state_transition_and_rule",
            "populate_state_pose_graph", "configure_layered_bone_blend",
            "configure_skeletal_control_and_curve_nodes", "duplicate_and_author_anim_sequence",
            "create_or_update_curve_and_datatable",
        } <= names)

    def test_write_guard_checks_target_path_before_begin(self):
        text = HELPERS.read_text(encoding="utf-8")
        self.assertIn("target_path is outside allowed_roots", text)
        self.assertIn("begin_guarded_write", text)
        self.assertLess(text.index("target_path is outside allowed_roots"), text.index("begin_guarded_write"))

    def test_cpp_bridge_builds_transition_ast_and_restores_sequence_dependencies(self):
        bridge = BRIDGE_CPP.read_text(encoding="utf-8")
        guard = GUARD_CPP.read_text(encoding="utf-8")
        self.assertIn("BuildRuleAST", bridge)
        self.assertIn("bCanEnterTransition", bridge)
        self.assertIn("DuplicateLoadedAsset", bridge)
        self.assertIn("InitiallyDirtyPackageNames", bridge)
        self.assertIn("duplicate_and_author_anim_sequence", guard)

    def test_pure_als_acceptance_scripts_are_valid_python(self):
        for name in ("verify_w03_pure_als.py", "verify_w03_pie_als.py"):
            ast.parse((ROOT / "tools" / "anim-build" / name).read_text(encoding="utf-8"), filename=name)


@unittest.skipUnless(os.environ.get("ANIMLOCO_EDITOR_TESTS"), "requires Unreal Editor Python")
class EditorALSStateMachineSmokeTests(unittest.TestCase):
    """Skeleton for tests run inside UE 5.8 with an AnimLoco-enabled project."""

    @classmethod
    def setUpClass(cls):
        import sys
        sys.path.insert(0, str(PY_ROOT))
        import unreal  # noqa: F401
        import animloco.toolsets.als_statemachine_toolset as module
        cls.unreal = unreal
        cls.module = module

    def test_toolset_class_registered(self):
        self.assertTrue(hasattr(self.module, "AnimLocoALSStateMachineTools"))

    def test_editor_smoke_list_state_machines(self):
        """Set ALS_TEST_ABP to a project asset before enabling editor tests."""
        abp = os.environ.get("ALS_TEST_ABP")
        if not abp:
            self.skipTest("set ALS_TEST_ABP to an AnimBlueprint content path")
        result = self.module.AnimLocoALSStateMachineTools.list_state_machines(abp)
        self.assertTrue(result.startswith("{"))

    def test_editor_guard_rejects_external_target(self):
        """Path policy must fail before opening a UE transaction."""
        with self.assertRaises(ValueError):
            with self.module.guarded_write("test", ["/Game/_AnimBuild/"], True, "/Engine/Transient"):
                pass


if __name__ == "__main__":
    unittest.main()
