"""Evidence that projects the reconstruction must not touch are unchanged (requirement A3).

Usage:
  py -3 source_guard.py snapshot <name> <root>     # writes D:/ALSRecon/evidence/guard/<name>.json
  py -3 source_guard.py verify <name>              # re-hashes the same root and lists every added/removed/changed file

Hashes every file under <root> except directories an editor rewrites merely by opening the project (Saved, Intermediate,
DerivedDataCache). Also records the newest modification time of the hashed files, so a snapshot taken after work began
still shows whether anything was modified before it. Read-only: it never writes under <root>.
"""
import hashlib
import json
import os
import sys
import time

GUARD = 'D:/ALSRecon/evidence/guard'
VOLATILE = {'Saved', 'Intermediate', 'DerivedDataCache'}


def scan(root):
    files = {}
    newest = (0.0, None)
    for r, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in VOLATILE]
        for n in names:
            p = os.path.join(r, n)
            h = hashlib.sha256()
            with open(p, 'rb') as f:
                for chunk in iter(lambda: f.read(1 << 20), b''):
                    h.update(chunk)
            rel = os.path.relpath(p, root).replace(os.sep, '/')
            m = os.path.getmtime(p)
            files[rel] = {'sha256': h.hexdigest(), 'size': os.path.getsize(p), 'mtime': m}
            if m > newest[0]:
                newest = (m, rel)
    return files, newest


def main():
    mode, name = sys.argv[1], sys.argv[2]
    path = os.path.join(GUARD, name + '.json')
    if mode == 'snapshot':
        root = sys.argv[3]
        files, newest = scan(root)
        os.makedirs(GUARD, exist_ok=True)
        json.dump({'root': root, 'taken': time.strftime('%Y-%m-%dT%H:%M:%S'), 'excluded_dirs': sorted(VOLATILE),
                   'files': files, 'newest_mtime': time.strftime('%Y-%m-%dT%H:%M:%S', time.localtime(newest[0])),
                   'newest_file': newest[1]}, open(path, 'w', encoding='utf-8'), indent=1)
        print(f'{name}: {len(files)} files hashed; newest modification {time.ctime(newest[0])} ({newest[1]})')
        return
    snap = json.load(open(path, encoding='utf-8'))
    files, _ = scan(snap['root'])
    old = snap['files']
    added = sorted(files.keys() - old.keys())
    removed = sorted(old.keys() - files.keys())
    changed = sorted(k for k in files.keys() & old.keys() if files[k]['sha256'] != old[k]['sha256'])
    print(f'{name}: {len(files)} files; added {len(added)}, removed {len(removed)}, changed {len(changed)} since {snap["taken"]}')
    for k in (added + removed + changed)[:50]:
        print('  ', k)
    status = 'PASS' if files and not (added or removed or changed) else 'FAIL' if (added or removed or changed) else 'NOT ASSESSED'
    record = os.path.join(GUARD, f'{name}.verify.{time.strftime("%Y%m%dT%H%M%S")}.json')
    with open(record, 'w', encoding='utf-8') as f:
        json.dump({'name': name, 'root': snap['root'], 'snapshot_taken': snap['taken'], 'verified': time.strftime('%Y-%m-%dT%H:%M:%S'),
                   'files': len(files), 'added': added, 'removed': removed, 'changed': changed, 'status': status}, f, indent=1)
    print(status, record)
    sys.exit(0 if status == 'PASS' else 1)


if __name__ == '__main__':
    main()
