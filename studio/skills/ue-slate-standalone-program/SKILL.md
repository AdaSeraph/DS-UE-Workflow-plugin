---
name: ue-slate-standalone-program
description: Standalone desktop/console tools on UE (Program target). Triggers on TargetType.Program, IMPLEMENT_APPLICATION, GEngineLoop.PreInit, Slate main loop, SCompoundWidget windows, FTabManager. 中文触发：独立程序/独立工具/Slate 独立应用/命令行工具。
user-invocable: true
metadata:
  version: 1.0.0
  engine: UE 5.8.1 (source-verified)
  provenance: XG-UE-Cpp-Course-Skill (UE 5.4) — see docs/engine-reference/unreal/xg-course-distillation.md
  upstream-license: Studio-authored/owned work; published under MIT in this DSH plugin (rights confirmed by AdaSeraph, 2026-12-15).
  argument-hint: '[standalone program question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-slate-standalone-program/SKILL.md
---

> **DSH invocation:** `/ue-slate-standalone-program [standalone program question]`

# UE Slate 独立程序 / Standalone Slate Programs

用 UE 的 Slate 和 Core 写一个**不依赖编辑器、不含 Gameplay 框架**的桌面程序 ——
资产批处理工具、日志分析器、内部管线 GUI。产物是独立 exe，不是 .uproject。

A **Program** target uses UE's Core + Slate without the editor or gameplay framework. The output is
a standalone executable — an asset-batching tool, a log analyzer, an internal pipeline GUI.

## Activation / 何时用

- Trigger —— 要做**独立于编辑器**的 Slate 程序（工具、启动器、批处理 GUI）
- Trigger —— 自定义 `Target.cs` 的 Program 类型、手写 bootstrap 与主循环

**⚠️ 正文 §先确认你真的需要它** —— 绝大多数工具需求用 Editor Utility Widget 就够了，成本低一个数量级。

**不适用**：编辑器内工具 → `ue-editor-tools`；运行时游戏 UI → `ue-ui-umg-slate`。


## ⚠️ 先确认你真的需要它 / Check you actually need this

| 你要的东西 | 正确做法 |
|---|---|
| 编辑器里的面板 / 菜单 / 资产操作 | **`ue-editor-tools`**（Editor Utility Widget / UToolMenus），成本低一个数量级 |
| 游戏内 UI | `ue-ui-umg-slate` |
| 一次性批处理，不要 GUI | **Commandlet**（`UCommandlet`），比 Program 简单得多 |
| 独立发布、不装引擎也能跑的 GUI 工具 | ✅ 本 skill |

独立程序要自己写主循环、自己管初始化顺序、打包要手工裁依赖。
**能用 Editor Utility 解决就别写独立程序。**

## Target.cs

```csharp
// Source/Programs/MyTool/MyTool.Target.cs
using UnrealBuildTool;

public class MyToolTarget : TargetRules
{
    public MyToolTarget(TargetInfo Target) : base(Target)
    {
        Type          = TargetType.Program;
        LinkType      = TargetLinkType.Modular;
        DefaultBuildSettings = BuildSettingsVersion.Latest;
        IncludeOrderVersion  = EngineIncludeOrderVersion.Latest;

        LaunchModuleName = "MyTool";

        bCompileAgainstEngine      = false;   // 不要 Gameplay 框架
        bCompileAgainstCoreUObject = true;    // 要 UObject / 反射
        bCompileAgainstApplicationCore = true;// 要窗口 / 输入
        bCompileWithPluginSupport  = true;

        bIsBuildingConsoleApplication = false; // ❗ GUI 程序：不弹控制台窗口
        bHasExports = false;
    }
}
```

`bIsBuildingConsoleApplication` 是 **TargetRules** 的属性（`TargetRules.cs:1813`），
**不是 ModuleRules** —— 写进 Build.cs 会直接编译失败。老教程常把它放错文件。

`bIsBuildingConsoleApplication` lives on **TargetRules**, not ModuleRules. Putting it in Build.cs
is a compile error.

| 想要 | 设置 |
|---|---|
| GUI 程序（无黑窗） | `bIsBuildingConsoleApplication = false` |
| 命令行工具 | `bIsBuildingConsoleApplication = true` |

## Build.cs

```csharp
public class MyTool : ModuleRules
{
    public MyTool(ReadOnlyTargetRules Target) : base(Target)
    {
        PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;

        PrivateDependencyModuleNames.AddRange(new string[]
        {
            "Core", "CoreUObject", "ApplicationCore",
            "Projects",              // 插件管理
            "Slate", "SlateCore",
            "StandaloneRenderer",    // ❗ 独立程序的渲染后端
            "InputCore",
            "DesktopPlatform",       // 文件/目录选择对话框
        });
    }
}
```

`StandaloneRenderer` 是关键 —— 它提供不依赖 RHI 的 Slate 渲染器。少了它 Slate 起不来。

## 启动序列 / Bootstrap sequence

**顺序不能变。** 每一步都依赖前一步的产物。

```cpp
#include "CoreMinimal.h"
#include "CoreGlobals.h"
#include "LaunchEngineLoop.h"
#include "Modules/ModuleManager.h"
#include "UObject/UObjectBase.h"
#include "StandaloneRenderer.h"
#include "Framework/Application/SlateApplication.h"
#include "Widgets/SWindow.h"

IMPLEMENT_APPLICATION(MyTool, "MyTool");   // ModuleManager.h:1067

int32 RunMyTool(const TCHAR* CommandLine)
{
    // 1. 标记当前线程为 GameThread（CoreGlobals.h:655）
    FTaskTagScope Scope(ETaskTag::EGameThread);

    // 2. 引擎预初始化：模块系统、配置、日志、文件系统
    if (GEngineLoop.PreInit(CommandLine) != 0)
    {
        return -1;
    }

    // 3. 注册反射类型 —— 漏掉这两行，任何 UCLASS 都不可用
    ProcessNewlyLoadedUObjects();                              // UObjectBase.h:682
    FModuleManager::Get().StartProcessingNewlyLoadedObjects(); // ModuleManager.h:460

    // 4. 用独立渲染器初始化 Slate（SlateApplication.h:297）
    FSlateApplication::InitializeAsStandaloneApplication(GetStandardStandaloneRenderer());

    // 5. 高 DPI（SlateApplication.h:332）
    FSlateApplication::InitHighDPI(true);

    // 6. 建窗口
    TSharedRef<SWindow> Window = SNew(SWindow)
        .Title(NSLOCTEXT("MyTool", "Title", "My Tool"))
        .ClientSize(FVector2D(1280, 720))
        [
            SNew(SMyRootWidget)
        ];
    FSlateApplication::Get().AddWindow(Window);

    RunMainLoop();

    // 7. 收尾 —— 顺序同样固定
    FSlateApplication::Shutdown();
    FEngineLoop::AppPreExit();
    FModuleManager::Get().UnloadModulesAtShutdown();
    FEngineLoop::AppExit();
    return 0;
}
```

`InitializeAsStandaloneApplication` 的参数是 **`GetStandardStandaloneRenderer()`**
（`StandaloneRenderer.h:12`）。老教程里写的 `FSlateApplication::Get().GetRenderer()` 是错的 ——
那时 `FSlateApplication` 还没初始化，`Get()` 会崩。

## 主循环 / Main loop

引擎不会替你 Tick，全部自己来：

```cpp
void RunMainLoop()
{
    double LastTime = FPlatformTime::Seconds();
    const float TargetFrameTime = 1.0f / 60.0f;

    while (!IsEngineExitRequested())      // CoreGlobals.h:395
    {
        const double Now = FPlatformTime::Seconds();
        const float DeltaTime = static_cast<float>(Now - LastTime);
        LastTime = Now;

        // ① 核心 ticker：定时器、异步任务回调、模块 tick
        FTSTicker::GetCoreTicker().Tick(DeltaTime);

        // ② 抽取 OS 消息（鼠标/键盘/窗口）
        FSlateApplication::Get().PumpMessages();

        // ③ 布局 + 绘制
        FSlateApplication::Get().Tick();

        // ④ 增量 GC —— 用 UObject 就必须做，否则内存只涨不降
        IncrementalPurgeGarbage(true);

        // ⑤ 让出 CPU，否则单核 100%
        FPlatformProcess::Sleep(FMath::Max(0.f, TargetFrameTime - float(FPlatformTime::Seconds() - Now)));

        GFrameCounter++;
    }
}
```

四个必做项，漏一个就有对应症状：

| 漏掉 | 症状 |
|---|---|
| `FTSTicker::Tick` | 定时器不触发、`AsyncTask` 回调永远不回到主线程 |
| `PumpMessages` | 窗口卡死、点击无响应、系统判定"程序无响应" |
| `IncrementalPurgeGarbage` | 内存持续上涨 |
| `Sleep` | 单核跑满 100% |

关窗退出要显式请求：

```cpp
Window->SetOnWindowClosed(FOnWindowClosed::CreateLambda(
    [](const TSharedRef<SWindow>&) { RequestEngineExit(TEXT("Window closed")); }));
```

## Slate 控件 / Widgets

```cpp
class SMyRootWidget : public SCompoundWidget
{
public:
    SLATE_BEGIN_ARGS(SMyRootWidget) {}
    SLATE_END_ARGS()

    void Construct(const FArguments& InArgs)
    {
        ChildSlot
        [
            SNew(SVerticalBox)
            + SVerticalBox::Slot().AutoHeight().Padding(8)
            [
                SNew(SButton)
                .Text(NSLOCTEXT("MyTool", "Pick", "Choose Folder..."))
                .OnClicked(this, &SMyRootWidget::OnPickFolder)
            ]
            + SVerticalBox::Slot().FillHeight(1.f)
            [
                SAssignNew(LogBox, SScrollBox)
            ]
        ];
    }

private:
    FReply OnPickFolder();
    TSharedPtr<SScrollBox> LogBox;
};
```

`AutoHeight()` = 按内容撑开；`FillHeight(n)` = 按比例吃掉剩余空间。混用时先算 Auto 再分 Fill。

### 文件对话框

```cpp
#include "DesktopPlatformModule.h"

FReply SMyRootWidget::OnPickFolder()
{
    IDesktopPlatform* Desktop = FDesktopPlatformModule::Get();
    if (!Desktop) { return FReply::Handled(); }

    void* ParentHandle = FSlateApplication::Get()
        .FindBestParentWindowHandleForDialogs(SharedThis(this));

    FString Chosen;
    if (Desktop->OpenDirectoryDialog(ParentHandle, TEXT("Select folder"), LastDir, Chosen))
    {
        LastDir = Chosen;
    }
    return FReply::Handled();
}
```

## 长任务不要阻塞主循环 / Never block the loop

主循环单线程。一个耗时 3 秒的遍历 = 窗口卡死 3 秒。两种解法：

### A. 分帧状态机（要显示进度）

```cpp
void FScanJob::Tick(float DeltaTime)
{
    const double Deadline = FPlatformTime::Seconds() + 0.004;  // 每帧最多 4ms

    while (State != EScanState::Done && FPlatformTime::Seconds() < Deadline)
    {
        StepOnce();      // 处理一个目录 / 一个文件
    }
}
```

**按时间预算切，不要按"每帧处理一个"切。** 后者在有 10 万个文件时要跑 10 万帧
（约 28 分钟 @60fps）—— 这是老教程示例的实际问题。

Budget by **time**, not by item count. "One item per frame" takes 100k frames for 100k files.

### B. 后台线程（不需要细粒度进度）

```cpp
Async(EAsyncExecution::ThreadPool, [Path]()
{
    TArray<FString> Result = DoHeavyScan(Path);
    AsyncTask(ENamedThreads::GameThread, [Result = MoveTemp(Result)]()
    {
        UpdateUI(Result);     // 回主线程再碰 Slate
    });
});
```

**Slate 不是线程安全的。** 后台线程里绝不能碰任何 `SWidget`。

## 打包 / Packaging

```bash
Engine\Build\BatchFiles\Build.bat MyTool Win64 Development
```

产物在 `Engine/Binaries/Win64/`。发布时需要手工裁剪依赖：

| 必须保留 | 用途 |
|---|---|
| `Engine/Binaries/Win64/MyTool.exe` + 同目录 DLL | 主程序 |
| `Engine/Content/Slate/` | Slate 默认样式与图标 |
| `Engine/Config/` | 基础配置 |
| `Engine/Shaders/` | StandaloneRenderer 用 |
| `Engine/Content/Internationalization/` | 文本本地化数据 |

**裁完必须在干净机器上验证。** 开发机会从引擎目录兜底找到缺失文件，掩盖问题。
每个引擎版本的最小依赖集不同（如 5.4 起引入了 CEF3 依赖），升级引擎后要重新裁一次。

## 常见坑 / Pitfalls

- **初始化顺序错**：`PreInit` 之前用 `UE_LOG` → 日志系统还没起来，静默丢失。
- **忘了 `ProcessNewlyLoadedUObjects`**：所有 `UCLASS` 反射失效，`NewObject` 崩。
- **`bCompileAgainstEngine = false` 却用了 `AActor`/`UWorld`**：链接失败。Program 里没有 World。
- **`FSlateApplication::Get()` 在初始化前调用**：崩。
- **控制台黑窗关不掉**：`bIsBuildingConsoleApplication` 放到 Build.cs 里了。

## 与其他 skill 的边界 / Boundaries

| 需求 | 去哪 |
|---|---|
| 编辑器面板、菜单、资产右键 | `ue-editor-tools` |
| 游戏内 UI / UMG / CommonUI | `ue-ui-umg-slate`、`ue-umg-ui` |
| `Async` / `FRunnable` / 线程安全 | `ue-async-threading` |
| Target.cs / Build.cs / 链接错误 | `ue-module-build-system` |
| 工具要联网拉数据 | `ue-http-json`、`ue-websocket-tcp` |
| 接入厂商 SDK | `ue-thirdparty-library` |

## Verification Checklist

- [ ] 已确认 Editor Utility Widget / Blutility **确实做不到**（正文 §先确认）
- [ ] `Target.cs` 的 `Type = TargetType.Program`，依赖按正文 §Target.cs 裁剪到最小
- [ ] bootstrap 序列完整（正文 §启动序列），缺任何一步都是启动即崩
- [ ] 主循环里**没有阻塞调用** —— 长任务走分帧状态机（要进度）或后台线程（不要进度）
- [ ] 后台线程的 `FRunnableThread` 用完 `Kill(true)` 后**还 `delete` 了线程对象**
- [ ] 打包按正文 §打包 验证过，依赖 DLL 都在
- [ ] 文件对话框等平台交互在目标平台实测过


## References

- 本仓库的来源蒸馏笔记 `<STUDIO>/engine-reference/unreal/xg-course-distillation.md`（其他工程无此文件）— 来源与逐条修正依据
