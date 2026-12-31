---
name: ue-build
description: Compile with UnrealBuildTool and run Automation tests, with an error-triage loop — the build/test gate for code stories. Triggers on build, compile, UBT, compile error, link error, run tests. 中文触发：编译/构建/跑测试/编译报错/链接错误。Engine-API errors → /learn-engine-api fix.
user-invocable: true
metadata:
  provenance: §2 Live Coding limits ported from ueboxai/uebox resources/skills/ue-cpp-workflow @ dc7d643, merged 2026-10-21
  upstream-license: Apache-2.0 (ueboxai/uebox)
  argument-hint: '[compile|test|full] [test-filter or -SingleFile=path]'
  allowed-tools: Read, Glob, Grep, Bash, ask_user_question
  model: sonnet
  portability: pipeline
  source-format: claude-code-skill
  source-path: .claude/skills/ue-build/SKILL.md
---

> **DSH invocation:** `/ue-build [compile|test|full] [test-filter or -SingleFile=path]`

# UE Build — Compile & Test Verification Gate

This skill is the build/test closed loop for the code pipeline. Every code story
must pass it before `/code-review` and `/story-done`. It is also the loop
implementer agents run autonomously after writing code (where the studio template
is present, the orchestration is spelled out in `<STUDIO>/docs/code-pipeline.md`).

**Portability:** `pipeline` tier — needs a UE toolchain, not a studio doc tree.
Project and engine identity resolve at runtime (§1); §5.5's run journal is the
only studio-dependent part and degrades cleanly when the tree is absent.

**Modes:**

| Mode | Invocation | What runs |
|---|---|---|
| `compile` | `/ue-build compile` | UBT editor-target build only |
| `test` | `/ue-build test [filter]` | Automation tests only (assumes binaries fresh) |
| `full` (default) | `/ue-build` or `/ue-build full` | Compile, then tests |

---

## Activation / 何时用

- **Mandatory** —— 每个 code story 收尾时（编译 + 测试是 Done 的硬门槛）
- Trigger —— 用户贴回编译错误 / 链接错误 / 测试失败
- Trigger —— 需要确认引擎路径、跑 Automation 测试、或做单文件快速编译验证

**不适用**：蓝图资产编译错（那是编辑器侧，见对应 skill 或手工步骤）；引擎 API 语义疑问 → `/learn-engine-api`。


## 1. Resolve the project and the engine (every run)

Resolve tokens per `<STUDIO>/docs/skill-portability.md` §2 — never hardcode a
project or engine name. Same engine ladder as `/learn-engine-api` Section 1:

1. `<PROJECT>` = the directory containing the single `*.uproject`. `<UPROJECT>`,
   `<GAME_MODULE>`, `<EDITOR_TARGET>`, `<TEST_FILTER>` derive from it (§2 table).
2. `<ENGINE>`: explicit argument → `UE_SOURCE_PATH` → the project's local pin
   file if it has one (this template: `<STUDIO>/engine-reference/unreal/engine-path.local`,
   gitignored) → `.uproject` `EngineAssociation` (GUID → `HKCU\Software\Epic Games\Unreal Engine\Builds`;
   version string → `HKLM\SOFTWARE\EpicGames\Unreal Engine\<ver>` `InstalledDirectory`) → ask.
3. Validate every candidate: `<ENGINE>/Engine/Build/Build.version` must exist —
   a stale registry entry pointing at a moved directory is a real, observed case.
   Read its `MajorVersion`/`MinorVersion` as the **actual** version.
4. Cross-check against the project's pinned version if it records one (this
   template: `<STUDIO>/engine-reference/unreal/VERSION.md`). On mismatch, warn and
   ask before building. No pin file → skip this step, don't block.

All commands run from `<PROJECT>`. Quote all paths (both roots can contain spaces).

## 2. Pre-flight checks

- **Editor running?** `tasklist | findstr /i UnrealEditor` — if the editor has
  this project open, binaries are locked and the link step will fail. Warn:
  "UnrealEditor is running. Close it, or use Live Coding (Ctrl+Alt+F11) inside
  the editor instead of a cold build." Ask before proceeding.
  If the session is connected to the editor through Epic's MCP server and
  `LiveCodingToolset` is listed, iterate with `LiveCodingToolset.CompileLiveCoding`
  (`ue5-mcp` §0.3) instead of asking the user to press the shortcut — it blocks
  until the compile finishes and returns the compiler diagnostics, which feed the
  same triage loop (§4). Tests can run in the same editor through
  `AutomationTestToolset` (`ue-toolset-authoring` §6.2). Neither replaces this
  gate: a Live Coding patch is not the editor-target build, so the gate's verdict
  still needs §3 and §5 with the editor closed — report the gate as not run, not
  passed, until they have.
  **What a Live Coding patch cannot carry** (it may report success while the old
  class layout or old defaults stay live, or crash later): adding / removing /
  changing `UPROPERTY` / `UFUNCTION` / `USTRUCT` fields / `UENUM` entries, member
  variables or virtual functions, a new parent class, **constructor default
  values**, a brand-new module, and new module dependencies. Those need the
  editor closed and a full build. Function bodies outside constructors and
  non-reflected inline code patch fine. Changed constructor defaults never reach
  placed instances or Blueprint subclasses that already override the value —
  check the instance, not the source. When the Live Coding path gives only "it
  failed", the file and line are in UnrealBuildTool's `Log.txt`; if they can't
  be read, do a full build rather than guess the line.
- **Dirty generated files:** do NOT delete `Intermediate/` as a first resort.
  Only suggest a clean rebuild after two failed iterations with unexplainable
  stale-header errors.

## 3. Compile

**Full editor-target build:**

```
"<ENGINE>\Engine\Build\BatchFiles\Build.bat" <EDITOR_TARGET> Win64 Development -Project="<PROJECT>\<UPROJECT>" -WaitMutex
```

**Fast iteration — single translation unit** (use while fixing one file; ~10x
faster than a full build, catches compile errors but NOT link errors):

```
"<ENGINE>\Engine\Build\BatchFiles\Build.bat" <EDITOR_TARGET> Win64 Development -Project="<PROJECT>\<UPROJECT>" -SingleFile="<PROJECT>\<SOURCE_ROOT>\Private\<File>.cpp" -WaitMutex
```

Finish every fix loop with one full build — `-SingleFile` skips linking.

Set the Bash timeout generously: first builds can take many minutes; incremental
builds of a few files usually complete in 1–3 minutes.

## 4. Error triage loop (max 3 iterations)

Parse output for `error C`, `error LNK`, `Error:` lines. Classify each:

| Pattern | Class | Action |
|---|---|---|
| `C1083` cannot open include | Missing include path / module | Check the header's module; add to `PublicDependencyModuleNames` in `<SOURCE_ROOT>/<GAME_MODULE>.Build.cs` if missing |
| `LNK2019` / `LNK2001` unresolved external | Missing module dependency, or engine class lacking `MODULE_API` export | Add module to Build.cs; if the engine symbol is not exported, you cannot link it — find an exported alternative |
| `C4996` deprecated | Engine API drift | Apply the `/learn-engine-api` **fix** protocol: read the `UE_DEPRECATED(5.x, "...")` message in the engine header, use the replacement it names |
| Signature mismatch / no member named X on engine type | Engine API drift (post-cutoff change) | `/learn-engine-api` fix protocol: open the real header under `<ENGINE>`, confirm the current signature, update project code. Record the finding in the project's engine-reference library if it keeps one |
| Errors in project-only code | Project bug | Fix directly, respecting the approved implementation plan |
| `GENERATED_BODY` / UHT errors | Reflection markup | Fix UPROPERTY/UFUNCTION/UCLASS markup; check `#include "<File>.generated.h"` is the LAST include |

Rules:
- Fix, rebuild (prefer `-SingleFile` on the offending TU, full build to confirm).
- **Never** fix an engine-API error by guessing an alternative API from memory —
  read the header first (verify-before-write rule).
- After 3 failed iterations: STOP. Report remaining errors with your analysis
  and the exact header evidence gathered. Do not thrash.

## 5. Run Automation tests

```
"<ENGINE>\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" "<PROJECT>\<UPROJECT>" -ExecCmds="Automation RunTests <FILTER>; Quit" -TestExit="Automation Test Queue Empty" -unattended -nopause -nosplash -nullrhi -log -abslog="<PROJECT>\Saved\Logs\AutomationRun.log" -ReportExportPath="<PROJECT>\Saved\Automation\Reports"
```

- Default `<FILTER>`: `<TEST_FILTER>` — the project's Automation namespace prefix,
  which defaults to `<GAME_MODULE>` (confirm by grepping `IMPLEMENT_.*AUTOMATION_TEST`
  for the first dotted segment; a project that records a testing convention wins over
  the default). A story's plan may narrow it, e.g. `<TEST_FILTER>.Combat.ComboWindow`.
- Result parsing: exit code, then `Saved/Automation/Reports/index.json`
  (`succeeded` / `failed` counts), then grep the log for
  `Test Completed. Result={...}` lines for per-test detail.
- A failing test goes through the same triage loop (max 3 iterations): read the
  failure message, fix code or test, re-run the narrowed filter, finish with the
  full filter.

## 5.5 Quality Gates — 代码化判据（不是嘱咐）

每道门是**可计算的判据 + 阈值 + 未过时的固定动作**。不满足就不是"注意一下"，是不能往下走。
Spec（模板在场时）: `<STUDIO>/docs/run-journal.md` §3.

| 门 | 怎么算 | 阈值 | 未过 |
|---|---|---|---|
| `compile` | UBT 退出码；`error C` / `error LNK` 计数 | **0 错误** | 按 §4 分类表修 → 重编，`iteration++` |
| `tests` | `Saved/Automation/Reports/index.json` → `succeeded / (succeeded + failed)` | **100%** | 同一循环修 → 重跑，`iteration++` |
| `api-verified` | plan §4 里状态仍为 `PENDING` 的条数 | **0** | 读真实头文件核实；核实不了 → `blocked` |
| `scope` | 本次改动文件 ∩ plan §7 Out of Scope | **0 越界** | **停并索批**。越界改动永不自动放行 |

`iteration` 上限 **3**。用完即终态 —— **不是继续试**：停手，输出剩余错误 + 已取得的头文件证据，交回用户。
这条把 `code-pipeline.md` 的 invariant「never thrash」从散文变成可判定条件。

**为什么 `tests` 是 100% 而不是 80 分**：编译和自动化测试是二值的。7/8 通过不是 87 分，是"有一个 bug"。
分数门只适合连续量，别把二值门做成打分门。

每次判门后追加一行 journal（run-id 用 story-id）。**这一段是 `studio` 层依赖**——
工程没有 `production/` 树时跳过记账，门本身照判不误：

```bash
mkdir -p production/runs && printf '%s\n' \
 "{\"ts\":\"$(date -u +%Y-%m-%dT%H:%M:%SZ)\",\"run\":\"<STORY-ID>\",\"phase\":\"VERIFY\",\"event\":\"gate\",\"gate\":\"compile\",\"result\":\"PASS\",\"iteration\":2}" \
 >> "production/runs/<STORY-ID>.run.jsonl"
```

续跑时先读 journal 末尾：某道门已记 `PASS` 且相关文件 mtime 未变 → **直接过，不重跑**。
文件变了才重跑。这是省一次冷编译（数分钟）的地方。

## 6. Report format

```
## Build Verification: [story or feature]

| Gate | Result | Detail |
|---|---|---|
| Compile (<EDITOR_TARGET> Win64 Development) | PASS/FAIL | [N errors fixed in M iterations] |
| Tests (filter: [F]) | PASS/FAIL | [X passed / Y failed / Z skipped] |

**Errors fixed**: [file — error class — one-line fix] per iteration
**Engine API findings**: [None] or [API — what changed — recorded in modules/*.md]
**Unresolved**: [None] or [remaining errors + analysis]
```

Persist engine-API findings: if the project keeps an engine-reference library
(this template: `<STUDIO>/engine-reference/unreal/modules/[module].md`), append
anything learned from headers during triage so the next story doesn't
rediscover it. No such library → report the finding in the summary instead.

## Verification Checklist

- [ ] 引擎路径本次运行**重新解析过**（不是照抄 `engine-path.local`），且 `Build.version` 与项目 pin 的版本一致
- [ ] 编译前确认编辑器未占用目标 DLL（`tasklist | findstr /i UnrealEditor`）
- [ ] 没有把删 `Intermediate/` 当第一手段
- [ ] 错误修复迭代**未超过 3 轮**；超了就停下报告，不继续猜
- [ ] 没有任何一处引擎 API 错误是「凭记忆换个 API 试试」修掉的 —— 每处都追到了引擎源码
- [ ] Automation 测试跑了对应 filter，结果如实记录（失败就说失败，附输出）
- [ ] 报告用了正文 §6 的格式，包含编译结果 + 测试结果两段


## Guardrails

- This skill never edits gameplay logic beyond what an error fix requires; scope
  is governed by the story's approved implementation plan.
- No `Intermediate/`, `Binaries/`, `DerivedDataCache/` commits — already
  gitignored; never suggest un-ignoring them.
- If the build reveals the approved plan was wrong (e.g. a planned engine API
  does not exist), stop and surface it — the plan gets amended with user
  approval, then implementation resumes.
