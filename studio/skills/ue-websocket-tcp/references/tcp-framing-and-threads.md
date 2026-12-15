# 裸 TCP：分帧、编码与收发线程 / Raw TCP: Framing, Encoding, Threads

UE 5.8.1。仅在**对端协议不是 WebSocket 且不能改**时才走这条路（SMTP、私有网关、硬件设备）。

课程原文的 TCP 示例有 5 个会在生产环境出问题的地方，本文逐个给出正确写法。
The upstream course sample has five production-breaking defects; each is corrected below.

---

## 1. UTF-8 字节数 ≠ 字符数（发送）

```cpp
// ❌ 含中文时只发出一部分，对端解析失败
int32 Sent = 0;
Socket->Send((uint8*)TCHAR_TO_UTF8(*Command), Command.Len(), Sent);
```

`Command.Len()` 是 **TCHAR 个数**。一个汉字转 UTF-8 是 3 字节，`Len()` 只算 1。
`"你好\r\n"` 的 `Len()` 是 4，实际 UTF-8 是 8 字节 —— 后 4 字节根本没发出去。

```cpp
// ✅ 用转换器自己的 Length()
FTCHARToUTF8 Conv(*Command);
int32 Sent = 0;
Socket->Send(reinterpret_cast<const uint8*>(Conv.Get()), Conv.Length(), Sent);
```

`Send` 还可能**部分发送** —— `Sent < Conv.Length()` 时必须循环补发：

```cpp
bool SendAll(FSocket* Socket, const uint8* Data, int32 Total)
{
    int32 Offset = 0;
    while (Offset < Total)
    {
        int32 Sent = 0;
        if (!Socket->Send(Data + Offset, Total - Offset, Sent) || Sent <= 0)
        {
            return false;
        }
        Offset += Sent;
    }
    return true;
}
```

---

## 2. 收包不能靠 `\0` 结尾（接收）

```cpp
// ❌ 缓冲区不是字符串，没有终止符 —— 读越界
Socket->Recv(RecvBuffer.GetData(), RecvBuffer.Num(), Read);
FString Response = UTF8_TO_TCHAR(reinterpret_cast<const ANSICHAR*>(RecvBuffer.GetData()));
```

`RecvBuffer` 是复用的固定缓冲，里面残留着上一次的数据。`UTF8_TO_TCHAR` 会一直读到
碰巧出现的 `\0` 为止 —— 轻则字符串带尾巴，重则越界崩溃。

```cpp
// ✅ 按实际读到的字节数解码
int32 Read = 0;
if (Socket->Recv(RecvBuffer.GetData(), RecvBuffer.Num(), Read) && Read > 0)
{
    FUTF8ToTCHAR Conv(reinterpret_cast<const ANSICHAR*>(RecvBuffer.GetData()), Read);
    const FString Chunk(Conv.Length(), Conv.Get());
}
```

---

## 3. 粘包 / 半包（framing）

TCP 是**字节流**，不保留消息边界。一次 `Recv` 可能拿到：半条消息、正好一条、两条半。
「一次 Recv = 一条消息」这个假设在本地测试永远成立，一上真实网络就崩。

TCP is a byte stream with no message boundaries. Local testing hides this; real networks don't.

### 方案 A：长度前缀（自有协议首选）

```cpp
// 发送：4 字节大端长度 + 负载
void SendFramed(FSocket* Socket, const TArray<uint8>& Payload)
{
    uint32 Len = static_cast<uint32>(Payload.Num());
    uint32 BigEndian = ByteSwap(Len);   // 网络字节序；主机若已是大端则不换
    SendAll(Socket, reinterpret_cast<const uint8*>(&BigEndian), 4);
    SendAll(Socket, Payload.GetData(), Payload.Num());
}
```

```cpp
// 接收：攒够 4 字节读长度，再攒够 Len 字节取整包
TArray<uint8> Accum;   // 成员变量，跨 Recv 保留

void OnBytes(const uint8* Data, int32 Count)
{
    Accum.Append(Data, Count);

    while (true)
    {
        if (Accum.Num() < 4) { break; }                 // 长度头都不够

        uint32 BigEndian = 0;
        FMemory::Memcpy(&BigEndian, Accum.GetData(), 4);
        const uint32 Len = ByteSwap(BigEndian);

        if (Len > MaxMessageBytes)                      // ❗ 防御：恶意/错位的巨大长度
        {
            Disconnect();
            return;
        }
        if (static_cast<uint32>(Accum.Num()) < 4 + Len) { break; }  // 包体还没到齐

        TArray<uint8> Message(Accum.GetData() + 4, Len);
        Accum.RemoveAt(0, 4 + Len, EAllowShrinking::No);
        DispatchMessage(Message);
    }
}
```

**`MaxMessageBytes` 上限必须有。** 少了它，一个错位的长度头就能让你 `Append` 出 4GB。

### 方案 B：分隔符（对接文本协议，如 SMTP/Redis）

```cpp
TArray<uint8> Accum;

void OnBytes(const uint8* Data, int32 Count)
{
    Accum.Append(Data, Count);

    int32 Start = 0;
    for (int32 i = 0; i + 1 < Accum.Num(); ++i)
    {
        if (Accum[i] == '\r' && Accum[i + 1] == '\n')
        {
            const int32 LineLen = i - Start;
            FUTF8ToTCHAR Conv(reinterpret_cast<const ANSICHAR*>(Accum.GetData() + Start), LineLen);
            HandleLine(FString(Conv.Length(), Conv.Get()));
            Start = i + 2;
            ++i;
        }
    }
    if (Start > 0) { Accum.RemoveAt(0, Start, EAllowShrinking::No); }
}
```

SMTP 的多行响应（`250-FOO` 续行、`250 FOO` 末行）也要靠这个才能正确切分 ——
课程原文用 `Response.Contains(TEXT("250"))` 判断，遇到正文里含 "250" 的邮件内容就会误判。

---

## 4. FRunnable 收发线程 / The receive thread

```cpp
class FTcpClientRunnable : public FRunnable
{
public:
    FTcpClientRunnable(const FString& InHost, int32 InPort)
        : Host(InHost), Port(InPort) {}

    virtual bool Init() override
    {
        Socket = FTcpSocketBuilder(TEXT("TcpClient"))
            .AsBlocking()
            .WithReceiveBufferSize(64 * 1024)
            .Build();
        if (!Socket) { return false; }

        TSharedRef<FInternetAddr> Addr =
            ISocketSubsystem::Get(PLATFORM_SOCKETSUBSYSTEM)->CreateInternetAddr();
        bool bValid = false;
        Addr->SetIp(*Host, bValid);
        Addr->SetPort(Port);

        return bValid && Socket->Connect(*Addr);
    }

    virtual uint32 Run() override
    {
        TArray<uint8> Buffer;
        Buffer.SetNumUninitialized(16 * 1024);

        while (!bStop)
        {
            uint32 Pending = 0;
            if (Socket->HasPendingData(Pending))
            {
                int32 Read = 0;
                if (Socket->Recv(Buffer.GetData(), Buffer.Num(), Read) && Read > 0)
                {
                    OnBytes(Buffer.GetData(), Read);
                }
                else
                {
                    break;              // 对端关闭
                }
            }
            else
            {
                FPlatformProcess::Sleep(0.01f);
            }
        }
        return 0;
    }

    virtual void Stop() override { bStop = true; }

    virtual void Exit() override
    {
        if (Socket)
        {
            Socket->Close();
            ISocketSubsystem::Get(PLATFORM_SOCKETSUBSYSTEM)->DestroySocket(Socket);
            Socket = nullptr;
        }
    }

private:
    FSocket* Socket = nullptr;
    FString  Host;
    int32    Port = 0;
    FThreadSafeBool bStop = false;
    TArray<uint8> Accum;
};
```

`bStop` 用 `FThreadSafeBool`（或 `std::atomic<bool>`）—— 普通 `bool` 跨线程读写是 UB，
编译器可能把 `while (!bStop)` 优化成死循环。

---

## 5. 回调必须跳回 GameThread

```cpp
// ❌ 还在 socket 线程上就碰 UObject / 广播动态委托
OnMessage.ExecuteIfBound(Response);
```

`FRunnable::Run()` 全程在独立线程。在那里 `Broadcast` 一个 `DECLARE_DYNAMIC_MULTICAST_DELEGATE`、
或读写任何 `UObject`，是竞态 + GC 崩溃的经典组合。

```cpp
// ✅ 跳回游戏线程，且用弱引用防止对象已销毁
void FTcpClientRunnable::DispatchToGame(const FString& Message)
{
    AsyncTask(ENamedThreads::GameThread, [WeakOwner = Owner, Message]()
    {
        if (UMyTcpClient* Strong = WeakOwner.Get())
        {
            Strong->OnMessage.Broadcast(Message);
        }
    });
}
// Owner 声明为 TWeakObjectPtr<UMyTcpClient>
```

---

## 6. 关闭时的资源泄漏

```cpp
// ❌ 漏掉 delete Thread —— FRunnableThread 本身泄漏
Runnable->Stop();
Thread->Kill(true);
delete Runnable;
```

`FRunnableThread::Create` 返回的对象是**调用方拥有**的，必须一起删：

```cpp
// ✅
void UMyTcpClient::Shutdown()
{
    if (Runnable) { Runnable->Stop(); }      // 先置停止标志
    if (Thread)
    {
        Thread->Kill(/*bShouldWait=*/true);  // 等 Run() 退出，Exit() 会关 socket
        delete Thread;
        Thread = nullptr;
    }
    delete Runnable;
    Runnable = nullptr;
}
```

顺序不能反：先 `Stop()` 再 `Kill(true)`，`Kill` 内部会等 `Run()` 返回并调用 `Exit()`。
先 `delete Runnable` 会让还在跑的线程访问已释放内存。

**`Shutdown()` 必须在 `BeginDestroy()` 里调用**，不能只放在 `EndPlay` —— PIE 中途停止时
`EndPlay` 不一定走到。

---

## 7. 协议状态机（以 SMTP 为例）

对接文本协议时，用显式状态枚举而不是一串 `if (Contains(...))`：

```cpp
enum class ESmtpState : uint8
{
    WaitGreeting,    // 期待 220
    WaitEhlo,        // 期待 250
    WaitAuthUser,    // 期待 334
    WaitAuthPass,    // 期待 334
    WaitAuthResult,  // 期待 235
    WaitMailFrom,    // 期待 250
    WaitRcptTo,      // 期待 250
    WaitDataOk,      // 期待 354
    WaitBodyOk,      // 期待 250
    WaitQuit,        // 期待 221
    Done, Failed
};
```

关键：**按响应码的前 3 个字符判断，不是 `Contains`**。

```cpp
void HandleLine(const FString& Line)
{
    // SMTP: "250-continued" 是续行，"250 final" 是末行
    if (Line.Len() < 4) { return; }
    const FString Code = Line.Left(3);
    const bool bIsFinalLine = (Line[3] == TEXT(' '));
    if (!bIsFinalLine) { return; }        // 续行不驱动状态机

    switch (State)
    {
    case ESmtpState::WaitGreeting:
        if (Code == TEXT("220")) { SendLine(TEXT("EHLO client")); State = ESmtpState::WaitEhlo; }
        else { Fail(Line); }
        break;
    // ...
    }
}
```

每个状态都要有 **else 失败分支**。课程原文只处理成功码，服务端返回 5xx 时状态机会静默卡死，
表现成「发邮件没反应也没报错」。

Every state needs an else-branch. Handling only success codes makes 5xx responses hang silently.

---

## 8. 检查清单 / Checklist

- [ ] 发送用 `FTCHARToUTF8::Length()`，不是 `FString::Len()`
- [ ] 发送循环补发，处理了 `Sent < Total`
- [ ] 接收用 `FUTF8ToTCHAR(Ptr, Read)` 带长度，没用 `UTF8_TO_TCHAR`
- [ ] 有跨 `Recv` 的 `Accum` 缓冲，实现了长度前缀或分隔符分帧
- [ ] 长度前缀有 `MaxMessageBytes` 上限校验
- [ ] `bStop` 是 `FThreadSafeBool` / `std::atomic<bool>`
- [ ] 所有 UObject / 委托操作都 `AsyncTask` 跳回了 GameThread，且用弱引用
- [ ] 关闭顺序 `Stop()` → `Kill(true)` → `delete Thread` → `delete Runnable`
- [ ] `Shutdown()` 在 `BeginDestroy()` 里被调用
- [ ] 协议状态机每个状态都有失败分支
