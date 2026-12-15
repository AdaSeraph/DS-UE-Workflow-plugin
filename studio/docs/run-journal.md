# Run Journal — 强制停、代码化质量门、可续跑

> 机制来源：`a5c-ai/babysitter`（⭐1659）的三条核心设计 —— mandatory stop、
> code-defined quality gates、immutable event journal。
> **本 studio只取机制，不装那个插件**（决定于 2026-08-09）。理由：它带 9 个 proxied hook，
> 与本 studio已有的 11 个 hook 叠加；且它的编排模型与 `code-pipeline.md` v2 是同一层的东西，
> 装上等于两套编排并行。机制本身是对的，依赖不必要。
>
> Mechanisms adopted from babysitter; the plugin itself is deliberately **not** installed —
> it would stack 9 proxied hooks onto this project's 11, and its orchestration model duplicates
> code-pipeline v2. We take the ideas, not the dependency.

---

## 为什么值得抄这三条

`code-pipeline.md` v2 已经有 plan-approval、`/ue-build` 闭环、3 次纠错上限。缺的是：

| 现状的弱点 | babysitter 的答案 |
|---|---|
| 阶段推进靠"记得该做什么" —— 压缩/崩溃后就丢了 | **强制停**：每阶段结束必须查一次阶段图才知道下一步合法与否 |
| 「3 次后停手报告」是散文规则，容易被忽略 | **代码化质量门**：门是可计算的判据，不是嘱咐 |
| `production/session-state/active.md` 是**可覆写的快照**，回溯不了"当时为什么这么判" | **只追加事件日志**：谁在什么时候过了哪道门、批了什么 |

第三条最实在。这个项目已经出现过"session 中断 → 下次重跑一遍已经跑过的验证"。

---

## 1. 事件日志 / Event Journal

**路径**：`production/runs/<run-id>.run.jsonl` —— run-id 用 story-id（如 `EPIC-001-S02`）；
非 story 的长任务用 kebab 短名（如 `toon-per-light-mode`）。

**只追加，绝不重写。** 与 `production/session-state/active.md` 分工：
- `active.md` = **当前状态快照**，会被覆盖，给人看
- `*.run.jsonl` = **历史事实流**，只追加，给续跑和回溯用

每行一个 JSON 对象：

```jsonc
{"ts":"2026-08-09T14:02:11Z","run":"EPIC-001-S02","phase":"PLAN","event":"phase_enter","by":"lead-programmer"}
{"ts":"2026-08-09T14:19:40Z","run":"EPIC-001-S02","phase":"PLAN","event":"approval","verdict":"approved","artifact":"production/epics/combat/EPIC-001-S02.plan.md"}
{"ts":"2026-08-09T14:20:02Z","run":"EPIC-001-S02","phase":"IMPLEMENT","event":"phase_enter","by":"gameplay-programmer"}
{"ts":"2026-08-09T14:51:33Z","run":"EPIC-001-S02","phase":"VERIFY","event":"gate","gate":"compile","result":"FAIL","iteration":1,"detail":"C4996 x2 — Mover API drift"}
{"ts":"2026-08-09T15:04:12Z","run":"EPIC-001-S02","phase":"VERIFY","event":"gate","gate":"compile","result":"PASS","iteration":2}
{"ts":"2026-08-09T15:11:58Z","run":"EPIC-001-S02","phase":"VERIFY","event":"gate","gate":"tests","result":"PASS","score":100,"detail":"7/7 <TEST_FILTER>.Combat"}
{"ts":"2026-08-09T15:12:30Z","run":"EPIC-001-S02","phase":"CLOSE","event":"phase_exit"}
```

**必填字段**：`ts`（UTC ISO8601）· `run` · `phase` · `event`
**事件类型**：`phase_enter` · `phase_exit` · `approval` · `gate` · `finding` · `blocked` · `amend`

追加一行（Git Bash）：

```bash
mkdir -p production/runs && printf '%s\n' \
  "{\"ts\":\"$(date -u +%Y-%m-%dT%H:%M:%SZ)\",\"run\":\"<RUN>\",\"phase\":\"<PHASE>\",\"event\":\"<EVENT>\"}" \
  >> "production/runs/<RUN>.run.jsonl"
```

**何时必须写**（其余可选）：进入/离开阶段、拿到审批、过任何一道质量门、被 blocked、修改已批计划。

`production/runs/` 已加入 `.gitignore` —— 与 `session-logs/` 同性质的本机运行痕迹，不入库。

---

## 2. 强制停 / Mandatory Stop

**规则**：任何阶段结束后，**不允许凭记忆决定下一步**。先读阶段图，确认转移合法，写 `phase_exit`，
再写下一个 `phase_enter`。

```
INCEPTION ──> ARCHITECTURE ──> PLAN ──[approval]──> DISPATCH ──> IMPLEMENT ──> VERIFY ──> CLOSE
                                 ^                                   │            │
                                 └───────────── amend ───────────────┴────────────┘
                                        （计划被证伪：需要重新审批）
```

| 从 | 合法去向 | 非法转移的处理 |
|---|---|---|
| `INCEPTION` | `ARCHITECTURE`、`PLAN`（无需 ADR 的小改动） | — |
| `ARCHITECTURE` | `PLAN` | — |
| `PLAN` | `DISPATCH`（**仅当** journal 里有对应 `approval:approved`） | 无审批就往下 = 停，去要审批 |
| `DISPATCH` | `IMPLEMENT` | — |
| `IMPLEMENT` | `VERIFY`、`PLAN`（amend） | 跳过 `VERIFY` 直接 `CLOSE` = 停 |
| `VERIFY` | `CLOSE`（门全绿）、`PLAN`（amend） | 门未绿就 `CLOSE` = 停 |
| `CLOSE` | 终态 | — |

**两条 amend 边都要人批** —— 计划是契约，改契约不能自动。写 `{"event":"amend","reason":"…"}`。

这不是新流程，是把 `code-pipeline.md` 已有的流程变成**每步都要对照的东西**，而不是开头读一遍的东西。

---

## 3. 代码化质量门 / Code-Defined Quality Gates

babysitter 的写法是 `if (score < 80) await ctx.task(refine)` —— 门是**可计算判据**，不是"注意要……"。

本 studio的门（判据 + 阈值 + 失败动作，全部可判定）：

| 门 | 判据 | 阈值 | 未过时做什么 |
|---|---|---|---|
| `compile` | UBT 退出码 + `error C\|error LNK` 计数 | 0 错误 | 按 `/ue-build` §4 分类表修 → 重编。**上限 3 轮** |
| `tests` | `Saved/Automation/Reports/index.json` 的 `succeeded/(succeeded+failed)` | **100%** | 同一分类循环修。**上限 3 轮** |
| `api-verified` | plan §4 里 `PENDING` 的条数 | 0 | 读真实头文件核实；核实不了 → `blocked` |
| `scope` | 改动文件 ∉ plan §7 Out of Scope | 0 越界 | 停，要审批（越界改动永远不自动放行） |
| `evidence` | story 类型要求的证据文件存在 | 按 `coding-standards.md` 表 | Logic/Integration 是 BLOCKING，其余 ADVISORY |

**上限用完 = 终态，不是继续试。** 写 `{"event":"blocked","gate":"compile","iterations":3}`，
带上头文件证据交回用户。`code-pipeline.md` 的 invariant「never thrash」由此变成可执行判据。

**为什么 `tests` 阈值是 100% 而不是 80%**：babysitter 的 80 分适合"生成质量"这类连续量。
编译和自动化测试是二值的 —— 7/8 通过不是 87 分，是"有一个 bug"。别把二值门做成打分门。

---

## 4. 续跑 / Resume

session 崩了、被压缩、或隔天回来：

1. 读 `production/session-state/active.md`（拿人类可读的语境）
2. 读 `production/runs/<run>.run.jsonl` **末尾 20 行**（拿事实）
3. 定位最后一个 `phase_exit`；没有 `phase_exit` 就取最后一个 `phase_enter` —— 那个阶段是**中断态**
4. 按 §2 阶段图决定合法的下一步
5. **不重复已记录的审批**。journal 里有 `approval:approved` 就是批过了，不要再问一遍
6. **不重复已过的门**。`gate:PASS` 记录在案且相关文件 mtime 未变 → 直接过；文件变了才重跑

第 5 条是这套东西的实际收益：审批疲劳是这个项目真实存在的问题（见 memory
`bias-to-code-over-review-loops`），重复索批会直接消耗掉用户耐心。

---

## 谁负责写

| 角色 | 写哪些事件 |
|---|---|
| `/dev-story` 编排者 | `phase_enter` / `phase_exit` / `approval` / `amend` |
| `/ue-build` | `gate`（`compile`、`tests`） |
| senior programmer | `finding`（引擎 API 发现）· `blocked` |
| `/skill-hunt` | `finding`（吸收了哪条外部 skill、来源） |
| `/story-done` | 关闭前复核 journal：门全绿？审批齐？越界为 0？ |

## 不做什么

- 不引入 JS process 文件、不引入 `genty` 运行时、不装 `babysitter@a5c.ai`
- journal **不是** ADR / plan / session-state 的替代 —— 它记"发生了什么"，不记"为什么这么定"
- 不加新 hook 去自动写 journal。已有 11 个 hook，再叠会难排查；由 skill 显式写
- 不做实时监控面板（babysitter 的 `/observe`）—— 本 studio 面向单人工作流，收益不抵成本
