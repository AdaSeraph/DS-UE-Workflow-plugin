---
name: setup-mcp
description: "Install or inspect the studio's Unreal MCP channels from DSH. Picks the channel set for the project's engine, shows the plan, installs after approval, and explains which DSH MCP server row to enable."
user-invocable: true
metadata:
  source-format: claude-code-skill
  source-path: .claude/skills/setup-mcp/SKILL.md
  dsh-adaptation: true
---

# /setup-mcp — install Unreal MCP channels for DSH

The Unreal side of each MCP channel is installed into the project by the bundled
installer. DSH MCP server configuration is separate: this plugin predeclares
`unreal-mcp` (Epic, port 8000) and `animloco` (port 8017), both disabled by
default. The installer never writes a project `.mcp.json`; it records its own
bookkeeping at `$DSH_HOME/ue-studio-mcp-installer-state.json`. Texts in
inherited documentation that tell you to edit `.mcp.json` or run `/mcp` are
Claude Code history — do not follow them literally.

Channels:

| Channel | What it installs | DSH connection |
|---|---|---|
| `epic` | Epic's `ModelContextProtocol` + `AllToolsets` server, auto-start, port 8000 (UE 5.8+) | Enable the `ue-studio-mcp-unreal` row in Plugins. |
| `vibeue` | VibeUE toolset source under `Plugins/VibeUE`, served by Epic's server (requires `epic`) | Enable the `ue-studio-mcp-unreal` row. |
| `blueprint-dump` | BlueprintDumpTool console commands in the project | No MCP server; it is driven by other tools/console commands. |
| `ue-mcp` | The community ue-mcp server and bridge (UE 5.4–5.8) | Add a DSH stdio server from the `ue-mcp` entry in the installer state (below). |
| `animloco` | AnimLoco source under `Plugins/AnimLoco`, port 8017 | Enable the `ue-studio-mcp-animloco` row in Plugins. |
| `anim-dump` | chongdashu/unreal-mcp clone + patched plugin (opt-in; needs git and uv) | Add a DSH stdio server from the `anim-dump` entry in the installer state. |

## 1. Inspect

Find the target `.uproject` in the workspace (normally exactly one), then run the
read-only status command from the project root. Use the shell tool available in
this session; the installer is POSIX shell and needs Git Bash on Windows.

```bash
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" status --project "<absolute path to the .uproject>"
```

Do not install anything yet. Report the engine version, which plugins are
present, and what the install would choose. The installer's default set is:
UE 5.8+ → `epic`, `vibeue`, `blueprint-dump`, `animloco`;
UE 5.4–5.7 → `ue-mcp`, `blueprint-dump`; add `anim-dump` only when asked.
Source builds with no `5.x` engine association need an explicit `--ue 5.N`.

## 2. Plan and approve

Run the dry run first; it writes nothing:

```bash
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" install --project "<uproject>" --dry-run
```

Show the user the concrete channels and writes the plan names. Ask for approval
with the question tool before running the real install. If the user wants a
different set, use `--channels <comma-separated>`; `--with-anim-dump` adds
anim-dump; `--port <n>` changes Epic's port; `--copy`/`--junction` chooses how
AnimLoco is deployed (copy is the DSH default and is recommended so the editor
never writes into the installed plugin runtime).

Only after an explicit yes, run the **same** plan with `--yes`:

```bash
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" install --project "<uproject>" --channels "<approved channels>" --yes
```

The command prints a result line per channel. Preserve failures and skipped
steps; do not describe a partial install as complete. If it says the editor must
be closed and rebuilt/restarted, tell the user that plainly.

## 3. Connect DSH

The installer's MCP bookkeeping is **not** a DSH connection. After it succeeds:

- For `epic` or `vibeue`: enable the `ue-studio-mcp-unreal` row in Plugins. It uses
  `http://127.0.0.1:8000/mcp`. If a custom Epic port or the optional Epic stdio
  proxy is in use, add the equivalent server through DSH's MCP settings rather
  than enabling this row.
- For `animloco`: enable the `ue-studio-mcp-animloco` row in Plugins; it uses port 8017.
- For `ue-mcp` or `anim-dump`: read the installer state and present the entry
  as a DSH MCP server. If `$DSH_HOME` is set, the file is
  `$DSH_HOME/ue-studio-mcp-installer-state.json`. Map an entry under
  `mcpServers` to DSH's stdio fields (`transport: stdio`, `command`, `args`,
  optional `env`/`cwd`) and use its key as `serverName`. Do this only after
  telling the user the exact values; DSH's MCP settings/Connectors surface
  owns adding it. Do not write the profile or `.mcp.json`.
- `blueprint-dump` needs no DSH MCP server.

Then verify in DSH: the server's tools appear as `mcp__<serverName>__*`.
`unreal-mcp` tools come from Epic's server; `ue-mcp` exposes category tools;
`anim-dump` exposes the studio's read-only dump tools. Stop the server when not
in use when the user's setup guidance asks for it.

## Safety notes

- Installing writes Unreal project files (`.uproject`, plugin folders, per-user
  editor settings, optional clone). Ask first, and name the files.
- The local MCP endpoints have no authentication and some tools can mutate
  Unreal assets. Work in an idle editor and back up or version the project.
- The installer still prints some inherited `.mcp.json` wording while recording
  its state. That state is only installer bookkeeping; it is not a DSH
  connection and DSH does not read it.
