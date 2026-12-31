"""Stage 0 (In-Editor): IK-Retarget upright UEFN FootOut Slide AnimSequences onto ALS SKM_AnimMan.

Produces clean-room pure AnimSequences under /Game/RawInputs/Human/ALS/Slide/ (or P["dest_dir"]):
  - AS_Slide_Into        (from M_Neutral_Slide_FootOut_Into_Rfoot)
  - AS_Slide_Loop        (from M_Neutral_Slide_FootOut_Loop)
  - AS_Slide_Exit_Crouch (from M_Neutral_Slide_FootOut_Out_Idle_Crouch)
Cleans up all temporary IKRig / IKRetargeter assets immediately after baking so ZERO
cross-skeleton or retargeter dependencies remain.
"""
import gc
import json
import unreal

P = PARAMS
TARGET_ROOT = (P.get("target_root") or "/Game/_AnimBuild/Human_ALS").rstrip("/")
if not TARGET_ROOT.startswith("/Game/_AnimBuild/"):
    raise RuntimeError(f"Refusing to write temp assets outside /Game/_AnimBuild/: {TARGET_ROOT}")

SLIDE_DIR = (P.get("dest_dir") or "/Game/RawInputs/Human/ALS/Slide").rstrip("/")
SRC_SLIDE_ROOT = (P.get("source_anim_dir") or "/Game/RawInputs/Human/UEFN/Animations/Slide").rstrip("/")
SOURCE_MESH_PATH = P.get("source_mesh") or "/Game/RawInputs/Human/UEFN/SKM_UEFN_Mannequin"
TARGET_MESH_PATH = P.get("target_mesh") or "/Game/RawInputs/Human/ALS/SKM_AnimMan"
TARGET_SKEL_PATH = P.get("target_skeleton") or "/Game/RawInputs/Human/ALS/SKM_AnimMan_Skeleton"
TMP_DIR = f"{TARGET_ROOT}/_TempSlideRetarget"

CLIPS = [
    ("M_Neutral_Slide_FootOut_Into_Rfoot", "AS_Slide_Into"),
    ("M_Neutral_Slide_FootOut_Loop", "AS_Slide_Loop"),
    ("M_Neutral_Slide_FootOut_Out_Idle_Crouch", "AS_Slide_Exit_Crouch"),
]

EA = unreal.EditorAssetLibrary
AT = unreal.AssetToolsHelpers.get_asset_tools()
src_mesh = unreal.load_asset(SOURCE_MESH_PATH)
dst_mesh = unreal.load_asset(TARGET_MESH_PATH)
target_skel = unreal.load_asset(TARGET_SKEL_PATH)
if not src_mesh or not dst_mesh or not target_skel:
    raise RuntimeError(f"Missing mesh/skeleton: src={src_mesh}, dst={dst_mesh}, skel={target_skel}")

if EA.does_directory_exist(TMP_DIR):
    EA.delete_directory(TMP_DIR)
EA.make_directory(TMP_DIR)
EA.make_directory(SLIDE_DIR)


def _setup_ik_rig(name, mesh_obj):
    rig = unreal.IKRigDefinitionFactory.create_new_ik_rig_asset(TMP_DIR, name)
    ctrl = unreal.IKRigController.get_controller(rig)
    ctrl.set_skeletal_mesh(mesh_obj)
    ok_auto = bool(ctrl.apply_auto_generated_retarget_definition())
    if not ok_auto or not list(ctrl.get_retarget_chains() or []):
        mod = unreal.SkeletonModifier()
        mod.set_skeletal_mesh(mesh_obj)
        bones = {str(b) for b in mod.get_all_bone_names()}
        ctrl.set_retarget_root("pelvis")
        ctrl.set_root_motion_bone("root")
        spine_end = "spine_05" if "spine_05" in bones else "spine_03"
        neck_end = "neck_02" if "neck_02" in bones else "neck_01"
        for cname, sb, eb, g in [
            ("Spine", "spine_01", spine_end, ""),
            ("Neck", "neck_01", neck_end, ""),
            ("Head", "head", "head", ""),
            ("LeftLeg", "thigh_l", "foot_l", "LeftFootIKGoal"),
            ("LeftFoot", "ball_l", "ball_l", ""),
            ("LeftClavicle", "clavicle_l", "clavicle_l", ""),
            ("LeftArm", "upperarm_l", "hand_l", "LeftHandIKGoal"),
            ("RightLeg", "thigh_r", "foot_r", "RightFootIKGoal"),
            ("RightFoot", "ball_r", "ball_r", ""),
            ("RightClavicle", "clavicle_r", "clavicle_r", ""),
            ("RightArm", "upperarm_r", "hand_r", "RightHandIKGoal"),
        ]:
            if sb in bones and eb in bones:
                ctrl.add_retarget_chain(cname, sb, eb, g if g else "None")
    return rig


src_rig = _setup_ik_rig("IK_UEFN_SlideTmp", src_mesh)
dst_rig = _setup_ik_rig("IK_ALS_SlideTmp", dst_mesh)

rtg = AT.create_asset("RTG_SlideTmp", TMP_DIR, unreal.IKRetargeter, unreal.IKRetargetFactory())
rctrl = unreal.IKRetargeterController.get_controller(rtg)
rctrl.set_ik_rig(unreal.RetargetSourceOrTarget.SOURCE, src_rig)
rctrl.set_ik_rig(unreal.RetargetSourceOrTarget.TARGET, dst_rig)
rctrl.set_preview_mesh(unreal.RetargetSourceOrTarget.SOURCE, src_mesh)
rctrl.set_preview_mesh(unreal.RetargetSourceOrTarget.TARGET, dst_mesh)
rctrl.add_default_ops()
rctrl.auto_map_chains(unreal.AutoMapChainType.FUZZY, True)
rctrl.auto_align_all_bones(unreal.RetargetSourceOrTarget.TARGET, unreal.RetargetAutoAlignMethod.CHAIN_TO_CHAIN)

src_asset_data = []
for src_name, dst_name in CLIPS:
    src_pkg = f"{SRC_SLIDE_ROOT}/{src_name}"
    if not EA.does_asset_exist(src_pkg):
        raise RuntimeError(f"Missing pure UEFN FootOut source clip: {src_pkg}")
    for old_pkg in (f"{SLIDE_DIR}/{src_name}", f"{SLIDE_DIR}/{dst_name}"):
        if EA.does_asset_exist(old_pkg):
            EA.delete_asset(old_pkg)
    src_asset_data.append(EA.find_asset_data(src_pkg))

inputs = unreal.IKRetargetBatchOperationInputs()
inputs.set_editor_property("assets_to_retarget", src_asset_data)
inputs.set_editor_property("source_mesh", src_mesh)
inputs.set_editor_property("target_mesh", dst_mesh)
inputs.set_editor_property("ik_retarget_asset", rtg)
inputs.set_editor_property("target_path", SLIDE_DIR)
inputs.set_editor_property("use_source_path", False)
inputs.set_editor_property("include_referenced_assets", False)
inputs.set_editor_property("overwrite_existing_files", True)
inputs.set_editor_property("retain_additive_flags", False)
retargeted = list(unreal.IKRetargetBatchOperation.run_batch_retarget(inputs) or [])

opts_eval = unreal.AnimPoseEvaluationOptions()
opts_eval.set_editor_property("extract_root_motion", False)
opts_eval.set_editor_property("incorporate_root_motion_into_pose", True)
opts_eval.set_editor_property("should_retarget", False)


def inspect_seq_motion(seq):
    L = float(seq.get_play_length())
    p_zs, f_zs = [], []
    n = 15
    for i in range(n):
        t = L * i / max(1, n - 1)
        pose = unreal.AnimPoseExtensions.get_anim_pose_at_time(seq, t, opts_eval)
        pz = unreal.AnimPoseExtensions.get_bone_pose(pose, "pelvis", unreal.AnimPoseSpaces.WORLD).translation.z
        flz = unreal.AnimPoseExtensions.get_bone_pose(pose, "foot_l", unreal.AnimPoseSpaces.WORLD).translation.z
        p_zs.append(round(float(pz), 2))
        f_zs.append(round(float(flz), 2))
    mid_pose = unreal.AnimPoseExtensions.get_anim_pose_at_time(seq, L * 0.5, opts_eval)
    ca_l_y = float(unreal.AnimPoseExtensions.get_bone_pose(mid_pose, "calf_l", unreal.AnimPoseSpaces.WORLD).translation.y)
    ft_l_y = float(unreal.AnimPoseExtensions.get_bone_pose(mid_pose, "foot_l", unreal.AnimPoseSpaces.WORLD).translation.y)
    return {
        "length": round(L, 3),
        "pelvis_z_min": min(p_zs),
        "pelvis_z_max": max(p_zs),
        "foot_l_z_range": round(max(f_zs) - min(f_zs), 2),
        "mid_calf_l_y": round(ca_l_y, 2),
        "mid_foot_l_y": round(ft_l_y, 2),
        "foot_forward_of_calf": ft_l_y > ca_l_y,
    }


results = {}
for src_name, dst_name in CLIPS:
    gen_pkg = f"{SLIDE_DIR}/{src_name}"
    dst_pkg = f"{SLIDE_DIR}/{dst_name}"
    if EA.does_asset_exist(gen_pkg):
        if EA.does_asset_exist(dst_pkg):
            EA.delete_asset(dst_pkg)
        if not EA.rename_asset(gen_pkg, dst_pkg):
            raise RuntimeError(f"Failed renaming {gen_pkg} -> {dst_pkg}")
    seq = unreal.load_asset(dst_pkg)
    if not isinstance(seq, unreal.AnimSequence):
        results[dst_name] = {"ok": False, "error": f"Missing retargeted AnimSequence: {dst_pkg}"}
        continue
    seq.set_editor_property("enable_root_motion", False)
    seq.set_editor_property("force_root_lock", True)
    try:
        seq.set_editor_property("asset_user_data", [])
    except Exception:
        pass
    EA.save_asset(dst_pkg, only_if_is_dirty=False)
    results[dst_name] = {"ok": True, "path": dst_pkg, "motion": inspect_seq_motion(seq)}

if EA.does_directory_exist(TMP_DIR):
    EA.delete_directory(TMP_DIR)
gc.collect()
unreal.SystemLibrary.collect_garbage()

print(json.dumps({
    "ok": all(v.get("ok") for v in results.values()) and not EA.does_directory_exist(TMP_DIR),
    "slide_dir": SLIDE_DIR,
    "retargeted_count": len(retargeted),
    "results": results,
}, indent=2))
