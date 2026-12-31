"""Start the fresh-session acceptance (requirement H) as a new, headless agent session (operator step).

Usage: py -3 run_h_session.py <AttemptDir> [--runner <cli path>] [--max-turns 400]

Runs `<runner> -p <session/request.md>` detached, with the working directory <AttemptDir>/delivery (so only the
delivery's skill and agent load and no project AGENTS.md, hooks or memory of another project apply), the environment
from session/env.json and the permission denials from session/settings.json. Every message and tool call is streamed
to session/stream.jsonl (stream-json), stderr to session/stderr.log; session/run.json records the command, PID and start.
The session is a new conversation: it receives the request text and nothing else from the operator.
Refuses to start (and leaves the attempt unused) when `<runner> auth status` does not report a login.
"""
import json
import os
import subprocess
import sys
import time


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    opts = {k: sys.argv[sys.argv.index(k) + 1] for k in ('--runner', '--max-turns') if k in sys.argv}
    for v in opts.values():
        if v in args:
            args.remove(v)
    attempt = args[0].replace('\\', '/').rstrip('/')
    runner = opts.get('--runner') or os.environ.get('ALSR_AGENT_CLI', '')
    if not runner:
        raise SystemExit('pass --runner <headless agent CLI> or set ALSR_AGENT_CLI')
    session = f'{attempt}/session'
    if os.path.exists(f'{session}/run.json'):
        raise SystemExit(f'{session}/run.json exists: this attempt was started already')
    # Pre-flight: a logged-out CLI ends the session at its first turn (attempt-1, 2026-10-02) and burns the attempt.
    status = subprocess.run([runner, 'auth', 'status'], capture_output=True, text=True)
    try:
        logged_in = json.loads(status.stdout).get('loggedIn') is True
    except ValueError:
        logged_in = False
    if not logged_in:
        raise SystemExit(f'runner auth status: not logged in ({status.stdout.strip()[:200]}); log in first, attempt not started')
    request = open(f'{session}/request.md', encoding='utf-8').read()
    env = dict(os.environ)
    env.update(json.load(open(f'{session}/env.json', encoding='utf-8')))
    cmd = [runner, '-p', request, '--output-format', 'stream-json', '--verbose',
           '--settings', f'{session}/settings.json', '--permission-mode', 'bypassPermissions',
           '--max-turns', opts.get('--max-turns', '400')]
    out = open(f'{session}/stream.jsonl', 'w', encoding='utf-8')
    err = open(f'{session}/stderr.log', 'w', encoding='utf-8')
    flags = getattr(subprocess, 'DETACHED_PROCESS', 0) | getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0)
    proc = subprocess.Popen(cmd, cwd=f'{attempt}/delivery', env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                            creationflags=flags)
    run = {'started': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'pid': proc.pid, 'cwd': f'{attempt}/delivery',
           'command': [c if c != request else '<session/request.md>' for c in cmd],
           'env_overrides': json.load(open(f'{session}/env.json', encoding='utf-8'))}
    with open(f'{session}/run.json', 'w', encoding='utf-8', newline='\n') as f:
        json.dump(run, f, indent=1)
    print(json.dumps(run, indent=1))


if __name__ == '__main__':
    main()
