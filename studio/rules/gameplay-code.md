---
paths:
  - "Source/**/Gameplay/**"
  - "Source/**/Abilities/**"
  - "Source/**/Attributes/**"
  - "Source/**/GameplayEffects/**"
  - "Source/**/GameplayTags/**"
  - "Source/**/Characters/**"
  - "Source/**/Player/**"
  - "Source/**/Weapons/**"
  - "Source/**/Movement/**"
  - "Source/**/AnimNotifies/**"
  - "Plugins/*/Source/**/Gameplay/**"
  - "Plugins/*/Source/**/Abilities/**"
  - "Plugins/*/Source/**/Attributes/**"
  - "Plugins/*/Source/**/GameplayEffects/**"
  - "Plugins/*/Source/**/GameplayTags/**"
  - "Plugins/*/Source/**/Characters/**"
  - "Plugins/*/Source/**/Player/**"
  - "Plugins/*/Source/**/Weapons/**"
  - "Plugins/*/Source/**/Movement/**"
  - "Plugins/*/Source/**/AnimNotifies/**"
---

# Gameplay Code Rules

- ALL gameplay values MUST come from external config/data files, NEVER hardcoded
- Use delta time for ALL time-dependent calculations (frame-rate independence)
- NO direct references to UI code — use delegates, Gameplay Messages or Gameplay Tags for cross-system communication
- Every gameplay system must implement a clear interface
- State machines must have explicit transition tables with documented states
- Write unit tests for all gameplay logic — separate logic from presentation
- Document which design doc each feature implements in code comments
- No static singletons for game state — use dependency injection

## Examples

**Correct** (data-driven):

```cpp
// Tuned in a Data Asset (UCombatTuning : UPrimaryDataAsset), not in code
const float Damage = CombatTuning->BaseDamage;
const float Step   = Stats->MovementSpeed * DeltaTime;
```

**Incorrect** (hardcoded):

```cpp
const float Damage = 25.0f;  // VIOLATION: hardcoded gameplay value
const float Step   = 5.0f;   // VIOLATION: not from data, not using DeltaTime
```
