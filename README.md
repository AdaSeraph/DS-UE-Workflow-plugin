<p align="center">
  <img src="icon.svg" width="72" height="72" alt="UE Studio workflow icon">
</p>

<h1 align="center">UE Studio workflow for DeepSeek Harness</h1>

<p align="center">
  A DSH bundle (<strong>v2.0.0</strong>, Snapshot v4) that turns a DeepSeek Harness session into an Unreal Engine 5 game studio.
  <br>
  169 skills · 52 role agents (8 delegating) · 1 root preset · 3 optional HTTP MCP connections + stdio config CLI
</p>

<p align="center"><b>English</b> · <a href="README.zh-CN.md">简体中文</a> · <a href="docs/CLI-WORKFLOW.md">CLI Workflow Guide</a></p>

---

UE Studio is a full DSH conversion of `AdaSeraph/Claude-Code-Game-Studios` (`main` @ `ec31413a5fffbe2ba1cb1066751a54332b1cc03f`), packaged in the **official DSH bundle format** (`engines.dsh: ^0.3.0-rc.2`). It is distributed through this repository's plugin index, not through DeepSeek's official plugin catalog.

The root preset is **UE Studio**. It exposes all **169** studio skills as slash commands, gives the main agent a working studio persona, and lets it delegate work to **52** named role presets (**8** of which can delegate further). Helper scripts, standalone CLI guardrails, adapted `studio-tests/`, documentation, templates, engine reference, Unreal tooling and MCP extension sources are bundled under `studio/`.

> **End-to-end CLI guide:** See [docs/CLI-WORKFLOW.md](docs/CLI-WORKFLOW.md) ([简体中文](docs/CLI-WORKFLOW.zh-CN.md)) for step-by-step development workflow commands (Phases 0–7) and the full CLI → Skill / Agent / MCP / Trigger cross-reference matrix.
> Generated reproducibly by `scripts/gen_cli_workflow_doc.py` from live repository metadata (`--check` enforced in `tests/test_bundle.py`).

## Install

Requirements:

- DSH `^0.3.0-rc.2` (Web or Desktop profile with agent presets).
- Git on the DSH host (the plugin index installs from a pinned Git commit).
- On Windows, Git Bash is required by the studio's POSIX helper scripts.
- Python 3 for the studio's helper scripts, AnimLoco CLI, and test suites.
- Node.js 20+ (22 in CI) for the Unreal MCP installer / `dsh-config` CLI and bundled Node tooling.
- Unreal Engine 5.4–5.8 for the Unreal-side tooling.

### From the plugin index (recommended)

1. In DSH, open **Plugins** and enable **Custom plugin indexes** under Experimental plugins.
2. Open **Discover** → **Add index source** and enter:

   ```text
   https://raw.githubusercontent.com/AdaSeraph/DS-UE-Workflow-plugin/main/index.json
   ```

3. Install **UE Studio workflow** from the index. The index installs the bundle from a fixed Git commit in this repository. *(Maintainer note: after merging a release commit into `main`, run `python3 -B scripts/make_index.py` on the package commit so `index.json` pins that exact release commit rather than a pre-merge SHA.)*
4. Start a **new session** and select the **UE Studio** agent preset. Existing sessions keep their current preset; the plugin does not change the default preset.

### From a local checkout

Clone this repository, then use **Plugins** → **Add plugin** and choose the checkout directory. The package is a DSH bundle; it does not put any file in `.claude/` and does not require Claude Code.

## First run

1. In a new session under **UE Studio**, run `/start`. If `project.yaml` is missing, the skill can create it from `studio/templates/project.yaml` after asking; no other project files are written without approval.
2. Run `/setup-engine unreal 5.8` to pin the project's engine and reference in `AGENTS.md`.
3. Run `/help` at any point to find the next workflow step, or `/studio-doctor` to check the DSH runtime (reads counts dynamically from `studio/manifest.json`).
4. Use `/settings` to inspect or change studio preferences.

All 169 skills are user-invocable (`/` suggestions). The 68 skills with upstream shell preludes carry explicit **DSH preflight** command blocks.

## Agents

The **52** source agent cards become 52 DSH role presets plus the root preset:

- Root preset: `ue-studio` — **UE Studio**.
- Role presets: `ue-studio-<role>`, for example `ue-studio-creative-director`, `ue-studio-lead-programmer`, `ue-studio-als-blueprint-architect`, `ue-studio-gasp-blueprint-architect`.
- The root's `subagent` tool exposes the role presets through `agent_preset` (`maxDepth: 3`).
- **8** delegating roles declare the `Agent` tool and mount `tool-subagent`: `als-blueprint-architect`, `als-gasp-blueprint-architect`, `anim-blueprint-architect`, `gasp-blueprint-architect`, `lead-programmer`, `technical-artist`, `technical-director`, and `unreal-specialist`.
- Every role preset appends a structured `## DSH Runtime Constraints` section documenting upstream `model`, `maxTurns`, `memory`, `isolation`, `disallowedTools: Bash` (enforced by omitting `tool-bash`/`tool-pwsh`), and per-skill `Bash(...)` allowlist caveats without emitting unsupported YAML keys.

## Runtime, Standalone CLI Guardrails & `studio-tests/`

The runtime lives inside `studio/`:

- `studio/skills/` — **169** DSH skills (including Snapshot v4 ALS/GASP/morphology skills).
- `studio/agents/` — **52** role cards.
- `studio/hooks/` — **19** standalone DSH-compatible CLI guardrail scripts (pure Claude host `settings.json`, `settings.local.json`, and `statusline.sh` were **removed** in v2.0.0).
- `studio/scripts/` — **34** DSH-adapted CLI helper scripts (quoted env vars, no plugin-root fallbacks).
- `studio/studio-tests/` — adapted to DSH layout (`AGENTS.md`, `catalog.yaml` with **221** specs covering 169 skills + 52 agents, zero drift).
- `studio/docs/`, `studio/workflow-docs/` (including `P0_TRACEABILITY_MATRIX.md` and `DOCS-CONVENTIONS.md`), `studio/rules/`, `studio/templates/`, `studio/engine-reference/`.
- `studio/upstream-docs/` — verbatim MIT upstream history (`LICENSE`, `CHANGELOG.md`, `UPGRADING.md`, `CONTRIBUTING.md`, `SECURITY.md`).
- `studio/tools/` — `anim-build/`, `mcp/`, `blueprint-reader/` (PR #1 `htmlparser2@12.0.0` / `domutils@4.1.2` preserved, no `node_modules/`), `anim-dump/`, `als-reconstruction/`, `migration/`, `scenario-unreal/`, `ue-ecosystem/`, `ue-specifiers/`, `unreal-plugins/` (`VibeUE`, `BlueprintDumpTool`, `AnimLoco`).

```bash
# bash
bash "$DSH_UE_STUDIO_ROOT/scripts/project-state.sh"
bash "$DSH_UE_STUDIO_ROOT/hooks/validate-animloco-mcp.sh" --command "UnrealEditor.exe Game.uproject -ModelContextProtocolPort=8017"
```

```powershell
# PowerShell
bash "$env:DSH_UE_STUDIO_ROOT/scripts/project-state.sh"
```

`validate-animloco-mcp.sh` enforces isolated AnimLoco MCP ports `8011..8029` (blocking port `8000` and out-of-range ports) and accepts `--command`.

## Unreal MCP

MCP is opt-in and off by default. `cordis.patch.yml` inserts **three** disabled Streamable HTTP server rows:

| DSH row id | Server name | Transport | Endpoint |
|---|---|---|---|
| `ue-studio-mcp-unreal` | `unreal-mcp` | Streamable HTTP | `http://127.0.0.1:8000/mcp` |
| `ue-studio-mcp-animloco` | `animloco` | Streamable HTTP | `http://127.0.0.1:8017/mcp` |
| `ue-studio-mcp-als-bridge` | `als-agent-bridge` | Streamable HTTP | `http://127.0.0.1:8012/mcp` |

Local-path stdio channels (`ue-mcp`, `anim-dump`, `unreal-mcp-proxy`) and custom ports are generated on demand with the rewritten `setup-mcp.sh dsh-config` CLI (zero `.mcp.json` written):

```bash
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" --help
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" status --project /path/to/Game.uproject
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" dsh-config --format yaml --project /path/to/Game.uproject
```

The installer stores bookkeeping under `$DSH_HOME/ue-studio-mcp-installer-state.json`. Local MCP servers have no authentication and can mutate editor state; use `--dry-run` before installing channels.

## Preserved Repository Improvements & Boundaries

- **PR #1 (`domutils` upgrade)**: `scripts/overrides/tools/blueprint-reader/{package.json,package-lock.json}` preserves `htmlparser2@12.0.0`, `domutils@4.1.2`, and `dom-serializer@3.2.0` across rebuilds; `node_modules/` is never bundled.
- **PR #2 (`.agents/environment.json`)**: preserved intact.
- **DSH `^0.3.0-rc.2` honesty boundary**: `index.js` registers only `DSH_UE_STUDIO_ROOT` via `ctx.shellEnv`. No unverified `tools/pre-execute` hook listener is mounted; `studio/hooks/*.sh` run as standalone CLI guardrails.
- **No auto-enforced Claude host semantics**: per-skill `allowed-tools`, automatic model tiers, `maxTurns`, and per-agent memory are documented in `## DSH Runtime Constraints` rather than host-enforced.
- See [docs/CLI-WORKFLOW.md](docs/CLI-WORKFLOW.md) ([简体中文](docs/CLI-WORKFLOW.zh-CN.md)), [CONVERSION.md](CONVERSION.md), [UPSTREAM.md](UPSTREAM.md), [CHANGELOG.md](CHANGELOG.md), and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Development & Verification

```sh
python3 -B scripts/build.py --source /path/to/Claude-Code-Game-Studios
python3 -B scripts/gen_cli_workflow_doc.py --check
python3 -B tests/test_bundle.py
python3 -B scripts/make_index.py --check
```

`scripts/build.py` reads the pinned `ec31413a5fffbe2ba1cb1066751a54332b1cc03f` commit via `git archive`, invokes `convert_hooks_and_scripts.py`, `convert_studio_tests.py`, and `convert_tools_and_mcp.py`, overlays `scripts/overrides/`, and regenerates `studio/`, `presets/`, and `THIRD_PARTY_NOTICES.md`.

`tests/test_bundle.py` drives all counts dynamically from `studio/manifest.json`, runs a zero-Claude-residual gate (with an anti-vacuity self-test), checks PR #1/#2, `cordis.patch.yml`, `studio-tests/catalog.yaml`, Python AST / `bash -n` / `node --check`, offline tool test suites *(note: 3 of 11 tests in `test_clean_hub_p0_gates.py` pass vacuously on Linux when Windows `ROUND_A_DIR` is absent, while the 8 synthetic P0 tests run real assertions)*, `setup-mcp.sh` / `dsh-config`, and standalone hooks in space-containing temp directories.

## Feedback & Issues

If you use UE Studio, feedback is warmly welcome — it helps guide future iterations and improvements. Please open an issue on [GitHub Issues](https://github.com/AdaSeraph/DS-UE-Workflow-plugin/issues) ([new issue](https://github.com/AdaSeraph/DS-UE-Workflow-plugin/issues/new)) for:

- Bug reports and runtime or script errors
- Workflow, CLI, or MCP usage experience and friction points
- Residual DSH conversion issues (for example, broken paths, commands, or prompts)
- Suggestions for new features, skills, agents, or documentation

To help make reports actionable, include when relevant:

- Plugin version (e.g., `v2.0.0` or commit SHA)
- DSH version
- OS and shell (Linux / macOS / Windows Git Bash or PowerShell)
- Unreal Engine version
- MCP channel (if applicable)
- Reproduction steps, plus expected vs. actual behavior
- Sanitized `/studio-doctor` output (**do not** paste tokens or private credentials)

## License

This conversion and the DSH integration are MIT licensed. The original studio is MIT licensed by Donchitos; see [LICENSE](LICENSE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Rights for previously restricted skills were confirmed by AdaSeraph on 2026-12-15.

UE Studio is not an official DeepSeek plugin, and it is not affiliated with Epic Games. Unreal Engine is a trademark of Epic Games.
