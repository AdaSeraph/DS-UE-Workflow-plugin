"""Deviation D-10 rendering effect (observations only): direct-light captures of the Playground landscape in both
projects (bridge ALSBridgeAssetToolset.CaptureView with bDirectLightOnly: directional light only, manual exposure, no
temporal AA, AO, GI, SSR, sky light, atmosphere, fog), compared pixel by pixel.

Usage: py -3 d10_render_effect.py <captures dir>

The captures dir holds <side>.<view>.<rep>.rgba32f (512x512 RGBA float32, linear scene colour) for side reference /
target and reps 1..N. Per view the script reports: repeatability within each side (max |difference| between reps; a
view whose captures are not bit-identical on both sides is NOT ASSESSED, "assessable": false), and
reference vs target: max and mean absolute difference of the linear luminance, the number of pixels whose luminance
differs by more than 1 % relative, and, for the top-down views, where those pixels are: their distance to the nearest
landscape vertex whose data differs (outer edge, the 2 interior normal vertices, the 2 LOD 2 height vertices), computed
from the camera (pitch -90).
Writes render_effect.json next to the captures.
"""
import glob
import json
import math
import os
import sys

import numpy as np

W = H = 512
LUMA = np.array([0.2126, 0.7152, 0.0722], dtype=np.float64)
# Landscape layout (recipe actor_values / heightmap_textures): location (-1000, 1000, 50), 16 cm quads, 128 x 128 vertices.
ORIGIN = (-1000.0, 1000.0)
QUAD = 16.0
VERTS = 128
INTERIOR = [(41, 68), (43, 68)]
# Vertices whose LOD 2 height differs (mip 2 texels (7, 15), (23, 15) = vertices (28, 60), (91, 60)).
MIP2_HEIGHTS = [(28, 60), (91, 60)]
TOP_VIEWS = {  # camera X, Y, Z, FOV (pitch -90, yaw 0: image up = +X, image right = +Y)
    'interior_41_43_68': (-328.0, 2088.0, 230.0, 30.0),
    'edge_west_top': (-1000.0, 2000.0, 400.0, 40.0),
    'full_top': (16.0, 2016.0, 1900.0, 60.0),
    'mip2_heights': (-48.0, 1960.0, 700.0, 90.0),
}
GROUND_Z = 50.0


def load(path):
    return np.fromfile(path, dtype='<f4').reshape(H, W, 4)[:, :, :3].astype(np.float64)


def luminance(img):
    return img @ LUMA


def differing_vertices():
    """World XY of the vertices whose data differs: the outer border, the two interior vertices (mip 0 normals) and the
    two vertices whose LOD 2 height differs."""
    pts = []
    for i in range(VERTS):
        for j in range(VERTS):
            if i in (0, VERTS - 1) or j in (0, VERTS - 1) or (i, j) in INTERIOR or (i, j) in MIP2_HEIGHTS:
                pts.append((ORIGIN[0] + i * QUAD, ORIGIN[1] + j * QUAD))
    return np.array(pts)


def pixel_world(view, v, u):
    x, y, z, fov = TOP_VIEWS[view]
    half = (z - GROUND_Z) * math.tan(math.radians(fov / 2.0))
    return x + (H / 2.0 - (v + 0.5)) / (H / 2.0) * half, y + ((u + 0.5) - W / 2.0) / (W / 2.0) * half


def main():
    root = sys.argv[1]
    views = sorted({os.path.basename(f).split('.')[1] for f in glob.glob(os.path.join(root, '*.rgba32f'))})
    verts = differing_vertices()
    out = {}
    for view in views:
        sides = {s: [load(f) for f in sorted(glob.glob(os.path.join(root, f'{s}.{view}.*.rgba32f')))] for s in ('reference', 'target')}
        if not sides['reference'] or not sides['target']:
            continue
        rep = {s: max((float(np.abs(imgs[0] - x).max()) for x in imgs[1:]), default=None) for s, imgs in sides.items()}
        # A view is assessable only when each side has at least 2 captures and they are bit-identical: otherwise the
        # comparison would mix capture-state noise into the reference/target difference.
        assessable = all(v is not None and v == 0.0 for v in rep.values())
        lr, lt = luminance(sides['reference'][0]), luminance(sides['target'][0])
        diff = lt - lr
        rel = np.abs(diff) / np.maximum(lr, 1e-4)
        mask = rel > 0.01
        entry = {'assessable': assessable, 'repeatability_max_abs': rep, 'reps': {s: len(v) for s, v in sides.items()},
                 'luminance_mean': {'reference': float(lr.mean()), 'target': float(lt.mean())},
                 'diff_abs_max': float(np.abs(diff).max()), 'diff_abs_mean': float(np.abs(diff).mean()),
                 'rel_diff_max': float(rel.max()), 'pixels_rel_gt_1pct': int(mask.sum()),
                 'pixels_rel_gt_5pct': int((rel > 0.05).sum()), 'pixels_any_diff': int((np.abs(diff) > 0).sum()),
                 'pixels': W * H}
        if view in TOP_VIEWS and mask.any():
            vs, us = np.nonzero(mask)
            d = []
            for v, u in zip(vs, us):
                wx, wy = pixel_world(view, v, u)
                d.append(float(np.sqrt(((verts - (wx, wy)) ** 2).sum(axis=1)).min()))
            d = np.array(d)
            entry['diff_pixels_distance_to_differing_vertex_cm'] = {
                'max': float(d.max()), 'p95': float(np.percentile(d, 95)), 'within_1_quad': int((d <= QUAD * 1.5).sum()),
                'beyond_1_quad': int((d > QUAD * 1.5).sum())}
        out[view] = entry
    with open(os.path.join(root, 'render_effect.json'), 'w', encoding='utf-8', newline='\n') as f:
        json.dump(out, f, indent=1)
    for view, e in out.items():
        print(view, json.dumps(e))


if __name__ == '__main__':
    main()
