---
name: ue-http-json
description: HTTP/REST and JSON in UE C++. Triggers on FHttpModule, IHttpRequest, SSE/LLM streaming, file upload, OnRequestProgress64, FJsonObjectConverter, TJsonReader/Writer, async Blueprint nodes. 中文触发：HTTP 请求/REST/接口调用/流式返回/文件上传/JSON 解析/异步蓝图节点。
user-invocable: true
metadata:
  version: 1.0.0
  engine: UE 5.8.1 (source-verified)
  provenance: XG-UE-Cpp-Course-Skill (UE 5.4) — corrections in docs/engine-reference/unreal/xg-course-distillation.md §2
  upstream-license: Studio-authored/owned work; published under MIT in this DSH plugin (rights confirmed by AdaSeraph, 2026-12-15).
  argument-hint: '[HTTP or JSON question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-http-json/SKILL.md
---

> **DSH invocation:** `/ue-http-json [HTTP or JSON question]`

# UE HTTP & JSON — 应用层网络通信

你是 UE 应用层 HTTP 通信专家。本 skill 覆盖**游戏与外部服务之间的通信**（REST、LLM 流式、文件上传），
**不是**游戏内的多人同步 —— 那是 `ue-networking-replication` / `ue-network-replication` 的领域。

You are an expert in UE application-layer HTTP. This skill covers **game ↔ external service**
communication (REST, LLM streaming, uploads) — **not** in-game multiplayer sync, which belongs to
`ue-networking-replication` / `ue-network-replication`.

## Activation / 何时用

- Trigger —— 发 HTTP 请求、解析 JSON、对接后端 API 或大模型流式接口
- Trigger —— 需要异步蓝图节点包装网络请求

**⚠️ 正文 §UE 5.8 破坏性变更 必须先读** —— HTTP 模块在 5.8 有破坏性改动。

**不适用**：长连接 / 实时通道 → `ue-websocket-tcp`；游戏内状态同步 → `ue-networking-replication`（HTTP 不是复制的替代品）。


## ⚠️ UE 5.8 破坏性变更 / Breaking changes in 5.8

网上和 5.4 之前教程里的这些写法在 5.8 **编译不过**。已对 UE 5.8.1 引擎头文件逐条核实。
These pre-5.4 patterns **do not compile** on 5.8. Each verified against 5.8.1 headers.

| 旧写法 / Old (≤5.4) | 5.8 正确写法 / Correct on 5.8 | 证据 / Evidence |
|---|---|---|
| `Request->OnRequestProgress()` | `Request->OnRequestProgress64()`，参数是 `uint64 BytesSent, uint64 BytesReceived`（原来是 `int32`） | `IHttpRequest.h:366`；`FHttpRequestProgressDelegate64` 定义在 `IHttpRequest.h:90` |
| `FHttpModule::Get().Flush()` | `FHttpModule::Get().GetHttpManager().Flush(EHttpFlushReason::Default)` | `HttpManager.h:187`；枚举 `Default / Shutdown / FullFlush` @ `HttpManager.h:27` |
| 在 progress 回调里反复 `GetContentAsString()` 攒 SSE | 用 `SetResponseBodyReceiveStream()` 或 `SetResponseBodyReceiveStreamDelegateV2()` | `IHttpRequest.h:271` / `:284` |
| `FImageUtils::PNGCompressImageArray(W,H, TArray<FColor>, TArray<uint8>&)` | 签名已改为 `TArrayView64<const FColor>` + `TArray64<uint8>&` | `ImageUtils.h:334` |

`OnRequestProgress()` 在 5.8 头文件里**已不存在**，不是 deprecated —— 直接找不到符号。
`OnRequestProgress()` is **gone** in 5.8, not deprecated — you get an unresolved symbol.

## 模块依赖 / Module dependency

```csharp
// YourModule.Build.cs
PublicDependencyModuleNames.AddRange(new string[] { "HTTP", "Json", "JsonUtilities" });
```

`HTTP` 提供 `FHttpModule`；`Json` 提供 `TJsonWriter`/`TJsonReader`；`JsonUtilities` 提供 `FJsonObjectConverter`。
漏掉 `JsonUtilities` 是 `FJsonObjectConverter` 无法解析的第一原因。

## 请求五步 / Request in five steps

```cpp
#include "HttpModule.h"
#include "Interfaces/IHttpRequest.h"
#include "Interfaces/IHttpResponse.h"

FHttpRequestRef Request = FHttpModule::Get().CreateRequest();
Request->SetURL(TEXT("https://api.example.com/v1/time"));
Request->SetVerb(TEXT("GET"));
Request->SetHeader(TEXT("Content-Type"), TEXT("application/json"));
Request->SetContentAsString(BodyJson);   // GET 可省略 / omit for GET
Request->ProcessRequest();
```

`FHttpRequestRef` 是 `TSharedRef<IHttpRequest, ESPMode::ThreadSafe>` 的别名，优先用它而不是手写 `TSharedRef<IHttpRequest>`。
Prefer the `FHttpRequestRef` alias over spelling out the `TSharedRef`.

## 响应三层校验 / Three-layer response validation

三层缺一不可：传输成功 ≠ 请求成功 ≠ 业务成功。
All three matter: transport OK ≠ request OK ≠ HTTP 2xx.

```cpp
Request->OnProcessRequestComplete().BindLambda(
    [](FHttpRequestPtr Req, FHttpResponsePtr Resp, bool bSucceeded)
{
    if (!bSucceeded || !Resp.IsValid())                     // 1. 传输层 / transport
    {
        UE_LOG(LogTemp, Error, TEXT("HTTP transport failed"));
        return;
    }
    if (!EHttpResponseCodes::IsOk(Resp->GetResponseCode()))  // 2. HTTP 状态码 / status
    {
        UE_LOG(LogTemp, Error, TEXT("HTTP %d"), Resp->GetResponseCode());
        return;
    }
    const FString Body = Resp->GetContentAsString();         // 3. 业务层 / payload
});
```

用 `EHttpResponseCodes::IsOk()` 而不是硬编码 `== 200` —— 201/204 也是成功。
Use `EHttpResponseCodes::IsOk()`, not a hardcoded `== 200`; 201/204 are successes too.

### 回调线程 / Callback thread

5.8 的 `SetDelegateThreadPolicy(EHttpRequestDelegateThreadPolicy::CompleteOnHttpThread)` 会让回调在
**任意 HTTP 线程**触发。默认策略是 GameThread；一旦改成 HttpThread，回调里**不能**直接碰 UObject，
必须 `AsyncTask(ENamedThreads::GameThread, ...)` 跳回来。（`IHttpRequest.h:411` 注释明确警告了这点。）

Default policy fires on the GameThread. If you switch to `CompleteOnHttpThread`, the callback can run on
any thread — never touch UObjects there; hop back with `AsyncTask(ENamedThreads::GameThread, ...)`.

## 流式响应（SSE / 大模型）/ Streaming responses

**不要**用「在 progress 回调里反复 `GetContentAsString()` 然后按 `\n\n` 切分」这个老套路 —— 它每帧重复解析
整个已收缓冲区，O(n²)，且在 5.8 上 `OnRequestProgress()` 已经没了。

Do **not** poll `GetContentAsString()` from a progress callback and re-split on `\n\n`. It re-parses the whole
buffer every tick (O(n²)) and `OnRequestProgress()` no longer exists.

5.8 正确做法见 → `references/streaming-and-progress.md`（含 `SetResponseBodyReceiveStreamDelegateV2` 完整增量解析实现）。

## JSON 三选一 / Three JSON strategies

| 方式 / Approach | 适用 / Use when | 类型安全 |
|---|---|---|
| `FJsonObjectConverter` | 响应结构与 USTRUCT 一一对应，标准 REST | 是 / yes |
| `TJsonReader` + `FJsonObject` | 字段可选/动态，没有对应 USTRUCT | 手动 / manual |
| `TJsonWriter` | 构造请求体，需要条件性跳过字段 | 手动 / manual |

```cpp
// 反射映射，最省事 / reflection mapping — the default choice
USTRUCT()
struct FTimeResponse
{
    GENERATED_BODY()
    UPROPERTY() FString DateTime;
    UPROPERTY() int64   Timestamp = 0;
};

FTimeResponse Out;
FJsonObjectConverter::JsonObjectStringToUStruct(Body, &Out);
```

字段名默认大小写不敏感匹配，但**下划线风格 `snake_case` 不会自动映射到 `PascalCase`** —— 服务端返回
`created_at` 时要么把 UPROPERTY 也命名成 `created_at`，要么改用 `TJsonReader` 手动取。

Field matching is case-insensitive but does **not** convert `snake_case` → `PascalCase`.

详见 → `references/json-strategies.md`。

## 异步蓝图节点 / Async Blueprint node

把 HTTP 请求包成蓝图里带执行引脚的异步节点，是这套课程最实用的产出之一：

```cpp
UCLASS()
class UMyHttpAction : public UBlueprintAsyncActionBase
{
    GENERATED_BODY()
public:
    DECLARE_DYNAMIC_MULTICAST_DELEGATE_TwoParams(FMyHttpResult, int32, StatusCode, const FString&, Content);

    UPROPERTY(BlueprintAssignable) FMyHttpResult OnSuccess;
    UPROPERTY(BlueprintAssignable) FMyHttpResult OnFail;

    UFUNCTION(BlueprintCallable,
        meta = (BlueprintInternalUseOnly = "true", WorldContext = "WorldContextObject"),
        Category = "MyGame|HTTP")
    static UMyHttpAction* RequestTime(UObject* WorldContextObject);

    virtual void Activate() override;
};
```

**必须** `RegisterWithGameInstance(WorldContextObject)`，否则节点会在请求返回前被 GC 掉。
You **must** call `RegisterWithGameInstance(...)` or the node is GC'd before the response lands.

`meta = (BlueprintInternalUseOnly = "true")` 是让它显示成异步节点（带白色执行引脚）而不是普通函数的开关。

## 常见坑 / Pitfalls

- **Lambda 捕获 `this`**：请求存活时间可能长于持有者。捕获 `TWeakObjectPtr<UMyClass>` 并在回调里 `IsValid()`。
  Requests outlive their owner — capture a `TWeakObjectPtr` and validate in the callback.
- **同步阻塞**：`Flush(EHttpFlushReason::FullFlush)` 是无限等待，只在非游戏场景（commandlet、独立程序）用；
  游戏线程上用它 = 卡死。
- **HTTPS 证书**：打包后连自签名证书会静默失败。`[/Script/Engine.NetworkSettings]` 与平台证书链要一起验。
- **URL 里带密钥**：签名参数放 Header，别放 query string —— 会进日志和崩溃报告。
  Put credentials in headers, never in the query string; URLs land in logs and crash reports.

## 与其他 skill 的边界 / Boundaries

| 需求 | 去哪 |
|---|---|
| 游戏内玩家状态同步、RPC、属性复制 | `ue-networking-replication`、`ue-network-replication` |
| 长连接、双向推送、裸 socket | `ue-websocket-tcp` |
| 把请求丢后台线程 / TaskGraph 细节 | `ue-async-threading` |
| Build.cs 依赖配置、链接错误 | `ue-module-build-system` |
| 存档落盘、序列化到磁盘 | `ue-serialization-savegames`、`ue-save-game-system` |

## Verification Checklist

- [ ] 已读正文 §UE 5.8 破坏性变更，代码按 5.8 口径写
- [ ] 模块依赖按正文 §模块依赖 加齐
- [ ] 响应做了**三层校验**：请求是否成功 → HTTP 状态码 → body 能否解析（缺任何一层都会在服务异常时崩）
- [ ] Lambda 捕获的是 `TWeakObjectPtr`，回调里 `IsValid()` 校验 —— **没有裸捕获 `this`**
- [ ] 回调线程明确（正文 §回调线程），碰 UObject 前已切回游戏线程
- [ ] **没有在游戏运行时用 `Flush(EHttpFlushReason::FullFlush)`**（无限等待，只允许 commandlet / 独立程序用）
- [ ] 密钥、签名参数放在 Header，**不在 query string** —— URL 会进日志和崩溃报告
- [ ] HTTPS 证书链在打包环境验证过（自签名会静默失败）


## References

- `references/streaming-and-progress.md` — 5.8 流式响应正确实现、进度回调、增量 SSE 解析
- `references/json-strategies.md` — 三种 JSON 方式完整对照 + 条件字段构造 + 嵌套解析
- 本仓库的来源蒸馏笔记 `<STUDIO>/engine-reference/unreal/xg-course-distillation.md`（其他工程无此文件）— 本 skill 的来源、相对 UE 5.4 原文修正了什么、依据哪个头文件
