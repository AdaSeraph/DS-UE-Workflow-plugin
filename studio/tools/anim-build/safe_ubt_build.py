"""Serialize Unreal Build Tool invocations and retry transient file locks.

The wrapper is intentionally conservative.  It obtains the global compile
lock before the host lock, waits for the selected MCP editor to exit, checks
the host plugin DLL, and invokes only the requested Unreal modules.  A stale
lock is reclaimed after the PID recorded in it no longer exists.

Typical use::

    python safe_ubt_build.py --project D:/Game/Game.uproject --engine D:/UE_5.8 \
        --port 8011 --module AnimBuildRuntime --module AnimBuildEditor
"""

from __future__ import annotations

import argparse
import contextlib
import errno
import json
import os
import re
import socket
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterator, List, Optional, Sequence, TextIO, Tuple


DEFAULT_LOCK_DIR = r"D:\AnmationBP\_distill\.locks"
DEFAULT_ENGINE = r"D:\UE_5.8"
DEFAULT_WAIT_SECONDS = 45 * 60
DEFAULT_POLL_SECONDS = 5.0
DEFAULT_RETRY_SECONDS = 10.0
DEFAULT_RETRIES = 12
TRANSIENT_MARKERS = (
    "mutex",
    "lnk1104",
    "being used by another process",
    "ubaserver",
    "uba server",
)


class LockTimeoutError(TimeoutError):
    """Raised when an active compile lock does not clear in time."""


def _pid_is_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes

            handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
            if not handle:
                return False
            try:
                code = ctypes.c_ulong()
                ok = ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
                return bool(ok and code.value == 259)
            finally:
                ctypes.windll.kernel32.CloseHandle(handle)
        except (AttributeError, OSError):
            pass
    try:
        os.kill(pid, 0)
    except (ProcessLookupError, PermissionError):
        return isinstance(sys.exc_info()[1], PermissionError)
    except OSError:
        return False
    return True


def _read_lock_pid(path: Path) -> Optional[int]:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    first_line = text.splitlines()[0] if text.splitlines() else text
    match = re.search(r"(?:^|\b)pid\s*[:=]\s*(\d+)", first_line, re.I)
    if match:
        return int(match.group(1))
    try:
        payload = json.loads(text)
        return int(payload["pid"]) if isinstance(payload, dict) and payload.get("pid") else None
    except (ValueError, TypeError, json.JSONDecodeError):
        return None


def _lock_metadata(lock_name: str) -> str:
    return json.dumps(
        {"pid": os.getpid(), "timestamp": time.time(), "lock": lock_name},
        separators=(",", ":"),
    ) + "\n"


@dataclass
class FileProcessLock:
    """An atomic lock file with stale-owner recovery."""

    path: Path
    timeout: float = DEFAULT_WAIT_SECONDS
    poll_interval: float = DEFAULT_POLL_SECONDS
    output: TextIO = sys.stdout

    def acquire(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        deadline = time.monotonic() + max(0.0, self.timeout)
        while True:
            try:
                descriptor = os.open(
                    str(self.path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644
                )
            except FileExistsError:
                owner = _read_lock_pid(self.path)
                if owner is None or not _pid_is_alive(owner):
                    try:
                        self.path.unlink()
                    except FileNotFoundError:
                        continue
                    except OSError:
                        # Another waiter may have reclaimed it.  Re-check atomically.
                        pass
                    continue
                if time.monotonic() >= deadline:
                    raise LockTimeoutError(f"timed out waiting for lock {self.path} (pid {owner})")
                print(f"[lock] waiting for {self.path} held by pid {owner}", file=self.output, flush=True)
                time.sleep(max(0.05, self.poll_interval))
                continue
            except OSError as error:
                if error.errno != errno.EEXIST:
                    raise
                continue

            try:
                os.write(descriptor, _lock_metadata(self.path.name).encode("utf-8"))
            finally:
                os.close(descriptor)
            return

    def release(self) -> None:
        try:
            owner = _read_lock_pid(self.path)
            if owner in (None, os.getpid()):
                self.path.unlink()
        except FileNotFoundError:
            return

    def __enter__(self) -> "FileProcessLock":
        self.acquire()
        return self

    def __exit__(self, exc_type: object, exc_value: object, traceback: object) -> None:
        self.release()


@contextlib.contextmanager
def compile_locks(
    *,
    lock_dir: Path,
    host_name: str,
    timeout: float,
    poll_interval: float,
    output: TextIO = sys.stdout,
) -> Iterator[Tuple[Path, Path]]:
    """Acquire global and host locks in a fixed order and release both safely."""
    safe_host = re.sub(r"[^A-Za-z0-9_.-]+", "_", host_name).strip("._") or "project"
    global_lock = FileProcessLock(lock_dir / "ubt_compile.lock", timeout, poll_interval, output)
    host_lock = FileProcessLock(lock_dir / f"host_{safe_host}.lock", timeout, poll_interval, output)
    with global_lock:
        with host_lock:
            yield global_lock.path, host_lock.path


def _process_matches_editor(
    cmdline: str, *, port: Optional[int], project: Optional[str]
) -> bool:
    if port is not None:
        match = re.search(r"-ModelContextProtocolPort=(\d+)", cmdline, re.I)
        if not match or int(match.group(1)) != int(port):
            return False
    if project:
        command = cmdline.replace("/", "\\").casefold()
        project_path = os.path.normcase(os.path.abspath(project)).replace("/", "\\").casefold()
        if project_path not in command:
            project_name = Path(project).stem.casefold()
            if project_name and project_name not in command:
                return False
    return True


def _matching_editor_pids(port: Optional[int], project: Optional[str]) -> List[int]:
    try:
        from editor_port_Guard import iter_editor_processes
    except ImportError:
        sibling = Path(__file__).resolve().parent
        if str(sibling) not in sys.path:
            sys.path.insert(0, str(sibling))
        from editor_port_Guard import iter_editor_processes
    return [
        process.pid
        for process in iter_editor_processes()
        if _process_matches_editor(process.cmdline, port=port, project=project)
    ]


def wait_for_editor_exit(
    *, port: Optional[int], project: Optional[str], timeout: float, poll_interval: float, output: TextIO
) -> None:
    deadline = time.monotonic() + max(0.0, timeout)
    while True:
        pids = _matching_editor_pids(port, project)
        if not pids:
            return
        if time.monotonic() >= deadline:
            raise TimeoutError(f"editor process(es) still running for port/project: {pids}")
        print(f"[editor] waiting for selected UnrealEditor.exe PID(s) {pids} to exit", file=output, flush=True)
        time.sleep(max(0.05, poll_interval))


def wait_for_writable(path: Path, *, timeout: float, poll_interval: float, output: TextIO) -> None:
    """Wait for a plugin DLL to be writable, tolerating transient editor handles."""
    if not path.exists():
        return
    deadline = time.monotonic() + max(0.0, timeout)
    while True:
        try:
            with path.open("ab"):
                return
        except OSError as error:
            if error.errno not in (errno.EACCES, errno.EPERM, errno.EBUSY, errno.ETXTBSY):
                raise
            if time.monotonic() >= deadline:
                raise TimeoutError(f"timed out waiting for writable DLL: {path}") from error
            print(f"[dll] waiting for handle release {path}", file=output, flush=True)
            time.sleep(max(0.05, poll_interval))


def build_command(
    *,
    engine: str,
    project: str,
    target: str,
    modules: Sequence[str],
    extra_args: Sequence[str] = (),
) -> List[str]:
    build_bat = os.path.join(engine, "Engine", "Build", "BatchFiles", "Build.bat")
    command = [build_bat, target, "Win64", "Development", f"-Project={os.path.abspath(project)}"]
    command.extend(f"-Module={module}" for module in modules)
    command.extend(("-WaitMutex", "-NoHotReloadFromIDE"))
    command.extend(extra_args)
    if os.name == "nt":
        # cmd.exe is required to execute a .bat file directly on Windows.
        return ["cmd.exe", "/d", "/c", *command]
    return command


def _transient_output(output: str) -> bool:
    lowered = output.casefold()
    if "othercompilationerror" in lowered or re.search(r":\s*(?:fatal\s+)?error\s+c\d+", lowered):
        return False
    if "ubaserver" in lowered:
        return any(token in lowered for token in ("mutex", "used by", "unable to start", "uba server failed"))
    return any(marker in lowered for marker in TRANSIENT_MARKERS if marker != "ubaserver")


def run_build(
    command: Sequence[str],
    *,
    retries: int = DEFAULT_RETRIES,
    retry_delay: float = DEFAULT_RETRY_SECONDS,
    output: TextIO = sys.stdout,
    runner: Optional[Callable[..., subprocess.CompletedProcess[str]]] = None,
) -> int:
    """Run UBT, retrying only recognized mutex/Uba/DLL contention failures."""
    runner = runner or subprocess.run
    attempts = 0
    while True:
        attempts += 1
        print(f"[build] attempt {attempts}/{retries + 1}: {' '.join(command)}", file=output, flush=True)
        completed = runner(
            list(command),
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        log = completed.stdout or ""
        if log:
            print(log, file=output, end="" if log.endswith("\n") else "\n", flush=True)
        if completed.returncode == 0:
            return 0
        if attempts > retries or not _transient_output(log):
            return int(completed.returncode)
        print(f"[build] transient lock failure, retrying in {retry_delay:g}s", file=output, flush=True)
        time.sleep(max(0.0, retry_delay))


def _default_host_name(project: str) -> str:
    project_path = Path(project)
    return project_path.parent.name or project_path.stem


def _default_dll(project: str) -> Path:
    project_path = Path(project).resolve()
    return project_path.parent / "Plugins" / "AnimLoco" / "Binaries" / "Win64" / "UnrealEditor-AnimBuildEditor.dll"


def execute_build(
    *,
    engine: str,
    project: str,
    target: str,
    modules: Sequence[str],
    port: Optional[int],
    lock_dir: Path,
    host_name: Optional[str] = None,
    dll_path: Optional[Path] = None,
    wait_timeout: float = DEFAULT_WAIT_SECONDS,
    poll_interval: float = DEFAULT_POLL_SECONDS,
    retries: int = DEFAULT_RETRIES,
    retry_delay: float = DEFAULT_RETRY_SECONDS,
    extra_args: Sequence[str] = (),
    output: TextIO = sys.stdout,
    runner: Optional[Callable[..., subprocess.CompletedProcess[str]]] = None,
) -> int:
    project = os.path.abspath(project)
    host_name = host_name or _default_host_name(project)
    dll_path = dll_path or _default_dll(project)
    command = build_command(
        engine=engine,
        project=project,
        target=target,
        modules=modules,
        extra_args=extra_args,
    )
    with compile_locks(
        lock_dir=Path(lock_dir),
        host_name=host_name,
        timeout=wait_timeout,
        poll_interval=poll_interval,
        output=output,
    ):
        wait_for_editor_exit(
            port=port,
            project=project,
            timeout=wait_timeout,
            poll_interval=poll_interval,
            output=output,
        )
        wait_for_writable(Path(dll_path), timeout=wait_timeout, poll_interval=poll_interval, output=output)
        return run_build(
            command,
            retries=retries,
            retry_delay=retry_delay,
            output=output,
            runner=runner,
        )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", default=DEFAULT_ENGINE, help="UE installation root")
    parser.add_argument("--project", required=True, help="path to the .uproject file")
    parser.add_argument("--target", default="UnrealEditor", help="UBT target")
    parser.add_argument("--module", action="append", dest="modules", default=[])
    parser.add_argument(
        "--modules",
        nargs="+",
        dest="module_list",
        help="module names, as an alternative to repeated --module",
    )
    parser.add_argument("--port", type=int, help="MCP port whose editor must be stopped")
    parser.add_argument("--lock-dir", default=DEFAULT_LOCK_DIR)
    parser.add_argument("--host-lock", dest="host_name", help="host name for host_<name>.lock")
    parser.add_argument("--dll", dest="dll_path", help="AnimBuildEditor DLL to check")
    parser.add_argument("--wait-timeout", type=float, default=DEFAULT_WAIT_SECONDS)
    parser.add_argument("--poll-seconds", type=float, default=DEFAULT_POLL_SECONDS)
    parser.add_argument("--retries", type=int, default=DEFAULT_RETRIES)
    parser.add_argument("--retry-delay", type=float, default=DEFAULT_RETRY_SECONDS)
    parser.add_argument("--extra-arg", action="append", default=[], dest="extra_args")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _parser().parse_args(argv)
    modules = list(args.modules)
    if args.module_list:
        modules.extend(args.module_list)
    if not modules:
        modules = ["AnimBuildRuntime", "AnimBuildEditor"]
    try:
        return execute_build(
            engine=args.engine,
            project=args.project,
            target=args.target,
            modules=modules,
            port=args.port,
            lock_dir=Path(args.lock_dir),
            host_name=args.host_name,
            dll_path=Path(args.dll_path) if args.dll_path else None,
            wait_timeout=args.wait_timeout,
            poll_interval=args.poll_seconds,
            retries=max(0, args.retries),
            retry_delay=max(0.0, args.retry_delay),
            extra_args=args.extra_args,
        )
    except (FileNotFoundError, LockTimeoutError, TimeoutError, OSError) as error:
        print(f"safe_ubt_build: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
