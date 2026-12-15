"""Pure-Python Traversal geometry and Motion Warping window synthesis.

The UE editor toolset owns asset creation. This module deliberately stays editor
independent so that the geometry contract can be tested on a build machine and
used by a CLI wrapper before an editor is available. It consumes sampled root,
hand, and foot transforms and returns a stable JSON-compatible report containing
the inferred obstacle dimensions and the three GASP warp windows.

Project 02 has one reserved MCP endpoint. ``--port`` is accepted for parity with
the other anim-build commands, but this synthesizer refuses every port except
8012. In particular, the historical Unreal MCP default 8000 is never allowed.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence


DEFAULT_MCP_PORT = 8012
REJECTED_DEFAULT_PORT = 8000
SCHEMA = "animloco.traversal-synthesis/1"

__all__ = [
    "DEFAULT_MCP_PORT",
    "SCHEMA",
    "TraversalInputError",
    "Vec3",
    "MotionSample",
    "validate_mcp_port",
    "parse_samples",
    "infer_obstacle_geometry",
    "compute_warp_windows",
    "analyze_traversal",
    "synthesize_traversal",
    "build_argument_parser",
    "main",
]


class TraversalInputError(ValueError):
    """Raised when sampled motion or obstacle geometry cannot be interpreted."""


@dataclass(frozen=True)
class Vec3:
    """A small, JSON-friendly 3D vector used by the offline algorithm."""

    x: float
    y: float
    z: float

    @classmethod
    def from_value(cls, value: Sequence[float], label: str = "vector") -> "Vec3":
        if isinstance(value, Mapping):
            value = [value.get("x"), value.get("y"), value.get("z")]  # type: ignore[assignment]
        try:
            size = len(value)
        except TypeError as exc:
            raise TraversalInputError(f"{label} must contain exactly three numbers") from exc
        if isinstance(value, (str, bytes)) or size != 3:
            raise TraversalInputError(f"{label} must contain exactly three numbers")
        try:
            result = cls(float(value[0]), float(value[1]), float(value[2]))
        except (TypeError, ValueError) as exc:
            raise TraversalInputError(f"{label} must contain numbers") from exc
        if not all(math.isfinite(component) for component in (result.x, result.y, result.z)):
            raise TraversalInputError(f"{label} must contain finite numbers")
        return result

    def as_list(self) -> list[float]:
        return [self.x, self.y, self.z]

    def component(self, axis: str) -> float:
        try:
            return {"x": self.x, "y": self.y, "z": self.z}[axis.lower()]
        except KeyError as exc:
            raise TraversalInputError(f"unsupported axis {axis!r}; use x, y, or z") from exc

    def with_component(self, axis: str, value: float) -> "Vec3":
        """Return this vector with one coordinate replaced."""
        axis = axis.lower()
        if axis == "x":
            return Vec3(value, self.y, self.z)
        if axis == "y":
            return Vec3(self.x, value, self.z)
        if axis == "z":
            return Vec3(self.x, self.y, value)
        raise TraversalInputError(f"unsupported axis {axis!r}; use x, y, or z")


@dataclass(frozen=True)
class MotionSample:
    """A single animation sample in a common component/world space."""

    time: float
    root: Vec3
    hands: tuple[Vec3, ...] = ()
    feet: tuple[Vec3, ...] = ()

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any], index: int) -> "MotionSample":
        if not isinstance(raw, Mapping):
            raise TraversalInputError(f"samples[{index}] must be an object")
        try:
            time = float(raw["time"])
            root = Vec3.from_value(raw["root"], f"samples[{index}].root")
        except KeyError as exc:
            raise TraversalInputError(f"samples[{index}] is missing {exc.args[0]!r}") from exc
        except (TypeError, ValueError) as exc:
            raise TraversalInputError(f"samples[{index}].time must be a finite number") from exc
        if not math.isfinite(time):
            raise TraversalInputError(f"samples[{index}].time must be finite")

        def read_points(key: str) -> tuple[Vec3, ...]:
            value = raw.get(key)
            if value is None:
                aliases = ("left_hand", "right_hand") if key == "hands" else ("left_foot", "right_foot")
                value = [raw[alias] for alias in aliases if raw.get(alias) is not None]
            if value is None:
                return ()
            if isinstance(value, (str, bytes)):
                raise TraversalInputError(f"samples[{index}].{key} must be an array")
            # Accept either [x, y, z] for one track or [[...], [...]] for paired tracks.
            try:
                if len(value) == 3 and all(isinstance(component, (int, float)) for component in value):
                    value = [value]
                return tuple(
                    Vec3.from_value(point, f"samples[{index}].{key}[{point_index}]")
                    for point_index, point in enumerate(value)
                )
            except TypeError as exc:
                raise TraversalInputError(f"samples[{index}].{key} must be an array") from exc

        return cls(time=time, root=root, hands=read_points("hands"), feet=read_points("feet"))


def validate_mcp_port(port: int = DEFAULT_MCP_PORT) -> int:
    """Validate project 02's exclusive MCP port and return it."""

    try:
        value = int(port)
    except (TypeError, ValueError) as exc:
        raise TraversalInputError("MCP port must be an integer") from exc
    if value == REJECTED_DEFAULT_PORT:
        raise TraversalInputError("MCP port 8000 is disabled; project 02 requires exclusive port 8012")
    if value != DEFAULT_MCP_PORT:
        raise TraversalInputError("project 02 requires exclusive MCP port 8012")
    return value


def parse_samples(raw_samples: Iterable[Mapping[str, Any]]) -> tuple[MotionSample, ...]:
    """Parse and validate chronologically ordered samples."""

    samples = tuple(MotionSample.from_mapping(raw, index) for index, raw in enumerate(raw_samples))
    if len(samples) < 2:
        raise TraversalInputError("at least two motion samples are required")
    for previous, current in zip(samples, samples[1:]):
        if current.time <= previous.time:
            raise TraversalInputError("sample times must be strictly increasing")
    if not any(sample.hands for sample in samples):
        raise TraversalInputError("at least one hand track is required")
    if not any(sample.feet for sample in samples):
        raise TraversalInputError("at least one foot track is required")
    return samples


def _all_points(samples: Sequence[MotionSample], attribute: str) -> tuple[Vec3, ...]:
    return tuple(point for sample in samples for point in getattr(sample, attribute))


def _quantile(values: Sequence[float], fraction: float) -> float:
    if not values:
        raise TraversalInputError("cannot calculate a quantile from no values")
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    position = max(0.0, min(1.0, fraction)) * (len(ordered) - 1)
    lower = int(math.floor(position))
    upper = int(math.ceil(position))
    if lower == upper:
        return ordered[lower]
    weight = position - lower
    return ordered[lower] * (1.0 - weight) + ordered[upper] * weight


def _position(value: Any, label: str) -> Vec3:
    if isinstance(value, Mapping):
        value = [value.get("x"), value.get("y"), value.get("z")]
    return Vec3.from_value(value, label)


def infer_obstacle_geometry(
    samples: Sequence[MotionSample],
    obstacle: Mapping[str, Any] | None = None,
    *,
    forward_axis: str = "y",
    forward_sign: float = 1.0,
) -> dict[str, Any]:
    """Infer obstacle dimensions from tracks, optionally honoring measured points."""

    if forward_sign not in (-1.0, 1.0):
        raise TraversalInputError("forward_sign must be 1 or -1")
    axis = forward_axis.lower()
    samples = tuple(samples)
    if len(samples) < 2:
        raise TraversalInputError("at least two samples are required to infer geometry")
    hands = _all_points(samples, "hands")
    feet = _all_points(samples, "feet")
    roots = tuple(sample.root for sample in samples)

    hand_z = [point.z for point in hands]
    foot_z = [point.z for point in feet]
    top_z = max(hand_z)
    floor_z = _quantile(foot_z, 0.1)

    data = obstacle or {}
    front = _position(data["front_ledge"], "obstacle.front_ledge") if "front_ledge" in data else None
    back = _position(data["back_ledge"], "obstacle.back_ledge") if "back_ledge" in data else None
    back_floor = _position(data["back_floor"], "obstacle.back_floor") if "back_floor" in data else None

    hand_forward = [forward_sign * point.component(axis) for point in hands]
    root_forward = [forward_sign * point.component(axis) for point in roots]
    if front is None:
        front_coordinate = _quantile(hand_forward, 0.25)
        front = roots[0].with_component(axis, front_coordinate * forward_sign).with_component("z", top_z)
    if back is None:
        back_coordinate = _quantile(hand_forward, 0.75)
        back = roots[-1].with_component(axis, back_coordinate * forward_sign).with_component("z", top_z)
    if back_floor is None:
        back_floor = roots[-1].with_component("z", floor_z)

    supplied_top = data.get("top_z")
    if supplied_top is not None:
        top_z = float(supplied_top)
    supplied_floor = data.get("floor_z")
    if supplied_floor is not None:
        floor_z = float(supplied_floor)
    if not math.isfinite(top_z) or not math.isfinite(floor_z):
        raise TraversalInputError("obstacle top_z and floor_z must be finite")

    front_coordinate = forward_sign * front.component(axis)
    back_coordinate = forward_sign * back.component(axis)
    root_travel = abs(root_forward[-1] - root_forward[0])
    span = abs(back_coordinate - front_coordinate)
    height = top_z - floor_z
    if height <= 0:
        raise TraversalInputError("obstacle height must be positive")
    if span <= 0:
        raise TraversalInputError("obstacle span must be positive")

    return {
        "front_ledge": front.as_list(),
        "back_ledge": back.as_list(),
        "back_floor": back_floor.as_list(),
        "top_z": top_z,
        "floor_z": floor_z,
        "height_cm": height,
        "span_cm": span,
        "root_travel_cm": root_travel,
        "forward_axis": axis,
        "forward_sign": forward_sign,
        "source": "measured-obstacle-and-motion" if obstacle else "motion-inferred",
    }


def _window_for_times(
    samples: Sequence[MotionSample],
    predicate: Iterable[bool],
    *,
    fallback: tuple[float, float],
) -> tuple[float, float]:
    """Return the first contiguous active interval with sample-time boundaries."""

    active = list(predicate)
    if len(active) != len(samples):
        raise TraversalInputError("window predicate length must equal sample count")
    start_index = next((index for index, value in enumerate(active) if value), None)
    if start_index is None:
        return fallback
    end_index = start_index
    while end_index + 1 < len(active) and active[end_index + 1]:
        end_index += 1
    start = samples[max(0, start_index - 1)].time
    end = samples[min(len(samples) - 1, end_index + 1)].time
    return (start, max(start, end))


def compute_warp_windows(
    samples: Sequence[MotionSample],
    geometry: Mapping[str, Any],
    *,
    contact_tolerance_cm: float | None = None,
) -> list[dict[str, Any]]:
    """Compute FrontLedge, BackLedge, and BackFloor windows from motion signals."""

    if contact_tolerance_cm is None:
        contact_tolerance_cm = max(5.0, min(20.0, float(geometry["height_cm"]) * 0.08))
    if contact_tolerance_cm <= 0 or not math.isfinite(contact_tolerance_cm):
        raise TraversalInputError("contact_tolerance_cm must be a positive finite number")
    axis = str(geometry.get("forward_axis", "y")).lower()
    sign = float(geometry.get("forward_sign", 1.0))
    top_z = float(geometry["top_z"])
    floor_z = float(geometry["floor_z"])
    front = _position(geometry["front_ledge"], "geometry.front_ledge")
    back = _position(geometry["back_ledge"], "geometry.back_ledge")
    back_floor = _position(geometry["back_floor"], "geometry.back_floor")
    front_coordinate = sign * front.component(axis)
    back_coordinate = sign * back.component(axis)
    floor_coordinate = sign * back_floor.component(axis)

    front_cross = []
    back_cross = []
    landing = []
    for sample in samples:
        hands = sample.hands
        feet = sample.feet
        hand_top = max((point.z for point in hands), default=-math.inf)
        hand_forward = [sign * point.component(axis) for point in hands]
        root_forward = sign * sample.root.component(axis)
        foot_low = min((point.z for point in feet), default=math.inf)
        hand_contact = hand_top >= top_z - contact_tolerance_cm
        front_cross.append(
            hand_contact
            and any(abs(value - front_coordinate) <= contact_tolerance_cm for value in hand_forward)
        )
        back_cross.append(hand_contact and root_forward >= back_coordinate - contact_tolerance_cm)
        landing.append(root_forward >= floor_coordinate - contact_tolerance_cm and foot_low <= floor_z + contact_tolerance_cm)

    total = (samples[0].time, samples[-1].time)
    front_window = _window_for_times(samples, front_cross, fallback=total)
    back_window = _window_for_times(samples, back_cross, fallback=(front_window[1], total[1]))
    # Landing must happen after the back ledge. Initial grounded poses cannot become BackFloor.
    back_end = back_window[1]
    landing_after_back = [value and sample.time >= back_end for sample, value in zip(samples, landing)]
    floor_window = _window_for_times(samples, landing_after_back, fallback=(back_end, total[1]))

    windows = [
        {"target_name": "FrontLedge", "start_time": front_window[0], "end_time": front_window[1]},
        {"target_name": "BackLedge", "start_time": back_window[0], "end_time": back_window[1]},
        {"target_name": "BackFloor", "start_time": floor_window[0], "end_time": floor_window[1]},
    ]
    # Keep the contract monotonic even with sparse input where a fallback is used.
    previous_end = samples[0].time
    for window in windows:
        window["start_time"] = max(previous_end, float(window["start_time"]))
        window["end_time"] = max(window["start_time"], float(window["end_time"]))
        previous_end = window["end_time"]
    return windows


def analyze_traversal(
    raw_samples: Iterable[Mapping[str, Any]] | Sequence[MotionSample],
    obstacle: Mapping[str, Any] | None = None,
    *,
    forward_axis: str = "y",
    forward_sign: float = 1.0,
    contact_tolerance_cm: float | None = None,
    port: int = DEFAULT_MCP_PORT,
) -> dict[str, Any]:
    """Return the complete geometry/window report used by MCP and CLI callers."""

    validate_mcp_port(port)
    raw_values = tuple(raw_samples)
    samples = raw_values if raw_values and isinstance(raw_values[0], MotionSample) else parse_samples(raw_values)  # type: ignore[arg-type]
    geometry = infer_obstacle_geometry(samples, obstacle, forward_axis=forward_axis, forward_sign=forward_sign)
    windows = compute_warp_windows(samples, geometry, contact_tolerance_cm=contact_tolerance_cm)
    hands = _all_points(samples, "hands")
    feet = _all_points(samples, "feet")
    return {
        "schema": SCHEMA,
        "mcp_port": DEFAULT_MCP_PORT,
        "geometry": geometry,
        "warp_windows": windows,
        "metrics": {
            "sample_count": len(samples),
            "duration_seconds": samples[-1].time - samples[0].time,
            "max_hand_z": max(point.z for point in hands),
            "min_foot_z": min(point.z for point in feet),
            "landing_height_error_cm": abs(min(point.z for point in feet) - geometry["floor_z"]),
            "window_order_valid": all(
                left["end_time"] <= right["start_time"]
                for left, right in zip(windows, windows[1:])
            ),
        },
    }


# Name used by the top-level anim-build dispatcher. Keep the descriptive
# ``analyze_traversal`` entry point as the implementation so both direct imports
# and a future subcommand registry share one code path.
synthesize_traversal = analyze_traversal


def _read_input(path: str | None) -> Mapping[str, Any]:
    payload = sys.stdin.read() if path in (None, "-") else Path(path).read_text(encoding="utf-8")
    try:
        value = json.loads(payload)
    except json.JSONDecodeError as exc:
        raise TraversalInputError(f"input is not valid JSON: {exc}") from exc
    if not isinstance(value, Mapping):
        raise TraversalInputError("input JSON must be an object")
    return value


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Synthesize GASP Traversal geometry and MotionWarping windows")
    parser.add_argument("input", nargs="?", help="JSON input path, or -/omitted to read stdin")
    parser.add_argument("--output", help="write the report to this JSON path instead of stdout")
    parser.add_argument("--port", type=int, default=DEFAULT_MCP_PORT, help="project 02 MCP port (must be 8012)")
    parser.add_argument("--forward-axis", choices=("x", "y"), default="y")
    parser.add_argument("--reverse", action="store_true", help="treat decreasing forward-axis values as forward")
    parser.add_argument("--tolerance-cm", type=float, default=None, help="hand/foot contact tolerance")
    parser.add_argument("--pretty", action="store_true", help="indent JSON output")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_argument_parser()
    args = parser.parse_args(argv)
    try:
        payload = _read_input(args.input)
        report = analyze_traversal(
            payload.get("samples", ()),
            payload.get("obstacle"),
            forward_axis=args.forward_axis,
            forward_sign=-1.0 if args.reverse else 1.0,
            contact_tolerance_cm=args.tolerance_cm,
            port=args.port,
        )
        encoded = json.dumps(report, ensure_ascii=False, indent=2 if args.pretty else None, sort_keys=True)
        if args.output:
            Path(args.output).write_text(encoded + "\n", encoding="utf-8")
        else:
            print(encoded)
        return 0
    except (OSError, TraversalInputError) as exc:
        parser.error(str(exc))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
