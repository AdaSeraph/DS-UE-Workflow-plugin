"""Dump every package under als/Content to dump/<pkg>.json (read-only on the source)."""
import glob
import json
import os
import sys
import traceback

sys.path.insert(0, os.path.dirname(__file__))
from uasset_read import Package  # noqa: E402
from alsr_paths import DUMP, SOURCE  # noqa: E402

ROOT = os.path.join(SOURCE, 'Content')
OUT = DUMP
os.makedirs(OUT, exist_ok=True)

SKIP_PROP_CLASSES = {'EdGraphNode_Comment'}  # comments are kept but cheap anyway
files = sorted(glob.glob(os.path.join(ROOT, '**', '*.uasset'), recursive=True) +
               glob.glob(os.path.join(ROOT, '**', '*.umap'), recursive=True))
index = []
fails = 0
for f in files:
    rel = os.path.relpath(f, ROOT).replace(os.sep, '/')
    try:
        p = Package(f)
        s = p.summary()
        s['file'] = 'Content/' + rel
        main = [e for e in s['exports'] if e['outer'] is None]
        s['main_classes'] = sorted({e['class'] for e in main})
        errs = sum(1 for e in s['exports'] if isinstance(e.get('props'), dict) and '_error' in e['props'])
        s['prop_errors'] = errs
        name = rel.replace('/', '__').rsplit('.', 1)[0] + '.json'
        json.dump(s, open(os.path.join(OUT, name), 'w', encoding='utf-8'), indent=0, default=str)
        index.append({'file': s['file'], 'package': s['package'], 'ue5': s['ue5'], 'classes': s['main_classes'],
                      'exports': len(s['exports']), 'prop_errors': errs, 'dump': name})
    except Exception as ex:
        fails += 1
        index.append({'file': 'Content/' + rel, 'error': repr(ex)[:200]})
        traceback.print_exc(limit=1)
json.dump(index, open(os.path.join(OUT, '_index.json'), 'w', encoding='utf-8'), indent=1)
print('packages', len(files), 'failed', fails, 'with prop errors', sum(1 for i in index if i.get('prop_errors')))
