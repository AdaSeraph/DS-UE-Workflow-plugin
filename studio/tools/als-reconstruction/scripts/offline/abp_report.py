"""Per-AnimBlueprint evidence report from dump/*.json. Output: reports/abp/<name>.md + reports/abp_all.json"""
import glob
import json
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from alsr_paths import DUMP, REPORTS, SOURCE  # noqa: E402
import re
import sys

HERE = os.path.dirname(__file__)
OUT = os.path.join(REPORTS, 'abp')
os.makedirs(OUT, exist_ok=True)

NOISE = {'InitialUpdateFunction', 'BecomeRelevantFunction', 'UpdateFunction', 'SourcePropertyNames', 'DestPropertyNames',
         'TargetInstance', 'SourceInstance', 'PendingBlendOutProfile', 'PendingBlendInProfile', 'InputPoses',
         'bReceiveNotifiesFromLinkedInstances', 'bPropagateNotifiesToLinkedInstances', 'RequestQueue',
         'InertializationRequestAnimInstance', 'ControlRig', 'ControlRigPerClass', 'DefaultControlRigClass',
         'AlphaBoolBlend', 'AlphaScaleBiasClamp', 'AlphaScaleBias', 'NodeMappingContainer', 'InputSettings',
         'OutputSettings', 'EventQueue', 'AssetUserData', 'InputBonesToTransfer', 'OutputBonesToTransfer', 'LODThreshold',
         'InputMapping', 'OutputMapping', 'BlendWeight', 'InternalTimeAccumulator', 'CachedSkeleton'}


def short(ref):
    if isinstance(ref, dict):
        if 'ref' in ref:
            r = ref['ref']
            return r.split('.')[-1] if r else None
        if 'soft' in ref:
            return ref['soft']
    return ref


def links_of(v, path=''):
    out = []
    if isinstance(v, dict):
        if 'LinkID' in v and isinstance(v.get('LinkID'), int):
            out.append((path.lstrip('.'), v['LinkID']))
            return out
        for k, x in v.items():
            out += links_of(x, path + '.' + k)
    elif isinstance(v, list):
        for i, x in enumerate(v):
            out += links_of(x, f'{path}[{i}]')
    return out


def compact(v, depth=0):
    """Reduce a node struct to informative scalars/refs."""
    if isinstance(v, dict):
        if 'ref' in v:
            return short(v)
        if 'soft' in v:
            return v['soft']
        if 'LinkID' in v:
            return None
        if '_map' in v:
            return {'_map': [[compact(a), compact(b)] for a, b in v['_map']]} if v['_map'] else None
        out = {}
        for k, x in v.items():
            if k in NOISE:
                continue
            c = compact(x, depth + 1)
            if c in (None, [], {}, ''):
                continue
            out[k] = c
        return out or None
    if isinstance(v, list):
        c = [compact(x, depth + 1) for x in v]
        c = [x for x in c if x not in (None, {}, [])]
        return c or None
    return v


def load(f):
    return json.load(open(f, encoding='utf-8'))


def graph_short(outer, pkg):
    if not outer:
        return ''
    o = outer.split(pkg.split('/')[-1] + '.', 1)[-1] if pkg else outer
    return o


def analyse(s):
    ex = s['exports']
    pkg = s['package']
    name = pkg.split('/')[-1]
    bp = [e for e in ex if e['class'] == 'AnimBlueprint']
    bp = bp[0]['props'] if bp else {}
    cls = [e for e in ex if e['class'] == 'AnimBlueprintGeneratedClass']
    cls = cls[0]['props'] if cls else {}
    cdo = [e for e in ex if e['name'].startswith('Default__')]
    cdo = cdo[0]['props'] if cdo else {}
    r = {'package': pkg, 'file': s['file'], 'ue5': s['ue5']}
    r['parent_class'] = short(bp.get('ParentClass'))
    r['parent_class_path'] = (bp.get('ParentClass') or {}).get('ref')
    r['target_skeleton'] = (bp.get('TargetSkeleton') or {}).get('ref')
    r['interfaces'] = [(i.get('Interface') or {}).get('ref') for i in bp.get('ImplementedInterfaces', [])] if bp.get('ImplementedInterfaces') else []
    r['layer_instance_sharing'] = bp.get('bEnableLinkedAnimLayerInstanceSharing', False)
    r['sync_groups_declared'] = [g.get('Name') for g in bp.get('Groups', [])]
    r['anim_graphs'] = [e['name'] for e in ex if e['class'] == 'AnimationGraph']
    r['function_graphs'] = [short(x) for x in bp.get('FunctionGraphs', [])]
    r['ubergraph'] = [short(x) for x in bp.get('UbergraphPages', [])]
    # compiled node list, in CDO order
    nodes = []
    for k, v in cdo.items():
        if isinstance(v, dict) and re.match(r'^[A-Za-z]*(AnimGraphNode|AnimationGraphNode)_', k):
            nodes.append({'index': len(nodes), 'prop': k, 'links': links_of(v), 'data': compact(v)})
    r['compiled_nodes'] = nodes
    r['cdo_other'] = {k: compact(v) for k, v in cdo.items() if not re.match(r'^[A-Za-z]*(AnimGraphNode|AnimationGraphNode)_|^AnimBlueprintExtension_', k)}
    # state machines
    sms = []
    for sm in cls.get('BakedStateMachines', []) or []:
        states = sm.get('States', [])
        sn = [st.get('StateName') for st in states]
        sms.append({
            'name': sm.get('MachineName'), 'initial': sn[sm.get('InitialState', 0)] if states else None,
            'states': [{'name': st.get('StateName'), 'conduit': st.get('bIsAConduit', False),
                        'always_reset_on_entry': st.get('bAlwaysResetOnEntry', False),
                        'root_node': st.get('StateRootNodeIndex'), 'players': st.get('PlayerNodeIndices', [])} for st in states],
            'transitions': [{'from': sn[t['PreviousState']] if 0 <= t.get('PreviousState', -1) < len(sn) else t.get('PreviousState'),
                             'to': sn[t['NextState']] if 0 <= t.get('NextState', -1) < len(sn) else t.get('NextState'),
                             'duration': t.get('CrossfadeDuration'), 'blend': (t.get('BlendMode') or '').split('::')[-1],
                             'logic': (t.get('LogicType') or '').split('::')[-1],
                             'blend_profile': short(t.get('BlendProfile')), 'custom_curve': short(t.get('CustomCurve'))}
                            for t in sm.get('Transitions', [])],
            'auto_rule_transitions': [
                (sn[i], tr.get('TransitionIndex'), tr.get('AutomaticRuleTriggerTime'))
                for i, st in enumerate(states) for tr in st.get('Transitions', []) if tr.get('bAutomaticRemainingTimeRule')],
        })
    r['state_machines'] = sms
    r['class_anim_notifies'] = [n.get('NotifyName') for n in cls.get('AnimNotifies', []) or []]
    r['class_sync_groups'] = cls.get('SyncGroupNames', [])
    # editor-side evidence
    r['property_access'] = sorted({(graph_short(e['outer'], pkg), e['props'].get('TextPath'))
                                   for e in ex if e['class'] == 'K2Node_PropertyAccess'})
    binds = []
    for e in ex:
        if e['class'] == 'AnimGraphNodeBinding_Base':
            for pin, b in (e['props'].get('PropertyBindings') or {}).get('_map', []):
                binds.append((graph_short(e['outer'], pkg), pin, b.get('PathAsText'), b.get('Type', '').split('::')[-1]))
    r['node_bindings'] = sorted(set(binds))
    calls = []
    for e in ex:
        if e['class'] == 'K2Node_CallFunction':
            fr = e['props'].get('FunctionReference') or {}
            calls.append((graph_short(e['outer'], pkg), short(fr.get('MemberParent')) or ('self' if fr.get('bSelfContext') else None), fr.get('MemberName')))
    r['k2_calls'] = sorted(set(calls), key=str)
    agcf = []
    for e in ex:
        if e['class'] == 'AnimGraphNode_CallFunction':
            inner = graph_short(e['outer'], pkg) + '.' + e['name'] + '.EdGraph_0'
            fn = [c[2] for c in calls if c[0] == inner]
            agcf.append((graph_short(e['outer'], pkg), (e['props'].get('Node') or {}).get('CallSite', 'EAnimFunctionCallSite::OnUpdate(default)').split('::')[-1], fn))
    r['anim_node_function_calls'] = agcf
    nodefn = []
    for e in ex:
        p = e.get('props') or {}
        for key in ('InitialUpdateFunction', 'BecomeRelevantFunction', 'UpdateFunction'):
            mr = p.get(key)
            if isinstance(mr, dict) and mr.get('MemberName') not in (None, 'None'):
                nodefn.append((e['name'], graph_short(e['outer'], pkg), key, mr.get('MemberName')))
    r['node_functions'] = nodefn
    evs = []
    for e in ex:
        if e['class'] in ('K2Node_Event', 'K2Node_CustomEvent'):
            p = e['props']
            evs.append((graph_short(e['outer'], pkg), (p.get('EventReference') or {}).get('MemberName'), p.get('CustomFunctionName')))
    r['k2_events'] = evs
    vars_ = [(v.get('VarName'), v.get('Category')) for v in bp.get('NewVariables', [])] if bp.get('NewVariables') else []
    r['bp_variables'] = vars_
    r['editor_node_counts'] = {}
    for e in ex:
        if e['class'].startswith(('AnimGraphNode_', 'AlsAnimGraphNode_', 'K2Node_', 'AnimState')):
            r['editor_node_counts'][e['class']] = r['editor_node_counts'].get(e['class'], 0) + 1
    r['comments'] = [(graph_short(e['outer'], pkg), e['props'].get('NodeComment')) for e in ex
                     if e['class'] == 'EdGraphNode_Comment' and e['props'].get('NodeComment')]
    r['state_aliases'] = [(e['props'].get('StateAliasName'), [short(x) for x in e['props'].get('AliasedStateNodes', [])],
                           e['props'].get('bGlobalAlias', False)) for e in ex if e['class'] == 'AnimStateAliasNode']
    r['state_graphs'] = [(e['name'], graph_short(e['outer'], pkg)) for e in ex if e['class'] in ('AnimationStateGraph',)]
    r['assets'] = sorted({i['path'].split('.')[0] for i in s['imports'] if i['path'].startswith('/ALS/') or i['path'].startswith('/Game/')})
    r['script_imports'] = sorted({i['path'] for i in s['imports'] if i['path'].startswith('/Script/ALS')})
    return r


def render(r):
    L = []
    a = L.append
    a(f"# {r['package']}\n")
    a(f"- file: `{r['file']}` (UE5 object version {r['ue5']})")
    a(f"- parent class: `{r['parent_class_path']}`")
    a(f"- target skeleton: `{r['target_skeleton']}`")
    a(f"- implemented interfaces: {r['interfaces']}")
    a(f"- linked anim layer instance sharing: {r['layer_instance_sharing']}")
    a(f"- anim graphs: {r['anim_graphs']} | function graphs: {r['function_graphs']} | ubergraph: {r['ubergraph']}")
    a(f"- sync groups (BP Groups): {r['sync_groups_declared']}")
    a(f"- compiled sync group names: {r['class_sync_groups']}")
    a(f"- class anim notifies: {r['class_anim_notifies']}")
    a('\n## Compiled pose graph (CDO node order = LinkID index)\n')
    for n in r['compiled_nodes']:
        d = json.dumps(n['data'], ensure_ascii=False) if n['data'] else ''
        lk = ', '.join(f"{p}<-{i}" for p, i in n['links'])
        a(f"- [{n['index']}] {n['prop']}  {('links: ' + lk) if lk else ''}  {d[:900]}")
    if r['cdo_other']:
        a('\n## Other CDO values (non-default only)\n')
        for k, v in r['cdo_other'].items():
            a(f"- {k}: {json.dumps(v, ensure_ascii=False)[:600]}")
    for sm in r['state_machines']:
        a(f"\n## State machine `{sm['name']}` (initial: {sm['initial']})\n")
        for st in sm['states']:
            a(f"- state `{st['name']}` conduit={st['conduit']} reset_on_entry={st['always_reset_on_entry']} root={st['root_node']} players={st['players']}")
        a('\n| from | to | duration | blend | logic | profile |\n|---|---|---|---|---|---|')
        for t in sm['transitions']:
            a(f"| {t['from']} | {t['to']} | {t['duration']} | {t['blend']} | {t['logic']} | {t['blend_profile']} |")
        if sm['auto_rule_transitions']:
            a(f"\n- automatic-rule transitions (state, transition index, trigger time): {sm['auto_rule_transitions']}")
    if r['state_aliases']:
        a(f"\n- state aliases: {r['state_aliases']}")
    a('\n## Property access (K2Node_PropertyAccess, by graph)\n')
    for g, p in r['property_access']:
        a(f"- `{p}` in {g}")
    a('\n## Pin bindings (AnimGraphNodeBinding_Base)\n')
    for g, pin, path, typ in r['node_bindings']:
        a(f"- {g} :: {pin.split('_')[0] if pin.startswith('__') else pin} <= `{path}` ({typ})")
    a('\n## Function calls\n')
    for g, site, fn in r['anim_node_function_calls']:
        a(f"- AnimGraphNode_CallFunction {site}: {fn} in {g}")
    for n, g, key, fn in r['node_functions']:
        a(f"- node {n} {key} -> {fn} ({g})")
    for g, parent, fn in r['k2_calls']:
        a(f"- K2 call {parent}::{fn} in {g}")
    for g, ev, cust in r['k2_events']:
        a(f"- K2 event {ev} {cust or ''} in {g}")
    if r['bp_variables']:
        a(f"- BP variables: {r['bp_variables']}")
    a('\n## Editor node counts\n')
    a(', '.join(f"{k}×{v}" for k, v in sorted(r['editor_node_counts'].items())))
    a('\n## Comments\n')
    for g, c in r['comments']:
        a(f"- ({g}) {c!r}")
    a('\n## Referenced plugin assets\n')
    a(', '.join(r['assets']))
    a('\n## /Script/ALS imports\n')
    a(', '.join(r['script_imports']))
    return '\n'.join(L) + '\n'


if __name__ == '__main__':
    allr = {}
    for f in sorted(glob.glob(os.path.join(DUMP, '*.json'))):
        if f.endswith('_index.json'):
            continue
        s = load(f)
        if 'AnimBlueprint' not in s.get('main_classes', []):
            continue
        r = analyse(s)
        allr[r['package']] = r
        open(os.path.join(OUT, r['package'].split('/')[-1] + '.md'), 'w', encoding='utf-8').write(render(r))
    json.dump(allr, open(os.path.join(REPORTS, 'abp_all.json'), 'w', encoding='utf-8'), indent=1, default=str)
    print('abp reports', len(allr))
