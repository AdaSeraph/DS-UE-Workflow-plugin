# AnimLoco Studio MCP Reference

AnimLoco runs inside the Unreal Editor on an isolated per-task MCP port `<PORT>` in `8011..8029` (`-ModelContextProtocolPort=<PORT>`, endpoint `http://127.0.0.1:<PORT>/mcp`; **port `8000` is strictly forbidden**).
Scripts accept `--port <PORT>` or `ANIM_BUILD_MCP_PORT=<PORT>` and keep `auto_save=False` on guarded dry-runs.

## Toolsets (18 Registered Python Toolsets + Clean-Room C++ Libraries)

- `AnimLocoProjectTools` / `AnimLocoSkeletonAssetTools` / `AnimLocoMovementTools`: Project scan, skeleton profiling, animation classification, pairing manifest, and movement/CMC/Mover specs.
- `AnimLocoChooserTools` & `AnimLocoPoseSearchTools` (`AnimBuildChooserLibrary` / `AnimBuildPoseSearchLibrary`): Create/populate `ChooserTable`s (`CreateChooserTableWithStruct`, `AddChooserRow`, `Add*Column`, `build_or_update_chooser`), `PoseSearchSchema`s (`AddSchemaCurveChannel` with `bool bUseCharacterPose` for `PSS_Loops` dual `Phase` `0.0/-0.033s`, `ClearSchemaChannels`, `Finalize`), `PoseSearchNormalizationSet`s, and `PoseSearchDatabase`s (`DescribeDatabaseAnimations`).
- `AnimLocoBlueprintK2Tools` (`AnimLocoGaspCoreTools`, `AnimLocoGaspCoreLibrary`): Blueprints, variables, `ManageSCSComponents` (supporting `attach_socket` + native inherited component parents such as `"Mesh"` socket `"root"` kept in `RootNodes`), function graphs (`ConfigureK2FunctionSignature` matching `FAnimNodeFunctionParams`), K2 nodes (`SplitK2Pin`, `AddK2CallFunctionNode`, `AddK2VariableNode`, `AddK2BreakStructNode`, `AddInputKeyEventNode`), `SetAnimNodeProperties` (e.g. `FootPlacement.PlantSettings.MaxExtensionRatio = 0.98`, `OrientationWarping.Alpha` / `WarpingSpace`, `Steering` `AnimatedTargetTime = 0.5`), `SetAnimNodeFunctionBinding`, `SetAnimNodeTag`, BlendStack Sample graphs, and `BindPropertyAccessPath`.
- `AnimLocoAnimGraphTools` (`AnimBuildGraphLibrary`), `AnimLocoControlRigTools`, `AnimLocoLayeringTools`, `AnimLocoActionTools`, `AnimLocoCombatComboTools`: Native AnimGraph construction (`DescribePins`), Control Rig forward/construction solve (`HierarchyAddBone`, `RigUnit_Locomotor`, `RigUnit_PBIK`), `LayeredBoneBlend`, combat slots/montages.
- `AnimLocoTraversalMontageTools` (`AnimLocoTraversalLibrary`): Multi-variant `CHT_Traversal` authoring & evaluation (`AddTraversalNotifyStates`, `EvaluateTraversalChooser`) and `UAnimNotifyState_MotionWarping` (`URootMotionModifier_SkewWarp`) configuration.
- `AnimLocoALSStateMachineTools` (`AnimLocoALSStateMachineLibrary`): ALS curves, SyncMarkers, 6-direction BlendSpaces, native StateMachines (`Conduit`, `StateAlias`, compound boolean ASTs).
- `AnimLocoLinkedLayerTools` (`AnimLocoLinkedLayerLibrary`) & `AnimLocoHybridOverlayTools` (`AnimLocoHybridOverlayLibrary`): `UAnimLayerInterface` (`ALI_OverlayBase` / `ALI_OverlayPose`), `ABP_LayerBlending`, per-weapon `Relaxed/Ready/Aiming` + `AO_*_Sweep` sub-ABPs, and `TwoBoneIK`.
- `AnimLocoMoverGasTools` (`AnimLocoMoverGasLibrary`): Mover movement modes/transitions (`ResolveReflectedClassPath`).
- `AnimLocoCleanRoomTools` (`AnimLocoCleanRoomLibrary`): Registered Python toolset wrapping clean-room material/skeleton/sequence synthesis, batch FBX import/export, raw asset sanitization, `RetargetAnimSequencesCleanRoom` (in-memory `IKRig`/`IKRetargeter` in `GetTransientPackage()`), and `CreatePhysicsAsset` (`PA_*` for active ragdoll).
- `AnimLocoVerifyTools` (`AnimBuildInputTestLibrary`, `AnimBuildGraphLibrary`): `compile_all_blueprints`, dependency firewall audits, `SimulateMouseDelta`, `InjectKey`, `SetPlayNetMode`, and live PIE telemetry hooks.

## Write contract

Mutating tools default to `dry_run=True`, call `guarded_write`, and reject targets outside `/Game/_AnimBuild/` (and clean-room raw staging under `/Game/RawInputs/`). A successful real write must be followed by compile and a read-back dump. The guard response records rollback, dirty packages, and committed state. **Zero isolated `.uasset` hot-edits**: every change must reproduce deterministically from CLI/builders/recipes.

## GASP authoring sequence

1. Create the Blueprint or AnimBlueprint and its function graphs (`ConfigureK2FunctionSignature`). When wiring K2 array lookups / casts, use `FUNC KismetArrayLibrary::Array_Contains` (`K2Node_CallArrayFunction`) + `Cast To AnimSequenceBase` + `connect_nodes` (`TryCreateConnection` with `NodeGuid`s) so wildcard pins resolve cleanly.
2. Attach `SpringArm` to `Mesh` socket `"root"` (`ManageSCSComponents` `parent="Mesh", attach_socket="root"`); add K2 and AnimGraph nodes, then wire pins.
3. Author the BlendStack Sample `BoundGraph` (`bs_graph`):
   - **Subgraph Shadowing & `IsNodeRootSet()` Guard**: Rename stale `AnimGraphNode_MotionMatching_*.AnimationBlendStackGraph_0` subgraphs and delete non-default nodes before building `bs_graph`. **MUST** call `disconnect_pin` on `BlendStackResult.Result` and `BlendStackInput.Pose` before wiring `BlendStackInput → LocalToComponent → OrientationWarping(TargetTime=0.8) → ResetRoot → Steering ×2 → ComponentToLocal → Result` — otherwise `UAnimGraphNode_BlendStackResult::IsNodeRootSet()` returns `false` and UE discards the entire `BoundGraph` at compile time, locking `WorldRootYaw == 0.0°`.
   - Set `Steering_Moving` (`ProceduralTargetTime = 0.2`, `AnimatedTargetTime = 2.0`, `DisableSteeringBelowSpeed = 10.0`, `BlendOption = Linear`) alongside `CurrentAnimAsset` / `CurrentAnimAssetTime` bindings.
4. Bind Property Access paths and dump them back for verification (`PoseHistory` `PoseCount >= 6, SamplingInterval <= 0.016s`, `FootPlacement.PlantSettings.MaxExtensionRatio = 0.98`, `bounds_scale = 2.0`).
5. Author `PSS_Default`, `PSS_Idle`, `PSS_Stop`, `PSS_Jump`, and `PSS_Loops` (`Trajectory + Heading + dual Phase` `0.0/-0.033s`, no `Pose` channel via `AddSchemaCurveChannel`), plus `Enable_OrientationWarping` curve baking.
6. Create the shared `PSN_Dense_All` normalization set, populate `CHT_PoseSearchDatabases` / `CHT_Traversal`, and configure database cost biases (`Stand_Walk_Loops`, `Stand_Run_Loops`, `Stand_Sprint_Loops`, `Crouch_Walk_Loops` `continuing_pose_cost_bias = -0.12`; `Slide_Exit_* = -0.50`), mode, and tags.
7. Build or inspect Control Rig construction and Forward Solve graphs containing `HierarchyAddBone`, `RigUnit_Locomotor`, and `RigUnit_PBIK`.

## Compile and editor isolation

Use `<STUDIO>/tools/anim-build/editor_port_Guard.py` scoped strictly to `-ModelContextProtocolPort=<PORT>` (`8011..8029`) and `<STUDIO>/tools/anim-build/safe_ubt_build.py --modules AnimBuildRuntime AnimBuildEditor` for module-only UBT builds under `_distill/.locks/ubt_compile.lock`. Synchronize the plugin with `sync_animloco_plugin.py --copy --hosts ...` so binaries never cross-lock across hosts.

## Verification

Use UE Python (`D:\UE_5.8\Engine\Binaries\ThirdParty\Python3\Win64\python.exe` or `py -X utf8` — never bare `python` Store stubs):
- `py -X utf8 <STUDIO>/tools/anim-build/tests/test_codex_01_gasp_core.py`
- `py -X utf8 <STUDIO>/tools/anim-build/animloco_cli.py verify ... --port <PORT>`
- Full CleanHub single-build verification (`clean_room_matrix_pie_gate.py`, `ab_parity_all_frame.py` `>= 30 Hz` / Dog `>= 50 Hz` + 4-view `SceneCapture2D`, `audit_final_clean_hub.py` `100%` AssetRegistry compile + `0/0/0` cold boot, `generate_final_report.py` `P0-1..P0-27` provenance check). Keep generated assets under `/Game/_AnimBuild/` with zero dirty packages outside that root.
