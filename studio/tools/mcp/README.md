# <STUDIO>/tools/mcp — opt in to an Unreal MCP channel on your machine

The repository ships with **no MCP configuration**: no `.mcp.json`, no `ue-mcp.yml`, no MCP
plugins in the `.uproject`. Editor automation over MCP is optional, and each developer turns it
on locally with this command once the Unreal project exists (`/setup-engine`).

**One command for the studio's whole set** (picks the channels from the `.uproject`'s engine version):

```bash
bash $DSH_UE_STUDIO_ROOT/tools/mcp/install-studio-mcp.sh --dry-run
```

```bash
bash $DSH_UE_STUDIO_ROOT/tools/mcp/install-studio-mcp.sh
```

| Engine | Installs, in order |
|---|---|
| UE 5.8+ | `epic` → `vibeue` → `blueprint-dump` |
| UE 5.4–5.7 | `ue-mcp` → `blueprint-dump` |
| + `--with-anim-dump` | … → `anim-dump` |
| source build (no 5.x association) | nothing until you pass `--ue 5.N` |

`--channels epic,blueprint-dump` picks the set yourself. It is the same as `setup-mcp.sh install`,
asks before every write, and ends with a per-channel summary and one result line.

One channel at a time:

```bash
bash $DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh
```

With no arguments it prints the current state and offers a menu. On Windows run it from Git Bash.
It needs Node.js for the JSON edits (ue-mcp needs Node 20+ anyway).

| Command | What it does |
|---|---|
| `status` | Shows the `.uproject`, `.mcp.json` servers, MCP plugins, Epic auto-start, `ue-mcp.yml`, the bridge plugin, ue-mcp leftovers, and MCP files git would commit. Read-only |
| `epic` | **Epic's official server** (UE 5.8+, Experimental): enables `ModelContextProtocol` + `AllToolsets` in the `.uproject`, sets `bAutoStartServer=True` in the per-user `Saved/Config/<Platform>Editor/EditorPerProjectUserSettings.ini`, and adds the `unreal-mcp` HTTP entry to `.mcp.json`. `--port <n>` for another port, `--proxy` to also install Epic's stdio proxy from the engine (`--engine <root>` or the `engine-path.local` pin) |
| `ue-mcp` | **ue-mcp** (UE 5.4–5.8, community): copies `<STUDIO>/docs/templates/ue-mcp.yml` to the project if it has none, then runs `npx ue-mcp@1.4.11 init` with the studio flags `--pin --no-feedback --no-hook --no-skills`, and checks what `init` left. `--version <x.y.z>` to change the pin |
| `vibeue` | **VibeUE** (UE 5.8+, an expansion of Epic's server): copies the repository's copy `<STUDIO>/tools/unreal-plugins/VibeUE/` into `<project>/Plugins/VibeUE/` and enables `VibeUE` in the `.uproject`. Nothing is downloaded. Refuses a project below 5.8, needs `epic` first, and never overwrites a `Plugins/VibeUE` that differs. Then build (`/ue-build`) and restart; guide: `<STUDIO>/skills/ue5-mcp/references/vibeue.md` |
| `blueprint-dump` | **BlueprintDumpTool** (UE 5.4–5.8, editor only): copies `<STUDIO>/tools/unreal-plugins/BlueprintDumpTool/` into `<project>/Plugins/` and enables it — console commands `DumpAnimBP`, `DumpBP`, `DumpBPFolder`. Refuses a project below 5.4 |
| `anim-dump` | The studio's **anim-dump** channel (needs `blueprint-dump`, git, uv): clones `chongdashu/unreal-mcp` at `4e5f00d` into `.studio-mcp/unreal-mcp` (`--host-dir` to move it), patches it with `<STUDIO>/tools/anim-dump/patch-host.mjs`, copies its `UnrealMCP` plugin into the project and enables it (+ `StructUtils` on 5.4), adds the `anim-dump` stdio entry (`uv … run unreal_mcp_server.py`) to `.mcp.json`. Refuses a clone at another commit and a drifted upstream. UNTESTED until `<STUDIO>/tools/anim-dump/INSTALL.md` step 6 |
| `install` | The per-engine set above (`install-studio-mcp.sh` runs this). `--ue 5.N`, `--channels a,b`, `--with-anim-dump` |
| `remove vibeue` | Disables `VibeUE` in the `.uproject`; `Plugins/VibeUE/` stays on disk |
| `remove blueprint-dump` / `remove anim-dump` | Disables the plugin (anim-dump: also drops its `.mcp.json` entry); `Plugins/…` and the host clone stay on disk |
| `remove epic` / `remove ue-mcp` | Takes that server out of `.mcp.json` (Epic: also turns auto-start off; ue-mcp: also removes its feedback hook). Plugins stay installed — the summary says how to remove them |

Common options: `--project <path>` (default: the only `*.uproject` in the repo root), `--dry-run`
(show the plan, write nothing — for `ue-mcp` it runs ue-mcp's own `init --dry-run`), `--yes`
(approve every write without asking). `--help` prints the full usage.

## What it guarantees

- **Asks before every write**, naming the file. With no terminal to ask on and no `--yes`, it
  writes nothing and names each skipped step. An agent passes `--yes` only after you approved
  the listed changes in chat (<STUDIO>/STUDIO.md, *Collaboration Protocol*).
- **Ends with a result line**: `DONE`, `PARTLY DONE` (named skips), `NOT DONE` (named failures)
  or `DRY RUN`, plus the files it changed. Exit 0 only when every step ran.
- **Keeps the files' format**: the `.uproject` keeps its tabs, line endings and BOM; the ini
  keeps CRLF and its other sections; a re-run on a configured project changes nothing.
- **Stops on a broken `.mcp.json`** before planning anything.

## What stays out of git

`.mcp.json` (machine-specific: ue-mcp's entry holds your absolute `.uproject` path), `.studio-mcp/`
(the anim-dump host clone),
`ue-mcp.local.yml`, `.ue-mcp/` and everything under `Saved/` are gitignored. The `.uproject`
plugin entries, `ue-mcp.yml`, `Plugins/UE_MCP_Bridge/`, `Plugins/VibeUE/`, `Plugins/BlueprintDumpTool/` and `Plugins/UnrealMCP/` are ordinary project files: `status`
lists them under *git* so you decide whether the repository should carry them. Committing the
`UE_MCP_Bridge` plugin entry without the plugin folder makes every other checkout's editor ask
to disable a missing plugin.

## Background

- Which channel to pick: `<STUDIO>/skills/ue5-mcp/references/ue-mcp-server.md` §1.
- Epic's server, by hand: `<STUDIO>/skills/ue5-mcp/references/epic-server-setup.md`.
- ue-mcp, by hand, and why each flag: `<STUDIO>/skills/ue5-mcp/references/ue-mcp-server.md` §3.
- Driving the editor once connected: `/ue5-mcp` §0 (Epic) and §0b (ue-mcp); VibeUE: `references/vibeue.md`.
- Other Unreal MCP servers reviewed for the template (not wired): `<STUDIO>/skills/ue5-mcp/references/mcp-server-landscape.md`.
- `detect-gaps.sh` reports the configured state at every session start (Checks 0e and 0f).
- Which skills drive each channel and which agents operate it: `<STUDIO>/docs/workflow-skill-map.md` § MCP channels (`/studio-doctor wiring` fails on a channel this command can turn on that has no row there).

## Checks

```bash
bash $DSH_UE_STUDIO_ROOT/tools/mcp/tests/test-setup-mcp.sh
```

45 offline checks of the Epic path, VibeUE, BlueprintDumpTool, `install` (plan, per-version set,
source-build refusal, idempotence), the anim-dump guards, `patch-host.mjs` on a fixture host
(including a drifted anchor), `status` and `remove`, against a throwaway copy with a tab-indented
CRLF `.uproject`. The anim-dump clone itself needs the network — check it with
`bash <STUDIO>/tools/mcp/setup-mcp.sh anim-dump --dry-run`. The ue-mcp path downloads ue-mcp from npm, so it is not in the
offline suite — check it with `bash <STUDIO>/tools/mcp/setup-mcp.sh ue-mcp --dry-run`.
