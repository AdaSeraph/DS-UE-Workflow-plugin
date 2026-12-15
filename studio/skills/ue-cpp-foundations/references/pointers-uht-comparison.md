# Pointers, ownership and the UHT pipeline — comparison tables / 指针、所有权与 UHT 对照表

> **Provenance.** Written for this template 2026-11-02. Organised after the comparison tables in
> `MrRobinOfficial/Guide-UnrealEngine` @ `5c22dc5` (2025-06-15; README badge says MIT but the repo ships no
> LICENSE file, so nothing is copied — facts restated and **corrected**, see §5), with UHT details from
> `tumourlove/monolith` 0.24 (MIT; its UHT-artefact reader) and the local references. Record:
> `<STUDIO>/engine-reference/unreal/ue-knowledge-distillation-merge.md`.
>
> **Engine: checked against UE 5.8.4** (`AdaSeraph/UnrealEngine5.8` @ `f45729c`, 2026-11-02): the UHT location,
> its "Unknown specifier" error and metadata handling (`EpicGames.UHT/Parsers/UhtSpecifierParser.cs`), the
> `Blueprintable` / `NotBlueprintable` / `MinimalAPI` mapping (`UhtDefaultSpecifiers.cs`, `UhtClassSpecifiers.cs`),
> `WITH_METADATA` (`Misc/CoreMiscDefines.h`), the `ESPMode::ThreadSafe` default (`Templates/SharedPointerFwd.h`),
> `TStrongObjectPtr`, the soft-pointer `IsNull` / `IsPending` / `LoadSynchronous` API, sparse delegates, and the GC
> interval (`UnrealEngine.cpp`, `BaseEngine.ini`). Still from reading, not testing: `TObjectPtr`'s cooked-build
> behaviour and garbage-reference clearing — confirm those for your pin.
> Specifier spelling: `benui-specifiers/README.md` in this folder. Delegates: `delegate-patterns.md`.

## 1. What UHT does to a header / UHT 流水线

| Stage | What happens | Consequence for you |
|---|---|---|
| UBT runs UHT first | Since UE 5.1 UHT is C# inside UBT (`Programs/Shared/EpicGames.UHT`); before that, a separate C++ `UnrealHeaderTool` program | UHT errors appear before any compiler error — fix them first |
| Parse | Only **headers** of the module are scanned for `UCLASS`/`USTRUCT`/`UENUM`/`UINTERFACE`/`UPROPERTY`/`UFUNCTION`/`UDELEGATE`. It is a tokeniser, not a C++ compiler: macros are not expanded, templates and nested types cannot be reflected, only `WITH_EDITORONLY_DATA` / `WITH_EDITOR` style `#if` guards are understood around reflected members | A macro written in a `.cpp`, or a `UPROPERTY` behind a custom `#if`, is ignored or rejected |
| Generate | Per header `<Name>.generated.h`; per header `<Name>.gen.cpp` and per module `<Module>.init.gen.cpp`, under `Intermediate/Build/<Platform>/<Target>/<Config>/Inc/<Module>/UHT/` | Never edit them; delete `Intermediate/` only as a last resort |
| `GENERATED_BODY()` | Expands to a macro the `.generated.h` defines, keyed on the header's file id **and the line number** | `#include "X.generated.h"` must be the **last** include; moving the `GENERATED_BODY()` line needs a regenerate, which UBT does |
| Generated code | `StaticClass()` / `StaticStruct()`, the `Z_Construct_*` registration functions, property descriptors (offsets, flags, metadata), `exec<Func>` thunks for every `UFUNCTION`, declarations for RPC `_Implementation` / `_Validate` and `BlueprintNativeEvent` `_Implementation`, delegate signature functions | You write `Foo_Implementation`, never `Foo`, for RPCs and native events |
| Metadata | `meta=(...)` is stored as strings, **editor builds only** (`WITH_METADATA`); UHT accepts any key | Runtime code cannot read metadata in a shipping build; an invented key is silent (`<STUDIO>/tools/ue-specifiers/check_specifiers.py` catches it) |
| Stored flags ≠ written specifiers | What lands in the generated metadata is UHT's vocabulary: `Blueprintable` writes metadata `IsBlueprintBase=true` **and** `BlueprintType`; `NotBlueprintable` writes `IsBlueprintBase=false` and removes `BlueprintType`; `MinimalAPI` becomes the class flag `CLASS_MinimalAPI`, not metadata (UE 5.8.4 `UhtDefaultSpecifiers.cs`, `UhtClassSpecifiers.cs`; Monolith's UHT-artefact reader aliases them the same way) | Tools that inspect reflection must translate, not string-match |

## 2. Pointer and reference types / 指针选型

"Strong" = keeps the target alive across garbage collection. All `UObject` reference types only work as
GC references when the member is a `UPROPERTY` (or reported by `FGCObject::AddReferencedObjects`).

| Type | Target | Strong? | After the target is destroyed | Saved / replicated / BP | Use for |
|---|---|---|---|---|---|
| `UPROPERTY() TObjectPtr<T>` | `UObject` | Yes | Reflected references to an object explicitly destroyed (`Destroy`, `MarkAsGarbage`) are cleared by GC — test `IsValid(Ptr)`, which also catches "destroyed, not yet collected" | Yes / yes / yes | **Every `UObject` member** in UE5 (editor builds add access tracking and lazy load; cooked builds reduce it to a raw pointer) |
| `UPROPERTY() T*` | `UObject` | Yes | as above | yes | Legacy form; still valid. New members use `TObjectPtr` |
| `T*` not a `UPROPERTY` | `UObject` | **No** | Dangles — GC frees the target and nothing tells you | no | Function parameters, locals, returns only |
| `TWeakObjectPtr<T>` | `UObject` | No | `Get()` returns null, `IsValid()` false | Can be `UPROPERTY` (not BP-exposed, not saved as a reference) | Observers, caches, back-references that must not keep things alive |
| `TSoftObjectPtr<T>` | asset / object by path | No | Holds the path; `IsNull()` = no path set, `IsPending()` = path set but not loaded, `Get()` non-null only when loaded | Yes (path) / path / yes | Optional or large assets loaded on demand (`LoadSynchronous`, or `FStreamableManager::RequestAsyncLoad(Ptr.ToSoftObjectPath(), …)`) |
| `TSoftClassPtr<T>` | class by path | No | same as soft object | yes | Blueprint classes chosen in data but loaded later |
| `FSoftObjectPath` / `FSoftClassPath` | path, untyped | No | — | yes | What the soft pointers wrap; the currency of `FStreamableManager` and the Asset Manager. Prefer the typed pointers in members |
| `TSubclassOf<T>` | `UClass` derived from `T` | Yes (hard class ref) | — | yes | Class pickers that may load the class with the owner |
| `TScriptInterface<I>` | object implementing a `UINTERFACE` | Yes (holds the object) | as `TObjectPtr` | yes | Interface members exposed to BP |
| `TWeakInterfacePtr<I>` | same | No | null when gone | no | Weak interface references |
| `TStrongObjectPtr<T>` | `UObject`, held by **non-`UObject`** code | Yes (roots it) | — | no | Slate widgets, subsystems' plain-C++ helpers, async tasks that must keep a `UObject` alive. Alternative: derive from `FGCObject`. Not `AddToRoot()` as a habit |
| `TSharedPtr<T>` / `TSharedRef<T>` | plain C++ object | Yes (ref count) | — | no | Non-`UObject` shared ownership; `TSharedRef` is never null. Create with `MakeShared` (one allocation). UE5's default mode is thread-safe |
| `TWeakPtr<T>` | plain C++ object | No | `Pin()` returns empty | no | Breaking `TSharedPtr` cycles |
| `TUniquePtr<T>` | plain C++ object | Yes (sole owner) | — | no | Single-owner heap objects; `MakeUnique` |

Two rules the table encodes:

- **Never put a `UObject` in `TSharedPtr` / `TUniquePtr`** — two owners (ref count and GC), one crash.
- **"Valid" means three different things for soft pointers.** `IsValid()` on a soft pointer is false for an
  asset that exists on disk but is not loaded; checking it before `LoadSynchronous` (a pattern in the
  upstream guide) means the load never happens.

## 3. Delegates — the dimensions that decide

Patterns and code are in `delegate-patterns.md`; this is the decision grid.

| Kind | Listeners | Bind `UFUNCTION` | BP-assignable | Payload vars | Serializable | Notes |
|---|---|---|---|---|---|---|
| `DECLARE_DELEGATE*` / `TDelegate<Sig>` | 1 | `BindUFunction` | no | yes | no | Can return a value |
| `DECLARE_MULTICAST_DELEGATE*` / `TMulticastDelegate<Sig>` | N | `AddUFunction` | no | yes | no | No return value |
| `DECLARE_DYNAMIC_DELEGATE*` | 1 | only | as a function parameter | **no** | yes | Slower (by name); bind with `BindDynamic` |
| `DECLARE_DYNAMIC_MULTICAST_DELEGATE*` | N | only | `BlueprintAssignable` | **no** | yes | The usual BP event; `AddDynamic` target must be a `UFUNCTION` |
| `DECLARE_DYNAMIC_MULTICAST_SPARSE_DELEGATE*` | N | only | yes | no | yes | Same API, no per-instance storage until bound — for events on many instances |
| `DECLARE_EVENT*` | N | — | no | yes | no | Multicast whose `Broadcast` only the owner class can call; discouraged in new code |

Binding lifetime: `BindUObject`/`AddUObject` and `BindSP`/`AddSP` hold a weak reference (safe to fire
after the target dies — `ExecuteIfBound` skips it); `BindRaw`/`AddRaw` and plain `BindLambda` capturing
`this` do not — firing after the target is freed is a **dangling-pointer crash**, not a leak. Prefer
`BindWeakLambda(Object, …)` for lambdas that touch a `UObject`.

## 4. Strings, in one line each

`FName` — case-insensitive interned identifier, cheap compare, for names and keys. `FString` — mutable
text for code and paths. `FText` — localisable player-facing text. `FStringView` — non-owning view for
parameters. `TStringBuilder<N>` — stack-buffered building without reallocations. Full table:
`SKILL.md` § String Types.

## 5. Upstream claims corrected / 原指南需要纠正的说法

The upstream guide marks several of these sections as "written in conjunction with ChatGPT"; these
statements were checked and **not** carried over:

| Upstream says | Correct statement |
|---|---|
| Check `SoftPtr.IsValid()`, then `LoadSynchronous()` | `IsValid()` is true only when already loaded; check `IsNull()` (no path) and load when `IsPending()` |
| "Don't use `FSoftObjectPath` / `FSoftObjectPtr`, internal" | `FSoftObjectPath` is public API and what `FStreamableManager` takes; `FSoftObjectPtr` is the untyped base, rarely needed directly |
| Without `UPROPERTY()` a `UObject*` member "causes a memory leak" | It causes the opposite: GC does not see the reference, frees the object, and the pointer dangles |
| A raw-bound delegate left bound "causes a memory leak" | Firing it after the target is freed is a use-after-free crash |
| `BindDynamic(this, &F, 100, true, …)` binds payload values | Dynamic delegates take no payload; only non-dynamic `Bind*`/`Add*` do |
| Multicast delegates cannot bind a `UFUNCTION` | `AddUFunction` does; only dynamic multicast is *restricted* to `UFUNCTION`s |
| Reflection's generated headers make compilation efficient | UHT adds a code-generation step; touching a reflected header regenerates and recompiles its dependents |
| GC runs "every 30–60 seconds" | The periodic interval is a setting (`gc.TimeBetweenPurgingPendingKillObjects`, 60 s in code, overridden to **61.1 s** by `BaseEngine.ini` in UE 5.8.4), and GC also runs on demand: level transitions, `GEngine->ForceGarbageCollection`, low memory |
