"""Deviation D-12 protocol v3 (user review 2026-10-04): v2's analysis under verified, matched network conditions.

v2's evaluation set (`evaluation-v2-a4b93f6`, PASS) is kept with its disclosures. Its review found the declared
conditions were not matched in effect: the emulated latency is real time (60 ms) while the game advances a fixed 1/60 s
per frame at whatever real-time rate each editor reached, so the latency in simulation frames (60 ms / real ms per
frame) differed between runs and, in 5 of 16 sessions, between the two editors (`effective_conditions.txt` there).

v3 changes the procedure, not the analysis:
- every run of parts A and B is paced to 60 frames per real-time second (bridge timeline option `pace_hz`), so 60 ms is
  3.6 simulation frames in every run of both editors;
- every run records the net drivers' packet simulation settings in effect and its real-time frame intervals, and is
  valid only when the conditions are the declared ones (`conditions` in the protocol): the effective settings of every
  play world equal the declared latency and loss, and the real-time frame intervals of the measured window meet the
  pacing tolerance.
Endpoints, margins, stratification, intervals, sample and order: as v2 (`d12_protocol_v2.py`), from the v3 protocol file,
plus one endpoint the v2 review found missing: the frequency of early turns (`phase_early`, phase <= -1; v2 counted them
as not late and tested nothing else about them). Evaluate also lists early-turn runs and runs whose lag is not the
condition's development lag, per side.

Usage: as d12_protocol_v2.py (`develop`, `manifest`, `session`, `evaluate`) with this script and
procedures/d12-protocol-v3.json. `develop <protocol> <out.json>` repeats v2's reference-versus-reference stability check
with the v3 endpoints (existing reference runs only).
"""
import json
import os
import statistics
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'pipeline'))
sys.path.insert(0, HERE)

import runtime_tests as rt  # noqa: E402
import d12_protocol as v1  # noqa: E402
import d12_protocol_v2 as v2  # noqa: E402

MAPPING_FILE = v2.MAPPING_FILE


def scenarios(proto):
    pace = proto['conditions']['pace_hz']
    return {'A': dict(v1.SCENARIOS['A'](), pace_hz=pace), 'B0': dict(v1.SCENARIOS['B0'](), pace_hz=pace),
            'B60': dict(v1.SCENARIOS['B60'](), pace_hz=pace)}


def condition_problems(result, cond, proto):
    """Why a run's effective conditions are not the declared ones (empty: verified)."""
    c = proto['conditions']
    want = c['latency_ms'][cond]
    problems = []
    emu = result.get('net_emulation') or {}
    if want and not (emu.get('enabled') and emu.get('min_latency_ms') == want and emu.get('max_latency_ms') == want
                     and emu.get('loss_percent') == 0):
        problems.append(f'configured emulation {emu} is not {want} ms, 0 % loss')
    if not want and emu.get('enabled'):
        problems.append(f'configured emulation {emu} where none is declared')
    expected_text = f'(PktLagMin={want},PktLagMax={want})' if want else '()'
    nets = [n for n in result.get('net_effective') or [] if n.get('net_driver')]
    if cond != 'A' and len(nets) < 2:
        problems.append(f'effective packet simulation read from {len(nets)} play worlds (2 expected)')
    for n in nets:
        if n.get('packet_simulation', '') != expected_text:
            problems.append(f"world {n['world']} packet simulation in effect {n.get('packet_simulation')!r}, declared {expected_text!r}")
    if result.get('pace_hz') != c['pace_hz']:
        problems.append(f"paced at {result.get('pace_hz')} Hz, declared {c['pace_hz']}")
    lo, hi = c['window_frames'][cond]
    w = (result.get('frame_wall_ms') or [])[lo:hi]
    if len(w) < hi - lo:
        problems.append('real-time frame intervals not recorded for the measured window')
    else:
        mean = statistics.fmean(w)
        if not (c['mean_ms_range'][0] <= mean <= c['mean_ms_range'][1]):
            problems.append(f'mean real-time frame interval {mean:.3f} ms outside {c["mean_ms_range"]}')
        long = [i + lo for i, x in enumerate(w) if x > c['max_frame_ms']]
        if long:
            problems.append(f'{len(long)} frame(s) longer than {c["max_frame_ms"]} ms in the measured window (first {long[0]})')
    return problems


def add_outcomes(m):
    """v3 outcome variables on top of v2's: phase_early (the simulated proxy turned at least one frame earlier than the
    development base)."""
    sp = m.get('simulated_proxy') or {}
    if sp.get('valid') and 'phase' in sp:
        sp['phase_early'] = 1.0 if sp['phase'] <= -1 else 0.0
    return m


def run_metrics(result, cond, proto):
    m = add_outcomes(v2.run_metrics(result, proto))
    problems = condition_problems(result, cond, proto)
    if problems:
        for pm in m.values():
            pm['valid'] = False
            pm['invalid_reason'] = (pm.get('invalid_reason') or '') + ' conditions: ' + '; '.join(problems)
    return m


def cmd_develop(args):
    """v2's reference-versus-reference stability check (`d12_protocol_v2.cmd_develop`) over the v3 endpoints: the same
    existing reference runs, with v3's outcome variables. Conditions are not verified there (those runs predate the
    records); the check is about the analysis."""
    base = v2.run_metrics
    v2.run_metrics = lambda result, proto: add_outcomes(base(result, proto))
    try:
        v2.cmd_develop(args)
    finally:
        v2.run_metrics = base
    early_sensitivity(args[0], args[1])


def early_sensitivity(protocol, out_path):
    """Sensitivity of phase_early, in the paired design over the same reference sessions: a target whose proxy turns
    one frame earlier in every run that would have been on time (phase 0 -> -1) must FAIL it."""
    import random
    proto = json.load(open(protocol, encoding='utf-8'))
    sessions = {}
    for root in proto['development']['reference_sources']:
        for cond in ('B0', 'B60'):
            for f in v1.result_files(os.path.join(root, cond)):
                lab = v1.run_label(f)
                if lab.split('.')[0] != 'reference':
                    continue
                m = add_outcomes(v2.run_metrics(json.load(open(f, encoding='utf-8')), proto))
                if all((m.get(p) or {}).get('valid') for p in ('simulated_proxy', 'owning_client')):
                    sessions.setdefault((cond, f"{os.path.basename(root)}.{lab.split('.')[1]}"), []).append(m)

    def earlier(m):
        m = json.loads(json.dumps(m))
        sp = m['simulated_proxy']
        if sp['phase'] == 0:
            sp['phase'], sp['phase_early'] = -1, 1.0
        return m
    rnd = random.Random(proto['development']['seed'] + 1)
    K = proto['development']['simulations'] // 5
    S, M = proto['sample']['sessions'], proto['sample']['runs_per_side_per_condition']
    counts = {}
    for _ in range(K):
        rows = []
        for i in range(S):
            for cond in ('B0', 'B60'):
                a = rnd.choice([k for k in sessions if k[0] == cond and len(sessions[k]) >= 2])
                for _ in range(M):
                    rows.append(('reference', f's{i}', cond, rnd.choice(sessions[a])))
                    rows.append(('target', f's{i}', cond, earlier(rnd.choice(sessions[a]))))
        res, _ = v2.evaluate_rows(rows, proto)
        for key in ('B0/simulated_proxy/phase_early', 'B60/simulated_proxy/phase_early'):
            counts.setdefault(key, {'PASS': 0, 'FAIL': 0, 'INCONCLUSIVE': 0})[res[key]['verdict']] += 1
    report = json.load(open(out_path, encoding='utf-8'))
    report['early_regression'] = {'simulations': K, 'endpoints': {k: {kk: vv / K for kk, vv in c.items()} for k, c in counts.items()}}
    json.dump(report, open(out_path, 'w', encoding='utf-8', newline='\n'), indent=1)
    print('early regression (phase 0 -> -1 in every target run)')
    for k, c in report['early_regression']['endpoints'].items():
        print(f'  {k:52s} PASS {c["PASS"]:.3f} INCONCLUSIVE {c["INCONCLUSIVE"]:.3f} FAIL {c["FAIL"]:.3f}')


def unexpected_outcomes(rows, proto):
    """Runs with an early turn, and runs whose lag differs from the condition's development lag, per side."""
    out = []
    for side, sess, cond, m in rows:
        for pair, pm in m.items():
            if not pm.get('valid'):
                continue
            lag, want = pm.get('lag_frames'), proto['development_lags'][cond][pair]
            if pm.get('phase_early') or lag != want:
                out.append(f"{cond} {side}.{sess} {pair} lag {lag} (development {want}) phase {pm.get('phase')}")
    return out


def cmd_manifest(args):
    v2.cmd_manifest(args)
    path = os.path.join(args[1], 'MANIFEST.json')
    m = json.load(open(path, encoding='utf-8'))
    m['script_sha256'] = v1.sha256(os.path.abspath(__file__))
    m['v2_script_sha256'] = v1.sha256(os.path.join(HERE, 'd12_protocol_v2.py'))
    json.dump(m, open(path, 'w', encoding='utf-8', newline='\n'), indent=1)


def check_manifest(protocol, root):
    m = json.load(open(os.path.join(root, 'MANIFEST.json'), encoding='utf-8'))
    if v1.sha256(protocol) != m['protocol_sha256'] or v1.sha256(os.path.abspath(__file__)) != m['script_sha256'] or \
            v1.sha256(os.path.join(HERE, 'd12_protocol_v2.py')) != m['v2_script_sha256'] or \
            v1.sha256(os.path.join(HERE, 'd12_protocol.py')) != m['v1_script_sha256'] or \
            v1.sha256(os.path.join(HERE, '..', 'pipeline', 'runtime_tests.py')) != m['runtime_tests_sha256']:
        raise SystemExit('protocol or a script differs from the evaluation manifest; refusing')


def cmd_session(args):
    protocol, root, index, ref_port, tgt_port = args[0], args[1], int(args[2]), int(args[3]), int(args[4])
    check_manifest(protocol, root)
    proto = json.load(open(protocol, encoding='utf-8'))
    label = f's{index:02d}'
    mapping = {m['source']: m['target'] for m in json.load(open(MAPPING_FILE, encoding='utf-8'))['items']}
    scen = scenarios(proto)
    count = {}
    log = os.path.join(root, f'session.{label}.log')
    for cond, side in v2.session_order(proto, index):
        count[(cond, side)] = count.get((cond, side), 0) + 1
        name = f'{side}.{label}.{count[(cond, side)]}'
        port, side_mapping = (ref_port, {}) if side == 'reference' else (tgt_port, mapping)
        with open(log, 'a', encoding='utf-8') as f:
            f.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} {cond} {name}\n")
        res = rt.Side(name, port, side_mapping, os.path.join(root, cond)).run(scen[cond])
        print(cond, name, 'issues', res.get('issues'), 'conditions', condition_problems(res, cond, proto) or 'verified')


def cmd_evaluate(args):
    protocol, root = args[0], args[1]
    check_manifest(protocol, root)
    proto = json.load(open(protocol, encoding='utf-8'))
    rows, conditions = [], {}
    for cond in ('B0', 'B60'):
        for f in v1.result_files(os.path.join(root, cond)):
            lab = v1.run_label(f)
            side, sess = lab.split('.')[0], lab.split('.')[1]
            r = json.load(open(f, encoding='utf-8'))
            conditions[f'{cond}/{lab}'] = condition_problems(r, cond, proto)
            rows.append((side, sess, cond, run_metrics(r, cond, proto)))
    res, overall = v2.evaluate_rows(rows, proto)
    unexpected = unexpected_outcomes(rows, proto)
    a_ref, a_tgt = [], []
    for f in v1.result_files(os.path.join(root, 'A')):
        r = json.load(open(f, encoding='utf-8'))
        conditions[f'A/{v1.run_label(f)}'] = condition_problems(r, 'A', proto)
        (a_ref if v1.run_label(f).startswith('reference') else a_tgt).append(r)
    a_valid_ref = [r for r in a_ref if not v1.a_validity(r) and not condition_problems(r, 'A', proto)]
    a_valid_tgt = [r for r in a_tgt if not v1.a_validity(r) and not condition_problems(r, 'A', proto)]
    a_diffs = [v1.a_compare(r, t) for r in a_valid_ref for t in a_valid_tgt]
    need = proto['sample']['min_valid_sessions']
    a_verdict = 'INCONCLUSIVE' if (len(a_valid_ref) < need or len(a_valid_tgt) < need) else ('PASS' if all(not d for d in a_diffs) else 'FAIL')
    verdict = 'FAIL' if 'FAIL' in (overall, a_verdict) else ('INCONCLUSIVE' if 'INCONCLUSIVE' in (overall, a_verdict) else 'PASS')
    out = {'protocol_version': proto['version'], 'conditions_not_verified': {k: v for k, v in conditions.items() if v},
           'runs': len(conditions), 'part_A': {'verdict': a_verdict, 'comparisons': len(a_diffs), 'with_differences': sum(1 for d in a_diffs if d)},
           'part_B': {'verdict': overall, 'endpoints': res}, 'verdict': verdict, 'class_counts': v2.class_counts(rows),
           'early_turn_or_unexpected_lag_runs': unexpected}
    json.dump(out, open(os.path.join(root, 'evaluation.json'), 'w', encoding='utf-8', newline='\n'), indent=1)
    print('runs', out['runs'], 'with unverified conditions', len(out['conditions_not_verified']))
    print('part A', a_verdict, f'({len(a_diffs)} comparisons)')
    for k, r in res.items():
        lo, hi = r['ci90']
        print(f"  {k:52s} {r['verdict']:12s} D {r['D'] if r['D'] is None else round(r['D'], 4)} CI90 [{lo if lo is None else round(lo, 4)}, {hi if hi is None else round(hi, 4)}] margin {r['margin']} sessions {r['sessions']}")
    print('class counts', json.dumps(out['class_counts']))
    print('runs with an early turn or a lag other than the development lag:', len(unexpected))
    for line in unexpected:
        print('  ' + line)
    print('D-12 protocol v3 verdict:', verdict)


if __name__ == '__main__':
    command, rest = sys.argv[1], sys.argv[2:]
    {'develop': cmd_develop, 'manifest': cmd_manifest, 'session': cmd_session, 'evaluate': cmd_evaluate}[command](rest)
