"""Live introspection of ALS_UE58 (AdvancedLocomotionV4) via BlueprintDumpTool + AnimLoco T0/T2/T4/T5/T6.

Read-only: never modifies or dirties any source package.
Writes structured JSON to PARAMS["out_path"].
"""

import json
import os
import unreal

P = PARAMS
OUT_PATH = P["out_path"]
os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)

GL = unreal.AnimBuildGraphLibrary
AL_SM = unreal.AnimLocoALSStateMachineLibrary
PT = getattr(unreal, "AnimLocoProjectTools", None)
MT = getattr(unreal, "AnimLocoMovementTools", None)
LT = getattr(unreal, "AnimLocoLayeringTools", None)
AT = getattr(unreal, "AnimLocoActionTools", None)
ST = getattr(unreal, "AnimLocoSkeletonAssetTools", None)

TARGET_BPS = [
    "/Game/AdvancedLocomotionV4/CharacterAssets/MannequinSkeleton/ALS_AnimBP",
    "/Game/AdvancedLocomotionV4/Blueprints/CharacterLogic/ALS_Base_CharacterBP",
    "/Game/AdvancedLocomotionV4/Blueprints/CharacterLogic/ALS_AnimMan_CharacterBP",
    "/Game/AdvancedLocomotionV4/Blueprints/CameraSystem/ALS_PlayerCameraManager",
    "/Game/AdvancedLocomotionV4/Blueprints/CameraSystem/ALS_PlayerCameraBehavior",
]

report = {
    "project": "ALS_UE58",
    "toolsets_online": {
        "AnimLocoProjectTools": PT is not None,
        "AnimLocoMovementTools": MT is not None,
        "AnimLocoALSStateMachineTools": getattr(unreal, "AnimLocoALSStateMachineTools", None) is not None,
        "AnimLocoLayeringTools": LT is not None,
        "AnimLocoActionTools": AT is not None,
        "AnimLocoSkeletonAssetTools": ST is not None,
        "AnimLocoGaspCoreLibrary": getattr(unreal, "AnimLocoGaspCoreLibrary", None) is not None,
        "AnimLocoALSStateMachineLibrary": AL_SM is not None,
        "BlueprintDumpTool": hasattr(GL, "dump_with_blueprint_dump_tool_to_json"),
    },
    "bdt_dumps": {},
    "state_machines": {},
    "architecture": None,
    "state_contract": None,
    "movement": None,
    "overlays": None,
    "skeleton_profile": None,
    "overlay_sheet_curves": {},
    "mantle_curves": {},
    "props": [],
}

# T0: Architecture + state contract
if PT:
    report["architecture"] = json.loads(PT.detect_architecture(["/Game/AdvancedLocomotionV4"]))
    report["state_contract"] = json.loads(PT.get_state_contract(["/Game/AdvancedLocomotionV4"]))

# T1: Skeleton profile for ALSV4 Mannequin
ar = unreal.AssetRegistryHelpers.get_asset_registry()
skel_candidates = [
    str(ad.package_name) + "." + str(ad.asset_name)
    for ad in ar.get_assets_by_path("/Game/AdvancedLocomotionV4/CharacterAssets", recursive=True)
    if str(ad.asset_class_path.asset_name) == "Skeleton"
]
report["skeleton_candidates"] = skel_candidates
if ST and skel_candidates:
    report["skeleton_profile"] = json.loads(ST.profile_skeleton(skel_candidates[0]))

# T2: Character movement ownership & properties
if MT:
    report["movement"] = json.loads(MT.inspect_character_movement("/Game/AdvancedLocomotionV4/Blueprints/CharacterLogic/ALS_AnimMan_CharacterBP"))

# T4: State machine listing via AnimGraphService + ALS bridge
ag = getattr(unreal, "AnimGraphService", None)
abp_path = TARGET_BPS[0]
if ag:
    try:
        sms = ag.list_state_machines(abp_path)
        for sm in sms:
            mname = str(sm.get_editor_property("machine_name"))
            states = [str(s.get_editor_property("state_name")) for s in ag.list_states_in_machine(abp_path, mname)]
            trans = [
                {
                    "from": str(t.get_editor_property("source_state")),
                    "to": str(t.get_editor_property("dest_state")),
                    "rule": str(t.get_editor_property("rule_summary")),
                    "blend": float(t.get_editor_property("blend_duration")),
                    "auto": bool(t.get_editor_property("is_automatic")),
                }
                for t in ag.get_state_transitions(abp_path, mname)
            ]
            report["state_machines"][mname] = {"states": states, "transitions": trans}
    except Exception as exc:
        report["state_machines_error"] = str(exc)

# BlueprintDumpTool full dumps (bounded to avoid huge JSON)
for bp_path in TARGET_BPS:
    try:
        raw = GL.dump_with_blueprint_dump_tool_to_json(bp_path, "auto", "", 0, 120000)
        parsed = json.loads(raw)
        name = bp_path.rsplit("/", 1)[-1]
        dump_txt = parsed.get("dump", "")
        txt_path = os.path.join(os.path.dirname(OUT_PATH), f"bdt_{name}.txt")
        with open(txt_path, "w", encoding="utf-8") as f:
            f.write(dump_txt)
        report["bdt_dumps"][name] = {
            "ok": parsed.get("ok"),
            "chars": len(dump_txt),
            "truncated": parsed.get("truncated"),
            "file": txt_path,
        }
    except Exception as exc:
        report["bdt_dumps"][bp_path] = {"ok": False, "error": str(exc)}

# T5: Overlay sheets & layering curve inspection (all 13!)
if LT:
    report["overlays"] = json.loads(LT.list_overlay_states(["/Game/AdvancedLocomotionV4"]))
    for ad in sorted(ar.get_assets_by_path("/Game/AdvancedLocomotionV4/CharacterAssets/MannequinSkeleton/AnimationExamples/Overlay", recursive=True), key=lambda a: str(a.package_name)):
        if str(ad.asset_class_path.asset_name) == "AnimSequence":
            aname = str(ad.asset_name)
            if "Poses" in aname or "StanceVariation_" in aname:
                if "NoCurves" in aname:
                    continue
                p = str(ad.package_name)
                try:
                    info = json.loads(LT.inspect_layering(p))
                    seq = unreal.load_asset(p)
                    report["overlay_sheet_curves"][aname] = {
                        "path": p,
                        "length": round(float(seq.get_play_length()), 4) if seq else 0.0,
                        "curves": info.get("data", {}).get("layering_curves", {}),
                    }
                except Exception as exc:
                    report["overlay_sheet_curves"][aname] = {"path": p, "error": str(exc)}

# Sample Mantle & camera blend curves + DataTable MovementModelTable
for ad in ar.get_assets_by_path("/Game/AdvancedLocomotionV4/Data/Curves/MantleCurves", recursive=True):
    cv = unreal.load_asset(str(ad.package_name))
    if isinstance(cv, unreal.CurveVector):
        try:
            tmin, tmax = cv.get_time_range()
            n = max(2, int(round((tmax - tmin) * 30.0)) + 1)
            samples = {"x": [], "y": [], "z": []}
            for i in range(n):
                t = tmin + (tmax - tmin) * i / (n - 1)
                v = cv.get_vector_value(t)
                samples["x"].append([round(float(t), 3), round(float(v.x), 4)])
                samples["y"].append([round(float(t), 3), round(float(v.y), 4)])
                samples["z"].append([round(float(t), 3), round(float(v.z), 4)])
            report["mantle_curves"][str(ad.asset_name)] = {"range": [round(float(tmin), 3), round(float(tmax), 3)], "samples": samples}
        except Exception as exc:
            report["mantle_curves"][str(ad.asset_name)] = {"error": str(exc)}

# Props list
for ad in ar.get_assets_by_path("/Game/AdvancedLocomotionV4/Props/Meshes", recursive=True):
    report["props"].append({
        "name": str(ad.asset_name),
        "path": str(ad.package_name),
        "class": str(ad.asset_class_path.asset_name),
    })

# BlendSpaces in ALSV4
report["blend_spaces"] = []
for ad in ar.get_assets_by_path("/Game/AdvancedLocomotionV4/CharacterAssets", recursive=True):
    cls = str(ad.asset_class_path.asset_name)
    if "BlendSpace" in cls or "AimOffset" in cls:
        report["blend_spaces"].append({"name": str(ad.asset_name), "path": str(ad.package_name), "class": cls})

with open(OUT_PATH, "w", encoding="utf-8") as f:
    json.dump(report, f, indent=2, ensure_ascii=False, default=str)

print(json.dumps({
    "ok": True,
    "out_path": OUT_PATH,
    "toolsets_online": report["toolsets_online"],
    "skeletons": skel_candidates,
    "state_machine_count": len(report["state_machines"]),
    "overlay_sheet_count": len(report["overlay_sheet_curves"]),
    "blend_spaces": len(report["blend_spaces"]),
    "props": len(report["props"]),
}))
