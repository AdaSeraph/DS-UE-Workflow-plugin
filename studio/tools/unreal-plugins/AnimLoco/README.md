# AnimLoco — Dedicated UE 5.8 Animation Architecture & Distillation MCP Plugin

`AnimLoco` exposes the 7-layer Unreal Engine 5.8 animation architecture workflow (`L0` Skeleton → `L6` Verification) through Epic's `ToolsetRegistry` / `ModelContextProtocol` server with a unified JSON envelope and transaction-level write guards.

## Modules

| Module | Type | Responsibility |
|---|---|---|
| `AnimBuildRuntime` | Runtime | Runtime classes for generated / reference builds (`UAnimBuildMotionMatchingAnimInstance`, `AAnimBuildCharacter`, `UAnimBuildSlideComponent`) |
| `AnimBuildEditor` | Editor | C++ reflection & asset authoring bridges (`UAnimLocoGuardLibrary`, `UAnimLocoAdapterLibrary`, `UAnimBuildChooserLibrary`, `UAnimBuildGraphLibrary`, `UAnimBuildPoseSearchLibrary`, `UAnimBuildInputTestLibrary`, `UAnimLocoGaspCoreLibrary`, `UAnimLocoTraversalLibrary`, `UAnimLocoALSStateMachineLibrary`, `UAnimLocoLinkedLayerLibrary`, `UAnimLocoMoverGasLibrary`, `UAnimLocoCleanRoomLibrary`) |
| `Content/Python/animloco` | Python (`ToolsetRegistry`) | 18 unified MCP toolsets (`T0`–`T7`, Clean-Room, Native K2/AnimGraph/ALS/Hybrid/Traversal/MoverGAS) + `AgentSkills` skill provider |

Optional plugin integration:
- **`BlueprintDumpTool`** (`Optional: true`): Driven read-only via `IConsoleManager` (`DumpAnimBP` / `DumpBP`) inside `UAnimBuildGraphLibrary::DumpWithBlueprintDumpToolToJson` to extract full State Machine boolean transition expressions and Blueprint CDO diff (`Class Defaults`) inside `AnimLocoAnimGraphTools`.

## Registered MCP Toolsets (`18` Toolsets)

All toolsets return a standard JSON envelope `{ "ok", "tool", "engine", "engine_version", "detail", "data", "warnings", "errors", "guard" }`:

1. **`AnimLocoProjectTools` (`T0`)**: `detect_architecture`, `get_state_contract`, `map_across_architectures`, `asset_census`, `dependency_graph`, `audit_dirty_packages`, `audit_clean_room_purity`
2. **`AnimLocoSkeletonAssetTools` (`T1`)**: `profile_skeleton`, `describe_anim`, `classify_anims_in_folder`, `coverage_report`, `synthesize_creature_test_pack`
3. **`AnimLocoMovementTools` (`T2`)**: `inspect_character_movement`, `inspect_mover_modes`, `get_trajectory_source`, `set_cmc_movement_params`, `compare_cmc_and_mover`
4. **`AnimLocoChooserTools` (`T3a`)**: `dump_chooser`, `evaluate_chooser`, `build_or_update_chooser` (supports `context_struct_path`), `create_chooser_with_struct`
5. **`AnimLocoPoseSearchTools` (`T3b`)**: `dump_schema`, `dump_database`, `probe_database`, `create_schema_from_profile`, `create_or_update_database`, `add_schema_curve_channel` (finalizes schema), `clear_schema_channels` (finalizes schema), `describe_database_animations`
6. **`AnimLocoAnimGraphTools` (`T4`)**: `dump_anim_blueprint`, `dump_blueprint_structured`, `trace_pose_path`, `list_linked_layers`, `dump_anim_layer_interface`, `set_always_dynamic_properties`, `bind_pin_to_variable`, `set_cached_pose_and_add_use`, `set_control_rig_class_on_node`, `create_blend_space`, `inspect_blend_space`, `inspect_state_machines`, `describe_pins`
7. **`AnimLocoLayeringTools` (`T5`)**: `inspect_layering`, `check_leg_isolation`, `list_overlay_states`, `configure_layering_node`, `infer_overlay_weights`
8. **`AnimLocoActionTools` (`T6`)**: `describe_montage`, `inspect_traversal`, `inspect_action_set`, `build_action_set`, `inject_gasp_continuous_action`
9. **`AnimLocoVerifyTools` (`T7`)**: `compile_and_report`, `simulate_pie_input`, `simulate_mouse_delta`, `inject_key`, `set_play_net_mode`, `judge_pie_recording`, `diff_against_distill_golden`, `audit_project_health`, `audit_zero_crutches`, `compile_all_project_blueprints`, `audit_dependency_firewall`, `audit_cold_boot_log`
10. **`AnimLocoCombatComboTools`**: `ensure_combat_animgraph_slots`, `build_combat_combo_assets`
11. **`AnimLocoBlueprintK2Tools`** *(alias `AnimLocoGaspCoreTools`)*: `create_blueprint_asset`, `manage_blueprint_variables`, `manage_scs_components` (supports multi-component arrays, `attach_socket`, and inherited native component parents keeping `RootNodes`), `create_or_get_function_graph`, `spawn_and_wire_k2_nodes`, `create_anim_graph_node`, `wire_anim_graph_pins`, `set_anim_node_properties`, `author_blend_stack_sample_graph`, `bind_property_access_on_node`, `dump_property_access_bindings`, `author_pose_search_schema_channels`, `create_or_update_normalization_set`, `create_or_update_database`, `dump_control_rig_graph`, `build_or_edit_control_rig`, `set_anim_node_function_binding`, `bind_property_access_path`, `add_input_key_event_node`, `get_node_bound_graph_info`, `add_k2_call_function_node`, `add_k2_variable_node`, `split_k2_pin`, `add_k2_break_struct_node`, `configure_k2_function_signature`, `set_anim_node_tag`
12. **`AnimLocoControlRigTools`**: `dump_control_rig_graph`, `build_or_edit_control_rig`
13. **`AnimLocoTraversalMontageTools`**: `dump_anim_notifies_detailed`, `create_or_update_montage_full`, `manage_anim_notifies`, `add_traversal_notify_states`, `build_output_enum_chooser`, `build_input_enum_chooser`, `evaluate_traversal_chooser`, `create_user_defined_enum`, `create_user_defined_struct`, `build_traversal_trace_function`
14. **`AnimLocoALSStateMachineTools`**: `list_state_machines`, `inspect_state_machine`, `describe_anim_blueprint`, `probe_state_machine`, `sample_sequence_curves`, `get_transitions`, `validate_state_machine`, `build_state_machine`, `set_state_animation`, `set_transition_rule`, `create_state_machine`, `add_state_or_conduit_or_alias`, `add_state_transition_and_rule`, `populate_state_pose_graph`, `configure_layered_bone_blend`, `configure_skeletal_control_and_curve_nodes`, `duplicate_and_author_anim_sequence`, `create_or_update_curve_and_datatable`, `bake_kinematic_curves_and_sync_markers`, `bake_kinematic_curves_to_copy`, `inject_als_state_extension`
15. **`AnimLocoLinkedLayerTools`**: `create_anim_layer_interface`, `implement_anim_layer_interface`, `add_and_bind_linked_anim_node`, `create_anim_blueprint`, `list_gameplay_tags`, `configure_gameplay_tag_pins`, `create_or_update_data_asset`
16. **`AnimLocoHybridOverlayTools`**: `create_child_anim_blueprint_and_override_assets`, `dump_anim_blueprint_asset_overrides`, `bake_inferred_layering_curves_to_copy`, `build_native_layer_blending_abp`, `build_overlay_pose_abp_from_set`
17. **`AnimLocoMoverGasTools`**: `configure_mover_component`, `create_mover_mode_or_transition_blueprint`, `create_gameplay_ability_blueprint`, `spawn_latent_task_node`, `resolve_reflected_class_path`
18. **`AnimLocoCleanRoomTools`**: `create_clean_material`, `create_synthetic_skeletal_asset`, `create_or_update_anim_sequence`, `import_raw_fbx_batch`, `export_fbx_batch`, `sanitize_raw_asset`, `save_asset_package`, `retarget_anim_sequences_clean_room`, `create_physics_asset`

## Write Guard Guarantees

Every mutating tool executes inside `animloco.toolsets._helpers.guarded_write` (`UAnimLocoGuardLibrary`):
- Upfront `target_path` check + post-call `UTransBuffer` transaction object inspection (`FTransaction::GetTransactionObjects`) blocks any mutation outside `/Game/_AnimBuild/` (even on pre-existing dirty host packages).
- `GEditor->Trans->Begin` / `Cancel(BeginActiveIndex)` cleanly rolls back nested or top-level undo transactions.
- Newly created packages/objects during `dry_run=True` or rolled-back writes are unregistered from `AssetRegistry`, moved to `GetTransientPackage()`, and marked garbage so subsequent `dry_run=False` writes to the same path never collide with ghost packages.

## Installation (NTFS Junction Recommended)

To share a single authoritative source and UE 5.8 `Binaries/` across multiple host projects without duplicating plugin code:

```bash
python "$DSH_UE_STUDIO_ROOT/tools/anim-build/sync_animloco_plugin.py" --all --junction
```

For one host project, use the Studio MCP installer. The AnimLoco channel is isolated to port `8017`; `--junction` is the default and `--copy` is available when a host must own a physical plugin tree.

```bash
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" animloco --project <UPROJECT> --port 8017 --junction
# or
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/install-studio-mcp.sh" --project <UPROJECT> --port 8017 --channels animloco --copy
```

The unified CLI keeps the editor, module build, sandbox, distillation, synthesis, combo injection, and verification entry points together:

```text
python <STUDIO>/tools/anim-build/animloco_cli.py editor start|stop|status --port 8017
python <STUDIO>/tools/anim-build/animloco_cli.py build-plugin --project <UPROJECT> --port 8017
python <STUDIO>/tools/anim-build/animloco_cli.py scaffold-sandbox --source <UPROJECT> --destination <DIR>
python <STUDIO>/tools/anim-build/animloco_cli.py distill --project <UPROJECT> --script <SCRIPT> --port 8017
python <STUDIO>/tools/anim-build/animloco_cli.py synthesize <INPUT.json> --port 8017
python <STUDIO>/tools/anim-build/animloco_cli.py inject-combo --project <UPROJECT> --script <SCRIPT> --port 8017
python <STUDIO>/tools/anim-build/animloco_cli.py verify --report <REPORT.json> --port 8017
```

The `anim-architect` skill owns the workflow contract and the `anim-blueprint-architect` agent owns generated graph construction. Generated assets are guarded under `/Game/_AnimBuild/`. The source skeleton, sequences, meshes, and props remain read-only inputs. DSH MCP server configuration (`cordis.patch.yml` and `$DSH_HOME/ue-studio-mcp-installer-state.json`) is local configuration and is never changed by these commands.
