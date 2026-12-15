# IK Rig / IK Retargeter — retargeting body animation, measuring, and the Python API by version

Covers moving animation between skeletons in the editor (a marketplace or third-party
character onto Manny / GASP animation, or the reverse), proving the pose is right by
**measurement**, and the IK Rig / IK Retargeter script API version by version.

> **Provenance.** Ported from `ueboxai/uebox` `resources/skills/ue-animation-retargeting`
> (+ `api.md`, `measurement.md`), Apache-2.0, commit `dc7d643`, merged 2026-10-21. Upstream
> states the API availability table was checked header by header on nine local engines
> (UE 5.0 → 5.8) and its measurement workflow was accepted on 5.5. Upstream drove the
> editor through its own plugin tools (`anim_retarget`, `anim_measure`, `anim_preview`);
> those steps are rewritten here as editor Python / MCP work. Not re-verified here — probe
> with `hasattr` and the pinned engine wins on conflict.

## Workflow

1. **Read the source animation first** — frame rate, frame count, bone tracks.
2. **An existing, tuned IK Retargeter wins.** Use it as-is; do not rebuild rigs or auto-align
   over a user's configuration.
3. **No configuration yet** → create source and target IK Rigs, auto-characterize (5.4+),
   map chains with **EXACT** matching, align the retarget pose (below).
4. **Prove it on two short clips before batching:** an idle for the static pose, a walk/run for
   motion. Only then batch-retarget the set.
5. **Measure the outputs and show one picture plus this round's numbers.**

Driving it here: every step is editor Python (`unreal.IKRigController`,
`unreal.IKRetargeterController`, `unreal.IKRetargetBatchOperation`), run through Epic's
`ProgrammaticToolset.execute_tool_script` when MCP is connected (`ue5-mcp` §0) or the editor's
Python console. Epic's toolsets have no dedicated retarget tool; skeletal mesh and bone reads go
through `SkeletalMeshTools` (`describe_toolset` for names).

## Chain mapping and pose — what "done" means

- **Zero chains mapped → stop.** Do not export dead animation. Check the returned mapping and the
  unmapped chains; an unmapped limb is not done.
- **EXACT, never a silent fall back to FUZZY.** Fuzzy matching (edit distance) can pair chains with
  similar names and different meanings.
- **Source A-pose vs target T-pose:** a successful export with the right frame count does not prove
  the pose is right. New configurations auto-align, but still look at the result. Collapsed
  shoulders or hands through the body → check the retarget pose and the chains before touching
  any parameter.
- **Chains only map bones.** Feet that don't slide and hands that stay on props need IK goals and a
  solver; auto-generation does not mean those constraints are met.
- **Before editing an existing retargeter or IK Rig, list its referencers** — one IK Rig is often
  shared by several retargeters, so changing its chains changes them all. For a user's
  configuration, say which edits you'd make and get a yes; afterwards re-export the same clip to
  a new path and compare numbers on the same frame.

## Judge the pose by measuring — not by screenshots, not in PIE

The reliable path is **export a clip, measure the clip**:

1. Retarget a short idle with the existing retargeter to a scratch path.
2. Look at frame 0 of the export from the front and the side (pose it on a SkeletalMeshActor in
   single-node mode at that time and capture through `EditorAppToolset`).
3. Measure the upper-arm-to-spine angle (vectors from four bone names: spine start/end, upper-arm
   start/end) on the source and on the export, and report the difference with the pictures. There
   is no fixed degree threshold — the smaller the difference for the same action, the better; how
   much is acceptable is the user's call from the picture.

Bone transforms for measuring come from `unreal.AnimationLibrary`'s bone-pose-for-frame calls,
which return **bone-local** transforms — compose up the parent chain for component space (verify
the exact function names with `help(unreal.AnimationLibrary)` on the pinned engine). Units are
centimetres and degrees, component space.

**Do not** screenshot the retarget editor's preview to decide — it is a patch of editor UI and
"arms down or still T-pose" cannot be read reliably from it (upstream misreported a T-pose as
aligned twice in one day). **Do not** start PIE to read bone values: PIE returns prints and pixels,
not bone transforms, and in Python `sleep` after starting simulation only blocks the game thread —
the world stays `None`.

## In motion: sliding, sinking, stride

A correct static pose only proves the retarget pose. Pick a walk or run from the same batch and
measure source and output **on the same time** (align by seconds, not frame numbers, when frame
rates differ) for `pelvis`, `foot_l/r`, `ball_l/r`:

- **Is the root moving?** A horizontal root displacement range means the root travels; near zero
  means in place (an in-place clip, or root motion locked back by the engine).
- **Sinking / floating:** compare the lowest ball Z on planted frames; the baseline is the same
  bone in an animation that ships with the target skeleton (most packs include an idle). Without
  one, say the ground reference was judged by eye from the side view.
- **Sliding (root moving):** planted frames = ball Z near its minimum (list the Z series first and
  use the same rule on both sides). A planted foot should barely move horizontally. The source may
  slide a little itself — **only the output's excess over the source is retarget-induced**.
- **Stride (both cases):** output ÷ source should be close to the leg-length ratio (pelvis Z at
  frame 0 of each side's idle). Root moving: compare root horizontal displacement. In place: the
  planted foot moves backwards at constant speed (treadmill, not sliding) — compare that speed.
- **Foot speed:** XY displacement between truly adjacent sampled frames ÷ frame interval; never
  call a position jump across dozens of frames a frame skip.
- `root_displacement` as a bounding-box size is not path length — sample the root bone per frame.

**When it doesn't match, in this order** (change one thing, re-export, re-measure on the same
frame):

1. Wrong stride → root / pelvis translation scaling: Root Settings up to 5.5, the **Pelvis Motion
   op** from 5.6 (the default scale is the pelvis-height ratio, so a stride ratio off from it
   usually means that scale was changed or isn't applied).
2. Right stride, still sliding → are the leg chains FK only; is the foot IK goal enabled?
3. Sinking / floating → measure `pelvis` and `foot_*` Z on the same frame to separate a whole-body
   height offset (root) from legs not reaching (pose or chain).

What measurement can't see — in-game movement speed vs stride depends on the movement component —
needs the user to walk it in PIE; don't claim "no more sliding" for them.

## Auto-align and manual offsets

- **Call `auto_align_all_bones` once**, then verify with the three steps above. If the editor
  connection drops after it, do not call it again — check whether the editor process is alive,
  wait for it, read back, and report which step dropped.
- A retarget run that creates its own configuration also auto-aligns internally. For a skeleton
  that already dropped the connection on auto-align, always pass the existing retargeter.
- `set_rotation_offset_for_retarget_pose_bone` writes a **local-space, post-multiplied delta**
  (below) — the read-back quaternion doesn't show a direction. Measure the actual angle before
  deciding to touch it.
- From 5.6 chain and root settings live on the op stack: `dir()` the controller before calling,
  don't guess names.

## API availability by version

| | 5.0 | 5.1 | 5.2 | 5.3 | 5.4 | 5.5 | 5.6 | 5.7 | 5.8 |
|---|---|---|---|---|---|---|---|---|---|
| both controllers visible to script | ✗ | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| `apply_auto_generated_retarget_definition` / `apply_auto_fbik` | ✗ | ✗ | ✗ | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ |
| `auto_align_all_bones` | ✗ | ✗ | ✗ | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ |
| op stack (`get_num_retarget_ops`, `get_op_controller` …) | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✓ | ✓ | ✓ |
| `get_retarget_chain_settings` / `get_root_settings` / `get_global_settings` | ✗ | ✗ | ✓ | ✓ | ✓ | ✓ | deprecated | deprecated | deprecated |
| `duplicate_and_retarget` | ✗ | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | deprecated |
| `run_batch_retarget` | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✓ |

On 5.0 / 5.1 `UIKRetargeterController` and `UIKRigController` have no `UFUNCTION`s at all — the
classes don't exist in Python. **Branch on `hasattr`, never on the version number.**

### IKRigController — rig and chains

`unreal.IKRigController.get_controller(ik_rig)`; create the asset with
`AssetToolsHelpers.get_asset_tools().create_asset(name, folder, unreal.IKRigDefinition,
unreal.IKRigDefinitionFactory())`.

| Call | Returns | Notes |
|---|---|---|
| `set_skeletal_mesh(mesh)` / `get_skeletal_mesh()` | `bool` / mesh | changing the mesh resets existing chains — compare first |
| `apply_auto_generated_retarget_definition()` | `bool` | 5.4+; the UI's Auto-Characterize — whole chain set + retarget root |
| `apply_auto_fbik()` | `bool` | 5.4+; adds a Full Body IK solver and goals |
| `add_retarget_chain(name, start, end, goal)` | `Name` | `None` on failure; **the returned name may differ** (deduplicated to `Spine_0` etc.) — use the return value |
| `set_retarget_root(bone)` | `bool` | usually `pelvis` / `Hips` |
| `get_retarget_chains()` | `Array[BoneChain]` | read `.chain_name` |
| `get_retarget_chain_start_bone(name)` / `..._end_bone(name)` | `Name` | read back with these, not the `BoneChain` bone fields |
| `remove_retarget_chain` / `rename_retarget_chain` | `bool` / `Name` | |
| `add_solver` / `add_new_goal` / `connect_goal_to_solver` | | only when IK is needed (planted feet, hands on props) |

**A missing bone name does not raise** — it logs a warning and returns `None`. Check every return.

### IKRetargeterController — rigs, mapping, pose

`unreal.IKRetargeterController.get_controller(retargeter)`; create with
`create_asset(name, folder, unreal.IKRetargeter, unreal.IKRetargetFactory())`.

| Call | Returns | Notes |
|---|---|---|
| `set_ik_rig(side, rig)` / `get_ik_rig(side)` | none / rig | `side` is the enum `unreal.RetargetSourceOrTarget.SOURCE` / `.TARGET` — a string fails with `Failed to convert parameter`. No return value: read back with `get_ik_rig` |
| `set_preview_mesh` / `get_preview_mesh` | | editor preview only; doesn't affect batch results |
| `auto_map_chains(type, force_remap)` | none | silent — **read back every chain with `get_source_chain`** |
| `set_source_chain(source, target)` | `bool` | source first, target second |
| `get_source_chain(target)` | `Name` | `None` when unmapped |
| `auto_align_all_bones(side)` | none | 5.4+; resets that side's retarget pose, then aligns. **5.4 / 5.5 take only this argument** — `method=` is a TypeError; use `auto_align_bones(bones, method, side)` to choose a method |
| `get_retarget_poses(side)` | `Map[Name, IKRetargetPose]` | there is **no** `get_all_retarget_pose_names` — the keys are the names |
| `get_current_retarget_pose_name` / `create_retarget_pose` / `set_current_retarget_pose` | | one asset can hold several retarget poses |
| `set_/get_rotation_offset_for_retarget_pose_bone(bone, …, side)` | | per-bone pose offset; the only manual alignment path on 5.2 / 5.3 |

### The 5.6+ op stack

From 5.6 the retargeter is an **op stack** (FK Chains, IK Chains, Pelvis Motion, Stride Warping …);
mapping, chain settings and root settings live on their ops. The old controller getters still exist
but are deprecated and may not return what is in effect.

| Call | Notes |
|---|---|
| `get_num_retarget_ops()` | **not** `get_num_ops` |
| `get_op_name(i)` / `get_index_of_op_by_name(name)` | iterate by index; there is no `get_all_op_names` |
| `get_retarget_op_enabled(i)` / `set_retarget_op_enabled(i, on)` | **int index** — a name fails with `Cannot nativize 'str' as 'int32'` |
| `get_op_controller(i)` | type varies by op (`IKRetargetFKChainsController`, `IKRetargetPelvisMotionController` …), each with `get_settings()` / `set_settings()` |
| `add_retarget_op(op_type)` | struct name without `F` (`'IKRetargetFKChainsOp'`); looked up with `FindObject` — if the short name returns −1 (warning only), pass `'/Script/IKRig.IKRetargetFKChainsOp'` |
| `add_default_ops()` | the default set |
| `auto_map_chains` / `set_source_chain` / `get_source_chain` | gain an `op_name`; omitted = first op with chain mapping |

Op types (all `IKRetarget<Name>Op`): AlignPoleVector, CopyBasePose, CurveRemap, FKChains,
FilterBone, FloorConstraint, IKChains, PelvisMotion, PinBone, AdditivePose, RootMotion, RunIKRig,
ScaleSource, SpeedPlanting, StretchChain, StrideWarping.

```python
c = unreal.IKRetargeterController.get_controller(retargeter)
for i in range(c.get_num_retarget_ops()):
    ctrl = c.get_op_controller(i)
    print(i, c.get_op_name(i), type(ctrl).__name__, c.get_retarget_op_enabled(i))
    if isinstance(ctrl, unreal.IKRetargetFKChainsController):
        for chain in ctrl.get_settings().chains_to_retarget:
            print("  ", chain.target_chain_name)
```

### The space of retarget-pose offsets

The quaternion written by `set_rotation_offset_for_retarget_pose_bone` and read by its getter is a
**delta in the bone's local space, post-multiplied onto the reference pose**: the engine composes
`local = ref_pose_local * offset` (retarget-pose application in `IKRetargetProcessor.cpp`). So it
is not a world orientation and says nothing readable about where the arm points; to turn a bone to
a global direction, multiply the parent chain's global rotation back in first. Judge alignment by
measuring, never by this number.

### Names you're unsure of — ask the engine

```python
c = unreal.IKRetargeterController.get_controller(retargeter)
print([m for m in dir(c) if not m.startswith("_")])
print(c.set_ik_rig.__doc__)   # parameter types
```

`Failed to convert parameter` almost always means an enum was passed as a string, or a name where
an int index was expected.

### Batch retargeting

5.2–5.7: `unreal.IKRetargetBatchOperation.duplicate_and_retarget(assets, source_mesh, target_mesh,
retargeter, search="", replace="", prefix="", suffix="_Hero", include_referenced_assets=True)`.
5.8: struct input — `unreal.IKRetargetBatchOperationInputs()` with `assets_to_retarget`,
`source_mesh`, `target_mesh`, `ik_retarget_asset`, `suffix`, plus `target_path`,
`use_source_path`, `overwrite_existing_files`, `retain_additive_flags`, then
`run_batch_retarget(inputs)` (the old call is deprecated). Both return the new `Array[AssetData]`.
Pick with `hasattr(unreal.IKRetargetBatchOperation, "run_batch_retarget")`. Batch retargeting
crashed inside a commandlet upstream — run it in a full editor; a commandlet that compiles is not a
retarget acceptance.

### Enums

| Python | Values |
|---|---|
| `unreal.RetargetSourceOrTarget` | `SOURCE`, `TARGET` |
| `unreal.AutoMapChainType` | `EXACT` (same name, case-insensitive), `FUZZY` (nearest by edit distance), `CLEAR` |
| `unreal.RetargetAutoAlignMethod` | `CHAIN_TO_CHAIN` (default), `MESH_TO_MESH`; 5.4 / 5.5 have only these two — later versions may add `LOCAL_ROTATION_AXES` / `GLOBAL_ROTATION_AXES` (require matching bone axes on both sides, otherwise wild results); `hasattr` first |

### 5.2 / 5.3: chains by hand

No auto-characterize: add chains one by one with the target skeleton's real bone names (check them
against the skeletal mesh's bone list first), set the retarget root, and **keep chain names
identical on source and target** so `auto_map_chains(EXACT)` pairs them — otherwise map each with
`set_source_chain`.

```python
ctrl = unreal.IKRigController.get_controller(rig)
ctrl.set_skeletal_mesh(mesh)
if not ctrl.set_retarget_root("pelvis"):
    raise RuntimeError("retarget root failed — check the bone name")
wanted = [("Spine", "spine_01", "spine_03"), ("LeftArm", "clavicle_l", "hand_l"),
          ("RightArm", "clavicle_r", "hand_r"), ("LeftLeg", "thigh_l", "foot_l"),
          ("RightLeg", "thigh_r", "foot_r")]
added = {}
for name, start, end in wanted:
    actual = str(ctrl.add_retarget_chain(name, start, end, "None"))
    if actual == "None":
        raise RuntimeError("chain failed (missing bone): %s %s-%s" % (name, start, end))
    added[name] = actual   # may have been renamed by deduplication
```

## Copying a fixed pose between clips

Copy poses only between **non-additive sequences on the same skeleton**. Write every bone's local
transform (fill missing tracks from the reference pose); the main range is inclusive, blend frames
sit before and after it, and keys outside the written and blend ranges stay. Seven summary numbers
matching does not prove wrists and fingers were written — check the full pose, then measure and
look at the same time.

## Traps found in practice

- Reading child component transforms from a cached component-space pose and then modifying the
  parent can leave the cache holding the old child result — modify parents first, then recompute.
- One Biped target exported ~47 cm too high: measuring `pelvis` and `foot_l` Z on the same frame,
  source vs target, located that retargeter's root-motion copy setting. **A measurement of that
  configuration, not a rule that Bipeds need root motion off** — measure both sides first.
- All chains mapped and exported ≠ it plays at runtime: montages need a Slot node in the AnimBP,
  and a generator's or Blueprint's CDO reference can be overwritten by a construction script. Read
  back Mesh → Skeleton → AnimBP Slot → Montage → CDO reference before saying it's wired.
- Calls that fail with `Failed to convert parameter`: `set_ik_rig`'s first argument needs the
  enum; `get_retarget_op_enabled` needs an int index.
- Removing a whole abandoned character pack: delete the folder as one batch after a dry-run list
  the user approved — never loop `EditorAssetLibrary.delete_asset` in Python, which garbage-collects
  per asset and locks the editor up.
