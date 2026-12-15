"""Core trace analysis (diagnostic, observations only): the first frame two runs of the core_trace scenario differ.

Usage: py -3 core_trace_first_divergence.py <runtime run dir>/core_trace [field ...]

Reads result.<side><i>.json, takes the player character (world 0, locally controlled) per frame, and for every pair of
runs (reference x reference, target x target, reference x target) reports the first frame at which any exact field
differs and which fields differ there: xb (bit patterns of actor location / rotation / velocity and mesh location /
rotation), wt (world time and delta), ph / cs (hash of the bone-space / component-space pose), ch (hash of the animation
curves), bh (hash of the rigid bodies), sim (simulating), p (ALS state properties), mm (movement mode). Also prints, per
side, the label of the scenario step nearest before that frame. Writes first_divergence.json next to the results (each
row names the fields compared); when that file exists, the new analysis is written as first_divergence.<n>.json.
"""
import itertools
import json
import os
import sys

FIELDS = ['wt', 'xb', 'ph', 'cs', 'ch', 'bh', 'sim', 'p', 'mm', 'crouched']


def player_rows(result):
    return {t['f']: t for t in result.get('track') or [] if t['w'] == 0 and t['local']}


def steps(timeline_path):
    if not os.path.exists(timeline_path):
        return []
    tl = json.load(open(timeline_path, encoding='utf-8'))
    return sorted((s['frame'], s.get('label') or s.get('op') + (':' + s['action'].split('/')[-1].split('.')[0] if s.get('action') else ''))
                  for s in tl.get('steps') or [])


def first_divergence(a, b, fields):
    for f in sorted(set(a) & set(b)):
        diff = [k for k in fields if a[f].get(k) != b[f].get(k)]
        if diff:
            return f, diff
    return None, []


def main():
    d = sys.argv[1]
    fields = sys.argv[2:] or FIELDS
    runs = {}
    for fn in sorted(os.listdir(d)):
        if fn.startswith('result.') and fn.endswith('.json'):
            runs[fn[7:-5]] = player_rows(json.load(open(os.path.join(d, fn), encoding='utf-8')))
    tl = steps(os.path.join(d, 'timeline.reference1.json'))
    out = []
    for x, y in itertools.combinations(sorted(runs), 2):
        f, diff = first_divergence(runs[x], runs[y], fields)
        near = [s for s in tl if s[0] <= (f or 0)][-3:]
        row = {'a': x, 'b': y, 'first_frame': f, 'fields': diff, 'steps_before': near, 'compared_fields': fields}
        out.append(row)
        print(f'{x:11s} vs {y:11s} first differing frame {f} fields {diff} (last steps: {near})')
    # Evidence is never overwritten: a second analysis of the same directory (e.g. other fields) gets its own file.
    path, n = os.path.join(d, 'first_divergence.json'), 1
    while os.path.exists(path):
        n += 1
        path = os.path.join(d, f'first_divergence.{n}.json')
    json.dump(out, open(path, 'w', encoding='utf-8', newline='\n'), indent=1)
    print('written', path)


if __name__ == '__main__':
    main()
