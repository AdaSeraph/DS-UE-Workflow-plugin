---
name: code-review
description: Architectural code review — coding standards, SOLID, testability, performance concerns.
user-invocable: true
metadata:
  argument-hint: '[path-to-file-or-directory]'
  allowed-tools: Read, Glob, Grep, Bash(git log *), Agent, AskUserQuestion, Bash(bash "*/.claude/skills/code-review/../../hooks/yaml-helper.sh" resolve_config *)
  model: sonnet
  portability: studio
  source-format: claude-code-skill
  source-path: .claude/skills/code-review/SKILL.md
---

> **DSH invocation:** `/code-review [path-to-file-or-directory]`

> **DSH preflight — run this before continuing.** DSH does not execute Claude Code's shell preludes when a skill loads. Run the command below with the shell tool and use its output wherever this skill refers to resolved values.
>
> ```bash
> bash "$DSH_UE_STUDIO_ROOT/hooks/yaml-helper.sh" resolve_config --keys automation
> ```

# Code Review



Every `AskUserQuestion` call follows `<STUDIO>/docs/automation-modes.md`
(collaborative asks always · guided major-only · autonomous logs and proceeds;
`automation_always_ask` categories always prompt).

## Insufficient input — check this before producing any report

**If the inputs this skill needs do not exist, the answer is "could not run" —
not a filled-in report.** Check first, and stop if the check fails.

1. List the inputs this skill reads (data files, prior reports, profiler output,
   test results, registries, source code).
2. For each, record `FOUND` or `ABSENT` — not "assumed present".
3. If any input required for a section is ABSENT, that section is
   **`NOT ASSESSED — NO DATA`**. Do not estimate it, do not infer it from an
   adjacent artifact, and do not leave a mandated cell to be filled by whoever
   reads the template next.
4. If **every** required input is ABSENT, stop and report
   **`NOT ASSESSED — NO DATA`** as the whole verdict, naming what was missing and
   which skill produces it.

**A verdict of `NOT ASSESSED` is a success.** It is the correct, useful answer to
"what does the data say?" when there is no data. The failure mode this prevents is
specific: a report whose verdict enum has no "could not run" state produces
**false clean passes** — an asset audit returning COMPLIANT on a project with no
assets and no standards, or a performance profile reporting ">99% headroom against
a 16.67ms budget" with zero profiler data and no budget ever set.

**Absence of evidence is never evidence of absence.** A scan that finds no
matches because there are no files to scan has not verified anything. Say which of
the two happened — a reader cannot tell from a green result.

---

## Phase 1: Load Target Files

Read the target file(s) in full. Read <STUDIO>/STUDIO.md for project coding standards.

---

## Phase 2: Identify Engine Specialists

Read the `specialists` block from `project.yaml`; if it is absent, fall back to the `## Engine Specialists` section of `<STUDIO>/docs/technical-preferences.md`. Note:

- The **Primary** specialist — `unreal-specialist` (from `engine.name: Unreal`); used for architecture and broad engine concerns
- The **Language/Code Specialist** — `specialists.code` — used when reviewing the project's primary language files
- The **Shader Specialist** — `specialists.shader` — used when reviewing shader files
- The **UI Specialist** — `specialists.ui` — used when reviewing UI code

**A value of `null` means UNSET — treat that key as absent and skip its
specialist. Never spawn it as an agent name.** The v1.0 migration writes `null`
for any specialist the legacy file did not name, and it writes the whole block
whenever *one* member is set — so a project that configured only its code
specialist carries `shader: null` and `ui: null`. The config reader returns the
four-character string `"null"` for these, which is not empty and therefore reads
as configured. `null`, empty, and missing are the same state here.

**Unreal knowledge skills.** Match the work against the *Trigger* column of
`<STUDIO>/docs/ue-skill-map.md` and apply its § Selection rules: pass the
matching `/ue-*` skill paths (at most 3) to the agents spawned here, add a
selected skill's owner if it is not already spawned, and print
`Knowledge skills: <list>` — or `Knowledge skills: none matched`.
For a review, the owner of each selected skill reviews the files in its domain
(e.g. `ue-gas-specialist` for ability code) against that skill's patterns.
**The Lyra architecture is a review item:** gameplay code built outside it — a pawn
without the modular init chain, a GameMode subclass per mode instead of an
Experience, abilities outside GAS or granted outside ability sets, `BindAction` for
abilities, `AddToViewport` screens, non-fragment items, or an edit to `LyraGame`
that a subclass or GameFeature action could have made — is a finding
(`code-pipeline.md` § Lyra baseline). On a route-B project, new code must build on
the classes the class map names (`docs/architecture/lyra-baseline.md`), not on a
second copy of them. There is no ADR opt-out to accept; report the
Lyra pattern that should have been used.

If no engine is configured (no `engine.name` in `project.yaml`, and `technical-preferences.md` reads `[TO BE CONFIGURED]` or is missing), skip engine specialist steps. **Record ``Engine validation: NOT ASSESSED — no engine configured (`engine.name` unset in `project.yaml`)`` in this run's output.** A skipped check that says nothing is indistinguishable from a check that passed; the reader cannot tell engine guidance was never sought.

---

## Phase 3: ADR Compliance Check

**Argument:** `/code-review [file(s)]` may optionally include a story file path as the last argument (e.g., `/code-review Source/Game/Private/Combat/AttackComponent.cpp production/epics/combat/story-001.md`). If a story path is provided, read it to extract the governing ADR reference.

Search for ADR references in, in priority order:
1. The story file (if provided as argument)
2. Header comments at the top of the implementation files
3. Commit messages referencing these files (`git log --oneline -- [file]`)

Look for patterns like `ADR-NNNN` or `docs/architecture/adr-` (either case).

If no ADR references found, note: "No ADR references found — ADR compliance check skipped. For full ADR compliance review, provide the story path: `/code-review [files] [story-path]`."

For each referenced ADR, load **only the sections this check needs — never an unbounded full read.** A substantial ADR exceeds the 25k-token `Read` cap, and a capped read's only recovery is paging the remainder — the most expensive way to read a file. Use the same pattern as `/dev-story` and `/create-stories`:

1. **Map the headings** (cheap — line numbers only): `Grep pattern="^## " path="[adr-file]" output_mode="content" -n`
2. **Bounded-read only `## Decision` and `## Consequences`**, using the line numbers to set `Read(offset, limit)` spans that end where the next heading begins. If the heading map is empty (a nonstandard ADR predating the template), fall back to one full `Read`; if that truncates at the cap, grep for the decision/consequence content directly rather than paging the remainder.

A referenced ADR whose file is missing, or that cannot be read, makes ADR
Compliance `NOT ASSESSED — [ADR] could not be read`: name it. No reference at
all is `NO ADRS FOUND`, a different result.

From those two sections, classify any deviation:

- **ARCHITECTURAL VIOLATION** (BLOCKING): Uses a pattern explicitly rejected in the ADR
- **ADR DRIFT** (WARNING): Meaningfully diverges from the chosen approach without using a forbidden pattern
- **MINOR DEVIATION** (INFO): Small difference from ADR guidance that doesn't affect overall architecture

---

## Phase 4: Standards Compliance

Identify the system category (engine, gameplay, AI, networking, UI, tools) and evaluate:

- [ ] Public methods and classes have doc comments
- [ ] Cyclomatic complexity under 10 per method
- [ ] No method exceeds 40 lines (excluding data declarations)
- [ ] Dependencies are injected (no static singletons for game state)
- [ ] Configuration values loaded from data files
- [ ] Systems expose interfaces (not concrete class dependencies)

---

## Phase 5: Architecture and SOLID

**Architecture:**
- [ ] Correct dependency direction (engine <- gameplay, not reverse)
- [ ] No circular dependencies between modules
- [ ] Proper layer separation (UI does not own game state)
- [ ] Events/signals used for cross-system communication
- [ ] Consistent with established patterns in the codebase

**SOLID:**
- [ ] Single Responsibility: Each class has one reason to change
- [ ] Open/Closed: Extendable without modification
- [ ] Liskov Substitution: Subtypes substitutable for base types
- [ ] Interface Segregation: No fat interfaces
- [ ] Dependency Inversion: Depends on abstractions, not concretions

---

## Phase 6: Game-Specific Concerns

- [ ] Frame-rate independence (delta time usage)
- [ ] No allocations in hot paths (update loops)
- [ ] Proper null/empty state handling
- [ ] Thread safety where required
- [ ] Resource cleanup (no leaks)

---

## Phase 6.5: Engine API Verification (source-confirmed)

Per the verify-before-write discipline (`/learn-engine-api` §8), do not pass or fail an
engine-API call on guesswork — confirm it against the cached snapshot or the engine source.

1. Scan the reviewed files for engine-API usage, prioritising post-cutoff / experimental
   APIs (cross-check `<STUDIO>/engine-reference/unreal/VERSION.md` risk table + enabled plugins).
2. For each engine-API call, in order:
   a. Consult the version-pinned `<STUDIO>/engine-reference/unreal/` snapshots (cached truth).
      If a snapshot confirms it `[V]` → CONFIRMED (cite the snapshot).
   b. If the snapshot is silent / marked runtime-open / the call looks off → resolve the
      engine source path (per `/learn-engine-api` §1: gitignored `engine-path.local` hint
      or ask) and read the actual declaration (header) + a usage example (Private `.cpp`).
      Confirm or refute against source.
3. Classify:
   - **API MISUSE** (BLOCKING): call doesn't match the source signature/contract — wrong
     args, removed/renamed member, deprecated with a replacement not used. Cite `file:line`.
   - **UNVERIFIED API** (WARNING): post-cutoff API not in engine-reference and no source
     build available — flag for `/learn-engine-api`.
   - **CONFIRMED**: matches source — cite the engine `file:line` or snapshot.
4. Read-only: if confirming surfaced an API not yet captured in engine-reference, do NOT
   write here — recommend `/learn-engine-api <plugin>` in Next Steps to persist it.

---

## Phase 6.6: UE Hygiene Sweep (Pre-PR)

机械可查的 UE 特有卫生项。逐条判定，**每条给 `file:line` 或 "N/A + 理由"**——
"看起来没问题"不是判定。这几条的共同点：漏了通常**不报编译错**，而是在运行时
以不相关的形式炸出来。

- [ ] **Tick 必要性** —— 每个新增/改动的 Actor、Component 是否真的需要 `Tick`？
      能用 Timer、事件、委托替代的都替代掉；确需 Tick 的确认设了合适的
      `TickInterval` 而非默认每帧
- [ ] **GC 安全** —— 所有 `UObject*` / `TObjectPtr<>` 成员在 `UPROPERTY()` 里；
      非 UObject 持有者用 `TStrongObjectPtr` / `FGCObject`
- [ ] **硬引用链** —— `TSubclassOf` / 直接资产引用是否拖起加载链？
      大资源该换 `TSoftClassPtr` / `TSoftObjectPtr`
- [ ] **Cast 位置** —— `Cast<T>()` 是否出现在 `Tick` 或热循环里？应缓存到
      `BeginPlay` / `PostInitializeComponents`
- [ ] **蓝图暴露粒度** —— `BlueprintReadWrite` 是否用在了内部状态上？
      默认应为 `BlueprintReadOnly`
- [ ] **委托清理** —— `EndPlay` / `NativeDestruct` / `Deinitialize` 里解绑了
      本类绑定的委托与订阅
- [ ] **helper 与引擎 API 不靠猜** —— 调用的项目 helper 在代码库里搜得到声明；
      引擎 Getter 未按命名惯例臆造（与 `ue-cpp-foundations` §写码策略 同源）
- [ ] **构建已验证** —— `/ue-build` 跑过且通过；测试结果如实记录

判定为 BLOCKING 的只有 GC 安全与委托清理两项（会产生崩溃或泄漏）；
其余记为 Required Changes 或 Suggestions，按影响面定。

---

## Phase 7: Specialist Reviews (Parallel)

Spawn all applicable specialists simultaneously via `Agent` — do not wait for one before starting the next.

> **Verify every specialist finding before reporting it. Do not pass findings
> through unchecked.** For each finding, record in the report:
>
> - **File and line** it refers to.
> - **Evidence** — the quoted code, or the concrete input/state that triggers it.
> - **Confidence** — `VERIFIED` (you checked it yourself) or `UNVERIFIED —
>   specialist claim` (you could not).
>
> A finding you could not verify is reported as unverified or dropped, never
> promoted to a defect on the strength of confident phrasing.
>
> **Why this is mandatory.** Agents are reliable when deriving and unreliable when
> diagnosing existing code: a **wrong** claim about a short function can be fluent
> enough to pass a skim, and a claimed bug can fall apart once you enumerate the
> inputs. Without this step the parent review is a laundering channel: a guess
> enters as a specialist finding and leaves as a reviewed defect.

### Engine Specialists

If an engine is configured, determine which specialist applies to each file and spawn in parallel:

- Primary language files (`.cpp`, `.h`) → Language/Code Specialist
- Shader files (`.usf`, `.ush`, `.hlsl`, Material assets) → Shader Specialist
- UI screen/widget code → UI Specialist
- Cross-cutting or unclear → Primary Specialist

Also spawn the **Primary Specialist** for any file touching engine architecture (scene structure, node hierarchy, lifecycle hooks).

### QA Testability Review

For Logic and Integration stories, also spawn `qa-tester` via `Agent` in parallel with the engine specialists. Pass:
- The implementation files being reviewed
- The story's `## QA Test Cases` section (the pre-written test specs from qa-lead)
- The story's `## Acceptance Criteria`

Ask the qa-tester to evaluate:
- [ ] Are all test hooks and interfaces exposed (not hidden behind private/internal access)?
- [ ] Do the QA test cases from the story's `## QA Test Cases` section map to testable code paths?
- [ ] Are any acceptance criteria untestable as implemented (e.g., hardcoded values, no seam for injection)?
- [ ] Does the implementation introduce any new edge cases not covered by the existing QA test cases?
- [ ] Are there any observable side effects that should have a test but don't?

For Visual/Feel and UI stories: qa-tester reviews whether the manual verification steps in `## QA Test Cases` are achievable with the implementation as written — e.g., "is the state the manual checker needs to reach actually reachable?"

Collect all specialist findings before producing output.

---

## Phase 8: Output Review

```
## Code Review: [File/System Name]

### Engine Specialist Findings: [N/A — no engine configured / CLEAN / ISSUES FOUND]
[Findings from engine specialist(s), or "No engine configured." if skipped]

### Engine API Verification: [N/A — none / CONFIRMED / MISUSE / UNVERIFIED]
[Per-call result with engine file:line or snapshot citation; MISUSE → Required Changes]

### Testability: [N/A — no story path given / N/A — Visual/Feel or Config story / TESTABLE / GAPS / BLOCKING]
[qa-tester findings: test hooks, coverage gaps, untestable paths, new edge cases]
[If BLOCKING: implementation must expose [X] before tests in ## QA Test Cases can run]

### UE Hygiene: [NOT ASSESSED / X/8 passing]
[Per failing item: file:line + what to change. BLOCKING only for GC safety / delegate cleanup]

### ADR Compliance: [NOT ASSESSED / NO ADRS FOUND / COMPLIANT / DRIFT / VIOLATION]
[List each ADR checked, result, and any deviations with severity]

### Standards Compliance: [X/6 passing]
[List failures with line references; a missing doc comment names the method or class]

### Architecture: [NOT ASSESSED / CLEAN / MINOR ISSUES / VIOLATIONS FOUND]
[List specific architectural concerns]

### SOLID: [NOT ASSESSED / COMPLIANT / ISSUES FOUND]
[List specific violations]

### Game-Specific Concerns
[List game development specific issues]

### Positive Observations
[What is done well -- always include this section]

### Required Changes
[Must-fix items before approval — ARCHITECTURAL VIOLATIONs always appear here]

### Suggestions
[Nice-to-have improvements]

### Verdict: [NOT ASSESSED / APPROVED / APPROVED WITH SUGGESTIONS / CHANGES REQUIRED]
```

Choose the verdict, first match wins:
- **CHANGES REQUIRED** — anything under Required Changes
- **NOT ASSESSED** — nothing to review (the no-data path above), the engine
  specialist review did not run — no engine configured, or a specialist that
  could not be spawned — or any report section reads `NOT ASSESSED` (ADR
  Compliance with a referenced ADR that could not be read, Architecture, SOLID);
  name which. NOT ASSESSED ranks below CHANGES REQUIRED, because a known
  defect is more actionable than a skipped check, and above both approvals: a
  review that skipped the engine check has not approved the code. (`NO ADRS
  FOUND` is not NOT ASSESSED: with no ADR to check, it does not stop an
  approval.)
- **APPROVED WITH SUGGESTIONS** — only Suggestions
- **APPROVED** — no required changes and no suggestions

This skill is read-only — no files are written.

---

## Agent handoff

**Owner: `lead-programmer`** — routing authority `<STUDIO>/docs/workflow-skill-map.md`.

This command runs in the session that invoked it. When it ends with findings or
a document, offer once:

> "Hand this to `lead-programmer` to decide which findings change the plan and which become stories?"

On yes, spawn `lead-programmer` via `Agent` with the output (or its path) and the user's
answers. On no, or when nothing was found, end without spawning. Inside an agent
that has no `Agent` tool, end the report with `Next: lead-programmer — decide which findings change the plan and which become stories` instead.
Either way the report's last line names what happened:
`Handoff: lead-programmer spawned | declined | named | not needed`.

## Phase 9: Next Steps

Use `AskUserQuestion`:
- Prompt: "Code review complete — verdict: [NOT ASSESSED / APPROVED / APPROVED WITH SUGGESTIONS / CHANGES REQUIRED]. How would you like to proceed?" (the Phase 8 verdict, word for word)
- Options (adjust based on verdict):
  - If APPROVED:
    - `[A] Run /story-done to mark the story complete`
    - `[B] Stop here`
  - If APPROVED WITH SUGGESTIONS:
    - `[A] Apply the suggestions, then run /story-done`
    - `[B] Run /story-done now — suggestions noted for later`
    - `[C] Stop here`
  - If CHANGES REQUIRED:
    - `[A] Fix the issues and re-run /code-review`
    - `[B] Run /story-done anyway with noted exceptions`
    - `[C] Stop here`
  - If NOT ASSESSED:
    - `[A] Fix what stopped the review (point me at the code, run /setup-engine, or fix the unreadable ADR reference), then re-run /code-review`
    - `[B] Stop here`

If **UNVERIFIED API** or a newly source-confirmed API was found in Phase 6.5: recommend running `/learn-engine-api <plugin>` to persist the confirmed signature into `<STUDIO>/engine-reference/` so the next review or author doesn't re-derive it.

If an ARCHITECTURAL VIOLATION is found:
- If the violation contradicts an **existing ADR**: fix the implementation to comply with `docs/architecture/[adr-file].md`. If the design has legitimately changed, run `/architecture-decision` to formally *revise* the existing ADR — do not create a competing one.
- If **no ADR exists** for the pattern that was violated: run `/architecture-decision` to document the correct approach before fixing the code.
