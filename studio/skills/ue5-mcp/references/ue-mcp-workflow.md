# ue-mcp — workflow, Epic-vs-native routing, native C++

> **Provenance.** Merged from `db-lyon/ue-mcp` @ `6dbf59a` (1.4.11, MIT, © 2026 David Bingham):
> `skills/ue-mcp-workflow`, `skills/ue-mcp-epic-routing`, `skills/ue-mcp-native-cpp`, plus the
> call notation from `docs/configuration.md`. Upstream wording kept where it is a contract; studio
> reconciliations are marked **In this studio** (this template's routing). Record:
> `<STUDIO>/engine-reference/unreal/scenario-ue-mcp-merge.md`. Setup: `ue-mcp-server.md`.
>
> **Engine: upstream-verified, not verified against this studio's pin.**

## 1. How a call is spelled

Every category tool takes an `action` and `args`. These references write
`level(action="get_outliner", limit=5)`; send it as the project's context strategy expects:

- **micro** (default): `tools(action="call", category="level", method="get_outliner", args={limit: 5})`.
  Discover with `tools(action="search", query="rotate clockwise")` and
  `tools(action="describe", category="level", method="nudge_component")` (omit `method` for a page
  of the category's signatures; pass `offset` for the next page).
- **lean** / **full**: `level(action="get_outliner", args={limit: 5})`. Flat parameters beside
  `action` are also accepted.

Signatures read `set_property(assetPath|path, propertyName, value:*, save?:b)`: `?` optional,
`a|b` alias, `one(a; b+c)` exactly one group, `any(a; b)` at least one, a type code after `:`.
`project(action="describe_action", name="category.action")` returns one action's full schema.
Every call is validated against the full schema; a wrong type is refused with
`Input validation error`. A typo'd action returns `Unknown action '<x>'. Available: <list>` —
read the list, don't guess.

## 2. Start every session with a status check

**Always** call `project(action="get_status")` first: bridge connected, which project is loaded,
editor responsive. If it reports not connected / editor not running, `editor(action="start_editor")`
launches it; wait for the status check to pass. Handlers that need the editor world return
`"Editor is still initializing. Please wait and retry."` when called too early.

**In this studio:** confirm the loaded project is the one this repository is (the `.uproject` at
the root). A call into another project's editor is the most expensive mistake on this channel.

## 3. Orient before authoring

- `level(action="get_outliner")` — what is in the current level
- `asset(action="list", directory="/Game/...", recursive=true)` — what assets exist
- `asset(action="search_fts", query="...")` — ranked search across names, classes and paths
  (after `asset(action="reindex_fts")` built the index)
- `reflection(action="reflect_class", className="StaticMeshActor")` — inspect any UE class
- `project(action="list_project_modules")` — native modules in the project

## 4. Mutation recipe

1. Call the read/list variant first to confirm the target exists and capture its current shape
   (`blueprint(action="read", assetPath=...)` before `add_node`).
2. Issue the write. Most write handlers return `{ success, existed, created, updated, rollback? }`:
   `existed` is an idempotent no-op, `updated` a real change.
3. If a rollback record came back and a later step of the same logical unit fails, call the
   rollback method yourself (a flow in `ue-mcp.yml` does this automatically).
4. **In this studio:** read the result back and compare (`/ue5-mcp` §9.3) — a `success` is not
   proof; `BRIDGE_TIMEOUT` with `outcome: "unknown"` means read first, then retry idempotently.

## 5. Common pitfalls

- **Asset paths are `/Game/...`**, not filesystem paths. Most create handlers take `packagePath`
  (folder) plus `name`; most read handlers take `assetPath` (full object path,
  `Folder/Name.Name`). `/ue5-mcp` §4.2 has the three forms.
- **`execute_python` is an escape hatch, not a shortcut** — use a native action when one exists.
- **Source control.** On Perforce a file must be checked out before it can be written:
  `source_control(action="checkout", paths=[...])`, or
  `source_control(action="set_checkout_mode", mode="auto")` once. `get_provider` names the
  provider and its operations; provider-specific work comes from plugins as prefixed actions
  (`p4_*`).
- **The editor must be fully loaded** for asset-registry queries; a `list_*` that says "still
  initializing" means wait and retry.

## 6. When no native action covers the job

1. `project(action="search_tools", query=...)` searches the whole surface by intent;
   `project(action="describe_action", name="category.action")` gives one action's parameters.
2. Look for a UFUNCTION to call directly: `reflection(action="list_classes", parentFilter=...)`,
   then `reflection(action="reflect_class", className=...)`. A BlueprintCallable function is
   reachable with `editor(action="invoke_object_function")`.
3. `execute_python` as the last resort — a privileged write (`/ue5-mcp` §0.3).
4. **In this studio, not upstream's step 4:** never `feedback(action="submit")` (coordination
   rule 7). Draft the gap with `/bug-report` for the user to file, and if the project needs the
   tool, build it as a toolset (`ue-toolset-authoring`) or a ue-mcp guard/plugin through a plan.

## 7. Epic `epic_*` actions vs ue-mcp's native actions

ue-mcp exposes two overlapping surfaces: **native category actions** (`blueprint(...)`,
`level(...)`, `material(...)` — hand-written, idempotent, with rollback and structured errors) and
**Epic `epic_*` actions** (Epic's toolsets, surfaced in-category on UE 5.8+ with the toolset
plugins on). Discover with `epic(action="status")` and `epic(action="list_toolsets")`. This is
**not** "always use epic": Epic needs 5.8 + plugins, and much of ue-mcp has no Epic equivalent or
adds idempotency and rollback the raw tools lack.

| Task | Route |
|---|---|
| Author or replace a Blueprint graph body (nodes + wiring) | `blueprint(epic_write_graph_dsl)` after `blueprint(epic_get_graph_dsl_docs)` |
| Read or inspect a graph; list graphs, variables, functions | native `blueprint(read*, list_*, get_execution_flow)` |
| SCS components, reparenting, component properties | native `blueprint(add_component, ...)` |
| CDO / class defaults, tick settings | native `blueprint(set_class_default, set_actor_tick_settings)` |
| Interfaces, event dispatchers | native `blueprint(create_interface, add_interface, add_event_dispatcher)` |
| Structured compile / validate with diagnostics | native `blueprint(compile, validate)` |
| No native action, an `epic_*` one exists | the `epic_*` action |
| No Epic equivalent | the native action |

If `epic(action="status")` reports the registry unavailable (pre-5.8, plugins off,
`available=false`), route **everything** native — the DSL actions do not exist. The native
node-by-node path (`add_node` → `set_node_property` → `connect_pins` → `compile`) always works:
`ue-mcp-blueprint.md`.

**In this studio:** `write_graph_dsl` returning without an error is not proof it compiled — read
the graph and the compile status back (`/ue5-mcp` §0.3, `ue-toolset-authoring` §2b). And
`read/write_graph_dsl` are empty on AnimGraphs (`/ue5-mcp` §12.10).

## 8. Native C++ through `project`

The `project` tool wraps `GameProjectUtils::AddCodeToProject` and `ILiveCodingModule`:

1. `project(action="list_project_modules")` — pick the module.
2. `project(action="create_cpp_class", className, parentClass?, moduleName?, classDomain?, subPath?)`
   writes `.h`/`.cpp` from the engine's New C++ Class template. Pass the bare name
   (`"BotSpawner"`); the `A`/`U`/`F` prefix comes from `parentClass`.
3. `project(action="read_cpp_header" | "read_cpp_source", ...)` (relative to `Source/`).
4. `project(action="write_cpp_file", path, content)` writes a whole file; refuses paths outside
   `Source/` and extensions other than `.h`/`.cpp`/`.inl`/`.cs`.
5. Compile: a **new UCLASS** needs `project(action="build")` and an editor restart
   (`needsEditorRestart` in the result); an **existing** class edit can use
   `project(action="live_coding_compile", wait=true)` after `live_coding_status`.
6. `project(action="add_module_dependency", moduleName, dependency, access="public"|"private")`
   deduplicates and creates the `AddRange` block; rebuild after.

Engine source lookup: `project(action="read_engine_header", headerPath)`,
`find_engine_symbol(symbol)`, `search_engine_cpp(query, tree?, subdirectory?)`,
`list_engine_modules`.

**In this studio** (code pipeline, `<STUDIO>/docs/code-pipeline.md`):

- Game C++ is written by the story's programmer agent with Write/Edit under an approved
  Implementation Plan (`/dev-story`), into `Source/<Module>/` resolved per
  `<STUDIO>/docs/code-root-resolution.md`, on the Lyra baseline. `create_cpp_class` /
  `write_cpp_file` are not a second way around the plan; use them only as that plan's tool when
  the editor template is the point.
- **The gate is `/ue-build`** (cold editor-target build + Automation tests). `live_coding_compile`
  and `project(build)` are iteration aids, like `LiveCodingToolset.CompileLiveCoding` on Epic's
  server — never the recorded build.
- `read_engine_header` / `find_engine_symbol` / `search_engine_cpp` read the editor's installed
  engine — useful evidence for `unreal-specialist`'s API Verification Service; the durable record
  is still a `/learn-engine-api` snapshot.
- Verify a new class is seen: `reflection(action="reflect_class", className=...)`, then subclass
  with `blueprint(action="create", parentClass="/Script/<Module>.<Class>")`.

## 9. Verification checklist (this channel)

- [ ] `project(get_status)` passed and names this repository's project before any write
- [ ] Every write was preceded by a read of the same target and followed by a readback
- [ ] `existed` / `updated` / `rollback` in each result were honoured
- [ ] No `feedback(submit)`; tool gaps became `/bug-report` drafts
- [ ] `execute_python` / `epic(call_tool)` calls had the approval their edit needs
- [ ] C++ changes passed `/ue-build`; Live Coding was only iteration
