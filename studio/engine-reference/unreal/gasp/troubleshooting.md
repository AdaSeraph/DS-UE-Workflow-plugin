# GASP / Mover / Pose Search — 调试命令、故障卡片、术语、版本矩阵

> **Span.** Console names in §1 were grepped from the **UE 5.8.4** source build (`D:/UE_5.8`,
> `Build.version` 5.8.4) on 2026-11-03 — file shown per row. They are `source-verified` for
> 5.8.4 only; on another pin re-run the grep in §1.4. Cards in §2 cite where each cause/fix was
> distilled from; a card without a source is not written.

## 1. 调试入口（source-verified, 5.8.4）

### 1.1 动画节点 CVar（`a.AnimNode.*`）

| Name | Defined in |
|---|---|
| `a.AnimNode.MotionMatching.DebugDrawQuery` / `DebugDrawCurResult` / `DebugDrawInfo` / `DebugDrawInfoVerbose` / `DebugDrawInfoHeight` / `DebugPlayRateEnabled` | `Plugins/Animation/PoseSearch` |
| `a.AnimNode.BlendStack.Enable` / `UseBlendCurveFixes` | `Plugins/Animation/BlendStack` |
| `a.AnimNode.OffsetRootBone.Enable` / `Debug` / `ModifyBone` | `Plugins/Animation/AnimationWarping` |
| `a.AnimNode.OrientationWarping.Enable` / `Debug` / `Debug.Transparency` / `Verbose` | same |
| `a.AnimNode.StrideWarping.Enable` / `Debug` / `Verbose` | same |
| `a.PoseSearchTrajectory.FacingFromMesh` / `UseWarpedMontage` | `Plugins/Animation/PoseSearch` |
| `a.PoseSearchInteraction.Enabled` / `CacheIslands` / `DiagnoseTickDependencies` / `GenerateAnimContextInfosMethod` / `LoglandsTickDependencies` | same（多角色交互） |

> `a.MotionMatching.*`（无 `AnimNode.`）在 5.8.4 的 PoseSearch / AnimationWarping / BlendStack /
> Chooser 插件源码中**没有**定义（§1.4 的 grep）；看到这种写法先在你的引擎里重查。

### 1.2 Mover

| Name | Kind | Defined in |
|---|---|---|
| `Mover.LocalPlayer.ShowTrajectory` / `ShowTrail` / `ShowCorrections` | console command (cheat) | `Mover/Private/MoverModule.cpp` |
| `mover.debug.LogSimProxyMontageReplication` | CVar | `DefaultMovementSet/CharacterMoverComponent.cpp` |
| `mover.debug.LogAnimRootMotionSteps` / `LogRootMotionAttrSteps` / `DisableRootMotionAttributes` / `EnableGameplayTagLog` / `MaxMoveIntentDrawLength` / `OrientationDrawLength` | CVar | `Plugins/Experimental/Mover/Source` |

`Mover.IsFalling`、`Mover.IsOnGround`、`Mover.SkipAnimRootMotion`、`Mover.Stance.IsCrouching`…
是 **GameplayTag**（`MoverTypes.cpp` `UE_DEFINE_GAMEPLAY_TAG_COMMENT`），不是命令——AnimBP / Chooser
可以直接用 `GameplayTagColumn` 读它们。

### 1.3 编辑器工具

Rewind Debugger（录制后逐帧看 MM 选了哪个数据库/帧、cost 分解）· Pose Search Debugger ·
`showdebug animation`。插件自带（非引擎）的 `gasp.*` CVar 见 [`community-ports.md`](community-ports.md) §2。

### 1.4 在另一个版本上重新核对

```bash
UE=/d/UE_5.8/Engine/Plugins
grep -rhoE '"a\.(AnimNode\.)?(PoseSearch|MotionMatching|BlendStack|OrientationWarping|StrideWarping|OffsetRootBone)[A-Za-z0-9_.]*"' \
  --include=*.cpp $UE/Animation/PoseSearch $UE/Animation/AnimationWarping $UE/Animation/BlendStack | sort -u
grep -rhoE '"(Mover|mover)\.[A-Za-z0-9_.]*"' --include=*.cpp $UE/Experimental/Mover/Source | sort -u
```

## 2. 症状 → 原因 → 修复

### 多人：模拟代理运动匹配抖动 / 橡皮筋
- **原因**：NPP 默认 ticking 下模拟代理的轨迹不连续，MM 基于错误轨迹选帧。
- **修复**：`DefaultNetworkPrediction.ini` 改 `PreferredTickingPolicy=Independent`（GASP-Refactored
  README、FGMovement README 各自给出同一修复）；CMC 角色见 `/ue-gasp-multiplayer-replication`。
- **来源**：[`community-ports.md`](community-ports.md) §5。版本：两仓库分别声明 5.4+ / 5.8。

### CMC 与 Mover 共存时，Mover 角色在客户端冻结
- **原因**：本地操控 CMC 时 NPP 时钟不前进，其他 Mover 的包被当作未来数据丢弃。
- **修复**：PlayerController 上挂一个无物理 dummy Mover 维持时钟（GameCoreFramework 的做法）。
- **来源**：[`community-ports.md`](community-ports.md) §4（repo docs，未在代码上验证）。

### Overlay 把腿也带歪 / 下半身被武器姿势覆盖
- **原因**：分层曲线缺失或 Layered Blend 的骨骼分支起点太低。
- **修复**：Overlay 姿势动画上补 `LayerLegs` / `LayerPelvis` 等曲线；见 `/ue-gasp-overlay-layering`。
- **来源**：[`als-gasp-mapping.md`](als-gasp-mapping.md) §3。

### Bool 列的 Chooser 行在导出里全是空
- **原因**：5.8.4 中 `FBoolColumn` 的有效数据在 `RowValuesWithAny`，`RowValues_DEPRECATED` 是旧字段。
- **修复**：已修入 `<STUDIO>/tools/anim-dump/mcp-extension/Cpp/UnrealMCPAnimDumpCommands.cpp`（优先
  `RowValuesWithAny`，从不回退到 `*_DEPRECATED`）。
- **来源**：`Plugins/Chooser/Source/Chooser/Public/BoolColumn.h`（5.8.4）。

### MM 选到不相干片段（退出 Montage / Traversal 的一瞬间 pop）
见 `/ue-gasp-animgraph-warping` §症状表（Pose History 断开）。

### 脚滑
见 `/ue-animation-transition-math`（速度不匹配 → Stride Warping）与 [`principles.md`](principles.md) Part 1。

## 3. 术语表（中英）

| English | 中文 | 一句话 |
|---|---|---|
| Motion Matching (Pose Search) | 运动匹配 | 每帧在数据库中按特征 cost 搜最接近的动画帧 |
| Pose Search Schema (PSS) | 特征模式 | 定义特征通道（轨迹/姿势/速度/朝向）、采样时间、权重 |
| Pose Search Database (PSD) | 姿势数据库 | 一组动画 + Schema，被搜索的对象 |
| Chooser Table (CHT) | 选择表 | 列式过滤管线：上下文 → 过滤列 → 输出（PSD / Montage / 值） |
| Proxy Table | 代理表 | 资产层依赖注入：按 Key 间接引用 Chooser |
| Pose History | 姿势历史 | 记录过去姿势/轨迹供 MM 查询 |
| Trajectory | 轨迹 | 过去 + 预测未来的根运动采样 |
| Continuing Pose Cost Bias | 持续姿势偏置 | 负值让当前片段更容易继续，减少跳帧 |
| Offset Root Bone | 根骨偏移 | 解耦胶囊与网格的平移/旋转 |
| Orientation / Stride Warping | 朝向 / 步幅扭曲 | 修正方向差与速度差 |
| Inertialization / Dead Blending | 惯性化 / 死区混合 | 无源姿势的过渡衰减 |
| Motion Warping | 动作扭曲 | Montage 按 Warp Target 对齐（Traversal） |
| Movement Mode / Modifier / Layered Move / Transition | 移动模式 / 修饰器 / 叠加移动 / 转换 | Mover 的四类可插拔逻辑 |
| Sync State / Input Cmd | 同步状态 / 输入命令 | Mover 回滚网络中被预测与校正的数据 |
| Overlay State / Layering Curves | 叠加状态 / 分层曲线 | ALS：按部位决定 Overlay 权重 |
| Linked Anim Layer | 链接动画层 | 运行时可替换的子图（Overlay 的载体） |

## 4. 版本矩阵（只列本目录有出处的项）

| 功能 | 5.4 | 5.5 | 5.6 | 5.7 | 5.8 | 出处 |
|---|---|---|---|---|---|---|
| Motion Matching 正式可用、Chooser | ✓ | ✓ | ✓ | ✓ | ✓ | `../VERSION.md` 5.4 行 |
| Mover 插件（Experimental） | ✓ | ✓ | ✓ | ✓ | ✓ | FGMovement 要求 5.4+ |
| GASP-Refactored 插件版本 | — | 1.3 | 1.11 | 1.12 | 2.0 | 其 README |
| Epic MCP Server 插件 | — | — | — | — | ✓ | `../VERSION.md`、`D:/UE_5.8/Engine/Plugins/Experimental/ModelContextProtocol` |
| `AnimationAssistantToolset`（MCP，Sequencer/Control Rig） | — | — | — | — | ✓ (5.8.4 源码) | §5 |
| `a.AnimNode.*` 名称如 §1 | ? | ? | ? | ? | ✓ (5.8.4) | §1 — 其他版本 **NOT SOURCEABLE**，按 §1.4 重查 |

## 5. 官方 MCP 能做到哪一步（5.8.4）

`Engine/Plugins/Experimental/Toolsets/` 下与动画相关的只有 `AnimationAssistantToolset`
（`Content/Python/animation_toolset/toolsets/`：`sequencer`、`keyframing`、`controlrig`、
`controlrig_sequencer`、`custom_bindings`、`import_export`、`outliner`、`conditions`）和
`SequencerAnimMixerToolset`。**没有** AnimBP 图、Chooser、PoseSearch 的读写工具——这些仍走
`<STUDIO>/tools/anim-dump/`（MCP 通道 `anim-dump`）或无头导出 `<STUDIO>/tools/anim-dump/headless/`。
