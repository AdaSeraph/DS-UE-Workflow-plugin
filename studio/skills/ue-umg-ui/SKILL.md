---
name: ue-umg-ui
description: Plain-UMG game UI in C++ (ActionRoguelike model). Triggers on BindWidget, world-space health bars, floating damage numbers, buff icons, widget following an actor, GameplayMessage-driven UI updates. 中文触发：血条/伤害数字/Buff 图标/头顶 UI。Widget techniques inside Lyra UI layers (ue-lyra-ui).
user-invocable: true
metadata:
  version: 1.0.0
  source: ActionRoguelike (UE 5.6) / UI
  argument-hint: '[UMG widget question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-umg-ui/SKILL.md
---

> **DSH invocation:** `/ue-umg-ui [UMG widget question]`

# UE UMG Game UI (C++)

You are an expert at building game UI in Unreal Engine with UMG driven from C++. The
guiding principle: **UI reacts to gameplay events, it does not poll gameplay every frame.**
Bind to delegates/messages so a widget updates exactly when something changes, and reserve
`Tick` for genuinely continuous work like projecting a world position to screen.

## Activation / 何时用

- Trigger —— UMG 实操配方：`BindWidget`、世界空间血条/伤害数字、事件驱动更新、软引用异步加载图标、HUD 架构
- Trigger —— 世界坐标投影到屏幕的血条/标记

**在 Lyra 架构里的位置**：本 skill 是**控件层技巧**。屏幕与 HUD 的管理一律走 `ue-lyra-ui`（CommonUI 层 + UIExtension），头顶血条 / 标记走 Lyra 指示器系统；不用 `AddToViewport` 管理界面。

**与 `ue-ui-umg-slate` 的分工**：那个是**体系与 Slate 底层**；本 skill 是**常见需求的现成配方**。先看本 skill，缺细节再翻那个。


## BindWidget: connect C++ logic to a designer's widget

Declare a `UUserWidget` subclass in C++ with `meta=(BindWidget)` properties whose names
match widgets placed in the Blueprint/UMG designer. The engine wires them up at construct
time — C++ owns behavior, the designer owns layout:

```cpp
UCLASS()
class URogueMainHUDWidget : public UUserWidget
{
    UPROPERTY(meta=(BindWidget))
    TObjectPtr<UCanvasPanel> MainCanvasPanel;   // must exist (same name) in the WBP
};
```

A name mismatch is a compile-of-the-blueprint error, which is what you want — it catches
missing widgets early. Use `meta=(BindWidgetOptional)` when a widget may legitimately be
absent. Do per-widget setup in `NativeConstruct` (bind delegates, initial values) and clean
up in `NativeDestruct`.

## World-projected widgets (health bars, damage numbers)

A widget that hovers over an actor lives on the HUD canvas and updates its screen position
each frame from the actor's world location. This is the one place `Tick` is correct:

```cpp
UCLASS()
class URogueWorldUserWidget : public UUserWidget
{
    UPROPERTY(meta=(BindWidget)) TObjectPtr<UOverlay> ParentOverlay;
    UPROPERTY(EditAnywhere, Category="UI") FVector WorldOffset;                 // e.g. above the head
    UPROPERTY(BlueprintReadWrite, Transient, meta=(ExposeOnSpawn=true))
    TObjectPtr<AActor> AttachedActor;                                          // who to follow
    virtual void NativeTick(const FGeometry&, float) override;
    bool bWasOnScreen = true;
};

void URogueWorldUserWidget::NativeTick(const FGeometry& Geo, float Dt)
{
    Super::NativeTick(Geo, Dt);
    if (!IsValid(AttachedActor)) { RemoveFromParent(); return; }   // actor died → self-remove

    FVector2D ScreenPos;
    bool bOnScreen = UGameplayStatics::ProjectWorldToScreen(
        GetOwningPlayer(), AttachedActor->GetActorLocation() + WorldOffset, ScreenPos);
    if (bOnScreen)
    {
        ScreenPos /= UWidgetLayoutLibrary::GetViewportScale(this);  // account for DPI scaling
        ParentOverlay->SetRenderTranslation(ScreenPos);
    }
    // Only touch visibility when it actually changes — avoids needless Slate invalidation
    if (bWasOnScreen != bOnScreen)
        ParentOverlay->SetVisibility(bOnScreen ? ESlateVisibility::HitTestInvisible
                                               : ESlateVisibility::Collapsed);
    bWasOnScreen = bOnScreen;
}
```

Key details: `ExposeOnSpawn` on `AttachedActor` lets Create Widget set the target inline;
divide by the viewport scale so it's correct on every DPI; remove yourself when the actor is
invalid (dead enemy) instead of leaking a widget; and only change `Visibility` on transition
so Slate isn't re-invalidated every frame. Add it to the HUD's canvas rather than straight
to the viewport so it composits with the rest of the HUD:

```cpp
void URogueWorldUserWidget::AddToRootCanvasPanel()
{
    ARogueHUD* HUD = Cast<ARogueHUD>(GetOwningPlayer()->GetHUD());
    if (URogueMainHUDWidget* Main = HUD->GetMainHUD())
        Main->MainCanvasPanel->AddChild(this);
}
```

Floating **damage numbers** subclass this: same projection, plus a text block bound with
`BindWidget` and an animation that floats up and fades, then removes itself on finish.

## Event-driven updates (delegates)

For values like health, bind the widget to the gameplay delegate that fires on change —
never poll the attribute in `Tick`. With the Action System, subscribe to the attribute
listener and pass `bCallImmediately=true` so a widget that binds late still shows the
current value once:

```cpp
void UHealthBarWidget::NativeConstruct()
{
    Super::NativeConstruct();
    if (URogueActionComponent* AC = URogueActionComponent::GetActionComponent(OwningActor))
        AC->AddDynamicAttributeListener(
            FAttributeChangedDynamicSignature::CreateUObject(this, &ThisClass::OnHealthChanged),
            SharedGameplayTags::Attribute_Health, /*bCallImmediately*/ true);
}
```

An **effect/buff slot** widget binds to the ability's lifecycle so it removes itself when the
buff ends, rather than checking a timer each frame:

```cpp
void URogueEffectSlotWidget::NativeConstruct()
{
    Super::NativeConstruct();
    EffectInst->GetOwningComponent()->OnActionStopped.AddDynamic(this, &ThisClass::OnEffectEnded);
    // ...async-load the icon (below)...
}
void URogueEffectSlotWidget::OnEffectEnded(URogueActionComponent*, URogueAction* Action)
{
    if (Action == EffectInst) RemoveFromParent();   // only when *this* effect ended
}
```

## Event-driven updates (GameplayMessage subsystem)

For decoupled, one-to-many events where the sender shouldn't know its listeners (e.g. "a
monster was killed" → update score, play a sound, pop a toast), broadcast a tagged message
with a struct payload through a subsystem instead of wiring direct references:

```cpp
DECLARE_DYNAMIC_DELEGATE_TwoParams(FOnMessageReceived, FGameplayTag, Tag, FInstancedStruct, Payload);

class URogueMessagingSubsystem : public UGameInstanceSubsystem
{
    void AddTagListener(FGameplayTag Tag, FOnMessageReceived Hook);
    void BroadcastTag(FGameplayTag Tag, FInstancedStruct Payload);   // payload = any USTRUCT
};
```

The payload is an `FInstancedStruct`, so any `USTRUCT` (e.g. `{ Killer, Victim, Credits }`)
rides along type-safely. UI listens for `Message.MonsterKilled` and updates — with zero
compile-time coupling to whatever killed the monster. (Epic ships an equivalent
`GameplayMessageSubsystem` in Lyra; see `ue-lyra-experiences`.)

## Async-loading UI icons (soft references)

Icons referenced by soft pointer (`TSoftObjectPtr<UTexture2D>`) stay unloaded until needed —
important when a data roster has hundreds. Load on demand in the widget and apply on
completion, showing a placeholder meanwhile:

```cpp
FSoftObjectPath IconPath = EffectInst->GetIcon().ToSoftObjectPath();
if (IconPath.IsValid())
{
    FLoadAssetAsyncDelegate D;
    D.BindUObject(this, &ThisClass::OnLoadIconCompleted);
    LoadAssetAsync(IconPath.GetAssetPath(), D);
}
void URogueEffectSlotWidget::OnLoadIconCompleted(const FTopLevelAssetPath&, UObject* Loaded, EAsyncLoadingResult::Type)
{
    UMaterialInstanceDynamic* MID = EffectImage->GetDynamicMaterial();
    MID->SetTextureParameterValue("Icon", CastChecked<UTexture2D>(Loaded));  // param name matches material
}
```

Never hard-reference every icon in a `UPROPERTY(TObjectPtr<UTexture2D>)` on data that's all
loaded at once — that defeats streaming. Use soft pointers + async load. See
`ue-spawning-gamemode` for the Asset Manager / bundle side of async content.

## HUD architecture

An `AHUD` subclass owns the main HUD widget: it creates the `MainHUDClass` widget on
`BeginPlay`, exposes `GetMainHUD()`, and manages transient menus (pause). World-projected
widgets and toasts attach to the main HUD's canvas so everything shares one hierarchy and
z-order. Keep the HUD **client-only** — UI is presentation; the state it shows arrives via
replication/OnRep (see `ue-network-replication`).

## Common mistakes

- **Polling in `Tick`.** Bind to change delegates/messages; only project-to-screen belongs
  in `Tick`.
- **BindWidget name mismatch.** The C++ property name must equal the UMG widget name.
- **Not removing world widgets when the actor dies.** Check `IsValid(AttachedActor)` and
  `RemoveFromParent`.
- **Ignoring viewport/DPI scale.** Divide projected coordinates by `GetViewportScale`.
- **Toggling `Visibility` every frame.** Only on transition, or you thrash Slate.
- **Hard-referencing all icons.** Use `TSoftObjectPtr` + async load with a placeholder.
- **Binding without `bCallImmediately`.** A widget created after the value changed shows a
  stale default until the next change.

## Verification Checklist

- [ ] **没有在 `Tick` 里轮询数据** —— 只有「世界坐标投影到屏幕」这一类才允许每帧算
- [ ] `BindWidget` 名称与 UMG 控件名一致
- [ ] 世界空间控件在宿主 Actor 失效时移除（`IsValid(AttachedActor)` 校验）—— 漏了会留下悬浮的血条
- [ ] 投影坐标除以了 `GetViewportScale`，不同 DPI 下位置正确
- [ ] `Visibility` 只在状态**变化时**切换，不是每帧设 —— 每帧设会 thrash Slate
- [ ] 图标等大资源用 `TSoftObjectPtr` 异步加载，没有硬引用拖起加载链
- [ ] 委托 / 消息订阅在控件销毁时解绑


## Related skills

- `ue-action-system` — attribute-changed delegates and action lifecycle the UI binds to
- `ue-network-replication` — UI is client-side; it reflects replicated state
- `ue-spawning-gamemode` — Asset Manager async loading of UI content/icons
- `ue-lyra-experiences` — Epic's GameplayMessageSubsystem, an alternative messaging bus
- `ue-cpp-foundations` — delegates, soft pointers, `FInstancedStruct`
