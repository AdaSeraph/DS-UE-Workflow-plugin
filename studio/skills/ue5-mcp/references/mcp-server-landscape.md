# Unreal MCP server landscape / Unreal MCP 服务器横向对比

> **Provenance.** Written for this template on 2026-11-02 from the upstream repositories'
> READMEs and docs at the commits below (each listed with its license). Facts were read, not
> run: no server here was installed or exercised against an editor. Record:
> `<STUDIO>/engine-reference/unreal/ue-ecosystem-merge.md`; the Monolith row was added 2026-11-02 from
> its README, `SECURITY.md` and source (`<STUDIO>/engine-reference/unreal/ue-knowledge-distillation-merge.md`).
>
> On 2026-11-03 the chongdashu upstream, Flux-Point, BlueprintDumpTool, BlueprintSerializer and
> Json2AnimBP rows were added and EngineWire re-read, each cloned at the commit shown
> (`<STUDIO>/engine-reference/unreal/mcp-blueprint-introspection-merge.md`).
>
> 本文是 2026-11-02 依据各上游仓库 README 与文档整理的对比表（逐项注明提交与许可）；
> 均为**读文档所得、未实机运行**。

The studio supports two channels and configures neither by default
(`<STUDIO>/tools/mcp/setup-mcp.sh`): **Epic's `ModelContextProtocol` plugin** (§0, UE 5.8+) and
**ue-mcp** (§0b, UE 5.4–5.8). **VibeUE** is not a third server: it adds toolsets and skills to
Epic's endpoint and ships inside this repository (`references/vibeue.md`). Everything else below
is an alternative a project can choose with an ADR; none is wired in.

本工作室支持两条通道且默认都不开启：Epic 官方插件（§0）与 ue-mcp（§0b）。VibeUE 不是第三个
服务器，而是挂在 Epic 端点上的工具集与 skill 扩展，已随仓库提供（`references/vibeue.md`）。
其余服务器仅作为可选替代：要用，先写 ADR；本模板不接入。

## At a glance / 一览

| Server | Upstream @ commit · license | Engine | Shape | Transport · port | Auth | Status here |
|---|---|---|---|---|---|---|
| Epic `ModelContextProtocol` | ships with UE; usage contract from `EpicGames/unreal-engine-skills-for-claude-code-plugin` 3.1.2 @ `0e27bde` · MIT | 5.8+ (Experimental) | In-editor C++ server; toolsets via `ToolsetRegistry` (`AllToolsets`), `list_toolsets` / `describe_toolset` / `call_tool` | Streamable HTTP `127.0.0.1:8000/mcp`; optional stdio proxy in `Engine/Extras/Proxy` | Loopback only, no auth | **Primary** — §0, `setup-mcp.sh epic` |
| ue-mcp | `db-lyon/ue-mcp` @ `6dbf59a`, npm 1.4.11 · MIT | 5.4–5.8 | Node server ↔ local WebSocket ↔ `UE_MCP_Bridge` plugin; 30 categorised tools, `epic_*` routing on 5.8 | stdio (Node) | Loopback | **Optional second** — §0b, `setup-mcp.sh ue-mcp` |
| VibeUE | `kevinpbuckley/VibeUE` @ `4b0486e` · MIT | 5.8+ | Editor plugin that **registers into Epic's server**: 37 `U*Service` toolsets, utility tools (`execute_python_code`, `discover_python_*`, `deep_research`, `terrain_data`), 39 AgentSkills | Epic's endpoint | Epic's (none) | **Vendored, opt-in** — `<STUDIO>/tools/unreal-plugins/VibeUE`, `setup-mcp.sh vibeue`, `references/vibeue.md` |
| EngineWire (`ChiR24/Unreal_mcp`) | @ `1f64129` (0.6.0, re-read 2026-11-03) · MIT | 5.0–5.8 | In-editor C++ plugin serving MCP itself; one tool `unreal` with operations `search` / `describe` / `execute` / `configure` over 482 capabilities (each tagged `read` / `write` / `destructive`); Blueprint reads `inspect_graph`, `read_graph_as_code` (S-expression, written back by the destructive `write_graph_from_code`); optional Node stdio gateway `unreal-engine-mcp-server` — `references/blueprint-distillation.md` §4.1 | Streamable HTTP `127.0.0.1:3000/mcp`, or stdio via Node 20.19+ | **Per-project capability token** (`Saved/MCP/capability-token`, header `X-MCP-Capability-Token`); per-call consent for deletes; asset-path allowlist | Not wired — alternative for pins below 5.8 that want a token-protected endpoint |
| Monolith (`tumourlove/monolith`) | @ `4548266` (0.24.x, 2026-10-18) · MIT | 5.7–5.8 | In-editor C++ plugin (20 modules) serving MCP itself; **namespace dispatch**: one `<ns>_query(action, params)` tool per domain (~26 namespaces, ~1,400 actions) plus `monolith_discover` / `monolith_guide`; offline engine-source index (SQLite FTS5) and `monolith_query.exe` without the editor; optional native stdio↔HTTP proxy that survives editor restarts | HTTP `:9316` (FHttpServer cannot bind loopback-only — **listens on all interfaces**; CORS limits browsers only), stdio via `monolith_proxy` | None | Not wired — its handlers are distilled into `/ue-editor-tools` `references/monolith-editor-api-map/` (intent → editor C++ API) |
| mcp-unreal (`remiphilippe/mcp-unreal`) | @ `a12bca3` · Apache-2.0 | 5.7 | Single Go binary, 49 tools: headless build/test/cook via `UnrealEditor-Cmd`, editor ops through the **Remote Control API** and an `MCPUnreal` plugin, offline UE doc index (`lookup_docs`, `lookup_class`) | stdio; talks to RC API `:30010` and plugin HTTP `:8090` | None (loopback) | Not wired — its build/test tools overlap `/ue-build`; its doc index is scraped Epic docs (not carried, see record) |
| unreal-mcp (`RonildoBraga/unreal-mcp`) | @ `c0fafe2` · MIT (fork of `chongdashu/unreal-mcp`) | 5.7+ | Python server (`uv`, Python 3.12+) ↔ C++ plugin TCP server; 101 tools | stdio ↔ TCP `localhost:55557` | None | Not wired |
| unreal-mcp (`chongdashu/unreal-mcp`, the upstream) | @ `4e5f00d` (2025-04-22) · MIT per README (no LICENSE file) | 5.5+ (sample project 5.5) | Python FastMCP server ↔ C++ `UnrealMCP` plugin; string dispatch to `FUnrealMCP*Commands` handlers on the game thread, one `register_*_tools` module per handler — easy to extend | stdio ↔ TCP `127.0.0.1:55557`, one connection per command | None | **Opt-in host of the `anim-dump` channel** — the studio's read-only `dump_anim_bp` / `dump_blueprint` / `dump_chooser_table` extension, `<STUDIO>/tools/anim-dump/INSTALL.md`, `references/blueprint-distillation.md` |
| Flux-Point-Studios/unreal-mcp | @ `efab758` (2026-03-05) · MIT | 5.0–5.7 | Single-commit snapshot of ChiR24's server **0.5.18** (plugin `McpAutomationBridge` 0.1.1, 36 action tools: Blueprint / Material / Niagara / Behavior Tree graph editing) + an `observe` telemetry tool | stdio (Node) ↔ WebSocket `8091`; optional GraphQL `:4000` (off) | None | Not wired — EngineWire is its maintained successor. **`npx unreal-engine-mcp-server` installs ChiR24's package, not this fork** |
| BlueprintDumpTool (`knight-scripts/ue5-blueprint-dump-tool`) | @ `64a0199` · MIT | 5.4–5.8 (guards in source) | **Not a server**: editor plugin, console `DumpAnimBP` / `DumpBP` / `DumpBPFolder` → text dumps (state machines with rebuilt transition rules, pose chains, exec chains, CDO overrides, BT, curves, DataTables) | console; files in `Saved/` | n/a | **Vendored, opt-in** — `<STUDIO>/tools/unreal-plugins/BlueprintDumpTool`; reached by hand, by Epic's Python, or by `anim-dump` |
| BlueprintSerializer (`Jinphinity/BlueprintSerializer`) | @ `38e666b` (1.0.0) · **no licence file** | "5.5+" | **Not a server**: editor plugin serialising Blueprints to JSON (exec + data flows, CDO deltas, replication) for C++ conversion; `BP_SLZR.*` console | console; files in `Saved/` | n/a | Not vendored (no licence granted); described in `references/blueprint-distillation.md` §4.6 |
| Json2AnimBP (`JohnnYoru/Json2AnimBP`) | @ `b0b94d3` · MIT | any (offline PyQt6 app) | **Not a server**: exported-object JSON → AnimGraph paste text for five node types (ModifyBone, Constraint, LayeredBoneBlend, SpringBone, KawaiiPhysics) | clipboard / `.txt` | n/a | Not vendored — a narrow REBUILD helper, `references/blueprint-distillation.md` §4.7 |
| UnrealMCPHub (`blackplume233/UnrealMCPHub`) | @ `f4dffb6` (0.3.1) · MIT declared in `pyproject.toml`, no LICENSE file | per RemoteMCP plugin | **Outside-editor hub**: project setup, UBT compile, launch, crash detection + report + restart, instance discovery, multi-editor switch, session notes; proxies the in-editor **RemoteMCP** plugin (`blackplume233/UnrealRemoteMCP`, not reviewed) | stdio or HTTP `:9422`; RemoteMCP on `:8422` | None | Not wired — its skills are kept: `references/unrealhub/use-unrealhub.md`, `/ue-testing-debugging` `references/unrealhub-benchmark/` |
| Unreal Agent Hub (`BRANDAY/unreal-agent-hub`) | @ `1a48ff8` · **PolyForm Small Business 1.0.0** (source-available; organisations ≥ 100 people or ≥ ~1M USD revenue need a commercial license) | any | **Not an engine server**: advisory locks, job queue, presence board, hooks and an MCP watchdog proxy so several agents share one editor, one C++ build, one cook | CLI / hooks / MCP proxy | n/a | Not vendored (license); the idea is recorded below |
| per-simmons harness | `per-simmons/unreal-agent-harness` @ `bf8dc7a` · **no license** | 5.8 | Not a server: an agent loop on Epic's plugin (capture → decode → read → fix), scene / PCG / Cesium recipes | Epic's | Epic's | Facts rewritten into `references/agent-qa-loop.md`; no file copied |

## Choosing / 选型规则

1. **Pin ≥ 5.8 → Epic's server.** It is the engine's own surface, needs no extra process, and is
   what VibeUE and Epic's AgentSkills build on. Add **VibeUE** when the work needs what Epic's
   toolsets lack (landscape, foliage, MetaSound / SoundCue graphs, AnimSequence / Montage / AnimBP
   authoring, Behavior Tree editing, transactions with rollback, profiling).
2. **Pin 5.4–5.7 → ue-mcp** (§0b). It is the studio's second channel and already has its
   template, deny rule and SessionStart check.
3. **Another server** only through an ADR that names the gap neither channel covers. Then apply
   the same rules as §0.3 and §0b.4: one server per project by default, **feedback / telemetry
   off**, no committed local MCP config, coordination rule 7 (nothing goes upstream), and the security
   notes below.
4. **Reading a Blueprint / AnimBP / Chooser Table as text** (document, port, rebuild-and-verify)
   is a separate question from which server drives the editor: `references/blueprint-distillation.md`
   picks the reader per pin. Its `anim-dump` channel (chongdashu host + studio extension) is
   opt-in and read-only.
5. **Never two mutating channels at once.** One editor is one game thread: serialize every
   mutation, whatever the server (Parallel Task Protocol 5).

## Security notes / 安全要点

| Server | What a connection can do | Studio stance |
|---|---|---|
| Epic | Every enabled toolset, `execute_python` when available; loopback, no auth | §0.3 safety rules; `references/epic-server-operations.md` § Security |
| VibeUE | Everything Epic's endpoint can, plus `execute_python_code` (full `unreal.*`), **network tools**: `deep_research` (DuckDuckGo, `r.jina.ai`, OpenStreetMap Nominatim), `terrain_data` (vibeue.com API key), the Fab catalogue client | Call a network tool only when the user asked for that lookup; never send project content to it. Do not run `VibeUE.GenerateAgentConfig` (it writes a managed block into legacy `CLAUDE.md` instead of DSH `AGENTS.md`) |
| EngineWire | One tool, 400+ actions; capability token; consent grants for deletes; path allowlist | Keep the token out of git (`Saved/` is ignored); do not enable **Allow Non Loopback** |
| Monolith | Every namespace's writes (Blueprint, material, Niagara, animation, GAS, UI, level sequences, mesh, config), UBT builds, live PIE driving; auto-updater (off by default, SHA256-checked) swaps the plugin on exit | Reachable from the LAN while the editor runs: firewall TCP 9316 to loopback or untick **MCP Server Enabled**; leave **Auto Update Enabled** off |
| mcp-unreal | Remote Control API (property writes, function calls on any object) + plugin routes + headless builds | The RC API is reachable by anything on the machine while enabled; do not expose it |
| unreal-mcp | Plugin TCP server on `55557`, no auth; upstream commands spawn/delete actors and edit Blueprints | Loopback only (upstream binds `127.0.0.1`); the `anim-dump` tools only read, the host's other commands do not |
| Flux-Point fork | Everything ChiR24 0.5.18 could, plus GraphQL mutations when enabled | Leave `GRAPHQL_ENABLED` off; build from the clone, never assume `npx` runs the fork |
| UnrealMCPHub | Compiles, launches and restarts editors; proxies Python execution | Its compile path must not replace `/ue-build` as the story gate |

## Ideas worth keeping even without the server / 不装也值得借鉴的做法

- **Capability token + consent for destructive calls** (EngineWire): if a project writes its own
  toolset (`/ue-toolset-authoring`), make deletes require an explicit per-call grant and keep
  asset paths on an allowlist.
- **Headless tools vs editor tools** (mcp-unreal): label every tool by whether it needs a running
  editor; build, test and cook never should. This template already splits them: `/ue-build` is
  headless, MCP is the live editor.
- **Crash-aware lifecycle** (UnrealMCPHub): before blaming a tool, check whether the editor is
  alive, read the crash report, keep a session note so a restart does not lose context. The
  in-template equivalents are `/ue-testing-debugging` (crash logs) and
  `production/session-state/active.md`.
- **Shared-resource locks** (Unreal Agent Hub): several agent sessions on one machine contend for
  the editor, the C++ build and the cook. A lock that waits by itself (like `flock`) costs no
  model turns, and a refusal must name the holder. Without the hub: run one mutating session per
  editor, and never start a build while another session drives the editor.
- **Namespace dispatch + terse discovery** (Monolith): one tool per domain taking an action name,
  a listing that returns one line per action, and the full param schema only on request keeps
  ~1,400 actions out of the context window. A project toolset (`/ue-toolset-authoring`) with more
  than a few dozen functions should copy the shape. Monolith also returns `did_you_mean` on a
  misspelt action and rewrites `\` to `/` in asset paths — cheap fixes for the commonest agent errors.
- **Edit cradle in every write** (Monolith): transaction → `Modify` → `PreEditChange` → write →
  `PostEditChange[ChainProperty]` → dirty / mark-modified → compile → save; spelled out with the
  engine calls in `/ue-editor-tools` `references/monolith-editor-api-map/README.md` §1.
- **Instance identity** (Epic 3.1.2): with several editors open, confirm which one answers
  (`references/epic-server-operations.md` § Identify the editor) before any write.

## Re-checking this table / 复核

Versions move quickly. Before relying on a row, open the upstream at its current head and check
engine range, transport, auth and license; update this file and the merge record together.
