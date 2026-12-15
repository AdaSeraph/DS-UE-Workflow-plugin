"""Milestone M1 — toolchain proof (plan 10 §10.6), all asset work through MCP (ALSAgentBridge).

Steps (the 7-step milestone loop):
 1 construct   BuildFromRecipe(spec/recipes/m1/AB_M1.json)
 2 compile     CompileBlueprints
 3 save+reload SaveAssets, ReloadAssets (unload + load from disk)
 4 inspect     ExportAsset of the reloaded asset
 5 compare     semantic_diff(recipe, export)
 6 behaviour   ProbeAnimStateMachine: Idle -> (bMove=true) Move -> (bMove=false) Idle, in a game world
 7 record      evidence/m1/result.json (PASS/FAIL per sub-criterion)

Usage: py -3 run_m1.py [port] [evidence_dir]
Re-runnable: the probe asset is deleted first (it lives in /Game/ALSR_Probe, the only deletable probe area).
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from mcp_client import Mcp  # noqa: E402
import semantic_diff  # noqa: E402

PKG = os.path.normpath(os.path.join(HERE, '..', '..'))
RECIPE = os.path.join(PKG, 'spec', 'recipes', 'm1', 'AB_M1.json')
ASSET = '/Game/ALSR_Probe/M1/AB_M1'
MESH = '/ALS/ALS/Character/SKM_Als'
AS = 'ALSAgentBridge.ALSBridgeAssetToolset'
GR = 'ALSAgentBridge.ALSBridgeGraphToolset'
RT = 'ALSAgentBridge.ALSBridgeRuntimeToolset'


def status(r):
    return (r or {}).get('Status', 'FAIL')


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8012
    ev = sys.argv[2] if len(sys.argv) > 2 else 'D:/ALSRecon/evidence/target/m1'
    os.makedirs(ev, exist_ok=True)
    mcp = Mcp(port=port, log_dir=os.path.join(ev, 'mcp'))
    out = {'recipe': RECIPE.replace('\\', '/'), 'asset': ASSET, 'steps': {}, 'criteria': {}}

    out['steps']['cleanup'] = mcp.bridge(AS, 'DeleteAssets', {'assetPaths': [ASSET]})
    build = mcp.bridge(GR, 'BuildFromRecipe', {'recipeFile': RECIPE})
    out['steps']['construct'] = build
    compile_ = mcp.bridge(GR, 'CompileBlueprints', {'assetPaths': [ASSET]})
    out['steps']['compile'] = compile_
    save = mcp.bridge(AS, 'SaveAssets', {'assetPaths': [ASSET]})
    out['steps']['save'] = save
    reload_ = mcp.bridge(AS, 'ReloadAssets', {'assetPaths': [ASSET]})
    out['steps']['reload'] = reload_
    export_file = os.path.join(ev, 'AB_M1.export.json').replace('\\', '/')
    export = mcp.bridge(GR, 'ExportAsset', {'assetPath': ASSET, 'outputFile': export_file})
    out['steps']['inspect'] = export

    diffs = None
    if status(export) != 'FAIL' and os.path.exists(export_file):
        diffs = semantic_diff.compare(json.load(open(RECIPE, encoding='utf-8')), json.load(open(export_file, encoding='utf-8')))
        out['steps']['compare'] = {'differences': len(diffs), 'items': diffs}

    steps = [
        {'tick': 0.1, 'count': 3}, {'expect_state': 'Idle'},
        {'set': {'bMove': 'True'}}, {'tick': 0.1, 'count': 5}, {'expect_state': 'Move'},
        {'set': {'bMove': 'False'}}, {'tick': 0.1, 'count': 5}, {'expect_state': 'Idle'},
    ]
    probe = mcp.bridge(RT, 'ProbeAnimStateMachine', {'animBlueprint': ASSET, 'skeletalMesh': MESH, 'stateMachine': 'Locomotion',
                                                       'stepsJson': json.dumps(steps)})
    out['steps']['behaviour'] = probe

    data = (export or {}).get('Data') or {}
    exported = json.load(open(export_file, encoding='utf-8')) if os.path.exists(export_file) else {}
    create = exported.get('create', {})
    c = out['criteria']
    c['skeleton_and_parent'] = 'PASS' if (create.get('target_skeleton') == '/ALS/ALS/Character/SK_Als.SK_Als'
                                          and create.get('parent_class') == '/Script/Engine.AnimInstance') else 'FAIL'
    c['two_states_and_transition_rule'] = 'PASS' if diffs == [] else ('FAIL' if diffs else 'UNTESTED')
    c['valid_pose_links'] = c['two_states_and_transition_rule']
    c['compilation'] = 'PASS' if status(build) != 'FAIL' and status(compile_) == 'PASS' else 'FAIL'
    c['saved_and_reloaded'] = 'PASS' if status(save) == 'PASS' and status(reload_) == 'PASS' else 'FAIL'
    c['runtime_transition_observed'] = 'PASS' if status(probe) == 'PASS' else 'FAIL'
    out['result'] = 'PASS' if all(v == 'PASS' for v in c.values()) else 'FAIL'
    json.dump(out, open(os.path.join(ev, 'result.json'), 'w', encoding='utf-8'), indent=1)
    print(json.dumps(c, indent=1))
    for name, step in out['steps'].items():
        if isinstance(step, dict) and step.get('Issues'):
            print(name, step.get('Status'), step['Issues'][:15])
    if diffs:
        for d in diffs[:40]:
            print('diff:', d)
    if isinstance(probe, dict):
        print('probe trace:', json.dumps((probe.get('Data') or {}).get('trace'), indent=0) if isinstance(probe.get('Data'), dict) else probe.get('Data'))
    print('M1', out['result'])


if __name__ == '__main__':
    main()
