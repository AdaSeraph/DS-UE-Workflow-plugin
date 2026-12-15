# Approach C: a maintained engine fork

The most invasive tier: you fork Unreal Engine and change its renderer deeply,
then maintain that fork across releases and distribute it to your team. Reach here
only when the effect is *pervasive* — it restyles the whole lit pipeline — and no
drop-in or single-shading-model patch can express it. Grounded in `MooaToon`, a
production toon-rendering (三渲二 / NPR) solution built as an engine fork.

## First check: do you need a fork, or just a scoped patch?

Before committing to a fork, be sure a **scoped source patch** can't do it. Adding
a toon shading model plus a few targeted edits in the deferred lighting (ramp-
quantizing direct light against the real Virtual Shadow Map output, letting Lumen
indirect stay smooth) is a *bounded* set of engine changes you maintain as a patch
(Approach B) and package as a precompiled engine + plugin. Many shipped anime-
styled UE titles do exactly this. A full fork — below — is only warranted when the
stylization pervades outlines, translucency, AA/velocity, and exposure throughout
the frame, not just the BRDF. Don't fork when a patch suffices.

## Why a fork instead of post-process

The naive way to do toon/NPR is a post-process overwrite on top of the finished
image. It looks flat and, more importantly, fights the engine: it can't cooperate
with global illumination, shadows, or transparency because it runs after them.
`MooaToon` instead weaves stylized shading **into the native
`DeferredShadingRenderer`**, which is precisely why it stays compatible with:

- **Lumen** — controllable GI intensity/blend and reflection intensity, because
  the stylization happens inside the lighting, not after it.
- **Virtual Shadow Maps** and **ray-traced shadows** — including per-light
  stylized self-shadow control and hair shadow width.
- **Forward-shaded translucency**, dithered opacity/translucent shadows, TSR
  anti-aliasing (outline velocity output), correct auto/manual exposure.

That compatibility is the whole payoff of doing it in-renderer, and the whole
reason it's this expensive.

## What "maintaining a fork" actually involves

- **A branched engine.** You hold a branch of UE source with your renderer changes
  and rebase/merge it onto each new engine release. Deep renderer edits conflict
  often, so this is real, recurring work — budget for it.
- **A distribution pipeline.** Team members can't each build a custom engine
  casually, so a fork ships as an **installed build / precompiled engine** plus
  tooling. `MooaToon` provides a suite of scripts for exactly this: install engine
  + project, run precompiled, switch engine/project branches, update, and clean —
  effectively a mini package manager around the fork.
- **Project + engine coupling.** The fork usually pairs a modified engine with a
  project that uses its new material layers/features; both are versioned together.

## When to use it — and the honest warning

Use C only when custom shading is **core to the product's look** and must
cooperate with the engine's lighting/shadow/GI systems, and you can commit to
maintaining the branch. For anything narrower:

- a self-contained look you can ship as one file → Approach A (drop-in),
- a new material with proper pins → Approach B (source patch),
- an effect that only needs to read the G-buffer and composite → a plugin, via
  `ue-scene-view-extension`.

A fork is the highest-capability and highest-cost option; treat the decision to
fork as a long-term commitment, not a one-off change.
