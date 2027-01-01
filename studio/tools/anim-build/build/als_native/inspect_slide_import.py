"""Inspect imported Slide sequences vs ALS_CLF_Pose / ALS_N_Pose bone heights & orientations."""
import json, unreal

opts = unreal.AnimPoseEvaluationOptions()
opts.set_editor_property("extract_root_motion", False)
opts.set_editor_property("incorporate_root_motion_into_pose", True)
opts.set_editor_property("should_retarget", False)

def sample(path):
    seq = unreal.load_asset(path)
    if not seq:
        return {"exists": False}
    L = float(seq.get_play_length())
    rows = []
    for t in (0.0, 0.25, 0.5, 1.0, min(2.0, L * 0.5), L * 0.9):
        if t > L:
            continue
        p = unreal.AnimPoseExtensions.get_anim_pose_at_time(seq, float(t), opts)
        row = {"t": round(t, 2)}
        for b in ("root", "pelvis", "spine_03", "head", "thigh_l", "calf_l", "foot_l", "foot_r", "hand_l", "hand_r"):
            tf = unreal.AnimPoseExtensions.get_bone_pose(p, b, unreal.AnimPoseSpaces.WORLD)
            row[b] = [round(tf.translation.x, 1), round(tf.translation.y, 1), round(tf.translation.z, 1)]
        rows.append(row)
    return {"exists": True, "length": round(L, 3), "samples": rows}

out = {
    "ALS_N_Pose": sample("/Game/AdvancedLocomotionV4/CharacterAssets/MannequinSkeleton/AnimationExamples/Base/BasePoses/ALS_N_Pose"),
    "ALS_CLF_Pose": sample("/Game/AdvancedLocomotionV4/CharacterAssets/MannequinSkeleton/AnimationExamples/Base/BasePoses/ALS_CLF_Pose"),
    "AS_Slide_Into": sample("/Game/_AnimBuild/DistilledALS/Extensions/Slide/AS_Slide_Into"),
    "AS_Slide_Loop": sample("/Game/_AnimBuild/DistilledALS/Extensions/Slide/AS_Slide_Loop"),
    "AS_Slide_Exit_Crouch": sample("/Game/_AnimBuild/DistilledALS/Extensions/Slide/AS_Slide_Exit_Crouch"),
}
print(json.dumps(out, indent=2))
