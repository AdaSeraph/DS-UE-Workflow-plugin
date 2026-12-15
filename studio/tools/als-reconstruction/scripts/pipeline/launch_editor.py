"""Launch a UE 5.8 editor for a reconstruction project with its MCP server on a given port (filesystem/process step, not MCP).

Usage: py -3 launch_editor.py <ProjectFile.uproject> <port> [--wait] [--map=<long package name>] [--build-cache]

- DDC is redirected to D:/ALSRecon/DDC (UE-LocalDataCachePath) because C: is nearly full on the reference machine.
- The editor is started detached; with --wait the script blocks until the MCP server answers `initialize`.
- It refuses to start if something already answers on the port (never two editors on one port).
- --map opens that map at startup (the editor's command-line map, which takes precedence over the project's
  EditorStartupMap: UnrealEdMisc.cpp, "Load startup map"). Neither project config is changed. Used to start both
  editors the same way where the projects' startup maps differ (the target's is the reconstructed Playground, set by
  spec/project-config.json; the reference host project has no startup map): D-10 lit-capture evidence.
- --build-cache: the derived-data cache root is <ALSR_DDC>/build-session, a cache used only while assets are built and
  thrown away afterwards. pipeline.py sanitize and build refuse any other editor. Derived data computed while assets
  were still being changed must never reach the cache later sessions read (references/deviations.md § Found and fixed:
  stale animation derived data). After the build, stop this editor and launch without --build-cache.
"""
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from mcp_client import Mcp, McpError  # noqa: E402

ENGINE = os.environ.get('UE_ENGINE_DIR', 'D:/EpicGames/UE_5.8')
DDC = os.environ.get('ALSR_DDC', 'D:/ALSRecon/DDC')


def ddc_root(build_cache):
    """<ALSR_DDC>, or <ALSR_DDC>/build-session for an editor that builds (pipeline.BUILD_CACHE_DIR)."""
    return (DDC.rstrip('/\\') + '/build-session') if build_cache else DDC


def main():
    project, port = sys.argv[1], int(sys.argv[2])
    wait = '--wait' in sys.argv
    startup_map = next((a.split('=', 1)[1] for a in sys.argv if a.startswith('--map=')), None)
    probe = Mcp(port=port, timeout=5)
    try:
        probe.initialize()
        raise SystemExit(f'an MCP server already answers on port {port}; refusing to start another editor')
    except (McpError, OSError):
        pass
    # A forced stop leaves package-restore data behind, and the editor then blocks on a modal "restore packages" dialog.
    # Reconstruction projects never rely on autosaves (every stage re-derives from the spec), so archive it.
    restore = os.path.join(os.path.dirname(project), 'Saved', 'Autosaves', 'PackageRestoreData.json')
    if os.path.exists(restore):
        archive = os.path.join(os.path.dirname(restore), '_discarded_' + time.strftime('%Y%m%dT%H%M%S'))
        os.makedirs(archive, exist_ok=True)
        shutil.move(restore, os.path.join(archive, 'PackageRestoreData.json'))
        print('archived stale package-restore data to', archive)
    ddc = ddc_root('--build-cache' in sys.argv)
    env = dict(os.environ)
    env['UE-LocalDataCachePath'] = ddc
    os.makedirs(ddc, exist_ok=True)
    print('derived-data cache:', ddc)
    exe = os.path.join(ENGINE, 'Engine', 'Binaries', 'Win64', 'UnrealEditor.exe')
    args = [exe, project] + ([startup_map] if startup_map else []) + ['-ModelContextProtocolStartServer', f'-ModelContextProtocolPort={port}', '-NoLiveCoding', '-nosplash', '-unattended',
            '-log', f'-abslog={os.path.join(os.path.dirname(project), "Saved", "Logs", f"editor_mcp_{port}.log")}']
    flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    proc = subprocess.Popen(args, env=env, creationflags=flags, close_fds=True)
    print('started pid', proc.pid, ' '.join(args))
    if wait:
        Mcp(port=port, timeout=30).wait_ready(1800)
        print('MCP ready on port', port)


if __name__ == '__main__':
    main()
