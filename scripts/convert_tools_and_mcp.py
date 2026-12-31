#!/usr/bin/env python3
"""Reproducible DSH converter for studio/tools/, studio/tools/unreal-plugins/, and
studio/skills/ue5-mcp/references/.

Called by scripts/build.py as:
    convert_tools(studio_root: Path, snapshot_root: Path) -> dict

Design goals:
- Idempotent, rule-based conversions that work across upstream commits.
- Zero external dependencies (Python stdlib only).
- Leaves PR #1 blueprint-reader/{package.json,package-lock.json}, ue-specifiers/NOTICE,
  VibeUE C++ sources & MakePlugin.ps1, AssetTools.read_file, Maya *.settings.json,
  ALSAgentBridge.uplugin CreatedBy, test_stage0_foundation.py negative Windows-path test,
  and http://127.0.0.1:<port>/mcp URLs untouched.
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Callable


UNQUOTED_ROOT_RE = re.compile(r'(?<!")\$DSH_UE_STUDIO_ROOT\b')
# Matches $DSH_UE_STUDIO_ROOT/... only when NOT already enclosed in double quotes.
BARE_ROOT_PATH_RE = re.compile(
    r'(?<![A-Za-z0-9_/"\'])\$DSH_UE_STUDIO_ROOT(/[A-Za-z0-9_./{}-]*)'
)
# Matches developer-specific Windows clone path in tools/anim-build/build/**/*.py.
WIN_STUDIO_PATH_RE = re.compile(
    r'(r?)(["\'])D:(?:/|\\)AnmationBP(?:/|\\)Claude-Code-Game-Studios(?:/|\\)([^"\']*)\2'
)


def _read_lf(path: Path) -> str:
    return path.read_text(encoding="utf-8").replace("\r\n", "\n")


def _write_lf(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8", newline="\n")


def _update_file(
    studio_root: Path,
    rel: str,
    transform: Callable[[str], str],
    stats: dict[str, int],
    modified: set[str],
    area: str,
) -> bool:
    path = studio_root / rel
    if not path.is_file():
        return False
    before = _read_lf(path)
    after = transform(before)
    if after != before:
        _write_lf(path, after)
        modified.add(rel)
        stats[area] = stats.get(area, 0) + 1
        return True
    return False


def _replace_exact(text: str, pairs: list[tuple[str, str]]) -> str:
    for old, new in pairs:
        if old in text:
            text = text.replace(old, new)
    return text


def _quote_dsh_root_outside_quotes(text: str) -> str:
    """Quote unquoted $DSH_UE_STUDIO_ROOT/path tokens safely without double-quoting."""
    lines: list[str] = []
    for line in text.split("\n"):
        if "$DSH_UE_STUDIO_ROOT" not in line:
            lines.append(line)
            continue
        out = []
        in_dq = False
        in_sq = False
        i = 0
        n = len(line)
        while i < n:
            ch = line[i]
            if ch == "\\" and not in_sq and i + 1 < n:
                out.append(line[i : i + 2])
                i += 2
                continue
            if ch == "'" and not in_dq:
                in_sq = not in_sq
                out.append(ch)
                i += 1
                continue
            if ch == '"' and not in_sq:
                in_dq = not in_dq
                out.append(ch)
                i += 1
                continue
            if not in_dq and not in_sq and line.startswith("$DSH_UE_STUDIO_ROOT", i):
                m = re.match(r"\$DSH_UE_STUDIO_ROOT(?:/[A-Za-z0-9_./{}-]*)?", line[i:])
                if m:
                    tok = m.group(0)
                    out.append(f'"{tok}"')
                    i += len(tok)
                    continue
            out.append(ch)
            i += 1
        lines.append("".join(out))
    return "\n".join(lines)


def _insert_import_os_safe(text: str) -> str:
    """Insert `import os` after any shebang, module docstring, and `from __future__` imports."""
    lines = text.splitlines(keepends=True)
    idx = 0
    if idx < len(lines) and lines[idx].startswith("#!"):
        idx += 1
    while idx < len(lines) and (lines[idx].lstrip().startswith("#") or not lines[idx].strip()):
        idx += 1
    if idx < len(lines):
        stripped = lines[idx].lstrip()
        if stripped.startswith(('"""', "'''")):
            quote = stripped[:3]
            if stripped.count(quote) >= 2 and len(stripped) > 3:
                idx += 1
            else:
                idx += 1
                while idx < len(lines) and quote not in lines[idx]:
                    idx += 1
                idx += 1
    last_future = -1
    scan = idx
    while scan < len(lines):
        s = lines[scan].strip()
        if not s or s.startswith("#"):
            scan += 1
            continue
        if s.startswith("from __future__ import"):
            last_future = scan
            scan += 1
            continue
        break
    insert_at = last_future + 1 if last_future >= 0 else idx
    lines.insert(insert_at, "import os\n")
    return "".join(lines)


def _anim_build_studio_expr(rel_path: Path, subpath: str) -> str:
    """Build a portable Python expression resolving <STUDIO>/<subpath> via env or __file__."""
    # depth from <STUDIO> to file's parent directory
    depth = len(rel_path.parent.parts)
    ups = ", ".join('".."' for _ in range(depth))
    parts = [p for p in subpath.replace("\\", "/").split("/") if p]
    tail = ", ".join(f'"{p}"' for p in parts)
    base = (
        '(os.environ.get("DSH_UE_STUDIO_ROOT") or '
        f'(os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), {ups})) '
        'if "__file__" in globals() else "."))'
    )
    return f"os.path.join({base}, {tail})" if tail else base


def _convert_anim_build(studio_root: Path, stats: dict[str, int], modified: set[str]) -> None:
    base = studio_root / "tools" / "anim-build"
    if not base.is_dir():
        return

    # 1. Quote unquoted $DSH_UE_STUDIO_ROOT in markdown/shell docs.
    for path in sorted(base.rglob("*")):
        if path.is_file() and path.suffix in {".md", ".sh"}:
            rel = path.relative_to(studio_root).as_posix()
            _update_file(studio_root, rel, _quote_dsh_root_outside_quotes, stats, modified, "anim_build")

    # 2. Replace hardcoded developer studio clone paths in tools/anim-build/**/*.py
    #    (never touches test_stage0_foundation.py's negative Windows-path test).
    for path in sorted(base.rglob("*.py")):
        if path.name == "test_stage0_foundation.py":
            continue
        rel_path = path.relative_to(studio_root)
        rel = rel_path.as_posix()
        text = _read_lf(path)
        if "Claude-Code-Game-Studios" not in text:
            continue

        def _repl(m: re.Match[str], rp: Path = rel_path) -> str:
            return _anim_build_studio_expr(rp, m.group(3))

        new_text = WIN_STUDIO_PATH_RE.sub(_repl, text)
        if new_text != text:
            if not re.search(r"^(?:import os\b|from os import\b)", new_text, re.M):
                # Ensure os is available after module docstring and future imports.
                new_text = _insert_import_os_safe(new_text)
            _write_lf(path, new_text)
            modified.add(rel)
            stats["anim_build"] = stats.get("anim_build", 0) + 1

    # 3. Fix test_codex_01_gasp_core.py:31 (.mcp.json -> DSH installer state JSON).
    _update_file(
        studio_root,
        "tools/anim-build/tests/test_codex_01_gasp_core.py",
        lambda t: t.replace(
            'MCP_JSON = ROOT / ".mcp.json"',
            'MCP_JSON = Path(os.environ.get("DSH_MCP_STATE_JSON") or '
            '(Path(os.environ.get("DSH_HOME") or (Path.home() / ".dsh")) / '
            '"ue-studio-mcp-installer-state.json"))',
        ),
        stats,
        modified,
        "anim_build",
    )

    # 4. Tighten animloco_cli.validate_animloco_port() against bool, float, and leading zeros.
    old_validate_port = (
        "def validate_animloco_port(port: int = ANIMLOCO_PORT) -> int:\n"
        '    """Validate an isolated AnimLoco MCP port in the allowed 8011..8029 range."""\n'
        "    try:\n"
        "        value = int(port)\n"
        "    except (TypeError, ValueError) as exc:\n"
        '        raise AnimLocoCliError("AnimLoco MCP port must be an integer") from exc\n'
        "    if value == 8000 or not (ANIMLOCO_PORT_MIN <= value <= ANIMLOCO_PORT_MAX):\n"
        "        raise AnimLocoCliError(\n"
        '            f"AnimLoco requires an isolated MCP port in {ANIMLOCO_PORT_MIN}..{ANIMLOCO_PORT_MAX} (got {value}; port 8000 is forbidden)"\n'
        "        )\n"
        "    return value"
    )
    new_validate_port = (
        "def validate_animloco_port(port: int = ANIMLOCO_PORT) -> int:\n"
        '    """Validate an isolated AnimLoco MCP port in the allowed 8011..8029 range."""\n'
        "    if isinstance(port, bool) or isinstance(port, float):\n"
        '        raise AnimLocoCliError("AnimLoco MCP port must be an integer")\n'
        "    if isinstance(port, str):\n"
        "        raw = port.strip()\n"
        '        if not raw or not raw.isascii() or not raw.isdigit() or raw.startswith("0"):\n'
        '            raise AnimLocoCliError("AnimLoco MCP port must be an integer without leading zeros")\n'
        "        value = int(raw)\n"
        "    elif isinstance(port, int):\n"
        "        value = port\n"
        "    else:\n"
        '        raise AnimLocoCliError("AnimLoco MCP port must be an integer")\n'
        "    if value == 8000 or not (ANIMLOCO_PORT_MIN <= value <= ANIMLOCO_PORT_MAX):\n"
        "        raise AnimLocoCliError(\n"
        '            f"AnimLoco requires an isolated MCP port in {ANIMLOCO_PORT_MIN}..{ANIMLOCO_PORT_MAX} (got {value}; port 8000 is forbidden)"\n'
        "        )\n"
        "    return value"
    )
    _update_file(
        studio_root,
        "tools/anim-build/animloco_cli.py",
        lambda t: t.replace(old_validate_port, new_validate_port, 1),
        stats,
        modified,
        "anim_build",
    )

    # 5. Keep test_m1_wrappers_and_cli.py from dropping recipes/__pycache__/ via child subprocess.
    _update_file(
        studio_root,
        "tools/anim-build/tests/test_m1_wrappers_and_cli.py",
        lambda t: t.replace(
            "proc = subprocess.run([PYTHON_EXE, str(CLI_PATH), *argv], capture_output=True, text=True, check=False)",
            'child_env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}\n'
            '                proc = subprocess.run([PYTHON_EXE, "-B", str(CLI_PATH), *argv], env=child_env, capture_output=True, text=True, check=False)',
        ),
        stats,
        modified,
        "anim_build",
    )


def _convert_unreal_plugins(studio_root: Path, stats: dict[str, int], modified: set[str]) -> None:
    # Keep VibeUE C++ sources, MakePlugin.ps1, VibeUEMcpStatus*.cpp, BlueprintDumpTool/, and HTTP /mcp untouched.
    _update_file(
        studio_root,
        "tools/unreal-plugins/README.md",
        lambda t: _replace_exact(
            t,
            [
                (
                    "- **Do not run `VibeUE.GenerateAgentConfig`**: it writes a managed block into `CLAUDE.md`.",
                    "- **Do not run `VibeUE.GenerateAgentConfig`**: it writes a managed block into the "
                    "project's legacy `CLAUDE.md` (whereas DSH reads `AGENTS.md`).",
                ),
                (
                    "- **Do not run `VibeUE.GenerateAgentConfig`**: it writes a managed block into `<STUDIO>/STUDIO.md`.",
                    "- **Do not run `VibeUE.GenerateAgentConfig`**: it writes a managed block into the "
                    "project's legacy `CLAUDE.md` (whereas DSH reads `AGENTS.md`).",
                ),
            ],
        ),
        stats,
        modified,
        "unreal_plugins",
    )

    def _vibeue_readme(t: str) -> str:
        old_block = (
            "### Step 3 — Connect your agent\n\n"
            "Two console commands from the editor (open the console with `` ` ``):\n\n"
            "**1. Write the MCP server config** (`.mcp.json` at the project root):\n"
            "```\n"
            "ModelContextProtocol.GenerateClientConfig ClaudeCode\n"
            "```\n"
            "(supports `ClaudeCode`, `Cursor`, `VSCode`, `Gemini`, `Codex`, or `All`.)\n\n"
            "**2. Write VibeUE's agent guide** so the assistant uses the efficient patterns:\n"
            "```\n"
            "VibeUE.GenerateAgentConfig ClaudeCode\n"
            "```\n"
            "This writes the guide to the correct file for your agent — `<STUDIO>/STUDIO.md` (DeepSeek Harness), `GEMINI.md`\n"
            "(Gemini), `AGENTS.md` (Codex / Hermes / Cursor), or `.github/copilot-instructions.md` (Copilot) — or pass\n"
            "`All` to write <STUDIO>/STUDIO.md + GEMINI.md + AGENTS.md at once. It resolves the plugin location\n"
            "automatically, so it works whether VibeUE was installed from **FAB** or **Git**. The guide goes in a\n"
            "managed block, so re-run any time to refresh without disturbing your own notes. Pass `import` to link\n"
            "the guide with a one-line `@import` instead of copying it (DeepSeek Harness / Gemini only — other agents\n"
            "don't resolve imports, so they always get a copy)."
        )
        new_block = (
            "### Step 3 — Connect your agent (DSH)\n\n"
            "VibeUE registers onto Epic's `ModelContextProtocol` endpoint (`http://127.0.0.1:8000/mcp` by default).\n\n"
            "**1. Enable the DSH MCP server row** (`ue-studio-mcp-unreal` in `cordis.patch.yml`, disabled by default),\n"
            "or generate a custom-port / proxy configuration with:\n"
            "```bash\n"
            'bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" dsh-config --format yaml --channels epic,vibeue\n'
            "```\n\n"
            "**2. Agent guidance in DSH:** this studio already ships VibeUE's usage guidance under\n"
            "`skills/ue5-mcp/references/vibeue.md`. Do **not** run `VibeUE.GenerateAgentConfig` inside a DSH\n"
            "project — it writes a managed block into a legacy instruction file (`CLAUDE.md`) instead of DSH's\n"
            "`AGENTS.md`."
        )
        t = t.replace(old_block, new_block)
        # Also handle unmodified upstream wording (CLAUDE.md / Claude Code) in case build.py didn't pre-replace it.
        t = re.sub(
            r"### Step 3 — Connect your agent\n\nTwo console commands from the editor.*?don't resolve imports, so they always get a copy\)\.",
            new_block,
            t,
            flags=re.S,
        )
        return t

    _update_file(studio_root, "tools/unreal-plugins/VibeUE/README.md", _vibeue_readme, stats, modified, "unreal_plugins")

    _update_file(
        studio_root,
        "tools/unreal-plugins/VibeUE/docs/Toolset-Comparison-and-Consolidation.md",
        lambda t: t.replace(
            "doing something Claude (or any agent) on Epic's endpoint otherwise could not do.",
            "doing something an agent on Epic's endpoint otherwise could not do.",
        ),
        stats,
        modified,
        "unreal_plugins",
    )

    _update_file(
        studio_root,
        "tools/unreal-plugins/AnimLoco/README.md",
        lambda t: _quote_dsh_root_outside_quotes(
            t.replace(
                "The Studio repository `.mcp.json` is local configuration and is never changed by these commands.",
                "DSH MCP server configuration (`cordis.patch.yml` and `$DSH_HOME/ue-studio-mcp-installer-state.json`) "
                "is local configuration and is never changed by these commands.",
            )
        ),
        stats,
        modified,
        "unreal_plugins",
    )

    _update_file(
        studio_root,
        "tools/unreal-plugins/AnimLoco/Content/Python/animloco/core/dump_diff.py",
        lambda t: t.replace("(CLAUDE.md, Context Management)", "(STUDIO.md / AGENTS.md, Context Management)"),
        stats,
        modified,
        "unreal_plugins",
    )


def _convert_blueprint_reader(studio_root: Path, stats: dict[str, int], modified: set[str]) -> None:
    # NEVER touch package.json or package-lock.json (PR #1 preservation).
    _update_file(
        studio_root,
        "tools/blueprint-reader/README.md",
        lambda t: _replace_exact(
            t,
            [
                (
                    "| `node scripts/install-skill.mjs claude` | `~/.claude/skills/blueprint-reader` |",
                    "| `node scripts/install-skill.mjs dsh` | `$DSH_SKILLS_DIR/blueprint-reader` (default `~/.dsh/skills/blueprint-reader`) |",
                ),
                (
                    "`~` means your user profile directory. These locations follow the "
                    "[Codex local-skill documentation](https://developers.openai.com/codex/skills/) and "
                    "[DeepSeek Harness personal-skill documentation](https://code.claude.com/docs/en/skills). "
                    "DeepSeek Harness's local installation does not install the reader into Cowork or a cloud chat environment.",
                    "`~` means your user profile directory. The Codex path follows the "
                    "[Codex local-skill documentation](https://developers.openai.com/codex/skills/). "
                    "In this bundle, DeepSeek Harness already loads bundled studio skills from `$DSH_UE_STUDIO_ROOT/skills`; "
                    "standalone installation targets `$DSH_SKILLS_DIR` (or `~/.dsh/skills`).",
                ),
                (
                    "`~` means your user profile directory. These locations follow the "
                    "[Codex local-skill documentation](https://developers.openai.com/codex/skills/) and "
                    "[Claude Code personal-skill documentation](https://code.claude.com/docs/en/skills). "
                    "Claude Code's local installation does not install the reader into Cowork or a cloud chat environment.",
                    "`~` means your user profile directory. The Codex path follows the "
                    "[Codex local-skill documentation](https://developers.openai.com/codex/skills/). "
                    "In this bundle, DeepSeek Harness already loads bundled studio skills from `$DSH_UE_STUDIO_ROOT/skills`; "
                    "standalone installation targets `$DSH_SKILLS_DIR` (or `~/.dsh/skills`).",
                ),
                (
                    "If `CLAUDE_CONFIG_DIR` is set, the installer uses its `skills/blueprint-reader` directory.",
                    "If `DSH_SKILLS_DIR` is set, the installer places `blueprint-reader` inside it (default `~/.dsh/skills`).",
                ),
                (
                    "For Claude, use `<STUDIO>/skills/blueprint-reader` and the `claude` installer target.",
                    "For DeepSeek Harness, use `$DSH_SKILLS_DIR/blueprint-reader` (or `~/.dsh/skills/blueprint-reader`) and the `dsh` installer target.",
                ),
                (
                    "For Claude, use `~/.claude/skills/blueprint-reader` and the `claude` installer target.",
                    "For DeepSeek Harness, use `$DSH_SKILLS_DIR/blueprint-reader` (or `~/.dsh/skills/blueprint-reader`) and the `dsh` installer target.",
                ),
            ],
        ),
        stats,
        modified,
        "blueprint_reader",
    )

    _update_file(
        studio_root,
        "tools/blueprint-reader/scripts/install-skill.mjs",
        lambda _t: (
            "#!/usr/bin/env node\n"
            "import { cp, mkdir, access, rename, rm, symlink, realpath } from 'node:fs/promises';\n"
            "import { homedir } from 'node:os';\n"
            "import { join, dirname, parse } from 'node:path';\n"
            "import { fileURLToPath } from 'node:url';\n"
            "import { isMainModule } from './entrypoint.mjs';\n\n"
            "const root = fileURLToPath(new URL('../', import.meta.url));\n"
            "export async function installSkill(\n"
            "  target = 'both',\n"
            "  {\n"
            "    sourceRoot = root,\n"
            "    userRoot = homedir(),\n"
            "    dshSkillsDir = join(userRoot, '.dsh', 'skills'),\n"
            "    legacyCodexRoot = join(userRoot, '.codex'),\n"
            "    allowSystemDrive = false,\n"
            "  } = {}\n"
            ") {\n"
            "  if (!['codex', 'dsh', 'both'].includes(target)) throw new Error('Choose codex, dsh or both.');\n"
            "  await access(join(sourceRoot, 'node_modules/ueblueprint/package.json'));\n"
            "  if (\n"
            "    process.platform === 'win32' &&\n"
            "    !allowSystemDrive &&\n"
            "    parse(await realpath(sourceRoot)).root.toLowerCase() === `${process.env.SystemDrive || 'C:'}\\\\`.toLowerCase()\n"
            "  ) {\n"
            "    throw new Error('Keep the source checkout and dependencies on a verified non-system data volume before installation.');\n"
            "  }\n"
            "  if (target !== 'dsh') {\n"
            "    for (const base of new Set([join(userRoot, '.codex'), legacyCodexRoot])) {\n"
            "      const legacy = join(base, 'skills', 'blueprint-reader');\n"
            "      try {\n"
            "        await access(legacy);\n"
            "        throw new Error(`Legacy Codex installation found: ${legacy}. Move it outside the skills folders before installing to .agents/skills; see README.md.`);\n"
            "      } catch (error) {\n"
            "        if (error.code !== 'ENOENT') throw error;\n"
            "      }\n"
            "    }\n"
            "  }\n"
            "  const destinations = (target === 'both' ? ['codex', 'dsh'] : [target]).map(x =>\n"
            "    x === 'codex' ? join(userRoot, '.agents', 'skills', 'blueprint-reader') : join(dshSkillsDir, 'blueprint-reader')\n"
            "  );\n"
            "  for (const destination of destinations) {\n"
            "    try {\n"
            "      await access(destination);\n"
            "      throw new Error(`Already installed: ${destination}. Move the old installation aside before updating.`);\n"
            "    } catch (error) {\n"
            "      if (error.code !== 'ENOENT') throw error;\n"
            "    }\n"
            "  }\n"
            "  for (const destination of destinations) {\n"
            "    await mkdir(dirname(destination), { recursive: true });\n"
            "    if (process.platform === 'win32') {\n"
            "      await symlink(sourceRoot, destination, 'junction');\n"
            "      console.log(`Linked ${destination} -> ${sourceRoot}; keep this data-volume checkout available.`);\n"
            "      continue;\n"
            "    }\n"
            "    const staging = `${destination}.install-${process.pid}`;\n"
            "    try {\n"
            "      await mkdir(staging);\n"
            "      for (const name of ['SKILL.md', 'README.md', 'LICENSE', 'agents', 'assets', 'references', 'scripts', 'tests', 'web', 'helper', 'package.json', 'package-lock.json', 'node_modules'])\n"
            "        await cp(join(sourceRoot, name), join(staging, name), { recursive: true, dereference: true });\n"
            "      await rename(staging, destination);\n"
            "      console.log(`Installed ${destination}`);\n"
            "    } finally {\n"
            "      await rm(staging, { recursive: true, force: true });\n"
            "    }\n"
            "  }\n"
            "}\n\n"
            "if (isMainModule(import.meta.url)) {\n"
            "  const args = process.argv.slice(2), allowSystemDrive = args.includes('--allow-system-drive');\n"
            "  const positional = args.filter(x => x !== '--allow-system-drive');\n"
            "  if (positional.length > 1) {\n"
            "    console.error('Usage: node scripts/install-skill.mjs [codex|dsh|both] [--allow-system-drive]');\n"
            "    process.exitCode = 1;\n"
            "  } else {\n"
            "    installSkill(positional[0] || 'both', {\n"
            "      dshSkillsDir: process.env.DSH_SKILLS_DIR || join(process.env.DSH_HOME || join(homedir(), '.dsh'), 'skills'),\n"
            "      legacyCodexRoot: process.env.CODEX_HOME || join(homedir(), '.codex'),\n"
            "      allowSystemDrive,\n"
            "    }).catch(error => {\n"
            "      console.error(`Install failed: ${error.message}\\nRun npm ci --ignore-scripts first if dependencies are missing.`);\n"
            "      process.exitCode = 1;\n"
            "    });\n"
            "  }\n"
            "}\n"
        ),
        stats,
        modified,
        "blueprint_reader",
    )

    _update_file(
        studio_root,
        "tools/blueprint-reader/tests/install.test.mjs",
        lambda _t: (
            "import test from 'node:test';\n"
            "import assert from 'node:assert/strict';\n"
            "import { mkdtemp, mkdir, readFile, rm, access, symlink } from 'node:fs/promises';\n"
            "import { join } from 'node:path';\n"
            "import { fileURLToPath } from 'node:url';\n"
            "import { spawnSync } from 'node:child_process';\n"
            "import { installSkill } from '../scripts/install-skill.mjs';\n\n"
            "const root = fileURLToPath(new URL('../', import.meta.url));\n"
            "async function sandbox(t) {\n"
            "  const work = join(root, 'work'); await mkdir(work, { recursive: true });\n"
            "  const path = await mkdtemp(join(work, 'install-test-'));\n"
            "  t.after(() => rm(path, { recursive: true, force: true }));\n"
            "  return path;\n"
            "}\n\n"
            "test('fresh Codex and DSH installations include licenses, docs and working dependencies', async t => {\n"
            "  const userRoot = await sandbox(t);\n"
            "  await installSkill('both', { userRoot, allowSystemDrive: true });\n"
            "  for (const installed of [\n"
            "    join(userRoot, '.agents', 'skills', 'blueprint-reader'),\n"
            "    join(userRoot, '.dsh', 'skills', 'blueprint-reader'),\n"
            "  ]) {\n"
            "    assert.equal(await readFile(join(installed, 'LICENSE'), 'utf8'), await readFile(join(root, 'LICENSE'), 'utf8'));\n"
            "    assert.match(await readFile(join(installed, 'README.md'), 'utf8'), /Things to Try/);\n"
            "    await access(join(installed, 'node_modules/ueblueprint/LICENSE'));\n"
            "    const result = spawnSync(process.execPath, [join(installed, 'scripts/read-blueprint.mjs'), '-'], {\n"
            "      encoding: 'utf8', input: 'Begin Object Class=/Script/BlueprintGraph.K2Node_Event Name=\"Start\"\\nEventReference=(MemberName=\"ReceiveBeginPlay\")\\nEnd Object',\n"
            "    });\n"
            "    assert.equal(result.status, 0, result.stderr); assert.match(result.stdout, /BLUEPRINT BRIEF/);\n"
            "  }\n"
            "  await assert.rejects(installSkill('both', { userRoot, allowSystemDrive: true }), /Already installed/);\n"
            "});\n\n"
            "test('legacy Codex installation blocks a duplicate before either destination is written', async t => {\n"
            "  const userRoot = await sandbox(t);\n"
            "  await mkdir(join(userRoot, '.codex/skills/blueprint-reader'), { recursive: true });\n"
            "  await assert.rejects(installSkill('both', { userRoot, allowSystemDrive: true }), /Legacy Codex installation/);\n"
            "  await assert.rejects(access(join(userRoot, '.agents/skills/blueprint-reader')));\n"
            "  await assert.rejects(access(join(userRoot, '.dsh/skills/blueprint-reader')));\n"
            "});\n\n"
            "test('CLI runs through a directory symlink or Windows junction', async t => {\n"
            "  const work = await sandbox(t), linked = join(work, 'reader-link');\n"
            "  await symlink(root, linked, process.platform === 'win32' ? 'junction' : 'dir');\n"
            "  const result = spawnSync(process.execPath, [join(linked, 'scripts/read-blueprint.mjs'), '-'], {\n"
            "    encoding: 'utf8', input: 'Begin Object Class=/Script/BlueprintGraph.K2Node_Event Name=\"Start\"\\nEventReference=(MemberName=\"ReceiveBeginPlay\")\\nEnd Object',\n"
            "  });\n"
            "  assert.equal(result.status, 0, result.stderr);\n"
            "  assert.match(result.stdout, /BLUEPRINT BRIEF/);\n"
            "});\n\n"
            "test('installer supports a relocated DSH skills directory', async t => {\n"
            "  const userRoot = await sandbox(t), dshSkillsDir = join(userRoot, 'relocated-dsh', 'skills');\n"
            "  await installSkill('dsh', { userRoot, dshSkillsDir, allowSystemDrive: true });\n"
            "  await access(join(dshSkillsDir, 'blueprint-reader/SKILL.md'));\n"
            "  await assert.rejects(access(join(userRoot, '.dsh/skills/blueprint-reader')));\n"
            "});\n"
        ),
        stats,
        modified,
        "blueprint_reader",
    )

    _update_file(
        studio_root,
        "tools/blueprint-reader/web/build.mjs",
        lambda t: _replace_exact(
            t,
            [
                ("compact brief for Codex or Claude.", "compact brief for Codex or DeepSeek Harness."),
                ("Get the Codex / Claude skill</a>", "Get the Codex / DSH skill</a>"),
            ],
        ),
        stats,
        modified,
        "blueprint_reader",
    )


def _convert_anim_dump(studio_root: Path, stats: dict[str, int], modified: set[str]) -> None:
    base = studio_root / "tools" / "anim-dump"
    if not base.is_dir():
        return
    for path in sorted(base.rglob("*")):
        if path.is_file() and path.suffix in {".md", ".sh"}:
            rel = path.relative_to(studio_root).as_posix()
            _update_file(studio_root, rel, _quote_dsh_root_outside_quotes, stats, modified, "anim_dump")

    _update_file(
        studio_root,
        "tools/anim-dump/INSTALL.md",
        lambda t: _replace_exact(
            t,
            [
                (
                    "`anim-dump` `.mcp.json` entry.",
                    "`anim-dump` entry in DSH installer state (`$DSH_HOME/ue-studio-mcp-installer-state.json`).",
                ),
                (
                    "Register the server for this developer only (never a committed `.mcp.json`,\n"
                    "`<STUDIO>/tools/mcp/README.md`), e.g. `claude mcp add --scope local unrealMCP -- uv --directory <unreal-mcp>/Python run unreal_mcp_server.py`.",
                    "Generate a DSH stdio configuration entry locally (never commit local server configs;\n"
                    "see `<STUDIO>/tools/mcp/README.md`):\n\n"
                    "```bash\n"
                    'bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" dsh-config --format yaml --channels anim-dump --host-dir "<unreal-mcp>"\n'
                    "```",
                ),
            ],
        ),
        stats,
        modified,
        "anim_dump",
    )

    _update_file(
        studio_root,
        "tools/anim-dump/dump_diff.py",
        lambda t: t.replace("(CLAUDE.md, Context Management)", "(STUDIO.md / AGENTS.md, Context Management)"),
        stats,
        modified,
        "anim_dump",
    )


def _convert_als_reconstruction(studio_root: Path, stats: dict[str, int], modified: set[str]) -> None:
    base = studio_root / "tools" / "als-reconstruction"
    if not base.is_dir():
        return

    # 1. Quote unquoted $DSH_UE_STUDIO_ROOT across .md/.sh files.
    for path in sorted(base.rglob("*")):
        if path.is_file() and path.suffix in {".md", ".sh"}:
            rel = path.relative_to(studio_root).as_posix()
            _update_file(studio_root, rel, _quote_dsh_root_outside_quotes, stats, modified, "als_reconstruction")

    # 2. Clean doc/comment references (preserving ALSAgentBridge.uplugin CreatedBy provenance).
    _update_file(
        studio_root,
        "tools/als-reconstruction/procedures/acceptance-handoff.md",
        lambda t: _replace_exact(
            t,
            [
                (
                    "- no `<STUDIO>/STUDIO.md`, no project `<STUDIO>/settings.json` (so no hooks), no other agents or skills, no reports or checkpoints;",
                    "- no project `AGENTS.md` or legacy project instruction/settings files, no other agents or skills, no reports or checkpoints;",
                ),
                (
                    "- no `CLAUDE.md`, no project `.claude/settings.json` (so no hooks), no other agents or skills, no reports or checkpoints;",
                    "- no project `AGENTS.md` or legacy project instruction/settings files, no other agents or skills, no reports or checkpoints;",
                ),
                (
                    "- `settings.json`: permission denials for the forbidden paths;",
                    "- `settings.json`: runner permission denials for the forbidden paths;",
                ),
                (
                    "- `E:/claudelearning/ALSRefactored` and the repository the delivery was cloned from;",
                    "- the upstream ALS-Refactored source checkout and the repository the delivery was cloned from;",
                ),
                (
                    "- Claude transcripts, memory and scratchpads.",
                    "- prior agent transcripts, memory and scratchpads.",
                ),
                (
                    "- no `<STUDIO>/STUDIO.md` in `D:/` or `D:/ALSRecon`;\n- the user's `~/.claude/settings.json` has no hooks;",
                    "- no inherited project instruction file in the attempt parent directories;\n- the runner user profile has no extra hooks enabled;",
                ),
                (
                    "- no `CLAUDE.md` in `D:/` or `D:/ALSRecon`;\n- the user's `~/.claude/settings.json` has no hooks;",
                    "- no inherited project instruction file in the attempt parent directories;\n- the runner user profile has no extra hooks enabled;",
                ),
                (
                    "The script first checks `claude auth status` and refuses to start (leaving the attempt unused) when the CLI is not\n"
                    "logged in: attempt-1 (2026-10-02) ended at its first turn on an expired login. It then starts `claude -p` headless and",
                    "The script first checks the configured headless runner's auth status (via `--runner` or `ALSR_AGENT_CLI`) and refuses to start\n"
                    "(leaving the attempt unused) when not logged in: attempt-1 (2026-10-02) ended at its first turn on an expired login. It then starts the headless runner",
                ),
            ],
        ),
        stats,
        modified,
        "als_reconstruction",
    )

    for rel in (
        "tools/als-reconstruction/scripts/manifest/build_scope_manifest.py",
        "tools/als-reconstruction/manifest/scope-manifest.json",
    ):
        _update_file(
            studio_root,
            rel,
            lambda t: t.replace(
                ".claude/skills/als-reconstruct/references/landscape-audit.md",
                "skills/als-reconstruct/references/landscape-audit.md",
            ),
            stats,
            modified,
            "als_reconstruction",
        )

    _update_file(
        studio_root,
        "tools/als-reconstruction/scripts/pipeline/landscape_audit.py",
        lambda t: t.replace(".claude/docs: helpers emit observations", "docs: helpers emit observations"),
        stats,
        modified,
        "als_reconstruction",
    )

    _update_file(
        studio_root,
        "tools/als-reconstruction/scripts/acceptance/identity_check.py",
        lambda t: _replace_exact(
            t,
            [
                (
                    "DELIVERY_PATHS = ['tools/als-reconstruction', '.claude/skills/als-reconstruct', '.claude/agents/als-reconstruction-engineer.md']",
                    "DELIVERY_PATHS = ['tools/als-reconstruction', 'skills/als-reconstruct', 'agents/als-reconstruction-engineer.md']",
                ),
                (
                    "(tools/als-reconstruction, .claude/skills/als-reconstruct,\n  .claude/agents/als-reconstruction-engineer.md)",
                    "(tools/als-reconstruction, skills/als-reconstruct,\n  agents/als-reconstruction-engineer.md)",
                ),
            ],
        ),
        stats,
        modified,
        "als_reconstruction",
    )

    _update_file(
        studio_root,
        "tools/als-reconstruction/scripts/acceptance/audit_h_session.py",
        lambda t: t.replace(
            "(claude -p --output-format stream-json)",
            "(headless runner --output-format stream-json)",
        ),
        stats,
        modified,
        "als_reconstruction",
    )

    def _convert_prepare_h(t: str) -> str:
        t = _replace_exact(
            t,
            [
                (
                    "delivery/   sparse checkout of <commit> holding only the delivery: .claude/skills/als-reconstruct/,\n"
                    "              .claude/agents/als-reconstruction-engineer.md, tools/als-reconstruction/ (no CLAUDE.md, no project",
                    "delivery/   sparse checkout of <commit> holding only the delivery: skills/als-reconstruct/,\n"
                    "              agents/als-reconstruction-engineer.md, tools/als-reconstruction/ (no AGENTS.md, no project",
                ),
                (
                    "DELIVERY_PATHS = ['/.claude/skills/als-reconstruct/', '/.claude/agents/als-reconstruction-engineer.md',\n"
                    "                  '/tools/als-reconstruction/']",
                    "DELIVERY_PATHS = ['/skills/als-reconstruct/', '/agents/als-reconstruction-engineer.md',\n"
                    "                  '/tools/als-reconstruction/']",
                ),
                (
                    "             'D:/ALSRecon/bundle-bootstrap-test-0447', 'D:/ALSRecon/work', 'D:/ALSRecon/DDC', 'E:/claudelearning/ALSRefactored',\n"
                    "             'E:/claudelearning/Claude-Code-Game-Studios', 'C:/Users/Ada/.claude/projects', 'C:/Users/Ada/AppData/Local/Temp/claude']",
                    "             'D:/ALSRecon/bundle-bootstrap-test-0447', 'D:/ALSRecon/work', 'D:/ALSRecon/DDC',\n"
                    "             *[p for p in os.environ.get('ALSR_FORBIDDEN_EXTRA', '').split(os.pathsep) if p]]",
                ),
                (
                    "D:/ALSRecon/source, D:/ALSRecon/evidence, D:/ALSRecon/inputs, E:/claudelearning/ALSRefactored, the repository this",
                    "D:/ALSRecon/source, D:/ALSRecon/evidence, D:/ALSRecon/inputs, the ALS-Refactored source checkout, the repository this",
                ),
                (
                    "    repo = opts.get('--repo', 'E:/claudelearning/Claude-Code-Game-Studios')",
                    "    repo = opts.get('--repo') or os.environ.get('DSH_UE_STUDIO_REPO', '')\n"
                    "    if not repo:\n"
                    "        raise SystemExit('pass --repo <git repo> or set DSH_UE_STUDIO_REPO')",
                ),
                (
                    "    with open(f'{attempt}/session/settings.json', 'w', encoding='utf-8', newline='\\n') as f:",
                    "    # Emit runner permission denials file (session/settings.json).\n"
                    "    with open(f'{attempt}/session/settings.json', 'w', encoding='utf-8', newline='\\n') as f:",
                ),
            ],
        )
        t = t.replace(
            "    # Emit runner permission denials file (session/settings.json).\n"
            "    # Emit runner permission denials file (session/settings.json).\n",
            "    # Emit runner permission denials file (session/settings.json).\n",
        )
        return t

    _update_file(
        studio_root,
        "tools/als-reconstruction/scripts/acceptance/prepare_h_workspace.py",
        _convert_prepare_h,
        stats,
        modified,
        "als_reconstruction",
    )

    _update_file(
        studio_root,
        "tools/als-reconstruction/scripts/acceptance/run_h_session.py",
        lambda _t: (
            '"""Start the fresh-session acceptance (requirement H) as a new, headless agent session (operator step).\n\n'
            "Usage: py -3 run_h_session.py <AttemptDir> [--runner <cli path>] [--max-turns 400]\n\n"
            "Runs `<runner> -p <session/request.md>` detached, with the working directory <AttemptDir>/delivery (so only the\n"
            "delivery's skill and agent load and no project AGENTS.md, hooks or memory of another project apply), the environment\n"
            "from session/env.json and the permission denials from session/settings.json. Every message and tool call is streamed\n"
            "to session/stream.jsonl (stream-json), stderr to session/stderr.log; session/run.json records the command, PID and start.\n"
            "The session is a new conversation: it receives the request text and nothing else from the operator.\n"
            "Refuses to start (and leaves the attempt unused) when `<runner> auth status` does not report a login.\n"
            '"""\n'
            "import json\n"
            "import os\n"
            "import subprocess\n"
            "import sys\n"
            "import time\n\n\n"
            "def main():\n"
            "    args = [a for a in sys.argv[1:] if not a.startswith('--')]\n"
            "    opts = {k: sys.argv[sys.argv.index(k) + 1] for k in ('--runner', '--max-turns') if k in sys.argv}\n"
            "    for v in opts.values():\n"
            "        if v in args:\n"
            "            args.remove(v)\n"
            "    attempt = args[0].replace('\\\\', '/').rstrip('/')\n"
            "    runner = opts.get('--runner') or os.environ.get('ALSR_AGENT_CLI', '')\n"
            "    if not runner:\n"
            "        raise SystemExit('pass --runner <headless agent CLI> or set ALSR_AGENT_CLI')\n"
            "    session = f'{attempt}/session'\n"
            "    if os.path.exists(f'{session}/run.json'):\n"
            "        raise SystemExit(f'{session}/run.json exists: this attempt was started already')\n"
            "    # Pre-flight: a logged-out CLI ends the session at its first turn (attempt-1, 2026-10-02) and burns the attempt.\n"
            "    status = subprocess.run([runner, 'auth', 'status'], capture_output=True, text=True)\n"
            "    try:\n"
            "        logged_in = json.loads(status.stdout).get('loggedIn') is True\n"
            "    except ValueError:\n"
            "        logged_in = False\n"
            "    if not logged_in:\n"
            "        raise SystemExit(f'runner auth status: not logged in ({status.stdout.strip()[:200]}); log in first, attempt not started')\n"
            "    request = open(f'{session}/request.md', encoding='utf-8').read()\n"
            "    env = dict(os.environ)\n"
            "    env.update(json.load(open(f'{session}/env.json', encoding='utf-8')))\n"
            "    cmd = [runner, '-p', request, '--output-format', 'stream-json', '--verbose',\n"
            "           '--settings', f'{session}/settings.json', '--permission-mode', 'bypassPermissions',\n"
            "           '--max-turns', opts.get('--max-turns', '400')]\n"
            "    out = open(f'{session}/stream.jsonl', 'w', encoding='utf-8')\n"
            "    err = open(f'{session}/stderr.log', 'w', encoding='utf-8')\n"
            "    flags = getattr(subprocess, 'DETACHED_PROCESS', 0) | getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0)\n"
            "    proc = subprocess.Popen(cmd, cwd=f'{attempt}/delivery', env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=err,\n"
            "                            creationflags=flags)\n"
            "    run = {'started': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'pid': proc.pid, 'cwd': f'{attempt}/delivery',\n"
            "           'command': [c if c != request else '<session/request.md>' for c in cmd],\n"
            "           'env_overrides': json.load(open(f'{session}/env.json', encoding='utf-8'))}\n"
            "    with open(f'{session}/run.json', 'w', encoding='utf-8', newline='\\n') as f:\n"
            "        json.dump(run, f, indent=1)\n"
            "    print(json.dumps(run, indent=1))\n\n\n"
            "if __name__ == '__main__':\n"
            "    main()\n"
        ),
        stats,
        modified,
        "als_reconstruction",
    )


def _convert_migration(studio_root: Path, stats: dict[str, int], modified: set[str]) -> None:
    def _rewrite_merge(t: str) -> str:
        return r"""#!/usr/bin/env bash
#
# merge-local-extensions.sh — import LOCAL additions (skills, legacy commands,
# agents, rules, hooks) from an older studio checkout into the DSH studio layout.
#
# WHY THIS EXISTS
#
# An older project fork may carry custom skills, legacy command markdown files,
# agents, rules, and reference files that this DSH bundle does not ship. This
# helper classifies every item, copies ONLY what the target tree does not
# already have, and writes a report listing every decision requiring human review.
#
# OBSERVATIONS, NEVER VERDICTS (STUDIO.md / AGENTS.md § Context Management).
# Never overwrites or deletes a file; always exits 0 after a completed run.
#
# USAGE (run from the studio root directory, e.g. "$DSH_UE_STUDIO_ROOT"):
#
#   bash tools/migration/merge-local-extensions.sh --from <old>            # dry run
#   bash tools/migration/merge-local-extensions.sh --from <old> --apply    # copy local-only items
#
#   <old> is either a project root (containing skills/ or a legacy studio folder)
#   or a direct backup directory containing skills/, agents/, or commands/.
#
#   --report <path>   report output path
#                     (default: production/migration/local-extensions-report.md)
#
# After --apply, integrate each copied skill using docs/ue-skill-map.md
# § "Adding a new Unreal knowledge skill".

set -u
export LC_ALL=C

FROM=""
APPLY=0
REPORT="production/migration/local-extensions-report.md"

while [ $# -gt 0 ]; do
  case "$1" in
    --from)
      [ $# -ge 2 ] || { echo "$1 requires a value" >&2; exit 2; }
      FROM="$2"; shift 2 ;;
    --apply)   APPLY=1; shift ;;
    --report)
      [ $# -ge 2 ] || { echo "$1 requires a value" >&2; exit 2; }
      REPORT="$2"; shift 2 ;;
    -h|--help) sed -n '2,30p' "$0"; exit 0 ;;
    *) echo "unknown argument: $1 (see --help)" >&2; exit 2 ;;
  esac
done

if [ -z "$FROM" ]; then
  echo "usage: $0 --from <old project root or backup dir> [--apply] [--report <path>]" >&2
  exit 2
fi

# Normalise Windows paths (E:\Projects\x -> /e/Projects/x) for Git Bash.
case "$FROM" in
  [A-Za-z]:\\*|[A-Za-z]:/*)
    drive=$(printf '%s' "$FROM" | cut -c1 | tr 'A-Z' 'a-z')
    rest=$(printf '%s' "$FROM" | cut -c3- | tr '\\' '/')
    FROM="/$drive$rest" ;;
esac

LEGACY_DIR="$FROM/.claude"
if [ -d "$LEGACY_DIR" ]; then
  OLD_ROOT="$FROM"; OLD="$LEGACY_DIR"
elif [ -d "$FROM/skills" ] || [ -d "$FROM/agents" ] || [ -d "$FROM/commands" ]; then
  OLD_ROOT="$FROM"; OLD="$FROM"
else
  echo "no skills/, agents/, commands/, or legacy studio directory found under: $FROM" >&2
  exit 2
fi

if [ ! -f "docs/ue-skill-map.md" ]; then
  echo "run this from the root of the upgraded DSH studio tree (docs/ue-skill-map.md missing)" >&2
  exit 2
fi

NEW="."

RETIRED_SKILLS="create-epics-stories design-systems"
RETIRED_AGENTS="godot-specialist godot-gdscript-specialist godot-csharp-specialist godot-shader-specialist godot-gdextension-specialist unity-specialist unity-ui-specialist unity-shader-specialist unity-dots-specialist unity-addressables-specialist ue-rendering-specialist"

is_in() { case " $2 " in *" $1 "*) return 0 ;; esac; return 1; }

EXPECTED_SKILLS=$(grep -rhoE 'ue-[a-z0-9-]+[`*]{0,2} \*\(not in this studio' "$NEW/skills"/ue-*/SKILL.md 2>/dev/null \
  | sed -E 's/[`*]{0,2} \*\(not in this studio//' | sort -u | tr '\n' ' ')
EXPECTED_SKILLS="$EXPECTED_SKILLS $(grep -oE 'Also expected but absent: `[a-z0-9-]+`' "$NEW/docs/ue-skill-map.md" | sed -E 's/.*`([a-z0-9-]+)`/\1/' | tr '\n' ' ')"

mkdir -p "$(dirname "$REPORT")"
TMP="$REPORT.tmp"
: > "$TMP"
out() { printf '%s\n' "$*" >> "$TMP"; }

COPIED=0; PLANNED=0; SAME=0; DIFFERS=0; RETIRED=0; CONFLICT=0; GAPFILL=0

copy_new() {  # copy_new <src> <dst>  — never overwrites
  if [ -e "$2" ]; then return 1; fi
  if [ "$APPLY" = 1 ]; then
    mkdir -p "$(dirname "$2")" && cp -R "$1" "$2" && COPIED=$((COPIED+1))
  else
    PLANNED=$((PLANNED+1))
  fi
  return 0
}

MODE_WORD="would copy"; [ "$APPLY" = 1 ] && MODE_WORD="copied"

HEAD="# Local extensions merge report (DSH)

- From: \`$OLD\`
- Into: \`$(pwd)\`
- Mode: $([ "$APPLY" = 1 ] && echo '**apply** (local-only items copied; nothing overwritten)' || echo '**dry run** (nothing copied — re-run with `--apply`)')
- Date: $(date +%Y-%m-%d)

Observations only. Rows marked **decide** need manual review.
"

# ---------------------------------------------------------------- skills ----
out "## Skills (\`skills/\`)"
out ""
out "| Skill | Status | Action |"
out "|---|---|---|"
if [ -d "$OLD/skills" ]; then
  for d in "$OLD/skills"/*/; do
    d=${d%/}
    [ -f "$d/SKILL.md" ] || continue
    name=$(basename "$d")
    if [ -d "$NEW/skills/$name" ]; then
      if diff -rq "$d" "$NEW/skills/$name" >/dev/null 2>&1; then
        SAME=$((SAME+1)); out "| \`$name\` | identical to target | none |"
      else
        filled=""
        while IFS= read -r f; do
          rel=${f#"$d/"}
          if [ ! -e "$NEW/skills/$name/$rel" ]; then
            copy_new "$f" "$NEW/skills/$name/$rel" && { filled="$filled \`$rel\`"; GAPFILL=$((GAPFILL+1)); }
          fi
        done < <(find "$d" -type f)
        DIFFERS=$((DIFFERS+1))
        note="**decide** — target version kept; review local edits with \`diff -u skills/$name/SKILL.md $d/SKILL.md\`"
        [ -n "$filled" ] && note="$note; $MODE_WORD missing files:$filled"
        out "| \`$name\` | differs from target | $note |"
      fi
    elif is_in "$name" "$RETIRED_SKILLS"; then
      RETIRED=$((RETIRED+1)); out "| \`$name\` | retired upstream | not copied — superseded |"
    else
      tag="local-only"
      is_in "$name" "$EXPECTED_SKILLS" && tag="local-only — **expected** (referenced by an imported /ue-* skill)"
      if copy_new "$d" "$NEW/skills/$name"; then
        out "| \`$name\` | $tag | $MODE_WORD → \`skills/$name/\`; **integrate**: docs/ue-skill-map.md checklist |"
      fi
    fi
  done
else
  out "| — | no \`skills/\` directory in source tree | NOT CHECKED |"
fi
out ""

missing_expected=""
for s in $EXPECTED_SKILLS; do
  [ -d "$NEW/skills/$s" ] || [ -d "$OLD/skills/$s" ] || missing_expected="$missing_expected \`$s\`"
done
if [ -n "$missing_expected" ]; then
  out "> **Still missing after this merge:**$missing_expected"
  out ""
fi

# ------------------------------------------------------- legacy commands ----
out "## Legacy commands (\`commands/\`) → skills"
out ""
out "DSH loads skills from \`skills/<name>/SKILL.md\`. Nested \`commands/a/b.md\` becomes \`a-b\`."
out ""
out "| Command | Skill | Action |"
out "|---|---|---|"
if [ -d "$OLD/commands" ]; then
  while IFS= read -r f; do
    rel=${f#"$OLD/commands/"}
    name=$(printf '%s' "${rel%.md}" | tr '/' '-')
    if grep -qF "Converted from commands/$rel " "$NEW/skills/$name/SKILL.md" 2>/dev/null; then
      out "| \`/${rel%.md}\` | \`$name\` | already converted by an earlier run — none |"
      continue
    fi
    if [ -e "$NEW/skills/$name" ]; then
      CONFLICT=$((CONFLICT+1))
      out "| \`/${rel%.md}\` | \`$name\` | **decide** — skill with this name already exists; not converted |"
      continue
    fi
    fm=""; body="$(cat "$f")"
    if head -1 "$f" | grep -q '^---[[:space:]]*$'; then
      fm=$(awk 'NR==1{next} /^---[[:space:]]*$/{exit} {print}' "$f")
      body=$(awk 'BEGIN{n=0} /^---[[:space:]]*$/ && n<2 {n++; next} n>=2 {print}' "$f")
    fi
    get() { printf '%s\n' "$fm" | grep -m1 -E "^$1:" | sed -E "s/^$1:[[:space:]]*//"; }
    desc=$(get description); hint=$(get argument-hint); tools=$(get allowed-tools)
    [ -z "$desc" ] && desc="\"$(printf '%s\n' "$body" | grep -m1 -vE '^[[:space:]]*(#|$)' | cut -c1-200 | sed 's/"/'"'"'/g')\""
    [ -z "$hint" ] && hint='"[arguments]"'
    [ -z "$tools" ] && tools="Read, Glob, Grep"
    if [ "$APPLY" = 1 ]; then
      mkdir -p "$NEW/skills/$name"
      {
        echo "---"
        echo "name: $name"
        echo "description: $desc"
        echo "user-invocable: true"
        echo "metadata:"
        echo "  argument-hint: $hint"
        echo "  allowed-tools: $tools"
        echo "  dsh-adaptation: true"
        echo "---"
        echo ""
        echo "<!-- Converted from commands/$rel by tools/migration/merge-local-extensions.sh. -->"
        echo ""
        printf '%s\n' "$body"
      } > "$NEW/skills/$name/SKILL.md"
      COPIED=$((COPIED+1))
    else
      PLANNED=$((PLANNED+1))
    fi
    out "| \`/${rel%.md}\` | \`$name\` | $MODE_WORD as \`skills/$name/SKILL.md\`; **integrate** into docs/ue-skill-map.md |"
  done < <(find "$OLD/commands" -type f -name '*.md' | sort)
else
  out "| — | — | no \`commands/\` directory in source tree |"
fi
out ""

# ------------------------------------------------- agents, rules, hooks ----
section() {  # section <kind> <ext> <retired-list>
  kind="$1"; ext="$2"; retired="$3"
  out "## ${kind^} (\`$kind/\`)"
  out ""
  out "| Item | Status | Action |"
  out "|---|---|---|"
  if [ ! -d "$OLD/$kind" ]; then out "| — | no \`$kind/\` directory in source tree | NOT CHECKED |"; out ""; return; fi
  found=0
  for f in "$OLD/$kind"/*"$ext"; do
    [ -f "$f" ] || continue; found=1
    base=$(basename "$f"); name=${base%"$ext"}
    if [ -f "$NEW/$kind/$base" ]; then
      if cmp -s "$f" "$NEW/$kind/$base"; then SAME=$((SAME+1)); out "| \`$base\` | identical | none |"
      else DIFFERS=$((DIFFERS+1)); out "| \`$base\` | differs from target | **decide** — target kept; \`diff -u $kind/$base $f\` |"; fi
    elif [ -n "$retired" ] && is_in "$name" "$retired"; then
      RETIRED=$((RETIRED+1)); out "| \`$base\` | retired upstream (Unreal-only studio) | not copied |"
    elif [ "$kind" = hooks ]; then
      copy_new "$f" "$NEW/$kind/$base" && out "| \`$base\` | local-only | $MODE_WORD; **decide** — adapt as a standalone DSH CLI guardrail script |"
    else
      copy_new "$f" "$NEW/$kind/$base" && out "| \`$base\` | local-only | $MODE_WORD; **integrate** into the studio roster / docs |"
    fi
  done
  [ "$found" = 0 ] && out "| — | none found | — |"
  out ""
}
section agents .md "$RETIRED_AGENTS"
section rules .md ""
section hooks "" ""

# --------------------------------------------------- legacy host files ----
out "## Legacy host files (not copied automatically in DSH)"
out ""
if [ -f "$OLD/settings.json" ] || [ -f "$OLD/settings.local.json" ]; then
  out "- Legacy settings files detected in source checkout — **not copied**. DSH does not use per-repo lifecycle hook settings JSON; review any custom rules manually and apply standalone CLI guardrails under \`hooks/\` or DSH plugin configuration."
fi
if [ -d "$OLD/agent-memory" ]; then
  out "- Legacy per-agent memory directory detected in source checkout — **not copied**. Migrate relevant notes into workspace \`production/\` notes (see \`rules/agent-memory.md\`)."
fi
if [ -d "$OLD_ROOT/.agents" ]; then
  out "- \`.agents/\` found (project context such as \`ue-project-context.md\`) — keep it in your Unreal project root."
  if [ "$OLD_ROOT" != "$(pwd)" ] && [ ! -d ".agents" ]; then
    copy_new "$OLD_ROOT/.agents" ".agents" && out "  - $MODE_WORD → \`.agents/\`"
  fi
else
  out "- \`.agents/\`: none — skills fall back to \`project.yaml\` + engine reference."
fi
if [ -f "$OLD_ROOT/AGENTS.md" ] && [ "$OLD_ROOT" != "$(pwd)" ]; then
  out "- **decide** — source \`AGENTS.md\` found; merge project-specific rules into your workspace \`AGENTS.md\` / \`AGENTS.local.md\`."
fi
if [ -f "$OLD_ROOT/CLAUDE.md" ] && [ "$OLD_ROOT" != "$(pwd)" ]; then
  out "- **decide** — legacy project instruction file found in source checkout; port project-specific lines into your DSH workspace \`AGENTS.md\` / \`AGENTS.local.md\`."
fi
out ""

# --------------------------------------------------------------- summary ----
{
  printf '%s\n' "$HEAD"
  echo "## Summary"
  echo ""
  echo "| | Count |"
  echo "|---|---:|"
  echo "| Local-only items $([ "$APPLY" = 1 ] && echo copied || echo 'to copy') | $([ "$APPLY" = 1 ] && echo $COPIED || echo $PLANNED) |"
  echo "| Missing files filled into existing skills | $GAPFILL |"
  echo "| Identical to target | $SAME |"
  echo "| Differ from target (target kept — decide) | $DIFFERS |"
  echo "| Retired upstream (not copied) | $RETIRED |"
  echo "| Name conflicts (not converted — decide) | $CONFLICT |"
  echo ""
  echo "Next: for every row marked **integrate**, follow \`docs/ue-skill-map.md\` § *Adding a new Unreal knowledge skill*, then run \`/skill-test static all\`."
  echo ""
} > "$REPORT"
cat "$TMP" >> "$REPORT"
rm -f "$TMP"

echo "report: $REPORT"
echo "local-only $([ "$APPLY" = 1 ] && echo "copied: $COPIED" || echo "to copy: $PLANNED (dry run — add --apply)") · gaps filled: $GAPFILL · differ: $DIFFERS · retired: $RETIRED · conflicts: $CONFLICT"
exit 0
"""

    _update_file(
        studio_root,
        "tools/migration/merge-local-extensions.sh",
        _rewrite_merge,
        stats,
        modified,
        "migration",
    )


def _convert_scenario_unreal(studio_root: Path, stats: dict[str, int], modified: set[str]) -> None:
    # Keep Maya <file>.settings.json (ue_pipeline.py:307,328,361) untouched.
    _update_file(
        studio_root,
        "tools/scenario-unreal/README.md",
        lambda t: t.replace(
            "sys.path.insert(0, '$DSH_UE_STUDIO_ROOT/tools/scenario-unreal/scenario-unreal-expert/scripts')",
            "sys.path.insert(0, os.environ['DSH_UE_STUDIO_ROOT'] + '/tools/scenario-unreal/scenario-unreal-expert/scripts')",
        ).replace(
            'py -X utf8 -c "import sys; sys.path.insert(0, os.environ',
            'py -X utf8 -c "import os, sys; sys.path.insert(0, os.environ',
        ),
        stats,
        modified,
        "scenario_unreal",
    )

    _update_file(
        studio_root,
        "tools/scenario-unreal/port_from_upstream.py",
        lambda t: _replace_exact(
            t,
            [
                ("Writes .claude/skills/", "Writes skills/"),
                ("(`.claude/docs/run-and-observe.md`)", "(`docs/run-and-observe.md`)"),
                ("(`.claude/settings.json` denies it)", "(studio policy denies it)"),
                ("(`.claude/docs/code-pipeline.md`", "(`docs/code-pipeline.md`"),
                ('REPO / ".claude/skills"', 'REPO / "skills"'),
            ],
        ),
        stats,
        modified,
        "scenario_unreal",
    )

    _update_file(
        studio_root,
        "tools/scenario-unreal/scenario-unreal-expert/scripts/ue_remote.py",
        lambda t: _replace_exact(
            t,
            [
                (
                    "directly through .mcp.json (ModelContextProtocol.GenerateClientConfig ClaudeCode).",
                    "directly through DSH MCP configuration (`cordis.patch.yml` / `setup-mcp.sh dsh-config`).",
                ),
                (
                    "The agent's own MCP client (from .mcp.json) is the working channel.",
                    "The agent's own DSH MCP client (via `cordis.patch.yml` / `dsh-config`) is the working channel.",
                ),
            ],
        ),
        stats,
        modified,
        "scenario_unreal",
    )


def _convert_ue_ecosystem(studio_root: Path, stats: dict[str, int], modified: set[str]) -> None:
    _update_file(
        studio_root,
        "tools/ue-ecosystem/monolith_api_map.py",
        lambda t: t.replace(".claude/skills/", "skills/"),
        stats,
        modified,
        "ue_ecosystem",
    )

    _update_file(
        studio_root,
        "tools/ue-ecosystem/port_upstreams.py",
        lambda t: _replace_exact(
            t,
            [
                (".claude/skills/", "skills/"),
                ('SKILLS = REPO / ".claude" / "skills"', 'SKILLS = REPO / "skills"'),
                (".claude/docs/", "docs/"),
                ("`CLAUDE.md` / `AGENTS.md`", "`AGENTS.md`"),
                (
                    "This template's project context is `CLAUDE.md` and the files it ",
                    "This template's project context is `AGENTS.md` and the files it ",
                ),
            ],
        ),
        stats,
        modified,
        "ue_ecosystem",
    )

    _update_file(
        studio_root,
        "tools/ue-ecosystem/subsystem_map.py",
        lambda t: _replace_exact(
            t,
            [
                (".claude/skills/", "skills/"),
                ('.claude/skills"', 'skills"'),
                ("docs/engine-reference/", "engine-reference/"),
                ('"docs/engine-reference"', '"engine-reference"'),
            ],
        ),
        stats,
        modified,
        "ue_ecosystem",
    )


def _convert_ue_specifiers(studio_root: Path, stats: dict[str, int], modified: set[str]) -> None:
    # NEVER touch tools/ue-specifiers/NOTICE (Apache-2.0 legal notice).
    _update_file(
        studio_root,
        "tools/ue-specifiers/check_specifiers.py",
        lambda t: t.replace("(.claude/scripts convention)", "(scripts convention)"),
        stats,
        modified,
        "ue_specifiers",
    )

    _update_file(
        studio_root,
        "tools/ue-specifiers/gen_specifier_docs.py",
        lambda t: _replace_exact(
            t,
            [
                (".claude/skills/", "skills/"),
                ("docs/engine-reference/", "engine-reference/"),
                (
                    'YAML_DIR = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "tools/ue-specifiers/yaml"\n'
                    'OUT_DIR = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "skills/ue-cpp-foundations/references/benui-specifiers"',
                    'DEFAULT_YAML_DIR = ROOT / "tools/ue-specifiers/yaml"\n'
                    'DEFAULT_OUT_DIR = ROOT / "skills/ue-cpp-foundations/references/benui-specifiers"\n'
                    'YAML_DIR = DEFAULT_YAML_DIR\n'
                    'OUT_DIR = DEFAULT_OUT_DIR',
                ),
                (
                    "def main() -> int:\n"
                    "    if OUT_DIR.exists():\n"
                    "        shutil.rmtree(OUT_DIR)\n"
                    "    OUT_DIR.mkdir(parents=True)\n"
                    "    index_rows: list[tuple[str, str, str, str, str]] = []\n"
                    "\n"
                    "    def emit(stem, title, macro, specs, note=\"\"):\n"
                    "        (OUT_DIR / f\"{stem}.md\").write_text(render_page(title, macro, specs, note), encoding=\"utf-8\")\n"
                    "        for s in specs:\n"
                    "            index_rows.append((s[\"name\"], macro, \"meta\" if s.get(\"position\") == \"meta\" else \"main\",\n"
                    "                               str(s.get(\"utility\") or \"\"), stem))\n"
                    "\n"
                    "    for stem, title, macro, ids in PAGES:\n"
                    "        specs = [s for i in ids for s in load(i)]\n"
                    "        emit(stem, title, macro, specs)\n"
                    "\n"
                    "    uprop = load(\"uproperty\")\n"
                    "    claimed = {g for _, _, gs in UPROPERTY_SPLIT if gs for g in gs}\n"
                    "    siblings = \", \".join(f\"`{stem}.md`\" for stem, _, _ in UPROPERTY_SPLIT)\n"
                    "    for stem, title, groups in UPROPERTY_SPLIT:\n"
                    "        part = [s for s in uprop if (s.get(\"group\") in groups if groups else s.get(\"group\") not in claimed)]\n"
                    "        emit(stem, title, \"UPROPERTY\", part, f\"UPROPERTY is split across {siblings}.\\n\")\n"
                    "\n"
                    "    stem, title, macro = ARGS_PAGE\n"
                    "    emit(stem, title, macro, load(\"args\"),",
                    "def main() -> int:\n"
                    "    global YAML_DIR, OUT_DIR\n"
                    "    args = sys.argv[1:]\n"
                    "    if any(a in (\"-h\", \"--help\") for a in args):\n"
                    "        print((__doc__ or \"Usage: gen_specifier_docs.py [yaml_dir] [out_dir]\").strip())\n"
                    "        return 0\n"
                    "    bad_flags = [a for a in args if a.startswith(\"-\")]\n"
                    "    if bad_flags:\n"
                    "        print(f\"error: unknown option(s): {', '.join(bad_flags)} (use --help)\", file=sys.stderr)\n"
                    "        return 2\n"
                    "    if len(args) > 2:\n"
                    "        print(\"error: expected at most 2 positional arguments: [yaml_dir] [out_dir]\", file=sys.stderr)\n"
                    "        return 2\n"
                    "    YAML_DIR = Path(args[0]) if len(args) >= 1 else DEFAULT_YAML_DIR\n"
                    "    OUT_DIR = Path(args[1]) if len(args) >= 2 else DEFAULT_OUT_DIR\n"
                    "\n"
                    "    required_stems = sorted({i for _, _, _, ids in PAGES for i in ids} | {\"uproperty\", \"args\"})\n"
                    "    if not YAML_DIR.is_dir():\n"
                    "        print(f\"error: yaml_dir not found or not a directory: {YAML_DIR}\", file=sys.stderr)\n"
                    "        return 2\n"
                    "    missing = [f\"{s}.yml\" for s in required_stems if not (YAML_DIR / f\"{s}.yml\").is_file()]\n"
                    "    if missing:\n"
                    "        print(f\"error: missing required YAML file(s) in {YAML_DIR}: {', '.join(missing)}\", file=sys.stderr)\n"
                    "        return 2\n"
                    "    loaded = {s: load(s) for s in required_stems}\n"
                    "    outputs: dict[str, str] = {}\n"
                    "    index_rows: list[tuple[str, str, str, str, str]] = []\n"
                    "\n"
                    "    def emit(stem, title, macro, specs, note=\"\"):\n"
                    "        outputs[f\"{stem}.md\"] = render_page(title, macro, specs, note)\n"
                    "        for s in specs:\n"
                    "            index_rows.append((s[\"name\"], macro, \"meta\" if s.get(\"position\") == \"meta\" else \"main\",\n"
                    "                               str(s.get(\"utility\") or \"\"), stem))\n"
                    "\n"
                    "    for stem, title, macro, ids in PAGES:\n"
                    "        specs = [s for i in ids for s in loaded[i]]\n"
                    "        emit(stem, title, macro, specs)\n"
                    "\n"
                    "    uprop = loaded[\"uproperty\"]\n"
                    "    claimed = {g for _, _, gs in UPROPERTY_SPLIT if gs for g in gs}\n"
                    "    siblings = \", \".join(f\"`{stem}.md`\" for stem, _, _ in UPROPERTY_SPLIT)\n"
                    "    for stem, title, groups in UPROPERTY_SPLIT:\n"
                    "        part = [s for s in uprop if (s.get(\"group\") in groups if groups else s.get(\"group\") not in claimed)]\n"
                    "        emit(stem, title, \"UPROPERTY\", part, f\"UPROPERTY is split across {siblings}.\\n\")\n"
                    "\n"
                    "    stem, title, macro = ARGS_PAGE\n"
                    "    emit(stem, title, macro, loaded[\"args\"],",
                ),
                (
                    '            documented = {sp["name"].lower(): sp["name"] for sp in load(stem) if sp.get("position", "main") == "main"}\n'
                    '            uht_names = {n.lower(): n for n in UHT["macros"].get(macro, [])}\n'
                    '            gap = sorted((uht_names[k] for k in uht_names if k not in documented), key=str.lower)\n'
                    '            stale = sorted((documented[k] for k in documented if k not in uht_names), key=str.lower)\n'
                    '            readme.append(f"| {macro} | {\', \'.join(f\'`{g}`\' for g in gap) or \'—\'} | {\', \'.join(f\'`{x}`\' for x in stale) or \'—\'} |")\n'
                    '    (OUT_DIR / "README.md").write_text("\\n".join(readme) + "\\n", encoding="utf-8")\n'
                    '    print(f"wrote {len(list(OUT_DIR.glob(\'*.md\')))} files, {len(index_rows)} entries -> {OUT_DIR}")',
                    '            documented = {sp["name"].lower(): sp["name"] for sp in loaded[stem] if sp.get("position", "main") == "main"}\n'
                    '            uht_names = {n.lower(): n for n in UHT["macros"].get(macro, [])}\n'
                    '            gap = sorted((uht_names[k] for k in uht_names if k not in documented), key=str.lower)\n'
                    '            stale = sorted((documented[k] for k in documented if k not in uht_names), key=str.lower)\n'
                    '            readme.append(f"| {macro} | {\', \'.join(f\'`{g}`\' for g in gap) or \'—\'} | {\', \'.join(f\'`{x}`\' for x in stale) or \'—\'} |")\n'
                    '    outputs["README.md"] = "\\n".join(readme) + "\\n"\n'
                    '\n'
                    '    if OUT_DIR.exists():\n'
                    '        shutil.rmtree(OUT_DIR)\n'
                    '    OUT_DIR.mkdir(parents=True)\n'
                    '    for filename, content in outputs.items():\n'
                    '        (OUT_DIR / filename).write_text(content, encoding="utf-8")\n'
                    '    print(f"wrote {len(list(OUT_DIR.glob(\'*.md\')))} files, {len(index_rows)} entries -> {OUT_DIR}")',
                ),
            ],
        ),
        stats,
        modified,
        "ue_specifiers",
    )

    _update_file(
        studio_root,
        "tools/ue-specifiers/supplement.yml",
        lambda t: t.replace(".claude/skills/", "skills/"),
        stats,
        modified,
        "ue_specifiers",
    )


def _convert_ue5_mcp_references(studio_root: Path, stats: dict[str, int], modified: set[str]) -> None:
    # Preserve animloco-gasp-tools.md's http://127.0.0.1:<PORT>/mcp and ServerUrlPath=/mcp!
    _update_file(
        studio_root,
        "skills/ue5-mcp/references/agent-qa-loop.md",
        lambda t: t.replace(
            "and point `.mcp.json` at it",
            "and emit the matching DSH row via `setup-mcp.sh dsh-config --port <n>`",
        ),
        stats,
        modified,
        "ue5_mcp_refs",
    )

    _update_file(
        studio_root,
        "skills/ue5-mcp/references/epic-server-operations.md",
        lambda t: _replace_exact(
            t,
            [
                ("(in DeepSeek Harness, `/mcp`)", "(reload or toggle the row in DSH Plugins)"),
                ("(in Claude Code, `/mcp`)", "(reload or toggle the row in DSH Plugins)"),
                (
                    "Follow the recorded `.mcp.json` entry and the engine's `Extras/Proxy/README.md` for",
                    "Follow the DSH server entry (from `cordis.patch.yml` or `setup-mcp.sh dsh-config`) and the engine's `Extras/Proxy/README.md` for",
                ),
                (
                    "restart the editor and re-run `ModelContextProtocol.GenerateClientConfig ClaudeCode` to refresh `.mcp.json`.",
                    "restart the editor and regenerate the DSH server row with `setup-mcp.sh dsh-config --port <port>`.",
                ),
                (
                    "- **`--dangerously-skip-permissions` removes the per-tool approval gate.** Claude can",
                    "- **Disabling per-tool approvals removes the confirmation gate.** The agent can",
                ),
                (
                    "| `ModelContextProtocol.GenerateClientConfig <client>` | Regenerate a client config. Args: `ClaudeCode`, `Cursor`, `VSCode`, `Gemini`, `Codex`, `All`. |",
                    "| `ModelContextProtocol.GenerateClientConfig <client>` | Engine command that writes external client configs (not needed for DSH; use `setup-mcp.sh dsh-config`). |",
                ),
            ],
        ),
        stats,
        modified,
        "ue5_mcp_refs",
    )

    _update_file(
        studio_root,
        "skills/ue5-mcp/references/epic-server-setup.md",
        lambda t: re.sub(
            r"## 3\. Generate `\.mcp\.json`\n.*?(?=\nAdjust the URL if the port or path was overridden in step 2\.)",
            "## 3. Enable or generate DSH MCP configuration\n\n"
            "**[adapted]** DSH predeclares `ue-studio-mcp-unreal` (`unreal-mcp`,\n"
            "`http://127.0.0.1:8000/mcp`, `disabled: true`) in `cordis.patch.yml`. On the default\n"
            "port `8000`, simply enable that row in DSH Plugins once the editor is running.\n\n"
            "For a custom port or DSH Settings JSON, generate the exact snippet without writing\n"
            "any project-level config file:\n\n"
            "```bash\n"
            'bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" dsh-config --format yaml --channels epic --port 8000\n'
            'bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" dsh-config --format json --channels epic --port 8000\n'
            "```\n\n"
            "JSON output shape (`mcpServers`):\n\n"
            "```json\n"
            "{\n"
            '  "mcpServers": {\n'
            '    "unreal-mcp": {\n'
            '      "transport": "streamable-http",\n'
            '      "url": "http://127.0.0.1:8000/mcp",\n'
            '      "disabled": true\n'
            "    }\n"
            "  }\n"
            "}\n"
            "```\n",
            _replace_exact(
                t,
                [
                    (
                        "3. Generate the `.mcp.json` DeepSeek Harness reads to connect.",
                        "3. Enable the predeclared `ue-studio-mcp-unreal` row in DSH Plugins (or generate a custom row with `setup-mcp.sh dsh-config`).",
                    ),
                    (
                        "3. Generate the `.mcp.json` Claude Code reads to connect.",
                        "3. Enable the predeclared `ue-studio-mcp-unreal` row in DSH Plugins (or generate a custom row with `setup-mcp.sh dsh-config`).",
                    ),
                    (
                        "> 本文改编自 Epic 官方 DeepSeek Harness 插件的 setup 文档；与上游不同处标 **[adapted]**。",
                        "> 本文改编自 Epic 官方 Unreal MCP 插件的 setup 文档并适配 DSH；与上游不同处标 **[adapted]**。",
                    ),
                    (
                        "Generate `.mcp.json` through step 3 first. Then run the matching command from\n"
                        "`Extras/Proxy`, with the real configuration path.",
                        "Record `unreal-mcp` in DSH installer state (`setup-mcp.sh epic`) first, or run\n"
                        "`setup-mcp.sh epic --proxy --engine <ENGINE>`. Manual proxy invocation uses the\n"
                        "installer state path (`$DSH_HOME/ue-studio-mcp-installer-state.json`):",
                    ),
                    (
                        '.\\Bin\\Win64\\unreal_mcp_proxy.exe --mcp-json "<PROJECT>\\.mcp.json" install',
                        '.\\Bin\\Win64\\unreal_mcp_proxy.exe --mcp-json "$DSH_HOME\\ue-studio-mcp-installer-state.json" install',
                    ),
                    (
                        './Bin/Mac/unreal_mcp_proxy --mcp-json "<PROJECT>/.mcp.json" install',
                        './Bin/Mac/unreal_mcp_proxy --mcp-json "$DSH_HOME/ue-studio-mcp-installer-state.json" install',
                    ),
                    (
                        "rewrites `.mcp.json` automatically, turn off that integration's client-config writes.",
                        "rewrites client configs automatically, turn off that integration's config writes. Then emit the DSH row with `setup-mcp.sh dsh-config --channels epic --proxy`.",
                    ),
                    (
                        "`bash <STUDIO>/tools/mcp/setup-mcp.sh epic --port <n>` writes both the ini value and the\n   `.mcp.json` entry.",
                        "`bash \"$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh\" epic --port <n>` writes the ini value and updates installer state.",
                    ),
                    (
                        "3. Point that workspace's `.mcp.json` at the same port (step 3) and install the proxy into it\n   (step 4), so each client session follows its own editor across restarts.\n"
                        "4. Start each client session from its own workspace, so it loads that workspace's `.mcp.json`.",
                        "3. Generate that workspace's DSH row via `setup-mcp.sh dsh-config --channels epic --port <n>` (add `--proxy` if desired).\n"
                        "4. Keep one distinct DSH MCP server entry per editor workspace port.",
                    ),
                    (
                        "- `/mcp` in DeepSeek Harness lists `unreal-mcp` — or `unreal-mcp-proxy` when installed — as\n  connected.",
                        "- DSH Plugins / MCP status lists `unreal-mcp` (or `unreal-mcp-proxy` when configured) as\n  connected, exposing `mcp__unreal-mcp__*`.",
                    ),
                ],
            ),
            flags=re.S,
        ),
        stats,
        modified,
        "ue5_mcp_refs",
    )

    _update_file(
        studio_root,
        "skills/ue5-mcp/references/mcp-server-landscape.md",
        lambda t: _replace_exact(
            t,
            [
                ("no committed `.mcp.json`,", "no committed local MCP config,"),
                (
                    "Do not run `VibeUE.GenerateAgentConfig` (it writes a managed block into `CLAUDE.md`)",
                    "Do not run `VibeUE.GenerateAgentConfig` (it writes a managed block into legacy `CLAUDE.md` instead of DSH `AGENTS.md`)",
                ),
            ],
        ),
        stats,
        modified,
        "ue5_mcp_refs",
    )

    _update_file(
        studio_root,
        "skills/ue5-mcp/references/ue-mcp-server.md",
        lambda t: _replace_exact(
            t,
            [
                (
                    "| `--clients=claude-code` | Project-scoped `.mcp.json` only; never the global `~/.claude/.mcp.json` or Desktop config, which touch every project on the machine |",
                    "| `--clients=claude-code` | External `ue-mcp` CLI flag to emit a project-scoped entry only (never global configs); `setup-mcp.sh ue-mcp` imports that entry into DSH installer state and deletes the transient file |",
                ),
                (
                    "| `--pin` | The `.mcp.json` entry names `ue-mcp@<version>` instead of `@latest`: server and bridge move together, and nothing new is downloaded on a session start without a decision |",
                    "| `--pin` | The generated entry names `ue-mcp@<version>` instead of `@latest`: server and bridge move together, and nothing new is downloaded without a decision |",
                ),
                (
                    "| `--no-hook` | Otherwise `init` writes a `PostToolUse` hook (`npx ue-mcp hook post-tool-use`, matcher `mcp__ue-mcp__editor`) into `<STUDIO>/settings.json`, nudging the agent to file feedback after `execute_python` |",
                    "| `--no-hook` | Prevents `init` from writing a legacy `PostToolUse` feedback-nudge hook (`npx ue-mcp hook post-tool-use`) into client settings |",
                ),
                (
                    "category plugins in the `.uproject`, writes the `ue-mcp` entry into `.mcp.json`, creates or\n"
                    "updates `ue-mcp.yml`, and adds `ue-mcp.local.yml` to `.gitignore`. **Re-read `ue-mcp.yml`\n"
                    "afterwards** and confirm `disable: [feedback]` survived. Restart the editor once so the bridge\n"
                    "loads. Approve the new `.mcp.json` server when DeepSeek Harness asks (`/mcp` to reconnect).",
                    "category plugins in the `.uproject`, emits the `ue-mcp` stdio entry (which `setup-mcp.sh ue-mcp`\n"
                    "imports into `$DSH_HOME/ue-studio-mcp-installer-state.json`), creates or updates `ue-mcp.yml`,\n"
                    "and adds `ue-mcp.local.yml` to `.gitignore`. **Re-read `ue-mcp.yml` afterwards** and confirm\n"
                    "`disable: [feedback]` survived. Restart the editor once so the bridge loads, then emit and\n"
                    "enable the DSH stdio row using `setup-mcp.sh dsh-config --channels ue-mcp --project \"<uproject>\"`.",
                ),
                (
                    "The `.mcp.json` entry it writes (shape for a hand-written one; absolute path, forward slashes):",
                    "Equivalent DSH Settings JSON entry (`setup-mcp.sh dsh-config --format json --channels ue-mcp --project \"<uproject>\"`):",
                ),
                (
                    '      "command": "npx",\n'
                    '      "args": ["-y", "--min-release-age=0", "ue-mcp@1.4.11", "C:/Games/MyGame/MyGame.uproject"]\n'
                    '    }',
                    '      "transport": "stdio",\n'
                    '      "command": "npx",\n'
                    '      "args": ["-y", "--min-release-age=0", "ue-mcp@1.4.11", "C:/Games/MyGame/MyGame.uproject"],\n'
                    '      "disabled": true\n'
                    '    }',
                ),
                (
                    "If `.mcp.json` already holds Epic's `unreal-mcp` entry, `init` adds `ue-mcp` beside it.",
                    "If installer state already holds Epic's `unreal-mcp` entry, `setup-mcp.sh ue-mcp` keeps both recorded (route carefully per §0b).",
                ),
                (
                    "| `npx ue-mcp context micro\\|lean\\|full` | Switch strategy (restart the client: `/mcp`) |",
                    "| `npx ue-mcp context micro\\|lean\\|full` | Switch strategy (reconnect the server in DSH Plugins) |",
                ),
                (
                    "`ue-mcp.yml` `disable: [feedback]` removes the tool; `<STUDIO>/settings.json`\n"
                    "  also denies `mcp__ue-mcp__feedback` for the `lean`/`full` strategies.",
                    "`ue-mcp.yml` `disable: [feedback]` removes the tool so it is not exposed even under `lean`/`full` strategies.",
                ),
            ],
        ),
        stats,
        modified,
        "ue5_mcp_refs",
    )


def convert_tools(studio_root: Path, snapshot_root: Path) -> dict[str, object]:
    """Convert studio/tools/, studio/tools/unreal-plugins/, and skills/ue5-mcp/references/."""
    del snapshot_root  # Converter operates reproducibly on studio_root built from any upstream commit.
    stats: dict[str, int] = {}
    modified: set[str] = set()

    _convert_anim_build(studio_root, stats, modified)
    _convert_unreal_plugins(studio_root, stats, modified)
    _convert_blueprint_reader(studio_root, stats, modified)
    _convert_anim_dump(studio_root, stats, modified)
    _convert_als_reconstruction(studio_root, stats, modified)
    _convert_migration(studio_root, stats, modified)
    _convert_scenario_unreal(studio_root, stats, modified)
    _convert_ue_ecosystem(studio_root, stats, modified)
    _convert_ue_specifiers(studio_root, stats, modified)
    _convert_ue5_mcp_references(studio_root, stats, modified)

    return {
        "files_modified": len(modified),
        "areas": dict(sorted(stats.items())),
    }


if __name__ == "__main__":
    import json
    import sys

    if len(sys.argv) < 2:
        raise SystemExit("usage: convert_tools_and_mcp.py <studio_root> [snapshot_root]")
    sr = Path(sys.argv[1]).resolve()
    snap = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else sr
    print(json.dumps(convert_tools(sr, snap), indent=2))
