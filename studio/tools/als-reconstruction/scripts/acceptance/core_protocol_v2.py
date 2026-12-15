"""Core runtime validation protocol v2 (user decision 2026-10-04, option 1): the core scenario compared on what the
reconstruction controls, with one narrow, justified exclusion; protocol v1 (`core_protocol.py`) and its FAIL are kept.

Scenario `core_trace_steps` (runtime_tests): the core scenario traced every frame with exact values plus a per-physics-
step record, harness 2 (world-tick frames, reseeded random generators, one editor at a time), input isolation.

Alignment and phase. Frame f = the f-th world tick of play world 0 (harness 2). The bridge samples frame f's record
in the engine loop after world tick f (including its physics step and the pull of its results) and before world tick
f + 1. A physics step record is taken at the step's start (FPhysScene_Chaos::OnPhysScenePreTick, after the deferred
kinematic updates of the tracked mesh were sent) and carries the timeline frame it belongs to. Simulation time is the
world's frame delta (`wt` second value); the absolute world time base and the wall clock (`wc`, `frame_wall_ms`) are
recorded, never compared.

Compared, every frame (local player, world 0): xb (actor location / rotation / velocity and mesh location / rotation as
bit patterns), cr (control rotation bits), wt.dt, ph / cs (bone-space / component-space pose hashes), ch (animation curves), p (ALS state), mm,
crouched, rm (root motion: active montage and its position, root-motion sources active, the animation root-motion
translation), mce (mesh collision state), bsim (which bodies simulate), sim, and from pk the number of solver steps in
the frame and whether a deferred kinematic update is still pending. Compared, every body, every frame: its transform
(location and rotation). Compared, every physics step: step delta, the hash of the kinematic targets of the
non-simulating bodies, the hash of the same bodies' pose at the step, the simulating-body count.

Body velocities (linear, angular), per body and frame, are compared when the body simulates, when the mesh collision
allows physics contacts (mce PhysicsOnly 2 or QueryAndPhysics 3), and on the frames feeding a kinematic-to-simulating
transition (frames S-2 .. S, S = a frame on which a body starts simulating: ALS StartRagdollingImplementation reads the
pelvis velocity into RagdollingState.Velocity and ConstraintRagdollSpeed reads and clamps every body's velocity; the
value it reads is the one sampled at frame S-1). Otherwise — a non-simulating body of a mesh without physics contacts,
outside a transition window — the velocity is the solver's report of the kinematic target displacement, consumed by
no ALS, bridge or relevant engine path (references/deviations.md § Core: velocity classification): recorded, not
compared, and every difference there is listed as an anomaly of the run.

Validity and rule (procedures/core-protocol-v2.json). A run that could not be assessed is invalid: an issue of the
harness or of play-session isolation (any issue the bridge did not raise at a timeline step), not harness 2, viewport
input not ignored, a compared field missing, no physics step record (the step hook did not run); a reference run also
when a timeline step raised an issue or its frame or step count is not the declared one (the scenario did not execute
as designed on the reference). On a target run, timeline-step issues and the frame and step counts are compared values:
a target run that differs there differs from the reference. Verdict: FAIL when a valid target run is identical to no
valid reference run, or has observation differences against the one it matches; otherwise INCONCLUSIVE with fewer
valid runs per side than declared; otherwise PASS. Every excluded-velocity difference of any compared pair (reference
with reference, target with reference) is listed as an anomaly.

Usage:
  py -3 core_protocol_v2.py develop  <protocol json> <out json> <run dir> [<run dir> ...]   (existing data only)
  py -3 core_protocol_v2.py manifest <protocol json> <eval root> [<target project dir>]
  py -3 core_protocol_v2.py session  <protocol json> <eval root> <session index> <reference port> <target port>
  py -3 core_protocol_v2.py evaluate <protocol json> <eval root>
"""
import glob
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'pipeline'))
sys.path.insert(0, HERE)

import runtime_tests as rt  # noqa: E402
from d12_protocol import bridge_identity, sha256  # noqa: E402

MAPPING_FILE = os.path.join(HERE, '..', '..', 'spec', 'mapping.json')
SCENARIO = 'core_trace_steps'
FRAME_FIELDS = ['xb', 'cr', 'wt.dt', 'ph', 'cs', 'ch', 'p', 'mm', 'crouched', 'rm', 'mce', 'bsim', 'sim', 'pk.steps', 'pk.deferred']
PHYSICS_CONTACT = (2, 3)        # ECollisionEnabled PhysicsOnly, QueryAndPhysics
TRANSITION_BEFORE = 2           # frames S-2 .. S around a kinematic-to-simulating transition


def scenario():
    return dict(rt.SCENARIOS[SCENARIO](), harness=rt.HARNESS_VERSION)


def player_rows(result):
    return {t['f']: t for t in result.get('track') or [] if t['w'] == 0 and t['local']}


def frame_value(rows, f, key):
    row = rows[f]
    if key == 'wt.dt':
        return (row.get('wt') or '').split()[1:2]
    if key in ('pk.steps', 'pk.deferred'):
        pk = (row.get('pk') or '').split()
        if not pk:
            return None
        if key == 'pk.deferred':
            return pk[1]
        prev = (rows.get(f - 1) or {}).get('pk')
        return int(pk[0]) - int(prev.split()[0]) if prev else None
    return row.get(key)


def simulating(row):
    """Bodies simulating on this frame; a run recorded before the bsim field (development data only) counts every body as
    simulating while its sim flag is set."""
    if 'bsim' not in row:
        return set(row.get('bodies') or {}) if row.get('sim') else set()
    return set(b for b in (row.get('bsim') or '').split(',') if b)


def transition_frames(rows):
    """Frames S at which some body starts simulating (in bsim at S, not at S - 1)."""
    out = []
    for f in sorted(rows):
        if f - 1 in rows and simulating(rows[f]) - simulating(rows[f - 1]):
            out.append(f)
    return out


def velocity_compared(rows, f, body, windows):
    row = rows[f]
    if body in simulating(row):
        return True
    if row.get('mce') in PHYSICS_CONTACT:
        return True
    return any(s - TRANSITION_BEFORE <= f <= s for s in windows)


def body_parts(hexvalues):
    v = hexvalues.split()
    return v[:7], v[7:]          # transform (location, rotation) / velocities (linear, angular)


def step_rows(result):
    """[(timeline frame, dt bits, targets hash, pose hash, simulating)] in step order."""
    out = []
    for s in result.get('phys_steps') or []:
        p = s.split()
        out.append((int(p[0]), p[3], p[4], p[5], p[6]))
    return out


def step_issues(result):
    """Issues raised by the bridge at a timeline step ('frame <n>: ...'): the scenario did not execute as written."""
    return [i for i in result.get('issues') or [] if i.startswith('frame ')]


def harness_issues(result):
    """Every other issue: harness, play session, isolation (external input), timeout."""
    return [i for i in result.get('issues') or [] if not i.startswith('frame ')]


def compare_runs(a, b):
    """First difference between two runs on the compared values (or None), and the excluded-velocity anomalies."""
    if step_issues(a) != step_issues(b):
        return {'what': 'timeline step issues differ', 'a': step_issues(a)[:3], 'b': step_issues(b)[:3]}, []
    ra, rb = player_rows(a), player_rows(b)
    if set(ra) != set(rb):
        return {'what': 'frames differ', 'frames_a': len(ra), 'frames_b': len(rb)}, []
    windows = sorted(set(transition_frames(ra)) | set(transition_frames(rb)))
    anomalies = []
    first = None
    for f in sorted(ra):
        diff = [k for k in FRAME_FIELDS if frame_value(ra, f, k) != frame_value(rb, f, k)]
        ba, bb = ra[f].get('bodies') or {}, rb[f].get('bodies') or {}
        if set(ba) != set(bb):
            diff.append('bodies (set)')
        for body in sorted(set(ba) & set(bb)):
            (ta, va), (tb, vb) = body_parts(ba[body]), body_parts(bb[body])
            if ta != tb:
                diff.append(f'body {body} transform')
            if va != vb:
                if velocity_compared(ra, f, body, windows) or velocity_compared(rb, f, body, windows):
                    diff.append(f'body {body} velocity')
                else:
                    anomalies.append((f, body))
        if diff and first is None:
            first = {'frame': f, 'fields': diff}
    if first is None:
        sa, sb = step_rows(a), step_rows(b)
        if len(sa) != len(sb):
            first = {'what': 'physics step count differs', 'a': len(sa), 'b': len(sb)}
        else:
            for k, (x, y) in enumerate(zip(sa, sb)):
                if x != y:
                    first = {'step': k, 'frame': x[0], 'fields': [n for n, u, v in zip(('frame', 'dt', 'targets', 'pose', 'simulating'), x, y) if u != v]}
                    break
    frames = sorted({f for f, _ in anomalies})
    return first, [{'frames': frames, 'bodies': sorted({b for _, b in anomalies})}] if anomalies else []


def validity(result, proto, side='reference'):
    """Why a run could not be assessed (empty: valid). See the module docstring for what is a validity condition and
    what is a compared value."""
    problems = []
    if harness_issues(result):
        problems.append(f'harness issues: {harness_issues(result)[:3]}')
    rows = player_rows(result)
    steps = len(result.get('phys_steps') or [])
    if side == 'reference':
        if step_issues(result):
            problems.append(f'reference timeline step issues: {step_issues(result)[:3]}')
        if len(rows) != proto['tracked_frames']:
            problems.append(f'{len(rows)} tracked frames ({proto["tracked_frames"]} expected)')
        if steps != proto['tracked_frames'] - 1:
            problems.append(f'{steps} physics step records ({proto["tracked_frames"] - 1} expected)')
    if not rows:
        problems.append('no tracked frame')
    if not steps:
        problems.append('no physics step record (step hook did not run)')
    if not result.get('count_world_ticks') or result.get('rng_seed', -1) < 0:
        problems.append('not run under harness 2')
    if result.get('viewport_input_ignored') is not True:
        problems.append('play session did not ignore viewport input')
    missing = [k for k in ('cr', 'pk', 'mce', 'bsim', 'rm', 'bodies') if any(k not in r for r in rows.values())]
    if missing:
        problems.append(f'fields missing: {missing}')
    return problems


def evaluate_results(results, proto, require_valid=True):
    """results: {label: result}; label '<side>.<session>.<i>'."""
    runs = {'reference': {}, 'target': {}}
    invalid = {}
    for label, r in sorted(results.items()):
        p = validity(r, proto, label.split('.')[0]) if require_valid else []
        if p:
            invalid[label] = p
            continue
        runs[label.split('.')[0]][label] = r
    out = {'invalid': invalid, 'valid_runs': {k: len(v) for k, v in runs.items()}, 'reference_self': [], 'target_runs': [],
           'anomalies': []}
    refs = sorted(runs['reference'])
    for i, a in enumerate(refs):
        for b in refs[i + 1:]:
            d, an = compare_runs(runs['reference'][a], runs['reference'][b])
            out['reference_self'].append({'a': a, 'b': b, 'first_difference': d})
            out['anomalies'] += [dict(x, a=a, b=b) for x in an]
    for t in sorted(runs['target']):
        matches, firsts = [], []
        for r in refs:
            d, an = compare_runs(runs['target'][t], runs['reference'][r])
            if d is None:
                matches.append(r)
            firsts.append({'reference': r, 'first_difference': d})
            out['anomalies'] += [dict(x, a=t, b=r) for x in an]
        obs = len(rt.compare(runs['reference'][matches[0]], runs['target'][t], scenario())['differences']) if matches else None
        out['target_runs'].append({'target': t, 'identical_reference_runs': matches, 'observation_differences': obs,
                                   'first_differences': firsts[:3]})
    out['anomaly_runs'] = sorted({x['a'] for x in out['anomalies']} | {x['b'] for x in out['anomalies']})
    enough = all(v >= proto['sample']['min_valid_runs_per_side'] for v in out['valid_runs'].values())
    failed = bool(refs) and any(not x['identical_reference_runs'] or x['observation_differences'] != 0 for x in out['target_runs'])
    out['verdict'] = 'FAIL' if failed else ('INCONCLUSIVE' if not enough else 'PASS')
    return out


def cmd_develop(args):
    """Existing data only: apply the comparator to existing core trace runs (fields the run does not carry are
    reported as missing, not invented) and report, per pair of runs, the first compared difference and the excluded
    anomalies."""
    proto, out_path, dirs = json.load(open(args[0], encoding='utf-8')), args[1], args[2:]
    results = {}
    for d in dirs:
        for f in sorted(glob.glob(os.path.join(d, 'result.*.json'))):
            label = os.path.basename(f)[7:-5]
            side = 'reference' if label.startswith('reference') else 'target'
            results[f'{side}.{os.path.basename(os.path.dirname(os.path.dirname(f)))}.{label}'] = json.load(open(f, encoding='utf-8'))
    report = {'runs': len(results), 'missing_fields': {}, 'pairs': []}
    for label, r in results.items():
        rows = player_rows(r)
        report['missing_fields'][label] = [k for k in ('pk', 'mce', 'bsim', 'rm', 'bodies') if any(k not in x for x in rows.values())] + \
            ([] if r.get('phys_steps') else ['phys_steps'])
    labels = sorted(results)
    base = labels[0]
    for other in labels[1:]:
        d, an = compare_runs(results[base], results[other])
        report['pairs'].append({'a': base, 'b': other, 'first_difference': d, 'anomalies': an})
    json.dump(report, open(out_path, 'w', encoding='utf-8', newline='\n'), indent=1)
    for p in report['pairs']:
        print(p['b'], 'first difference', p['first_difference'], 'anomalies', p['anomalies'])


def cmd_manifest(args):
    protocol, root = args[0], args[1]
    target = args[2] if len(args) > 2 else 'D:/ALSRecon/ALSRTarget'
    os.makedirs(root, exist_ok=True)
    path = os.path.join(root, 'MANIFEST.json')
    if os.path.exists(path):
        raise SystemExit(f'{path} exists: an evaluation set is collected once')
    if glob.glob(os.path.join(root, '**', 'result.*.json'), recursive=True):
        raise SystemExit('results already present: the manifest must precede the evaluation runs')
    git = lambda *a: subprocess.run(['git', *a], cwd=HERE, capture_output=True, text=True).stdout.strip()  # noqa: E731
    json.dump({'protocol': os.path.abspath(protocol).replace(os.sep, '/'), 'protocol_sha256': sha256(protocol),
               'script_sha256': sha256(os.path.abspath(__file__)),
               'runtime_tests_sha256': sha256(os.path.join(HERE, '..', 'pipeline', 'runtime_tests.py')),
               'bridge': {'source': bridge_identity(os.path.join(HERE, '..', '..', 'ALSAgentBridge', 'Source')),
                          'reference': bridge_identity('D:/ALSRecon/ALSRReference/Plugins/ALSAgentBridge/Source'),
                          'target': bridge_identity(os.path.join(target, 'Plugins', 'ALSAgentBridge', 'Source')),
                          'target_project': target},
               'git': {'head': git('rev-parse', 'HEAD'), 'status': git('status', '--short', '--', '..', '../../procedures')},
               'written_at': time.strftime('%Y-%m-%dT%H:%M:%S'), 'note': 'written before any evaluation run of this set'},
              open(path, 'w', encoding='utf-8', newline='\n'), indent=1)
    print('manifest written', path)


def check_manifest(protocol, root):
    m = json.load(open(os.path.join(root, 'MANIFEST.json'), encoding='utf-8'))
    if sha256(protocol) != m['protocol_sha256'] or sha256(os.path.abspath(__file__)) != m['script_sha256'] or \
            sha256(os.path.join(HERE, '..', 'pipeline', 'runtime_tests.py')) != m['runtime_tests_sha256']:
        raise SystemExit('protocol, script or runtime_tests.py differs from the evaluation manifest; refusing')
    return m


def session_order(proto, index):
    """Counterbalanced side blocks: reference, target, target, reference (even sessions) or the reverse (odd)."""
    m, b = proto['sample']['runs_per_side_per_session'], proto['sample']['block']
    pattern = ['reference', 'target', 'target', 'reference'] if index % 2 == 0 else ['target', 'reference', 'reference', 'target']
    done, steps, k = {'reference': 0, 'target': 0}, [], 0
    while done['reference'] < m or done['target'] < m:
        side = pattern[k % 4]
        k += 1
        n = min(b, m - done[side])
        steps += [side] * n
        done[side] += n
    return steps


def cmd_session(args):
    protocol, root, index, ref_port, tgt_port = args[0], args[1], int(args[2]), int(args[3]), int(args[4])
    check_manifest(protocol, root)
    proto = json.load(open(protocol, encoding='utf-8'))
    label = f's{index:02d}'
    out = os.path.join(root, 'core')
    os.makedirs(out, exist_ok=True)
    mapping = {m['source']: m['target'] for m in json.load(open(MAPPING_FILE, encoding='utf-8'))['items']}
    print('warm-up', rt.warmup(os.path.join(root, f'warmup.{label}'), ref_port, tgt_port, mapping, False))
    count = {'reference': 0, 'target': 0}
    for side in session_order(proto, index):
        count[side] += 1
        port, side_mapping = (ref_port, {}) if side == 'reference' else (tgt_port, mapping)
        res = rt.Side(f'{side}.{label}.{count[side]}', port, side_mapping, out).run(scenario())
        print(side, label, count[side], 'issues', res.get('issues'))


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
    print('core protocol v2 verdict:', out['verdict'])


if __name__ == '__main__':
    command, rest = sys.argv[1], sys.argv[2:]
    {'develop': cmd_develop, 'manifest': cmd_manifest, 'session': cmd_session, 'evaluate': cmd_evaluate}[command](rest)
