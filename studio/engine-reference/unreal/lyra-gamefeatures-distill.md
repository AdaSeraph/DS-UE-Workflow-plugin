# Lyra / GameFeatures 知识蒸馏记录（2026-11-03）/ Lyra & GameFeatures Distillation Record

本文记录 2026-11-03 按用户提供的《UE5 Lyra 模块化架构 & GameFeatures 知识蒸馏指南》（2026-11-02 版）对工作室
Lyra 模块知识的升级：真相源、采集清单、落点、卡片与评测、对已有说法的纠正、缺口与复跑方法。

Provenance, destinations, cards, evaluation, corrections and gaps for the Lyra / Game Features knowledge upgrade
of 2026-11-03, distilled per the user's guide and verified against UE 5.8.4 source.

用户指示（2026-11-03）：「升级 lyra 模块的知识，按照 md 文件蒸馏升级工作室……源码使用 AdaSeraph/UnrealEngine5.8 参考」；
「skill+agent 优先融合现有的，没有的新增分类然后关联工作室层级」。

**没有新增 skill、agent 或 MCP 通道。** 指南主题树 A–F 全部落在已有 skill 的范围内（见 §2），owner agent 不变；
新建一个 `lyra-gamefeatures` skill 会和 `ue-game-features` / `ue-lyra-experiences` 抢路由。计数不变：160 个 skill。

---

## 0. 真相源 / Source of truth (T0)

| | |
|---|---|
| Repo | `AdaSeraph/UnrealEngine5.8` @ `f45729c0b6f0` (branch `release`, "5.8.4 release", 2026-10-20) |
| `Engine/Build/Build.version` | 5.8.4 |
| Read | `Engine/Plugins/Runtime/GameFeatures/Source/{GameFeatures,GameFeaturesEditor}`, `Engine/Plugins/Runtime/ModularGameplay/Source`, `Samples/Games/Lyra/{Source,Plugins,Config}` (sparse clone, 795 .h/.cpp) |
| Not read | Lyra `.uasset` content (not in the GitHub tree) — any claim about an asset's contents is left out or marked |

Every card's `code_ref` is relative to that repo root. Where T0 and anything else disagree, T0 wins (guide §4).

## 1. 采集 / Collected material (T1–T3)

60 documents, cleaned to Markdown (trafilatura; Discourse JSON for forum threads; yt-dlp subtitles). Raw HTML and the
cleaned texts are **not committed** (third-party copyright); this table is the reproducible list.

| Tier | Site | Documents (`id`) | How |
|---|---|---|---|
| T1 | dev.epicgames.com docs | `epic-lyra-overview`, `epic-gamefeatures-modular`, `epic-gfcm`, `epic-gamefeatures-api`, `epic-abilities-in-lyra`, `epic-lyra-input`, `epic-animation-in-lyra`, `epic-commonui`, `epic-gas`, `epic-enhanced-input` | fetched |
| T1 | Epic community tutorials | `epic-tut-new-gfp-experience` (rdW2), `epic-tut-initstate-cn` (K14k) | user-saved page / reader proxy |
| T1 | unrealengine.com blog | `epic-blog-exploring` | reader proxy |
| T2 | x157.github.io | 21 pages (index, Experience, InitGame, GameFeatures, ModularGameplay, Plugins, ShooterCore, CommonUI ×2, GAS, new project, dev considerations, upgrading core, discussion index, pros/cons, Input, Equipment, Inventory, Weapons, Teams, GamePhase) | fetched |
| T2 | 知乎 InsideUE5 GameFeatures 架构（一）–（六） | `zhihu-insideue5-gamefeatures-1..6` (p/467236675, 470184973, 473535854, 484763722, 492893002, 504090910) + one answer | user-saved pages (`AdaSeraph/Lyra-Extra-Knowledge` @ `d2cda9f`) |
| T2 | unrealist.org ch.1–3, unrealcode.net, cppdepend, reignance, boiltask | 7 | fetched |
| T2 | forums.unrealengine.com | best practices (39 posts), GFP+Experience tutorial (16), CommonLoadingScreen (6), source-on-GitHub (22) | Discourse JSON |
| T2 | CSDN | 133265912, 136324453, 148304840 (full); 125445253 (title only) | rendered browser |
| T2 | Medium (Don X, modular UI) | 1 | user-saved page |
| T3 | YouTube | mdWEed4yRQ4, DbC73Zywv8Q, ABtbckH6Qak | auto subtitles |

### Not obtained (gaps, stated so nobody assumes they were read)

| Source | Why | Effect |
|---|---|---|
| YouTube 7F28p564kuY (Inside Unreal: Modular Game Features), Fj1zCsYydD8 (State of Unreal: Lyra) | bot check; user has no transcript button | covered by T0 + Epic docs; no card cites them |
| YouTube N1X7BgIQ4QY (Epic developer discussion) | now a **private** video | x157's timestamp index read instead |
| Epic doc *User Interface in Lyra* | page returns an empty shell | UI facts come from T0 + x157 + Medium |
| unrealengine.com blog *Plug n Play the Unreal way* | login redirect / 502 | none |
| CSDN 125445253 body | login/VIP wall | none |

## 2. 去向 / Where each topic went (merge, not new skills)

| Guide topic | Studio skill (owner agent) | Files |
|---|---|---|
| A design motivation | `ue-game-features` (`unreal-specialist`) | `references/lyra-distill-5.8/01-design-motivation.md`, `cards/A-design-motivation.yaml` |
| B GameFeatures plugin, state machine, subsystem, policy, actions | `ue-game-features` | `02-…statemachine.md`, `03-gamefeature-actions.md`, `cards/B-gamefeatures-plugin.yaml` |
| C ModularGameplay, InitState | `ue-game-features` | `04-modulargameplay-initstate.md`, `cards/C-modulargameplay.yaml` |
| D Experience | `ue-lyra-experiences` (`unreal-specialist`) | `05-experience-loading-flow.md`, `cards/D-experience.yaml` |
| E cross-cutting | hook map in `ue-lyra-experiences` `06-…`; depth stays in `ue-gameplay-abilities` (`ue-gas-specialist`), `ue-lyra-input`, `ue-lyra-ui` (`ue-umg-specialist`) — each got a one-line pointer | `cards/E-cross-cutting.yaml` (each card names `owner_skill`) |
| F practice | `ue-lyra-experiences` `07-howto-create-gfp-and-experience.md`; pointer from `lyra-bootstrap` next steps | `cards/F-practice.yaml` |
| pitfalls / version diff | `ue-game-features` `08-pitfalls-and-version-diff.md` (shared) | all `conflict` cards |

`ue-game-features/SKILL.md` was rewritten (481 → 203 lines) to the guide's skeleton: position, mental model, decision
table, debug commands, red lines, reference index. `ue-lyra-experiences/SKILL.md` kept its structure (it was accurate);
two statements were corrected (§4) and the new references linked. Evals: `ue-game-features/evals/qa.jsonl` (24),
`ue-lyra-experiences/evals/qa.jsonl` (16).

## 3. 卡片 / Cards

Schema (guide Step 4): `id, topic, claim, key_symbols, code_ref, ue_version, pitfalls, sources, confidence`, plus
`correct:` on `conflict` cards and `owner_skill:` on E cards. `sources` uses `T0`, `T1:<id>`, `T2:<id>`, `studio:<path>@<commit>`.

| File | Cards | verified | conflict |
|---|---|---|---|
| A-design-motivation | 6 | 6 | 0 |
| B-gamefeatures-plugin | 25 | 20 | 5 |
| C-modulargameplay | 9 | 9 | 0 |
| D-experience | 13 | 12 | 1 |
| E-cross-cutting | 5 | 5 | 0 |
| F-practice | 5 | 5 | 0 |
| **total** | **63** | **57** | **6** |

Every leaf of the guide's topic tree A–F has at least one `verified` card; every card has `ue_version`; every claim has a
T0 path or a T1 link (A cards: T1, since design intent is not in code). No `unverified` card was kept.

## 4. 纠正 / Corrections (claims 5.8.4 contradicts)

| Claim | Where it was | 5.8.4 |
|---|---|---|
| `"Type": "GameFeature"` in `.uplugin` | `ue-game-features/SKILL.md` and `references/game-feature-patterns.md` (fixed) | no such key; location decides |
| lifecycle "Uninitialized → Terminal → UnknownStatus …" | `ue-game-features/SKILL.md` (fixed) | Terminal is the end state |
| "`ExplicitlyLoaded: true` mandatory" | `ue-game-features/SKILL.md` checklist (fixed) | recommended |
| "GameFeatureData must be named like the plugin" | same checklist; InsideUE5 (5.0), BoilTask, CSDN, Epic setup page | fallback; `/<Plugin>/GameFeatureData` first |
| Loaded → Activating → Active | InsideUE5 part 4 (5.0) | + ActivatingDependencies / DeactivatingDependencies |
| "experience teardown leaks plugins" | `ue-lyra-experiences/SKILL.md` gotcha (fixed) | EndPlay deactivates ref-counted plugins; header TODO stale |

Also corrected during verification (my own drafts, caught by re-reading source before writing): Downloading is entered by
`file:` plugins too; `ModularGameplay.DumpGameFrameworkComponentManagers` does not list init states (use
`LogModularGameplay` Verbose); two Lyra asset names that could not be checked were removed.

## 5. 复核方法 / How to re-run the source check

```bash
git clone --depth 1 --filter=blob:none --sparse https://github.com/AdaSeraph/UnrealEngine5.8 ue
git -C ue sparse-checkout set Samples/Games/Lyra/Source Samples/Games/Lyra/Plugins Samples/Games/Lyra/Config \
  Engine/Plugins/Runtime/GameFeatures Engine/Plugins/Runtime/ModularGameplay Engine/Build
```
For each card: open every `code_ref`, confirm `claim`; `rg -n '<key_symbol>' ue/` for each symbol. A card that no longer
holds becomes `conflict` (keep the claim, write `correct:`) or is removed. When the project pins another version, do this
against that version's source and change `ue_version`.

## 6. 评测 / Evaluation (guide Step 7)

40 questions (fact / locate / practice). A separate agent answered with **only the knowledge pack** readable (SKILL.md,
`references/lyra-distill-5.8/`, `cards/` of the two skills; engine source, evals and raw material forbidden; "NOT IN PACK"
allowed). Graded against each item's `answer` / `answer_ref` (T0).

| Set | Items | Correct | NOT IN PACK |
|---|---|---|---|
| `ue-game-features/evals/qa.jsonl` | 24 | 24 | 0 |
| `ue-lyra-experiences/evals/qa.jsonl` | 16 | 16 | 0 |
| **total** | **40** | **40 (100 %)** | 0 |

**Limit of this result:** the questions were written by the same author as the pack, from the same cards, so 100 % shows
the pack is complete and unambiguous for what it claims, not that it covers questions nobody wrote. Add questions from real
studio failures to the jsonl files and re-run before trusting coverage beyond them.

Acceptance (guide §2.3): coverage A–F ✔, traceability 100 % ✔, accuracy ≥ 90 % ✔ (with the limit above), `ue_version`
100 % ✔, `SKILL.md` ≤ 300 lines ✔ (203 / 154), each reference ≤ 500 lines ✔ (≤ 132).

## 7. 未吸收 / Left out

- Raw third-party text (copyright) and the `lyra-distill/` working tree (scratch).
- Model fine-tuning (guide §4, optional): not done; the guide itself prefers a Skill/RAG pack.
- Animation in Lyra, Teams, Equipment/Inventory/Weapons pages: outside the A–F tree; already owned by
  `ue-animation-system`, `ue-lyra-experiences` `references/teams.md`, `ue-lyra-inventory-equipment` — not re-distilled.
- `ue-game-features/references/quodsoler-5.8/` stays upstream text marked UNVERIFIED; this pass did not re-verify it.
