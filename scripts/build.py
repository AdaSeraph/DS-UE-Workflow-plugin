#!/usr/bin/env python3
"""Build the DSH bundle from a pinned snapshot of Claude-Code-Game-Studios.

The source is read with `git archive HEAD`, never from the working tree, so
uncommitted work is excluded. The snapshot is not part of the published package;
it only feeds generation of the committed `studio/` tree and the presets.

Usage:
    python scripts/build.py --source D:/AnmationBP/Claude-Code-Game-Studios
"""

from __future__ import annotations

import argparse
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
UPSTREAM_COMMIT = "39466ca5d3767b3a203c83dede276c8933919db4"
STUDIO = RELEASE_ROOT / "studio"
PRESETS = RELEASE_ROOT / "presets"
SNAPSHOT = RELEASE_ROOT / ".upstream-snapshot"
DEFAULT_SOURCE = Path(r"D:\AnmationBP\Claude-Code-Game-Studios")
PKG_NAME = "@adaseraph/dsh-ue-studio"

# Root-level docs that are framework documentation (not project outputs).
ROOT_DOC_MAP = {
    "docs/CLAUDE.md": "workflow-docs/CLAUDE.md",
    "docs/COLLABORATIVE-DESIGN-PRINCIPLE.md": "workflow-docs/COLLABORATIVE-DESIGN-PRINCIPLE.md",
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


def prepare_snapshot(source: Path, force: bool) -> None:
    head = run_git(source, "rev-parse", "HEAD").decode().strip()
    if head != UPSTREAM_COMMIT:
        raise SystemExit(
            f"source HEAD is {head}; this build pins {UPSTREAM_COMMIT}. "
            "Check out the pinned commit or update UPSTREAM_COMMIT deliberately."
        )
    if SNAPSHOT.exists() and not force:
        return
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
                ["git", "-C", str(source), "archive", "--format=tar", UPSTREAM_COMMIT, *paths],
                stdout=fh,
            )
            if p.returncode != 0:
                raise SystemExit("git archive failed")
        with tarfile.open(tar_path) as tf:
            tf.extractall(path=str(SNAPSHOT))
    print(f"snapshot {len(list(SNAPSHOT.rglob('*')))} entries at {UPSTREAM_COMMIT[:12]}")


def prefix_for(style: str) -> str:
    return "$DSH_UE_STUDIO_ROOT" if style == "shell" else "<STUDIO>"


def replace_rel(text: str, rel: str, replacement: str) -> str:
    """Replace a framework-relative path, optionally preceded by $VAR/."""
    pattern = re.compile(
        r"(?<![A-Za-z0-9_./-])(?:(?:\$\{?[A-Za-z_][A-Za-z0-9_]*\}?)/)?"
        + re.escape(rel)
    )
    return pattern.sub(lambda _m: replacement, text)


def convert_paths(text: str, style: str, skill: str | None = None) -> str:
    p = prefix_for(style)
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
    for td in TOOL_DIRS:
        text = replace_rel(text, f"tools/{td}/", p + f"/tools/{td}/")
        text = replace_rel(text, f"tools/{td}", p + f"/tools/{td}")
    text = replace_rel(text, "studio-tests/", p + "/studio-tests/")
    text = replace_rel(text, "studio-tests", p + "/studio-tests")
    # Root CLAUDE.md (the project's instruction file) becomes the studio charter.
    text = replace_rel(text, "CLAUDE.md", p + "/STUDIO.md")
    # The old .claude runtime, including any $ROOT or $HERE prefix.
    text = replace_rel(text, ".claude/", p + "/")
    text = replace_rel(text, ".claude", p)
    text = text.replace("Claude Code", "DeepSeek Harness")
    # The owner confirmed rights to the sections previously marked private.
    text = text.replace(
        "Keep the host repository private",
        "published under MIT with this DSH plugin (author-confirmed)",
    )
    return text


def convert_shell_file(text: str, skill: str | None = None) -> str:
    text = convert_paths(text, "shell", skill)
    # Universal shell references are not converted by Markdown-aware code.
    return text


def convert_generic_text(text: str) -> str:
    return convert_paths(text, "prose")


def convert_markdown(text: str, skill: str | None = None, *, preludes: bool = False) -> str:
    lines = text.splitlines(keepends=True)
    out: list[str] = []
    fence: str | None = None
    fence_re = re.compile(r"^\s*(`{3,}|~{3,})")
    prelude_re = re.compile(r"^!\s*`(.+)`\s*$")

    for line in lines:
        fm = fence_re.match(line)
        if fm:
            marker_char = fm.group(1)[0]
            if fence is None:
                fence = marker_char
            elif fence == marker_char:
                fence = None
            out.append(convert_paths(line, "prose"))
            continue

        if fence is None and preludes:
            pm = prelude_re.match(line.rstrip("\r\n"))
            if pm:
                command = convert_paths(pm.group(1), "shell", skill)
                out.append(
                    "> **DSH preflight — run this before continuing.** DSH does not "
                    "execute Claude Code's shell preludes when a skill loads. Run the "
                    "command below with the shell tool and use its output wherever this "
                    "skill refers to resolved values.\n>\n> ```bash\n> "
                    + command.replace("\n", "\n> ")
                    + "\n> ```\n"
                )
                continue

        style = "shell" if fence is not None else "prose"
        out.append(convert_paths(line, style, skill))

    result = "".join(out)
    if preludes:
        # These phrases described Claude Code's checked-in pre-rendered values.
        replacements = {
            "These are resolved before this skill runs. Use them as-is:":
                "Run the DSH preflight above now and use its output as-is:",
            "These are resolved before this skill runs.":
                "Run the DSH preflight above now.",
            "The config block above is authoritative":
                "The preflight output above is authoritative",
            "the config block above": "the preflight output above",
            "If the config block is absent": "If the preflight produced no output",
            "If no config block rendered": "If the preflight produced no output",
            "If the block did not render": "If the preflight command produced no output",
            "If the block above did not render": "If the preflight command produced no output",
            "the block above": "the preflight output above",
        }
        for old, new in replacements.items():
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


def copy_tree(src: Path, dst: Path, *, markdown: bool = True, shell: bool = True,
              generic: bool = False) -> Counter:
    stats = Counter()
    for path in sorted(p for p in src.rglob("*") if p.is_file()):
        rel = path.relative_to(src)
        out = dst / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        suffix = path.suffix.lower()
        if suffix == ".md" and markdown:
            text = path.read_text(encoding="utf-8", errors="replace")
            out.write_text(convert_markdown(text), encoding="utf-8", newline="\n")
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


def build_skills() -> Counter:
    stats = Counter()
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

        md = {}
        if isinstance(meta.get("metadata"), dict):
            md.update(meta["metadata"])
        for key in ("argument-hint", "allowed-tools", "model", "portability",
                    "version", "date", "license"):
            if key in meta and key not in md:
                md[key] = meta[key]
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

        converted = convert_markdown(body, name, preludes=True)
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
                txt = convert_markdown(txt)
                txt = re.sub(r"\$\{?ARGUMENTS\}?", "the invocation arguments", txt)
                out.write_text(txt, encoding="utf-8", newline="\n")
                stats["skill_md"] += 1
            elif suffix in {".sh", ".bash"}:
                txt = path.read_text(encoding="utf-8", errors="replace")
                out.write_text(convert_shell_file(txt, name), encoding="utf-8", newline="\n")
                stats["skill_sh"] += 1
            else:
                shutil.copy2(path, out)
                stats["skill_other"] += 1
    return stats


def build_agents() -> dict[str, dict]:
    data: dict[str, dict] = {}
    src_root = SNAPSHOT / ".claude" / "agents"
    for path in sorted(src_root.glob("*.md")):
        meta, body = split_frontmatter(path.read_text(encoding="utf-8"), str(path))
        name = meta.get("name") or path.stem
        if name != path.stem:
            raise SystemExit(f"agent name mismatch: {path.name} vs {name}")
        tools = [t.strip() for t in str(meta.get("tools", "")).split(",") if t.strip()]
        disallowed = [t.strip() for t in str(meta.get("disallowedTools", "")).split(",") if t.strip()]
        data[name] = {
            "description": meta.get("description", ""),
            "tools": tools,
            "disallowed": disallowed,
            "skills": meta.get("skills") or [],
            "body": convert_markdown(body, preludes=False),
            "meta": meta,
            "path": path,
        }
        # Role card for reference and cross-skill links.
        target = STUDIO / "agents" / path.name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(convert_markdown(path.read_text(encoding="utf-8")), encoding="utf-8", newline="\n")
    return data


def build_support_trees() -> Counter:
    stats = Counter()
    # .claude support trees, except skills and agents which have special builders.
    for src_rel, dst_rel in [
        (".claude/docs", "docs"),
        (".claude/hooks", "hooks"),
        (".claude/scripts", "scripts"),
        (".claude/rules", "rules"),
    ]:
        stats.update(copy_tree(SNAPSHOT / src_rel, STUDIO / dst_rel))
    # Loose .claude files (settings, statusline, etc.).
    for path in sorted(p for p in (SNAPSHOT / ".claude").glob("*") if p.is_file()):
        out = STUDIO / path.name
        out.parent.mkdir(parents=True, exist_ok=True)
        suffix = path.suffix.lower()
        if suffix == ".md":
            out.write_text(convert_markdown(path.read_text(encoding="utf-8", errors="replace")),
                           encoding="utf-8", newline="\n")
        elif suffix in {".sh", ".bash"}:
            out.write_text(convert_shell_file(path.read_text(encoding="utf-8", errors="replace")),
                           encoding="utf-8", newline="\n")
        else:
            shutil.copy2(path, out)
    # Root docs and tools are framework support, except tools code which is copied
    # as-is (executable scripts are adapted separately below).
    stats.update(copy_tree(SNAPSHOT / "docs" / "engine-reference", STUDIO / "engine-reference"))
    for path in sorted(p for p in (SNAPSHOT / "docs").rglob("*") if p.is_file()):
        rel = path.relative_to(SNAPSHOT / "docs")
        if rel.parts and rel.parts[0] == "engine-reference":
            continue
        out = STUDIO / "workflow-docs" / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        if path.suffix.lower() == ".md":
            out.write_text(convert_markdown(path.read_text(encoding="utf-8", errors="replace")),
                           encoding="utf-8", newline="\n")
        elif path.suffix.lower() in {".yaml", ".yml", ".json", ".txt"}:
            out.write_text(convert_generic_text(path.read_text(encoding="utf-8", errors="replace")),
                           encoding="utf-8", newline="\n")
        else:
            shutil.copy2(path, out)

    # Tools: bulk-copy the tree, then convert only its Markdown. Tool code and
    # data are executable inputs and are not path-rewritten wholesale; the MCP
    # installer is adapted explicitly below.
    shutil.copytree(
        SNAPSHOT / "tools", STUDIO / "tools", dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("node_modules"),
    )
    for path in sorted((STUDIO / "tools").rglob("*.md")):
        path.write_text(convert_markdown(path.read_text(encoding="utf-8", errors="replace")),
                        encoding="utf-8", newline="\n")
        stats["tools_md"] += 1

    # Upstream studio tests are retained for provenance and maintenance; their
    # Markdown is path-converted, executable test files are copied.
    shutil.copytree(
        SNAPSHOT / "studio-tests", STUDIO / "studio-tests", dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("node_modules"),
    )
    for path in sorted((STUDIO / "studio-tests").rglob("*.md")):
        path.write_text(convert_markdown(path.read_text(encoding="utf-8", errors="replace")),
                        encoding="utf-8", newline="\n")
        stats["test_md"] += 1

    # Starter project config and the root instruction file as the DSH charter.
    (STUDIO / "templates").mkdir(parents=True, exist_ok=True)
    starter = (SNAPSHOT / "project.yaml").read_text(encoding="utf-8")
    (STUDIO / "templates" / "project.yaml").write_text(
        convert_generic_text(starter), encoding="utf-8", newline="\n")
    charter = convert_markdown((SNAPSHOT / "CLAUDE.md").read_text(encoding="utf-8"))
    charter = sanitize_prompt(charter)
    (STUDIO / "STUDIO.md").write_text(charter, encoding="utf-8", newline="\n")
    # Keep source provenance at the runtime root.
    for name in ("LICENSE", "CHANGELOG.md", "UPGRADING.md", "CONTRIBUTING.md", "SECURITY.md"):
        if (SNAPSHOT / name).is_file():
            target = STUDIO / "upstream-docs" / name
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.suffix == ".md":
                target.write_text(convert_markdown((SNAPSHOT / name).read_text(encoding="utf-8")),
                                  encoding="utf-8", newline="\n")
            else:
                shutil.copy2(SNAPSHOT / name, target)
    return stats


def apply_skill_overrides() -> None:
    """Replace skills whose DSH behaviour is deliberately different."""
    overrides = RELEASE_ROOT / "scripts" / "overrides" / "skills"
    if not overrides.exists():
        return
    for path in sorted(overrides.rglob("SKILL.md")):
        rel = path.relative_to(overrides)
        out = STUDIO / "skills" / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, out)


def sanitize_published_notes() -> None:
    """Resolve the source's now-outdated private-repository license note."""
    p = STUDIO / "docs" / "ue-skill-map.md"
    if not p.is_file():
        return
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
    charter = STUDIO / "STUDIO.md"
    if charter.is_file():
        c = charter.read_text(encoding="utf-8")
        c = c.replace("managed through 48 coordinated", "managed through 49 coordinated")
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
            "- Started outside this file's folder? Warn first: hooks, deny rules and the\n"
            "  ask-first mode load only when DeepSeek Harness starts here",
            "- DSH permissions and approvals govern tool use. Claude Code hooks and deny\n"
            "  rules are not active in this port; use DSH's permission settings when you\n"
            "  need enforcement.",
        )
        charter.write_text(c, encoding="utf-8", newline="\n")


def write_manifest(agents: dict[str, dict]) -> None:
    skills_dir = STUDIO / "skills"
    skill_names = sorted(p.name for p in skills_dir.iterdir() if p.is_dir() and (p / "SKILL.md").is_file())
    preflights = [
        n for n in skill_names
        if "DSH preflight" in (skills_dir / n / "SKILL.md").read_text(encoding="utf-8")
    ]
    manifest = {
        "schema": 1,
        "package": PKG_NAME,
        "sourceCommit": UPSTREAM_COMMIT,
        "dshRange": "^0.3.0-rc.2",
        "rootPreset": "ue-studio",
        "rolePresetPrefix": "ue-studio-",
        "counts": {
            "skills": len(skill_names),
            "skillsWithDSHPreflight": len(preflights),
            "agents": len(agents),
            "rolePresets": len(agents),
        },
        "skills": skill_names,
        "skillsWithDSHPreflight": preflights,
        "agents": [
            {
                "role": name,
                "preset": f"ue-studio-{name}",
                "sourcePath": f".claude/agents/{name}.md",
                "agentTool": "Agent" in agents[name]["tools"] and "Agent" not in agents[name]["disallowed"],
                "webSearch": "WebSearch" in agents[name]["tools"],
                "webFetch": "WebFetch" in agents[name]["tools"],
                "bash": "Bash" in agents[name]["tools"] and "Bash" not in agents[name]["disallowed"],
            }
            for name in sorted(agents)
        ],
        "mcpServers": ["unreal-mcp", "animloco"],
        "notes": {
            "uncommittedSourceChangeExcluded": True,
            "sourceCounts": "162 skills and 49 agent files; upstream prose still says 161/48.",
            "hooksMigrated": False,
            "perSkillToolAllowlistsEnforced": False,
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
        try:
            meta, _ = split_frontmatter(p.read_text(encoding="utf-8"))
        except SystemExit:
            continue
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
        "The source snapshot is commit `" + UPSTREAM_COMMIT + "`. Provenance and",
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


def adapt_core_scripts() -> None:
    """Fix literal project-relative .claude paths that cannot be inferred from layout."""
    if not STUDIO.exists():
        return
    # The converted core scripts use $DSH_UE_STUDIO_ROOT wherever a runtime asset
    # was referenced; remaining paths under $ROOT/ are project paths. These edits
    # cover the two Python snippets that address the studio tree.
    p = STUDIO / "scripts" / "agent-check.sh"
    if p.exists():
        t = p.read_text(encoding="utf-8")
        t = t.replace(
            'agent_dir = os.path.join(root, ".claude", "agents")',
            'agent_dir = os.path.join(os.environ.get("DSH_UE_STUDIO_ROOT", ""), "agents")',
        )
        t = t.replace(
            'skill_dir = os.path.join(root, ".claude", "skills")',
            'skill_dir = os.path.join(os.environ.get("DSH_UE_STUDIO_ROOT", ""), "skills")',
        )
        p.write_text(t, encoding="utf-8", newline="\n")
    p = STUDIO / "scripts" / "compat-inventory.sh"
    if p.exists():
        t = p.read_text(encoding="utf-8")
        t = t.replace('claude = os.path.join(root, ".claude")',
                      'claude = os.environ.get("DSH_UE_STUDIO_ROOT", "")')
        p.write_text(t, encoding="utf-8", newline="\n")


def adapt_setup_mcp() -> None:
    """Make the Unreal MCP installer operate from the DSH runtime.

    The installer keeps its tested Unreal-side operations, but DSH MCP server
    configuration lives in DSH, not in .mcp.json. A DSH-owned state file retains
    the installer's bookkeeping so status/remove and repeat runs remain coherent;
    the skill tells the user which DSH MCP row to enable.
    """
    p = STUDIO / "tools" / "mcp" / "setup-mcp.sh"
    if not p.exists():
        return
    t = p.read_text(encoding="utf-8")
    t = t.replace(
        'HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"\nROOT="$(cd "$HERE/../.." && pwd)"',
        'HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"\n'
        'ROOT="${DSH_UE_STUDIO_ROOT:-$(cd "$HERE/../.." && pwd)}"\n'
        'PROJECT_CWD="${PWD}"',
    )
    t = t.replace(
        'MCPJSON="$ROOT/.mcp.json"',
        'MCPJSON="${DSH_HOME:-$HOME/.dsh}/ue-studio-mcp-installer-state.json"',
    )
    t = t.replace(
        'UE_OVERRIDE="" CHANNELS="" WITH_ANIM=0 HOST_DIR="$ROOT/.studio-mcp/unreal-mcp"',
        'UE_OVERRIDE="" CHANNELS="" WITH_ANIM=0 HOST_DIR="$PROJECT_CWD/.studio-mcp/unreal-mcp"',
    )
    t = t.replace('ANIMLOCO_MODE="junction"', 'ANIMLOCO_MODE="copy"')
    t = t.replace('--junction) ANIMLOCO_MODE="copy" ;;', '--junction) ANIMLOCO_MODE="junction" ;;')
    t = t.replace(
        "--copy             animloco: copy the plugin into the host project instead of making a junction",
        "--copy             animloco: copy the plugin into the host project (default in this DSH port)",
    )
    t = t.replace(
        "--junction         animloco: make an NTFS junction to tools/unreal-plugins/AnimLoco (default)",
        "--junction         animloco: make an NTFS junction to the runtime copy of AnimLoco",
    )
    t = t.replace(
        "with --copy or an NTFS junction (default), then enable it in the .uproject",
        "with --copy (default) or an NTFS junction, then enable it in the .uproject",
    )
    t = t.replace(
        '    local n; n=$(ls "$ROOT"/*.uproject 2>/dev/null | grep -c .)\n'
        '    [ "$n" -eq 0 ] && return 1\n'
        '    [ "$n" -gt 1 ] && die "several .uproject files in $ROOT — pick one with --project" 2\n'
        '    UPROJECT=$(ls "$ROOT"/*.uproject)',
        '    local n; n=$(ls "$PROJECT_CWD"/*.uproject 2>/dev/null | grep -c .)\n'
        '    [ "$n" -eq 0 ] && return 1\n'
        '    [ "$n" -gt 1 ] && die "several .uproject files in $PROJECT_CWD — pick one with --project" 2\n'
        '    UPROJECT=$(ls "$PROJECT_CWD"/*.uproject)',
    )
    # Clean up the old usage language and help the model choose the DSH path.
    t = t.replace('bash tools/mcp/setup-mcp.sh', 'bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh"')
    t = t.replace('bash tools/mcp/install-studio-mcp.sh', 'bash "$DSH_UE_STUDIO_ROOT/tools/mcp/install-studio-mcp.sh"')
    t = t.replace('run /mcp', 'enable the matching Unreal MCP server row in DSH')
    t = t.replace('run /mcp and approve each server', 'enable the matching Unreal MCP server rows in DSH')
    p.write_text(t, encoding="utf-8", newline="\n")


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


def root_preset(agents: dict[str, dict]) -> dict:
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
                "Unreal Engine 5 game-studio workflow: 162 studio skills and "
                "49 role agents that can be delegated by name."
            ),
            "order": 20,
            "plugins": plugins,
        },
    }


def role_tools(agent: dict) -> tuple[list[str], bool, bool]:
    tools = set(agent["tools"])
    for t in agent["disallowed"]:
        tools.discard(t)
    wants_agent = "Agent" in tools
    wants_web_search = "WebSearch" in tools
    wants_web_fetch = "WebFetch" in tools
    return list(tools), wants_agent, wants_web_search, wants_web_fetch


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
    persona = body.rstrip() + focus_line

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
    display = name.replace("-", " ").title().replace("Ue ", "UE ").replace("Ai ", "AI ").replace("Ui ", "UI ").replace("Qa ", "QA ")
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


def build_presets(agents: dict[str, dict]) -> None:
    PRESETS.mkdir(parents=True, exist_ok=True)
    for old in PRESETS.glob("*.patch.yml"):
        old.unlink()
    all_ids = [f"ue-studio-{n}" for n in sorted(agents)]
    root = root_preset(agents)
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
        "# Generated by scripts/build.py. 49 role presets for UE Studio.\n"
        + yaml_dump([{"insert": rows}]) + "\n",
        encoding="utf-8", newline="\n",
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    ap.add_argument("--force-snapshot", action="store_true")
    ap.add_argument("--keep-snapshot", action="store_true")
    ap.add_argument(
        "--presets-only", action="store_true",
        help="Keep the existing studio tree and regenerate only the agent presets.",
    )
    args = ap.parse_args()

    if not args.source.exists() and not args.presets_only:
        raise SystemExit(f"source not found: {args.source}")

    if args.presets_only:
        if not SNAPSHOT.exists():
            prepare_snapshot(args.source, args.force_snapshot)
        agents = build_agents()
        apply_skill_overrides()
        build_presets(agents)
        write_manifest(agents)
        write_notices()
        sanitize_published_notes()
        print("presets-only: agents", len(agents), flush=True)
        return

    prepare_snapshot(args.source, args.force_snapshot)

    if STUDIO.exists():
        shutil.rmtree(STUDIO)
    STUDIO.mkdir(parents=True)

    skill_stats = build_skills()
    print("built skills", dict(skill_stats), flush=True)
    agents = build_agents()
    print("built agents", len(agents), flush=True)
    support_stats = build_support_trees()
    print("built support", dict(support_stats), flush=True)
    apply_skill_overrides()
    adapt_core_scripts()
    adapt_setup_mcp()
    build_presets(agents)
    write_manifest(agents)
    write_notices()
    sanitize_published_notes()

    print("skills:", dict(skill_stats))
    print("agents:", len(agents))
    print("support:", dict(support_stats))
    print("studio files:", sum(1 for p in STUDIO.rglob("*") if p.is_file()))
    print("frontmatter repaired:", len(FRONTMATTER_REPAIRS))
    for repaired in FRONTMATTER_REPAIRS:
        print("  repaired:", Path(repaired).name)
    if not args.keep_snapshot:
        shutil.rmtree(SNAPSHOT, ignore_errors=True)


if __name__ == "__main__":
    main()
