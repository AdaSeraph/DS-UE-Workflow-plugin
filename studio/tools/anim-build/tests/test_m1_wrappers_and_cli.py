"""Offline unit tests for M1 AnimLoco Python MCP wrappers, generic cleanup, and animloco_cli.py dispatch (0 UE)."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[3]
PLUGIN_PY = ROOT / "tools" / "unreal-plugins" / "AnimLoco" / "Content" / "Python"
CLI_PATH = ROOT / "tools" / "anim-build" / "animloco_cli.py"
PYTHON_EXE = sys.executable


def _install_unreal_and_registry_stubs():
    calls: list[tuple[str, Any]] = []

    registry = ModuleType("toolset_registry")
    registry.__path__ = []  # type: ignore[attr-defined]
    registry.tool_call = staticmethod(lambda fn: fn)  # type: ignore[attr-defined]
    agent_skill_mod = ModuleType("toolset_registry.agent_skill")
    agent_skill_mod.agent_skill = lambda cls: cls  # type: ignore[attr-defined]

    class _Registration:
        def __init__(self, toolsets):
            self.toolsets = list(toolsets)

    reg_mod = ModuleType("toolset_registry.registration")
    reg_mod.Registration = _Registration  # type: ignore[attr-defined]

    class _UnrealModule(ModuleType):
        _OPTIONAL_NONE = {
            "AnimLocoGaspCoreLibrary",
            "BlueprintService",
            "AnimGraphService",
            "ControlRigService",
            "PoseSearchService",
        }

        def __getattr__(self, name: str):
            if name in self._OPTIONAL_NONE:
                raise AttributeError(name)
            return type(name, (), {})

    unreal_mod = _UnrealModule("unreal")
    unreal_mod.ToolsetDefinition = type("ToolsetDefinition", (), {})  # type: ignore[attr-defined]
    unreal_mod.AgentSkill = type("AgentSkill", (), {})  # type: ignore[attr-defined]
    unreal_mod.uclass = lambda: (lambda cls: cls)  # type: ignore[attr-defined]
    unreal_mod.Registration = _Registration  # type: ignore[attr-defined]
    unreal_mod.LinearColor = lambda r=0.0, g=0.0, b=0.0, a=1.0: (r, g, b, a)  # type: ignore[attr-defined]
    unreal_mod.AnimPoseSpaces = SimpleNamespace(WORLD=1, LOCAL=0)  # type: ignore[attr-defined]
    unreal_mod.RawCurveTrackTypes = SimpleNamespace(RCT_FLOAT=0)  # type: ignore[attr-defined]
    unreal_mod.SystemLibrary = SimpleNamespace(get_engine_version=lambda: "5.8.0-0")  # type: ignore[attr-defined]
    unreal_mod.AnimLocoAdapterLibrary = SimpleNamespace(ensure_asset_registry_ready=lambda: None)  # type: ignore[attr-defined]
    unreal_mod.AnimLocoGuardLibrary = SimpleNamespace(  # type: ignore[attr-defined]
        begin_guarded_write=lambda tool, roots, dry, target: calls.append(("begin_guarded_write", (tool, roots, dry, target))),
        end_guarded_write=lambda rollback: json.dumps({"ok": True, "rolled_back": bool(rollback)}),
    )

    class _CleanRoomBridge:
        @staticmethod
        def create_clean_material(pkg, name, color, rough, metal, opacity):
            calls.append(("create_clean_material", (pkg, name, color, rough, metal, opacity)))
            return json.dumps({"ok": True, "asset": f"{pkg}/{name}"})

        @staticmethod
        def create_synthetic_skeletal_asset_from_json(spec_json):
            calls.append(("create_synthetic_skeletal_asset_from_json", spec_json))
            return json.dumps({"ok": True})

        @staticmethod
        def create_or_update_anim_sequence_from_json(spec_json):
            calls.append(("create_or_update_anim_sequence_from_json", spec_json))
            return json.dumps({"ok": True})

        @staticmethod
        def import_raw_fbx_batch(batch_json):
            calls.append(("import_raw_fbx_batch", batch_json))
            return json.dumps({"ok": True, "imported": 1})

        @staticmethod
        def export_fbx_batch(batch_json):
            calls.append(("export_fbx_batch", batch_json))
            return json.dumps({"ok": True, "exported": 2})

        @staticmethod
        def sanitize_raw_asset(asset_path):
            calls.append(("sanitize_raw_asset", asset_path))
            return json.dumps({"ok": True, "asset": asset_path})

        @staticmethod
        def save_asset_package(pkg):
            calls.append(("save_asset_package", pkg))
            return True

        @staticmethod
        def retarget_anim_sequences_clean_room(req_json):
            calls.append(("retarget_anim_sequences_clean_room", req_json))
            return json.dumps({"ok": True, "retargeted": 3})

        @staticmethod
        def create_physics_asset(mesh_path, target_path, assign_to_mesh, min_bone_size, disable_coll):
            calls.append(("create_physics_asset", (mesh_path, target_path, assign_to_mesh, min_bone_size, disable_coll)))
            return json.dumps({"ok": True, "asset": target_path, "bodies": 12})

    class _AssetData:
        def __init__(self, pkg, cls_name):
            self.package_name = pkg
            self.asset_name = pkg.rsplit("/", 1)[-1]
            self.asset_class_path = SimpleNamespace(asset_name=cls_name)

    class _AR:
        def is_loading_assets(self):
            return False

        def get_sub_paths(self, path, recurse):
            return ["/Game", "/Engine", "/CustomMount", "/Temp"]

        def get_assets_by_path(self, root, recursive=True):
            if root == "/Game":
                return [_AssetData("/Game/_AnimBuild/BP_Test", "Blueprint")]
            if root == "/CustomMount":
                return [_AssetData("/CustomMount/BP_Extra", "Blueprint")]
            return []

    unreal_mod.AnimLocoCleanRoomLibrary = _CleanRoomBridge  # type: ignore[attr-defined]
    unreal_mod.AssetRegistryHelpers = SimpleNamespace(get_asset_registry=lambda: _AR())  # type: ignore[attr-defined]
    unreal_mod.BlueprintEditorLibrary = SimpleNamespace(compile_blueprint=lambda bp: None)  # type: ignore[attr-defined]
    unreal_mod.EditorLevelLibrary = SimpleNamespace(get_pie_worlds=lambda b: ["PIEWorld"])  # type: ignore[attr-defined]
    unreal_mod.GameplayStatics = SimpleNamespace(get_player_controller=lambda w, idx: "PC_0")  # type: ignore[attr-defined]
    unreal_mod.load_asset = lambda p: SimpleNamespace(get_path_name=lambda: p, name=p)  # type: ignore[attr-defined]
    unreal_mod.load_object = lambda outer, p: SimpleNamespace(path=p)  # type: ignore[attr-defined]
    unreal_mod.load_class = lambda outer, p: None  # type: ignore[attr-defined]
    unreal_mod.find_object = lambda outer, p: SimpleNamespace(path=p)  # type: ignore[attr-defined]
    unreal_mod.AnimBuildInputTestLibrary = SimpleNamespace(simulate_mouse_delta=lambda pc, dx, dy: True)  # type: ignore[attr-defined]
    unreal_mod.AnimBuildGraphLibrary = SimpleNamespace(  # type: ignore[attr-defined]
        find_graph_node=lambda bp, g, nid: SimpleNamespace(id=nid),
        describe_pins=lambda node: ["in Exec", "out ReturnValue"],
        inject_key=lambda pc, k, pressed: True,
        set_play_net_mode=lambda mode, clients: [0, 1],
        compile_blueprint_with_report_to_json=lambda obj_path: json.dumps({"ok": True, "asset": obj_path}),
    )
    unreal_mod.AnimBuildPoseSearchLibrary = SimpleNamespace(  # type: ignore[attr-defined]
        add_schema_curve_channel=lambda s, cname, w, off, ucp, ng: SimpleNamespace(name=cname),
        clear_schema_channels=lambda s, ccls: 4,
        describe_database_animations=lambda db: ["/Game/RawInputs/Idle|Unmirrored|1|0|0.0|0.0"],
    )
    unreal_mod.AnimBuildChooserLibrary = SimpleNamespace(  # type: ignore[attr-defined]
        create_chooser_table=lambda p, n, c: SimpleNamespace(name=n),
        create_chooser_table_with_struct=lambda p, n, s: SimpleNamespace(name=n, struct=s),
        compile_chooser=lambda c: ["OK"],
    )
    unreal_mod.AnimLocoTraversalLibrary = SimpleNamespace(  # type: ignore[attr-defined]
        add_traversal_notify_states=lambda a, specs, track, repl: json.dumps({"ok": True, "added": 2}),
        evaluate_traversal_chooser=lambda ch, act, gait, h, d, spd: SimpleNamespace(get_path_name=lambda: "/Game/RawInputs/Vault"),
    )
    unreal_mod.AnimLocoMoverGasLibrary = SimpleNamespace(  # type: ignore[attr-defined]
        resolve_reflected_class_path=lambda cand: f"/Script/Mover.{cand}",
    )

    sys.modules["unreal"] = unreal_mod
    sys.modules["toolset_registry"] = registry
    sys.modules["toolset_registry.registration"] = reg_mod
    sys.modules["toolset_registry.agent_skill"] = agent_skill_mod
    return unreal_mod, calls


class M1WrappersAndCliTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if str(PLUGIN_PY) not in sys.path:
            sys.path.insert(0, str(PLUGIN_PY))
        cls.unreal_mod, cls.calls = _install_unreal_and_registry_stubs()
        # Clear any previously cached animloco modules before importing under stubs
        for name in [k for k in sys.modules if k == "animloco" or k.startswith("animloco.")]:
            sys.modules.pop(name, None)
        import animloco.toolsets as toolsets_pkg  # type: ignore
        cls.toolsets = toolsets_pkg

    def test_all_18_toolsets_and_19_wrappers_registered(self) -> None:
        self.assertIn(self.toolsets.AnimLocoCleanRoomTools, self.toolsets._registration.toolsets)
        self.assertEqual(len(self.toolsets._registration.toolsets), 18)

        expected = {
            self.toolsets.AnimLocoCleanRoomTools: (
                "create_clean_material",
                "create_synthetic_skeletal_asset",
                "create_or_update_anim_sequence",
                "import_raw_fbx_batch",
                "export_fbx_batch",
                "sanitize_raw_asset",
                "save_asset_package",
                "retarget_anim_sequences_clean_room",
                "create_physics_asset",
            ),
            self.toolsets.AnimLocoChooserTools: ("build_or_update_chooser", "create_chooser_with_struct"),
            self.toolsets.AnimLocoPoseSearchTools: ("add_schema_curve_channel", "clear_schema_channels", "describe_database_animations"),
            self.toolsets.AnimLocoAnimGraphTools: ("describe_pins",),
            self.toolsets.AnimLocoVerifyTools: ("simulate_mouse_delta", "inject_key", "set_play_net_mode"),
            self.toolsets.AnimLocoTraversalMontageTools: ("add_traversal_notify_states", "evaluate_traversal_chooser"),
            self.toolsets.AnimLocoMoverGasTools: ("resolve_reflected_class_path",),
        }
        for cls_obj, names in expected.items():
            for method_name in names:
                self.assertTrue(callable(getattr(cls_obj, method_name, None)), f"Missing {cls_obj.__name__}.{method_name}")

    def test_new_wrapper_calls_return_valid_envelopes(self) -> None:
        cr = self.toolsets.AnimLocoCleanRoomTools
        res_phys = json.loads(cr.create_physics_asset("/Game/_AnimBuild/SKM_Dog", "/Game/_AnimBuild/PA_Dog", True, 10.0, False, dry_run=False))
        self.assertTrue(res_phys["ok"])
        self.assertEqual(res_phys["data"]["bodies"], 12)

        res_exp = json.loads(cr.export_fbx_batch('{"jobs": []}'))
        self.assertTrue(res_exp["ok"])
        self.assertEqual(res_exp["data"]["exported"], 2)

        ps = self.toolsets.AnimLocoPoseSearchTools
        res_curve = json.loads(ps.add_schema_curve_channel("/Game/_AnimBuild/PSS_Test", "Weight_Gait", 1.5, 0.0, True, "Gait"))
        self.assertTrue(res_curve["ok"])
        self.assertTrue(res_curve["data"]["added"])
        res_clr = json.loads(ps.clear_schema_channels("/Game/_AnimBuild/PSS_Test"))
        self.assertTrue(res_clr["ok"])
        self.assertEqual(res_clr["data"]["removed"], 4)
        res_desc = json.loads(ps.describe_database_animations("/Game/_AnimBuild/PSD_Test"))
        self.assertEqual(res_desc["data"]["count"], 1)

        ch = self.toolsets.AnimLocoChooserTools
        res_cht = json.loads(ch.create_chooser_with_struct("/Game/_AnimBuild", "CHT_Trav", "/Script/Test.FTravParams"))
        self.assertTrue(res_cht["ok"])

        ag = self.toolsets.AnimLocoAnimGraphTools
        res_pins = json.loads(ag.describe_pins("/Game/_AnimBuild/ABP_Test", "AnimGraph", "N1"))
        self.assertTrue(res_pins["ok"])
        self.assertEqual(res_pins["data"]["pin_count"], 2)

        vt = self.toolsets.AnimLocoVerifyTools
        self.assertTrue(json.loads(vt.simulate_mouse_delta(12.5, -3.0))["ok"])
        self.assertTrue(json.loads(vt.inject_key("W", True))["ok"])
        self.assertEqual(json.loads(vt.set_play_net_mode(1, 2))["data"]["net_mode"], 1)

        tr = self.toolsets.AnimLocoTraversalMontageTools
        self.assertTrue(json.loads(tr.add_traversal_notify_states("/Game/_AnimBuild/AM_Trav", "[]"))["ok"])
        self.assertEqual(json.loads(tr.evaluate_traversal_chooser("/Game/_AnimBuild/CHT_Trav", 1, 2, 100.0, 50.0, 400.0))["data"]["selected_asset"], "/Game/RawInputs/Vault")

        mg = self.toolsets.AnimLocoMoverGasTools
        self.assertEqual(json.loads(mg.resolve_reflected_class_path("WalkingMode"))["data"]["resolved"], "/Script/Mover.WalkingMode")

    def test_verify_toolset_generic_no_hardcoded_project_paths(self) -> None:
        vt = self.toolsets.AnimLocoVerifyTools
        prev_env = os.environ.pop("ANIMLOCO_GOLDEN_DIR", None)
        try:
            res = json.loads(vt.diff_against_distill_golden("/Game/_AnimBuild/ABP_Test"))
            self.assertFalse(res["ok"])
            self.assertIn("distill_project_dir is required", res["data"]["error"])
        finally:
            if prev_env is not None:
                os.environ["ANIMLOCO_GOLDEN_DIR"] = prev_env

        res_compile = json.loads(vt.compile_all_project_blueprints())
        self.assertTrue(res_compile["ok"])
        self.assertEqual(res_compile["data"]["roots"], ["/CustomMount", "/Game"])
        self.assertNotIn("/GASPALS", res_compile["data"]["roots"])
        self.assertEqual(res_compile["data"]["compiled_count"], 2)

    def test_manage_scs_components_attach_socket_and_multi_component(self) -> None:
        import animloco.toolsets.gasp_core_toolset as gc  # type: ignore

        recorded_requests: list[dict[str, object]] = []

        class _FakeGaspBridge:
            @staticmethod
            def manage_scs_components(req_json: str) -> str:
                req = json.loads(req_json)
                recorded_requests.append(req)
                return json.dumps({"ok": True, "name": req.get("name"), "attach_socket": req.get("attach_socket")})

        prev_bridge = getattr(self.unreal_mod, "AnimLocoGaspCoreLibrary", None)
        self.unreal_mod.AnimLocoGaspCoreLibrary = _FakeGaspBridge  # type: ignore[attr-defined]
        try:
            payload = json.dumps([
                {"name": "CameraBoom", "class": "SpringArmComponent", "parent": "Mesh", "attach_socket": "root"},
                {"name": "FollowCamera", "class": "CameraComponent", "parent": "CameraBoom", "attach_socket": "SpringEndpoint"},
            ])
            res = json.loads(gc.AnimLocoBlueprintK2Tools.manage_scs_components("/Game/_AnimBuild/BP_Char", payload, dry_run=False))
            self.assertTrue(res["ok"])
            self.assertEqual(len(recorded_requests), 2)
            self.assertEqual(recorded_requests[0]["attach_socket"], "root")
            self.assertEqual(recorded_requests[1]["attach_socket"], "SpringEndpoint")
        finally:
            if prev_bridge is None:
                delattr(self.unreal_mod, "AnimLocoGaspCoreLibrary")
            else:
                self.unreal_mod.AnimLocoGaspCoreLibrary = prev_bridge

    def test_cli_build_clean_hub_and_verify_dry_run(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            uproj = td_path / "AnimDistillCleanHub.uproject"
            uproj.write_text("{}", encoding="utf-8")
            recipe = ROOT / "tools" / "anim-build" / "recipes" / "gasp-universal.recipe.json"
            ext = ROOT / "tools" / "anim-build" / "recipes" / "extensions" / "als-slide.ext.json"
            pairing = td_path / "pairing.json"
            pairing.write_text(json.dumps({
                "schema": "animloco.pairing/1",
                "morphology": "biped",
                "locomotion_domain": "ground",
                "domains": {"propulsion": {}, "overlay_aim": {}},
                "semantic_slots": {"@propulsion.root": "root"},
                "clips": [],
                "skeleton": "/Game/RawInputs/SK",
            }), encoding="utf-8")

            cases = [
                (["build-clean-hub", "--project", str(uproj), "--port", "8017", "--target", "all", "--arch", "all", "--force", "--dry-run"], 12),
                (["export-raw", "--source", "uefn", "--port", "8011", "--skip-existing", "--dry-run"], None),
                (["import-raw", "--project", str(uproj), "--port", "8017", "--dry-run"], None),
                (["audit-clean-hub", "--project", str(uproj), "--port", "8017", "--require-cold-boot", "--dry-run"], None),
                (["report-final", "--project", str(uproj), "--doctor-rc", "0", "--dry-run"], None),
                (["verify", "--run", "--mode", "clean-matrix", "--project", str(uproj), "--port", "8017", "--dry-run"], None),
                (["verify", "--run", "--mode", "ab-parity", "--project", str(uproj), "--port", "8017", "--dry-run"], None),
                (["verify", "--run", "--mode", "snapshot-v4", "--only", "Human_GASP,Human_ALS,Human_ALS-GASP", "--project", str(uproj), "--port", "8017", "--dry-run"], None),
                (["verify", "--run", "--mode", "full-gate", "--project", str(uproj), "--port", "8017", "--dry-run"], None),
                (["report-final", "--mode", "snapshot-v4", "--project", str(uproj), "--doctor-rc", "0", "--dry-run"], None),
                (["reconstruct", "--arch", "gasp", "--project", str(uproj), "--recipe", str(recipe), "--pairing", str(pairing), "--target-root", "/Game/_AnimBuild/Human_GASP", "--force", "--dry-run"], None),
                (["extend", "--arch", "als", "--project", str(uproj), "--target-root", "/Game/_AnimBuild/Human_ALS", "--spec", str(ext), "--force", "--dry-run"], None),
            ]
            for argv, expected_steps in cases:
                child_env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
                proc = subprocess.run([PYTHON_EXE, "-B", str(CLI_PATH), *argv], env=child_env, capture_output=True, text=True, check=False)
                self.assertEqual(proc.returncode, 0, f"{argv} failed: {proc.stderr}\n{proc.stdout}")
                data = json.loads(proc.stdout)
                if expected_steps is not None:
                    self.assertEqual(len(data["steps"]), expected_steps)
                    self.assertTrue(data["force"])
                if argv[0] in ("reconstruct", "extend"):
                    self.assertTrue(data["force"])


if __name__ == "__main__":
    unittest.main()
