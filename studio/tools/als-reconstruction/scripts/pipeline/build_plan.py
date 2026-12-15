"""Write spec/build-plan.json: every recipe in dependency order, grouped by stage.

Stage of an item: scope-manifest stage, except input "apply" recipes (skeleton -> S2, sequences -> S5).
Order inside and across stages: topological over hard + soft package dependencies between items that have recipes
(inputs without recipes are already present in a target). A dependency on a later stage is reported, never hidden.
"""
import json
import os
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.normpath(os.path.join(HERE, '..', '..'))
STAGE_ORDER = ['S0', 'S1', 'S2', 'S3', 'S4', 'S5', 'S6', 'S7', 'S8', 'S9', 'S10', 'S11', 'S12', 'S13', 'S14', 'S15', 'S16', 'S17']
STAGE_NAMES = {
    'S1': 'inputs: install + sanitize', 'S2': 'skeleton setup', 'S3': 'editor assets (modifiers, asset actions, UDS/UDE)',
    'S4': 'curves + footstep data', 'S5': 'sequence metadata (curves, notifies, markers, modifiers)', 'S6': 'blend spaces',
    'S7': 'montages', 'S8': 'control rig', 'S9': 'anim layer interface', 'S10': 'animation blueprints', 'S11': 'settings data assets',
    'S12': 'input', 'S13': 'camera', 'S14': 'character + AI', 'S15': 'game framework + UI + environment', 'S16': 'levels',
    'S17': 'project config',
}


def main():
    scope = json.load(open(os.path.join(PKG, 'manifest', 'scope-manifest.json'), encoding='utf-8'))
    mapping = json.load(open(os.path.join(PKG, 'spec', 'mapping.json'), encoding='utf-8'))
    items = {m['source']: m for m in mapping['items']}
    scope_by = {i['source_path']: i for i in scope['items']}
    stage = {}
    for src, m in items.items():
        s = m['stage']
        if m['mode'] == 'apply':
            s = 'S2' if m['class'].endswith('.Skeleton') else 'S5'
        if m['class'].endswith('AnimLayerInterface') or src.endswith('/ALI_Overlay'):
            s = 'S9'
        stage[src] = s
    # A level's actors live in external packages; their dependencies (actor classes, meshes) belong to the level.
    external = {}
    for i in scope['items']:
        if i.get('category') == 'level_external_package' and i.get('owning_level'):
            external.setdefault(i['owning_level'], set()).update(i.get('hard_deps', []) + i.get('soft_deps', []))
    deps = {src: sorted({d for d in scope_by[src]['hard_deps'] + scope_by[src]['soft_deps'] + sorted(external.get(src, ()))
                         if d in items and d != src})
            for src in items}
    # A dependency must not wait for a later stage: pull it forward to the earliest stage that needs it.
    pulled = []
    changed = True
    while changed:
        changed = False
        for n in items:
            for d in deps[n]:
                if STAGE_ORDER.index(stage[d]) > STAGE_ORDER.index(stage[n]):
                    pulled.append({'item': d, 'from': stage[d], 'to': stage[n], 'needed_by': n})
                    stage[d] = stage[n]
                    changed = True
    order, state, late = [], {}, []

    def visit(n, chain):
        if state.get(n) == 2:
            return
        if state.get(n) == 1:
            late.append({'cycle': chain + [n]})
            return
        state[n] = 1
        for d in deps[n]:
            visit(d, chain + [n])
        state[n] = 2
        order.append(n)

    for n in sorted(items, key=lambda x: (STAGE_ORDER.index(stage[x]), x)):
        visit(n, [])
    position = {n: i for i, n in enumerate(order)}
    for n in order:
        for d in deps[n]:
            if STAGE_ORDER.index(stage[d]) > STAGE_ORDER.index(stage[n]):
                late.append({'item': n, 'stage': stage[n], 'depends_on_later_stage': d, 'dep_stage': stage[d]})
    stages = defaultdict(list)
    for n in sorted(order, key=lambda x: (STAGE_ORDER.index(stage[x]), position[x])):
        stages[stage[n]].append({'source': n, 'target': items[n]['target'], 'recipe': items[n]['recipe'], 'mode': items[n]['mode'],
                                 'class': items[n]['class'], 'depends_on': deps[n]})
    config = os.path.join(PKG, 'spec', 'project-config.json')
    if os.path.exists(config):
        c = json.load(open(config, encoding='utf-8'))
        stages['S17'].append({'source': 'project-config', 'target': 'project-config', 'recipe': 'spec/project-config.json',
                              'mode': 'config', 'class': 'project_config', 'depends_on': c.get('depends_on', [])})
    plan = {'generated_by': 'scripts/pipeline/build_plan.py',
            'stages': [{'stage': s, 'name': STAGE_NAMES.get(s, ''), 'items': stages[s]} for s in STAGE_ORDER if stages.get(s)],
            'pulled_forward': pulled, 'ordering_issues': late}
    json.dump(plan, open(os.path.join(PKG, 'spec', 'build-plan.json'), 'w', encoding='utf-8', newline='\n'), indent=1)
    for s in plan['stages']:
        print(s['stage'], s['name'], len(s['items']))
    print('pulled forward:', len(pulled), '| ordering issues:', len(late))
    for x in late[:20]:
        print(' ', x)


if __name__ == '__main__':
    main()
