"""Stage 2 (In-Editor): Build 100% engine-native ABP_DistilledGASP and CHT_PoseSearchDatabases.

Parent class: /Script/Engine.AnimInstance (zero private AnimBuildRuntime parents, zero AnimGraphNode_AnimBuild*).
All bone names are resolved geometrically from pairing-manifest.json + profiles.json + skeletons.json.
All tuning parameters come from gasp-universal.recipe.json + gasp-traversal-and-slide.ext.json.
"""

import json
import os

import unreal

P = PARAMS
TARGET_ROOT = P["target_root"].rstrip("/")
if not TARGET_ROOT.startswith("/Game/_AnimBuild/"):
    raise RuntimeError(f"Refusing to write outside /Game/_AnimBuild/: {TARGET_ROOT}")

EA = unreal.EditorAssetLibrary
B = unreal.BlueprintService
AG = unreal.AnimGraphService
GC = unreal.AnimLocoGaspCoreLibrary
CH = unreal.AnimBuildChooserLibrary
GL = unreal.AnimBuildGraphLibrary
SM = unreal.AnimLocoALSStateMachineLibrary

RECIPE = json.load(open(P["recipe_path"], encoding="utf-8"))
PAIRING = json.load(open(P["pairing_path"], encoding="utf-8"))
PROFILES = json.load(open(P["profiles_path"], encoding="utf-8"))["profiles"]
SKELETONS = json.load(open(P["skeletons_path"], encoding="utf-8"))["skeletons"]
MANIFEST = json.load(open(P["manifest_path"], encoding="utf-8"))["anims"]
STAGE1 = json.load(open(P["stage1_report_path"], encoding="utf-8"))

SKEL_OBJ = PAIRING["skeleton"]
SKEL_PKG = SKEL_OBJ.split(".")[0]
SKEL_ASSET = unreal.load_asset(SKEL_PKG)
PROF = next(p for p in PROFILES if p["path"] == SKEL_OBJ)
SKEL_RAW = next(s for s in SKELETONS if s["path"] == SKEL_OBJ)
SLOTS = PAIRING["semantic_slots"]
BODY_BONE = SLOTS["@propulsion.body"]
LIMB_ENDS = list(SLOTS.get("@propulsion.limb[*].end") or [])
LIMB_STARTS = list(SLOTS.get("@propulsion.limb[*].start") or [])
LIMB_TIPS = list(SLOTS.get("@propulsion.limb[*].tip") or [])
AIM_CHAIN = list(SLOTS.get("@aim.chain[*]") or [])
SPINE_BONES = next((c["bones"] for c in PROF["chains"] if c["role"] == "spine"), AIM_CHAIN)
HEAD_BONE = SLOTS.get("@aim.head") or PROF.get("head") or (AIM_CHAIN[-1] if AIM_CHAIN else BODY_BONE)

# Geometric IK helper matching (same rule as build_mm.py, zero literal bone names!)
def compute_warping_rig():
    pos = {b["name"]: b["pos"] for b in SKEL_RAW["bones"]}
    rot = {b["name"]: b.get("rot") for b in SKEL_RAW["bones"]}
    parent = {b["name"]: b.get("parent") for b in SKEL_RAW["bones"]}
    helpers = {b for c in PROF["chains"] if c["role"] == "helper" for b in c["bones"]}
    feet, roots = [], set()
    for c in PROF["chains"]:
        if c["role"] != "leg":
            continue
        fk = c["end"]
        ik = min(helpers, key=lambda h: sum((pos[h][i] - pos[fk][i]) ** 2 for i in range(3)), default=None)
        if not ik or sum((pos[ik][i] - pos[fk][i]) ** 2 for i in range(3)) > 2.0:
            continue
        # Hinge axis in knee bone local space
        hinge = "Z"
        bones = c["bones"]
        if len(bones) >= 3 and rot.get(bones[-2]):
            a, b, e = pos[bones[0]], pos[bones[-2]], pos[bones[-1]]
            u = [b[i] - a[i] for i in range(3)]
            v = [e[i] - b[i] for i in range(3)]
            n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
            x, y, z, w = rot[bones[-2]]
            qx, qy, qz, qw = -x, -y, -z, w
            t = [2 * (qy * n[2] - qz * n[1]), 2 * (qz * n[0] - qx * n[2]), 2 * (qx * n[1] - qy * n[0])]
            loc = [n[0] + qw * t[0] + (qy * t[2] - qz * t[1]), n[1] + qw * t[1] + (qz * t[0] - qx * t[2]), n[2] + qw * t[2] + (qx * t[1] - qy * t[0])]
            hinge = "XYZ"[max(range(3), key=lambda i: abs(loc[i]))]
        feet.append({"thigh": c["start"], "fk": fk, "ik": ik, "ball": c["tip"], "limb_bones": max(2, len(bones) - 1), "hinge": hinge})
        roots.add(parent[ik])
    ik_root = roots.pop() if len(roots) == 1 else (parent.get(feet[0]["ik"]) if feet else BODY_BONE)
    return {"pelvis": BODY_BONE, "ik_root": ik_root, "feet": feet, "spine": SPINE_BONES}

WARP = compute_warping_rig()

# Check contact curves present from Stage 1 baked footspeed or pure AnimSequences
stage1_cc = STAGE1.get("contact_curves") or {}
all_curves = {c for a in MANIFEST if a.get("skeleton") == SKEL_OBJ for c in a.get("curves", [])}
contact_curves = {}
for f in WARP["feet"]:
    fk_l = f["fk"].lower()
    side_tok = "l" if fk_l.endswith(("_l", "l")) else "r"
    cname = stage1_cc.get(f["fk"]) or stage1_cc.get(fk_l) or next(
        (c for c in sorted(all_curves) if "contact" in c.lower() and c.lower().endswith("_" + side_tok)), None
    )
    if cname:
        contact_curves[f["fk"]] = cname
use_contact_curves = len(contact_curves) == len(WARP["feet"]) and len(WARP["feet"]) > 0
use_remap_curves = use_contact_curves and not bool(stage1_cc)

def jcall(fn, payload):
    raw = fn(json.dumps(payload, ensure_ascii=False))
    data = json.loads(raw)
    if not data.get("ok"):
        raise RuntimeError(f"GaspCore call failed: {data}")
    return data

def must_connect(bp_path, graph, src, sp, dst, dp):
    jcall(GC.wire_anim_graph_pins, {
        "blueprint": bp_path,
        "graph": graph,
        "links": [{"source_id": src, "source_pin": sp, "target_id": dst, "target_pin": dp}],
        "target_path": bp_path,
        "dry_run": False,
    })

def get_pins(bp_path, graph, nid):
    bp_obj = unreal.load_asset(bp_path)
    node = GL.find_graph_node(bp_obj, graph, nid)
    if node:
        out = []
        for s in GL.describe_pins(node):
            parts = str(s).split(":")
            if len(parts) >= 2:
                out.append((parts[0], parts[1] == "in"))
        if out:
            return out
    return [(str(p.pin_name), bool(p.is_input)) for p in (B.get_node_pins(bp_path, graph, nid) or [])]

def pose_pin(bp_path, graph, nid, is_input):
    pins = [n for n, inp in get_pins(bp_path, graph, nid) if inp == is_input]
    return next((n for n in pins if "Pose" in n or n in ("Source", "Result", "ComponentPose")), pins[0] if pins else "")

ABP_NAME = "ABP_DistilledGASP"
ABP_PATH = f"{TARGET_ROOT}/{ABP_NAME}"
BP_CHAR_PATH = f"{TARGET_ROOT}/BP_DistilledGASP"

# Reuse & clear cleanly if already loaded, else purge zombie in-memory refs and create fresh ONLY under /Game/_AnimBuild/
abp = unreal.load_asset(ABP_PATH) if EA.does_asset_exist(ABP_PATH) else None
if abp:
    for _n in list(B.get_nodes_in_graph(ABP_PATH, "AnimGraph", 0, "", False) or []):
        if "AnimGraphNode_Root" not in str(_n.node_type):
            B.delete_node(ABP_PATH, "AnimGraph", str(_n.node_id))
    for _g in ("Update_MotionMatching", "Update_MotionMatching_PostSelection", "Update_Trajectory", "Update_EssentialValues", "EventGraph"):
        for _n in list(B.get_nodes_in_graph(ABP_PATH, _g, 0, "", False) or []):
            if "FunctionEntry" not in str(_n.node_type) and "Event" not in str(_n.node_type):
                B.delete_node(ABP_PATH, _g, str(_n.node_id))
else:
    _tr_pkg = unreal.find_object(None, "/Engine/Transient")
    for _z in (unreal.find_object(None, f"{ABP_PATH}.{ABP_NAME}"), unreal.find_package(ABP_PATH)):
        if _z:
            try:
                _z.rename(f"__zombie_{ABP_NAME}_{id(_z)}", _tr_pkg)
            except Exception:
                try:
                    _z.rename(f"__zombie_{ABP_NAME}_{id(_z)}")
                except Exception:
                    pass
    import gc as _gc
    _gc.collect()
    unreal.SystemLibrary.collect_garbage()
    abp_res = jcall(GC.create_blueprint_asset, {
        "package_path": TARGET_ROOT,
        "asset_name": ABP_NAME,
        "blueprint_type": "AnimBlueprint",
        "parent_class": "/Script/Engine.AnimInstance",
        "skeleton": SKEL_PKG,
        "target_path": ABP_PATH,
        "dry_run": False,
    })
    abp = unreal.find_object(None, f"{ABP_PATH}.{ABP_NAME}") or unreal.load_asset(ABP_PATH)
if not abp:
    raise RuntimeError(f"Failed loading or creating {ABP_PATH}")

# --- 1. Typed member variables (100% native types)
VARS = [
    {"name": "Trajectory", "type": "/Script/Engine.TransformTrajectory"},
    {"name": "TrajectoryData_Idle", "type": "/Script/PoseSearch.PoseSearchTrajectoryData"},
    {"name": "TrajectoryData_Moving", "type": "/Script/PoseSearch.PoseSearchTrajectoryData"},
    {"name": "CurrentTrajectoryData", "type": "/Script/PoseSearch.PoseSearchTrajectoryData"},
    {"name": "TrajectoryCollision", "type": "/Script/PoseSearch.PoseSearchTrajectory_WorldCollisionResults"},
    {"name": "PreviousDesiredControllerYaw", "type": "float", "default": "0.0"},
    {"name": "CharacterTransform", "type": "transform"},
    {"name": "RootTransform", "type": "transform"},
    {"name": "Velocity", "type": "vector"},
    {"name": "Velocity_LastFrame", "type": "vector"},
    {"name": "Acceleration", "type": "vector"},
    {"name": "LastNonZeroVelocity", "type": "vector"},
    {"name": "Trj_PastVelocity", "type": "vector"},
    {"name": "Trj_CurrentVelocity", "type": "vector"},
    {"name": "Trj_FutureVelocity", "type": "vector"},
    {"name": "DesiredFacing", "type": "quat"},
    {"name": "Speed2D", "type": "double", "default": "0.0"},
    {"name": "FutureSpeed2D", "type": "double", "default": "0.0"},
    {"name": "LocomotionSpeed", "type": "double", "default": "0.0"},
    {"name": "TargetSpeed", "type": "double", "default": "0.0"},
    {"name": "GaitIndex", "type": "double", "default": "1.0"},
    {"name": "LastGaitIndex", "type": "double", "default": "1.0"},
    {"name": "MMBlendTime", "type": "double", "default": "0.5"},
    {"name": "OffsetRootTranslationHalflife", "type": "double", "default": "0.3"},
    {"name": "bForceResetOffsetRoot", "type": "bool", "default": "true"},
    {"name": "FootPlacementTeleportTimer", "type": "double", "default": "0.22"},
    {"name": "bHasPrevActorPose", "type": "bool", "default": "false"},
    {"name": "PrevActorLoc", "type": "vector"},
    {"name": "PrevActorYaw", "type": "double", "default": "0.0"},
    {"name": "AimYawAO", "type": "double", "default": "0.0"},
    {"name": "AimPitchAO", "type": "double", "default": "0.0"},
    {"name": "AimOffsetAlpha", "type": "double", "default": "1.0"},
    {"name": "SearchCost", "type": "double", "default": "0.0"},
    {"name": "CachedDeltaTime", "type": "double", "default": "0.016667"},
    {"name": "bHasOwningActor", "type": "bool", "default": "false"},
    {"name": "bHasVelocity", "type": "bool", "default": "false"},
    {"name": "bIsMoving", "type": "bool", "default": "false"},
    {"name": "bWasMovingLastFrame", "type": "bool", "default": "false"},
    {"name": "bIsStarting", "type": "bool", "default": "false"},
    {"name": "bIsPivoting", "type": "bool", "default": "false"},
    {"name": "bWasPivotingLastFrame", "type": "bool", "default": "false"},
    {"name": "bIsInAir", "type": "bool", "default": "false"},
    {"name": "bWasInAirLastFrame", "type": "bool", "default": "false"},
    {"name": "bIsCrouching", "type": "bool", "default": "false"},
    {"name": "bWasCrouchingLastFrame", "type": "bool", "default": "false"},
    {"name": "bJustLandedLight", "type": "bool", "default": "false"},
    {"name": "bJustLandedHeavy", "type": "bool", "default": "false"},
    {"name": "bWasLandedLastFrame", "type": "bool", "default": "false"},
    {"name": "bIsSliding", "type": "bool", "default": "false"},
    {"name": "bWasSlidingLastFrame", "type": "bool", "default": "false"},
    {"name": "SlideElapsed", "type": "double", "default": "0.0"},
    {"name": "SlideRootTrans", "type": "vector"},
    {"name": "SlideSlopeRot", "type": "rotator"},
    {"name": "bSlideEntry", "type": "bool", "default": "false"},
    {"name": "bWasSlideEntryLastFrame", "type": "bool", "default": "false"},
    {"name": "bJustExitedSlide", "type": "bool", "default": "false"},
    {"name": "bWasExitedSlideLastFrame", "type": "bool", "default": "false"},
    {"name": "bDoingTraversal", "type": "bool", "default": "false"},
    {"name": "bHasValidMMResult", "type": "bool", "default": "false"},
    {"name": "MMValidAlpha", "type": "double", "default": "0.01"},
    {"name": "StopHoldTimer", "type": "double", "default": "0.0"},
    {"name": "StanceBlendTimer", "type": "double", "default": "0.0"},
    {"name": "bIsTurnInPlace", "type": "bool", "default": "false"},
    {"name": "bWasTurnInPlaceLastFrame", "type": "bool", "default": "false"},
    {"name": "bMMForceInterrupt", "type": "bool", "default": "false"},
    {"name": "bSteeringEnabled", "type": "bool", "default": "false"},
    {"name": "bEnableWarping", "type": "bool", "default": "true"},
    {"name": "AimRotSpine", "type": "rotator"},
    {"name": "AimRotNeck01", "type": "rotator"},
    {"name": "AimRotNeck02", "type": "rotator"},
    {"name": "AimRotHead", "type": "rotator"},
    {"name": "AimYaw", "type": "double", "default": "0.0"},
    {"name": "AimPitchAlpha", "type": "double", "default": "0.0"},
    {"name": "AimHeadAlpha", "type": "double", "default": "0.50"},
    {"name": "bIsAiming", "type": "bool", "default": "false"},
    {"name": "bWantsToStrafe", "type": "bool", "default": "true"},
    {"name": "StrideWarpingAlpha", "type": "double", "default": "0.0"},
    {"name": "FootPlacementAlpha", "type": "double", "default": "1.0"},
    {"name": "ValidDatabases", "type": "/Script/PoseSearch.PoseSearchDatabase", "container": "array"},
    {"name": "CurrentSelectedDatabase", "type": "/Script/PoseSearch.PoseSearchDatabase"},
    {"name": "CurrentSelectedAnim", "type": "/Script/Engine.AnimationAsset"},
    {"name": "CurrentDatabaseTags", "type": "name", "container": "array"},
    {"name": "DB_WalkStops", "type": "/Script/PoseSearch.PoseSearchDatabase"},
    {"name": "DB_RunStops", "type": "/Script/PoseSearch.PoseSearchDatabase"},
    {"name": "DB_SprintStops", "type": "/Script/PoseSearch.PoseSearchDatabase"},
    {"name": "DB_CrouchStops", "type": "/Script/PoseSearch.PoseSearchDatabase"},
    {"name": "DB_WalkStarts", "type": "/Script/PoseSearch.PoseSearchDatabase"},
    {"name": "DB_RunStarts", "type": "/Script/PoseSearch.PoseSearchDatabase"},
    {"name": "DB_SprintStarts", "type": "/Script/PoseSearch.PoseSearchDatabase"},
    {"name": "DB_CrouchStarts", "type": "/Script/PoseSearch.PoseSearchDatabase"},
    {"name": "OffsetRootTranslationMode", "type": "/Script/AnimationWarpingRuntime.EOffsetRootBoneMode"},
    {"name": "OffsetRootRotationMode", "type": "/Script/AnimationWarpingRuntime.EOffsetRootBoneMode"},
    {"name": "OrientationWarpingSpace", "type": "/Script/AnimationWarpingRuntime.EOrientationWarpingSpace", "default": "RootBoneTransform"},
    {"name": "OwnerCharacter", "type": "/Script/Engine.Character"},
    {"name": "ChooserTable_DB", "type": "/Script/Chooser.ChooserTable"},
]
jcall(GC.manage_blueprint_variables, {
    "blueprint": ABP_PATH,
    "target_path": ABP_PATH,
    "variables": VARS,
    "dry_run": False,
})
unreal.BlueprintEditorLibrary.compile_blueprint(abp)

# --- 2. Build CHT_PoseSearchDatabases (context class = ABP_DistilledGASP_C)
ctx_cls = abp.generated_class()
cht_folder = f"{TARGET_ROOT}/Choosers"
cht_db_name = "CHT_PoseSearchDatabases"
cht_db_path = f"{cht_folder}/{cht_db_name}"
cht = CH.create_chooser_table(cht_folder, cht_db_name, ctx_cls)
cols = [
    ("float", "Speed2D"),
    ("bool", "bIsMoving"),
    ("bool", "bIsStarting"),
    ("bool", "bIsPivoting"),
    ("bool", "bIsInAir"),
    ("bool", "bIsCrouching"),
    ("bool", "bJustLandedLight"),
    ("bool", "bJustLandedHeavy"),
    ("bool", "bIsSliding"),
    ("bool", "bJustExitedSlide"),
    ("float", "TargetSpeed"),
    ("float", "GaitIndex"),
    ("bool", "bIsTurnInPlace"),
    ("bool", "bSlideEntry"),
    ("float", "FutureSpeed2D"),
]
for ctype, prop in cols:
    (CH.add_float_range_column if ctype == "float" else CH.add_bool_column)(cht, prop)

db_map = {d["id"]: d["path"] for d in STAGE1["databases"]}
def add_db_row(gid, cells):
    if gid not in db_map:
        return False
    db_obj = unreal.load_asset(db_map[gid])
    if not db_obj:
        return False
    if len(cells) < len(cols):
        cells = list(cells) + ["any"] * (len(cols) - len(cells))
    return CH.add_chooser_row(cht, db_obj, cells) >= 0

# Measured Neutral_Stand bands: walk (20, 265), run (265, 525), sprint (525, *)
idle_band = "*,20"
walk_band = "20,265"
run_band = "265,525"
sprint_band = "525,*"
# [bIsInAir, bIsCrouching, bJustLandedLight, bJustLandedHeavy, bIsSliding, bJustExitedSlide, TargetSpeed]
ground_stand = ["false", "false", "false", "false", "false", "false", "*,*"]
ground_crouch = ["false", "true", "false", "false", "false", "false", "*,*"]

rows_added = 0
# Stand idle / TIP (disambiguated cleanly by bIsTurnInPlace!)
rows_added += int(add_db_row("Stand_Idles", [idle_band, "false", "any", "any"] + ground_stand + ["*,*", "false", "any", "*,20"]))
rows_added += int(add_db_row("Stand_TurnInPlace", [idle_band, "false", "any", "any"] + ground_stand + ["*,*", "true", "any", "*,20"]))
# Stand gaits (Starts participate across acceleration window below steady loop speed)
for g_idx, (gname, band, stop_band, acc_band) in enumerate([
    ("Walk", walk_band, "0.5,265", "*,265"),
    ("Run", run_band, run_band, "*,290"),
    ("Sprint", sprint_band, "525,*", "*,560"),
]):
    rows_added += int(add_db_row(f"Stand_{gname}_Stops", [stop_band, "false", "any", "any"] + ground_stand + ["*,*", "any", "any", "*,20"]))
    rows_added += int(add_db_row(f"Stand_{gname}_Loops", ["*,*", "true", "any", "any"] + ground_stand + [f"{g_idx},{g_idx}", "any"]))
    starts_starting = "any" if gname == "Sprint" else "true"
    rows_added += int(add_db_row(f"Stand_{gname}_Starts", [acc_band, "true", starts_starting, "any"] + ground_stand + [f"{g_idx},{g_idx}", "any"]))
    rows_added += int(add_db_row(f"Stand_{gname}_Pivots", ["*,*", "true", "any", "true"] + ground_stand + [f"{g_idx},{g_idx}", "any"]))
# Crouch
rows_added += int(add_db_row("Crouch_Idles", [idle_band, "false", "any", "any"] + ground_crouch + ["*,*", "false", "any", "*,20"]))
rows_added += int(add_db_row("Crouch_TurnInPlace", [idle_band, "false", "any", "any"] + ground_crouch + ["*,*", "true", "any", "*,20"]))
rows_added += int(add_db_row("Crouch_Walk_Stops", ["20,*", "false", "any", "any"] + ground_crouch + ["*,*", "any", "any", "*,20"]))
rows_added += int(add_db_row("Crouch_Walk_Loops", ["*,*", "true", "any", "any"] + ground_crouch + ["*,*", "any"]))
rows_added += int(add_db_row("Crouch_Walk_Starts", ["*,*", "true", "true", "any"] + ground_crouch + ["*,*", "any"]))
rows_added += int(add_db_row("Crouch_Walk_Pivots", ["*,*", "true", "any", "true"] + ground_crouch + ["*,*", "any"]))
# Air & Land
rows_added += int(add_db_row("Jumps", ["*,*", "any", "any", "any", "true", "any", "any", "any", "any", "any", "*,*", "*,*", "any"]))
rows_added += int(add_db_row("Jumps_Far", [sprint_band, "any", "any", "any", "true", "any", "any", "any", "any", "any", "*,*", "*,*", "any"]))
for wt, lc, hc in [("Light", "true", "false"), ("Heavy", "false", "true")]:
    rows_added += int(add_db_row(f"Stand_Idle_Lands_{wt}", [idle_band, "any", "any", "any", "false", "any", lc, hc, "false", "false", "*,*", "*,*", "any"]))
    for gname, band in [("Walk", walk_band), ("Run", run_band), ("Sprint", sprint_band)]:
        rows_added += int(add_db_row(f"Stand_{gname}_Lands_{wt}", [band, "any", "any", "any", "false", "any", lc, hc, "false", "false", "*,*", "*,*", "any"]))
# Slide (extension: entry Into -> loop Hold -> Exit)
if "Slide_Into" in db_map:
    rows_added += int(add_db_row("Slide_Into", ["*,*", "any", "any", "any", "false", "any", "false", "false", "true", "false", "*,*", "*,*", "any", "true"]))
slide_pose_db = "Slide_FootOut" if "Slide_FootOut" in db_map else ("Slide_KneesOut" if "Slide_KneesOut" in db_map else "")
if slide_pose_db:
    rows_added += int(add_db_row(slide_pose_db, ["*,*", "any", "any", "any", "false", "any", "false", "false", "true", "false", "*,*", "*,*", "any", "false" if "Slide_Into" in db_map else "any"]))
rows_added += int(add_db_row("Slide_Exit_Idle", ["*,*", "false", "any", "any", "false", "any", "false", "false", "false", "true", "*,*", "*,*", "any"]))
for gname, band in [("Walk", walk_band), ("Run", run_band), ("Sprint", sprint_band)]:
    rows_added += int(add_db_row(f"Slide_Exit_{gname}", ["*,*", "true", "any", "any", "false", "any", "false", "false", "false", "true", band, "*,*", "any"]))

cht_compile = [str(x) for x in CH.compile_chooser(cht)]
EA.save_asset(cht_db_path, only_if_is_dirty=False)

# --- 3. Initialize CDO trajectory & ChooserTable_DB defaults from recipe
cdo = unreal.get_default_object(abp.generated_class())
tr_cfg = RECIPE.get("trajectory_generation") or RECIPE.get("trajectory", {})
id_cfg = tr_cfg.get("idle_data", {})
mv_cfg = tr_cfg.get("moving_data", {})
td_idle = unreal.PoseSearchTrajectoryData()
td_idle.import_text(
    f'(RotateTowardsMovementSpeed={float(id_cfg.get("rotate_towards_movement_speed", 0.0))},'
    f'MaxControllerYawRate={float(id_cfg.get("max_controller_yaw_rate", 0.0))},'
    f'BendVelocityTowardsAcceleration={float(id_cfg.get("bend_velocity_towards_acceleration", 0.0))})'
)
td_mov = unreal.PoseSearchTrajectoryData()
td_mov.import_text(
    f'(RotateTowardsMovementSpeed={float(mv_cfg.get("rotate_towards_movement_speed", 10.0))},'
    f'MaxControllerYawRate={float(mv_cfg.get("max_controller_yaw_rate", 70.0))},'
    f'BendVelocityTowardsAcceleration={float(mv_cfg.get("bend_velocity_towards_acceleration", 0.0))})'
)
cdo.set_editor_property("TrajectoryData_Idle", td_idle)
cdo.set_editor_property("TrajectoryData_Moving", td_mov)
cdo.set_editor_property("CurrentTrajectoryData", td_idle)
cdo.set_editor_property("ChooserTable_DB", cht)
for _dbk, _dbv in [
    ("Stand_Walk_Stops", "DB_WalkStops"),
    ("Stand_Run_Stops", "DB_RunStops"),
    ("Stand_Sprint_Stops", "DB_SprintStops"),
    ("Crouch_Walk_Stops", "DB_CrouchStops"),
    ("Stand_Walk_Starts", "DB_WalkStarts"),
    ("Stand_Run_Starts", "DB_RunStarts"),
    ("Stand_Sprint_Starts", "DB_SprintStarts"),
    ("Crouch_Walk_Starts", "DB_CrouchStarts"),
]:
    if _dbk in db_map:
        _dbo = unreal.load_asset(db_map[_dbk])
        if _dbo:
            cdo.set_editor_property(_dbv, _dbo)

# --- 4. Author main AnimGraph (MotionMatching -> OffsetRootBone -> Slot -> RemapCurves -> L2C -> StrideWarping -> FootPlacement -> LegIK -> C2L -> PoseHistory -> OutputPose)
# Create nodes via AnimLocoGaspCoreLibrary so PostPlacedNewNode() initializes BoundGraph on MotionMatching!
def add_ag_node(graph, node_cls, nid, x, y):
    res = jcall(GC.create_anim_graph_node, {
        "blueprint": ABP_PATH,
        "graph": graph,
        "nodes": [{"class": node_cls, "id": nid, "x": x, "y": y}],
        "target_path": ABP_PATH,
        "dry_run": False,
    })
    # Find actual node name in graph via list_graph_nodes / find_graph_node
    return nid

def create_ag_and_name(graph, node_cls_short, x, y):
    before = {n.get_name() for n in GL.list_graph_nodes(abp)}
    res = jcall(GC.create_anim_graph_node, {
        "blueprint": ABP_PATH,
        "graph": graph,
        "nodes": [{"class": f"/Script/AnimGraph.{node_cls_short}" if node_cls_short in ("AnimGraphNode_LocalToComponentSpace", "AnimGraphNode_ComponentToLocalSpace", "AnimGraphNode_Slot") else node_cls_short, "x": x, "y": y}],
        "target_path": ABP_PATH,
        "dry_run": False,
    })
    after = [n for n in GL.list_graph_nodes(abp) if n.get_name() not in before]
    if not after:
        # fallback: BlueprintService spawner
        nid = B.create_node_by_key(ABP_PATH, graph, f"NODE {node_cls_short}", x, y)
        if not nid:
            raise RuntimeError(f"Could not create {node_cls_short} in {graph}")
        return nid
    return after[0].get_name()

def make_ag(graph, short_cls, x, y):
    # BlueprintService handles AnimGraphNode_* across plugin modules cleanly,
    # then PostPlacedNewNode is handled by GC.create_anim_graph_node for MotionMatching!
    for mod in ("PoseSearchEditor", "BlendStackEditor", "AnimationWarpingEditor", "AnimGraph"):
        cls_obj = unreal.find_object(None, f"/Script/{mod}.{short_cls}")
        if cls_obj:
            before = {n.get_path_name() for n in GL.list_graph_nodes(abp)}
            jcall(GC.create_anim_graph_node, {
                "blueprint": ABP_PATH,
                "graph": graph,
                "nodes": [{"class": f"/Script/{mod}.{short_cls}", "x": x, "y": y}],
                "target_path": ABP_PATH,
                "dry_run": False,
            })
            after = [n for n in GL.list_graph_nodes(abp) if n.get_path_name() not in before]
            if after:
                return after[0].get_name()
    nid = B.create_node_by_key(ABP_PATH, graph, f"NODE {short_cls}", x, y)
    if not nid:
        raise RuntimeError(f"Could not create {short_cls} in {graph}")
    return nid

mm_id = make_ag("AnimGraph", "AnimGraphNode_MotionMatching", -2400, 0)
_fb_idle_pkg = (STAGE1.get("aim_offset") or {}).get("stand", {}).get("base_seq") or next(
    (a["path"].split(".")[0] for a in MANIFEST if a.get("skeleton") == SKEL_OBJ and "stand_idle_loop" in a["path"].lower()),
    next((a["path"].split(".")[0] for a in MANIFEST if a.get("skeleton") == SKEL_OBJ and "idle" in a["path"].lower()), ""),
)
_fb_idle_seq = unreal.load_asset(_fb_idle_pkg) if _fb_idle_pkg else None
mm_fb_sp = make_ag("AnimGraph", "AnimGraphNode_SequencePlayer", -2400, -220)
_mm_fb_nd = GL.find_graph_node(abp, "AnimGraph", mm_fb_sp)
if _mm_fb_nd and _fb_idle_seq:
    _mm_fb_s = _mm_fb_nd.get_editor_property("node")
    _mm_fb_s.set_editor_property("sequence", _fb_idle_seq)
    _mm_fb_s.set_editor_property("loop_animation", True)
    _mm_fb_s.set_editor_property("play_rate", 1.0)
    _mm_fb_nd.set_editor_property("node", _mm_fb_s)
    GL.reconstruct_node(_mm_fb_nd)
mm_valid_bl = make_ag("AnimGraph", "AnimGraphNode_TwoWayBlend", -2180, -100)
_mv_nd = GL.find_graph_node(abp, "AnimGraph", mm_valid_bl)
if _mv_nd:
    GL.reconstruct_node(_mv_nd)
    GL.bind_pin_to_variable(_mv_nd, "Alpha", "MMValidAlpha")
must_connect(ABP_PATH, "AnimGraph", mm_fb_sp, pose_pin(ABP_PATH, "AnimGraph", mm_fb_sp, False), mm_valid_bl, "A")
must_connect(ABP_PATH, "AnimGraph", mm_id, pose_pin(ABP_PATH, "AnimGraph", mm_id, False), mm_valid_bl, "B")
ao_meta = STAGE1.get("aim_offset") or {}
use_real_ao = (PAIRING.get("morphology") == "biped" and "stand" in ao_meta and "crouch" in ao_meta)
ao_apply_id = None
if use_real_ao:
    def _mk_ao_branch(st_key, y_base):
        bs_nd_id = make_ag("AnimGraph", "AnimGraphNode_BlendSpacePlayer", -2380, y_base + 140)
        bs_nd = GL.find_graph_node(abp, "AnimGraph", bs_nd_id)
        bs_s = bs_nd.get_editor_property("node")
        bs_s.set_editor_property("blend_space", unreal.load_asset(ao_meta[st_key]["blend_space"]))
        bs_s.set_editor_property("loop", True)
        bs_nd.set_editor_property("node", bs_s)
        GL.reconstruct_node(bs_nd)
        GL.bind_pin_to_variable(bs_nd, "X", "AimYawAO")
        GL.bind_pin_to_variable(bs_nd, "Y", "AimPitchAO")
        sq_nd_id = make_ag("AnimGraph", "AnimGraphNode_SequencePlayer", -2380, y_base)
        sq_nd = GL.find_graph_node(abp, "AnimGraph", sq_nd_id)
        sq_s = sq_nd.get_editor_property("node")
        sq_s.set_editor_property("sequence", unreal.load_asset(ao_meta[st_key]["base_seq"]))
        sq_s.set_editor_property("loop_animation", True)
        sq_nd.set_editor_property("node", sq_s)
        GL.reconstruct_node(sq_nd)
        da_nd_id = make_ag("AnimGraph", "AnimGraphNode_MakeDynamicAdditive", -2160, y_base + 60)
        da_nd = GL.find_graph_node(abp, "AnimGraph", da_nd_id)
        da_s = da_nd.get_editor_property("node")
        da_s.set_editor_property("mesh_space_additive", True)
        da_nd.set_editor_property("node", da_s)
        GL.reconstruct_node(da_nd)
        must_connect(ABP_PATH, "AnimGraph", sq_nd_id, pose_pin(ABP_PATH, "AnimGraph", sq_nd_id, False), da_nd_id, "Base")
        must_connect(ABP_PATH, "AnimGraph", bs_nd_id, pose_pin(ABP_PATH, "AnimGraph", bs_nd_id, False), da_nd_id, "Additive")
        return da_nd_id

    _ao_s_id = _mk_ao_branch("stand", 260)
    _ao_c_id = _mk_ao_branch("crouch", 540)
    _ao_bl_id = str(AG.add_blend_by_bool(ABP_PATH, "AnimGraph", -1960.0, 380.0))
    _ao_bl_nd = GL.find_graph_node(abp, "AnimGraph", _ao_bl_id)
    _ao_bl_s = _ao_bl_nd.get_editor_property("node")
    _ao_bl_s.set_editor_property("blend_time", [0.18, 0.18])
    _ao_bl_nd.set_editor_property("node", _ao_bl_s)
    GL.reconstruct_node(_ao_bl_nd)
    GL.bind_pin_to_variable(_ao_bl_nd, "bActiveValue", "bIsCrouching")
    must_connect(ABP_PATH, "AnimGraph", _ao_c_id, pose_pin(ABP_PATH, "AnimGraph", _ao_c_id, False), _ao_bl_id, "BlendPose_0")
    must_connect(ABP_PATH, "AnimGraph", _ao_s_id, pose_pin(ABP_PATH, "AnimGraph", _ao_s_id, False), _ao_bl_id, "BlendPose_1")
    ao_save_id = make_ag("AnimGraph", "AnimGraphNode_SaveCachedPose", -2020, 0)
    GL.set_cached_pose_name(GL.find_graph_node(abp, "AnimGraph", ao_save_id), "LocomotionRawPose")
    must_connect(ABP_PATH, "AnimGraph", mm_valid_bl, pose_pin(ABP_PATH, "AnimGraph", mm_valid_bl, False), ao_save_id, "Pose")
    _ao_uc1 = str(AG.add_use_cached_pose(ABP_PATH, "AnimGraph", "LocomotionRawPose", -1920.0, 140.0))
    _ao_uc2 = str(AG.add_use_cached_pose(ABP_PATH, "AnimGraph", "LocomotionRawPose", -1760.0, -140.0))
    ao_apply_id = make_ag("AnimGraph", "AnimGraphNode_ApplyMeshSpaceAdditive", -1760, 80)
    _ao_ap_nd = GL.find_graph_node(abp, "AnimGraph", ao_apply_id)
    GL.reconstruct_node(_ao_ap_nd)
    GL.bind_pin_to_variable(_ao_ap_nd, "Alpha", "AimOffsetAlpha")
    must_connect(ABP_PATH, "AnimGraph", _ao_uc1, pose_pin(ABP_PATH, "AnimGraph", _ao_uc1, False), ao_apply_id, "Base")
    must_connect(ABP_PATH, "AnimGraph", _ao_bl_id, pose_pin(ABP_PATH, "AnimGraph", _ao_bl_id, False), ao_apply_id, "Additive")
    ao_lbb_id = make_ag("AnimGraph", "AnimGraphNode_LayeredBoneBlend", -1640, 0)
    _lbb_res = json.loads(SM.configure_layered_bone_blend_to_json(ABP_PATH, "AnimGraph", ao_lbb_id, json.dumps({
        "mesh_space_rotation_blend": True,
        "blend_root_motion": False,
        "layers": [{"layer_index": 0, "branch_filters": [{"bone_name": SPINE_BONES[0] if SPINE_BONES else BODY_BONE, "blend_depth": 0}]}],
    })))
    if not _lbb_res.get("ok"):
        raise RuntimeError(f"AO LayeredBoneBlend config failed: {_lbb_res}")
    B.set_node_pin_value(ABP_PATH, "AnimGraph", ao_lbb_id, "BlendWeights_0", "1.0")
    must_connect(ABP_PATH, "AnimGraph", _ao_uc2, pose_pin(ABP_PATH, "AnimGraph", _ao_uc2, False), ao_lbb_id, "BasePose")
    must_connect(ABP_PATH, "AnimGraph", ao_apply_id, pose_pin(ABP_PATH, "AnimGraph", ao_apply_id, False), ao_lbb_id, "BlendPoses_0")
    ao_apply_id = ao_lbb_id

orb_id = make_ag("AnimGraph", "AnimGraphNode_OffsetRootBone", -1850, 0)
slot_id = make_ag("AnimGraph", "AnimGraphNode_Slot", -1550, 0)
remap_id = make_ag("AnimGraph", "AnimGraphNode_RemapCurves", -1300, 0) if use_remap_curves else None
l2c_id = make_ag("AnimGraph", "AnimGraphNode_LocalToComponentSpace", -1050, 0)
sw_id = make_ag("AnimGraph", "AnimGraphNode_StrideWarping", -800, 0)
fp_id = make_ag("AnimGraph", "AnimGraphNode_FootPlacement", -500, 0)
ik_id = make_ag("AnimGraph", "AnimGraphNode_LegIK", -200, 0)
aim_sp_nodes, aim_n1_id, aim_n2_id, aim_hd_id = [], None, None, None
if not use_real_ao:
    _upper_spines = SPINE_BONES[-3:] if len(SPINE_BONES) >= 3 else (SPINE_BONES or [BODY_BONE])
    aim_sp_nodes = [(sb, make_ag("AnimGraph", "AnimGraphNode_ModifyBone", -120 + i * 50, 0)) for i, sb in enumerate(_upper_spines)]
    aim_n1_id = make_ag("AnimGraph", "AnimGraphNode_ModifyBone", 25, 0)
    aim_n2_id = make_ag("AnimGraph", "AnimGraphNode_ModifyBone", 100, 0)
    aim_hd_id = make_ag("AnimGraph", "AnimGraphNode_ModifyBone", 175, 0)
_arm_l = next((c["end"] for c in PROF["chains"] if c["role"] == "arm" and c.get("side") == "L"), None)
_arm_r = next((c["end"] for c in PROF["chains"] if c["role"] == "arm" and c.get("side") == "R"), None)
_sk_bnames = {b["name"] for b in SKEL_RAW["bones"]}
copy_ik_nodes = []
_cb_x = 210
for _src_b, _dst_b in ((_arm_r, "ik_hand_gun"), (_arm_r, "ik_hand_r"), (_arm_l, "ik_hand_l")):
    if _src_b and _dst_b in _sk_bnames and _src_b in _sk_bnames:
        copy_ik_nodes.append((_src_b, _dst_b, make_ag("AnimGraph", "AnimGraphNode_CopyBone", _cb_x, 0)))
        _cb_x += 90
c2l_id = make_ag("AnimGraph", "AnimGraphNode_ComponentToLocalSpace", max(280, _cb_x + 40), 0)
hist_id = make_ag("AnimGraph", "AnimGraphNode_PoseSearchHistoryCollector", max(520, _cb_x + 280), 0)

chain = (
    ([ao_apply_id] if ao_apply_id else [mm_valid_bl])
    + [slot_id]
    + ([remap_id] if remap_id else [])
    + [orb_id, l2c_id]
    + ([nid for _, nid in aim_sp_nodes] if not use_real_ao else [])
    + ([aim_n1_id, aim_n2_id, aim_hd_id] if not use_real_ao else [])
    + [sw_id, fp_id, ik_id]
    + [nid for _, _, nid in copy_ik_nodes]
    + [c2l_id, hist_id]
)
for a_id, b_id in zip(chain, chain[1:]):
    must_connect(ABP_PATH, "AnimGraph", a_id, pose_pin(ABP_PATH, "AnimGraph", a_id, False), b_id, pose_pin(ABP_PATH, "AnimGraph", b_id, True))
root_node_id = next(n.get_name() for n in GL.list_graph_nodes(abp) if n.get_class().get_name() == "AnimGraphNode_Root")
must_connect(ABP_PATH, "AnimGraph", hist_id, pose_pin(ABP_PATH, "AnimGraph", hist_id, False), root_node_id, pose_pin(ABP_PATH, "AnimGraph", root_node_id, True))

# --- 5. Configure MotionMatching + inner BlendStack Sample Graph!
mm_node = GL.find_graph_node(abp, "AnimGraph", mm_id)
default_idle_db = db_map.get("Stand_Idles") or next(iter(db_map.values()))
mm_struct = mm_node.get_editor_property("node")
mm_cfg = RECIPE["anim_graph_topology"]["motion_matching"]
_is_biped = (PAIRING.get("morphology") == "biped")
_mm_biped_ext = (
    "bResetOnBecomingRelevant=True,PoseReselectHistory=0.30,MaxActiveBlends=4,"
    "bStoreBlendedPose=True,NotifyRecencyTimeOut=0.20,"
    "MaxBlendInTimeToOverrideAnimation=0.03,PlayerDepthBlendInTimeMultiplier=1.10,"
) if _is_biped else ""
mm_struct.import_text(
    f'(Database="/Script/PoseSearch.PoseSearchDatabase\'{default_idle_db}.{default_idle_db.rsplit("/",1)[-1]}\'",'
    f'BlendTime=0.5,BlendOption={mm_cfg["blend_option"]},'
    f'bUseInertialBlend=False,{_mm_biped_ext}PlayRate=(Min={mm_cfg["play_rate_range"][0]},Max={mm_cfg["play_rate_range"][1]}))'
)
_default_db_obj = unreal.load_asset(default_idle_db)
if _default_db_obj:
    mm_struct.set_editor_property("database", _default_db_obj)
    if _is_biped:
        try:
            cdo.set_editor_property("CurrentSelectedDatabase", _default_db_obj)
        except Exception:
            pass
if _is_biped and _fb_idle_seq:
    try:
        cdo.set_editor_property("CurrentSelectedAnim", _fb_idle_seq)
    except Exception:
        pass
mm_node.set_editor_property("node", mm_struct)
# Also set Database pin default so it isn't empty on frame 0
jcall(GC.set_anim_node_properties, {
    "blueprint": ABP_PATH, "graph": "AnimGraph", "node_id": mm_id,
    "pin_defaults": {"Database": f"{default_idle_db}.{default_idle_db.rsplit('/',1)[-1]}"},
    "target_path": ABP_PATH, "dry_run": False,
})

# Author BoundGraph (BlendStackInput -> L2C -> OrientationWarping -> ResetRoot -> Steering x2 -> C2L -> Output)
bound_info = jcall(GC.get_node_bound_graph_info, {"blueprint": ABP_PATH, "graph": "AnimGraph", "node_id": mm_id})
bs_graph_path = bound_info.get("bound_graph_path") or bound_info["bound_graph_name"]
bs_graph = bound_info["bound_graph_name"]
import uuid as _uuid_bs
for _idx_stale in range(32):
    _cand_name = f"{ABP_PATH}.{ABP_NAME}:AnimGraph.AnimGraphNode_MotionMatching_{_idx_stale}.{bs_graph}"
    _cand_obj = unreal.find_object(None, _cand_name)
    if _cand_obj and _cand_name != bs_graph_path:
        _dead_nm = f"__dead_{_idx_stale}_{bs_graph}_{_uuid_bs.uuid4().hex[:8]}"
        try:
            _cand_obj.rename(_dead_nm)
        except Exception:
            pass
bs_nodes = jcall(GC.get_node_bound_graph_info, {"blueprint": ABP_PATH, "graph": "AnimGraph", "node_id": mm_id})["nodes"]
bs_input_id = next((n["id"] for n in bs_nodes if "BlendStackInput" in n["class"]), None)
bs_root_id = next((n["id"] for n in bs_nodes if "BlendStackResult" in n["class"] or n["class"].endswith(".AnimGraphNode_Root")), None)
if not bs_input_id or not bs_root_id:
    raise RuntimeError(f"BlendStack BoundGraph missing input/root: {bs_nodes}")
for _bn in list(B.get_nodes_in_graph(ABP_PATH, bs_graph, 0, "", False) or []):
    _bcls = str(_bn.node_type)
    _bnid = str(_bn.node_id)
    if "BlendStackInput" not in _bcls and "BlendStackResult" not in _bcls and _bcls != "AnimGraphNode_Root":
        B.delete_node(ABP_PATH, bs_graph, _bnid)
    else:
        for _bp in list(B.get_node_pins(ABP_PATH, bs_graph, _bnid) or []):
            B.disconnect_pin(ABP_PATH, bs_graph, _bnid, str(_bp.pin_name))

def _bs_with_guid(fn):
    _b = {str(n.node_id) for n in (B.get_nodes_in_graph(ABP_PATH, bs_graph, 0, "", False) or [])}
    _nid = fn()
    _a = [str(n.node_id) for n in (B.get_nodes_in_graph(ABP_PATH, bs_graph, 0, "", False) or []) if str(n.node_id) not in _b]
    return _nid, (_a[0] if _a else _nid)

bs_l2c = make_ag(bs_graph, "AnimGraphNode_LocalToComponentSpace", -900, 0)
bs_ow = make_ag(bs_graph, "AnimGraphNode_OrientationWarping", -650, 0)
bs_rr = make_ag(bs_graph, "AnimGraphNode_ResetRoot", -400, 0)
bs_st_mov = make_ag(bs_graph, "AnimGraphNode_Steering", -150, 0)
bs_st_tip, bs_st_tip_guid = _bs_with_guid(lambda: make_ag(bs_graph, "AnimGraphNode_Steering", 150, 0))
bs_c2l = make_ag(bs_graph, "AnimGraphNode_ComponentToLocalSpace", 450, 0)

bs_chain = [bs_input_id, bs_l2c, bs_ow, bs_rr, bs_st_mov, bs_st_tip, bs_c2l, bs_root_id]
for a_id, b_id in zip(bs_chain, bs_chain[1:]):
    must_connect(ABP_PATH, bs_graph, a_id, pose_pin(ABP_PATH, bs_graph, a_id, False), b_id, pose_pin(ABP_PATH, bs_graph, b_id, True))

# Configure BlendStack Sample nodes from recipe + geometric rig!
bs_cfg = RECIPE["anim_graph_topology"]["blend_stack_sample_graph"]
ow_cfg = bs_cfg["orientation_warping"]
ow_target_time = float(ow_cfg.get("target_time", 0.8))
bone_ref = lambda b: f'(BoneName="{b}")'
ow_node = GL.find_graph_node(abp, bs_graph, bs_ow)
ow_s = ow_node.get_editor_property("node")
ow_s.import_text(
    f'(Mode=Graph,SpineBones=({",".join(bone_ref(b) for b in WARP["spine"])}),'
    f'IKFootRootBone={bone_ref(WARP["ik_root"])},'
    f'IKFootBones=({",".join(bone_ref(f["ik"]) for f in WARP["feet"])}),'
    f'LocomotionAngleDeltaThreshold={ow_cfg["angle_delta_threshold"]},'
    f'RotationInterpSpeed={ow_cfg["rotation_interp_speed"]},'
    f'WarpingSpace={ow_cfg["warping_space"]},TargetTime={ow_target_time})'
)
ow_node.set_editor_property("node", ow_s)

stm_cfg = bs_cfg["steering_moving"]
stm_proc = float(stm_cfg.get("procedural_target_time", 0.2))
stm_anim = float(stm_cfg.get("animated_target_time", bs_cfg.get("animated_target_time", 2.0)))
stm_dis = float(stm_cfg.get("disable_steering_below_speed", stm_cfg.get("disable_below_speed", bs_cfg.get("disable_steering_below_speed", 10.0))))
stm_bo = str(stm_cfg.get("blend_option", bs_cfg.get("blend_option", "Linear")))
st1_node = GL.find_graph_node(abp, bs_graph, bs_st_mov)
st1_s = st1_node.get_editor_property("node")
st1_s.import_text(
    f'(ProceduralTargetTime={stm_proc},AnimatedTargetTime={stm_anim},DisableSteeringBelowSpeed={stm_dis},'
    f'AlphaInputType=Bool,bAlphaBoolEnabled=True,'
    f'AlphaBoolBlend=(BlendInTime={stm_cfg["blend_in_time"]},BlendOutTime={stm_cfg["blend_out_time"]},BlendOption={stm_bo}))'
)
st1_node.set_editor_property("node", st1_s)

stt_cfg = bs_cfg["steering_turn_in_place"]
stt_proc = float(stt_cfg.get("procedural_target_time", 1000000.0))
stt_anim = float(stt_cfg.get("animated_target_time", bs_cfg.get("animated_target_time", 2.0)))
stt_dis = float(stt_cfg.get("disable_steering_below_speed", stt_cfg.get("disable_below_speed", -1.0)))
stt_bo = str(stt_cfg.get("blend_option", bs_cfg.get("blend_option", "Linear")))
st2_node = GL.find_graph_node(abp, bs_graph, bs_st_tip)
st2_s = st2_node.get_editor_property("node")
st2_s.import_text(
    f'(ProceduralTargetTime={stt_proc},AnimatedTargetTime={stt_anim},DisableSteeringBelowSpeed={stt_dis},'
    f'AlphaInputType=Bool,bAlphaBoolEnabled=False,'
    f'AlphaBoolBlend=(BlendInTime={stt_cfg["blend_in_time"]},BlendOutTime={stt_cfg["blend_out_time"]},BlendOption={stt_bo}))'
)
st2_node.set_editor_property("node", st2_s)

def _show_bs_pins(nd, pin_names):
    if not nd:
        return
    props = list(nd.get_editor_property("show_pin_for_properties") or [])
    wanted = set(pin_names)
    changed_p = False
    for p in props:
        if str(p.get_editor_property("property_name")) in wanted:
            p.set_editor_property("show_pin", True)
            changed_p = True
    if changed_p:
        nd.set_editor_property("show_pin_for_properties", props)
    GL.reconstruct_node(nd)

_show_bs_pins(ow_node, ("Alpha", "CurrentAnimAsset", "CurrentAnimAssetTime", "WarpingSpace", "LocomotionDirection"))
_show_bs_pins(st1_node, ("TargetOrientation", "CurrentAnimAsset", "CurrentAnimAssetTime", "AnimatedTargetTime", "bAlphaBoolEnabled"))
_show_bs_pins(st2_node, ("TargetOrientation", "CurrentAnimAsset", "CurrentAnimAssetTime", "AnimatedTargetTime", "bAlphaBoolEnabled"))
jcall(GC.set_anim_node_properties, {
    "blueprint": ABP_PATH, "graph": bs_graph, "node_id": bs_ow,
    "pin_defaults": {"TargetTime": str(ow_target_time)}, "target_path": ABP_PATH, "dry_run": False,
})
jcall(GC.set_anim_node_properties, {
    "blueprint": ABP_PATH, "graph": bs_graph, "node_id": bs_st_mov,
    "pin_defaults": {"ProceduralTargetTime": str(stm_proc), "AnimatedTargetTime": str(stm_anim), "bAlphaBoolEnabled": "true"}, "target_path": ABP_PATH, "dry_run": False,
})
jcall(GC.set_anim_node_properties, {
    "blueprint": ABP_PATH, "graph": bs_graph, "node_id": bs_st_tip,
    "pin_defaults": {"ProceduralTargetTime": str(stt_proc), "AnimatedTargetTime": str(stt_anim), "bAlphaBoolEnabled": "false"}, "target_path": ABP_PATH, "dry_run": False,
})

# --- 6. Configure OffsetRootBone, Slot, RemapCurves, StrideWarping, FootPlacement, LegIK, PoseHistory!
orb_cfg = RECIPE["anim_graph_topology"]["offset_root_bone"]
orb_node = GL.find_graph_node(abp, "AnimGraph", orb_id)
orb_s = orb_node.get_editor_property("node")
_orb_hl = orb_cfg.get("translation_half_life_moving", 0.1)
_orb_err = orb_cfg.get("translation_radius_default", 15.0)
orb_s.import_text(
    f'(EvaluationMode=Graph,TranslationMode=Interpolate,RotationMode=Accumulate,'
    f'TranslationHalflife={_orb_hl},RotationHalfLife={orb_cfg["rotation_half_life"]},'
    f'MaxTranslationError={_orb_err},bOnGround=True)'
)
orb_node.set_editor_property("node", orb_s)
GL.reconstruct_node(orb_node)
orb_node.set_editor_property("tag", "OffsetRoot")

slot_node = GL.find_graph_node(abp, "AnimGraph", slot_id)
slot_s = slot_node.get_editor_property("node")
slot_s.import_text('(SlotName="DefaultSlot")')
slot_node.set_editor_property("node", slot_s)

if remap_id:
    rm_node = GL.find_graph_node(abp, "AnimGraph", remap_id)
    rm_s = rm_node.get_editor_property("node")
    cnames = sorted(set(contact_curves.values()))
    expr = "\\r\\n".join(f"{c}=(1-{c})*100" for c in cnames)
    cached = ",".join(f'"{c}"' for c in cnames)
    rm_s.import_text(f'(ExpressionList=(AssignmentExpressions="{expr}",CachedConstantNames=({cached})))')
    rm_node.set_editor_property("node", rm_s)

sw_cfg = RECIPE["anim_graph_topology"]["stride_warping"]
sw_node = GL.find_graph_node(abp, "AnimGraph", sw_id)
sw_s = sw_node.get_editor_property("node")
feet_sw = ",".join(f'(IKFootBone={bone_ref(f["ik"])},FKFootBone={bone_ref(f["fk"])},ThighBone={bone_ref(f["thigh"])})' for f in WARP["feet"])
sw_s.import_text(
    f'(Mode=Graph,PelvisBone={bone_ref(WARP["pelvis"])},IKFootRootBone={bone_ref(WARP["ik_root"])},'
    f'FootDefinitions=({feet_sw}),'
    f'StrideScaleModifier=(bClampResult=True,ClampMin={sw_cfg["clamp_min"]},ClampMax={sw_cfg["clamp_max"]},'
    f'bInterpResult=True,InterpSpeedIncreasing={sw_cfg["interp_speed_increasing"]},InterpSpeedDecreasing={sw_cfg["interp_speed_decreasing"]}))'
)
sw_node.set_editor_property("node", sw_s)

fp_cfg = RECIPE["anim_graph_topology"]["foot_placement"]
fp_node = GL.find_graph_node(abp, "AnimGraph", fp_id)
fp_s = fp_node.get_editor_property("node")
legs_fp = ",".join(
    f'(FKFootBone={bone_ref(f["fk"])},IKFootBone={bone_ref(f["ik"])},BallBone={bone_ref(f["ball"])},'
    f'NumBonesInLimb={f["limb_bones"]}' + (f',SpeedCurveName="{contact_curves[f["fk"]]}"' if use_contact_curves else "") + ')'
    for f in WARP["feet"]
)
ps_c = fp_cfg["plant_settings"]
is_c = fp_cfg["interpolation_settings"]
bs_c = fp_cfg["body_settings"]
tr_c = fp_cfg["trace_settings"]
_fp_spd_thr = 75.0 if _is_biped else 48.0
_fp_unp_r = 40.0 if _is_biped else 22.0
_fp_rep_r = 0.75 if _is_biped else 0.20
_fp_rep_a = 0.40 if _is_biped else 0.20
_fp_max_ext = 0.98
_fp_unal_spd = 100.0 if _is_biped else 200.0
_fp_unp_lstf = 250.0 if _is_biped else 200.0
_fp_unp_astf = 450.0 if _is_biped else 179.0
fp_s.import_text(
    f'(PlantSpeedMode={"Manual" if use_contact_curves else "Graph"},'
    f'IKFootRootBone={bone_ref(WARP["ik_root"])},PelvisBone={bone_ref(WARP["pelvis"])},'
    f'LegDefinitions=({legs_fp}),'
    f'PlantSettings=(SpeedThreshold={_fp_spd_thr},DistanceToGround={6.8 if _is_biped else 10.0},LockType=PivotAroundBall,'
    f'UnplantRadius={_fp_unp_r},ReplantRadiusRatio={_fp_rep_r},UnplantAngle=95.0,'
    f'ReplantAngleRatio={_fp_rep_a},MaxExtensionRatio={_fp_max_ext},MinExtensionRatio=0.20,'
    f'UnalignmentSpeedThreshold={_fp_unal_spd},AnkleTwistReduction=0.75,bAdjustHeelBeforePlanting=False),'
    f'InterpolationSettings=(UnplantLinearStiffness={_fp_unp_lstf},UnplantLinearDamping={is_c["unplant_linear_damping"]},'
    f'UnplantAngularStiffness={_fp_unp_astf},UnplantAngularDamping={is_c["unplant_angular_damping"]},'
    f'SeparationStiffness={is_c["separation_stiffness"]},SeparationDamping={is_c["separation_damping"]},'
    f'FloorLinearStiffness=1000.0,FloorLinearDamping={is_c["floor_linear_damping"]},'
    f'FloorAngularStiffness={is_c["floor_angular_stiffness"]},FloorAngularDamping={is_c["floor_angular_damping"]},'
    f'bEnableFloorInterpolation=True,bEnableSeparationInterpolation=True),'
    f'PelvisSettings=(MaxOffset={bs_c["max_offset"]},LinearStiffness=100.0,LinearDamping={bs_c["linear_damping"]},'
    f'HorizontalRebalancingWeight={bs_c["horizontal_rebalancing_weight"]},MaxOffsetHorizontal={bs_c["max_offset_horizontal"]},'
    f'HeelLiftRatio={bs_c["heel_lift_ratio"]},PelvisHeightMode={bs_c["height_mode"]},'
    f'ActorMovementCompensationMode={bs_c["actor_movement_compensation_mode"]},bEnableInterpolation=True,bDisablePelvisOffsetInAir=True),'
    f'TraceSettings=(StartOffset=-75.0,EndOffset=100.0,SweepRadius={tr_c["sweep_radius"]},MaxGroundPenetration={2.5 if _is_biped else 20.0}))'
)
fp_node.set_editor_property("node", fp_s)

ik_cfg = RECIPE["anim_graph_topology"]["leg_ik"]
ik_node = GL.find_graph_node(abp, "AnimGraph", ik_id)
ik_s = ik_node.get_editor_property("node")
legs_ik = ",".join(
    f'(IKFootBone={bone_ref(f["ik"])},FKFootBone={bone_ref(f["fk"])},NumBonesInLimb={f["limb_bones"]},'
    f'HingeRotationAxis={f["hinge"]},bEnableRotationLimit=True)'
    for f in WARP["feet"]
)
ik_s.import_text(
    f'(ReachPrecision={ik_cfg["reach_precision"]},MaxIterations={ik_cfg["max_iterations"]},'
    f'SoftPercentLength={ik_cfg["soft_percent_length"]},SoftAlpha={ik_cfg["soft_alpha"]},LegsDefinition=({legs_ik}))'
)
ik_node.set_editor_property("node", ik_s)
GL.reconstruct_node(ik_node)
GL.bind_pin_to_variable(ik_node, "Alpha", "FootPlacementAlpha")

upper_spine = SPINE_BONES[-1] if SPINE_BONES else BODY_BONE
_parent_map = {b["name"]: b.get("parent") for b in SKEL_RAW["bones"]}
_neck_2 = _parent_map.get(HEAD_BONE) or upper_spine
_neck_1 = _parent_map.get(_neck_2) or _neck_2
_aim_specs = [] if use_real_ao else ([(nid, sb, "AimRotSpine", "AimPitchAlpha") for sb, nid in aim_sp_nodes] + [
    (aim_n1_id, _neck_1, "AimRotNeck01", "AimHeadAlpha"),
    (aim_n2_id, _neck_2, "AimRotNeck02", "AimHeadAlpha"),
    (aim_hd_id, HEAD_BONE, "AimRotHead", "AimHeadAlpha"),
])
for _aid, _abone, _avar, _aalpha in _aim_specs:
    _and = GL.find_graph_node(abp, "AnimGraph", _aid)
    _as = _and.get_editor_property("node")
    _as.import_text(
        f'(BoneToModify={bone_ref(_abone)},RotationMode=BMM_Additive,RotationSpace=BCS_ComponentSpace,'
        f'TranslationMode=BMM_Ignore,ScaleMode=BMM_Ignore,Alpha=0.0)'
    )
    _and.set_editor_property("node", _as)
    GL.reconstruct_node(_and)
    GL.bind_pin_to_variable(_and, "Rotation", _avar)
    GL.bind_pin_to_variable(_and, "Alpha", _aalpha)

for _src_b, _dst_b, _cb_id in copy_ik_nodes:
    _cb_res = json.loads(SM.configure_skeletal_control_and_curve_nodes_to_json(
        ABP_PATH,
        "AnimGraph",
        json.dumps({
            "node_id": _cb_id,
            "properties": {
                "SourceBone": {"BoneName": _src_b},
                "TargetBone": {"BoneName": _dst_b},
                "bCopyTranslation": True,
                "bCopyRotation": True,
                "bCopyScale": False,
                "ControlSpace": "BCS_ComponentSpace",
                "Alpha": 1.0,
            },
            "pin_defaults": {
                "bCopyTranslation": "true",
                "bCopyRotation": "true",
                "bCopyScale": "false",
                "Alpha": "1.0",
            },
            "reconstruct": True,
        }),
    ))
    if not _cb_res.get("ok"):
        raise RuntimeError(f"CopyBone({_src_b}->{_dst_b}) config failed: {_cb_res}")

ph_cfg = RECIPE["anim_graph_topology"]["pose_history"]
hist_node = GL.find_graph_node(abp, "AnimGraph", hist_id)
hist_s = hist_node.get_editor_property("node")
_ph_bones = list(dict.fromkeys(LIMB_ENDS + LIMB_STARTS + ([_arm_l, _arm_r] if (_is_biped and _arm_l and _arm_r) else []) + [BODY_BONE]))
collected = ",".join(bone_ref(b) for b in _ph_bones)
_ph_cnt = 8 if _is_biped else ph_cfg["pose_count"]
_ph_int = 0.016 if _is_biped else ph_cfg["sampling_interval"]
_ph_curv = ',CollectedCurves=("Phase")' if _is_biped else ""
_ph_rst = ",bResetOnBecomingRelevant=True" if _is_biped else ""
hist_s.import_text(
    f'(bGenerateTrajectory=False,PoseCount={_ph_cnt},SamplingInterval={_ph_int},'
    f'CollectedBones=({collected}){_ph_curv},RootBoneRecoveryTime={ph_cfg["root_bone_recovery_time"]},'
    f'RootBoneTranslationRecoveryRatio={ph_cfg["root_bone_translation_recovery_ratio"]},'
    f'RootBoneRotationRecoveryRatio={ph_cfg["root_bone_rotation_recovery_ratio"]}{_ph_rst})'
)
hist_node.set_editor_property("node", hist_s)
hist_node.set_editor_property("tag", ph_cfg["tag"])

# --- 7. Real PropertyAccess bindings on AnimGraph + K2 variable getters inside BlendStack Sample Graph!
# (Epic's BlendStack expands its subgraph per blend slot, so variable getters avoid stale SparseClassData handler assertions!)
jcall(GC.bind_property_access_path, {"blueprint": ABP_PATH, "graph": "AnimGraph", "node_id": hist_id, "property_name": "TransformTrajectory", "property_path": "Trajectory", "target_path": ABP_PATH, "dry_run": False})
jcall(GC.bind_property_access_path, {"blueprint": ABP_PATH, "graph": "AnimGraph", "node_id": mm_id, "property_name": "BlendTime", "property_path": "MMBlendTime", "target_path": ABP_PATH, "dry_run": False})
jcall(GC.bind_property_access_path, {"blueprint": ABP_PATH, "graph": "AnimGraph", "node_id": orb_id, "property_name": "TranslationMode", "property_path": "OffsetRootTranslationMode", "target_path": ABP_PATH, "dry_run": False})
jcall(GC.bind_property_access_path, {"blueprint": ABP_PATH, "graph": "AnimGraph", "node_id": orb_id, "property_name": "RotationMode", "property_path": "OffsetRootRotationMode", "target_path": ABP_PATH, "dry_run": False})
jcall(GC.bind_property_access_path, {"blueprint": ABP_PATH, "graph": "AnimGraph", "node_id": orb_id, "property_name": "TranslationHalflife", "property_path": "OffsetRootTranslationHalflife", "target_path": ABP_PATH, "dry_run": False})
jcall(GC.bind_property_access_path, {"blueprint": ABP_PATH, "graph": "AnimGraph", "node_id": orb_id, "property_name": "bClampToTranslationVelocity", "property_path": "bIsMoving", "target_path": ABP_PATH, "dry_run": False})
jcall(GC.bind_property_access_path, {"blueprint": ABP_PATH, "graph": "AnimGraph", "node_id": orb_id, "property_name": "bResetEveryFrame", "property_path": "bForceResetOffsetRoot", "target_path": ABP_PATH, "dry_run": False})
jcall(GC.bind_property_access_path, {"blueprint": ABP_PATH, "graph": "AnimGraph", "node_id": sw_id, "property_name": "LocomotionSpeed", "property_path": "LocomotionSpeed", "target_path": ABP_PATH, "dry_run": False})
_bs_bindings = [
    (bs_graph, bs_ow, "LocomotionDirection", "LastNonZeroVelocity"),
    (bs_graph, bs_st_mov, "TargetOrientation", "DesiredFacing"),
    (bs_graph, bs_st_mov, "bAlphaBoolEnabled", "bSteeringEnabled"),
    (bs_graph, bs_st_tip, "TargetOrientation", "DesiredFacing"),
    ("AnimGraph", sw_id, "Alpha", "StrideWarpingAlpha"),
    ("AnimGraph", fp_id, "Alpha", "FootPlacementAlpha"),
]
if _is_biped:
    _bs_bindings.append((bs_graph, bs_ow, "WarpingSpace", "OrientationWarpingSpace"))
else:
    _bs_bindings.append((bs_graph, bs_st_tip, "bAlphaBoolEnabled", "bIsTurnInPlace"))
for gname, nid, pin, var in _bs_bindings:
    nd = GL.find_graph_node(abp, gname, nid)
    if nd:
        err = GL.bind_pin_to_variable(nd, pin, var)
        if err:
            print("WARN bind_pin_to_variable:", gname, nid, pin, var, err)

if _is_biped:
    jcall(GC.set_anim_node_tag, {
        "blueprint": ABP_PATH, "graph": bs_graph, "node_id": bs_input_id,
        "tag": "MMBlendStackInput", "target_path": ABP_PATH, "dry_run": False,
    })
    _bs_ref_cands = list(B.discover_nodes(ABP_PATH, "MMBlendStackInput", "", 40) or [])
    _bs_ref_info = next(
        (
            n for n in _bs_ref_cands
            if "AnimNodeReference" in str(getattr(n, "node_class", ""))
            or "MMBlendStackInput" in str(getattr(n, "spawner_key", ""))
            or "MMBlendStackInput" in str(getattr(n, "display_name", ""))
        ),
        None,
    )
    assert _bs_ref_info is not None, f"MMBlendStackInput AnimNodeReference not found: {[str(getattr(x, 'spawner_key', '')) for x in _bs_ref_cands]}"
    bs_ref_nd = B.create_node_by_key(ABP_PATH, bs_graph, str(_bs_ref_info.spawner_key), -900, 260)
    assert bs_ref_nd, f"Failed to spawn MMBlendStackInput AnimNodeReference: {getattr(_bs_ref_info, 'spawner_key', '')}"
    bs_ref_out = next((pn for pn, is_in in get_pins(ABP_PATH, bs_graph, bs_ref_nd) if not is_in), "Value")

    bs_anim_asset, bs_anim_asset_guid = _bs_with_guid(lambda: jcall(GC.add_k2_call_function_node, {
        "blueprint": ABP_PATH, "graph": bs_graph, "class_path": "/Script/BlendStack.BlendStackAnimNodeLibrary",
        "function_name": "GetCurrentBlendStackAnimAsset", "x": -680, "y": 220, "pin_defaults": {}, "target_path": ABP_PATH, "dry_run": False,
    })["id"])
    bs_anim_time = jcall(GC.add_k2_call_function_node, {
        "blueprint": ABP_PATH, "graph": bs_graph, "class_path": "/Script/BlendStack.BlendStackAnimNodeLibrary",
        "function_name": "GetCurrentBlendStackAnimAssetTime", "x": -680, "y": 340, "pin_defaults": {}, "target_path": ABP_PATH, "dry_run": False,
    })["id"]
    bs_cast_seq = B.create_node_by_key(ABP_PATH, bs_graph, "NODE K2Node_DynamicCast", -450, 220)
    assert bs_cast_seq, "Failed to spawn K2Node_DynamicCast in BlendStack BoundGraph"
    B.configure_node(ABP_PATH, bs_graph, bs_cast_seq, "TargetType", "/Script/Engine.AnimSequenceBase")
    B.refresh_node(ABP_PATH, bs_graph, bs_cast_seq)
    bs_cast_out = next((pn for pn, is_in in get_pins(ABP_PATH, bs_graph, bs_cast_seq) if not is_in and pn.startswith("As")), "")
    assert bs_cast_out, f"Pure Cast To AnimSequenceBase missing As* output pin: {get_pins(ABP_PATH, bs_graph, bs_cast_seq)}"

    bs_ow_curve, bs_ow_curve_guid = _bs_with_guid(lambda: jcall(GC.add_k2_call_function_node, {
        "blueprint": ABP_PATH, "graph": bs_graph, "class_path": "/Script/AnimationWarpingRuntime.AnimationWarpingLibrary",
        "function_name": "GetCurveValueFromAnimation", "x": -220, "y": 260,
        "pin_defaults": {"CurveName": "Enable_OrientationWarping"}, "target_path": ABP_PATH, "dry_run": False,
    })["id"])

    must_connect(ABP_PATH, bs_graph, bs_ref_nd, bs_ref_out, bs_anim_asset, "Node")
    must_connect(ABP_PATH, bs_graph, bs_ref_nd, bs_ref_out, bs_anim_time, "Node")
    assert B.connect_nodes(ABP_PATH, bs_graph, bs_anim_asset_guid, "ReturnValue", bs_cast_seq, "Object")
    assert B.connect_nodes(ABP_PATH, bs_graph, bs_cast_seq, bs_cast_out, bs_ow_curve_guid, "Animation")
    must_connect(ABP_PATH, bs_graph, bs_anim_time, "ReturnValue", bs_ow_curve, "Time")
    must_connect(ABP_PATH, bs_graph, bs_ow_curve, "OutValue", bs_ow, "Alpha")

    for _tgt_id in (bs_st_mov, bs_st_tip, bs_ow):
        try:
            must_connect(ABP_PATH, bs_graph, bs_anim_asset, "ReturnValue", _tgt_id, "CurrentAnimAsset")
        except Exception:
            must_connect(ABP_PATH, bs_graph, bs_cast_seq, bs_cast_out, _tgt_id, "CurrentAnimAsset")
        must_connect(ABP_PATH, bs_graph, bs_anim_time, "ReturnValue", _tgt_id, "CurrentAnimAssetTime")

    bs_db_tags, bs_db_tags_guid = _bs_with_guid(lambda: jcall(GC.add_k2_variable_node, {
        "blueprint": ABP_PATH, "graph": bs_graph, "variable": "CurrentDatabaseTags", "is_set": False,
        "x": -280, "y": 440, "pin_defaults": {}, "target_path": ABP_PATH, "dry_run": False,
    })["id"])
    bs_lit_tip, bs_lit_tip_guid = _bs_with_guid(lambda: jcall(GC.add_k2_call_function_node, {
        "blueprint": ABP_PATH, "graph": bs_graph, "class_path": "/Script/Engine.KismetSystemLibrary",
        "function_name": "MakeLiteralName", "x": -280, "y": 520, "pin_defaults": {"Value": "TurnInPlace"},
        "target_path": ABP_PATH, "dry_run": False,
    })["id"])
    bs_arr_tip = B.create_node_by_key(ABP_PATH, bs_graph, "FUNC KismetArrayLibrary::Array_Contains", -40, 460)
    assert bs_arr_tip, "Failed to spawn FUNC KismetArrayLibrary::Array_Contains in BlendStack BoundGraph"
    assert B.connect_nodes(ABP_PATH, bs_graph, bs_db_tags_guid, "CurrentDatabaseTags", bs_arr_tip, "TargetArray")
    assert B.connect_nodes(ABP_PATH, bs_graph, bs_lit_tip_guid, "ReturnValue", bs_arr_tip, "ItemToFind")
    assert B.connect_nodes(ABP_PATH, bs_graph, bs_arr_tip, "ReturnValue", bs_st_tip_guid, "bAlphaBoolEnabled")

# --- 8. Create REAL K2 Update_MotionMatching & Update_MotionMatching_PostSelection & Update_Trajectory & EventGraph!
def mk_func(fname, params=None):
    existing = [str(g) for g in (B.list_graphs(ABP_PATH) or [])]
    if fname not in existing:
        B.create_function_graph(ABP_PATH, fname)
        for p in (params or []):
            B.add_function_parameter(ABP_PATH, fname, p["name"], p["type"], p.get("direction", "input") == "output")

def add_call(graph, cls_path, fn_name, x, y, pin_defaults=None):
    res = jcall(GC.add_k2_call_function_node, {
        "blueprint": ABP_PATH, "graph": graph, "class_path": cls_path,
        "function_name": fn_name, "x": x, "y": y,
        "pin_defaults": pin_defaults or {}, "target_path": ABP_PATH, "dry_run": False,
    })
    return res["id"]

def add_var(graph, vname, is_set, x, y, pin_defaults=None):
    res = jcall(GC.add_k2_variable_node, {
        "blueprint": ABP_PATH, "graph": graph, "variable": vname, "is_set": is_set,
        "x": x, "y": y, "pin_defaults": pin_defaults or {}, "target_path": ABP_PATH, "dry_run": False,
    })
    return res["id"]

# Insert AnimGraphNode_Inertialization between PoseHistory and Output Pose for smooth MM/Slide transitions
_ag_nodes = B.get_nodes_in_graph(ABP_PATH, "AnimGraph", 0, "", False) or []
_root_guid = next((str(n.node_id) for n in _ag_nodes if "Root" in str(n.node_type)), None)
_hist_guid = next((str(n.node_id) for n in _ag_nodes if "PoseSearchHistoryCollector" in str(n.node_type)), None)
if _root_guid and _hist_guid and not any("Inertialization" in str(n.node_type) for n in _ag_nodes):
    inert_id = make_ag("AnimGraph", "AnimGraphNode_Inertialization", 2400, 0)
    B.disconnect_pin(ABP_PATH, "AnimGraph", _root_guid, "Result")
    jcall(GC.wire_anim_graph_pins, {
        "blueprint": ABP_PATH, "graph": "AnimGraph",
        "links": [
            {"source_id": _hist_guid, "source_pin": "Pose", "target_id": inert_id, "target_pin": "Source"},
            {"source_id": inert_id, "source_pin": "Pose", "target_id": _root_guid, "target_pin": "Result"},
        ],
        "target_path": ABP_PATH, "dry_run": False,
    })

# Compile once so generated skeleton class knows all vars
unreal.BlueprintEditorLibrary.compile_blueprint(abp)
# Insert ModifyBone(root, Additive ComponentSpace Translation=SlideRootTrans) directly before ComponentToLocal(c2l_id)
_ag_conns2 = B.get_connections(ABP_PATH, "AnimGraph") or []
_c2l_in = next((c for c in _ag_conns2 if "Component To Local" in str(c.target_node_title) and "Copy Bone" in str(c.source_node_title)), None)
if _c2l_in:
    _c2l_guid = str(_c2l_in.target_node_id)
    _mb_srt = make_ag("AnimGraph", "AnimGraphNode_ModifyBone", 2150, 120)
    _mb_srt_nd = GL.find_graph_node(abp, "AnimGraph", _mb_srt)
    _mb_s = _mb_srt_nd.get_editor_property("node")
    _mb_s.import_text('(BoneToModify=(BoneName="root"),TranslationMode=BMM_Additive,RotationMode=BMM_Additive,ScaleMode=BMM_Ignore,TranslationSpace=BCS_ComponentSpace,RotationSpace=BCS_ComponentSpace,AlphaInputType=Float,bAlphaBoolEnabled=True,Alpha=1.000000)')
    _mb_srt_nd.set_editor_property("node", _mb_s)
    GL.reconstruct_node(_mb_srt_nd)
    GL.bind_pin_to_variable(_mb_srt_nd, "Translation", "SlideRootTrans")
    GL.bind_pin_to_variable(_mb_srt_nd, "Rotation", "SlideSlopeRot")
    B.disconnect_pin(ABP_PATH, "AnimGraph", _c2l_guid, "ComponentPose")
    jcall(GC.wire_anim_graph_pins, {
        "blueprint": ABP_PATH, "graph": "AnimGraph",
        "links": [
            {"source_id": str(_c2l_in.source_node_id), "source_pin": str(_c2l_in.source_pin_name), "target_id": _mb_srt, "target_pin": "ComponentPose"},
            {"source_id": _mb_srt, "source_pin": "Pose", "target_id": _c2l_guid, "target_pin": "ComponentPose"},
        ],
        "target_path": ABP_PATH, "dry_run": False,
    })

# Update_MotionMatching(AnimUpdateContext Context, AnimNodeReference Node)
mk_func("Update_MotionMatching", [
    {"name": "Context", "type": "/Script/Engine.AnimUpdateContext"},
    {"name": "Node", "type": "/Script/Engine.AnimNodeReference"},
])
# Note: Bind to AnimGraphNode_MotionMatching UpdateFunction!
# Also create Update_MotionMatching_PostSelection(AnimUpdateContext Context, AnimNodeReference Node)
mk_func("Update_MotionMatching_PostSelection", [
    {"name": "Context", "type": "/Script/Engine.AnimUpdateContext"},
    {"name": "Node", "type": "/Script/Engine.AnimNodeReference"},
])
# Create Update_Trajectory() & Update_EssentialValues()
mk_func("Update_Trajectory")
mk_func("Update_EssentialValues")

# Helper to find entry node
def entry_id(graph):
    for n in B.get_nodes_in_graph(ABP_PATH, graph, 0, "", False):
        if "FunctionEntry" in n.node_type:
            return n.node_id
    return None

# Wire Update_MotionMatching: Entry -> EvaluateChooser(CHT_PoseSearchDatabases, Self) -> Set ValidDatabases -> SetDatabasesToSearch(ConvertToMotionMatchingNodePure(Node), ValidDatabases, InterruptOnDatabaseChange)
um_entry = entry_id("Update_MotionMatching")
um_self = B.create_node_by_key(ABP_PATH, "Update_MotionMatching", "NODE K2Node_Self", -200, 180)
um_eval = B.create_node_by_key(ABP_PATH, "Update_MotionMatching", "SPAWN K2Node_EvaluateChooser2|Evaluate Chooser", 0, 0)
um_eval_node = GL.find_graph_node(abp, "Update_MotionMatching", um_eval)
if um_eval_node:
    try:
        um_eval_node.set_editor_property("chooser", cht)
        GL.reconstruct_node(um_eval_node)
    except Exception:
        pass
um_set_dbs = add_var("Update_MotionMatching", "ValidDatabases", True, 350, 0)
um_conv = add_call("Update_MotionMatching", "/Script/PoseSearch.MotionMatchingAnimNodeLibrary", "ConvertToMotionMatchingNodePure", 280, 200)
um_set_search = add_call("Update_MotionMatching", "/Script/PoseSearch.MotionMatchingAnimNodeLibrary", "SetDatabasesToSearch", 650, 0, {"InterruptMode": "InterruptOnDatabaseChange"})
# Return pin summary so we can verify exact pin links!
diag = {
    "abp": ABP_PATH,
    "cht_db": cht_db_path,
    "cht_db_rows": rows_added,
    "cht_db_compile": cht_compile,
    "bound_graph": bs_graph,
    "use_contact_curves": use_contact_curves,
    "warp_rig": WARP,
    "um_eval_pins": get_pins(ABP_PATH, "Update_MotionMatching", um_eval),
    "um_conv_pins": get_pins(ABP_PATH, "Update_MotionMatching", um_conv),
    "um_set_search_pins": get_pins(ABP_PATH, "Update_MotionMatching", um_set_search),
    "mm_id": mm_id,
    "orb_id": orb_id,
    "hist_id": hist_id,
}
EA.save_asset(ABP_PATH, only_if_is_dirty=False)
print(json.dumps(diag))
