---
name: setup-mcp
description: "Install, inspect, or generate DSH configuration for the studio's Unreal MCP channels. Picks the channel set for the project's engine, shows the plan, installs after approval, and outputs ready-to-use DSH server rows."
user-invocable: true
metadata:
  model: sonnet
  portability: studio
  source-format: claude-code-skill
  source-path: .claude/skills/setup-mcp/SKILL.md
  dsh-adaptation: true
---

# /setup-mcp — install Unreal MCP channels for DSH

Owner role: `tools-programmer`. The Unreal side of each MCP channel is installed into the project by the bundled
installer (`$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh`). DSH MCP server
configuration is separate: this plugin predeclares three deterministic HTTP
server rows in `cordis.patch.yml`, all `disabled: true` by default:

| Predeclared row ID | `serverName` | Default URL | Covers |
|---|---|---|---|
| `ue-studio-mcp-unreal` | `unreal-mcp` | `http://127.0.0.1:8000/mcp` | `epic`, `vibeue` |
| `ue-studio-mcp-animloco` | `animloco` | `http://127.0.0.1:8017/mcp` | `animloco` (isolated `8011..8029`) |
| `ue-studio-mcp-als-bridge` | `als-agent-bridge` | `http://127.0.0.1:8012/mcp` | `ALSAgentBridge` target (ref `8011` / H `8013` via `dsh-config`) |

The installer tracks its own bookkeeping at
`$DSH_HOME/ue-studio-mcp-installer-state.json` (defaulting to
`~/.dsh/ue-studio-mcp-installer-state.json`). It never writes a project-level
client config file. For local-path stdio channels (`ue-mcp`, `anim-dump`,
`unreal-mcp-proxy`) or custom ports, use `setup-mcp.sh dsh-config`.

Channels:

| Channel | What it installs | DSH connection |
|---|---|---|
| `epic` | Epic's `ModelContextProtocol` + `AllToolsets` server, auto-start, port 8000 (UE 5.8+) | Enable the `ue-studio-mcp-unreal` row in Plugins (or generate custom port/proxy via `dsh-config`). |
| `vibeue` | VibeUE toolset source under `Plugins/VibeUE`, served by Epic's server (requires `epic`) | Enable the `ue-studio-mcp-unreal` row in Plugins. |
| `blueprint-dump` | BlueprintDumpTool console commands in the project | No MCP server; driven by console commands or `anim-dump`. |
| `ue-mcp` | Community `ue-mcp` server and bridge (UE 5.4–5.8) | Generate a DSH stdio entry with `setup-mcp.sh dsh-config --channels ue-mcp --project "<uproject>"`. |
| `animloco` | AnimLoco source under `Plugins/AnimLoco`, default port 8017 (`8011..8029`) | Enable the `ue-studio-mcp-animloco` row in Plugins (or custom `--animloco-port` via `dsh-config`). |
| `als-agent-bridge` | `ALSAgentBridge` plugin (launched on port 8012 target / 8011 ref / 8013 H) | Enable the `ue-studio-mcp-als-bridge` row in Plugins (or custom `--als-port` via `dsh-config`). |
| `anim-dump` | `chongdashu/unreal-mcp` clone + patched plugin (opt-in; needs git and uv) | Generate a DSH stdio entry with `setup-mcp.sh dsh-config --channels anim-dump --host-dir "<dir>"`. |

## 1. Inspect

Find the target `.uproject` in the workspace (normally exactly one), then run
the read-only status command from the project root. On Windows, run from Git
Bash.

```bash
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" status --project "<absolute path to the .uproject>"
```

Do not install anything yet. Report the engine version, which plugins are
present, what is recorded in installer state, and what the default install would
choose:

- UE 5.8+: `epic`, `vibeue`, `blueprint-dump`, `animloco`
- UE 5.4–5.7: `ue-mcp`, `blueprint-dump`
- Add `anim-dump` only when requested (`--with-anim-dump`).
- Source builds with no `5.x` engine association need an explicit `--ue 5.N`.

## 2. Plan and approve

Run the dry run first; it writes nothing:

```bash
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" install --project "<uproject>" --dry-run
```

Show the user the concrete channels and writes the plan names. Ask for approval
before running the real install. Useful options:

- `--channels <comma-separated>` — pick channels explicitly
- `--with-anim-dump` — append `anim-dump`
- `--port <n>` — Epic server port (default `8000`)
- `--animloco-port <n>` — AnimLoco port in `8011..8029` (default `8017`)
- `--als-port <n>` — ALSAgentBridge port in `8011..8029` (default `8012`)
- `--copy` / `--junction` — AnimLoco deployment mode (`copy` is the DSH default
  so Unreal never writes build artifacts into the installed plugin tree)

Only after an explicit yes, run the same plan with `--yes`:

```bash
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" install --project "<uproject>" --channels "<approved channels>" --yes
```

Preserve every skipped or failed line in your report. Never describe a partial
install as complete. If the output says the editor must be closed, rebuilt, or
restarted, state that plainly.

## 3. Connect DSH (`cordis.patch.yml` & `dsh-config`)

Installer state at `$DSH_HOME/ue-studio-mcp-installer-state.json` is bookkeeping
only — DSH does not read it automatically.

- **Predeclared HTTP channels** (`epic`/`vibeue` on `8000`, `animloco` on
  `8017`, `als-agent-bridge` on `8012`): enable the corresponding row in DSH
  Plugins (`ue-studio-mcp-unreal`, `ue-studio-mcp-animloco`,
  `ue-studio-mcp-als-bridge`) once the Unreal Editor is running.
- **Local-path stdio channels or custom ports**: run `dsh-config` to emit valid
  DSH `cordis.patch.yml` YAML rows or Settings JSON `mcpServers` entries:

```bash
# Cordis patch YAML (all channels for this project, with optional proxy or custom ports)
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" dsh-config \
  --format yaml \
  --project "<absolute path to the .uproject>" \
  --channels all

# Settings JSON for stdio channels only
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" dsh-config \
  --format json \
  --project "<absolute path to the .uproject>" \
  --channels ue-mcp,anim-dump \
  --host-dir "<absolute path to .studio-mcp/unreal-mcp>"

# Epic stdio proxy (uses installer state entry written by --proxy, or --engine <UE root>)
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" dsh-config \
  --format yaml --channels epic --proxy --engine "<UE root>"
```

Show the generated entries to the user before adding them through DSH's MCP
settings or `cordis.patch.yml`. After enabling a server, confirm its tools
appear as `mcp__<serverName>__*` and verify connectivity with one read-only
call (e.g. `list_toolsets` on `unreal-mcp`, `project(get_status)` on `ue-mcp`).

## Safety notes

- Installing writes Unreal project files (`.uproject`, plugin folders, per-user
  editor INI settings, optional host clone). Ask first and name every path.
- Local MCP endpoints have no authentication and some tools mutate live Unreal
  assets. Work in an idle editor and keep the project under version control.
- Do **not** run `VibeUE.GenerateAgentConfig`: it writes a managed block into a
  legacy project instruction file (`CLAUDE.md`) instead of DSH's `AGENTS.md`.
- `blueprint-dump` needs no DSH MCP server.
- Note that `animloco` and `als-agent-bridge` enforce the isolated port range
  `8011..8029` (never `8000`).
