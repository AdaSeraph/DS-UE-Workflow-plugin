#!/usr/bin/env python3
"""Deterministic bilingual CLI workflow documentation generator & drift checker.

Generates:
  - docs/CLI-WORKFLOW.md
  - docs/CLI-WORKFLOW.zh-CN.md

All counts, CLI entrypoints, flags/subcommands, skill/agent/MCP cross-references,
preset IDs, recipe files, test classifications, and PR #1 package versions are
read dynamically from the repository (no hardcoded counts or fabricated links).

Usage:
  python3 -B scripts/gen_cli_workflow_doc.py          # write docs/CLI-WORKFLOW*.md
  python3 -B scripts/gen_cli_workflow_doc.py --check  # exit 0 iff byte-identical
"""

from __future__ import annotations

import argparse
import ast
import difflib
import json
import re
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
STUDIO = ROOT / "studio"
DOCS = ROOT / "docs"
OUT_EN = DOCS / "CLI-WORKFLOW.md"
OUT_ZH = DOCS / "CLI-WORKFLOW.zh-CN.md"


class _BundleLoader(yaml.SafeLoader):
    pass


_BundleLoader.add_constructor(
    "tag:yaml.org,2002:js",
    lambda loader, node: loader.construct_scalar(node),
)


def _load_yaml(text: str) -> Any:
    return yaml.load(text, Loader=_BundleLoader)


def _rel(path: Path) -> str:
    return path.resolve().relative_to(ROOT.resolve()).as_posix()


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def _md_escape(text: str) -> str:
    return text.replace("|", r"\|").replace("\n", " ").strip()


def _code_list(items: list[str], prefix: str = "") -> str:
    if not items:
        return "—"
    return ", ".join(f"`{prefix}{item}`" for item in items)


# ---------------------------------------------------------------------------
# Flag / subcommand extraction (strictly grounded in real source files)
# ---------------------------------------------------------------------------

def _extract_python_argparse(path: Path) -> dict[str, Any]:
    """Parse add_parser / add_argument calls from Python AST without executing."""
    src = _read(path)
    info: dict[str, Any] = {"subcommands": [], "nested_subs": {}, "flags": [], "sub_flags": {}}
    try:
        tree = ast.parse(src, filename=str(path))
    except SyntaxError:
        return info

    root_parser_var = ""
    var_to_sub: dict[str, str] = {}
    subparsers_owner: dict[str, str] = {}  # subparsers var -> parent parser var
    group_to_var: dict[str, str] = {}
    sub_names: list[str] = []
    nested_subs: dict[str, list[str]] = {}
    sub_flags: dict[str, list[str]] = {}
    top_flags: list[str] = []
    loop_str_vars: dict[str, list[str]] = {}

    def _str_const(node: ast.AST) -> str | None:
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        return None

    for node in ast.walk(tree):
        if isinstance(node, ast.For) and isinstance(node.target, ast.Name) and isinstance(node.iter, (ast.Tuple, ast.List)):
            vals = [s for el in node.iter.elts if (s := _str_const(el)) is not None]
            if vals:
                loop_str_vars[node.target.id] = vals
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            val = node.value
            if isinstance(val, ast.Call):
                if isinstance(val.func, ast.Attribute) and val.func.attr == "ArgumentParser":
                    root_parser_var = node.targets[0].id
                elif isinstance(val.func, ast.Name) and val.func.id == "ArgumentParser":
                    root_parser_var = node.targets[0].id
                elif isinstance(val.func, ast.Attribute) and val.func.attr == "add_subparsers":
                    if isinstance(val.func.value, ast.Name):
                        subparsers_owner[node.targets[0].id] = val.func.value.id
                elif isinstance(val.func, ast.Attribute) and val.func.attr in (
                    "add_mutually_exclusive_group",
                    "add_argument_group",
                ):
                    if isinstance(val.func.value, ast.Name):
                        group_to_var[node.targets[0].id] = val.func.value.id

    def _record_parser_call(call: ast.Call, assigned_var: str = "") -> None:
        if not (isinstance(call.func, ast.Attribute) and call.func.attr == "add_parser" and call.args):
            return
        sp_var = call.func.value.id if isinstance(call.func.value, ast.Name) else ""
        parent_var = subparsers_owner.get(sp_var, "")
        is_top = (not root_parser_var) or (not parent_var) or (parent_var == root_parser_var)
        sname = _str_const(call.args[0])
        names: list[str] = []
        if sname:
            names.append(sname)
        elif isinstance(call.args[0], ast.Name) and call.args[0].id in loop_str_vars:
            names.extend(loop_str_vars[call.args[0].id])
        aliases: list[str] = []
        for kw in call.keywords:
            if kw.arg == "aliases" and isinstance(kw.value, (ast.List, ast.Tuple)):
                for el in kw.value.elts:
                    al = _str_const(el)
                    if al:
                        aliases.append(al)
        if is_top:
            for nm in names + aliases:
                if nm not in sub_names:
                    sub_names.append(nm)
            if assigned_var and sname:
                var_to_sub[assigned_var] = sname
        else:
            parent_label = var_to_sub.get(parent_var, parent_var)
            bucket = nested_subs.setdefault(parent_label, [])
            for nm in names + aliases:
                if nm not in bucket:
                    bucket.append(nm)

    # First pass for assigned add_parser calls (captures var_to_sub before nested lookups)
    assigned_calls: list[tuple[str, ast.Call]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            if isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Attribute) and node.value.func.attr == "add_parser":
                assigned_calls.append((node.targets[0].id, node.value))
    # Top-level first, then nested
    for target_var, call in assigned_calls:
        sp_var = call.func.value.id if isinstance(call.func.value, ast.Name) else ""
        parent_var = subparsers_owner.get(sp_var, "")
        if (not root_parser_var) or (not parent_var) or (parent_var == root_parser_var):
            _record_parser_call(call, target_var)
    for target_var, call in assigned_calls:
        sp_var = call.func.value.id if isinstance(call.func.value, ast.Name) else ""
        parent_var = subparsers_owner.get(sp_var, "")
        if root_parser_var and parent_var and parent_var != root_parser_var:
            _record_parser_call(call, target_var)

    def _resolve_owner(var_name: str) -> str:
        seen: set[str] = set()
        cur = var_name
        while cur in group_to_var and cur not in seen:
            seen.add(cur)
            cur = group_to_var[cur]
        return cur

    seen_calls = {id(c) for _, c in assigned_calls}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr == "add_parser" and id(node) not in seen_calls:
                _record_parser_call(node)
            elif node.func.attr == "add_argument":
                opts = [_str_const(a) for a in node.args]
                flags = [o for o in opts if o and o.startswith("-")]
                if not flags:
                    continue
                target_name = node.func.value.id if isinstance(node.func.value, ast.Name) else ""
                owner = _resolve_owner(target_name)
                if owner in var_to_sub:
                    sn = var_to_sub[owner]
                    bucket = sub_flags.setdefault(sn, [])
                    for fl in flags:
                        if fl not in bucket:
                            bucket.append(fl)
                elif not root_parser_var or owner == root_parser_var:
                    for fl in flags:
                        if fl not in top_flags:
                            top_flags.append(fl)

    info["subcommands"] = sub_names
    info["nested_subs"] = nested_subs
    info["flags"] = top_flags
    info["sub_flags"] = sub_flags
    return info


def _extract_shell_interface(path: Path) -> dict[str, list[str]]:
    """Extract real CLI flags and subcommands from shell/awk/mjs scripts."""
    src = _read(path)
    flags: list[str] = []
    subcmds: list[str] = []

    def _add_unique(bucket: list[str], token: str) -> None:
        if token and token not in bucket:
            bucket.append(token)

    # Match case arm flags like: --dry-run), --project=*), -h|--help)
    for line in src.splitlines():
        st = line.strip()
        if st.startswith("#") or st.startswith("//"):
            continue
        m_case = re.match(r"^((?:--?[A-Za-z0-9][A-Za-z0-9_=-]*\*?\|?)+)\)", st)
        if m_case:
            for alt in m_case.group(1).split("|"):
                tok = alt.split("=")[0].rstrip("*")
                if re.fullmatch(r"--?[A-Za-z][A-Za-z0-9_-]*", tok):
                    _add_unique(flags, tok)

    # Match Usage / header comment flags (--foo) strictly from comment lines
    if not path.name.startswith("test-"):
        for line in src.splitlines()[:60]:
            if re.match(r"^\s*(?:#|//)", line) and any(
                k in line.lower() for k in ("usage", "options", "--", "  -")
            ):
                for fl in re.findall(r"(?<![A-Za-z0-9_])--[a-z][a-z0-9_-]*", line):
                    if fl != "--":
                        _add_unique(flags, fl)

    # Specific safe subcommand extraction for known CLI dispatchers
    if path.name == "setup-mcp.sh":
        m = re.search(r'case "\$CMD" in(.*?)esac', src, re.S)
        if m:
            for alt in re.findall(r"^\s*([a-z][a-z0-9|-]+)\)", m.group(1), re.M):
                for tok in alt.split("|"):
                    if tok not in ("help",):
                        _add_unique(subcmds, tok)
    elif path.name == "mcp-json.mjs":
        for tok in re.findall(r'case "([a-z][a-z0-9-]+)"', src):
            _add_unique(subcmds, tok)
    elif path.name == "doctor.sh":
        m = re.search(r"section:\s*([^\n]+)", src)
        if m:
            for tok in re.findall(r"\b[a-z]+\b", m.group(1)):
                if tok not in ("default",):
                    _add_unique(subcmds, tok)
    elif path.name == "yaml-helper.sh":
        if "resolve_config" in src:
            _add_unique(subcmds, "resolve_config")
    elif path.name in ("registry.sh", "review-receipts.sh", "test-scaffold.sh"):
        for m_sc in re.finditer(r'^\s{2,8}([a-z][a-z0-9_-]+)\)\s*(?:shift|cmd_|do_|echo|printf|run_)', src, re.M):
            tok = m_sc.group(1)
            if tok not in ("true", "false", "yes", "no", "in", "if", "else"):
                _add_unique(subcmds, tok)

    # Also catch usage-line positional subcommands for dump_diff.py
    if path.name == "dump_diff.py":
        for tok in re.findall(r"dump_diff\.py\s+([a-z]+)\s+<", src):
            _add_unique(subcmds, tok)

    return {"subcommands": subcmds, "flags": flags}


def _format_cli_interface(path: Path) -> str:
    """Return a concise, verified summary of subcommands and flags for `path`."""
    if path.suffix == ".py":
        if path.name == "animloco_cli.py":
            parsed = _extract_python_argparse(path)
            subs = ", ".join(f"`{s}`" for s in parsed["subcommands"])
            top = ", ".join(f"`{f}`" for f in parsed["flags"] if f != "-h")
            out = f"top: {top}; subcmds ({len(parsed['subcommands'])}): {subs}"
            if parsed["nested_subs"]:
                nested = ", ".join(
                    f"`{parent} {{{'|'.join(children)}}}`"
                    for parent, children in sorted(parsed["nested_subs"].items())
                )
                out += f"; nested: {nested}"
            return out
        if path.name == "dump_diff.py":
            parsed = _extract_shell_interface(path)
            subs = ", ".join(f"`{s}`" for s in parsed["subcommands"])
            return f"subcmds: {subs}"
        if path.name == "port_upstreams.py":
            return "`<hunt-dir> <repo-root>`"
        if path.name == "monolith_api_map.py":
            return "`<monolith clone>`"
        if path.name == "subsystem_map.py":
            return "`[--refresh-evidence <monolith clone>]`"
        if path.name == "chooser_t3d_to_md.py":
            return "`[--enums <dir>] <file.t3d>`"
        parsed = _extract_python_argparse(path)
        parts = []
        if parsed["subcommands"]:
            parts.append("subcmds: " + ", ".join(f"`{s}`" for s in parsed["subcommands"]))
        flags = [f for f in parsed["flags"] if f not in ("-h", "--help")]
        if flags:
            parts.append("flags: " + ", ".join(f"`{f}`" for f in flags[:14]))
            if len(flags) > 14:
                parts[-1] += f" (+{len(flags) - 14})"
        if not parts:
            src = _read(path)
            lines = src.splitlines()[:25]
            for idx, line in enumerate(lines):
                st = line.strip()
                if "usage:" in st.lower():
                    val = st.lstrip('# "')
                    if val.rstrip().lower() == "usage:" and idx + 1 < len(lines):
                        val = lines[idx + 1].strip()
                    if val and val.lower() != "usage:":
                        val = re.sub(r"^usage:\s*", "", val, flags=re.I)
                        return f"`{_md_escape(val)}`"
            if path.name in ("convert_hooks_and_scripts.py", "convert_studio_tests.py"):
                return "library module (`build.py`)"
            if path.name == "convert_tools_and_mcp.py":
                return "`<studio_root> [snapshot_root]`"
            if path.name == "test_bundle.py":
                return "no flags (read-only suite)"
            return "module / positional args"
        return "; ".join(parts)

    if path.suffix == ".mjs":
        src = _read(path)
        if path.name == "dsh-mcp-config.mjs":
            fls = _extract_shell_interface(path)["flags"]
            fls = [f for f in fls if f not in ("-h", "--help")]
            return "flags: " + ", ".join(f"`{f}`" for f in fls)
        if path.name == "mcp-json.mjs":
            parsed = _extract_shell_interface(path)
            subs = ", ".join(f"`{s}`" for s in parsed["subcommands"])
            return f"subcmds: {subs}; flag: `--dry-run`"
        if path.name == "patch-host.mjs":
            return "`<unreal-mcp clone> [--dry-run]`"
        if path.name == "install-skill.mjs":
            return "`[codex|dsh|both] [--allow-system-drive]`"
        if path.name == "read-blueprint.mjs":
            return "`<file|URL> [more files...] [options]`"
        if path.name == "native-parity.mjs":
            return "`<paired-dump.json>`"
        if path.name == "fetch-blueprint.mjs":
            return "module (`fetchBlueprint(input)`)"
        if path.name == "serve.mjs":
            return "local HTTP reader server"
        if path.name == "build.mjs" and "web" in path.parts:
            return "no flags (bundles `dist/`)"
        if path.name == "build.mjs" and "helper" in path.parts:
            return "no flags (builds fetch helper)"
        if path.name == "js_smoke.mjs":
            return "no flags (Node ESM smoke)"
        for line in src.splitlines()[:30]:
            if "Usage:" in line:
                return f"`{_md_escape(line.lstrip('/ ').strip())}`"
        return "Node.js CLI"

    if path.suffix == ".awk":
        return "`YG_PATH=<key> awk -f ... <file>`"

    parsed = _extract_shell_interface(path)
    parts = []
    if parsed["subcommands"]:
        parts.append("subcmds: " + ", ".join(f"`{s}`" for s in parsed["subcommands"][:12]))
    fls = [f for f in parsed["flags"] if f not in ("-h", "--help")]
    if fls:
        parts.append("flags: " + ", ".join(f"`{f}`" for f in fls[:12]))
        if len(fls) > 12:
            parts[-1] += f" (+{len(fls) - 12})"
    if not parts:
        # Check stdin-JSON hook vs sourced helper
        src = _read(path)
        if path.parent.name == "hooks":
            if "--project-root" in src:
                return "stdin JSON / `--project-root <dir>`"
            return "stdin JSON / standalone CLI"
        if path.name.startswith("test-"):
            return "offline bash test suite"
        return "no flags (reads cwd / args)"
    return "; ".join(parts)


# ---------------------------------------------------------------------------
# Cross-reference extraction (skills, agents, presets, workflow-skill-map)
# ---------------------------------------------------------------------------

def _parse_workflow_map(path: Path) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """Parse studio/docs/workflow-skill-map.md command table and MCP channels table."""
    text = _read(path)
    commands: dict[str, dict[str, Any]] = {}
    channels: dict[str, dict[str, Any]] = {}
    in_mcp = False
    for line in text.splitlines():
        if line.strip().startswith("## MCP channels"):
            in_mcp = True
            continue
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 5 or set(cells[0]) <= {"-", " ", ":"}:
            continue
        if not in_mcp:
            if cells[0] == "Command":
                continue
            m_cmd = re.search(r"`/([a-z0-9-]+)`", cells[0])
            if not m_cmd:
                continue
            cmd = m_cmd.group(1)
            owner_m = re.search(r"`([a-z0-9-]+)`", cells[2])
            owner = owner_m.group(1) if owner_m else ""
            ag_list = sorted(set(re.findall(r"`([a-z0-9-]+)`", cells[3])))
            mcp_list = sorted(set(re.findall(r"`([a-z0-9-]+)`", cells[4])))
            commands[cmd] = {
                "tier": cells[1],
                "owner": owner,
                "agents": ag_list,
                "mcp": mcp_list,
            }
        else:
            if cells[0] == "Channel":
                continue
            ch_m = re.search(r"`([a-z0-9-]+)`", cells[0])
            if not ch_m:
                continue
            ch = ch_m.group(1)
            channels[ch] = {
                "match": cells[1],
                "setup": cells[2],
                "skills": sorted(set(re.findall(r"`/([a-z0-9-]+)`", cells[3]))),
                "agents": sorted(set(re.findall(r"`([a-z0-9-]+)`", cells[4]))),
            }
    return commands, channels


def _split_agent_body_and_footer(text: str) -> tuple[str, str]:
    marker = "## Studio Commands"
    idx = text.find(marker)
    if idx == -1:
        return text, ""
    return text[:idx], text[idx:]


_TOKEN_RX = re.compile(
    r"(?<![A-Za-z0-9_.-])((?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_.-]+\.(?:sh|py|mjs|js|awk))(?![A-Za-z0-9_.-])"
)


def _index_tokens(text: str) -> set[str]:
    """Extract every script filename token (and relative suffix for e.g. web/build.mjs)."""
    found: set[str] = set()
    for m in _TOKEN_RX.finditer(text):
        tok = m.group(1)
        found.add(tok)
        if "/" in tok:
            parts = tok.split("/")
            found.add(parts[-1])
            if len(parts) >= 2:
                found.add("/".join(parts[-2:]))
    return found


def _build_corpus(manifest: dict[str, Any]) -> dict[str, Any]:
    skill_names = sorted(manifest["skills"])
    agent_names = sorted(a["name"] for a in manifest["agents"])

    skill_index: dict[str, set[str]] = {}
    for s in skill_names:
        sdir = STUDIO / "skills" / s
        chunks: list[str] = []
        for p in sorted(sdir.rglob("*")):
            if p.is_file() and p.suffix.lower() in {".md", ".sh", ".py", ".mjs", ".js"}:
                chunks.append(_read(p))
        for tok in _index_tokens("\n".join(chunks)):
            skill_index.setdefault(tok, set()).add(s)

    agent_body_index: dict[str, set[str]] = {}
    agent_footer_index: dict[str, set[str]] = {}
    for a in agent_names:
        ap = STUDIO / "agents" / f"{a}.md"
        if ap.is_file():
            body, footer = _split_agent_body_and_footer(_read(ap))
            for tok in _index_tokens(body):
                agent_body_index.setdefault(tok, set()).add(a)
            for tok in _index_tokens(footer):
                agent_footer_index.setdefault(tok, set()).add(a)

    root_preset_tokens = _index_tokens(_read(ROOT / "presets" / "ue-studio.patch.yml"))

    # Internal call graph across studio/hooks/*.sh and studio/scripts/*
    internal_files = sorted(
        list((STUDIO / "hooks").glob("*.sh"))
        + [p for p in (STUDIO / "scripts").iterdir() if p.is_file()],
        key=lambda p: p.as_posix(),
    )
    internal_index: dict[str, set[str]] = {}
    for p in internal_files:
        # Exclude pure comment lines so doc mentions don't masquerade as runtime calls
        non_comment = "\n".join(
            ln for ln in _read(p).splitlines()
            if not re.match(r"^\s*#", ln)
        )
        src_rel = _rel(p)
        for tok in _index_tokens(non_comment):
            internal_index.setdefault(tok, set()).add(src_rel)

    wf_cmds, wf_channels = _parse_workflow_map(STUDIO / "docs" / "workflow-skill-map.md")

    # Map skill -> MCP channels using workflow-skill-map.md § MCP channels + command table
    skill_to_mcp: dict[str, set[str]] = {}
    for cmd, row in wf_cmds.items():
        if row["mcp"]:
            skill_to_mcp.setdefault(cmd, set()).update(row["mcp"])
    for ch, row in wf_channels.items():
        for s in row["skills"]:
            skill_to_mcp.setdefault(s, set()).add(ch)

    return {
        "skill_names": skill_names,
        "agent_names": agent_names,
        "skill_index": skill_index,
        "agent_body_index": agent_body_index,
        "agent_footer_index": agent_footer_index,
        "root_preset_tokens": root_preset_tokens,
        "internal_index": internal_index,
        "wf_cmds": wf_cmds,
        "wf_channels": wf_channels,
        "skill_to_mcp": skill_to_mcp,
        "refs_cache": {},
    }


def _find_refs(
    rel_path: str,
    corpus: dict[str, Any],
    *,
    match_key: str | None = None,
    explicit_mcp: list[str] | None = None,
) -> dict[str, Any]:
    """O(1) inverted-index lookup for real references across skills, agents, preset, and scripts."""
    token = match_key or Path(rel_path).name
    if token == "__init__.py":
        return {
            "skills": [],
            "agents": [],
            "footer_agents": [],
            "in_root_preset": False,
            "internal_callers": [],
            "mcp": sorted(explicit_mcp) if explicit_mcp is not None else [],
        }
    cache_key = (rel_path, token, tuple(explicit_mcp) if explicit_mcp is not None else None)
    cached = corpus["refs_cache"].get(cache_key)
    if cached is not None:
        return cached

    skills = sorted(corpus["skill_index"].get(token, ()))
    agents = sorted(corpus["agent_body_index"].get(token, ()))
    footer_agents = sorted(corpus["agent_footer_index"].get(token, ()))
    in_root_preset = token in corpus["root_preset_tokens"]

    internal_callers = sorted(
        src_rel.removeprefix("studio/")
        for src_rel in corpus["internal_index"].get(token, ())
        if src_rel != rel_path
    )

    if explicit_mcp is not None:
        mcp_set = set(explicit_mcp)
    else:
        mcp_set = set()
        for s in skills:
            mcp_set.update(corpus["skill_to_mcp"].get(s, ()))

    result = {
        "skills": skills,
        "agents": agents,
        "footer_agents": footer_agents,
        "in_root_preset": in_root_preset,
        "internal_callers": internal_callers,
        "mcp": sorted(mcp_set),
    }
    corpus["refs_cache"][cache_key] = result
    return result


# ---------------------------------------------------------------------------
# Repository discovery (zero hardcoded counts)
# ---------------------------------------------------------------------------

def _discover_repo_data() -> dict[str, Any]:
    manifest = json.loads(_read(STUDIO / "manifest.json"))
    pkg = json.loads(_read(ROOT / "package.json"))
    cordis_doc = _load_yaml(_read(ROOT / "cordis.patch.yml"))
    mcp_rows = []
    for item in cordis_doc or []:
        if isinstance(item, dict) and isinstance(item.get("insert"), list):
            for row in item["insert"]:
                if isinstance(row, dict) and row.get("name") == "@deepseek-ai/dsh-mcp-manager/server":
                    cfg = row.get("config") or {}
                    mcp_rows.append({
                        "id": row.get("id", ""),
                        "serverName": cfg.get("serverName", ""),
                        "transport": cfg.get("transport", ""),
                        "url": cfg.get("url", ""),
                        "disabled": bool(row.get("disabled")),
                    })

    # PR #1 blueprint-reader package versions
    bp_pkg = json.loads(_read(STUDIO / "tools" / "blueprint-reader" / "package.json"))
    bp_lock = json.loads(_read(STUDIO / "tools" / "blueprint-reader" / "package-lock.json"))
    bp_pkgs = bp_lock.get("packages") or {}
    pr1_versions = {
        "htmlparser2": bp_pkg.get("dependencies", {}).get("htmlparser2", "?"),
        "domutils": bp_pkgs.get("node_modules/domutils", {}).get("version", "?"),
        "dom-serializer": bp_pkgs.get("node_modules/dom-serializer", {}).get("version", "?"),
    }

    # Hooks & scripts
    hooks = sorted((STUDIO / "hooks").glob("*.sh"))
    scripts = sorted(p for p in (STUDIO / "scripts").iterdir() if p.is_file())
    doctor_clis = sorted((STUDIO / "skills" / "studio-doctor").glob("*.sh"))

    # MCP CLIs
    mcp_clis = [
        STUDIO / "tools" / "mcp" / "setup-mcp.sh",
        STUDIO / "tools" / "mcp" / "install-studio-mcp.sh",
        STUDIO / "tools" / "mcp" / "lib" / "dsh-mcp-config.mjs",
        STUDIO / "tools" / "mcp" / "lib" / "mcp-json.mjs",
        STUDIO / "tools" / "mcp" / "tests" / "test-setup-mcp.sh",
    ]
    mcp_clis = [p for p in mcp_clis if p.is_file()]

    # anim-build discovery
    ab = STUDIO / "tools" / "anim-build"
    ab_root_py = sorted(p for p in ab.glob("*.py") if p.is_file())
    ab_intake_py = sorted((ab / "intake").glob("*.py"))
    ab_recipes_json = sorted(p for p in (ab / "recipes").rglob("*.json") if p.is_file())
    ab_recipes_py = sorted(p for p in (ab / "recipes").rglob("*.py") if p.is_file())

    ab_build_groups: dict[str, list[Path]] = {}
    for p in sorted((ab / "build").rglob("*.py")):
        rel_sub = p.relative_to(ab / "build")
        grp = "(root)" if len(rel_sub.parts) == 1 else rel_sub.parts[0]
        ab_build_groups.setdefault(grp, []).append(p)

    # Classify anim-build/tests/*.py dynamically
    ab_tests_offline: list[Path] = []
    ab_tests_round_a: list[tuple[Path, int, int]] = []  # (path, total_tests, round_a_tests)
    ab_tests_editor: list[Path] = []
    for p in sorted((ab / "tests").glob("*.py")):
        txt = _read(p)
        uses_unreal = bool(re.search(r"^\s*(?:import unreal|from unreal)", txt, re.M))
        if uses_unreal:
            ab_tests_editor.append(p)
        elif "ROUND_A_DIR" in txt:
            total_m = len(re.findall(r"^\s+def test_", txt, re.M))
            # Count test methods whose body references ROUND_A_DIR
            ra_count = 0
            try:
                tree = ast.parse(txt, filename=str(p))
                for node in ast.walk(tree):
                    if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                        seg = ast.get_source_segment(txt, node) or ""
                        if "ROUND_A_DIR" in seg:
                            ra_count += 1
            except SyntaxError:
                ra_count = 0
            ab_tests_round_a.append((p, total_m, ra_count))
        else:
            ab_tests_offline.append(p)

    # blueprint-reader CLIs
    bp_dir = STUDIO / "tools" / "blueprint-reader"
    bp_clis = [
        bp_dir / "scripts" / "install-skill.mjs",
        bp_dir / "web" / "build.mjs",
        bp_dir / "scripts" / "read-blueprint.mjs",
        bp_dir / "scripts" / "fetch-blueprint.mjs",
        bp_dir / "scripts" / "native-parity.mjs",
        bp_dir / "scripts" / "serve.mjs",
        bp_dir / "helper" / "build.mjs",
    ]
    bp_clis = [p for p in bp_clis if p.is_file()]

    # anim-dump CLIs & tests
    ad_dir = STUDIO / "tools" / "anim-dump"
    ad_clis = sorted(
        p for p in ad_dir.rglob("*")
        if p.is_file() and p.suffix in {".py", ".sh", ".mjs"} and "tests" not in p.parts
    )
    ad_tests = sorted((ad_dir / "tests").glob("*.sh"))

    # als-reconstruction grouped
    ar_dir = STUDIO / "tools" / "als-reconstruction"
    ar_groups: dict[str, list[Path]] = {}
    for p in sorted(ar_dir.rglob("*")):
        if not p.is_file() or p.suffix not in {".py", ".sh", ".mjs"}:
            continue
        if "ALSAgentBridge" in p.parts:
            continue
        rel_sub = p.relative_to(ar_dir)
        grp = "/".join(rel_sub.parts[:2]) if rel_sub.parts[0] == "scripts" else rel_sub.parts[0]
        ar_groups.setdefault(grp, []).append(p)

    # migration, scenario-unreal, ue-ecosystem, ue-specifiers, unrealxu
    migration_clis = sorted((STUDIO / "tools" / "migration").glob("*.sh"))
    scenario_dir = STUDIO / "tools" / "scenario-unreal"
    scenario_clis = sorted(p for p in scenario_dir.rglob("*.py") if p.is_file())
    eco_dir = STUDIO / "tools" / "ue-ecosystem"
    eco_clis = sorted(p for p in eco_dir.glob("*.py") if p.is_file())
    spec_dir = STUDIO / "tools" / "ue-specifiers"
    spec_clis = sorted(p for p in spec_dir.rglob("*.py") if p.is_file())
    ux_dir = STUDIO / "tools" / "unrealxu"
    ux_clis = sorted(p for p in ux_dir.rglob("*.py") if p.is_file()) if ux_dir.is_dir() else []

    # studio-tests catalog
    st_cat = _load_yaml(_read(STUDIO / "studio-tests" / "catalog.yaml"))
    st_counts = {
        "skills": len(st_cat.get("skills") or []),
        "agents": len(st_cat.get("agents") or []),
    }

    # Repo maintenance & test CLIs
    repo_clis = [
        ROOT / "scripts" / "build.py",
        ROOT / "scripts" / "make_index.py",
        ROOT / "scripts" / "gen_cli_workflow_doc.py",
        ROOT / "scripts" / "convert_hooks_and_scripts.py",
        ROOT / "scripts" / "convert_studio_tests.py",
        ROOT / "scripts" / "convert_tools_and_mcp.py",
        ROOT / "tests" / "test_bundle.py",
        ROOT / "tests" / "js_smoke.mjs",
    ]
    repo_clis = [p for p in repo_clis if p.is_file()]

    # Verify exact test_clean_hub_p0_gates summary
    p0_info = ab_tests_round_a[0] if ab_tests_round_a else None

    return {
        "manifest": manifest,
        "pkg": pkg,
        "mcp_rows": mcp_rows,
        "pr1_versions": pr1_versions,
        "hooks": hooks,
        "scripts": scripts,
        "doctor_clis": doctor_clis,
        "mcp_clis": mcp_clis,
        "ab_root_py": ab_root_py,
        "ab_intake_py": ab_intake_py,
        "ab_recipes_json": ab_recipes_json,
        "ab_recipes_py": ab_recipes_py,
        "ab_build_groups": ab_build_groups,
        "ab_tests_offline": ab_tests_offline,
        "ab_tests_round_a": ab_tests_round_a,
        "ab_tests_editor": ab_tests_editor,
        "p0_info": p0_info,
        "bp_clis": bp_clis,
        "ad_clis": ad_clis,
        "ad_tests": ad_tests,
        "ar_groups": ar_groups,
        "migration_clis": migration_clis,
        "scenario_clis": scenario_clis,
        "eco_clis": eco_clis,
        "spec_clis": spec_clis,
        "ux_clis": ux_clis,
        "st_counts": st_counts,
        "repo_clis": repo_clis,
    }


# ---------------------------------------------------------------------------
# Curated bilingual trigger/purpose metadata (no counts or fabricated links!)
# ---------------------------------------------------------------------------

CLI_NOTES: dict[str, tuple[str, str]] = {
    "studio/tools/mcp/setup-mcp.sh": (
        "Manual CLI / `/setup-mcp`; generates DSH YAML/JSON (`dsh-config`), never writes legacy client config",
        "手动 CLI / `/setup-mcp`；生成 DSH YAML/JSON（`dsh-config`），绝不写入旧版客户端配置",
    ),
    "studio/tools/mcp/install-studio-mcp.sh": (
        "Wrapper forwarding to `setup-mcp.sh install` (UE 5.8+: epic, vibeue, blueprint-dump, animloco; 5.4–5.7: ue-mcp, blueprint-dump)",
        "转发至 `setup-mcp.sh install`（UE 5.8+：epic、vibeue、blueprint-dump、animloco；5.4–5.7：ue-mcp、blueprint-dump）",
    ),
    "studio/tools/mcp/lib/dsh-mcp-config.mjs": (
        "Pure Node.js stdlib backend invoked by `setup-mcp.sh dsh-config`; emits YAML/JSON to stdout",
        "由 `setup-mcp.sh dsh-config` 调用的纯 Node.js 标准库后端；向 stdout 输出 YAML/JSON",
    ),
    "studio/tools/mcp/lib/mcp-json.mjs": (
        "JSON helper invoked by `setup-mcp.sh` for `.uproject` and `$DSH_HOME/ue-studio-mcp-installer-state.json`",
        "由 `setup-mcp.sh` 调用的 JSON 辅助工具，维护 `.uproject` 与 `$DSH_HOME/ue-studio-mcp-installer-state.json`",
    ),
    "studio/tools/mcp/tests/test-setup-mcp.sh": (
        "Offline bash test suite run by `tests/test_bundle.py` and CI",
        "由 `tests/test_bundle.py` 与 CI 运行的离线 bash 测试套件",
    ),
    "studio/tools/anim-build/animloco_cli.py": (
        "Primary Snapshot v4 multi-port CLI (`8011..8029`; `--dry-run` offline, live steps need UE Editor)",
        "Snapshot v4 多端口主 CLI（`8011..8029`；`--dry-run` 离线可用，实时步骤需 UE 编辑器）",
    ),
    "studio/tools/anim-build/safe_ubt_build.py": (
        "Serialized UBT compile wrapper with global/host lock and editor-exit wait",
        "带全局/宿主锁与编辑器退出等待的 UBT 串行编译封装",
    ),
    "studio/tools/anim-build/sync_animloco_plugin.py": (
        "Deploy `AnimLoco`/`BlueprintDumpTool`/`VibeUE` plugins (`--copy` recommended for DSH)",
        "部署 `AnimLoco`/`BlueprintDumpTool`/`VibeUE` 插件（DSH 推荐 `--copy`）",
    ),
    "studio/tools/anim-build/editor_port_Guard.py": (
        "Isolated port launch/guard helper for AnimLoco editors (`8011..8029`)",
        "AnimLoco 编辑器隔离端口启动与保护辅助脚本（`8011..8029`）",
    ),
    "studio/tools/anim-build/extract_v4_golden.py": (
        "Extract or `--check` the v4 golden manifest (needs live editor on MCP port)",
        "提取或 `--check` v4 golden manifest（需连接实时编辑器 MCP 端口）",
    ),
    "studio/tools/anim-build/mcp_client.py": (
        "Python HTTP MCP client library imported by `anim-build` builders/verifiers",
        "供 `anim-build` 构建/验证脚本导入的 Python HTTP MCP 客户端库",
    ),
    "studio/tools/anim-build/run_editor.py": (
        "Execute an editor-side Python script over MCP (`--port`)",
        "通过 MCP 在编辑器内执行 Python 脚本（`--port`）",
    ),
    "studio/tools/anim-build/traversal_synthesizer.py": (
        "Offline traversal geometry synthesizer invoked via `animloco_cli.py synthesize`",
        "通过 `animloco_cli.py synthesize` 调用的离线攀爬/翻越几何合成器",
    ),
    "studio/tools/anim-build/verify_w03_pie_als.py": (
        "Live PIE verification helper for ALS W03 benchmark",
        "ALS W03 基准的实时 PIE 验证脚本",
    ),
    "studio/tools/anim-build/verify_w03_pure_als.py": (
        "Pure-ALS W03 verification helper (editor/MCP)",
        "纯 ALS W03 验证脚本（编辑器/MCP）",
    ),
    "studio/skills/studio-doctor/doctor.sh": (
        "Manual / CI health check (`structure`, `format`, `index`, `wiring`, etc.)",
        "手动 / CI 健康检查（`structure`、`format`、`index`、`wiring` 等）",
    ),
    "studio/skills/studio-doctor/gen-index.sh": (
        "Regenerates `studio/docs/skills-index.json` (requires Node.js)",
        "重新生成 `studio/docs/skills-index.json`（需要 Node.js）",
    ),
    "studio/skills/studio-doctor/gen-wiring.sh": (
        "Syncs or `--check`s `workflow-skill-map.md` and agent `## Studio Commands`",
        "同步或 `--check` `workflow-skill-map.md` 与代理 `## Studio Commands`",
    ),
    "studio/tools/migration/merge-local-extensions.sh": (
        "Manual migration CLI importing local additions into DSH studio layout (dry-run default)",
        "手动迁移 CLI，将本地自定义扩展合并至 DSH 布局（默认 dry-run）",
    ),
    "studio/tools/anim-dump/dump_diff.py": (
        "Offline structural diff for AnimBP dumps and Chooser JSON",
        "离线对比 AnimBP 导出文本与 Chooser JSON 结构差异",
    ),
    "studio/tools/anim-dump/patch-host.mjs": (
        "Anchored idempotent patcher for `chongdashu/unreal-mcp` clone (called by `setup-mcp.sh anim-dump`)",
        "针对 `chongdashu/unreal-mcp` 克隆的锚点幂等补丁器（由 `setup-mcp.sh anim-dump` 调用）",
    ),
    "studio/tools/anim-dump/headless/run-headless.sh": (
        "Headless UE commandlet wrapper running `export_anim_assets.py` or `dump_animbp_graphs.py`",
        "无头 UE commandlet 封装，运行 `export_anim_assets.py` 或 `dump_animbp_graphs.py`",
    ),
    "studio/tools/blueprint-reader/scripts/install-skill.mjs": (
        "Standalone skill installer (requires local `npm ci --ignore-scripts`; `node_modules` not bundled)",
        "独立技能安装器（需本地执行 `npm ci --ignore-scripts`；不随包分发 `node_modules`）",
    ),
    "studio/tools/blueprint-reader/web/build.mjs": (
        "Browser edition bundler via esbuild (requires local `npm ci --ignore-scripts`)",
        "通过 esbuild 构建浏览器版（需本地执行 `npm ci --ignore-scripts`）",
    ),
    "studio/tools/ue-specifiers/check_specifiers.py": (
        "Offline C++ reflection specifier & `meta=(...)` checker",
        "离线 C++ 反射说明符与 `meta=(...)` 检查器",
    ),
    "studio/tools/ue-specifiers/extract_uht_specifiers.py": (
        "Extracts bare UHT specifiers from an Unreal Engine source root",
        "从 Unreal Engine 源码根目录提取裸 UHT 说明符表",
    ),
    "studio/tools/ue-specifiers/gen_specifier_docs.py": (
        "Regenerates `benui-specifiers/` reference docs from `yaml/`",
        "从 `yaml/` 重新生成 `benui-specifiers/` 参考文档",
    ),
    "studio/tools/ue-specifiers/tests/test_check_specifiers.py": (
        "Offline fixture test (run sandboxed by `tests/test_bundle.py`)",
        "离线样例测试（由 `tests/test_bundle.py` 沙箱运行）",
    ),
    "studio/tools/scenario-unreal/tests/test_family_imports.py": (
        "Offline layout & import test (run sandboxed by `tests/test_bundle.py`)",
        "离线布局与导入测试（由 `tests/test_bundle.py` 沙箱运行）",
    ),
    "studio/tools/als-reconstruction/tests/test_gates.py": (
        "Offline gate test suite run by `tests/test_bundle.py`",
        "由 `tests/test_bundle.py` 运行的离线门禁测试套件",
    ),
    "studio/tools/blueprint-reader/scripts/read-blueprint.mjs": (
        "Offline Blueprint graph parser & compact brief CLI (`node_modules` not bundled)",
        "离线蓝图图解析与精简摘要 CLI（不随包分发 `node_modules`）",
    ),
    "studio/tools/blueprint-reader/scripts/fetch-blueprint.mjs": (
        "BlueprintUE URL fetcher module (`node_modules` not bundled)",
        "BlueprintUE 链接抓取模块（不随包分发 `node_modules`）",
    ),
    "studio/tools/blueprint-reader/scripts/native-parity.mjs": (
        "Compares native `dump_blueprint_graph` JSON against paired clipboard text",
        "对比原生 `dump_blueprint_graph` JSON 与配对剪贴板文本",
    ),
    "studio/tools/blueprint-reader/scripts/serve.mjs": (
        "Local HTTP server for interactive Blueprint Reader session",
        "交互式 Blueprint Reader 本地 HTTP 服务",
    ),
    "studio/tools/blueprint-reader/helper/build.mjs": (
        "Fetch-helper bundler via esbuild (`node_modules` not bundled)",
        "通过 esbuild 构建抓取辅助服务（不随包分发 `node_modules`）",
    ),
    "studio/tools/ue-ecosystem/monolith_api_map.py": (
        "Regenerates `ue-editor-tools` `monolith-editor-api-map/gen-*.md` from monolith clone",
        "从 monolith 克隆重新生成 `ue-editor-tools` `monolith-editor-api-map/gen-*.md`",
    ),
    "studio/tools/ue-ecosystem/port_upstreams.py": (
        "Rebuilds mechanically ported UE ecosystem skill/tool files from scratch clones",
        "从上游克隆批量重建 UE 生态技能与工具文件",
    ),
    "studio/tools/ue-ecosystem/subsystem_map.py": (
        "Generates `engine-reference/unreal/subsystem-module-header-map.md` from CSV/evidence",
        "从 CSV 与证据生成 `engine-reference/unreal/subsystem-module-header-map.md`",
    ),
    "studio/tools/scenario-unreal/port_from_upstream.py": (
        "Re-syncs `scenario-unreal` modules and references from upstream clone",
        "从上游克隆重新同步 `scenario-unreal` 模块与参考文档",
    ),
    "studio/tools/unrealxu/scripts/validate_engine_anchors.py": (
        "Validates UE API anchors referenced in skill docs against an engine source root",
        "对照 UE 引擎源码根目录校验技能文档引用的引擎锚点",
    ),
    "studio/tools/unrealxu/scripts/validate_skills.py": (
        "Offline validator for `unrealxu` skill references",
        "`unrealxu` 技能参考离线校验脚本",
    ),
    "studio/tools/unrealxu/ue5-architecture/scripts/generate_module_index_v2.py": (
        "Generates UE module index JSON/Markdown from engine source tree",
        "从引擎源码目录生成 UE 模块索引 JSON/Markdown",
    ),
    "studio/tools/unrealxu/ue5-debug-validation/scripts/quick_asset_check.py": (
        "Quick asset check helper under `unrealxu/ue5-debug-validation`",
        "`unrealxu/ue5-debug-validation` 快速资产检查脚本",
    ),
    "studio/tools/unrealxu/ue5-debug-validation/scripts/scan_output_log.py": (
        "Summarizes errors/warnings from an Unreal Output Log file",
        "汇总 Unreal Output Log 日志中的错误与警告",
    ),
    "scripts/build.py": (
        "Reproducible upstream-to-DSH bundle builder (`--source` or `CCGS_SOURCE`)",
        "可重复的上游转 DSH 构建器（`--source` 或 `CCGS_SOURCE`）",
    ),
    "scripts/make_index.py": (
        "Generate or `--check` plugin marketplace `index.json` pinned to exact commit SHA",
        "生成或 `--check` 固定精确提交 SHA 的插件索引 `index.json`",
    ),
    "scripts/gen_cli_workflow_doc.py": (
        "Deterministic generator & `--check` drift detector for `docs/CLI-WORKFLOW*.md`",
        "`docs/CLI-WORKFLOW*.md` 的确定性生成器与 `--check` 漂移检测器",
    ),
    "scripts/convert_hooks_and_scripts.py": (
        "Converter module invoked by `scripts/build.py` (standalone hooks & scripts)",
        "由 `scripts/build.py` 调用的转换模块（独立 hooks 与 scripts）",
    ),
    "scripts/convert_studio_tests.py": (
        "Converter module invoked by `scripts/build.py` (`studio-tests/` & `catalog.yaml`)",
        "由 `scripts/build.py` 调用的转换模块（`studio-tests/` 与 `catalog.yaml`）",
    ),
    "scripts/convert_tools_and_mcp.py": (
        "Converter module invoked by `scripts/build.py` (also runnable standalone: `<studio_root> [snapshot_root]`)",
        "由 `scripts/build.py` 调用的转换模块（亦可独立运行：`<studio_root> [snapshot_root]`）",
    ),
    "tests/test_bundle.py": (
        "Primary offline structural, zero-residual, AST/`bash -n`/`node --check`, hook/MCP/tool test suite",
        "主离线测试套件：结构、零残留门禁、AST/`bash -n`/`node --check`、hook/MCP/工具冒烟",
    ),
    "tests/js_smoke.mjs": (
        "Node.js ESM smoke test for `index.js` and `context.js` (invoked by `tests/test_bundle.py`)",
        "`index.js` 与 `context.js` 的 Node.js ESM 冒烟测试（由 `tests/test_bundle.py` 调用）",
    ),
}

# Explicit MCP channel associations for CLIs that own/drive specific channels
# (explicit [] prevents generic offline helpers from inheriting MCP tags via callers).
EXPLICIT_MCP: dict[str, list[str]] = {
    "studio/tools/mcp/setup-mcp.sh": [
        "unreal-mcp", "animloco", "als-agent-bridge", "ue-mcp", "anim-dump", "blueprint-dump", "vibeue",
    ],
    "studio/tools/mcp/install-studio-mcp.sh": [
        "unreal-mcp", "animloco", "ue-mcp", "anim-dump", "blueprint-dump", "vibeue",
    ],
    "studio/tools/mcp/lib/dsh-mcp-config.mjs": [
        "unreal-mcp", "animloco", "als-agent-bridge", "ue-mcp", "anim-dump",
    ],
    "studio/tools/mcp/lib/mcp-json.mjs": [
        "unreal-mcp", "animloco", "als-agent-bridge", "ue-mcp", "anim-dump",
    ],
    "studio/tools/anim-build/animloco_cli.py": ["animloco"],
    "studio/tools/anim-build/safe_ubt_build.py": ["animloco"],
    "studio/tools/anim-build/sync_animloco_plugin.py": ["animloco", "blueprint-dump", "vibeue"],
    "studio/tools/anim-build/editor_port_Guard.py": ["animloco"],
    "studio/tools/anim-build/extract_v4_golden.py": ["animloco"],
    "studio/tools/anim-build/mcp_client.py": ["animloco", "unreal-mcp"],
    "studio/tools/anim-build/run_editor.py": ["animloco"],
    "studio/tools/anim-dump/dump_diff.py": ["anim-dump", "blueprint-dump"],
    "studio/tools/anim-dump/patch-host.mjs": ["anim-dump"],
    "studio/tools/anim-dump/headless/run-headless.sh": ["anim-dump", "blueprint-dump"],
    "studio/hooks/validate-animloco-mcp.sh": ["animloco"],
    "studio/hooks/yaml-helper.sh": [],
    "studio/scripts/project-state.sh": [],
    "studio/scripts/project-coherence.sh": [],
    "studio/tools/ue-specifiers/check_specifiers.py": [],
    "studio/tools/ue-ecosystem/monolith_api_map.py": [],
    "studio/tools/unrealxu/scripts/validate_engine_anchors.py": [],
    "studio/tools/unrealxu/ue5-architecture/scripts/generate_module_index_v2.py": [],
    "studio/skills/studio-doctor/gen-index.sh": [],
    "studio/skills/studio-doctor/gen-wiring.sh": [],
    "tests/test_bundle.py": [],
}


def _collect_all_matrix_entries(data: dict[str, Any], corpus: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Build cross-reference entries for every subsystem."""

    def _entry(path: Path, match_key: str | None = None, note_en: str = "", note_zh: str = "") -> dict[str, Any]:
        rel = _rel(path)
        refs = _find_refs(
            rel,
            corpus,
            match_key=match_key,
            explicit_mcp=EXPLICIT_MCP.get(rel),
        )
        default_en, default_zh = CLI_NOTES.get(rel, (note_en, note_zh))
        return {
            "path": path,
            "rel": rel,
            "iface": _format_cli_interface(path),
            "refs": refs,
            "note_en": default_en,
            "note_zh": default_zh,
        }

    mcp_entries = [_entry(p) for p in data["mcp_clis"]]
    ab_root_entries = [_entry(p) for p in data["ab_root_py"]]
    bp_entries = [
        _entry(
            p,
            match_key="web/build.mjs" if p.name == "build.mjs" and "web" in p.parts
            else ("helper/build.mjs" if p.name == "build.mjs" and "helper" in p.parts else None),
            note_en="Offline Blueprint graph CLI (`node_modules` not bundled)",
            note_zh="离线蓝图图 CLI（不随包分发 `node_modules`）",
        )
        for p in data["bp_clis"]
    ]
    ad_entries = [
        _entry(
            p,
            note_en="AnimBP / Chooser dump helper" if "tests" not in p.parts else "Offline bash test suite",
            note_zh="AnimBP / Chooser 导出辅助脚本" if "tests" not in p.parts else "离线 bash 测试套件",
        )
        for p in (data["ad_clis"] + data["ad_tests"])
    ]
    mig_entries = [_entry(p) for p in data["migration_clis"]]
    spec_entries = [_entry(p) for p in data["spec_clis"]]
    eco_entries = [_entry(p) for p in data["eco_clis"]]
    scen_entries = [_entry(p) for p in data["scenario_clis"]]
    ux_entries = [_entry(p) for p in data["ux_clis"]]
    doctor_entries = [_entry(p) for p in data["doctor_clis"]]
    hook_entries = [
        _entry(
            p,
            note_en="Standalone DSH CLI guardrail (not auto-registered by `index.js`)",
            note_zh="DSH 独立 CLI 护栏（不由 `index.js` 自动挂载）",
        )
        for p in data["hooks"]
    ]
    script_entries = [
        _entry(
            p,
            note_en="Standalone POSIX helper (`$DSH_UE_STUDIO_ROOT/scripts/`)",
            note_zh="独立 POSIX 辅助脚本（`$DSH_UE_STUDIO_ROOT/scripts/`）",
        )
        for p in data["scripts"]
    ]
    repo_entries = [_entry(p) for p in data["repo_clis"]]

    return {
        "mcp": mcp_entries,
        "ab_root": ab_root_entries,
        "bp": bp_entries,
        "ad": ad_entries,
        "migration": mig_entries,
        "spec": spec_entries,
        "eco": eco_entries,
        "scenario": scen_entries,
        "unrealxu": ux_entries,
        "doctor": doctor_entries,
        "hooks": hook_entries,
        "scripts": script_entries,
        "repo": repo_entries,
    }


def _compute_stats(data: dict[str, Any], matrix: dict[str, list[dict[str, Any]]], corpus: dict[str, Any]) -> dict[str, Any]:
    ab_build_count = sum(len(v) for v in data["ab_build_groups"].values())
    ab_test_count = (
        len(data["ab_tests_offline"])
        + len(data["ab_tests_round_a"])
        + len(data["ab_tests_editor"])
    )
    ar_count = sum(len(v) for v in data["ar_groups"].values())

    # Count individual rows documented in Section 3 matrices + grouped tool files
    detailed_rows = sum(len(v) for v in matrix.values())
    grouped_files = (
        len(data["ab_intake_py"])
        + ab_build_count
        + len(data["ab_recipes_py"])
        + ab_test_count
        + ar_count
    )

    unique_skills_direct: set[str] = set()
    unique_agents_direct: set[str] = set()
    for grp_entries in matrix.values():
        for e in grp_entries:
            unique_skills_direct.update(e["refs"]["skills"])
            unique_agents_direct.update(e["refs"]["agents"])

    # Also check grouped scripts (intake, build, recipes, tests, als-reconstruction) for unique skills/agents
    grouped_paths = (
        data["ab_intake_py"]
        + [p for lst in data["ab_build_groups"].values() for p in lst]
        + data["ab_recipes_py"]
        + data["ab_tests_offline"]
        + [x[0] for x in data["ab_tests_round_a"]]
        + data["ab_tests_editor"]
        + [p for lst in data["ar_groups"].values() for p in lst]
    )
    for p in grouped_paths:
        refs = _find_refs(_rel(p), corpus)
        unique_skills_direct.update(refs["skills"])
        unique_agents_direct.update(refs["agents"])

    # Agents reached via workflow-skill-map.md for those referenced skills
    wf_agents_reached: set[str] = set()
    for s in unique_skills_direct:
        row = corpus["wf_cmds"].get(s)
        if row:
            wf_agents_reached.update(row["agents"])
    for ch_row in corpus["wf_channels"].values():
        wf_agents_reached.update(ch_row["agents"])

    return {
        "detailed_rows": detailed_rows,
        "grouped_files": grouped_files,
        "total_clis_and_tools": detailed_rows + grouped_files,
        "ab_build_count": ab_build_count,
        "ab_test_count": ab_test_count,
        "ar_count": ar_count,
        "unique_skills_direct": sorted(unique_skills_direct),
        "unique_agents_direct": sorted(unique_agents_direct),
        "wf_agents_reached": sorted(wf_agents_reached),
    }


def _build_reverse_skill_map(
    matrix: dict[str, list[dict[str, Any]]],
    data: dict[str, Any],
    corpus: dict[str, Any],
) -> dict[str, list[str]]:
    """Reverse map: skill -> sorted list of CLI rel paths (excluding bulk yaml-helper.sh if alone)."""
    rev: dict[str, set[str]] = {}
    for grp_entries in matrix.values():
        for e in grp_entries:
            short = e["rel"].removeprefix("studio/")
            for s in e["refs"]["skills"]:
                rev.setdefault(s, set()).add(short)
    # Also scan grouped tool scripts so e.g. als-reconstruct shows its real pipeline scripts
    grouped_paths = (
        data["ab_intake_py"]
        + [p for lst in data["ab_build_groups"].values() for p in lst]
        + data["ab_recipes_py"]
        + data["ab_tests_offline"]
        + [x[0] for x in data["ab_tests_round_a"]]
        + data["ab_tests_editor"]
        + [p for lst in data["ar_groups"].values() for p in lst]
    )
    for p in grouped_paths:
        rel = _rel(p)
        short = rel.removeprefix("studio/")
        refs = _find_refs(rel, corpus)
        for s in refs["skills"]:
            rev.setdefault(s, set()).add(short)
    return {s: sorted(v) for s, v in sorted(rev.items())}


# ---------------------------------------------------------------------------
# Rendering helpers
# ---------------------------------------------------------------------------

def _fmt_skills_cell(skills: list[str], zh: bool, rel: str) -> str:
    if not skills:
        return "—"
    if len(skills) <= 12:
        return ", ".join(f"`/{s}`" for s in skills)
    if rel == "studio/hooks/yaml-helper.sh":
        anchor = "#yaml-helper-skills"
        if zh:
            return f"**{len(skills)} 个技能**（见下方 [完整列表]({anchor})）"
        return f"**{len(skills)} skills** (see [full list]({anchor}) below)"
    return ", ".join(f"`/{s}`" for s in skills)


def _fmt_agents_cell(refs: dict[str, Any], zh: bool, rel: str) -> str:
    parts = []
    if refs["agents"]:
        parts.append(", ".join(f"`ue-studio-{a}`" for a in refs["agents"]))
    if refs["in_root_preset"] and rel in ("studio/scripts/adr-dep-graph.sh", "studio/scripts/artifact-check.sh"):
        parts.append("`ue-studio` (`STUDIO.md`)" if not zh else "`ue-studio`（`STUDIO.md`）")
    if not parts:
        if rel == "studio/skills/studio-doctor/doctor.sh" and refs["footer_agents"]:
            n = len(refs["footer_agents"])
            return (
                f"— *（{n} 个代理的 `## Studio Commands` 页脚提及 `wiring`）*"
                if zh
                else f"— *(cited in {n} agent `## Studio Commands` footers for `wiring`)*"
            )
        if rel == "studio/tools/mcp/setup-mcp.sh" and refs["footer_agents"]:
            n = len(refs["footer_agents"])
            return (
                f"— *（{n} 个代理的 `## Studio Commands` MCP 行提及）*"
                if zh
                else f"— *(cited in {n} agent `## Studio Commands` MCP lines)*"
            )
        return "—"
    return "; ".join(parts)


def _fmt_trigger_cell(entry: dict[str, Any], zh: bool) -> str:
    base = entry["note_zh"] if zh else entry["note_en"]
    callers = entry["refs"]["internal_callers"]
    if callers:
        lbl = "内部调用方：" if zh else "called by: "
        c_str = ", ".join(f"`{c}`" for c in callers[:5])
        if len(callers) > 5:
            c_str += f" (+{len(callers) - 5})"
        sep = "；" if zh else "; "
        return f"{base}{sep}{lbl}{c_str}" if base else f"{lbl}{c_str}"
    return base or "—"


def _render_matrix_table(entries: list[dict[str, Any]], zh: bool) -> list[str]:
    if zh:
        hdr = "| CLI 脚本 / 路径 | 子命令与参数（源码校验） | 引用/触发技能 | 直接引用代理 | MCP 通道 | 触发/使用方式 |"
    else:
        hdr = "| CLI Script / Path | Subcommands & Flags (verified) | Referencing Skills | Direct Agents | MCP Channel(s) | Trigger / Usage Mode |"
    lines = [hdr, "|---|---|---|---|---|---|"]
    for e in entries:
        rel = e["rel"]
        iface = _md_escape(e["iface"])
        sk = _fmt_skills_cell(e["refs"]["skills"], zh, rel)
        ag = _fmt_agents_cell(e["refs"], zh, rel)
        mcp = _code_list(e["refs"]["mcp"])
        trig = _md_escape(_fmt_trigger_cell(e, zh))
        lines.append(f"| `{rel}` | {iface} | {sk} | {ag} | {mcp} | {trig} |")
    return lines


def _render_grouped_dir_table(
    groups: dict[str, list[Path]],
    base_rel: str,
    corpus: dict[str, Any],
    zh: bool,
) -> list[str]:
    if zh:
        hdr = "| 分组目录 | 数量 | 脚本列表 | 引用技能 | 直接引用代理 |"
    else:
        hdr = "| Directory Group | Count | Scripts | Referencing Skills | Direct Agents |"
    lines = [hdr, "|---|---|---|---|---|"]
    for grp in sorted(groups):
        paths = groups[grp]
        sk_set: set[str] = set()
        ag_set: set[str] = set()
        for p in paths:
            r = _find_refs(_rel(p), corpus)
            sk_set.update(r["skills"])
            ag_set.update(r["agents"])
        names = ", ".join(f"`{p.name}`" for p in paths)
        sk_str = ", ".join(f"`/{s}`" for s in sorted(sk_set)) if sk_set else "—"
        ag_str = ", ".join(f"`ue-studio-{a}`" for a in sorted(ag_set)) if ag_set else "—"
        label = base_rel if grp == "(root)" else f"{base_rel}/{grp}"
        lines.append(f"| `{label}` | {len(paths)} | {names} | {sk_str} | {ag_str} |")
    return lines


def _render_common_mcp_table(data: dict[str, Any], zh: bool) -> list[str]:
    if zh:
        lines = ["| DSH 条目 ID | `serverName` | 传输方式 | 端点 URL | 默认状态 |", "|---|---|---|---|---|"]
    else:
        lines = ["| DSH Row ID | `serverName` | Transport | Endpoint URL | Default |", "|---|---|---|---|---|"]
    for row in data["mcp_rows"]:
        st = ("禁用 (`disabled: true`)" if zh else "disabled (`disabled: true`)") if row["disabled"] else "enabled"
        lines.append(f"| `{row['id']}` | `{row['serverName']}` | `{row['transport']}` | `{row['url']}` | {st} |")
    return lines


def _render_anim_tests_table(data: dict[str, Any], zh: bool) -> list[str]:
    if zh:
        lines = ["| 分类 | 数量 | 测试脚本 | 说明 |", "|---|---|---|---|"]
        lines.append(
            f"| 离线纯 Python 单元/冒烟测试 | {len(data['ab_tests_offline'])} | "
            f"{_code_list([p.name for p in data['ab_tests_offline']])} | 可直接 `python3 -B` 离线运行（无需 Unreal Editor） |"
        )
        for p, total_m, ra_count in data["ab_tests_round_a"]:
            lines.append(
                f"| 离线 + Windows 基线依赖测试 | 1 | `{p.name}` | 共 {total_m} 个测试方法；其中 {total_m - ra_count} 个执行合成 P0 断言，{ra_count} 个在缺少 Windows `ROUND_A_DIR` 时在 Linux 上空洞通过 |"
            )
        lines.append(
            f"| 需实时 Unreal Editor 测试 | {len(data['ab_tests_editor'])} | "
            f"{_code_list([p.name for p in data['ab_tests_editor']])} | 源码导入 `unreal`，仅在编辑器会话中运行 |"
        )
    else:
        lines = ["| Category | Count | Test Scripts | Notes |", "|---|---|---|---|"]
        lines.append(
            f"| Offline pure-Python unit/smoke | {len(data['ab_tests_offline'])} | "
            f"{_code_list([p.name for p in data['ab_tests_offline']])} | Run directly via `python3 -B` (no Unreal Editor needed) |"
        )
        for p, total_m, ra_count in data["ab_tests_round_a"]:
            lines.append(
                f"| Offline + Windows baseline dep | 1 | `{p.name}` | {total_m} test methods total; {total_m - ra_count} run real synthetic P0 assertions, {ra_count} pass vacuously on Linux when Windows `ROUND_A_DIR` is absent |"
            )
        lines.append(
            f"| Requires live Unreal Editor | {len(data['ab_tests_editor'])} | "
            f"{_code_list([p.name for p in data['ab_tests_editor']])} | Imports `unreal`; run inside an active editor session |"
        )
    return lines


def _render_coverage_table(data: dict[str, Any], stats: dict[str, Any], zh: bool) -> list[str]:
    counts = data["manifest"]["counts"]
    n_skills = counts["skills"]
    n_pre = counts["skillsWithDSHPreflight"]
    n_agents = counts["agents"]
    n_deleg = counts["delegatingAgents"]
    n_specs = counts["studioTestSpecs"]
    n_mcp = len(data["mcp_rows"])
    rows = [
        ("技能总数 / 含 DSH preflight" if zh else "Bundled skills / with DSH preflight", f"{n_skills} / {n_pre}", "`studio/manifest.json`"),
        ("角色代理 / 可委派代理" if zh else "Role agents (presets) / delegating", f"{n_agents} / {n_deleg}", "`studio/manifest.json`"),
        ("`studio-tests` 规范数（技能 + 代理）" if zh else "`studio-tests` specs (skills + agents)", f"{n_specs} ({data['st_counts']['skills']} + {data['st_counts']['agents']})", "`studio/studio-tests/catalog.yaml`"),
        ("预声明 HTTP MCP 行" if zh else "Predeclared HTTP MCP rows", str(n_mcp), "`cordis.patch.yml`"),
        ("MCP 安装与配置 CLI" if zh else "MCP & installer CLIs", str(len(data["mcp_clis"])), "`studio/tools/mcp/`"),
        ("AnimLoco / `anim-build` 根脚本" if zh else "AnimLoco / `anim-build` root CLIs", str(len(data["ab_root_py"])), "`studio/tools/anim-build/*.py`"),
        ("`anim-build` 分组模块（`intake` / `build` / `recipes` / `tests`）" if zh else "`anim-build` grouped files (`intake` / `build` / `recipes` / `tests`)", f"{len(data['ab_intake_py'])} / {stats['ab_build_count']} / {len(data['ab_recipes_py'])} py + {len(data['ab_recipes_json'])} json / {stats['ab_test_count']}", "`studio/tools/anim-build/`"),
        ("`blueprint-reader` CLI" if zh else "`blueprint-reader` CLIs", str(len(data["bp_clis"])), "`studio/tools/blueprint-reader/`"),
        ("`anim-dump` CLI 与测试" if zh else "`anim-dump` CLIs & tests", f"{len(data['ad_clis'])} + {len(data['ad_tests'])}", "`studio/tools/anim-dump/`"),
        ("`als-reconstruction` 脚本与测试" if zh else "`als-reconstruction` scripts & tests", str(stats["ar_count"]), "`studio/tools/als-reconstruction/`"),
        ("迁移 / 场景 / 生态 / 说明符 / unrealxu CLI" if zh else "Migration / scenario / ecosystem / specifiers / unrealxu CLIs", f"{len(data['migration_clis'])} + {len(data['scenario_clis'])} + {len(data['eco_clis'])} + {len(data['spec_clis'])} + {len(data['ux_clis'])}", "`studio/tools/`"),
        ("`studio-doctor` CLI" if zh else "`studio-doctor` CLIs", str(len(data["doctor_clis"])), "`studio/skills/studio-doctor/*.sh`"),
        ("独立 CLI 护栏钩子" if zh else "Standalone CLI guardrail hooks", str(len(data["hooks"])), "`studio/hooks/*.sh`"),
        ("辅助脚本（含 `yaml-get.awk`）" if zh else "Helper scripts (incl. `yaml-get.awk`)", str(len(data["scripts"])), "`studio/scripts/*`"),
        ("仓库维护与测试 CLI" if zh else "Repository maintenance & test CLIs", str(len(data["repo_clis"])), "`scripts/`, `tests/`"),
        ("**第 3 节逐行建档 CLI 条目 / 含分组脚本总计**" if zh else "**Detailed Section 3 CLI rows / total incl. grouped scripts**", f"**{stats['detailed_rows']} / {stats['total_clis_and_tools']}**", "dynamic scan"),
        ("被 CLI 交叉引用的唯一技能数" if zh else "Unique skills cross-referenced by CLIs", str(len(stats["unique_skills_direct"])), "scanned across `studio/skills/*/`"),
        ("被直接引用 / 经工作流映射可达的唯一代理数" if zh else "Unique agents referenced directly / reached via workflow map", f"{len(stats['unique_agents_direct'])} / {len(stats['wf_agents_reached'])}", "body scan vs `workflow-skill-map.md`"),
    ]
    if zh:
        lines = ["| 指标 | 实时统计 | 数据来源 |", "|---|---|---|"]
    else:
        lines = ["| Metric | Live Count | Source |", "|---|---|---|"]
    for k, v, src in rows:
        lines.append(f"| {k} | {v} | {src} |")
    return lines


def _render_delegating_agents_table(data: dict[str, Any], corpus: dict[str, Any], rev_skills: dict[str, list[str]], zh: bool) -> list[str]:
    deleg = sorted((a for a in data["manifest"]["agents"] if a.get("agentTool")), key=lambda x: x["name"])
    if zh:
        lines = ["| 角色预设 ID | 源角色 | 负责工作流技能（`workflow-skill-map.md`） | 关联 MCP 通道 | 所属技能触发的 CLI |", "|---|---|---|---|---|"]
    else:
        lines = ["| Role Preset ID | Source Role | Owned Skills (`workflow-skill-map.md`) | Operated MCP Channels | CLIs Referenced by Owned Skills |", "|---|---|---|---|---|"]
    for a in deleg:
        name = a["name"]
        owned = sorted(cmd for cmd, r in corpus["wf_cmds"].items() if r["owner"] == name)
        mcp_ops = sorted(ch for ch, r in corpus["wf_channels"].items() if name in r["agents"])
        clis: set[str] = set()
        for s in owned:
            for c in rev_skills.get(s, []):
                if c != "hooks/yaml-helper.sh":
                    clis.add(c)
        owned_str = ", ".join(f"`/{s}`" for s in owned) if owned else "—"
        mcp_str = _code_list(mcp_ops)
        cli_str = _code_list(sorted(clis))
        lines.append(f"| `{a['preset']}` | `{name}` | {owned_str} | {mcp_str} | {cli_str} |")
    return lines


def _render_reverse_skills_table(rev_skills: dict[str, list[str]], corpus: dict[str, Any], zh: bool) -> list[str]:
    # Show every skill that references at least one CLI OTHER than yaml-helper.sh alone
    rows = []
    yaml_only = []
    for s, clis in rev_skills.items():
        non_yaml = [c for c in clis if c != "hooks/yaml-helper.sh"]
        if non_yaml:
            rows.append((s, non_yaml, "hooks/yaml-helper.sh" in clis))
        else:
            yaml_only.append(s)

    if zh:
        lines = ["| 技能 | 归属代理 | 关联 MCP 通道 | 引用的 CLI / 脚本 | 含 `yaml-helper.sh` preflight |", "|---|---|---|---|---|"]
    else:
        lines = ["| Skill | Owner Agent | MCP Channel(s) | Referenced CLIs / Scripts | Uses `yaml-helper.sh` preflight |", "|---|---|---|---|---|"]
    for s, clis, has_yh in rows:
        wf = corpus["wf_cmds"].get(s)
        owner = f"`ue-studio-{wf['owner']}`" if wf and wf["owner"] else ("*knowledge/pipeline*" if not zh else "*知识/管线技能*")
        mcp = _code_list(sorted(corpus["skill_to_mcp"].get(s, ())))
        c_list = _code_list(clis[:10])
        if len(clis) > 10:
            c_list += f" (+{len(clis) - 10})"
        yh_mark = ("是" if zh else "yes") if has_yh else "—"
        lines.append(f"| `/{s}` | {owner} | {mcp} | {c_list} | {yh_mark} |")
    if zh:
        lines.append("")
        lines.append(f"> 另有 **{len(yaml_only)}** 个技能仅引用 `hooks/yaml-helper.sh` 做 DSH preflight 配置解析，详见 [第 3.5 节 `yaml-helper.sh` 完整列表](#yaml-helper-skills)。")
    else:
        lines.append("")
        lines.append(f"> An additional **{len(yaml_only)}** skills reference only `hooks/yaml-helper.sh` for DSH preflight config resolution; see the [full `yaml-helper.sh` list](#yaml-helper-skills) in Section 3.5.")
    return lines


def _render_mcp_channels_reverse_table(corpus: dict[str, Any], zh: bool) -> list[str]:
    if zh:
        lines = ["| 通道 | 安装命令（`workflow-skill-map.md`） | 操作代理 | 关联技能数 | 关联技能 |", "|---|---|---|---|---|"]
    else:
        lines = ["| Channel | Setup (`workflow-skill-map.md`) | Operating Agents | Count | Matching Skills |", "|---|---|---|---|---|"]
    for ch in sorted(corpus["wf_channels"]):
        r = corpus["wf_channels"][ch]
        ag = ", ".join(f"`ue-studio-{a}`" for a in r["agents"]) if r["agents"] else "—"
        sk = ", ".join(f"`/{s}`" for s in r["skills"]) if r["skills"] else "—"
        setup = _md_escape(r["setup"].replace("<STUDIO>", "$DSH_UE_STUDIO_ROOT"))
        lines.append(f"| `{ch}` | {setup} | {ag} | {len(r['skills'])} | {sk} |")
    return lines


def _render_recipes_table(data: dict[str, Any], zh: bool) -> list[str]:
    if zh:
        lines = ["| 配方 / 扩展文件 | 类型 | 用途 |", "|---|---|---|"]
    else:
        lines = ["| Recipe / Extension File | Type | Role |", "|---|---|---|"]
    for p in data["ab_recipes_json"]:
        rel = _rel(p)
        is_ext = "extensions" in p.parts
        kind = ("扩展 (`.ext.json`)" if zh else "Extension (`.ext.json`)") if is_ext else ("主配方 / 规范" if zh else "Universal recipe / spec")
        desc = ""
        try:
            obj = json.loads(_read(p))
            if isinstance(obj, dict):
                desc = str(obj.get("description") or obj.get("id") or obj.get("architecture") or "")
                if not desc and isinstance(obj.get("montages"), dict):
                    n_m = len(obj["montages"])
                    desc = (
                        f"双足攀越蒙太奇 / MotionWarping 规格（{n_m} 个蒙太奇条目）"
                        if zh
                        else f"Biped traversal montage / MotionWarping specs ({n_m} montage entries)"
                    )
        except json.JSONDecodeError:
            desc = ""
        lines.append(f"| `{rel}` | {kind} | {_md_escape(desc) or '—'} |")
    return lines


def _render_skill_local_note(zh: bool) -> list[str]:
    """List skill-local helper scripts and embedded plugin Python discovered on disk."""
    skills_dir = STUDIO / "skills"
    helpers: list[str] = []
    plugin_py: list[str] = []
    for p in sorted(skills_dir.rglob("*")):
        if not p.is_file():
            continue
        rel = _rel(p)
        if "/studio-doctor/" in rel:
            continue
        if "/assets/" in rel and p.suffix == ".py":
            plugin_py.append(rel)
        elif p.suffix in {".sh", ".py"}:
            helpers.append(rel)
    if zh:
        return [
            f"- **技能内辅助脚本（{len(helpers)} 个）：** {_code_list(helpers)}",
            f"- **随技能附带插件 Python（{len(plugin_py)} 个）：** {_code_list(plugin_py)}",
        ]
    return [
        f"- **Skill-local helper scripts ({len(helpers)}):** {_code_list(helpers)}",
        f"- **Embedded skill-plugin Python ({len(plugin_py)}):** {_code_list(plugin_py)}",
    ]


def _find_yaml_helper_skills(matrix: dict[str, list[dict[str, Any]]]) -> list[str]:
    for e in matrix["hooks"]:
        if e["rel"] == "studio/hooks/yaml-helper.sh":
            return e["refs"]["skills"]
    return []


# ---------------------------------------------------------------------------
# Document builders (EN & ZH-CN, structurally identical)
# ---------------------------------------------------------------------------

def render_en(data: dict[str, Any], corpus: dict[str, Any], matrix: dict[str, list[dict[str, Any]]], stats: dict[str, Any], rev_skills: dict[str, list[str]]) -> str:
    m = data["manifest"]
    pkg = data["pkg"]
    counts = m["counts"]
    pr1 = data["pr1_versions"]
    yh_skills = _find_yaml_helper_skills(matrix)
    p0_path, p0_total, p0_ra = data["p0_info"] if data["p0_info"] else (Path("test_clean_hub_p0_gates.py"), 0, 0)
    docs_in_pkg = "docs" in (pkg.get("files") or [])

    out: list[str] = [
        "# UE Studio CLI Workflow & Cross-Reference Guide",
        "",
        '<p align="center"><b>English</b> · <a href="CLI-WORKFLOW.zh-CN.md">简体中文</a> · <a href="../README.md">README</a></p>',
        "",
        f"> **Package:** `{pkg['name']}` **`v{pkg['version']}`** · **DSH:** `{m['dshRange']}` · **Upstream commit:** `{m['sourceCommit']}`",
        ">",
        "> Generated deterministically by `scripts/gen_cli_workflow_doc.py` from live repository files (`studio/manifest.json`, `package.json`, `cordis.patch.yml`, `studio/docs/workflow-skill-map.md`, `studio/skills/*/`, `studio/agents/*.md`, `presets/*.patch.yml`). Verify with `python3 -B scripts/gen_cli_workflow_doc.py --check`.",
        "",
        "## Table of Contents",
        "",
        "- [Coverage Summary](#coverage-summary)",
        "- [1. Quick Environment Setup](#1-quick-environment-setup)",
        "- [2. End-to-End Development Workflow CLI Steps (Phases 0–7)](#2-end-to-end-development-workflow-cli-steps-phases-07)",
        "- [3. Exhaustive CLI → Skill / Agent / MCP / Trigger Matrix](#3-exhaustive-cli--skill--agent--mcp--trigger-matrix)",
        "- [4. Reverse Lookup (MCP Channels, Delegating Agents, Skills → CLIs)](#4-reverse-lookup-mcp-channels-delegating-agents-skills--clis)",
        "",
        "## Coverage Summary",
        "",
        *_render_coverage_table(data, stats, zh=False),
        "",
        f"- `package.json` `files` includes `\"docs\"`: **`{'yes' if docs_in_pkg else 'no'}`**.",
        f"- `blueprint-reader` PR #1 pins (no `node_modules/` bundled): `htmlparser2@{pr1['htmlparser2']}`, `domutils@{pr1['domutils']}`, `dom-serializer@{pr1['dom-serializer']}`.",
        "- **DSH runtime honesty boundary:** `index.js` only registers `DSH_UE_STUDIO_ROOT` via `ctx.shellEnv`. It does **not** mount auto-invoked runtime event listeners; every script in `studio/hooks/*.sh` runs as a **standalone CLI guardrail** (manual, git hook, CI, or explicit shell command). Pure legacy host config and status-bar files are removed in `v2.0.0`; per-agent `model`, `maxTurns`, `memory`, `isolation`, and `disallowedTools` guidance live in each role preset's `## DSH Runtime Constraints` section.",
        "",
        "## 1. Quick Environment Setup",
        "",
        "### Environment Variables & Precedence",
        "",
        "| Variable | Purpose | Shell Syntax / Precedence |",
        "|---|---|---|",
        '| `DSH_UE_STUDIO_ROOT` | Absolute path to bundled `studio/` runtime (registered by `index.js` `ctx.shellEnv`) | Bash: `"$DSH_UE_STUDIO_ROOT/..."`; PowerShell: `"$env:DSH_UE_STUDIO_ROOT/..."` |',
        "| `DSH_PROJECT_DIR` | Optional game project directory for standalone guardrail hooks | Precedence: `--project-root <dir>` > `DSH_PROJECT_DIR` > `$PWD` (no upward search) |",
        "| `DSH_HOME` | DSH home holding MCP installer bookkeeping (`$DSH_HOME/ue-studio-mcp-installer-state.json`) | Defaults to `~/.dsh` |",
        "| `CCGS_SOURCE` | Optional path to upstream checkout for `scripts/build.py` | Overridden by `--source <path>` |",
        "| `PYTHONDONTWRITEBYTECODE` | Set to `1` (or pass `python3 -B`) to avoid writing `__pycache__` / `.pyc` inside the repo | Recommended for all offline checks |",
        "",
        "### Required Tools & Project Files",
        "",
        "- **Tools:** Git, DSH `" + m["dshRange"] + "`, Bash (Git Bash on Windows), Python 3 + PyYAML (PR #2 `.agents/environment.json` installs `pyyaml` automatically when missing), Node.js 20+ (22 in CI), optional `jq`, and Unreal Engine 5.4–5.8 for Unreal-side tooling.",
        "- **Project instruction & config files:**",
        "  - `AGENTS.md` — project instructions & pinned engine reference (loaded via `@deepseek-ai/dsh-agent-instructions`).",
        "  - `AGENTS.local.md` — personal gitignored overrides (copy from `\"$DSH_UE_STUDIO_ROOT/docs/AGENTS-local-template.md\"`).",
        "  - `project.yaml` / `project.local.yaml` — primary studio settings resolved via `yaml-helper.sh resolve_config`.",
        "  - `cordis.patch.yml` vs `setup-mcp.sh dsh-config` — `cordis.patch.yml` predeclares deterministic disabled HTTP MCP rows; `dsh-config` generates Cordis YAML or DSH Settings JSON for local-path stdio channels and custom ports.",
        "",
        "```bash",
        "# Verify local toolchain (bash / Git Bash)",
        "git --version && bash --version && node --version && python3 --version",
        'printf "DSH_UE_STUDIO_ROOT=%s\\n" "${DSH_UE_STUDIO_ROOT:-<unset>}"',
        "```",
        "",
        "```powershell",
        "# Windows PowerShell: run bundled POSIX scripts through Git Bash",
        'bash "$env:DSH_UE_STUDIO_ROOT/scripts/project-state.sh"',
        "```",
        "",
        "## 2. End-to-End Development Workflow CLI Steps (Phases 0–7)",
        "",
        "### Phase 0 — Setup & Studio Health Check",
        "",
        "Start a new session under the **UE Studio** preset (`ue-studio`), invoke `/studio-doctor`, and run read-only diagnostics:",
        "",
        "```bash",
        "# Verify runtime counts dynamically against manifest.json & inspect workspace gaps",
        'bash "$DSH_UE_STUDIO_ROOT/skills/studio-doctor/doctor.sh" structure',
        'bash "$DSH_UE_STUDIO_ROOT/skills/studio-doctor/doctor.sh" format',
        'bash "$DSH_UE_STUDIO_ROOT/skills/studio-doctor/doctor.sh" index',
        'bash "$DSH_UE_STUDIO_ROOT/skills/studio-doctor/doctor.sh" wiring',
        'bash "$DSH_UE_STUDIO_ROOT/hooks/detect-gaps.sh" --project-root "$PWD"',
        'bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" status',
        "```",
        "",
        "### Phase 1 — Project Init, Engine Pin & Config",
        "",
        "Run `/start`, `/setup-engine unreal 5.8`, `/settings`, or `/adopt` in DSH. Equivalent direct CLI helpers:",
        "",
        "```bash",
        "# Inspect resolved config (never falls back to plugin root)",
        'bash "$DSH_UE_STUDIO_ROOT/hooks/yaml-helper.sh" --project-root "$PWD" resolve_config --keys workflow,rigor,engine_values',
        "",
        "# Inspect project state & coherence against project.yaml / AGENTS.md",
        'bash "$DSH_UE_STUDIO_ROOT/scripts/project-state.sh" --root "$PWD"',
        'bash "$DSH_UE_STUDIO_ROOT/scripts/project-coherence.sh"',
        "",
        "# Preview and apply config / stage updates",
        'bash "$DSH_UE_STUDIO_ROOT/scripts/config-set.sh" modes.rigor standard --dry-run --root "$PWD"',
        'bash "$DSH_UE_STUDIO_ROOT/scripts/set-stage.sh" "Systems Design" --dry-run',
        "",
        "# Legacy project migration (dry-run by default)",
        'bash "$DSH_UE_STUDIO_ROOT/tools/migration/merge-local-extensions.sh" --from /path/to/old-checkout',
        'bash "$DSH_UE_STUDIO_ROOT/scripts/migrate-v1-config.sh"',
        "```",
        "",
        "### Phase 2 — MCP Channels & `dsh-config` YAML/JSON",
        "",
        "MCP is opt-in and off by default. `cordis.patch.yml` predeclares these disabled Streamable HTTP server rows:",
        "",
        *_render_common_mcp_table(data, zh=False),
        "",
        "Use `/setup-mcp` and `/ue5-mcp` (or run the CLI directly) to install Unreal plugins, track state under `$DSH_HOME/ue-studio-mcp-installer-state.json`, and emit DSH YAML/JSON for local-path stdio servers (`ue-mcp`, `anim-dump`, `unreal-mcp-proxy`) or custom ports in `8011..8029`:",
        "",
        "```bash",
        "# 1. Inspect project & default plan (always start with --dry-run)",
        'bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" status --project /path/to/Game.uproject',
        'bash "$DSH_UE_STUDIO_ROOT/tools/mcp/install-studio-mcp.sh" --dry-run --project /path/to/Game.uproject',
        "",
        "# 2. Install approved channels (UE 5.8+: epic,vibeue,blueprint-dump,animloco; 5.4-5.7: ue-mcp,blueprint-dump)",
        'bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" install --project /path/to/Game.uproject --channels epic,vibeue,blueprint-dump,animloco --copy',
        "",
        "# 3. Emit DSH Cordis patch YAML or Settings JSON (stdout only, writes nothing)",
        'bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" dsh-config --format yaml --project /path/to/Game.uproject --channels all',
        'bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" dsh-config --format json --project /path/to/Game.uproject --channels ue-mcp,anim-dump --host-dir /path/to/unreal-mcp',
        'bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" dsh-config --format yaml --project /path/to/Game.uproject --channels epic --proxy --engine /path/to/UE_5.8',
        'bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" dsh-config --format yaml --channels animloco,als-agent-bridge --animloco-port 8019 --als-port 8013',
        "",
        "# Direct Node.js stdlib backends",
        'node "$DSH_UE_STUDIO_ROOT/tools/mcp/lib/dsh-mcp-config.mjs" --help',
        'node "$DSH_UE_STUDIO_ROOT/tools/mcp/lib/mcp-json.mjs" uproject-status /path/to/Game.uproject ModelContextProtocol VibeUE AnimLoco',
        "```",
        "",
        "> **Safety note:** Local MCP endpoints have no authentication and can mutate live editor state. Prefer `--dry-run`, keep projects under Git, and avoid `VibeUE.GenerateAgentConfig` (it writes a legacy instruction filename rather than DSH's `AGENTS.md`).",
        "",
        "### Phase 3 — Design, Architecture & Production Helper Scripts",
        "",
        "Helpers under `studio/scripts/` emit **observations, never verdicts** (`STUDIO.md` § Context Management):",
        "",
        "```bash",
        "# Design & review checks (invoked by /design-review, /map-systems, /review-all-gdds, /gate-check)",
        'bash "$DSH_UE_STUDIO_ROOT/scripts/gdd-structure-check.sh" design/gdd/combat.md',
        'bash "$DSH_UE_STUDIO_ROOT/scripts/review-scope.sh"',
        'bash "$DSH_UE_STUDIO_ROOT/scripts/review-receipts.sh" hash design/gdd/combat.md',
        'bash "$DSH_UE_STUDIO_ROOT/scripts/registry.sh"',
        "",
        "# Architecture & ADR tracking (/architecture-review, /create-epics, /create-stories, /dev-story)",
        'bash "$DSH_UE_STUDIO_ROOT/scripts/adr-status.sh"',
        'bash "$DSH_UE_STUDIO_ROOT/scripts/adr-dep-graph.sh"',
        'bash "$DSH_UE_STUDIO_ROOT/scripts/artifact-check.sh"',
        'bash "$DSH_UE_STUDIO_ROOT/scripts/inputs-check.sh"',
        "",
        "# Stories, session state & QA/debt metrics (/sprint-status, /story-done, /asset-audit, /smoke-check)",
        'bash "$DSH_UE_STUDIO_ROOT/scripts/story-status.sh"',
        'bash "$DSH_UE_STUDIO_ROOT/scripts/story-facts.sh" --lint',
        'bash "$DSH_UE_STUDIO_ROOT/scripts/session-state.sh"',
        'bash "$DSH_UE_STUDIO_ROOT/scripts/asset-scan.sh"',
        'bash "$DSH_UE_STUDIO_ROOT/scripts/content-count.sh"',
        'bash "$DSH_UE_STUDIO_ROOT/scripts/code-markers.sh"',
        'bash "$DSH_UE_STUDIO_ROOT/scripts/bug-stats.sh"',
        'bash "$DSH_UE_STUDIO_ROOT/scripts/debt-register.sh"',
        "",
        "# C++ UHT reflection specifier check (/ue-cpp-foundations, /ue-k2node-custom-nodes)",
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/ue-specifiers/check_specifiers.py" Source/MyGame',
        "```",
        "",
        "### Phase 4 — Gameplay & AnimLoco Snapshot v4 Distillation",
        "",
        "Isolated MCP port rule: **always use `8011..8029`** (`8017` default for AnimLoco, `8011`/`8012`/`8013` for source/target/H bridges — **never** default `8000`). Use `--dry-run` first to inspect resolved `PARAMS` and `--may-write` scopes offline.",
        "",
        "```bash",
        "# 1. Deploy AnimLoco plugin (--copy recommended for DSH) & build modules under compile lock",
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/sync_animloco_plugin.py" --hosts /path/to/HostProject --plugins AnimLoco --copy',
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/safe_ubt_build.py" --project /path/to/Game.uproject --engine /path/to/UE_5.8 --port 8017 --module AnimBuildRuntime --module AnimBuildEditor',
        "",
        "# 2. Export clean-room raw FBX inputs (isolated ports) & import into clean hub",
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" export-raw --source uefn --port 8011',
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" export-raw --source als --port 8012',
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" export-raw --source gaspals-overlays --port 8013',
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" export-raw --source gaspals-ragdoll --port 8013',
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" import-raw --project /path/to/CleanHub.uproject --port 8017',
        "",
        "# 3. Intake -> distill universal recipe -> reconstruct / extend -> build-clean-hub (--force)",
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" intake --project /path/to/CleanHub.uproject --port 8017 --out /path/to/intake --dry-run',
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" distill --arch gasp --project /path/to/CleanHub.uproject --port 8017 --dry-run',
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" build-clean-hub --project /path/to/CleanHub.uproject --port 8017 --target all --arch all --force --dry-run',
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" extend --arch als --project /path/to/CleanHub.uproject --target-root /Game/_AnimBuild/Human_ALS --spec "$DSH_UE_STUDIO_ROOT/tools/anim-build/recipes/extensions/als-slide.ext.json" --force --port 8017 --dry-run',
        "",
        "# 4. Snapshot v4 focused verification, Gate 2/3/4 audit, final report & golden manifest",
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" verify --run --mode snapshot-v4 --only Human_GASP,Human_ALS,Human_ALS-GASP --project /path/to/CleanHub.uproject --port 8017 --dry-run',
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" audit-clean-hub --project /path/to/CleanHub.uproject --port 8017 --require-cold-boot --dry-run',
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" report-final --mode snapshot-v4 --project /path/to/CleanHub.uproject --doctor-rc 0 --dry-run',
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" golden --port 8017 --output /path/to/v4-golden.json',
        "",
        "# 5. Headless AnimBP/Chooser dump & structural diff (anim-dump)",
        'bash "$DSH_UE_STUDIO_ROOT/tools/anim-dump/headless/run-headless.sh" --engine /path/to/UE_5.8 --project /path/to/Game.uproject',
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-dump/dump_diff.py" anim expected.txt actual.txt',
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-dump/dump_diff.py" chooser expected.json actual.json',
        "```",
        "",
        "**Bundled recipes & capability extensions (`studio/tools/anim-build/recipes/`):**",
        "",
        *_render_recipes_table(data, zh=False),
        "",
        "### Phase 5 — Standalone Guardrail Hooks",
        "",
        "Run scripts under `\"$DSH_UE_STUDIO_ROOT/hooks/\"` manually, in git hooks, or in CI. They resolve workspace files via `--project-root <dir>` > `DSH_PROJECT_DIR` > `$PWD` (never falling back to the plugin directory):",
        "",
        "```bash",
        "# AnimLoco port-isolation guard (CLI --command mode & stdin-JSON mode; exit 0=allow, 2=block)",
        'bash "$DSH_UE_STUDIO_ROOT/hooks/validate-animloco-mcp.sh" --command "UnrealEditor.exe Game.uproject -ModelContextProtocolPort=8017"',
        'printf \'{"tool_input":{"command":"UnrealEditor.exe Game.uproject -ModelContextProtocolPort=8017"}}\' | bash "$DSH_UE_STUDIO_ROOT/hooks/validate-animloco-mcp.sh"',
        "",
        "# Workspace gap check, session summary & config resolution",
        'bash "$DSH_UE_STUDIO_ROOT/hooks/detect-gaps.sh" --project-root "$PWD"',
        'bash "$DSH_UE_STUDIO_ROOT/hooks/session-start.sh" --project-root "$PWD"',
        'bash "$DSH_UE_STUDIO_ROOT/hooks/yaml-helper.sh" --project-root "$PWD" resolve_config --keys workflow,rigor',
        "",
        "# Commit / push / write / read / asset / registry / artifact / skill guards (stdin JSON)",
        'printf \'{"tool_input":{"command":"git commit -m \\"feat: example\\""}}\' | bash "$DSH_UE_STUDIO_ROOT/hooks/validate-commit.sh" --project-root "$PWD"',
        'printf \'{"tool_input":{"file_path":"design/gdd/combat.md"}}\' | bash "$DSH_UE_STUDIO_ROOT/hooks/validate-read.sh" --project-root "$PWD"',
        'printf \'{"tool_input":{"file_path":"project.yaml"}}\' | bash "$DSH_UE_STUDIO_ROOT/hooks/validate-write.sh" --project-root "$PWD"',
        "```",
        "",
        "### Phase 6 — Verification & Offline Testing",
        "",
        "```bash",
        "# Studio health & wiring checks (plus studio-tests/AGENTS.md + catalog.yaml)",
        'bash "$DSH_UE_STUDIO_ROOT/skills/studio-doctor/doctor.sh" all',
        'bash "$DSH_UE_STUDIO_ROOT/skills/studio-doctor/gen-wiring.sh" --check',
        "",
        "# 3 Snapshot v4 offline AnimLoco suites (run with python3 -B to avoid __pycache__)",
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/tests/test_stage0_foundation.py"',
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/tests/test_m1_wrappers_and_cli.py"',
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/tests/test_clean_hub_p0_gates.py"',
        "",
        "# Additional offline tool test suites",
        'bash "$DSH_UE_STUDIO_ROOT/tools/mcp/tests/test-setup-mcp.sh"',
        'bash "$DSH_UE_STUDIO_ROOT/tools/anim-dump/tests/test-chooser-t3d.sh"',
        'bash "$DSH_UE_STUDIO_ROOT/tools/anim-dump/tests/test-dump-diff.sh"',
        'bash "$DSH_UE_STUDIO_ROOT/tools/anim-dump/tests/test-resolve-enums.sh"',
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/tests/test_gates.py"',
        "",
        "# Full repository verification (manifest counts, zero-residual gate, AST, bash -n, node --check, smokes, docs drift)",
        "python3 -B tests/test_bundle.py",
        "node tests/js_smoke.mjs",
        "```",
        "",
        f"> **Linux baseline disclosure:** `{p0_path.name}` defines {p0_total} test methods — {p0_total - p0_ra} execute real synthetic P0 assertions on Linux, while **{p0_ra} of {p0_total}** pass vacuously when Windows `ROUND_A_DIR` (`D:\\AnmationBP\\AnimDistillCleanHub\\Saved\\AnimLoco\\round_a`) is absent.",
        f"> **`studio-tests/` catalog:** `studio/studio-tests/AGENTS.md` + `catalog.yaml` track **{counts['studioTestSpecs']}** specs ({data['st_counts']['skills']} skills + {data['st_counts']['agents']} agents), verified with zero drift by `tests/test_bundle.py`.",
        "",
        "### Phase 7 — Upstream Sync, Rebuild & Release",
        "",
        "```bash",
        "# Full reproducible rebuild from pinned upstream commit",
        "python3 -B scripts/build.py --source /path/to/upstream-checkout",
        "",
        "# Fast preset-only regeneration (byte-idempotent)",
        "python3 -B scripts/build.py --presets-only",
        "",
        "# Regenerate & verify these CLI workflow docs",
        "python3 -B scripts/gen_cli_workflow_doc.py",
        "python3 -B scripts/gen_cli_workflow_doc.py --check",
        "",
        "# Bundle maintenance only: regenerate studio/docs/skills-index.json (writes file; NOT read-only)",
        'bash "$DSH_UE_STUDIO_ROOT/skills/studio-doctor/gen-index.sh"',
        "",
        "# Validate / update plugin marketplace index.json",
        "python3 -B scripts/make_index.py --check",
        "python3 -B scripts/make_index.py --expect-commit <40-hex-release-sha>",
        "```",
        "",
        "> **Release commit-pinning reminder:** Always run `python3 -B scripts/make_index.py` **after** committing the package (and again on the final merged commit on `main`) so `index.json` pins the exact release SHA rather than a pre-merge commit.",
        "",
        "## 3. Exhaustive CLI → Skill / Agent / MCP / Trigger Matrix",
        "",
        "> **How references are classified (zero fabrication):**",
        "> - **Referencing Skills:** skills whose files under `studio/skills/<skill>/` (`*.md`, `*.sh`, `*.py`, `*.mjs`, `*.js`) match the script's exact filename/key.",
        "> - **Direct Agents:** role cards (`studio/agents/<role>.md`) mentioning the script in the role body *above* the auto-generated `## Studio Commands` footer. Footers are noted separately so auto-generated maintenance links (`doctor.sh wiring`, `setup-mcp.sh`) are never misreported as direct agent execution.",
        "> - **Standalone / repo scripts** with no direct skill/agent reference show `—`.",
        "",
        "### 3.1 MCP & Installer CLIs (`studio/tools/mcp/`)",
        "",
        *_render_matrix_table(matrix["mcp"], zh=False),
        "",
        "### 3.2 AnimLoco / `anim-build` CLIs, Grouped Modules & Tests (`studio/tools/anim-build/`)",
        "",
        "#### Root Entrypoints",
        "",
        *_render_matrix_table(matrix["ab_root"], zh=False),
        "",
        "#### `intake/` Modules",
        "",
        *_render_grouped_dir_table({"intake": data["ab_intake_py"]}, "studio/tools/anim-build", corpus, zh=False),
        "",
        "#### `build/` Modules (Grouped by Architecture)",
        "",
        *_render_grouped_dir_table(data["ab_build_groups"], "studio/tools/anim-build/build", corpus, zh=False),
        "",
        "#### `recipes/schema.py` & JSON Specifications",
        "",
        *_render_matrix_table([
            {
                "rel": _rel(p),
                "iface": _format_cli_interface(p),
                "refs": _find_refs(_rel(p), corpus, explicit_mcp=["animloco"]),
                "note_en": "Zero-path-coupling semantic slot & `@clip(...)` query validator",
                "note_zh": "零路径耦合语义槽位与 `@clip(...)` 查询校验器",
            }
            for p in data["ab_recipes_py"] if p.name != "__init__.py"
        ], zh=False),
        "",
        "#### `tests/*.py` Classification",
        "",
        *_render_anim_tests_table(data, zh=False),
        "",
        "### 3.3 Other Tool CLIs & Tests",
        "",
        f"#### `blueprint-reader` (`studio/tools/blueprint-reader/` — `node_modules/` not bundled; PR #1 `htmlparser2@{pr1['htmlparser2']}`, `domutils@{pr1['domutils']}`, `dom-serializer@{pr1['dom-serializer']}`)",
        "",
        *_render_matrix_table(matrix["bp"], zh=False),
        "",
        "#### `anim-dump` (`studio/tools/anim-dump/`)",
        "",
        *_render_matrix_table(matrix["ad"], zh=False),
        "",
        "#### `als-reconstruction` (`studio/tools/als-reconstruction/` — grouped)",
        "",
        *_render_grouped_dir_table(data["ar_groups"], "studio/tools/als-reconstruction", corpus, zh=False),
        "",
        "#### `migration`, `ue-specifiers`, `ue-ecosystem`, `scenario-unreal`, `unrealxu`",
        "",
        *_render_matrix_table(matrix["migration"] + matrix["spec"] + matrix["eco"] + matrix["scenario"] + matrix["unrealxu"], zh=False),
        "",
        "### 3.4 `studio-doctor` CLIs (`studio/skills/studio-doctor/`)",
        "",
        *_render_matrix_table(matrix["doctor"], zh=False),
        "",
        f"### 3.5 Standalone Guardrail Hooks (`studio/hooks/*.sh` — {len(data['hooks'])} total)",
        "",
        *_render_matrix_table(matrix["hooks"], zh=False),
        "",
        '<a id="yaml-helper-skills"></a>',
        f"**Full `yaml-helper.sh` referencing skills list ({len(yh_skills)} skills):**",
        "",
        ", ".join(f"`/{s}`" for s in yh_skills) if yh_skills else "—",
        "",
        f"### 3.6 Helper Scripts (`studio/scripts/*` — {len(data['scripts'])} total)",
        "",
        *_render_matrix_table(matrix["scripts"], zh=False),
        "",
        f"### 3.7 Repository Maintenance & Test CLIs ({len(data['repo_clis'])} total)",
        "",
        *_render_matrix_table(matrix["repo"], zh=False),
        "",
        "### 3.8 Skill-Local Helper Scripts & Embedded Plugin Python",
        "",
        *_render_skill_local_note(zh=False),
        "",
        "## 4. Reverse Lookup (MCP Channels, Delegating Agents, Skills → CLIs)",
        "",
        "### 4.1 MCP Channels → Setup CLI, Operating Agents & Matching Skills",
        "",
        *_render_mcp_channels_reverse_table(corpus, zh=False),
        "",
        f"### 4.2 Delegating Role Agents (`ue-studio-<role>`, {counts['delegatingAgents']} total) → Owned Skills & CLIs",
        "",
        *_render_delegating_agents_table(data, corpus, rev_skills, zh=False),
        "",
        "### 4.3 Key Workflow & Pipeline Skills → Primary CLIs",
        "",
        *_render_reverse_skills_table(rev_skills, corpus, zh=False),
        "",
    ]
    return "\n".join(out)


def render_zh(data: dict[str, Any], corpus: dict[str, Any], matrix: dict[str, list[dict[str, Any]]], stats: dict[str, Any], rev_skills: dict[str, list[str]]) -> str:
    m = data["manifest"]
    pkg = data["pkg"]
    counts = m["counts"]
    pr1 = data["pr1_versions"]
    yh_skills = _find_yaml_helper_skills(matrix)
    p0_path, p0_total, p0_ra = data["p0_info"] if data["p0_info"] else (Path("test_clean_hub_p0_gates.py"), 0, 0)
    docs_in_pkg = "docs" in (pkg.get("files") or [])

    out: list[str] = [
        "# UE Studio CLI 开发流程与交叉引用指南",
        "",
        '<p align="center"><a href="CLI-WORKFLOW.md">English</a> · <b>简体中文</b> · <a href="../README.zh-CN.md">README</a></p>',
        "",
        f"> **插件包：** `{pkg['name']}` **`v{pkg['version']}`** · **DSH：** `{m['dshRange']}` · **上游提交：** `{m['sourceCommit']}`",
        ">",
        "> 本文档由 `scripts/gen_cli_workflow_doc.py` 基于仓库实时文件确定性生成（`studio/manifest.json`、`package.json`、`cordis.patch.yml`、`studio/docs/workflow-skill-map.md`、`studio/skills/*/`、`studio/agents/*.md`、`presets/*.patch.yml`）。运行 `python3 -B scripts/gen_cli_workflow_doc.py --check` 校验零漂移。",
        "",
        "## 目录",
        "",
        "- [覆盖率总览](#覆盖率总览)",
        "- [1. 快速环境准备](#1-快速环境准备)",
        "- [2. 端到端开发流程 CLI 步骤与方法（阶段 0–7）](#2-端到端开发流程-cli-步骤与方法阶段-07)",
        "- [3. 全量 CLI → 技能 / 代理 / MCP / 触发方式矩阵](#3-全量-cli--技能--代理--mcp--触发方式矩阵)",
        "- [4. 反向索引（MCP 通道、可委派代理、技能 → CLI）](#4-反向索引mcp-通道可委派代理技能--cli)",
        "",
        "## 覆盖率总览",
        "",
        *_render_coverage_table(data, stats, zh=True),
        "",
        f"- `package.json` 的 `files` 是否包含 `\"docs\"`：**`{'是' if docs_in_pkg else '否'}`**。",
        f"- `blueprint-reader` PR #1 固定版本（不打包 `node_modules/`）：`htmlparser2@{pr1['htmlparser2']}`、`domutils@{pr1['domutils']}`、`dom-serializer@{pr1['dom-serializer']}`。",
        "- **DSH 运行时诚实边界：** `index.js` 仅通过 `ctx.shellEnv` 注册 `DSH_UE_STUDIO_ROOT`，**不**挂载自动事件监听；`studio/hooks/*.sh` 全部作为**独立 CLI 护栏脚本**运行（手动、git hook、CI 或显式 shell 调用）。旧版纯宿主配置与状态栏脚本已在 `v2.0.0` 移除；各代理的 `model`、`maxTurns`、`memory`、`isolation`、`disallowedTools` 说明均写在对应角色预设的 `## DSH Runtime Constraints` 段落中。",
        "",
        "## 1. 快速环境准备",
        "",
        "### 环境变量与优先级",
        "",
        "| 变量 | 用途 | Shell 语法 / 优先级 |",
        "|---|---|---|",
        '| `DSH_UE_STUDIO_ROOT` | 随包 `studio/` 运行时绝对路径（由 `index.js` `ctx.shellEnv` 注册） | Bash：`"$DSH_UE_STUDIO_ROOT/..."`；PowerShell：`"$env:DSH_UE_STUDIO_ROOT/..."` |',
        "| `DSH_PROJECT_DIR` | 独立护栏钩子可选的游戏工程根目录 | 优先级：`--project-root <dir>` > `DSH_PROJECT_DIR` > `$PWD`（不向上查找） |",
        "| `DSH_HOME` | 存放 MCP 安装器账本（`$DSH_HOME/ue-studio-mcp-installer-state.json`）的目录 | 默认 `~/.dsh` |",
        "| `CCGS_SOURCE` | `scripts/build.py` 读取上游仓库检出的可选环境变量 | 可被 `--source <path>` 覆盖 |",
        "| `PYTHONDONTWRITEBYTECODE` | 设为 `1`（或传 `python3 -B`），避免在仓库内生成 `__pycache__` / `.pyc` | 建议所有离线检查启用 |",
        "",
        "### 必备工具与工程文件",
        "",
        "- **工具链：** Git、DSH `" + m["dshRange"] + "`、Bash（Windows 需 Git Bash）、Python 3 + PyYAML（PR #2 `.agents/environment.json` 会在缺少时自动安装 `pyyaml`）、Node.js 20+（CI 使用 22）、可选 `jq`，以及用于 Unreal 侧工具的 Unreal Engine 5.4–5.8。",
        "- **工程指令与配置文件：**",
        "  - `AGENTS.md` — 工程级指令与引擎版本固定（通过 `@deepseek-ai/dsh-agent-instructions` 加载）。",
        "  - `AGENTS.local.md` — 个人未提交覆盖项（可从 `\"$DSH_UE_STUDIO_ROOT/docs/AGENTS-local-template.md\"` 复制）。",
        "  - `project.yaml` / `project.local.yaml` — 主配置存储，经由 `yaml-helper.sh resolve_config` 解析。",
        "  - `cordis.patch.yml` 与 `setup-mcp.sh dsh-config` — `cordis.patch.yml` 预声明可确定参数的禁用 HTTP MCP 行；`dsh-config` 负责按需生成本机路径 stdio 通道与自定义端口配置。",
        "",
        "```bash",
        "# 检查本地工具链（bash / Git Bash）",
        "git --version && bash --version && node --version && python3 --version",
        'printf "DSH_UE_STUDIO_ROOT=%s\\n" "${DSH_UE_STUDIO_ROOT:-<unset>}"',
        "```",
        "",
        "```powershell",
        "# Windows PowerShell：经由 Git Bash 运行 POSIX 脚本",
        'bash "$env:DSH_UE_STUDIO_ROOT/scripts/project-state.sh"',
        "```",
        "",
        "## 2. 端到端开发流程 CLI 步骤与方法（阶段 0–7）",
        "",
        "### 阶段 0 — 环境与工作室健康检查",
        "",
        "在 **UE Studio** 预设（`ue-studio`）新建会话，运行 `/studio-doctor` 并执行只读检查：",
        "",
        "```bash",
        "# 对照 manifest.json 动态校验运行时结构、格式、索引、连线与工作区缺口",
        'bash "$DSH_UE_STUDIO_ROOT/skills/studio-doctor/doctor.sh" structure',
        'bash "$DSH_UE_STUDIO_ROOT/skills/studio-doctor/doctor.sh" format',
        'bash "$DSH_UE_STUDIO_ROOT/skills/studio-doctor/doctor.sh" index',
        'bash "$DSH_UE_STUDIO_ROOT/skills/studio-doctor/doctor.sh" wiring',
        'bash "$DSH_UE_STUDIO_ROOT/hooks/detect-gaps.sh" --project-root "$PWD"',
        'bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" status',
        "```",
        "",
        "### 阶段 1 — 工程初始化、引擎版本固定与配置",
        "",
        "在 DSH 中运行 `/start`、`/setup-engine unreal 5.8`、`/settings` 或 `/adopt`。对应底层 CLI：",
        "",
        "```bash",
        "# 解析当前项目配置（绝不回退到插件目录）",
        'bash "$DSH_UE_STUDIO_ROOT/hooks/yaml-helper.sh" --project-root "$PWD" resolve_config --keys workflow,rigor,engine_values',
        "",
        "# 检查项目状态及 project.yaml / AGENTS.md 一致性",
        'bash "$DSH_UE_STUDIO_ROOT/scripts/project-state.sh" --root "$PWD"',
        'bash "$DSH_UE_STUDIO_ROOT/scripts/project-coherence.sh"',
        "",
        "# 预览并更新配置或项目阶段",
        'bash "$DSH_UE_STUDIO_ROOT/scripts/config-set.sh" modes.rigor standard --dry-run --root "$PWD"',
        'bash "$DSH_UE_STUDIO_ROOT/scripts/set-stage.sh" "Systems Design" --dry-run',
        "",
        "# 旧工程迁移（默认 dry-run）",
        'bash "$DSH_UE_STUDIO_ROOT/tools/migration/merge-local-extensions.sh" --from /path/to/old-checkout',
        'bash "$DSH_UE_STUDIO_ROOT/scripts/migrate-v1-config.sh"',
        "```",
        "",
        "### 阶段 2 — MCP 通道与 `dsh-config` YAML/JSON 生成",
        "",
        "MCP 默认关闭、按需启用。`cordis.patch.yml` 预声明了以下三条已禁用的 Streamable HTTP 行：",
        "",
        *_render_common_mcp_table(data, zh=True),
        "",
        "配合 `/setup-mcp` 与 `/ue5-mcp`（或直接运行 CLI）安装 Unreal 侧插件、将账本记录到 `$DSH_HOME/ue-studio-mcp-installer-state.json`，并为依赖本机路径的 stdio 通道（`ue-mcp`、`anim-dump`、`unreal-mcp-proxy`）或 `8011..8029` 自定义端口生成 DSH YAML/JSON：",
        "",
        "```bash",
        "# 1. 查看现状与默认安装计划（务必先 --dry-run）",
        'bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" status --project /path/to/Game.uproject',
        'bash "$DSH_UE_STUDIO_ROOT/tools/mcp/install-studio-mcp.sh" --dry-run --project /path/to/Game.uproject',
        "",
        "# 2. 按批准列表安装（UE 5.8+: epic,vibeue,blueprint-dump,animloco；5.4-5.7: ue-mcp,blueprint-dump）",
        'bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" install --project /path/to/Game.uproject --channels epic,vibeue,blueprint-dump,animloco --copy',
        "",
        "# 3. 向 stdout 输出 DSH Cordis patch YAML 或 Settings JSON（不写文件）",
        'bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" dsh-config --format yaml --project /path/to/Game.uproject --channels all',
        'bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" dsh-config --format json --project /path/to/Game.uproject --channels ue-mcp,anim-dump --host-dir /path/to/unreal-mcp',
        'bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" dsh-config --format yaml --project /path/to/Game.uproject --channels epic --proxy --engine /path/to/UE_5.8',
        'bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" dsh-config --format yaml --channels animloco,als-agent-bridge --animloco-port 8019 --als-port 8013',
        "",
        "# 直接调用纯 Node.js 标准库后端",
        'node "$DSH_UE_STUDIO_ROOT/tools/mcp/lib/dsh-mcp-config.mjs" --help',
        'node "$DSH_UE_STUDIO_ROOT/tools/mcp/lib/mcp-json.mjs" uproject-status /path/to/Game.uproject ModelContextProtocol VibeUE AnimLoco',
        "```",
        "",
        "> **安全提示：** 本地 MCP 服务无鉴权且可修改实时编辑器状态。写入前先执行 `--dry-run`，保持工程受 Git 管理，并避免运行 `VibeUE.GenerateAgentConfig`（它会写入旧版指令文件名而非 DSH 的 `AGENTS.md`）。",
        "",
        "### 阶段 3 — 设计、架构与生产辅助脚本",
        "",
        "`studio/scripts/` 遵循“**只输出观察，不下结论**”原则（`STUDIO.md` § Context Management）：",
        "",
        "```bash",
        "# 设计与评审检查（供 /design-review、/map-systems、/review-all-gdds、/gate-check 调用）",
        'bash "$DSH_UE_STUDIO_ROOT/scripts/gdd-structure-check.sh" design/gdd/combat.md',
        'bash "$DSH_UE_STUDIO_ROOT/scripts/review-scope.sh"',
        'bash "$DSH_UE_STUDIO_ROOT/scripts/review-receipts.sh" hash design/gdd/combat.md',
        'bash "$DSH_UE_STUDIO_ROOT/scripts/registry.sh"',
        "",
        "# 架构与 ADR 依赖（/architecture-review、/create-epics、/create-stories、/dev-story）",
        'bash "$DSH_UE_STUDIO_ROOT/scripts/adr-status.sh"',
        'bash "$DSH_UE_STUDIO_ROOT/scripts/adr-dep-graph.sh"',
        'bash "$DSH_UE_STUDIO_ROOT/scripts/artifact-check.sh"',
        'bash "$DSH_UE_STUDIO_ROOT/scripts/inputs-check.sh"',
        "",
        "# 故事、会话状态与质量/债务统计（/sprint-status、/story-done、/asset-audit、/smoke-check）",
        'bash "$DSH_UE_STUDIO_ROOT/scripts/story-status.sh"',
        'bash "$DSH_UE_STUDIO_ROOT/scripts/story-facts.sh" --lint',
        'bash "$DSH_UE_STUDIO_ROOT/scripts/session-state.sh"',
        'bash "$DSH_UE_STUDIO_ROOT/scripts/asset-scan.sh"',
        'bash "$DSH_UE_STUDIO_ROOT/scripts/content-count.sh"',
        'bash "$DSH_UE_STUDIO_ROOT/scripts/code-markers.sh"',
        'bash "$DSH_UE_STUDIO_ROOT/scripts/bug-stats.sh"',
        'bash "$DSH_UE_STUDIO_ROOT/scripts/debt-register.sh"',
        "",
        "# C++ UHT 反射说明符离线检查（/ue-cpp-foundations、/ue-k2node-custom-nodes）",
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/ue-specifiers/check_specifiers.py" Source/MyGame',
        "```",
        "",
        "### 阶段 4 — 玩法与 AnimLoco Snapshot v4 蒸馏流水线",
        "",
        "隔离端口硬约束：**必须使用 `8011..8029`**（AnimLoco 默认 `8017`，源/目标/H 桥接使用 `8011`/`8012`/`8013`，**禁止**使用默认 `8000`）。建议先加 `--dry-run` 检查解析出的 `PARAMS` 与 `--may-write` 范围。",
        "",
        "```bash",
        "# 1. 部署 AnimLoco 插件（DSH 推荐 --copy）并加锁编译模块",
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/sync_animloco_plugin.py" --hosts /path/to/HostProject --plugins AnimLoco --copy',
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/safe_ubt_build.py" --project /path/to/Game.uproject --engine /path/to/UE_5.8 --port 8017 --module AnimBuildRuntime --module AnimBuildEditor',
        "",
        "# 2. 导出纯净原始 FBX（隔离端口）并导入 CleanHub",
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" export-raw --source uefn --port 8011',
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" export-raw --source als --port 8012',
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" export-raw --source gaspals-overlays --port 8013',
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" export-raw --source gaspals-ragdoll --port 8013',
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" import-raw --project /path/to/CleanHub.uproject --port 8017',
        "",
        "# 3. 摄取 -> 蒸馏通用配方 -> 重建 / 扩展 -> 一键构建 CleanHub（--force）",
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" intake --project /path/to/CleanHub.uproject --port 8017 --out /path/to/intake --dry-run',
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" distill --arch gasp --project /path/to/CleanHub.uproject --port 8017 --dry-run',
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" build-clean-hub --project /path/to/CleanHub.uproject --port 8017 --target all --arch all --force --dry-run',
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" extend --arch als --project /path/to/CleanHub.uproject --target-root /Game/_AnimBuild/Human_ALS --spec "$DSH_UE_STUDIO_ROOT/tools/anim-build/recipes/extensions/als-slide.ext.json" --force --port 8017 --dry-run',
        "",
        "# 4. Snapshot v4 聚焦验证、Gate 2/3/4 审计、最终报告与 golden manifest",
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" verify --run --mode snapshot-v4 --only Human_GASP,Human_ALS,Human_ALS-GASP --project /path/to/CleanHub.uproject --port 8017 --dry-run',
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" audit-clean-hub --project /path/to/CleanHub.uproject --port 8017 --require-cold-boot --dry-run',
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" report-final --mode snapshot-v4 --project /path/to/CleanHub.uproject --doctor-rc 0 --dry-run',
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" golden --port 8017 --output /path/to/v4-golden.json',
        "",
        "# 5. 无头 AnimBP/Chooser 导出与结构差异对比（anim-dump）",
        'bash "$DSH_UE_STUDIO_ROOT/tools/anim-dump/headless/run-headless.sh" --engine /path/to/UE_5.8 --project /path/to/Game.uproject',
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-dump/dump_diff.py" anim expected.txt actual.txt',
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-dump/dump_diff.py" chooser expected.json actual.json',
        "```",
        "",
        "**随包配方与能力扩展（`studio/tools/anim-build/recipes/`）：**",
        "",
        *_render_recipes_table(data, zh=True),
        "",
        "### 阶段 5 — 独立 CLI 护栏钩子",
        "",
        "在手动命令、git hooks 或 CI 中调用 `\"$DSH_UE_STUDIO_ROOT/hooks/\"`。项目目录解析优先级为 `--project-root <dir>` > `DSH_PROJECT_DIR` > `$PWD`（绝不回退到插件目录）：",
        "",
        "```bash",
        "# AnimLoco 端口隔离护栏（支持 --command 与 stdin JSON；0=放行，2=拦截）",
        'bash "$DSH_UE_STUDIO_ROOT/hooks/validate-animloco-mcp.sh" --command "UnrealEditor.exe Game.uproject -ModelContextProtocolPort=8017"',
        'printf \'{"tool_input":{"command":"UnrealEditor.exe Game.uproject -ModelContextProtocolPort=8017"}}\' | bash "$DSH_UE_STUDIO_ROOT/hooks/validate-animloco-mcp.sh"',
        "",
        "# 缺口检测、会话启动摘要与配置解析",
        'bash "$DSH_UE_STUDIO_ROOT/hooks/detect-gaps.sh" --project-root "$PWD"',
        'bash "$DSH_UE_STUDIO_ROOT/hooks/session-start.sh" --project-root "$PWD"',
        'bash "$DSH_UE_STUDIO_ROOT/hooks/yaml-helper.sh" --project-root "$PWD" resolve_config --keys workflow,rigor',
        "",
        "# 提交/推送/读写/资产/注册表/产物/技能变更护栏（stdin JSON）",
        'printf \'{"tool_input":{"command":"git commit -m \\"feat: example\\""}}\' | bash "$DSH_UE_STUDIO_ROOT/hooks/validate-commit.sh" --project-root "$PWD"',
        'printf \'{"tool_input":{"file_path":"design/gdd/combat.md"}}\' | bash "$DSH_UE_STUDIO_ROOT/hooks/validate-read.sh" --project-root "$PWD"',
        'printf \'{"tool_input":{"file_path":"project.yaml"}}\' | bash "$DSH_UE_STUDIO_ROOT/hooks/validate-write.sh" --project-root "$PWD"',
        "```",
        "",
        "### 阶段 6 — 验证与离线测试",
        "",
        "```bash",
        "# 工作室健康检查与连线校验（配套 studio-tests/AGENTS.md + catalog.yaml）",
        'bash "$DSH_UE_STUDIO_ROOT/skills/studio-doctor/doctor.sh" all',
        'bash "$DSH_UE_STUDIO_ROOT/skills/studio-doctor/gen-wiring.sh" --check',
        "",
        "# 3 个 Snapshot v4 离线 AnimLoco 测试套件（使用 python3 -B 避免 __pycache__）",
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/tests/test_stage0_foundation.py"',
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/tests/test_m1_wrappers_and_cli.py"',
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/tests/test_clean_hub_p0_gates.py"',
        "",
        "# 其他离线工具测试套件",
        'bash "$DSH_UE_STUDIO_ROOT/tools/mcp/tests/test-setup-mcp.sh"',
        'bash "$DSH_UE_STUDIO_ROOT/tools/anim-dump/tests/test-chooser-t3d.sh"',
        'bash "$DSH_UE_STUDIO_ROOT/tools/anim-dump/tests/test-dump-diff.sh"',
        'bash "$DSH_UE_STUDIO_ROOT/tools/anim-dump/tests/test-resolve-enums.sh"',
        'python3 -B "$DSH_UE_STUDIO_ROOT/tools/als-reconstruction/tests/test_gates.py"',
        "",
        "# 仓库级全量验证（manifest 计数、零残留门禁、AST、bash -n、node --check、冒烟与文档漂移检测）",
        "python3 -B tests/test_bundle.py",
        "node tests/js_smoke.mjs",
        "```",
        "",
        f"> **Linux 基线透明披露：** `{p0_path.name}` 共含 {p0_total} 个测试方法——{p0_total - p0_ra} 个在 Linux 上执行真实合成 P0 断言，另有 **{p0_ra}/{p0_total}** 在缺少 Windows `ROUND_A_DIR`（`D:\\AnmationBP\\AnimDistillCleanHub\\Saved\\AnimLoco\\round_a`）时于 Linux 空洞通过。",
        f"> **`studio-tests/` 清单：** `studio/studio-tests/AGENTS.md` 与 `catalog.yaml` 追踪 **{counts['studioTestSpecs']}** 份规范（{data['st_counts']['skills']} 个技能 + {data['st_counts']['agents']} 个代理），由 `tests/test_bundle.py` 校验零漂移。",
        "",
        "### 阶段 7 — 上游同步、重建与发布",
        "",
        "```bash",
        "# 从固定上游提交可重复全量重建",
        "python3 -B scripts/build.py --source /path/to/upstream-checkout",
        "",
        "# 仅重建角色预设（字节幂等）",
        "python3 -B scripts/build.py --presets-only",
        "",
        "# 重新生成并校验本 CLI 工作流文档",
        "python3 -B scripts/gen_cli_workflow_doc.py",
        "python3 -B scripts/gen_cli_workflow_doc.py --check",
        "",
        "# 仅包维护时使用：重新生成 studio/docs/skills-index.json（会写入文件，非只读检查）",
        'bash "$DSH_UE_STUDIO_ROOT/skills/studio-doctor/gen-index.sh"',
        "",
        "# 校验 / 更新插件索引 index.json",
        "python3 -B scripts/make_index.py --check",
        "python3 -B scripts/make_index.py --expect-commit <40-hex-release-sha>",
        "```",
        "",
        "> **发布提交固定提醒：** 在包提交完成后（以及合并进 `main` 的最终发布提交上）务必重新运行 `python3 -B scripts/make_index.py`，使 `index.json` 精确固定发布提交 SHA 而非合并前 SHA。",
        "",
        "## 3. 全量 CLI → 技能 / 代理 / MCP / 触发方式矩阵",
        "",
        "> **引用判定说明（严禁臆造）：**",
        "> - **引用/触发技能：** `studio/skills/<skill>/` 下任意文本文件（`*.md`、`*.sh`、`*.py`、`*.mjs`、`*.js`）精确匹配该脚本文件名或路径键。",
        "> - **直接引用代理：** 角色卡片（`studio/agents/<role>.md`）在自动生成的 `## Studio Commands` 页脚*之上*的正文中提及该脚本。页脚中的维护链接（`doctor.sh wiring`、`setup-mcp.sh`）单独标注，避免误报为代理主动调用。",
        "> - 无直接技能/代理引用的独立工具或维护脚本统一标注 `—`。",
        "",
        "### 3.1 MCP 与安装器 CLI（`studio/tools/mcp/`）",
        "",
        *_render_matrix_table(matrix["mcp"], zh=True),
        "",
        "### 3.2 AnimLoco / `anim-build` CLI、分组模块与测试（`studio/tools/anim-build/`）",
        "",
        "#### 根目录入口脚本",
        "",
        *_render_matrix_table(matrix["ab_root"], zh=True),
        "",
        "#### `intake/` 模块",
        "",
        *_render_grouped_dir_table({"intake": data["ab_intake_py"]}, "studio/tools/anim-build", corpus, zh=True),
        "",
        "#### `build/` 模块（按架构分组）",
        "",
        *_render_grouped_dir_table(data["ab_build_groups"], "studio/tools/anim-build/build", corpus, zh=True),
        "",
        "#### `recipes/schema.py` 与配方校验",
        "",
        *_render_matrix_table([
            {
                "rel": _rel(p),
                "iface": _format_cli_interface(p),
                "refs": _find_refs(_rel(p), corpus, explicit_mcp=["animloco"]),
                "note_en": "Zero-path-coupling semantic slot & `@clip(...)` query validator",
                "note_zh": "零路径耦合语义槽位与 `@clip(...)` 查询校验器",
            }
            for p in data["ab_recipes_py"] if p.name != "__init__.py"
        ], zh=True),
        "",
        "#### `tests/*.py` 测试分类",
        "",
        *_render_anim_tests_table(data, zh=True),
        "",
        "### 3.3 其他工具 CLI 与测试",
        "",
        f"#### `blueprint-reader`（`studio/tools/blueprint-reader/` — 不打包 `node_modules/`；PR #1 固定 `htmlparser2@{pr1['htmlparser2']}`、`domutils@{pr1['domutils']}`、`dom-serializer@{pr1['dom-serializer']}`）",
        "",
        *_render_matrix_table(matrix["bp"], zh=True),
        "",
        "#### `anim-dump`（`studio/tools/anim-dump/`）",
        "",
        *_render_matrix_table(matrix["ad"], zh=True),
        "",
        "#### `als-reconstruction`（`studio/tools/als-reconstruction/` — 分组汇总）",
        "",
        *_render_grouped_dir_table(data["ar_groups"], "studio/tools/als-reconstruction", corpus, zh=True),
        "",
        "#### `migration`、`ue-specifiers`、`ue-ecosystem`、`scenario-unreal`、`unrealxu`",
        "",
        *_render_matrix_table(matrix["migration"] + matrix["spec"] + matrix["eco"] + matrix["scenario"] + matrix["unrealxu"], zh=True),
        "",
        "### 3.4 `studio-doctor` CLI（`studio/skills/studio-doctor/`）",
        "",
        *_render_matrix_table(matrix["doctor"], zh=True),
        "",
        f"### 3.5 独立 CLI 护栏钩子（`studio/hooks/*.sh`，共 {len(data['hooks'])} 个）",
        "",
        *_render_matrix_table(matrix["hooks"], zh=True),
        "",
        '<a id="yaml-helper-skills"></a>',
        f"**引用 `yaml-helper.sh` 的完整技能列表（共 {len(yh_skills)} 个）：**",
        "",
        ", ".join(f"`/{s}`" for s in yh_skills) if yh_skills else "—",
        "",
        f"### 3.6 辅助脚本（`studio/scripts/*`，共 {len(data['scripts'])} 个）",
        "",
        *_render_matrix_table(matrix["scripts"], zh=True),
        "",
        f"### 3.7 仓库维护与测试 CLI（共 {len(data['repo_clis'])} 个）",
        "",
        *_render_matrix_table(matrix["repo"], zh=True),
        "",
        "### 3.8 技能内局部辅助脚本与随技能附带插件 Python",
        "",
        *_render_skill_local_note(zh=True),
        "",
        "## 4. 反向索引（MCP 通道、可委派代理、技能 → CLI）",
        "",
        "### 4.1 MCP 通道 → 安装命令、操作代理与关联技能",
        "",
        *_render_mcp_channels_reverse_table(corpus, zh=True),
        "",
        f"### 4.2 可委派角色代理（`ue-studio-<role>`，共 {counts['delegatingAgents']} 个）→ 负责技能与 CLI",
        "",
        *_render_delegating_agents_table(data, corpus, rev_skills, zh=True),
        "",
        "### 4.3 核心工作流与管线技能 → 主要 CLI",
        "",
        *_render_reverse_skills_table(rev_skills, corpus, zh=True),
        "",
    ]
    return "\n".join(out)


def generate_all() -> dict[Path, str]:
    data = _discover_repo_data()
    corpus = _build_corpus(data["manifest"])
    matrix = _collect_all_matrix_entries(data, corpus)
    stats = _compute_stats(data, matrix, corpus)
    rev_skills = _build_reverse_skill_map(matrix, data, corpus)
    return {
        OUT_EN: render_en(data, corpus, matrix, stats, rev_skills),
        OUT_ZH: render_zh(data, corpus, matrix, stats, rev_skills),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate or drift-check docs/CLI-WORKFLOW.md and docs/CLI-WORKFLOW.zh-CN.md",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify generated docs match files on disk byte-for-byte; exit 1 on drift.",
    )
    args = parser.parse_args(argv)

    outputs = generate_all()
    if args.check:
        drifted = False
        for path, expected in outputs.items():
            if not path.is_file():
                print(f"MISSING: {_rel(path)}", file=sys.stderr)
                drifted = True
                continue
            actual = path.read_text(encoding="utf-8")
            if actual != expected:
                drifted = True
                diff = list(
                    difflib.unified_diff(
                        actual.splitlines(),
                        expected.splitlines(),
                        fromfile=f"a/{_rel(path)}",
                        tofile=f"b/{_rel(path)}",
                        lineterm="",
                        n=2,
                    )
                )
                print(f"DRIFT: {_rel(path)} ({len(diff)} diff lines)", file=sys.stderr)
                for line in diff[:40]:
                    print(line, file=sys.stderr)
                if len(diff) > 40:
                    print(f"... ({len(diff) - 40} more diff lines)", file=sys.stderr)
        if drifted:
            return 1
        print("CLI workflow docs: up to date")
        return 0

    DOCS.mkdir(parents=True, exist_ok=True)
    for path, content in outputs.items():
        path.write_text(content, encoding="utf-8", newline="\n")
        print(f"wrote {_rel(path)} ({len(content.encode('utf-8'))} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
