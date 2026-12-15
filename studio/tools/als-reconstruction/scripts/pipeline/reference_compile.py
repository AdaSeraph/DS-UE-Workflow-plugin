"""Compile every RECONSTRUCT Blueprint of the Reference project in memory and record the compiler's messages.

Usage: py -3 reference_compile.py [port] [out_file]

The recorded messages are the specification for the target's compile: normalize_recipes.py writes them into each
Blueprint recipe as "expected_compile_messages", and pipeline.py fails a target compile that produces a message the
reference does not (or misses one it does). Found necessary at runtime: B_Als_Character compiled in the target with
"Camera settings must be set!" (its Camera component had lost its settings) and was still counted as compiled.

Nothing is saved: Blueprints are compiled in the Reference editor's memory only. The Reference project's content is
hashed before and after and must stay byte-identical to the pinned checkout; stop the editor with
stop_editor.py --discard-unsaved afterwards (a compile can mark packages dirty).
"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from mcp_client import Mcp  # noqa: E402
from export_reference import tree_hash, REFERENCE_CONTENT, PIN_CONTENT  # noqa: E402

PKG = os.path.normpath(os.path.join(HERE, '..', '..'))
GR = 'ALSAgentBridge.ALSBridgeGraphToolset'
DEFAULT_OUT = 'D:/ALSRecon/evidence/reference/compile_messages.json'


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    port = int(args[0]) if args else 8011
    out = args[1] if len(args) > 1 else DEFAULT_OUT
    plan = json.load(open(os.path.join(PKG, 'spec', 'build-plan.json'), encoding='utf-8'))
    sources = [it['source'] for s in plan['stages'] for it in s['items'] if 'Blueprint' in (it.get('class') or '')]
    if not sources:
        raise SystemExit('NOT ASSESSED: the build plan lists no Blueprint items')
    pin = tree_hash(PIN_CONTENT)
    before = tree_hash(REFERENCE_CONTENT)
    if before != pin:
        raise SystemExit('Reference content differs from the pin before compiling; refusing to record messages.')
    mcp = Mcp(port=port)
    messages, issues = {}, []
    for i in range(0, len(sources), 10):
        batch = sources[i:i + 10]
        r = mcp.bridge(GR, 'CompileBlueprints', {'assetPaths': batch})
        data = r.get('Data') if isinstance(r.get('Data'), dict) else {}
        for s in batch:
            got = data.get(s)
            if got is None:
                issues.append(f'{s}: no compile result')
            messages[s] = got
        print(f'compiled {min(i + 10, len(sources))}/{len(sources)} {r.get("Status")}', flush=True)
    after = tree_hash(REFERENCE_CONTENT)
    unchanged = after == before
    json.dump({'generated_by': 'reference_compile.py', 'at': time.strftime('%Y-%m-%dT%H:%M:%S'),
               'reference_content_unchanged': unchanged, 'issues': issues, 'messages': messages},
              open(out, 'w', encoding='utf-8'), indent=1)
    with_messages = {k: v for k, v in messages.items() if v}
    print(f'{len(messages)} Blueprints, {len(with_messages)} with messages, issues {len(issues)}; content unchanged: {unchanged}')
    for k, v in with_messages.items():
        print(' ', k, v[:3])
    if not unchanged or issues:
        sys.exit(1)


if __name__ == '__main__':
    main()
