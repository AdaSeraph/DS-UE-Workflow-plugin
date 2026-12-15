# XG UE C++ 课程蒸馏记录 / XG Course Distillation Record

本文记录 `<STUDIO>/skills/` 下 5 个新 skill 的**来源、取舍依据、以及相对上游原文的逐条修正**。
Provenance and correction log for the five skills distilled from an external UE C++ course.

| 字段 | 值 |
|---|---|
| 上游仓库 | https://github.com/liuhuagang/XG-UE-Cpp-Course-Skill |
| 上游内容 | `skill/xg-uecpp-course/`（SKILL.md + 21 篇 reference）、`knowledge/`（37 章 + 238 篇细粒度文档） |
| 上游标注版本 | **UE 5.4** |
| 核实引擎 | **UE 5.8.1**（源码构建，`Engine/Build/Build.version` 核实 2026-08-07） |
| 蒸馏日期 | 2026-08-07 |
| 蒸馏方式 | 仅取 studio skill 库缺失的领域；全部 API 对 5.8.1 头文件重新核实后改写 |

> **许可提示**：上游 README 声明其课程知识内容"仅供购课学员参考学习，不得商业再分发"。
> 本记录与派生 skill 属本地学习/开发使用；**不要**将这些文件公开再分发。
> 上游仓库约 1.9 GB（含 StarterContent 二进制），本次只稀疏检出了 `skill/` 与 `knowledge/`（7.9 MB）。

---

## 1. 取舍 / What was taken and skipped

蒸馏时 `<STUDIO>/skills/` 已有 135 个 skill（含 26 个 `ue-*` 引擎 skill）。上游 21 篇 reference 中，
12 篇与现有 skill 重度重叠，**未移植**，改为在新 skill 里交叉引用现有 skill。

### ✅ 已蒸馏（skill 库原本缺失）

| 新 skill | 覆盖上游文档 | 为什么是缺口 |
|---|---|---|
| `ue-http-json` | HTTP通信详解、（JSON 部分） | 现有 skill 无任何 HTTP/REST/JSON 内容 |
| `ue-websocket-tcp` | WebSocket通信详解、TCP通信详解、网络通信演进 | `ue-networking-replication` 只管游戏内复制，不含长连接/裸 socket |
| `ue-thirdparty-library` | 第三方库封装指南 | `ue-module-build-system` 讲 Build.cs，但不含预编译二进制接入 |
| `ue-slate-standalone-program` | Slate独立程序详解 | `ue-ui-umg-slate` 讲游戏内/编辑器内 UI，不含 Program target |
| `ue-controlflows` | ControlFlows详解 | `ue-async-threading` 讲线程原语，不含流程编排框架 |

### ❌ 未移植（现有 skill 已覆盖）

| 上游文档 | 现有 skill |
|---|---|
| 反射系统总览、容器选型指南、TArray详解、委托体系详解、字符串处理详解、智能指针详解 | `ue-cpp-foundations` |
| 多线程详解、异步执行模式 | `ue-async-threading` |
| GAS体系详解 | `ue-gameplay-abilities`、`ue-action-system` |
| 增强输入系统 | `ue-input-system`、`ue-lyra-input` |
| 日志断言与调试 | `ue-testing-debugging` |
| 网络同步基础 | `ue-networking-replication`、`ue-network-replication` |
| 配置与依赖注入 | `ue-cpp-foundations`（Subsystem）、`ue-data-assets-tables` |
| GameplayTag与定时器 | `ue-gameplay-abilities`、`ue-cpp-foundations` |

上游 `knowledge/` 下 238 篇细粒度文档为逐课笔记，颗粒度低于 skill，未纳入。

---

## 2. 修正表 / Corrections vs upstream (UE 5.4 → 5.8.1)

上游内容标注 UE 5.4。以下每一条都在 5.8.1 头文件中**实际验证过**，并在对应 skill 中已改正。
未标注的部分表示 5.8 与上游一致。

### HTTP

| # | 上游写法 | 5.8 事实 | 证据 |
|---|---|---|---|
| 1 | `Request->OnRequestProgress()` | **符号已移除**，只有 `OnRequestProgress64()`；参数 `int32` → `uint64` | `IHttpRequest.h:366`、`:90` |
| 2 | `FHttpModule::Get().Flush()` | `FHttpModule` 无 `Flush`；实际是 `GetHttpManager().Flush(EHttpFlushReason)` | `HttpManager.h:187`、枚举 `:27` |
| 3 | SSE 靠 progress 回调轮询 `GetContentAsString()` 再按 `\n\n` 切 | 5.8 提供真正的流式接口 `SetResponseBodyReceiveStream` / `SetResponseBodyReceiveStreamDelegateV2`；且原做法是 O(n²) 并重复广播 | `IHttpRequest.h:271`、`:284`、`:116` |
| 4 | `FImageUtils::PNGCompressImageArray(W,H,TArray<FColor>,TArray<uint8>&)` | 签名已改为 `TArrayView64<const FColor>` + `TArray64<uint8>&` | `ImageUtils.h:334` |
| 5 | 未提及回调线程策略 | 5.8 有 `SetDelegateThreadPolicy`，设为 `CompleteOnHttpThread` 后回调在任意线程 | `IHttpRequest.h:411` |

### WebSocket

| # | 上游写法 | 5.8 事实 | 证据 |
|---|---|---|---|
| 6 | `Socket->Send(BinaryArray, true)` | **无此重载**；只有 `Send(const FString&)` 和 `Send(const void*, SIZE_T, bool)` | `IWebSocket.h:34`、`:42` |
| 7 | `Server->Init(Port, Protocols, Callback)` | 签名是 `Init(uint32 Port, FWebSocketClientConnectedCallBack, FString BindAddress)` —— **没有 Protocols 参数** | `IWebSocketServer.h:111` |
| 8 | 单连接类型写作 `FWebSocket*` / `FWebSocketClient*` | 实际类型是 `INetworkingWebSocket*` | `WebSocketNetworkingDelegates.h:17` |
| 9 | 未提及 | `INetworkingWebSocket::Send` 的 `bPrependSize` **默认 true**，会加 4 字节长度头；对标准客户端必须显式传 `false` | `INetworkingWebSocket.h:22` |
| 10 | 未提及 | `SetNetworkProtocol` / `SetFilterConnectionCallback` 必须在 `Init()` **之前**调用 | `IWebSocketServer.h:118`、`:126` |
| 11 | `SoundWave->RawData = FSharedBuffer::Clone(...)`（TTS 播放） | `RawData` 在 `#if WITH_EDITORONLY_DATA` 内，**打包后不存在**；运行时应用 `USoundWaveProcedural::QueueAudio()` | `SoundWave.h:943`、`SoundWaveProcedural.h:84` |

### TCP

| # | 上游写法 | 问题 | 修正 |
|---|---|---|---|
| 12 | `Socket->Send((uint8*)TCHAR_TO_UTF8(*Cmd), Cmd.Len(), Sent)` | `Len()` 是 TCHAR 数不是 UTF-8 字节数，**含中文即发不全** | 用 `FTCHARToUTF8::Length()` |
| 13 | `UTF8_TO_TCHAR(RecvBuffer.GetData())` | 缓冲区无 `\0` 终止，**读越界** | `FUTF8ToTCHAR(Ptr, Read)` 带长度解码 |
| 14 | 无分帧处理 | TCP 是字节流，粘包/半包必现 | 长度前缀或分隔符 + 跨 Recv 累积缓冲 |
| 15 | 状态机用 `Response.Contains(TEXT("250"))` | 正文含 "250" 会误判；SMTP 续行（`250-`）未处理 | 取前 3 字符判码 + 判第 4 位是否空格 |
| 16 | `Thread->Kill(true); delete Runnable;` | **`FRunnableThread` 本身泄漏** | 补 `delete Thread` |
| 17 | `OnMessage.ExecuteIfBound(Response)` 在 socket 线程 | 在非游戏线程碰 UObject / 广播动态委托 | `AsyncTask(ENamedThreads::GameThread, ...)` + 弱引用 |

### 第三方库

| # | 上游写法 | 5.8 事实 | 证据 |
|---|---|---|---|
| 18 | 建议设 `bEnableUndefinedIdentifierWarnings = false` | **该属性在 5.8 的 ModuleRules 中已不存在**，写了直接构建失败 | `ModuleRules.cs` 无此符号（`bUseRTTI` 仍在 `:929`） |
| 19 | 正文写 "用 `PushAllowPlatformFile`/`PopAllowPlatformFile` 包裹" | **此 API 不存在**；且代码块里的 `Windows/AllowPlatformTypes.h` 文件名也不对 | 实为 `Windows/AllowWindowsPlatformTypes.h` / `HideWindowsPlatformTypes.h` |
| 20 | Build.cs 里手写 `File.Copy` 拷 DLL | 两参数 `RuntimeDependencies.Add(Target, Source)` 已由 UBT 负责拷贝，更可靠 | `ModuleRules.cs:408` |
| 21 | 系统库放进 `PublicAdditionalLibraries` | 应用 `PublicSystemLibraries` | `ModuleRules.cs:1348`（`:1346` 注释明确区分） |

### Slate 独立程序

| # | 上游写法 | 5.8 事实 | 证据 |
|---|---|---|---|
| 22 | `bIsBuildingConsoleApplication` 写在 Build.cs | 它是 **TargetRules** 属性，不是 ModuleRules | `TargetRules.cs:1813` |
| 23 | `InitializeAsStandaloneApplication(FSlateApplication::Get().GetRenderer())` | 此时 `FSlateApplication` 尚未初始化，`Get()` 会崩 | 应传 `GetStandardStandaloneRenderer()`，`StandaloneRenderer.h:12` |
| 24 | 分帧状态机"每帧处理一个目录/文件" | 10 万文件需 10 万帧（60fps 下约 28 分钟） | 改为按时间预算（每帧 ~4ms）循环 |

### ControlFlows

| # | 上游写法 | 5.8 事实 | 证据 |
|---|---|---|---|
| 25 | `FControlFlowStatics::Create("InitLevel", ContextObject)` | **参数顺序反了**：`Create(Owner, FlowId)` | `ControlFlowManager.h:16` |
| 26 | `QueueStep(Name, [](FControlFlowNodeRef Node, double Value){...})` | 无 `double Value` 参数；异步步签名为 `void(FControlFlowNodeRef, ...)` | `ControlFlow.h:21` |
| 27 | ManageTask 示例把 `AddDefaulted_GetRef()` 的引用捕获进异步 lambda | 数组扩容后引用失效 → **悬垂引用 + 数据竞争** | 改用索引或 `TSharedRef` |
| 28 | 只介绍 `QueueStep`/`ExecuteFlow`/`ContinueFlow`/`CancelFlow` | 遗漏 `QueueDelay`/`QueueConcurrentFlows`/`QueueConditionalLoop`/`QueueControlFlowBranch`/`OnFlowComplete`/`IsRunning` 等 | `ControlFlow.h:131-223` |
| 29 | 未区分两个 `CancelFlow` | `FControlFlow::CancelFlow()` 会**连父带子全部取消**；只想中止当前流程用 `FControlFlowNode::CancelFlow()` | `ControlFlow.h:140`、`ControlFlowNode.h:47` |

### 其他清理

- 上游全部文档含指向作者本机的死链（`file:///d:/UPS/GitLab/XGUnrealNote/...`），已全部移除，
  改为指向 5.8 引擎头文件的 `文件:行号` 引用。
- 上游 SKILL.md 无 YAML frontmatter（面向 Trae/Cursor/Windsurf），已补齐 DeepSeek Harness skill 格式
  （`name` / `description` / `metadata`），`description` 内嵌中英双语触发词。

---

## 3. 5.8 附带发现 / Incidental 5.8 findings

蒸馏过程中核实到的、与其他 skill 相关的 5.8 事实：

- `FString` 在 5.8 由 `Containers/UnrealString.h.inl` 经宏生成（`UE_STRING_CLASS` = `FString`），
  同一套模板还生成 `FUtf8String`（`Utf8String.h`）与 `FAnsiString`（`AnsiString.h`）。
  直接 grep `class FString` 找不到定义 —— 要查 `.inl`。
- `RightChopInline(int32, EAllowShrinking)`、`AppendChars(const CharType*, int32)`、
  `FindChar(ElementType, int32&)`、`TrimEndInline()` 在 5.8 均存在且签名如上。
- `EAllowShrinking` 枚举位于 `Core/Public/Containers/AllowShrinking.h`（取代旧的 `bool bAllowShrinking`）。
- `FJsonObject` 的取值方法在 5.8 接受 `FStringView`（`JsonObject.h:411/444/450/504`）。
- `FJsonObjectConverter::JsonObjectStringToUStruct` 5.8 新增 `bStrictMode` 与 `OutFailReason` 参数
  （`JsonObjectConverter.h:313`）。
- **`bEnforceIWYU` 是 `TargetRules` 的属性**（`TargetRules.cs:1782`，默认 `true`），**不是 `ModuleRules`**。
  模块级的对应物是 `IWYUSupport` 枚举（`ModuleRules.cs:1137`，默认 `IWYUSupport.Full`，
  可选 `None` / `KeepAsIs` / `KeepAsIsForNow` / `Full`）。
  ✅ 已修：`ue-module-build-system` 的 Build.cs 示例曾把 `bEnforceIWYU = true;` 写在
  `ModuleRules` 构造函数里（5.8 上编译失败），现改为 `IWYUSupport = IWYUSupport.Full;` 并注明 5.2 前的旧写法。

---

## 4. 如何刷新 / Refreshing

上游更新后重新蒸馏：

```bash
git clone --filter=blob:none --no-checkout --depth 1 https://github.com/liuhuagang/XG-UE-Cpp-Course-Skill.git xg
```

```bash
cd xg && git sparse-checkout set skill knowledge && git checkout
```

稀疏检出是必须的 —— 完整仓库约 1.9 GB，其中绝大部分是 StarterContent 的 `.uasset` 二进制。

刷新时的规矩：**任何 API 在写进 skill 前，先对 `<STUDIO>/engine-reference/unreal/engine-path.local`
指向的引擎源码核实**，与 `<STUDIO>/STUDIO.md` 的 Source-of-Truth Chain 一致 —— 头文件是证据，
课程原文和网络文档都不是。
