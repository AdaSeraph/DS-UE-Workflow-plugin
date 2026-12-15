# GASPALS Overlay 系统 — 经官方 MCP 实时读取（UE 5.8.4）

> **来源（2026-11-03）.** `PolygonHive/GASPALS` @ `a6d3812`（内容插件 `/GASPALS`，工程原为 5.7，
> 已改指 `D:/UE_5.8` 并编译）在 5.8.4 编辑器中带 `-ModelContextProtocolStartServer` 启动，
> 用 [`<STUDIO>/tools/anim-dump/mcp-live/`](../../../../tools/anim-dump/mcp-live/README.md) 读取：82 个蓝图、
> 357 / 361 个图（失败 4 个均为 InterpTo 自反馈，见 DumpBP），28 个 AnimBP 的 `DumpAnimBP`，
> CDO 默认值经 `execute_python_code`（`auto_save=false`，0 个包被写）。
> 与 `/ue-gasp-overlay-layering`（据 README 蒸馏）互补：本文是**图里实际怎么接的**。
> GASP 本体逻辑见 [`blueprint-logic-5.8.md`](blueprint-logic-5.8.md)。

## 1. 资产分工

| 资产 | 作用 |
|---|---|
| `ABP_SandboxCharacter` | 主 ABP（GASP 的 Motion Matching / 实验状态机 locomotion），对外留两个 Linked Layer 槽：`ALI_OverlayBase.OverlayBase`、`ALI_OverlayPose.OverlayPose` |
| `ABP_LayerBlending` | 分层混合，作为 **Linked Anim Graph** 嵌在主 ABP 里（输入：Locomotion Input、Overlay Pose、Overlay Base、Base Pose） |
| `ABP_OverlayBase_{Base,ALS,GASP,Feminine,Masculine}` | 实现 `OverlayBase`：整体姿态风格 |
| `ABP_OverlayPose_{Base,Default}`、`ABP_Overlay_{Rifle,Pistol1H,Pistol2H,Bow,Torch,Binoculars,Box,Barrel,HandsTied,Injured}` | 实现 `OverlayPose`：持物 / 状态姿势（与 ALS V4 的 13 个 OverlayState 对应，见 [`als-gasp-mapping.md`](als-gasp-mapping.md) §1） |
| `PDA_OverlayPose` | 每个 Overlay 一份数据：`Overlay Animation Blueprint`、`Static Mesh` / `Skeletal Mesh`（道具）、`Weapon Animation Blueprint`、`Left Hand`、`Socket Name` |
| `PDA_OverlayBase` | 每个 Base 风格一份数据（ABP 类） |
| `Create_LayeringCurves`（AnimModifier） | 给 Overlay 姿势动画批量写分层曲线 |
| `W_OverlaySwitcher_{Base,Pose}` | 调试 UI，选中后调用角色切换 |

**切换**：`CBP_SandboxCharacter` 读 `PDA.Get Layer Data()` → `LinkAnimClassLayers(Overlay Animation Blueprint)`，同时挂道具网格到 `Socket Name`（左 / 右手）并给道具设 `Weapon Animation Blueprint`。
两个 Linked Layer 的输出都先过 **Inertialization** 再缓存，所以切 Overlay 不会跳变。

## 2. 主 ABP 姿态链（从输出往回）

```
Output Pose
  ← Layered blend per bone（weapon_r / weapon_l 取 OverlayPose —— 道具骨骼直接用 Overlay 的）
  ← Blend Poses by bool(IsRagdolling)  True: SM_RagdollStates
  ← Pose History（Trajectory 绑定；CollectedBones 含 foot_l/r、thigh_l/r…；Curves: Phase；RootBoneRecoveryTime 0.3）
  ← Blend Poses by bool(IsSlotActive(DefaultSlot) || InAir)  True: PreHandIK  False: 两个 FABRIK（Enable_HandIK_L/R 曲线为 Alpha）
  ← PreHandIK ← … AimOffset ← PreAimOffset
PreAimOffset = Apply Mesh Space Additive(IsMoving, 0.2 s HermiteCubic)( LocomotionOverlayPose, BS1D_Additive_Lean_Run(LeanAmount.X) )
LocomotionOverlayPose = ABP_LayerBlending( LocomotionPose, OverlayPose, OverlayBase, BasePose )
BasePose = SM_BasePoses: Blend by E_Stance × E_MovementState → Pose_Neutral_{Stand,Crouch}_{Idle,Move}
```

与 GASP 本体一致：**Pose History 记录的是叠完 Overlay 与 Hand IK 之后的姿势**。GASPALS 的 Pose History 额外采集了 thigh 等骨骼，
因此 Overlay 若改动腿部会直接进入 MM 的历史 —— `Layering_Legs` / `Layering_Pelvis` 必须让腿保持 locomotion（见 §3）。

## 3. `ABP_LayerBlending` —— ALS 分层算法的 Linked-Graph 版本

缓存姿势：
- `Locomotion` ← Linked Input `LocomotionInput`；`BasePose` ← Linked Input `BasePose`
- `Base Additive (MS)` = Make Dynamic Additive(Base = BasePose, Additive = Locomotion, **mesh space**)；`Base Additive (LS)` 同，**local space**
- 每个部位 X ∈ {Legs, Pelvis, Spine, Head, Arm L, Arm R}：
  `X = TwoWayBlend(alpha = 曲线 Layering_X)( A = Locomotion, B = OverlayPose(经 Slot 'X') ⊕ Base Additive(MS) [⊕ Pose Additive] )`
  —— 曲线 = 1：该部位用「Overlay 姿势 + 运动的加性差」；= 0：该部位直接用 locomotion。

输出链（自下而上逐级 Layered blend per bone，后一级覆盖前一级的分支）：

| 级 | 分支骨骼（BlendDepth） | 混入 | Mesh-space rotation |
|---|---|---|---|
| 1 | `pelvis`、`thigh_l/r`（-1） | Legs → Pelvis | ✔ |
| 2 | `spine_01`（5） | Spine | ✔ |
| 3 | `neck_01`（1） | Head | ✔ |
| 4 / 5 | `clavicle_l`（1） | Arm L：MS 一路（权重 `Arm L MS`）+ LS 一路（`Arm L LS`） | MS 路 ✔ |
| 6 / 7 | `clavicle_r`（1） | Arm R：同上 | MS 路 ✔ |
| 8 | 左右手指（index/middle/ring/… _01） | OverlayPose，权重 `Hand L` / `Hand R` | |
| 9 | 整体 | `VB Curves` 分支：曲线来自 OverlayBase 与 Slot 'Curves' 的 OverlayPose | |

（Arm 的 MS / LS：`Arm_L_LS = 曲线 Layering_Arm_L_LS`，`Arm_L_MS = 1 − floor(Arm_L_LS)` —— 只有 LS 恰好为 1 时才关掉网格空间那一路，
与 ALS-Refactored 的 `ArmLeftMeshSpaceBlendAmount = !IsFullWeight(LocalSpace)` 同义；LS 取 0.5 时两路都开。）

**曲线全集**（`Create_LayeringCurves.CurvesToCreate`，默认值 1.0，`KeyEachFrame = true`）：
`Enable_SpineRotation`、`Enable_HandIK_L/R`、`Layering_{Legs, Pelvis, Spine, Spine_Add, Head, Head_Add, Arm_L, Arm_L_Add, Arm_L_LS, Arm_R, Arm_R_Add, Arm_R_LS, Hand_L, Hand_R}` —— 17 条。
默认全 1 意味着**新建的 Overlay 动画默认覆盖腿与骨盆**；把 `Layering_Legs` / `Layering_Pelvis` 改成 0 是每个上半身 Overlay 的必做项（否则 MM 历史被污染，§2）。

## 4. 移植结论

1. 在 GASP 上加 ALS Overlay 的最小接法 = 两个 Linked Layer 接口（Base / Pose）+ 一个分层 Linked Graph，插在 locomotion 之后、Lean / AimOffset 之前；GASP 本体留的 `Procedural_PreLayering` 位置（[`asset-dump-5.8.md`](asset-dump-5.8.md) §7）就是这里。
2. `BasePose`（中性站 / 蹲 × 静 / 动）是加性差的基准，必须与 Overlay 姿势动画同骨架同参考姿势，否则加性差带偏。
3. Hand IK 用 FABRIK 打到 `weapon_l/r`，在 Pose History 之前、仅在无蒙太奇且不在空中时生效。
4. GASPALS 原工程为 5.7；在 5.8.4 下内容可加载、可读，未做运行期（PIE）验证。
