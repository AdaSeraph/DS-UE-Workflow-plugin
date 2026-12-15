---
name: ue-thirdparty-library
description: Integrate prebuilt native C/C++ libraries as a plugin. Triggers on ModuleType.External, PublicAdditionalLibraries, PublicDelayLoadDLLs, RuntimeDependencies, DLL copy, Windows.h conflicts, missing DLL after packaging. 中文触发：第三方库/DLL 封装/静态库/动态库/SDK 接入/打包丢 DLL。
user-invocable: true
metadata:
  version: 1.0.0
  engine: UE 5.8.1 (source-verified)
  provenance: XG-UE-Cpp-Course-Skill (UE 5.4) — see docs/engine-reference/unreal/xg-course-distillation.md
  upstream-license: Studio-authored/owned work; published under MIT in this DSH plugin (rights confirmed by AdaSeraph, 2026-12-15).
  argument-hint: '[third-party library question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-thirdparty-library/SKILL.md
---

> **DSH invocation:** `/ue-thirdparty-library [third-party library question]`

# UE 第三方原生库封装 / Third-Party Native Library Integration

把一个预编译好的 C/C++ 库（厂商 SDK、编解码库、硬件驱动）接进 UE，正确做法是
**拆成两个 module 的插件**：External module 只负责"指向二进制"，Internal module 负责"用它"。

The correct shape is a plugin with **two modules**: an External module that points at the prebuilt
binaries, and an Internal module that consumes them and exposes a UE-friendly API.

`ue-module-build-system` 管的是普通 module/Build.cs；本 skill 只管**接入预编译二进制**这一件事。

## Activation / 何时用

- Trigger —— 引入第三方原生库（.lib / .dll / .so / .dylib）到 UE 模块
- Trigger —— External module 的 `Build.cs`、运行时依赖拷贝、显式 DLL 加载
- Trigger —— `Windows.h` 宏冲突、打包后找不到 DLL

**不适用**：UE 插件（非原生库）→ `ue-module-build-system`。**若要 vendor UnLua，这个 skill 与 `ue-unlua` 一起用**（UnLua 自带 Lua 第三方源码）。


## 目录结构 / Directory layout

```
Plugins/MyVendorLib/
├── MyVendorLib.uplugin              ← 只声明 Internal module
├── Resources/Icon128.png
└── Source/
    ├── MyVendorLib/                 ← Internal：正常编译的 UE 代码
    │   ├── MyVendorLib.Build.cs
    │   ├── Public/MyVendorLibBPLibrary.h
    │   └── Private/MyVendorLib.cpp
    └── ThirdParty/
        └── MyVendorLibrary/         ← External：只指路，不编译
            ├── MyVendorLibrary.Build.cs
            ├── include/vendor_api.h
            ├── Win64/vendor.lib
            ├── Win64/vendor.dll
            └── Linux/libvendor.so
```

| Module | `Type` | 作用 |
|---|---|---|
| External | `ModuleType.External` | 告诉 UBT：**别编译源码**，只提供 include 路径和链接项 |
| Internal | 默认（`CPlusPlus`） | 正常编译，`#include` 厂商头文件，包一层 `UFUNCTION` |

`ModuleType.External` 定义在 `ModuleRules.cs:118`。`.uplugin` 里**只写 Internal module** ——
External 会作为依赖被自动发现。

## External module 的 Build.cs

```csharp
using System.IO;
using UnrealBuildTool;

public class MyVendorLibrary : ModuleRules
{
    public MyVendorLibrary(ReadOnlyTargetRules Target) : base(Target)
    {
        Type = ModuleType.External;      // ❗ 关键：不编译源码

        PublicSystemIncludePaths.Add(Path.Combine(ModuleDirectory, "include"));

        if (Target.Platform == UnrealTargetPlatform.Win64)
        {
            PublicAdditionalLibraries.Add(
                Path.Combine(ModuleDirectory, "Win64", "vendor.lib"));

            // 延迟加载：首次调用函数时才载入 DLL
            PublicDelayLoadDLLs.Add("vendor.dll");

            // 打包时把 DLL 带上
            RuntimeDependencies.Add(
                "$(BinaryOutputDir)/vendor.dll",
                Path.Combine(ModuleDirectory, "Win64", "vendor.dll"));
        }
        else if (Target.Platform == UnrealTargetPlatform.Linux)
        {
            PublicAdditionalLibraries.Add(
                Path.Combine(ModuleDirectory, "Linux", "libvendor.so"));
            RuntimeDependencies.Add(
                "$(BinaryOutputDir)/libvendor.so",
                Path.Combine(ModuleDirectory, "Linux", "libvendor.so"));
        }
    }
}
```

用 `PublicSystemIncludePaths` 而不是 `PublicIncludePaths` —— 前者让编译器把厂商头文件当系统头，
**厂商头里的警告不会被当成 error**（UE 默认 warnings-as-errors，厂商头几乎必炸）。

Use `PublicSystemIncludePaths`: it suppresses vendor-header warnings that UE's
warnings-as-errors would otherwise turn into build failures.

### RuntimeDependencies 的两参数形式

```csharp
// ✅ 推荐：源 → 目标，UBT 负责拷贝
RuntimeDependencies.Add("$(BinaryOutputDir)/vendor.dll", SourceDllPath);

// ⚠️ 单参数形式只"声明依赖"，不做拷贝 —— 需要自己保证文件已在那
RuntimeDependencies.Add("$(PluginDir)/Binaries/ThirdParty/vendor.dll");
```

老教程里常见的「在 Build.cs 里手写 `File.Copy` 拷 DLL」现在**不需要**了 ——
两参数版 `RuntimeDependencies.Add` 让 UBT 处理拷贝，既支持增量构建也支持打包。
手写 `File.Copy` 的问题是：只在 Build.cs 被重新求值时执行，清了 Binaries 后不一定重跑。

可用的路径变量：`$(BinaryOutputDir)`、`$(PluginDir)`、`$(EngineDir)`、`$(ProjectDir)`、`$(TargetOutputDir)`。

## Internal module 的 Build.cs

```csharp
public class MyVendorLib : ModuleRules
{
    public MyVendorLib(ReadOnlyTargetRules Target) : base(Target)
    {
        PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;

        PublicDependencyModuleNames.AddRange(new string[]
        {
            "Core", "CoreUObject", "Engine",
            "Projects",             // IPluginManager 需要
            "MyVendorLibrary",      // ← External module
        });
    }
}
```

**厂商类型不要出现在 Public 头文件里。** 让 External 只被 `PrivateDependencyModuleNames` 引用是
更干净的做法 —— 下游模块就不会被迫吃到厂商 include 路径。做不到时才用 Public。

## 显式加载 + 友好报错

隐式链接（`.lib` + `DelayLoadDLLs`）保证符号可解析；再加一次显式加载，
可以把「DLL 缺失」从**进程崩溃**降级成**可读的错误提示**：

```cpp
#include "Interfaces/IPluginManager.h"
#include "Misc/Paths.h"
#include "HAL/PlatformProcess.h"

void FMyVendorLibModule::StartupModule()
{
    const TSharedPtr<IPlugin> Plugin = IPluginManager::Get().FindPlugin(TEXT("MyVendorLib"));
    if (!Plugin.IsValid()) { return; }

    const FString DllPath = FPaths::Combine(
        Plugin->GetBaseDir(), TEXT("Binaries/ThirdParty/Win64/vendor.dll"));

    DllHandle = FPlatformProcess::GetDllHandle(*DllPath);
    if (!DllHandle)
    {
        UE_LOG(LogTemp, Error, TEXT("Failed to load vendor.dll from %s"), *DllPath);
    }
}

void FMyVendorLibModule::ShutdownModule()
{
    if (DllHandle)
    {
        FPlatformProcess::FreeDllHandle(DllHandle);
        DllHandle = nullptr;
    }
}
```

| 方式 | 失败表现 | 何时用 |
|---|---|---|
| 隐式（`.lib` 链接） | **进程直接崩**，没有提示 | 符号必须可解析时 |
| 隐式 + `PublicDelayLoadDLLs` | 首次调用才崩 | 默认组合 |
| 显式 `GetDllHandle` | 返回 null，可给友好提示 | 需要优雅降级 |

## Windows.h 宏冲突 / Macro conflicts

厂商头文件间接 `#include <Windows.h>` 时，`TEXT`、`UI`、`min`/`max` 等宏会和 UE 打架。
**必须**用平台类型隔离宏包起来：

```cpp
#include "Windows/AllowWindowsPlatformTypes.h"
#include "Windows/PreWindowsApi.h"
#include "vendor_api.h"
#include "Windows/PostWindowsApi.h"
#include "Windows/HideWindowsPlatformTypes.h"
```

头文件名是 **`AllowWindowsPlatformTypes.h` / `HideWindowsPlatformTypes.h`**
（`Runtime/Core/Public/Windows/`）—— 不是 `AllowPlatformTypes.h`，也**不存在**
`PushAllowPlatformFile` / `PopAllowPlatformFile` 这种 API（老教程里的常见讹传）。

跨平台代码里用 `THIRD_PARTY_INCLUDES_START` / `THIRD_PARTY_INCLUDES_END` 更省事：

```cpp
THIRD_PARTY_INCLUDES_START
#include "vendor_api.h"
THIRD_PARTY_INCLUDES_END
```

## 常见冲突 / Known clashes

| 冲突 | 症状 | 处理 |
|---|---|---|
| **OpenSSL** | 符号重复定义 / 运行期诡异崩溃 | 引擎自带 OpenSSL。**别再带一份**，改用 `SSL` 模块或让厂商库复用引擎的 |
| **RTTI** | `dynamic_cast` 编不过 | Internal module 里 `bUseRTTI = true;`（`ModuleRules.cs:929`） |
| **异常** | `try/catch` 编不过 | `bEnableExceptions = true;`，仅限包裹厂商调用的那个 module |
| **`bEnableUndefinedIdentifierWarnings`** | 老教程建议设它 | **该属性在 5.8 的 ModuleRules 里已不存在**，写了直接构建失败 |
| **隐式系统库** | `unresolved external symbol` 指向 `WSAStartup`/`CertOpenStore` 等 | 用 `PublicSystemLibraries.Add("ws2_32.lib")` 等补上（不要放进 `PublicAdditionalLibraries`） |
| **MSVC 运行时不匹配** | 链接期 `LNK2038 RuntimeLibrary mismatch` | 厂商库须以 `/MD` 编译；`/MT` 版本无法和 UE 混用，找厂商换 |

## 打包检查清单 / Packaging checklist

- [ ] `RuntimeDependencies` 用了**两参数**形式，且路径变量正确
- [ ] `.uplugin` 的 `PlatformAllowList` 与 Build.cs 里的平台分支一致
- [ ] 清空 `Binaries/` + `Intermediate/` 后完整重建能过（能抓出"只在增量构建下存在"的 DLL）
- [ ] 打出包后到干净机器上跑 —— 开发机上 DLL 可能来自 PATH 而不是包里
- [ ] `Resources/Icon128.png` 存在（缺了会在 Marketplace 校验时被拒）
- [ ] `Type: "Editor"` 的 module 里没有 Runtime 需要的代码
- [ ] Shipping 配置也验过（Development 能过不代表 Shipping 能过）

## 常见错误速查 / Error lookup

| 现象 | 原因 | 修 |
|---|---|---|
| 编辑器启动弹 "Failed to load ..." | Binaries 下没有 DLL | 检查 `RuntimeDependencies`，重建插件 |
| `LNK2019 unresolved external symbol` | 缺 `.lib` 或缺隐式系统库 | 补 `PublicAdditionalLibraries` / `PublicSystemLibraries` |
| `LNK2038 RuntimeLibrary mismatch` | 厂商库用 `/MT` 编的 | 换 `/MD` 版本 |
| 打包阶段 `failed to copy` | `RuntimeDependencies` 路径写错 | 用两参数形式 + `$(BinaryOutputDir)` |
| 运行到某函数才崩 | `DelayLoadDLLs` 生效但 DLL 不在搜索路径 | 显式 `GetDllHandle` 提前验证并报错 |
| 厂商头一堆 warning 变 error | 用了 `PublicIncludePaths` | 改 `PublicSystemIncludePaths` |

## 与其他 skill 的边界 / Boundaries

| 需求 | 去哪 |
|---|---|
| 普通 module / Build.cs / IWYU / 依赖分层 | `ue-module-build-system` |
| Game Feature 插件、模块化 gameplay | `ue-game-features` |
| 把厂商 API 包成蓝图节点 | `ue-cpp-foundations`（UFUNCTION/UPROPERTY 规则） |
| 厂商 SDK 是网络 SDK | `ue-http-json`、`ue-websocket-tcp` |

## Verification Checklist

- [ ] 目录结构符合正文 §目录结构（External module 与 Internal module 分离）
- [ ] `RuntimeDependencies` 用了**两参数形式** —— 单参数形式只声明依赖**不做拷贝**，打包后必然找不到文件
- [ ] DLL 显式加载有失败分支与友好报错，不是加载失败直接崩
- [ ] `Windows.h` 宏冲突按正文 §宏冲突 处理（`THIRD_PARTY_INCLUDES_START/END` 包裹）
- [ ] 已知冲突项（正文 §常见冲突）逐条排查过
- [ ] 打包检查清单（正文 §打包检查清单）全项走过
- [ ] 库的许可证与项目分发方式兼容


## References

- `references/troubleshooting.md` — 链接/加载/打包错误的完整排查树
- 本仓库的来源蒸馏笔记 `<STUDIO>/engine-reference/unreal/xg-course-distillation.md`（其他工程无此文件）— 来源与逐条修正依据
