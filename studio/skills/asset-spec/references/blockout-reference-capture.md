# Using a level blockout as the composition reference for a generation prompt

When the target is a level (or an area) that already has a greybox in the editor, the strongest
composition reference for a concept or key-art prompt is a framed capture of that blockout. This
skill still only **writes prompts** — running an image generator is a separate, always-confirmed
step (`automation_always_ask`).

> **Provenance.** Adapted from `ueboxai/uebox` `resources/skills/ue-ai-render-from-blockout`,
> Apache-2.0, commit `dc7d643`, merged 2026-10-21. Upstream called its own image-generation tool
> directly; here the capture becomes a reference attached to the spec, and generation stays the
> user's call.

## First: AI picture or engine render?

| They want | Signals | Route |
|---|---|---|
| an AI-painted picture | concept art, key art, mood, "效果图", "看看做出来什么感觉" | this reference |
| the engine rendering the real scene | final frames, sequence, Movie Render Queue, EXR, alpha, compositing | a Level Sequence + MRQ render (`ue-sequencer-cinematics`, its editor-workflow reference) |

**Ambiguous → ask, and say the difference:** an AI image is **newly painted**. It matches the
composition and roughly the layout, nothing in it corresponds to an asset in the project, it can't be
composited or re-rendered at another resolution, and the next image won't match this one exactly.

## Frame, capture, attach

1. **Frame the shot** on the blockout actors (select + focus); check the camera actually points at
   them, isn't still moving, and nothing occludes them. An empty or black capture is a framing
   problem — fix it before spending a generation. (`ue5-mcp`, its editor-scene-ops reference.)
2. **Capture the viewport** (a scene capture is fine — no UI needed) and record the image path in the
   spec next to the prompt, labelled as the **composition / layout** reference.
3. Focusing moves the user's editor camera — say so.

## Write the prompt for the result, not the blockout

- Describe what the picture should **become** and explicitly keep the camera, layout and silhouettes
  the user wants preserved. Never describe "grey untextured boxes" as the target appearance.
  - ✓ `weathered limestone hall, warm afternoon sun through high windows, volumetric dust, wide lens, architectural photography`
  - ✗ `a grey box room with some grey box pillars, make it look nice`
- **State the lighting in the prompt.** A greybox is usually lit by whatever the template shipped with;
  its brightness is a baseline only when exposure is locked. Composition, layout, material colour and
  shadow direction in the capture are trustworthy either way.
- Preserve the user's exact wording, counts and constraints; don't add creative requirements to an
  already specific request. The art bible's palette and shape language still govern (Phase 3).

## When the user generates from it

- **One image first** — every call spends credits and a batch multiplies the bill. Look at it, then
  decide; ask before batches or unapproved retries.
- **Iterating:** attach the approved image as the appearance reference and the capture as the layout
  reference, labelling each role; describe only the targeted change and restate the camera / layout /
  identity invariants. A shared seed does not guarantee consistency.
- **Several angles:** frame → capture per angle with the same material, lighting and style text.
- **Check what came back** against the capture — camera, layout, object count. Whether it's good is the
  user's call. A model that is text-to-image only can't take the reference: say so rather than silently
  dropping it.
