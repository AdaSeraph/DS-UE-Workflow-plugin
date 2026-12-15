# 01 · Why Game Features exist / 设计动机

> Distilled 2026-11-03 against UE **5.8.4** (`AdaSeraph/UnrealEngine5.8@f45729c`). Cards: `cards/A-design-motivation.yaml`.
> Design intent is verified against Epic's own pages (T1); API facts against source (T0).

## The problem: the monolith

A conventional game grows one GameMode/Character/PlayerController that knows every mode, weapon and event.
Every feature adds a dependency into the core; removing one is surgery. Epic's stated goal for Game Features +
Modular Gameplay: **build standalone features, keep the codebase clean, and avoid accidental interactions or
dependencies between unrelated features — most important for live products whose feature set changes over time**
(T1: *Game Features and Modular Gameplay*, card `A.motivation.isolation`).

大钊（InsideUE5 第一篇，UOD2021 讲者）的说法：Subsystem 和 GAS 已在系统层面解耦，GameFeatures 把解耦推进到
**"一整块玩法"** 的颗粒度——来自 Fortnite 不断上线/下线模式与道具的需求（`A.motivation.feature-granularity`）。
类比：普通插件像主板上的板载设备，GameFeature 像 USB 设备，可热插拔。

## The shape of the answer

| Principle | Mechanism (5.8.4) | Card |
|---|---|---|
| Core never knows features | GFP depends on core (its `.uplugin` `Plugins`), never the reverse; Actor classes from core, components from the feature | `A.motivation.dependency-direction` |
| Features are data | A `UGameFeatureData` lists `Actions`; actions inject components / abilities / input / UI | `B.gfd.fields` |
| Actors are empty shells | Receivers (`AddReceiver`) accept injected components; InitState orders their startup | `C.gfcm.receiver`, `C.initstate.interface` |
| On/off at runtime | Bidirectional plugin state machine; `installbundle:` URLs can download later | `A.motivation.hot-plug`, `B.sm.forward-chain` |
| A match picks its features | Lyra Experience lists `GameFeaturesToEnable` + actions | `D.def.fields` |

## GFP ≠ DLC

pak/DLC deliver **assets**; a GFP is a runtime on/off unit of **behaviour**. They combine (a GFP can ride an install
bundle) but solve different problems (`A.motivation.not-dlc`, InsideUE5 part 6).

## Building on Lyra (tradeoffs)

Lyra is a reference architecture whose core changes with each engine release. Projects extend it from their own
modules and GFPs and merge upstream Lyra on upgrade rather than editing `LyraGame` (`A.lyra.tradeoffs`;
x157 *Pros and Cons*, *Upgrading Lyra Core*; forum *Best practices to build upon Lyra*). In this studio that is the
Lyra baseline rule (`<STUDIO>/docs/code-pipeline.md` § Lyra baseline).
