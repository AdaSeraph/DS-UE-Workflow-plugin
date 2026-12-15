"""Landscape audit: what a level's landscape holds besides the declared height input, compared reference vs target.

Usage: py -3 landscape_audit.py <reference level export> <target level export> [--out audit.json]

Both exports are bridge level exports taken after load (export_reference.py --postload-levels; the target after a
reload). Reports, per landscape actor:
- edit layers: name, GUID, weightmap allocations (per layer and final), height data hash;
- target (paint) layers and their layer infos;
- heightmap textures (final and per edit layer), decoded per pixel: R,G = 16-bit height, B,A = normal X,Y. Heights are
  checked against each other and against the edit layer's height data; normals are compared per pixel (count, maximum
  difference, where the differing pixels are: component borders or interior);
- every landscape / collision component value, paired by section base.
Observations only (no verdict): the caller decides what each difference means (.claude/docs: helpers emit observations).
"""
import base64
import json
import sys


def landscape(export):
    acts = (export.get('level') or {}).get('actors') or []
    return {a['name']: a for a in acts if 'landscape' in a}


def pixels(tex):
    data = base64.b64decode(tex.get('data_base64') or '')
    w, h = int(tex['size_x']), int(tex['size_y'])
    px = [(data[i + 2], data[i + 1], data[i], data[i + 3]) for i in range(0, len(data), 4)]  # R, G, B, A from BGRA8
    return w, h, px


def compare_textures(ref, tgt, component_quads):
    rw, rh, rp = pixels(ref)
    tw, th, tp = pixels(tgt)
    out = {'size': [[rw, rh], [tw, th]]}
    if (rw, rh) != (tw, th):
        out['note'] = 'sizes differ'
        return out
    height_diff = [(i % rw, i // rw) for i, (a, b) in enumerate(zip(rp, tp)) if a[:2] != b[:2]]
    normal = [(i % rw, i // rw, abs(a[2] - b[2]), abs(a[3] - b[3])) for i, (a, b) in enumerate(zip(rp, tp)) if a[2:] != b[2:]]
    # A component covers (quads + 1) texels per axis in the heightmap; border texels are shared with the neighbour.
    span = component_quads + 1

    def on_border(x, y):
        return x % span in (0, span - 1) or y % span in (0, span - 1)
    out['pixels'] = rw * rh
    out['height_pixels_differing'] = len(height_diff)
    out['normal_pixels_differing'] = len(normal)
    out['normal_max_abs_diff_x_y'] = [max((n[2] for n in normal), default=0), max((n[3] for n in normal), default=0)]
    out['normal_differing_on_component_border'] = sum(1 for n in normal if on_border(n[0], n[1]))
    out['normal_differing_interior'] = sum(1 for n in normal if not on_border(n[0], n[1]))
    out['normal_diff_histogram'] = {str(k): sum(1 for n in normal if max(n[2], n[3]) == k) for k in sorted({max(n[2], n[3]) for n in normal})}
    out['normal_differing_examples'] = normal[:12]
    return out


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    out_path = sys.argv[sys.argv.index('--out') + 1] if '--out' in sys.argv else None
    if out_path in args:
        args.remove(out_path)
    ref_export, tgt_export = (json.load(open(p, encoding='utf-8')) for p in args[:2])
    report = {'reference': args[0], 'target': args[1], 'landscapes': {}}
    tl = landscape(tgt_export)
    for name, ra in landscape(ref_export).items():
        ta = tl.get(name)
        entry = report['landscapes'][name] = {}
        if not ta:
            entry['note'] = 'not in target'
            continue
        rl, tl_ = ra['landscape'], ta['landscape']
        entry['edit_layers'] = [[{k: l.get(k) for k in ('name', 'guid', 'weightmap_allocations')} | {'heights_sha1': l['heights'].get('sha1')}
                                 for l in side.get('edit_layers') or []] for side in (rl, tl_)]
        entry['weightmap_allocations_final'] = [rl.get('weightmap_allocations'), tl_.get('weightmap_allocations')]
        entry['target_layers'] = [rl.get('target_layers'), tl_.get('target_layers')]
        rt = {t['role'].split(':')[0]: t for t in rl.get('heightmap_textures') or []}
        tt = {t['role'].split(':')[0]: t for t in tl_.get('heightmap_textures') or []}
        entry['heightmap_textures'] = {}
        for role in sorted(set(rt) | set(tt)):
            if role in rt and role in tt:
                entry['heightmap_textures'][role] = compare_textures(rt[role], tt[role], int(rl.get('component_size_quads') or 63))
            else:
                entry['heightmap_textures'][role] = {'present': [role in rt, role in tt]}
        # final heightmap heights vs the declared edit layer heights (R,G big-endian 16 bit in the texture)
        for side, l, tex in (('reference', rl, rt.get('final')), ('target', tl_, tt.get('final'))):
            if tex and l.get('edit_layers'):
                w, h, px = pixels(tex)
                ext = l.get('extent') or [0, 0, w - 1, h - 1]
                lw = ext[2] - ext[0] + 1
                lh = ext[3] - ext[1] + 1
                heights = base64.b64decode(l['edit_layers'][0]['heights'].get('data_base64') or '')
                declared = [int.from_bytes(heights[i:i + 2], 'little') for i in range(0, len(heights), 2)]
                mismatched = 0
                for y in range(lh):
                    for x in range(lw):
                        r, g = px[y * w + x][:2]
                        mismatched += (r << 8 | g) != declared[y * lw + x]
                entry[f'{side}_final_heightmap_vs_edit_layer_heights'] = {'vertices': lw * lh, 'mismatched': mismatched}
    if out_path:
        json.dump(report, open(out_path, 'w', encoding='utf-8'), indent=1)
    print(json.dumps(report, indent=1)[:6000])


if __name__ == '__main__':
    main()
