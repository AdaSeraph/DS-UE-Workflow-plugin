"""ALS reconstruction stage runner (MCP client of ALSAgentBridge). Checkpointed and idempotent.

Usage:
  py -3 pipeline.py sanitize --project D:/ALSRecon/ALSRTarget --port 8012
  py -3 pipeline.py build    --project D:/ALSRecon/ALSRTarget --port 8012 --stage S2 [--stage S3 ...] [--only substr] [--rebuild] [--retry-crashed]
  py -3 pipeline.py verify   --project D:/ALSRecon/ALSRTarget --port 8012 --stage S2 [...]   (export + compile + diff; builds nothing)
  py -3 pipeline.py status   --project D:/ALSRecon/ALSRTarget
  py -3 pipeline.py retire-inputs --project D:/ALSRecon/ALSRTarget --port 8012   (after a scope change: removes working
      copies of items the manifest no longer lists as inputs; a new target never has them)

Per item the 7-step loop is: construct (BuildFromRecipe) -> compile (Blueprints) -> save -> reload -> export -> semantic diff
against the recipe -> record. Behaviour tests are separate (tests/). State lives in <project>/Saved/ALSR/pipeline-state.json:
an item whose recipe hash is unchanged and whose last result was PASS is skipped, so a re-run creates nothing twice.
--rebuild deletes the item's target asset first (only /Game/ALSR assets; inputs are re-sanitized instead).
Evidence (MCP call log, exports, diffs) goes to <project>/Saved/ALSR/evidence/<run>/.
"""
import argparse
import hashlib
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from mcp_client import Mcp  # noqa: E402
import semantic_diff  # noqa: E402
import normalize_levels  # noqa: E402
import normalize_recipes  # noqa: E402

PKG = os.path.normpath(os.path.join(HERE, '..', '..'))
AS = 'ALSAgentBridge.ALSBridgeAssetToolset'
BUILD_CACHE_DIR = 'build-session'  # launch_editor.py --build-cache: <ALSR_DDC>/build-session
GR = 'ALSAgentBridge.ALSBridgeGraphToolset'


def load_json(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def cycle_partners(plan, source):
    """Items in the same dependency cycle as source (its strongly connected component, without source)."""
    edges = {it['source']: set(it.get('depends_on') or []) for s in plan['stages'] for it in s['items']}

    def reach(start, graph):
        seen, stack = set(), [start]
        while stack:
            for n in graph.get(stack.pop(), ()):
                if n not in seen:
                    seen.add(n)
                    stack.append(n)
        return seen
    reverse = {}
    for a, deps in edges.items():
        for b in deps:
            reverse.setdefault(b, set()).add(a)
    return (reach(source, edges) & reach(source, reverse)) - {source}


def cycle_partner_targets(plan, source, state):
    """Targets of source's built dependency-cycle partners. Rebuilding a cycle member deletes and recreates it; deleting
    it clears its old class from its partners in memory (they become dirty with a null reference) while their saved
    packages reference it by path, which resolves to the rebuilt class on load. They are loaded again from disk,
    discarding that in-memory change (cold-cache rehearsals 2026-10-04: left unsaved, B_Als_PlayerController blocked the
    editor restart; saved instead, it kept a Create Widget node without a class)."""
    by_source = {it['source']: it for s in plan['stages'] for it in s['items']}
    return [by_source[p]['target'] for p in sorted(cycle_partners(plan, source))
            if p in by_source and is_built(state['items'].get(p, {}).get('status'))]


# Recipe keys the bridge never reads (evidence lists and comparison data; checked: no occurrence in ALSAgentBridge/Source).
# A recipe change confined to them does not change what the builder constructs, so the item is re-verified against the
# new recipe instead of being deleted and rebuilt (the update path; deleting a class others are built on is the costly one).
EVIDENCE_KEYS = {'not_rebuilt', 'orphan_nodes_not_rebuilt', 'not_compared', 'derived', 'expected_compile_messages'}


def build_sha(path):
    """Hash of a recipe's construction input: the recipe without EVIDENCE_KEYS (at any depth), canonical JSON."""
    def strip(o):
        if isinstance(o, dict):
            return {k: strip(v) for k, v in o.items() if k not in EVIDENCE_KEYS}
        if isinstance(o, list):
            return [strip(v) for v in o]
        return o
    return hashlib.sha256(json.dumps(strip(load_json(path)), sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()


def sha(path):
    with open(path, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()



# An item whose only differences are tagged with a documented deviation that awaits the user's decision
# (semantic_diff marks them with "deviation"): built and compared, but not PASS. Any untagged difference is FAIL.
OPEN_DEVIATION = 'OPEN DEVIATION'


def is_built(status):
    """Statuses of an item that is built and was compared (a repeat run skips it; a rebuilt dependency stales it)."""
    return status in ('PASS', OPEN_DEVIATION)


def open_deviations(diffs):
    return sorted({d['deviation'] for d in diffs if d.get('deviation')})


def item_status(built_ok, diffs):
    if not built_ok:
        return 'FAIL'
    if not diffs:
        return 'PASS'
    return OPEN_DEVIATION if all(d.get('deviation') for d in diffs) else 'FAIL'


class Pipeline:
    def __init__(self, project, port):
        self.project = project
        self.state_dir = os.path.join(project, 'Saved', 'ALSR')
        self.run_dir = os.path.join(self.state_dir, 'evidence', time.strftime('%Y%m%dT%H%M%S'))
        os.makedirs(self.run_dir, exist_ok=True)
        self.state_file = os.path.join(self.state_dir, 'pipeline-state.json')
        self.state = json.load(open(self.state_file, encoding='utf-8')) if os.path.exists(self.state_file) else {'items': {}}
        self.mcp = Mcp(port=port, log_dir=os.path.join(self.run_dir, 'mcp')) if port else None

    def require_build_cache(self):
        """Building and sanitizing run only in an editor started with launch_editor.py --build-cache, whose derived-data
        cache is thrown away afterwards. An editor that builds writes derived data computed from assets that are still
        being changed: an animation sequence compressed from its in-memory state was stored under the key of its finished
        state, the cache keeps the first value written for a key, and a later session with that cache played stale
        compressed curves (bundle rehearsal 2026-10-05, R14/R15 rehearsals 2026-10-06; references/deviations.md § Found
        and fixed: stale animation derived data). Checked once per process through GetBridgeInfo's ddc_root."""
        if getattr(self, '_build_cache_ok', False):
            return
        r = self.mcp.bridge(AS, 'GetBridgeInfo', {})
        root = ((r.get('Data') or {}).get('ddc_root') or '').replace('\\', '/').rstrip('/')
        if not root.endswith('/' + BUILD_CACHE_DIR):
            raise SystemExit(f'refused: building and sanitizing need an editor started with launch_editor.py --build-cache '
                             f'(a derived-data cache thrown away after the build); this editor uses {root or "an unknown cache"}')
        self._build_cache_ok = True

    @staticmethod
    def match(item, only):
        # --only substring, or --only =<exact source path>
        if not only:
            return True
        return item['source'] == only[1:] if only.startswith('=') else only in item['source']

    def normalizer(self):
        if not hasattr(self, '_normalizer'):
            scope = json.load(open(os.path.join(PKG, 'manifest', 'scope-manifest.json'), encoding='utf-8'))
            self._normalizer = normalize_recipes.Normalizer(scope)
        return self._normalizer

    def apply_config(self, it, recipe_path, h):
        """Project settings: apply through the settings objects, read the values back, and find them in the .ini on disk."""
        recipe = json.load(open(recipe_path, encoding='utf-8'))
        r = self.mcp.bridge(AS, 'ApplyProjectSettings', {'recipeFile': recipe_path.replace(os.sep, '/')})
        data = r.get('Data') if isinstance(r.get('Data'), dict) else {}
        diffs = []
        for entry in recipe.get('settings', []):
            got = (data.get(entry['class']) or {})
            ini = got.get('config_file')
            text = open(ini, encoding='utf-8', errors='replace').read() if ini and os.path.exists(ini) else ''
            for k, v in entry['props'].items():
                back = (got.get('props') or {}).get(k)
                if back is None or semantic_diff.norm_text(back).strip('"') != v:
                    diffs.append({'where': entry['class'], 'what': f'{k} read back differs', 'expected': v, 'actual': back})
                if f'{k}={v}' not in text:
                    diffs.append({'where': ini or entry['class'], 'what': f'{k} not written to the config file', 'expected': f'{k}={v}'})
        rec = {'recipe_sha': h, 'target': it['target'], 'construct': r.get('Status'), 'construct_issues': (r.get('Issues') or [])[:40],
               'differences': len(diffs), 'diff': diffs, 'at': time.strftime('%Y-%m-%dT%H:%M:%S'),
               'status': 'PASS' if r.get('Status') == 'PASS' and not diffs else 'FAIL'}
        self.state['items'][it['source']] = rec
        self.save_state()
        print(f'  {it["source"]}: {rec["status"]} diffs={len(diffs)}')

    def mark_dependents_stale(self, plan, source):
        """A rebuilt item invalidates everything built against it (a child Blueprint keeps a pointer to the class it was
        compiled against; a level holds instances of its actor classes). Dependents that passed are marked STALE, so the
        next build of their stage replaces them; within one run the plan's dependency order brings them after this item."""
        dependents = {}
        for stage in plan['stages']:
            for item in stage['items']:
                for dep in item.get('depends_on') or []:
                    dependents.setdefault(dep, []).append(item['source'])
        partners = cycle_partners(plan, source)
        queue, seen = [source], {source}
        while queue:
            for d in dependents.get(queue.pop(), []):
                if d in seen:
                    continue
                seen.add(d)
                if d in partners:
                    # A dependency cycle (B_Als_PlayerController <-> W_Als_Hud): each side references the other by path,
                    # which resolves to the rebuilt object on load, so rebuilding one does not invalidate the other's
                    # saved asset. Marking it stale would rebuild the pair against each other forever; the partners are
                    # checked by the verification pass after an editor restart (everything loaded from disk).
                    print(f'  cycle partner of {source} (not marked stale; verified after restart): {d}')
                    continue
                queue.append(d)
                prev = self.state['items'].get(d)
                if prev and is_built(prev.get('status')):
                    self.state['items'][d] = dict(prev, status='STALE', note=f'dependency {source} was rebuilt')
                    print(f'  stale (dependency {source} rebuilt): {d}')

    def bridge_build(self):
        """Identity of the bridge build the editor loaded: the plugin DLL's size and modification time."""
        dll = os.path.join(self.project, 'Plugins', 'ALSAgentBridge', 'Binaries', 'Win64', 'UnrealEditor-ALSAgentBridge.dll')
        if not os.path.exists(dll):
            return None
        st = os.stat(dll)
        return f'{st.st_size}@{time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(st.st_mtime))}'

    def delete_target(self, plan, target, reason, depth=0):
        """Deletes a generated target asset. DeleteAssets refuses (without deleting) a Blueprint class that other classes'
        defaults hold as a component (B_Als_Character's Camera is a B_Als_CameraComponent): UE's force delete would
        destroy those template components and assert. The blocking owners are deleted first, children before parents
        (reverse plan order), but only when each is a pipeline-built target with a recipe; each is checkpointed as STALE
        (with everything built against it) before it is deleted, and is rebuilt by its own stage."""
        r = self.mcp.bridge(AS, 'DeleteAssets', {'assetPaths': [target]})
        data = r.get('Data') if isinstance(r.get('Data'), dict) else {}
        blocked = data.get('blocked_by') or []
        if not blocked:
            return r
        print(f'  {target} is held as a default component by: {blocked} ({data.get("blocking_components")})', flush=True)
        if depth > 5:
            return r
        order = [it for s in plan['stages'] for it in s['items']]
        index = {it['target']: n for n, it in enumerate(order)}
        for pkg in blocked:
            owner = order[index[pkg]] if pkg in index else None
            prev = self.state['items'].get(owner['source'], {}) if owner else {}
            recipe = os.path.join(PKG, *owner['recipe'].split('/')) if owner else None
            if owner is None or owner['mode'] != 'create' or prev.get('target') != pkg or not prev.get('recipe_sha') \
                    or not os.path.exists(recipe):
                return dict(r, Status='FAIL', Issues=(r.get('Issues') or []) + [
                    f'{pkg} holds {target} as a default component and is not a pipeline-built target with a recipe; not deleted'])
        for pkg in sorted(blocked, key=lambda p: -index[p]):
            owner = order[index[pkg]]
            self.state['items'][owner['source']] = dict(
                self.state['items'].get(owner['source'], {}), status='STALE',
                note=f'deleted so that {reason} can be replaced (its defaults hold that class as a component); rebuild')
            self.mark_dependents_stale(plan, owner['source'])
            self.save_state()
            print(f'  deleting {pkg} first', flush=True)
            sub = self.delete_target(plan, pkg, reason, depth + 1)
            if sub.get('Status') != 'PASS':
                return sub
        return self.mcp.bridge(AS, 'DeleteAssets', {'assetPaths': [target]})

    def save_state(self):
        tmp = self.state_file + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(self.state, f, indent=1)
        os.replace(tmp, self.state_file)

    def asset_file(self, target):
        if target.startswith('/Game/'):
            base = os.path.join(self.project, 'Content', *target[len('/Game/'):].split('/'))
        elif target.startswith('/ALS/'):
            base = os.path.join(self.project, 'Plugins', 'ALS', 'Content', *target[len('/ALS/'):].split('/'))
        else:
            return None
        for ext in ('.uasset', '.umap'):
            if os.path.exists(base + ext):
                return base + ext
        return None

    # ---------------- retire inputs ----------------
    def retire_inputs(self):
        """Working copies of former inputs: items the scope manifest now RECONSTRUCTs (or excludes) whose input copy an
        earlier bootstrap installed under Plugins/ALS/Content. They are not declared inputs any more, and a reconstructed
        MetaSound must not share its class ID with a stale copy, so they are removed (bridge RetireInputCopies, which
        refuses anything but /ALS/ asset files of this project). Recorded in the state as 'S1:retired'."""
        scope = json.load(open(os.path.join(PKG, 'manifest', 'scope-manifest.json'), encoding='utf-8'))
        todo = []
        for item in scope['items']:
            if item['disposition'] == 'ALLOWED_INPUT' or not item['source_path'].startswith('/ALS/') or not item.get('file'):
                continue
            if os.path.exists(os.path.join(self.project, 'Plugins', 'ALS', *item['file'].split('/'))):
                todo.append(item['source_path'])
        if not todo:
            print('retire-inputs: no working copy of a former input in this project')
            self.state['items']['S1:retired'] = dict(self.state['items'].get('S1:retired') or {}, checked_at=time.strftime('%Y-%m-%dT%H:%M:%S'))
            self.save_state()
            return
        print('retire-inputs:', todo)
        r = self.mcp.bridge(AS, 'RetireInputCopies', {'assetPaths': todo})
        prev = self.state['items'].get('S1:retired') or {}
        self.state['items']['S1:retired'] = {'status': r.get('Status'), 'at': time.strftime('%Y-%m-%dT%H:%M:%S'),
                                             'retired': sorted(set(prev.get('retired', [])) | set(todo)),
                                             'removed_files': (r.get('Data') or {}).get('removed_files'), 'issues': r.get('Issues')}
        self.save_state()
        print('retire-inputs:', r.get('Status'), r.get('Issues'))

    # ---------------- sanitize ----------------
    def sanitize(self):
        inputs = json.load(open(os.path.join(PKG, 'inputs', 'reconstruction-inputs.json'), encoding='utf-8'))
        todo = [i['working_copy_path'] for i in inputs['inputs']
                if i['category'] in ('skeleton', 'anim_sequence') and i['pre_existing_als_metadata']]
        key = 'S1:sanitize'
        prev = self.state['items'].get(key, {})
        if prev.get('status') == 'PASS':
            print('sanitize already PASS at', prev.get('at'))
            return prev
        self.require_build_cache()
        report_file = os.path.join(self.run_dir, 'sanitize-report.json').replace('\\', '/')
        results = []
        for i in range(0, len(todo), 40):
            r = self.mcp.bridge(AS, 'SanitizeInputs', {'assetPaths': todo[i:i + 40], 'reportFile': report_file.replace('.json', f'_{i}.json')})
            results.append(r)
            print('sanitize', i + len(todo[i:i + 40]), '/', len(todo), r.get('Status'), (r.get('Issues') or [])[:3], flush=True)
        save = self.mcp.bridge(AS, 'SaveAssets', {'assetPaths': todo})
        reload_ = self.mcp.bridge(AS, 'ReloadAssets', {'assetPaths': todo})
        export_dir = os.path.join(self.run_dir, 'sanitized-exports').replace('\\', '/')
        exp = self.mcp.bridge(GR, 'ExportAssets', {'assetPaths': todo, 'outputDir': export_dir})
        leftovers = []
        for fn in os.listdir(export_dir):
            d = json.load(open(os.path.join(export_dir, fn), encoding='utf-8'))
            p = d.get('props') or {}
            left = [k for k in ('Notifies', 'AuthoredSyncMarkers', 'VirtualBones', 'Sockets', 'BlendProfiles') if k in p]
            if 'SlotGroups' in p and 'Grounded' in p['SlotGroups']:
                left.append('SlotGroups')
            if (d.get('animation_data') or {}).get('float_curves'):
                left.append('float_curves')
            if any('AnimationModifiersAssetUserData' in s['class'] or 'AnimCurveMetaData' in s['class'] and s.get('props', {}).get('CurveMetaData')
                   for s in d.get('subobjects') or []):
                left.append('user_data')
            if left:
                leftovers.append({'asset': d['asset']['package'], 'remaining': left})
        deps = self.mcp.bridge(AS, 'ScanDependencies', {'folder': '/ALS', 'outputFile': os.path.join(self.run_dir, 'deps-after-sanitize.json').replace('\\', '/')})
        scope = json.load(open(os.path.join(PKG, 'manifest', 'scope-manifest.json'), encoding='utf-8'))
        reconstruct = {i['source_path'] for i in scope['items'] if i['disposition'] == 'RECONSTRUCT'}
        dep_data = json.load(open(os.path.join(self.run_dir, 'deps-after-sanitize.json'), encoding='utf-8'))
        stale = sorted({(p, d.split(' ', 1)[1]) for p, ds in dep_data['packages'].items() for d in ds if d.split(' ', 1)[1] in reconstruct})
        ok = all(r.get('Status') == 'PASS' for r in results) and save.get('Status') == 'PASS' and reload_.get('Status') == 'PASS' \
            and not leftovers and not stale
        rec = {'status': 'PASS' if ok else 'FAIL', 'at': time.strftime('%Y-%m-%dT%H:%M:%S'), 'inputs': len(todo),
               'leftover_metadata': leftovers, 'references_to_reconstruct_items': [list(x) for x in stale][:50],
               'save': save.get('Status'), 'reload': reload_.get('Status'), 'evidence': self.run_dir}
        self.state['items'][key] = rec
        self.save_state()
        print(json.dumps({k: v for k, v in rec.items() if k != 'leftover_metadata'}, indent=1)[:2000])
        return rec

    @staticmethod
    def compile_check(it, recipe, comp_msgs, diffs):
        """Compile messages against the reference's own compile (reference_compile.py), which is the specification: any
        message it does not produce, warnings included, is a difference. Returns (no errors, check status)."""
        compile_ok = not any(m.startswith('error') for m in comp_msgs)
        if 'Blueprint' not in it['class']:
            return compile_ok, 'PASS'
        expected_msgs = recipe.get('expected_compile_messages')
        if expected_msgs is None:
            return compile_ok, 'NOT ASSESSED (recipe has no expected_compile_messages; run reference_compile.py)'
        for m in comp_msgs:
            if m not in expected_msgs:
                diffs.append({'where': 'compile', 'what': 'message the reference compile does not produce', 'expected': None, 'actual': m})
        for m in expected_msgs:
            if m not in comp_msgs:
                diffs.append({'where': 'compile', 'what': 'reference compile message not produced', 'expected': m, 'actual': None})
        return compile_ok, 'PASS'

    # ---------------- build ----------------
    def build(self, stages, only=None, rebuild=False, retry_crashed=False):
        plan = load_json(os.path.join(PKG, 'spec', 'build-plan.json'))
        selected = [it for s in plan['stages'] if s['stage'] in stages for it in s['items'] if self.match(it, only)]
        if not selected:
            # A filter that selects nothing must not look like a run that found nothing wrong.
            raise SystemExit(f'NOT ASSESSED: no build-plan item matches stages={stages} only={only!r}')
        built, reverify = [], []
        for it in selected:
            recipe_path = os.path.join(PKG, *it['recipe'].split('/'))
            h = sha(recipe_path)
            bh = build_sha(recipe_path)
            if it['mode'] == 'config':
                prev = self.state['items'].get(it['source'], {})
                if prev.get('status') == 'PASS' and prev.get('recipe_sha') == h and not rebuild                         and self.verify_config(it, load_json(recipe_path)) == 'PASS':
                    # Already applied and still on disk (read back from Config/*.ini): a repeat run changes nothing.
                    print('skip (PASS, unchanged):', it['source'])
                    continue
                self.apply_config(it, recipe_path, h)
                continue
            key = it['source']
            prev = self.state['items'].get(key, {})
            exists = it['mode'] == 'apply' or self.asset_file(it['target']) is not None
            if is_built(prev.get('status')) and prev.get('recipe_sha') == h and exists and not rebuild:
                print(f"skip ({prev.get('status')}, unchanged):", key)
                continue
            if is_built(prev.get('status')) and prev.get('build_sha') == bh and exists and not rebuild:
                print('construction input unchanged (evidence keys only); re-verified against the new recipe:', key)
                reverify.append(it)
                continue
            self.require_build_cache()
            bridge = self.bridge_build()
            crashed = prev.get('crashed') or {}
            if crashed.get('recipe_sha') == h and crashed.get('bridge') == bridge and not retry_crashed:
                # The same operation with the same bridge build and recipe crashed the editor; repeating it proves nothing.
                print(f'not retried (crashed the editor last time with bridge {bridge}; fix the cause or pass --retry-crashed):', key)
                continue
            if exists and it['mode'] == 'create':
                built_by_pipeline = bool(prev.get('recipe_sha')) and prev.get('target') == it['target']
                if not rebuild and not built_by_pipeline:
                    print('exists but not PASS; use --rebuild to replace:', it['target'])
                    self.state['items'][key] = dict(prev, status='FAIL', note='target exists without a PASS record; rerun with --rebuild')
                    continue
                gone = self.delete_target(plan, it['target'], reason=key)
                if gone.get('Status') != 'PASS':
                    print(f'build {key}: old target not deleted: {(gone.get("Issues") or [])[:3]}', flush=True)
                    self.state['items'][key] = dict(prev, status='FAIL', note='the old target could not be deleted',
                                                    delete_issues=(gone.get('Issues') or [])[:10], delete_data=gone.get('Data'),
                                                    at=time.strftime('%Y-%m-%dT%H:%M:%S'))
                    self.save_state()
                    continue
            r = self.mcp.bridge(GR, 'BuildFromRecipe', {'recipeFile': recipe_path.replace('\\', '/')})
            rec = {'recipe_sha': h, 'target': it['target'], 'construct': r.get('Status'), 'construct_issues': (r.get('Issues') or [])[:40],
                   'construct_report': r.get('Data') if isinstance(r.get('Data'), dict) else None,
                   'build_sha': bh, 'bridge': bridge, 'at': time.strftime('%Y-%m-%dT%H:%M:%S')}
            print(f'build {key}: {r.get("Status")} {(r.get("Issues") or [])[:3]}', flush=True)
            self.state['items'][key] = rec
            if it['mode'] == 'create':
                # Created assets are deleted and recreated: everything built against the old object is stale.
                # (Apply-mode items are modified in place; references to them stay valid.)
                self.mark_dependents_stale(plan, key)
            built.append((it, rec))
            self.save_state()
        if reverify:
            self.verify_items(reverify)
        if not built:
            return
        targets = [it['target'] for it, _ in built]
        bps = [it['target'] for it, _ in built if 'Blueprint' in it['class']]
        comp = self.mcp.bridge(GR, 'CompileBlueprints', {'assetPaths': bps}) if bps else {'Status': 'PASS', 'Data': {}}
        save = self.mcp.bridge(AS, 'SaveAssets', {'assetPaths': targets})
        reload_ = self.mcp.bridge(AS, 'ReloadAssets', {'assetPaths': targets})
        export_dir = os.path.join(self.run_dir, 'exports').replace('\\', '/')
        self.mcp.bridge(GR, 'ExportAssets', {'assetPaths': targets, 'outputDir': export_dir})
        for it, rec in built:
            recipe = json.load(open(os.path.join(PKG, *it['recipe'].split('/')), encoding='utf-8'))
            fn = it['target'].lstrip('/').replace('/', '__') + '.json'
            path = os.path.join(export_dir, fn)
            if os.path.exists(path):
                actual = json.load(open(path, encoding='utf-8'))
                if 'level' in recipe:
                    # A level is compared in its normalized form (the editor-derived data is listed, not compared).
                    actual, _ = normalize_levels.level(self.normalizer(), actual, None)
                diffs = semantic_diff.compare(recipe, actual)
            else:
                diffs = [{'where': 'export', 'what': 'no export written'}]
            comp_msgs = (comp.get('Data') or {}).get(it['target'], []) if isinstance(comp.get('Data'), dict) else []
            compile_ok, compile_check = self.compile_check(it, recipe, comp_msgs, diffs)
            rec.update({'compile': 'PASS' if compile_ok else 'FAIL', 'compile_messages': comp_msgs[:20], 'compile_check': compile_check,
                        'saved': save.get('Status'), 'reloaded': reload_.get('Status'), 'differences': len(diffs), 'diff': diffs[:60]})
            rec['status'] = item_status(rec['construct'] == 'PASS' and compile_ok and save.get('Status') == 'PASS'
                                        and reload_.get('Status') == 'PASS', diffs)
            if rec['status'] != 'FAIL':
                rec['open_deviations'] = open_deviations(diffs)
            if rec['status'] == 'PASS' and compile_check != 'PASS':
                rec['status'] = 'NOT ASSESSED'
            self.state['items'][it['source']] = rec
            print(f'  {it["source"]}: {rec["status"]} diffs={len(diffs)} compile={rec["compile"]}')
        for it, rec in built:
            partners = cycle_partner_targets(plan, it['source'], self.state) if is_built(rec['status']) else []
            if partners:
                r = self.mcp.bridge(AS, 'DiscardAndReloadAssets', {'assetPaths': partners})
                data = r.get('Data') if isinstance(r.get('Data'), dict) else {}
                rec['cycle_partners_reloaded'] = {'targets': partners, 'status': r.get('Status'), 'issues': (r.get('Issues') or [])[:5],
                                                  'discarded_dirty_packages': data.get('discarded_dirty_packages')}
                print(f'  cycle partners reloaded from disk after {it["source"]}: {partners} {r.get("Status")} '
                      f'discarded {data.get("discarded_dirty_packages")}')
        self.save_state()
        json.dump([r for _, r in built], open(os.path.join(self.run_dir, 'build-results.json'), 'w', encoding='utf-8'), indent=1)

    def verify(self, stages, only=None):
        """Checks existing targets against their recipes without building anything: every Blueprint is compiled (its
        messages compared with the reference compile), every level is reloaded from disk into the editor world (its
        construction scripts rerun, as after a build) and exported there, every other asset is exported as loaded."""
        plan = load_json(os.path.join(PKG, 'spec', 'build-plan.json'))
        selected = [it for s in plan['stages'] if s['stage'] in stages for it in s['items'] if self.match(it, only)]
        if not selected:
            # A filter that selects nothing must not look like a run that found nothing wrong.
            raise SystemExit(f'NOT ASSESSED: no build-plan item matches stages={stages} only={only!r}')
        self.verify_items(selected, stages, only)

    def current_recipe(self, rec, it):
        """(record is for the current recipe, recipe sha, build sha): a record built from a recipe whose construction
        input equals the current one's is current once it has been verified against the current recipe."""
        path = os.path.join(PKG, *it['recipe'].split('/'))
        h, bh = sha(path), build_sha(path)
        return rec.get('recipe_sha') == h or (rec.get('build_sha') is not None and rec.get('build_sha') == bh), h, bh

    def verify_items(self, selected, stages=None, only=None):
        export_dir = os.path.join(self.run_dir, 'verify').replace('\\', '/')
        recipes = {it['source']: json.load(open(os.path.join(PKG, *it['recipe'].split('/')), encoding='utf-8')) for it in selected}
        # Exported first, as loaded from disk (compiling creates in-memory compiler artifacts the saved asset does not
        # hold, e.g. struct break nodes outered to a function graph); compiled afterwards for the message check.
        levels = [it['target'] for it in selected if 'level' in recipes[it['source']]]
        others = [it['target'] for it in selected if it['target'] not in levels and it['mode'] != 'config']
        for i in range(0, len(others), 40):
            self.mcp.bridge(GR, 'ExportAssets', {'assetPaths': others[i:i + 40], 'outputDir': export_dir})
        reloads = {}
        for lv in levels:
            r = self.mcp.bridge(AS, 'ReloadAssets', {'assetPaths': [lv]})
            reloads[lv] = (r.get('Status'), r.get('Issues'))
            self.mcp.bridge(GR, 'ExportAssets', {'assetPaths': [lv], 'outputDir': export_dir})
        bps = [it['target'] for it in selected if 'Blueprint' in it['class']]
        comp_data = {}
        for i in range(0, len(bps), 40):
            comp = self.mcp.bridge(GR, 'CompileBlueprints', {'assetPaths': bps[i:i + 40]})
            if isinstance(comp.get('Data'), dict):
                comp_data.update(comp['Data'])
        summary = {'PASS': 0, 'FAIL': 0}
        bridge = self.bridge_build()
        for it in selected:
            if it['mode'] == 'config':
                summary_status = self.verify_config(it, recipes[it['source']])
                summary[summary_status] = summary.get(summary_status, 0) + 1
                continue
            recipe = recipes[it['source']]
            path = os.path.join(export_dir, it['target'].lstrip('/').replace('/', '__') + '.json')
            if os.path.exists(path):
                actual = json.load(open(path, encoding='utf-8'))
                if 'level' in recipe:
                    actual, _ = normalize_levels.level(self.normalizer(), actual, None)
                diffs = semantic_diff.compare(recipe, actual)
            else:
                diffs = [{'what': 'no export'}]
            if it['target'] in reloads and reloads[it['target']][0] != 'PASS':
                diffs.append({'where': 'reload', 'what': f'level reload status {reloads[it["target"]][0]}', 'actual': reloads[it['target']][1]})
            comp_msgs = comp_data.get(it['target'], []) if 'Blueprint' in it['class'] else []
            if 'Blueprint' in it['class'] and it['target'] not in comp_data:
                diffs.append({'where': 'compile', 'what': 'no compile result'})
            compile_ok, compile_check = self.compile_check(it, recipe, comp_msgs, diffs)
            rec = self.state['items'].setdefault(it['source'], {})
            current, h, bh = self.current_recipe(rec, it)
            stale_recipe = not current
            rec.update({'verified_at': time.strftime('%Y-%m-%dT%H:%M:%S'), 'verify_bridge': bridge, 'verify_differences': len(diffs),
                        'verify_diff': diffs[:40], 'verify_compile': 'PASS' if compile_ok else 'FAIL',
                        'verify_compile_messages': comp_msgs[:20], 'compile_check': compile_check})
            built_ok = rec.get('construct') == 'PASS' and compile_ok
            rec['status'] = 'FAIL' if stale_recipe else item_status(built_ok, diffs)
            rec['open_deviations'] = open_deviations(diffs) if rec['status'] == OPEN_DEVIATION else []
            if rec['status'] == 'PASS' and compile_check != 'PASS':
                rec['status'] = 'NOT ASSESSED'
            if stale_recipe:
                rec['note'] = 'built from another recipe version; rebuild'
            elif rec['status'] == 'PASS' and rec.get('recipe_sha') != h:
                rec.update({'note': f'construction input unchanged since build (build_sha); verified against recipe {h[:12]}',
                            'built_from_recipe_sha': rec.get('built_from_recipe_sha') or rec.get('recipe_sha'), 'recipe_sha': h})
            summary[rec['status']] = summary.get(rec['status'], 0) + 1
            if rec['status'] == OPEN_DEVIATION:
                print('  verify OPEN DEVIATION', it['source'], rec['open_deviations'], diffs[0].get('what'))
            elif diffs or stale_recipe:
                print('  verify FAIL', it['source'], len(diffs), (diffs[0].get('what') if diffs else 'recipe changed since build'))
        self.save_state()
        json.dump({'at': time.strftime('%Y-%m-%dT%H:%M:%S'), 'bridge': bridge, 'stages': stages, 'only': only,
                   'items': [it['source'] for it in selected], 'summary': summary},
                  open(os.path.join(self.run_dir, 'verify-summary.json'), 'w', encoding='utf-8'), indent=1)
        print('verify:', summary)

    def verify_config(self, it, recipe):
        """Project settings, read-only: every recipe value must be in the project's Config/*.ini (no apply)."""
        texts = {}
        cfg = os.path.join(self.project, 'Config')
        for fn in os.listdir(cfg):
            if fn.endswith('.ini'):
                with open(os.path.join(cfg, fn), encoding='utf-8', errors='replace') as f:
                    texts[fn] = f.read()
        diffs = [{'where': entry['class'], 'what': f'{k} not in any Config/*.ini', 'expected': f'{k}={v}'}
                 for entry in recipe.get('settings', []) for k, v in entry['props'].items()
                 if not any(f'{k}={v}' in text for text in texts.values())]
        rec = self.state['items'].setdefault(it['source'], {})
        rec.update({'verified_at': time.strftime('%Y-%m-%dT%H:%M:%S'), 'verify_differences': len(diffs), 'verify_diff': diffs})
        stale_recipe = not self.current_recipe(rec, it)[0]
        rec['status'] = 'PASS' if not diffs and not stale_recipe and rec.get('construct') == 'PASS' else 'FAIL'
        if diffs:
            print('  verify FAIL', it['source'], len(diffs), diffs[0]['what'])
        return rec['status']

    def status(self):
        items = self.state['items']
        by = {}
        for k, v in items.items():
            by.setdefault(v.get('status', '?'), []).append(k)
        for s, ks in sorted(by.items()):
            print(s, len(ks))
        return by


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('command', choices=['sanitize', 'retire-inputs', 'build', 'verify', 'status'])
    ap.add_argument('--project', required=True)
    ap.add_argument('--port', type=int, default=8012)
    ap.add_argument('--stage', action='append', default=[])
    ap.add_argument('--only')
    ap.add_argument('--rebuild', action='store_true')
    ap.add_argument('--retry-crashed', action='store_true')
    a = ap.parse_args()
    p = Pipeline(a.project, a.port if a.command != 'status' else None)
    if a.command == 'sanitize':
        p.sanitize()
    elif a.command == 'retire-inputs':
        p.retire_inputs()
    elif a.command == 'build':
        p.build(a.stage, a.only, a.rebuild, a.retry_crashed)
    elif a.command == 'verify':
        p.verify(a.stage, a.only)
    else:
        p.status()


if __name__ == '__main__':
    main()
