# Project 04 ALS-Refactored Linked Anim Layers

The W04 fixture is generated below `/Game/_AnimBuild/W04_PureModularALS/` on
the dedicated 8014 MCP editor. The `/ALS` content is read-only input.

## MCP graph contract

`create_anim_layer_interface` accepts a JSON list of layer signatures. The
`input_pose` and `output_pose_name` fields define the pose contract. `inputs`
can add data pins for a layer signature.

`implement_anim_layer_interface` installs the interface on an AnimBlueprint and
materializes every requested layer graph. Each graph contains these direct
links.

```text
LinkedInputPose.Pose -> BlendListByBool.BlendPose_0
LinkedInputPose.Pose -> BlendListByBool.BlendPose_1
BlendListByBool.Pose -> OutputPose.Result
```

`add_and_bind_linked_anim_node` creates a `LinkedAnimLayer` or
`LinkedAnimGraph`, reconstructs its pins, and accepts explicit graph links in
the form `{"links":[{"from":"Node.Pin","to":"Node.Pin"}]}`. A linked layer
stores both its interface and function reference, so the generated node has a
valid concrete layer name during compilation.

All writes default to `dry_run=True`. Committed writes use `guarded_write` and
return rollback, dirty-package, and violation details. W04 generation permits
the read-only `/ALS/` dependency root while keeping generated packages under
`/Game/_AnimBuild/`.

## Generated fixture

```text
ALI_W04_Overlay
├── Overlay
├── Grounded
├── InAir
└── Layering

ABP_W04_Default
ABP_W04_Rifle
ABP_W04_Box
ABP_W04_Torch
ABP_W04_Grounded
ABP_W04_InAir
ABP_W04_Layering
ABP_W04_Main
BP_W04_ModularChar
GM_W04_PureModularALS
L_W04_PureModularALS
```

`ABP_W04_Main` implements `ALI_W04_Overlay`, contains four linked layer nodes,
and exposes a linked graph to `ABP_W04_Default` for cross-blueprint traversal.
The `trace_pose_path` result reaches the linked child and reports
`ABP_W04_Default` in `penetrated_linked_abps`.

## Verification

Start InitEditor with `-ModelContextProtocolPort=8014` and run

```text
py -3 -X utf8 $DSH_UE_STUDIO_ROOT/tools/anim-build/run_editor.py \
  --url http://127.0.0.1:8014/mcp \
  $DSH_UE_STUDIO_ROOT/tools/anim-build/tests/test_codex_04_linked_layers.py
```

The regression suite covers registration, dry-run rollback, external-root
rejection, ALS tag discovery, interface compilation, cross-blueprint pose
trace, fixture asset existence, and the final dirty-package audit.

`<STUDIO>/tools/anim-build/tests/_pie_hot_swap.py` runs the dedicated level in PIE,
pushes forward movement every editor tick, and calls
`unlink_anim_class_layers` followed by `link_anim_class_layers` for
Default, Rifle, Box, Torch, and Default. The recorded acceptance run kept the
character moving at about 755 cm/s while all five class switches completed.
