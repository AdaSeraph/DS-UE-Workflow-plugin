---
name: ue-gasp-data-contracts
description: 'GASP-style locomotion data contracts: one 4-function interface plus per-consumer structs, so CMC/Mover backends swap with no downstream change. Triggers on locomotion architecture, CMC to Mover, decouple animation from pawn. 中文触发：角色数据契约/动画和角色解耦/BPI 接口/蓝图到处 Cast。'
user-invocable: true
metadata:
  version: 1.1.0
  verified: 2026-08-14 — 从 Epic Game Animation Sample 的 .uasset 二进制直接提取（枚举取值、结构体成员、接口函数签名均为提取事实，非转述）
  risk: safe
  argument-hint: '[locomotion data-contract question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-gasp-data-contracts/SKILL.md
---

> **DSH invocation:** `/ue-gasp-data-contracts [locomotion data-contract question]`

# GASP 数据契约层

蓝图工程最常见的失控源是「到处 Cast 到具体角色类然后拿变量」。一旦这么写，
换移动后端、加第二种角色、让 AI 复用同一套动画，全部要改一遍下游。

GASP 的解法是把跨系统调用压缩成 **一次接口调用 + 一次结构体解包**。
本篇给出那套契约的完整定义，以及为什么是这个形状。

## Activation / 何时用

- **Mandatory** —— 新建任何要被动画/相机/AI 共同消费的角色类时，先定契约再写逻辑
- Trigger —— 发现 AnimBP 里在 `Cast<ASomeCharacter>(TryGetPawnOwner())` 然后读变量
- Trigger —— 要在同一工程里并存两套移动实现（如 CMC 与 Mover）做对照
- Trigger —— 想让 AI 与玩家共用同一条输入/动画管线
- Trigger —— 准备复刻或扩展 GASP 式 locomotion，处于「先建什么」阶段

**不适用**：单一角色、单一移动实现、且确定不会加第二种的小项目——
这层抽象的收益来自「有第二个实现」，只有一个实现时它是纯开销。
纯 C++ 工程可直接用 `UINTERFACE` + `USTRUCT`，本篇的结构照搬，但不必走 UserDefinedStruct。

## 1. 两个接口

### `BPI_<Project>Character_Pawn` —— 只有 4 个函数

```
Getters:
  Get_PropertiesForAnimation()  -> S_CharacterPropertiesForAnimation
  Get_PropertiesForCamera()     -> S_CharacterPropertiesForCamera
  Get_PropertiesForTraversal()  -> S_CharacterPropertiesForTraversal
Setter:
  Set_CharacterInputState(S_PlayerInputState)
```

这是全工程唯一的耦合面。下游（AnimBP、相机、穿越组件、Foley、SmartObject、StateTree）
只认这个接口，不认具体角色类。

### `BPI_<Project>Character_ABP` —— 必须标 `bThreadSafe`

```
  Get_Gait()                    -> E_Gait
  Get_PoseHistory()             -> PoseHistoryReference
  Get_InteractionTransform()  /  Set_InteractionTransform(Transform)
  Set_NotifyTransition(ReTransition, ToLoop)
```

反向接口：让 Pawn 侧组件（如穿越逻辑）能问动画层要 PoseHistory。
**漏标 `bThreadSafe` / `BlueprintThreadSafe` 会导致多线程动画更新下崩溃或数据竞争。**

## 2. 核心设计：按消费者切分契约

不要做一个大而全的 `GetCharacterProperties`。GASP 切了三份，字段数 18 / 4 / 6：

| 结构体 | 消费者 | 字段 |
|---|---|---|
| `S_CharacterPropertiesForAnimation` | AnimBP | 18 个（见 §3） |
| `S_CharacterPropertiesForCamera` | 相机 | `CameraMode, CameraStyle, Gait, Stance` |
| `S_CharacterPropertiesForTraversal` | 穿越组件 | `Capsule, Mesh, MotionWarping, Gait, MovementMode, Speed` |

**理由（接口隔离原则）**：任一消费者的需求变化不应污染其他消费者的契约。
相机加一个字段，动画侧不必重编译；穿越改签名，相机不受影响。

**附带收益**：结构体是值拷贝，天然对多线程动画更新友好——
接口返回一份快照，动画线程读快照，不碰 Pawn 的活数据。

## 3. 结构体全表

```
S_PlayerInputState   纯意图，5 个 bool
  WantsToAim, WantsToCrouch, WantsToSprint, WantsToStrafe, WantsToWalk

S_MoverCustomInputs  进入网络仿真的输入（Mover 后端专用，判据见 ue-gasp-mover-pipeline）
  Gait, MovementDirection, RotationMode, RotationOffset, ControlRotationRate, WantsToCrouch

S_CharacterPropertiesForAnimation  (18)
  ActorTransform, Velocity, InputAcceleration, OrientationIntent,
  CurrentMaxAcceleration, CurrentMaxDeceleration, SteeringTime,
  Gait, Stance, RotationMode, MovementMode, MovementDirection, InputState,
  AimingRotation, GroundLocation, GroundNormal, JustLanded, LandVelocity

S_CharacterPropertiesForCamera     CameraMode, CameraStyle, Gait, Stance
S_CharacterPropertiesForTraversal  Capsule, Mesh, MotionWarping, Gait, MovementMode, Speed

S_ChooserOutputs    UseMM, Tags, BlendTime, BlendProfile, StartTime, MMCostLimit
S_BlendStackInputs  Anim, Loop, BlendTime, BlendProfile, StartTime, Tags
S_MovementDirectionThresholds  FL, FR, BL, BR
```

### `S_ChooserOutputs.UseMM` —— 最容易被忽略的一个字段

Chooser 的输出里带一个开关，决定**这次到底走不走 Motion Matching**。
MM 不是唯一路径，而是 Chooser 的一个分支：需要精确控制的片段（过场、交互、穿越）
直接指定动画走 BlendStack，其余交给 MM。

不设这个开关的后果：所有动画都被迫进 MM 数据库，精确控制的片段会被 MM 挑走或改帧。

## 4. 枚举全表

```
E_Gait                  Walk, Run, Sprint
E_MovementState         Moving, Idle
E_MovementMode          OnGround, InAir, Sliding, Traversing
E_RotationMode          OrientToMovement, Strafe, Aim
E_Stance                Stand, Crouch
E_MovementDirection     F, B, LL, LR, RL, RR
E_MovementDirectionBias LeftFootForward, RightFootForward
E_TraversalActionType   None, Vault, Hurdle, Mantle
E_AnalogStickBehavior   Fixed/Variable Speed × Single Gait/Walk-Run
```

### `E_MovementDirection` 的 LL/LR/RL/RR 是设计要点，不是命名随意

**不是**「左 / 右」，而是：

```
LL = 朝左 · 左脚在前      LR = 朝左 · 右脚在前
RL = 朝右 · 左脚在前      RR = 朝右 · 右脚在前
```

把**步态相位编进方向枚举**，Chooser 选动画时能直接避开换脚穿模。
对应六条 `Curve_RotationOffset_{F,B,LL,LR,RL,RR}`。

只做 L/R 两档的后果：转向动画有一半概率从错误的支撑脚起步，表现为一次明显的换脚跳变。

### `E_TraversalActionType` 三种语义（引擎资产内嵌 ToolTip 原文）

- **Vault** — 越过薄障碍并落在相近高度的地面（矮栅栏）
- **Hurdle** — 越过薄障碍并进入下落状态（高栅栏，或对面无地板）
- **Mantle** — 攀上物体，不越过

### Traversal 输出契约

Traversal 的 Chooser 以 `FMovementChooserParams` 作为 Struct Context，使用
`OutputEnumColumn` 输出 `EParkourActionType.ParkourAction`。每一行的资产结果必须
和输出值成对保存，最少覆盖 `Hurdle`、`Vault`、`Mantle`。工具链通过
`AnimLocoTraversalMontageTools.build_output_enum_chooser` 编译绑定，并通过
`AnimLocoChooserTools.evaluate_chooser` 返回 `outputs.ParkourAction` 与所选 Montage。

Traversal Montage 的 Motion Warping 同步点固定使用三个语义名称：
`FrontLedge`、`BackLedge`、`BackFloor`。窗口来自根骨和手脚轨迹分析，不应依赖
硬编码帧号。NotifyState 的 `WarpTargetName`、`bWarpTranslation`、
`bWarpRotation`、`bIgnoreZAxis` 属于可审计的反射字段。

## 5. 陷阱

**蓝图 UserDefinedEnum 删值会留洞。** 参考实现里 `E_MovementMode` 的枚举值从
`NewEnumerator4` 开始——说明前面删过。已序列化的旧数据会错位。
**改枚举前先确认没有已保存的引用**（关卡实例、DataAsset、Chooser 行）。

**接口函数的返回结构体一旦改字段，所有实现方都要重编译。** 这是接口隔离原则要切三份的现实理由。

## Verification Checklist

- [ ] Pawn 接口的函数数量 ≤ 5，且按消费者切分而非合成一个大结构体
- [ ] ABP 侧接口标了 `bThreadSafe` / `BlueprintThreadSafe`
- [ ] 下游系统（AnimBP / 相机 / 穿越 / AI）内**没有** `Cast` 到具体角色类的节点
- [ ] `E_MovementDirection` 编码了步态相位（LL/LR/RL/RR），不是只有 L/R
- [ ] `S_ChooserOutputs` 里有 `UseMM` 之类的「绕过 MM」开关
- [ ] `S_PlayerInputState` 只含意图（WantsToX），不含已解算的速度/方向
- [ ] 改过的 UserDefinedEnum 确认没有已序列化的旧引用
- [ ] AI 通过 `Set_CharacterInputState` 写意图，而不是直接驱动移动
- [ ] Traversal Chooser 的 OutputEnum 行同时保存 Montage 结果和 `ParkourAction`
- [ ] Traversal 的三个 Warp 窗口使用语义名称，且由轨迹分析得出时间范围

## Related / 相关

- `ue-gasp-mover-pipeline` —— 仿真侧：哪些字段必须进网络仿真输入
- `ue-gasp-motion-matching-data` —— Chooser 如何消费这些枚举做决策
- `ue-gasp-animgraph-warping` —— AnimBP 如何消费 `S_CharacterPropertiesForAnimation`
- `ue-uasset-forensics` —— 本篇事实的提取方法
- `ue-blueprint-specialist`（agent）—— 蓝图架构评审
