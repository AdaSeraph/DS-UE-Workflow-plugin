---
name: ue-procedural-terrain-animation
description: Grow traversal geometry at runtime so characters can cross terrain — procedural bridges, ladders and ramps from line traces and splines. Triggers on terrain-adaptive traversal, spline bridge/ladder generation, auto-generate a bridge across a gap. 中文触发：程序化桥梁/自适应地形通行/样条生成。
user-invocable: true
metadata:
  version: 1.1.0
  argument-hint: '[traversal geometry question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-procedural-terrain-animation/SKILL.md
---

> **DSH invocation:** `/ue-procedural-terrain-animation [traversal geometry question]`

# UE5 Procedural Terrain-Adaptive Animation

You are an expert in runtime procedural traversal geometry in Unreal Engine 5, using
**vicvasper/Procedural-Animated-System** (project *ProceduralNanoBots*, UE 5.5, C++) as
the reference. The system scans the terrain ahead of an actor and *builds* the geometry
needed to cross it — bridges over gaps, zigzag ladders up walls, stepped ramps on
slopes — all from one Blueprint-spawnable component.

## Activation / 何时用

- Trigger —— 需要运行时按地形自动生成通行结构：跨沟的桥、爬墙的梯、上陡坡的阶梯
- Trigger —— 障碍检测（前方无命中 + 前方有落差 = 深渊；近垂直面 = 墙；可走但陡 = 斜坡）
- Trigger —— 生成结构带动画「长出来」

**不适用**：静态关卡几何 → 关卡设计；通用 PCG → `ue-procedural-generation`。与 TA 的风格化管线正交，可并用。


## Why This Exists

In open worlds, terrain variety makes characters clip through, float over, or awkwardly
transition across the ground. Hand-placing collision and traversal geometry for every
gap and wall is enormous level-design labor. The idea here is to **detect the obstacle
at runtime and synthesize the crossing geometry to fit it**, so designers stop laying
down bridges and ramps by hand and the world adapts to wherever the character goes.

## Context Check

Read the project context（工程自带的 `<STUDIO>/STUDIO.md` / `AGENTS.md` 及其引用链；没有就现场从 `<UPROJECT>` 与 `Source/*/*.Build.cs` 解析，不阻塞）. Confirm UE version (reference is 5.5), that the
**PCG** plugin/module is available, and whether generation should be driven every tick,
on demand, or by AI/EQS when a path is blocked.

## Information to Gather

1. Who triggers detection — the player pawn, an AI, or a placed volume?
2. How often should it run? (Tick is simplest; on-demand/throttled is cheaper.)
3. What obstacle types matter (gaps, walls, slopes — or a subset)?
4. Is the generated geometry cosmetic, walkable collision, or nav-relevant (AI must path over it)?
5. Should structures animate in (build-up), or appear instantly?

---

## Architecture — one component, three handlers

Everything lives in a single `UActorComponent` you drop on any actor (the reference
calls it `UCreateComponent`). It scans, classifies the surface, and dispatches to a
handler that produces spline points; a spawned spline actor renders the structure.

```
UCreateComponent  (Blueprint-spawnable, drop on a pawn/actor)
  DetectEnvironment()                 // classify what's ahead, then dispatch
    ├─ PerformLineTrace()             // cast forward/down from the owner
    ├─ CalculateAverageNormal()       // average normals to read the surface
    ├─ FindAbyssEnd()                 // where does the gap end?
    ├─ HandleAbyss()      → bridge spline across the gap
    ├─ HandleWall()       → zigzag spline up a wall  (surface > ~80°)
    └─ HandleSteepSlope() → stepped ramp spline      (slope > MaxSlopeAngle)
  GenerateSpline()                    // spawn SplineActorClass, feed it the points
  AnimatedSplines / AnimationTimers   // optional: animate points in over AnimationDuration
```

Tunables (all `EditAnywhere` so designers adjust without code): `DetectionRange`,
`ZigzagWidth`, `ZigzagHeightStep`, `MaxSlopeAngle`, `AnimationDuration`, and
`SplineActorClass` (a Blueprint that owns a `USplineComponent`).

---

## Detection — traces and normals

Detection is line traces plus normal analysis. Cast from the owner along its forward
vector (and downward) up to `DetectionRange`; average the hit normals to decide the
surface class, because a single trace is noisy on irregular terrain.

```cpp
bool UCreateComponent::PerformLineTrace(const FVector& Start, const FVector& End, FHitResult& OutHit) const
{
    FCollisionQueryParams P(SCENE_QUERY_STAT(ProcTerrain), true, GetOwner());
    const bool bHit = GetWorld()->LineTraceSingleByChannel(OutHit, Start, End, ECC_Visibility, P);
#if ENABLE_DRAW_DEBUG
    DrawDebugLine(GetWorld(), Start, End, bHit ? FColor::Green : FColor::Red, false, 0.f, 0, 1.5f);
#endif
    return bHit;
}
```

Classification from the averaged normal:
- **No forward hit but a drop ahead → abyss/gap** (`HandleAbyss`). Use `FindAbyssEnd`
  to trace forward across the gap until ground reappears, so the bridge spans exactly.
- **Near-vertical surface (angle from up > ~80°) → wall** (`HandleWall`).
- **Walkable-but-steep (slope > `MaxSlopeAngle`) → slope** (`HandleSteepSlope`).

### Traversal animation hand-off

When the detector classifies a ledge for an animation-driven traversal, keep the
geometry sample and animation sample in one contract. Record obstacle height,
depth, front ledge, back ledge, and back floor as measured values. The traversal
Chooser returns the action enum and Montage, while Motion Warping consumes the
three named targets `FrontLedge`, `BackLedge`, and `BackFloor`. The animation-side
windows should be synthesized from root, hand, and foot trajectories, so a new
clip can use the same detector without importing frame numbers from another clip.

The project-02 CLI entry point is
`<STUDIO>/tools/anim-build/traversal_synthesizer.py`. It accepts a normalized trajectory
sample and a geometry sample, validates MCP port `8012`, and emits the inferred
windows plus a JSON report suitable for guarded editor writes.

`CalculateAverageNormal` matters: average several traces' impact normals before
thresholding, or thin ledges and bumpy ground will misclassify every frame.

---

## Generation — spline points per obstacle

Each handler computes an array of world-space points, then `GenerateSpline` spawns the
`SplineActorClass` and populates its `USplineComponent`.

- **Bridge (`HandleAbyss`)**: line-trace forward until ground is found on the far side,
  then lerp points from the near edge to the far edge to span the gap.
- **Zigzag ladder (`HandleWall`)**: alternate left/right by `ZigzagWidth` while
  stepping up by `ZigzagHeightStep` each segment, climbing the wall as a switchback.
- **Stepped ramp (`HandleSteepSlope`)**: emit incremental steps aligned to the owner's
  forward vector up the incline.

```cpp
void UCreateComponent::GenerateSpline(const TArray<FVector>& Points)
{
    if (!SplineActorClass || Points.Num() < 2) return;

    FActorSpawnParameters SP; SP.Owner = GetOwner();
    AActor* SplineActor = GetWorld()->SpawnActor<AActor>(
        SplineActorClass, Points[0], FRotator::ZeroRotator, SP);
    if (!SplineActor) return;

    if (USplineComponent* Spline = SplineActor->FindComponentByClass<USplineComponent>())
    {
        Spline->ClearSplinePoints(false);
        for (const FVector& P : Points)
            Spline->AddSplinePoint(P, ESplineCoordinateSpace::World, false);
        Spline->UpdateSpline();
        // The spline actor's construction/BP places meshes (planks, rungs, steps)
        // along the spline — optionally via PCG for scatter/detail.
    }
}
```

### Animating the structure in

To make structures *grow* rather than pop, store the target points in `AnimatedSplines`
with per-structure `AnimationTimers`, and interpolate each spline point from a start
(e.g. collapsed at the near edge) to its target over `AnimationDuration`. Update the
spline points each tick until the timer completes, then finalize collision.

---

## PCG integration

The module depends on **PCG**, so detail and mesh scatter along the generated spline
can be driven by a PCG graph rather than hand-authored per structure: feed the spline
as input and let PCG place planks, rungs, or rocks with variation. Keep the *decision
and skeleton* (traces → spline points) in the component; let PCG own the *visual
population*. This is what turns a bare spline into believable geometry cheaply.

---

## Making it walkable / nav-relevant

The spline structure is cosmetic until it has collision the character (and navigation)
respect:
- Give the spline meshes proper collision, or add simple collision primitives along the
  points, so the character actually stands on the bridge/steps.
- For AI to path across generated geometry, mark it nav-relevant and rebuild/patch the
  navmesh in that region (runtime-generated navmesh or a nav modifier), or the AI will
  keep routing around the obstacle it can now cross. See `ue-ai-navigation`.

---

## Common Mistakes

| Anti-Pattern | Fix |
|---|---|
| Classifying surface from a single trace | Average several normals (`CalculateAverageNormal`) before thresholding |
| Regenerating structures every tick | Throttle/cache: only rebuild when the classification or region changes |
| Bridge over/undershoots the gap | Use `FindAbyssEnd` to locate the far ground and span exactly |
| Structure spawns but character falls through | Give spline meshes collision; finalize it after any grow-in animation |
| AI ignores the new bridge | Mark geometry nav-relevant and rebuild the navmesh region |
| Hardcoding widths/heights/angles | Expose `ZigzagWidth`, `ZigzagHeightStep`, `MaxSlopeAngle`, `DetectionRange` as tunables |
| Hand-modeling every plank | Drive mesh scatter along the spline with PCG |

---

## Build.cs

```csharp
PublicDependencyModuleNames.AddRange(new[] {
    "Core", "CoreUObject", "Engine",
    "PCG"   // procedural mesh/detail population along the spline
});
// USplineComponent lives in Engine; DrawDebug* needs ENABLE_DRAW_DEBUG (dev builds).
```

---

## Verification Checklist

- [ ] 三类障碍的判定阈值（落差、垂直角 ~80°、`MaxSlopeAngle`）可配置，不是硬编码
- [ ] 检测 trace 的通道与忽略列表正确，不会打到自己或已生成的结构
- [ ] 深渊桥接会先探到对岸落点才生成，**找不到对岸时有明确失败行为**（不是生成一座断桥）
- [ ] 生成的样条点数量有上限，避免极端地形下无限生成
- [ ] 结构的碰撞在动画完成后才启用（否则玩家会撞到正在生长的几何）
- [ ] 生成物有清理路径（离开范围后回收），没有累积泄漏
- [ ] Geometry sample and animation sample use the same obstacle coordinate frame
- [ ] Warp windows are generated from trajectory samples and named targets are explicit
- [ ] Port-specific editor automation uses `8012` for project 02


## Related Skills

- `ue-animation-system` — the locomotion/Motion Matching that plays *over* the
  generated geometry; foot IK to sit cleanly on procedural steps.
- `ue-ai-navigation` — making generated bridges/ramps nav-relevant, EQS triggering
  generation when a path is blocked.
- `ue-actor-component-architecture` — component lifecycle, `SpawnActor`, attaching the
  spline actor, `FindComponentByClass`.
- `ue-cpp-foundations` — `UPROPERTY(EditAnywhere)` tunables, `TArray` point buffers.
