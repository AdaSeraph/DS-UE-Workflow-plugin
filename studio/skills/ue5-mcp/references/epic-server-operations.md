# Epic MCP server — operations, recovery and security / 运维、恢复与安全

> **Provenance.** Adapted from `skills/unreal-mcp/references/operations.md` and the
> *Security* / *What's Available* sections of `README.md` in
> EpicGames/unreal-engine-skills-for-claude-code-plugin 3.1.2 (`0e27bde`; *Identify the editor* added 2026-11-02), MIT,
> Copyright (c) 2026 Epic Games, Inc. Changes from upstream are marked **[adapted]**.

Read this when the server misbehaves (tools missing, port collision, stale catalog),
when you need a non-default configuration, or before granting an agent broad editor
access.

## Console commands

Run these in the Unreal Editor console (`~`).

| Command | Use it for |
|---|---|
| `ModelContextProtocol.StartServer [port]` | Start the server. Pass a port to override the default (e.g. when 8000 is taken). |
| `ModelContextProtocol.StopServer` | Stop the server — for a clean restart when the registry is in a bad state. |
| `ModelContextProtocol.RefreshTools` | Re-register every toolset. Run it after enabling a toolset plugin or reloading a Python toolset. |
| `ModelContextProtocol.GenerateClientConfig <client>` | Engine command that writes external client configs (not needed for DSH; use `setup-mcp.sh dsh-config`). |

## Tool-search mode

`tools/list` has two modes, set by `bEnableToolSearch` on
`UModelContextProtocolSettings` (default `true`):

- **`True`** (default): `tools/list` returns only `list_toolsets`, `describe_toolset`,
  `call_tool`. Toolset tools are dispatched server-side through `call_tool` and stay
  out of the prompt; the catalog never changes mid-session, so the prompt cache stays
  warm.
- **`False`**: every toolset tool is registered as a native MCP tool at startup, with
  schemas visible upfront. Used by the hash-mapping commandlet. With `AllToolsets`
  enabled this is a very long `tools/list` — the reason tool search is the default.

Override in the same per-user `.ini` used for `bAutoStartServer`
(`epic-server-setup.md` §2):

```ini
[/Script/ModelContextProtocolEngine.ModelContextProtocolSettings]
bEnableToolSearch=False
```

## Proxy recovery

With the optional proxy the client connects to `unreal-mcp-proxy`, not directly to
`unreal-mcp`. The proxy keeps that session open while it reconnects to Unreal. **Do
not add a second direct connection during normal recovery.**

- `unreal_mcp_status` reports whether the proxy holds an initialized upstream
  session. It does not test current reachability.
- Visible tools can come from a stored catalog. Verify live access with a read-only
  Unreal tool call.
- With no stored catalog and no upstream session, the proxy exposes only
  `unreal_mcp_status`. After recovery it sends `notifications/tools/list_changed`.
- Clients must fetch `tools/list` again after that notification. A client that ignores
  it can keep the status-only catalog or an older one. Once Unreal is reachable, use
  the client's reconnect or configuration-reload action (reload or toggle the row in DSH Plugins);
  otherwise restart the client. This is a client refresh limitation, not the normal
  recovery path.
- Killing the proxy closes the client's STDIO connection. `Transport closed` then
  needs a client reconnect; starting an unrelated proxy process cannot repair it.
  **Ask before stopping an active proxy.**

If calls still fail, check the editor's MCP startup log, the configured endpoint and
the proxy's stderr. With several editors open, identify which process owns the
configured port — a running editor alone does not prove the proxy targets its server.
Follow the DSH server entry (from `cordis.patch.yml` or `setup-mcp.sh dsh-config`) and the engine's `Extras/Proxy/README.md` for
your build's transport limits.

## Identify the editor / 确认是哪个编辑器在应答

With several editors running, confirm which one answers before making changes.

- Recent engine builds include instance metadata in the `initialize` result, and in
  `server/discover` on protocol `2026-07-28`, under
  `_meta["com.epicgames.unrealengine/instance"]`: `processId`, `engineVersion`,
  `engineBranch`, `engineChangelist`, `projectName`, `engineDirectory`, `projectDirectory`,
  `projectFile`. Probe the configured endpoint and compare `projectDirectory` or
  `engineDirectory` with the workspace you expect.
- That checks the port, not your session: a client that loaded an older configuration can
  still reach a different editor. If `execute_python` is available, run
  `import os; print(os.getpid())` once and compare it with `processId`.
- Without the metadata, find the process that owns the configured port and check its
  executable path.

## Troubleshooting matrix

| Symptom | What to do |
|---|---|
| Unreal tools missing, or `list_toolsets` errors | Check for both `unreal-mcp` and `unreal-mcp-proxy` in the client config. Check the editor's MCP startup log and the endpoint. For a proxy connection, follow **Proxy recovery** before concluding the editor is stopped. |
| The server starts but `list_toolsets` is (nearly) empty | **[adapted]** `AllToolsets` (or the specific toolset plugins) is not enabled in `<UPROJECT>`, or the editor was not restarted after enabling it. A common first state is `AgentSkillToolset` alone. |
| Editor logs "Failed to listen on port" | Another process holds the port. Change `ServerPortNumber` in the per-user `EditorPerProjectUserSettings.ini`, or pass `-ModelContextProtocolPort=<port>` on the next launch; restart the editor and regenerate the DSH server row with `setup-mcp.sh dsh-config --port <port>`. With several editors, give each workspace its own port (`epic-server-setup.md` step 5). |
| An expected toolset (e.g. `NiagaraTools`) is missing | Run `ModelContextProtocol.RefreshTools`. Still missing → its plugin is not enabled in `<UPROJECT>`. |
| Tool calls hang or return errors | The editor may be compiling, loading a level, or in PIE. Wait and retry. For C++ compiles, drive `LiveCodingToolset.CompileLiveCoding` — it returns when the compile actually finishes. |
| `AIAssistantToolset.GetDockedContext` returns empty | The DeepSeek Harness tab must be docked inside an asset editor (Blueprint, Material, …) to provide docked context; undocked, the tool has nothing to report. |
| Concurrent tool calls produce conflicting results | The server accepts concurrent requests and synchronizes dispatch, but request order is not completion order. Serialize dependent calls and mutations of the same state; run in parallel only independent work whose tools support overlap. |

## Security — what an MCP connection grants / 安全边界

Connecting an agent to this server gives it broad, live access to the running editor.
Treat it like running arbitrary code from an assistant, because in practice it is.

- **Localhost is not a trust boundary.** The server binds to `localhost:8000` with
  origin validation. That stops a browser tab from talking to it, but any process
  running as the same user can connect. Don't run the server on shared or untrusted
  machines, and never expose the port beyond the loopback interface.
- **`ProgrammaticToolset.execute_tool_script` executes arbitrary Python** inside the
  editor process, with every toolset API, the project on disk, the asset database and
  editor-privileged functions in reach. Treat each call as a privileged write that can
  mutate, move or delete content — and that succeeds without a second confirmation
  when approvals are off.
- **Disabling per-tool approvals removes the confirmation gate.** The agent can
  then drive the editor and run Python through `execute_tool_script` with no further
  consent. Prefer not to combine the two; if you must, keep the blast radius small
  (narrow prompts, read-heavy tasks, a throwaway sandbox project).
- **Source-control hygiene.** MCP tools edit live `UObject` state and can mutate,
  move or delete version-controlled assets in a single call. **[adapted]** Before a
  long MCP-driven session, ask the user to save and commit (or shelve) so the working
  copy is recoverable — an agent does not commit on its own initiative. Review the
  diff before submitting.

## What the toolsets cover / 工具覆盖面

Discover the live catalog with `list_toolsets`; this list is orientation only. Across
30+ toolsets the server covers:

- **Actors and scene** — spawn, transform, inspect, delete actors; components; outliner folders
- **Blueprints** — create, edit graphs, add nodes, connect pins, variables, compile
- **Assets and content** — find, load, save, move, duplicate; Data / Curve / String Tables
- **Materials** — material graphs, material instances
- **Meshes and textures** — static and skeletal meshes, LODs, collisions, Nanite, sockets, bones
- **Animation** — Control Rigs; inspect State Trees and Behavior Trees
- **Sequencer** — Level Sequences, keyframes, cameras, Control Rig integration, FBX import/export
- **VFX** — Niagara systems, Dataflow graphs
- **UI** — UMG widget blueprints, Slate UI automation
- **Gameplay** — gameplay tags, GAS state inspection, Game Feature plugins, physics assets
- **Testing** — discover, run and inspect C++ automation tests
- **Editor** — screenshots, camera, actor/asset selection, content browser, logs
- **Scripting** — batch several tool calls into one Python script execution

**[adapted]** Upstream's list is a summary, not a capability matrix. Measured gaps
(montage sections and notifies, AnimGraph authoring through the DSL, Chooser result
rows) are recorded in `ue-toolset-authoring` §2 — check there before promising one.
