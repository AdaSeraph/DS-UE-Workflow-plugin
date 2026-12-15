# 项目 01：GASP 核心架构蒸馏方法

本文件记录 GASP 核心架构在 UE 5.8 中的可复现蒸馏路径。目标是把 CMC、Mover 2.0、Motion Matching、BlendStack Sample Steering 与 Control Rig 组织成一条可审计的 L0–L6 流程。实现通过 AnimLoco 的 JSON MCP 工具完成，写入范围固定在 `/Game/_AnimBuild/`。

## 1. 目标与边界

项目 01 面向同时包含 CMC 角色、Mover 角色、PoseSearch 数据和 Control Rig 的 GASP 宿主。宿主工程、编辑器进程和 MCP 通道必须独立于其他蒸馏工作流。项目专用 MCP 端口是 `8011`，客户端通过 `ANIM_BUILD_MCP_PORT=8011` 或显式 `http://127.0.0.1:8011/mcp` 连接。

蒸馏产物分为三类。

1. L0–L2 的骨架、动画和位移来源证据。
2. L3–L5 的 PoseSearch、Chooser、AnimGraph、Property Access 和 Control Rig 构建描述。
3. L6 的编译、脏包、PIE 连续性与负向反证记录。

原始动画扫描结果属于输入证据，按许可证保存于外部 intake 目录，不写入公共技能或插件源文件。

## 2. L0–L2 证据链

### L0 骨架和几何剖面

`profile_skeleton` 先读取骨架和使用该骨架的 Skeletal Mesh，再从参考姿势推导根骨、骨盆、脊柱、四肢链、足端、辅助骨和前向轴。父子关系缺失时报告不可剖面，不能按骨名猜测。四足机甲的代理足骨必须由 Control Rig construction graph 添加，静态层级中的代理骨不会进入 AnimBP 运行时。

### L1 动画分类

`describe_anim` 与 `classify_anims_in_folder` 组合名称证据和关键骨运动。分类结果保留冲突标记，不能用名称覆盖运动证据。以下情况必须单独记录。

- 根位移超过身高比例但动画关闭根运动时，标记为 `root_motion_disabled`，从代码驱动的 Motion Matching 库排除。
- 根骨不动而足端携带位移时，标记为 in-place，可继续进入 PoseSearch。
- 攻击、受击和倒地动作需要名称或配对证据，单凭全身速度不能可靠区分。

### L2 位移所有者和轨迹来源

对 CMC、Mover 和纯动画角色分别运行 `inspect_character_movement`、`inspect_mover_modes`、`compare_cmc_and_mover` 与 `get_trajectory_source`。记录以下契约。

- CMC 由 CharacterMovementComponent 提供速度、加速度、刹车和旋转。
- Mover 由 Mover Component、模式节点和 TrajectoryPredictor 提供位移与预测轨迹。
- Pose History 的 `bGenerateTrajectory` 为真时，轨迹来自移动组件，AnimBP 不应重复生成一份轨迹。
- 角色的 displacement owner、AnimBP 和 Chooser 输入必须在资产报告中可追溯。

## 3. L3 Motion Matching 数据层

### 3.1 四套 Schema

为不同状态建立四套可比较的 Schema，命名可按宿主规范映射到 `PSS_Default`、`PSS_Idle`、`PSS_Stop` 和 `PSS_Jump`。每套 Schema 的轨迹样本、足端位置/速度和骨盆朝向都使用同一套单位与归一化组。轨迹通道权重必须显式写为 `1.0`，不能依赖 UE 5.8 构造默认值。

- `Default` 覆盖行走、跑步、冲刺、转向和起步。
- `Idle` 保留静止、待机和原地转身。
- `Stop` 使用停步片段，并设置较高的 continuing-pose cost，避免停步后回到错误的循环。
- `Jump` 使用起跳、空中和落地片段，按动作阶段切分搜索区间。

跨库的 `UPoseSearchNormalizationSet` 统一足端和骨盆特征的尺度。每个数据库报告 `PoseSearchMode`、`ContinuingPoseCostBias`、基础/循环代价、Tags 和索引姿态数。`Stops`、`Pivots`、`TurnInPlace` 等标签由 Chooser 和中断策略共同使用。

### 3.2 Chooser 与索引

Chooser 以移动状态、速度、起步/转轴标志和姿态为上下文。每个数据库在写入后同步建立索引，并通过 `dump_database` 或 `probe_database` 确认索引姿态数大于零。空数据库、未索引数据库和只有 forward clip 的库都必须保留为负向测试样本。

## 4. L4 AnimGraph 与 BlendStack Sample

Motion Matching 的输出进入 Pose History 和 BlendStack Sample 子图。标准 Sample 链是：

```text
BlendStackInput
  -> LocalToComponent
  -> OrientationWarping(TargetTime=0)
  -> ResetRoot
  -> Steering
  -> Steering
  -> ComponentToLocal
  -> Output
```

节点属性要同时更新 `FAnimNode_*` 结构体和暴露的 `UEdGraphPin` 默认值。仅写结构体会在编译时被引脚默认值覆盖。Steering、速度、移动方向和轨迹预测值通过 Property Access 绑定到 AnimInstance 的只读计算路径。绑定路径在保存后用 `dump_property_access_bindings` 回读。

Stride Warping、Orientation Warping 和 Foot Placement 依赖骨架剖面提供的腿链。Stride Scale 必须限制在可接受范围并平滑过渡，起步帧的根运动速度接近零时不能直接用速度比值。只有 forward 动画的库不能通过 Orientation Warping 补出横移和后退数据，这一条件必须在覆盖率报告中保留。

## 5. L4 Control Rig

Control Rig 分成两个可审计的图。

- Construction graph 使用 `HierarchyAddBone` 添加骨盆、足端和代理骨，代理骨要绑定到参考姿势中的父骨。
- Forward Solve 使用 `RigUnit_Locomotor` 计算步态，再由 `RigUnit_PBIK` 处理骨盆和足端约束。

`dump_control_rig_graph` 在写入前后导出图名和节点数。`build_or_edit_control_rig` 的请求必须显式列出 construction nodes 和 forward-solve nodes，并在回读中确认 `RigUnit_Locomotor` 与 `RigUnit_PBIK` 存在。

## 6. AnimLoco 写入契约

`AnimLocoBlueprintK2Tools` 覆盖 Blueprint、K2、AnimGraph、BlendStack、Property Access 和 PoseSearch 写入。`AnimLocoControlRigTools` 提供 Control Rig 专用入口。所有写工具遵循相同规则。

1. `dry_run` 默认值为 `true`。
2. 目标包必须位于 `/Game/_AnimBuild/`，越界请求在调用 UE API 前拒绝。
3. 写入通过 `guarded_write` 开启事务，dry-run 或异常都会回滚，并返回 `guard` 元数据。
4. 宿主已有脏包不被清理，`audit_dirty_packages` 必须确认 `/Game/_AnimBuild/` 之外没有新脏包。
5. 一个步骤失败时保留 JSON 错误、目标包和回滚状态，调用方可以重试，不依赖幽灵包。

批量写入顺序固定为 Blueprint/Graph → Schema/Database → Chooser → Control Rig → 编译回读。每一步完成后先读回资产，再进入下一层，避免把编译错误推迟到 PIE。

## 7. L6 验证与并发隔离

离线阶段运行 `<STUDIO>/tools/anim-build/tests/test_codex_01_gasp_core.py`，检查 Python 语法、ToolsetRegistry 导出、方法签名、端口、写保护、BlendStack 链和 C++ bridge 依赖。编辑器阶段运行 AnimLoco in-editor suite，验证 dry-run 回滚、越界拒绝、数据库索引、AnimGraph 回读和脏包审计。

PIE 验收至少覆盖平地行走、跑步、横移、15° 斜坡与台阶、跳跃、起步/停步和四足机甲迈步。连续性判断记录 pelvis snap-back、骨盆跳变、足端 teleport 和胶囊体朝向误差。空 AnimGraph、未索引数据库、缺少横移片段的前向库作为负向反证，结果必须是 `NOT DONE`。

编译通过跨进程 UBT 锁排队。获取锁后只按 `AnimBuildRuntime` 与 `AnimBuildEditor` 模块增量编译，并等待项目01编辑器进程退出和 DLL 句柄释放。停止编辑器只能按 `-ModelContextProtocolPort=8011` 或项目标识精确匹配 PID，不能按进程名全杀。插件同步使用物理复制，避免其他宿主共享 DLL。

## 8. 结果判定

每个阶段输出 `DONE`、`PARTLY DONE` 或 `NOT DONE`，并携带目标资产、工具名、警告、错误和 guard 状态。只有以下条件同时满足才可将项目01标记为 `DONE`。

- 所有必需工具可注册，读写入口名称和 C++ bridge 一致。
- 四套 Schema、数据库索引和 BlendStack Sample 链可回读。
- Control Rig construction 与 Forward Solve 图包含要求的代理骨和求解单元。
- 编译、PIE、负向反证和外部脏包审计全部通过。
- 端口始终为 `8011`，编译锁已释放，宿主和插件副本状态可追踪。
