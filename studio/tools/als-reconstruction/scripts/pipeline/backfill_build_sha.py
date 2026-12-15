"""Record the construction-input hash (pipeline.build_sha) on items built before it existed, with proof.

Usage: py -3 backfill_build_sha.py <project_dir> <old_raw_dir> <old_postload_dir> [source ...]

For each item (default: every item whose record is PASS but whose recipe changed since it was built) the recipe it was
built from is regenerated from the given raw evidence in a temporary copy of the package (normalize_recipes.py, nothing
in the repository or the inputs is written). Only when the regenerated recipe's sha equals the sha recorded at build time
(so it is exactly the recipe that was built) is its build_sha computed; it is recorded only when it equals the current
recipe's build_sha (the change is confined to evidence keys). Each decision is written to
<project>/Saved/ALSR/evidence/backfill_build_sha.<time>.json. Records that do not qualify are left unchanged.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pipeline  # noqa: E402

PKG = os.path.normpath(os.path.join(HERE, '..', '..'))


def main():
    project, old_raw, old_post = sys.argv[1:4]
    only = sys.argv[4:]
    state_file = os.path.join(project, 'Saved', 'ALSR', 'pipeline-state.json')
    state = pipeline.load_json(state_file)
    plan = pipeline.load_json(os.path.join(PKG, 'spec', 'build-plan.json'))
    items = [it for s in plan['stages'] for it in s['items'] if it['mode'] != 'config']
    todo = [it for it in items if (it['source'] in only) or (not only and state['items'].get(it['source'], {}).get('status') == 'PASS'
            and state['items'][it['source']].get('recipe_sha') != pipeline.sha(os.path.join(PKG, *it['recipe'].split('/'))))]
    decisions = []
    with tempfile.TemporaryDirectory() as tmp:
        root = os.path.join(tmp, 'als-reconstruction')
        for d in ('spec', 'manifest', 'scripts', 'inputs'):
            shutil.copytree(os.path.join(PKG, d), os.path.join(root, d))
        env = dict(os.environ, ALSR_POSTLOAD=old_post, ALSR_EXTRACTED=os.path.join(tmp, 'extracted'))
        r = subprocess.run([sys.executable, os.path.join(root, 'scripts', 'pipeline', 'normalize_recipes.py'), old_raw],
                           capture_output=True, text=True, env=env)
        if r.returncode:
            raise SystemExit(r.stderr[-2000:])
        for it in todo:
            rec = state['items'][it['source']]
            old_path = os.path.join(root, *it['recipe'].split('/'))
            cur_path = os.path.join(PKG, *it['recipe'].split('/'))
            entry = {'source': it['source'], 'recorded_recipe_sha': rec.get('recipe_sha')}
            if not os.path.exists(old_path):
                entry['decision'] = 'not regenerated'
            else:
                entry['regenerated_recipe_sha'] = pipeline.sha(old_path)
                entry['old_build_sha'] = pipeline.build_sha(old_path)
                entry['current_build_sha'] = pipeline.build_sha(cur_path)
                if entry['regenerated_recipe_sha'] != rec.get('recipe_sha'):
                    entry['decision'] = 'evidence does not reproduce the recipe that was built; left unchanged'
                elif entry['old_build_sha'] != entry['current_build_sha']:
                    entry['decision'] = 'construction input changed; left unchanged (rebuild)'
                else:
                    rec['build_sha'] = entry['current_build_sha']
                    rec['build_sha_evidence'] = f'regenerated from {old_raw} + {old_post} (backfill_build_sha.py)'
                    entry['decision'] = 'build_sha recorded'
            decisions.append(entry)
            print(entry['source'], '->', entry['decision'])
    pipeline_state_tmp = state_file + '.tmp'
    with open(pipeline_state_tmp, 'w', encoding='utf-8') as f:
        json.dump(state, f, indent=1)
    os.replace(pipeline_state_tmp, state_file)
    out = os.path.join(project, 'Saved', 'ALSR', 'evidence', f'backfill_build_sha.{time.strftime("%Y%m%dT%H%M%S")}.json')
    with open(out, 'w', encoding='utf-8') as f:
        json.dump({'old_raw': old_raw, 'old_postload': old_post, 'decisions': decisions}, f, indent=1)
    print('evidence:', out)


if __name__ == '__main__':
    main()
