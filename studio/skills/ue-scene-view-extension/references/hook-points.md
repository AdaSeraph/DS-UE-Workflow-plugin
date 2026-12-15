# SceneViewExtension hook points

Which override you implement decides *when* in the frame your code runs and
*what resources you are handed*. Pick the hook first; everything else follows.
The overrides fire in roughly frame order below. Signatures shifted across UE5
minor versions — always confirm against `SceneViewExtension.h` and
`Engine/Source/Runtime/Renderer/Private/PostProcess/PostProcessing.h` in *your*
engine.

## Quick chooser

| You want to…                                                    | Use this hook                                   |
|-----------------------------------------------------------------|-------------------------------------------------|
| Transform the image so downstream post-process sees the result  | `SubscribeToPostProcessingPass` (return texture)|
| Read the finished G-buffer and draw over scene color in place   | `PrePostProcessPass_RenderThread`               |
| Run compute/setup that needs the view but not the shaded scene  | `PreRenderView_RenderThread`                    |
| Do per-frame game-thread setup (toggle, gather params)          | `BeginRenderViewFamily`                         |
| Add/adjust the view or its post-process settings before render  | `SetupView` / `SetupViewFamily`                 |
| Skip this extension for certain views (thumbnails, size 0)      | `IsActiveThisFrame_Internal`                    |

## Game-thread setup hooks

These run on the game thread before the render thread does anything. Use them to
read game state and stash it for the render-thread hooks — never touch RDG here.

- **`SetupViewFamily(FSceneViewFamily&)`** / **`SetupView(FSceneViewFamily&, FSceneView&)`**
  — earliest points. Adjust view/post-process settings, cache per-view data.
- **`BeginRenderViewFamily(FSceneViewFamily&)`** — "like a component tick" (the
  SceneVETest sample's own words). Good place to push the latest gameplay-driven
  parameters toward the render thread.

## Activation gate

- **`IsActiveThisFrame_Internal(const FSceneViewExtensionContext& Context) const`**
  — return `false` to make the whole extension skip a view. The SSGI sample uses
  it to ignore viewports with zero size so an editor-only module doesn't error
  on thumbnail/utility views:

  ```cpp
  virtual bool IsActiveThisFrame_Internal(const FSceneViewExtensionContext& Context) const override
  {
      return Context.Viewport && Context.Viewport->GetSizeXY().X > 0
                               && Context.Viewport->GetSizeXY().Y > 0;
  }
  ```

  This is coarse view-level gating. For runtime on/off, prefer a
  `TAutoConsoleVariable` checked inside the pass hook — it's cheaper to reason
  about and leaves the extension registered.

## Render-thread hooks (where the work happens)

### `PreRenderView_RenderThread` / `PreRenderViewFamily_RenderThread`
Run before the base pass — the shaded scene and G-buffer **do not exist yet**.
Use for render-thread setup, allocating persistent resources, or compute that
only needs the view uniform. Do *not* try to read scene color/G-buffer here.

### `PrePostProcessPass_RenderThread(FRDGBuilder&, const FSceneView&, const FPostProcessingInputs&)`
Runs once, immediately before the post-process chain. The G-buffer and scene
color are complete. You get `FPostProcessingInputs`:

- `Inputs.SceneTextures` → build parameters with
  `GetSceneTextureShaderParameters(Inputs.SceneTextures)`.
- `(*Inputs.SceneTextures)->SceneColorTexture` → the live scene color.

You typically **write in place**: bind scene color as a render target with
`ERenderTargetLoadAction::ELoad` and draw over it. This is the simplest hook for
"read the G-buffer, composite something onto the scene." Used by
`UE5HelloTriangle` (draws a triangle into scene color) and
`CustomRaytracingShader` (ray-traced shadow term composited onto scene color).

Cast note: the concrete view is an `FViewInfo` (a private renderer type). Samples
do `const FViewInfo& View = static_cast<const FViewInfo&>(InView);` to reach
`View.ViewRect`, `View.ShaderMap`, ray-tracing handles, etc. That cast is why
these modules add the Renderer `Private` include path (see SKILL.md caveat).

### `SubscribeToPostProcessingPass(EPostProcessingPass PassId, const FSceneView&, FPostProcessingPassDelegateArray&, bool bIsPassEnabled)`
The most flexible hook. Instead of running once, you *subscribe a delegate to a
named post-process stage*. Match on `PassId`, then add a
`FAfterPassCallbackDelegate` lambda. The lambda receives
`(FRDGBuilder&, const FSceneView&, const FPostProcessMaterialInputs&)` and
**returns an `FScreenPassTexture`** — the image the rest of post-processing will
use. This is the right hook when your effect *is* an image transform and
everything downstream should see it.

```cpp
if (PassId == EPostProcessingPass::BeforeDOF)   // stage choice matters — see below
{
    InOutPassCallbacks.Add(FAfterPassCallbackDelegate::CreateLambda(
        [this](FRDGBuilder& GraphBuilder, const FSceneView& View, const FPostProcessMaterialInputs& Inputs)
        {
            FScreenPassTexture SceneColor = Inputs.ReturnUntouchedSceneColorForPostProcessing(GraphBuilder);
            // ... build passes, produce Output ...
            return FScreenPassTexture(Output, SceneColor.ViewRect);
        }));
}
```

Version warning: some engine versions declare this override **without** the
`const FSceneView& InView` parameter
(`SubscribeToPostProcessingPass(EPostProcessingPass, FAfterPassCallbackDelegateArray&, bool)`).
`UE5HelloTriangle` and `SceneVETest` use that shorter form; `ue5_custom_ssgi`
uses the longer one. Copy whichever your engine header declares.

## `EPostProcessingPass` stages

`PassId` selects the moment in the post chain to run *before*. The enum members
vary by version — read your `PostProcessing.h` — but the choice is about
avoiding later passes mangling your output:

- **`BeforeDOF`** — before depth of field. The SSGI sample injects here so its
  1-sample-per-pixel noisy GI is not blurred/bokeh'd by DOF before it is
  denoised. Anything that must stay sharp for later processing goes early.
- **`Tonemap`** — around tonemapping. Color grades, LUTs, and effects that
  should act on tonemapped/display-referred color go at or after here.
- Other members (motion blur, FXAA, visualize passes, SSR input, etc.) exist per
  version. The rule of thumb: inject **after** the passes whose output you need
  as input, and **before** the passes that would corrupt your result.

## Choosing, in one line

If your effect **replaces the image** and downstream should see it →
`SubscribeToPostProcessingPass` at the earliest stage that still has your inputs.
If your effect **reads the G-buffer and draws onto the finished scene once** →
`PrePostProcessPass_RenderThread`. If it's **pre-scene setup/compute** →
`PreRenderView_RenderThread`. Game-state reads → the game-thread hooks.
