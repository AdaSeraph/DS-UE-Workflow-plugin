#!/usr/bin/env python3
"""Write index.json for the DSH plugin index after a package commit exists.

The version source is the current Git commit, so run this after committing the
package and before committing the index. Use `--check` to validate the written
index without writing it.
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO_URL = "https://github.com/AdaSeraph/DS-UE-Workflow-plugin"


def load_pkg() -> dict:
    return json.loads((ROOT / "package.json").read_text(encoding="utf-8"))


def load_manifest() -> dict:
    return json.loads((ROOT / "studio" / "manifest.json").read_text(encoding="utf-8"))


def git_head() -> str:
    return subprocess.run(
        ["git", "-C", str(ROOT), "rev-parse", "HEAD"],
        check=True, capture_output=True, text=True,
    ).stdout.strip()


def build_descriptions(manifest: dict) -> dict[str, str]:
    counts = manifest["counts"]
    skills = counts["skills"]
    agents = counts["agents"]
    delegating = counts["delegatingAgents"]
    mcp_count = len(manifest.get("mcpServers") or [])
    return {
        "en": (
            f"Unreal Engine 5 game-studio workflow for DSH: {skills} skills, "
            f"{agents} role agents ({delegating} delegating), {mcp_count} optional HTTP MCP "
            "servers, stdio config generator, and Unreal MCP extension tooling."
        ),
        "zh": (
            f"面向 DSH 的 Unreal Engine 5 游戏工作室工作流：{skills} 个技能、"
            f"{agents} 个角色代理（{delegating} 个可委派）、{mcp_count} 个可选 HTTP MCP 服务、"
            "stdio 配置生成器与 Unreal MCP 扩展工具。"
        ),
    }


def build(commit: str | None = None) -> dict:
    pkg = load_pkg()
    manifest = load_manifest()
    commit = commit or git_head()
    icon = (ROOT / "icon.svg").read_bytes()
    icon_uri = "data:image/svg+xml;base64," + base64.b64encode(icon).decode("ascii")
    title = {"en": "UE Studio workflow", "zh": "UE Studio 工作流"}
    description = build_descriptions(manifest)
    return {
        "format": 1,
        "title": title,
        "description": description,
        "plugins": [
            {
                "name": pkg["name"],
                "title": title,
                "description": description,
                "icon": icon_uri,
                "author": "AdaSeraph",
                "homepage": pkg.get("homepage", REPO_URL),
                "repository": {"url": REPO_URL},
                "versions": [
                    {
                        "version": pkg["version"],
                        "publishTimestamp": int(time.time()),
                        "source": {
                            "type": "git",
                            "url": REPO_URL,
                            "commit": commit,
                        },
                        "engines": {"dsh": pkg["engines"]["dsh"]},
                    }
                ],
            }
        ],
    }


def check_index(target: Path, expect_commit: str | None = None) -> list[str]:
    errors: list[str] = []
    if not target.is_file():
        return ["index.json is missing"]
    pkg = load_pkg()
    manifest = load_manifest()
    counts = manifest["counts"]
    data = json.loads(target.read_text(encoding="utf-8"))
    if data.get("format") != 1 or not isinstance(data.get("plugins"), list) or not data["plugins"]:
        return ["index.json is not a format-1 plugin index"]

    plugin = next((p for p in data["plugins"] if p.get("name") == pkg["name"]), None)
    if not plugin:
        errors.append(f"index.json does not list {pkg['name']}")
        return errors

    versions = plugin.get("versions") or []
    if not versions:
        errors.append("index.json plugin has no versions")
        return errors

    latest = versions[0]
    if latest.get("version") != pkg["version"]:
        errors.append(f"version mismatch: index={latest.get('version')!r} vs package.json={pkg['version']!r}")
    if latest.get("engines", {}).get("dsh") != pkg["engines"]["dsh"]:
        errors.append(
            f"engines.dsh mismatch: index={latest.get('engines', {}).get('dsh')!r} "
            f"vs package.json={pkg['engines']['dsh']!r}"
        )

    source = latest.get("source") or {}
    if source.get("type") != "git":
        errors.append(f"source.type expected 'git', got {source.get('type')!r}")
    if source.get("url") != REPO_URL:
        errors.append(f"source.url mismatch: {source.get('url')!r} vs {REPO_URL!r}")
    icon = str(plugin.get("icon", ""))
    if not icon.startswith("data:image/svg+xml;base64,"):
        errors.append("plugins[0].icon must be a base64 SVG data URI")
    if data.get("description") != plugin.get("description"):
        errors.append("top-level description does not equal plugins[0].description")

    commit = source.get("commit", "")
    if not re.fullmatch(r"[0-9a-f]{40}", str(commit)):
        errors.append(f"invalid 40-hex commit SHA: {commit!r}")
    if expect_commit and commit != expect_commit:
        errors.append(f"commit mismatch: index={commit!r} vs expected={expect_commit!r}")

    mcp_count = len(manifest.get("mcpServers") or [])
    for lang in ("en", "zh"):
        top_desc = str((data.get("description") or {}).get(lang, ""))
        plug_desc = str((plugin.get("description") or {}).get(lang, ""))
        for label, text in ((f"description.{lang}", top_desc), (f"plugins[0].description.{lang}", plug_desc)):
            if not re.search(rf"(?<!\d){re.escape(str(counts['skills']))}(?!\d)", text):
                errors.append(f"{label} missing manifest skills count {counts['skills']}")
            if not re.search(rf"(?<!\d){re.escape(str(counts['agents']))}(?!\d)", text):
                errors.append(f"{label} missing manifest agents count {counts['agents']}")
            if not re.search(rf"(?<!\d){re.escape(str(counts['delegatingAgents']))}(?!\d)", text):
                errors.append(f"{label} missing manifest delegatingAgents count {counts['delegatingAgents']}")
            if not re.search(rf"(?<!\d){re.escape(str(mcp_count))}(?!\d)", text):
                errors.append(f"{label} missing manifest mcpServers count {mcp_count}")

    return errors


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="Validate an existing index only.")
    ap.add_argument("--expect-commit", default=None, help="Verify index.json pins this exact 40-hex commit SHA.")
    args = ap.parse_args()
    target = ROOT / "index.json"
    if args.check:
        errors = check_index(target, expect_commit=args.expect_commit)
        if errors:
            for err in errors:
                print(f"index.json ERROR: {err}", file=sys.stderr)
            return 1
        print("index.json: valid")
        return 0
    if args.expect_commit and not re.fullmatch(r"[0-9a-f]{40}", args.expect_commit):
        print(f"index.json ERROR: --expect-commit must be a 40-hex SHA, got {args.expect_commit!r}", file=sys.stderr)
        return 1
    pkg = load_pkg()
    head = args.expect_commit or git_head()
    data = build(commit=head)
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote index.json for {pkg['name']} {pkg['version']} at {head}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
