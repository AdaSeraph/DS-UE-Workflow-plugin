# MCP 蓝图内省合入记录 / MCP Blueprint Introspection Merge Record

本文记录 2026-11-03 一次 MCP 能力升级的**来源、去向、转换、未吸收部分及原因、未验证项，以及跟进上游的方法**。
用户指示（2026-11-03）：用下列 7 个仓库强化工作室的 MCP 能力——蓝图 / 动画蓝图内省、
EventGraph 解析、DumpAnimBP / DumpChooserTable 反射指令暴露为 MCP Tool、导出为结构化文本 / JSON、
以及把蒸馏结果反向生成回动画蓝图做验证。

Provenance, destination map, what was left out and why, what is unverified, and how to re-sync.

## 1. Upstreams read / 读取的上游

Each was cloned with `git clone --depth 1` into a scratch directory on 2026-11-03 and read
(README, descriptor, licence, the source files named below). **No upstream was built or run
against an editor.**

| Upstream | Commit (date) | Licence | Read |
|---|---|---|---|
| `ChiR24/Unreal_mcp` (EngineWire) | `1f64129` (2026-10-30), 0.6.0 | MIT | README, `docs/action-reference.generated.md`, `plugins/EngineWire` (grep for Chooser: none) |
| `chongdashu/unreal-mcp` | `4e5f00d` (2025-04-22) | MIT per README; **no LICENSE file** | `UnrealMCPBridge.cpp/.h`, `MCPServerRunnable.cpp`, `Commands/*`, `Python/unreal_mcp_server.py`, `Python/tools/*.py`, `UnrealMCP.Build.cs` |
| `Flux-Point-Studios/unreal-mcp` | `efab758` (2026-03-05), single commit | MIT | README, `package.json` (name `unreal-engine-mcp-server` 0.5.18), `McpAutomationBridge.uplugin` |
| `kevinpbuckley/VibeUE` | `4b0486e` (2026-10-31) | MIT | head compared with the vendored copy (identical commit); `UBlueprintService.h`, `UAnimGraphService.h` |
| `knight-scripts/ue5-blueprint-dump-tool` | `64a0199` (2026-10-01) | MIT, © 2026 knight-scripts | whole repository (4,777 lines C++) |
| `Jinphinity/BlueprintSerializer` | `38e666b` (2026-03-03), 1.0.0 | **none** (README points to a LICENSE file that does not exist) | README, `.uplugin`, `ContextSystem/SCHEMA_REFERENCE.md`, grep of `BlueprintAnalyzer.cpp` |
| `JohnnYoru/Json2AnimBP` | `b0b94d3` (2026-03-02) | MIT (icon: Icons8 licence) | whole repository (`src/Json2AnimBP.py`, 773 lines) |

## 2. Where each piece went / 去向

| Upstream | Destination | Form |
|---|---|---|
| knight-scripts BlueprintDumpTool | `<STUDIO>/tools/unreal-plugins/BlueprintDumpTool/` | **vendored unchanged** (`.uplugin`, `Source/`, `README.md`, `IMPROVEMENT_PLAN.md`, `LICENSE`); row in `<STUDIO>/tools/unreal-plugins/README.md` |
| chongdashu/unreal-mcp | `<STUDIO>/tools/anim-dump/mcp-extension/` + `INSTALL.md` | **not vendored**; the studio wrote a handler (`FUnrealMCPAnimDumpCommands`) and a FastMCP module for its extension points; new MCP channel `anim-dump` in `<STUDIO>/docs/workflow-skill-map.md` |
| all seven | `<STUDIO>/skills/ue5-mcp/references/blueprint-distillation.md` | facts restated in the studio's words, capability matrix, route per pin, the rebuild-verify loop |
| EngineWire, chongdashu, Flux-Point, BlueprintDumpTool, BlueprintSerializer, Json2AnimBP | `<STUDIO>/skills/ue5-mcp/references/mcp-server-landscape.md` | new / updated rows in *At a glance* and *Security notes*; choosing rule 4 |
| Json2AnimBP + BlueprintSerializer (ideas) | `<STUDIO>/tools/anim-dump/dump_diff.py` | the "reverse validation" the user asked for, done as re-dump + structural diff (§4) |

Studio-authored, new: `<STUDIO>/tools/anim-dump/` (README, INSTALL, C++ handler, Python tools,
`dump_diff.py`, `tests/test-dump-diff.sh` + fixtures). Pointers added to `/ue5-mcp` (Activation,
references list, checklist, version 3.7.0), `/ue-animation-system`, `/ue-gasp-motion-matching-data`.
Agents operating the channel (derived by `gen-wiring.sh`): `ue-animation-specialist`,
`ue-blueprint-specialist`, `tools-programmer`.

## 3. Left out, and why / 未吸收

- **BlueprintSerializer source** — no licence is granted. Only facts about it are recorded; a
  project installs it from upstream after reading its terms.
- **Flux-Point fork** — a snapshot of ChiR24 0.5.18 whose successor (EngineWire 0.6.0) is
  already in the landscape. Recorded with its `npx` trap.
- **EngineWire and VibeUE as new channels** — EngineWire stays "not wired" (ADR required, as
  before); VibeUE is already vendored at the current head.
- **Json2AnimBP** — five node types, a desktop GUI, an input format no studio tool produces; not
  vendored. Documented as a narrow REBUILD helper.
- **A JSON form of the AnimBP dump** — BlueprintDumpTool's author dropped JSON on purpose; the
  studio diffs its text structurally instead of re-implementing the dumper.
- **`setup-mcp.sh anim-dump`** — not added on 2026-11-03 (first pass); **added later the same day**
  at the user's request, together with `blueprint-dump` and the one-command
  `<STUDIO>/tools/mcp/install-studio-mcp.sh`. The concern that held it back is answered in the script: the
  clone is pinned to `4e5f00d` (a clone at another commit is refused), `<STUDIO>/tools/anim-dump/patch-host.mjs`
  refuses any drifted anchor before writing, `UnrealMCP` is never enabled without its folder, and
  the closing lines name the build gate and INSTALL.md step 6 — the channel stays UNTESTED until then.

## 4. "Reverse validation" / 反向验证的取舍

The request named Json2AnimBP as the tool that turns distilled JSON back into an AnimBP for
verification. Read at `b0b94d3`, it emits paste text for five node types only and reads a
different JSON shape, so it cannot verify a distilled AnimBP. The studio's verification is
therefore format-independent: rebuild by any channel, **re-dump with the same tool, then
`dump_diff.py`**. Its exit 2 (NOT ASSESSED) covers a non-dump input and a partial Chooser
comparison, so a failed read can never look like a match (`<STUDIO>/rules/skill-authoring.md`).
The test suite was watched failing on two mutations (header parsing, non-dump guard) before
being trusted.

## 5. Unverified / 未验证

| Item | State | What verifies it |
|---|---|---|
| `FUnrealMCPAnimDumpCommands` C++ | written, **not compiled** (no engine in the authoring session) | `/ue-build` in a project, then `<STUDIO>/tools/anim-dump/INSTALL.md` step 6 |
| `anim_dump_tools.py` | written, not run against the server | same smoke check |
| `dump_chooser_table` member names (`ColumnsStructs`, `ResultsStructs`, `DisabledRows`, `FallbackResult`, `NestedChoosers`, `RowValues`) | **source-verified 2026-11-03 against UE 5.8.4** (`D:/UE_5.8`, `Plugins/Chooser/Source/Chooser/Public/Chooser.h` and `*Column.h`): all present on `UChooserTable`. One bug found and fixed: `FBoolColumn` stores its cells in `RowValuesWithAny` and keeps `RowValues_DEPRECATED` first in declaration order, so the old "`RowValues`, else first array" lookup read the empty deprecated array — the lookup now tries `RowValuesWithAny`, then `RowValues`, and never falls back to a `*_DEPRECATED` array | still needs step 6.2 (the C++ is not compiled) |
| BlueprintDumpTool | upstream's own verification (GASP, ALS-Refactored, five projects); not rebuilt here | build once in the project |
| `dump_diff.py` | **tested**: `bash <STUDIO>/tools/anim-dump/tests/test-dump-diff.sh` (24 checks) | — |

## 6. Re-sync / 跟进上游

1. `git clone --depth 1` each upstream into an empty scratch directory; compare heads with §1.
2. BlueprintDumpTool: replace `<STUDIO>/tools/unreal-plugins/BlueprintDumpTool/` with the new head's files
   (unchanged), update the commit in `<STUDIO>/tools/unreal-plugins/README.md`, the landscape row and §1
   here; re-run `INSTALL.md` step 6 in a project — its output path or command names feed
   `dump_anim_bp`, and the text format feeds `dump_diff.py` (re-run its tests on a fresh dump).
3. chongdashu: if `ExecuteCommand`'s dispatch or the `{success, data}` envelope changes, update
   `INSTALL.md` §3 and `_call` in `anim_dump_tools.py`.
4. Others: re-read README / licence, update the landscape row and `blueprint-distillation.md` §4.
