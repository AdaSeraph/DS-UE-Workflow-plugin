---
name: ue-scene-view-extension
description: Inject your own render pass into the scene render from a plugin (SceneViewExtension). Triggers on FSceneViewExtensionBase, SubscribeToPostProcessingPass, custom post-process pass, reading the G-buffer, screen-space effects, SceneColor. 中文触发：场景视图扩展/自定义渲染通道/屏幕空间效果/后处理通道/读取 G-Buffer。
user-invocable: true
metadata:
  argument-hint: '[render pass or post-process question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-scene-view-extension/SKILL.md
---

> **DSH invocation:** `/ue-scene-view-extension [render pass or post-process question]`

# UE5 Scene View Extension: custom render passes in the live pipeline

## Activation / 何时用

- **TA 权限阶梯第 3 级** —— 材质/后处理材质表达不了、但还不需要改引擎时的首选
- Trigger —— 需要在渲染管线特定位置插入自定义 pass
- Trigger —— 读 GBuffer / 场景纹理做屏幕空间效果

**不适用**：材质能做的 → 别来；通用 GPU 计算不需要嵌入管线 → `ue-rdg-compute-shaders`；必须改引擎自身光照/GBuffer 行为 → `ue-engine-shader-modification`（升级前须说明本级为何不够）。


## What this is for

A **SceneViewExtension (SVE)** is Unreal's supported hook for running *your own*
code on the render thread at well-defined points inside the frame, with the
engine's own resources handed to you. It is how you add a screen-space effect
(SSGI, SSAO, custom SSR, outline, fog, scanline, color grade) or any pass that
must **read what the engine already rendered** — the G-buffer, scene color,
scene depth — and composite a result back into the frame, *without* forking the
engine or writing a post-process material.

Reach for an SVE when a full-screen **material** can't express the effect:
you need multiple passes, real ray marching, the raw G-buffer, temporal history
across frames, compute shaders, or hardware ray tracing. If you only need to run
a compute shader off to the side and read the result back to the CPU (no scene
inputs), you don't need an SVE at all — see `ue-rdg-compute-shaders`.

## The mental model: three things you must get right

Every SVE-based effect in the wild is the same three moving parts. Almost all
"nothing shows up / it crashes / it works in PIE but not the editor" problems
trace back to one of these being wrong, so get them straight first:

1. **Registration & lifetime** — the SVE is a render-thread object created once
   (usually at engine init or from a subsystem) via
   `FSceneViewExtensions::NewExtension<T>()` and held by a `TSharedPtr`. If you
   never register it, none of your overrides are ever called. If you tear it
   down carelessly, you crash on shutdown. See *Registration* below.

2. **The hook point** — which override you implement decides *when* in the frame
   you run and *what inputs you are handed*. Injecting at the wrong stage is why
   an effect looks blurred (ran before DOF/motion-blur), reads a black G-buffer
   (ran too early), or gets tonemapped twice. See *Choosing where to inject*.

3. **The RDG pass** — inside the hook you build a Render Dependency Graph pass:
   allocate a parameter struct, bind the engine textures you were given plus
   your own, and dispatch a pixel / compute / raster shader. This is standard
   RDG; the recipes live in `references/rdg-pass-recipes.md`.

Keep these three separate in your head. When something breaks, name which of the
three it is before you start editing.

## Minimal end-to-end example

This is the smallest complete effect: a plugin that darkens the frame with a
full-screen pixel pass, injected just before the post-process chain. Everything
else in this skill is a variation on this skeleton. (Grounded in the
`UE5HelloTriangle` and `ue5_custom_ssgi` reference projects — see
`references/project-map.md`.)

**1. Map the plugin's shader folder (module startup).** The engine only finds
`.usf` files under virtual paths you register. Do this in `StartupModule`, and
register the SVE *after* the engine is ready:

```cpp
// MyEffectModule.cpp
#include "Interfaces/IPluginManager.h"
#include "ShaderCore.h"
#include "Misc/CoreDelegates.h"
#include "SceneViewExtension.h"
#include "MyEffectViewExtension.h"

void FMyEffectModule::StartupModule()
{
    // Virtual path "/Plugin/MyEffect" -> <Plugin>/Shaders on disk.
    if (TSharedPtr<IPlugin> Plugin = IPluginManager::Get().FindPlugin(TEXT("MyEffect")))
    {
        const FString ShaderDir = FPaths::Combine(Plugin->GetBaseDir(), TEXT("Shaders"));
        AddShaderSourceDirectoryMapping(TEXT("/Plugin/MyEffect"), ShaderDir);
    }

    // GEngine/renderer must exist before we register, so defer to OnPostEngineInit.
    OnPostEngineInitHandle = FCoreDelegates::OnPostEngineInit.AddLambda([this]()
    {
        ViewExtension = FSceneViewExtensions::NewExtension<FMyEffectViewExtension>();
    });
}

void FMyEffectModule::ShutdownModule()
{
    FCoreDelegates::OnPostEngineInit.Remove(OnPostEngineInitHandle);
    ViewExtension.Reset();   // release the render-thread object
}
```

**2. Declare the global shader** (C++ side of the `.usf`). The parameter struct
is the contract between C++ and HLSL — each `SHADER_PARAMETER*` line has a
matching declaration in the shader:

```cpp
class FMyEffectPS : public FGlobalShader
{
    DECLARE_GLOBAL_SHADER(FMyEffectPS);
    SHADER_USE_PARAMETER_STRUCT(FMyEffectPS, FGlobalShader);

    BEGIN_SHADER_PARAMETER_STRUCT(FParameters, )
        SHADER_PARAMETER_STRUCT_REF(FViewUniformShaderParameters, View)     // camera / depth reconstruction
        SHADER_PARAMETER_STRUCT_INCLUDE(FSceneTextureShaderParameters, SceneTextures) // G-buffer bundle
        SHADER_PARAMETER_RDG_TEXTURE(Texture2D, InSceneColor)
        SHADER_PARAMETER_SAMPLER(SamplerState, InSceneColorSampler)
        SHADER_PARAMETER(float, Darkness)
        RENDER_TARGET_BINDING_SLOTS()  // required for any pass that writes a render target
    END_SHADER_PARAMETER_STRUCT()
};
// (Class, virtual .usf path, entry point, frequency)
IMPLEMENT_GLOBAL_SHADER(FMyEffectPS, "/Plugin/MyEffect/MyEffect.usf", "MainPS", SF_Pixel);
```

**3. Build the pass in the hook.** This uses `SubscribeToPostProcessingPass`,
which lets you *replace* the scene color the rest of post-processing sees by
returning a new texture:

```cpp
void FMyEffectViewExtension::SubscribeToPostProcessingPass(
    EPostProcessingPass PassId, const FSceneView& InView,
    FPostProcessingPassDelegateArray& InOutPassCallbacks, bool bIsPassEnabled)
{
    if (PassId != EPostProcessingPass::Tonemap) return;   // pick your stage (see below)

    InOutPassCallbacks.Add(FAfterPassCallbackDelegate::CreateLambda(
        [](FRDGBuilder& GraphBuilder, const FSceneView& View, const FPostProcessMaterialInputs& Inputs)
        {
            RDG_EVENT_SCOPE(GraphBuilder, "MyEffect");
            FScreenPassTexture SceneColor = Inputs.ReturnUntouchedSceneColorForPostProcessing(GraphBuilder);

            FRDGTextureDesc Desc = SceneColor.Texture->Desc;
            Desc.Flags |= TexCreate_RenderTargetable;
            FRDGTextureRef Output = GraphBuilder.CreateTexture(Desc, TEXT("MyEffectOutput"));

            FMyEffectPS::FParameters* P = GraphBuilder.AllocParameters<FMyEffectPS::FParameters>();
            P->View = View.ViewUniformBuffer;
            P->SceneTextures = CreateSceneTextureShaderParameters(
                GraphBuilder, View, ESceneTextureSetupMode::All);
            P->InSceneColor = SceneColor.Texture;
            P->InSceneColorSampler = TStaticSamplerState<SF_Bilinear, AM_Clamp, AM_Clamp, AM_Clamp>::GetRHI();
            P->Darkness = 0.5f;
            P->RenderTargets[0] = FRenderTargetBinding(Output, ERenderTargetLoadAction::ENoAction);

            TShaderMapRef<FMyEffectPS> PixelShader(GetGlobalShaderMap(View.GetFeatureLevel()));
            FPixelShaderUtils::AddFullscreenPass(
                GraphBuilder, GetGlobalShaderMap(View.GetFeatureLevel()),
                RDG_EVENT_NAME("MyEffect_Fullscreen"), PixelShader, P, SceneColor.ViewRect);

            return FScreenPassTexture(Output, SceneColor.ViewRect);  // hand the modified image onward
        }));
}
```

**4. The shader** (`Shaders/MyEffect.usf`). Engine includes give you the View
uniform, the G-buffer accessors, and depth reconstruction helpers:

```hlsl
#include "/Engine/Public/Platform.ush"
#include "/Engine/Private/Common.ush"
#include "/Engine/Private/DeferredShadingCommon.ush"   // GetScreenSpaceData / G-buffer

Texture2D  InSceneColor;
SamplerState InSceneColorSampler;
float Darkness;

void MainPS(in float4 SvPosition : SV_Position, out float4 OutColor : SV_Target0)
{
    float2 UV = SvPosition.xy * View.BufferSizeAndInvSize.zw;
    float3 Color = InSceneColor.SampleLevel(InSceneColorSampler, UV, 0).rgb;
    OutColor = float4(Color * Darkness, 1.0);
}
```

That is a complete, shippable effect. To make it do something real, swap the
pixel shader body and add the passes you need — the flagship `ue5_custom_ssgi`
project is exactly this skeleton scaled to a 3-pass ray-march + bilateral
denoise + temporal-accumulate pipeline.

## Choosing where to inject (the hook point)

Which override you implement is the single most consequential decision, because
it fixes *when* you run and *what you are given*. There are two families:

- **`SubscribeToPostProcessingPass(PassId, View, InOutPassCallbacks, bIsPassEnabled)`**
  — you add a delegate that runs *around a specific post-process stage*
  (`EPostProcessingPass`). You receive `FPostProcessMaterialInputs` and **return
  an `FScreenPassTexture`**, so this is the natural choice when your effect
  transforms the image and everything downstream should see the result. The
  SSGI sample injects at `BeforeDOF` specifically so its noisy GI is not smeared
  by depth-of-field; a color grade would go at/after `Tonemap`. The exact
  members of `EPostProcessingPass` differ by engine version — open
  `Engine/Source/Runtime/Renderer/Private/PostProcess/PostProcessing.h` for your
  version, and note the delegate signature also changed across 5.x (some
  versions omit the `const FSceneView&` argument).

- **`PrePostProcessPass_RenderThread(GraphBuilder, View, Inputs)`** — runs once,
  right before the post chain, with `FPostProcessingInputs` giving you
  `Inputs.SceneTextures` and the live `SceneColorTexture`. You write **in place**
  (bind SceneColor as a render target with `ELoad`) rather than returning a new
  texture. This is the simplest place to read the finished G-buffer and draw
  over the scene — `UE5HelloTriangle` and `CustomRaytracingShader` use it.

Earlier/other overrides (`SetupViewFamily`, `BeginRenderViewFamily` on the game
thread, `PreRenderView_RenderThread`, `PreRenderViewFamily_RenderThread`) run
before the G-buffer exists and are for setup, not for reading the shaded scene.
The full catalog — every override, the stage it fires at, the inputs it hands
you, and when to pick it — is in `references/hook-points.md`. **Read that file
before choosing**, because picking the hook is where most designs go wrong.

## Registration & lifetime

The SVE only does anything once it is registered, and it must outlive the frames
it runs in but be released cleanly. Two robust patterns from the reference
projects:

- **Module-level** (effect is always on): create it in `OnPostEngineInit` and
  `Reset()` it in `ShutdownModule`, as in the minimal example above.
- **Subsystem/component-level** (effect toggles with gameplay or an actor): a
  `UEngineSubsystem`/`UWorldSubsystem` or component creates it in `Initialize`
  and releases it in `Deinitialize`.

Two lifetime rules that prevent the common crashes:

- **Gate activation, don't gate creation.** Keep the SVE alive and cheaply
  no-op when idle rather than creating/destroying it per toggle. Override
  `IsActiveThisFrame_Internal(Context)` to bail on views you don't want (the
  SSGI sample returns false when the viewport has zero size, which keeps it out
  of thumbnail/utility views). Runtime on/off is best done with a console
  variable checked inside the hook.
- **Tear down on the render thread.** On shutdown, neutralize the extension's
  `IsActiveThisFrameFunctions` (so it can't be gathered mid-flight), then
  `Reset()` the shared pointer inside an `ENQUEUE_RENDER_COMMAND` and
  `FlushRenderingCommands()` before your owning object dies. `UE5HelloTriangle`'s
  subsystem shows the full, safe teardown.

## Build.cs and the Renderer/Private caveat

Your module needs the rendering modules:

```csharp
PublicDependencyModuleNames.AddRange(new[] {
    "Core", "CoreUObject", "Engine",
    "RenderCore",   // RDG, shader parameter macros
    "RHI",          // GPU resources
    "Renderer",     // scene textures / G-buffer access
    "Projects"      // IPluginManager for the shader path mapping
});
```

Reading the G-buffer through `FSceneTextureShaderParameters` and friends often
pulls in **private renderer headers**. Projects add
`PrivateIncludePaths.Add(Path.Combine(GetModuleDirectory("Renderer"), "Private"))`
to reach them. This works but is the single biggest source of upgrade pain:
those headers are unstable across engine versions, so a minor engine bump can
break the build. Prefer the public `SceneTextureParameters.h` API where it
covers your needs, isolate any private-header use, and leave a comment so the
next upgrade knows where to look.

## Reading the scene: what the engine hands you

The point of an SVE is the inputs. The usual ones:

- **`FViewUniformShaderParameters View`** — bind `View.ViewUniformBuffer`. Gives
  you the camera matrices and, in the shader, helpers like `View.BufferSizeAndInvSize`
  and `SvPositionToTranslatedWorld` for reconstructing world position from depth.
- **`FSceneTextureShaderParameters SceneTextures`** — the G-buffer bundle
  (base color, normal, roughness, depth…). Build it with
  `CreateSceneTextureShaderParameters(GraphBuilder, View, ESceneTextureSetupMode::All)`
  or `GetSceneTextureShaderParameters(Inputs.SceneTextures)` inside a
  `PrePostProcessPass`. In HLSL, `GetScreenSpaceData(UV)` unpacks it to an
  `FGBufferData`.
- **Scene color** — the current shaded image, either from the pass `Inputs` or
  as an explicit `SHADER_PARAMETER_RDG_TEXTURE` you bind, for sampling hit-point
  radiance or compositing.

`references/rdg-pass-recipes.md` has copy-ready recipes for a full-screen pixel
pass, a from-scratch raster pass (manual PSO + vertex buffer, as in
HelloTriangle), a compute pass writing a UAV, multiple render targets (MRT), and
carrying a texture into next frame as temporal history via
`QueueTextureExtraction`.

## Verifying it works, and debugging when it doesn't

Because SVE code runs on the render thread with no material graph to eyeball,
lean on GPU tooling rather than guesswork:

- Wrap passes in `RDG_EVENT_SCOPE(GraphBuilder, "MyEffect")` and
  `RDG_GPU_STAT_SCOPE(...)` with a `DECLARE_GPU_STAT_NAMED`. Your events then
  show up grouped in **`stat gpu`**, the **GPU Visualizer** (`ProfileGPU` /
  Ctrl+Shift+comma), and **Unreal Insights / RDG Insights**, and in **RenderDoc**
  captures where you can inspect every bound resource and intermediate target.
- Expose tuning and an on/off switch as `TAutoConsoleVariable` (`r.MyEffect.*`,
  `ECVF_RenderThreadSafe`) so you can toggle and A/B without recompiling.

When nothing shows up, walk the three moving parts in order:
1. *Registration* — is the SVE actually created? Log in the hook; if the log
   never prints, `NewExtension` never ran (wrong module load phase, or you
   registered before `OnPostEngineInit`).
2. *Hook/activation* — right override for your engine version? Is
   `IsActiveThisFrame` returning true for this view? Is your CVar on?
3. *The pass* — is the shader `.usf` path in `IMPLEMENT_GLOBAL_SHADER` exactly
   the virtual mapping you registered? A mismatched path fails silently to bind.
   Did you set `RENDER_TARGET_BINDING_SLOTS()` and bind `RenderTargets[0]`?

Common, specific pitfalls: shader edits not taking effect (run with
`-ShaderDeveloperMode` / check shader recompile, and confirm the virtual path);
effect looks blurred or doubled (wrong post-process stage); black G-buffer (hook
runs before base pass); memory climbing every frame (temporal history not keyed
per view / never released — the SSGI sample keys history by `View.GetViewKey()`
and prunes stale views); works in PIE but crashes in a packaged build (private
renderer headers behaving differently, or missing null checks on
`Family->Scene->GetRenderScene()`).

## Verification Checklist

- [ ] 钩子位置选择有理由（`SubscribeToPostProcessingPass` vs `PrePostProcessPass_RenderThread`，见正文 §Choosing where to inject）
- [ ] **门控的是激活而非创建** —— SVE 保持存活并廉价短路，不是反复创建销毁
- [ ] 关闭时在**渲染线程**上做失效处理，没有游戏线程直接销毁渲染资源
- [ ] 生命周期归属明确（模块级常驻 vs 子系统/组件级随玩法开关）
- [ ] `Build.cs` 按正文 §Renderer/Private caveat 配置（访问私有渲染头有额外要求）
- [ ] 读取的场景纹理在目标 pass 处**确实可用**（不同注入点可用资源不同）
- [ ] 与 Lumen / VSM 的交互已验证（风格化 pass 常在此翻车）
- [ ] 渲染 API 已对 `<ENGINE>` 5.8 源码核实


## Reference files

- `references/hook-points.md` — every SVE override and `EPostProcessingPass`
  stage: when it fires, what inputs you get, which to choose. **Read before
  picking a hook.**
- `references/rdg-pass-recipes.md` — copy-ready RDG passes: full-screen pixel,
  from-scratch raster, compute+UAV, MRT, temporal history extraction.
- `references/ray-tracing-passes.md` — hooking hardware ray tracing through an
  SVE: the inline (RayQuery in a pixel shader) vs. full ray-generation pipeline
  paradigms, and TLAS binding.
- `references/project-map.md` — which reference project in this collection
  demonstrates each pattern, so you can point at working code, plus the external
  tutorial knowledge base.

## Related skills

- **`ue-rdg-compute-shaders`** — authoring the shaders you dispatch here, the
  shader-parameter macro system in depth, permutations, and async GPU→CPU
  readback for pure compute work that needs no scene inputs.
- **`ue-engine-shader-modification`** — when a plugin SVE isn't enough and you
  must change the engine's own shading (drop-in `.ush` overrides, custom shading
  models, full renderer forks like MooaToon).
