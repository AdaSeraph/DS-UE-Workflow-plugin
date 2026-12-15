> **Provenance.** Ported from `quodsoler/unreal-engine-skills` `skills/ue-materials-rendering/references/global-shaders-rdg.md` 2.0.0 @ `f3742d7` (MIT, © 2025 quodsoler). Record: `<STUDIO>/engine-reference/unreal/ue-ecosystem-merge.md`. **Engine: UNVERIFIED here.** Upstream states these APIs were verified against the UE 5.8 headers; this template has not re-checked them. Apply only up to the project's engine pin (`<STUDIO>/engine-reference/unreal/VERSION.md`, else the `.uproject`): below 5.8, treat a 5.8-only API as absent. Confirm an API against the engine source before relying on it. Not in the code-pipeline Loading Table. Precedence, path conventions and sibling mapping: `overview.md` in this folder. Large file: Grep a heading (`^#`) and read that range.

# Global Shaders and the Render Dependency Graph


For a real HLSL pass, declare a `FGlobalShader` subclass and drive it with the Render Dependency Graph. Build.cs needs `"RenderCore"`, `"RHI"` and `"Projects"`.

```cpp
#include "GlobalShader.h"
#include "ShaderParameterMacros.h"
#include "ShaderParameterStruct.h"

class FMyBlurCS : public FGlobalShader
{
public:
    DECLARE_GLOBAL_SHADER(FMyBlurCS);
    SHADER_USE_PARAMETER_STRUCT(FMyBlurCS, FGlobalShader);

    BEGIN_SHADER_PARAMETER_STRUCT(FParameters, )
        SHADER_PARAMETER(float, Radius)
        SHADER_PARAMETER_RDG_TEXTURE(Texture2D, InputTexture)
        SHADER_PARAMETER_RDG_TEXTURE_UAV(RWTexture2D<float4>, OutputTexture)
    END_SHADER_PARAMETER_STRUCT()
};

IMPLEMENT_GLOBAL_SHADER(FMyBlurCS, "/MyGame/MyBlur.usf", "MainCS", SF_Compute);
```

Passes are added to an `FRDGBuilder` with `GraphBuilder.AddPass(RDG_EVENT_NAME("MyBlur"), Parameters, ERDGPassFlags::Compute, [](FRHICommandList& RHICmdList) { ... })` and submitted with `GraphBuilder.Execute()`. Shader maps come from `GetGlobalShaderMap(EShaderPlatform Platform)`.

The `/MyGame/` virtual path must be registered before shaders compile — do it in the module's `StartupModule`, and give that module `"LoadingPhase": "PostConfigInit"` in the `.uplugin`/`.uproject`; a global shader type registered later hits the "Shader type was loaded too late" `checkf` (`Shader.cpp:315`). The usual `Default` phase is too late:

```cpp
#include "Interfaces/IPluginManager.h"   // "Projects" module
#include "ShaderCore.h"                  // RenderCore; AddShaderSourceDirectoryMapping(const FString& VirtualShaderDirectory, const FString& RealShaderDirectory)

void FMyGameModule::StartupModule()
{
    const FString ShaderDir = FPaths::Combine(
        IPluginManager::Get().FindPlugin(TEXT("MyGame"))->GetBaseDir(), TEXT("Shaders"));   // plugin module; for a game module use FPaths::ProjectDir()
    AddShaderSourceDirectoryMapping(TEXT("/MyGame"), ShaderDir);
}
```
