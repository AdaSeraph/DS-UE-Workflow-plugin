"""Packaged runtime smoke test without the editor bridge (acceptance: "a packaged runtime smoke test without the editor
bridge").

Usage: py -3 package_smoke.py <ProjectDir> [--skip-build] [--seconds 60] [--out <Dir>]
(--out puts stage, archive and evidence under <Dir>/stage, <Dir>/archive, <Dir>/evidence instead of the defaults below.)

0. Stages a packaging copy of the project in D:/ALSRecon/package-stage/<Project>/: Content, Config, Source and the ALS
   plugin (code + inputs), with a .uproject that does not list the toolchain plugins (ALSAgentBridge,
   ModelContextProtocol, ToolsetRegistry, AllToolsets) and without Plugins/ALSAgentBridge. The cooker runs the editor
   target, so in the project itself it would load the toolchain (and GameFeatures through AllToolsets, whose missing
   GameFeatureData scan rule fails the cook); the staged project proves the game builds, cooks and runs without it.
1. RunUAT BuildCookRun (Win64 Development, cook + stage + pak) of the staged project into D:/ALSRecon/package/<Project>/.
   The cook and UnrealPak connect to the editors' running zenserver at 127.0.0.1:8558 (BuildCookRun -NoZenAutoLaunch,
   UAT's own setting): UE 5.8 reaches an auto-launched local zenserver only at [::1], and on a host where TCP
   connections to ::1 are refused (2026-10-03: WSAEACCES for every port and process) the cook cannot reach it ("Failed
   to delete oplog on the ZenServer"). Without a zenserver answering at 127.0.0.1:8558 the result is NOT ASSESSED.
2. Checks the staged build contains no ALSAgentBridge / ModelContextProtocol / ToolsetRegistry module or plugin
   descriptor (the bridge is editor-only; a build that carries it would not prove the runtime stands alone).
3. Starts the packaged game (default map = reconstructed L_Als_Playground, game mode = reconstructed B_Als_GameMode),
   prints the ALS character's state and every audio component's sound and active flag with GetAll, takes a screenshot,
   lets it run, then closes it (by its own process id).
4. Reads the game log: the map loaded, the ALS character was spawned and possessed, the reconstructed ambient MetaSound
   (MS_Als_Background) is held by an active audio component, no error or fatal lines.
Result: D:/ALSRecon/evidence/package/<timestamp>/result.json (PASS / FAIL with reasons; NOT ASSESSED if the build failed).
"""
import json
import os
import re
import subprocess
import sys
import time

ENGINE = os.environ.get('UE_ROOT', 'D:/EpicGames/UE_5.8')
ZEN_IPV4 = '127.0.0.1:8558'


def zen_reachable(host=ZEN_IPV4):
    """Whether the zenserver answers its health endpoint at host (the editors start it with the shared DDC root)."""
    import urllib.request
    try:
        with urllib.request.urlopen(f'http://{host}/health/', timeout=5) as r:
            return r.status == 200
    except OSError:
        return False
OUT_ROOT = 'D:/ALSRecon/package'
EVIDENCE = 'D:/ALSRecon/evidence/package'
EDITOR_ONLY = ('ALSAgentBridge', 'ModelContextProtocol', 'ToolsetRegistry', 'AllToolsets')
STAGE_ROOT = 'D:/ALSRecon/package-stage'
STAGED = ('Content', 'Config', 'Source', 'Plugins/ALS')
SKIP_DIRS = {'Binaries', 'Intermediate', 'Saved', 'DerivedDataCache'}
DDC = os.environ.get('ALSR_DDC', 'D:/ALSRecon/DDC')  # same as launch_editor.py


def stage(project_dir, name, stage_root=STAGE_ROOT):
    """Mirror the project's runtime parts into the stage (changed files copied, files gone from the project removed;
    the stage is a build area, not evidence) and write a .uproject without the toolchain plugins."""
    import shutil
    dst_root = os.path.join(stage_root, name)
    wanted = set()
    for part in STAGED:
        src = os.path.join(project_dir, *part.split('/'))
        for r, dirs, files in os.walk(src):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            for f in files:
                s = os.path.join(r, f)
                rel = os.path.relpath(s, project_dir)
                wanted.add(rel)
                d = os.path.join(dst_root, rel)
                if not os.path.exists(d) or os.path.getsize(d) != os.path.getsize(s) or os.path.getmtime(d) < os.path.getmtime(s):
                    os.makedirs(os.path.dirname(d), exist_ok=True)
                    shutil.copy2(s, d)
    for part in STAGED:
        base = os.path.join(dst_root, *part.split('/'))
        for r, dirs, files in os.walk(base):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            for f in files:
                if os.path.relpath(os.path.join(r, f), dst_root) not in wanted:
                    os.remove(os.path.join(r, f))
    with open(os.path.join(project_dir, name + '.uproject'), encoding='utf-8') as f:
        uproject = json.load(f)
    removed = [p['Name'] for p in uproject.get('Plugins', []) if p['Name'] in EDITOR_ONLY]
    uproject['Plugins'] = [p for p in uproject.get('Plugins', []) if p['Name'] not in EDITOR_ONLY]
    with open(os.path.join(dst_root, name + '.uproject'), 'w', encoding='utf-8') as f:
        json.dump(uproject, f, indent='\t')
    return dst_root, removed


def main():
    project_dir = sys.argv[1].rstrip('/\\')
    name = os.path.basename(project_dir)
    uproject = os.path.join(project_dir, name + '.uproject')
    seconds = int(sys.argv[sys.argv.index('--seconds') + 1]) if '--seconds' in sys.argv else 60
    # --out <dir>: stage, archive and evidence under <dir> instead of the shared D:/ALSRecon roots (the fresh-session
    # acceptance may not write to D:/ALSRecon/package* or D:/ALSRecon/evidence).
    out = sys.argv[sys.argv.index('--out') + 1] if '--out' in sys.argv else None
    stage_root = os.path.join(out, 'stage') if out else STAGE_ROOT
    run_dir = os.path.join(os.path.join(out, 'evidence') if out else EVIDENCE, time.strftime('%Y%m%dT%H%M%S'))
    os.makedirs(run_dir, exist_ok=True)
    archive = os.path.join(os.path.join(out, 'archive') if out else OUT_ROOT, name)
    result = {'project': uproject, 'archive': archive, 'checks': {}, 'issues': []}
    if '--skip-build' not in sys.argv:
        staged_dir, removed = stage(project_dir, name, stage_root)
        result['staged_project'] = staged_dir
        result['toolchain_plugins_removed_from_uproject'] = removed
        uproject = os.path.join(staged_dir, name + '.uproject')

    if '--skip-build' not in sys.argv:
        if not zen_reachable():
            result['issues'].append(f'no zenserver answers at {ZEN_IPV4} (start the editors with launch_editor.py first)')
            result['status'] = 'NOT ASSESSED'
            json.dump(result, open(os.path.join(run_dir, 'result.json'), 'w', encoding='utf-8'), indent=1)
            print('NOT ASSESSED:', result['issues'][-1], run_dir)
            sys.exit(2)
        result['zen'] = ZEN_IPV4
        cmd = [os.path.join(ENGINE, 'Engine', 'Build', 'BatchFiles', 'RunUAT.bat'), 'BuildCookRun', f'-project={uproject}',
               '-noP4', '-platform=Win64', '-clientconfig=Development', '-build', '-cook', '-stage', '-pak', '-archive',
               f'-archivedirectory={archive}', '-unattended', '-utf8output',
               # UAT's own setting: the cook and UnrealPak connect to the zenserver at this address (not [::1]).
               f'-NoZenAutoLaunch={ZEN_IPV4}', f'-AdditionalIoStoreOptions=-NoZenAutoLaunch={ZEN_IPV4}']
        # The staged project has its own editor target (without the toolchain plugins), which the cook runs; it is built
        # here, so no -nocompileeditor.
        # The cook uses the same DDC root as the editors (launch_editor.py). Without it the cook finds the editors'
        # zenserver on port 8558 with another data dir, shuts it down and starts its own; a running editor then restarts
        # zenserver on its data dir and the cook's oplog is gone before staging (2026-10-02, run 20261002T033918).
        env = dict(os.environ)
        env['UE-LocalDataCachePath'] = DDC
        result['ddc'] = DDC
        log_path = os.path.join(run_dir, 'buildcookrun.log')
        with open(log_path, 'w', encoding='utf-8', errors='replace') as log:
            code = subprocess.call(cmd, stdout=log, stderr=subprocess.STDOUT, env=env)
        with open(log_path, encoding='utf-8', errors='replace') as f:
            restarts = [line.strip() for line in f if 'Requesting shut down of zenserver' in line]
        if restarts:
            result['issues'].append(f'the cook restarted the shared zenserver (running editors lose their DDC connection): {restarts}')
        result['checks']['build_cook_stage'] = 'PASS' if code == 0 else 'FAIL'
        if code != 0:
            result['issues'].append(f'BuildCookRun exit code {code} (see buildcookrun.log)')
            result['status'] = 'NOT ASSESSED'
            json.dump(result, open(os.path.join(run_dir, 'result.json'), 'w', encoding='utf-8'), indent=1)
            print('NOT ASSESSED: build failed', run_dir)
            sys.exit(2)

    game_root = os.path.join(archive, 'Windows')
    exe = os.path.join(game_root, name + '.exe')
    if not os.path.exists(exe):
        result['issues'].append(f'no packaged executable at {exe}')
        result['status'] = 'NOT ASSESSED'
        json.dump(result, open(os.path.join(run_dir, 'result.json'), 'w', encoding='utf-8'), indent=1)
        print('NOT ASSESSED: no executable', run_dir)
        sys.exit(2)

    # 2. The bridge and the MCP plugins must not be in the staged build.
    carried = []
    for r, _, files in os.walk(game_root):
        for f in files:
            if any(e in f for e in EDITOR_ONLY):
                carried.append(os.path.relpath(os.path.join(r, f), game_root))
    result['editor_only_files_in_build'] = carried
    result['checks']['no_editor_bridge'] = 'PASS' if not carried else 'FAIL'

    # 3. Run the game once: the -ExecCmds run after the default map has loaded and the player pawn is possessed; they
    # print the ALS character's live state into the log and take a screenshot. The game must stay up for `seconds`.
    log_path = os.path.join(run_dir, 'smoke.log')
    # GetAll prints the values to the log (DisplayAll only draws them on the HUD, which the log check cannot see).
    cmds = ('GetAll B_Als_Character_C LocomotionMode, GetAll B_Als_Character_C OverlayMode, '
            'GetAll B_Als_PlayerController_C Pawn, GetAll AudioComponent Sound, GetAll AudioComponent bIsActive, '
            'HighResShot 1280x720')
    proc = subprocess.Popen([exe, '-windowed', '-ResX=1280', '-ResY=720', '-log', f'-abslog={log_path}', '-unattended',
                             f'-ExecCmds={cmds}'])  # audio on: the ambient MetaSound must play
    time.sleep(seconds)
    alive = proc.poll() is None
    # The archive's ALSRTarget.exe is a bootstrap launcher that starts the game binary as a child: stop the whole tree
    # by the launcher's own process id (terminating only the launcher left the game running and locking the archive,
    # 2026-10-02), then make sure no process of this archive is left.
    subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'], capture_output=True)
    try:
        proc.wait(timeout=30)
    except subprocess.TimeoutExpired:
        proc.kill()
    left = subprocess.run(['powershell', '-NoProfile', '-Command',
                           f"Get-Process | Where-Object {{ $_.Path -like '{os.path.abspath(game_root)}*' }} | "
                           "ForEach-Object { $_.Id }"], capture_output=True, text=True).stdout.split()
    result['game_processes_left'] = left
    if left:
        result['issues'].append(f'game processes still running from {game_root} after stopping the tree: {left}')
    result['checks']['game_stopped'] = 'PASS' if not left else 'FAIL'
    result['checks']['game_stays_up'] = 'PASS' if alive else 'FAIL'
    if not alive:
        result['issues'].append(f'the game exited before {seconds} s (exit code {proc.returncode})')
    shots = []
    for r, _, files in os.walk(os.path.join(game_root, name, 'Saved')):
        shots += [os.path.join(r, f) for f in files if f.lower().endswith('.png')]
    if shots:
        newest = max(shots, key=os.path.getmtime)
        dst = os.path.join(run_dir, 'packaged_' + os.path.basename(newest))
        with open(newest, 'rb') as src, open(dst, 'wb') as out:
            out.write(src.read())
        result['screenshot'] = dst
    result['checks']['screenshot'] = 'PASS' if shots else 'FAIL'

    # 4. Log checks.
    text = open(log_path, encoding='utf-8', errors='replace').read() if os.path.exists(log_path) else ''
    result['checks']['map_loaded'] = 'PASS' if re.search(r'LoadMap.*L_Als_Playground|Browse: .*L_Als_Playground', text) else 'FAIL'
    # GetAll prints "<n>) <Class> <Object path>.<Property> = <value>" for each live instance.
    state = [l.strip() for l in text.splitlines() if re.search(r'B_Als_(Character|PlayerController)_C_\d+\.(LocomotionMode|OverlayMode|Pawn) =', l)]
    result['live_state'] = state
    possessed = any('.Pawn =' in l and 'B_Als_Character_C' in l for l in state)
    grounded = any('LocomotionMode' in l and 'Grounded' in l for l in state)
    result['checks']['als_character_possessed'] = 'PASS' if possessed else 'FAIL'
    result['checks']['als_character_grounded'] = 'PASS' if grounded else 'FAIL'
    # The level's ambient sound is the reconstructed MetaSound source MS_Als_Background (user decision 2026-10-02:
    # MetaSounds are reconstructed): its audio component must hold it and be active in the packaged game.
    audio = [l.strip() for l in text.splitlines() if re.search(r'AudioComponent\S*\.(Sound|bIsActive) =', l)]
    result['audio_state'] = audio[:40]
    ambient = [l for l in audio if '.Sound =' in l and 'MS_Als_Background' in l]
    owner = ambient[0].split('.Sound =')[0].split(' ')[-1] if ambient else None
    active = owner is not None and any((owner + '.bIsActive = True') in l for l in audio)
    result['checks']['ambient_metasound_active'] = 'PASS' if ambient and active else 'FAIL'
    errors = [l for l in text.splitlines() if re.search(r'\bError\b|\bFatal\b|Assertion failed', l)]
    result['error_lines'] = errors[:200]
    result['checks']['no_errors'] = 'PASS' if not errors else 'FAIL'
    statuses = list(result['checks'].values())
    result['status'] = 'FAIL' if 'FAIL' in statuses else 'NOT ASSESSED' if 'NOT ASSESSED' in statuses else 'PASS'
    json.dump(result, open(os.path.join(run_dir, 'result.json'), 'w', encoding='utf-8'), indent=1)
    print(result['status'], json.dumps(result['checks']), run_dir)
    sys.exit(0 if result['status'] == 'PASS' else 1)


if __name__ == '__main__':
    main()
