# 动画架构方法论 — 从「需求 + 任意资产包」到可运行的角色动画系统

## AnimLoco Studio execution contract

The Studio implementation is exposed through the `AnimLoco` plugin and the `/anim-architect` skill. Use the `locomotion` mode to build GASP, ALS, or ALS-GASP from raw skeleton, mesh, sequence, and prop inputs. Use `combat-combo` after locomotion is accepted to add `FullBodyCombatSlot` and `UpperBodyCombatSlot`, Montage notify windows, combo data, and `BPC_CombatComboManager`.

The MCP deployment command is `bash <STUDIO>/tools/mcp/setup-mcp.sh animloco --project <UPROJECT> --port 8017 --copy` or `--junction`. Generated packages stay under `/Game/_AnimBuild/`. The `anim-blueprint-architect` agent owns graph construction and hands gameplay authority to gameplay/GAS and replication owners.

The locomotion build order is skeleton profile, asset roles, movement authority, selection data, AnimGraph, layering/traversal, character and map, then compile and PIE evidence. Combat slots are inserted after root-offset handling and before foot/leg IK. PoseHistory remains active through GASP combat interruption and return to Motion Matching. Full-body and upper-body slots use distinct groups.

The validation gate records compile, native graph node audit, traversal context fields, and PIE results. Missing editor telemetry is `UNTESTED`, and a custom `AnimGraphNode_AnimBuildLayering` node fails the native-layering check. Detailed inputs and result states are in `<STUDIO>/skills/anim-architect/CONTRACT.md`.

> **这是什么.** 两轮蒸馏（headless 导出 + 官方 MCP 实时读图，582 个蓝图、3942 个图，UE 5.8.4，
> [`anim-distill-merge.md`](anim-distill-merge.md) §7）读的是 ALS V1–V4、ALS-Community、ALS-Refactored、
> GASP、GASPALS、GASP-ALS-R、GASP-Refactored、Parkour。本文把它们**共同的骨架**抽出来：
> ALS、GASP、ALS-GASP 不是三套独立系统，而是同一组层、每层选不同实现的三种组合。
> 换成别的需求（四足动物、机甲、以战斗为主的角色）也走同一套流程，只是每层的选择不同。
>
> **验收标准.** 给一个资产包（任意骨架：人、动物、机械；动画含移动、跳跃、翻滚、滑铲、战斗等）
> → 产出清单 → 选定每层实现 → 分阶段搭建 → 每阶段可自动检查 → 最后在 PIE 里跑、留截图。
> 工具：[`<STUDIO>/tools/anim-build/`](../../../tools/anim-build/README.md)。
>
> 机制为什么这样设计见 [`gasp/principles.md`](gasp/principles.md)；本文只讲**怎么拆、怎么选、怎么验**。

---

## 1. 七层模型

所有被读过的工程都能拆成这七层。层与层之间只通过**明确的数据契约**通信（第 4 列），
这正是能换掉某一层而不动其他层的前提。

| 层 | 回答的问题 | 来源工程里的实例 | 对下一层的契约 |
|---|---|---|---|
| **L0 骨架画像** | 这副骨架有哪些「功能链」？ | ALS/GASP 写死人形骨骼名（`pelvis`、`thigh_l`、`clavicle_r`…）；GASP Locomotor 只要 `PelvisBone`、`SpineBone`、`HeadBone` 和 N 只脚的 `AnkleBone` | 链表：root、pelvis、spine[]、head、limb[i]{side, role, bones[], end} |
| **L1 资产角色** | 每个动画是干什么的？缺什么？ | GASP 用 PoseSearch 数据库按用途分组（Idle / Starts / Loops / Stops / Pivots / Jumps…）；ALS 用 BlendSpace + 状态机节点名分组 | 清单：anim → {capability, role, direction, gait, stance, loop, root_motion} + 缺口表 |
| **L2 仿真（位移所有权）** | 谁拥有位移？角色处于什么状态？ | CMC（ALS、GASP CMC 角色）；Mover（GASP Mover 角色，5.8）；根运动蒙太奇（翻越、攀爬）；Locomotor 程序化（Walker） | 状态向量：Gait、Stance、RotationMode、MovementMode、MovementState、Direction + 速度/加速度/轨迹 |
| **L3 选择（选哪段姿势）** | 当前状态下播什么？ | ALS：状态机 + BlendSpace；GASP：Chooser → Motion Matching（PoseSearch）；GASP 实验状态机；Walker：无动画，Control Rig 生成 | 一个 locomotion 姿势（含 Phase 等曲线） |
| **L4 姿势后处理** | 怎么修正、怎么叠加？ | Orientation/Stride Warping、Offset Root、Foot Placement、Lean、AimOffset、ALS 分层（Overlay）、Hand IK | 最终姿势；顺序决定什么进入 Pose History（§3.2） |
| **L5 动作** | 打断 locomotion 的一次性动作 | 翻越/攀爬（GASP Traversal：Chooser 选蒙太奇 + Motion Warping）；ALS Mantle、Roll、GetUp、Ragdoll；GASP Slide（Mover 模式） | Slot / Montage / 移动模式切换；何时允许被打断 |
| **L6 验证** | 每层怎么证明是对的？ | 本仓库：headless 导出 diff、MCP 读图、`/als-reconstruct verify`、PIE 截图 | 每阶段一个 DONE / PARTLY DONE / NOT DONE 结论 + 证据文件 |

**三种已知组合**（L0 都是人形；不同点在 L2–L5）：

| 架构 | L2 | L3 | L4 | L5 |
|---|---|---|---|---|
| **ALS**（V4 / Community / Refactored） | CMC，ALS 自己的 Gait / Stance / RotationMode / MovementState | 状态机 + BlendSpace + 循环/起停/转身节点 | 6 部位分层（曲线控制）、Foot IK、AimOffset、Lean | Mantle、Roll、GetUp、Ragdoll |
| **GASP** | CMC 或 Mover | Chooser → Motion Matching（或实验状态机） | Warping、Offset Root、Foot Placement（Control Rig）、Lean、AimOffset；Pose History 最后 | Traversal（翻越/攀爬/跳下）、Slide（Mover）、Ragdoll |
| **ALS-GASP**（GASPALS / GASP-ALS-R） | 同 GASP（GASP-ALS-R 用 GameplayTag 状态机） | 同 GASP | GASP 的修正 + ALS 分层，做成 Linked Anim Graph / Linked Layer | 同 GASP |

---

## 2. 每层怎么选（判据）

### L2 位移所有权

```
需要多人网络预测 / 回滚                      → Mover
单机，或已有 CMC 代码                        → CMC
动作必须精确落点（翻越、攀爬、处决）          → 该动作期间交给根运动 + Motion Warping，结束后还给 L2
没有可用的移动动画（机械、多足、程序化生物）  → 仿真照常（CMC/Mover），腿由 L3 的 Locomotor 生成
```

状态向量用哪些字段，按需求取子集：ALS 与 GASP 的枚举本质相同（[`gasp/als-gasp-mapping.md`](gasp/als-gasp-mapping.md) §1）。
四足动物通常没有 RotationMode=Aiming，但需要 Gait 的更多档（walk / trot / canter / gallop）。

### L3 选择

| 条件 | 选择 |
|---|---|
| 有动捕级别的大量移动数据（每个 gait 有起步、循环、急停、转向），要手感 | Motion Matching |
| 动画少（每个 gait 一两段循环 + 少量起停），或风格化手 K | 状态机 + BlendSpace（ALS 式） |
| 没有移动动画，或腿数 ≠ 2 且数据不全 | Locomotor 程序化步态（5.8 Experimental `RigUnit_Locomotor`：N 只脚分组 `FootSet` + 相位偏移，pelvis / spine / head 跟随） |
| 混合：主体 MM，局部状态机（如 GASP 实验状态机） | Chooser 先分，再分别走 MM / 状态机 |

**MM 的数据门槛**是硬条件，不是调参问题：覆盖不足时 MM 只能拿最近的片段硬凑，表现为方向错、僵硬
（[`ue-gasp-rebuild`](../../../.claude/skills/ue-gasp-rebuild/SKILL.md) §0）。L1 的缺口表直接决定 L3 能不能选 MM。

### L4 后处理

| 修正 | 需要的 L0 链 | 人形以外 |
|---|---|---|
| Stride Warping | 每条腿：thigh、IK foot、FK foot；pelvis | 四足：4 条腿各一组定义，节点原生支持 N 条 |
| Orientation Warping | spine 链 | 有 spine 即可 |
| Foot Placement / Locomotor 落脚 | 每条腿的末端（脚掌/蹄） | 原生 N 条 |
| 分层（Overlay） | 按部位分骨骼分支：legs、pelvis、spine、head、每只手臂 | 部位改成「每条链」：四足可分前腿 / 后腿 / 颈头 / 尾 |
| Hand IK | 双手 + 武器骨 | 无武器则不需要 |
| AimOffset | spine + head | 动物可只做 head look-at（Locomotor `HeadSettings`） |

### L5 动作 — 能力目录

| 能力 | 典型实现（证据） | 需要的资产角色 | 主要风险 |
|---|---|---|---|
| 跳跃 / 落地 | GASP：MM 数据库里的 Jump / Fall / Land 片段，按 `JustLanded_*` 选；ALS：InAir 状态 + Land 叠加 | 起跳、上升循环、下落循环、轻落地、重落地 | GASP 的 `JustLanded_Heavy` 与 `_Light` 条件相同，重落地阈值未用（[`gasp/blueprint-logic-5.8.md`](gasp/blueprint-logic-5.8.md)） |
| 翻滚 | ALS-Refactored：落地时竖直速度 ≤ −`RollingOnLandSpeedThreshold` 且 `bStartRollingOnLand`（默认开）→ Roll 蒙太奇（`AlsCharacter.cpp:517`），也可主动触发；GASP：Roll 只出现在落地片段与 Foley 通知（`BP_AnimNotify_FoleyEvent_Roll`） | 翻滚（带根运动） | 根运动与 L2 的速度要交接 |
| 滑铲 | GASP 5.8：Mover 移动模式 `BP_MovementMode_Slide`（继承 `SmoothWalkingMode`），进入条件「水平速度 > 380 且带 `Mover.Stance.IsCrouching` 标签」，速度随坡度映射，有初始加速段 | 进入、循环、退出 | 只在 Mover 角色里有；CMC 需自写 |
| 翻越 / 攀爬 | GASP Traversal：射线检测障碍 → Chooser 选蒙太奇 → Motion Warping 对齐 | 各高度的翻越 / 攀上 / 跳下 | warp 点名字必须与蒙太奇里的一致 |
| 战斗 | **已读工程里没有。** 归到本仓库的 `/ue-gameplay-abilities`、`/ue-action-system`：GAS 能力播蒙太奇，上半身用 L4 分层叠加，下半身保持 locomotion | 攻击、受击、闪避、格挡、处决 | 上半身动作必须把 legs / pelvis 权重设 0，否则污染 Pose History |
| 布娃娃 / 起身 | GASP：Mover 模式 `BP_MovementMode_Ragdoll`；ALS：Ragdolling 动画实例 + GetUp 蒙太奇 | 起身（正 / 反） | 需要物理资产 |

---

## 3. 跨工程验证过的规则（不随架构变）

### 3.1 先确定位移所有权，再做别的

代码驱动位移 ⇒ 脚滑是默认行为，L4 的 Warping / Foot Placement 是必需品，不是锦上添花
（[`gasp/principles.md`](gasp/principles.md) Part 1）。

### 3.2 Pose History 放在哪，决定 MM 学到什么

四个 GASP 系工程放法各不相同（[`gasp/community-ports.md`](gasp/community-ports.md) §7.1）：
GASP 放最后（含所有修正）；GASPALS 在 Overlay 与 Hand IK 之后；GASP-ALS-R 在最顶层（含 Ragdoll）；
GASP-Refactored 在 Traversal Slot 之下（翻越蒙太奇不进历史）。规则：**要让 MM 认为「角色真的在这么动」的东西放在它前面，一次性的动作和纯表现的叠加放在它后面。**

### 3.3 分层曲线默认要「不碰腿」

GASPALS 的分层曲线默认值全是 1，每个上半身 Overlay 都必须把 `Layering_Legs` / `Layering_Pelvis` 改成 0
（[`gasp/gaspals-overlay-5.8.md`](gasp/gaspals-overlay-5.8.md) §3）。新建的方法里默认值应反过来：下半身默认 0。

### 3.4 数据契约用枚举的显示名，不用内部名

GASP 的 UserDefinedEnum 内部名与显示顺序不一致（`NewEnumerator4` = OnGround）。生成代码与数据时只认显示名。

### 3.5 数值从资产读，不从文档抄

同一工程里 CMC 角色和 Mover 角色速度不同（跑步 500/350/300 对 375）。目标值是 L2 的配置，要从**用户的资产**里测（根运动速度），再定 L2 的速度，否则 Stride Warping 会一直在修。

---

## 4. 流程（每次接到新需求都这么走）

| 阶段 | 输入 | 输出 | 检查 |
|---|---|---|---|
| **A 接收** | 资产包路径 + 一句话需求（「四足狼，要奔跑、扑咬、闪避」） | `intake.json`：骨架、每个动画的时长 / 根运动轨迹 / 曲线 / 通知 | 每个资产都被读到，读失败的列出 |
| **B 画像** | `intake.json` | L0 链表 + L1 角色清单 + 缺口表 | 画像结果人可读；未识别的骨骼和动画单独列出 |
| **C 选型** | 画像 + 需求 | 每层的选择 + 理由（按 §2 判据），写成一页决策表 | **用户确认后才进入 D** |
| **D 搭建** | 决策表 | 按层自底向上：L2 → L3 → L4 → L5 | 每层一个可自动跑的检查（编译、读图对比、数据库构建、PIE 冒烟） |
| **E 验收** | 完整工程 | PIE 截图 + 每个能力一段录像/截图 + 阶段结论 | 缺口表里的每一项要么补上，要么写明降级方案 |

阶段 D 的每一层都对照「来源工程里怎么接的」——本仓库的蒸馏文档就是这份对照表。

---

## 5. 这套方法本身（换一个领域也能用）

蒸馏过程用到的做法与动画无关，换到别的系统（库存、AI、技能）也一样：

1. **读运行中的实物，不读描述.** 资产在编辑器里怎么接的，以 MCP 读图 / 导出为准；README 和教程只作线索。
2. **三路互证.** 同一事实至少两种来源：图 DSL、BlueprintDumpTool 导出、CDO 默认值；任何一路都有盲区（[`<STUDIO>/tools/anim-dump/mcp-live/README.md`](../../../tools/anim-dump/mcp-live/README.md)）。
3. **只读.** 学习阶段不保存任何资产（`auto_save: false`，检查被写的包为 0）。
4. **按层拆，按契约连.** 先找出层与层之间传什么数据，再看每层有几种实现；实现可以换，契约要稳定。
5. **记来源、记缺口.** 每条结论带工程、提交和文件位置；没验证的单独列出（[`anim-distill-merge.md`](anim-distill-merge.md) §7）。
6. **验证要能失败.** 每个检查都先在故意改坏的输入上确认它会报错。

### 3.6 非人形：L0 画像直接就是 Locomotor 的参数

GASP 的 `IsolatedExamples/Locomotor`：`CR_Walker` 驱动 4 足机甲 `SKM_Mech`（经 MCP 读 RigVM 引脚，2026-11-04）：

| 引脚 | Epic 的值 | `<STUDIO>/tools/anim-build` 画像（只看几何）给出的 |
|---|---|---|
| PBIK `Root` / Locomotor `PelvisBone` | `base`（Locomotor 用构造期加的代理骨 `base_locomotor`） | pelvis = `base` |
| PBIK effectors / `FootSets[].Feet[].AnkleBone` | `foot_fr_01_l/r`、`foot_bk_01_l/r`（前脚用代理骨 `locomotor_foot_fr_01_*`） | 4 条腿的 end = 同样 4 根骨 |
| `FootSets` 分组 | 前一对、后一对，`PhaseOffset` 0 / **0.65** | 前一对、后一对，0 / 0.25（默认起点，需按步态调） |
| 其他 | `StepHeight` 100、`FootCollisionGlobalScale` 5、`BobOffset` 20、`LeadAmount` 5、PBIK `Iterations` 20 | — |

即：程序化步态这条路，L0 画像产出的就是 Rig 要填的骨骼；剩下的是步态参数，按体型调。
同一套画像在 UE5 Manny、UEFN Mannequin 上也给出正确的腿 / 手臂 / 脊柱 / 头（[`<STUDIO>/tools/anim-build/README.md`](../../../tools/anim-build/README.md)）。

### 3.7 资产角色：名字优先，运动兜底

GASP 1879 段 UEFN 动画上，只看运动（根、盆骨、脚、手的轨迹）给出的角色与名字一致 73%，能力一致 85%；
循环、急停、急转 100%，起步 74%，翻越 47%，滑铲 45%，攻击 8%。所以：名字可信时以名字为准；名字没有意义时，
locomotion 可以靠运动分出来，动作类（翻越、战斗）必须让用户在阶段 C 确认。
GASP 的移动数据大多不是循环而是**路径片段**（Box / Hourglass / Diamond / Spin… 893 段，循环只有 85 段），MM 的数据门槛要按「路径 + 起停 + 急转」算，不只按循环算。
Epic 的 ControlRigTools（MCP）能新建 Rig、加节点、接引脚、设默认值，所以这一步可以自动搭建。

**L1 必须对照 L2 检查资产设置，不只看名字和运动。** 位移归胶囊所有（L2）时，MM 只能用「根运动已开启」或
「原地」的片段：根轨迹在走、根运动却关着的片段，没有任何节点取走它的根位移，网格会走离胶囊，下一次选择再弹回。
GASP 的 12 段 `avoid_idle_move_0_6m/1_0m_*` 名字带 idle、根走 60 / 100 cm、根运动关闭，被归进 Idles，
停下后约 1/3 的运行里盆骨漂到 1 m 再回正。症状像缺 Offset Root Bone，实际是分类：记录根骨骼后看到网格不动、
盆骨贴着根，是根自己在走。规则：根净位移 > 0.15 × 身高、根运动关闭、非原地 → 排除并提示「开启根运动后可用」
（2026-11-05，修复后 L4j / L4k 斜坡、平地、横移 15 次全过）。

### 3.8 L5 动作接入：四条规则（跳跃、攻击，2026-11-05 PIE 验证）

1. **动作片段必须能把控制交还给下一层。** 蒙太奇结束时要回到移动，片段结尾就得站着（盆骨在脚上方、高度正常）。
   GASP 的 `ragdoll_tackle_*` 以倒地结束，淡出到走路时盆骨在 0.25 s 内转 ~175°。规则：战斗 / 翻滚片段结尾不站立
   → 标为终结动作（接布娃娃 / 倒地状态），不进「可回到移动」的动作池。成对交互（`_A` / `_V`）拆成攻击与受击。
2. **后处理需要的数据，所有经过它的姿势都要有。** 脚步放置读 contact 曲线时，动作片段也要有；缺的话在
   `/Game/_AnimBuild/` 下复制片段，按它自己的脚部运动补曲线（同 intake 的落地判据），蒙太奇用副本。否则淡入淡出时
   曲线混成 0，脚在错误时刻锁定再以 6–7 m/s 弹回。
3. **扭曲只作用在 MM 分支，Slot 在它之后。** 和 GASP 一样：方向扭曲 → Slot → 脚步放置 / Leg IK。扭曲放在 Slot 后会
   扭曲蒙太奇；用 Alpha 淡出它又会让它的平滑状态过期（Alpha 为 0 时节点不求值），淡回时一帧跳 30°。
4. **状态切换只在边沿打断搜索。** 起跳、落地两个时刻 `InterruptOnDatabaseChange`；保持期结束时不打断，
   `DoNotInterrupt` 本来就允许已离开数据库集的片段播完。

验收也按 GASP 自己的角色校准：空中 / 落地 0.5 s 内盆骨相对胶囊上限放宽到 3 × 盆骨高（GASP 峰值 2.4 ×）；蒙太奇期间
改为单帧跳变 > 0.08 × 盆骨高才算（GASP 最大 4 cm），姿势本身由「手相对盆骨贴合片段」检查；PIE 卡顿的空档不跨窗比较。
结果：攻击 4/4、跳跃 2/2、平地 / 横移 / 斜坡全过。

### 3.9 ALS-GASP：每一层取自哪一边（GASPALS / GASP-ALS-R / GASP-Refactored，2026-11-06）

ALS-GASP 不是第三套系统：L2–L3、L5 整层取 GASP，L4 里**修正**取 GASP、**表现分层**取 ALS。读过的三个混合工程在
这一点上一致，分歧只在「分层的权重从哪来」和「Pose History 放在哪」。

| 层 | 取自 | 内容 | 三个工程的证据 |
|---|---|---|---|
| L0 | 共用 | 人形链：legs、pelvis、spine、neck/head、arm L/R（clavicle→hand）、手指；ALS 另需 `ik_hand_*` / `weapon_*` 这类辅助骨 | GASPALS 用 UEFN 骨架；GASP-ALS-R 用 UE5 Manny |
| L1 | 两边 | GASP：MM 数据库（Idle / Start / Loop / Stop / Pivot / Jump / Land）；ALS：**Overlay 姿势**（每个持物 / 状态一组：站 / 蹲 × 静 / 走 / 跑 × Relaxed / Ready / Aim）+ **Base 姿势**（加性差的基准）+ 每个姿势上的 `Layering_*` 曲线 | GASPALS `ABP_OverlayPose_Base` 16 个姿势变量、`ABP_OverlayBase_*` 4 个基准姿势、`Create_LayeringCurves` 17 条曲线 |
| L2 | GASP | CMC（GASPALS）或 Mover（GASP-ALS-R `UGarCharacterMoverComponent`）；ALS 的 **RotationMode**（朝移动方向 / 朝视角 / 瞄准）在这里落成「胶囊朝向谁」 | GASP-ALS-R：步态 / 姿态 / 旋转模式都是 Mover Modifier 上的 GameplayTag |
| L3 | GASP | Chooser → Motion Matching；ALS 的状态机 + BlendSpace **整个被取代** | 三个工程都没有保留 ALS 的移动状态机 |
| L4 修正 | GASP | Orientation Warping、Offset Root、Foot Placement、Leg IK | 同 GASP |
| L4 表现 | ALS | 逐部位分层（Legs / Pelvis / Spine / Head / Arm L/R / Hand L/R），每部位三档：保持 locomotion、Overlay 覆盖、Overlay + locomotion 加性差；手臂再分网格空间 / 局部空间；Hand IK；AimOffset（脊柱分摊瞄准角） | GASPALS：Linked Graph `ABP_LayerBlending`，权重读姿势曲线；GASP-ALS-R / ALS-Refactored：C++ 状态 `*BlendAmount` 由曲线刷新 |
| L5 | GASP | 翻越（Traversal）、滑铲、布娃娃；ALS 的 Mantle / Roll 被 GASP Traversal / 根运动蒙太奇取代，GASP-ALS-R 做成 GAS 能力 | GASP-ALS-R `GarGameplayAbility_{Traversal,Rolling,Sliding,Ragdolling}` |

**分层算法**（三个工程同一个，[`gasp/gaspals-overlay-5.8.md`](gasp/gaspals-overlay-5.8.md) §3）：对每个部位 P，
`Overlay + Add_P × (Locomotion − Base)` 在网格空间求和，再 `lerp(Locomotion, ·, Layering_P)`；手臂另算一份局部空间结果，
按 `Layering_Arm_*_LS` 混合（1 = 手臂随躯干转，搬箱子；0 = 手臂朝向固定在网格空间，瞄准稳）；手指单独按 `Layering_Hand_*`
取 Overlay；最后 Hand IK 把副手拉回 Overlay 里它相对主手的位置（双手持枪）。检查点：Overlay = Base 且 `Add = 1` 时结果
**恒等于** locomotion，这是做对的判据。

**做成可复用工具时要换掉的三处**（ALS-GASP 原版都是为人形 + 手 K 曲线写死的）：

1. 部位来自 L0 画像的链，不来自骨骼名：每条腿并成 Legs，其余每条链一个部位，名字决定曲线名（`Layering_<部位>`）。
   四足、机甲照样能分层（尾巴、炮塔是自己的部位）。
2. 没有 `Layering_*` 曲线的包（几乎所有非 ALS 资产），从**姿势本身**推断：腿 / 盆骨恒 0（§3.3）；脊柱 / 头 W 1、Add 1
   （姿势中性时等于 locomotion）；手臂相对 Base 转动 > 15° 记为「持物」→ 覆盖；双手距离 < 0.2 × 身高 → 双手持握，
   副手开 Hand IK；持物手离胸口 < 0.2 × 身高 → 局部空间。推断结果写进 `/Game/_AnimBuild/` 下的姿势副本曲线，
   运行时所有 Overlay 都按曲线读（等于自动跑了一次 `Create_LayeringCurves`）。
3. Overlay 切换不靠每个 Overlay 一个 Linked Layer ABP，而是节点上的姿势资产 + 交叉淡入（GASPALS 用 Inertialization）。

**读作者的数据得到的两条修正**（GASPALS 12 个走路 Overlay 的手 K 曲线）：

- Legs / Pelvis **没有** `_Add` 曲线，它们的 Overlay 分支恒带 locomotion 加性差。GASPALS 每个 Overlay 都写
  `Layering_Pelvis = 1`；把缺失的 `_Add` 读成 0 会把盆骨冻在 Overlay 姿势上。
- 推断规则按「手相对胸口的位置」比按「手臂转了多少度」准：每只手臂 W 1；手下垂（低于胸口 0.22 × 身高、前后 0.1 内）
  Add 1 + 局部空间（保留摆臂）；手抬到胸口附近（不低于 0.06 × 身高）网格空间（瞄准稳）；更低则局部空间；手在身前
  0.08 × 身高以上才取 Overlay 的手指；两手都在身前且相距 < 0.27 × 身高才开副手 IK（反绑双手不开）。与作者曲线
  **93 %**（178 / 192，样本内）一致；差异集中在瞄准姿势的头 / 脊柱 `_Add`（作者取 0.25–0.5）。

L1 也要改：带 `Layering_*` 曲线的片段是 Overlay 姿势，不是 locomotion —— GASPALS 的 83 个姿势原被标成 idle / path，会混进 Idles 数据库。

**PIE 验收**（GASPALS UEFN 包，2026-11-06）：Rifle 走路时右臂保持 Overlay 0.0 cm、副手 IK 误差 0.0 cm，步态 / Chooser /
连续性与无 Overlay 时相同；切到 Torch 时手单帧最大 3.4 cm、下垂手臂摆幅 38 cm；瞄准 30° 时胸相对髋转 31°。每个判据
都在故意判错的录像上确认会 FAIL。

**对照参考角色**（GASPALS `CBP_SandboxCharacter`，Rifle，同路线，3 次）：未瞄准时它显示 Rifle Relax，右臂离 Overlay
5.2–5.4 cm、副手 IK 误差恒为 3.4 cm（它的 IK 目标不是 Overlay 里两手的距离，是一个固定偏差）。判据阈值据此定：手臂
0.10 × 盆骨高（9.3 cm），副手 IK 0.055 × 盆骨高（5.1 cm，参考值 × 1.5；原来的 0.04 只比参考值宽 0.3 cm）；拿同一录像
按 Rifle Ready / Aim 判都 FAIL。参考角色自身在这条路线上有 0–13 次盆骨跳变，那是 GASPALS 的，不改连续性阈值。
复现命令与设置参考角色 Overlay 的方法（类默认值、运行后恢复、不保存）见 [`<STUDIO>/tools/anim-build/README.md`](../../../tools/anim-build/README.md)。

- 战斗：近战攻击已接入并验证（蒙太奇 + Slot，原地与带根运动两类，2026-11-05）；输入 / GAS 能力、连招、受击方的
  对位播放（`_V` 对齐到攻击者）、闪避、格挡尚未做。
- 非人形 MM：已读工程里没有四足 MM 实例。程序化步态（机甲）与人形 MM（UEFN）均已由 `<STUDIO>/tools/anim-build` 从画像搭出并在 PIE 里通过（2026-11-04）。
- 运行时：GASP 分支与 ALS 分支（§7）都已在 PIE 里与参考角色走同一路线对比。ALS-GASP 分层已在 PIE 里验证，阈值按 GASPALS 原角色同路线校准（§3.9）；瞄准的参考对照、按状态切换的 Base 姿势、蹲姿 Overlay 与道具网格未做。
- ALS 分支：Crouch、Roll、Mantle、Ragdoll / GetUp（§7.8）、分层全算法与起步加性判据（§7.9）已在 PIE 里通过。未解决：`turnmove` 路线起步前倾比参考少 5°；
  GASP 包跳跃路线因没有停步片段 2 次里 1 次不过、`turnmove` 侧倾不过。ALS 里还没学的部分列在 §7.10。

## 7. ALS 分支：状态机 + 循环混合（2026-11-06 PIE 验证）

**参考**：ALS-Community（`ALSV4_CPP`，MIT）的 C++ 与内容，宿主 `ALSV4Host`（UE 5.8.4）；ALS-Refactored 的同名函数用作对照
（`RefreshStandingMovement`、`RefreshLayering`）。工具：`<STUDIO>/tools/anim-build/build/build_als.py`（[`README`](../../../tools/anim-build/README.md)）。

### 7.1 ALS 落到七层上

| 层 | ALS 怎么做（ALS-Community 出处） | 工具里的对应 |
|---|---|---|
| L0 | 写死 UE4 Mannequin 骨名（`ik_foot_l/r`、`spine_01..03`、VB 虚拟骨） | 画像给出：腿链、IK 脚骨 = 与 FK 脚重合的 helper 骨、脊柱链 |
| L1 | 名字约定：`N` 站 / `CLF`·`CRF` 蹲；`Walk/Run/Sprint_<方向>`；`*Pose_<方向>` 零步幅姿势；`TurnIP_L/R90/180`；`JumpLoop` / `FallLoop`；曲线 `W_Gait`、`Feet_Position`、`FootLock_*`、`RotationAmount`、`Layering_*` 由 AnimModifier 生成 | intake 读名字 + 运动；**原地循环的行进方向从着地脚的滑动反推**（`LF` 名字像斜向，实际向左走） |
| L2 | `AALSBaseCharacter`：Gait / Stance / RotationMode 由角色持有；`SmoothCharacterRotation`、`CalculateGroundedRotationRate`；静止时由 `RotationAmount` 曲线转身 | `AAnimBuildALSCharacter`（插件运行时），各步态速度 = 包里循环的实测速度（§3.5） |
| L3 | 状态机（Grounded / InAir；Not Moving / Moving / Stop…）+ 循环混合：每方向一个「步态 × 步幅」BlendSpace，按 `VelocityBlend` 加权，侧向按髋朝向选 LF/LB，`PlayRate = 速度 / 动画速度 / 步幅` | 生成的 ABP：状态机 Idle / Moving / InAir；每方向一个 BlendSpace（X 步态 1/2/3，Y 步幅 0 = 零步幅姿势，1 = 循环）；5.8 没有 Blend Multi，用三个 Two-Way Blend 精确还原 F/B/L/R 权重 |
| L4 | Lean 加性、AimOffset、落地加性、按部位分层（`Layering_*`）、Foot Locking + Foot Offset + Pelvis Offset + Two-Bone IK | 包里倾斜姿势做加性 BlendSpace（无则程序化）/ 视线（脊柱 1/3 + 颈头 2/3）；落地加性（包里落地片段对 idle 生成）；ALS 的锁脚 / 脚偏移 / 盆骨偏移原样移植；Leg IK 解到 IK 脚骨 |
| L5 | Turn In Place（动态蒙太奇 + `RotationAmount` + `RotationScale`）、Roll、Mantle、Ragdoll | Turn In Place、Roll、Mantle、Ragdoll / GetUp 已接并验证（§7.8） |
| L6 | — | `pie_test.py` 的 run / walk / strafe / jump / turn 路线，参考角色同路线校准 |

### 7.2 从资产包决定「ALS 的哪几块能做」

`build_als.py --plan-only` 只读 intake，逐块给出结论和理由（ALS 自己的包：除 Mantle / Ragdoll 外全部可做）：

| 块 | 需要的资产角色 | 缺了怎么办 |
|---|---|---|
| 循环混合 | 每个步态至少 F 的循环；站姿 idle 或基础姿势（ALS 没有 idle 循环，用 `ALS_N_Pose`） | 无循环 → 不走 ALS 分支 |
| 零步幅轴 | `<步态>Pose_<方向>` | 用 idle 姿势代替 |
| LookingDirection（横移） | **冲刺以下**每个步态的 F/B/L/R（ALS 冲刺永远面向速度） | 只给 VelocityDirection |
| 锁脚 / 脚 IK | 两条腿都有 IK 脚骨 | 不建 IK 链（虚拟骨要改骨架资产，超出 `/Game/_AnimBuild/`） |
| 空中 | 上升 / 下落循环 | 空中保持 idle 姿势 |
| 原地转身 | 名字为 turn 的 ±90 / ±180 片段（ALS 的 `Rotate_*` 是瞄准模式的循环，排后） | 不转身 |
| Roll | 名字或运动为 roll、结尾站立或仍在起身（ALS 的落地翻滚结尾盆骨 0.75 × 站高） | 不接 |

### 7.3 曲线：按 ALS 的语义生成，而不是「越多越好」

工具在 `/Game/_AnimBuild/<N>/` 复制片段并写曲线（ALS 用 AnimModifier 做同一件事）。PIE 里每一条规则都是被失败逼出来的：

1. **循环不加 FootLock。** ALS 的循环只有 `Feet_Position`、`W_Gait`；移动中的脚靠 PlayRate + 步幅不滑，从不锁。给循环加锁后每步都在锁 / 放，
   走路 9 s 里 40 次「着地」（ALS 自己 24–27 次）。去掉后 23–24 次。着地信息只用来放同步标记 `L` / `R`。
2. **Idle 不锁脚。** ALS 的 `ALS_N_Pose` 没有 FootLock，只有急停和转身片段有。锁住的脚每帧从最终姿势读回自己的锁定位置，永远不刷新，
   转身松开时两只脚一起跳 ~7 cm（转身路线 6–8 次「脚瞬移」，ALS 1–3 次）。
3. **转身片段的 FootLock 要看水平位移。** 原地转身时脚贴地滑转、几乎不抬，只看高度会判成全程着地；ALS 的锁脚逻辑在 `RotationAmount ≠ 0`
   时又会逐帧翻转锁 / 放。加上「水平速度 < 15 cm/s」后，两只脚轮流解锁迈步，与 ALS 的曲线一致。
4. **`RotationAmount` 可从根骨 yaw 算出**：对 `TurnIP_R90` 算出的曲线与 ALS 手工曲线逐帧相同（前 8 帧一致，总和 90°）。
   但还要 ALS 的 **`RotationScale = 转角 / 片段角度`**：不缩放时 103° 的转身用 90° 片段停在 16° 差，低于再次转身的 45° 门槛。

### 7.4 和 GASP 分支的差别（怎么选，见 §2 L3）

- ALS 分支对数据的要求低：ALS 自己的包只有 4 方向 × 3 步态的循环 + 少量姿势就够；MM 需要起停急转的大量片段。
- 位移所有权相同（胶囊），但 ALS 不靠 Warping 修滑步，而是 **PlayRate / 步幅轴** 让动画速度跟上胶囊；所以 L2 速度直接取包里循环的实测速度
  （ALS 包：走 150、跑 337、冲刺 569 cm/s；ALS 自己配置 150 / 350 / 600 动画速度，角色速度再高一点由 PlayRate 吸收）。
- 分层：现在只做了「上半身覆盖 + 权重来自 `Layering_*` 曲线或默认（腿 / 盆骨 0）」。ALS 的全算法（每部位加性 `_Add`、手臂 LS / MS 两路、
  Hand IK）留待下一步，GASPALS 的 `ABP_LayerBlending`（[`gasp/gaspals-overlay-5.8.md`](gasp/gaspals-overlay-5.8.md) §3）是现成对照。

### 7.5 验收：同一路线、同一判据，参考角色先过

参考 = ALS-Community 的 `ALS_CharacterBP`（`/Game/_AnimBuild/AlsRef/L_AlsRef`，平地 + ALS 自己的 GameMode），被测 = 只从资产包搭出的 `AlsL`。
阈值以盆骨高缩放，先由 GASP 校准；ALS 上又改了两处（都是参考角色自己也不过的地方）：

- 跳跃路线的步态统计只用地面帧，并且着地比例下限 10 %：四次起跳后只剩 ~4 s 地面帧，ALS 自己读数 14–17 %（随落地窗口变）。
- 起跳判定的 0.3 s 窗口跨过 PIE 卡顿（机器内存紧，单次卡顿可达 0.4 s）。

**旋转模式要显式设两边。** ALS-Community 的角色默认 LookingDirection，我们的默认 VelocityDirection：第一版的「跑」路线其实拿横移的参考比转身的被测。

| 路线（两边同一模式） | ALS 参考 | 搭出的 AlsL |
|---|---|---|
| 跑 | 连续性全 0；躯干前倾 13.8° | 全 0；11.4° |
| 走 | 全 0；6.9° | 全 0；4.7° |
| 横移（LookingDirection） | 全 0；6.5° / 侧 1.8° | 全 0；5.7° / 侧 3.1° |
| 跳 ×4 | 全过 | 全过 |
| 原地转身（镜头 +90 / −90 / 0） | 1.1–1.9 s 到位，转身中着地脚每帧最大位移 1–4 cm，肩线跳变 0 | 1.0–1.4 s，1.8–4.0 cm，0 |
| 起步前倾峰值 | 35° | 28° |
| 落地盆骨下沉 | 12 cm | 10 cm |

### 7.6 数值判据之外：动作切换瞬间逐帧对照（用户验收后补的 QA）

第一版数值全过，用户手动一试就发现「跑动时身体倾斜」「转身先上半身动、再突然回正」。数值没抓到，是因为**录像里没有头、脊柱、肩**，
判据根本看不到上半身。补了三样，每样都先在出错的版本上确认会报错（反证），再修：

1. **躯干姿态对照**（`pie_test.py --ref-track`）：头相对盆骨的前倾 / 侧倾中位数，与参考同路线差 > 4° 判失败。错误版本侧倾 5.7–6.4°（参考 1.7–2.2°）。
2. **肩线跳变**（连续性判据）：肩线朝向单帧 > 10° 且 > 600°/s。错误版本转身路线 5–6 次，参考 0 次。
3. **切换瞬间截图**（`--capture move|turn` + `compare_capture.py`）：`slomo 0.25`，关卡里放一台侧面相机跟随；在每个切换点
  （起步、变向、起跳、落地、停步、Tab 切模式、镜头跳变 / 连续转动、原地转身开始 / 结束）前 0.1 s 到后 0.8 s 截 7 帧，
  参考在上、被测在下拼成对照图。Python 不能往 PIE 世界生成 Actor，所以相机预先放进关卡（`levels/add_capture_cam_editor.py`）。

逐帧对照与按帧数据找到的问题，全部修到参考水平或写明差距：

| 现象 | 原因 | 修法 |
|---|---|---|
| 一直前倾，且倾向侧面 | Lean 用了「输入加速度」（按住键就恒为满值）；旋转在角色坐标构造却在组件空间施加（网格在角色内 −90°） | ALS 的加速度 = 速度差 / dt；先做角色 → 组件坐标变换 |
| 转身时上半身突然回正 | Slot 在视线旋转之后，转身蒙太奇淡入时抹掉了上半身的朝向 | Slot 放在视线旋转之前（ALS：转身在基础层，AimOffset 在上） |
| 镜头从一侧转到另一侧，躯干单帧翻 120° | 视线角经过 ±180° 时夹紧值从 +60 跳到 −60 | 仿 ALS 的「Looking Left/Right and Back」：过 90° 保持一侧、向 180° 淡出，再平滑 |
| 转身中着地脚每帧来回 2 cm | 移植 ALS 锁脚时漏了 `|| LocalRole != AutonomousProxy`，转身时锁脚逐帧开关 | 按 ALS 原式 |
| 转身松开锁脚时脚一跳 | 自算的 FootLock 是 0/1 阶跃 | 0.25 s 斜坡（ALS 的转身曲线也是缓变） |
| 转身时胸口扭得比 ALS 多 | 视线全由三节脊柱承担 | 1/3 脊柱、2/3 颈 / 头（ALS 的视线扫描以头为主） |
| 起步没有前冲、落地没有下蹲、停步直接回 idle | 没接 | Lean 幅度按 ALS 的起步峰值校准；落地 = 包里的落地片段对 idle 姿势做加性、权重随下落速度；停步 = 按着地脚选 `Stop_L/R_Down` |

第二轮用户测试后又补了两条按手动操作设计的采集路线（`--capture bend`：跑动中 90° / 180° 转向；`--capture look`：切到朝镜头模式后
边跑边连续转镜头，再站立慢扫 / 快扫），以及「腿部抽动」数值（脚的水平速度按 30 Hz 游戏时间重采样，单帧变化 > 2.5 × 盆骨高 / s 计一次，
与参考同路线比）。找到并修掉：

| 现象（用户） | 原因（数据 / 逐帧） | 修法 |
|---|---|---|
| 跑动转向时上半身诡异倾斜 | 侧倾符号反了（转向时我们向外 12°，ALS 向内 8°）；而且只弯脊柱，盆骨不动 | 用包里的 `ALS_N_LeanPose_0/F/B/L/R` 做加性 BlendSpace（ALS 原做法，全身倾斜）；包里没有时才退回程序化（符号已改、侧向幅度单独校准）。弯道侧倾峰值 12.0°（ALS 11.9°） |
| 朝镜头模式边跑边转镜头，腿时不时抽搐 | 没有 ALS 的髋朝向：后退斜向时把后退循环和「髋朝前」的侧向循环混在一起，两腿交叉打架 | 每侧两套循环 `LF`/`LB`（`RF`/`RB`），按前后哪个分量大切换并平滑（`HipsBack`）。逐帧对照与 ALS 一致，抽动计数 66 / ALS 85 |
| 朝镜头模式的转身「只是上半身」 | 缺 ALS 的 `YawOffset`（各方向 ±45° 的偏航曲线）和 ALS 的旋转速率曲线：身体几乎瞬间对准镜头（偏差 ≤ 7°），ALS 落在镜头与行进方向之间（25–50°） | 移植 ALS-Community 的 `YawOffset_FB/LR` 与 `NormalRotation` 曲线数据作为默认值；偏差曲线现与 ALS 同形（44 / 24 / −24 / −40 / −48° 对 53 / 34 / −27 / −31 / −49°） |
| 测试关卡突然暂停 | 日志里没有断点 / ensure / 报错；Tab 在 5.8 PIE 里还触发引擎的 `DebugManager.CycleToPreviousColumn`。同一路线参考角色的卡顿次数与我们相同 → 机器内存 / 磁盘争用 | 旋转模式切换改到 Q 键 |

仍与 ALS 不同（写进缺口）：起步时 ALS 前冲峰值 35–38°、我们 22°（ALS 另有 `LocoDetail_Accel` 加性）；弯道第 2 帧 ALS 屈膝更深；
停步加性叠在 idle 姿势上，第 5 帧手臂比 ALS 外摆；朝镜头模式下镜头正好转到身后（±180°）那一段偏航与 ALS 不同。

驱动细节：ALS-Community 的枚举在 Python 里叫 `ALS_Gait` / `ALS_RotationMode`（`ALSGait` 是它的结构体包装）；用错名字时参考角色
既不会走路也不会进入横移模式，横移路线却照样「通过」——先确认模式真的切换了（看朝向 / 速度），再信判据。


### 7.7 通用性验证：换一个骨架、换一套命名（GASP 的 UEFN Mannequin 包，2026-11-08）

§7.1–7.6 只用 ALS 自己的包验证过，和参考角色同一副骨架、同一套命名。为了验证「给任意动画包都能搭」，把规划器原样跑在 GASP 的包上
（`SK_UEFN_Mannequin`，152 cm，1879 个片段，Epic 命名，循环带根运动，有 Neutral / Relaxed 两套风格）。**第一次规划有 9 处选错**，
都是按 ALS 命名写死的规则。改成从运动测量的规则后，ALS 包的规划逐项不变（改前改后 diff 只多了显示列）：

| 选错了什么 | 为什么错（ALS 上碰巧对） | 改成的通用规则 |
|---|---|---|
| idle = `M_interaction_bench_idle_loop`（坐在长椅上） | 排序偏向「最长的 idle」 | 站姿 idle 的盆骨高 ≥ 0.7 × 走路循环的盆骨高（长椅 52 cm、走路 89 cm）；蹲姿不做这个筛选（蹲姿 idle 本来就比蹲走低：43 / 68 cm） |
| 一个角色混用 Neutral 和 Relaxed 两套（蹲走 F 用 Relaxed、其余 Neutral） | ALS 包只有一套 | **风格族**：名字里第一个步态 / 动作词之前的部分（`M_Neutral_Walk_Loop_F` → `m_neutral`）。每个站姿取覆盖「步态 × 方向」最多的族，再按全包片段数定胜负；所有挑选都优先这个族 |
| 侧向用了「髋朝后」的循环当主循环，`RB` 选成斜向的 `RR_offset` | 靠名字里的 `F`/`B` 判断髋朝向；GASP 叫 `LL`/`LR` | **测盆骨**：侧向循环的盆骨平均偏航减去 F 循环的偏航，与行进方向反号 = 髋朝前（ALS `LF` +46°、`LB` −46°；GASP `LR` +38°、`LL` −22°）；另一只同行进方向（±10°）的作 `LB`/`RB` |
| 零步幅姿势选成倾斜姿势（`M_Relaxed_Walk_Poses_Lean_L_R`） | ALS 的 `*Pose_<方向>` 都是静止单帧 | 零步幅姿势必须静止（脚移动 < 3 cm），两脚距离 ≤ 0.6 × 循环里的最大步距 |
| 找不到停步 | 只认无步态、`_L_`/`_R_` 命名的加性停步 | 也认带步态（优先跑，ALS 用一个停步对所有步态）、朝前、`Lfoot`/`Rfoot` 命名的停步；**但根骨会位移（> 20 cm）的停步不用**（见下文 PIE 第 7 轮） |
| 上升 = 下落 = 同一个片段，但理由写成「跳跃循环」 | 名字里有 jump 就当上升循环 | 上升循环 = 名字有 jump 且没有 fall 的循环；没有就明说「下落循环兼作上升」。起跳片段（带助跑和下蹲）不在空中播 |
| 落地 = `Jump_B_Land_Run_Light`（向后跳的落地） | 按名字长度排 | 无步态（站着落地）、朝前或无方向、非 stumble、light，再按同族和速度最低 |
| 翻滚 = `M_ragdoll_getup_roll_L`（从躺着起身） | 只看结尾站立 | 翻滚还必须开头站立（盆骨 ≥ 0.6 × 站高）；GASP 真正的落地翻滚是 root-motion-disabled，暂不接 |
| 各方向速度不同（跑 F 500、L/R 350、B 300）却按一个速度算 PlayRate | ALS 各方向基本同速（跑 B 慢 17 %，ALS 也按一个速度播） | 每方向速度比 F/B/L/R 进 `DirSpeedRun`/`DirSpeedWalk`：PlayRate 用按 VelocityBlend 混合后的动画速度；朝镜头模式下角色最大速度也按输入方向缩放。差距 < 20 % 时视为同速（ALS 校准） |

**PIE 验证**（宿主 `ALSV4Host` 里拷入的 GASP 包是较早版本：521 个片段，没有冲刺、没有倾斜姿势，正好又是一种「包不一样」）。
同一套路线、同一判据，对照 ALS 原版角色的录像；同时每轮都用 ALS 自己的包重搭一次做回归。七轮里修掉的问题，都是只在别的包上才会暴露的：

| 轮 | PIE 现象 | 原因 | 修法（通用规则） |
|---|---|---|---|
| 1 | 跳完「一直在空中」，脚每帧瞬移 | 测试地板 50 m，GASP 跑速 500 cm/s，路线中途跑出地板 | 测试关卡地板按角色最高速度放大（≥ 2.2 × 15 s × 速度） |
| 1 | 跑 / 跳路线躯干前倾 28° 对 ALS 14°，判失败 | GASP 的跑步循环**本身**前倾 28.8°（ALS 11.4°） | 姿态判据**逐帧**按「当前行进方向对应的那个循环」的原始前倾作基线，比较「超出自己循环的部分」（`--ref-intake`） |
| 1–3 | 腿部抽动 114 对 34 | 阈值固定为 2.5 × 盆骨高 / 帧，只在 ALS 跑速（约 4 盆骨高 / s）下校准过；脚的加速度按 v² / 腿长增长 | 阈值超过 4 盆骨高 / s 后按速度平方放大。ALS 的读数不变（66 / 70 / 80 对 85，与先前一致） |
| 2–5 | 原地转身停在 53° → 74° → 95 % | ① 根骨锁定设得比 `RotationAmount` 提取早，曲线读成 0；② GASP 的转身第一帧就转 12°，0.2 s 内转完 65 %，被蒙太奇淡入权重吃掉；③ 曲线值记在区间起点，线性求值丢掉半个区间（85.5 / 90） | ① 根骨锁定最后设；② 淡入时长不超过转身片段的起转时间（转到 10 % 的时刻，ALS 仍是 0.2 s）；③ 区间值记在区间中点 |
| 4 | **ALS 回归失败**：跑步抽动 43 → 68，横移脚瞬移 0 → 17 | 对所有片段都设根骨锁定；ALS 的根骨每帧都是单位变换，锁定后仍改变了结果 | 只锁根骨实际移动 / 转动过的片段（按 intake 测量） |
| 5 | **ALS 回归失败**：横移停步脚瞬移 0 → 18 | 补建 `ALS` 通知轨后，我们的 `L`/`R` 同步标记和 ALS 自带的 `Left`/`Right` 同时出现在一个同步组里 | 包里已有同步标记的片段不再加 |
| 6 | 停步前后脚瞬移 10–50 次、盆骨跳变 12+ 次（ALS 0） | GASP 的整姿停步带位移：362 cm 内几乎匀速 500 cm/s，再 0.3 s 内骤停。匀减速的胶囊无论按距离还是按时间都对不上；GASP 靠 Distance Matching，ALS 没有 | 带位移的停步不用，循环直接混合到 idle（ALS 无停步时的做法）；写进缺口。改后瞬移 0–7、盆骨跳变 0–3 |

另外两条：intake 把加性类型记成文字，整姿是 `AAT_NONE`（文字本身为真），整姿停步因此从没拿到 FootLock；
**会位移的停步**曾按 `v0² / 2d` 设刹车减速度（`StopBrakingDeceleration`），第 6 轮证明这对不上，保留属性、默认不再用到。

最后一轮结果（GASP 包 `AlsG7` / ALS 包回归 `AlsP3`）：

| 路线 | GASP 包搭出的 | ALS 包回归 |
|---|---|---|
| 跑 / 走 / 原地转身 / 朝镜头边跑边转（look） | 通过 | 通过 |
| 横移 | 通过（重判后；连续性 2 / 1，抽动 39 对 56） | 通过 |
| 跳 ×4 | 不过：落地后盆骨跳变 3、脚瞬移 7 | 通过 |
| 弯道（bend） | 不过：侧倾 5.9° 对 1.8°；盆骨跳变 9 | 通过 |
| 起停变向（move） | 不过：超出自己循环的前倾 −0.9° 对 3.2°（差 4.1°，阈值 4°） | 通过 |
| 原地转身采集（cap_turn） | 不过：抽动 9 对 1（GASP 的转身步子快） | 通过 |

剩下的不过都落在同一块：**这个包没有倾斜姿势**，倾斜退回程序化，而程序化倾斜的幅度是在 ALS 的 375 cm/s 上校准的。GASP 跑 500 cm/s，
弯道向心加速度大 1.8 倍，侧倾就大；起步也没有 ALS 那种 `LocoDetail_Accel` 加性。另外，转身遇到 PIE 卡顿（一帧 > 0.1 s）时，
快转身片段按帧积分曲线会少转约 5 %。这些写进缺口，不是改阈值能「修」的。

**用户手动测试（2026-11-09）又找到两处，数值判据都没覆盖，先补判据（在出错版本上确认会报错），再修：**

| 反馈 | 原因（数据 / 读 ALS 源） | 修法 | 新判据（反证） |
|---|---|---|---|
| 停下后上半身像不倒翁（ALS 包搭出的，自 `AlsO` 起就有） | ALS-Community 的 `(N) Stop` 状态**不在基础层播停步片段**：它保持循环姿势 + 锁脚，`Stop_L/R_Down` 由通知 `->N Stop L/R` 调 `PlayTransition` 播放：**从 0.4 s 起、1.5 倍速**、淡入淡出 0.2 s（`ALS_AnimBP` 导出）。我们从 0 起 1 倍速整段播，两次重心转移让肩线 −12 → +11.5 → −4°（ALS ±3） | 停步按 ALS 的播放参数；按片段的加性空间选节点（ALS 的停步是 mesh-space 加性） | `settle`：最后一次停步后 2.5 s 内肩线横滚范围 ≤ 参考 + 6°。旧版 25.5° 对 6.1° → 失败；修后 6.1 / 6.1 |
| 按住 W 用鼠标转向，身体倾斜和原版不一样（GASP 包搭出的） | 包里没有倾斜姿势，退回的程序化倾斜**只弯脊柱**：转弯时髋保持水平、肩线横滚 7–12°；ALS 的倾斜姿势是全身倾斜（髋 −2 ~ −5°，肩随之）。另：饱和时 37° 让躯干倾 20–22°，ALS 的倾斜姿势饱和约 13°；ALS 的运动曲线按 ALS 的速度调，GASP 跑 500 cm/s 时同一曲线给出 1.33 倍的侧向加速度 | 程序化倾斜 0.6 放在盆骨（腿部 IK 之前，脚不动，全身倾斜）、0.4 弯脊柱；幅度按饱和时与 ALS 倾斜姿势同倾角重标（侧 16°、前 39°）；ALS 的运动曲线按包的步态速度 / ALS 速度缩放（差 > 20 % 时） | `bank`：转弯时「肩线 − 髋线」横滚比直线跑多出的量 ≤ 参考 + 2°（GASP 的跑步循环直线时就有 ~7°，所以减去直线基线）。旧版 +6.0° / +2.4° → 失败，修后 −0.9°（参考 −0.1°） |

修后：ALS 包 9 条路线全过（`settle` 6.1 / 6.1，`bank` 0.9–1.9 对 1.3–2.3）；GASP 包跑 / 走 / 横移 / 原地转身 / 朝镜头 / 原地转身采集通过，
弯道（侧倾 5.3° 对 1.5°，大部分是 GASP 跑步循环自身的 2.5–3°）、起停变向（起步前倾少 4.1°）、跳（落地脚瞬移）仍不过。

**第三次手动测试：原地转身时腿抽一下（开始、中途、结束）**。水平方向的判据都过，问题在竖直方向：转身中一只脚**单帧上下跳 1.4–2 cm**，
正好发生在锁脚 alpha 从 0 跳到 1 的那一帧（迈步落地重新锁住时）。ALS 的锁脚在 alpha = 1 时存「最终姿势里的 IK 脚位置」，而最终姿势已经
加过脚部偏移，锁住后偏移又加一次。ALS 的网格贴地，平地偏移约 0，所以没事；我们的网格放在胶囊底部，而 CharacterMovement 让胶囊离地
约 2 cm，平地偏移就是 −1.4 ~ −2 cm，每次重新锁脚就掉这么多。修法：存锁定位置时减去上一帧已经加上的偏移（换到组件空间）。
另把「包里自带锁脚曲线的转身片段保留原曲线」作为规则（ALS 的 `TurnIP_*`），只给没有的包生成。

新判据 `pops`：站立时脚高度相对前后帧趋势单帧变化 > 1 cm 计一次，与参考比。ALS 原版 0；修前我们 9–18（自 `AlsO` 起就有）→ 失败；
修后 ALS 包 0 / 0 / 0 / 1，GASP 包 0–2。原地转身路线的「最大着地脚位移」偶尔读到 10 cm，都落在 PIE 卡顿帧（0.15 s 一帧）上，不是抖动。

**第四次手动测试：原地转身「先转一点再动脚」；转身触发的一瞬间按 W，腿诡异。** 这次按 ALS-Community 源码（`ALSCharacterAnimInstance.cpp`）
和 `ALS_AnimBP` 导出逐项对，找出四处移植差异：

| 现象 | ALS 原版怎么做 | 我们原来 | 修法 |
|---|---|---|---|
| 转身起得晚，等待时只有上半身转向镜头 | `TurnInPlaceCheck`：角度 45..180° 映射到 `MinAngleDelay..MaxAngleDelay`（0..0.75 s），90° 等 0.25 s | 区间读反（45° → 0.75 s），90° 等 0.5 s | 按 ALS 方向映射。转身起始延迟 0.47 / 0.90 / 0.47 s，对 ALS 0.60 / 1.05 / 0.59（原来 0.73 / 0.14 / 0.80） |
| 身体按曲线转、脚步慢一拍 | 转身片段 `PlayRate = 1.2`，`RotationScale ×= PlayRate` | 1.0 | 按 ALS |
| 原地视角变化时脚不调整 | 站立状态 FootLock = 1（`(N) Not Moving` 的 Modify Curve）；`DynamicTransitionCheck`：锁住的 IK 脚离姿势目标（`VB foot_target`）> 8 cm 时，用另一侧的单脚过渡片段（`ALS_N_Transition_L/R`，从 0.8 s 起、1.5 倍速）迈一步；只在 `Enable_Transition` 为 1 时（停步、落地之后） | 没做 | 移植：目标 = idle 姿势的 IK 脚（组件空间），阈值按盆骨高缩放；包里没有单脚过渡片段时站立不锁脚（否则没东西把脚迈回去）。停步和落地期间不触发 |
| 转身一开始就按 W，腿诡异 | 转身的 Slot 在 `(N) Not Moving` 状态里，一开始移动就随 0.3 s 的状态混合消失 | Slot 在状态机之后，转身蒙太奇（连同锁脚曲线）在跑步循环上继续播 ~1.3 s | 开始移动或离地时停掉转身 / 过渡蒙太奇（0.2 s 淡出） |

新路线 `--capture turnmove`（朝镜头模式，镜头一步转 90°，转身刚开始时按 W）和判据 `turn cancel`（转身蒙太奇在跑动上叠加 ≤ 0.35 s，
修后 0.14–0.23 s）。注意：能确认这个判据会报错的旧插件已经不在了，没有做反证。ALS 包 9 条路线全过；`turnmove` 路线的侧倾
（−7.9° 对 −3.6°）仍超阈值，未查明。

`turnmove` 的侧倾后来查明（2026-11-12）：见 §7.8 第 5 条。

### 7.8 姿态与动作：蹲、翻滚、攀爬、布娃娃（2026-11-12 PIE 验证）

读的是 ALS-Community 的 C++（`AALSBaseCharacter`、`UALSMantleComponent`、`UALSCharacterAnimInstance`）。和前面一样，片段按「它做了什么」挑，
数值从片段量：

| 块 | 怎么从包里挑 | 接法 | 包里没有时 |
|---|---|---|---|
| 蹲 | 蹲姿 idle 与蹲走循环（§7.2）；站 ↔ 蹲的过渡片段 = 盆骨从一个 idle 的高度走到另一个 idle 的高度，不是循环、不是姿势表 | 第二个状态机 `CrouchLocomotion`，与站姿按 `CrouchAlpha` 混合；过渡片段只在站着不动时播；蹲姿胶囊半高 = 站姿 × 60 / 90（ALS 的 90 → 60） | 没有蹲姿循环 → 不做蹲；没有过渡片段 → 直接混合 |
| 翻滚 | §7.2 的规则 | 根运动蒙太奇，按键 1.15 倍速，落地缓冲 1.35 倍速（ALS 的值） | 不接 |
| 攀爬 | 名字为 mantle / climb，根骨上升后不再下降（翻越不算）；低台取位移最小的，高台取上升最高的 | 片段锁根播放；角色沿片段自己的根轨迹走（相对结尾的 Z 和前向，30 fps 采样）。检测是 ALS 的三步：前向胶囊扫 → 向下球扫 → 落点能站下胶囊 | 不接 |
| 布娃娃 / 起身 | 起身片段按名字里的 back / front；骨盆到头的朝向（角色坐标系）量出来 | ALS 的 `RagdollStart / Update / End`：结束时存姿势快照 `RagdollPose`，按仰 / 俯选起身蒙太奇，图里从快照混回 | 没有起身片段 → 不接布娃娃 |
| 起步加性 | 名字为 accel 的加性片段，按方向 | BlendSpace + ApplyAdditive，起步或换步态时播一次 | 不接 |

这一轮里被 PIE 逼出来的规则：

1. **攀爬的高度范围从包里量，不抄 ALS 的数。** ALS 的 50–250 cm 是按它的片段定的；GASP 的高台片段上升 250 cm，照抄会正好卡在上限找不到壁沿。
   上限 = 包里最高那个片段的上升量 × 1.25（下落中 × 0.75）；检测距离、半径按 `BodyScale`（盆骨高 / 96.75）缩放。
2. **攀爬从片段的哪一帧起播，看片段自己。** 只有当片段的根在上升之前先前进（助跑段）时才跳过助跑；ALS 的片段开头 0.33 s 是原地蓄力，
   第一版按「跳到与当前高度对应的帧」把它跳掉了。前向位移取 `max(曲线, 起点偏移)`，角色不会先被拉向后。
3. **布娃娃期间按盆骨高放胶囊，不按胶囊半高。** `AnimMan_PhysicsAsset` 的 `root` 刚体是运动学的，跟着 mesh 组件走；胶囊矮（蹲姿半高或
   较矮的角色）时它悬在大腿高度，一次卡顿之后把布娃娃以 4000 cm/s 弹飞。ALS 的 90 cm 胶囊正好让它在脚边，所以原版看不出来。
   修后胶囊离盆骨 0.3 cm 以内。朝向只在躺下后（盆骨到头的水平分量 > 一半）才跟随。
4. **站 ↔ 蹲的过渡片段要先淡入，姿态再变。** 两者同时开始时盆骨先掉下去又被过渡片段抬回来。`CrouchAlpha` 延后 0.2 s（过渡片段的淡入时长）。
   判据：过渡途中盆骨回头 ≤ 4 cm。
5. **原地转身的延时按带符号的角度映射。** ALS 的 `TurnInPlaceCheck` 把**带符号**的 `AimingAngle.X` 映射到 0–0.75 s：右转 90° 等 0.25 s，
   左转被钳到 0，立刻转（在 ALS 原版上实测：右 90° 0.6 s 后开始转，左 150° 0.25 s）。我们原先取了绝对值，左转也等，
   `turnmove` 路线里转身和起跑的重叠方式就和原版不同，侧倾 −7.9° 对 −3.6°。改后 −6.7° 对 −3.6°，通过。

新路线 `--action crouch|roll|mantle_low|mantle_high|ragdoll`（测试关卡按包里攀爬片段的高度放两个台子），判据都取自片段：蹲姿盆骨高对蹲姿
idle / 蹲走循环、翻滚位移对片段根位移、攀爬终点高度对台高且胶囊速度 ≤ 1.5 × 片段根速度 + 100 cm/s、布娃娃后起身回到站高。

最后一轮（`AlsQ3` = ALS 包，`AlsH2` = GASP 包；24 过 5 不过）：

| | ALS 包 | GASP 包 |
|---|---|---|
| 常规 10 条路线 | 全过（`turnmove` 侧倾 −6.7° 对 −3.6°，转身取消 0.16 s） | 跑 / 走 / 横移 / 原地转身 / 弯道 / 转身采集过；跳、朝镜头（站立时脚单帧跳动 4 对 0）、起停变向（6 对 3）、转身后起跑不过 |
| 蹲 | 过（盆骨 28.9 / 46.3 cm 与片段一致，速度 150） | 过 |
| 翻滚 | 过（位移 274 对片段 275 cm） | 包里没有可用片段 |
| 攀爬 低 / 高 | 过（终点 99.8 / 199.8 cm） | 过（99.8 / 249.8 cm） |
| 布娃娃 + 起身 | 过 | 包里没有起身片段 |
| 按部位分层（`--overlay`） | 图能搭出并编译（脊柱 / 头 / 左右臂四层），**PIE 不过**：手离叠加姿势 61.4 cm（阈值 14.5） | 未测 |

没有做到的照实写：GASP 包站立时的脚跳动是这一轮新出现的，原因未查；分层不生效的原因未查（怀疑基础片段上没有 `Layering_*` 曲线，
权重读成 0）；起步加性没有单独判据。ALS 原版蹲下时盆骨对胶囊的峰值速度 169 cm/s，我们 210 cm/s（7–9 帧超过）；ALS 蹲走速度 200，
我们用片段实测的 150。

**用户手动测试（2026-11-12）找到两处，判据都没覆盖：**

| 反馈 | 原因（录像 / 读 ALS 资产） | 修法 | 判据 |
|---|---|---|---|
| 布娃娃起身没有过渡，像直接播动画 | `PoseSnapshot` 节点的 `SnapshotName` 是默认显示的引脚，引脚默认值 None 在编译时盖掉写进结构体的名字，节点输出参考姿势：布娃娃结束那一帧盆骨从 16 cm 跳到 99 cm。另：起身蒙太奇淡入设了 0.2 s，ALS 的 8 个起身蒙太奇都是 0 s | 引脚也设名字（设不上就报错）；起身蒙太奇淡入 0 s | 原判据漏了「布娃娃最后一帧 → 起身第一帧」这一步。补上，并要求前 0.3 s 盆骨不高于躺姿 + 0.25 × 站高。旧版 74.8 cm → 失败，修后 0.1 cm |
| 从矮台跳向高台，人物「卡上去」 | 三处：① CMC 默认 `PerchRadiusThreshold = 0`、`PerchAdditionalHeight = 40`，差 12 cm 没够到台面的跳跃让胶囊底部圆弧搭在台沿上站住；ALS 角色是 20 / 0（半径 35），差一点的跳跃会掉回去再抓台沿。② 空中抓台沿（`FallingCatch`）ALS 播的是 **2 m** 片段，从 0.6 s 起、1.2 倍速（`Mantle_2m_Default`：125–200 cm 映射到 0.6–0 s），身体挂住再撑上去；我们播 1 m 片段，还因为空中高度比片段爬升少几厘米而跳过了整段蓄力。③ ALS 在空中保持起跳时的朝向（`InAirRotation`）；我们跟着当前速度转，撞台角反弹的那一帧从 −43° 转到 126°，向前的检测扫不到台沿，直接掉回地面 | ① 搭边阈值 = 半径 × 20 / 35，额外高度 0，空中控制 0.15；② 空中一律用高台片段，起播点不晚于「还剩 62.5 % 爬升量」处，高台片段 1.2 倍速；③ 空中朝向取起跳瞬间的方向 | 新路线 `--action catch_up`（从低台顶上助跑起跳冲向高台，参考关卡放同样两个台子）和 `catch`（对着低台原地起跳）。修后连跑 3 次都在下落途中抓住（+137 ~ +183 cm），高台片段从 0.66–0.73 s 起播，没有不经攀爬站上台沿。这两条路线目前只有观测，还没有写成自动判据 |

③ 是修掉 ① 之后才暴露的：原来搭边站住，根本走不到抓台沿那一步。PIE 卡顿（一帧 0.2–0.4 s）让同一路线两次结果不同，这类路线至少连跑 3 次。

### 7.9 分层全算法、判据补齐、测量本身的问题（2026-11-12 ~ 13 PIE 验证）

**1. 分层叠加：ALS 的 LayerBlending 全算法。** 上一版「按部位分层」叠加姿势不显示（手离叠加姿势 61 cm），原因不在权重：
一个姿势节点的输出被连到了四个输入，**姿势连线只能有一个去向**，后连的顶掉先连的，只有最后一层拿到叠加姿势，其余三层混进了参考姿势
（截图：一只手是抱箱姿势，其余是 A-pose）。凡是要用两次以上的姿势都必须 Save Cached Pose，再每处一个 Use Cached Pose
（插件新增 `SetCachedPoseName` / `AddUseCachedPose`）。重写为 ALS 的算法（[`gasp/gaspals-overlay-5.8.md`](gasp/gaspals-overlay-5.8.md) §3，
与 `UALSCharacterAnimInstance::UpdateLayerValues` 对照）：

```
Base Additive (MS / LS) = Make Dynamic Additive(Base = 站姿基础姿势 [× CrouchAlpha 蹲姿基础姿势], Additive = Locomotion)
部位 X = TwoWayBlend(alpha = Layering_X)( Locomotion, 叠加姿势 ⊕ Base Additive × Layering_X_Add )
输出   = Layered Blend Per Bone（网格空间旋转）：腿（thigh，加性恒为 1）→ 骨盆（pelvis，thigh 深度 -1 排除）→ 脊柱（深度 5）→ 头（1）→ 左右臂（1，权重 Arm_X_MS）
         → 再一层局部空间：左右臂（权重 Arm_X_LS，用 LS 的加性差）
```

权重和加性量**在搭建时从叠加姿势自己的曲线读**（`Layering_*`，§3.5），不走运行时曲线：ALS 的抱箱姿势 `ALS_Props_Box_Poses@0` 读出
Spine 1 / Spine_Add 0.75 / Head 1 / Head_Add 0.5 / Arm 1 / Arm_Add 0 / Arm_LS 1 / **Legs 1 / Pelvis 1**——腿和骨盆也是 1，
靠「加性恒为 1」让腿继续走（第一次把腿层做成纯叠加姿势是错的）。参考必须是同条件的：给测试加了 `--overlay-state Box`，让 ALS 原版角色也进入抱箱状态再录。

| | 手离叠加姿势（走 / 跑） | 躯干前倾（走 / 跑） |
|---|---|---|
| ALS 原版（Box 状态） | 3.6 / 8.1 cm | −6.6° / −1.1° |
| 搭出的 `AlsQ7ov` | 2.4 / 7.6 cm | −9.8° / −3.5° |

未做：手指层（`Layering_Hand_L/R`）、手部 IK（`Enable_HandIK_L/R`）、叠加状态的运行时切换（现在是搭建时定死一个姿势）。

**2. 判据补齐。**
- `catch` / `catch_up`：只用任何角色都能录到的量（移动模式、胶囊、盆骨），所以原版角色也跑同一判据并通过。四条：起跳到抓住之间不能出现行走（搭边站住）；
  空中朝向变化 ≤ 45°；胶囊到顶时盆骨仍低于站姿，幅度 ≥ 0.7 ×**该包抓台沿片段自己**的值（ALS 2 m 片段 113 cm，GASP 2.5 m 片段 48 cm——
  最初写成 0.8 × 站高，换了包就错）；攀爬结束在台面上。旧的出错版本录像已被覆盖，这两条判据没有反证。
- 起步加性 `accel additive`：每次起跑时加性播放且播完归零；起步前倾超出循环的量 ≥ 参考 − max(4°, 参考自身各次起步的差)。只算进入跑步的起步（ALS 只在 Walk→Run / Run Start 播）。
  ALS 包：+21.8 ~ +24.6° 对参考 +19.1 ~ +23.7°，通过；**`turnmove` 路线 +13.7° 对 +18.7°，差 5°，不过**（转身未完就起跑，原因未查）。

**3. 测量本身出过的三个问题（都当成过被测对象的问题）。**

| 现象 | 实际原因 | 修法 |
|---|---|---|
| 所有录像里每 ~1.25 s 一次 0.2–0.4 s 卡顿，一直记作「机器慢」；快转身少转 5 %、连续性偶发不过都归因于它 | 测试脚本每秒把**整份录制脚本**发给编辑器执行一次来轮询，每次卡住游戏线程 | 轮询改成几行的小脚本；非动作路线每 3 s 轮询一次。GASP 原地转身同一版本：13 次卡顿 → 4–6 次，第三次转身从「永远转不到」变为 0.5 s 到位 |
| GASP 包「站立时脚单帧跳动 4 次，原版 0 次」 | 判据按「相邻两帧位移之差」算，而录制采样不等间隔（同一游戏帧采到两次，间隔 0–3 ms，下一次 26–35 ms），匀速运动的脚也被算成跳动 | 改按速度差 × 较短间隔。旧的真跳动版本（`AlsG`…`AlsP7`）仍报 3–16 次，参考和现版本 0 次 |
| 动作路线的判据偶发不过（翻滚 3 次里 1 次「盆骨最低 38 cm」） | 截图命令 `HighResShot` 自己造成 0.4 s 卡顿，正好落在动作最低点 | 未修，记为已知噪声：动作路线不过时先重跑 |

**4. GASP 包（`AlsH4`）。** 上一轮 4 条不过，现在：跑 / 走 / 横移 / 原地转身 / 弯道 / 朝镜头 / 转身采集 / 起停变向通过，蹲、低台、高台、抓台沿通过。
- 跳跃落地瞬移——**落地片段前 0.6 s 人还在空中**（根骨从 4.7 m 落下），从第 0 帧当落地反应叠加，落地那一帧把脚抬高 15 cm。
  改为从片段「根骨到达终点高度 ± 2 cm」的时刻起播（ALS 的片段是 0），落地加性 0.1 s 淡入（GASP 的触地帧盆骨已低 26 cm，满权重瞬间加上去掉 8 cm）。
  落地处的脚瞬移和盆骨跳变消失；**跳跃路线 2 次里仍有 1 次不过**（脚瞬移 6–9 次），剩下的都在停步：包里没有原地停步片段，循环直接混到 idle，步幅轴 0.1 s 内塌掉。
- `turnmove` 侧倾 2.8° 对 −3.6°，不过：包里没有倾斜姿势和起步加性，同 §7.7 的结论。

ALS 包（`AlsQ7`）：10 条常规路线里 9 条通过（`turnmove` 只差上面那条起步前倾），7 条动作路线通过。

### 7.10 ALS 里还没学的部分（对照 ALS-Community 源码的函数清单，2026-11-13）

按「离现在的搭建最近」排序。每条后面是 ALS 的出处。

1. **叠加状态系统**：`EALSOverlayState`（Default / Masculine / Feminine / Injured / HandsTied / Rifle / Pistol / Bow / Torch / Binoculars / Box / Barrel）的运行时切换、
   每个状态自己的叠加层图（站 / 蹲 × 静 / 动 各一帧姿势）、手持物（`AttachToHand` / `ClearHeldObject` / `UpdateHeldObject`）、`OverlayOverrideState` 通知状态。现在只在搭建时定一个姿势。
2. **分层剩余**：手指层 `Layering_Hand_L/R`、手部 IK `Enable_HandIK_L/R`、`BasePose_N / _CLF` 曲线、`Mask_AimOffset`（`EnableAimOffset`）、`Enable_SpineRotation`、曲线合并（VB Curves）。
3. **Aiming 旋转模式**：第三种 `RotationMode`；AimOffset 行为状态机（Look Towards Camera / Input）与 AimOffset 资产（现在是程序化的脊柱 / 头转向）；
   `RotateInPlaceCheck` / `CanRotateInPlace`（瞄准时原地持续旋转的 `RotateL/R` 循环与 `RotateRate`）；瞄准时的步态限制与旋转速率。
4. **(N) Locomotion States 里的 Pivot**：`OnPivot` / `OnPivotDelay`、`TriggerPivot` 通知、Pivot 状态；Locomotion Detail 状态机除起步加性外的 Walk→Run、Run Start、
   冲刺冲量加性（`ALS_N_Sprint_Impulse`）。导出的 ALS_AnimBP 没有节点内容，这部分需要在编辑器里读图。
5. **空中细节**：`LeanInAir`（空中按速度倾斜）、按起跳脚分的 Jump Left / Right Foot 状态与 `JumpPlayRate`、空中 Flail、`LandPrediction` 的姿势混合
   （数值已算出 `LandPrediction`，图里没用）、Land Movement 状态、落地过快直接进布娃娃。
6. **移动模型数据**：`MovementSettings` 表（旋转模式 × 姿态各一组走 / 跑 / 冲刺速度、`MovementCurve`、`RotationRateCurve`）、`SetMovementModel`、`OnLandFrictionReset`、
   `CalculateDiagonalScaleAmount`。现在速度取自片段，曲线按 ALS 的缩放。
7. **攀爬剩余**：移动物体上的攀爬（目标存成组件局部空间）、按叠加状态选片段（1 m 的 LH / RH / 2H / Box）、`AutomaticTraceSettings`。
8. **停步与脚**：带位移停步需要的距离匹配（ALS 没有，GASP 包需要）；`SetFootLockOffsets` 在移动 / 旋转平台上的修正；ALS 分支在不平地面上没有做 PIE 验证。
9. **镜头**：`ALSPlayerCameraManager` / `ALSPlayerCameraBehavior`（第三 / 第一人称、左右肩、镜头曲线、`GetCameraParameters`、`ViewMode`）。完全没学。
10. **通知**：脚步声（`ALSAnimNotifyFootstep`，按物理表面）、镜头震动、`ALSNotifyStateEarlyBlendOut`、`ALSNotifyStateMovementAction`、`ALSAnimNotifyGroundedEntryState`。
11. **联机**：所有 `Server_*` / `Multicast_*` / `OnRep_*`、布娃娃位置同步、自定义 CMC 的保存移动。完全没做。
12. **AI 与调试**：`ALSAIController` 及两个 BT 任务、`ALSDebugComponent`、叠加状态切换 UI。

### 7.11 读图：从 ALS_AnimBP 的图本身取事实（2026-11-13）

§7.1–7.10 的 ALS 知识来自 C++ 源码和一份只有标题的图导出；图里的节点、连线、引脚绑定和参数一直是猜的。插件新增两个函数后可以直接读：
`AnimBuildGraphLibrary.list_graph_nodes(蓝图)` 给出所有图（含状态机、状态、过渡规则）的全部节点，`describe_node(节点)` 给出节点的类、标题、
自身属性（anim node 结构体、过渡设置）、引脚默认值与连线，以及 **Binding 子对象里的属性访问绑定**（`Alpha <= VelocityBlend.F` 这类，从引脚上看不到）。
ALS_AnimBP 共 2080 个节点。**默认值为 0 的字段不会被导出**（例如 BlendDepth = 0），读摘要时要记住。

读出来之后，之前「重建」的几块都和原版不一样：

| 块 | 之前的做法 | 图里的做法 | 改后实测 |
|---|---|---|---|
| 起步加性（Locomotion Detail） | 1 倍速，从 0 播，淡入淡出各约 0.1 s | Run Start 从 0.15 s、Walk→Run 从 0.1 s、Pivot 从 0.25 s，均 **1.25 倍速**；局部空间 Apply Additive，权重 = VelocityBlend 四向归一；进 0.1 s（惯性化）出 0.2 s | 前倾峰值的时刻与原版重合（都在 0.27 s）；峰值 39° 对 35° |
| 倾斜加性的权重 | 恒为 1 | `Alpha = 曲线 W_Gait − 1`，钳到 **0.5..1**，上升 20 / s、下降 1 / s：走路只有一半倾斜 | 起步前段前倾 +27.5° → +25.7°（原版 +20.7°，仍偏多） |
| Pivot | 没有 | Directional States 的 F↔B、L↔R 过渡发 `Pivot` 通知；速度 < 200 时 `bPivot` 置位 0.1 s，播起步加性的 Pivot 段 | 已接，未单独验证 |
| 空中（Main Movement States） | 一个按竖直速度混合上升 / 下落循环的 BlendSpace | Jump：按**后脚**选起跳片段（左 / 右脚，走 / 跑两个版本按速度 200..500 混合，播放率 1.2..1.5）→ 0.2 s 进跳跃循环 → 1 s 进空中挣扎；Fall（没起跳就离地）：下落循环 → 快速下落（0..−1000）→ 挣扎（−500..−3000）；两者都叠空中倾斜加性，并按 `LandPrediction` 混向落地姿势 | 与原版的差距（盆骨 + 双脚相对胶囊，均方根）：跑下高台 50.0 → 17.0 cm，松手落下 20.8 → 14.1 cm，四次跳跃 12–31 cm |
| 落地 | 落地片段对 idle 做成加性，按下落速度加权 | 无输入：**整段落地片段**（轻 / 重按 \|下落速度\| 500..1000），播完 0.8 s 混回；有输入：落地加性 × 0.5（Land Movement） | 同上 |
| 朝镜头看（AimOffsetBehaviors） | 程序化：脊柱 1/3 + 颈头 2/3 的偏航 | 网格空间加性：三条扫动片段（上 / 平 / 下）组成的 BlendSpace，X = 平滑后的俯仰，**时间 = 偏航**（0.5 正前，0 最左，1 最右）；超过 ±130° 后保持所在一侧跨过 ±180°，换边经 0.5 过渡约 1 s；速度方向模式下看向输入方向 | 视线路线、原地转身路线通过；换边不限速时肩线一帧跳 35°，限速后 0 次 |
| Aiming 模式的原地旋转 | 没有 | 瞄准偏差超过 ±50° 时循环播 `Rotate_L90 / R90`，播放率和 `RotationAmount` 同乘 `RotateRate`（镜头角速度 90..270 → 1.15..3）；标志清掉后**把当前这一圈播完**；移动时角色朝向直追镜头（1000 / 20），站立时落后不超过 100° | 三次转向后与镜头的偏差 0 / +6..19 / +6..19°，原版 −9 / +3 / +17° |
| 分层（LayerBleding） | 手臂的网格空间一路用网格空间加性；脊柱混合深度 5；没有手指层 | 手臂两路都用**局部空间**加性（一个姿势喂 MS、LS 两层）；脊柱深度 **3**；骨盆层排除两条大腿；最后一层手指（`Hand_L / _R`）；每个部位有自己的 Slot | 抱箱：手离姿势 3.2 / 7.7 cm（走 / 跑），原版 3.6 / 8.1 |
| 叠加状态（OverlayLayer） | 搭建时定死一个姿势的一帧 | 每个状态是一张姿势表：第 0 帧站、0.04 s 帧移动（按 W_Gait）、0.08 s 帧蹲；状态之间 0.2 s 切换；默认状态是 `StanceVariation_Normal`（曲线全 1，不削弱运动）| `--overlays auto` 搭出 13 个状态，E 键切换；各帧的 `Layering_*` 采样成表，运行时按同样的权重混合 |
| 手部 IK（HandIK 层） | 没有 | TwoBoneIK `hand_l` → 虚拟骨 `VB RHS_ik_hand_l`，Alpha = `Enable_HandIK_L × Layering_Arm_L` | 不用虚拟骨的等价做法：`ik_hand_gun` 复制到右手，`ik_hand_l`（其子骨，经手指那层取叠加姿势）就是左手该在的位置。抱箱时两手间距偏差 1.7 / 3.7 cm |

**从图里读到、还没做的：**

- **停步不靠停步片段。** `(N) Stop` 状态：Pre-Stop 保持循环姿势 → 按 `Feet_Position` 曲线：有脚着地（\|FP\| ≥ 0.5）就锁那只脚、姿势不变；两脚都在空中则 0.1 s 混到「落脚姿势」——
  **走路循环的某一帧**（`Walk_F @0.133`、`LF @0.2`、`RF @0.233` …，按 VelocityBlend 四向混合）并锁脚。`Stop_L/R_Down` 只是进入状态时通知触发的叠加过渡。
  也就是说没有停步片段的包（GASP）同样能按 ALS 的方式停：给循环副本生成 `Feet_Position`，从走路循环的着地区间取落脚帧。这是 GASP 包跳跃路线仍偶发不过的那一块。
  **试过一个简化版并撤回为可选项**（`--plant-stop`）：停下时 0.1 s 混到走路循环着地区间中点那一帧的**整身**姿势，不锁脚。GASP 包反而变差
  （跑：盆骨跳变 0 → 5；横移：脚瞬移 1 → 11；弯道由过变不过）。ALS 只把这一帧混到腿上（Layered blend per bone）并且锁脚，少了这两样不成立。
- Jump Loop / Fall 进入的惯性化时长（0.1 / 0.75 s）：我们的 InAir 是一个状态，进入统一 0.2 s。
- 武器类叠加状态（Rifle / Pistol / Bow：瞄准扫动、Relaxed↔Ready、`OverlayOverrideState`）只当作姿势表用了，自己的状态机没做；右手 IK、`SecondaryMotion` 加性（× 0.75）没做。
- `DiagonalScaleAmount`（斜向时缩放 `ik_foot_root`）、冲刺冲量（`Sprint_F_Impulse` 按前向加速度混入）。

**判据：** `judge_air`（空中到落地后 0.8 s，盆骨和双脚相对胶囊与参考逐时刻比，对左右脚镜像不敏感——哪只脚起跳取决于起跳时的步相；
高度用「胶囊相对自己起点的升高」换算，否则两个角色胶囊半高不同会带进 42 cm 的常数差；窗口只取起跳后 0.25 s 到落地：
原版角色自己的两次录制在这段只差 0.3–2.5 cm，一旦把起跳头 0.25 s（取决于起跳时的步相）或落地后的几步算进去就差到 34 cm。
新版本 5.7–11.3 cm，加空中状态之前的版本 19.5–33 cm，阈值 12 cm）、`judge_turn_like`（Aiming 模式的转向与参考的终点朝向比，
原版自己就停在偏离镜头几度到二十几度的位置）、叠加判据里加了两手间距。新路线 `--action fall | drop`，`--turn --rotation-mode aiming`。

§7.10 的清单相应更新：1（叠加状态）已做到可切换的姿势表；2（分层剩余）做了手指层和左手 IK；3（Aiming）做了旋转模式、原地旋转和瞄准偏移；
4（Pivot / 起步细节）、5（空中细节）已做。6–12 未动。

### 7.12 剩下的 ALS 套件：镜头、通知、联机、AI、调试、武器子状态（2026-11-14 PIE 验证）

§7.10 的 6–12 和 §7.11 末尾「读到没做」的大部分在这一轮补上。镜头参数、叠加子状态都继续**从参考的图里读**，不再手填。

| 块 | ALS 的做法（出处） | 这里的做法 | PIE 实测 |
|---|---|---|---|
| 镜头（`ALSPlayerCameraManager` + `ALS_PlayerCameraBehavior`） | 镜头管理器每帧：枢轴 = 头与根的中点，按轴分开的滞后（`PivotLagSpeed_XYZ`），再加枢轴偏移和镜头偏移；参数是**镜头行为 AnimBP 里 Modify Curve 写的曲线**，按旋转模式（状态机三个状态）× 姿态 × 步态（Blend Poses by enum）选，布娃娃一组覆盖；r=15 的球形扫掠防穿墙；第一人称用 `FP_Camera` | `intake/camera_states.py` 读镜头行为图的摘要，按图里的连线（结果 ← RotationLagSpeed ← 姿态混合 ← PivotOffset_Z ← 步态混合 ← 六条曲线）展开成 20 组参数（`Looking_Stand_Run` 这类键）；`AAnimBuildALSCameraManager` 按同样的算法用；T 换肩（Y 偏移取反），V 第一 / 第三人称 | 跑动时镜头在身后 340–349 cm；换肩 +75 → −75 cm；第一人称权重 1.0、离头 14 cm；站在 2 m 台子前，镜头被扫掠挡住（50 帧） |
| 速度方向模式的镜头 | Velocity Direction 状态的六组 `CameraOffset_Y` 全是 0：**居中**，只有 Looking / Aiming 有肩位 | 照搬 | 所以镜头路线要切到 Looking 模式才测得到换肩 |
| 脚步声（`ALSAnimNotifyFootstep`） | 每个循环片段在落脚帧有通知；通知里向下打射线，按物理表面查表播声音、贴脚印 | 搭建时在每个循环副本的每次落脚处加 `AnimBuildFootstepNotify`（轨道 `Footsteps`）；混合空间改成**只触发权重最高的样本**（否则一步响几次）；声音、脚印材质用包里的 `Footstep_Cue`、`M_DecalFootprint` | 走 1.7–2.0 步 / s，跑 2.3–3.0 步 / s |
| 落脚时刻 | — | 起初用 FootLock 的判据（脚低且几乎不动）。**跑步的脚从来不「几乎不动」**，ALS 包的跑步循环一个通知都没有。改成「脚进入自己最低的 10% 高度的那一帧」 | 修好前跑步 0 步 / s |
| 移动平台上的攀爬（`MantleLedgeLS`） | 目标存成台子组件的局部变换，每帧随台子走 | 同样；`Server_` / `Multicast_MantleStart` 带上台子组件 | 台子在攀爬中平移 150 cm：两个包都落在移动后的台面上，胶囊最快 74–252 cm/s，不瞬移 |
| 蹲姿步态（`MovementSettings`） | 蹲：走 150、跑 200，没有冲刺 | `CrouchRunRatio = 200/150` | 蹲跑 201 cm/s（循环 150）；GASP 包 300（循环 225） |
| 武器类叠加的子状态 | Rifle / Pistol / Bow 的姿势表每张有 Relaxed / Ready / Aiming 三套帧（Rifle：0 / 0.04 / 0.21 …），Aiming 叠网格空间的瞄准扫动（时间 = 俯仰），Ready 3 s 后回 Relaxed；`SecondaryMotion` 加性 × 0.75（瞄准时 0.5） | `intake/overlay_layout.py` 从图里读出每个状态的三套帧和扫动片段，`--overlay-layout` 交给搭建；状态名用参考的（`Rifle`，不是表名 `M4A1`） | Rifle 状态瞄准：Aiming 子状态权重 1、SecondaryMotion 0.5；瞄准转向与原版的偏差同前（0 / +17 / +17°，原版 −9 / +3 / +17°） |
| 右手 IK（HandIK 层的第二个 TwoBoneIK） | `hand_r` → 虚拟骨 `VB LHS_ik_hand_r`（从左手看的 `ik_hand_r`），Alpha = `Enable_HandIK_R × Layering_Arm_R`；**只有 Barrel、Bow 的表用到，Barrel 只在蹲姿那一帧打开** | 包的骨架不归我们改，加不了虚拟骨；姿势表的一帧是静止姿势，偏移是常数：搭建时逐帧量出（`get_bone_pose_for_time` 沿骨链合成组件空间），`OverlayHandIKR` 表按和层权重同样的方式混合成 `HandIKROffset`，作为 hand_l 骨骼空间里的 IK 目标，放在左手 IK 之后 | Barrel 蹲姿：右手 IK 权重 1，两手间距 51.3 cm（表里 51.8）。站立 / 跑动时 ALS 自己也不开：Barrel 跑动时手离姿势 20.8 cm，**原版角色 20.7 cm** |
| AI（`ALSAIController` + 两个 BT 任务） | 在可达范围内随机取点、MoveTo、等一会再取 | `AAnimBuildALSAIController`：同样的随机取点；**有导航系统但没有 NavMesh 数据时，寻路请求每次立即失败**，那时改成直线走过去 | 修好前 NPC 原地不动；修好后 10 秒内走开 880–1270 cm，动画状态 Idle / Moving |
| 调试（`ALSDebugComponent`） | HUD 文本、射线 | `UAnimBuildALSDebugComponent`：1 键 HUD、2 键射线 | HUD：`Mode LookingDirection | Gait Running …` |
| 联机 | 所有输入经 `Server_*`，动作经 `Multicast_*`，`OnRep_OverlayState`，布娃娃起身位置以服务器为准 | 同样的划分（`Server_SetDesiredGait / RotationMode / OverlayIndex`、`Multicast_PlayRoll / RagdollStart / RagdollEnd / MantleStart`，`ReplicatedControlRotation` 给模拟代理用） | 见下 |

**联机怎么测，和测出来的两个坑。** `build/net_test.py` 开 PIE 监听服务器 + 1 个客户端（一个进程两个世界），在客户端世界里驱动自己的角色，读服务器世界里同一个角色。

1. **编辑器 Python 调用的函数会在原地执行 Actor 的 Server RPC**（编辑器脚本执行保护 `GAllowActorScriptExecutionInEditor`）。所以用 Python 直接调 `set_rotation_mode` 测联机，客户端自己变了、服务器永远收不到——而且 `SetOverlayIndex → Server_SetOverlayIndex → SetOverlayIndex …` 在原地执行时**无限递归，编辑器栈溢出崩溃**。放进编辑器 tick 回调里一样（回调也是 Python 发起的）。
   - 修：`Server_*_Implementation` 直接设值，不再回调公开的 setter（真实客户端里不会原地执行，但这个写法本来就该避免）。
   - 测法改成**按键**：插件新增 `AnimBuildGraphLibrary.inject_key(控制器, 键, 按下)`，把按键事件放进客户端控制器的输入队列，绑定在游戏自己的输入 tick 里触发，和玩家按键一样走 RPC。
2. PIE 的联机设置（`LevelEditorPlaySettings` 的网络模式、客户端数）对 Python 是私有的，`set` 控制台命令也改不了：插件新增 `set_play_net_mode(模式, 人数)`，返回旧值，测完还原。

**联机结果（`AlsQ16`）：** Q 切旋转模式、按住 Alt 走、E 换叠加状态、转镜头 90°、R 布娃娃，五项在客户端和服务器上一致（服务器的动画状态也进了 Ragdoll）；服务器自己的角色在客户端是模拟代理，动画图在跑。
没测：客户端预测下的步态 / 旋转模式切换（ALS 用自定义 CMC 的保存移动，这里没做），丢包、高延迟。

**最后一起验证（ALS 包 `AlsQ16`、GASP 包 `AlsH7`）：**

| | ALS 包 | GASP 包 |
|---|---|---|
| 常规 10 条（跑 / 走 / 横移 / 跳 / 原地转 / 弯道 / 朝镜头 / 转身采集 / 起停变向 / 转身后起跑） | 10 / 10 | 6 / 10：跳跃（停步脚瞬移）、弯道、起停变向、转身后起跑（侧倾，包里没有倾斜姿势；弯道两次分别 4.4° 过、5.8° 不过，阈值 4°） |
| 动作（蹲、翻滚、低台、高台、布娃娃、两种抓台沿、移动台子） | 8 / 8（翻滚一次有 1 次肩线跳变，重跑通过） | 蹲、低台、高台、抓台沿、移动台子通过；包里没有翻滚片段 |
| 跑下高台 / 松手落下 | 通过（落下 10.8 cm，阈值 12） | — |
| Aiming 转向（Rifle 状态） | 通过 | — |
| 叠加：Box 走 / 跑、Barrel 走 / 跑 | 手离姿势 3.7 / 8.0 cm（原版 3.6 / 8.1），Barrel 9.9 / 20.8（原版 — / 20.7） | 包里没有姿势表 |
| 镜头、脚步 + AI | 通过 | 通过（跑 3.0 步 / s） |
| 联机 | 通过 | — |

叠加判据改为：给了参考录制时，和参考自己的数比（多 3 cm 以内），而不是固定的盆骨高度 15%——原版角色抱桶跑就超过那个固定值。

**测试本身的修正（这一轮踩到的）：**
- 镜头路线：1 m 台子挡不住 158 cm 高的镜头，改站在 2 m 台子前。
- 移动台子路线：approach 途中的截图（HighResShot 卡 ~0.4 s）让 GASP 角色一帧走完 1.3 m、来不及转向台子，向前的攀爬射线打空。截图挪到攀爬中。
- 连续性判据：骨盆相对胶囊的位移改在**胶囊自己的坐标系**里算。蹲着侧向起步时角色 0.15 s 转 90°，偏在胶囊前方的骨盆随之刚性甩动，以前被算成 12 次「骨盆跳变」。
- 蹲姿判据：期望速度按 ALS 的蹲跑（循环速度 × 200 / 150）。
- UBT：同一引擎的另一个编辑器开着 Live Coding 时，构建会被拒（互斥量按引擎的 `UnrealEditor.exe` 路径命名，不分工程）。只编本工程插件时加 `-NoHotReloadFromIDE`。
- 编辑器里从 Python 调 `NavigationSystemV1.get_navigation_system(world)` 会触发引擎 ensure，栈回溯让编辑器卡 2 分钟以上。

§7.10 清单对照：6（移动模型）只做了蹲姿速度；7（攀爬剩余）做了移动平台，按叠加状态选攀爬片段没做；9（镜头）、10（脚步通知；镜头震动通知有类，没接到片段上）、11（联机）、12（AI、调试）已做。
仍未做：`DiagonalScaleAmount`、冲刺冲量、ALS 停步的「落脚帧 + 锁脚」（GASP 包跳跃路线仍不过）、按叠加状态选攀爬片段、`ALSNotifyStateEarlyBlendOut` / `MovementAction` 等通知状态、自定义 CMC 的保存移动（客户端预测下的步态 / 旋转模式切换）。

### 7.13 最后几步：动作规则、按叠加状态选片段、冲刺冲量、斜向缩放、客户端预测（2026-11-14 PIE 验证）

§7.12 末尾列的「仍未做」，除停步外都在这一轮从 ALS 的资产里读出来并做了。新读的来源有三处，都不是 C++：

1. **ALS 的动作蒙太奇上的通知状态**（编辑器里 `AnimationLibrary.get_animation_notify_events` 读）。intake 只记了序列的通知名，蒙太奇上的规则以前没看到：
   - `ALSNotifyStateMovementAction`：动作的「状态窗」比蒙太奇短——翻滚 0.93 / 1.5 s、起身 1.16 / 1.5 s、低攀爬 0.93 / 1.5 s、高攀爬 1.77 / 2.67 s。窗一过，角色就算回到正常移动，蒙太奇的尾巴还在混出。我们以前把整段蒙太奇都当作动作。
   - `ALSNotifyStateEarlyBlendOut`：攀爬从 1.0 s（2 m 的从 2.14 s）起，只要在空中、蹲下或者有移动输入，就 0.35 s（0.4 s）停掉蒙太奇。
   - `ALSNotifyStateOverlayOverride`：动作期间叠加层换成「覆盖帧」（1 攀爬、2 翻滚、3 起身）。
2. **ALS_CharacterBP / MantleComponent 的蓝图函数**（图读取器）：`GetMantleAsset`、`GetRollAnimation`、`GetGetUpAnimation` 都是「按叠加状态 Switch → 变量」。读出来发现变体大多是**同一个序列**：1 m 攀爬的 Default / 2H / RH / Box 都播 `Mantle_1m_RH`，只有 LH（火把、桶、弓、受伤）是另一个片段；翻滚、起身的变体序列全一样。真正的差别是蒙太奇上的叠加覆盖号。
3. **ALS_AnimBP 叠加层里每个状态的覆盖帧**：`Blend Poses by int (OverlayOverrideState)`，每个覆盖是姿势表的一帧，有的再经 Modify Curve 改层权重（抱箱攀爬：`Spine_Add / Head_Add` 0.5；步枪翻滚：两臂 `_Add` 0）。默认、男 / 女、受伤、绑手、桶没有覆盖。

| 块 | ALS | 这里 | PIE 实测 |
|---|---|---|---|
| 动作规则 | 上面的通知状态 | `intake/action_rules.py` 读两个蓝图的摘要 + 蒙太奇的通知状态，写 `action_rules.json`；`build_als.py --action-rules` 按本包片段长度换算成 `ActionRules`（结束时刻、提前混出的起点 / 时长 / 条件） | 翻滚的 Roll 状态 0.80 s（0.93 / 1.15），之后蒙太奇再播 0.28 s，角色已回到 Moving_Run |
| 按叠加状态选片段 | `GetMantleAsset` 等 | 每个叠加状态一条 `ActionVariants["MantleLow.Torch"]`（蒙太奇 + 覆盖号）；本包里有同名序列的变体才另做蒙太奇（ALS 包：`MantleLow_LH`） | 拿火把低攀爬播 `AM_..._MantleLow_LH`、覆盖 1；拿步枪翻滚覆盖 2；默认状态不变 |
| 叠加覆盖帧 | 上面的 Blend Poses by int | `overlay_layout.py` 读出每个状态的覆盖帧时刻和改写的曲线；图里每个状态加一个 Blend Poses by int（`OverlayOverrideIndex`），层权重表另存三帧 | 见上一行 |
| 冲刺冲量 | `Sprint_F` 与 `Sprint_F_Impulse` 按 `RelativeAccelerationAmount.X` Two Way Blend | 第二个前向混合空间（冲刺样本换成冲量片段），与原前向按 `SprintImpulseAlpha` 混合——两者只在冲刺样本不同，等价于 ALS 把 Two Way Blend 放在冲刺上 | 起冲刺时权重到 1.0 |
| 斜向缩放 | `ik_foot_root` 组件空间加性缩放 (1.4, 1.4, 1)，权重 = 曲线(\|F+B\|)（三角形，0.5 处为 1） | 同样的节点放在锁脚之前，权重乘「在地面且在移动」 | 横移路线最大 0.65；各路线结果不变 |
| 脚步通知 | 包里循环片段自带 `ALSAnimNotifyFootstep`（作者定的时刻、哪只脚） | 副本保留了包的通知，加上我们的就**每步响两次**。现在用包的时刻和脚替换成我们的；包里没有时才按脚的高度找 | ALS 包 20 个循环改用包的时刻；步频不变 |
| 镜头震动 | 冲刺片段上的 `ALSAnimNotifyCameraShake` | 副本保留了它，对任何 Pawn 都生效：不用另做 | — |
| 客户端预测 | `UALSCharacterMovementComponent`：保存的移动带「设置变了」标记 + RPC 发允许的步态，最大速度在移动模拟里设 | `UAnimBuildALSMovementComponent`：允许的步态直接放进每个保存移动的两个自定义压缩位（不用 RPC），速度 / 加速度 / 制动 / 摩擦都在移动里按角色的移动模型算；修正次数自己计 | 150 ms 延迟下跑 → 冲刺 → 走：客户端被服务器修正 **24 次 → 0 次**（两个包都 0） |

**测法补充：** 联机测试加了一步「带 150 ms 延迟移动并切步态」，修正次数从日志数（`p.NetShowCorrections`）。没有延迟时旧版本也只有 1 次——步态 RPC 立刻到，问题被藏住。

**最后一起验证（ALS 包 `AlsQ17`、GASP 包 `AlsH8`）：** ALS 包常规 10 / 10（朝镜头一次出现 1 帧骨盆跳变，重跑两次通过），动作 8 / 8，跑下高台 / 松手落下、Box / Barrel、Rifle 瞄准转向、镜头、脚步 + AI、联机全过；GASP 包常规 6 / 10（跳跃、转身采集、起停变向、转身后起跑，同前），动作、镜头、脚步 + AI、联机通过（没有叠加状态的那一步跳过）。

**仍然没做：ALS 的停步。** `(N) Stop`：有脚着地就锁那只脚、保持姿势；两脚都在空中就 0.1 s 把腿（只腿）混到走路循环的落脚帧并锁脚，之后靠动态过渡片段把脚迈回待机。GASP 包没有过渡片段，锁住的脚回不来；不锁、只混整身的简化版上一轮试过，反而更差。要做需要先给没有过渡片段的包造一个「迈步回位」，这是方法之外的东西，没有在这一轮做。

### 7.14 停步与手持道具：方法论的最后两步（2026-11-15 PIE 验证）

**停步（ALS `(N) Stop`，没有停步片段的包）。** 先查 GASP 包跳跃路线的脚瞬移到底在哪：停步那一刻右脚连续 3 帧 1800 cm/s。原因不在状态机：我们的 Moving → Idle 要等速度低于 150 才走，瞬移发生在这之前——GASP 包刹车约 0.15 s，步幅（StrideBlend）和步态（GaitBlend）跟着速度在 3 帧里塌到待机。ALS 的刹车慢得多，看不出来，但它的 Pre-Stop 本来就是「保持移动姿势」。
做法：没有停步片段时（`bStopHold`），从松开输入那一刻起保持步幅、步态，播放率为 0（姿势停在原地，不跟着速度塌），锁住较低的那只脚（作为它的 FootLock 曲线）；角色不再移动、状态机向待机混合时，锁在 `StopReleaseTime`（ALS 的 Stop → Not Moving，0.3 s）内放开。
结果：GASP 包跳跃路线的脚瞬移 14 → 5，连续性判据通过，着地时的脚跳变 3 帧 → 0；该路线仍有一项「右脚不交替着地 / 摆动」不过，这一项在加停步之前（AlsH8）就不过，与停步无关。
**没做的部分：** ALS 两脚都在空中时「把腿混到走路循环的落脚帧再锁」（Plant 分支）。现在总是锁较低的那只脚；之后的「迈步回位」也没有（ALS 靠动态过渡片段，GASP 包没有）。

**手持道具（ALS `AttachToHand`）。** `ALS_CharacterBP` 的 `OnUpdateHeldObject` 按叠加状态挂道具：桶 / 火把 / 弓在左手，箱子 / 望远镜 / 步枪 / 手枪在右手；静态网格或骨骼网格（弓带自己的动画蓝图）。挂点是虚拟骨 `VB LHS / RHS_ik_hand_gun`——从持握的手看过去的 `ik_hand_gun`。
做法：`action_rules.py` 从蓝图摘要读出每个状态的道具；挂到手上，相对变换取姿势表站立帧里 `ik_hand_gun` 相对手的变换（与右手 IK 同样，用表里的静止帧代替虚拟骨）；切换叠加状态、开始时更新，布娃娃时清掉，起身后挂回。
**判据：** `build/held_check.py --ref-level` 让 ALS 原版角色进同一个状态，比较道具根在持握手坐标系里的位置。8 个状态全部同一只手，偏差 0.0–0.1 cm。（先写的「两手中点」判据不对：ALS 的桶是左手扛在肩上，不在两手之间。）
**没做：** 弓弦随拉弓曲线动（ALS 用 `Enable_SpineRotation` 驱动 `Bow_AnimBP` 的 `Draw` 变量）。

**测试本身的修正：**
- 翻滚、松手落下、跑下高台三条路线的截图挪出被测时段：HighResShot 卡编辑器约 0.4 s，落在翻滚里跳过最低帧，落在空中截断飞行。翻滚判据改为按蒙太奇自己的位置判动作在哪结束（卡顿后的那一个样本还显示上一帧的动画状态，不算）。
- 原地转身路线 90° → −90° 恰好是 180°，是平局：第一次转到 92.5° 时角色会绕远路，ALS 自己的判断也一样。试过改成 −80°，ALS 原版角色反而不过（它的 180° 转身在窗口内停不到 15° 以内），所以路线不改，这种结果按平局看待。
- 松手落下在这一轮会话里两个版本都在阈值边上（AlsQ17 12.7、AlsQ18 13.1，阈值 12；上一轮 10.7），配置相同，属于会话间波动。

**最后一起验证（ALS 包 `AlsQ18`、GASP 包 `AlsH9`）：** ALS 包常规 10 条：9 条通过，原地转身遇到上面的平局；动作 8 / 8（翻滚按新判据通过）；Box / Barrel、Rifle 瞄准转向、动作变体、冲刺冲量、镜头、脚步 + AI、手持道具（对原版 0.1 cm 内）、联机（延迟下修正 0 次）通过；跑下高台通过，松手落下 13.1 cm 边缘不过。GASP 包常规 6 / 10（跳跃、转身采集、起停变向、转身后起跑，原因同前），动作、镜头、脚步 + AI、联机通过，停步的脚跳变 0。

至此 §7.10 清单里的 12 项全部学过并做到可验证；仍不完整的是上面写明的几处（Plant 分支与迈步回位、弓弦、起步前倾多 3–7°、GASP 包的倾斜姿势）。

### 7.15 人工验收反馈的三处修复：叠加层与蒙太奇的先后、叠加层的蹲姿、脚印方向（2026-11-16 PIE 验证）

人工验收报了三件事：①弓、箱子、绑手等姿态在转身、瞄准转身时和姿态冲突，手和道具位置怪；②各姿态下蹲时先蹲下、再切到姿态；③脚印方向固定，人物转身后不跟着转。

**① 慢速打开 ALS 的蒙太奇才看出来的顺序问题。** ALS 的所有动作蒙太奇（翻滚、攀爬、起身）只有一条 `BaseLayer` 槽轨道（读 ALS 的 18 个蒙太奇资产确认），原地转身 / 原地旋转在基础层里的 `(N) Turn/Rotate` 槽。两种槽都在叠加层分层**之前**，所以姿势表、手、道具始终盖在它们上面。我们的槽在分层**之后**：原地转身、瞄准时的原地旋转、蹲起过渡片段一播放，就把叠加层整个盖掉；左手 IK 还在，去找片段里的 IK 辅助骨，于是手跑到奇怪的位置，片段一结束又跳回来。改法：槽放到分层之前。
**② ALS 的叠加层按基础姿势的 `BasePose_CLF` 曲线混合蹲姿帧**（叠加层图里每个状态的 Blend Multi），蹲起过渡片段自带这条曲线，叠加层随片段逐帧蹲下。我们用的是 `CrouchAlpha`（等姿态片段混入后才开始变），身体先蹲、叠加层后切——正是反馈里的现象。改法：叠加层的蹲姿帧、蹲姿瞄准扫动、分层用的基础姿势都改按 `OverlayCrouchAlpha` = `BasePose_CLF` 曲线（姿势里没有这条曲线时退回 `CrouchAlpha`）。
**③ ALS 的脚印** = 脚骨骼的旋转 + 脚步表的旋转偏移，位置偏移在角色坐标系里，左右脚由通知上的镜像开关区分。我们用的是地面法线的固定朝向。改法：照 ALS 写；替换包里的脚步通知时把它的镜像开关带过来；`build_character.py --footstep-table` 从 ALS 的 `FootstepDataTable` 读尺寸、偏移、存在时间。

**判据（都对照 ALS 原版角色）：**
- `build/compare_hands.py`：同一路线、同一叠加状态，原版和我们的双手（手臂链末端 `middle_03_l / _r`）相对盆骨的位置逐帧比较。瞄准路线要换到**镜头坐标系**比：ALS 的身体在瞄准时可以落后镜头 40°，靠瞄准偏移把手臂转向镜头；我们的身体转得更近（约 10°），角色坐标系里会差一个身体角度，那不是姿势的差别。
- `build/footprint_check.py`：走一段、转 90° 再走，读地上的脚印贴花，两段的朝向应差约 90°。脚印只存在几秒，在拐角和终点分两次读；只算自己路线上的（AI 角色也留脚印）。

| 路线（95 百分位，对照原版） | 修前 AlsQ18 | 修后 AlsQ19 |
|---|---|---|
| Box 原地转身 / 瞄准转身 / 蹲 | 56 / 50 / 78 cm | 16 / 8.5 / 24 cm |
| Rifle 原地转身 / 蹲 | 62 / 70 cm | 8.0 / 20 cm |
| Rifle 瞄准转身（镜头坐标系） | 95 cm（中位 3.6） | 23 cm（中位 5.9） |
| Bow 原地转身 / 瞄准转身（镜头坐标系） | 12 / 114 cm | 7.4 / 51 cm（中位 3.5） |
| 脚印两段的朝向差 | 0°（固定） | 88° |

**仍有的差别：** 镜头一帧跳 80° 后的 0.2–0.5 s 里，ALS 的手臂几乎立刻指向镜头，我们的慢半拍（瞄准平滑速度两边都是 10，差在瞄准偏移的施加方式，没有查完）；Bow 蹲姿 95 百分位 28 cm 没变（中位 8.4 → 5.7）。

**测试本身的修正：** 连续性判据不再统计超过 50 ms 的帧（以前只排除 > 0.1 s）：机器上同时开着三个编辑器时翻滚里出现 63–88 ms 的帧，一帧 500°/s 的翻滚就被记成 59° 的「肩线跳变」和 12 cm 的「骨盆跳变」；按 50 ms 重判，修前修后的翻滚都通过。

**回归（AlsQ19）：** 常规 10 条 9 条通过（原地转身仍是 180° 平局那条）；动作 8 / 8（翻滚按新判据）；跑下高台、松手落下（10.4 cm）、Box 走 / 跑（3.7 / 8.0 cm，原版 3.6 / 8.1）、手持道具（对原版 0.1 cm 内）、联机通过。

### 7.16 蹲姿瞄准转身先站起：缺了 ALS 的 (CLF) Rotate（2026-11-17 PIE 验证）

**人工反馈：** 下蹲后转视角，会先站起转身再蹲下，和原版不一致。
**复现**（`build/crouch_turn_probe.py`：蹲下、转镜头 90°，逐帧记录盆骨 / 头高于脚的高度、朝向和蒙太奇，原版和我们同样跑）：
- 朝镜头模式（Looking Direction）下蹲着原地转身，两边一致（我们的盆骨 22–33 cm，原版 22–32 cm），默认、箱子、绑手状态都一样；速度方向模式下两边都不转身。
- **瞄准模式（按住右键）下**，我们转身时盆骨升到 83 cm、头升到 152 cm——整个人站起来转，原版保持蹲姿（盆骨 28–36 cm）。

**原因：** ALS 的蹲姿状态机有自己的 `(CLF) Rotate Left / Right`，播 `ALS_CLF_Rotate_L90 / R90`；我们的原地旋转只挑了站姿的 `ALS_N_Rotate_L90 / R90`，蹲着也播它。
**修复：** 规划器按姿态各挑一组旋转片段（蹲姿的 `rotates_crouch`），动画实例蹲着时用蹲姿那组；包里没有蹲姿旋转片段时退回蹲姿的原地转身片段（绝不播站姿的）。

| 蹲姿瞄准转 90° | 盆骨高于脚 | 头高于脚 |
|---|---|---|
| 修前 AlsQ19 | 83 cm（站起） | 152 cm |
| 修后 AlsQ20，默认 / Box / Rifle | 25–36 cm | 85–94 cm |
| 原版，默认 / Box / Rifle | 28–36 cm | 87–94 cm |

回归（AlsQ20）里跳跃、翻滚、转身后起跑三条这一次不过；它们和蹲姿旋转无关，这次运行的帧比上一轮慢（中位帧长 10–11 ms 对 8–9 ms，超过 50 ms 的帧 35 对 11，机器上同时开着三个编辑器），跳跃的计数与上一轮完全相同（7 次脚瞬移），只是帧数少了、按帧数算的上限跟着变紧。复跑时编辑器被关掉，没有复跑成。

AlsQ21 上翻滚这条判据又误报了一次，原因同上：另一个编辑器在跑时，翻滚中有 46–49 ms 的长帧刚好落在 50 ms 门限以内，读成一次 37° 的"肩部跳变"（ALS 的翻滚每秒转约 750°）。AlsQ19 同样复现，与改动无关。判据的门限改为本次运行中位帧长的 3 倍（夹在 25–50 ms），之后翻滚连跑两次通过，常规 10 条全部通过。

### 7.17 转身时左手不对：手部 IK 要对准 ALS 的虚拟骨骼，不是原始 ik 骨骼（2026-11-17 PIE 验证）

**人工反馈：** 转身时，大部分手持姿态的左手都不对。
**复现**（`build/crouch_turn_probe.py --stand`，站着转镜头 90°，朝镜头模式和瞄准模式各一次，逐帧记录两手掌心的距离）：原版里两手之间的距离在整个转身中**不变**，例如 Box 恒为 52.3 cm；我们的在 50–62 cm 之间摆动，`ik_hand_gun` 离右手 28–36 cm。
**原因：** ALS 的手部 IK 是 TwoBoneIK，目标是虚拟骨骼 `VB RHS_ik_hand_l` / `VB LHS_ik_hand_r`，即"以另一只手为父的 ik 骨骼"。每一帧姿态里，它和另一只手的相对变换都是定值，所以转身、瞄准偏移把身体带走时，左手始终跟着右手；而原始的 `ik_hand_l` / `ik_hand_gun` 是跟着根骨走的，转身时会离手达 22 cm。我们原来让左手去追原始 ik 骨骼（或者用 CopyBone 把它拷过来，但没保持住），转身一带就跑偏。
**修复：** 构建时逐帧测量姿态表里每一帧的"ik 骨骼相对另一只手"的偏移，包括平移和旋转（`hand_offset`，6 个值）。动画实例按叠加层状态和 Relaxed / Ready / Aiming 帧混合这些偏移（`HandIKLOffset / HandIKLRotation`，右手同理）。左手用 TwoBoneIK 对准右手加这个偏移，旋转取自效应器空间，再在骨骼空间叠加旋转，等价于 ALS 的虚拟骨骼。包的骨骼不需要改。

| 站姿转身 90°，两手掌心距离的最小–最大值 | 我们（AlsQ21） | 原版 |
|---|---|---|
| Box（朝镜头 / 瞄准） | 52.3–52.3 / 52.3–52.3 | 52.3–52.3 / 52.3–52.3 |
| Rifle | 30.7 / 20.4 | 30.7 / 20.3 |
| Pistol 2H | 6.4 / 6.6 | 6.5 / 6.5 |
| Bow | 65.0–69.6 / 69.9 | 65.0–69.3 / 69.5 |
| Barrel、Torch、Binoculars、Hands Tied | 与原版相差 ≤ 0.2 cm | — |

双手相对盆骨对原版（95 百分位）：Box 转身从 16.4 降到 6.7 cm，Rifle 转身从 8.0 降到 3.4 cm（通过），Bow 转身持平（7.4 → 7.7 cm）。蹲下路线的中位值都下降了（Box 8.4 → 3.9 cm），95 百分位仍在 14–25 cm。这是蹲下过程中的时机差，两手的相对距离一直是对的。
