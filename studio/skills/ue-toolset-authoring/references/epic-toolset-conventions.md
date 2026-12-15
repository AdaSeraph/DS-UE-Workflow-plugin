# Toolset authoring conventions (Epic) / Epic 的 toolset 撰写规范

> **Provenance.** Adapted from `skills/create-toolset/SKILL.md` in
> EpicGames/unreal-engine-skills-for-claude-code-plugin 3.1.1 (`a6aa73a`), MIT,
> Copyright (c) 2026 Epic Games, Inc. — the conventions of the team that builds
> `ToolsetRegistry`. Changes from upstream are marked **[adapted]**; the conflicts
> with this skill's measured notes and how they resolve are in `SKILL.md` §6.
> 本文是 ToolsetRegistry 作者团队的规范原文改编；与本 skill 实测结论的冲突及裁决见 `SKILL.md` §6。

A toolset is a collection of static, AI-callable functions registered with
`ToolsetRegistry` and exposed through the MCP server. The goal is to widen what an
agent can do inside the editor.

## Principles

**Clean** — design the simplest API that does useful work in the domain. Don't mirror
Unreal's APIs directly; they are often more complex than a tool needs. Heuristic:
would a technical artist understand it without reading the implementation?

**Complete** — CRUD symmetry. If you can set a thing you can get it; a create has a
delete. Getters without setters are fine when mutation isn't possible or useful.

**Composable** — consistent types for the same kind of operation across the toolset.
If `get_graph()` returns a `Graph`, `get_graph_nodes()` takes a `Graph`. Functions
combine naturally into bigger results.

**DRY** — no duplication within a toolset or across toolsets. `ObjectTools` already
provides generic UObject property get/set; don't reimplement it. If the capability
lives elsewhere, call it or point to it.

## Before you write

Work through these in order before touching code.

1. **Does it already exist?** With the editor running: `list_toolsets`, then
   `describe_toolset` on anything relevant. Without MCP: search the codebase for
   folders named `Toolsets` and read the C++ headers or Python toolset files. If the
   capability is exposed, there is nothing to build — point the user to the tool.
2. **Is the request more general than it sounds?** "Read Blueprint asset metadata"
   sounds like `BlueprintTools`, but metadata applies to every asset, so it belongs in
   `AssetTools`. Solving it generically is almost always better.
3. **Does a toolset for this domain exist?** Add to it (a mesh query goes into
   `StaticMeshTools`) rather than creating a new one.
4. **Does a new toolset need its own plugin?** Closely related to an existing plugin →
   add it there. A distinct domain may warrant its own plugin. Ask the user when it
   isn't obvious.
5. **Choose the language — the user's call, informed.** Python is generally preferred:
   faster to iterate and easier to change.
   - **Python:** search the stubs at `<PROJECT>/Intermediate/PythonStub/unreal.py`
     (search it; don't read it whole). If the file is missing, the user must enable
     **Developer Mode** in *Edit → Project Settings → Plugins → Python* and restart —
     worth recommending for any toolset work. If every API you need is there, Python is
     the right choice. If something small is missing, flag it; a minor engine tweak may
     still make Python the better option.
   - **C++:** the right choice when Python coverage is thin or absent.

   Summarize what each language offers and let the user decide before writing code.
   **If neither language has the API, don't work around it** — stop and tell the user
   so they can extend the engine. Workarounds make fragile tools that break silently.

## Shared conventions (C++ and Python)

- **Don't duplicate existing tools.**
- **Documentation is required** at every level (below).
- **Use real types.** Parameters and returns are the actual type (`int32`, `FVector`,
  `TArray<FString>`, a struct, …); the registry serializes them. Converting to or from
  a JSON-formatted string inside a tool is a code smell — a string type should mean a
  genuine string.
- **Return values carry data, not status.** Returning normally means success; raising
  means failure. Never return a boolean, error string or result wrapper to signal an
  error. **[adapted]** A tool whose *job* is to report findings (a validator) returns
  those findings as its data — see `SKILL.md` §6.1.
- **All tool methods are static.** No instance state.
- **Tests are mandatory** (below).

## Documentation

Short and precise beats long. **The test for every line: could a competent reader infer
it from the signature, names and types alone? If yes, cut it.** LLMs over-document by
default — resist it. Cut signature restatement (types, defaults, optionality), usage
and chaining narration, worked examples of the obvious, and speculation about what a
field might contain.

**Document what the code does, not why you wrote it that way.** Implementation
rationale is not contract.

Keep what can't be inferred: units, ranges, non-obvious encodings ("a single
space-separated string"), what an empty or null result means, domain meaning the name
doesn't carry.

- **Toolset class:** 1–3 sentences on the domain and the kinds of operations. An agent
  often sees only the toolset name and this description, so it must stand alone. Don't
  enumerate tool names.
- **Each tool:** what it does, every parameter, the return value — meaning and units.
- **Structs:** the struct (what it represents, when it's used) and every field.
  UPROPERTY metadata such as `ClampMin` / `ClampMax` is extracted into the schema
  automatically — use it instead of restating constraints in prose.

```cpp
// Over-documented: every line restates the signature or narrates usage.
/**
 * Runs a cheat. @param CheatName The cheat name (case-insensitive), pass it to run the cheat.
 * @param Args Optional arguments; fill in the slots from the Args hint (e.g. "<float F>" -> "2.0",
 *             "<float A> <float B>" -> "1 2"). Empty string for no arguments.
 */
// Trimmed: only the non-inferable facts remain.
/**
 * Runs a cheat on the local player, as if typed into the console.
 * @param CheatName The cheat command name.
 * @param Args Arguments as a single space-separated string. Empty for none.
 */
```

## C++ specifics

### Structure

- Derive from `UToolsetDefinition` (`ToolsetRegistry/ToolsetDefinition.h`).
- One toolset class per `.h` / `.cpp`.
- AI-callable tools are **static** methods marked `UFUNCTION(meta = (AICallable))`;
  the doc comment becomes the tool description.
- Private helpers are static methods without the `AICallable` meta.

```cpp
/**
 * Snapshot of a MyThing's current state, returned by GetThingInfo.
 */
USTRUCT(BlueprintType)
struct FMyThingInfo
{
    GENERATED_BODY()

    /** How thing-like this thing is. */
    UPROPERTY(meta=(ClampMin="0.0", ClampMax="1.0")) float Thinginess;

    /** Things that belong to this thing. */
    UPROPERTY() TArray<UMyThing*> SubThings;
};

/**
 * Manages MyThings in the current level. Covers the full lifecycle of these objects:
 * querying by name, reading their state, and performing operations on them.
 */
UCLASS(BlueprintType, MinimalAPI)
class UMyToolset : public UToolsetDefinition
{
    GENERATED_BODY()

public:
    /**
     * Returns all things whose name matches the given pattern.
     * @param NamePattern Substring to match against thing names.
     * @return Matching things, or an empty array if none are found.
     */
    UFUNCTION(meta = (AICallable), Category = "MyToolset")
    static TArray<UMyThing*> FindThings(const FString& NamePattern);

    /**
     * Returns detailed info about the given thing.
     * @param Thing The thing to read state from.
     * @return The thing's current state.
     */
    UFUNCTION(meta = (AICallable), Category = "MyToolset")
    static FMyThingInfo GetThingInfo(UMyThing* Thing);

    /**
     * Performs the primary operation on the given thing.
     * @param Thing The thing to perform the operation on.
     */
    UFUNCTION(meta = (AICallable), Category = "MyToolset")
    static void DoTheThing(UMyThing* Thing);
};
```

### Async tool calls

Most tools are synchronous: they run on the game thread and return directly. Use async
for long operations (a screenshot, waiting on an editor state change). Async tools
return a subclass of `UToolCallAsyncResult`; many exist already — check before making
a new one.

```cpp
/**
 * Renders an image of the given thing.
 * @param Thing The thing to capture.
 * @return An image of the thing.
 */
UFUNCTION(meta = (AICallable), Category = "MyToolset")
static UToolCallAsyncResultImage* CaptureThingImage(UMyThing* Thing);
```

Unlike synchronous tools, success and failure both travel through the result object:
`SetValue()` on success, `SetError()` on failure.

```cpp
UToolCallAsyncResultImage* UMyToolset::CaptureThingImage(UMyThing* Thing)
{
    UToolCallAsyncResultImage* Result = NewObject<UToolCallAsyncResultImage>();

    if (!IsRenderingEnabled())
    {
        Result->SetError(TEXT("Rendering is not enabled."));
        return Result;
    }

    // Initiate the capture; call Result->SetValue(image) on completion.
    return Result;
}
```

Read existing toolsets for real async examples before writing one.

### Registration

Toolsets can be registered and unregistered at any time; module startup/shutdown is
the common place:

```cpp
class FMyToolsetModule : public IModuleInterface
{
    void StartupModule()
    {
        UToolsetRegistry::RegisterToolsetClass(UMyToolset::StaticClass());
    }

    void ShutdownModule()
    {
        UToolsetRegistry::UnregisterToolsetClass(UMyToolset::StaticClass());
    }
};
```

Follow the pattern of nearby toolsets in the same plugin.

### Custom type-to-JSON converters

The registry converts all Unreal types to and from JSON; you rarely think about it.
Converters exist to give a type a cleaner, more agent-friendly schema. **Advanced —
use reactively, when there is a clear need.** Built-in examples:

- `FToolsetColorConverter` — unifies `FColor` and `FLinearColor` into one color form.
- `FToolsetReferenceConverter` — `UObject*` / `UClass*` properties become typed soft
  path objects instead of raw strings.
- `FToolsetTransformConverter` — `FTransform` location, rotation and scale as optional
  fields.

For a new one, subclass `FToolsetJsonConverter` (`ToolsetRegistry/ToolsetJsonConverter.h`)
and register it alongside the toolset. Read an existing converter in the
`ToolsetRegistry` plugin source first — the interface has several moving parts.

### Error handling

When a tool can't do its work (invalid input, missing asset, unmet precondition),
raise a script error and return a null or default value immediately:

```cpp
TArray<UMyThing*> UMyToolset::FindThings(const FString& NamePattern)
{
    if (NamePattern.IsEmpty())
    {
        UKismetSystemLibrary::RaiseScriptError(
            EScriptExceptionType::Error,
            TEXT("NamePattern must not be empty."));
        return {};
    }
}
```

### Tests

Compile first. From a running editor, `LiveCodingToolset.CompileLiveCoding` blocks
until done and surfaces the compiler diagnostics; fix every error before testing.

Every tool needs coverage of the success path **and every error path**: at least one
test that the tool does what it says, and a separate test per condition that raises.
Use `BEGIN_DEFINE_SPEC` / `END_DEFINE_SPEC`; read existing tests under
`<ENGINE>/Engine/Plugins/Experimental/Toolsets` for reference, and place tests near
the toolset following the plugin's convention.

**[adapted]** Name a project-owned toolset's spec under the project's test filter —
`<TEST_FILTER>.Toolsets.<ToolsetName>` — so the project's normal automation run picks
it up. Upstream uses `AI.<ToolsetName>`, the convention for Epic's own engine
toolsets; a project spec named that way is skipped by a `<TEST_FILTER>.` run. Wrap the
file in `#if WITH_DEV_AUTOMATION_TESTS`, and make sure it compiles inside a module the
editor target builds — a test file outside any module is never compiled.

```cpp
#if WITH_DEV_AUTOMATION_TESTS

BEGIN_DEFINE_SPEC(
    FMyToolsetSpec,
    "<TEST_FILTER>.Toolsets.MyToolset",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ProductFilter)
END_DEFINE_SPEC(FMyToolsetSpec)

void FMyToolsetSpec::Define()
{
    Describe("FindThings", [this]()
    {
        It("returns matching things", [this]()
        {
            TArray<UMyThing*> Results = UMyToolset::FindThings(TEXT("expected_name"));
            TestFalse(TEXT("Result is not empty"), Results.IsEmpty());
        });

        It("returns an empty array when no things match", [this]()
        {
            TArray<UMyThing*> Results = UMyToolset::FindThings(TEXT("nonexistent"));
            TestTrue(TEXT("Result is empty"), Results.IsEmpty());
        });

        It("raises when the name pattern is empty", [this]()
        {
            AddExpectedError(TEXT("NamePattern must not be empty"));
            UMyToolset::FindThings(TEXT(""));
        });
    });
}

#endif
```

## Python specifics

### Structure

- Decorate the class with `@unreal.uclass()` and inherit from `unreal.ToolsetDefinition`.
- One toolset class per `.py` file.
- AI-callable tools use `@toolset_registry.tool_call` then `@staticmethod`; the
  docstring becomes the tool description.
- Private helpers are `@staticmethod` with a `_`-prefixed name, at the end of the class.
- **Type annotations are mandatory on every parameter and return** — schema generation
  depends on them entirely.
- **Use standard Python annotations** (`list[str]`, `dict[str, str]`), not Unreal
  equivalents like `unreal.Array[str]`; the decorator converts them.

```python
@unreal.uclass()
class MyToolset(unreal.ToolsetDefinition):
    """Manages MyThings in the current level. Covers the full lifecycle of these objects:
    querying by name, reading their state, and performing operations on them."""

    @toolset_registry.tool_call
    @staticmethod
    def find_things(name_pattern: str) -> list[MyThing]:
        """Returns all things whose name matches the given pattern.

        Args:
            name_pattern: Substring to match against thing names.

        Returns:
            Matching things, or an empty list if none are found.
        """
        ...

    @toolset_registry.tool_call
    @staticmethod
    def get_thing_info(thing: MyThing) -> MyThingInfo:
        """Returns detailed info about the given thing.

        Args:
            thing: The thing to read state from.

        Returns:
            The thing's current state.
        """
        ...

    @toolset_registry.tool_call
    @staticmethod
    def do_the_thing(thing: MyThing) -> None:
        """Performs the primary operation on the given thing.

        Args:
            thing: The thing to perform the operation on.
        """
        ...
```

### Registration

Registration is never automatic. Add the class to the plugin's registration list and
call `unreal.ToolsetRegistry.register_toolset_class` during initialization, typically
in `__init__.py` or `init_unreal.py` next to the plugin's other toolsets:

```python
def register_toolsets():
    unreal.ToolsetRegistry.register_toolset_class(MyToolset)

def unregister_toolsets():
    unreal.ToolsetRegistry.unregister_toolset_class(MyToolset)
```

Find the equivalent functions in the plugin you're working in and add to them.
**[adapted]** Plugins built on `toolset_registry.registration.Registration([...])`
(this skill's §3b) use that wrapper instead — follow whichever form the plugin
already uses.

### Error handling

When a tool can't do its work, raise directly:

```python
@toolset_registry.tool_call
@staticmethod
def find_things(name_pattern: str) -> list[MyThing]:
    """Returns things whose name matches the given pattern."""
    if not name_pattern:
        raise ValueError("name_pattern must not be empty.")
```

### Tests

Same coverage rule as C++. Read existing tests under
`<ENGINE>/Engine/Plugins/Experimental/Toolsets`. Extend `ToolCallTestCase` and use
`assertToolRaisesRuntimeError` for error paths:

```python
class MyToolsetTestCase(ToolCallTestCase):
    """Test MyToolset toolset."""

    def test_find_things_returns_matches(self):
        """Returns matching things when they exist."""
        results = MyToolset.find_things("expected_name")
        self.assertGreater(len(results), 0)

    def test_find_things_returns_empty_for_no_match(self):
        """Returns an empty list when no things match the pattern."""
        results = MyToolset.find_things("nonexistent")
        self.assertEqual(results, [])

    def test_find_things_raises_on_empty_pattern(self):
        """Raises when name_pattern is empty."""
        with self.assertToolRaisesRuntimeError():
            MyToolset.find_things("")
```

Reload the plugin's package before re-running — the editor won't pick up edits
otherwise. Enable Remote Execution (*Edit → Project Settings → Plugins → Python →
Enable Remote Execution*), then run the engine's reload script with a Python 3 outside
the editor. **[adapted]** On Windows use the `py` launcher (`python` can be the
Microsoft Store stub):

```bash
py -X utf8 "<ENGINE>/Engine/Plugins/Experimental/ToolsetRegistry/Content/Python/toolset_registry/tests/reload_remote.py" <your_plugin>
```

Then `ModelContextProtocol.RefreshTools` so the server re-registers the reloaded
toolset.

## Testing your work

Work in a tight loop: write, compile if needed, run the tests, read the failures, fix,
repeat until everything passes.

### Live editor (preferred)

Fastest: changes compile or hot-reload without a restart and results come back
immediately. Works for C++ and Python tests. Through MCP:

1. `AutomationTestToolset` → `DiscoverTests`. **Required before any other test tool** —
   skipping it gives empty results.
2. `ListTests` filtered to your toolset to confirm discovery.
3. `RunTests` with the full test paths.
4. Poll `GetTestStatus`, then `GetTestResults` for per-test errors and warnings.

After reloading Python tests, call `DiscoverTests` with `force_rediscover=true` so
added or removed tests are picked up.

### Command line (no running editor)

Launches a headless editor, runs the tests and exits — slower (~30 s startup) but
needs no running editor; right for CI. **[adapted]** Name the editor by its full path
and the project by an absolute path (UE 5.7 does not find a relative `.uproject`), and
read the log, not the exit code — a failing test and a filter that matched nothing
both exit non-zero:

```bash
"<ENGINE>/Engine/Binaries/Win64/UnrealEditor-Cmd.exe" "<PROJECT>/<UPROJECT>" -ExecCmds="Automation RunTests <TEST_FILTER>.Toolsets.MyToolset; Quit" -unattended -nullrhi -stdout -FullStdOutLogOutput
```

## Reviewing your work

Once the code is written and the tests pass, read the whole toolset before declaring it
done:

- **Duplicated boilerplate** across tools that could share a helper.
- **Incomplete test coverage** — a raise path added late with no test; a success case
  that checks one scenario.
- **Duplicate functionality** with this toolset or another.
- **API inconsistency** — parameter names or types that break the toolset's conventions.
- **Documentation gaps** — a vague parameter; a class docstring that can't stand alone.
- **Documentation that restates the code** — the more common failure. Re-read each
  comment and cut any line inferable from the signature.

Fix what you find before handing off.
