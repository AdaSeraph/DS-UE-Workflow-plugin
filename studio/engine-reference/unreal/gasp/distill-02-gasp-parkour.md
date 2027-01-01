# GASP Traversal 蒸馏方法（项目 02）

本文记录项目 02 的 Traversal 数据契约、几何推断和 Motion Warping 时间窗。
目标宿主是 `Unreal-3rd-Person-Parkour/GameAnimationSample.uproject`，MCP 通道固定为
`http://127.0.0.1:8012/mcp`。项目 02 不连接共享的 `8000` 端口。

## 输入与输出

离线合成器位于 `<STUDIO>/tools/anim-build/traversal_synthesizer.py`，只依赖 Python 标准库。
输入是 JSON 对象，`samples` 至少包含两个按时间递增的采样点。每个采样点使用厘米和秒，
并携带根骨、双手和双脚轨迹。

```json
{
  "samples": [
    {
      "time": 0.0,
      "root": [0, 0, 50],
      "hands": [[-20, 80, 105], [20, 80, 105]],
      "feet": [[-15, 0, 0], [15, 0, 0]]
    }
  ],
  "obstacle": {
    "front_ledge": [0, 110, 140],
    "back_ledge": [0, 170, 140],
    "back_floor": [0, 320, 0],
    "top_z": 140,
    "floor_z": 0
  }
}
```

`obstacle` 是可选的。编辑器侧的 Traversal trace 能提供三个精确点时，优先把它们放入
输入。离线没有 trace 时，合成器从手部接触范围、根骨移动和脚部最低点推断估计值。两种
模式都会输出相同的数据契约，便于先做纯 Python 单测，再通过 MCP 写入 Chooser 和 Montage。

输出包含以下字段。

- `geometry.height_cm` 是 `top_z - floor_z`。
- `geometry.span_cm` 是 `BackLedge` 与 `FrontLedge` 沿前进轴的距离。
- `warp_windows` 按 `FrontLedge`、`BackLedge`、`BackFloor` 顺序给出 `start_time` 和
  `end_time`。时间来自轨迹接触和穿越条件，不能写死帧号。
- `metrics.window_order_valid` 和 `metrics.landing_height_error_cm` 用于进入编辑器前的
  快速门禁。

## 几何与时间窗

### 障碍高度和跨度

高度使用手部最高轨迹与脚部低位基线的差值。提供 `top_z` 或 `floor_z` 时使用测量值，
避免角色脚底偏移或动画根骨偏移改变估计。跨度沿 `forward_axis` 计算，默认是 UE 常见的
局部 `Y` 轴。反向移动使用 `--reverse` 或 `forward_sign=-1`，不会复制一份算法。

三个点的语义保持和 GASP Traversal 合约一致。

1. `FrontLedge` 是前缘接触点，决定手部第一次挂住障碍的目标。
2. `BackLedge` 是后缘接触点，决定身体越过顶部后的第二个同步目标。
3. `BackFloor` 是后方落脚平面，决定根骨和脚部结束对齐的目标。

### Warp 窗口

窗口由采样信号产生，不使用动画总帧数或固定帧号。

1. `FrontLedge` 选手部高度进入顶部容差并接近前缘的连续区间。
2. `BackLedge` 选手部仍在顶部容差内且根骨越过后缘的区间。
3. `BackFloor` 只在后缘窗口结束后寻找脚部接近落脚平面的区间，因此初始站立姿态不会
   被误判成落地事件。

稀疏采样时，窗口边界扩展到相邻采样时间，保持事件覆盖而不会假设固定采样率。默认接触
容差按障碍高度计算，并限制在 5–20 cm。需要匹配已知资产的离线回归时可显式传入
`--tolerance-cm`。

## CLI 与 MCP 接线

```powershell
$env:ANIM_BUILD_MCP_PORT = "8012"
py -X utf8 "$DSH_UE_STUDIO_ROOT/tools/anim-build/traversal_synthesizer.py" `
  .\traversal-input.json --port 8012 --pretty `
  --output .\traversal-report.json
```

端口验证在解析输入前执行。`8000` 和任何不是 `8012` 的端口都会返回非零退出码，防止
项目 02 把请求发到其他工单的编辑器。编辑器侧的 MCP toolset 可以把报告中的三组时间窗
转换为 `UAnimNotifyState_MotionWarping` 的 `WarpTargetName` 和 NotifyState 时间区间，
随后再写入 `BranchIn`、`BlockTransition` 和 `EarlyTransition` 标记。

合成器只返回数据，不保存 `.uasset`。真正的写入必须由 AnimLoco 的 `guarded_write` 完成，
并限制在 `/Game/_AnimBuild/`。因此离线测试可以在没有 UE 编辑器的环境运行，也不会产生
外部脏包。

## 验收门禁

先运行专属标准库测试。

```powershell
py -X utf8 "$DSH_UE_STUDIO_ROOT/tools/anim-build/tests/test_codex_02_gasp_parkour.py"
```

进入 UE 后，使用 `run_editor.py --url http://127.0.0.1:8012/mcp` 运行 Chooser 与 Montage
回滚单测，再用 `compile_and_report` 检查 `CHT_PureTraversal` 和
`BP_PureParkourCharacter`。纯 MCP 资产应覆盖 1.0 m Hurdle/Vault、1.5 m 中墙、2.2 m
高台 Mantle 和上方有挡板的拒绝案例。PIE 落点高度误差目标是 `<= 5 cm`，压顶挡板必须拒绝
翻越，外部脏包保持为 `0`。

## 限制与后续桥接

该模块只解决与编辑器无关的几何和时间窗决策。Chooser 全列写入、MotionWarping
NotifyState 反射、用户结构体/枚举、K2 射线图和 UE 资产编译属于 AnimLoco C++/Python
专属分片。桥接时应保留本报告中的 `target_name` 和时间值，不重新根据帧号计算窗口。
