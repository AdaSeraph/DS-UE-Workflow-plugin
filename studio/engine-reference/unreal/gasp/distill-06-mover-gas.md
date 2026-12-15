# 项目 06：Mover 2.0 + GAS + ALS-GASP 蒸馏方法

本文记录项目 06 在 UE 5.8 中的可复用边界。实现以 `GAR`、`GASP` 和
`DaftMover` 的资产读取为依据，写入通过 AnimLoco MCP 完成。

## 目标架构

角色的位移所有权交给 `UMoverComponent` 或 `UCharacterMoverComponent`。
Mover 的 `FName` 模式表承载 `Walking`、`Falling`、`Sliding` 和项目自定义模式，
而 `UCommonLegacyMovementSettings` 提供速度、加速度、摩擦、制动和跳跃参数。
动画层从 Mover 的实际同步状态读取模式、速度和预测轨迹。不要在动画蓝图中重新
缓存一份输入值，因为网络预测回滚后那份请求值可能与仿真实际采用的值不同。

GAS 能力负责动作意图和蒙太奇生命周期。`GameplayAbility` 蓝图配置能力标签、取消
标签、授予标签和实例化策略。`PlayMontageAndWait` 等异步任务必须把
`OnCompleted`、`OnBlendOut`、`OnInterrupted`、`OnCancelled` 委托分别接到状态处理图，
能力结束时把控制权归还给 Mover。

`ABP_W06_MoverGASPALS` 的主要顺序如下：

1. 从 Mover 读取已完成仿真的模式、速度和预测轨迹。
2. 运行 Motion Matching 与 Overlay 分层，Overlay 的腿和骨盆权重保持为零。
3. 在 `PoseHistory` 之后放置 Ability Slot，避免动作蒙太奇污染搜索历史。
4. 在输出前执行必要的 Hand IK、Motion Warping 和 Inertialization。

## MCP 工具边界

`AnimLocoMoverGasTools` 位于 `Content/Python/animloco/toolsets/mover_gas_toolset.py`，
所有写操作通过 `guarded_write` 执行，默认 `dry_run=True`，允许的包路径默认为
`/Game/_AnimBuild/`。

### `configure_mover_component`

输入角色蓝图路径、MovementModes JSON、SharedSettings JSON、起始模式和 dry-run 标志。
工具通过反射查找 Mover 组件，读取 `MovementModes`、`SharedSettings` 和
`StartingMovementMode` 属性，按输入重建 MovementModes 映射，递归设置可反射字段，并在
dry-run 时回滚事务。MovementModes 也接受带有 `name` 字段的列表形式。

### `create_mover_mode_or_transition_blueprint`

在允许的包路径创建继承自 `UBaseMovementMode` 或
`UBaseMovementModeTransition` 的蓝图。图规范以 JSON 描述函数图、节点和连线，
桥接会保留该 JSON 并按父类添加可用的 override 事件。当前实现没有把任意函数节点和连线
展开成完整图，`GenerateMove`、`SimulationTick` 与 `Evaluate` 的参数形态留给后续版本扩展。

### `create_gameplay_ability_blueprint`

创建 `UGameplayAbility` 子类蓝图并设置能力标签、取消标签、授予标签和实例化策略。
标签数组会转换为 UE 5.8 `FGameplayTagContainer` 的导入文本。图构建保持在工具的专属路径内，
避免修改项目原有能力资产。

### `spawn_latent_task_node`

在指定能力图中创建异步任务节点。委托连线通过 JSON 指定，工具会为节点展开并连接
完成、混出、打断和取消执行引脚。

## 隔离和编译

项目 06 使用 `feat/codex-06-mover-gas` worktree 和 `Init_06` 宿主，MCP 端口固定为
`8016`。`AnimLoco` 插件必须物理复制，其他只读业务插件可以使用目录联接。构建前取得
`_distill/.locks/ubt_compile.lock`，仅编译 `AnimBuildRuntime` 和 `AnimBuildEditor` 模块，
并传入 `-WaitMutex -NoHotReloadFromIDE`。停止编辑器时按
`-ModelContextProtocolPort=8016` 精确匹配 PID，不能结束其他端口的编辑器。

## 验收顺序

1. 用 `detect_architecture`、`inspect_character_movement`、`inspect_mover_modes` 和
   `get_trajectory_source` 读取 `/GAR` 与 `/GASP`。
2. 运行 `test_codex_06_mover_gas.py`，确认工具注册、Python 语法、反射桥接、dry-run
   回滚和允许路径检查。
3. 在 `/Game/_AnimBuild/W06_PureMoverGAS/` 纯 MCP 创建 Pawn、SlideMode、Jump/Attack
   Ability 和 Mover GASP AnimBP。每个蓝图都必须返回 `compile_and_report == DONE`，
   外部脏包为零。
4. 运行单机 PIE，验证移动、滑铲、攻击蒙太奇和 Mover 控制权归还。
5. 在 Listen Server + 一个 Client、100ms 延迟下复测移动预测与蒙太奇同步，确认没有
   抖动或异常拉回。

本次 06 执行已在隔离 host 中保存 `BP_W06_MoverPawn`、`BP_W06_GroundedMode`、
`GA_W06_MovementAbility` 和 `GA_W06_BoundAbility`，并通过 MCP 实测 Mover 配置、
GameplayAbility 标签、PlayMontageAndWait 工厂节点和五个委托绑定。PIE 以及 Listen Server
网络复测仍需在具备游戏输入和地图启动条件的运行环境中执行。

## 已知边界

Mover 是实验性插件，`GenerateMove` 使用离散参数，`SimulationTick` 和 Transition
`Evaluate` 使用打包的 `FSimulationTickParams`。工具只通过反射操作这些类型，避免在
AnimLoco 编辑器模块中引入 Mover 或 GameplayAbilities 的编译期硬依赖。
