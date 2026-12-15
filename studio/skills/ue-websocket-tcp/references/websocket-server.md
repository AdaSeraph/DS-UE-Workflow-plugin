# UE 作为 WebSocket 服务端 / UE as a WebSocket Server

UE 5.8.1。API 对 `Engine/Plugins/Experimental/WebSocketNetworking/Source/WebSocketNetworking/Public/` 逐条核实。

> **Experimental 警告**：该插件在 5.8 仍位于 `Plugins/Experimental/`。它基于 libwebsockets，
> 适合内部工具、DS 管理、编辑器联动；面向公网玩家的服务端请评估后再上。

---

## 1. 启用 / Enabling

```json
// YourProject.uproject
"Plugins": [
    { "Name": "WebSocketNetworking", "Enabled": true }
]
```

```csharp
// Build.cs
PublicDependencyModuleNames.Add("WebSocketNetworking");
```

---

## 2. 三个接口的分工 / The three interfaces

| 类型 | 头文件 | 职责 |
|---|---|---|
| `IWebSocketNetworkingModule` | `IWebSocketNetworkingModule.h` | 工厂，`CreateServer()` |
| `IWebSocketServer` | `IWebSocketServer.h` | 监听、接受连接、整体 Tick |
| `INetworkingWebSocket` | `INetworkingWebSocket.h` | **单条连接**，收发与回调 |

课程原文里写的 `FWebSocket*` / `FWebSocketClient*` 在 5.8 不存在 —— 单连接类型是
**`INetworkingWebSocket*`**（`WebSocketNetworkingDelegates.h:17`）。

---

## 3. 最小可用服务端 / Minimal server

```cpp
#include "IWebSocketNetworkingModule.h"
#include "IWebSocketServer.h"
#include "INetworkingWebSocket.h"

UCLASS()
class UMyWsServer : public UTickableWorldSubsystem
{
    GENERATED_BODY()
public:
    virtual void Initialize(FSubsystemCollectionBase& Collection) override;
    virtual void Deinitialize() override;
    virtual void Tick(float DeltaTime) override;
    virtual TStatId GetStatId() const override
    { RETURN_QUICK_DECLARE_CYCLE_STAT(UMyWsServer, STATGROUP_Tickables); }

private:
    void OnClientConnected(INetworkingWebSocket* Socket);

    TUniquePtr<IWebSocketServer> Server;
    TArray<INetworkingWebSocket*> Clients;   // 裸指针：所有权在 Server
};
```

```cpp
void UMyWsServer::Initialize(FSubsystemCollectionBase& Collection)
{
    Super::Initialize(Collection);

    IWebSocketNetworkingModule& Module =
        FModuleManager::LoadModuleChecked<IWebSocketNetworkingModule>(TEXT("WebSocketNetworking"));

    Server = Module.CreateServer();

    // SetNetworkProtocol 必须在 Init 之前（IWebSocketServer.h:126）
    Server->SetNetworkProtocol(IWebSocketServer::ENetworkProtocol::IPv4);

    const bool bOk = Server->Init(
        8080,
        FWebSocketClientConnectedCallBack::CreateUObject(this, &UMyWsServer::OnClientConnected),
        /*BindAddress=*/TEXT("127.0.0.1"));   // 留空 = 监听所有网卡

    if (!bOk)
    {
        UE_LOG(LogTemp, Error, TEXT("WS server Init failed — port in use?"));
        Server.Reset();
    }
}

void UMyWsServer::Tick(float DeltaTime)
{
    if (Server) { Server->Tick(); }   // ❗ 漏掉 = 永远收不到消息
}

void UMyWsServer::Deinitialize()
{
    Clients.Empty();
    Server.Reset();      // TUniquePtr 析构即关闭监听
    Super::Deinitialize();
}
```

`Init()` 返回 `bool`，**必须检查**。返回 false 最常见原因是端口被占用，不检查的话表现成
「服务端起来了但没人能连上」。

---

## 4. 单连接回调 / Per-connection callbacks

连接回调里给每条连接单独挂 4 个回调（`INetworkingWebSocket.h:16-19`）：

```cpp
void UMyWsServer::OnClientConnected(INetworkingWebSocket* Socket)
{
    if (!Socket) { return; }

    const FString Peer = Socket->RemoteEndPoint(/*bAppendPort=*/true);
    UE_LOG(LogTemp, Log, TEXT("client connected: %s"), *Peer);

    Clients.Add(Socket);

    Socket->SetReceiveCallBack(
        FWebSocketPacketReceivedCallBack::CreateLambda(
            [this, Socket](void* Data, int32 Size)
            {
                // Data 不是 \0 结尾 —— 必须按 Size 解码
                FUTF8ToTCHAR Conv(reinterpret_cast<const ANSICHAR*>(Data), Size);
                const FString Message(Conv.Length(), Conv.Get());
                HandleMessage(Socket, Message);
            }));

    Socket->SetSocketClosedCallBack(
        FWebSocketInfoCallBack::CreateLambda([this, Socket]()
        {
            Clients.Remove(Socket);     // 只从表里摘除，不要 delete
        }));

    Socket->SetErrorCallBack(
        FWebSocketInfoCallBack::CreateLambda([]()
        {
            UE_LOG(LogTemp, Warning, TEXT("ws client error"));
        }));
}
```

三个要点：

1. **`Data` 没有终止符** —— 用 `FUTF8ToTCHAR(Ptr, Size)` 带长度解码。
   直接 `UTF8_TO_TCHAR(Data)` 会读越界，是这类代码最常见的崩溃源。
2. **`INetworkingWebSocket*` 的所有权归 Server**，你只存裸指针，关闭回调里 `Remove` 即可，**不要 `delete`**。
3. **关闭回调是 `FWebSocketInfoCallBack`（无参）**，想知道是哪条连接就靠 lambda 捕获。

---

## 5. ⚠️ `bPrependSize` 默认为 true

```cpp
// INetworkingWebSocket.h:22
virtual bool Send(const uint8* Data, uint32 Size, bool bPrependSize = true) = 0;
```

**默认值是 `true`**，引擎会在你的负载前面加 4 字节长度头。

| 对端是谁 | 应该传什么 |
|---|---|
| 浏览器 / 标准 WebSocket 客户端 / UE 的 `IWebSocket` | **`false`** —— 否则对方收到的每条消息开头都是 4 个乱码字节 |
| 另一个用同插件、且也按默认值收的 UE 进程 | `true`（两端约定一致即可） |

```cpp
void SendText(INetworkingWebSocket* Socket, const FString& Text)
{
    FTCHARToUTF8 Conv(*Text);
    Socket->Send(reinterpret_cast<const uint8*>(Conv.Get()),
                 Conv.Length(),
                 /*bPrependSize=*/false);   // ❗ 对标准客户端必须显式传 false
}
```

这是该插件最容易踩、且症状最迷惑的坑：连接成功、消息能到，但内容前面多了几个不可见字节，
JSON 解析全部失败。

---

## 6. 连接鉴权与过滤 / Auth and filtering

### 按 Origin 拒绝

```cpp
// 必须在 Init 之前设置（IWebSocketServer.h:118）
Server->SetFilterConnectionCallback(
    FWebSocketFilterConnectionCallback::CreateLambda(
        [](FString Origin, FString ClientIP) -> EWebsocketConnectionFilterResult
        {
            return Origin.StartsWith(TEXT("https://trusted.example.com"))
                ? EWebsocketConnectionFilterResult::ConnectionAccepted
                : EWebsocketConnectionFilterResult::ConnectionRefused;
        }));
```

### 按 URL 参数鉴权

`INetworkingWebSocket` 提供了取 query 参数的接口（`INetworkingWebSocket.h:34-35`）：

```cpp
const FString Token = Socket->GetUrlArgByName(TEXT("token"));
if (!ValidateToken(Token))
{
    Clients.Remove(Socket);
    return;   // 不挂任何回调，等对端超时断开
}
```

> URL 里的 token 会进服务器访问日志。内部工具可以接受；对外服务应改成连接后首帧发鉴权消息。

---

## 7. 心跳与超时 / Heartbeat and timeout

WebSocket 协议层有 ping/pong，但**掉电、拔网线这类半开连接不会触发 `OnClosed`**。
应用层心跳是必须的。

```cpp
struct FClientState
{
    INetworkingWebSocket* Socket = nullptr;
    double LastSeenSeconds = 0.0;
};

void UMyWsServer::Tick(float DeltaTime)
{
    if (!Server) { return; }
    Server->Tick();

    const double Now = FPlatformTime::Seconds();

    // 两段式：先标记，再统一移除 —— 不要在遍历中改容器
    TArray<INetworkingWebSocket*> Dead;
    for (const TPair<INetworkingWebSocket*, FClientState>& Pair : States)
    {
        if (Now - Pair.Value.LastSeenSeconds > 30.0)
        {
            Dead.Add(Pair.Key);
        }
    }
    for (INetworkingWebSocket* Socket : Dead)
    {
        States.Remove(Socket);
        Clients.Remove(Socket);
    }
}
```

收到任何消息（含客户端的 `ping`）时刷新 `LastSeenSeconds`。

**遍历中不要直接 `Remove`。** 用两段式，或 `CreateIterator()` + `RemoveCurrent()`。

---

## 8. 会话配对：双 GUID / Session pairing with two GUIDs

多连接场景（一个客户端可能开多条连接，或经过中转）下，只靠 socket 指针分不清会话。
课程用的双 GUID 方案值得抄：

```cpp
USTRUCT()
struct FMyWsMessage
{
    GENERATED_BODY()

    UPROPERTY() FString Action;             // 消息类型
    UPROPERTY() int32   Code = 0;           // 0 = 成功，非 0 = 出错
    UPROPERTY() FGuid   ClientSessionId;    // 客户端生成，标识"我是谁"
    UPROPERTY() FGuid   ServerSessionId;    // 服务端生成，标识"这条会话"
    UPROPERTY() FString Body;               // 业务负载（可再套一层 JSON）
};
```

- 客户端首次连上只带 `ClientSessionId`；服务端分配 `ServerSessionId` 回给它。
- 之后每条消息**两个 ID 都带**，服务端据此在 `TMap` 里定位会话，重连后也能续上。
- `Code != 0` 约定为「立即断开」，省掉一套单独的错误通道。

---

## 9. 优雅关闭 / Graceful shutdown

单向 `Close()` 会让对端分不清「正常退出」和「网络断了」。用两步握手：

```
客户端主动退：  Client → ReqQuit      Server → AllowQuit   → 客户端关闭
服务端主动踢：  Server → ReqQuit      Client → AllowQuit   → 服务端关闭
```

发完最后一帧要 `Flush()` 再关，否则缓冲区里的数据会丢：

```cpp
Socket->Flush();   // INetworkingWebSocket.h:27 —— 阻塞到发送缓冲清空
```

---

## 10. 检查清单 / Checklist

- [ ] `.uproject` 里启用了 `WebSocketNetworking`
- [ ] `Server->Tick()` 每帧被调用
- [ ] `Init()` 返回值被检查
- [ ] `SetNetworkProtocol` / `SetFilterConnectionCallback` 都在 `Init()` **之前**
- [ ] `Send()` 对标准客户端显式传了 `bPrependSize = false`
- [ ] 收包用 `FUTF8ToTCHAR(Ptr, Size)` 带长度解码，没用 `UTF8_TO_TCHAR`
- [ ] 关闭回调里只从容器 `Remove`，没有 `delete`
- [ ] 有应用层心跳超时，且清理是两段式
- [ ] 关闭前调了 `Flush()`
