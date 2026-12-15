"""Acceptance checks of a reconstructed target project that are not per-item diffs (requirement H).

Usage:
  py -3 acceptance_checks.py coverage   <ProjectDir>                 manifest items accounted for
  py -3 acceptance_checks.py references <ProjectDir> <port>          undeclared references, stray files, copied files
  py -3 acceptance_checks.py idempotence <ProjectDir> <uproject> <port>  repeat execution changes nothing
  py -3 acceptance_checks.py config     <ProjectDir>                 project config holds only what is declared
  py -3 acceptance_checks.py all <ProjectDir> <uproject> <port>

Each check prints its findings and a verdict: PASS, FAIL or NOT ASSESSED (with the reason), and writes
<ProjectDir>/Saved/ALSR/acceptance/<check>.json. NOT ASSESSED outranks PASS and never hides a FAIL.

coverage    every scope-manifest item is accounted for by what the target holds:
            RECONSTRUCT asset -> its build-plan item is PASS in pipeline-state.json;
            level external package -> its actor (or actor folder) is in the owning level's recipe and the level is PASS;
            C++ / config / plugin descriptor (retained source) -> file present in the target with the pinned sha256;
            project config -> the S17 item is PASS;
            ALLOWED_INPUT -> installed in the target (sha256 of the original, or sanitized by the PASS S1 step);
            EXCLUDED_WITH_EXPLICIT_REASON -> accounted for only once the user accepted the exclusion (manifest
            "exclusion.status" ACCEPTED); a proposed exclusion is reconstructed by default (RECONSTRUCT above).
references  the asset registry's package dependencies of /Game and /ALS in the target (ScanDependencies) must resolve to
            engine/script packages, build-plan targets, level packages or declared inputs; no target file may name the
            reference projects; every file under the target's content roots must be a pipeline output, a level's
            external package or a declared input; and no target file may be byte-identical to a pinned RECONSTRUCT file
            (copying instead of reconstructing).
config      every line of the target's Config/*.ini comes from the bootstrap templates (bootstrap_project.config_templates),
            from a settings section S17 writes from spec/project-config.json (whose spec values must be there), or from
            a section the editor itself writes on a project's first launch (EDITOR_WRITTEN_SECTIONS, each with its
            reason). Anything else is configuration the reconstruction did not declare (2026-10-02: an Asset Manager
            GameFeatureData scan rule left by an early toolchain session broke the packaged game).
idempotence hashes every content and config file, runs the whole pipeline again, and requires every item to be skipped
            as unchanged and every file to be byte-identical afterwards (no duplicate assets, no unintended changes).
"""
import hashlib
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
PKG = os.path.normpath(os.path.join(HERE, '..', '..'))
AS = 'ALSAgentBridge.ALSBridgeAssetToolset'
STAGES = ['S2', 'S3', 'S4', 'S5', 'S6', 'S7', 'S8', 'S9', 'S10', 'S11', 'S12', 'S13', 'S14', 'S15', 'S16', 'S17']
# Text that would only appear in a target file if it referred to the reference projects or the original ALS checkout.
REFERENCE_MARKERS = [b'ALSRReference', b'ALSRefactored', b'ALS-Refactored-4.17']


def load(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def verdict(findings, not_assessed):
    if findings:
        return 'FAIL'
    return 'NOT ASSESSED' if not_assessed else 'PASS'


def write(project, name, report):
    out = os.path.join(project, 'Saved', 'ALSR', 'acceptance')
    os.makedirs(out, exist_ok=True)
    report['at'] = time.strftime('%Y-%m-%dT%H:%M:%S')
    with open(os.path.join(out, f'{name}.json'), 'w', encoding='utf-8') as f:
        json.dump(report, f, indent=1)
    print(f'{name}: {report["verdict"]}  findings={len(report["findings"])}  not_assessed={len(report["not_assessed"])}')
    for x in report['findings'][:40]:
        print('  FAIL', x)
    for x in report['not_assessed'][:20]:
        print('  NOT ASSESSED', x)
    return report['verdict']


def coverage(project):
    scope = load(os.path.join(PKG, 'manifest', 'scope-manifest.json'))
    plan = load(os.path.join(PKG, 'spec', 'build-plan.json'))
    state_file = os.path.join(project, 'Saved', 'ALSR', 'pipeline-state.json')
    if not os.path.exists(state_file):
        return write(project, 'coverage', {'verdict': 'NOT ASSESSED', 'findings': [], 'not_assessed': ['no pipeline-state.json'],
                                           'accounted': {}})
    state = load(state_file)['items']
    planned = {it['source']: it for s in plan['stages'] for it in s['items']}
    findings, not_assessed, accounted = [], [], {}
    level_recipes = {}

    def level_recipe(level_source):
        if level_source not in level_recipes:
            it = planned.get(level_source)
            level_recipes[level_source] = load(os.path.join(PKG, *it['recipe'].split('/'))) if it else None
        return level_recipes[level_source]

    open_items = []

    def account(item, how):
        accounted.setdefault(item['category'], {}).setdefault(how, 0)
        accounted[item['category']][how] += 1

    for item in scope['items']:
        src, cat, disp = item['source_path'], item['category'], item['disposition']
        if disp == 'EXCLUDED_WITH_EXPLICIT_REASON':
            if (item.get('exclusion') or {}).get('status') == 'ACCEPTED':
                account(item, 'exclusion accepted by the user')
            else:
                not_assessed.append(f'{src}: proposed exclusion not yet accepted by the user')
            continue
        if cat in ('cpp', 'config', 'plugin_descriptor'):
            path = os.path.join(project, *item['target_path'].split('/'))
            if not os.path.exists(path):
                findings.append(f'{src}: retained source missing at {item["target_path"]}')
            elif sha256(path) != item['sha256']:
                findings.append(f'{src}: {item["target_path"]} differs from the pinned file')
            else:
                account(item, 'retained source, sha256 equal to the pin')
            continue
        if cat == 'project_config':
            st = state.get('project-config', {}).get('status')
            (account(item, 'S17 PASS') if st == 'PASS' else findings.append(f'project-config: status {st}'))
            continue
        if cat == 'level_external_package':
            obj = item.get('external_object')
            level = item.get('owning_level')
            if not obj:
                not_assessed.append(f'{src}: manifest does not name the object this package holds')
                continue
            rec = level_recipe(level)
            if rec is None:
                findings.append(f'{src}: owning level {level} has no recipe')
                continue
            actors = (rec.get('level') or {}).get('actors') or []
            if obj['class'] == 'ActorFolder':
                labels = {part for a in actors for part in str(a.get('folder_path') or '').split('/') if part}
                ok = obj.get('folder_label') in labels
                how = 'actor folder used by the level recipe'
            else:
                ok = any(a.get('name') == obj['name'] for a in actors)
                how = 'actor in the level recipe'
            st = state.get(level, {}).get('status')
            if not ok:
                findings.append(f'{src}: {obj["class"]} {obj.get("folder_label") or obj["name"]} not in the recipe of {level}')
            elif st not in ('PASS', 'OPEN DEVIATION'):
                findings.append(f'{src}: owning level {level} status {st}')
            else:
                account(item, how + f', level {st}')
            continue
        if disp == 'RECONSTRUCT':
            if src not in planned:
                findings.append(f'{src}: RECONSTRUCT item not in the build plan')
                continue
            st = state.get(src, {}).get('status')
            if st == 'OPEN DEVIATION':
                # Built and compared; its only differences are a documented deviation awaiting the user's decision.
                # Accounted for scope, and listed: the structural gate is not PASS while it is open.
                account(item, f"built, OPEN DEVIATION {state.get(src, {}).get('open_deviations')}")
                open_items.append({'item': src, 'deviations': state.get(src, {}).get('open_deviations')})
            else:
                (account(item, 'built, PASS') if st == 'PASS' else findings.append(f'{src}: status {st}'))
            continue
        if disp == 'ALLOWED_INPUT':
            path = os.path.join(project, 'Plugins', 'ALS', *item['file'].split('/'))
            if not os.path.exists(path):
                findings.append(f'{src}: input not installed ({item["file"]})')
                continue
            if src in planned:
                st = state.get(src, {}).get('status')
                (account(item, 'input with ALS metadata recipe, PASS') if st == 'PASS' else findings.append(f'{src}: status {st}'))
            elif sha256(path) == item['sha256']:
                account(item, 'input installed unchanged')
            elif state.get('S1:sanitize', {}).get('status') == 'PASS':
                account(item, 'input sanitized (S1 PASS)')
            else:
                findings.append(f'{src}: installed input differs from the original and S1 did not pass')
            continue
        not_assessed.append(f'{src}: disposition {disp} / category {cat} has no coverage rule')
    if open_items:
        print('open deviations (accounted; the structural gate is not PASS while open):', open_items)
    return write(project, 'coverage', {'verdict': verdict(findings, not_assessed), 'findings': findings,
                                       'not_assessed': not_assessed, 'accounted': accounted,
                                       'open_deviations': open_items, 'manifest_items': len(scope['items'])})


def content_files(project):
    roots = [os.path.join(project, 'Content'), os.path.join(project, 'Plugins', 'ALS', 'Content')]
    out = []
    for root in roots:
        for r, _, files in os.walk(root):
            for fn in files:
                out.append(os.path.join(r, fn))
    return out


def references(project, port):
    from mcp_client import Mcp
    scope = load(os.path.join(PKG, 'manifest', 'scope-manifest.json'))
    plan = load(os.path.join(PKG, 'spec', 'build-plan.json'))
    targets = {it['target'] for s in plan['stages'] for it in s['items'] if it['target'].startswith('/')}
    inputs = {i['source_path'] for i in scope['items'] if i['disposition'] == 'ALLOWED_INPUT'}
    levels = {it['target'] for s in plan['stages'] for it in s['items'] if 'World' in (it.get('class') or '')}
    findings, not_assessed = [], []
    run_dir = os.path.join(project, 'Saved', 'ALSR', 'acceptance')
    os.makedirs(run_dir, exist_ok=True)
    mcp = Mcp(port=port)
    deps = {}
    for folder in ('/Game', '/ALS'):
        out = os.path.join(run_dir, f'deps{folder.replace("/", "_")}.json').replace('\\', '/')
        r = mcp.bridge(AS, 'ScanDependencies', {'folder': folder, 'outputFile': out})
        if r.get('Status') != 'PASS' or not os.path.exists(out):
            not_assessed.append(f'ScanDependencies {folder}: {r.get("Status")} {r.get("Issues")}')
            continue
        deps.update(load(out).get('packages') or {})
    if not deps:
        not_assessed.append('no dependency data')

    def resolvable(pkg):
        if pkg.startswith(('/Script/', '/Engine/', '/Temp/', '/Memory/')) or pkg in targets or pkg in inputs:
            return True
        if any(pkg.startswith(f'/Game/__ExternalActors__{lv[len("/Game"):]}/') or pkg.startswith(f'/Game/__ExternalObjects__{lv[len("/Game"):]}/') for lv in levels):
            return True
        # Engine plugins mount at their own root (/EnhancedInput/, /Niagara/, ...); only /Game and /ALS are ours.
        return not pkg.startswith(('/Game/', '/ALS/'))

    for pkg, ds in deps.items():
        if not resolvable(pkg):
            findings.append(f'{pkg}: package in the target that is neither a pipeline output, a level package nor a declared input')
        for d in ds:
            kind, name = d.split(' ', 1)
            if not resolvable(name):
                findings.append(f'{pkg} -> {name} ({kind}): undeclared reference')
    pin_reconstruct = {i['sha256'] for i in scope['items'] if i['disposition'] == 'RECONSTRUCT' and i.get('sha256')
                       and i['category'] not in ('cpp', 'config', 'plugin_descriptor')}
    scanned = 0
    for path in content_files(project) + [os.path.join(project, 'Config', f) for f in os.listdir(os.path.join(project, 'Config'))
                                          if f.endswith('.ini')]:
        scanned += 1
        data = open(path, 'rb').read()
        for marker in REFERENCE_MARKERS:
            if marker in data:
                findings.append(f'{os.path.relpath(path, project)}: contains "{marker.decode()}"')
        if hashlib.sha256(data).hexdigest() in pin_reconstruct:
            findings.append(f'{os.path.relpath(path, project)}: byte-identical to a pinned RECONSTRUCT asset (copied?)')
    return write(project, 'references', {'verdict': verdict(findings, not_assessed), 'findings': findings,
                                         'not_assessed': not_assessed, 'packages_scanned': len(deps), 'files_scanned': scanned})


# Sections UE's editor writes into a project's Default*.ini on its own, with the reason. Kept as a list: there is no engine
# registry of "first-launch" config writes to derive it from; extend it only with evidence (the section must appear in a
# freshly bootstrapped project that the pipeline has not touched, e.g. the Reference project).
EDITOR_WRITTEN_SECTIONS = {
    'DefaultEngine.ini': {
        '/Script/AndroidFileServerEditor.AndroidFileServerRuntimeSettings':
            'written by the AndroidFileServer editor plugin on the first launch of any project (random SecurityToken); '
            'present in the Reference project, which the pipeline never configures',
    },
}


def parse_ini(text):
    sections, current = {}, None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith(';'):
            continue
        if line.startswith('[') and line.endswith(']'):
            current = line[1:-1]
            sections.setdefault(current, [])
        elif current is not None:
            sections[current].append(line)
    return sections


def config(project):
    import bootstrap_project
    findings, not_assessed = [], []
    uprojects = [f for f in os.listdir(project) if f.endswith('.uproject')]
    if len(uprojects) != 1:
        not_assessed.append(f'expected one .uproject in {project}, found {uprojects}')
        return write(project, 'config', {'verdict': verdict(findings, not_assessed), 'findings': findings, 'not_assessed': not_assessed})
    templates = {n: parse_ini(text) for n, text in bootstrap_project.config_templates(uprojects[0][:-len('.uproject')]).items()}
    spec_sections = {s['class']: s['props'] for s in load(os.path.join(PKG, 'spec', 'project-config.json')).get('settings', [])}
    cfg = os.path.join(project, 'Config')
    checked = []
    for name in sorted(os.listdir(cfg)):
        if not name.endswith('.ini'):
            continue
        with open(os.path.join(cfg, name), encoding='utf-8', errors='replace') as f:
            sections = parse_ini(f.read())
        template = templates.get(name, {})
        editor = EDITOR_WRITTEN_SECTIONS.get(name, {})
        for section, lines in sections.items():
            if section in spec_sections:
                for key, value in spec_sections[section].items():
                    if f'{key}={value}' not in lines:
                        findings.append(f'{name} [{section}]: spec value {key}={value} missing')
                continue
            if section in editor:
                continue
            for line in lines:
                if line not in template.get(section, []):
                    findings.append(f'{name} [{section}]: {line[:160]} (not from the bootstrap template, the spec or the editor)')
        for section, lines in template.items():
            if section in spec_sections:
                continue
            for line in lines:
                if line not in sections.get(section, []):
                    findings.append(f'{name} [{section}]: bootstrap line {line} missing')
        checked.append(name)
    for name in templates:
        if name not in checked:
            findings.append(f'{name}: bootstrap config file missing')
    return write(project, 'config', {'verdict': verdict(findings, not_assessed), 'findings': findings, 'not_assessed': not_assessed,
                                     'files': checked})


def snapshot(project):
    files = content_files(project)
    cfg = os.path.join(project, 'Config')
    files += [os.path.join(cfg, f) for f in os.listdir(cfg)]
    return {os.path.relpath(p, project).replace('\\', '/'): sha256(p) for p in files if os.path.isfile(p)}


def repeat_run_actions(lines):
    """Lines of a repeat pipeline run that report something done. An unchanged item is skipped whether it passed or is
    built with an open deviation (pipeline.is_built); the run's empty summaries (no crash, an empty dependency-cycle second
    pass) report nothing done. A cycle member built again is an action."""
    unchanged = ('skip (PASS, unchanged)', 'skip (OPEN DEVIATION, unchanged)')
    empty = ('crashed on: []', 'cycle second pass: []')
    return [l for l in lines if not l.startswith(unchanged) and l.strip() not in empty]


def idempotence(project, uproject, port):
    findings, not_assessed = [], []
    before = snapshot(project)
    cmd = [sys.executable, os.path.join(HERE, 'run_resilient.py'), project, uproject, str(port)] + STAGES
    r = subprocess.run(cmd, capture_output=True, text=True)
    lines = [l for l in r.stdout.splitlines() if l.strip()]
    unchanged = ('skip (PASS, unchanged)', 'skip (OPEN DEVIATION, unchanged)')
    acted = repeat_run_actions(lines)
    if r.returncode != 0:
        findings.append(f'pipeline exit code {r.returncode}: {r.stderr[-400:]}')
    findings += [f'repeat run acted: {l}' for l in acted]
    skipped = sum(1 for l in lines if l.startswith(unchanged))
    if skipped == 0 and not acted:
        not_assessed.append('the repeat run reported no items at all')
    after = snapshot(project)
    for path in sorted(set(before) | set(after)):
        if path not in before:
            findings.append(f'{path}: new file after the repeat run')
        elif path not in after:
            findings.append(f'{path}: removed by the repeat run')
        elif before[path] != after[path]:
            findings.append(f'{path}: changed by the repeat run')
    return write(project, 'idempotence', {'verdict': verdict(findings, not_assessed), 'findings': findings,
                                          'not_assessed': not_assessed, 'items_skipped': skipped, 'files': len(after)})


def main():
    args = sys.argv[1:]
    if len(args) < 2:
        print(__doc__)
        sys.exit(2)
    check, project = args[0], args[1]
    results = []
    if check in ('coverage', 'all'):
        results.append(coverage(project))
    if check in ('references', 'all'):
        results.append(references(project, int(args[-1])))
    if check in ('config', 'all'):
        results.append(config(project))
    if check in ('idempotence', 'all'):
        results.append(idempotence(project, args[2], int(args[3])))
    if not results:
        print(__doc__)
        sys.exit(2)
    sys.exit(0 if all(r == 'PASS' for r in results) else 1)


if __name__ == '__main__':
    main()
