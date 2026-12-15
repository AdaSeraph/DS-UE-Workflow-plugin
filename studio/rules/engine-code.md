---
paths:
  - "Source/**/Core/**"
  - "Plugins/*/Source/**/Core/**"
  - "Source/**/*.Build.cs"
  - "Source/**/*.Target.cs"
  - "Plugins/*/Source/**/*.Build.cs"
---

# Engine Code Rules

- ZERO allocations in hot paths (update loops, rendering, physics) — pre-allocate, pool, reuse
- All engine APIs must be thread-safe OR explicitly documented as single-thread-only
- Profile before AND after every optimization — document the measured numbers
- Engine code must NEVER depend on gameplay code (strict dependency direction: engine <- gameplay)
- Every public API must have usage examples in its doc comment
- Changes to public interfaces require a deprecation period and migration guide
- Use RAII / deterministic cleanup for all resources
- All engine systems must support graceful degradation
- Before writing engine API code, consult `<STUDIO>/engine-reference/unreal/` for the pinned version, and **read the real header** via `/learn-engine-api` — reference docs are a cache, the source is the contract

## Examples

**Correct** (zero-alloc hot path):

```cpp
// Member container reused each frame — Reset() keeps the allocation
UPROPERTY(Transient)
TArray<TObjectPtr<AActor>> NearbyCache;

void UProximitySubsystem::Tick(float DeltaTime)
{
    NearbyCache.Reset();  // Reuse, don't reallocate
    SpatialGrid.QueryRadius(Origin, Radius, NearbyCache);
}
```

**Incorrect** (allocating in hot path):

```cpp
void UProximitySubsystem::Tick(float DeltaTime)
{
    TArray<AActor*> Nearby;  // VIOLATION: allocates every frame
    UGameplayStatics::GetAllActorsOfClass(GetWorld(), AEnemy::StaticClass(), Nearby);  // VIOLATION: world scan every frame
}
```
