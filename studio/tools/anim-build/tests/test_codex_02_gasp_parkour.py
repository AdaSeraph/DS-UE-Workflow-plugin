"""Offline checks for project 02 Traversal synthesis.

The suite exercises the geometry contract without Unreal, MCP, or third-party
packages. It is intentionally a script, matching the existing anim-build
offline tests. Run it with::

    py -X utf8 tools/anim-build/tests/test_codex_02_gasp_parkour.py
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import traversal_synthesizer as synth  # noqa: E402


FAILS: list[str] = []


def check(name: str, condition: bool, got: object = None) -> None:
    print(("PASS " if condition else "FAIL ") + name + ("" if condition else f"   got: {got}"))
    if not condition:
        FAILS.append(name)


def samples() -> list[dict[str, object]]:
    """A sparse but continuous vault with no frame-number assumptions."""

    rows = []
    for index in range(11):
        time = index * 0.1
        root_y = 40.0 * index
        # Hands contact the front ledge around 0.3 s, the back ledge around 0.6 s.
        hand_y = 95.0 + 75.0 * index / 10.0
        hand_z = 100.0 + (40.0 if 2 <= index <= 8 else 5.0)
        foot_z = 0.0 if index < 8 else 2.0
        rows.append(
            {
                "time": time,
                "root": [0.0, root_y, 50.0 if index < 8 else 80.0],
                "hands": [[-20.0, hand_y, hand_z], [20.0, hand_y, hand_z - 3.0]],
                "feet": [[-15.0, root_y, foot_z], [15.0, root_y, foot_z]],
            }
        )
    return rows


OBSTACLE = {
    "front_ledge": [0.0, 110.0, 140.0],
    "back_ledge": [0.0, 170.0, 140.0],
    "back_floor": [0.0, 320.0, 0.0],
    "top_z": 140.0,
    "floor_z": 0.0,
}


check("8012 is accepted", synth.validate_mcp_port() == 8012)
for bad_port in (8000, 8011, 8013):
    try:
        synth.validate_mcp_port(bad_port)
    except synth.TraversalInputError:
        check(f"port {bad_port} is rejected", True)
    else:
        check(f"port {bad_port} is rejected", False)

parsed = synth.parse_samples(samples())
check("samples parse without Unreal", len(parsed) == 11)
alias_sample = {
    "time": 0.0,
    "root": {"x": 0, "y": 0, "z": 50},
    "left_hand": [-20, 80, 105],
    "right_hand": [20, 80, 105],
    "left_foot": [-15, 0, 0],
    "right_foot": [15, 0, 0],
}
alias_next = dict(alias_sample, time=0.1)
alias_parsed = synth.parse_samples([alias_sample, alias_next])
check("named hand/foot tracks are accepted", len(alias_parsed[0].hands) == 2 and len(alias_parsed[0].feet) == 2)
report = synth.analyze_traversal(samples(), OBSTACLE)
check("schema is stable", report["schema"] == synth.SCHEMA, report["schema"])
check("height comes from obstacle geometry", report["geometry"]["height_cm"] == 140.0, report["geometry"])
check("span comes from ledge geometry", report["geometry"]["span_cm"] == 60.0, report["geometry"])
names = [window["target_name"] for window in report["warp_windows"]]
check("all three warp targets are present", names == ["FrontLedge", "BackLedge", "BackFloor"], names)
check(
    "warp windows are ordered",
    report["metrics"]["window_order_valid"]
    and all(window["start_time"] <= window["end_time"] for window in report["warp_windows"]),
    report["warp_windows"],
)
check("landing metric is finite", report["metrics"]["landing_height_error_cm"] >= 0.0)

inferred = synth.analyze_traversal(samples())
check("geometry can be inferred from motion only", inferred["geometry"]["source"] == "motion-inferred")
check("inferred height is positive", inferred["geometry"]["height_cm"] > 0.0, inferred["geometry"])

bad = list(samples())
bad[3] = dict(bad[3], time=bad[2]["time"])
try:
    synth.parse_samples(bad)
except synth.TraversalInputError:
    check("non-monotonic sample times fail clearly", True)
else:
    check("non-monotonic sample times fail clearly", False)

with tempfile.TemporaryDirectory(prefix="codex02-traversal-") as directory:
    input_path = Path(directory) / "input.json"
    input_path.write_text(json.dumps({"samples": samples(), "obstacle": OBSTACLE}), encoding="utf-8")
    command = [sys.executable, str(HERE.parent / "traversal_synthesizer.py"), str(input_path), "--port", "8012"]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    check("CLI exits successfully on port 8012", result.returncode == 0, result.stderr)
    if result.returncode == 0:
        cli_report = json.loads(result.stdout)
        check("CLI emits the same schema", cli_report["schema"] == synth.SCHEMA)
    rejected = subprocess.run(
        [sys.executable, str(HERE.parent / "traversal_synthesizer.py"), str(input_path), "--port", "8000"],
        capture_output=True,
        text=True,
        check=False,
    )
    check("CLI refuses the shared 8000 endpoint", rejected.returncode != 0, rejected.stderr)

print(f"\n{len(FAILS)} failed" if FAILS else "\nall passed")
raise SystemExit(1 if FAILS else 0)
