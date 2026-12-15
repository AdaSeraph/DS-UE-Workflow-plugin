# AnimLoco validation reference

Record checks as evidence with the project, editor port, map, architecture, and timestamp.

## Static checks

- The target plugin is enabled and its source deployment mode is recorded.
- Generated packages stay under `/Game/_AnimBuild/`.
- All generated Blueprints compile with zero errors. Warnings are listed individually.
- `AnimGraphNode_AnimBuildLayering` is absent when the architecture requires native layering.
- The traversal context contains authored fields for gait, action, obstacle dimensions, and speed.

## PIE checks

- Flat ground and slope continuity complete.
- Traversal reaches a selected Montage and Motion Warping alignment completes for each supported height.
- ALS state transitions cover moving, pivot, stopping, turn-in-place, jump/fall/land, and crouch.
- ALS-GASP overlay switching preserves leg isolation and hand IK within the declared tolerance.
- Hub hot switching preserves location and facing, and the HUD reports architecture, gait, stance, weapon, speed, and slot readiness.

Missing editor telemetry or a skipped PIE run is `UNTESTED`.
