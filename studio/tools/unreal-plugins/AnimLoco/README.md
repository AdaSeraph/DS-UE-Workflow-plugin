# AnimLoco — Dedicated UE 5.8 Animation Architecture & Distillation MCP Plugin

`AnimLoco` exposes the 7-layer Unreal Engine 5.8 animation architecture workflow (`L0` Skeleton → `L6` Verification) through Epic's `ToolsetRegistry` / `ModelContextProtocol` server with a unified JSON envelope and transaction-level write guards.

## Modules

| Module | Type | Responsibility |
|---|---|---|
| `AnimBuildRuntime` | Runtime | Runtime classes for generated / reference builds (`UAnimBuildMotionMatchingAnimInstance`, `AAnimBuildCharacter`, `UAnimBuildSlideComponent`) |
| `AnimBuildEditor` | Editor | C++ reflection & asset authoring bridges (`UAnimLocoGuardLibrary`, `UAnimLocoAdapterLibrary`, `UAnimBuildChooserLibrary`, `UAnimBuildGraphLibrary`, `UAnimBuildPoseSearchLibrary`, `UAnimBuildInputTestLibrary`) |
| `Content/Python/animloco` | Python (`ToolsetRegistry`) | 9 unified MCP toolsets (`T0`–`T7`) + `AgentSkills` skill provider |

Optional plugin integration:
- **`BlueprintDumpTool`** (`Optional: true`): Driven read-only via `IConsoleManager` (`DumpAnimBP` / `DumpBP`) inside `UAnimBuildGraphLibrary::DumpWithBlueprintDumpToolToJson` to extract full State Machine boolean transition expressions and Blueprint CDO diff (`Class Defaults`) inside `AnimLocoAnimGraphTools`.

## Registered MCP Toolsets (`T0`–`T7`)

All 9 toolsets return a standard JSON envelope `{ "ok", "tool", "engine_version", "data", "warnings", "errors", "guard" }`:

1. **`AnimLocoProjectTools` (`T0`)**: `detect_architecture`, `get_state_contract`, `map_across_architectures`, `asset_census`, `dependency_graph`, `audit_dirty_packages`
2. **`AnimLocoSkeletonAssetTools` (`T1`)**: `profile_skeleton`, `describe_anim`, `classify_anims_in_folder`, `coverage_report`
3. **`AnimLocoMovementTools` (`T2`)**: `inspect_character_movement`, `get_trajectory_source`, `inspect_mover_modes`, `compare_cmc_and_mover`, `set_cmc_movement_params`
4. **`AnimLocoChooserTools` (`T3a`)**: `dump_chooser`, `evaluate_chooser`, `build_or_update_chooser`
5. **`AnimLocoPoseSearchTools` (`T3b`)**: `dump_schema`, `dump_database`, `probe_database`, `create_schema_from_profile`, `create_or_update_database`
6. **`AnimLocoAnimGraphTools` (`T4`)**: `dump_anim_blueprint`, `dump_blueprint_structured`, `trace_pose_path`, `inspect_state_machines`, `inspect_blend_space`, `create_blend_space`, `list_linked_layers`, `dump_anim_layer_interface`, `patch_anim_node_property`, `wire_anim_graph_chain`
7. **`AnimLocoLayeringTools` (`T5`)**: `inspect_layering`, `check_leg_isolation`, `infer_overlay_weights`, `list_overlay_states`, `attach_upper_body_overlay`
8. **`AnimLocoActionTools` (`T6`)**: `describe_montage`, `inspect_traversal`, `build_montage_with_slots`, `build_action_set`
9. **`AnimLocoVerifyTools` (`T7`)**: `compile_and_report`, `audit_project_health`, `diff_against_distill_golden`, `judge_pie_recording`

## Write Guard Guarantees

Every mutating tool executes inside `animloco.toolsets._helpers.guarded_write` (`UAnimLocoGuardLibrary`):
- Upfront `target_path` check + post-call `UTransBuffer` transaction object inspection (`FTransaction::GetTransactionObjects`) blocks any mutation outside `/Game/_AnimBuild/` (even on pre-existing dirty host packages).
- `GEditor->Trans->Begin` / `Cancel(BeginActiveIndex)` cleanly rolls back nested or top-level undo transactions.
- Newly created packages/objects during `dry_run=True` or rolled-back writes are unregistered from `AssetRegistry`, moved to `GetTransientPackage()`, and marked garbage so subsequent `dry_run=False` writes to the same path never collide with ghost packages.

## Installation (NTFS Junction Recommended)

To share a single authoritative source and UE 5.8 `Binaries/` across multiple host projects without duplicating plugin code:

```bash
python $DSH_UE_STUDIO_ROOT/tools/anim-build/sync_animloco_plugin.py --all --junction
```

For one host project, use the Studio MCP installer. The AnimLoco channel is isolated to port `8017`; `--junction` is the default and `--copy` is available when a host must own a physical plugin tree.

```bash
bash $DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh animloco --project <UPROJECT> --port 8017 --junction
# or
bash $DSH_UE_STUDIO_ROOT/tools/mcp/install-studio-mcp.sh --project <UPROJECT> --port 8017 --channels animloco --copy
```

The unified CLI keeps the editor, module build, sandbox, distillation, synthesis, combo injection, and verification entry points together:

```text
python $DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py editor start|stop|status --port 8017
python $DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py build-plugin --project <UPROJECT> --port 8017
python $DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py scaffold-sandbox --source <UPROJECT> --destination <DIR>
python $DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py distill --project <UPROJECT> --script <SCRIPT> --port 8017
python $DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py synthesize <INPUT.json> --port 8017
python $DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py inject-combo --project <UPROJECT> --script <SCRIPT> --port 8017
python $DSH_UE_STUDIO_ROOT/tools/anim-build/animloco_cli.py verify --report <REPORT.json> --port 8017
```

The `anim-architect` skill owns the workflow contract and the `anim-blueprint-architect` agent owns generated graph construction. Generated assets are guarded under `/Game/_AnimBuild/`. The source skeleton, sequences, meshes, and props remain read-only inputs. The Studio repository `.mcp.json` is local configuration and is never changed by these commands.
