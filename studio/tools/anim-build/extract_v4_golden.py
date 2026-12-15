"""Extract a small, reviewable golden manifest from core protocol v4.

The full runtime traces are intentionally kept outside the repository.  This
manifest records the immutable acceptance contract that a project 03 run must
meet, including the compared fields, frame/physics-step counts and harness
flags.  It is suitable for CI preflight checks and does not require Unreal.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Mapping, Sequence


SCHEMA = "animloco.project03.v4-golden/1"
DEFAULT_PROTOCOL = Path(__file__).resolve().parents[1] / "als-reconstruction" / "procedures" / "core-protocol-v4.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def extract(protocol: Mapping[str, Any], protocol_sha256: str, *, protocol_path: str) -> dict[str, Any]:
    compared = protocol.get("compared")
    if not isinstance(compared, Mapping):
        raise ValueError("protocol is missing compared")
    per_frame = compared.get("per_frame")
    per_step = compared.get("per_step")
    if not isinstance(per_frame, list) or not per_frame or not isinstance(per_step, list) or not per_step:
        raise ValueError("protocol must declare non-empty compared.per_frame and compared.per_step")
    tracked_frames = int(protocol.get("tracked_frames", 0))
    if tracked_frames < 2:
        raise ValueError("protocol tracked_frames must be at least two")
    sample = protocol.get("sample")
    if not isinstance(sample, Mapping):
        raise ValueError("protocol is missing sample")
    return {
        "schema": SCHEMA,
        "project": "03-als-full",
        "protocol": {
            "version": int(protocol.get("version", 0)),
            "scenario": protocol.get("scenario"),
            "harness": protocol.get("harness"),
            "protocol_path": protocol_path,
            "sha256": protocol_sha256,
        },
        "golden": {
            "tracked_frames": tracked_frames,
            "physics_steps": tracked_frames - 1,
            "per_frame_fields": list(per_frame),
            "per_step_fields": list(per_step),
            "per_body_per_frame": compared.get("per_body_per_frame"),
            "observations": compared.get("observations"),
            "sample": {
                "sessions": int(sample.get("sessions", 0)),
                "runs_per_side_per_session": int(sample.get("runs_per_side_per_session", 0)),
                "min_valid_runs_per_side": int(sample.get("min_valid_runs_per_side", 0)),
            },
            "required_flags": ["render_ready", "game_thread_anim"],
            "margins": protocol.get("margins"),
            "rule": protocol.get("rule"),
        },
    }


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Extract the project 03 core protocol v4 golden manifest")
    parser.add_argument("protocol", nargs="?", type=Path, default=DEFAULT_PROTOCOL)
    parser.add_argument("--output", "-o", type=Path, help="write JSON instead of stdout")
    parser.add_argument("--check", type=Path, help="compare the generated manifest with an existing fixture")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    protocol = args.protocol.resolve()
    try:
        payload = json.loads(protocol.read_text(encoding="utf-8"))
        if not isinstance(payload, Mapping):
            raise ValueError("protocol JSON must be an object")
        # Keep the fixture portable across worktrees and CI checkout roots.
        protocol_label = "tools/als-reconstruction/procedures/core-protocol-v4.json" if protocol.name == "core-protocol-v4.json" else protocol.as_posix()
        manifest = extract(payload, sha256(protocol), protocol_path=protocol_label)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"golden extraction failed: {exc}", file=sys.stderr)
        return 2
    encoded = json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if args.check:
        expected = args.check.resolve().read_text(encoding="utf-8")
        if expected != encoded:
            print(f"golden fixture differs: {args.check}", file=sys.stderr)
            return 1
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(encoded, encoding="utf-8", newline="\n")
    else:
        print(encoded, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
