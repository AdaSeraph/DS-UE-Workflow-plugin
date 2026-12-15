"""Asset dependency graph (hard imports + soft paths) among plugin packages; script-module census."""
import glob
import json
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from alsr_paths import DUMP, REPORTS, SOURCE  # noqa: E402
from collections import defaultdict, Counter

HERE = os.path.dirname(__file__)
pk = {}
for f in sorted(glob.glob(os.path.join(DUMP, '*.json'))):
    if f.endswith('_index.json'):
        continue
    s = json.load(open(f, encoding='utf-8'))
    pk[s['package']] = s

hard = defaultdict(set)
soft = defaultdict(set)
modules = defaultdict(set)
for p, s in pk.items():
    for im in s['imports']:
        path = im['path']
        if path.startswith('/Script/'):
            modules[p].add(path.split('.')[0])
            continue
        root = path.split('.')[0]
        if root != p and root in pk:
            hard[p].add(root)
    for sp in s['softpaths']:
        root = sp.split('.')[0]
        if root != p and root in pk:
            soft[p].add(root)

ref_by = defaultdict(set)
for p, ds in hard.items():
    for d in ds:
        ref_by[d].add(p)
sref_by = defaultdict(set)
for p, ds in soft.items():
    for d in ds:
        sref_by[d].add(p)

kinds = {p: (s.get('main_classes') or ['?']) for p, s in pk.items()}
real = {p for p in pk if not p.startswith('/ALS/__External')}
unref = sorted(p for p in real if not ref_by.get(p) and not sref_by.get(p))


def closure(root):
    seen, st = set(), [root]
    while st:
        x = st.pop()
        if x in seen:
            continue
        seen.add(x)
        st += list(hard.get(x, ())) + list(soft.get(x, ()))
    return seen


out = {
    'hard': {k: sorted(v) for k, v in hard.items()},
    'soft': {k: sorted(v) for k, v in soft.items()},
    'referenced_by': {k: sorted(v) for k, v in ref_by.items()},
    'soft_referenced_by': {k: sorted(v) for k, v in sref_by.items()},
    'unreferenced_non_external': unref,
    'modules_per_package': {k: sorted(v) for k, v in modules.items()},
}
json.dump(out, open(os.path.join(REPORTS, 'deps.json'), 'w', encoding='utf-8'), indent=1)
print('packages', len(pk), 'real', len(real))
print('UNREFERENCED (no hard/soft referencer inside plugin):')
for p in unref:
    print('  ', kinds[p], p)
for root in ['/ALS/ALS/Character/B_Als_Character', '/ALS/ALSExtras/Core/B_Als_GameMode', '/ALS/ALSExtras/Levels/L_Als_Playground', '/ALS/ALS/Character/AB_Als']:
    c = closure(root)
    print('closure', root, len(c))
mono = closure('/ALS/ALS/Character/AB_Als_Monolithic')
print('monolithic referenced by', sorted(ref_by.get('/ALS/ALS/Character/AB_Als_Monolithic', [])))
# module census per top folder
fold = defaultdict(Counter)
for p, ms in modules.items():
    top = '/'.join(p.split('/')[:3])
    for m in ms:
        fold[top][m] += 1
for t, c in sorted(fold.items()):
    print(t, sorted(c))
