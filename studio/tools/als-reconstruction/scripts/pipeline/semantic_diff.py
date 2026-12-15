"""Semantic comparison of an ALSR recipe (expected) with an ALSR export of the built asset (actual).

Compares structure and behaviour-relevant data, not bytes or layout:
- graphs matched by (role, name); nested graphs by (class, name) in node order
- nodes matched by id; class must match; node sets must be equal (extra or missing nodes are differences)
- props: every prop in the recipe must equal the export (UE text, normalized); with --strict also the reverse
- pins: links compared as sets; default/default_object/default_text compared when the recipe states them
- transitions: endpoints and state names; variables: name + type_text; interfaces: class set
Layout (positions), titles, GUIDs and editor bookkeeping are never compared.

Usage: py -3 semantic_diff.py <recipe.json> <export.json> [--strict] [--out report.json]
Exit code 0 = no difference, 1 = differences (listed), 2 = usage error. It reports; it does not repair.
"""
import json
import re
import sys

IGNORED_NODE_KEYS = {'title', 'comment', 'user_pins_order'}
IGNORED_PROPS = {'NodeComment', 'Binding', 'ShowPinForProperties_Layout', 'Extensions', 'bLegacyNeedToPurgeSkelRefs',
                 # Editor UI only: comment box colour, cached node title text.
                 'CommentColor', 'CachedTitle', 'CachedNodeTitle',
                 # Control Rig: registry/bookkeeping rebuilt by UE from the model; asset variant GUID identifies the asset.
                 'FunctionReferenceNodeData', 'AssetVariant', 'ReferencedObjectPathsStored'}
# Deviation D-7: values UE 5.8 writes on its own when it saves or compiles, whatever the content. The pinned assets
# predate them (the reference holds no value), so a 5.8-saved target always holds one. They are not skipped: when the
# reference holds no value, the target's value must be exactly the one the engine rule derives (engine_stamp_issue).
ENGINE_STAMPS = {
    'LastAuthority': 'USplineComponent::Serialize writes ShouldUseSplineCurves() ? SplineCurves : Spline on every save '
                     '(SplineComponent.cpp:508); 5.8.3 defaults SplineComponent.UseSplineCurves=1 (:45), so the value '
                     'must be SplineCurves',
    'PropertyIDs': 'the 5.8 struct compiler adds one (ID=VarGuid, Name=VarName) entry per member '
                   '(UserDefinedStructureCompilerUtils.cpp:328), so the table must equal the members the recipe lists',
}
SPLINE_SAVE_AUTHORITY = 'SplineCurves'
ACCEPTED_FILE = __import__('os').path.join(__import__('os').path.dirname(__import__('os').path.abspath(__file__)), '..', '..', 'spec', 'accepted-deviations.json')


def accepted_exceptions(path=None):
    """Accepted deviations (spec/accepted-deviations.json): {(package, where, field): entry}. Each applies to exactly that
    asset, object and field (user decision 2026-10-03: narrow, field-specific exceptions, never a field category)."""
    try:
        data = json.load(open(path or ACCEPTED_FILE, encoding='utf-8'))
    except OSError:
        return {}
    return {(e['package'], e['where'], e['field']): e for e in data.get('exceptions') or [] if 'where' in e}


ACCEPTED = accepted_exceptions()
PROPERTY_ID_RE = re.compile(r'\(ID=([0-9A-Fa-f]{32}),Name="([^"]*)"\)')
VAR_DESC_RE = re.compile(r'VarName="([^"]*)",VarGuid=([0-9A-Fa-f]{32})')


def engine_stamp_issue(name, value, struct_members):
    """None when an engine-written value the reference does not hold equals what the engine derives, else the reason.
    struct_members: {(VarGuid, VarName)} of the user-defined struct being compared (None outside one)."""
    if name == 'LastAuthority':
        return None if value == SPLINE_SAVE_AUTHORITY else f'expected {SPLINE_SAVE_AUTHORITY} (5.8.3 save rule)'
    if name == 'PropertyIDs':
        if struct_members is None:
            return 'PropertyIDs outside a user-defined struct recipe'
        ids = {(g.upper(), n) for g, n in PROPERTY_ID_RE.findall(value or '')}
        return None if ids == struct_members else f'expected the recipe members {sorted(struct_members)}'
    return f'no rule for engine stamp {name}'
GUID_RE = re.compile(r'(MemberGuid|VarGuid|NodeGuid|PinId|SharedRulesGuid|SharedCrossfadeGuid|GraphGuid)=[0-9A-Fa-f]{32}')


def canonical(s):
    """Import-safe canonical UE text, shared by the normalizer and the diff: drops member GUIDs (assigned on creation;
    names identify members) and empty pin-type fields that UE writes or omits depending on the code path."""
    s = re.sub(r',?MemberGuid=[0-9A-Fa-f]{32}', '', s)
    s = re.sub(r',?PinSubCategoryMemberReference=\(\)', '', s)
    s = re.sub(r',?PinValueType=\(\)', '', s)
    return s.replace('(,', '(')


NSLOCTEXT_RE = re.compile(r'NSLOCTEXT\("\[[0-9A-Fa-f]{32}\]", "[0-9A-Fa-f]{32}", ')


DERIVED_EXACT_PATHS = ('.ReparamTable.',)


def exact_leaves(encoded):
    """'path=bits;path=bits' -> {path: bits}, without leaves the engine derives from other data."""
    out = {}
    for part in (encoded or '').split(';'):
        if '=' in part:
            path, bits = part.rsplit('=', 1)
            if not any(d in path for d in DERIVED_EXACT_PATHS):
                out[path] = bits
    return out


def norm_text(v):
    if v is None:
        return None
    s = canonical(str(v))
    # Localized text is compared by its source string: UE regenerates the package localization namespace and the
    # text key GUIDs for every new package, so they identify the package, not the content.
    s = NSLOCTEXT_RE.sub('LOCTEXT(', s)
    s = GUID_RE.sub(r'\1=<guid>', s)
    s = re.sub(r'\s+', ' ', s).strip()
    return s


NUM_RE = re.compile(r'-?\d+\.\d+(?:[eE][-+]?\d+)?|-?\d+')
ZERO_FIELD_RE = re.compile(r'(?<=[(,])\w+=-?0\.0000\d*(?=[,)])')  # |v| < 1e-4 counts as the omitted default 0
TOLERANCE = 1e-5  # UE text export writes floats with 6 decimals (LexToString -> %f); see 10 §10.5


def strip_zero_fields(t):
    t = ZERO_FIELD_RE.sub('', t)
    while ',,' in t:
        t = t.replace(',,', ',')
    return t.replace('(,', '(').replace(',)', ')')


def close_text(a, b):
    """Equal as UE text, allowing float rounding: tiny values print as (-)0.000000 on one side and are omitted as
    default on the other, and 6-decimal rounding differs by < 1e-5."""
    if a == b:
        return True
    if a is None or b is None:
        return False
    a2, b2 = strip_zero_fields(a), strip_zero_fields(b)
    if NUM_RE.sub('#', a2) != NUM_RE.sub('#', b2):
        return False
    na, nb = NUM_RE.findall(a2), NUM_RE.findall(b2)
    return len(na) == len(nb) and all(abs(float(x) - float(y)) <= TOLERANCE * max(1.0, abs(float(x))) for x, y in zip(na, nb))


def track_names(text):
    return re.findall(r'TrackName="([^"]*)"', text or '')


class Diff:
    def __init__(self, strict):
        self.strict = strict
        self.items = []
        self.skip_extra = set()  # names the recipe records as not compared (with reasons) or compares as derived
        self.struct_members = None  # {(VarGuid, VarName)} when the recipe is a user-defined struct (D-7 PropertyIDs)
        self.package = None  # the recipe's asset package: accepted exceptions are keyed by it

    def add(self, where, what, expected=None, actual=None):
        self.items.append({'where': where, 'what': what, 'expected': expected, 'actual': actual})

    def props(self, where, exp, act):
        exp = {k: v for k, v in (exp or {}).items() if k.split('@')[0] not in IGNORED_PROPS}
        act = {k: v for k, v in (act or {}).items() if k.split('@')[0] not in IGNORED_PROPS}
        for k, v in exp.items():
            if k.endswith('@exact'):
                # Bit-exact float leaves the 6-decimal text cannot carry: equal or different, no tolerance. Leaves the
                # engine derives (a spline's reparameterisation table, rebuilt from its points) are not compared.
                if exact_leaves(act.get(k)) != exact_leaves(v):
                    self.add(where, f'prop {k[:-6]} exact float values differ', v, act.get(k))
                continue
            if k not in act:
                text = norm_text(v) or ''
                if re.fullmatch(r'-?0\.0+', text):
                    continue  # a rounded-to-zero float equals the omitted default
                if re.search(r'=-0\.0+(?=[,)])', text) and strip_zero_fields(text) == '()':
                    continue  # an all-zero struct exported only because -0.0 differs bitwise from the archetype's 0.0
                self.add(where, f'prop {k} missing (actual has default)', v, None)
            elif not close_text(norm_text(v), norm_text(act[k])):
                self.add(where, f'prop {k} differs', v, act[k])
        if self.strict:
            for k, v in act.items():
                if k not in exp and k in ENGINE_STAMPS:
                    entry = ACCEPTED.get((self.package, where, k))
                    if entry is None:
                        self.add(where, f'engine-written {k} is not covered by an accepted exception for this asset and object', None, v)
                        continue
                    issue = engine_stamp_issue(k, v, self.struct_members)
                    if issue:
                        self.add(where, f'engine-written {k} is not the derived value ({entry["id"]}): {issue}', None, v)
                elif k not in exp and k.split('@')[0] not in self.skip_extra and k.split('@')[0].split('[')[0] not in self.skip_extra:
                    self.add(where, f'prop {k} not in recipe', None, v)

    def pins(self, where, exp_pins, act_pins):
        act_by = {(p['name'], p['dir']): p for p in act_pins or []}
        for p in exp_pins or []:
            key = (p['name'], p.get('dir', 'in'))
            a = act_by.get(key)
            if a is None:
                self.add(where, f'pin {key} missing')
                continue
            if set(p.get('links', [])) != set(a.get('links', [])):
                self.add(where, f'pin {p["name"]} links differ', sorted(p.get('links', [])), sorted(a.get('links', [])))
            for field in ('default', 'default_object', 'default_text'):
                if field in p and norm_text(p[field]) != norm_text(a.get(field)):
                    self.add(where, f'pin {p["name"]} {field} differs', p[field], a.get(field))
            if 'type_text' in p and norm_text(p['type_text']) != norm_text(a.get('type_text')):
                # D-5: 5.8 types the self pin of a call to a native parent's function as object<Class>; older data says
                # "self". Same call target either way.
                self_equiv = p['name'] == 'self' and 'PinCategory="object"' in norm_text(p['type_text']) and 'PinCategory="object"' in norm_text(a.get('type_text') or '')
                if not self_equiv:
                    self.add(where, f'pin {p["name"]} type differs', p['type_text'], a.get('type_text'))
        if self.strict:
            exp_keys = {(p['name'], p.get('dir', 'in')) for p in exp_pins or []}
            for key, a in act_by.items():
                if key not in exp_keys and (a.get('links') or not a.get('hidden')):
                    self.add(where, f'pin {key} not in recipe', None, a.get('links'))

    def node(self, where, exp, act):
        if exp.get('class') != act.get('class'):
            self.add(where, 'class differs', exp.get('class'), act.get('class'))
            return
        self.props(where, exp.get('props'), act.get('props'))
        if exp.get('subobjects') is not None:
            act_sub = {s['name']: s for s in act.get('subobjects') or []}
            for s in exp['subobjects']:
                a = act_sub.get(s['name'])
                if a is None:
                    self.add(where, f'subobject {s["name"]} missing')
                else:
                    self.props(f'{where}/{s["name"]}', s.get('props'), a.get('props'))
        self.pins(where, exp.get('pins'), act.get('pins'))
        if 'state_name' in exp and exp['state_name'] != act.get('state_name'):
            self.add(where, 'state name differs', exp['state_name'], act.get('state_name'))
        if 'transition' in exp:
            et, at = exp['transition'], act.get('transition') or {}
            for k in ('from', 'to'):
                if et.get(k) != at.get(k):
                    self.add(where, f'transition {k} differs', et.get(k), at.get(k))
        for up in exp.get('user_pins') or []:
            match = [u for u in act.get('user_pins') or [] if u['name'] == up['name'] and u['dir'] == up['dir']]
            if not match:
                self.add(where, f'user pin {up["name"]} missing')
            elif 'type_text' in up and norm_text(up['type_text']) != norm_text(match[0].get('type_text')):
                self.add(where, f'user pin {up["name"]} type differs', up['type_text'], match[0].get('type_text'))
        act_inner = {g['name']: g for g in act.get('inner_graphs') or []}
        for g in exp.get('inner_graphs') or []:
            if g['name'] not in act_inner:
                self.add(where, f'inner graph {g["name"]} missing')
            else:
                self.graph(f'{where}/inner:{g["name"]}', g, act_inner[g['name']])
        exp_graphs = exp.get('graphs') or []
        act_graphs = list(act.get('graphs') or [])
        for g in exp_graphs:
            cand = [a for a in act_graphs if a['class'] == g['class'] and (not g.get('name') or a['name'] == g['name'])]
            if not cand:
                self.add(where, f'nested graph {g.get("name")} ({g["class"]}) missing')
                continue
            act_graphs.remove(cand[0])
            self.graph(f'{where}/{cand[0]["name"]}', g, cand[0])

    def graph(self, where, exp, act):
        self.props(where + '#graph', exp.get('props'), act.get('props'))
        exp_nodes = {n['id']: n for n in exp.get('nodes') or []}
        act_nodes = {n['id']: n for n in act.get('nodes') or []}
        for nid in exp_nodes.keys() - act_nodes.keys():
            self.add(where, f'node {nid} missing', exp_nodes[nid].get('class'))
        for nid in act_nodes.keys() - exp_nodes.keys():
            self.add(where, f'extra node {nid}', None, act_nodes[nid].get('class'))
        for nid in exp_nodes.keys() & act_nodes.keys():
            self.node(f'{where}/{nid}', exp_nodes[nid], act_nodes[nid])
        # Nodes the graph owns outside its node list (AI graph sub-nodes); compared the same way.
        exp_sub = {n['id']: n for n in exp.get('sub_nodes') or []}
        act_sub = {n['id']: n for n in act.get('sub_nodes') or []}
        for nid in exp_sub.keys() - act_sub.keys():
            self.add(where, f'sub-node {nid} missing', exp_sub[nid].get('class'))
        for nid in act_sub.keys() - exp_sub.keys():
            self.add(where, f'extra sub-node {nid}', None, act_sub[nid].get('class'))
        for nid in exp_sub.keys() & act_sub.keys():
            self.node(f'{where}/sub:{nid}', exp_sub[nid], act_sub[nid])

    def asset(self, exp, act):
        if exp.get('asset', {}).get('class') != act.get('asset', {}).get('class'):
            self.add('asset', 'class differs', exp.get('asset', {}).get('class'), act.get('asset', {}).get('class'))
        for k, v in (exp.get('create') or {}).items():
            if norm_text(v) != norm_text((act.get('create') or {}).get(k)):
                self.add('create', f'{k} differs', v, (act.get('create') or {}).get(k))
        self.props('asset', exp.get('props'), act.get('props'))
        act_vars = {v['name']: v for v in act.get('variables') or []}
        for v in exp.get('variables') or []:
            a = act_vars.get(v['name'])
            if a is None:
                self.add('variables', f'variable {v["name"]} missing')
                continue
            if v.get('default_exact') != a.get('default_exact'):
                self.add('variables', f'variable {v["name"]} exact float default differs', v.get('default_exact'), a.get('default_exact'))
            for k in ('type_text', 'default', 'category', 'replication_condition', 'rep_notify'):
                if k in v and norm_text(v[k]) != norm_text(a.get(k)):
                    if k == 'type_text' and norm_text(v[k]).rstrip(')') in norm_text(a.get(k)):
                        continue
                    self.add('variables', f'variable {v["name"]} {k} differs', v[k], a.get(k))
        extra_vars = act_vars.keys() - {v['name'] for v in exp.get('variables') or []}
        for name in sorted(extra_vars):
            self.add('variables', f'extra variable {name}')
        exp_if = {i['class'] for i in exp.get('interfaces') or []}
        act_if = {i['class'] for i in act.get('interfaces') or []}
        if exp_if != act_if:
            self.add('interfaces', 'implemented interfaces differ', sorted(exp_if), sorted(act_if))
        for i in exp.get('interfaces') or []:
            a = next((x for x in act.get('interfaces') or [] if x['class'] == i['class']), None)
            if a:
                act_g = {g['name']: g for g in a.get('graphs') or []}
                for g in i.get('graphs') or []:
                    if g['name'] in act_g:
                        self.graph(f'interface:{g["name"]}', g, act_g[g['name']])
                    else:
                        self.add('interfaces', f'interface graph {g["name"]} missing')
        act_graphs = {(g['role'], g['name']): g for g in act.get('graphs') or []}
        for g in exp.get('graphs') or []:
            a = act_graphs.get((g['role'], g['name']))
            if a is None:
                self.add('graphs', f'graph {g["role"]}:{g["name"]} missing')
            else:
                self.graph(f'{g["role"]}:{g["name"]}', g, a)
        if self.strict:
            exp_keys = {(g['role'], g['name']) for g in exp.get('graphs') or []}
            for key in act_graphs.keys() - exp_keys:
                self.add('graphs', f'extra graph {key}')
        if 'class_defaults' in exp:
            self.props('class_defaults', exp.get('class_defaults'), act.get('class_defaults'))
        self.objects('class_default_subobjects', exp.get('class_default_subobjects'), act.get('class_default_subobjects'))
        act_comp = {c['variable']: c for c in act.get('components') or []}
        for c in exp.get('components') or []:
            a = act_comp.get(c['variable'])
            if a is None:
                self.add('components', f'component {c["variable"]} missing', c.get('class'))
                continue
            for k in ('class', 'parent_component', 'parent_is_native', 'attach_to_name'):
                if c.get(k) != a.get(k):
                    self.add('components', f'component {c["variable"]} {k} differs', c.get(k), a.get(k))
            self.props(f'component {c["variable"]}', (c.get('template') or {}).get('props'), (a.get('template') or {}).get('props'))
        for name in act_comp.keys() - {c['variable'] for c in exp.get('components') or []}:
            self.add('components', f'extra component {name}')
        act_ich = {o['template_name']: o for o in act.get('inherited_component_overrides') or []}
        for o in exp.get('inherited_component_overrides') or []:
            a = act_ich.get(o['template_name'])
            if a is None:
                self.add('inherited_component_overrides', f'override {o["template_name"]} missing', o.get('class'))
                continue
            if o.get('class') != a.get('class'):
                self.add('inherited_component_overrides', f'override {o["template_name"]} class differs', o.get('class'), a.get('class'))
            self.props(f'inherited override {o["template_name"]}', o.get('props'), a.get('props'))
        for name in sorted(act_ich.keys() - {o['template_name'] for o in exp.get('inherited_component_overrides') or []}):
            self.add('inherited_component_overrides', f'extra override {name}')
        if 'widget_tree' in exp:
            self.props('widget_tree', exp['widget_tree'].get('props'), (act.get('widget_tree') or {}).get('props'))
            self.objects('widget_tree', exp['widget_tree'].get('subobjects'), (act.get('widget_tree') or {}).get('subobjects'))

    def objects(self, where, exp_list, act_list):
        act_by = {o['name']: o for o in act_list or []}
        for o in exp_list or []:
            a = act_by.get(o['name'])
            if a is None:
                self.add(where, f'object {o["name"]} ({o.get("class", "?").split(".")[-1]}) missing')
                continue
            if o.get('class') != a.get('class'):
                self.add(where, f'object {o["name"]} class differs', o.get('class'), a.get('class'))
            self.props(f'{where}/{o["name"]}', o.get('props'), a.get('props'))
            self.objects(f'{where}/{o["name"]}', o.get('subobjects'), a.get('subobjects'))


def parse_markers(text):
    return [(m.group(1), round(float(m.group(2)), 3)) for m in re.finditer(r'MarkerName="([^"]*)",Time=([-0-9.e]+)', text or '')]


def derived(d, exp, act):
    """Values the engine derives in the target (not imported, see normalize_recipes.DERIVED_ASSET_PROPS): every listed
    name is compared, in both directions, so a derivation that did not run (value absent in the target) is a difference."""
    sec = exp.get('derived')
    if not sec:
        return
    names = set(sec.get('compared') or [])
    want = sec.get('props') or {}
    got = {k: v for k, v in (act.get('props') or {}).items() if k.split('@')[0] in names}
    d.props('derived', want, got)
    for k, v in got.items():
        if k not in want and not k.endswith('@exact'):
            d.add('derived', f'prop {k} derived in the target but absent in the reference', None, v)


def generic(d, exp, act):
    """Non-Blueprint assets: props, subobjects (by name), animation curves, modifier output."""
    if exp.get('asset', {}).get('class') != act.get('asset', {}).get('class'):
        d.add('asset', 'class differs', exp.get('asset', {}).get('class'), act.get('asset', {}).get('class'))
    exp_props = dict(exp.get('props') or {})
    act_props = dict(act.get('props') or {})
    emo = exp.get('expected_modifier_output') or {}
    if 'AnimNotifyTracks' in exp_props or 'AnimNotifyTracks' in act_props:
        # Track colours are editor UI; a modifier-generated track is expected by name.
        want = track_names(exp_props.pop('AnimNotifyTracks', None)) + ([emo['notify_track']] if emo.get('notify_track') else [])
        got = track_names(act_props.pop('AnimNotifyTracks', None))
        if want and want != got:
            d.add('props', 'notify track names differ', want, got)
    if exp.get('mode') == 'apply':
        act_props.pop('AssetUserData', None)
        exp_props.pop('AssetUserData', None)
    d.props('props', exp_props, act_props)
    derived(d, exp, act)
    if exp.get('redirector') or act.get('redirector'):
        want, got = (exp.get('redirector') or {}).get('destination'), (act.get('redirector') or {}).get('destination')
        if want != got:
            d.add('redirector', 'destination differs', want, got)
    act_sub = {s['name']: s for s in act.get('subobjects') or []}
    exp_subs = list(exp.get('subobjects') or [])
    if exp.get('mode') == 'apply':
        # Modifier user data is compared by the configured modifier classes; its object name reflects edit history.
        def configured(subs, from_props):
            out = []
            for s in subs:
                if not s['class'].endswith('AnimationModifiersAssetUserData'):
                    continue
                if from_props:
                    # AnimationModifierInstances = ("<ClassPath>'<InstancePath>'", ...): take the class short names.
                    text = (s.get('props') or {}).get('AnimationModifierInstances', '')
                    out += [c.split('.')[-1] for c in re.findall(r'"([^"\']+)\'', text)]
                else:
                    out += [x['class'].split('.')[-1] for x in s.get('subobjects') or []]
            return sorted(out)
        want = configured(exp_subs, False)
        got = configured(act.get('subobjects') or [], True)
        if want != got:
            d.add('subobjects', 'configured animation modifiers differ', want, got)
        exp_subs = [s for s in exp_subs if not s['class'].endswith('AnimationModifiersAssetUserData')]
    for s in exp_subs:
        a = act_sub.get(s['name'])
        if a is None:
            d.add('subobjects', f'subobject {s["name"]} ({s["class"].split(".")[-1]}) missing')
            continue
        if s['class'] != a['class']:
            d.add('subobjects', f'subobject {s["name"]} class differs', s['class'], a['class'])
        d.props(f'subobject {s["name"]}', s.get('props'), a.get('props'))
        a_nested = {x['name']: x for x in a.get('subobjects') or []}
        for x in s.get('subobjects') or []:
            if x['name'] not in a_nested and not any(y['class'] == x['class'] for y in a.get('subobjects') or []):
                d.add('subobjects', f'nested subobject {s["name"]}.{x["name"]} missing')
    exp_curves = {c['name']: c for c in (exp.get('animation_data') or {}).get('float_curves', [])}
    act_curves = {c['name']: c for c in (act.get('animation_data') or {}).get('float_curves', [])}
    for c in emo.get('curves', []):
        exp_curves[c['name']] = dict(c, tolerance=True)
    for name, c in exp_curves.items():
        a = act_curves.get(name)
        if a is None:
            d.add('curves', f'curve {name} missing')
        elif not close_text(norm_text(c.get('curve_text')), norm_text(a.get('curve_text'))):
            d.add('curves', f'curve {name} differs', c.get('curve_text'), a.get('curve_text'))
        elif c.get('curve_exact') != a.get('curve_exact'):
            d.add('curves', f'curve {name} exact keys differ', c.get('curve_exact'), a.get('curve_exact'))
    for name in act_curves.keys() - exp_curves.keys():
        d.add('curves', f'extra curve {name}')
    if 'sync_markers' in emo:
        e, a = parse_markers(emo['sync_markers']), parse_markers((act.get('props') or {}).get('AuthoredSyncMarkers'))
        if sorted(e) != sorted(a):
            d.add('sync_markers', 'modifier-generated sync markers differ', e, a)
        elif emo.get('sync_markers_exact') != (act.get('props') or {}).get('AuthoredSyncMarkers@exact'):
            d.add('sync_markers', 'sync marker exact times differ', emo.get('sync_markers_exact'),
                  (act.get('props') or {}).get('AuthoredSyncMarkers@exact'))


def rigvm(d, exp, act):
    """Control Rig: compare the RigVM model (graphs by path, nodes by name, leaf pins by path, links as sets). The
    Blueprint EdGraphs of a Control Rig are views regenerated from this model and are not compared."""
    act_graphs = {g['path']: g for g in (act.get('rigvm_model') or {}).get('graphs', [])}
    for g in (exp.get('rigvm_model') or {}).get('graphs', []):
        a = act_graphs.get(g['path'])
        if a is None:
            d.add('rigvm', f'graph {g["path"]} missing')
            continue
        # A variable read reaches a pin either as a pin binding (injected node) or as a getter node + link. Both mean
        # "variable V feeds pin P"; compare that relation, and leave getter node names (generated) out of it.
        def feeds(graph):
            getters = {n['name']: n.get('variable') for n in graph['nodes'] if n.get('class') == 'RigVMVariableNode' and n.get('getter')}
            out = {f"{p['path']}<-{p['bound_variable']}" for n in graph['nodes'] for p in n['pins'] if p.get('bound_variable')}
            for link in graph['links']:
                src, _, dst = link.partition(' -> ')
                node = src.split('.', 1)[0]
                if node in getters and src == node + '.Value':
                    out.add(f'{dst}<-{getters[node]}')
            return sorted(out)
        def without_getters(graph):
            getters = {n['name'] for n in graph['nodes'] if n.get('class') == 'RigVMVariableNode' and n.get('getter')}
            return dict(graph, nodes=[n for n in graph['nodes'] if n['name'] not in getters],
                        links=[l for l in graph['links'] if l.split('.', 1)[0] not in getters])
        if feeds(g) != feeds(a):
            d.add(f'rigvm:{g["path"]}', 'variable reads differ', sorted(set(feeds(g)) - set(feeds(a))), sorted(set(feeds(a)) - set(feeds(g))))
        # Function-local variables: name, type and initial value.
        al = {v['name']: v for v in a.get('local_variables') or []}
        for v in g.get('local_variables') or []:
            x = al.get(v['name'])
            if x is None:
                d.add(f'rigvm:{g["path"]}', f'local variable {v["name"]} missing')
            elif v.get('cpp_type') != x.get('cpp_type') or not close_text(norm_text(v.get('default')), norm_text(x.get('default'))):
                d.add(f'rigvm:{g["path"]}', f'local variable {v["name"]} differs', v, x)
        for name in sorted(al.keys() - {v['name'] for v in g.get('local_variables') or []}):
            d.add(f'rigvm:{g["path"]}', f'extra local variable {name}')
        g, a = without_getters(g), without_getters(a)
        an = {n['name']: n for n in a['nodes']}
        for n in g['nodes']:
            x = an.get(n['name'])
            where = f'rigvm:{g["path"]}/{n["name"]}'
            if x is None:
                d.add(where, 'node missing', n.get('class'))
                continue
            for k in ('class', 'struct', 'method', 'notation', 'variable', 'getter'):
                if n.get(k) != x.get(k):
                    d.add(where, f'{k} differs', n.get(k), x.get(k))
            ap = {p['path']: p for p in x['pins']}
            for p in n['pins']:
                q = ap.get(p['path'])
                if q is None:
                    if p.get('dir') != 'Hidden':  # hidden cache pins (e.g. CachedIndex) vary with the engine version that created the node
                        d.add(where, f'pin {p["path"]} missing')
                elif p.get('cpp_type') != q.get('cpp_type'):
                    d.add(where, f'pin {p["path"]} type differs', p.get('cpp_type'), q.get('cpp_type'))
                elif p.get('dir') in ('Input', 'IO', 'Visible') and p.get('default') and not close_text(
                        norm_text(p['default']).replace('true', 'True').replace('false', 'False'),
                        norm_text(q.get('default') or '').replace('true', 'True').replace('false', 'False')):
                    d.add(where, f'pin {p["path"]} default differs', p['default'], q.get('default'))
        for name in an.keys() - {n['name'] for n in g['nodes']}:
            d.add(f'rigvm:{g["path"]}', f'extra node {name}')
        if set(g['links']) != set(a['links']):
            d.add(f'rigvm:{g["path"]}', 'links differ', sorted(set(g['links']) - set(a['links']))[:10], sorted(set(a['links']) - set(g['links']))[:10])


def _vm_fields(text):
    """RigVM memory storage text -> {field: value} with the path-dependent parts removed: the per-function hash prefix
    (Hash<N>____, derived from the function's asset path) and the transient property-bag struct name."""
    t = re.sub(r'PropertyBag_[0-9a-f]+', 'PB', text or '')
    t = re.sub(r'Hash\d+____', '', t)
    if 'PB(' not in t:
        return {}
    body = t[t.index('PB(') + 3:]
    out, depth, cur = {}, 0, ''
    for ch in body:
        if ch in '([':
            depth += 1
        elif ch in ')]':
            depth -= 1
            if depth < 0:
                break
        if ch == ',' and depth == 0:
            if '=' in cur:
                k, v = cur.split('=', 1)
                out[k.strip()] = v
            cur = ''
        else:
            cur += ch
    if '=' in cur:
        k, v = cur.split('=', 1)
        out[k.strip()] = v
    return out


def _default_like(v):
    """A literal that only restates a type default (false, zero, empty, a struct of such)."""
    v = (v or '').strip().strip('()')
    if not v:
        return True
    for part in re.split(r',(?![^()]*\))', v):
        part = part.split('=', 1)[-1].strip().strip('()"')
        if part in ('', 'False', 'false', 'None'):
            continue
        try:
            if float(part) == 0.0:
                continue
        except ValueError:
            pass
        if '=' in part or ',' in part:
            if _default_like(part):
                continue
        return False
    return True


def rig_hierarchy(d, exp, act):
    """Control Rig hierarchy: the initial and current local transform of every bone, null and control, bit-exact
    ("hierarchy_exact"). UE's RigVM command list writes them as rounded text with Euler rotations, which does not
    round-trip; the rig computes from them (chain lengths, the leg-stretch clamp of the foot IK), so a rounded initial
    pose changes the rig's output in the last digits (found as a ragdoll divergence, 2026-10-02)."""
    e, a = exp.get('hierarchy_exact'), act.get('hierarchy_exact')
    if e is None:
        d.add('rig_hierarchy', 'recipe records no exact hierarchy transforms')
        return
    if a is None:
        d.add('rig_hierarchy', 'exact hierarchy transforms not exported')
        return
    for key in sorted(set(e) | set(a)):
        if key not in a:
            d.add('rig_hierarchy', f'{key} missing')
        elif key not in e:
            d.add('rig_hierarchy', f'{key} not in the recipe')
        else:
            for field in ('initial_local', 'local'):
                if e[key].get(field) != a[key].get(field):
                    d.add('rig_hierarchy', f'{key} {field} differs', e[key].get(field), a[key].get(field))


def rigvm_vm(d, exp, act):
    """Compiled Control Rig VM (deviation D-6). Byte-level equality is the wrong test: memory field names carry a hash
    of each function's asset path, and operand layout follows the memory layout. Compared instead: the executed
    function sequence; every constant present on both sides; a constant present on one side only must restate a type
    default (explicit vs implicit default literal); a pin compiled as IO on one side only must be a pin the reference
    binds to a variable (deviation D-3 replays bindings as explicit variable nodes)."""
    ev = next((s for s in exp.get('class_default_subobjects') or [] if s['name'] == 'ControlRig_VM'), None)
    av = next((s for s in act.get('class_default_subobjects') or [] if s['name'] == 'ControlRig_VM'), None)
    if ev is None:
        return
    if av is None:
        d.add('vm', 'compiled VM missing')
        return
    ep, ap = ev.get('props') or {}, av.get('props') or {}
    if norm_text(ep.get('FunctionNamesStorage')) != norm_text(ap.get('FunctionNamesStorage')):
        d.add('vm', 'executed function sequence differs', ep.get('FunctionNamesStorage'), ap.get('FunctionNamesStorage'))
    bound = set()
    for g in (exp.get('rigvm_model') or {}).get('graphs', []):
        fn = g['path'].split('|')[-1]
        for n in g.get('nodes', []):
            for pin in n.get('pins', []):
                if pin.get('bound_variable'):
                    bound.add(f"{fn}_{n['name']}_{pin['path'].split('.')[-1]}")
    def pin_defaults(model):
        """'<function>_<node>_<pin>' -> {sub-path: default} for the pin and all its sub-pins ('' = the pin itself)."""
        out = {}
        for g in (model or {}).get('graphs', []):
            fn = g['path'].split('|')[-1]
            for nd in g.get('nodes', []):
                for pin in nd.get('pins', []):
                    parts = pin['path'].split('.')
                    if len(parts) < 2:
                        continue
                    key = f"{fn}_{nd['name']}_{parts[1]}"
                    out.setdefault(key, {})['.'.join(parts[2:])] = pin.get('default')
        return out

    def held_by_pins(literal, pins, prefix=''):
        """True when every field of the literal equals the default the target holds on that (sub-)pin."""
        direct = pins.get(prefix)
        if direct not in (None, ''):
            return close_text(norm_text(direct), norm_text(literal))
        fields = _vm_fields('PB' + literal if literal.startswith('(') else '')
        if not fields:
            return _default_like(literal) and direct == ''
        for name, value in fields.items():
            sub = f'{prefix}.{name}' if prefix else name
            if not any(k == sub or k.startswith(sub + '.') for k in pins):
                return False
            if not held_by_pins(value, pins, sub) and not (pins.get(sub) == '' and _default_like(value)):
                return False
        return True
    target_defaults = pin_defaults(act.get('rigvm_model'))
    for key in ('LiteralMemoryStorage', 'DefaultWorkMemoryStorage'):
        fe, fa = _vm_fields(ep.get(key)), _vm_fields(ap.get(key))
        for k in sorted(set(fe) & set(fa)):
            if not close_text(norm_text(fe[k]), norm_text(fa[k])):
                d.add('vm', f'{key} {k} differs', fe[k], fa[k])
        for side, only, vals in (('reference', set(fe) - set(fa), fe), ('target', set(fa) - set(fe), fa)):
            for k in sorted(only):
                base = k[:-4] if k.endswith('__IO') else k
                other = (fa if side == 'reference' else fe)
                if base in bound or (base + '__IO') in other or base in other:
                    continue  # D-3: bound pin compiled as IO on the reference side only
                pin_key = base[:-7] if base.endswith('__Const') else base
                if pin_key in target_defaults and held_by_pins(vals[k], target_defaults[pin_key]):
                    continue  # the target pin holds the same default; the compiler did not emit it as a literal
                if not _default_like(vals[k]):
                    d.add('vm', f'{key} {k} only in {side}', vals[k])


def level_diff(d, exp, act):
    """Levels (both sides normalized by normalize_levels.level): world settings, actors by name (class, role, label,
    folder, instance values, components with creation/attachment/values, brush builder, landscape settings + height
    sha1 per edit layer), level script graphs. not_rebuilt lists are evidence, not compared."""
    el, al = exp.get('level') or {}, act.get('level') or {}
    for k in ('use_external_actors', 'use_actor_folders'):
        if el.get(k) != al.get(k):
            d.add('level', f'{k} differs', el.get(k), al.get(k))
    aa = {a['name']: a for a in al.get('actors') or []}
    for e in el.get('actors') or []:
        where = f'actor {e["name"]}'
        a = aa.get(e['name'])
        if a is None:
            d.add(where, 'missing', e.get('class'))
            continue
        for k in ('class', 'role', 'label', 'folder_path'):
            if norm_text(e.get(k)) != norm_text(a.get(k)):
                d.add(where, f'{k} differs', e.get(k), a.get(k))
        if 'external' in e and bool(e['external']) != bool(a.get('external', False)):
            d.add(where, 'actor packaging differs (external actor package vs level package)', e['external'], a.get('external'))
        if ('navmesh' in e or 'navmesh' in a) and e.get('navmesh') != a.get('navmesh'):
            d.add(where, 'built navigation data differs', e.get('navmesh'), a.get('navmesh'))
        d.props(where, e.get('props'), a.get('props'))
        if e.get('subobjects'):
            d.objects(where, e.get('subobjects'), a.get('subobjects'))
        ac = {c['name']: c for c in a.get('components') or []}
        for c in e.get('components') or []:
            cw = f'{where}/{c["name"]}'
            x = ac.get(c['name'])
            if x is None:
                d.add(cw, 'component missing', c.get('class'))
                continue
            for k in ('class', 'creation', 'attach_parent', 'attach_socket'):
                if norm_text(c.get(k)) != norm_text(x.get(k)):
                    d.add(cw, f'{k} differs', c.get(k), x.get(k))
            d.props(cw, c.get('props'), x.get('props'))
            # Construction-script output, both sides taken after this engine ran the construction scripts
            # (normalize_levels): values the script sets and the dynamic materials it creates.
            eo, ao = c.get('construction_output') or {}, x.get('construction_output') or {}
            if eo or ao:
                cwo = f'{cw} (construction output)'
                d.props(cwo, eo.get('props'), ao.get('props'))
                d.objects(cwo, eo.get('subobjects'), ao.get('subobjects'))
                for n in sorted({o['name'] for o in ao.get('subobjects') or []} - {o['name'] for o in eo.get('subobjects') or []}):
                    d.add(cwo, f'object {n} created by the construction script in the target only')
        for name in sorted(ac.keys() - {c['name'] for c in e.get('components') or []}):
            d.add(where, f'extra component {name}', None, ac[name].get('class'))
        if 'brush_builder' in e:
            b = a.get('brush_builder') or {}
            if e['brush_builder'].get('class') != b.get('class'):
                d.add(where, 'brush builder class differs', e['brush_builder'].get('class'), b.get('class'))
            d.props(f'{where}/brush_builder', e['brush_builder'].get('props'), b.get('props'))
        if 'landscape' in e:
            el_, al_ = e['landscape'], a.get('landscape') or {}
            for k in ('component_size_quads', 'subsection_size_quads', 'num_subsections', 'guid', 'material', 'extent',
                      'weightmap_allocations', 'target_layers'):
                if el_.get(k) is not None and norm_text(str(el_.get(k))) != norm_text(str(al_.get(k))):
                    d.add(f'{where}/landscape', f'{k} differs', el_.get(k), al_.get(k))

            # The edit layer's GUID is recorded but not compared: ALandscape::Import creates the layer (NewGuid) together
            # with the components that key their layer data by it, and no API re-keys that data (an object identity,
            # like the lighting and cooked-collision keys).
            def layers(ls):
                return [(x['name'], x.get('weightmap_allocations'), x['heights'].get('width'),
                         x['heights'].get('height'), x['heights'].get('sha1')) for x in ls.get('edit_layers') or []]
            if layers(el_) != layers(al_):
                d.add(f'{where}/landscape', 'edit layers (name, weightmap allocations, height data) differ', layers(el_), layers(al_))
            if 'actor_values' in el_:
                d.props(f'{where}/landscape/actor_values', el_['actor_values'], al_.get('actor_values') or {})
            if 'components' in el_:
                ec, ac = el_['components'], al_.get('components') or {}
                for key in sorted(set(ec) | set(ac)):
                    if key not in ac or key not in ec:
                        d.add(f'{where}/landscape/components', f'component {key} {"missing" if key not in ac else "not in recipe"}')
                    else:
                        d.props(f'{where}/landscape/components/{key}', ec[key], ac[key])
            if 'heightmap_textures' in el_:
                et, at = el_['heightmap_textures'], al_.get('heightmap_textures') or {}
                for role in sorted(set(et) | set(at)):
                    e_t, a_t = et.get(role) or {}, at.get(role) or {}
                    for k in sorted((set(e_t) | set(a_t)) - {'normals_sha1', 'normals_b64', 'mips'}):
                        if e_t.get(k) != a_t.get(k):
                            d.add(f'{where}/landscape/heightmap_textures/{role}', f'{k} differs', e_t.get(k), a_t.get(k))
                    tw = f'{where}/landscape/heightmap_textures/{role}'
                    normals_diff(d, tw, e_t, a_t)
                    heightmap_mips_diff(d, tw, e_t, a_t)
            if 'heightmap_texture_settings' in el_:
                es_, as__ = el_['heightmap_texture_settings'], al_.get('heightmap_texture_settings') or {}
                for role in sorted(set(es_) | set(as__)):
                    e_s, a_s = es_.get(role) or {}, as__.get(role) or {}
                    changed = {k: [e_s.get(k), a_s.get(k)] for k in sorted(set(e_s) | set(a_s)) if e_s.get(k) != a_s.get(k)}
                    if changed:
                        # The builder sets the recorded values on the textures the 5.8 import creates (ALSBridgeLevels,
                        # heightmap_texture_settings), so a difference here is avoidable: a FAIL, not part of D-10.
                        d.add(f'{where}/landscape/heightmap_textures/{role}', f'heightmap texture settings differ: {changed}', e_s, a_s)
    for name in sorted(aa.keys() - {e['name'] for e in el.get('actors') or []}):
        d.add('level', f'extra actor {name}', None, aa[name].get('class'))
    es, as_ = el.get('level_script'), al.get('level_script')
    if es and not as_:
        d.add('level', 'level script Blueprint missing')
    elif es:
        ag = {(g['role'], g['name']): g for g in as_.get('graphs') or []}
        for g in es.get('graphs') or []:
            x = ag.get((g['role'], g['name']))
            if x is None:
                d.add('level_script', f'graph {g["role"]}:{g["name"]} missing')
            else:
                d.graph(f'level_script:{g["name"]}', g, x)


def texel_summary(w, h, texels):
    """Differing texels of a w x h texture, split into the outer edge and the interior (for the report only)."""
    edge = [t for t in texels if t[0] in (0, w - 1) or t[1] in (0, h - 1)]
    inner = [t for t in texels if not (t[0] in (0, w - 1) or t[1] in (0, h - 1))]
    return f'{len(edge)} outer-edge, {len(inner)} interior (e.g. {inner[:6] or edge[:6]})'


def normals_diff(d, where, exp, act):
    """Mip 0 heightmap normals (B, A per texel), compared per texel: every difference is a FAIL (user decision
    2026-10-03, D-10 rejected: the reconstruction reproduces the pinned level's persisted normals). Without per-texel
    data on both sides the comparison is the hash."""
    import base64
    if exp.get('normals_sha1') == act.get('normals_sha1'):
        return
    if not exp.get('normals_b64') or not act.get('normals_b64'):
        d.add(where, 'normals differ (no per-texel data to compare)', exp.get('normals_sha1'), act.get('normals_sha1'))
        return
    e, a = base64.b64decode(exp['normals_b64']), base64.b64decode(act['normals_b64'])
    w, h = (exp.get('size') or [0, 0])
    if len(e) != len(a) or len(e) != 2 * w * h:
        d.add(where, 'normals differ (texel counts differ)', len(e), len(a))
        return
    texels = [[i % w, i // w, [e[2 * i], e[2 * i + 1]], [a[2 * i], a[2 * i + 1]]] for i in range(w * h)
              if (e[2 * i], e[2 * i + 1]) != (a[2 * i], a[2 * i + 1])]
    if texels:
        d.add(where, f'mip 0 normals differ on {len(texels)} texels: {texel_summary(w, h, texels)}',
              exp.get('normals_sha1'), act.get('normals_sha1'))


def heightmap_mips_diff(d, where, exp, act):
    """The lower mips (LOD n renders mip n), heights and normals per texel: every difference is a FAIL (D-10 rejected:
    the pinned level's persisted mips are reproduced, rendered or not). A recipe without mips, or an export without
    them, is a difference: the comparison did not run."""
    import base64
    em, am = exp.get('mips'), act.get('mips')
    if em is None and am is None:
        return
    if em is None or am is None or [m['mip'] for m in em] != [m['mip'] for m in am]:
        d.add(where, 'lower mips not comparable (missing on one side or different mip lists)',
              [m['mip'] for m in em or []], [m['mip'] for m in am or []])
        return
    for e_m, a_m in zip(em, am):
        if e_m['heights_sha1'] == a_m['heights_sha1'] and e_m['normals_sha1'] == a_m['normals_sha1']:
            continue
        w, h = e_m['size']
        eh, ah = base64.b64decode(e_m['heights_b64']), base64.b64decode(a_m['heights_b64'])
        en, an = base64.b64decode(e_m['normals_b64']), base64.b64decode(a_m['normals_b64'])
        hd = [[i % w, i // w, (eh[2 * i] << 8) | eh[2 * i + 1], (ah[2 * i] << 8) | ah[2 * i + 1]] for i in range(w * h)
              if eh[2 * i:2 * i + 2] != ah[2 * i:2 * i + 2]]
        nd = [[i % w, i // w] for i in range(w * h) if en[2 * i:2 * i + 2] != an[2 * i:2 * i + 2]]
        parts = ([f'heights differ on {len(hd)} texels: {texel_summary(w, h, hd)}'] if hd else []) + \
                ([f'normals differ on {len(nd)} texels: {texel_summary(w, h, nd)}'] if nd else [])
        d.add(f"{where}/mip {e_m['mip']}", '; '.join(parts) or 'hashes differ but no texel differs (inconsistent export)')


def metasound_diff(d, exp, act):
    """MetaSound: the document graph in canonical form (normalize_metasound.canonical) plus the asset values. The recipe
    holds the reference's canonical form under metasound.compare; the export's document is parsed the same way."""
    import normalize_metasound
    key, doc = normalize_metasound.document(act.get('props'))
    if doc is None:
        d.add('metasound', 'export holds no MetaSound document')
        return
    want, got = exp['metasound']['compare'], normalize_metasound.canonical(doc)

    def same(a, b):
        if isinstance(a, dict) and isinstance(b, dict):
            return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
        if isinstance(a, list) and isinstance(b, list):
            return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
        if isinstance(a, str) and isinstance(b, str):
            return close_text(norm_text(a), norm_text(b))
        return a == b
    for section in ('class_name', 'document_version', 'interfaces', 'edges'):
        if not same(want.get(section), got.get(section)):
            extra = sorted(set(got.get(section) or []) - set(want.get(section) or [])) if section == 'edges' else got.get(section)
            missing = sorted(set(want.get(section) or []) - set(got.get(section) or [])) if section == 'edges' else want.get(section)
            d.add(f'metasound/{section}', f'{section} differ', missing, extra)
    # D-11 (user decision 2026-10-03): a variable init node's name may differ only where (1) the variable -> init node
    # mapping is verified through the document's own links (normalize_metasound.variable_mapping: initialization,
    # literal / references, class, version, accessor / mutator links, edges), (2) the target name is exactly UE 5.8's
    # builder derivation (Namespace.Name[.Variant]; FinalizeNode in AddGraphVariable, MetasoundFrontendDocumentBuilder.cpp:1535),
    # and (3) spec/accepted-deviations.json lists that node of that asset. Otherwise the name is compared as recorded.
    mapping = normalize_metasound.variable_mapping(exp['metasound'], doc) if exp['metasound'].get('variables') is not None else {}
    for var, m in sorted(mapping.items()):
        if not m['verified']:
            d.add(f'metasound/variables/{var}', 'variable to init node mapping not verified: ' + '; '.join(m['failures']))
    for key, node in list((got.get('nodes') or {}).items()):
        w = (want.get('nodes') or {}).get(key)
        if not (w and node.get('kind') == 'Variable' and w.get('name') != node.get('name')):
            continue
        var = key.split(':', 1)[1]
        ns, name, variant = (node.get('class') or '::').split('::')[:3]
        derived = '.'.join(x for x in (ns, name, variant) if x)
        entry = ACCEPTED.get((d.package, f'metasound/nodes/{key}', 'name'))
        if entry and (mapping.get(var) or {}).get('verified') and node.get('name') == derived:
            got['nodes'][key] = dict(node, name=w.get('name'))
    for section in ('inputs', 'outputs', 'variables', 'nodes'):
        w, g = want.get(section) or {}, got.get(section) or {}
        for name in sorted(set(w) | set(g)):
            if name not in g:
                d.add(f'metasound/{section}/{name}', 'missing', w[name], None)
            elif name not in w:
                d.add(f'metasound/{section}/{name}', 'not in recipe', None, g[name])
            elif not same(w[name], g[name]):
                d.add(f'metasound/{section}/{name}', 'differs', w[name], g[name])
    props = {k: v for k, v in (act.get('props') or {}).items() if k not in normalize_metasound.DOC_PROPS}
    d.props('props', exp.get('props') or {}, props)


def compare(expected, actual, strict=None):
    """strict=None: strict for reconstructed items (mode "create"): a value the target holds that the reference does not
    (it differs from its archetype in the target only) is a difference, except names the recipe lists under
    "not_compared" (with reasons) or compares under "derived". Apply-mode items (inputs) compare their kept metadata."""
    if strict is None:
        strict = expected.get('mode') == 'create'
    d = Diff(strict)
    d.skip_extra = set((expected.get('not_compared') or {}).keys()) | set(((expected.get('derived') or {}).get('compared')) or [])
    d.package = (expected.get('asset') or {}).get('package')
    if expected.get('asset', {}).get('class', '').endswith('.UserDefinedStruct'):
        d.struct_members = {(g.upper(), n) for s in expected.get('subobjects') or []
                            for n, g in VAR_DESC_RE.findall((s.get('props') or {}).get('VariablesDescriptions') or '')}
    if 'level' in expected:
        level_diff(d, expected, actual)
    elif 'metasound' in expected:
        metasound_diff(d, expected, actual)
    elif 'rigvm_model' in expected:
        rigvm(d, expected, actual)
        rigvm_vm(d, expected, actual)
        rig_hierarchy(d, expected, actual)

        def without_vm(rec):
            out = {k: v for k, v in rec.items() if k not in ('graphs', 'rigvm_python', 'rigvm_model', 'hierarchy_exact')}
            out['class_default_subobjects'] = [s for s in rec.get('class_default_subobjects') or [] if s['name'] != 'ControlRig_VM']
            return out
        d.asset(without_vm(expected), without_vm(actual))
    elif 'create' in expected or 'variables' in expected:
        d.asset(expected, actual)
    else:
        generic(d, expected, actual)
        # Editor graphs of a non-Blueprint asset (behavior tree BTGraph): same graph comparison as Blueprints.
        act_graphs = {(g['role'], g['name']): g for g in actual.get('graphs') or []}
        for g in expected.get('graphs') or []:
            a = act_graphs.get((g['role'], g['name']))
            if a is None:
                d.add('graphs', f'graph {g["role"]}:{g["name"]} missing')
            else:
                d.graph(f'{g["role"]}:{g["name"]}', g, a)
    return d.items


def main():
    argv = sys.argv[1:]
    if '--out' in argv:  # the option's value is not a positional argument
        del argv[argv.index('--out') + 1]
    args = [a for a in argv if not a.startswith('--')]
    if len(args) < 2:
        print(__doc__)
        sys.exit(2)
    strict = True if '--strict' in sys.argv else None
    out = sys.argv[sys.argv.index('--out') + 1] if '--out' in sys.argv else None
    exp = json.load(open(args[0], encoding='utf-8'))
    act = json.load(open(args[1], encoding='utf-8'))
    items = compare(exp, act, strict)
    report = {'recipe': args[0], 'export': args[1], 'strict': strict, 'differences': len(items), 'items': items}
    if out:
        json.dump(report, open(out, 'w', encoding='utf-8'), indent=1)
    for i in items[:200]:
        print(f'- {i["where"]}: {i["what"]}' + (f'  expected={i["expected"]!r} actual={i["actual"]!r}' if i['expected'] is not None or i['actual'] is not None else ''))
    print(f'{len(items)} difference(s)')
    sys.exit(0 if not items else 1)


if __name__ == '__main__':
    main()
