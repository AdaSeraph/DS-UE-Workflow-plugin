#!/usr/bin/env python3
"""Offline test for check_specifiers.py: python3 -I tools/ue-specifiers/tests/test_check_specifiers.py"""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent / "check_specifiers.py"
EXPECT = {  # (kind, name) that must appear, each exactly once
    ("UNKNOWN_META", "ClampRange"), ("META_USED_BARE", "ClampMin"), ("MAIN_IN_META", "BlueprintReadOnly"),
    ("INCOMPATIBLE", "EditAnywhere"), ("UNKNOWN_MAIN", "ReplicatedAlways"), ("META_OTHER_MACRO", "ClampMin"),
    ("NOT_IN_UHT", "SerializeText"),  # needs ../uht-specifiers.json (UE 5.8.4); see the check below
}
if not (HERE.parent / "uht-specifiers.json").is_file():
    print("NOT ASSESSED: tools/ue-specifiers/uht-specifiers.json missing — run extract_uht_specifiers.py")
    sys.exit(2)
out = subprocess.run([sys.executable, "-I", str(TOOL), "--json", str(HERE / "fixtures/Hallucinated.h")],
                     capture_output=True, text=True, check=True).stdout
got = [(o["kind"], o["name"]) for o in json.loads(out)]
fails = []
for e in sorted(EXPECT):
    if got.count(e) != 1:
        fails.append(f"expected once: {e}, got {got.count(e)}")
for g in got:
    if g not in EXPECT:
        fails.append(f"unexpected observation: {g}")
strict = subprocess.run([sys.executable, "-I", str(TOOL), "--strict", str(HERE / "fixtures/Hallucinated.h")],
                        capture_output=True, text=True)
if strict.returncode != 1:
    fails.append("--strict should exit 1 when observations exist")
print("\n".join(fails) or f"PASS: {len(EXPECT)} expected observations, no extras, --strict exits 1")
sys.exit(1 if fails else 0)
