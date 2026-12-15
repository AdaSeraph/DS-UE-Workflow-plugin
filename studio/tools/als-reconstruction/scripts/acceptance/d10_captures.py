"""Deviation D-10 repair evidence: captures of the Playground landscape in one project (observations only).

Usage: py -3 d10_captures.py <reference|target> <port> <out dir> [--lod=<n>] [--lit]

Bridge ALSBridgeAssetToolset.CaptureView, 512 x 512, of the views listed in VIEWS (the two interior vertices whose
persisted normals the 5.8 import recomputes, the west border from above and at a grazing angle, the two LOD 2 vertices,
the whole landscape), 3 captures per view, after one discarded capture (it loads the level). Default: direct light only
(directional light; no sky light, atmosphere, fog or clouds; manual exposure; no temporal AA, AO, GI, SSR), which does
not depend on the editor-session sky capture; --lit: full lighting. --lod: r.ForceLOD for meshes and the landscape
(-1 = engine choice). CaptureView finishes compilation, forces every texture of the level fully resident and reads every
show flag back; a capture that is not PASS is listed in <out dir>/<side>.captures.json and printed. Compare the two
projects with `d10_render_effect.py <out dir>`.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'pipeline'))

LEVELS = {'reference': '/ALS/ALSExtras/Levels/L_Als_Playground.L_Als_Playground',
          'target': '/Game/ALSR/ALSExtras/Levels/L_Als_Playground.L_Als_Playground'}
DOWN = {'Pitch': -90.0, 'Yaw': 0.0, 'Roll': 0.0}
VIEWS = {  # the top-down views match d10_render_effect.TOP_VIEWS (used there to place differing pixels)
    'interior_41_43_68': ({'X': -328.0, 'Y': 2088.0, 'Z': 230.0}, DOWN, 30.0),
    'edge_west_top': ({'X': -1000.0, 'Y': 2000.0, 'Z': 400.0}, DOWN, 40.0),
    'edge_west_oblique': ({'X': -1300.0, 'Y': 2000.0, 'Z': 250.0}, {'Pitch': -30.0, 'Yaw': 0.0, 'Roll': 0.0}, 60.0),
    'mip2_heights': ({'X': -48.0, 'Y': 1960.0, 'Z': 700.0}, DOWN, 90.0),
    'full_top': ({'X': 16.0, 'Y': 2016.0, 'Z': 1900.0}, DOWN, 60.0),
}


def main():
    from mcp_client import Mcp
    from pipeline import AS
    side, port, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    lod = next((int(a.split('=', 1)[1]) for a in sys.argv if a.startswith('--lod=')), -1)
    direct = '--lit' not in sys.argv
    os.makedirs(out, exist_ok=True)
    m = Mcp(port=port)
    m.initialize()

    def capture(name, loc, rot, fov):
        r = m.bridge(AS, 'CaptureView', {'levelPath': LEVELS[side], 'location': loc, 'rotation': rot, 'fOVDegrees': fov,
                                          'width': 512, 'height': 512, 'warmupCaptures': 3, 'bDirectLightOnly': direct,
                                          'forcedLOD': lod, 'showFlags': '', 'bRecaptureSky': False,
                                          'outputBase': f'{out}/{name}'})
        data = r.get('Data') or {}
        return {'name': name, 'status': r.get('Status'), 'issues': r.get('Issues'),
                'textures_forced_resident': data.get('textures_forced_resident'),
                'textures_not_fully_resident': data.get('textures_not_fully_resident')}

    log = [capture(f'discarded.{side}', {'X': 0.0, 'Y': 0.0, 'Z': 500.0}, DOWN, 60.0)]
    for view, (loc, rot, fov) in VIEWS.items():
        for rep in (1, 2, 3):
            log.append(capture(f'{side}.{view}.{rep}', loc, rot, fov))
    json.dump({'side': side, 'lod': lod, 'direct_light_only': direct, 'captures': log},
              open(os.path.join(out, f'{side}.captures.json'), 'w', encoding='utf-8', newline='\n'), indent=1)
    bad = [e for e in log if e['status'] != 'PASS']
    print(side, 'captures', len(log), 'not PASS', len(bad), bad[:2])


if __name__ == '__main__':
    main()
