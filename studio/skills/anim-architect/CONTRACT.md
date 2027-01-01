# AnimLoco studio contract

## Inputs

The caller supplies a target `.uproject`, the active AnimLoco MCP port, an architecture mode, and the source asset scope. `combat-combo` additionally requires an animation sequence list and a combo specification with `ComboId`, `NextLight`, `NextHeavy`, input-buffer frames, early-move-cancel frames, hit-trace frames, and root-motion scale.

## Outputs

- Generated Unreal assets under `/Game/_AnimBuild/`.
- A machine-readable verification report under the project’s agreed evidence directory.
- A handoff containing changed package paths, compile results, PIE results, and `UNTESTED` checks.

## Write boundaries

- Mutations go through guarded AnimLoco tools or the editor API.
- The target path must remain under `/Game/_AnimBuild/` unless the caller explicitly names a project configuration update.
- Source animation, skeleton, mesh, and prop assets are read-only inputs.
- A dry run precedes every mutating tool call.
- The Studio repository’s DSH MCP config (`cordis.patch.yml` / installer state) is never written by this workflow.

## Architecture invariants

- All generated Blueprints, AnimBlueprints, AnimLayerInterfaces, CameraManagers, and Components under `/Game/_AnimBuild/` inherit from 100% Engine-native parents (`ACharacter`, `APawn`, `UAnimInstance`, `UAnimLayerInterface`, `APlayerCameraManager`, `UActorComponent`) with `0` `AnimGraphNode_AnimBuild*` nodes and `0` empty graph stubs.
- GASP keeps PoseHistory sampling active through combat slots and returns to Motion Matching after montage completion or interruption.
- ALS preserves state-machine and layered-bone-blend ownership of locomotion and overlays.
- ALS-GASP uses the GASP base plus a native linked overlay layer (`Layering_Legs = 0`, `Layering_Pelvis = 0`). A custom black-box AnimGraph layering node or ALS BlendSpace substitution is a verification failure.
- Full-body and upper-body combat slots use distinct slot groups.
- Gameplay owns damage, hit authority, replication, and combo state. AnimBP owns pose presentation and notify emission.
- **Zero Isolated `.uasset` Hot-Edits**: Every fix must live in reproducible builders/recipes/tools (`--force` rebuildable) and pass Single-Build Zero-Regression Provenance (`P0-1..P0-27`).
- **Conflict-Free PIE Inputs**: Never bind `F1`–`F12`, Tilde, Escape, or `Shift+F1`.

## Result states

`PASS` means the requested check ran on the current final build and met its acceptance criterion (backed by telemetry + `read` visual confirmation where applicable). `PARTLY_DONE` means a named subset passed and remaining work is listed. `UNTESTED` means the check could not run. `FAIL` means evidence contradicts the criterion or stems from a stale build (`only_keys` / pre-build timestamps). Never convert missing editor or PIE evidence into `PASS`.
