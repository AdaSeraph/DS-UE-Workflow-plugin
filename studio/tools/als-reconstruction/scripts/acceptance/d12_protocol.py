"""Deviation D-12 validation protocol (user directive 2026-10-03): network replication equivalence in two parts.

  A. Animation/physics reconstruction equivalence under matched inputs. A B_Als_Character in the simulated-proxy role
     receives the recorded server states of spec/d12/feed-A.json (ReplicatedMovement, server timestamp, movement mode,
     crouch and the ALS replicated properties, each with its rep-notify) on a fixed frame schedule through the bridge op
     proxy_feed, so every run in both projects gets the same inputs at the same frames. Engine replay (demorec/demoplay)
     was tried first and rejected: its playback start and frame timing vary between runs (development evidence
     replay_feasibility). The proxy is observed (pose, curves, ALS animation state, blend spaces) and tracked per frame.
  B. Client network-smoothing behaviour under controlled network conditions: PIE listen server + client, the editor's
     network emulation (none, or a fixed latency on both ends). Every character in both worlds is tracked every frame.
     Metrics for the simulated proxy (the server player's character as drawn on the client) and the owning client (the
     client player's own character as drawn on the client), each against its server-side counterpart: lag, rotation and
     position error (raw and lag-aligned), convergence after the authoritative character comes to rest, persistent
     offsets at rest, and visible snaps.

The protocol (scenarios, conditions, alignment, metrics, run counts, thresholds and pass/fail rules) is frozen in
procedures/d12-protocol-v<N>.json before evaluation runs are collected. `evaluate` refuses to run when the protocol
file's sha256 differs from the one recorded in the evaluation manifest, which is written before the first evaluation
run (`manifest`). The script reports measurements and applies the frozen rules; it does not choose thresholds.

Usage:
  py -3 d12_protocol.py run <record_feed|A|B0|B60> <side: reference|target> <port> <runs> <out dir> [--session <label>]
  py -3 d12_protocol.py metrics <run dir>                         (writes metrics.json from the result files of a run dir)
  py -3 d12_protocol.py calibrate <dev root> [<session> ...]      (reference-only development: per-metric spreads and
                                                                   the split-session self-check of the margins)
  py -3 d12_protocol.py draft-protocol <dev root> <protocol json> <version>   (composes the protocol from the declared
                                                                   constants and the calibration; reviewed, then frozen)
  py -3 d12_protocol.py manifest <protocol json> <eval root>      (records the protocol hash before evaluation runs)
  py -3 d12_protocol.py session <protocol json> <eval root> <label> <reference port> <target port>
                                                                  (one evaluation session in the protocol's order)
  py -3 d12_protocol.py evaluate <protocol json> <eval root>      (frozen rules, reference vs target, evaluation.json)

Run directories: <root>/<scenario>/result.<side>.<session>.<i>.json.
"""
import hashlib
import json
import math
import os
import statistics
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'pipeline'))

import runtime_tests as rt  # noqa: E402

IA = rt.IA
MAPPING_FILE = os.path.join(HERE, '..', '..', 'spec', 'mapping.json')

ALS_REPLICATED = ['DesiredStance', 'DesiredGait', 'bDesiredAiming', 'DesiredRotationMode', 'ViewMode', 'OverlayMode',
                  'ReplicatedViewRotation', 'InputDirection', 'DesiredVelocityYawAngle']
FEED_FILE = os.path.join(HERE, '..', '..', 'spec', 'd12', 'feed-A.json')


# ---------------------------------------------------------------------------------------------------------- scenarios

def movement_script(start=20):
    """The server-side movement of part A: run forward, turn the view 90 degrees while running, walk, stop, crouch-walk,
    stand, jump."""
    return [rt.press(start, IA + 'IA_Als_Move', frames=120, value=[0.0, 1.0]),
            {'frame': start + 40, 'op': 'control_rotation', 'pitch': 0, 'yaw': 90},
            rt.press(start + 70, IA + 'IA_Als_Walk'),
            rt.press(start + 140, IA + 'IA_Als_Crouch'),
            rt.press(start + 150, IA + 'IA_Als_Move', frames=60, value=[0.0, 1.0]),
            rt.press(start + 220, IA + 'IA_Als_Crouch'),
            rt.press(start + 230, IA + 'IA_Als_Jump', frames=5, value=[1.0])]


def scenario_record_feed():
    """Records the server states that part A feeds to its proxy: a standalone run of movement_script, the authority
    character's movement and ALS replicated properties tracked every frame (frames 5..320)."""
    steps = [{'frame': 1, 'op': 'respawn_players'}, {'frame': 2, 'op': 'control_rotation', 'pitch': 0, 'yaw': 0},
             {'frame': 5, 'op': 'track', 'until': 320, 'props': ALS_REPLICATED}] + movement_script()
    return {'map': '/ALS/ALSExtras/Levels/L_Als_Grid', 'net_mode': 'Standalone', 'clients': 1, 'end_frame': 321, 'steps': steps}


A_PROXY = 'ALSR_FeedProxy'


def scenario_A():
    """Matched inputs: the proxy (spawned at the feed's start, simulated-proxy role) receives sample k of
    spec/d12/feed-A.json at frame 10 + k for every even k. The player stands at (-800, -500) looking 15 degrees left of
    the proxy's path, so the proxy is on screen (rendered: its pose and curves are evaluated every frame) and not behind
    the player. The proxy is observed every 10 frames and every character is tracked every frame."""
    steps = [{'frame': 1, 'op': 'respawn_players'},
             {'frame': 3, 'op': 'teleport', 'location': [-800.0, -500.0, 92.0], 'yaw': 15},
             {'frame': 10, 'op': 'proxy_feed', 'class': '/ALS/ALS/Character/B_Als_Character', 'feed': os.path.abspath(FEED_FILE).replace(os.sep, '/'),
              'location': [0.0, 0.0, 92.0], 'yaw': 0, 'every': 2, 'lag': 0, 'name': A_PROXY},
             {'frame': 10, 'op': 'track', 'until': 340}]
    for f in range(20, 341, 10):
        steps.append(rt.observe(f, f'feed_{f:03d}', target=f'actor:{A_PROXY}', extra={'anim_props': rt.ANIM_STATE}))
    return {'map': '/ALS/ALSExtras/Levels/L_Als_Grid', 'net_mode': 'Standalone', 'clients': 1, 'end_frame': 341, 'steps': steps}


def feed_from_result(result):
    """Samples of the locally controlled authority character, one per tracked frame, in frame order."""
    rows = sorted((t for t in result.get('track') or [] if t['role'] == 'ROLE_Authority' and t['local']), key=lambda t: t['f'])
    # Server timestamps relative to the first sample (the absolute world time carries the PIE start phase, which differs
    # by a frame between editor sessions; nothing else in the samples does).
    t0 = rows[0].get('t', 0.0) if rows else 0.0
    return {'source_frames': [rows[0]['f'], rows[-1]['f']] if rows else None,
            'samples': [{'l': t['l'], 'r': t['r'], 'v': t['v'], 'mm': t.get('mm', 0), 'crouched': t.get('crouched', False),
                         't': round(t.get('t', 0.0) - t0, 6), 'p': t.get('p', {})} for t in rows]}


def scenario_B(latency_ms):
    """Listen server + one client on L_Als_Grid (server player S spawns at (0, 0), client player C at (0, -60), both
    facing +X). The client looks 15 degrees left of +X the whole first phase, so S stays on the client's screen.
      Simulated-proxy phase: S runs forward 120 frames (100-219), stops; at 260 S's view turns 90 degrees (S turns in
      place); settle until 465.
      Owning-client phase: at 470 C's view turns 90 degrees (C turns in place); C runs forward 120 frames (580-699),
      stops; settle until 800.
    Every character in both worlds is tracked every frame from 95 to 800."""
    steps = [{'frame': 1, 'world': 0, 'op': 'respawn_players'},
             {'frame': 90, 'world': 0, 'op': 'control_rotation', 'pitch': 0, 'yaw': 0},
             {'frame': 90, 'world': 1, 'op': 'control_rotation', 'pitch': 0, 'yaw': -15},
             rt.press(100, IA + 'IA_Als_Move', frames=120, value=[0.0, 1.0], world=0),
             {'frame': 260, 'world': 0, 'op': 'control_rotation', 'pitch': 0, 'yaw': 90},
             {'frame': 470, 'world': 1, 'op': 'control_rotation', 'pitch': 0, 'yaw': 90},
             rt.press(580, IA + 'IA_Als_Move', frames=120, value=[0.0, 1.0], world=1),
             {'frame': 95, 'world': 0, 'op': 'track', 'until': 800}]
    scen = {'map': '/ALS/ALSExtras/Levels/L_Als_Grid', 'net_mode': 'ListenServer', 'clients': 2, 'end_frame': 801, 'steps': steps}
    if latency_ms:
        scen['net_emulation'] = {'min_latency_ms': latency_ms, 'max_latency_ms': latency_ms, 'loss_percent': 0, 'target': 'Any'}
    return scen


SCENARIOS = {'record_feed': scenario_record_feed, 'A': scenario_A, 'B0': lambda: scenario_B(0), 'B60': lambda: scenario_B(60)}

# ----------------------------------------------------------------------------------------------------- part B metrics

# Frame windows per pair: "active" = the authoritative character moves or turns; "settle" = after it, at rest. The
# persistent offset is the mean error over the last PERSIST_FRAMES of the settle window.
WINDOWS = {
    'simulated_proxy': {'active': (100, 380), 'settle': (380, 465)},
    'owning_client': {'active': (470, 700), 'settle': (700, 800)},
}
MAX_LAG = 30                         # frames searched either way for the latency alignment (0.5 s at 60 Hz)
MOVING_CM = 0.5                      # server-side per-frame move that counts as moving (lag estimation frames)
REST_CM, REST_DEG = 0.01, 0.01       # per-frame change below which the authoritative character is at rest
CONVERGED_CM, CONVERGED_DEG = 0.5, 0.5
SNAP_CM, SNAP_DEG = 5.0, 5.0
PERSIST_FRAMES = 40
ALWAYS_TICK_POSE = 1                 # EVisibilityBasedAnimTickOption: 0 AlwaysTickPoseAndRefreshBones, 1 AlwaysTickPose


def wrap(a):
    return (a + 180.0) % 360.0 - 180.0


def pose_ticked(row):
    """Whether the mesh's pose (and so its animation curves) was evaluated that frame: rendered, or a tick option that
    ticks the pose regardless (ALS: USkinnedMeshComponent::VisibilityBasedAnimTickOption, bRecentlyRendered)."""
    return row.get('rr') is True or (row.get('vt') is not None and row['vt'] <= ALWAYS_TICK_POSE)


def pairs(track):
    """{'simulated_proxy': (client rows, server rows), 'owning_client': (...)} as {frame: row}, matched by role (actor
    names differ between the worlds)."""
    by = {}
    for t in track:
        by.setdefault((t['w'], t['role'], bool(t['local'])), {})[t['f']] = t
    return {'simulated_proxy': (by.get((1, 'ROLE_SimulatedProxy', False), {}), by.get((0, 'ROLE_Authority', True), {})),
            'owning_client': (by.get((1, 'ROLE_AutonomousProxy', True), {}), by.get((0, 'ROLE_Authority', False), {}))}


def pos(r):
    return r['ml'][0], r['ml'][1]


def yaw(r):
    return r['mr'][1]


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def pct(values, p):
    v = sorted(values)
    return v[min(len(v) - 1, int(round(p / 100.0 * (len(v) - 1))))] if v else None


def pair_metrics(client, server, window):
    """Metrics of one client-side character against its server-side counterpart. Positions and yaw are the mesh's world
    transform (what is drawn; network smoothing moves the mesh, not the actor)."""
    a0, a1 = window['active']
    s0, s1 = window['settle']
    span = [f for f in range(a0, s1 + 1) if f in client and f in server]
    if len(span) < (s1 - a0 + 1):
        return {'valid': False, 'invalid_reason': f'frames missing: {(s1 - a0 + 1) - len(span)}'}
    unticked = [f for f in span if not pose_ticked(client[f]) or not pose_ticked(server[f])]
    out = {'valid': not unticked, 'invalid_reason': (f'pose not evaluated on {len(unticked)} frames (first {unticked[0]})' if unticked else None)}

    # Lag (signed, frames): client[f] best matches server[f - lag]; positive = the client shows the past (simulated
    # proxy), negative = the client leads (owning client, predicted). Estimated on frames where the server moves.
    active = [f for f in range(a0 + 1, a1 + 1)]
    moving = [f for f in active if dist(pos(server[f]), pos(server[f - 1])) > MOVING_CM]
    best = (float('inf'), 0)
    for k in range(-MAX_LAG, MAX_LAG + 1):
        errs = [dist(pos(client[f]), pos(server[f - k])) for f in moving if (f - k) in server]
        if len(errs) >= max(1, len(moving) // 2):
            best = min(best, (sum(errs) / len(errs), k))
    lag = best[1]
    aligned = [f for f in active if (f - lag) in server]
    out['lag_frames'] = lag
    out['err_pos_raw_p95_cm'] = pct([dist(pos(client[f]), pos(server[f])) for f in active], 95)
    out['err_pos_aligned_p95_cm'] = pct([dist(pos(client[f]), pos(server[f - lag])) for f in aligned], 95)
    out['err_yaw_raw_p95_deg'] = pct([abs(wrap(yaw(client[f]) - yaw(server[f]))) for f in active], 95)
    out['err_yaw_aligned_p95_deg'] = pct([abs(wrap(yaw(client[f]) - yaw(server[f - lag]))) for f in aligned], 95)

    # Rest: the first frame after which the server-side (authoritative) character no longer changes.
    rest = a0
    for f in range(a0 + 1, s1 + 1):
        if dist(pos(server[f]), pos(server[f - 1])) > REST_CM or abs(wrap(yaw(server[f]) - yaw(server[f - 1]))) > REST_DEG:
            rest = f
    out['rest_frame'] = rest
    if rest > s1 - PERSIST_FRAMES:
        out['valid'] = False
        out['invalid_reason'] = (out['invalid_reason'] or '') + f' authoritative character not at rest before {s1 - PERSIST_FRAMES} (rest {rest})'

    def within(f):
        return dist(pos(client[f]), pos(server[f])) <= CONVERGED_CM and abs(wrap(yaw(client[f]) - yaw(server[f]))) <= CONVERGED_DEG
    converged_from = None
    for f in range(rest, s1 + 1):
        if all(within(g) for g in range(f, s1 + 1)):
            converged_from = f
            break
    # Never converged inside the window: censored at the window end (counted as the full remaining span, flagged).
    out['converged'] = converged_from is not None
    out['convergence_frames'] = (converged_from if converged_from is not None else s1 + 1) - rest
    last = range(s1 - PERSIST_FRAMES + 1, s1 + 1)
    out['persistent_pos_cm'] = sum(dist(pos(client[f]), pos(server[f])) for f in last) / PERSIST_FRAMES
    out['persistent_yaw_deg'] = sum(abs(wrap(yaw(client[f]) - yaw(server[f]))) for f in last) / PERSIST_FRAMES

    # Visible snaps: a client-side per-frame change that exceeds the server-side change at the aligned frame by more
    # than SNAP_CM or SNAP_DEG (a jump the authoritative motion does not explain).
    snaps, snap_cm, snap_deg = 0, 0.0, 0.0
    for f in range(a0 + 1, s1 + 1):
        if (f - 1) in client and (f - lag) in server and (f - lag - 1) in server:
            dc = dist(pos(client[f]), pos(client[f - 1])) - dist(pos(server[f - lag]), pos(server[f - lag - 1]))
            dy = abs(wrap(yaw(client[f]) - yaw(client[f - 1]))) - abs(wrap(yaw(server[f - lag]) - yaw(server[f - lag - 1])))
            snap_cm, snap_deg = max(snap_cm, dc), max(snap_deg, dy)
            if dc > SNAP_CM or dy > SNAP_DEG:
                snaps += 1
    out['snaps'] = snaps
    out['snap_max_cm'] = snap_cm
    out['snap_max_deg'] = snap_deg
    return out


def run_metrics(result):
    track = result.get('track') or []
    out = {}
    for name, (client, server) in pairs(track).items():
        out[name] = pair_metrics(client, server, WINDOWS[name]) if client and server else {'valid': False, 'invalid_reason': 'pair not observed'}
    if result.get('issues'):
        for m in out.values():
            m['valid'] = False
            m['invalid_reason'] = (m.get('invalid_reason') or '') + f' run issues: {result["issues"][:3]}'
    return out


# Judged metrics; all are "larger is worse" except lag_frames (judged on the median only).
B_METRICS = ['lag_frames', 'err_pos_raw_p95_cm', 'err_pos_aligned_p95_cm', 'err_yaw_raw_p95_deg', 'err_yaw_aligned_p95_deg',
             'convergence_frames', 'persistent_pos_cm', 'persistent_yaw_deg', 'snaps', 'snap_max_cm', 'snap_max_deg']
TWO_SIDED_ONLY = {'lag_frames'}
# Margin floors (declared before any evaluation run): the smallest difference the rule tolerates even when the
# reference's development spread is smaller. 1 frame of lag / 2 frames of convergence (17-33 ms at 60 Hz); 0.5 cm and
# 0.5 degrees (the convergence tolerance, half the runtime gate's 1 cm location tolerance); 1 snap event; snap sizes
# 0.5 cm / 0.5 degrees.
FLOORS = {'lag_frames': 1.0, 'err_pos_raw_p95_cm': 0.5, 'err_pos_aligned_p95_cm': 0.5, 'err_yaw_raw_p95_deg': 0.5,
          'err_yaw_aligned_p95_deg': 0.5, 'convergence_frames': 2.0, 'persistent_pos_cm': 0.5, 'persistent_yaw_deg': 0.5,
          'snaps': 1.0, 'snap_max_cm': 0.5, 'snap_max_deg': 0.5}

# --------------------------------------------------------------------------------------------------- part A metrics


def a_proxy_rows(result):
    return {t['f']: t for t in result.get('track') or [] if t['a'] == A_PROXY}


def a_validity(result):
    rows = a_proxy_rows(result)
    unticked = sorted(f for f, t in rows.items() if 20 <= f <= 340 and not pose_ticked(t))
    problems = []
    if result.get('issues'):
        problems.append(f'run issues: {result["issues"][:3]}')
    if len(result.get('records') or []) != 33:
        problems.append(f'{len(result.get("records") or [])} observations (33 expected)')
    if unticked:
        problems.append(f'proxy pose not evaluated on {len(unticked)} frames (first {unticked[0]})')
    return problems


def a_compare(ref, tgt):
    """Part A comparison of two runs: every observation through runtime_tests.compare (the runtime gate's frozen
    tolerances: location 1 cm, pose 0.1 cm / 0.1 deg per bone, curves and blend weights 1e-3, states and tags exact)
    plus the proxy's tracked mesh transform on every frame (location 1 cm, yaw 0.1 deg)."""
    c = rt.compare(ref, tgt, {})
    diffs = [d for d in c['differences']]
    ra, ta = a_proxy_rows(ref), a_proxy_rows(tgt)
    for f in sorted(set(ra) | set(ta)):
        if f not in ra or f not in ta:
            diffs.append({'what': f'proxy tracked on frame {f} on one side only'})
            continue
        dl = math.dist(ra[f]['ml'], ta[f]['ml'])
        dy = abs(wrap(ra[f]['mr'][1] - ta[f]['mr'][1]))
        if dl > rt.LOCATION_TOLERANCE or dy > rt.POSE_TOLERANCE_DEG:
            diffs.append({'what': f'proxy mesh transform differs on frame {f}', 'location_cm': dl, 'yaw_deg': dy})
    return diffs


# ------------------------------------------------------------------------------------------------------- commands

def cmd_run(args):
    scen_name, side, port, runs, out = args[0], args[1], int(args[2]), int(args[3]), args[4]
    session = args[args.index('--session') + 1] if '--session' in args else 'session'
    os.makedirs(out, exist_ok=True)
    mapping = {} if side == 'reference' else {m['source']: m['target'] for m in json.load(open(MAPPING_FILE, encoding='utf-8'))['items']}
    scen = SCENARIOS[scen_name]()
    for i in range(1, runs + 1):
        name = f'{side}.{session}.{i}'
        res = rt.Side(name, port, mapping, out).run(scen)
        print(scen_name, name, 'issues', res.get('issues'), 'track', len(res.get('track') or []))


def cmd_session(args):
    """One evaluation session in the protocol's declared order and run counts, into <eval root>/<scenario>/. Refuses
    unless the evaluation manifest exists and still matches the protocol file (the protocol precedes the runs). The
    editors are restarted between sessions by the operator (stop_editor.py / launch_editor.py)."""
    protocol, root, label, ref_port, tgt_port = args[0], args[1], args[2], int(args[3]), int(args[4])
    manifest = json.load(open(os.path.join(root, 'MANIFEST.json'), encoding='utf-8'))
    if sha256(protocol) != manifest['protocol_sha256'] or sha256(os.path.abspath(__file__)) != manifest['script_sha256']:
        raise SystemExit('protocol or script differs from the evaluation manifest; refusing to collect runs')
    proto = json.load(open(protocol, encoding='utf-8'))
    log = os.path.join(root, f'session.{label}.log')
    for step in proto['sessions']['order_within_session']:
        scen, side = step.split()
        runs = proto['sessions']['runs_per_session'][scen]
        with open(log, 'a', encoding='utf-8') as f:
            f.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} start {scen} {side} x{runs}\n")
        cmd_run([scen, side, str(ref_port if side == 'reference' else tgt_port), str(runs), os.path.join(root, scen), '--session', label])
    with open(log, 'a', encoding='utf-8') as f:
        f.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} session {label} done\n")


def result_files(d):
    return sorted(os.path.join(d, f) for f in os.listdir(d) if f.startswith('result.') and f.endswith('.json')) if os.path.isdir(d) else []


def run_label(path):
    return os.path.basename(path)[7:-5]          # <side>.<session>.<i>


def cmd_metrics(args):
    d = args[0]
    out = {}
    for f in result_files(d):
        out[run_label(f)] = run_metrics(json.load(open(f, encoding='utf-8')))
    json.dump(out, open(os.path.join(d, 'metrics.json'), 'w', encoding='utf-8', newline='\n'), indent=1)
    for run, m in out.items():
        print(run, json.dumps(m))


def collect_b(root, scen, side, sessions=None):
    """[(label, session, metrics)] of one side's runs of one part-B scenario."""
    rows = []
    for f in result_files(os.path.join(root, scen)):
        label = run_label(f)
        s, session = label.split('.')[0], label.split('.')[1]
        if s == side and (sessions is None or session in sessions):
            rows.append((label, session, run_metrics(json.load(open(f, encoding='utf-8')))))
    return rows


def metric_value(m, key):
    v = m.get(key)
    return float(v) if v is not None else None


def cmd_calibrate(args):
    """Reference-only development data -> per (scenario, pair, metric): the pooled range (max - min over all valid
    runs) and per-session medians; then the self-check: margins = max(floor, pooled range), rules applied with one
    development session as 'reference' and the other as 'target' (both orders). Prints and writes calibration.json."""
    root = args[0]
    floors = FLOORS
    out = {'root': root, 'scenarios': {}}
    for scen in ('B0', 'B60'):
        runs = collect_b(root, scen, 'reference')
        sessions = sorted({s for _, s, _ in runs})
        per = {}
        for pair in WINDOWS:
            valid = [(lbl, s, m[pair]) for lbl, s, m in runs if m[pair].get('valid')]
            invalid = [(lbl, m[pair].get('invalid_reason')) for lbl, s, m in runs if not m[pair].get('valid')]
            entry = {'valid_runs': len(valid), 'invalid_runs': invalid, 'metrics': {}}
            for key in B_METRICS:
                vals = [metric_value(m, key) for _, _, m in valid if metric_value(m, key) is not None]
                by_session = {s: [metric_value(m, key) for _, ss, m in valid if ss == s] for s in sessions}
                entry['metrics'][key] = {
                    'values': vals,
                    'pooled_range': (max(vals) - min(vals)) if vals else None,
                    'session_medians': {s: (statistics.median(v) if v else None) for s, v in by_session.items()},
                }
            per[pair] = entry
        out['scenarios'][scen] = {'sessions': sessions, 'pairs': per}
    if floors:
        checks = []
        for scen, sdata in out['scenarios'].items():
            ss = sdata['sessions']
            for i in range(len(ss)):
                for j in range(len(ss)):
                    if i == j:
                        continue
                    for pair, pdata in sdata['pairs'].items():
                        for key, md in pdata['metrics'].items():
                            margin = max(floors[key], md['pooled_range'] or 0.0)
                            r = [v for (lbl, s, m) in collect_b(root, scen, 'reference', [ss[i]]) for v in [metric_value(m[pair], key)] if m[pair].get('valid') and v is not None]
                            t = [v for (lbl, s, m) in collect_b(root, scen, 'reference', [ss[j]]) for v in [metric_value(m[pair], key)] if m[pair].get('valid') and v is not None]
                            verdict = judge(r, t, margin, key in TWO_SIDED_ONLY)
                            checks.append({'scenario': scen, 'pair': pair, 'metric': key, 'as_reference': ss[i], 'as_target': ss[j],
                                           'margin': margin, **verdict})
        out['self_check'] = {'all_pass': all(c['pass'] for c in checks), 'failures': [c for c in checks if not c['pass']], 'checks': len(checks)}
    json.dump(out, open(os.path.join(root, 'calibration.json'), 'w', encoding='utf-8', newline='\n'), indent=1)
    for scen, sdata in out['scenarios'].items():
        for pair, pdata in sdata['pairs'].items():
            print(f'{scen} {pair}: valid {pdata["valid_runs"]} invalid {pdata["invalid_runs"]}')
            for key, md in pdata['metrics'].items():
                vals = md['values']
                print(f'   {key:24s} range {md["pooled_range"]!s:>22s}  values {[round(v, 3) for v in vals]}')
    if 'self_check' in out:
        print('self-check:', out['self_check']['all_pass'], 'failures', len(out['self_check']['failures']), 'of', out['self_check']['checks'])
        for c in out['self_check']['failures']:
            print('  ', c)


def judge(ref_vals, tgt_vals, margin, two_sided_only):
    """The frozen part-B rule for one metric: |median(T) - median(R)| <= margin, and (larger-is-worse metrics)
    max(T) <= max(R) + margin."""
    if not ref_vals or not tgt_vals:
        return {'pass': False, 'reason': 'no valid values', 'ref_median': None, 'tgt_median': None}
    mr, mt = statistics.median(ref_vals), statistics.median(tgt_vals)
    centre = abs(mt - mr) <= margin + 1e-9
    tail = True if two_sided_only else max(tgt_vals) <= max(ref_vals) + margin + 1e-9
    return {'pass': centre and tail, 'centre_ok': centre, 'tail_ok': tail, 'ref_median': mr, 'tgt_median': mt,
            'ref_max': max(ref_vals), 'tgt_max': max(tgt_vals)}


def sha256(path):
    return hashlib.sha256(open(path, 'rb').read()).hexdigest()


def bridge_identity(root):
    """First 16 hex of the sha256 over "<sha256> *./<path>" lines of every file, sorted by path (the identity
    `find . -type f | LC_ALL=C sort | xargs sha256sum | sha256sum` prints)."""
    if not os.path.isdir(root):
        return None
    files = sorted('./' + os.path.relpath(os.path.join(r, f), root).replace(os.sep, '/') for r, _, fs in os.walk(root) for f in fs)
    lines = ''.join(f'{sha256(os.path.join(root, p[2:]))} *{p}\n' for p in files)
    return hashlib.sha256(lines.encode()).hexdigest()[:16]


def cmd_draft_protocol(args):
    """Composes procedures/d12-protocol-v<N>.json from this script's declared scenarios, windows, metrics and floors and
    the reference-only development calibration (margins = max(floor, pooled development range)). Refuses unless the
    calibration's split-session self-check passed with at least two development sessions per condition."""
    dev_root, out, version = args[0], args[1], int(args[2])
    cal = json.load(open(os.path.join(dev_root, 'calibration.json'), encoding='utf-8'))
    if not cal.get('self_check', {}).get('all_pass') or any(len(v['sessions']) < 2 for v in cal['scenarios'].values()):
        raise SystemExit('calibration self-check missing, failed, or fewer than two development sessions')
    margins = {scen: {pair: {key: max(FLOORS[key], md['pooled_range'] or 0.0) for key, md in pdata['metrics'].items()}
                      for pair, pdata in sdata['pairs'].items()} for scen, sdata in cal['scenarios'].items()}
    proto = {
        'version': version,
        'deviation': 'D-12',
        'decided_by': 'user directive 2026-10-03 (part A: matched inputs; part B: client smoothing under controlled network conditions)',
        'frozen_before_evaluation': 'this file is hashed into <eval root>/MANIFEST.json before the first evaluation run; '
                                    'a change needs a new version and a new evaluation set',
        'script': {'path': 'tools/als-reconstruction/scripts/acceptance/d12_protocol.py', 'sha256': sha256(os.path.abspath(__file__))},
        'feed': {'path': 'tools/als-reconstruction/spec/d12/feed-A.json', 'sha256': sha256(FEED_FILE)},
        'environment': {'engine': 'UE 5.8.3', 'play': 'Play In Editor, fixed step 1/60 s (FApp fixed delta time)',
                        'bridge': 'ALSAgentBridge with track fields rr / vt and op proxy_feed',
                        'map': '/ALS/ALSExtras/Levels/L_Als_Grid'},
        'sessions': {'definition': 'one editor process lifetime of each project; both editors are stopped (stop_editor.py) '
                                   'and relaunched (launch_editor.py) between sessions',
                     'count': 3, 'runs_per_session': {'A': 3, 'B0': 3, 'B60': 3},
                     'order_within_session': ['A reference', 'A target', 'B0 reference', 'B0 target', 'B60 reference', 'B60 target'],
                     'concurrency': 'one play session at a time on the machine; no other editor work during a session'},
        'part_A': {
            'scenario': 'scenario_A: ' + ' '.join(scenario_A.__doc__.split()),
            'observations': 'proxy observed every 10 frames from 20 to 340 (33 observations: pose of all bones, curves, ALS '
                            'state, animation instance state, blend spaces); every character tracked every frame',
            'validity': 'no run issues; 33 observations; proxy pose evaluated (rendered, or a tick option that ticks the pose) '
                        'on every frame 20..340',
            'comparison': 'runtime_tests.compare with the runtime gate tolerances fixed before this protocol (location 1 cm, '
                          'pose 0.1 cm / 0.1 deg per bone, curves and blend weights 1e-3, discrete states exact) plus the '
                          'tracked proxy mesh transform on every frame (1 cm, 0.1 deg)',
            'min_valid_runs_per_side': 6,
            'pass': 'every valid target run has 0 differences against every valid reference run, and the target runs have '
                    '0 differences among themselves',
            'inconclusive': 'fewer valid runs than required, or reference runs differing among themselves (matched-input '
                            'determinism not achieved)',
        },
        'part_B': {
            'conditions': {'B0': 'no network emulation (PIE loopback)',
                           'B60': 'editor network emulation (LevelEditorPlaySettings.NetworkEmulationSettings): 60 ms fixed '
                                  'latency on outgoing packets of server and client (EmulationTarget Any), 0 % loss'},
            'scenario': 'scenario_B: ' + ' '.join(scenario_B.__doc__.split()),
            'pairs': {'simulated_proxy': "client world: the server player's character (ROLE_SimulatedProxy) vs the server "
                                         "world's own character (ROLE_Authority, locally controlled)",
                      'owning_client': "client world: the client player's character (ROLE_AutonomousProxy) vs its server copy "
                                       "(ROLE_Authority, not locally controlled)"},
            'transform': 'mesh component world location (XY) and yaw: what is drawn',
            'windows': WINDOWS,
            'alignment': f'signed lag k in [-{MAX_LAG}, {MAX_LAG}] frames minimising the mean XY distance client[f] vs '
                         f'server[f-k] over active-window frames where the server moves more than {MOVING_CM} cm per frame',
            'metrics': {
                'lag_frames': 'the alignment lag (positive: the client shows the past)',
                'err_pos_raw_p95_cm, err_pos_aligned_p95_cm': '95th percentile XY distance over the active window, same frame / aligned frame',
                'err_yaw_raw_p95_deg, err_yaw_aligned_p95_deg': '95th percentile absolute yaw difference over the active window, same frame / aligned frame',
                'convergence_frames': f'frames from the authoritative (server-side) character coming to rest (per-frame change '
                                      f'<= {REST_CM} cm and {REST_DEG} deg from then on) until the client stays within '
                                      f'{CONVERGED_CM} cm and {CONVERGED_DEG} deg of it to the end of the settle window; '
                                      f'never: censored at the window end',
                'persistent_pos_cm, persistent_yaw_deg': f'mean same-frame error over the last {PERSIST_FRAMES} frames of the settle window',
                'snaps, snap_max_cm, snap_max_deg': f'frames where the client-side per-frame change exceeds the aligned '
                                                    f'server-side change by more than {SNAP_CM} cm or {SNAP_DEG} deg (a '
                                                    f'visible jump the authoritative motion does not explain); the largest such excess',
            },
            'validity': 'per run and pair: every frame of the windows tracked on both sides; the pose evaluated on both '
                        'sides on every such frame (an unrendered ALS proxy keeps stale curves, and its RotationYawSpeed '
                        'curve keeps turning it: development finding); the authoritative character at rest before the '
                        'persistent frames; no run issues. Invalid runs are reported and excluded',
            'min_valid_runs_per_side': 6,
            'rule': 'per condition, pair and metric with margin M: |median(target) - median(reference)| <= M; for every '
                    'metric except lag_frames also max(target) <= max(reference) + M',
            'margins': margins,
            'margin_justification': 'M = max(floor, range of the metric over all reference-only development runs: 2 '
                                    'sessions x 3 runs per condition). Floors (declared in d12_protocol.FLOORS before any '
                                    'target run of part B): ' + json.dumps(FLOORS),
            'pass': 'every (condition, pair) PASS; a (condition, pair) with fewer valid runs than required on either side '
                    'is INCONCLUSIVE; FAIL outranks INCONCLUSIVE outranks PASS',
        },
        'verdict': 'D-12 protocol PASS only when part A and part B both PASS; FAIL if either fails; otherwise INCONCLUSIVE '
                   '(reported as a limitation, never as equivalence)',
        'development_evidence': {'root': dev_root.replace(os.sep, '/'),
                                 'calibration_sha256': sha256(os.path.join(dev_root, 'calibration.json'))},
    }
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(proto, f, indent=1)
    print('protocol written', out, sha256(out))


def cmd_manifest(args):
    protocol, root = args[0], args[1]
    os.makedirs(root, exist_ok=True)
    path = os.path.join(root, 'MANIFEST.json')
    if os.path.exists(path):
        raise SystemExit(f'{path} exists: an evaluation set is collected once; a changed protocol gets a new version and a new root')
    if any(result_files(os.path.join(root, s)) for s in SCENARIOS):
        raise SystemExit('results already present under the evaluation root: the manifest must precede the evaluation runs')
    import subprocess
    git = lambda *a: subprocess.run(['git', *a], cwd=HERE, capture_output=True, text=True).stdout.strip()  # noqa: E731
    json.dump({'protocol': os.path.abspath(protocol).replace(os.sep, '/'), 'protocol_sha256': sha256(protocol),
               'protocol_version': json.load(open(protocol, encoding='utf-8'))['version'],
               'script_sha256': sha256(os.path.abspath(__file__)),
               'bridge': {'source': bridge_identity(os.path.join(HERE, '..', '..', 'ALSAgentBridge', 'Source')),
                          'reference': bridge_identity('D:/ALSRecon/ALSRReference/Plugins/ALSAgentBridge/Source'),
                          'target': bridge_identity('D:/ALSRecon/ALSRTarget/Plugins/ALSAgentBridge/Source')},
               'git': {'head': git('rev-parse', 'HEAD'), 'status': git('status', '--short', '--', '.')},
               'written_at': time.strftime('%Y-%m-%dT%H:%M:%S'), 'note': 'written before any evaluation run of this set'},
              open(path, 'w', encoding='utf-8', newline='\n'), indent=1)
    print('manifest written', path)


def cmd_evaluate(args):
    protocol_path, root = args[0], args[1]
    manifest = json.load(open(os.path.join(root, 'MANIFEST.json'), encoding='utf-8'))
    if sha256(protocol_path) != manifest['protocol_sha256']:
        raise SystemExit('protocol file differs from the one recorded before the evaluation runs; refusing to evaluate')
    proto = json.load(open(protocol_path, encoding='utf-8'))
    result = {'protocol_version': proto['version'], 'protocol_sha256': manifest['protocol_sha256'], 'parts': {}}

    # Part A.
    a = proto['part_A']
    runs = {side: [(run_label(f), json.load(open(f, encoding='utf-8'))) for f in result_files(os.path.join(root, 'A')) if run_label(f).startswith(side + '.')]
            for side in ('reference', 'target')}
    a_out = {'runs': {s: [lbl for lbl, _ in r] for s, r in runs.items()}, 'invalid': {}, 'within_side': {}, 'across': []}
    for side, rs in runs.items():
        for lbl, r in rs:
            p = a_validity(r)
            if p:
                a_out['invalid'][lbl] = p
        valid = [(lbl, r) for lbl, r in rs if lbl not in a_out['invalid']]
        a_out['within_side'][side] = [{'a': valid[0][0], 'b': lbl, 'differences': len(a_compare(valid[0][1], r))} for lbl, r in valid[1:]] if valid else []
    valid_ref = [(lbl, r) for lbl, r in runs['reference'] if lbl not in a_out['invalid']]
    valid_tgt = [(lbl, r) for lbl, r in runs['target'] if lbl not in a_out['invalid']]
    for lr, r in valid_ref:
        for lt, t in valid_tgt:
            d = a_compare(r, t)
            a_out['across'].append({'reference': lr, 'target': lt, 'differences': len(d), 'first': d[:5]})
    enough = len(valid_ref) >= a['min_valid_runs_per_side'] and len(valid_tgt) >= a['min_valid_runs_per_side']
    ref_det = all(x['differences'] == 0 for x in a_out['within_side']['reference'])
    tgt_det = all(x['differences'] == 0 for x in a_out['within_side']['target'])
    across_ok = bool(a_out['across']) and all(x['differences'] == 0 for x in a_out['across'])
    if not enough or not ref_det:
        a_out['verdict'] = 'INCONCLUSIVE'
        a_out['reason'] = 'too few valid runs' if not enough else 'reference runs differ from each other: matched-input determinism not achieved'
    else:
        a_out['verdict'] = 'PASS' if (across_ok and tgt_det) else 'FAIL'
    result['parts']['A'] = a_out

    # Part B.
    b = proto['part_B']
    b_out = {'conditions': {}}
    verdicts = []
    for scen in b['conditions']:
        cond = {'pairs': {}}
        for pair in WINDOWS:
            rv = collect_b(root, scen, 'reference')
            tv = collect_b(root, scen, 'target')
            vr = [m[pair] for _, _, m in rv if m[pair].get('valid')]
            vt = [m[pair] for _, _, m in tv if m[pair].get('valid')]
            p = {'valid_runs': {'reference': len(vr), 'target': len(vt)},
                 'invalid': {lbl: m[pair].get('invalid_reason') for lbl, _, m in rv + tv if not m[pair].get('valid')},
                 'metrics': {}}
            if len(vr) < b['min_valid_runs_per_side'] or len(vt) < b['min_valid_runs_per_side']:
                p['verdict'] = 'INCONCLUSIVE'
            else:
                ok = True
                for key in B_METRICS:
                    margin = b['margins'][scen][pair][key]
                    j = judge([metric_value(m, key) for m in vr if metric_value(m, key) is not None],
                              [metric_value(m, key) for m in vt if metric_value(m, key) is not None], margin, key in TWO_SIDED_ONLY)
                    j['margin'] = margin
                    p['metrics'][key] = j
                    ok = ok and j['pass']
                p['verdict'] = 'PASS' if ok else 'FAIL'
            verdicts.append(p['verdict'])
            cond['pairs'][pair] = p
        b_out['conditions'][scen] = cond
    b_out['verdict'] = 'FAIL' if 'FAIL' in verdicts else 'INCONCLUSIVE' if 'INCONCLUSIVE' in verdicts else 'PASS'
    result['parts']['B'] = b_out
    parts = [result['parts']['A']['verdict'], b_out['verdict']]
    result['verdict'] = 'FAIL' if 'FAIL' in parts else 'INCONCLUSIVE' if 'INCONCLUSIVE' in parts else 'PASS'
    json.dump(result, open(os.path.join(root, 'evaluation.json'), 'w', encoding='utf-8', newline='\n'), indent=1)
    print('part A', a_out['verdict'], a_out.get('reason', ''), '| across', [(x['reference'], x['target'], x['differences']) for x in a_out['across']][:9])
    for scen, cond in b_out['conditions'].items():
        for pair, p in cond['pairs'].items():
            bad = {k: v for k, v in p['metrics'].items() if not v['pass']}
            print(f'part B {scen} {pair}: {p["verdict"]} valid {p["valid_runs"]} failing {list(bad)}')
    print('D-12 protocol verdict:', result['verdict'])


if __name__ == '__main__':
    command, rest = sys.argv[1], sys.argv[2:]
    {'run': cmd_run, 'metrics': cmd_metrics, 'calibrate': cmd_calibrate, 'draft-protocol': cmd_draft_protocol,
     'manifest': cmd_manifest, 'session': cmd_session, 'evaluate': cmd_evaluate}[command](rest)
