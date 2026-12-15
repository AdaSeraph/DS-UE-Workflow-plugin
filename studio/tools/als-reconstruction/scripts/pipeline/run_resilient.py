"""Run pipeline.py build for each item of the given stages in its own process; if the editor dies, record the crash,
preserve the crash report, relaunch the editor and continue.

Usage: py -3 run_resilient.py <project_dir> <uproject> <port> <stage> [<stage> ...] [--rebuild] [--retry-crashed]

Dependency cycles (build-plan `ordering_issues`; B_Als_PlayerController <-> W_Als_Hud) cannot be ordered: the member
built first cannot resolve a reference to a partner that does not exist yet. After the pass, every cycle member that
failed in it (not crashed) is built once more if all its cycle partners are built (cold-cache rehearsal 2026-10-04: a
single fresh pass left W_Als_Hud FAIL, its cast target not yet created; repeated runs on the building project had hidden
it).

A crash is recorded on the item at once (status FAIL, "crashed": recipe sha + bridge build + crash report copy under
<project>/Saved/ALSR/evidence/crashes/). pipeline.py does not repeat an item that crashed the editor with the same
recipe and the same bridge build unless --retry-crashed is given: rerunning the same crashing operation proves nothing.
"""
import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
from pipeline import cycle_partners, is_built  # noqa: E402


def cycle_retries(plan, items, state):
    """Items of this pass that are dependency-cycle members, failed (not crashed), and whose cycle partners are all
    built now: each is built once more."""
    out = []
    for it in items:
        partners = cycle_partners(plan, it['source'])
        rec = state.get('items', {}).get(it['source'], {})
        if not partners or rec.get('status') != 'FAIL' or rec.get('crashed'):
            continue
        if all(is_built(state.get('items', {}).get(p, {}).get('status')) for p in partners):
            out.append(it)
    return out


def newest_crash_dir(project, since):
    dirs = [d for d in glob.glob(os.path.join(project, 'Saved', 'Crashes', '*')) if os.path.isdir(d) and os.path.getmtime(d) >= since]
    return max(dirs, key=os.path.getmtime) if dirs else None


def bridge_build(project):
    dll = os.path.join(project, 'Plugins', 'ALSAgentBridge', 'Binaries', 'Win64', 'UnrealEditor-ALSAgentBridge.dll')
    if not os.path.exists(dll):
        return None
    st = os.stat(dll)
    return f'{st.st_size}@{time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(st.st_mtime))}'


def record_crash(project, plan_item, crash_dir):
    state_file = os.path.join(project, 'Saved', 'ALSR', 'pipeline-state.json')
    state = json.load(open(state_file, encoding='utf-8'))
    recipe = os.path.join(PKG, *plan_item['recipe'].split('/'))
    kept = None
    if crash_dir:
        kept = os.path.join(project, 'Saved', 'ALSR', 'evidence', 'crashes', os.path.basename(crash_dir))
        if not os.path.exists(kept):
            shutil.copytree(crash_dir, kept)
    state['items'].setdefault(plan_item['source'], {}).update({
        'status': 'FAIL', 'note': 'editor crashed while building this item', 'at': time.strftime('%Y-%m-%dT%H:%M:%S'),
        'crashed': {'recipe_sha': hashlib.sha256(open(recipe, 'rb').read()).hexdigest(), 'bridge': bridge_build(project),
                    'crash_report': kept}})
    tmp = state_file + '.tmp'
    json.dump(state, open(tmp, 'w', encoding='utf-8'), indent=1)
    os.replace(tmp, state_file)
    return kept


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    project, uproject, port, stages = args[0], args[1], args[2], args[3:]
    flags = [f for f in ('--rebuild', '--retry-crashed') if f in sys.argv]
    plan = json.load(open(os.path.join(PKG, 'spec', 'build-plan.json'), encoding='utf-8'))
    items = [it for s in plan['stages'] if s['stage'] in stages for it in s['items']]
    crashes = []

    def build_one(it):
        src = it['source']
        cmd = [sys.executable, os.path.join(HERE, 'pipeline.py'), 'build', '--project', project, '--port', port,
               '--only', '=' + src] + sum((['--stage', s] for s in stages), []) + flags
        started = time.time()
        r = subprocess.run(cmd, capture_output=True, text=True)
        lines = [l for l in r.stdout.splitlines() if l.startswith(('  /', 'build ', 'skip', 'exists but not PASS', 'NOT ASSESSED', '  stale', 'not retried', '  deleting', '  /Game'))]
        print('\n'.join(lines[-4:]) if lines else src, flush=True)
        if r.returncode != 0 and ('ConnectionResetError' in r.stderr or 'ConnectionRefused' in r.stderr or 'not ready' in r.stderr):
            kept = record_crash(project, it, newest_crash_dir(project, started))
            crashes.append(src)
            print(f'  EDITOR CRASHED on {src} (report kept: {kept}) - relaunching', flush=True)
            subprocess.run([sys.executable, os.path.join(HERE, 'stop_editor.py'), port, uproject, '--force'], capture_output=True)
            subprocess.run([sys.executable, os.path.join(HERE, 'launch_editor.py'), uproject, port, '--wait', '--build-cache'], capture_output=True)
        elif r.returncode != 0:
            print(f'  pipeline.py failed on {src}: {r.stderr.strip().splitlines()[-1:] if r.stderr.strip() else r.returncode}', flush=True)

    for it in items:
        build_one(it)
    state_file = os.path.join(project, 'Saved', 'ALSR', 'pipeline-state.json')
    state = json.load(open(state_file, encoding='utf-8')) if os.path.exists(state_file) else {}
    retries = cycle_retries(plan, items, state)
    for it in retries:
        print(f"cycle member built again after its partners: {it['source']}", flush=True)
        build_one(it)
    print('cycle second pass:', [it['source'] for it in retries])
    print('crashed on:', crashes)


if __name__ == '__main__':
    main()
