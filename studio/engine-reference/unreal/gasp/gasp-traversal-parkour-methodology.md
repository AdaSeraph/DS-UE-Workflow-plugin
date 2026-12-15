# GASP Traversal Parkour Methodology

Project 02 uses one measured contract from animation samples through Chooser and Motion Warping.

## Inputs

- Root trajectory samples contain time, position, and optional velocity.
- Hand and foot samples contain time and position in the same character-local frame.
- Geometry contains obstacle height, depth, and the top, far edge, and landing surfaces.
- The MCP editor endpoint is `http://127.0.0.1:8012/mcp`.

## Synthesis

`<STUDIO>/tools/anim-build/traversal_synthesizer.py` normalizes the sample times, derives a
trajectory envelope from root and extremity samples, and chooses windows from the
measured crossings. The output names three semantic targets.

```text
FrontLedge  first forward hand/root crossing of the obstacle front plane
BackLedge   first crossing of the far edge after the top-plane interval
BackFloor   first stable root/foot sample on the landing surface
```

The algorithm clamps each interval to the clip duration, keeps the windows ordered,
and returns a report when geometry or required samples are missing. A clip does not
inherit frame numbers from another clip.

## Asset contract

`CHT_TraversalAnims` uses `FMovementChooserParams` as a Struct Context. Its
`OutputEnumColumn` writes `EParkourActionType.ParkourAction`, and each row pairs a
Traversal Montage with `Hurdle`, `Vault`, or `Mantle`. The editor bridge compiles
this binding and the chooser evaluator exposes the selected Montage and output enum.

Traversal Montages carry `UAnimNotifyState_MotionWarping` windows for
`FrontLedge`, `BackLedge`, and `BackFloor`. The detailed notify dump includes the
modifier fields `WarpTargetName`, `bWarpTranslation`, `bWarpRotation`, and
`bIgnoreZAxis`.

## Guarded authoring

Mutating MCP calls default to `dry_run=True` and use `/Game/_AnimBuild/` as their
allowed root. A committed test asset is placed below
`/Game/_AnimBuild/W02_TraversalTests/`. The guard report records dirty packages,
rollback status, and root violations.

## Acceptance

Offline synthesis tests must pass before editor work. Editor checks must compile the
OutputEnum chooser, evaluate a `Hurdle` row, inspect all three warp targets on a
Traversal Montage, and show a rolled-back notify write. Any dirty package outside
`/Game/_AnimBuild/` fails the check.
