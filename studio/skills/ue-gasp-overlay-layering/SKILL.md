---
name: ue-gasp-overlay-layering
description: Weapon/prop overlay poses on GASP Motion Matching (ALS overlay port, GASPALS). Triggers on overlay pose/state, upper-body override, rifle/pistol aiming overlays, Linked Anim Layer, layered blend per bone. 中文触发：上半身叠加/持枪姿势/武器叠加层/动画分层。
user-invocable: true
metadata:
  version: 1.2.0
  argument-hint: '[overlay or GASP layering question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-gasp-overlay-layering/SKILL.md
---

> **DSH invocation:** `/ue-gasp-overlay-layering [overlay or GASP layering question]`

# GASP Overlay Layering (ALS Overlays on Motion Matching)

You are an expert in layering ALS-style overlay poses on top of Unreal Engine 5's
Game Animation Sample (GASP), the pattern distilled from **PolygonHive/GASPALS**.

## Activation / 何时用

- Trigger —— 要在 GASP 基础运动之上叠加武器/道具姿态（持枪、持剑、搬箱子）
- Trigger —— Linked Anim Layer、Layered Blend Per Bone、按武器切换叠加层
- Trigger —— 上半身叠加把下半身运动也带歪了

**不适用**：基础运动图本身 → `ue-animation-system`；过渡数学 → `ue-animation-transition-math`。


## Why This Exists

GASP gives you gorgeous, physically grounded locomotion from a Motion Matching
(Pose Search) database. But a shooter or action game needs the character to *hold*
things — rifle, pistol, torch, box, injured arm — in dozens of movement states.
Authoring a full Motion Matching database per weapon is unrealistic: it explodes
package size and mocap cost.

The insight from ALS, ported onto GASP, is that **holding a weapon is a thin static
overlay, not a new locomotion set**. The legs and base trajectory stay owned by the
Motion Matching database; only the upper body is replaced by an additive/per-bone
overlay pose chosen by an *Overlay State*. You enrich one base database and get every
weapon "for free" as a lightweight pose layer.

## Context Check

Read the project context（工程自带的 `CLAUDE.md` / `AGENTS.md` 及其引用链；没有就现场从 `<UPROJECT>` 与 `Source/*/*.Build.cs` 解析，不阻塞） first. Confirm: UE version (GASP targets 5.4+,
GASPALS ships up to 5.7), that the **Pose Search / Motion Matching** plugin is
enabled, whether the project already contains the GASP `ABP_SandboxCharacter` /
`CBP_SandboxCharacter`, and whether Gameplay Tags are used for state.

## Information to Gather

1. Are you migrating the whole GASPALS plugin, or adding overlays to a hand-rolled GASP setup?
2. Which overlay states do you actually need? (Default, Rifle, Pistol 1H/2H, Bow, Torch, Box, Barrel, Injured, HandsTied…)
3. Should overlays be additive (layered on the pose) or per-bone slot replacements?
4. C++, Blueprint, or mixed? (GASP ships Blueprint; production teams push logic to C++.)
5. Multiplayer? Overlay state must replicate — see `ue-gasp-multiplayer-replication`.

---

## Architecture

The core move is to split the AnimGraph into a **base graph** (owned by Motion
Matching) and one or more **Linked Anim Layers** (the overlays), exactly as GASPALS
does with "separate Anim Graphs and Linked Layers".

```
ABP_SandboxCharacter (main AnimInstance)
  AnimGraph:
    [Motion Matching / Pose Search]  ──► base full-body pose (legs authoritative)
              │
              ▼
    [Linked Anim Layer: OverlayLayer]  ──► implements UAnimLayerInterface
              │   (a separate AnimInstance selected per Overlay State)
              ▼
    [Layered Blend Per Bone @ spine_01, additive]  ──► merge overlay onto base
              │
              ▼
    [Aim Offset / additive corrections]  ──► final pose
```

- **Base graph**: never touched by overlays. Keep pouring animations into the Motion
  Matching database here — that is the one place worth the mocap budget.
- **Overlay layer**: a Linked Anim Layer whose implementation supplies the additive
  upper-body pose for the current weapon/prop. Swapping weapons = swapping the layer
  implementation (or driving one layer with an Overlay State variable).
- **Blend point**: a *Layered Blend Per Bone* rooted at `spine_01` (or `spine_02` for
  a tighter split) with `Mesh Space Rotation Blend` on for additive aim poses. This is
  what keeps the overlay from ever touching the legs.

---

## Overlay State

Model overlay states as an enum *and* register matching Gameplay Tags (GASPALS ships
`GameplayTags_GASPALS.ini`), so gameplay code, animation, and UI all agree on state.

```cpp
UENUM(BlueprintType)
enum class EOverlayState : uint8
{
    Default, Masculine, Feminine, Injured, HandsTied,
    Rifle, PistolOneHanded, PistolTwoHanded, Bow, Torch,
    Binoculars, Box, Barrel
};
```

```ini
; Config/Tags/GameplayTags_GASPALS.ini — one native tag per state
[/Script/GameplayTags.GameplayTagsSettings]
+GameplayTagList=(Tag="Overlay.Rifle",Comment="Two-handed rifle overlay")
+GameplayTagList=(Tag="Overlay.Pistol.OneHanded")
+GameplayTagList=(Tag="Overlay.Torch")
; …one per state
```

Drive the overlay from a single replicated source of truth on the character, then let
the AnimInstance read it in `NativeThreadSafeUpdateAnimation` (cache it on the game
thread first — see ue-animation-system for the two-phase rule).

---

## Applying the Overlay Layer

### Option A — One layer, selected by state (recommended)

Keep a single Linked Anim Layer whose implementation contains all overlay poses in a
`Blend Poses by Enum` / Chooser keyed on `OverlayState`. Switching weapons just sets
the enum — no relinking, no hitch.

```cpp
// In the overlay layer AnimInstance's thread-safe update:
// OverlayState was cached from the character on the game thread.
// The AnimGraph feeds OverlayState into a Blend Poses (by enum) node whose
// pins are the additive overlay poses (AO_Rifle, AO_Torch, …).
```

### Option B — Swap the layer implementation per weapon

When overlays diverge a lot (e.g. a bow needs its own procedural draw), give each
weapon its own layer class and relink:

```cpp
// Equip: link the weapon's overlay layer implementation
AnimInstance->LinkAnimClassLayers(URifleOverlayLayer::StaticClass());
// Unequip / holster: reset all layers to the default implementation
AnimInstance->LinkAnimClassLayers(UDefaultOverlayLayer::StaticClass());
```

Relinking briefly re-inits the layer; do it on equip, not every frame.

### The per-bone blend (the part people get wrong)

```
AnimGraph:
  Base Motion Matching pose ─► [Layered Blend Per Bone] ─► out
  Overlay Layer pose ────────►  Blend Poses[0]
      Layer Setup:
        Branch Filter: Bone = spine_01, Blend Depth = 3
        Curve/Weight   = OverlayWeight (0..1, drive with the equip blend)
        Mesh Space Rotation Blend = true   // required for additive aim poses
```

If the overlay is an **additive** pose (recommended for aim/hold), build it as
`Additive Reference Pose = Mesh Space` relative to the base idle, and merge with an
`Apply Additive` node instead of a hard per-bone replace. Additive keeps the base
locomotion's secondary motion (breathing, lean) alive under the weapon pose.

---

## Weapon Attach + Overlay Switcher

GASPALS ships a "basic weapon attach system" and an "overlay switcher widget" from
ALS. The attach pattern: on equip, attach the weapon mesh to a hand socket and set the
overlay state in the same call so pose and prop change atomically.

```cpp
void ACharacter::EquipOverlayItem(UStaticMeshComponent* Item, FName Socket, EOverlayState NewState)
{
    Item->AttachToComponent(GetMesh(),
        FAttachmentTransformRules::SnapToTargetIncludingScale, Socket);
    SetOverlayState(NewState); // replicated setter; drives the anim layer
}
```

---

## Migrating the GASPALS Plugin

The project is built so the whole system is a drop-in plugin. To port it:

1. Copy `Plugins/GASPALS` into your project's `Plugins/` folder.
2. Merge `Plugins/GASPALS/Config` into your project's `Config`.
3. Append the plugin's `DefaultEngine.ini` content to your `Config/DefaultEngine.ini`.
4. Copy `Tags/GameplayTags_GASPALS.ini` into your `Config/Tags/`.
5. Launch; accept the prompt to add the required collision settings.

GASPALS also strips the heavy Echo/Twinblast characters and Manny/Quinn 4K textures to
keep the base project small — do the same in your own fork to keep it a lean starting
point rather than a demo-sized download.

---

## Common Mistakes

| Anti-Pattern | Fix |
|---|---|
| Building a Motion Matching database per weapon | Author *one* rich base database; make weapons additive overlays |
| Overlay bleeds into the legs / breaks footwork | Root the Layered Blend Per Bone at `spine_01`, not the pelvis/root |
| Hard per-bone replace kills breathing & lean | Use an **additive** overlay (`Apply Additive`, Mesh Space) over the base |
| Relinking the overlay layer every frame | Set an Overlay State enum on one persistent layer; relink only on equip |
| Reading `OverlayState` off the pawn in thread-safe update | Cache it in `NativeUpdateAnimation` (game thread) first |
| Overlay state desyncs in multiplayer | Replicate the state/tag; see ue-gasp-multiplayer-replication |
| Aim rotation of overlay looks flat | Enable **Mesh Space Rotation Blend** on the per-bone node |

---

## Build.cs

```csharp
PublicDependencyModuleNames.AddRange(new[] {
    "Core", "CoreUObject", "Engine",
    "PoseSearch",          // Motion Matching database
    "AnimGraphRuntime",    // Layered Blend Per Bone, Apply Additive
    "GameplayTags"         // Overlay state tags
});
```

---

## Verification Checklist

- [ ] **基础图未被叠加层改动** —— 运动数据仍然只流经 Motion Matching 主干（含 `PSS_Loops` 双 `Phase` 曲线与 `PoseHistory` `PoseCount >= 6`，不因叠加层导致 `Idle` 卡死）
- [ ] 叠加通过 Linked Anim Layer 供给，不是在基础图里加分支
- [ ] 逐骨混合根节点选对了（`spine_01` / `spine_02`），且显式将 `Layering_Legs = 0`、`Layering_Pelvis = 0`、开启 `Mesh Space Rotation Blend`（下蹲瞄准腿部漂移 `< 1.0°`）
- [ ] 混合权重曲线覆盖了全部骨骼层级，`Enable_HandIK_L` 仅在双手持握态（`Rifle`/`Pistol2H`/`Barrel`）启用 `TwoBoneIK`（`HandIK_Left <= 1.5–2.0 cm`，`JointTarget` 极向量对齐防肘腕扭转与抖动），单手持握（`Pistol1H`/`Torch`/`Binoculars`/`Box`）与 `Bow`（`HandIK_Right`）不被强行拉扯左手
- [ ] 武器/道具挂载（Mesh、Socket、相对位置/旋转/缩放）与叠加层切换同一处状态驱动，切枪后挂点与姿态均一致
- [ ] 采用了正文 Option A（单层按状态选）还是 Option B（按武器换实现）有明确理由，且支持近景四视角视觉复核（正/侧/3Q/顶）
- [ ] 从 GASPALS 插件迁移的部分按正文 §Migrating 逐条对过


## Related Skills

- this template's `<STUDIO>/engine-reference/unreal/gasp/als-gasp-mapping.md` — ALS V4 / ALS-Refactored states, layering curves and what MM replaces vs what overlays must keep.
- this template's `<STUDIO>/engine-reference/unreal/gasp/gaspals-overlay-5.8.md` — GASPALS read live over MCP: the Linked Layer / Linked Graph wiring, the 17 layering curves (default 1.0 — set `Layering_Legs`/`Pelvis` to 0 on upper-body overlays), Pose History after the overlay.
- this template's `<STUDIO>/engine-reference/unreal/gasp/community-ports.md` §1 — GASP-ALS-R: overlay / delta-overlay / override as separate linked layers driven by GAS abilities (C++).
- `ue-animation-system` — Linked Anim Layer mechanics, additive/per-bone blends,
  the game-thread vs worker-thread caching rule the overlay state depends on.
- `ue-gasp-multiplayer-replication` — replicating overlay state and montages so the
  weapon pose is correct on simulated proxies.
- `ue-gasp-cpp-performance` — moving the overlay-selection logic off the game thread.
- `ue-gameplay-abilities` — driving equip/holster and overlay changes from GAS.
- `ue-lyra-inventory-equipment` — item/weapon definitions that pick the overlay state.
