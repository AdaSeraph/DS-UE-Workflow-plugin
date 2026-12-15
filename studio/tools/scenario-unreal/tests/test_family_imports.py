"""Offline checks for the vendored scenario-unreal toolkit, with system Python.

Adapted from scenario-labs/skills tests/scenario-unreal-expert/test_family_imports.py
(MIT, (c) 2026 Scenario Inc.). The specialists find the lead's scripts/ through
`../../scenario-unreal-expert/scripts`, so this guards the one thing the port has to
keep: the family layout under tools/scenario-unreal/. It does not run anything inside
Unreal; the in-engine code paths stay unverified (see ../README.md).

Run: python3 -I tools/scenario-unreal/tests/test_family_imports.py
"""

import ast
import pathlib
import re
import subprocess
import sys
import unittest

FAMILY = pathlib.Path(__file__).resolve().parents[1]

# Modules that only exist inside the editor.
APP_MODULES = {"unreal"}
SKILL_LIKE = re.compile(r"scenario-unreal-[a-z0-9-]+")
FOLDERS = {p.name for p in FAMILY.glob("scenario-unreal-*") if p.is_dir()}


class FamilyScripts(unittest.TestCase):
    def test_family_present(self):
        self.assertIn("scenario-unreal-expert", FOLDERS, "the lead toolkit is missing")
        self.assertGreaterEqual(len(FOLDERS), 10, f"expected 10 family folders, found {sorted(FOLDERS)}")

    def test_sibling_names_in_scripts_exist(self):
        for script in sorted(FAMILY.glob("scenario-unreal-*/scripts/**/*.py")):
            for node in ast.walk(ast.parse(script.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Constant) and isinstance(node.value, str) and SKILL_LIKE.fullmatch(node.value):
                    self.assertIn(node.value, FOLDERS, f"{script.relative_to(FAMILY)}:{node.lineno}: no folder {node.value!r}")

    def test_every_script_imports(self):
        scripts = sorted(FAMILY.glob("scenario-unreal-*/scripts/*.py"))
        self.assertTrue(scripts, f"no scripts under {FAMILY}")
        for script in scripts:
            with self.subTest(script=str(script.relative_to(FAMILY))):
                run = subprocess.run(
                    [sys.executable, "-I", "-c",
                     f"import sys; sys.path.insert(0, {str(script.parent)!r}); import {script.stem}"],
                    capture_output=True, text=True, timeout=120,
                )
                if run.returncode == 0:
                    continue
                missing = re.search(r"No module named '([^'.]+)", run.stderr)
                if missing and missing.group(1) in APP_MODULES:
                    self.skipTest(f"needs {missing.group(1)}, which only the editor provides")
                self.fail(run.stderr.strip().splitlines()[-1])


if __name__ == "__main__":
    unittest.main()
