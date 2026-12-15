# /test-setup — Phase 3: Create Directory Structure

> Part of `/test-setup`. `SKILL.md` names when to read this file; the settings it
> resolved and the rules under its later headings still apply here.

## Phase 3: Create Directory Structure

After approval, create the following files:

### `tests/README.md`

````markdown
# Test Infrastructure

**Engine**: Unreal Engine [version]
**Test Framework**: UE Automation (Automation Spec)
**CI**: `.github/workflows/tests.yml`
**Setup date**: [date]

## Directory Layout

```
Source/<Module>Tests/Private/
  Unit/<system>/         # Automation Specs — formulas, state machines, logic
  Integration/<system>/  # Cross-system and save/load specs
tests/
  smoke/                 # Critical path test list for /smoke-check gate
```

```
production/qa/
  evidence/       # Screenshot logs and manual test sign-off records
```

> **Manual evidence lives under `production/qa/evidence/`, not `tests/`.** That is
> where every consumer reads it — `/smoke-check`, `/test-evidence-review`,
> `/qa-plan`, and the evidence table in `$DSH_UE_STUDIO_ROOT/docs/coding-standards.md`. This
> scaffold and this skill's completion summary must name the same path: listing
> `tests/evidence/` here while the summary reports `production/qa/evidence/`
> creates a directory nothing reads and skips the one everything does.

## Running Tests

Build the editor target first — on a fresh checkout the editor exits before any
test runs — then run the tests (Windows shown; this is `commands.test` in
`project.yaml`):

```
"<UE root>/Engine/Binaries/DotNET/UnrealBuildTool/UnrealBuildTool.exe" <Project>Editor Win64 Development -Project="$(pwd -W 2>/dev/null || pwd)/<Project>.uproject"
"<UE root>/Engine/Binaries/Win64/UnrealEditor-Cmd.exe" "$(pwd -W 2>/dev/null || pwd)/<Project>.uproject" -ExecCmds="Automation RunTests <Project>.; Quit" -unattended -nullrhi -stdout -FullStdOutLogOutput
```

(or Session Frontend → Automation in the editor). The project path must be
absolute: UE does not find a relative one (exit 1, "Project file not found").
On Linux build with `Engine/Build/BatchFiles/Linux/Build.sh` and run the tests
with `Engine/Binaries/Linux/UnrealEditor` and the same arguments; on macOS build
with `Engine/Build/BatchFiles/Mac/Build.sh` — Epic documents no command-line
editor inside `UnrealEditor.app` for the test run
(`$DSH_UE_STUDIO_ROOT/engine-reference/unreal/current-best-practices.md`, "Command Line").

Read the output, not the exit code: a failing test and a run that matched
nothing both exit 255. `Result={Fail}` is a failure; `No automation tests
matched` means no test was built or named `<Project>.…`.

## Test Naming

- **Files**: `[System][Feature]Test.cpp` (the Unreal-cased form of `[system]_[feature]_test`)
- **Spec names**: `"<Project>.<System>.<Feature>"`; `It("[scenario] returns [expected]")`
- **Example**: `CombatDamageTest.cpp` → `Describe("BaseAttack")` / `It("returns expected damage")`

## Story Type → Test Evidence

| Story Type | Required Evidence | Location |
|---|---|---|
| Logic | Automated unit test — must pass | `Source/<Module>Tests/Private/Unit/[System]/` |
| Integration | Integration test OR playtest doc | `Source/<Module>Tests/Private/Integration/[System]/`, or a playtest record in `production/` |
| Visual/Feel | Retained screenshot + lead sign-off | `production/qa/evidence/` |
| UI | Retained screenshot of each screen touched | `production/qa/evidence/` |
| Config/Data | Smoke check pass | `production/qa/smoke-*.md` |

## CI

Tests run automatically on every push to `main` and on every pull request.
A failed test suite blocks merging.
````

The README and this skill's completion summary name the same evidence path —
`production/qa/evidence/` is where `/smoke-check`, `/test-evidence-review`,
`/qa-plan` and the evidence table in `<STUDIO>/docs/coding-standards.md` read,
so a `tests/evidence/` would be a directory nothing reads.

### `production/qa/evidence/.gitkeep`

Create it empty. Git does not keep an empty directory, and this is where
`/story-done`, `/smoke-check` and `/test-evidence-review` look for screenshots and
sign-off records — the completion summary lists it, so it must exist.

### Unreal test module

Create `Source/<Module>Tests/<Module>Tests.Build.cs`:

```csharp
using UnrealBuildTool;

public class <Module>Tests : ModuleRules
{
    public <Module>Tests(ReadOnlyTargetRules Target) : base(Target)
    {
        PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
        PrivateDependencyModuleNames.AddRange(new string[] { "Core", "CoreUObject", "Engine", "<Module>" });
    }
}
```

Create `Source/<Module>Tests/Private/<Module>Tests.cpp` (module boilerplate):

```cpp
#include "Modules/ModuleManager.h"
IMPLEMENT_MODULE(FDefaultModuleImpl, <Module>Tests);
```

Create `Source/<Module>Tests/Private/Unit/README.md` with content:
`Unit Automation Specs go here — one subdirectory per system (e.g. Unit/Combat/CombatDamageTest.cpp)`

Create `Source/<Module>Tests/Private/Integration/README.md` with content:
`Integration Automation Specs go here — one subdirectory per system`

**Register the module in the `.uproject`.** Show the diff and ask before
editing — it is an existing file the editor also writes:

```json
{ "Name": "<Module>Tests", "Type": "Editor", "LoadingPhase": "Default" }
```

appended to the `Modules` array. Then tell the user to regenerate project files
(right-click the `.uproject` → *Generate Visual Studio project files*, or
`UnrealBuildTool -projectfiles`) and rebuild the editor target.

> **The `.Build.cs` and module boilerplate above are written from the pinned
> reference's module conventions, not verified against the installed engine.**
> If `Installed at pin time` in `<STUDIO>/engine-reference/unreal/VERSION.md` is
> `NOT DETERMINED`, say so in the summary: *"test module NOT VERIFIED — compile
> it once in the editor before relying on it."* A module that fails to compile
> makes every later test run report nothing, which reads as a pass.

Note in the README: **Writing the first spec**
```cpp
#include "Misc/AutomationTest.h"

#if WITH_DEV_AUTOMATION_TESTS

BEGIN_DEFINE_SPEC(FCombatDamageSpec, "<Project>.Combat.Damage",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ProductFilter)
END_DEFINE_SPEC(FCombatDamageSpec)

void FCombatDamageSpec::Define()
{
    Describe("BaseAttack", [this]()
    {
        It("returns expected damage", [this]()
        {
            TestEqual(TEXT("damage"), 10, 10);
        });
    });
}

#endif // WITH_DEV_AUTOMATION_TESTS
```
The flags need an application context **and** a filter; game tests use
`ProductFilter` — there is no `GameFilter` flag. Check `EAutomationTestFlags`
names against `<STUDIO>/engine-reference/unreal/` for the pinned version before
relying on them — flag names have changed across 5.x. `<Project>.` is the root
the filter in `commands.test` uses: the project name, or the distinct root
`/setup-engine` chose when the project's name is also an engine area (`Audio`,
`Core`, `Input`, …) — write that root.

---
