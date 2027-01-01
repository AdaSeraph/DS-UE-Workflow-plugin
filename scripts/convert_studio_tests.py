#!/usr/bin/env python3
"""Convert studio/studio-tests/ for the DeepSeek Harness (DSH) layout.

Public interface (invoked by scripts/build.py):
  convert_studio_tests(
      studio_root: Path,
      snapshot_root: Path,
      skill_names: list[str],
      agent_names: list[str],
  ) -> dict
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import yaml

# Known spec paths for skills/agents whose upstream catalog entry lacked a spec
# or that were added in Snapshot v4.
DEFAULT_SKILL_SPECS: dict[str, tuple[str, str, str]] = {
    "als-architect": ("studio-tests/skills/pipeline/als-architect.md", "pipeline", "high"),
    "als-gasp-architect": ("studio-tests/skills/pipeline/als-gasp-architect.md", "pipeline", "high"),
    "gasp-architect": ("studio-tests/skills/pipeline/gasp-architect.md", "pipeline", "high"),
    "als-reconstruct": ("studio-tests/skills/pipeline/als-reconstruct.md", "pipeline", "medium"),
    "ue-als-blueprint-architecture": ("studio-tests/skills/knowledge/ue-als-blueprint-architecture.md", "knowledge", "medium"),
    "ue-als-gasp-hybrid-architecture": ("studio-tests/skills/knowledge/ue-als-gasp-hybrid-architecture.md", "knowledge", "medium"),
    "ue-anim-capability-extension": ("studio-tests/skills/knowledge/ue-anim-capability-extension.md", "knowledge", "medium"),
    "ue-anim-morphology-generalization": ("studio-tests/skills/knowledge/ue-anim-morphology-generalization.md", "knowledge", "medium"),
}

DEFAULT_AGENT_SPECS: dict[str, tuple[str, str]] = {
    "als-blueprint-architect": ("studio-tests/agents/engine/unreal/als-blueprint-architect.md", "engine"),
    "als-gasp-blueprint-architect": ("studio-tests/agents/engine/unreal/als-gasp-blueprint-architect.md", "engine"),
    "gasp-blueprint-architect": ("studio-tests/agents/engine/unreal/gasp-blueprint-architect.md", "engine"),
    "als-reconstruction-engineer": ("studio-tests/agents/engine/unreal/als-reconstruction-engineer.md", "engine"),
}

# Preserve external upstream repo URLs while rewriting prose references.
_EXTERNAL_URLS = [
    "https://github.com/Donchitos/Claude-Code-Game-Studios.git",
    "https://github.com/Donchitos/Claude-Code-Game-Studios",
    "https://github.com/AdaSeraph/Claude-Code-Game-Studios",
    "https://github.com/EpicGames/unreal-engine-skills-for-claude-code-plugin",
]


def _protect_urls(text: str) -> tuple[str, dict[str, str]]:
    tokens: dict[str, str] = {}
    for idx, url in enumerate(_EXTERNAL_URLS):
        if url in text:
            tok = f"__DSH_EXT_URL_{idx}__"
            tokens[tok] = url
            text = text.replace(url, tok)
    return text, tokens


def _restore_urls(text: str, tokens: dict[str, str]) -> str:
    for tok, url in tokens.items():
        text = text.replace(tok, url)
    return text


def _adapt_spec_text(text: str, rel_posix: str) -> str:
    text, url_tokens = _protect_urls(text)

    # Cross-references to renamed studio-tests instructions file
    text = text.replace("studio-tests/CLAUDE.md", "studio-tests/AGENTS.md")
    text = text.replace("`CLAUDE.md`/`AGENTS.md`", "`AGENTS.md`")
    text = text.replace("CLAUDE.md/AGENTS.md", "AGENTS.md")
    text = text.replace(
        "(it writes into `CLAUDE.md`)",
        "(it writes a legacy Claude instruction file instead of `AGENTS.md`)",
    )
    text = text.replace("the project `CLAUDE.md`", "the project `AGENTS.md`")
    text = text.replace("CLAUDE.local.md", "AGENTS.local.md")
    text = text.replace("CLAUDE.md", "AGENTS.md")

    # DSH tool & config terminology
    text = text.replace("AskUserQuestion", "ask_user_question")
    text = text.replace("WebFetch", "web_fetch")
    text = re.sub(r"\bread_file\b", "read", text)
    text = text.replace("TodoWrite", "todo")
    text = text.replace("subagent_type", "role preset")
    text = re.sub(r"\bTask(?:Create|Get|List|Update)\b", "task tool", text)

    # Replace Claude config-block phrasing with DSH preflight / resolved project config
    text = re.sub(r"\bresolved config block\b", "resolved project config", text, flags=re.I)
    text = re.sub(r"\bconfig block\b", "resolved project config", text, flags=re.I)

    # Replace host/path/MCP phrasing
    text = text.replace("DeepSeek Harness Game Studios", "DSH UE Studio")
    text = text.replace("Claude Code Game Studios", "DSH UE Studio")
    text = text.replace("DSH in Claude Code", "DSH")
    text = text.replace("Claude Code", "DeepSeek Harness")
    text = text.replace("`.mcp.json`", "DSH MCP config / installer state")
    text = text.replace(".mcp.json", "DSH MCP config / installer state")
    text = re.sub(r"(?<![0-9A-Za-z_:/-])/mcp(?![A-Za-z0-9_/-])", "DSH MCP server config", text)
    text = text.replace(".claude/", "<STUDIO>/")
    text = re.sub(r"\bsettings\.local\.json\b", "DSH local settings", text)
    text = re.sub(r"(?<!\.)(?<!\.vscode/)\bsettings\.json\b", "DSH settings", text)
    text = text.replace("statusline.sh", "project status helper")
    text = text.replace("`<STUDIO>/agent-memory/`", "workspace `production/` notes")
    text = text.replace("`agent-memory/`", "workspace `production/` notes")
    text = text.replace("agent-memory", "workspace production notes")

    # File-specific polish
    if rel_posix == "skills/pipeline/anim-architect.md":
        text = text.replace(
            "No workflow writes DSH MCP config / installer state.",
            "No workflow writes a legacy MCP client config file (DSH uses `cordis.patch.yml` / installer state).",
        )
    elif rel_posix == "skills/utility/help.md":
        text = text.replace("Claude starts the skill itself", "the agent starts the skill itself")
    elif rel_posix == "skills/utility/skill-test.md":
        text = text.replace(
            "`catalog.yaml` has an `agents:` section with 49 entries, all with specs",
            "`catalog.yaml` has an `agents:` section matching `manifest.json`, all with specs",
        )
        text = text.replace(
            "`Skill coverage: 73/74 specs (99%)` and `Agent coverage: 49/49 specs (100%)`",
            "`Skill coverage: <S>/<S> specs (100%)` and `Agent coverage: <A>/<A> specs (100%)`",
        )
    elif rel_posix == "templates/skill-test-spec.md":
        text = text.replace(
            "Frontmatter has all required fields (`name`, `description`, `argument-hint`, `user-invocable`, `allowed-tools`)",
            "Frontmatter has all required DSH fields (`name`, `description`, `user-invocable`, `metadata.argument-hint`, `metadata.allowed-tools`)",
        )
        text = text.replace("If `allowed-tools` includes Write/Edit:", "If `metadata.allowed-tools` includes Write/Edit:")
    elif rel_posix == "templates/agent-test-spec.md":
        text = text.replace(
            "Model tier is `[opus | sonnet | haiku | inherit]` — frontmatter `model:` reads exactly that alias (tiers: `<STUDIO>/docs/model-tiers.md`)",
            "Model tier alias `[opus | sonnet | haiku | inherit]` is documented in frontmatter `model:` and surfaced under DSH Runtime Constraints in the generated role preset (tiers: `<STUDIO>/docs/model-tiers.md`)",
        )
    elif rel_posix == "quality-rubric.md":
        text = text.replace("`allowed-tools`", "`metadata.allowed-tools`")
        text = text.replace(
            "frontmatter `model:`",
            "frontmatter `model:` (surfaced as a DSH Runtime Constraints recommendation)",
        )

    # Clean standalone Claude references referring to the agent runtime
    text = text.replace("tells Claude how to use this framework", "tells the agent how to use this framework")
    text = re.sub(r"\bClaude\b", "the agent", text)
    # Restore legacy phrasing only inside external URLs
    text = _restore_urls(text, url_tokens)
    return text


def _adapt_readme(text: str, n_skills: int, n_agents: int, n_knowledge: int,
                  skills_with_specs: int, agents_with_specs: int) -> str:
    text = _adapt_spec_text(text, "README.md")
    text = text.replace(
        '├── "$DSH_UE_STUDIO_ROOT/STUDIO.md"              ← tells the agent how to use this framework',
        "├── AGENTS.md              ← tells the agent how to use this framework",
    )
    text = text.replace(
        '├── "$DSH_UE_STUDIO_ROOT/STUDIO.md"              ← tells Claude how to use this framework',
        "├── AGENTS.md              ← tells the agent how to use this framework",
    )
    text = re.sub(
        r"tracks all \d+ skills and \d+ agents",
        f"tracks all {n_skills} skills and {n_agents} agents",
        text,
    )
    text = re.sub(
        r"master registry: all \d+ skills \+ \d+ agents",
        f"master registry: all {n_skills} skills + {n_agents} agents",
        text,
    )
    text = re.sub(
        r"(├── skills/\s+← )behavioral spec files \([^)]+\)",
        rf"\1behavioral spec files ({skills_with_specs} of {n_skills} skills)",
        text,
    )
    text = re.sub(
        r"(├── agents/\s+← )behavioral spec files \([^)]+\)",
        rf"\1behavioral spec files ({agents_with_specs} of {n_agents} agents)",
        text,
    )
    text = re.sub(
        r"# Check all \d+ skills",
        f"# Check all {n_skills} skills",
        text,
    )
    text = re.sub(
        r"the \d+ `ue-\*` Unreal knowledge skills",
        f"the {n_knowledge} `ue-*` Unreal knowledge skills",
        text,
    )
    # Add Snapshot v4 skills/agents to README summary table note
    text = text.replace(
        "unreal-specialist and the six ue-* sub-specialists",
        "unreal-specialist, ue-* sub-specialists, als-blueprint-architect, als-gasp-blueprint-architect, gasp-blueprint-architect, and als-reconstruction-engineer",
    )
    text = text.replace(
        "unreal-specialist, ue-gas-specialist, ue-replication-specialist, ue-umg-specialist, ue-blueprint-specialist, ue-animation-specialist",
        "unreal-specialist, anim-blueprint-architect, als-blueprint-architect, als-gasp-blueprint-architect, gasp-blueprint-architect, als-reconstruction-engineer, ue-gas-specialist, ue-replication-specialist, ue-umg-specialist, ue-blueprint-specialist, ue-animation-specialist",
    )
    return text


def _adapt_agents_md(text: str, n_skills: int, n_agents: int, n_knowledge: int) -> str:
    text = text.replace("# Studio Tests — Claude Instructions", "# Studio Tests — Agent Instructions (DSH)")
    text = _adapt_spec_text(text, "AGENTS.md")
    text = re.sub(
        r"Master registry for all \d+ skills and \d+ agents",
        f"Master registry for all {n_skills} skills and {n_agents} agents",
        text,
    )
    text = re.sub(
        r"the \d+ ue-\* Unreal knowledge skills",
        f"the {n_knowledge} ue-* Unreal knowledge skills",
        text,
    )
    text = text.replace(
        'routing: "$DSH_UE_STUDIO_ROOT/docs/ue-skill-map.md"',
        'routing: "<STUDIO>/docs/ue-skill-map.md"',
    )
    return text


def _guess_skill_category(name: str) -> str:
    if name.startswith("ue"):
        return "knowledge"
    if name.startswith("team-"):
        return "team"
    if name.endswith("-architect") or name.startswith("als-"):
        return "pipeline"
    return "utility"


def _sync_catalog(st_dir: Path, skill_names: list[str], agent_names: list[str]) -> tuple[int, int, int, int]:
    cat_path = st_dir / "catalog.yaml"
    data = yaml.safe_load(cat_path.read_text(encoding="utf-8")) if cat_path.is_file() else {}
    if not isinstance(data, dict):
        data = {}

    existing_skills = {e["name"]: dict(e) for e in (data.get("skills") or []) if isinstance(e, dict) and e.get("name")}
    existing_agents = {e["name"]: dict(e) for e in (data.get("agents") or []) if isinstance(e, dict) and e.get("name")}

    new_skills: list[dict] = []
    seen_skills: set[str] = set()
    # Keep existing order for retained skills, then append new ones sorted.
    for e in data.get("skills") or []:
        if not isinstance(e, dict) or "name" not in e:
            continue
        name = e["name"]
        if skill_names and name not in skill_names:
            continue
        entry = dict(existing_skills[name])
        if not entry.get("spec") and name in DEFAULT_SKILL_SPECS:
            spec, cat, prio = DEFAULT_SKILL_SPECS[name]
            entry["spec"] = spec
            if not entry.get("category"):
                entry["category"] = cat
            if not entry.get("priority"):
                entry["priority"] = prio
        new_skills.append(entry)
        seen_skills.add(name)

    for name in sorted(skill_names):
        if name in seen_skills:
            continue
        if name in DEFAULT_SKILL_SPECS:
            spec, cat, prio = DEFAULT_SKILL_SPECS[name]
        else:
            cat = _guess_skill_category(name)
            prio = "medium"
            candidate = f"studio-tests/skills/{cat}/{name}.md"
            spec = candidate if (st_dir.parent / candidate).is_file() else ""
        new_skills.append({
            "name": name,
            "spec": spec,
            "last_static": "",
            "last_static_result": "",
            "last_spec": "",
            "last_spec_result": "",
            "last_category": "",
            "last_category_result": "",
            "priority": prio,
            "category": cat,
        })

    new_agents: list[dict] = []
    seen_agents: set[str] = set()
    for e in data.get("agents") or []:
        if not isinstance(e, dict) or "name" not in e:
            continue
        name = e["name"]
        if agent_names and name not in agent_names:
            continue
        entry = dict(existing_agents[name])
        if not entry.get("spec") and name in DEFAULT_AGENT_SPECS:
            spec, cat = DEFAULT_AGENT_SPECS[name]
            entry["spec"] = spec
            if not entry.get("category"):
                entry["category"] = cat
        new_agents.append(entry)
        seen_agents.add(name)

    for name in sorted(agent_names):
        if name in seen_agents:
            continue
        if name in DEFAULT_AGENT_SPECS:
            spec, cat = DEFAULT_AGENT_SPECS[name]
        else:
            cat = "engine" if name.startswith(("ue-", "als-", "gasp-", "anim-")) else "specialist"
            spec = ""
        new_agents.append({
            "name": name,
            "spec": spec,
            "last_spec": "",
            "last_spec_result": "",
            "last_category": "",
            "last_category_result": "",
            "category": cat,
        })

    out = {
        "version": data.get("version", 1),
        "last_updated": data.get("last_updated", ""),
        "skills": new_skills,
        "agents": new_agents,
    }
    header = (
        "# Studio Tests — Test Coverage Catalog (DSH layout)\n"
        "# Synchronized dynamically with studio/manifest.json by scripts/convert_studio_tests.py.\n"
        "# Knowledge routing: <STUDIO>/docs/ue-skill-map.md\n\n"
    )
    class _IndentDumper(yaml.SafeDumper):
        def increase_indent(self, flow=False, indentless=False):
            return super().increase_indent(flow, False)

    cat_path.write_text(
        header + yaml.dump(out, Dumper=_IndentDumper, sort_keys=False, allow_unicode=True, width=120),
        encoding="utf-8",
        newline="\n",
    )
    n_knowledge = sum(1 for e in new_skills if e.get("category") == "knowledge")
    skills_with_specs = sum(1 for e in new_skills if e.get("spec"))
    agents_with_specs = sum(1 for e in new_agents if e.get("spec"))
    return n_knowledge, skills_with_specs, agents_with_specs, len(new_skills) + len(new_agents)


def convert_studio_tests(
    studio_root: Path,
    snapshot_root: Path,
    skill_names: list[str],
    agent_names: list[str],
) -> dict:
    """Adapt studio/studio-tests/ to DSH conventions and sync catalog.yaml."""
    studio_root = Path(studio_root)
    snapshot_root = Path(snapshot_root)
    st_dir = studio_root / "studio-tests"

    if not st_dir.is_dir():
        src_st = snapshot_root / "studio-tests"
        if src_st.is_dir():
            shutil.copytree(src_st, st_dir)
        else:
            return {"studio_tests": 0, "skipped": True}

    # Sync catalog first so README/AGENTS.md receive exact dynamic counts.
    n_knowledge, skills_with_specs, agents_with_specs, total_entries = _sync_catalog(
        st_dir, skill_names, agent_names
    )
    n_skills = len(skill_names)
    n_agents = len(agent_names)

    # Rename CLAUDE.md -> AGENTS.md
    old_claude_md = st_dir / "CLAUDE.md"
    agents_md = st_dir / "AGENTS.md"
    if old_claude_md.is_file():
        agents_txt = _adapt_agents_md(
            old_claude_md.read_text(encoding="utf-8", errors="replace"),
            n_skills, n_agents, n_knowledge,
        )
        agents_md.write_text(agents_txt, encoding="utf-8", newline="\n")
        old_claude_md.unlink()
    elif agents_md.is_file():
        agents_txt = _adapt_agents_md(
            agents_md.read_text(encoding="utf-8", errors="replace"),
            n_skills, n_agents, n_knowledge,
        )
        agents_md.write_text(agents_txt, encoding="utf-8", newline="\n")

    md_count = 0
    for path in sorted(st_dir.rglob("*.md")):
        rel_posix = path.relative_to(st_dir).as_posix()
        if rel_posix == "AGENTS.md":
            md_count += 1
            continue
        raw = path.read_text(encoding="utf-8", errors="replace")
        if rel_posix == "README.md":
            adapted = _adapt_readme(
                raw, n_skills, n_agents, n_knowledge, skills_with_specs, agents_with_specs
            )
        else:
            adapted = _adapt_spec_text(raw, rel_posix)
        path.write_text(adapted, encoding="utf-8", newline="\n")
        md_count += 1

    return {
        "markdown": md_count,
        "skills": n_skills,
        "agents": n_agents,
        "catalog_entries": total_entries,
        "skills_with_specs": skills_with_specs,
        "agents_with_specs": agents_with_specs,
    }
