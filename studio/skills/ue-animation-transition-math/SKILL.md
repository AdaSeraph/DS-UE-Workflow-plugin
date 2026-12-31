---
name: ue-animation-transition-math
description: 'Math of animation transitions: inertialization, dead blending, motion matching, root motion vs code-driven displacement. Triggers on FAnimNode_Inertialization, DeadBlending, blend profile, popping, PoseSearch, foot sliding, velocity mismatch. 中文触发：惯性化/过渡跳变/动作匹配/根运动/滑步/速度不一致。'
user-invocable: true
metadata:
  argument-hint: '[transition or displacement question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-animation-transition-math/SKILL.md
---

> **DSH invocation:** `/ue-animation-transition-math [transition or displacement question]`

# Animation transition math and the displacement question

## Activation / 何时用

- Trigger —— 判断某个过渡该用**惯性化**还是**交叉淡入**
- Trigger —— 角色位移「谁说了算」出问题：根运动、layered move、数据位移互相打架
- Trigger —— 评估 Motion Matching 的数据量与搜索成本
- Trigger —— 连段之间闪回、滑步、脚底打滑

**不适用**：AnimGraph / 蒙太奇 / notify 的具体写法 → `ue-animation-system`。本 skill 只讲**为什么**，不讲节点怎么连。


## What this is for

Two problems that look like art bugs and are actually architecture:

1. **Transitions pop** — because you blended poses instead of continuing motion.
2. **Feet slide / velocity mismatches** — because movement code and animation
   disagree about who owns displacement.

The canonical body of work here is Daniel Holden's (theorangeduck / Epic).
Several of these techniques are now shipped **inside UE 5.8**.

## Part 1: inertialization vs cross-fade

**Cross-fade** blends two poses over N frames. Both poses are "real," but the
blend between them is not — it interpolates through configurations the character
never actually passes through, and it discards velocity. Result: a visible pop or
a floaty slide, worst when the two poses differ a lot.

**Inertialization** does not blend poses at all. It takes the **pose difference
at the transition instant** — including its **derivative** — and decays that
offset to zero over the transition, applied on top of the *new* animation. The
character continues from where it was, with the velocity it had, converging onto
the target animation.

Why this is better:
- Only **one** animation is evaluated after the transition instant — cheaper.
- Motion is **C1-continuous** — position *and* velocity are preserved.
- Transition length becomes a decay parameter, not a window in which two clips
  must stay compatible.

### UE 5.8 API (verified against UE 5.8 engine source)

`Engine/Source/Runtime/Engine/Classes/Animation/AnimNode_Inertialization.h`
declares both `FAnimNode_Inertialization` and `FAnimNode_DeadBlending`.

Notable members on `FAnimNode_Inertialization`:

| Member | Meaning |
|---|---|
| `InertializationDuration` | Current requested decay time |
| `InertializationMaxDuration` | Clamp |
| `InertializationElapsedTime` | Progress through the decay |
| `InertializationDeficit` | Accumulates when a new request arrives mid-transition — this is what stops rapid re-triggering from resetting the decay and looking mushy |
| `DefaultBlendProfile` (`UBlendProfile`) | **Per-bone** decay rates — fast on the spine, slow on the fingers |
| `bResetOnBecomingRelevant` | Avoid inheriting a stale offset when the node re-activates |
| `bForwardRequestsThroughSkippedCachedPoseNodes` | Request routing through cached poses |
| `RootTranslationVelocityDiffMagnitude`, `RootRotationVelocityDiffMagnitude` | Root velocity discontinuity — useful as a *diagnostic* |

The pose-difference struct tracks translation, rotation and scale each as a
**magnitude and a speed** (`TranslationMagnitude`/`TranslationSpeed`,
`RotationAngle`/`RotationSpeed`, `ScaleMagnitude`/`ScaleSpeed`), plus a generic
`Delta` + `Derivative` pair — this *is* the C1 continuity, made explicit.
`bHasRootMotion` is tracked separately, because root motion must not be
inertialized like an ordinary bone.

**Dead blending** is the related alternative: rather than decaying a difference,
progressively extinguish the influence of the outgoing motion while the incoming
animation takes over. UE ships it as `FAnimNode_DeadBlending`. Prefer it where
inertialization's extrapolation misbehaves (e.g. very large pose differences,
where decaying an offset can overshoot).

**Practical rule:** default to inertialization for state-machine transitions and
montage interrupts. Use a blend profile — a single global duration is almost
always wrong, because extremities and the spine need different rates. Watch
`InertializationDeficit` when transitions are triggered rapidly.

## Part 2: who owns displacement?

This is the architectural fork, and it decides how much pain you experience later.

| | Data-driven (root motion) | Code-driven |
|---|---|---|
| Displacement comes from | The animation clip | Movement simulation |
| Foot contact quality | Excellent by construction | Needs warping/IK to fix |
| Responsiveness | Bounded by the clip | Immediate |
| Networking | Harder — must replicate/derive from animation | Easier — simulation is authoritative and predictable |
| Designer control | Tuning means re-authoring animation | Tuning is a variable |

**Neither is universally right**, and the mature answer is usually *code-driven
simulation + animation warped to match*. The research line to read here is
"Code vs Data Driven Displacement" and the two "Fitting Code Driven Displacement"
follow-ups — they are about **extracting** a displacement model from animation
data so code-driven movement can reproduce the clip's motion without playing it
back verbatim.

### Why this matters for a Mover-based project

Mover owns the movement simulation, so displacement is **code-driven** and the
animation system is downstream. That makes the following non-negotiable:

- The animation system must be **fed** the simulation's velocity/state — it must
  not compute its own and hope they agree.
- Any clip authored with root motion is now a **reference signal to match**, not
  a source of truth.
- Foot sliding is the expected default and must be actively fixed (warping,
  stride adjustment, foot-lock IK), not treated as a bug in the animation.

"Propagating Velocities through Animation Systems" is the article that addresses
exactly this: how velocity information must flow through the pipeline so that
what the simulation believes and what the pose shows stay consistent.

## Part 3: motion matching

Motion matching replaces a hand-built state machine with a **search**: each frame,
query a database of poses for the one that best matches (a) the current pose and
(b) the desired future trajectory, then blend to it — usually via inertialization.

The two costs:
- **Data volume.** Quality scales with the size and coverage of the motion
  database, which is expensive to capture and to hold in memory.
- **Search cost.** Mitigated by dimensionality reduction and acceleration
  structures over the feature vectors.

**Learned Motion Matching** attacks the first cost: train networks to reproduce
the matcher's behaviour so you ship a model instead of the full database.

**The trajectory is the interface.** A motion-matching system is only as good as
the future trajectory it is given, and that trajectory must come from the
movement simulation. On a Mover project this is the single integration point that
matters: Mover predicts the trajectory, the animation system consumes it. Get the
units, space (local vs world), and time sampling wrong and the character will
feel subtly disconnected in a way no amount of animation tuning fixes.

Related: **"Creating Looping Animations from Motion Capture"** — clean loops are a
prerequisite for a usable locomotion database, not a polish step.

## Diagnostic checklist

### Project 03 acceptance contract

The ALS full runtime check is protocol v4's `core_trace_steps` scenario. Keep
the displacement decision and the transition choice observable in the trace
that the CLI starts. The checked-in golden manifest records 3481 tracked frames,
3480 physics steps, bit-identical margins, and the `render_ready` plus
`game_thread_anim` harness gates. Regenerate it only from
`<STUDIO>/tools/als-reconstruction/procedures/core-protocol-v4.json`:

```powershell
py -X utf8 "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" golden `
  --check "$DSH_UE_STUDIO_ROOT/tools/anim-build/tests/fixtures/project03_v4_golden_manifest.json"
```

Compilation and editor startup are project-scoped through port `8013` and the
per-project compile lock. This prevents a transition trace from silently using
another project's editor or a partially compiled AnimGraph.

| Symptom | Likely cause |
|---|---|
| Visible pop on state change | Cross-fade instead of inertialization; or duration too short |
| Mushy, floaty transitions | Duration too long; or repeated re-triggering (check `InertializationDeficit`) |
| Fingers/head lag or snap | Missing per-bone `UBlendProfile` |
| Feet slide | Code-driven displacement without warping/IK — expected, must be fixed downstream |
| Animation doesn't match actual speed | Velocity not propagated from the simulation to the animation graph |
| Motion matching picks odd clips | Trajectory input wrong (space, units, or sampling), or database coverage gaps |

## Verification Checklist

- [ ] 每一处过渡都明确选了惯性化或交叉淡入，并写明理由（不是沿用默认）
- [ ] **位移只有一个所有者** —— 根运动、`FLayeredMove`、数据驱动位移三者没有同时作用于同一段
- [ ] 用根运动的动画确实开了 `bEnableRootMotion`，且 `RootMotionRootLock` 设置正确
- [ ] 项目走 Mover 时：montage 根运动经 `QueueMontageRootMotion` 桥接，`JumpToSection` 后**重新排队**（layered move 不回同步 mesh 位置）
- [ ] Motion Matching 的数据库覆盖了实际会用到的速度/方向域，没有靠外插
- [ ] 过渡参数改动后跑过正文的 Diagnostic checklist（诊断口径与本清单互补：本清单查实现，那份查现象）


## Sources

- theorangeduck / Daniel Holden — https://theorangeduck.com/page/all
  (Propagating Velocities through Animation Systems; Inertialization Transition
  Cost; Dead Blending; Learned Motion Matching; Code vs Data Driven Displacement;
  Fitting Code Driven Displacement + Revisited; Creating Looping Animations from
  Motion Capture)
- Traverser (motion warping, predictive collision, procedural ledge climbing) — https://aitorsimona.github.io/Traverser/
- UE 5.8 source: `Engine/Source/Runtime/Engine/Classes/Animation/AnimNode_Inertialization.h`

## Related

`ue-animation-system` (AnimGraph mechanics), `ue-gasp-cpp-performance`, and — on a
Mover-based project — whatever Mover notes the project keeps in its engine reference.
