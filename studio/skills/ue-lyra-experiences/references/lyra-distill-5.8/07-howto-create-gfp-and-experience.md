# 07 · How-to: a new GFP + Experience, extending without editing LyraGame, debugging, upgrading

> UE **5.8.4** Lyra. Cards: `cards/F-practice.yaml`. Sources: Epic tutorial *How to create a new Game Feature Plugin and
> Experience in Lyra* (T1), forum thread of the same name, x157 *Development Considerations* / *Upgrading Lyra Core*.
> In this studio, code still goes through `/dev-story` and `/ue-build`; this page is the pattern, not a bypass.

## 1. New Game Feature plugin

1. **Edit → Plugins → Add → Game Feature** (Content Only, or with C++ for a runtime module). Keep the default
   location `Plugins/GameFeatures/<Name>/` — the location is what makes it a GFP.
2. `.uplugin`:
   ```json
   "ExplicitlyLoaded": true,
   "BuiltInInitialFeatureState": "Registered",
   "Plugins": [ { "Name": "GameplayAbilities", "Enabled": true }, { "Name": "ModularGameplay", "Enabled": true } ]
   ```
   `Registered` lets the Experience decide activation (ShooterCore's descriptor is the model).
3. GameFeatureData at the plugin content root (`/<Name>/GameFeatureData` or `/<Name>/<Name>`). Add
   `PrimaryAssetTypesToScan` for `LyraExperienceDefinition` (and any other primary types) with plugin-relative
   directories — they are rebased onto the plugin root at Registering.
4. Restart the editor once after creating a new GameFeatureData (Epic setup page).
5. Check: `ListGameFeaturePlugins` shows it at `Registered`.

## 2. New Experience

1. Blueprint subclass of `ULyraExperienceDefinition` (one level) — inside the GFP's scanned folder or `/Game/System/Experiences`.
2. `DefaultPawnData` (a `ULyraPawnData` asset — copy one of ShooterCore's hero data assets), `GameFeaturesToEnable = ["<Name>"]`, `Actions`
   (AddAbilities / AddInputContextMapping / AddWidgets / AddComponents…) or reusable `ActionSets`.
3. Reach it: a map's `LyraWorldSettings.DefaultGameplayExperience`; a `ULyraUserFacingExperienceDefinition`
   (MapID + ExperienceID, `bShowInFrontEnd`) for the front-end tiles; `?Experience=` / `-Experience=`; or PIE
   `ExperienceOverride` in Lyra developer settings.
4. Check the log: `Identified experience …` then `EXPERIENCE: StartExperienceLoad` … `OnExperienceLoadComplete`.

## 3. Extending without editing LyraGame

| Want | Do | Not |
|---|---|---|
| New pawn behaviour | `AddComponents` onto `LyraCharacter` from your GFP; component waits on `PawnExtension` GameplayReady via InitState | edit `ALyraCharacter` |
| New abilities per mode | `AddAbilities` or an AbilitySet in PawnData | grant in the character class |
| New input | IMC via `AddInputContextMapping`, binds via `AddInputBinding` + `ULyraInputConfig` | edit `ULyraHeroComponent` |
| New HUD element | `AddWidgets` into a `UIExtension` slot or a UI layer | edit the core HUD layout widget |
| New action type | new `UGameFeatureAction_WorldActionBase` subclass in your **own core module** | put it in `LyraGame` or only inside the GFP |
| New experience rules | a `UGameStateComponent` from your GFP injected into `ALyraGameState` with `AddComponents` (same base class as core's `ULyraBotCreationComponent`) | subclass `ALyraGameMode` |

Example code to read: `Samples/Games/Lyra/Plugins/GameFeatures/ShooterCore/Source/ShooterCoreRuntime`,
`…/TopDownArena/Source/TopDownArenaRuntime`. On a blank C++ project the same classes carry the project prefix
(`/lyra-bootstrap`); the rule "do not edit the core, extend it" still holds.

## 4. Debugging

| Symptom | Look at |
|---|---|
| Experience not the one expected | log `Identified experience X (Source: Y)`; precedence in 05 |
| Plugin never activates | `ListGameFeaturePlugins`; name typo in `GameFeaturesToEnable` (ensure in log); plugin outside `Plugins/GameFeatures/` |
| Component missing on actor | `ModularGameplay.DumpGameFrameworkComponentManagers` (non-Shipping; lists requests, instanced components and — in the editor — receivers); receiver registered? net-mode flags on the entry? |
| Pawn stuck, no input/abilities | `log LogModularGameplay Verbose` → `TryToChangeInitState / ContinueInitStateChain: Cannot transition <feature> from X to Y`; Hero needs PS pairing + InputComponent |
| Works offline, breaks in MP | `lyra.chaos.ExperienceDelayLoad.MinSecs` / `RandomSecs` to randomize load timing |
| Toggling a feature | `LoadGameFeaturePlugin <Name>` / `DeactivateGameFeaturePlugin <Name>` |

Logs: `LogLyraExperience`, `LogGameFeatures`, `LogModularGameplay`.

## 5. Upgrading Lyra / the engine

Lyra's own files are upstream: keep project code outside them, then diff the new `Samples/Games/Lyra` against the old one
and merge (x157 describes doing this on a vendor branch — community workflow). Re-check every version-qualified claim
against the new engine's `Engine/Plugins/Runtime/GameFeatures` source; `ue-game-features` reference 08 § C lists what moved
between 5.0 and 5.8.4. In this studio the pin lives in `project.yaml engine.version`; `/learn-engine-api` re-reads APIs.
