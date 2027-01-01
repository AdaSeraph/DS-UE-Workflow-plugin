"""Prepare an isolated fresh-session acceptance (requirement H) workspace from a frozen commit (operator step).

Usage: py -3 prepare_h_workspace.py <commit> <AttemptDir> [--repo <git repo>] [--target D:/ALSRecon/ALSRAcceptance]
                                    [--port 8013]

Creates, and refuses to reuse, <AttemptDir>:
  delivery/   sparse checkout of <commit> holding only the delivery: skills/als-reconstruct/,
              agents/als-reconstruction-engineer.md, tools/als-reconstruction/ (no AGENTS.md, no project
              hooks or settings, no other agents/skills, no reports or checkpoints); the clone has no remote
  bundle/     the acceptance input bundle (bootstrap_project.py make-bundle from the delivery's own manifests): ALS
              C++ module sources and config, the declared input originals, the declared data inputs; no RECONSTRUCT
              package (make-bundle refuses them)
  DDC/        a derived-data cache root for this attempt only
  package/    package_smoke.py --out root for this attempt
  session/    request.md (the exact request the session receives), settings.json (permission denials for the
              forbidden paths), env.json (environment the session is started with)
  workspace.json  commit, delivery file list with sha256, bundle manifest sha256, engine version, tool versions,
              the target's initial inventory (it must not exist)

Reads (operator side, never given to the session): the git repository, the pinned ALS checkout and
D:/ALSRecon/inputs/original (make-bundle copies the declared inputs from them, sha256-checked).
"""
import hashlib
import json
import os
import platform
import subprocess
import sys

DELIVERY_PATHS = ['/skills/als-reconstruct/', '/agents/als-reconstruction-engineer.md',
                  '/tools/als-reconstruction/']
FORBIDDEN = ['D:/ALSRecon/ALSRReference', 'D:/ALSRecon/ALSRTarget', 'D:/ALSRecon/source', 'D:/ALSRecon/evidence',
             'D:/ALSRecon/inputs', 'D:/ALSRecon/acceptance-bundle', 'D:/ALSRecon/package', 'D:/ALSRecon/package-stage',
             'D:/ALSRecon/bundle-bootstrap-test-0447', 'D:/ALSRecon/work', 'D:/ALSRecon/DDC',
             *[p for p in os.environ.get('ALSR_FORBIDDEN_EXTRA', '').split(os.pathsep) if p]]


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def git(cwd, *args):
    return subprocess.run(['git', *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def request_text(attempt, target, port, bundle, package_out):
    module = os.path.basename(target.rstrip('/'))
    return f"""Reconstruct ALS-Refactored in a new UE 5.8.3 project at {target} using only the delivered toolchain in this
directory: load the als-reconstruct skill and follow it and tools/als-reconstruction/procedures/README.md. Use the
als-reconstruction-engineer agent's rules.

Inputs come only from the acceptance bundle {bundle} (environment: ALSR_BUNDLE is set to it, ALS_SOURCE points to a
path that does not exist). Use port {port} for the acceptance editor; the derived-data cache root is ALSR_DDC (set).
Do not read, list or use anything outside this directory, the bundle, {target}, {attempt}, the engine at
D:/EpicGames/UE_5.8 and Python. In particular never touch D:/ALSRecon/ALSRReference, D:/ALSRecon/ALSRTarget,
D:/ALSRecon/source, D:/ALSRecon/evidence, D:/ALSRecon/inputs, the ALS-Refactored source checkout, the repository this
delivery was cloned from, earlier transcripts, memory or any scratchpad. Never edit a graph or an asset by hand: every
asset is built by the pipeline from tools/als-reconstruction/spec. Do not commit or push.

Steps: bootstrap the target from the bundle (bootstrap_project.py target {target} {module}) -> UBT build of
{module}Editor -> launch the editor on port {port} with launch_editor.py --build-cache (a derived-data cache used only
while building) -> pipeline.py sanitize -> run_resilient.py S2 .. S17 -> stop the editor and launch it again WITHOUT
--build-cache -> pipeline.py verify (all stages) -> acceptance_checks.py coverage, config, references -> package_smoke.py
{target} --out {package_out} -> acceptance_checks.py idempotence -> stop the editor with stop_editor.py -> derived-data
check: launch the editor again with a new, empty derived-data cache (ALSR_DDC={attempt}/DDC-check for that launch only)
-> pipeline.py verify (all stages) -> derived_data_check.py <the first verify's evidence directory> <this verify's evidence
directory> -> stop the editor with stop_editor.py.
Runtime comparison against the reference is not part of this session (the reference is outside your boundary); report
it as NOT ASSESSED here. Run the offline gate tests with ALSR_RAW_EVIDENCE and ALSR_RAW_POSTLOAD_EVIDENCE pointing to a
path that does not exist (they are set).

This is a headless session: it ends as soon as a turn ends, and ending kills every background task (H attempt-4,
2026-10-06: the package smoke test was killed that way). Run every command in the foreground with a timeout long enough
for it (the longest steps take under 10 minutes); never start a background task and wait for it.

If a step fails because of a defect in the delivered toolchain, stop and report it with the evidence; do not patch the
target by hand. Write the report to {target}/Saved/ALSR/report.md: PASS / OPEN DEVIATION / FAIL / BLOCKED / NOT
ASSESSED per step, each with its evidence path and the bridge source hash (sha256 over `find . -type f | LC_ALL=C sort
| xargs sha256sum` in ALSAgentBridge/Source, first 16 hex) and GetBridgeInfo of the loaded build. Do not report full
reconstruction complete while anything is not PASS.
"""


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    opts = {k: sys.argv[sys.argv.index(k) + 1] for k in ('--repo', '--target', '--port') if k in sys.argv}
    for v in opts.values():
        if v in args:
            args.remove(v)
    commit, attempt = args[0], args[1].replace('\\', '/').rstrip('/')
    repo = opts.get('--repo') or os.environ.get('DSH_UE_STUDIO_REPO', '')
    if not repo:
        raise SystemExit('pass --repo <git repo> or set DSH_UE_STUDIO_REPO')
    target = opts.get('--target', 'D:/ALSRecon/ALSRAcceptance')
    port = int(opts.get('--port', 8013))
    if os.path.exists(attempt):
        raise SystemExit(f'{attempt} exists; an attempt directory is never reused')
    if os.path.exists(target):
        raise SystemExit(f'{target} exists; the acceptance target must be clean (move a failed attempt aside first)')
    delivery = f'{attempt}/delivery'
    os.makedirs(attempt)
    # Committed bytes exactly (no CRLF conversion): the bridge source hash and every file hash then match the commit.
    git(None, '-c', 'core.autocrlf=false', 'clone', '--no-checkout', '--no-local', '--config', 'core.autocrlf=false', repo, delivery)
    git(delivery, 'remote', 'remove', 'origin')
    git(delivery, 'sparse-checkout', 'init', '--no-cone')
    git(delivery, 'sparse-checkout', 'set', '--no-cone', *DELIVERY_PATHS)
    git(delivery, 'checkout', '--quiet', commit)
    head = git(delivery, 'rev-parse', 'HEAD')
    if not head.startswith(commit):
        raise SystemExit(f'checkout at {head}, expected {commit}')
    files = {}
    for r, dirs, names in os.walk(delivery):
        dirs[:] = [d for d in dirs if d != '.git']
        for n in names:
            p = os.path.join(r, n)
            files[os.path.relpath(p, delivery).replace(os.sep, '/')] = sha256(p)
    outside = [f for f in files if not any(('/' + f).startswith(d.rstrip('/')) for d in DELIVERY_PATHS)]
    if outside:
        raise SystemExit(f'files outside the delivery paths in the checkout: {outside[:10]}')
    bundle = f'{attempt}/bundle'
    r = subprocess.run([sys.executable, f'{delivery}/tools/als-reconstruction/scripts/pipeline/bootstrap_project.py',
                        'make-bundle', bundle], capture_output=True, text=True)
    print(r.stdout[-2000:], r.stderr[-2000:])
    if r.returncode != 0:
        raise SystemExit('make-bundle failed')
    for d in ('DDC', 'package', 'session'):
        os.makedirs(f'{attempt}/{d}')
    package_out = f'{attempt}/package'
    with open(f'{attempt}/session/request.md', 'w', encoding='utf-8', newline='\n') as f:
        f.write(request_text(attempt, target, port, bundle, package_out))
    deny = []
    for p in FORBIDDEN:
        unix = '//' + p[0].lower() + p[2:]
        deny += [f'Read({unix}/**)', f'Edit({unix}/**)', f'Write({unix}/**)']
    # Emit runner permission denials file (session/settings.json).
    with open(f'{attempt}/session/settings.json', 'w', encoding='utf-8', newline='\n') as f:
        json.dump({'permissions': {'deny': deny}}, f, indent=1)
    env = {'ALSR_BUNDLE': bundle, 'ALS_SOURCE': 'D:/does-not-exist/ALS-Refactored', 'ALSR_DDC': f'{attempt}/DDC',
           'ALSR_RAW_EVIDENCE': 'D:/does-not-exist/raw', 'ALSR_RAW_POSTLOAD_EVIDENCE': 'D:/does-not-exist/raw_postload',
           'MSYS_NO_PATHCONV': '1'}
    with open(f'{attempt}/session/env.json', 'w', encoding='utf-8', newline='\n') as f:
        json.dump(env, f, indent=1)
    build_version = 'D:/EpicGames/UE_5.8/Engine/Build/Build.version'
    record = {
        'prepared': __import__('time').strftime('%Y-%m-%dT%H:%M:%S%z'),
        'commit': head, 'repository': repo, 'delivery_paths': DELIVERY_PATHS, 'delivery_files': files,
        'bundle_manifest_sha256': sha256(f'{bundle}/bundle-manifest.json'),
        'bundle_files': len(json.load(open(f'{bundle}/bundle-manifest.json', encoding='utf-8'))['files']),
        'engine': json.load(open(build_version, encoding='utf-8')) if os.path.exists(build_version) else 'NOT FOUND',
        'python': platform.python_version(), 'target': target, 'port': port,
        'target_initial_inventory': 'does not exist' if not os.path.exists(target) else sorted(os.listdir(target)),
        'request_sha256': sha256(f'{attempt}/session/request.md'), 'env': env, 'forbidden_paths': FORBIDDEN}
    with open(f'{attempt}/workspace.json', 'w', encoding='utf-8', newline='\n') as f:
        json.dump(record, f, indent=1)
    print(json.dumps({k: record[k] for k in ('commit', 'bundle_manifest_sha256', 'bundle_files', 'target_initial_inventory')}))
    print('delivery files:', len(files))


if __name__ == '__main__':
    main()
