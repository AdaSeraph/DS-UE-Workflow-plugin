# UnLua — Lua 侧 API 面与规范写法 / Lua-side API surface and canonical patterns

来源：`Tencent/UnLua @ 3f112e8` 的 `Docs/CN/*.md`、`Content/Script/Tutorials/*.lua`、
`Plugins/UnLua/Source/UnLua/Public/*.h`，2026-08-09 读盘。

> 版本前提：以下 API 面属于 UnLua 2.3.6（官方支持到 UE 5.3）。移植到 5.8 后
> **调用形状不变**，但 Enhanced Input 部分的签名必须按 SKILL.md §1 断点 3 修正。

---

## 1. 全局入口 Globals

| 名字 | 作用 |
|---|---|
| `UE` | 引擎类型根表。懒加载，用到才注册。仅 `WITH_UE4_NAMESPACE` 开启时存在（默认开） |
| `UnLua.Class([父模块名])` | 建一个"类" table，提供封装/继承。`require "UnLua"` 后可用 |
| `NewObject(Class, Outer, Name, ModuleName)` | 建 `UObject`。`Outer` 传 nil 用 `TransientPackage`（2.3.5 起）|
| `LoadObject(路径)` | 等价 `UE.UObject.Load(...)` |
| `LoadClass(路径)` | 等价 `UE.UClass.Load(...)` |
| `GetUProperty` / `SetUProperty` | 显式读写某 `UObject` 的 `UProperty` |
| `RegisterClass` / `RegisterEnum` | 手动注册类型到 Lua |
| `UEPrint` | `UE_LOG` + `PrintString` 包装；`require "UnLua"` 后覆盖原生 `print` |
| `UnLua.Ref` / `UnLua.Unref` | 引用代理，见 SKILL.md §5 |
| `UnLua.PackagePath` | require 搜索路径（**改 `package.path` 无效**）|
| `UnLua.Input` | 传统输入的细粒度绑定模块 |

---

## 2. 类型访问 Type access

```lua
-- C++ 类：C++前缀 + 类名
local Lib = UE.UKismetSystemLibrary
local V   = UE.FVector()          -- USTRUCT 直接构造
V.X = 256.0                       -- UPROPERTY 直接读写

-- 蓝图类：必须 Load，2.2.0 起 UE.XXX 拿不到蓝图类型
local WidgetClass = UE.UClass.Load("/Game/Core/UI/UMG_Main.UMG_Main_C")

-- 枚举
print(UE.EAttachmentRule.SnapToTarget)              -- C++ 枚举
local MyEnum = UE.UObject.Load("/Game/Enums/MyEnum") -- 蓝图枚举 UUserDefinedEnum
print(MyEnum.Value1)
print(UE.EObjectTypeQuery.Player)                   -- 项目自定义碰撞枚举，按配置名直接访问
print(UE.ETraceTypeQuery.Weapon)
```

带空格的蓝图函数名用 `[]`：

```lua
self["function name with space"](self)   -- 实例函数，self 要显式传
```

---

## 3. 输出参数 —— 三种写法，性能差别很大

UE 的"输出值" = **非常量参数** + **返回参数**，各自再分基本类型（bool/int/number/string）
与非基本类型（userdata）。

**基本类型**：直接多返回值接。

```lua
local Level, Health, Name = self:GetPlayerBaseInfo()
```

**非基本类型**：三种写法，**循环里必须用第 2/3 种**。

```lua
-- 1. 最直观，每次调用新建 userdata —— 循环里最慢
local Location = self:GetCurrentLocation()

-- 2. 复用外部对象，接近 C++ 写法 —— 循环里首选
local Location = UE.FVector()
self:GetCurrentLocation(Location)

-- 3. 复用 + 拿引用（等价于 2 之后再赋值一次）
local Location = UE.FVector()
local LocationCopy = self:GetCurrentLocation(Location)
```

覆写带返回值的蓝图事件时，**依次返回 返回值 + Out 参数**；不返回的 Out 参数默认原样返回传入值：

```lua
function BP_PlayerCharacter_C:GetCharacterInfo(HP, Position, Name)
    return true, 99, UE.FVector(128.0, 128.0, 0.0), "Marcus"
end
```

> 有两个兼容开关会改变这里的行为：**返回值顺序**（老版本 Out 参数在前）和
> **传参方式**（老版本按指针传，需手动 `Copy`/`ToTable`；关掉改为自动拷贝）。
> 接手老代码前先看 `UnLuaSettings.ini`。

### 默认参数

标了 `BlueprintCallable` / `Exec` 的 `UFUNCTION`，有默认值的参数在 Lua 里可以省略：

```lua
Widget:AddToViewport()    -- 等价 AddToViewport(0)
```

由 `UnLuaDefaultParamCollector`（UHT 阶段的编码模块）收集，不是运行时推断。

---

## 4. Latent 函数 —— 必须在协程里

```lua
coroutine.resume(coroutine.create(function(GameMode, Duration)
    UE.UKismetSystemLibrary.Delay(GameMode, Duration)
end), self, 5.0)
```

同步风格写异步。`Delay` / `MoveTo` / `LoadAsset` 这类都走这条路。

---

## 5. 委托 Delegates

第一个参数是 `UObject`，**决定回调的生命周期**：对象失效则回调自动失效。
所以业务代码**不强制**手动解绑（成对写仍是好习惯）。

```lua
-- 单播 FScriptDelegate
self.Track.InterpFunc:Bind(self, self.OnUpdate)
self.Track.InterpFunc:Unbind(self, self.OnUpdate)
self.Track.InterpFunc:Execute(0.5)

-- 多播
self.Button.OnClicked:Add(self, self.OnClicked)
self.Button.OnClicked:Remove(self, self.OnClicked)
self.Button.OnClicked:Clear()
self.Button.OnClicked:Broadcast()

-- 赋值即绑定
self.Track.InterpFunc = { self, self.OnUpdate }

-- 作为参数传（等价蓝图 Set Timer by Event）
self.TimerHandle = UE.UKismetSystemLibrary.K2_SetTimerDelegate({ self, self.OnTimer }, 1, true)
UE.UKismetSystemLibrary.K2_ClearAndInvalidateTimerHandle(self, self.TimerHandle)
```

> 2.3.6 修过"同一 Lua 函数绑多个不同签名的代理导致崩溃"（issue #660）。
> 一个 Lua 函数绑多处时，签名要一致。

---

## 6. 输入绑定 Input

### 传统输入（Action / Axis Mappings）

按命名约定自动绑：

```lua
function M:SpaceBar_Pressed(Key) end     -- {KeyName}_Pressed / _Released
function M:Fire_Pressed(Key) end         -- Action Mapping 名
function M:MoveForward(value) end        -- Axis Mapping 名
```

`{KeyName}` 取自 `EKeys`（`InputCoreTypes.h`）。

细粒度控制（含修饰键）用 `UnLua.Input`：

```lua
local BindKey = UnLua.Input.BindKey
BindKey(M, "C", "Pressed", function(self, Key) end)
BindKey(M, "C", "Pressed", function(self, Key) end, { Ctrl = true })
```

### Enhanced Input

```lua
UnLua.EnhancedInput.BindAction(M, "/Game/Input/IA_Jump.IA_Jump", "Triggered",
    function(self, ActionValue, ElapsedTime, TriggeredTime) end)
```

`TriggerEvent` 取 `ETriggerEvent` 的名字。实现走
`UEnhancedInputActionDelegateBinding` + `FBlueprintEnhancedInputActionBinding`，
按 `InputAction.ValueType` 选 4 个签名函数之一
（`EnhancedInputActionDigital` / `Axis1D` / `Axis2D` / `Axis3D`）。

> ⚠️ **5.8 上这条路有签名漂移**，见 SKILL.md §1 断点 3。移植未完成前不要依赖它。
> 另外在 5.8 上 IMC 的按键绑定已移到 `DefaultKeyMappings` 结构（顶层 `Mappings` 读出来是空的）
> —— 那是资产侧的事，与这里的委托绑定正交，但排查输入问题时两边都要看。

---

## 7. 网络 Networking

```lua
function M:SomeFunc_RPC(...) end      -- 覆写蓝图 RPC 函数实现
function M:OnRep_SomeVar() end        -- 覆写变量同步通知
```

```lua
if not self:HasAuthority() then return end
```

编辑器可模拟服务端/客户端。`SUPPORTS_RPC_CALL` 宏在 2.3.5 已从代码移除，
对应设置项"启用 RPC 调用支持"标记为**已过时、未来版本移除**。

> 用 Mover + NetworkPrediction 的项目走自管复制，**不经过蓝图 RepNotify**，
> 这套覆写接不上。见 SKILL.md §6。

---

## 8. 动画通知 Anim notify

```lua
function ABP_PlayerCharacter_C:AnimNotify_NotifyPhysics()
    UBPI_Interfaces_C.ChangeToRagdoll(self.Pawn)
end
```

命名必须是 `AnimNotify_` + 通知名。

---

## 9. 容器 Containers

原生访问 `TArray` / `TSet` / `TMap`，无需转换拷贝。
默认静态导出的类型：

- 基础：`UObject` `UClass` `UWorld`
- 容器：`TArray` `TSet` `TMap`
- 数学：`FVector` `FVector2D` `FVector4` `FQuat` `FRotator` `FTransform`
  `FColor` `FLinearColor` `FIntPoint` `FIntVector`

> 2.3.6 修过 TArray `Add` 的内存对齐崩溃（#668）和 TMap `Values` 遍历崩溃（#583）。
> 开着**悬垂指针检查**时，容器/结构体引用在一次 C++→Lua 调用结束后即失效，不要跨帧缓存。

---

## 10. 静态导出 Static export（绕过反射，给非 UObject 类型用）

```cpp
BEGIN_EXPORT_CLASS(Vec3, float, float, float)   // ... = 构造参数列表
    ADD_PROPERTY(x)
    ADD_BITFIELD_BOOL_PROPERTY(bFlag)
    ADD_FUNCTION(Set)
    ADD_NAMED_FUNCTION("Equals", operator==)
    ADD_FUNCTION_EX("Get", Vec3&, Get)                      // 重载消歧义
    ADD_CONST_FUNCTION_EX("GetCopy", void, Get, Vec3&)
    ADD_STATIC_FUNCTION(Cross)
    ADD_STATIC_FUNCTION_EX("MulScalar", Vec3, Multiply, const Vec3&, float)
END_EXPORT_CLASS()
IMPLEMENT_EXPORTED_CLASS(Vec3)
```

反射类型用 `BEGIN_EXPORT_REFLECTED_CLASS(UObjectType)`。

全局函数：`EXPORT_FUNCTION(RetType, Function, ...)` / `EXPORT_FUNCTION_EX(Name, ...)`。

枚举：

```cpp
BEGIN_EXPORT_ENUM(EHand)
    ADD_ENUM_VALUE(LeftHand)        // 无作用域枚举
END_EXPORT_ENUM(EHand)

BEGIN_EXPORT_ENUM(EEye)
    ADD_SCOPED_ENUM_VALUE(LeftEye)  // enum class
END_EXPORT_ENUM(EEye)
```

> 这套宏大量用 `TChooseClass`（`UnLuaEx.inl`），是 5.8 弃用告警的主要来源。
> 见 SKILL.md §1 断点 2。

---

## 11. C++ 侧 API（`namespace UnLua`）

| 分类 | 成员 |
|---|---|
| 生命周期 | `Startup` `Shutdown` `CreateState` `GetState` |
| 加载/执行 | `LoadFile` `RunFile` `LoadChunk` `RunChunk` |
| 调 Lua | `Call(L, FuncName, Args...)`、`CallTableFunc(L, TableName, FuncName, Args...)` |
| 栈 | `Get` `Push`/`PushXXX` `IsType`、`FCheckStack`（栈平衡断言）、`FAutoStack`（自动恢复）|
| 诊断 | `ReportLuaCallError` `GetStackVariables` `GetLuaCallStack` |
| 路径 | `GLuaSrcRelativePath` `GLuaSrcFullPath` |
| 封装类型 | `FLuaEnv` `FLuaTable` `FLuaValue` `FLuaFunction` `FLuaRetValues` `FLuaIndex` |

### 全局委托 `FUnLuaDelegates` —— 集成时的挂载点

`OnLuaStateCreated`、`OnLuaContextInitialized`、`OnPreLuaContextCleanup`、
`OnPostLuaContextCleanup`、`OnPreStaticallyExport`、`OnObjectBinded`、`OnObjectUnbinded`、
`ReportLuaCallError`（自定义报错处理）、`ConfigureLuaGC`（覆盖 `lua_gc` 参数）、
`LoadLuaFile`（**自定义加载器 —— 热更/加密/打包策略的挂载点**）。

### 编译期宏（`UnLua.Build.cs`）

`AUTO_UNLUA_STARTUP`(默认开) `WITH_UE4_NAMESPACE`(开) `SUPPORTS_COMMANDLET`(开)
`ENABLE_TYPE_CHECK`(开) `UNLUA_ENABLE_DEBUG`(关)。
`SUPPORTS_RPC_CALL` 已于 2.3.5 移除。

---

## 12. 模块构成 Modules

| 插件 / 模块 | 作用 |
|---|---|
| `UnLua` | 运行时核心 |
| `UnLuaEditor` | 模板生成 / 智能提示导出 / 控制台命令 |
| `UnLuaDefaultParamCollector` | UHT 阶段收集 `UFUNCTION` 默认参数 |
| `UnLuaExtensions` | 第三方库集成示例（LuaSocket —— 纯 Lua 调试器需要）|
| `UnLuaTestSuite` | 自动化测试：API 规范 + issue 回归 |

`UnLuaTestSuite` 在移植时是**资产**：移植后先跑它，比手动 PIE 验证覆盖率高得多。
