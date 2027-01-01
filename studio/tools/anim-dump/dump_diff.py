#!/usr/bin/env python3
"""dump_diff.py — structural diff of two asset dumps, for the distill → rebuild → re-dump loop.

Usage:
  python3 -I tools/anim-dump/dump_diff.py anim   <expected.txt>  <actual.txt>
  python3 -I tools/anim-dump/dump_diff.py chooser <expected.json> <actual.json>

  anim     two DumpAnimBP / DumpBP text dumps (BlueprintDumpTool, tools/unreal-plugins/)
  chooser  two dump_chooser_table JSON dumps (schema studio.chooser-dump/1); the bare data
           object, or the bridge envelope ({"success": true, ...} / {"result": {"data": ...}})

Prints one line per difference: "- " only in expected, "+ " only in actual, "~ " changed,
and "! PARTIAL — <reason>" for every part it could not compare.
Exit 0 = no structural difference, 1 = differences printed (wins over partial),
2 = NOT ASSESSED: unreadable input, a file that is not a dump, or a partial comparison
(truncated chooser rows, members the engine lacks) that found nothing in the part compared.

This is an observation, not a verdict (STUDIO.md / AGENTS.md, Context Management): a difference can be
intended (a renamed state, a re-tuned blend time). Read the lines; decide with the user.

What "structure" means for an AnimBP dump: header (skeleton, parent class), variables
(name: type and default), per state machine the entry state, states, conduits, aliases and
every transition (from -> to, rule expression, blend type and duration, priority, AutoRule,
disabled), and the multiset of pose-chain node labels per graph context. Node order inside
a pose chain and blank lines are not compared. State machines are keyed by name; two
machines with the same name in different states are merged.

Standard library only; no network, no file writes.
"""

import json
import re
import sys
from collections import Counter

TRANSITION = re.compile(
    r"^(?P<frm>.+?) -> (?P<to>.+?): (?P<rule>.*?)"
    r"(?P<auto> \[AutoRule\])?"
    r" \[(?P<blend>Std|Inert|Custom|\?)(?: (?P<dur>[0-9.]+)s)?\]"
    r" P(?P<prio>-?\d+)"
    r"(?P<disabled> \[DISABLED\])?$"
)
SM_HEADER = re.compile(r"^=== State Machine: (?P<name>.+) ===$")
LIST_LINE = re.compile(r"^(?P<kind>States|Conduits|State Aliases):(?P<items>.*)$")
STATE_HEADER = re.compile(r"^--- (?:State|Conduit): (?P<name>.+) ---$")
LAYER_HEADER = re.compile(r"^--- (?:Layer|Interface): (?P<name>.+) ---$")
SECTION = re.compile(r"^=== (?P<name>.+?) ===$")
NODE = re.compile(r"^\\-- (?P<label>.+)$")


def _split_list(items):
    return sorted(x.strip() for x in items.split(",") if x.strip())


def parse_anim_dump(text):
    """Parse a BlueprintDumpTool text dump into comparable sets and maps."""
    out = {
        "header": {},
        "variables": {},
        "machines": {},
        "nodes": Counter(),
    }
    section = None
    machine = None      # current state machine name
    in_transitions = False
    context = "AnimGraph"

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            in_transitions = False
            continue

        m = SM_HEADER.match(line)
        if m:
            machine = m.group("name")
            out["machines"].setdefault(machine, {
                "entry": None, "States": [], "Conduits": [], "State Aliases": [], "transitions": {},
            })
            in_transitions = False
            section = "machine"
            context = machine
            continue

        m = SECTION.match(line)
        if m:
            section = m.group("name")
            machine = None
            in_transitions = False
            if section.startswith("AnimGraph"):
                context = "AnimGraph"
            elif section.startswith("AnimBP:") or section.startswith("Blueprint:"):
                out["header"]["title"] = section
            continue

        if section in ("Variables",) and ":" in line:
            name, rest = line.split(":", 1)
            out["variables"][name.strip()] = rest.strip()
            continue

        if machine is not None:
            sm = out["machines"][machine]
            if line.startswith("Entry -> "):
                sm["entry"] = line[len("Entry -> "):].strip()
                continue
            m = LIST_LINE.match(line)
            if m:
                sm[m.group("kind")] = _split_list(m.group("items"))
                continue
            if line == "Transitions:":
                in_transitions = True
                continue
            if in_transitions:
                m = TRANSITION.match(line)
                if m:
                    key = (m.group("frm"), m.group("to"))
                    detail = "{} [{}{}] P{}{}{}".format(
                        m.group("rule"), m.group("blend"),
                        " " + m.group("dur") + "s" if m.group("dur") else "",
                        m.group("prio"),
                        " AutoRule" if m.group("auto") else "",
                        " DISABLED" if m.group("disabled") else "",
                    )
                    # Two transitions between the same pair are legal; keep them all.
                    sm["transitions"].setdefault(key, []).append(detail)
                    continue
                in_transitions = False

        m = STATE_HEADER.match(line)
        if m:
            context = "{}/{}".format(machine or "?", m.group("name"))
            continue
        m = LAYER_HEADER.match(line)
        if m:
            context = "layer:" + m.group("name")
            continue

        in_header = section is None or section.startswith(("AnimBP:", "Blueprint:"))
        if in_header and ":" in line and not line.startswith("\\--"):
            key, value = line.split(":", 1)
            if key in ("Skeleton", "Parent Class", "Graphs"):
                out["header"][key] = value.strip()
            continue

        m = NODE.match(line)
        if m:
            out["nodes"][(context, m.group("label"))] += 1

    for sm in out["machines"].values():
        for key in sm["transitions"]:
            sm["transitions"][key].sort()
    return out


def diff_anim(expected, actual, emit):
    for key in sorted(set(expected["header"]) | set(actual["header"])):
        a, b = expected["header"].get(key), actual["header"].get(key)
        if a != b:
            emit("~ header {}: {!r} -> {!r}".format(key, a, b))

    ev, av = expected["variables"], actual["variables"]
    for name in sorted(set(ev) - set(av)):
        emit("- variable {}: {}".format(name, ev[name]))
    for name in sorted(set(av) - set(ev)):
        emit("+ variable {}: {}".format(name, av[name]))
    for name in sorted(set(ev) & set(av)):
        if ev[name] != av[name]:
            emit("~ variable {}: {!r} -> {!r}".format(name, ev[name], av[name]))

    em, am = expected["machines"], actual["machines"]
    for name in sorted(set(em) - set(am)):
        emit("- state machine {}".format(name))
    for name in sorted(set(am) - set(em)):
        emit("+ state machine {}".format(name))
    for name in sorted(set(em) & set(am)):
        a, b = em[name], am[name]
        if a["entry"] != b["entry"]:
            emit("~ [{}] entry: {!r} -> {!r}".format(name, a["entry"], b["entry"]))
        for kind in ("States", "Conduits", "State Aliases"):
            for s in sorted(set(a[kind]) - set(b[kind])):
                emit("- [{}] {} {}".format(name, kind.lower().rstrip("s"), s))
            for s in sorted(set(b[kind]) - set(a[kind])):
                emit("+ [{}] {} {}".format(name, kind.lower().rstrip("s"), s))
        at, bt = a["transitions"], b["transitions"]
        for key in sorted(set(at) - set(bt)):
            emit("- [{}] transition {} -> {}: {}".format(name, key[0], key[1], " | ".join(at[key])))
        for key in sorted(set(bt) - set(at)):
            emit("+ [{}] transition {} -> {}: {}".format(name, key[0], key[1], " | ".join(bt[key])))
        for key in sorted(set(at) & set(bt)):
            if at[key] != bt[key]:
                emit("~ [{}] transition {} -> {}: {!r} -> {!r}".format(
                    name, key[0], key[1], " | ".join(at[key]), " | ".join(bt[key])))

    en, an = expected["nodes"], actual["nodes"]
    for key in sorted(set(en) | set(an)):
        if en[key] > an[key]:
            emit("- node [{}] {} (x{})".format(key[0], key[1], en[key] - an[key]))
        elif an[key] > en[key]:
            emit("+ node [{}] {} (x{})".format(key[0], key[1], an[key] - en[key]))


def _unwrap_chooser(doc):
    if isinstance(doc, dict) and "result" in doc and isinstance(doc["result"], dict):
        doc = doc["result"]
    if isinstance(doc, dict) and "data" in doc and isinstance(doc["data"], dict):
        doc = doc["data"]
    if not isinstance(doc, dict) or "rows" not in doc:
        raise ValueError("not a dump_chooser_table result (no 'rows' field)")
    return doc


def _canon(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False)


def diff_chooser(expected, actual, emit):
    expected, actual = _unwrap_chooser(expected), _unwrap_chooser(actual)
    ep, ap = expected.get("properties", {}), actual.get("properties", {})
    for key in ("ResultType", "OutputObjectType", "ContextData", "FallbackResult"):
        if _canon(ep.get(key)) != _canon(ap.get(key)):
            emit("~ {}: {} -> {}".format(key, _canon(ep.get(key)), _canon(ap.get(key))))

    ec, ac = expected.get("columns", []), actual.get("columns", [])
    if len(ec) != len(ac):
        emit("~ column count: {} -> {}".format(len(ec), len(ac)))
    for i in range(min(len(ec), len(ac))):
        a = (ec[i].get("struct"), ec[i].get("row_value_property") or ec[i].get("property"), ec[i].get("binding_chain"))
        b = (ac[i].get("struct"), ac[i].get("row_value_property") or ac[i].get("property"), ac[i].get("binding_chain"))
        if a != b:
            emit("~ column {}: {} -> {}".format(i, a, b))

    er, ar = expected.get("rows", []), actual.get("rows", [])
    if expected.get("row_count") != actual.get("row_count"):
        emit("~ row count: {} -> {}".format(expected.get("row_count"), actual.get("row_count")))
    for i in range(max(len(er), len(ar))):
        if i >= len(ar):
            emit("- row {}: {} {}".format(i, er[i].get("result_struct"), _canon(er[i].get("cells"))))
            continue
        if i >= len(er):
            emit("+ row {}: {} {}".format(i, ar[i].get("result_struct"), _canon(ar[i].get("cells"))))
            continue
        for field in ("result_struct", "disabled", "cells", "result"):
            if _canon(er[i].get(field)) != _canon(ar[i].get(field)):
                emit("~ row {} {}: {} -> {}".format(
                    i, field, _canon(er[i].get(field)), _canon(ar[i].get(field))))

    en = sorted(expected.get("nested_choosers", []))
    an = sorted(actual.get("nested_choosers", []))
    for p in sorted(set(en) - set(an)):
        emit("- nested chooser {}".format(p))
    for p in sorted(set(an) - set(en)):
        emit("+ nested chooser {}".format(p))


def main(argv):
    if len(argv) != 4 or argv[1] not in ("anim", "chooser"):
        sys.stderr.write(__doc__.split("\n\n")[1] + "\n")
        return 2
    mode, left, right = argv[1], argv[2], argv[3]
    lines = []
    partial = []   # reasons part of the scope was not compared
    try:
        with open(left, encoding="utf-8") as f:
            a = f.read()
        with open(right, encoding="utf-8") as f:
            b = f.read()
        if mode == "anim":
            pa, pb = parse_anim_dump(a), parse_anim_dump(b)
            for path, parsed in ((left, pa), (right, pb)):
                # Two unparseable files would otherwise "match" as two empty structures.
                if "title" not in parsed["header"]:
                    raise ValueError("NOT ASSESSED: {} is not a BlueprintDumpTool dump "
                                     "(no '=== AnimBP: ' or '=== Blueprint: ' header)".format(path))
            diff_anim(pa, pb, lines.append)
        else:
            ja, jb = _unwrap_chooser(json.loads(a)), _unwrap_chooser(json.loads(b))
            for path, doc in ((left, ja), (right, jb)):
                if doc.get("rows_truncated"):
                    partial.append("{}: rows truncated at {} of {} (re-dump with a larger max_rows)".format(
                        path, len(doc.get("rows", [])), doc.get("row_count")))
                if doc.get("missing_properties"):
                    partial.append("{}: engine lacks {} (not compared)".format(
                        path, ", ".join(doc["missing_properties"])))
            diff_chooser(ja, jb, lines.append)
    except (OSError, ValueError) as exc:
        sys.stderr.write("dump_diff: {}\n".format(exc))
        return 2
    for line in lines:
        print(line)
    for reason in partial:
        print("! PARTIAL — " + reason)
    if lines:
        return 1          # a known difference outranks an incomplete comparison
    if partial:
        print("NOT ASSESSED: no difference in the compared part, but the comparison was partial")
        return 2
    print("no structural difference")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
