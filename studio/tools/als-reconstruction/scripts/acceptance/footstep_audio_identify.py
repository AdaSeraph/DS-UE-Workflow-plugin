"""Identify each offline-rendered footstep one-shot (deviation D-11 audio behaviour evidence; observations only).

Usage: py -3 footstep_audio_identify.py <evidence dir with reference/ and target/> [<recipe MS_Als_Footstep.json>]

Each side's directory holds waves/ (ExportSoundWavePCM: 16-bit PCM of the input footstep waves + waves.json) and
renders/ (RenderMetaSound: interleaved stereo float32 one-shots + renders_FootstepType_<t>.json). For every render the
script finds the input wave, playback-rate pitch shift and gain that reproduce it: playback rate from the sounding length
(the wave player resamples, so length scales with 1/rate), then a least-squares gain against the wave resampled at that
rate; the candidate with the smallest normalized residual wins. The expected wave array, pitch range and volume range per
FootstepType are read from the recipe's graph (FootstepType -> Clamp -> Trigger Select output n -> patch node n, whose
Waves input comes from a variable accessor, MinPitchShift / MaxPitchShift / MinVolume / MaxVolume literals or the patch's
defaults). Writes identification.json next to the sides and prints a per-side, per-type summary. It reports what it
measures; the acceptance reading is in deviations.md.
"""
import json
import math
import os
import re
import sys

import numpy as np

PATCH_DEFAULTS = {'MinPitchShift': 0.0, 'MaxPitchShift': 0.0, 'MinVolume': 1.0, 'MaxVolume': 1.0}


def expected_by_type(recipe):
    ms = recipe['metasound']
    nodes = {n['id']: n for n in ms['nodes']}
    edges = ms['edges']
    accessor_var = {}
    for v in ms['variables']:
        for a in v['accessors']:
            accessor_var[a] = v
    select = next(n['id'] for n in ms['nodes'] if 'Trigger Select' in n.get('class', ''))
    out = {}
    for e in edges:
        if e['from'] == select and e['out'].startswith('Out '):
            index = int(e['out'].split()[1])
            patch = nodes[e['to']]
            lits = {l['vertex'].split(':')[0]: float(re.search(r'AsFloat=\(([-\d.]+)\)', l['literal']).group(1))
                    for l in patch.get('literals') or [] if 'AsFloat' in l['literal']}
            waves_from = next(x['from'] for x in edges if x['to'] == patch['id'] and x['in'] == 'Waves')
            var = accessor_var[waves_from]
            waves = re.findall(r"SoundWave'[^']*\.([^'.]+)'", var['literal'])
            params = dict(PATCH_DEFAULTS)
            params.update(lits)
            out[index] = {'variable': var['name'], 'waves': waves, **params}
    return out


def load_waves(directory):
    index = json.load(open(os.path.join(directory, 'waves.json'), encoding='utf-8'))['waves']
    waves = {}
    for w in index:
        pcm = np.fromfile(w['file'], dtype='<i2').astype(np.float64) / 32768.0
        pcm = pcm.reshape(-1, w['channels']).mean(axis=1)
        waves[w['asset']] = (pcm, w['sample_rate'])
    return waves


def resample(signal, rate_ratio, length):
    """signal sampled at 1 unit; returns `length` samples read at positions k*rate_ratio (linear interpolation)."""
    pos = np.arange(length) * rate_ratio
    return np.interp(pos, np.arange(len(signal)), signal, right=0.0)


def sounding(y, threshold=1e-4):
    nz = np.nonzero(np.abs(y) > threshold)[0]
    return (nz[0], nz[-1] + 1) if len(nz) else (0, 0)


def fit(y, w, sr_w, sr_out, pitches, lag=0):
    """Best (residual, gain, pitch) of y against w played at each pitch, w starting `lag` samples into y."""
    best = None
    norm_y = float(np.linalg.norm(y))
    positions = np.arange(len(y), dtype=np.float64) - lag
    for pitch in pitches:
        step = 2.0 ** (pitch / 12.0) * sr_w / sr_out
        ref = np.interp(positions * step, np.arange(len(w)), w, left=0.0, right=0.0)
        denom = float(ref @ ref)
        if denom <= 0:
            continue
        gain = float(y @ ref) / denom
        resid = float(np.linalg.norm(y - gain * ref)) / norm_y
        if best is None or resid < best[0]:
            best = (resid, gain, float(pitch))
    return best


def identify(y, sr_out, waves):
    """Best (wave, pitch, gain) for one rendered one-shot: onset-aligned (first sample above 1e-4), pitch searched on a
    0.01-semitone grid over [-4.5, +0.5] for every candidate wave (the wave player resamples by 2^(pitch/12)),
    least-squares gain, residual normalized by the rendered signal. When the best residual stays above 0.2 (a wave whose
    quiet lead-in moves the onset), the start offset is searched over +-1000 samples by cross-correlation first."""
    start, end = sounding(y)
    y = y[start:end]
    if len(y) < 64:
        return None
    grid = np.arange(-4.5, 0.5001, 0.01)
    best = None
    for name, (w, sr_w) in waves.items():
        ws, we = sounding(w)
        r = fit(y, w[ws:we], sr_w, sr_out, grid)
        if r and (best is None or r[0] < best[0]):
            best = (r[0], name, r[1], r[2], 0)
    if best[0] > 0.2:
        for name, (w, sr_w) in waves.items():
            ws, we = sounding(w)
            w = w[ws:we]
            for pitch in np.arange(-4.5, 0.5001, 0.1):
                step = 2.0 ** (pitch / 12.0) * sr_w / sr_out
                ref = np.interp(np.arange(len(y) + 1000, dtype=np.float64) * step, np.arange(len(w)), w, right=0.0)
                n = 1 << int(np.ceil(np.log2(len(ref) + len(y))))
                corr = np.fft.irfft(np.fft.rfft(y, n) * np.conj(np.fft.rfft(ref, n)), n)
                lags = np.concatenate([corr[:1001], corr[-1000:]])
                lag_values = np.concatenate([np.arange(0, 1001), np.arange(-1000, 0)])
                lag = int(lag_values[int(np.argmax(np.abs(lags)))])
                r = fit(y, w, sr_w, sr_out, np.arange(pitch - 0.1, pitch + 0.1001, 0.01), lag)
                if r and r[0] < best[0]:
                    best = (r[0], name, r[1], r[2], lag)
    resid, name, gain, pitch, lag = best
    return {'wave': name, 'pitch_semitones': round(pitch, 2), 'gain': gain, 'residual': resid, 'lag': lag}


def main():
    root = sys.argv[1].rstrip('/\\')
    recipe_path = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(__file__), '..', '..', 'spec', 'recipes', 'ALS', 'Audio', 'Footsteps', 'MS_Als_Footstep.json')
    expected = expected_by_type(json.load(open(recipe_path, encoding='utf-8')))
    result = {'expected_by_type': expected, 'sides': {}}
    for side in ('reference', 'target'):
        waves = load_waves(os.path.join(root, side, 'waves'))
        per_type = {}
        for t in sorted(expected):
            meta_file = os.path.join(root, side, 'renders', f'renders_FootstepType_{t}.json')
            if not os.path.exists(meta_file):
                continue
            meta = json.load(open(meta_file, encoding='utf-8'))
            sr, ch = meta['sample_rate'], meta['channels']
            rows = []
            for r in meta['renders']:
                data = np.fromfile(r['file'], dtype='<f4').astype(np.float64).reshape(-1, ch)
                left, right = data[:, 0], data[:, 1]
                ident = identify(left, sr, waves)
                row = {'file': os.path.basename(r['file']), 'finished': r['finished'], 'frames': r['frames'],
                       'channels_equal': bool(np.allclose(left, right, atol=1e-6)), 'identified': ident}
                exp = expected[t]
                if ident:
                    row['wave_in_expected_array'] = ident['wave'] in exp['waves']
                    row['pitch_in_range'] = exp['MinPitchShift'] - 0.05 <= ident['pitch_semitones'] <= exp['MaxPitchShift'] + 0.05
                rows.append(row)
            per_type[t] = rows
        # The graph's constant output scale (wave player / mixer / pan law) is calibrated on the renders of a type whose
        # patch volume is fixed (MinVolume == MaxVolume): scale = median(gain / volume). Volumes are then gain / scale.
        fixed = [r['identified']['gain'] / expected[t]['MinVolume'] for t, rows in per_type.items()
                 if expected[t]['MinVolume'] == expected[t]['MaxVolume'] for r in rows if r['identified']]
        scale = float(np.median(fixed)) if fixed else 1.0
        for t, rows in per_type.items():
            exp = expected[t]
            for r in rows:
                if r['identified']:
                    r['identified']['volume'] = r['identified']['gain'] / scale
                    r['gain_in_range'] = exp['MinVolume'] - 0.01 <= r['identified']['volume'] <= exp['MaxVolume'] + 0.01
        result.setdefault('output_scale', {})[side] = scale
        result['sides'][side] = per_type
    with open(os.path.join(root, 'identification.json'), 'w', encoding='utf-8', newline='\n') as f:
        json.dump(result, f, indent=1)
    print('graph output scale (calibrated on the fixed-volume type):', result.get('output_scale'))
    for t, exp in sorted(expected.items()):
        print(f"FootstepType {t}: variable {exp['variable']} waves {exp['waves']} pitch [{exp['MinPitchShift']}, {exp['MaxPitchShift']}] volume [{exp['MinVolume']}, {exp['MaxVolume']}]")
        for side in ('reference', 'target'):
            rows = result['sides'][side].get(t, [])
            ids = [r for r in rows if r['identified']]
            waves_seen = sorted({r['identified']['wave'] for r in ids})
            res = [r['identified']['residual'] for r in ids]
            pitch = [r['identified']['pitch_semitones'] for r in ids]
            gain = [r['identified']['volume'] for r in ids]
            print(f"  {side:9s} renders {len(rows)} silent {len(rows) - len(ids)} identified {len(ids)} | in array {sum(r['wave_in_expected_array'] for r in ids)} "
                  f"pitch in range {sum(r['pitch_in_range'] for r in ids)} volume in range {sum(r['gain_in_range'] for r in ids)} | "
                  f"waves {waves_seen} | residual max {max(res) if res else None:.4g} | pitch [{min(pitch):.2f}, {max(pitch):.2f}] "
                  f"volume [{min(gain):.3f}, {max(gain):.3f}] | finished {sum(r['finished'] for r in rows)}")


if __name__ == '__main__':
    main()
