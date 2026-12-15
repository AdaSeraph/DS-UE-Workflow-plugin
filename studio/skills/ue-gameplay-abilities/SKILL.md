---
name: ue-gameplay-abilities
description: 'Lyra + GAS (☆ layer 2): GAS the Lyra way. Triggers on GameplayAbility, ASC, GameplayEffect, AttributeSet, gameplay tags, native tags, GameplayMessageSubsystem, ability input, damage execution, gameplay cues, ability not activating. 中文触发：GAS/技能/属性集/效果/伤害计算/Gameplay Tag/标签/游戏消息。'
user-invocable: true
metadata:
  upstream-license: MIT (Copyright (c) 2025 quodsoler, quodsoler/unreal-engine-skills) for references/quodsoler-5.8*/
  provenance: 'references/quodsoler-5.8/, references/quodsoler-5.8-gameplay-tags-messaging/ from quodsoler/unreal-engine-skills 2.0.0 @ f3742d7, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md'
  argument-hint: '[ability, effect or attribute question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-gameplay-abilities/SKILL.md
---

> **DSH invocation:** `/ue-gameplay-abilities [ability, effect or attribute question]`

# GAS Architecture (Lyra Reference Implementation)

> Facts in this skill were verified against the Lyra 5.8 source (file paths cited throughout). Trust them without re-deriving from source; open project files only to confirm project-local customizations or content assets. 本文结论已经过源码核验，无需重复验证。
> **Path base.** `Source/LyraGame/...` and `Plugins/...` paths are relative to the Lyra sample of the project's engine version: `<ENGINE>/Samples/Games/Lyra` in an engine source checkout (Launcher installs do not include it). A project without a `LyraGame` module carries the same classes under its own prefix. 路径相对引擎源码里的 `Samples/Games/Lyra`；没有 LyraGame 模块的项目用本项目前缀的同构类。


Lyra layers a thin, opinionated wrapper over Epic's GameplayAbilities plugin. The load-bearing decisions:

- **ASC lives on the PlayerState** (persists across death/respawn). `ALyraCharacterWithAbilities` is the alternative that hosts the ASC on the pawn (AI/standalone actors). ASC 放在 PlayerState 上，属性在死亡重生后不丢。
- **Everything is granted through `ULyraAbilitySet` data assets** — from PawnData, equipment, or GameFeature actions — never hard-coded on a character.
- **Input is tag-driven**: an `InputTag` rides on the ability spec; the ASC polls pressed/held/released tags each frame in `ProcessAbilityInput`.
- **Damage flows through meta-attributes + executions**; the non-GAS `ULyraHealthComponent` only observes.

## Activation / 何时用

- **Mandatory（Lyra + GAS，☆ 第 2 层）** —— 新建任何能力、GameplayEffect、属性或伤害流程时：一律在 Lyra 基座上用 GAS 的 Lyra 模式（AbilitySet 经 PawnData / Experience 授予、ActivationPolicy/Group、标签关系映射、ASC 在 PlayerState）。先 Lyra（第 1 层）、再 GAS
- Trigger —— 技能不激活、属性不复制、伤害数值对不上
- Trigger —— 决定某个玩法状态该放 GameplayTag、属性还是组件字段
- Trigger —— 要 UE 5.8 口径的全文，或「Deprecated — do not use」替换表（上游 quodsoler 2.0 重写版） → `references/quodsoler-5.8/overview.md`
- Trigger —— Gameplay Tag 本身（原生 tag、tag 容器与查询、ini 来源、tag 事件）与 GameplayMessageSubsystem 消息（上游 quodsoler 2.0） → `references/quodsoler-5.8-gameplay-tags-messaging/overview.md`

**不适用**：`ue-action-system`（非 GAS 轻量方案）只作参考（⊘），不替代 GAS；按键到能力的接线 → `ue-lyra-input`；能力如何随 Experience 授予 → `ue-lyra-experiences`。

## Key classes

| Class | File (Source/LyraGame/) | Role |
|---|---|---|
| `ULyraAbilitySystemComponent` | `AbilitySystem/LyraAbilitySystemComponent.h` | Input polling, activation groups, tag-relationship expansion, failure routing |
| `ULyraAbilitySet` | `AbilitySystem/LyraAbilitySet.h` | Data asset: abilities (+InputTag) / effects / attribute sets; `GiveToAbilitySystem` returns `GrantedHandles` for clean removal |
| `ULyraGameplayAbility` | `AbilitySystem/Abilities/LyraGameplayAbility.h` | Base ability: ActivationPolicy/Group, AdditionalCosts, failure messages, camera mode, `OnPawnAvatarSet` |
| `ULyraAbilityCost` (+ItemTagStack, PlayerTagStack, InventoryItem) | `AbilitySystem/Abilities/LyraAbilityCost*.h` | Instanced additional costs (e.g. ammo); `CheckCost`/`ApplyCost` |
| `ULyraAttributeSet` / `ULyraHealthSet` / `ULyraCombatSet` | `AbilitySystem/Attributes/` | Base + Health/MaxHealth (+Damage/Healing meta) + BaseDamage/BaseHeal |
| `ULyraDamageExecution` / `ULyraHealExecution` | `AbilitySystem/Executions/` | Team/distance/physmat-attenuated damage calc |
| `ULyraAbilityTagRelationshipMapping` | `AbilitySystem/LyraAbilityTagRelationshipMapping.h` | Per-tag block/cancel/required expansion (set from PawnData) |
| `ULyraGameplayCueManager` | `AbilitySystem/LyraGameplayCueManager.h` | Async cue loading policy |
| `ULyraGlobalAbilitySystem` | `AbilitySystem/LyraGlobalAbilitySystem.h` | WorldSubsystem: apply ability/effect to ALL registered ASCs |
| `ULyraGamePhaseSubsystem` / `ULyraGamePhaseAbility` | `AbilitySystem/Phases/` | Nested match-phase state machine (see references/game-phases.md) |
| `ULyraHealthComponent` | `Character/LyraHealthComponent.h` | Non-GAS read access + death state machine |
| `FLyraGameplayEffectContext` | `AbilitySystem/LyraGameplayEffectContext.h` | Adds ability source + CartridgeID to effect context |

## Grant flow — who calls GiveToAbilitySystem

Only three granters exist; every ability in the game arrives via one of them:

1. **PawnData** → `ALyraPlayerState::SetPawnData` grants `PawnData->AbilitySets` (SourceObject = null) and fires `NAME_LyraAbilityReady`.
2. **Equipment** → `FLyraEquipmentList::AddEntry` grants `EquipmentDef->AbilitySetsToGrant` with **SourceObject = the equipment instance** — this is what lets `ULyraGameplayAbility_FromEquipment::GetAssociatedItem` find its item for ammo costs.
3. **GameFeature** → `UGameFeatureAction_AddAbilities` (per experience), listening for `ExtensionAdded`/`NAME_LyraAbilityReady` events; authority-only.

`GiveToAbilitySystem` builds specs from the ability **CDO**, sets `SourceObject`, and adds the entry's `InputTag` into the spec's `DynamicSpecSourceTags` before `GiveAbility`. Teardown: keep the returned `FLyraAbilitySet_GrantedHandles` and call `TakeFromAbilitySystem`.

ASC↔avatar wiring happens in the InitState chain (see ue-lyra-experiences): `PawnExtensionComponent::InitializeAbilitySystem` → `InitAbilityActorInfo(Owner=PlayerState, Avatar=Pawn)` + `SetTagRelationshipMapping`. Lyra's `InitAbilityActorInfo` override additionally: notifies each ability instance via `OnPawnAvatarSet()`, registers with `ULyraGlobalAbilitySystem`, inits `ULyraAnimInstance`, and runs `TryActivateAbilitiesOnSpawn()`.

## Activation model

`ULyraGameplayAbility` defaults: InstancedPerActor, LocalPredicted, `ActivationPolicy=OnInputTriggered`, `ActivationGroup=Independent`.

**ActivationPolicy** (`ELyraAbilityActivationPolicy`):
- `OnInputTriggered` — activates the frame the input tag is pressed.
- `WhileInputActive` — ASC tries to activate it every frame while the tag is held (ability typically ends itself; think automatic fire).
- `OnSpawn` — passive; auto-activates on grant and on avatar set (`TryActivateAbilityOnSpawn`).

**ActivationGroup** (`ELyraAbilityActivationGroup`):
- `Independent` — unrestricted (default).
- `Exclusive_Replaceable` — canceled when any other exclusive starts.
- `Exclusive_Blocking` — blocks all other exclusive abilities while running (e.g. the Death ability).
Tracked in `ActivationGroupCounts`; blocked activations fail with `Ability.ActivateFail.ActivationGroup`.

**Input plumbing** (full detail in ue-lyra-input): key → EnhancedInput → `HeroComponent::Input_AbilityInputTagPressed(Tag)` → `ASC::AbilityInputTagPressed` records spec handles → `ALyraPlayerController::PostProcessInput` calls `ASC::ProcessAbilityInput` each frame, which matches `DynamicSpecSourceTags.HasTagExact(InputTag)` and honors the activation policy. A `Gameplay.AbilityInputBlocked` tag on the ASC clears all ability input. Activation is **deferred to PostProcessInput**, not the input callback.

**Additional costs**: `AdditionalCosts` array of instanced `ULyraAbilityCost` objects, checked in `CheckCost` and paid in `ApplyCost` (some only on hit — `bOnlyApplyCostOnHit`). Ammo is `ULyraAbilityCost_ItemTagStack` reading stat tags on the associated inventory item.

**Failure feedback**: map failure tags → user-facing message or montage in `FailureTagToUserFacingMessages` / `FailureTagToAnimMontage`; broadcast via GameplayMessageSubsystem on `Ability.UserFacingSimpleActivateFail.Message` / `Ability.PlayMontageOnActivateFail.Message`.

**Tag relationships**: `ULyraAbilityTagRelationshipMapping` (referenced by PawnData) expands per-ability-tag Block/Cancel/Required/Blocked sets — centralizing "sprint cancels reload"-style rules in one asset instead of per-ability tag lists. `DoesAbilitySatisfyTagRequirements` also emits `Ability.ActivateFail.IsDead` when blocked by `Status.Death`.

## Attributes & damage (summary — full pipeline in references/damage-pipeline.md)

- `ULyraHealthSet`: `Health` (clamped 0..MaxHealth, **HideFromModifiers** — only executions may change it), `MaxHealth`, meta-attributes `Damage`/`Healing` (transient, zeroed after each execute).
- `ULyraCombatSet`: `BaseDamage`/`BaseHeal`, captured from the **source** ASC by executions (COND_OwnerOnly).
- `ULyraDamageExecution`: BaseDamage × distance attenuation × physical-material attenuation × team multiplier (`ULyraTeamSubsystem::CanCauseDamage`) → `Damage` meta → HealthSet converts to −Health.
- Death: `OnOutOfHealth` → HealthComponent sends `GameplayEvent.Death` → `ULyraGameplayAbility_Death` (Exclusive_Blocking, cancels non-`Ability.Behavior.SurvivesDeath` abilities) → HealthComponent death state machine (`Status.Death.Dying` → `.Dead`, replicated via `OnRep_DeathState`).
- Non-GAS code reads health only through `ULyraHealthComponent` (`GetHealth/GetMaxHealth/OnHealthChanged`).

## Recipes

**New input-bound ability end-to-end**: (1) subclass `ULyraGameplayAbility`, set ActivationPolicy/Group; (2) define `InputTag.Ability.X` tag + `UInputAction`, pair them in the pawn's `ULyraInputConfig::AbilityInputActions`, map the action in an IMC; (3) add `{Ability, Level, InputTag}` to a `ULyraAbilitySet`; (4) reference that set from PawnData, an equipment definition, or a GameFeatureAction_AddAbilities entry. No per-ability C++ binding needed.

**New attribute set**: subclass `ULyraAttributeSet`; declare attributes with `ATTRIBUTE_ACCESSORS` + `ReplicatedUsing` OnReps + `GetLifetimeReplicatedProps`; clamp in `PreAttributeChange`/`PreAttributeBaseChange`; handle meta-attributes in `PostGameplayEffectExecute`. Grant via an AbilitySet entry or GameFeatureAction (supports `InitFromMetaDataTable`).

**Damage-dealing GameplayEffect**: Instant GE + `ULyraDamageExecution` in Executions. Feed `BaseDamage` via the source's CombatSet or a SetByCaller (`SetByCaller.Damage` — see `DamageSelfDestruct` pattern). Grant `Gameplay.DamageImmunity` tag to make a target immune.

**Passive ability**: `ActivationPolicy = OnSpawn`; grant through any ability set. It activates on grant/avatar-set; keep it running (don't end) for持续性 passives.

**Cross-ASC / global effect**: `ULyraGlobalAbilitySystem::ApplyEffectToAll/ApplyAbilityToAll` (e.g. game-wide slow-mo, match modifiers).

**Match phases**: see references/game-phases.md.

## Gotchas

- Set `AbilitySystemGlobalsClassName=/Script/LyraGame.LyraAbilitySystemGlobals` in DefaultGame.ini — without it `FLyraGameplayEffectContext` isn't allocated and the damage execution's `ExtractEffectContext` cast fails.
- The ability-source pointer in the effect context is **not replicated** (authority-only); CartridgeID isn't NetSerialized.
- PlayerState inits the ASC once with a possibly-null pawn in `PostInitializeComponents`; real avatar wiring is redone by PawnExtension — never assume actor info is complete early.
- NonInstanced abilities are rejected (`ensureMsgf` in ASC; `IsDataValid` errors in equipment abilities).
- Death/Reset abilities register their `AbilityTriggers` only on the CDO (`HasAnyFlags(RF_ClassDefaultObject)` guard) — copy this pattern for event-triggered abilities configured in C++.
- Meta attributes (Damage/Healing) are transient — never read them as state or replicate them.
- The GameState owns its **own** ASC for game phases and game-wide cues — phases don't run on player ASCs.
- Replication: player ASC uses `Mixed` mode. If you host the ASC on a pawn instead, use `Minimal` for AI or reconsider; Mixed requires the owner to be the PlayerState/Controller chain.
- `Health` is `HideFromModifiers`: plain additive modifiers to Health are silently impossible — by design, damage must route through the execution (so team checks/immunity always apply).

## Verification Checklist

- [ ] 能力通过数据资产/tag 授予，**没有硬编码在角色类里**
- [ ] 输入走 tag 驱动（`InputTag` 挂在 ability spec 上），与 Enhanced Input 的映射对得上
- [ ] 伤害走 meta attribute + execution，`ULyraHealthComponent` 式的组件只观察不决策
- [ ] 属性钳位在 `PreAttributeChange`；meta attribute 在 `PostGameplayEffectExecute` 结算并清零
- [ ] 授予能力只在服务端（`HasAuthority()`）
- [ ] 需要连击/重复输入的能力：`AbilitySpecInputPressed` **之外还调了 `InvokeReplicatedEvent(InputPressed)`** —— 只调前者 `WaitInputPress` 不会触发（已对 5.8 源码核实）
- [ ] 能力结束路径完整：正常结束、被打断、被取消三种都清理了 task 与 layered move
- [ ] GAS API 已对 `<ENGINE>` 5.8 源码核实
- [ ] 用到 `references/quodsoler-5.8/`、`references/quodsoler-5.8-gameplay-tags-messaging/` 里的引擎 API 前，已对项目锁定的引擎版本核实（上游自述已核实，本模板未复核：UNVERIFIED）

## Cross-system touchpoints

- **Experiences/PawnData** grant ability sets and the tag-relationship mapping (ue-lyra-experiences).
- **Input** delivers tag presses (ue-lyra-input).
- **Equipment** grants weapon abilities with SourceObject wiring for ammo (ue-lyra-inventory-equipment).
- **Interaction** triggers abilities via gameplay events (ue-lyra-interaction).
- Abilities can push **camera modes** (`SetCameraMode`) — see ue-lyra-experiences references/camera.md.

## References

- Experience/GFP entry points into GAS (AddAbilities events, PawnData AbilitySets, `AddGameplayCuePath` applied at GFP **Registering** by Lyra's policy observer — not at activation): `ue-lyra-experiences` → `references/lyra-distill-5.8/06-cross-cutting-gas-input-ui.md`, cards `E.gas.*` (verified UE 5.8.4).
- `references/damage-pipeline.md` — full attribute/execution/death pipeline with code, self-destruct, elimination messages. Read when implementing damage, healing, death, or resurrection.
- `references/game-phases.md` — LyraGamePhaseSubsystem semantics + observer patterns. Read when implementing match flow (warmup/playing/postgame).
