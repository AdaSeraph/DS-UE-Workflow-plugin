# 验收闸门 / Validation Gates

三道闸门，**串行，不可互相替代**。前两道证明"搬全了、能编译"，第三道证明"手感对"。

---

## 闸门 1 — 自动（headless commandlet）

```powershell
& "<SKILL>\scripts\Test-GASPProject.ps1" `
    -Project "<PROJECT>\<UPROJECT>" `
    -MovementProfile Mover
```

`-EngineRoot` 可省略（按 `<ENGINE>` 阶梯自动解析）。报告默认写到
`<PROJECT>\Saved\GASPAgent\validation.json`，`status != PASS` 时脚本抛错。

报告必须显示：

- 引擎 major/minor 与所选 profile 相容（Mover 需要 5.8+）
- 选定 AnimBP、UEFN 网格、后处理 AnimBP **都存在**
- PoseSearch 数据库 / schema / AnimSequence 计数**非零**
- 选定 AnimBP **加载成功且编译通过**（`anim_blueprint_status` 为 `BS_UP_TO_DATE`）
- 依赖闭包里**没有缺失的 `/Game` 包**
- `GASPAgentBridge` 插件加载 + Unreal Python 执行成功（装了 bridge 时）

**为什么"能打开编辑器"不够**：缺包不会阻止编辑器启动。AnimBP 会带着未解析引用加载，
MM 在运行时静默选不出片段。**必须显式跑闭包检查 + 编译**，才能把这类失败提前到迁移当天。

### 陷阱：**editor 的退出码不是契约，JSON 报告才是**

实测 2026-08-25：审计脚本已 `Python script executed successfully` 并写出完整 manifest，
editor 随后在关闭阶段报

```
LogHttpListener: Error: HttpListener unable to bind to 127.0.0.1:8000
```

——因为另一个 UE 编辑器进程占着 8000——**进程退出码变成 1**。
一份完全正确的审计因此会被"exit code != 0 就 throw"的写法整个丢掉。

两层防护，两层都要：

1. **每次调用都传 `-ModelContextProtocolPort=<空闲端口>`**（脚本用
   `Get-FreeTcpPort` 现取），别去抢用户开着的编辑器的 8000。
2. 即便如此，**判定依据是产物**：没有 manifest / 报告 → 硬失败；
   有产物但退出码非 0 → `Write-Warning` 记下退出码，然后按产物内容判。
   本 skill 的两个 PowerShell 脚本都是这个形状。

### 一次真实通过的基线（同一台机器，5.8.1）

```
Dependency packages copied : 1790     Missing entry assets     : 0
Copied primary package files: 1790    Missing dependency pkgs  : 0
AnimSequence               : 1256     PoseSearchDatabase       : 148
PoseSearchSchema           : 24       PoseSearchNormalizationSet: 4
ChooserTable               : 7        AnimBP compile           : True / BS_UP_TO_DATE
```

---

## 闸门 2 — MCP（可选但推荐）

在**未占用的本地端口**上启动目标编辑器的 Unreal MCP，然后**串行**执行：

```
initialize                       → 协商协议版本
tools/list                       → 开了 tool search 时只返回 3 个 meta 工具，这是正常的
list_toolsets                    → 应看到 GASPProjectTools + Epic 自带 toolset
describe_toolset(GASPProjectTools)
call_tool(validate_core, profile=Mover)
```

**要点**：

- 结论必须**经 MCP server 返回**，不能只靠本地 `import gasp_agent_bridge` 成功就算过
  ——后者只证明文件在，不证明编辑器把它注册进了 toolset registry。
- **换一个空闲端口**，不要抢用户已经开着的编辑器的 8000；跑完把这个隐藏进程停掉。
- Python toolset 改过之后用 `ModelContextProtocol.RefreshTools`；
  新增**反射 C++ 工具**必须重启编辑器。
- 一次一个调用。Unreal 把工具排到编辑器游戏线程，重叠调用不安全。

一个健康的反例（说明闸门确实在工作）：拿一个不存在的蒙太奇路径去调
`validate_attack_assets`，应当返回 `FAIL: not an AnimMontage` 而不是抛异常或返回 PASS。

---

## 闸门 3 — PIE 矩阵（人眼，不可省）

**在 30 / 60 / 120 FPS 下各跑一遍**（能跑到的话）。帧率相关的 bug 只在这里现形。

### 基础 locomotion

- idle → walk / run / sprint 起步
- 稳态循环、速度切换
- 急停、45° / 90° / 135° / 180° pivot、原地转身
- strafe ↔ orient-to-movement 切换、aim offset
- 蹲伏进出
- 跳跃、顶点、轻/重落地
- traversal 进入 / warp / 退出（若包含）
- 不平地面上的 foot placement

### 一次性动作（有攻击/蒙太奇时）

- 每个攻击分别从 **idle / 前进 / 横移 / 刚 pivot 完**四种状态触发
- 蒙太奇被打断、combo 分支、回到 locomotion
- 根运动攻击对**近 / 远 / 斜角**目标
- overlay 装备/收起、瞄准极限角

### 拒收条件（出现任一条就是没过）

| 症状 | 通常根因 | 查哪 |
|---|---|---|
| 脚滑 | StrideWarping / 速度不一致 | `ue-gasp-animgraph-warping` |
| 根骨或 capsule 持续漂移 | OffsetRootBone 与蒙太奇抢控制权 | `ue-gasp-animgraph-warping` |
| 上半身攻击带歪了下半身 | Layered Blend Per Bone 根骨选错 / slot group 冲突 | `ue-gasp-overlay-layering` |
| 蒙太奇退出时 pose 跳变 | Pose History 失效、未走惯性化 | `ue-gasp-animgraph-warping` |
| warp 目标失效 | 目标在 warp 窗口之前没设好 | `ue-gasp-rebuild` §G |
| notify 丢失 | 重定向/导入时没保留 | 资产检查表 |
| MM 反复选到不合适的片段 | Schema 特征 / 数据库切分 / Chooser 行 | `ue-gasp-motion-matching-data` |

---

## 性能观察（不是闸门，但同一趟做掉）

用 Pose Search / Motion Matching 的调试视图 + Rewind Debugger 记录：
选中的数据库、代价拆解、查询轨迹、混合时长、数据库 LOD。

**在目标配置上测**。sample 完整工程的编辑器开销**不能**当作出货基线——
它带着 148 个数据库和全部 demo 内容，你的工程通常不会。

---

## 边界声明 / Scope note

一个纯动画重建的目标工程**没有关卡也没有角色控制器**，因此 PIE 的移动与攻击验收
在它内部不成立。闸门 3 属于**最终宿主工程**：动画栈接上那边的 gameplay 与移动实现之后再跑。
把这件事写清楚，比让闸门 3 显示"N/A 通过"要诚实。
