# 第三方库接入排查树 / Third-Party Integration Troubleshooting

UE 5.8.1。按**失败发生在哪个阶段**定位，而不是按错误文本猜 —— 同一条 "找不到 DLL"
在编译期、编辑器启动期、打包后含义完全不同。

Diagnose by **which stage fails**, not by error text. The same "DLL not found" means different
things at compile time, editor startup, and post-packaging.

---

## 阶段总览 / The six stages

```
1. 编译 (compile)     → 头文件问题
2. 链接 (link)        → .lib / 符号问题
3. 编辑器加载 (load)   → DLL 路径 / StartupModule
4. PIE 运行 (runtime) → 延迟加载 / 调用约定
5. 打包 (package)     → RuntimeDependencies
6. 干净机器 (deploy)  → 系统运行时依赖
```

**每次只往下一个阶段推进。** 阶段 5 的问题在阶段 3 是修不掉的。

---

## 阶段 1：编译失败

### `cannot open include file: 'vendor_api.h'`

External module 的 include 路径没生效。按顺序查：

1. External Build.cs 里是 `PublicSystemIncludePaths` 还是 `PrivateIncludePaths`？
   后者不会传递给 Internal module。
2. Internal module 的 `PublicDependencyModuleNames`（或 Private）里有 External module 名吗？
3. 路径拼对了吗 —— `Path.Combine(ModuleDirectory, "include")` 里 `ModuleDirectory` 指向的是
   **Build.cs 所在目录**，不是插件根目录。

```csharp
// 调试手段：让 UBT 把路径打出来
System.Console.WriteLine("include path = " + Path.Combine(ModuleDirectory, "include"));
```

### 厂商头里一堆 warning 变成 error

UE 默认 warnings-as-errors。两个修法，优先第一个：

```csharp
// ① 把厂商头当系统头（推荐，作用域最小）
PublicSystemIncludePaths.Add(Path.Combine(ModuleDirectory, "include"));
```

```cpp
// ② 在 include 点局部关闭
THIRD_PARTY_INCLUDES_START
#include "vendor_api.h"
THIRD_PARTY_INCLUDES_END
```

### `TEXT` / `min` / `max` / `UI` 宏冲突

厂商头间接 include 了 `Windows.h`：

```cpp
#include "Windows/AllowWindowsPlatformTypes.h"
#include "Windows/PreWindowsApi.h"
THIRD_PARTY_INCLUDES_START
#include "vendor_api.h"
THIRD_PARTY_INCLUDES_END
#include "Windows/PostWindowsApi.h"
#include "Windows/HideWindowsPlatformTypes.h"
```

四个头文件都在 `Runtime/Core/Public/Windows/`。**必须成对**，漏掉 Hide 会污染后续所有 include。

> 老教程写的 `Windows/AllowPlatformTypes.h` 文件名不对；`PushAllowPlatformFile` /
> `PopAllowPlatformFile` 这套 API **不存在**，别去找。

### `dynamic_cast` / `try-catch` 编不过

```csharp
// 只在真正需要的那个 module 上开，别全局开
bUseRTTI = true;            // ModuleRules.cs:929
bEnableExceptions = true;   // ModuleRules.cs:967
```

> `bEnableUndefinedIdentifierWarnings` 在 5.8 的 `ModuleRules` 中**已不存在**。
> 老教程让你设它 —— 设了直接构建失败。

---

## 阶段 2：链接失败

### `LNK2019 unresolved external symbol <厂商函数>`

| 可能原因 | 判定 | 修 |
|---|---|---|
| 没加 `.lib` | External Build.cs 里搜 `PublicAdditionalLibraries` | 补上，用绝对路径 |
| 平台分支没进 | 在分支里打 `Console.WriteLine` | 检查 `Target.Platform` 判断 |
| `.lib` 是 32 位 | `dumpbin /headers vendor.lib \| findstr machine` | 换 x64 版本 |
| C++ 名字修饰不匹配 | 符号名带 `?` `@@` | 厂商头缺 `extern "C"`，自己包一层 |

```cpp
// 厂商头没写 extern "C" 时
extern "C" {
#include "vendor_api.h"
}
```

### `LNK2019` 指向 `WSAStartup` / `CertOpenStore` / `RegOpenKeyEx`

厂商库隐式依赖系统库。**用 `PublicSystemLibraries`**（`ModuleRules.cs:1348`），
不要塞进 `PublicAdditionalLibraries`：

```csharp
if (Target.Platform == UnrealTargetPlatform.Win64)
{
    PublicSystemLibraries.AddRange(new string[]
    {
        "ws2_32.lib",    // socket / 网络
        "crypt32.lib",   // 证书 / 加密
        "advapi32.lib",  // 注册表 / 服务
        "cabinet.lib",   // 压缩
    });
}
```

对照表：

| 厂商库类型 | 常见隐式依赖 |
|---|---|
| 网络 / 加密 | `ws2_32`, `crypt32`, `secur32`, `bcrypt` |
| 压缩 | `cabinet`, `zlib`(引擎自带) |
| 音视频 | `winmm`, `mfplat`, `ole32` |
| 系统信息 / 注册表 | `advapi32`, `shell32`, `version` |

### `LNK2038 mismatch detected for 'RuntimeLibrary'`

厂商 `.lib` 用 `/MT`（静态 CRT）编的，UE 用 `/MD`（动态 CRT）。
**没有 Build.cs 侧的解法** —— 必须找厂商要 `/MD` 版本，或者拿源码自己按 `/MD` 重编。

### `LNK4099 PDB not found`

只是警告，可忽略。想消掉就把厂商的 `.pdb` 和 `.lib` 放同一目录。

---

## 阶段 3：编辑器加载失败

### 启动弹窗 "Failed to load vendor.dll"

说明你的显式加载生效了（好事，至少不是崩）。DLL 不在期望路径。

```cpp
// 在 StartupModule 里把实际路径打出来再对照
UE_LOG(LogTemp, Warning, TEXT("looking for DLL at: %s"), *DllPath);
UE_LOG(LogTemp, Warning, TEXT("exists = %d"),
    FPaths::FileExists(DllPath) ? 1 : 0);
```

常见成因：

1. `RuntimeDependencies` 用了**单参数**形式 —— 只声明依赖，不做拷贝。
   改成两参数：`Add(TargetPath, SourcePath)`（`ModuleRules.cs:408`）。
2. 清过 `Binaries/` 但没重新完整构建 —— 拷贝动作只在构建时发生。
3. 路径大小写 —— Windows 不敏感，Linux 敏感，跨平台时会突然炸。

### 编辑器直接崩、没有任何提示

用了隐式链接但 DLL 缺失，且**没有** `PublicDelayLoadDLLs`。
加上 delay-load，崩溃会推迟到首次调用，再配合显式 `GetDllHandle` 检查就能变成可读报错。

---

## 阶段 4：运行时崩溃

### 调用某个厂商函数时崩

| 原因 | 判定 |
|---|---|
| 调用约定不符 | 厂商是 `__stdcall`，头里没标 → 参数栈错乱 |
| 结构体对齐不同 | 厂商用 `#pragma pack(1)`，UE 默认 8 → 字段读错位 |
| 传了 `FString` 的裸指针 | `*FString` 是 `const TCHAR*`(UTF-16)，厂商要 UTF-8 |

```cpp
// 对齐：包裹厂商结构体定义
#pragma pack(push, 1)
#include "vendor_types.h"
#pragma pack(pop)

// 字符串：显式转换，别直接传
FTCHARToUTF8 Conv(*MyString);
vendor_set_name(Conv.Get());   // Conv 必须在调用期间存活
```

**`FTCHARToUTF8` 是临时对象** —— 写成 `vendor_set_name(TCHAR_TO_UTF8(*S))` 时转换结果在
分号处就析构了，厂商如果异步持有该指针就是野指针。需要留存时先拷进 `TArray<uint8>`。

### 崩在线程里

厂商库大多**不是线程安全**的。UE 会在多个线程调你的代码（TaskGraph、AsyncLoading）。
用 `FCriticalSection` 串行化，或把所有厂商调用锁死在 GameThread。

---

## 阶段 5：打包失败

### 打包阶段 `failed to copy` / 产物里没有 DLL

```csharp
// ✅ 两参数：目标在前，源在后
RuntimeDependencies.Add("$(BinaryOutputDir)/vendor.dll", SourceDllPath);

// ❌ 单参数：只声明，不拷贝
RuntimeDependencies.Add("$(PluginDir)/Binaries/ThirdParty/vendor.dll");
```

可用变量：`$(BinaryOutputDir)`、`$(TargetOutputDir)`、`$(PluginDir)`、`$(ProjectDir)`、`$(EngineDir)`。

### Development 能打包，Shipping 不行

- Shipping 会剥离 `Type: "Editor"` / `"DeveloperTool"` 的 module。厂商调用不能在那些 module 里。
- `.uplugin` 的 `PlatformAllowList` 要覆盖目标平台。

### Marketplace 校验被拒

- [ ] `Resources/Icon128.png` 存在且是 128×128 PNG
- [ ] 没有绝对路径（`D:\...`）写死在 Build.cs 里
- [ ] `.uplugin` 的 `EngineVersion` 字段与目标引擎一致

---

## 阶段 6：干净机器上跑不起来

**开发机能跑不代表用户能跑。** 开发机的 DLL 可能是从 `PATH`、系统目录或 VS 安装目录找到的。

| 缺什么 | 现象 | 修 |
|---|---|---|
| 厂商 DLL 没进包 | 启动即 "找不到 vendor.dll" | 阶段 5 的 `RuntimeDependencies` |
| MSVC 运行时 | "缺少 VCRUNTIME140.dll" | 随包附带 VC++ Redistributable，或让厂商提供静态版 |
| DirectX / 系统组件 | 特定功能才崩 | 在安装器里声明依赖 |

**验证方法**：在一台没装 Visual Studio、没装 UE 的机器（或干净虚拟机）上跑打包产物。
这是唯一能真正验证的方式。

---

## 快速自检脚本 / Quick self-check

接入完成后，按顺序全部走一遍：

```
[ ] 1. 完整重建：删 Binaries/ Intermediate/ 后 Build 通过
[ ] 2. 编辑器启动无弹窗、无 Error 级日志
[ ] 3. PIE 里调用厂商功能正常
[ ] 4. 打 Development 包，运行正常
[ ] 5. 打 Shipping 包，运行正常
[ ] 6. 拷到干净机器，运行正常
```

跳过第 1 步是最常见的错误 —— 增量构建会掩盖掉一半的配置问题。
