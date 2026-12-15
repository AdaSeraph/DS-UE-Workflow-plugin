---
name: ue-lyra-interaction
description: Lyra architecture (★ layer 1, every project) for interactables and pickups. Triggers on IInteractableTarget, InteractionOption, GrantNearbyInteraction, interact prompt, press E to interact, pickups, doors, hold-to-interact. 中文触发：交互/互动/拾取/按 E 交互/交互提示。
user-invocable: true
metadata:
  upstream-license: MIT (Copyright (c) 2026 UnrealXu, UnrealXu/UnrealEngine5-Skills) for references/unrealxu-*/
  provenance: 'references/unrealxu-world-interaction/ from UnrealXu/UnrealEngine5-Skills @ c21bb87, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md'
  argument-hint: '[interactable or interaction-flow question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-lyra-interaction/SKILL.md
---

> **DSH invocation:** `/ue-lyra-interaction [interactable or interaction-flow question]`

# Lyra Interaction System

> Facts in this skill were verified against the Lyra 5.8 source (file paths cited throughout). Trust them without re-deriving from source; open project files only to confirm project-local customizations or content assets. 本文结论已经过源码核验，无需重复验证。
> **Path base.** `Source/LyraGame/...` and `Plugins/...` paths are relative to the Lyra sample of the project's engine version: `<ENGINE>/Samples/Games/Lyra` in an engine source checkout (Launcher installs do not include it). A project without a `LyraGame` module carries the same classes under its own prefix. 路径相对引擎源码里的 `Samples/Games/Lyra`；没有 LyraGame 模块的项目用本项目前缀的同构类。


A two-sided, GAS-routed design with **zero coupling** between players and world objects:

- **Interactable (被交互物, supply side)**: implements `IInteractableTarget`, returns `FInteractionOption` structs describing "what can be done with me" — passive data, knows nothing about who's looking.
- **Interactor (交互者, demand side)**: the player has one passive ability, `ULyraGameplayAbility_Interact`, that scans, presents prompts as indicator widgets, and triggers the chosen option on key press.

The only contract between the two sides: the `FInteractionOption` struct + the gameplay event tag `Ability.Interaction.Activate`. New interactables never touch player code.

## Activation / 何时用

- **Mandatory（Lyra 架构，★ 第 1 层）** —— 新建任何可交互物、拾取物时：一律 `IInteractableTarget` + 交互能力
- Trigger —— 做交互系统：拾取、坐下、开门、按钮、载具上车
- Trigger —— 需要「被交互物只描述能做什么，交互者决定怎么做」的解耦
- Trigger —— 拾取 / 刷新器 / 世界交互的流程与故障清单 → `references/unrealxu-world-interaction/overview.md`

**不适用**：UI 提示的渲染 → `ue-lyra-ui` / `ue-ui-umg-slate`。Lyra 是固定架构，没有 ADR 豁免（`code-pipeline.md` § Lyra baseline）。


## Key classes

| Class | File (Source/LyraGame/Interaction/) | Role |
|---|---|---|
| `IInteractableTarget` | `IInteractableTarget.h` | Interface: `GatherInteractionOptions(Query, OptionBuilder)`; optional `CustomizeInteractionEventData` |
| `FInteractionOption` | `InteractionOption.h` | Text/SubText, widget class, and two trigger payloads (below); has `operator==` for dedup |
| `FInteractionQuery` | `InteractionQuery.h` | Requesting avatar/controller context |
| `IInteractionInstigator` | `IInteractionInstigator.h` | Optional arbitrator on the pawn: `ChooseBestInteractionOption` when >1 option |
| `UInteractionStatics` | `InteractionStatics.h` | Extract interactable targets from actors/overlaps/hits |
| `ULyraGameplayAbility_Interact` | `Abilities/LyraGameplayAbility_Interact.h` | The passive scanner ability (Abstract; BP subclass GA_Interact does the wiring) |
| `UAbilityTask_GrantNearbyInteraction` | `Tasks/` | Server: sphere-overlap loop, pre-grants option abilities |
| `UAbilityTask_WaitForInteractableTargets_SingleLineTrace` | `Tasks/` | Client: camera line-trace loop feeding the prompt list |
| `IPickupable` / `UPickupableStatics` | `../Inventory/IPickupable.h` | Pickup contract → inventory |
| `ALyraWorldCollectable` | ShooterCore plugin | Reference actor implementing both interfaces |

## How it works

**Grant loop (server)**: `GrantAbilitiesForNearbyInteractors` sphere-overlaps `Lyra_TraceChannel_Interaction` (ECC_GameTraceChannel1) every `InteractionScanRate` (0.1s) within `InteractionScanRange` (500). For each option with `InteractionAbilityToGrant`, grants it to the **player's** ASC once (cached by `FObjectKey(AbilityClass)`). 能力提前授予，按键时零延迟。

**Present loop (client)**: `WaitForInteractableTargets_SingleLineTrace` camera-traces on a timer; `UpdateInteractableOptions` resolves each option to a target ASC + spec handle, filters by `CanActivateAbility` (cooldown/cost/tag blocks auto-hide prompts), dedups against current options, and broadcasts `InteractableObjectsChanged` only on change. The BP spawns one `UIndicatorDescriptor` per option (widget = option's `InteractionWidgetClass` or the ability's default) registered with `ULyraIndicatorManagerComponent`.

**Trigger**: on interact input (`InputTag.Ability.Interact` via `WaitInputPress`), `TriggerInteraction()` builds `FGameplayEventData{EventTag=Ability.Interaction.Activate, Instigator=avatar, Target=interactable}`, lets the target customize the payload, then `TriggerAbilityFromGameplayEvent` on the resolved ASC. The option ability must have an AbilityTrigger for `Ability.Interaction.Activate`.

## Two trigger styles — choose deliberately

- **(a) Grant to interactor** — set `InteractionAbilityToGrant`. The ability runs on the *player*. For actions the player performs: pick up, sit, inspect. (Both shipped examples use this: `GA_Interaction_Collect`, `GA_Interaction_Sit`.)
- **(b) Target's own ASC** — fill `TargetAbilitySystem` + `TargetInteractionAbilityHandle` in the option. The ability runs on the *object* — for objects owning logic/state: a button opening a networked door, shared machines, vehicles. Use `CustomizeInteractionEventData` to retarget the payload (e.g. button → door actor).

## Recipes

**New interactable (C++)** — copy `ALyraWorldCollectable` (~10 lines): implement `IInteractableTarget`, in `GatherInteractionOptions` call `OptionBuilder.AddInteractionOption(Option)` with Text + `InteractionAbilityToGrant` + optional widget class. **Collision must respond to the interaction channel** — use the shipped preset `Interactable_BlockDynamic` (DefaultEngine.ini), which sets `Lyra_TraceChannel_Interaction` to **Overlap**. Overlap satisfies BOTH scans: the grant loop is an overlap query, and the present loop uses `LineTraceMultiByProfile`, a multi-trace that reports touch (overlap) hits along the ray. Block also works but is not required.

**New interactable (BP)**: reparent to `ALyraWorldCollectable`, edit the exposed Option struct. Reference: `B_InteractableChair`, `B_InteractableRock` in ShooterExplorer.

**Door via target ASC**: door actor gets an ASC + granted "open" ability (trigger = `Ability.Interaction.Activate`); button's option fills `TargetAbilitySystem`/handle; optionally `CustomizeInteractionEventData` stuffs the door into the payload.

**Pickup item**: implement `IPickupable::GetPickupInventory()` returning item defs/instances; use `GA_Interaction_Collect` as the option ability — it calls `UPickupableStatics::AddPickupToInventory` (authority) into `ULyraInventoryManagerComponent`. See ue-lyra-inventory-equipment.

**Custom prompt widget**: UserWidget implementing `IIndicatorWidgetInterface` (`BindIndicator`/`UnbindIndicator`; the descriptor's DataObject is the target actor). Copy `W_InteractionPrompt`. Assign per-option or via the ability default.

**Hold-to-interact**: the option ability decides duration (montage, timer). Broadcast `FLyraInteractionDurationMessage{Instigator, Duration}` on `Ability.Interaction.Duration.Message` so UI can show a progress ring — it's a message contract, not a built-in timer.

**Tune scanning**: `InteractionScanRate`/`InteractionScanRange` on the GA_Interact subclass (grant loop) AND the trace task's pins in the BP graph (present loop) — keep consistent.

**How the player gets the Interact ability**: standard Lyra pattern — the experience grants it. `B_TestInventoryExperience` → ActionSet `LAS_InventoryTest` → AddAbilities (AbilitySet with GA_Interact bound to `InputTag.Ability.Interact`) + AddInputBinding (IMC + InputConfig mapping the key). Your experience needs the equivalent.

## Gotchas

- **Client prompt delay**: grants happen on the server; the client's present loop needs the replicated spec before the prompt shows. A brief delay after entering range is normal.
- **Grants are never revoked** while the interact ability runs — `InteractionAbilityCache` only adds. Fine for small option sets; a leak risk with many distinct option abilities.
- **Options need stable identity**: dedup uses `operator==` (interactable, payloads, widget class, `Text.IdenticalTo`). Rebuilding Text fresh each `GatherInteractionOptions` call → options "change" every scan → indicator churn/flicker. Return stable values.
- **Cache key is the ability class**, not instance — per-target behavior differences need distinct ability classes (or style b).
- **No collision → invisible**: both loops rely on the interaction trace channel (default response is Ignore); interface alone does nothing. The shipped `Interactable_BlockDynamic` preset (Overlap on the channel) is the canonical setup.
- **`TriggerInteraction` uses `CurrentOptions[0]`** — multiple options require `IInteractionInstigator` on the pawn to arbitrate.
- **Net relevance**: for style (b), the target actor + ASC must be relevant to the interacting client or the spec lookup fails.

## Verification Checklist

- [ ] 交互物只实现 `IInteractableTarget` 返回选项数据，**不知道谁在看它**
- [ ] 两种触发方式（授予给交互者 / 目标自己的 ASC）选择有理由：玩家动作用前者，对象自身逻辑（门、机器、载具）用后者
- [ ] **碰撞配置到位** —— 交互 trace 通道默认 Ignore，只实现接口不配碰撞 = 完全不可见
- [ ] 选项的 `operator==` 标识稳定 —— 每次扫描重建 Text 会导致提示闪烁
- [ ] 多选项场景实现了 `IInteractionInstigator` 仲裁（否则永远只触发 `CurrentOptions[0]`）
- [ ] 目标 ASC 方式下，目标 Actor 对交互客户端**网络相关**（不相关则 spec 查找失败）
- [ ] 知道授予的能力在交互能力运行期间**不会被回收**——选项种类多时是泄漏风险
- [ ] 用到 `references/unrealxu-world-interaction/` 里的引擎 API 前，已对项目锁定的引擎版本核实（上游自述已核实，本模板未复核：UNVERIFIED）

## Cross-system touchpoints

- **GAS** (ue-gameplay-abilities): trigger = gameplay event; prompts filtered by CanActivateAbility; the scanner itself is an OnSpawn passive ability.
- **Inventory** (ue-lyra-inventory-equipment): IPickupable → AddPickupToInventory.
- **UI** (ue-lyra-ui): prompts are the indicator system (`UIndicatorDescriptor` + manager on the controller).
- **Input/Experience**: interact key + ability granting arrive via the experience (ue-lyra-experiences, ue-lyra-input).
