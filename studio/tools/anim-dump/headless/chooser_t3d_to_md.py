"""Turn ChooserTable T3D (from export_anim_assets.py) into Markdown decision tables.

  python -I chooser_t3d_to_md.py [--enums <dir of UserDefinedEnum .t3d>] <file.t3d> [...] > tables.md

--enums maps a UserDefinedEnum's internal names (E_Gait::NewEnumerator1) to its display names
(Run); without it the internal names are printed as they are.

One table per ChooserTable object in the file (the root and every nested chooser).
Columns: one per ColumnsStructs entry, headed "<ColumnType>: <binding>"; rows: one per
ResultsStructs entry, cells taken from that column's RowValues / RowValuesWithAny.
A column whose row array could not be found is headed "(rows not found)" and its cells are
"?" — never blank, so an unparsed column cannot read as "Any".
"""
import re
import sys

BEGIN = re.compile(r'^\s*Begin Object Class=/Script/Chooser\.ChooserTable Name="([^"]+)"')
REOPEN = re.compile(r'^\s*Begin Object Name="([^"]+)"')
OTHER = re.compile(r'^\s*Begin Object')
END = re.compile(r'^\s*End Object')
ENUMS = {}
ASSIGN = re.compile(r'^\s*(ColumnsStructs|ResultsStructs|DisabledRows)\((\d+)\)=(.*)$')
FALLBACK = re.compile(r'^\s*FallbackResult=(.*)$')


def split_top(s):
    """Split s on commas that are not inside (), "" ."""
    out, depth, cur, q = [], 0, [], False
    for ch in s:
        if ch == '"':
            q = not q
        elif not q and ch == '(':
            depth += 1
        elif not q and ch == ')':
            depth -= 1
        if ch == ',' and depth == 0 and not q:
            out.append(''.join(cur)); cur = []
        else:
            cur.append(ch)
    if cur:
        out.append(''.join(cur))
    return out


def field(body, name):
    """Value of name=... at the top level of a (k=v,...) body."""
    for part in split_top(body):
        if part.startswith(name + '='):
            return part[len(name) + 1:]
    return None


def strip_parens(s):
    s = s.strip()
    return s[1:-1] if s.startswith('(') and s.endswith(')') else s


def short_asset(s):
    m = re.findall(r"'[^']*?([A-Za-z0-9_]+)'", s)
    if m:
        return m[-1].split('.')[-1]
    m = re.search(r'\.([A-Za-z0-9_]+)\(', s)
    return m.group(1) if m else s[:60]


def binding(body):
    m = re.search(r'PropertyBindingChain=\(([^)]*)\)', body)
    if not m:
        return '?'
    # UserDefinedStruct members are serialized as Name_<n>_<32-hex GUID>; keep the name.
    return '.'.join(re.sub(r'_\d+_[0-9A-F]{32}$', '', x.strip('"')) for x in m.group(1).split(','))


def cell(v):
    v = v.strip()
    if v in ('', '()', 'MatchAny'):
        return 'Any'
    if v in ('MatchTrue', 'MatchFalse'):
        return v[5:].lower()
    if v.startswith('(Min=') or v.startswith('(Max=') or v.startswith('(bNo'):
        body = strip_parens(v)
        num = lambda x: ('%g' % float(x)) if x is not None else None
        lo = '-∞' if field(body, 'bNoMin') == 'True' else (num(field(body, 'Min')) or '0')
        hi = '+∞' if field(body, 'bNoMax') == 'True' else (num(field(body, 'Max')) or '0')
        return f'[{lo}, {hi}]'
    if v.startswith('(Data=(AnimAsset='):
        return 'pose match'
    m = re.match(r'\(Value=(\d+)\)$', v)
    if m:
        return f'mask {m.group(1)}'
    m = re.match(r'\(Value="([^"]*)"\)$', v)
    if m:
        return m.group(1)
    if v.startswith('(Value=') and 'ValueName=' in v:
        v = '(' + v[v.index('ValueName='):]
    if v.startswith('(ValueName='):
        body = strip_parens(v)
        name = (field(body, 'ValueName') or '?').strip('"')
        name = ENUMS.get(name, name.split('::')[-1])
        comp = field(body, 'Comparison')
        if comp == 'MatchAny':
            return 'Any'
        return ('≠ ' if comp == 'MatchNotEqual' else '') + name
    tags = re.findall(r'TagName="([^"]+)"', v)
    if tags:
        return ' / '.join(t.split('.')[-1] for t in tags)
    return v.replace('|', '\\|')[:40]


def column(raw):
    ctype = re.match(r'/Script/[A-Za-z]+\.([A-Za-z]+)', raw)
    ctype = ctype.group(1) if ctype else '?'
    body = raw[raw.index('(') + 1:-1] if '(' in raw else ''
    rows = field(body, 'RowValuesWithAny') or field(body, 'RowValues')
    cells = [cell(c) for c in split_top(strip_parens(rows))] if rows is not None else None
    head = f'{ctype}: {binding(body)}'
    if field(body, 'bDisabled') == 'True':
        head += ' (disabled)'
    return head, cells


def tables(path):
    """T3D declares sub-objects (Begin Object Class=... Name=X) and defines them later
    (Begin Object Name=X); a stack keeps every property on the object it belongs to."""
    byname, out, stack = {}, [], []
    for line in open(path, encoding='utf-8', errors='replace'):
        m = BEGIN.match(line)
        if m:
            t = byname.get(m.group(1))
            if t is None:
                t = {'name': m.group(1), 'ColumnsStructs': {}, 'ResultsStructs': {}, 'DisabledRows': {}, 'fallback': None}
                byname[m.group(1)] = t
                out.append(t)
            stack.append(t)
            continue
        m = REOPEN.match(line)
        if m:
            stack.append(byname.get(m.group(1)))
            continue
        if OTHER.match(line):
            stack.append(None)
            continue
        if END.match(line):
            if stack:
                stack.pop()
            continue
        cur = stack[-1] if stack else None
        if cur is None:
            continue
        a = ASSIGN.match(line)
        if a:
            cur[a.group(1)][int(a.group(2))] = a.group(3)
            continue
        f = FALLBACK.match(line)
        if f:
            cur['fallback'] = short_asset(f.group(1))
    return out


def res(t, r):
    raw = t['ResultsStructs'].get(r)
    return f'`{short_asset(raw)}`' if raw else '(empty result)'


def render(t):
    cols = [column(t['ColumnsStructs'][i]) for i in sorted(t['ColumnsStructs'])]
    # T3D omits array elements equal to the default (an empty result), so size by the highest index seen.
    idx = list(t['ResultsStructs']) + [len(c) - 1 for _, c in cols if c]
    n = max(idx) + 1 if idx else 0
    lines = [f"### `{t['name']}` — {len(cols)} columns × {n} rows" + (f", fallback `{t['fallback']}`" if t['fallback'] else '')]
    if not cols and not n:
        return '\n'.join(lines + ['', '(empty)', ''])
    heads = [h if c is not None else f'{h} (rows not found)' for h, c in cols]
    lines += ['', '| # | ' + ' | '.join(heads) + ' | Result |', '|' + '---|' * (len(heads) + 2)]
    for r in range(n):
        vals = [(c[r] if c is not None and r < len(c) else '?') for _, c in cols]
        dis = ' (disabled)' if t['DisabledRows'].get(r, 'False') == 'True' else ''
        lines.append(f'| {r}{dis} | ' + ' | '.join(vals) + f" | {res(t, r)} |")
    return '\n'.join(lines + [''])


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    args = sys.argv[1:]
    if args[:1] == ['--enums']:
        import glob, os
        for e in glob.glob(os.path.join(args[1], '**', '*.t3d'), recursive=True):
            ename = os.path.splitext(os.path.basename(e))[0]
            txt = open(e, encoding='utf-8', errors='replace').read()
            for key, disp in re.findall(r'\("?(NewEnumerator\d+)"?,\s*NSLOCTEXT\([^,]*,[^,]*,\s*"([^"]*)"\)\)', txt):
                ENUMS[f'{ename}::{key}'] = disp
            for key, disp in re.findall(r'\("?(NewEnumerator\d+)"?,\s*INVTEXT\("([^"]*)"\)\)', txt):
                ENUMS[f'{ename}::{key}'] = disp
        args = args[2:]
    if not args:
        sys.exit(__doc__)
    for p in args:
        for t in tables(p):
            print(render(t))
