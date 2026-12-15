---
name: ue-toolset-authoring
description: 'Turn UE''s MCP into an asset-authoring channel: toolset plugins, AICallable UFUNCTIONs, Python tool_call tools, Epic''s toolset conventions and tests. Triggers on MCP cannot create assets, add MCP tools, AICallable, ToolsetDefinition, ToolCallTestCase. 中文触发：MCP 建不了资产/怎么加 MCP 工具/自定义 toolset/toolset 规范。'
user-invocable: true
metadata:
  version: 1.2.0
  provenance: '§6 + references/epic-toolset-conventions.md from EpicGames/unreal-engine-skills-for-claude-code-plugin 3.1.1 @ a6aa73a (skills/create-toolset), merged 2026-10-20 — record: docs/engine-reference/unreal/epic-ue-skills-plugin.md'
  upstream-license: MIT (Copyright (c) 2026 Epic Games, Inc.)
  verified: 2026-08-16 — 对 UE 5.8 源码清点 28 个 toolset 插件与双注册路径；并在来源工程实测启用 7 个插件后 list_toolsets 从 1 变 33，BlueprintTools 53 工具与 AnimGraph 可达性均已实调确认；§2b 的建图闭环（create→add_function_graph→add_function_param→write_graph_dsl→compile→save）已在来源工程 /Game/_MCPSandbox 实跑通并回读验证；多执行输出（cast/IsValid 续体）实跑通；DSL 对 AnimGraph 类图返回空、逐节点 API 可用这一边界已实测确认；Chooser 反射读写（列可达/结果行不可达）已实测确认
  risk: caution
  argument-hint: '[MCP toolset question]'
  allowed-tools: Read, Glob, Grep, Bash
  model: sonnet
  portability: pipeline
  source-format: claude-code-skill
  source-path: .claude/skills/ue-toolset-authoring/SKILL.md
---

> **DSH invocation:** `/ue-toolset-authoring [MCP toolset question]`

# 让 MCP 具备施工能力

默认配置下 UE 的 MCP 往往只暴露极少的 toolset（常见初始状态是只有 `AgentSkillToolset`，
即只能读写 AgentSkill 资产），于是很容易得出「MCP 建不了资产」的结论。

**那是配置限制，不是平台限制。** UE 5.8 自带 28 个 toolset 插件，且提供 C++ 与 Python
两条自定义注册路径——**纯蓝图项目用 Python 就能加工具，不必引入 C++ 模块**。

## Activation / 何时用

- Trigger —— `list_toolsets` 返回的能力不够用，想让 MCP 能建/改资产
- Trigger —— 有人断言「UE 的 MCP 只能读不能写」，需要核实
- Trigger —— 要给某个自研系统（Chooser 表、数据表、自定义资产）暴露 AI 可调工具
- Trigger —— 纯蓝图项目想加 MCP 工具但不想引入 C++ 模块
- Trigger —— 设计或评审一个 toolset 的 API、文档注释与测试（Epic 规范见 §6）
- Trigger —— 工具集函数很多（几十个以上），担心挤爆上下文；想要「先列再查 schema」的发现方式、拼错 action 时的 did-you-mean → `/ue5-mcp` `../ue5-mcp/references/mcp-server-landscape.md` § Ideas（Monolith 的命名空间分发）；每个工具函数内部该调的编辑器 API → `/ue-editor-tools` `../ue-editor-tools/references/monolith-editor-api-map/README.md`

**不适用**：连的不是 Epic 官方 `ModelContextProtocol` 插件（第三方 MCP 服务器有自己的
扩展方式，先跑 `list_toolsets` / `describe_toolset` 探明）；只想推送知识而非施工能力
（那用 `ue-mcp-skill-sync` 就够了）。

## 1. 先做免费的那一步：启用引擎自带 toolset

位置：`<EnginePath>/Engine/Plugins/Experimental/Toolsets/`

清点结果（数字 = 该插件里 `AICallable` 工具数）：

```
NiagaraToolsets        56    PCGToolset             31    EditorToolset          25
UMGToolSet             23    DataflowAgent          22    PluginToolset          17
PhysicsToolsets        17    SlateInspectorToolset  14    GASToolsets            14
MVVMToolset             9    ConfigSettingsToolset   8    GameFeaturesToolset     7
DataRegistryToolset     7    AutomationTestToolset   7    GameplayTagsToolset     6
ChaosClothAssetToolset  6    WorldConditionsToolset  2    SemanticSearchToolset   2
LiveCodingToolset       1

Python 实现（不在上表计数）：AnimationAssistantToolset（ControlRig + Sequencer）
聚合插件：AllToolsets —— 依赖上述全部，一次全开
```

启用方式：`.uproject` 的 `Plugins` 数组里加条目，例如：

```json
{ "Name": "EditorToolset",            "Enabled": true },
{ "Name": "AnimationAssistantToolset", "Enabled": true },
{ "Name": "GameplayTagsToolset",       "Enabled": true },
{ "Name": "AutomationTestToolset",     "Enabled": true }
```

或直接 `{ "Name": "AllToolsets", "Enabled": true }` 一次全开（体积与启动开销更大，
建议先按需挑）。

**`EditorToolset` 是通用底座**（25 个工具）：选择/相机/视口、内容浏览器路径、
打开资产编辑器、启停 PIE、截图、CVar 查询、日志读取。搭配任何其他 toolset 都有用。

## 2. 启用后的实测能力（不要凭插件名猜）

**实测基线**：启用 7 个插件（EditorToolset / AnimationAssistantToolset / GameplayTagsToolset /
StateTreeToolset / SemanticSearchToolset / AutomationTestToolset / PythonScriptPlugin）后，
`list_toolsets` 从 **1 个变成 33 个**。

`EditorToolset` 一个插件同时提供 C++ 与 Python 两套 toolset：

```
C++   : EditorToolset.EditorAppToolset      CVar/选择/相机/内容浏览器/PIE/截图
        EditorToolset.LogsToolset            输出日志读取 + 日志类别 verbosity
Python: editor_toolset.toolsets.blueprint.BlueprintTools        ← 53 个工具
        editor_toolset.toolsets.object.ObjectTools              ← 通用反射属性读写
        editor_toolset.toolsets.asset.AssetTools                ← 资产增删改查/依赖图
        editor_toolset.toolsets.data_asset.DataAssetTools
        editor_toolset.toolsets.data_table.DataTableTools
        editor_toolset.toolsets.curve_table.CurveTableTools
        editor_toolset.toolsets.string_table.StringTableTools
        editor_toolset.toolsets.material{,_instance}.*
        editor_toolset.toolsets.skeletal_mesh.SkeletalMeshTools
        editor_toolset.toolsets.static_mesh.StaticMeshTools
        editor_toolset.toolsets.texture.TextureTools
        editor_toolset.toolsets.actor.ActorTools
        editor_toolset.toolsets.scene.SceneTools
        editor_toolset.toolsets.primitive.PrimitiveTools
        editor_toolset.toolsets.programmatic.ProgrammaticToolset  ← 沙箱 Python 编排多个工具
```

### 蓝图（K2 图）：**完全可达**（实测确认）

`BlueprintTools` 53 个工具，覆盖资产、类型、成员、图、节点、引脚全链路：

```
资产/类型 : create · set_parent / get_parent · compile_blueprint · get_default_object
变量      : add_variable / add_object_variable / add_struct_variable / remove_variable
            list_variables · set_variable_{category,replication,instance_editable}
函数/事件 : add_function_graph / remove_function_graph · list_functions · list_graphs / get_graph
            add_function_param / add_object_function_param / add_struct_function_param
            add_event · list_events · add_event_dispatcher · list_event_dispatchers
            add_component_bound_event · list_component_events
节点/引脚 : create_node · delete_node · connect_pins · break_pins
            set_pin_value / get_pin_value · add_node_pin / remove_node_pin
            find_nodes · get_node_infos · get_connected_subgraph · retarget_node_class
            arrange_nodes · set_node_position
节点发现  : find_node_types · get_node_type_pins · find_node_categories
整图 DSL  : read_graph_dsl · write_graph_dsl · get_graph_dsl_docs   ← 见下
```

**`write_graph_dsl` 是重点**：「用 DSL 脚本填充整张图并编译蓝图」。
批量建图不必逐个 `create_node` + `connect_pins`，写一段 DSL 即可。
先用 `get_graph_dsl_docs` 拿语法参考，再用 `read_graph_dsl` 读现成的图当范本。

⚠️ **`write_graph_dsl` 是「填充」不是「追加」**——在已有内容的图上跑会产生非预期结果。
动生产图之前先 `read_graph_dsl` 存一份原文当备份（见 §2b ④）。
**且它只对 K2 图有效**，AnimGraph 类图见下一节。

### AnimGraph：可达，但**DSL 不覆盖**——必须走逐节点 API

`list_graphs` 在 AnimBP 上返回全部图：AnimGraph 本体、状态机的 `State Controller`、
每个 `AnimStateNode.<状态名>`、每条 `AnimStateTransitionNode.Transition`、
`AnimationBlendStackGraph`、`CustomTransition`，以及全部函数图。

**但 `read_graph_dsl` 对这些图一律返回空字符串。** 实测：

```
read_graph_dsl(  ...AnimStateTransitionNode_0.Transition )  → ""      ← 空
read_graph_dsl(  ...AnimStateNode_0."Idle Loop"          )  → ""      ← 空
find_nodes(同一张 Transition 图, title="")                  → 3 个节点  ← 图里明明有内容
    AnimGraphNode_TransitionResult_0
    K2Node_VariableGet_0
    K2Node_EnumEquality_0
```

**能力矩阵（实测）**：

| 图类型 | `read/write_graph_dsl` | `find_nodes` / `get_node_infos` / `create_node` / `connect_pins` / `set_pin_value` |
|---|---|---|
| EventGraph、函数图（K2 图） | ✅ | ✅ |
| AnimGraph / 状态机 / Transition / State | ❌ 返回空 | ✅ |

→ **AnimGraph 的施工要用逐节点 API 拼，不能用 DSL 批量生成。**
这直接影响 `ue-gasp-rebuild` 阶段 D/E 的自动化成本：K2 那部分能一段 DSL 搞定，
AnimGraph 那部分要逐个 `create_node` + `connect_pins`。

`get_node_infos` 在 AnimGraph 图上返回完整信息（引脚类型、连线、字面值、坐标），
所以**读取分析没有损失**，只是写入更啰嗦。例：从一条 Transition 读出条件

```
K2Node_VariableGet(|GetMovementState) --E_MovementState--> K2Node_EnumEquality(B="NewEnumerator0")
    --Boolean--> AnimGraphNode_TransitionResult
即：MovementState == Moving 时转移
```

### Chooser：通用反射路径可达，但**只到列，到不了行**（实测）

没有 `ChooserTools` / `PoseSearchTools`。走通用反射路径：

```
AssetTools.duplicate(path, new_path)          → 复制模板（注意参数名是 path / new_path）
ObjectTools.list_properties(instance)         → 看有哪些属性
ObjectTools.get_properties(instance, [名字])  → 必须指名道姓，不能一次拉全部
ObjectTools.set_properties(instance, values)  → ⚠️ 参数名是 values，不是 properties
AssetTools.save_assets([path])
```

**`ChooserTable` 的实测可达面**：

| 属性 | 可读写 | 内容 |
|---|---|---|
| `columnsStructs` | ✅ | 列定义：类型、绑定链、`rowValues`（每行的列值）、`bWrapInput`、`bDisabled` |
| `resultType` | ✅ | `ObjectResult` / `ClassResult` / `NoPrimaryResult` |
| `outputObjectType` | ✅ | 输出资产类型（如 `/Script/PoseSearch.PoseSearchDatabase`） |
| `contextData` | ✅ | 上下文绑定（`ContextObjectTypeClass` + `direction`） |
| **`resultsStructs`** | ❌ | **不可反射** —— 每行输出哪个资产 |
| **`disabledRows`** | ❌ | **不可反射** |

```
get_properties(chooser, ["resultsStructs"])
  → GetObjectProperties ... the following properties could not be read: resultsStructs
```

> ⚠️ **能改「判定条件」，改不了「判定结果」。**
> 可以调某一行的速度区间、改绑定、开关 `bWrapInput`；
> **不能改那一行选哪个数据库，也不能新增/删除完整的行。**
>
> 更危险的是：`columnsStructs.rowValues` 里加一项**不会**同步增加结果行，
> 会产生**列有 N+1 行、结果只有 N 行的不一致资产**。实测确认过这个失配。
> 要增删行只能在编辑器 UI 里做，或按 §3b 自写 Python toolset 直接操作。

读写实测（多态 `_structType` 在往返中完整保留，嵌套 `binding.propertyBindingChain` 也保留）：

```json
{"columnsStructs":[{
  "_structType":"/Script/Chooser.FloatRangeColumn",
  "inputValue":{"_structType":"/Script/Chooser.FloatContextProperty",
                "binding":{"propertyBindingChain":["MMDatabaseLOD"],"contextIndex":0}},
  "bWrapInput":false, "minValue":-180, "maxValue":180,
  "rowValues":[{"min":0,"max":0},{"min":1,"max":1},{"min":2,"max":2}],
  "bDisabled":false, "editorColumnWidth":200 }]}
```

> ⚠️ **注意 `AssetTools` 没有通用 `create`**（只有 `duplicate` / `move` / `delete`）。
> 新建非蓝图资产要么 `duplicate` 一个模板，要么走 `ProgrammaticToolset` 里的
> Python（`unreal.AssetToolsHelpers` 等），要么按 §3b 自写工具。

### 仍未验证的

`AnimModifier` 批量执行、Montage 的 CompositeSections/Notifies —— 尚未实测，
**用之前先 `describe_toolset` 探，不要照抄本节的结论**。

## 2b. 实操细节（走通一次完整建图后记的，文档里没写）

**已跑通的最小闭环**（每步都验证过）：

```
AssetTools.create_folder("/Game/_MCPSandbox")
BlueprintTools.create(folder_path, asset_name, asset_type={refPath:"/Script/Engine.Actor"})
BlueprintTools.add_function_graph(blueprint, "IsStarting")
BlueprintTools.add_function_param(graph, "CurrentSpeed", "float", input_param=true)
BlueprintTools.add_function_param(graph, "ReturnValue", "bool",  input_param=false)
BlueprintTools.write_graph_dsl(graph, "(fn IsStarting (CurrentSpeed FutureSpeed)\n  (return (>= FutureSpeed (+ CurrentSpeed 100.0))))")
BlueprintTools.read_graph_dsl(graph)          ← 回读验证往返一致
BlueprintTools.compile_blueprint(blueprint, warnings_as_errors=true)
BlueprintTools.list_functions(blueprint)      ← 验 bIsImplemented: true
AssetTools.save_assets([path])
```

### ① 成功返回 `null`，不是 `true`

`write_graph_dsl` 与 `compile_blueprint` 成功时都返回 **`null`**。
**`null` 只代表没抛异常，不代表做对了。** 必须独立验证：

```
写图后   → read_graph_dsl 比对语义是否一致（注意是语义，见 ①b）
编译后   → list_functions 看目标函数的 bIsImplemented 是否为 true
```

这就是 `ue5-mcp` 那条 verify-after-mutate 在本 toolset 上的具体落法。

### ①b 回读是**归一化**结果，不是你写的原文

`read_graph_dsl` 返回的是从图重新生成的规范形式，与输入**文本不等**。实测差异：

```
写入： (bind p (Utilities|Casting|CastToPawn :Object OtherActor) (:then …) (:CastFailed …))
读回： (Utilities|Casting|CastToPawn OtherActor (:then …) (:CastFailed …))
       ↑ bind 被丢弃（p 在续体里未被引用）  ↑ :Object 关键字参数归一成位置参数
```

**验证时比对语义，不要比对字节。** 文本不同不代表写错了；
真正该确认的是节点、连线、字面值是否符合预期。

### ①c 报错会把完整 inputSchema 塞回来

参数缺失时错误信息里带着该工具的完整 JSON Schema：

```
Function "find_nodes", input param "title" is required ... but is missing
Function schema Json - {"type":"object","properties":{...}}
```

所以**参数拿不准时直接调一次让它报错**，比翻文档快——这正是
`ue5-mcp` §8.1 描述的 schema-in-error 模式，本 toolset 实现了它。

### ② 函数**输入**参数返回的是 **Output** 引脚

```
add_function_param(..., input_param=true)
  → {"direction":"EGPD_Output", node: "...:IsStarting.K2Node_FunctionEntry_0"}
add_function_param(..., input_param=false)
  → {"direction":"EGPD_Input",  node: "...:IsStarting.K2Node_FunctionResult_0"}
```

不是 bug：函数入参在 `FunctionEntry` 节点上**表现为输出引脚**（数据从入口流出），
返回值在 `FunctionResult` 上表现为输入引脚。**按 `node` 判断是入参还是返回值，
不要按 `direction` 判断。**

### ③ `param_type` 用简名即可

`"float"` / `"bool"` 这类简名可以，不必写完整类型路径。

但注意：DSL 里的 `>=` 与 `+` 编译后落到 **`GreaterEqual_DoubleDouble` / `Add_DoubleDouble`**
——UE5 的蓝图 float 引脚底层是 **double**。查生成结果时按 `*_DoubleDouble` 找，
按 `*_FloatFloat` 找会一无所获。

### ④ 建议用隔离沙盒目录

新建 `/Game/_MCPSandbox/` 之类的目录做试验，下划线前缀让它在内容浏览器排最前、
一眼看出是非交付资产。清理：`AssetTools.delete("/Game/_MCPSandbox")`。

**别直接在生产资产上试 DSL**——`write_graph_dsl` 是**填充**整张图，
在已有内容的图上跑会产生你没预期的结果（先 `read_graph_dsl` 存一份原文当备份）。

### ⑤ 两种手法可以互证

写完的资产可以用 `ue-uasset-forensics` 的 `grep -a` 反查，确认落盘内容符合预期。
实测在自己产出的 `.uasset` 上，`CallFunc_<函数>_<引脚>` 反推法同样成立——
这既验证了写入正确，也验证了取证手法本身。

## 3. 两条自定义注册路径

### 3a. C++：`UFUNCTION(meta = (AICallable))`

```cpp
UCLASS()
class UMyToolset : public UToolsetDefinition
{
    GENERATED_BODY()
public:
    UFUNCTION(meta = (AICallable))
    static FString DoSomething(const FString& Param);

    // 异步返回用 UToolCallAsyncResult* 系列（Void / String / Image）
    UFUNCTION(meta = (AICallable))
    static UToolCallAsyncResultVoid* DoSomethingSlow();
};
```

`meta = (AICallable)` 就是全部注册开关——加上它，该 UFUNCTION 自动成为 MCP 工具。
**代价：需要项目里有 C++ 编辑器模块。** 纯蓝图项目请走 3b。

### 3b. Python：`@toolset_registry.tool_call`（**纯蓝图项目走这条**）

引擎自带的 `AnimationAssistantToolset` 就是纯 Python 实现，是最好的抄写范本
（`<EnginePath>/Engine/Plugins/Experimental/Toolsets/AnimationAssistantToolset/Content/Python/`）。

结构：

```
<PROJECT>/Content/Python/
    my_toolset/
        __init__.py          ← 注册入口
        toolsets/
            __init__.py
            gasp.py          ← 工具实现
```

工具定义（照抄 `controlrig.py` 的形状）：

```python
import unreal
import toolset_registry
from toolset_registry.helpers import create_asset, compile_blueprint, asset_exists

@unreal.uclass()
class GASPTools(unreal.ToolsetDefinition):
    """项目自定义的 GASP 施工工具。类 docstring 会成为 toolset 描述。"""

    @toolset_registry.tool_call
    @staticmethod
    def create_locomotion_enum(path: str, values: list[str]) -> unreal.UserDefinedEnum:
        """建一个 UserDefinedEnum。

        Args:
            path: 内容浏览器路径
            values: 枚举值显示名列表
        """
        ...   # 用 unreal.* API 实现
```

注册（`my_toolset/__init__.py`）：

```python
from my_toolset.toolsets.gasp import GASPTools
from toolset_registry.registration import Registration

_registration = Registration([GASPTools])
_registration.register()
```

**函数 docstring 与类型注解直接变成 MCP 的 inputSchema 与工具描述**——
写清楚 Args 就等于写好了工具文档，不需要另外维护 schema。

`toolset_registry.helpers` 已提供的助手（读源码确认）：

```python
asset_exists(path) -> bool
create_asset(...)                                    # 建资产
compile_blueprint(blueprint, warnings_as_errors=False)  # 编译蓝图 ← 蓝图施工的关键
require_editable(obj)                                # 可编辑性断言
```

**`compile_blueprint` 的存在说明蓝图创作是官方支持的 Python 路径**，
不是只能靠 C++。

#### 3b 的一个跑通实例：`GASPAgentBridge`

本库里有一份**已在真实 MCP 会话中逐工具调通**的 3b 实现，可以直接当模板改：
`<STUDIO>/skills/ue-gasp-asset-migration/assets/GASPAgentBridge/`。

它把 3b 落成一个**独立的 editor-only 插件**（而不是塞进 `<PROJECT>/Content/Python/`），
这样它随插件目录整体搬走、且 `"EditorOnly": true` 保证它不会进打包运行时：

```
GASPAgentBridge.uplugin                          ← EditorOnly + 声明依赖 ToolsetRegistry/
Content/Python/init_unreal.py                    ←   EditorToolset/ModelContextProtocol
Content/Python/gasp_agent_bridge/toolsets.py     ← @unreal.uclass() + @toolset_registry.tool_call ×5
```

`init_unreal.py` 只有两行（`from ... import toolsets` / `toolsets.REGISTRATION.register()`）
——**注册入口放在 `init_unreal.py` 而不是包的 `__init__.py`**，这样是编辑器启动时自动加载，
不依赖谁先 import 了这个包。

暴露的 5 个工具（`project_report` / `dependency_closure` / `validate_core` /
`inspect_anim_blueprint` / `validate_attack_assets`）也顺带演示了两件事：
返回 `dict[str, str]` 时把结构化数据塞进 `*_json` 字段规避 schema 限制；
以及**校验类工具把 PASS/FAIL + issues 列表当作返回数据**——异常在 MCP 那头只剩一行文字，
会丢掉其余 issues。注意这只适用于「报告发现」本身就是职责的工具；**工具做不成事时仍然抛异常**
（Epic 规范，裁决见 §6.1）。`*_json` 字段则与 Epic 的「用真实类型」相冲突，新工具优先返回
struct / `list` / `dict` 真实类型，见 §6.1。

### 前提：Python 插件

走 3b 需要 `PythonScriptPlugin` 启用。`.uproject` 里加：

```json
{ "Name": "PythonScriptPlugin", "Enabled": true }
```

## 4. 落地顺序建议

```
1. 先启用 AllToolsets（或按需挑）→ 重启编辑器 → list_toolsets 确认新工具出现
2. 用 describe_toolset 逐个看 inputSchema，把够用的部分先用起来
3. 剩下的缺口（Chooser / PoseSearch / AnimGraph）按 §3b 写 Python toolset
4. 抄 AnimationAssistantToolset 的结构，不要从零设计
5. 每写一个工具，用 describe_toolset 回读确认 schema 符合预期
```

**验证点**：`list_toolsets` 返回的条目数从 1 变成多个，且 `describe_toolset` 能拿到
带 `inputSchema` 的工具定义。拿不到就是插件没启用或编辑器没重启。

## 5. 陷阱

- **改 `.uproject` 后必须重启编辑器**，toolset 在 `PostEngineInit` 阶段注册。
- **`describe_toolset` 返回的工具名带 toolset 前缀，`call_tool` 要传去前缀短名**——
  见 `ue5-mcp`，这条对所有 toolset 一致。
- **`EditorOnly: true`**：这些 toolset 全是编辑器专用，不进打包。别指望运行时可用。
- **`IsExperimentalVersion: true`**：整套 toolset 体系在 5.8 仍是实验性，
  跨版本升级时工具名与 schema 可能变。写自动化脚本前先 `describe_toolset` 探一次，
  不要硬编码工具名。
- **改完 Python toolset 要重载**：Remote Execution + 引擎的 `reload_remote.py`，再
  `ModelContextProtocol.RefreshTools`（命令见 `references/epic-toolset-conventions.md` § Python Tests）。
- **全开 `AllToolsets` 只在关掉 tool search 时才会让 `tools/list` 变长**（光 Niagara 就 56 个）。
  默认 `bEnableToolSearch=True` 下 `tools/list` 恒为三个元工具，工具经 `call_tool` 分派、
  不进提示词（见 `ue5-mcp` §0.1）。按需启用的理由剩下编辑器启动开销与 `list_toolsets` 的长度。

## 6. 写工具的规范（Epic 官方，已与本篇实测对齐）

§1–§5 回答「能不能、怎么接上」；本节回答「工具该写成什么样」。来源是 `ToolsetRegistry`
作者团队的 `create-toolset` 规范，全文（含 C++/Python 范例、异步结果、JSON 转换器、测试
模板）见 `references/epic-toolset-conventions.md`。要点：

- **原则四条**：Clean（技术美术不读实现也看得懂）· Complete（CRUD 对称：能 set 就能 get，
  有 create 就有 delete）· Composable（同类操作同一类型，`get_graph()` 返回什么，
  `get_graph_nodes()` 就收什么）· DRY（`ObjectTools` 已有通用属性读写，别重写）。
- **动笔前五问**：已存在吗（`list_toolsets` / `describe_toolset`，或搜 `Toolsets` 目录）→
  需求是否比字面更通用（「读蓝图元数据」其实属于 `AssetTools`）→ 该域已有 toolset 吗 →
  新 toolset 要不要独立插件 → 语言由用户定（先搜 `<PROJECT>/Intermediate/PythonStub/unreal.py`，
  不存在就请用户开 Python **Developer Mode**）。**两种语言都没有所需 API 时停下告知，不绕路。**
- **静态、真实类型、文档必写、测试必写。** 文档每一行都要过「能否从签名推出——能就删」。

### 6.1 规范与本篇实测的冲突，以及裁决

| 冲突点 | Epic 规范 | 本篇原写法 | 裁决 |
|---|---|---|---|
| 失败怎么表达 | 正常返回 = 成功，抛异常 = 失败；不返回 bool / 错误串 / 结果包装 | §3b：工具返回 PASS/FAIL + issues，而不是抛异常 | **两者都对，分工不同。** 工具**做不成事**（参数错、资产缺、前提不满足）→ 抛异常（C++ `RaiseScriptError`，Python `raise`）。工具的**职责就是报告发现**（校验器）→ PASS/FAIL + issues 是它的返回数据，不是状态码 |
| 结构化返回 | 用真实类型；工具里转 JSON 字符串是坏味道 | §3b：`dict[str, str]` + `*_json` 字段规避 schema 限制 | 新工具先用 struct / `list` / `dict` 真实类型；只有 schema 确实表达不了时才退回 `*_json`，并在 docstring 里写明编码 |
| 测试命名 | `AI.<Toolset>`（引擎自带 toolset 的约定） | —— | **工程自有的 toolset 用 `<TEST_FILTER>.Toolsets.<Toolset>`**，否则工程常规的 `<TEST_FILTER>.` 测试运行跑不到它 |
| Python 注册 | `unreal.ToolsetRegistry.register_toolset_class(...)` | §3b：`Registration([...]).register()` | 跟随所在插件已有的写法；两种都是注册入口 |
| `AllToolsets` 与上下文 | tool search 默认开：`tools/list` 恒为三个元工具 | §5 旧写法：全开会撑长 `tools/list` | 已改 §5：只在 `bEnableToolSearch=False` 时成立 |
| 编译 | 编辑器开着时用 `LiveCodingToolset.CompileLiveCoding`（阻塞到编译结束并给出诊断） | —— | 迭代用 Live Coding；构建闸门要的冷编译仍是 `ue-build` |

### 6.2 测试闭环（实时编辑器优先）

```
AutomationTestToolset.DiscoverTests      ← 必须先跑，否则后续全是空结果
  → ListTests(过滤到本 toolset)        ← 确认被发现
  → RunTests(完整测试路径)
  → GetTestStatus 轮询 → GetTestResults ← 逐条错误/警告
Python 测试重载后：DiscoverTests(force_rediscover=true)
```

每个工具至少一条成功路径测试 + **每条抛错路径各一条**。C++ 用
`BEGIN_DEFINE_SPEC`（`EditorContext | ProductFilter`，包在 `#if WITH_DEV_AUTOMATION_TESTS` 里），
Python 继承 `ToolCallTestCase` 并用 `assertToolRaisesRuntimeError`。无编辑器时走命令行
（编辑器全路径 + 绝对 `.uproject` + `-stdout -FullStdOutLogOutput`，**读日志不读退出码**），
命令见 references。

### 6.3 收尾自审

写完、测试通过后通读整个 toolset：重复样板、漏测的抛错路径、与其他 toolset 重复的功能、
参数命名/类型不一致、文档缺口——以及更常见的**文档复述代码**。逐条注释过一遍「能否从签名推出」。

## Verification Checklist

- [ ] 动笔前查过工具是否已存在、需求是否其实更通用、该域是否已有 toolset（§6）
- [ ] 做不成事时**抛异常**；只有校验类工具把 PASS/FAIL + issues 当返回数据（§6.1）
- [ ] 参数与返回用真实类型，没有无必要的 JSON 字符串（§6.1）
- [ ] 每个工具有成功路径测试 + 每条抛错路径各一条；工程自有 toolset 的 spec 名在 `<TEST_FILTER>.Toolsets.` 下（§6.1–§6.2）
- [ ] 跑 MCP 测试前先 `DiscoverTests`；Python 重载后用 `force_rediscover=true`（§6.2）
- [ ] 改完 `.uproject` 后重启了编辑器，并用 `list_toolsets` 确认新 toolset 出现
- [ ] 用 `describe_toolset` 回读过工具的 `inputSchema`，不是假设参数形状
- [ ] `call_tool` 传的是去前缀短名，不是 `describe_toolset` 返回的全名
- [ ] **没有把 `null` 返回值当成功**——写图后 `read_graph_dsl` 回读、编译后 `list_functions` 验 `bIsImplemented`
- [ ] 在隔离沙盒目录里试 DSL，没有直接在生产资产上跑 `write_graph_dsl`
- [ ] 在已有内容的图上跑 `write_graph_dsl` 之前，先 `read_graph_dsl` 存了一份原文备份
- [ ] 纯蓝图项目走的是 Python 路径（3b），没有为了加工具而引入 C++ 模块
- [ ] 自定义 Python toolset 的函数写了 docstring 与类型注解（它们就是 schema 来源）
- [ ] 清楚 Chooser / PoseSearch / AnimGraph 没有官方 toolset，这部分要么手做要么自写
- [ ] 没有硬编码工具名到自动化脚本里（实验性 API，跨版本会变）
- [ ] 每个写资产的 `AICallable` 函数内部走完编辑骨架（`/ue-editor-tools` `../ue-editor-tools/references/monolith-editor-api-map/README.md` §1），并返回改前/改后值供调用方核对

## Related / 相关

- `references/epic-toolset-conventions.md` —— Epic `create-toolset` 规范全文（改编，MIT）
- `ue5-mcp` —— MCP 通用陷阱与调用约定；§0 是 Epic 官方服务器的 `call_tool` 分派约定
- `ue-mcp-skill-sync` —— 只推送知识（不需要施工能力时用这条）
- `ue-gasp-rebuild` —— GASP 复刻施工顺序；本篇解决其中「MCP 能不能代劳」的问题
- `ue-uasset-forensics` —— 没有施工通道时的只读替代路径
- `/learn-engine-api` —— 核实 `unreal.*` Python API 与 toolset 基类签名
