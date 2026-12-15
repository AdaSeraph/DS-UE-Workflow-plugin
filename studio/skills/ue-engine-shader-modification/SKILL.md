---
name: ue-engine-shader-modification
description: Modify UE's own deferred shading source (engine fork). Triggers on ShadingModels.ush, BRDF.ush, custom shading model, GBuffer CustomData, custom material output pins, toon/NPR in the deferred renderer, Lumen/VSM compatibility. 中文触发：修改引擎源码/自定义着色模型/延迟渲染/引擎魔改。Needs an ADR.
user-invocable: true
metadata:
  argument-hint: '[shading model or engine shader question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-engine-shader-modification/SKILL.md
---

> **DSH invocation:** `/ue-engine-shader-modification [shading model or engine shader question]`

# Modifying Unreal Engine's own shading source

## Activation / 何时用

- **仅在下级手段全部不够时** —— 这是 TA 权限阶梯的**第 5 级**（材质 → 后处理 → SVE → RDG compute → **改引擎**）
- Trigger —— 需要新的 ShadingModel、改 GBuffer 打包、改 BRDF 本身
- Trigger —— 维护引擎 fork 的风格化改动

**不适用**：能用材质/后处理材质表达的 → 别来这里；需要独立 render pass 的 → `ue-scene-view-extension`；纯 compute → `ue-rdg-compute-shaders`。

**升到本级必须先写明「为何插件级不可行」**（<STUDIO>/STUDIO.md 硬性要求）。


## What this is for, and when NOT to

This skill is for changing **the engine's own shading** — editing the `.ush`/`.usf`
under `Engine/Shaders/Private` (and the C++/editor code behind them) so the
deferred renderer lights pixels differently: adding a custom shading model,
new material output pins, non-photoreal/toon shading woven into the lighting,
retroreflection, or any effect that must alter the BRDF and G-buffer themselves.

Reach for it only when a plugin pass genuinely cannot express the effect. A
**SceneViewExtension** (see `ue-scene-view-extension`) can read the G-buffer and
composite on top, but it cannot change how the engine's own lighting loop shades
a surface, cannot add a real material pin, and cannot repack the G-buffer. When
you need *those*, you are modifying engine source — and you are taking on real
cost: a source build (usually), per-version breakage, and a maintenance burden.
So first ask honestly whether a post-process/SVE pass or a material could do it.
If yes, do that instead. This skill is for when the answer is no.

## The three approaches, from cheapest to most invasive

There is a spectrum. Pick the least invasive one that can express your effect —
each step up buys capability at a steep cost in build complexity and maintenance.

| Approach | Needs source build? | What it costs | What it buys |
|----------|--------------------|---------------|--------------|
| **A. Drop-in `.ush` override** | No — works on a binary/installed engine | Sacrifices an existing shading model; limited to existing G-buffer channels | Fastest possible custom lighting; ship a single file |
| **B. Custom shading model patch** | Yes | A source build + a patch across ~25 files | A *real* new shading model with its own material pins; nothing sacrificed |
| **C. Full engine fork** | Yes (you maintain the branch) | Ongoing merge/maintenance, distribution tooling | Deep renderer integration (NPR into the deferred pipeline) staying compatible with Lumen/VSM/RT shadows |

The `UnrealEngineRetroreflections` project ships **A and B side by side** for the
same effect — a perfect study in the tradeoff. `MooaToon` is a production **C**.
Details for each are in the reference files; the essentials and the decision are
below.

## Approach A: drop-in `.ush` that hijacks an existing shading model

The trick: the engine already dispatches lighting per shading model in
`Engine/Shaders/Private/ShadingModels.ush`:

```hlsl
switch (GBuffer.ShadingModelID)
{
    case SHADINGMODELID_DEFAULT_LIT:  ...
    case SHADINGMODELID_CLEAR_COAT:   return ClearCoatBxDF(GBuffer, N, V, L, Falloff, NoL, AreaLight, Shadow);
    // ...
}
```

You don't add a shading model — you **rewrite what an existing one computes** and
**smuggle your parameters through that model's G-buffer channels**. The
Retroreflection drop-in replaces the body of `ClearCoatBxDF` with a
retroreflection BRDF and reads its inputs from the Clear Coat custom data:

```hlsl
FDirectLighting ClearCoatBxDF( FGBufferData GBuffer, half3 N, half3 V, half3 L, float Falloff, float NoL, ... )
{
    const float ClearCoat          = GBuffer.CustomData.x;   // now: retroreflection MASK
    const float ClearCoatRoughness = max(GBuffer.CustomData.y, 0.02f);  // now: depth / intensity
    // ... retroreflection lighting instead of clear coat ...
}
```

On the material side the user sets the shading model to **Clear Coat** and drives
the effect through the repurposed pins (Clear Coat = mask, Clear Coat Roughness =
depth). No C++ changes, no source build — drop the file into
`Engine/Shaders/Private/ShadingModels.ush` of any binary engine.

The price: **you lose the real Clear Coat**, and you can only pass as much data as
fits in that model's existing `CustomData` channels. This is a "走私 / smuggle"
technique — great for a self-contained effect you can ship as one file, wrong if
you need Clear Coat too or need more parameters than the channels hold. See
`references/drop-in-shading-model-override.md`.

## Approach B: a real custom shading model (source patch)

When you need a genuine new model with its own pins and no sacrifice, you add one
— but a shading model is not one file. Adding "Retro-reflective" as a first-class
model touches the whole chain, and knowing the surface up front is most of the
battle:

- **The enum**, in `EngineTypes.h` and `SceneTypes.h` (and `ShadingCommon.ush`
  as `SHADINGMODELID_*`).
- **G-buffer pack/unpack** in `DeferredShadingCommon.ush` — where your custom
  data is written and read.
- **The BRDF** in `ShadingModels.ush` (your `...BxDF`) and its material glue in
  `ShadingModelsMaterial.ush`.
- **Material output pins** — `Material.h`/`Material.cpp`,
  `HLSLMaterialTranslator.cpp`, `MaterialExpressions.cpp`,
  `MaterialTemplate.ush`, `Definitions.usf` — to expose e.g. "Retroreflection
  Mask" / "Retroreflection Depth" on the material node.
- **Editor UI** — `MaterialEditor.cpp`, `MaterialGraph.cpp`, the Pixel Inspector.

Maintain it as a **git patch** against a specific engine version (the
Retroreflection repo ships `.patch`/`.diff` files per version), because these
files churn between releases. See `references/custom-shading-model-patch.md` for
the file-by-file map.

## Approach C: a maintained engine fork

"In-renderer" is a spectrum, and most anime/NPR titles do *not* need a fully
divergent fork. There are two rungs here:

- **Scoped source patch (usually enough).** Add a toon shading model and a few
  targeted edits inside the deferred lighting so direct light gets ramp-quantized
  against the engine's *real* Virtual Shadow Map output while Lumen's indirect
  diffuse stays smooth (the anti-flat fill). Package it as a patched/precompiled
  engine plus a plugin for distribution. This is how many shipped anime-styled UE
  games do it — a bounded set of engine edits maintained as a patch (see Approach
  B), *not* a permanently diverged codebase. Reach here first for "toon that
  respects Lumen."
- **Maintained fork (only for the most pervasive looks).** When stylization must
  pervade outlines, translucency, AA/velocity, and exposure throughout the
  pipeline — not just the BRDF — you end up maintaining a real branch, the
  `MooaToon` scale: rebased onto each engine release and distributed via
  installer/update scripts and precompiled binaries. It stays compatible with
  Lumen/VSM/RT shadows precisely because it lives in the `DeferredShadingRenderer`,
  but it is a project unto itself.

Pick the scoped patch unless the look genuinely spills beyond shading into the
rest of the frame. See `references/engine-fork-integration.md`.

## Safety and survival rules (all approaches)

Engine-source edits are uniquely easy to get catastrophically wrong, so:

- **Back up the original file before touching it.** For a drop-in, copy the stock
  `ShadingModels.ush` aside first — this is your only undo on a binary engine.
- **Version-lock everything.** These shader/C++ files change between engine
  versions; a patch or drop-in for 5.0 will not cleanly apply to 5.3 or the
  `ue5-main` branch. Track exactly which engine version each artifact targets, and
  re-verify on every upgrade.
- **Prefer a patch/fork over hand-edits for anything C++.** A `git` patch is
  reviewable, re-appliable, and portable; ad-hoc edits to an installed engine are
  unrecoverable and unshareable.
- **Expect full shader recompiles.** Editing core `.ush` (BRDF, ShadingModels,
  DeferredShadingCommon) invalidates large parts of the shader cache; the first
  launch after a change is slow.
- **Isolate and document the change surface** so the next engine upgrade has a
  map. The reference files here are structured to be exactly that map.

## Verification Checklist

- [ ] 已书面说明**为何插件级（材质 / SVE / RDG）不可行** —— 这是升到本级的前置条件
- [ ] 改动前备份了原始文件；C++ 改动以 `git` patch 或 fork 形式管理，不是就地手改
- [ ] 逐一记录了改动的引擎源文件路径，形成可复查的 change surface 文档
- [ ] 枚举、GBuffer 打包/解包、BRDF、材质输出引脚、编辑器 UI **五处都改齐**（漏一处就是半可用的 shading model）
- [ ] 版本锁定：记录了改动针对的引擎版本与 commit
- [ ] **Lumen / Virtual Shadow Maps / 光线追踪阴影兼容性已验证**（<STUDIO>/STUDIO.md 硬性要求）
- [ ] 已预期并安排了全量 shader 重编译的时间成本
- [ ] ADR 已记录（引擎改动属于必须留档的架构决策）


## Reference files

- `references/drop-in-shading-model-override.md` — the Clear Coat hijack in
  detail: which channels carry what, the material setup, and the caveats.
- `references/custom-shading-model-patch.md` — the file-by-file surface of adding
  a real shading model, and how to keep it as a version-locked patch.
- `references/engine-fork-integration.md` — forking for deep NPR/renderer work,
  staying compatible with Lumen/VSM/RT shadows, and the distribution/maintenance
  workflow.
- `references/project-map.md` — which reference project demonstrates each approach.

## Related skills

- **`ue-scene-view-extension`** — try this first. A plugin pass that reads the
  G-buffer and composites avoids all engine-source cost; only escalate here when
  it genuinely can't change the lighting you need to change.
- **`ue-rdg-compute-shaders`** — for standalone GPU work that doesn't touch the
  engine's shading at all.
