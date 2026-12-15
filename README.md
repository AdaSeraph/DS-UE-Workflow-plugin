<p align="center">
  <img src="icon.svg" width="72" height="72" alt="UE Studio workflow icon">
</p>

<h1 align="center">UE Studio workflow for DeepSeek Harness</h1>

<p align="center">
  A DSH bundle that turns a DeepSeek Harness session into an Unreal Engine 5 game studio.
  <br>
  162 skills · 49 role agents · 1 root preset · optional Unreal MCP connections
</p>

<p align="center"><b>English</b> · <a href="README.zh-CN.md">简体中文</a></p>

---

UE Studio is a port of the Unreal Edition of the Claude Code Game Studios studio, packaged in the **official DSH bundle format**. It is distributed through this repository's plugin index, not through DeepSeek's official plugin catalog.

The root preset is **UE Studio**. It makes the studio skills available as slash commands, gives the main agent a working studio persona, and lets it delegate work to 49 named role presets. The helper scripts, documentation, templates, engine reference, Unreal tooling and MCP extension sources the skills depend on are bundled under the plugin's `studio/` directory.

## Install

Requirements:

- DSH `0.3.0-rc.2` (Web or Desktop profile with agent presets).
- Git on the DSH host (the plugin index installs from a pinned Git commit).
- On Windows, Git Bash is required by the studio's POSIX helper scripts.
- Python 3 for the studio's helper scripts and tooling.
- Node.js 20+ for the Unreal MCP installer and the bundled tooling that uses Node.
- Unreal Engine 5.4–5.8 for the Unreal-side tooling.

### From the plugin index (recommended)

1. In DSH, open **Plugins** and enable **Custom plugin indexes** under Experimental plugins.
2. Open **Discover** → **Add index source** and enter:

   ```text
   https://raw.githubusercontent.com/AdaSeraph/DS-UE-Workflow-plugin/main/index.json
   ```

3. Install **UE Studio workflow** from the index. The index installs the bundle from a fixed commit in this repository.
4. Start a **new session** and select the **UE Studio** agent preset. Existing sessions keep their current preset; the plugin does not change the default preset.

### From a local checkout

Clone this repository, then use **Plugins** → **Add plugin** and choose the checkout directory. The local directory is linked, so later `git pull` updates apply on the next composition.

The package is a DSH bundle; it does not put any file in `.claude/` and does not require Claude Code.

## First run

1. In a new session under **UE Studio**, run `/start`. If `project.yaml` is missing, the skill can create it from the bundled starter after asking; no other project files are written without approval.
2. Run `/setup-engine unreal 5.8` to pin the project's engine and reference.
3. Run `/help` at any point to find the next workflow step.
4. Use `/settings` to inspect or change studio preferences.

All 162 skills in the port are user-invocable, so they appear in the `/` suggestions. The original studio's argument hints are preserved in each skill's header and metadata.

## Agents

The 49 source agent cards become 49 DSH agent presets plus the root preset:

- Root preset: `ue-studio` — **UE Studio**.
- Role presets: `ue-studio-<role>`, for example `ue-studio-creative-director`, `ue-studio-lead-programmer`, `ue-studio-unreal-specialist`.
- The root's `subagent` tool exposes the role presets through `agent_preset`. Studio instructions that name a Claude-style `subagent_type` map directly to `agent_preset: ue-studio-<role>`.
- The five source roles that declared the Agent tool can delegate further: `technical-director`, `technical-artist`, `lead-programmer`, `unreal-specialist`, and `anim-blueprint-architect`. Delegation depth is capped at 3, matching the director → lead → specialist hierarchy.

You can also start a session directly in a role preset. The complete roster is intentionally visible; a smaller selection can be achieved by editing a local bundle copy if the 49 role presets are too many for your workflow.

The role presets mount the official DSH tool packages needed by each source role (file, search, shell, web, skill, and subagent where allowed). `disallowedTools` is applied by omitting the corresponding tool packages. The studio's common role and runtime guidance is supplied by the plugin's context section, not repeated in 49 copies.

Claude-specific model tiers (`opus`/`sonnet`/`haiku`), `maxTurns`, and project agent memory have no direct DSH equivalent and are not enforced. The model tiers remain documented in the role cards in `studio/agents/`.

## Runtime and CLI helpers

The converted skills call the studio's POSIX shell helpers. The runtime lives inside the installed package:

- `studio/skills/` — the 162 DSH skill files.
- `studio/agents/` — role cards for reference and cross-skill links.
- `studio/docs/`, `studio/workflow-docs/`, `studio/rules/` — studio documentation and rules.
- `studio/scripts/`, `studio/hooks/`, `studio/tools/` — CLI helpers, validation helpers, and Unreal-side tooling.
- `studio/engine-reference/` — the bundled UE 5.3–5.8 reference.
- `studio/templates/project.yaml` — the starter project configuration.

Each studio preset injects a prompt section that gives the agent the absolute runtime path. In converted instructions, `<STUDIO>` means that path. The DSH shell environment also provides `DSH_UE_STUDIO_ROOT`:

```bash
# bash
bash "$DSH_UE_STUDIO_ROOT/scripts/project-state.sh"
```

```powershell
# PowerShell
bash "$env:DSH_UE_STUDIO_ROOT/scripts/project-state.sh"
```

The runtime is installed data. Treat it as read-only during project work; use the source repository for plugin maintenance. The shell helpers that used to read `.claude/...` paths now resolve framework assets from the runtime, while `design/`, `production/`, `docs/`, `project.yaml`, and other project files remain in the workspace.

Some Claude Code behaviours are intentionally explicit now:

- A skill's `!`-shell prelude is not run automatically when the skill loads. Converted skills contain a **DSH preflight** block; run that command with the shell tool and use its output.
- `$ARGUMENTS` is replaced by an instruction to interpret the invocation arguments.
- `allowed-tools` is recorded as metadata, not enforced per skill. DSH permissions and approvals, plus the role's mounted tools, govern tool availability.
- Claude hooks and the deny-rule list are not active. Their helper scripts are included for reference or manual use, but they are not registered as automatic hooks. Use DSH's sandbox and approval settings for enforcement.

The runtime does not copy itself into the project, and a project does not need a `.claude/` tree. The core skill and helper path conversions use the DSH runtime; some optional source-maintenance tools still carry their original repository assumptions. `CLAUDE.md` is not loaded by the studio presets; the adapted studio charter is carried in the root preset, and project instructions use `AGENTS.md`.

The package omits `studio/tools/**/node_modules`. Optional tools such as `blueprint-reader` need their own package manager install from the bundled manifest before use; the core skill runtime does not depend on those optional packages.

## Unreal MCP

MCP is opt-in and off by default. The bundle inserts two disabled DSH MCP server rows in the Host configuration:

| DSH row id | Server name | Transport | Endpoint |
|---|---|---|---|
| `ue-studio-mcp-unreal` | `unreal-mcp` | Streamable HTTP | `http://127.0.0.1:8000/mcp` |
| `ue-studio-mcp-animloco` | `animloco` | Streamable HTTP | `http://127.0.0.1:8017/mcp` |

Start the Unreal Editor and its MCP server, then enable the matching row in **Plugins**. DSH exposes its tools through the usual `mcp__<serverName>__*` names. If you use a different Epic server port, or a proxy, add an equivalent server in DSH's MCP settings instead.

`ue-mcp` and `anim-dump` need project-specific commands and paths. They are not hard-coded rows in this plugin. The studio's `/setup-mcp` skill installs the Unreal-side channel and tells you which DSH MCP server entry to add. The Unreal installer no longer writes `.mcp.json`; it keeps its own state under `$DSH_HOME/ue-studio-mcp-installer-state.json`. References to `.mcp.json` and `/mcp` in inherited documentation are Claude Code history, not DSH instructions.

The Unreal-side MCP extension plugins are bundled as tracked source, not as DSH tools:

- `studio/tools/unreal-plugins/VibeUE/`
- `studio/tools/unreal-plugins/BlueprintDumpTool/`
- `studio/tools/unreal-plugins/AnimLoco/`
- `studio/tools/anim-dump/` (the extension/patcher for `chongdashu/unreal-mcp`)

They remain Unreal Editor plugins because Unreal C++ plugins cannot run as DSH host plugins. AnimLoco is copied into a project by default in the DSH translation, rather than junctioned to the installed plugin data. The Unreal installer asks before each write; use its `--dry-run` plan first. The local MCP endpoints and the Unreal plugin sources carry the original security caveats: local MCP servers have no authentication and can mutate editor state.

## What was converted

| Source | In this bundle |
|---|---|
| 162 skill directories | 162 DSH skills with a filesystem skill provider |
| 49 Claude agent cards | root `ue-studio` preset + 49 `ue-studio-<role>` presets |
| Claude slash commands / dynamic skill content | `/` skills; preflight shell commands made explicit; arguments read from the invocation |
| `.claude/scripts`, `.claude/hooks`, `.claude/docs`, rules, templates | DSH runtime under `studio/` with path adaptation |
| UE engine reference | `studio/engine-reference/` |
| `.mcp.json` | disabled DSH MCP server rows, plus documented setup for project-specific channels |
| VibeUE, BlueprintDumpTool, AnimLoco, anim-dump | bundled Unreal plugin sources and adapted installer; not loaded as DSH plugins |

The source tree was snapshotted at commit `39466ca5d3767b3a203c83dede276c8933919db4` (the repository currently labels 162 skill directories and 49 agent files, while some upstream prose still says 161 and 48). The working tree's uncommitted AnimLoco source edit was deliberately excluded.

See [CONVERSION.md](CONVERSION.md) for the detailed field and path mapping, [UPSTREAM.md](UPSTREAM.md) for the source revision, and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for attribution.

## Limits and known gaps

- Claude hooks, automatic session-start validation, per-skill `allowed-tools` enforcement, automatic model-tier selection, and per-agent memory are not migrated as runtime behaviour.
- A skill's dynamic preflight is now a model action. Some converted prose may still refer to “the resolved value” or “the config block”; the DSH preflight block is the source of truth.
- Role presets for maintenance workflows that manipulate the original Claude repository layout are preserved for reference but may need a plugin-source checkout. The package's own tests check the DSH bundle; `/studio-doctor` is adapted for the DSH layout.
- The Unreal MCP installer's project-dependent channels (`ue-mcp`, `anim-dump`) still need a manual DSH MCP server entry after install. Only fixed-endpoint channels are predeclared.
- The 49 role presets are all eagerly declared. If that is too many in the preset picker, a local variant can remove roles not used by the team.
- DSH is pre-1.0. The bundle pins `engines.dsh` to `^0.3.0-rc.2`; a DSH change to preset or plugin package names requires a new plugin release.
- The source repository includes tools for maintaining the Claude Code studio. Those tools are carried for provenance and for the workflows that need them; they are not guarantees of a Claude Code installation on this host.

## Repository layout

```text
package.json                 DSH bundle manifest
index.js / context.js        runtime environment registration and preset prompt context
cordis.patch.yml             Host rows: runtime + optional MCP servers
presets/                     root and role agent presets
studio/                      converted runtime and Unreal tooling
locale/                      plugin titles and descriptions (en, zh)
docs/                        detail documents and preview artwork
index.json                   DSH plugin index
scripts/build.py             reproducible snapshot conversion
tests/                       structural, path, preset and script checks
```

## Development

```sh
python scripts/build.py --source /path/to/Claude-Code-Game-Studios
python tests/test_bundle.py
```

`build.py` reads the pinned commit with `git archive`, never the working tree, and regenerates `studio/` and `presets/`. The generated files are committed so the bundle is installable without Python or the source repository. Tests are read-only against the built tree.

Contributions should preserve the upstream attribution and DSH schema rules. Do not add an install-time script or a network call that runs only because the plugin is installed; the runtime plugin deliberately registers only a shell environment variable. The context half registers only a prompt section inside the studio presets.

## License

This conversion and the DSH integration are MIT licensed. The original studio is MIT licensed by Donchitos; see [LICENSE](LICENSE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Third-party skill and Unreal plugin licenses retained in the bundle remain applicable to those files.

UE Studio is not an official DeepSeek plugin, and it is not affiliated with Epic Games. Unreal Engine is a trademark of Epic Games.
