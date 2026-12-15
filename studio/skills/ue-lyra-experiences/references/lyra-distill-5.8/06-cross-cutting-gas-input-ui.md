# 06 · Cross-cutting: GAS, Enhanced Input, CommonUI/UIExtension, messages / 横切系统

> UE **5.8.4** Lyra. Cards: `cards/E-cross-cutting.yaml`. This page is the **hook map** — how each system is reached
> from an Experience or GFP. The depth lives in the owning skill; follow the link instead of duplicating it here.

| System | Entry from an Experience / GFP | Rendezvous event | Owning skill · agent |
|---|---|---|---|
| **GAS** | `PawnData.AbilitySets` (granted in `ALyraPlayerState::SetPawnData` to the PS-owned ASC); `GameFeatureAction_AddAbilities` per actor class, authority only | `"LyraAbilitiesReady"` / `NAME_ExtensionAdded` | `ue-gameplay-abilities` · `ue-gas-specialist` |
| **Gameplay cues** | `GameFeatureAction_AddGameplayCuePath` (applied at Registering by the policy observer) | GFP Registering | `ue-gameplay-abilities` · `ue-gas-specialist` |
| **Enhanced Input** | `PawnData.InputConfig` (Hero); `GameFeatureAction_AddInputContextMapping` (PC), `GameFeatureAction_AddInputBinding` (Pawn) | `"BindInputsNow"` from `ULyraHeroComponent` | `ue-lyra-input` · `unreal-specialist` |
| **CommonUI layers** | `GameFeatureAction_AddWidgets` Layout entries → `UCommonUIExtensions::PushContentToLayer_ForPlayer(LayerID)` | `NAME_GameActorReady` from `ALyraHUD::BeginPlay` | `ue-lyra-ui` · `ue-umg-specialist` |
| **UIExtension slots** | `GameFeatureAction_AddWidgets` Widget entries → `RegisterExtensionAsWidgetForContext(SlotID, LocalPlayer)` | same | `ue-lyra-ui` · `ue-umg-specialist` |
| **Camera** | `PawnData.DefaultCameraMode`; GFP camera modes (TopDownArena's `LyraCameraMode_TopDownArenaCamera`) | Hero binds `DetermineCameraModeDelegate` at DataInitialized | `ue-lyra-experiences` `references/camera.md` |
| **Messages** | `UGameplayMessageSubsystem::BroadcastMessage(ChannelTag, Struct)` / `RegisterListener(Channel, Cb, EGameplayMessageMatch)` — e.g. ShooterCore accolades → HUD | channel tags | `ue-lyra-experiences` `references/gameplay-messages.md` |

Code: `LY/GameFeatures/GameFeatureAction_AddAbilities.cpp:142-175`, `…AddInputContextMapping.cpp:31-110`,
`…AddWidget.cpp:132-162`, `LY/Character/LyraHeroComponent.cpp:300-301`, `LY/UI/LyraHUD.cpp:25-37`,
`LY/Player/LyraPlayerState.cpp:28,211`, `Plugins/GameplayMessageRouter/.../GameplayMessageSubsystem.h:117-132`
(`LY/` = `Samples/Games/Lyra/Source/LyraGame/`).

## Why the events exist

Each GFP action must work whether it activates **before** the target actor exists (it then reacts to
`NAME_ExtensionAdded`/`ReceiverAdded` when the actor registers) or **after** (the extension handler is called for
existing receivers at once). The game-specific events (`BindInputsNow`, `LyraAbilitiesReady`, `GameActorReady`) mark
"this actor is now ready for *this kind* of extension", so an action never injects into a half-initialized actor.
