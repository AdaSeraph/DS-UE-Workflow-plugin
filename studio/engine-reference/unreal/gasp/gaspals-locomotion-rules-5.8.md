# GASPALS locomotion rules (read from the assets, UE 5.8)

Read on 2026-11-19 from GASPALS' `ABP_SandboxCharacter` and `CBP_SandboxCharacter` over Epic's MCP (VibeUE's
`BlueprintService.get_nodes_in_graph` / `get_node_details` / `get_connections`, collapsed graphs followed). This is the
CMC variant (the `_Dense` chooser), not GASP's Mover one documented in `blueprint-logic-5.8.md`. `<STUDIO>/tools/anim-build`
ports these as they are (`UAnimBuildMotionMatchingAnimInstance::bGaspStates`, `AAnimBuildCharacter` without
`bAlsFacing`, `build_chooser.py --gasp`, `build_posesearch.py`'s GASP schemas, `build_mm.py --sample-steering`).

## Character (CBP)

| Function | Rule |
|---|---|
| `UpdateRotation_PreCMC` | `WantsToStrafe` or `WantsToAim`: `bUseControllerDesiredRotation` on, `bOrientRotationToMovement` off; else the reverse. `RotationRate` yaw 200 while falling, -1 (instant) on the ground |
| `GetDesiredGait` | walk if `WantsToWalk` (or the stick under the analog walk / run threshold), sprint if `CanSprint`, else run |

## Anim blueprint (ABP)

| Function | Rule |
|---|---|
| `Update_Trajectory` | `PoseSearchGenerateTransformTrajectory` with `TrajectoryGenerationData_Idle` (Speed2D = 0: RotateTowardsMovementSpeed 0, MaxControllerYawRate 100) or `_Moving` (0, 0); history 30 samples (interval -1), 15 predictions every 0.1 s; `Trj_FutureVelocity` = trajectory velocity 0.4-0.5 s, `Trj_CurrentVelocity` 0-0.2, `Trj_PastVelocity` -0.3..-0.2 |
| `IsMoving` | `Trj_FutureVelocity != 0` (tolerance 10) and `Acceleration != 0` (the current velocity is not used) |
| `IsStarting` | moving, `|Trj_FutureVelocity|_xy >= Speed2D + 100`, and `CurrentDatabaseTags` has no `Pivots` |
| `IsPivoting` | moving and `|Get_TrajectoryTurnAngle| >= 45` (OrientToMovement) / `30` (Strafe); turn angle = yaw from the velocity to `Trj_FutureVelocity` (a state-machine variant uses speed-dependent thresholds) |
| `ShouldTurnInPlace` | `|CharacterTransform.yaw - RootTransform.yaw| >= 50` and (aiming, or MovementState Idle this frame and Moving the last) |
| `Get_MMInterruptMode` | `InterruptOnDatabaseChange` when MovementState or MovementMode changed, or on the ground Gait or Stance changed; else `DoNotInterrupt` |
| `Get_MMBlendTime` | 0.5 s; 0.2 s landing; 0.15 s rising fast in the air |
| `Get_OffsetRootRotationMode` | Release while `DefaultSlot` is active, else Accumulate |
| `Get_OffsetRootTranslationMode` | Release under a montage, in the air, or on the ground not moving; Interpolate moving |
| `Get_DesiredFacing` | the trajectory's facing (`GetTrajectorySampleAtTime`); a world facing, which Steering compares with the Offset Root Bone's root |

Motion Matching node: blend 0.5 s HermiteCubic, blend profile `FastFeet+Root_Weight`, play rate 0.85-1.15, pose reselect
history 0.3. Its sample graph: Local To Component -> Orientation Warping (alpha = the clip's `Enable_OrientationWarping`
curve, direction `LastNonZeroVelocity`, **target time 0**, 135 deg, interp 8, root-bone space) -> Reset Root -> Steering 1
(procedural 0.2 s, animated 0.5 s, off below 10 cm/s of root motion, enabled by `EnableSteering` through a property
binding, which the graph's links do not show) -> Steering 2 (procedural 1e6 s, i.e.
only the clip's turn scaled, animated 0.5 s, no speed floor, enabled while `CurrentDatabaseTags` has `TurnInPlace`) ->
Component To Local; both steer to `Get_DesiredFacing` = the trajectory's facing at 0.5 s. Pose History (tag
`PoseHistory`): 2 poses, interval 0, `RootBoneRecoveryTime` 0.3, the trajectory fed in (`bGenerateTrajectory` off).
Offset Root Bone: translation half-life 0.2, rotation half-life 0.1, `MaxTranslationError` 30, no velocity clamps.
Foot Placement: Manual plant speed from `FootSpeed_l/r`, `SpeedThreshold` 60, `UnalignmentSpeedThreshold` 200, unplant
stiffness 200 / 179.

**Read the pins, not the struct.** These sample-graph values are exposed pins; a pin's default overrides the struct
field, and `export_text()` of the node shows the struct (Orientation Warping `TargetTime` 0.8, Steering
`AnimatedTargetTime` 2.0), which GASPALS never uses. `get_nodes_in_graph` / `get_node_details` give the pin values. Ported
with the struct's 0.8 s warp look-ahead, a sprint circled with the mouse twisted the legs and the search took
`Sprint_Loop_FR` (query cost 0.3-0.45 against GASPALS' 0.1-0.2, measured with `PoseSearchLibrary.MotionMatch` on both
live pose histories; with warping off both matched). The trap applies to a port too: a value written into the node struct (`import_text`) does
not reach an exposed pin, so the builder must set pins (`BlueprintService.set_node_pin_value`). Skeletal controls show
`Alpha` as a pin by default; a post-blend Orientation Warping meant to be off (struct alpha 0) ran at its pin's 1.0 and
warped the blended pose a second time.

## Chooser (`CHT_PoseSearchDatabases` -> `_Dense`)

Columns: Gait, Stance, MovementMode, MovementState, IsStarting, IsPivoting, JustLanded_Light / _Heavy, JustTraversed,
Speed2D. Moving: a start offers the gait's Starts alone, a pivot its Pivots alone, else its Loops (recorded through
`CurrentSelectedDatabase`). Standing: Idles below 20 cm/s, TurnInPlace when it should, each gait's Stops above
20 / 100 / 550 cm/s (walk / run / sprint).

## Databases (`PSD_Dense_*`)

Four schemas, all `NormalizeWithCommonSchema`. The normalization set `PSN_Dense_All` holds 25 databases: the stand and
crouch-walk locomotion (loops, pivots, starts, stops, idles, turn in place), `Jumps`, the light landings of idle / walk /
run and `Stand_Run_FromTraversal`. Heavy landings, sprint landings and far jumps are normalized alone.

| Schema | Trajectory weight | Samples (offset s / flags / weight) | Pose channels |
|---|---|---|---|
| `PSS_Default` | 1 | -0.05/32/0.3, 0/144/1, 0.35/160/1, 0.7/176/1, 1.0/4/1.5 | foot_l rel foot_r position 1; foot velocities 0.3; pelvis heading 0.1 (Z stripped) |
| `PSS_Idle` | 1 | as Default without the 1.0 s sample | foot_l rel foot_r 1; foot velocities 0.3; Pose channel 1 |
| `PSS_Stop` | 5 | -0.05/32/0.3, 0/148/2, 0.35/160/1, 0.7/176/1 | as Default, heading 0.3 |
| `PSS_Jump` | 10 | -0.2/2/0.25, 0/12/1, 0.2/7/1, 0.5/7/1 | foot_l rel foot_r 1 and its velocity 2; foot velocities 0.3 (right XY-stripped); heading 0.3 |

Cost biases (continuing / base / looping): loops -0.01 / 0 / -0.005; run and sprint starts and pivots -0.05; walk
-0.01; run and sprint stops -0.2 (`PSS_Stop`), walk stops -0.3; stand idles -0.01 / +0.1 / -0.1 (`PSS_Idle`); stand
turn in place -0.05 / -0.2; jumps -0.5 (far -0.3 / -0.3); idle landings -0.15; run and sprint light landings -0.1,
other landings -0.01. Loop databases hold the direction loops (F, FL, FR, F_L, F_R, B, BL, BR, LL, LR_offset, RL,
RR_offset), the foot-switch shuffles and the gait transitions into the gait; no arcs, circle strafes or strafe loops.
