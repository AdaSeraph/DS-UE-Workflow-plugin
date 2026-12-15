# W05 GASPALS Hybrid Overlay 蒸馏方法

## 目标

W05 将 GASPALS 的 Motion Matching、ALS Overlay Pose 和武器分层合并到可复用的原生 UE 5.8 AnimGraph 工作流。生成资产只写入 /Game/_AnimBuild/W05_*/，源工程资产保持只读。

原生图使用 LayeredBoneBlend、ApplyAdditive、TwoWayBlend、LinkedInputPose、缓存姿势、双手 TwoBoneIK 和 ModifyBone。生成图不依赖 AnimGraphNode_AnimBuildLayering。

## 输入拆解

在执行写入前，通过 MCP 8015 完成以下只读检查：

- 架构、跨架构映射、角色姿势路径和 Overlay Linked Layer。
- ABP_SandboxCharacter、ABP_LayerBlending、ALI_OverlayPose、Overlay 基类和派生武器蓝图。
- Overlay AnimSequence 的曲线、骨骼几何和腿部隔离。
- Skeleton profile、Pose Search Schema、Chooser 和现有编译状态。

profile_skeleton 是骨骼布局的唯一来源。构建器按链角色计算 Legs、Pelvis、Spine、Head、Arm 和 Hand IK 分支，禁止写死 GASPALS 专用骨骼名称。

## 原生分层约定

每个 Overlay 分支都保留基础 locomotion 姿势。腿部和骨盆权重固定为零，添加分支负责保留基础运动。上身分支从 Layering_* 曲线读取权重，缺少曲线时由手部相对胸口的组件空间位置推断。

手部推断规则如下：

- 手部落后且低于胸口时保留局部空间摆臂。
- 手部靠近胸口或向前抬起时切换网格空间叠加。
- 双手接近同一持物目标时启用对侧 Hand IK。
- 俯仰扫动通过 AimPitch * (1 - AimSweepAlpha) 解耦，避免重复应用。

所有推断得到的曲线都会烘焙到新的 AnimSequence。每帧写入 Layering_Legs=0 和 Layering_Pelvis=0，并保留源动画不变。

## MCP 工具契约

工具统一返回 AnimLoco envelope，写入操作默认 dry_run=True：

- create_child_anim_blueprint_and_override_assets 创建派生 AnimBlueprint 并设置 Parent Asset Overrides。
- dump_anim_blueprint_asset_overrides 返回父蓝图链、节点 GUID 和覆写映射。
- bake_inferred_layering_curves_to_copy 创建带推断曲线的 AnimSequence 副本。
- build_native_layer_blending_abp 生成骨架自适应的原生分层图。
- build_overlay_pose_abp_from_set 生成 Relaxed、Ready、Aiming 状态和网格空间加性扫动。

写保护拒绝 /Game/_AnimBuild/ 之外的资产。dry-run 必须回滚事务并清理幽灵包，真实写入必须再次通过包根和脏包审计。

## 并行编译与编辑器隔离

W05 使用 MCP 端口 8015。停止编辑器时只匹配参数 -ModelContextProtocolPort=8015。

编译前获取 D:\AnmationBP\_distill\.locks\ubt_compile.lock。

Build.bat 只允许使用 -Module=AnimBuildRuntime -Module=AnimBuildEditor -WaitMutex -NoHotReloadFromIDE。

遇到 mutex、LNK1104、DLL 占用或 UBA 错误时每 10 秒重试，最多 12 次。锁必须在 finally 中释放。

## 验收

test_codex_05_gaspals_hybrid.py 通过 run_editor.py --url http://127.0.0.1:8015/mcp 执行，要求：

- Hybrid Toolset 已注册。
- 非法写入路径被拒绝。
- Child AnimBlueprint 和 Parent Asset Overrides 往返一致。
- 烘焙动画通过腿部和骨盆隔离检查。
- 生成图中自定义分层节点数量为零。
- W05 资产全部编译成功。
- /Game/_AnimBuild/ 之外没有脏包。
- 故意把 Rifle 记录按 Box 判据验证时返回 FAIL。

PIE 记录继续使用现有 pie_test.py 与 layering judge，检查右臂、左手 IK、Torch 切换跳变、下垂手摆幅、瞄准俯仰、蹲姿、S 弯和 180° 折返连续性。

## W05 执行证据

最后一轮 8015 编辑器测试为 11/11 通过。报告文件如下。

- [测试报告](reports/w05/w05-test-report.json)
- [节点扫描报告](reports/w05/w05-node-scan-report.json)
- [编译报告](reports/w05/w05-compile-report.json)
- [脏包报告](reports/w05/w05-dirty-package-report.json)

本轮扫描确认生成图中没有 `AnimGraphNode_AnimBuildLayering`。LayerBlending 图包含缓存姿势、动态加性、ApplyAdditive、TwoWayBlend、LayeredBoneBlend、TwoBoneIK 和 ModifyBone。Overlay 图包含 Relaxed、Ready、Aiming 状态和 `AO_*_Sweep` 网格空间加性节点。
