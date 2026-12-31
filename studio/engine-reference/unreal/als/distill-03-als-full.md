# ALS Full 蒸馏入口（项目 03）

项目 03 是 ALS full（状态机、叠加层、动作、镜头和运行时验证）的专用入口。主编辑器使用
`http://127.0.0.1:8013/mcp`，比较编辑器使用 `http://127.0.0.1:8023/mcp`。8011 保留给 reference，
8012 属于项目 02，项目 03 不会回退到共享的 8000 端口。

## CLI

```powershell
py -X utf8 "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" launch D:/ALSFull/ALSFull.uproject --wait --build-cache
py -X utf8 "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" build D:/ALSFull/ALSFull.uproject
py -X utf8 "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" status --json
py -X utf8 "$DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py" golden --check "$DSH_UE_STUDIO_ROOT/tools/anim-build/tests/fixtures/project03_v4_golden_manifest.json"
```

`launch` 在启动前探测端口，已存在 MCP 服务时直接失败。`--build-cache` 只用于资源构建阶段，完成构建后
应停止编辑器并在没有该开关的会话中运行 verify、PIE 和运行时验收。

## 编译锁

`build` 通过 `<STUDIO>/tools/anim-build/safe_ubt_build.py` 调用 UnrealBuildTool。默认锁文件是
`<Project>/Saved/ALSR/compile.lock`，采用原子创建，内容包含 PID、主机、时间、项目和完整命令。第二个构建
会收到非零退出码并保留第一个构建。进程已退出且锁超过六小时后，操作者可以确认没有残留 UBT，再使用
`--break-stale` 清理。未知或损坏的锁不会自动删除。

## V4 golden manifest

`extract_v4_golden.py` 从 `core-protocol-v4.json` 提取与实现无关的验收契约。fixture 固定记录
`core_trace_steps`、3481 个 tracked frames、3480 个 physics steps、逐帧/逐步比较字段，以及
`render_ready` 与 `game_thread_anim` 两个 harness gate。运行时 trace 放在外部 evidence 目录，fixture 只保存
协议输入和哈希，避免把一次编辑器运行误当成新的 golden。

```powershell
py -X utf8 "$DSH_UE_STUDIO_ROOT/tools/anim-build/extract_v4_golden.py" `
  -o "$DSH_UE_STUDIO_ROOT/tools/anim-build/tests/fixtures/project03_v4_golden_manifest.json"
```

离线回归：

```powershell
py -X utf8 "$DSH_UE_STUDIO_ROOT/tools/anim-build/tests/test_codex_03_als_full.py"
```

该测试不需要 Unreal 或 MCP，覆盖端口拒绝、锁互斥、CLI dry-run 和 golden fixture 可重现性。
