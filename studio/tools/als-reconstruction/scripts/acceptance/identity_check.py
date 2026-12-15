"""Build and input identity of a test run (user directive 2026-10-04: a run is attributed to a delivery revision only
when the loaded bridge, the projects, the assets, the configuration and the harness are verified to be that revision's).

Usage: py -3 identity_check.py <out json> [--expect-head=<sha>] [--ref-port=8011] [--tgt-port=8012]
                               [--target=D:/ALSRecon/ALSRTarget] [--reference=D:/ALSRecon/ALSRReference]

Records:
- git: HEAD and the status of the delivery paths (tools/als-reconstruction, .claude/skills/als-reconstruct,
  .claude/agents/als-reconstruction-engineer.md); a dirty delivery path means the working tree is not HEAD.
- bridge source identity (first 16 hex of the sha256 over `find . -type f | sort | xargs sha256sum`, as
  d12_protocol.bridge_identity) of the delivery source and of each project's installed copy.
- loaded bridge, per editor (ALSBridgeAssetToolset.GetBridgeInfo): module file, its sha256 (a loaded DLL is locked on
  Windows, so the file at that path is the loaded image), whether the module lies in that project's
  Plugins/ALSAgentBridge, and whether it is newer than every installed bridge source file (built after the last source
  change).
- project identity: sha256 of each project's .uproject and Config/*.ini.
- assets: sha256 over every file of the target's Content/ (path + content), and of the reference's Plugins/ALS/Content.
- harness: sha256 of every scripts/pipeline/*.py, scripts/acceptance/*.py, procedures/*.json and of the spec/ tree.
Mismatches (HEAD not the expected one, a dirty delivery path, source identities that differ, a loaded module outside
its project or older than its source, an editor that does not answer) are listed under "mismatches"; the exit code is
1 when there is any, so a driver stops before a run that could not be attributed.
"""
import hashlib
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.normpath(os.path.join(HERE, '..', '..'))
REPO = os.path.normpath(os.path.join(PKG, '..', '..'))
sys.path.insert(0, os.path.join(PKG, 'scripts', 'pipeline'))
sys.path.insert(0, HERE)

from d12_protocol import bridge_identity  # noqa: E402

DELIVERY_PATHS = ['tools/als-reconstruction', '.claude/skills/als-reconstruct', '.claude/agents/als-reconstruction-engineer.md']


def file_sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def tree_sha(root, skip=('__pycache__',)):
    """sha256 over (relative path, file sha256) of every file under root, sorted; and the file count."""
    h = hashlib.sha256()
    n = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in skip)
        for fn in sorted(filenames):
            p = os.path.join(dirpath, fn)
            h.update(os.path.relpath(p, root).replace(os.sep, '/').encode() + b'\0' + file_sha(p).encode() + b'\n')
            n += 1
    return h.hexdigest(), n


def loaded_bridge(port, project_dir):
    from mcp_client import Mcp
    from pipeline import AS
    try:
        m = Mcp(port=port, timeout=60)
        m.initialize()
        data = m.bridge(AS, 'GetBridgeInfo', {}).get('Data') or {}
    except Exception as e:  # noqa: BLE001 (any failure to reach the editor is reported, not raised)
        return {'error': f'{type(e).__name__}: {e}'}
    module = data.get('module_file') or ''
    out = dict(data)
    src = os.path.join(project_dir, 'Plugins', 'ALSAgentBridge', 'Source')
    if module and os.path.exists(module):
        out['module_sha256'] = file_sha(module)
        newest = max(os.path.getmtime(os.path.join(d, f)) for d, _, fs in os.walk(src) for f in fs)
        out['module_newer_than_source'] = os.path.getmtime(module) > newest
        out['module_in_project'] = os.path.normcase(os.path.abspath(module)).startswith(
            os.path.normcase(os.path.abspath(os.path.join(project_dir, 'Plugins', 'ALSAgentBridge'))))
    return out


def main():
    out_path = sys.argv[1]
    opt = {a.split('=', 1)[0][2:]: a.split('=', 1)[1] for a in sys.argv[2:] if a.startswith('--') and '=' in a}
    target, reference = opt.get('target', 'D:/ALSRecon/ALSRTarget'), opt.get('reference', 'D:/ALSRecon/ALSRReference')
    git = lambda *a: subprocess.run(['git', *a], cwd=REPO, capture_output=True, text=True).stdout.strip()  # noqa: E731
    r = {'at': time.strftime('%Y-%m-%dT%H:%M:%S'), 'git': {'head': git('rev-parse', 'HEAD'),
                                                          'delivery_status': git('status', '--short', '--', *DELIVERY_PATHS)}}
    r['bridge_source'] = {'delivery': bridge_identity(os.path.join(PKG, 'ALSAgentBridge', 'Source')),
                          'reference': bridge_identity(os.path.join(reference, 'Plugins', 'ALSAgentBridge', 'Source')),
                          'target': bridge_identity(os.path.join(target, 'Plugins', 'ALSAgentBridge', 'Source'))}
    r['loaded_bridge'] = {'reference': loaded_bridge(int(opt.get('ref-port', 8011)), reference),
                          'target': loaded_bridge(int(opt.get('tgt-port', 8012)), target)}
    r['projects'] = {}
    for name, d in (('reference', reference), ('target', target)):
        files = [f for f in os.listdir(d) if f.endswith('.uproject')] + \
                [os.path.join('Config', f) for f in sorted(os.listdir(os.path.join(d, 'Config'))) if f.endswith('.ini')]
        r['projects'][name] = {f.replace(os.sep, '/'): file_sha(os.path.join(d, f)) for f in files}
    tc, tn = tree_sha(os.path.join(target, 'Content'))
    rc, rn = tree_sha(os.path.join(reference, 'Plugins', 'ALS', 'Content'))
    r['assets'] = {'target_content': {'sha256': tc, 'files': tn}, 'reference_plugin_content': {'sha256': rc, 'files': rn}}
    harness = {}
    for sub in ('scripts/pipeline', 'scripts/acceptance'):
        for f in sorted(os.listdir(os.path.join(PKG, sub))):
            if f.endswith('.py'):
                harness[f'{sub}/{f}'] = file_sha(os.path.join(PKG, sub, f))
    for f in sorted(os.listdir(os.path.join(PKG, 'procedures'))):
        if f.endswith('.json'):
            harness[f'procedures/{f}'] = file_sha(os.path.join(PKG, 'procedures', f))
    harness['spec/ (tree)'] = tree_sha(os.path.join(PKG, 'spec'))[0]
    r['harness'] = harness
    mism = []
    if opt.get('expect-head') and not r['git']['head'].startswith(opt['expect-head']):
        mism.append(f"HEAD {r['git']['head']} is not the expected {opt['expect-head']}")
    if r['git']['delivery_status']:
        mism.append('delivery paths differ from HEAD: ' + r['git']['delivery_status'].replace('\n', '; '))
    if len(set(r['bridge_source'].values())) != 1:
        mism.append(f"bridge source identities differ: {r['bridge_source']}")
    for side, lb in r['loaded_bridge'].items():
        if 'error' in lb:
            mism.append(f'{side} editor: {lb["error"]}')
        elif not lb.get('module_in_project') or not lb.get('module_newer_than_source'):
            mism.append(f'{side} loaded bridge module not built from its installed source: {lb.get("module_file")}')
    r['mismatches'] = mism
    with open(out_path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(r, f, indent=1)
    print('identity', 'OK' if not mism else 'MISMATCH', '| head', r['git']['head'][:12], '| bridge', r['bridge_source']['delivery'],
          '| target content', tc[:12], f'({tn} files)')
    for m_ in mism:
        print('  mismatch:', m_)
    return 1 if mism else 0


if __name__ == '__main__':
    sys.exit(main())
