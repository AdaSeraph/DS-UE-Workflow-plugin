---
name: ue-websocket-tcp
description: Persistent bidirectional connections in UE C++. Triggers on IWebSocket, FWebSocketsModule, WebSocket server, FSocket, FTcpSocketBuilder, ISocketSubsystem, framing, heartbeat, reconnect, connection threads. 中文触发：WebSocket/长连接/心跳/断线重连/TCP/粘包/自定义协议。
user-invocable: true
metadata:
  version: 1.0.0
  engine: UE 5.8.1 (source-verified)
  provenance: XG-UE-Cpp-Course-Skill (UE 5.4) — see docs/engine-reference/unreal/xg-course-distillation.md
  upstream-license: Studio-authored/owned work; published under MIT in this DSH plugin (rights confirmed by AdaSeraph, 2026-12-15).
  argument-hint: '[WebSocket or TCP question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-websocket-tcp/SKILL.md
---

> **DSH invocation:** `/ue-websocket-tcp [WebSocket or TCP question]`

# UE WebSocket & TCP — 长连接与裸 socket

覆盖**需要服务端主动推送**或**自定义二进制协议**的场景。选型顺序永远是：
能用 HTTP 就别上 WebSocket，能用 WebSocket 就别裸写 TCP。

Covers server-push and custom-protocol scenarios. Always escalate in this order:
HTTP → WebSocket → raw TCP. Each step down costs you framing, heartbeats, and reconnect logic
that the layer above gave you for free.

## Activation / 何时用

- Trigger —— WebSocket 客户端/服务端、裸 TCP、长连接、重连策略
- Trigger —— 需要服务端主动推送（HTTP 轮询不合适）

**⚠️ 正文 §相对 UE 5.4 教程的修正 必须先读** —— 网络模块在 5.8 与旧教程有出入。

**不适用**：请求-响应式 API → `ue-http-json`；游戏状态同步 → `ue-networking-replication`（长连接不是复制的替代品）。


## 选型 / Choosing a transport

| 传输 | 什么时候用 | 你要自己写的 |
|---|---|---|
| HTTP (`ue-http-json`) | 请求-响应、拉取、上传 | 无 |
| **WebSocket 客户端** | 服务端主动推送、聊天、实时字幕、LLM 对话 | 重连、心跳（协议自带分帧） |
| **WebSocket 服务端** | UE 进程本身当服务端（DS 管理、工具联机） | 连接表、心跳、协议 |
| **裸 TCP** | 对接**非** WebSocket 的既有协议（SMTP、私有网关、硬件设备） | **分帧、心跳、重连、字节序，全都要自己写** |
| Replication (`ue-networking-replication`) | 游戏内玩家/Actor 状态同步 | 无（引擎负责） |

裸 TCP 只在「对方协议不是 WebSocket 且不能改」时才选。自研游戏内联机走 replication，不要裸写 TCP。

## ⚠️ 相对 UE 5.4 教程的修正 / Corrections vs pre-5.8 tutorials

已对 5.8.1 头文件核实：

| 常见错误写法 | 5.8 正确写法 | 证据 |
|---|---|---|
| `Socket->Send(BinaryArray, true)` | `Socket->Send(Data.GetData(), Data.Num(), true)` —— **没有** TArray 重载 | `IWebSocket.h:42` `Send(const void*, SIZE_T, bool)` |
| `Server->Init(Port, Protocols, Callback)` | `Server->Init(Port, Callback, BindAddress)` —— 参数是 3 个但**没有 Protocols**，回调在第 2 位 | `IWebSocketServer.h:111` |
| `SoundWave->RawData = FSharedBuffer::Clone(...)`（TTS 播放） | `RawData` 在 `#if WITH_EDITORONLY_DATA` 里，**打包后不存在**；运行时用 `USoundWaveProcedural::QueueAudio()` | `SoundWave.h:943`, `SoundWaveProcedural.h:84` |

## 模块依赖 / Module dependencies

```csharp
// 客户端 / client
PublicDependencyModuleNames.Add("WebSockets");

// 服务端 / server —— 注意这是 Experimental 插件，要先在 .uproject 里启用
PublicDependencyModuleNames.Add("WebSocketNetworking");

// 裸 TCP
PublicDependencyModuleNames.AddRange(new string[] { "Sockets", "Networking" });
```

`WebSocketNetworking` 位于 `Engine/Plugins/Experimental/`，5.8 仍是 Experimental。上线前评估风险。

## WebSocket 客户端 / Client

```cpp
#include "WebSocketsModule.h"
#include "IWebSocket.h"

// 模块必须先加载，否则 Get() 崩
if (!FModuleManager::Get().IsModuleLoaded(TEXT("WebSockets")))
{
    FModuleManager::Get().LoadModule(TEXT("WebSockets"));
}

TSharedPtr<IWebSocket> Socket =
    FWebSocketsModule::Get().CreateWebSocket(TEXT("wss://example.com/stream"));

Socket->OnConnected().AddLambda([]()
{
    UE_LOG(LogTemp, Log, TEXT("connected"));
});

Socket->OnConnectionError().AddLambda([](const FString& Error)
{
    UE_LOG(LogTemp, Error, TEXT("connect error: %s"), *Error);
});

// 三参数：StatusCode, Reason, bWasClean（IWebSocket.h:69）
Socket->OnClosed().AddLambda([](int32 StatusCode, const FString& Reason, bool bWasClean)
{
    UE_LOG(LogTemp, Log, TEXT("closed %d clean=%d"), StatusCode, bWasClean);
});

Socket->OnMessage().AddLambda([](const FString& Message) { /* 文本帧 */ });
Socket->OnBinaryMessage().AddLambda(
    [](const void* Data, SIZE_T Size, bool bIsLastFragment) { /* 二进制帧 */ });

Socket->Connect();
```

### 发送 / Sending

```cpp
Socket->Send(JsonString);                                  // 文本
Socket->Send(Bytes.GetData(), Bytes.Num(), /*bIsBinary=*/true);  // 二进制
```

**没有 `Send(TArray<uint8>, bool)` 重载。** 只有 `Send(const FString&)` 和
`Send(const void*, SIZE_T, bool)`（`IWebSocket.h:34/42`）。

### 生命周期 / Lifetime

`IWebSocket` 是 `TSharedPtr`，不受 GC 管。持有它的 UObject 被销毁时**必须**手动断开，
否则回调会打到已析构对象上：

```cpp
void UMyClient::BeginDestroy()
{
    if (Socket.IsValid())
    {
        Socket->OnMessage().Clear();      // 先解绑
        Socket->OnClosed().Clear();
        if (Socket->IsConnected()) { Socket->Close(); }
        Socket.Reset();
    }
    Super::BeginDestroy();
}
```

**先 `Clear()` 再 `Close()`** —— `Close()` 会同步触发 `OnClosed`，顺序反了就在析构中途回调。

### 重连 / Reconnect

`IWebSocket` **不会**自动重连。生产环境必须自己做指数退避，并且**新建 socket 对象**
（同一个 `IWebSocket` 关闭后不能重用）：

```cpp
void UMyClient::ScheduleReconnect()
{
    RetryDelay = FMath::Min(RetryDelay * 2.f, 30.f);   // 上限 30s
    GetWorld()->GetTimerManager().SetTimer(
        ReconnectHandle, this, &UMyClient::Connect, RetryDelay, false);
}
```

## WebSocket 服务端 / Server

详见 → `references/websocket-server.md`（连接表、心跳超时、双 GUID 会话配对、优雅关闭握手）。

```cpp
#include "IWebSocketNetworkingModule.h"
#include "INetworkingWebSocket.h"

IWebSocketNetworkingModule& Module =
    FModuleManager::LoadModuleChecked<IWebSocketNetworkingModule>(TEXT("WebSocketNetworking"));

TUniquePtr<IWebSocketServer> Server = Module.CreateServer();

// 签名：Init(uint32 Port, FWebSocketClientConnectedCallBack, FString BindAddress = TEXT(""))
const bool bOk = Server->Init(8080,
    FWebSocketClientConnectedCallBack::CreateUObject(this, &UMyServer::OnClientConnected));

// ❗ 必须每帧 Tick，否则收不到任何消息
void UMyServer::Tick(float DeltaTime) { if (Server) { Server->Tick(); } }
```

`Server->Tick()` 漏掉是服务端"连上了但没消息"的头号原因。用 `FTSTickerObjectBase` 或
`UTickableWorldSubsystem` 驱动它。

## 裸 TCP / Raw TCP

```cpp
#include "Sockets.h"
#include "SocketSubsystem.h"
#include "Common/TcpSocketBuilder.h"

FSocket* Socket = FTcpSocketBuilder(TEXT("MySocket"))
    .AsBlocking()
    .WithReceiveBufferSize(64 * 1024)
    .Build();

TSharedRef<FInternetAddr> Addr = ISocketSubsystem::Get(PLATFORM_SOCKETSUBSYSTEM)->CreateInternetAddr();
bool bValid = false;
Addr->SetIp(TEXT("127.0.0.1"), bValid);
Addr->SetPort(2525);

if (bValid && Socket->Connect(*Addr)) { /* connected */ }
```

裸 TCP 有三个**必须**自己处理、漏掉必出线上问题的点，完整实现见
→ `references/tcp-framing-and-threads.md`：

1. **粘包/半包（framing）** —— TCP 是字节流，一次 `Recv` 可能拿到半条消息或两条半消息。
   必须带长度前缀或分隔符，并在缓冲区里攒到完整消息才解析。
2. **UTF-8 字节数 ≠ 字符数** —— `Send(TCHAR_TO_UTF8(*S), S.Len(), Sent)` 在含中文时**发不全**，
   `S.Len()` 是 TCHAR 个数不是 UTF-8 字节数。
3. **线程与 UObject** —— `FRunnable::Run()` 在独立线程，回调里不能碰 UObject。

## 常见坑 / Pitfalls

- **回调线程**：WebSocket 客户端回调在 GameThread；`IWebSocketServer` 回调取决于 Tick 位置；
  裸 TCP 的 `FRunnable` 完全是自己的线程。写之前先确定当前在哪个线程。
- **`FRunnableThread` 泄漏**：`Thread->Kill(true)` 之后**还要 `delete Thread`**，只 `delete Runnable` 会漏。
- **`TArray` 元素引用逃逸**：`AddDefaulted_GetRef()` 拿到的引用在数组扩容后失效，
  绝不能捕获进异步 lambda。
- **端口占用**：`Init()` 返回 false 往往是端口被占，要检查返回值并给出可读错误。
- **打包后 Experimental 插件**：`WebSocketNetworking` 要在 `.uproject` 里显式 `"Enabled": true`。

## 与其他 skill 的边界 / Boundaries

| 需求 | 去哪 |
|---|---|
| REST / 一问一答 / 文件上传 / SSE | `ue-http-json` |
| 玩家位置、属性、RPC 同步 | `ue-networking-replication`、`ue-network-replication` |
| `FRunnable` / TaskGraph / 线程安全细节 | `ue-async-threading` |
| 把连接封成 Subsystem | `ue-cpp-foundations`（Subsystem 生命周期） |
| Build.cs / 插件启用 / 链接错误 | `ue-module-build-system` |

## Verification Checklist

- [ ] 已读正文 §相对 UE 5.4 教程的修正，代码按 5.8 口径写
- [ ] 选型有理由（WebSocket vs 裸 TCP，见正文 §选型）
- [ ] 回调线程明确：WebSocket 客户端回调在 GameThread；`IWebSocketServer` 取决于 Tick 位置 —— 碰 UObject 前确认线程
- [ ] `FRunnableThread` 用完 `Kill(true)` 后**还 `delete` 了线程对象**（只 delete Runnable 会漏）
- [ ] 重连有退避策略与上限，不是无限快速重试
- [ ] 连接生命周期与持有者对象绑定，对象销毁时关闭连接
- [ ] 收发缓冲有大小上限，恶意/异常大包不会打爆内存


## References

- `references/websocket-server.md` — 服务端连接表、心跳、会话配对、优雅关闭
- `references/tcp-framing-and-threads.md` — 分帧、UTF-8 收发、FRunnable 收发线程、安全关闭
- 本仓库的来源蒸馏笔记 `<STUDIO>/engine-reference/unreal/xg-course-distillation.md`（其他工程无此文件）— 来源与逐条修正依据
