"""Stage 3 (In-Editor): Build 100% engine-native ABP_DistilledALSGASP main hybrid ABP.

True ALS-GASP hybrid architecture (AGENTS.md §2.3):
- Parent class: /Script/Engine.AnimInstance (zero private AnimBuildRuntime parents!)
- Zero AnimGraphNode_AnimBuildLayering nodes!
- GASP Motion Matching base (AnimGraphNode_MotionMatching with BlendStack Sample subgraph:
  BlendStackInput -> L2C -> OrientationWarping -> ResetRoot -> Steering x2 -> C2L)
  -> Slot('Transition') -> SaveCachedPose('LocomotionPose')
- Native UAnimLayerInterface linked layers:
  - AnimGraphNode_LinkedAnimLayer(ALI_OverlayBase.OverlayBase) -> Inertialization -> SaveCachedPose('OverlayBase')
  - AnimGraphNode_LinkedAnimLayer(ALI_OverlayPose.OverlayPose) -> Inertialization -> SaveCachedPose('OverlayPose')
- SM_BasePoses (neutral stand/crouch idle/move) -> SaveCachedPose('BasePose')
- 100% native ABP_LayerBlending (AnimGraphNode_LinkedAnimGraph) strictly isolating propulsion domain below spine_01!
- AimOffset spine ModifyBone chain strictly ABOVE @overlay.root (0.000 deg leg drift!)
- Slot('DefaultSlot') -> OffsetRootBone -> L2C -> StrideWarping -> FootPlacement -> LegIK
  -> AnimGraphNode_TwoBoneIK (secondary left-hand weapon grip in primary hand bone space!)
  -> C2L -> AnimGraphNode_PoseSearchHistoryCollector('PoseHistory') -> OutputPose!
"""

import json
import unreal

P = PARAMS
TARGET_ROOT = P["target_root"].rstrip("/")
if not TARGET_ROOT.startswith("/Game/_AnimBuild/"):
    raise RuntimeError(f"Refusing to write outside /Game/_AnimBuild/: {TARGET_ROOT}")

EA = unreal.EditorAssetLibrary
B = unreal.BlueprintService
GC = unreal.AnimLocoGaspCoreLibrary
GL = unreal.AnimBuildGraphLibrary
LL = unreal.AnimLocoLinkedLayerLibrary
CH = unreal.AnimBuildChooserLibrary
SM = unreal.AnimLocoALSStateMachineLibrary
AG = unreal.AnimGraphService

RECIPE = json.load(open(P["recipe_path"], encoding="utf-8"))
PAIRING = json.load(open(P["pairing_path"], encoding="utf-8"))
PROFILES = json.load(open(P["profiles_path"], encoding="utf-8"))["profiles"]
SKELETONS = json.load(open(P["skeletons_path"], encoding="utf-8"))["skeletons"]
MANIFEST = json.load(open(P["manifest_path"], encoding="utf-8"))["anims"]
STAGE1 = json.load(open(P["stage1_report_path"], encoding="utf-8"))
STAGE2 = json.load(open(P["stage2_report_path"], encoding="utf-8"))

SKEL_OBJ = PAIRING["skeleton"]
SKEL_PKG = SKEL_OBJ.split(".")[0]
PROF = next(p for p in PROFILES if p["path"] == SKEL_OBJ)
SKEL_RAW = next(s for s in SKELETONS if s["path"] == SKEL_OBJ)
SLOTS = PAIRING["semantic_slots"]

BODY_BONE = SLOTS["@propulsion.body"]
LIMB_ENDS = list(SLOTS.get("@propulsion.limb[*].end") or [])
LIMB_STARTS = list(SLOTS.get("@propulsion.limb[*].start") or [])
SPINE_BONES = next((list(c["bones"]) for c in PROF["chains"] if c["role"] == "spine"), [STAGE2["bones_derived"]["overlay_root"]])
UPPER_SPINE_BONES = SPINE_BONES[1:4] if len(SPINE_BONES) >= 4 else SPINE_BONES[1:] or SPINE_BONES
ARM_L_CHAIN = next((c for c in PROF["chains"] if c["role"] == "arm" and c.get("side") == "L"), None)
ARM_R_CHAIN = next((c for c in PROF["chains"] if c["role"] == "arm" and c.get("side") == "R"), None)
HAND_L = ARM_L_CHAIN["end"] if ARM_L_CHAIN else "hand_l"
HAND_R = ARM_R_CHAIN["end"] if ARM_R_CHAIN else "hand_r"

# Geometric elbow joint target in component space (derived from skeleton rest pose!)
POS_MAP = {b["name"]: b["pos"] for b in SKEL_RAW["bones"]}
elbow_l_pos = POS_MAP.get(ARM_L_CHAIN["bones"][1], [-30.0, -15.0, 125.0]) if (ARM_L_CHAIN and len(ARM_L_CHAIN["bones"]) >= 2) else [-30.0, -15.0, 125.0]
FWD = PROF.get("forward") or [0.0, 1.0, 0.0]
# Joint target sits outward & slightly back of the left elbow (matches Human_ALS 0.0 cm TwoBoneIK for bipeds)
if PAIRING.get("morphology") == "biped":
    JOINT_TARGET_L = [45.0, -25.0, 115.0]
else:
    JOINT_TARGET_L = [
        round(elbow_l_pos[0] - FWD[0] * 35.0, 2),
        round(elbow_l_pos[1] - FWD[1] * 35.0, 2),
        round(elbow_l_pos[2] - 10.0, 2),
    ]

# Geometric IK helper matching (same rule as Stage 1 GASP, zero literal bone names!)
def compute_warping_rig():
    rot = {b["name"]: b.get("rot") for b in SKEL_RAW["bones"]}
    parent = {b["name"]: b.get("parent") for b in SKEL_RAW["bones"]}
    helpers = {b for c in PROF["chains"] if c["role"] == "helper" for b in c["bones"]}
    feet, roots = [], set()
    for c in PROF["chains"]:
        if c["role"] != "leg":
            continue
        fk = c["end"]
        ik = min(helpers, key=lambda h: sum((POS_MAP[h][i] - POS_MAP[fk][i]) ** 2 for i in range(3)), default=None)
        if not ik or sum((POS_MAP[ik][i] - POS_MAP[fk][i]) ** 2 for i in range(3)) > 2.0:
            continue
        hinge = "Z"
        bones = c["bones"]
        if len(bones) >= 3 and rot.get(bones[-2]):
            a, b, e = POS_MAP[bones[0]], POS_MAP[bones[-2]], POS_MAP[bones[-1]]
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

# Check whether Stage 1 baked footspeed curves or pure AnimSequences carry FootSpeed / Contact curves
stage1_cc = STAGE1.get("contact_curves") or {}
all_curves = {c for a in MANIFEST if a.get("skeleton") == SKEL_OBJ for c in a.get("curves", [])}
contact_curves = {}
for f in WARP["feet"]:
    fk_l = f["fk"].lower()
    side_tok = "l" if fk_l.endswith(("_l", "l")) else "r"
    cname = stage1_cc.get(f["fk"]) or stage1_cc.get(fk_l) or next(
        (c for c in sorted(all_curves) if ("footspeed" in c.lower() or "contact" in c.lower()) and c.lower().endswith("_" + side_tok)),
        None,
    )
    if cname:
        contact_curves[f["fk"]] = cname
use_contact_curves = len(contact_curves) == len(WARP["feet"]) and len(WARP["feet"]) > 0

def jcall(fn, payload):
    raw = fn(json.dumps(payload, ensure_ascii=False))
    data = json.loads(raw)
    if not data.get("ok"):
        raise RuntimeError(f"Bridge call failed: {data}")
    return data

def make_ag(bp_path, graph, short_cls, x, y):
    bp_obj = unreal.load_asset(bp_path)
    before = {n.get_path_name() for n in (GL.list_graph_nodes(bp_obj) or [])}
    for mod in ("PoseSearchEditor", "BlendStackEditor", "AnimationWarpingEditor", "AnimGraph"):
        if unreal.find_object(None, f"/Script/{mod}.{short_cls}"):
            res = json.loads(GC.create_anim_graph_node(json.dumps({
                "blueprint": bp_path, "graph": graph,
                "nodes": [{"class": f"/Script/{mod}.{short_cls}", "x": x, "y": y}],
                "target_path": bp_path, "dry_run": False,
            })))
            if res.get("ok"):
                after = [n for n in (GL.list_graph_nodes(bp_obj) or []) if n.get_path_name() not in before]
                if after:
                    return after[0].get_name()
    nid = B.create_node_by_key(bp_path, graph, f"NODE {short_cls}", x, y)
    if not nid:
        raise RuntimeError(f"Failed creating {short_cls} in {bp_path}:{graph}")
    return nid

def wire_ag(src, sp, dst, dp, graph="AnimGraph"):
    jcall(GC.wire_anim_graph_pins, {
        "blueprint": ABP_PATH, "graph": graph,
        "links": [{"source_id": src, "source_pin": sp, "target_id": dst, "target_pin": dp}],
        "target_path": ABP_PATH, "dry_run": False,
    })

def wire_k2(graph, src, sp, dst, dp):
    if B.connect_nodes(ABP_PATH, graph, src, sp, dst, dp):
        return
    jcall(GC.spawn_and_wire_k2_nodes, {
        "blueprint": ABP_PATH, "graph": graph,
        "links": [{"source_id": src, "source_pin": sp, "target_id": dst, "target_pin": dp}],
        "target_path": ABP_PATH, "dry_run": False,
    })

def get_pins(graph, nid):
    nd = GL.find_graph_node(abp, graph, nid)
    if nd:
        out = []
        for s in GL.describe_pins(nd):
            parts = str(s).split(":")
            if len(parts) >= 2:
                out.append((parts[0], parts[1] == "in"))
        return out
    return []

def pose_pin(graph, nid, is_input):
    pins = [n for n, inp in get_pins(graph, nid) if inp == is_input]
    for tok in ("Pose", "Result", "Source", "ComponentPose"):
        hit = next((n for n in pins if tok in n), None)
        if hit:
            return hit
    return pins[0] if pins else ""

def add_save_cache(name, x, y, graph="AnimGraph"):
    nid = make_ag(ABP_PATH, graph, "AnimGraphNode_SaveCachedPose", x, y)
    nd = GL.find_graph_node(abp, graph, nid)
    GL.set_cached_pose_name(nd, name)
    return nid, nd

def add_use_cache(save_nd, x, y):
    nid = GL.add_use_cached_pose(save_nd, x, y)
    if not nid:
        raise RuntimeError(f"AddUseCachedPose failed")
    return nid

def call_fn(graph, cls_path, fn_name, x, y, pin_defaults=None):
    return jcall(GC.add_k2_call_function_node, {
        "blueprint": ABP_PATH, "graph": graph, "class_path": cls_path,
        "function_name": fn_name, "x": x, "y": y,
        "pin_defaults": pin_defaults or {}, "target_path": ABP_PATH, "dry_run": False,
    })["id"]

def vnode(graph, vname, is_set, x, y, pin_defaults=None, class_path=""):
    return jcall(GC.add_k2_variable_node, {
        "blueprint": ABP_PATH, "graph": graph, "variable": vname,
        "class_path": class_path, "is_set": is_set,
        "x": x, "y": y, "pin_defaults": pin_defaults or {}, "target_path": ABP_PATH, "dry_run": False,
    })["id"]

def spawn_key(graph, key, x, y):
    nid = B.create_node_by_key(ABP_PATH, graph, key, x, y)
    if not nid:
        raise RuntimeError(f"create_node_by_key failed: {graph} / {key}")
    return nid

def entry_id(graph):
    for n in B.get_nodes_in_graph(ABP_PATH, graph, 0, "", False):
        if "FunctionEntry" in str(n.node_type):
            return str(n.node_id)
    raise RuntimeError(f"No FunctionEntry in {graph}")

def clear_graph_non_entry(graph):
    for n in list(B.get_nodes_in_graph(ABP_PATH, graph, 0, "", False)):
        if "FunctionEntry" not in str(n.node_type) and "Event" not in str(n.node_type):
            B.delete_node(ABP_PATH, graph, str(n.node_id))

ABP_NAME = "ABP_DistilledALSGASP"
ABP_PATH = f"{TARGET_ROOT}/{ABP_NAME}"
BP_CHAR_PATH = f"{TARGET_ROOT}/BP_DistilledALSGASP"
ALI_BASE_PATH = STAGE2["interfaces"]["ALI_OverlayBase"]
ALI_POSE_PATH = STAGE2["interfaces"]["ALI_OverlayPose"]
LB_ABP_PATH = STAGE2["layer_blending"]["path"]
BASE_MM = RECIPE["base_locomotion_motion_matching"]

abp = unreal.load_asset(ABP_PATH) if EA.does_asset_exist(ABP_PATH) else None
if abp:
    _tr_pkg = unreal.find_object(None, "/Engine/Transient")
    for _idx_old, nd in enumerate(list(GL.list_graph_nodes(abp) or [])):
        if "StateMachine" in nd.get_class().get_name() or "SM_RagdollStates" in str(nd.get_name()):
            try:
                nd.get_outer().remove_node(nd)
                nd.rename(f"__old_sm_{_idx_old}_{id(nd)}", _tr_pkg)
            except Exception:
                try:
                    nd.rename(f"__old_sm_{_idx_old}_{id(nd)}")
                except Exception:
                    pass
    _stray_sm = unreal.find_object(None, f"{ABP_PATH}.{ABP_NAME}:AnimGraph.SM_RagdollStates")
    if _stray_sm:
        try:
            _stray_sm.rename(f"__old_stray_{id(_stray_sm)}", _tr_pkg)
        except Exception:
            pass
    for _gprop in ("function_graphs", "ubergraph_pages"):
        try:
            for _g in list(abp.get_editor_property(_gprop) or []):
                try:
                    _keep_sgs = []
                    for _sidx, _sg in enumerate(list(_g.get_editor_property("sub_graphs") or [])):
                        if "SM_RagdollStates" in str(_sg.get_name()):
                            try:
                                _sg.rename(f"__old_sg_{_sidx}_{id(_sg)}", _tr_pkg)
                            except Exception:
                                try:
                                    _sg.rename(f"__old_sg_{_sidx}_{id(_sg)}")
                                except Exception:
                                    pass
                        else:
                            _keep_sgs.append(_sg)
                    _g.set_editor_property("sub_graphs", _keep_sgs)
                except Exception:
                    pass
        except Exception:
            pass
    for n in list(B.get_nodes_in_graph(ABP_PATH, "AnimGraph", 0, "", False) or []):
        if "AnimGraphNode_Root" not in str(n.node_type):
            B.delete_node(ABP_PATH, "AnimGraph", str(n.node_id))
    for lg in ("OverlayBase", "OverlayPose", "SM_RagdollStates", "InRagdoll", "BlendOutPose"):
        for n in list(B.get_nodes_in_graph(ABP_PATH, lg, 0, "", False) or []):
            if "AnimGraphNode_Root" not in str(n.node_type) and "StateResult" not in str(n.node_type) and "AnimStateEntryNode" not in str(n.node_type):
                B.delete_node(ABP_PATH, lg, str(n.node_id))
    try:
        import gc as _gc
        _gc.collect()
        unreal.SystemLibrary.collect_garbage()
    except Exception:
        pass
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
    jcall(GC.create_blueprint_asset, {
        "package_path": TARGET_ROOT,
        "asset_name": ABP_NAME,
        "blueprint_type": "AnimBlueprint",
        "parent_class": "/Script/Engine.AnimInstance",
        "skeleton": SKEL_PKG,
        "target_path": ABP_PATH,
        "dry_run": False,
    })
    abp = unreal.find_object(None, f"{ABP_PATH}.{ABP_NAME}") or unreal.load_asset(ABP_PATH)
    # Implement ALI_OverlayBase & ALI_OverlayPose with clean pass-through defaults
    LL.implement_anim_layer_interface(ABP_PATH, ALI_BASE_PATH, "[]")
    LL.implement_anim_layer_interface(ABP_PATH, ALI_POSE_PATH, "[]")
    for lg in ("OverlayBase", "OverlayPose", "SM_RagdollStates", "InRagdoll", "BlendOutPose"):
        for n in list(B.get_nodes_in_graph(ABP_PATH, lg, 0, "", False) or []):
            if "AnimGraphNode_Root" not in str(n.node_type) and "StateResult" not in str(n.node_type) and "AnimStateEntryNode" not in str(n.node_type):
                B.delete_node(ABP_PATH, lg, str(n.node_id))

# --- 1. Typed member variables (GASP MotionMatching + Overlay + Aim + TwoBoneIK!)
VARS = [
    {"name": "Trajectory", "type": "/Script/Engine.TransformTrajectory"},
    {"name": "TrajectoryData_Idle", "type": "/Script/PoseSearch.PoseSearchTrajectoryData"},
    {"name": "TrajectoryData_Moving", "type": "/Script/PoseSearch.PoseSearchTrajectoryData"},
    {"name": "CurrentTrajectoryData", "type": "/Script/PoseSearch.PoseSearchTrajectoryData"},
    {"name": "TrajectoryCollision", "type": "/Script/PoseSearch.PoseSearchTrajectory_WorldCollisionResults"},
    {"name": "PreviousDesiredControllerYaw", "type": "float", "default": "0.0"},
    {"name": "CharacterTransform", "type": "transform"},
    {"name": "Velocity", "type": "vector"},
    {"name": "SlideRootTrans", "type": "vector"},
    {"name": "SlideSlopeRot", "type": "rotator"},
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
    {"name": "SearchCost", "type": "double", "default": "0.0"},
    {"name": "CachedDeltaTime", "type": "double", "default": "0.016667"},
    {"name": "bHasVelocity", "type": "bool", "default": "false"},
    {"name": "bIsMoving", "type": "bool", "default": "false"},
    {"name": "bWasMovingLastFrame", "type": "bool", "default": "false"},
    {"name": "bWasInAirLastFrame", "type": "bool", "default": "false"},
    {"name": "bWasCrouchingLastFrame", "type": "bool", "default": "false"},
    {"name": "bWasSlidingLastFrame", "type": "bool", "default": "false"},
    {"name": "bMMForceInterrupt", "type": "bool", "default": "false"},
    {"name": "bIsStarting", "type": "bool", "default": "false"},
    {"name": "bIsPivoting", "type": "bool", "default": "false"},
    {"name": "bIsInAir", "type": "bool", "default": "false"},
    {"name": "bIsCrouching", "type": "bool", "default": "false"},
    {"name": "bJustLandedLight", "type": "bool", "default": "false"},
    {"name": "bJustLandedHeavy", "type": "bool", "default": "false"},
    {"name": "bIsSliding", "type": "bool", "default": "false"},
    {"name": "SlideElapsed", "type": "double", "default": "0.0"},
    {"name": "bSlideEntry", "type": "bool", "default": "false"},
    {"name": "bJustExitedSlide", "type": "bool", "default": "false"},
    {"name": "bIsTurnInPlace", "type": "bool", "default": "false"},
    {"name": "bSteeringEnabled", "type": "bool", "default": "false"},
    {"name": "bDoingTraversal", "type": "bool", "default": "false"},
    {"name": "bHasValidMMResult", "type": "bool", "default": "false"},
    {"name": "MMValidAlpha", "type": "double", "default": "0.01"},
    {"name": "StopHoldTimer", "type": "double", "default": "0.0"},
    {"name": "StartHoldTimer", "type": "double", "default": "0.0"},
    {"name": "StanceBlendTimer", "type": "double", "default": "0.0"},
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
    # Hybrid Overlay + Aim + TwoBoneIK vars!
    {"name": "bIsAiming", "type": "bool", "default": "false"},
    {"name": "bIsReady", "type": "bool", "default": "false"},
    {"name": "bWantsToStrafe", "type": "bool", "default": "true"},
    {"name": "bIsRagdoll", "type": "bool", "default": "false"},
    {"name": "FlailRate", "type": "double", "default": "1.0"},
    {"name": "AimPitch", "type": "double", "default": "0.0"},
    {"name": "AimYaw", "type": "double", "default": "0.0"},
    {"name": "AimSweepValue", "type": "double", "default": "0.5"},
    {"name": "AimSpineRot", "type": "rotator"},
    {"name": "AimAlpha", "type": "double", "default": "0.0"},
    {"name": "AimNeck01Rot", "type": "rotator"},
    {"name": "AimNeck02Rot", "type": "rotator"},
    {"name": "AimHeadRot", "type": "rotator"},
    {"name": "AimHeadAlpha", "type": "double", "default": "0.0"},
    {"name": "StrideWarpingAlpha", "type": "double", "default": "0.0"},
    {"name": "FootPlacementAlpha", "type": "double", "default": "1.0"},
    {"name": "bUseHandIK_L", "type": "bool", "default": "false"},
    {"name": "HandIK_Left_Alpha", "type": "double", "default": "0.0"},
    {"name": "HandIK_Left_Offset", "type": "vector"},
    {"name": "JointTarget_L", "type": "vector"},
    {"name": "OverlayPoseIndex", "type": "int", "default": "0"},
]
jcall(GC.manage_blueprint_variables, {"blueprint": ABP_PATH, "target_path": ABP_PATH, "variables": VARS, "dry_run": False})
unreal.BlueprintEditorLibrary.compile_blueprint(abp)

# --- 2. Build CHT_PoseSearchDatabases (context class = ABP_DistilledALSGASP_C)
ctx_cls = abp.generated_class()
cht_folder = f"{TARGET_ROOT}/Choosers"
cht_db_name = "CHT_PoseSearchDatabases"
cht_db_path = f"{cht_folder}/{cht_db_name}"
cht = CH.create_chooser_table(cht_folder, cht_db_name, ctx_cls)
for ctype, prop in [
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
]:
    (CH.add_float_range_column if ctype == "float" else CH.add_bool_column)(cht, prop)

db_map = {d["id"]: d["path"] for d in STAGE1["databases"]}
def add_db_row(gid, cells):
    if gid not in db_map:
        return False
    db_obj = unreal.load_asset(db_map[gid])
    if not db_obj:
        return False
    if len(cells) < 15:
        cells = list(cells) + ["any"] * (15 - len(cells))
    return CH.add_chooser_row(cht, db_obj, cells) >= 0

idle_band, walk_band, run_band, sprint_band = "*,20", "20,265", "265,525", "525,*"
g_stand = ["false", "false", "false", "false", "false", "false", "*,*"]
g_crouch = ["false", "true", "false", "false", "false", "false", "*,*"]

rows_added = 0
rows_added += int(add_db_row("Stand_Idles", [idle_band, "false", "any", "any"] + g_stand + ["*,*", "false", "any", "*,20"]))
rows_added += int(add_db_row("Stand_TurnInPlace", [idle_band, "false", "any", "any"] + g_stand + ["*,*", "true", "any", "*,20"]))
for g_idx, (gname, band, stop_band, acc_band) in enumerate([("Walk", walk_band, "0.5,265", "*,265"), ("Run", run_band, run_band, "*,290"), ("Sprint", sprint_band, "525,*", "*,560")]):
    rows_added += int(add_db_row(f"Stand_{gname}_Stops", [stop_band, "false", "any", "any"] + g_stand + ["*,*", "any", "any", "*,20"]))
    rows_added += int(add_db_row(f"Stand_{gname}_Loops", ["*,*", "true", "any", "any"] + g_stand + [f"{g_idx},{g_idx}", "any"]))
    starts_starting = "any" if gname == "Sprint" else "true"
    rows_added += int(add_db_row(f"Stand_{gname}_Starts", [acc_band, starts_starting, "any", "any"] + g_stand + [f"{g_idx},{g_idx}", "any"]))
    rows_added += int(add_db_row(f"Stand_{gname}_Pivots", ["*,*", "true", "any", "true"] + g_stand + [f"{g_idx},{g_idx}", "any"]))
rows_added += int(add_db_row("Crouch_Idles", [idle_band, "false", "any", "any"] + g_crouch + ["*,*", "false", "any", "*,20"]))
rows_added += int(add_db_row("Crouch_TurnInPlace", [idle_band, "false", "any", "any"] + g_crouch + ["*,*", "true", "any", "*,20"]))
rows_added += int(add_db_row("Crouch_Walk_Stops", ["20,*", "false", "any", "any"] + g_crouch + ["*,*", "any", "any", "*,20"]))
rows_added += int(add_db_row("Crouch_Walk_Loops", ["*,*", "true", "any", "any"] + g_crouch + ["*,*", "any"]))
rows_added += int(add_db_row("Crouch_Walk_Starts", ["*,*", "true", "true", "any"] + g_crouch + ["*,*", "any"]))
rows_added += int(add_db_row("Crouch_Walk_Pivots", ["*,*", "true", "any", "true"] + g_crouch + ["*,*", "any"]))
rows_added += int(add_db_row("Jumps", ["*,*", "any", "any", "any", "true", "any", "any", "any", "any", "any", "*,*", "*,*", "any"]))
rows_added += int(add_db_row("Jumps_Far", [sprint_band, "any", "any", "any", "true", "any", "any", "any", "any", "any", "*,*", "*,*", "any"]))
for wt, lc, hc in [("Light", "true", "false"), ("Heavy", "false", "true")]:
    rows_added += int(add_db_row(f"Stand_Idle_Lands_{wt}", [idle_band, "any", "any", "any", "false", "any", lc, hc, "false", "false", "*,*", "*,*", "any"]))
    for gname, band in [("Walk", walk_band), ("Run", run_band), ("Sprint", sprint_band)]:
        rows_added += int(add_db_row(f"Stand_{gname}_Lands_{wt}", [band, "any", "any", "any", "false", "any", lc, hc, "false", "false", "*,*", "*,*", "any"]))
if "Slide_Into" in db_map:
    rows_added += int(add_db_row("Slide_Into", ["*,*", "any", "any", "any", "false", "any", "false", "false", "true", "false", "*,*", "*,*", "any", "true"]))
slide_pose_db = "Slide_FootOut" if "Slide_FootOut" in db_map else ("Slide_KneesOut" if "Slide_KneesOut" in db_map else "")
if slide_pose_db:
    rows_added += int(add_db_row(slide_pose_db, ["*,*", "any", "any", "any", "false", "any", "false", "false", "true", "false", "*,*", "*,*", "any", "false" if "Slide_Into" in db_map else "any"]))
rows_added += int(add_db_row("Slide_Exit_Idle", ["*,*", "false", "any", "any", "false", "any", "false", "false", "false", "true", "*,*", "*,*", "any"]))
for gname, band in [("Walk", walk_band), ("Run", run_band), ("Sprint", sprint_band)]:
    rows_added += int(add_db_row(f"Slide_Exit_{gname}", ["*,*", "true", "any", "any", "false", "any", "false", "false", "false", "true", band, "*,*", "any"]))

cht.set_editor_property("output_object_type", unreal.PoseSearchDatabase)
cht_compile = [str(x) for x in CH.compile_chooser(cht)]
EA.save_asset(cht_db_path, only_if_is_dirty=False)

# --- 3. CDO defaults from recipe
cdo = unreal.get_default_object(abp.generated_class())
tr_cfg = BASE_MM.get("trajectory_generation") or BASE_MM.get("trajectory", {})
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
cdo.set_editor_property("JointTarget_L", unreal.Vector(*JOINT_TARGET_L))
cdo.set_editor_property("MMValidAlpha", 0.01)
cdo.set_editor_property("bHasValidMMResult", False)
# Initialize default Rifle grip offset from pure pose calibration!
rifle_cal = (STAGE1.get("grip_calibration") or {}).get("Rifle_Aim") or {"loc": [10.0, 20.0, 0.0]}
cdo.set_editor_property("HandIK_Left_Offset", unreal.Vector(*rifle_cal["loc"]))

# --- 4. Author TRUE HYBRID AnimGraph!
# 4A. GASP Motion Matching Base -> Slot 'Transition' -> Fallback BlendListByBool(bHasValidMMResult) -> SaveCachedPose('LocomotionPose')
# (Guarantees zero T-pose frames on cold PIE spawn while PoseSearch DDC finishes async index build!)
mm_id = make_ag(ABP_PATH, "AnimGraph", "AnimGraphNode_MotionMatching", -3000, -400)
slot_tr_id = make_ag(ABP_PATH, "AnimGraph", "AnimGraphNode_Slot", -2450, -400)
_fb_idle_pkg = STAGE1.get("stand_idle_seq") or (STAGE1.get("base_pose_seqs") or {}).get("Pose_Neutral_Stand_Idle") or ""
_fb_idle_seq = unreal.load_asset(_fb_idle_pkg) if _fb_idle_pkg else None
mm_fb_sp = make_ag(ABP_PATH, "AnimGraph", "AnimGraphNode_SequencePlayer", -2450, -280)
_mm_fb_nd = GL.find_graph_node(abp, "AnimGraph", mm_fb_sp)
if _mm_fb_nd and _fb_idle_seq:
    _mm_fb_s = _mm_fb_nd.get_editor_property("node")
    _mm_fb_s.set_editor_property("sequence", _fb_idle_seq)
    _mm_fb_s.set_editor_property("loop_animation", True)
    _mm_fb_s.set_editor_property("play_rate", 1.0)
    _mm_fb_nd.set_editor_property("node", _mm_fb_s)
    GL.reconstruct_node(_mm_fb_nd)
mm_valid_bl = make_ag(ABP_PATH, "AnimGraph", "AnimGraphNode_TwoWayBlend", -2320, -400)
_mv_nd = GL.find_graph_node(abp, "AnimGraph", mm_valid_bl)
if _mv_nd:
    GL.reconstruct_node(_mv_nd)
    GL.bind_pin_to_variable(_mv_nd, "Alpha", "MMValidAlpha")
sv_loco_id, sv_loco = add_save_cache("LocomotionPose", -2120, -400)
wire_ag(mm_id, pose_pin("AnimGraph", mm_id, False), slot_tr_id, pose_pin("AnimGraph", slot_tr_id, True))
wire_ag(mm_fb_sp, pose_pin("AnimGraph", mm_fb_sp, False), mm_valid_bl, "A")
wire_ag(slot_tr_id, pose_pin("AnimGraph", slot_tr_id, False), mm_valid_bl, "B")
wire_ag(mm_valid_bl, pose_pin("AnimGraph", mm_valid_bl, False), sv_loco_id, "Pose")

# Configure MotionMatching + inner BlendStack Sample Graph!
mm_node = GL.find_graph_node(abp, "AnimGraph", mm_id)
default_idle_db = db_map.get("Stand_Idles") or next(iter(db_map.values()))
mm_cfg = BASE_MM["motion_matching"]
_is_biped = (PAIRING.get("morphology") == "biped")
_mm_biped_ext = (
    "bResetOnBecomingRelevant=True,PoseReselectHistory=0.30,MaxActiveBlends=4,"
    "bStoreBlendedPose=True,NotifyRecencyTimeOut=0.20,"
    "MaxBlendInTimeToOverrideAnimation=0.03,PlayerDepthBlendInTimeMultiplier=1.10,"
) if _is_biped else ""
mm_s = mm_node.get_editor_property("node")
mm_s.import_text(
    f'(Database="/Script/PoseSearch.PoseSearchDatabase\'{default_idle_db}.{default_idle_db.rsplit("/",1)[-1]}\'",'
    f'BlendTime=0.5,BlendOption={mm_cfg["blend_option"]},'
    f'bUseInertialBlend=False,{_mm_biped_ext}PlayRate=(Min={mm_cfg["play_rate_range"][0]},Max={mm_cfg["play_rate_range"][1]}))'
)
_default_db_obj = unreal.load_asset(default_idle_db)
if _default_db_obj:
    mm_s.set_editor_property("database", _default_db_obj)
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
mm_node.set_editor_property("node", mm_s)
jcall(GC.set_anim_node_properties, {
    "blueprint": ABP_PATH, "graph": "AnimGraph", "node_id": mm_id,
    "pin_defaults": {"Database": f"{default_idle_db}.{default_idle_db.rsplit('/',1)[-1]}"},
    "target_path": ABP_PATH, "dry_run": False,
})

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
bs_input_id = next(n["id"] for n in bs_nodes if "BlendStackInput" in n["class"])
bs_root_id = next(n["id"] for n in bs_nodes if "BlendStackResult" in n["class"] or n["class"].endswith(".AnimGraphNode_Root"))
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

bs_l2c = make_ag(ABP_PATH, bs_graph, "AnimGraphNode_LocalToComponentSpace", -900, 0)
bs_ow = make_ag(ABP_PATH, bs_graph, "AnimGraphNode_OrientationWarping", -650, 0)
bs_rr = make_ag(ABP_PATH, bs_graph, "AnimGraphNode_ResetRoot", -400, 0)
bs_st_mov = make_ag(ABP_PATH, bs_graph, "AnimGraphNode_Steering", -150, 0)
bs_st_tip, bs_st_tip_guid = _bs_with_guid(lambda: make_ag(ABP_PATH, bs_graph, "AnimGraphNode_Steering", 150, 0))
bs_c2l = make_ag(ABP_PATH, bs_graph, "AnimGraphNode_ComponentToLocalSpace", 450, 0)
bs_chain = [bs_input_id, bs_l2c, bs_ow, bs_rr, bs_st_mov, bs_st_tip, bs_c2l, bs_root_id]
for a_id, b_id in zip(bs_chain, bs_chain[1:]):
    wire_ag(a_id, pose_pin(bs_graph, a_id, False), b_id, pose_pin(bs_graph, b_id, True), graph=bs_graph)

bs_cfg = BASE_MM["blend_stack_sample_graph"]
ow_cfg = bs_cfg["orientation_warping"]
ow_target_time = float(ow_cfg.get("target_time", 0.8))
bone_ref = lambda b: f'(BoneName="{b}")'
ow_nd = GL.find_graph_node(abp, bs_graph, bs_ow)
ow_s = ow_nd.get_editor_property("node")
ow_s.import_text(
    f'(Mode=Graph,SpineBones=({",".join(bone_ref(b) for b in WARP["spine"])}),'
    f'IKFootRootBone={bone_ref(WARP["ik_root"])},'
    f'IKFootBones=({",".join(bone_ref(f["ik"]) for f in WARP["feet"])}),'
    f'LocomotionAngleDeltaThreshold={ow_cfg["angle_delta_threshold"]},'
    f'RotationInterpSpeed={ow_cfg["rotation_interp_speed"]},'
    f'WarpingSpace={ow_cfg["warping_space"]},TargetTime={ow_target_time})'
)
ow_nd.set_editor_property("node", ow_s)
stm_cfg = bs_cfg["steering_moving"]
stm_proc = float(stm_cfg.get("procedural_target_time", 0.2))
stm_anim = float(stm_cfg.get("animated_target_time", bs_cfg.get("animated_target_time", 2.0)))
stm_dis = float(stm_cfg.get("disable_steering_below_speed", stm_cfg.get("disable_below_speed", bs_cfg.get("disable_steering_below_speed", 10.0))))
stm_bo = str(stm_cfg.get("blend_option", bs_cfg.get("blend_option", "Linear")))
st1_nd = GL.find_graph_node(abp, bs_graph, bs_st_mov)
st1_s = st1_nd.get_editor_property("node")
st1_s.import_text(f'(ProceduralTargetTime={stm_proc},AnimatedTargetTime={stm_anim},DisableSteeringBelowSpeed={stm_dis},AlphaInputType=Bool,bAlphaBoolEnabled=True,AlphaBoolBlend=(BlendInTime={stm_cfg["blend_in_time"]},BlendOutTime={stm_cfg["blend_out_time"]},BlendOption={stm_bo}))')
st1_nd.set_editor_property("node", st1_s)
stt_cfg = bs_cfg["steering_turn_in_place"]
stt_proc = float(stt_cfg.get("procedural_target_time", 1000000.0))
stt_anim = float(stt_cfg.get("animated_target_time", bs_cfg.get("animated_target_time", 2.0)))
stt_dis = float(stt_cfg.get("disable_steering_below_speed", stt_cfg.get("disable_below_speed", -1.0)))
stt_bo = str(stt_cfg.get("blend_option", bs_cfg.get("blend_option", "Linear")))
st2_nd = GL.find_graph_node(abp, bs_graph, bs_st_tip)
st2_s = st2_nd.get_editor_property("node")
st2_s.import_text(f'(ProceduralTargetTime={stt_proc},AnimatedTargetTime={stt_anim},DisableSteeringBelowSpeed={stt_dis},AlphaInputType=Bool,bAlphaBoolEnabled=False,AlphaBoolBlend=(BlendInTime={stt_cfg["blend_in_time"]},BlendOutTime={stt_cfg["blend_out_time"]},BlendOption={stt_bo}))')
st2_nd.set_editor_property("node", st2_s)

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

_show_bs_pins(ow_nd, ("Alpha", "CurrentAnimAsset", "CurrentAnimAssetTime", "WarpingSpace", "LocomotionDirection"))
_show_bs_pins(st1_nd, ("TargetOrientation", "CurrentAnimAsset", "CurrentAnimAssetTime", "AnimatedTargetTime", "bAlphaBoolEnabled"))
_show_bs_pins(st2_nd, ("TargetOrientation", "CurrentAnimAsset", "CurrentAnimAssetTime", "AnimatedTargetTime", "bAlphaBoolEnabled"))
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

# 4B. Linked Anim Layer nodes (ALI_OverlayBase & ALI_OverlayPose) + Inertialization -> Saved caches!
ll_base = json.loads(LL.add_and_bind_linked_anim_node(ABP_PATH, "AnimGraph", "layer", ALI_BASE_PATH, "OverlayBase", "", "{}", False, "{}"))
if not ll_base.get("ok"):
    raise RuntimeError(f"LinkedAnimLayer OverlayBase failed: {ll_base}")
ll_base_id = ll_base["data"]["node"]
in_ob_id = make_ag(ABP_PATH, "AnimGraph", "AnimGraphNode_Inertialization", -2450, -140)
sv_ovb_id, sv_ovb = add_save_cache("OverlayBase", -2200, -140)
wire_ag(ll_base_id, pose_pin("AnimGraph", ll_base_id, False), in_ob_id, pose_pin("AnimGraph", in_ob_id, True))
wire_ag(in_ob_id, pose_pin("AnimGraph", in_ob_id, False), sv_ovb_id, "Pose")

ll_pose = json.loads(LL.add_and_bind_linked_anim_node(ABP_PATH, "AnimGraph", "layer", ALI_POSE_PATH, "OverlayPose", "", "{}", False, "{}"))
if not ll_pose.get("ok"):
    raise RuntimeError(f"LinkedAnimLayer OverlayPose failed: {ll_pose}")
ll_pose_id = ll_pose["data"]["node"]
in_op_id = make_ag(ABP_PATH, "AnimGraph", "AnimGraphNode_Inertialization", -2450, 40)
sv_ovp_id, sv_ovp = add_save_cache("OverlayPose", -2200, 40)
wire_ag(ll_pose_id, pose_pin("AnimGraph", ll_pose_id, False), in_op_id, pose_pin("AnimGraph", in_op_id, True))
wire_ag(in_op_id, pose_pin("AnimGraph", in_op_id, False), sv_ovp_id, "Pose")

# 4C. Neutral BasePose cache (Stance x MovementState SequenceEvaluators)
bps = STAGE1["base_pose_seqs"]
def add_seq_eval(anim_pkg, x, y):
    nid = make_ag(ABP_PATH, "AnimGraph", "AnimGraphNode_SequenceEvaluator", x, y)
    nd = GL.find_graph_node(abp, "AnimGraph", nid)
    ns = nd.get_editor_property("node")
    an = anim_pkg.rsplit("/", 1)[-1]
    ns.import_text(f'(Sequence="/Script/Engine.AnimSequence\'{anim_pkg}.{an}\'",ExplicitTime=0.0,bShouldLoop=True)')
    nd.set_editor_property("node", ns)
    GL.reconstruct_node(nd)
    return nid

bp_si = add_seq_eval(bps["Pose_Neutral_Stand_Idle"], -2900, 240)
bp_sm = add_seq_eval(bps["Pose_Neutral_Stand_Move"], -2900, 320)
bp_ci = add_seq_eval(bps["Pose_Neutral_Crouch_Idle"], -2900, 420)
bp_cm = add_seq_eval(bps["Pose_Neutral_Crouch_Move"], -2900, 500)
b_bs = make_ag(ABP_PATH, "AnimGraph", "AnimGraphNode_BlendListByBool", -2650, 280)
b_bc = make_ag(ABP_PATH, "AnimGraph", "AnimGraphNode_BlendListByBool", -2650, 460)
b_bst = make_ag(ABP_PATH, "AnimGraph", "AnimGraphNode_BlendListByBool", -2430, 370)
GL.bind_pin_to_variable(GL.find_graph_node(abp, "AnimGraph", b_bs), "bActiveValue", "bIsMoving")
GL.bind_pin_to_variable(GL.find_graph_node(abp, "AnimGraph", b_bc), "bActiveValue", "bIsMoving")
GL.bind_pin_to_variable(GL.find_graph_node(abp, "AnimGraph", b_bst), "bActiveValue", "bIsCrouching")
wire_ag(bp_sm, "Pose", b_bs, "BlendPose_0")
wire_ag(bp_si, "Pose", b_bs, "BlendPose_1")
wire_ag(bp_cm, "Pose", b_bc, "BlendPose_0")
wire_ag(bp_ci, "Pose", b_bc, "BlendPose_1")
wire_ag(b_bc, "Pose", b_bst, "BlendPose_0")
wire_ag(b_bs, "Pose", b_bst, "BlendPose_1")
sv_base_id, sv_base = add_save_cache("BasePose", -2200, 370)
wire_ag(b_bst, "Pose", sv_base_id, "Pose")

# 4D. 100% Native ABP_LayerBlending (LinkedAnimGraph sub-instance!)
lb_cls_path = f"{LB_ABP_PATH}.ABP_LayerBlending_C"
lag = json.loads(LL.add_and_bind_linked_anim_node(ABP_PATH, "AnimGraph", "graph", "", "", lb_cls_path, "{}", False, "{}"))
if not lag.get("ok"):
    raise RuntimeError(f"LinkedAnimGraph ABP_LayerBlending failed: {lag}")
lag_id = lag["data"]["node"]
wire_ag(add_use_cache(sv_loco, -1960, -240), "Pose", lag_id, "LocomotionInput")
wire_ag(add_use_cache(sv_ovp, -1960, -140), "Pose", lag_id, "OverlayPose")
wire_ag(add_use_cache(sv_ovb, -1960, -40), "Pose", lag_id, "OverlayBase")
wire_ag(add_use_cache(sv_base, -1960, 60), "Pose", lag_id, "BasePose")

# 4E. SM_RagdollStates (InRagdoll Flail <-> BlendOutPose Snapshot("RagdollPose")) -> RagdollBlend(bIsRagdoll) -> DefaultSlot (Traversal / GetUp) -> OffsetRootBone -> L2C -> Aim Spine ModifyBone (STRICTLY ABOVE spine_01!)
# -> StrideWarping -> FootPlacement -> LegIK -> TwoBoneIK (Left Hand Weapon Grip!) -> C2L -> PoseHistory -> Output!
rg_sm_res = json.loads(SM.create_state_machine_to_json(ABP_PATH, "SM_RagdollStates", -2100, 260, "AnimGraph"))
if not rg_sm_res.get("ok"):
    raise RuntimeError(f"SM_RagdollStates create failed: {rg_sm_res}")
_rg_sm_nd = GL.find_graph_node(abp, "AnimGraph", rg_sm_res["node_id"])
if _rg_sm_nd:
    _rg_sm_s = _rg_sm_nd.get_editor_property("node")
    _rg_sm_s.import_text("(bSkipFirstUpdateTransition=False)")
    _rg_sm_nd.set_editor_property("node", _rg_sm_s)
rg_sm_id = GL.find_graph_node(abp, "AnimGraph", rg_sm_res["node_id"]).get_name()
AG.add_state(ABP_PATH, "SM_RagdollStates", "InRagdoll", 0.0, 0.0)
AG.add_state(ABP_PATH, "SM_RagdollStates", "BlendOutPose", 300.0, 0.0)
AG.set_entry_state(ABP_PATH, "SM_RagdollStates", "InRagdoll")
for _rsrc, _rdst, _rrule, _rcd in (
    ("InRagdoll", "BlendOutPose", {"kind": "not", "child": {"type": "bool", "variable": "bIsRagdoll"}}, 0.0),
    ("BlendOutPose", "InRagdoll", {"type": "bool", "variable": "bIsRagdoll"}, 0.1),
):
    _rtr = json.loads(SM.add_state_transition_and_rule_to_json(ABP_PATH, "SM_RagdollStates", _rsrc, _rdst, json.dumps({"crossfade_duration": _rcd, "priority_order": 0, "rule": _rrule})))
    if not _rtr.get("ok"):
        raise RuntimeError(f"SM_RagdollStates transition failed: {_rtr}")

_flail_pkg = STAGE1.get("flail_seq") or ""
if not _flail_pkg:
    _flail_pkg = next((a["path"].split(".")[0] for a in MANIFEST if "jump_loop_fall" in a["path"].lower() or "idle" in a["path"].lower()), "")
_flail_seq = unreal.load_asset(_flail_pkg) if _flail_pkg else None
_rg_fl = make_ag(ABP_PATH, "InRagdoll", "AnimGraphNode_SequencePlayer", -260, 0)
_rg_fl_nd = GL.find_graph_node(abp, "InRagdoll", _rg_fl)
if _flail_seq:
    _rg_fl_s = _rg_fl_nd.get_editor_property("node")
    _rg_fl_s.set_editor_property("sequence", _flail_seq)
    _rg_fl_s.set_editor_property("loop_animation", True)
    _rg_fl_nd.set_editor_property("node", _rg_fl_s)
GL.reconstruct_node(_rg_fl_nd)
GL.bind_pin_to_variable(_rg_fl_nd, "PlayRate", "FlailRate")
_rg_in_res = next(nd.get_name() for nd in GL.list_graph_nodes(abp) if nd.get_outer() and nd.get_outer().get_name() == "InRagdoll" and "StateResult" in nd.get_class().get_name())
wire_ag(_rg_fl, pose_pin("InRagdoll", _rg_fl, False), _rg_in_res, "Result", graph="InRagdoll")

_rg_snap = make_ag(ABP_PATH, "BlendOutPose", "AnimGraphNode_PoseSnapshot", -260, 0)
_rg_snap_nd = GL.find_graph_node(abp, "BlendOutPose", _rg_snap)
_rg_snap_s = _rg_snap_nd.get_editor_property("node")
_rg_snap_s.set_editor_property("snapshot_name", unreal.Name("RagdollPose"))
_rg_snap_s.set_editor_property("mode", unreal.SnapshotSourceMode.NAMED_SNAPSHOT)
_rg_snap_nd.set_editor_property("node", _rg_snap_s)
for _nsn in (B.get_nodes_in_graph(ABP_PATH, "BlendOutPose", 0, "", False) or []):
    if "Pose Snapshot" in str(_nsn.node_title):
        B.set_node_pin_value(ABP_PATH, "BlendOutPose", str(_nsn.node_id), "SnapshotName", "RagdollPose")
_rg_out_res = next(nd.get_name() for nd in GL.list_graph_nodes(abp) if nd.get_outer() and nd.get_outer().get_name() == "BlendOutPose" and "StateResult" in nd.get_class().get_name())
wire_ag(_rg_snap, pose_pin("BlendOutPose", _rg_snap, False), _rg_out_res, "Result", graph="BlendOutPose")

rag_blend_id = str(AG.add_blend_by_bool(ABP_PATH, "AnimGraph", 2200.0, -120.0))
_rb_nd = GL.find_graph_node(abp, "AnimGraph", rag_blend_id)
_rb_s = _rb_nd.get_editor_property("node")
try:
    _rb_s.set_editor_property("blend_time", [0.10, 0.52])
    try:
        _rb_s.set_editor_property("blend_type", unreal.AlphaBlendOption.LINEAR)
    except Exception:
        pass
    _rb_nd.set_editor_property("node", _rb_s)
except Exception:
    pass
GL.reconstruct_node(_rb_nd)
B.set_node_pin_value(ABP_PATH, "AnimGraph", rag_blend_id, "BlendTime_0", "0.10")
B.set_node_pin_value(ABP_PATH, "AnimGraph", rag_blend_id, "BlendTime_1", "0.52")
GL.bind_pin_to_variable(_rb_nd, "bActiveValue", "bIsRagdoll")
wire_ag(rg_sm_id, pose_pin("AnimGraph", rg_sm_id, False), rag_blend_id, "BlendPose_0")

slot_def_id = make_ag(ABP_PATH, "AnimGraph", "AnimGraphNode_Slot", -1650, -120)
sv_preao_id, sv_preao = add_save_cache("PreAimOffset", -1440, -120)
orb_id = make_ag(ABP_PATH, "AnimGraph", "AnimGraphNode_OffsetRootBone", -280, -120)

# Real BS_Neutral_AO_Stand / BS_Neutral_AO_Crouch ApplyMeshSpaceAdditive + LayeredBoneBlend(OVERLAY_ROOT)
# (Replaces the 6 procedural ModifyBone nodes for GASPALS parity on S01/S02/AimOffset!)
_ao_meta = STAGE1.get("aim_offset") or {}
def _resolve_ao_bs(key_l, bs_name):
    if isinstance(_ao_meta, dict):
        for k, v in _ao_meta.items():
            if key_l in str(k).lower():
                if isinstance(v, dict) and (v.get("blend_space") or v.get("path")):
                    return str(v.get("blend_space") or v.get("path"))
                if isinstance(v, str) and v:
                    return v
    _ar_ao = unreal.AssetRegistryHelpers.get_asset_registry()
    for _ad in (_ar_ao.get_assets_by_path(TARGET_ROOT, recursive=True) or []):
        if str(_ad.asset_name) == bs_name:
            return str(_ad.package_name)
    return ""

_ao_stand_pkg = _resolve_ao_bs("stand", "BS_Neutral_AO_Stand")
_ao_crouch_pkg = _resolve_ao_bs("crouch", "BS_Neutral_AO_Crouch")
_ao_stand_obj = unreal.load_asset(_ao_stand_pkg) if _ao_stand_pkg else None
_ao_crouch_obj = unreal.load_asset(_ao_crouch_pkg) if _ao_crouch_pkg else None

def _bs_needs_dyn_add(bs_obj):
    if not bs_obj or isinstance(bs_obj, unreal.AimOffsetBlendSpace):
        return False
    try:
        for _smp in (bs_obj.get_editor_property("sample_data") or []):
            _anm = _smp.get_editor_property("animation")
            if _anm and getattr(_anm, "get_editor_property", None):
                if _anm.get_editor_property("additive_anim_type") == unreal.AdditiveAnimationType.AAT_NONE:
                    return True
    except Exception:
        pass
    return True

def _make_ao_bs_node(bs_pkg, bs_obj, x, y, bind_axes=True):
    nid = make_ag(ABP_PATH, "AnimGraph", "AnimGraphNode_BlendSpacePlayer", x, y)
    nd = GL.find_graph_node(abp, "AnimGraph", nid)
    ns = nd.get_editor_property("node")
    if bs_obj:
        ns.set_editor_property("blend_space", bs_obj)
    try:
        ns.set_editor_property("loop", True)
    except Exception:
        pass
    nd.set_editor_property("node", ns)
    GL.reconstruct_node(nd)
    if bind_axes:
        GL.bind_pin_to_variable(nd, "X", "AimYaw")
        GL.bind_pin_to_variable(nd, "Y", "AimPitch")
    else:
        for _pn, _pv in (("X", "0.0"), ("Y", "0.0")):
            try:
                B.set_pin_default_value(ABP_PATH, "AnimGraph", nid, _pn, _pv)
            except Exception:
                pass
    return nid

def _find_center_seq(bs_obj):
    if not bs_obj:
        return None
    best_seq, best_d = None, 1e9
    try:
        for _smp in (bs_obj.get_editor_property("sample_data") or []):
            _anm = _smp.get_editor_property("animation")
            if not _anm:
                continue
            _sv = _smp.get_editor_property("sample_value").to_tuple()
            _d = float(_sv[0]) ** 2 + float(_sv[1]) ** 2
            if _d < best_d:
                best_d = _d
                best_seq = _anm
    except Exception:
        pass
    return best_seq

def _make_ao_branch(bs_pkg, bs_obj, y):
    if not bs_obj:
        return None
    cur_nid = _make_ao_bs_node(bs_pkg, bs_obj, -1240, y, bind_axes=True)
    if not _bs_needs_dyn_add(bs_obj):
        return cur_nid
    center_seq = _find_center_seq(bs_obj)
    if center_seq:
        base_nid = make_ag(ABP_PATH, "AnimGraph", "AnimGraphNode_SequencePlayer", -1240, y + 90)
        bnd = GL.find_graph_node(abp, "AnimGraph", base_nid)
        bns = bnd.get_editor_property("node")
        bns.set_editor_property("sequence", center_seq)
        try:
            bns.set_editor_property("loop_animation", True)
        except Exception:
            pass
        bnd.set_editor_property("node", bns)
        GL.reconstruct_node(bnd)
    else:
        base_nid = _make_ao_bs_node(bs_pkg, bs_obj, -1240, y + 90, bind_axes=False)
    da_nid = make_ag(ABP_PATH, "AnimGraph", "AnimGraphNode_MakeDynamicAdditive", -1020, y + 30)
    da_nd = GL.find_graph_node(abp, "AnimGraph", da_nid)
    da_s = da_nd.get_editor_property("node")
    da_s.set_editor_property("mesh_space_additive", True)
    da_nd.set_editor_property("node", da_s)
    GL.reconstruct_node(da_nd)
    wire_ag(base_nid, pose_pin("AnimGraph", base_nid, False), da_nid, "Base")
    wire_ag(cur_nid, pose_pin("AnimGraph", cur_nid, False), da_nid, "Additive")
    return da_nid

_ao_stand_out = _make_ao_branch(_ao_stand_pkg, _ao_stand_obj, 80)
_ao_crouch_out = _make_ao_branch(_ao_crouch_pkg, _ao_crouch_obj, 280)
if _ao_stand_out and _ao_crouch_out:
    _ao_sel_id = make_ag(ABP_PATH, "AnimGraph", "AnimGraphNode_BlendListByBool", -820, 180)
    GL.bind_pin_to_variable(GL.find_graph_node(abp, "AnimGraph", _ao_sel_id), "bActiveValue", "bIsCrouching")
    wire_ag(_ao_crouch_out, pose_pin("AnimGraph", _ao_crouch_out, False), _ao_sel_id, "BlendPose_0")
    wire_ag(_ao_stand_out, pose_pin("AnimGraph", _ao_stand_out, False), _ao_sel_id, "BlendPose_1")
    _ao_add_src = _ao_sel_id
else:
    _ao_add_src = _ao_stand_out or _ao_crouch_out

if _ao_add_src:
    _ao_ap_id = make_ag(ABP_PATH, "AnimGraph", "AnimGraphNode_ApplyMeshSpaceAdditive", -620, -40)
    _ao_ap_nd = GL.find_graph_node(abp, "AnimGraph", _ao_ap_id)
    _ao_ap_s = _ao_ap_nd.get_editor_property("node")
    _ao_ap_s.import_text("(AlphaInputType=Float,Alpha=0.0)")
    _ao_ap_nd.set_editor_property("node", _ao_ap_s)
    GL.reconstruct_node(_ao_ap_nd)
    GL.bind_pin_to_variable(_ao_ap_nd, "Alpha", "AimAlpha")
    wire_ag(add_use_cache(sv_preao, -820, -140), "Pose", _ao_ap_id, "Base")
    wire_ag(_ao_add_src, pose_pin("AnimGraph", _ao_add_src, False), _ao_ap_id, "Additive")

    _ao_lbb_id = make_ag(ABP_PATH, "AnimGraph", "AnimGraphNode_LayeredBoneBlend", -400, -120)
    _ao_overlay_root = STAGE2["bones_derived"].get("overlay_root") or SPINE_BONES[0]
    _ao_lbb_res = json.loads(SM.configure_layered_bone_blend_to_json(ABP_PATH, "AnimGraph", _ao_lbb_id, json.dumps({
        "mesh_space_rotation_blend": True,
        "blend_root_motion": False,
        "curve_blend_option": "use_max_value",
        "layers": [{"layer_index": 0, "branch_filters": [{"bone_name": _ao_overlay_root, "blend_depth": 0}]}],
    })))
    if not _ao_lbb_res.get("ok"):
        raise RuntimeError(f"AO LayeredBoneBlend failed: {_ao_lbb_res}")
    _ao_lbb_nd = GL.find_graph_node(abp, "AnimGraph", _ao_lbb_id)
    _ao_lbb_s = _ao_lbb_nd.get_editor_property("node")
    _ao_lbb_s.set_editor_property("blend_weights", [1.0])
    _ao_lbb_nd.set_editor_property("node", _ao_lbb_s)
    GL.reconstruct_node(_ao_lbb_nd)
    wire_ag(add_use_cache(sv_preao, -620, -180), "Pose", _ao_lbb_id, "BasePose")
    wire_ag(_ao_ap_id, pose_pin("AnimGraph", _ao_ap_id, False), _ao_lbb_id, "BlendPoses_0")
    _pre_orb_id = _ao_lbb_id
else:
    _pre_orb_id = add_use_cache(sv_preao, -820, -120)

ax = -160
l2c_id = make_ag(ABP_PATH, "AnimGraph", "AnimGraphNode_LocalToComponentSpace", ax, -120)
ax += 240

sw_id = make_ag(ABP_PATH, "AnimGraph", "AnimGraphNode_StrideWarping", ax, -120)
fp_id = make_ag(ABP_PATH, "AnimGraph", "AnimGraphNode_FootPlacement", ax + 240, -120)
ik_id = make_ag(ABP_PATH, "AnimGraph", "AnimGraphNode_LegIK", ax + 480, -120)
tbik_id = make_ag(ABP_PATH, "AnimGraph", "AnimGraphNode_TwoBoneIK", ax + 720, -120)
_sk_bnames = {b["name"] for b in SKEL_RAW["bones"]}
copy_ik_nodes = []
_cb_x = ax + 900
for _src_b, _dst_b in ((HAND_R, "ik_hand_gun"), (HAND_R, "ik_hand_r"), (HAND_L, "ik_hand_l")):
    if _dst_b in _sk_bnames and _src_b in _sk_bnames:
        _cb_id = make_ag(ABP_PATH, "AnimGraph", "AnimGraphNode_CopyBone", _cb_x, -120)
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
        copy_ik_nodes.append(_cb_id)
        _cb_x += 180
c2l_id = make_ag(ABP_PATH, "AnimGraph", "AnimGraphNode_ComponentToLocalSpace", max(ax + 960, _cb_x), -120)
hist_id = make_ag(ABP_PATH, "AnimGraph", "AnimGraphNode_PoseSearchHistoryCollector", max(ax + 960, _cb_x) + 240, -120)
root_id = next(n.get_name() for n in GL.list_graph_nodes(abp) if n.get_class().get_name() == "AnimGraphNode_Root")

wire_ag(lag_id, pose_pin("AnimGraph", lag_id, False), slot_def_id, pose_pin("AnimGraph", slot_def_id, True))
wire_ag(slot_def_id, pose_pin("AnimGraph", slot_def_id, False), sv_preao_id, "Pose")
main_chain = [_pre_orb_id, orb_id, l2c_id, sw_id, fp_id, ik_id, tbik_id] + copy_ik_nodes + [c2l_id, hist_id]
for a_id, b_id in zip(main_chain, main_chain[1:]):
    wire_ag(a_id, pose_pin("AnimGraph", a_id, False), b_id, pose_pin("AnimGraph", b_id, True))
wire_ag(hist_id, pose_pin("AnimGraph", hist_id, False), rag_blend_id, "BlendPose_1")
wire_ag(rag_blend_id, pose_pin("AnimGraph", rag_blend_id, False), root_id, pose_pin("AnimGraph", root_id, True))

# Configure nodes from recipe + geometric rig!
slot_def_nd = GL.find_graph_node(abp, "AnimGraph", slot_def_id)
sd_s = slot_def_nd.get_editor_property("node")
sd_s.import_text('(SlotName="DefaultSlot")')
slot_def_nd.set_editor_property("node", sd_s)

slot_tr_nd = GL.find_graph_node(abp, "AnimGraph", slot_tr_id)
st_s = slot_tr_nd.get_editor_property("node")
st_s.import_text('(SlotName="Transition")')
slot_tr_nd.set_editor_property("node", st_s)

orb_cfg = BASE_MM["warping_and_ik"]["offset_root_bone"]
orb_nd = GL.find_graph_node(abp, "AnimGraph", orb_id)
orb_s = orb_nd.get_editor_property("node")
_orb_hl = orb_cfg.get("translation_half_life_moving", 0.1)
_orb_err = orb_cfg.get("translation_radius_default", 15.0)
orb_s.import_text(
    f'(EvaluationMode=Graph,TranslationMode=Interpolate,RotationMode=Accumulate,'
    f'TranslationHalflife={_orb_hl},'
    f'RotationHalfLife={orb_cfg["rotation_half_life"]},'
    f'MaxTranslationError={_orb_err},bOnGround=True)'
)
orb_nd.set_editor_property("node", orb_s)
orb_nd.set_editor_property("tag", "OffsetRoot")
GL.reconstruct_node(orb_nd)

sw_cfg = BASE_MM["warping_and_ik"]["stride_warping"]
sw_nd = GL.find_graph_node(abp, "AnimGraph", sw_id)
sw_s = sw_nd.get_editor_property("node")
feet_sw = ",".join(f'(IKFootBone={bone_ref(f["ik"])},FKFootBone={bone_ref(f["fk"])},ThighBone={bone_ref(f["thigh"])})' for f in WARP["feet"])
sw_s.import_text(
    f'(Mode=Graph,PelvisBone={bone_ref(WARP["pelvis"])},IKFootRootBone={bone_ref(WARP["ik_root"])},'
    f'FootDefinitions=({feet_sw}),StrideScaleModifier=(bClampResult=True,ClampMin={sw_cfg["clamp_min"]},ClampMax={sw_cfg["clamp_max"]},'
    f'bInterpResult=True,InterpSpeedIncreasing={sw_cfg["interp_speed_increasing"]},InterpSpeedDecreasing={sw_cfg["interp_speed_decreasing"]}))'
)
sw_nd.set_editor_property("node", sw_s)

fp_cfg = BASE_MM["warping_and_ik"]["foot_placement"]
fp_nd = GL.find_graph_node(abp, "AnimGraph", fp_id)
fp_s = fp_nd.get_editor_property("node")
legs_fp = ",".join(
    f'(FKFootBone={bone_ref(f["fk"])},IKFootBone={bone_ref(f["ik"])},BallBone={bone_ref(f["ball"])},NumBonesInLimb={f["limb_bones"]}'
    + (f',SpeedCurveName="{contact_curves[f["fk"]]}"' if use_contact_curves else "") + ')'
    for f in WARP["feet"]
)
_fp_spd_thr = 75.0 if _is_biped else 48.0
_fp_unp_r = 40.0 if _is_biped else 22.0
_fp_rep_r = 0.75 if _is_biped else 0.25
_fp_rep_a = 0.40 if _is_biped else 0.20
_fp_max_ext = 0.98
_fp_unal_spd = 100.0 if _is_biped else 200.0
_fp_unp_lstf = 250.0 if _is_biped else 200.0
_fp_unp_astf = 450.0 if _is_biped else 179.0
fp_s.import_text(
    f'(PlantSpeedMode={"Manual" if use_contact_curves else "Graph"},'
    f'IKFootRootBone={bone_ref(WARP["ik_root"])},PelvisBone={bone_ref(WARP["pelvis"])},LegDefinitions=({legs_fp}),'
    f'PlantSettings=(SpeedThreshold={_fp_spd_thr},DistanceToGround={6.8 if _is_biped else 10.0},'
    f'LockType=PivotAroundBall,UnplantRadius={_fp_unp_r},ReplantRadiusRatio={_fp_rep_r},'
    f'UnplantAngle=95.0,ReplantAngleRatio={_fp_rep_a},'
    f'MaxExtensionRatio={_fp_max_ext},MinExtensionRatio=0.20,'
    f'UnalignmentSpeedThreshold={_fp_unal_spd},AnkleTwistReduction=0.75,bAdjustHeelBeforePlanting=False),'
    f'InterpolationSettings=(UnplantLinearStiffness={_fp_unp_lstf},UnplantLinearDamping=1.0,'
    f'UnplantAngularStiffness={_fp_unp_astf},UnplantAngularDamping=1.0,'
    f'SeparationStiffness=1000.0,SeparationDamping=1.0,'
    f'FloorLinearStiffness=1000.0,FloorLinearDamping=1.0,'
    f'FloorAngularStiffness=450.0,FloorAngularDamping=1.0,'
    f'bEnableFloorInterpolation=True,bEnableSeparationInterpolation=True),'
    f'PelvisSettings=(MaxOffset={fp_cfg["max_pelvis_offset"]},LinearStiffness=100.0,LinearDamping=1.0,'
    f'HorizontalRebalancingWeight={fp_cfg["horizontal_rebalancing_weight"]},MaxOffsetHorizontal={fp_cfg["max_pelvis_offset_horizontal"]},'
    f'HeelLiftRatio={fp_cfg["heel_lift_ratio"]},PelvisHeightMode=AllLegs,ActorMovementCompensationMode=SuddenMotionOnly,'
    f'bEnableInterpolation=True,bDisablePelvisOffsetInAir=True),'
    f'TraceSettings=(StartOffset=-75.0,EndOffset=100.0,SweepRadius={fp_cfg["trace_sweep_radius"]},MaxGroundPenetration={2.5 if _is_biped else 4.0}))'
)
fp_nd.set_editor_property("node", fp_s)

ik_cfg = BASE_MM["warping_and_ik"]["leg_ik"]
ik_nd = GL.find_graph_node(abp, "AnimGraph", ik_id)
ik_s = ik_nd.get_editor_property("node")
legs_ik = ",".join(f'(IKFootBone={bone_ref(f["ik"])},FKFootBone={bone_ref(f["fk"])},NumBonesInLimb={f["limb_bones"]},HingeRotationAxis={f["hinge"]},bEnableRotationLimit=True)' for f in WARP["feet"])
ik_s.import_text(f'(ReachPrecision={ik_cfg["reach_precision"]},MaxIterations={ik_cfg["max_iterations"]},SoftPercentLength={ik_cfg["soft_percent_length"]},SoftAlpha={ik_cfg["soft_alpha"]},LegsDefinition=({legs_ik}))')
ik_nd.set_editor_property("node", ik_s)
GL.reconstruct_node(ik_nd)
GL.bind_pin_to_variable(ik_nd, "Alpha", "FootPlacementAlpha")

# Configure native AnimGraphNode_TwoBoneIK for left-hand grip in hand_r BoneSpace (zero 1-frame lag -> < 0.2 cm!)
jcall(lambda cfg: SM.configure_skeletal_control_and_curve_nodes_to_json(ABP_PATH, "AnimGraph", cfg), {
    "node_id": tbik_id,
    "properties": {
        "IKBone": {"BoneName": HAND_L},
        "EffectorLocationSpace": "BCS_BoneSpace",
        "EffectorTarget": {"bUseSocket": False, "BoneReference": {"BoneName": HAND_R}},
        "JointTargetLocationSpace": "BCS_ComponentSpace",
        "bAllowStretching": True,
        "StartStretchRatio": 0.90,
        "MaxStretchScale": 1.50,
        "bTakeRotationFromEffectorSpace": False,
    },
    "reconstruct": True,
})
tb_nd = GL.find_graph_node(abp, "AnimGraph", tbik_id)
_tb_txt = tb_nd.get_editor_property("node").export_text()
if HAND_R not in _tb_txt or "BCS_BoneSpace" not in _tb_txt:
    raise RuntimeError(f"TwoBoneIK failed EffectorTarget config: {_tb_txt[:300]}")
for _pin, _var in (("EffectorLocation", "HandIK_Left_Offset"), ("JointTargetLocation", "JointTarget_L"), ("Alpha", "HandIK_Left_Alpha")):
    _berr = GL.bind_pin_to_variable(tb_nd, _pin, _var)
    if _berr:
        raise RuntimeError(f"TwoBoneIK bind_pin_to_variable({_pin}->{_var}) failed: {_berr}")

ph_cfg = BASE_MM["pose_history"]
hist_nd = GL.find_graph_node(abp, "AnimGraph", hist_id)
hist_s = hist_nd.get_editor_property("node")
_ph_bones = list(dict.fromkeys(LIMB_ENDS + LIMB_STARTS + ([HAND_L, HAND_R] if _is_biped else []) + [BODY_BONE]))
collected = ",".join(bone_ref(b) for b in _ph_bones)
_ph_cnt = 8 if _is_biped else ph_cfg["pose_count"]
_ph_int = 0.016 if _is_biped else ph_cfg["sampling_interval"]
_ph_curv = ',CollectedCurves=("Phase")' if _is_biped else ""
_ph_rst = ",bResetOnBecomingRelevant=True" if _is_biped else ""
hist_s.import_text(f'(bGenerateTrajectory=False,PoseCount={_ph_cnt},SamplingInterval={_ph_int},CollectedBones=({collected}){_ph_curv},RootBoneRecoveryTime={ph_cfg["root_bone_recovery_time"]},RootBoneTranslationRecoveryRatio=1.0,RootBoneRotationRecoveryRatio=1.0{_ph_rst})')
hist_nd.set_editor_property("node", hist_s)
hist_nd.set_editor_property("tag", "PoseHistory")

# PropertyAccess bindings on AnimGraph + K2 bindings in BlendStack subgraph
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
        GL.bind_pin_to_variable(nd, pin, var)

if _is_biped:
    def _bs_pins(graph, nid):
        _nd = GL.find_graph_node(abp, graph, nid)
        out = []
        if _nd:
            for _s in GL.describe_pins(_nd):
                _pts = str(_s).split(":")
                if len(_pts) >= 2:
                    out.append((_pts[0], _pts[1] == "in"))
        return out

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
    bs_ref_out = next((pn for pn, is_in in _bs_pins(bs_graph, bs_ref_nd) if not is_in), "Value")

    bs_anim_asset, bs_anim_asset_guid = _bs_with_guid(lambda: call_fn(bs_graph, "/Script/BlendStack.BlendStackAnimNodeLibrary", "GetCurrentBlendStackAnimAsset", -680, 220))
    bs_anim_time = call_fn(bs_graph, "/Script/BlendStack.BlendStackAnimNodeLibrary", "GetCurrentBlendStackAnimAssetTime", -680, 340)
    bs_cast_seq = spawn_key(bs_graph, "NODE K2Node_DynamicCast", -450, 220)
    B.configure_node(ABP_PATH, bs_graph, bs_cast_seq, "TargetType", "/Script/Engine.AnimSequenceBase")
    B.refresh_node(ABP_PATH, bs_graph, bs_cast_seq)
    bs_cast_out = next((pn for pn, is_in in _bs_pins(bs_graph, bs_cast_seq) if not is_in and pn.startswith("As")), "")
    assert bs_cast_out, f"Pure Cast To AnimSequenceBase missing As* output pin: {_bs_pins(bs_graph, bs_cast_seq)}"

    bs_ow_curve, bs_ow_curve_guid = _bs_with_guid(lambda: call_fn(bs_graph, "/Script/AnimationWarpingRuntime.AnimationWarpingLibrary", "GetCurveValueFromAnimation", -220, 260, {"CurveName": "Enable_OrientationWarping"}))
    wire_ag(bs_ref_nd, bs_ref_out, bs_anim_asset, "Node", graph=bs_graph)
    wire_ag(bs_ref_nd, bs_ref_out, bs_anim_time, "Node", graph=bs_graph)
    assert B.connect_nodes(ABP_PATH, bs_graph, bs_anim_asset_guid, "ReturnValue", bs_cast_seq, "Object")
    assert B.connect_nodes(ABP_PATH, bs_graph, bs_cast_seq, bs_cast_out, bs_ow_curve_guid, "Animation")
    wire_ag(bs_anim_time, "ReturnValue", bs_ow_curve, "Time", graph=bs_graph)
    wire_ag(bs_ow_curve, "OutValue", bs_ow, "Alpha", graph=bs_graph)

    for _tgt_id in (bs_st_mov, bs_st_tip, bs_ow):
        try:
            wire_ag(bs_anim_asset, "ReturnValue", _tgt_id, "CurrentAnimAsset", graph=bs_graph)
        except Exception:
            wire_ag(bs_cast_seq, bs_cast_out, _tgt_id, "CurrentAnimAsset", graph=bs_graph)
        wire_ag(bs_anim_time, "ReturnValue", _tgt_id, "CurrentAnimAssetTime", graph=bs_graph)

    bs_db_tags, bs_db_tags_guid = _bs_with_guid(lambda: vnode(bs_graph, "CurrentDatabaseTags", False, -280, 440))
    bs_lit_tip, bs_lit_tip_guid = _bs_with_guid(lambda: call_fn(bs_graph, "/Script/Engine.KismetSystemLibrary", "MakeLiteralName", -280, 520, {"Value": "TurnInPlace"}))
    bs_arr_tip = spawn_key(bs_graph, "FUNC KismetArrayLibrary::Array_Contains", -40, 460)
    assert B.connect_nodes(ABP_PATH, bs_graph, bs_db_tags_guid, "CurrentDatabaseTags", bs_arr_tip, "TargetArray")
    assert B.connect_nodes(ABP_PATH, bs_graph, bs_lit_tip_guid, "ReturnValue", bs_arr_tip, "ItemToFind")
    assert B.connect_nodes(ABP_PATH, bs_graph, bs_arr_tip, "ReturnValue", bs_st_tip_guid, "bAlphaBoolEnabled")

# --- 5. Wire K2 functions: Update_MotionMatching, Update_MotionMatching_PostSelection, Update_Trajectory, Update_EssentialValues, EventGraph!
for fn_name, params in [
    ("Update_MotionMatching", [("Context", "FAnimUpdateContext"), ("Node", "FAnimNodeReference")]),
    ("Update_MotionMatching_PostSelection", [("Context", "FAnimUpdateContext"), ("Node", "FAnimNodeReference")]),
    ("Update_Trajectory", []),
    ("Update_EssentialValues", []),
]:
    if not B.get_nodes_in_graph(ABP_PATH, fn_name, 0, "", False):
        B.create_function_graph(ABP_PATH, fn_name)
    if params and not (B.get_function_parameters(ABP_PATH, fn_name) or []):
        for pn, pt in params:
            B.add_function_parameter(ABP_PATH, fn_name, pn, pt, False)
unreal.BlueprintEditorLibrary.compile_blueprint(abp)

for fn_sig in ("Update_MotionMatching", "Update_MotionMatching_PostSelection"):
    jcall(GC.configure_k2_function_signature, {
        "blueprint": ABP_PATH, "graph": fn_sig, "thread_safe": True,
        "param_flags": {"Context": {"const": True, "reference": True}, "Node": {"const": True, "reference": True}},
        "target_path": ABP_PATH, "dry_run": False,
    })

# 5A. Update_MotionMatching
um_g = "Update_MotionMatching"
clear_graph_non_entry(um_g)
um_ent = entry_id(um_g)
um_self = spawn_key(um_g, "NODE K2Node_Self", -220, 180)
um_eval = spawn_key(um_g, "SPAWN K2Node_EvaluateChooser2|Evaluate Chooser", 0, 0)
nd_eval = GL.find_graph_node(abp, um_g, um_eval)
nd_eval.set_editor_property("chooser", cht)
nd_eval.set_editor_property("mode", unreal.EvaluateChooserMode.ALL_RESULTS)
GL.reconstruct_node(nd_eval)
um_set_dbs = vnode(um_g, "ValidDatabases", True, 360, 0)
um_conv = call_fn(um_g, "/Script/PoseSearch.MotionMatchingAnimNodeLibrary", "ConvertToMotionMatchingNodePure", 280, 200)
um_g_cur = vnode(um_g, "CurrentSelectedDatabase", False, 320, 320)
um_g_w = vnode(um_g, "DB_WalkStops", False, 320, 400)
um_g_r = vnode(um_g, "DB_RunStops", False, 320, 460)
um_g_sp = vnode(um_g, "DB_SprintStops", False, 320, 520)
um_g_c = vnode(um_g, "DB_CrouchStops", False, 320, 580)
um_eq_w = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "EqualEqual_ObjectObject", 500, 380)
um_eq_r = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "EqualEqual_ObjectObject", 500, 440)
um_eq_sp = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "EqualEqual_ObjectObject", 500, 500)
um_eq_c = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "EqualEqual_ObjectObject", 500, 560)
um_or_s1 = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 640, 410)
um_or_s2 = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 640, 530)
um_or_st = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 780, 470)
um_g_mv = vnode(um_g, "bIsMoving", False, 320, 660)
um_g_ar = vnode(um_g, "bIsInAir", False, 320, 720)
um_g_sl = vnode(um_g, "bIsSliding", False, 320, 780)
um_g_ll = vnode(um_g, "bJustLandedLight", False, 320, 840)
um_g_lh = vnode(um_g, "bJustLandedHeavy", False, 320, 900)
um_g_tp = vnode(um_g, "bIsTurnInPlace", False, 320, 960)
um_g_fr = vnode(um_g, "bForceResetOffsetRoot", False, 320, 1020)
um_g_sp2 = vnode(um_g, "Speed2D", False, 320, 1080)
um_gt_s2 = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 500, 1080, {"B": "2.0"})
um_g_sh = vnode(um_g, "StopHoldTimer", False, 320, 1110)
um_gt_sh = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 500, 1110, {"B": "0.0"})
um_or_sh = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 680, 1095)
um_g_ws = vnode(um_g, "DB_WalkStarts", False, 320, 1140)
um_g_rs = vnode(um_g, "DB_RunStarts", False, 320, 1200)
um_g_ss = vnode(um_g, "DB_SprintStarts", False, 320, 1260)
um_g_cs = vnode(um_g, "DB_CrouchStarts", False, 320, 1320)
um_eq_ws = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "EqualEqual_ObjectObject", 500, 1140)
um_eq_rs = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "EqualEqual_ObjectObject", 500, 1200)
um_eq_ss = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "EqualEqual_ObjectObject", 500, 1260)
um_eq_cs = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "EqualEqual_ObjectObject", 500, 1320)
um_or_sa1 = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 640, 1170)
um_or_sa2 = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 640, 1290)
um_or_sa = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 780, 1230)
um_g_pv = vnode(um_g, "bIsPivoting", False, 320, 1380)
um_g_gi = vnode(um_g, "GaitIndex", False, 320, 1440)
um_g_lgi = vnode(um_g, "LastGaitIndex", False, 320, 1500)
um_eq_gi = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "EqualEqual_DoubleDouble", 500, 1470)
um_o1 = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 500, 680)
um_o2 = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 500, 780)
um_o3 = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 500, 880)
um_o4 = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 640, 730)
um_o5 = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 640, 830)
um_o6 = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 700, 930)
um_not_blk = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "Not_PreBool", 780, 780)
um_keep_s0 = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 880, 600)
um_keep_stop = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 980, 600)
um_sa_b1 = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 500, 1380)
um_sa_b2 = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 640, 1380)
um_sa_b3 = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 780, 1380)
um_sa_nb = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "Not_PreBool", 900, 1380)
um_sa_a1 = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 920, 1230)
um_sa_a2 = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 1040, 1230)
um_sa_a3 = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 1160, 1230)
um_g_sth = vnode(um_g, "StartHoldTimer", False, 1040, 1340)
um_gt_sth = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 1160, 1340, {"B": "0.0"})
um_sa_a4 = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 1280, 1230)
um_g_sbe = vnode(um_g, "bSlideEntry", False, 920, 1460)
um_g_sle = vnode(um_g, "SlideElapsed", False, 920, 1520)
um_gt_sle04 = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 1040, 1520, {"B": "0.04"})
um_sl_hold0 = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 1160, 1460)
um_sl_hold = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 1280, 1460)
um_keep_0 = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 1180, 700)
um_keep_any = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 1320, 700)
um_not_keep = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "Not_PreBool", 1460, 700)
um_g_fi = vnode(um_g, "bMMForceInterrupt", False, 1460, 780)
um_can_int = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 1600, 740)
um_br_int = spawn_key(um_g, "NODE K2Node_IfThenElse", 620, 0)
um_le_sth = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "LessEqual_DoubleDouble", 320, 1600, {"B": "0.0"})
um_ge_175 = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "GreaterEqual_DoubleDouble", 320, 1660, {"B": "135.0"})
um_lt_gi05 = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "Less_DoubleDouble", 320, 1720, {"B": "0.5"})
um_rm_a1 = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 480, 1600)
um_rm_a2 = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 480, 1690)
um_rm_a3 = call_fn(um_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 620, 1640)
um_br_rm = spawn_key(um_g, "NODE K2Node_IfThenElse", 480, 0)
um_rm_ws = spawn_key(um_g, "FUNC KismetArrayLibrary::Array_RemoveItem", 540, 120)
um_rm_cs = spawn_key(um_g, "FUNC KismetArrayLibrary::Array_RemoveItem", 680, 120)
um_set_search_dni = call_fn(um_g, "/Script/PoseSearch.MotionMatchingAnimNodeLibrary", "SetDatabasesToSearch", 900, -100, {"InterruptMode": "DoNotInterrupt"})
um_set_search = call_fn(um_g, "/Script/PoseSearch.MotionMatchingAnimNodeLibrary", "SetDatabasesToSearch", 900, 100, {"InterruptMode": "InterruptOnDatabaseChange"})
_um_ev_pins = list(B.get_node_pins(ABP_PATH, um_g, um_eval) or [])
_um_out_exec = next((str(p.pin_name) for p in _um_ev_pins if not p.is_input and str(p.pin_name) in ("then", "execute")), "")
if _um_out_exec:
    wire_k2(um_g, um_ent, "then", um_eval, "execute")
    wire_k2(um_g, um_eval, _um_out_exec, um_set_dbs, "execute")
else:
    wire_k2(um_g, um_ent, "then", um_set_dbs, "execute")
wire_k2(um_g, um_self, "self", um_eval, "ABP_DistilledALSGASP_C")
wire_k2(um_g, um_eval, "Result", um_set_dbs, "ValidDatabases")
wire_k2(um_g, um_ent, "Node", um_conv, "Node")
wire_k2(um_g, um_g_cur, "CurrentSelectedDatabase", um_eq_w, "A")
wire_k2(um_g, um_g_w, "DB_WalkStops", um_eq_w, "B")
wire_k2(um_g, um_g_cur, "CurrentSelectedDatabase", um_eq_r, "A")
wire_k2(um_g, um_g_r, "DB_RunStops", um_eq_r, "B")
wire_k2(um_g, um_g_cur, "CurrentSelectedDatabase", um_eq_sp, "A")
wire_k2(um_g, um_g_sp, "DB_SprintStops", um_eq_sp, "B")
wire_k2(um_g, um_g_cur, "CurrentSelectedDatabase", um_eq_c, "A")
wire_k2(um_g, um_g_c, "DB_CrouchStops", um_eq_c, "B")
wire_k2(um_g, um_eq_w, "ReturnValue", um_or_s1, "A")
wire_k2(um_g, um_eq_r, "ReturnValue", um_or_s1, "B")
wire_k2(um_g, um_eq_sp, "ReturnValue", um_or_s2, "A")
wire_k2(um_g, um_eq_c, "ReturnValue", um_or_s2, "B")
wire_k2(um_g, um_or_s1, "ReturnValue", um_or_st, "A")
wire_k2(um_g, um_or_s2, "ReturnValue", um_or_st, "B")
wire_k2(um_g, um_g_mv, "bIsMoving", um_o1, "A")
wire_k2(um_g, um_g_ar, "bIsInAir", um_o1, "B")
wire_k2(um_g, um_g_sl, "bIsSliding", um_o2, "A")
wire_k2(um_g, um_g_ll, "bJustLandedLight", um_o2, "B")
wire_k2(um_g, um_g_lh, "bJustLandedHeavy", um_o3, "A")
wire_k2(um_g, um_g_tp, "bIsTurnInPlace", um_o3, "B")
wire_k2(um_g, um_o1, "ReturnValue", um_o4, "A")
wire_k2(um_g, um_o2, "ReturnValue", um_o4, "B")
wire_k2(um_g, um_o4, "ReturnValue", um_o5, "A")
wire_k2(um_g, um_o3, "ReturnValue", um_o5, "B")
wire_k2(um_g, um_o5, "ReturnValue", um_o6, "A")
wire_k2(um_g, um_g_fr, "bForceResetOffsetRoot", um_o6, "B")
wire_k2(um_g, um_o6, "ReturnValue", um_not_blk, "A")
wire_k2(um_g, um_g_sp2, "Speed2D", um_gt_s2, "A")
wire_k2(um_g, um_g_sh, "StopHoldTimer", um_gt_sh, "A")
wire_k2(um_g, um_gt_s2, "ReturnValue", um_or_sh, "A")
wire_k2(um_g, um_gt_sh, "ReturnValue", um_or_sh, "B")
wire_k2(um_g, um_or_st, "ReturnValue", um_keep_s0, "A")
wire_k2(um_g, um_not_blk, "ReturnValue", um_keep_s0, "B")
wire_k2(um_g, um_keep_s0, "ReturnValue", um_keep_stop, "A")
wire_k2(um_g, um_or_sh, "ReturnValue", um_keep_stop, "B")
wire_k2(um_g, um_g_cur, "CurrentSelectedDatabase", um_eq_ws, "A")
wire_k2(um_g, um_g_ws, "DB_WalkStarts", um_eq_ws, "B")
wire_k2(um_g, um_g_cur, "CurrentSelectedDatabase", um_eq_rs, "A")
wire_k2(um_g, um_g_rs, "DB_RunStarts", um_eq_rs, "B")
wire_k2(um_g, um_g_cur, "CurrentSelectedDatabase", um_eq_ss, "A")
wire_k2(um_g, um_g_ss, "DB_SprintStarts", um_eq_ss, "B")
wire_k2(um_g, um_g_cur, "CurrentSelectedDatabase", um_eq_cs, "A")
wire_k2(um_g, um_g_cs, "DB_CrouchStarts", um_eq_cs, "B")
wire_k2(um_g, um_eq_ws, "ReturnValue", um_or_sa1, "A")
wire_k2(um_g, um_eq_rs, "ReturnValue", um_or_sa1, "B")
wire_k2(um_g, um_or_sa1, "ReturnValue", um_or_sa, "A")
wire_k2(um_g, um_eq_ss, "ReturnValue", um_or_sa, "B")
wire_k2(um_g, um_g_pv, "bIsPivoting", um_sa_b1, "A")
wire_k2(um_g, um_g_ar, "bIsInAir", um_sa_b1, "B")
wire_k2(um_g, um_g_sl, "bIsSliding", um_sa_b2, "A")
wire_k2(um_g, um_g_fr, "bForceResetOffsetRoot", um_sa_b2, "B")
wire_k2(um_g, um_sa_b1, "ReturnValue", um_sa_b3, "A")
wire_k2(um_g, um_sa_b2, "ReturnValue", um_sa_b3, "B")
wire_k2(um_g, um_sa_b3, "ReturnValue", um_sa_nb, "A")
wire_k2(um_g, um_g_gi, "GaitIndex", um_eq_gi, "A")
wire_k2(um_g, um_g_lgi, "LastGaitIndex", um_eq_gi, "B")
wire_k2(um_g, um_or_sa, "ReturnValue", um_sa_a1, "A")
wire_k2(um_g, um_g_mv, "bIsMoving", um_sa_a1, "B")
wire_k2(um_g, um_sa_a1, "ReturnValue", um_sa_a2, "A")
wire_k2(um_g, um_sa_nb, "ReturnValue", um_sa_a2, "B")
wire_k2(um_g, um_sa_a2, "ReturnValue", um_sa_a3, "A")
wire_k2(um_g, um_eq_gi, "ReturnValue", um_sa_a3, "B")
wire_k2(um_g, um_g_sth, "StartHoldTimer", um_gt_sth, "A")
wire_k2(um_g, um_sa_a3, "ReturnValue", um_sa_a4, "A")
wire_k2(um_g, um_gt_sth, "ReturnValue", um_sa_a4, "B")
wire_k2(um_g, um_g_sl, "bIsSliding", um_sl_hold0, "A")
wire_k2(um_g, um_g_sbe, "bSlideEntry", um_sl_hold0, "B")
wire_k2(um_g, um_g_sle, "SlideElapsed", um_gt_sle04, "A")
wire_k2(um_g, um_sl_hold0, "ReturnValue", um_sl_hold, "A")
wire_k2(um_g, um_gt_sle04, "ReturnValue", um_sl_hold, "B")
wire_k2(um_g, um_keep_stop, "ReturnValue", um_keep_0, "A")
wire_k2(um_g, um_sa_a4, "ReturnValue", um_keep_0, "B")
wire_k2(um_g, um_keep_0, "ReturnValue", um_keep_any, "A")
wire_k2(um_g, um_sl_hold, "ReturnValue", um_keep_any, "B")
wire_k2(um_g, um_keep_any, "ReturnValue", um_not_keep, "A")
wire_k2(um_g, um_not_keep, "ReturnValue", um_can_int, "A")
wire_k2(um_g, um_g_fi, "bMMForceInterrupt", um_can_int, "B")
wire_k2(um_g, um_set_dbs, "then", um_br_rm, "execute")
wire_k2(um_g, um_g_sth, "StartHoldTimer", um_le_sth, "A")
wire_k2(um_g, um_g_sp2, "Speed2D", um_ge_175, "A")
wire_k2(um_g, um_g_gi, "GaitIndex", um_lt_gi05, "A")
wire_k2(um_g, um_g_mv, "bIsMoving", um_rm_a1, "A")
wire_k2(um_g, um_le_sth, "ReturnValue", um_rm_a1, "B")
wire_k2(um_g, um_ge_175, "ReturnValue", um_rm_a2, "A")
wire_k2(um_g, um_lt_gi05, "ReturnValue", um_rm_a2, "B")
wire_k2(um_g, um_rm_a1, "ReturnValue", um_rm_a3, "A")
wire_k2(um_g, um_rm_a2, "ReturnValue", um_rm_a3, "B")
wire_k2(um_g, um_rm_a3, "ReturnValue", um_br_rm, "Condition")
wire_k2(um_g, um_set_dbs, "Output_Get", um_rm_ws, "TargetArray")
wire_k2(um_g, um_g_ws, "DB_WalkStarts", um_rm_ws, "Item")
_nd_rm_ws = GL.find_graph_node(abp, um_g, um_rm_ws)
if _nd_rm_ws:
    GL.reconstruct_node(_nd_rm_ws)
wire_k2(um_g, um_set_dbs, "Output_Get", um_rm_cs, "TargetArray")
wire_k2(um_g, um_g_cs, "DB_CrouchStarts", um_rm_cs, "Item")
_nd_rm_cs = GL.find_graph_node(abp, um_g, um_rm_cs)
if _nd_rm_cs:
    GL.reconstruct_node(_nd_rm_cs)
wire_k2(um_g, um_br_rm, "then", um_rm_ws, "execute")
wire_k2(um_g, um_rm_ws, "then", um_rm_cs, "execute")
wire_k2(um_g, um_rm_cs, "then", um_br_int, "execute")
wire_k2(um_g, um_br_rm, "else", um_br_int, "execute")
wire_k2(um_g, um_can_int, "ReturnValue", um_br_int, "Condition")
wire_k2(um_g, um_br_int, "then", um_set_search, "execute")
wire_k2(um_g, um_conv, "MotionMatchingNode", um_set_search, "MotionMatchingNode")
wire_k2(um_g, um_set_dbs, "Output_Get", um_set_search, "Databases")
wire_k2(um_g, um_br_int, "else", um_set_search_dni, "execute")
wire_k2(um_g, um_conv, "MotionMatchingNode", um_set_search_dni, "MotionMatchingNode")
wire_k2(um_g, um_set_dbs, "Output_Get", um_set_search_dni, "Databases")

# 5B. Update_MotionMatching_PostSelection
ps_g = "Update_MotionMatching_PostSelection"
clear_graph_non_entry(ps_g)
ps_ent = entry_id(ps_g)
ps_conv = call_fn(ps_g, "/Script/PoseSearch.MotionMatchingAnimNodeLibrary", "ConvertToMotionMatchingNodePure", 0, 120)
ps_res = call_fn(ps_g, "/Script/PoseSearch.MotionMatchingAnimNodeLibrary", "GetMotionMatchingSearchResult", 280, 120)
ps_br = spawn_key(ps_g, "NODE K2Node_IfThenElse", 320, 0)
ps_brk = jcall(GC.add_k2_break_struct_node, {"blueprint": ABP_PATH, "graph": ps_g, "struct_path": "/Script/PoseSearch.PoseSearchBlueprintResult", "x": 560, "y": 140, "target_path": ABP_PATH, "dry_run": False})["id"]
brk_pins = [str(s).split(":")[0] for s in GL.describe_pins(GL.find_graph_node(abp, ps_g, ps_brk))]
anim_pin = next((p for p in brk_pins if "SelectedAnim" in p or "SelectedAsset" in p), "")
db_pin = next((p for p in brk_pins if "SelectedDatabase" in p), "")
cost_pin = next((p for p in brk_pins if "SearchCost" in p), "")
ps_cast_anim = spawn_key(ps_g, "SPAWN K2Node_DynamicCast|Cast To AnimationAsset", 720, 0)
ps_s_valid = vnode(ps_g, "bHasValidMMResult", True, 960, -140, {"bHasValidMMResult": "true"})
ps_s_alpha = vnode(ps_g, "MMValidAlpha", True, 960, -240, {"MMValidAlpha": "1.0"})
ps_s_anim = vnode(ps_g, "CurrentSelectedAnim", True, 960, 0)
ps_s_db = vnode(ps_g, "CurrentSelectedDatabase", True, 1220, 0)
ps_s_cost = vnode(ps_g, "SearchCost", True, 1480, 0)
ps_tags = call_fn(ps_g, "/Script/PoseSearch.PoseSearchLibrary", "GetDatabaseTags", 1480, 140)
ps_s_tags = vnode(ps_g, "CurrentDatabaseTags", True, 1740, 0)
wire_k2(ps_g, ps_ent, "Node", ps_conv, "Node")
wire_k2(ps_g, ps_conv, "MotionMatchingNode", ps_res, "MotionMatchingNode")
wire_k2(ps_g, ps_ent, "then", ps_br, "execute")
wire_k2(ps_g, ps_res, "bIsResultValid", ps_br, "Condition")
wire_k2(ps_g, ps_res, "Result", ps_brk, "PoseSearchBlueprintResult")
wire_k2(ps_g, ps_br, "then", ps_cast_anim, "execute")
if anim_pin:
    wire_k2(ps_g, ps_brk, anim_pin, ps_cast_anim, "Object")
GL.reconstruct_node(GL.find_graph_node(abp, ps_g, ps_cast_anim))
wire_k2(ps_g, ps_cast_anim, "then", ps_s_valid, "execute")
wire_k2(ps_g, ps_s_valid, "then", ps_s_alpha, "execute")
wire_k2(ps_g, ps_s_alpha, "then", ps_s_anim, "execute")
wire_k2(ps_g, ps_cast_anim, "AsAnimation Asset", ps_s_anim, "CurrentSelectedAnim")
wire_k2(ps_g, ps_cast_anim, "CastFailed", ps_s_db, "execute")
wire_k2(ps_g, ps_s_anim, "then", ps_s_db, "execute")
if db_pin:
    wire_k2(ps_g, ps_brk, db_pin, ps_s_db, "CurrentSelectedDatabase")
wire_k2(ps_g, ps_s_db, "then", ps_s_cost, "execute")
if cost_pin:
    wire_k2(ps_g, ps_brk, cost_pin, ps_s_cost, "SearchCost")
wire_k2(ps_g, ps_s_db, "Output_Get", ps_tags, "Database")
wire_k2(ps_g, ps_s_cost, "then", ps_s_tags, "execute")
wire_k2(ps_g, ps_tags, "Tags", ps_s_tags, "CurrentDatabaseTags")

jcall(GC.set_anim_node_function_binding, {"blueprint": ABP_PATH, "graph": "AnimGraph", "node_id": mm_id, "binding_slot": "UpdateFunction", "function_name": "Update_MotionMatching", "target_path": ABP_PATH, "dry_run": False})
jcall(GC.set_anim_node_function_binding, {"blueprint": ABP_PATH, "graph": "AnimGraph", "node_id": mm_id, "binding_slot": "OnMotionMatchingStateUpdatedFunction", "function_name": "Update_MotionMatching_PostSelection", "target_path": ABP_PATH, "dry_run": False})

# 5C. Update_Trajectory
tr_g = "Update_Trajectory"
clear_graph_non_entry(tr_g)
tr_ent = entry_id(tr_g)
tr_self = spawn_key(tr_g, "NODE K2Node_Self", -560, 180)
tr_is_mov = vnode(tr_g, "bIsMoving", False, -560, 80)
tr_br_td = spawn_key(tr_g, "NODE K2Node_IfThenElse", -380, 0)
tr_tdi = vnode(tr_g, "TrajectoryData_Idle", False, -380, 260)
tr_tdm = vnode(tr_g, "TrajectoryData_Moving", False, -380, 180)
tr_s_tdm = vnode(tr_g, "CurrentTrajectoryData", True, -160, -60)
tr_s_tdi = vnode(tr_g, "CurrentTrajectoryData", True, -160, 80)
tr_ctd = vnode(tr_g, "CurrentTrajectoryData", False, -220, 340)
tr_dt = vnode(tr_g, "CachedDeltaTime", False, -220, 420)
tr_t = vnode(tr_g, "Trajectory", False, -220, 500)
tr_yaw = vnode(tr_g, "PreviousDesiredControllerYaw", False, -220, 580)
tr_gen = call_fn(tr_g, "/Script/PoseSearch.PoseSearchTrajectoryLibrary", "PoseSearchGenerateTransformTrajectory", 40, 0, {"InHistorySamplingInterval": "-1.0", "InTrajectoryHistoryCount": "30", "InPredictionSamplingInterval": "0.1", "InTrajectoryPredictionCount": "15"})
tr_col = call_fn(tr_g, "/Script/PoseSearch.PoseSearchTrajectoryLibrary", "HandleTransformTrajectoryWorldCollisions", 480, 0, {"bApplyGravity": "true", "FloorCollisionsOffset": "0.01", "bTraceComplex": "false", "bIgnoreSelf": "true", "MaxObstacleHeight": "150.0", "DrawDebugType": "None"})
tr_set_t = vnode(tr_g, "Trajectory", True, 920, 0)
tr_set_c = vnode(tr_g, "TrajectoryCollision", True, 1180, 0)
tr_vp = call_fn(tr_g, "/Script/PoseSearch.PoseSearchTrajectoryLibrary", "GetTransformTrajectoryVelocity", 1180, 180, {"Time1": "-0.3", "Time2": "-0.2", "bExtrapolate": "false"})
tr_vc = call_fn(tr_g, "/Script/PoseSearch.PoseSearchTrajectoryLibrary", "GetTransformTrajectoryVelocity", 1180, 310, {"Time1": "0.0", "Time2": "0.2", "bExtrapolate": "false"})
tr_vf = call_fn(tr_g, "/Script/PoseSearch.PoseSearchTrajectoryLibrary", "GetTransformTrajectoryVelocity", 1180, 440, {"Time1": "0.4", "Time2": "0.5", "bExtrapolate": "false"})
tr_s_vp = vnode(tr_g, "Trj_PastVelocity", True, 1460, 0)
tr_s_vc = vnode(tr_g, "Trj_CurrentVelocity", True, 1700, 0)
tr_s_vf = vnode(tr_g, "Trj_FutureVelocity", True, 1940, 0)
wire_k2(tr_g, tr_ent, "then", tr_br_td, "execute")
wire_k2(tr_g, tr_is_mov, "bIsMoving", tr_br_td, "Condition")
wire_k2(tr_g, tr_br_td, "then", tr_s_tdm, "execute")
wire_k2(tr_g, tr_tdm, "TrajectoryData_Moving", tr_s_tdm, "CurrentTrajectoryData")
wire_k2(tr_g, tr_br_td, "else", tr_s_tdi, "execute")
wire_k2(tr_g, tr_tdi, "TrajectoryData_Idle", tr_s_tdi, "CurrentTrajectoryData")
wire_k2(tr_g, tr_s_tdm, "then", tr_gen, "execute")
wire_k2(tr_g, tr_s_tdi, "then", tr_gen, "execute")
wire_k2(tr_g, tr_self, "self", tr_gen, "InAnimInstance")
wire_k2(tr_g, tr_ctd, "CurrentTrajectoryData", tr_gen, "InTrajectoryData")
wire_k2(tr_g, tr_dt, "CachedDeltaTime", tr_gen, "InDeltaTime")
wire_k2(tr_g, tr_t, "Trajectory", tr_gen, "InOutTrajectory")
wire_k2(tr_g, tr_yaw, "PreviousDesiredControllerYaw", tr_gen, "InOutDesiredControllerYawLastUpdate")
wire_k2(tr_g, tr_gen, "then", tr_col, "execute")
wire_k2(tr_g, tr_self, "self", tr_col, "WorldContextObject")
wire_k2(tr_g, tr_self, "self", tr_col, "AnimInstance")
wire_k2(tr_g, tr_gen, "OutTrajectory", tr_col, "InTrajectory")
wire_k2(tr_g, tr_col, "then", tr_set_t, "execute")
wire_k2(tr_g, tr_col, "OutTrajectory", tr_set_t, "Trajectory")
wire_k2(tr_g, tr_set_t, "then", tr_set_c, "execute")
wire_k2(tr_g, tr_col, "CollisionResult", tr_set_c, "TrajectoryCollision")
wire_k2(tr_g, tr_set_t, "Output_Get", tr_vp, "InTrajectory")
wire_k2(tr_g, tr_set_t, "Output_Get", tr_vc, "InTrajectory")
wire_k2(tr_g, tr_set_t, "Output_Get", tr_vf, "InTrajectory")
wire_k2(tr_g, tr_set_c, "then", tr_s_vp, "execute")
wire_k2(tr_g, tr_vp, "OutVelocity", tr_s_vp, "Trj_PastVelocity")
wire_k2(tr_g, tr_s_vp, "then", tr_s_vc, "execute")
wire_k2(tr_g, tr_vc, "OutVelocity", tr_s_vc, "Trj_CurrentVelocity")
wire_k2(tr_g, tr_s_vc, "then", tr_s_vf, "execute")
wire_k2(tr_g, tr_vf, "OutVelocity", tr_s_vf, "Trj_FutureVelocity")

# 5D. Update_EssentialValues (reads Character + CMC + Overlay/Aim/IK state -> NO circular BP ref needed if we use Character + Pawn properties? Wait: Character BP exists right after stage4, so stage4 binds BP_DistilledALSGASP -> ABP_DistilledALSGASP via UpdateOverlayState() and stage3b wires direct BP vars!)
# For clean zero-cycle compilation in Stage 3, read pure /Script/Engine.Character + ControlRotation + ActorTransform!
# Then Stage 4b pushes bJustLandedLight/Heavy, TargetSpeed, GaitIndex, bIsAiming, bIsReady, bUseHandIK_L, HandIK_Left_Offset, OverlayPoseIndex directly from BP_DistilledALSGASP.Tick!
ev_g = "Update_EssentialValues"
clear_graph_non_entry(ev_g)
ev_ent = entry_id(ev_g)
ev_own = call_fn(ev_g, "/Script/Engine.AnimInstance", "TryGetPawnOwner", -600, 120)
ev_cast = spawn_key(ev_g, "SPAWN K2Node_DynamicCast|Cast To Character", -340, 0)
s_oc = vnode(ev_g, "OwnerCharacter", True, -60, 0)
ev_vel = call_fn(ev_g, "/Script/Engine.Actor", "GetVelocity", -60, 180)
ev_sp = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "VSizeXY", 160, 180)
ev_xform = call_fn(ev_g, "/Script/Engine.Actor", "GetTransform", -60, 260)
s_vel = vnode(ev_g, "Velocity", True, 220, 0)
s_spd = vnode(ev_g, "Speed2D", True, 440, 0)
s_locspd = vnode(ev_g, "LocomotionSpeed", True, 660, 0)
s_xf = vnode(ev_g, "CharacterTransform", True, 900, 0)
s_vlf = vnode(ev_g, "Velocity_LastFrame", True, 1140, 0)
g_cmc = vnode(ev_g, "CharacterMovement", False, 1140, 220, class_path="/Script/Engine.Character")
f_air = call_fn(ev_g, "/Script/Engine.NavMovementComponent", "IsFalling", 1340, 220)
s_air = vnode(ev_g, "bIsInAir", True, 1380, 0)
g_cr = vnode(ev_g, "bIsCrouched", False, 1520, 220, class_path="/Script/Engine.Character")
s_cr = vnode(ev_g, "bIsCrouching", True, 1620, 0)
gt_v = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 1800, 180, {"B": "10.0"})
s_hv = vnode(ev_g, "bHasVelocity", True, 1860, 0)
g_tfv = vnode(ev_g, "Trj_FutureVelocity", False, 1800, 280)
f_fsp = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "VSizeXY", 1980, 280)
s_fsp = vnode(ev_g, "FutureSpeed2D", True, 2100, 0)
gt_f = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 2160, 280, {"B": "10.0"})
and_m = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 2320, 180)
s_mov = vnode(ev_g, "bIsMoving", True, 2340, 0)
g_wm = vnode(ev_g, "bWasMovingLastFrame", False, 2400, 240)
g_wa = vnode(ev_g, "bWasInAirLastFrame", False, 2400, 320)
g_wc = vnode(ev_g, "bWasCrouchingLastFrame", False, 2400, 400)
g_wsl = vnode(ev_g, "bWasSlidingLastFrame", False, 2400, 480)
g_gi_fi = vnode(ev_g, "GaitIndex", False, 2400, 560)
g_lgi_fi = vnode(ev_g, "LastGaitIndex", False, 2400, 640)
fi_ne_air = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "NotEqual_BoolBool", 2560, 320)
fi_ne_cr = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "NotEqual_BoolBool", 2560, 400)
fi_ne_sl = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "NotEqual_BoolBool", 2560, 480)
fi_ne_mv = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "NotEqual_BoolBool", 2560, 240)
fi_ne_gi = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "NotEqual_DoubleDouble", 2560, 560)
fi_not_air = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Not_PreBool", 2700, 520)
fi_cr_gnd = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 2700, 400)
fi_sl_ent = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 2700, 460)
fi_sl_gnd = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 2820, 460)
fi_ne_mv_gnd = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 2700, 260)
fi_mv_gnd = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 2820, 520)
fi_gait_chg = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 2940, 560)
fi_or1 = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 2720, 340)
fi_or2 = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 2720, 440)
fi_or3 = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 2880, 380)
fi_or4 = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 3060, 420)
fi_or5 = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 3220, 420)
fi_or6 = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 3360, 420)
s_mm_fi = vnode(ev_g, "bMMForceInterrupt", True, 3920, -180)
s_wa = vnode(ev_g, "bWasInAirLastFrame", True, 2940, -180)
s_wc = vnode(ev_g, "bWasCrouchingLastFrame", True, 3080, -180)
s_wsl = vnode(ev_g, "bWasSlidingLastFrame", True, 3220, -180)
sub_st = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 2560, 140)
ge_st = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "GreaterEqual_DoubleDouble", 2640, 140, {"B": "80.0"})
lt_st_sp = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Less_DoubleDouble", 2640, 220, {"B": "280.0"})
not_piv_st = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Not_PreBool", 2640, 260)
and_st0 = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 2680, 180)
and_st1 = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 2680, 240)
and_st = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 2700, 180)
s_st = vnode(ev_g, "bIsStarting", True, 2580, 0)
s_wm = vnode(ev_g, "bWasMovingLastFrame", True, 2820, 0)
c2d_v = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Conv_VectorToVector2D", 2820, 200)
c2d_fv = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Conv_VectorToVector2D", 2820, 280)
n_v = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Normal2D", 2980, 200)
n_fv = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Normal2D", 2980, 280)
dot_p = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "DotProduct2D", 3140, 240)
lt_p = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Less_DoubleDouble", 3300, 240, {"B": "-0.35"})
gt_piv_sp = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 3300, 160, {"B": "35.0"})
and_piv0 = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 3380, 180)
and_piv = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 3460, 200)
s_piv = vnode(ev_g, "bIsPivoting", True, 3060, 0)
br_lnz = spawn_key(ev_g, "NODE K2Node_IfThenElse", 3300, 0)
s_lnz = vnode(ev_g, "LastNonZeroVelocity", True, 3520, -80)

# DesiredFacing, bIsTurnInPlace, bSteeringEnabled, MMBlendTime, OffsetRootTranslationHalflife, AimPitch/AimYaw/AimSpineRot/AimAlpha/HandIK_Left_Alpha!
g_trj_df = vnode(ev_g, "Trajectory", False, 3540, 220)
ts_df = call_fn(ev_g, "/Script/PoseSearch.PoseSearchTrajectoryLibrary", "GetTransformTrajectorySampleAtTime", 3740, 220, {"Time": "0.5", "bExtrapolate": "false"})
brk_ts_df = jcall(GC.add_k2_break_struct_node, {
    "blueprint": ABP_PATH, "graph": ev_g,
    "struct_path": "/Script/Engine.TransformTrajectorySample",
    "x": 4020, "y": 220, "target_path": ABP_PATH, "dry_run": False,
})["id"]
cr_ev = call_fn(ev_g, "/Script/Engine.Pawn", "GetControlRotation", 3540, 320)
ar_ev = call_fn(ev_g, "/Script/Engine.Actor", "K2_GetActorRotation", 3540, 420)
own_ev = call_fn(ev_g, "/Script/Engine.AnimInstance", "GetOwningComponent", 3540, 520)
sk_rot = call_fn(ev_g, "/Script/Engine.SceneComponent", "GetSocketRotation", 3740, 520, {"InSocketName": "root"})
b_rr = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BreakRotator", 3920, 520)
vis_y = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Add_DoubleDouble", 4080, 520, {"B": "90.0"})
vis_r = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "MakeRotator", 4240, 520, {"Pitch": "0.0", "Roll": "0.0"})
dr_vis = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "NormalizedDeltaRotator", 3740, 620)
b_dr_vis = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BreakRotator", 3940, 620)
b_cr = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BreakRotator", 3740, 320)
m_yr = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "MakeRotator", 3920, 320, {"Roll": "0.0", "Pitch": "0.0"})
c_quat = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Conv_RotatorToQuaternion", 4100, 320)
dr_ev = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "NormalizedDeltaRotator", 3740, 440)
b_dr = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BreakRotator", 3940, 440)
abs_dy = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Abs", 4120, 440)
gt_tip = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 4280, 440, {"B": "50.0"})
not_m = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Not_PreBool", 4280, 340)
# Insert ModifyBone(root, Additive ComponentSpace Translation=SlideRootTrans) before ComponentToLocal fed by Copy Bone
_ag_conns_ag = B.get_connections(ABP_PATH, "AnimGraph") or []
_c2l_in_ag = next((c for c in _ag_conns_ag if "Component To Local" in str(c.target_node_title) and "Copy Bone" in str(c.source_node_title)), None)
if _c2l_in_ag:
    _c2l_guid_ag = str(_c2l_in_ag.target_node_id)
    if _c2l_guid_ag:
        _mb_srt_ag = make_ag(ABP_PATH, "AnimGraph", "AnimGraphNode_ModifyBone", 2550, 120)
        _mb_srt_ag_nd = GL.find_graph_node(abp, "AnimGraph", _mb_srt_ag)
        _mb_s_ag = _mb_srt_ag_nd.get_editor_property("node")
        _mb_s_ag.import_text('(BoneToModify=(BoneName="root"),TranslationMode=BMM_Additive,RotationMode=BMM_Additive,ScaleMode=BMM_Ignore,TranslationSpace=BCS_ComponentSpace,RotationSpace=BCS_ComponentSpace,AlphaInputType=Float,bAlphaBoolEnabled=True,Alpha=1.000000)')
        _mb_srt_ag_nd.set_editor_property("node", _mb_s_ag)
        GL.reconstruct_node(_mb_srt_ag_nd)
        GL.bind_pin_to_variable(_mb_srt_ag_nd, "Translation", "SlideRootTrans")
        GL.bind_pin_to_variable(_mb_srt_ag_nd, "Rotation", "SlideSlopeRot")
        B.disconnect_pin(ABP_PATH, "AnimGraph", _c2l_guid_ag, "ComponentPose")
        jcall(GC.wire_anim_graph_pins, {
            "blueprint": ABP_PATH, "graph": "AnimGraph",
            "links": [
                {"source_id": str(_c2l_in_ag.source_node_id), "source_pin": str(_c2l_in_ag.source_pin_name), "target_id": _mb_srt_ag, "target_pin": "ComponentPose"},
                {"source_id": _mb_srt_ag, "source_pin": "Pose", "target_id": _c2l_guid_ag, "target_pin": "ComponentPose"},
            ],
            "target_path": ABP_PATH, "dry_run": False,
        })
not_air = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Not_PreBool", 4280, 260)
and_t1 = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 4440, 300)
g_aim_tip = vnode(ev_g, "bIsAiming", False, 4280, 500)
g_tip_prev = vnode(ev_g, "bIsTurnInPlace", False, 4280, 560)
or_tip_g1 = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 4440, 500)
or_tip_g2 = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 4560, 520)
and_tip0 = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 4540, 360)
and_tip = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 4700, 360)
and_ste = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 4440, 180)
g_csa = vnode(ev_g, "CurrentSelectedAnim", False, 4280, 120)
isv_csa = call_fn(ev_g, "/Script/Engine.KismetSystemLibrary", "IsValid", 4440, 120)
not_csa = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Not_PreBool", 6000, 340)
or_fp_dis = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 6080, 340)
sel_mmb_g = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 4440, 260, {"A": "0.32", "B": "0.22"})
g_sl_mmb = vnode(ev_g, "bIsSliding", False, 4440, 340)
g_exsl_mmb = vnode(ev_g, "bJustExitedSlide", False, 4440, 380)
or_sl_mmb = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 4490, 360)
g_ssr_mmb = vnode(ev_g, "SlideSlopeRot", False, 4440, 420)
br_ssr_mmb = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BreakRotator", 4480, 420)
is_dn_mmb = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 4520, 420, {"B": "5.0"})
sel_mmb_slp = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 4500, 260, {"A": "0.40", "B": "0.40"})
sel_mmb_sl = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 4540, 260)
bv_vz = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BreakVector", 4440, 400)
gt_vz100 = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 4520, 400, {"B": "100.0"})
sel_mmb_air = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 4600, 340, {"A": "0.05", "B": "0.18"})
sel_mmb = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 4600, 180)
g_sbt_cur = vnode(ev_g, "StanceBlendTimer", False, 3840, 960)
sbt_mv_trig = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 4120, 900)
sbt_sub = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 3980, 960)
sbt_fmax = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "FMax", 4100, 960, {"B": "0.0"})
sbt_sel_t = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 4240, 960, {"A": "0.30"})
sbt_sel_f = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 4360, 960, {"A": "0.0"})
s_sbt = vnode(ev_g, "StanceBlendTimer", True, 4340, -120)
sbt_gt0 = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 4480, 960, {"B": "0.0"})
sbt_not_as = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Not_PreBool", 4480, 1020)
sbt_use = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 4600, 960)
sel_mmb_sbt = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 4680, 180, {"A": "0.45"})
sel_mmb_0 = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 4760, 180, {"B": "0.0"})
sel_mmb_tele = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 4840, 180, {"A": "0.0"})
sel_hl = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 4600, 80, {"A": "0.10", "B": "0.10"})
sel_hl_sbt = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 4660, 40, {"A": "0.20"})
sel_hl_tele = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 4720, 80, {"A": "0.0"})

s_df = vnode(ev_g, "DesiredFacing", True, 3760, 0)
s_tip = vnode(ev_g, "bIsTurnInPlace", True, 4000, 0)
s_ste = vnode(ev_g, "bSteeringEnabled", True, 4240, 0)
s_mmb = vnode(ev_g, "MMBlendTime", True, 4480, 0)
s_hl = vnode(ev_g, "OffsetRootTranslationHalflife", True, 4720, 0)
# AimPitch/AimYaw & AimSpineRot (distributed across spine_02..04, strictly ABOVE spine_01!)
clamp_p = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "FClamp", 4080, 560, {"Min": "-75.0", "Max": "75.0"})
clamp_y = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "FClamp", 4080, 640, {"Min": "-135.0", "Max": "135.0"})
g_ay_cur = vnode(ev_g, "AimYaw", False, 4080, 720)
g_dt_ay = vnode(ev_g, "CachedDeltaTime", False, 4080, 780)
fin_ay = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "FInterpTo", 4240, 700, {"InterpSpeed": "16.0"})
map_ao = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "MapRangeClamped", 4280, 560, {"InRangeA": "-90.0", "InRangeB": "90.0", "OutRangeA": "1.0", "OutRangeB": "0.0"})
div_p = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Divide_DoubleDouble", 4280, 640, {"B": str(-float(max(1, len(UPPER_SPINE_BONES))) * 1.5)})
div_y = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Divide_DoubleDouble", 4280, 720, {"B": str(round(float(max(1, len(UPPER_SPINE_BONES))) * 1.15, 2))})
# In UE ComponentSpace on Y-forward mannequin, Pitch bends around X (Roll slot in FRotator), Yaw around Z!
mk_sr = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "MakeRotator", 4480, 640, {"Pitch": "0.0"})
s_ap = vnode(ev_g, "AimPitch", True, 4960, 0)
s_ay = vnode(ev_g, "AimYaw", True, 5200, 0)
s_asw = vnode(ev_g, "AimSweepValue", True, 5440, 0)
s_asr = vnode(ev_g, "AimSpineRot", True, 5680, 0)
g_ai = vnode(ev_g, "bIsAiming", False, 5680, 180)
g_trv = vnode(ev_g, "bDoingTraversal", False, 5680, 260)
is_slt = call_fn(ev_g, "/Script/Engine.AnimInstance", "IsSlotActive", 5680, 340, {"SlotNodeName": "DefaultSlot"})
g_sl = vnode(ev_g, "bIsSliding", False, 5680, 420)
or_ts = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 5840, 300)
or_ts2 = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 5840, 380)
or_air_t = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 6000, 260)
or_rel_t = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 6160, 220)
sel_aa_n = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 5840, 180, {"A": "1.0", "B": "0.0"})
sel_aa = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 6020, 120, {"A": "0.0", "B": "1.0"})
g_aa_cur = vnode(ev_g, "AimAlpha", False, 5920, 80)
fit_aa = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "FInterpTo", 6080, 60, {"InterpSpeed": "12.0"})
s_aa = vnode(ev_g, "AimAlpha", True, 5920, 0)
mul_n1p = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Multiply_DoubleDouble", 4280, 760, {"B": "-0.13"})
mul_n1y = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Multiply_DoubleDouble", 4280, 800, {"B": "0.58"})
mk_n1r = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "MakeRotator", 4480, 780, {"Pitch": "0.0"})
mul_n2p = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Multiply_DoubleDouble", 4280, 840, {"B": "-0.33"})
mul_n2y = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Multiply_DoubleDouble", 4280, 880, {"B": "0.28"})
mk_n2r = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "MakeRotator", 4480, 860, {"Pitch": "0.0"})
mul_hp = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Multiply_DoubleDouble", 4280, 920, {"B": "-0.34"})
mul_hy = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Multiply_DoubleDouble", 4280, 960, {"B": "0.30"})
mk_hr = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "MakeRotator", 4480, 940, {"Pitch": "0.0"})
sel_ha_n = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 5840, 420, {"A": "0.85", "B": "0.62"})
sel_ha = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 6020, 420, {"A": "0.0"})
ao_abs_y = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Abs", 5540, 520)
ao_in_fov = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "LessEqual_DoubleDouble", 5660, 520, {"B": "115.0"})
ao_in_fov_m = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 5740, 560)
ao_fov_or1 = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 5860, 520)
ao_fov_ok = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 5980, 520)
ao_g_strf = vnode(ev_g, "bWantsToStrafe", False, 5540, 620)
ao_rot_ok = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 5680, 620)
ao_g_rg = vnode(ev_g, "bIsRagdoll", False, 5680, 700)
ao_or_air_rg = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 5820, 700)
ao_not_air = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Not_PreBool", 5960, 700)
ao_en0 = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 6080, 620)
ao_en = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 6200, 560)
ao_dis = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Not_PreBool", 6320, 560)
fl_msh = vnode(ev_g, "Mesh", False, 5540, 820, class_path="/Script/Engine.Character")
fl_pvel = call_fn(ev_g, "/Script/Engine.PrimitiveComponent", "GetPhysicsLinearVelocity", 5720, 820, {"BoneName": "root"})
fl_vsz = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "VSize", 5920, 820)
fl_mr = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "MapRangeClamped", 6080, 820, {"InRangeA": "0.0", "InRangeB": "1000.0", "OutRangeA": "0.0", "OutRangeB": "1.0"})
s_flr = vnode(ev_g, "FlailRate", True, 6100, -160)
s_n1r = vnode(ev_g, "AimNeck01Rot", True, 5600, -160)
s_n2r = vnode(ev_g, "AimNeck02Rot", True, 5720, -160)
s_hr = vnode(ev_g, "AimHeadRot", True, 5840, -160)
s_ha = vnode(ev_g, "AimHeadAlpha", True, 6040, -160)
g_hik = vnode(ev_g, "bUseHandIK_L", False, 5920, 180)
sel_hik = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 6080, 180, {"A": "1.0", "B": "0.0"})
s_hik = vnode(ev_g, "HandIK_Left_Alpha", True, 6160, 0)
g_sle_cur = vnode(ev_g, "SlideElapsed", False, 6100, 320)
add_sle = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Add_DoubleDouble", 6220, 320)
sel_sle = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 6340, 320, {"B": "0.0"})
s_sle = vnode(ev_g, "SlideElapsed", True, 6280, 0)
lt_sle = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Less_DoubleDouble", 6340, 420, {"B": "0.35"})
and_sbe = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 6480, 400)
s_sbe = vnode(ev_g, "bSlideEntry", True, 6460, 0)
not_air_t_sw = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Not_PreBool", 6020, 260)
and_swa_g = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 6090, 260)
sel_swa = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 6160, 260, {"A": "1.0", "B": "0.0"})
sel_fpa = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 6160, 340, {"A": "0.0", "B": "1.0"})
g_fpt_cur = vnode(ev_g, "FootPlacementTeleportTimer", False, 6160, 580)
fpt_sub = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 6260, 580)
fpt_max = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "FMax", 6360, 580, {"B": "0.0"})
fpt_sel = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 6460, 580, {"A": "0.22"})
fpt_gt0 = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 6560, 580, {"B": "0.0"})
or_fpt_trv = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 6660, 580)
sel_swa_tele = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 6260, 200, {"A": "0.0"})
sel_fpa_tele = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 6260, 420, {"A": "0.0"})
g_swa_cur = vnode(ev_g, "StrideWarpingAlpha", False, 6160, 420)
g_fpa_cur = vnode(ev_g, "FootPlacementAlpha", False, 6160, 500)
fit_swa = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "FInterpTo", 6260, 260, {"InterpSpeed": "18.0"})
fit_fpa = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "FInterpTo", 6260, 340, {"InterpSpeed": "18.0"})
s_swa = vnode(ev_g, "StrideWarpingAlpha", True, 6360, -80)
s_fpa = vnode(ev_g, "FootPlacementAlpha", True, 6360, 40)
orb_enum = getattr(unreal, "OffsetRootBoneMode", None)
br_orb_t = spawn_key(ev_g, "NODE K2Node_IfThenElse", 6400, 0)
br_orb_r = spawn_key(ev_g, "NODE K2Node_IfThenElse", 6860, 0)
br_orb_rm_mv = spawn_key(ev_g, "NODE K2Node_IfThenElse", 6980, 120)
s_tm_r = vnode(ev_g, "OffsetRootTranslationMode", True, 6620, 80, {"OffsetRootTranslationMode": orb_enum.RELEASE.name if orb_enum and hasattr(orb_enum, "RELEASE") else "Release"})
s_tm_i = vnode(ev_g, "OffsetRootTranslationMode", True, 6620, -60, {"OffsetRootTranslationMode": orb_enum.INTERPOLATE.name if orb_enum and hasattr(orb_enum, "INTERPOLATE") else "Interpolate"})
s_rm_r = vnode(ev_g, "OffsetRootRotationMode", True, 7100, 80, {"OffsetRootRotationMode": orb_enum.RELEASE.name if orb_enum and hasattr(orb_enum, "RELEASE") else "Release"})
s_rm_a = vnode(ev_g, "OffsetRootRotationMode", True, 7100, -60, {"OffsetRootRotationMode": orb_enum.ACCUMULATE.name if orb_enum and hasattr(orb_enum, "ACCUMULATE") else "Accumulate"})
s_rm_i = vnode(ev_g, "OffsetRootRotationMode", True, 7100, 200, {"OffsetRootRotationMode": orb_enum.INTERPOLATE.name if orb_enum and hasattr(orb_enum, "INTERPOLATE") else "Interpolate"})
g_has_prev = vnode(ev_g, "bHasPrevActorPose", False, 7100, 260)
not_has_prev = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Not_PreBool", 7260, 260)
aloc_ev = call_fn(ev_g, "/Script/Engine.Actor", "K2_GetActorLocation", 7100, 340)
g_ploc = vnode(ev_g, "PrevActorLoc", False, 7100, 420)
sub_ploc = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Subtract_VectorVector", 7260, 380)
vsz_ploc = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "VSizeXY", 7420, 380)
vsz_vel_ev = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "VSizeXY", 7260, 440)
ev_dt_tele = vnode(ev_g, "CachedDeltaTime", False, 7100, 480)
ev_max_dt_t = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "FMax", 7260, 500, {"B": "0.001"})
mul_vdt_ev = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Multiply_DoubleDouble", 7420, 440)
sub_tele_ev = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 7520, 410)
gt_tele = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 7640, 380, {"B": "6.0"})
brk_dploc_z = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BreakVector", 7260, 560)
abs_dploc_z = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Abs", 7400, 560)
brk_vel_z = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BreakVector", 7260, 620)
abs_vel_z = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Abs", 7400, 620)
mul_vzdt = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Multiply_DoubleDouble", 7520, 620)
sub_tele_z = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 7620, 560)
gt_tele_z = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 7720, 560, {"B": "40.0"})
or_tele_xz = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 7720, 420)
b_ar_ev = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BreakRotator", 7100, 540)
or_rst1 = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 7900, 320)
or_rst2 = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 7880, 320)
br_ows = spawn_key(ev_g, "NODE K2Node_IfThenElse", 7240, 0)
s_ows_comp = vnode(ev_g, "OrientationWarpingSpace", True, 7280, -80, {"OrientationWarpingSpace": "ComponentTransform"})
s_ows_root = vnode(ev_g, "OrientationWarpingSpace", True, 7280, 80, {"OrientationWarpingSpace": "RootBoneTransform"})
s_fr_orb = vnode(ev_g, "bForceResetOffsetRoot", True, 7440, 0)
s_ploc = vnode(ev_g, "PrevActorLoc", True, 7600, 0)
s_pyaw = vnode(ev_g, "PrevActorYaw", True, 7820, 0)
s_fpt = vnode(ev_g, "FootPlacementTeleportTimer", True, 7940, 0)
g_gi_ev = vnode(ev_g, "GaitIndex", False, 8040, 140)
s_lgi_ev = vnode(ev_g, "LastGaitIndex", True, 8040, 0)
s_hpap = vnode(ev_g, "bHasPrevActorPose", True, 8260, 0, {"bHasPrevActorPose": "true"})

wire_k2(ev_g, ev_ent, "then", ev_cast, "execute")
wire_k2(ev_g, ev_own, "ReturnValue", ev_cast, "Object")
GL.reconstruct_node(GL.find_graph_node(abp, ev_g, ev_cast))
wire_k2(ev_g, ev_cast, "then", s_oc, "execute")
wire_k2(ev_g, ev_cast, "AsCharacter", s_oc, "OwnerCharacter")
wire_k2(ev_g, ev_cast, "AsCharacter", ev_vel, "self")
wire_k2(ev_g, ev_vel, "ReturnValue", ev_sp, "A")
wire_k2(ev_g, ev_cast, "AsCharacter", ev_xform, "self")
wire_k2(ev_g, s_oc, "then", s_vel, "execute")
wire_k2(ev_g, ev_vel, "ReturnValue", s_vel, "Velocity")
wire_k2(ev_g, s_vel, "then", s_spd, "execute")
wire_k2(ev_g, ev_sp, "ReturnValue", s_spd, "Speed2D")
wire_k2(ev_g, s_spd, "then", s_locspd, "execute")
wire_k2(ev_g, ev_sp, "ReturnValue", s_locspd, "LocomotionSpeed")
wire_k2(ev_g, s_locspd, "then", s_xf, "execute")
wire_k2(ev_g, ev_xform, "ReturnValue", s_xf, "CharacterTransform")
wire_k2(ev_g, s_xf, "then", s_vlf, "execute")
wire_k2(ev_g, ev_vel, "ReturnValue", s_vlf, "Velocity_LastFrame")
wire_k2(ev_g, ev_cast, "AsCharacter", g_cmc, "self")
wire_k2(ev_g, g_cmc, "CharacterMovement", f_air, "self")
wire_k2(ev_g, s_vlf, "then", s_air, "execute")
wire_k2(ev_g, f_air, "ReturnValue", s_air, "bIsInAir")
wire_k2(ev_g, ev_cast, "AsCharacter", g_cr, "self")
wire_k2(ev_g, s_air, "then", s_cr, "execute")
wire_k2(ev_g, g_cr, "bIsCrouched", s_cr, "bIsCrouching")
wire_k2(ev_g, ev_sp, "ReturnValue", gt_v, "A")
wire_k2(ev_g, s_cr, "then", s_hv, "execute")
wire_k2(ev_g, gt_v, "ReturnValue", s_hv, "bHasVelocity")
wire_k2(ev_g, g_tfv, "Trj_FutureVelocity", f_fsp, "A")
wire_k2(ev_g, s_hv, "then", s_fsp, "execute")
wire_k2(ev_g, f_fsp, "ReturnValue", s_fsp, "FutureSpeed2D")
wire_k2(ev_g, f_fsp, "ReturnValue", gt_f, "A")
wire_k2(ev_g, gt_v, "ReturnValue", and_m, "A")
wire_k2(ev_g, gt_f, "ReturnValue", and_m, "B")
wire_k2(ev_g, s_fsp, "then", s_mov, "execute")
wire_k2(ev_g, and_m, "ReturnValue", s_mov, "bIsMoving")
wire_k2(ev_g, f_fsp, "ReturnValue", sub_st, "A")
wire_k2(ev_g, ev_sp, "ReturnValue", sub_st, "B")
wire_k2(ev_g, ev_sp, "ReturnValue", lt_st_sp, "A")
wire_k2(ev_g, sub_st, "ReturnValue", ge_st, "A")
wire_k2(ev_g, and_m, "ReturnValue", and_st0, "A")
wire_k2(ev_g, ge_st, "ReturnValue", and_st0, "B")
wire_k2(ev_g, and_piv, "ReturnValue", not_piv_st, "A")
wire_k2(ev_g, not_piv_st, "ReturnValue", and_st1, "A")
wire_k2(ev_g, lt_st_sp, "ReturnValue", and_st1, "B")
wire_k2(ev_g, and_st0, "ReturnValue", and_st, "A")
wire_k2(ev_g, and_st1, "ReturnValue", and_st, "B")
wire_k2(ev_g, f_air, "ReturnValue", fi_ne_air, "A")
wire_k2(ev_g, g_wa, "bWasInAirLastFrame", fi_ne_air, "B")
wire_k2(ev_g, g_cr, "bIsCrouched", fi_ne_cr, "A")
wire_k2(ev_g, g_wc, "bWasCrouchingLastFrame", fi_ne_cr, "B")
wire_k2(ev_g, g_sl_mmb, "bIsSliding", fi_ne_sl, "A")
wire_k2(ev_g, g_wsl, "bWasSlidingLastFrame", fi_ne_sl, "B")
wire_k2(ev_g, and_m, "ReturnValue", fi_ne_mv, "A")
wire_k2(ev_g, g_wm, "bWasMovingLastFrame", fi_ne_mv, "B")
wire_k2(ev_g, g_gi_fi, "GaitIndex", fi_ne_gi, "A")
wire_k2(ev_g, g_lgi_fi, "LastGaitIndex", fi_ne_gi, "B")
wire_k2(ev_g, f_air, "ReturnValue", fi_not_air, "A")
wire_k2(ev_g, fi_ne_cr, "ReturnValue", fi_cr_gnd, "A")
wire_k2(ev_g, fi_not_air, "ReturnValue", fi_cr_gnd, "B")
wire_k2(ev_g, fi_ne_sl, "ReturnValue", fi_sl_ent, "A")
wire_k2(ev_g, g_sl_mmb, "bIsSliding", fi_sl_ent, "B")
wire_k2(ev_g, fi_sl_ent, "ReturnValue", fi_sl_gnd, "A")
wire_k2(ev_g, fi_not_air, "ReturnValue", fi_sl_gnd, "B")
wire_k2(ev_g, fi_ne_mv, "ReturnValue", fi_ne_mv_gnd, "A")
wire_k2(ev_g, fi_not_air, "ReturnValue", fi_ne_mv_gnd, "B")
wire_k2(ev_g, and_m, "ReturnValue", fi_mv_gnd, "A")
wire_k2(ev_g, fi_not_air, "ReturnValue", fi_mv_gnd, "B")
wire_k2(ev_g, fi_mv_gnd, "ReturnValue", fi_gait_chg, "A")
wire_k2(ev_g, fi_ne_gi, "ReturnValue", fi_gait_chg, "B")
wire_k2(ev_g, fi_cr_gnd, "ReturnValue", fi_or1, "A")
wire_k2(ev_g, fi_sl_gnd, "ReturnValue", fi_or1, "B")
wire_k2(ev_g, fi_ne_mv_gnd, "ReturnValue", fi_or2, "A")
wire_k2(ev_g, fi_gait_chg, "ReturnValue", fi_or2, "B")
wire_k2(ev_g, fi_or1, "ReturnValue", fi_or3, "A")
wire_k2(ev_g, fi_or2, "ReturnValue", fi_or3, "B")
wire_k2(ev_g, fi_ne_air, "ReturnValue", fi_or4, "A")
wire_k2(ev_g, g_trv, "bDoingTraversal", fi_or4, "B")
wire_k2(ev_g, fi_or3, "ReturnValue", fi_or5, "A")
wire_k2(ev_g, fi_or4, "ReturnValue", fi_or5, "B")
wire_k2(ev_g, fi_or5, "ReturnValue", fi_or6, "A")
wire_k2(ev_g, or_rst1, "ReturnValue", fi_or6, "B")
wire_k2(ev_g, s_mov, "then", s_st, "execute")
wire_k2(ev_g, and_st, "ReturnValue", s_st, "bIsStarting")
wire_k2(ev_g, s_st, "then", s_piv, "execute")
wire_k2(ev_g, ev_vel, "ReturnValue", c2d_v, "InVector")
wire_k2(ev_g, g_tfv, "Trj_FutureVelocity", c2d_fv, "InVector")
wire_k2(ev_g, c2d_v, "ReturnValue", n_v, "A")
wire_k2(ev_g, c2d_fv, "ReturnValue", n_fv, "A")
wire_k2(ev_g, n_v, "ReturnValue", dot_p, "A")
wire_k2(ev_g, n_fv, "ReturnValue", dot_p, "B")
wire_k2(ev_g, dot_p, "ReturnValue", lt_p, "A")
wire_k2(ev_g, ev_sp, "ReturnValue", gt_piv_sp, "A")
wire_k2(ev_g, and_m, "ReturnValue", and_piv0, "A")
wire_k2(ev_g, gt_piv_sp, "ReturnValue", and_piv0, "B")
wire_k2(ev_g, and_piv0, "ReturnValue", and_piv, "A")
wire_k2(ev_g, lt_p, "ReturnValue", and_piv, "B")
wire_k2(ev_g, and_piv, "ReturnValue", s_piv, "bIsPivoting")
wire_k2(ev_g, s_piv, "then", br_lnz, "execute")
wire_k2(ev_g, gt_v, "ReturnValue", br_lnz, "Condition")
wire_k2(ev_g, br_lnz, "then", s_lnz, "execute")
wire_k2(ev_g, ev_vel, "ReturnValue", s_lnz, "LastNonZeroVelocity")
wire_k2(ev_g, ev_cast, "AsCharacter", cr_ev, "self")
wire_k2(ev_g, ev_cast, "AsCharacter", ar_ev, "self")
wire_k2(ev_g, cr_ev, "ReturnValue", b_cr, "InRot")
wire_k2(ev_g, b_cr, "Yaw", m_yr, "Yaw")
wire_k2(ev_g, m_yr, "ReturnValue", c_quat, "InRot")
wire_k2(ev_g, cr_ev, "ReturnValue", dr_ev, "A")
wire_k2(ev_g, ar_ev, "ReturnValue", dr_ev, "B")
wire_k2(ev_g, dr_ev, "ReturnValue", b_dr, "InRot")
wire_k2(ev_g, own_ev, "ReturnValue", sk_rot, "self")
wire_k2(ev_g, sk_rot, "ReturnValue", b_rr, "InRot")
wire_k2(ev_g, b_rr, "Yaw", vis_y, "A")
wire_k2(ev_g, vis_y, "ReturnValue", vis_r, "Yaw")
wire_k2(ev_g, cr_ev, "ReturnValue", dr_vis, "A")
wire_k2(ev_g, vis_r, "ReturnValue", dr_vis, "B")
wire_k2(ev_g, dr_vis, "ReturnValue", b_dr_vis, "InRot")
wire_k2(ev_g, b_dr_vis, "Yaw", abs_dy, "A")
wire_k2(ev_g, abs_dy, "ReturnValue", gt_tip, "A")
wire_k2(ev_g, and_m, "ReturnValue", not_m, "A")
wire_k2(ev_g, f_air, "ReturnValue", not_air, "A")
wire_k2(ev_g, not_m, "ReturnValue", and_t1, "A")
wire_k2(ev_g, not_air, "ReturnValue", and_t1, "B")
wire_k2(ev_g, and_t1, "ReturnValue", and_tip0, "A")
wire_k2(ev_g, gt_tip, "ReturnValue", and_tip0, "B")
wire_k2(ev_g, g_aim_tip, "bIsAiming", or_tip_g1, "A")
wire_k2(ev_g, g_wm, "bWasMovingLastFrame", or_tip_g1, "B")
wire_k2(ev_g, or_tip_g1, "ReturnValue", or_tip_g2, "A")
wire_k2(ev_g, g_tip_prev, "bIsTurnInPlace", or_tip_g2, "B")
wire_k2(ev_g, and_tip0, "ReturnValue", and_tip, "A")
wire_k2(ev_g, or_tip_g2, "ReturnValue", and_tip, "B")
wire_k2(ev_g, and_m, "ReturnValue", and_ste, "A")
wire_k2(ev_g, not_air, "ReturnValue", and_ste, "B")
wire_k2(ev_g, and_m, "ReturnValue", sel_mmb_g, "bPickA")
wire_k2(ev_g, g_ssr_mmb, "SlideSlopeRot", br_ssr_mmb, "InRot")
wire_k2(ev_g, br_ssr_mmb, "Roll", is_dn_mmb, "A")
wire_k2(ev_g, is_dn_mmb, "ReturnValue", sel_mmb_slp, "bPickA")
wire_k2(ev_g, sel_mmb_slp, "ReturnValue", sel_mmb_sl, "A")
wire_k2(ev_g, g_sl_mmb, "bIsSliding", or_sl_mmb, "A")
wire_k2(ev_g, g_exsl_mmb, "bJustExitedSlide", or_sl_mmb, "B")
wire_k2(ev_g, or_sl_mmb, "ReturnValue", sel_mmb_sl, "bPickA")
wire_k2(ev_g, sel_mmb_g, "ReturnValue", sel_mmb_sl, "B")
wire_k2(ev_g, ev_vel, "ReturnValue", bv_vz, "InVec")
wire_k2(ev_g, bv_vz, "Z", gt_vz100, "A")
wire_k2(ev_g, gt_vz100, "ReturnValue", sel_mmb_air, "bPickA")
wire_k2(ev_g, f_air, "ReturnValue", sel_mmb, "bPickA")
wire_k2(ev_g, sel_mmb_air, "ReturnValue", sel_mmb, "A")
wire_k2(ev_g, sel_mmb_sl, "ReturnValue", sel_mmb, "B")
wire_k2(ev_g, g_csa, "CurrentSelectedAnim", isv_csa, "Object")
wire_k2(ev_g, isv_csa, "ReturnValue", sel_mmb_0, "bPickA")
wire_k2(ev_g, sel_mmb_sbt, "ReturnValue", sel_mmb_0, "A")
wire_k2(ev_g, isv_csa, "ReturnValue", not_csa, "A")
wire_k2(ev_g, and_m, "ReturnValue", sel_hl, "bPickA")
wire_k2(ev_g, g_sbt_cur, "StanceBlendTimer", sbt_sub, "A")
wire_k2(ev_g, g_dt_ay, "CachedDeltaTime", sbt_sub, "B")
wire_k2(ev_g, sbt_sub, "ReturnValue", sbt_fmax, "A")
wire_k2(ev_g, fi_ne_cr, "ReturnValue", sbt_mv_trig, "A")
wire_k2(ev_g, and_m, "ReturnValue", sbt_mv_trig, "B")
wire_k2(ev_g, fi_ne_cr, "ReturnValue", sbt_sel_t, "bPickA")
wire_k2(ev_g, sbt_fmax, "ReturnValue", sbt_sel_t, "B")
wire_k2(ev_g, or_rst1, "ReturnValue", sbt_sel_f, "bPickA")
wire_k2(ev_g, sbt_sel_t, "ReturnValue", sbt_sel_f, "B")
wire_k2(ev_g, sbt_sel_f, "ReturnValue", s_sbt, "StanceBlendTimer")
_ts_nd = GL.find_graph_node(abp, ev_g, ts_df)
_ts_pins = [str(s).split(":")[0] for s in GL.describe_pins(_ts_nd)] if _ts_nd else []
_ts_in_pin = next((p for p in _ts_pins if "Trajectory" in p and "Sample" not in p), "InTrajectory")
_ts_out_pin = next((p for p in _ts_pins if "Sample" in p or "ReturnValue" in p), "OutTrajectorySample")
_brk_ts_nd = GL.find_graph_node(abp, ev_g, brk_ts_df)
_brk_ts_pins = [str(s).split(":")[0] for s in GL.describe_pins(_brk_ts_nd)] if _brk_ts_nd else []
_brk_ts_in = next((p for p in _brk_ts_pins if "Sample" in p or "TransformTrajectory" in p), "TransformTrajectorySample")
wire_k2(ev_g, g_trj_df, "Trajectory", ts_df, _ts_in_pin)
wire_k2(ev_g, ts_df, _ts_out_pin, brk_ts_df, _brk_ts_in)
wire_k2(ev_g, br_lnz, "else", s_df, "execute")
wire_k2(ev_g, s_lnz, "then", s_df, "execute")
wire_k2(ev_g, brk_ts_df, "Facing", s_df, "DesiredFacing")
sh_not_mv = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Not_PreBool", 3840, 620)
sh_just_st = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 3980, 620)
sh_or_as = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 3980, 680)
sh_or_asa = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 4040, 680)
sh_not_as = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Not_PreBool", 4100, 680)
sh_trig = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 4220, 620)
sh_or_clr = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 4220, 680)
sh_g_cur = vnode(ev_g, "StopHoldTimer", False, 3840, 740)
sh_sub = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 3980, 740)
sh_fmax = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "FMax", 4100, 740, {"B": "0.0"})
sh_sel_t = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 4240, 740, {"A": "0.55"})
sh_sel_f = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 4360, 740, {"A": "0.0"})
s_sh_tm = vnode(ev_g, "StopHoldTimer", True, 4120, -120)
sth_g_cur = vnode(ev_g, "StartHoldTimer", False, 3840, 820)
sth_sub = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 3980, 820)
sth_fmax = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "FMax", 4100, 820, {"B": "0.0"})
sth_sel_t = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 4240, 820, {"A": "0.45"})
sth_sel_f = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 4360, 820, {"A": "0.0"})
sth_g_cr = vnode(ev_g, "bIsCrouching", False, 4240, 880)
sth_clr = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 4360, 880)
s_sth_tm = vnode(ev_g, "StartHoldTimer", True, 4240, -120)
wire_k2(ev_g, sth_g_cur, "StartHoldTimer", sth_sub, "A")
wire_k2(ev_g, g_dt_ay, "CachedDeltaTime", sth_sub, "B")
wire_k2(ev_g, sth_sub, "ReturnValue", sth_fmax, "A")
wire_k2(ev_g, and_st, "ReturnValue", sth_sel_t, "bPickA")
wire_k2(ev_g, sth_fmax, "ReturnValue", sth_sel_t, "B")
wire_k2(ev_g, sh_not_mv, "ReturnValue", sth_clr, "A")
wire_k2(ev_g, sth_g_cr, "bIsCrouching", sth_clr, "B")
sth_clr2 = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 4420, 880)
wire_k2(ev_g, sth_clr, "ReturnValue", sth_clr2, "A")
wire_k2(ev_g, or_rst1, "ReturnValue", sth_clr2, "B")
wire_k2(ev_g, sth_clr2, "ReturnValue", sth_sel_f, "bPickA")
wire_k2(ev_g, sth_sel_t, "ReturnValue", sth_sel_f, "B")
wire_k2(ev_g, sth_sel_f, "ReturnValue", s_sth_tm, "StartHoldTimer")
wire_k2(ev_g, and_m, "ReturnValue", sh_not_mv, "A")
wire_k2(ev_g, sh_not_mv, "ReturnValue", sh_just_st, "A")
wire_k2(ev_g, g_wm, "bWasMovingLastFrame", sh_just_st, "B")
wire_k2(ev_g, f_air, "ReturnValue", sh_or_as, "A")
wire_k2(ev_g, g_sl, "bIsSliding", sh_or_as, "B")
wire_k2(ev_g, sh_or_as, "ReturnValue", sh_or_asa, "A")
wire_k2(ev_g, g_aim_tip, "bIsAiming", sh_or_asa, "B")
wire_k2(ev_g, sh_or_asa, "ReturnValue", sh_not_as, "A")
wire_k2(ev_g, s_sbt, "Output_Get", sbt_gt0, "A")
wire_k2(ev_g, sh_or_as, "ReturnValue", sbt_not_as, "A")
wire_k2(ev_g, sbt_gt0, "ReturnValue", sbt_use, "A")
wire_k2(ev_g, sbt_not_as, "ReturnValue", sbt_use, "B")
wire_k2(ev_g, sbt_use, "ReturnValue", sel_mmb_sbt, "bPickA")
wire_k2(ev_g, sel_mmb, "ReturnValue", sel_mmb_sbt, "B")
wire_k2(ev_g, sbt_use, "ReturnValue", sel_hl_sbt, "bPickA")
wire_k2(ev_g, sel_hl, "ReturnValue", sel_hl_sbt, "B")
wire_k2(ev_g, or_rst1, "ReturnValue", sel_hl_tele, "bPickA")
wire_k2(ev_g, sel_hl_sbt, "ReturnValue", sel_hl_tele, "B")
wire_k2(ev_g, sh_just_st, "ReturnValue", sh_trig, "A")
wire_k2(ev_g, sh_not_as, "ReturnValue", sh_trig, "B")
wire_k2(ev_g, and_m, "ReturnValue", sh_or_clr, "A")
wire_k2(ev_g, sh_or_asa, "ReturnValue", sh_or_clr, "B")
wire_k2(ev_g, sh_g_cur, "StopHoldTimer", sh_sub, "A")
wire_k2(ev_g, g_dt_ay, "CachedDeltaTime", sh_sub, "B")
wire_k2(ev_g, sh_sub, "ReturnValue", sh_fmax, "A")
wire_k2(ev_g, sh_trig, "ReturnValue", sh_sel_t, "bPickA")
wire_k2(ev_g, sh_fmax, "ReturnValue", sh_sel_t, "B")
sh_or_clr2 = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 4420, 740)
wire_k2(ev_g, sh_or_clr, "ReturnValue", sh_or_clr2, "A")
wire_k2(ev_g, or_rst1, "ReturnValue", sh_or_clr2, "B")
wire_k2(ev_g, sh_or_clr2, "ReturnValue", sh_sel_f, "bPickA")
wire_k2(ev_g, sh_sel_t, "ReturnValue", sh_sel_f, "B")
wire_k2(ev_g, sh_sel_f, "ReturnValue", s_sh_tm, "StopHoldTimer")

wire_k2(ev_g, s_df, "then", s_tip, "execute")
wire_k2(ev_g, and_tip, "ReturnValue", s_tip, "bIsTurnInPlace")
wire_k2(ev_g, s_tip, "then", s_mm_fi, "execute")
wire_k2(ev_g, fi_or6, "ReturnValue", s_mm_fi, "bMMForceInterrupt")
wire_k2(ev_g, s_mm_fi, "then", s_sh_tm, "execute")
wire_k2(ev_g, s_sh_tm, "then", s_sth_tm, "execute")
wire_k2(ev_g, s_sth_tm, "then", s_sbt, "execute")
wire_k2(ev_g, s_sbt, "then", s_wm, "execute")
wire_k2(ev_g, and_m, "ReturnValue", s_wm, "bWasMovingLastFrame")
wire_k2(ev_g, s_wm, "then", s_wa, "execute")
wire_k2(ev_g, f_air, "ReturnValue", s_wa, "bWasInAirLastFrame")
wire_k2(ev_g, s_wa, "then", s_wc, "execute")
wire_k2(ev_g, g_cr, "bIsCrouched", s_wc, "bWasCrouchingLastFrame")
wire_k2(ev_g, s_wc, "then", s_wsl, "execute")
wire_k2(ev_g, g_sl_mmb, "bIsSliding", s_wsl, "bWasSlidingLastFrame")
wire_k2(ev_g, s_wsl, "then", s_ste, "execute")
wire_k2(ev_g, and_ste, "ReturnValue", s_ste, "bSteeringEnabled")
wire_k2(ev_g, s_ste, "then", s_mmb, "execute")
wire_k2(ev_g, or_rst1, "ReturnValue", sel_mmb_tele, "bPickA")
wire_k2(ev_g, sel_mmb_0, "ReturnValue", sel_mmb_tele, "B")
wire_k2(ev_g, sel_mmb_tele, "ReturnValue", s_mmb, "MMBlendTime")
wire_k2(ev_g, s_mmb, "then", s_hl, "execute")
wire_k2(ev_g, sel_hl_tele, "ReturnValue", s_hl, "OffsetRootTranslationHalflife")
wire_k2(ev_g, b_dr, "Pitch", clamp_p, "Value")
wire_k2(ev_g, b_dr_vis, "Yaw", clamp_y, "Value")
wire_k2(ev_g, g_ay_cur, "AimYaw", fin_ay, "Current")
wire_k2(ev_g, clamp_y, "ReturnValue", fin_ay, "Target")
wire_k2(ev_g, g_dt_ay, "CachedDeltaTime", fin_ay, "DeltaTime")
wire_k2(ev_g, clamp_p, "ReturnValue", map_ao, "Value")
wire_k2(ev_g, clamp_p, "ReturnValue", div_p, "A")
wire_k2(ev_g, s_ay, "Output_Get", div_y, "A")
wire_k2(ev_g, div_p, "ReturnValue", mk_sr, "Roll")
wire_k2(ev_g, div_y, "ReturnValue", mk_sr, "Yaw")
wire_k2(ev_g, s_hl, "then", s_ap, "execute")
wire_k2(ev_g, clamp_p, "ReturnValue", s_ap, "AimPitch")
wire_k2(ev_g, s_ap, "then", s_ay, "execute")
wire_k2(ev_g, fin_ay, "ReturnValue", s_ay, "AimYaw")
wire_k2(ev_g, s_ay, "then", s_asw, "execute")
wire_k2(ev_g, map_ao, "ReturnValue", s_asw, "AimSweepValue")
wire_k2(ev_g, s_asw, "then", s_aa, "execute")
wire_k2(ev_g, g_trv, "bDoingTraversal", or_ts, "A")
wire_k2(ev_g, is_slt, "ReturnValue", or_ts, "B")
wire_k2(ev_g, or_ts, "ReturnValue", or_ts2, "A")
wire_k2(ev_g, g_sl, "bIsSliding", or_ts2, "B")
wire_k2(ev_g, f_air, "ReturnValue", or_air_t, "A")
wire_k2(ev_g, or_ts2, "ReturnValue", or_air_t, "B")
wire_k2(ev_g, not_m, "ReturnValue", or_rel_t, "A")
wire_k2(ev_g, ao_or_air_rg, "ReturnValue", or_rel_t, "B")
wire_k2(ev_g, s_ay, "Output_Get", ao_abs_y, "A")
wire_k2(ev_g, ao_abs_y, "ReturnValue", ao_in_fov, "A")
wire_k2(ev_g, ao_in_fov, "ReturnValue", ao_in_fov_m, "A")
wire_k2(ev_g, not_m, "ReturnValue", ao_in_fov_m, "B")
wire_k2(ev_g, ao_in_fov_m, "ReturnValue", ao_fov_or1, "A")
wire_k2(ev_g, g_ai, "bIsAiming", ao_fov_or1, "B")
wire_k2(ev_g, ao_fov_or1, "ReturnValue", ao_fov_ok, "A")
wire_k2(ev_g, ao_fov_or1, "ReturnValue", ao_fov_ok, "B")
wire_k2(ev_g, ao_g_strf, "bWantsToStrafe", ao_rot_ok, "A")
wire_k2(ev_g, g_ai, "bIsAiming", ao_rot_ok, "B")
wire_k2(ev_g, or_air_t, "ReturnValue", ao_or_air_rg, "A")
wire_k2(ev_g, ao_g_rg, "bIsRagdoll", ao_or_air_rg, "B")
wire_k2(ev_g, ao_or_air_rg, "ReturnValue", ao_not_air, "A")
wire_k2(ev_g, ao_not_air, "ReturnValue", ao_en0, "A")
wire_k2(ev_g, ao_rot_ok, "ReturnValue", ao_en0, "B")
wire_k2(ev_g, ao_en0, "ReturnValue", ao_en, "A")
wire_k2(ev_g, ao_fov_ok, "ReturnValue", ao_en, "B")
wire_k2(ev_g, ao_en, "ReturnValue", ao_dis, "A")
wire_k2(ev_g, g_ai, "bIsAiming", sel_aa_n, "bPickA")
wire_k2(ev_g, ao_dis, "ReturnValue", sel_aa, "bPickA")
wire_k2(ev_g, g_aa_cur, "AimAlpha", fit_aa, "Current")
wire_k2(ev_g, sel_aa, "ReturnValue", fit_aa, "Target")
wire_k2(ev_g, g_dt_ay, "CachedDeltaTime", fit_aa, "DeltaTime")
wire_k2(ev_g, ev_cast, "AsCharacter", fl_msh, "self")
wire_k2(ev_g, fl_msh, "Mesh", fl_pvel, "self")
wire_k2(ev_g, fl_pvel, "ReturnValue", fl_vsz, "A")
wire_k2(ev_g, fl_vsz, "ReturnValue", fl_mr, "Value")
wire_k2(ev_g, fit_aa, "ReturnValue", s_aa, "AimAlpha")
wire_k2(ev_g, g_hik, "bUseHandIK_L", sel_hik, "bPickA")
wire_k2(ev_g, ao_or_air_rg, "ReturnValue", not_air_t_sw, "A")
wire_k2(ev_g, and_m, "ReturnValue", and_swa_g, "A")
wire_k2(ev_g, not_air_t_sw, "ReturnValue", and_swa_g, "B")
wire_k2(ev_g, and_swa_g, "ReturnValue", sel_swa, "bPickA")
wire_k2(ev_g, ao_or_air_rg, "ReturnValue", or_fp_dis, "A")
wire_k2(ev_g, not_csa, "ReturnValue", or_fp_dis, "B")
wire_k2(ev_g, or_fp_dis, "ReturnValue", sel_fpa, "bPickA")
wire_k2(ev_g, s_aa, "then", fl_pvel, "execute")
wire_k2(ev_g, fl_pvel, "then", s_flr, "execute")
wire_k2(ev_g, fl_mr, "ReturnValue", s_flr, "FlailRate")
wire_k2(ev_g, s_flr, "then", s_hik, "execute")
wire_k2(ev_g, sel_hik, "ReturnValue", s_hik, "HandIK_Left_Alpha")
wire_k2(ev_g, g_sle_cur, "SlideElapsed", add_sle, "A")
wire_k2(ev_g, g_dt_ay, "CachedDeltaTime", add_sle, "B")
wire_k2(ev_g, g_sl, "bIsSliding", sel_sle, "bPickA")
wire_k2(ev_g, add_sle, "ReturnValue", sel_sle, "A")
map_srt_up_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "MapRangeClamped", 6140, 480, {"InRangeA": "0.12", "InRangeB": "0.20", "OutRangeA": "0.0", "OutRangeB": "0.030"})
map_srt_dn_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "MapRangeClamped", 6140, 580, {"InRangeA": "0.24", "InRangeB": "0.36", "OutRangeA": "0.0", "OutRangeB": "0.035"})
map_srt_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 6260, 520)
map_dn_ramp_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "MapRangeClamped", 6140, 660, {"InRangeA": "0.08", "InRangeB": "0.15", "OutRangeA": "0.0", "OutRangeB": "0.025"})
add_dn_k_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Add_DoubleDouble", 6260, 580)
brk_ssr_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BreakRotator", 6260, 620)
abs_ssr_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Abs", 6320, 620)
is_up_ssr_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Less_DoubleDouble", 6260, 680, {"B": "0.0"})
sel_slp_k_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 6320, 740, {"B": "0.075"})
mul_ssr_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Multiply_DoubleDouble", 6400, 680)
map_sw_up_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "MapRangeClamped", 6140, 760, {"InRangeA": "0.00", "InRangeB": "0.12", "OutRangeA": "4.5", "OutRangeB": "7.5"})
map_sw_dn_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "MapRangeClamped", 6140, 840, {"InRangeA": "0.26", "InRangeB": "0.36", "OutRangeA": "0.0", "OutRangeB": "4.2"})
sub_sw_srt_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 6260, 800)
map_fl_up_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "MapRangeClamped", 6140, 920, {"InRangeA": "0.00", "InRangeB": "0.14", "OutRangeA": "5.0", "OutRangeB": "10.5"})
map_fl_dn_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "MapRangeClamped", 6140, 1000, {"InRangeA": "0.20", "InRangeB": "0.27", "OutRangeA": "0.0", "OutRangeB": "10.5"})
sub_fl_srt_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 6260, 960)
map_dn_up2_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "MapRangeClamped", 6140, 1080, {"InRangeA": "0.085", "InRangeB": "0.135", "OutRangeA": "0.0", "OutRangeB": "11.5"})
map_dn_dn2_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "MapRangeClamped", 6140, 1160, {"InRangeA": "0.215", "InRangeB": "0.285", "OutRangeA": "0.0", "OutRangeB": "11.5"})
sub_dn_srt2_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 6260, 1120)
map_dn_tick0_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "MapRangeClamped", 6140, 1240, {"InRangeA": "0.00", "InRangeB": "0.100", "OutRangeA": "4.5", "OutRangeB": "0.0"})
add_dn_tick0_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Add_DoubleDouble", 6340, 1120)
is_up_real_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Less_DoubleDouble", 6340, 860, {"B": "-5.0"})
is_up_vz_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Less_DoubleDouble", 6340, 900, {"B": "-0.15"})
is_up_any_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 6380, 880)
is_fl_ssr_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Less_DoubleDouble", 6340, 960, {"B": "5.0"})
is_dn_dot_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 6340, 1020, {"B": "0.15"})
is_not_dn_dot_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Not_PreBool", 6380, 1020)
is_fl_any_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 6400, 980)
sel_fl_dn_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 6420, 960)
sel_sw_reg_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 6420, 800)
add_sw_srt_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Add_DoubleDouble", 6500, 780)
sel_srt_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 6380, 520, {"B": "0.0"})
mk_srt_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "MakeVector", 6500, 520, {"X": "0.0", "Y": "0.0"})
s_srt_ag = vnode(ev_g, "SlideRootTrans", True, 6160, 0)
wire_k2(ev_g, sel_sle, "ReturnValue", map_srt_up_ag, "Value")
wire_k2(ev_g, sel_sle, "ReturnValue", map_srt_dn_ag, "Value")
wire_k2(ev_g, sel_sle, "ReturnValue", map_dn_ramp_ag, "Value")
wire_k2(ev_g, sel_sle, "ReturnValue", map_sw_up_ag, "Value")
wire_k2(ev_g, sel_sle, "ReturnValue", map_sw_dn_ag, "Value")
wire_k2(ev_g, sel_sle, "ReturnValue", map_fl_up_ag, "Value")
wire_k2(ev_g, sel_sle, "ReturnValue", map_fl_dn_ag, "Value")
wire_k2(ev_g, sel_sle, "ReturnValue", map_dn_up2_ag, "Value")
wire_k2(ev_g, sel_sle, "ReturnValue", map_dn_dn2_ag, "Value")
wire_k2(ev_g, sel_sle, "ReturnValue", map_dn_tick0_ag, "Value")
wire_k2(ev_g, map_sw_up_ag, "ReturnValue", sub_sw_srt_ag, "A")
wire_k2(ev_g, map_sw_dn_ag, "ReturnValue", sub_sw_srt_ag, "B")
wire_k2(ev_g, map_fl_up_ag, "ReturnValue", sub_fl_srt_ag, "A")
wire_k2(ev_g, map_fl_dn_ag, "ReturnValue", sub_fl_srt_ag, "B")
wire_k2(ev_g, map_dn_up2_ag, "ReturnValue", sub_dn_srt2_ag, "A")
wire_k2(ev_g, map_dn_dn2_ag, "ReturnValue", sub_dn_srt2_ag, "B")
wire_k2(ev_g, sub_dn_srt2_ag, "ReturnValue", add_dn_tick0_ag, "A")
wire_k2(ev_g, map_dn_tick0_ag, "ReturnValue", add_dn_tick0_ag, "B")
wire_k2(ev_g, abs_ssr_ag, "ReturnValue", is_fl_ssr_ag, "A")
wire_k2(ev_g, is_dn_dot_ag, "ReturnValue", is_not_dn_dot_ag, "A")
wire_k2(ev_g, is_fl_ssr_ag, "ReturnValue", is_fl_any_ag, "A")
wire_k2(ev_g, is_not_dn_dot_ag, "ReturnValue", is_fl_any_ag, "B")
wire_k2(ev_g, is_fl_any_ag, "ReturnValue", sel_fl_dn_ag, "bPickA")
wire_k2(ev_g, sub_fl_srt_ag, "ReturnValue", sel_fl_dn_ag, "A")
wire_k2(ev_g, add_dn_tick0_ag, "ReturnValue", sel_fl_dn_ag, "B")
wire_k2(ev_g, brk_ssr_ag, "Roll", is_up_real_ag, "A")
wire_k2(ev_g, is_up_real_ag, "ReturnValue", is_up_any_ag, "A")
wire_k2(ev_g, is_up_vz_ag, "ReturnValue", is_up_any_ag, "B")
wire_k2(ev_g, is_up_any_ag, "ReturnValue", sel_sw_reg_ag, "bPickA")
wire_k2(ev_g, sub_sw_srt_ag, "ReturnValue", sel_sw_reg_ag, "A")
wire_k2(ev_g, sel_fl_dn_ag, "ReturnValue", sel_sw_reg_ag, "B")
wire_k2(ev_g, map_srt_up_ag, "ReturnValue", map_srt_ag, "A")
wire_k2(ev_g, map_srt_dn_ag, "ReturnValue", map_srt_ag, "B")
wire_k2(ev_g, map_srt_ag, "ReturnValue", add_dn_k_ag, "A")
wire_k2(ev_g, map_dn_ramp_ag, "ReturnValue", add_dn_k_ag, "B")
wire_k2(ev_g, add_dn_k_ag, "ReturnValue", sel_slp_k_ag, "A")
wire_k2(ev_g, g_sl, "bIsSliding", sel_srt_ag, "bPickA")
wire_k2(ev_g, mul_ssr_ag, "ReturnValue", add_sw_srt_ag, "A")
wire_k2(ev_g, sel_sw_reg_ag, "ReturnValue", add_sw_srt_ag, "B")
wire_k2(ev_g, add_sw_srt_ag, "ReturnValue", sel_srt_ag, "A")
wire_k2(ev_g, sel_srt_ag, "ReturnValue", mk_srt_ag, "Z")
wire_k2(ev_g, mk_srt_ag, "ReturnValue", s_srt_ag, "SlideRootTrans")
g_ssr_cur_ag = vnode(ev_g, "SlideSlopeRot", False, 6160, 720)
wire_k2(ev_g, g_ssr_cur_ag, "SlideSlopeRot", brk_ssr_ag, "InRot")
wire_k2(ev_g, brk_ssr_ag, "Roll", abs_ssr_ag, "A")
wire_k2(ev_g, brk_ssr_ag, "Roll", is_up_ssr_ag, "A")
wire_k2(ev_g, is_up_ssr_ag, "ReturnValue", sel_slp_k_ag, "bPickA")
wire_k2(ev_g, abs_ssr_ag, "ReturnValue", mul_ssr_ag, "A")
wire_k2(ev_g, sel_slp_k_ag, "ReturnValue", mul_ssr_ag, "B")
aloc_sl_ag = call_fn(ev_g, "/Script/Engine.Actor", "K2_GetActorLocation", 6160, 800)
afwd_sl_ag = call_fn(ev_g, "/Script/Engine.Actor", "GetActorForwardVector", 6160, 880)
add_up_sl_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Add_VectorVector", 6280, 800, {"B": "0.0,0.0,50.0"})
add_dn_sl_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Add_VectorVector", 6280, 880, {"B": "0.0,0.0,-150.0"})
lt_sl_ag = call_fn(ev_g, "/Script/Engine.KismetSystemLibrary", "LineTraceSingle", 6420, 800, {"TraceChannel": "TraceTypeQuery1", "bTraceComplex": "false", "bIgnoreSelf": "true"})
bh_sl_ag = call_fn(ev_g, "/Script/Engine.GameplayStatics", "BreakHitResult", 6580, 840)
dot_sl_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "Dot_VectorVector", 6740, 820)
bn_sl_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BreakVector", 6740, 900)
atan_sl_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "DegAtan2", 6900, 860)
clmp_sl_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "FClamp", 7040, 860, {"Min": "-30.0", "Max": "22.0"})
and_slh_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 7040, 760)
sel_sl_ang_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 7180, 800, {"B": "0.0"})
mk_ssr_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "MakeRotator", 7320, 800, {"Pitch": "0.0", "Yaw": "0.0"})
rit_ssr_ag = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "RInterpTo", 7460, 800, {"InterpSpeed": "22.0"})
s_ssr_ag = vnode(ev_g, "SlideSlopeRot", True, 6320, 0)
wire_k2(ev_g, ev_cast, "AsCharacter", aloc_sl_ag, "self")
wire_k2(ev_g, ev_cast, "AsCharacter", afwd_sl_ag, "self")
wire_k2(ev_g, aloc_sl_ag, "ReturnValue", add_up_sl_ag, "A")
wire_k2(ev_g, aloc_sl_ag, "ReturnValue", add_dn_sl_ag, "A")
wire_k2(ev_g, add_up_sl_ag, "ReturnValue", lt_sl_ag, "Start")
wire_k2(ev_g, add_dn_sl_ag, "ReturnValue", lt_sl_ag, "End")
wire_k2(ev_g, lt_sl_ag, "OutHit", bh_sl_ag, "Hit")
wire_k2(ev_g, bh_sl_ag, "ImpactNormal", dot_sl_ag, "A")
wire_k2(ev_g, afwd_sl_ag, "ReturnValue", dot_sl_ag, "B")
wire_k2(ev_g, dot_sl_ag, "ReturnValue", is_dn_dot_ag, "A")
wire_k2(ev_g, dot_sl_ag, "ReturnValue", is_up_vz_ag, "A")
wire_k2(ev_g, bh_sl_ag, "ImpactNormal", bn_sl_ag, "InVec")
wire_k2(ev_g, dot_sl_ag, "ReturnValue", atan_sl_ag, "Y")
wire_k2(ev_g, bn_sl_ag, "Z", atan_sl_ag, "X")
wire_k2(ev_g, atan_sl_ag, "ReturnValue", clmp_sl_ag, "Value")
wire_k2(ev_g, lt_sl_ag, "ReturnValue", and_slh_ag, "A")
wire_k2(ev_g, g_sl, "bIsSliding", and_slh_ag, "B")
wire_k2(ev_g, and_slh_ag, "ReturnValue", sel_sl_ang_ag, "bPickA")
wire_k2(ev_g, clmp_sl_ag, "ReturnValue", sel_sl_ang_ag, "A")
wire_k2(ev_g, sel_sl_ang_ag, "ReturnValue", mk_ssr_ag, "Roll")
wire_k2(ev_g, g_ssr_cur_ag, "SlideSlopeRot", rit_ssr_ag, "Current")
wire_k2(ev_g, mk_ssr_ag, "ReturnValue", rit_ssr_ag, "Target")
wire_k2(ev_g, g_dt_ay, "CachedDeltaTime", rit_ssr_ag, "DeltaTime")
wire_k2(ev_g, rit_ssr_ag, "ReturnValue", s_ssr_ag, "SlideSlopeRot")
wire_k2(ev_g, s_hik, "then", lt_sl_ag, "execute")
wire_k2(ev_g, lt_sl_ag, "then", s_srt_ag, "execute")
wire_k2(ev_g, s_srt_ag, "then", s_ssr_ag, "execute")
wire_k2(ev_g, s_ssr_ag, "then", s_sle, "execute")
wire_k2(ev_g, sel_sle, "ReturnValue", s_sle, "SlideElapsed")
wire_k2(ev_g, s_sle, "Output_Get", lt_sle, "A")
wire_k2(ev_g, g_sl, "bIsSliding", and_sbe, "A")
wire_k2(ev_g, lt_sle, "ReturnValue", and_sbe, "B")
wire_k2(ev_g, s_sle, "then", s_sbe, "execute")
wire_k2(ev_g, and_sbe, "ReturnValue", s_sbe, "bSlideEntry")
wire_k2(ev_g, g_fpt_cur, "FootPlacementTeleportTimer", fpt_sub, "A")
wire_k2(ev_g, ev_max_dt_t, "ReturnValue", fpt_sub, "B")
wire_k2(ev_g, fpt_sub, "ReturnValue", fpt_max, "A")
wire_k2(ev_g, or_rst1, "ReturnValue", fpt_sel, "bPickA")
wire_k2(ev_g, fpt_max, "ReturnValue", fpt_sel, "B")
wire_k2(ev_g, fpt_sel, "ReturnValue", fpt_gt0, "A")
wire_k2(ev_g, fpt_gt0, "ReturnValue", or_fpt_trv, "A")
wire_k2(ev_g, or_ts, "ReturnValue", or_fpt_trv, "B")
wire_k2(ev_g, s_sbe, "then", s_swa, "execute")
wire_k2(ev_g, g_swa_cur, "StrideWarpingAlpha", fit_swa, "Current")
wire_k2(ev_g, sel_swa, "ReturnValue", fit_swa, "Target")
wire_k2(ev_g, g_dt_ay, "CachedDeltaTime", fit_swa, "DeltaTime")
wire_k2(ev_g, or_fpt_trv, "ReturnValue", sel_swa_tele, "bPickA")
wire_k2(ev_g, fit_swa, "ReturnValue", sel_swa_tele, "B")
wire_k2(ev_g, sel_swa_tele, "ReturnValue", s_swa, "StrideWarpingAlpha")
wire_k2(ev_g, s_swa, "then", s_fpa, "execute")
wire_k2(ev_g, g_fpa_cur, "FootPlacementAlpha", fit_fpa, "Current")
wire_k2(ev_g, sel_fpa, "ReturnValue", fit_fpa, "Target")
wire_k2(ev_g, g_dt_ay, "CachedDeltaTime", fit_fpa, "DeltaTime")
wire_k2(ev_g, or_fpt_trv, "ReturnValue", sel_fpa_tele, "bPickA")
wire_k2(ev_g, fit_fpa, "ReturnValue", sel_fpa_tele, "B")
wire_k2(ev_g, sel_fpa_tele, "ReturnValue", s_fpa, "FootPlacementAlpha")
wire_k2(ev_g, s_fpa, "then", br_orb_t, "execute")
wire_k2(ev_g, or_rel_t, "ReturnValue", br_orb_t, "Condition")
wire_k2(ev_g, br_orb_t, "then", s_tm_r, "execute")
wire_k2(ev_g, br_orb_t, "else", s_tm_i, "execute")
wire_k2(ev_g, s_tm_r, "then", br_orb_r, "execute")
wire_k2(ev_g, s_tm_i, "then", br_orb_r, "execute")
wire_k2(ev_g, ao_or_air_rg, "ReturnValue", br_orb_r, "Condition")
wire_k2(ev_g, br_orb_r, "then", s_rm_r, "execute")
wire_k2(ev_g, br_orb_r, "else", s_rm_a, "execute")
wire_k2(ev_g, g_has_prev, "bHasPrevActorPose", not_has_prev, "A")
wire_k2(ev_g, ev_cast, "AsCharacter", aloc_ev, "self")
wire_k2(ev_g, aloc_ev, "ReturnValue", sub_ploc, "A")
wire_k2(ev_g, g_ploc, "PrevActorLoc", sub_ploc, "B")
wire_k2(ev_g, sub_ploc, "ReturnValue", vsz_ploc, "A")
wire_k2(ev_g, ev_vel, "ReturnValue", vsz_vel_ev, "A")
wire_k2(ev_g, ev_dt_tele, "CachedDeltaTime", ev_max_dt_t, "A")
wire_k2(ev_g, vsz_vel_ev, "ReturnValue", mul_vdt_ev, "A")
wire_k2(ev_g, ev_max_dt_t, "ReturnValue", mul_vdt_ev, "B")
wire_k2(ev_g, vsz_ploc, "ReturnValue", sub_tele_ev, "A")
wire_k2(ev_g, mul_vdt_ev, "ReturnValue", sub_tele_ev, "B")
wire_k2(ev_g, sub_tele_ev, "ReturnValue", gt_tele, "A")
wire_k2(ev_g, sub_ploc, "ReturnValue", brk_dploc_z, "InVec")
wire_k2(ev_g, brk_dploc_z, "Z", abs_dploc_z, "A")
wire_k2(ev_g, ev_vel, "ReturnValue", brk_vel_z, "InVec")
wire_k2(ev_g, brk_vel_z, "Z", abs_vel_z, "A")
wire_k2(ev_g, abs_vel_z, "ReturnValue", mul_vzdt, "A")
wire_k2(ev_g, ev_max_dt_t, "ReturnValue", mul_vzdt, "B")
wire_k2(ev_g, abs_dploc_z, "ReturnValue", sub_tele_z, "A")
wire_k2(ev_g, mul_vzdt, "ReturnValue", sub_tele_z, "B")
wire_k2(ev_g, sub_tele_z, "ReturnValue", gt_tele_z, "A")
wire_k2(ev_g, gt_tele, "ReturnValue", or_tele_xz, "A")
wire_k2(ev_g, gt_tele_z, "ReturnValue", or_tele_xz, "B")
wire_k2(ev_g, ar_ev, "ReturnValue", b_ar_ev, "InRot")
wire_k2(ev_g, not_has_prev, "ReturnValue", or_rst1, "A")
wire_k2(ev_g, or_tele_xz, "ReturnValue", or_rst1, "B")
wire_k2(ev_g, or_rst1, "ReturnValue", or_rst2, "A")
wire_k2(ev_g, ao_or_air_rg, "ReturnValue", or_rst2, "B")
wire_k2(ev_g, s_rm_r, "then", br_ows, "execute")
wire_k2(ev_g, s_rm_i, "then", br_ows, "execute")
wire_k2(ev_g, s_rm_a, "then", br_ows, "execute")
wire_k2(ev_g, ao_or_air_rg, "ReturnValue", br_ows, "Condition")
wire_k2(ev_g, br_ows, "then", s_ows_comp, "execute")
wire_k2(ev_g, br_ows, "else", s_ows_root, "execute")
wire_k2(ev_g, s_ows_comp, "then", s_fr_orb, "execute")
wire_k2(ev_g, s_ows_root, "then", s_fr_orb, "execute")
wire_k2(ev_g, or_rst2, "ReturnValue", s_fr_orb, "bForceResetOffsetRoot")
wire_k2(ev_g, s_fr_orb, "then", s_ploc, "execute")
wire_k2(ev_g, aloc_ev, "ReturnValue", s_ploc, "PrevActorLoc")
wire_k2(ev_g, s_ploc, "then", s_pyaw, "execute")
wire_k2(ev_g, b_ar_ev, "Yaw", s_pyaw, "PrevActorYaw")
wire_k2(ev_g, s_pyaw, "then", s_fpt, "execute")
wire_k2(ev_g, fpt_sel, "ReturnValue", s_fpt, "FootPlacementTeleportTimer")
wire_k2(ev_g, s_fpt, "then", s_lgi_ev, "execute")
wire_k2(ev_g, g_gi_ev, "GaitIndex", s_lgi_ev, "LastGaitIndex")
g_mmva_ev = vnode(ev_g, "MMValidAlpha", False, 8040, 260)
fmax_mmva_ev = call_fn(ev_g, "/Script/Engine.KismetMathLibrary", "FMax", 8140, 260, {"B": "0.01"})
s_mmva_ev = vnode(ev_g, "MMValidAlpha", True, 8150, 0)
wire_k2(ev_g, g_mmva_ev, "MMValidAlpha", fmax_mmva_ev, "A")
wire_k2(ev_g, fmax_mmva_ev, "ReturnValue", s_mmva_ev, "MMValidAlpha")
wire_k2(ev_g, s_lgi_ev, "then", s_mmva_ev, "execute")
wire_k2(ev_g, s_mmva_ev, "then", s_hpap, "execute")

# 5E. EventGraph.BlueprintUpdateAnimation(DeltaTimeX)
clear_graph_non_entry("EventGraph")
ev_ua = next((str(n.node_id) for n in B.get_nodes_in_graph(ABP_PATH, "EventGraph", 0, "", False) if "BlueprintUpdateAnimation" in str(n.node_title)), None)
if not ev_ua:
    ev_ua = spawn_key("EventGraph", "EVENT AnimInstance::BlueprintUpdateAnimation", -400, 0)
ua_own = call_fn("EventGraph", "/Script/Engine.AnimInstance", "TryGetPawnOwner", -360, 140)
ua_val = call_fn("EventGraph", "/Script/Engine.KismetSystemLibrary", "IsValid", -160, 140)
ua_br = spawn_key("EventGraph", "NODE K2Node_IfThenElse", 40, 0)
ua_sdt = vnode("EventGraph", "CachedDeltaTime", True, 260, 0)
unreal.BlueprintEditorLibrary.compile_blueprint(abp)
ua_call_tr = call_fn("EventGraph", "", "Update_Trajectory", 500, 0)
ua_call_ev = call_fn("EventGraph", "", "Update_EssentialValues", 740, 0)
wire_k2("EventGraph", ev_ua, "then", ua_br, "execute")
wire_k2("EventGraph", ua_own, "ReturnValue", ua_val, "Object")
wire_k2("EventGraph", ua_val, "ReturnValue", ua_br, "Condition")
wire_k2("EventGraph", ua_br, "then", ua_sdt, "execute")
wire_k2("EventGraph", ev_ua, "DeltaTimeX", ua_sdt, "CachedDeltaTime")
wire_k2("EventGraph", ua_sdt, "then", ua_call_tr, "execute")
wire_k2("EventGraph", ua_call_tr, "then", ua_call_ev, "execute")

# Note: Do NOT wire BlueprintInitializeAnimation -> Update_Trajectory/EssentialValues (causes 0.30s frame-0 RefPose stall on S01; UpdateAnimation updates frame 0 cleanly like Human_GASP!)
for _n in list(B.get_nodes_in_graph(ABP_PATH, "EventGraph", 0, "", False) or []):
    if "BlueprintInitializeAnimation" in str(_n.node_title):
        B.delete_node(ABP_PATH, "EventGraph", str(_n.node_id))

compile_raw = GL.compile_blueprint_with_report_to_json(ABP_PATH)
compile_rep = json.loads(compile_raw)
try:
    _cdo_post = unreal.get_default_object(abp.generated_class())
    _cdo_post.set_editor_property("MMValidAlpha", 0.01)
except Exception:
    pass
EA.save_asset(ABP_PATH, only_if_is_dirty=False)

summary = {
    "ok": bool(compile_rep.get("ok")) and int(compile_rep.get("num_errors", compile_rep.get("error_count", 0))) == 0,
    "abp": ABP_PATH,
    "cht_db": cht_db_path,
    "cht_db_rows": rows_added,
    "cht_db_compile": cht_compile,
    "compile": compile_rep,
    "joint_target_l": JOINT_TARGET_L,
    "upper_spine_bones": UPPER_SPINE_BONES,
    "hand_bones": {"L": HAND_L, "R": HAND_R},
    "mm_id": mm_id,
    "tbik_id": tbik_id,
    "hist_id": hist_id,
}
with open(P["stage3_report_path"], "w", encoding="utf-8") as f:
    json.dump(summary, f, indent=2, ensure_ascii=False)
print(json.dumps({
    "ok": summary["ok"],
    "abp": ABP_PATH,
    "cht_db_rows": rows_added,
    "errors": compile_rep.get("num_errors", compile_rep.get("error_count", -1)),
    "warnings": compile_rep.get("num_warnings", compile_rep.get("warning_count", -1)),
    "joint_target_l": JOINT_TARGET_L,
    "upper_spine_bones": UPPER_SPINE_BONES,
    "messages": compile_rep.get("messages", [])[:15],
}))
