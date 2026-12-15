"""Animation asset report: sequences, montages, blend spaces -> reports/anim_assets.json + summary print."""
import glob
import json
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from alsr_paths import DUMP, REPORTS, SOURCE  # noqa: E402
from collections import Counter, defaultdict

HERE = os.path.dirname(__file__)


def short(r):
    if isinstance(r, dict):
        if r.get('ref'):
            return r['ref'].split('.')[-1]
        if r.get('soft'):
            return r['soft']
    return None


out = {}
for f in sorted(glob.glob(os.path.join(DUMP, '*.json'))):
    if f.endswith('_index.json'):
        continue
    s = json.load(open(f, encoding='utf-8'))
    mc = s.get('main_classes', [])
    kind = next((c for c in ('AnimSequence', 'AnimMontage', 'BlendSpace', 'BlendSpace1D', 'AimOffsetBlendSpace') if c in mc), None)
    if not kind:
        continue
    ex = s['exports']
    main = [e for e in ex if e['outer'] is None and e['class'] == kind][0]
    p = main['props']
    objs = {e['outer'] + '.' + e['name'] if e['outer'] else e['name']: e for e in ex}
    r = {'package': s['package'], 'file': s['file'], 'kind': kind, 'ue5': s['ue5']}
    for k in ('NumFrames', 'bEnableRootMotion', 'RootMotionRootLock', 'bForceRootLock', 'AdditiveAnimType', 'RefPoseType',
              'RateScale', 'bLoop', 'BlendOutTriggerTime', 'bEnableAutoBlendOut', 'SyncGroup', 'SyncSlotIndex',
              'bEnableRootMotionTranslation', 'bEnableRootMotionRotation', 'Interpolation', 'bUseNormalizedRootMotionScale'):
        if k in p:
            r[k] = p[k]
    if 'RefPoseSeq' in p:
        r['RefPoseSeq'] = short(p['RefPoseSeq'])
    r['compression'] = short(p.get('BoneCompressionSettings'))
    r['sync_markers'] = [(m.get('MarkerName'), m.get('Time')) for m in p.get('AuthoredSyncMarkers', [])]
    nots = []
    for n in p.get('Notifies', []) or []:
        ref = (n.get('Notify') or {}).get('ref') or (n.get('NotifyStateClass') or {}).get('ref')
        cls, props = None, None
        if ref:
            key = ref
            for path, e in objs.items():
                if ref.endswith('.' + e['name']) and e['name'] == ref.split('.')[-1]:
                    cls, props = e['class'], e.get('props')
                    break
        nots.append({'name': n.get('NotifyName'), 'class': cls, 'props': props,
                     'time': (n.get('LinkValue') if n.get('LinkValue') is not None else None), 'duration': n.get('Duration'),
                     'montage_tick': (n.get('MontageTickType') or '').split('::')[-1]})
    r['notifies'] = nots
    dm = [e for e in ex if e['class'] == 'AnimDataModel']
    curves = []
    if dm:
        for c in ((dm[0]['props'].get('CurveData') or {}).get('FloatCurves') or []):
            keys = (c.get('FloatCurve') or {}).get('Keys') or []
            curves.append((c.get('CurveName'), len(keys)))
    r['curves'] = curves
    mods = [e['class'] for e in ex if e['outer'] and 'AnimationModifiersAssetUserData' in e['outer']]
    r['modifiers'] = sorted(set(mods))
    if kind == 'AnimMontage':
        r['slots'] = [(t.get('SlotName'), [short(seg.get('AnimReference')) for seg in (t.get('AnimTrack') or {}).get('AnimSegments', [])])
                      for t in p.get('SlotAnimTracks', [])]
        r['sections'] = [(c.get('SectionName'), c.get('NextSectionName'), c.get('LinkValue')) for c in p.get('CompositeSections', [])]
        r['blend_in_raw'] = p.get('BlendIn')
        r['blend_out_raw'] = p.get('BlendOut')
    if kind.startswith('BlendSpace') or kind == 'AimOffsetBlendSpace':
        r['axes'] = [(b.get('DisplayName'), b.get('Min'), b.get('Max'), b.get('GridNum')) for b in p.get('BlendParameters', []) if isinstance(b, dict)]
        r['samples'] = [(short(sd.get('Animation')), sd.get('SampleValue')) for sd in p.get('SampleData', [])]
        r['bs_other'] = {k: v for k, v in p.items() if k in ('bInterpolateUsingGrid', 'AxisToScaleAnimation', 'PreferredTriangulationDirection', 'bLoop', 'NotifyTriggerMode')}
    out[s['package']] = r

json.dump(out, open(os.path.join(REPORTS, 'anim_assets.json'), 'w', encoding='utf-8'), indent=1, default=str)
kinds = Counter(r['kind'] for r in out.values())
print('kinds', kinds)
cn = Counter(c for r in out.values() for c, _ in r['curves'])
print('curve usage', cn.most_common())
sm = Counter(m for r in out.values() for m, _ in r['sync_markers'])
print('sync markers', sm, 'assets with markers', sum(1 for r in out.values() if r['sync_markers']))
nc = Counter((n['class'], n['name']) for r in out.values() for n in r['notifies'])
print('notifies', nc.most_common())
print('modifiers', Counter(m for r in out.values() for m in r['modifiers']))
print('root motion', [(k.split('/')[-1], r.get('bEnableRootMotion'), r.get('RootMotionRootLock')) for k, r in out.items() if r.get('bEnableRootMotion')])
print('additive', Counter(r.get('AdditiveAnimType', 'AAT_None(default)') for r in out.values() if r['kind'] == 'AnimSequence'))
print('compression', Counter(r['compression'] for r in out.values()))
for k, r in out.items():
    if r['kind'] == 'AnimMontage':
        print('MONTAGE', k.split('/')[-1], 'slots', r['slots'], 'sections', r['sections'], 'rm', r.get('bEnableRootMotionTranslation'), r.get('bEnableRootMotionRotation'),
              'autoblendout', r.get('bEnableAutoBlendOut'), 'bot', r.get('BlendOutTriggerTime'), 'sync', r.get('SyncGroup'))
        for n in r['notifies']:
            print('    notify', n['class'], n['name'], n['time'], n['duration'], json.dumps(n['props'])[:200])
for k, r in out.items():
    if r['kind'].startswith('BlendSpace'):
        print('BS', k.split('/')[-1], r['axes'], r['samples'], r['bs_other'])
