# Blueprint & AnimBP distillation over MCP / 蓝图与动画蓝图蒸馏

> **Provenance.** Written for this template on 2026-11-03 from seven upstream repositories,
> each cloned and read at the commit below (README, plugin descriptor, licence, and the source
> files cited). Nothing was run against an editor. Record:
> `<STUDIO>/engine-reference/unreal/mcp-blueprint-introspection-merge.md`.
>
> 2026-11-03 依据 7 个上游仓库（逐一克隆、按下表提交阅读源码）整理；均未在编辑器中实机运行。

**Use this when** an agent must *read* a Blueprint, Animation Blueprint, Chooser Table or
Behavior Tree as text — to document it, port it to C++, review it, or rebuild it — and then
*prove* a rebuild matches. Writing graphs is covered elsewhere: `blueprint-graph-editing.md`
(Epic), `ue-mcp-blueprint.md` (ue-mcp), `vibeue.md` (VibeUE `AnimGraphService`).

用途：让 agent 把蓝图 / 动画蓝图 / Chooser 表 / 行为树**读成文本**（写文档、转 C++、评审、复刻），
并**证明**复刻结果与原件一致。

## 1. The loop / 闭环

```text
 1 READ      dump the source asset (text or JSON)            ── read-only, any channel below
 2 DISTILL   turn the dump into a spec (GDD, ADR, C++ plan)  ── agent work, no editor
 3 REBUILD   author the asset from the spec                  ── one mutating channel, user-approved
 4 RE-DUMP   dump the rebuilt asset with the SAME tool as 1
 5 DIFF      python3 -I $DSH_UE_STUDIO_ROOT/tools/anim-dump/dump_diff.py anim|chooser <step1> <step4>
```

Step 5 is the proof. A rebuild with no re-dump is an assertion, the same way a parse check is
not a run (`<STUDIO>/docs/coding-standards.md`). `dump_diff.py` prints differences and exits
1 when there are any, 0 when there are none, and **2 = NOT ASSESSED** when a file is not a dump
or the comparison was partial (truncated Chooser rows, members the engine lacks — each named on
a `! PARTIAL` line). Exit 2 is not a pass. It does not judge differences — a renamed state may
be intended. Show the lines
to the user. Save both dumps next to the story's evidence when the rebuild is a story.

Always dump steps 1 and 4 with the **same** tool and engine version: two tools format the same
graph differently, and the diff then reports formatting, not structure.

## 2. Which tool reads what / 能力矩阵

✔ = reads it · ✎ = also writes it · — = no · (n) = note below

| Reads | BlueprintDumpTool `DumpAnimBP`/`DumpBP` | `anim-dump` MCP tools | VibeUE (Epic channel) | EngineWire `unreal` | BlueprintSerializer | Json2AnimBP |
|---|---|---|---|---|---|---|
| Variables, defaults, flags | ✔ | ✔ (via DumpBP) | ✔ `ListVariables`, `GetVariableInfo` | ✔ ✎ | ✔ (replication, specifiers) | — |
| Components (C++ + BP), CDO overrides vs parent | ✔ | ✔ | ✔ `GetComponentHierarchy` | ✔ ✎ | ✔ `classDefaultValueDelta` | — |
| Function signatures | ✔ | ✔ | ✔ `GetFunctionInfo`, `GetFunctionParameters` | ✔ | ✔ | — |
| EventGraph exec chains | ✔ (walked, expressions resolved) | ✔ | ✔ `GetNodesInGraph`, `GetConnections` | ✔ ✎ `read_graph_as_code` (1) | ✔ exec + data edges | — |
| AnimGraph pose chain | ✔ | ✔ | ✔ `ListGraphs` | ✔ ✎ | — | (2) |
| State machines: states, entry, transitions + rules, blend, priority | ✔ (rule expressions rebuilt) | ✔ | ✔ ✎ `ListStateMachines`, `GetStateTransitions` | ✎ `edit_anim_graph` | — | — |
| Linked anim layers, cached poses | ✔ | ✔ | partial | — | — | — |
| **Chooser Tables** | generic property diff only (3) | ✔ `dump_chooser_table` | — | — | — | — |
| Behavior Tree / Blackboard | ✔ | ✔ (via DumpBP) | ✔ ✎ `BehaviorTreeService` | ✎ `manage_behavior_tree` | — | — |
| Whole folder + manifest | ✔ `DumpBPFolder` | — | — | — | ✔ `BP_SLZR` export-all | — |
| Engine range | 5.4–5.8 (version guards in source) | 5.4–5.8 (written, unbuilt) | 5.8+ | 5.0–5.8 | "5.5+" (README) | any (offline) |

(1) EngineWire prints a graph as an S-expression and can write one back
(`write_graph_from_code` — `destructive`, needs an explicit consent grant).
(2) Json2AnimBP goes the other way: JSON → paste text for five AnimGraph node types (§4.7).
(3) `DumpBP` on a Chooser Table falls to its generic dumper: properties that differ from
defaults, containers exported flat. `dump_chooser_table` exists to fill this gap.

## 3. Picking the route / 选路

1. **Any pin, editor open, no MCP at all** — install `<STUDIO>/tools/unreal-plugins/BlueprintDumpTool`
   (`bash <STUDIO>/tools/mcp/setup-mcp.sh blueprint-dump`),
   type `DumpAnimBP /Game/…/ABP_X` in the editor console, then `Read`
   `<project>/Saved/AnimBPDumps/ABP_X_Dump.txt`. Cheapest route; the user can run it.
2. **Pin ≥ 5.8, Epic channel on** — same plugin, driven by Epic's Python tool:
   `unreal.SystemLibrary.execute_console_command(None, "DumpAnimBP /Game/…/ABP_X")`, then read
   the file. With **VibeUE** installed, `AnimGraphService` / `BlueprintService` return the
   same facts as structured values and can write them back (`vibeue.md`).
3. **Pin 5.4–5.7, or a Chooser Table** — the `anim-dump` channel: chongdashu/unreal-mcp plus the
   studio extension, installed by `bash <STUDIO>/tools/mcp/setup-mcp.sh blueprint-dump` then
   `bash <STUDIO>/tools/mcp/setup-mcp.sh anim-dump` (what each step does: `<STUDIO>/tools/anim-dump/INSTALL.md`). Its `dump_chooser_table` is the only
   structured Chooser reader in the studio. Until `INSTALL.md` step 6 passes, call it
   **UNTESTED**.
4. **No editor** — `/ue-uasset-forensics` (offline `.uasset` reading, `blueprint-reader`).
   Less complete: no reconstructed transition rules.
5. **Another server** (EngineWire, Flux-Point fork, BlueprintSerializer as an exporter) — only
   through an ADR, per `mcp-server-landscape.md` § Choosing.

Rule 4 of `mcp-server-landscape.md` still holds: one mutating channel per editor. Reading
through two channels at once is fine; step 3 (REBUILD) uses one.

## 4. The seven upstreams / 七个上游

### 4.1 ChiR24/Unreal_mcp → EngineWire — `@ 1f64129` (0.6.0, 2026-10-30) · MIT

In-editor C++ plugin `EngineWire` serving MCP itself (HTTP `127.0.0.1:3000/mcp`, or stdio via the
npm package `unreal-engine-mcp-server`). **One public tool, `unreal`, with four operations
`search` / `describe` / `execute` / `configure`**; 482 capabilities in 23 internal groups
(`docs/action-reference.generated.md`, catalog `6379eb865ac7be21`). Read capabilities relevant
here: `blueprint.inspect_graph` (`get_graph_details`, `get_node_details`, `get_pin_details`,
`list_node_types`), `blueprint.read_graph_as_code`, `inspect.get_blueprint_details`,
`animation_physics.get_animation_info`, `material.get_material_info` (node chains, connected
subgraphs). Every capability carries an effect (`read`/`write`/`destructive`) and a required
scope; destructive calls need a consent grant. No Chooser support (grep of the plugin source).
Not wired; see `mcp-server-landscape.md`.

### 4.2 chongdashu/unreal-mcp — `@ 4e5f00d` (2025-04-22) · MIT (README; no LICENSE file)

Python FastMCP server (`Python/unreal_mcp_server.py`, Python 3.12+, `uv`) ↔ C++ plugin
`UnrealMCP` on TCP `127.0.0.1:55557`, no auth, one connection per command, a reply is complete
when it parses as JSON. The C++ side is a string dispatch in
`UUnrealMCPBridge::ExecuteCommand` that hands each command to a handler class
(`FUnrealMCP*Commands::HandleCommand`) **on the game thread**; the Python side is one
`register_*_tools(mcp)` module per handler. That shape is why it is the studio's extension
host: a new handler plus one `else if` plus one Python module adds a tool. Upstream sample
project is UE 5.5. The studio's `RonildoBraga/unreal-mcp` row in the landscape is a fork of it.
**Wired as the `anim-dump` channel** with the studio's handler (§5).

### 4.3 Flux-Point-Studios/unreal-mcp — `@ efab758` (2026-03-05) · MIT

A **single-commit snapshot of ChiR24's server at 0.5.18** (same npm name, its plugin still
called `McpAutomationBridge` 0.1.1, WebSocket automation port `8091`, UE 5.0–5.7, 36
action-dispatch tools including `manage_blueprint`, `manage_behavior_tree`, material and
Niagara graph editing), plus one addition: an `observe` tool with C++ runtime telemetry.
**Trap:** its README's `npx unreal-engine-mcp-server` installs **ChiR24's** published package,
not this fork — to run the fork you build it from the clone. Optional GraphQL endpoint
(`GRAPHQL_ENABLED`, port 4000) is off by default; keep it off. Not wired: EngineWire (4.1)
is its maintained successor.

### 4.4 kevinpbuckley/VibeUE — `@ 4b0486e` (plugin 5.0) · MIT

Already vendored at this exact commit (`<STUDIO>/tools/unreal-plugins/VibeUE`, `vibeue.md`); head was
re-checked on 2026-11-03 and has not moved. For introspection the relevant services are
`UBlueprintService` (info, variables, functions + parameters, components, graphs, nodes,
pins, connections, focused-graph context) and `UAnimGraphService` (graphs, state machines,
states, transitions, used sequences, skeleton, preview mesh, plus authoring and
`ValidateStateMachine`). No Chooser service.

### 4.5 knight-scripts/ue5-blueprint-dump-tool — `@ 64a0199` (2026-10-01) · MIT

Editor-only plugin `BlueprintDumpTool`, **vendored** at `<STUDIO>/tools/unreal-plugins/BlueprintDumpTool`
(unchanged). Console commands `DumpAnimBP`, `DumpBP` (dispatches by asset class: Blueprint,
DataAsset, BehaviorTree, Blackboard, curves, DataTable, user struct/enum, else a generic
property diff) and `DumpBPFolder <path> [-recursive] [-filter=Class]` (mirrored tree +
`_manifest.txt` of `dumped` / `skipped (reason)`). Output is **plain text by design** (its
`IMPROVEMENT_PLAN.md` dropped JSON). Transition rules are rebuilt as expressions
(`!bHasMovementInput && Speed < 10.0`), a transition with no recoverable rule prints
`(unresolved)`, never a guess. Read-only: no `Modify`, no save. Known gaps (its README):
Property Access deep paths, montage notify tracks, node positions, blend profiles.
Its dumper classes are not exported, so other modules drive the console commands.

### 4.6 Jinphinity/BlueprintSerializer — `@ 38e666b` (1.0.0, 2026-03-03) · **no licence file**

Editor plugin serialising Blueprints to JSON for C++ conversion: identity, class specifiers,
CDO defaults and deltas, `detailedVariables[]` (with replication condition, RepNotify,
specifiers), functions, components, and graphs with separate `execution` and data flows
(`ContextSystem/SCHEMA_REFERENCE.md`). Console `BP_SLZR.*` (`Serialize`, `GenerateContext`,
`ValidateConverterReady`, `RunRegressionSuite`). Depends on ControlRig + RigVM. **Not
vendored and not to be copied:** the README says "See LICENSE file" but none exists, so no
licence is granted. A project may install it from upstream after the user reads its terms.
Idea kept: a schema doc for the export, and a regression baseline that gates the exporter
itself — `dump_chooser_table` emits `schema: studio.chooser-dump/1` for the same reason.

### 4.7 JohnnYoru/Json2AnimBP — `@ b0b94d3` (2026-03-02) · MIT (icon: Icons8 licence)

A PyQt6 desktop app (one 773-line script). **Narrower than its name:** it reads a JSON array
of exported objects (`[{ "Type": …, "Properties": { "AnimGraphNode_ModifyBone_…": {…} } }]`,
the shape asset-export tools write for a compiled AnimBP class), and emits Unreal
**clipboard paste text** (`Begin Object Class=/Script/AnimGraph.AnimGraphNode_… End Object`)
for exactly five node types — `ModifyBone`, `Constraint`, `LayeredBoneBlend`, `SpringBone`,
`KawaiiPhysics` (needs that third-party plugin) — optionally chained through their pose pins.
Pasting into the AnimGraph is the import. It does **not** rebuild state machines, transitions
or any other node, and it does not read the formats in §2. Use it as the REBUILD step only
for those five node types, then run steps 4–5 as usual. Paste is a mutation: user approval
first. Only on assets the project has the rights to.

## 5. The studio's `anim-dump` channel / 工作室扩展

`<STUDIO>/tools/anim-dump/` (README there). Three read-only TCP commands added to chongdashu's plugin:

| Tool | Does | Returns |
|---|---|---|
| `dump_anim_bp(asset_path, max_chars=200000)` | runs `DumpAnimBP`, reads the file it wrote | `text`, `dump_file`, `line_count`, `truncated` |
| `dump_blueprint(asset_path, max_chars=200000)` | runs `DumpBP` | same |
| `dump_chooser_table(asset_path, recursive=false, max_rows=500, max_depth=8)` | walks a `UChooserTable` by reflection | JSON `studio.chooser-dump/1`: `properties` (`ContextData`, `ResultType`, `OutputObjectType`, `ColumnsStructs`, `ResultsStructs`, `DisabledRows`, `FallbackResult`, `NestedChoosers`, …), `missing_properties`, `columns[]` (struct + `row_value_property`), `rows[]` (result struct + fields + one cell per column + disabled), `nested_choosers`, `nested_dumps` when recursive |

Design rules it follows, worth copying into any dump command:

- **Delete the old output before regenerating it**, then fail if no new file appears — a dump
  tool that can return yesterday's file is worse than none.
- **Report what the engine lacks instead of guessing.** Members are looked up by name; one the
  pinned engine does not declare is listed in `missing_properties`. No Chooser header is
  included, so the command compiles without the plugin and fails at run time with a clear
  message when it is off.
- **A row view beside the raw view.** Chooser cells live in per-column arrays; the dump zips
  them into rows (the way the editor shows the table) and says which array it used.
- **Bounded output.** `max_rows`, `max_depth`, `max_chars`, nested tables capped at 64; real
  totals are always reported (`row_count`, `char_count`) so truncation is visible.

## 6. Checklist / 检查清单

- [ ] Steps 1 and 4 dumped with the same tool on the same engine version
- [ ] `dump_diff.py` output shown to the user; every difference accepted or fixed
- [ ] `(unresolved)` transition rules and `missing_properties` entries raised, not silently dropped
- [ ] REBUILD went through one mutating channel, with the user's approval of the change list
- [ ] `anim-dump` channel: `INSTALL.md` step 6 passed before its output was trusted
- [ ] BlueprintSerializer not copied into the repository (no licence)
