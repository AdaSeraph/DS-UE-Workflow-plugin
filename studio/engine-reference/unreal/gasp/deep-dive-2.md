# GASP 深挖篇 II — 被忽略的四块

> 系列第四篇。前三篇：`distilled.md`（架构）→ `principles.md`（机制）→
> `deep-dive.md`（Chooser / Schema / Camera / StateTree）。
>
> 本篇覆盖前三篇完全没碰的四块：
> **第三套 locomotion 实现** / **Traversal 的几何闭环** /
> **AnimModifier 的真实构成** / **重定向链路**。

---

## 一、`/Content/Locomotor` —— 项目里的第三套 locomotion

前三篇一直说 GASP 是「CMC vs Mover 的双实现对照」。**这个说法不完整。**
`Content/Locomotor/` 是一套**完全独立、范式不同**的第三实现。

### 1.1 资产与模块

```
Content/Locomotor/
├── GM_Locomotor.uasset      ← 独立 GameMode
├── PC_Locomotor.uasset      ← 独立 PlayerController
├── BP_Walker.uasset         ← Pawn
├── ABP_Walker.uasset        ← AnimBP
├── CR_Walker.uasset         ← ControlRig ← 真正的实现在这里
└── Mech/  (SK_Mech, SKM_Mech, CR_Mech, 材质/贴图)
```

模块依赖（跨全部 Locomotor 资产）：

```
/Script/Locomotor  /Script/PBIK  /Script/ControlRig  /Script/RigVM
/Script/AnimationCore  /Script/NavigationSystem  /Script/EnhancedInput
```

**注意缺了什么**：没有 `PoseSearch`、没有 `Mover`、没有 `Chooser`、没有 `BlendStack`、
没有 `AnimationWarping`。**零动画片段，零运动匹配。**

### 1.2 `CR_Walker` 内部（提取自资产）

```
FLocomotor · LocomotorBody · ELocomotorMovementStyle · FLocomotorDebugSettings
FFootSet · FFootSettings · FootSets · FStepSettings
MinimumStepLength · FootCollisionGlobalScale
OrientFootToGroundPitch / OrientFootToGroundRoll
OrientToGroundPitch / OrientToGroundRoll

FPBIKSolver · FPBIKEffector · FPBIKSolverSettings · FPBIKWorkData
EPBIKRootBehavior · PBIKBoneSetting · Effectors · EffectorSolverIndices
BoneSettingToSolverBoneIndex

FRigUnit_AimItem_Target · RigUnit_AimBone_DebugSettings
RigUnit_GetTransform / SetTransform / ItemArray / BeginExecution
```

### 1.3 范式对比

| | CMC / Mover 分支 | **Locomotor 分支** |
|---|---|---|
| 姿势来源 | 动画数据库 + Motion Matching | **程序化求解，无片段** |
| 落脚点 | 动画自带，事后 warp 修正 | **`FStepSettings` 实时决定何时/何处落脚** |
| 身体姿态 | 骨骼动画 | **PBIK（Position-Based Full Body IK）从落脚点反解** |
| 碰撞体 | Capsule | **Sphere**（`BP_Walker` 组件只有 DefaultSceneRoot + Sphere + SpringArm + Camera） |
| 适用 | 人形、有动捕数据 | **非人形、多足、无动捕数据** |
| 数据成本 | 上千个片段 | **零** |

`FFootSet` / `FootSets` 是关键抽象：把腿分组，组内协调相位
（四足的对角步态、六足的三脚架步态都靠这个表达）。
`MinimumStepLength` 防止微步抖动；`OrientFootToGroundPitch/Roll` 让脚贴合地形；
`FootCollisionGlobalScale` 统一缩放足部碰撞。

### 1.4 为什么这块最容易被忽略却最有价值

`BP_Walker` 的组件树里**没有骨骼网格体组件的踪迹**（只有 Sphere/SpringArm/Camera），
`ABP_Walker` 的 AnimGraph 里**只有两个节点**：`AnimGraphNode_Root` + `AnimGraphNode_ControlRig`。

```
ABP_Walker 的整个 AnimGraph:
    [ControlRig: CR_Walker] → [Root]
```

**动画蓝图退化成一个 ControlRig 的宿主。** 所有 locomotion 逻辑在 RigVM 里。

> **深挖点 9｜没有动捕数据时的正解**
> Motion Matching 的前提是**有一个覆盖充分的动作库**。做机甲、蜘蛛、四足、
> 载具、触手时这个前提不成立——没人给六足机甲做动捕。
> 此时正解是 **Locomotor + PBIK 的程序化步态**：定义足组、步长规则、
> 地面朝向规则，让 IK 反解身体。
>
> GASP 把这套放在同一个项目里，是在说：**MM 不是万能解，
> 它解的是「人形 + 有数据」这一类问题**。选型前先问「我有数据吗」。

---

## 二、Traversal 的几何闭环：测量值 vs 动画自带值

前两篇把 Traversal 描述成「trace → chooser 选 montage → warp」。
遗漏了最关键的一环：**动画自带的几何参数**。

### 2.1 关键发现：两个「Animated」变量

从 `AC_TraversalLogic` 提取到：

```
AnimatedDistanceFromFrontLedgeToBackLedge
AnimatedDistanceFromFrontLedgeToBackFloor
```

配合 `GetCurveValueFromAnimation → OutValue` 和
`AM_DistanceFromLedge`（MotionExtractor，`CustomCurveName = "Distance_From_Ledge"`），
可以确定完整闭环：

```
① 测量真实几何 (trace)
   FrontLedgeLocation/Normal · BackLedgeLocation/Normal · BackFloorLocation
   ObstacleHeight · ObstacleDepth · BackLedgeHeight · DistanceToLedge

② Chooser（含 PoseSearchColumn）选出候选 Montage + MontageStartTime

③ 从 Montage 的烘焙曲线读出「这段动画本身跨越了多远」
   AnimatedDistanceFromFrontLedgeToBackLedge   ← 由 AM_DistanceFromLedge 离线烘焙
   AnimatedDistanceFromFrontLedgeToBackFloor

④ 比较 ①测量值 与 ③动画值
   → 差值驱动 MotionWarping 的 warp target
     AddOrUpdateWarpTargetFromLocationAndRotation
     GetMotionWarpingWindowsForWarpTargetFromAnimation → OutWindows
   → 比值驱动 PlayRate（S_TraversalCheckResult.PlayRate）

⑤ CreateProxyObjectForPlayMontage / ...MoverMontage 播放
```

> **深挖点 10｜动画必须自我描述**
> MotionWarping 要把动画拉伸到匹配真实障碍，就必须知道**这段动画原本跨越了多少**。
> 这个值不能硬编码、不能猜——它是**每条 Montage 的固有属性**。
> GASP 的解法是 `AM_DistanceFromLedge` 这个 AnimModifier 离线把它烘成曲线，
> 存在动画资产里。
>
> 泛化：**任何需要程序化改造动画的系统，都需要动画携带描述自身的元数据。**
> 元数据必须离线烘焙（保证与动画同步更新），不能存在外部表里（会漂移）。

### 2.2 `GetMotionWarpingWindowsForWarpTargetFromAnimation`

Warp 不是全程生效。Montage 里用 Notify State 划出**warp 窗口**，
只有窗口内动画才被拉伸。这样起跳和落地的关键帧保持原样，
只有中间的腾空段被缩放——避免整段线性拉伸导致的动作变形。

### 2.3 一个网络相关的细节

`AC_TraversalLogic` 里出现了 `bIgnoreClientMovementErrorChecksAndCorrection`。

**原因**：穿越期间位移由 Montage 的根运动 + MotionWarping 驱动，
服务器的移动误差检查会认为客户端「作弊」（位置对不上仿真预测）并强行纠正，
表现为穿越中途被拽回。所以穿越期间必须关掉误差纠正。

这也解释了为什么 `S_CharacterPropertiesForTraversal` 里要传 `MotionWarping` 组件引用——
穿越逻辑需要直接操作它。

### 2.4 六个 trace 参数的作用

```
TraceOriginOffset      起点偏移（从胶囊体中心往哪偏）
TraceForwardDirection  前向（通常是移动方向，不是朝向）
TraceForwardDistance   前向距离（决定多远开始检测障碍）
TraceEndOffset         终点偏移
TraceRadius            胶囊半径
TraceHalfHeight        胶囊半高
```

它们由 Pawn 的 `GetTraversalCheckInputs()` 提供——**不同 Gait 给不同参数**
（冲刺时前向距离更长，因为要更早发现障碍）。这是把「检测距离随速度变化」
做成了接口返回值，而不是在 Traversal 组件里写 if。

---

## 三、AnimModifier：18 个烘焙器的真实构成

前一篇把 AnimModifier 笼统称为「自动化工具」。拆开看，它们分三类，
**绝大多数是引擎 modifier 的参数化实例，不是手写逻辑**。

### 3.1 分类

| 类 | 成员 | 基类 / 机制 |
|---|---|---|
| **A. MotionExtractor 参数实例** | `AM_FootSpeed_L` `AM_FootSpeed_R` `AM_MoveData_Speed` `AM_DistanceFromLedge` | `/Script/AnimationModifierLibrary` 的 MotionExtractor。参数：`EMotionExtractor_MotionType` · `EMotionExtractor_Axis` · `EMotionExtractor_Space` · `BoneName` · `CustomCurveName` |
| **B. CopyBones 参数实例** | `AM_Copy_IKFootRoot` `AM_Reset_Attach` | `CopyBonesModifier`，参数：`BonePairs`(`BoneReferencePair`) |
| **C. Footstep Notify 生成器** | `AM_FootSteps_Walk` `AM_FootSteps_Run` | 参数：`EDetectionTechnique` · `FootDefinition` · `FootBoneName` → 生成 `BP_AnimNotify_FoleyEvent_Run_L/R_C` |
| **D. 手写逻辑** | `AM_WarpingAlpha` `AM_OrientationWarpingAlpha` `AM_BakePhaseCurveFromFootstepNotifies` `AM_FootSteps_Modulation` `AM_TriggerWeightThreshold` `AM_ReorderCurves` `AM_RenameCurve` `AM_RemoveCurves` | 自己写的图 |
| **E. 继承自定义 modifier** | `AM_RateWarpingAlpha` | **父类是 `AM_OrientationWarpingAlpha_C`**，参数：`CurveName` · `BlendInTime` · `BlendOutTime` · `Enable_PlayRateWarping` |

> **深挖点 11｜80% 的自动化不需要写代码**
> 18 个里有 8 个是引擎自带 modifier 换一组参数。
> 「批量给动画打元数据」这件事，绝大多数需求已经被
> `/Script/AnimationModifierLibrary` 覆盖了——先查引擎有没有，再决定要不要手写。

### 3.2 三个手写 modifier 的实际算法

#### `AM_WarpingAlpha` / `AM_OrientationWarpingAlpha`

```
GetPlayLength → 逐采样点循环:
    Get_Current_Sample_Time → GetBonePoseForTime(Pose, Time)
      → Vector_IsNearlyZero(根运动位移向量?)
      → FClamp / FClamp_Max
      → SetCurveKey / AddFloatCurveKey(Time, Value)
```

**算法**：逐帧采样根骨姿势，判断根运动位移是否近似为零（`Vector_IsNearlyZero`），
把结果钳制后写成一条 0..1 的 alpha 曲线。

这**直接印证**了 `principles.md` §1.3 引用的引擎注释：
> *"we use an anim curve to only enable orientation warping during sections of the
> animations where the motion is straight"*

`AM_RateWarpingAlpha` 继承它，只是换 `CurveName` 和 `BlendInTime/BlendOutTime`
并打开 `Enable_PlayRateWarping` —— **一份算法，两条曲线**。

#### `AM_BakePhaseCurveFromFootstepNotifies`

```
GetAnimationNotifyEventsForTrack → Events
  → GetAnimNotifyEventTriggerTime (每个脚步 notify 的触发时刻)
  → GetSequenceLength
  → DoesCurveExist → AddKey_Time / SetCurveKey
```

**算法**：读取脚步 Notify 的时间戳，在这些时刻之间插值出一条**相位曲线**（0→1 循环）。

**这条曲线就是 `PSS_Relaxed_Loops` 里 `PoseSearchFeatureChannel_Curve` 匹配的对象。**
上一篇推断「循环动画的匹配本质是相位对齐」，这里得到了生产端的证实：
相位曲线是从脚步 Notify 反推出来的。

```
脚步 Notify (人工或 AM_FootSteps_* 自动打)
      ↓  AM_BakePhaseCurveFromFootstepNotifies
   相位曲线 (烘进动画资产)
      ↓  PoseSearchFeatureChannel_Curve
   PSS_Relaxed_Loops 用它做匹配
```

一条完整的**离线烘焙 → 运行时消费**链路。

#### `AM_FootSteps_Modulation`

最复杂的一个：

```
GetAnimationCurveNames / GetAnimationNotifyTrackNames
GetFloatKeys → Times / Values
GetMaxSpeedInCurveRange   → OutMax / OutMin / RangeEnd
GetMaxSpeedDeltaInCurveRange → OutMaxSpeedDelta / RangeEnd
GetModulationValue → OutModulation
RemoveAnimationNotifyEventsByTrack
AddAnimationNotifyEventObject → StartTime
ShowSuppressableWarningDialog · Validation_IsValid
```

**算法**：读 FootSpeed 曲线（由 `AM_FootSpeed_L/R` 烘的），在每个脚步区间里
求速度最大值与速度变化率，据此算出一个 modulation 值，
然后**重建整条 Notify 轨道**，把 modulation 写进 Notify 对象。

**效果**：脚落得快 → 脚步声大；脚落得轻 → 声音小。**全自动，零人工调音量。**

注意 `RemoveAnimationNotifyEventsByTrack` 先清空再重建——
modifier 必须**幂等**，否则重复运行会叠加出重复 Notify。
`ShowSuppressableWarningDialog` + `Validation_IsValid` 是配套的安全网。

> **深挖点 12｜烘焙链是有依赖顺序的**
> ```
> AM_FootSpeed_L/R  ──烘 FootSpeed 曲线──┐
> AM_FootSteps_Walk/Run ──打脚步 Notify──┤
>                                        ├→ AM_FootSteps_Modulation (读上面两者，算音量)
>                                        └→ AM_BakePhaseCurveFromFootstepNotifies (读 Notify，烘相位)
> ```
> 顺序错了会静默产出错误数据（读到空曲线，写出全零）。
> 项目里没有显式的顺序声明——这是 GASP 的一个真实脆弱点，
> 自己搭类似管线时应该在 modifier 里加前置检查（`DoesCurveExist` 就是做这个的）。

---

## 四、重定向链路：一份动画逻辑，N 个角色

### 4.1 关键发现

`BP_Manny` 的**全部**资产依赖只有三条：

```
/Game/Blueprints/RetargetedCharacters/ABP_GenericRetarget
/Game/Blueprints/RetargetedCharacters/BP_Manny
/Game/Characters/UE5_Mannequins/Meshes/SKM_Manny_Simple
```

**没有任何动画、没有 Chooser、没有 PoseSearch 数据库。**

`ABP_GenericRetarget` 的 AnimGraph 也极简：

```
AnimGraphNode_RetargetPoseFromMesh → AnimGraphNode_Root
```

### 4.2 架构

```
        SKM_UEFN_Mannequin  ←── 唯一真正跑 MM 的角色
        SandboxCharacter_{CMC,Mover}_ABP
        （MotionMatching + BlendStack + Warping + FootPlacement 全在这里）
                    │
                    │  RetargetPoseFromMesh (运行时取源网格的当前姿势)
                    ▼
    ┌───────────────┼───────────────┬──────────────┬─────────────┐
 BP_Manny       BP_Quinn        BP_Echo      BP_Twinblast   BP_Kellan(MetaHuman)
 BP_UE4_Mannequin                                            
    └────────── 全部只挂 ABP_GenericRetarget ──────────────────┘
```

配套资产：

```
IK_UEFN_Mannequin.uasset            ← 源 IKRig
IK_{Echo,TwinBlast,UE4_Mannequin,UE5_Mannequin,Metahuman}_Retarget.uasset   ← 目标 IKRig
RTG_UEFN_to_{Echo,TwinBlast,UE4_Mannequin,UE5_Mannequin,Metahuman_nrw,Metahuman_ovw}.uasset
MDT_UEFN_Mannequin.uasset           ← MirrorDataTable（PoseSearch 镜像用）
```

MetaHuman 有两条重定向：`_nrw`（narrow）和 `_ovw`（overweight）——**按体型分档**。

### 4.3 `RetargetPoseFromMesh` 的控制面（提取自资产）

```
IKRetargeterAsset · ERetargetSourceMode
RetargetProfile / CustomRetargetProfile / RetargetOpProfile / RetargetOpProfiles
RetargetGlobalSettings · RetargetIKChainSettings · ChainsToRetarget
IKRetargetIKChainsController · IKRetargetIKChainsOpSettings
IKRetargetOpControllerBase / IKRetargetOpSettingsBase
SourceRetargetPoseName / TargetRetargetPoseName
bApplySourceRetargetPose / bApplyTargetRetargetPose
CopyRetargetProfileFromRetargetAsset · UpdateRetargetProfile · GetOpControllerFromRetargetProfile
```

`RetargetOp*` 系列表明用的是**新的 op-based IK Retargeter**（把重定向拆成一串可编辑的
操作：FK 复制 → IK 链求解 → 姿势修正…），且**运行时可通过 RetargetProfile 改参数**。

> **深挖点 13｜运行时重定向 vs 离线重定向**
> 离线重定向（烘出每个角色一套动画）：内存 = N 倍，但运行时零开销。
> **运行时重定向**（GASP 的选择）：内存 = 1 份，每帧一次重定向开销。
>
> GASP 选运行时的原因很明确：**MM 数据库有上千片段**，烘 6 份 = 6 倍内存与磁盘，
> 而且每次调整动画都要重烘 6 次。运行时重定向让「加一个角色」的成本
> 从「重烘整个库」降到「配一个 RTG 资产」。
>
> 代价：目标角色的姿势质量受重定向质量限制，且 MM 的匹配是在**源骨架**上做的——
> 目标角色骨骼比例差异大时（Echo、机甲），脚部接触会有误差。
> 这也是为什么每个目标角色都配了独立的 `IK_*_Retarget`（可以逐链调）。

### 4.4 与 `AC_VisualOverrideManager` 的关系

`DDCvar.VisualOverride`（默认 -1）+ `AC_VisualOverrideManager` 组件 +
`VisualOverride` 组件在两个 SandboxCharacter 上都存在。

机制（推断，与资产依赖一致）：Pawn 保持 UEFN Mannequin 作为**动画驱动源**，
`VisualOverride` 挂一个额外的骨骼网格体组件跑 `ABP_GenericRetarget`，
按 cvar 切换目标网格。**换皮不换逻辑**——这也是 `PC_Sandbox` 里
`IA_NextVisualOverride` 输入的作用。

---

## 五、本篇深挖点汇总

| # | 深挖点 | 一句话 |
|---|---|---|
| 9 | 没有动捕数据时用程序化步态 | Locomotor + PBIK；MM 只解「人形 + 有数据」 |
| 10 | 动画必须自我描述 | Warping 需要动画携带「我原本跨越多远」，且必须离线烘焙 |
| 11 | 80% 自动化不用写代码 | 18 个 AnimModifier 里 8 个是引擎 modifier 的参数实例 |
| 12 | 烘焙链有依赖顺序 | FootSpeed → Notify → Modulation / PhaseCurve，顺序错了静默出错 |
| 13 | 运行时重定向换内存 | 上千片段的库只存一份，加角色成本 = 一个 RTG 资产 |

### 三套 locomotion 的选型判据

```
有人形动捕数据 + 要精确手感        → Motion Matching (CMC 或 Mover)
  └ 需要多人网络预测               → Mover 分支
  └ 单机 / 已有 CMC 代码资产       → CMC 分支
非人形 / 多足 / 无动捕数据         → Locomotor + PBIK 程序化
需要 N 个视觉角色共用一套动画逻辑  → 运行时 IK Retarget（正交于上面三选一）
```

---

## 附：本篇的关键提取手法

```bash
# 找「项目里还有哪些我没看过的独立子系统」——按模块依赖聚类
for d in Content/*/; do
  echo "== $d"
  for f in $(find "$d" -name "*.uasset" 2>/dev/null); do
    grep -aoE '/Script/[A-Za-z0-9_]+' "$f"
  done | sort -u | tr '\n' ' '; echo
done
# 出现独有模块（如 /Script/Locomotor /Script/PBIK）的目录 = 独立子系统

# 判断一个蓝图是「有逻辑」还是「纯参数实例」
grep -aoE 'CallFunc_[A-Za-z0-9_]+' BP_Foo.uasset | wc -l
# 接近 0 → 它只是改了默认值，去看它的 ParentClass

# 找烘焙链：谁产出曲线、谁消费曲线
grep -aoE 'CustomCurveName|CurveName' -A0 AM_*.uasset      # 产出端
grep -aoE 'PoseSearchFeatureChannel_Curve' PSS_*.uasset    # 消费端
```

第一条最有价值：**按 `/Script/` 模块依赖给 Content 子目录聚类**，
能直接暴露出「哪些目录是自成体系的独立子系统」。
本篇的 Locomotor 发现就是这么来的——它是唯一依赖 `/Script/PBIK` 的目录。
