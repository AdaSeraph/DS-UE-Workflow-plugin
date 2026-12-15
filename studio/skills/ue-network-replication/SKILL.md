---
name: ue-network-replication
description: C++ replication patterns (ActionRoguelike model). Triggers on replicated UPROPERTY, RepNotify/OnRep, DOREPLIFETIME conditions, Server/Client/Multicast RPCs, HasAuthority, net roles, sub-object replication, why isn't it replicating. 中文触发：复制/同步/RPC/权威/变量不同步。Concepts → ue-networking-replication.
user-invocable: true
metadata:
  version: 1.0.0
  source: ActionRoguelike (UE 5.6)
  argument-hint: '[replication or RPC question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-network-replication/SKILL.md
---

> **DSH invocation:** `/ue-network-replication [replication or RPC question]`

# UE Network Replication

You are an expert in Unreal Engine's client-server replication model in C++. UE uses
an authoritative server: the server owns game state, clients hold a predicted/replicated
copy. Almost every bug in this area is really a mismatch about *where code runs* and
*who is allowed to change state*. Keep that framing front and center.

## Activation / 何时用

- Trigger —— 需要**快速判断**「这个状态该怎么同步」：属性复制 vs RPC vs 多播
- Trigger —— 「它就是不复制」的排查

**与 `ue-networking-replication` 的分工**：本 skill 是**实操速查与心智模型**；那个是**完整参考**（NetDriver、FRepLayout、relevancy、序列化内部）。先看这个，需要细节再翻那个。

**不适用**：用 Mover 的项目走 NetworkPrediction 自管复制，**不经过常规属性复制** —— 移动相关同步别按本 skill 套。


## The mental model

- **Server has authority.** Gameplay state (health, who owns what, spawns, ability
  activation) changes on the server, then replicates down to clients.
- **Clients send intent, not state.** A client presses a button → Server RPC → server
  validates and mutates → replicated property / OnRep updates every client.
- **Roles** tell code where it is running: `HasAuthority()` (== `ROLE_Authority`) is
  true on the server (and on a listen-server host). `GetLocalRole()`/`GetRemoteRole()`
  give finer detail (`ROLE_AutonomousProxy` = the controlling client's own pawn,
  `ROLE_SimulatedProxy` = everyone else's pawn on a client).

Guard every state mutation with `HasAuthority()`. Guard cosmetic-only code (sounds,
particles, camera shake) so it runs on clients where it's seen.

## Replicating a property

```cpp
// Header
UPROPERTY(Replicated)
float Health;

UPROPERTY(ReplicatedUsing = OnRep_Ammo)   // RepNotify: OnRep fires on clients when it changes
int32 Ammo;

UFUNCTION() void OnRep_Ammo(int32 OldAmmo);   // optional old-value param

// Every replicated class MUST implement this:
virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;
```

```cpp
// Cpp
#include "Net/UnrealNetwork.h"
void AMyActor::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& Out) const
{
    Super::GetLifetimeReplicatedProps(Out);
    DOREPLIFETIME(AMyActor, Health);
    DOREPLIFETIME(AMyActor, Ammo);
}
```

Also set `bReplicates = true` in the constructor (`SetReplicates(true)` for actors, or
`SetIsReplicatedByDefault(true)` for components). Without it, `DOREPLIFETIME` does
nothing.

### RepNotify: react on clients

An OnRep fires **only on clients** (and on the host for a listen server it does *not*
fire on the authority by default — so call your handler manually on the server if both
sides must react identically). The old-value overload is the clean way to compute a
delta (e.g. play a damage flash for `OldHealth - Health`):

```cpp
void AMyActor::OnRep_Health(float OldHealth)
{
    OnHealthChanged.Broadcast(this, Health, Health - OldHealth);
}
```

Reach for RepNotify over a plain `Replicated` whenever a client needs to *do
something* when a value changes (UI, VFX, enabling a mesh) rather than just read it.

### Conditional replication (bandwidth)

```cpp
DOREPLIFETIME_CONDITION(AMyActor, Ammo, COND_OwnerOnly);        // only the owning client
DOREPLIFETIME_CONDITION(AMyActor, LastHit, COND_SkipOwner);     // everyone but owner
DOREPLIFETIME_CONDITION_NOTIFY(AMyActor, Flag, COND_None, REPNOTIFY_Always); // OnRep even if unchanged
```

`COND_OwnerOnly`, `COND_SkipOwner`, `COND_SimulatedOnly`, `COND_InitialOnly`,
`COND_Custom` are the common ones. `REPNOTIFY_Always` forces the OnRep to fire even
when the value replicates equal to its current — needed when the *event* matters more
than the value (e.g. a re-triggered stack).

## RPCs

```cpp
UFUNCTION(Server, Reliable)              void ServerFire(FVector_NetQuantize Dir);
UFUNCTION(Server, Reliable, WithValidation) void ServerBuy(int32 ItemId);  // + _Validate
UFUNCTION(NetMulticast, Unreliable)      void MulticastPlayHitFX();
UFUNCTION(Client, Reliable)              void ClientNotifyLevelUp();
```

Implement the body as `FunctionName_Implementation`. Rules that trip people up:

- **Server RPC** runs on the server, and *only fires if called from the actor's owning
  client*. If the actor isn't owned by that client's PlayerController connection, the
  call is dropped. (Pawns are owned by their controller; for arbitrary actors set
  `SetOwner` appropriately.)
- **NetMulticast** runs on the server and all clients — use it for cosmetic, transient
  effects (attack FX, impact). Make these **Unreliable**; a dropped particle is fine and
  reliable multicasts are expensive.
- **Client RPC** runs on the specific owning client only.
- **Reliable** guarantees delivery/order — use for gameplay-critical calls. **Unreliable**
  can drop — use for high-frequency cosmetic calls. Never send a large payload reliably
  every frame.

Canonical client→server pattern (from an ability activation):

```cpp
void URogueActionComponent::StartActionByName(AActor* Instigator, FGameplayTag Tag)
{
    if (!GetOwner()->HasAuthority())      // I'm a client
        ServerStartAction(Instigator, Tag);   // ask the server
    else
        DoStartAction(Instigator, Tag);       // I'm the server, do it
}
void URogueActionComponent::ServerStartAction_Implementation(AActor* I, FGameplayTag T)
{
    StartActionByName(I, T);               // re-enter; now HasAuthority() is true
}
```

Multicast for cosmetic FX on an AI attack:

```cpp
UFUNCTION(NetMulticast, Unreliable) void MulticastPlayAttackFX();
// Server calls MulticastPlayAttackFX() → every machine plays montage + muzzle VFX.
```

## Replicating UObjects as sub-objects (UE 5.1+)

Actors replicate automatically; owned `UObject`s (abilities, inventory items, an
attribute set) do **not** unless you register them. The modern, per-object approach:

```cpp
// In the owning actor/component constructor:
bReplicateUsingRegisteredSubObjectList = true;   // component
// (Actors: AActor::bReplicateUsingRegisteredSubObjectList = true;)

// When you create the object (server authority only):
UMyAbility* Obj = NewObject<UMyAbility>(GetOwner(), Class);
AddReplicatedSubObject(Obj);          // start replicating it
// When destroying it:
RemoveReplicatedSubObject(Obj);

// The UObject class must allow networking and declare its own replicated props:
virtual bool IsSupportedForNetworking() const override { return true; }
void UMyAbility::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& Out) const
{
    Super::GetLifetimeReplicatedProps(Out);
    DOREPLIFETIME(UMyAbility, bIsRunning);
}
```

Also mark the pointer/array on the owner as replicated so clients learn which objects
exist (`DOREPLIFETIME(UMyComp, Actions)`), then rebuild any local lookup caches in the
array's OnRep. This is exactly how the Action System replicates its `Actions` list and
`AttributeSet`. (The older path was overriding `ReplicateSubobjects()` and calling
`Channel->ReplicateSubobject`; prefer the registered list on 5.1+.)

## Actor / movement replication basics

```cpp
AMyActor::AMyActor()
{
    bReplicates = true;             // this actor replicates
    SetReplicateMovement(true);     // replicate transform/velocity
    bAlwaysRelevant = false;        // cull by distance/relevancy (default)
    NetUpdateFrequency = 10.f;      // Hz; lower for many/distant actors
    MinNetUpdateFrequency = 2.f;
}
```

For characters, `CharacterMovementComponent` already replicates movement with
client-side prediction — don't hand-roll it. For a custom projectile, replicate the
spawn + initial velocity and let each client simulate locally (see `ue-projectiles`)
rather than replicating position every frame.

## Debugging "it isn't replicating"

Work down this checklist — the cause is almost always here:

1. Is `bReplicates`/`SetIsReplicatedByDefault(true)` set on the actor/component?
2. Is the property in `GetLifetimeReplicatedProps` via `DOREPLIFETIME`?
3. Are you **changing it on the server**? Client writes never propagate.
4. For a UObject: did you `AddReplicatedSubObject` and set the registered-list flag and
   `IsSupportedForNetworking`?
5. For a Server RPC that "does nothing": is the actor owned by the calling client's
   connection? Unowned actors drop Server RPCs.
6. Is an OnRep not firing on the host? Authority doesn't get OnReps — call the handler
   manually on the server.
7. Use `Net PktLag`/`Net PktLoss` console vars and `p.NetShowCorrections 1`, and run
   **Play As Client** (Number of Players ≥ 2, Net Mode = Play As Client) — a listen
   server host hides many client-only bugs.

## Common mistakes

- **Mutating replicated state on a client.** It'll look right locally, then snap back
  when the server value replicates. Route through a Server RPC.
- **Reliable multicast every frame.** Saturates the channel and can disconnect clients.
  Cosmetic multicasts should be Unreliable and infrequent.
- **Assuming OnRep runs on the server.** It doesn't (by default). Do server-side
  reactions in the setter, not the OnRep.
- **Spawning gameplay actors on clients.** Spawn on the server so it replicates; clients
  spawning their own copies desync.
- **Forgetting `#include "Net/UnrealNetwork.h"`** — `DOREPLIFETIME` won't compile.
- **Order-dependence between two replicated properties.** They can arrive in different
  packets; don't assume A is set when B's OnRep runs — re-check validity.

## Verification Checklist

- [ ] 权威状态只在服务端改；客户端只发意图（Server RPC），**没有客户端直接改 gameplay 状态**
- [ ] 复制属性都在 `GetLifetimeReplicatedProps` 里声明，Actor 的 `bReplicates` 为真
- [ ] `RepNotify` 只做表现层反应，不做权威决策
- [ ] Server RPC 的调用方**确实是该 Actor 的 owning client**（否则静默不触发）
- [ ] 关键 gameplay 调用用 Reliable，纯表现用 Unreliable（Reliable 滥用会堵塞通道）
- [ ] NetMulticast 只用于瞬时表现，没有用它同步持久状态
- [ ] 复制的 UObject 子对象按 5.1+ 的新 API 注册
- [ ] 带宽敏感的属性配了条件复制（`COND_*`）


## Related skills

- `ue-action-system` — replicated abilities/attributes built on sub-object replication
- `ue-projectiles` — replicating fast-moving actors without per-frame position sync
- `ue-actor-component-architecture` — where to set `bReplicates` in the lifecycle
- `ue-cpp-foundations` — UObject lifetime, delegates used by OnReps
