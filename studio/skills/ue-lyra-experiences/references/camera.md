# Lyra Camera System (CameraMode Stack)

Location: `Source/LyraGame/Camera/`

## Architecture

- `ULyraCameraComponent` (on the pawn, created in `ALyraCharacter` C++) owns a `ULyraCameraModeStack`. Each frame `GetCameraView` asks its `DetermineCameraModeDelegate` for the desired `TSubclassOf<ULyraCameraMode>`, pushes it onto the stack, and blends all stacked modes.
- `ULyraCameraMode` (abstract, per-class instanced by the stack) produces an `FLyraCameraModeView` (location, rotation, control rotation, FOV) and carries:
  - Blend settings: `BlendTime`, `ELyraCameraModeBlendFunction{Linear, EaseIn, EaseOut, EaseInOut}`, `BlendExponent`.
  - A `CameraTypeTag` gameplay tag (e.g. aiming camera) that gameplay code can query — this is how weapon spread knows you're ADS (`Lyra.Weapon.SteadyAimingCamera` blend weight).
- `ULyraCameraMode_ThirdPerson` is the shipped concrete mode: offset curves, penetration avoidance via `LyraPenetrationAvoidanceFeeler` probes.
- `ULyraUICameraManagerComponent` + `ALyraPlayerCameraManager` handle UI camera override cases.

## Who decides the mode

`ULyraHeroComponent::DetermineCameraMode` (bound at InitState DataInitialized):
1. If an ability set a camera mode → return `AbilityCameraMode`.
2. Else → `PawnData->DefaultCameraMode`.

Abilities drive the camera via `ULyraGameplayAbility::SetCameraMode(Class)` / `ClearCameraMode` (routes to `HeroComponent::SetAbilityCameraMode(Class, SpecHandle)` — scoped to the ability spec, so ending the ability reverts automatically). ADS 相机就是这么实现的：瞄准 ability 推入相机模式，结束时自动还原。

## Recipes

**New camera behavior**: subclass `ULyraCameraMode` (or `_ThirdPerson`), override `UpdateView(DeltaTime)`, set blend time/function and optionally a `CameraTypeTag`.

**Ability-driven camera (e.g. ADS)**: in the ability's ActivateAbility call `SetCameraMode(MyAimCameraMode)`; `EndAbility` (base class) clears it. Query blend weight from gameplay: `CameraComponent->GetBlendInfo()` / check `CameraTypeTag` weight.

**Per-pawn default camera**: set `DefaultCameraMode` on the `ULyraPawnData` asset.

## Gotchas

- Camera modes are instanced per-class by the stack and reused; keep them stateless across activations except for blend bookkeeping.
- The stack blends top-down; pushing an already-topmost class is a no-op.
- Weapon first-shot-accuracy reads the aiming camera tag's blend weight — if a custom ADS mode forgets the `CameraTypeTag`, ADS spread bonuses silently stop working.
