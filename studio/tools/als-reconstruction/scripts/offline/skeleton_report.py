"""Skeleton report: reference skeleton (bones/parents), virtual bones, slot groups, curves, blend profiles, sockets, retarget modes."""
import json
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from alsr_paths import DUMP, REPORTS, SOURCE  # noqa: E402
import sys

sys.path.insert(0, os.path.dirname(__file__))
from uasset_read import Package, R  # noqa: E402


def ref_skeleton(p, e):
    """FReferenceSkeleton follows the tagged properties of the USkeleton export."""
    if e['script_end'] is not None:
        start = e['serial_offset'] + e['script_end']
    else:  # older package: walk the tagged properties to find where they end
        r0 = R(p.d, e['serial_offset'])
        p.read_tags(r0, e['serial_offset'] + e['serial_size'], 0, top=True)
        start = r0.p
    for skip in range(0, 16):
        try:
            r = R(p.d, start + skip)
            n = r.i32()
            if n <= 0 or n > 2000:
                continue
            bones = []
            for _ in range(n):
                name = p.fname(r); parent = r.i32()
                if not p.editor_only:
                    r.fstring()
                bones.append((name, parent))
            if bones[0][1] != -1 or any(not (-1 <= b[1] < i) for i, b in enumerate(bones)):
                continue
            return bones, skip
        except Exception:
            continue
    return None, None


def report(path):
    p = Package(path)
    s = p.summary()
    out = {'package': p.package_name, 'ue5': p.ue5}
    sk = [(i, e) for i, e in enumerate(p.exports) if p.class_of(e['class_index']) == 'Skeleton'][0]
    bones, skip = ref_skeleton(p, sk[1])
    out['bones'] = [{'index': i, 'name': b[0], 'parent': bones[b[1]][0] if b[1] >= 0 else None} for i, b in enumerate(bones)] if bones else 'UNKNOWN'
    props = [x for x in s['exports'] if x['class'] == 'Skeleton'][0]['props']
    out['virtual_bones'] = props.get('VirtualBones', [])
    out['slot_groups'] = props.get('SlotGroups', [])
    tree = props.get('BoneTree', [])
    if bones and len(tree) == len(bones):
        out['retarget_modes'] = {bones[i][0]: t.get('TranslationRetargetingMode', 'default(Animation)') for i, t in enumerate(tree)}
    else:
        out['retarget_modes'] = f'UNKNOWN (BoneTree {len(tree)} vs bones {len(bones) if bones else None})'
    out['other_props'] = sorted(k for k in props if k not in ('BoneTree', 'VirtualBones', 'SlotGroups'))
    out['blend_profiles'] = {x['name']: {'mode': x['props'].get('Mode', 'default'), 'entries': [(en['BoneReference']['BoneName'], en.get('BlendScale')) for en in x['props'].get('ProfileEntries', [])]}
                             for x in s['exports'] if x['class'] == 'BlendProfile'}
    out['sockets'] = [x['props'] for x in s['exports'] if x['class'] == 'SkeletalMeshSocket']
    cm = [x for x in s['exports'] if x['class'] == 'AnimCurveMetaData']
    out['curves'] = [k for k, v in cm[0]['props'].get('CurveMetaData', {}).get('_map', [])] if cm else []
    out['curve_meta'] = {k: v for k, v in cm[0]['props'].get('CurveMetaData', {}).get('_map', [])} if cm else {}
    return out


if __name__ == '__main__':
    json.dump(report(sys.argv[1]), sys.stdout, indent=1, default=str)
