"""Generic Blueprint report (non-anim): parent, components, CDO/template overrides, graphs, calls, events, variables."""
import glob
import json
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from alsr_paths import DUMP, REPORTS, SOURCE  # noqa: E402
import sys

HERE = os.path.dirname(__file__)


def short(r):
    if isinstance(r, dict):
        if 'ref' in r:
            return r['ref'].split('/')[-1] if r['ref'] else None
        if 'soft' in r:
            return r['soft']
    return r


def compact(v):
    if isinstance(v, dict):
        if 'ref' in v or 'soft' in v:
            return short(v)
        if '_map' in v:
            return [[compact(a), compact(b)] for a, b in v['_map']]
        return {k: compact(x) for k, x in v.items() if k not in ('UCSModifiedProperties', 'CreationMethod', 'bNetAddressable') and compact(x) not in (None, [], {})}
    if isinstance(v, list):
        return [compact(x) for x in v]
    return v


def report(path):
    s = json.load(open(path, encoding='utf-8'))
    ex = s['exports']
    bp = [e for e in ex if e['class'] in ('Blueprint', 'EditorUtilityBlueprint', 'WidgetBlueprint', 'AnimBlueprint') and e['outer'] is None]
    bpp = bp[0]['props'] if bp else {}
    L = [f"# {s['package']}", f"- file `{s['file']}` ue5={s['ue5']}", f"- parent: {(bpp.get('ParentClass') or {}).get('ref')}"]
    L.append(f"- interfaces: {[(i.get('Interface') or {}).get('ref') for i in bpp.get('ImplementedInterfaces', [])]}")
    L.append(f"- variables: {[(v.get('VarName'), v.get('Category'), v.get('RepNotifyFunc'), v.get('PropertyFlags')) for v in bpp.get('NewVariables', [])]}")
    L.append(f"- function graphs: {[short(x) for x in bpp.get('FunctionGraphs', [])]}  ubergraph: {[short(x) for x in bpp.get('UbergraphPages', [])]}")
    # SCS
    for e in ex:
        if e['class'] == 'SCS_Node':
            p = e['props']
            L.append(f"- SCS node {p.get('InternalVariableName')} class={short(p.get('ComponentClass'))} parent={p.get('ParentComponentOrVariableName')} attach={p.get('AttachToName')}")
    for e in ex:
        if e['class'] == 'InheritableComponentHandler':
            for rec in e['props'].get('Records', []):
                L.append(f"- inherited component override {json.dumps(compact(rec.get('ComponentKey')))} template={short(rec.get('ComponentTemplate'))}")
    # CDO + component templates
    for e in ex:
        if e['name'].startswith('Default__') or e['name'].endswith('_GEN_VARIABLE') or (e['outer'] and e['outer'].split('.')[-1].startswith('Default__')):
            pr = compact(e.get('props') or {})
            if pr:
                L.append(f"- values [{e['name']} : {e['class']}]: {json.dumps(pr, ensure_ascii=False)[:1500]}")
    for e in ex:
        if e['class'] in ('K2Node_Event', 'K2Node_CustomEvent', 'K2Node_ComponentBoundEvent', 'K2Node_InputAction', 'K2Node_EnhancedInputAction', 'K2Node_InputKey'):
            p = e['props']
            L.append(f"- event {e['class']} {(p.get('EventReference') or {}).get('MemberName')} {p.get('CustomFunctionName') or ''} {short(p.get('InputAction')) or ''} {p.get('DelegatePropertyName') or ''} in {e['outer'].split('.')[-1]}")
    calls = sorted({(e['outer'].split('.')[-1], short((e['props'].get('FunctionReference') or {}).get('MemberParent')) or 'self', (e['props'].get('FunctionReference') or {}).get('MemberName'))
                    for e in ex if e['class'] in ('K2Node_CallFunction', 'K2Node_CallParentFunction', 'K2Node_CallArrayFunction')}, key=str)
    for g, par, fn in calls:
        L.append(f"- call {par}::{fn} in {g}")
    for e in ex:
        if e['class'] == 'EdGraphNode_Comment' and e['props'].get('NodeComment'):
            L.append(f"- comment ({e['outer'].split('.')[-1]}): {e['props']['NodeComment']!r}")
    return '\n'.join(L)


if __name__ == '__main__':
    for n in sys.argv[1:]:
        print(report(os.path.join(DUMP, n + '.json')))
        print()
