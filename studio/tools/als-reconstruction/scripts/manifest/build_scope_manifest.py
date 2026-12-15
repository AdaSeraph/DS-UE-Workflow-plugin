"""Build the full-reconstruction scope manifest from the pinned ALS source (read-only).

Every package under <ALS_SOURCE>/Content, every C++ file under Source/, and every plugin config file is recorded with one
disposition: RECONSTRUCT, ALLOWED_INPUT or EXCLUDED_WITH_EXPLICIT_REASON. Exclusions are written as PROPOSED; only the user
approves them (tools/als-reconstruction/manifest/exclusion-decisions.json, applied if present).

Inputs:  offline dump + deps report (scripts/offline: dump_all.py, deps_report.py), the pinned checkout.
Outputs: tools/als-reconstruction/manifest/scope-manifest.json and scope-manifest.md.

This script classifies by rule; it does not judge whether a reconstruction is correct.
"""
import collections
import hashlib
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'offline'))
from alsr_paths import DUMP, REPORTS, SOURCE  # noqa: E402

PKG_ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
OUT_DIR = os.path.join(PKG_ROOT, 'manifest')
TARGET_ROOT = '/Game/ALSR'

# class -> (category, disposition, reconstruct method, stage)
CLASS_RULES = {
    'Skeleton': ('skeleton', 'ALLOWED_INPUT', None, 'S1'),
    'SkeletalMesh': ('skeletal_mesh', 'ALLOWED_INPUT', None, 'S1'),
    'AnimSequence': ('anim_sequence', 'ALLOWED_INPUT', None, 'S1'),
    'PhysicsAsset': ('physics_asset', 'ALLOWED_INPUT', None, 'S1'),
    'StaticMesh': ('static_mesh', 'ALLOWED_INPUT', None, 'S1'),
    'Material': ('material', 'ALLOWED_INPUT', None, 'S1'),
    'MaterialInstanceConstant': ('material_instance', 'ALLOWED_INPUT', None, 'S1'),
    'Texture2D': ('texture', 'ALLOWED_INPUT', None, 'S1'),
    'TextureCube': ('texture', 'ALLOWED_INPUT', None, 'S1'),
    'SoundWave': ('sound_wave', 'ALLOWED_INPUT', None, 'S1'),
    # User decision 2026-10-02 (USER_SCOPE_DECISIONS): authored MetaSound graphs are not inputs; only raw audio is. The
    # attenuation settings asset is authored data too, so it is rebuilt as well. S4: before FES_Als_Default uses them.
    'SoundAttenuation': ('sound_attenuation', 'RECONSTRUCT', 'bridge.asset', 'S4'),
    'MetaSoundSource': ('metasound', 'RECONSTRUCT', 'bridge.metasound', 'S4'),
    'MetaSoundPatch': ('metasound', 'RECONSTRUCT', 'bridge.metasound', 'S4'),
    'UserDefinedEnum': ('user_defined_enum', 'RECONSTRUCT', 'bridge.user_defined_enum', 'S3'),
    'UserDefinedStruct': ('user_defined_struct', 'RECONSTRUCT', 'bridge.user_defined_struct', 'S3'),
    'CurveFloat': ('curve', 'RECONSTRUCT', 'bridge.curve', 'S4'),
    'CurveVector': ('curve', 'RECONSTRUCT', 'bridge.curve', 'S4'),
    'BlendSpace': ('blend_space', 'RECONSTRUCT', 'bridge.blend_space', 'S6'),
    'BlendSpace1D': ('blend_space', 'RECONSTRUCT', 'bridge.blend_space', 'S6'),
    'AnimMontage': ('anim_montage', 'RECONSTRUCT', 'bridge.anim_montage', 'S7'),
    'ControlRigBlueprint': ('control_rig', 'RECONSTRUCT', 'bridge.control_rig', 'S8'),
    'AnimBlueprint': ('anim_blueprint', 'RECONSTRUCT', 'bridge.anim_blueprint', 'S10'),
    'AlsAnimationInstanceSettings': ('data_asset', 'RECONSTRUCT', 'bridge.data_asset', 'S11'),
    'AlsCharacterSettings': ('data_asset', 'RECONSTRUCT', 'bridge.data_asset', 'S11'),
    'AlsFootstepEffectsSettings': ('data_asset', 'RECONSTRUCT', 'bridge.data_asset', 'S4'),
    'AlsMantlingSettings': ('data_asset', 'RECONSTRUCT', 'bridge.data_asset', 'S11'),
    'AlsMovementSettings': ('data_asset', 'RECONSTRUCT', 'bridge.data_asset', 'S11'),
    'AlsCameraSettings': ('data_asset', 'RECONSTRUCT', 'bridge.data_asset', 'S11'),
    'InputAction': ('input_action', 'RECONSTRUCT', 'bridge.input', 'S12'),
    'InputMappingContext': ('input_mapping_context', 'RECONSTRUCT', 'bridge.input', 'S12'),
    'Blueprint': ('blueprint', 'RECONSTRUCT', 'bridge.blueprint', 'S13'),
    'EditorUtilityBlueprint': ('editor_utility_blueprint', 'RECONSTRUCT', 'bridge.blueprint', 'S3'),
    'WidgetBlueprint': ('widget_blueprint', 'RECONSTRUCT', 'bridge.widget_blueprint', 'S15'),
    'BehaviorTree': ('behavior_tree', 'RECONSTRUCT', 'bridge.behavior_tree', 'S14'),
    'BlackboardData': ('blackboard', 'RECONSTRUCT', 'bridge.behavior_tree', 'S14'),
    'World': ('level', 'RECONSTRUCT', 'bridge.level', 'S16'),
    'ObjectRedirector': ('redirector', 'EXCLUDED_WITH_EXPLICIT_REASON', None, None),
}
PRIMARY_ORDER = ['AnimBlueprint', 'ControlRigBlueprint', 'WidgetBlueprint', 'EditorUtilityBlueprint', 'Blueprint', 'World']

# Blueprint packages that belong to an earlier stage than the generic Blueprint stage.
STAGE_OVERRIDES = {
    '/ALS/ALS/Editor/B_Als_AnimationModifier_FootSyncMarkers': 'S3',
    '/ALS/ALSCamera/B_Als_CameraComponent': 'S13',
    '/ALS/ALSCamera/Data/B_Als_CameraShake_Sprint': 'S13',
    '/ALS/ALS/Character/B_Als_Character': 'S14',
    '/ALS/ALSExtras/AI/B_Als_AICharacter': 'S14',
    '/ALS/ALSExtras/AI/AIC_Als': 'S14',
    '/ALS/ALSExtras/AI/BTT_Als_FocusPlayer': 'S14',
    '/ALS/ALSExtras/AI/BTT_Als_GetRandomLocationInRadius': 'S14',
    '/ALS/ALSExtras/Core/B_Als_GameMode': 'S15',
    '/ALS/ALSExtras/Core/B_Als_PlayerController': 'S15',
    '/ALS/ALSExtras/Environment/B_Als_MovingObject': 'S15',
    '/ALS/ALSExtras/Environment/B_Als_RotatingObject': 'S15',
    '/ALS/ALSExtras/Environment/B_Als_StaticObject': 'S15',
}

# Packages with no static referencer: why they are still in scope (dynamic use / runtime selection / editor invocation).
DYNAMIC_USE = {
    '/ALS/ALS/Character/AB_Als_Monolithic':
        'Alternative main AnimClass (implements ALI_Overlay, all layers in one asset); selectable on the character mesh at design time.',
    '/ALS/ALS/Data/Character/Movement/MS_Als_Responsive':
        'Alternative UAlsMovementSettings; selected by assigning AAlsCharacter::MovementSettings (runtime/design-time selection).',
    '/ALS/ALS/Data/Character/Movement/MS_Als_Sluggish':
        'Alternative UAlsMovementSettings; selected by assigning AAlsCharacter::MovementSettings.',
    '/ALS/ALSExtras/Core/AB_Als_PostProcessing':
        'Post-process AnimBlueprint; used when assigned as a skeletal mesh PostProcessAnimBlueprint (graph comment says it is an editor/post-process tool).',
    '/ALS/ALSExtras/Editor/B_Als_SkeletonAssetActions':
        'AssetActionUtility invoked from the Content Browser context menu on a Skeleton; the ALS skeleton setup procedure.',
    '/ALS/ALS/Animations/Overlays/Rifle/A_Als_Rifle_Run': 'Animation input; available for rifle overlay variants.',
    '/ALS/ALS/Animations/Overlays/Rifle/A_Als_Rifle_Sprint': 'Animation input; available for rifle overlay variants.',
    '/ALS/ALS/Animations/Overlays/Rifle/A_Als_Rifle_Sprint_Impulse': 'Animation input; available for rifle overlay variants.',
    '/ALS/ALSExtras/Environment/Meshes/SM_Als_Floor_2x2': 'Level-building art input.',
    '/ALS/ALSExtras/Environment/Meshes/SM_Als_Fountain_02': 'Level-building art input.',
}

PROPOSED_EXCLUSIONS = {
    '/ALS/ALS/Character/AnimationInstances/AB_Als_View': (
        'ObjectRedirector to AB_Als_Head left by a rename. It has no asset content; it only resolves references saved before the '
        'rename. No C++ path, config entry or CoreRedirect names it (grep of Source/ and Config/ on the pin). A target built '
        'from the spec contains no such stale references. If kept, it is reproducible by creating a redirector with '
        'AssetTools rename; that is the fallback if the user rejects this exclusion.'),
}

# Inputs that the user should confirm as "necessary art/audio" rather than RECONSTRUCT (none open).
CONFIRM_AS_INPUT = {}

# Scope decisions the user made (recorded on the items they apply to).
USER_SCOPE_DECISIONS = {
    'metasound': '2026-10-02: authored MetaSound graphs are not allowed inputs; raw audio (SoundWave) may be. MetaSound '
                 'graphs, parameters and bindings are reconstructed from the specification (bridge.metasound).',
    'sound_attenuation': '2026-10-02 (with the MetaSound decision): only raw audio is an audio input; the attenuation '
                         'settings asset is authored data and is reconstructed.',
    'landscape': '2026-10-02: raw landscape height samples may be declared as input data (inputs/extracted-inputs.json: '
                 'origin, dimensions, precision, coordinate/scale interpretation, hash). The Landscape objects and '
                 'configuration are reconstructed; no source Landscape asset or level package is copied. Weightmaps and '
                 'other landscape data are audited separately (.claude/skills/als-reconstruct/references/landscape-audit.md).',
}


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def primary_class(classes):
    engine = [c for c in classes if not c.endswith('_C') and c not in ('MetaData', 'BlueprintGeneratedClass',
                                                                        'AnimBlueprintGeneratedClass',
                                                                        'WidgetBlueprintGeneratedClass',
                                                                        'ControlRigBlueprintGeneratedClass',
                                                                        'RigVMMemoryStorageGeneratorClass',
                                                                        'RigVMMemory_Literal', 'RigVMMemory_Work')]
    for c in PRIMARY_ORDER:
        if c in engine:
            return c
    return engine[0] if engine else (classes[0] if classes else '?')


def subsystem_of(pkg, category):
    p = pkg.lower()
    if '/alscamera/' in p:
        return 'camera'
    if '/alsextras/levels/' in p or '__external' in p:
        return 'levels'
    if '/alsextras/ai/' in p:
        return 'ai'
    if '/alsextras/ui/' in p or 'imc_als_ui' in p:
        return 'ui'
    if '/alsextras/editor/' in p or '/als/editor/' in p:
        return 'editor'
    if '/alsextras/' in p:
        return 'extras'
    if '/overlays/' in p or '/overlayobjects/' in p or 'ali_overlay' in p:
        return 'overlay'
    if '/actions/mantle/' in p or '/data/mantling/' in p or 'ms_als_high' in p or 'ms_als_low' in p:
        return 'mantling'
    if '/actions/roll/' in p:
        return 'rolling'
    if '/actions/getup/' in p or 'ragdoll' in p or 'flail' in p:
        return 'ragdoll'
    if '/audio/' in p or '/footstep' in p or 'fes_als' in p:
        return 'footsteps'
    if category in ('skeleton', 'skeletal_mesh', 'physics_asset', 'material', 'material_instance', 'texture', 'static_mesh'):
        return 'character_assets'
    if '/data/input/' in p:
        return 'input'
    if category == 'control_rig':
        return 'control_rig'
    return 'locomotion'


def target_path(pkg, disposition):
    if disposition != 'RECONSTRUCT':
        return pkg
    assert pkg.startswith('/ALS/'), pkg
    return TARGET_ROOT + pkg[len('/ALS'):]


def main():
    index = json.load(open(os.path.join(DUMP, '_index.json'), encoding='utf-8'))
    deps = json.load(open(os.path.join(REPORTS, 'deps.json'), encoding='utf-8'))
    decisions_path = os.path.join(OUT_DIR, 'exclusion-decisions.json')
    decisions = json.load(open(decisions_path, encoding='utf-8')) if os.path.exists(decisions_path) else {}
    commit = subprocess.check_output(['git', '-C', SOURCE, 'rev-parse', 'HEAD'], text=True).strip()
    uplugin = json.load(open(os.path.join(SOURCE, 'ALS.uplugin'), encoding='utf-8-sig'))

    items = []
    level_of_external = {}
    for entry in index:
        f = entry['file']
        pkg = entry['package']
        classes = entry.get('classes') or []
        is_external = '/__ExternalActors__/' in f or '/__ExternalObjects__/' in f
        path_on_disk = os.path.join(SOURCE, f)
        rec = {
            'source_path': pkg,
            'file': f,
            'sha256': sha256(path_on_disk),
            'classes': classes,
        }
        if is_external:
            # Content/__ExternalActors__/ALSExtras/Levels/L_Als_Playground/<hash>/... belongs to that level.
            parts = f.split('/')
            level = '/ALS/' + '/'.join(parts[2:parts.index('Levels') + 2])
            level_of_external[pkg] = level
            s = json.load(open(os.path.join(DUMP, entry['dump']), encoding='utf-8'))
            actor_classes = sorted({e['class'] for e in s['exports'] if e['class'] not in ('MetaData',)})
            rec.update({
                'primary_class': 'ExternalActorOrObject',
                'category': 'level_external_package',
                'disposition': 'RECONSTRUCT',
                'method': 'bridge.level (actor placement recipe inside the owning level)',
                'stage': 'S16',
                'owning_level': level,
                'contained_classes': actor_classes,
                'target_path': TARGET_ROOT + level[len('/ALS'):],
            })
            # The object the package holds (an actor, or an actor folder): what the owning level's recipe must contain.
            top = [e for e in s['exports'] if (e.get('outer') or '').endswith('PersistentLevel')]
            if top:
                obj = {'name': top[0]['name'], 'class': top[0]['class']}
                label = ((top[0].get('props') or {}).get('FolderLabel'))
                if label:
                    obj['folder_label'] = str(label)
                rec['external_object'] = obj
            if 'Landscape' in actor_classes:
                rec['notes'] = ('Landscape: the height samples are a declared data input; the landscape actor, its edit '
                                'layer, components and settings are rebuilt (bridge.level landscape import).')
                rec['scope_decision'] = USER_SCOPE_DECISIONS['landscape']
        else:
            pc = primary_class(classes)
            cat, disp, method, stage = CLASS_RULES.get(pc, ('unclassified', 'RECONSTRUCT', 'UNASSIGNED', None))
            if pkg in STAGE_OVERRIDES:
                stage = STAGE_OVERRIDES[pkg]
            rec.update({'primary_class': pc, 'category': cat, 'disposition': disp, 'method': method, 'stage': stage,
                        'target_path': target_path(pkg, disp)})
            if cat in CONFIRM_AS_INPUT:
                rec['needs_user_decision'] = True
                rec['notes'] = CONFIRM_AS_INPUT[cat]
            if cat in USER_SCOPE_DECISIONS:
                rec['scope_decision'] = USER_SCOPE_DECISIONS[cat]
            if pkg in PROPOSED_EXCLUSIONS:
                rec['disposition'] = 'EXCLUDED_WITH_EXPLICIT_REASON'
                rec['target_path'] = None
                status = decisions.get(pkg, {}).get('status', 'PROPOSED')
                rec['exclusion'] = {'reason': PROPOSED_EXCLUSIONS[pkg], 'status': status,
                                    'default': 'reconstructed (full scope) unless the user accepts the exclusion'}
                if status != 'ACCEPTED':
                    rec['disposition'] = 'RECONSTRUCT'
                    rec['method'] = 'bridge.redirector'
                    rec['stage'] = 'S10'
                    rec['target_path'] = target_path(pkg, 'RECONSTRUCT')
        rec['subsystem'] = subsystem_of(pkg, rec['category'])
        rec['hard_deps'] = deps['hard'].get(pkg, [])
        rec['soft_deps'] = deps['soft'].get(pkg, [])
        rec['static_referencers'] = len(deps['referenced_by'].get(pkg, [])) + len(deps['soft_referenced_by'].get(pkg, []))
        rec['script_modules'] = deps['modules_per_package'].get(pkg, [])
        if rec['static_referencers'] == 0 and not is_external:
            rec['dynamic_use'] = DYNAMIC_USE.get(pkg, 'ROOT or unreferenced: see notes' if rec['category'] != 'level' else
                                                 'Level: loaded by map travel / editor open, not by reference.')
        items.append(rec)

    # C++ (retained source) and plugin config.
    for root, _, files in os.walk(os.path.join(SOURCE, 'Source')):
        for fn in sorted(files):
            full = os.path.join(root, fn)
            rel = os.path.relpath(full, SOURCE).replace(os.sep, '/')
            module = rel.split('/')[1]
            items.append({
                'source_path': rel, 'file': rel, 'sha256': sha256(full), 'primary_class': 'cpp_source',
                'category': 'cpp', 'disposition': 'RECONSTRUCT', 'method': 'RETAINED_SOURCE (copied from the pin, built by UBT in the target)',
                'stage': 'S0', 'subsystem': 'cpp:' + module, 'target_path': 'Plugins/ALS/' + rel,
            })
    for rel in ['ALS.uplugin', 'Config/DefaultALS.ini', 'Config/Engine.ini', 'Config/Input.ini', 'Resources/Icon128.png']:
        full = os.path.join(SOURCE, rel)
        if os.path.exists(full):
            items.append({
                'source_path': rel, 'file': rel, 'sha256': sha256(full), 'primary_class': 'plugin_file',
                'category': 'config' if rel.endswith('.ini') else 'plugin_descriptor', 'disposition': 'RECONSTRUCT',
                'method': 'RETAINED_SOURCE', 'stage': 'S0', 'subsystem': 'config', 'target_path': 'Plugins/ALS/' + rel,
            })

    # Project-level configuration a playable target needs (not a source file of the plugin; derived from its content).
    items.append({
        'source_path': 'project-config', 'file': None, 'primary_class': 'project_config', 'category': 'project_config',
        'disposition': 'RECONSTRUCT', 'method': 'bridge.config / file write (procedures/bootstrap.md)', 'stage': 'S17',
        'subsystem': 'config', 'target_path': 'Config/DefaultEngine.ini, DefaultGame.ini, DefaultInput.ini',
        'notes': 'GameDefaultMap/EditorStartupMap = reconstructed L_Als_Playground; GlobalDefaultGameMode = reconstructed '
                 'B_Als_GameMode (L_Als_Playground WorldSettings override also reconstructed); Enhanced Input default classes '
                 'from the plugin Input.ini; ShowDebug exec bindings.',
    })

    counts = collections.Counter((i['disposition'], i['category']) for i in items)
    manifest = {
        'generated_by': 'tools/als-reconstruction/scripts/manifest/build_scope_manifest.py',
        'source': {'repository': 'https://github.com/Sixze/ALS-Refactored', 'commit': commit,
                   'plugin_version_name': uplugin.get('VersionName'), 'plugin_version': uplugin.get('Version'),
                   'plugin_engine_version': uplugin.get('EngineVersion'), 'checkout': SOURCE.replace('\\', '/')},
        'target_content_root': TARGET_ROOT,
        'path_rule': 'RECONSTRUCT: /ALS/<root>/X -> /Game/ALSR/<root>/X; ALLOWED_INPUT keeps /ALS/<root>/X (working copy)',
        'totals': {f'{d}|{c}': n for (d, c), n in sorted(counts.items())},
        'items': items,
    }
    os.makedirs(OUT_DIR, exist_ok=True)
    json.dump(manifest, open(os.path.join(OUT_DIR, 'scope-manifest.json'), 'w', encoding='utf-8', newline='\n'), indent=1)

    # Human summary.
    L = ['# Scope manifest (generated — do not edit)', '',
         f'Source `{commit}` (ALS {uplugin.get("VersionName")}), {len(items)} items. Regenerate with '
         '`py -3 tools/als-reconstruction/scripts/manifest/build_scope_manifest.py`.', '',
         '| Disposition | Category | Count |', '|---|---|---|']
    for (d, c), n in sorted(counts.items()):
        L.append(f'| {d} | {c} | {n} |')
    L += ['', '## Proposed exclusions (need user approval)', '']
    for i in items:
        if i['disposition'] == 'EXCLUDED_WITH_EXPLICIT_REASON':
            L.append(f'- `{i["source_path"]}` — status **{i["exclusion"]["status"]}** — {i["exclusion"]["reason"]}')
    L += ['', '## Items needing a user decision', '']
    seen = set()
    for i in items:
        if i.get('needs_user_decision'):
            key = (i['category'], i.get('notes'))
            if key in seen and i['category'] == 'level_external_package':
                continue
            seen.add(key)
            L.append(f'- `{i["source_path"]}` ({i["category"]}): {i.get("notes")}')
    L += ['', '## No static referencer — kept in scope because of dynamic use', '']
    for i in items:
        if 'dynamic_use' in i and i['disposition'] != 'EXCLUDED_WITH_EXPLICIT_REASON':
            L.append(f'- `{i["source_path"]}` ({i["disposition"]}): {i["dynamic_use"]}')
    open(os.path.join(OUT_DIR, 'scope-manifest.md'), 'w', encoding='utf-8', newline='\n').write('\n'.join(L) + '\n')
    print(json.dumps(manifest['totals'], indent=1))


if __name__ == '__main__':
    main()
