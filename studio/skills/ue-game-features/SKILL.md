---
name: ue-game-features
description: 'Lyra architecture (★ layer 1): Game Feature plugins and modular gameplay — how every feature ships. Triggers on GameFeatureAction, GameFeatureData, GameFrameworkComponentManager, init state, modular pawn/controller/state components, Lyra-style modular architecture. 中文触发：GameFeature/模块化玩法/插件化功能/初始化状态。'
user-invocable: true
metadata:
  upstream-license: MIT (Copyright (c) 2025 quodsoler, quodsoler/unreal-engine-skills) for references/quodsoler-5.8*/
  provenance: 'references/quodsoler-5.8/ from quodsoler/unreal-engine-skills 2.0.0 @ f3742d7, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md. references/lyra-distill-5.8/, cards/, evals/ distilled 2026-11-03 against UE 5.8.4 source (AdaSeraph/UnrealEngine5.8 @ f45729c) — record: docs/engine-reference/unreal/lyra-gamefeatures-distill.md'
  version: 1.2.0
  argument-hint: '[game feature or modular component question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-game-features/SKILL.md
---

> **DSH invocation:** `/ue-game-features [game feature or modular component question]`

# UE Game Features and Modular Gameplay

> **Verified against UE 5.8.4 source** (`AdaSeraph/UnrealEngine5.8@f45729c`, 2026-11-03). Every rule below has a card in
> `cards/` with its source path. Applies up to the project's pin (`project.yaml engine.version`); for an older pin read
> `references/lyra-distill-5.8/08-pitfalls-and-version-diff.md` § C first. 本文按 5.8.4 源码核验，卡片附源码路径。

A Game Feature plugin (GFP) is a plugin that can be registered, loaded, activated and deactivated at runtime. Its
`UGameFeatureData` lists **Actions** that inject components, abilities, input and UI into **receiver** actors through the
`UGameFrameworkComponentManager`; the injected components order their startup with **InitState**. In Lyra an
**Experience** decides which GFPs a match activates.

## Activation / 何时用

- **Mandatory（Lyra 架构，★ 第 1 层）** —— 新增一块功能或玩法模式时：一律做成 GameFeature 插件，用 Action 注入组件、能力、输入与 UI
- Trigger —— Game Feature 插件、`UGameFeatureAction`、组件注入、receiver、init state、插件状态机、project policy
- Trigger —— 想让某块玩法可独立开关/热插拔；GFP 不激活、组件没注入、初始化顺序乱
- Trigger —— 要 quodsoler 上游的 5.8 全文或「Deprecated — do not use」替换表 → `references/quodsoler-5.8/overview.md`（上游自述，UNVERIFIED）

**不适用**：Lyra Experience / PawnData / Hero 初始化链的具体用法 → `ue-lyra-experiences`；普通插件与 Build.cs → `ue-module-build-system`。
Lyra 项目里新功能 / 新模式一律以 GameFeature 插件交付，不往主模块里堆。

## Context Check

Read the project context（工程自带的 `<STUDIO>/STUDIO.md` / `AGENTS.md` 及其引用链；没有就现场从 `<UPROJECT>` 与 `Source/*/*.Build.cs` 解析，不阻塞）. Determine:
- the engine pin, and whether `GameFeatures` + `ModularGameplay` are enabled
- the policy class (`DefaultGame.ini` `GameFeaturesManagerClassName`) and whether the AssetManager scans `GameFeatureData`
- which actors are receivers (Modular* bases or explicit `AddReceiver`) and which InitState tags are registered
- existing `UGameFeatureAction` subclasses (core module) and GFPs under `Plugins/GameFeatures/`

---

## Mental model / 心智模型

```
Experience (Lyra)            GameFeaturesToEnable ─┐          Actions (run by the experience itself)
                                                   ▼
UGameFeaturesSubsystem ── state machine per GFP: Installed → Registered → Loaded → Active
   (engine subsystem)          Registering: load GameFeatureData, add asset scan rules
                               Activating : each Action->OnGameFeatureActivating(Context)
                                                   ▼
UGameFeatureAction(s) ── AddComponentRequest / AddExtensionHandler (RAII handles)
                                                   ▼
UGameFrameworkComponentManager (game-instance subsystem) ── receivers: AddReceiver / NAME_GameActorReady
                                                   ▼
Injected components ── IGameFrameworkInitStateInterface: Spawned → DataAvailable → DataInitialized → GameplayReady
```

## 1. The plugin (B) — `references/lyra-distill-5.8/02-…`

- **A GFP is defined by location**: `.uplugin` under `Plugins/GameFeatures/` (or `<AdditionalPluginDir>/GameFeatures/`).
  There is **no** `"Type": "GameFeature"` key (`B.uplugin.no-type-key`).
- `.uplugin` keys read: `BuiltInInitialFeatureState` = `Installed|Registered|Loaded|Active` (unknown → Active; absent →
  legacy `BuiltInAutoRegister/Load/Activate`, all default true → **Active**); `ExplicitlyLoaded: true` lets the GFP mount
  and unmount itself (recommended, not required).
- **GameFeatureData lookup**: ini override → `/<Plugin>/GameFeatureData` → `/<Plugin>/<Plugin>`. Its
  `PrimaryAssetTypesToScan` are rebased onto the plugin root at Registering. The project must scan `GameFeatureData`.

**State machine (5.8.4)** — resting states Terminal, UnknownStatus, StatusKnown, Uninstalled, Installed, Registered, Loaded,
Active; callers target `EGameFeatureTargetState {Installed, Registered, Loaded, Active}`.

```
→  StatusKnown → Downloading → Installed → Mounting → WaitingForDependencies → [AssetDependencyStreaming] → Registering
   → Registered → Loading → Loaded → ActivatingDependencies → Activating → Active
←  Active → DeactivatingDependencies → Deactivating → Loaded → Unloading → Registered → Unregistering
   → AssetDependencyStreamOut → Unmounting → Installed → Releasing → StatusKnown → Uninstalling → Uninstalled → Terminal
```

Action callbacks: Registering → `OnGameFeatureRegistering`; Loading → `OnGameFeatureLoading`; Activating →
`OnGameFeatureActivating(Context)` + `OnGameFeatureActivated`; Deactivating → `OnGameFeatureDeactivating(Context)` (pausable).

```cpp
UGameFeaturesSubsystem& GFS = UGameFeaturesSubsystem::Get();         // engine subsystem: survives PIE
FString URL;
if (GFS.GetPluginURLByName(TEXT("MyFeature"), URL))                   // or GetPluginURL_FileProtocol(DescriptorPath)
    GFS.LoadAndActivateGameFeaturePlugin(URL, FGameFeaturePluginLoadComplete::CreateUObject(this, &ThisClass::OnLoaded));
GFS.ChangeGameFeatureTargetState(URL, EGameFeatureTargetState::Registered, FGameFeaturePluginChangeStateComplete());
GFS.DeactivateGameFeaturePlugin(URL);  GFS.UnloadGameFeaturePlugin(URL, /*bKeepRegistered*/ false);
EGameFeaturePluginState S = GFS.GetPluginState(URL);
GFS.AddObserver(MyObserver);                                           // implements IGameFeatureStateChangeObserver
```

**Project policy**: `[/Script/GameFeatures.GameFeaturesSubsystemSettings] GameFeaturesManagerClassName=` → a
`UGameFeaturesProjectPolicies` subclass (Lyra: `ULyraGameFeaturePolicy`) overriding `InitGameFeatureManager`,
`IsPluginAllowed`, `GetGameFeatureLoadingMode`, `GetPreloadAssetListForGameFeature`. Lives in the core module.

## 2. Actions (B) — `references/lyra-distill-5.8/03-…`

| Want to… | Action / class | Notes |
|---|---|---|
| add a component to actors of a class | `UGameFeatureAction_AddComponents` (**final**) | entry: ActorClass, ComponentClass, bClient/bServerComponent, AdditionFlags |
| add cheats | `…_AddCheats` | non-Shipping |
| add data registries / sources | `…_DataRegistry`, `…_DataRegistrySource` | |
| add World Partition content | `…_AddWorldPartitionContent` (EDL), `…_AddWPContent` (content bundle) | |
| Iris filter / actor factory / chunk override | `UIrisFilterGameFeatureAction`, `…_AddActorFactory`, `…_AddChunkOverride` | 5.8.4 |
| grant abilities, IMC, input binds, widgets (Lyra) | `AddAbilities`, `AddInputContextMapping`, `AddInputBinding`, `AddWidgets` | `UGameFeatureAction_WorldActionBase` → `AddToWorld` |
| add gameplay cue paths (Lyra) | `AddGameplayCuePath` | data only — applied at **Registering** by the policy observer |
| something else | your own `UGameFeatureAction` / `…_WorldActionBase` subclass in the **core module** | per-context state, symmetric teardown |

```cpp
void UMyAction::OnGameFeatureDeactivating(FGameFeatureDeactivatingContext& Context)
{
    FSimpleDelegate Done = Context.PauseDeactivationUntilComplete(TEXT("UMyAction"));
    StartAsyncCleanup([Done]() { Done.ExecuteIfBound(); });           // call Done on EVERY path, or it hangs
}
```

## 3. ModularGameplay (C) — `references/lyra-distill-5.8/04-…`

- `UGameFrameworkComponentManager` is a **`UGameInstanceSubsystem`**.
- Receivers: `AddGameFrameworkComponentReceiver(this)` in `PreInitializeComponents`, `RemoveGameFrameworkComponentReceiver`
  in `EndPlay`, send `NAME_GameActorReady` in `BeginPlay` — what `AModularCharacter/Pawn/PlayerController/PlayerState/
  GameState(Base)/GameMode(Base)/AIController` (Lyra's ModularGameplayActors plugin) do. The receiver registry is
  editor-only; at runtime requests hit every live actor of the class, so a missing receiver fails only for **later** spawns.
- `AddComponentRequest` / `AddExtensionHandler` return `TSharedPtr<FComponentRequestHandle>` — keep it; dropping it removes
  the request. Flags `AddUnique`, `AddIfNotChild`, `UseAutoGeneratedName`.
- Events: `NAME_ReceiverAdded/Removed`, `NAME_ExtensionAdded/Removed`, `NAME_GameActorReady`, plus game ones via
  `SendGameFrameworkComponentExtensionEvent` (Lyra: `"BindInputsNow"`, `"LyraAbilitiesReady"`).

**InitState**: register the tag ladder once (`RegisterInitState(Tag, false, Previous)` — Lyra in `ULyraGameInstance::Init`),
then each component implements `IGameFrameworkInitStateInterface`:

```cpp
void UMyComp::OnRegister()  { Super::OnRegister(); RegisterInitStateFeature(); }        // early, like Lyra
void UMyComp::BeginPlay()   { Super::BeginPlay();
    BindOnActorInitStateChanged(NAME_None, FGameplayTag(), false);                      // or a specific feature name
    ensure(TryToChangeInitState(TAG_InitState_Spawned)); CheckDefaultInitialization(); }
void UMyComp::CheckDefaultInitialization() { ContinueInitStateChain({Spawned, DataAvailable, DataInitialized, GameplayReady}); }
bool UMyComp::CanChangeInitState(UGameFrameworkComponentManager* M, FGameplayTag Cur, FGameplayTag Want) const; // preconditions
void UMyComp::HandleChangeInitState(UGameFrameworkComponentManager* M, FGameplayTag Cur, FGameplayTag Want);   // the work
void UMyComp::OnActorInitStateChanged(const FActorInitStateChangedParams& P) { CheckDefaultInitialization(); }
void UMyComp::EndPlay(const EEndPlayReason::Type R) { UnregisterInitStateFeature(); Super::EndPlay(R); }
```
Manager queries: `HasFeatureReachedInitState`, `HaveAllFeaturesReachedInitState`, `RegisterAndCallForActorInitState`.

## 4. Debugging / 调试

| Command / log | Shows |
|---|---|
| `ListGameFeaturePlugins [-activeonly] [-csv]` | every GFP and its state |
| `LoadGameFeaturePlugin` · `DeactivateGameFeaturePlugin` · `UnloadGameFeaturePlugin` · `TerminateGameFeaturePlugin <Name\|URL>` | drive one plugin |
| `EnableDebugGameFeatureState` | break into the debugger on state change |
| `GameFeaturePlugin.PrintLoadStats`, `ListGameFeatureStateHandles` | load timings, state handles |
| `ModularGameplay.DumpGameFrameworkComponentManagers` (non-Shipping) | requests, instanced components, editor-only receivers — not init states |
| `LogGameFeatures`; `LogModularGameplay` **Verbose** | plugin transitions; `TryToChangeInitState: Cannot transition …` |

## 5. Red lines / 红线

1. Never edit the core (Lyra's `LyraGame`, or the project's base classes) to add a feature — ship it as a GFP plus actions.
2. The core never references GFP classes or assets; dependencies point from the GFP to the core.
3. No cross-component setup in `BeginPlay`; no reading Experience data in `BeginPlay` — InitState / `OnExperienceLoaded`.
4. Every action's activate/deactivate is symmetric and per-context; every request handle is stored.
5. Policy and custom action classes live in an always-loaded module, never only inside a GFP.
6. `"Type": "GameFeature"`, "GameFeatureData must be named like the plugin", "ExplicitlyLoaded is mandatory" are myths —
   see reference 08 before repeating a claim from an older article.

## Verification Checklist

- [ ] GFP lives under `Plugins/GameFeatures/<Name>/`; `BuiltInInitialFeatureState` set deliberately (Lyra: `Registered`)
- [ ] exactly one GameFeatureData at `/<Name>/GameFeatureData` or `/<Name>/<Name>`; project AssetManager scans `GameFeatureData`
- [ ] every target actor is a receiver (Modular* base or explicit Add/RemoveReceiver)
- [ ] each `UGameFeatureAction` activate/deactivate is symmetric, per world context, handles stored
- [ ] async deactivation resumes its `PauseDeactivationUntilComplete` delegate on every path
- [ ] InitState: `RegisterInitStateFeature` in `OnRegister`, preconditions in `CanChangeInitState`, no mutual waits
- [ ] the project still starts with the GFP deactivated (optionality is the point)
- [ ] anything taken from `references/quodsoler-5.8/` checked against the pinned engine (UNVERIFIED upstream text)

## References

| Read when | File |
|---|---|
| why the architecture exists, Lyra tradeoffs | `references/lyra-distill-5.8/01-design-motivation.md` |
| `.uplugin`, GameFeatureData, state machine, subsystem, policy, console | `references/lyra-distill-5.8/02-gamefeatures-plugin-and-statemachine.md` |
| built-in + Lyra actions, writing a custom action | `references/lyra-distill-5.8/03-gamefeature-actions.md` |
| component manager, receivers, InitState | `references/lyra-distill-5.8/04-modulargameplay-initstate.md` |
| misconceptions vs 5.8.4, traps, 5.0 → 5.8 diff | `references/lyra-distill-5.8/08-pitfalls-and-version-diff.md` |
| Experience loading, Lyra pawn init, how-to | `ue-lyra-experiences` references 05–07 |
| the atomic, source-cited facts | `cards/A-design-motivation.yaml`, `cards/B-gamefeatures-plugin.yaml`, `cards/C-modulargameplay.yaml` |
| self-test questions | `evals/qa.jsonl` |
| generic templates (non-Lyra projects) | `references/game-feature-patterns.md`, `references/experience-system.md` |
| upstream full text (UNVERIFIED) | `references/quodsoler-5.8/` |

## Related Skills

- `ue-lyra-experiences` — Experience / PawnData / Hero init chain (the Lyra driver of this skill)
- `ue-gameplay-abilities`, `ue-lyra-input`, `ue-lyra-ui` — what AddAbilities / AddInput* / AddWidgets feed
- `ue-gameplay-framework`, `ue-actor-component-architecture` — GameMode/GameState/Pawn lifecycle, components
- `ue-data-assets-tables` — primary assets, Asset Manager scanning
- `ue-module-build-system` — plugin and module layout, Build.cs
- `lyra-bootstrap` — writes the receiver actors, InitState ladder and Lyra actions into a blank project
