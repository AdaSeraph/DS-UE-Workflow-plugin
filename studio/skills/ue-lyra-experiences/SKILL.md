---
name: ue-lyra-experiences
description: 'Lyra architecture (★ layer 1, every project) for new pawns, game modes and the modular init chain: Experiences, PawnData, InitState. Triggers on LyraExperienceDefinition, ExperienceManagerComponent, PawnExtensionComponent, HeroComponent, GameFeatureAction, pawn doesn''t spawn. 中文触发：Lyra 体验/模块化初始化/新建角色/玩法模式/Pawn 不生成。'
user-invocable: true
metadata:
  argument-hint: '[experience, game feature or init-state question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-lyra-experiences/SKILL.md
---

> **DSH invocation:** `/ue-lyra-experiences [experience, game feature or init-state question]`

# Lyra Experience & GameFeatures Architecture

> Facts in this skill were verified against the Lyra 5.8 source (file paths cited throughout); re-checked against **5.8.4** (`AdaSeraph/UnrealEngine5.8@f45729c`) on 2026-11-03. Trust them without re-deriving from source; open project files only to confirm project-local customizations or content assets. 本文结论已经过源码核验，无需重复验证。
> **Path base.** `Source/LyraGame/...` and `Plugins/...` paths are relative to the Lyra sample of the project's engine version: `<ENGINE>/Samples/Games/Lyra` in an engine source checkout (Launcher installs do not include it). A project without a `LyraGame` module carries the same classes under its own prefix. 路径相对引擎源码里的 `Samples/Games/Lyra`；没有 LyraGame 模块的项目用本项目前缀的同构类。


The core idea: **a map is nearly empty**; what defines a game session is an **Experience** (体验) — a `UPrimaryDataAsset` listing (a) GameFeature plugins to activate, (b) a default `PawnData`, (c) `UGameFeatureAction`s to run. The GameState's `ExperienceManagerComponent` loads it asynchronously, activates plugins, runs actions, then broadcasts "loaded". Only **after** that does the GameMode spawn pawns. Actors are modular shells (空壳); actions inject abilities/input/widgets/components at runtime via `UGameFrameworkComponentManager`.

This pattern is portable: any project using the GameFeatures + ModularGameplay plugins can adopt it. Lyra is the reference implementation.

## Activation / 何时用

- **Mandatory（Lyra 架构，★ 第 1 层）** —— 新建 Pawn / Character / Controller / PlayerState、新玩法模式或地图规则集时：一律按 Experience + PawnData + InitState 链落地
- Trigger —— 阅读或移植 Lyra 的 Experience / PawnData / InitState 体系
- Trigger —— 需要「按玩法模式装配一整套能力+输入+UI」的架构

**不适用**：无——Lyra 是每个项目的起点架构，没有 ADR 豁免。从 Lyra Starter Game 起步的项目**继承 / 扩展 Lyra 类**（数据资产、GameFeature Action、子类），不直接改 `LyraGame`；只带 Lyra 框架插件的项目**读模式、用本项目前缀写类**。


## Data flow (server authority)

```
Map → LyraWorldSettings.DefaultGameplayExperience (or URL ?Experience= / DevSettings / CmdLine)
   → LyraGameMode.HandleMatchAssignmentIfNotExpectingOne() picks FPrimaryAssetId
   → ExperienceManagerComponent.SetCurrentExperience(Id)   [replicated to clients]
   → async bundle load → LoadAndActivateGameFeaturePlugin(...) per plugin
   → run Actions (Registering → Loading → Activating)
   → OnExperienceLoaded_HighPriority → OnExperienceLoaded → _LowPriority
   → GameMode.OnExperienceLoaded → RestartPlayer → pawns spawn
   → PawnExtensionComponent + HeroComponent InitState chain → GameplayReady
```

## Key classes

| Class | File (Source/LyraGame/) | Role |
|---|---|---|
| `ULyraExperienceDefinition` | `GameModes/LyraExperienceDefinition.h` | The experience asset: `GameFeaturesToEnable` (plugin name strings), `DefaultPawnData`, `Actions` (Instanced), `ActionSets` |
| `ULyraExperienceActionSet` | `GameModes/LyraExperienceActionSet.h` | Reusable bundle of Actions + plugin deps; compose experiences from these instead of BP inheritance |
| `ULyraExperienceManagerComponent` | `GameModes/LyraExperienceManagerComponent.h` | GameStateComponent; load state machine, plugin activation, 3-priority loaded delegates; replicates `CurrentExperience` |
| `ULyraExperienceManager` | `GameModes/LyraExperienceManager.h` | EngineSubsystem; ref-counts plugin activation across PIE sessions |
| `ULyraUserFacingExperienceDefinition` | `GameModes/LyraUserFacingExperienceDefinition.h` | Front-end playlist tile: MapID + ExperienceID + ExtraArgs → session host request |
| `ALyraGameMode` | `GameModes/LyraGameMode.h` | Picks experience, delays pawn spawn, `GetPawnDataForController` |
| `ALyraGameState` | `GameModes/LyraGameState.h` | Owns ExperienceManagerComponent + a game-wide ASC |
| `ALyraWorldSettings` | `GameModes/LyraWorldSettings.h` | Per-map `DefaultGameplayExperience` |
| `UAsyncAction_ExperienceReady` | `GameModes/AsyncAction_ExperienceReady.h` | BP async node: fires when experience is loaded |
| `ULyraPawnData` | `Character/LyraPawnData.h` | PawnClass, AbilitySets, TagRelationshipMapping, InputConfig, DefaultCameraMode |
| `ULyraPawnExtensionComponent` | `Character/LyraPawnExtensionComponent.h` | Init-state coordinator (feature `PawnExtension`); holds PawnData + ASC pointer |
| `ULyraHeroComponent` | `Character/LyraHeroComponent.h` | Player input + camera (feature `Hero`); depends on PawnExtension |
| `ULyraAssetManager` | `System/LyraAssetManager.h` | Startup jobs, GameData cache, `GetDefaultPawnData`, sync-load helpers |
| `UGameFeatureAction_WorldActionBase` | `GameFeatures/GameFeatureAction_WorldActionBase.h` | Base for world-scoped actions; override `AddToWorld` |

## Experience selection & load sequence

Selection precedence in `HandleMatchAssignmentIfNotExpectingOne` (LyraGameMode.cpp): Matchmaking → URL option `?Experience=` → `ULyraDeveloperSettings::ExperienceOverride` (PIE only) → command line `-Experience=` → `LyraWorldSettings` → dedicated-server default → hard-coded `B_LyraDefaultExperience`.

Load state machine (`ELyraExperienceLoadState`): `Unloaded → Loading → LoadingGameFeatures → [LoadingChaosTestingDelay] → ExecutingActions → Loaded`, and `Deactivating → Unloaded` on teardown. The experience's own `Actions`/`ActionSets` are run by the manager itself (Registering → Loading → Activating back to back, context bound to this world) — not by a GFP state machine. Sequence diagram: `references/lyra-distill-5.8/05-experience-loading-flow.md`. Clients enter identically via `OnRep_CurrentExperience` — **both sides run the same load path**. Actions run on client AND server; each action guards its own authority requirements (e.g. ability granting is authority-only, widgets are client-only).

Three loaded-delegate tiers, broadcast in order: `_HighPriority` (things that must exist before players spawn, e.g. `LyraTeamCreationComponent`), normal (GameMode, PlayerState), `_LowPriority`. `CallOrRegister_OnExperienceLoaded*` fires immediately if already loaded. `AsyncAction_ExperienceReady` always delays at least one tick — never rely on synchronous readiness.

**Why pawn spawn is delayed**: `HandleStartingNewPlayer` only proceeds if `IsExperienceLoaded()`. PawnData (hence pawn class) and teams don't exist until the experience loads; spawning early would use the wrong class and miss GameFeature component injection.

## PawnData flow

1. `ALyraGameMode::GetPawnDataForController`: PlayerState's PawnData → experience's `DefaultPawnData` → `AssetManager.GetDefaultPawnData()` → null (blocks spawn).
2. On experience load, `ALyraPlayerState::OnExperienceLoaded` → `SetPawnData`: grants `PawnData->AbilitySets` to the PS-owned ASC and fires the `NAME_LyraAbilityReady` extension event (which `GameFeatureAction_AddAbilities` listens for).
3. `SpawnDefaultPawnAtTransform` pushes PawnData into the pawn's `PawnExtensionComponent` (replicated via `OnRep_PawnData`).
4. HeroComponent reads PawnData for input (`InputConfig`) and camera (`DefaultCameraMode`).

## InitState chain (初始化状态机)

Four tags: `InitState_Spawned → DataAvailable → DataInitialized → GameplayReady`. Driven by `IGameFrameworkInitStateInterface` + `UGameFrameworkComponentManager`.

- `ULyraPawnExtensionComponent` is the coordinator. `Spawned→DataAvailable` needs PawnData + controller; `DataAvailable→DataInitialized` waits until **all features** on the pawn reached DataAvailable (`HaveAllFeaturesReachedInitState`); then it's free to GameplayReady.
- `ULyraHeroComponent` additionally requires PlayerState, controller↔PS pairing, and (if locally controlled) InputComponent + LocalPlayer. At `DataInitialized` it does the real wiring: `InitializeAbilitySystem(PS->ASC, PS)`, `InitializePlayerInput`, binds camera mode delegate.
- Every component listens to `OnActorInitStateChanged` and re-runs `CheckDefaultInitialization` — the graph converges regardless of replication order.

**Why**: Pawn, PlayerState, Controller, InputComponent arrive in nondeterministic order across server/client/sim-proxy. Declarative preconditions + re-evaluation replaces fragile BeginPlay ordering, and lets GameFeature-injected components participate. 网络时序不可控，用声明式前置条件代替 BeginPlay 顺序依赖。

## GameFeatureActions

| Action | Adds what | Target & trigger |
|---|---|---|
| Add Abilities | Abilities, AttributeSets, `ULyraAbilitySet`s to an ASC | Per `ActorClass` (e.g. LyraPlayerState); on `ExtensionAdded` or `NAME_LyraAbilityReady`; authority-only |
| Add Input Mapping | `UInputMappingContext`s (+priority) to EnhancedInput subsystem; registers with user settings | APlayerController; on `NAME_BindInputsNow` / `ExtensionAdded` |
| Add Input Binds | `ULyraInputConfig`s → ability input tags via HeroComponent | APawn; on `NAME_BindInputsNow` |
| Add Widgets | Layout widgets to UI layers + widgets to UIExtension slots | ALyraHUD; on `NAME_GameActorReady` |
| Add Gameplay Cue Path | Content dirs to GameplayCueManager | Via `ULyraGameFeaturePolicy` observer on plugin Registering (not world-based) |
| Splitscreen Config | Force-disables splitscreen | WorldActionBase |
| Add Components (engine) | Any component to any actor class, client/server flags | Works because ModularGameplayActors call `AddGameFrameworkComponentReceiver` in PreInitializeComponents |

## Recipes

**Create a new Experience** (no C++): Blueprint-subclass `ULyraExperienceDefinition` once (deeper BP inheritance is blocked by `IsDataValid` — compose with ActionSets instead). Place under a scanned dir (`/Game/System/Experiences` or a GameFeature plugin with its own scan rules). Set `DefaultPawnData`, `GameFeaturesToEnable`, `Actions`/`ActionSets`. Point at it from `LyraWorldSettings`, a `LyraUserFacingExperienceDefinition` tile, or PIE `ExperienceOverride`.

**Create a GameFeature plugin**: Editor → Plugins → new Game Feature plugin under `Plugins/GameFeatures/<Name>/`. In `.uplugin`: `"ExplicitlyLoaded": true`, `"BuiltInInitialFeatureState": "Registered"`, list dependencies (GameplayAbilities, ModularGameplay, etc.). Content lives under the plugin's mount root `/<Name>/...`. Reference the plugin by name string in an experience's `GameFeaturesToEnable`.

**Add a component to all pawns per-experience**: use engine `GameFeatureAction_AddComponents` in the GameFeatureData: target class + component class + bClientComponent/bServerComponent.

**Wait for experience in gameplay code**: C++ `ExperienceComponent->CallOrRegister_OnExperienceLoaded(FOnLyraExperienceLoaded::FDelegate::CreateUObject(...))`; BP `AsyncAction_ExperienceReady`.

**Port the pattern to a non-Lyra project**: enable GameFeatures + ModularGameplay plugins, make actors modular (or call `AddGameFrameworkComponentReceiver` yourself), create an ExperienceDefinition-like primary asset + a GameState component that loads it, register the primary asset types with the AssetManager.

## Gotchas

- `AssetManagerClassName` must be set in DefaultEngine.ini (`LyraAssetManager` fatals otherwise); primary asset types (`LyraExperienceDefinition` etc.) must be registered in DefaultGame.ini with correct scan dirs — an experience outside a scanned dir won't resolve to an `FPrimaryAssetId`.
- Experiences inside a GameFeature plugin need the plugin's own asset manager scan rules.
- Teardown: `EndPlay` deactivates the plugins it activated once `ULyraExperienceManager::RequestToDeactivatePlugin` says so (editor: per-PIE ref-count hits 0; game: always). The file-header TODO "we 'leak' them enabled" is stale; what is really missing is FILO order and diffing plugin sets between experiences (card `D.teardown.leak-todo-myth`).
- Selection precedence comment lists "Matchmaking assignment" first, but 5.8.4 has no code path for it.
- `ULyraHeroComponent` is added in the **pawn Blueprint**, not C++ (`LyraCharacter` C++ creates PawnExtension/Health/Camera only). It logs an error if not on a Pawn.
- Ability input binding requires the pawn's input component class to be `ULyraInputComponent` (set via DefaultInput.ini).
- One PawnExtensionComponent per pawn (enforced in OnRegister); `SetPawnData` is authority-only and refuses overwrite.

- Gameplay content usually lives inside GameFeature plugins (`Plugins/GameFeatures/<Name>/Content/...`), NOT the base `Content/` folder. When looking for example assets (abilities, IMCs, experiences, widgets), always search plugin Content dirs too — concluding a feature "doesn't exist in this project" after only searching base Content/ is a classic mistake (ShooterCore/ShooterExplorer hold most gameplay examples).

## Verification Checklist

- [ ] 清楚 Experience 的加载是**服务端权威**、客户端等复制（时序问题多半源于此）
- [ ] InitState 链的各阶段依赖顺序明确，没有互等
- [ ] PawnData 的 AbilitySet 在 `SetPawnData` 时授予，不是散在角色类里
- [ ] `NAME_BindInputsNow` 这类 rendezvous 事件的双方都实现了
- [ ] GameFeatureAction 的激活/反激活对称
- [ ] 若只是借鉴模式：已明确记录**哪些抄了、哪些没抄**，避免半套 Lyra 架构


## Cross-system touchpoints

- **GAS** (see ue-gameplay-abilities): ASC on PlayerState; PawnData AbilitySets granted in `SetPawnData`; `PawnExtensionComponent::InitializeAbilitySystem` calls `InitAbilityActorInfo(PS, Pawn)` and applies TagRelationshipMapping.
- **Input** (see ue-lyra-input): `NAME_BindInputsNow` is the rendezvous event between HeroComponent init and GameFeature input actions.
- **UI** (see ue-lyra-ui): AddWidgets targets ALyraHUD; layers + UIExtension points.
- **Sessions** (see ue-common-user-online): `LyraUserFacingExperienceDefinition::CreateHostingRequest` smuggles the experience through `?Experience=` URL args.

## References

Distilled 2026-11-03 against UE 5.8.4 source (`AdaSeraph/UnrealEngine5.8@f45729c`; provenance record, studio-only: `<STUDIO>/engine-reference/unreal/lyra-gamefeatures-distill.md`):

- `references/lyra-distill-5.8/05-experience-loading-flow.md` — assets, selection precedence, load sequence (mermaid), teardown, pawn InitState table. Read when an experience/pawn does not come up as expected.
- `references/lyra-distill-5.8/06-cross-cutting-gas-input-ui.md` — hook map from Experience/GFP into GAS, input, UI, camera, messages, with owning skill and agent.
- `references/lyra-distill-5.8/07-howto-create-gfp-and-experience.md` — new GFP, new Experience, extending without editing LyraGame, debugging table, upgrading Lyra.
- `<STUDIO>/skills/ue-game-features/references/lyra-distill-5.8/08-pitfalls-and-version-diff.md` — misconceptions vs 5.8.4 and the 5.0 → 5.8 diff (shared).
- `cards/D-experience.yaml`, `cards/E-cross-cutting.yaml`, `cards/F-practice.yaml` — atomic facts with source paths; `evals/qa.jsonl` — self-test.

- `references/teams.md` — TeamSubsystem, team agents, TeamCreationComponent, display assets. Read when working with teams, team colors, or friendly fire.
- `references/camera.md` — CameraMode stack, ability-driven camera (ADS), `DetermineCameraMode`. Read when changing camera behavior. The engine parts a camera mode is built from (camera manager, spring arm, modifiers, shakes, the Gameplay Camera System) are `ue-gameplay-cameras`.
- `references/gameplay-messages.md` — GameplayMessageSubsystem pub/sub. Read when decoupling gameplay events from UI or between systems.
