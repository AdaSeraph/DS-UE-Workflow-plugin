"""Core runtime validation protocol v4 (2026-10-05): core protocol v2's comparison, values, rule and sample under harness
4 (harness 3 + animation evaluated on the game thread, diagnostic batch F5). Derived from the v3 script; v3 text kept:
Core runtime validation protocol v3 (2026-10-04): core protocol v2's comparison, values, rule and sample under harness
3 — characters count as rendered from the timeline's first frame and from their respawn (bridge timeline option
render_ready). Diagnostic batches F1-F4 showed that, under harness 2, the frame on which a respawned character is first
rendered (4 or 5, decided by the render thread) starts its visibility-gated animation and can make identical runs of
either project differ for the rest of the run (R10 locomotion pool FAIL; the forced-late class identical in both
projects). v2 and its PASS at 71d60e7 are kept.

Usage: as core_protocol_v2.py (manifest, session, evaluate) with this script and procedures/core-protocol-v4.json.
"""
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'pipeline'))
sys.path.insert(0, HERE)

import runtime_tests as rt  # noqa: E402
import core_protocol_v2 as v2  # noqa: E402
from d12_protocol import sha256  # noqa: E402

HARNESS = 4
# v2's own functions, kept before evaluate_results swaps them for the duration of an evaluation (calling v2.validity
# inside the swapped validity recursed: set at d781b2f not evaluated).
V2_VALIDITY = v2.validity


def scenario():
    return dict(rt.SCENARIOS[v2.SCENARIO](), harness=HARNESS)


def validity(result, proto, side='reference'):
    problems = V2_VALIDITY(result, proto, side)
    if result.get('render_ready') is not True:
        problems.append('not played with render_ready (harness 3)')
    if result.get('game_thread_anim') is not True:
        problems.append('not played with game_thread_anim (harness 4)')
    return problems


def evaluate_results(results, proto, require_valid=True):
    saved = v2.validity, v2.scenario
    v2.validity, v2.scenario = validity, scenario
    try:
        return v2.evaluate_results(results, proto, require_valid)
    finally:
        v2.validity, v2.scenario = saved


def cmd_manifest(args):
    v2.cmd_manifest(args)
    path = os.path.join(args[1], 'MANIFEST.json')
    m = json.load(open(path, encoding='utf-8'))
    m['v2_script_sha256'] = m['script_sha256']
    m['script_sha256'] = sha256(os.path.abspath(__file__))
    json.dump(m, open(path, 'w', encoding='utf-8', newline='\n'), indent=1)


def check_manifest(protocol, root):
    m = json.load(open(os.path.join(root, 'MANIFEST.json'), encoding='utf-8'))
    if sha256(protocol) != m['protocol_sha256'] or sha256(os.path.abspath(__file__)) != m['script_sha256'] or \
            sha256(os.path.join(HERE, 'core_protocol_v2.py')) != m['v2_script_sha256'] or \
            sha256(os.path.join(HERE, '..', 'pipeline', 'runtime_tests.py')) != m['runtime_tests_sha256']:
        raise SystemExit('protocol, script or runtime_tests.py differs from the evaluation manifest; refusing')
    return m


def cmd_session(args):
    protocol, root, index, ref_port, tgt_port = args[0], args[1], int(args[2]), int(args[3]), int(args[4])
    check_manifest(protocol, root)
    proto = json.load(open(protocol, encoding='utf-8'))
    label = f's{index:02d}'
    out = os.path.join(root, 'core')
    os.makedirs(out, exist_ok=True)
    mapping = {m['source']: m['target'] for m in json.load(open(v2.MAPPING_FILE, encoding='utf-8'))['items']}
    print('warm-up', rt.warmup(os.path.join(root, f'warmup.{label}'), ref_port, tgt_port, mapping, False))
    count = {'reference': 0, 'target': 0}
    for side in v2.session_order(proto, index):
        count[side] += 1
        port, side_mapping = (ref_port, {}) if side == 'reference' else (tgt_port, mapping)
        res = rt.Side(f'{side}.{label}.{count[side]}', port, side_mapping, out).run(scenario())
        print(side, label, count[side], 'issues', res.get('issues'), 'render_ready', res.get('render_ready'), 'game_thread_anim', res.get('game_thread_anim'))


def cmd_evaluate(args):
    protocol, root = args[0], args[1]
    check_manifest(protocol, root)
    proto = json.load(open(protocol, encoding='utf-8'))
    results = {os.path.basename(f)[7:-5]: json.load(open(f, encoding='utf-8'))
               for f in sorted(glob.glob(os.path.join(root, 'core', 'result.*.json')))}
    out = evaluate_results(results, proto)
    out['protocol_version'] = proto['version']
    json.dump(out, open(os.path.join(root, 'evaluation.json'), 'w', encoding='utf-8', newline='\n'), indent=1)
    print('valid runs', out['valid_runs'], 'invalid', out['invalid'])
    print('reference runs mutually identical:', all(x['first_difference'] is None for x in out['reference_self']))
    for x in out['target_runs']:
        print(x['target'], 'identical to', len(x['identical_reference_runs']), 'reference runs; observation differences', x['observation_differences'])
    print('excluded-velocity anomalies (pairs):', len(out['anomalies']), 'runs involved:', out['anomaly_runs'] or 'none')
    for x in out['anomalies'][:20]:
        print('  ', x['a'], 'vs', x['b'], 'frames', x['frames'][:12], 'bodies', len(x['bodies']))
    print('core protocol v4 verdict:', out['verdict'])


if __name__ == '__main__':
    command, rest = sys.argv[1], sys.argv[2:]
    {'manifest': cmd_manifest, 'session': cmd_session, 'evaluate': cmd_evaluate}[command](rest)
