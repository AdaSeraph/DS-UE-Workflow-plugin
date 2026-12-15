# 02 · The GameFeatures plugin and its state machine / 插件与状态机

> UE **5.8.4** source (`AdaSeraph/UnrealEngine5.8@f45729c`). Paths below are relative to that repo;
> `GF/` = `Engine/Plugins/Runtime/GameFeatures/Source/GameFeatures/`. Cards: `cards/B-gamefeatures-plugin.yaml`.

## 1. What makes a plugin a GFP

**Location, not a key.** `UGameFeaturesSubsystemSettings::IsValidGameFeaturePlugin` (`GF/Private/GameFeaturesSubsystemSettings.cpp:23`)
accepts a `.uplugin` under `<Project>/Plugins/GameFeatures/` (and its platform/restricted extension dirs) or under
`<AdditionalPluginDirectory>/GameFeatures/`. There is **no plugin-level `"Type": "GameFeature"`** — `Type` exists only
inside `Modules` entries (`B.uplugin.no-type-key`, conflict `B.uplugin.type-gamefeature-myth`).

### Descriptor keys the subsystem reads

| Key | Meaning (5.8.4) | Code |
|---|---|---|
| `BuiltInInitialFeatureState` | `Installed` \| `Registered` \| `Loaded` \| `Active` — how far startup drives it. Unknown string → error log, Active | `GF/Private/GameFeaturesSubsystem.cpp:5044` |
| `BuiltInAutoRegister` / `BuiltInAutoLoad` / `BuiltInAutoActivate` | Legacy booleans, read only when the key above is absent; all default **true** → Active | same, :5079-5100 |
| `ExplicitlyLoaded` | Plugin manager skips it at startup; the GFP's `Mounting` mounts it, `Unmounting` can unmount it | `GF/Private/GameFeaturePluginStateMachine.cpp:2705-2763` |
| `Plugins` | Dependencies, driven to the needed state in `WaitingForDependencies` / `ActivatingDependencies` | :3008, :4052 |

Lyra's GFPs (ShooterCore, ShooterMaps, TopDownArena…) use `"ExplicitlyLoaded": true` +
`"BuiltInInitialFeatureState": "Registered"` — the Experience activates them (`Samples/Games/Lyra/Plugins/GameFeatures/ShooterCore/ShooterCore.uplugin`).
`ExplicitlyLoaded` is recommended, not mandatory (conflict `B.uplugin.explicitly-loaded-mandatory-myth`).

## 2. UGameFeatureData

`Actions` (instanced `UGameFeatureAction`s) + `PrimaryAssetTypesToScan` (`GF/Public/GameFeatureData.h:120-124`).

**Lookup during Registering** (`GameFeaturePluginStateMachine.cpp:3483-3590`):
1. ini override — `Game.ini [GameFeatureData] <Plugin>_Override=` or `<Plugin>/Config/Settings.ini [GameFeatureData] Override=`
2. `/<Plugin>/GameFeatureData.GameFeatureData` (preferred)
3. `/<Plugin>/<Plugin>.<Plugin>` (backup — the "same name as plugin" convention)
4. no content → transient GameFeatureData

So "must be named like the plugin" (InsideUE5 5.0, BoilTask, CSDN, Epic's setup page) is the *fallback*, not a rule
(conflict `B.gfd.same-name-myth`).

**Asset Manager.** On Registering, `AddGameFeatureToAssetManager` adds the GFD's scan rules with directories rebased onto
the plugin mount root (`FixPluginPackagePath`, `GameFeaturesSubsystem.cpp:3076`). The project itself must scan the
`GameFeatureData` primary asset type (Lyra `Config/DefaultGame.ini:64`).

## 3. State machine

`EGameFeaturePluginState` comes from the X-macro `GAME_FEATURE_PLUGIN_STATE_LIST` (`GF/Public/GameFeatureTypes.h:17-54`).
Resting (destination) states: **Terminal, UnknownStatus, StatusKnown, Uninstalled, Installed, Registered, Loaded, Active**.
Callers target `EGameFeatureTargetState { Installed, Registered, Loaded, Active }` (`GameFeaturesSubsystem.h:242`).

```mermaid
stateDiagram-v2
  direction LR
  [*] --> UnknownStatus: Uninitialized
  UnknownStatus --> CheckingStatus --> StatusKnown
  StatusKnown --> Downloading
  Downloading --> Installed: file: completes at once
  Installed --> Mounting --> WaitingForDependencies
  WaitingForDependencies --> AssetDependencyStreaming: EnableAssetStreaming
  WaitingForDependencies --> Registering
  AssetDependencyStreaming --> Registering
  Registering --> Registered
  Registered --> Loading --> Loaded
  Loaded --> ActivatingDependencies --> Activating --> Active
  Active --> DeactivatingDependencies --> Deactivating --> Loaded
  Loaded --> Unloading --> Registered
  Registered --> Unregistering --> AssetDependencyStreamOut --> Unmounting --> Installed
  Installed --> Releasing --> StatusKnown
  StatusKnown --> Uninstalling --> Uninstalled --> Terminal
```

Transitions read from each state's `UpdateState` (`GameFeaturePluginStateMachine.cpp` 1358-4170). Every error state
(`ErrorMounting`, `ErrorRegistering`, `ErrorLoading`, `ErrorActivatingDependencies`…) retries forward or backs out.
`AssetDependencyStreaming` only appears when cvar `GameFeaturePlugin.EnableAssetStreaming` is on.

**What happens where**

| State | Work | Action callback |
|---|---|---|
| Downloading | `installbundle:` fetch via `IInstallBundleManager`; `file:` marks itself downloaded in `BeginState` | — |
| Mounting | mount an explicitly-loaded plugin (and its pak), pre/post-mount observer pausers | — |
| WaitingForDependencies | drive dependency GFPs to Registered+ | — |
| Registering | load GameFeatureData, add asset-manager scan rules, observers' `OnGameFeatureRegistering` | `OnGameFeatureRegistering` |
| Loading | preload `Policy.GetPreloadAssetListForGameFeature` with `GetPreloadBundleStateForPlugin` bundles | `OnGameFeatureLoading` |
| ActivatingDependencies | activate dependency GFPs | — |
| Activating | register with game systems | `OnGameFeatureActivating(Context)`, then `OnGameFeatureActivated` |
| Deactivating | pausable | `OnGameFeatureDeactivating(Context)` |

### vs older material
InsideUE5 part 4 (UE 5.0.0) has no `ActivatingDependencies`/`DeactivatingDependencies` and no asset streaming states;
its four resting states are still right (conflict `B.sm.ue50-chain-myth`). The studio's pre-2026-11 chain
"Uninitialized → Terminal → UnknownStatus" was wrong — Terminal is the end (conflict `B.sm.studio-chain-myth`).

## 4. UGameFeaturesSubsystem

Engine subsystem — **GFP state outlives PIE sessions** (`B.subsystem.engine-subsystem`).

```cpp
UGameFeaturesSubsystem& GFS = UGameFeaturesSubsystem::Get();
FString URL;
if (GFS.GetPluginURLByName(TEXT("ShooterCore"), URL))            // or GetPluginURL_FileProtocol(DescriptorPath)
{
    GFS.LoadAndActivateGameFeaturePlugin(URL,
        FGameFeaturePluginLoadComplete::CreateUObject(this, &ThisClass::OnLoaded)); // const UE::GameFeatures::FResult&
}
GFS.ChangeGameFeatureTargetState(URL, EGameFeatureTargetState::Registered, FGameFeaturePluginChangeStateComplete());
GFS.DeactivateGameFeaturePlugin(URL);
GFS.UnloadGameFeaturePlugin(URL, /*bKeepRegistered*/ false);
EGameFeaturePluginState S = GFS.GetPluginState(URL);
```
Also `LoadGameFeaturePlugin` (to Loaded), `ReleaseGameFeaturePlugin`, `UninstallGameFeaturePlugin`,
`TerminateGameFeaturePlugin`, batch `TConstArrayView<FString>` overloads (`GameFeaturesSubsystem.h:546-734`).

**Observers.** Implement `IGameFeatureStateChangeObserver` and `AddObserver(Obj[, EObserverPluginStateUpdateMode])`.
5.8.4 hooks: CheckingStatus, Terminating, Predownloading, Downloading, Releasing, PreMounting, PostMounting, Registering,
Unregistering, Loading, Unloading, Activating, Activated, Deactivating, PauseChange, batch start/complete
(`GF/Public/GameFeatureStateChangeObserver.h`).

## 5. Project policy

`[/Script/GameFeatures.GameFeaturesSubsystemSettings] GameFeaturesManagerClassName=` picks a
`UGameFeaturesProjectPolicies` subclass (Lyra: `ULyraGameFeaturePolicy` : `UDefaultGameFeaturesProjectPolicies`,
`Config/DefaultGame.ini:52`). Overrides: `InitGameFeatureManager` (load built-ins, add observers),
`IsPluginAllowed`, `GetGameFeatureLoadingMode(bClient, bServer)`, `GetPreloadAssetListForGameFeature`,
`GetPreloadBundleStateForGameFeature`. The settings also hold `EnabledPlugins` / `DisabledPlugins`.
Put the policy in an always-loaded module, never in a GFP (`B.policy.class`).

## 6. Debugging

`ListGameFeaturePlugins [-activeonly] [-csv]`, `LoadGameFeaturePlugin <Name|URL>`, `DeactivateGameFeaturePlugin`,
`UnloadGameFeaturePlugin`, `UnloadAndKeepRegisteredGameFeaturePlugin`, `ReleaseGameFeaturePlugin`,
`CancelGameFeaturePlugin`, `TerminateGameFeaturePlugin`, `EnableDebugGameFeatureState` (break on change),
`GameFeaturePlugin.PrintLoadStats`, `ListGameFeatureStateHandles`; log `LogGameFeatures`
(`GameFeaturesSubsystem.cpp:580-700`, `B.debug.console`).
