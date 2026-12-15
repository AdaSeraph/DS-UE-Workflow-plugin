"""Deviation D-12 protocol v2 (user decision 2026-10-04): network replication compared by outcome classes with their
frequencies and by continuous behaviour, paired by editor session, predeclared and frozen before a fresh evaluation set.

v1 (`d12_protocol.py`, `procedures/d12-protocol-v1.json`) stays unchanged with its records (set 2 PASS, set 3 FAIL).
v2 reuses v1's scenarios (part A matched inputs, part B with 0 / 60 ms emulated latency) and v1's per-pair metrics, adds
the outcome classification found in development, and replaces v1's median-and-range rule with a session-paired
equivalence analysis. The protocol file holds every number the evaluation uses.

Usage:
  py -3 d12_protocol_v2.py develop  <protocol json> <out json>      reference-versus-reference stability of the design,
                                                                     from existing reference sessions (development only)
  py -3 d12_protocol_v2.py manifest <protocol json> <eval root> [<target project dir>]   before the first evaluation run
  py -3 d12_protocol_v2.py session  <protocol json> <eval root> <session index> <reference port> <target port>
  py -3 d12_protocol_v2.py evaluate <protocol json> <eval root>
`session` and `evaluate` refuse a protocol or script whose sha256 differs from the manifest.

Outcome classes (per run, simulated proxy): the proxy's turn starts `turn_delay_frames` after the server character's
(first frame whose yaw differs by more than 1 degree from the yaw at the window start); with `lag_frames` (the
latency alignment) the phase is `phase = turn_delay - lag - phase_base`: 0 early, 1 one frame late, 2 two frames late.
In development every raw / aligned yaw-error p95 value was a function of (lag, turn delay) alone, and the lag a state
shared by the editor session (3 or 4 frames at 60 ms), so v2 compares the phase, which does not depend on the lag
state, instead of the yaw percentiles. Owning client at 60 ms: a correction event (a per-frame jump of more than
`correction_cm` beyond the server's motion) occurs in some runs and not others.

Analysis: for each endpoint, condition and pair, per session s with enough valid runs on both sides,
d_s = mean(target runs of s) - mean(reference runs of s); D = mean of d_s over sessions, with a two-sided 90 % t interval
over sessions (the session is the unit: runs of one session share the session's state). Equivalence endpoints: PASS
when the interval lies inside (-margin, +margin); FAIL when it lies entirely outside; otherwise INCONCLUSIVE.
Non-inferiority endpoints (a bad outcome must not be more frequent in the target): PASS when the upper bound is below
the margin; FAIL when the lower bound is at or above it; otherwise INCONCLUSIVE. Fewer valid sessions than declared:
INCONCLUSIVE. Not detecting a difference is never a PASS by itself: a PASS needs the interval inside the margin.
"""
import json
import math
import os
import random
import statistics
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'pipeline'))
sys.path.insert(0, HERE)

import runtime_tests as rt  # noqa: E402
import d12_protocol as v1  # noqa: E402

MAPPING_FILE = os.path.join(HERE, '..', '..', 'spec', 'mapping.json')
# Two-sided 90 % t quantiles (= one-sided 95 %), df 1..40.
T95 = [6.314, 2.920, 2.353, 2.132, 2.015, 1.943, 1.895, 1.860, 1.833, 1.812, 1.796, 1.782, 1.771, 1.761, 1.753, 1.746,
       1.740, 1.734, 1.729, 1.725, 1.721, 1.717, 1.714, 1.711, 1.708, 1.706, 1.703, 1.701, 1.699, 1.697, 1.696, 1.694,
       1.692, 1.691, 1.690, 1.688, 1.687, 1.686, 1.685, 1.684]


def sha256(path):
    return v1.sha256(path)


# ------------------------------------------------------------------------------------------------- per-run metrics

def turn_start(rows, lo, hi):
    if lo not in rows:
        return None
    y0 = v1.yaw(rows[lo])
    return next((f for f in sorted(rows) if lo <= f <= hi and abs(v1.wrap(v1.yaw(rows[f]) - y0)) > 1.0), None)


def run_metrics(result, proto):
    """v1's per-pair metrics plus the v2 outcome variables, per pair; 'valid' as in v1."""
    base = v1.run_metrics(result)
    pairs = v1.pairs(result.get('track') or [])
    out = {}
    for name, m in base.items():
        m = dict(m)
        client, server = pairs.get(name, ({}, {}))
        w = v1.WINDOWS[name]
        if m.get('valid'):
            a0, a1 = w['active']
            lag = m['lag_frames']
            aligned = [f for f in range(a0, a1 + 1) if f in client and (f - lag) in server]
            m['yaw_err_mean_aligned_deg'] = sum(abs(v1.wrap(v1.yaw(client[f]) - v1.yaw(server[f - lag]))) for f in aligned) / max(1, len(aligned))
            m['recovered'] = 1.0 if m.get('converged') else 0.0
            m['failed_to_recover'] = 0.0 if m.get('converged') else 1.0
            m['any_snap'] = 1.0 if m.get('snaps', 0) > 0 else 0.0
            if name == 'simulated_proxy':
                ts, tc = turn_start(server, a0, w['settle'][1]), turn_start(client, a0, w['settle'][1])
                if ts is None or tc is None:
                    m['valid'] = False
                    m['invalid_reason'] = 'turn start not found'
                else:
                    m['turn_delay_frames'] = tc - ts
                    m['phase'] = tc - ts - lag - proto['classes']['phase_base']
                    m['phase_late'] = 1.0 if m['phase'] >= 1 else 0.0
                    m['phase_worst'] = 1.0 if m['phase'] >= 2 else 0.0
            if name == 'owning_client':
                m['correction_event'] = 1.0 if m.get('snap_max_cm', 0.0) > proto['classes']['correction_cm'] else 0.0
        out[name] = m
    return out


# -------------------------------------------------------------------------------------------------------- analysis

def session_difference(r, t, stratify):
    """Mean target - reference of one session; r, t: [(stratum, value)]. Stratified: the difference within each stratum
    present on both sides, weighted by that stratum's run count; None when no stratum is shared."""
    if not stratify:
        return statistics.fmean(v for _, v in t) - statistics.fmean(v for _, v in r)
    num = den = 0.0
    for k in sorted({k for k, _ in r} & {k for k, _ in t}):
        rv, tv = [v for kk, v in r if kk == k], [v for kk, v in t if kk == k]
        w = len(rv) + len(tv)
        num += w * (statistics.fmean(tv) - statistics.fmean(rv))
        den += w
    return num / den if den else None


def paired_interval(ref_by_session, tgt_by_session, min_runs, stratify=False):
    """Session-paired difference: (D, low, high, sessions used, d_s list) with a two-sided 90 % t interval."""
    ds = []
    for s in sorted(set(ref_by_session) & set(tgt_by_session)):
        r, t = ref_by_session[s], tgt_by_session[s]
        if len(r) >= min_runs and len(t) >= min_runs:
            d = session_difference(r, t, stratify)
            if d is not None:
                ds.append(d)
    n = len(ds)
    if n < 2:
        return None, None, None, n, ds
    d = statistics.fmean(ds)
    se = statistics.stdev(ds) / math.sqrt(n)
    q = T95[min(n - 1, len(T95)) - 1]
    return d, d - q * se, d + q * se, n, ds


def wilson(k, n, z):
    if n <= 0:
        return 0.0, 0.0, 1.0
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return p, max(0.0, centre - half), min(1.0, centre + half)


def newcombe(ref_by_session, tgt_by_session, min_runs, design_effect, z=1.6449):
    """Rare binary outcome: target - reference risk difference over pooled runs of the sessions usable on both sides,
    Newcombe hybrid score interval (two-sided 90 %), each side's run count divided by the declared design effect
    (session clustering). Returns (D, low, high, sessions used)."""
    rk = rn = tk = tn = 0
    sessions = 0
    for s in sorted(set(ref_by_session) & set(tgt_by_session)):
        r, t = ref_by_session[s], tgt_by_session[s]
        if len(r) >= min_runs and len(t) >= min_runs:
            sessions += 1
            rk += sum(v for _, v in r); rn += len(r)
            tk += sum(v for _, v in t); tn += len(t)
    if sessions < 2:
        return None, None, None, sessions
    p1, l1, u1 = wilson(tk / design_effect, tn / design_effect, z)
    p2, l2, u2 = wilson(rk / design_effect, rn / design_effect, z)
    d = p1 - p2
    return d, d - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2), d + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2), sessions


def judge(kind, margin, d, lo, hi, n, min_sessions):
    if d is None or n < min_sessions:
        return 'INCONCLUSIVE'
    if kind == 'equivalence':
        if -margin < lo and hi < margin:
            return 'PASS'
        if hi <= -margin or lo >= margin:
            return 'FAIL'
        return 'INCONCLUSIVE'
    # non-inferiority: target - reference must stay below the margin
    if hi < margin:
        return 'PASS'
    if lo >= margin:
        return 'FAIL'
    return 'INCONCLUSIVE'


def evaluate_rows(rows, proto):
    """rows: [(side, session, condition, metrics)] -> per endpoint verdicts and the overall verdict."""
    res = {}
    verdicts = []
    for ep in proto['endpoints']:
        for cond in ep['conditions']:
            key = f"{cond}/{ep['pair']}/{ep['metric']}"
            by = {'reference': {}, 'target': {}}
            for side, session, c, m in rows:
                pm = m.get(ep['pair']) or {}
                if c == cond and pm.get('valid') and ep['metric'] in pm:
                    by[side].setdefault(session, []).append((pm.get('lag_frames'), float(pm[ep['metric']])))
            strat = cond in ep.get('stratify_by_lag', [])
            if ep.get('method') == 'newcombe':
                m_runs = proto['sample']['runs_per_side_per_condition']
                de = 1 + (m_runs - 1) * proto['analysis_parameters']['icc']
                d, lo, hi, n = newcombe(by['reference'], by['target'], proto['sample']['min_valid_runs_per_side_per_session'], de)
                strat = False
            else:
                d, lo, hi, n, ds = paired_interval(by['reference'], by['target'], proto['sample']['min_valid_runs_per_side_per_session'], strat)
            v = judge(ep['kind'], ep['margin'], d, lo, hi, n, proto['sample']['min_valid_sessions'])
            res[key] = {'kind': ep['kind'], 'method': ep.get('method', 'session_paired_t'), 'margin': ep['margin'], 'D': d, 'ci90': [lo, hi], 'sessions': n, 'verdict': v,
                        'stratified_by_lag': strat,
                        'reference_mean': statistics.fmean([x for vs in by['reference'].values() for _, x in vs]) if by['reference'] else None,
                        'target_mean': statistics.fmean([x for vs in by['target'].values() for _, x in vs]) if by['target'] else None}
            verdicts.append(v)
    overall = 'FAIL' if 'FAIL' in verdicts else ('INCONCLUSIVE' if 'INCONCLUSIVE' in verdicts else 'PASS')
    return res, overall


# --------------------------------------------------------------------------------------------- development (design)

def cmd_develop(args):
    """Reference-versus-reference stability of the predeclared design, from existing reference sessions only: K
    simulated evaluations, each drawing `sessions` sessions with replacement and, within each, `runs` runs per pseudo
    side with replacement from that session's reference runs (paired: both pseudo sides share the session, as both
    editors share a machine session), and an unpaired variant (the pseudo sides come from two different sessions: no
    shared session state). A design is fit for its conclusion when ref-vs-ref gives PASS at least proto
    ['sample']['min_ref_vs_ref_pass'] of the time and FAIL essentially never."""
    proto = json.load(open(args[0], encoding='utf-8'))
    out_path = args[1]
    sessions = {}
    for root in proto['development']['reference_sources']:
        for cond in ('B0', 'B60'):
            for f in v1.result_files(os.path.join(root, cond)):
                lab = v1.run_label(f)
                side, sess = lab.split('.')[0], lab.split('.')[1]
                if side != 'reference':
                    continue
                m = run_metrics(json.load(open(f, encoding='utf-8')), proto)
                if all((m.get(p) or {}).get('valid') for p in ('simulated_proxy', 'owning_client')):
                    sessions.setdefault((cond, f'{os.path.basename(root)}.{sess}'), []).append(m)
    rnd = random.Random(proto['development']['seed'])
    K = proto['development']['simulations']
    S, M = proto['sample']['sessions'], proto['sample']['runs_per_side_per_condition']
    report = {'sessions_available': {f'{c}/{s}': len(v) for (c, s), v in sessions.items()}, 'design': {'sessions': S, 'runs': M}}
    q = proto['development']['session_mismatch_probability']

    def regress(m):
        """Sensitivity: a target whose proxy turns one frame later in every run, whose aligned position error is 1 cm
        larger, and whose owning client corrects in every run (each must FAIL its endpoint)."""
        m = json.loads(json.dumps(m))
        sp, oc = m['simulated_proxy'], m['owning_client']
        sp['phase'] += 1
        sp['phase_late'] = 1.0 if sp['phase'] >= 1 else 0.0
        sp['phase_worst'] = 1.0 if sp['phase'] >= 2 else 0.0
        sp['err_pos_aligned_p95_cm'] += 1.0
        oc['correction_event'] = 1.0
        return m
    for variant in ('paired', 'mixed', 'unpaired', 'regression'):
        counts = {}
        overall = {'PASS': 0, 'FAIL': 0, 'INCONCLUSIVE': 0}
        for _ in range(K):
            rows = []
            for i in range(S):
                for cond in ('B0', 'B60'):
                    keys = [k for k in sessions if k[0] == cond and len(sessions[k]) >= 2]
                    a = rnd.choice(keys)
                    differ = variant == 'unpaired' or (variant == 'mixed' and rnd.random() < q)
                    b = rnd.choice([k for k in keys if k != a] or keys) if differ else a
                    for _ in range(M):
                        rows.append(('reference', f's{i}', cond, rnd.choice(sessions[a])))
                        t = rnd.choice(sessions[b])
                        rows.append(('target', f's{i}', cond, regress(t) if variant == 'regression' else t))
            res, ov = evaluate_rows(rows, proto)
            overall[ov] += 1
            for key, r in res.items():
                counts.setdefault(key, {'PASS': 0, 'FAIL': 0, 'INCONCLUSIVE': 0})[r['verdict']] += 1
        if variant == 'regression':
            K_used = K
        report[variant] = {'overall': {k: v / K for k, v in overall.items()},
                           'endpoints': {k: {kk: vv / K for kk, vv in c.items()} for k, c in counts.items()}}
    json.dump(report, open(out_path, 'w', encoding='utf-8', newline='\n'), indent=1)
    for variant in ('paired', 'mixed', 'unpaired', 'regression'):
        print(variant, 'overall', report[variant]['overall'])
        for k, c in report[variant]['endpoints'].items():
            print(f'  {k:52s} PASS {c["PASS"]:.3f} INCONCLUSIVE {c["INCONCLUSIVE"]:.3f} FAIL {c["FAIL"]:.3f}')


# ---------------------------------------------------------------------------------------------- evaluation runs

def cmd_manifest(args):
    protocol, root = args[0], args[1]
    target = args[2] if len(args) > 2 else 'D:/ALSRecon/ALSRTarget'
    os.makedirs(root, exist_ok=True)
    path = os.path.join(root, 'MANIFEST.json')
    if os.path.exists(path):
        raise SystemExit(f'{path} exists: an evaluation set is collected once')
    if any(f.startswith('result.') for d, _, fs in os.walk(root) for f in fs):
        raise SystemExit('results already present: the manifest must precede the evaluation runs')
    git = lambda *a: subprocess.run(['git', *a], cwd=HERE, capture_output=True, text=True).stdout.strip()  # noqa: E731
    json.dump({'protocol': os.path.abspath(protocol).replace(os.sep, '/'), 'protocol_sha256': sha256(protocol),
               'script_sha256': sha256(os.path.abspath(__file__)), 'v1_script_sha256': sha256(os.path.join(HERE, 'd12_protocol.py')),
               'runtime_tests_sha256': sha256(os.path.join(HERE, '..', 'pipeline', 'runtime_tests.py')),
               'bridge': {'source': v1.bridge_identity(os.path.join(HERE, '..', '..', 'ALSAgentBridge', 'Source')),
                          'reference': v1.bridge_identity('D:/ALSRecon/ALSRReference/Plugins/ALSAgentBridge/Source'),
                          'target': v1.bridge_identity(os.path.join(target, 'Plugins', 'ALSAgentBridge', 'Source')),
                          'target_project': target},
               'git': {'head': git('rev-parse', 'HEAD'), 'status': git('status', '--short', '--', '..', '../../procedures')},
               'written_at': time.strftime('%Y-%m-%dT%H:%M:%S'), 'note': 'written before any evaluation run of this set'},
              open(path, 'w', encoding='utf-8', newline='\n'), indent=1)
    print('manifest written', path)


def check_manifest(protocol, root):
    m = json.load(open(os.path.join(root, 'MANIFEST.json'), encoding='utf-8'))
    if sha256(protocol) != m['protocol_sha256'] or sha256(os.path.abspath(__file__)) != m['script_sha256'] or \
            sha256(os.path.join(HERE, 'd12_protocol.py')) != m['v1_script_sha256'] or \
            sha256(os.path.join(HERE, '..', 'pipeline', 'runtime_tests.py')) != m['runtime_tests_sha256']:
        raise SystemExit('protocol or a script differs from the evaluation manifest; refusing')
    return m


def session_order(proto, index):
    """The predeclared run order of one session: part A (one run per side, side order alternating by session), then the
    two part-B conditions in an order drawn from the declared seed, each as counterbalanced side blocks
    (reference, target, target, reference, ...) of `block` runs."""
    rnd = random.Random(proto['order']['seed'] + index)
    conds = list(proto['order']['conditions'])
    rnd.shuffle(conds)
    steps = [('A', 'reference'), ('A', 'target')] if index % 2 == 0 else [('A', 'target'), ('A', 'reference')]
    m, b = proto['sample']['runs_per_side_per_condition'], proto['order']['block']
    pattern = ['reference', 'target', 'target', 'reference'] if index % 2 == 0 else ['target', 'reference', 'reference', 'target']
    for cond in conds:
        done = {'reference': 0, 'target': 0}
        k = 0
        while done['reference'] < m or done['target'] < m:
            side = pattern[k % 4]
            k += 1
            n = min(b, m - done[side])
            steps += [(cond, side)] * n
            done[side] += n
    return steps


def cmd_session(args):
    protocol, root, index, ref_port, tgt_port = args[0], args[1], int(args[2]), int(args[3]), int(args[4])
    check_manifest(protocol, root)
    proto = json.load(open(protocol, encoding='utf-8'))
    label = f's{index:02d}'
    mapping = {m['source']: m['target'] for m in json.load(open(MAPPING_FILE, encoding='utf-8'))['items']}
    scen = {'A': v1.SCENARIOS['A'](), 'B0': v1.SCENARIOS['B0'](), 'B60': v1.SCENARIOS['B60']()}
    count = {}
    log = os.path.join(root, f'session.{label}.log')
    for cond, side in session_order(proto, index):
        count[(cond, side)] = count.get((cond, side), 0) + 1
        name = f'{side}.{label}.{count[(cond, side)]}'
        port, side_mapping = (ref_port, {}) if side == 'reference' else (tgt_port, mapping)
        with open(log, 'a', encoding='utf-8') as f:
            f.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} {cond} {name}\n")
        res = rt.Side(name, port, side_mapping, os.path.join(root, cond)).run(scen[cond])
        print(cond, name, 'issues', res.get('issues'))
    with open(log, 'a', encoding='utf-8') as f:
        f.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} session {label} done\n")


def cmd_evaluate(args):
    protocol, root = args[0], args[1]
    check_manifest(protocol, root)
    proto = json.load(open(protocol, encoding='utf-8'))
    rows = []
    for cond in ('B0', 'B60'):
        for f in v1.result_files(os.path.join(root, cond)):
            lab = v1.run_label(f)
            side, sess = lab.split('.')[0], lab.split('.')[1]
            rows.append((side, sess, cond, run_metrics(json.load(open(f, encoding='utf-8')), proto)))
    res, overall = evaluate_rows(rows, proto)
    # Part A: exact identity of every target run with every reference run (as v1, under v1's comparison).
    a_ref = [json.load(open(f, encoding='utf-8')) for f in v1.result_files(os.path.join(root, 'A')) if v1.run_label(f).startswith('reference')]
    a_tgt = [json.load(open(f, encoding='utf-8')) for f in v1.result_files(os.path.join(root, 'A')) if v1.run_label(f).startswith('target')]
    a_diffs = [v1.a_compare(r, t) for r in a_ref for t in a_tgt]
    a_valid = all(not v1.a_validity(x) for x in a_ref + a_tgt) if (a_ref and a_tgt) else False
    a_verdict = 'INCONCLUSIVE' if (len(a_ref) < proto['sample']['min_valid_sessions'] or len(a_tgt) < proto['sample']['min_valid_sessions'] or not a_valid) \
        else ('PASS' if all(len(d) == 0 for d in a_diffs) else 'FAIL')
    verdict = 'FAIL' if 'FAIL' in (overall, a_verdict) else ('INCONCLUSIVE' if 'INCONCLUSIVE' in (overall, a_verdict) else 'PASS')
    out = {'protocol_version': proto['version'], 'part_A': {'verdict': a_verdict, 'comparisons': len(a_diffs),
                                                           'with_differences': sum(1 for d in a_diffs if d)},
           'part_B': {'verdict': overall, 'endpoints': res}, 'verdict': verdict,
           'class_counts': class_counts(rows)}
    json.dump(out, open(os.path.join(root, 'evaluation.json'), 'w', encoding='utf-8', newline='\n'), indent=1)
    print('part A', a_verdict, f'({len(a_diffs)} comparisons)')
    for k, r in res.items():
        lo, hi = r['ci90']
        print(f"  {k:52s} {r['verdict']:12s} D {r['D'] if r['D'] is None else round(r['D'], 4)} CI90 [{lo if lo is None else round(lo, 4)}, {hi if hi is None else round(hi, 4)}] margin {r['margin']} sessions {r['sessions']}")
    print('class counts', json.dumps(out['class_counts']))
    print('D-12 protocol v2 verdict:', verdict)


def class_counts(rows):
    c = {}
    for side, sess, cond, m in rows:
        sp = m.get('simulated_proxy') or {}
        if sp.get('valid') and 'phase' in sp:
            key = f"{cond}/{side}/lag{sp['lag_frames']}/phase{sp['phase']}"
            c[key] = c.get(key, 0) + 1
    return dict(sorted(c.items()))


if __name__ == '__main__':
    command, rest = sys.argv[1], sys.argv[2:]
    {'develop': cmd_develop, 'manifest': cmd_manifest, 'session': cmd_session, 'evaluate': cmd_evaluate}[command](rest)
