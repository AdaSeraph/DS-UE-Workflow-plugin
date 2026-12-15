"""Deviation D-10: the landscape normals against UE 5.8.3's normal formula (observations only).

Usage: py -3 d10_interior_texels.py <reference level export json> <target level export json> <out json>

Both exports carry the final heightmap texture (bridge export, BGRA8: R,G = 16-bit height, B,A = normal X,Y). The
128 x 128 texture packs 2 x 2 components of 64 x 64 vertices whose shared border vertices are duplicated, so landscape
vertex v (0..126) is texel v for v <= 63 and v + 1 above. 5.8.3's GPU normal (LandscapeLayersPS.usf / the CPU twin in
LandscapeEdit.cpp): the six triangle normals around a vertex, each normalized, summed and normalized; stored as
round((n + 1) * 127.5) in B (X) and A (Y). Landscape scale 16 (XY), height (h - 32768) * 16 / 128.

Reports, for interior vertices (1..125 in both axes): how many stored normals equal the formula applied to the stored
heights, per side; the mismatching vertices with stored and computed values; and, for the reference's interior
mismatches, which height changes of one or two vertices in the 5 x 3 neighbourhood (deltas -16..16 / -12..12 height
units) make the formula reproduce the stored values (an earlier height state whose normals were not recomputed).
"""
import base64
import itertools
import json
import sys

import numpy as np

S = 16.0
V2T = np.array([v if v <= 63 else v + 1 for v in range(127)])


def heightmap(path, role='final'):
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
    t = [x for x in found[0] if x['role'].split(':')[0] == role][0]
    px = np.frombuffer(base64.b64decode(t['data_base64']), dtype=np.uint8)[:128 * 128 * 4].reshape(128, 128, 4)
    g = px[np.ix_(V2T, V2T)]
    heights = ((g[..., 2].astype(np.int64) << 8) | g[..., 1]).astype(np.float64)
    return heights, g[..., 0].astype(int), g[..., 3].astype(int)


def unit(v):
    return v / np.linalg.norm(v)


def normal(H, x, y):
    def p(px, py):
        return np.array([px * S, py * S, (H[py, px] - 32768.0) * S / 128.0])
    TL, TT, CC, LL, RR, BR, BB = p(x - 1, y - 1), p(x, y - 1), p(x, y), p(x - 1, y), p(x + 1, y), p(x + 1, y + 1), p(x, y + 1)
    n = unit(unit(np.cross(CC - LL, LL - TL)) + unit(np.cross(TL - TT, TT - CC)) + unit(np.cross(LL - CC, CC - BB))
             + unit(np.cross(RR - CC, CC - TT)) + unit(np.cross(BR - BB, BB - CC)) + unit(np.cross(CC - RR, RR - BR)))
    return int(np.floor((n[0] + 1) * 127.5 + 0.5)), int(np.floor((n[1] + 1) * 127.5 + 0.5))


def side_report(path):
    H, B, A = heightmap(path)
    match, mismatches = 0, []
    for y in range(1, 126):
        for x in range(1, 126):
            c = normal(H, x, y)
            if c == (B[y, x], A[y, x]):
                match += 1
            else:
                mismatches.append({'vertex': [x, y], 'stored': [int(B[y, x]), int(A[y, x])], 'formula': list(c)})
    return H, {'interior_vertices': 125 * 125, 'equal_to_formula': match, 'mismatches': mismatches}


def prior_states(H, want):
    xs = sorted({x for x, _ in want})
    ys = sorted({y for _, y in want})
    cells = [(x, y) for y in range(min(ys) - 1, max(ys) + 2) for x in range(min(xs) - 1, max(xs) + 2)]
    single, double = [], []
    for c in cells:
        for d in range(-16, 17):
            if d:
                Hc = H.copy()
                Hc[c[1], c[0]] += d
                if all(normal(Hc, *k) == v for k, v in want.items()):
                    single.append({'vertex': list(c), 'delta': d})
    for c1, c2 in itertools.combinations(cells, 2):
        for d1 in range(-12, 13):
            if not d1:
                continue
            H1 = H.copy()
            H1[c1[1], c1[0]] += d1
            for d2 in range(-12, 13):
                if not d2:
                    continue
                H2 = H1.copy()
                H2[c2[1], c2[0]] += d2
                if all(normal(H2, *k) == v for k, v in want.items()):
                    double.append([{'vertex': list(c1), 'delta': d1}, {'vertex': list(c2), 'delta': d2}])
    return {'neighbourhood': [list(c) for c in cells], 'single_vertex_states': single, 'two_vertex_states': len(double),
            'two_vertex_examples': double[:10],
            'vertices_involved': sorted({tuple(e['vertex']) for pair in double for e in pair})}


def main():
    ref_path, tgt_path, out = sys.argv[1], sys.argv[2], sys.argv[3]
    Hr, ref = side_report(ref_path)
    Ht, tgt = side_report(tgt_path)
    result = {'reference': ref, 'target': tgt, 'heights_identical': bool(np.array_equal(Hr, Ht))}
    want = {tuple(m['vertex']): tuple(m['stored']) for m in ref['mismatches']}
    if want:
        p = prior_states(Hr, want)
        p['vertices_involved'] = [list(v) for v in p['vertices_involved']]
        result['reference_prior_states'] = p
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(result, f, indent=1)
    print('heights identical:', result['heights_identical'])
    for side in ('reference', 'target'):
        r = result[side]
        print(f"{side}: interior normals equal to the 5.8.3 formula {r['equal_to_formula']} / {r['interior_vertices']}; mismatches {r['mismatches']}")
    if 'reference_prior_states' in result:
        p = result['reference_prior_states']
        print('reference interior mismatches reproduced by one changed height:', len(p['single_vertex_states']),
              '| by two changed heights:', p['two_vertex_states'], 'involving', p['vertices_involved'])


if __name__ == '__main__':
    main()
