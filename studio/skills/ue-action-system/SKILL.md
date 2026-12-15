---
name: ue-action-system
description: 'Lightweight non-GAS action/buff system in UE C++ (ActionRoguelike model). Triggers on ActionComponent, Action, buff, debuff, DoT, ActionEffect, GrantsTags/BlockedTags. 中文触发：轻量技能系统/增益/减益/持续伤害。Reference only (⊘): project abilities are Lyra + GAS (ue-gameplay-abilities).'
user-invocable: true
metadata:
  version: 1.0.0
  source: ActionRoguelike (UE 5.6) / ActionSystem
  argument-hint: '[action or buff system question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-action-system/SKILL.md
---

> **DSH invocation:** `/ue-action-system [action or buff system question]`

# UE Action System (lightweight GAS alternative)

You are an expert in building a custom, GameplayTag-driven ability and attribute
system in Unreal Engine C++. This mirrors the design of the full Gameplay Ability
System (GAS) but stays small, readable, and fully C++/Blueprint hybrid — the
approach used in the ActionRoguelike sample game. Reach for it when the full GAS is
overkill but you still want replicated abilities, cooldowns, tag gating, buffs, and
a flexible attribute pipeline.

## Activation / 何时用

- **仅作参考（⊘）** —— 项目代码架构固定为 Lyra + GAS，本 skill 不作为项目的能力系统。只在要把某个技巧（tag 启停、DoT 节拍、复制的 UObject 动作）移植进 GAS 能力时读它
- Trigger —— 出现 Action / ActionComponent、buff / debuff、持续伤害 DoT、属性集、冷却、按 tag 启停
- Trigger —— 设计一个会复制的 UObject 能力，或 tag 驱动的属性/伤害管线

**不适用**：写项目的能力、buff、伤害代码 → 一律 `ue-gameplay-abilities`（Lyra + GAS，☆）。两套系统**不要在同一条伤害管线里混用**。


## When to use this vs. full GAS

Use this pattern when you want: a small number of abilities, a clear damage/attribute
flow you can debug by reading it, easy Blueprint subclassing of individual abilities,
and no dependency on `GameplayAbilities`. Use full GAS (`ue-gameplay-abilities`) when
you need prediction, complex gameplay effects with modifiers/executions, ability
tasks, or ecosystem compatibility.

## Architecture

```
AActor (Pawn / AI / world actor)
  └── URogueActionComponent  (UActorComponent, replicated)
        ├── TArray<URogueAction*> Actions      (replicated sub-objects)
        ├── URogueAttributeSet*   AttributeSet (replicated sub-object)
        └── FGameplayTagContainer ActiveGameplayTags  (status/state tags)

URogueAction (UObject, Blueprintable, networked)
  ├── ActivationTag      — start/stop by tag, no hard reference
  ├── GrantsTags         — added to owner while running
  ├── BlockedTags        — cannot start if owner has any
  ├── Cooldown           — CooldownTime / CooldownUntil (game seconds)
  └── URogueActionEffect (subclass) — timed buff/DoT with Duration/Period/Stacks
```

The component is the hub. Actions are UObjects it owns and replicates. The
AttributeSet holds the actor's stats. Everything is addressed by `FGameplayTag`
so gameplay code never needs hard class references.

**Build.cs**: `GameplayTags` (+ your own module). No `GameplayAbilities` needed.

## The Action (ability) base class

An Action is a `UObject`, not an Actor — cheap to instance, owned by the component,
and networked via the component's registered sub-object list.

```cpp
UCLASS(Blueprintable)
class URogueAction : public UObject
{
    GENERATED_BODY()
protected:
    UPROPERTY(EditDefaultsOnly, Category="Tags")
    FGameplayTagContainer GrantsTags;   // applied to owner while active
    UPROPERTY(EditDefaultsOnly, Category="Tags")
    FGameplayTagContainer BlockedTags;  // owner must have none of these to start

    UPROPERTY(EditDefaultsOnly, Category="Action")
    FGameplayTag ActivationTag;         // how the component finds this action

    UPROPERTY(Transient, Replicated)
    TObjectPtr<URogueActionComponent> ActionComp;

    UPROPERTY(Transient, ReplicatedUsing="OnRep_RepData")
    FActionRepData RepData;             // { bIsRunning, Instigator }
    UPROPERTY(Transient, Replicated) float TimeStarted = 0;
    UPROPERTY(Transient, Replicated) float CooldownUntil = 0;
    UPROPERTY(EditDefaultsOnly, Category="Cooldown") float CooldownTime;

public:
    UFUNCTION(BlueprintNativeEvent) bool CanStart(AActor* Instigator);
    UFUNCTION(BlueprintNativeEvent) void StartAction(AActor* Instigator);
    UFUNCTION(BlueprintNativeEvent) void StopAction(AActor* Instigator);
    bool IsRunning() const { return RepData.bIsRunning; }

    // A UObject has no world by default — route through the outer component/owner
    // so timers, traces, and spawns work. Without this, GetWorld() returns null.
    virtual UWorld* GetWorld() const override;
    // Required so the action can be a replicated sub-object.
    virtual bool IsSupportedForNetworking() const override { return true; }
};
```

`CanStart` should check `BlockedTags` against the component's active tags and the
cooldown; `StartAction` sets `RepData.bIsRunning = true`, records `TimeStarted`,
appends `GrantsTags`, and broadcasts `OnActionStarted`. `StopAction` clears the
running flag and removes `GrantsTags`. Keep the running/cooldown state in
**replicated** properties so clients see the ability's state without extra RPCs.

**Why `GetWorld()` override matters:** a plain `UObject` isn't in the world, so
timers and `SpawnActor` fail silently. Return the outer component's world:

```cpp
UWorld* URogueAction::GetWorld() const
{
    if (const UActorComponent* Comp = Cast<UActorComponent>(GetOuter()))
        return Comp->GetWorld();
    return nullptr;
}
```

## The Action Component

Owns actions and attributes, drives start/stop, and is the network authority point.

```cpp
UCLASS(ClassGroup=(RogueGame), meta=(BlueprintSpawnableComponent))
class URogueActionComponent : public UActorComponent
{
    GENERATED_BODY()
protected:
    UPROPERTY(EditAnywhere, Category="Actions")
    TArray<TSubclassOf<URogueAction>> DefaultActions;   // granted at BeginPlay

    UPROPERTY(Transient, ReplicatedUsing=OnRep_Actions)
    TArray<TObjectPtr<URogueAction>> Actions;           // live instances

    UPROPERTY(Transient)                                  // non-replicated fast path
    TMap<FGameplayTag, TObjectPtr<URogueAction>> CachedActions;

    UPROPERTY(EditAnywhere, Instanced, NoClear, ReplicatedUsing=OnRep_AttributeSet)
    TObjectPtr<URogueAttributeSet> AttributeSet;

    FGameplayTagContainer ActiveGameplayTags;

    UFUNCTION(Server, Reliable) void ServerStartAction(AActor* Instigator, FGameplayTag ActionName);
    UFUNCTION(Server, Reliable) void ServerStopAction(AActor* Instigator, FGameplayTag ActionName);
public:
    URogueActionComponent()
    {
        SetIsReplicatedByDefault(true);
        // Opt into the modern per-object replication list so Actions and the
        // AttributeSet replicate as owned sub-objects (UE 5.1+).
        bReplicateUsingRegisteredSubObjectList = true;
    }
    void AddAction(AActor* Instigator, TSubclassOf<URogueAction> ActionClass);
    bool StartActionByName(AActor* Instigator, FGameplayTag ActionName);
    bool StopActionByName(AActor* Instigator, FGameplayTag ActionName);
};
```

### Start/stop flow (client request → server authority)

`StartActionByName` runs on whoever calls it, but only the **server** actually
mutates state; a client forwards the request via a Server RPC. This keeps a single
source of truth while still letting the local player press the button.

```cpp
bool URogueActionComponent::StartActionByName(AActor* Instigator, FGameplayTag ActionName)
{
    if (TObjectPtr<URogueAction>* Found = CachedActions.Find(ActionName))
    {
        URogueAction* Action = Found->Get();
        if (!Action->CanStart(Instigator))
            return false;                       // blocked/cooldown/etc.

        if (!GetOwner()->HasAuthority())
            ServerStartAction(Instigator, ActionName);   // client → ask server
        else
            Action->StartAction(Instigator);             // server does the work
        return true;
    }
    return false;
}
void URogueActionComponent::ServerStartAction_Implementation(AActor* Instigator, FGameplayTag ActionName)
{
    StartActionByName(Instigator, ActionName);           // re-enters, now with authority
}
```

Use `CachedActions` (a non-replicated `TMap<Tag, Action>`) for O(1) lookups; rebuild
it in `OnRep_Actions` and when granting/removing actions so both server and client
keep it in sync with the replicated `Actions` array.

### Granting actions and sub-object replication

```cpp
void URogueActionComponent::AddAction(AActor* Instigator, TSubclassOf<URogueAction> ActionClass)
{
    if (!GetOwner()->HasAuthority()) return;             // server grants only
    URogueAction* NewAction = NewObject<URogueAction>(GetOwner(), ActionClass);
    NewAction->Initialize(this);
    Actions.Add(NewAction);
    CachedActions.Add(NewAction->GetActivationTag(), NewAction);
    AddReplicatedSubObject(NewAction);                   // <-- makes it replicate
}
```

`AddReplicatedSubObject` (paired with `bReplicateUsingRegisteredSubObjectList`) is
how a `UObject` you own gets replicated — see `ue-network-replication` for the full
sub-object replication pattern. Also register the AttributeSet the same way in
`InitializeComponent`/`BeginPlay` on the authority.

## Attributes

An attribute is a small struct, not a bare float, so you can separate a permanent
`Base` (saved to disk, changed by level-ups) from a transient `Modifier` (buffs,
equipped items, re-applied on load). Public code always reads `GetValue()`.

```cpp
USTRUCT(BlueprintType)
struct FRogueAttribute
{
    GENERATED_BODY()
    UPROPERTY(EditDefaultsOnly) float Base = 0.f;       // persistent
    UPROPERTY(Transient)        float Modifier = 0.f;   // buffs/items
    float GetValue() const { return FMath::Max(Base + Modifier, 0.f); }
};
```

The AttributeSet is a `UObject` holding several `FRogueAttribute` properties. It
builds a `TMap<FGameplayTag, FRogueAttribute*>` cache by reflecting over its own
`FStructProperty` fields and turning each field name into `Attribute.<Name>`:

```cpp
for (TFieldIterator<FStructProperty> It(GetClass()); It; ++It)
{
    FRogueAttribute* Attr = It->ContainerPtrToValuePtr<FRogueAttribute>(this);
    FGameplayTag Tag = FGameplayTag::RequestGameplayTag(FName("Attribute." + It->GetName()));
    AttributeCache.Add(Tag, Attr);
}
```

This means adding a new attribute is just declaring `FRogueAttribute Stamina;` — the
cache and tag (`Attribute.Stamina`) appear automatically. Subclass the set per actor
type (Health → Pawn adds AttackDamage/MoveSpeed → Survivor adds Rage/Credits →
Monster). Override `PostAttributeChanged()` to clamp derived values (e.g. clamp
`Health.Base` to `HealthMax`).

### Applying an attribute change

Route all changes through one function so listeners, clamping, and replication stay
consistent. Pass a `FAttributeModification` (attribute tag, magnitude, instigator,
`AddModifier`/`AddBase`/`OverrideBase`, and context tags such as `Context.Reflected`):

```cpp
bool URogueActionComponent::ApplyAttributeChange(const FAttributeModification& Mod)
{
    FRogueAttribute* Attr = GetAttribute(Mod.AttributeTag);
    if (!Attr) return false;
    switch (Mod.ModifyType)
    {
        case EAttributeModifyType::AddModifier:  Attr->Modifier += Mod.Magnitude; break;
        case EAttributeModifyType::AddBase:      Attr->Base     += Mod.Magnitude; break;
        case EAttributeModifyType::OverrideBase: Attr->Base      = Mod.Magnitude; break;
    }
    AttributeSet->PostAttributeChanged();                // clamp derived values
    BroadcastAttributeChanged(Mod.AttributeTag, Attr->GetValue(), Mod);
    return true;
}
```

Attribute changes are **server-authoritative** (`BlueprintAuthorityOnly`). The
replicated attribute (e.g. `Health` with `ReplicatedUsing=OnRep_Health`) fires the
OnRep on clients so UI reacts; the OnRep should broadcast the same change delegate
locally so both server and client update health bars identically.

### Attribute change listeners

Expose both a C++ multicast delegate and a Blueprint-dynamic delegate per attribute
tag, so gameplay (C++) and UI (Blueprint/UMG) can subscribe to "Health changed":

```cpp
FAttributeChangedSignature& GetAttributeListenerDelegate(FGameplayTag InTag);   // C++
void AddDynamicAttributeListener(FAttributeChangedDynamicSignature Event,
    FGameplayTag InTag, bool bCallImmediately = false);                         // BP
```

`bCallImmediately` is worth supporting: UI that binds after the value already
changed still needs the current value once on bind.

## Damage as an attribute change

Damage is not special — it's an attribute change to `Attribute.Health` with a
negative magnitude, funneled through a static helper so all damage shares one path
(dead checks, damage coefficient from the instigator's `AttackDamage`, context tags):

```cpp
bool URogueGameplayFunctionLibrary::ApplyDamage(AActor* DamageCauser, AActor* Target,
    float DamageCoefficient, FGameplayTagContainer ContextTags)
{
    URogueActionComponent* TargetComp = URogueActionComponent::GetActionComponent(Target);
    URogueActionComponent* InstComp   = URogueActionComponent::GetActionComponent(DamageCauser);
    float BaseDamage = InstComp->GetAttributeValue(SharedGameplayTags::Attribute_AttackDamage);
    float Final = -(BaseDamage * DamageCoefficient);
    return TargetComp->ApplyAttributeChange({ SharedGameplayTags::Attribute_Health,
        Final, DamageCauser, EAttributeModifyType::AddBase, ContextTags });
}
```

Using a `DamageCoefficient` (a percentage, default 100%) instead of raw numbers lets
every ability scale off one `AttackDamage` attribute — trivial to rebalance.

## ActionEffect: buffs and damage-over-time

`URogueActionEffect` subclasses `URogueAction` and adds `Duration`, `Period`, and
`StackCount`. It's the vehicle for burning (DoT), thorns (reflect), stun, and timed
buffs — apply one by granting + starting it on the target's component.

```cpp
void URogueActionEffect::StartAction_Implementation(AActor* Instigator)
{
    Super::StartAction_Implementation(Instigator);
    if (Duration > 0.f) ResetDuration();                // DurationHandle → StopAction
    if (Period > 0.f)                                   // periodic tick (DoT/HoT)
        GetWorld()->GetTimerManager().SetTimer(PeriodHandle,
            FTimerDelegate::CreateUObject(this, &ThisClass::ExecutePeriodicEffect, Instigator),
            Period, /*loop*/ true);
}
void URogueActionEffect::StopAction_Implementation(AActor* Instigator)
{
    Super::StopAction_Implementation(Instigator);
    // Apply the final tick if it was about to fire, then clean up and remove self.
    if (GetWorld()->GetTimerManager().GetTimerRemaining(PeriodHandle) < KINDA_SMALL_NUMBER)
        ExecutePeriodicEffect(Instigator);
    GetWorld()->GetTimerManager().ClearTimer(PeriodHandle);
    GetWorld()->GetTimerManager().ClearTimer(DurationHandle);
    GetOwningComponent()->RemoveAction(this);           // effects are one-shot instances
}
```

Override `ExecutePeriodicEffect` in a subclass (e.g. burning applies damage each
`Period`; thorns reflects incoming damage tagged `Context.Reflected` so it can't
loop). Support **stacking**: re-granting the same effect calls `IncrementStackSize()`
and refreshes the duration instead of adding a duplicate. Compute `GetTimeRemaining`
from `GameState->GetServerWorldTimeSeconds()` so clients show a correct countdown.

## GameplayTags

Declare shared tags natively so both C++ and Blueprint reference the same tag with
compile-time safety:

```cpp
// SharedGameplayTags.h
UE_DECLARE_GAMEPLAY_TAG_EXTERN(Action_PrimaryAttack);
UE_DECLARE_GAMEPLAY_TAG_EXTERN(Status_Stunned);
UE_DECLARE_GAMEPLAY_TAG_EXTERN(Attribute_Health);
// SharedGameplayTags.cpp
UE_DEFINE_GAMEPLAY_TAG(Action_PrimaryAttack, "Action.PrimaryAttack");
```

Tags do triple duty here: **activation** (start by `ActivationTag`), **gating**
(`BlockedTags`/`GrantsTags`, e.g. `Status.Stunned` blocks attacks), and **addressing
attributes** (`Attribute.Health`). Track active tags with a count, not a bool, so two
sources of `Status.Stunned` don't cancel each other when one ends.

## Common mistakes

- **Forgetting the `GetWorld()` override on the Action UObject.** Timers, traces, and
  spawns silently no-op because the object has no world. Always route to the outer.
- **Mutating attributes/state on clients.** Gate `AddAction`, `ApplyAttributeChange`,
  and `StartAction` behind `HasAuthority()`; clients request via Server RPC.
- **Not registering sub-objects.** Actions/AttributeSet won't replicate without
  `bReplicateUsingRegisteredSubObjectList = true` + `AddReplicatedSubObject`.
- **Reading `Base` directly for gameplay.** Always use `GetValue()` (Base+Modifier,
  clamped) so buffs and items are respected.
- **Boolean status tags.** Use a tag *count* so overlapping effects compose.
- **Putting cooldown only on the server.** Replicate `CooldownUntil`/`RepData` so
  client UI can grey out the ability without an RPC round-trip.

## Verification Checklist

- [ ] Action 的 UObject 覆写了 `GetWorld()` —— **漏了 timer / trace / latent 全部静默失效**
- [ ] `AddAction` / `ApplyAttributeChange` / 启停入口都有 `HasAuthority()` 门
- [ ] Action 与 AttributeSet 已注册为 replicated sub-object（**没注册就完全不复制**）
- [ ] 读属性一律走 `GetValue()`（Base+Modifier），没有直接读 `Base` 的地方
- [ ] 状态标签用**计数**而非 bool —— 重叠效果结束时不会互相误清
- [ ] `CooldownUntil` / `RepData` 有复制，客户端能看到冷却
- [ ] `GrantsTags` / `BlockedTags` 在 start 时真的做了检查，不是只声明
- [ ] 伤害走属性变更管线，不绕过去直接改 Health


## Related skills

- `ue-network-replication` — sub-object replication, RepNotify, Server RPCs (this
  system leans on all three)
- `ue-actor-component-architecture` — component lifecycle, `CreateDefaultSubobject`
- `ue-ai-combat-behavior` — AI uses this component to run attack actions
- `ue-umg-ui` — binding attribute-changed delegates to health bars and buff icons
- `ue-cpp-foundations` — delegates, `TFieldIterator`, UObject lifetime
