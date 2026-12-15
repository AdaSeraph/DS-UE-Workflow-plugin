# 03 · GameFeature Actions / 动作

> UE **5.8.4** (`AdaSeraph/UnrealEngine5.8@f45729c`). `GF/` = `Engine/Plugins/Runtime/GameFeatures/Source/GameFeatures/`,
> `LY/` = `Samples/Games/Lyra/Source/LyraGame/`. Cards: `B.actions.*`, `B.sm.action-callbacks`, `E.*`.

## Base class

`UGameFeatureAction` — `UCLASS(MinimalAPI, DefaultToInstanced, EditInlineNew, Abstract)` (`GF/Public/GameFeatureAction.h:15`).

```cpp
virtual void OnGameFeatureRegistering();   virtual void OnGameFeatureUnregistering();
virtual void OnGameFeatureLoading();       virtual void OnGameFeatureUnloading();
virtual void OnGameFeatureActivating(FGameFeatureActivatingContext& Context); // primary; forwards to legacy no-arg
virtual void OnGameFeatureActivated();
virtual void OnGameFeatureDeactivating(FGameFeatureDeactivatingContext& Context);
bool IsGameFeaturePluginRegistered(bool bCheckForRegistering = false) const;
bool IsGameFeaturePluginActive(bool bCheckForActivating = false) const;
```
Async teardown: `FSimpleDelegate Done = Context.PauseDeactivationUntilComplete(TEXT("MyAction"));` and execute `Done`
on every path, or the plugin sits in Deactivating (`B.sm.async-deactivation`).

## Engine actions (5.8.4)

| Action (display name) | Class | Notes |
|---|---|---|
| Add Components | `UGameFeatureAction_AddComponents` **final** | entries `ActorClass`, `ComponentClass`, `bClientComponent`, `bServerComponent` (both default true), `AdditionFlags` |
| Add Cheats | `UGameFeatureAction_AddCheats` final | cheat manager extensions; not in Shipping |
| Add Data Registry | `UGameFeatureAction_DataRegistry` | register registries |
| Add Data Registry Source | `UGameFeatureAction_DataRegistrySource` | add DataTables to an existing registry (by registry name) |
| Add World Partition Content | `UGameFeatureAction_AddWorldPartitionContent` | External Data Layer content |
| Add World Partition Content (Content Bundle) | `UGameFeatureAction_AddWPContent` | older content-bundle path |
| Add Actor Factory | `UGameFeatureAction_AddActorFactory` final | editor actor factories |
| Add Chunk Override | `UGameFeatureAction_AddChunkOverride` final | cook chunk assignment |
| Create Iris Network Filter | `UIrisFilterGameFeatureAction` | Iris replication filter |
| (abstract) | `UGameFeatureAction_AudioActionBase` | base for audio actions |

AddComponents adds a request per entry only for worlds whose net mode matches
`(server && bServerComponent) || (client && bClientComponent)` (`GF/Private/GameFeatureAction_AddComponents.cpp:160-175`).
Because it is `final`, customize by writing a new action, not by subclassing it.

## Lyra actions

All but AddGameplayCuePath derive `UGameFeatureAction_WorldActionBase` (`LY/GameFeatures/GameFeatureAction_WorldActionBase.cpp`):
on activating it calls `AddToWorld(WorldContext, ChangeContext)` for every existing world context that the change
context applies to, and hooks `FWorldDelegates::OnStartGameInstance` for later ones. Override `AddToWorld`.

| Action | Target actor & event | Does | Owner skill |
|---|---|---|---|
| Add Abilities | per `ActorClass`; `NAME_ExtensionAdded` or `"LyraAbilitiesReady"`; **authority only** | grants abilities / attribute sets / `ULyraAbilitySet`s, removes on `ExtensionRemoved`/`ReceiverRemoved` | `ue-gameplay-abilities` |
| Add Input Mapping | PlayerController; `"BindInputsNow"` / `ExtensionAdded` | IMC to EnhancedInput subsystem; registers with user settings at Registering | `ue-lyra-input` |
| Add Input Binds | Pawn; `"BindInputsNow"` | `ULyraInputConfig` → HeroComponent ability-tag bindings | `ue-lyra-input` |
| Add Widgets | `ALyraHUD`; `ExtensionAdded` / `NAME_GameActorReady` | layouts → `PushContentToLayer_ForPlayer(LayerID)`; widgets → `RegisterExtensionAsWidgetForContext(SlotID)` | `ue-lyra-ui` |
| Add Gameplay Cue Path | — (data only) | read by policy observer `ULyraGameFeature_AddGameplayCuePaths` at **Registering** | `ue-gameplay-abilities` |
| Splitscreen Config | world's game viewport | `bDisableSplitscreen` → `SetForceDisableSplitscreen(true)` while active | `ue-lyra-ui` |

The Add Gameplay Cue Path action has no behaviour of its own: Lyra's policy observer finds it in each
GameFeatureData during `OnGameFeatureRegistering` and adds the paths to `ULyraGameplayCueManager`
(`LY/GameFeatures/LyraGameFeaturePolicy.cpp:91-110`, `B.actions.gameplaycuepath-is-data`).

## Where actions run

- **In a GFP's GameFeatureData** → by that plugin's state machine (Registering/Loading/Activating…).
- **In a Lyra Experience or ActionSet** → by `ULyraExperienceManagerComponent` directly, all three phases back to
  back with a world-bound context (`D.load.experience-actions-direct`). Same classes, different driver.

## Writing a custom action

```cpp
UCLASS(meta = (DisplayName = "Add My Thing"))
class UGameFeatureAction_AddMyThing final : public UGameFeatureAction_WorldActionBase   // Lyra-style
{
    GENERATED_BODY()
public:
    virtual void OnGameFeatureActivating(FGameFeatureActivatingContext& Context) override;   // reset per-context data, then Super
    virtual void OnGameFeatureDeactivating(FGameFeatureDeactivatingContext& Context) override; // drop handles for THIS context
private:
    virtual void AddToWorld(const FWorldContext& WorldContext, const FGameFeatureStateChangeContext& ChangeContext) override;
    TMap<FGameFeatureStateChangeContext, TArray<TSharedPtr<FComponentRequestHandle>>> ContextHandles;
};
```
Rules (`B.actions.custom`): keep per-context state (PIE runs several worlds); make activate/deactivate symmetric;
hold `FComponentRequestHandle`s — dropping them is the cleanup; the class must live in a module loaded **before**
the GFP's GameFeatureData (core module or an always-on plugin), never only inside the GFP that uses it
(InsideUE5 part 6).
