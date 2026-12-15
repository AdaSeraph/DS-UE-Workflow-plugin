---
name: ue-unlua
description: UnLua Lua scripting for UE — bindings, overrides, GC rules, and the 5.4+ compatibility gate (upstream stops at 5.3). Triggers on UnLua, Lua scripting, hot reload, UnLuaInterface, UnLua.Class, self.Overridden, LuaPanda. 中文触发：UnLua/蓝图走 Lua/脚本层/Lua 热更/Lua 绑定。
user-invocable: true
metadata:
  version: 1.0.0
  upstream: Tencent/UnLua @ 3f112e8 (last functional commit 2023-11-29)
  verified: 2026-08-09 — UnLua source read at 3f112e8; every 5.8 claim checked against UE engine source, Build.version 5.8.1
  argument-hint: '[UnLua or Lua scripting question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-unlua/SKILL.md
---

> **DSH invocation:** `/ue-unlua [UnLua or Lua scripting question]`

# UnLua — Lua 脚本层 / scripting layer

UnLua 用**零胶水代码**把 Lua 接进 UE 的反射系统：Lua 侧直接读写 `UCLASS` /
`UPROPERTY` / `UFUNCTION` / `USTRUCT` / `UENUM`，并且能**整个替换掉蓝图事件的实现**。
它是腾讯内部约四十个项目在用的方案，架构上是成熟的。

UnLua wires Lua into UE's reflection system with **zero glue code** — Lua reads and
writes `UCLASS` / `UPROPERTY` / `UFUNCTION` / `USTRUCT` / `UENUM` directly, and can
**wholesale replace the implementation of a Blueprint event**. It is battle-tested
(~40 shipped Tencent projects).

It also has not had a functional commit since **2023-11-29**. Start at §1.

---

## Activation / 何时用

- **前置闸门**：本 skill §1 —— 上游 UnLua 停更于 2023-11、官方支持止于 UE 5.3，**在 5.8 上开箱即炸**。规划任何 Lua 工作前先过闸门
- Trigger —— UnLua 绑定、`UnLuaInterface` / `GetModuleName`、Lua 覆写蓝图事件、`UE.` 访问引擎类型、Lua 侧 GC 报错
- Trigger —— 评估「蓝图逻辑走 Lua」的可行性与代价

**不适用**：Mover / NetworkPrediction 与 GAS 预测路径（UnLua 够不着，见 §6）；蓝图本身的架构决策 → `ue-blueprint-specialist`。


## 1. 先过闸门：5.8 兼容性 / The 5.8 gate — read this first

**不要在没过这一节之前规划任何 Lua 工作。** 本节结论以 **5.8.1** 为基准
（2026-08-09 读盘核实）。落到任何工程前先读 `<ENGINE>/Engine/Build/Build.version`
确认实际版本——版本不同，下面这张兼容性表要重跑。

| 事实 Fact | 证据 Evidence |
|---|---|
| 上游最后一次**功能**提交 = 2023-11-29 | `git log` @ `3f112e8`；此后唯一提交是 2025-07-07 改 LICENSE 公司主体 |
| 官方支持天花板 = **UE 5.3** | `CHANGELOG.md` 最新条目 `[2.3.6] - 2023-11-6 / 增加：对UE5.3的支持` |
| 5.4 / 5.5 编译失败**至今未修** | 上游 issue [#710](https://github.com/Tencent/UnLua/issues/710)（5.4.2）、[#731](https://github.com/Tencent/UnLua/issues/731)（5.5） |
| README 写的 "4.17.x - 5.x" **不可信** | 那句话从 5.3 时代起就没改过；`ENGINE_MINOR_VERSION` 判断在源码里最高只到 `26`（UE4 时代），UE5 分支全靠 `ENGINE_MAJOR_VERSION > 4` 兜底 |

**结论：UnLua 开箱即用地装到 5.4+ 的工程上，第一步就炸。** 需要一次移植。
好消息是——**移植是机械的，不是架构性的**（见下）。

**Bottom line: dropping upstream UnLua into this project fails at the first build step.**
A port is required. The good news is the port is **mechanical, not architectural.**

### 已坐实的断点 Verified breakpoints (checked against 5.8.1 source)

1. **`Lua.Build.cs:445` 引用 `WindowsCompiler.VisualStudio2019` — 该枚举值在 5.8 已删除。**
   5.8 的 `UEBuildWindows.cs:149-159` 枚举从 `VisualStudio2022` 起，并新增 `VisualStudio2026`。
   → 硬性 **CS0117**，发生在 build script 编译期，**早于任何 C++ 编译**。这是你会撞到的第一个错。

2. **`TChooseClass` 在 5.8 被标记弃用。** `Templates/ChooseClass.h:5` =
   `UE_DEPRECATED_HEADER(5.8, "ChooseClass.h has been deprecated, please use std::conditional instead.")`。
   头文件**仍在**（所以能编过，带警告），但 UnLua 有 10 处使用
   （`UnLuaEx.inl` ×8、`UnLuaLegacy.h` ×2）。开 warnings-as-errors 就是硬错。
   UE6 极可能直接删——**移植时应换 `std::conditional`，不要只补 include。**

3. **Enhanced Input 签名漂移（最隐蔽的一个）。**
   UnLua 在 `UnLuaManager.h:65-74` 自己声明了 4 个签名函数，形如
   `EnhancedInputActionDigital(bool ActionValue, float ElapsedSeconds, float TriggeredSeconds)` —— **3 个参数**。
   5.8 的引擎侧走 `FEnhancedInputActionHandlerDynamicSignature`
   （`EnhancedInputComponent.h:33`），实际派发是
   `Delegate.Execute(ActionData.GetValue(), GetElapsedTime(), GetTriggeredTime(), GetSourceAction())`
   （同文件 `:356-358`）—— **4 个参数**，且 K2Node 生成的事件把两个时间参数建为
   `PC_Real/PC_Double`（`K2Node_EnhancedInputAction.cpp:161-162`）。
   → 参数块布局对不上。**这个不会编译报错，只会在运行时给你错值。**
   移植时必须把这 4 个签名函数补成 4 参数并核对类型。

4. **核心机制在 5.8 完好无损 —— 这是移植可行的根据。**
   UnLua 覆写蓝图函数靠两条路：换 thunk (`UFunction::SetNativeFunc`) 和注入自定义
   opcode（magic header = `{EX_StringConst,'L','U','A','\0',EX_UInt64Const}`，
   `LuaFunction.cpp:23`）。5.8 里这些全在：
   `UFunction::GetNativeFunc/SetNativeFunc`（`Class.h:2610/2620`）、
   `EX_StringConst = 0x1F` / `EX_UInt64Const = 0x36`（`Script.h:227/250`）、
   `UEnhancedInputActionDelegateBinding` + `FBlueprintEnhancedInputActionBinding`
   （`EnhancedInputActionDelegateBinding.h:14/33`）。
   → **没有架构级阻塞。** 是一堆 API 更名/弃用/签名对齐的活。

### 起步基线 Starting baseline

不要从 `Tencent/UnLua` master 起步。社区分支
[`vslsr/UnLua-For-UE5.7`](https://github.com/vslsr/UnLua-For-UE5.7) 已经做过同一类修复
（Build.cs 弃用配置、替换 `TChooseClass`、迁移到 5.7 反射 API、更新第三方扩展）。
**5.7 → 5.8 比 5.3 → 5.8 短得多。**

Caveat（照实说）：那是个人维护的分支，README 自己也让你"按需合并"，且**未经本 skill 验证**。
把它当起点，不当成品。移植清单见 [references/ue58-port.md](references/ue58-port.md)。

### 决策提示 Decision prompt

如果用户还没明确表态，在动手前先摆清代价：这不是"装个插件"，是**接手维护一个上游已停更
2.7 年的引擎级插件**。UnLua 深耦合 Blueprint VM 字节码布局，每次升引擎都要重走一次移植。
用户已明确要走这条路时，照做，把成本写进计划，不要反复劝。

---

## 2. 绑定模型 The binding model

一个 `UObject` 要"变成 Lua 的"，必须绑到一个 **Lua 模块路径**：相对
`{工程}/Content/Script` 的路径，用**半角点号**分隔，例如 `Weapon.BP_DefaultProjectile_C`。

### 静态绑定 Static binding — 给类用

C++ 或蓝图实现 `UnLuaInterface`，在 `GetModuleName()` 里返回模块路径。
接口定义（`UnLuaInterface.h`）只有一个函数：

```cpp
UFUNCTION(BlueprintNativeEvent)
FString GetModuleName() const;
```

### 动态绑定 Dynamic binding — 给运行时 spawn 的实例用

模块路径作为**最后一个参数**传给 `SpawnActor` / `NewObject`：

```lua
-- Actor
local Proj = World:SpawnActor(ProjClass, Transform,
    UE.ESpawnActorCollisionHandlingMethod.AlwaysSpawn, self, self.Instigator,
    "Weapon.BP_DefaultProjectile_C")

-- 非 Actor
local Widget = NewObject(WidgetClass, self, nil, "Tutorials.IconWidget")
```

### 想批量、按规则自动绑 → `ULuaModuleLocator`

默认要手填 `GetModuleName`。继承 `ULuaModuleLocator` 可以定规则
（例：`Content/Blueprints/**` 全部映射到 `Content/Script` 下同名脚本、自动剥 `BP_` 前缀）。
**31 个蓝图类要成规模上 Lua 时，这是正确做法**，比逐个手填可控得多。

### 编辑器常驻类型的坑 Resident-type pitfall

`UBlueprintFunctionLibrary` / `UAnimNotifyState` 这类对象退出 PIE 后**不销毁**，
第二次进 PIE 时 UnLua 捕获不到构造事件 → 绑定失效。
解法：加进设置里的**预绑定类型列表**。

---

## 3. 覆写：引擎怎么调到 Lua / Override — engine calls into Lua

在 Lua 模块的返回 table 上声明同名函数，就替换掉了原实现。

```lua
local M = UnLua.Class()          -- 可传父模块名：UnLua.Class("BP_CharacterBase_C")

function M:ReceiveBeginPlay()
    self.Overridden.ReceiveBeginPlay(self)   -- 注意：点号 + 显式 self
end

return M
```

可覆写的范围（`Features.md`）：
- 蓝图里**所有**事件和函数
- 标了 `BlueprintImplementableEvent` / `BlueprintNativeEvent` 的 `UFUNCTION`
- 动画通知：`AnimNotify_{通知名}`
- 网络：`{函数名}_RPC`、`OnRep_{变量名}`
- 传统输入：`{KeyName}_Pressed` / `{KeyName}_Released` / `{AxisName}`

### 四条必踩的坑 Four rules that will bite

1. **函数名用 C++ 的名字，不是蓝图里显示的名字。** 蓝图里的 `BeginPlay` 实际是
   `ReceiveBeginPlay`——`meta=(DisplayName="BeginPlay")` 只是给人看的。所有
   `Receive*` 前缀同理。
2. **`self.Overridden.Foo(self, ...)` 用点号，不能写 `self.Overridden:Foo(...)`。**
3. **覆写 `ReceiveTick` 不生效**，除非蓝图侧的 Tick 事件本来就是开的
   （C++ 设 `bCanEverTick=true`，或蓝图里真的放了 `Event Tick` 节点）。
   这是 UE 自己的行为（`FKismetCompilerContext::SetCanEverTick()`），不是 UnLua 的 bug。
4. **只能覆写整个函数，不能覆写函数的一半。** 要局部替换就先在蓝图里
   Collapse To Function，再覆写那个函数。

---

## 4. 反向：Lua 怎么调引擎 / Lua calls into UE

```lua
local Widget = UE.UWidgetBlueprintLibrary.Create(self, UE.UClass.Load("/Game/Core/UI/UMG_Main_C"))
Widget:AddToViewport(0)
```

`UE` 是全局表，**懒加载**——用到才注册，不用担心一次性加载开销。
类名规则 = `C++前缀 + 类名`，蓝图类型再加 `_C` 后缀（`AActor` / `ABP_PlayerCharacter_C`）。

> **2.2.0 起 `UE.XXX` 只能拿 C++ 类型。** 蓝图类型必须先
> `UE.UClass.Load("/Game/Path/Asset.Asset_C")`。这是最常见的"为什么 `UE.` 点不出我的蓝图"。

完整 API 面（out 参数三种写法及其性能差、latent 函数与协程、委托绑定/广播、
容器、枚举、静态导出宏）见 [references/lua-api.md](references/lua-api.md)。

---

## 5. GC 与所有权 —— UnLua 最容易出线上事故的地方

**2.2 版本起，Lua 环境不再对 `UObject` 加引用。** 这修掉了老版本的内存泄漏，
但代价是：**Lua 里持有的对象会被 UE GC 掉**，然后你看到

```
attempt to read property on released object
```

这不是 bug，是设计。三个解法，按优先级：

1. **挂到某个 `UPROPERTY` 上**（C++ 的或蓝图的都行）—— 首选，因为引用链是显式的
2. `AddToRoot()` —— 粗暴，容易忘了摘
3. `UnLua.Ref(Object)` 建引用代理 —— 同一对象重复 `Ref` 返回同一代理，不会重复引用；
   置 `nil` 后下次 luagc 解除；也可以 `UnLua.Unref(Object)` 立即强制解除

代理的妙用是**把 Lua 侧生命周期同步到 UE 侧**：把 `Ref` 存进某个已在 UE 引用链上的
对象的 Lua table 里，那个对象被 UEGC 时，table 可被 LuaGC，代理随之释放。

UMG 的完整释放顺序（`11_ReleaseUMG.lua`）：
`self:Release()` 解 C++ 侧对 LuaTable 的引用 → 确保 Lua 侧无其他引用 → LuaGC →
C++ 收到 `UObject_Delete` → 确保 C++ 侧无其他引用 → UEGC。

排查命令：`Obj List Class=Foo_C`、`Obj Refs Name=Foo_C_0`。

**委托不必手动解绑**：绑定第一个参数是 `UObject`，对象失效则回调自动失效。
成对绑定/解绑仍是好习惯，但不是正确性要求。

---

## 6. 项目适不适合 Project fit — 诚实评估

先数现状：`Source/` 的 C++ 文件与行数、`Content/` 里 BP_/ABP_/WBP_ 蓝图类的个数，
以及架构决策（ADR）定的是**厚 C++**（GAS 技能、Mover 移动、连段流程在 C++）还是厚蓝图。

**这决定了 UnLua 的收益面在哪：**

| 适合走 Lua ✅ | 不适合 ❌ |
|---|---|
| UMG / HUD 逻辑（`WBP_*`）—— 迭代最快、最吃热重载 | Mover / NetworkPrediction 路径 —— 走的是自管复制，不经过蓝图 RepNotify，UnLua 的 replication 覆写（`OnRep_*` / `*_RPC`）接不上 |
| 关卡脚本、触发器、任务/对话流程 | GAS 能力的预测执行路径 —— 预测窗口里跨语言边界，收益不明、风险高 |
| AI 行为的高层决策（BT task 之上的编排） | `ProduceInput` / `GenerateMove` 这类 worker 线程回调 —— UnLua 是游戏线程模型 |
| 数值/配置驱动的战斗参数编排 | 每帧热路径 |

**要点：UnLua 的核心卖点是"替换蓝图事件实现"。厚 C++ 的项目蓝图本来就薄，
杠杆比典型 UnLua 项目小。** 这时"后期蓝图类走 Lua"是正确用法——
把现有蓝图类的逻辑搬到 Lua、蓝图退化成纯资产容器。
只是别指望它能碰 Mover/GAS 那半边。

---

## 7. 工具链 Toolchain

| 事项 | 做法 |
|---|---|
| **智能提示** | UnLua 工具栏 → 导出智能提示 → 生成到 `Plugins/UnLua/Intermediate/IntelliSense`。VSCode 把 `Script` 和 `IntelliSense` 一起加进 workspace（照抄 `TPSProject.code-workspace`），之后自动刷新 |
| **调试** | LuaPanda 或 LuaHelper（VSCode 插件）。`LuaPanda.lua` 放进 `Content/Script`，代码里 `require("LuaPanda").start("127.0.0.1",8818)`。依赖 luasocket → 确认 `Plugins/UnLuaExtensions` 在 |
| **热重载** | 设置里三档：自动 / 手动（`Alt+L`）/ 关闭 |
| **控制台** | `lua.do <code>`、`lua.dofile <模块路径>`、`lua.gc` |
| **打包** | Lua 不是 asset —— 必须把 `Script` 目录加进 **Additional Non-Asset Directories to Package**，否则打包后加载不到 |
| **热更** | 默认加载器优先读 `FPaths::ProjectPersistentDownloadDir()`；`require "A.B.C"` 先试 `Saved/PersistentDownloadDir/Content/Script/A/B/C.lua` 再试包内 |
| **自定义搜索路径** | 改 `package.path` **无效**（UE 有自己的文件系统）。改 `UnLua.PackagePath`，默认值 `Content/Script/?.lua;Plugins/UnLua/Content/Script/?.lua` |

关键设置项（`UnLuaSettings.ini`；全表见 `Docs/CN/Settings.md`）：

- **启用类型检查** —— 本地开发开、发布关（性能）
- **无限循环检测** —— 设超时秒数防 Lua 死循环卡死；只拦字节码层，C++ 层死循环拦不住
- **悬垂指针检查** —— 禁止 Lua 缓存结构体/容器引用，一次调用结束即标记失效
- **Lua 环境分配器** —— 默认全进一个环境；需要隔离（多 GameInstance / UI 框架冲突）用
  `ULuaEnvLocator_ByGameInstance`。**隔离不是沙箱**，仍能通过 UE 接口互访
- **启用 FText 支持** —— 默认关，`FText` 按 lua string 传会**丢多语言信息**。要本地化就开

---

## 8. 动手前 Before you write any of this

1. **先过 §1 的闸门。** 没完成移植就写 Lua 业务代码 = 写在跑不起来的地基上。
2. **移植走 plan-approval**：这是引擎级插件改动——先批实现计划，再落地，再跑 `/ue-build`
   （本模板的完整编排见 `<STUDIO>/docs/code-pipeline.md`）。
3. **所有 5.8 API 断言对 `<ENGINE>` 源码核实**，不要信 UnLua 文档里的版本说法，
   也不要信 pre-cutoff 记忆（见 `/learn-engine-api`）。
4. 本 skill 的 5.8 结论核实于 **2026-08-09**。换引擎版本后重跑
   [references/ue58-port.md](references/ue58-port.md) 的核实清单。

## 相关 Related

- [references/lua-api.md](references/lua-api.md) — Lua 侧完整 API 面与规范写法
- [references/ue58-port.md](references/ue58-port.md) — 5.8 移植清单（逐条带证据）
- `ue-blueprint-specialist` agent — 蓝图/C++ 边界决策；Lua 层加进来后边界变三方
- `/learn-engine-api` — 对本地引擎源码核实 API
- `ue-input-system` — Enhanced Input；与 §1 断点 3 直接相关

## Verification Checklist

- [ ] **已过 §1 闸门** —— 移植状态明确（未移植就不要写 Lua 业务代码）
- [ ] 绑定路径明确：静态（`UnLuaInterface`）还是动态（`SpawnActor`/`NewObject` 末参）
- [ ] 模块路径相对 `Content/Script`、用半角点号分隔
- [ ] 覆写用的是 **C++ 函数名**（`ReceiveBeginPlay` 而非蓝图显示的 `BeginPlay`）
- [ ] `self.Overridden.Foo(self, ...)` 用**点号**并显式传 `self`
- [ ] Lua 侧持有的 `UObject` 有明确引用链（UPROPERTY / `AddToRoot` / `UnLua.Ref`）—— 否则必然遇到 `attempt to read property on released object`
- [ ] 委托绑定的首参是 `UObject`（生命周期锚点）
- [ ] 打包设置里 `Script` 目录已加入 **Additional Non-Asset Directories to Package**
- [ ] 循环内取非基本类型输出值用了复用写法（外部对象传入），不是每次新建
