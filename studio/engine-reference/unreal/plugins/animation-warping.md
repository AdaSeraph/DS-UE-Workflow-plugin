# AnimationWarping — 引擎参考快照

> **Version span:** source-verified on the 5.8 branch. Apply to a project pinned to another version only after
> re-checking with `/learn-engine-api learn <ENGINE> <plugin>` (`../VERSION.md` § How to read this reference).

**Plugin root**: `Engine/Plugins/Animation/AnimationWarping`
**Headers**: `Source/Runtime/Public/BoneControllers/`

---

## 已核实 [V] —— 直接对源码确认，可据此写代码

### `FAnimNode_OrientationWarping`

`AnimNode_OrientationWarping.h`

| 成员 | 5.8 默认值 | 行 |
|---|---|---|
| `MinRootMotionSpeedThreshold` | `10.0f` | :68 |
| `DistributedBoneOrientationAlpha` | `0.5f` | :109 |
| `MaxCorrectionDegrees` | **`180.f`** | :124 |

**公式**（源码注释原文）：

```
Orientation = RotationBetween(RootMotionDirection,  LocomotionDirection)
Orientation = RotationBetween(RootMotionDirection, -LocomotionDirection)   // 超 MaxCorrectionDegrees 后
```

> ⚠️ **已发现的文案陷阱**：该属性的 tooltip 散文写「default: 90 degrees」，
> 与源码声明的 `= 180.f` 不符。**以 `= <值>` 的声明为准**，tooltip 散文会过时。
> 这条是从 GASP 资产里提取 tooltip 时踩到的，已回改 `docs/GASP-Principles.md`
> 与 `ue-gasp-animgraph-warping`。

### `FAnimNode_StrideWarping`

`AnimNode_StrideWarping.h`

| 成员 | 5.8 默认值 | 行 |
|---|---|---|
| `StrideScale` | `1.f` | :52 |
| `MinRootMotionSpeedThreshold` | `10.0f` | :67 |
| `StrideScaleModifier` | `FInputClampConstants` | :83 |
| `bClampIKUsingFKLimits` | `true` | :110 |
| `StrideScaleModifierState` | `FInputClampState`（运行时态） | :186 |
| `ActualStrideScale` | `1.f`（运行时态） | :192 |

**公式**（源码注释原文，`:55`）：

```
StrideScale = (LocomotionSpeed / RootMotionSpeed)
```

---

## Runtime-open —— 头文件settle不了，需要跑起来验

- `StrideScaleModifier` 的钳制/插值参数取多少合适 —— 与具体动画的根运动速度分布有关
- `DistributedBoneOrientationAlpha` 在自家骨架上的最佳分配（脊椎节数不同结果不同）
- Warping Alpha 曲线的门控阈值（`Vector_IsNearlyZero` 的容差）
- OrientationWarping 与 StrideWarping 的相对先后（源码不强制，需实测）

---

## Sources

```
Engine/Plugins/Animation/AnimationWarping/Source/Runtime/Public/BoneControllers/AnimNode_OrientationWarping.h:68,109,124
Engine/Plugins/Animation/AnimationWarping/Source/Runtime/Public/BoneControllers/AnimNode_StrideWarping.h:52,55,65,67,83,110,186,192
```

`Source-confirmed against UE engine source, branch 5.8 @ 41cc5887dfbf (Build.version 5.8.1), on 2026-08-14`
