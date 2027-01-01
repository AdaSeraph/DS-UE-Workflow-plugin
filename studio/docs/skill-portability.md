# Skill 可移植性契约 / Skill Portability Contract

适用于 `<STUDIO>/skills/` 下所有技能，以及 `<STUDIO>/agents/` 下的 agent 定义（§2 的 token
契约对两者一律生效）。**新写的必须符合；改存量时按本文对齐。**
格式与结构约定见 `skill-authoring-conventions.md`——那篇管"长什么样"，本篇管"能不能拿去别的工程用"。

DSH 中**无**内置 `agent-memory/` 目录，持久化笔记请写入工程 `production/`：记忆天然有主，规则是搬迁时按类型清理，
见 `<STUDIO>/rules/agent-memory.md` 与 §5 第 2 步。

---

## 0. 问题与决策修订 / The problem, and a reversed decision

2026-08-10 全量扫描 147 个 skill：**只有 30 个与来源工程（ProjectZero）零耦合**。其余 117 个至少踩中一类硬绑定：

| 耦合类型 | 文件数 | 换个工程后的后果 |
|---|---|---|
| `ProjectZero` / `ProjectZeroEditor` / `ProjectZero.uproject` | 19 | 编译、测试命令直接跑错目标 |
| `Source/ProjectZero/` 源码路径 | 9 | 路径不存在，glob 全空 |
| `Hakoniwa*` 本作类名当通用例子 | 5 | 通用技能里躺着本作专属事实 |
| `E:\UnrealEngine` / `D:\UnrealEngine` 绝对机器路径 | 8 | 换机器即失效 |
| 工作室模板目录（`design/gdd`、`production/`、`<STUDIO>/docs/`） | ~60 个 `ue-*` 各 1–2 处 | 单独外带一个 `ue-*` 技能 → 死链 |

**这是被自己修出来的。** `skill-authoring-conventions.md` §5 记着：吸收外部 skill 时发现 32 个
技能引用了来源工程不存在的 `.agents/ue-project-context.md`，当时的修法是"全部改指真实来源
`<STUDIO>/STUDIO.md` 及其引用链"。那修法在单工程假设下正确，但它把死链换成了**硬绑定**——
换一个工程，`<STUDIO>/docs/technical-preferences.md` 同样不存在。

同一节还明确**否决**过 Sophriel 的 Pre-Flight Discovery Protocol（每次现场 `find *.uproject`
探目录），理由是"工程结构固定，每次重探是浪费"。

> **本文修订该否决。** 前提变了：技能库要服务多个 UE5 工程，不再是单工程私产。
> 结构固定的假设只在本仓库成立，跨工程就不成立。**现场解析重新变成正确答案**——
> 但只在需要工程事实的那一刻解析，不做无差别的全量预探（原否决理由里对"浪费"的判断仍然有效）。

**不设"项目专属"层。** 每个技能都必须能落到任意 UE5 工程；工程的事实靠运行时解析取得，
不落进任何一个由技能读取的项目档案文件——那种档案本身就是新的一处硬绑定。

---

## 1. 三层分级 / Three tiers

frontmatter 必填 `portability:`，取值三选一。三层**都不绑定具体工程**，区别只在于依赖多少环境。

| tier | 含义 | 可以依赖 | 不得依赖 |
|---|---|---|---|
| `universal` | 任意 UE5 工程零配置可用。纯引擎知识与工程内可现场解析的事实 | `.uproject`、`Source/**/*.Build.cs`、`Config/*.ini`、引擎源码 | 工作室文档树、构建工具链、任何模板私有路径 |
| `pipeline` | 需要构建/引擎**环境**，但不需要工作室文档 | 以上 + UBT / `UnrealEditor-Cmd` / 引擎源码根 / 本机引擎 pin 文件 | 工作室文档树（`design/`、`production/`、`docs/architecture/`） |
| `studio` | 需要本模板的文档树，随模板整体迁移 | 以上 + `design/`、`production/`、`docs/`、`<STUDIO>/docs/`、`<STUDIO>/agents/` | 具体工程名、类名、绝对路径（**这条对三层一律强制**） |

判定口诀：**只讲引擎怎么写代码 → `universal`；要跑编译/测试/读引擎源码 → `pipeline`；
要读或写策划、生产、架构文档 → `studio`。**

`studio` 不是"项目专属"的委婉说法：它绑的是**模板约定**，任何采用本模板的工程都成立。
一旦某个技能只在某一个工程成立，那不是 `studio`，那是缺陷，按 §3 修掉。

---

## 2. 运行时解析契约 / Runtime resolution contract

技能正文里写 **token**，不写字面值。每个 token 的解析阶梯如下，**逐级下降，每级都要校验，
校验不过就落到下一级**（本机实测：registry 里可以躺着一条指向已搬走目录的陈旧记录）。

| Token | 含义 | 解析阶梯 |
|---|---|---|
| `<PROJECT>` | 工程根目录 | 含**唯一** `*.uproject` 的目录。0 个 → 不是 UE 工程，技能不适用，明说并停；≥2 个 → 问用户 |
| `<UPROJECT>` | uproject 文件 | 同上那个文件（`<PROJECT>/<Name>.uproject`） |
| `<GAME_MODULE>` | 主运行时模块名 | ① `<UPROJECT>` JSON → `Modules[]` 中首个 `"Type": "Runtime"` 的 `Name`；② 回退：`Source/` 下唯一含同名 `*.Build.cs` 且不以 `Editor`/`Tests` 结尾的子目录；③ 问用户 |
| `<SOURCE_ROOT>` | 主模块源码根 | `<PROJECT>/Source/<GAME_MODULE>`（`Private/`、`Public/` 在其下） |
| `<EDITOR_TARGET>` | UBT 编辑器目标名 | ① glob `Source/*Editor.Target.cs` → 文件名去掉 `.Target.cs`；② 回退 `<GAME_MODULE>Editor` |
| `<TEST_FILTER>` | Automation 测试命名空间前缀 | ① 默认 `<GAME_MODULE>`；② 存疑时 grep `IMPLEMENT_.*AUTOMATION_TEST` 取测试名首段核实 |
| `<ENGINE>` | 引擎根目录 | 见下方引擎阶梯 |

### 引擎阶梯 `<ENGINE>`

1. 命令行/参数显式传入 → 用它。
2. `UE_SOURCE_PATH` 环境变量。
3. 工程若有本机 pin 文件（本模板是 `<STUDIO>/engine-reference/unreal/engine-path.local`，gitignored）→ 读它。**没有这个文件不是错误**，继续下一级。
4. `<UPROJECT>` 的 `EngineAssociation`：
   - 值是 GUID → 查 `HKCU\Software\Epic Games\Unreal Engine\Builds`，GUID 即键名，值即路径（源码构建）。
   - 值是版本号（如 `5.8`）→ 查 `HKLM\SOFTWARE\EpicGames\Unreal Engine\<ver>` 的 `InstalledDirectory`（Launcher 安装）。
5. 问用户。

**每级校验**：`<ENGINE>/Engine/Build/Build.version` 存在；读其 `MajorVersion`/`MinorVersion`/`PatchVersion`
作为**实际**引擎版本。校验失败 → 当这级没给出答案，继续下降，**不要**把失败路径带进后续命令。

引擎源码一律**只读**。任何技能不得 Write/Edit `<ENGINE>` 下的文件（改引擎源码是
`ue-engine-shader-modification` 在用户显式授权下的独立流程，不是顺手行为）。

### 写法示例

```
❌  "<ENGINE>\Engine\Build\BatchFiles\Build.bat" MyGameEditor Win64 Development -Project="<PROJECT>\MyGame.uproject"
✅  "<ENGINE>\Engine\Build\BatchFiles\Build.bat" <EDITOR_TARGET> Win64 Development -Project="<PROJECT>\<UPROJECT>"
```

token 在正文里保持尖括号原样；agent 执行前按本节阶梯解析。**已解析过的值在同一次会话内可复用，
不必每条命令重解析**——现场解析的成本花在第一次，不是每一次。

---

## 3. 禁止清单 / Ban list

以下内容在**任何** tier 的技能正文里都不允许出现。审计脚本见 §6。

| 禁止 | 改成 |
|---|---|
| 具体工程名（如 `MyGame`、`MyGameEditor`、`MyGame.uproject`） | `<GAME_MODULE>` / `<EDITOR_TARGET>` / `<UPROJECT>` |
| 具体源码路径（`Source/MyGame/...`） | `<SOURCE_ROOT>/...` |
| 本作类名当通用例子（如某工程的 `A<作品名>CombatCharacter`） | 中性示例名（`AMyCombatCharacter`、`<GAME_MODULE>Character`），或标注为"某工程实例"的引文 |
| 绝对机器路径（`D:\UnrealEngine`、`C:\Users\...`） | `<ENGINE>` + §2 阶梯 |
| `universal` 层引用工作室文档树 | 见 §4 的自足式上下文段落 |

**例外**：本文与 `skill-authoring-conventions.md` 本身、以及 `<STUDIO>/engine-reference/` 下的
工程实测快照，可以出现真实路径与真实类名——那是记录事实的地方，不是被复用的指令。

---

## 4. Project Context Gate —— 标准段落 / The canonical context paragraph

`universal` 层技能在给建议前需要工程上下文时，**不得**指名任何模板私有文件。统一用这段（可裁剪尾巴）：

```markdown
**Project context first.** Read the project's own context file if it has one
(`CLAUDE.md` / `AGENTS.md`, plus anything it references); otherwise derive the facts on the spot:
`*.uproject` → engine version + enabled plugins, `Source/*/*.Build.cs` → module names + dependencies,
`Config/Default*.ini` → subsystem and plugin settings. 没有上下文文件不是阻塞——现场解析，别猜。
From it, determine: <本技能实际需要的那几项>
```

关键在**降级路径**：有 `<STUDIO>/STUDIO.md` 就读，没有就从 `.uproject` 现场解析，两条路都走得通。
原来那句 `Read \`<STUDIO>/STUDIO.md\`（及其引用的 <STUDIO>/docs/technical-preferences.md、
<STUDIO>/engine-reference/unreal/VERSION.md）` 只有第一条路，落到别的工程就是三个死链。

`studio` 层不受此限——它本来就跟着模板走，可以直接引用模板文件。

---

## 5. 搬到新工程 / Dropping `<STUDIO>/` into another project

以下步骤 2026-08-10 实测过（造了一个名为 `NewGame` 的空 UE 骨架，拷入 `<STUDIO>/` 验证）。

1. 把本仓库的 `<STUDIO>/` 整个拷进新工程根目录（与 `*.uproject` 同级）。
2. **清掉上个项目的记忆**——DSH 无内置 `agent-memory/` 目录；工程持久化笔记位于工作区 `production/`，迁移时需单独清理。
   按 `<STUDIO>/rules/agent-memory.md` 清理工程 `production/` 笔记：删 `type: project` 记忆 → 清 `MEMORY.md`
   悬空索引 → **人工**改 `user-profile.md` 里的旧项目名。
   `type: user` / `type: feedback` 保留（人和协作偏好跨项目成立）。

   **忘了这步不会报错，只会让 agent 按另一款游戏的设定做决策**——所以前两步 doctor 做成了 FAIL。
   第三步无法自动判定，只能靠人读一遍。
3. 跑一次体检：`bash <STUDIO>/skills/studio-doctor/doctor.sh`
4. **预期只有一条 FAIL**：`engine-path.local missing`。按提示跑 `/learn-engine-api doctor`
   指向本机引擎即可。这不是缺陷，是新机器必须做一次的初始化。
   （若第 2 步漏了，会多一条 notes belonging to another project。）
5. `universal` + `pipeline` 两层（72 条）**此时已经可用**，零额外配置——
   工程名、模块名、编辑器目标、测试命名空间全部从 `*.uproject` 现场解析。
6. `studio` 层（75 条）需要文档树才有意义：要用 `/dev-story`、`/gate-check` 这类
   流程技能，先建 `design/`、`production/`、`docs/architecture/`（或跑 `/start` 引导）。
   **树不存在不会报错**——doctor 会打一行 "studio doc tree not present" 并跳过，
   不会把每一条引用都算成死链（早期版本会，一次报 73 条，真信号全被埋掉）。

实测解析结果（`NewGame` 工程）：

| Token | 解析值 |
|---|---|
| `<UPROJECT>` | `NewGame.uproject` |
| `<GAME_MODULE>` | `NewGame` |
| `<SOURCE_ROOT>` | `Source/NewGame` |
| `<EDITOR_TARGET>` | `NewGameEditor` |
| `<TEST_FILTER>` | `NewGame` |

> **用户级 skill 目录的坑**：`~/.dsh/skills/` 里若有同名 skill，会与工程内的那份
> 重名。本机 2026-08-10 清理过 27 个这样的重名项（它们是指向 `~/.agents/skills/` 的
> 符号链接，删的是链接、原内容未动）。新机器上若再出现同名，**先删用户级那份**——
> 否则你以为在用工程里改好的版本，实际加载的可能是另一份。

## 6. 审计 / Auditing

```bash
cd "$DSH_UE_STUDIO_ROOT/skills"
# 禁止清单：应无输出（把 MyGame 换成你的工程名；/studio-doctor 会自动从 *.uproject 推导）
grep -rlE 'ProjectZero|Hakoniwa|MyGame|[A-Z]:[\\/][\\/]?(UnrealEngine|Users)' . 
# 缺 portability 标签的
grep -L 'portability:' */SKILL.md
# universal 层却引用了工作室文档树的（越级依赖）
grep -l 'portability: universal' */SKILL.md | xargs grep -lE '(design/gdd|production/|\$DSH_UE_STUDIO_ROOT/docs/|docs/architecture/)'
```

三条命令都应无输出。合入新 skill 前跑一遍；`/skill-hunt` 吸收外部 skill 时，
本文 §3 与 §2 并入其死链审查（该技能 §5c）一并执行——外来技能带的是**它自己**的
工程约定，不是本库的。
