---
name: ue-lyra-inventory-equipment
description: Lyra architecture (★ layer 1, every project) for inventory, equipment, items and weapons. Triggers on item definitions/fragments, InventoryManagerComponent, EquipmentDefinition/Instance, QuickBar, ammo, stat tags, weapon spread, FastArray inventory. 中文触发：背包/装备/物品/武器/弹药/快捷栏。
user-invocable: true
metadata:
  argument-hint: '[item, equipment or weapon question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-lyra-inventory-equipment/SKILL.md
---

> **DSH invocation:** `/ue-lyra-inventory-equipment [item, equipment or weapon question]`

# Lyra Inventory / Equipment / Weapons

> Facts in this skill were verified against the Lyra 5.8 source (file paths cited throughout). Trust them without re-deriving from source; open project files only to confirm project-local customizations or content assets. 本文结论已经过源码核验，无需重复验证。
> **Path base.** `Source/LyraGame/...` and `Plugins/...` paths are relative to the Lyra sample of the project's engine version: `<ENGINE>/Samples/Games/Lyra` in an engine source checkout (Launcher installs do not include it). A project without a `LyraGame` module carries the same classes under its own prefix. 路径相对引擎源码里的 `Samples/Games/Lyra`；没有 LyraGame 模块的项目用本项目前缀的同构类。


## Activation / 何时用

- **Mandatory（Lyra 架构，★ 第 1 层）** —— 新建物品、武器、装备槽、弹药机制时：一律 ItemDefinition + 片段，背包 / 快捷栏在 Controller，装备在 Pawn
- Trigger —— 做背包/装备系统，需要「定义 vs 实例 + 片段组合」的架构
- Trigger —— 弹药、耐久这类每实例可变状态的存放位置决策

**不适用**：无——Lyra 是固定架构，没有 ADR 豁免。武器开火走 GAS 能力（☆ 第 2 层）；`ue-cpp-shooter-framework` 只作射击手感数学的参考（⊘）。从 Lyra Starter Game 起步的项目扩展 Lyra 的物品 / 装备类；只带框架插件的项目按**组合优于继承**的片段思路、用本项目前缀写类。


## Ownership map — the most important mental model

| Component | Lives on | Why |
|---|---|---|
| `ULyraInventoryManagerComponent` | **PlayerController** | Items survive pawn death/respawn |
| `ULyraQuickBarComponent` | **PlayerController** (UControllerComponent) | Slot state survives respawn |
| `ULyraWeaponStateComponent` | **PlayerController** | Hit markers + ticks the active weapon |
| `ULyraEquipmentManagerComponent` | **Pawn** (UPawnComponent) | Equipment is tied to the physical body, dies with it |
| ASC | **PlayerState** | Standard Lyra (see ue-gameplay-abilities) |

装备随 Pawn 生死，背包/快捷栏随 Controller 存活。Mixing these owners up is the classic null-component bug: `QuickBar::FindEquipmentManager` deliberately hops Controller→Pawn.

Data flow: `ItemDefinition (const CDO + fragments)` → inventory creates `ItemInstance` (runtime + stat tags) → quickbar slot points at instance → `SetActiveSlotIndex` reads `EquippableItem` fragment → `EquipmentManager.EquipItem(EquipmentDef)` → spawns `EquipmentInstance` + actors, grants AbilitySets to ASC → fire abilities find their way back via SourceObject→Instigator.

## Key classes

| Class | File (Source/LyraGame/) | Role |
|---|---|---|
| `ULyraInventoryItemDefinition` | `Inventory/LyraInventoryItemDefinition.h` | `Const, Abstract` — pure CDO data: DisplayName + Instanced `Fragments` array; `FindFragmentByClass` |
| `ULyraInventoryItemFragment` | same | `EditInlineNew` fragment base; hook `OnInstanceCreated(Instance)` |
| `ULyraInventoryItemInstance` | `Inventory/LyraInventoryItemInstance.h` | Runtime UObject: replicated `ItemDef` + `FGameplayTagStackContainer StatTags` (ammo etc.) |
| `ULyraInventoryManagerComponent` | `Inventory/LyraInventoryManagerComponent.h` | `FLyraInventoryList` (FastArray of {Instance, StackCount}); replicates instances as subobjects |
| `InventoryFragment_EquippableItem / SetStats / QuickBarIcon / PickupIcon / ReticleConfig` | `Inventory/`, `Weapons/` | Equip link / initial stat tags / UI brushes / reticle widgets |
| `IPickupable` / `UPickupableStatics` | `Inventory/IPickupable.h` | `FInventoryPickup{Templates, Instances}` → AddPickupToInventory |
| `ULyraEquipmentDefinition` | `Equipment/LyraEquipmentDefinition.h` | `InstanceType`, `AbilitySetsToGrant`, `ActorsToSpawn` (mesh + socket + transform) |
| `ULyraEquipmentInstance` | `Equipment/LyraEquipmentInstance.h` | Runtime equipment: `SpawnEquipmentActors`, `OnEquipped/OnUnequipped` (+K2 events), `Instigator` |
| `ULyraEquipmentManagerComponent` | `Equipment/LyraEquipmentManagerComponent.h` | `EquipItem/UnequipItem`; grants/revokes ability sets |
| `ULyraGameplayAbility_FromEquipment` | `Equipment/` | `GetAssociatedEquipment` (spec SourceObject) / `GetAssociatedItem` (equipment Instigator) |
| `ULyraQuickBarComponent` | `Equipment/LyraQuickBarComponent.h` | Slots; `SetActiveSlotIndex` (Server RPC); broadcasts slot messages |
| `ULyraWeaponInstance` / `ULyraRangedWeaponInstance` | `Weapons/` | Equip timestamps, anim-layer selection / spread-heat model, `ILyraAbilitySourceInterface` |
| `ULyraGameplayAbility_RangedWeapon` | `Weapons/` | Client traces → TargetData → server validate → damage GE |
| `ALyraWeaponSpawner` | `Weapons/LyraWeaponSpawner.h` | World pickup pad with cooldown |
| `FGameplayTagStackContainer` | `System/GameplayTagStack.h` | Replicated {Tag→Count} FastArray with O(1) query cache |

## Definition vs Instance + fragments

- **Definition = const CDO**. Never instantiated; queried via `GetDefault<>(ItemDef)->FindFragmentByClass<T>()`. Fragments are orthogonal capabilities composed in the editor (equippable + icons + stats + reticle) — no class hierarchy explosion. Systems opt in by querying; missing fragment = not handled. 组合优于继承。
- **Instance = runtime state**. Only `ItemDef` ref + `StatTags`. Stat tags are the *only* mutable per-item state (ammo, charges), mutated server-only via `AddStatTagStack/RemoveStatTagStack`.
- **`OnInstanceCreated`** is the extension seam: `InventoryFragment_SetStats` seeds initial tags (e.g. `Lyra.Weapon.MagazineAmmo=30`) when the inventory creates an instance.

## Replication scheme

Two layers — copy this pattern for any custom runtime-UObject list:
1. `FLyraInventoryList : FFastArraySerializer` — delta-serializes entries; Post/PreReplicated hooks broadcast `Lyra.Inventory.Message.StackChanged` gameplay messages for reactive UI.
2. Instances are **registered replicated subobjects** (`AddReplicatedSubObject` on add, remove on removal; `IsSupportedForNetworking()=true` on the instance). A TObjectPtr in a FastArray replicates only the *reference* — forget subobject registration and clients see null instances.

Equipment uses the identical scheme (`FLyraEquipmentList`).

## Equip pipeline

`QuickBar::SetActiveSlotIndex` (Server RPC) → `UnequipItemInSlot` → `EquipItemInSlot`:
1. Slot item → `FindFragmentByClass<UInventoryFragment_EquippableItem>()` → EquipmentDefinition.
2. `EquipmentManager->EquipItem(Def)`: `NewObject<EquipmentInstance>(Pawn)` (outer = **pawn**, basis of `GetPawn()`); grant `AbilitySetsToGrant` to the ASC with **SourceObject = equipment instance**, storing `GrantedHandles` (NotReplicated — server-only bookkeeping); `SpawnEquipmentActors` attach to mesh sockets; `OnEquipped` (fires on clients via PostReplicatedAdd too).
3. **Crucially**: `EquippedItem->SetInstigator(SlotItem)` — links equipment back to the inventory item.

Unequip: `TakeFromAbilitySystem` (revokes everything), `DestroyEquipmentActors`, `OnUnequipped`.

**The two-hop lookup** every weapon ability relies on: spec `SourceObject` → EquipmentInstance → `GetInstigator()` → ItemInstance. If equipment is created outside the quickbar path without `SetInstigator`, `GetAssociatedItem()` returns null and every ammo cost silently fails.

## Ammo pattern

Ammo = stat tags on the item instance. Fire ability (a `_FromEquipment` subclass) adds `ULyraAbilityCost_ItemTagStack` to AdditionalCosts: `CheckCost` reads `GetStatTagStackCount(Tag)`, `ApplyCost` removes stacks (server). Reload = `AddStatTagStack`. UI reads the same tags via inventory messages.

## Weapons (fire flow + spread — full detail in references/weapons.md)

Client-predicted targeting with server confirmation: ability activates → local traces with spread → `FLyraGameplayAbilityTargetData_SingleTargetHit` → `CallServerSetReplicatedTargetData` → server validates (hook exists, currently permissive) + confirms hit markers via `ClientConfirmTargetData` → `CommitAbility` pays ammo → BP `OnRangedWeaponTargetDataReady` applies the damage GE. Spread is a heat model on `ULyraRangedWeaponInstance` (curves: heat→spread, heat→heat-per-shot, heat→cooldown) with multipliers for moving/crouching/jumping/aiming and first-shot accuracy. The weapon instance is ticked by `ULyraWeaponStateComponent` on the controller (UObjects can't tick).

## Recipes

**New item**: BP asset of `ULyraInventoryItemDefinition`; add fragments: SetStats (ammo), QuickBarIcon, PickupIcon, EquippableItem (→ equipment def) if wieldable. C++ only for new fragment types (subclass fragment, override `OnInstanceCreated`).

**Equipment granting abilities**: `ULyraEquipmentDefinition` BP: InstanceType, `AbilitySetsToGrant` (sets carry InputTags), `ActorsToSpawn` (mesh + socket). Grant/revoke is automatic on equip/unequip.

**New weapon (full stack)**: (1) item def with EquippableItem + SetStats + ReticleConfig fragments; (2) equipment def with `InstanceType=ULyraRangedWeaponInstance` (tune spread curves, `BulletsPerCartridge`, damage falloff) + fire-ability AbilitySet; (3) fire ability = BP subclass of `ULyraGameplayAbility_RangedWeapon`: call `StartRangedWeaponTargeting`, implement `OnRangedWeaponTargetDataReady` → apply damage GE; (4) ammo cost as above.

**World pickup**: `ALyraWeaponSpawner` (pad with respawn cooldown) or implement `IPickupable` + interaction (see ue-lyra-interaction).

**Non-weapon equipment** (armor, trinkets): same pipeline without a weapon instance — equipment def + ability sets (passive GEs/abilities) is enough.

## Gotchas

- Instance outers are **actors** (pawn/controller), not components (UE-127172 workaround); `EquipmentInstance::GetWorld()` is overridden accordingly.
- `GrantedHandles` NotReplicated → only the server can revoke; never try client-side.
- Missing `AddReplicatedSubObject` → null instances on clients.
- Equipment abilities must be Instanced (IsDataValid enforces).
- No WeaponStateComponent on the controller → spread never cools down, no hit markers.
- First-shot accuracy reads the `Lyra.Weapon.SteadyAimingCamera` camera-mode blend weight — custom ADS camera modes must carry that tag.
- Anim layers: `WeaponInstance::PickBestAnimLayer` feeds the character AnimBP's linked-layer selection (cosmetic only, tag-driven — see `FLyraAnimLayerSelectionSet`).

## Verification Checklist

- [ ] Definition 是 const CDO，**从不实例化**，只通过 `GetDefault<>()->FindFragmentByClass<T>()` 查询
- [ ] 每实例可变状态只放在 stat tags 里，且**只在服务端**通过 `AddStatTagStack` / `RemoveStatTagStack` 改
- [ ] 能力组合通过片段（fragment）拼装，没有为每种组合建子类
- [ ] 缺失片段的处理是「不支持该能力」而非崩溃
- [ ] `OnInstanceCreated` 用作初始化扩展点（如塞初始弹药）
- [ ] 装备授予的 AbilitySet 正确设置了 SourceObject（弹药消耗、伤害来源都依赖它）
- [ ] 复制方案与所有权图一致（正文 §Ownership map）


## Cross-system touchpoints

- **GAS**: AbilitySet SourceObject wiring; ammo as additional cost; damage execution reads the weapon as `ILyraAbilitySourceInterface` (ue-gameplay-abilities references/damage-pipeline.md).
- **Interaction**: pickups via IPickupable (ue-lyra-interaction).
- **UI**: quickbar/inventory driven by gameplay messages (`Lyra.QuickBar.Message.*`); reticles from the ReticleConfig fragment (ue-lyra-ui).
- **Experiences**: the inventory/quickbar components are injected per-experience via GameFeatureAction_AddComponents (ue-lyra-experiences).

## References

- `references/weapons.md` — ranged weapon targeting, TargetData validation, spread/heat math, hit markers. Read when implementing or tuning any shooting mechanic.
