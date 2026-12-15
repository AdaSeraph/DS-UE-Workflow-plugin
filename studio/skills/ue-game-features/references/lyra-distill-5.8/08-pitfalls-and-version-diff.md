# 08 · Pitfalls, common misconceptions, version diff / 常见误解与版本差异

> Collects every `confidence: conflict` card (a published or in-studio claim that UE **5.8.4** source contradicts)
> plus the traps that cost the most time. Source: `AdaSeraph/UnrealEngine5.8@f45729c`.
> Shared by `ue-game-features` and `ue-lyra-experiences`.

## A. Misconceptions — claim vs 5.8.4

| # | Claim (who said it) | What 5.8.4 does | Card |
|---|---|---|---|
| 1 | `.uplugin` needs `"Type": "GameFeature"` (studio skill ≤ 864b227, some guides) | No such key. A GFP is a plugin under `Plugins/GameFeatures/` (or `<AdditionalPluginDir>/GameFeatures/`) | `B.uplugin.type-gamefeature-myth` |
| 2 | GameFeatureData **must** be named like the plugin (InsideUE5 5.0, BoilTask, CSDN, Epic setup page) | Lookup: ini override → `/<Plugin>/GameFeatureData` → `/<Plugin>/<Plugin>`. Same-name is the fallback | `B.gfd.same-name-myth` |
| 3 | `ExplicitlyLoaded: true` is mandatory (studio checklist) | Recommended — it makes the plugin unmountable; Mounting handles both | `B.uplugin.explicitly-loaded-mandatory-myth` |
| 4 | Loaded → Activating → Active (InsideUE5 part 4, 5.0) | Loaded → **ActivatingDependencies** → Activating → Active; mirror on the way down; optional AssetDependencyStreaming around Registering | `B.sm.ue50-chain-myth` |
| 5 | Lifecycle "Uninitialized → Terminal → UnknownStatus …" (studio skill ≤ 864b227) | Terminal is the last state before the machine is destroyed | `B.sm.studio-chain-myth` |
| 6 | Experience teardown leaks enabled plugins (studio skill, from a header TODO) | EndPlay deactivates ref-counted plugins; the TODO is stale. Missing: FILO order, diffing between experiences | `D.teardown.leak-todo-myth` |

## B. Traps (all verified)

1. **Plugin outside `Plugins/GameFeatures/`** → not a GFP; nothing errors, nothing loads (`B.uplugin.no-type-key`).
2. **No `BuiltInInitialFeatureState` and no legacy keys** → the GFP goes to **Active at startup**, before any Experience asks
   (`B.uplugin.builtin-initial-state`). Lyra uses `Registered`.
3. **Project AssetManager does not scan `GameFeatureData`** → GFD and the experiences it declares never resolve
   (`B.gfd.fields`; Lyra `Config/DefaultGame.ini:64`).
4. **Missing `AddReceiver`** → works for actors alive at activation in a packaged build, fails for later spawns; only the
   editor ensures (`C.gfcm.receiver-editor-only-check`).
5. **Dropped `FComponentRequestHandle`** → components removed immediately (`C.gfcm.request-handle-raii`).
6. **Cross-component setup in `BeginPlay`** → order differs on server, owning client and sim proxies; use InitState
   (`C.initstate.register-early`). Never read Experience data in BeginPlay — use `CallOrRegister_OnExperienceLoaded`
   (`D.load.delegates`).
7. **`RegisterInitStateFeature` never called** → the component is invisible to `HaveAllFeaturesReachedInitState` and to
   peers waiting on its feature name.
8. **Engine subsystem in PIE** → GFP state survives Stop/Play; world actions must be per-context
   (`B.subsystem.engine-subsystem`). Lyra ref-counts plugin activations per PIE (`D.teardown.refcount`).
9. **`PauseDeactivationUntilComplete` never resumed** → stuck in Deactivating forever (`B.sm.async-deactivation`).
10. **Custom action / policy class defined inside the GFP** → not loaded when needed; put it in the core module
    (`B.actions.custom`, `B.policy.class`).
11. **Subclassing `UGameFeatureAction_AddComponents`** → it is `final` in 5.8.4; write your own action.
12. **Expecting AddGameplayCuePath to apply on activation** → Lyra applies it at Registering through the policy observer
    (`B.actions.gameplaycuepath-is-data`).
13. **Typo in `GameFeaturesToEnable`** → `ensureMsgf` and the plugin is skipped; the experience still reports Loaded
    (`D.load.sequence`).
14. **Second-level Blueprint experience** → `IsDataValid` error; compose with ActionSets (`D.def.bp-depth`).
15. **New GameFeatureData not taking effect** → Epic: restart the editor once after creating it (T1 setup page).

## C. Version diff (what to re-check when the pin moves)

| Area | 5.0 (InsideUE5, 2022) | 5.8.4 |
|---|---|---|
| Activation states | Activating | ActivatingDependencies + Activating |
| Registration states | Mounting → WaitingForDependencies → Registering | + optional AssetDependencyStreaming / StreamOut (`GameFeaturePlugin.EnableAssetStreaming`) |
| GFD lookup | `/<Plugin>/<Plugin>` | ini override → `/<Plugin>/GameFeatureData` → `/<Plugin>/<Plugin>` |
| Engine actions | NOT SOURCED — no 5.0 source was read | AddComponents, AddCheats, DataRegistry, DataRegistrySource, AddWorldPartitionContent, AddWPContent, AddActorFactory, AddChunkOverride, Iris filter, AudioActionBase |
| Observer hooks | "the 4 methods" (Registering/Loading/Activating/Deactivating, InsideUE5 part 4) | + CheckingStatus, Terminating, (Pre)Downloading, Releasing, Pre/PostMounting, Unregistering, Unloading, Activated, PauseChange, batch |
| Lyra experience load | NOT SOURCED for 5.0 (unrealist, written for 5.1, names LoadingGameFeatures but not the full enum) | Unloaded, Loading, LoadingGameFeatures, LoadingChaosTestingDelay, ExecutingActions, Loaded, Deactivating |

Rows marked NOT SOURCED were not checked against that version's source — do not cite them as differences.

Anything here past the project's pin (`project.yaml engine.version`) does not exist in that engine. For another pin, re-run
the distillation's source check (`<STUDIO>/engine-reference/unreal/lyra-gamefeatures-distill.md` § 5) against that engine's source.
