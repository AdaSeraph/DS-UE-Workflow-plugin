---
name: ue-controlflows
description: Sequence multi-step async work without nested callbacks — the ControlFlows plugin. Triggers on FControlFlow, QueueStep, QueueWait, QueueConcurrentFlows, ContinueFlow, loading/login/init pipelines. 中文触发：异步流程编排/步骤链/回调地狱/加载流程/初始化管线。
user-invocable: true
metadata:
  version: 1.0.0
  engine: UE 5.8.1 (source-verified)
  provenance: XG-UE-Cpp-Course-Skill (UE 5.4) — see docs/engine-reference/unreal/xg-course-distillation.md
  upstream-license: Studio-authored/owned work; published under MIT in this DSH plugin (rights confirmed by AdaSeraph, 2026-12-15).
  argument-hint: '[async flow question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-controlflows/SKILL.md
---

> **DSH invocation:** `/ue-controlflows [async flow question]`

# UE ControlFlows — 异步步骤编排

把「加载配置 → 拉用户信息 → 预热资源 → 进主界面」这种**有顺序、每步都异步**的流程，
写成线性的一串 `QueueStep`，而不是层层嵌套的回调。来自 Lyra，现为独立插件。

Turns "load config → fetch user → warm assets → enter menu" — ordered, each step async — into a
flat chain instead of nested callbacks. Originated in Lyra, now a standalone plugin.

## Activation / 何时用

- Trigger —— 需要把一串异步步骤写成可读的线性流程（加载 → 初始化 → 等待 → 继续）
- Trigger —— 现有代码是回调地狱或层层嵌套的 lambda
- Trigger —— 出现「流程卡住不动、没报错」的症状

**不适用**：单个异步任务（用 `Async`/`TFuture` 即可）→ `ue-async-threading`；有明确状态机语义的 → `ue-state-trees`。步骤少于 3 步时正文 §替代方案里的显式枚举 + Tick 往往更好读。


## 什么时候用 / When to use

| 场景 | 用什么 |
|---|---|
| **有固定顺序的多步异步初始化**（登录、加载、开局流程） | ✅ ControlFlows |
| 单个异步操作 | `ue-async-threading`（`Async` / `AsyncTask`） |
| 需要并行跑一批同类任务并等全部完成 | `QueueConcurrentFlows`，或 `ParallelFor`（同步计算） |
| 游戏内 AI / 角色状态机 | `ue-state-trees` |
| 会来回跳转、没有固定终点的状态 | 状态机，不是 flow |

ControlFlows 解决的是**线性流程**。流程会往回跳时它就不合适了。

## ⚠️ 启用 / Enabling

```json
// YourProject.uproject
"Plugins": [ { "Name": "ControlFlows", "Enabled": true } ]
```

```csharp
// Build.cs
PrivateDependencyModuleNames.Add("ControlFlows");
```

插件位于 `Engine/Plugins/Experimental/ControlFlows/`。虽然 `.uplugin` 里
`"IsExperimentalVersion": false`，它仍在 Experimental 目录下 —— 引擎升级时留意 API 变动。

## ⚠️ 相对老教程的修正 / Corrections

| 常见错误写法 | 5.8 正确写法 | 证据 |
|---|---|---|
| `FControlFlowStatics::Create("FlowName", Owner)` | **参数反了**：`Create(Owner, TEXT("FlowName"))` —— **owner 在前** | `ControlFlowManager.h:16` |
| `QueueStep(Name, [](FControlFlowNodeRef Node, double Value){...})` | 没有 `double Value` 这个参数。异步步签名是 `void(FControlFlowNodeRef)` | `ControlFlow.h:21` |
| 只知道 `QueueStep` / `ExecuteFlow` | 还有 `QueueDelay` / `QueueConcurrentFlows` / `QueueConditionalLoop` / `QueueControlFlowBranch` | `ControlFlow.h:150,222,223` |

`FlowId` 必须非空且**全局唯一** —— `Create` 内部 `ensureMsgf` 会因重复 ID 报错。
同一个 owner 有多个实例时改用 `MakeShared<FControlFlow>()`（头文件注释里明确建议）。

## 核心概念 / Core concepts

`QueueStep` 会**按你传入函数的签名自动推导**这一步是同步还是异步（`ControlFlow.h:39-44`）：

| 你的函数签名 | 推导为 | 行为 |
|---|---|---|
| `void Foo()` | `QueueFunction` | 同步，返回即进入下一步 |
| `void Foo(FControlFlowNodeRef Node)` | `QueueWait` | **异步**，直到 `Node->ContinueFlow()` 才继续 |
| `void Foo(TSharedRef<FControlFlow> Sub)` | `QueueControlFlow` | 子流程 |
| `int32 Foo(TSharedRef<FControlFlowBranch> B)` | `QueueControlFlowBranch` | 分支 |

**加不加第一个 `FControlFlowNodeRef` 参数，就是同步/异步的开关。** 这是这套 API 最核心的设计。

Adding or removing the leading `FControlFlowNodeRef` parameter is the sync/async switch.

## 最小可用例子 / Minimal example

```cpp
#include "ControlFlow.h"
#include "ControlFlowManager.h"
#include "ControlFlowNode.h"

UCLASS()
class UMyBootstrap : public UGameInstanceSubsystem
{
    GENERATED_BODY()
public:
    void RunStartup();

private:
    void LoadConfig(FControlFlowNodeRef Node);   // 异步
    void FetchProfile(FControlFlowNodeRef Node); // 异步
    void EnterMainMenu();                        // 同步
};
```

```cpp
void UMyBootstrap::RunStartup()
{
    // ❗ owner 在前，FlowId 在后
    FControlFlow& Flow = FControlFlowStatics::Create(this, TEXT("MyBootstrap"));

    Flow.QueueStep(TEXT("LoadConfig"),    this, &UMyBootstrap::LoadConfig)
        .QueueDelay(0.5f, TEXT("Breathe"))
        .QueueStep(TEXT("FetchProfile"),  this, &UMyBootstrap::FetchProfile)
        .QueueStep(TEXT("EnterMainMenu"), this, &UMyBootstrap::EnterMainMenu);

    Flow.OnFlowComplete().AddWeakLambda(this, [this]()
    {
        UE_LOG(LogTemp, Log, TEXT("startup done"));
    });

    Flow.OnFlowCancel().AddWeakLambda(this, [this]()
    {
        UE_LOG(LogTemp, Error, TEXT("startup cancelled"));
    });

    Flow.ExecuteFlow();   // ❗ 不调用它什么都不会发生
}

void UMyBootstrap::LoadConfig(FControlFlowNodeRef Node)
{
    Async(EAsyncExecution::ThreadPool, [Node]()
    {
        // ...后台读文件...
        AsyncTask(ENamedThreads::GameThread, [Node]()
        {
            Node->ContinueFlow();     // 回主线程再推进
        });
    });
}

void UMyBootstrap::EnterMainMenu()
{
    // 同步步：没有 Node 参数，返回即自动推进
}
```

`ExecuteFlow()` 的头文件注释原话：**"This needs to be called, otherwise nothing will happen!!"**
（`ControlFlow.h:130`）—— 忘记调用是最常见的"代码没报错但什么都没发生"。

## 完整 API / Full API

```cpp
// 链式排队
Flow.QueueStep(TEXT("Name"), this, &UMyClass::Fn)     // 自动推导同步/异步
    .QueueDelay(1.0f, TEXT("Wait1s"))                 // 纯等待           ControlFlow.h:150
    .QueueConcurrentFlows(TEXT("ParallelBatch"))      // 并行子流程       ControlFlow.h:222
    .QueueConditionalLoop(TEXT("RetryUntilOk"))       // 条件循环         ControlFlow.h:223
    .QueueControlFlowBranch(TEXT("PickPath"));        // 分支             ControlFlow.h:221

// 控制与查询
Flow.ExecuteFlow();                        // 启动
Flow.IsRunning();                          // 是否在跑
Flow.Reset();                              // 清空重来
Flow.CancelFlow();                         // ⚠️ 取消 ALL flows（含父子），见下
Flow.GetCurrentStepDebugName();            // TOptional<FString>，调试用
Flow.NumInQueue();

// 回调（都是 FSimpleMulticastDelegate）
Flow.OnFlowComplete();                     // 全部完成      ControlFlow.h:137
Flow.OnFlowCancel();                       // 被取消        ControlFlow.h:138
Flow.OnNodeComplete();                     // 每步完成      ControlFlow.h:136
```

### `CancelFlow()` 的作用域警告

头文件原话："**Will cancel ALL flows, both child ControlFlows and ControlFlows who owns this Flow.
You've been warned.**"（`ControlFlow.h:140`）

`FControlFlow::CancelFlow()` 会**连父带子全部取消**。只想中止当前这一步时，用节点上的：

```cpp
void UMyBootstrap::FetchProfile(FControlFlowNodeRef Node)
{
    if (!bHasNetwork)
    {
        Node->CancelFlow();     // FControlFlowNode::CancelFlow，作用域是这条流程
        return;
    }
    // ...
}
```

## 常见坑 / Pitfalls

- **忘了 `ExecuteFlow()`** —— 排了一堆步骤，什么都不发生。
- **异步步里既不 `ContinueFlow()` 也不 `CancelFlow()`** —— 流程**永久卡住**，没有超时、没有报错。
  每条异步路径（含错误分支、提前 return）都必须走到其中一个。
- **`ContinueFlow()` 调了两次** —— 会推进两步，跳过一个步骤。加 `bool bContinued` 守卫。
- **在后台线程调 `ContinueFlow()`** —— 下一步会在那个线程执行。所有碰 UObject 的步骤都要先
  `AsyncTask(ENamedThreads::GameThread, ...)` 跳回来。
- **FlowId 重复** —— `ensureMsgf` 报错并复用已有 flow。多实例场景用 `MakeShared<FControlFlow>()`。
- **owner 被 GC 但 flow 还在跑** —— 回调用 `AddWeakLambda(this, ...)`，不要 `AddLambda` 捕获裸 `this`。

### 超时保护 / Timeout guard

框架**不提供**步骤超时。生产环境的异步步建议自带兜底：

```cpp
void UMyBootstrap::FetchProfile(FControlFlowNodeRef Node)
{
    TSharedRef<bool> bDone = MakeShared<bool>(false);

    GetWorld()->GetTimerManager().SetTimer(TimeoutHandle,
        FTimerDelegate::CreateLambda([Node, bDone]()
        {
            if (!*bDone) { *bDone = true; Node->CancelFlow(); }
        }), 10.0f, false);

    DoRequest([Node, bDone](bool bOk)
    {
        if (*bDone) { return; }
        *bDone = true;
        bOk ? Node->ContinueFlow() : Node->CancelFlow();
    });
}
```

## 不用它的替代方案 / Alternatives

不想引 Experimental 插件时，同样的线性异步可以用：

- **`TFuture` 链** —— `Async` 返回 future，`.Next()` 串起来。无插件依赖，但错误处理要自己写。
- **协程**（C++20 / UE5 `UE::Tasks`）—— 语法最干净，但项目要开对应标准。
- **显式状态枚举 + Tick** —— 最土但最可控，步骤少时反而更好读。

步骤 ≤ 3 步时，直接嵌套回调往往比引一个插件更划算。

## 与其他 skill 的边界 / Boundaries

| 需求 | 去哪 |
|---|---|
| `Async` / `AsyncTask` / `FRunnable` / TaskGraph / 线程安全 | `ue-async-threading` |
| AI、角色、可回跳的状态机 | `ue-state-trees` |
| 加载资源本身（软引用、StreamableManager） | `ue-data-assets-tables` |
| 关卡流送 / 无缝切图 | `ue-world-level-streaming` |
| 流程里的网络请求 | `ue-http-json`、`ue-websocket-tcp` |

## Verification Checklist

- [ ] 插件已启用（正文 §启用 的步骤走完，不是假设它默认开）
- [ ] 排完步骤后**真的调了 `ExecuteFlow()`**
- [ ] 每个异步步骤在所有出口路径上都调到了 `ContinueFlow()` 或 `CancelFlow()` —— **漏一条路径 = 永久卡住，无超时无报错**
- [ ] `ContinueFlow()` 有防重入守卫（`bool bContinued`），不会推进两步
- [ ] 后台线程回调里没有直接 `ContinueFlow()`；碰 UObject 的步骤先切回游戏线程
- [ ] FlowId 唯一；多实例场景用 `MakeShared<FControlFlow>()` 而非共享 id
- [ ] 回调用 `AddWeakLambda(this, ...)`，没有裸捕获 `this`
- [ ] 清楚 `CancelFlow()` 取消的是**全部** flow（含父子），用的地方确实是这个意图
- [ ] 长流程有超时保护（正文 §超时保护）


## References

- 本仓库的来源蒸馏笔记 `<STUDIO>/engine-reference/unreal/xg-course-distillation.md`（其他工程无此文件）— 来源与逐条修正依据
