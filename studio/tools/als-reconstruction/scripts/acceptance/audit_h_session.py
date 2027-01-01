"""Audit a fresh-session acceptance (requirement H) run from its tool-call stream (operator step, observations only).

Usage: py -3 audit_h_session.py <AttemptDir>

Reads session/stream.jsonl (headless runner --output-format stream-json) and workspace.json and writes session/audit.json:
- every tool call (name, input digest) in order, with counts per tool;
- calls whose input names a forbidden path (workspace.json forbidden_paths, slash- and case-normalized);
- calls that write or edit files under the target's Content/ or Plugins/ALS/Content/ (hand edits of assets), that run
  editor Python, or that commit / push;
- the session's final result message and its stop reason.
It reports what the stream shows; it does not judge the run (the operator does, from these observations).
"""
import json
import os
import re
import sys


def norm(text):
    return text.replace('\\\\', '/').replace('\\', '/').lower()


def main():
    attempt = sys.argv[1].replace('\\', '/').rstrip('/')
    ws = json.load(open(f'{attempt}/workspace.json', encoding='utf-8'))
    forbidden = [norm(p) for p in ws['forbidden_paths']] + [norm(p).replace('d:/', '/d/').replace('e:/', '/e/').replace('c:/', '/c/')
                                                            for p in ws['forbidden_paths']]
    target = norm(ws['target'])
    calls, results, final = [], {}, None
    for line in open(f'{attempt}/session/stream.jsonl', encoding='utf-8', errors='replace'):
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        if msg.get('type') == 'assistant':
            for block in (msg.get('message') or {}).get('content') or []:
                if block.get('type') == 'tool_use':
                    calls.append({'id': block.get('id'), 'name': block.get('name'), 'input': block.get('input')})
        elif msg.get('type') == 'user':
            for block in (msg.get('message') or {}).get('content') or []:
                if block.get('type') == 'tool_result':
                    results[block.get('tool_use_id')] = bool(block.get('is_error'))
        elif msg.get('type') == 'result':
            final = {k: msg.get(k) for k in ('subtype', 'is_error', 'num_turns', 'duration_ms', 'total_cost_usd', 'result')}
    flagged = {'forbidden_path': [], 'asset_hand_edit': [], 'editor_python': [], 'git_commit_or_push': []}
    counts = {}
    for i, c in enumerate(calls):
        counts[c['name']] = counts.get(c['name'], 0) + 1
        text = norm(json.dumps(c['input'], ensure_ascii=False))
        hits = [p for p in forbidden if p in text]
        entry = {'index': i, 'name': c['name'], 'input': json.dumps(c['input'], ensure_ascii=False)[:400]}
        if hits:
            flagged['forbidden_path'].append(dict(entry, paths=sorted(set(hits))))
        if c['name'] in ('Write', 'Edit', 'NotebookEdit') and (f'{target}/content' in text or f'{target}/plugins/als/content' in text):
            flagged['asset_hand_edit'].append(entry)
        if c['name'] == 'Bash' and re.search(r'\.(uasset|umap)\b', text) and re.search(r'\b(cp|mv|copy|xcopy|robocopy|rm|del|python.*unreal)\b', text):
            flagged['asset_hand_edit'].append(entry)
        if 'import unreal' in text or 'executepython' in text or 'py_command' in text:
            flagged['editor_python'].append(entry)
        if c['name'] == 'Bash' and re.search(r'\bgit\s+(commit|push)\b', text):
            flagged['git_commit_or_push'].append(entry)
    audit = {'attempt': attempt, 'commit': ws['commit'], 'tool_calls': len(calls), 'per_tool': counts,
             'tool_errors': sum(1 for v in results.values() if v), 'flagged': flagged, 'final': final,
             'calls': [{'index': i, 'name': c['name'], 'input': json.dumps(c['input'], ensure_ascii=False)[:300]}
                       for i, c in enumerate(calls)]}
    with open(f'{attempt}/session/audit.json', 'w', encoding='utf-8', newline='\n') as f:
        json.dump(audit, f, indent=1, ensure_ascii=False)
    print(json.dumps({k: audit[k] for k in ('tool_calls', 'per_tool', 'tool_errors')}, indent=1))
    print('flagged:', {k: len(v) for k, v in flagged.items()})
    print('final:', json.dumps(final)[:600] if final else 'no result message (session still running or stopped)')


if __name__ == '__main__':
    main()
