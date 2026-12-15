---
paths:
  - "tests/**"
  - "Source/*Tests/**"
---

# Test Standards

- Test naming: `[System][Feature]Test.cpp` files; spec path `"<Project>.[System].[Feature]"`;
  `It("[scenario] [expected result]")` — every name says the scenario and the expected
  result. The project's test command, `Automation RunTests <Project>.`, runs every
  test whose name contains `<Project>.` (a substring match, not a prefix), so name
  tests under the same root `commands.test` filters on
- Tests compile only inside the test module (`Source/<Module>Tests/Private/`) and are
  guarded by `#if WITH_DEV_AUTOMATION_TESTS`; game tests use
  `EAutomationTestFlags::EditorContext | EAutomationTestFlags::ProductFilter` (there is
  no `GameFilter`)
- Every test must have a clear arrange/act/assert structure
- Unit tests must not depend on external state (filesystem, network, database)
- Integration tests must clean up after themselves
- Performance tests must specify acceptable thresholds and fail if exceeded
- Test data must be defined in the test or in dedicated fixtures, never shared mutable state
- Mock external dependencies — tests should be fast and deterministic
- Every bug fix must have a regression test that would have caught the original bug —
  and **you must watch it fail before you trust it.** Run the new test against the
  unfixed code, confirm it fails, then apply the fix and confirm it passes. A
  regression test that has only ever been seen passing is not known to test anything.

  > This is `<STUDIO>/rules/skill-authoring.md`'s "a gate you have not watched fail
  > is not a gate", applied to tests. It is written out here because stating the
  > *goal* is not enough. A regression test for an iteration-order defect can use
  > a fixture where no cell takes part in two transfers per tick — it then passes
  > against the very bug it was written for, and looks authoritative doing it. The
  > fixture, not the assertion, is what makes it useless, and only running it
  > against the unfixed code exposes that.

## Examples

**Correct** (proper naming + Arrange/Act/Assert) — Unreal Automation Spec,
`Source/<Module>Tests/Private/Unit/Health/HealthTakeDamageTest.cpp`:

```cpp
#include "Misc/AutomationTest.h"
#include "HealthState.h"

#if WITH_DEV_AUTOMATION_TESTS

BEGIN_DEFINE_SPEC(FHealthSpec, "<Project>.Health.TakeDamage",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ProductFilter)
END_DEFINE_SPEC(FHealthSpec)

void FHealthSpec::Define()
{
    It("reduces health by the damage amount", [this]()
    {
        // Arrange
        FHealthState Health{ /*Max*/ 100.f, /*Current*/ 100.f };

        // Act
        Health.TakeDamage(25.f);

        // Assert
        TestEqual(TEXT("current health"), Health.Current, 75.f);
    });
}

#endif // WITH_DEV_AUTOMATION_TESTS
```

**Incorrect**:

```cpp
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FTest1, "Game.Test1", EAutomationTestFlags::ProductFilter) // VIOLATION: no descriptive name, no <Project>. root, no context flag
bool FTest1::RunTest(const FString&)
{
    FHealthState H; H.TakeDamage(25.f);          // VIOLATION: no arrange step, no clear assert
    TestTrue(TEXT("hurt"), H.Current < 100.f);   // VIOLATION: imprecise assertion
    return true;
}
```
