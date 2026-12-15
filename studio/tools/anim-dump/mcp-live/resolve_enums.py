"""resolve_enums.py <BlueprintDumps root> <dsl dir> <out dir>
Annotates UserDefinedEnum internal names in MCP DSL: "NewEnumerator4" -> "NewEnumerator4«OnGround»".
An internal name shared by several enums is resolved from the line's hint (SwitchonE_X, or a
Get/Set of a variable named after the enum); still ambiguous -> «A|B|...»."""
import os, re, sys
from collections import defaultdict

dumps, src, dst = sys.argv[1:4]
enums = {}  # E_Gait -> {NewEnumerator0: Walk}
for root, _, files in os.walk(dumps):
    for f in files:
        if not f.endswith("_Dump.txt"):
            continue
        with open(os.path.join(root, f), encoding="utf-8", errors="replace") as fh:
            if "(UserDefinedEnum)" not in fh.readline():
                continue
            fh.seek(0); txt = fh.read()
        m = re.match(r"=== Enum: (\S+) \(UserDefinedEnum\)", txt)
        if m:
            enums[m.group(1)] = {i: d for d, i in re.findall(r"^\s+\d+ = (.+?)  \((\S+)\)$", txt, re.M)}
by_internal = defaultdict(dict)
for e, mp in enums.items():
    for i, d in mp.items():
        by_internal[i][e] = d
hint_names = {e: e[2:] if e.startswith("E_") else e for e in enums}


CORE = {'E_Gait','E_RotationMode','E_MovementMode','E_MovementState','E_Stance','E_MovementDirection'}

def resolve(line, fn=''):
    hints = set(re.findall(r"Switchon(E_\w+)", line))
    for e, short in hint_names.items():
        if fn and re.search(rf"(^|_){re.escape(short)}($|_)", fn):
            hints.add(e)
    for e, short in hint_names.items():
        if re.search(rf"(Get|Set){re.escape(short)}(_|\b|\))", line):
            hints.add(e)

    def sub(m):
        cands = by_internal.get(m.group(1))
        if not cands:
            return m.group(0)
        if len(set(cands.values())) == 1:
            return f'{m.group(0)}«{next(iter(cands.values()))}»'
        pick = [cands[e] for e in hints if e in cands]
        if len(set(pick)) == 1:
            return f"{m.group(0)}«{pick[0]}»"
        core = [f"{e[2:]}.{d}" for e, d in sorted(cands.items()) if e in CORE]
        return f"{m.group(0)}«{'|'.join(core) if core else '?'}»"

    return re.sub(r'(?<![\w«])"?(NewEnumerator\d+)"?', sub, line)


os.makedirs(dst, exist_ok=True)
n = 0
for f in os.listdir(src):
    lines = open(os.path.join(src, f), encoding="utf-8").read().splitlines()
    # a switch's case labels (:NewEnumeratorN) take the hint of the nearest switch above
    out, ctx, fn = [], "", ""
    for ln in lines:
        if ln.startswith("## "):
            fn = ln[3:].split(".")[0].strip()
        if "Switchon" in ln:
            ctx = " ".join(re.findall(r"Switchon\w+", ln))
        r = resolve(ln + " " + ctx if ln.lstrip().startswith("(:NewEnumerator") else ln, fn)
        if r != ln and ln.lstrip().startswith("(:NewEnumerator"):
            r = r[: len(r) - len(ctx) - 1]
        out.append(r)
        n += r != ln
    open(os.path.join(dst, f), "w", encoding="utf-8").write("\n".join(out) + "\n")
print(f"{len(enums)} enums; annotated {n} lines -> {dst}")
for e, mp in sorted(enums.items()):
    print(f"  {e}: " + ", ".join(f"{i}={d}" for i, d in mp.items() if d != "E MAX"))
