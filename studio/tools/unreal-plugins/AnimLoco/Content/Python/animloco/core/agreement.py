"""How well motion alone recovers the role a well-named pack declares: for every clip whose name gives a
role, compare the motion-only label. Use it on a pack with trusted names (e.g. GASP) before trusting
motion labels on a pack without them.

python agreement.py <manifest.json>
"""
import json, sys
from collections import Counter, defaultdict

man = json.load(open(sys.argv[1], encoding="utf-8"))["anims"]
rows = defaultdict(Counter)
capn = caph = 0
for a in man:
    nr = a["name"][1]
    if nr:
        rows[nr][a["motion"][1] or "(none)"] += 1
        capn += 1
        caph += a["motion"][0] == a["name"][0]
tot = hit = 0
print(f"{'name role':<18}{'n':>5}{'motion agrees':>15}   motion said instead")
for role, c in sorted(rows.items(), key=lambda kv: -sum(kv[1].values())):
    n = sum(c.values())
    ok = c.get(role, 0)
    tot, hit = tot + n, hit + ok
    other = ", ".join(f"{k} {v}" for k, v in c.most_common() if k != role)[:90]
    print(f"{role:<18}{n:>5}{ok / n:>14.0%}   {other}")
print(f"{'all named clips':<18}{tot:>5}{(hit / tot if tot else 0):>14.0%}   (role)")
print(f"{'':<18}{capn:>5}{(caph / capn if capn else 0):>14.0%}   (capability: locomotion / jump / roll / slide / combat / traversal / other)")
