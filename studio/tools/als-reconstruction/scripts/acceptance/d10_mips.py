"""Deviation D-10: the heightmap textures' lower mips, reference vs target (observations only).

Usage: py -3 d10_mips.py <reference level export json> <target level export json> <out json>

Both exports come from a bridge that exports every mip of the heightmap texture source (ALSBridgeLevels.cpp, 2026-10-03).
Per role and mip: heights (R,G) and normals (B,A) per texel; reports the texels whose height differs (with both values)
and how many normal texels differ on the mip's outer edge and inside it. The landscape renders LOD n from mip n up to
its last LOD, CeilLogTwo(SubsectionSizeQuads + 1) - 1 (Landscape.cpp:819).
"""
import base64
import json
import math
import sys

import numpy as np


def textures(path):
    d = json.load(open(path, encoding='utf-8'))
    found = []

    def find(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k == 'heightmap_textures':
                    found.append(v)
                else:
                    find(v)
        elif isinstance(o, list):
            for v in o:
                find(v)
    find(d)
    return {t['role'].split(':')[0]: t for t in found[0]}


def texels(b64, n):
    return np.frombuffer(base64.b64decode(b64), dtype=np.uint8).reshape(n, n, 4).astype(int)


def main():
    ref, tgt, out = textures(sys.argv[1]), textures(sys.argv[2]), sys.argv[3]
    subsection_quads = 63
    result = {'last_lod': int(math.ceil(math.log2(subsection_quads + 1))) - 1, 'roles': {}}
    for role in sorted(ref):
        r, t = ref[role], tgt[role]
        rows = []
        for mr, mt in zip(r.get('mips') or [], t.get('mips') or []):
            n = mr['size_x']
            a, b = texels(mr['data_base64'], n), texels(mt['data_base64'], n)
            ha, hb = (a[..., 2] << 8) | a[..., 1], (b[..., 2] << 8) | b[..., 1]
            nd = np.abs(a[..., [0, 3]] - b[..., [0, 3]]).max(axis=2) > 0
            border = np.zeros((n, n), bool)
            border[0, :] = border[-1, :] = border[:, 0] = border[:, -1] = True
            rows.append({'mip': mr['mip'], 'size': n, 'rendered': mr['mip'] <= result['last_lod'],
                         'height_texels_differing': [[int(x), int(y), int(ha[y, x]), int(hb[y, x])] for y, x in zip(*np.nonzero(ha != hb))],
                         'normal_texels_differing_edge': int((nd & border).sum()),
                         'normal_texels_differing_interior': int((nd & ~border).sum())})
        result['roles'][role] = {'mips_reference': 1 + len(r.get('mips') or []), 'mips_target': 1 + len(t.get('mips') or []),
                                 'lower_mips': rows}
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(result, f, indent=1)
    for role, v in result['roles'].items():
        print(role, 'mips', v['mips_reference'], v['mips_target'])
        for m in v['lower_mips']:
            print(f"  mip {m['mip']} ({m['size']}x{m['size']}, {'rendered' if m['rendered'] else 'past the last LOD'}): heights differ at "
                  f"{m['height_texels_differing'][:4]}{' ...' if len(m['height_texels_differing']) > 4 else ''}; normals differ on "
                  f"{m['normal_texels_differing_edge']} edge / {m['normal_texels_differing_interior']} interior texels")


if __name__ == '__main__':
    main()
