#!/usr/bin/env python3
"""Structural and smoke checks for the UE Studio DSH bundle.

Run from the repository root: `python tests/test_bundle.py`.
The checks are read-only except for temporary project fixtures.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
STUDIO = ROOT / "studio"
FAILURES: list[str] = []
CHECKS = 0


def check(condition: bool, message: str) -> None:
    global CHECKS
    CHECKS += 1
    if not condition:
        FAILURES.append(message)


class BundleLoader(yaml.SafeLoader):
    pass


def _js_constructor(loader, node):
    return loader.construct_scalar(node)


BundleLoader.add_constructor("tag:yaml.org,2002:js", _js_constructor)


def load_yaml(text: str):
    return yaml.load(text, Loader=BundleLoader)


def load_frontmatter(path: Path):
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        return None, text
    return load_yaml(m.group(1)), text[m.end():]


def inserted_rows(doc) -> list[dict]:
    rows = []
    for item in doc or []:
        if isinstance(item, dict) and isinstance(item.get("insert"), list):
            rows.extend(item["insert"])
    return rows


def is_fenced(text: str, line_index: int) -> bool:
    fences = 0
    for line in text.splitlines()[:line_index]:
        if re.match(r"^\s*(```|~~~)", line):
            fences += 1
    return fences % 2 == 1


def main() -> int:
    check(ROOT.name == "DS-UE-Workflow-plugin", "unexpected repository directory name")
    manifest = json.loads((STUDIO / "manifest.json").read_text(encoding="utf-8"))
    pkg = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))

    # ---- package and display metadata -------------------------------------
    check(pkg.get("name") == "@adaseraph/dsh-ue-studio", "package name")
    check(pkg.get("license") == "MIT", "package license is not MIT")
    check(pkg.get("type") == "module", "package type")
    check(pkg.get("engines", {}).get("dsh") == "^0.3.0-rc.2", "engines.dsh")
    check(pkg.get("dsh", {}).get("bundle", {}).get("patch"), "missing dsh.bundle.patch")
    for patch in pkg["dsh"]["bundle"]["patch"]:
        check((ROOT / patch).is_file(), f"missing bundle patch {patch}")
    for key, value in pkg.get("exports", {}).items():
        if "*" in value:
            continue
        check((ROOT / value).is_file(), f"missing export {key} -> {value}")
    for entry in pkg.get("files", []):
        check((ROOT / entry).exists(), f"missing packaged file/dir {entry}")
    for name in ("README.md", "README.zh-CN.md", "LICENSE", "THIRD_PARTY_NOTICES.md",
                 "UPSTREAM.md", "CONVERSION.md", "CHANGELOG.md", "icon.svg"):
        check((ROOT / name).is_file(), f"missing repository file {name}")
    check("MIT License" in (ROOT / "LICENSE").read_text(encoding="utf-8"), "LICENSE text")

    locales = {}
    for lang in ("en", "zh"):
        p = ROOT / "locale" / f"{lang}.json"
        check(p.is_file(), f"missing locale {lang}")
        if p.is_file():
            loc = json.loads(p.read_text(encoding="utf-8"))
            locales[lang] = loc
            meta = loc.get("meta", {})
            check(bool(meta.get("title")), f"{lang} title missing")
            check(bool(meta.get("description")), f"{lang} description missing")
            detail = meta.get("detail")
            check(bool(detail), f"{lang} detail missing")
            if detail:
                check((ROOT / detail).is_file(), f"{lang} detail path missing: {detail}")
                lines = [l for l in (ROOT / detail).read_text(encoding="utf-8").splitlines() if l.strip()]
                check(len(lines) == 1 and lines[0].startswith("!["), f"{detail} must contain one image line")
                m = re.search(r"\]\(([^)]+)\)", lines[0]) if lines else None
                check(bool(m and (ROOT / "docs" / m.group(1)).is_file()), f"{detail} image missing")

    for svg in (ROOT / "icon.svg", ROOT / "docs" / "preview.svg"):
        try:
            root = ET.fromstring(svg.read_text(encoding="utf-8"))
            check(root.tag.endswith("svg"), f"{svg.name} is not SVG")
        except Exception as exc:  # noqa: BLE001
            check(False, f"{svg.name} is not well-formed SVG: {exc}")

    # JS syntax and context content.
    node = shutil.which("node")
    if node:
        for js in ("index.js", "context.js"):
            r = subprocess.run([node, "--check", str(ROOT / js)], capture_output=True, text=True)
            check(r.returncode == 0, f"{js} syntax: {r.stderr.strip()}")
        r = subprocess.run([node, str(ROOT / "tests" / "js_smoke.mjs")],
                           capture_output=True, text=True)
        check(r.returncode == 0, f"JS smoke failed: {(r.stdout + r.stderr)[-500:]}")
    else:
        print("note: node not found; skipped JS syntax checks")
    ctx = (ROOT / "context.js").read_text(encoding="utf-8")
    check("DSH_UE_STUDIO_ROOT" in ctx, "context.js misses runtime env name")
    check("agent_preset" in ctx and "ue-studio-" in ctx, "context.js misses role mapping")
    check("DSH preflight" in ctx, "context.js misses preflight guidance")

    # ---- skills -----------------------------------------------------------
    required_top = {"name", "description", "user-invocable", "metadata", "disable-model-invocation"}
    skill_dirs = sorted(p for p in (STUDIO / "skills").iterdir() if p.is_dir())
    check(len(skill_dirs) == manifest["counts"]["skills"] == 162, "skill directory count")
    seen = set()
    preflights = []
    for skill_dir in skill_dirs:
        p = skill_dir / "SKILL.md"
        check(p.is_file(), f"missing SKILL.md in {skill_dir.name}")
        if not p.is_file():
            continue
        meta, body = load_frontmatter(p)
        check(isinstance(meta, dict), f"invalid frontmatter: {skill_dir.name}")
        if not isinstance(meta, dict):
            continue
        name = meta.get("name")
        check(name == skill_dir.name, f"skill name mismatch: {skill_dir.name} -> {name}")
        check(bool(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", str(name))), f"invalid skill name {name}")
        check(name not in seen, f"duplicate skill name {name}")
        seen.add(name)
        check(isinstance(meta.get("description"), str) and meta["description"].strip(),
              f"missing description: {name}")
        check(meta.get("user-invocable") is True, f"skill not user-invocable: {name}")
        check(isinstance(meta.get("metadata"), dict), f"skill metadata not a mapping: {name}")
        check(set(meta) <= required_top, f"unsupported DSH frontmatter keys in {name}: {set(meta) - required_top}")
        if "DSH preflight" in body:
            preflights.append(name)
        for forbidden in ("$ARGUMENTS", "${ARGUMENTS}", "CLAUDE_SKILL_DIR"):
            check(forbidden not in body, f"unconverted {forbidden} in skill {name}")
        for i, line in enumerate(body.splitlines()):
            if not is_fenced(body, i) and re.match(r"^!\s*`", line):
                check(False, f"unconverted prelude in skill {name}: {line[:80]}")
                break
        if skill_dir.name in ("setup-mcp", "studio-doctor"):
            check(meta.get("metadata", {}).get("dsh-adaptation") is True,
                  f"missing DSH override for {skill_dir.name}")
    check(len(seen) == 162, "unique skill count")
    check(sorted(preflights) == manifest["skillsWithDSHPreflight"], "preflight skill list differs")
    check(len(preflights) > 0, "no converted preflights found")
    check((STUDIO / "STUDIO.md").is_file(), "missing STUDIO.md")
    studio_md = (STUDIO / "STUDIO.md").read_text(encoding="utf-8")
    check("{{" not in studio_md, "STUDIO.md contains a DSH prompt variable opener")
    check("48 coordinated" not in studio_md, "STUDIO.md still claims 48 subagents")
    check("guarded by `/studio-doctor wiring`" not in studio_md,
          "STUDIO.md still claims the old doctor wiring check")
    check("DSH permissions and approvals govern tool use" in studio_md,
          "STUDIO.md did not receive its DSH enforcement note")
    check("{{" not in (STUDIO / "skills" / "start" / "SKILL.md").read_text(encoding="utf-8"),
          "skill prompt contains a DSH prompt variable opener")

    # ---- agent presets ----------------------------------------------------
    root_doc = load_yaml((ROOT / "presets" / "ue-studio.patch.yml").read_text(encoding="utf-8"))
    role_doc = load_yaml((ROOT / "presets" / "agents.patch.yml").read_text(encoding="utf-8"))
    rows = inserted_rows(root_doc) + inserted_rows(role_doc)
    row_ids = [r.get("id") for r in rows if isinstance(r, dict)]
    check(len(row_ids) == len(set(row_ids)), "duplicate preset-row ids")
    preset_rows = [r for r in rows if isinstance(r, dict) and r.get("name") == "@deepseek-ai/dsh-agent-preset"]
    root_rows = [r for r in preset_rows if r.get("config", {}).get("id") == "ue-studio"]
    role_rows = [r for r in preset_rows if r.get("config", {}).get("id", "").startswith("ue-studio-")]
    check(len(root_rows) == 1, "one root UE Studio preset")
    check(len(role_rows) == manifest["counts"]["rolePresets"] == 49, "49 role presets")
    role_ids = [r["config"]["id"] for r in role_rows]
    check(sorted(role_ids) == sorted(a["preset"] for a in manifest["agents"]), "role preset inventory")

    def plugin_by_name(preset_row, name):
        return [p for p in preset_row["config"].get("plugins", []) if p.get("name") == name]

    def flatten_plugins(preset_row):
        out = []
        for p in preset_row["config"].get("plugins", []):
            if p.get("group") and isinstance(p.get("config"), list):
                out.extend(p["config"])
            else:
                out.append(p)
        return out

    if root_rows:
        r = root_rows[0]
        plugins = flatten_plugins(r)
        root_names = {p.get("name") for p in plugins}
        check("studio-context" in [p.get("id") for p in plugins], "root lacks studio-context")
        check(f"{pkg['name']}/context" in root_names, "root lacks local context plugin")
        context_row = next((p for p in plugins if p.get("id") == "studio-context"), None)
        check(bool(context_row), "root context row")
        sf = [p for p in plugins if p.get("name") == "@deepseek-ai/dsh-skill-filesystem"]
        check(len(sf) == 1, "root should have one skill filesystem provider")
        if sf:
            dirs = sf[0].get("config", {}).get("customSkillDirs", [])
            check(len(dirs) == 1, "root skill providers should be studio only")
            check("studio" in str(dirs[0]) and "'skills'" in str(dirs[0]), "root studio skill path")
            check("@deepseek-ai" not in str(dirs[0]), "root skill path must not resolve a DSH package from the plugin")
        ai = [p for p in plugins if p.get("name") == "@deepseek-ai/dsh-agent-instructions"]
        check(len(ai) == 1 and ai[0].get("config", {}).get("instructionFileCandidates") == ["AGENTS.md"],
              "root instruction candidates must be AGENTS.md only")
        sub = [p for p in plugins if p.get("name") == "@deepseek-ai/dsh-tool-subagent" and p.get("config", {}).get("toolName") == "subagent"]
        check(len(sub) == 1, "root must have one subagent tool")
        if sub:
            cfg = sub[0].get("config", {})
            check(set(cfg.get("allowedAgentPresets", [])) == set(role_ids), "root subagent allowlist")
            check(cfg.get("maxDepth") == 3, "root subagent depth")
        check("tool-skill" in [p.get("id") for p in plugins], "root lacks tool-skill")

    for rr in role_rows:
        rid = rr["config"]["id"]
        name = rid.removeprefix("ue-studio-")
        agent = next((a for a in manifest["agents"] if a["role"] == name), None)
        check(agent is not None, f"role {name} not in manifest")
        if not agent:
            continue
        plugins = flatten_plugins(rr)
        names = [p.get("name") for p in plugins]
        ids = [p.get("id") for p in plugins]
        check(f"{pkg['name']}/context" in names, f"{name} lacks context plugin")
        check("studio-context" in [p.get("id") for p in plugins], f"{name} lacks studio-context")
        check("tool-fs" in ids and "tool-fs-search" in ids, f"{name} lacks file tools")
        check("tool-skill" in ids, f"{name} lacks skill tool")
        sf = [p for p in plugins if p.get("name") == "@deepseek-ai/dsh-skill-filesystem"]
        check(len(sf) == 1, f"{name} skill filesystem count")
        if sf:
            check("studio" in str(sf[0].get("config", {}).get("customSkillDirs")), f"{name} skill path")
            check("@deepseek-ai" not in str(sf[0].get("config", {}).get("customSkillDirs")),
                  f"{name} skill path must not resolve a DSH package from the plugin")
            check(sf[0].get("config", {}).get("watch") is False, f"{name} skill watcher should be off")
        check(bool({"tool-bash", "tool-pwsh"} & set(ids)) == agent["bash"], f"{name} shell tool mapping")
        check(("tool-web" in ids) == (agent["webSearch"] or agent["webFetch"]), f"{name} web tool mapping")
        sub = [p for p in plugins if p.get("name") == "@deepseek-ai/dsh-tool-subagent"
               and p.get("config", {}).get("toolName") == "subagent"]
        check(bool(sub) == agent["agentTool"], f"{name} Agent-tool mapping")
        if sub:
            check(set(sub[0].get("config", {}).get("allowedAgentPresets", [])) == set(role_ids),
                  f"{name} subagent allowlist")
            check(sub[0].get("config", {}).get("maxDepth") == 3, f"{name} subagent depth")
        check(not any(p.get("name") == "@deepseek-ai/dsh-persona" and not p.get("config", {}).get("prefix")
                      for p in plugins), f"{name} persona missing prefix")

    # ---- runtime shape ----------------------------------------------------
    for d in ("skills", "agents", "docs", "scripts", "hooks", "engine-reference",
              "workflow-docs", "tools", "templates", "rules"):
        check((STUDIO / d).is_dir(), f"missing runtime dir studio/{d}")
    check(not (STUDIO / ".claude").exists(), "studio/.claude must not exist")
    check(not (STUDIO / ".mcp.json").exists(), "studio/.mcp.json must not exist")
    check(not (ROOT / ".mcp.json").exists(), "repository .mcp.json must not exist")
    for banned in ("node_modules", "Intermediate", "Binaries", ".git"):
        found = [p for p in STUDIO.rglob(banned) if p.is_dir() and ".git" not in p.parts]
        check(not found, f"unexpected runtime directory named {banned}: {found[:2]}")
    banned_ext = {".dll", ".exe", ".pdb", ".so", ".dylib", ".uasset", ".umap"}
    big = [p for p in STUDIO.rglob("*") if p.is_file() and p.suffix.lower() in banned_ext]
    check(not big, f"unexpected binary runtime files: {big[:3]}")
    check(len(list((STUDIO / "agents").glob("*.md"))) == 49, "role-card count")
    check((STUDIO / "skills" / "setup-mcp" / "SKILL.md").is_file(), "setup-mcp override")
    setup_skill = (STUDIO / "skills" / "setup-mcp" / "SKILL.md").read_text(encoding="utf-8")
    check("Do not write the profile or `.mcp.json`" in setup_skill, "setup-mcp no-profile-write wording")

    # ---- no stale redistribution bans in published metadata ---------------
    restricted = ("Keep the host repository private", "no commercial redistribution")
    checked_text = [ROOT / "README.md", ROOT / "README.zh-CN.md", STUDIO / "STUDIO.md",
                    STUDIO / "docs" / "ue-skill-map.md"]
    for p in checked_text:
        if p.is_file():
            t = p.read_text(encoding="utf-8")
            for phrase in restricted:
                check(phrase not in t, f"stale redistribution restriction in {p.relative_to(ROOT)}")
    for skill_dir in (STUDIO / "skills").iterdir():
        p = skill_dir / "SKILL.md"
        if p.is_file():
            t = p.read_text(encoding="utf-8")
            for phrase in restricted:
                check(phrase not in t, f"stale restriction in skill {skill_dir.name}")

    # ---- MCP rows ---------------------------------------------------------
    host_doc = load_yaml((ROOT / "cordis.patch.yml").read_text(encoding="utf-8"))
    host_rows = inserted_rows(host_doc)
    mcp = [r for r in host_rows if r.get("name") == "@deepseek-ai/dsh-mcp-manager/server"]
    check(len(mcp) == 2, "two optional MCP server rows")
    check({r.get("config", {}).get("serverName") for r in mcp} == {"unreal-mcp", "animloco"}, "MCP server names")
    check(all(r.get("disabled") is True for r in mcp), "MCP rows must default off")
    check(any(r.get("name") == "@adaseraph/dsh-ue-studio" for r in host_rows), "missing runtime host row")

    # ---- license / provenance files --------------------------------------
    notices = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    for token in ("Donchitos", "VibeUE", "BlueprintDumpTool", "AnimLoco", "MIT"):
        check(token in notices, f"notices missing {token}")
    upstream = (ROOT / "UPSTREAM.md").read_text(encoding="utf-8")
    check("39466ca5d3767b3a203c83dede276c8933919db4" in upstream, "UPSTREAM.md missing pinned commit")
    check("291" in upstream or "uncommitted" in upstream.lower(), "UPSTREAM.md should record excluded worktree change")

    # ---- helper-script smoke tests ---------------------------------------
    bash = None
    for candidate in (r"C:\Program Files\Git\bin\bash.exe", r"C:\Program Files\Git\usr\bin\bash.exe"):
        if Path(candidate).is_file():
            bash = candidate
            break
    if not bash:
        bash = shutil.which("bash")
    if bash:
        env = os.environ.copy()
        env["DSH_UE_STUDIO_ROOT"] = str(STUDIO).replace("\\", "/")
        with tempfile.TemporaryDirectory(prefix="ue-studio-test-") as td:
            proj = Path(td) / "Project With Space"
            proj.mkdir()
            env["DSH_HOME"] = str(Path(td) / "dsh-home")
            Path(env["DSH_HOME"]).mkdir()
            shutil.copy2(STUDIO / "templates" / "project.yaml", proj / "project.yaml")
            (proj / "Game.uproject").write_text(
                json.dumps({"FileVersion": 3, "EngineAssociation": "5.8",
                            "Plugins": [{"Name": "ModelContextProtocol", "Enabled": True}]}, indent=2),
                encoding="utf-8",
            )

            def run(cmd: list[str], timeout: int = 90):
                return subprocess.run(
                    cmd, cwd=proj, env=env, capture_output=True, text=True,
                    encoding="utf-8", errors="replace", timeout=timeout,
                )

            if shutil.which("python") or shutil.which("python3"):
                r = run([bash, str(STUDIO / "hooks" / "yaml-helper.sh"),
                         "resolve_config", "--keys", "workflow"])
                check(r.returncode == 0, f"yaml-helper resolve_config failed: {r.stderr[-400:]}")
                check("workflow" in (r.stdout + r.stderr), "yaml-helper produced no workflow value")
                r = run([bash, str(STUDIO / "scripts" / "project-state.sh"), "--root", str(proj)])
                check(r.returncode == 0, f"project-state failed: {r.stderr[-400:]}")
                check("engine" in r.stdout.lower(), "project-state produced no engine row")
                before = (proj / "project.yaml").read_bytes()
                r = run([bash, str(STUDIO / "scripts" / "config-set.sh"),
                         "modes.rigor", "standard", "--dry-run", "--root", str(proj)])
                check(r.returncode == 0, f"config-set dry-run failed: {r.stderr[-400:]}")
                check("added-block" in r.stdout, "config-set dry-run did not report an edit block")
                check((proj / "project.yaml").read_bytes() == before, "config-set --dry-run changed project.yaml")
            else:
                print("note: python not available to helper-script tests; skipped")

            r = run([bash, str(STUDIO / "tools" / "mcp" / "setup-mcp.sh"), "--help"])
            check(r.returncode == 0, f"setup-mcp --help failed: {r.stderr[-400:]}")
            r = run([bash, str(STUDIO / "tools" / "mcp" / "setup-mcp.sh"), "status",
                     "--project", str(proj / "Game.uproject")])
            check(r.returncode == 0, f"setup-mcp status failed: {r.stderr[-400:]}")
            check(not (proj / ".mcp.json").exists(), "setup-mcp status created project .mcp.json")
            check(not (STUDIO / ".mcp.json").exists(), "setup-mcp status created runtime .mcp.json")
    else:
        print("note: bash not found; skipped helper-script smoke tests")

    # ---- index file shape when present -----------------------------------
    index_path = ROOT / "index.json"
    if index_path.is_file():
        idx = json.loads(index_path.read_text(encoding="utf-8"))
        check(idx.get("format") == 1, "index format")
        plugins = idx.get("plugins", [])
        check(any(p.get("name") == pkg["name"] for p in plugins), "index does not list this package")
        for plugin in plugins:
            for version in plugin.get("versions", []):
                src = version.get("source", {})
                if src.get("type") == "git":
                    check(bool(re.fullmatch(r"[0-9a-f]{40}", src.get("commit", ""))), "index git commit shape")
                elif src.get("type") == "npm":
                    pass
                else:
                    check(False, "index version has unknown source type")

    print(f"{CHECKS} checks, {len(FAILURES)} failure(s)")
    for f in FAILURES:
        print("FAIL:", f)
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
