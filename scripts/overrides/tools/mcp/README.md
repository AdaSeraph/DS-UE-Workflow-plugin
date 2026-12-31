# `$DSH_UE_STUDIO_ROOT/tools/mcp` — Unreal MCP installer & DSH config generator

The studio bundle ships with **no MCP plugins enabled** in your Unreal project. DSH
predeclares the three deterministic loopback HTTP MCP rows in `cordis.patch.yml`
(all `disabled: true` by default):

- `ue-studio-mcp-unreal` (`unreal-mcp`, `http://127.0.0.1:8000/mcp` — covers `epic` and `vibeue`)
- `ue-studio-mcp-animloco` (`animloco`, `http://127.0.0.1:8017/mcp` — isolated range `8011..8029`)
- `ue-studio-mcp-als-bridge` (`als-agent-bridge`, `http://127.0.0.1:8012/mcp` — target default; ref `8011` / H `8013` via `dsh-config`)

Installer bookkeeping lives at `$DSH_HOME/ue-studio-mcp-installer-state.json`
(defaulting to `~/.dsh/ue-studio-mcp-installer-state.json`). It never writes a
project-level client config file and is not automatically loaded by DSH.

**Install the studio's default set for your project's engine version:**

```bash
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/install-studio-mcp.sh" --dry-run
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/install-studio-mcp.sh"
```

| Engine | Installs, in order |
|---|---|
| UE 5.8+ | `epic` → `vibeue` → `blueprint-dump` → `animloco` |
| UE 5.4–5.7 | `ue-mcp` → `blueprint-dump` |
| + `--with-anim-dump` | … → `anim-dump` |
| source build (GUID `EngineAssociation`) | nothing until you pass `--ue 5.N` |

`--channels epic,blueprint-dump` picks the set yourself. `install-studio-mcp.sh`
forwards directly to `setup-mcp.sh install`, asks before every write, and prints
a per-channel summary line. AnimLoco deploys as a **physical copy** by default
(use `--junction` on Windows only if you explicitly want an NTFS junction).

## Generate DSH configuration (`dsh-config`)

For local-path stdio channels (`ue-mcp`, `anim-dump`, `unreal-mcp-proxy`) or
custom HTTP ports, generate valid Cordis patch YAML or DSH Settings JSON:

```bash
# Cordis patch YAML for all channels (with absolute .uproject path)
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" dsh-config \
  --format yaml --project "<abs .uproject>" --channels all

# Settings JSON for stdio channels only
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" dsh-config \
  --format json --project "<abs .uproject>" --channels ue-mcp,anim-dump --host-dir "<abs dir>"

# Custom isolated ports (validated in 8011..8029)
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" dsh-config \
  --format yaml --channels animloco,als-agent-bridge --animloco-port 8019 --als-port 8013
```

`lib/dsh-mcp-config.mjs` is pure Node.js stdlib (no npm dependencies) and
safely quotes paths containing spaces, quotes, backslashes, or Unicode.

## Commands

Run from your Unreal project directory (or pass `--project <path>`). On Windows
use Git Bash. Requires Node.js 20+ (`anim-dump` also needs `git` and `uv`).

| Command | What it does |
|---|---|
| `status` | Read-only status of the `.uproject`, installer state, plugins, Epic auto-start, `ue-mcp.yml`, host clone, predeclared DSH rows, and `git status` in the project directory |
| `dsh-config` | Emit DSH `cordis.patch.yml` YAML (`--format yaml`) or Settings JSON (`--format json`) to stdout; writes nothing |
| `epic` | **Epic's official server** (UE 5.8+, Experimental): enables `ModelContextProtocol` + `AllToolsets` in the `.uproject`, sets `bAutoStartServer=True` in per-user `EditorPerProjectUserSettings.ini`, and records `unreal-mcp` in installer state. Options: `--port <n>`, `--proxy`, `--engine <root>` |
| `ue-mcp` | **ue-mcp** (UE 5.4–5.8, community): copies `docs/templates/ue-mcp.yml` if absent, runs `npx ue-mcp@1.4.11 init` with `--pin --no-feedback --no-hook --no-skills`, imports the resulting stdio entry into DSH installer state (cleaning up any transient client file it created). Option: `--version <x.y.z>` |
| `vibeue` | **VibeUE** (UE 5.8+, expands Epic's server): copies `tools/unreal-plugins/VibeUE/` into `<project>/Plugins/VibeUE/` and enables `VibeUE` in the `.uproject`. Refuses UE < 5.8, requires `epic` first, never overwrites a differing copy. Do not run `VibeUE.GenerateAgentConfig` (writes legacy `CLAUDE.md` instead of `AGENTS.md`) |
| `blueprint-dump` | **BlueprintDumpTool** (UE 5.4–5.8, editor only): copies `tools/unreal-plugins/BlueprintDumpTool/` into `<project>/Plugins/` and enables it (`DumpAnimBP`, `DumpBP`, `DumpBPFolder`) |
| `animloco` | **AnimLoco** (UE 5.8+): deploys `tools/unreal-plugins/AnimLoco/` (`--copy` default, `--junction` opt-in) via `sync_animloco_plugin.py` and enables it in the `.uproject`. Isolated port range `8011..8029` (default `8017`) |
| `anim-dump` | Opt-in read-only dump server (needs `blueprint-dump`, `git`, `uv`): clones `chongdashu/unreal-mcp` at `4e5f00d`, patches via `tools/anim-dump/patch-host.mjs`, copies `UnrealMCP` plugin and enables it (+ `StructUtils` on 5.4), records `anim-dump` in installer state. UNTESTED until `tools/anim-dump/INSTALL.md` step 6 passes |
| `install` | Runs the per-engine set above (`--ue 5.N`, `--channels a,b`, `--with-anim-dump`) |
| `remove <ch>` | Removes `epic` / `ue-mcp` / `anim-dump` from installer state (and auto-start off for `epic`), or disables `vibeue` / `blueprint-dump` / `animloco` / `anim-dump` in the `.uproject`; folders stay on disk |

## Guarantees

- **Asks before every write** (and skips cleanly with exit 1 when stdin is non-interactive without `--yes`).
- **Dry-run safe**: `--dry-run` writes nothing.
- **Format-preserving**: `.uproject` keeps tabs, CRLF, and BOM; per-user INI keeps CRLF and unrelated sections; re-runs are idempotent.
- **Never modifies the project's git-tracked files silently** and never writes a project-level client MCP config file.
- **Stops before writing** if the installer state JSON is corrupted.

## Background

- Channel selection and wiring: `docs/workflow-skill-map.md` § MCP channels
- Epic's server: `skills/ue5-mcp/references/epic-server-setup.md`
- ue-mcp: `skills/ue5-mcp/references/ue-mcp-server.md`
- VibeUE: `skills/ue5-mcp/references/vibeue.md`
- Blueprint distillation & `anim-dump`: `skills/ue5-mcp/references/blueprint-distillation.md`

## Checks

```bash
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/tests/test-setup-mcp.sh"
```

Runs 65 offline checks against a throwaway project (including paths with spaces,
tab-indented CRLF `.uproject`, all 4 default UE 5.8 channels, `dsh-config` YAML/JSON
parsing, invalid-port rejection, `patch-host.mjs` fixture & drift guard, and zero
legacy client config files created).
