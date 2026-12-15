# /create-architecture — Phase 1: System Layer Mapping

> Part of `/create-architecture`. `SKILL.md` names when to read this file; the settings it
> resolved and the rules under its later headings still apply here.

## Phase 1: System Layer Mapping

Map every system from `systems-index.md` into an architecture layer. The standard
game architecture layers are:

```
┌─────────────────────────────────────────────┐
│  PRESENTATION LAYER                         │  ← UI, HUD, menus, VFX, audio
├─────────────────────────────────────────────┤
│  FEATURE LAYER                              │  ← gameplay systems, AI, quests
├─────────────────────────────────────────────┤
│  CORE LAYER                                 │  ← physics, input, combat, movement
├─────────────────────────────────────────────┤
│  FOUNDATION LAYER                           │  ← engine integration, save/load,
│                                             │    scene management, event bus
├─────────────────────────────────────────────┤
│  PLATFORM LAYER                             │  ← OS, hardware, engine API surface
└─────────────────────────────────────────────┘
```

**The lower layers are Lyra's, and they are fixed.** Every project starts on Lyra
(`/setup-engine` § 7.5; `<STUDIO>/docs/code-pipeline.md` § Lyra baseline), so this
phase maps systems *onto* the Lyra baseline rather than choosing a framework:

| Layer | On the Lyra baseline |
|---|---|
| Foundation | Lyra layer 1 — Experiences + PawnData, modular actors and the init-state chain, GameFeature plugins, GameplayMessage channels, CommonUser |
| Core | Lyra + GAS (layer 2) — ASC on the PlayerState, ability sets, input tags routed to the ASC; plus the movement and animation techniques the ADRs choose, on the Lyra pawn |
| Feature | GameFeature plugins that add components, abilities, input and UI through actions |
| Presentation | CommonUI layers (`PrimaryGameLayout`), UIExtension points, the indicator system |

Before assigning layers, observe which route the project took. `Source/LyraGame/`
means route A. `docs/architecture/lyra-baseline.md`, the class map `/lyra-bootstrap`
writes, means route B; read it and use its project class names in the map. If
neither exists, record `Lyra baseline: ABSENT` as the first Open Question and point
to `/lyra-bootstrap`. The map is still drawn on the baseline the project must adopt.

The Platform layer is the engine and OS the game runs on, not code the project
writes. No GDD system goes in it, so it has no epic, stories or control-manifest
rules: a system that wraps a platform or engine API belongs in Foundation.

For each GDD system, ask:
- Which Lyra piece does it build on? (A system with no Lyra home is flagged for
  the lead programmer; it is never given a separate architecture.)
- Which layer does it belong to?
- What are its module boundaries?
- What does it own exclusively? (data, state, behaviour)

Present the proposed layer assignment and ask for approval before proceeding to
the next section. Record the approved layer map in
`production/session-state/active.md`; it goes into the document at Phase 7.

**Engine awareness check**: For each system assigned to the Core and Foundation
layers, flag if it touches a HIGH or MEDIUM risk engine domain. Show the relevant
engine reference excerpt inline.

---
