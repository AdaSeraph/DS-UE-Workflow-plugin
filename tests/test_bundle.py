#!/usr/bin/env python3
"""Comprehensive structural, zero-residual, syntax, and offline smoke checks for
@adaseraph/dsh-ue-studio.

Run from the repository root: `python3 -B tests/test_bundle.py`.
All tests are read-only against the repository tree (mutating smokes and
`python3 -I` sub-suites run inside temporary scratch directories).
"""

from __future__ import annotations

import ast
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


# ---------------------------------------------------------------------------
# Zero-Claude-residual scanner (with structured provenance stripping and
# narrow, documented non-residual line exemptions)
# ---------------------------------------------------------------------------

RESIDUAL_PATTERNS: dict[str, re.Pattern[str]] = {
    "dot_claude": re.compile(r"(?<![A-Za-z0-9_-])\.claude(?:/|\b)", re.I),
    "claude_env": re.compile(r"\bCLAUDE_(?:CODE(?:_[A-Z0-9_]+)?|PROJECT_DIR|SKILL_DIR|CONFIG_DIR|ENV_FILE|PLUGIN_ROOT)\b"),
    "dot_mcp_json": re.compile(r"\.mcp\.json\b", re.I),
    "slash_mcp_cmd": re.compile(r"(?<![A-Za-z0-9_/])/mcp(?![A-Za-z0-9_/-])"),
    "claude_md": re.compile(r"\bCLAUDE(?:\.local)?\.md\b", re.I),
    "settings_json": re.compile(r"(?<![A-Za-z0-9_.-])settings(?:\.local)?\.json\b", re.I),
    "statusline_sh": re.compile(r"\bstatusline(?:\.sh)?\b", re.I),
    "config_block": re.compile(r"\bconfig\s+block\b", re.I),
    "ask_user_question": re.compile(r"\bAskUserQuestion\b"),
    "web_fetch": re.compile(r"\bWebFetch\b"),
    "read_file_tool": re.compile(r"(?<![A-Za-z0-9_])read_file(?![A-Za-z0-9_])"),
    "claude_cli": re.compile(r"\bclaude\s+(?:-[pcr]|auth|mcp)\b"),
    "claude_web": re.compile(r"\b(?:claude\.ai|code\.claude\.com)\b", re.I),
    "dev_paths": re.compile(r"E:[/\\]claudelearning|D:[/\\]AnmationBP[/\\]Claude-Code-Game-Studios|C:[/\\]Users[/\\]Ada", re.I),
    "dsh_root_escape": re.compile(r"DSH_UE_STUDIO_ROOT\}?/\.\.(?:/|[^.\w]|$)"),
    "dsh_corruption": re.compile(
        r"DeepSeek\s+Harness\s+v?\d+\.\d+|claude\.ai/install\.sh\s+via\s+DeepSeek|"
        r"DeepSeek\s+Harness\s+Game\s+Studios|Epic.{0,30}DeepSeek\s+Harness|"
        r"Skills\s+for\s+DeepSeek\s+Harness|DSH\s+in\s+Claude\s+Code",
        re.I,
    ),
}

MULTILINE_RESIDUAL_PATTERNS: dict[str, re.Pattern[str]] = {
    "claude_code_multiline": re.compile(r"\bClaude\s*\n\s*(?:>?\s*)?Code\b"),
    "dsh_corruption_multiline": re.compile(
        r"DeepSeek(?:\s*\n\s*(?:>?\s*)?|\s+)Harness(?:\s*\n\s*(?:>?\s*)?|\s+)v?\d+\.\d+|"
        r"DeepSeek(?:\s*\n\s*(?:>?\s*)?|\s+)Harness(?:\s*\n\s*(?:>?\s*)?|\s+)Game(?:\s*\n\s*(?:>?\s*)?|\s+)Studios|"
        r"Skills(?:\s*\n\s*(?:>?\s*)?|\s+)for(?:\s*\n\s*(?:>?\s*)?|\s+)DeepSeek(?:\s*\n\s*(?:>?\s*)?|\s+)Harness|"
        r"Epic.{0,20}\n.{0,20}DeepSeek\s+Harness",
        re.I,
    ),
}

_EXT_REPO_URL_OR_SLUG = re.compile(
    r"https?://[^\s\"'`)\]>]+|"
    r"EpicGames/unreal-engine-skills-for-claude-code-plugin|"
    r"unreal-engine-skills-for-claude-code(?:@[A-Za-z0-9_.-]+)?|"
    r"(?:AdaSeraph|Donchitos)/Claude-Code-Game-Studios|"
    r"Sophriel/Claude-Code-Skill-for-Unreal-Engine|"
    r"Jeffallan/claude-skills|"
    r"davila7/claude-code-templates|"
    r"claude-plugins-official",
    re.I,
)

_HTTP_MCP_ENDPOINT = re.compile(
    r"https?://[^/\s'\"]+/mcp\b|<PORT>/mcp\b|:\d+/mcp\b|ServerUrlPath=/mcp\b",
    re.I,
)

_SCAN_EXTS = {
    ".md", ".json", ".yml", ".yaml", ".txt", ".sh", ".bash", ".py",
    ".mjs", ".js", ".cjs", ".awk", ".ps1", ".uplugin", ".ini", ".cfg",
    ".cpp", ".h", ".cs", ".csv", ".jsonl", ".tsv", ".html", ".css",
    ".bat", ".sample", ".t3d",
}

_EXACT_LEGAL_NAMES = {
    "LICENSE", "NOTICE", "COPYING",
    "LICENSE.MD", "LICENSE.TXT", "NOTICE.MD", "NOTICE.TXT",
}

_EXACT_EXEMPTION_COUNT = 0


def _is_legal_or_history_path(rel_posix: str) -> bool:
    if rel_posix in {"LICENSE", "THIRD_PARTY_NOTICES.md"}:
        return True
    if rel_posix.startswith("studio/upstream-docs/"):
        return True
    return Path(rel_posix).name.upper() in _EXACT_LEGAL_NAMES


def _strip_structured_provenance(rel_posix: str, text: str) -> str:
    """Remove structured provenance metadata keys only — never swallow parse errors."""
    if rel_posix.endswith("/SKILL.md") and text.startswith("---\n"):
        parts = text.split("\n---\n", 1)
        if len(parts) == 2:
            kept = [
                line for line in parts[0].splitlines()
                if not re.match(r"^\s*(?:source-format|source-path):\s", line)
            ]
            return "\n".join(kept) + "\n---\n" + parts[1]
    if rel_posix == "studio/manifest.json":
        data = json.loads(text)
        for agent in data.get("agents") or []:
            agent.pop("sourcePath", None)
        return json.dumps(data, ensure_ascii=False, indent=2)
    if rel_posix == "studio/tools/als-reconstruction/ALSAgentBridge/ALSAgentBridge.uplugin":
        return re.sub(r'"CreatedBy"\s*:\s*"Claude Code Game Studios"', '"CreatedBy": "<PROVENANCE>"', text)
    return text


# Exact scoped (path_check, category, regex) exemptions for genuine non-residual phrases.
# Every regex masks ONLY the exact legitimate phrase; any unrelated residual on the same
# line (or anywhere else in the file) still fails. Every single path must exist on disk.
_SCOPED_LINE_MASKS: list[tuple[str, str, re.Pattern[str]]] = [
    # Studio docs, charter, agents, hooks, manifest
    ("studio/STUDIO.md", "settings_json", re.compile(r"Upstream host `settings\.json`")),
    ("studio/STUDIO.md", "statusline_sh", re.compile(r"`statusline\.sh` are removed in v2\.0\.0")),
    ("studio/agents/technical-artist.md", "web_fetch", re.compile(r"(?<=^tools: Read, Glob, Grep, Write, Edit, Bash, WebSearch, )WebFetch(?=, Agent, Skill$)")),
    ("studio/docs/context-management.md", "statusline_sh", re.compile(r"\(`statusline\.sh` removed in v2\.0\.0\)")),
    ("studio/docs/context-management.md", "settings_json", re.compile(r"\(upstream `settings\.json` removed in v2\.0\.0\)")),
    ("studio/docs/effects-map.md", "statusline_sh", re.compile(
        r"the upstream statusline script was removed in v2\.0\.0|"
        r"Upstream statusline|"
        r"reporting \(`statusline\.sh`, removed in v2\.0\.0\)|"
        r"upstream `statusline\.sh` removed in v2\.0\.0|"
        r"the removed upstream statusline script"
    )),
    ("studio/docs/hooks-reference.md", "settings_json", re.compile(r"pure Claude host files \(`settings\.json` and `statusline\.sh`\) were \*\*removed\*\*")),
    ("studio/docs/hooks-reference.md", "statusline_sh", re.compile(r"pure Claude host files \(`settings\.json` and `statusline\.sh`\) were \*\*removed\*\*")),
    ("studio/docs/model-tiers.md", "claude_env", re.compile(r"(?<=`opus`\) or `)CLAUDE_CODE_SUBAGENT_MODEL\*(?=`)|^# CLAUDE_CODE_SUBAGENT_MODEL_FORCE=1$")),
    ("studio/docs/rules-reference.md", "settings_json", re.compile(r"\(upstream `settings\.json` removed in v2\.0\.0\)")),
    ("studio/docs/settings-local-template.md", "settings_json", re.compile(r"The upstream Claude `settings\.local\.json` file is not used")),
    ("studio/docs/setup-requirements.md", "statusline_sh", re.compile(r"host settings file and statusline script are not shipped in v2\.0\.0")),
    ("studio/docs/skill-authoring-conventions.md", "settings_json", re.compile(r"上游 `settings\.json` 已移除")),
    ("studio/docs/skills-reference.md", "settings_json", re.compile(r"\(upstream `settings\.local\.json` removed in v2\.0\.0\)")),
    ("studio/docs/templates/session-state.md", "statusline_sh", re.compile(r"\(`statusline\.sh` was removed in v2\.0\.0\)")),
    ("studio/docs/ue-skill-map.md", "settings_json", re.compile(
        r"\(upstream `settings\.json` is removed in v2\.0\.0\)|"
        r"In upstream Claude Code hosts, `settings\.json` hid|"
        r"DSH does not use `settings\.local\.json`"
    )),
    ("studio/engine-reference/unreal/epic-ue-skills-plugin.md", "dot_claude", re.compile(r"\.claude-plugin(?:/plugin\.json)?")),
    ("studio/engine-reference/unreal/epic-ue-skills-plugin.md", "settings_json", re.compile(r"DSH 不使用 `settings\.json`")),
    ("studio/engine-reference/unreal/scenario-ue-mcp-merge.md", "settings_json", re.compile(r"（v2\.0\.0 已移除 `settings\.json`）")),
    ("studio/hooks/validate-commit.sh", "settings_json", re.compile(r"\.vscode/settings\.json\b")),
    ("studio/skills/skill-hunt/SKILL.md", "settings_json", re.compile(r"上游 `settings\.json` 在 v2\.0\.0 已移除")),
    ("studio/skills/ue-editor-tools/references/scenario-expert/overview.md", "dot_mcp_json", re.compile(r"\(do not write `\.mcp\.json`\)")),
    ("studio/skills/ue-editor-tools/references/scenario-pipeline-automation/expert-notes.md", "claude_md", re.compile(r"this\s+in\s+claude\.md", re.I)),
    ("studio/skills/ue5-mcp/SKILL.md", "settings_json", re.compile(r"\(upstream `settings\.json` is removed in v2\.0\.0\)")),
    # MCP tools & tests (exact phrases only; no file-wide wipes)
    ("studio/tools/mcp/lib/mcp-json.mjs", "dot_mcp_json", re.compile(r"Never writes a project \.mcp\.json\.")),
    ("studio/tools/mcp/setup-mcp.sh", "dot_mcp_json", re.compile(r'^  local transient_cfg="\$PROJDIR/\.mcp\.json"$')),
    ("studio/tools/mcp/tests/test-setup-mcp.sh", "dot_mcp_json", re.compile(
        r"# Never writes a project \.mcp\.json\.|"
        r'check "--help has no \.mcp\.json or /mcp slash instructions" \'! grep -qiE "\\\.mcp\\\.json\|\(\^\|\[\[:space:\]\]\)/mcp\(\[\[:space:\]\]\|\$\)" out\.txt\'|'
        r"dry run writes no state JSON, no \.mcp\.json, and no ini|"
        r"\[ ! -e \.mcp\.json \]|"
        r"and no project \.mcp\.json exists|"
        r"status has no \.mcp\.json or Claude Code text|"
        r"grep -qiE \"\\\.mcp\\\.json\|Claude Code\"|"
        r"install never creates a project \.mcp\.json|"
        r"dsh-config never created \.mcp\.json anywhere in project"
    )),
    ("studio/tools/mcp/tests/test-setup-mcp.sh", "slash_mcp_cmd", re.compile(
        r'check "--help has no \.mcp\.json or /mcp slash instructions" \'! grep -qiE "\\\.mcp\\\.json\|\(\^\|\[\[:space:\]\]\)/mcp\(\[\[:space:\]\]\|\$\)" out\.txt\''
    )),
    ("studio/tools/migration/merge-local-extensions.sh", "dot_claude", re.compile(r'^LEGACY_DIR="\$FROM/\.claude"$')),
    ("studio/tools/migration/merge-local-extensions.sh", "settings_json", re.compile(r'\$OLD/settings(?:\.local)?\.json')),
    ("studio/tools/migration/merge-local-extensions.sh", "claude_md", re.compile(r'\$OLD_ROOT/CLAUDE\.md')),
    # Upstream Unreal plugins (exact C++ / build / doc phrases only)
    ("studio/tools/unreal-plugins/BlueprintDumpTool/IMPROVEMENT_PLAN.md", "claude_md", re.compile(r"The host project's `CLAUDE\.md` carried")),
    ("studio/tools/unreal-plugins/VibeUE/MakePlugin.ps1", "claude_md", re.compile(r'^    "CLAUDE\.md",             # Claude AI context \(development only\)$')),
    ("studio/tools/unreal-plugins/VibeUE/Source/VibeUE/Private/Module.cpp", "claude_md", re.compile(
        r"only Claude Code \(CLAUDE\.md\) and Gemini|"
        r"Copilot also reads AGENTS\.md/CLAUDE\.md/GEMINI\.md|"
        r'Targets\.Add\(TPair<FString, bool>\(TEXT\("CLAUDE\.md"\), true\)\);|'
        r"Default All -> CLAUDE\.md \+ GEMINI\.md \+ AGENTS\.md\."
    )),
    ("studio/tools/unreal-plugins/VibeUE/Source/VibeUE/Private/Module.cpp", "dot_mcp_json", re.compile(
        r"ModelContextProtocol\.GenerateClientConfig %s' to write \.mcp\.json\."
    )),
    ("studio/tools/unreal-plugins/VibeUE/docs/Toolset-Comparison-and-Consolidation.md", "read_file_tool", re.compile(
        r"metadata, `read_file`/`write_file`(?=\s*\|\s*\*\*Full asset management\*\*)"
    )),
    # Generated preset charter & context.js (exact documented phrases only)
    ("presets/ue-studio.patch.yml", "settings_json", re.compile(r"Upstream host `settings\.json`")),
    ("presets/ue-studio.patch.yml", "statusline_sh", re.compile(r"`statusline\.sh` are removed in v2\.0\.0")),
    ("context.js", "read_file_tool", re.compile(r"legacy \\`read_file\\` references|AssetTools\.read_file\\`")),
    ("context.js", "web_fetch", re.compile(r"WebSearch/WebFetch map to \\`web_search\\`/\\`web_fetch\\`")),
    ("context.js", "ask_user_question", re.compile(r"AskUserQuestion maps to \\`ask_user_question\\`")),
    ("context.js", "settings_json", re.compile(r"Pure Claude host files \(\\`settings\.json\\` and \\`statusline\.sh\\`\) are removed in v2\.0\.0")),
    ("context.js", "statusline_sh", re.compile(r"Pure Claude host files \(\\`settings\.json\\` and \\`statusline\.sh\\`\) are removed in v2\.0\.0")),
    ("context.js", "dot_mcp_json", re.compile(r"Texts that mention \\`\.mcp\.json\\` or \\`/mcp\\` describe legacy setup, not DSH\.")),
    ("context.js", "slash_mcp_cmd", re.compile(r"Texts that mention \\`\.mcp\.json\\` or \\`/mcp\\` describe legacy setup, not DSH\.")),
    # Root migration docs & locales (exact documented phrases; NO blanket file/category wipes)
    ("locale/en.json", "settings_json", re.compile(r"pure Claude host settings\.json and statusline\.sh are removed")),
    ("locale/en.json", "statusline_sh", re.compile(r"pure Claude host settings\.json and statusline\.sh are removed")),
    ("locale/zh.json", "settings_json", re.compile(r"纯 Claude 宿主的 settings\.json 和 statusline\.sh 已移除")),
    ("locale/zh.json", "statusline_sh", re.compile(r"纯 Claude 宿主的 settings\.json 和 statusline\.sh 已移除")),
    ("README.md", "dot_claude", re.compile(r"it does not put any file in `\.claude/`")),
    ("README.md", "settings_json", re.compile(r"pure Claude host `settings\.json`, `settings\.local\.json`, and `statusline\.sh` were \*\*removed\*\* in v2\.0\.0")),
    ("README.md", "statusline_sh", re.compile(r"pure Claude host `settings\.json`, `settings\.local\.json`, and `statusline\.sh` were \*\*removed\*\* in v2\.0\.0")),
    ("README.md", "dot_mcp_json", re.compile(r"\(zero `\.mcp\.json` written\)")),
    ("README.zh-CN.md", "dot_claude", re.compile(r"本包不会在 `\.claude/` 中放置任何文件")),
    ("README.zh-CN.md", "settings_json", re.compile(r"纯 Claude 宿主的 `settings\.json`、`settings\.local\.json`、`statusline\.sh` 已在 v2\.0\.0 \*\*移除\*\*")),
    ("README.zh-CN.md", "statusline_sh", re.compile(r"纯 Claude 宿主的 `settings\.json`、`settings\.local\.json`、`statusline\.sh` 已在 v2\.0\.0 \*\*移除\*\*")),
    ("README.zh-CN.md", "dot_mcp_json", re.compile(r"（绝不写入 `\.mcp\.json`）")),
    ("UPSTREAM.md", "dot_claude", re.compile(r"pure Claude Code host files \(`\.claude/settings\.json`,|`\.claude/settings\.local\.json`, `\.claude/statusline\.sh`\);|per-machine files \(`\.claude/worktrees`")),
    ("UPSTREAM.md", "settings_json", re.compile(r"pure Claude Code host files \(`\.claude/settings\.json`,|`\.claude/settings\.local\.json`, `\.claude/statusline\.sh`\);")),
    ("UPSTREAM.md", "statusline_sh", re.compile(r"`\.claude/settings\.local\.json`, `\.claude/statusline\.sh`\);")),
    ("UPSTREAM.md", "dot_mcp_json", re.compile(r"^- `\.mcp\.json` \(DSH uses `cordis\.patch\.yml` rows")),
    ("CONVERSION.md", "read_file_tool", re.compile(
        r"Legacy `read_file` tool mentions|"
        r"AssetTools\.read_file|"
        r"`read_file` → `read`|"
        r"`EditorToolset\.AssetTools` `read_file`"
    )),
    ("CONVERSION.md", "dot_claude", re.compile(
        r"`\.claude/settings\.json`, `settings\.local\.json`, `statusline\.sh`|"
        r"19 `\.claude/hooks/\*\.sh` scripts|"
        r"34 `\.claude/scripts/\*` helpers|"
        r"copies `\.claude/hooks` & `\.claude/scripts`|"
        r'removes broken `\[ -d "\.claude" \]` preamble|'
        r"Banned files/dirs absent \(`studio/\.claude`, `studio/\.mcp\.json`, `\.mcp\.json`"
    )),
    ("CONVERSION.md", "settings_json", re.compile(
        r"`\.claude/settings\.json`, `settings\.local\.json`, `statusline\.sh`|"
        r"\(`settings\.json`, `settings\.local\.json`, `statusline\.sh`\)|"
        r"removal of `settings\.json` /|"
        r"`studio/settings\.json`, `studio/settings\.local\.json`|"
        r"Maya `\.settings\.json`|"
        r"runner `session/settings\.json`"
    )),
    ("CONVERSION.md", "statusline_sh", re.compile(
        r"`\.claude/settings\.json`, `settings\.local\.json`, `statusline\.sh`|"
        r"\(`settings\.json`, `settings\.local\.json`, `statusline\.sh`\)|"
        r"^  `statusline\.sh`\.$|"
        r"`studio/statusline\.sh`, non-upstream"
    )),
    ("CONVERSION.md", "claude_md", re.compile(
        r"`studio-tests/` \(`CLAUDE\.md` \+ specs|"
        r"`docs/CLAUDE\.md` → `DOCS-CONVENTIONS\.md`|"
        r"`workflow-docs/CLAUDE\.md` → `DOCS-CONVENTIONS\.md`|"
        r"Renames `studio-tests/CLAUDE\.md` → `AGENTS\.md`|"
        r"^  `CLAUDE\.md`\) and mounts `context\.js`|"
        r"non-upstream `CLAUDE\.md` / `CLAUDE\.local\.md`"
    )),
    ("CONVERSION.md", "ask_user_question", re.compile(r"maps `AskUserQuestion` → `ask_user_question`")),
    ("CONVERSION.md", "web_fetch", re.compile(r"`WebFetch` →|`WebSearch`/`WebFetch` is declared")),
    ("CONVERSION.md", "claude_env", re.compile(r"`CLAUDE_PROJECT_DIR`")),
    ("CONVERSION.md", "dot_mcp_json", re.compile(
        r"never leaves a `\.mcp\.json` file behind|"
        r"Banned files/dirs absent \(`studio/\.claude`, `studio/\.mcp\.json`, `\.mcp\.json`"
    )),
    ("CONVERSION.md", "slash_mcp_cmd", re.compile(r"^    HTTP `/mcp` & ` `")),
    ("CHANGELOG.md", "settings_json", re.compile(r"\(`studio/settings\.json`, `studio/settings\.local\.json`, `studio/statusline\.sh`\)")),
    ("CHANGELOG.md", "statusline_sh", re.compile(r"\(`studio/settings\.json`, `studio/settings\.local\.json`, `studio/statusline\.sh`\)")),
    ("CHANGELOG.md", "claude_md", re.compile(r"renamed `workflow-docs/CLAUDE\.md` → `DOCS-CONVENTIONS\.md`|`studio-tests/CLAUDE\.md` → `AGENTS\.md`")),
    ("CHANGELOG.md", "ask_user_question", re.compile(r"`AskUserQuestion` → `ask_user_question`")),
    ("CHANGELOG.md", "web_fetch", re.compile(r"`WebFetch`")),
    ("CHANGELOG.md", "read_file_tool", re.compile(r"`read_file` → `read`")),
    ("CONTRIBUTING.md", "claude_env", re.compile(r"`\$\{CLAUDE_SKILL_DIR\}`")),
    ("CONTRIBUTING.md", "dot_claude", re.compile(r"runtime dependency on `\.claude/` or a project `\.mcp\.json`\.")),
    ("CONTRIBUTING.md", "dot_mcp_json", re.compile(r"runtime dependency on `\.claude/` or a project `\.mcp\.json`\.")),
]

_DUAL_CONTEXT_CLAUDE_MD_RX = re.compile(
    r"`CLAUDE\.md`\s*/\s*`AGENTS\.md`|"
    r"`AGENTS\.md`\s*/\s*`CLAUDE\.md`|"
    r"`AGENTS\.md`,\s*or\s+legacy\s+`?CLAUDE\.md`?|"
    r"\(or legacy CLAUDE\.md\)|"
    r"（或历史 `CLAUDE\.md`）|"
    r"legacy project instruction file \(`CLAUDE\.md`\) instead of DSH's `AGENTS\.md`|"
    r"legacy `CLAUDE\.md` instead of (?:DSH )?`AGENTS\.md`|"
    r"legacy `CLAUDE\.md` \(whereas DSH reads `AGENTS\.md`\)|"
    r"legacy CLAUDE\.md, whereas DSH uses AGENTS\.md|"
    r"a legacy instruction file \(`CLAUDE\.md`\) instead of DSH's|"
    r"legacy `CLAUDE\.md` warnings|"
    r"legacy CLAUDE\.md vs AGENTS\.md|"
    r"\(it writes into `CLAUDE\.md`\)",
    re.I,
)

_ALS_RUNNER_SETTINGS_RX = re.compile(
    r"session/settings\.json|\{session\}/settings\.json|'settings\.json'|\"settings\.json\"|(?<=receives\), )settings\.json(?= \(permission denials)|^  - `settings\.json`: runner permission denials"
)


def _mask_non_residual_spans(rel_posix: str, lineno: int, line: str, cat: str) -> str:
    """Erase only exact legitimate spans for `cat` on `line`, counting EVERY mask branch."""
    del lineno
    global _EXACT_EXEMPTION_COUNT
    out = line

    # 1. HTTP /mcp endpoint URLs (never slash commands).
    if cat == "slash_mcp_cmd":
        new_out, n = _HTTP_MCP_ENDPOINT.subn(" ", out)
        if n:
            _EXACT_EXEMPTION_COUNT += n
            out = new_out

    # 2. Exact external repo URLs/slugs (only mask the slug/URL token itself).
    if cat in {"dot_claude", "claude_md", "claude_web"}:
        if cat == "claude_web" and rel_posix == "studio/docs/hooks-reference/hook-input-schemas.md":
            new_out, n = re.subn(r"https://code\.claude\.com/docs/en/hooks", " ", out)
            if n:
                _EXACT_EXEMPTION_COUNT += n
                out = new_out
        elif cat in {"dot_claude", "claude_md"}:
            new_out, n = _EXT_REPO_URL_OR_SLUG.subn(" ", out)
            if n:
                _EXACT_EXEMPTION_COUNT += n
                out = new_out

    # 3. Exact file+category phrase masks.
    for path_key, mask_cat, rx in _SCOPED_LINE_MASKS:
        if mask_cat == cat and rel_posix == path_key:
            new_out, n = rx.subn(" ", out)
            if n:
                _EXACT_EXEMPTION_COUNT += n
                out = new_out

    # 4. Headless runner's own session/settings.json inside als-reconstruction/.
    if cat == "settings_json" and rel_posix.startswith("studio/tools/als-reconstruction/"):
        new_out, n = _ALS_RUNNER_SETTINGS_RX.subn(" ", out)
        if n:
            _EXACT_EXEMPTION_COUNT += n
            out = new_out

    # 5. Exact dual `CLAUDE.md` / `AGENTS.md` context-file & VibeUE.GenerateAgentConfig phrases.
    if cat == "claude_md":
        new_out, n = _DUAL_CONTEXT_CLAUDE_MD_RX.subn(" ", out)
        if n:
            _EXACT_EXEMPTION_COUNT += n
            out = new_out

    return out


def scan_text_for_residuals(rel_posix: str, text: str) -> list[tuple[str, int, str, str]]:
    if _is_legal_or_history_path(rel_posix):
        return []
    cleaned = _strip_structured_provenance(rel_posix, text)
    hits: list[tuple[str, int, str, str]] = []
    for lineno, line in enumerate(cleaned.splitlines(), 1):
        for cat, rx in RESIDUAL_PATTERNS.items():
            if rx.search(line):
                masked = _mask_non_residual_spans(rel_posix, lineno, line, cat)
                if rx.search(masked):
                    hits.append((rel_posix, lineno, cat, line.strip()[:140]))
    for cat, rx in MULTILINE_RESIDUAL_PATTERNS.items():
        for m in rx.finditer(cleaned):
            lineno = cleaned[:m.start()].count("\n") + 1
            hits.append((rel_posix, lineno, cat, m.group(0).replace("\n", "\\n")[:140]))
    return hits


def run_residual_self_test() -> None:
    """Anti-vacuity self-test proving residual regexes catch real leaks and bypass probes."""
    global _EXACT_EXEMPTION_COUNT
    saved_count = _EXACT_EXEMPTION_COUNT
    try:
        synthetic_bad = [
            ("studio/skills/fake/SKILL.md", "Read .claude/docs/foo.md now", "dot_claude"),
            ("studio/skills/fake/SKILL.md", "Read /.claude/docs/foo.md now", "dot_claude"),
            ("studio/skills/fake/SKILL.md", "Read .CLAUDE/docs/foo.md now", "dot_claude"),
            ("studio/skills/fake/SKILL.md", 'echo "$CLAUDE_PROJECT_DIR/x"', "claude_env"),
            ("studio/skills/fake/SKILL.md", 'echo "$CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS"', "claude_env"),
            ("studio/skills/fake/SKILL.md", "Write the server into .mcp.json", "dot_mcp_json"),
            ("studio/skills/fake/SKILL.md", "Run /mcp to approve servers", "slash_mcp_cmd"),
            ("studio/skills/fake/SKILL.md", "Run foo:/mcp to approve", "slash_mcp_cmd"),
            ("studio/skills/fake/SKILL.md", "Pin the engine in CLAUDE.md", "claude_md"),
            ("studio/skills/fake/SKILL.md", "Edit claude.local.md now", "claude_md"),
            ("studio/docs/fake.md", "Edit studio/settings.json to allow bash", "settings_json"),
            ("studio/docs/fake.md", "statusline.sh renders the breadcrumb", "statusline_sh"),
            ("studio/docs/fake.md", "statusline renders the breadcrumb", "statusline_sh"),
            ("studio/skills/fake/SKILL.md", "Look at the config block above", "config_block"),
            ("studio/skills/fake/SKILL.md", "config block:", "config_block"),
            ("studio/skills/fake/SKILL.md", "Call AskUserQuestion to confirm", "ask_user_question"),
            ("studio/skills/fake/SKILL.md", "Use WebFetch on the docs page", "web_fetch"),
            ("studio/agents/fake.md", "Use read_file to inspect the file", "read_file_tool"),
            ("studio/docs/fake.md", "Call claude -p to run headless", "claude_cli"),
            ("studio/docs/fake.md", "Open https://claude.ai/settings", "claude_web"),
            ("studio/docs/fake.md", "Check E:/claudelearning/ALSRefactored", "dev_paths"),
            ("studio/docs/fake.md", 'bash "${DSH_UE_STUDIO_ROOT}/../../hooks/yaml-helper.sh"', "dsh_root_escape"),
            ("studio/docs/fake.md", "Tested on DeepSeek Harness 2.1.304", "dsh_corruption"),
            ("studio/docs/fake.md", "Tested on DeepSeek Harness v2.1.257", "dsh_corruption"),
            ("studio/docs/fake.md", "Epic's DeepSeek Harness plugin", "dsh_corruption"),
            ("studio/docs/fake.md", "Check https://example.com and .claude/bar", "dot_claude"),
            ("studio/docs/fake.md", "start Claude\nCode here", "claude_code_multiline"),
            # Iter2/Iter3 bypass regression probes (R2_2, R2_3, B63, N01-N03, N06-N10, N12, N20, N23-N25, N29)
            ("studio/skills/setup-mcp/SKILL.md", "In v2.0.0 run /mcp to configure .claude/settings.json", "slash_mcp_cmd"),
            ("studio/skills/setup-mcp/SKILL.md", "In v2.0.0 run /mcp to configure .claude/settings.json", "dot_claude"),
            ("studio/skills/setup-mcp/SKILL.md", "In v2.0.0 run /mcp to configure .claude/settings.json", "settings_json"),
            ("studio/tools/unreal-plugins/VibeUE/docs/Toolset-Comparison-and-Consolidation.md", "Use read_file to inspect local markdown notes", "read_file_tool"),
            ("README.md", "Edit .claude/settings.json now", "dot_claude"),
            ("README.md", "Run /mcp and edit .claude/settings.json with CLAUDE_PROJECT_DIR and AskUserQuestion", "slash_mcp_cmd"),
            ("studio/docs/fake.md", "DeepSeek Harness Game\nStudios 1.3.0 is out", "dsh_corruption_multiline"),
            ("studio/docs/fake.md", "DeepSeek Harness\nGame Studios 1.3.0 is out", "dsh_corruption_multiline"),
            ("studio/docs/fake.md", "Unreal Engine Skills for DeepSeek\nHarness", "dsh_corruption_multiline"),
            ("studio/docs/fake.md", 'Run say("/mcp") to enable servers', "slash_mcp_cmd"),
            ("studio/docs/fake.md", r"Never write to E:\claudelearning\ALSRefactored", "dev_paths"),
            ("studio/tools/mcp/tests/test-setup-mcp.sh", "echo 'Edit .mcp.json and run /mcp now'", "dot_mcp_json"),
            ("studio/tools/mcp/tests/test-setup-mcp.sh", "echo 'Edit .mcp.json and run /mcp now'", "slash_mcp_cmd"),
            ("studio/docs/effects-map.md", "In v2.0.0 edit .claude/settings.json and run /mcp", "settings_json"),
            ("studio/tools/unreal-plugins/VibeUE/Source/VibeUE/Private/Module.cpp", "// Use .claude/skills/foo and CLAUDE.md", "dot_claude"),
            ("studio/tools/unreal-plugins/VibeUE/Source/VibeUE/Private/Module.cpp", "// Use .claude/skills/foo and CLAUDE.md", "claude_md"),
            ("studio/docs/fake.md", "Use `CLAUDE.md` / `AGENTS.md` and also edit CLAUDE.md!", "claude_md"),
            ("context.js", "// Edit .claude/settings.json and CLAUDE.md and .mcp.json", "dot_claude"),
            ("context.js", "// Edit .claude/settings.json and CLAUDE.md and .mcp.json", "claude_md"),
            ("context.js", "// Edit .claude/settings.json and CLAUDE.md and .mcp.json", "dot_mcp_json"),
            ("studio/docs/model-tiers.md", "See CLAUDE_CODE_SUBAGENT_MODEL_FORCE=1 (active)", "claude_env"),
            ("studio/tools/anim-dump/dump_diff.py", "print('Edit CLAUDE.md now')", "claude_md"),
            ("studio/tools/mcp/setup-mcp.sh", "# Never writes a project .mcp.json; also write .mcp.json", "dot_mcp_json"),
            ("studio/tools/mcp/setup-mcp.sh", "Never writes a project, so edit .mcp.json now", "dot_mcp_json"),
            ("studio/agents/technical-artist.md", "Call foo, WebFetch now", "web_fetch"),
            ("studio/skills/ue5-mcp/SKILL.md", "Historically run /mcp to edit .claude/settings.json and statusline.sh", "slash_mcp_cmd"),
        ]
        for path, snippet, expected_cat in synthetic_bad:
            hits = scan_text_for_residuals(path, snippet)
            check(
                any(cat == expected_cat for _, _, cat, _ in hits),
                f"residual self-test missed {expected_cat} in {path}: {snippet!r}",
            )

        synthetic_ok = [
            ("studio/tools/mcp/lib/dsh-mcp-config.mjs", "url: http://127.0.0.1:8000/mcp"),
            ("studio/skills/ue5-mcp/references/epic-server-setup.md", "ServerUrlPath=/mcp"),
            ("studio/tools/unreal-plugins/VibeUE/docs/Toolset-Comparison-and-Consolidation.md", "| `EditorToolset.AssetTools` | metadata, `read_file`/`write_file` | **Full asset management** |"),
            ("studio/skills/ue-editor-tools/references/scenario-pipeline-automation/overview.md", "Maya <file>.settings.json sidecar"),
            ("studio/skills/ue5-mcp/references/mcp-server-landscape.md", "Never run VibeUE.GenerateAgentConfig (writes legacy `CLAUDE.md` instead of DSH `AGENTS.md`)"),
            ("studio/tools/mcp/tests/test-setup-mcp.sh", '[ ! -e .mcp.json ]'),
            ("studio/tools/als-reconstruction/ALSAgentBridge/ALSAgentBridge.uplugin", '{"CreatedBy": "Claude Code Game Studios"}'),
            ("studio/skills/fake/SKILL.md", "---\nname: fake\nmetadata:\n  source-format: claude-code-skill\n  source-path: .claude/skills/fake/SKILL.md\n---\nHello"),
            ("studio/skills/ue5-mcp/SKILL.md", "中文触发：MCP 操作编辑器/MCP 报错/ue-mcp/编辑器自动化"),
        ]
        for path, snippet in synthetic_ok:
            hits = scan_text_for_residuals(path, snippet)
            check(not hits, f"residual self-test false-positive on {path}: {snippet!r} -> {hits}")
    finally:
        _EXACT_EXEMPTION_COUNT = saved_count


def main() -> int:
    check(ROOT.name == "DS-UE-Workflow-plugin", "unexpected repository directory name")
    manifest = json.loads((STUDIO / "manifest.json").read_text(encoding="utf-8"))
    pkg = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
    counts = manifest["counts"]
    n_skills = counts["skills"]
    n_agents = counts["agents"]
    n_presets = counts["rolePresets"]
    n_delegating = counts["delegatingAgents"]
    n_hooks = counts["hooks"]
    n_scripts = counts["scripts"]
    n_specs = counts["studioTestSpecs"]
    source_commit = manifest["sourceCommit"]
    dsh_range = manifest["dshRange"]
    mcp_servers = manifest["mcpServers"]

    # ---- manifest schema --------------------------------------------------
    check(manifest.get("schema") == 2, f"manifest schema expected 2, got {manifest.get('schema')}")
    check(bool(re.fullmatch(r"[0-9a-f]{40}", str(source_commit))), "manifest sourceCommit 40-hex")
    check(n_agents == n_presets, "manifest agents == rolePresets")
    check(n_skills > 0 and n_agents > 0 and n_delegating > 0, "manifest counts positive")
    check(isinstance(mcp_servers, list) and len(mcp_servers) > 0, "manifest mcpServers non-empty")

    # ---- package and display metadata (manifest-driven) -------------------
    check(pkg.get("name") == "@adaseraph/dsh-ue-studio", "package name")
    check(pkg.get("version") == "2.0.0", f"package version expected 2.0.0, got {pkg.get('version')}")
    check(pkg.get("license") == "MIT", "package license is not MIT")
    check(pkg.get("type") == "module", "package type")
    check(pkg.get("engines", {}).get("dsh") == dsh_range, "engines.dsh matches manifest")
    pkg_desc = pkg.get("description", "")
    for token in (f"{n_skills} skills", f"{n_agents} role agents", f"{n_delegating} delegating", f"{len(mcp_servers)} optional HTTP MCP"):
        check(token in pkg_desc, f"package.json description missing {token!r}")
    check(bool(pkg.get("dsh", {}).get("bundle", {}).get("patch")), "missing dsh.bundle.patch")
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
            desc = meta.get("description", "")
            check(bool(meta.get("title")), f"{lang} title missing")
            check(bool(desc), f"{lang} description missing")
            check(str(n_skills) in desc, f"locale/{lang}.json missing skills count {n_skills}")
            check(str(n_agents) in desc, f"locale/{lang}.json missing agents count {n_agents}")
            check(str(n_delegating) in desc, f"locale/{lang}.json missing delegating count {n_delegating}")
            check("dsh-config" in desc, f"locale/{lang}.json missing dsh-config note")
            detail = meta.get("detail")
            check(bool(detail), f"{lang} detail missing")
            if detail:
                check((ROOT / detail).is_file(), f"{lang} detail path missing: {detail}")
                lines = [l for l in (ROOT / detail).read_text(encoding="utf-8").splitlines() if l.strip()]
                check(len(lines) == 1 and lines[0].startswith("!["), f"{detail} must contain one image line")
                m = re.search(r"\]\(([^)]+)\)", lines[0]) if lines else None
                check(bool(m and (ROOT / "docs" / m.group(1)).is_file()), f"{detail} image missing")

    # Cross-check root docs against manifest counts and sourceCommit.
    for doc_name in ("README.md", "README.zh-CN.md", "UPSTREAM.md", "CONVERSION.md"):
        doc_txt = (ROOT / doc_name).read_text(encoding="utf-8")
        check(source_commit in doc_txt, f"{doc_name} missing sourceCommit {source_commit}")
        for tok in (str(n_skills), str(n_agents), str(n_delegating), str(n_hooks), str(n_scripts), str(n_specs)):
            check(tok in doc_txt, f"{doc_name} missing manifest count {tok}")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    check("## 2.0.0" in changelog and source_commit in changelog, "CHANGELOG.md missing 2.0.0 entry")

    for svg in (ROOT / "icon.svg", ROOT / "docs" / "preview.svg"):
        try:
            root = ET.fromstring(svg.read_text(encoding="utf-8"))
            check(root.tag.endswith("svg"), f"{svg.name} is not SVG")
        except Exception as exc:  # noqa: BLE001
            check(False, f"{svg.name} is not well-formed SVG: {exc}")

    # ---- PR #1 lockfile & PR #2 environment preservation ------------------
    bp_pkg_path = STUDIO / "tools" / "blueprint-reader" / "package.json"
    bp_lock_path = STUDIO / "tools" / "blueprint-reader" / "package-lock.json"
    check(bp_pkg_path.is_file() and bp_lock_path.is_file(), "blueprint-reader manifests missing")
    if bp_pkg_path.is_file() and bp_lock_path.is_file():
        bp_pkg = json.loads(bp_pkg_path.read_text(encoding="utf-8"))
        bp_lock = json.loads(bp_lock_path.read_text(encoding="utf-8"))
        check(bp_pkg.get("dependencies", {}).get("htmlparser2") == "12.0.0", "PR #1 htmlparser2 == 12.0.0")
        pkgs_lock = bp_lock.get("packages", {})
        check(pkgs_lock.get("node_modules/domutils", {}).get("version") == "4.1.2", "PR #1 domutils == 4.1.2")
        check(pkgs_lock.get("node_modules/dom-serializer", {}).get("version") == "3.2.0", "PR #1 dom-serializer == 3.2.0")
        ov_pkg = ROOT / "scripts" / "overrides" / "tools" / "blueprint-reader" / "package.json"
        ov_lock = ROOT / "scripts" / "overrides" / "tools" / "blueprint-reader" / "package-lock.json"
        check(bp_pkg_path.read_bytes() == ov_pkg.read_bytes(), "PR #1 package.json matches override")
        check(bp_lock_path.read_bytes() == ov_lock.read_bytes(), "PR #1 package-lock.json matches override")
    env_json = ROOT / ".agents" / "environment.json"
    check(env_json.is_file(), "PR #2 .agents/environment.json missing")
    if env_json.is_file():
        check(isinstance(json.loads(env_json.read_text(encoding="utf-8")), dict), "PR #2 environment.json valid")
        agents_entries = [p.name for p in (ROOT / ".agents").iterdir()]
        check(agents_entries == ["environment.json"], f"unexpected files in repo .agents/: {agents_entries}")

    # ---- JS syntax & smoke ------------------------------------------------
    node = shutil.which("node")
    check(node is not None, "node not found on PATH")
    if node:
        js_files = [ROOT / "index.js", ROOT / "context.js"]
        for pattern in ("studio/tools/mcp/lib/*.mjs", "studio/tools/blueprint-reader/scripts/*.mjs",
                        "studio/tools/blueprint-reader/tests/*.mjs", "studio/tools/blueprint-reader/web/*.mjs"):
            js_files.extend(sorted(ROOT.glob(pattern)))
        for js in js_files:
            r = subprocess.run([node, "--check", str(js)], capture_output=True, text=True)
            check(r.returncode == 0, f"{js.relative_to(ROOT)} syntax: {r.stderr.strip()}")
        r = subprocess.run([node, str(ROOT / "tests" / "js_smoke.mjs")], capture_output=True, text=True)
        check(r.returncode == 0, f"JS smoke failed: {(r.stdout + r.stderr)[-500:]}")
    ctx = (ROOT / "context.js").read_text(encoding="utf-8")
    for token in ("DSH_UE_STUDIO_ROOT", "agent_preset", "ue-studio-", "DSH preflight", "read_file", "dsh-config", "als-agent-bridge", "8011..8029"):
        check(token in ctx, f"context.js misses {token!r}")

    # ---- Python AST syntax checks (zero .pyc written) ---------------------
    py_files = (
        sorted((ROOT / "scripts").glob("*.py"))
        + sorted((STUDIO / "tools").rglob("*.py"))
        + sorted((STUDIO / "skills").rglob("*.py"))
    )
    check(len(py_files) > 0, "no python files discovered")
    ast_errors = []
    for pf in py_files:
        try:
            ast.parse(pf.read_text(encoding="utf-8", errors="replace"), filename=str(pf))
        except SyntaxError as exc:
            ast_errors.append(f"{pf.relative_to(ROOT)}:{exc.lineno}: {exc.msg}")
    check(not ast_errors, f"Python AST syntax errors: {ast_errors[:5]}")

    # ---- bash -n checks & unquoted $DSH_UE_STUDIO_ROOT check --------------
    bash = None
    for candidate in (r"C:\Program Files\Git\bin\bash.exe", r"C:\Program Files\Git\usr\bin\bash.exe"):
        if Path(candidate).is_file():
            bash = candidate
            break
    if not bash:
        bash = shutil.which("bash")
    check(bash is not None, "bash not found on PATH")
    if bash:
        sh_files = []
        for pattern in ("studio/hooks/*.sh", "studio/scripts/*.sh", "studio/skills/studio-doctor/*.sh",
                        "studio/tools/mcp/*.sh", "studio/tools/mcp/tests/*.sh", "studio/tools/migration/*.sh",
                        "studio/tools/anim-dump/tests/*.sh"):
            sh_files.extend(sorted(ROOT.glob(pattern)))
        for sf in sh_files:
            r = subprocess.run([bash, "-n", str(sf)], capture_output=True, text=True)
            check(r.returncode == 0, f"bash -n failed for {sf.relative_to(ROOT)}: {r.stderr.strip()}")
        unquoted_root: list[str] = []
        for sf in sorted(STUDIO.rglob("*")):
            if sf.suffix.lower() not in {".sh", ".bash"} or not sf.is_file():
                continue
            for lineno, line in enumerate(sf.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                if line.lstrip().startswith("#") or "$DSH_UE_STUDIO_ROOT" not in line:
                    continue
                in_sq = in_dq = False
                j = 0
                while j < len(line):
                    ch = line[j]
                    if ch == "\\" and not in_sq and j + 1 < len(line):
                        j += 2
                        continue
                    if ch == "'" and not in_dq:
                        in_sq = not in_sq
                        j += 1
                        continue
                    if ch == '"' and not in_sq:
                        in_dq = not in_dq
                        j += 1
                        continue
                    if not in_sq and not in_dq and line.startswith("$DSH_UE_STUDIO_ROOT", j):
                        unquoted_root.append(f"{sf.relative_to(ROOT)}:{lineno}")
                        break
                    j += 1
        check(not unquoted_root, f"unquoted $DSH_UE_STUDIO_ROOT in shell script(s): {unquoted_root[:5]}")

    # ---- skills -----------------------------------------------------------
    required_top = {"name", "description", "user-invocable", "metadata", "disable-model-invocation"}
    skill_dirs = sorted(p for p in (STUDIO / "skills").iterdir() if p.is_dir())
    check(len(skill_dirs) == n_skills, f"skill directory count {len(skill_dirs)} != manifest {n_skills}")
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
        check(isinstance(meta.get("description"), str) and meta["description"].strip(), f"missing description: {name}")
        check(meta.get("user-invocable") is True, f"skill not user-invocable: {name}")
        check(isinstance(meta.get("metadata"), dict), f"skill metadata not a mapping: {name}")
        check(set(meta) <= required_top, f"unsupported DSH frontmatter keys in {name}: {set(meta) - required_top}")
        if "DSH preflight" in body:
            preflights.append(name)
        for md_file in sorted(skill_dir.rglob("*.md")):
            md_txt = body if md_file == p else md_file.read_text(encoding="utf-8", errors="replace")
            for forbidden in ("$ARGUMENTS", "${ARGUMENTS}", "CLAUDE_SKILL_DIR"):
                check(forbidden not in md_txt, f"unconverted {forbidden} in {md_file.relative_to(ROOT)}")
            for i, line in enumerate(md_txt.splitlines()):
                if not is_fenced(md_txt, i) and re.match(r"^!\s*`", line):
                    check(False, f"unconverted prelude in {md_file.relative_to(ROOT)}: {line[:80]}")
                    break
        if skill_dir.name in ("setup-mcp", "studio-doctor"):
            check(meta.get("metadata", {}).get("dsh-adaptation") is True, f"missing DSH override for {skill_dir.name}")
            check(meta.get("metadata", {}).get("portability") == "studio", f"missing metadata.portability for {skill_dir.name}")
    check(len(seen) == n_skills, f"unique skill count {len(seen)} != manifest {n_skills}")
    check(sorted(preflights) == manifest["skillsWithDSHPreflight"], "preflight skill list differs")
    check(len(preflights) == counts["skillsWithDSHPreflight"], "preflight count matches manifest")

    # studio-doctor must use dynamic manifest counts, not hardcoded 162/49.
    doctor_md = (STUDIO / "skills" / "studio-doctor" / "SKILL.md").read_text(encoding="utf-8")
    check("manifest.json" in doctor_md, "studio-doctor SKILL.md references manifest.json")
    check(not re.search(r"\b162\b|\b49\b", doctor_md), "studio-doctor SKILL.md contains stale hardcoded 162/49")

    # skills-index.json matches manifest count & DSH paths.
    sidx = json.loads((STUDIO / "docs" / "skills-index.json").read_text(encoding="utf-8"))
    check(len(sidx.get("skills", [])) == n_skills, "skills-index.json count matches manifest")
    check(".claude/" not in json.dumps(sidx), "skills-index.json free of .claude/ paths")

    # STUDIO.md checks.
    check((STUDIO / "STUDIO.md").is_file(), "missing STUDIO.md")
    studio_md = (STUDIO / "STUDIO.md").read_text(encoding="utf-8")
    check("{{" not in studio_md, "STUDIO.md contains a DSH prompt variable opener")
    check(f"{n_agents} coordinated DSH role presets" in studio_md, f"STUDIO.md reflects {n_agents} agents")
    check("48 coordinated" not in studio_md, "STUDIO.md still claims 48 subagents")
    check("guarded by `/studio-doctor wiring`" not in studio_md, "STUDIO.md still claims old doctor wiring check")
    check("DSH permissions and approvals govern tool use" in studio_md, "STUDIO.md DSH enforcement note")
    n_ue_knowledge = sum(1 for s in manifest["skills"] if s.startswith("ue-") or s == "ue5-mcp")
    check(f"{n_ue_knowledge} Unreal knowledge skills" in studio_md, f"STUDIO.md reflects {n_ue_knowledge} Unreal knowledge skills")
    check("81 Unreal knowledge skills" not in studio_md, "STUDIO.md still contains stale 81 Unreal knowledge skills")
    ue_preset_txt = (ROOT / "presets" / "ue-studio.patch.yml").read_text(encoding="utf-8")
    check(f"{n_ue_knowledge} Unreal knowledge skills" in ue_preset_txt, f"presets/ue-studio.patch.yml reflects {n_ue_knowledge} Unreal knowledge skills")
    check("81 Unreal knowledge skills" not in ue_preset_txt, "presets/ue-studio.patch.yml still contains stale 81 Unreal knowledge skills")
    check("{{" not in (STUDIO / "skills" / "start" / "SKILL.md").read_text(encoding="utf-8"),
          "start skill prompt contains DSH variable opener")

    # benui-specifiers/ completeness check (11 expected non-empty Markdown files).
    benui_dir = STUDIO / "skills" / "ue-cpp-foundations" / "references" / "benui-specifiers"
    expected_benui = {
        "README.md", "command-line-args.md", "uclass.md", "uenum-umeta.md",
        "ufunction.md", "uinterface.md", "uparam.md", "uproperty-decorators.md",
        "uproperty-editor.md", "uproperty-logic.md", "ustruct.md",
    }
    actual_benui = {p.name for p in benui_dir.glob("*.md") if p.is_file() and p.stat().st_size > 0} if benui_dir.is_dir() else set()
    check(actual_benui == expected_benui, f"benui-specifiers mismatch: missing={sorted(expected_benui - actual_benui)} extra={sorted(actual_benui - expected_benui)}")

    # ---- studio-tests/ catalog drift & DSH adaptation ---------------------
    st_dir = STUDIO / "studio-tests"
    check((st_dir / "AGENTS.md").is_file(), "studio-tests/AGENTS.md present")
    check(not (st_dir / "CLAUDE.md").exists(), "studio-tests/CLAUDE.md absent")
    cat_path = st_dir / "catalog.yaml"
    check(cat_path.is_file(), "studio-tests/catalog.yaml present")
    if cat_path.is_file():
        cat = load_yaml(cat_path.read_text(encoding="utf-8"))
        cat_skills = cat.get("skills") or []
        cat_agents = cat.get("agents") or []
        skill_entries = {e["name"]: e for e in cat_skills if isinstance(e, dict) and e.get("name")}
        agent_entries = {e["name"]: e for e in cat_agents if isinstance(e, dict) and e.get("name")}
        check(len(skill_entries) == len(cat_skills) == n_skills, f"catalog.yaml skills {len(skill_entries)} != {n_skills}")
        check(len(agent_entries) == len(cat_agents) == n_agents, f"catalog.yaml agents {len(agent_entries)} != {n_agents}")
        check(len(skill_entries) + len(agent_entries) == n_specs, "catalog.yaml total == manifest studioTestSpecs")
        check(set(skill_entries) == set(manifest["skills"]), "catalog.yaml skills match manifest with 0 drift")
        check(set(agent_entries) == {a["name"] for a in manifest["agents"]}, "catalog.yaml agents match manifest with 0 drift")
        for group_name, mapping in (("skill", skill_entries), ("agent", agent_entries)):
            for entry_name, entry in mapping.items():
                spec_rel = entry.get("spec")
                check(bool(spec_rel), f"catalog.yaml {group_name} {entry_name} has null/empty spec")
                if spec_rel:
                    spec_path = STUDIO / spec_rel if str(spec_rel).startswith("studio-tests/") else st_dir / spec_rel
                    check(spec_path.is_file(), f"catalog.yaml missing spec file: {spec_rel}")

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
    check(len(role_rows) == n_presets, f"{n_presets} role presets")
    role_ids = [r["config"]["id"] for r in role_rows]
    check(sorted(role_ids) == sorted(a["preset"] for a in manifest["agents"]), "role preset inventory")
    allowed_cfg_keys = {"id", "name", "description", "order", "plugins"}
    for pr in preset_rows:
        extra = set(pr.get("config", {})) - allowed_cfg_keys
        check(not extra, f"unsupported PresetDefinition keys in {pr.get('id')}: {extra}")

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
        check(str(n_skills) in r["config"].get("description", "") and str(n_agents) in r["config"].get("description", ""),
              "root preset description matches manifest counts")
        plugins = flatten_plugins(r)
        root_names = {p.get("name") for p in plugins}
        check("studio-context" in [p.get("id") for p in plugins], "root lacks studio-context")
        check(f"{pkg['name']}/context" in root_names, "root lacks local context plugin")
        sf = [p for p in plugins if p.get("name") == "@deepseek-ai/dsh-skill-filesystem"]
        check(len(sf) == 1, "root skill filesystem provider count")
        if sf:
            dirs = sf[0].get("config", {}).get("customSkillDirs", [])
            check(len(dirs) == 1 and "studio" in str(dirs[0]) and "'skills'" in str(dirs[0]), "root studio skill path")
            check("@deepseek-ai" not in str(dirs[0]), "root skill path must not resolve DSH package")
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

    delegating_found = 0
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
        check("studio-context" in ids, f"{name} lacks studio-context")
        check("tool-fs" in ids and "tool-fs-search" in ids, f"{name} lacks file tools")
        check("tool-skill" in ids, f"{name} lacks skill tool")
        sf = [p for p in plugins if p.get("name") == "@deepseek-ai/dsh-skill-filesystem"]
        check(len(sf) == 1, f"{name} skill filesystem count")
        if sf:
            check("studio" in str(sf[0].get("config", {}).get("customSkillDirs")), f"{name} skill path")
            check("@deepseek-ai" not in str(sf[0].get("config", {}).get("customSkillDirs")), f"{name} skill path DSH ref")
            check(sf[0].get("config", {}).get("watch") is False, f"{name} skill watcher should be off")
        check(bool({"tool-bash", "tool-pwsh"} & set(ids)) == agent["bash"], f"{name} shell tool mapping")
        check(("tool-web" in ids) == (agent["webSearch"] or agent["webFetch"]), f"{name} web tool mapping")
        sub = [p for p in plugins if p.get("name") == "@deepseek-ai/dsh-tool-subagent"
               and p.get("config", {}).get("toolName") == "subagent"]
        check(bool(sub) == agent["agentTool"], f"{name} Agent-tool mapping")
        if sub:
            delegating_found += 1
            check(set(sub[0].get("config", {}).get("allowedAgentPresets", [])) == set(role_ids), f"{name} subagent allowlist")
            check(sub[0].get("config", {}).get("maxDepth") == 3, f"{name} subagent depth")
        persona_row = next((p for p in plugins if p.get("name") == "@deepseek-ai/dsh-persona"), None)
        persona_txt = (persona_row or {}).get("config", {}).get("prefix", "")
        check("## DSH Runtime Constraints" in persona_txt, f"{name} persona lacks DSH Runtime Constraints")
        rel_agents = agent.get("relatedAgents") or []
        if rel_agents:
            card_txt = (STUDIO / "agents" / f"{name}.md").read_text(encoding="utf-8")
            check(persona_txt.count("**Related role agent(s) to delegate to:**") == 1,
                  f"{name} preset should contain exactly one Related role agent note")
            check(card_txt.count("**Related role agent(s) to delegate to:**") == 1,
                  f"{name} role card should contain exactly one Related role agent note")
        if name == "anim-blueprint-architect":
            check(rel_agents == ["ue-blueprint-specialist"],
                  f"anim-blueprint-architect relatedAgents expected ['ue-blueprint-specialist'], got {rel_agents!r}")
    check(delegating_found == n_delegating, f"delegating presets {delegating_found} != manifest {n_delegating}")

    # ---- runtime shape & banned/required files ----------------------------
    for d in ("skills", "agents", "docs", "scripts", "hooks", "engine-reference",
              "workflow-docs", "tools", "templates", "rules", "studio-tests", "upstream-docs"):
        check((STUDIO / d).is_dir(), f"missing runtime dir studio/{d}")
    for banned_path in (
        STUDIO / ".claude", STUDIO / ".mcp.json", ROOT / ".mcp.json",
        STUDIO / "settings.json", STUDIO / "settings.local.json", STUDIO / "statusline.sh",
        STUDIO / "workflow-docs" / "CLAUDE.md", STUDIO / "docs" / "CLAUDE-local-template.md",
        STUDIO / "studio-tests" / "CLAUDE.md",
    ):
        check(not banned_path.exists(), f"banned file/dir exists: {banned_path.relative_to(ROOT)}")
    for non_up in sorted(STUDIO.rglob("CLAUDE.md")) + sorted(STUDIO.rglob("CLAUDE.local.md")):
        check(False, f"non-upstream CLAUDE instruction file exists: {non_up.relative_to(ROOT)}")
    for req_path in (
        STUDIO / "workflow-docs" / "P0_TRACEABILITY_MATRIX.md",
        STUDIO / "workflow-docs" / "DOCS-CONVENTIONS.md",
        STUDIO / "docs" / "AGENTS-local-template.md",
        STUDIO / "studio-tests" / "AGENTS.md",
    ):
        check(req_path.is_file(), f"required v2.0.0 file missing: {req_path.relative_to(ROOT)}")
    for banned in ("node_modules", "Intermediate", "Binaries", ".git", "__pycache__"):
        found = [p for p in STUDIO.rglob(banned) if p.is_dir() and ".git" not in p.parts]
        check(not found, f"unexpected runtime directory named {banned}: {found[:2]}")
    banned_ext = {".dll", ".exe", ".pdb", ".so", ".dylib", ".uasset", ".umap", ".pyc"}
    big = [p for p in STUDIO.rglob("*") if p.is_file() and p.suffix.lower() in banned_ext]
    check(not big, f"unexpected binary/pyc runtime files: {big[:3]}")
    check(len(list((STUDIO / "agents").glob("*.md"))) == n_agents, "role-card count matches manifest")
    check(len(list((STUDIO / "hooks").glob("*.sh"))) == n_hooks, "hooks count matches manifest")
    check(sum(1 for p in (STUDIO / "scripts").iterdir() if p.is_file()) == n_scripts, "scripts count matches manifest")

    # ---- upstream-docs verbatim guard -------------------------------------
    for fname in ("LICENSE", "CHANGELOG.md", "UPGRADING.md", "CONTRIBUTING.md", "SECURITY.md"):
        up = STUDIO / "upstream-docs" / fname
        check(up.is_file(), f"missing studio/upstream-docs/{fname}")
        if up.is_file():
            utxt = up.read_text(encoding="utf-8", errors="replace")
            check("DSH_UE_STUDIO_ROOT" not in utxt, f"upstream-docs/{fname} mutated with DSH_UE_STUDIO_ROOT")
            check("DeepSeek Harness Game Studios" not in utxt, f"upstream-docs/{fname} corrupted")

    # ---- rights & notices -------------------------------------------------
    restricted = ("Keep the host repository private", "no commercial redistribution")
    for p in (ROOT / "README.md", ROOT / "README.zh-CN.md", STUDIO / "STUDIO.md", STUDIO / "docs" / "ue-skill-map.md"):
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
    notices = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    for token in ("Donchitos", "VibeUE", "BlueprintDumpTool", "AnimLoco", "MIT", "2026-12-15", source_commit):
        check(token in notices, f"THIRD_PARTY_NOTICES.md missing {token}")

    # ---- MCP rows ---------------------------------------------------------
    host_doc = load_yaml((ROOT / "cordis.patch.yml").read_text(encoding="utf-8"))
    host_rows = inserted_rows(host_doc)
    mcp = [r for r in host_rows if r.get("name") == "@deepseek-ai/dsh-mcp-manager/server"]
    check(len(mcp) == 3, f"expected 3 disabled HTTP MCP server rows, got {len(mcp)}")
    check([r.get("config", {}).get("serverName") for r in mcp] == mcp_servers, "cordis MCP names match manifest")
    check(set(mcp_servers) == {"unreal-mcp", "animloco", "als-agent-bridge"}, "MCP server set")
    check(all(r.get("disabled") is True for r in mcp), "MCP rows must default off")
    check(all(r.get("config", {}).get("transport") == "streamable-http" for r in mcp), "MCP rows streamable-http")
    check(any(r.get("name") == "@adaseraph/dsh-ue-studio" for r in host_rows), "missing runtime host row")

    # ---- Zero-Claude-residual gate + mask liveness + anti-vacuity self-test
    for mask_path, mask_cat, _ in _SCOPED_LINE_MASKS:
        check((ROOT / mask_path).is_file(), f"dead _SCOPED_LINE_MASKS path ({mask_cat}): {mask_path}")
    run_residual_self_test()
    residual_hits: list[tuple[str, int, str, str]] = []
    scan_files: list[Path] = []
    for base in (STUDIO, ROOT / "presets", ROOT / "locale", ROOT / "docs"):
        scan_files.extend(p for p in sorted(base.rglob("*")) if p.is_file() and p.suffix.lower() in _SCAN_EXTS)
    for root_file in ("context.js", "index.js", "cordis.patch.yml", "package.json", "index.json",
                      "README.md", "README.zh-CN.md", "UPSTREAM.md", "CONVERSION.md", "CHANGELOG.md", "CONTRIBUTING.md"):
        rf = ROOT / root_file
        if rf.is_file():
            scan_files.append(rf)
    scanned_rel = {p.relative_to(ROOT).as_posix() for p in scan_files}
    for cli_doc in ("docs/CLI-WORKFLOW.md", "docs/CLI-WORKFLOW.zh-CN.md"):
        check((ROOT / cli_doc).is_file(), f"missing CLI workflow doc: {cli_doc}")
        check(cli_doc in scanned_rel, f"zero-residual gate did not scan {cli_doc}")
    for p in scan_files:
        rel = p.relative_to(ROOT).as_posix()
        if _is_legal_or_history_path(rel):
            continue
        residual_hits.extend(scan_text_for_residuals(rel, p.read_text(encoding="utf-8", errors="replace")))
    check(
        not residual_hits,
        f"zero-Claude-residual gate found {len(residual_hits)} hit(s): {residual_hits[:10]}",
    )

    # ---- Offline tool test suites (zero .pyc in repo!) --------------------
    env_py = os.environ.copy()
    env_py["PYTHONDONTWRITEBYTECODE"] = "1"
    env_py["DSH_UE_STUDIO_ROOT"] = str(STUDIO).replace("\\", "/")

    for rel_test in (
        "studio/tools/anim-build/tests/test_stage0_foundation.py",
        "studio/tools/anim-build/tests/test_m1_wrappers_and_cli.py",
        "studio/tools/anim-build/tests/test_clean_hub_p0_gates.py",
        "studio/tools/anim-build/tests/test_intake.py",
        "studio/tools/anim-build/tests/test_layering.py",
        "studio/tools/anim-build/tests/test_codex_01_gasp_core.py",
        "studio/tools/anim-build/tests/test_codex_02_gasp_parkour.py",
        "studio/tools/als-reconstruction/tests/test_gates.py",
    ):
        r = subprocess.run(
            [sys.executable, "-B", str(ROOT / rel_test)],
            cwd=ROOT, env=env_py, capture_output=True, text=True, timeout=120,
        )
        check(r.returncode == 0, f"offline suite failed: {rel_test}: {(r.stdout + r.stderr)[-500:]}")

    # Sandboxed copy for scenario-unreal (runs python3 -I, ignoring PYTHONDONTWRITEBYTECODE)
    # and ue-specifiers so zero .pyc files are written inside the repository.
    with tempfile.TemporaryDirectory(prefix="ue-studio-sandbox-") as sbx:
        sbx_studio = Path(sbx) / "studio"
        for sub in ("tools/scenario-unreal", "tools/ue-specifiers", "docs/templates", "engine-reference"):
            if (STUDIO / sub).is_dir():
                shutil.copytree(STUDIO / sub, sbx_studio / sub)
        env_sbx = env_py.copy()
        env_sbx["DSH_UE_STUDIO_ROOT"] = str(sbx_studio).replace("\\", "/")
        for rel_test in (
            "tools/scenario-unreal/tests/test_family_imports.py",
            "tools/ue-specifiers/tests/test_check_specifiers.py",
        ):
            r = subprocess.run(
                [sys.executable, "-B", str(sbx_studio / rel_test)],
                cwd=sbx_studio, env=env_sbx, capture_output=True, text=True, timeout=120,
            )
            check(r.returncode == 0, f"sandboxed suite failed: {rel_test}: {(r.stdout + r.stderr)[-500:]}")

    if bash:
        for rel_sh in (
            "studio/tools/mcp/tests/test-setup-mcp.sh",
            "studio/tools/anim-dump/tests/test-chooser-t3d.sh",
            "studio/tools/anim-dump/tests/test-dump-diff.sh",
            "studio/tools/anim-dump/tests/test-resolve-enums.sh",
        ):
            r = subprocess.run(
                [bash, str(ROOT / rel_sh)],
                cwd=ROOT, env=env_py, capture_output=True, text=True, timeout=120,
            )
            check(r.returncode == 0, f"shell suite failed: {rel_sh}: {(r.stdout + r.stderr)[-500:]}")

    # ---- Hook, script, doctor, gen-index & setup-mcp.sh adversarial smokes ---
    if bash:
        env = env_py.copy()
        env["DSH_UE_STUDIO_ROOT"] = str(STUDIO).replace("\\", "/")
        with tempfile.TemporaryDirectory(prefix="ue-studio-test-") as td:
            proj = Path(td) / "Project With Space"
            proj.mkdir()
            proj_a = Path(td) / "Project A"
            proj_a.mkdir()
            proj_b = Path(td) / "Project B"
            proj_b.mkdir()
            empty_proj = Path(td) / "Empty Space Project"
            empty_proj.mkdir()
            dsh_home = Path(td) / "dsh home"
            dsh_home.mkdir()
            env["DSH_HOME"] = str(dsh_home)
            shutil.copy2(STUDIO / "templates" / "project.yaml", proj / "project.yaml")
            (proj_a / "project.yaml").write_text("modes:\n  workflow: full\n  rigor: full\n", encoding="utf-8")
            (proj_b / "project.yaml").write_text("modes:\n  workflow: minimal\n  rigor: minimal\n", encoding="utf-8")
            (proj / "Game.uproject").write_text(
                json.dumps({"FileVersion": 3, "EngineAssociation": "5.8",
                            "Plugins": [{"Name": "ModelContextProtocol", "Enabled": True}]}, indent=2),
                encoding="utf-8",
            )

            def run_in(cwd: Path, cmd: list[str], timeout: int = 90, stdin_txt: str = "{}", run_env=None):
                return subprocess.run(
                    cmd, cwd=cwd, env=run_env if run_env is not None else env, capture_output=True, text=True,
                    encoding="utf-8", errors="replace", timeout=timeout, input=stdin_txt,
                )

            # Hook CLI port isolation + adversarial bypass checks (validate-animloco-mcp.sh).
            val_hook = str(STUDIO / "hooks" / "validate-animloco-mcp.sh")
            for port, expect_rc in ((8011, 0), (8017, 0), (8029, 0), (8000, 2), (8010, 2), (8030, 2)):
                r = run_in(proj, [bash, val_hook, "--command", f"UnrealEditor.exe Game.uproject -ModelContextProtocolPort={port}"])
                check(r.returncode == expect_rc, f"validate-animloco-mcp port {port}: got {r.returncode}, expected {expect_rc}")
            pwn_marker = Path(td) / "pwned"
            adv_cli_blocks = [
                ("lowercase port", "UnrealEditor.exe -modelcontextprotocolport=8000"),
                ("trailing alpha", "UnrealEditor.exe -ModelContextProtocolPort=8017abc"),
                ("leading zero", "UnrealEditor.exe -ModelContextProtocolPort=08017"),
                ("empty port", "UnrealEditor.exe -ModelContextProtocolPort="),
                ("negative port", "UnrealEditor.exe -ModelContextProtocolPort=-8017"),
                ("second port 8000", "UnrealEditor.exe -ModelContextProtocolPort=8017 -ModelContextProtocolPort=8000"),
                ("conflicting ports", "UnrealEditor.exe -ModelContextProtocolPort=8011 -ModelContextProtocolPort=8017"),
                ("build spoof", "Build.bat Proj -Module=AnimBuildRuntimeFake -Module=AnimBuildEditorFake -WaitMutexFake -NoHotReloadFromIDEFake"),
                ("RunUAT.bat missing NoHotReload", "RunUAT.bat BuildPlugin -Module=AnimBuildRuntime -Module=AnimBuildEditor -WaitMutex"),
                ("RunUAT.bat missing Editor", "RunUAT.bat BuildPlugin -Module=AnimBuildRuntime -Module"),
                ("runuat.bat lowercase", "runuat.bat buildplugin -Plugin=AnimLoco.uplugin"),
                ("RunUAT.cmd", "RunUAT.cmd BuildPlugin -Plugin=AnimLoco.uplugin"),
                ("RunUAT.exe", "RunUAT.exe BuildPlugin -Plugin=AnimLoco.uplugin"),
                ("RunUAT.sh path", "/UE/Engine/Build/BatchFiles/RunUAT.sh BuildPlugin -Plugin=AnimLoco.uplugin"),
                ("taskkill IM spoof", "taskkill /F /IM UnrealEditor.exe -ModelContextProtocolPort=8017"),
                ("taskkill.exe IM", "taskkill.exe /F /IM UnrealEditor.exe"),
                ("taskkill fullwinpath IM", r"C:\Windows\System32\taskkill.exe /IM UnrealEditor.exe"),
                ("taskkill IM colon spoof", "taskkill /F /IM:UnrealEditor.exe -ModelContextProtocolPort=8017"),
                ("taskkill FI chained echo", 'taskkill /F /FI "IMAGENAME eq UnrealEditor.exe" && echo -ModelContextProtocolPort=8017'),
                ("Stop-Process semicolon echo", "Stop-Process -Name UnrealEditor -Force; echo -ModelContextProtocolPort=8017"),
                ("comment port spoof", "Stop-Process -Name UnrealEditor # -ModelContextProtocolPort=8017"),
                ("safe_ubt bad port", "python3 -B safe_ubt_build.py --project Game.uproject --engine /UE_5.8 --port 8000 --module AnimBuildRuntime --module AnimBuildEditor"),
                ("safe_ubt missing editor mod", "python3 -B safe_ubt_build.py --project Game.uproject --engine /UE_5.8 --port 8017 --module AnimBuildRuntime"),
                ("safe_ubt module spoof", "python3 -B safe_ubt_build.py --project Game.uproject --engine /UE_5.8 --port 8017 --module AnimBuildRuntimeFake --module AnimBuildEditor"),
                ("cmd subst port", f"UnrealEditor.exe -ModelContextProtocolPort=$(touch '{pwn_marker}')"),
                ("comment line then RunUAT", "# innocent comment\nRunUAT.bat BuildPlugin -Plugin=AnimLoco.uplugin"),
                ("comment line then taskkill", "# comment\ntaskkill /F /IM UnrealEditor.exe"),
                ("quoted hash then RunUAT", 'echo "item #1" && RunUAT.bat BuildPlugin -Plugin=AnimLoco.uplugin'),
                ("inline comment then RunUAT", "echo ok # note\nRunUAT.bat BuildPlugin -Plugin=AnimLoco.uplugin"),
                ("midword hash then taskkill", "echo foo#bar; taskkill.exe /F /IM UnrealEditor.exe"),
                ("url hash semicolon RunUAT", 'echo "http://example.com/#frag"; RunUAT.bat BuildPlugin -Plugin=AnimLoco.uplugin'),
                ("url hash && taskkill", 'echo "http://example.com/#frag" && taskkill /F /IM UnrealEditor.exe'),
                ("sq hash pipe taskkill", "echo 'a # b' | taskkill /F /IM UnrealEditor.exe"),
                ("comment line then safe_ubt bad port", "# note\npython3 safe_ubt_build.py --port 8000 --module AnimBuildRuntime --module AnimBuildEditor"),
                ("safe_ubt raw -Module=Other", "python3 safe_ubt_build.py --project D:/Game/Game.uproject --engine D:/UE_5.8 --port 8011 --module AnimBuildRuntime --module AnimBuildEditor -Module=Other"),
                ("safe_ubt quoted --port=8000", 'python3 safe_ubt_build.py --project D:/Game/Game.uproject --engine D:/UE_5.8 "--port=8000" --module AnimBuildRuntime --module AnimBuildEditor'),
                ("safe_ubt quoted --port 8000", "python3 safe_ubt_build.py --project D:/Game/Game.uproject --engine D:/UE_5.8 '--port' '8000' --module AnimBuildRuntime --module AnimBuildEditor"),
                ("safe_ubt valid + trailing --port", "python3 safe_ubt_build.py --project D:/Game/Game.uproject --engine D:/UE_5.8 --port 8017 --module AnimBuildRuntime --module AnimBuildEditor --port"),
                ("Stop-Process single & echo", "Stop-Process -Name UnrealEditor -Force & echo -ModelContextProtocolPort=8017"),
                ("taskkill /IM quoted tight", 'taskkill /F /IM"UnrealEditor.exe" -ModelContextProtocolPort=8017'),
                ("taskkill /FI WINDOWTITLE", 'taskkill /F /FI "WINDOWTITLE eq UnrealEditor*" -ModelContextProtocolPort=8017'),
                # Iteration 5 regression guards: 1A (RunUAT flags containing n/\ before BuildPlugin)
                ("RunUAT -NoP4 BuildPlugin", "RunUAT.bat -NoP4 BuildPlugin -Plugin=AnimLoco.uplugin"),
                ("RunUAT -unattended BuildPlugin", "RunUAT.bat -unattended BuildPlugin -Plugin=AnimLoco.uplugin"),
                ("RunUAT -nop4 BuildPlugin", "RunUAT.bat -nop4 BuildPlugin -Plugin=AnimLoco.uplugin"),
                ("RunUAT -nocompile BuildPlugin", "RunUAT.bat -nocompile BuildPlugin -Plugin=AnimLoco.uplugin"),
                ("RunUAT -TargetPlatform=Win64 BuildPlugin", "RunUAT.bat -TargetPlatform=Win64 BuildPlugin -Plugin=AnimLoco.uplugin"),
                ("RunUAT -Plugin backslash BuildPlugin", r"RunUAT.bat -Plugin=C:\AnimLoco.uplugin BuildPlugin"),
                ("RunUAT -ScriptsForProject BuildPlugin", r'RunUAT.bat -ScriptsForProject="C:\Games\MyGame\MyGame.uproject" BuildPlugin'),
                ("RunUAT.sh -nop4 BuildPlugin", "/UE/Engine/Build/BatchFiles/RunUAT.sh -nop4 BuildPlugin -Plugin=AnimLoco.uplugin"),
                # Iteration 5 regression guards: 1B ($(...) and backtick sub-segment extraction)
                ("subst Stop-Process launder", "echo $(Stop-Process -Name UnrealEditor -Force) -ModelContextProtocolPort=8017"),
                ("dq subst Stop-Process launder", 'echo "$(Stop-Process -Name UnrealEditor -Force)" -ModelContextProtocolPort=8017'),
                ("backtick Stop-Process launder", "echo `Stop-Process -Name UnrealEditor -Force` -ModelContextProtocolPort=8017"),
                ("VAR=subst Stop-Process launder", "VAR=$(Stop-Process -Name UnrealEditor -Force) echo -ModelContextProtocolPort=8017"),
                ("subst RunUAT launder", "echo $(RunUAT.bat BuildPlugin -Plugin=Foo.uplugin) -Module=AnimBuildRuntime -Module=AnimBuildEditor -WaitMutex -NoHotReloadFromIDE"),
                ("subst Build.bat launder", "echo $(Build.bat MyTarget) -Module=AnimBuildRuntime -Module=AnimBuildEditor -WaitMutex -NoHotReloadFromIDE"),
                ("subst safe_ubt launder", "echo $(python3 safe_ubt_build.py --project P.uproject) --module AnimBuildRuntime --module AnimBuildEditor"),
                ("nested subst Stop-Process", "echo $(echo $(Stop-Process -Name UnrealEditor -Force)) -ModelContextProtocolPort=8017"),
                ("nested backtick Stop-Process", "echo `echo \\`Stop-Process -Name UnrealEditor -Force\\`` -ModelContextProtocolPort=8017"),
                # Iteration 5 regression guards: 1C (hoisted --port, full token dequoting, --por abbrev)
                ("safe_ubt raw + --port 8000", "python3 safe_ubt_build.py -Module=AnimBuildRuntime -Module=AnimBuildEditor -WaitMutex -NoHotReloadFromIDE --port 8000"),
                ("safe_ubt raw + --port=8000", "python3 safe_ubt_build.py -Module=AnimBuildRuntime -Module=AnimBuildEditor -WaitMutex -NoHotReloadFromIDE --port=8000"),
                ("safe_ubt partial quote \"--port\"=8000", 'python3 safe_ubt_build.py --project P.uproject --module AnimBuildRuntime --module AnimBuildEditor --port 8017 "--port"=8000'),
                ("safe_ubt partial quote --port\"=8000\"", 'python3 safe_ubt_build.py --project P.uproject --module AnimBuildRuntime --module AnimBuildEditor --port 8017 --port"=8000"'),
                ("safe_ubt empty dq --port\"\" 8000", 'python3 safe_ubt_build.py --project P.uproject --module AnimBuildRuntime --module AnimBuildEditor --port 8017 --port"" 8000'),
                ("safe_ubt midquote --\"port\"=8000", 'python3 safe_ubt_build.py --project P.uproject --module AnimBuildRuntime --module AnimBuildEditor --port 8017 --"port"=8000'),
                ("safe_ubt midquote --po\"\"rt 8000", 'python3 safe_ubt_build.py --project P.uproject --module AnimBuildRuntime --module AnimBuildEditor --port 8017 --po""rt 8000'),
                ("safe_ubt escaped eq --port\\=8000", r"python3 safe_ubt_build.py --project P.uproject --module AnimBuildRuntime --module AnimBuildEditor --port 8017 --port\=8000"),
                ("safe_ubt alone --\"port\"=8000", 'python3 safe_ubt_build.py --project P.uproject --module AnimBuildRuntime --module AnimBuildEditor --"port"=8000'),
                ("safe_ubt abbrev --por 8000", "python3 safe_ubt_build.py --project P.uproject --module AnimBuildRuntime --module AnimBuildEditor --port 8017 --por 8000"),
                ("safe_ubt abbrev --por=8000", "python3 safe_ubt_build.py --project P.uproject --module AnimBuildRuntime --module AnimBuildEditor --port 8017 --por=8000"),
                ("safe_ubt empty --port \"\"", 'python3 safe_ubt_build.py --project P.uproject --module AnimBuildRuntime --module AnimBuildEditor --port ""'),
                # Iteration 5 regression guards: 1D (R4-N1 dq continuation, taskkill /IM ""..."")
                ("dq line-cont RunUAT", '"RunUA\\\nT.bat" BuildPlugin -Plugin=AnimLoco.uplugin'),
                ("taskkill /IM double-dq", 'taskkill /F /IM ""UnrealEditor.exe"" -ModelContextProtocolPort=8017'),
                # Iteration 6 regression guards: case inside "$(...)" / $(...) / nested / (a|b) / process subst <(...) >(...)
                ("case in dq $(...) Stop-Process", 'echo "$(case a in a) Stop-Process -Name UnrealEditor -Force;; esac)" -ModelContextProtocolPort=8017'),
                ("case in dq $(...) multi-branch", 'echo "$(case b in a) echo ok;; b) Stop-Process -Name UnrealEditor -Force;; esac)" -ModelContextProtocolPort=8017'),
                ("case in $(...) RunUAT", "echo $(case a in a) RunUAT.bat BuildPlugin -Plugin=Foo.uplugin;; esac) -Module=AnimBuildRuntime -Module=AnimBuildEditor -WaitMutex -NoHotReloadFromIDE"),
                ("case in dq $(...) Build.bat", 'echo "$(case a in a) Build.bat MyTarget;; esac)" -Module=AnimBuildRuntime -Module=AnimBuildEditor -WaitMutex -NoHotReloadFromIDE'),
                ("case in dq $(...) safe_ubt", 'echo "$(case a in a) python3 safe_ubt_build.py --project P.uproject;; esac)" --module AnimBuildRuntime --module AnimBuildEditor'),
                ("nested case in dq $(...)", 'echo "$(case a in a) case b in b) Stop-Process -Name UnrealEditor -Force;; esac;; esac)" -ModelContextProtocolPort=8017'),
                ("case (a|b) in dq $(...)", 'echo "$(case a in (a|b) Stop-Process -Name UnrealEditor -Force;; esac)" -ModelContextProtocolPort=8017'),
                ("case quoted pat ) in dq $(...)", 'echo "$(case a in "a)"|b) Stop-Process -Name UnrealEditor -Force;; esac)" -ModelContextProtocolPort=8017'),
                ("case ;& in dq $(...)", 'echo "$(case a in a) Stop-Process -Name UnrealEditor -Force;& b) echo ok;; esac)" -ModelContextProtocolPort=8017'),
                ("case ;;& in dq $(...)", 'echo "$(case a in a) echo ok;;& a) Stop-Process -Name UnrealEditor -Force;; esac)" -ModelContextProtocolPort=8017'),
                ("case after then in dq $(...)", 'echo "$(if true; then case a in a) Stop-Process -Name UnrealEditor -Force;; esac; fi)" -ModelContextProtocolPort=8017'),
                ("case ; esac in dq $(...)", 'echo "$(case a in a) Stop-Process -Name UnrealEditor -Force; esac)" -ModelContextProtocolPort=8017'),
                ("case in f() { case }", 'echo "$(f() { case a in a) Stop-Process -Name UnrealEditor -Force;; esac; }; f)" -ModelContextProtocolPort=8017'),
                ("case in f(){ case }", 'echo "$(f(){ case a in a) Stop-Process -Name UnrealEditor -Force;; esac; }; f)" -ModelContextProtocolPort=8017'),
                ("case in f() case", 'echo "$(f() case a in a) Stop-Process -Name UnrealEditor -Force;; esac; f)" -ModelContextProtocolPort=8017'),
                ("case in function f { case }", 'echo "$(function f { case a in a) Stop-Process -Name UnrealEditor -Force;; esac; }; f)" -ModelContextProtocolPort=8017'),
                ("case in <(Stop-Process)", "cat <(case a in a) Stop-Process -Name UnrealEditor -Force;; esac) -ModelContextProtocolPort=8017"),
                ("proc subst <(Stop-Process)", "true <(Stop-Process -Name UnrealEditor -Force) -ModelContextProtocolPort=8017"),
                ("proc subst >(Stop-Process)", "echo ok >(Stop-Process -Name UnrealEditor -Force) -ModelContextProtocolPort=8017"),
                ("proc subst <(RunUAT.bat)", "true <(RunUAT.bat BuildPlugin -Plugin=Foo.uplugin) -Module=AnimBuildRuntime -Module=AnimBuildEditor -WaitMutex -NoHotReloadFromIDE"),
                ("proc subst <(Build.bat)", "true <(Build.bat MyTarget) -Module=AnimBuildRuntime -Module=AnimBuildEditor -WaitMutex -NoHotReloadFromIDE"),
                ("proc subst <(safe_ubt)", "true <(python3 safe_ubt_build.py --project P.uproject) --module AnimBuildRuntime --module AnimBuildEditor"),
                # Iteration 7 regression guards: time -p/--/! & coproc [NAME] before case
                ("time -p case in dq $(...) Stop-Process", 'echo "$(time -p case a in a) Stop-Process -Name UnrealEditor -Force;; esac)" -ModelContextProtocolPort=8017'),
                ("time -- case in dq $(...) Stop-Process", 'echo "$(time -- case a in a) Stop-Process -Name UnrealEditor -Force;; esac)" -ModelContextProtocolPort=8017'),
                ("time -p -- case in dq $(...) Stop-Process", 'echo "$(time -p -- case a in a) Stop-Process -Name UnrealEditor -Force;; esac)" -ModelContextProtocolPort=8017'),
                ("time -p ! case in dq $(...) Stop-Process", 'echo "$(time -p ! case a in a) Stop-Process -Name UnrealEditor -Force;; esac)" -ModelContextProtocolPort=8017'),
                ("time -p case in dq $(...) RunUAT", 'echo "$(time -p case a in a) RunUAT.bat -NoP4 BuildPlugin;; esac)" -Module=AnimBuildRuntime -Module=AnimBuildEditor -WaitMutex -NoHotReloadFromIDE'),
                ("coproc case in dq $(...) Stop-Process", 'echo "$(coproc case a in a) Stop-Process -Name UnrealEditor -Force;; esac; wait)" -ModelContextProtocolPort=8017'),
                ("coproc NAME case in dq $(...) Stop-Process", 'echo "$(coproc MYP case a in a) Stop-Process -Name UnrealEditor -Force;; esac; wait)" -ModelContextProtocolPort=8017'),
                ("coproc NAME case in dq $(...) RunUAT", 'echo "$(coproc MYP case a in a) RunUAT.bat -NoP4 BuildPlugin;; esac; wait)" -Module=AnimBuildRuntime -Module=AnimBuildEditor -WaitMutex -NoHotReloadFromIDE'),
                # Iteration 7 regression guards: ANSI-C $'...' quoting
                ("ansi-c $'a\\')' in echo dq $(...) Stop-Process", "echo \"$(echo $'a\\')'; Stop-Process -Name UnrealEditor -Force)\" -ModelContextProtocolPort=8017"),
                ("ansi-c $'a\\'' in dq $(...) Stop-Process", "echo \"$(echo $'a\\''; Stop-Process -Name UnrealEditor -Force)\" -ModelContextProtocolPort=8017"),
                ("ansi-c $'a\\')' in case pat dq $(...)", "echo \"$(case \"a')\" in $'a\\')') Stop-Process -Name UnrealEditor -Force;; esac)\" -ModelContextProtocolPort=8017"),
                ("ansi-c $'a\\')' in dq $(...) RunUAT", "echo \"$(echo $'a\\')'; RunUAT.bat -NoP4 BuildPlugin)\" -Module=AnimBuildRuntime -Module=AnimBuildEditor -WaitMutex -NoHotReloadFromIDE"),
                ("ansi-c $'a\\'' in unquoted $(...) Stop-Process", "echo $(echo $'a\\''; Stop-Process -Name UnrealEditor -Force) -ModelContextProtocolPort=8017"),
                # Iteration 7 regression guards: heredocs <<EOF / <<'EOF' / <<-EOF / <<"EOF" / <<\EOF and <<<
                ("heredoc <<EOF w/ ) in dq $(...) Stop-Process", 'echo "$(cat <<EOF\n)\nEOF\nStop-Process -Name UnrealEditor -Force)" -ModelContextProtocolPort=8017'),
                ("heredoc <<'EOF' w/ ) in dq $(...) Stop-Process", "echo \"$(cat <<'EOF'\n)\nEOF\nStop-Process -Name UnrealEditor -Force)\" -ModelContextProtocolPort=8017"),
                ("heredoc <<-EOF w/ ) in dq $(...) Stop-Process", 'echo "$(cat <<-EOF\n\t)\n\tEOF\nStop-Process -Name UnrealEditor -Force)" -ModelContextProtocolPort=8017'),
                ('heredoc <<"EOF" w/ ) in dq $(...) Stop-Process', 'echo "$(cat <<"EOF"\n)\nEOF\nStop-Process -Name UnrealEditor -Force)" -ModelContextProtocolPort=8017'),
                (r"heredoc <<\EOF w/ ) in dq $(...) Stop-Process", 'echo "$(cat <<\\EOF\n)\nEOF\nStop-Process -Name UnrealEditor -Force)" -ModelContextProtocolPort=8017'),
                ("heredoc <<EOF w/ ) in unquoted $(...) Stop-Process", "echo $(cat <<EOF\n)\nEOF\nStop-Process -Name UnrealEditor -Force) -ModelContextProtocolPort=8017"),
                ("heredoc <<EOF w/ ) in case arm Stop-Process", 'echo "$(case a in a) cat <<EOF\n)\nEOF\nStop-Process -Name UnrealEditor -Force;; esac)" -ModelContextProtocolPort=8017'),
                ("heredoc <<EOF w/ ) RunUAT launder", 'echo "$(cat <<EOF\n)\nEOF\nRunUAT.bat -NoP4 BuildPlugin)" -Module=AnimBuildRuntime -Module=AnimBuildEditor -WaitMutex -NoHotReloadFromIDE'),
                ("heredoc <<EOF w/ ) safe_ubt launder", 'echo "$(cat <<EOF\n)\nEOF\npython3 safe_ubt_build.py --project P.uproject)" --module AnimBuildRuntime --module AnimBuildEditor'),
                ("unquoted heredoc w/ $(Stop-Process)", "cat <<EOF\n$(Stop-Process -Name UnrealEditor -Force)\nEOF"),
                ("unquoted heredoc w/ double-bs $(Stop-Process)", "cat <<EOF\n\\\\$(Stop-Process -Name UnrealEditor -Force)\nEOF"),
                ("herestring <<< w/ $(Stop-Process)", "cat <<< $(Stop-Process -Name UnrealEditor -Force) -ModelContextProtocolPort=8017"),
                # Iteration 7 regression guards: ${...} parameter expansions
                ("param ${x:-)} in dq $(...) Stop-Process", 'echo "$(echo ${x:-)}; Stop-Process -Name UnrealEditor -Force)" -ModelContextProtocolPort=8017'),
                ("param ${x/)/} in dq $(...) Stop-Process", 'echo "$(x="a)b"; echo ${x/)/}; Stop-Process -Name UnrealEditor -Force)" -ModelContextProtocolPort=8017'),
                ("param nested ${x:-${y:-)}} in dq $(...)", 'echo "$(echo ${x:-${y:-)}}; Stop-Process -Name UnrealEditor -Force)" -ModelContextProtocolPort=8017'),
                ('param ${x:-"}"} in dq $(...)', 'echo "$(echo ${x:-"}"}; Stop-Process -Name UnrealEditor -Force)" -ModelContextProtocolPort=8017'),
                (r"param ${x:-\}} in dq $(...)", 'echo "$(echo ${x:-\\}}; Stop-Process -Name UnrealEditor -Force)" -ModelContextProtocolPort=8017'),
                ("param ${x:-$(Stop-Process)} in dq $(...)", 'echo "$(echo ${x:-$(Stop-Process -Name UnrealEditor -Force)})" -ModelContextProtocolPort=8017'),
                ("param ${x:-)} in unquoted $(...) Stop-Process", "echo $(echo ${x:-)}; Stop-Process -Name UnrealEditor -Force) -ModelContextProtocolPort=8017"),
                ("param ${x:-)} RunUAT launder", 'echo "$(echo ${x:-)}; RunUAT.bat -NoP4 BuildPlugin)" -Module=AnimBuildRuntime -Module=AnimBuildEditor -WaitMutex -NoHotReloadFromIDE'),
                ("param ${x:-$(RunUAT)} in dq $(...)", 'echo "$(echo ${x:-$(RunUAT.bat -NoP4 BuildPlugin)})" -Module=AnimBuildRuntime -Module=AnimBuildEditor -WaitMutex -NoHotReloadFromIDE'),
                # Iteration 8 regression guards: double-quoted ${...} with single quotes
                ("dq param sq Stop-Process", 'echo "${x:-\'$(Stop-Process -Name UnrealEditor -Force)\'}"'),
                ("dq param sq RunUAT", 'echo "${x:-\'$(RunUAT.bat -NoP4 BuildPlugin)\'}"'),
                ("dq param sq Build.bat", 'echo "${x:-\'$(Build.bat MyTarget)\'}"'),
                ("dq param sq safe_ubt", 'echo "${x:-\'$(python3 safe_ubt_build.py --project P.uproject)\'}"'),
                ("dq param sq backtick Stop-Process", 'echo "${x:-\'`Stop-Process -Name UnrealEditor -Force`\'}"'),
                ("dq param sq nested param Stop-Process", 'echo "${x:-\'${y:-$(Stop-Process -Name UnrealEditor -Force)}\'}"'),
                ("dq param ansic literal ; Stop-Process", "echo \"${x:-$'a\\''}\"; Stop-Process -Name UnrealEditor -Force"),
                ("dq param :+ sq Stop-Process", 'echo "${x:+\'$(Stop-Process -Name UnrealEditor -Force)\'}"'),
                # Iteration 8 regression guards: same-line EOF) closing heredoc inside $(...)
                ("cmdsub EOF) ; Stop-Process", 'x="$(cat <<EOF\nhello\nEOF)"; Stop-Process -Name UnrealEditor -Force'),
                ("cmdsub EOF) ; RunUAT", 'x="$(cat <<EOF\nhello\nEOF)"; RunUAT.bat -NoP4 BuildPlugin'),
                ("cmdsub <<'EOF' EOF) ; Stop-Process", "x=\"$(cat <<'EOF'\nhello\nEOF)\"; Stop-Process -Name UnrealEditor -Force"),
                ("cmdsub <<-EOF tab EOF) ; Stop-Process", 'x="$(cat <<-EOF\n\thello\n\tEOF)"; Stop-Process -Name UnrealEditor -Force'),
                ("cmdsub nested B) then A) ; Stop-Process", 'echo "$(cat <<A\n$(cat <<B\nfoo\nB)\nA\n)"; Stop-Process -Name UnrealEditor -Force'),
                # Iteration 8 regression guards: unquoted heredoc backslash-newline continuation
                ("unq heredoc $\\n(Stop-Process)", "cat <<EOF\n$\\\n(Stop-Process -Name UnrealEditor -Force)\nEOF"),
                ("unq heredoc $\\n(RunUAT)", "cat <<EOF\n$\\\n(RunUAT.bat -NoP4 BuildPlugin)\nEOF"),
                ("unq heredoc $\\n(safe_ubt)", "cat <<EOF\n$\\\n(python3 safe_ubt_build.py --project P.uproject)\nEOF"),
                ("unq heredoc EO\\nF delim Stop-Process", "cat <<EOF\nhi\nEO\\\nF\nStop-Process -Name UnrealEditor -Force"),
                # Iteration 8 regression guards: ANSI-C heredoc delimiter <<$'...'
                ("hd <<$'E\\x4fF' w/ ) Stop-Process", "echo \"$(cat <<$'E\\x4fF'\n)\nEOF\nStop-Process -Name UnrealEditor -Force)\" -ModelContextProtocolPort=8017"),
                ("hd <<$'E\\117F' w/ ) Stop-Process", "echo \"$(cat <<$'E\\117F'\n)\nEOF\nStop-Process -Name UnrealEditor -Force)\" -ModelContextProtocolPort=8017"),
                ("hd <<$'E\\x4fF' w/ ) RunUAT", "echo \"$(cat <<$'E\\x4fF'\n)\nEOF\nRunUAT.bat -NoP4 BuildPlugin)\" -Module=AnimBuildRuntime -Module=AnimBuildEditor -WaitMutex -NoHotReloadFromIDE"),
                ("hd <<$'E\\x00OF' NUL trunc E Stop-Process", "echo \"$(cat <<$'E\\x00OF'\n)\nE\nStop-Process -Name UnrealEditor -Force)\" -ModelContextProtocolPort=8017"),
                # Iteration 8 regression guards: coproc quoted/mixed NAME
                ('coproc "MYP" case Stop-Process', 'echo "$(coproc "MYP" case a in a) Stop-Process -Name UnrealEditor -Force;; esac; wait)" -ModelContextProtocolPort=8017'),
                ("coproc 'MYP' case Stop-Process", "echo \"$(coproc 'MYP' case a in a) Stop-Process -Name UnrealEditor -Force;; esac; wait)\" -ModelContextProtocolPort=8017"),
                ('coproc MY"P" case Stop-Process', 'echo "$(coproc MY"P" case a in a) Stop-Process -Name UnrealEditor -Force;; esac; wait)" -ModelContextProtocolPort=8017'),
                ("coproc $'MYP' case Stop-Process", "echo \"$(coproc $'MYP' case a in a) Stop-Process -Name UnrealEditor -Force;; esac; wait)\" -ModelContextProtocolPort=8017"),
                (r"coproc M\YC case Stop-Process", 'echo "$(coproc M\\YC case a in a) Stop-Process -Name UnrealEditor -Force;; esac; wait)" -ModelContextProtocolPort=8017'),
                ('coproc "case" case Stop-Process', 'echo "$(coproc "case" case a in a) Stop-Process -Name UnrealEditor -Force;; esac; wait)" -ModelContextProtocolPort=8017'),
                ('coproc "MYP" case RunUAT', 'echo "$(coproc "MYP" case a in a) RunUAT.bat -NoP4 BuildPlugin;; esac; wait)" -Module=AnimBuildRuntime -Module=AnimBuildEditor -WaitMutex -NoHotReloadFromIDE'),
                # Iteration 8 regression guards: time [--] -- case inside $(...)
                ("time -- -- case Stop-Process", 'echo "$(time -- -- case a in a) Stop-Process -Name UnrealEditor -Force;; esac)" -ModelContextProtocolPort=8017'),
                ("time -p -- -- case Stop-Process", 'echo "$(time -p -- -- case a in a) Stop-Process -Name UnrealEditor -Force;; esac)" -ModelContextProtocolPort=8017'),
                ("time -p -- -- ! case Stop-Process", 'echo "$(time -p -- -- ! case a in a) Stop-Process -Name UnrealEditor -Force;; esac)" -ModelContextProtocolPort=8017'),
                # Iteration 8 regression guards: safe_ubt_build.py ANSI-C $'...' --port
                ("safe_ubt $'--port=8000'", "python3 safe_ubt_build.py --project P.uproject --module AnimBuildRuntime --module AnimBuildEditor --port 8017 $'--port=8000'"),
                ("safe_ubt $'--port'=8000", "python3 safe_ubt_build.py --project P.uproject --module AnimBuildRuntime --module AnimBuildEditor --port 8017 $'--port'=8000"),
                ("safe_ubt $'--port' 8000", "python3 safe_ubt_build.py --project P.uproject --module AnimBuildRuntime --module AnimBuildEditor --port 8017 $'--port' 8000"),
                ("safe_ubt $'--por\\x74'=8000", "python3 safe_ubt_build.py --project P.uproject --module AnimBuildRuntime --module AnimBuildEditor --port 8017 $'--por\\x74'=8000"),
                ("safe_ubt $'--por\\164'=8000", "python3 safe_ubt_build.py --project P.uproject --module AnimBuildRuntime --module AnimBuildEditor --port 8017 $'--por\\164'=8000"),
                # Iteration 9 regression guards: Fix 1 (f_p_sq[d] inside double-quoted "${...}")
                ("dq param sq-wrapped dq ; Stop-Process", 'echo "${x:-\'"\'}"; Stop-Process -Name UnrealEditor -Force'),
                ("dq param sq-wrapped dq ; RunUAT", 'echo "${x:-\'"\'}"; RunUAT.bat -NoP4 BuildPlugin'),
                ("dq param sq-wrapped dq ; safe_ubt", 'echo "${x:-\'"\'}"; python3 safe_ubt_build.py --project P.uproject'),
                ("dq param 'a\"b' ; Stop-Process", 'echo "${x:-\'a"b\'}"; Stop-Process -Name UnrealEditor -Force'),
                ("dq param '\"a' ; Stop-Process", 'echo "${x:-\'"a\'}"; Stop-Process -Name UnrealEditor -Force'),
                ("dq param sq brace+dq $(Stop-Process)", 'echo "${x:-\'a}"\'$(Stop-Process -Name UnrealEditor -Force)}"; echo ok'),
                ("dq param sq backslash-sq ; Stop-Process", 'echo "${x:-\'a\\\'}"; Stop-Process -Name UnrealEditor -Force'),
                ("dq param sq dq $(Stop-Process)", 'echo "${x:-\'"$(Stop-Process -Name UnrealEditor -Force)"\'}"; echo ok'),
                ("dq param sq brace $(Stop-Process)", 'echo "${x:-\'}\'$(Stop-Process -Name UnrealEditor -Force)}"; echo ok'),
                ("dq param inner dq brace ; Stop-Process", 'echo "${x:-"a}"}"; Stop-Process -Name UnrealEditor -Force'),
                # Iteration 9 regression guards: Fix 2 (same-line EOF) close: 2a subshell, 2b empty delim, 2c nested heredoc)
                ("cmdsub subshell EOF) Stop-Process", 'echo "$( (cat <<EOF\nhi\nEOF)\nStop-Process -Name UnrealEditor -Force)" -ModelContextProtocolPort=8017'),
                ("cmdsub subshell EOF) && Stop-Process", 'echo "$( (cat <<EOF\nhi\nEOF) && Stop-Process -Name UnrealEditor -Force)" -ModelContextProtocolPort=8017'),
                ("cmdsub subshell EOF) ) ; Stop-Process", 'x="$( (cat <<EOF\nhi\nEOF) )"; Stop-Process -Name UnrealEditor -Force'),
                ("cmdsub subshell EOF)) ; RunUAT", 'x="$( (cat <<EOF\nhi\nEOF))"; RunUAT.bat -NoP4 BuildPlugin'),
                ("cmdsub <<\"\" foo) ; Stop-Process", 'x="$(cat <<""\nhello\nfoo)"; Stop-Process -Name UnrealEditor -Force'),
                ("cmdsub <<'' foo) ; RunUAT", "x=\"$(cat <<''\nhello\nfoo)\"; RunUAT.bat -NoP4 BuildPlugin"),
                ("cmdsub <<\"\" multiline bar) ; Stop-Process", 'x="$(cat <<""\nline1\nbar)"; Stop-Process -Name UnrealEditor -Force'),
                ("cmdsub nested unclosed B EOF) ; Stop-Process", 'x="$(cat <<EOF\n$(cat <<B\nhi\nB\nEOF)"; Stop-Process -Name UnrealEditor -Force'),
                ("cmdsub nested unclosed B EOF) ; RunUAT", 'x="$(cat <<EOF\n$(cat <<B\nhi\nB\nEOF)"; RunUAT.bat -NoP4 BuildPlugin'),
                ("cmdsub 3-deep nested A) ; Stop-Process", 'x="$(cat <<A\n$(cat <<B\n$(cat <<C\nhi\nC\nB\nA)"; Stop-Process -Name UnrealEditor -Force'),
                ("cmdsub nested quoted B EOF) ; Stop-Process", "x=\"$(cat <<EOF\n$(cat <<'B'\nhi\nEOF)\nB\nEOF)\"; Stop-Process -Name UnrealEditor -Force"),
                # Iteration 9 regression guards: Fix 3 (\uHHHH, \UHHHHHHHH, \cX, NUL, UTF-8 in decode_ansic_esc)
                ("hd <<$'E\\u004fF' w/ ) Stop-Process", "echo \"$(cat <<$'E\\u004fF'\n)\nEOF\nStop-Process -Name UnrealEditor -Force)\" -ModelContextProtocolPort=8017"),
                ("hd <<$'E\\U0000004fF' w/ ) RunUAT", "echo \"$(cat <<$'E\\U0000004fF'\n)\nEOF\nRunUAT.bat -NoP4 BuildPlugin)\" -Module=AnimBuildRuntime -Module=AnimBuildEditor -WaitMutex -NoHotReloadFromIDE"),
                ("hd <<$'E\\u0000OF' NUL Stop-Process", "echo \"$(cat <<$'E\\u0000OF'\n)\nE\nStop-Process -Name UnrealEditor -Force)\" -ModelContextProtocolPort=8017"),
                ("hd <<$'E\\U00000000OF' NUL Stop-Process", "echo \"$(cat <<$'E\\U00000000OF'\n)\nE\nStop-Process -Name UnrealEditor -Force)\" -ModelContextProtocolPort=8017"),
                ("hd <<$'A\\cOB' ctrl-O Stop-Process", "echo \"$(cat <<$'A\\cOB'\n)\nA\x0fB\nStop-Process -Name UnrealEditor -Force)\" -ModelContextProtocolPort=8017"),
                ("hd <<$'E\\c@F' ctrl-NUL Stop-Process", "echo \"$(cat <<$'E\\c@F'\n)\nE\nStop-Process -Name UnrealEditor -Force)\" -ModelContextProtocolPort=8017"),
                ("hd <<$'E\\c\\\\F' ctrl-bs Stop-Process", "echo \"$(cat <<$'E\\c\\\\F'\n)\nE\x1cF\nStop-Process -Name UnrealEditor -Force)\" -ModelContextProtocolPort=8017"),
                ("hd <<$'E\\u00e9F' UTF-8 2-byte Stop-Process", "echo \"$(cat <<$'E\\u00e9F'\n)\nE\u00e9F\nStop-Process -Name UnrealEditor -Force)\" -ModelContextProtocolPort=8017"),
                ("hd <<$'E\\U0001f600F' UTF-8 4-byte Stop-Process", "echo \"$(cat <<$'E\\U0001f600F'\n)\nE\U0001f600F\nStop-Process -Name UnrealEditor -Force)\" -ModelContextProtocolPort=8017"),
                ("coproc $'\\u0041' case Stop-Process", "echo \"$(coproc $'\\u0041' case a in a) Stop-Process -Name UnrealEditor -Force;; esac; wait)\" -ModelContextProtocolPort=8017"),
                ("coproc $'M\\c@Y' case Stop-Process", "echo \"$(coproc $'M\\c@Y' case a in a) Stop-Process -Name UnrealEditor -Force;; esac; wait)\" -ModelContextProtocolPort=8017"),
                ("safe_ubt $'--por\\u0074'=8000", "python3 safe_ubt_build.py --project P.uproject --module AnimBuildRuntime --module AnimBuildEditor --port 8017 $'--por\\u0074'=8000"),
                ("safe_ubt $'--por\\U00000074'=8000", "python3 safe_ubt_build.py --project P.uproject --module AnimBuildRuntime --module AnimBuildEditor --port 8017 $'--por\\U00000074'=8000"),
                ("safe_ubt $'--por\\u0074\\u003d\\u0038000'", "python3 safe_ubt_build.py --project P.uproject --module AnimBuildRuntime --module AnimBuildEditor --port 8017 $'--por\\u0074\\u003d\\u0038000'"),
                ("safe_ubt $'--port\\u0000=8000' 8000", "python3 safe_ubt_build.py --project P.uproject --module AnimBuildRuntime --module AnimBuildEditor --port 8017 $'--port\\u0000=8000' 8000"),
                ("safe_ubt $'--por\\x74\\c@bad' 8000", "python3 safe_ubt_build.py --project P.uproject --module AnimBuildRuntime --module AnimBuildEditor --port 8017 $'--por\\x74\\c@bad' 8000"),
            ]
            for label, cmd_str in adv_cli_blocks:
                r = run_in(proj, [bash, val_hook, "--command", cmd_str])
                check(r.returncode == 2, f"validate-animloco-mcp bypass '{label}': got {r.returncode}, expected 2")
            check(not pwn_marker.exists(), "validate-animloco-mcp evaluated command substitution!")
            adv_cli_allows = [
                ("safe_ubt canonical DSH", 'python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/safe_ubt_build.py" --project /path/to/Game.uproject --engine /path/to/UE_5.8 --port 8017 --module AnimBuildRuntime --module AnimBuildEditor'),
                ("safe_ubt canonical win", "python safe_ubt_build.py --project D:/Game/Game.uproject --engine D:/UE_5.8 --port 8011 --module AnimBuildRuntime --module AnimBuildEditor"),
                ("safe_ubt --modules", "python3 safe_ubt_build.py --project Game.uproject --port 8029 --modules AnimBuildRuntime AnimBuildEditor"),
                ("safe_ubt raw flags", "python3 safe_ubt_build.py -Module=AnimBuildRuntime -Module=AnimBuildEditor -WaitMutex -NoHotReloadFromIDE"),
                ("safe_ubt raw flags + valid --port", "python3 safe_ubt_build.py -Module=AnimBuildRuntime -Module=AnimBuildEditor -WaitMutex -NoHotReloadFromIDE --port 8017"),
                ("safe_ubt win path + --por 8017", r"python3 safe_ubt_build.py --project D:\Game\Game.uproject --engine D:\UE_5.8 --por 8017 --module AnimBuildRuntime --module AnimBuildEditor"),
                ("RunUAT.bat complete", "RunUAT.bat BuildPlugin -Module=AnimBuildRuntime -Module=AnimBuildEditor -WaitMutex -NoHotReloadFromIDE"),
                ("RunUAT.bat -NoP4 complete", "RunUAT.bat -NoP4 BuildPlugin -Module=AnimBuildRuntime -Module=AnimBuildEditor -WaitMutex -NoHotReloadFromIDE"),
                ("RunUAT.bat quoted semicolon", 'RunUAT.bat BuildPlugin -Plugin="a;b" -Module=AnimBuildRuntime -Module=AnimBuildEditor -WaitMutex -NoHotReloadFromIDE'),
                ("RunUAT.bat quoted pipe", 'RunUAT.bat BuildPlugin -Plugin="a|b" -Module=AnimBuildRuntime -Module=AnimBuildEditor -WaitMutex -NoHotReloadFromIDE'),
                ("RunUAT.bat quoted &&", 'RunUAT.bat BuildPlugin -Plugin="a&&b" -Module=AnimBuildRuntime -Module=AnimBuildEditor -WaitMutex -NoHotReloadFromIDE'),
                ("quoted hash then canonical safe_ubt", 'echo "ok # comment"; python3 -B "$DSH_UE_STUDIO_ROOT/tools/anim-build/safe_ubt_build.py" --project /p/Game.uproject --engine /p/UE_5.8 --port 8017 --module AnimBuildRuntime --module AnimBuildEditor'),
                ("sq literal subst", "echo '$(Stop-Process -Name UnrealEditor -Force)' -ModelContextProtocolPort=8017"),
                ("non-exec subst sentinel", f"echo $(touch '{pwn_marker}')"),
                ("non-exec backtick sentinel", f"echo `touch '{pwn_marker}'`"),
                ("case in dq $(...) valid", 'echo "$(case x in a) echo ok;; esac)" -ModelContextProtocolPort=8017'),
                ("case (a|b) in dq $(...) valid", 'echo "$(case x in (a|b) echo ok;; esac)" -ModelContextProtocolPort=8017'),
                ("case empty esac in dq $(...) valid", 'echo "$(case x in esac) echo ok" -ModelContextProtocolPort=8017'),
                ("proc subst <(echo hi)", "echo <(echo hi)"),
                ("dq literal <(Stop-Process)", 'echo "<(Stop-Process -Name UnrealEditor -Force)" -ModelContextProtocolPort=8017'),
                ("sq literal <(Stop-Process)", "echo '<(Stop-Process -Name UnrealEditor -Force)' -ModelContextProtocolPort=8017"),
                ("non-exec proc subst <(touch) sentinel", f"echo <(touch '{pwn_marker}')"),
                ("non-exec proc subst >(touch) sentinel", f"echo >(touch '{pwn_marker}')"),
                ("non-exec case in dq $(touch) sentinel", f'echo "$(case a in a) touch \'{pwn_marker}\';; esac)"'),
                # Iteration 7 allow & non-execution sentinel checks
                ("time -p -p case non-case allow", 'echo "$(time -p -p case a in a) echo ok;; esac)" -ModelContextProtocolPort=8017'),
                ("coproc NAME echo ok", 'echo "$(coproc MYP echo ok; wait)" -ModelContextProtocolPort=8017'),
                ("ansi-c double backslash close allow", "echo \"$(echo $'a\\\\'; echo ok)\" -ModelContextProtocolPort=8017"),
                ("dq literal ansi-c allow", "echo \"$'a\\\\'\" -ModelContextProtocolPort=8017"),
                ("quoted heredoc literal Stop-Process allow", "cat <<'EOF'\nStop-Process -Name UnrealEditor -Force\nEOF"),
                ("unquoted heredoc escaped $(Stop-Process) allow", "cat <<EOF\n\\$(Stop-Process -Name UnrealEditor -Force)\nEOF"),
                ("herestring <<< allow", 'cat <<< "hi )" -ModelContextProtocolPort=8017'),
                ("param ${x:-)} valid allow", 'echo "$(echo ${x:-)}; echo ok)" -ModelContextProtocolPort=8017'),
                ("non-exec time -p case sentinel", f'echo "$(time -p case a in a) touch \'{pwn_marker}\';; esac)"'),
                ("non-exec coproc NAME case sentinel", f'echo "$(coproc MYP case a in a) touch \'{pwn_marker}\';; esac; wait)"'),
                ("non-exec quoted heredoc sentinel", f"cat <<'EOF'\n$(touch '{pwn_marker}')\nEOF"),
                ("non-exec unquoted heredoc sentinel", f"cat <<EOF\n$(touch '{pwn_marker}')\nEOF"),
                ("non-exec param cmdsub sentinel", f'echo "$(echo ${{x:-$(touch \'{pwn_marker}\')}})"'),
                # Iteration 8 allow & non-execution sentinel checks
                ("dq param sq ) valid allow", 'echo "${x:-\'a)\'}"'),
                ("unq param sq literal cmdsub allow", "echo ${x:-'$(Stop-Process -Name UnrealEditor -Force)'}"),
                ("top-level EOF) then Stop-Process then EOF allow", "cat <<EOF\nEOF)\nStop-Process -Name UnrealEditor -Force\nEOF"),
                ("quoted hd $\\n(Stop-Process) allow", "cat <<'EOF'\n$\\\n(Stop-Process -Name UnrealEditor -Force)\nEOF"),
                ("hd <<$'A\\qB' unknown esc mismatch allow", "cat <<$'A\\qB'\nhi\nAqB\nStop-Process -Name UnrealEditor -Force"),
                ('coproc "MYP" echo ok allow', 'echo "$(coproc "MYP" echo ok; wait)" -ModelContextProtocolPort=8017'),
                ("time -p -- -- -- case non-case allow", 'echo "$(time -p -- -- -- case a in a) echo ok;; esac)" -ModelContextProtocolPort=8017'),
                ("safe_ubt $'--port'=8017 allow", "python3 safe_ubt_build.py --project P.uproject --module AnimBuildRuntime --module AnimBuildEditor $'--port'=8017"),
                ("non-exec dq param sq sentinel", f'echo "${{x:-\'$(touch \'{pwn_marker}\')\'}}"'),
                ("non-exec cmdsub EOF) sentinel", f'x="$(cat <<EOF\nhello\nEOF)"; touch \'{pwn_marker}\''),
                ("non-exec unq hd $\\n sentinel", f"cat <<EOF\n$\\\n(touch '{pwn_marker}')\nEOF"),
                ("non-exec hd <<$'E\\x4fF' sentinel", f"echo \"$(cat <<$'E\\x4fF'\n)\nEOF\ntouch '{pwn_marker}')\""),
                ('non-exec coproc "MYP" case sentinel', f'echo "$(coproc "MYP" case a in a) touch \'{pwn_marker}\';; esac; wait)"'),
                ("non-exec time -p -- -- case sentinel", f'echo "$(time -p -- -- case a in a) touch \'{pwn_marker}\';; esac)"'),
                # Iteration 9 allow & non-execution sentinel checks
                ("dq param sq-wrapped dq allow", 'echo "${x:-\'"\'}"'),
                ("dq param 'a\"b' allow", 'echo "${x:-\'a"b\'}"'),
                ("dq param sq backslash-sq allow", 'echo "${x:-\'a\\\'}"; echo ok'),
                ("nested hd outer EOF) twin allow", 'echo "$(cat <<EOF\n$(cat <<B\nhi\nB\nEOF)\nEOF)"'),
                ("nested hd clean B) then EOF) allow", 'echo "$(cat <<EOF\n$(cat <<B\nhi\nB)\nEOF)"'),
                ("subshell cmdsub EOF) ) allow", 'echo "$( (cat <<EOF\nhi\nEOF) )"'),
                ("top-level quoted hd nested EOF) allow", "cat <<'EOF'\n$(cat <<B\nhi\nB\nEOF)\nStop-Process -Name UnrealEditor -Force\nEOF"),
                ("safe_ubt $'--por\\u0074'=8017 allow", "python3 safe_ubt_build.py --project P.uproject --module AnimBuildRuntime --module AnimBuildEditor $'--por\\u0074'=8017"),
                ("safe_ubt $'--por\\U00000074'=8017 allow", "python3 safe_ubt_build.py --project P.uproject --module AnimBuildRuntime --module AnimBuildEditor $'--por\\U00000074'=8017"),
                ("hd <<$'A\\uzB' 0-hex \\u mismatch allow", "cat <<$'A\\uzB'\nhi\nAzB\nStop-Process -Name UnrealEditor -Force"),
                ("non-exec dq param sq dq cmdsub sentinel", f'echo "${{x:-\'"$(touch \'{pwn_marker}\')"\'}}"'),
                ("non-exec dq param sq brace+dq sentinel", f'echo "${{x:-\'a}}"\'$(touch \'{pwn_marker}\')}}"; touch \'{pwn_marker}\''),
                ("non-exec subshell EOF) sentinel", f'x="$( (cat <<EOF\nhi\nEOF) )"; touch \'{pwn_marker}\''),
                ("non-exec empty delim foo) sentinel", f'x="$(cat <<""\nhello\nfoo)"; touch \'{pwn_marker}\''),
                ("non-exec nested EOF) sentinel", f'x="$(cat <<EOF\n$(cat <<B\nhi\nB\nEOF)"; touch \'{pwn_marker}\''),
                ("non-exec hd <<$'E\\u004fF' sentinel", f"echo \"$(cat <<$'E\\u004fF'\n)\nEOF\ntouch '{pwn_marker}')\""),
                ("non-exec coproc $'\\u0041' case sentinel", f"echo \"$(coproc $'\\u0041' case a in a) touch '{pwn_marker}';; esac; wait)\""),
            ]
            for label, cmd_str in adv_cli_allows:
                r = run_in(proj, [bash, val_hook, "--command", cmd_str])
                check(r.returncode == 0, f"validate-animloco-mcp false-positive '{label}': got {r.returncode}, stderr={r.stderr.strip()}")
            check(not pwn_marker.exists(), "validate-animloco-mcp evaluated echo $(...) / backtick / <(...) / >(...) / case command substitution!")
            adv_stdin_blocks = [
                ("outer decoy command", json.dumps({"command": "echo ok", "tool_input": {"command": "UnrealEditor.exe -ModelContextProtocolPort=8000"}})),
                ("unicode escape 8000", '{"tool_input":{"command":"UnrealEditor.exe -ModelContextProtocolPort=\\u0038000"}}'),
                ("malformed json", '{"tool_input":{"command":"UnrealEditor.exe -ModelContextProtocolPort=8000'),
                ("stdin nested quote spoof", json.dumps({"tool_input": {"command": "taskkill /F /IM UnrealEditor.exe # -ModelContextProtocolPort=8017"}})),
                ("stdin comment line then RunUAT", json.dumps({"tool_input": {"command": "# innocent comment\nRunUAT.bat BuildPlugin -Plugin=AnimLoco.uplugin"}})),
                ("stdin RunUAT -NoP4 BuildPlugin", json.dumps({"tool_input": {"command": "RunUAT.bat -NoP4 BuildPlugin -Plugin=AnimLoco.uplugin"}})),
                ("stdin comment line then taskkill", json.dumps({"tool_input": {"command": "# comment\ntaskkill /F /IM UnrealEditor.exe"}})),
                ("stdin case dq $(...) Stop-Process", json.dumps({"tool_input": {"command": 'echo "$(case a in a) Stop-Process -Name UnrealEditor -Force;; esac)" -ModelContextProtocolPort=8017'}})),
                ("stdin case dq $(...) RunUAT", json.dumps({"tool_input": {"command": 'echo "$(case a in a) RunUAT.bat BuildPlugin -Plugin=Foo.uplugin;; esac)" -Module=AnimBuildRuntime -Module=AnimBuildEditor -WaitMutex -NoHotReloadFromIDE'}})),
                ("stdin proc subst <(Stop-Process)", json.dumps({"tool_input": {"command": "true <(Stop-Process -Name UnrealEditor -Force) -ModelContextProtocolPort=8017"}})),
                ("stdin proc subst >(Stop-Process)", json.dumps({"tool_input": {"command": "echo ok >(Stop-Process -Name UnrealEditor -Force) -ModelContextProtocolPort=8017"}})),
                ("stdin proc subst <(RunUAT.bat)", json.dumps({"tool_input": {"command": "true <(RunUAT.bat BuildPlugin -Plugin=Foo.uplugin) -Module=AnimBuildRuntime -Module=AnimBuildEditor -WaitMutex -NoHotReloadFromIDE"}})),
                ("stdin proc subst <(safe_ubt)", json.dumps({"tool_input": {"command": "true <(python3 safe_ubt_build.py --project P.uproject) --module AnimBuildRuntime --module AnimBuildEditor"}})),
                # Iteration 7 stdin JSON bypass checks
                ("stdin time -p case dq $(...) Stop-Process", json.dumps({"tool_input": {"command": 'echo "$(time -p case a in a) Stop-Process -Name UnrealEditor -Force;; esac)" -ModelContextProtocolPort=8017'}})),
                ("stdin time -- case dq $(...) Stop-Process", json.dumps({"tool_input": {"command": 'echo "$(time -- case a in a) Stop-Process -Name UnrealEditor -Force;; esac)" -ModelContextProtocolPort=8017'}})),
                ("stdin time -p ! case dq $(...) Stop-Process", json.dumps({"tool_input": {"command": 'echo "$(time -p ! case a in a) Stop-Process -Name UnrealEditor -Force;; esac)" -ModelContextProtocolPort=8017'}})),
                ("stdin coproc NAME case dq $(...) Stop-Process", json.dumps({"tool_input": {"command": 'echo "$(coproc MYP case a in a) Stop-Process -Name UnrealEditor -Force;; esac; wait)" -ModelContextProtocolPort=8017'}})),
                ("stdin ansi-c $'a\\')' dq $(...) Stop-Process", json.dumps({"tool_input": {"command": "echo \"$(echo $'a\\')'; Stop-Process -Name UnrealEditor -Force)\" -ModelContextProtocolPort=8017"}})),
                ("stdin ansi-c $'a\\'' dq $(...) Stop-Process", json.dumps({"tool_input": {"command": "echo \"$(echo $'a\\''; Stop-Process -Name UnrealEditor -Force)\" -ModelContextProtocolPort=8017"}})),
                ("stdin heredoc <<EOF dq $(...) Stop-Process", json.dumps({"tool_input": {"command": 'echo "$(cat <<EOF\n)\nEOF\nStop-Process -Name UnrealEditor -Force)" -ModelContextProtocolPort=8017'}})),
                ("stdin heredoc <<'EOF' dq $(...) RunUAT", json.dumps({"tool_input": {"command": "echo \"$(cat <<'EOF'\n)\nEOF\nRunUAT.bat -NoP4 BuildPlugin)\" -Module=AnimBuildRuntime -Module=AnimBuildEditor -WaitMutex -NoHotReloadFromIDE"}})),
                ("stdin heredoc <<-EOF dq $(...) safe_ubt", json.dumps({"tool_input": {"command": 'echo "$(cat <<-EOF\n\t)\n\tEOF\npython3 safe_ubt_build.py --project P.uproject)" --module AnimBuildRuntime --module AnimBuildEditor'}})),
                ("stdin unquoted heredoc $(Stop-Process)", json.dumps({"tool_input": {"command": "cat <<EOF\n$(Stop-Process -Name UnrealEditor -Force)\nEOF"}})),
                ("stdin param ${x:-)} dq $(...) Stop-Process", json.dumps({"tool_input": {"command": 'echo "$(echo ${x:-)}; Stop-Process -Name UnrealEditor -Force)" -ModelContextProtocolPort=8017'}})),
                ("stdin param ${x/)/} dq $(...) Stop-Process", json.dumps({"tool_input": {"command": 'echo "$(x="a)b"; echo ${x/)/}; Stop-Process -Name UnrealEditor -Force)" -ModelContextProtocolPort=8017'}})),
                ("stdin param ${x:-$(RunUAT)} dq $(...)", json.dumps({"tool_input": {"command": 'echo "$(echo ${x:-$(RunUAT.bat -NoP4 BuildPlugin)})" -Module=AnimBuildRuntime -Module=AnimBuildEditor -WaitMutex -NoHotReloadFromIDE'}})),
                # Iteration 8 stdin JSON bypass checks
                ("stdin dq param sq Stop-Process", json.dumps({"tool_input": {"command": 'echo "${x:-\'$(Stop-Process -Name UnrealEditor -Force)\'}"'}})),
                ("stdin dq param ansic literal ; Stop-Process", json.dumps({"tool_input": {"command": "echo \"${x:-$'a\\''}\"; Stop-Process -Name UnrealEditor -Force"}})),
                ("stdin cmdsub EOF) ; Stop-Process", json.dumps({"tool_input": {"command": 'x="$(cat <<EOF\nhello\nEOF)"; Stop-Process -Name UnrealEditor -Force'}})),
                ("stdin cmdsub EOF) ; RunUAT", json.dumps({"tool_input": {"command": 'x="$(cat <<EOF\nhello\nEOF)"; RunUAT.bat -NoP4 BuildPlugin'}})),
                ("stdin unq heredoc $\\n(Stop-Process)", json.dumps({"tool_input": {"command": "cat <<EOF\n$\\\n(Stop-Process -Name UnrealEditor -Force)\nEOF"}})),
                ("stdin hd <<$'E\\x4fF' w/ ) Stop-Process", json.dumps({"tool_input": {"command": "echo \"$(cat <<$'E\\x4fF'\n)\nEOF\nStop-Process -Name UnrealEditor -Force)\" -ModelContextProtocolPort=8017"}})),
                ("stdin hd <<$'E\\117F' w/ ) RunUAT", json.dumps({"tool_input": {"command": "echo \"$(cat <<$'E\\117F'\n)\nEOF\nRunUAT.bat -NoP4 BuildPlugin)\" -Module=AnimBuildRuntime -Module=AnimBuildEditor -WaitMutex -NoHotReloadFromIDE"}})),
                ('stdin coproc "MYP" case Stop-Process', json.dumps({"tool_input": {"command": 'echo "$(coproc "MYP" case a in a) Stop-Process -Name UnrealEditor -Force;; esac; wait)" -ModelContextProtocolPort=8017'}})),
                ("stdin coproc $'MYP' case Stop-Process", json.dumps({"tool_input": {"command": "echo \"$(coproc $'MYP' case a in a) Stop-Process -Name UnrealEditor -Force;; esac; wait)\" -ModelContextProtocolPort=8017"}})),
                ("stdin time -p -- -- case Stop-Process", json.dumps({"tool_input": {"command": 'echo "$(time -p -- -- case a in a) Stop-Process -Name UnrealEditor -Force;; esac)" -ModelContextProtocolPort=8017'}})),
                ("stdin safe_ubt $'--por\\x74'=8000", json.dumps({"tool_input": {"command": "python3 safe_ubt_build.py --project P.uproject --module AnimBuildRuntime --module AnimBuildEditor --port 8017 $'--por\\x74'=8000"}})),
                ("stdin safe_ubt $'--port=8000'", json.dumps({"tool_input": {"command": "python3 safe_ubt_build.py --project P.uproject --module AnimBuildRuntime --module AnimBuildEditor --port 8017 $'--port=8000'"}})),
                # Iteration 9 stdin JSON bypass checks
                ("stdin dq param sq-wrapped dq ; Stop-Process", json.dumps({"tool_input": {"command": 'echo "${x:-\'"\'}"; Stop-Process -Name UnrealEditor -Force'}})),
                ("stdin dq param sq brace+dq $(Stop-Process)", json.dumps({"tool_input": {"command": 'echo "${x:-\'a}"\'$(Stop-Process -Name UnrealEditor -Force)}"; echo ok'}})),
                ("stdin dq param sq backslash-sq ; Stop-Process", json.dumps({"tool_input": {"command": 'echo "${x:-\'a\\\'}"; Stop-Process -Name UnrealEditor -Force'}})),
                ("stdin cmdsub subshell EOF) ) ; Stop-Process", json.dumps({"tool_input": {"command": 'x="$( (cat <<EOF\nhi\nEOF) )"; Stop-Process -Name UnrealEditor -Force'}})),
                ("stdin cmdsub <<\"\" foo) ; Stop-Process", json.dumps({"tool_input": {"command": 'x="$(cat <<""\nhello\nfoo)"; Stop-Process -Name UnrealEditor -Force'}})),
                ("stdin cmdsub nested unclosed B EOF) ; Stop-Process", json.dumps({"tool_input": {"command": 'x="$(cat <<EOF\n$(cat <<B\nhi\nB\nEOF)"; Stop-Process -Name UnrealEditor -Force'}})),
                ("stdin hd <<$'E\\u004fF' w/ ) Stop-Process", json.dumps({"tool_input": {"command": "echo \"$(cat <<$'E\\u004fF'\n)\nEOF\nStop-Process -Name UnrealEditor -Force)\" -ModelContextProtocolPort=8017"}})),
                ("stdin hd <<$'A\\cOB' ctrl-O Stop-Process", json.dumps({"tool_input": {"command": "echo \"$(cat <<$'A\\cOB'\n)\nA\x0fB\nStop-Process -Name UnrealEditor -Force)\" -ModelContextProtocolPort=8017"}})),
                ("stdin coproc $'\\u0041' case Stop-Process", json.dumps({"tool_input": {"command": "echo \"$(coproc $'\\u0041' case a in a) Stop-Process -Name UnrealEditor -Force;; esac; wait)\" -ModelContextProtocolPort=8017"}})),
                ("stdin safe_ubt $'--por\\u0074'=8000", json.dumps({"tool_input": {"command": "python3 safe_ubt_build.py --project P.uproject --module AnimBuildRuntime --module AnimBuildEditor --port 8017 $'--por\\u0074'=8000"}})),
                ("stdin safe_ubt $'--por\\U00000074'=8000", json.dumps({"tool_input": {"command": "python3 safe_ubt_build.py --project P.uproject --module AnimBuildRuntime --module AnimBuildEditor --port 8017 $'--por\\U00000074'=8000"}})),
                ("stdin safe_ubt $'--por\\x74\\c@bad' 8000", json.dumps({"tool_input": {"command": "python3 safe_ubt_build.py --project P.uproject --module AnimBuildRuntime --module AnimBuildEditor --port 8017 $'--por\\x74\\c@bad' 8000"}})),
            ]
            for label, payload in adv_stdin_blocks:
                r = run_in(proj, [bash, val_hook], stdin_txt=payload)
                check(r.returncode == 2, f"validate-animloco-mcp stdin bypass '{label}': got {r.returncode}, expected 2")
            jq_bin = shutil.which("jq")
            if jq_bin:
                jq_dir = Path(td) / "jq_only_bin"
                jq_dir.mkdir()
                for tool_name in ("jq", "cat", "tr", "awk", "grep", "sed"):
                    tool_path = shutil.which(tool_name)
                    if tool_path:
                        (jq_dir / tool_name).symlink_to(tool_path)
                jq_env = {**env, "PATH": str(jq_dir)}
                r = run_in(
                    proj,
                    [bash, val_hook],
                    stdin_txt=json.dumps({"tool_input": {"command": "# comment\ntaskkill /F /IM UnrealEditor.exe"}}),
                    run_env=jq_env,
                )
                check(r.returncode == 2, f"validate-animloco-mcp jq-only comment+taskkill bypass: got {r.returncode}, expected 2")
            r = run_in(proj, [bash, val_hook], stdin_txt=json.dumps({"tool_input": {"command": "UnrealEditor.exe Game.uproject -ModelContextProtocolPort=8017"}}))
            check(r.returncode == 0, f"validate-animloco-mcp valid stdin rejected: {r.stderr}")

            # gen_specifier_docs.py safety in a temporary copy (never touches live studio/).
            gsd_root = Path(td) / "gsd_copy"
            shutil.copytree(STUDIO / "tools" / "ue-specifiers", gsd_root / "tools" / "ue-specifiers")
            gsd_out = gsd_root / "skills" / "ue-cpp-foundations" / "references" / "benui-specifiers"
            shutil.copytree(benui_dir, gsd_out)
            gsd_script = str(gsd_root / "tools" / "ue-specifiers" / "gen_specifier_docs.py")
            r = run_in(gsd_root, [sys.executable, "-B", gsd_script, "--help"])
            check(r.returncode == 0 and len(list(gsd_out.glob("*.md"))) == len(expected_benui),
                  f"gen_specifier_docs.py --help unsafe: rc={r.returncode} files={len(list(gsd_out.glob('*.md')))}")
            r = run_in(gsd_root, [sys.executable, "-B", gsd_script, str(gsd_root / "nonexistent-yaml")])
            check(r.returncode != 0 and len(list(gsd_out.glob("*.md"))) == len(expected_benui),
                  f"gen_specifier_docs.py missing yaml_dir wiped OUT_DIR: rc={r.returncode} files={len(list(gsd_out.glob('*.md')))}")
            gsd_bad_yaml = Path(td) / "gsd_bad_meta_yaml"
            shutil.copytree(gsd_root / "tools" / "ue-specifiers" / "yaml", gsd_bad_yaml)
            (gsd_bad_yaml / "uclass.yml").write_text("specifiers:\n  - position: meta\n    type: flag\n", encoding="utf-8")
            r = run_in(gsd_root, [sys.executable, "-B", gsd_script, str(gsd_bad_yaml)])
            check(r.returncode != 0 and len(list(gsd_out.glob("*.md"))) == len(expected_benui),
                  f"gen_specifier_docs.py meta missing name wiped OUT_DIR: rc={r.returncode} files={len(list(gsd_out.glob('*.md')))}")

            # Hooks & helpers WITH project.yaml.
            r = run_in(proj, [bash, str(STUDIO / "hooks" / "yaml-helper.sh"), "resolve_config", "--keys", "workflow"])
            check(r.returncode == 0 and "workflow" in (r.stdout + r.stderr), f"yaml-helper with project.yaml failed: {r.stderr[-300:]}")
            # Explicit --project-root A from cwd=B (where B has a DIFFERENT project.yaml) MUST read A!
            r = run_in(proj_b, [bash, str(STUDIO / "hooks" / "yaml-helper.sh"), "--project-root", str(proj_a), "resolve_config", "--keys", "workflow"])
            check(r.returncode == 0 and "full" in r.stdout and "minimal" not in r.stdout,
                  f"yaml-helper --project-root A from cwd=B failed: {r.stdout.strip()!r}")
            r = run_in(proj, [bash, str(STUDIO / "hooks" / "session-start.sh")])
            check(r.returncode == 0, f"session-start with project.yaml failed: {r.stderr[-300:]}")
            r = run_in(proj, [bash, str(STUDIO / "hooks" / "detect-gaps.sh"), "--project-root", str(proj)])
            check(r.returncode == 0, f"detect-gaps with project.yaml failed: {r.stderr[-300:]}")
            r = run_in(proj, [bash, str(STUDIO / "scripts" / "project-state.sh"), "--root", str(proj)])
            check(r.returncode == 0 and "engine" in r.stdout.lower(), f"project-state failed: {r.stderr[-300:]}")
            before = (proj / "project.yaml").read_bytes()
            r = run_in(proj, [bash, str(STUDIO / "scripts" / "config-set.sh"), "modes.rigor", "standard", "--dry-run", "--root", str(proj)])
            check(r.returncode == 0 and "added-block" in r.stdout, f"config-set dry-run failed: {r.stderr[-300:]}")
            check((proj / "project.yaml").read_bytes() == before, "config-set --dry-run modified project.yaml")

            # merge-local-extensions.sh: missing --from / --report must exit 2 immediately (no infinite loop),
            # and direct backup dir must not inspect parent .agents/.
            merge_sh = str(STUDIO / "tools" / "migration" / "merge-local-extensions.sh")
            for missing_flag in ("--from", "--report"):
                r = run_in(STUDIO, [bash, merge_sh, missing_flag], timeout=5)
                check(r.returncode == 2, f"merge-local-extensions {missing_flag} missing arg: got {r.returncode}, expected 2")
            bak_parent = Path(td) / "bak_parent"
            (bak_parent / ".agents").mkdir(parents=True)
            (bak_parent / "backup" / "skills").mkdir(parents=True)
            bak_report = Path(td) / "bak_report.md"
            r = run_in(STUDIO, [bash, merge_sh, "--from", str(bak_parent / "backup"), "--report", str(bak_report)], timeout=10)
            check(r.returncode == 0 and "`.agents/`: none" in bak_report.read_text(encoding="utf-8"),
                  "merge-local-extensions direct backup dir leaked parent .agents/")

            # Hooks WITHOUT project.yaml (must exit cleanly and never fall back to studio root).
            r = run_in(empty_proj, [bash, str(STUDIO / "hooks" / "yaml-helper.sh"), "resolve_config", "--keys", "workflow"])
            check(r.returncode == 0, f"yaml-helper without project.yaml failed: {r.stderr[-300:]}")
            r = run_in(empty_proj, [bash, str(STUDIO / "hooks" / "session-start.sh")])
            check(r.returncode == 0, f"session-start without project.yaml failed: {r.stderr[-300:]}")
            r = run_in(empty_proj, [bash, str(STUDIO / "hooks" / "detect-gaps.sh"), "--project-root", str(empty_proj)])
            check(r.returncode == 0, f"detect-gaps without project.yaml failed: {r.stderr[-300:]}")

            # studio-doctor: format, wiring, nested SKILL.md attack, and gen-index.sh parity.
            doctor_sh = str(STUDIO / "skills" / "studio-doctor" / "doctor.sh")
            for subcmd in ("structure", "format", "index", "wiring"):
                r = run_in(STUDIO, [bash, doctor_sh, subcmd])
                check(r.returncode == 0, f"doctor.sh {subcmd} failed (rc={r.returncode}): {(r.stdout + r.stderr)[-500:]}")
            r = run_in(STUDIO, [bash, doctor_sh, "deadpaths"])
            check(r.returncode == 0 and "benui-specifiers" not in (r.stdout + r.stderr),
                  f"doctor.sh deadpaths failed or reported benui-specifiers: {(r.stdout + r.stderr)[-500:]}")
            nest_root = Path(td) / "nest_studio"
            shutil.copytree(STUDIO / "skills" / "studio-doctor", nest_root / "skills" / "studio-doctor")
            nested_skill = nest_root / "skills" / "outer" / "inner"
            nested_skill.mkdir(parents=True)
            (nested_skill / "SKILL.md").write_text("---\nname: inner\ndescription: nested test\nuser-invocable: true\nmetadata:\n  portability: studio\n---\n", encoding="utf-8")
            nest_env = env.copy()
            nest_env["DSH_UE_STUDIO_ROOT"] = str(nest_root)
            r = run_in(nest_root, [bash, str(nest_root / "skills" / "studio-doctor" / "doctor.sh"), "structure"], run_env=nest_env)
            check(r.returncode == 1, f"doctor.sh structure missed nested SKILL.md (rc={r.returncode})")
            idx_root = Path(td) / "idx_studio"
            shutil.copytree(STUDIO / "skills", idx_root / "skills")
            (idx_root / "docs").mkdir(parents=True)
            idx_env = env.copy()
            idx_env["DSH_UE_STUDIO_ROOT"] = str(idx_root)
            r = run_in(idx_root, [bash, str(idx_root / "skills" / "studio-doctor" / "gen-index.sh")], run_env=idx_env)
            check(r.returncode == 0, f"gen-index.sh scratch copy failed: {(r.stdout + r.stderr)[-300:]}")
            if r.returncode == 0:
                gen_txt = (idx_root / "docs" / "skills-index.json").read_text(encoding="utf-8")
                live_txt = (STUDIO / "docs" / "skills-index.json").read_text(encoding="utf-8")
                check("''" not in gen_txt, "gen-index.sh emitted YAML '' artifact")
                check(json.loads(gen_txt) == json.loads(live_txt), "gen-index.sh output differs from studio/docs/skills-index.json")

            # setup-mcp.sh smoke: unset DSH_UE_STUDIO_ROOT, --help, status, install --dry-run, dsh-config yaml/json.
            smcp = str(STUDIO / "tools" / "mcp" / "setup-mcp.sh")
            unset_env = {k: v for k, v in env.items() if k != "DSH_UE_STUDIO_ROOT"}
            r = run_in(proj, [bash, smcp, "status"], run_env=unset_env)
            check(r.returncode == 0, f"setup-mcp status with unset DSH_UE_STUDIO_ROOT failed: {r.stderr[-300:]}")
            r = run_in(proj, [bash, smcp, "--help"])
            check(r.returncode == 0, f"setup-mcp --help failed: {r.stderr[-300:]}")
            r = run_in(proj, [bash, smcp, "status", "--project", str(proj / "Game.uproject")])
            check(r.returncode == 0, f"setup-mcp status failed: {r.stderr[-300:]}")
            r = run_in(proj, [bash, smcp, "install", "--dry-run", "--project", str(proj / "Game.uproject")])
            check(r.returncode == 0, f"setup-mcp install --dry-run failed: {r.stderr[-300:]}")
            r = run_in(proj, [bash, smcp, "dsh-config", "--format", "yaml", "--project", str(proj / "Game.uproject")])
            check(r.returncode == 0, f"setup-mcp dsh-config yaml failed: {r.stderr[-300:]}")
            if r.returncode == 0:
                parsed_yaml = load_yaml(r.stdout)
                check(isinstance(parsed_yaml, list) and bool(parsed_yaml), "dsh-config yaml parses cleanly")
            r = run_in(proj, [bash, smcp, "dsh-config", "--format", "json", "--project", str(proj / "Game.uproject")])
            check(r.returncode == 0, f"setup-mcp dsh-config json failed: {r.stderr[-300:]}")
            if r.returncode == 0:
                parsed_json = json.loads(r.stdout)
                check("mcpServers" in parsed_json, "dsh-config json emits mcpServers")
            check(not (proj / ".mcp.json").exists(), "setup-mcp smoke created project .mcp.json")
            check(not (STUDIO / ".mcp.json").exists(), "setup-mcp smoke created runtime .mcp.json")

    # ---- CLI workflow docs drift, counts & relative link checks -----------
    r = subprocess.run(
        [sys.executable, "-B", str(ROOT / "scripts" / "gen_cli_workflow_doc.py"), "--check"],
        cwd=ROOT, env=env_py, capture_output=True, text=True, timeout=120,
    )
    check(r.returncode == 0, f"gen_cli_workflow_doc.py --check failed: {(r.stdout + r.stderr).strip()}")
    for cli_doc in ("docs/CLI-WORKFLOW.md", "docs/CLI-WORKFLOW.zh-CN.md"):
        doc_path = ROOT / cli_doc
        if doc_path.is_file():
            dtxt = doc_path.read_text(encoding="utf-8")
            check(source_commit in dtxt, f"{cli_doc} missing sourceCommit {source_commit}")
            check(dsh_range in dtxt, f"{cli_doc} missing dshRange {dsh_range}")
            for tok in (str(n_skills), str(n_agents), str(n_delegating), str(n_hooks), str(n_scripts), str(n_specs)):
                check(tok in dtxt, f"{cli_doc} missing manifest count {tok}")
    for readme_name in ("README.md", "README.zh-CN.md"):
        rtxt = (ROOT / readme_name).read_text(encoding="utf-8")
        check("docs/CLI-WORKFLOW.md" in rtxt, f"{readme_name} missing link to docs/CLI-WORKFLOW.md")
        check("docs/CLI-WORKFLOW.zh-CN.md" in rtxt, f"{readme_name} missing link to docs/CLI-WORKFLOW.zh-CN.md")
    for doc_rel in ("README.md", "README.zh-CN.md", "docs/CLI-WORKFLOW.md", "docs/CLI-WORKFLOW.zh-CN.md"):
        doc_path = ROOT / doc_rel
        if not doc_path.is_file():
            continue
        dtxt = doc_path.read_text(encoding="utf-8")
        # Strip fenced code blocks before extracting links.
        dtxt_nofence = re.sub(r"```.*?```", "", dtxt, flags=re.S)
        targets = re.findall(r"\[[^\]]+\]\(([^)\s]+)\)", dtxt_nofence)
        targets += re.findall(r'href="([^"]+)"', dtxt_nofence)
        for tgt in targets:
            if tgt.startswith(("http://", "https://", "mailto:", "#")):
                continue
            file_part = tgt.split("#", 1)[0]
            if not file_part:
                continue
            resolved = (doc_path.parent / file_part).resolve()
            check(resolved.exists(), f"broken relative link in {doc_rel}: {tgt}")

    # ---- index.json validation via make_index.py --check ------------------
    r = subprocess.run(
        [sys.executable, "-B", str(ROOT / "scripts" / "make_index.py"), "--check"],
        cwd=ROOT, env=env_py, capture_output=True, text=True,
    )
    check(r.returncode == 0, f"make_index.py --check failed: {(r.stdout + r.stderr).strip()}")

    print("NOTE: test_clean_hub_p0_gates.py runs 8 real synthetic P0 tests on Linux; 3 tests pass vacuously when Windows ROUND_A_DIR is absent.")
    print(f"Residual gate scoped mask hits: {_EXACT_EXEMPTION_COUNT}")
    print(f"{CHECKS} checks, {len(FAILURES)} failure(s)")
    for f in FAILURES:
        print("FAIL:", f)
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
