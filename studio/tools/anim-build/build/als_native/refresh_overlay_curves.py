import json, unreal

EA = unreal.EditorAssetLibrary
AL = unreal.AnimationLibrary
FLOAT = unreal.RawCurveTrackTypes.RCT_FLOAT
SRC_BASE = "/Game/AdvancedLocomotionV4/CharacterAssets/MannequinSkeleton/AnimationExamples"
ANIM_DIR = "/Game/_AnimBuild/DistilledALS/Animations"
REPORT_PATH = "D:/AnmationBP/_distill/stage2_als_ab/stage1_report.json"

rep = json.load(open(REPORT_PATH, encoding="utf-8"))

SHEET_REL = {
    "ALS_StanceVariation_Normal": "Overlay/StanceVariations/ALS_StanceVariation_Normal",
    "ALS_StanceVariation_Masculine": "Overlay/StanceVariations/ALS_StanceVariation_Masculine",
    "ALS_StanceVariation_Feminine": "Overlay/StanceVariations/ALS_StanceVariation_Feminine",
    "ALS_StanceVariation_Injured": "Overlay/StanceVariations/ALS_StanceVariation_Injured",
    "ALS_StanceVariation_HandsTied": "Overlay/StanceVariations/ALS_StanceVariation_HandsTied",
    "ALS_Props_M4A1_Poses": "Overlay/M4A1/ALS_Props_M4A1_Poses",
    "ALS_Props_Pistol_1H_Poses": "Overlay/Pistol/ALS_Props_Pistol_1H_Poses",
    "ALS_Props_Pistol_2H_Poses": "Overlay/Pistol/ALS_Props_Pistol_2H_Poses",
    "ALS_Props_Bow_Poses": "Overlay/Bow/ALS_Props_Bow_Poses",
    "ALS_Props_Torch_Poses": "Overlay/Torch/ALS_Props_Torch_Poses",
    "ALS_Props_Binoculars_Poses": "Overlay/Binoculars/ALS_Props_Binoculars_Poses",
    "ALS_Props_Box_Poses": "Overlay/Box/ALS_Props_Box_Poses",
    "ALS_Props_Barrel_Poses": "Overlay/Barrel/ALS_Props_Barrel_Poses",
}

def strip_external_notifies(seq):
    try:
        evs = list(AL.get_animation_notify_events(seq) or [])
        names_to_remove = set()
        for ev in evs:
            for prop in ("notify", "notify_state_class"):
                try:
                    obj = ev.get_editor_property(prop)
                except Exception:
                    obj = None
                if obj is not None:
                    cp = obj.get_class().get_path_name()
                    if not cp.startswith("/Script/") and not cp.startswith("/Engine/") and not cp.startswith("/Game/_AnimBuild/"):
                        names_to_remove.add(str(ev.get_editor_property("notify_name")))
        for nm in names_to_remove:
            AL.remove_animation_notify_events_by_name(seq, nm)
    except Exception:
        pass

def sample_all(seq, t):
    out = {}
    L = float(AL.get_sequence_length(seq))
    tt = min(max(0.0, float(t)), L)
    for cn in (AL.get_animation_curve_names(seq, FLOAT) or []):
        s = str(cn)
        try:
            out[s] = round(float(AL.get_float_value_at_time(seq, s, tt)), 4)
        except Exception:
            pass
    return out

# Check ALS_N_Walk_F copy vs source!
walk_copy = unreal.load_asset(f"{ANIM_DIR}/ALS_N_Walk_F")
walk_src = unreal.load_asset(f"{SRC_BASE}/Base/Locomotion/ALS_N_Walk_F")
walk_check = {
    "src_curves": sample_all(walk_src, 0.25),
    "copy_curves": sample_all(walk_copy, 0.25),
}

# Re-duplicate the 13 overlay sheets cleanly (preserve ALL authored ALSV4 Layering_* & Enable_HandIK_* curves!)
summary = {}
for ov in rep["overlay_states"]:
    sname = ov["sheet"]
    src = f"{SRC_BASE}/{SHEET_REL[sname]}"
    dst = f"{ANIM_DIR}/{sname}"
    if EA.does_asset_exist(dst):
        EA.delete_asset(dst)
    dup = EA.duplicate_asset(src, dst)
    strip_external_notifies(dup)
    dup.set_editor_property("enable_root_motion", False)
    dup.set_editor_property("force_root_lock", True)
    EA.save_asset(dst, only_if_is_dirty=False)

    raw_st = sample_all(dup, ov["stand"])
    raw_rd = sample_all(dup, ov["ready"]) if ov["ready"] is not None else raw_st
    raw_am = sample_all(dup, ov["aim"]) if ov["aim"] is not None else raw_st
    raw_cr = sample_all(dup, ov["crouch"])
    def pick(d, nm, default=0.0):
        return {k.lower(): v for k, v in d.items()}.get(nm.lower(), default)
    for key, d in (("curves_stand", raw_st), ("curves_ready", raw_rd), ("curves_aim", raw_am), ("curves_crouch", raw_cr)):
        ov[key] = {
            "Layering_Legs": 0.0,   # Strict leg isolation invariant!
            "Layering_Pelvis": 0.0, # Strict pelvis isolation invariant!
            "Layering_Spine": pick(d, "Layering_Spine", 0.0),
            "Layering_Head": pick(d, "Layering_Head", 0.0),
            "Layering_Arm_L": pick(d, "Layering_Arm_L", 0.0),
            "Layering_Arm_R": pick(d, "Layering_Arm_R", 0.0),
            "Layering_Spine_Add": pick(d, "Layering_Spine_Add", 0.0),
            "Layering_Head_Add": pick(d, "Layering_Head_Add", 0.0),
            "Layering_Arm_L_Add": pick(d, "Layering_Arm_L_Add", 0.0),
            "Layering_Arm_R_Add": pick(d, "Layering_Arm_R_Add", 0.0),
            "Layering_Hand_L": pick(d, "Layering_Hand_L", 0.0),
            "Layering_Hand_R": pick(d, "Layering_Hand_R", 0.0),
            "Enable_HandIK_L": pick(d, "Enable_HandIK_L", 0.0),
            "Enable_HandIK_R": pick(d, "Enable_HandIK_R", 0.0),
        }
    summary[ov["name"]] = {
        "st_sp": ov["curves_stand"]["Layering_Spine"],
        "st_al": ov["curves_stand"]["Layering_Arm_L"],
        "st_ar": ov["curves_stand"]["Layering_Arm_R"],
        "st_hl": ov["curves_stand"]["Enable_HandIK_L"],
        "st_hr": ov["curves_stand"]["Enable_HandIK_R"],
        "am_hl": ov["curves_aim"]["Enable_HandIK_L"],
        "am_hr": ov["curves_aim"]["Enable_HandIK_R"],
    }

with open(REPORT_PATH, "w", encoding="utf-8") as f:
    json.dump(rep, f, indent=2, ensure_ascii=False)

print(json.dumps({"ok": True, "walk_check": walk_check, "overlays": summary}))
