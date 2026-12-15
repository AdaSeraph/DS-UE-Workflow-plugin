---
name: ue-gasp-multiplayer-replication
description: Make GASP / Motion Matching work in multiplayer. Triggers on replicated motion matching, simulated proxy animation wrong, traversal not replicating, rubber-banding, aim offset wrong on clients, montage stuck on proxies. 中文触发：GASP 联机/动画不同步/客户端抖动/翻越不同步。
user-invocable: true
metadata:
  version: 1.1.0
  argument-hint: '[GASP networking question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-gasp-multiplayer-replication/SKILL.md
---

> **DSH invocation:** `/ue-gasp-multiplayer-replication [GASP networking question]`

# GASP Multiplayer Replication

You are an expert in networking Unreal Engine's Game Animation Sample (GASP), using the
fixes from **UmutFarukDilli/motionmatchingreplicated** (UE5 Motion Matching Sample,
made multiplayer-ready).

## Activation / 何时用

- Trigger —— GASP 在多人下表现异常：远端角色抖动、瞄准方向不对、蒙太奇卡死
- Trigger —— 把 stock GASP 改造成可联机版本

**不适用**：单机性能优化 → `ue-gasp-cpp-performance`；通用复制原理 → `ue-networking-replication`。单机主线的项目可把本 skill 当作将来联机化的预案。


## Why GASP Breaks in Multiplayer

GASP shipped as a **single-player** demo. Drop it into a networked game and the owning
client looks fine, but on every *other* client the character is wrong: traversal
(vault, mantle) twitches or freezes, the aim/lean looks flat, and on a bad connection
the whole body rubber-bands. The reason is that Motion Matching is driven by **input
context** (velocity, acceleration, aim, trajectory) and by **montages** — and on a
simulated proxy that context is either missing or derived from the wrong source.

Getting GASP networked is three separate jobs: **smooth the transform**, **feed the
animation the right authoritative inputs**, and **stop montages from deadlocking on
proxies**. The repo solves each.

## Context Check

Read the project context（工程自带的 `<STUDIO>/STUDIO.md` / `AGENTS.md` 及其引用链；没有就现场从 `<UPROJECT>` 与 `Source/*/*.Build.cs` 解析，不阻塞）. Confirm: dedicated server vs listen server,
whether the project uses the stock `CBP_SandboxCharacter`/`ABP_SandboxCharacter`,
whether GAS is in play (changes how montages replicate), and whether the Smooth Sync
marketplace plugin is available.

## Information to Gather

1. Listen server, dedicated server, or both? (The reference author notes dedicated is untested.)
2. Are traversal actions (vault/mantle) gameplay abilities, or plain montages?
3. Is GAS active? If yes, prefer GAS montage replication over hand-rolled RPCs.
4. What's the target netplay quality — LAN, or real-world high-latency/lossy?

---

## The Three Fixes

### 1. Transform smoothing — Smooth Sync

Stock movement replication on a Motion-Matched character produces visible shakiness on
lossy connections, because Motion Matching amplifies tiny positional corrections into
pose pops. The repo integrates the **Smooth Sync** plugin to interpolate position and
rotation between updates, absorbing jitter and packet loss.

Practical setup the author used:
- Add the **Smooth Sync** component to the character.
- Check **Always Relevant** on the character defaults (so far-away proxies still update
  smoothly in the small sample; revisit relevancy/culling for a real game with many
  players).
- Tune the Smooth Sync interpolation/extrapolation settings for your tick and latency.

Smooth Sync is one option; UE's built-in `ENetworkSmoothingMode::Exponential` on the
movement component is the no-plugin alternative. The principle is the same: **never let
raw corrected transforms drive the Motion Matching pose directly** — interpolate first.

### 2. Authoritative aim — Get Base Aim Rotation

The aim offset (AO) drives how the upper body points. On the owning client it is
tempting to read the **control rotation**, but simulated proxies do not have the
owner's controller, so their AO goes wrong. The fix is to compute the AO from
**`GetBaseAimRotation()`**, which *is* replicated (the server packs pitch/yaw into the
movement state), so every simulated proxy resolves the same authoritative aim.

```cpp
// In the AnimInstance's AO update (ABP_SandboxCharacter "Get AO Value" equivalent):
const FRotator AimRot   = Character->GetBaseAimRotation();          // replicated
const FRotator ActorRot = Character->GetActorRotation();
const FRotator AODelta  = UKismetMathLibrary::NormalizedDeltaRotator(AimRot, ActorRot);
AimYaw   = AODelta.Yaw;    // feed the Aim Offset node
AimPitch = AODelta.Pitch;
```

Rule of thumb: on anything that must look right on other clients, derive aim from
`GetBaseAimRotation()`, **not** `GetControlRotation()`.

### 3. Montages that don't deadlock — Force Blend Out

Traversal and other one-shot actions play as montages. Under latency, a montage on a
simulated proxy can get stuck at a state-machine transition and leave the character
frozen or T-posing, because the normal blend-out is waiting on a condition that never
arrives. The repo's fix, in `BP_NotifyState_MontageBlendOut`, is to set **Blend Out
Conditions** to **Force Blend Out**, guaranteeing the montage always releases and the
character returns to locomotion even when the network hiccups.

```
BP_NotifyState_MontageBlendOut:
  Blend Out Conditions = Force Blend Out   // was a conditional blend-out
```

This trades a little blend nicety for a guaranteed logic-closed loop — the right call
in a networked context where a stuck montage is far worse than an early blend.

Also replicate the traversal *trigger* itself: vault/mantle/etc. must be server-driven
(or GAS-activated) so all proxies play the same action. The repo replicates vault,
mantle, and their sounds.

---

## Which Files Change (stock GASP → replicated)

Mapping the reference edits so you know where to look in a stock project:

| File | Change |
|---|---|
| `CBP_SandboxCharacter` (Event Graph) | Server-drive/replicate traversal & input context; add Smooth Sync |
| `ABP_SandboxCharacter` (Get AO Value) | Compute AO from `GetBaseAimRotation()` for proxies |
| `BP_NotifyState_MontageBlendOut` | Blend Out Conditions → **Force Blend Out** |
| Character defaults | **Always Relevant** on (sample-scale); Smooth Sync component |
| Level | Ensure NetMode/PlayerStarts support multiple players for testing |

The repo also trims Echo/Twinblast, keeping only the UE4/UE5/UEFN mannequins to cut
file size — a good habit for a networked template.

---

## Common Mistakes

| Anti-Pattern | Fix |
|---|---|
| Raw replicated transform drives the pose → shaky proxies | Smooth Sync or `ENetworkSmoothingMode::Exponential` first |
| AO/aim from `GetControlRotation()` | Use replicated `GetBaseAimRotation()` on proxies |
| Montage stuck / T-pose on clients under latency | `BP_NotifyState_MontageBlendOut` → Force Blend Out |
| Playing vault/mantle only on the owning client | Server-drive the action (or GAS-activate) so proxies replicate it |
| Assuming input context replicates itself | Motion Matching needs velocity/accel/aim fed on proxies, not just transform |
| Testing only on a listen-server host | Dedicated-server behavior differs; test it explicitly |

---

## Build.cs

```csharp
PublicDependencyModuleNames.AddRange(new[] {
    "Core", "CoreUObject", "Engine",
    "PoseSearch", "MotionWarping",
    "GameplayAbilities"   // if traversal is GAS-driven
});
// Smooth Sync is a marketplace plugin — enable it in the .uplugin/.uproject,
// not via Build.cs module deps.
```

---

## Verification Checklist

- [ ] 远端代理开了 transform smoothing，不是直接用复制来的原始位置
- [ ] 瞄准方向取自 `GetBaseAimRotation()`（服务端权威），不是本地摄像机
- [ ] 蒙太奇有 force blend out 路径 —— **漏了会在网络抖动时永久卡在某段**
- [ ] 正文 §Which Files Change 列的文件都改齐了，没有只改一半
- [ ] 本地预测与服务端纠正的分界写明了，没有客户端自行决定权威状态
- [ ] 用 PIE 多客户端实测过（不是只在单机验证）
- [ ] `Build.cs` 依赖按正文补齐


## Related Skills

- this template's `<STUDIO>/engine-reference/unreal/gasp/troubleshooting.md` §2 — Mover-side jitter cards (Independent ticking; CMC + Mover clock starvation).
- `ue-animation-system` — montage replication fundamentals, aim offset setup,
  `NetworkSmoothingMode`, root-motion-over-network.
- `ue-gasp-cpp-performance` — thread-safe anim update; pairs with networked GASP.
- `ue-gasp-overlay-layering` — replicating the overlay/weapon state to proxies.
- `ue-gameplay-abilities` — GAS montage replication (`PlayMontage`) for traversal.
- `ue-common-user-online` — sessions/hosting so you have a multiplayer game to test in.
