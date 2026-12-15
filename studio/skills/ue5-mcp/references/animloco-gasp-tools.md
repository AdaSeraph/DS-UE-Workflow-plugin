# AnimLoco GASP Core MCP Reference

Project 01 uses the AnimLoco plugin with the MCP endpoint `http://127.0.0.1:8011/mcp`.
All editor-side scripts set `ANIM_BUILD_MCP_PORT=8011` and keep `auto_save=False`.

## Toolsets

- `AnimLocoBlueprintK2Tools` covers Blueprint assets, variables, SCS components, function graphs, K2 nodes, AnimGraph nodes, BlendStack Sample graphs, and Property Access.
- `AnimLocoControlRigTools` covers Control Rig graph inspection and guarded edits.
- `AnimLocoGaspCoreTools` exposes the aggregate GASP core surface.
- Existing T0–T7 toolsets remain available for architecture scans, skeleton profiling, Chooser, PoseSearch inspection, layering, actions, compilation, and PIE judging.

## Write contract

Mutating tools default to `dry_run=True`, call `guarded_write`, and reject targets outside `/Game/_AnimBuild/`. A successful real write must be followed by compile and a read-back dump. The guard response records rollback, dirty packages, and committed state.

## GASP authoring sequence

1. Create the Blueprint or AnimBlueprint and its function graphs.
2. Add K2 and AnimGraph nodes, then wire pins.
3. Author the BlendStack Sample chain `BlendStackInput → LocalToComponent → OrientationWarping(TargetTime=0) → ResetRoot → Steering ×2 → ComponentToLocal → Output`.
4. Bind Property Access paths and dump them back for verification.
5. Author `PSS_Default`, `PSS_Idle`, `PSS_Stop`, and `PSS_Jump`, with trajectory weight explicitly set to `1.0`.
6. Create the shared `PSN_Dense_All` normalization set and update database cost bias, mode, and tags.
7. Build or inspect Control Rig construction and Forward Solve graphs containing `HierarchyAddBone`, `RigUnit_Locomotor`, and `RigUnit_PBIK`.

## Compile and editor isolation

Use `<STUDIO>/tools/anim-build/editor_port_Guard.py` for port `8011` and `<STUDIO>/tools/anim-build/safe_ubt_build.py` for the module-only UBT command. The plugin is synchronized with `sync_animloco_plugin.py --copy`. The build wrapper owns `_distill/.locks/ubt_compile.lock` and the host-specific lock before checking the project editor PID and AnimBuildEditor DLL.

## Verification

Run `python <STUDIO>/tools/anim-build/tests/test_codex_01_gasp_core.py`, then the in-editor suite through `run_editor.py --url http://127.0.0.1:8011/mcp`. Keep generated assets under `/Game/_AnimBuild/` and require zero dirty packages outside that root.
