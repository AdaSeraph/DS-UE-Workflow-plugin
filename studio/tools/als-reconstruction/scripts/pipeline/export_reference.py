"""Export raw evidence from the Reference project (pinned ALS content) through ALSAgentBridge.ExportAssets.

Usage: py -3 export_reference.py [port] [out_dir] [--only substring]
       py -3 export_reference.py [port] [out_dir] --postload-levels      (out_dir default .../raw_postload)

- Exports every non-external package of scope-manifest.json (RECONSTRUCT and ALLOWED_INPUT: inputs are exported so their
  ALS metadata is on record exactly as the editor sees it).
- Before and after, hashes every file under the Reference project's Plugins/ALS/Content and compares it with the pinned
  checkout: the reference must stay byte-identical (reference is read-only evidence).
- --postload-levels: each level is opened in the editor world (UEditorLoadingAndSavingUtils::LoadMap through
  ReloadAssets, which saves nothing) so that its construction scripts run in this engine, then exported. These exports
  are the reference side of the construction-output comparison (normalize_levels: a rebuilt level is exported after the
  same reload), never the recipe's authored values.
- Writes <out_dir>/_export_run.json with per-asset status (a --only run writes _export_run.only.<time>.json instead). Raw exports are evidence, not recipes (see normalize_recipes.py).
"""
import hashlib
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from mcp_client import Mcp  # noqa: E402

PKG = os.path.normpath(os.path.join(HERE, '..', '..'))
REFERENCE_CONTENT = 'D:/ALSRecon/ALSRReference/Plugins/ALS/Content'
PIN_CONTENT = os.environ.get('ALS_SOURCE', 'D:/ALSRecon/source/ALS-Refactored') + '/Content'
GR = 'ALSAgentBridge.ALSBridgeGraphToolset'
AS = 'ALSAgentBridge.ALSBridgeAssetToolset'


def tree_hash(root):
    out = {}
    for r, _, files in os.walk(root):
        for fn in files:
            p = os.path.join(r, fn)
            h = hashlib.sha256(open(p, 'rb').read()).hexdigest()
            out[os.path.relpath(p, root).replace('\\', '/')] = h
    return out


def main():
    argv = sys.argv[1:]
    if '--only' in argv:  # the filter's value is not a positional argument
        del argv[argv.index('--only') + 1]
    args = [a for a in argv if not a.startswith('--')]
    postload = '--postload-levels' in sys.argv
    port = int(args[0]) if args else 8011
    out_dir = args[1] if len(args) > 1 else ('D:/ALSRecon/evidence/reference/raw_postload' if postload else 'D:/ALSRecon/evidence/reference/raw')
    only = sys.argv[sys.argv.index('--only') + 1] if '--only' in sys.argv else None
    os.makedirs(out_dir, exist_ok=True)
    scope = json.load(open(os.path.join(PKG, 'manifest', 'scope-manifest.json'), encoding='utf-8'))
    assets = [i['source_path'] for i in scope['items']
              if i['source_path'].startswith('/ALS/') and i['category'] not in ('level_external_package',)
              and (only is None or only in i['source_path']) and (not postload or i['category'] == 'level')]

    if not assets:
        # A filter that selects nothing must not look like an export that found nothing to change (from Git Bash an
        # unescaped /ALS/... filter is rewritten into a Windows path: set MSYS_NO_PATHCONV=1).
        raise SystemExit(f'NOT ASSESSED: no scope-manifest item matches --only {only!r}')
    pin = tree_hash(PIN_CONTENT)
    before = tree_hash(REFERENCE_CONTENT)
    mcp = Mcp(port=port, log_dir=os.path.join(out_dir, '_mcp'))
    run = {'started': time.strftime('%Y-%m-%dT%H:%M:%S'), 'port': port, 'assets': len(assets), 'batches': []}
    run['mode'] = 'postload-levels' if postload else 'as-loaded'
    step = 1 if postload else 20
    for i in range(0, len(assets), step):
        batch = assets[i:i + step]
        entry = {'assets': batch}
        if postload:
            reload_ = mcp.bridge(AS, 'ReloadAssets', {'assetPaths': batch})
            entry['reload'] = {'status': reload_.get('Status'), 'issues': reload_.get('Issues')}
        r = mcp.bridge(GR, 'ExportAssets', {'assetPaths': batch, 'outputDir': out_dir})
        entry.update({'status': r.get('Status'), 'issues': r.get('Issues')})
        run['batches'].append(entry)
        print(f'{i + len(batch)}/{len(assets)} {r.get("Status")} {len(r.get("Issues") or [])} issues', flush=True)
    after = tree_hash(REFERENCE_CONTENT)
    run['reference_equals_pin_before'] = before == pin
    run['reference_unchanged'] = before == after
    run['changed_files'] = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
    run['finished'] = time.strftime('%Y-%m-%dT%H:%M:%S')
    # A filtered run records itself beside the full run's record and never replaces it (evidence is never deleted).
    record = '_export_run.json' if not only else f"_export_run.only.{time.strftime('%Y%m%dT%H%M%S')}.json"
    with open(os.path.join(out_dir, record), 'w', encoding='utf-8') as f:
        json.dump(run, f, indent=1)
    print('reference == pin before export:', run['reference_equals_pin_before'], '| unchanged by export:', run['reference_unchanged'])
    fails = [b for b in run['batches'] if b['status'] == 'FAIL']
    for b in fails:
        print('FAIL batch issues:', b['issues'][:5])


if __name__ == '__main__':
    main()
