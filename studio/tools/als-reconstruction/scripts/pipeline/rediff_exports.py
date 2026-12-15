"""Re-compare an earlier verify's exports with the current recipes and diff rules, offline (no editor).

Usage: py -3 rediff_exports.py <verify export dir> [--out report.json]

Use after a diff-rule change that does not touch the built assets, to see whether the exports a verify already took
satisfy the new rule. It is not a verify: it does not export, reload or compile; a later `pipeline.py verify` is.
Exit code 0 = every item compared without difference, 1 = differences, 2 = some item could not be compared.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import normalize_levels  # noqa: E402
import normalize_recipes  # noqa: E402
import semantic_diff  # noqa: E402

PKG = os.path.normpath(os.path.join(HERE, '..', '..'))


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if not args:
        raise SystemExit(__doc__)
    export_dir = args[0]
    out = sys.argv[sys.argv.index('--out') + 1] if '--out' in sys.argv else None
    if out in args:
        args.remove(out)
    plan = json.load(open(os.path.join(PKG, 'spec', 'build-plan.json'), encoding='utf-8'))
    scope = json.load(open(os.path.join(PKG, 'manifest', 'scope-manifest.json'), encoding='utf-8'))
    norm = normalize_recipes.Normalizer(scope)
    report = {'export_dir': export_dir, 'items': {}}
    for stage in plan['stages']:
        for it in stage['items']:
            if it.get('mode') == 'config' or not it.get('recipe'):
                continue
            recipe = json.load(open(os.path.join(PKG, *it['recipe'].split('/')), encoding='utf-8'))
            path = os.path.join(export_dir, it['target'].lstrip('/').replace('/', '__') + '.json')
            if not os.path.exists(path):
                report['items'][it['target']] = {'status': 'NOT ASSESSED', 'reason': 'no export'}
                continue
            actual = json.load(open(path, encoding='utf-8'))
            if 'level' in recipe:
                actual, _ = normalize_levels.level(norm, actual, None)
            diffs = semantic_diff.compare(recipe, actual)
            report['items'][it['target']] = {'status': 'FAIL' if diffs else 'PASS', 'differences': diffs}
    statuses = [v['status'] for v in report['items'].values()]
    report['counts'] = {s: statuses.count(s) for s in sorted(set(statuses))}
    for t, v in report['items'].items():
        if v['status'] != 'PASS':
            print(v['status'], t, json.dumps(v.get('differences') or v.get('reason'))[:400])
    print('counts', report['counts'])
    if out:
        json.dump(report, open(out, 'w', encoding='utf-8'), indent=1)
    sys.exit(2 if 'NOT ASSESSED' in statuses else 1 if 'FAIL' in statuses else 0)


if __name__ == '__main__':
    main()
