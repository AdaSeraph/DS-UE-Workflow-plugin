"""Build reconstruction-inputs.json: the allowed input boundary, with the ALS metadata each input already carries.

Reads scope-manifest.json (ALLOWED_INPUT items), the offline dump and the anim report of the pinned source. For every input
it records what the pipeline must NOT inherit: curves, sync markers, notifies, modifier user data, slots, virtual bones,
sockets, blend profiles, retarget modes, animation settings, and imports of packages that are RECONSTRUCT items.

Stage S1 (sanitize) strips exactly these items from the target's working copies; later stages regenerate them from the spec.
Observational: it records what the source contains; it does not decide what is correct.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'offline'))
from alsr_paths import DUMP, REPORTS, SOURCE  # noqa: E402
from skeleton_report import report as skeleton_report  # noqa: E402

PKG_ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
MANIFEST = os.path.join(PKG_ROOT, 'manifest', 'scope-manifest.json')
OUT = os.path.join(PKG_ROOT, 'inputs', 'reconstruction-inputs.json')
ORIGINALS = 'D:/ALSRecon/inputs/original'

ENGINE_PLUGINS = ['ACLPlugin', 'AnimationModifierLibrary', 'ControlRig', 'EngineCameras', 'EnhancedInput',
                  'GameplayTagsEditor', 'Metasound', 'Niagara', 'PropertyAccessNode']
SEQ_SETTING_KEYS = ['AdditiveAnimType', 'RefPoseType', 'RefPoseSeq', 'bEnableRootMotion', 'bForceRootLock', 'RateScale',
                    'Interpolation', 'bLoop', 'compression', 'NumFrames']
MESH_ALS_KEYS = ['PostProcessAnimBlueprint', 'Sockets', 'PhysicsAsset', 'ShadowPhysicsAsset', 'Skeleton', 'Materials',
                 'DefaultAnimatingRig', 'AssetUserData', 'MeshClothingAssets']


def load_dump(pkg_file):
    name = pkg_file[len('Content/'):].replace('/', '__').rsplit('.', 1)[0] + '.json'
    return json.load(open(os.path.join(DUMP, name), encoding='utf-8'))


def main_export(dump):
    mains = [e for e in dump['exports'] if e['outer'] is None and e['class'] != 'MetaData']
    return mains[0] if mains else None


def main():
    scope = json.load(open(MANIFEST, encoding='utf-8'))
    reconstruct = {i['source_path'] for i in scope['items'] if i['disposition'] == 'RECONSTRUCT'}
    anim = json.load(open(os.path.join(REPORTS, 'anim_assets.json'), encoding='utf-8'))

    inputs = []
    for item in scope['items']:
        if item['disposition'] != 'ALLOWED_INPUT':
            continue
        pkg, cat = item['source_path'], item['category']
        dump = load_dump(item['file'])
        pre = {}
        strip = []
        reconstruct_imports = sorted({d for d in item['hard_deps'] + item['soft_deps'] if d in reconstruct})
        if reconstruct_imports:
            pre['imports_of_reconstruct_items'] = reconstruct_imports
            strip.append('remove every reference to a RECONSTRUCT package (re-added pointing at /Game/ALSR/... by the owning stage)')

        if cat == 'skeleton':
            sk = skeleton_report(os.path.join(SOURCE, item['file']))
            non_default = {b: m for b, m in (sk.get('retarget_modes') or {}).items()
                           if m != 'EBoneTranslationRetargetingMode::Animation'}
            pre.update({
                'bone_count': len(sk.get('bones') or []),
                'curve_metadata': sk.get('curve_meta') or {},
                'slot_groups': sk.get('slot_groups') or [],
                'virtual_bones': sk.get('virtual_bones') or [],
                'sockets': sk.get('sockets') or [],
                'blend_profiles': sk.get('blend_profiles') or {},
                'retarget_modes_non_default': non_default,
                'other_non_default_properties': sk.get('other_props') or [],
            })
            strip += ['curve metadata', 'slot groups/slots (except DefaultGroup.DefaultSlot)', 'virtual bones', 'sockets',
                      'blend profiles', 'retarget modes -> Animation', 'AssetUserData']
            regen = 'S2 skeleton setup'
        elif cat == 'anim_sequence':
            a = anim.get(pkg, {})
            pre.update({
                'curves': a.get('curves') or [],
                'sync_markers': a.get('sync_markers') or [],
                'notifies': a.get('notifies') or [],
                'modifiers': a.get('modifiers') or [],
                'settings': {k: a[k] for k in SEQ_SETTING_KEYS if k in a and a[k] not in (None, [], {})},
            })
            strip += ['float curves', 'sync markers + marker tracks', 'notifies + notify tracks',
                      'AnimationModifiersAssetUserData', 'ALS settings reset (additive, root motion, rate scale, interpolation)']
            regen = 'S5 sequence metadata'
        elif cat == 'skeletal_mesh':
            m = main_export(dump)
            props = (m or {}).get('props') or {}
            pre['properties'] = {k: props[k] for k in MESH_ALS_KEYS if k in props}
            if 'Sockets' in props:
                strip.append('mesh sockets')
            if 'PostProcessAnimBlueprint' in props:
                strip.append('post-process AnimBlueprint reference')
            regen = 'S2 (mesh sockets) / S10 (post-process AnimBP) if present'
        else:
            regen = None

        inputs.append({
            'source_path': pkg,
            'file': item['file'],
            'category': cat,
            'sha256': item['sha256'],
            'original_copy': f'{ORIGINALS}/{item["file"]}',
            'working_copy_path': pkg,
            'pre_existing_als_metadata': pre,
            'sanitize': strip,
            'regenerated_by': regen,
            'needs_user_decision': item.get('needs_user_decision', False),
            'notes': item.get('notes'),
        })

    doc = {
        'generated_by': 'tools/als-reconstruction/scripts/manifest/build_inputs_manifest.py',
        'source': scope['source'],
        'rule': ('Only the files listed here may be copied into a target. Originals are kept byte-identical at original_copy '
                 '(sha256 checked). The target holds working copies at working_copy_path; stage S1 strips every item in '
                 'pre_existing_als_metadata; later stages regenerate it from tools/als-reconstruction/spec. Nothing listed '
                 'under pre_existing_als_metadata may be counted as generated.'),
        'allowed_categories': sorted({i['category'] for i in inputs}),
        'engine_plugins': ENGINE_PLUGINS,
        'counts': {c: sum(1 for i in inputs if i['category'] == c) for c in sorted({i['category'] for i in inputs})},
        'inputs': inputs,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(doc, open(OUT, 'w', encoding='utf-8', newline='\n'), indent=1)
    carrying = sum(1 for i in inputs if i['pre_existing_als_metadata'])
    print(f'{len(inputs)} inputs, {carrying} carry ALS metadata or RECONSTRUCT imports -> {OUT}')
    print(json.dumps(doc['counts']))


if __name__ == '__main__':
    main()
