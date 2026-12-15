---
name: ue-gameplay-cameras
description: Gameplay cameras in UE. Triggers on APlayerCameraManager, USpringArmComponent, view target blend, CalcCamera, UCameraModifier, camera shake, cine camera, Gameplay Camera System, camera rig, ShowDebug Camera. 中文触发：相机/摄像机/弹簧臂/镜头切换/镜头抖动/第一人称相机/第三人称相机。Lyra camera modes → ue-lyra-experiences.
user-invocable: true
metadata:
  version: 1.0.0
  risk: caution
  provenance: 'quodsoler/unreal-engine-skills skills/ue-gameplay-cameras 2.0.0 @ f3742d7 (body kept whole in references/quodsoler-5.8/), merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md'
  upstream-license: MIT (Copyright (c) 2025 quodsoler)
  engine: UNVERIFIED (upstream states it was verified against the UE 5.8 headers; not re-checked here)
  argument-hint: '[camera question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-gameplay-cameras/SKILL.md
---

> **DSH invocation:** `/ue-gameplay-cameras [camera question]`

# UE Gameplay Cameras

Who computes the final view every frame, and how to change it without fighting the engine:
the classic camera stack (`APlayerCameraManager`, spring arm, camera components, modifiers,
shakes, cine cameras) and the data-driven **Gameplay Camera System** plugin. Lyra's own
camera-mode stack is built from these parts and lives in `ue-lyra-experiences`
(`../ue-lyra-experiences/references/camera.md`).

谁在每帧算出最终视角、怎么改才不跟引擎打架：经典相机栈与 Gameplay Camera System 插件。
Lyra 的 CameraMode 栈建立在这些零件之上，见 `ue-lyra-experiences` 的 `../ue-lyra-experiences/references/camera.md`。

**Project context first.** Read the project's own context file if it has one
(`<STUDIO>/STUDIO.md` / `AGENTS.md`, plus anything it references); otherwise derive the facts on the spot:
`*.uproject` → engine version + enabled plugins (`GameplayCameras`), `Source/*/*.Build.cs` →
whether `EngineCameras`, `CinematicCamera` and `GameplayCameras` are dependencies. 没有上下文文件不是阻塞——现场解析，别猜。
From it, determine: the engine version, whether the project is built on Lyra (a
`ULyraCameraComponent` / `ULyraCameraMode` in the source), and which camera stack it uses.

## Activation / 何时用

- Trigger — third-person boom, first-person camera, camera lag or collision probe, pitch clamps, FOV
- Trigger — switching or blending between cameras (`SetViewTargetWithBlend`), a custom `APlayerCameraManager`
- Trigger — camera modifiers (lean, recoil, lock-on), camera shakes, cine cameras (filmback, focus)
- Trigger — the Gameplay Camera System: camera assets, rigs, directors, blends, custom camera nodes
- Trigger — "wrong camera on screen", jitter, the camera clipping into walls, a shake nobody sees
- **Not for** — a Lyra project's camera behaviour per pawn or per ability: that is the CameraMode stack in `ue-lyra-experiences` (`../ue-lyra-experiences/references/camera.md`); come back here for the engine parts a camera mode uses
- **Not for** — Sequencer shots and Camera Cuts → `ue-sequencer-cinematics`; input that drives look → `ue-lyra-input` / `ue-input-system`

## Pick the stack first / 先选相机栈

| Need | Classic stack | Gameplay Camera System |
|---|---|---|
| Stability across engine upgrades | Production API | Plugin is **Experimental** (5.8 per upstream) — API still moving |
| One camera per pawn, few modes | Best fit | Overkill |
| Many modes with authored blends and transitions | Hand-rolled in `UpdateViewTarget` (or Lyra's CameraMode stack) | Built in: rigs, transitions, blend stack |
| Designers author cameras without C++ | Blueprint subclasses only | Camera assets, rig graphs, State Tree directors |

Mixing works: `AGameplayCamerasPlayerCameraManager` derives from `APlayerCameraManager`, so view
targets, fades and modifiers keep working while the plugin evaluates. If the plugin is chosen,
wrap it behind a project component so an engine upgrade touches one class.

## How the classic pipeline runs / 经典管线

1. `APlayerController` spawns `PlayerCameraManager` from `PlayerCameraManagerClass`.
2. `UpdateCamera` → `DoUpdateCamera` → `UpdateViewTarget(FTViewTarget&, float)` fills `OutVT.POV` (`FMinimalViewInfo`).
3. A non-`ACameraActor` target is asked through `CalcCamera`; the base `AActor` version returns the first active camera component when `bFindCameraComponentWhenViewTarget` is true.
4. `ApplyCameraModifiers` runs `ModifierList` by `Priority` (0 = highest).
5. The cached result is what `GetPlayerViewPoint` returns. `bAutoManageActiveCameraTarget` (default true) is why a freshly possessed pawn becomes the view target with no code.

Full walk-through, spring-arm and first-person code, modifiers, shakes, cine cameras and a custom
camera node in C++: `references/quodsoler-5.8/overview.md`. API surfaces:
`references/quodsoler-5.8/classic-camera-stack.md` and `references/quodsoler-5.8/gameplay-camera-system.md`.

## Rules that bite / 必踩的坑

- **`bUsePawnControlRotation` on the boom *or* the camera, never both.** Both → the control rotation is applied twice and the camera counter-rotates during mouse look. Third person: on the spring arm. First person: on the camera.
- **A custom `CalcCamera` that calls `Super::`** gets its POV overwritten by the camera component. Skip `Super`, or clear `bFindCameraComponentWhenViewTarget`.
- **Overriding `UpdateViewTarget` without `Super::`** leaves a zeroed POV at the world origin.
- **`ModifyCamera` returns `false`.** `true` means "I am the last modifier" and silently disables every lower-priority modifier, including the shake modifier. Override the `FMinimalViewInfo&` overload, not the Blueprint bridge.
- **Shakes on the server are invisible.** The server's camera manager renders nothing: send `ClientStartCameraShake` from the server, or play the shake where the view renders. Guard fades and post-process with `GetNetMode() != NM_DedicatedServer`.
- **Missing modules link-fail, they do not compile-fail:** `EngineCameras` for shake patterns and `ULegacyCameraShake`, `CinematicCamera` for `UCineCameraComponent`, `GameplayCameras` for `UE::Cameras`.
- **A camera node evaluator needs both RTTI macros** (`UE_DECLARE_CAMERA_NODE_EVALUATOR` in the class, `UE_DEFINE_CAMERA_NODE_EVALUATOR` at file scope), or casts and type lookups fail at runtime.
- **Do not emit removed or deprecated camera APIs** (`Camera/CameraShake.h`, `UMatineeCameraShake`, `UCameraAnim`/`PlayCameraAnim`, `UCineCameraComponent::FilmbackSettings`, …). The replacement table is "Deprecated — do not use" in `references/quodsoler-5.8/overview.md`; check each row against the pinned engine's headers.

## Debugging / 排查

| Symptom | Check |
|---|---|
| Wrong actor on screen | `ShowDebug Camera` — camera manager state and view target |
| Nothing after possession | `bAutoManageActiveCameraTarget`, or a `SetViewTarget` that never ran |
| Camera clips into geometry | `bDoCollisionTest`, `ProbeChannel`, `ProbeSize` on the boom |
| Blend snaps | `BlendTime` 0, or `BlendFunc` `VTBlend_PreBlended` |
| Gameplay Camera System shows nothing | `GameplayCameras.Debug.Enable 1`, then `GameplayCameras.Debug.Categories nodetree` |

## Verification Checklist

- [ ] The stack choice is stated (Lyra CameraMode, classic, or Gameplay Camera System) and matches what the project already uses
- [ ] `bUsePawnControlRotation` is set on exactly one of the boom and the camera
- [ ] Every `ModifyCamera` override returns `false` unless it is meant to end the modifier chain
- [ ] No custom `CalcCamera` calls `Super::` unless `bFindCameraComponentWhenViewTarget` is false; no `UpdateViewTarget` override skips `Super::`
- [ ] Shakes, fades and camera post-process run on the machine that renders (client RPC or net-mode guard)
- [ ] `Build.cs` lists `EngineCameras` / `CinematicCamera` / `GameplayCameras` for every class used from them
- [ ] No API from the "Deprecated — do not use" table is emitted, and each API used is checked against the pinned engine's headers (upstream targets 5.8)
- [ ] The change was observed in a running editor or game, not only compiled (`ShowDebug Camera` or a screenshot)

## Related / 相关

- `ue-lyra-experiences` — Lyra's CameraMode stack (`../ue-lyra-experiences/references/camera.md`), PawnData `DefaultCameraMode`, ability-pushed camera modes
- `ue-gameplay-framework` — the controller and pawn that own the camera manager and view target
- `ue-sequencer-cinematics` — Sequencer cameras and Camera Cuts
- `ue-input-system`, `ue-lyra-input` — look input and aim sensitivity
- `ue-state-trees` — State Tree camera directors in the Gameplay Camera System
