---
name: ue-toon-character-shading
description: Character-level toon/cel shading craft. Triggers on SDF face shadow, ramp/LUT lighting, inverted hull outline, line width, vertex normal editing, smoothed normals, hair shadow on face, Substrate Toon. 中文触发：脸部阴影/卡通渲染/二次元渲染/背面外扩描边/法线编辑/刘海投影。
user-invocable: true
metadata:
  argument-hint: '[toon shading question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-toon-character-shading/SKILL.md
---

> **DSH invocation:** `/ue-toon-character-shading [toon shading question]`

# Toon character shading: faces, ramps, and lines

## Activation / 何时用

- Trigger —— 角色级卡通渲染手艺：SDF 脸部阴影、光照 ramp/LUT、描边线宽控制、法线编辑、发丝投影
- Trigger —— 「脸上的阴影在鼻子处断裂/闪烁」这类具体症状

**不适用**：在管线哪一层介入的**方案决策** → `ue-stylized-render-pipeline`（先去那里）。本 skill 假设介入点已定，讲怎么画好看。

5.8 已内置 Substrate Toon（`SubstrateToonBSDF.ush` / `ToonProfileCommon.ush`）—— **先扩展它，不要重造**。


## What this is for

`ue-stylized-render-pipeline` decides *where in the pipeline* to intervene. This
skill is about the **character-level craft** that decides whether a toon
character reads as anime or as "PBR with a posterize filter."

Four problems dominate, in this order of difficulty:

1. **The face** — plain `N·L` on an anime face is always ugly. This is the hardest one.
2. **The silhouette line** — width control, not edge detection, is the real problem.
3. **The lighting ramp** — cheap, and UE 5.8 already gives it to you.
4. **Interaction with GI/shadows** — toon and photoreal GI actively fight.

## Start here: what UE 5.8 already gives you

**Verified against UE 5.8.1 engine source. Read these before writing anything:**

- `Engine/Shaders/Private/Substrate/SubstrateToonBSDF.ush`
- `Engine/Shaders/Private/ToonProfileCommon.ush`

The built-in Substrate Toon BSDF already ships:

| Facility | Detail |
|---|---|
| `PackToonCustomData(UVs, ProfileId, Dither)` | Packs **2×12-bit pattern UVs + 8-bit ProfileId** into one `uint` |
| `UnpackToonCustomData(...)` | `BitFieldExtractU32` at offsets 0/12/24 |
| `ProfileId` | 8-bit → **256 toon profiles**, indexes `GetToonProfileEvaluateSettings()` |
| Diffuse ramp | `EvaluateToonProfileDiffuseRamp(ProfileId, RampDiffuseNoL + Dither)` |
| Specular ramp | `EvaluateToonProfileSpecularRamp(...)` |
| Shadow hatching | `EvaluateToonProfileShadowHatching(...)` |
| `bDiffuseRampIncludeShadow` | Whether the shadow term feeds the ramp lookup or multiplies after |
| `TOON_CAN_USE_PATTERNS_UVS` | Gated off on mobile deferred without extended GBuffer |

> **Consequence for a fork:** that 8-bit `ProfileId` is already the
> "character ID" channel that shipped toon games hand-roll (see Ni No Kuni 2
> below). **Do not add a parallel ID channel — extend the ProfileId system.**
> The natural fork points are the ramp evaluation functions and adding a
> per-light mode, not the packing layout.

---

## 1. The face: SDF shadow maps

**The problem.** Real `N·L` on a stylized face produces a nose shadow that
crawls across the cheek, and a terminator that flickers as the light or head
rotates. Every shipped anime-style game solves this by *not computing* face
shadow from geometry.

**The technique** (as used by Genshin Impact, and reproduced widely):

1. Author a grayscale **SDF-like threshold map** for the face. It encodes, for
   light arriving at a given horizontal angle, where the light/shadow boundary
   sits. Genshin's map covers **0°–180° on the XZ plane for light from one side**.
2. The face UV layout must be **left-right symmetric** — you sample the same map
   and mirror it for the other side.
3. At runtime:
   - Compute `FdotL = dot(forwardXZ, lightXZ)` (both normalized, projected to the
     horizontal plane).
   - Remap `FdotL` from `[-1,1]` to `[0,1]` to match the map's value range.
   - If the light is on the right, **flip the UV** horizontally.
   - Compare the sampled threshold against the remapped `FdotL`; the sign of the
     comparison is lit vs shadowed.
4. Store the map as **R16** — 8 bits produces visible stair-stepping on the
   boundary as it sweeps.

**Authoring requirement:** the mesh needs its object-space **forward and left**
vectors supplied to the shader; you cannot derive them reliably from the
skeleton at shading time.

**Why it works:** the boundary shape is *authored*, so it is always a clean
anime curve, and it moves monotonically as the light rotates — no flicker, ever.

**UE mapping.** This is a per-material texture sample plus two object-space
vectors. It fits in a normal Material Function; you do **not** need an engine
fork for the basic version. You need the fork only when you want the SDF result
to participate in the Toon BSDF's shadow term rather than being multiplied on
top — i.e. to feed `TransmittanceShadow` inside `SubstrateToonEvaluateCommon`.

**Hair shadow on the face (刘海投影)** is a separate problem: you want the fringe
to cast a soft, stylized, *controllable* shadow on the face and nothing else.
Standard shadow maps cannot express "only this caster, only this receiver, and
soften it artistically." The production answer is a dedicated per-character
shadow pass rendering only the hair into a small RT sampled by the face material.

---

## 2. Stylized shadow shaping (beyond ramps)

A more general technique than the face map, for shadow *shape* rather than
shadow *color*:

```
precise binary shadow
   → compute SDF of the shadow region
   → Gaussian-blur the SDF
   → transfer function over the blurred SDF:
        ├ inflation   (grow/shrink the shadow)
        ├ brightness
        ├ softness
        └ abstraction (how much small detail is discarded)
```

Because you blur the **distance field** rather than the mask, shrinking and
growing stay shape-preserving instead of dissolving. This is how you get
"shadows that look drawn" rather than "shadows that look blurred."

---

## 3. The outline: width control is the whole problem

Everyone can detect an edge. Nobody gets the *width* right by accident.

### Method comparison

| Method | How | Strengths | Failure mode |
|---|---|---|---|
| **Inverted hull** (背面外扩) | Second pass, backfaces, vertices pushed along a normal | Per-object line color/width; previewable in DCC; artist-controllable | Splits at hard edges unless normals are smoothed; outer silhouette only |
| **Screen-space edge detect** | Sobel/Roberts on depth+normal | Gets interior structure lines; uniform style | Full-screen cost; width degrades with distance; depth-precision sensitive |
| **Geometry/analytic silhouette** | Find edges whose adjacent face normals differ in sign | Mathematically correct | Geometry shaders are slow on mobile/Metal; complex |
| **SDF / texture lines** | Pre-baked distance field | Very cheap; fully art-directed | Needs preprocessing; poor for deforming meshes |

Production reality is **hybrid**: inverted hull for the outer silhouette,
screen-space detection for interior structure, hand-painted texture lines for
faces and eyes.

### Arc System Works' line control (Guilty Gear Xrd)

The single most useful published data layout for inverted-hull lines. ASW ship
**no normal maps** on characters (~40k tris), which frees a vertex attribute:

| Channel | Use |
|---|---|
| **Tangent** | A **second set of vertex normals**, used *only* for hull extrusion — separate from the lighting normals |
| **Vertex Color A** | Line width multiplier. `<0.5` thinner, `>0.5` wider |
| **Vertex Color B** | Depth-shifts the backfacing hull away from camera |

Two techniques worth stealing verbatim:

- **Dual normal sets.** Lighting wants hard/custom normals; outlines want smooth
  continuous normals. Using tangent as the second normal set gives you both, and
  because tangents follow bone deformation, the outline deforms correctly.
  → In UE this means authoring the second normal into the tangent channel and
  reading it in the outline pass instead of `VertexNormal`.
- **"Close the gap."** Drive vertex color to zero in valleys — wrinkles, muscle
  creases, cylinder openings — to kill floating line fragments.

**Line width vs camera.** ASW compensate width for **both camera distance and
FOV** trigonometrically, so lines stay correct in close-ups and while zooming.
A constant world-space or constant screen-space width both look wrong; you need
the FOV term.

### Ni No Kuni 2: the GBuffer layout that makes this cheap

The one published frame teardown of a cel-shaded AAA game. Its colour pass
writes **4 render targets**, and two of them exist purely to serve stylization:

| RT | Contents |
|---|---|
| RT1 | Main colour, **16-bit per channel** |
| RT2 | Velocity |
| RT3 | R = material id, B = cloth-shading flag, A = `dot(V, N)` |
| RT4 | **G = line weight, B = character id, A = relative depth** |

Line art is then three draw calls: pack → 8× multisample + LUT + green-channel
blend → composite with FXAA.

**Two structural lessons:**

1. **Write outline weight into the GBuffer during the base pass.** Don't try to
   recover it in post from depth/normal — the artist already knows the answer;
   just carry it forward. In UE 5.8 the `PackToonCustomData` slot is where this
   belongs.
2. **A character-ID channel** lets you prevent lines merging between overlapping
   characters and lets you post-process per character. UE 5.8's 8-bit
   `ProfileId` already is this channel.

Ni No Kuni 2 also **excludes GI and shadows from its lighting equation entirely**
— ambient-dominant, with shadow shape coming from window geometry. And it uses
no MSAA, resolving AA entirely in post, because hard colour bands and thin lines
alias badly under MSAA.

---

## 4. Toon vs Lumen — plan for the fight

Photoreal GI actively works against cel shading: it reintroduces continuous
gradients exactly where you want flat bands, and bounce colour desaturates your
authored palette. Options, cheapest first:

1. Keep Lumen for the environment, and make characters ignore or heavily
   attenuate indirect diffuse.
2. Feed indirect light through the ramp instead of adding it linearly.
3. Replace indirect with a flat authored ambient per toon profile.

Decide this **before** tuning ramps — otherwise you tune against a moving target.

---

## Checklist for a toon character

- [ ] Read `SubstrateToonBSDF.ush` and `ToonProfileCommon.ush` first; know what
      the 8-bit ProfileId and 2×12-bit pattern UVs already do for you
- [ ] Face: SDF threshold map, R16, symmetric UVs, object-space forward/left fed in
- [ ] Hair-to-face shadow: separate per-character pass, not the main shadow map
- [ ] Outline: second normal set in tangent; width in vertex colour alpha;
      depth bias in vertex colour B; FOV + distance compensation in the vertex shader
- [ ] Valleys zeroed so lines don't float
- [ ] Outline weight carried in GBuffer, not recovered in post
- [ ] Decide the indirect-light policy before tuning ramps
- [ ] AA in post; do not rely on MSAA

## Escalation

Per `<STUDIO>/STUDIO.md`, escalate only with a stated reason the lower tier failed:
material → `ue-scene-view-extension` → `ue-rdg-compute-shaders` →
`ue-engine-shader-modification`. The face SDF and the outline data layout are
**material-tier** work. Only per-light toon modes and changes to the Toon BSDF's
shadow term require the engine fork.

## Verification Checklist

- [ ] 先确认了 UE 5.8 内置 Substrate Toon 的能力边界，方案是**扩展**而非平行重造
- [ ] 脸部阴影用 SDF 贴图而非纯 `N·L` —— 后者在动画脸上必然难看
- [ ] 描边方案针对**线宽控制**设计（这是真问题），不是单纯边缘检测
- [ ] 用了双法线集：光照用硬/自定义法线，描边用平滑法线
- [ ] 顶点色驱动了描边收敛（沟槽处归零，避免褶皱处炸线）
- [ ] 与 Lumen 的冲突有方案（正文 §Toon vs Lumen）
- [ ] 逐条过了正文 §Checklist for a toon character（本清单查工程实现，那份查美术效果）
- [ ] 引擎 shading 源码改动已按 `ue-engine-shader-modification` 的要求留档与验证


## Sources

- Ni No Kuni 2 frame analysis — https://blog.thomaspoulet.fr/posts/ni-no-kuni-2-frame-analysis/
- Arc System Works Academy, "Guilty Gear Toon Line Control" — https://www.docswell.com/s/ASW_Academy/5LVY67-GG-Toonline-Eng
- Stylized rendering course (Prince of Persia / Mirror's Edge / Borderlands) — http://stylized.realtimerendering.com/
- Cartoon shading technique survey — https://blog.uwa4d.com/archives/usparkle_cartoonshading.html
- SDF face shadow reference implementation — https://github.com/ChiliMilk/URP_Toon
- UE 5.8 source: `Engine/Shaders/Private/Substrate/SubstrateToonBSDF.ush`
