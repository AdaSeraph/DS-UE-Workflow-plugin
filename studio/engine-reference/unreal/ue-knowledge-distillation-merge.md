# UE 知识蒸馏合入记录（2026-11-02）/ UE Knowledge Distillation Merge Record

本文记录 2026-11-02 从 **5 个 UE 开源知识库** 蒸馏知识、按范围合并进工作室的过程：来源与许可、落点、
机械转换、未吸收部分及原因、安全审查、对上游错误的纠正、验证结果与跟进方法。

Provenance, destination map, transformations, what was left out and why, security review, upstream
errors corrected, verification and re-sync for five Unreal knowledge repositories distilled on 2026-11-02.

用户指示（2026-11-02）：「结合这些开源库蒸馏提取知识，有范围的合并，没有的新增，升级迭代我的工作室。」
各库指定的蒸馏物：Monolith 的 Tool Schema 与 C++ 封装层 → 「自然语言需求 → UE 编辑器 C++ 调用」映射字典；
Guide-UnrealEngine 的反射宏 / UHT / 智能指针 / 委托对比表；benui 的全部说明符与 meta 隐藏用法（纠正模型乱造
meta 宏）；UnrealEngineDeepDive 的引擎 / 编辑器分离、主循环、World/Level/Actor 层级与网络底层；
Unreal-Engine-Guide 的子系统模块名与关键头文件映射表。

**没有新增 skill、agent 或 MCP 通道**：五份蒸馏物都落在已有负责 skill 的范围内（skill-hunt 的 PARTIAL），
新建近义 skill 只会抢路由。Studio 计数不变：41 个 agent、160 个 skill（79 工作流 + 81 UE 知识）。

---

## 0. 五个上游 / The five upstreams

| # | 仓库 | 提交（日期） | 许可 | 形态 | 结果 |
|---|---|---|---|---|---|
| 1 | `tumourlove/monolith` | `4548266`（2026-10-18，0.24.x） | MIT © 2026 tumourlove | UE 5.7/5.8 编辑器插件 + MCP 服务器，20 个 C++ 模块，~1,400 action | **蒸馏**：Blueprint / Material / Niagara / Animation 四个模块的 545 个 action → 意图 → 编辑器 C++ API 字典；反射写入层；MCP 对比表新增一行 |
| 2 | `MrRobinOfficial/Guide-UnrealEngine` | `5c22dc5`（2025-06-15） | README 徽章写 MIT，但链接指向作者另一个仓库，**本仓库无 LICENSE 文件**；另有徽章「allow to use for tutorials and articles」 | 9,285 行 README + 分节 Markdown；多节自注「与 ChatGPT 合写」 | **只改写事实并纠错**：不复制任何文字或代码 |
| 3 | `benui-dev/benui-site` | `99b80f8`（2022-08-03） | — | 只有一个 README（benui.ca 的问题反馈仓库），**没有 `content/` 目录** | 无内容可取。其 README 指明说明符文档在 `benui-dev/UE-Specifier-Docs`，改从那里取（见 #3b） |
| 3b | `benui-dev/UE-Specifier-Docs` | `6964704`（2025-03-11） | **Apache-2.0** | benui.ca 说明符页面的 YAML 源：453 条（UPROPERTY 157、UCLASS 71、UFUNCTION 61、USTRUCT 10、UENUM 8、UPARAM 7、UINTERFACE 7、UMETA 5、命令行参数 127） | **合入**：YAML 原样 vendored + 生成 Markdown + 新写检查器 |
| 4 | `islamhaqq/UnrealEngineDeepDive` | `2d3da4d`（2024-02-22） | **无 LICENSE 文件** | 1,388 行 README，按 Gregory《Game Engine Architecture》分层对照 UE 源码；大量小节为空 | **只改写事实并纠错** |
| 5 | `mikeroyal/Unreal-Engine-Guide` | `048895b`（2025-06-26） | **无 LICENSE 文件** | 3,331 行链接索引（工具、平台、课程、外部 SDK）；`Getting started … .cpp` 只有一个空类 | **不含模块名或头文件**：只取其子系统 / 工具清单作为映射表的选题种子，模块与头文件由本工作室整理并逐条标证据 |

---

## 1. 去向 / Where each piece went

### 1a. Monolith → `/ue-editor-tools` `references/monolith-editor-api-map/`

| 文件 | 内容 | 生成方式 |
|---|---|---|
| `README.md` | **意图 → 编辑器 C++ 调用字典**：§1 通用编辑骨架（事务 → `Modify` → `PreEditChange` → 写 → `PostEditChange[ChainProperty]` → 标脏 / `MarkBlueprintAs[Structurally]Modified` → 编译 → 保存）与新建资产骨架；§2–§5 蓝图、材质、Niagara、动画各 13–16 条「需求（中英）→ 调用顺序 → Build.cs 模块 → Monolith action 证据 → 坑」 | 手写，读处理函数源码与注释得出 |
| `reflection-layer.md` | 用反射从工具 / JSON 写任意 `UPROPERTY`：属性查找、点号 + 方括号路径、按属性类型分派写入（UDS 枚举、`_MAX` 哨兵、Map 的位置式 ImportText）、写入骨架、schema 与 dry-run | 手写，改写自 `FMonolithReflectionWalker`、`MonolithEditCradle`、`FMonolithDryRunGuard` 的做法 |
| `gen-blueprint.md`、`gen-material.md`、`gen-niagara.md`、`gen-animation.md` | 逐 action：描述、参数、处理函数（含两层模块内 helper）调用的引擎 API；每域「引擎 API 按使用 action 数排序」 | `<STUDIO>/tools/ue-ecosystem/monolith_api_map.py`（可复现） |

另：`/ue5-mcp` `references/mcp-server-landscape.md` 一览表、安全表各加 Monolith 一行，§ Ideas 加两条
（命名空间分发 + 简短发现；每次写入的编辑骨架）。**不接入**：工作室只支持 Epic 与 ue-mcp 两条通道，第三条要 ADR。

### 1b. benui → `/ue-cpp-foundations` `references/benui-specifiers/` + `<STUDIO>/tools/ue-specifiers/`

| 文件 | 内容 |
|---|---|
| `<STUDIO>/tools/ue-specifiers/yaml/*.yml` | 上游 YAML，**未改动** |
| `<STUDIO>/tools/ue-specifiers/LICENSE`、`NOTICE` | Apache-2.0 全文；NOTICE 按 §4(b) 写明本模板的改动 |
| `<STUDIO>/tools/ue-specifiers/gen_specifier_docs.py` | YAML → Markdown（去图片、按组分文件；UPROPERTY 拆成 editor / decorators / logic 三份） |
| `references/benui-specifiers/*.md` | 11 份：`README.md`（453 条一行索引，回答「这个说明符是真的吗」）+ 每个宏一份 + 命令行参数 |
| `<STUDIO>/tools/ue-specifiers/check_specifiers.py` | **新写**：扫描头文件，报 `UNKNOWN_META`（编造的 meta 键——UHT 照单全收、编译通过、静默无效）、`META_USED_BARE`、`MAIN_IN_META`、`UNKNOWN_MAIN`、`META_OTHER_MACRO`、`INCOMPATIBLE`、`MISSING_REQUIRED`；`--engine-root` 到引擎源码里搜未知名字；只出观察、不改代码 |
| `<STUDIO>/tools/ue-specifiers/supplement.yml` | 工作室数据：benui 缺、本地 quodsoler 5.8 列表（自述取自 `ObjectMacros.h`）有的 20 个名字；以及 UHT 也接受裸写的 meta 键（`DisplayName`） |
| `<STUDIO>/tools/ue-specifiers/tests/` | 离线夹具测试：`Hallucinated.h` 每种错误一例 |

### 1c. Guide-UnrealEngine → `/ue-cpp-foundations` `references/pointers-uht-comparison.md`

UHT 流水线表（解析 → 生成什么 → `GENERATED_BODY` 为什么绑行号 → metadata 只在编辑器 → UHT 存的标志与写的说明符
不同，后一点取自 Monolith 的 UHT 产物读取器）；15 种指针 / 引用类型的强弱、销毁后行为、序列化、用途对照；
委托决策表（本地 `delegate-patterns.md` 已有写法，这里只补 sparse / event / 模板形式与绑定生命周期）；字符串一句话表；
§5 纠错表。委托与容器的其余内容本地已覆盖，不重复。

### 1d. UnrealEngineDeepDive → `<STUDIO>/engine-reference/unreal/engine-architecture.md`

编辑器与运行时同源（`UGameEngine` / `UUnrealEdEngine`、`GEngine` / `GEditor`、PIE 是同进程的第二个世界）；
启动与主循环（平台入口 → `GuardedMain` → `PreInit` 的模块加载阶段 → `Init` → `EngineTick` → `UWorld::Tick` 的 Tick 分组 → 渲染线程）；
World / Level / Actor 层级与 Outer 链、GC 根；复制 API 之下的网络栈（NetDriver / Connection / Channel / bunch / PacketHandler /
NetGUID / Replication Graph 与 Iris 的配置方式）；Gregory 分层 ↔ UE 源码目录 ↔ 工作室 skill；所有图编辑器同构；§7 纠错表。

### 1e. Unreal-Engine-Guide → `<STUDIO>/engine-reference/unreal/subsystem-module-header-map.md`

59 个子系统 →  Build.cs 模块 → 插件 → 关键头文件 → 负责 skill。数据在 `<STUDIO>/tools/ue-ecosystem/subsystem_map.csv`（手写），
`<STUDIO>/tools/ue-ecosystem/subsystem_map.py` 渲染并给**每条声明标证据**：模块 E（在 UnrealXu 按 5.8.2 引擎源码建的模块索引里）/
M（Monolith 的 Build.cs 依赖，5.7/5.8 编译通过）；头文件 M（Monolith 实际 `#include`）/ S（本仓库引用过）；
都没有 = `?`（UNVERIFIED）。证据清单另存 `<STUDIO>/tools/ue-ecosystem/evidence/`，离线可复现。结果：模块 81/89、头文件 166/184 有证据，
其余 26 条当时标 `?`（多为插件模块——引擎索引不收插件——和 Monolith 未用到的头文件）。§6a 之后 89 个模块、184 个头文件全部在 UE 5.8.4 源码中找到，带 **V**。

### 1f. 父 skill 的路由行

| Skill | 版本 | 新增 |
|---|---|---|
| `ue-cpp-foundations` | 1.1.0 → 1.2.0 | 两条 Activation、两条清单、`provenance` / `upstream-license`（Apache-2.0 benui） |
| `ue-editor-tools` | 1.3.0 → 1.4.0 | 两条 Activation、两条清单、`provenance` / `upstream-license`（MIT tumourlove） |
| `ue5-mcp` | 3.5.0 → 3.6.0 | 一条 Activation、一条清单、`provenance` |
| `ue-k2node-custom-nodes`、`ue-toolset-authoring`、`ue-module-build-system`、`ue-gameplay-framework`、`ue-networking-replication`、`ue-testing-debugging` | 次版本 +1 | 各一条 Activation（指向新参考）、一条清单 |

Loading Table、`ue-skill-map.md`、`workflow-skill-map.md` 不变（没有新 skill；引擎侧核对见 §6a——只核了名字与位置，没有编译，因此不进 Loading Table）。

---

## 2. 机械转换 / Transformations

- **benui**：`gen_specifier_docs.py` 把 YAML 渲染成 Markdown——`usage` 列按位置（main / meta）与类型生成写法示例；
  `comment` 里的站内链接 `](/unreal/…)` 改成 `https://benui.ca/unreal/…`；`images` 字段丢弃；`utility` 为空时不写。
- **Monolith**：`monolith_api_map.py` 去注释后解析 `Registry.RegisterAction(ns, action, description, handler, FParamSchemaBuilder…)`，
  按 `CreateStatic(&X)` 找处理函数体（`CreateLambda` 用内联体），提取：静态调用 `Type::Func(`（排除容器、字符串、JSON 与
  Monolith 自身类型）、`Get*Subsystem<T>`、`NewObject<T>`、一组生命周期成员调用（`PostEditChange`、`MarkPackageDirty`、
  `RequestCompile`、`TryCreateConnection`、`AllocateDefaultPins`、`*EditorOnly` …）、事务；再跟进模块内 helper 两层。
  **找不到处理函数的 action 输出 `NOT EXTRACTED` 并让脚本以 1 退出**——与「读到了但没有匹配到引擎调用」（`—`）区分。
- **子系统表**：见 §1e；skill 列必须是磁盘上存在的 skill，否则脚本以 1 退出。

---

## 3. 安全审查 / Security review（skill-hunt §5a）

对五个仓库（含 UE-Specifier-Docs）的 Markdown / YAML 做了注入、越权、外传、破坏性指令与隐藏字符扫描：
零宽 / 双向控制字符无；指令型文本无（命中的只有 Monolith 规格里「ignore prior noise」的日志说明、UCLASS 文档里
「ignore all inherited ShowCategories」的说明、一个 CI 工作流里清 `.dSYM` 的 `rm -rf`）。

| 发现 | 处理 |
|---|---|
| Monolith 的 HTTP 服务器 **监听所有网卡**（`FHttpServerModule` 不能指定绑定地址；CORS 只挡浏览器），无鉴权 | 写进对比表安全栏：要用就把 TCP 9316 防火墙到回环，或关 **MCP Server Enabled** |
| Monolith 自动更新器（默认关，下载后核对 SHA256，退出时替换插件） | 安全栏：保持关闭 |
| Monolith 自带 18 个 `Skills/*.md` | 是该服务器的工具手册（与 VibeUE skill 同类），**不进** `<STUDIO>/skills/`；其中有用的工程知识已体现在字典里 |
| Guide-UnrealEngine 多节注明「与 ChatGPT 合写」 | 事实逐条核对，错误进纠错表（§5），不当作权威来源 |

---

## 4. 未吸收 / Left out

| 内容 | 原因 |
|---|---|
| Guide-UnrealEngine、UnrealEngineDeepDive、Unreal-Engine-Guide 的任何原文、代码、图片 | 无许可证文件 = 不能复制；只改写事实 |
| Guide-UnrealEngine 的通用 C++ 教程（OOP、循环、STL、时间复杂度…）、快捷键、控制台命令列表 | 不是 UE 特有知识，或本地已有（`/ue-testing-debugging`） |
| Unreal-Engine-Guide 的 VR / Vulkan / Metal / 摄影测量 / LiDAR / 线性代数链接 | 链接索引，无可蒸馏内容；与工作室范围无关 |
| UE-Specifier-Docs 的 `images/`（2 MB）、`Example/` 工程、`tests/` | 图片在 Markdown 里无处显示；示例工程只用作检查器的测试语料，未入库 |
| Monolith 的其余 16 个模块（AI、GAS、UI、Audio、Mesh、LevelSequence、ComboGraph、LogicDriver、Reflection Intelligence…）的逐 action 映射 | 用户指定的范围是蓝图、材质、Niagara、动画；脚本的 `DOMAINS` 加一行即可扩展 |
| Monolith 的服务器 / 插件源码与二进制、离线查询工具 | 第三条 MCP 通道需要 ADR（`mcp-server-landscape.md` § Choosing） |
| benui-site | 无内容（§0） |

---

## 5. 对上游错误的纠正 / Upstream errors corrected

完整表格在两份参考里：`/ue-cpp-foundations` `references/pointers-uht-comparison.md` §5（8 条）与
`engine-architecture.md` §7（7 条）。摘要：

- 软指针「先 `IsValid()` 再 `LoadSynchronous()`」——未加载时 `IsValid()` 为 false，加载永远不会发生；应判 `IsNull()` / `IsPending()`。
- 「漏标 `UPROPERTY()` 会内存泄漏」「Raw 绑定的委托不解绑会泄漏」——实际是悬空指针 / 释放后使用，会崩溃。
- `BindDynamic` 带 payload 参数——动态委托不支持 payload。
- 「不要用 `FSoftObjectPath`」——它是公开 API，`FStreamableManager` 就收它。
- 网络代码在 `UdpMessaging`、协议叫「UDPG」——游戏网络是 `UNetDriver` / `UNetConnection` / channel；UdpMessaging 是 Message Bus。
- 在 `StartPlay` 里 `SetReplicationDriver<…>()`——Replication Graph 用 `DefaultEngine.ini` 的 `ReplicationDriverClassName` 配置。
- `IMPLEMENT_MODULE(FDefaultModuleImpl, …)` 配 `FMyModule::StartupModule`——宏必须写 `FMyModule`，否则启动代码不执行。
- 「断言在 Shipping 里全部移除」——`verify` 保留表达式。

benui 字典本身未发现错误，但它停在 2025-03（UE 5.5 及以前），且缺 20 个 5.8 名字（`supplement.yml`）。

---

## 6. 验证 / Verification（2026-11-02）

| 项 | 结果 |
|---|---|
| `check_specifiers.py` 对 Monolith 332 个头文件（UE 5.7/5.8 编译通过的真实代码） | **0 条观察**（加入 supplement 前：26 条 `Category`、13 条裸 `DisplayName`，均为字典缺口，已补） |
| `check_specifiers.py` 对 benui 自带 `Example/` | 17 条，全部在演示边界用法的示例里：`AutoExpandCategories` / `AutoCollapseCategories` 同时出现 6 条 `INCOMPATIBLE`、写进 `meta=` 的 5 条 `MAIN_IN_META`（该示例正是在试 meta 写法——UCLASS 的这类说明符本就存成同名 metadata，因此消息措辞改为「通常无效」而非「无效」）、`ConfigHierarchyEditable` 依赖类级 `Config` 的 4 条 `MISSING_REQUIRED`、`UCLASS(Category=…)` 2 条 `UNKNOWN_MAIN` |
| `tests/test_check_specifiers.py` | PASS（6 种观察各一次、无多余、`--strict` 退出 1）；变异：注释掉 `UNKNOWN_META` 分支 → 测试变红，已还原 |
| `--engine-root` 指向不存在的目录 | 输出 `NOT SEARCHED`，不会冒充「not found」 |
| `monolith_api_map.py` | 545 个 action 全部找到处理函数（0 `NOT EXTRACTED`）；74 个只做反射读取 / JSON 整形（`—`）。变异：把函数定义正则改回只认同行 `{`（开发中真实出过的 bug）→ 535 个 `NOT EXTRACTED`、退出 1 |
| 字典 README 引用的 Monolith action 名 | 脚本逐条比对 `gen-*.md`：初稿 10 个名字不存在（凭印象写的），已全部改成真实 action 并复查为 0 |
| `subsystem_map.py` | 59 行，skill 列全部存在；合并前模块 81/89、头文件 166/184 有证据，§6a 后 89/89、184/184（V） |
| `gen-index.sh` / `gen-wiring.sh` | 160 skills，in sync |
| `/studio-doctor` | **0 FAIL**，1 WARN（引擎未 pin——模板出厂状态，合入前即有）。合入中出现并修掉：裸 `python3` 调用（改 `py -X utf8`）、三处 universal skill 无条件指向 `docs/`（改为标「本模板」）、一处跨 skill 相对路径 |
| 引擎侧 | **已对 UE 5.8.4 源码核对**（用户的 fork，见 §6a）；仍未编译、未在编辑器里实跑 |

---

## 6a. 对 UE 5.8.4 源码的核对 / Checked against the engine source（2026-11-02）

用户随后提供自己的引擎 fork `AdaSeraph/UnrealEngine5.8`，要求「核对完以后合并」。分支 `release` @ `f45729c`
（2026-10-20，提交信息「5.8.4 release」，`Engine/Build/Build.version` = 5.8.4）。做法：浅克隆 + `--filter=blob:none`
+ 稀疏检出，只取被核对的约 90 个文件；文件树用 `git ls-tree`（不下载内容）。**这是名字与位置的核对，不是编译。**

| 对象 | 核对方式 | 结果 | 改动 |
|---|---|---|---|
| 编辑器 API 字典（`monolith-editor-api-map/README.md`） | 133 个类 / 函数 / 枚举名逐个在对应头文件里找 | 全部存在，**1 处错**：IK 重定向行把 `SetSourcePelvisBone` / `SetTargetPelvisBone` / `GetSettings` 写在 `UIKRetargeterController` 上——5.6 起骨盆骨骼在 Pelvis Motion 操作的控制器 `UIKRetargetPelvisMotionController`（`RetargetOps/PelvisMotionOp.h`），全局设置是 `GetGlobalSettings` / `SetGlobalSettings`，`Get/SetRootSettings` 自 5.6 弃用；另 `AnimationBlueprintLibrary` 是引擎 Editor 模块，不是插件 | 改正该行与模块说明；横幅改为「已对 5.8.4 核对名字」 |
| `reflection-layer.md` | `ImportText_Direct`、`FScriptArrayHelper::AddValues/EmptyValues`、`FScriptMapHelper::FindValueFromHash/AddPair`、`SetObjectPropertyValue`、`FEditPropertyChain`、`UEnum::ContainsExistingMax/GetValueByNameString`、`CPF_Deprecated`、`FStructureEditorUtils::GetVarDescByGuid` | 全部存在 | — |
| 子系统映射表 | 89 个模块对 2,607 个 `*.Build.cs`；184 个头文件对 `Public/` / `Classes/` 路径；插件归属对 `.uplugin` 位置 | 模块与头文件 **100% 存在**；插件列 **5 行不准**（GameFeatures 行漏 `ModularGameplay`、State Tree 行漏 `GameplayStateTree`、Geometry 行漏 `ProceduralMeshComponent`、Online 行把 `OnlineSubsystem*` 归到 CommonUser 且 `CommonUser` 在该 fork 里是 Lyra 示例插件、`AnimationBlueprintLibrary` 不是插件） | 改 CSV；`subsystem_map.py --refresh-engine` 新增 **V** 证据（`evidence/engine-paths.tsv`）与插件归属检查（变异：删一个插件名 → 退出 1） |
| 说明符字典（benui） | 新写 `extract_uht_specifiers.py`：读 UHT 的 C# 说明符表（`EpicGames.UHT/Specifiers/*.cs`）并按 `Utils/UhtTables.cs` 的继承关系合并 → `<STUDIO>/tools/ue-specifiers/uht-specifiers.json` | benui 的主说明符里 **6 个在 5.8.4 UHT 中不存在**（裸写即 UHT 报 `Unknown specifier`）：UPROPERTY `Native` / `NoExport` / `SerializeText`，UCLASS `ScriptName`，UENUM `ScriptName` / `ToolTip`；反过来 UHT 接受、benui 未列为主说明符的名字（如 `Getter` / `Setter`、`FieldNotify`、`Verse`、`StateStream*`、Default 表里各宏通用的 `DisplayName` / `Category` …）列在 `benui-specifiers/README.md` 末尾 | 生成页给这 6 条标 **Not a UHT 5.8.4 specifier**；检查器以 UHT 表为裸说明符的权威，新增 `NOT_IN_UHT`（夹具 + 变异测试）；无该 JSON 时输出 `UHT tables: NOT ASSESSED` |
| 「UHT 对 `meta=` 照单全收」「裸 `DisplayName` 可用」 | `Parsers/UhtSpecifierParser.cs`、`UhtDefaultSpecifiers.cs` | 成立：未知裸说明符 → `Unknown specifier '<X>' found while parsing`；`meta=` / `UMETA` 的键直接写入 metadata；`DisplayName` 在 Default 表里，各宏都可裸写 | 错误信息原文更正（此前写成「Unknown variable specifier」） |
| `pointers-uht-comparison.md` | `WITH_METADATA`（= `WITH_EDITORONLY_DATA`，`CoreMiscDefines.h`）、`ESPMode::ThreadSafe` 默认（`SharedPointerFwd.h`）、`TStrongObjectPtr`、软指针 `IsNull` / `IsPending`、稀疏委托、`DECLARE_EVENT`、GC 间隔 | 成立，**2 处更正**：`NotBlueprintable` 并非「不存储」，而是写 `IsBlueprintBase=false` 并移除 `BlueprintType`；`MinimalAPI` 是类标志；GC 间隔代码默认 60 s、`BaseEngine.ini` 设为 **61.1 s** | 已改；横幅列出核对项 |
| `engine-architecture.md` | 四个平台入口文件、`GuardedMain` 等 7 个函数、加载阶段、Tick 分组、世界类型、`UIpNetDriver`（在 OnlineSubsystemUtils **插件**里）、`UDemoNetDriver`、`ReplicationDriverClassName`、`CreateReplicationDriverDelegate`、UdpMessaging（Messaging 插件） | 全部存在 | 横幅改为「已核对名字与位置」 |

仍未覆盖：调用顺序与运行时行为（只读源码，未运行）；`TObjectPtr` 在 cooked 构建中的表现；5.8 以下版本。

## 7. 跟进上游 / Re-syncing

换引擎版本时：`py -X utf8 <STUDIO>/tools/ue-specifiers/extract_uht_specifiers.py --engine-root <UE>` 与
`py -X utf8 <STUDIO>/tools/ue-ecosystem/subsystem_map.py --refresh-engine <UE>`，再重新生成说明符文档并复核 §6a 的 API 名单。


1. 克隆 `tumourlove/monolith`、`benui-dev/UE-Specifier-Docs` 到空目录；先按 skill-hunt §5a–§5c 审查新增内容。
2. benui：替换 `<STUDIO>/tools/ue-specifiers/yaml/`，`py -X utf8 <STUDIO>/tools/ue-specifiers/gen_specifier_docs.py`，跑测试，再对一份已知干净的代码跑检查器；
   更新 `NOTICE`、生成器的 `UPSTREAM` 行、本记录的提交号。
3. Monolith：`py -X utf8 <STUDIO>/tools/ue-ecosystem/monolith_api_map.py <clone>`（只替换 `gen-*.md`）；对比 README 字典引用的 action 名（§6 的比对）；
   `py -X utf8 <STUDIO>/tools/ue-ecosystem/subsystem_map.py --refresh-evidence <clone>` 刷新证据清单；按 `mcp-server-landscape.md` § 复核那一行。
4. 三个无许可证的仓库：只能重新阅读、重新改写；纠错表随之复核。
5. `bash <STUDIO>/skills/studio-doctor/gen-index.sh`、`/studio-doctor`、改动 skill 的 `/skill-test static`。

---

## 8. 许可 / Licenses

- `tumourlove/monolith`：MIT，Copyright (c) 2026 tumourlove。被改写 / 蒸馏的内容在每个文件头部保留出处；MIT 全文与
  `<STUDIO>/engine-reference/unreal/ue-ecosystem-merge.md` §8 相同（仅版权行不同）。
- `benui-dev/UE-Specifier-Docs`：Apache-2.0（Ben Humphreys / benui）。全文 `<STUDIO>/tools/ue-specifiers/LICENSE`，改动说明 `<STUDIO>/tools/ue-specifiers/NOTICE`。
- `MrRobinOfficial/Guide-UnrealEngine`、`islamhaqq/UnrealEngineDeepDive`、`mikeroyal/Unreal-Engine-Guide`：仓库无许可证文件，
  未复制任何内容；本工作室的文字是独立撰写，引用其提交号仅作出处。
