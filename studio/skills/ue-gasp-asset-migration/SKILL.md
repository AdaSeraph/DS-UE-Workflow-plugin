---
name: ue-gasp-asset-migration
description: Migrate GASP's animation stack by Asset Registry dependency closure and prove it complete. Triggers on migrate GASP, dependency closure, missing references after migrate, SandboxCharacter_Mover_ABP, headless validation. 中文触发：迁移 GASP/搬资产/依赖闭包/迁移后引用丢失/资产红叉。
user-invocable: true
metadata:
  version: 1.0.0
  verified: 2026-08-25 — 全部数值取自 `E:\GameAnimationSample` 上真实的 Asset Registry 闭包审计（引擎 `5.8.1-56057345+++UE5+Release-5.8`，1790 包）与端到端重建 + 官方 Unreal MCP 验收（源工程 `AgentKit/VALIDATION_REPORT.md`、`AgentKit/audits/ue58-mover-manifest.json`）；本库合入当天用本 skill 自带的 `scripts/unreal_gasp_audit.py` **独立重跑了一次审计**（`D:\EpicGames\UE_5.8`，136 秒），manifest 与参考审计逐项比对 **0 处不一致**（package_count / files / class_counts / anim_blueprint_graphs / target_skeleton 全等）
  provenance: 本机 `E:\GameAnimationSample` 的 `AgentKit/ue-gasp-mcp-builder` — 2026-08-25 蒸馏合入
  upstream-license: Studio-authored/owned work; published under MIT in this DSH plugin (rights confirmed by AdaSeraph, 2026-12-15).
  risk: caution
  argument-hint: '[GASP migration question]'
  allowed-tools: Read, Glob, Grep, Bash
  model: sonnet
  portability: pipeline
  source-format: claude-code-skill
  source-path: .claude/skills/ue-gasp-asset-migration/SKILL.md
---

> **DSH invocation:** `/ue-gasp-asset-migration [GASP migration question]`

# GASP 资产迁移：依赖闭包与验收

`ue-gasp-rebuild` 讲**从零手搭**一套 Motion Matching locomotion。本篇讲另一件事：
**Epic 的 Game Animation Sample 已经有一套跑通的了，怎么把它完整搬进你的工程，并证明搬全了。**

两者的失败模式完全不同。手搭的失败是"顺序错了导致归因失效"；迁移的失败是
**"少了 3 个包，编辑器照样打得开，MM 就是选不出片段"**——不报错，只是不对。

## Activation / 何时用

- **Mandatory** —— 动手复制任何 GASP 资产之前（复制完再发现漏了，回滚成本远高于先算闭包）
- Trigger —— 迁移后资产上有红叉、引用丢失、AnimBP 编译不过、MM 不选片段
- Trigger —— 只想要动画栈，不想要 demo 关卡 / MetaHuman / Paragon / 障碍跑道美术
- Trigger —— 需要向别人证明"搬全了"，而不是"编辑器能打开"
- Trigger —— 拿到一个别人搬过的 GASP 工程，想清点它到底有什么

**不适用**：从零写自己的 MM 数据层（→ `ue-gasp-rebuild`）；已经搬好了在调手感（→
`ue-gasp-animgraph-warping` / `ue-gasp-motion-matching-data`）；普通单个资产迁移
（编辑器自带 Migrate 就够，不必上闭包脚本）。

---

## 1. 先定 profile —— 5.8 有两套，别拿 5.4 的名字去找

2024 Unreal Fest 那场talk 和早期文档描述的是 **UE 5.4 的 capsule/CMC 版本**，
里面的名字是 `ABP_SandboxCharacter` / `CBP_Sandbox_Character`。
**5.8 的 sample 里没有这两个资产。** 它有两条并存的 profile：

| 关注点 | UE 5.8 Mover profile | CMC 兼容 profile |
|---|---|---|
| 角色 | `/Game/Blueprints/SandboxCharacter_Mover` | `/Game/Blueprints/SandboxCharacter_CMC` |
| AnimBP | `/Game/Blueprints/SandboxCharacter_Mover_ABP` | `/Game/Blueprints/SandboxCharacter_CMC_ABP` |
| 移动 | Mover + NetworkPrediction + ChaosMover | CharacterMovementComponent |
| 选库 Chooser | `CHT_PoseSearchDatabases_Mover`（被选中处） | CMC / 默认 chooser 路径 |

**后果**：照 5.4 教程去找资产会一路 not found，然后很容易走上"那我新建一个同名的吧"
——于是你得到一个空的普通 Blueprint 冒充 AnimBP，后面每一步都建立在这个谎上。
**先 detect 目标工程的引擎版本，再选 profile；不要为了像老教程而重命名资产。**

三个入口资产（闭包的种子，两个 profile 只差第一个）：

```
/Game/Blueprints/SandboxCharacter_{Mover|CMC}_ABP          ← 选定的 AnimBP
/Game/Characters/UEFN_Mannequin/Meshes/SKM_UEFN_Mannequin  ← 骨骼网格
/Game/Characters/UEFN_Mannequin/Rigs/ABP_UEFN_Mannequin_PostProcess  ← 后处理 ABP
```

> 注意 `SKM_`（SkeletalMesh）是**入口**，闭包解析出的目标骨架是 `SK_UEFN_Mannequin`。
> 两个名字差一个字母，指的是不同资产——报错里看到哪个要分清。

---

## 2. 依赖闭包才是迁移单位，不是文件夹清单

**规则**：用 Asset Registry 从入口资产求依赖闭包，把闭包整体搬走。
**永远不要为了消掉缺失引用而"干脆整个 Content 都拷过去"，也不要手写文件夹白名单。**

**违反后果**：手挑必漏，且漏得没有规律。下面是一次真实审计的闭包构成
（Mover profile，5.8.1，1790 个包）——按目录分布：

| 目录 | 包数 | 手挑时会不会想到 |
|---|---|---|
| `/Game/Characters/UEFN_Mannequin` | 1463 | ✅ 会 |
| `/Game/Audio/Foley` | **272** | ❌ **基本想不到** |
| `/Game/Blueprints/Data` | 22 | ⚠️ 一半人会 |
| `/Game/Blueprints/AnimNotifies` | 17 | ⚠️ 一半人会 |
| `/Game/Audio/Mix`、`AnimModifiers`、`Cameras`、`ControlRigs`、`Misc` 等 | 11 | ❌ 想不到 |

三条反直觉、且每条都能单独让迁移静默失败的事实：

1. **音频占了闭包的 15%。** AnimNotify 引用 Foley 事件 → MetaSound → SoundWave。
   漏掉不报错，只是脚步声没了；但更糟的是 `DABP_FoleyAudioBank_C` 这类 **Blueprint 生成类**
   也在闭包里，缺了会让 AnimBP 编译警告变成加载期报错。
2. **Mover profile 的闭包里含 `SandboxCharacter_CMC_ABP`。** 两条 profile 不是干净可分的
   ——共享的数据结构/接口把它拉了进来。**想"只搬 Mover 那一半"就会漏引用。**
   按闭包搬，让 registry 决定边界，不要按直觉裁。
3. **editor-only 依赖必须一起带。** AnimModifier、CurveCompressionSettings、
   Normalization Set 这类只在编辑器用的东西，运行时不需要，但**重建/重烘焙时需要**。
   先全带，等目标工程编译通过、运行时审计证明没用到，再剪。

闭包的四个开关都要开——少开一个就是一类静默缺失：

```python
options = unreal.AssetRegistryDependencyOptions()
options.include_hard_package_references = True   # 直接引用
options.include_soft_package_references = True   # Chooser / 软引用选库 ← 漏了 MM 选不出库
options.include_game_package_references = True   # /Game 域
options.include_editor_only_package_references = True  # AnimModifier / 压缩设置
```

完整清点表（类别计数、AnimBP 图清单）见 [references/ue58-gasp-inventory.md](references/ue58-gasp-inventory.md)。
**那张表的用法是"我搬完了对一下数"**，不是照着它手抄。

---

## 3. 包路径不能顺手改名

搬过去以后保持原样的 `/Game/Blueprints/...`、`/Game/Characters/UEFN_Mannequin/...`。

**为什么**：编译后的 Blueprint 与资产里嵌的是**包名**，不是相对路径。
把它们塞进 `/Game/GASP/...` 求整洁，等于在还没有干净基线的时候同时引入两类失败
（迁移漏包 vs 重定向错误），之后任何一个红叉你都分不清是哪类造成的。

**顺序**：先按原路径搬通、编译过、验收过 → 再作为**独立一步**做 redirect/fix-up。

---

## 4. 三条路径

### 4a. 新建 animation-only 工程（有脚本，最省事）

目标目录必须**不存在、为空、或只含上次中断留下的 `.gasp-build`**。
（下面的 `<SKILL>` = 本 skill 自己的目录，即包含这份 `SKILL.md` 的那个文件夹。）

```powershell
& "<SKILL>\scripts\New-GASPAnimationProject.ps1" `
    -SourceProject "<SOURCE_SAMPLE>\GameAnimationSample.uproject" `
    -TargetDirectory "<PARENT>\MyGASPProject" `
    -MovementProfile Mover
```

脚本做的事，按顺序：校验源工程/引擎/目标安全边界 → 在源工程跑闭包审计 →
拷贝闭包**及每个包的 sidecar 文件**（`.uexp` / `.ubulk` 等，漏了等于资产半残）→
写最小 `.uproject` 与配置 → 装编辑器-only 的 `GASPAgentBridge` → 在**生成的目标工程里**写 agent 层
（`AGENTS.md` / `.agents/ue-project-context.md` / `.codex/config.toml`）→ 跑验收闸门。
**源 sample 全程只读。**

`-EngineRoot` 可以不传：脚本按 `<ENGINE>` 解析阶梯自己找
（显式参数 → `UE_SOURCE_PATH` → 工程 pin 文件 → `.uproject` 的 `EngineAssociation` → 报错并列出都试过什么），
每一级都验 `Engine/Build/Build.version`，**验不过的路径不带进后续命令**。

> **`EngineAssociation` 那一级要探两个地方。** GUID 形式（源码构建）查
> `HKCU\Software\Epic Games\Unreal Engine\Builds` 即可；**版本号形式（Launcher 安装）
> 不能只查 `HKLM\SOFTWARE\EpicGames\Unreal Engine\<ver>`** —— 实测该键经常只剩一条
> 陈旧的 `4.0`，真正的安装记录在
> `%PROGRAMDATA%\Epic\UnrealEngineLauncher\LauncherInstalled.dat`。
> 匹配时**必须比对 `AppName -eq "UE_<ver>"`**：同一份清单里还有 `QuixelBridge_5.8`、
> `FabPlugin_5.8` 这类插件条目，它们的 `InstallLocation` 指向**别的目录**，
> 模糊匹配会把引擎根解析到一个装着插件的空壳目录上。

### 4b. 迁进**已有**工程（不要再生成一个 .uproject）

```
1. 只生成 manifest：设 GASP_MANIFEST_OUTPUT / GASP_PROFILE，用源工程跑 unreal_gasp_audit.py
2. 拿 manifest 的包路径去比对目标工程已有资产 → 列出同名碰撞
3. 目标工程先进版本控制或备份
4. 关掉目标编辑器，再用 Epic Migrate 或直接拷包
5. 按 manifest / profile 启用所需插件
6. 开目标工程 → 修 redirector/引用 → 编译 AnimBP → 跑验收
```

**绝不在没有显式合并决定的情况下覆盖同名资产。** 同名不同源是迁移里最贵的一类事故：
它编译得过，只是行为变了。

### 4c. 手工重建（不搬编译好的 AnimBP，而是重建概念）

按这个顺序建、每步验完再下一步——顺序错了后面所有归因都失效：

```
1. Skeleton / SkeletalMesh / IK Rig / curve 契约
2. PoseSearch Schema（trajectory + bone 通道）
3. PoseSearch Database（按 state/intent 分组）+ Normalization Set
4. Chooser 输入输出 + 选库表
5. AnimBP 缓存属性访问、状态派生、轨迹生成
6. Motion Matching 节点的 update / post-selection + Pose History
7. Warping / OffsetRootBone / lean / aim / slot / foot placement
8. 角色与移动系统接入 + PIE
```

每一步的**原理与验证点**在 `ue-gasp-rebuild` 的阶段 A–G，本篇不重复。

---

## 5. 验收：三道闸门，缺一不可

```powershell
& "<SKILL>\scripts\Test-GASPProject.ps1" `
    -Project "<PROJECT>\<UPROJECT>" -MovementProfile Mover
```

| 闸门 | 查什么 | 能证明 |
|---|---|---|
| **自动**（headless commandlet） | 入口资产在、闭包无缺包、AnimSequence/PSD/Schema 计数非零、AnimBP **加载并编译**通过 | 搬全了、能编译 |
| **MCP**（可选） | `initialize` → `list_toolsets` → `describe_toolset` → `call_tool(validate_core)` | 结论是从**编辑器进程**里出来的，不只是本地 import |
| **PIE 矩阵**（人眼） | 起步/急停/pivot/转身、脚放置、蒙太奇遮罩、根骨漂移、warp 对位 | 手感对 |

**commandlet PASS 是必要不充分。** 脚滑、pose pop、capsule 漂移、上半身攻击污染下半身、
warp 目标失效——这些全部通过自动闸门，只有 PIE 能看见。
完整验收标准与 PIE 矩阵见 [references/validation-gates.md](references/validation-gates.md)。

---

## 6. 能力边界：MCP **建不出** AnimBlueprint

UE 5.8 官方 MCP 的通用 Blueprint 创建工具，产出的是**普通 Blueprint（指定父类）**。
它不配置 AnimBlueprint factory、不设 target skeleton、不建 AnimGraph。

**后果**：如果按"让 MCP 建一个 AnimBP"去做，你会得到一个类型不对的资产，
后续每个 `inspect_anim_blueprint` / `compile` 都在这个错误前提上报奇怪的错。

**正确做法**：迁移一份已验证的 AnimBP 模板过来，再用 MCP **inspect / adapt** 它
（`BlueprintTools.list_graphs` / `find_nodes` / 逐节点 API 都可用）。
这条边界与 `ue-toolset-authoring` §2 的"AnimGraph 可达但 DSL 不覆盖"是同一件事的两面：
**读与改可达，从零建不可达。**

### GASPAgentBridge —— `ue-toolset-authoring` §3b 的一个跑通实例

`assets/GASPAgentBridge/` 是一个 **editor-only、纯 Python、无 C++ 模块**的 Toolset Registry
插件，5 个工具已在真实 MCP 会话里逐个调通：

| 工具 | 作用 |
|---|---|
| `project_report` | 引擎/工程/GASP 资产计数摘要 |
| `dependency_closure(entry_assets, include_editor_only)` | 从编辑器里直接求闭包 |
| `validate_core(profile)` | profile 入口资产 + 计数校验，返回 PASS/FAIL |
| `inspect_anim_blueprint(asset_path)` | 类型/骨架/图清单/编译状态 |
| `validate_attack_assets(montages, skeleton, slot)` | 蒙太奇类型、骨架一致、slot 存在 |

调用一律**串行**——Unreal 把 MCP 工具排到编辑器游戏线程上执行，重叠调用不安全。

---

## Verification Checklist / 核对清单

- [ ] 先 detect 了目标引擎版本，再选 Mover/CMC profile，**没有**沿用 5.4 的资产名
- [ ] 迁移单位是 Asset Registry 闭包，不是手写文件夹清单
- [ ] 闭包四个 `include_*` 开关全开（尤其 soft 与 editor-only）
- [ ] 拷贝时带上了每个包的 sidecar 文件，不只是 `.uasset`
- [ ] `/Game/...` 包路径保持原样，重命名/重定向作为独立的后续一步
- [ ] 已有工程迁入前列过同名碰撞清单，没有静默覆盖
- [ ] 自动闸门 PASS：无缺包、AnimBP **加载且编译**通过、计数非零
- [ ] 清楚 commandlet PASS ≠ 手感对，PIE 矩阵单独跑过
- [ ] 没有试图用 MCP 的通用 Blueprint 工具去"创建"AnimBlueprint
- [ ] MCP 调用是串行的
- [ ] 源 sample 全程只读，没有就地改过它的资产

## Related / 相关

- `ue-gasp-rebuild` —— 从零手搭的阶段顺序（本篇 §4c 的展开）
- `ue-gasp-motion-matching-data` —— 搬过来之后 Schema / 数据库 / Chooser 怎么调
- `ue-gasp-animgraph-warping` —— AnimGraph 节点顺序、warping 数学、症状→根因表
- `ue-gasp-data-contracts` / `ue-gasp-mover-pipeline` —— 接到自己 pawn 上时的契约
- `ue-toolset-authoring` —— 自定义 MCP 工具的两条注册路径（§6 的 bridge 是其实例）
- `ue5-mcp` —— MCP 通用陷阱、调用约定、崩溃模式
- `ue-uasset-forensics` —— 不开编辑器、离线从 `.uasset` 里挖结构
- `learn-engine-api` —— 任何引擎 API 断言落地前先对本机源码核实
