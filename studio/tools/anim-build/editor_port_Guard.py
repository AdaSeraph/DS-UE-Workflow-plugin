"""Start, stop, and inspect one Unreal Editor selected by MCP port.

The guard deliberately matches the editor command line before taking any
action.  This makes it safe to use while several projects are running on the
same machine.  It never issues a process-name-wide stop.

Examples::

    python editor_port_Guard.py start --project D:/Game/Game.uproject --port 8011
    python editor_port_Guard.py status --port 8011
    python editor_port_Guard.py stop --port 8011 --project D:/Game/Game.uproject
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Optional, Sequence

try:
    import psutil  # type: ignore
except ImportError:  # pragma: no cover - optional on the target machines
    psutil = None


DEFAULT_PORT = 8011
DEFAULT_WAIT_SECONDS = 180.0
PORT_ARGUMENT = re.compile(r"(?:^|\s)-ModelContextProtocolPort(?:=|\s+)(\d+)(?:\s|$)", re.I)


@dataclass(frozen=True)
class ProcessInfo:
    """Small, serialisable view of an editor process."""

    pid: int
    name: str
    cmdline: str


def _command_line(value: object) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, (list, tuple)):
        return " ".join(str(part) for part in value)
    return ""


def _normalise(value: str) -> str:
    return os.path.normcase(os.path.abspath(value)).replace("/", "\\")


def _iter_psutil_processes() -> Iterable[ProcessInfo]:
    if psutil is None:
        return ()
    result: List[ProcessInfo] = []
    try:
        processes = psutil.process_iter(["pid", "name", "cmdline"])
    except Exception:
        return ()
    for process in processes:
        try:
            info = process.info
            result.append(
                ProcessInfo(
                    pid=int(info.get("pid", 0)),
                    name=str(info.get("name") or ""),
                    cmdline=_command_line(info.get("cmdline")),
                )
            )
        except (psutil.Error, OSError, ValueError, TypeError):
            continue
    return result


def _iter_powershell_processes() -> Iterable[ProcessInfo]:
    """Fallback process enumeration for a Windows host without psutil."""
    if os.name != "nt":
        return ()
    command = (
        "Get-CimInstance Win32_Process -Filter \"Name='UnrealEditor.exe'\" | "
        "Select-Object ProcessId,Name,CommandLine | ConvertTo-Json -Compress"
    )
    try:
        completed = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
            check=False,
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        return ()
    if completed.returncode != 0 or not completed.stdout.strip():
        return ()
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        return ()
    rows = payload if isinstance(payload, list) else [payload]
    return tuple(
        ProcessInfo(
            pid=int(row.get("ProcessId", 0)),
            name=str(row.get("Name", "")),
            cmdline=str(row.get("CommandLine", "")),
        )
        for row in rows
        if isinstance(row, dict) and row.get("ProcessId")
    )


def iter_editor_processes() -> Iterable[ProcessInfo]:
    """Yield visible Unreal Editor processes without raising on access denial."""
    processes = tuple(_iter_psutil_processes())
    if processes:
        return tuple(
            process
            for process in processes
            if process.name.lower().endswith("unrealeditor.exe")
            or "unrealeditor.exe" in process.cmdline.lower()
        )
    return tuple(_iter_powershell_processes())


def _port_in_command_line(cmdline: str, port: Optional[int]) -> bool:
    if port is None:
        return True
    match = PORT_ARGUMENT.search(cmdline)
    return bool(match and int(match.group(1)) == int(port))


def _project_in_command_line(cmdline: str, project: Optional[str]) -> bool:
    if not project:
        return True
    normalised_cmdline = cmdline.replace("/", "\\").casefold()
    full_path = _normalise(project).casefold()
    if full_path in normalised_cmdline:
        return True
    # Command lines are sometimes shortened to the project directory or file.
    project_path = Path(project)
    candidates = {project_path.name.casefold(), project_path.stem.casefold()}
    return any(candidate and candidate in normalised_cmdline for candidate in candidates)


def find_editor_processes(
    *, port: Optional[int] = None, project: Optional[str] = None
) -> List[ProcessInfo]:
    """Find only editors matching every supplied selector."""
    if port is None and not project:
        raise ValueError("at least one of port or project is required")
    return [
        process
        for process in iter_editor_processes()
        if _port_in_command_line(process.cmdline, port)
        and _project_in_command_line(process.cmdline, project)
    ]


def port_is_listening(port: int, host: str = "127.0.0.1") -> bool:
    """Return whether a TCP listener currently occupies *port*."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.25)
        return sock.connect_ex((host, int(port))) == 0


def wait_for_processes_exit(
    processes: Sequence[ProcessInfo], timeout: float = DEFAULT_WAIT_SECONDS, interval: float = 1.0
) -> bool:
    """Wait until the supplied PIDs disappear, returning False on timeout."""
    pids = {process.pid for process in processes if process.pid > 0}
    deadline = time.monotonic() + max(0.0, timeout)
    while pids and time.monotonic() <= deadline:
        alive = {process.pid for process in iter_editor_processes() if process.pid in pids}
        if not alive:
            return True
        time.sleep(max(0.05, interval))
    return not pids or not {process.pid for process in iter_editor_processes() if process.pid in pids}


def _terminate_pid(pid: int, timeout: float) -> bool:
    """Gracefully terminate one already-selected PID, escalating by PID only."""
    if psutil is not None:
        try:
            process = psutil.Process(pid)
            process.terminate()
            process.wait(timeout=max(0.1, timeout))
            return True
        except psutil.TimeoutExpired:
            try:
                process.kill()
                process.wait(timeout=max(0.1, timeout))
                return True
            except (psutil.Error, OSError):
                return False
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            return True
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        return True
    except OSError:
        if os.name != "nt":
            return False
        try:
            subprocess.run(["taskkill", "/PID", str(pid), "/T"], check=False)
        except OSError:
            return False
    return wait_for_processes_exit([ProcessInfo(pid, "UnrealEditor.exe", "")], timeout=timeout)


def stop_editor(
    *, port: Optional[int] = None, project: Optional[str] = None, timeout: float = DEFAULT_WAIT_SECONDS
) -> List[int]:
    """Stop matching editors and return the selected PIDs."""
    processes = find_editor_processes(port=port, project=project)
    stopped: List[int] = []
    for process in processes:
        if _terminate_pid(process.pid, timeout=min(timeout, 30.0)):
            stopped.append(process.pid)
    if processes and not wait_for_processes_exit(processes, timeout=timeout):
        raise TimeoutError("timed out waiting for selected UnrealEditor.exe process(es) to exit")
    return stopped


def build_editor_command(
    engine: str, project: str, port: int, extra_args: Sequence[str] = ()
) -> List[str]:
    executable = os.path.join(engine, "Engine", "Binaries", "Win64", "UnrealEditor.exe")
    return [
        executable,
        os.path.abspath(project),
        "-ModelContextProtocolStartServer",
        f"-ModelContextProtocolPort={int(port)}",
        "-NoSound",
        *extra_args,
    ]


def start_editor(
    *,
    engine: str,
    project: str,
    port: int,
    extra_args: Sequence[str] = (),
    pid_file: Optional[str] = None,
    wait_seconds: float = 0.0,
) -> int:
    """Start an editor only when the requested port has no matching editor."""
    project = os.path.abspath(project)
    if not os.path.isfile(project):
        raise FileNotFoundError(f"uproject not found: {project}")
    executable = build_editor_command(engine, project, port, extra_args)[0]
    if not os.path.isfile(executable):
        raise FileNotFoundError(f"UnrealEditor.exe not found: {executable}")

    existing = find_editor_processes(port=port)
    if existing:
        matching_project = [process for process in existing if _project_in_command_line(process.cmdline, project)]
        if matching_project:
            return matching_project[0].pid
        raise RuntimeError(f"MCP port {port} is already used by another UnrealEditor.exe")
    if port_is_listening(port):
        raise RuntimeError(f"MCP port {port} is already occupied by another process")

    flags = 0
    if os.name == "nt":
        flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(
            subprocess, "CREATE_NO_WINDOW", 0
        )
    process = subprocess.Popen(
        build_editor_command(engine, project, port, extra_args),
        cwd=os.path.dirname(project),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=flags,
        close_fds=os.name != "nt",
    )
    if pid_file:
        Path(pid_file).parent.mkdir(parents=True, exist_ok=True)
        Path(pid_file).write_text(
            json.dumps({"pid": process.pid, "port": int(port), "project": project}, indent=2),
            encoding="utf-8",
        )
    if wait_seconds > 0:
        deadline = time.monotonic() + wait_seconds
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError(f"UnrealEditor.exe exited early with code {process.returncode}")
            if port_is_listening(port):
                break
            time.sleep(0.5)
    return int(process.pid)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="action", required=True)

    def add_selectors(subparser: argparse.ArgumentParser) -> None:
        subparser.add_argument("--port", type=int, help="MCP port to match")
        subparser.add_argument("--project", help="uproject path or project directory to match")

    start = subparsers.add_parser("start", help="start an editor for one project and MCP port")
    start.add_argument("--engine", required=True, help="UE installation root")
    start.add_argument("--project", required=True, help=".uproject path")
    start.add_argument("--port", type=int, required=True)
    start.add_argument("--extra-arg", action="append", default=[], dest="extra_args")
    start.add_argument("--pid-file")
    start.add_argument("--wait", type=float, default=0.0, dest="wait_seconds")

    for name in ("stop", "status"):
        subparser = subparsers.add_parser(name, help=f"{name} a selected editor")
        add_selectors(subparser)
        subparser.set_defaults(action=name)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.action == "start":
            pid = start_editor(
                engine=args.engine,
                project=args.project,
                port=args.port,
                extra_args=args.extra_args,
                pid_file=args.pid_file,
                wait_seconds=args.wait_seconds,
            )
            print(f"EDITOR STARTED pid={pid} port={args.port}")
            return 0
        processes = find_editor_processes(port=args.port, project=args.project)
        if args.action == "status":
            if processes:
                for process in processes:
                    print(f"EDITOR RUNNING pid={process.pid} port={args.port or 'any'} {process.cmdline}")
                return 0
            print("EDITOR NOT RUNNING")
            return 1
        stopped = stop_editor(port=args.port, project=args.project)
        print("EDITOR STOPPED" + (f" pid={','.join(str(pid) for pid in stopped)}" if stopped else ""))
        return 0
    except (FileNotFoundError, RuntimeError, TimeoutError, ValueError) as error:
        print(f"editor_port_Guard: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
