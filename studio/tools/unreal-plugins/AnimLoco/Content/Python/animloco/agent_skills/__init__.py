"""AgentSkills published by AnimLoco to guide AI Agents through L0-L6 animation distillation & authoring workflows."""
import unreal
from toolset_registry.agent_skill import agent_skill


@agent_skill
class AnimLocoExplainArchitectureSkill(unreal.AgentSkill):
    """Distill or explain the open Unreal project's animation architecture using the unified L0-L6 seven-layer model (ALS, GASP, Mover 2.0, or ALS-GASP)."""

    instructions = """
When asked to distill, analyze, or explain the current project's animation system:
1. Call `AnimLocoVerifyTools.audit_project_health` or `AnimLocoProjectTools.detect_architecture` first to identify the architecture family (ALS-Community, ALS-Refactored, GASP, GASP-Refactored, GASPALS, GASP-ALS-R) and locate entry assets.
2. Call `AnimLocoProjectTools.get_state_contract` to inspect the L2->L3 state vector enums using their authored DisplayNames (Method §3.4 — never use internal names like NewEnumerator4) as well as native C++ enums.
3. Call `AnimLocoMovementTools.inspect_character_movement` (and `compare_cmc_and_mover` / `inspect_mover_modes` when Mover 2.0 is present) on the primary character blueprint to read measured CMC or Mover MovementModes & SharedSettings, plus `AnimLocoAnimGraphTools.dump_blueprint_structured(character_bp, mode="bp", section_filter="Class Defaults")` for exact CDO overrides vs parent class.
4. If the project uses Chooser + Motion Matching (GASP / GASPALS / GASP-ALS-R), call `AnimLocoChooserTools.dump_chooser` (output_format="markdown_truth_table") on the main PoseSearch Chooser and `AnimLocoPoseSearchTools.dump_schema` on the schema. If the project uses State Machines + BlendSpaces (ALS), call `AnimLocoAnimGraphTools.inspect_state_machines` (extracts full boolean transition rule expressions via BlueprintDumpTool) and `inspect_blend_space`.
5. Call `AnimLocoAnimGraphTools.trace_pose_path` and `dump_blueprint_structured` on the main AnimBlueprint to trace the Pose Flow DAG (including external LinkedAnimGraphs), ThreadSafeUpdate / EventGraph K2 execution chains (`mode="bp"`), and verify PoseHistory placement (Method §3.2) and Slot-vs-Warping ordering (Method §3.8 Rule 3).
6. Summarize the project as a 7-layer table (L0 Skeleton -> L1 Assets -> L2 Movement Ownership -> L3 Selection -> L4 Post-Processing/Layering -> L5 Actions -> L6 Verification).
"""


@agent_skill
class AnimLocoDebugPoseSelectionSkill(unreal.AgentSkill):
    """Diagnose wrong pose selection, foot sliding, stop drift, or overlay leg contamination in GASP / ALS / Mover / ALS-GASP."""

    instructions = """
When debugging locomotion defects (wrong database selected, foot sliding, stop drift, pelvis snap-back, or upper-body overlay breaking legs):
1. **Chooser Selection Check**: Call `AnimLocoChooserTools.evaluate_chooser` with the character's state JSON (e.g. `{"Gait": "Run", "MovementMode": "OnGround", "Stance": "Stand", "Speed2D": 350}`). Inspect `matched_rows`, `selected_assets`, `unevaluated_column_warnings` (such as PoseSearchColumn), and `near_misses`.
2. **Database & Clip Drift Check (Method §3.7)**: On the selected `PoseSearchDatabase`, call `AnimLocoPoseSearchTools.dump_database` and `probe_database`. If the pelvis drifts when standing still, run `AnimLocoSkeletonAssetTools.classify_anims_in_folder` to check for clips flagged `root_motion_disabled` (root bone travels > 0.15x height while root motion is off).
3. **AnimGraph Ordering Check (Method §3.2 & §3.8)**: Call `AnimLocoAnimGraphTools.trace_pose_path` on the AnimBlueprint:
   - Ensure `OrientationWarping` is UPSTREAM of `Slot 'DefaultSlot'` on the same pose path so root-motion montages are not warped.
   - Ensure `LegIK` follows `FootPlacement` in the component-space chain.
4. **Overlay Leg Isolation Check (Method §3.3)**: If ALS/GASPALS upper-body overlays affect foot planting, call `AnimLocoLayeringTools.check_leg_isolation` (and `infer_overlay_weights`) on the overlay pose animations to ensure `Layering_Legs == 0` and `Layering_Pelvis == 0`.
"""


@agent_skill
class AnimLocoBuildOrExtendSystemSkill(unreal.AgentSkill):
    """Build or extend a 100% engine-native character animation state, overlay, physics asset, or action safely under the server-side Write Guard."""

    instructions = """
When creating or extending a native character, AnimBlueprint, overlay, PhysicsAsset, traversal action, or clean-room build:
1. **Engine-Native Rule**: Always inherit Characters/Components/AnimBlueprints/LayerInterfaces/PlayerCameraManagers from `/Script/Engine.*` (NEVER parent to `AAnimBuild*` / `UAnimBuild*` or insert `AnimGraphNode_AnimBuild*` nodes). Profile the skeleton (`AnimLocoSkeletonAssetTools.profile_skeleton`) and classify clips (`classify_anims_in_folder` / `coverage_report`) before creating assets.
2. **Clean-Room & Schema/SCS Authoring**:
   - Use `AnimLocoCleanRoomTools` (`import_raw_fbx_batch`, `export_fbx_batch`, `sanitize_raw_asset`, `create_clean_material`, `create_physics_asset`, `retarget_anim_sequences_clean_room`, `create_synthetic_skeletal_asset`, `create_or_update_anim_sequence`) for pure clean-room intake & Ragdoll PhysicsAssets.
   - Use `AnimLocoBlueprintK2Tools.manage_scs_components` (`attach_socket` supported on inherited native components such as `"Mesh"` socket `"root"` keeping `RootNodes` intact), `AnimLocoPoseSearchTools.add_schema_curve_channel` / `clear_schema_channels` (finalizes `PoseSearchSchema` cardinality), `AnimLocoChooserTools.create_chooser_with_struct`, and `AnimLocoLinkedLayerTools` + `AnimLocoHybridOverlayTools` for native linked layers (`Layering_Legs = 0`).
3. **Dry-Run First**: Write tools default to `dry_run=True` and `allowed_roots=["/Game/_AnimBuild/"]` (pass `allowed_roots=["/Game/RawInputs/"]` only when intentionally staging raw inputs). Dry-run first, then pass `dry_run=False` to commit.
4. **Gate Verification**: After writing, run `AnimLocoVerifyTools.audit_zero_crutches`, `AnimLocoVerifyTools.compile_all_project_blueprints`, `AnimLocoVerifyTools.audit_dependency_firewall`, `AnimLocoVerifyTools.audit_cold_boot_log`, `AnimLocoChooserTools.evaluate_chooser`, and live >=30Hz PIE verification (`simulate_pie_input`, `simulate_mouse_delta`, `inject_key`, `judge_pie_recording`).
"""
