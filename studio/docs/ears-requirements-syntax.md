# EARS — Requirement Syntax as a Completeness Lens
# EARS 需求语法 —— 用作完整性检查镜

> **What this is not.** This does **not** replace anything. Given/When/Then is already the
> project's acceptance-criteria format — `design-system` Section H and `create-stories` §4b
> both use it, end to end. EARS sits one layer **above** GWT: GWT specifies *a scenario to
> test*; EARS specifies *the rule the scenario is testing*. Its value here is that the five
> named patterns make **the rule you forgot to write** visible.
>
> **这不是替代品。** Given/When/Then 已是本 studio 的验收准则格式（`design-system` §H 与
> `create-stories` §4b 全链路在用）。EARS 在 GWT **之上**一层：GWT 描述「要测的场景」，
> EARS 描述「场景在测的那条规则」。它在这里的价值是——**让你漏写的那类规则显形**。

> Adapted from the EARS patterns (Mavin et al.), by way of
> [`Jeffallan/claude-skills`](https://github.com/Jeffallan/claude-skills) `feature-forge`
> (MIT). Reviewed 2026-08-09.

---

## The five patterns / 五种模式

Every functional rule fits one. If a system's spec has zero instances of a pattern,
that is a question to answer, not necessarily a gap.
每条功能规则都属于其中之一。某个模式一条都没有 → 是个待回答的问题。

| # | Pattern | Shape | Catches |
|---|---|---|---|
| 1 | **Ubiquitous** — always true | The `<system>` shall `<response>`. | Invariants. The rules so obvious nobody writes them, then nobody implements them. |
| 2 | **Event-driven** — on a trigger | **When** `<trigger>`, the `<system>` shall `<response>`. | The main body of most designs. |
| 3 | **State-driven** — while in a state | **While** `<state>`, the `<system>` shall `<response>`. | Behaviour that differs by mode — the classic source of "works in combat, broken in menu". |
| 4 | **Unwanted behaviour** — the failure path | **If** `<unwanted trigger>`, **then** the `<system>` shall `<response>`. | Edge cases. **The most commonly missing pattern.** |
| 5 | **Optional feature** — conditional on config | **Where** `<feature is present>`, the `<system>` shall `<response>`. | Platform/settings variance — gamepad vs KBM, accessibility toggles, quality tiers. |

Combinations are legal and common:
> **While** the character is airborne, **when** the attack input is pressed, the combat
> system shall queue the aerial attack until landing or 0.3 s elapse, whichever is first.

---

## How it maps onto this project's GDD sections

The GDD format does not change. Use EARS as a **read-back check** on what you already wrote.
GDD 格式不变，EARS 只作为已写内容的回读检查。

| GDD section | Existing format | EARS check |
|---|---|---|
| **Section C — Detailed Design** | freeform rules prose | Can every paragraph be restated as pattern 1, 2, 3, or 5? Prose that resists restatement is usually **flavour text or an unresolved decision**, not a rule. |
| **Section E — Edge Cases** | `**If [condition]**: [outcome]` | Already pattern 4 in all but name. Check the inverse: for every pattern-2 *When* in Section C, is there a pattern-4 *If* for its failure? |
| **Section G — Tuning Knobs** | value table | Every pattern-5 *Where* implies a knob. A *Where* with no knob is hardcoded variance. |
| **Section H — Acceptance Criteria** | Given/When/Then | **Unchanged.** Each EARS rule should map to ≥1 GWT criterion. An EARS rule with no GWT is untested; a GWT with no EARS rule is testing something undesigned. |

### The single highest-value check / 最有价值的一条检查

Count pattern-2 (*When*) rules in Section C, then count pattern-4 (*If*) rules in Section E.
**If Section E has materially fewer, the edge cases are incomplete** — nearly every trigger
has a failure mode, and the missing ones are where bugs live.

数一下 §C 的 *When* 条数与 §E 的 *If* 条数。**§E 明显更少 = 边界情况没写全** ——
几乎每个触发都有失败路径，漏掉的那些就是 bug 的住处。

---

## Writing rules / 写法约束

- **Name the actor.** "the combat system shall", not "it shall" / "the game shall".
  Ambiguous subject is the #1 cause of a requirement nobody owns.
- **One response per rule.** Two `shall`s joined by "and" is two rules; split them so they
  can be traced and tested separately.
- **Measurable responses only.** "shall feel responsive" is not a requirement.
  "shall register the input within 100 ms" is. Same bar as Section H.
- **`shall` = binding.** Use `should`/`may` nowhere in a GDD — if it is optional, it is
  pattern 5 (*Where*) with a stated condition, or it does not belong in the spec.
- **Keep the trigger observable.** A *When* whose trigger cannot be detected in-engine
  cannot be implemented or tested.

---

## Where this is referenced

- `<STUDIO>/skills/design-system/SKILL.md` — Sections C, E, H completion steering
- `<STUDIO>/skills/create-stories/SKILL.md` — Step 4 decomposition
- `<STUDIO>/skills/design-review/SKILL.md` — completeness check
- `<STUDIO>/skills/consistency-check/SKILL.md` — cross-GDD rule conflicts

Not imported into `<STUDIO>/STUDIO.md`. Read it when authoring or reviewing a GDD; it costs nothing
when you are not.
未导入 `<STUDIO>/STUDIO.md`——只在写/审 GDD 时读，平时零开销。
