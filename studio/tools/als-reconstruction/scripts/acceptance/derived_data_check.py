"""Derived-data check: a reconstructed target's animation derived data must not depend on the derived-data cache it was
built with.

Origin: the bundle rehearsal of 2026-10-05 (diagnostics D1-D5, references/deviations.md § Found and fixed: stale
animation derived data). A target run with the cache it was built with played compressed curves that did not match its
saved sequences, and every runtime scenario differed from the reference. With a new cache everything was recomputed from
the saved assets and the target matched the reference. Verify did not see it: it compares asset content, not derived
data.

The check compares the compiled curve values that every animation sequence's export carries
(`animation_data.evaluated_curves`: each float curve sampled at 30 Hz through the sequence's compressed data for the
running platform, and `compressed_curves_valid`) between two verify export sets of the same target:
- one taken in an editor that uses the cache the build used;
- one taken in an editor started with a new, empty cache.

The values must be identical (no tolerance). Both are the same engine's compression of the same saved asset. In D5,
the sequences without stale data were bit-identical between the two sets.

Usage: py -3 derived_data_check.py <verify dir, build cache> <verify dir, new cache> [<out json>]
       (a verify dir is <ProjectDir>/Saved/ALSR/evidence/<time>, containing verify/ and verify-summary.json)
Exit code 1 on FAIL or NOT ASSESSED.
"""
import json
import os
import sys


def sequences(verify_dir):
    """{export file name: evaluated_curves} for every export that carries compiled curve values."""
    out = {}
    root = os.path.join(verify_dir, 'verify')
    for name in sorted(os.listdir(root)):
        if not name.endswith('.json'):
            continue
        with open(os.path.join(root, name), encoding='utf-8') as f:
            data = json.load(f)
        evaluated = (data.get('animation_data') or {}).get('evaluated_curves')
        if evaluated is not None:
            out[name] = evaluated
    return out


def first_difference(a, b):
    if a.get('compressed_curves_valid') != b.get('compressed_curves_valid'):
        return {'field': 'compressed_curves_valid', 'build_cache': a.get('compressed_curves_valid'), 'new_cache': b.get('compressed_curves_valid')}
    va, vb = a.get('values') or {}, b.get('values') or {}
    for curve in sorted(set(va) | set(vb)):
        if curve not in va or curve not in vb:
            return {'curve': curve, 'missing_in': 'build_cache' if curve not in va else 'new_cache'}
        if va[curve] != vb[curve]:
            samples = [i for i, (x, y) in enumerate(zip(va[curve], vb[curve])) if x != y]
            if len(va[curve]) != len(vb[curve]):
                samples.append('length')
            i = samples[0]
            return {'curve': curve, 'samples_differing': len(samples), 'first_sample': i,
                    'build_cache': va[curve][i] if isinstance(i, int) else len(va[curve]),
                    'new_cache': vb[curve][i] if isinstance(i, int) else len(vb[curve])}
    return None


def check(build_dir, new_dir):
    a, b = sequences(build_dir), sequences(new_dir)
    result = {'build_cache_exports': build_dir, 'new_cache_exports': new_dir, 'sequences': len(set(a) & set(b)),
              'only_in_one_set': sorted(set(a) ^ set(b)), 'differences': {}}
    for name in sorted(set(a) & set(b)):
        d = first_difference(a[name], b[name])
        if d:
            result['differences'][name] = d
    if not result['sequences'] or result['only_in_one_set']:
        result['verdict'] = 'NOT ASSESSED'
    else:
        result['verdict'] = 'FAIL' if result['differences'] else 'PASS'
    return result


def main():
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    result = check(sys.argv[1], sys.argv[2])
    if len(sys.argv) > 3:
        with open(sys.argv[3], 'w', encoding='utf-8', newline='\n') as f:
            json.dump(result, f, indent=1)
    for name, d in result['differences'].items():
        print('  ', name, json.dumps(d))
    print(f"derived data: {result['verdict']}  sequences={result['sequences']}  differing={len(result['differences'])}"
          f"  only_in_one_set={len(result['only_in_one_set'])}")
    sys.exit(0 if result['verdict'] == 'PASS' else 1)


if __name__ == '__main__':
    main()
