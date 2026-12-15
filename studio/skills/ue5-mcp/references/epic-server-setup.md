# Epic MCP server — first-time setup / 首次配置

> **Provenance.** Adapted from `skills/unreal-mcp/references/setup.md` in
> EpicGames/unreal-engine-skills-for-claude-code-plugin 3.1.2 (`0e27bde`; step 5 added 2026-11-02), MIT,
> Copyright (c) 2026 Epic Games, Inc. Changes from upstream are marked **[adapted]**.
> 本文改编自 Epic 官方 DeepSeek Harness 插件的 setup 文档；与上游不同处标 **[adapted]**。

Read this for first-time configuration of Epic's `ModelContextProtocol` server, or
to install the optional proxy. Steps 1–3 give direct HTTP access; step 4 adds a
proxy that keeps the client session open while Unreal is unavailable.

The goal is three things:

1. Enable the `ModelContextProtocol` and `AllToolsets` plugins in the project.
2. Make the editor auto-start the MCP server on launch.
3. Generate the `.mcp.json` DeepSeek Harness reads to connect.

**[adapted]** In this template, `bash <STUDIO>/tools/mcp/setup-mcp.sh epic` performs steps 1–3 (and
step 4 with `--proxy`), asking before each write and keeping the `.uproject`'s formatting; run it
with `--dry-run` first. The steps below are what it does, for doing them by hand.

Walk the user through them in order. **Every step writes a file: name it and get the
user's approval first** — the `.uproject` above all. Never edit it silently.
**[adapted]** — upstream says "confirm the file path first"; the approval rule here is
stricter because the edit changes which modules every build loads.

## 1. Enable the plugins in `<UPROJECT>`

Two plugins are required. `ModelContextProtocol` is the server and transport;
`AllToolsets` provides the tools. With only `ModelContextProtocol` enabled the server
starts but exposes **no tools**.

In the `Plugins` array of `<UPROJECT>`, ensure both entries:

```json
{
  "Name": "ModelContextProtocol",
  "Enabled": true
},
{
  "Name": "AllToolsets",
  "Enabled": true
}
```

If the array doesn't exist, create it. If either entry exists with `"Enabled": false`,
flip it to `true`.

`AllToolsets` is an editor-only aggregator with `EnabledByDefault` off, so it must be
enabled explicitly. To expose only a subset, enable the specific toolset plugins
instead of `AllToolsets` (the per-plugin inventory is in `ue-toolset-authoring` §1).

**[adapted]** Optional: `"TargetAllowList": ["Editor"]` on the `ModelContextProtocol`
entry keeps the server module out of game, client and server targets. A packaged
build should contain no MCP or toolset module — check the staged build once rather
than assuming it.

Restart the editor after editing `<UPROJECT>`: toolsets register at engine init.

## 2. Enable auto-start

The server stays stopped by default. To start it for one session, run
`ModelContextProtocol.StartServer` in the editor console.

To start it on every editor launch, add this to the **per-user** editor config:

`<PROJECT>/Saved/Config/<Platform>Editor/EditorPerProjectUserSettings.ini`

It is the file the editor writes when you toggle the setting in Editor Preferences.
It is per-user and not source-controlled.

```ini
[/Script/ModelContextProtocolEngine.ModelContextProtocolSettings]
bAutoStartServer=True
```

Optional overrides when the defaults clash with another local service:

```ini
ServerPortNumber=8000
ServerUrlPath=/mcp
```

Command-line alternative: `-ModelContextProtocolStartServer` (optionally
`-ModelContextProtocolPort=<port>`). Prefer the `.ini` for interactive work because it
persists. **[adapted]** For headless or scripted editor runs, prefer the command line
with a free port per run — two editors on the default port collide, and the second
one fails to listen without stopping.

## 3. Generate `.mcp.json`

The editor does not write `.mcp.json` on its own.

**From a running editor (preferred):** run
`ModelContextProtocol.GenerateClientConfig ClaudeCode` in the console (or `All` for
every supported client: `ClaudeCode`, `Cursor`, `VSCode`, `Gemini`, `Codex`).
Re-running merges into the existing JSON, so it is safe after changing the port or
URL. Codex is the exception: it uses TOML and the writer refuses to overwrite an
existing `.codex/config.toml` — edit that one by hand.

Where the file lands depends on the build kind:

- **Source build** (the workspace contains `Engine/`): written to the workspace root,
  alongside `Engine/` — not next to the `.uproject`.
- **Installed / launcher build:** written next to the `.uproject`.

**[adapted]** DeepSeek Harness reads a project's `.mcp.json` from the directory it was
started in. If that is `<PROJECT>` and the editor wrote the file at a source-build
workspace root, the session will not see it — copy it to `<PROJECT>` (or start Claude
Code where the file is). DeepSeek Harness asks once to approve a project-scoped server
before its first use.

**Without launching the editor first** (scripting a fresh-project bootstrap),
hand-write `.mcp.json` at the location above:

```json
{
  "mcpServers": {
    "unreal-mcp": {
      "type": "http",
      "url": "http://127.0.0.1:8000/mcp"
    }
  }
}
```

Adjust the URL if the port or path was overridden in step 2.

## 4. Optional: install the proxy

Use it when the client session should survive editor shutdown and startup. The editor
must still be running for live tool calls.

Check whether the engine includes
`<ENGINE>/Engine/Plugins/Experimental/ModelContextProtocol/Extras/Proxy`. If it is
absent, keep the direct HTTP setup.

Pick the binary for the OS the **MCP client** runs on:

| Platform | Binary under `Extras/Proxy` |
|---|---|
| Windows x64 | `Bin/Win64/unreal_mcp_proxy.exe` |
| macOS arm64 | `Bin/Mac/unreal_mcp_proxy` |
| Linux x64 | `Bin/Linux/unreal_mcp_proxy` |
| Linux arm64 | `Bin/LinuxArm64/unreal_mcp_proxy` |

Generate `.mcp.json` through step 3 first. Then run the matching command from
`Extras/Proxy`, with the real configuration path.

Windows PowerShell:

```powershell
.\Bin\Win64\unreal_mcp_proxy.exe --mcp-json "<PROJECT>\.mcp.json" install
```

macOS (Linux: `Bin/Linux` or `Bin/LinuxArm64` instead of `Bin/Mac`):

```bash
./Bin/Mac/unreal_mcp_proxy --mcp-json "<PROJECT>/.mcp.json" install
```

An explicit `--mcp-json` path also supports projects outside the engine tree.

The installer replaces the HTTP entry with a STDIO `unreal-mcp-proxy` entry and keeps
the original under `_upstreamEntry`. **Configure one Unreal connection, not both the
proxy and a duplicate direct HTTP entry.**

Restart the MCP client once after installing so it loads the changed configuration.
Later editor restarts do not require stopping the proxy. If an editor integration
rewrites `.mcp.json` automatically, turn off that integration's client-config writes.

To restore the direct HTTP entry, run the same command with `uninstall`, then reload
the client configuration.

The proxy caches catalogs in the OS user cache directory, scoped by configuration
path, proxy path, engine build identity and client protocol version. It does not
ship a fixed Unreal tool catalog. For cache behaviour and transport limits in your
build, read the engine's `Extras/Proxy/README.md`.

## 5. Several editors at once / 同机多个编辑器

Every editor serves MCP on `ServerPortNumber`, 8000 by default. A second editor on the same
machine cannot bind that port, and a client pointed at it reaches the first editor instead.
Give each project or engine workspace its own fixed port:

1. Pick one port per workspace (for example 8100, 8101, …) and keep it. Do not rely on the
   editor moving to the next free port: a client keeps talking to whatever answers on its
   configured port.
2. Set `ServerPortNumber` in that project's `EditorPerProjectUserSettings.ini` (step 2), or
   pass `-ModelContextProtocolPort=<port>` at launch. **[adapted]** In this template:
   `bash <STUDIO>/tools/mcp/setup-mcp.sh epic --port <n>` writes both the ini value and the
   `.mcp.json` entry.
3. Point that workspace's `.mcp.json` at the same port (step 3) and install the proxy into it
   (step 4), so each client session follows its own editor across restarts.
4. Start each client session from its own workspace, so it loads that workspace's `.mcp.json`.

To check which editor answered, see **Identify the editor** in `epic-server-operations.md`.

## Verifying / 验证

With the editor running, the plugins enabled and auto-start on:

- The Output Log shows MCP server startup messages.
- `list_toolsets` (one of the three tool-search meta-tools) returns successfully.
- `/mcp` in DeepSeek Harness lists `unreal-mcp` — or `unreal-mcp-proxy` when installed — as
  connected.

A connected proxy or visible cached tools do not prove Unreal is reachable. Confirm
with a successful **read-only** Unreal tool call.

If any of these fail, see `epic-server-operations.md`.
