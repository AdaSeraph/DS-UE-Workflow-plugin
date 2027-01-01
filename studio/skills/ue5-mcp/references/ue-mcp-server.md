# ue-mcp (db-lyon) — setup, configuration and operations

> **Provenance.** Distilled from `db-lyon/ue-mcp` @ `6dbf59a` (npm `ue-mcp` 1.4.11, MIT,
> © 2026 David Bingham): `README.md`, `docs/getting-started.md`, `docs/config-file.md`,
> `docs/configuration.md`, `docs/feedback.md`, `docs/plugins-guards.md`, `docs/checkpoints.md`,
> `docs/flows.md`, `docs/troubleshooting.md`. Record:
> `<STUDIO>/engine-reference/unreal/scenario-ue-mcp-merge.md`. Full upstream docs:
> https://ue-mcp.com/docs/ — read there for anything not restated here.
>
> **Engine: upstream-verified, not verified against this studio's pin.** ue-mcp states support for
> UE 5.4–5.8 on Windows and 5.6+ on Linux and macOS; the `epic` category needs 5.8+.

ue-mcp is a community MCP server for the Unreal Editor: a TypeScript server (`npx ue-mcp`) that
talks over a loopback WebSocket to a C++ bridge plugin (`UE_MCP_Bridge`) inside the editor. It
exposes 30 category tools (`level`, `blueprint`, `material`, `asset`, `animation`, `niagara`,
`landscape`, `pcg`, `foliage`, `audio`, `widget`, `gameplay`, `statetree`, `gas`, `networking`,
`editor`, `reflection`, `project`, `epic`, …) with 2,114+ actions, a YAML flow engine, write
guards and per-file checkpoints. On UE 5.8+ it also wraps Epic's 830 native toolset tools as
`epic_*` actions in the matching category.

It is the studio's **second, optional** MCP channel. Epic's `ModelContextProtocol` (`/ue5-mcp` §0)
stays the default on 5.8; the dispatch contract for ue-mcp is `/ue5-mcp` §0b.

## 1. When to pick it

| Situation | Channel |
|---|---|
| UE 5.8+, the job is covered by Epic's toolsets | Epic `unreal-mcp` (§0) |
| Engine **5.4–5.7** — Epic's server does not exist there | ue-mcp |
| Work Epic's toolsets cannot reach: Control Rig edit sessions and bakes, Niagara stack inputs and static switches, landscape sculpt and paint, foliage, PIE scripting, editor start/stop/restart, project build, engine-source lookup, checkpoints and flows | ue-mcp |
| Montage sections/notifies or AnimGraph nodes (no Epic tool, `/ue5-mcp` capability note) | check ue-mcp's `animation` / `blueprint` catalog first, then `ue-toolset-authoring` |

**One server per project is the default.** Both can be configured — ue-mcp on 5.8 already
carries Epic's tools as `epic_*` actions, so running Epic's server beside it adds a second copy of
the same tools under different names. If both are configured, route each task by §0b's decision
table and never mutate one asset through both servers in the same step.

## 2. Requirements

- Unreal Engine 5.4–5.8 (Windows), 5.6+ (Linux, macOS); `epic` needs 5.8+ with `ToolsetRegistry`.
- **Node.js 20+** (`package.json` `engines`; the README's "18" is stale).
- A C++ toolchain: the bridge compiles on first editor launch (Visual Studio C++ workload on
  Windows, Xcode CLT on macOS). Without one, `init` installs prebuilt bridge binaries.
- `PythonScriptPlugin` (ships with the engine); `init` enables the rest per category (`Niagara`,
  `PCG`, `EnhancedInput`, `GameplayAbilities`).

## 3. Setup the studio way

**One command does all of this section:** `bash <STUDIO>/tools/mcp/setup-mcp.sh ue-mcp` (in this
template; `--dry-run` first to see the plan). It copies the template, runs `init` with the flags
below after asking, and checks what `init` left. The repository ships with none of it configured.
By hand:

Close the editor, copy the studio template, then run `init` **non-interactively with the studio's
flags** from the project root:

```bash
cp "$DSH_UE_STUDIO_ROOT/docs/templates/ue-mcp.yml" ue-mcp.yml
```

```bash
npx -y --min-release-age=0 ue-mcp@1.4.11 init --yes --project="<absolute path>/<Project>.uproject" --clients=claude-code --pin --no-feedback --no-hook --no-skills
```

| Flag | Why the studio sets it |
|---|---|
| `--clients=claude-code` | External `ue-mcp` CLI flag to emit a project-scoped entry only (never global configs); `setup-mcp.sh ue-mcp` imports that entry into DSH installer state and deletes the transient file |
| `--pin` | The generated entry names `ue-mcp@<version>` instead of `@latest`: server and bridge move together, and nothing new is downloaded without a decision |
| `--no-feedback` | `feedback(submit)` files GitHub issues on `db-lyon/ue-mcp` or a plugin's repo — coordination rule 7 forbids it (§6) |
| `--no-hook` | Prevents `init` from writing a legacy `PostToolUse` feedback-nudge hook (`npx ue-mcp hook post-tool-use`) into client settings |
| `--no-skills` | Otherwise `init` copies `ue-mcp-workflow`, `ue-mcp-blueprint`, `ue-mcp-niagara`, `ue-mcp-animation`, `ue-mcp-native-cpp`, `ue-mcp-epic-routing` into `<STUDIO>/skills/`. They are already merged into the studio skills (table below); a second copy would trigger beside them without the studio's routing, owners or reconciliations |
| `--dry-run` (optional, first) | Prints the plan and changes nothing |

What `init` changes: deploys `Plugins/UE_MCP_Bridge/` (source, or binaries without a toolchain;
`.ue-mcp-install.json` records which), enables `UE_MCP_Bridge` + `PythonScriptPlugin` + the
category plugins in the `.uproject`, emits the `ue-mcp` stdio entry (which `setup-mcp.sh ue-mcp`
imports into `$DSH_HOME/ue-studio-mcp-installer-state.json`), creates or updates `ue-mcp.yml`,
and adds `ue-mcp.local.yml` to `.gitignore`. **Re-read `ue-mcp.yml` afterwards** and confirm
`disable: [feedback]` survived. Restart the editor once so the bridge loads, then emit and
enable the DSH stdio row using `setup-mcp.sh dsh-config --channels ue-mcp --project "<uproject>"`.

Equivalent DSH Settings JSON entry (`setup-mcp.sh dsh-config --format json --channels ue-mcp --project "<uproject>"`):

```json
{
  "mcpServers": {
    "ue-mcp": {
      "transport": "stdio",
      "command": "npx",
      "args": ["-y", "--min-release-age=0", "ue-mcp@1.4.11", "C:/Games/MyGame/MyGame.uproject"],
      "disabled": true
    }
  }
}
```

`--min-release-age=0` lifts npm's release-age gate for this one launch (npx ignores the exclude
list). If installer state already holds Epic's `unreal-mcp` entry, `setup-mcp.sh ue-mcp` keeps both recorded (route carefully per §0b).

Where the merged upstream skills live:

| ue-mcp skill | Studio location |
|---|---|
| `ue-mcp-workflow`, `ue-mcp-epic-routing`, `ue-mcp-native-cpp` | `/ue5-mcp` §0b + `references/ue-mcp-workflow.md` |
| `ue-mcp-blueprint` | `/ue5-mcp` `references/ue-mcp-blueprint.md` |
| `ue-mcp-niagara` | `/ue-niagara-effects` `references/ue-mcp-niagara.md` |
| `ue-mcp-animation` | `/ue-animation-system` `references/ue-mcp-control-rig.md` |

`detect-gaps.sh` (SessionStart) reports a configured ue-mcp entry, a missing bridge or
`ue-mcp.yml`, feedback left on, and any of the six skills or the feedback hook that an `init`
without the studio flags put back.

## 4. Configuration (`ue-mcp.yml`)

The studio template is `<STUDIO>/docs/templates/ue-mcp.yml`. Layers, lowest precedence first:
built-in defaults → `~/.ue-mcp/config.yml` → `ue-mcp.yml` (tracked) → `ue-mcp.{env}.yml` →
`ue-mcp.local.yml` (gitignored) → `UE_MCP_CONTEXT_STRATEGY` / `UE_MCP_SERVER_MODE` /
`UE_MCP_PORT`. Objects merge key by key; **arrays replace** (`__merge: append` appends).

| Key | Studio value | Note |
|---|---|---|
| `disable` | `[feedback]` | Categories not registered. Add e.g. `gas` only for a project that truly lacks it — Lyra projects use GAS |
| `nativeTools` | `{ enabled: true }` | Epic's toolsets as `epic_*`; `exclude: [<category>]` keeps one category unwrapped (still reachable via `epic(call_tool)`) |
| `context.strategy` | `micro` | `micro` ≈2.2k tokens seed (one `tools` gateway), `lean` ≈20k, `full` ≈55k. Personal — set it in `ue-mcp.local.yml` |
| `checkpoints` | `on` | Shadow git history at `Saved/UE_MCP_Bridge/shadow.git` of every file ue-mcp writes; per-file restore. Never touches the project's `.git`. In-memory edits are not on disk — save first |
| `locking` | off | `enabled: true` wraps every mutation in per-asset acquire/release (+2 bridge calls). Turn on when several agent sessions share one editor |
| `pie.allowIgnoreBlueprintErrors` | `false` | Keep the approval prompt |
| `bridge.port` / `bridge.host` | unset | Port is derived from the project path; pin in `ue-mcp.local.yml` per machine |
| `editor.path` / `buildToolPath` | unset | Per machine (`ue-mcp.local.yml`) or `UE_EDITOR_PATH`; never commit an absolute engine path |
| `http` | off | The flow REST surface; token-protected, loopback by default. Leave off unless a tool needs it |
| `server.mode` | `daemon` (default) | One background process per project holds the editor connection across editor restarts and crashes; logs at `~/.ue-mcp/daemons/<key>.log` |

Machine state the tool writes for itself (installed-hook paths, feedback/dialog/playtest modes)
lives in `~/.ue-mcp/state.json`, never in a yml file.

## 5. Operations

| Command | Use |
|---|---|
| `npx ue-mcp doctor` | Every version source, stale or shadowing installs, client configs pinned to a version other than the bridge's. `--fix` removes dead entries |
| `npx ue-mcp status --json` | Machine-readable state |
| `npx ue-mcp update` | Updates the package, redeploys the bridge source and rebuilds the editor target (skips the build while the editor runs). Pinned entries move with it. A version bump is a project decision: record it in the merge record's pin table |
| `npx ue-mcp daemon status` | Daemon pid/port, editors, why each last disconnected |
| `npx ue-mcp uninstall-hooks` | Removes the feedback hook from every settings file `init` recorded |
| `npx ue-mcp context micro\|lean\|full` | Switch strategy (reconnect the server in DSH Plugins) |

**Flows.** Any action sequence can be saved as a YAML flow in `ue-mcp.yml` (`flows:`) and run with
`flow(action="run", flowName=...)`: step references, retries, rollback records, custom
`.js`/`.ts` tasks, shell steps, and an optional `git_snapshot:` of `Content/` and `Config/` into a
separate bare repo (`.ue-mcp/snapshot.git`, gitignored) restored on failure. A flow is a
convenience, never the `/ue-build` gate.

**Guards.** `guards:` in `ue-mcp.yml` runs `before`/`after` hooks around every bridge call by
scope (`all`, `mutations`, `writes`, `reads`, `unknown`). `unknown` covers the escape hatches
(`editor(execute_python)`, `editor(execute_command)`, `invoke_*`, `epic(call_tool)`). A guard is a
TypeScript class (`ue-mcp/guard`) the project writes; an unresolvable `class_path` stops the server
at startup, so a configured guard is never silently missing. Writing one is `tools-programmer`
work through the normal plan approval.

**Timeouts.** A `BRIDGE_TIMEOUT` with `outcome: "unknown"` means the editor may already have
applied and saved the change. Read the state back, then retry idempotently with the same names.
Default timeout 30 s; `timeoutMs` per call, `UE_MCP_BRIDGE_TIMEOUT_MS` as a floor.

**First-run failures** are almost always one of: the editor was not restarted after `init`, the
bridge failed to compile (Output Log, `UE_MCP_Bridge`), or the editor has a different project open
than the one configured. `npx ue-mcp doctor` first.

## 6. Security boundary and studio rules

- **Loopback only.** The bridge binds 127.0.0.1 and refuses any WebSocket upgrade carrying an
  `Origin` header (no browser page can reach it); the daemon needs a per-user token.
- **No upstream filing (coordination rule 7).** Never call `feedback(submit)`, `feedback(route)`
  is pointless, and `npx ue-mcp auth` is never needed. A tool gap becomes a `/bug-report` draft
  the user submits. `ue-mcp.yml` `disable: [feedback]` removes the tool so it is not exposed even under `lean`/`full` strategies.
- **`execute_python` and `epic(call_tool)` are privileged writes** — same approval as the edit
  they perform (`/ue5-mcp` §0.3).
- **Skills and plugins install into `<STUDIO>/skills/`.** `init` without `--no-skills`, and
  `ue-mcp plugin install`, copy skill folders there. Move plugin knowledge under the owning studio
  skill's `references/` instead; never leave a second routing path.
- **Agents never hand-edit `.uasset`/`.umap`**; ue-mcp edits them through the editor, which is
  the allowed path.
