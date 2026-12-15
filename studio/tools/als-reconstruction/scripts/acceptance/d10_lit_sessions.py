"""Deviation D-10 repair evidence: lit captures of the Playground landscape across editor sessions (observations only).

After the repair, direct-light captures (bridge CaptureView with bDirectLightOnly) of the Playground are bit-identical
between the projects. Captures with the full lighting (sky light, atmosphere, fog, clouds) are repeatable within an
editor session but were not equal between the projects (2026-10-03, `D:/ALSRecon/evidence/deviations/D-10/repair/
final_lit_lod*`). The sky light's captured cubemap is not saved with the level (USkyLightComponent::Serialize): the
editor captures it from the scene when the level loads, and the Playground's sky is animated. This script separates
that editor-session state from the level data by capturing both projects in several editor sessions.

  py -3 d10_lit_sessions.py capture <root> <session label> [<reference port> <target port>]
      Run right after both editors start (stop_editor.py / launch_editor.py; `--map=<level>` starts both the same
      way: the target project opens the Playground at startup, the reference host project does not). In each project, one discarded capture
      (it loads the level), then per view: 3 lit captures with the sky light as captured when the level loaded
      ('loaded'), 3 direct-light captures ('direct', control), then the sky light recaptured in both projects one
      after the other and 2 lit captures each ('recaptured_t0'), and the same again 60 s later ('recaptured_t60').
      Files: <root>/<label>/<side>.<mode>.<view>.<rep>.rgba32f, log <root>/<label>/capture.json.
  py -3 d10_lit_sessions.py compare <root>
      Per mode and view: repeatability within each (side, session); for every pair of (side, session) the mean
      luminance of each and the max / mean absolute luminance difference; the pairs grouped as same project across
      sessions, and reference vs target in the same session and across sessions. Writes <root>/lit_sessions.json.
"""
import glob
import itertools
import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'pipeline'))
sys.path.insert(0, HERE)

from d10_render_effect import load, luminance  # noqa: E402

LEVELS = {'reference': '/ALS/ALSExtras/Levels/L_Als_Playground.L_Als_Playground',
          'target': '/Game/ALSR/ALSExtras/Levels/L_Als_Playground.L_Als_Playground'}
DOWN = {'Pitch': -90.0, 'Yaw': 0.0, 'Roll': 0.0}
VIEWS = {  # top-down, ground only (no sky in the frame); the same views as d10_render_effect.TOP_VIEWS
    'full_top': ({'X': 16.0, 'Y': 2016.0, 'Z': 1900.0}, 60.0),
    'interior_41_43_68': ({'X': -328.0, 'Y': 2088.0, 'Z': 230.0}, 30.0),
}
RECAPTURE_GAP_S = 60


def capture(m, side, out, mode, view, rep, direct=False, recapture=False):
    from pipeline import AS
    loc, fov = VIEWS[view]
    r = m.bridge(AS, 'CaptureView', {'levelPath': LEVELS[side], 'location': loc, 'rotation': DOWN, 'fOVDegrees': fov,
                                      'width': 512, 'height': 512, 'warmupCaptures': 3, 'bDirectLightOnly': direct,
                                      'forcedLOD': -1, 'showFlags': '', 'bRecaptureSky': recapture,
                                      'outputBase': f'{out}/{side}.{mode}.{view}.{rep}'})
    return {'side': side, 'mode': mode, 'view': view, 'rep': rep, 'at': time.strftime('%Y-%m-%dT%H:%M:%S'),
            'status': r.get('Status'), 'issues': r.get('Issues'),
            'sky_recaptured': (r.get('Data') or {}).get('sky_recaptured'),
            'textures_not_fully_resident': (r.get('Data') or {}).get('textures_not_fully_resident')}


def cmd_capture(args):
    from mcp_client import Mcp
    root, label = args[0], args[1]
    ports = {'reference': int(args[2]) if len(args) > 2 else 8011, 'target': int(args[3]) if len(args) > 3 else 8012}
    out = os.path.join(root, label).replace(os.sep, '/')
    if os.path.isdir(out) and os.listdir(out):
        raise SystemExit(f'{out} already holds captures (evidence is never overwritten)')
    os.makedirs(out, exist_ok=True)
    mcp = {}
    for side, port in ports.items():
        mcp[side] = Mcp(port=port)
        mcp[side].initialize()
    log = []
    for side in ('reference', 'target'):
        log.append(capture(mcp[side], side, out, 'discarded', 'full_top', 0))
        for view in VIEWS:
            for rep in (1, 2, 3):
                log.append(capture(mcp[side], side, out, 'loaded', view, rep))
            for rep in (1, 2, 3):
                log.append(capture(mcp[side], side, out, 'direct', view, rep, direct=True))
    for mode in ('recaptured_t0', 'recaptured_t60'):
        if mode == 'recaptured_t60':
            time.sleep(RECAPTURE_GAP_S)
        for side in ('reference', 'target'):
            for view in VIEWS:
                # The first capture of each view recaptures the sky light, the second does not (same cubemap).
                log.append(capture(mcp[side], side, out, mode, view, 1, recapture=(view == 'full_top')))
                log.append(capture(mcp[side], side, out, mode, view, 2))
    json.dump(log, open(os.path.join(out, 'capture.json'), 'w', encoding='utf-8', newline='\n'), indent=1)
    bad = [e for e in log if e['status'] != 'PASS']
    print('captures', len(log), 'not PASS', len(bad), bad[:3])


def cmd_compare(args):
    root = args[0]
    files = glob.glob(os.path.join(root, '*', '*.rgba32f'))
    keys = {}
    for f in files:
        session = os.path.basename(os.path.dirname(f))
        side, mode, view, rep = os.path.basename(f)[:-len('.rgba32f')].split('.')
        if mode != 'discarded':
            keys.setdefault((mode, view), {}).setdefault((side, session), []).append(f)
    out = {}
    for (mode, view), groups in sorted(keys.items()):
        lum = {g: [luminance(load(f)) for f in sorted(fs)] for g, fs in groups.items()}
        entry = {'repeatability_max_abs': {f'{s}/{ss}': max((float(np.abs(v[0] - x).max()) for x in v[1:]), default=None)
                                           for (s, ss), v in lum.items()},
                 'luminance_mean': {f'{s}/{ss}': float(v[0].mean()) for (s, ss), v in lum.items()},
                 'pairs': {'same_project_across_sessions': [], 'reference_vs_target_same_session': [],
                           'reference_vs_target_across_sessions': []}}
        for a, b in itertools.combinations(sorted(lum), 2):
            d = np.abs(lum[a][0] - lum[b][0])
            row = {'a': f'{a[0]}/{a[1]}', 'b': f'{b[0]}/{b[1]}', 'diff_abs_max': float(d.max()),
                   'diff_abs_mean': float(d.mean())}
            group = 'same_project_across_sessions' if a[0] == b[0] else (
                'reference_vs_target_same_session' if a[1] == b[1] else 'reference_vs_target_across_sessions')
            entry['pairs'][group].append(row)
        out[f'{mode}/{view}'] = entry
    with open(os.path.join(root, 'lit_sessions.json'), 'w', encoding='utf-8', newline='\n') as f:
        json.dump(out, f, indent=1)
    for k, e in out.items():
        print(k)
        print('  mean luminance', {g: round(v, 6) for g, v in e['luminance_mean'].items()})
        print('  repeatability', e['repeatability_max_abs'])
        for group, rows in e['pairs'].items():
            if rows:
                print(f"  {group}: mean |diff| {min(r['diff_abs_mean'] for r in rows):.3g}..{max(r['diff_abs_mean'] for r in rows):.3g}"
                      f", max |diff| {min(r['diff_abs_max'] for r in rows):.3g}..{max(r['diff_abs_max'] for r in rows):.3g}")


if __name__ == '__main__':
    {'capture': cmd_capture, 'compare': cmd_compare}[sys.argv[1]](sys.argv[2:])
