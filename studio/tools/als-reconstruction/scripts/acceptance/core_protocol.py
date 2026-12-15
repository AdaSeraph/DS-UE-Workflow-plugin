"""Core runtime validation protocol (user directive 2026-10-03: investigate the core FAIL, then freeze a justified
protocol and evaluate it on new runs). Observations and frozen rules only.

The core scenario (runtime_tests.scenario_core: idle, stances, overlays, aiming, gaits, jump, roll, mantle, ragdoll and
get-up) traced every frame with exact values (runtime_tests.scenario_core_trace_bodies) under harness 2: frames are
world ticks, the engine's random generators are reseeded every frame, one discarded warm-up session per editor, and
the two editors play one after the other. Development (D:/ALSRecon/evidence/runtime/20261003T075225 ... T085113) traced
the earlier FAIL to three harness causes affecting both projects alike (random camera-shake phase, skipped world ticks,
both editors playing at once); with them controlled, reference and target runs were bit-identical on every frame and
field, rigid bodies included.

Usage:
  py -3 core_protocol.py manifest <protocol json> <eval root> [<target project dir>]   (default D:/ALSRecon/ALSRTarget)
  py -3 core_protocol.py session  <protocol json> <eval root> <label> <reference port> <target port>
  py -3 core_protocol.py evaluate <protocol json> <eval root>
`session` and `evaluate` refuse a protocol or script whose sha256 differs from the manifest written before the first
evaluation run.
"""
import hashlib
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'pipeline'))
sys.path.insert(0, HERE)

import runtime_tests as rt  # noqa: E402
from d12_protocol import bridge_identity, sha256  # noqa: E402

MAPPING_FILE = os.path.join(HERE, '..', '..', 'spec', 'mapping.json')
SCENARIO = 'core_trace_bodies'


def scenario():
    return dict(rt.SCENARIOS[SCENARIO](), harness=rt.HARNESS_VERSION)


def player_rows(result):
    return {t['f']: t for t in result.get('track') or [] if t['w'] == 0 and t['local']}


def frame_fields(row, fields):
    out = {}
    for k in fields:
        if k == 'wt.dt':
            out[k] = (row.get('wt') or '').split()[1:2]
        else:
            out[k] = row.get(k)
    return out


def first_difference(a, b, fields):
    """First frame (and the fields there) at which two traces differ; frames present on one side only count."""
    for f in sorted(set(a) | set(b)):
        if f not in a or f not in b:
            return f, ['frame present on one side only']
        fa, fb = frame_fields(a[f], fields), frame_fields(b[f], fields)
        diff = [k for k in fields if fa[k] != fb[k]]
        if diff:
            return f, diff
    return None, []


def cmd_manifest(args):
    protocol, root = args[0], args[1]
    target = args[2] if len(args) > 2 else 'D:/ALSRecon/ALSRTarget'
    os.makedirs(root, exist_ok=True)
    path = os.path.join(root, 'MANIFEST.json')
    if os.path.exists(path):
        raise SystemExit(f'{path} exists: an evaluation set is collected once')
    if os.path.isdir(os.path.join(root, 'core')) and os.listdir(os.path.join(root, 'core')):
        raise SystemExit('results already present: the manifest must precede the evaluation runs')
    import subprocess
    git = lambda *a: subprocess.run(['git', *a], cwd=HERE, capture_output=True, text=True).stdout.strip()  # noqa: E731
    json.dump({'protocol': os.path.abspath(protocol).replace(os.sep, '/'), 'protocol_sha256': sha256(protocol),
               'script_sha256': sha256(os.path.abspath(__file__)),
               'runtime_tests_sha256': sha256(os.path.join(HERE, '..', 'pipeline', 'runtime_tests.py')),
               'bridge': {'source': bridge_identity(os.path.join(HERE, '..', '..', 'ALSAgentBridge', 'Source')),
                          'reference': bridge_identity('D:/ALSRecon/ALSRReference/Plugins/ALSAgentBridge/Source'),
                          'target': bridge_identity(os.path.join(target, 'Plugins', 'ALSAgentBridge', 'Source')),
                          'target_project': target},
               'git': {'head': git('rev-parse', 'HEAD'), 'status': git('status', '--short', '--', '..')},
               'written_at': time.strftime('%Y-%m-%dT%H:%M:%S'), 'note': 'written before any evaluation run of this set'},
              open(path, 'w', encoding='utf-8', newline='\n'), indent=1)
    print('manifest written', path)


def check_manifest(protocol, root):
    m = json.load(open(os.path.join(root, 'MANIFEST.json'), encoding='utf-8'))
    if sha256(protocol) != m['protocol_sha256'] or sha256(os.path.abspath(__file__)) != m['script_sha256'] or \
            sha256(os.path.join(HERE, '..', 'pipeline', 'runtime_tests.py')) != m['runtime_tests_sha256']:
        raise SystemExit('protocol, script or runtime_tests.py differs from the evaluation manifest; refusing')
    return m


def cmd_session(args):
    protocol, root, label, ref_port, tgt_port = args[0], args[1], args[2], int(args[3]), int(args[4])
    check_manifest(protocol, root)
    proto = json.load(open(protocol, encoding='utf-8'))
    out = os.path.join(root, 'core')
    os.makedirs(out, exist_ok=True)
    mapping = {m['source']: m['target'] for m in json.load(open(MAPPING_FILE, encoding='utf-8'))['items']}
    warm = rt.warmup(os.path.join(root, f'warmup.{label}'), ref_port, tgt_port, mapping, False)
    print('warm-up', warm)
    scen = scenario()
    for side, port, side_mapping in (('reference', ref_port, {}), ('target', tgt_port, mapping)):
        for i in range(1, proto['runs_per_session'] + 1):
            res = rt.Side(f'{side}.{label}.{i}', port, side_mapping, out).run(scen)
            print(side, label, i, 'issues', res.get('issues'), 'skipped', res.get('skipped_engine_frames'))


def cmd_evaluate(args):
    protocol, root = args[0], args[1]
    check_manifest(protocol, root)
    proto = json.load(open(protocol, encoding='utf-8'))
    fields = proto['compared_fields']
    d = os.path.join(root, 'core')
    runs = {'reference': {}, 'target': {}}
    raw = {}
    invalid = {}
    for fn in sorted(os.listdir(d)):
        if not (fn.startswith('result.') and fn.endswith('.json')):
            continue
        label = fn[7:-5]
        r = json.load(open(os.path.join(d, fn), encoding='utf-8'))
        side = label.split('.')[0]
        rows = player_rows(r)
        problems = []
        if r.get('issues'):
            problems.append(f'issues: {r["issues"][:3]}')
        if len(rows) != proto['tracked_frames']:
            problems.append(f'{len(rows)} tracked frames ({proto["tracked_frames"]} expected)')
        if not r.get('count_world_ticks') or r.get('rng_seed', -1) < 0:
            problems.append('not run under harness 2')
        if problems:
            invalid[label] = problems
            continue
        runs[side][label] = rows
        raw[label] = r
    result = {'protocol_version': proto['version'], 'invalid': invalid, 'valid_runs': {k: len(v) for k, v in runs.items()},
              'reference_self': [], 'target_runs': []}
    refs = sorted(runs['reference'])
    for i, a in enumerate(refs):
        for b in refs[i + 1:]:
            f, diff = first_difference(runs['reference'][a], runs['reference'][b], fields)
            result['reference_self'].append({'a': a, 'b': b, 'first_frame': f, 'fields': diff})
    for t in sorted(runs['target']):
        matches = []
        firsts = []
        for r in refs:
            f, diff = first_difference(runs['target'][t], runs['reference'][r], fields)
            if f is None:
                matches.append(r)
            firsts.append({'reference': r, 'first_frame': f, 'fields': diff})
        compare_diffs = len(rt.compare(raw[matches[0]], raw[t], scenario())['differences']) if matches else None
        result['target_runs'].append({'target': t, 'identical_reference_runs': matches, 'observation_differences': compare_diffs,
                                      'first_differences': firsts})
    enough = all(v >= proto['min_valid_runs_per_side'] for v in result['valid_runs'].values())
    ok = all(x['identical_reference_runs'] and x['observation_differences'] == 0 for x in result['target_runs'])
    result['verdict'] = 'INCONCLUSIVE' if not enough else ('PASS' if ok else 'FAIL')
    json.dump(result, open(os.path.join(root, 'evaluation.json'), 'w', encoding='utf-8', newline='\n'), indent=1)
    print('valid runs', result['valid_runs'], 'invalid', invalid)
    print('reference runs mutually identical:', all(x['first_frame'] is None for x in result['reference_self']))
    for x in result['target_runs']:
        print(x['target'], 'identical to', len(x['identical_reference_runs']), 'reference runs; observation differences', x['observation_differences'])
    print('core protocol verdict:', result['verdict'])


if __name__ == '__main__':
    command, rest = sys.argv[1], sys.argv[2:]
    {'manifest': cmd_manifest, 'session': cmd_session, 'evaluate': cmd_evaluate}[command](rest)
