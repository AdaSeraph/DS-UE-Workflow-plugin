---
name: ue-lyra-ui
description: 'Lyra architecture (★ layer 1, every project) for game UI: CommonUI and Lyra''s layered UI. Triggers on CommonActivatableWidget, PrimaryGameLayout, UI layers, UIExtension, HUD layout, indicators, loading screen, gamepad focus, settings screens. 中文触发：界面/菜单/HUD/指示器/设置界面/手柄焦点。'
user-invocable: true
metadata:
  argument-hint: '[widget, layer or HUD question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-lyra-ui/SKILL.md
---

> **DSH invocation:** `/ue-lyra-ui [widget, layer or HUD question]`

# Lyra UI Framework (CommonUI + Layers + UIExtension)

> Facts in this skill were verified against the Lyra 5.8 source (file paths cited throughout). Trust them without re-deriving from source; open project files only to confirm project-local customizations or content assets. 本文结论已经过源码核验，无需重复验证。
> **Path base.** `Source/LyraGame/...` and `Plugins/...` paths are relative to the Lyra sample of the project's engine version: `<ENGINE>/Samples/Games/Lyra` in an engine source checkout (Launcher installs do not include it). A project without a `LyraGame` module carries the same classes under its own prefix. 路径相对引擎源码里的 `Samples/Games/Lyra`；没有 LyraGame 模块的项目用本项目前缀的同构类。


A **stack-of-stacks** per local player:

```
UGameUIManagerSubsystem (GameInstance) → UGameUIPolicy → UPrimaryGameLayout (per LocalPlayer)
    → named layers (FGameplayTag → CommonActivatableWidgetStack)
        UI.Layer.Game      ← HUD layout
        UI.Layer.GameMenu  ← in-game menus
        UI.Layer.Menu      ← full-screen menus, escape menu
        UI.Layer.Modal     ← dialogs/confirmations
```

Layer tags in `Config/DefaultGameplayTags.ini`. The layout BP calls `RegisterLayer(tag, stack)` per container. Resolve the layout anywhere: `UPrimaryGameLayout::GetPrimaryGameLayout(PC)` or `UCommonLocalPlayer::GetRootUILayout()`.

**Input modes**: `ULyraActivatableWidget` (base of all Lyra screens) exposes `ELyraWidgetInputMode {Default, GameAndMenu, Game, Menu}` → CommonUI `FUIInputConfig` (Menu = mouse free/game blocked; Game = capture per `GameMouseCaptureMode`). The **top-most active widget across all layers** dictates the current input config. HUD uses Default; menus use Menu. 输入模式由栈顶激活控件决定。

## Activation / 何时用

- **Mandatory（Lyra 架构，★ 第 1 层）** —— 新建任何界面、菜单、HUD 元素时：一律 `CommonActivatableWidget` 推入 `PrimaryGameLayout` 层，HUD 走 UIExtension 点，不用 `AddToViewport`
- Trigger —— 阅读或移植 Lyra 的 HUD 分层、UIExtension 点、按玩法模式装配 UI
- Trigger —— 手柄焦点、异步推入界面、分屏 UI

**不适用**：UMG/Slate 本身的写法 → `ue-ui-umg-slate`。屏幕管理一律走 CommonUI 层，没有 ADR 豁免；世界空间血条、伤害数字等控件技巧 → `ue-umg-ui`，挂进指示器系统或 UIExtension 点。


## Key classes

| Class | Location | Role |
|---|---|---|
| `UPrimaryGameLayout` | CommonGame plugin | Tag→layer map; `PushWidgetToLayerStack[Async]` (async variant suspends input while streaming), `FindAndRemoveWidgetFromLayer` |
| `UCommonUIExtensions` | CommonGame plugin | BP/C++ helpers: `PushContentToLayer_ForPlayer`, `PopContentFromLayer`, input suspend tokens |
| `ULyraActivatableWidget` | `Source/LyraGame/UI/` | Input-mode driver; warns if `BP_GetDesiredFocusTarget` unimplemented (gamepad focus) |
| `ALyraHUD` | `Source/LyraGame/UI/` | Anchor for per-experience widget injection (rarely subclassed) |
| `ULyraHUDLayout` | `Source/LyraGame/UI/` | HUD root; binds `UI.Action.Escape` → pushes escape menu to UI.Layer.Menu |
| `UUIExtensionSubsystem` / `UUIExtensionPointWidget` | UIExtension plugin | Named-slot registry; point widget instantiates matching extensions |
| `UGameFeatureAction_AddWidgets` | `Source/LyraGame/GameFeatures/` | Per-experience: layouts→layers + widgets→extension points (keyed on ALyraHUD) |
| `UIndicatorDescriptor` / `ULyraIndicatorManagerComponent` / `UIndicatorLayer` | `Source/LyraGame/UI/IndicatorSystem/` | World-space markers (see references/indicators.md) |
| `ULoadingScreenManager` / `ILoadingProcessInterface` | CommonLoadingScreen plugin | Loading screen lifecycle; any registered object can hold it open |
| `UCommonMessagingSubsystem` / `ULyraUIMessaging` | CommonGame / LyraGame | Confirmations & errors → Modal layer |
| `ULyraGameSettingRegistry` + `ULyraSettingsLocal`/`Shared` | `Source/LyraGame/Settings/` | Settings tree + two persistence stores (see references/settings-registry.md) |

## Per-experience HUD assembly

The HUD is injected, not hand-built. `GameFeatureAction_AddWidgets` declares:
- `Layout`: `{LayoutClass, LayerID}` → `PushContentToLayer_ForPlayer` (typically `W_ShooterHUDLayout` → `UI.Layer.Game`).
- `Widgets`: `{WidgetClass, SlotID}` → `UUIExtensionSubsystem::RegisterExtensionAsWidgetForContext(SlotID, LocalPlayer, class)`.

Place `UUIExtensionPointWidget`s (with `ExtensionPointTag`) in the layout; each point auto-registers for null-context, its LocalPlayer, and its PlayerState — so global and per-player extensions both land. Matching: `ExactMatch` stops at the point's own tag; `PartialMatch` also receives child-tag registrations. Extensions can also carry **data payloads** (point resolves widget class via `GetWidgetClassForData`).

State is tracked per HUD actor; deactivating the plugin removes exactly its widgets.

## Recipes

**Push a menu + handle Back**: `UCommonUIExtensions::PushContentToLayer_ForPlayer(LP, UI.Layer.Menu tag, WidgetClass)` (async streamed variant for soft refs). Widget: `ULyraActivatableWidget` subclass, InputConfig=Menu, `bIsBackHandler=true` (auto-pop on Back/Esc), implement `BP_GetDesiredFocusTarget` for gamepad. Pop: `DeactivateWidget()`.

**HUD widget via GameFeature**: extension point tag in the layout + AddWidgets action entry `{WidgetClass, SlotID=tag}` in the experience's GameFeatureData.

**Confirmation dialog**: C++ `LocalPlayer->GetSubsystem<UCommonMessagingSubsystem>()->ShowConfirmation(UCommonGameDialogDescriptor::CreateConfirmationYesNo(Title, Body), ResultDelegate)`; BP `ShowConfirmationYesNo/OkCancel` async nodes. Dialogs land on Modal.

**World-space indicator** (nameplate, objective marker, interact prompt): see references/indicators.md — descriptor + controller manager component + `UIndicatorLayer` in the HUD.

**Hold the loading screen during async work**: implement `ILoadingProcessInterface::ShouldShowLoadingScreen(OutReason)` on any GameState/PC/component (return true + non-empty reason while busy) or `ULoadingScreenManager::RegisterLoadingProcessor(obj)`. Reference: `ULyraFrontendStateComponent` holds it until the main menu is pushed.

**New game setting end-to-end**: see references/settings-registry.md.

**Reactive HUD data**: don't poll — listen to gameplay messages (`Lyra.QuickBar.Message.*`, `Lyra.Inventory.Message.StackChanged`, elimination/damage messages) via `UAsyncAction_ListenForGameplayMessage`.

## Gotchas

- **Everything is per-LocalPlayer** (layouts, extension contexts, messaging). Splitscreen = multiple HUD actors + layouts; the AddWidgets action tracks per-actor so it never cross-removes.
- **Gamepad focus**: missing `BP_GetDesiredFocusTarget` breaks focus + back-handling; `ValidateCompiledWidgetTree` warns at compile.
- **Async push suspends input** with a counted token — resumed on push AND on cancel; balance Suspend/Resume if you roll your own.
- Escape menu → `UI.Layer.Menu`; dialogs → `UI.Layer.Modal`. Keep the discipline; input-mode restoration depends on stack order.
- `AHUD::bShowHUD` drives root-layout visibility every tick (`ShowHUD` console command hides all UMG).
- Widget classes referenced by AddWidgets actions should be tagged `AssetBundles="Client"` so servers don't cook/load them.
- Indicators: `SActorCanvas` pools widgets and async-loads classes (may lag a frame); set `bAutoRemoveWhenIndicatorComponentIsNull` or descriptors linger.

## Verification Checklist

- [ ] 所有 UI 状态**按 LocalPlayer 隔离** —— 分屏下不会互相移除对方的控件
- [ ] 每个可获焦界面实现了 `BP_GetDesiredFocusTarget` —— **漏了手柄焦点与返回键直接失效**
- [ ] 异步推入界面的 Suspend/Resume 输入令牌配平（推入成功与取消两条路都要 Resume）
- [ ] gameplay → UI 走消息解耦，UI 不直接查询 gameplay 对象
- [ ] 若只借鉴模式：记录了哪些抄了哪些没抄


## Cross-system touchpoints

- **Experiences** inject the entire HUD (ue-lyra-experiences). `AddWidgets` waits for `NAME_GameActorReady` from `ALyraHUD::BeginPlay` (the HUD is a receiver from `PreInitializeComponents`) — card `E.ui.addwidgets`, hook map `ue-lyra-experiences` → `references/lyra-distill-5.8/06-cross-cutting-gas-input-ui.md` (verified UE 5.8.4).
- **Messages** decouple gameplay → UI (ue-lyra-experiences references/gameplay-messages.md).
- **Sessions/frontend**: press-start/login flow + error dialogs (ue-common-user-online).
- **Input**: `ELyraWidgetInputMode` interplays with input configs; settings screens edit Enhanced Input user settings (ue-lyra-input).

## References

- `references/indicators.md` — descriptor fields, projection modes, clamping/arrows, manager wiring, full code sample. Read for any world-anchored UI.
- `references/settings-registry.md` — GameSettings plugin architecture, Local vs Shared persistence, dynamic data-source macros, edit conditions, adding a setting end-to-end. Read before touching the settings screen.
