"""Stop the editor serving a reconstruction project (process step, not asset work).

Usage: py -3 stop_editor.py <port> <ProjectFile.uproject> [--discard-unsaved=<prefix>[,<prefix>...]] [--force]

0. Checks that the process listening on <port> is the editor of <ProjectFile.uproject> (refuses otherwise).
1. Asks the editor to quit through MCP (ALSBridgeAssetToolset.QuitEditor) without discarding. If packages are unsaved
   it prints every one and stops there, unless --discard-unsaved names prefixes that cover ALL of them (e.g.
   /Game/ALSR/,/Temp/ for generated target assets that the pipeline rebuilds from the spec). A dirty package outside the
   given prefixes is never discarded. --discard-unsaved without prefixes is refused.
2. Waits up to 120 s for the process whose command line names <ProjectFile.uproject> to exit.
3. Only with --force: terminates that one process by PID. It never kills by image name, so other editors
   (e.g. the user's ALSRefactored editor) are never touched.
"""
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from mcp_client import Mcp, McpError  # noqa: E402


def editor_pids(project):
    ps = ("Get-CimInstance Win32_Process -Filter \"name='UnrealEditor.exe'\" | ForEach-Object { "
          "\"$($_.ProcessId)`t$($_.CommandLine)\" }")
    out = subprocess.run(['powershell', '-NoProfile', '-Command', ps], capture_output=True, text=True).stdout
    want = os.path.normcase(os.path.normpath(project))
    pids = []
    for line in out.splitlines():
        if '\t' in line:
            pid, cmd = line.split('\t', 1)
            if want in os.path.normcase(os.path.normpath(cmd.replace('"', ''))) or os.path.normcase(project) in os.path.normcase(cmd):
                pids.append(int(pid))
    return pids


def listening_pid(port):
    out = subprocess.run(['netstat', '-ano', '-p', 'TCP'], capture_output=True, text=True).stdout
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 5 and parts[1].endswith(f':{port}') and parts[3] == 'LISTENING':
            return int(parts[4])
    return None


def main():
    port, project = int(sys.argv[1]), sys.argv[2]
    prefixes = None
    for a in sys.argv[3:]:
        if a == '--discard-unsaved':
            raise SystemExit('--discard-unsaved needs the prefixes it may discard, e.g. --discard-unsaved=/Game/ALSR/,/Temp/')
        if a.startswith('--discard-unsaved='):
            prefixes = [p for p in a.split('=', 1)[1].split(',') if p]
    pid = listening_pid(port)
    pids = editor_pids(project)
    if pid is not None and pid not in pids:
        raise SystemExit(f'port {port} is served by pid {pid}, which is not the editor of {project} (editor pids: {pids}); refused')
    print(f'port {port}: pid {pid}, editor of {project}: {pids}')
    mcp = Mcp(port=port, timeout=30)
    try:
        r = mcp.bridge('ALSAgentBridge.ALSBridgeAssetToolset', 'QuitEditor', {'bDiscardUnsaved': False})
        data = r.get('Data') if isinstance(r.get('Data'), dict) else {}
        dirty = data.get('dirty_packages')
        print('QuitEditor:', r.get('Status'), r.get('Issues'))
        if r.get('Status') != 'PASS':
            if dirty is None:
                raise SystemExit('the editor reported unsaved packages but this bridge build does not list them; '
                                 'inspect them in the editor (or rebuild the bridge) before discarding')
            print('unsaved packages:', *dirty, sep='\n  ')
            outside = [p for p in dirty if not prefixes or not any(p.startswith(x) for x in prefixes)]
            if outside:
                raise SystemExit(f'{len(outside)} unsaved packages are outside the discardable prefixes {prefixes}; not stopped')
            r = mcp.bridge('ALSAgentBridge.ALSBridgeAssetToolset', 'QuitEditor', {'bDiscardUnsaved': True})
            print('QuitEditor (discard, all within', prefixes, '):', r.get('Status'), r.get('Issues'), r.get('Data'))
    except (McpError, OSError) as e:
        print('MCP quit request failed:', e)
    deadline = time.time() + 120
    while time.time() < deadline and editor_pids(project):
        time.sleep(2)
    left = editor_pids(project)
    if not left:
        print('editor stopped')
        return
    if '--force' in sys.argv:
        for pid in left:
            subprocess.run(['taskkill', '/PID', str(pid), '/F'], capture_output=True)
        print('force-stopped', left)
    else:
        raise SystemExit(f'editor still running (pids {left}); re-run with --force to terminate only these pids')


if __name__ == '__main__':
    main()
