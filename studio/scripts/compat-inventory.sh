#!/usr/bin/env bash
# compat-inventory.sh — inventory DSH runtime constructs across a studio tree.
#
# Scans skills, agents, instruction files, rules, docs, and standalone CLI
# guardrail scripts, reporting counts per construct family.
#
# OBSERVATIONS, NEVER VERDICTS (AGENTS.md, "Helpers emit observations").
# Always exits 0 once it has scanned a valid studio/project root.
#
# Usage: bash "$DSH_UE_STUDIO_ROOT/scripts/compat-inventory.sh" [--skill <name> | --agent <name>] [studio-root]
#   --skill <name>  one skill's files only (SKILL.md and everything in its folder)
#   --agent <name>  one agent file only
#   studio-root     defaults to DSH_PROJECT_DIR or cwd (never plugin root)

set -u

SKILL_FILTER=""
AGENT_FILTER=""
ROOT_ARG=""
while [ $# -gt 0 ]; do
  case "$1" in
    --skill|--agent)
      [ $# -ge 2 ] || { echo "compat-inventory: $1 needs a value" >&2; exit 2; }
      if [ "$1" = "--skill" ]; then SKILL_FILTER="$2"; else AGENT_FILTER="$2"; fi
      shift 2 ;;
    --skill=*) SKILL_FILTER="${1#--skill=}"; shift ;;
    --agent=*) AGENT_FILTER="${1#--agent=}"; shift ;;
    -h|--help) sed -n '2,/^$/p' "$0"; exit 0 ;;
    *) ROOT_ARG="$1"; shift ;;
  esac
done

if [ -n "$SKILL_FILTER" ] && [ -n "$AGENT_FILTER" ]; then
  echo "compat-inventory: give --skill or --agent, not both" >&2
  exit 2
fi

if [ -n "$ROOT_ARG" ]; then
  ROOT="$ROOT_ARG"
elif [ -n "${DSH_PROJECT_DIR:-}" ]; then
  ROOT="$DSH_PROJECT_DIR"
else
  ROOT="$(pwd -W 2>/dev/null || pwd)"
fi

if [ ! -d "$ROOT/skills" ] && [ ! -d "$ROOT/agents" ]; then
  echo "compat-inventory: no skills/ or agents/ folder under $ROOT (pass the studio root)" >&2
  exit 1
fi

PYBIN=""
for candidate in python python3 py; do
  if command -v "$candidate" >/dev/null 2>&1; then
    if "$candidate" -c 'import sys; sys.exit(0 if sys.version_info[0] == 3 else 1)' >/dev/null 2>&1; then
      PYBIN="$candidate"; break
    fi
  fi
done
if [ -z "$PYBIN" ]; then
  echo "compat-inventory: no python 3 interpreter found (tried python, python3, py)" >&2
  exit 1
fi

"$PYBIN" - "$ROOT" "$SKILL_FILTER" "$AGENT_FILTER" <<'PYEOF'
import os
import re
import sys

root, skill_filter, agent_filter = sys.argv[1:4]

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError):
    pass

STATIC = [
    ("questions", "ask_user_question"),
    ("subagents", "subagent-tool"),
    ("subagents", "path:agents"),
    ("skill-loading", "var:DSH_UE_STUDIO_ROOT"),
    ("skill-loading", "path:skills"),
    ("shell-lines", "path:scripts"),
    ("instructions", "AGENTS.md"),
    ("instructions", "STUDIO.md"),
    ("instructions", "@import"),
    ("instructions", "rule-file"),
    ("instructions", "rule-paths"),
    ("instructions", "path:rules"),
    ("hooks", "var:DSH_PROJECT_DIR"),
    ("hooks", "path:hooks"),
    ("tools", "web_fetch"),
]
DYNAMIC = [
    ("hooks", "hook-payload"),
    ("hooks", "hook-answer"),
    ("frontmatter", "fm"),
    ("instructions", "shared-path"),
]
STATIC_FEATURE = {c: f for f, c in STATIC}

RX = {
    "ask_user_question": re.compile(r"\bask_user_question\b"),
    "subagent-tool": re.compile(r"\bsubagent\b|`Agent`|\bAgent tool\b"),
    "web_fetch": re.compile(r"\bweb_fetch\b"),
    "var:DSH_UE_STUDIO_ROOT": re.compile(r"\$\{?DSH_UE_STUDIO_ROOT\}?"),
    "var:DSH_PROJECT_DIR": re.compile(r"\$\{?DSH_PROJECT_DIR\}?"),
}
STUDIO_PATH = re.compile(r"(?:\$DSH_UE_STUDIO_ROOT|<STUDIO>)/([A-Za-z0-9_.-]+)")
IMPORT = re.compile(r"(?:^|(?<=\s))@([~\w.-]*/[\w./-]+|[\w-]+\.[A-Za-z]{1,5})\b")
CODE_SPAN = re.compile(r"`[^`]*`")
HOOK_PAYLOAD = re.compile(r"\b(tool_input|tool_name|tool_response|hook_event_name|session_id|agent_id|agent_type)\b")
HOOK_ANSWER = re.compile(r"\b(hookSpecificOutput|additionalContext|systemMessage)\b|\b(exit 2)\b")
PATH_MAP = {"skills": "skill-loading", "agents": "subagents", "rules": "instructions",
            "hooks": "hooks", "scripts": "shell-lines"}
SKILL_PORTABLE = {"name", "description", "user-invocable", "disable-model-invocation", "metadata"}
AGENT_PORTABLE = {"name", "description"}


def read_lines(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read().splitlines()


def rel(path):
    return os.path.relpath(path, root).replace(os.sep, "/")


def md_files(folder):
    out = []
    if not os.path.isdir(folder):
        return out
    for dirpath, dirs, files in os.walk(folder):
        dirs.sort()
        out.extend(os.path.join(dirpath, f) for f in sorted(files) if f.endswith(".md"))
    return out


found = set()


def add(feature, construct, path, line):
    found.add((feature, construct.replace(" ", "_"), rel(path), line))


def frontmatter_lines(lines):
    if not lines or lines[0].strip() != "---":
        return []
    out = []
    for n in range(1, len(lines)):
        if lines[n].strip() == "---":
            return out
        m = re.match(r"^([A-Za-z][\w-]*):(.*)$", lines[n])
        if m:
            out.append((n + 1, m.group(1), m.group(2).strip()))
    return []


def imports_in(lines):
    out, fenced = [], False
    for n, line in enumerate(lines, start=1):
        if line.lstrip().startswith("```"):
            fenced = not fenced
            continue
        if fenced:
            continue
        for target in IMPORT.findall(CODE_SPAN.sub("", line)):
            out.append((n, target))
    return out


def scan_text(path, lines, imports=False):
    if imports:
        for n, _ in imports_in(lines):
            add("instructions", "@import", path, n)
    for n, line in enumerate(lines, start=1):
        for name, rx in RX.items():
            if rx.search(line):
                add(STATIC_FEATURE[name], name, path, n)
        for seg in STUDIO_PATH.findall(line):
            seg = seg.rstrip(".")
            if not seg:
                continue
            if seg in PATH_MAP:
                add(PATH_MAP[seg], "path:" + seg, path, n)
            else:
                add("instructions", "shared-path:" + seg, path, n)


skill_dir = os.path.join(root, "skills")
skills = {}
if os.path.isdir(skill_dir):
    for d in sorted(os.listdir(skill_dir)):
        if os.path.isfile(os.path.join(skill_dir, d, "SKILL.md")):
            skills[d] = md_files(os.path.join(skill_dir, d))

agent_dir = os.path.join(root, "agents")
agents = {}
if os.path.isdir(agent_dir):
    for f in sorted(os.listdir(agent_dir)):
        if f.endswith(".md"):
            agents[f[:-3]] = os.path.join(agent_dir, f)

instr_files = [
    p for p in (
        os.path.join(root, "AGENTS.md"),
        os.path.join(root, "AGENTS.local.md"),
        os.path.join(root, "STUDIO.md"),
    ) if os.path.isfile(p)
]
rule_files = md_files(os.path.join(root, "rules"))
doc_files = md_files(os.path.join(root, "docs"))
hook_dir = os.path.join(root, "hooks")
hook_files = [
    os.path.join(hook_dir, f) for f in sorted(os.listdir(hook_dir)) if f.endswith(".sh")
] if os.path.isdir(hook_dir) else []

if skill_filter:
    picked_skills = {skill_filter: skills[skill_filter]} if skill_filter in skills else {}
    picked_agents, read_instr, read_rules, read_docs, read_hooks = {}, [], [], [], []
elif agent_filter:
    picked_agents = {agent_filter: agents[agent_filter]} if agent_filter in agents else {}
    picked_skills, read_instr, read_rules, read_docs, read_hooks = {}, [], [], [], []
else:
    picked_skills, picked_agents = skills, agents
    read_instr, read_rules, read_docs, read_hooks = instr_files, rule_files, doc_files, hook_files

for name, files in picked_skills.items():
    for path in files:
        lines = read_lines(path)
        scan_text(path, lines)
        if os.path.basename(path) == "SKILL.md" and os.path.dirname(path) == os.path.join(skill_dir, name):
            for n, key, _ in frontmatter_lines(lines):
                if key not in SKILL_PORTABLE:
                    add("frontmatter", "fm:" + key, path, n)

for name, path in picked_agents.items():
    lines = read_lines(path)
    scan_text(path, lines)
    for n, key, _ in frontmatter_lines(lines):
        if key not in AGENT_PORTABLE:
            add("frontmatter", "fm:" + key, path, n)

for path in read_instr:
    lines = read_lines(path)
    base = os.path.basename(path)
    if base in ("AGENTS.md", "STUDIO.md"):
        add("instructions", base, path, 1)
    scan_text(path, lines, imports=True)
for path in read_rules:
    lines = read_lines(path)
    add("instructions", "rule-file", path, 1)
    scan_text(path, lines)
    for n, key, _ in frontmatter_lines(lines):
        if key == "paths":
            add("instructions", "rule-paths", path, n)
for path in read_docs:
    scan_text(path, read_lines(path))
for path in read_hooks:
    for n, line in enumerate(read_lines(path), start=1):
        for name, rx in RX.items():
            if name.startswith("var:") and rx.search(line):
                add(STATIC_FEATURE[name], name, path, n)
        for field in HOOK_PAYLOAD.findall(line):
            add("hooks", "hook-payload:" + field, path, n)
        for token, exit2 in HOOK_ANSWER.findall(line):
            add("hooks", "hook-answer:" + (token or "exit-2"), path, n)

n_skill_files = sum(len(v) for v in picked_skills.values())
read_count = n_skill_files + len(picked_agents) + len(read_instr) + len(read_rules) + len(read_docs) + len(read_hooks)
print("ROOT: %s" % root)
print("FILES: skills=%d skill_files=%d agents=%d instructions=%d docs=%d hooks=%d"
      % (len(picked_skills), n_skill_files, len(picked_agents), len(read_instr) + len(read_rules),
         len(read_docs), len(read_hooks)))
print("FOUND_LINES: %d in %d of %d files read" % (len(found), len({f[2] for f in found}), read_count))
if skill_filter and skill_filter not in skills:
    print("NOT FOUND: skill %s is not a folder in skills/" % skill_filter)
if agent_filter and agent_filter not in agents:
    print("NOT FOUND: agent %s is not a file in agents/" % agent_filter)

counts = {}
for feature, construct, path, _ in found:
    c = counts.setdefault((feature, construct), [set(), 0])
    c[0].add(path)
    c[1] += 1
rows = {(f, c): (len(v[0]), v[1]) for (f, c), v in counts.items()}
for feature, construct in STATIC:
    rows.setdefault((feature, construct), (0, 0))
for feature, family in DYNAMIC:
    if not any(c.startswith(family + ":") and c not in STATIC_FEATURE for (_, c) in rows):
        rows[(feature, family + ":*")] = (0, 0)
for (feature, construct), (nf, nh) in sorted(rows.items()):
    print("COUNT: %s %s files=%d hits=%d" % (feature, construct, nf, nh))
for feature, construct, path, line in sorted(found, key=lambda f: (f[2], f[3], f[0], f[1])):
    print("FOUND: %s %s %s:%d" % (feature, construct, path, line))
PYEOF
exit 0
