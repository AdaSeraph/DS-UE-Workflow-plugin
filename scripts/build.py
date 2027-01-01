#!/usr/bin/env python3
"""Build the DSH bundle from a pinned snapshot of Claude-Code-Game-Studios.

The source is read with `git archive HEAD`, never from the working tree, so
uncommitted work is excluded. The snapshot is not part of the published package;
it only feeds generation of the committed `studio/` tree and the presets.

Usage:
    python scripts/build.py --source /path/to/Claude-Code-Game-Studios
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from collections import Counter
from pathlib import Path

import yaml

RELEASE_ROOT = Path(__file__).resolve().parent.parent
UPSTREAM_COMMIT = "ec31413a5fffbe2ba1cb1066751a54332b1cc03f"
ACTIVE_COMMIT = UPSTREAM_COMMIT
STUDIO = RELEASE_ROOT / "studio"
PRESETS = RELEASE_ROOT / "presets"
SNAPSHOT = RELEASE_ROOT / ".upstream-snapshot"
DEFAULT_SOURCE = Path(os.environ["CCGS_SOURCE"]) if os.environ.get("CCGS_SOURCE") else None
PKG_NAME = "@adaseraph/dsh-ue-studio"

# Pure Claude Code host files under .claude/ that are excluded from studio/.
SKIP_CLAUDE_ROOT_FILES = {"settings.json", "settings.local.json", "statusline.sh"}

# Root-level docs that are framework documentation (not project outputs).
ROOT_DOC_MAP = {
    "docs/CLAUDE.md": "workflow-docs/DOCS-CONVENTIONS.md",
    "docs/COLLABORATIVE-DESIGN-PRINCIPLE.md": "workflow-docs/COLLABORATIVE-DESIGN-PRINCIPLE.md",
    "docs/P0_TRACEABILITY_MATRIX.md": "workflow-docs/P0_TRACEABILITY_MATRIX.md",
    "docs/WORKFLOW-GUIDE.md": "workflow-docs/WORKFLOW-GUIDE.md",
    "docs/migration-guide-v1.1.md": "workflow-docs/migration-guide-v1.1.md",
    "docs/skill-flow-diagrams.md": "workflow-docs/skill-flow-diagrams.md",
}
TOOL_DIRS = [
    "mcp", "anim-build", "anim-dump", "blueprint-reader", "als-reconstruction",
    "migration", "scenario-unreal", "ue-ecosystem", "ue-specifiers", "unrealxu",
    "unreal-plugins",
]

# The five knowledge skills plus one migration skill formerly carried
# redistribution restrictions. The repository owner confirmed authorship and
# permission to publish them under MIT; their provenance stays, their license
# metadata is replaced below.
RESTRICTED_SKILLS = {
    "ue-controlflows", "ue-http-json", "ue-slate-standalone-program",
    "ue-thirdparty-library", "ue-websocket-tcp", "ue-gasp-asset-migration",
}
AUTHORIZED_LICENSE = (
    "Studio-authored/owned work; published under MIT in this DSH plugin "
    "(rights confirmed by AdaSeraph, 2026-12-15)."
)

# Directories in the source runtime tree, mapped under studio/.
PLAIN_TREES = {
    ".claude/skills": "skills",
    ".claude/agents": "agents",
    ".claude/docs": "docs",
    ".claude/hooks": "hooks",
    ".claude/scripts": "scripts",
    ".claude/rules": "rules",
}
AUTHORIZED_TEXT = AUTHORIZED_LICENSE


class Js(str):
    """A scalar to emit with the Loader's !!js tag."""


class NoDatesLoader(yaml.SafeLoader):
    pass


# Keep date-like metadata as strings for a stable JSON-shaped representation.
for ch, resolvers in list(NoDatesLoader.yaml_implicit_resolvers.items()):
    NoDatesLoader.yaml_implicit_resolvers[ch] = [
        (tag, regexp) for tag, regexp in resolvers
        if tag != "tag:yaml.org,2002:timestamp"
    ]


class LiteralDumper(yaml.SafeDumper):
    def ignore_aliases(self, data):
        return True


def _represent_str(dumper, data):
    style = "|" if "\n" in data else None
    return dumper.represent_scalar("tag:yaml.org,2002:str", data, style=style)


def _represent_js(dumper, data):
    return dumper.represent_scalar("tag:yaml.org,2002:js", str(data), style="")


LiteralDumper.add_representer(str, _represent_str)
LiteralDumper.add_representer(Js, _represent_js)


def yaml_load(text: str):
    return yaml.load(text, Loader=NoDatesLoader)


def yaml_dump(value) -> str:
    return yaml.dump(
        value, Dumper=LiteralDumper, allow_unicode=True,
        sort_keys=False, width=10_000_000,
    )


def run_git(source: Path, *args: str, check: bool = True) -> bytes:
    p = subprocess.run(["git", "-C", str(source), *args], capture_output=True)
    if check and p.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {p.stderr.decode('utf-8', 'replace')}")
    return p.stdout


def prepare_snapshot(source: Path, force: bool, commit: str | None = None) -> str:
    global ACTIVE_COMMIT
    target_commit = (commit or UPSTREAM_COMMIT).strip()
    if commit is None:
        head = run_git(source, "rev-parse", "HEAD").decode().strip()
        if head != target_commit:
            raise SystemExit(
                f"source HEAD is {head}; this build pins {target_commit}. "
                "Check out the pinned commit, pass --commit <sha>, or update UPSTREAM_COMMIT deliberately."
            )
    else:
        resolved = run_git(source, "rev-parse", "--verify", f"{target_commit}^{{commit}}").decode().strip()
        target_commit = resolved
    ACTIVE_COMMIT = target_commit
    if SNAPSHOT.exists() and not force:
        marker = SNAPSHOT / ".snapshot-commit"
        if marker.is_file() and marker.read_text(encoding="utf-8").strip() == target_commit:
            return target_commit
    if SNAPSHOT.exists():
        shutil.rmtree(SNAPSHOT)
    SNAPSHOT.mkdir(parents=True)
    paths = [
        ".claude", "tools", "docs", "studio-tests", "project.yaml", "CLAUDE.md",
        "LICENSE", "CHANGELOG.md", "UPGRADING.md", "SECURITY.md", "CONTRIBUTING.md",
    ]
    with tempfile.TemporaryDirectory() as td:
        tar_path = Path(td) / "snapshot.tar"
        with tar_path.open("wb") as fh:
            p = subprocess.run(
                ["git", "-C", str(source), "archive", "--format=tar", target_commit, *paths],
                stdout=fh, stderr=subprocess.PIPE,
            )
            if p.returncode != 0:
                err = p.stderr.decode("utf-8", "replace").strip()
                raise SystemExit(f"git archive failed: {err}")
        with tarfile.open(tar_path) as tf:
            if hasattr(tarfile, "data_filter"):
                tf.extractall(path=str(SNAPSHOT), filter="data")
            else:
                tf.extractall(path=str(SNAPSHOT))
    (SNAPSHOT / ".snapshot-commit").write_text(target_commit + "\n", encoding="utf-8")
    print(f"snapshot {len(list(SNAPSHOT.rglob('*')))} entries at {target_commit[:12]}")
    return target_commit


def prefix_for(style: str) -> str:
    return "$DSH_UE_STUDIO_ROOT" if style == "shell" else "<STUDIO>"


class _Protector:
    """Temporarily mask substrings so path/prose replacements do not corrupt them."""

    def __init__(self) -> None:
        self._items: list[str] = []

    def mask(self, pattern: str | re.Pattern[str], text: str, flags: int = 0) -> str:
        rx = re.compile(pattern, flags) if isinstance(pattern, str) else pattern

        def _save(m: re.Match[str]) -> str:
            idx = len(self._items)
            self._items.append(m.group(0))
            return f"\x00DSHPROT{idx}\x00"

        return rx.sub(_save, text)

    def restore(self, text: str) -> str:
        for idx in range(len(self._items) - 1, -1, -1):
            text = text.replace(f"\x00DSHPROT{idx}\x00", self._items[idx])
        return text


def replace_rel(text: str, rel: str, replacement: str) -> str:
    """Replace a framework-relative path, handling $VAR/, ./, ../, and */ prefixes.

    Leaves URLs, user-home ~/.claude, and identifier substrings untouched.
    """
    if rel.startswith("."):
        prefix = r"(?:(?:\.\.?|\*|\$\{?[A-Za-z_][A-Za-z0-9_]*\}?)/)*"
        pattern = re.compile(prefix + re.escape(rel))

        def _sub(m: re.Match[str]) -> str:
            start = m.start()
            # Never match ~/.claude (personal user dir) or identifier tails like foo.claude.
            if start >= 2 and text[start - 2:start] == "~/":
                return m.group(0)
            if start >= 1 and re.match(r"[A-Za-z0-9_/-]", text[start - 1]):
                return m.group(0)
            # Do not rewrite Python os.path.join(..., ".claude", ...) into $DSH_UE_STUDIO_ROOT.
            if replacement.startswith("$DSH_UE_STUDIO_ROOT"):
                line_start = text.rfind("\n", 0, start) + 1
                line_end = text.find("\n", start)
                if line_end == -1:
                    line_end = len(text)
                line = text[line_start:line_end]
                if "os.path.join(" in line or re.search(r'\[\s+-[dfe]\s+["\']?\.claude["\']?\s*\]', line):
                    return m.group(0)
            return replacement

        return pattern.sub(_sub, text)

    pattern = re.compile(
        r"(?<![A-Za-z0-9_./:-])(?:(?:\$\{?[A-Za-z_][A-Za-z0-9_]*\}?|\.\.?)/)*"
        + re.escape(rel)
    )
    return pattern.sub(lambda _m: replacement, text)


def quote_shell_dsh_root(line: str) -> str:
    """Double-quote unquoted $DSH_UE_STUDIO_ROOT[/path...] tokens on a shell line."""
    if "$DSH_UE_STUDIO_ROOT" not in line:
        return line
    out: list[str] = []
    i = 0
    n = len(line)
    in_single = False
    in_double = False
    # Track outer (in_single, in_double, paren_depth) across $(...) substitutions,
    # because Bash starts a fresh quoting context inside $(...).
    sub_stack: list[tuple[bool, bool, int]] = []
    paren_depth = 0
    while i < n:
        ch = line[i]
        if ch == "\\" and not in_single and i + 1 < n:
            out.append(line[i:i + 2])
            i += 2
            continue
        if not in_single and ch == "$" and i + 1 < n and line[i + 1] == "(":
            sub_stack.append((in_single, in_double, paren_depth))
            in_single = False
            in_double = False
            paren_depth = 0
            out.append("$(")
            i += 2
            continue
        if not in_single and not in_double and sub_stack:
            if ch == "(":
                paren_depth += 1
                out.append(ch)
                i += 1
                continue
            if ch == ")":
                if paren_depth > 0:
                    paren_depth -= 1
                else:
                    in_single, in_double, paren_depth = sub_stack.pop()
                out.append(ch)
                i += 1
                continue
        if ch == "'" and not in_double:
            in_single = not in_single
            out.append(ch)
            i += 1
            continue
        if ch == '"' and not in_single:
            in_double = not in_double
            out.append(ch)
            i += 1
            continue
        if (
            not in_single
            and not in_double
            and line.startswith("$DSH_UE_STUDIO_ROOT", i)
            and (i == 0 or line[i - 1] not in ("@", "\\", '"'))
        ):
            end = i + len("$DSH_UE_STUDIO_ROOT")
            while end < n and re.match(r"[A-Za-z0-9_./*:\-]", line[end]):
                end += 1
            # Never swallow a trailing punctuation colon/dot when followed by whitespace/EOL.
            while end > i + len("$DSH_UE_STUDIO_ROOT") and line[end - 1] in (":", ".") and (end == n or line[end].isspace()):
                end -= 1
            token = line[i:end]
            out.append(f'"{token}"')
            i = end
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def replace_claude_code_prose(text: str) -> str:
    """Replace generic host references while protecting URLs, slugs, titles, versions, and CLI flags."""
    prot = _Protector()
    # Protect URLs (claude.ai/install.sh, code.claude.com, github.com/.../Claude-Code-Game-Studios).
    text = prot.mask(r"https?://[^\s\"'`)\]>]+", text)
    # Protect external repo / plugin identifiers, package names, and third-party plugin titles.
    text = prot.mask(
        r"(?:AdaSeraph|Donchitos)/Claude-Code-Game-Studios"
        r"|EpicGames/unreal-engine-skills-for-claude-code-plugin"
        r"|unreal-engine-skills-for-claude-code(?:@[A-Za-z0-9_.-]+)?"
        r"|@anthropic-ai/claude-code"
        r"|anthropics/skills(?:/[A-Za-z0-9_.-]+)?"
        r"|claude-plugins-official"
        r"|CLAUDE_CODE_GIT_BASH_PATH"
        r"|claudeCode\.[A-Za-z0-9_]+"
        r"|VibeUE\.GenerateAgentConfig\s+ClaudeCode"
        r"|ModelContextProtocol\.GenerateClientConfig\s+ClaudeCode"
        r"|Unreal\s+Engine\s+Skills\s+for\s+Claude\s+Code"
        r"|Epic's\s+(?:own\s+|official\s+)?Claude\s*\n?\s*Code\s+plugin"
        r"|Epic\s+官方\s*Claude\s+Code\s*插件"
        r"|Epic\s+Claude\s+Code\s+(?:插件|Plugin)"
        r"|Epic's\s+plugin's\s+Claude\s+Code\s+usage\s+contract",
        text,
    )
    # Protect Claude Code version strings (including optional `v` prefix and multiline wraps).
    text = prot.mask(r"Claude\s*\n?\s*(?:>?\s*)?Code\s+v?\d+\.\d+(?:\.\d+)?", text)
    # Protect historical origin / repo-name phrases (including multiline wraps).
    text = prot.mask(
        r"(?i)(?:upstream|original|ported from|port of|written for|fork of)\s+Claude\s*\n?\s*(?:>?\s*)?Code\s+Game\s*\n?\s*(?:>?\s*)?Studios",
        text,
    )
    # Protect quoted historical release-notice examples mentioning Claude Code Game Studios.
    text = prot.mask(r"Update:\s*Claude\s*\n?\s*(?:>?\s*)?Code\s+Game\s*\n?\s*(?:>?\s*)?Studios", text)
    text = prot.mask(r'"CreatedBy"\s*:\s*"Claude Code Game Studios"', text)
    # Protect literal Claude CLI invocations.
    text = prot.mask(r"\bclaude\s+(?:-[pcr]|auth|mcp|code|login|logout|--[a-z-]+)\b", text)
    # Replace remaining prose mentions (including multiline/blockquote line wraps).
    text = re.sub(r"Claude\s*\n(\s*>?\s*)Code\b", r"DeepSeek\n\1Harness", text)
    text = text.replace("Claude Code", "DeepSeek Harness")
    return prot.restore(text)


def convert_paths(text: str, style: str, skill: str | None = None, *,
                  convert_tool_names: bool = False, rewrite_prose: bool = True) -> str:
    p = prefix_for(style)
    prot = _Protector()
    # Protect URLs, upstream .claude-plugin/ manifests, and foreign-repo CLAUDE.md phrases before path rewriting.
    text = prot.mask(r"https?://[^\s\"'`)\]>]+", text)
    text = prot.mask(r"\.claude-plugin(?:/[A-Za-z0-9_.-]+)?", text)
    text = prot.mask(
        r"writes\s+(?:a\s+managed\s+block\s+)?into\s+`?CLAUDE\.md`?"
        r"|`?CLAUDE\.md`?\s*/\s*`?AGENTS\.md`?"
        r"|`?AGENTS\.md`?\s*/\s*`?CLAUDE\.md`?"
        r"|(?:project(?:'s|\s+own)?|its\s+own|repo(?:'s|\s+own)?|target\s+project's)\s+`?CLAUDE\.md`?",
        text,
        flags=re.IGNORECASE,
    )

    if skill:
        text = text.replace("${CLAUDE_SKILL_DIR}/../../", p + "/")
        text = text.replace("$CLAUDE_SKILL_DIR/../../", p + "/")
        text = text.replace("${CLAUDE_SKILL_DIR}/", p + f"/skills/{skill}/")
        text = text.replace("$CLAUDE_SKILL_DIR/", p + f"/skills/{skill}/")
        text = text.replace("${CLAUDE_SKILL_DIR}", p + f"/skills/{skill}")
        text = text.replace("$CLAUDE_SKILL_DIR", p + f"/skills/{skill}")

    # Root documentation and runtime trees.
    text = replace_rel(text, "docs/engine-reference/", p + "/engine-reference/")
    text = replace_rel(text, "docs/engine-reference", p + "/engine-reference")
    for old, new in ROOT_DOC_MAP.items():
        text = replace_rel(text, old, p + "/" + new)
    text = text.replace("workflow-docs/CLAUDE.md", "workflow-docs/DOCS-CONVENTIONS.md")
    text = text.replace("CLAUDE-local-template.md", "AGENTS-local-template.md")
    for td in TOOL_DIRS:
        text = replace_rel(text, f"tools/{td}/", p + f"/tools/{td}/")
        text = replace_rel(text, f"tools/{td}", p + f"/tools/{td}")
    text = replace_rel(text, "studio-tests/", p + "/studio-tests/")
    text = replace_rel(text, "studio-tests", p + "/studio-tests")
    # Root CLAUDE.md (the project's instruction file) becomes the studio charter.
    text = replace_rel(text, "CLAUDE.md", p + "/STUDIO.md")
    # The old .claude runtime, including $ROOT/, ./, ../, and */ prefixes.
    text = replace_rel(text, ".claude/", p + "/")
    text = replace_rel(text, ".claude", p)
    text = re.sub(re.escape(p) + r"/skills/[a-z0-9-]+/\.\./\.\./", p + "/", text)
    text = prot.restore(text)

    if rewrite_prose:
        text = replace_claude_code_prose(text)
    if convert_tool_names:
        text = re.sub(r"(?<![A-Za-z0-9_./])read_file(?![A-Za-z0-9_/])", "read", text)
        text = re.sub(r"\bAskUserQuestion\b", "ask_user_question", text)
        text = re.sub(r"\bWebFetch\b", "web_fetch", text)
    # The owner confirmed rights to the sections previously marked private.
    text = text.replace(
        "Keep the host repository private",
        "published under MIT with this DSH plugin (author-confirmed)",
    )
    if style == "shell":
        text = "\n".join(quote_shell_dsh_root(line) for line in text.split("\n"))
    return text


def convert_shell_file(text: str, skill: str | None = None) -> str:
    return convert_paths(text, "shell", skill)


def convert_generic_text(text: str) -> str:
    return convert_paths(text, "prose")


_CONFIG_PROSE_REPLACEMENTS = {
    "These are resolved before this skill runs. Use them as-is:":
        "Run the DSH preflight above now and use its output as-is:",
    "These are resolved before this skill runs.":
        "Run the DSH preflight above now.",
    "The config block above is authoritative":
        "The preflight output above is authoritative",
    "the config block above": "the preflight output above",
    "the config block": "the preflight output",
    "resolved-config block": "DSH preflight output",
    "no config block": "no preflight output",
    "If the config block is absent": "If the preflight produced no output",
    "If no config block rendered": "If the preflight produced no output",
    "If the block did not render": "If the preflight command produced no output",
    "If the block above did not render": "If the preflight command produced no output",
    "the block above": "the preflight output above",
}

_NON_SHELL_FENCE_LANGS = {
    "python", "py", "js", "javascript", "ts", "typescript", "mjs", "cjs",
    "json", "yaml", "yml", "toml", "ini", "xml", "html", "css", "sql",
    "cpp", "c++", "c", "h", "hpp", "cs", "csharp", "markdown", "md", "text", "txt",
}


def convert_markdown(text: str, skill: str | None = None, *, preludes: bool = False,
                     convert_config_prose: bool | None = None,
                     convert_tool_names: bool = False) -> str:
    if convert_config_prose is None:
        convert_config_prose = preludes
    lines = text.splitlines(keepends=True)
    out: list[str] = []
    fence: str | None = None
    fence_len = 0
    fence_lang = ""
    fence_re = re.compile(r"^\s*(`{3,}|~{3,})([A-Za-z0-9_+-]*)")
    prelude_re = re.compile(r"^!\s*`(.+)`\s*$")

    for line in lines:
        fm = fence_re.match(line)
        if fm:
            marker = fm.group(1)
            marker_char = marker[0]
            if fence is None:
                fence = marker_char
                fence_len = len(marker)
                fence_lang = fm.group(2).lower()
            elif fence == marker_char and len(marker) >= fence_len and not fm.group(2):
                fence = None
                fence_len = 0
                fence_lang = ""
            out.append(convert_paths(line, "prose", skill, convert_tool_names=convert_tool_names, rewrite_prose=False))
            continue

        if fence is None and preludes:
            pm = prelude_re.match(line.rstrip("\r\n"))
            if pm:
                command = convert_paths(pm.group(1), "shell", skill, rewrite_prose=False)
                out.append(
                    "> **DSH preflight — run this before continuing.** DSH does not "
                    "execute upstream shell preludes when a skill loads. Run the "
                    "command below with the shell tool and use its output wherever this "
                    "skill refers to resolved values.\n>\n> ```bash\n> "
                    + command.replace("\n", "\n> ")
                    + "\n> ```\n"
                )
                continue

        if fence is not None and fence_lang not in _NON_SHELL_FENCE_LANGS:
            style = "shell"
        else:
            style = "prose"
        out.append(convert_paths(line, style, skill, convert_tool_names=convert_tool_names, rewrite_prose=False))

    result = replace_claude_code_prose("".join(out))
    if convert_config_prose:
        for old, new in _CONFIG_PROSE_REPLACEMENTS.items():
            result = result.replace(old, new)
    return result


FRONTMATTER_REPAIRS: list[str] = []


def load_frontmatter_yaml(raw: str, source: str = "") -> dict:
    """Parse frontmatter, repairing only YAML-invalid unquoted scalar colons.

    Some studio metadata has unquoted prose such as `... UE 5.8.3: H ...`.
    DSH's YAML parser would reject that, so the offending scalar is quoted.
    """
    try:
        loaded = yaml_load(raw)
    except yaml.YAMLError:
        fixed_lines = []
        for line in raw.splitlines():
            m = re.match(r"^(\s*[A-Za-z0-9_-]+):\s+(.+)$", line)
            if m:
                value = m.group(2)
                if (
                    ": " in value
                    and not value.lstrip().startswith(("'", '"', "[", "{", "|", ">"))
                ):
                    line = m.group(1) + ": " + json.dumps(value, ensure_ascii=False)
            fixed_lines.append(line)
        fixed = "\n".join(fixed_lines)
        try:
            loaded = yaml_load(fixed)
        except yaml.YAMLError as exc:
            raise SystemExit(f"cannot parse frontmatter {source}: {exc}") from exc
        FRONTMATTER_REPAIRS.append(source)
    if loaded is None:
        return {}
    if not isinstance(loaded, dict):
        raise ValueError(f"frontmatter is not a mapping: {source}")
    return loaded


def split_frontmatter(text: str, source: str = "") -> tuple[dict, str]:
    text = text.lstrip("\ufeff")
    m = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n?", text, re.S)
    if not m:
        raise ValueError("missing YAML frontmatter")
    meta = load_frontmatter_yaml(m.group(1), source)
    return meta, text[m.end():]


def frontmatter_text(data: dict) -> str:
    return "---\n" + yaml_dump(data) + "---\n"


def sanitize_prompt(text: str) -> str:
    # Persona text is a strict DSH prompt template; avoid accidental {{...}}.
    return text.replace("{{", "{ {").replace("}}", "} }")


AGENT_FRONTMATTER_REPAIRS: list[str] = []


def adapt_gen_index_sh(path: Path) -> None:
    """Make studio-doctor/gen-index.sh operate cleanly on $DSH_UE_STUDIO_ROOT."""
    if not path.is_file():
        return
    txt = path.read_text(encoding="utf-8")
    # Replace git-toplevel assumption with STUDIO_ROOT anchored to DSH_UE_STUDIO_ROOT or script location.
    txt = txt.replace(
        'cd "$(git rev-parse --show-toplevel 2>/dev/null || echo .)" || exit 2',
        'STUDIO_ROOT="${DSH_UE_STUDIO_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"\n'
        'export STUDIO_ROOT\n'
        'cd "$STUDIO_ROOT" || exit 2',
    )
    txt = txt.replace('OUT="$DSH_UE_STUDIO_ROOT/docs/skills-index.json"', 'OUT="$STUDIO_ROOT/docs/skills-index.json"')
    txt = txt.replace('find "$DSH_UE_STUDIO_ROOT/skills" -name SKILL.md', 'find skills -name SKILL.md')
    txt = txt.replace('find .claude/skills -name SKILL.md', 'find skills -name SKILL.md')
    txt = txt.replace('"$comment": "GENERATED by $DSH_UE_STUDIO_ROOT/skills/studio-doctor/gen-index.sh', '"$comment": "GENERATED by skills/studio-doctor/gen-index.sh')
    txt = txt.replace('"$comment": "GENERATED by .claude/skills/studio-doctor/gen-index.sh', '"$comment": "GENERATED by skills/studio-doctor/gen-index.sh')
    txt = txt.replace('generatedFrom: "$DSH_UE_STUDIO_ROOT/skills/*/SKILL.md"', 'generatedFrom: "skills/*/SKILL.md"')
    txt = txt.replace('generatedFrom: ".claude/skills/*/SKILL.md"', 'generatedFrom: "skills/*/SKILL.md"')
    txt = txt.replace('generatedFrom: "$DSH_UE_STUDIO_ROOT/skills/*/SKILL.md",', 'generatedFrom: "skills/*/SKILL.md",')
    txt = txt.replace(
        'const d = require("./$DSH_UE_STUDIO_ROOT/docs/skills-index.json");',
        'const d = require(require("node:path").join(process.env.STUDIO_ROOT || process.cwd(), "docs/skills-index.json"));',
    )
    txt = txt.replace(
        'const d = require("./.claude/docs/skills-index.json");',
        'const d = require(require("node:path").join(process.env.STUDIO_ROOT || process.cwd(), "docs/skills-index.json"));',
    )
    txt = txt.replace(
        'const d = require("./docs/skills-index.json");',
        'const d = require(require("node:path").join(process.env.STUDIO_ROOT || process.cwd(), "docs/skills-index.json"));',
    )
    # Fix any leftover $DSH_UE_STUDIO_ROOT inside node -e comments/paths.
    txt = txt.replace('see $DSH_UE_STUDIO_ROOT/docs/skill-portability.md', 'see docs/skill-portability.md')
    path.write_text(txt, encoding="utf-8", newline="\n")


def copy_tree(src: Path, dst: Path, *, markdown: bool = True, shell: bool = True,
              generic: bool = False, convert_tool_names: bool = False,
              renames: dict[str, str] | None = None) -> Counter:
    stats = Counter()
    renames = renames or {}
    for path in sorted(p for p in src.rglob("*") if p.is_file()):
        rel = path.relative_to(src)
        rel_posix = renames.get(rel.as_posix(), rel.as_posix())
        out = dst / rel_posix
        out.parent.mkdir(parents=True, exist_ok=True)
        suffix = path.suffix.lower()
        if suffix == ".md" and markdown:
            text = path.read_text(encoding="utf-8", errors="replace")
            out.write_text(
                convert_markdown(text, convert_tool_names=convert_tool_names),
                encoding="utf-8", newline="\n",
            )
            stats["markdown"] += 1
        elif suffix in {".sh", ".bash"} and shell:
            text = path.read_text(encoding="utf-8", errors="replace")
            out.write_text(convert_shell_file(text), encoding="utf-8", newline="\n")
            stats["shell"] += 1
        elif suffix in {".yaml", ".yml", ".json", ".txt", ".ini", ".uplugin", ".sample"} and generic:
            text = path.read_text(encoding="utf-8", errors="replace")
            out.write_text(convert_generic_text(text), encoding="utf-8", newline="\n")
            stats["text"] += 1
        else:
            shutil.copy2(path, out)
            stats["copied"] += 1
    return stats


def _clean_allowed_tools(value, skill: str):
    if isinstance(value, str):
        out = convert_paths(value, "prose", skill=skill, convert_tool_names=True)
        out = re.sub(
            r'Bash\(bash\s+(<STUDIO>/[^"\s*)]+)(\s*\*|\*)?\)',
            lambda m: f'Bash(bash "{m.group(1)}"{m.group(2) or ""})',
            out,
        )
        return out
    if isinstance(value, list):
        return [_clean_allowed_tools(v, skill) for v in value]
    return value


def _clean_skill_description(description: str) -> str:
    d = description
    d = d.replace("Pins it in CLAUDE.md;", "Pins it in AGENTS.md;")
    d = d.replace("Sync local .claude/skills into", "Sync local studio skills into")
    d = d.replace(", ue-mcp, .mcp.json.", ", ue-mcp, DSH MCP config.")
    d = d.replace("connect Claude to the editor", "connect DSH to the editor")
    d = d.replace(".claude/skills", "skills")
    return d


def build_skills() -> tuple[list[str], Counter]:
    stats = Counter()
    skill_names: list[str] = []
    src_root = SNAPSHOT / ".claude" / "skills"
    for skill_dir in sorted(p for p in src_root.iterdir() if p.is_dir()):
        name = skill_dir.name
        src_skill = skill_dir / "SKILL.md"
        if not src_skill.is_file():
            raise SystemExit(f"missing SKILL.md in {skill_dir}")
        meta, body = split_frontmatter(src_skill.read_text(encoding="utf-8"), str(src_skill))
        if meta.get("name") != name:
            raise SystemExit(f"skill name mismatch: {name} vs {meta.get('name')}")
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name):
            raise SystemExit(f"invalid skill name: {name}")
        description = meta.get("description")
        if not isinstance(description, str) or not description.strip():
            raise SystemExit(f"missing description: {name}")
        description = _clean_skill_description(description)

        md = {}
        if isinstance(meta.get("metadata"), dict):
            md.update(meta["metadata"])
        for key in ("argument-hint", "allowed-tools", "model", "portability",
                    "version", "date", "license"):
            if key in meta and key not in md:
                md[key] = meta[key]
        if "allowed-tools" in md:
            md["allowed-tools"] = _clean_allowed_tools(md["allowed-tools"], name)
        md["source-format"] = "claude-code-skill"
        md["source-path"] = f".claude/skills/{name}/SKILL.md"
        if name in RESTRICTED_SKILLS:
            md["upstream-license"] = AUTHORIZED_LICENSE

        new_meta = {
            "name": name,
            "description": description,
            "user-invocable": bool(meta.get("user-invocable", True)),
            "metadata": md,
        }
        if meta.get("disable-model-invocation") is not None:
            new_meta["disable-model-invocation"] = bool(meta["disable-model-invocation"])

        converted = convert_markdown(body, name, preludes=True, convert_tool_names=True)
        converted = re.sub(r"\$\{?ARGUMENTS\}?", "the invocation arguments", converted)
        converted = converted.strip() + "\n"
        hint = meta.get("argument-hint")
        header = ""
        if hint:
            header = f"> **DSH invocation:** `/{name} {hint}`\n\n"
        # The original H1 follows; keep it.
        target = STUDIO / "skills" / name / "SKILL.md"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            frontmatter_text(new_meta) + "\n" + header + converted,
            encoding="utf-8", newline="\n",
        )
        skill_names.append(name)
        stats["skills"] += 1
        if "!`" in body or re.search(r"(?m)^!\s*`", body):
            stats["prelude_skills"] += 1

        # Copy resources belonging to the skill, converting their text formats.
        for path in sorted(p for p in skill_dir.rglob("*") if p.is_file()):
            rel = path.relative_to(skill_dir)
            if rel.as_posix() == "SKILL.md":
                continue
            out = STUDIO / "skills" / name / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            suffix = path.suffix.lower()
            if suffix == ".md":
                txt = path.read_text(encoding="utf-8", errors="replace")
                txt = convert_markdown(
                    txt, name, preludes=False,
                    convert_config_prose=True, convert_tool_names=True,
                )
                txt = re.sub(r"\$\{?ARGUMENTS\}?", "the invocation arguments", txt)
                out.write_text(txt, encoding="utf-8", newline="\n")
                stats["skill_md"] += 1
            elif suffix in {".sh", ".bash"}:
                txt = path.read_text(encoding="utf-8", errors="replace")
                out.write_text(convert_shell_file(txt, name), encoding="utf-8", newline="\n")
                if name == "studio-doctor" and rel.as_posix() == "gen-index.sh":
                    adapt_gen_index_sh(out)
                stats["skill_sh"] += 1
            elif suffix in {".txt", ".yaml", ".yml", ".json"}:
                txt = path.read_text(encoding="utf-8", errors="replace")
                out.write_text(convert_paths(txt, "prose", name), encoding="utf-8", newline="\n")
                stats["skill_text"] += 1
            else:
                shutil.copy2(path, out)
                stats["skill_other"] += 1
    return sorted(skill_names), stats


def build_agents(
    valid_skills: set[str],
    *,
    source_root: Path | None = None,
    write_cards: bool = True,
    convert_body: bool = True,
) -> dict[str, dict]:
    data: dict[str, dict] = {}
    src_root = source_root if source_root is not None else (SNAPSHOT / ".claude" / "agents")
    AGENT_FRONTMATTER_REPAIRS.clear()
    for path in sorted(src_root.glob("*.md")):
        meta, body = split_frontmatter(path.read_text(encoding="utf-8"), str(path))
        name = meta.get("name") or path.stem
        if name != path.stem:
            raise SystemExit(f"agent name mismatch: {path.name} vs {name}")
        tools = [t.strip() for t in str(meta.get("tools", "")).split(",") if t.strip()]
        disallowed = [t.strip() for t in str(meta.get("disallowedTools", "")).split(",") if t.strip()]
        raw_skills = meta.get("skills") or []
        if isinstance(raw_skills, str):
            raw_skills = [s.strip() for s in raw_skills.split(",") if s.strip()]
        real_skills: list[str] = []
        related_agents: list[str] = []
        for entry in raw_skills:
            if entry in valid_skills:
                real_skills.append(entry)
            else:
                related_agents.append(entry)
        if related_agents:
            AGENT_FRONTMATTER_REPAIRS.append(
                f"{name}: moved non-skill entry {related_agents} out of skills: into related role agent note"
            )
            print(f"agent repair ({name}): non-skill entry in skills: {related_agents} -> related_agents", flush=True)

        converted_body = convert_markdown(body, preludes=False, convert_tool_names=True) if convert_body else body
        rel_match = re.search(
            r"\n*\*\*Related role agent\(s\) to delegate to:\*\*\s*(.+)$",
            converted_body,
            re.M,
        )
        if rel_match and not related_agents:
            related_agents = re.findall(r"`([a-z0-9-]+)`", rel_match.group(1))
        if rel_match:
            converted_body = (
                converted_body[:rel_match.start()] + converted_body[rel_match.end():]
            ).rstrip()
        if name == "devops-engineer":
            converted_body = converted_body.replace(
                "as the project's CLAUDE.md states under Version Control",
                "as the project's AGENTS.md (or legacy CLAUDE.md) states under Version Control",
            )
        elif name == "lead-programmer":
            converted_body = converted_body.replace(
                "context file (`CLAUDE.md` / `AGENTS.md` and what it references)",
                "context file (`AGENTS.md`, or legacy `CLAUDE.md`, and what it references)",
            )
        data[name] = {
            "description": meta.get("description", ""),
            "tools": tools,
            "disallowed": disallowed,
            "skills": real_skills,
            "related_agents": related_agents,
            "model": meta.get("model"),
            "maxTurns": meta.get("maxTurns"),
            "memory": meta.get("memory"),
            "isolation": meta.get("isolation"),
            "body": converted_body,
            "meta": meta,
            "path": path,
        }
        if write_cards:
            # Role card for reference and cross-skill links.
            # Insert related-agent note BEFORE "## Studio Commands" so gen-wiring.sh preserves it.
            card_meta = dict(meta)
            if related_agents:
                card_meta["skills"] = real_skills
            card_body = converted_body.rstrip()
            if related_agents:
                note = (
                    "**Related role agent(s) to delegate to:** "
                    + ", ".join(f"`{a}`" for a in related_agents)
                )
                if "\n## Studio Commands" in card_body:
                    card_body = card_body.replace(
                        "\n## Studio Commands",
                        f"\n\n{note}\n\n## Studio Commands",
                        1,
                    )
                else:
                    card_body += f"\n\n{note}"
            target = STUDIO / "agents" / path.name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(
                frontmatter_text(card_meta) + "\n" + card_body + "\n",
                encoding="utf-8", newline="\n",
            )
    return data


def build_support_trees() -> Counter:
    stats = Counter()
    # .claude support trees, except skills and agents which have special builders.
    # Hooks and scripts are copied with shell=False so build.py never corrupts
    # Python os.path.join or bash [ -d ".claude" ] checks; M2's
    # scripts/convert_hooks_and_scripts.py adapts them cleanly from SNAPSHOT.
    stats.update(copy_tree(
        SNAPSHOT / ".claude" / "docs", STUDIO / "docs",
        convert_tool_names=True,
        renames={"CLAUDE-local-template.md": "AGENTS-local-template.md"},
    ))
    stats.update(copy_tree(
        SNAPSHOT / ".claude" / "rules", STUDIO / "rules",
        convert_tool_names=True,
    ))
    stats.update(copy_tree(SNAPSHOT / ".claude" / "hooks", STUDIO / "hooks", markdown=True, shell=False))
    stats.update(copy_tree(SNAPSHOT / ".claude" / "scripts", STUDIO / "scripts", markdown=True, shell=False))

    # Loose .claude files: skip pure Claude Code host files (settings.json, statusline.sh).
    for path in sorted(p for p in (SNAPSHOT / ".claude").glob("*") if p.is_file()):
        if path.name in SKIP_CLAUDE_ROOT_FILES:
            print(f"skipped Claude host file: .claude/{path.name}", flush=True)
            stats["skipped_host_files"] += 1
            continue
        out = STUDIO / path.name
        out.parent.mkdir(parents=True, exist_ok=True)
        suffix = path.suffix.lower()
        if suffix == ".md":
            out.write_text(
                convert_markdown(path.read_text(encoding="utf-8", errors="replace"), convert_tool_names=True),
                encoding="utf-8", newline="\n",
            )
        elif suffix in {".sh", ".bash"}:
            out.write_text(convert_shell_file(path.read_text(encoding="utf-8", errors="replace")),
                           encoding="utf-8", newline="\n")
        else:
            shutil.copy2(path, out)

    # Engine reference: preserve API names like AssetTools.read_file (convert_tool_names=False).
    stats.update(copy_tree(
        SNAPSHOT / "docs" / "engine-reference", STUDIO / "engine-reference",
        convert_tool_names=False,
    ))
    for path in sorted(p for p in (SNAPSHOT / "docs").rglob("*") if p.is_file()):
        rel = path.relative_to(SNAPSHOT / "docs")
        if rel.parts and rel.parts[0] == "engine-reference":
            continue
        full_src = f"docs/{rel.as_posix()}"
        dst_rel = ROOT_DOC_MAP.get(full_src, f"workflow-docs/{rel.as_posix()}")
        out = STUDIO / dst_rel
        out.parent.mkdir(parents=True, exist_ok=True)
        if path.suffix.lower() == ".md":
            out.write_text(
                convert_markdown(path.read_text(encoding="utf-8", errors="replace"), convert_tool_names=True),
                encoding="utf-8", newline="\n",
            )
        elif path.suffix.lower() in {".yaml", ".yml", ".json", ".txt"}:
            out.write_text(convert_generic_text(path.read_text(encoding="utf-8", errors="replace")),
                           encoding="utf-8", newline="\n")
        else:
            shutil.copy2(path, out)

    # Tools: bulk-copy the tree, then convert only its Markdown (without read_file
    # rewriting so VibeUE EditorToolset.AssetTools docs stay accurate).
    shutil.copytree(
        SNAPSHOT / "tools", STUDIO / "tools", dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("node_modules", "__pycache__"),
    )
    for path in sorted((STUDIO / "tools").rglob("*.md")):
        path.write_text(
            convert_markdown(path.read_text(encoding="utf-8", errors="replace"), convert_tool_names=False),
            encoding="utf-8", newline="\n",
        )
        stats["tools_md"] += 1

    # Upstream studio tests are retained for adaptation by scripts/convert_studio_tests.py.
    shutil.copytree(
        SNAPSHOT / "studio-tests", STUDIO / "studio-tests", dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("node_modules", "__pycache__"),
    )
    for path in sorted((STUDIO / "studio-tests").rglob("*.md")):
        path.write_text(
            convert_markdown(path.read_text(encoding="utf-8", errors="replace"), convert_tool_names=False),
            encoding="utf-8", newline="\n",
        )
        stats["test_md"] += 1

    # Starter project config and the root instruction file as the DSH charter.
    (STUDIO / "templates").mkdir(parents=True, exist_ok=True)
    starter = (SNAPSHOT / "project.yaml").read_text(encoding="utf-8")
    (STUDIO / "templates" / "project.yaml").write_text(
        convert_generic_text(starter), encoding="utf-8", newline="\n")
    charter = convert_markdown((SNAPSHOT / "CLAUDE.md").read_text(encoding="utf-8"), convert_tool_names=True)
    charter = sanitize_prompt(charter)
    (STUDIO / "STUDIO.md").write_text(charter, encoding="utf-8", newline="\n")

    # Keep upstream MIT history and provenance strictly verbatim (no conversion).
    for name in ("LICENSE", "CHANGELOG.md", "UPGRADING.md", "CONTRIBUTING.md", "SECURITY.md"):
        if (SNAPSHOT / name).is_file():
            target = STUDIO / "upstream-docs" / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(SNAPSHOT / name, target)
            stats["upstream_docs_verbatim"] += 1
    return stats


def apply_overrides(overrides_root: Path, studio_root: Path) -> int:
    """Overlay all files under scripts/overrides/<rel> onto studio/<rel>."""
    if not overrides_root.exists():
        print("overrides: none found", flush=True)
        return 0
    count = 0
    for path in sorted(overrides_root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(overrides_root)
        if "__pycache__" in rel.parts or path.suffix == ".pyc" or path.name == ".DS_Store":
            continue
        out = studio_root / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, out)
        count += 1
    print(f"overrides: applied {count} file(s) from {overrides_root.relative_to(RELEASE_ROOT)}", flush=True)
    return count


def run_required_converter(module_name: str, calls: list[tuple[str, tuple]]) -> dict[str, object]:
    """Dynamically import scripts/<module_name>.py and invoke its functions (required)."""
    mod_path = RELEASE_ROOT / "scripts" / f"{module_name}.py"
    if not mod_path.is_file():
        raise SystemExit(f"required converter module missing: {mod_path}")
    spec = importlib.util.spec_from_file_location(module_name, mod_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load converter spec: {mod_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    results: dict[str, object] = {}
    for func_name, args in calls:
        fn = getattr(module, func_name)
        res = fn(*args)
        results[func_name] = res
        print(f"converter: ran {module_name}.{func_name} -> {res}", flush=True)
    return results


def _regenerate_skills_index_json(skill_names: list[str]) -> int:
    """Regenerate studio/docs/skills-index.json from the final overridden skills tree."""
    gen_index = STUDIO / "skills" / "studio-doctor" / "gen-index.sh"
    if not gen_index.is_file():
        raise SystemExit(f"gen-index.sh missing: {gen_index}")
    env = os.environ.copy()
    env["DSH_UE_STUDIO_ROOT"] = str(STUDIO)
    env["LC_ALL"] = "C"
    r = subprocess.run(["bash", str(gen_index)], env=env, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"gen-index.sh failed (rc={r.returncode}): {(r.stdout + r.stderr).strip()}")
    p = STUDIO / "docs" / "skills-index.json"
    data = json.loads(p.read_text(encoding="utf-8"))
    skills = data.get("skills") or []
    if len(skills) != len(skill_names):
        raise SystemExit(
            f"skills-index.json count mismatch: {len(skills)} entries vs {len(skill_names)} built"
        )
    # Fail loudly if any single-quote escape artifact survived.
    for item in skills:
        for field in ("description", "provenance"):
            val = item.get(field)
            if isinstance(val, str) and "''" in val:
                raise SystemExit(f"skills-index.json YAML '' artifact in {item.get('dir')}.{field}: {val!r}")
    counts = data.get("counts") or {}
    return int(counts.get("knowledge", 0))


def _sync_agent_wiring() -> dict[str, dict]:
    """Run studio-doctor/gen-wiring.sh so workflow-skill-map.md and agents/*.md stay in sync."""
    gen_wiring = STUDIO / "skills" / "studio-doctor" / "gen-wiring.sh"
    if not gen_wiring.is_file():
        raise SystemExit(f"gen-wiring.sh missing: {gen_wiring}")
    env = os.environ.copy()
    env["DSH_UE_STUDIO_ROOT"] = str(STUDIO)
    env["LC_ALL"] = "C"
    r = subprocess.run(["bash", str(gen_wiring)], env=env, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"gen-wiring.sh failed (rc={r.returncode}): {(r.stdout + r.stderr).strip()}")
    return {}


def _adapt_workflow_skill_map() -> None:
    """Ensure Snapshot v4 skills/agents and DSH MCP notes are accurate in workflow-skill-map.md."""
    p = STUDIO / "docs" / "workflow-skill-map.md"
    if not p.is_file():
        return
    txt = p.read_text(encoding="utf-8")
    txt = txt.replace(
        "The repository ships with no MCP configuration (`<STUDIO>/tools/mcp/README.md`);",
        "The repository ships with no enabled MCP configuration (`cordis.patch.yml` pre-declares three disabled HTTP rows; see `<STUDIO>/tools/mcp/README.md`);",
    )
    lines = txt.splitlines()
    out: list[str] = []
    add_skills = ["/als-architect", "/als-gasp-architect", "/gasp-architect"]
    add_agents = ["als-blueprint-architect", "als-gasp-blueprint-architect", "gasp-blueprint-architect"]
    add_match = ["`als-blueprint-architect`", "`als-gasp-blueprint-architect`"]
    for line in lines:
        if line.startswith("| `animloco` |"):
            cols = [c.strip() for c in line.strip("|").split("|")]
            if len(cols) >= 5:
                match_cell = cols[1]
                skills_cell = cols[3]
                agents_cell = cols[4]
                for tok in add_match:
                    if tok not in match_cell:
                        match_cell += f", {tok}"
                for s in add_skills:
                    if f"`{s}`" not in skills_cell:
                        skills_cell += f", `{s}`"
                for a in add_agents:
                    if f"`{a}`" not in agents_cell:
                        agents_cell += f", `{a}`"
                cols[1] = match_cell
                cols[3] = skills_cell
                cols[4] = agents_cell
                line = "| " + " | ".join(cols) + " |"
        elif line.startswith("| `/als-architect` |") or line.startswith("| `/als-gasp-architect` |"):
            if line.rstrip().endswith("| — |"):
                line = line.rstrip()[:-5] + "| `animloco` |"
        out.append(line)
    p.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")


def _adapt_core_dsh_docs(skill_count: int, agent_count: int, knowledge_count: int) -> None:
    """Adapt key studio/docs/ and studio/rules/ pages cleanly for DSH runtime."""
    # 1. docs/setup-requirements.md
    sr = STUDIO / "docs" / "setup-requirements.md"
    if sr.is_file():
        sr.write_text(
            f"""# Setup Requirements

UE Studio runs inside DeepSeek Harness (DSH `^0.3.0-rc.2`) and ships {skill_count} skills
and {agent_count} role presets. Standalone CLI guardrail scripts live under
`"$DSH_UE_STUDIO_ROOT/hooks/"` and helpers live under `"$DSH_UE_STUDIO_ROOT/scripts/"`.

## Required

| Tool | Purpose | Install |
| ---- | ---- | ---- |
| **Git** | Version control, branch management | [git-scm.com](https://git-scm.com/) |
| **DeepSeek Harness (DSH)** | AI agent host (`^0.3.0-rc.2`) | Install `@adaseraph/dsh-ue-studio` into your DSH profile |
| **Python 3** | Reads `project.yaml` and runs studio tools/tests | [python.org](https://www.python.org/) (with `pyyaml` for `build.py` / `test_bundle.py`) |
| **Bash** | Runs standalone guardrail & helper scripts | Built into macOS/Linux; [Git for Windows](https://git-scm.com/downloads/win) on Windows |
| **Node.js 20+** | Runs `tools/mcp/lib/` and `tools/blueprint-reader/` | [nodejs.org](https://nodejs.org/) |

## Recommended

| Tool | Used By | Purpose | Install |
| ---- | ---- | ---- | ---- |
| **jq** | Optional CLI hooks | JSON parsing in standalone guardrail scripts (falls back to `grep`/Python) | `winget install jqlang.jq` / `brew install jq` / `apt install jq` |

## Verifying Your Setup

```bash
git --version
bash --version
node --version
python3 --version
jq --version   # optional
```

## Permissions & Host Configuration

DSH replaces host-specific configuration files from the upstream template:

- **Permissions / approvals:** Configure tool permissions in DSH itself. The upstream
  host settings file and statusline script are not shipped in v2.0.0.
- **Personal overrides:** Copy `"$DSH_UE_STUDIO_ROOT/docs/AGENTS-local-template.md"`
  to `AGENTS.local.md` at your game project root (gitignored).
- **MCP servers:** Enable `ue-studio-mcp-unreal`, `ue-studio-mcp-animloco`, or
  `ue-studio-mcp-als-bridge` in DSH Plugins, or generate local-path stdio config via:
  `bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" dsh-config --format yaml --project <path>`
""",
            encoding="utf-8", newline="\n",
        )

    # Compute exact dynamic counts for docs.
    ue_prefix_count = sum(1 for p in (STUDIO / "skills").iterdir() if p.is_dir() and p.name.startswith("ue-"))
    hooks_count = sum(1 for p in (STUDIO / "hooks").glob("*.sh") if p.is_file())
    tpl_dir = STUDIO / "docs" / "templates"
    tpl_total = sum(1 for p in tpl_dir.rglob("*") if p.is_file()) if tpl_dir.is_dir() else 0
    tpl_md = sum(1 for p in tpl_dir.rglob("*.md") if p.is_file()) if tpl_dir.is_dir() else 0

    # 2. docs/config-resolution.md
    cr = STUDIO / "docs" / "config-resolution.md"
    if cr.is_file():
        t = cr.read_text(encoding="utf-8")
        t = re.sub(
            r"````markdown\n!\s*`[^`]+`\n````",
            '```bash\nbash "$DSH_UE_STUDIO_ROOT/hooks/yaml-helper.sh" resolve_config --keys a,b\n```',
            t,
        )
        t = re.sub(
            r"````yaml\nallowed-tools:[^\n]*\n````",
            "```yaml\n# DSH records upstream allowed-tools under metadata.allowed-tools as documentation;\n"
            "# configure enforcement in DSH permission settings.\n```",
            t,
        )
        t = t.replace(
            "The command runs as preprocessing *before the model sees the skill*, and its\n"
            "output replaces the placeholder inline.",
            "In DSH, skills do not run automatic shell preludes on load. Run the **DSH preflight**\n"
            "command at the top of the skill body with the shell tool and use its output.",
        )
        t = t.replace(
            "DeepSeek Harness permission-checks every injected command **before** the skill\n"
            "renders. Outside auto mode, anything that does not come back \"allow\" — including\n"
            "a command that would normally just prompt — **aborts the whole invocation**, and\n"
            "the model never sees the skill. A read-only command such as `git status`, which\n"
            "DeepSeek Harness approves on its own, comes back \"allow\" and runs without a grant. A preloaded skill (`skills:` on an agent) is\n"
            "checked the same way at agent launch, so a failing bootstrap line stops the agent\n"
            "from starting. In default\n"
            "mode, the bootstrap forms behave as follows:",
            "> **DSH note:** DeepSeek Harness does **not** auto-execute `!` shell preludes when a\n"
            "> skill loads; skills emit explicit **DSH preflight** bash blocks that the agent runs\n"
            "> via the shell tool under DSH permission settings. The table below preserves the\n"
            "> historical upstream Claude Code host permission-check rationale for why the command\n"
            "> uses `\"$DSH_UE_STUDIO_ROOT/hooks/yaml-helper.sh\"`:",
        )
        t = t.replace("CLAUDE_SKILL_DIR", "DSH_UE_STUDIO_ROOT")
        t = t.replace("CLAUDE_PROJECT_DIR", "PWD")
        t = t.replace(
            '`bash "${DSH_UE_STUDIO_ROOT}/../../hooks/…"`',
            '`bash "${DSH_UE_STUDIO_ROOT}/hooks/…"`',
        )
        t = re.sub(
            r"- \*\*No `\$\{VAR:-x\}` expansion\.\*\*.*?substitutes them as text before the check\.",
            "- **No `${VAR:-x}` expansion (historical upstream rule).** In upstream Claude Code\n"
            "  hosts that rejected `${VAR:-x}` preludes, plain `${DSH_UE_STUDIO_ROOT}` and `${PWD}`\n"
            "  were substituted as text before checking; in DSH, `DSH_UE_STUDIO_ROOT` is exported\n"
            "  into the shell by `index.js`.",
            t, flags=re.S,
        )
        t = re.sub(
            r"- \*\*No `\$\{PWD\}` for the path\.\*\*.*?\$\{DSH_UE_STUDIO_ROOT\}` always names the skill's own folder\.",
            "- **No `${PWD}` for the studio script path.** `${PWD}` is the user's workspace\n"
            "  directory (which may be a subdirectory), not the installed plugin bundle.\n"
            "  `${DSH_UE_STUDIO_ROOT}` always names the bundle's `studio/` directory (NOT the\n"
            "  skill's own folder), so `yaml-helper.sh` lives at `\"${DSH_UE_STUDIO_ROOT}/hooks/yaml-helper.sh\"`.",
            t, flags=re.S,
        )
        t = t.replace(
            "the settings line ran past DeepSeek Harness's 120-second limit for a skill's `!` line,",
            "in upstream Claude Code hosts, the `!` prelude line could hit that host's 120-second limit (DSH runs DSH preflight commands explicitly via the shell tool instead),",
        )
        t = t.replace(
            "- **The grant is required.** `allowed-tools` is what pre-approves an injected\n"
            "  command. The pattern must include the literal `\"` after the path — a pattern\n"
            "  ending `…yaml-helper.sh *` does not match.\n"
            "- **Any non-zero exit aborts too.** The entry point always exits 0; other\n"
            "  injected commands that can fail end in `|| true`.",
            "- **The grant is required (historical upstream host rule).** In upstream Claude Code,\n"
            "  `allowed-tools` pre-approved an injected command (the pattern needed the literal `\"`\n"
            "  after the path, not `…yaml-helper.sh *`). In DSH, `metadata.allowed-tools` is\n"
            "  documentation only and permissions are enforced by DSH settings.\n"
            "- **Any non-zero exit aborts too (historical upstream host rule).** In upstream hosts\n"
            "  that ran `!` preludes, the entry point always exited 0 and other commands ended in `|| true`.",
        )
        t = re.sub(r"\.claude/settings(?:\.local)?\.json", "DSH permission settings", t)
        t = t.replace("settings.local.json", "AGENTS.local.md / DSH settings")
        t = t.replace("settings.json", "DSH permission settings")
        t = t.replace("no config block", "no preflight output")
        t = t.replace("the config block", "the preflight output")
        t = t.replace("`` !`cmd` ``", "`bash ...` preflight block")
        cr.write_text(t, encoding="utf-8", newline="\n")

    # 3. docs/hooks-reference.md
    hr = STUDIO / "docs" / "hooks-reference.md"
    if hr.is_file():
        hr.write_text(
            """# Hooks Reference (Standalone DSH CLI Guardrails)

In v2.0.0, pure Claude host files (`settings.json` and `statusline.sh`) were **removed**.
All guardrail scripts under `studio/hooks/` are retained as **standalone DSH-compatible CLI
scripts** that resolve runtime assets via `"$DSH_UE_STUDIO_ROOT"` and project files via
`--project-root` / `$PWD` / `project.yaml` / `AGENTS.md`.

DSH permission settings govern interactive tool approval. Invoke guardrail scripts directly
from workflows, CI, or pre-commit checks when you need automated validation.

## Available Guardrail Scripts (`$DSH_UE_STUDIO_ROOT/hooks/`)

| Script | Purpose |
| ------ | ------- |
| `validate-commit.sh` | Check staged commits (conventional message, data JSON, forbidden files) |
| `validate-push.sh` | Guard push targets and pre-push safety checks |
| `validate-read.sh` | Enforce doc read-size guard (`read-guard.sh`) |
| `validate-write.sh` | Guard protected files, config keys, prototype headers (`write-guard.sh`) |
| `validate-registry.sh` | Validate studio registry updates |
| `validate-assets.sh` | Check JSON data files and naming under `assets/` / `Content/` |
| `validate-agent-artifact.sh` | Verify expected subagent output files exist on disk |
| `validate-skill-change.sh` | Advise running `/skill-test` after skill edits |
| `validate-animloco-mcp.sh` | Validate AnimLoco UBT/editor commands (supports `--command "<cmd>"` and isolated ports `8011..8029`) |
| `session-start.sh` | Print sprint context, milestone, git status, active checkpoint |
| `detect-gaps.sh` | Report fresh project / missing docs / AnimLoco readiness |
| `session-stop.sh` | Archive `active.md` on content change and tally session spawns |
| `pre-compact.sh` | Append compaction timestamp to `production/session-logs/compaction-log.txt` |
| `log-agent.sh` / `log-agent-stop.sh` | Audit log start/stop records |
| `log-instructions.sh` | Instruction audit helper |
| `notify.sh` | Optional Windows toast notification |
| `update-check.sh` | Optional release check helper |
| `yaml-helper.sh` | Project config resolver (`resolve_config --keys ...`) |

## Related References

- Input schema notes: `<STUDIO>/docs/hooks-reference/hook-input-schemas.md`
- Runtime permissions & local overrides: `<STUDIO>/docs/settings-local-template.md`
""",
            encoding="utf-8", newline="\n",
        )

    # 4. docs/settings-local-template.md
    slt = STUDIO / "docs" / "settings-local-template.md"
    if slt.is_file():
        slt.write_text(
            """# Local DSH Settings & Override Template

The upstream Claude `settings.local.json` file is not used in DeepSeek Harness (DSH).
Use these DSH mechanisms for personal, uncommitted overrides:

1. **Personal workflow preferences (`AGENTS.local.md`):**
   Copy `"$DSH_UE_STUDIO_ROOT/docs/AGENTS-local-template.md"` to `AGENTS.local.md`
   at the root of your game project (gitignored).
2. **MCP server enablement (`cordis.patch.yml` / DSH Settings):**
   The plugin pre-declares three disabled HTTP MCP rows:
   - `ue-studio-mcp-unreal` (`unreal-mcp`, `http://127.0.0.1:8000/mcp`)
   - `ue-studio-mcp-animloco` (`animloco`, `http://127.0.0.1:8017/mcp`)
   - `ue-studio-mcp-als-bridge` (`als-agent-bridge`, `http://127.0.0.1:8012/mcp`)

   Enable them in DSH Plugins, or generate local-path stdio entries (`ue-mcp`,
   `anim-dump`, `unreal-mcp-proxy`) with:
   ```bash
   bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" dsh-config --format yaml --project /path/to/MyGame.uproject
   ```
3. **Tool permissions & approvals:**
   Configure shell/file approval rules in DSH's own permission settings. Per-skill
   `metadata.allowed-tools` entries in `SKILL.md` are retained as documentation only.
4. **Standalone CLI guardrails:**
   Run scripts under `"$DSH_UE_STUDIO_ROOT/hooks/"` directly from git hooks, CI, or
   skill checks (see `<STUDIO>/docs/hooks-reference.md`).
""",
            encoding="utf-8", newline="\n",
        )

    # 5. docs/AGENTS-local-template.md (renamed from CLAUDE-local-template.md)
    alt = STUDIO / "docs" / "AGENTS-local-template.md"
    if alt.is_file():
        alt.write_text(
            """# AGENTS.local.md Template

Copy this file to the project root as `AGENTS.local.md` for personal overrides.
This file is gitignored and will not be committed.

```markdown
# Personal Preferences

## Model Preferences
- Prefer higher-reasoning models for complex architecture and design reviews
- Use fast models for quick lookups and simple edits

## Workflow Preferences
- Always run tests after code changes
- Compact context proactively on long sessions
- Record durable workspace notes in `production/` or this file

## Local Environment
- Python command: python3 (or py / python on Windows)
- Shell: bash (Git Bash on Windows)
- Unreal Engine path: /path/to/UE_5.8

## Communication Style
- Keep responses concise
- Show file paths in all code references
- Explain architectural decisions briefly

## Personal Shortcuts
- When I say "review", run /code-review on the last changed files
- When I say "status", show git status + sprint progress
```

## Setup

1. Copy this template to your project root:
   ```bash
   cp "$DSH_UE_STUDIO_ROOT/docs/AGENTS-local-template.md" AGENTS.local.md
   ```
2. Edit to match your preferences
3. Verify `AGENTS.local.md` is in `.gitignore` (DSH loads `AGENTS.md` and `AGENTS.local.md` from the project root)
""",
            encoding="utf-8", newline="\n",
        )

    # 6. docs/quick-start.md
    qs = STUDIO / "docs" / "quick-start.md"
    if qs.is_file():
        t = qs.read_text(encoding="utf-8")
        t = t.replace("CLAUDE.local.md", "AGENTS.local.md")
        t = t.replace("CLAUDE-local-template.md", "AGENTS-local-template.md")
        t = re.sub(r"^\s*`?\$DSH_UE_STUDIO_ROOT/settings(?:\.local)?\.json`?[^\n]*\n", "", t, flags=re.M)
        t = re.sub(r"^\s*`?<STUDIO>/settings(?:\.local)?\.json`?[^\n]*\n", "", t, flags=re.M)
        t = re.sub(r"^\s*`?\.claude/settings(?:\.local)?\.json`?[^\n]*\n", "", t, flags=re.M)
        t = re.sub(r"^\s*settings\.json\s+--[^\n]*\n", "", t, flags=re.M)
        t = t.replace("settings.local.json", "DSH permission settings")
        t = t.replace("settings.json", "DSH permission settings")
        t = t.replace("48 specialized AI agents", f"{agent_count} specialized AI agents")
        t = t.replace("48 agent definitions", f"{agent_count} agent definitions")
        t = t.replace(
            "and 81 Unreal knowledge skills (`/ue-*`)",
            f"and {knowledge_count} Unreal knowledge skills ({ue_prefix_count} `/ue-*` + `/ue5-mcp`)",
        )
        t = t.replace(
            "161 slash command definitions (80 workflow + 81 /ue-* knowledge)",
            f"{skill_count} skill definitions ({skill_count - knowledge_count} workflow + {knowledge_count} knowledge: {ue_prefix_count} `/ue-*` + `/ue5-mcp`)",
        )
        t = re.sub(
            r"hooks/\s+--\s+[^\n]+",
            f"hooks/                           -- {hooks_count} standalone CLI guardrail scripts (incl. yaml-helper.sh, update-check.sh)",
            t,
        )
        if tpl_total:
            t = re.sub(
                r"templates/\s+--\s+\d+ document templates[^\n]*",
                f"templates/                     -- {tpl_total} template files ({tpl_md} Markdown document templates + config/YAML; per-section guidance)",
                t,
            )
        qs.write_text(t, encoding="utf-8", newline="\n")

    # 7. rules/agent-memory.md
    am = STUDIO / "rules" / "agent-memory.md"
    if am.is_file():
        t = am.read_text(encoding="utf-8")
        notice = (
            "> **DSH runtime note:** DeepSeek Harness (DSH) has no built-in per-agent memory directory.\n"
            "> Store durable project notes in workspace `production/` (e.g., `production/notes/`)\n"
            "> or `AGENTS.local.md`, and always disclose the path when writing.\n\n"
        )
        t = t.replace('"<STUDIO>/agent-memory/**"', '"production/**"')
        if "**DSH runtime note:**" not in t:
            t = re.sub(r"(# .+\n\n)", r"\1" + notice, t, count=1)
        t = t.replace(
            "`<STUDIO>/agent-memory/` is gitignored, per-agent, and never ships.",
            "In DSH there is no built-in per-agent memory directory (`production/` workspace notes are used instead, and legacy upstream per-agent memory does not ship).",
        )
        t = t.replace("`agent-memory/`", "`production/` workspace notes")
        t = t.replace("agent-memory", "workspace notes")
        am.write_text(t, encoding="utf-8", newline="\n")

    # 8. workflow-docs/WORKFLOW-GUIDE.md
    wg = STUDIO / "workflow-docs" / "WORKFLOW-GUIDE.md"
    if wg.is_file():
        t = wg.read_text(encoding="utf-8")
        t = t.replace("48-agent Unreal studio", f"{agent_count}-agent Unreal studio")
        t = t.replace(
            "161 slash commands (80 workflow + 81 Unreal knowledge",
            f"{skill_count} skills ({skill_count - knowledge_count} workflow + {knowledge_count} Unreal knowledge",
        )
        t = t.replace(
            "and 12 automated hooks.",
            f"and {hooks_count} standalone CLI guardrail scripts.",
        )
        t = t.replace(
            "Start a new DeepSeek Harness session. You should see output from the\n`session-start.sh` hook:",
            "DSH does **not** auto-run `session-start.sh` on session start. Run it manually as a\n"
            "standalone CLI guardrail script (`bash \"$DSH_UE_STUDIO_ROOT/hooks/session-start.sh\"`)\n"
            "to print session context:",
        )
        t = t.replace(
            "If you see this, hooks are working. If not, check `<STUDIO>/settings.json` to",
            "In DSH, run standalone guardrails from `\"$DSH_UE_STUDIO_ROOT/hooks/\"` manually or from CI/git hooks to",
        )
        t = t.replace("settings.json", "DSH permission settings")
        wg.write_text(t, encoding="utf-8", newline="\n")

    # 9. docs/ue-skill-map.md dynamic knowledge count & step 8 cleanup
    usm = STUDIO / "docs" / "ue-skill-map.md"
    if usm.is_file():
        t = usm.read_text(encoding="utf-8")
        if knowledge_count:
            t = t.replace(
                "The routing authority for the 81 Unreal Engine knowledge skills",
                f"The routing authority for the {knowledge_count} Unreal Engine knowledge skills",
            )
        t = re.sub(
            r"8\. \*\*Hide the account copy\*\*.*?(?=\n9\. )",
            "8. **Check for duplicate local skills** if you also keep personal skills in your DSH profile.\n",
            t, flags=re.S,
        )
        usm.write_text(t, encoding="utf-8", newline="\n")

    # 9b. docs/workflow-catalog.yaml & docs/templates/ue-mcp.yml
    for rel_yml in ("docs/workflow-catalog.yaml", "docs/templates/ue-mcp.yml"):
        yp = STUDIO / rel_yml
        if yp.is_file():
            yp.write_text(convert_paths(yp.read_text(encoding="utf-8"), "prose"), encoding="utf-8", newline="\n")

    # 10. Clean minor leftover refs in studio/docs/ & studio/engine-reference/unreal/
    for rel_md in ("docs/rules-reference.md", "docs/context-management.md", "docs/model-tiers.md",
                   "docs/skill-authoring-conventions.md", "docs/skill-portability.md",
                   "docs/skills-reference.md", "docs/effects-map.md", "docs/coordination-rules.md",
                   "docs/agent-teams.md", "docs/ears-requirements-syntax.md",
                   "docs/director-gates.md", "docs/run-and-observe.md"):
        mp = STUDIO / rel_md
        if not mp.is_file():
            continue
        t = mp.read_text(encoding="utf-8")
        if rel_md == "docs/coordination-rules.md":
            t = t.replace("The 81 `/ue-*` knowledge skills", f"The {knowledge_count} Unreal knowledge skills ({ue_prefix_count} `/ue-*` + `/ue5-mcp`)")
            t = t.replace("The 80 workflow commands", f"The {skill_count - knowledge_count} workflow commands")
        if rel_md == "docs/effects-map.md":
            t = t.replace("all 48 agents", f"all {agent_count} agents")
            t = t.replace("All 48 agents", f"All {agent_count} agents")
        if rel_md == "docs/director-gates.md":
            t = t.replace(
                '`` !`bash "${CLAUDE_SKILL_DIR}/../../hooks/yaml-helper.sh" resolve_config --keys review_mode` ``',
                '`bash "$DSH_UE_STUDIO_ROOT/hooks/yaml-helper.sh" resolve_config --keys review_mode`',
            )
        if rel_md == "docs/context-management.md":
            t = t.replace(
                "| `<STUDIO>/hooks/` | Standalone CLI guardrail scripts (upstream `settings.json` removed in v2.0.0) | the harness |",
                "| `<STUDIO>/hooks/` | Standalone CLI guardrail scripts (upstream `settings.json` removed in v2.0.0) | manual CLI / git hooks / CI |",
            )
            t = t.replace(
                "1. **Grant it the way `<STUDIO>/docs/config-resolution.md` shows.** `allowed-tools`\n"
                "   pre-approves commands; it does not restrict them — a skill without the grant\n"
                "   still runs the script, after a permission prompt. An injected `` !`cmd` `` in\n"
                "   the body is stricter: unapproved, it aborts the whole invocation, so it needs\n"
                "   the exact grant that doc gives.",
                "1. **Document permissions the way `<STUDIO>/docs/config-resolution.md` shows.**\n"
                "   *(Historical upstream host behavior: `allowed-tools` pre-approved commands and\n"
                "   unapproved `` !`cmd` `` preludes aborted skill load; in DSH, `metadata.allowed-tools`\n"
                "   is documentation only and shell commands run explicitly under DSH permissions.)*",
            )
        if rel_md == "docs/run-and-observe.md":
            t = t.replace("DeepSeek Harness's `Read` tool renders a PNG.", "DSH's `read` tool renders a PNG.")
            t = t.replace("`Read` the PNG.", "`read` the PNG.")
            t = t.replace(
                "**The `MSYS_NO_PATHCONV=1` prefix is required on Windows:** DeepSeek Harness runs commands\nin Git Bash, which rewrites",
                "**The `MSYS_NO_PATHCONV=1` prefix is required on Windows (Git Bash):** Git Bash rewrites",
            )
            t = t.replace(
                "required on Windows:** DeepSeek Harness runs commands\nin Git Bash, which rewrites",
                "required on Windows (Git Bash):** Git Bash rewrites",
            )
            t = t.replace(
                "required on Windows:** DeepSeek Harness runs commands\nin Git Bash,",
                "required on Windows (Git Bash):** Git Bash",
            )
            t = t.replace("Git Bash:** Git Bash which rewrites", "Git Bash:** Git Bash rewrites")
        if rel_md == "docs/agent-teams.md":
            t = t.replace(
                "Requires the `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1` environment variable.",
                "In DSH, Agent Teams coordination uses the `team_task_*` tools (no experimental Claude Code env var is needed).",
            )
            t = t.replace(
                "Opt-in via `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`. Document first usage here\nwhen adopted.",
                "Available via DSH `team_task_*` tools (upstream Claude Code used an experimental opt-in flag, which is not used in DSH).",
            )
        if rel_md == "docs/model-tiers.md":
            dsh_mt_note = (
                "> **DSH runtime note:** DeepSeek Harness (`PresetDefinition`) does **not** apply\n"
                "> upstream `model:` aliases (`haiku`/`sonnet`/`opus`) or `CLAUDE_CODE_SUBAGENT_MODEL*`\n"
                "> env vars automatically — sessions and subagents run on the caller/session model unless\n"
                "> routed manually in DSH. The tier tables below are retained as **complexity recommendations**\n"
                "> surfaced under `## DSH Runtime Constraints`.\n\n"
            )
            if "**DSH runtime note:**" not in t:
                t = t.replace("# Model Tier Assignment\n\n", "# Model Tier Assignment\n\n" + dsh_mt_note, 1)
            t = t.replace(
                "DeepSeek Harness documents it as applied: it is second in the subagent model",
                "upstream Claude Code documented it as applied: it was second in the subagent model",
            )
            t = t.replace(
                "DeepSeek Harness resolves each alias\nto the current model in that family,",
                "upstream Claude Code resolved each alias\nto the current model in that family (DSH treats these as soft recommendations),",
            )
            t = t.replace(
                "the session's model with your DSH session model selection (upstream `settings.local.json` removed in v2.0.0)\n(Claude Code v2.1.257 or later):",
                "the session's model by selecting it directly in DSH. (Historical upstream Claude Code v2.1.257+ snippet — **not used in DSH**):",
            )
            t = t.replace(
                "```json\n{ \"env\": { \"CLAUDE_CODE_SUBAGENT_MODEL_FORCE\": \"1\" } }\n```",
                "```text\n# Historical upstream Claude Code env var (not honored by DSH):\n# CLAUDE_CODE_SUBAGENT_MODEL_FORCE=1\n```",
            )
            t = t.replace(
                "`CLAUDE_CODE_SUBAGENT_MODEL` alone does",
                "The upstream-only subagent model override variable alone did",
            )
        t = re.sub(r"CLAUDE\.local\.md", "AGENTS.local.md", t)
        mp.write_text(t, encoding="utf-8", newline="\n")

    # Clean unquoted $DSH_UE_STUDIO_ROOT in fenced shell blocks under engine-reference/ and docs/.
    for tree_name in ("engine-reference", "docs", "workflow-docs"):
        tree = STUDIO / tree_name
        if not tree.is_dir():
            continue
        for md in sorted(tree.rglob("*.md")):
            txt = md.read_text(encoding="utf-8", errors="replace")
            if "$DSH_UE_STUDIO_ROOT" not in txt:
                continue
            new_lines = [quote_shell_dsh_root(line) if "$DSH_UE_STUDIO_ROOT" in line else line
                         for line in txt.split("\n")]
            new_txt = "\n".join(new_lines)
            if new_txt != txt:
                md.write_text(new_txt, encoding="utf-8", newline="\n")


def _replace_in_file(rel: str, pairs: list[tuple[str, str]]) -> None:
    p = STUDIO / rel
    if not p.is_file():
        return
    txt = p.read_text(encoding="utf-8", errors="replace")
    new = txt
    for old, repl in pairs:
        new = new.replace(old, repl)
    if new != txt:
        p.write_text(new, encoding="utf-8", newline="\n")


def _polish_m1_residuals() -> None:
    """Clean remaining M1 active Claude-host guidance in skills/, docs/, engine-reference/, agents/, workflow-docs/."""
    # skills/
    _replace_in_file("skills/settings/SKILL.md", [
        ("before the effective\nconfig block:", "before the effective\npreflight output:"),
    ])
    _replace_in_file("skills/anim-architect/CONTRACT.md", [
        ("The Studio repository’s `.mcp.json` is never written by this workflow.",
         "The Studio repository’s DSH MCP config (`cordis.patch.yml` / installer state) is never written by this workflow."),
    ])
    _replace_in_file("skills/design-review/SKILL.md", [
        ("a separate independent Claude session",
         "a separate independent DSH subagent session"),
    ])
    _replace_in_file("skills/dev-story/SKILL.md", [
        ("or adds `Bash(<that executable> *)` to `<STUDIO>/settings.local.json`.",
         "or configures command approval in DSH permission settings."),
    ])
    _replace_in_file("skills/skill-hunt/SKILL.md", [
        ("改 `<STUDIO>/settings.json` 或 hooks", "改 DSH 权限设置或 standalone hooks"),
        ("本 studio `settings.json` 的 deny 列表已经挡掉了一部分（`rm -rf`、`git push --force`、`cat *.env`）,",
         "DSH 权限设置与审批策略可拦截一部分破坏性操作（`rm -rf`、`git push --force`、`cat *.env`）；上游 `settings.json` 在 v2.0.0 已移除，"),
    ])
    _replace_in_file("skills/skill-test/SKILL.md", [
        ("not that Claude follows them when it", "not that the agent follows them when it"),
        ("which Claude", "which the agent"),
        ("Claude-evaluated reasoning check", "LLM-evaluated reasoning check"),
    ])
    _replace_in_file("skills/ue-mcp-skill-sync/SKILL.md", [
        ("**`.mcp.json` 在项目根，不在 `<STUDIO>/` 里。** 只搬 `<STUDIO>/` 会导致 MCP 完全连不上，",
         "**DSH MCP 配置在宿主侧（`cordis.patch.yml` / DSH Settings），不在 `<STUDIO>/` 里。** 只搬 `<STUDIO>/` 不会自动启用 MCP 连接，"),
        ("| `.mcp.json` | **必须**——没有它 MCP 连不上，本 skill 也就无从谈起 |",
         "| DSH MCP 配置 | **必须**——启用 `cordis.patch.yml` 中预声明的 HTTP 行，或用 `setup-mcp.sh dsh-config` 生成本地 stdio 配置 |"),
        ('→ 搬 "$DSH_UE_STUDIO_ROOT/" + .mcp.json，并在新工程现场解析引擎路径',
         '→ 使用 "$DSH_UE_STUDIO_ROOT/" + DSH MCP 配置（`cordis.patch.yml` / `dsh-config`），并在新工程现场解析引擎路径'),
        ('1. 复制 "$DSH_UE_STUDIO_ROOT/" 与 .mcp.json 到新工程根目录（按上表决定要不要带 docs/）',
         '1. 在目标工程配置 DSH MCP 连接（启用预声明 HTTP 行或运行 `setup-mcp.sh dsh-config`）'),
        ('2. 按 "$DSH_UE_STUDIO_ROOT/agent-memory/README.md" 清理 agent-memory/（记忆天然有主，不跟着搬）',
         '2. 清理工程自己的 `production/` 工作区笔记（DSH 无内置 `agent-memory/` 目录）'),
        ("且编辑器正在运行、MCP 端点可达（.mcp.json 指向的地址）",
         "且编辑器正在运行、MCP 端点可达（DSH MCP 配置指向的地址）"),
        ("（插件、自启、生成 `.mcp.json`、proxy）",
         "（插件、自启、生成 DSH MCP 配置、proxy）"),
        ("`.mcp.json` 存在且端点正确、`ModelContextProtocol` 插件已启用、编辑器正在运行。",
         "DSH MCP 服务已启用且端点正确、`ModelContextProtocol` 插件已启用、编辑器正在运行。"),
        ("- [ ] 移植时**带上了 `.mcp.json`**（它在项目根，不在 `<STUDIO>/` 里；漏了 MCP 直接连不上）",
         "- [ ] 移植时**配置了 DSH MCP 连接**（`cordis.patch.yml` / `setup-mcp.sh dsh-config`；漏了 MCP 直接连不上）"),
    ])
    _replace_in_file("skills/ue5-mcp/SKILL.md", [
        ("首次给工程配 MCP（插件、自启、`.mcp.json`、proxy）",
         "首次给工程配 MCP（插件、自启、DSH MCP 配置、proxy）"),
        ("连的是 **ue-mcp**（`.mcp.json` 里的 `ue-mcp`，工具名 `mcp__ue-mcp__*`）时",
         "连的是 **ue-mcp**（DSH MCP 配置里的 `ue-mcp`，工具名 `mcp__ue-mcp__*`）时"),
        ("`unreal-mcp` in `.mcp.json`, or `unreal-mcp-proxy` when the",
         "`unreal-mcp` in DSH MCP config (`cordis.patch.yml` / `dsh-config`), or `unreal-mcp-proxy` when the"),
        ("`AllToolsets`, auto-start, generate `.mcp.json`, the optional proxy, verifying.",
         "`AllToolsets`, auto-start, configure DSH MCP (`cordis.patch.yml` / `setup-mcp.sh dsh-config`), the optional proxy, verifying."),
        ("Applies when `.mcp.json` holds a `ue-mcp` entry",
         "Applies when DSH MCP config holds a `ue-mcp` entry"),
        ("`<STUDIO>/settings.json` denies `mcp__ue-mcp__feedback`.",
         "configure DSH permission settings to deny `mcp__ue-mcp__feedback` (upstream `settings.json` is removed in v2.0.0)."),
        ("so no feedback hook lands in `<STUDIO>/settings.json` and no second copy of",
         "so no feedback hook is written and no second copy of"),
        ("`<STUDIO>/settings.json` 里没有 `npx ue-mcp hook`，`<STUDIO>/skills/` 里没有 `ue-mcp-workflow` 等六个副本（§0b.4）",
         "DSH 配置与仓库里没有 `npx ue-mcp hook`，`<STUDIO>/skills/` 里没有 `ue-mcp-workflow` 等六个副本（§0b.4）"),
    ])
    _replace_in_file("skills/ue-editor-tools/references/scenario-expert/overview.md", [
        ("your MCP client via `.mcp.json`", "your DSH MCP configuration"),
        ("`ModelContextProtocol.GenerateClientConfig ClaudeCode` writes `.mcp.json`;",
         "configure DSH via `cordis.patch.yml` or `setup-mcp.sh dsh-config` (do not write `.mcp.json`);"),
    ])
    _replace_in_file("skills/ue-editor-tools/references/scenario-pipeline-automation/overview.md", [
        ("(`<STUDIO>/settings.json` denies it)", "(enforced by DSH permissions and review rules)"),
    ])
    _replace_in_file("skills/ue-editor-tools/references/scenario-pipeline-automation/sources.md", [
        ("(`~/.claude/skills/scenario-maya-pipeline-scripting`)",
         "(`$DSH_SKILLS_DIR/scenario-maya-pipeline-scripting` or upstream skill path)"),
    ])
    _replace_in_file("skills/ue-materials-rendering/references/scenario-materials/procedures.md", [
        ('SKILLS = os.environ.get("UE_SKILLS", os.path.expanduser("~/.claude/skills"))',
         'SKILLS = os.environ.get("UE_SKILLS", os.environ.get("DSH_SKILLS_DIR", os.path.expanduser("~/.dsh/skills")))'),
    ])
    _replace_in_file("skills/ue-uasset-forensics/references/blueprint-reader.md", [
        ("`~/.claude/skills` and `~/.agents/skills`",
         "`~/.dsh/skills` (via `dsh` target) and `~/.agents/skills`"),
    ])
    _replace_in_file("skills/als-reconstruct/SKILL.md", [
        ("`E:/claudelearning/ALSRefactored`", "`<ALS_SOURCE>` (read-only ALS-Refactored checkout)"),
    ])
    _replace_in_file("skills/ue-module-build-system/references/quodsoler-5.8/overview.md", [
        ("the the project's context file (`CLAUDE.md` / `AGENTS.md`) file",
         "the project's context file (`CLAUDE.md` / `AGENTS.md`)"),
        ("the the project's context file (`AGENTS.md`) file",
         "the project's context file (`AGENTS.md`)"),
    ])

    # docs/
    _replace_in_file("docs/ue-skill-map.md", [
        ("`<STUDIO>/settings.json` sets\n   `skillListingBudgetFraction` so every description stays in the listing — over\n   budget, DeepSeek Harness silently drops the descriptions of the least-used skills,",
         "DSH loads every skill description from `studio/skills/` via\n   `dsh-skill-filesystem` (upstream `settings.json` is removed in v2.0.0) —"),
        ("on list_toolsets/call_tool, ue-mcp, .mcp.json, or editor automation;",
         "on list_toolsets/call_tool, ue-mcp, DSH MCP config, or editor automation;"),
        ("`detect-gaps.sh` Checks 0d–0e", "`detect-gaps.sh` Check 0e"),
        ("Some of these skills may also be enabled on the user's claude.ai account (twenty\n"
         "are for some maintainers). DeepSeek Harness syncs those into\n"
         "`~/.claude/skills/synced/` and lists each one to Claude as `anthropic-skills:<name>`",
         "Upstream note: if duplicate skills also exist in a user's personal skill directory\n"
         "(historically synced account copies in upstream Claude Code hosts, listed as `anthropic-skills:<name>`),"),
        ("`<STUDIO>/settings.json` hides the account copies for this project only:",
         "In upstream Claude Code hosts, `settings.json` hid account copies with:"),
        ("verified against Claude Code 2.1.281 by reading the `skills` list in a session's",
         "historical upstream note from Claude Code 2.1.281:"),
        ("To remove them everywhere,\n  turn them off in the claude.ai skills settings instead.",
         "In DSH, remove or disable duplicate copies in your personal DSH skills directory."),
        ("`<STUDIO>/settings.json` ships:",
         "Upstream Claude Code hosts shipped (not used in DSH v2.0.0):"),
        ("The plugin supplies no MCP connection of its own (no `.mcp.json`), so nothing is lost.",
         "The plugin supplies no MCP connection of its own, so nothing is lost."),
        ("`~/.claude/plugins` and names any copy that is still enabled, with the key to add to\n`<STUDIO>/settings.local.json`.",
         "installed personal skill directories and reports duplicate copies (DSH does not use `settings.local.json`)."),
        ("by that key; `detect-gaps.sh` Check 0d derives what is installed under\ninstalled personal skill directories and reports duplicate copies (DSH does not use `settings.local.json`).",
         "by that key; disable any duplicate external copy in DSH Plugins (DSH does not use `settings.local.json` or `detect-gaps.sh` Check 0d)."),
        ("verified on DeepSeek Harness\n2.1.304:", "historical upstream Claude Code 2.1.304 note:"),
        ("verified on DeepSeek\nHarness 2.1.304:", "historical upstream Claude Code 2.1.304 note:"),
        ("a `<STUDIO>/settings.json` deny on `mcp__ue-mcp__feedback`",
         "DSH permission settings denying `mcp__ue-mcp__feedback`"),
    ])
    _replace_in_file("docs/effects-map.md", [
        ("neither does `statusline.sh`.", "the upstream statusline script was removed in v2.0.0."),
        ("> **Stage detection is always independent of session state.** `statusline.sh`\n"
         "> auto-detects stage from `project.yaml` `project.stage` or artifact heuristics regardless\n"
         "> of `session_state` value, and so is the breadcrumb: `statusline.sh` never reads\n"
         "> `session_state`. (At `workflow: minimal` the status line shows the story count\n"
         "> instead of the stage.)",
         "> **Stage detection is always independent of session state.** Upstream statusline\n"
         "> reporting (`statusline.sh`, removed in v2.0.0) detected stage from `project.yaml`\n"
         "> `project.stage` or artifact heuristics regardless of `session_state` (in DSH, run\n"
         "> `project-state.sh` or `session-start.sh` explicitly)."),
        ("intended readers: `session-start.sh`, `statusline.sh`)",
         "intended reader: `session-start.sh`; upstream `statusline.sh` removed in v2.0.0)"),
        ("`statusline.sh` shows context usage in yellow;",
         "the removed upstream statusline script showed context usage in yellow;"),
        ("active. Adds the checkpoint", "active (when run as standalone CLI). Adds the checkpoint"),
        ("add nothing to Claude's context.", "add nothing to the agent's context."),
        ("PreCompact output never reaches Claude;", "PreCompact output never reaches the agent;"),
        ("compaction hook output never reaches Claude)", "compaction hook output never reaches the agent)"),
        ("how a hook's output reaches the user and Claude.", "how a standalone guardrail script's output is reported."),
        ("a newer DeepSeek Harness Game\nStudios release is out", "a newer UE Studio release is out"),
        ("a newer Claude Code Game\nStudios release is out", "a newer UE Studio release is out"),
        ("a newer DeepSeek\nHarness Game Studios release is out", "a newer UE Studio release is out"),
        ('*"Update: Claude\n> Code Game Studios 1.3.0 is out (this project has 1.2.0).',
         '*"Update: DSH UE Studio 2.0.0 is out (installed: 1.x).'),
        ('*"Update: DeepSeek\n> Harness Game Studios 1.3.0 is out (this project has 1.2.0).',
         '*"Update: DSH UE Studio 2.0.0 is out (installed: 1.x).'),
        ("`~/.cache/claude-code-game-studios/latest-release`",
         "`~/.cache/dsh-ue-studio/latest-release`"),
        ("`api.github.com/repos/Donchitos/Claude-Code-Game-Studios/releases/latest`",
         "`api.github.com/repos/AdaSeraph/DS-UE-Workflow-plugin/releases/latest`"),
    ])
    _replace_in_file("docs/context-management.md", [
        ("`statusline.sh` (breadcrumb, Production+ only)", "standalone scripts (`statusline.sh` removed in v2.0.0)"),
        ("Event-driven — wired into `settings.json` and fired by DeepSeek Harness",
         "Standalone CLI guardrail scripts (upstream `settings.json` removed in v2.0.0)"),
        ("| the harness |", "| manual CLI / git hooks / CI |"),
    ])
    _replace_in_file("docs/hooks-reference/hook-input-schemas.md", [
        ("This documents the JSON payloads each DeepSeek Harness hook receives on stdin for every\n"
         "event type, and how a hook's output reaches the user and Claude.",
         "This documents the historical upstream Claude Code hook JSON payloads received on stdin for\n"
         "each event type (kept as reference for the standalone CLI scripts in `studio/hooks/`)."),
        ("The full per-event table is in the DeepSeek Harness hooks documentation.",
         "The full per-event table is in the upstream Claude Code hooks documentation (DSH runs `studio/hooks/*.sh` as standalone CLI scripts)."),
        ("**Output is capped at 10,000 characters (observed; the DeepSeek Harness hooks documentation does not state it).**",
         "**Output was capped at 10,000 characters in upstream Claude Code hosts (historical origin note).**"),
        ("Past the cap DeepSeek Harness saves\nthe text to a file and passes a path",
         "Past that cap, upstream Claude Code hosts saved\nthe text to a file and passed a path"),
        ("such as the user's own `~/.claude/skills/`.",
         "such as the user's own personal skills directory (`~/.dsh/skills/`)."),
        ("shows stderr to Claude, so it can fix what it just wrote.",
         "prints stderr to the caller/agent so it can fix what it just wrote."),
        ("Claude Code 2.1.63", "upstream host 2.1.63"),
        ("reference is the DeepSeek Harness hooks documentation (https://code.claude.com/docs/en/hooks).",
         "reference for the original payload schema is https://code.claude.com/docs/en/hooks (DSH runs `studio/hooks/*.sh` as standalone CLI scripts)."),
    ])
    # Replace remaining active "to Claude" / "from Claude" / "reach Claude" prose in hook-input-schemas.md
    hs = STUDIO / "docs" / "hooks-reference" / "hook-input-schemas.md"
    if hs.is_file():
        t = hs.read_text(encoding="utf-8", errors="replace")
        t2 = re.sub(r"\bClaude\b(?! Code)", "the agent", t)
        if t2 != t:
            hs.write_text(t2, encoding="utf-8", newline="\n")
    _replace_in_file("docs/model-tiers.md", [
        ("one line in your `<STUDIO>/settings.local.json`\n(Claude Code v2.1.257 or later):",
         "your DSH session model selection directly. *(Historical upstream Claude Code v2.1.257+ snippet — **not used in DSH**)*:"),
        ("one line in your `<STUDIO>/settings.local.json`\n(DeepSeek Harness v2.1.257 or later):",
         "your DSH session model selection directly. *(Historical upstream Claude Code v2.1.257+ snippet — **not used in DSH**)*:"),
        ("one line in your `<STUDIO>/settings.local.json`",
         "your DSH session model selection (upstream `settings.local.json` removed in v2.0.0)"),
        ("Claude starts the skill itself", "the agent starts the skill itself"),
        ("when Claude starts", "when the agent starts"),
        ("a `model` Claude passes", "a `model` the caller passes"),
    ])
    _replace_in_file("docs/rules-reference.md", [
        ("`<STUDIO>/CLAUDE.md`", "`<STUDIO>/STUDIO.md`"),
        ("`agent-memory.md` | `<STUDIO>/agent-memory/**`",
         "`agent-memory.md` | workspace `production/` notes (no built-in `agent-memory/` in DSH)"),
        ("`settings.json` denies `Edit` on them",
         "DSH permission settings govern `Edit` on them (upstream `settings.json` removed in v2.0.0)"),
        ("Claude Code 2.1.282", "upstream host 2.1.282"),
    ])
    _replace_in_file("docs/skills-reference.md", [
        ("`skillOverrides` in your own `<STUDIO>/settings.local.json`",
         "DSH plugin/skill configuration (upstream `settings.local.json` removed in v2.0.0)"),
    ])
    _replace_in_file("docs/skill-authoring-conventions.md", [
        ("写了，Claude 就看不到这条 skill 的描述", "写了，代理就看不到这条 skill 的描述"),
        ("（`<STUDIO>/settings.json` 的", "（DSH 通过 `dsh-skill-filesystem` 加载清单；上游 `settings.json` 已移除，原"),
    ])
    _replace_in_file("docs/skill-portability.md", [
        ("`<STUDIO>/` 里唯一**不**通用化的是 `agent-memory/`",
         "DSH 中**无**内置 `agent-memory/` 目录，持久化笔记请写入工程 `production/`"),
        ("见 `<STUDIO>/agent-memory/README.md` 与 §5 第 2 步。",
         "见 `<STUDIO>/rules/agent-memory.md` 与 §5 第 2 步。"),
        ("`<STUDIO>/agent-memory/` 随 `<STUDIO>/` 一起走，但记忆是有主的。",
         "DSH 无内置 `agent-memory/` 目录；工程持久化笔记位于工作区 `production/`，迁移时需单独清理。"),
        ("照 `<STUDIO>/agent-memory/README.md` 的三步走：",
         "按 `<STUDIO>/rules/agent-memory.md` 清理工程 `production/` 笔记："),
        ("`agent-memory ... belongs to another project`",
         "notes belonging to another project"),
        ("`~/.claude/skills/` 里若有同名 skill",
         "`~/.dsh/skills/` 里若有同名 skill"),
    ])
    _replace_in_file("docs/coordination-rules.md", [
        ("Started by Claude through the Skill tool", "Started by the agent through the `skill` tool"),
    ])
    _replace_in_file("docs/templates/session-state.md", [
        ("Do not delete the markers themselves — `statusline.sh`\n    expects them to exist.",
         "Do not delete the markers themselves — standalone status scripts may\n    inspect them (`statusline.sh` was removed in v2.0.0)."),
    ])
    for tmpl in ("architecture-doc-from-code.md", "concept-doc-from-prototype.md", "design-doc-from-implementation.md"):
        _replace_in_file(f"docs/templates/{tmpl}", [
            ("Claude (reverse-doc)", "DSH agent (reverse-doc)"),
        ])

    # engine-reference/
    _replace_in_file("engine-reference/README.md", [
        ("Claude's training data has a knowledge cutoff", "Model training data has a knowledge cutoff"),
    ])
    _replace_in_file("engine-reference/unreal/epic-ue-skills-plugin.md", [
        ("；DeepSeek Harness 侧在本工程禁用该插件，避免两套 skill 同时触发",
         "；DSH 侧无需安装该 Claude Code 插件（避免与随包 skill 重复触发）"),
        ("`<STUDIO>/settings.json` 既有的 SessionStart 链", "DSH standalone CLI 护栏（`studio/hooks/`）"),
        ("源码构建下 `.mcp.json` 写在工作区根这一点", "源码构建下 MCP 端点配置在宿主侧（DSH `cordis.patch.yml` / `dsh-config`）这一点"),
        ("但不高于工程自身的 CLAUDE.md / AGENTS.md；", "但不高于工程自身的 `AGENTS.md`（或历史 `CLAUDE.md`）；"),
        ("`<STUDIO>/settings.json` 带 `\"enabledPlugins\": { \"unreal-engine-skills-for-claude-code@claude-plugins-official\": false }`。",
         "DSH 不使用 `settings.json`；如同时安装了同名外部插件，请在 DSH 插件设置中禁用它。"),
        ("插件不提供 MCP 连接本身（上游不带 `.mcp.json`），禁用它不损失任何能力。",
         "插件不提供 MCP 连接本身，禁用它不损失任何能力。"),
        ("在会话开始时从 `~/.claude/plugins` 里实际安装的清单推导，点名任何未被禁用的副本，并给出要加进",
         "DSH 不扫描上游个人插件目录；如存在同名外部副本，请在 DSH 插件页检查并禁用，"),
        ("  `<STUDIO>/settings.local.json` 的键。",
         "  避免与随包技能重复加载。"),
    ])
    _replace_in_file("engine-reference/unreal/scenario-ue-mcp-merge.md", [
        ("`init` 写 `.mcp.json` / 装反馈 hook / 拷 skill 的行为",
         "`init` 写 MCP 配置 / 装反馈 hook / 拷 skill 的行为"),
        ("`<STUDIO>/settings.json` 拒绝 `mcp__ue-mcp__feedback`",
         "DSH 权限设置拒绝 `mcp__ue-mcp__feedback`"),
        ("已提交的根 `.mcp.json` | `.mcp.json` 由编辑器（Epic）或 `init`（ue-mcp）按本机工程路径生成",
         "已提交的宿主 MCP 配置 | 本地 stdio/项目路径由 `setup-mcp.sh dsh-config` 或 `init` 按本机工程路径生成"),
        ("ue-mcp 仓库自身的 `<STUDIO>/STUDIO.md`、`<STUDIO>/settings.json`",
         "ue-mcp 仓库自身的说明文件与主机设置（v2.0.0 已移除 `settings.json`）"),
    ])
    _replace_in_file("engine-reference/unreal/ue-ecosystem-merge.md", [
        ("不运行 `install-skill.mjs`（它装到用户的 `~/.claude/skills`）",
         "不运行 `install-skill.mjs`（DSH 版装到 `$DSH_SKILLS_DIR`，默认 `~/.dsh/skills`）"),
    ])

    # agents/ (devops-engineer and lead-programmer are handled in build_agents() directly)
    _replace_in_file("agents/als-reconstruction-engineer.md", [
        ("`E:/claudelearning/ALSRefactored`", "`<ALS_SOURCE>` (read-only ALS-Refactored checkout)"),
    ])

    # workflow-docs/
    _replace_in_file("workflow-docs/P0_TRACEABILITY_MATRIX.md", [
        (r"`D:\AnmationBP\Claude-Code-Game-Studios`", "`<STUDIO>`"),
    ])
    _replace_in_file("workflow-docs/WORKFLOW-GUIDE.md", [
        ("DeepSeek Harness Game Studios", "UE Studio"),
        ("Ask Claude to create a post-mortem", "Ask the agent to create a post-mortem"),
        ("its output does not reach Claude", "its output does not reach the agent"),
    ])


def sanitize_published_notes(skill_names: list[str], agent_count: int) -> None:
    """Resolve outdated upstream notes, regenerate skills-index.json, and apply dynamic v2.0.0 DSH adaptations."""
    knowledge_count = _regenerate_skills_index_json(skill_names)
    ue_prefix_count = sum(1 for p in (STUDIO / "skills").iterdir() if p.is_dir() and p.name.startswith("ue-"))
    _adapt_workflow_skill_map()

    p = STUDIO / "docs" / "ue-skill-map.md"
    if p.is_file():
        text = p.read_text(encoding="utf-8")
        pattern = re.compile(r"\*\*License note\.\*\*.*?(?=\n\n|\Z)", re.S)
        replacement = (
            "**License note.** The five XG-course-derived skills previously carried "
            "private-course license marks in their metadata. The studio owner confirmed "
            "authorship and authorized their publication under MIT in this DSH plugin "
            "(2026-12-15); their provenance remains recorded."
        )
        new = pattern.sub(replacement, text, count=1)
        if new != text:
            p.write_text(new, encoding="utf-8", newline="\n")

    _adapt_core_dsh_docs(len(skill_names), agent_count, knowledge_count)
    _polish_m1_residuals()

    charter = STUDIO / "STUDIO.md"
    if charter.is_file():
        c = charter.read_text(encoding="utf-8")
        c = re.sub(
            r"# (?:Claude Code|DeepSeek Harness) Game Studios -- Game Studio Agent Architecture",
            "# UE Studio — Game Studio Agent Architecture",
            c,
        )
        c = re.sub(
            r"managed through \d+ coordinated(?:\s+(?:DeepSeek Harness|Claude Code)\s+subagents)?",
            f"managed through {agent_count} coordinated DSH role presets and {len(skill_names)} skills",
            c,
        )
        if knowledge_count:
            c = re.sub(
                r"and \d+ Unreal knowledge skills(?:\s*\n\s*>\s*|\s+)\(`/ue-\*`\)",
                f"and {knowledge_count} Unreal knowledge skills\n> ({ue_prefix_count} `/ue-*` + `/ue5-mcp`)",
                c,
            )
        c = c.replace(
            "after any compaction, crash, or\n  `/clear`.",
            "after any compaction, crash, or\n  session reset.",
        )
        c = c.replace(
            "> **Auto-invoke mode:** every skill loads itself when the work matches — in this\n"
            "> session and inside every agent (all agents carry the `Skill` tool).",
            "> **Skills are model-invoked:** the skill catalog is available in this preset and\n"
            "> in each role preset. Load a skill with the `skill` tool, or invoke it as\n"
            "> `/name`, when the work matches.",
        )
        c = c.replace(
            "skill and an agent — `<STUDIO>/docs/workflow-skill-map.md`, guarded by `/studio-doctor wiring`.",
            "skill and an agent — `<STUDIO>/docs/workflow-skill-map.md`; the plugin tests and\n"
            "> maintenance commands check the DSH wiring.",
        )
        c = c.replace(
            "(exempt: `active.md` appends, agent memory, a subagent's new file at the path\n"
            "  its orchestrating skill named; see `<STUDIO>/rules/agent-memory.md`)",
            "(exempt: `active.md` appends, workspace notes in `production/`, and a subagent's\n"
            "  new file at the path its orchestrating skill named; see `<STUDIO>/rules/agent-memory.md`)",
        )
        c = c.replace(
            "- Started outside this file's folder? Warn first: hooks, deny rules and the\n"
            "  ask-first mode load only when DeepSeek Harness starts here",
            "- DSH permissions and approvals govern tool use. Upstream host `settings.json` and\n"
            "  `statusline.sh` are removed in v2.0.0; guardrail scripts under\n"
            "  `\"$DSH_UE_STUDIO_ROOT/hooks/\"` run as standalone CLI checks.",
        )
        # Ensure @<STUDIO>/... imports stay unquoted.
        c = re.sub(r'^@"<STUDIO>/', "@<STUDIO>/", c, flags=re.M)
        charter.write_text(c, encoding="utf-8", newline="\n")


def extract_mcp_servers_from_cordis() -> list[str]:
    """Read serverName values for @deepseek-ai/dsh-mcp-manager/server rows in cordis.patch.yml."""
    cordis = RELEASE_ROOT / "cordis.patch.yml"
    if not cordis.is_file():
        print("warning: cordis.patch.yml not found; mcpServers empty", flush=True)
        return []
    doc = yaml_load(cordis.read_text(encoding="utf-8"))
    names: list[str] = []
    if isinstance(doc, list):
        for entry in doc:
            if not isinstance(entry, dict):
                continue
            for row in entry.get("insert") or []:
                if not isinstance(row, dict):
                    continue
                if row.get("name") == "@deepseek-ai/dsh-mcp-manager/server":
                    cfg = row.get("config") or {}
                    sname = cfg.get("serverName")
                    if isinstance(sname, str) and sname.strip():
                        names.append(sname.strip())
    return names


def write_manifest(agents: dict[str, dict], skill_names: list[str] | None = None) -> None:
    skills_dir = STUDIO / "skills"
    if skill_names is None:
        skill_names = sorted(p.name for p in skills_dir.iterdir() if p.is_dir() and (p / "SKILL.md").is_file())
    preflights = [
        n for n in skill_names
        if "DSH preflight" in (skills_dir / n / "SKILL.md").read_text(encoding="utf-8")
    ]
    delegating_names = sorted(
        name for name, a in agents.items()
        if "Agent" in a["tools"] and "Agent" not in a["disallowed"]
    )
    hooks_dir = STUDIO / "hooks"
    hooks_count = sum(1 for p in hooks_dir.glob("*.sh") if p.is_file()) if hooks_dir.is_dir() else 0
    scripts_dir = STUDIO / "scripts"
    scripts_count = sum(1 for p in scripts_dir.iterdir() if p.is_file()) if scripts_dir.is_dir() else 0
    st_dir = STUDIO / "studio-tests"
    studio_test_specs = 0
    if st_dir.is_dir():
        for sub in ("skills", "agents"):
            d = st_dir / sub
            if d.is_dir():
                studio_test_specs += sum(1 for p in d.rglob("*.md") if p.is_file())
    mcp_servers = extract_mcp_servers_from_cordis()
    pkg = json.loads((RELEASE_ROOT / "package.json").read_text(encoding="utf-8"))
    dsh_range = pkg.get("engines", {}).get("dsh")
    if not isinstance(dsh_range, str) or not dsh_range.strip():
        raise SystemExit("package.json engines.dsh is missing or invalid")
    manifest = {
        "schema": 2,
        "package": PKG_NAME,
        "sourceCommit": ACTIVE_COMMIT,
        "dshRange": dsh_range,
        "rootPreset": "ue-studio",
        "rolePresetPrefix": "ue-studio-",
        "counts": {
            "skills": len(skill_names),
            "skillsWithDSHPreflight": len(preflights),
            "agents": len(agents),
            "rolePresets": len(agents),
            "delegatingAgents": len(delegating_names),
            "hooks": hooks_count,
            "scripts": scripts_count,
            "studioTestSpecs": studio_test_specs,
        },
        "skills": skill_names,
        "skillsWithDSHPreflight": preflights,
        "agents": [
            {
                "name": name,
                "role": name,
                "preset": f"ue-studio-{name}",
                "sourcePath": f".claude/agents/{name}.md",
                "agentTool": name in delegating_names,
                "webSearch": "WebSearch" in agents[name]["tools"],
                "webFetch": "WebFetch" in agents[name]["tools"],
                "bash": "Bash" in agents[name]["tools"] and "Bash" not in agents[name]["disallowed"],
                "model": agents[name].get("model"),
                "maxTurns": agents[name].get("maxTurns"),
                "memory": agents[name].get("memory"),
                "isolation": agents[name].get("isolation"),
                "skills": agents[name].get("skills") or [],
                **({"relatedAgents": agents[name]["related_agents"]} if agents[name].get("related_agents") else {}),
            }
            for name in sorted(agents)
        ],
        "mcpServers": mcp_servers,
        "notes": {
            "hooksMode": "standalone-cli",
            "settingsJsonRemoved": True,
            "statuslineRemoved": True,
            "upstreamDocsVerbatim": True,
            "perSkillToolAllowlistsEnforced": False,
            "uncommittedSourceChangeExcluded": False,
            "sourceCounts": f"{len(skill_names)} skills and {len(agents)} agent files ({len(delegating_names)} delegating).",
        },
    }
    (STUDIO / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8", newline="\n",
    )


def write_notices() -> None:
    """Generate the attribution document from DSH skill metadata and bundled licenses."""
    entries = []
    for p in sorted((STUDIO / "skills").glob("*/SKILL.md")):
        meta, _ = split_frontmatter(p.read_text(encoding="utf-8"), str(p))
        md = meta.get("metadata") or {}
        lic = md.get("upstream-license") or md.get("license")
        if not lic:
            continue
        lic_text = re.sub(r"\s+", " ", str(lic)).strip()
        prov = re.sub(r"\s+", " ", str(md.get("provenance", ""))).strip()
        for old, new in (
            ("Keep the host repository private", "published under MIT in this DSH plugin (author-confirmed)"),
            ("enrolled students only", "author-confirmed for MIT publication"),
            ("no commercial redistribution", "published under MIT in this DSH plugin (author-confirmed)"),
        ):
            lic_text = lic_text.replace(old, new)
        entries.append((p.parent.name, lic_text, prov))

    license_files = []
    for p in sorted((STUDIO / "tools").rglob("*")):
        if p.is_file() and p.name.upper().startswith(("LICENSE", "NOTICE", "COPYING")):
            license_files.append(p.relative_to(RELEASE_ROOT).as_posix())

    lines = [
        "# Third-party notices",
        "",
        "This repository contains a DSH port of Claude Code Game Studios (Unreal Edition).",
        "The source studio is MIT licensed by Donchitos. The port and its DSH integration",
        "are MIT licensed by AdaSeraph; the shared license text is in [LICENSE](LICENSE).",
        "",
        "The source snapshot is commit `" + ACTIVE_COMMIT + "`. Provenance and",
        "third-party-derived parts recorded by the source studio are retained below.",
        "Some skills and reference documents are adapted from third-party MIT or",
        "Apache-2.0 material; their original notices remain in the relevant skill",
        "metadata and reference files. Bundle license files under `studio/tools/`",
        "remain in place.",
        "",
        "The repository owner confirmed authorship of studio content previously",
        "marked with redistribution restrictions, and authorized its publication in",
        "this MIT-licensed plugin (2026-12-15). Third-party attribution is preserved.",
        "",
        "## Skill metadata attributions",
        "",
        "The following entries are reproduced from DSH skill `metadata` fields.",
        "A skill may have more provenance detail in its own `SKILL.md` or references.",
        "",
    ]
    if entries:
        for name, lic_text, prov in entries:
            lines.append(f"- **`{name}`** — {lic_text}")
            if prov:
                lines.append(f"  - provenance: {prov}")
    else:
        lines.append("- No skill metadata records an upstream license.")
    lines += [
        "",
        "## Unreal MCP extension sources",
        "",
        "These tracked source trees remain Unreal Editor plugins/research tooling;",
        "they are not DSH runtime plugins:",
        "",
        "- `studio/tools/unreal-plugins/VibeUE/` — VibeUE (MIT; its LICENSE is below).",
        "- `studio/tools/unreal-plugins/BlueprintDumpTool/` — BlueprintDumpTool (MIT; LICENSE below).",
        "- `studio/tools/unreal-plugins/AnimLoco/` — AnimLoco source from the upstream studio (no separate LICENSE file upstream).",
        "- `studio/tools/anim-dump/` — chongdashu/unreal-mcp extension sources and installer.",
        "",
        "## Bundled tool and plugin license files",
        "",
        "These files are copied with the source tools and remain authoritative:",
        "",
    ]
    if license_files:
        lines.extend(f"- `{p}`" for p in license_files)
    else:
        lines.append("- None found under `studio/tools/`.")
    lines += [
        "",
        "The upstream studio's full license and changes are also bundled at",
        "`studio/upstream-docs/`.",
        "",
    ]
    (RELEASE_ROOT / "THIRD_PARTY_NOTICES.md").write_text("\n".join(lines), encoding="utf-8", newline="\n")


def package_skill_path_expr() -> Js:
    # Resolve this package's own studio/skills directory. Self-reference works
    # because the manifest exports ./package.json; it also works for a linked
    # local install. Equivalent to the standard preset's own-package lookup.
    return Js(
        "process.getBuiltinModule('node:path').join("
        "process.getBuiltinModule('node:path').dirname("
        "process.getBuiltinModule('node:module').createRequire(baseUrl)"
        f".resolve('{PKG_NAME}/package.json')), 'studio', 'skills')"
    )


def preset_skill_filesystem(skill_dirs: list, watch: bool = True) -> dict:
    return {
        "id": "skill-filesystem",
        "name": "@deepseek-ai/dsh-skill-filesystem",
        "config": {
            "customSkillDirs": skill_dirs,
            "watch": watch,
        },
    }


def root_preset(agents: dict[str, dict], skill_names: list[str]) -> dict:
    role_ids = [f"ue-studio-{name}" for name in sorted(agents)]
    studio_dir = package_skill_path_expr()

    persona = sanitize_prompt((STUDIO / "STUDIO.md").read_text(encoding="utf-8"))

    plugins = [
        {
            "id": "persona",
            "name": "@deepseek-ai/dsh-persona",
            "config": {"prefix": persona},
        },
        {"id": "studio-context", "name": f"{PKG_NAME}/context"},
        {
            "id": "agent-instructions",
            "name": "@deepseek-ai/dsh-agent-instructions",
            "config": {
                "maxBytes": 65536,
                "instructionFileCandidates": ["AGENTS.md"],
                "localInstructionFileCandidates": ["AGENTS.local.md"],
            },
        },
        {"id": "time-context", "name": "@deepseek-ai/dsh-time-context"},
        {
            "id": "tool-bash", "name": "@deepseek-ai/dsh-tool-bash",
            "disabled": Js("process.platform === 'win32'"),
        },
        {
            "id": "tool-pwsh", "name": "@deepseek-ai/dsh-tool-pwsh",
            "disabled": Js("process.platform !== 'win32'"),
        },
        {"id": "tool-fs", "name": "@deepseek-ai/dsh-tool-fs"},
        {
            "id": "tool-fs-search", "name": "@deepseek-ai/dsh-tool-fs-search",
            "config": {"sampleOverCapGlobResults": False},
        },
        {"id": "tool-jobs", "name": "@deepseek-ai/dsh-tool-jobs"},
        {"id": "tool-schedule", "name": "@deepseek-ai/dsh-tool-schedule"},
        {
            "id": "skill-filesystem", "name": "@deepseek-ai/dsh-skill-filesystem",
            "config": {"customSkillDirs": [studio_dir]},
        },
        {"id": "tool-skill", "name": "@deepseek-ai/dsh-tool-skill"},
        {"id": "command-goal", "name": "@deepseek-ai/dsh-command-goal"},
        {"id": "tool-goal", "name": "@deepseek-ai/dsh-tool-goal"},
        {
            "id": "planning", "name": "cordis:group", "group": True,
            "isolate": {"planMode": True},
            "config": [
                {
                    "id": "plan-mode", "name": "@deepseek-ai/dsh-plan-mode",
                    "config": {
                        "section": (
                            "You are in plan mode. Stay in plan mode until the user "
                            "approves your plan through exit_plan_mode or switches the "
                            "session mode. Imperative language to implement changes "
                            "means plan the implementation, not execute it. Explore "
                            "first with read-only work; do not edit files or change "
                            "configuration. Present the complete plan with "
                            "exit_plan_mode and make it the last tool call of that "
                            "response. A conversational agreement approves nothing."
                        ),
                    },
                },
            ],
        },
        {
            "id": "compaction", "name": "cordis:group", "group": True,
            "isolate": {"compaction": True, "toolResultPruner": True},
            "config": [
                {"id": "compaction-basic", "name": "@deepseek-ai/dsh-compaction-basic"},
                {"id": "command-compact", "name": "@deepseek-ai/dsh-command-compact"},
                {
                    "id": "tool-result-pruner",
                    "name": "@deepseek-ai/dsh-compaction-tool-result-pruner",
                    "config": {"thresholdChars": 8192, "headChars": 4096, "tailChars": 1024},
                },
            ],
        },
        {
            "id": "delegation", "name": "cordis:group", "group": True,
            "isolate": {"workflowEngine": True},
            "config": [
                {
                    "id": "tool-subagent-control",
                    "name": "@deepseek-ai/dsh-tool-subagent-control",
                    "config": {"interrupt": False},
                },
                {
                    "id": "tool-subagent",
                    "name": "@deepseek-ai/dsh-tool-subagent",
                    "config": {
                        "provider": "spawn",
                        "toolName": "subagent",
                        "modelSelection": True,
                        "modelDiscovery": True,
                        "allowedAgentPresets": role_ids,
                        "maxDepth": 3,
                    },
                },
                {
                    "id": "tool-subagent-fork",
                    "name": "@deepseek-ai/dsh-tool-subagent",
                    "config": {"provider": "fork", "toolName": "subagent_fork"},
                },
                {
                    "id": "workflow-ptc", "name": "@deepseek-ai/dsh-workflow-ptc",
                    "config": {"provider": "spawn"},
                },
                {"id": "tool-workflow", "name": "@deepseek-ai/dsh-tool-workflow"},
            ],
        },
        {"id": "tool-ask-user", "name": "@deepseek-ai/dsh-tool-ask-user"},
        {
            "id": "tool-todo", "name": "@deepseek-ai/dsh-tool-todo",
            "config": {"allowParallelInProgress": True},
        },
        {
            "id": "tool-web", "name": "@deepseek-ai/dsh-tool-web",
            "config": {"fetch": True, "searchTimeoutMs": 60000},
        },
        {"id": "tool-cordis", "name": "@deepseek-ai/dsh-tool-cordis"},
        {"id": "present", "name": "@deepseek-ai/dsh-tool-present"},
        {"id": "tool-document", "name": "@deepseek-ai/dsh-tool-document"},
        {
            "id": "tool-plugin-manager",
            "name": "@deepseek-ai/dsh-plugin-manager/tools",
            "disabled": Js("!ctx.get('profileContext')"),
        },
        {
            "id": "tool-plugin-market",
            "name": "@deepseek-ai/dsh-plugin-market/tools",
            "disabled": True,
        },
    ]
    return {
        "id": "preset-ue-studio",
        "name": "@deepseek-ai/dsh-agent-preset",
        "config": {
            "id": "ue-studio",
            "name": "UE Studio",
            "description": (
                f"Unreal Engine 5 game-studio workflow: {len(skill_names)} studio skills and "
                f"{len(agents)} role agents that can be delegated by name."
            ),
            "order": 20,
            "plugins": plugins,
        },
    }


def role_tools(agent: dict) -> tuple[list[str], bool, bool, bool]:
    tools = set(agent["tools"])
    for t in agent["disallowed"]:
        tools.discard(t)
    wants_agent = "Agent" in tools
    wants_web_search = "WebSearch" in tools
    wants_web_fetch = "WebFetch" in tools
    return list(tools), wants_agent, wants_web_search, wants_web_fetch


def _format_role_display(name: str) -> str:
    display = name.replace("-", " ").title()
    for word, fixed in (("Ue", "UE"), ("Ai", "AI"), ("Ui", "UI"), ("Qa", "QA"), ("Als", "ALS"), ("Gasp", "GASP")):
        display = re.sub(rf"\b{word}\b", fixed, display)
    return display


def _dsh_runtime_constraints(agent: dict) -> str:
    lines = ["", "", "## DSH Runtime Constraints"]
    model = agent.get("model")
    if model:
        lines.append(
            f"- **Recommended model tier (upstream `model`):** `{model}` "
            "*(DSH `PresetDefinition` uses the caller/session model unless routed manually.)*"
        )
    max_turns = agent.get("maxTurns")
    if max_turns is not None:
        lines.append(
            f"- **Turn budget (upstream `maxTurns`):** `{max_turns}` "
            "*(soft guideline; not natively enforced by DSH `PresetDefinition`.)*"
        )
    memory = agent.get("memory")
    if memory:
        lines.append(
            f"- **Persistent notes (upstream `memory: {memory}`):** DSH has no built-in per-agent "
            "memory directory; record durable project notes in workspace `production/` or "
            "`AGENTS.local.md`, and disclose each write."
        )
    isolation = agent.get("isolation")
    if isolation:
        lines.append(
            f"- **Isolation reminder (upstream `isolation: {isolation}`):** Run exploratory edits "
            "in an isolated git worktree before modifying the main branch."
        )
    if "Bash" in (agent.get("disallowed") or []):
        lines.append(
            "- **Shell access (`disallowedTools: Bash`):** Enforced by omitting "
            "`tool-bash` / `tool-pwsh` from this preset."
        )
    lines.append(
        "- **Per-skill `Bash(...)` allowlists:** Not natively enforced by DSH `PresetDefinition`; "
        "rely on DSH permission settings and standalone CLI checks under `\"$DSH_UE_STUDIO_ROOT/hooks/\"`."
    )
    return "\n".join(lines)


def role_preset(name: str, agent: dict, all_role_ids: list[str], order: int) -> dict:
    tools, wants_agent, wants_web_search, wants_web_fetch = role_tools(agent)
    tools = set(tools)
    body = sanitize_prompt(agent["body"])
    focus = agent.get("skills") or []
    if isinstance(focus, str):
        focus = [focus]
    focus_line = ""
    if focus:
        focus_line = (
            "\n\n**Studio skills to consult for this role:** "
            + ", ".join(f"`{s}`" for s in focus)
        )
    related_agents = agent.get("related_agents") or []
    if related_agents:
        focus_line += (
            "\n\n**Related role agent(s) to delegate to:** "
            + ", ".join(f"`{a}`" for a in related_agents)
        )
    persona = body.rstrip() + focus_line + _dsh_runtime_constraints(agent)

    plugins: list[dict] = [
        {"id": "persona", "name": "@deepseek-ai/dsh-persona", "config": {"prefix": persona}},
        {"id": "studio-context", "name": f"{PKG_NAME}/context"},
        {
            "id": "agent-instructions",
            "name": "@deepseek-ai/dsh-agent-instructions",
            "config": {
                "maxBytes": 65536,
                "instructionFileCandidates": ["AGENTS.md"],
                "localInstructionFileCandidates": ["AGENTS.local.md"],
            },
        },
    ]
    # File access: every source agent has Read/Glob/Grep/Write/Edit.
    if tools & {"Read", "Glob", "Grep", "Write", "Edit"}:
        plugins.append({"id": "tool-fs", "name": "@deepseek-ai/dsh-tool-fs"})
        plugins.append({
            "id": "tool-fs-search",
            "name": "@deepseek-ai/dsh-tool-fs-search",
            "config": {"sampleOverCapGlobResults": False},
        })
    if "Bash" in tools:
        plugins.extend([
            {
                "id": "tool-bash", "name": "@deepseek-ai/dsh-tool-bash",
                "disabled": Js("process.platform === 'win32'"),
                "config": {"enableRunInBackground": False},
            },
            {
                "id": "tool-pwsh", "name": "@deepseek-ai/dsh-tool-pwsh",
                "disabled": Js("process.platform !== 'win32'"),
                "config": {"enableRunInBackground": False},
            },
        ])
    if wants_web_search or wants_web_fetch:
        plugins.append({
            "id": "tool-web", "name": "@deepseek-ai/dsh-tool-web",
            "config": {"fetch": bool(wants_web_fetch), "searchTimeoutMs": 60000},
        })
    plugins.extend([
        {
            "id": "skill-filesystem",
            "name": "@deepseek-ai/dsh-skill-filesystem",
            "config": {
                "customSkillDirs": [package_skill_path_expr()],
                "watch": False,
            },
        },
        {"id": "tool-skill", "name": "@deepseek-ai/dsh-tool-skill"},
    ])
    if wants_agent:
        plugins.extend([
            {
                "id": "tool-subagent-control",
                "name": "@deepseek-ai/dsh-tool-subagent-control",
                "config": {"interrupt": False},
            },
            {
                "id": "tool-subagent",
                "name": "@deepseek-ai/dsh-tool-subagent",
                "config": {
                    "provider": "spawn",
                    "toolName": "subagent",
                    "allowedAgentPresets": all_role_ids,
                    "maxDepth": 3,
                },
            },
        ])
    display = _format_role_display(name)
    return {
        "id": f"preset-ue-studio-{name}",
        "name": "@deepseek-ai/dsh-agent-preset",
        "config": {
            "id": f"ue-studio-{name}",
            "name": f"UE Studio · {display}",
            "description": agent["description"],
            "order": order,
            "plugins": plugins,
        },
    }


def build_presets(agents: dict[str, dict], skill_names: list[str]) -> None:
    PRESETS.mkdir(parents=True, exist_ok=True)
    for old in PRESETS.glob("*.patch.yml"):
        old.unlink()
    all_ids = [f"ue-studio-{n}" for n in sorted(agents)]
    root = root_preset(agents, skill_names)
    (PRESETS / "ue-studio.patch.yml").write_text(
        "# Generated by scripts/build.py. Root " + PKG_NAME + " preset.\n"
        + yaml_dump([{"insert": [root]}]) + "\n",
        encoding="utf-8", newline="\n",
    )
    # Tier-first ordering, then alphabetical.
    tier = {
        "creative-director": 100, "technical-director": 101, "producer": 102,
        "game-designer": 200, "lead-programmer": 201, "art-director": 202,
        "audio-director": 203, "narrative-director": 204, "qa-lead": 205,
        "release-manager": 206, "localization-lead": 207,
    }
    names = sorted(agents, key=lambda n: (tier.get(n, 300), n))
    rows = []
    for i, name in enumerate(names):
        rows.append(role_preset(name, agents[name], all_ids, 1000 + i))
    (PRESETS / "agents.patch.yml").write_text(
        f"# Generated by scripts/build.py. {len(all_ids)} role presets for UE Studio.\n"
        + yaml_dump([{"insert": rows}]) + "\n",
        encoding="utf-8", newline="\n",
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--source", type=Path, default=DEFAULT_SOURCE,
        help="Path to Claude-Code-Game-Studios git checkout (or set CCGS_SOURCE).",
    )
    ap.add_argument(
        "--commit", default=None,
        help=f"Optional upstream git commit SHA (defaults to pinned {UPSTREAM_COMMIT[:12]}).",
    )
    ap.add_argument("--force-snapshot", action="store_true")
    ap.add_argument("--keep-snapshot", action="store_true")
    ap.add_argument(
        "--presets-only", action="store_true",
        help="Keep the existing studio tree and regenerate only the agent presets.",
    )
    args = ap.parse_args()

    if args.presets_only:
        skill_names = sorted(
            p.name for p in (STUDIO / "skills").iterdir()
            if p.is_dir() and (p / "SKILL.md").is_file()
        )
        agents = build_agents(set(skill_names), source_root=STUDIO / "agents", write_cards=False, convert_body=False)
        build_presets(agents, skill_names)
        print("presets-only: agents", len(agents), flush=True)
        return

    if args.source is None:
        raise SystemExit("pass --source <path to Claude-Code-Game-Studios checkout> or set CCGS_SOURCE")
    if not args.source.exists():
        raise SystemExit(f"source not found: {args.source}")

    created_snapshot = False
    try:
        commit = prepare_snapshot(args.source, args.force_snapshot, args.commit)
        created_snapshot = True

        if STUDIO.exists():
            shutil.rmtree(STUDIO)
        STUDIO.mkdir(parents=True)

        skill_names, skill_stats = build_skills()
        print("built skills", dict(skill_stats), flush=True)
        agents = build_agents(set(skill_names))
        print("built agents", len(agents), flush=True)
        support_stats = build_support_trees()
        print("built support", dict(support_stats), flush=True)

        # Required M2/M3 converter modules run after core trees and before overrides.
        run_required_converter(
            "convert_hooks_and_scripts",
            [("convert_hooks", (STUDIO, SNAPSHOT)), ("convert_scripts", (STUDIO, SNAPSHOT))],
        )
        run_required_converter(
            "convert_studio_tests",
            [("convert_studio_tests", (STUDIO, SNAPSHOT, skill_names, sorted(agents)))],
        )
        run_required_converter(
            "convert_tools_and_mcp",
            [("convert_tools", (STUDIO, SNAPSHOT))],
        )

        apply_overrides(RELEASE_ROOT / "scripts" / "overrides", STUDIO)
        # sanitize_published_notes() must run after apply_overrides() because it
        # refreshes docs/skills-index.json via the overridden gen-index.sh and
        # polishes docs/STUDIO.md counts before _sync_agent_wiring() and build_presets().
        sanitize_published_notes(skill_names, len(agents))
        _sync_agent_wiring()
        # Refresh only synced body text (after gen-wiring.sh) while preserving parsed metadata and related_agents.
        for name in sorted(agents):
            _, synced_body = split_frontmatter(
                (STUDIO / "agents" / f"{name}.md").read_text(encoding="utf-8"),
                str(STUDIO / "agents" / f"{name}.md"),
            )
            synced_body = re.sub(
                r"\n*\*\*Related role agent\(s\) to delegate to:\*\*[^\n]*",
                "",
                synced_body,
            ).rstrip()
            agents[name]["body"] = synced_body
        build_presets(agents, skill_names)
        write_manifest(agents, skill_names)
        write_notices()

        print("commit:", commit)
        print("skills:", dict(skill_stats))
        print("agents:", len(agents))
        print("support:", dict(support_stats))
        print("studio files:", sum(1 for p in STUDIO.rglob("*") if p.is_file()))
        print("frontmatter repaired:", len(FRONTMATTER_REPAIRS))
        for repaired in FRONTMATTER_REPAIRS:
            rp = Path(repaired)
            try:
                disp = rp.relative_to(SNAPSHOT).as_posix()
            except ValueError:
                disp = rp.name
            print("  repaired:", disp)
        print("agent frontmatter repaired:", len(AGENT_FRONTMATTER_REPAIRS))
        for repaired in AGENT_FRONTMATTER_REPAIRS:
            print("  repaired:", repaired)
    finally:
        if created_snapshot and not args.keep_snapshot:
            shutil.rmtree(SNAPSHOT, ignore_errors=True)


if __name__ == "__main__":
    main()
