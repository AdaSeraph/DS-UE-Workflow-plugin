# ALS ↔ GASP 映射表 — 哪些被 Motion Matching 取代，哪些必须保留

> **Sources (read 2026-11-03).** ALS V4 C++: `PanicPetal/ALS-Community` @ `d044fcd`
> (`Source/ALSV4_CPP/Public/Library/ALSCharacterEnumLibrary.h`). ALS-Refactored:
> `Sixze/ALS-Refactored` @ `b754d6f0` (`Source/ALS/Public/Utility/AlsConstants.h`,
> `Private/Utility/AlsGameplayTags.cpp`, `Public/AlsAnimationInstance.h`). GASP enums:
> [`distilled.md`](distilled.md) §2. Fusions: `PolygonHive/GASPALS` @ `a6d3812`,
> `SAM-tak/GASP-ALS-R` @ `a227dfe` ([`community-ports.md`](community-ports.md)).
> Every name below was read from those files; nothing was filled in from memory.

## 1. 状态模型对照

| 维度 | ALS V4（`EALS*` 枚举） | ALS-Refactored（GameplayTag） | GASP（`E_*` 枚举） | GASP-ALS-R |
|---|---|---|---|---|
| 运动大类 | `EALSMovementState`: None, Grounded, InAir, Mantling, Ragdoll | `Als.LocomotionMode.Grounded/InAir` + `Als.LocomotionAction.*` | `E_MovementMode`: OnGround, InAir, Sliding, Traversing | Mover **Mode**（Walking/Falling/Sliding/Traversal/Ragdolling） |
| 是否在动 | （由速度推导） | （由速度推导） | `E_MovementState`: Moving, Idle | 同 GASP |
| 步态 | `EALSGait`: Walking, Running, Sprinting | `Als.Gait.Walking/Running/Sprinting` | `E_Gait`: Walk, Run, Sprint | Tag + `FGarMover{Walking,Running,Sprinting}Modifier` |
| 姿态 | `EALSStance`: Standing, Crouching | `Als.Stance.Standing/Crouching` | `E_Stance`: Stand, Crouch | Tag + Standing/Crouching/**Lying** Modifier |
| 旋转模式 | `EALSRotationMode`: VelocityDirection, LookingDirection, Aiming | `Als.RotationMode.VelocityDirection/ViewDirection/Aiming` | `E_RotationMode`: OrientToMovement, Strafe, Aim | Tag + VelocityDirection/ViewDirection/Aiming Modifier |
| 视角 | `EALSViewMode`: ThirdPerson, FirstPerson | `Als.ViewMode.*` | （相机系统负责） | `GarCamera` |
| 动作 | `EALSMovementAction`: None, LowMantle, HighMantle, Rolling, GettingUp | `Als.LocomotionAction.Mantling/Ragdolling/GettingUp/Rolling` | `E_TraversalActionType`: Vault, Hurdle, Mantle | GAS 能力 `UGarGameplayAbility_{Traversal,Rolling,Ragdolling,Sliding}` |
| Overlay | `EALSOverlayState`: Default, Masculine, Feminine, Injured, HandsTied, Rifle, PistolOneHanded, PistolTwoHanded, Bow, Torch, Binoculars, Box, Barrel | `Als.OverlayMode.*`（同 13 个） | **无** | Linked Layer + `UGarOverlayModeComponent` |

**规律**：ALS 的「枚举 → GameplayTag」重构，正是 GASP-ALS-R 能把步态/姿态/旋转模式下沉为
Mover Modifier 的前提——Tag 可以组合、可以复制、Chooser 有 `GameplayTagColumn` 直接吃。

## 2. 被 Motion Matching 取代的部分

| ALS 机制 | GASP 中的替代 |
|---|---|
| 状态机 + BlendSpace 的 Start / Stop / Pivot / Loop 循环 | Chooser 选 `PoseSearchDatabase` + Motion Matching 连续搜索（[`deep-dive.md`](deep-dive.md) §1） |
| `RotationYawOffset` 系列曲线 + 6 方向（F/B/LL/LR/RL/RR）Blend | 轨迹通道 + Orientation Warping；GASP 仍保留 `E_MovementDirection` 的 LL/LR/RL/RR 做 Chooser 离散化 |
| Turn In Place 槽位（`TurnInPlaceStanding/Crouching` slot） | Turn-in-place 数据库 + Offset Root Bone 解耦胶囊旋转 |
| Dynamic Transitions（`AllowTransitions` 曲线） | MM 本身的跳帧 + Inertialization / Dead Blending |
| `VelocityBlend`、`GroundedLean` 的手调插值 | 轨迹预测（Mover `UMoverTrajectoryPredictor`）+ 数据库里的真实动作 |
| Mantling 的 RootMotionSource（`AlsRootMotionSource_Mantling`） | Traversal：几何检测 + Chooser 选 Montage + Motion Warping 三个同步点（`deep-dive-2.md` §2） |

## 3. 必须保留（GASP 原生缺失）的部分

| ALS 机制 | 为什么 MM 不管 | 保留方式 |
|---|---|---|
| **Overlay 分层** | MM 只输出全身基础运动；每把武器一个数据库成本不可接受 | Linked Anim Layer（GASPALS / GASP-ALS-R），`/ue-gasp-overlay-layering` |
| 分层曲线 `LayerHead/ArmLeft/ArmRight/Spine/Pelvis/Legs`（+ `Additive` / `LocalSpace` / `Slot` 变体）、`HandLeftIk/HandRightIk` | 决定 Overlay 在每个部位覆盖多少、加性还是覆盖、局部空间还是网格空间 | 曲线放在 **Overlay 姿势动画**上，不放在 MM 数据库动画上；GASP-ALS-R 用 `UGarAnimationModifier_CreateLayeringCurves` 批量生成 |
| Arm Local vs Mesh Space | ALS-Refactored：`ArmLeftMeshSpaceBlendAmount = !IsFullWeight(ArmLeftLocalSpaceBlendAmount)` | 两路 Layered Blend，一路 `bMeshSpaceRotationBlend` |
| Aim Offset / `ViewBlock` / 脊柱分摊 | MM 不感知相机朝向 | Overlay 之后的 Mesh Space AimOffset |
| Hand IK（枪械双手约束） | MM 动画与武器长度无关 | Control Rig（`FAlsRigUnit_HandIkRetargeting` / `FGarRigUnit_HandIkRetargeting`） |
| Foot Lock / Foot IK 曲线（`FootLeftLock`、`FootPlanted`…） | GASP 用 Foot Placement 节点；ALS 曲线仍可驱动锁脚 | 二选一，别叠加 |
| Ragdoll + Get Up | MM 不处理物理 | GASP 5.6+ Physics Control；GASP-ALS-R 用独立 Mover Mode + Ability |

## 4. Overlay 插在哪里 —— 以 GASP 5.8 的真实姿态链为准

GASP `SandboxCharacter_Mover_ABP` 的 AnimGraph（UE 5.8.4 无头 `DumpAnimBP` 导出，见
[`asset-dump-5.8.md`](asset-dump-5.8.md) §7），从输出往回读：

```
Output Pose
  ← Pose History                     ← 记录点在最末端（所有程序化修正之后）
  ← Linked Layer: Procedural_FullBody
  ← Linked Layer: Procedural_Feet    （Foot Placement Control Rig）
  ← Offset Root Bone ← Dead Blending ← Slot 'DefaultSlot' ← SM Ragdoll ← cached 'PreRagdoll'
PreRagdoll = AimOffset ← AdditiveLeans ← Procedural_PreLayering ← Blend Poses by int (Locomotion Setup)
                                                                   0: Motion Matching (BlendStack 子图)
                                                                   1: Inertialization ← SM State Controller
```

由此对 ALS Overlay 的两条结论：

1. **GASP 已为分层留了位置**：`Procedural_PreLayering` → `AdditiveLeans` → `AimOffset` 这三个
   Linked Anim Layer 位于 locomotion 之后、Ragdoll/Slot 之前。Overlay（Layered Blend + 分层曲线）
   接在 locomotion 输出与 `AimOffset` 之间，AimOffset 仍在 Overlay 之后。
2. **Pose History 记录的是最终姿势（含 Overlay）**。这不破坏 MM，因为 `PSS_Default` 的姿势通道只有
   `foot_l`/`foot_r` 与 `pelvis`（§3 of `asset-dump-5.8.md`），`PSS_Default_Mover` 根本没有骨骼通道。
   **约束**：Overlay 不得改动腿与骨盆（`LayerLegs` / `LayerPelvis` 曲线为 0），否则 MM 下一帧
   用被 Overlay 改过的脚步姿势去查询。（本节早先版本推断「Pose History 应在 Overlay 之前」，
   被导出结果否定，已更正。）

GASPALS 的实际接法（MCP 实时读取）印证了这两条：Overlay 作为 `ABP_LayerBlending` Linked Graph 插在 locomotion 之后、
Lean / AimOffset 之前；Pose History 同样在 Overlay 与 Hand IK 之后，且额外采集 thigh 骨骼 —— 见
[`gaspals-overlay-5.8.md`](gaspals-overlay-5.8.md) §2–3（含 17 条分层曲线，默认值全 1，上半身 Overlay 必须把
`Layering_Legs` / `Layering_Pelvis` 设为 0）。

Pose History 断开的症状见 `/ue-gasp-animgraph-warping`。

## 5. 迁移检查清单（ALS 项目 → GASP）

- [ ] 把 `EALS*` 状态改成 GameplayTag（Chooser 列用 `GameplayTagColumn`）
- [ ] 删除 Start/Stop/Pivot 状态机，换成按 Gait × Stance × RotationMode 拆分的 PSD + Chooser
- [ ] Overlay 姿势动画迁过来，**连同分层曲线**（缺曲线 = Overlay 不生效，且不报错）
- [ ] 骨骼：ALS 用 UE4 Mannequin；GASP 用 UE5 Manny/Quinn → IK Retargeter（`deep-dive-2.md` §4）
- [ ] Mantle → GASP Traversal（Vault / Hurdle / Mantle 三分类）
- [ ] 2 客户端 + 网络延迟下回放验证（`/ue-gasp-multiplayer-replication`）

## 6. ALS 谱系 —— 六个实现的蓝图结构（UE 5.8.4，经官方 MCP 实时读取，2026-11-03）

AdvancedLocomotion V1–V4（UE 4.14–4.24 内容，复制成 5.8 工程 `ALS_UE58` 后读取；原工程未动）、ALS-Community（`ALSV4_CPP`）、
ALS-Refactored、GASPALS、GASP-ALS-R 都在 5.8.4 编辑器里打开，用 `<STUDIO>/tools/anim-dump/mcp-live/` 读取。

| 实现 | 主 ABP（父类） | 结构 | 分层权重来源 |
|---|---|---|---|
| ALS V1（4.14） | `ALS_AnimBP`（`AnimInstance`） | 2 个状态机（Grounded / Locomotion），无分层 | —— |
| ALS V2（4.15） | `ALS_AnimBP` | 4 个状态机（含 InRagdoll），读 2 条曲线 | —— |
| ALS V3（4.19） | `Mannequin_AnimBP` + `Mannequin_IK_AnimBP` | 5 个状态机（Pivot / NotMoving / Ragdoll …），1 处分层 | —— |
| ALS V4（4.24，蓝图） | `ALS_AnimBP`（`AnimInstance`） | 8 个 Linked Layer、13 处 Layered blend、读 10 条曲线；状态机按 `(N)` 常规 / `(CLF)` Cycle-Leg-Foot 分组 | ABP 内读曲线 |
| ALS-Community（`ALSV4_CPP`） | `ALS_AnimBP`（`ALSCharacterAnimInstance`，C++） | Linked Layer：`BaseLayer`、`OverlayLayer`、`LayerBleding`、`AimOffsetBehaviors`、`HandIK`、`FootIK`；缓存 Legs / Pelvis / Spine / Head + Slot `Curves` | ABP 内读曲线（`Enable_FootIK_L/R`、`Enable_SpineRotation`、`W_Gait`、`BasePose_CLF`、`Feet_Crossing` …） |
| ALS-Refactored | `AB_Als`（`AlsAnimationInstance`） | 主图只串 Linked Anim Graph：Ragdolling → Control Rig → Head → Layering → Locomotion → Grounded → Standing / Crouching；Overlay 走 `ALI_Overlay` | C++ `LayeringState` |
| GASPALS | `ABP_SandboxCharacter`（GASP MM） | `ABP_LayerBlending` Linked Graph + `ALI_OverlayBase` / `ALI_OverlayPose` | ABP 内读 `Layering_*` 曲线 |
| GASP-ALS-R | `AB_Gar` | `AB_Gar_Layering` + `ALI_Gar_Override` + GameplayTag 状态机 | C++（每臂 5 种权重） |

**谱系结论**：GASPALS 的 `ABP_LayerBlending` 与 ALS-Community 的分层部分逐项对应（缓存姿势名、Slot `Legs` / `Pelvis` / `Spine` / `Head` / `Curves`、
加性基于 BasePose 求差），是 ALS V4 分层的直接移植；ALS-Refactored → GASP-ALS-R 一支把权重计算搬进 C++。
V1–V3 的「状态机 + BlendSpace」是 §2 所说被 Motion Matching 取代的部分；V4 起的分层才是 §3 必须保留的部分。

读取局限：对折叠图（collapsed graph）里的图，5.8.4 的 `BlueprintTools.read_graph_dsl` 对复合节点内的图报
`Cannot cast type 'K2Node_Composite' to 'Blueprint'`（Epic EditorToolset 的问题，ALS_UE58 共 43 个图）—— 这些图由 `DumpBPFolder` 的逐路径导出补齐。
`DumpAnimBP` 把输出平铺在 `Saved/AnimBPDumps/<名字>_Dump.txt`，V1 / V2 / V4 同名的 `ALS_AnimBP` 互相覆盖，以 `Saved/BlueprintDumps/<路径>/` 为准。
