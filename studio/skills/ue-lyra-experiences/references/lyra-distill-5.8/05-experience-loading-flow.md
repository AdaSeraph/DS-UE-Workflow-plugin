# 05 · Experience loading flow / Experience 加载流程

> UE **5.8.4** Lyra (`AdaSeraph/UnrealEngine5.8@f45729c`, `Samples/Games/Lyra/`). `LY/` = `Samples/Games/Lyra/Source/LyraGame/`.
> Cards: `cards/D-experience.yaml`. Engine side (plugin states, actions): `ue-game-features` references 02–04.

## The assets

| Asset | Fields (5.8.4) | Code |
|---|---|---|
| `ULyraExperienceDefinition` | `GameFeaturesToEnable` (plugin names), `DefaultPawnData`, `Actions`, `ActionSets` | `LY/GameModes/LyraExperienceDefinition.h` |
| `ULyraExperienceActionSet` | `Actions`, `GameFeaturesToEnable` | `LY/GameModes/LyraExperienceActionSet.h` |
| `ULyraPawnData` | `PawnClass`, `AbilitySets`, `TagRelationshipMapping`, `InputConfig`, `DefaultCameraMode` | `LY/Character/LyraPawnData.h` |
| `ULyraUserFacingExperienceDefinition` | `MapID`, `ExperienceID`, `ExtraArgs`, tile text/icon, `LoadingScreenWidget`, `bIsDefaultExperience`, `bShowInFrontEnd`, `bRecordReplay`, `MaxPlayerCount` | `LY/GameModes/LyraUserFacingExperienceDefinition.h` |
| `ALyraWorldSettings` | `DefaultGameplayExperience` (`TSoftClassPtr`), `ForceStandaloneNetMode` | `LY/GameModes/LyraWorldSettings.h` |

Experiences are Blueprint classes (`bHasBlueprintClasses=True`, scanned from `/Game/System/Experiences`,
`Config/DefaultGame.ini:65`) — subclass the native class **once**; `IsDataValid` rejects BP-of-BP (`D.def.bp-depth`).

## Selection — `ALyraGameMode::HandleMatchAssignmentIfNotExpectingOne` (`LY/GameModes/LyraGameMode.cpp:88-164`)

`InitGame` schedules it for the next tick. First valid wins:

1. URL option `?Experience=<Name>`
2. `ULyraDeveloperSettings::ExperienceOverride` — **PIE only**
3. command line `-Experience=<Type:Name or Name>`
4. `ALyraWorldSettings::GetDefaultGameplayExperience()`
5. (id not found in AssetManager → discarded, error "falling back to the default")
6. `TryDedicatedServerLogin()` — a dedicated server starts hosting and returns
7. hard-coded `LyraExperienceDefinition:B_LyraDefaultExperience`

The code comment lists "Matchmaking assignment" first; 5.8.4 has no code for it (`D.select.precedence`).
Result is logged: `Identified experience X (Source: OptionsString|DeveloperSettings|CommandLine|WorldSettings|Default)`.

## Load — `ULyraExperienceManagerComponent` (GameState component)

```mermaid
sequenceDiagram
  participant GM as ALyraGameMode (server)
  participant EMC as ExperienceManagerComponent
  participant AM as ULyraAssetManager
  participant GFS as UGameFeaturesSubsystem
  participant Sys as Listeners
  GM->>EMC: SetCurrentExperience(Id)  (CurrentExperience replicates)
  Note over EMC: clients: OnRep_CurrentExperience → same path
  EMC->>AM: ChangeBundleStateForPrimaryAssets(experience + action sets, {Equipped, Client?, Server?})
  AM-->>EMC: OnExperienceLoadComplete  [Loading]
  loop each name in GameFeaturesToEnable (experience + action sets)
    EMC->>GFS: GetPluginURLByName → LoadAndActivateGameFeaturePlugin  [LoadingGameFeatures]
  end
  GFS-->>EMC: last OnGameFeaturePluginLoadComplete → OnExperienceFullLoadCompleted
  Note over EMC: optional lyra.chaos.ExperienceDelayLoad delay [LoadingChaosTestingDelay]
  EMC->>EMC: experience Actions: Registering, Loading, Activating(Context bound to this world) [ExecutingActions]
  EMC->>Sys: OnExperienceLoaded_HighPriority → OnExperienceLoaded → _LowPriority  [Loaded]
  Sys->>GM: OnExperienceLoaded → spawn players
```
Code: `LY/GameModes/LyraExperienceManagerComponent.cpp:56-355` (`D.load.sequence`, `D.load.experience-actions-direct`).

- Client bundles load when not a dedicated server, server bundles when not a client; the editor loads both.
- Delegates are **cleared after broadcast**; `CallOrRegister_OnExperienceLoaded[_HighPriority|_LowPriority]` calls at
  once if already loaded. Blueprint: `UAsyncAction_ExperienceReady` (fires on the next tick). Use HighPriority for
  things players need before spawning (team creation).
- `ALyraGameMode` refuses to start players until `IsExperienceLoaded()` (`D.load.spawn-gate`).

## Teardown — `EndPlay`

For each plugin URL it activated, `ULyraExperienceManager::RequestToDeactivatePlugin` (editor: per-PIE ref-count reaches 0;
game: always) → `DeactivateGameFeaturePlugin`. Then experience actions get `OnGameFeatureDeactivating` with pausers →
`Deactivating` → `Unloaded` (`D.teardown.refcount`). Not done yet (TODOs): FILO order, diffing plugin sets between experiences.

## Pawn initialization after spawn

PawnData flows GameMode → PlayerState (`SetPawnData` grants `AbilitySets`, sends `"LyraAbilitiesReady"`) →
`ULyraPawnExtensionComponent` (replicated `PawnData`). Then the InitState chain (`D.initstate.lyra-rules`):

| Step | PawnExtension ("PawnExtension") | Hero ("Hero") |
|---|---|---|
| → Spawned | on a pawn | on a pawn |
| Spawned → DataAvailable | PawnData set; controller present if authority or locally controlled | LyraPlayerState; controller paired with PS (non sim-proxy); local human: InputComponent + LocalPlayer |
| DataAvailable → DataInitialized | **all** features ≥ DataAvailable | PawnExtension ≥ DataInitialized → `InitializeAbilitySystem(PS ASC, PS)`, `InitializePlayerInput`, bind camera mode |
| DataInitialized → GameplayReady | always | always |

Hero sends `"BindInputsNow"` to the PC and pawn once input is initialized — the rendezvous for the GFP input actions.
