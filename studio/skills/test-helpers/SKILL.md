---
name: test-helpers
description: Generate Unreal Automation test helper libraries — assertion utilities, factory functions, test-world setup in the test module. Reduces boilerplate.
user-invocable: true
metadata:
  argument-hint: '[system-name | all | scaffold]'
  allowed-tools: Read, Glob, Grep, Write, Agent, Bash(bash "*/.claude/skills/test-helpers/../../hooks/yaml-helper.sh" resolve_config *)
  model: sonnet
  portability: studio
  source-format: claude-code-skill
  source-path: .claude/skills/test-helpers/SKILL.md
---

> **DSH invocation:** `/test-helpers [system-name | all | scaffold]`

> **DSH preflight — run this before continuing.** DSH does not execute Claude Code's shell preludes when a skill loads. Run the command below with the shell tool and use its output wherever this skill refers to resolved values.
>
> ```bash
> bash "$DSH_UE_STUDIO_ROOT/hooks/yaml-helper.sh" resolve_config --keys automation
> ```

**Automation mode**: Resolve `modes.automation` (`project.local.yaml` →
`project.yaml` → default `collaborative`). Every `AskUserQuestion` call and
every file write follows `<STUDIO>/docs/automation-modes.md`
(collaborative asks always · guided major-only · autonomous logs and proceeds;
`automation_always_ask` categories always prompt).

# Test Helpers

Writing test cases is faster and more consistent when common setup, teardown,
and assertion patterns are abstracted into helpers. This skill generates a
helper library in the project's Automation test module, tailored to the
project's systems — so every developer writes less boilerplate and more
assertions.

**Output:** `Source/<Module>Tests/Private/Helpers/` with helper headers.
Helpers must compile, so they live in the test module that `/test-setup`
scaffolds — never under `tests/`, which UnrealBuildTool does not build.

**When to run:**
- After `/test-setup` scaffolds the framework (first time)
- When multiple test files repeat the same setup boilerplate
- When starting to write tests for a new system

---

## Assertions: use the project's test framework, never bare `assert()`

**Generated helpers must assert through the Automation framework's assertion
API** (`TestTrue`, `TestEqual`, `TestNotNull`, `AddError` on the running test),
resolved from `testing.framework` — not through `check()`, `ensure()` or a bare
`assert()`.

Two things go wrong with `check()`/`assert()` in a helper, and both are silent:

1. **It aborts the run instead of failing the test.** A framework assertion
   records a failure and continues, so one broken expectation yields one red test.
   A bare `assert()` halts execution, so the first failure hides every result
   after it.
2. **It is stripped in release builds.** A helper library built on `assert()`
   stops asserting entirely in exactly the build you most want checked, and does
   so without any error — the tests still "pass".

**Look up the assertion form for the pinned version before generating code.**
Do not copy the forms in this file or in other skills' examples as
authoritative — they are illustrative. If you cannot confirm the correct API
against `<STUDIO>/engine-reference/unreal/` or the installed engine, say so and
generate no helper rather than guessing.

**Helpers must not register tests.** A helper header that contains
`IMPLEMENT_SIMPLE_AUTOMATION_TEST` or `BEGIN_DEFINE_SPEC` is discovered by the
runner as a test containing zero assertions. Helpers are plain functions and
macros; only real test files define specs.

---

## 1. Parse Arguments

**Modes:**
- `/test-helpers [system-name]` — generate helpers for a specific system
  (e.g., `/test-helpers combat`)
- `/test-helpers all` — generate helpers for all systems with test files
- `/test-helpers scaffold` — generate only the base helper library (no
  system-specific helpers); use this on first run
- No argument — run `scaffold` if no helpers exist, else `all`

---

## 2. Detect Engine and Language

Read from `project.yaml` first, falling back to `<STUDIO>/docs/technical-preferences.md` for any key that is absent or empty:
- `engine.name` (else the `Engine:` value) — must be `Unreal`
- `engine.language` (else the `Language:` value)
- `testing.framework` (else `Framework:` from the Testing section)

If the engine is not configured in either source: "Engine not configured. Run `/setup-engine` first."
If no `Source/*Tests/*.Build.cs` exists: "No Automation test module found. Run `/test-setup` first." — and stop.

---

## 3. Load Existing Test Patterns

Scan the test module for patterns already in use:

```
Glob pattern="Source/*Tests/**/*Test.cpp" (all Automation test files)
```

For a representative sample (up to 5 files), read the test files and extract:
- Setup patterns (how `BeforeEach` / `AfterEach` / fixtures are written)
- Common assertion patterns (what is being asserted most often)
- Object creation patterns (how UObjects, Actors or test worlds are created in tests)
- Mock/stub patterns (how dependencies are replaced)

This ensures generated helpers match the project's existing style, not a
generic template.

Also read:
- `design/gdd/systems-index.md` — to know which systems exist
- In-scope GDD(s) — to understand what data types and values need testing. Read
  them by section: find the headings you need with the Grep tool (pattern `^#`,
  content mode) and Read those ranges with offset and limit.
- `docs/architecture/tr-registry.yaml` — to map requirements to tested systems

---

**Unreal knowledge skills.** Match the work against the *Trigger* column of
`<STUDIO>/docs/ue-skill-map.md` and apply its § Selection rules: pass the
matching `/ue-*` skill paths (at most 3) to the agents spawned here, add a
selected skill's owner if it is not already spawned, and print
`Knowledge skills: <list>` — or `Knowledge skills: none matched`. Helper generation usually selects `/ue-testing-debugging`, plus the domain skill of the system being helped (e.g. `/ue-gameplay-abilities` for GAS test fixtures).

## 4. Generate the Base Helpers

**Base helper** (`Source/<Module>Tests/Private/Helpers/GameTestHelpers.h`):

```cpp
#pragma once

#include "CoreMinimal.h"
#include "Misc/AutomationTest.h"

/**
 * Game-specific assertion macros and helpers for [Project Name] automation tests.
 * Include in any test file that needs domain-specific assertions.
 *
 * Use inside a spec's It()/BeforeEach() lambdas, where TestTrue/TestNotNull
 * resolve against the running spec (`this`).
 *
 * Usage:
 *   GAME_TEST_ASSERT_IN_RANGE(DamageValue, 10.0f, 50.0f, TEXT("Damage"));
 */

// Assert a float value is within inclusive range [Min, Max]
#define GAME_TEST_ASSERT_IN_RANGE(Value, Min, Max, Label) \
    TestTrue( \
        FString::Printf(TEXT("%s (%.2f) in range [%.2f, %.2f]"), Label, Value, Min, Max), \
        (Value) >= (Min) && (Value) <= (Max) \
    )

// Assert a UObject pointer is valid (not null, not garbage collected)
#define GAME_TEST_ASSERT_VALID(Ptr, Label) \
    TestTrue( \
        FString::Printf(TEXT("%s is valid"), Label), \
        IsValid(Ptr) \
    )

// Assert an Actor is in the world (spawned successfully)
#define GAME_TEST_ASSERT_SPAWNED(ActorPtr, ClassName) \
    TestNotNull( \
        FString::Printf(TEXT("Spawned actor of class %s"), TEXT(#ClassName)), \
        ActorPtr \
    )

/**
 * Helper to create a minimal test world.
 * Remember to call World->DestroyWorld(false) in teardown.
 * NOT VERIFIED against the pinned version — world-context APIs have changed
 * across 5.x; confirm against $DSH_UE_STUDIO_ROOT/engine-reference/unreal/ before emitting.
 */
namespace GameTestHelpers
{
    inline UWorld* CreateTestWorld(const FString& WorldName = TEXT("TestWorld"))
    {
        UWorld* World = UWorld::CreateWorld(EWorldType::Game, false);
        FWorldContext& WorldContext = GEngine->CreateNewWorldContext(EWorldType::Game);
        WorldContext.SetCurrentWorld(World);
        return World;
    }
}
```

---

## 5. Generate System-Specific Helpers

For `[system-name]` or `all` modes, generate a helper per system:

Read only the GDD sections this needs — `Grep pattern="^## ([0-9]+\. )?(Formulas|Edge Cases|Detailed Rules|Detailed Design)" path="design/gdd/[system].md" output_mode="content" -A 30` (the optional number matches a reverse-documented GDD's `## 4. Formulas`) — rather than a full read (every peer skill section-greps GDDs; in `all` mode a full read multiplies across each system's 400+-line GDD). Extract:
- Data types (entity types, component names)
- Formula variables and their bounds
- Common test scenarios mentioned in Edge Cases

Generate `Source/<Module>Tests/Private/Helpers/[System]TestFactory.h` with
factory functions specific to that system's objects.

Example pattern for a `Combat` system:

```cpp
#pragma once
// Factory and assertion helpers for Combat system tests.
// Generated by /test-helpers combat on [date].
// Based on: design/gdd/combat.md

#include "CoreMinimal.h"
#include "GameTestHelpers.h"

namespace CombatTestFactory
{
    // From GDD: damage formula bounds (Formulas section)
    constexpr float DamageMin = 0.0f;
    constexpr float DamageMax = 999.0f;

    // Plain data for damage-formula tests — no world, no Actors.
    struct FAttackerStats { float Attack = 10.0f; float CritChance = 0.0f; };
    struct FTargetStats   { float Defense = 0.0f; float Health = 100.0f; };

    inline FAttackerStats MakeAttacker(float Attack = 10.0f, float CritChance = 0.0f)
    {
        return FAttackerStats{ Attack, CritChance };
    }

    inline FTargetStats MakeTarget(float Defense = 0.0f, float Health = 100.0f)
    {
        return FTargetStats{ Defense, Health };
    }
}

// Assert damage output is within GDD-specified bounds (use inside It()).
#define COMBAT_ASSERT_DAMAGE_IN_BOUNDS(Damage) \
    GAME_TEST_ASSERT_IN_RANGE(Damage, CombatTestFactory::DamageMin, CombatTestFactory::DamageMax, TEXT("damage"))
```

When the system uses GAS, build fixtures from the attribute set and effect specs
the way `/ue-gameplay-abilities` describes, rather than faking stats with plain
structs.

---

## 6. Write Output

Present a summary of what will be created:

```
## Test Helpers to Create

Base helpers (Unreal Engine [version]):
- Source/<Module>Tests/Private/Helpers/GameTestHelpers.h

System helpers ([mode]):
- Source/<Module>Tests/Private/Helpers/[System]TestFactory.h  ← from [system] GDD
```

Ask: "May I write these helper files to `Source/<Module>Tests/Private/Helpers/`?"

**Never overwrite existing files.** If a file already exists, report:
"Skipping `[path]` — already exists. Remove the file manually if you want it
regenerated."

After writing: Verdict: **COMPLETE** — helper files created.

"Helper files created. To use them in a test:
`#include \"Helpers/GameTestHelpers.h\"` from any spec in the test module, then
rebuild the editor target."

---

## Collaborative Protocol

- **Never overwrite existing helpers** — they may contain hand-written
  customisations. Only generate new files that don't exist yet
- **Generated code is a starting point** — the generated factory functions use
  plain structs for simplicity; adapt to the actual class structure once
  the code exists
- **Helpers should reflect the GDD** — bounds and constants in helpers should
  trace to GDD Formulas sections, not invented values
- **Ask before writing** — always confirm before creating files in the test module

## Agent handoff

**Owner: `qa-tester`** — routing authority `<STUDIO>/docs/workflow-skill-map.md`.

This command runs in the session that invoked it. When it ends with findings or
a document, offer once:

> "Hand this to `qa-tester` to adopt the helpers in existing tests?"

On yes, spawn `qa-tester` via `Agent` with the output (or its path) and the user's
answers. On no, or when nothing was found, end without spawning. Inside an agent
that has no `Agent` tool, end the report with `Next: qa-tester — adopt the helpers in existing tests` instead.
Either way the report's last line names what happened:
`Handoff: qa-tester spawned | declined | named | not needed`.

## Next Steps

- Run `/test-setup` if the test framework has not been scaffolded yet.
- Use `/dev-story` to implement stories — helpers reduce boilerplate in new test files.
- Run `/skill-test` to validate other skills that may need helper coverage.
