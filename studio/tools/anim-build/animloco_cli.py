"""AnimLoco Studio command-line entry point.

This wrapper keeps legacy project commands and phase-seven Studio operations on explicit,
testable paths. AnimLoco Studio owns MCP port 8017. Compilation delegates to
``safe_ubt_build.py``, so an editor launch cannot race an in-flight UBT build.
The ``golden`` command extracts the checked-in core protocol v4 contract and
can run without an Unreal installation.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Sequence


PROJECT_ID = "03-als-full"
DEFAULT_PORT = 8013
ALLOWED_PORTS = (8013, 8023)
ANIMLOCO_PORT = 8017
ANIMLOCO_ENGINE = Path(os.environ.get("ANIMLOCO_ENGINE", r"D:\UE_5.8"))
SCRIPT_DIR = Path(__file__).resolve().parent
LAUNCH_EDITOR = SCRIPT_DIR.parent / "als-reconstruction" / "scripts" / "pipeline" / "launch_editor.py"
UBT_BUILDER = SCRIPT_DIR / "safe_ubt_build.py"
GOLDEN_EXTRACTOR = SCRIPT_DIR / "extract_v4_golden.py"


class Project03Error(ValueError):
    """Invalid project 03 CLI input."""


class AnimLocoCliError(ValueError):
    """Invalid AnimLoco Studio CLI input."""


def validate_port(port: int = DEFAULT_PORT) -> int:
    try:
        value = int(port)
    except (TypeError, ValueError) as exc:
        raise Project03Error("project 03 MCP port must be an integer") from exc
    if value not in ALLOWED_PORTS:
        raise Project03Error("project 03 requires exclusive MCP port 8013 or comparison port 8023")
    return value


def resolve_project(value: str | Path) -> Path:
    path = Path(value).expanduser().resolve()
    if path.is_file():
        if path.suffix.lower() != ".uproject":
            raise Project03Error(f"project is not a .uproject file: {path}")
        return path
    if not path.is_dir():
        raise Project03Error(f"project directory does not exist: {path}")
    preferred = path / f"{path.name}.uproject"
    if preferred.is_file():
        return preferred
    candidates = sorted(path.glob("*.uproject"))
    if len(candidates) == 1:
        return candidates[0]
    if not candidates:
        raise Project03Error(f"no .uproject file found in {path}")
    raise Project03Error(f"multiple .uproject files found in {path}; pass the file explicitly")


def endpoint(port: int) -> str:
    validate_port(port)
    return f"http://127.0.0.1:{port}/mcp"


def validate_animloco_port(port: int = ANIMLOCO_PORT) -> int:
    """AnimLoco is isolated to the Studio's 8017 editor endpoint."""
    try:
        value = int(port)
    except (TypeError, ValueError) as exc:
        raise AnimLocoCliError("AnimLoco MCP port must be an integer") from exc
    if value != ANIMLOCO_PORT:
        raise AnimLocoCliError(f"AnimLoco requires exclusive MCP port {ANIMLOCO_PORT}")
    return value


def _editor_guard():
    sys.path.insert(0, str(SCRIPT_DIR))
    import editor_port_Guard

    return editor_port_Guard


def _modern_project(value: str | Path) -> Path:
    try:
        return resolve_project(value)
    except Project03Error as exc:
        raise AnimLocoCliError(str(exc)) from exc


def _modern_editor(args: argparse.Namespace) -> int:
    validate_animloco_port(args.port)
    guard = _editor_guard()
    project = _modern_project(args.project) if getattr(args, "project", None) else None
    if args.editor_action == "status":
        processes = guard.find_editor_processes(port=ANIMLOCO_PORT, project=str(project) if project else None)
        payload = {
            "port": ANIMLOCO_PORT,
            "running": bool(processes),
            "processes": [process.__dict__ for process in processes],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0 if processes else 1
    if args.editor_action == "stop":
        stopped = guard.stop_editor(port=ANIMLOCO_PORT, project=str(project) if project else None)
        print(json.dumps({"port": ANIMLOCO_PORT, "stopped": stopped}, indent=2))
        return 0
    if project is None:
        raise AnimLocoCliError("editor start requires --project")
    engine = Path(args.engine or ANIMLOCO_ENGINE)
    if args.dry_run:
        command = guard.build_editor_command(str(engine), str(project), ANIMLOCO_PORT, args.extra_arg)
        print(json.dumps({"project": str(project), "port": ANIMLOCO_PORT, "command": command}, indent=2))
        return 0
    pid = guard.start_editor(
        engine=str(engine), project=str(project), port=ANIMLOCO_PORT,
        extra_args=args.extra_arg, wait_seconds=args.wait,
    )
    print(json.dumps({"port": ANIMLOCO_PORT, "pid": pid, "project": str(project)}, indent=2))
    return 0


def _modern_build_plugin(args: argparse.Namespace) -> int:
    validate_animloco_port(args.port)
    project = _modern_project(args.project)
    command = [sys.executable, str(UBT_BUILDER), "--project", str(project), "--engine", str(args.engine or ANIMLOCO_ENGINE), "--port", str(ANIMLOCO_PORT), "--module", "AnimBuildRuntime", "--module", "AnimBuildEditor"]
    if args.dry_run:
        print(json.dumps({"project": str(project), "port": ANIMLOCO_PORT, "command": command}, indent=2))
        return 0
    return _run(command)


def _modern_scaffold(args: argparse.Namespace) -> int:
    source = _modern_project(args.source)
    destination = Path(args.destination).expanduser().resolve()
    output = destination / f"{destination.name}.uproject"
    if args.dry_run:
        print(json.dumps({"source": str(source), "destination": str(destination), "copy": [".uproject", "Config"], "target": str(output)}, indent=2))
        return 0
    destination.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, output)
    config = source.parent / "Config"
    if config.is_dir():
        shutil.copytree(config, destination / "Config", dirs_exist_ok=True)
    print(json.dumps({"project": str(output), "copied": [".uproject", "Config"]}, indent=2))
    return 0


def _modern_script_command(args: argparse.Namespace, action: str) -> int:
    validate_animloco_port(args.port)
    project = _modern_project(args.project)
    if not args.script:
        raise AnimLocoCliError(f"{action} requires --script for editor-side execution")
    command = [sys.executable, str(SCRIPT_DIR / "run_editor.py"), str(args.script), "--url", endpoint(ANIMLOCO_PORT), "--may-write", "/Game/_AnimBuild/"]
    if args.params:
        command.extend(["--params", args.params])
    if args.dry_run:
        print(json.dumps({"project": str(project), "port": ANIMLOCO_PORT, "command": command}, indent=2))
        return 0
    return _run(command)


def _modern_synthesize(args: argparse.Namespace) -> int:
    validate_animloco_port(args.port)
    command = [sys.executable, str(SCRIPT_DIR / "traversal_synthesizer.py"), str(args.input)]
    if args.output:
        command.extend(["--output", str(args.output)])
    if args.dry_run:
        print(json.dumps({"port": ANIMLOCO_PORT, "command": command}, indent=2))
        return 0
    return _run(command)


def _modern_verify(args: argparse.Namespace) -> int:
    validate_animloco_port(args.port)
    report = Path(args.report).expanduser().resolve()
    if not report.is_file():
        print(json.dumps({"report": str(report), "status": "UNTESTED", "error": "report does not exist"}, indent=2))
        return 1
    try:
        payload = json.loads(report.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"report": str(report), "status": "FAIL", "error": str(exc)}, indent=2))
        return 1
    status = str(payload.get("status", payload.get("result", "UNTESTED"))).upper() if isinstance(payload, dict) else "UNTESTED"
    print(json.dumps({"report": str(report), "status": status}, ensure_ascii=False, indent=2))
    return 0 if status == "PASS" else 1


def endpoint_ready(port: int, timeout: float = 1.0) -> bool:
    """Check the MCP initialize endpoint without creating a session."""

    url = endpoint(port)
    request = urllib.request.Request(
        url,
        data=json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "project03-probe", "version": "1"}},
            }
        ).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json", "Accept": "application/json, text/event-stream"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status == 200
    except (OSError, urllib.error.URLError):
        return False


def _run(command: Sequence[str], *, json_output: bool = False) -> int:
    if json_output:
        completed = subprocess.run(command, capture_output=True, text=True, check=False)
        payload = {"command": list(command), "returncode": completed.returncode, "stdout": completed.stdout, "stderr": completed.stderr}
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return completed.returncode
    return subprocess.run(command, check=False).returncode


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="animloco", description="AnimLoco Studio CLI with legacy project-03 commands")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="project 03 MCP port, 8013 primary or 8023 comparison")
    sub = parser.add_subparsers(dest="command", required=True)

    status = sub.add_parser("status", help="probe the project 03 MCP endpoint")
    status.add_argument("--port", dest="port", type=int, default=argparse.SUPPRESS)
    status.add_argument("--json", action="store_true")

    launch = sub.add_parser("launch", help="start UnrealEditor with project 03 MCP settings")
    launch.add_argument("--port", dest="port", type=int, default=argparse.SUPPRESS)
    launch.add_argument("project", type=Path)
    launch.add_argument("--wait", action="store_true")
    launch.add_argument("--build-cache", action="store_true")
    launch.add_argument("--map")
    launch.add_argument("--lock", type=Path, help="compile lock path, default <project>/Saved/ALSR/compile.lock")
    launch.add_argument("--dry-run", action="store_true")

    build = sub.add_parser("build", help="run UBT under the per-project compile lock")
    build.add_argument("--port", dest="port", type=int, default=argparse.SUPPRESS)
    build.add_argument("project", type=Path)
    build.add_argument("--target")
    build.add_argument("--ubt")
    build.add_argument("--lock", type=Path)
    build.add_argument("--host-lock", type=Path)
    build.add_argument("--stale-after", type=float, default=6 * 60 * 60)
    build.add_argument("--wait-seconds", type=float, default=45 * 60)
    build.add_argument("--poll-seconds", type=float, default=5)
    build.add_argument("--break-stale", action="store_true")
    build.add_argument("--dry-run", action="store_true")
    build.add_argument("--json", action="store_true")

    editor = sub.add_parser("editor", help="start, stop, or inspect the AnimLoco editor on port 8017")
    editor_sub = editor.add_subparsers(dest="editor_action", required=True)
    editor_start = editor_sub.add_parser("start")
    editor_start.add_argument("--project", required=True, type=Path)
    editor_start.add_argument("--engine", type=Path)
    editor_start.add_argument("--port", type=int, default=ANIMLOCO_PORT)
    editor_start.add_argument("--extra-arg", action="append", default=[])
    editor_start.add_argument("--wait", type=float, default=0.0)
    editor_start.add_argument("--dry-run", action="store_true")
    for action in ("stop", "status"):
        editor_action = editor_sub.add_parser(action)
        editor_action.add_argument("--project", type=Path)
        editor_action.add_argument("--port", type=int, default=ANIMLOCO_PORT)

    build_plugin = sub.add_parser("build-plugin", help="module-scoped AnimBuildRuntime/AnimBuildEditor build")
    build_plugin.add_argument("--project", required=True, type=Path)
    build_plugin.add_argument("--engine", type=Path)
    build_plugin.add_argument("--port", type=int, default=ANIMLOCO_PORT)
    build_plugin.add_argument("--dry-run", action="store_true")

    scaffold = sub.add_parser("scaffold-sandbox", help="create a pure-blueprint sandbox shell from a source project")
    scaffold.add_argument("--source", required=True, type=Path)
    scaffold.add_argument("--destination", required=True, type=Path)
    scaffold.add_argument("--dry-run", action="store_true")

    for name in ("distill", "inject-combo"):
        modern = sub.add_parser(name, help=f"run an AnimLoco editor-side {name} script")
        modern.add_argument("--project", required=True, type=Path)
        modern.add_argument("--script", required=True, type=Path)
        modern.add_argument("--params", default="{}")
        modern.add_argument("--port", type=int, default=ANIMLOCO_PORT)
        modern.add_argument("--dry-run", action="store_true")

    synthesize = sub.add_parser("synthesize", help="synthesize traversal geometry offline")
    synthesize.add_argument("input", type=Path)
    synthesize.add_argument("--output", type=Path)
    synthesize.add_argument("--port", type=int, default=ANIMLOCO_PORT)
    synthesize.add_argument("--dry-run", action="store_true")

    verify = sub.add_parser("verify", help="inspect a saved AnimLoco verification report")
    verify.add_argument("--report", required=True, type=Path)
    verify.add_argument("--port", type=int, default=ANIMLOCO_PORT)

    golden = sub.add_parser("golden", aliases=["manifest"], help="extract the v4 golden manifest")
    golden.add_argument("--port", dest="port", type=int, default=argparse.SUPPRESS)
    golden.add_argument("--output", "-o", type=Path)
    golden.add_argument("--check", type=Path)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args, extra = parser.parse_known_args(argv)
    try:
        modern_commands = {"editor", "build-plugin", "scaffold-sandbox", "distill", "synthesize", "inject-combo", "verify"}
        if args.command in modern_commands:
            if args.command == "editor":
                return _modern_editor(args)
            if args.command == "build-plugin":
                return _modern_build_plugin(args)
            if args.command == "scaffold-sandbox":
                return _modern_scaffold(args)
            if args.command == "synthesize":
                return _modern_synthesize(args)
            if args.command == "verify":
                return _modern_verify(args)
            return _modern_script_command(args, args.command)
        validate_port(args.port)
        if args.command == "status":
            ready = endpoint_ready(args.port)
            data = {"project": PROJECT_ID, "port": args.port, "url": endpoint(args.port), "ready": ready}
            if args.json:
                print(json.dumps(data, indent=2, sort_keys=True))
            else:
                print(f"project 03 MCP {'ready' if ready else 'not ready'} on {data['url']}")
            return 0 if ready else 1
        if args.command in {"golden", "manifest"}:
            command = [sys.executable, str(GOLDEN_EXTRACTOR)]
            if args.output:
                command.extend(["--output", str(args.output)])
            if args.check:
                command.extend(["--check", str(args.check)])
            return _run(command)
        project = resolve_project(args.project)
        if args.command == "launch":
            lock_path = args.lock.expanduser().resolve() if args.lock else project.parent / "Saved" / "ALSR" / "compile.lock"
            if lock_path.exists():
                raise Project03Error(f"compile lock exists at {lock_path}; wait for UBT or clear it with safe_ubt_build.py --break-stale")
            command = [sys.executable, str(LAUNCH_EDITOR), str(project), str(args.port)]
            if args.wait:
                command.append("--wait")
            if args.build_cache:
                command.append("--build-cache")
            if args.map:
                command.append(f"--map={args.map}")
            if args.dry_run:
                print(json.dumps({"project": str(project), "port": args.port, "command": command}, indent=2))
                return 0
            if endpoint_ready(args.port):
                raise Project03Error(f"MCP endpoint already answers on port {args.port}")
            return _run(command)
        command = [sys.executable, str(UBT_BUILDER), str(project)]
        if args.target:
            command.extend(["--target", args.target])
        if args.ubt:
            command.extend(["--ubt", args.ubt])
        if args.lock:
            command.extend(["--lock", str(args.lock)])
        if args.host_lock:
            command.extend(["--host-lock", str(args.host_lock)])
        command.extend(["--stale-after", str(args.stale_after)])
        command.extend(["--wait-seconds", str(args.wait_seconds), "--poll-seconds", str(args.poll_seconds)])
        if args.break_stale:
            command.append("--break-stale")
        if args.dry_run:
            command.append("--dry-run")
        if args.json:
            command.append("--json")
        command.extend(extra)
        return _run(command)
    except (Project03Error, AnimLocoCliError) as exc:
        parser.error(str(exc))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
