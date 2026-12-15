# UE 5.8 GASP 闭包清点 / Audited Closure Inventory

**用途**：搬完之后**对数**。不是照抄清单去手挑资产——那正是本 skill §2 禁止的做法。

## 审计出处 / Provenance

| 项 | 值 |
|---|---|
| 引擎 | `5.8.1-56057345+++UE5+Release-5.8`（Launcher 安装版） |
| Profile | `mover` |
| 入口资产 | `SandboxCharacter_Mover_ABP` / `SKM_UEFN_Mannequin` / `ABP_UEFN_Mannequin_PostProcess` |
| 解析出的目标骨架 | `/Game/Characters/UEFN_Mannequin/Meshes/SK_UEFN_Mannequin` |
| 闭包包数 | **1790**（缺失入口 0、缺失包文件 0） |
| 审计日期 | 2026-08-25 |

> 这是**一次具体审计的快照**，不是规范。Epic 每个版本都会动 sample 的内容；
> 数字对不上的第一反应应该是"重新跑一次审计"，不是"照这张表补齐"。

---

## 1. 按资产类别 / Class counts

| 计数 | 类 | 说明 |
|---:|---|---|
| 1256 | `AnimSequence` | 动画本体，占闭包 70% |
| 249 | `SoundWave` | Foley 脚步/身体音效 |
| 148 | `PoseSearchDatabase` | MM 数据库（**按 state/intent + LOD 切分**） |
| 24 | `PoseSearchSchema` | 特征通道定义 |
| 23 | `Blueprint` | 含 AnimNotify、AnimModifier、Foley bank 等 |
| 18 | `MetaSoundSource` | Foley MetaSound preset |
| 14 | `UserDefinedEnum` | `E_Gait` / `E_Stance` / `E_MovementMode` … |
| 11 | `UserDefinedStruct` | 数据契约（见 `ue-gasp-data-contracts`） |
| 9 + 3 | `BlendSpace` / `BlendSpace1D` | 非 MM 的少量混合空间 |
| 7 | `ChooserTable` | 两级选库决策 |
| 4 | `PoseSearchNormalizationSet` | **多库共享归一化** |
| 4 | `SoundSubmix` | |
| **3** | `AnimBlueprint` | Mover_ABP、**CMC_ABP**、PostProcess |
| 2 | `CurveFloat` | |
| 1 each | `Skeleton`、`SkeletalMesh`、`PhysicsAsset`、`SkeletalMeshLODSettings`、`MirrorDataTable`、`ControlRigBlueprint`、`ControlRigRuntimeAsset`、`AnimCurveCompressionSettings`、`Material`、`PhysicalMaterial`、`SoundAttenuation`、`SubmixEffectReverbPreset`、`DABP_FoleyAudioBank_C` | 单例型依赖，**最容易漏且漏了不报错** |
| 2 | `Texture2D` | |

**三个要点**：

1. **`AnimBlueprint` 是 3 个不是 2 个**——Mover profile 的闭包把 `SandboxCharacter_CMC_ABP`
   也拉了进来。两条 profile 不可干净分割，别按直觉裁。
2. **`DABP_FoleyAudioBank_C` 是 Blueprint 生成类**，不是普通资产；漏了会从"编译警告"
   升级成"加载期报错"。
3. **`PoseSearchNormalizationSet` 只有 4 个而数据库有 148 个** —— 多库共享同一个归一化集，
   这是 MM 代价可比的前提（见 `ue-gasp-motion-matching-data`）。

## 2. 按目录 / Folder distribution

| 包数 | 目录 |
|---:|---|
| 1463 | `/Game/Characters/UEFN_Mannequin` |
| **272** | `/Game/Audio/Foley` |
| 22 | `/Game/Blueprints/Data` |
| 17 | `/Game/Blueprints/AnimNotifies` |
| 5 | `/Game/Audio/Mix` |
| 2 | `/Game/Blueprints/AnimModifiers` |
| 2 | `/Game/Blueprints/Cameras` |
| 1 each | `/Game/Blueprints/{SandboxCharacter_Mover_ABP, SandboxCharacter_CMC_ABP, BPI_SandboxCharacter_ABP, BPI_SandboxCharacter_Pawn, ControlRigs}`、`/Game/Audio/DefaultAttenuation`、`/Game/Misc/SandboxAnimCurveCompressionSettings` |

**没有出现在闭包里的**：关卡 / 障碍跑道美术 / MetaHuman / Paragon 角色 / 影片。
它们不是动画栈的依赖——这正是"只要动画不要 demo"能成立的原因。

## 3. 内容锚点 / Canonical anchors

```
/Game/Characters/UEFN_Mannequin/Animations                          动画
/Game/Characters/UEFN_Mannequin/Animations/MotionMatchingData       MM 数据根
        .../MotionMatchingData/Schemas
        .../MotionMatchingData/Databases
        .../MotionMatchingData/Normalization_Sets
/Game/Characters/UEFN_Mannequin/Meshes/SKM_UEFN_Mannequin           网格（闭包入口）
/Game/Characters/UEFN_Mannequin/Meshes/SK_UEFN_Mannequin            骨架（闭包产物）
/Game/Characters/UEFN_Mannequin/Rigs                                IK / 后处理
/Game/Blueprints/Data                                               枚举 / 结构 / Chooser 输入
```

---

## 4. AnimBP 图清单 / AnimBlueprint graph inventory

`SandboxCharacter_Mover_ABP` 共 **136 个图（104 个唯一名）**。
用途：**对照自己迁移后的 ABP，看有没有整块丢失。**

### 4a. 线程安全更新链（worker thread）

```
BlueprintThreadSafeUpdateAnimation
  └─ Update_Logic
       ├─ Update_PropertiesFromCharacter   ← 从 pawn 取已算好的状态
       ├─ Update_EssentialValues
       ├─ Update_States / UpdateStateValues
       ├─ Update_Trajectory
       ├─ Update_MotionMatching
       ├─ Update_MotionMatching_PostSelection
       ├─ Update_AdditiveLean / Update_AimOffset
       ├─ Update_InteractionConstraints / Update_MMIConstraints
       └─ Update_CVarDrivenVariables
```

### 4b. 属性访问器（25 个 `Get_*`，全部是 thread-safe property access）

```
Get_Trajectory              Get_TrajectoryTurnAngle     Get_PoseHistory
Get_PoseHistoryReference    Get_Gait                    Get_DesiredFacing
Get_TotalFacingDelta        Get_LandVelocity            Get_DynamicPlayRate
Get_BlendSpaceInputs        Get_InteractionTransform    Get_ProceduralTargetTime
Get_MMBlendTime             Get_MMInterruptMode         Get_MMNotifyRecencyTimeOut
Get_OrientationWarpingWarpingSpace
Get_OffsetRootRotationMode  Get_OffsetRootTranslationMode
Get_OffsetRootTranslationHalfLife  Get_OffsetRootTranslationRadius
Get_StrideWarpAlpha         Get_StrafeWarpAlpha         Get_StrafeWarpDirection
Get_SlideSlopeOffset        Get_SlideSlopeRotation
```

> 这一组是 `ue-gasp-animgraph-warping` 里那些公式的**参数入口**。
> 迁移后如果 warping 行为不对，先确认这 25 个访问器都在、都标了 thread-safe。

### 4c. 状态机 `State Controller`

状态：`Idle Loop` / `Idle Break` / `Idle Transition` / `Locomotion Loop` /
`Locomotion Transition` / `In Air Loop` / `In Air Transition` / `Slide Loop` /
`Slide Transition` / `Debug Flying Loop` / `Ragdoll` / `Ragdoll In Air` /
`Ragdoll On Ground` / `Ragdoll Animations`

转移图：`Transition` ×27、`AnimationTransitionGraph_0` ×5、`Conduit` ×2、
`CustomTransition`、`AnimationBlendStackGraph_0` ×2

进入/更新回调：`OnStateEntry_{IdleLoop, IdleBreak, IdleTransition, LocomotionLoop,
LocomotionTransition, InAirLoop, InAirTransition, SlideLoop, SlideTransition,
DebugFlyingLoop}`、`OnUpdate_LocomotionTransition`、`OnUpdate_OffsetRootBone`、
`Set_NotifyTransition_ToLoop`、`Set_NotifyTransition_ReTransition`、
`SetBlendStackAnimFromChooser`

### 4d. 转移判定谓词

```
IsMoving   IsStarting   IsPivoting   IsAnimationAlmostComplete
JustLanded_Light   JustLanded_Heavy   JustTeleported   JustTraversed
ShouldTurnInPlace  ShouldSpinTransition
MM Pivot conditions   SM Pivot Conditions
AllowFootPinning   AllowSlopeWarping   EnableSteering   NoRagdoll   In Ragdoll
```

### 4e. 分层 / 程序化 / 其它

```
AnimGraph                      顶层
AdditiveLeans   AimOffset      叠加层
Procedural_PreLayering   Procedural_FullBody   Procedural_Feet
Biped_FootPlacement_OnBecomeRelevant
Blend Out Pose
EventGraph   InitializeMoverPredictor   ← Mover profile 专有
Set_InteractionTransform
DebugDraws   SM Transition Debug Events
```

> `InitializeMoverPredictor` 是**只在 Mover profile 出现**的图。
> 迁移的是 CMC profile 却看到它（或反过来看不到它），说明拿错了 ABP。

---

## 5. 怎么重新生成这张表

```powershell
$env:GASP_MANIFEST_OUTPUT = "<OUT>\manifest.json"; $env:GASP_PROFILE = "Mover"
& "<ENGINE>\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" "<SOURCE_SAMPLE>\GameAnimationSample.uproject" `
    -run=pythonscript -script="<SKILL>\scripts\unreal_gasp_audit.py" `
    -unattended -nop4 -nosplash -nullrhi -nosound -UTF8Output
```

manifest 里有 `class_counts` / `packages` / `files` / `anim_blueprint_graphs` /
`target_skeleton` / `engine_version`，本文件的每张表都是它的投影。
