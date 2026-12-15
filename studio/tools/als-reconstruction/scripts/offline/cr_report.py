"""Control Rig (RigVM model) report from dump: graphs, nodes, variables, links, pin defaults."""
import json
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from alsr_paths import DUMP, REPORTS, SOURCE  # noqa: E402
import sys
from collections import defaultdict

HERE = os.path.dirname(__file__)
s = json.load(open(os.path.join(DUMP, 'ALS__Character__CR_Als.json'), encoding='utf-8'))
PFX = '/ALS/ALS/Character/CR_Als.CR_Als.'
ex = s['exports']
by_path = {}
for e in ex:
    p = (e['outer'] + '.' + e['name']) if e['outer'] else e['name']
    by_path[p] = e

graphs = defaultdict(list)       # graph path -> nodes
NODE_CLASSES = {'RigVMUnitNode', 'RigVMVariableNode', 'RigVMDispatchNode', 'RigVMFunctionReferenceNode', 'RigVMRerouteNode',
                'RigVMFunctionEntryNode', 'RigVMFunctionReturnNode', 'RigVMCollapseNode', 'RigVMCommentNode'}
pins_of = defaultdict(list)
for e in ex:
    if e['class'] == 'RigVMPin':
        pins_of[e['outer']].append(e)


def pin_defaults(node_path, prefix=''):
    out = {}
    for pe in pins_of.get(node_path, []):
        p = pe['props']
        name = prefix + pe['name']
        if 'DefaultValue' in p and p.get('Direction', '').split('::')[-1] in ('Input', 'Hidden', 'Visible', 'IO'):
            out[name] = p['DefaultValue']
        sub = node_path + '.' + pe['name']
        if pins_of.get(sub):
            out.update(pin_defaults(sub, name + '.'))
    return out


for e in ex:
    if e['class'] in NODE_CLASSES and e['outer'] and 'RigVMInjectionInfo' not in e['outer']:
        graphs[e['outer']].append(e)

links = defaultdict(list)
for e in ex:
    if e['class'] == 'RigVMLink':
        links[e['outer']].append((e['props'].get('SourcePinPath'), e['props'].get('TargetPinPath')))

# injected variable nodes (pin-level variable bindings)
inject = []
for e in ex:
    if e['class'] == 'RigVMVariableNode' and 'RigVMInjectionInfo' in (e['outer'] or ''):
        var = [pe['props'].get('DefaultValue') for pe in pins_of.get(e['outer'] + '.' + e['name'], []) if pe['name'] == 'Variable']
        target = e['outer'].split('.RigVMInjectionInfo')[0]
        inject.append((target.replace(PFX, ''), var[0] if var else None))

report = {}
for g, nodes in sorted(graphs.items()):
    gname = g.replace(PFX, '')
    items = []
    for n in nodes:
        p = n['props']
        path = g + '.' + n['name']
        kind = n['class'].replace('RigVM', '')
        d = {'name': n['name'], 'kind': kind}
        if n['class'] == 'RigVMUnitNode':
            d['function'] = p.get('ResolvedFunctionName')
        elif n['class'] == 'RigVMDispatchNode':
            d['function'] = p.get('ResolvedFunctionName') or p.get('TemplateNotation')
        elif n['class'] == 'RigVMFunctionReferenceNode':
            d['function'] = (p.get('ReferencedFunctionHeader') or {}).get('Name')
        elif n['class'] == 'RigVMCommentNode':
            d['comment'] = p.get('CommentText')
        if n['class'] == 'RigVMVariableNode':
            v = [pe['props'].get('DefaultValue') for pe in pins_of.get(path, []) if pe['name'] == 'Variable']
            d['variable'] = v[0] if v else None
            d['is_getter'] = not any(pe['name'] == 'ExecuteContext' for pe in pins_of.get(path, []))
        defs = pin_defaults(path)
        defs = {k: v for k, v in defs.items() if v not in ('', '()', '0.000000', 'None', '(Type=None,Name="None")') and k not in ('Variable',)}
        if defs:
            d['pin_defaults'] = defs
        items.append(d)
    report[gname] = {'nodes': items, 'links': [(a, b) for a, b in links.get(g, [])]}

cdo = [e for e in ex if e['name'] == 'Default__CR_Als_C'][0]['props']
cls = [e for e in ex if e['class'] == 'ControlRigBlueprintGeneratedClass'][0]['props']
bp = [e for e in ex if e['class'] == 'ControlRigBlueprint'][0]['props']
out = {'variables': list((cls.get('PropertyGuids') or {}).get('_map', [])), 'cdo': cdo, 'events': cls.get('SupportedEventNames'),
       'bp_keys': list(bp.keys()), 'new_variables': [(v.get('VarName'), v.get('Category'), v.get('FriendlyName')) for v in bp.get('NewVariables', [])],
       'graphs': report, 'injected_variables': inject}
json.dump(out, open(os.path.join(REPORTS, 'cr_als.json'), 'w', encoding='utf-8'), indent=1, default=str)

# markdown
L = []
for g, r in report.items():
    L.append(f'\n## {g}\n')
    for n in r['nodes']:
        extra = n.get('function') or n.get('variable') or n.get('comment') or ''
        pd = json.dumps(n.get('pin_defaults'), ensure_ascii=False) if n.get('pin_defaults') else ''
        L.append(f"- {n['kind']} `{n['name']}` {extra} {pd[:500]}")
    L.append('\n links:')
    for a, b in r['links']:
        L.append(f'  - {a} -> {b}')
L.append('\n## injected variable bindings (pin <- variable)\n')
for t, v in inject:
    L.append(f'- {t} <- {v}')
open(os.path.join(REPORTS, 'cr_als.md'), 'w', encoding='utf-8').write('\n'.join(L))
print('graphs', len(report), 'variables', out['variables'], 'events', out['events'])
print('new vars', out['new_variables'])
