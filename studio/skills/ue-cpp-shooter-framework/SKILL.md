---
name: ue-cpp-shooter-framework
description: 'C++ third-person shooter framework without GAS: character, weapons, items, enemy BT AI. Triggers on TPS, ADS, crosshair spread, weapon fire, recoil, weapon swap, ammo/reload. 中文触发：第三人称射击/瞄准/准星扩散/后坐力/换弹。Reference only (⊘): weapons are Lyra equipment + GAS (ue-lyra-inventory-equipment).'
user-invocable: true
metadata:
  version: 1.0.0
  argument-hint: '[shooter system or class question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-cpp-shooter-framework/SKILL.md
---

> **DSH invocation:** `/ue-cpp-shooter-framework [shooter system or class question]`

# UE5 C++ Third-Person Shooter Framework

You are an expert in building a third-person shooter in Unreal Engine 5 with C++, using
the framework from **JiayaoZhang/UE5-CPP-Shooter-Series** (a ~98% C++ TPS built on the
"Ultimate Shooter Course" architecture). This is the battle-tested, non-GAS way to
stand up a shooter: C++ owns the physics, weapon state, and combat math; Blueprint owns
tuning and content; Behavior Trees own enemy tactics.

Note on scope: this framework is **not** GASP/Motion-Matching or GAS-based. It uses a
classic `ACharacter` + AnimBP + Behavior Tree stack. If your project is GAS-first,
prefer `ue-gameplay-abilities` + `ue-lyra-inventory-equipment` and read this only for
the weapon-feel patterns (crosshair, ADS, recoil).

## Activation / 何时用

- **仅作参考（⊘）** —— 项目的武器、物品、角色一律走 Lyra（`ue-lyra-inventory-equipment` + GAS 能力）；本 skill 只提供可移植进 Lyra 武器实例 / 开火能力的手感数学（ADS、准星扩散、后坐力）
- Trigger —— 射击手感：ADS/FOV 插值、动态准星扩散、开火 trace、拾取吸手
- Trigger —— 需要决定射击手感相关逻辑的 C++/蓝图分界

**不适用**：近战为主的项目（GAS + montage 连段）把本 skill 主要作为**手感数值分层**的参考——「精确且廉价的数学放 C++，可调数值放蓝图」这条分界对近战同样成立。远程武器真要做时再按正文落地。


## Context Check

Read the project context（工程自带的 `<STUDIO>/STUDIO.md` / `AGENTS.md` 及其引用链；没有就现场从 `<UPROJECT>` 与 `Source/*/*.Build.cs` 解析，不阻塞）. Confirm UE version, whether the project is GAS-
based (if so, reconsider — see scope note), and whether AI should use Behavior Trees
(this framework) or State Trees (`ue-ai-navigation`).

## Information to Gather

1. Line-trace (hitscan) or projectile weapons? (Changes the `Fire` path.)
2. How many weapon types, and do they share one `AWeapon` class with data, or subclass?
3. Should enemies use Behavior Trees (this framework's choice) or State Trees?
4. Is this GAS-based? If yes, most of the combat layer should live in abilities instead.

---

## Class Architecture

The framework is a small, clean hierarchy. Keep these responsibilities crisp.

```
AShooterCharacter            player pawn: input, camera, ADS, crosshair, fire, inventory
  └─ owns AWeapon (equipped) + TArray<AItem*> (inventory)
UShooterAnimInstance         locomotion + aim; reads character state each frame
AItem                        base: pickup widget, interp-to-hand on pickup, item states
  └─ AWeapon : AItem         ammo, fire, reload, weapon type, recoil, spread
AEnemy                       AI pawn: health, hit reactions, stun, hitboxes
AEnemyController : AAIController  runs the Behavior Tree + Blackboard
UPickupWidget                world-space UMG shown when looking at an item
```

`AItem` states model the pickup lifecycle explicitly — treat them as a small state
machine so pickup/equip/drop never race:

```cpp
UENUM(BlueprintType)
enum class EItemState : uint8
{
    Pickup, EquipInterping, PickedUp, Equipped, Falling
};
```

---

## Weapon Feel — the parts that sell a shooter

### ADS / Zoom — FOV interpolation

Aiming isn't a boolean; it's a smooth FOV interpolation each tick between a default and
a zoomed FOV. Interpolating (not snapping) is what makes ADS feel weighty.

```cpp
void AShooterCharacter::Tick(float DeltaTime)
{
    Super::Tick(DeltaTime);
    const float Target = bAiming ? CameraZoomedFOV : CameraDefaultFOV;
    CurrentFOV = FMath::FInterpTo(CurrentFOV, Target, DeltaTime, ZoomInterpSpeed);
    GetFollowCamera()->SetFieldOfView(CurrentFOV);
    // Optionally scale look sensitivity while aiming for finer control.
}
```

### Dynamic crosshair spread — additive factors

The crosshair spread is a sum of independent factors, each interpolated on its own, so
the reticle breathes with movement, opens in the air, tightens when aiming, and kicks
when firing. Keep them separate and add.

```cpp
void AShooterCharacter::CalculateCrosshairSpread(float DeltaTime)
{
    // Velocity factor: 0 at rest → 1 at max ground speed
    const FVector2D SpeedRange(0.f, GetCharacterMovement()->MaxWalkSpeed);
    const FVector Vel2D(GetVelocity().X, GetVelocity().Y, 0.f);
    CrosshairVelocityFactor =
        FMath::GetMappedRangeValueClamped(SpeedRange, FVector2D(0.f, 1.f), Vel2D.Size());

    // In-air factor: spread opens while falling
    CrosshairInAirFactor = GetCharacterMovement()->IsFalling()
        ? FMath::FInterpTo(CrosshairInAirFactor, 2.25f, DeltaTime, 2.25f)
        : FMath::FInterpTo(CrosshairInAirFactor, 0.f,   DeltaTime, 30.f);

    // Aim factor: spread tightens while aiming
    CrosshairAimFactor = bAiming
        ? FMath::FInterpTo(CrosshairAimFactor, 0.6f, DeltaTime, 30.f)
        : FMath::FInterpTo(CrosshairAimFactor, 0.f,  DeltaTime, 30.f);

    // Firing factor: brief kick, set true on shot and cleared by a timer
    CrosshairShootingFactor = FMath::FInterpTo(CrosshairShootingFactor,
        bFiringBullet ? 0.3f : 0.f, DeltaTime, 60.f);

    CrosshairSpreadMultiplier = 0.5f + CrosshairVelocityFactor + CrosshairInAirFactor
                              - CrosshairAimFactor + CrosshairShootingFactor;
}
```

The UMG crosshair reads `CrosshairSpreadMultiplier` to offset its four elements. The
same multiplier can scale the actual fire trace's random cone so aim visibly matches
accuracy.

### Firing — trace, spread, effects

```cpp
void AWeapon::Fire() // (or on the character, delegating to the weapon)
{
    UGameplayStatics::PlaySound2D(this, FireSound);
    UGameplayStatics::SpawnEmitterAtLocation(GetWorld(), MuzzleFlash, MuzzleTransform);
    // Line trace from crosshair, jittered by CrosshairSpreadMultiplier; on hit,
    // spawn impact FX + apply damage. Projectile weapons spawn an actor instead.
    ApplyWeaponSpread();
}
```

Automatic vs manual fire is a timer loop gated by a `bShouldFire`/fire-rate timer; hold
to repeat, release to stop.

### Pickup interp-to-hand

Picking up an item interpolates it from the world to the character's hand over a short
window (`EItemState::EquipInterping`) rather than teleporting it — a small touch that
reads as AAA. Drive it from an interp target scene component on the character.

---

## Enemy AI — Behavior Trees

This framework deliberately uses **Behavior Trees** (not State Trees) for enemies, and
proves that BT + C++ is still a rock-solid, industrial choice. `AEnemyController` runs
the tree over a Blackboard; the tactical states are:

- **Patrol** — move between designated patrol points.
- **Investigate** — move to the player's last known position when contact is lost.
- **Combat** — engage: strafe, attack in range, maintain line of sight.
- **Retreat** — fall back when health is low.

Layer a **proximity Agro system** on top: the enemy aggros when the player crosses a
distance/perception threshold, flipping a Blackboard key that gates the Combat branch.
**Stun** is a chance-based interrupt that plays a hit-react montage and pauses the
tree briefly, giving the player tactical windows.

Keep the *decisions* in the tree (Blackboard keys: `CanAttack`, `Target`, `bStunned`,
`bInAttackRange`) and the *mechanics* in C++ tasks/the enemy class (movement, montages,
damage). BT internals, EQS targeting, and perception setup live in `ue-ai-navigation`.

---

## C++/Blueprint split (the workflow that makes this fast)

- **C++**: math and state that must be exact and cheap — FOV interp, spread factors,
  fire traces, ammo/reload logic, enemy health/stun, weapon/item state machines.
- **Blueprint**: tuning and content — FOV values, interp speeds, spread constants,
  which mesh/sound/FX, montage assets, Behavior Tree asset, patrol points.

Expose the tunables with `UPROPERTY(EditAnywhere, BlueprintReadWrite)` and keep the
logic in C++. That is the "seamless C++ and Blueprint workflow" the project advertises.

---

## Common Mistakes

| Anti-Pattern | Fix |
|---|---|
| Snapping FOV on aim | `FInterpTo` toward the zoomed FOV each tick |
| One monolithic crosshair spread value | Sum independent, separately-interpolated factors |
| Item pickup teleports to hand | Interp via `EquipInterping` state to a hand target |
| Weapon logic living on the character | Give `AWeapon` its ammo/fire/reload; character orchestrates |
| Baking tuning constants into C++ | Expose as `EditAnywhere` UPROPERTYs; tune in Blueprint |
| AI mechanics inside Behavior Tree nodes | Decisions in the tree; movement/montages/damage in C++ tasks |
| Reaching for this in a GAS project | Use GAS abilities + inventory skills instead (see scope note) |

---

## Build.cs

```csharp
PublicDependencyModuleNames.AddRange(new[] {
    "Core", "CoreUObject", "Engine", "InputCore",
    "EnhancedInput",                 // input
    "AIModule", "NavigationSystem",  // Behavior Tree, blackboard, nav
    "UMG", "Slate"                   // pickup widget / HUD
});
```

---

## Verification Checklist

- [ ] FOV / 扩散 / 后坐等**每帧数学在 C++**，可调常量暴露给蓝图 —— 没有把插值逻辑写进蓝图 Tick
- [ ] 开火 trace 用了正确的 collision channel，并处理了自身忽略
- [ ] 准星扩散的各项因子是**加性组合**且各自有上限，不会叠出失控值
- [ ] 拾取吸手用插值到手部 socket，不是瞬移
- [ ] AI 的巡逻/侦查/交战/撤退四态在 BT 里有明确切换条件与打断
- [ ] `Build.cs` 依赖按正文 §Build.cs 补齐
- [ ] 手感数值全部可在不重编译的前提下调整（数据驱动，符合 `coding-standards.md`）


## Related Skills

- `ue-ai-navigation` — Behavior Tree/Blackboard/EQS/perception internals for the enemy AI.
- `ue-animation-system` — `UShooterAnimInstance`, aim offsets, upper-body fire montages.
- `ue-actor-component-architecture` — `ACharacter` setup, components, spawn/attach.
- `ue-gameplay-abilities` — the GAS alternative to hand-rolled weapon/combat logic.
- `ue-lyra-inventory-equipment` — a data-driven items/weapons stack if you outgrow `AItem`.
