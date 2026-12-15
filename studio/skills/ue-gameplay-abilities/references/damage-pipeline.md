# Lyra Damage / Health / Death Pipeline

## Attribute layout

`ULyraHealthSet` (`Source/LyraGame/AbilitySystem/Attributes/LyraHealthSet.h`):
- `Health` — current; `ReplicatedUsing`, clamped 0..MaxHealth; **`HideFromModifiers`** so only gameplay-effect *executions* can change it (guarantees immunity/team checks can't be bypassed by a plain additive modifier).
- `MaxHealth` — modifiable by normal modifiers; `PostAttributeChange` re-clamps Health when it drops.
- `Damage` / `Healing` — **meta attributes** (瞬时中转属性): written by executions, converted to Health changes in `PostGameplayEffectExecute`, then reset to 0. Never replicated, never state.
- Delegates: `OnHealthChanged`, `OnMaxHealthChanged`, `OnOutOfHealth` (`FLyraAttributeEvent`: instigator, causer, spec, magnitude, old, new).

`ULyraCombatSet`: `BaseDamage` / `BaseHeal` on the **attacker** (COND_OwnerOnly). Executions capture them from Source.

## Execution flow (server, WITH_SERVER_CODE)

`ULyraDamageExecution::Execute_Implementation` (`AbilitySystem/Executions/LyraDamageExecution.cpp`):
1. Capture `CombatSet::BaseDamage` from Source.
2. Extract `FLyraGameplayEffectContext` → effect causer, hit result, **ability source** (`ILyraAbilitySourceInterface`), physical material.
3. Team gate: `ULyraTeamSubsystem::CanCauseDamage(Causer, HitActor)` → multiplier 0 or 1 (friendly fire / self-damage policy). `Gameplay.Damage.SelfDestruct` dynamic tag bypasses.
4. Attenuation: `AbilitySource->GetDistanceAttenuation(Distance)` × `GetPhysicalMaterialAttenuation(PhysMat)` — weapons implement this interface (distance falloff curve + material multipliers like headshot).
5. `DamageDone = max(BaseDamage × atten × teamMult, 0)` → output additive modifier to `Damage` meta attribute.

`ULyraHealthSet::PreGameplayEffectExecute` zeroes incoming Damage if the target has `Gameplay.DamageImmunity` (unless SelfDestruct) or godmode cheat. `PostGameplayEffectExecute` converts `Damage`→`SetHealth(Health-Damage)`, broadcasts a `Lyra.Damage.Message` verb message (for damage numbers/log), fires `OnHealthChanged`, and — at 0 — `OnOutOfHealth` (guarded by `bOutOfHealth` so it fires once).

## SetByCaller variant

`ULyraHealthComponent::DamageSelfDestruct` applies `ULyraGameData::Get().DamageGameplayEffect_SetByCaller` with `SetByCaller.Damage = MaxHealth` plus dynamic tags `Gameplay.Damage.SelfDestruct` / `Gameplay.DamageType.FellOutOfWorld`. Use this pattern for scripted damage without a weapon source.

## Death flow

```
Health hits 0 (server)
→ HealthSet.OnOutOfHealth
→ ULyraHealthComponent::HandleOutOfHealth:
    - broadcast Lyra.Elimination.Message (assist/scoreboard systems listen)
    - ASC->HandleGameplayEvent(GameplayEvent.Death, payload w/ instigator+spec)
→ ULyraGameplayAbility_Death activates (trigger tag on CDO; ServerInitiated):
    - CancelAbilities except those tagged Ability.Behavior.SurvivesDeath
    - SetCanBeCanceled(false); ChangeActivationGroup(Exclusive_Blocking)
    - StartDeath() → HealthComponent.DeathState=DeathStarted, loose tag Status.Death.Dying, OnDeathStarted
    - (BP: ragdoll, respawn timer, etc.)
    - EndAbility → FinishDeath() → DeathState=DeathFinished, Status.Death.Dead, OnDeathFinished
→ clients replay transitions via OnRep_DeathState
```

Respawn/reset: `ULyraGameplayAbility_Reset` (trigger `GameplayEvent.RequestReset`) cancels abilities, calls `ACharacter::Reset()`, broadcasts `GameplayEvent.Reset`. Player respawn re-runs the InitState chain; the ASC persists on the PlayerState — `InitializeAbilitySystem` kicks out the stale avatar and rebinds.

## Extending

- **New damage type**: prefer dynamic granted tags on the GE spec + reading them in `PostGameplayEffectExecute`/listeners, or extend `FLyraGameplayEffectContext` (remember: custom fields need `NetSerialize` handling if clients must see them).
- **Armor/resistance**: add an attribute to a new set, capture it as a Target attribute in a custom execution modeled on `ULyraDamageExecution`.
- **Damage numbers**: listen for `Lyra.Damage.Message` verb messages (see the NumberPops components in `Source/LyraGame/Feedback/`).
- **Resurrection**: raise Health via a Healing GE, then send a reset/respawn event; do not try to "cancel" the death ability (it's uncancelable by design).
