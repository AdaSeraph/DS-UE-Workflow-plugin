"""Parser for Unreal ExportText struct text: (Key=Value,...) and (Item,...), keeping each value's raw text.

parse(text) -> Value. A Value is a dict (every item keyed), a list (items unkeyed, or a TMap's (Key, Value) pairs), or
a scalar string (quotes removed). Every parsed dict/list is a Node subclass whose .raw is the exact source text of that
value, so a recorded struct value can be passed back to ImportText unchanged.
"""


class Dict(dict):
    raw = ''


class List(list):
    raw = ''


class Str(str):
    raw = ''


def parse(text):
    s = text
    pos = 0

    def ws():
        nonlocal pos
        while pos < len(s) and s[pos] in ' \t\r\n':
            pos += 1

    def quoted():
        nonlocal pos
        pos += 1
        out = []
        while s[pos] != '"':
            if s[pos] == '\\':
                pos += 1
            out.append(s[pos])
            pos += 1
        pos += 1
        return ''.join(out)

    def value():
        nonlocal pos
        ws()
        start = pos
        if pos < len(s) and s[pos] == '(':
            pos += 1
            items = []
            ws()
            if s[pos] == ')':
                pos += 1
                v = List()
                v.raw = s[start:pos]
                return v
            while True:
                items.append(item())
                ws()
                if s[pos] == ',':
                    pos += 1
                    continue
                if s[pos] == ')':
                    pos += 1
                    break
                raise ValueError(f'unexpected {s[pos]!r} at {pos}: {s[max(0, pos - 40):pos + 40]}')
            if all(isinstance(i, tuple) for i in items):
                v = Dict((k, x) for k, x in items)
            else:
                v = List(i[1] if isinstance(i, tuple) else i for i in items)
            v.raw = s[start:pos]
            return v
        if pos < len(s) and s[pos] == '"':
            v = Str(quoted())
            v.raw = s[start:pos]
            return v
        depth = 0
        while pos < len(s):
            c = s[pos]
            if c == '"':
                quoted()
                continue
            if c == '(':
                depth += 1
            elif c == ')':
                if depth == 0:
                    break
                depth -= 1
            elif c == ',' and depth == 0:
                break
            pos += 1
        v = Str(s[start:pos].strip())
        v.raw = s[start:pos].strip()
        return v

    def item():
        nonlocal pos
        ws()
        j = pos
        while j < len(s) and (s[j].isalnum() or s[j] in '_[]'):
            j += 1
        if j < len(s) and s[j] == '=' and j > pos:
            key = s[pos:j]
            pos = j + 1
            return (key, value())
        return value()

    return value()
