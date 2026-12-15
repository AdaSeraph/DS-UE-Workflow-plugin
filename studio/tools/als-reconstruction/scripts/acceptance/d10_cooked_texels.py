"""Deviation D-10 repair evidence: the reconstructed heightmap texels survive cooking (observations only).

Usage: py -3 d10_cooked_texels.py <staged project dir> <level export json with heightmap_textures> <out json>
       [--no-cook]

1. Cooks the staged project's L_Als_Playground for Windows into loose files (cook commandlet -SkipZenStore; the DDC is
   reached through the editors' zenserver at 127.0.0.1:8558, see package_smoke.py), unless --no-cook.
2. Reads every cooked file of the level and its external actors (.uasset, .uexp, .ubulk under Saved/Cooked/Windows).
3. UE 5.8 cooks a landscape heightmap through ULandscapeTextureStorageProviderFactory
   (LandscapeTextureStorageProvider.cpp): mips at least COMPRESSION_THRESHOLD texels wide are stored compressed
   (CompressMipToBulkData: a delta-encoded 16-bit height per texel without the duplicated component-border row/column,
   then the normals of the mip's outer edge only, delta-encoded clockwise); smaller mips raw (BGRA). Interior normals
   of compressed mips are not stored: DecompressMip recomputes them from the heights at runtime, in any project. For
   each mip of the final heightmap in the export, the script builds the expected cooked bytes with the same encoding
   (compress_mip, a port of CompressMipToBulkData) and searches the cooked files for that exact byte sequence. Mips
   shorter than 64 bytes are reported, not used as proof (a short sequence can occur by chance). Edit-layer textures
   are editor-only and not cooked.
"""
import base64
import json
import os
import subprocess
import sys

ENGINE = os.environ.get('UE_ROOT', 'D:/EpicGames/UE_5.8')
DDC = 'D:/ALSRecon/DDC'
ZEN_IPV4 = '127.0.0.1:8558'
LEVEL = '/Game/ALSR/ALSExtras/Levels/L_Als_Playground'
# The landscape's layout (recipe): 128 x 128 heightmap = 2 x 2 components of 1 subsection of 63 quads.
SUBSECTION_QUADS, NUM_SUBSECTIONS, TEXTURE_SIZE = 63, 1, 128
COMPRESSION_THRESHOLD = 32  # mips at least this wide are compressed (32 = what the cooked data shows: mips 0-2)


def is_duplicate(xy, offset):
    return xy != 0 and (xy & (offset - 1)) == 0


def compress_mip(mip, size, data):
    """Port of ULandscapeTextureStorageProviderFactory::CompressMipToBulkData for this landscape's layout."""
    component = NUM_SUBSECTIONS * (SUBSECTION_QUADS + 1)
    components = TEXTURE_SIZE // component
    duplicates = components > 1 or NUM_SUBSECTIONS > 1
    offset = (SUBSECTION_QUADS + 1) >> mip
    has_dup = duplicates and offset > 1
    out = bytearray()
    last = 32768
    for y in range(size):
        if has_dup and is_duplicate(y, offset):
            continue
        for x in range(size):
            if has_dup and is_duplicate(x, offset):
                continue
            i = (y * size + x) * 4
            h = data[i + 2] * 256 + data[i + 1]
            d = (h - last) & 0xFFFF
            last = h
            out += bytes((d >> 8, d & 0xFF))
    lx, ly = 128, 128
    order = [(x, 0) for x in range(size)] + [(size - 1, y) for y in range(1, size)] +             [(x, size - 1) for x in range(size - 2, -1, -1)] + [(0, y) for y in range(size - 2, 0, -1)]
    for x, y in order:
        i = (y * size + x) * 4
        nx, ny = data[i], data[i + 3]
        out += bytes(((nx - lx) & 0xFF, (ny - ly) & 0xFF))
        lx, ly = nx, ny
    return bytes(out)


def final_texture(export_path):
    d = json.load(open(export_path, encoding='utf-8'))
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
    return next(t for t in found[0] if t['role'] == 'final')


def main():
    stage, export, out = sys.argv[1].rstrip('/\\'), sys.argv[2], sys.argv[3]
    name = os.path.basename(stage)
    result = {'stage': stage, 'export': export, 'mips': []}
    if '--no-cook' not in sys.argv:
        env = dict(os.environ, **{'UE-LocalDataCachePath': DDC})
        cmd = [os.path.join(ENGINE, 'Engine', 'Binaries', 'Win64', 'UnrealEditor-Cmd.exe'), os.path.join(stage, name + '.uproject'),
               '-run=cook', '-targetplatform=Windows', f'-map={LEVEL}', '-SkipZenStore', f'-NoZenAutoLaunch={ZEN_IPV4}',
               '-unattended', '-utf8output', '-abslog=' + out.replace('.json', '.cook.log')]
        result['cook_exit'] = subprocess.call(cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    cooked_root = os.path.join(stage, 'Saved', 'Cooked', 'Windows', name, 'Content')
    files = []
    for sub in ('ALSR/ALSExtras/Levels', '__ExternalActors__/ALSR/ALSExtras/Levels/L_Als_Playground'):
        for r, _, fs in os.walk(os.path.join(cooked_root, *sub.split('/'))):
            files += [os.path.join(r, f) for f in fs if 'L_Als_Playground' in r + f and f.endswith(('.umap', '.uasset', '.uexp', '.ubulk'))]
    blobs = {f: open(f, 'rb').read() for f in files}
    result['cooked_files'] = len(files)
    tex = final_texture(export)
    mips = [(0, base64.b64decode(tex['data_base64']))] + [(m['mip'], base64.b64decode(m['data_base64'])) for m in tex.get('mips') or []]
    for mip, data in mips:
        size = TEXTURE_SIZE >> mip
        compressed = size >= COMPRESSION_THRESHOLD
        expected = compress_mip(mip, size, data) if compressed else data
        hits = [(os.path.relpath(f, cooked_root), b.find(expected)) for f, b in blobs.items() if b.find(expected) >= 0]
        result['mips'].append({'mip': mip, 'compressed': compressed, 'bytes': len(expected), 'found': bool(hits), 'where': hits[:3],
                               'used_as_proof': len(expected) >= 64})
    proof = [m for m in result['mips'] if m['used_as_proof']]
    result['all_proof_mips_found'] = bool(proof) and all(m['found'] for m in proof)
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(result, f, indent=1)
    print('cook exit', result.get('cook_exit'), '| cooked files', len(files))
    for m in result['mips']:
        print(f"  mip {m['mip']} ({'compressed' if m['compressed'] else 'raw'}, {m['bytes']} bytes): {'found' if m['found'] else 'NOT FOUND'} {m['where'][:1]}{'' if m['used_as_proof'] else ' (too short to prove)'}")
    print('all proof mips found:', result['all_proof_mips_found'])


if __name__ == '__main__':
    main()
