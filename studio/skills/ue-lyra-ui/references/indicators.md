# Lyra Indicator System (World-Space Markers)

Location: `Source/LyraGame/UI/IndicatorSystem/`

Screen-projected markers over world actors: objective icons, nameplates, interact prompts, offscreen arrows.

## Parts

- **`UIndicatorDescriptor`** (plain UObject) — one marker's data: `DataObject` (arbitrary payload the widget reads), `Component` + `ComponentSocketName` (what to track), `IndicatorWidgetClass` (soft), `ProjectionMode`, `HAlign/VAlign`, `bClampToScreen` + `bShowClampToScreenArrow`, `WorldPositionOffset`, `ScreenSpaceOffset`, `BoundingBoxAnchor`, `Priority`, `bAutoRemoveWhenIndicatorComponentIsNull`.
- **`ULyraIndicatorManagerComponent`** (UControllerComponent) — `GetComponent(Controller)`, `AddIndicator/RemoveIndicator`.
- **`UIndicatorLayer`** (UWidget placed in the HUD layout) — hosts the Slate `SActorCanvas`; supplies the offscreen `ArrowBrush`. **No layer in the layout → nothing renders.**
- **`IIndicatorWidgetInterface`** — the marker widget implements `BindIndicator(Descriptor)` / `UnbindIndicator`; read `GetDataObject()` for payload.

## Projection modes

`EActorCanvasProjectionMode`: `ComponentPoint` (socket/component location → screen point), `ComponentBoundingBox` / `ActorBoundingBox` (world box, anchored by `BoundingBoxAnchor`), `ComponentScreenBoundingBox` / `ActorScreenBoundingBox` (screen-space box). Behind-camera points are flipped to the screen edge; depth = distance for sorting.

## Mechanics worth knowing

- `SActorCanvas` uses an **active timer**, not Tick — zero indicators = zero cost.
- Widget classes are **async-loaded and pooled** (`FUserWidgetPool`) — a marker may appear a frame late; pooled widgets must reset state in `BindIndicator`.
- Sort: priority ascending, then depth descending. Clamping: inner rect (padding + arrow size), segment-plane intersection against screen edges, arrow pulled from a 10-widget pool, rotated toward the target.

## Full sample (from `LyraGameplayAbility_Interact.cpp`)

```cpp
ULyraIndicatorManagerComponent* Mgr = ULyraIndicatorManagerComponent::GetComponent(PC);
UIndicatorDescriptor* Ind = NewObject<UIndicatorDescriptor>();
Ind->SetDataObject(TargetActor);
Ind->SetSceneComponent(TargetActor->GetRootComponent());
Ind->SetIndicatorClass(MarkerWidgetClass);   // implements IIndicatorWidgetInterface
Ind->SetClampToScreen(true);
Ind->SetShowClampToScreenArrow(true);        // offscreen arrow
Ind->SetProjectionMode(EActorCanvasProjectionMode::ComponentPoint);
Ind->SetAutoRemoveWhenIndicatorComponentIsNull(true);
Mgr->AddIndicator(Ind);
// later: Mgr->RemoveIndicator(Ind); or Ind->UnregisterIndicator();
```

Widget side (BP or C++): implement `IIndicatorWidgetInterface`; in `BindIndicator` cast `GetDataObject()` to your payload type and populate; in `UnbindIndicator` clear (pooled reuse!).

## Recipes

- **Nameplate**: descriptor per pawn (manager on the local controller), DataObject = PlayerState, ComponentPoint on a head socket, no clamping.
- **Objective marker**: bClampToScreen + arrow; Priority to keep it above nameplates.
- **Interact prompt**: exactly what `GA_Interact` does (one descriptor per interaction option).
- **Distance culling / conditional visibility**: drive `Ind->SetDesiredVisibility(bool)` from your own logic; the canvas honors it.
