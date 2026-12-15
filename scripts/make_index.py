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
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PKG = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
REPO_URL = "https://github.com/AdaSeraph/DS-UE-Workflow-plugin"


def git_head() -> str:
    return subprocess.run(
        ["git", "-C", str(ROOT), "rev-parse", "HEAD"],
        check=True, capture_output=True, text=True,
    ).stdout.strip()


def build() -> dict:
    commit = git_head()
    icon = (ROOT / "icon.svg").read_bytes()
    icon_uri = "data:image/svg+xml;base64," + base64.b64encode(icon).decode("ascii")
    title = {"en": "UE Studio workflow", "zh": "UE Studio 工作流"}
    description = {
        "en": "Unreal Engine 5 game-studio workflow for DSH: 162 skills, 49 role agents, optional Unreal MCP, and Unreal MCP extension tooling.",
        "zh": "面向 DSH 的 Unreal Engine 5 游戏工作室工作流：162 个技能、49 个角色代理、可选的 Unreal MCP 和 Unreal MCP 扩展工具。",
    }
    return {
        "format": 1,
        "title": title,
        "description": description,
        "plugins": [
            {
                "name": PKG["name"],
                "title": title,
                "description": description,
                "icon": icon_uri,
                "author": "AdaSeraph",
                "homepage": PKG.get("homepage", REPO_URL),
                "repository": {"url": REPO_URL},
                "versions": [
                    {
                        "version": PKG["version"],
                        "publishTimestamp": int(time.time()),
                        "source": {
                            "type": "git",
                            "url": REPO_URL,
                            "commit": commit,
                        },
                        "engines": {"dsh": PKG["engines"]["dsh"]},
                    }
                ],
            }
        ],
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="Validate an existing index only.")
    args = ap.parse_args()
    target = ROOT / "index.json"
    if args.check:
        if not target.is_file():
            print("index.json is missing", file=sys.stderr)
            return 1
        data = json.loads(target.read_text(encoding="utf-8"))
        if data.get("format") != 1 or not data.get("plugins"):
            print("index.json is not a format-1 plugin index", file=sys.stderr)
            return 1
        print("index.json: valid")
        return 0
    head = git_head()
    data = build()
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote index.json for {PKG['name']} {PKG['version']} at {head}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
