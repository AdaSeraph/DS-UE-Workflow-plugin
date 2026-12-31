# UnLua → UE 5.8 移植清单 / Port checklist

**核实基准 / Verified against:** UE 引擎源码 — `Engine/Build/Build.version` =
**5.8.1**（`MajorVersion 5 / MinorVersion 8 / PatchVersion 1`），读盘于 **2026-08-09**。
**被移植方 / Subject:** `Tencent/UnLua @ 3f112e8`（最后功能提交 2023-11-29，官方支持到 UE 5.3）。

下面每一条都**逐条对 5.8 源码核实过**并附行号。没核实的部分明确标了 ❓。

---

## 0. 判定：值不值得做 / Is the port viable?

**是。阻塞点是 API 更名与签名对齐，不是架构。** 依据：UnLua 覆写机制依赖的四组引擎设施
在 5.8 全部健在——

| UnLua 依赖 | 5.8 现状 | 位置 |
|---|---|---|
| `UFunction::SetNativeFunc` / `GetNativeFunc`（换 thunk） | ✅ 在 | `CoreUObject/Public/UObject/Class.h:2610, 2620` |
| `EX_StringConst`(0x1F) / `EX_UInt64Const`(0x36)（magic header 注入 opcode） | ✅ 在 | `CoreUObject/Public/UObject/Script.h:227, 250` |
| `UFunction::Script`（`TArray<uint8>` 字节码） | ✅ 在 | `Class.h:538` |
| `UEnhancedInputActionDelegateBinding` / `FBlueprintEnhancedInputActionBinding` | ✅ 在 | `EnhancedInput/Public/EnhancedInputActionDelegateBinding.h:33, 14` |

UnLua 覆写原理见 `Docs/CN/How_To_Implement_Overriding.md`：thunk 函数替换 + 自定义 opcode 注入。
两条路的引擎抓手都还在，所以**没有需要重新设计的东西**。

---

## 1. 已坐实的硬断点 Verified hard breaks

按你会撞到的先后顺序。

### ① `WindowsCompiler.VisualStudio2019` 已从 UBT 删除 — CS0117

- **位置**：`Plugins/UnLua/Source/ThirdParty/Lua/Lua.Build.cs:445`
- **5.8 证据**：`Engine/Source/Programs/UnrealBuildTool/Platform/Windows/UEBuildWindows.cs`
  枚举现为 `VisualStudio2022`(:149) / `VisualStudio2026`(:154)，
  `VisualStudio = VisualStudio2026`(:159)。**没有 `VisualStudio2019`。**
- **后果**：build script 编译期就炸，**早于任何 C++**。这是第一个错。
- **修法**：删掉 2019 分支。若要面向未来，把判断改成
  `Target.WindowsPlatform.Compiler >= WindowsCompiler.VisualStudio2022`
  而不是逐版本枚举 —— 5.8 已经加了 `VisualStudio2026`，硬编码枚举值这个坑会再犯。
- ⚠️ 上游 issue #710 给的"注释掉未安装的 VS 版本"是**权宜之计**，不是修复。

### ② `TIsSame` 已从 Core 删除 — 硬编译错

- **位置**：`Plugins/UnLua/Source/UnLua/Public/UnLuaTemplate.h:47`（全项目仅 1 处）
- **5.8 证据**：`grep -rl "struct TIsSame" Engine/Source/Runtime/Core/Public/` → **无匹配**。
  `UnrealTypeTraits.h` 里也没有了。
- **修法**：换 `std::is_same_v<A, B>`（加 `#include <type_traits>`）。

### ③ `TChooseClass` 弃用 — 警告，且 UE6 大概率删

- **位置**：`UnLuaEx.inl` 8 处（:97, :126, :883, :954, :1032, :1033, :1039, :1048）、
  `UnLuaLegacy.h` 2 处（:856, :862）
- **5.8 证据**：`Core/Public/Templates/ChooseClass.h:5` =
  `UE_DEPRECATED_HEADER(5.8, "ChooseClass.h has been deprecated, please use std::conditional instead.")`
- **后果**：头文件仍在，**能编过但报弃用警告**；开 warnings-as-errors 即硬错。
- **修法**：换 `std::conditional_t<Cond, A, B>`。注意 `TChooseClass<...>::Result` 是
  `::Result` 不是 `::type`，替换时别漏改后缀。
  **不要只补 `#include "Templates/ChooseClass.h"`** —— 那只是把炸弹推给 UE6。

### ④ Enhanced Input 签名漂移 — 不报错，给错值（最危险的一条）

- **UnLua 侧**：`UnLuaManager.h:65-74` 自己声明了 4 个签名 `UFUNCTION`：
  ```cpp
  void EnhancedInputActionDigital(bool ActionValue, float ElapsedSeconds, float TriggeredSeconds);
  void EnhancedInputActionAxis1D(float ActionValue, float ElapsedSeconds, float TriggeredSeconds);
  void EnhancedInputActionAxis2D(const FVector2D& ActionValue, float, float);
  void EnhancedInputActionAxis3D(const FVector& ActionValue, float, float);
  ```
  → **3 个参数**。`EnhancedInput.lua` 按 `InputAction.ValueType` 选一个，
  再 `Manager:Override(Class, SignatureFunctionName, LuaFunctionName)`。
- **5.8 引擎侧**：`EnhancedInputComponent.h:33`
  ```cpp
  DECLARE_DYNAMIC_DELEGATE_FourParams(FEnhancedInputActionHandlerDynamicSignature,
      FInputActionValue, ActionValue, float, ElapsedTime, float, TriggeredTime,
      const UInputAction*, SourceAction);
  ```
  实际派发（同文件 :356-358）：
  ```cpp
  Delegate.Execute(ActionData.GetValue(), ActionData.GetElapsedTime(),
                   ActionData.GetTriggeredTime(), ActionData.GetSourceAction());
  ```
  → **4 个参数**。并且 K2Node 生成的事件把两个时间引脚建为 `PC_Real/PC_Double`
  （`K2Node_EnhancedInputAction.cpp:161-162`），第 4 个引脚 `SourceAction` 在
  `:166` / `:460`。
- **后果**：参数块布局对不上，**编译期无声，运行时错值**。
- **修法**：给 4 个签名函数补第 4 参数 `const UInputAction* SourceAction`，
  并核对时间参数的 float/double。改完**必须用真实输入 PIE 验证**，不能只看编过。
- **另注**：5.8 的 EnhancedInput 插件模块重排过 —— 目录现为
  `EnhancedInput / InputBlueprintNodes / InputEditor`（不再是
  `EnhancedInputBlueprintNodes` / `EnhancedInputEditor`）。任何按旧模块名写的
  Build.cs 依赖要跟着改。

---

## 2. 需要自查、我未逐一核实的面 ❓

以下**没有**逐条核实，移植时按编译器报错走：

- `FProperty` 构造 API（上游 issue #569 在 5.1 就动过一次；5.2→5.8 之间可能再动）
- `UHT` 相关：`UnLuaDefaultParamCollector` / `UnLuaDefaultParamCollectorUbtPlugin`
  是 UHT 阶段模块，UHT 插件 API 在 5.4+ 变动较多 ❓
- 第三方扩展 `UnLuaExtensions`（LuaSocket）在 5.8 工具链下的编译 ❓
- Android / iOS 平台分支（只做 PC 的项目可先不管）
- Lua 版本：默认 `lua-5.4.3`，可在设置里改（`UnLuaEditorSettings.h:87`）

`TRemovePointer`：`Templates/RemovePointer.h` 在 5.8 **已不存在**，但类型本身仍由
`UnrealTemplate.h` / `Function.h` 提供 → 大概率靠传递包含就过，若报错补
`#include "Templates/UnrealTemplate.h"`。UnLua 用了 2 处。

---

## 3. 建议路线 Recommended route

**不要从 `Tencent/UnLua` master 起步。**

1. **基线取 [`vslsr/UnLua-For-UE5.7`](https://github.com/vslsr/UnLua-For-UE5.7)。**
   该分支已做过同类修复：Build.cs 弃用配置、替换 `TChooseClass`、迁移到 5.7 反射 API、
   更新第三方扩展（LuaProtobuf / LuaRapidjson / LuaSocket）。
   5.7 → 5.8 的 delta 远小于 5.3 → 5.8。
   ⚠️ 个人维护分支，README 自称"按需合并"，**未经本 skill 验证** —— 当起点，不当成品。
2. **vendor 进 `Plugins/`，不要用 submodule。** 你必然要改它的源码，且每次升引擎都要再改；
   submodule 会把本地修改变成持续的冲突源。
3. **按 §1 四条依次修**，每修一条跑一次 `/ue-build`（编译错误修复上限 3 轮，见
   `<STUDIO>/skills/ue-build/SKILL.md`）。
4. **跑 `UnLuaTestSuite`。** 这是移植的**验收关**——它覆盖 API 规范测试 + 历史 issue 回归，
   比手工 PIE 靠谱得多。测试过不了不算移植完成。
5. **单独验 Enhanced Input**（断点 ④ 编译期无声）：真实按键 PIE，打印
   `ActionValue / ElapsedTime / TriggeredTime / SourceAction` 四个值核对。
6. **记一份 ADR。** 这是"接手维护一个上游停更 2.7 年的引擎级插件"级别的决策，
   值得留架构决策记录（本模板：`/architecture-decision`）。
   ADR 里必须写清**退出条件**：什么情况下放弃 Lua 层回到 C++/BP。

---

## 4. 换引擎版本后重跑的核实脚本 Re-verification

升级引擎（尤其 5.8 → UE6）后重跑，逐条对新引擎源码复核：

```bash
# Resolve <ENGINE> per "$DSH_UE_STUDIO_ROOT/docs/skill-portability.md" §2 (env var → project pin file →
# .uproject EngineAssociation → registry), then validate Build.version exists before using it.
ENGINE="${UE_SOURCE_PATH:?set UE_SOURCE_PATH or substitute the resolved engine root}"

# 版本
cat "$ENGINE/Engine/Build/Build.version"

# ① WindowsCompiler 枚举现值
grep -n "VisualStudio20" "$ENGINE/Engine/Source/Programs/UnrealBuildTool/Platform/Windows/UEBuildWindows.cs" | head

# ② TIsSame 是否回来了（预期：无匹配）
grep -rl "struct TIsSame" "$ENGINE/Engine/Source/Runtime/Core/Public/"

# ③ ChooseClass.h 是弃用还是已删
ls "$ENGINE/Engine/Source/Runtime/Core/Public/Templates/ChooseClass.h" && \
  grep -n "UE_DEPRECATED_HEADER" "$ENGINE/Engine/Source/Runtime/Core/Public/Templates/ChooseClass.h"

# ④ Enhanced Input 动态签名参数个数
grep -n "FEnhancedInputActionHandlerDynamicSignature" \
  "$ENGINE/Engine/Plugins/EnhancedInput/Source/EnhancedInput/Public/EnhancedInputComponent.h"

# 0. 覆写机制的四个抓手是否还在
grep -n "SetNativeFunc\|GetNativeFunc" "$ENGINE/Engine/Source/Runtime/CoreUObject/Public/UObject/Class.h" | head
grep -n "EX_StringConst\|EX_UInt64Const" "$ENGINE/Engine/Source/Runtime/CoreUObject/Public/UObject/Script.h"
```

**UE6 特别提示**：`ChooseClass.h` 的弃用消息挂的是 5.8 —— 按 Epic 惯例，
弃用后 1-2 个版本删除。UE 5.8 是最后一个 UE5 版本，**UE6 很可能直接删掉它**。
断点 ③ 按 `std::conditional` 真改，不要靠补 include 拖着。
