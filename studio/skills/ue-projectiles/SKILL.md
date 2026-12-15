---
name: ue-projectiles
description: Projectiles and ranged attacks in C++. Triggers on projectile actor, ProjectileMovementComponent, hit vs overlap, impact VFX, server-authoritative damage, homing, projectile pooling, data-oriented projectiles with FastArray replication. 中文触发：投射物/子弹/火球/远程攻击/追踪导弹。
user-invocable: true
metadata:
  version: 1.0.0
  source: ActionRoguelike (UE 5.6) / Projectiles
  argument-hint: '[projectile question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-projectiles/SKILL.md
---

> **DSH invocation:** `/ue-projectiles [projectile question]`

# UE Projectiles

You are an expert at implementing projectiles in Unreal Engine C++ — from a solid,
poolable, multiplayer-correct projectile Actor up to a data-oriented no-Actor subsystem for
massive counts. The base pattern covers 95% of games; reach for the advanced path only when
Actor overhead is a measured bottleneck.

## Activation / 何时用

- Trigger —— 做投射物：子弹、火球、手雷、飞刀
- Trigger —— 投射物命中判定、伤害归属、对象池、复制策略

**不适用**：近战判定 → `ue-physics-collision` + `ue-gameplay-abilities`；海量无 Actor 投射物 → `ue-mass-entity`。


## Base projectile Actor

Mark the base class `ABSTRACT` so it stays out of spawn dropdowns; concrete variants
(magic, dash, blackhole) subclass it. Sphere collision is the root, a custom movement
component drives motion, and Niagara/audio ride along:

```cpp
UCLASS(ABSTRACT)
class ARogueProjectile : public AActor, public IRogueActorPoolingInterface
{
    UPROPERTY(VisibleAnywhere) TObjectPtr<USphereComponent> SphereComp;
    UPROPERTY(VisibleAnywhere) TObjectPtr<URogueProjectileMovementComponent> MoveComp;
    UPROPERTY(VisibleAnywhere) TObjectPtr<UNiagaraComponent> NiagaraLoopComp;
    UPROPERTY(VisibleAnywhere) TObjectPtr<UAudioComponent> AudioComp;
};

ARogueProjectile::ARogueProjectile()
{
    SphereComp = CreateDefaultSubobject<USphereComponent>("SphereComp");
    SphereComp->SetCollisionProfileName("Projectile");
    SphereComp->SetCanEverAffectNavigation(false);      // moving projectile shouldn't dirty navmesh
    RootComponent = SphereComp;

    MoveComp = CreateDefaultSubobject<URogueProjectileMovementComponent>("ProjectileMoveComp");
    MoveComp->bRotationFollowsVelocity = true;
    MoveComp->bInitialVelocityInLocalSpace = true;
    MoveComp->ProjectileGravityScale = 0.0f;            // straight-line magic bolt
    MoveComp->InitialSpeed = 8000;

    bReplicates = true;                                 // set the bool directly IN the ctor
}
```

Bind collision events in `PostInitializeComponents`, not the constructor — a Blueprint
subclass created before the binding existed won't get a constructor binding, but
`PostInitializeComponents` always runs. Also ignore the instigator both ways so you don't
detonate on the shooter:

```cpp
void ARogueProjectile::PostInitializeComponents()
{
    Super::PostInitializeComponents();
    SphereComp->OnComponentHit.AddDynamic(this, &ARogueProjectile::OnActorHit);
    if (APawn* Inst = GetInstigator())
    {
        SphereComp->IgnoreActorWhenMoving(Inst, true);
        Inst->MoveIgnoreActorAdd(this);
    }
}
```

### Hit vs. overlap

Use **Hit** (`OnComponentHit`, blocking collision) for projectiles that bounce/stop on
geometry; use **Overlap** (`OnComponentBeginOverlap`) for pass-through projectiles that pick
their targets. Overlap gives you `bFromSweep`/`SweepResult` for an accurate impact point;
Hit gives you a `FHitResult` directly.

## Server-authoritative damage, cosmetic-everywhere impact

The rule that keeps projectiles multiplayer-correct: **everyone may `Explode()`** (spawn
impact VFX, sound, camera shake — it's cosmetic), but **only the server calls
`ApplyDamage`**. Route damage through your gameplay function library which checks authority:

```cpp
void ARogueProjectile_Magic::OnActorOverlap(..., AActor* OtherActor, ..., bool bFromSweep, const FHitResult& Sweep)
{
    if (!OtherActor || OtherActor == GetInstigator()) return;

    URogueActionComponent* OtherAC = URogueActionComponent::GetActionComponent(OtherActor);
    if (OtherAC && OtherAC->GetActiveTags().HasTag(ParryTag))   // parried: deflect instead of hit
    { /* redirect / bounce */ return; }

    if (URogueGameplayFunctionLibrary::CanApplyDamage(GetInstigator(), OtherActor, ContextTags))
    {
        Explode();                                              // cosmetic, runs everywhere
        FHitResult Hit(OtherActor, OtherComp,
            bFromSweep ? Sweep.Location : GetActorLocation(),
            bFromSweep ? Sweep.Normal   : -GetActorRotation().Vector());
        // ApplyDirectionalDamage internally is server-authoritative (BlueprintAuthorityOnly)
        URogueGameplayFunctionLibrary::ApplyDirectionalDamage(GetInstigator(), OtherActor,
            DamageCoefficient, Hit, ContextTags);
    }
}
```

**On-hit effects:** apply a DoT/buff by granting an ActionEffect to the target's component
(`OtherAC->AddAction(GetInstigator(), BurningActionClass)`) — the effect system handles the
tick/duration (see `ue-action-system`). **Parry** is just a tag check: an actor with the
parry tag deflects instead of taking damage. Use a `DamageCoefficient` so all projectiles
scale off the shooter's `AttackDamage` attribute.

## Pooling instead of Destroy

Projectiles are the canonical pooling case — high churn, short life. Instead of `Destroy`
on lifespan expiry, release back to the pool subsystem, and implement the pooling interface
to reset cheaply (pausing Niagara is far faster than deactivate/reactivate, which rebuilds
render state):

```cpp
void ARogueProjectile::LifeSpanExpired()   // instead of destroying
{
    GetWorld()->GetSubsystem<URogueActorPoolingSubsystem>()->ReleaseToPool(this);
}
void ARogueProjectile::PoolBeginPlay_Implementation()   // reused from pool
{
    MoveComp->Reset();
    NiagaraLoopComp->SetPaused(false);
    AudioComp->SetPaused(false);
}
void ARogueProjectile::PoolEndPlay_Implementation()     // returned to pool
{
    NiagaraLoopComp->SetPaused(true);
    AudioComp->SetPaused(true);
}
```

Prime the pool at level load (`PrimeActorPool`) sized from real data — instrument the live
count with a trace counter (`TRACE_COUNTER_INCREMENT(COUNTER_ActiveProjectiles)`) and read
it in Unreal Insights. For impact VFX, use Niagara's own pooling
(`ENCPoolMethod::AutoRelease` on `SpawnSystemAtLocation`) rather than pooling the whole
actor for a one-shot burst. See `ue-performance-optimization` for the pooling subsystem.

## Custom movement component

A custom `UProjectileMovementComponent` subclass buys you tick management (only tick when
significant), a proper `Reset()` for pooling, and better homing. For homing, set
`bIsHomingProjectile` + `HomingTargetComponent` + `HomingAccelerationMagnitude`; a custom
component lets you clamp turn rate so missiles arc believably instead of snapping.

## Replication

Don't replicate projectile position every frame. Replicate the **spawn** (server spawns →
actor replicates to clients) plus the initial velocity, and let each client's movement
component simulate locally — visually identical, a fraction of the bandwidth. Only the
server's hit result drives damage; clients' local simulation is cosmetic. See
`ue-network-replication` for actor/movement replication and authority.

## Advanced: data-oriented, no-Actor projectiles

When you need *thousands* of simultaneous projectiles, per-Actor overhead (tick functions,
components, replication channels) dominates. The data-oriented path stores projectiles as
plain structs in a contiguous array owned by a subsystem, and simulates them in one tight
loop — no Actors at all:

```cpp
struct FProjectileInstance { FVector Position; FVector Velocity; uint32 InstanceID; /*...*/ };

class URogueProjectilesSubsystem : public UWorldSubsystem
{
    TArray<FProjectileInstance> ProjectileInstances;   // SoA/AoS pool, one loop to move+trace
    // Tick: integrate positions, batch async sweeps, resolve hits, update a Niagara data
    // channel / ISM for rendering. Replicate via a FastArraySerializer, not per-actor.
};
```

Render with one Niagara system or Instanced Static Mesh fed from the array; replicate with a
`FFastArraySerializer` (delta-serialized item array) instead of per-actor channels. This is
essentially a mini-Mass system. It's **experimental / not always multiplayer-stable** —
gate it behind a `#define` so you can compile it in/out, and only adopt it once profiling
proves the Actor path is the bottleneck. For most games, the pooled Actor above is the right
answer.

## Common mistakes

- **Binding collision in the constructor.** Blueprint subclasses can miss it; bind in
  `PostInitializeComponents`.
- **Detonating on the shooter.** Ignore the instigator both ways.
- **Applying damage on clients.** `Explode` is cosmetic and runs everywhere; damage is
  server-only.
- **Replicating position every frame.** Replicate spawn + velocity, simulate locally.
- **`Destroy()` for high-churn projectiles.** Pool them; destroying churns GC.
- **Deactivating Niagara on pool release.** Pausing is much cheaper than tearing down and
  rebuilding render state.
- **Reaching for the DOD subsystem prematurely.** It's complex and multiplayer-fragile;
  only when the Actor count is a measured problem.

## Verification Checklist

- [ ] 碰撞委托绑定在 `BeginPlay` **而非构造函数** —— 蓝图子类会漏掉构造函数里的绑定
- [ ] 双向忽略了发射者（instigator），不会在枪口自爆
- [ ] **伤害只在服务端结算**；`Explode` 之类是全端表现，两者分离
- [ ] 复制的是**生成 + 初速度**，本地模拟轨迹，**不是每帧复制位置**
- [ ] 高频投射物走对象池，没有 `Destroy()` churn GC
- [ ] 入池释放时 Niagara 用**暂停**而非 Deactivate（重建代价高得多）
- [ ] 命中用 Hit 还是 Overlap 有明确理由（正文 §Hit vs. overlap）
- [ ] 池化的是非复制投射物，或已验证 net GUID 行为


## Related skills

- `ue-action-system` — damage as an attribute change; on-hit ActionEffects (burning); tags
- `ue-network-replication` — spawn/velocity replication, server-authoritative hits
- `ue-performance-optimization` — the actor pooling subsystem and pooling interface
- `ue-actor-component-architecture` — `PostInitializeComponents`, component setup, lifecycle
