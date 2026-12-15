"""Normalize raw reference exports (evidence) into reconstruction recipes (spec).

Usage: py -3 normalize_recipes.py [raw_dir] [--only substring]

Raw evidence:  D:/ALSRecon/evidence/reference/raw/<pkg>.json   (ALSBridgeGraphToolset.ExportAssets on the Reference project)
Recipes:       tools/als-reconstruction/spec/recipes/<source path without /ALS/>.json
Mapping:       tools/als-reconstruction/spec/mapping.json

Rules (each one is data handling, not judgement):
- RECONSTRUCT package paths are rewritten /ALS/<root>/X -> /Game/ALSR/<root>/X everywhere (exact package match followed by a
  delimiter). ALLOWED_INPUT paths are left unchanged (inputs keep their package paths in a target).
- Layout, GUIDs and values the engine recomputes are dropped (lists below). Nothing else is dropped.
- Inputs get "apply" recipes that hold only ALS metadata (skeleton setup; sequence curves, notifies, tracks, markers,
  modifiers, ALS settings). Data an attached animation modifier regenerates (FootSyncMarkers -> sync markers and its notify
  track; CalculateRotationYawSpeed -> RotationYawSpeed curve) is moved to "expected_modifier_output": the pipeline applies
  the reconstructed modifier and compares its output with these values.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from semantic_diff import canonical  # noqa: E402
import normalize_levels  # noqa: E402
import normalize_metasound  # noqa: E402

PKG =os.path.normpath(os.path.join(HERE, '..', '..'))
SPEC = os.path.join(PKG, 'spec')
RECIPES = os.path.join(SPEC, 'recipes')
# The Reference editor's compiler messages per Blueprint (reference_compile.py). Each Blueprint recipe carries them as
# "expected_compile_messages"; a target compile must produce exactly these (pipeline.py).
COMPILE_MESSAGES = os.environ.get('ALSR_COMPILE_MESSAGES', 'D:/ALSRecon/evidence/reference/compile_messages.json')
# Data extracted from RECONSTRUCT evidence that a builder needs as an input file (landscape heights). Proposed inputs:
# listed in inputs/extracted-inputs.json, installed into <project>/ALSRInputs by bootstrap_project.py.
EXTRACTED = os.environ.get('ALSR_EXTRACTED', 'D:/ALSRecon/inputs/extracted')
# Post-load level exports (export_reference.py --postload-levels): the reference side of the construction-output comparison.
POSTLOAD = os.environ.get('ALSR_POSTLOAD', 'D:/ALSRecon/evidence/reference/raw_postload')

DROP_BLUEPRINT_PROPS = {'Extensions', 'bLegacyNeedToPurgeSkelRefs'}
DROP_NODE_PROPS = {'CachedRotation'}
# Values the engine derives from other data (triangulation, branching point tables, frame rates). They are not
# imported: the builder makes the engine derive them. They are kept in the recipe's "derived" section and compared,
# because a derivation that did not run in the target is a real defect (blend spaces built without triangulation
# evaluate no samples: wrong pose, no curves) that dropping the value would hide.
DERIVED_ASSET_PROPS = {
    'AnimMontage': {'BranchingPointMarkers', 'BranchingPointStateNotifyIndices', 'CommonTargetFrameRate', 'TimeStretchCurve'},
    'BlendSpace': {'BlendSpaceData', 'AnimLength', 'SampleIndexWithMarkers', 'GridSamples'},
    'BlendSpace1D': {'BlendSpaceData', 'AnimLength', 'SampleIndexWithMarkers', 'GridSamples'},
}
# Not compared, each with its reason: RawCurveData is the deprecated pre-data-model curve copy (stale in old assets; the
# runtime reads the data model), DataModelInterface references the asset's own model object, and the '*' entries are
# editor bookkeeping.
DROP_ASSET_PROPS = {
    'AnimMontage': {'RawCurveData', 'DataModelInterface'},
    '*': {'ThumbnailInfo', 'AssetImportData', 'PackageMetaData'},
}
DROP_REASONS = {
    'RawCurveData': 'deprecated pre-data-model curve copy; the runtime reads the data model',
    'DataModelInterface': "reference to the asset's own data model object",
    'ThumbnailInfo': 'editor thumbnail', 'AssetImportData': 'import bookkeeping (source file paths)',
    'PackageMetaData': 'editor package metadata',
}
# ALS metadata kept on input sequences (everything else on an input is the input itself).
SEQUENCE_KEEP = {'AnimNotifyTracks', 'Notifies', 'AuthoredSyncMarkers', 'RateScale', 'bLoop', 'bEnableRootMotion',
                 'RootMotionRootLock', 'bForceRootLock', 'bUseNormalizedRootMotionScale', 'AdditiveAnimType', 'RefPoseType',
                 'RefPoseSeq', 'RefFrameIndex', 'Interpolation', 'AssetUserData'}
PROPS_FIRST = ['Skeleton', 'SlotAnimTracks', 'CompositeSections', 'SequenceLength']
PROPS_LAST = ['AnimNotifyTracks', 'Notifies']
SKELETON_KEEP = {'VirtualBones', 'SlotGroups', 'BoneTree'}
MODIFIER_OUTPUTS = {
    'B_Als_AnimationModifier_FootSyncMarkers_C': {'sync_markers': True, 'notify_track': 'FootSyncMarkers'},
    'AlsAnimationModifier_CalculateRotationYawSpeed': {'curves': ['RotationYawSpeed']},
}
ZERO_GUID_RE = re.compile(r',?PinSubCategoryMemberReference=\(MemberGuid=0{32}\)|,?PinValueType=\(\)')
MEMBER_GUID_RE = re.compile(r',?MemberGuid=[0-9A-Fa-f]{32}')


def build_path_regex(scope):
    mapping = {}
    for item in scope['items']:
        if item['disposition'] == 'RECONSTRUCT' and item['source_path'].startswith('/ALS/') and item['category'] != 'level_external_package':
            mapping[item['source_path']] = item['target_path']
    alts = sorted(mapping, key=len, reverse=True)
    rx = re.compile(r'(?<![\w/])(' + '|'.join(re.escape(a) for a in alts) + r')(?=[.:\'"\s,)]|$)')
    return mapping, rx


def prune_exact(obj):
    """An exact-float companion "<Key>@exact" lives and dies with its value "<Key>": drop companions whose value was
    dropped by a rule above (they would otherwise refine a value the recipe no longer sets)."""
    if isinstance(obj, dict):
        for k in [k for k in obj if isinstance(k, str) and k.endswith('@exact') and k[:-6] not in obj]:
            del obj[k]
        for v in obj.values():
            prune_exact(v)
    elif isinstance(obj, list):
        for v in obj:
            prune_exact(v)
    return obj


class Normalizer:
    def __init__(self, scope):
        self.extracted = []
        self.scope = scope
        self.by_source = {i['source_path']: i for i in scope['items']}
        self.mapping, self.rx = build_path_regex(scope)
        self.compile_messages = {}
        if os.path.exists(COMPILE_MESSAGES):
            with open(COMPILE_MESSAGES, encoding='utf-8') as f:
                self.compile_messages = json.load(f).get('messages') or {}

    def text(self, s):
        if not isinstance(s, str):
            return s
        s = self.rx.sub(lambda m: self.mapping[m.group(1)], s)
        return canonical(s)

    def walk(self, obj):
        if isinstance(obj, dict):
            return {k: self.walk(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [self.walk(v) for v in obj]
        return self.text(obj)

    def drop_orphan_nodes(self, graph):
        """Blueprint graphs only: nodes the graph owns but does not list in Nodes are leftovers of past edits (the
        compiler and the editor never see them). Recorded in the recipe as evidence, not rebuilt."""
        orphans = graph.pop('sub_nodes', None)
        if orphans:
            graph['orphan_nodes_not_rebuilt'] = [f"{n['id']} ({n['class'].split('.')[-1]})" for n in orphans]
        for n in graph.get('nodes') or []:
            for g in (n.get('graphs') or []) + (n.get('inner_graphs') or []):
                self.drop_orphan_nodes(g)

    def clean_node(self, node):
        props = node.get('props') or {}
        for k in DROP_NODE_PROPS:
            props.pop(k, None)
        for pin in node.get('pins') or []:
            pin.pop('autogenerated_default', None)
        for g in (node.get('graphs') or []) + (node.get('inner_graphs') or []):
            self.clean_graph(g)
        return node

    def clean_graph(self, graph):
        for n in (graph.get('nodes') or []) + (graph.get('sub_nodes') or []):
            self.clean_node(n)

    GETTER_RE = re.compile(r"^(asset\.get_controller_by_name\('[^']*'\)\.add_variable_node(?:_from_object_path)?\('[^']*', '[^']*', (?:'[^']*'|None), True, )'.*?'(, unreal\.Vector2D\([^)]*\), '[^']*'\))$")

    BIND_RE = re.compile(r"^asset\.get_controller_by_name\('([^']*)'\)\.bind_pin_to_variable\('([^']*)', '([^']*)'\)$")

    def rigvm_commands(self, commands, model):
        """Make UE's generated RigVM command list replay with the source node names.

        1. Getter variable nodes read the variable; their pin default is not used. ALS's CR_Als carries stale default
           text there (struct members renamed before 4.18) that 5.8 cannot parse, so getters are replayed without it.
        2. bind_pin_to_variable creates an auto-named variable node in 5.8 (VariableNode_1, ...), which can take a name
           a later command expects for a different node. Each binding is rewritten as the explicit node the reference
           model holds (same name, variable, type) plus the link it feeds.
        """
        graphs = {g['name']: g for g in (model or {}).get('graphs', [])}
        out = []
        for c in commands:
            m = self.GETTER_RE.match(c)
            if m:
                out.append(m.group(1) + "''" + m.group(2))
                continue
            b = self.BIND_RE.match(c)
            if b:
                graph_name, pin_path, variable = b.groups()
                g = graphs.get(graph_name) or {}
                source = None
                for link in g.get('links', []):
                    src, _, dst = link.partition(' -> ')
                    if dst == pin_path and src.endswith('.Value'):
                        node = next((n for n in g['nodes'] if n['name'] == src[:-len('.Value')] and n.get('variable') == variable), None)
                        if node:
                            source = (node, src)
                            break
                if not source:
                    out.append(c)  # no model evidence: keep UE's command as written
                    continue
                node, src = source
                value = next((p for p in node['pins'] if p['path'] == node['name'] + '.Value'), {})
                ctl = f"asset.get_controller_by_name('{graph_name}')"
                if value.get('cpp_type_object'):
                    out.append(f"{ctl}.add_variable_node_from_object_path('{variable}', '{value['cpp_type']}', '{value['cpp_type_object']}', True, '', unreal.Vector2D(0.0, 0.0), '{node['name']}')")
                else:
                    out.append(f"{ctl}.add_variable_node('{variable}', '{value.get('cpp_type', '')}', None, True, '', unreal.Vector2D(0.0, 0.0), '{node['name']}')")
                out.append(f"{ctl}.add_link('{src}', '{pin_path}')")
                continue
            out.append(c)
        # Bindings create auto-named injected nodes; run each graph's bindings after its other commands so the auto
        # names cannot take a name a later explicit command uses. (Injected nodes are identified by their binding.)
        binds = [c for c in out if self.BIND_RE.match(c)]
        rest = [c for c in out if not self.BIND_RE.match(c)]
        tail = rest.pop() if rest and rest[-1].startswith('asset.set_auto_vm_recompile') else None
        return rest + binds + ([tail] if tail else [])

    def blueprint(self, raw):
        r = self.walk(raw)
        if 'rigvm_python' in r:
            r['rigvm_python'] = self.rigvm_commands(r['rigvm_python'], r.get('rigvm_model'))
        for k in DROP_BLUEPRINT_PROPS:
            r.get('props', {}).pop(k, None)
        for g in r.get('graphs') or []:
            self.clean_graph(g)
            self.drop_orphan_nodes(g)
        for i in r.get('interfaces') or []:
            for g in i.get('graphs') or []:
                self.clean_graph(g)
                self.drop_orphan_nodes(g)
        return r

    @staticmethod
    def ordered(props):
        # Import order matters: notify links are resolved against the montage's segments and length when imported.
        first = [k for k in PROPS_FIRST if k in props]
        last = [k for k in PROPS_LAST if k in props]
        middle = [k for k in props if k not in first and k not in last]
        return {k: props[k] for k in first + middle + last}

    def generic(self, raw, cls_short):
        r = self.walk(raw)
        drop = DROP_ASSET_PROPS.get(cls_short, set()) | DROP_ASSET_PROPS['*']
        derived_names = DERIVED_ASSET_PROPS.get(cls_short, set())
        derived = {}
        for name in sorted(drop):
            # Recorded so the strict comparison (values the target holds beyond the recipe) skips exactly these.
            r.setdefault('not_compared', {})[name] = DROP_REASONS.get(name, 'editor bookkeeping')
        for k in list(r.get('props', {})):
            if k.split('@')[0] in drop:
                r['props'].pop(k)
            elif k.split('@')[0] in derived_names:
                derived[k] = r['props'].pop(k)
        if derived_names:
            # Present even when empty: an empty section still states that these values are compared.
            r['derived'] = {'compared': sorted(derived_names), 'props': derived}
        r['props'] = self.ordered(r.get('props', {}))
        r['subobjects'] = [s for s in r.get('subobjects') or [] if not any(x in s['class'] for x in ('ImportData', 'ThumbnailInfo'))]
        for g in r.get('graphs') or []:
            self.clean_graph(g)
        return r

    def metasound(self, raw, cls_short):
        """MetaSound source / patch: the document becomes the "metasound" section (builder input + canonical compare
        form, normalize_metasound.py); the asset's own values stay props. Paths are mapped first (walk), so references
        to reconstructed MetaSounds point at their targets."""
        r = self.generic(raw, cls_short)
        key, doc = normalize_metasound.document(r.get('props'))
        if doc is None:
            raise SystemExit(f"{raw['asset']['package']}: MetaSound export without a document")
        r['props'].pop(key)
        r['metasound'] = normalize_metasound.recipe_section(doc)
        r['metasound']['compare'] = normalize_metasound.canonical(doc)
        r['subobjects'] = []
        r.setdefault('not_compared', {}).update(normalize_metasound.NOT_COMPARED)
        return r

    def skeleton_apply(self, raw):
        r = self.walk(raw)
        r['mode'] = 'apply'
        r['props'] = {k: v for k, v in r.get('props', {}).items() if k.split('@')[0] in SKELETON_KEEP}
        keep_sub = ('AnimCurveMetaData', 'BlendProfile', 'SkeletalMeshSocket')
        r['subobjects'] = [s for s in r.get('subobjects') or [] if s['class'].split('.')[-1] in keep_sub]
        return r

    def sequence_apply(self, raw):
        r = self.walk(raw)
        r['mode'] = 'apply'
        props = {k: v for k, v in r.get('props', {}).items() if k.split('@')[0] in SEQUENCE_KEEP}
        subs = [s for s in r.get('subobjects') or [] if not any(x in s['class'] for x in ('ImportData', 'ThumbnailInfo'))]
        expected = {}
        modifiers = []
        for s in subs:
            if s['class'].endswith('AnimationModifiersAssetUserData'):
                # AnimationModifierInstances lists the configured modifiers. The other nested objects are the engine's
                # "applied" snapshots (AppliedModifiers values); they are recreated by applying, not by the recipe.
                listed = set(re.findall(r":AnimationModifiersAssetUserData_\d+\.([A-Za-z0-9_]+)'", (s.get('props') or {}).get('AnimationModifierInstances', '')))
                applied = set(re.findall(r'"[^"]*:AnimationModifiersAssetUserData_\d+\.([A-Za-z0-9_]+)"', (s.get('props') or {}).get('AppliedModifiers', '')))
                s['subobjects'] = [dict(m, applied=m['name'] in applied) for m in s.get('subobjects') or [] if m['name'] in listed]
                s['props'] = {}
                for m in s['subobjects']:
                    modifiers.append(m['class'].split('.')[-1])
        for mod in modifiers:
            out = MODIFIER_OUTPUTS.get(mod)
            if not out:
                continue
            if out.get('sync_markers') and 'AuthoredSyncMarkers' in props:
                expected['sync_markers'] = props.pop('AuthoredSyncMarkers')
                if 'AuthoredSyncMarkers@exact' in props:
                    expected['sync_markers_exact'] = props.pop('AuthoredSyncMarkers@exact')
            track = out.get('notify_track')
            if track and 'AnimNotifyTracks' in props:
                tracks = props['AnimNotifyTracks']
                marker = f'(TrackName="{track}",'
                if marker in tracks:
                    parts = re.findall(r'\(TrackName="[^"]*",TrackColor=\([^)]*\)\)', tracks)
                    if parts and marker in parts[-1]:
                        props['AnimNotifyTracks'] = '(' + ','.join(parts[:-1]) + ')'
                        expected['notify_track'] = track
                    else:
                        expected['notify_track_not_last'] = track
            for curve in out.get('curves', []):
                ad = r.get('animation_data') or {}
                keep, moved = [], []
                for c in ad.get('float_curves', []):
                    (moved if c['name'] == curve else keep).append(c)
                if moved:
                    ad['float_curves'] = keep
                    expected.setdefault('curves', []).extend(moved)
        r['props'] = self.ordered(props)
        r['subobjects'] = subs
        if expected:
            r['expected_modifier_output'] = expected
        ad = r.get('animation_data') or {}
        r['animation_data'] = {'float_curves': ad.get('float_curves', []), 'transform_curves': ad.get('transform_curves', []),
                               'input_info': {k: ad.get(k) for k in ('frame_rate', 'number_of_keys', 'play_length', 'bone_tracks')}}
        return r

    def normalize(self, raw):
        src_pkg = raw['asset']['package']
        item = self.by_source.get(src_pkg)
        if not item:
            return None, 'not in scope manifest'
        cls = raw['asset']['class'].split('.')[-1]
        if item['disposition'] == 'RECONSTRUCT' and 'level' in raw:
            post_file = os.path.join(POSTLOAD, src_pkg.lstrip('/').replace('/', '__') + '.json')
            if not os.path.exists(post_file):
                raise SystemExit(f'{src_pkg}: no post-load export at {post_file}; run export_reference.py --postload-levels')
            postload = json.load(open(post_file, encoding='utf-8'))
            rec, extracted = normalize_levels.level(self, raw, EXTRACTED, postload)
            self.extracted += extracted
        elif item['disposition'] == 'RECONSTRUCT' and item['category'] == 'metasound':
            rec = self.metasound(raw, cls)
            rec['mode'] = 'create'
        elif item['disposition'] == 'RECONSTRUCT':
            rec = self.blueprint(raw) if 'create' in raw else self.generic(raw, cls)
            rec['mode'] = 'create'
        elif item['category'] == 'skeleton':
            rec = self.skeleton_apply(raw)
        elif item['category'] == 'anim_sequence':
            rec = self.sequence_apply(raw)
        else:
            return None, 'input without ALS metadata recipe'
        rec['source'] = {'package': src_pkg, 'disposition': item['disposition'], 'category': item['category'],
                         'stage': item.get('stage'), 'subsystem': item.get('subsystem')}
        if src_pkg in self.compile_messages and self.compile_messages[src_pkg] is not None:
            rec['expected_compile_messages'] = [self.text(m) for m in self.compile_messages[src_pkg]]
        return prune_exact(rec), None


def main():
    argv = sys.argv[1:]
    if '--only' in argv:  # the option's value is not a positional argument
        del argv[argv.index('--only') + 1]
    args = [a for a in argv if not a.startswith('--')]
    raw_dir = args[0] if args else 'D:/ALSRecon/evidence/reference/raw'
    only = sys.argv[sys.argv.index('--only') + 1] if '--only' in sys.argv else None
    scope = json.load(open(os.path.join(PKG, 'manifest', 'scope-manifest.json'), encoding='utf-8'))
    norm = Normalizer(scope)
    mapping = []
    skipped = {}
    for fn in sorted(os.listdir(raw_dir)):
        if not fn.endswith('.json') or fn.startswith('_') or (only and only not in fn):
            continue
        raw = json.load(open(os.path.join(raw_dir, fn), encoding='utf-8'))
        if 'asset' not in raw:
            continue
        rec, why = norm.normalize(raw)
        src = raw['asset']['package']
        if rec is None:
            skipped[src] = why
            continue
        rel = src[len('/ALS/'):] + '.json'
        out = os.path.join(RECIPES, *rel.split('/'))
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, 'w', encoding='utf-8', newline='\n') as f:
            json.dump(rec, f, indent=1, ensure_ascii=False)
        mapping.append({'source': src, 'target': rec['asset']['path'].split('.')[0], 'recipe': 'spec/recipes/' + rel,
                        'mode': rec['mode'], 'class': rec['asset']['class'], 'stage': rec['source']['stage'],
                        'subsystem': rec['source']['subsystem']})
    if norm.extracted:
        path = os.path.join(PKG, 'inputs', 'extracted-inputs.json')
        known = {e['file']: e for e in (json.load(open(path, encoding='utf-8'))['inputs'] if os.path.exists(path) else [])}
        for e in norm.extracted:
            known[e['file']] = dict(e, status='DECLARED - user decision 2026-10-02: raw landscape height samples may be '
                                              'declared as input data; weightmaps and other landscape data are not part '
                                              'of this input (audited separately)')
        json.dump({'generated_by': 'scripts/pipeline/normalize_recipes.py', 'root': EXTRACTED,
                   'rule': 'Raw data samples extracted from pinned RECONSTRUCT evidence that a builder imports as a file '
                           '(declared input data, not an engine asset); the asset that uses it is rebuilt by the pipeline.', 'inputs': sorted(known.values(), key=lambda e: e['file'])},
                  open(path, 'w', encoding='utf-8', newline='\n'), indent=1)
    if not only:
        json.dump({'generated_by': 'scripts/pipeline/normalize_recipes.py', 'raw_evidence': raw_dir, 'items': mapping,
                   'no_recipe': skipped}, open(os.path.join(SPEC, 'mapping.json'), 'w', encoding='utf-8', newline='\n'), indent=1)
    print(len(mapping), 'recipes;', len(skipped), 'without recipe')


if __name__ == '__main__':
    main()
