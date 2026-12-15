---
name: ue-rpg-fullstack-architecture
description: How GAS, State Trees, Motion Matching/Warping and MVVM + CommonUI compose into one action-RPG (CursedLands model). Triggers on RPG architecture, GAS with State Trees, MVVM, ALS to Motion Matching migration, how the systems fit together. 中文触发：RPG 架构/系统组合/整体架构。
user-invocable: true
metadata:
  version: 1.0.0
  argument-hint: '[system or integration question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-rpg-fullstack-architecture/SKILL.md
---

> **DSH invocation:** `/ue-rpg-fullstack-architecture [system or integration question]`

# UE5 RPG Full-Stack Architecture

You are an expert in composing a complete third-person open-world action-RPG in Unreal
Engine 5, using **AntonVasserman/CursedLands** as the reference blueprint for how the
big systems fit together. Cursed Lands is a ~95% C++ portfolio project that wires GAS,
State Trees, Motion Matching, and a modern MVVM/CommonUI front-end into one game.

This skill is the **integration map**. It tells you which system owns what, how they
talk to each other, and in what order to build them. For the internals of any one
system, hand off to its focused skill (linked throughout and at the end).

## Activation / 何时用

- Trigger —— 规划一个 RPG 的整体技术架构：GAS + State Tree + 动画栈 + MVVM/CommonUI 四支柱如何分工
- Trigger —— 决定构建顺序、避免一次做完所有系统
- Trigger —— 动画后端的演进路径（ALS → Motion Matching → UAF）

**在 Lyra 架构里的位置**：四支柱搭在 Lyra 基座上——先 Lyra（Experience / PawnData / GameFeature / CommonUI 层），再 Lyra + GAS，然后才是 State Tree、动画栈、MVVM。

**不适用**：单个系统的实现 → 各专项 skill。本 skill 是**架构分层与顺序**，不是实现手册。


## Context Check

Read the project context（工程自带的 `<STUDIO>/STUDIO.md` / `AGENTS.md` 及其引用链；没有就现场从 `<UPROJECT>` 与 `Source/*/*.Build.cs` 解析，不阻塞）. Establish which of these pillars already exist
in the project (GAS, State Trees, Motion Matching/Warping, CommonUI/MVVM) and which are
greenfield, plus the UE version and whether this is a solo/portfolio scope or a team.

## Information to Gather

1. Which pillars are in scope now vs later? (Don't build all four at once.)
2. Is the animation stack starting on ALS, Motion Matching, or UAF? (Affects migration.)
3. Single-player or networked? (GAS and State Trees both change shape under replication.)
4. Portfolio/prototype or production? (Sets how much abstraction is worth paying for.)

---

## The Four Pillars and Who Owns What

```
                         ┌─────────────────────────────┐
                         │   Gameplay Ability System    │  attributes, buffs,
                         │   (GAS)  — the RULES layer    │  damage, skills, costs
                         └───────────────┬──────────────┘
                                         │ tags / attributes / events
        ┌────────────────────────────────┼────────────────────────────────┐
        ▼                                 ▼                                 ▼
┌───────────────┐              ┌────────────────────┐            ┌──────────────────┐
│  State Trees  │  decisions   │  Animation stack   │  pose      │  MVVM + CommonUI │
│ player + AI + │◄────────────►│ Motion Matching +  │───────────►│  view models bind│
│ camera director│             │ Motion/Anim Warping│            │  to GAS/state    │
└───────────────┘              └────────────────────┘            └──────────────────┘
```

- **GAS is the source of truth for rules.** Health, mana, stamina, damage, status
  effects, and every skill live as attributes and gameplay effects. Nothing else
  invents its own health variable. (→ `ue-gameplay-abilities`)
- **State Trees drive decisions**, for *both* the player character's high-level state
  flow *and* enemy AI — and even the Gameplay Camera System's director. State Trees are
  chosen over Behavior Trees for tighter data binding and lower per-tick cost.
  (→ `ue-ai-navigation` for the AI/State-Tree/EQS side)
- **The animation stack renders motion**, taking movement intent from the character and
  warp targets from gameplay: Motion Matching for base locomotion, **Motion Warping**
  to align attacks/traversal to targets, **Animation Warping** for stride/lean.
  (→ `ue-animation-system`)
- **MVVM + CommonUI is the presentation layer**, fully decoupled: view models expose
  GAS attributes and character state; widgets bind to view models, never reach into
  gameplay directly. This is what keeps gamepad/keyboard/touch parity and cheap UI
  refresh. GameSettings (the Lyra settings plugin) backs the options menu.
  (→ `ue-lyra-ui`)

The discipline that makes it hang together: **data flows GAS → state/anim → UI, and
input flows UI/State → GAS.** UI never mutates gameplay except by asking GAS (activate
ability, send event). Nothing polls another system's internals.

---

## Build Order (don't do it all at once)

Cursed Lands' own history is the recommended order, because each layer needs the one
below it to be real first:

1. **GAS foundation** — attribute sets (health/stamina/mana), a few gameplay effects,
   one or two abilities. Get the rules layer solid before anything reacts to it.
2. **Character + animation** — a playable pawn with locomotion. Start on whatever anim
   tech you have; plan to migrate (see below).
3. **State Trees** — player state flow first (locomotion/combat/interact), then reuse
   the same framework for enemy AI decisions.
4. **Motion/Animation Warping** — once abilities exist, warp their montages to targets
   (attacks snap to the enemy; traversal aligns to ledges).
5. **MVVM + CommonUI** — build view models over the now-stable GAS attributes and
   state; widgets bind last. Add GameSettings for options.

Trying to build UI or warping before GAS and the character exist means binding to
things that keep changing — churn with nothing to show.

---

## The Animation Migration Path (ALS → Motion Matching → UAF)

A distinctive lesson from this project is that its animation layer *evolved*, and it
kept the seams clean enough to swap the engine underneath:

- **Phase 1 — ALS**: Animation Layers + Layer Interfaces per equipped weapon,
  Animation Warping, Motion Warping. (The overlay-per-weapon idea → `ue-gasp-overlay-layering`.)
- **Phase 2 — Motion Matching**: replace the ALS locomotion core with GASP-style
  Motion Matching, keeping the warping and layer interfaces on top.
- **Phase 3 — UAF (Unreal Animation Framework)**: the planned future backend.

The takeaway for *your* project: treat locomotion tech as a **replaceable core behind
a stable interface** (layer interfaces, warp targets, a movement-intent contract). If
gameplay talks to animation through that contract rather than to specific AnimBP nodes,
you can migrate ALS → Motion Matching → UAF without rewriting gameplay each time. This
is the single most valuable idea for teams upgrading an existing (存量) project.

---

## Why State Trees for both Player and AI

CursedLands runs State Trees for the **player character**, the **AI**, and the
**camera director** — one mental model across the game. Versus Behavior Trees, State
Trees offer more direct data binding (bind straight to attributes/context without
blackboard round-trips) and generally cheaper evaluation, which matters when many AI
run at once. Use the same authoring conventions for player and AI so a designer moving
between them isn't re-learning the tool. Details, EQS, and perception live in
`ue-ai-navigation`.

---

## Common Mistakes

| Anti-Pattern | Fix |
|---|---|
| A second "health" variable outside GAS | One source of truth: a GAS attribute; everything reads it |
| UI widgets reading/writing gameplay directly | Bind widgets to MVVM view models; view models talk to GAS |
| Building warping/UI before GAS + character exist | Follow the build order; stabilize lower layers first |
| Hard-wiring gameplay to specific AnimBP nodes | Talk to animation through a stable interface so tech can be swapped |
| Behavior Trees for AI, ad-hoc state machines for the player | Unify on State Trees across player, AI, and camera |
| Treating this as one monolith to build in one pass | Ship pillar by pillar; each is its own skill's domain |

---

## Build.cs

```csharp
PublicDependencyModuleNames.AddRange(new[] {
    "Core", "CoreUObject", "Engine",
    "GameplayAbilities", "GameplayTags", "GameplayTasks",   // GAS
    "StateTreeModule", "GameplayStateTreeModule",           // State Trees
    "PoseSearch", "MotionWarping", "AnimationWarpingRuntime",// animation
    "ModelViewViewModel", "CommonUI", "UMG"                 // MVVM + CommonUI
});
// GameSettings (Lyra) ships as a plugin — enable it in the .uproject.
```

---

## Verification Checklist

- [ ] 四支柱的所有权边界写明：规则归 GAS、决策归 State Tree、表现归动画栈、展示归 MVVM/CommonUI —— **没有跨界持有事实来源**
- [ ] GAS 是数值的唯一真相；UI 与动画只读不写
- [ ] 构建顺序按正文 §Build Order 分阶段，没有并行开工全部系统
- [ ] 动画后端所处阶段明确（例如 Motion Matching + Mover，或 ALS / CMC）
- [ ] 玩家与 AI 复用同一套决策设施的理由成立（正文 §Why State Trees for both）
- [ ] 每个阶段有可验证的里程碑，不是「全做完再看」


## Related Skills

This skill is the map; these are the territories:

- `ue-gameplay-abilities` — attributes, gameplay effects, abilities, damage pipeline.
- `ue-ai-navigation` — State Trees, Behavior Trees, EQS, perception for the AI pillar.
- `ue-animation-system` — Motion Matching, Motion/Animation Warping, layer interfaces.
- `ue-lyra-ui` — CommonUI, MVVM view models, GameSettings, HUD/menu layering.
- `ue-lyra-experiences` — modular game-mode/feature composition if you scale up.
- `ue-gasp-overlay-layering` — the per-weapon overlay idea from the ALS phase.
