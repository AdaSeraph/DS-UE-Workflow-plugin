# 流式响应与进度回调 / Streaming Responses & Progress

对应 UE 5.8.1，全部 API 已对 `Engine/Source/Runtime/Online/HTTP/Public/Interfaces/IHttpRequest.h`（5.8.1 源码）核实。
All APIs verified against 5.8.1 `IHttpRequest.h`.

---

## 1. 为什么老套路在 5.8 是错的 / Why the old pattern is wrong

UE 5.4 及更早的教程普遍这样做 SSE（大模型逐字返回）：

```cpp
// ❌ 5.8 编译不过，而且本身就是 O(n²)
Request->OnRequestProgress().BindUObject(this, &UMyClass::OnStreamData);

void UMyClass::OnStreamData(FHttpRequestPtr Req, int32 BytesSent, int32 BytesReceived)
{
    FString All = Req->GetResponse()->GetContentAsString();  // 每次都取"全量"
    TArray<FString> Tokens;
    All.ParseIntoArray(Tokens, TEXT("\n\n"), true);          // 每次都重切全部
    for (const FString& T : Tokens) { OnUpdate.Broadcast(T); } // 重复广播已发过的 token
}
```

三个问题：

| 问题 / Problem | 说明 |
|---|---|
| **符号不存在** | `OnRequestProgress()` 在 5.8 已移除，只有 `OnRequestProgress64()`（`IHttpRequest.h:366`） |
| **参数类型变了** | 进度参数从 `int32` 改成 `uint64`（`FHttpRequestProgressDelegate64` @ `IHttpRequest.h:90`） |
| **算法是 O(n²)** | 每次回调重新拿全量 buffer 并整体切分，且**重复广播**之前已经处理过的 token |

---

## 2. 首选：响应体流式委托 / Preferred — stream delegate

5.8 提供了真正的增量接收接口，数据到达即回调，不再在 response 里缓存：

```cpp
// IHttpRequest.h:116
using FHttpRequestStreamDelegateV2 = TTSDelegate<void(void* /*Ptr*/, int64& /*InOutLength*/)>;

// IHttpRequest.h:284
HTTP_API bool SetResponseBodyReceiveStreamDelegateV2(FHttpRequestStreamDelegateV2 StreamDelegate);
```

### 两条硬约束 / Two hard constraints

engine 头文件注释里明确写了，违反任意一条都会出事：

1. **回调在非游戏线程触发** — "The delegate will be called from another thread other than the game thread"。
   回调体内**禁止**碰 UObject、禁止 Broadcast 动态委托，必须跳回 GameThread。
2. **一旦设置，response 不再缓存 body** — `GetContent()` / `GetContentAsString()` 会返回**空**。
   想同时要全量结果就得自己在累加器里留一份。

### 完整实现 / Full implementation

```cpp
// MyStreamClient.h
UCLASS()
class UMyStreamClient : public UObject
{
    GENERATED_BODY()
public:
    void Start(const FString& Url, const FString& Body);

private:
    // 只在 HTTP 线程访问 / touched only on the HTTP thread
    FString PendingBuffer;

    void HandleChunk(void* Ptr, int64& InOutLength);
};
```

```cpp
// MyStreamClient.cpp
void UMyStreamClient::Start(const FString& Url, const FString& Body)
{
    FHttpRequestRef Request = FHttpModule::Get().CreateRequest();
    Request->SetURL(Url);
    Request->SetVerb(TEXT("POST"));
    Request->SetHeader(TEXT("Content-Type"), TEXT("application/json"));
    Request->SetHeader(TEXT("Accept"), TEXT("text/event-stream"));
    Request->SetContentAsString(Body);

    // 注意：不能捕获裸 this —— 请求可能比 UObject 活得久
    TWeakObjectPtr<UMyStreamClient> WeakThis(this);
    Request->SetResponseBodyReceiveStreamDelegateV2(
        FHttpRequestStreamDelegateV2::CreateLambda(
            [WeakThis](void* Ptr, int64& InOutLength)
            {
                if (UMyStreamClient* Self = WeakThis.Get())
                {
                    Self->HandleChunk(Ptr, InOutLength);
                }
                // 不消费也要把 InOutLength 保持为已处理字节数
            }));

    Request->ProcessRequest();
}

void UMyStreamClient::HandleChunk(void* Ptr, int64& InOutLength)
{
    // 1) 本次到达的原始字节 → UTF-8 解码（长度已知，不依赖 \0 结尾）
    const int64 Len = InOutLength;
    FUTF8ToTCHAR Converted(reinterpret_cast<const ANSICHAR*>(Ptr), static_cast<int32>(Len));
    PendingBuffer.AppendChars(Converted.Get(), Converted.Length());

    // 2) 只切出"已完整到达"的事件，剩余半截留在 PendingBuffer 等下一块
    int32 SepIndex = INDEX_NONE;
    while (PendingBuffer.FindChar(TEXT('\n'), SepIndex))
    {
        // SSE 事件以空行(\n\n)分隔；这里按行取，遇到空行代表一个事件结束
        FString Line = PendingBuffer.Left(SepIndex);
        PendingBuffer.RightChopInline(SepIndex + 1, EAllowShrinking::No);
        Line.TrimEndInline();

        if (Line.IsEmpty() || !Line.StartsWith(TEXT("data:")))
        {
            continue;
        }

        FString Payload = Line.RightChop(5).TrimStart();
        if (Payload == TEXT("[DONE]"))
        {
            break;
        }

        // 3) 跳回 GameThread 再广播 —— 这里还在 HTTP 线程
        AsyncTask(ENamedThreads::GameThread,
            [WeakSelf = TWeakObjectPtr<UMyStreamClient>(this), Payload]()
            {
                if (UMyStreamClient* Self = WeakSelf.Get())
                {
                    // Self->OnToken.Broadcast(Payload);
                }
            });
    }
}
```

**关键点：`PendingBuffer` 保证了半个事件跨 chunk 到达时不会被截断解析。**
这是老套路"每次重切全量"真正想解决、但用错方法解决的问题。

The `PendingBuffer` is what makes partial events split across chunks safe — the actual problem the
old re-split-everything pattern was clumsily working around.

---

## 3. 备选：写进 FArchive / Alternative — stream into an archive

只想把响应体直接落盘（大文件下载），不需要逐块解析时更简单：

```cpp
// IHttpRequest.h:271
virtual bool SetResponseBodyReceiveStream(TSharedRef<FArchive> Stream) = 0;
```

```cpp
TSharedRef<FArchive> FileWriter = MakeShareable(
    IFileManager::Get().CreateFileWriter(*DestPath));

FHttpRequestRef Request = FHttpModule::Get().CreateRequest();
Request->SetURL(DownloadUrl);
Request->SetVerb(TEXT("GET"));
Request->SetResponseBodyReceiveStream(FileWriter);
Request->ProcessRequest();
```

头文件注释警告：`Serialize` 产生错误（`Stream->GetError()` 为 true）时请求会**直接失败退出**，
清理工作要自己做 —— 半截文件不会自动删。

The engine will fail and quit the request if `Serialize` errors; cleaning up the partial file is on you.

---

## 4. 进度回调 / Progress callback

只要进度（进度条、超时判定），不需要内容时用它。**不要**用它做内容解析。

```cpp
Request->OnRequestProgress64().BindLambda(
    [](FHttpRequestPtr Req, uint64 BytesSent, uint64 BytesReceived)
    {
        // uint64，不是 int32 —— 5.8 改过
        UE_LOG(LogTemp, Verbose, TEXT("up=%llu down=%llu"), BytesSent, BytesReceived);
    });
```

配合 `Content-Length` 响应头算百分比：

```cpp
const FString LenStr = Resp->GetHeader(TEXT("Content-Length"));
const uint64 Total = FCString::Strtoui64(*LenStr, nullptr, 10);
const float Pct = Total > 0 ? float(BytesReceived) / float(Total) : 0.f;
```

分块传输（`Transfer-Encoding: chunked`，SSE 就是）**没有** `Content-Length`，百分比算不出来 —— 这时候只能显示不确定进度。

---

## 5. 同步等待 / Blocking flush

```cpp
// ❌ 5.4 写法，5.8 上 FHttpModule 没有 Flush
FHttpModule::Get().Flush();

// ✅ 5.8
FHttpModule::Get().GetHttpManager().Flush(EHttpFlushReason::Default);
```

`EHttpFlushReason`（`HttpManager.h:27`）三个值，选错会挂：

| 值 | 语义 | 用在哪 |
|---|---|---|
| `Default` | 合理的较长超时 | 一般同步点 |
| `Shutdown` | 更短超时，随平台要求 | 退出流程 |
| `FullFlush` | **无限等待** | 只用于非游戏场景（commandlet / 独立程序） |

`FullFlush` 在游戏线程上 = 卡死。头文件原话："should only be used in non-game scenarios where longer waits are acceptable"。

---

## 6. 检查清单 / Checklist

- [ ] `Build.cs` 里有 `HTTP`（大写）
- [ ] 用 `OnRequestProgress64()`，参数写 `uint64`
- [ ] 流式解析用 `SetResponseBodyReceiveStreamDelegateV2`，不用 progress 回调
- [ ] 设了流式委托后**不再**指望 `GetContentAsString()`
- [ ] 流式回调里没有直接碰 UObject / Broadcast，都跳了 GameThread
- [ ] Lambda 捕获的是 `TWeakObjectPtr` 不是裸 `this`
- [ ] 跨 chunk 的半截事件有 `PendingBuffer` 兜住
- [ ] `Flush` 用的是 `GetHttpManager().Flush(Reason)`，且游戏线程上没用 `FullFlush`
