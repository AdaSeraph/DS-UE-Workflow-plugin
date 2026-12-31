"""Stage 4 Generalized Cross-Species Native Architecture Builder (Dog & Fish x GASP / ALS / ALS-GASP).

Drives ALL 6 creature architecture combinations strictly from:
  - pairing-manifest.json (geometry-derived semantic slots, zero hardcoded human bone names!)
  - gasp-universal.recipe.json
  - als-universal.recipe.json
  - als-gasp-universal.recipe.json

Creates 100% engine-native assets ONLY under /Game/_AnimBuild/<Species>_<Arch>/:
  - Parent classes strictly /Script/Engine.{Character, AnimInstance, AnimLayerInterface, PlayerCameraManager}
  - ZERO AnimBuild* C++ runtime parents, ZERO AnimGraphNode_AnimBuild* nodes!
  - Dog (quadruped, 4-paw IK + 4-paw PoseSearch + multi-gait BlendSpace + neck/head/jaw Overlay isolation)
  - Fish (aquatic_limbless, 3D Swimming + wave-phase PoseSearch + 3D BlendSpace + anterior head/fin Overlay
          with 0% tail-wave contamination and NO ground foot-lock IK!)
"""
import json
import math
import os
import sys
import unreal

P = PARAMS
ARCH = (P.get("arch") or P.get("architecture") or "").lower()  # "gasp", "als", or "als-gasp"
TARGET_ROOT = P["target_root"].rstrip("/")
if not TARGET_ROOT.startswith("/Game/_AnimBuild/"):
    raise RuntimeError(f"Refusing to write outside /Game/_AnimBuild/: {TARGET_ROOT}")

SPECIES = (P.get("species") or ("fish" if P.get("morphology") == "aquatic_limbless" or "fish" in TARGET_ROOT.lower() else "dog")).lower()
SYNTH_DIR = r"D:\AnmationBP\AnimDistillCleanHub\SyntheticManifests"
RECIPE = json.load(open(P["recipe_path"], encoding="utf-8"))
PAIRING = json.load(open(P["pairing_path"], encoding="utf-8"))
RAW_SPEC = json.load(open(P.get("pack_spec_path") or os.path.join(SYNTH_DIR, f"{SPECIES}-pack-spec.json"), encoding="utf-8"))

for py_root in (
    os.path.join((os.environ.get("DSH_UE_STUDIO_ROOT") or (os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..")) if "__file__" in globals() else ".")), "tools", "unreal-plugins", "AnimLoco", "Content", "Python"),
    r"D:\AnmationBP\AnimDistillCleanHub\Plugins\AnimLoco\Content\Python",
):
    if py_root not in sys.path:
        sys.path.insert(0, py_root)
from animloco.core import curve_baker, profile_rig
from animloco.toolsets.traversal_toolset import AnimLocoTraversalMontageTools

EA = unreal.EditorAssetLibrary
AL = unreal.AnimationLibrary
B = unreal.BlueprintService
AG = unreal.AnimGraphService
GC = unreal.AnimLocoGaspCoreLibrary
GL = unreal.AnimBuildGraphLibrary
PS = unreal.AnimBuildPoseSearchLibrary
CH = unreal.AnimBuildChooserLibrary
LL = unreal.AnimLocoLinkedLayerLibrary
SM = unreal.AnimLocoALSStateMachineLibrary
FLOAT = unreal.RawCurveTrackTypes.RCT_FLOAT

MORPH = PAIRING["morphology"]
IS_AQUATIC = (MORPH == "aquatic_limbless")
SKEL_PKG = PAIRING["skeleton"].split(".")[0]
SKEL_NAME = SKEL_PKG.rsplit("/", 1)[-1]
MESH_PKG = (P.get("mesh_path") or f"/Game/RawInputs/{SPECIES.capitalize()}/SKM_Clean{SPECIES.capitalize()}").split(".")[0]
ANIM_ROOT = (P.get("anim_root") or f"/Game/RawInputs/{SPECIES.capitalize()}/Animations").rstrip("/")
SKEL_ASSET = unreal.load_asset(SKEL_PKG)
MESH_ASSET = unreal.load_asset(MESH_PKG)
if not SKEL_ASSET or not MESH_ASSET:
    raise RuntimeError(f"Missing raw creature skeleton/mesh: {SKEL_PKG} / {MESH_PKG}")

PROF = profile_rig.profile_skeleton(RAW_SPEC["skeleton"])
SLOTS = PAIRING["semantic_slots"]
BODY_BONE = SLOTS["@propulsion.body"]
LIMB_STARTS = list(SLOTS.get("@propulsion.limb[*].start") or [])
LIMB_ENDS = list(SLOTS.get("@propulsion.limb[*].end") or [])
LIMB_TIPS = list(SLOTS.get("@propulsion.limb[*].tip") or [])
WAVE_BONES = list(SLOTS.get("@propulsion.wave[*]") or [])
TAIL_BONES = list(SLOTS.get("@propulsion.tail[*]") or [])
HEAD_BONE = SLOTS.get("@aim.head") or BODY_BONE
FWD = PROF.get("forward") or [1.0, 0.0, 0.0]
HEADING_AXIS = "XYZ"[max(range(3), key=lambda i: abs(FWD[i]))]

# Strictly isolated overlay branch filter bones derived from skeleton hierarchy (zero limb/tail pollution!)
BONE_NAMES = [b["name"] for b in RAW_SPEC["skeleton"]["bones"]]
PARENT_OF = {b["name"]: b.get("parent") for b in RAW_SPEC["skeleton"]["bones"]}
ROOT_BONE = BONE_NAMES[0]
if IS_AQUATIC:
    # Fish: Anterior head/jaw/pectoral fins + dorsal fin ONLY; SpineMid_1..3 & CaudalTail_1..4 remain 100% isolated!
    OVERLAY_BRANCH_FILTERS = []
    for cand, depth in (("BodyAnt_2", 1), ("FinDorsal", 0)):
        if cand in BONE_NAMES:
            OVERLAY_BRANCH_FILTERS.append((cand, depth))
    if not OVERLAY_BRANCH_FILTERS:
        OVERLAY_BRANCH_FILTERS = [(HEAD_BONE, 0)]
    AIM_BONES = [b for b in ("BodyAnt_2", "HeadNose") if b in BONE_NAMES] or [HEAD_BONE]
    PITCH_BONE = "BodyAnt_1" if "BodyAnt_1" in BONE_NAMES else BODY_BONE
else:
    # Dog: NeckChain_1 -> NeckChain_2 -> SkullNode -> JawNode ONLY; PelvisCore, ChestCore, ALL 4 Limbs, Tail remain 100% isolated!
    neck_root = next((b for b in BONE_NAMES if "neck" in b.lower() and PARENT_OF.get(b) in (BODY_BONE, PROF.get("spine_base"))), None)
    if not neck_root:
        neck_root = SLOTS.get("@overlay.root") or HEAD_BONE
    OVERLAY_BRANCH_FILTERS = [(neck_root, 1)]
    AIM_BONES = [b for b in ("NeckChain_1", "NeckChain_2", "SkullNode") if b in BONE_NAMES] or [HEAD_BONE]
    PITCH_BONE = BODY_BONE

ARCH_TAG = {"gasp": "GASP", "als": "ALS", "als-gasp": "ALSGASP"}[ARCH]
SP_TAG = SPECIES.capitalize()
ABP_NAME = f"ABP_{SP_TAG}_{ARCH_TAG}"
ABP_PATH = f"{TARGET_ROOT}/{ABP_NAME}"
BP_NAME = f"BP_{SP_TAG}_{ARCH_TAG}"
BP_PATH = f"{TARGET_ROOT}/{BP_NAME}"
PCM_NAME = f"PCM_{SP_TAG}_{ARCH_TAG}"
PCM_PATH = f"{TARGET_ROOT}/{PCM_NAME}"

# Discover all raw AnimSequences under ANIM_ROOT
ar = unreal.AssetRegistryHelpers.get_asset_registry()
RAW_ANIMS = {}
for ad in sorted(ar.get_assets_by_path(ANIM_ROOT, recursive=True), key=lambda a: str(a.asset_name)):
    if str(ad.asset_class_path.asset_name) == "AnimSequence":
        RAW_ANIMS[str(ad.asset_name)] = str(ad.package_name)


def pick_anim(*keywords, default_first=True):
    for kw in keywords:
        for nm, pkg in RAW_ANIMS.items():
            if kw.lower() in nm.lower():
                return pkg
    if default_first and RAW_ANIMS:
        return next(iter(RAW_ANIMS.values()))
    return ""


def jcall(fn, payload):
    raw = fn(json.dumps(payload, ensure_ascii=False))
    data = json.loads(raw)
    if not data.get("ok"):
        raise RuntimeError(f"Bridge failed: {data}")
    return data


def struct_from_text(cls, text):
    obj = cls()
    if not obj.import_text(text):
        raise RuntimeError(f"import_text failed for {cls.__name__}: {text}")
    return obj


def bone_ref(b):
    return f'(BoneName="{b}")'


def make_ag(bp_path, graph, short_cls, x, y):
    bp_obj = unreal.load_asset(bp_path)
    before = {n.get_name() for n in (GL.list_graph_nodes(bp_obj) or [])}
    for mod in ("PoseSearchEditor", "BlendStackEditor", "AnimationWarpingEditor", "AnimGraph"):
        if unreal.find_object(None, f"/Script/{mod}.{short_cls}"):
            res = json.loads(GC.create_anim_graph_node(json.dumps({
                "blueprint": bp_path, "graph": graph,
                "nodes": [{"class": f"/Script/{mod}.{short_cls}", "x": x, "y": y}],
                "target_path": bp_path, "dry_run": False,
            })))
            if res.get("ok"):
                after = [n for n in (GL.list_graph_nodes(bp_obj) or []) if n.get_name() not in before]
                if after:
                    return after[0].get_name()
    nid = B.create_node_by_key(bp_path, graph, f"NODE {short_cls}", x, y)
    if not nid:
        raise RuntimeError(f"Failed creating {short_cls} in {bp_path}:{graph}")
    return nid


def wire_ag(bp_path, graph, src, sp, dst, dp):
    jcall(GC.wire_anim_graph_pins, {
        "blueprint": bp_path, "graph": graph,
        "links": [{"source_id": src, "source_pin": sp, "target_id": dst, "target_pin": dp}],
        "target_path": bp_path, "dry_run": False,
    })


def wire_k2(bp_path, graph, src, sp, dst, dp):
    if B.connect_nodes(bp_path, graph, src, sp, dst, dp):
        return
    try:
        jcall(GC.spawn_and_wire_k2_nodes, {
            "blueprint": bp_path, "graph": graph,
            "links": [{"source_id": src, "source_pin": sp, "target_id": dst, "target_pin": dp}],
            "target_path": bp_path, "dry_run": False,
        })
    except Exception as exc:
        raise RuntimeError(f"wire_k2 failed [{graph}] {src}.{sp} -> {dst}.{dp}: {exc}")


def get_pins(bp_path, graph, nid):
    bp_obj = unreal.load_asset(bp_path)
    nd = GL.find_graph_node(bp_obj, graph, nid)
    if nd:
        out = []
        for s in GL.describe_pins(nd):
            parts = str(s).split(":")
            if len(parts) >= 2:
                out.append((parts[0], parts[1] == "in"))
        return out
    return []


def pose_pin(bp_path, graph, nid, is_input, preferred=()):
    pins = [n for n, inp in get_pins(bp_path, graph, nid) if inp == is_input]
    for pr in preferred:
        if pr in pins:
            return pr
    for tok in ("Pose", "Result", "Source", "ComponentPose"):
        hit = next((n for n in pins if tok in n), None)
        if hit:
            return hit
    return pins[0] if pins else ""


def add_call(bp_path, graph, cls_path, fn_name, x, y, pin_defaults=None):
    return jcall(GC.add_k2_call_function_node, {
        "blueprint": bp_path, "graph": graph, "class_path": cls_path,
        "function_name": fn_name, "x": x, "y": y,
        "pin_defaults": pin_defaults or {}, "target_path": bp_path, "dry_run": False,
    })["id"]


def add_var_node(bp_path, graph, vname, is_set, x, y, pin_defaults=None, class_path=""):
    return jcall(GC.add_k2_variable_node, {
        "blueprint": bp_path, "graph": graph, "variable": vname,
        "class_path": class_path, "is_set": is_set,
        "x": x, "y": y, "pin_defaults": pin_defaults or {}, "target_path": bp_path, "dry_run": False,
    })["id"]


def spawn_key(bp_path, graph, key, x, y):
    nid = B.create_node_by_key(bp_path, graph, key, x, y)
    if not nid:
        raise RuntimeError(f"create_node_by_key failed: {bp_path}:{graph} {key}")
    return nid


def entry_id(bp_path, graph):
    return next(str(n.node_id) for n in B.get_nodes_in_graph(bp_path, graph, 0, "", False) if "FunctionEntry" in str(n.node_type))


def find_root_id(bp_path, graph):
    return next(str(n.node_id) for n in B.get_nodes_in_graph(bp_path, graph, 0, "", False) if "AnimGraphNode_Root" in str(n.node_type) or "AnimGraphNode_StateResult" in str(n.node_type))


def bind_pin(bp_path, graph, nid, pin_name, var_name):
    bp_obj = unreal.load_asset(bp_path)
    nd = GL.find_graph_node(bp_obj, graph, nid)
    if nd:
        err = GL.bind_pin_to_variable(nd, pin_name, var_name)
        if not err:
            return
    jcall(GC.bind_property_access_path, {
        "blueprint": bp_path, "graph": graph, "node_id": nid,
        "property_name": pin_name, "property_path": var_name,
        "target_path": bp_path, "dry_run": False,
    })


def add_seq_player(bp_path, graph, anim_pkg, x, y, loop=True):
    nid = make_ag(bp_path, graph, "AnimGraphNode_SequencePlayer", x, y)
    bp_obj = unreal.load_asset(bp_path)
    nd = GL.find_graph_node(bp_obj, graph, nid)
    s = nd.get_editor_property("node")
    seq = unreal.load_asset(anim_pkg)
    s.set_editor_property("sequence", seq)
    s.set_editor_property("loop_animation", bool(loop))
    nd.set_editor_property("node", s)
    return nid


def add_seq_eval(bp_path, graph, anim_pkg, x, y, time_var=None):
    nid = make_ag(bp_path, graph, "AnimGraphNode_SequenceEvaluator", x, y)
    bp_obj = unreal.load_asset(bp_path)
    nd = GL.find_graph_node(bp_obj, graph, nid)
    s = nd.get_editor_property("node")
    seq = unreal.load_asset(anim_pkg)
    s.set_editor_property("sequence", seq)
    s.set_editor_property("should_loop", True)
    s.set_editor_property("teleport_to_explicit_time", True)
    nd.set_editor_property("node", s)
    GL.reconstruct_node(nd)
    if time_var:
        bind_pin(bp_path, graph, nid, "ExplicitTime", time_var)
    return nid


def configure_lbb(bp_path, graph, nid, filters, ms_rot=True):
    cfg = {
        "mesh_space_rotation_blend": bool(ms_rot),
        "curve_blend_option": "donotoverride",
        "layers": [
            {"layer_index": 0, "branch_filters": [{"bone_name": b, "blend_depth": int(d)} for b, d in filters]}
        ],
    }
    res = json.loads(SM.configure_layered_bone_blend_to_json(bp_path, graph, nid, json.dumps(cfg)))
    if not res.get("ok"):
        # Fallback: set LayerSetup via import_text directly on FAnimNode_LayeredBoneBlend
        bp_obj = unreal.load_asset(bp_path)
        nd = GL.find_graph_node(bp_obj, graph, nid)
        s = nd.get_editor_property("node")
        bf_str = ",".join(f'(BoneName="{b}",BlendDepth={int(d)})' for b, d in filters)
        s.import_text(f'(bMeshSpaceRotationBlend={"True" if ms_rot else "False"},CurveBlendOption=DoNotOverride,LayerSetup=((BranchFilters=({bf_str}))))')
        nd.set_editor_property("node", s)
        GL.reconstruct_node(nd)


def delete_if_exists(path):
    if EA.does_asset_exist(path):
        EA.delete_asset(path)


def add_save_cache(bp_path, graph, name, x, y):
    nid = make_ag(bp_path, graph, "AnimGraphNode_SaveCachedPose", x, y)
    bp_obj = unreal.load_asset(bp_path)
    nd = GL.find_graph_node(bp_obj, graph, nid)
    GL.set_cached_pose_name(nd, name)
    return nid, nd


def add_use_cache(save_nd, x, y):
    return GL.add_use_cached_pose(save_nd, x, y)


def add_aim_and_pitch_nodes(bp_path, graph, start_nid, x, y, include_pitch=True):
    cur = start_nid
    cx = x
    if include_pitch:
        mb_p = make_ag(bp_path, graph, "AnimGraphNode_ModifyBone", cx, y)
        bp_obj = unreal.load_asset(bp_path)
        nd = GL.find_graph_node(bp_obj, graph, mb_p)
        s = nd.get_editor_property("node")
        s.import_text(f'(BoneToModify={bone_ref(PITCH_BONE)},RotationMode=BMM_Additive,RotationSpace=BCS_ComponentSpace,TranslationMode=BMM_Ignore,ScaleMode=BMM_Ignore,Alpha=1.0)')
        nd.set_editor_property("node", s)
        GL.reconstruct_node(nd)
        bind_pin(bp_path, graph, mb_p, "Rotation", "BodyPitchRot")
        wire_ag(bp_path, graph, cur, pose_pin(bp_path, graph, cur, False), mb_p, pose_pin(bp_path, graph, mb_p, True))
        cur = mb_p
        cx += 210
    for ab in AIM_BONES:
        mb = make_ag(bp_path, graph, "AnimGraphNode_ModifyBone", cx, y)
        bp_obj = unreal.load_asset(bp_path)
        nd = GL.find_graph_node(bp_obj, graph, mb)
        s = nd.get_editor_property("node")
        s.import_text(f'(BoneToModify={bone_ref(ab)},RotationMode=BMM_Additive,RotationSpace=BCS_ComponentSpace,TranslationMode=BMM_Ignore,ScaleMode=BMM_Ignore,Alpha=0.0)')
        nd.set_editor_property("node", s)
        GL.reconstruct_node(nd)
        bind_pin(bp_path, graph, mb, "Rotation", "AimHeadRot")
        bind_pin(bp_path, graph, mb, "Alpha", "AimHeadAlpha")
        wire_ag(bp_path, graph, cur, pose_pin(bp_path, graph, cur, False), mb, pose_pin(bp_path, graph, mb, True))
        cur = mb
        cx += 210
    return cur, cx


def add_quad_ik_nodes(bp_path, graph, start_nid, x, y):
    """Add 4 native TwoBoneIK nodes (one per paw: LimbFL_3, LimbFR_3, LimbBL_3, LimbBR_3) for Dog slope adaptation."""
    if IS_AQUATIC or len(LIMB_ENDS) < 4:
        return start_nid, x
    cur = start_nid
    cx = x
    for idx, paw_bone in enumerate(LIMB_ENDS[:4]):
        lower_bone = PARENT_OF.get(paw_bone) or paw_bone.replace("_3", "_2")
        ik_id = make_ag(bp_path, graph, "AnimGraphNode_TwoBoneIK", cx, y)
        SM.configure_skeletal_control_and_curve_nodes_to_json(
            bp_path,
            graph,
            json.dumps({
                "node_id": ik_id,
                "properties": {
                    "IKBone": {"bone_name": paw_bone},
                    "EffectorLocationSpace": "BCS_ComponentSpace",
                    "JointTargetLocationSpace": "BCS_BoneSpace",
                    "JointTarget": {"BoneReference": {"bone_name": lower_bone}},
                    "JointTargetLocation": [-15.0, 0.0, 0.0],
                    "bTakeRotationFromEffectorSpace": False,
                    "bAllowStretching": True,
                    "StartStretchRatio": 0.98,
                    "MaxStretchScale": 1.03,
                },
                "reconstruct": True,
            }),
        )
        bind_pin(bp_path, graph, ik_id, "EffectorLocation", f"PawTarget_{idx}")
        bind_pin(bp_path, graph, ik_id, "Alpha", f"PawIKAlpha_{idx}")
        wire_ag(bp_path, graph, cur, pose_pin(bp_path, graph, cur, False), ik_id, pose_pin(bp_path, graph, ik_id, True))
        cur = ik_id
        cx += 220
    return cur, cx


# ==============================================================================
# STEP 1: Copy & T6 kinematically bake creature AnimSequences into TARGET_ROOT/Animations
# ==============================================================================
BAKED_DIR = f"{TARGET_ROOT}/Animations"
EA.make_directory(BAKED_DIR)
BAKED_ANIMS = {}
baked_curve_stats = {}
for aname, src_pkg in sorted(RAW_ANIMS.items()):
    dst_pkg = f"{BAKED_DIR}/{aname}"
    if EA.does_asset_exist(dst_pkg):
        dup = unreal.load_asset(dst_pkg)
    else:
        dup = EA.duplicate_asset(src_pkg, dst_pkg)
    if not dup:
        raise RuntimeError(f"Failed duplicating {src_pkg} -> {dst_pkg}")
    # Eliminate 30 FPS SLERP chord sagitta (-0.48 cm / 29 cm/s Z-dip on midpoints) in fast gait loops via 240 FPS 2-bone IK upsample from clean src_pkg
    if not IS_AQUATIC and any(tok in aname.lower() for tok in ("dog_gallop_f", "dog_trot_f")) and len(LIMB_STARTS) >= 4 and len(LIMB_ENDS) >= 4:
        src_seq_clean = unreal.load_asset(src_pkg)
        if src_seq_clean:
            dm_s = src_seq_clean.data_model_interface
            bnames_u = [str(b) for b in dm_s.get_bone_track_names()]
            L_u = float(src_seq_clean.get_play_length())
            src_fps_obj = dm_s.get_frame_rate()
            src_fps_n = max(15.0, float(src_fps_obj.numerator) / max(1.0, float(src_fps_obj.denominator)))
            n_src = max(2, int(round(L_u * src_fps_n)) + 1)
            opts_wu = unreal.AnimPoseEvaluationOptions()
            opts_wu.set_editor_property("extract_root_motion", False)
            opts_wu.set_editor_property("incorporate_root_motion_into_pose", True)
            opts_wu.set_editor_property("should_retarget", False)
            opts_lu = unreal.AnimPoseEvaluationOptions()
            opts_lu.set_editor_property("extract_root_motion", False)
            opts_lu.set_editor_property("incorporate_root_motion_into_pose", False)
            opts_lu.set_editor_property("should_retarget", False)
            chains_u = []
            for b1_u, b3_u in zip(LIMB_STARTS[:4], LIMB_ENDS[:4]):
                b2_u = PARENT_OF.get(b3_u)
                bp_u = PARENT_OF.get(b1_u)
                if bp_u and b1_u and b2_u and b3_u:
                    chains_u.append((bp_u, b1_u, b2_u, b3_u))
            if chains_u and L_u > 0.01:
                p_src = {c[3]: [] for c in chains_u}
                for k_u in range(n_src):
                    t_ku = min(L_u, k_u * L_u / (n_src - 1))
                    pw_k = unreal.AnimPoseExtensions.get_anim_pose_at_time(src_seq_clean, t_ku, opts_wu)
                    for _, _, _, b3_u in chains_u:
                        vv = unreal.AnimPoseExtensions.get_bone_pose(pw_k, b3_u, unreal.AnimPoseSpaces.WORLD).translation
                        p_src[b3_u].append((float(vv.x), float(vv.y), float(vv.z)))
                _vsub = lambda a, b: (a[0] - b[0], a[1] - b[1], a[2] - b[2])
                _vadd = lambda a, b: (a[0] + b[0], a[1] + b[1], a[2] + b[2])
                _vmul = lambda a, s: (a[0] * s, a[1] * s, a[2] * s)
                _vdot = lambda a, b: a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
                _vlen = lambda a: math.sqrt(_vdot(a, a))
                _vnorm = lambda a: (a[0] / _vlen(a), a[1] / _vlen(a), a[2] / _vlen(a)) if _vlen(a) > 1e-8 else (1.0, 0.0, 0.0)
                _qinv = lambda q: unreal.Quat(-q.x, -q.y, -q.z, q.w)
                def _qfrom(u_v, v_v):
                    u_v, v_v = _vnorm(u_v), _vnorm(v_v)
                    dd = max(-1.0, min(1.0, _vdot(u_v, v_v)))
                    if dd > 0.9999999:
                        return unreal.Quat(0.0, 0.0, 0.0, 1.0)
                    if dd < -0.9999999:
                        ax = _vnorm((-u_v[1], u_v[0], 0.0)) if abs(u_v[0]) > 0.1 or abs(u_v[1]) > 0.1 else (0.0, 1.0, 0.0)
                        return unreal.Quat(ax[0], ax[1], ax[2], 0.0)
                    cc = (u_v[1] * v_v[2] - u_v[2] * v_v[1], u_v[2] * v_v[0] - u_v[0] * v_v[2], u_v[0] * v_v[1] - u_v[1] * v_v[0])
                    qq = unreal.Quat(cc[0], cc[1], cc[2], 1.0 + dd)
                    qq.normalize()
                    return qq
                fps_hi = 240
                n_hi = max(n_src, int(round(L_u * fps_hi)) + 1)
                tpos = {b: [] for b in bnames_u}
                trot = {b: [] for b in bnames_u}
                tscl = {b: [] for b in bnames_u}
                for f_u in range(n_hi):
                    t_u = min(L_u, f_u * L_u / (n_hi - 1))
                    uu = t_u / (L_u / (n_src - 1))
                    k0 = min(n_src - 2, int(math.floor(uu)))
                    al = uu - k0
                    pl_u = unreal.AnimPoseExtensions.get_anim_pose_at_time(src_seq_clean, t_u, opts_lu)
                    pw_u = unreal.AnimPoseExtensions.get_anim_pose_at_time(src_seq_clean, t_u, opts_wu)
                    ovr_r = {}
                    for bp_u, b1_u, b2_u, b3_u in chains_u:
                        tfp = unreal.AnimPoseExtensions.get_bone_pose(pw_u, bp_u, unreal.AnimPoseSpaces.WORLD)
                        tf1 = unreal.AnimPoseExtensions.get_bone_pose(pw_u, b1_u, unreal.AnimPoseSpaces.WORLD)
                        tf2 = unreal.AnimPoseExtensions.get_bone_pose(pw_u, b2_u, unreal.AnimPoseSpaces.WORLD)
                        tf3 = unreal.AnimPoseExtensions.get_bone_pose(pw_u, b3_u, unreal.AnimPoseSpaces.WORLD)
                        p1 = (tf1.translation.x, tf1.translation.y, tf1.translation.z)
                        p2 = (tf2.translation.x, tf2.translation.y, tf2.translation.z)
                        p3 = (tf3.translation.x, tf3.translation.y, tf3.translation.z)
                        a0, a1 = p_src[b3_u][k0], p_src[b3_u][k0 + 1]
                        p3_t = (a0[0] * (1.0 - al) + a1[0] * al, a0[1] * (1.0 - al) + a1[1] * al, a0[2] * (1.0 - al) + a1[2] * al)
                        l1, l2 = _vlen(_vsub(p2, p1)), _vlen(_vsub(p3, p2))
                        dv = _vsub(p3_t, p1)
                        dist = max(abs(l1 - l2) + 1e-4, min(l1 + l2 - 1e-4, _vlen(dv)))
                        ddir = _vnorm(dv)
                        v1 = _vsub(p2, p1)
                        pole = _vsub(v1, _vmul(ddir, _vdot(v1, ddir)))
                        pdir = _vnorm(pole)
                        ca = max(-1.0, min(1.0, (l1 * l1 + dist * dist - l2 * l2) / (2.0 * l1 * dist)))
                        sa = math.sqrt(max(0.0, 1.0 - ca * ca))
                        p2_new = _vadd(p1, _vadd(_vmul(ddir, l1 * ca), _vmul(pdir, l1 * sa)))
                        q1_w = _qfrom(_vsub(p2, p1), _vsub(p2_new, p1)) * tf1.rotation
                        q2_w = _qfrom(_vsub(p3, p2), _vsub(p3_t, p2_new)) * tf2.rotation
                        q3_w = tf3.rotation
                        ovr_r[b1_u.lower()] = _qinv(tfp.rotation) * q1_w
                        ovr_r[b2_u.lower()] = _qinv(q1_w) * q2_w
                        ovr_r[b3_u.lower()] = _qinv(q2_w) * q3_w
                    for b_u in bnames_u:
                        ltf = unreal.AnimPoseExtensions.get_bone_pose(pl_u, b_u, unreal.AnimPoseSpaces.LOCAL)
                        tpos[b_u].append(ltf.translation)
                        rr = ovr_r.get(b_u.lower(), ltf.rotation)
                        rr.normalize()
                        trot[b_u].append(rr)
                        tscl[b_u].append(ltf.scale3d)
                ctrl_u = dup.controller
                ctrl_u.open_bracket("Upsample 240fps sagitta fix")
                ctrl_u.set_frame_rate(unreal.FrameRate(numerator=fps_hi, denominator=1))
                ctrl_u.set_number_of_frames(unreal.FrameNumber(value=n_hi - 1))
                for b_u in bnames_u:
                    ctrl_u.set_bone_track_keys(b_u, tpos[b_u], trot[b_u], tscl[b_u])
                ctrl_u.close_bracket()
                pfr_u = dup.get_editor_property("platform_target_frame_rate")
                pfr_u.import_text(f"(Default=(Numerator={fps_hi},Denominator=1),PerPlatform=())")
                dup.modify()
    # Only ALS/ALS-GASP bake full curve + sync markers (and safe for GASP too!)
    if ARCH in ("als", "als-gasp"):
        opts = unreal.AnimPoseEvaluationOptions()
        opts.set_editor_property("extract_root_motion", False)
        opts.set_editor_property("incorporate_root_motion_into_pose", True)
        opts.set_editor_property("should_retarget", False)
        L = float(AL.get_sequence_length(dup))
        n = max(2, min(120, int(round(L * 30.0)) + 1))
        times = [round(L * i / (n - 1), 4) for i in range(n)]
        kb = list(dict.fromkeys(profile_rig.key_bones(PROF) + WAVE_BONES))
        tracks = {b: [] for b in kb}
        for t in times:
            pose = unreal.AnimPoseExtensions.get_anim_pose_at_time(dup, t, opts)
            for b in kb:
                tf = unreal.AnimPoseExtensions.get_bone_pose(pose, b, unreal.AnimPoseSpaces.WORLD)
                tracks[b].append([tf.translation.x, tf.translation.y, tf.translation.z, tf.rotation.x, tf.rotation.y, tf.rotation.z, tf.rotation.w])
        is_ov = "overlay" in aname.lower()
        is_tip = "turn" in aname.lower()
        g_hint = "gallop" if "gallop" in aname.lower() or "fast" in aname.lower() else ("trot" if "trot" in aname.lower() or "slow" in aname.lower() else ("walk" if "walk" in aname.lower() else None))
        baked = curve_baker.bake_curves_from_tracks(
            {"times": times, "tracks": tracks}, PROF,
            stance="stand", gait=g_hint, is_overlay=is_ov,
            is_turn_in_place=is_tip, enable_foot_ik=(not IS_AQUATIC),
        )
        for cname, vals in baked["curves"].items():
            if AL.does_curve_exist(dup, cname, FLOAT):
                AL.remove_curve(dup, cname, False)
            AL.add_curve(dup, cname, FLOAT, False)
            AL.add_float_curve_keys(dup, cname, [float(t) for t in baked["times"]], [float(v) for v in vals])
        if baked["sync_markers"]:
            if not AL.is_valid_anim_notify_track_name(dup, "Sync"):
                AL.add_animation_notify_track(dup, "Sync", unreal.LinearColor(1, 1, 1, 1))
            for mk in baked["sync_markers"]:
                try:
                    AL.add_animation_sync_marker(dup, mk["name"], float(mk["time"]), "Sync")
                except Exception:
                    pass
        baked_curve_stats[aname] = {"curves": baked["curve_count"], "markers": baked["marker_count"], "speed": baked["inferred_speed_cm_s"]}
    # Bake per-paw stance lock curves (PawLock_0..3 = 1.0 when paw is near floor z <= 1.35 cm in locomotion/start/stop/pivot clips)
    if not IS_AQUATIC and len(LIMB_ENDS) >= 4:
        opts_pl = unreal.AnimPoseEvaluationOptions()
        opts_pl.set_editor_property("extract_root_motion", False)
        opts_pl.set_editor_property("incorporate_root_motion_into_pose", True)
        opts_pl.set_editor_property("should_retarget", False)
        L_pl = float(AL.get_sequence_length(dup))
        n_pl = max(2, min(120, int(round(L_pl * 30.0)) + 1))
        times_pl = [round(L_pl * i / (n_pl - 1), 4) for i in range(n_pl)]
        an_l_pl = aname.lower()
        allow_lock_clip = (
            any(k in an_l_pl for k in ("idle", "walk", "trot", "gallop", "start", "stop", "pivot"))
            and not any(k in an_l_pl for k in ("jump", "fall", "land", "vault", "mantle", "turn"))
        )
        for idx_p, paw_b in enumerate(LIMB_ENDS[:4]):
            cname = f"PawLock_{idx_p}"
            if AL.does_curve_exist(dup, cname, FLOAT):
                AL.remove_curve(dup, cname, False)
            if not allow_lock_clip:
                continue
            vals = []
            for t in times_pl:
                pose = unreal.AnimPoseExtensions.get_anim_pose_at_time(dup, t, opts_pl)
                tf = unreal.AnimPoseExtensions.get_bone_pose(pose, paw_b, unreal.AnimPoseSpaces.WORLD)
                vals.append(1.0 if float(tf.translation.z) <= 1.35 else 0.0)
            AL.add_curve(dup, cname, FLOAT, False)
            AL.add_float_curve_keys(dup, cname, [float(t) for t in times_pl], [float(v) for v in vals])
    # Ensure looping clips have bLoop=True so PoseSearchDatabase indexes full cycles & loops seamlessly without truncation!
    aname_l = aname.lower()
    is_loop_clip = any(tok in aname_l for tok in (
        "idle", "walk", "trot", "gallop", "fall", "hover", "slowswim", "fastswim", "alert", "carry", "cruise"
    ))
    dup.set_editor_property("loop", bool(is_loop_clip))
    # Preserve root motion on GASP/ALS-GASP locomotion/start/stop/pivot/turn clips (synced from RAW_ANIMS) so PoseSearchDatabase indexes real trajectory velocity;
    # lock root on ALS (BlendSpacePlayer/SequencePlayer don't strip root motion under RootMotionFromMontagesOnly), Vault/Mantle montages, and aquatic Fish clips.
    if not IS_AQUATIC and (ARCH == "als" or "vault" in aname.lower() or "mantle" in aname.lower()):
        dup.set_editor_property("enable_root_motion", False)
        dup.set_editor_property("force_root_lock", True)
    elif IS_AQUATIC:
        dup.set_editor_property("enable_root_motion", False)
        dup.set_editor_property("force_root_lock", True)
    else:
        src_obj = unreal.load_asset(src_pkg)
        if src_obj:
            dup.set_editor_property("enable_root_motion", bool(src_obj.get_editor_property("enable_root_motion")))
            dup.set_editor_property("force_root_lock", bool(src_obj.get_editor_property("force_root_lock")))
    EA.save_asset(dst_pkg, only_if_is_dirty=False)
    BAKED_ANIMS[aname] = dst_pkg


def p_baked(*kws):
    for kw in kws:
        for nm, pkg in BAKED_ANIMS.items():
            if kw.lower() in nm.lower():
                return pkg
    return next(iter(BAKED_ANIMS.values()))


def pick_all_baked(*kws):
    out = []
    seen = set()
    for kw in kws:
        for nm, pkg in sorted(BAKED_ANIMS.items()):
            if kw.lower() in nm.lower() and pkg not in seen:
                seen.add(pkg)
                out.append(pkg)
    return out or [next(iter(BAKED_ANIMS.values()))]


def p_dir_baked(gait_kw, suffix):
    target_tok = f"{gait_kw}_{suffix}".lower()
    for nm, pkg in BAKED_ANIMS.items():
        if target_tok in nm.lower():
            return pkg
    return p_baked(gait_kw)


DOG_MONTAGES = {}
if not IS_AQUATIC:
    montage_folder = f"{TARGET_ROOT}/Montages"
    EA.make_directory(montage_folder)
    for mname, clip_kw, is_vault in (("AM_Dog_Vault", "Vault", True), ("AM_Dog_Mantle", "Mantle", False)):
        src_pkg = p_baked(clip_kw, "Dog_Jump")
        src_seq = unreal.load_asset(src_pkg)
        mlen = float(src_seq.get_play_length()) if src_seq else 0.75
        m_notifies = [
            {
                "type": "motion_warping",
                "start_time": round(mlen * 0.05, 3),
                "duration": round(mlen * 0.35, 3),
                "properties": {
                    "root_motion_modifier": {
                        "warp_target_name": "FrontLedge",
                        "b_warp_translation": True,
                        "b_warp_rotation": True,
                        "b_ignore_z_axis": False,
                    }
                },
            },
        ]
        if is_vault:
            m_notifies.append({
                "type": "motion_warping",
                "start_time": round(mlen * 0.45, 3),
                "duration": round(mlen * 0.45, 3),
                "properties": {
                    "root_motion_modifier": {
                        "warp_target_name": "BackFloor",
                        "b_warp_translation": True,
                        "b_warp_rotation": False,
                        "b_ignore_z_axis": False,
                    }
                },
            })
        mres = json.loads(
            AnimLocoTraversalMontageTools.create_or_update_montage_full(
                montage_folder,
                mname,
                src_pkg,
                slot_name="DefaultSlot",
                blend_in_time=0.10,
                blend_out_time=0.15,
                section_name="Default",
                notifies_json=json.dumps(m_notifies),
                dry_run=False,
            )
        )
        if not mres.get("ok"):
            raise RuntimeError(f"Failed creating {mname}: {mres}")
        DOG_MONTAGES[mname] = f"{montage_folder}/{mname}"


# ==============================================================================
# STEP 2: Build PoseSearch Schemas + PSN + Populated Databases (GASP & ALS-GASP)
# ==============================================================================
db_report = []
cht_db_path = ""
schemas_out = {}
if ARCH in ("gasp", "als-gasp"):
    def make_ps_schema(name, mode_key):
        folder = f"{TARGET_ROOT}/PoseSearch"
        path = f"{folder}/{name}"
        schema = PS.create_schema_asset(folder, name, SKEL_ASSET)
        rs = unreal.PoseSearchRoledSkeleton()
        rs.set_editor_property("skeleton", SKEL_ASSET)
        schema.set_editor_property("skeletons", [rs])
        schema.set_editor_property("sample_rate", 30)
        schema.set_editor_property("data_preprocessor", unreal.PoseSearchDataPreprocessor.NORMALIZE_WITH_COMMON_SCHEMA)

        traj = unreal.new_object(unreal.PoseSearchFeatureChannel_Trajectory, outer=schema)
        traj.set_editor_property("weight", 5.0 if IS_AQUATIC and mode_key == "stop" else (3.5 if IS_AQUATIC else 12.0))
        samples = [
            {"offset": -0.05, "flags": 32, "weight": 0.3},
            {"offset": 0.0, "flags": 144, "weight": 1.0},
            {"offset": 0.35, "flags": 160, "weight": 1.0},
            {"offset": 0.7, "flags": 176, "weight": 1.0},
        ]
        traj.set_editor_property("samples", [
            struct_from_text(unreal.PoseSearchTrajectorySample, f"(Offset={s['offset']},Flags={s['flags']},Weight={s['weight']})")
            for s in samples
        ])
        group = unreal.new_object(unreal.PoseSearchFeatureChannel_Group, outer=schema)
        subs = []

        def add_ch(cls, bname, w, orig=None, is_heading=False):
            ch = unreal.new_object(cls, outer=group)
            ch.set_editor_property("bone", struct_from_text(unreal.BoneReference, bone_ref(bname)))
            if orig:
                ch.set_editor_property("origin_bone", struct_from_text(unreal.BoneReference, bone_ref(orig)))
            ch.set_editor_property("weight", float(w))
            ch.set_editor_property("input_query_pose", unreal.InputQueryPose.USE_CONTINUING_POSE)
            if is_heading:
                ch.set_editor_property("heading_axis", getattr(unreal.HeadingAxis, HEADING_AXIS))
            subs.append(ch)

        if IS_AQUATIC:
            # 3D wave-phase PoseSearch channels (zero ground foot channels!)
            for wb in [b for b in WAVE_BONES if b in ("SpineMid_1", "SpineMid_2", "SpineMid_3", "CaudalTail_1", "CaudalTail_2", "CaudalTail_3", "CaudalTail_4")][:4]:
                add_ch(unreal.PoseSearchFeatureChannel_Position, wb, 1.0, BODY_BONE)
                add_ch(unreal.PoseSearchFeatureChannel_Velocity, wb, 0.4, None)
            add_ch(unreal.PoseSearchFeatureChannel_Heading, BODY_BONE, 0.5, is_heading=True)
        else:
            # Quadruped 4-paw channels!
            for paw in LIMB_ENDS[:4]:
                add_ch(unreal.PoseSearchFeatureChannel_Position, paw, 1.0, BODY_BONE)
                add_ch(unreal.PoseSearchFeatureChannel_Velocity, paw, 0.35, None)
            add_ch(unreal.PoseSearchFeatureChannel_Heading, BODY_BONE, 0.25, is_heading=True)

        group.set_editor_property("sub_channels", subs)
        schema.set_editor_property("channels", [traj, group])
        EA.save_asset(path, only_if_is_dirty=False)
        return path, schema

    schemas_out = {
        "default": make_ps_schema("PSS_Default", "default"),
        "idle": make_ps_schema("PSS_Idle", "idle"),
        "stop": make_ps_schema("PSS_Stop", "stop"),
    }
    ns_path = f"{TARGET_ROOT}/PoseSearch/PSN_Default_All"
    jcall(GC.create_or_update_normalization_set, {
        "package_path": f"{TARGET_ROOT}/PoseSearch", "asset_name": "PSN_Default_All",
        "target_path": ns_path, "dry_run": False, "databases": [],
    })
    norm_set = unreal.load_asset(ns_path)

    if IS_AQUATIC:
        db_defs = [
            ("Idles", "idle", [p_baked("HoverIdle")]),
            ("TurnInPlace", "default", [p_baked("Turn_L90"), p_baked("Turn_R90")]),
            ("SlowSwim", "default", [p_baked("SlowSwim")]),
            ("FastSwim", "default", [p_baked("FastSwim")]),
            ("Starts", "default", [p_baked("DashStart")]),
            ("Stops", "stop", [p_baked("SwimStop")]),
            ("PitchUp", "default", [p_baked("PitchUpSwim")]),
            ("PitchDown", "default", [p_baked("PitchDownSwim")]),
        ]
    else:
        db_defs = [
            ("Idles", "idle", pick_all_baked("Dog_Idle")),
            ("TurnInPlace", "default", pick_all_baked("Turn_L90", "Turn_R90", "Turn_L180", "Turn_R180")),
            ("Walk_Loops", "default", [p_dir_baked("Dog_Walk", "F")]),
            ("Trot_Loops", "default", [p_dir_baked("Dog_Trot", "F")]),
            ("Gallop_Loops", "default", [p_dir_baked("Dog_Gallop", "F")]),
            ("Starts", "default", pick_all_baked("Dog_Start")),
            ("Pivots", "default", pick_all_baked("Dog_Pivot")),
            ("Stops", "stop", pick_all_baked("Dog_Stop")),
            ("Jumps", "default", pick_all_baked("Dog_Jump", "Dog_Fall")),
            ("Lands", "stop", pick_all_baked("Dog_Land")),
        ]
    db_folder = f"{TARGET_ROOT}/PoseSearch/Databases"
    db_objs = {}
    norm_paths = []
    for gid, skey, seq_paths in db_defs:
        db_name = f"PSD_{gid}"
        db_path = f"{db_folder}/{db_name}"
        _, sch_obj = schemas_out[skey]
        db = PS.create_database_asset(db_folder, db_name, sch_obj)
        PS.clear_database_animations(db)
        added = 0
        for spkg in seq_paths:
            ao = unreal.load_asset(spkg)
            if ao and PS.add_database_animation(db, ao, unreal.PoseSearchMirrorOption.UNMIRRORED_ONLY, False, 0.0, 0.0):
                added += 1
        if IS_AQUATIC:
            db.set_editor_property("continuing_pose_cost_bias", -0.18)
            db.set_editor_property("looping_cost_bias", -0.06)
        elif gid in ("Walk_Loops", "Trot_Loops", "Gallop_Loops"):
            db.set_editor_property("continuing_pose_cost_bias", -10.0)
            db.set_editor_property("looping_cost_bias", -0.10)
        else:
            db.set_editor_property("continuing_pose_cost_bias", 0.0)
            db.set_editor_property("looping_cost_bias", 0.0)
        db.set_editor_property("exclude_from_database_parameters", unreal.FloatInterval(min=0.0, max=0.0))
        db.set_editor_property("pose_search_mode", unreal.PoseSearchMode.BRUTE_FORCE if added < 2 else unreal.PoseSearchMode.PCAKD_TREE)
        if norm_set:
            db.set_editor_property("normalization_set", norm_set)
        poses = int(PS.build_database_index(db))
        if poses <= 0:
            db.set_editor_property("pose_search_mode", unreal.PoseSearchMode.BRUTE_FORCE)
            poses = int(PS.build_database_index(db))
        EA.save_asset(db_path, only_if_is_dirty=False)
        db_objs[gid] = db_path
        norm_paths.append(db_path)
        db_report.append({"id": gid, "path": db_path, "anims": added, "poses": poses})
    jcall(GC.create_or_update_normalization_set, {
        "package_path": f"{TARGET_ROOT}/PoseSearch", "asset_name": "PSN_Default_All",
        "target_path": ns_path, "dry_run": False, "databases": norm_paths,
    })
    EA.save_asset(ns_path, only_if_is_dirty=False)
    for _np in norm_paths:
        _dbo = unreal.load_asset(_np)
        if _dbo:
            PS.build_database_index(_dbo)
            EA.save_asset(_np, only_if_is_dirty=False)

# ==============================================================================
# STEP 3: Clear stale BP->ABP link first (so BlendSpaces have 0 referencers), then build BlendSpaces (ALS) or Layer Interfaces + Sub-ABPs (ALS-GASP)
# ==============================================================================
import gc as _gc
if EA.does_asset_exist(ABP_PATH):
    if EA.does_asset_exist(BP_PATH):
        try:
            for gn_clr in ("EventGraph", "CycleOverlay", "TryTraversalAction"):
                for n in list(B.get_nodes_in_graph(BP_PATH, gn_clr, 0, "", False) or []):
                    if "FunctionEntry" not in str(n.node_type) and "ReceiveTick" not in str(n.node_type) and "Tick" not in str(n.node_title) and "BeginPlay" not in str(n.node_title):
                        B.delete_node(BP_PATH, gn_clr, str(n.node_id))
            _bp_old = unreal.load_asset(BP_PATH)
            _bp_cdo = unreal.get_default_object(_bp_old.generated_class()) if _bp_old and _bp_old.generated_class() else None
            if _bp_cdo:
                _bp_cdo.get_editor_property("mesh").set_anim_instance_class(None)
            unreal.BlueprintEditorLibrary.compile_blueprint(_bp_old)
            EA.save_asset(BP_PATH, only_if_is_dirty=False)
        except Exception:
            pass
    EA.delete_asset(ABP_PATH)
    _gc.collect()
    unreal.SystemLibrary.collect_garbage()

bs_paths = {}
if ARCH == "als":
    bs_folder = f"{TARGET_ROOT}/BlendSpaces"
    EA.make_directory(bs_folder)
    if IS_AQUATIC:
        s_hover = unreal.load_asset(p_baked("HoverIdle"))
        s_slow = unreal.load_asset(p_baked("SlowSwim"))
        s_fast = unreal.load_asset(p_baked("FastSwim"))
        s_up = unreal.load_asset(p_baked("PitchUpSwim"))
        s_dn = unreal.load_asset(p_baked("PitchDownSwim"))
        delete_if_exists(f"{bs_folder}/BS_Fish_Swim3D")
        _gc.collect()
        unreal.SystemLibrary.collect_garbage()
        bs = GL.create_blend_space(
            bs_folder, "BS_Fish_Swim3D", SKEL_ASSET,
            "SpeedRatio", 0.0, 3.0, 3, "PitchDeg", -60.0, 60.0, 4,
            [s_hover, s_slow, s_fast, s_dn, s_up],
            [0.0, 1.0, 3.0, 1.5, 1.5],
            [0.0, 0.0, 0.0, -45.0, 45.0],
            0.0,
        )
        if not bs:
            raise RuntimeError("Failed to create BS_Fish_Swim3D")
        EA.save_asset(f"{bs_folder}/BS_Fish_Swim3D", only_if_is_dirty=False)
        bs_paths["main"] = f"{bs_folder}/BS_Fish_Swim3D"
    else:
        bs_anims = []
        bs_gait = []
        bs_dir = []
        for g_val, g_kw in ((1.0, "Dog_Walk"), (2.0, "Dog_Trot"), (3.0, "Dog_Gallop")):
            for d_ang, d_suf in ((-180.0, "B"), (-90.0, "L"), (0.0, "F"), (90.0, "R"), (180.0, "B")):
                bs_anims.append(unreal.load_asset(p_dir_baked(g_kw, d_suf)))
                bs_gait.append(g_val)
                bs_dir.append(d_ang)
        delete_if_exists(f"{bs_folder}/BS_Dog_Locomotion")
        _gc.collect()
        unreal.SystemLibrary.collect_garbage()
        bs = GL.create_blend_space(
            bs_folder, "BS_Dog_Locomotion", SKEL_ASSET,
            "Gait", 1.0, 3.0, 2, "Direction", -180.0, 180.0, 4,
            bs_anims,
            bs_gait,
            bs_dir,
            0.12,
        )
        if not bs:
            raise RuntimeError("Failed to create BS_Dog_Locomotion")
        EA.save_asset(f"{bs_folder}/BS_Dog_Locomotion", only_if_is_dirty=False)
        bs_paths["main"] = f"{bs_folder}/BS_Dog_Locomotion"

ali_base_path = ""
ali_pose_path = ""
lb_abp_path = ""
if ARCH == "als-gasp":
    layer_dir = f"{TARGET_ROOT}/Layers"
    EA.make_directory(layer_dir)
    ali_base_path = f"{layer_dir}/ALI_OverlayBase"
    ali_pose_path = f"{layer_dir}/ALI_OverlayPose"
    lb_abp_path = f"{layer_dir}/ABP_LayerBlending"
    for pth, lname in ((ali_base_path, "OverlayBase"), (ali_pose_path, "OverlayPose")):
        if not EA.does_asset_exist(pth):
            r_ali = json.loads(LL.create_anim_layer_interface(layer_dir, pth.rsplit("/", 1)[-1], json.dumps([{"name": lname}])))
            if not r_ali.get("ok"):
                raise RuntimeError(f"ALI creation failed: {r_ali}")
        ali_bp = unreal.load_asset(pth)
        ali_bp.set_editor_property("target_skeleton", SKEL_ASSET)
        unreal.BlueprintEditorLibrary.compile_blueprint(ali_bp)
        EA.save_asset(pth, only_if_is_dirty=False)
    # Create 100% engine-native ABP_LayerBlending with strict domain isolation!
    if EA.does_asset_exist(lb_abp_path):
        lb_bp = unreal.load_asset(lb_abp_path)
        for n in list(B.get_nodes_in_graph(lb_abp_path, "AnimGraph", 0, "", False) or []):
            if "AnimGraphNode_Root" not in str(n.node_type):
                B.delete_node(lb_abp_path, "AnimGraph", str(n.node_id))
    else:
        jcall(GC.create_blueprint_asset, {
            "package_path": layer_dir, "asset_name": "ABP_LayerBlending",
            "blueprint_type": "AnimBlueprint", "parent_class": "/Script/Engine.AnimInstance",
            "skeleton": SKEL_PKG, "target_path": lb_abp_path, "dry_run": False,
        })
    # Add 2 LinkedInputPoses: LocomotionInput, OverlayPose -> LayeredBoneBlend (ONLY neck/head or anterior head/fins!) -> Root
    lb_bp = unreal.load_asset(lb_abp_path)
    lb_root = find_root_id(lb_abp_path, "AnimGraph")
    inp_loco = make_ag(lb_abp_path, "AnimGraph", "AnimGraphNode_LinkedInputPose", -600, -100)
    inp_ov = make_ag(lb_abp_path, "AnimGraph", "AnimGraphNode_LinkedInputPose", -600, 120)
    n_lo = GL.find_graph_node(lb_bp, "AnimGraph", inp_loco)
    nl_s = n_lo.get_editor_property("node"); nl_s.set_editor_property("name", unreal.Name("LocomotionInput")); n_lo.set_editor_property("node", nl_s)
    n_ov = GL.find_graph_node(lb_bp, "AnimGraph", inp_ov)
    no_s = n_ov.get_editor_property("node"); no_s.set_editor_property("name", unreal.Name("OverlayPose")); n_ov.set_editor_property("node", no_s)
    lbb = make_ag(lb_abp_path, "AnimGraph", "AnimGraphNode_LayeredBoneBlend", -220, 0)
    configure_lbb(lb_abp_path, "AnimGraph", lbb, OVERLAY_BRANCH_FILTERS, ms_rot=True)
    wire_ag(lb_abp_path, "AnimGraph", inp_loco, "Pose", lbb, "BasePose")
    wire_ag(lb_abp_path, "AnimGraph", inp_ov, "Pose", lbb, "BlendPoses_0")
    wire_ag(lb_abp_path, "AnimGraph", lbb, "Pose", lb_root, "Result")
    lb_rep = json.loads(GL.compile_blueprint_with_report_to_json(lb_abp_path))
    if not lb_rep.get("ok"):
        raise RuntimeError(f"ABP_LayerBlending compile failed: {lb_rep}")
    EA.save_asset(lb_abp_path, only_if_is_dirty=False)

# ==============================================================================
# STEP 4: Build Main Native AnimBlueprint (ABP_<Species>_<Arch>)
# ==============================================================================
if EA.does_asset_exist(ABP_PATH):
    abp = unreal.load_asset(ABP_PATH)
    for nd in list(GL.list_graph_nodes(abp) or []):
        if nd.get_class().get_name() == "AnimGraphNode_Root":
            continue
        outer = nd.get_outer()
        if outer and outer.get_name() == "AnimGraph":
            try:
                outer.remove_node(nd)
            except Exception:
                pass
    for gn_clear in (
        "AnimGraph", "EventGraph", "Update_MotionMatching", "Update_MotionMatching_PostSelection",
        "OverlayBase", "OverlayPose", "Idle", "Start", "Moving", "Pivot", "Stop",
        "Jump", "Fall", "Land", "TurnL", "TurnR", "TurnL180", "TurnR180", "Hover", "Swimming",
    ):
        for n in list(B.get_nodes_in_graph(ABP_PATH, gn_clear, 0, "", False) or []):
            if (
                "AnimGraphNode_Root" not in str(n.node_type)
                and "AnimGraphNode_StateResult" not in str(n.node_type)
                and "FunctionEntry" not in str(n.node_type)
                and "BlueprintUpdateAnimation" not in str(n.node_title)
            ):
                B.delete_node(ABP_PATH, gn_clear, str(n.node_id))
else:
    jcall(GC.create_blueprint_asset, {
        "package_path": TARGET_ROOT, "asset_name": ABP_NAME,
        "blueprint_type": "AnimBlueprint", "parent_class": "/Script/Engine.AnimInstance",
        "skeleton": SKEL_PKG, "target_path": ABP_PATH, "dry_run": False,
    })
    abp = unreal.load_asset(ABP_PATH)
if ARCH == "als-gasp":
    LL.implement_anim_layer_interface(ABP_PATH, ali_base_path, "[]")
    LL.implement_anim_layer_interface(ABP_PATH, ali_pose_path, "[]")
    for lg in ("OverlayBase", "OverlayPose"):
        for n in list(B.get_nodes_in_graph(ABP_PATH, lg, 0, "", False) or []):
            if "AnimGraphNode_Root" not in str(n.node_type):
                B.delete_node(ABP_PATH, lg, str(n.node_id))

# Member vars shared across species + arch-specific
VARS = [
    {"name": "Speed2D", "type": "double", "default": "0.0"},
    {"name": "Speed3D", "type": "double", "default": "0.0"},
    {"name": "VerticalSpeed", "type": "double", "default": "0.0"},
    {"name": "GaitIndex", "type": "double", "default": "1.0"},
    {"name": "Stride", "type": "double", "default": "0.0"},
    {"name": "PitchDeg", "type": "double", "default": "0.0"},
    {"name": "bIsMoving", "type": "bool", "default": "false"},
    {"name": "bIsInAir", "type": "bool", "default": "false"},
    {"name": "bTurnL", "type": "bool", "default": "false"},
    {"name": "bTurnR", "type": "bool", "default": "false"},
    {"name": "OverlayIndex", "type": "int", "default": "0"},
    {"name": "AimHeadRot", "type": "rotator"},
    {"name": "AimHeadAlpha", "type": "double", "default": "0.0"},
    {"name": "BodyPitchRot", "type": "rotator"},
    {"name": "PawIKAlpha", "type": "double", "default": "0.0"},
    {"name": "PawIKAlpha_0", "type": "double", "default": "0.0"},
    {"name": "PawIKAlpha_1", "type": "double", "default": "0.0"},
    {"name": "PawIKAlpha_2", "type": "double", "default": "0.0"},
    {"name": "PawIKAlpha_3", "type": "double", "default": "0.0"},
    {"name": "PawTarget_0", "type": "vector"},
    {"name": "PawTarget_1", "type": "vector"},
    {"name": "PawTarget_2", "type": "vector"},
    {"name": "PawTarget_3", "type": "vector"},
    {"name": "PlantedWorld_0", "type": "vector"},
    {"name": "PlantedWorld_1", "type": "vector"},
    {"name": "PlantedWorld_2", "type": "vector"},
    {"name": "PlantedWorld_3", "type": "vector"},
    {"name": "bPawLocked_0", "type": "bool", "default": "false"},
    {"name": "bPawLocked_1", "type": "bool", "default": "false"},
    {"name": "bPawLocked_2", "type": "bool", "default": "false"},
    {"name": "bPawLocked_3", "type": "bool", "default": "false"},
    {"name": "bLockReleased_0", "type": "bool", "default": "false"},
    {"name": "bLockReleased_1", "type": "bool", "default": "false"},
    {"name": "bLockReleased_2", "type": "bool", "default": "false"},
    {"name": "bLockReleased_3", "type": "bool", "default": "false"},
    {"name": "PrevActorRot", "type": "rotator"},
    {"name": "PrevSpeed2D", "type": "double", "default": "0.0"},
    {"name": "TmpPW", "type": "vector"},
    {"name": "TmpTarget", "type": "vector"},
    {"name": "TmpLocked", "type": "bool", "default": "false"},
    {"name": "TmpReleased", "type": "bool", "default": "false"},
    {"name": "TmpAlpha", "type": "double", "default": "0.0"},
    {"name": "CachedDeltaTime", "type": "double", "default": "0.016667"},
    {"name": "OwnerChar", "type": "/Script/Engine.Character"},
    {"name": "bAscending", "type": "bool", "default": "false"},
    {"name": "bDescending", "type": "bool", "default": "false"},
    {"name": "bDashBurst", "type": "bool", "default": "false"},
    {"name": "Direction", "type": "double", "default": "0.0"},
    {"name": "StandingPlayRate", "type": "double", "default": "1.0"},
    {"name": "bIsStarting", "type": "bool", "default": "false"},
    {"name": "bIsPivoting", "type": "bool", "default": "false"},
    {"name": "bJustLanded", "type": "bool", "default": "false"},
    {"name": "bTurn180", "type": "bool", "default": "false"},
    {"name": "bWasMoving", "type": "bool", "default": "false"},
    {"name": "bWasInAir", "type": "bool", "default": "false"},
    {"name": "bDoingTraversal", "type": "bool", "default": "false"},
    {"name": "StartTimer", "type": "double", "default": "0.0"},
    {"name": "LandTimer", "type": "double", "default": "0.0"},
    {"name": "IdleDwellTimer", "type": "double", "default": "1.0"},
    {"name": "bCanExitToIdle", "type": "bool", "default": "false"},
]
if ARCH in ("gasp", "als-gasp"):
    VARS.extend([
        {"name": "Trajectory", "type": "/Script/Engine.TransformTrajectory"},
        {"name": "TrajectoryData", "type": "/Script/PoseSearch.PoseSearchTrajectoryData"},
        {"name": "TrajectoryCollision", "type": "/Script/PoseSearch.PoseSearchTrajectory_WorldCollisionResults"},
        {"name": "PreviousDesiredControllerYaw", "type": "float", "default": "0.0"},
        {"name": "Velocity", "type": "vector"},
        {"name": "ValidDatabases", "type": "/Script/PoseSearch.PoseSearchDatabase", "container": "array"},
        {"name": "CurrentSelectedDatabase", "type": "/Script/PoseSearch.PoseSearchDatabase"},
        {"name": "CurrentSelectedAnim", "type": "/Script/CoreUObject.Object"},
        {"name": "SearchCost", "type": "double", "default": "0.0"},
        {"name": "MMBlendTime", "type": "double", "default": "0.18" if IS_AQUATIC else "0.16"},
        {"name": "OffsetRootTranslationMode", "type": "/Script/AnimationWarpingRuntime.EOffsetRootBoneMode"},
        {"name": "OffsetRootRotationMode", "type": "/Script/AnimationWarpingRuntime.EOffsetRootBoneMode"},
        {"name": "ChooserTable_DB", "type": "/Script/Chooser.ChooserTable"},
    ])
jcall(GC.manage_blueprint_variables, {"blueprint": ABP_PATH, "target_path": ABP_PATH, "variables": VARS, "dry_run": False})
unreal.BlueprintEditorLibrary.compile_blueprint(abp)

# Build CHT_PoseSearchDatabases (for GASP & ALS-GASP)
cht_obj = None
if ARCH in ("gasp", "als-gasp"):
    ctx_cls = abp.generated_class()
    cht_folder = f"{TARGET_ROOT}/Choosers"
    cht_db_path = f"{cht_folder}/CHT_PoseSearchDatabases"
    cht_obj = CH.create_chooser_table(cht_folder, "CHT_PoseSearchDatabases", ctx_cls)
    if IS_AQUATIC:
        for ct, pr in (("float", "Speed3D"), ("bool", "bIsMoving"), ("bool", "bAscending"), ("bool", "bDescending"), ("bool", "bDashBurst"), ("bool", "bTurnL"), ("bool", "bTurnR")):
            (CH.add_float_range_column if ct == "float" else CH.add_bool_column)(cht_obj, pr)
        def add_r(gid, cells):
            if gid in db_objs:
                CH.add_chooser_row(cht_obj, unreal.load_asset(db_objs[gid]), cells)
        add_r("Idles", ["*,20", "false", "false", "false", "false", "false", "false"])
        add_r("TurnInPlace", ["*,*", "false", "any", "any", "any", "true", "any"])
        add_r("TurnInPlace", ["*,*", "false", "any", "any", "any", "any", "true"])
        add_r("PitchUp", ["*,*", "true", "true", "false", "any", "any", "any"])
        add_r("PitchDown", ["*,*", "true", "false", "true", "any", "any", "any"])
        add_r("FastSwim", ["*,*", "true", "false", "false", "true", "any", "any"])
        add_r("SlowSwim", ["*,*", "true", "false", "false", "false", "any", "any"])
        add_r("Stops", ["20,*", "false", "any", "any", "any", "any", "any"])
        add_r("Idles", ["*,*", "any", "any", "any", "any", "any", "any"])
    else:
        for ct, pr in (
            ("float", "Speed2D"), ("bool", "bIsMoving"), ("bool", "bIsInAir"),
            ("float", "GaitIndex"), ("bool", "bTurnL"), ("bool", "bTurnR"),
            ("bool", "bIsStarting"), ("bool", "bIsPivoting"), ("bool", "bJustLanded"),
        ):
            (CH.add_float_range_column if ct == "float" else CH.add_bool_column)(cht_obj, pr)
        def add_r(gid, cells):
            if gid in db_objs:
                CH.add_chooser_row(cht_obj, unreal.load_asset(db_objs[gid]), cells)
        add_r("Jumps",        ["*,*",  "any",   "true",  "*,*",     "any",   "any",   "any",   "any",   "any"])
        add_r("Lands",        ["*,*",  "any",   "false", "*,*",     "any",   "any",   "any",   "any",   "true"])
        add_r("TurnInPlace",  ["*,5",  "false", "false", "*,*",     "true",  "any",   "false", "false", "false"])
        add_r("TurnInPlace",  ["*,5",  "false", "false", "*,*",     "any",   "true",  "false", "false", "false"])
        add_r("Pivots",       ["*,*",  "true",  "false", "*,*",     "any",   "any",   "any",   "true",  "false"])
        add_r("Starts",       ["*,*",  "true",  "false", "1.5,*",   "any",   "any",   "true",  "any",   "false"])
        add_r("Walk_Loops",   ["*,*",  "true",  "false", "0,1.5",   "any",   "any",   "any",   "false", "false"])
        add_r("Trot_Loops",   ["*,*",  "true",  "false", "1.5,2.5", "any",   "any",   "false", "false", "false"])
        add_r("Gallop_Loops", ["*,*",  "true",  "false", "2.5,*",   "any",   "any",   "false", "false", "false"])
        add_r("Stops",        ["20,*", "false", "false", "*,*",     "any",   "any",   "any",   "any",   "false"])
        add_r("Idles",        ["*,20", "false", "false", "*,*",     "false", "false", "any",   "any",   "false"])
    cht_obj.set_editor_property("output_object_type", unreal.PoseSearchDatabase)
    CH.compile_chooser(cht_obj)
    EA.save_asset(cht_db_path, only_if_is_dirty=False)
    cdo = unreal.get_default_object(abp.generated_class())
    cdo.set_editor_property("ChooserTable_DB", cht_obj)
    td = unreal.PoseSearchTrajectoryData()
    td.import_text("(RotateTowardsMovementSpeed=0.0,MaxControllerYawRate=0.0,BendVelocityTowardsAcceleration=0.0)")
    cdo.set_editor_property("TrajectoryData", td)
    try:
        cdo.set_editor_property("root_motion_mode", unreal.RootMotionMode.ROOT_MOTION_FROM_MONTAGES_ONLY)
    except Exception:
        pass

# --- Build Overlay blend source (distinct clips per state!)
def build_overlay_mux(bp_path, graph, x, y):
    ov_clips = (
        [p_baked("CruiseOverlay"), p_baked("AlertOverlay"), p_baked("BiteOverlay")]
        if IS_AQUATIC
        else [p_baked("Dog_Idle"), p_baked("AlertOverlay"), p_baked("AttackOverlay"), p_baked("CarryOverlay")]
    )
    bl = str(AG.add_blend_by_int(bp_path, graph, len(ov_clips), float(x + 280), float(y)))
    bp_obj = unreal.load_asset(bp_path)
    nd = GL.find_graph_node(bp_obj, graph, bl)
    s = nd.get_editor_property("node")
    s.set_editor_property("blend_pose", [unreal.PoseLink() for _ in range(len(ov_clips))])
    s.set_editor_property("blend_time", [0.15] * len(ov_clips))
    nd.set_editor_property("node", s)
    GL.reconstruct_node(nd)
    bind_pin(bp_path, graph, nd.get_name(), "ActiveChildIndex", "OverlayIndex")
    for idx, cpkg in enumerate(ov_clips):
        sp = add_seq_player(bp_path, graph, cpkg, x, y + idx * 110, loop=True)
        wire_ag(bp_path, graph, sp, "Pose", nd.get_name(), f"BlendPose_{idx}")
    return nd.get_name()


# --- Populate AnimGraph per Architecture Identity!
root_id = find_root_id(ABP_PATH, "AnimGraph")
if ARCH in ("gasp", "als-gasp"):
    # MotionMatching base node + BlendStack sample graph
    mm_id = make_ag(ABP_PATH, "AnimGraph", "AnimGraphNode_MotionMatching", -1900, -100)
    default_db = db_objs.get("Idles") or next(iter(db_objs.values()))
    mm_nd = GL.find_graph_node(abp, "AnimGraph", mm_id)
    mm_s = mm_nd.get_editor_property("node")
    if IS_AQUATIC:
        mm_s.import_text(
            f'(Database="/Script/PoseSearch.PoseSearchDatabase\'{default_db}.{default_db.rsplit("/",1)[-1]}\'",'
            f'PlayRate=(Min=0.75,Max=1.05),BlendTime=0.18,BlendOption=HermiteCubic,bUseInertialBlend=False,'
            f'PoseJumpThresholdTime=(Min=-0.12,Max=0.12),PoseReselectHistory=0.12,SearchThrottleTime=0.08)'
        )
    else:
        mm_s.import_text(
            f'(Database="/Script/PoseSearch.PoseSearchDatabase\'{default_db}.{default_db.rsplit("/",1)[-1]}\'",'
            f'PlayRate=(Min=1.00,Max=1.00),BlendTime=0.16,BlendOption=HermiteCubic,bUseInertialBlend=False,'
            f'PoseJumpThresholdTime=(Min=-0.50,Max=0.50),PoseReselectHistory=0.0,SearchThrottleTime=0.04)'
        )
    mm_nd.set_editor_property("node", mm_s)
    jcall(GC.set_anim_node_properties, {
        "blueprint": ABP_PATH, "graph": "AnimGraph", "node_id": mm_id,
        "pin_defaults": {"Database": f"{default_db}.{default_db.rsplit('/',1)[-1]}"},
        "target_path": ABP_PATH, "dry_run": False,
    })
    jcall(GC.bind_property_access_path, {"blueprint": ABP_PATH, "graph": "AnimGraph", "node_id": mm_id, "property_name": "BlendTime", "property_path": "MMBlendTime", "target_path": ABP_PATH, "dry_run": False})
    if not IS_AQUATIC:
        jcall(GC.bind_property_access_path, {"blueprint": ABP_PATH, "graph": "AnimGraph", "node_id": mm_id, "property_name": "PlayRateMultiplier", "property_path": "StandingPlayRate", "target_path": ABP_PATH, "dry_run": False})

    # Base pose output
    if ARCH == "als-gasp":
        # Populate OverlayPose linked layer graph with real distinct Overlay mux!
        ov_root = find_root_id(ABP_PATH, "OverlayPose")
        ov_mux = build_overlay_mux(ABP_PATH, "OverlayPose", -500, 0)
        wire_ag(ABP_PATH, "OverlayPose", ov_mux, "Pose", ov_root, "Result")
        # In Main AnimGraph: LinkedAnimLayer(ALI_OverlayBase) + LinkedAnimLayer(ALI_OverlayPose) -> ABP_LayerBlending (STRICT isolation!)
        ll_base = json.loads(LL.add_and_bind_linked_anim_node(ABP_PATH, "AnimGraph", "layer", ali_base_path, "OverlayBase", "", "{}", False, "{}"))["data"]["node"]
        ll_pose = json.loads(LL.add_and_bind_linked_anim_node(ABP_PATH, "AnimGraph", "layer", ali_pose_path, "OverlayPose", "", "{}", False, "{}"))["data"]["node"]
        lag = json.loads(LL.add_and_bind_linked_anim_node(ABP_PATH, "AnimGraph", "graph", "", "", f"{lb_abp_path}.ABP_LayerBlending_C", "{}", False, "{}"))["data"]["node"]
        wire_ag(ABP_PATH, "AnimGraph", mm_id, pose_pin(ABP_PATH, "AnimGraph", mm_id, False), lag, "LocomotionInput")
        wire_ag(ABP_PATH, "AnimGraph", ll_pose, pose_pin(ABP_PATH, "AnimGraph", ll_pose, False), lag, "OverlayPose")
        cur_nid, cx = lag, -1100
    else:
        cur_nid, cx = mm_id, -1550

    orb_id = make_ag(ABP_PATH, "AnimGraph", "AnimGraphNode_OffsetRootBone", cx, -100)
    orb_nd = GL.find_graph_node(abp, "AnimGraph", orb_id)
    orb_s = orb_nd.get_editor_property("node")
    orb_s.import_text('(EvaluationMode=Graph,TranslationMode=Release,RotationMode=Release,TranslationHalflife=0.2,RotationHalfLife=0.1,bOnGround=True)')
    orb_nd.set_editor_property("node", orb_s)
    jcall(GC.bind_property_access_path, {"blueprint": ABP_PATH, "graph": "AnimGraph", "node_id": orb_id, "property_name": "TranslationMode", "property_path": "OffsetRootTranslationMode", "target_path": ABP_PATH, "dry_run": False})
    jcall(GC.bind_property_access_path, {"blueprint": ABP_PATH, "graph": "AnimGraph", "node_id": orb_id, "property_name": "RotationMode", "property_path": "OffsetRootRotationMode", "target_path": ABP_PATH, "dry_run": False})
    wire_ag(ABP_PATH, "AnimGraph", cur_nid, pose_pin(ABP_PATH, "AnimGraph", cur_nid, False), orb_id, pose_pin(ABP_PATH, "AnimGraph", orb_id, True))

    if not IS_AQUATIC:
        slot_id = make_ag(ABP_PATH, "AnimGraph", "AnimGraphNode_Slot", cx + 220, -100)
        slot_nd = GL.find_graph_node(abp, "AnimGraph", slot_id)
        slot_s = slot_nd.get_editor_property("node")
        slot_s.set_editor_property("slot_name", unreal.Name("DefaultSlot"))
        slot_nd.set_editor_property("node", slot_s)
        wire_ag(ABP_PATH, "AnimGraph", orb_id, pose_pin(ABP_PATH, "AnimGraph", orb_id, False), slot_id, pose_pin(ABP_PATH, "AnimGraph", slot_id, True))
        pre_l2c_id = slot_id
        l2c_x = cx + 440
    else:
        pre_l2c_id = orb_id
        l2c_x = cx + 220

    l2c_id = make_ag(ABP_PATH, "AnimGraph", "AnimGraphNode_LocalToComponentSpace", l2c_x, -100)
    wire_ag(ABP_PATH, "AnimGraph", pre_l2c_id, pose_pin(ABP_PATH, "AnimGraph", pre_l2c_id, False), l2c_id, pose_pin(ABP_PATH, "AnimGraph", l2c_id, True))
    post_l2c_id, post_l2c_x = l2c_id, l2c_x + 220
    if not IS_AQUATIC:
        mb_root = make_ag(ABP_PATH, "AnimGraph", "AnimGraphNode_ModifyBone", post_l2c_x, -100)
        nd_r = GL.find_graph_node(unreal.load_asset(ABP_PATH), "AnimGraph", mb_root)
        sr = nd_r.get_editor_property("node")
        sr.import_text(f'(BoneToModify={bone_ref(ROOT_BONE)},Translation=(X=0.0,Y=0.0,Z=0.0),Rotation=(Pitch=0.0,Yaw=0.0,Roll=0.0),TranslationMode=BMM_Replace,RotationMode=BMM_Replace,ScaleMode=BMM_Ignore,TranslationSpace=BCS_ComponentSpace,RotationSpace=BCS_ComponentSpace,Alpha=1.0)')
        nd_r.set_editor_property("node", sr)
        GL.reconstruct_node(nd_r)
        wire_ag(ABP_PATH, "AnimGraph", l2c_id, pose_pin(ABP_PATH, "AnimGraph", l2c_id, False), mb_root, pose_pin(ABP_PATH, "AnimGraph", mb_root, True))
        post_l2c_id = mb_root
        post_l2c_x += 210
    cur_nid, cx = add_aim_and_pitch_nodes(ABP_PATH, "AnimGraph", post_l2c_id, post_l2c_x, -100, include_pitch=True)
    if not IS_AQUATIC:
        cur_nid, cx = add_quad_ik_nodes(ABP_PATH, "AnimGraph", cur_nid, cx, -100)
    c2l_id = make_ag(ABP_PATH, "AnimGraph", "AnimGraphNode_ComponentToLocalSpace", cx, -100)
    wire_ag(ABP_PATH, "AnimGraph", cur_nid, pose_pin(ABP_PATH, "AnimGraph", cur_nid, False), c2l_id, pose_pin(ABP_PATH, "AnimGraph", c2l_id, True))
    hist_id = make_ag(ABP_PATH, "AnimGraph", "AnimGraphNode_PoseSearchHistoryCollector", cx + 220, -100)
    hist_nd = GL.find_graph_node(abp, "AnimGraph", hist_id)
    collected = ",".join(bone_ref(b) for b in ((WAVE_BONES[:4] + [BODY_BONE]) if IS_AQUATIC else (LIMB_ENDS[:4] + [BODY_BONE])))
    hist_s = hist_nd.get_editor_property("node")
    hist_s.import_text(f'(bGenerateTrajectory=False,PoseCount=10,SamplingInterval=0.04,CollectedBones=({collected}),RootBoneRecoveryTime=0.3)')
    hist_nd.set_editor_property("node", hist_s)
    hist_nd.set_editor_property("tag", "PoseHistory")
    jcall(GC.bind_property_access_path, {"blueprint": ABP_PATH, "graph": "AnimGraph", "node_id": hist_id, "property_name": "TransformTrajectory", "property_path": "Trajectory", "target_path": ABP_PATH, "dry_run": False})
    wire_ag(ABP_PATH, "AnimGraph", c2l_id, pose_pin(ABP_PATH, "AnimGraph", c2l_id, False), hist_id, pose_pin(ABP_PATH, "AnimGraph", hist_id, True))
    wire_ag(ABP_PATH, "AnimGraph", hist_id, pose_pin(ABP_PATH, "AnimGraph", hist_id, False), root_id, pose_pin(ABP_PATH, "AnimGraph", root_id, True))

else:
    # Pure ALS StateMachine + BlendSpace + Strictly Isolated LayeredBoneBlend Overlay + 4-paw IK (Dog) / 0-IK (Fish)!
    sm_name = "MainSM"
    k_sm = 2
    while unreal.find_object(None, f"{ABP_PATH}.{ABP_NAME}:AnimGraph.{sm_name}") is not None:
        sm_name = f"MainSM_{k_sm}"
        k_sm += 1
    if not any(n.get_name() == sm_name or (n.get_class().get_name() == "AnimGraphNode_StateMachine" and sm_name in str(n.get_name())) for n in (GL.list_graph_nodes(abp) or [])):
        sm_res = json.loads(SM.create_state_machine_to_json(ABP_PATH, sm_name, -1600, -100, "AnimGraph"))
    if IS_AQUATIC:
        states_def = [
            ("Hover", p_baked("HoverIdle"), None, None),
            ("Swimming", "", bs_paths["main"], ("Speed3D", "PitchDeg")),
            ("TurnL", p_baked("Turn_L90"), None, None),
            ("TurnR", p_baked("Turn_R90"), None, None),
        ]
        trans_def = [
            ("Hover", "Swimming", {"type": "bool", "variable": "bIsMoving"}),
            ("Swimming", "Hover", {"kind": "not", "child": {"type": "bool", "variable": "bIsMoving"}}),
            ("Hover", "TurnL", {"type": "bool", "variable": "bTurnL"}),
            ("TurnL", "Hover", {"kind": "not", "child": {"type": "bool", "variable": "bTurnL"}}),
            ("Hover", "TurnR", {"type": "bool", "variable": "bTurnR"}),
            ("TurnR", "Hover", {"kind": "not", "child": {"type": "bool", "variable": "bTurnR"}}),
        ]
    else:
        states_def = [
            ("Idle", p_baked("Dog_Idle"), None, None, True),
            ("Start", p_baked("Dog_Start"), None, None, False),
            ("Moving", "", bs_paths["main"], ("GaitIndex", "Direction"), True),
            ("Pivot", p_baked("Dog_Pivot"), None, None, False),
            ("Stop", p_baked("Dog_Stop"), None, None, False),
            ("Jump", p_baked("Dog_Jump"), None, None, False),
            ("Fall", p_baked("Dog_Fall"), None, None, True),
            ("Land", p_baked("Dog_Land"), None, None, False),
            ("TurnL", p_baked("Turn_L90"), None, None, True),
            ("TurnR", p_baked("Turn_R90"), None, None, True),
            ("TurnL180", p_baked("Turn_L180"), None, None, True),
            ("TurnR180", p_baked("Turn_R180"), None, None, True),
        ]
        r_mov = {"type": "bool", "variable": "bIsMoving"}
        r_not_mov = {"kind": "not", "child": r_mov}
        r_air = {"type": "bool", "variable": "bIsInAir"}
        r_not_air = {"kind": "not", "child": r_air}
        r_start = {"type": "bool", "variable": "bIsStarting"}
        r_piv = {"type": "bool", "variable": "bIsPivoting"}
        r_tl = {"type": "bool", "variable": "bTurnL"}
        r_tr = {"type": "bool", "variable": "bTurnR"}
        r_t180 = {"type": "bool", "variable": "bTurn180"}
        r_exit_idle = {"type": "bool", "variable": "bCanExitToIdle"}
        trans_def = [
            ("Idle", "Start", {"kind": "and", "children": [r_mov, r_start]}, {"blend_duration": 0.12}),
            ("Idle", "Moving", {"kind": "and", "children": [r_mov, {"kind": "not", "child": r_start}]}, {"blend_duration": 0.12}),
            ("Start", "Moving", {"kind": "and", "children": [r_mov, {"kind": "not", "child": r_start}]}),
            ("Start", "Idle", r_exit_idle, {"blend_duration": 0.22}),
            ("Moving", "Pivot", {"kind": "and", "children": [r_mov, r_piv]}, {"blend_duration": 0.24}),
            ("Pivot", "Moving", {"kind": "and", "children": [r_mov, {"kind": "not", "child": r_piv}]}, {"blend_duration": 0.24}),
            ("Pivot", "Idle", r_exit_idle, {"blend_duration": 0.24}),
            ("Moving", "Idle", r_exit_idle, {"blend_duration": 0.18}),
            ("Stop", "Moving", r_mov, {"blend_duration": 0.20}),
            ("Stop", "Idle", None, {"automatic_rule": True, "automatic_trigger_time": 0.05, "blend_duration": 0.28}),
            ("Idle", "Jump", {"kind": "and", "children": [r_air, {"type": "bool", "variable": "bAscending"}]}),
            ("Idle", "Fall", {"kind": "and", "children": [r_air, {"kind": "not", "child": {"type": "bool", "variable": "bAscending"}}]}),
            ("Start", "Jump", r_air),
            ("Moving", "Jump", {"kind": "and", "children": [r_air, {"type": "bool", "variable": "bAscending"}]}),
            ("Moving", "Fall", {"kind": "and", "children": [r_air, {"kind": "not", "child": {"type": "bool", "variable": "bAscending"}}]}),
            ("Jump", "Fall", None, {"automatic_rule": True, "automatic_trigger_time": 0.05}),
            ("Jump", "Land", r_not_air),
            ("Fall", "Land", r_not_air),
            ("Land", "Moving", r_mov),
            ("Land", "Idle", None, {"automatic_rule": True, "automatic_trigger_time": 0.05}),
            ("Idle", "TurnL", {"kind": "and", "children": [r_tl, {"kind": "not", "child": r_t180}]}),
            ("Idle", "TurnL180", {"kind": "and", "children": [r_tl, r_t180]}),
            ("TurnL", "Idle", {"kind": "or", "children": [{"kind": "not", "child": r_tl}, r_mov]}),
            ("TurnL180", "Idle", {"kind": "or", "children": [{"kind": "not", "child": r_tl}, r_mov]}),
            ("Idle", "TurnR", {"kind": "and", "children": [r_tr, {"kind": "not", "child": r_t180}]}),
            ("Idle", "TurnR180", {"kind": "and", "children": [r_tr, r_t180]}),
            ("TurnR", "Idle", {"kind": "or", "children": [{"kind": "not", "child": r_tr}, r_mov]}),
            ("TurnR180", "Idle", {"kind": "or", "children": [{"kind": "not", "child": r_tr}, r_mov]}),
        ]

    for idx, st_item in enumerate(states_def):
        sname, seq_pkg, bs_pkg, xy_vars = st_item[:4]
        st_loop = st_item[4] if len(st_item) > 4 else True
        nid = str(AG.add_state(ABP_PATH, sm_name, sname, 220.0 * (idx % 5), 140.0 * (idx // 5)))
        sg_name = sname
        for _sn in list(B.get_nodes_in_graph(ABP_PATH, sg_name, 0, "", False) or []):
            if "AnimGraphNode_StateResult" not in str(_sn.node_type):
                B.delete_node(ABP_PATH, sg_name, str(_sn.node_id))
        sr_id = find_root_id(ABP_PATH, sg_name)
        if bs_pkg:
            bp_node = make_ag(ABP_PATH, sg_name, "AnimGraphNode_BlendSpacePlayer", -320, 0)
            nd = GL.find_graph_node(abp, sg_name, bp_node)
            s = nd.get_editor_property("node")
            s.set_editor_property("blend_space", unreal.load_asset(bs_pkg))
            s.set_editor_property("loop", True)
            nd.set_editor_property("node", s)
            GL.reconstruct_node(nd)
            if IS_AQUATIC:
                bind_pin(ABP_PATH, sg_name, bp_node, "X", "SpeedRatio" if False else "GaitIndex")
                bind_pin(ABP_PATH, sg_name, bp_node, "Y", "PitchDeg")
            else:
                bind_pin(ABP_PATH, sg_name, bp_node, "X", xy_vars[0])
                bind_pin(ABP_PATH, sg_name, bp_node, "Y", xy_vars[1])
                bind_pin(ABP_PATH, sg_name, bp_node, "PlayRate", "StandingPlayRate")
            wire_ag(ABP_PATH, sg_name, bp_node, "Pose", sr_id, "Result")
        else:
            sp_node = add_seq_player(ABP_PATH, sg_name, seq_pkg, -320, 0, loop=st_loop)
            wire_ag(ABP_PATH, sg_name, sp_node, "Pose", sr_id, "Result")

    for t_item in trans_def:
        src_s, dst_s, rule = t_item[:3]
        extra = t_item[3] if len(t_item) > 3 else {}
        default_bd = 0.16 if not IS_AQUATIC else 0.10
        tr_cfg = {"blend_duration": extra.get("blend_duration", default_bd), "crossfade_duration": extra.get("blend_duration", default_bd)}
        if rule is not None:
            tr_cfg["rule"] = rule
        if extra.get("automatic_rule"):
            tr_cfg["automatic_rule"] = True
            tr_cfg["automatic_trigger_time"] = extra.get("automatic_trigger_time", 0.05)
        SM.add_state_transition_and_rule_to_json(ABP_PATH, sm_name, src_s, dst_s, json.dumps(tr_cfg))

    ov_mux = build_overlay_mux(ABP_PATH, "AnimGraph", -1550, 260)
    lbb = make_ag(ABP_PATH, "AnimGraph", "AnimGraphNode_LayeredBoneBlend", -980, -40)
    configure_lbb(ABP_PATH, "AnimGraph", lbb, OVERLAY_BRANCH_FILTERS, ms_rot=True)
    sm_nid = next((n.get_name() for n in GL.list_graph_nodes(abp) if n.get_class().get_name() == "AnimGraphNode_StateMachine" and (n.get_name() == sm_name or sm_name in str(n.get_name()))), None) or next(n.get_name() for n in GL.list_graph_nodes(abp) if n.get_class().get_name() == "AnimGraphNode_StateMachine")
    wire_ag(ABP_PATH, "AnimGraph", sm_nid, "Pose", lbb, "BasePose")
    wire_ag(ABP_PATH, "AnimGraph", ov_mux, "Pose", lbb, "BlendPoses_0")
    if not IS_AQUATIC:
        slot_id = make_ag(ABP_PATH, "AnimGraph", "AnimGraphNode_Slot", -780, -40)
        slot_nd = GL.find_graph_node(abp, "AnimGraph", slot_id)
        slot_s = slot_nd.get_editor_property("node")
        slot_s.set_editor_property("slot_name", unreal.Name("DefaultSlot"))
        slot_nd.set_editor_property("node", slot_s)
        wire_ag(ABP_PATH, "AnimGraph", lbb, "Pose", slot_id, pose_pin(ABP_PATH, "AnimGraph", slot_id, True))
        pre_l2c_id = slot_id
        l2c_x = -560
    else:
        pre_l2c_id = lbb
        l2c_x = -720
    l2c_id = make_ag(ABP_PATH, "AnimGraph", "AnimGraphNode_LocalToComponentSpace", l2c_x, -40)
    wire_ag(ABP_PATH, "AnimGraph", pre_l2c_id, pose_pin(ABP_PATH, "AnimGraph", pre_l2c_id, False), l2c_id, "LocalPose")
    cur_nid, cx = add_aim_and_pitch_nodes(ABP_PATH, "AnimGraph", l2c_id, l2c_x + 220, -40, include_pitch=True)
    if not IS_AQUATIC:
        cur_nid, cx = add_quad_ik_nodes(ABP_PATH, "AnimGraph", cur_nid, cx, -40)
    c2l_id = make_ag(ABP_PATH, "AnimGraph", "AnimGraphNode_ComponentToLocalSpace", cx, -40)
    wire_ag(ABP_PATH, "AnimGraph", cur_nid, pose_pin(ABP_PATH, "AnimGraph", cur_nid, False), c2l_id, "ComponentPose")
    wire_ag(ABP_PATH, "AnimGraph", c2l_id, "Pose", root_id, "Result")

# --- Wire EventGraph + Update_MotionMatching (live per-frame kinematics!)
def setup_mm_callback_signature(fn_name):
    B.create_function_graph(ABP_PATH, fn_name)
    cur_p = list(B.get_function_parameters(ABP_PATH, fn_name) or [])
    cur_names = [str(p.parameter_name) for p in cur_p]
    for p in cur_p:
        if str(p.parameter_name) not in ("Context", "Node"):
            B.remove_function_parameter(ABP_PATH, fn_name, str(p.parameter_name), bool(p.is_output))
    if "Context" not in cur_names:
        if not B.add_function_parameter(ABP_PATH, fn_name, "Context", "FAnimUpdateContext", False, True):
            raise RuntimeError(f"{fn_name} add_function_parameter Context failed")
    if "Node" not in cur_names:
        if not B.add_function_parameter(ABP_PATH, fn_name, "Node", "FAnimNodeReference", False, True):
            raise RuntimeError(f"{fn_name} add_function_parameter Node failed")
    unreal.BlueprintEditorLibrary.compile_blueprint(abp)
    jcall(GC.configure_k2_function_signature, {
        "blueprint": ABP_PATH, "graph": fn_name, "thread_safe": True, "prune_extra": True,
        "param_flags": {"Context": {"const": True, "reference": True}, "Node": {"const": True, "reference": True}},
        "target_path": ABP_PATH, "dry_run": False,
    })
    for p in list(B.get_function_parameters(ABP_PATH, fn_name) or []):
        if str(p.parameter_name) not in ("Context", "Node"):
            B.remove_function_parameter(ABP_PATH, fn_name, str(p.parameter_name), bool(p.is_output))
    unreal.BlueprintEditorLibrary.compile_blueprint(abp)
    final_p = [str(p.parameter_name) for p in (B.get_function_parameters(ABP_PATH, fn_name) or [])]
    if final_p != ["Context", "Node"]:
        raise RuntimeError(f"{fn_name} unexpected signature params: {final_p}")


if ARCH in ("gasp", "als-gasp"):
    setup_mm_callback_signature("Update_MotionMatching")
    um_ent = entry_id(ABP_PATH, "Update_MotionMatching")
    um_self = spawn_key(ABP_PATH, "Update_MotionMatching", "NODE K2Node_Self", -220, 160)
    um_eval = spawn_key(ABP_PATH, "Update_MotionMatching", "SPAWN K2Node_EvaluateChooser2|Evaluate Chooser", 20, 0)
    nd_ev = GL.find_graph_node(abp, "Update_MotionMatching", um_eval)
    nd_ev.set_editor_property("chooser", cht_obj)
    nd_ev.set_editor_property("mode", unreal.EvaluateChooserMode.ALL_RESULTS)
    GL.reconstruct_node(nd_ev)
    um_set_dbs = add_var_node(ABP_PATH, "Update_MotionMatching", "ValidDatabases", True, 380, 0)
    um_conv = add_call(ABP_PATH, "Update_MotionMatching", "/Script/PoseSearch.MotionMatchingAnimNodeLibrary", "ConvertToMotionMatchingNodePure", 280, 200)
    um_set_s = add_call(ABP_PATH, "Update_MotionMatching", "/Script/PoseSearch.MotionMatchingAnimNodeLibrary", "SetDatabasesToSearch", 680, 0, {"InterruptMode": "InterruptOnDatabaseChange"})
    ev_pins = [str(s).split(":")[0] for s in GL.describe_pins(nd_ev)]
    ctx_pin = next((p for p in ev_pins if p not in ("execute", "then", "Result") and ("ABP" in p or "Context" in p or "Object" in p or p.endswith("_C"))), "")
    wire_k2(ABP_PATH, "Update_MotionMatching", um_ent, "then", um_eval, "execute")
    if ctx_pin:
        wire_k2(ABP_PATH, "Update_MotionMatching", um_self, "self", um_eval, ctx_pin)
    wire_k2(ABP_PATH, "Update_MotionMatching", um_eval, "execute", um_set_dbs, "execute")
    wire_k2(ABP_PATH, "Update_MotionMatching", um_eval, "Result", um_set_dbs, "ValidDatabases")
    wire_k2(ABP_PATH, "Update_MotionMatching", um_ent, "Node", um_conv, "Node")
    wire_k2(ABP_PATH, "Update_MotionMatching", um_set_dbs, "then", um_set_s, "execute")
    wire_k2(ABP_PATH, "Update_MotionMatching", um_conv, "MotionMatchingNode", um_set_s, "MotionMatchingNode")
    wire_k2(ABP_PATH, "Update_MotionMatching", um_set_dbs, "Output_Get", um_set_s, "Databases")
    jcall(GC.set_anim_node_function_binding, {
        "blueprint": ABP_PATH, "graph": "AnimGraph", "node_id": mm_id,
        "binding_slot": "UpdateFunction", "function_name": "Update_MotionMatching",
        "target_path": ABP_PATH, "dry_run": False,
    })
    # Post-selection telemetry so CurrentSelectedDatabase / CurrentSelectedAnim / SearchCost update live!
    ps_g = "Update_MotionMatching_PostSelection"
    setup_mm_callback_signature(ps_g)
    ps_ent = entry_id(ABP_PATH, ps_g)
    ps_conv = add_call(ABP_PATH, ps_g, "/Script/PoseSearch.MotionMatchingAnimNodeLibrary", "ConvertToMotionMatchingNodePure", 0, 120)
    ps_res = add_call(ABP_PATH, ps_g, "/Script/PoseSearch.MotionMatchingAnimNodeLibrary", "GetMotionMatchingSearchResult", 280, 120)
    ps_br = spawn_key(ABP_PATH, ps_g, "NODE K2Node_IfThenElse", 320, 0)
    ps_brk = jcall(GC.add_k2_break_struct_node, {
        "blueprint": ABP_PATH, "graph": ps_g,
        "struct_path": "/Script/PoseSearch.PoseSearchBlueprintResult",
        "x": 560, "y": 140, "target_path": ABP_PATH, "dry_run": False,
    })["id"]
    brk_pins = [str(s).split(":")[0] for s in GL.describe_pins(GL.find_graph_node(abp, ps_g, ps_brk))]
    anim_pin = next((p for p in brk_pins if "SelectedAnim" in p or "SelectedAsset" in p), "")
    db_pin = next((p for p in brk_pins if "SelectedDatabase" in p), "")
    cost_pin = next((p for p in brk_pins if "SearchCost" in p), "")
    ps_s_db = add_var_node(ABP_PATH, ps_g, "CurrentSelectedDatabase", True, 860, 0)
    ps_s_cost = add_var_node(ABP_PATH, ps_g, "SearchCost", True, 1120, 0)
    ps_s_anim = add_var_node(ABP_PATH, ps_g, "CurrentSelectedAnim", True, 1380, 0)
    wire_k2(ABP_PATH, ps_g, ps_ent, "Node", ps_conv, "Node")
    wire_k2(ABP_PATH, ps_g, ps_conv, "MotionMatchingNode", ps_res, "MotionMatchingNode")
    wire_k2(ABP_PATH, ps_g, ps_ent, "then", ps_br, "execute")
    wire_k2(ABP_PATH, ps_g, ps_res, "bIsResultValid", ps_br, "Condition")
    wire_k2(ABP_PATH, ps_g, ps_res, "Result", ps_brk, "PoseSearchBlueprintResult")
    wire_k2(ABP_PATH, ps_g, ps_br, "then", ps_s_db, "execute")
    if db_pin:
        wire_k2(ABP_PATH, ps_g, ps_brk, db_pin, ps_s_db, "CurrentSelectedDatabase")
    wire_k2(ABP_PATH, ps_g, ps_s_db, "then", ps_s_cost, "execute")
    if cost_pin:
        wire_k2(ABP_PATH, ps_g, ps_brk, cost_pin, ps_s_cost, "SearchCost")
    wire_k2(ABP_PATH, ps_g, ps_s_cost, "then", ps_s_anim, "execute")
    if anim_pin:
        wire_k2(ABP_PATH, ps_g, ps_brk, anim_pin, ps_s_anim, "CurrentSelectedAnim")
    jcall(GC.set_anim_node_function_binding, {
        "blueprint": ABP_PATH, "graph": "AnimGraph", "node_id": mm_id,
        "binding_slot": "OnMotionMatchingStateUpdatedFunction", "function_name": ps_g,
        "target_path": ABP_PATH, "dry_run": False,
    })

# BlueprintUpdateAnimation in EventGraph: read Owner pawn velocity, movement mode, Z pitch, and generate trajectory!
ev_id = next((str(n.node_id) for n in B.get_nodes_in_graph(ABP_PATH, "EventGraph", 0, "", False) if "BlueprintUpdateAnimation" in str(n.node_title)), None)
if ev_id:
    n_dt = add_var_node(ABP_PATH, "EventGraph", "CachedDeltaTime", True, 200, 0)
    n_pawn = add_call(ABP_PATH, "EventGraph", "/Script/Engine.AnimInstance", "TryGetPawnOwner", -120, 220)
    n_cast = spawn_key(ABP_PATH, "EventGraph", "SPAWN K2Node_DynamicCast|Cast To Character", 420, 0)
    n_sow = add_var_node(ABP_PATH, "EventGraph", "OwnerChar", True, 680, 0)
    n_vel = add_call(ABP_PATH, "EventGraph", "/Script/Engine.Actor", "GetVelocity", 680, 220)
    n_s2d = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "VSizeXY", 900, 220)
    n_s3d = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "VSize", 900, 300)
    n_brk = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BreakVector", 900, 380)
    n_set2 = add_var_node(ABP_PATH, "EventGraph", "Speed2D", True, 1120, 0)
    n_set3 = add_var_node(ABP_PATH, "EventGraph", "Speed3D", True, 1340, 0)
    n_setvz = add_var_node(ABP_PATH, "EventGraph", "VerticalSpeed", True, 1560, 0)
    # bIsMoving = Speed3D > 12 (aquatic) or Speed2D > 2 (ground)
    n_gt_m = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 1560, 240, {"B": "12.0" if IS_AQUATIC else "2.0"})
    n_setm = add_var_node(ABP_PATH, "EventGraph", "bIsMoving", True, 1780, 0)
    # GaitIndex mapped from Speed: Fish keeps 160 divisor; Dog quantizes cleanly to 1.0 (Walk), 2.0 (Trot), 3.0 (Gallop) so BS_Dog_Locomotion & Chooser match phase-pure gaits
    if IS_AQUATIC:
        n_div = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Divide_DoubleDouble", 1780, 240, {"B": "160.0"})
        n_clm = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "FClamp", 1960, 240, {"Min": "0.0", "Max": "3.0"})
    else:
        n_ge220 = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "GreaterEqual_DoubleDouble", 1780, 200, {"B": "220.0"})
        n_ge410 = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "GreaterEqual_DoubleDouble", 1780, 320, {"B": "410.0"})
        n_wt_q = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "SelectFloat", 1900, 200, {"A": "2.0", "B": "1.0"})
        n_gsel = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "SelectFloat", 1980, 260, {"A": "3.0"})
        if ARCH == "als":
            n_g_gi_cur = add_var_node(ABP_PATH, "EventGraph", "GaitIndex", False, 1900, 110)
            n_gi_up = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "GreaterEqual_DoubleDouble", 1900, 180)
            n_gi_spd = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "SelectFloat", 1940, 180, {"A": "18.0", "B": "4.0"})
            n_gi_fit = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "FInterpTo", 1980, 150)
    n_setg = add_var_node(ABP_PATH, "EventGraph", "GaitIndex", True, 2000, 0)
    n_str_c = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "MapRangeClamped", 2000, 360, {"InRangeA": "0.0", "InRangeB": "90.0", "OutRangeA": "0.0", "OutRangeB": "1.0"})
    n_setst = add_var_node(ABP_PATH, "EventGraph", "Stride", True, 2220, 0)
    # PitchDeg from vertical velocity vs horizontal speed
    n_bup = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 2220, 240, {"B": "25.0"})
    n_setasc = add_var_node(ABP_PATH, "EventGraph", "bAscending", True, 2440, 0)
    n_bdn = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Less_DoubleDouble", 2440, 240, {"B": "-25.0"})
    n_setdsc = add_var_node(ABP_PATH, "EventGraph", "bDescending", True, 2660, 0)
    n_bdsh = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 2660, 240, {"B": "260.0" if IS_AQUATIC else "400.0"})
    n_setdsh = add_var_node(ABP_PATH, "EventGraph", "bDashBurst", True, 2880, 0)
    # BodyPitchRot + PitchDeg for 3D fish swimming pitch OR dog slope pitch
    n_pitch_m = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "MapRangeClamped", 2880, 380, {"InRangeA": "-220.0", "InRangeB": "220.0", "OutRangeA": "-35.0" if IS_AQUATIC else "-15.0", "OutRangeB": "35.0" if IS_AQUATIC else "15.0"})
    n_setpd = add_var_node(ABP_PATH, "EventGraph", "PitchDeg", True, 2990, 0)
    n_mk_pr = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "MakeRotator", 3080, 380, {"Roll": "0.0", "Yaw": "0.0"})
    n_setpr = add_var_node(ABP_PATH, "EventGraph", "BodyPitchRot", True, 3200, 0)
    # Falling check for Dog
    n_cmc_g = add_var_node(ABP_PATH, "EventGraph", "CharacterMovement", False, 3100, 220, class_path="/Script/Engine.Character")
    n_fall = add_call(ABP_PATH, "EventGraph", "/Script/Engine.NavMovementComponent", "IsFalling", 3300, 220)
    n_setair = add_var_node(ABP_PATH, "EventGraph", "bIsInAir", True, 3320, 0)

    wire_k2(ABP_PATH, "EventGraph", ev_id, "then", n_dt, "execute")
    wire_k2(ABP_PATH, "EventGraph", ev_id, "DeltaTimeX", n_dt, "CachedDeltaTime")
    wire_k2(ABP_PATH, "EventGraph", n_dt, "then", n_cast, "execute")
    wire_k2(ABP_PATH, "EventGraph", n_pawn, "ReturnValue", n_cast, "Object")
    B.refresh_node(ABP_PATH, "EventGraph", n_cast, False)
    as_char_pin = next((str(s).split(":")[0] for s in GL.describe_pins(GL.find_graph_node(abp, "EventGraph", n_cast)) if str(s).startswith("As")), "AsCharacter")
    wire_k2(ABP_PATH, "EventGraph", n_cast, "then", n_sow, "execute")
    wire_k2(ABP_PATH, "EventGraph", n_cast, as_char_pin, n_sow, "OwnerChar")
    wire_k2(ABP_PATH, "EventGraph", n_sow, "Output_Get", n_vel, "self")
    wire_k2(ABP_PATH, "EventGraph", n_vel, "ReturnValue", n_s2d, "A")
    wire_k2(ABP_PATH, "EventGraph", n_vel, "ReturnValue", n_s3d, "A")
    wire_k2(ABP_PATH, "EventGraph", n_vel, "ReturnValue", n_brk, "InVec")
    wire_k2(ABP_PATH, "EventGraph", n_sow, "then", n_set2, "execute")
    wire_k2(ABP_PATH, "EventGraph", n_s2d, "ReturnValue", n_set2, "Speed2D")
    wire_k2(ABP_PATH, "EventGraph", n_set2, "then", n_set3, "execute")
    wire_k2(ABP_PATH, "EventGraph", n_s3d, "ReturnValue", n_set3, "Speed3D")
    wire_k2(ABP_PATH, "EventGraph", n_set3, "then", n_setvz, "execute")
    wire_k2(ABP_PATH, "EventGraph", n_brk, "Z", n_setvz, "VerticalSpeed")
    wire_k2(ABP_PATH, "EventGraph", n_s3d if IS_AQUATIC else n_s2d, "ReturnValue", n_gt_m, "A")
    wire_k2(ABP_PATH, "EventGraph", n_setvz, "then", n_setm, "execute")
    wire_k2(ABP_PATH, "EventGraph", n_gt_m, "ReturnValue", n_setm, "bIsMoving")
    if IS_AQUATIC:
        wire_k2(ABP_PATH, "EventGraph", n_s3d, "ReturnValue", n_div, "A")
        wire_k2(ABP_PATH, "EventGraph", n_div, "ReturnValue", n_clm, "Value")
        wire_k2(ABP_PATH, "EventGraph", n_setm, "then", n_setg, "execute")
        wire_k2(ABP_PATH, "EventGraph", n_clm, "ReturnValue", n_setg, "GaitIndex")
    else:
        wire_k2(ABP_PATH, "EventGraph", n_s2d, "ReturnValue", n_ge220, "A")
        wire_k2(ABP_PATH, "EventGraph", n_s2d, "ReturnValue", n_ge410, "A")
        wire_k2(ABP_PATH, "EventGraph", n_ge220, "ReturnValue", n_wt_q, "bPickA")
        wire_k2(ABP_PATH, "EventGraph", n_wt_q, "ReturnValue", n_gsel, "B")
        wire_k2(ABP_PATH, "EventGraph", n_ge410, "ReturnValue", n_gsel, "bPickA")
        wire_k2(ABP_PATH, "EventGraph", n_setm, "then", n_setg, "execute")
        if ARCH == "als":
            wire_k2(ABP_PATH, "EventGraph", n_gsel, "ReturnValue", n_gi_up, "A")
            wire_k2(ABP_PATH, "EventGraph", n_g_gi_cur, "GaitIndex", n_gi_up, "B")
            wire_k2(ABP_PATH, "EventGraph", n_gi_up, "ReturnValue", n_gi_spd, "bPickA")
            wire_k2(ABP_PATH, "EventGraph", n_g_gi_cur, "GaitIndex", n_gi_fit, "Current")
            wire_k2(ABP_PATH, "EventGraph", n_gsel, "ReturnValue", n_gi_fit, "Target")
            wire_k2(ABP_PATH, "EventGraph", n_dt, "Output_Get", n_gi_fit, "DeltaTime")
            wire_k2(ABP_PATH, "EventGraph", n_gi_spd, "ReturnValue", n_gi_fit, "InterpSpeed")
            wire_k2(ABP_PATH, "EventGraph", n_gi_fit, "ReturnValue", n_setg, "GaitIndex")
        else:
            wire_k2(ABP_PATH, "EventGraph", n_gsel, "ReturnValue", n_setg, "GaitIndex")
    wire_k2(ABP_PATH, "EventGraph", n_s2d, "ReturnValue", n_str_c, "Value")
    wire_k2(ABP_PATH, "EventGraph", n_setg, "then", n_setst, "execute")
    wire_k2(ABP_PATH, "EventGraph", n_str_c, "ReturnValue", n_setst, "Stride")
    wire_k2(ABP_PATH, "EventGraph", n_brk, "Z", n_bup, "A")
    wire_k2(ABP_PATH, "EventGraph", n_setst, "then", n_setasc, "execute")
    wire_k2(ABP_PATH, "EventGraph", n_bup, "ReturnValue", n_setasc, "bAscending")
    wire_k2(ABP_PATH, "EventGraph", n_brk, "Z", n_bdn, "A")
    wire_k2(ABP_PATH, "EventGraph", n_setasc, "then", n_setdsc, "execute")
    wire_k2(ABP_PATH, "EventGraph", n_bdn, "ReturnValue", n_setdsc, "bDescending")
    wire_k2(ABP_PATH, "EventGraph", n_s3d if IS_AQUATIC else n_s2d, "ReturnValue", n_bdsh, "A")
    wire_k2(ABP_PATH, "EventGraph", n_setdsc, "then", n_setdsh, "execute")
    wire_k2(ABP_PATH, "EventGraph", n_bdsh, "ReturnValue", n_setdsh, "bDashBurst")
    wire_k2(ABP_PATH, "EventGraph", n_brk, "Z", n_pitch_m, "Value")
    wire_k2(ABP_PATH, "EventGraph", n_setdsh, "then", n_setpd, "execute")
    wire_k2(ABP_PATH, "EventGraph", n_pitch_m, "ReturnValue", n_setpd, "PitchDeg")
    wire_k2(ABP_PATH, "EventGraph", n_pitch_m, "ReturnValue", n_mk_pr, "Pitch")
    wire_k2(ABP_PATH, "EventGraph", n_setpd, "then", n_setpr, "execute")
    wire_k2(ABP_PATH, "EventGraph", n_mk_pr, "ReturnValue", n_setpr, "BodyPitchRot")
    wire_k2(ABP_PATH, "EventGraph", n_sow, "Output_Get", n_cmc_g, "self")
    wire_k2(ABP_PATH, "EventGraph", n_cmc_g, "CharacterMovement", n_fall, "self")
    wire_k2(ABP_PATH, "EventGraph", n_setpr, "then", n_setair, "execute")
    if IS_AQUATIC:
        # Fish never enters ground-fall state
        B.set_node_pin_value(ABP_PATH, "EventGraph", n_setair, "bIsInAir", "false")
        tail_ev = n_setair
    else:
        wire_k2(ABP_PATH, "EventGraph", n_fall, "ReturnValue", n_setair, "bIsInAir")
        tail_ev = n_setair

        # --- Dog Direction, TurnInPlace (bTurnL/bTurnR/bTurn180), Start/Pivot/Land flags, StandingPlayRate, OffsetRoot modes & 4-Paw Slope IK!
        n_g_arot = add_call(ABP_PATH, "EventGraph", "/Script/Engine.Actor", "K2_GetActorRotation", 3560, 220)
        n_g_crot = add_call(ABP_PATH, "EventGraph", "/Script/Engine.Pawn", "GetControlRotation", 3560, 320)
        n_cdir = add_call(ABP_PATH, "EventGraph", "/Script/Engine.AnimInstance", "CalculateDirection", 3800, 180)
        n_self_d = spawn_key(ABP_PATH, "EventGraph", "NODE K2Node_Self", 3560, 140)
        n_s_dir = add_var_node(ABP_PATH, "EventGraph", "Direction", True, 3800, 0)
        wire_k2(ABP_PATH, "EventGraph", n_sow, "Output_Get", n_g_arot, "self")
        wire_k2(ABP_PATH, "EventGraph", n_sow, "Output_Get", n_g_crot, "self")
        wire_k2(ABP_PATH, "EventGraph", n_self_d, "self", n_cdir, "self")
        wire_k2(ABP_PATH, "EventGraph", n_vel, "ReturnValue", n_cdir, "Velocity")
        wire_k2(ABP_PATH, "EventGraph", n_g_arot, "ReturnValue", n_cdir, "BaseRotation")
        wire_k2(ABP_PATH, "EventGraph", tail_ev, "then", n_s_dir, "execute")
        wire_k2(ABP_PATH, "EventGraph", n_cdir, "ReturnValue", n_s_dir, "Direction")
        tail_ev = n_s_dir

        # DeltaYaw = NormalizedDeltaRotator(ControlRotation, ActorRotation).Yaw
        n_ndrot = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "NormalizedDeltaRotator", 4040, 220)
        n_brk_nd = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BreakRotator", 4260, 220)
        n_abs_dy = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Abs", 4460, 220)
        wire_k2(ABP_PATH, "EventGraph", n_g_crot, "ReturnValue", n_ndrot, "A")
        wire_k2(ABP_PATH, "EventGraph", n_g_arot, "ReturnValue", n_ndrot, "B")
        wire_k2(ABP_PATH, "EventGraph", n_ndrot, "ReturnValue", n_brk_nd, "InRot")
        wire_k2(ABP_PATH, "EventGraph", n_brk_nd, "Yaw", n_abs_dy, "A")

        # Update IdleDwellTimer (>= 0.60s stationary before TurnInPlace fires, >= 0.08s before Locomotion->Stop/Idle exits!)
        n_g_dwell = add_var_node(ABP_PATH, "EventGraph", "IdleDwellTimer", False, 3920, 320)
        n_add_dwell = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Add_DoubleDouble", 4080, 320)
        n_or_rdw1 = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanOR", 4080, 420)
        n_or_rdw2 = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanOR", 4240, 420)
        n_sel_dwell = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "SelectFloat", 4240, 320, {"A": "0.0"})
        n_s_dwell = add_var_node(ABP_PATH, "EventGraph", "IdleDwellTimer", True, 4400, 0)
        n_ge_dw60 = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "GreaterEqual_DoubleDouble", 4400, 220, {"B": "0.60"})
        n_ge_dw08 = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "GreaterEqual_DoubleDouble", 4400, 280, {"B": "0.03"})
        n_and_exid = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", 4560, 280)
        n_acc_ex = add_call(ABP_PATH, "EventGraph", "/Script/Engine.CharacterMovementComponent", "GetCurrentAcceleration", 4260, 780)
        n_acclen_ex = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "VSizeXY", 4420, 780)
        n_noacc_ex = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "LessEqual_DoubleDouble", 4540, 780, {"B": "10.0"})
        n_sp100_ex = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "LessEqual_DoubleDouble", 4540, 840, {"B": "100.0"})
        n_early_ex = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", 4640, 800)
        n_or_exid = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanOR", 4640, 280)
        n_s_exid = add_var_node(ABP_PATH, "EventGraph", "bCanExitToIdle", True, 4780, 0)

        # bCanTurn = !bIsMoving && !bWasMoving && !bIsInAir && !bDoingTraversal && (IdleDwellTimer >= 0.60s)
        n_g_dotr = add_var_node(ABP_PATH, "EventGraph", "bDoingTraversal", False, 4040, 500)
        n_g_wm_t = add_var_node(ABP_PATH, "EventGraph", "bWasMoving", False, 4040, 580)
        n_not_wm_t = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Not_PreBool", 4260, 580)
        n_not_m = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Not_PreBool", 4260, 500)
        n_not_a = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Not_PreBool", 4260, 640)
        n_not_tr = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Not_PreBool", 4260, 700)
        n_and_t0 = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", 4460, 520)
        n_and_t1 = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", 4460, 600)
        n_and_t2_raw = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", 4640, 560)
        n_and_t2 = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", 4780, 560)

        wire_k2(ABP_PATH, "EventGraph", n_g_dwell, "IdleDwellTimer", n_add_dwell, "A")
        wire_k2(ABP_PATH, "EventGraph", n_dt, "Output_Get", n_add_dwell, "B")
        wire_k2(ABP_PATH, "EventGraph", n_setm, "Output_Get", n_or_rdw1, "A")
        wire_k2(ABP_PATH, "EventGraph", n_setair, "Output_Get", n_or_rdw1, "B")
        wire_k2(ABP_PATH, "EventGraph", n_or_rdw1, "ReturnValue", n_or_rdw2, "A")
        wire_k2(ABP_PATH, "EventGraph", n_g_dotr, "bDoingTraversal", n_or_rdw2, "B")
        wire_k2(ABP_PATH, "EventGraph", n_add_dwell, "ReturnValue", n_sel_dwell, "B")
        wire_k2(ABP_PATH, "EventGraph", n_or_rdw2, "ReturnValue", n_sel_dwell, "bPickA")
        wire_k2(ABP_PATH, "EventGraph", tail_ev, "then", n_s_dwell, "execute")
        wire_k2(ABP_PATH, "EventGraph", n_sel_dwell, "ReturnValue", n_s_dwell, "IdleDwellTimer")
        wire_k2(ABP_PATH, "EventGraph", n_s_dwell, "Output_Get", n_ge_dw60, "A")
        wire_k2(ABP_PATH, "EventGraph", n_s_dwell, "Output_Get", n_ge_dw08, "A")

        wire_k2(ABP_PATH, "EventGraph", n_g_wm_t, "bWasMoving", n_not_wm_t, "A")
        wire_k2(ABP_PATH, "EventGraph", n_setm, "Output_Get", n_not_m, "A")
        wire_k2(ABP_PATH, "EventGraph", n_setair, "Output_Get", n_not_a, "A")
        wire_k2(ABP_PATH, "EventGraph", n_g_dotr, "bDoingTraversal", n_not_tr, "A")
        wire_k2(ABP_PATH, "EventGraph", n_not_m, "ReturnValue", n_and_exid, "A")
        wire_k2(ABP_PATH, "EventGraph", n_ge_dw08, "ReturnValue", n_and_exid, "B")
        wire_k2(ABP_PATH, "EventGraph", n_cmc_g, "CharacterMovement", n_acc_ex, "self")
        wire_k2(ABP_PATH, "EventGraph", n_acc_ex, "ReturnValue", n_acclen_ex, "A")
        wire_k2(ABP_PATH, "EventGraph", n_acclen_ex, "ReturnValue", n_noacc_ex, "A")
        wire_k2(ABP_PATH, "EventGraph", n_s2d, "ReturnValue", n_sp100_ex, "A")
        wire_k2(ABP_PATH, "EventGraph", n_noacc_ex, "ReturnValue", n_early_ex, "A")
        wire_k2(ABP_PATH, "EventGraph", n_sp100_ex, "ReturnValue", n_early_ex, "B")
        wire_k2(ABP_PATH, "EventGraph", n_and_exid, "ReturnValue", n_or_exid, "A")
        wire_k2(ABP_PATH, "EventGraph", n_early_ex, "ReturnValue", n_or_exid, "B")
        wire_k2(ABP_PATH, "EventGraph", n_s_dwell, "then", n_s_exid, "execute")
        wire_k2(ABP_PATH, "EventGraph", n_or_exid, "ReturnValue", n_s_exid, "bCanExitToIdle")
        tail_ev = n_s_exid

        wire_k2(ABP_PATH, "EventGraph", n_not_m, "ReturnValue", n_and_t0, "A")
        wire_k2(ABP_PATH, "EventGraph", n_not_wm_t, "ReturnValue", n_and_t0, "B")
        wire_k2(ABP_PATH, "EventGraph", n_and_t0, "ReturnValue", n_and_t1, "A")
        wire_k2(ABP_PATH, "EventGraph", n_not_a, "ReturnValue", n_and_t1, "B")
        wire_k2(ABP_PATH, "EventGraph", n_and_t1, "ReturnValue", n_and_t2_raw, "A")
        wire_k2(ABP_PATH, "EventGraph", n_not_tr, "ReturnValue", n_and_t2_raw, "B")
        wire_k2(ABP_PATH, "EventGraph", n_and_t2_raw, "ReturnValue", n_and_t2, "A")
        wire_k2(ABP_PATH, "EventGraph", n_ge_dw60, "ReturnValue", n_and_t2, "B")

        # TurnL/TurnR hysteresis: start |DeltaYaw| > 45, hold until |DeltaYaw| < 4
        n_g_tl_p = add_var_node(ABP_PATH, "EventGraph", "bTurnL", False, 4460, 520)
        n_g_tr_p = add_var_node(ABP_PATH, "EventGraph", "bTurnR", False, 4460, 620)
        n_lt_m45 = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Less_DoubleDouble", 4640, 460, {"B": "-45.0"})
        n_lt_m4 = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Less_DoubleDouble", 4640, 540, {"B": "-4.0"})
        n_and_hl = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", 4820, 520)
        n_or_tl = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanOR", 4980, 480)
        n_and_tl = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", 5140, 440)
        n_s_tl = add_var_node(ABP_PATH, "EventGraph", "bTurnL", True, 4900, 0)
        n_gt_p45 = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 4640, 620, {"B": "45.0"})
        n_gt_p4 = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 4640, 700, {"B": "4.0"})
        n_and_hr = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", 4820, 680)
        n_or_tr = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanOR", 4980, 640)
        n_and_tr = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", 5140, 600)
        n_s_tr = add_var_node(ABP_PATH, "EventGraph", "bTurnR", True, 5140, 0)
        n_gt_135 = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 4820, 220, {"B": "135.0"})
        n_or_tlr = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanOR", 5280, 220)
        n_and_180 = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", 5440, 220)
        n_s_t180 = add_var_node(ABP_PATH, "EventGraph", "bTurn180", True, 5400, 0)

        wire_k2(ABP_PATH, "EventGraph", n_brk_nd, "Yaw", n_lt_m45, "A")
        wire_k2(ABP_PATH, "EventGraph", n_brk_nd, "Yaw", n_lt_m4, "A")
        wire_k2(ABP_PATH, "EventGraph", n_g_tl_p, "bTurnL", n_and_hl, "A")
        wire_k2(ABP_PATH, "EventGraph", n_lt_m4, "ReturnValue", n_and_hl, "B")
        wire_k2(ABP_PATH, "EventGraph", n_lt_m45, "ReturnValue", n_or_tl, "A")
        wire_k2(ABP_PATH, "EventGraph", n_and_hl, "ReturnValue", n_or_tl, "B")
        wire_k2(ABP_PATH, "EventGraph", n_and_t2, "ReturnValue", n_and_tl, "A")
        wire_k2(ABP_PATH, "EventGraph", n_or_tl, "ReturnValue", n_and_tl, "B")

        wire_k2(ABP_PATH, "EventGraph", n_brk_nd, "Yaw", n_gt_p45, "A")
        wire_k2(ABP_PATH, "EventGraph", n_brk_nd, "Yaw", n_gt_p4, "A")
        wire_k2(ABP_PATH, "EventGraph", n_g_tr_p, "bTurnR", n_and_hr, "A")
        wire_k2(ABP_PATH, "EventGraph", n_gt_p4, "ReturnValue", n_and_hr, "B")
        wire_k2(ABP_PATH, "EventGraph", n_gt_p45, "ReturnValue", n_or_tr, "A")
        wire_k2(ABP_PATH, "EventGraph", n_and_hr, "ReturnValue", n_or_tr, "B")
        wire_k2(ABP_PATH, "EventGraph", n_and_t2, "ReturnValue", n_and_tr, "A")
        wire_k2(ABP_PATH, "EventGraph", n_or_tr, "ReturnValue", n_and_tr, "B")

        wire_k2(ABP_PATH, "EventGraph", tail_ev, "then", n_s_tl, "execute")
        wire_k2(ABP_PATH, "EventGraph", n_and_tl, "ReturnValue", n_s_tl, "bTurnL")
        wire_k2(ABP_PATH, "EventGraph", n_s_tl, "then", n_s_tr, "execute")
        wire_k2(ABP_PATH, "EventGraph", n_and_tr, "ReturnValue", n_s_tr, "bTurnR")
        wire_k2(ABP_PATH, "EventGraph", n_s_tl, "Output_Get", n_or_tlr, "A")
        wire_k2(ABP_PATH, "EventGraph", n_s_tr, "Output_Get", n_or_tlr, "B")
        wire_k2(ABP_PATH, "EventGraph", n_abs_dy, "ReturnValue", n_gt_135, "A")
        wire_k2(ABP_PATH, "EventGraph", n_or_tlr, "ReturnValue", n_and_180, "A")
        wire_k2(ABP_PATH, "EventGraph", n_gt_135, "ReturnValue", n_and_180, "B")
        wire_k2(ABP_PATH, "EventGraph", n_s_tr, "then", n_s_t180, "execute")
        wire_k2(ABP_PATH, "EventGraph", n_and_180, "ReturnValue", n_s_t180, "bTurn180")
        tail_ev = n_s_t180

        # StandingPlayRate = Speed2D / ExpectedGaitSpeed (Walk=150, Trot=310, Gallop=540) identically across all 3 Dog architectures
        n_ge25 = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "GreaterEqual_DoubleDouble", 5620, 200, {"B": "2.5"})
        n_ge15 = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "GreaterEqual_DoubleDouble", 5620, 280, {"B": "1.5"})
        n_ex_wt = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "SelectFloat", 5800, 280, {"A": "310.0", "B": "150.0"})
        n_ex_sp = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "SelectFloat", 5980, 220, {"A": "540.0"})
        wire_k2(ABP_PATH, "EventGraph", n_setg, "Output_Get", n_ge25, "A")
        wire_k2(ABP_PATH, "EventGraph", n_setg, "Output_Get", n_ge15, "A")
        wire_k2(ABP_PATH, "EventGraph", n_ge15, "ReturnValue", n_ex_wt, "bPickA")
        wire_k2(ABP_PATH, "EventGraph", n_ex_wt, "ReturnValue", n_ex_sp, "B")
        wire_k2(ABP_PATH, "EventGraph", n_ge25, "ReturnValue", n_ex_sp, "bPickA")

        n_pr_div = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Divide_DoubleDouble", 6140, 220)
        n_pr_clp = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "FClamp", 6300, 220, {"Min": "0.75", "Max": "1.35"})
        n_pr_max = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "SelectFloat", 6300, 140, {"A": "1.05", "B": "1.35"})
        n_pr_fin = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "FMin", 6460, 220)
        n_not_turn = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Not_PreBool", 6140, 340)
        n_and_pr1 = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", 6300, 340)
        n_and_pr2 = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", 6460, 340)
        n_pr_sel = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "SelectFloat", 6620, 220, {"B": "1.0"})
        n_s_pr = add_var_node(ABP_PATH, "EventGraph", "StandingPlayRate", True, 6400, 0)
        wire_k2(ABP_PATH, "EventGraph", n_s2d, "ReturnValue", n_pr_div, "A")
        wire_k2(ABP_PATH, "EventGraph", n_ex_sp, "ReturnValue", n_pr_div, "B")
        wire_k2(ABP_PATH, "EventGraph", n_pr_div, "ReturnValue", n_pr_clp, "Value")
        wire_k2(ABP_PATH, "EventGraph", n_ge25, "ReturnValue", n_pr_max, "bPickA")
        wire_k2(ABP_PATH, "EventGraph", n_pr_clp, "ReturnValue", n_pr_fin, "A")
        wire_k2(ABP_PATH, "EventGraph", n_pr_max, "ReturnValue", n_pr_fin, "B")
        wire_k2(ABP_PATH, "EventGraph", n_or_tlr, "ReturnValue", n_not_turn, "A")
        wire_k2(ABP_PATH, "EventGraph", n_setm, "Output_Get", n_and_pr1, "A")
        wire_k2(ABP_PATH, "EventGraph", n_not_a, "ReturnValue", n_and_pr1, "B")
        wire_k2(ABP_PATH, "EventGraph", n_and_pr1, "ReturnValue", n_and_pr2, "A")
        wire_k2(ABP_PATH, "EventGraph", n_not_turn, "ReturnValue", n_and_pr2, "B")
        wire_k2(ABP_PATH, "EventGraph", n_pr_fin, "ReturnValue", n_pr_sel, "A")
        wire_k2(ABP_PATH, "EventGraph", n_and_pr2, "ReturnValue", n_pr_sel, "bPickA")
        wire_k2(ABP_PATH, "EventGraph", tail_ev, "then", n_s_pr, "execute")
        wire_k2(ABP_PATH, "EventGraph", n_pr_sel, "ReturnValue", n_s_pr, "StandingPlayRate")
        tail_ev = n_s_pr

        # Start / Pivot / Land triggers & bWasMoving / bWasInAir memory
        n_g_wm = add_var_node(ABP_PATH, "EventGraph", "bWasMoving", False, 6680, 180)
        n_not_wm = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Not_PreBool", 6840, 180)
        n_and_st = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", 7000, 180)
        n_g_stt = add_var_node(ABP_PATH, "EventGraph", "StartTimer", False, 6840, 260)
        n_sub_stt = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 7000, 260)
        n_max_stt = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "FMax", 7160, 260, {"B": "0.0"})
        n_sel_stt = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "SelectFloat", 7320, 200, {"A": "0.08"})
        n_s_stt = add_var_node(ABP_PATH, "EventGraph", "StartTimer", True, 7320, 0)
        n_gt_stt = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 7520, 200, {"B": "0.0"})
        n_and_bst = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", 7680, 200)
        n_s_bst = add_var_node(ABP_PATH, "EventGraph", "bIsStarting", True, 7600, 0)

        n_g_wa = add_var_node(ABP_PATH, "EventGraph", "bWasInAir", False, 6680, 420)
        n_and_ln = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", 7000, 420)
        n_g_lnt = add_var_node(ABP_PATH, "EventGraph", "LandTimer", False, 6840, 500)
        n_sub_lnt = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 7000, 500)
        n_max_lnt = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "FMax", 7160, 500, {"B": "0.0"})
        n_sel_lnt = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "SelectFloat", 7320, 440, {"A": "0.25"})
        n_s_lnt = add_var_node(ABP_PATH, "EventGraph", "LandTimer", True, 7880, 0)
        n_gt_lnt = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 7520, 440, {"B": "0.0"})
        n_s_bln = add_var_node(ABP_PATH, "EventGraph", "bJustLanded", True, 8140, 0)

        # Pivot detector: Dot(Normal(Vel), Normal(Accel)) < -0.35 && Speed2D > 80 && !bIsInAir
        n_g_acc = add_call(ABP_PATH, "EventGraph", "/Script/Engine.CharacterMovementComponent", "GetCurrentAcceleration", 6840, 660)
        n_nv = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Normal", 7060, 600, {"Tolerance": "0.0001"})
        n_na = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Normal", 7060, 680, {"Tolerance": "0.0001"})
        n_dot_va = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Dot_VectorVector", 7260, 640)
        n_lt_piv = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Less_DoubleDouble", 7440, 640, {"B": "-0.35"})
        n_gt_80 = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 7440, 720, {"B": "80.0"})
        n_and_p1 = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", 7640, 660)
        n_and_p2 = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", 7820, 660)
        n_s_bpiv = add_var_node(ABP_PATH, "EventGraph", "bIsPivoting", True, 8400, 0)
        n_s_wm = add_var_node(ABP_PATH, "EventGraph", "bWasMoving", True, 8640, 0)
        n_s_wa = add_var_node(ABP_PATH, "EventGraph", "bWasInAir", True, 8860, 0)

        wire_k2(ABP_PATH, "EventGraph", n_g_wm, "bWasMoving", n_not_wm, "A")
        wire_k2(ABP_PATH, "EventGraph", n_setm, "Output_Get", n_and_st, "A")
        wire_k2(ABP_PATH, "EventGraph", n_not_wm, "ReturnValue", n_and_st, "B")
        wire_k2(ABP_PATH, "EventGraph", n_g_stt, "StartTimer", n_sub_stt, "A")
        wire_k2(ABP_PATH, "EventGraph", n_dt, "Output_Get", n_sub_stt, "B")
        wire_k2(ABP_PATH, "EventGraph", n_sub_stt, "ReturnValue", n_max_stt, "A")
        wire_k2(ABP_PATH, "EventGraph", n_max_stt, "ReturnValue", n_sel_stt, "B")
        wire_k2(ABP_PATH, "EventGraph", n_and_st, "ReturnValue", n_sel_stt, "bPickA")
        wire_k2(ABP_PATH, "EventGraph", tail_ev, "then", n_s_stt, "execute")
        wire_k2(ABP_PATH, "EventGraph", n_sel_stt, "ReturnValue", n_s_stt, "StartTimer")
        wire_k2(ABP_PATH, "EventGraph", n_s_stt, "Output_Get", n_gt_stt, "A")
        wire_k2(ABP_PATH, "EventGraph", n_setm, "Output_Get", n_and_bst, "A")
        wire_k2(ABP_PATH, "EventGraph", n_gt_stt, "ReturnValue", n_and_bst, "B")
        wire_k2(ABP_PATH, "EventGraph", n_s_stt, "then", n_s_bst, "execute")
        wire_k2(ABP_PATH, "EventGraph", n_and_bst, "ReturnValue", n_s_bst, "bIsStarting")

        wire_k2(ABP_PATH, "EventGraph", n_not_a, "ReturnValue", n_and_ln, "A")
        wire_k2(ABP_PATH, "EventGraph", n_g_wa, "bWasInAir", n_and_ln, "B")
        wire_k2(ABP_PATH, "EventGraph", n_g_lnt, "LandTimer", n_sub_lnt, "A")
        wire_k2(ABP_PATH, "EventGraph", n_dt, "Output_Get", n_sub_lnt, "B")
        wire_k2(ABP_PATH, "EventGraph", n_sub_lnt, "ReturnValue", n_max_lnt, "A")
        wire_k2(ABP_PATH, "EventGraph", n_max_lnt, "ReturnValue", n_sel_lnt, "B")
        wire_k2(ABP_PATH, "EventGraph", n_and_ln, "ReturnValue", n_sel_lnt, "bPickA")
        wire_k2(ABP_PATH, "EventGraph", n_s_bst, "then", n_s_lnt, "execute")
        wire_k2(ABP_PATH, "EventGraph", n_sel_lnt, "ReturnValue", n_s_lnt, "LandTimer")
        wire_k2(ABP_PATH, "EventGraph", n_s_lnt, "Output_Get", n_gt_lnt, "A")
        wire_k2(ABP_PATH, "EventGraph", n_s_lnt, "then", n_s_bln, "execute")
        wire_k2(ABP_PATH, "EventGraph", n_gt_lnt, "ReturnValue", n_s_bln, "bJustLanded")

        wire_k2(ABP_PATH, "EventGraph", n_cmc_g, "CharacterMovement", n_g_acc, "self")
        wire_k2(ABP_PATH, "EventGraph", n_vel, "ReturnValue", n_nv, "A")
        wire_k2(ABP_PATH, "EventGraph", n_g_acc, "ReturnValue", n_na, "A")
        wire_k2(ABP_PATH, "EventGraph", n_nv, "ReturnValue", n_dot_va, "A")
        wire_k2(ABP_PATH, "EventGraph", n_na, "ReturnValue", n_dot_va, "B")
        wire_k2(ABP_PATH, "EventGraph", n_dot_va, "ReturnValue", n_lt_piv, "A")
        wire_k2(ABP_PATH, "EventGraph", n_s2d, "ReturnValue", n_gt_80, "A")
        wire_k2(ABP_PATH, "EventGraph", n_lt_piv, "ReturnValue", n_and_p1, "A")
        wire_k2(ABP_PATH, "EventGraph", n_gt_80, "ReturnValue", n_and_p1, "B")
        wire_k2(ABP_PATH, "EventGraph", n_and_p1, "ReturnValue", n_and_p2, "A")
        wire_k2(ABP_PATH, "EventGraph", n_not_a, "ReturnValue", n_and_p2, "B")
        wire_k2(ABP_PATH, "EventGraph", n_s_bln, "then", n_s_bpiv, "execute")
        wire_k2(ABP_PATH, "EventGraph", n_and_p2, "ReturnValue", n_s_bpiv, "bIsPivoting")
        wire_k2(ABP_PATH, "EventGraph", n_s_bpiv, "then", n_s_wm, "execute")
        wire_k2(ABP_PATH, "EventGraph", n_setm, "Output_Get", n_s_wm, "bWasMoving")
        wire_k2(ABP_PATH, "EventGraph", n_s_wm, "then", n_s_wa, "execute")
        wire_k2(ABP_PATH, "EventGraph", n_setair, "Output_Get", n_s_wa, "bWasInAir")
        tail_ev = n_s_wa

        # OffsetRoot modes: keep Release when Dog clips have force_root_lock=True so RootNode stays locked to capsule
        if ARCH in ("gasp", "als-gasp"):
            orb_enum = getattr(unreal, "OffsetRootBoneMode", None)
            m_rel = orb_enum.RELEASE.name if orb_enum and hasattr(orb_enum, "RELEASE") else "Release"
            n_otm_r = add_var_node(ABP_PATH, "EventGraph", "OffsetRootTranslationMode", True, 9260, 0, {"OffsetRootTranslationMode": m_rel})
            n_orm_r = add_var_node(ABP_PATH, "EventGraph", "OffsetRootRotationMode", True, 9480, 0, {"OffsetRootRotationMode": m_rel})
            wire_k2(ABP_PATH, "EventGraph", tail_ev, "then", n_otm_r, "execute")
            wire_k2(ABP_PATH, "EventGraph", n_otm_r, "then", n_orm_r, "execute")
            if not IS_AQUATIC:
                n_mm_le165 = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "LessEqual_DoubleDouble", 9480, 200, {"B": "165.0"})
                n_mm_gps = add_var_node(ABP_PATH, "EventGraph", "PrevSpeed2D", False, 9320, 280)
                n_mm_sub = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 9480, 280)
                n_mm_acc = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 9600, 280, {"B": "0.5"})
                n_mm_npiv = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Not_PreBool", 9480, 360)
                n_mm_a1 = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", 9720, 220)
                n_mm_a2 = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", 9840, 260)
                n_mm_a3 = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", 9900, 300)
                n_sel_mmb = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "SelectFloat", 9960, 220, {"A": "0.09", "B": "0.30"})
                n_s_mmb = add_var_node(ABP_PATH, "EventGraph", "MMBlendTime", True, 9760, 0)
                wire_k2(ABP_PATH, "EventGraph", n_s2d, "ReturnValue", n_mm_le165, "A")
                wire_k2(ABP_PATH, "EventGraph", n_s2d, "ReturnValue", n_mm_sub, "A")
                wire_k2(ABP_PATH, "EventGraph", n_mm_gps, "PrevSpeed2D", n_mm_sub, "B")
                wire_k2(ABP_PATH, "EventGraph", n_mm_sub, "ReturnValue", n_mm_acc, "A")
                wire_k2(ABP_PATH, "EventGraph", n_s_bpiv, "Output_Get", n_mm_npiv, "A")
                wire_k2(ABP_PATH, "EventGraph", n_mm_le165, "ReturnValue", n_mm_a1, "A")
                wire_k2(ABP_PATH, "EventGraph", n_mm_acc, "ReturnValue", n_mm_a1, "B")
                wire_k2(ABP_PATH, "EventGraph", n_mm_a1, "ReturnValue", n_mm_a2, "A")
                wire_k2(ABP_PATH, "EventGraph", n_mm_npiv, "ReturnValue", n_mm_a2, "B")
                wire_k2(ABP_PATH, "EventGraph", n_mm_a2, "ReturnValue", n_mm_a3, "A")
                wire_k2(ABP_PATH, "EventGraph", n_s_bst, "Output_Get", n_mm_a3, "B")
                wire_k2(ABP_PATH, "EventGraph", n_mm_a3, "ReturnValue", n_sel_mmb, "bPickA")
                wire_k2(ABP_PATH, "EventGraph", n_orm_r, "then", n_s_mmb, "execute")
                wire_k2(ABP_PATH, "EventGraph", n_sel_mmb, "ReturnValue", n_s_mmb, "MMBlendTime")
                orb_tails = (n_s_mmb,)
            else:
                orb_tails = (n_orm_r,)
        else:
            orb_tails = (tail_ev,)

        # 4-Paw Slope Adaptation IK (non-accumulating ComponentSpace HitCS.Z; zero Z-feedback from GetSocketLocation!)
        n_and_ik = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", 9740, 220)
        wire_k2(ABP_PATH, "EventGraph", n_not_a, "ReturnValue", n_and_ik, "A")
        wire_k2(ABP_PATH, "EventGraph", n_not_tr, "ReturnValue", n_and_ik, "B")

        n_aloc = add_call(ABP_PATH, "EventGraph", "/Script/Engine.Actor", "K2_GetActorLocation", 9940, 420)
        n_abrk = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BreakVector", 10120, 420)
        n_tr_stz = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Add_DoubleDouble", 10280, 380, {"B": "60.0"})
        n_tr_enz = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 10280, 460, {"B": "90.0"})
        n_omesh = add_var_node(ABP_PATH, "EventGraph", "Mesh", False, 9940, 520, class_path="/Script/Engine.Character")
        n_mxform = add_call(ABP_PATH, "EventGraph", "/Script/Engine.SceneComponent", "K2_GetComponentToWorld", 10120, 520)
        wire_k2(ABP_PATH, "EventGraph", n_sow, "Output_Get", n_aloc, "self")
        wire_k2(ABP_PATH, "EventGraph", n_aloc, "ReturnValue", n_abrk, "InVec")
        wire_k2(ABP_PATH, "EventGraph", n_abrk, "Z", n_tr_stz, "A")
        wire_k2(ABP_PATH, "EventGraph", n_abrk, "Z", n_tr_enz, "A")
        wire_k2(ABP_PATH, "EventGraph", n_sow, "Output_Get", n_omesh, "self")
        wire_k2(ABP_PATH, "EventGraph", n_omesh, "Mesh", n_mxform, "self")

        ik_tail = None
        paw_dz_nodes = []
        n_psl_list = []
        n_rsl_list = []
        n_pmk_list = []
        for idx_p, paw_b in enumerate(LIMB_ENDS[:4]):
            bx = 10400 + idx_p * 1100
            limb_root_b = LIMB_STARTS[idx_p] if idx_p < len(LIMB_STARTS) else BODY_BONE
            n_rsl = add_call(ABP_PATH, "EventGraph", "/Script/Engine.SceneComponent", "GetSocketLocation", bx, 80, {"InSocketName": limb_root_b})
            n_psl = add_call(ABP_PATH, "EventGraph", "/Script/Engine.SceneComponent", "GetSocketLocation", bx, 200, {"InSocketName": paw_b})
            n_pcs = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "InverseTransformLocation", bx, 320)
            n_pcs_brk = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BreakVector", bx + 180, 320)
            n_pbrk = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BreakVector", bx + 180, 200)
            n_pst = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "MakeVector", bx + 500, 140)
            n_pen = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "MakeVector", bx + 500, 240)
            n_ptr = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetSystemLibrary", "LineTraceSingle", bx + 680, 0, {"TraceChannel": "TraceTypeQuery1", "bTraceComplex": "false", "DrawDebugType": "None", "bIgnoreSelf": "true"})
            n_pbh = add_call(ABP_PATH, "EventGraph", "/Script/Engine.GameplayStatics", "BreakHitResult", bx + 680, 220)
            n_hcs = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "InverseTransformLocation", bx + 840, 220)
            n_phbrk = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BreakVector", bx + 860, 320)
            n_pclp = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "FClamp", bx + 860, 420, {"Min": "-25.0", "Max": "25.0"})
            n_psel = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "SelectFloat", bx + 860, 520, {"B": "0.0"})
            n_pmk = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "MakeVector", bx + 860, 620)

            wire_k2(ABP_PATH, "EventGraph", n_omesh, "Mesh", n_rsl, "self")
            wire_k2(ABP_PATH, "EventGraph", n_omesh, "Mesh", n_psl, "self")
            wire_k2(ABP_PATH, "EventGraph", n_mxform, "ReturnValue", n_pcs, "T")
            wire_k2(ABP_PATH, "EventGraph", n_psl, "ReturnValue", n_pcs, "Location")
            wire_k2(ABP_PATH, "EventGraph", n_pcs, "ReturnValue", n_pcs_brk, "InVec")
            wire_k2(ABP_PATH, "EventGraph", n_psl, "ReturnValue", n_pbrk, "InVec")
            wire_k2(ABP_PATH, "EventGraph", n_pbrk, "X", n_pst, "X")
            wire_k2(ABP_PATH, "EventGraph", n_pbrk, "Y", n_pst, "Y")
            wire_k2(ABP_PATH, "EventGraph", n_tr_stz, "ReturnValue", n_pst, "Z")
            wire_k2(ABP_PATH, "EventGraph", n_pbrk, "X", n_pen, "X")
            wire_k2(ABP_PATH, "EventGraph", n_pbrk, "Y", n_pen, "Y")
            wire_k2(ABP_PATH, "EventGraph", n_tr_enz, "ReturnValue", n_pen, "Z")
            if ik_tail is None:
                for ot in orb_tails:
                    wire_k2(ABP_PATH, "EventGraph", ot, "then", n_ptr, "execute")
            else:
                wire_k2(ABP_PATH, "EventGraph", ik_tail, "then", n_ptr, "execute")
            ptr_pins = [str(s).split(":")[0] for s in GL.describe_pins(GL.find_graph_node(abp, "EventGraph", n_ptr))]
            if "WorldContextObject" in ptr_pins:
                wire_k2(ABP_PATH, "EventGraph", n_sow, "Output_Get", n_ptr, "WorldContextObject")
            wire_k2(ABP_PATH, "EventGraph", n_pst, "ReturnValue", n_ptr, "Start")
            wire_k2(ABP_PATH, "EventGraph", n_pen, "ReturnValue", n_ptr, "End")
            wire_k2(ABP_PATH, "EventGraph", n_ptr, "OutHit", n_pbh, "Hit")
            wire_k2(ABP_PATH, "EventGraph", n_mxform, "ReturnValue", n_hcs, "T")
            wire_k2(ABP_PATH, "EventGraph", n_pbh, "Location", n_hcs, "Location")
            wire_k2(ABP_PATH, "EventGraph", n_hcs, "ReturnValue", n_phbrk, "InVec")
            wire_k2(ABP_PATH, "EventGraph", n_phbrk, "Z", n_pclp, "Value")
            wire_k2(ABP_PATH, "EventGraph", n_pclp, "ReturnValue", n_psel, "A")
            wire_k2(ABP_PATH, "EventGraph", n_ptr, "ReturnValue", n_psel, "bPickA")
            wire_k2(ABP_PATH, "EventGraph", n_pcs_brk, "X", n_pmk, "X")
            wire_k2(ABP_PATH, "EventGraph", n_pcs_brk, "Y", n_pmk, "Y")
            wire_k2(ABP_PATH, "EventGraph", n_psel, "ReturnValue", n_pmk, "Z")
            ik_tail = n_ptr
            paw_dz_nodes.append(n_psel)
            n_psl_list.append(n_psl)
            n_rsl_list.append(n_rsl)
            n_pmk_list.append(n_pmk)

        # Tilt ChestCore BodyPitchRot from terrain slope, and drive per-paw IK (slope/idle raycast OR flat-ground world PawLock_0..3)
        if len(paw_dz_nodes) == 4:
            sx = 14900
            n_fsum = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Add_DoubleDouble", sx, 200)
            n_bsum = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Add_DoubleDouble", sx, 280)
            n_fdiff = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", sx + 180, 240)
            n_fhalf = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Multiply_DoubleDouble", sx + 340, 240, {"B": "0.5"})
            n_atan = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "DegAtan2", sx + 500, 240, {"X": "50.0"})
            n_spclp = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "FClamp", sx + 660, 240, {"Min": "-16.0", "Max": "16.0"})
            n_spsel = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "SelectFloat", sx + 820, 240)
            n_spmk = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "MakeRotator", sx + 980, 240, {"Roll": "0.0", "Yaw": "0.0"})
            n_spset = add_var_node(ABP_PATH, "EventGraph", "BodyPitchRot", True, sx + 1020, 0)
            n_sdiff_abs = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Abs", sx + 660, 380)
            n_gt_slope = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", sx + 820, 380, {"B": "2.5"})
            n_not_slope = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Not_PreBool", sx + 820, 480)
            n_or_ikm = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanOR", sx + 980, 380)
            n_and_ik_f = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", sx + 1140, 380)
            n_and_mloc = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", sx + 980, 480)
            n_and_uselk = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", sx + 1140, 480)
            n_sel_ik = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "SelectFloat", sx + 1280, 380, {"A": "1.0", "B": "0.0"})
            n_s_ika = add_var_node(ABP_PATH, "EventGraph", "PawIKAlpha", True, sx + 1460, 0)
            wire_k2(ABP_PATH, "EventGraph", paw_dz_nodes[0], "ReturnValue", n_fsum, "A")
            wire_k2(ABP_PATH, "EventGraph", paw_dz_nodes[1], "ReturnValue", n_fsum, "B")
            wire_k2(ABP_PATH, "EventGraph", paw_dz_nodes[2], "ReturnValue", n_bsum, "A")
            wire_k2(ABP_PATH, "EventGraph", paw_dz_nodes[3], "ReturnValue", n_bsum, "B")
            wire_k2(ABP_PATH, "EventGraph", n_fsum, "ReturnValue", n_fdiff, "A")
            wire_k2(ABP_PATH, "EventGraph", n_bsum, "ReturnValue", n_fdiff, "B")
            wire_k2(ABP_PATH, "EventGraph", n_fdiff, "ReturnValue", n_fhalf, "A")
            wire_k2(ABP_PATH, "EventGraph", n_fhalf, "ReturnValue", n_atan, "Y")
            wire_k2(ABP_PATH, "EventGraph", n_atan, "ReturnValue", n_spclp, "Value")
            wire_k2(ABP_PATH, "EventGraph", n_spclp, "ReturnValue", n_spsel, "A")
            wire_k2(ABP_PATH, "EventGraph", n_pitch_m, "ReturnValue", n_spsel, "B")
            wire_k2(ABP_PATH, "EventGraph", n_and_ik, "ReturnValue", n_spsel, "bPickA")
            wire_k2(ABP_PATH, "EventGraph", n_spsel, "ReturnValue", n_spmk, "Pitch")
            wire_k2(ABP_PATH, "EventGraph", ik_tail, "then", n_spset, "execute")
            wire_k2(ABP_PATH, "EventGraph", n_spmk, "ReturnValue", n_spset, "BodyPitchRot")
            wire_k2(ABP_PATH, "EventGraph", n_fhalf, "ReturnValue", n_sdiff_abs, "A")
            wire_k2(ABP_PATH, "EventGraph", n_sdiff_abs, "ReturnValue", n_gt_slope, "A")
            wire_k2(ABP_PATH, "EventGraph", n_gt_slope, "ReturnValue", n_not_slope, "A")
            wire_k2(ABP_PATH, "EventGraph", n_not_m, "ReturnValue", n_or_ikm, "A")
            wire_k2(ABP_PATH, "EventGraph", n_gt_slope, "ReturnValue", n_or_ikm, "B")
            # Only run terrain raycast IK when actually on a slope (Abs(SlopeDiff) > 2.5);
            # flat-ground Idle/TurnInPlace leaves TwoBoneIK off (Alpha=0) so paws never collapse under belly!
            wire_k2(ABP_PATH, "EventGraph", n_and_ik, "ReturnValue", n_and_ik_f, "A")
            wire_k2(ABP_PATH, "EventGraph", n_gt_slope, "ReturnValue", n_and_ik_f, "B")
            wire_k2(ABP_PATH, "EventGraph", n_setm, "Output_Get", n_and_mloc, "A")
            wire_k2(ABP_PATH, "EventGraph", n_not_slope, "ReturnValue", n_and_mloc, "B")
            wire_k2(ABP_PATH, "EventGraph", n_and_ik, "ReturnValue", n_and_uselk, "A")
            wire_k2(ABP_PATH, "EventGraph", n_and_mloc, "ReturnValue", n_and_uselk, "B")
            wire_k2(ABP_PATH, "EventGraph", n_and_ik_f, "ReturnValue", n_sel_ik, "bPickA")
            # PawLock eligibility: pin world XY ONLY during low/mid-speed straight Start/Pivot/Accel/Decel
            # (Speed2D <= 340 AND YawRate <= 90 deg/s) so Gallop (540) and sharp 90-deg turns (540 deg/s) never leash-snap!
            n_g_parot = add_var_node(ABP_PATH, "EventGraph", "PrevActorRot", False, sx + 980, 560)
            n_g_pspd = add_var_node(ABP_PATH, "EventGraph", "PrevSpeed2D", False, sx + 980, 640)
            n_dt_safe = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "FMax", sx + 1120, 720, {"B": "0.004"})
            n_dr_tick = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "NormalizedDeltaRotator", sx + 1140, 560)
            n_brk_drt = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BreakRotator", sx + 1280, 560)
            n_abs_dyt = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Abs", sx + 1420, 560)
            n_yaw_rate = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Divide_DoubleDouble", sx + 1560, 560)
            n_le_yr90 = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "LessEqual_DoubleDouble", sx + 1700, 560, {"B": "90.0"})
            n_le_yr340 = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "LessEqual_DoubleDouble", sx + 1700, 600, {"B": "300.0"})
            n_le_dec320 = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "LessEqual_DoubleDouble", sx + 1560, 720, {"B": "240.0"})
            n_lt_decds = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Less_DoubleDouble", sx + 1560, 780, {"B": "-0.5"})
            n_and_decok = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", sx + 1700, 740)
            n_or_pivdec = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanOR", sx + 1820, 700)
            n_or_spdok = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanOR", sx + 1820, 640)
            n_and_yrl = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", sx + 1940, 580)
            n_ds_tick = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", sx + 1140, 640)
            n_abs_ds = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Abs", sx + 1280, 640)
            n_acc_rate = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Divide_DoubleDouble", sx + 1420, 640)
            n_gt_acc = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", sx + 1560, 640, {"B": "200.0"})
            n_or_el1 = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanOR", sx + 1420, 480)
            n_or_el2 = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanOR", sx + 1560, 480)
            n_and_elig = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", sx + 1700, 480)
            n_and_pawlk = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", sx + 1980, 480)

            wire_k2(ABP_PATH, "EventGraph", n_spset, "then", n_s_ika, "execute")
            wire_k2(ABP_PATH, "EventGraph", n_sel_ik, "ReturnValue", n_s_ika, "PawIKAlpha")
            wire_k2(ABP_PATH, "EventGraph", n_dt, "Output_Get", n_dt_safe, "A")
            wire_k2(ABP_PATH, "EventGraph", n_g_arot, "ReturnValue", n_dr_tick, "A")
            wire_k2(ABP_PATH, "EventGraph", n_g_parot, "PrevActorRot", n_dr_tick, "B")
            wire_k2(ABP_PATH, "EventGraph", n_dr_tick, "ReturnValue", n_brk_drt, "InRot")
            wire_k2(ABP_PATH, "EventGraph", n_brk_drt, "Yaw", n_abs_dyt, "A")
            wire_k2(ABP_PATH, "EventGraph", n_abs_dyt, "ReturnValue", n_yaw_rate, "A")
            wire_k2(ABP_PATH, "EventGraph", n_dt_safe, "ReturnValue", n_yaw_rate, "B")
            wire_k2(ABP_PATH, "EventGraph", n_yaw_rate, "ReturnValue", n_le_yr90, "A")
            wire_k2(ABP_PATH, "EventGraph", n_s2d, "ReturnValue", n_le_yr340, "A")
            wire_k2(ABP_PATH, "EventGraph", n_s2d, "ReturnValue", n_le_dec320, "A")
            wire_k2(ABP_PATH, "EventGraph", n_s2d, "ReturnValue", n_ds_tick, "A")
            wire_k2(ABP_PATH, "EventGraph", n_g_pspd, "PrevSpeed2D", n_ds_tick, "B")
            wire_k2(ABP_PATH, "EventGraph", n_ds_tick, "ReturnValue", n_lt_decds, "A")
            wire_k2(ABP_PATH, "EventGraph", n_le_dec320, "ReturnValue", n_and_decok, "A")
            wire_k2(ABP_PATH, "EventGraph", n_lt_decds, "ReturnValue", n_and_decok, "B")
            wire_k2(ABP_PATH, "EventGraph", n_s_bpiv, "Output_Get", n_or_pivdec, "A")
            wire_k2(ABP_PATH, "EventGraph", n_and_decok, "ReturnValue", n_or_pivdec, "B")
            wire_k2(ABP_PATH, "EventGraph", n_le_yr340, "ReturnValue", n_or_spdok, "A")
            wire_k2(ABP_PATH, "EventGraph", n_or_pivdec, "ReturnValue", n_or_spdok, "B")
            wire_k2(ABP_PATH, "EventGraph", n_le_yr90, "ReturnValue", n_and_yrl, "A")
            wire_k2(ABP_PATH, "EventGraph", n_or_spdok, "ReturnValue", n_and_yrl, "B")
            wire_k2(ABP_PATH, "EventGraph", n_ds_tick, "ReturnValue", n_abs_ds, "A")
            wire_k2(ABP_PATH, "EventGraph", n_abs_ds, "ReturnValue", n_acc_rate, "A")
            wire_k2(ABP_PATH, "EventGraph", n_dt_safe, "ReturnValue", n_acc_rate, "B")
            wire_k2(ABP_PATH, "EventGraph", n_acc_rate, "ReturnValue", n_gt_acc, "A")
            wire_k2(ABP_PATH, "EventGraph", n_s_bst, "Output_Get", n_or_el1, "A")
            wire_k2(ABP_PATH, "EventGraph", n_s_bpiv, "Output_Get", n_or_el1, "B")
            wire_k2(ABP_PATH, "EventGraph", n_or_el1, "ReturnValue", n_or_el2, "A")
            wire_k2(ABP_PATH, "EventGraph", n_gt_acc, "ReturnValue", n_or_el2, "B")
            wire_k2(ABP_PATH, "EventGraph", n_or_el2, "ReturnValue", n_and_elig, "A")
            wire_k2(ABP_PATH, "EventGraph", n_and_yrl, "ReturnValue", n_and_elig, "B")
            wire_k2(ABP_PATH, "EventGraph", n_and_uselk, "ReturnValue", n_and_pawlk, "A")
            wire_k2(ABP_PATH, "EventGraph", n_and_elig, "ReturnValue", n_and_pawlk, "B")
            ik_tail = n_s_ika

            # Pre-IK-safe World-Space Stance PawLock_0..3 with continuous DistAlpha (20..34 cm) + FInterpTo(45/22) smoothing (zero 40+ cm teleports!)
            for idx_p in range(4):
                px = 16600 + idx_p * 2600
                n_cv = add_call(ABP_PATH, "EventGraph", "/Script/Engine.AnimInstance", "GetCurveValue", px, 200, {"CurveName": f"PawLock_{idx_p}"})
                n_cv_gt = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", px + 180, 200, {"B": "0.35"})
                n_cur_lk = add_var_node(ABP_PATH, "EventGraph", f"bPawLocked_{idx_p}", False, px, 300)
                n_cur_rel = add_var_node(ABP_PATH, "EventGraph", f"bLockReleased_{idx_p}", False, px, 380)
                n_cur_a = add_var_node(ABP_PATH, "EventGraph", f"PawIKAlpha_{idx_p}", False, px, 460)
                n_cur_pw = add_var_node(ABP_PATH, "EventGraph", f"PlantedWorld_{idx_p}", False, px, 540)

                n_pw_diff = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Subtract_VectorVector", px + 180, 540)
                n_pw_dist = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "VSizeXY", px + 340, 540)
                n_le_leash = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "LessEqual_DoubleDouble", px + 500, 540, {"B": "34.0"})
                n_not_leash = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Not_PreBool", px + 660, 540)

                n_sock_diff = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Subtract_VectorVector", px + 180, 620)
                n_sock_dist = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "VSizeXY", px + 340, 620)
                n_sock_ok = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "LessEqual_DoubleDouble", px + 500, 620, {"B": "26.0"})

                n_and_cv_le = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", px + 340, 260)
                n_stay_lk = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", px + 500, 260)
                n_not_lk = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Not_PreBool", px + 180, 300)
                n_not_rel = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Not_PreBool", px + 180, 380)
                n_le_a01 = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "LessEqual_DoubleDouble", px + 180, 460, {"B": "0.01"})
                n_and_st1 = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", px + 340, 380)
                n_and_st2 = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", px + 500, 380)
                n_and_st3 = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", px + 660, 440)
                n_start_lk = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", px + 660, 380)
                n_next_lk = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanOR", px + 820, 320)

                n_broke = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", px + 820, 540)
                n_or_rel = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanOR", px + 980, 540)
                n_next_rel = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", px + 1140, 540)

                n_next_pw = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "SelectVector", px + 820, 680)
                n_lock_cs = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "InverseTransformLocation", px + 980, 680)
                n_lcs_brk = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BreakVector", px + 980, 740)
                n_lcs_zmax = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "FMax", px + 1040, 740, {"B": "-0.5"})
                n_lcs_mk = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "MakeVector", px + 1100, 740)

                n_tpw_diff = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Subtract_VectorVector", px + 980, 780)
                n_tpw_dist = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "VSizeXY", px + 1140, 780)
                n_dist_a = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "MapRangeClamped", px + 1300, 780, {
                    "InRangeA": "22.0", "InRangeB": "33.0", "OutRangeA": "1.0", "OutRangeB": "0.0",
                })

                n_fin_lk = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", px + 980, 320)
                n_fin_rel = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", px + 1300, 540)
                n_lk_a = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "SelectFloat", px + 1140, 320, {"B": "0.0"})
                n_tgt_a = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "SelectFloat", px + 1300, 320, {"A": "1.0"})
                n_a_rising = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", px + 1300, 400)
                n_a_spd = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "SelectFloat", px + 1440, 400, {"A": "200.0", "B": "13.0"})
                n_interp_a = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "FInterpTo", px + 1460, 320)
                n_le_t01 = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "LessEqual_DoubleDouble", px + 1460, 480, {"B": "0.01"})
                n_lt_s04 = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Less_DoubleDouble", px + 1600, 480, {"B": "0.04"})
                n_and_dz = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", px + 1740, 480)
                n_fin_a = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "SelectFloat", px + 1660, 320, {"A": "0.0"})

                n_gt_ca01 = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", px + 1140, 620, {"B": "0.01"})
                n_or_lktgt = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanOR", px + 1280, 620)
                n_not_slp_a = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Not_PreBool", px + 1280, 700)
                n_use_lktgt = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", px + 1420, 640)
                n_fin_tgt = add_call(ABP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "SelectVector", px + 1140, 680)

                # Stage A: snapshot outputs into Tmp* before mutating ANY per-paw state var
                n_s_tpw = add_var_node(ABP_PATH, "EventGraph", "TmpPW", True, px + 820, 0)
                n_s_tlk = add_var_node(ABP_PATH, "EventGraph", "TmpLocked", True, px + 1000, 0)
                n_s_trel = add_var_node(ABP_PATH, "EventGraph", "TmpReleased", True, px + 1180, 0)
                n_s_ta = add_var_node(ABP_PATH, "EventGraph", "TmpAlpha", True, px + 1360, 0)
                n_s_ttgt = add_var_node(ABP_PATH, "EventGraph", "TmpTarget", True, px + 1540, 0)
                # Stage B: commit Tmp* into persistent per-paw vars
                n_g_tlk = add_var_node(ABP_PATH, "EventGraph", "TmpLocked", False, px + 1720, 120)
                n_g_trel = add_var_node(ABP_PATH, "EventGraph", "TmpReleased", False, px + 1880, 120)
                n_g_tpw = add_var_node(ABP_PATH, "EventGraph", "TmpPW", False, px + 2040, 120)
                n_g_ttgt = add_var_node(ABP_PATH, "EventGraph", "TmpTarget", False, px + 2200, 120)
                n_g_ta = add_var_node(ABP_PATH, "EventGraph", "TmpAlpha", False, px + 2360, 120)
                n_s_flk = add_var_node(ABP_PATH, "EventGraph", f"bPawLocked_{idx_p}", True, px + 1720, 0)
                n_s_frel = add_var_node(ABP_PATH, "EventGraph", f"bLockReleased_{idx_p}", True, px + 1880, 0)
                n_s_fpw = add_var_node(ABP_PATH, "EventGraph", f"PlantedWorld_{idx_p}", True, px + 2040, 0)
                n_s_ftgt = add_var_node(ABP_PATH, "EventGraph", f"PawTarget_{idx_p}", True, px + 2200, 0)
                n_s_fa = add_var_node(ABP_PATH, "EventGraph", f"PawIKAlpha_{idx_p}", True, px + 2360, 0)

                wire_k2(ABP_PATH, "EventGraph", n_cv, "ReturnValue", n_cv_gt, "A")
                wire_k2(ABP_PATH, "EventGraph", n_cur_pw, f"PlantedWorld_{idx_p}", n_pw_diff, "A")
                wire_k2(ABP_PATH, "EventGraph", n_rsl_list[idx_p], "ReturnValue", n_pw_diff, "B")
                wire_k2(ABP_PATH, "EventGraph", n_pw_diff, "ReturnValue", n_pw_dist, "A")
                wire_k2(ABP_PATH, "EventGraph", n_pw_dist, "ReturnValue", n_le_leash, "A")
                wire_k2(ABP_PATH, "EventGraph", n_le_leash, "ReturnValue", n_not_leash, "A")

                wire_k2(ABP_PATH, "EventGraph", n_psl_list[idx_p], "ReturnValue", n_sock_diff, "A")
                wire_k2(ABP_PATH, "EventGraph", n_rsl_list[idx_p], "ReturnValue", n_sock_diff, "B")
                wire_k2(ABP_PATH, "EventGraph", n_sock_diff, "ReturnValue", n_sock_dist, "A")
                wire_k2(ABP_PATH, "EventGraph", n_sock_dist, "ReturnValue", n_sock_ok, "A")

                wire_k2(ABP_PATH, "EventGraph", n_cv_gt, "ReturnValue", n_and_cv_le, "A")
                wire_k2(ABP_PATH, "EventGraph", n_le_leash, "ReturnValue", n_and_cv_le, "B")
                wire_k2(ABP_PATH, "EventGraph", n_cur_lk, f"bPawLocked_{idx_p}", n_stay_lk, "A")
                wire_k2(ABP_PATH, "EventGraph", n_and_cv_le, "ReturnValue", n_stay_lk, "B")

                wire_k2(ABP_PATH, "EventGraph", n_cur_lk, f"bPawLocked_{idx_p}", n_not_lk, "A")
                wire_k2(ABP_PATH, "EventGraph", n_cur_rel, f"bLockReleased_{idx_p}", n_not_rel, "A")
                wire_k2(ABP_PATH, "EventGraph", n_cur_a, f"PawIKAlpha_{idx_p}", n_le_a01, "A")
                wire_k2(ABP_PATH, "EventGraph", n_not_lk, "ReturnValue", n_and_st1, "A")
                wire_k2(ABP_PATH, "EventGraph", n_not_rel, "ReturnValue", n_and_st1, "B")
                wire_k2(ABP_PATH, "EventGraph", n_and_st1, "ReturnValue", n_and_st2, "A")
                wire_k2(ABP_PATH, "EventGraph", n_le_a01, "ReturnValue", n_and_st2, "B")
                wire_k2(ABP_PATH, "EventGraph", n_and_st2, "ReturnValue", n_and_st3, "A")
                wire_k2(ABP_PATH, "EventGraph", n_sock_ok, "ReturnValue", n_and_st3, "B")
                wire_k2(ABP_PATH, "EventGraph", n_and_st3, "ReturnValue", n_start_lk, "A")
                wire_k2(ABP_PATH, "EventGraph", n_cv_gt, "ReturnValue", n_start_lk, "B")
                wire_k2(ABP_PATH, "EventGraph", n_stay_lk, "ReturnValue", n_next_lk, "A")
                wire_k2(ABP_PATH, "EventGraph", n_start_lk, "ReturnValue", n_next_lk, "B")

                wire_k2(ABP_PATH, "EventGraph", n_cur_lk, f"bPawLocked_{idx_p}", n_broke, "A")
                wire_k2(ABP_PATH, "EventGraph", n_not_leash, "ReturnValue", n_broke, "B")
                wire_k2(ABP_PATH, "EventGraph", n_cur_rel, f"bLockReleased_{idx_p}", n_or_rel, "A")
                wire_k2(ABP_PATH, "EventGraph", n_broke, "ReturnValue", n_or_rel, "B")
                wire_k2(ABP_PATH, "EventGraph", n_cv_gt, "ReturnValue", n_next_rel, "A")
                wire_k2(ABP_PATH, "EventGraph", n_or_rel, "ReturnValue", n_next_rel, "B")

                wire_k2(ABP_PATH, "EventGraph", n_psl_list[idx_p], "ReturnValue", n_next_pw, "A")
                wire_k2(ABP_PATH, "EventGraph", n_cur_pw, f"PlantedWorld_{idx_p}", n_next_pw, "B")
                wire_k2(ABP_PATH, "EventGraph", n_start_lk, "ReturnValue", n_next_pw, "bPickA")
                wire_k2(ABP_PATH, "EventGraph", n_mxform, "ReturnValue", n_lock_cs, "T")
                wire_k2(ABP_PATH, "EventGraph", n_s_tpw, "Output_Get", n_lock_cs, "Location")
                wire_k2(ABP_PATH, "EventGraph", n_lock_cs, "ReturnValue", n_lcs_brk, "InVec")
                wire_k2(ABP_PATH, "EventGraph", n_lcs_brk, "Z", n_lcs_zmax, "A")
                wire_k2(ABP_PATH, "EventGraph", n_lcs_brk, "X", n_lcs_mk, "X")
                wire_k2(ABP_PATH, "EventGraph", n_lcs_brk, "Y", n_lcs_mk, "Y")
                wire_k2(ABP_PATH, "EventGraph", n_lcs_zmax, "ReturnValue", n_lcs_mk, "Z")

                wire_k2(ABP_PATH, "EventGraph", n_s_tpw, "Output_Get", n_tpw_diff, "A")
                wire_k2(ABP_PATH, "EventGraph", n_rsl_list[idx_p], "ReturnValue", n_tpw_diff, "B")
                wire_k2(ABP_PATH, "EventGraph", n_tpw_diff, "ReturnValue", n_tpw_dist, "A")
                wire_k2(ABP_PATH, "EventGraph", n_tpw_dist, "ReturnValue", n_dist_a, "Value")

                wire_k2(ABP_PATH, "EventGraph", n_and_pawlk, "ReturnValue", n_fin_lk, "A")
                wire_k2(ABP_PATH, "EventGraph", n_next_lk, "ReturnValue", n_fin_lk, "B")
                wire_k2(ABP_PATH, "EventGraph", n_and_pawlk, "ReturnValue", n_fin_rel, "A")
                wire_k2(ABP_PATH, "EventGraph", n_next_rel, "ReturnValue", n_fin_rel, "B")
                wire_k2(ABP_PATH, "EventGraph", n_dist_a, "ReturnValue", n_lk_a, "A")
                wire_k2(ABP_PATH, "EventGraph", n_fin_lk, "ReturnValue", n_lk_a, "bPickA")
                wire_k2(ABP_PATH, "EventGraph", n_lk_a, "ReturnValue", n_tgt_a, "B")
                wire_k2(ABP_PATH, "EventGraph", n_and_ik_f, "ReturnValue", n_tgt_a, "bPickA")
                wire_k2(ABP_PATH, "EventGraph", n_tgt_a, "ReturnValue", n_a_rising, "A")
                wire_k2(ABP_PATH, "EventGraph", n_cur_a, f"PawIKAlpha_{idx_p}", n_a_rising, "B")
                wire_k2(ABP_PATH, "EventGraph", n_a_rising, "ReturnValue", n_a_spd, "bPickA")
                wire_k2(ABP_PATH, "EventGraph", n_cur_a, f"PawIKAlpha_{idx_p}", n_interp_a, "Current")
                wire_k2(ABP_PATH, "EventGraph", n_tgt_a, "ReturnValue", n_interp_a, "Target")
                wire_k2(ABP_PATH, "EventGraph", n_dt, "Output_Get", n_interp_a, "DeltaTime")
                wire_k2(ABP_PATH, "EventGraph", n_a_spd, "ReturnValue", n_interp_a, "InterpSpeed")
                wire_k2(ABP_PATH, "EventGraph", n_tgt_a, "ReturnValue", n_le_t01, "A")
                wire_k2(ABP_PATH, "EventGraph", n_interp_a, "ReturnValue", n_lt_s04, "A")
                wire_k2(ABP_PATH, "EventGraph", n_le_t01, "ReturnValue", n_and_dz, "A")
                wire_k2(ABP_PATH, "EventGraph", n_lt_s04, "ReturnValue", n_and_dz, "B")
                wire_k2(ABP_PATH, "EventGraph", n_interp_a, "ReturnValue", n_fin_a, "B")
                wire_k2(ABP_PATH, "EventGraph", n_and_dz, "ReturnValue", n_fin_a, "bPickA")

                wire_k2(ABP_PATH, "EventGraph", n_cur_a, f"PawIKAlpha_{idx_p}", n_gt_ca01, "A")
                wire_k2(ABP_PATH, "EventGraph", n_fin_lk, "ReturnValue", n_or_lktgt, "A")
                wire_k2(ABP_PATH, "EventGraph", n_gt_ca01, "ReturnValue", n_or_lktgt, "B")
                wire_k2(ABP_PATH, "EventGraph", n_and_ik_f, "ReturnValue", n_not_slp_a, "A")
                wire_k2(ABP_PATH, "EventGraph", n_not_slp_a, "ReturnValue", n_use_lktgt, "A")
                wire_k2(ABP_PATH, "EventGraph", n_or_lktgt, "ReturnValue", n_use_lktgt, "B")
                wire_k2(ABP_PATH, "EventGraph", n_lcs_mk, "ReturnValue", n_fin_tgt, "A")
                wire_k2(ABP_PATH, "EventGraph", n_pmk_list[idx_p], "ReturnValue", n_fin_tgt, "B")
                wire_k2(ABP_PATH, "EventGraph", n_use_lktgt, "ReturnValue", n_fin_tgt, "bPickA")

                wire_k2(ABP_PATH, "EventGraph", ik_tail, "then", n_s_tpw, "execute")
                wire_k2(ABP_PATH, "EventGraph", n_next_pw, "ReturnValue", n_s_tpw, "TmpPW")
                wire_k2(ABP_PATH, "EventGraph", n_s_tpw, "then", n_s_tlk, "execute")
                wire_k2(ABP_PATH, "EventGraph", n_fin_lk, "ReturnValue", n_s_tlk, "TmpLocked")
                wire_k2(ABP_PATH, "EventGraph", n_s_tlk, "then", n_s_trel, "execute")
                wire_k2(ABP_PATH, "EventGraph", n_fin_rel, "ReturnValue", n_s_trel, "TmpReleased")
                wire_k2(ABP_PATH, "EventGraph", n_s_trel, "then", n_s_ta, "execute")
                wire_k2(ABP_PATH, "EventGraph", n_fin_a, "ReturnValue", n_s_ta, "TmpAlpha")
                wire_k2(ABP_PATH, "EventGraph", n_s_ta, "then", n_s_ttgt, "execute")
                wire_k2(ABP_PATH, "EventGraph", n_fin_tgt, "ReturnValue", n_s_ttgt, "TmpTarget")

                wire_k2(ABP_PATH, "EventGraph", n_s_ttgt, "then", n_s_flk, "execute")
                wire_k2(ABP_PATH, "EventGraph", n_g_tlk, "TmpLocked", n_s_flk, f"bPawLocked_{idx_p}")
                wire_k2(ABP_PATH, "EventGraph", n_s_flk, "then", n_s_frel, "execute")
                wire_k2(ABP_PATH, "EventGraph", n_g_trel, "TmpReleased", n_s_frel, f"bLockReleased_{idx_p}")
                wire_k2(ABP_PATH, "EventGraph", n_s_frel, "then", n_s_fpw, "execute")
                wire_k2(ABP_PATH, "EventGraph", n_g_tpw, "TmpPW", n_s_fpw, f"PlantedWorld_{idx_p}")
                wire_k2(ABP_PATH, "EventGraph", n_s_fpw, "then", n_s_ftgt, "execute")
                wire_k2(ABP_PATH, "EventGraph", n_g_ttgt, "TmpTarget", n_s_ftgt, f"PawTarget_{idx_p}")
                wire_k2(ABP_PATH, "EventGraph", n_s_ftgt, "then", n_s_fa, "execute")
                wire_k2(ABP_PATH, "EventGraph", n_g_ta, "TmpAlpha", n_s_fa, f"PawIKAlpha_{idx_p}")
                ik_tail = n_s_fa

            n_s_parot = add_var_node(ABP_PATH, "EventGraph", "PrevActorRot", True, 26300, 0)
            n_s_pspd = add_var_node(ABP_PATH, "EventGraph", "PrevSpeed2D", True, 26520, 0)
            wire_k2(ABP_PATH, "EventGraph", ik_tail, "then", n_s_parot, "execute")
            wire_k2(ABP_PATH, "EventGraph", n_g_arot, "ReturnValue", n_s_parot, "PrevActorRot")
            wire_k2(ABP_PATH, "EventGraph", n_s_parot, "then", n_s_pspd, "execute")
            wire_k2(ABP_PATH, "EventGraph", n_s2d, "ReturnValue", n_s_pspd, "PrevSpeed2D")
            ik_tail = n_s_pspd
        tail_ev = ik_tail

    # Update Trajectory for PoseSearch Motion Matching!
    if ARCH in ("gasp", "als-gasp"):
        n_sv = add_var_node(ABP_PATH, "EventGraph", "Velocity", True, 26800, 0)
        n_self_t = spawn_key(ABP_PATH, "EventGraph", "NODE K2Node_Self", 26800, 140)
        n_tr_g = add_var_node(ABP_PATH, "EventGraph", "Trajectory", False, 26800, 220)
        n_td_g = add_var_node(ABP_PATH, "EventGraph", "TrajectoryData", False, 26800, 300)
        n_yaw_g = add_var_node(ABP_PATH, "EventGraph", "PreviousDesiredControllerYaw", False, 26800, 380)
        n_gen = add_call(ABP_PATH, "EventGraph", "/Script/PoseSearch.PoseSearchTrajectoryLibrary", "PoseSearchGenerateTransformTrajectory", 27040, 0, {
            "InHistorySamplingInterval": "-1.0", "InTrajectoryHistoryCount": "30",
            "InPredictionSamplingInterval": "0.1", "InTrajectoryPredictionCount": "15",
        })
        n_st_tr = add_var_node(ABP_PATH, "EventGraph", "Trajectory", True, 27360, 0)
        wire_k2(ABP_PATH, "EventGraph", tail_ev, "then", n_sv, "execute")
        wire_k2(ABP_PATH, "EventGraph", n_vel, "ReturnValue", n_sv, "Velocity")
        wire_k2(ABP_PATH, "EventGraph", n_sv, "then", n_gen, "execute")
        wire_k2(ABP_PATH, "EventGraph", n_self_t, "self", n_gen, "InAnimInstance")
        wire_k2(ABP_PATH, "EventGraph", n_tr_g, "Trajectory", n_gen, "InOutTrajectory")
        wire_k2(ABP_PATH, "EventGraph", n_td_g, "TrajectoryData", n_gen, "InTrajectoryData")
        wire_k2(ABP_PATH, "EventGraph", n_dt, "Output_Get", n_gen, "InDeltaTime")
        wire_k2(ABP_PATH, "EventGraph", n_yaw_g, "PreviousDesiredControllerYaw", n_gen, "InOutDesiredControllerYawLastUpdate")
        wire_k2(ABP_PATH, "EventGraph", n_gen, "then", n_st_tr, "execute")
        wire_k2(ABP_PATH, "EventGraph", n_gen, "OutTrajectory", n_st_tr, "Trajectory")
        tail_ev = n_st_tr

abp_rep = json.loads(GL.compile_blueprint_with_report_to_json(ABP_PATH))
if not abp_rep.get("ok"):
    raise RuntimeError(f"{ABP_NAME} compile failed: {abp_rep}")
EA.save_asset(ABP_PATH, only_if_is_dirty=False)

# ==============================================================================
# STEP 5: Build 100% Engine-Native Playable Character BP_<Species>_<Arch>
# ==============================================================================
if EA.does_asset_exist(BP_PATH):
    bp = unreal.load_asset(BP_PATH)
    for gn_clear in ("EventGraph", "CycleOverlay", "TryTraversalAction"):
        for n in list(B.get_nodes_in_graph(BP_PATH, gn_clear, 0, "", False) or []):
            if "FunctionEntry" not in str(n.node_type) and "ReceiveTick" not in str(n.node_type) and "Tick" not in str(n.node_title) and "BeginPlay" not in str(n.node_title):
                B.delete_node(BP_PATH, gn_clear, str(n.node_id))
else:
    jcall(GC.create_blueprint_asset, {
        "package_path": TARGET_ROOT, "asset_name": BP_NAME,
        "blueprint_type": "Blueprint", "parent_class": "/Script/Engine.Character",
        "target_path": BP_PATH, "dry_run": False,
    })
    bp = unreal.load_asset(BP_PATH)

# SCS: SpringArm -> Camera (+ MotionWarping for Dog traversal!)
jcall(GC.manage_scs_components, {"blueprint": BP_PATH, "name": "CameraBoom", "component_class": "/Script/Engine.SpringArmComponent", "target_path": BP_PATH, "dry_run": False})
jcall(GC.manage_scs_components, {"blueprint": BP_PATH, "name": "FollowCamera", "component_class": "/Script/Engine.CameraComponent", "parent": "CameraBoom", "target_path": BP_PATH, "dry_run": False})
if not IS_AQUATIC:
    jcall(GC.manage_scs_components, {"blueprint": BP_PATH, "name": "MotionWarping", "component_class": "/Script/MotionWarping.MotionWarpingComponent", "target_path": BP_PATH, "dry_run": False})

BP_VARS = [
    {"name": "OverlayIndex", "type": "int", "default": "0"},
    {"name": "OverlayCount", "type": "int", "default": "3" if IS_AQUATIC else "4"},
    {"name": "bSprinting", "type": "bool", "default": "false"},
    {"name": "bWalking", "type": "bool", "default": "false"},
    {"name": "bMoveFwd", "type": "bool", "default": "false"},
    {"name": "bMoveBack", "type": "bool", "default": "false"},
    {"name": "bMoveRight", "type": "bool", "default": "false"},
    {"name": "bMoveLeft", "type": "bool", "default": "false"},
    {"name": "bMoveUp", "type": "bool", "default": "false"},
    {"name": "bMoveDown", "type": "bool", "default": "false"},
    {"name": "HeadAimYaw", "type": "double", "default": "0.0"},
    {"name": "HeadAimPitch", "type": "double", "default": "0.0"},
    {"name": "bAimActive", "type": "bool", "default": "false"},
]
if not IS_AQUATIC:
    BP_VARS.extend([
        {"name": "bTurningInPlace", "type": "bool", "default": "false"},
        {"name": "IdleDwellTimer", "type": "double", "default": "1.0"},
        {"name": "bDoingTraversal", "type": "bool", "default": "false"},
        {"name": "bTraversalVault", "type": "bool", "default": "false"},
        {"name": "TraversalElapsed", "type": "double", "default": "0.0"},
        {"name": "TraversalDuration", "type": "double", "default": "0.75"},
        {"name": "TraversalStartLoc", "type": "vector"},
        {"name": "TraversalClearLoc", "type": "vector"},
        {"name": "TraversalMidLoc", "type": "vector"},
        {"name": "TraversalTargetLoc", "type": "vector"},
        {"name": "TraversalHitActor", "type": "/Script/Engine.Actor"},
        {"name": "AM_Dog_Vault", "type": "/Script/Engine.AnimMontage"},
        {"name": "AM_Dog_Mantle", "type": "/Script/Engine.AnimMontage"},
    ])
jcall(GC.manage_blueprint_variables, {"blueprint": BP_PATH, "target_path": BP_PATH, "variables": BP_VARS, "dry_run": False})
unreal.BlueprintEditorLibrary.compile_blueprint(bp)

# Configure CDO mesh, AnimClass, capsule, camera boom, and CMC (2D ground vs 3D aquatic swimming!)
cdo = unreal.get_default_object(bp.generated_class())
cap = cdo.get_editor_property("capsule_component")
mesh_c = cdo.get_editor_property("mesh")
cmc = cdo.get_editor_property("character_movement")
if IS_AQUATIC:
    cap.set_capsule_size(40.0, 42.0, False)
    mesh_c.set_skeletal_mesh_asset(MESH_ASSET)
    mesh_c.set_anim_instance_class(abp.generated_class())
    mesh_c.set_editor_property("relative_location", unreal.Vector(0.0, 0.0, -50.0))
    mesh_c.set_editor_property("relative_rotation", unreal.Rotator(pitch=0.0, yaw=0.0, roll=0.0))
    cmc.set_editor_property("default_land_movement_mode", unreal.MovementMode.MOVE_SWIMMING)
    cmc.set_editor_property("default_water_movement_mode", unreal.MovementMode.MOVE_SWIMMING)
    cmc.set_editor_property("gravity_scale", 0.0)
    cmc.set_editor_property("buoyancy", 1.0)
    cmc.set_editor_property("max_swim_speed", 360.0)
    cmc.set_editor_property("braking_deceleration_swimming", 220.0)
    cmc.set_editor_property("max_acceleration", 900.0)
    cmc.set_editor_property("orient_rotation_to_movement", True)
    cmc.set_editor_property("rotation_rate", unreal.Rotator(pitch=0.0, yaw=360.0, roll=0.0))
    np = cmc.get_editor_property("nav_agent_props")
    np.set_editor_property("can_swim", True)
    cmc.set_editor_property("nav_agent_props", np)
else:
    cap.set_capsule_size(34.0, 44.0, False)
    mesh_c.set_skeletal_mesh_asset(MESH_ASSET)
    mesh_c.set_anim_instance_class(abp.generated_class())
    mesh_c.set_editor_property("relative_location", unreal.Vector(0.0, 0.0, -45.5))
    mesh_c.set_editor_property("relative_rotation", unreal.Rotator(pitch=0.0, yaw=0.0, roll=0.0))
    cmc.set_editor_property("max_walk_speed", 310.0)
    cmc.set_editor_property("max_walk_speed_crouched", 140.0)
    cmc.set_editor_property("max_acceleration", 1600.0)
    cmc.set_editor_property("braking_deceleration_walking", 2000.0)
    cmc.set_editor_property("ground_friction", 8.0)
    cmc.set_editor_property("jump_z_velocity", 440.0)
    cmc.set_editor_property("walkable_floor_angle", 52.0)
    cmc.set_editor_property("orient_rotation_to_movement", True)
    cmc.set_editor_property("rotation_rate", unreal.Rotator(pitch=0.0, yaw=540.0, roll=0.0))
    np = cmc.get_editor_property("nav_agent_props")
    np.set_editor_property("can_crouch", True)
    cmc.set_editor_property("nav_agent_props", np)

cdo.set_editor_property("use_controller_rotation_yaw", False)
cdo.set_editor_property("use_controller_rotation_pitch", False)
cdo.set_editor_property("use_controller_rotation_roll", False)
if not IS_AQUATIC and DOG_MONTAGES:
    cdo.set_editor_property("AM_Dog_Vault", unreal.load_asset(DOG_MONTAGES["AM_Dog_Vault"]))
    cdo.set_editor_property("AM_Dog_Mantle", unreal.load_asset(DOG_MONTAGES["AM_Dog_Mantle"]))

# Configure SpringArm & FollowCamera via SCS (internal_variable_name + SetComponentProperty)
arm_len = 340.0 if IS_AQUATIC else 300.0
scs = bp.get_editor_property("simple_construction_script") if hasattr(bp, "simple_construction_script") else None
for node in (scs.get_all_nodes() if scs else []):
    vname = str(node.get_editor_property("internal_variable_name") if hasattr(node, "internal_variable_name") else node.get_editor_property("component_variable_name"))
    tmpl = node.get_editor_property("component_template")
    if vname == "CameraBoom" and tmpl:
        tmpl.set_editor_property("target_arm_length", arm_len)
        tmpl.set_editor_property("use_pawn_control_rotation", True)
        tmpl.set_editor_property("inherit_pitch", True)
        tmpl.set_editor_property("inherit_yaw", True)
        tmpl.set_editor_property("inherit_roll", False)
        tmpl.set_editor_property("do_collision_test", True)
        tmpl.set_editor_property("enable_camera_lag", False)
        tmpl.set_editor_property("camera_lag_speed", 0.0)
        tmpl.set_editor_property("enable_camera_rotation_lag", False)
        tmpl.set_editor_property("camera_rotation_lag_speed", 0.0)
        tmpl.set_editor_property("socket_offset", unreal.Vector(0.0, 0.0, 55.0))
    elif vname == "FollowCamera" and tmpl:
        tmpl.set_editor_property("use_pawn_control_rotation", False)
        tmpl.set_editor_property("relative_location", unreal.Vector(0.0, 0.0, 0.0))
        tmpl.set_editor_property("relative_rotation", unreal.Rotator(0.0, 0.0, 0.0))

for prop, val in (
    ("TargetArmLength", str(arm_len)),
    ("bUsePawnControlRotation", "true"),
    ("bInheritPitch", "true"),
    ("bInheritYaw", "true"),
    ("bInheritRoll", "false"),
    ("bDoCollisionTest", "true"),
    ("bEnableCameraLag", "false"),
    ("CameraLagSpeed", "0.0"),
    ("bEnableCameraRotationLag", "false"),
    ("CameraRotationLagSpeed", "0.0"),
    ("SocketOffset", "(X=0.000000,Y=0.000000,Z=55.000000)"),
):
    B.set_component_property(BP_PATH, "CameraBoom", prop, val)
for prop, val in (
    ("bUsePawnControlRotation", "false"),
    ("RelativeLocation", "(X=0.000000,Y=0.000000,Z=0.000000)"),
    ("RelativeRotation", "(Pitch=0.000000,Yaw=0.000000,Roll=0.000000)"),
):
    B.set_component_property(BP_PATH, "FollowCamera", prop, val)

# Wire full K2 controls (WASD, Mouse, Shift sprint/burst, Ctrl walk/dive, Space jump/ascend, C crouch/dive, [ ] overlay, RMB aim!)
def add_k(key, x, y):
    return jcall(GC.add_input_key_event_node, {
        "blueprint": BP_PATH, "graph": "EventGraph", "key": key,
        "x": x, "y": y, "consume_input": False, "override_parent": True,
        "target_path": BP_PATH, "dry_run": False,
    })["id"]

# Create SetOverlayIndex(Delta) helper
B.create_function_graph(BP_PATH, "CycleOverlay")
B.add_function_parameter(BP_PATH, "CycleOverlay", "Delta", "int", False)
unreal.BlueprintEditorLibrary.compile_blueprint(bp)
co_ent = entry_id(BP_PATH, "CycleOverlay")
co_g = add_var_node(BP_PATH, "CycleOverlay", "OverlayIndex", False, -200, 120)
co_cnt = add_var_node(BP_PATH, "CycleOverlay", "OverlayCount", False, -200, 220)
co_add = add_call(BP_PATH, "CycleOverlay", "/Script/Engine.KismetMathLibrary", "Add_IntInt", 0, 120)
co_add2 = add_call(BP_PATH, "CycleOverlay", "/Script/Engine.KismetMathLibrary", "Add_IntInt", 180, 120)
co_mod = add_call(BP_PATH, "CycleOverlay", "/Script/Engine.KismetMathLibrary", "Percent_IntInt", 360, 120)
co_set = add_var_node(BP_PATH, "CycleOverlay", "OverlayIndex", True, 560, 0)
wire_k2(BP_PATH, "CycleOverlay", co_g, "OverlayIndex", co_add, "A")
wire_k2(BP_PATH, "CycleOverlay", co_ent, "Delta", co_add, "B")
wire_k2(BP_PATH, "CycleOverlay", co_add, "ReturnValue", co_add2, "A")
wire_k2(BP_PATH, "CycleOverlay", co_cnt, "OverlayCount", co_add2, "B")
wire_k2(BP_PATH, "CycleOverlay", co_add2, "ReturnValue", co_mod, "A")
wire_k2(BP_PATH, "CycleOverlay", co_cnt, "OverlayCount", co_mod, "B")
wire_k2(BP_PATH, "CycleOverlay", co_ent, "then", co_set, "execute")
wire_k2(BP_PATH, "CycleOverlay", co_mod, "ReturnValue", co_set, "OverlayIndex")

# Build TryTraversalAction() -> bStarted for Dog (50-130 cm barriers/ledges, Vault vs Mantle, non-clipping clearance arc!)
if not IS_AQUATIC:
    tr_g = "TryTraversalAction"
    B.create_function_graph(BP_PATH, tr_g)
    for p in list(B.get_function_parameters(BP_PATH, tr_g) or []):
        B.remove_function_parameter(BP_PATH, tr_g, str(p.parameter_name), bool(p.is_output))
    B.add_function_parameter(BP_PATH, tr_g, "bStarted", "bool", True)
    unreal.BlueprintEditorLibrary.compile_blueprint(bp)

    tr_ent = entry_id(BP_PATH, tr_g)
    tr_busy = add_var_node(BP_PATH, tr_g, "bDoingTraversal", False, -220, 140)
    tr_cmc = add_var_node(BP_PATH, tr_g, "CharacterMovement", False, -220, 220)
    tr_fall = add_call(BP_PATH, tr_g, "/Script/Engine.NavMovementComponent", "IsFalling", -20, 220)
    tr_or_busy = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "BooleanOR", 140, 160)
    tr_br_busy = spawn_key(BP_PATH, tr_g, "NODE K2Node_IfThenElse", 300, 0)
    tr_ret_f0 = spawn_key(BP_PATH, tr_g, "NODE K2Node_FunctionResult", 500, -140)
    B.set_node_pin_value(BP_PATH, tr_g, tr_ret_f0, "bStarted", "false")
    wire_k2(BP_PATH, tr_g, tr_cmc, "CharacterMovement", tr_fall, "self")
    wire_k2(BP_PATH, tr_g, tr_busy, "bDoingTraversal", tr_or_busy, "A")
    wire_k2(BP_PATH, tr_g, tr_fall, "ReturnValue", tr_or_busy, "B")
    wire_k2(BP_PATH, tr_g, tr_ent, "then", tr_br_busy, "execute")
    wire_k2(BP_PATH, tr_g, tr_or_busy, "ReturnValue", tr_br_busy, "Condition")
    wire_k2(BP_PATH, tr_g, tr_br_busy, "then", tr_ret_f0, "execute")

    # Forward CapsuleTraceSingle (Start = ActorLoc + (0,0,15), End = Start + Fwd*150)
    tr_loc = add_call(BP_PATH, tr_g, "/Script/Engine.Actor", "K2_GetActorLocation", 200, 320)
    tr_fwd = add_call(BP_PATH, tr_g, "/Script/Engine.Actor", "GetActorForwardVector", 200, 400)
    tr_arot = add_call(BP_PATH, tr_g, "/Script/Engine.Actor", "K2_GetActorRotation", 200, 480)
    tr_fstart = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "Add_VectorVector", 420, 320, {"B": "0.000000,0.000000,15.000000"})
    tr_fwd150 = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "Multiply_VectorFloat", 420, 400, {"B": "150.0"})
    tr_fend = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "Add_VectorVector", 600, 360)
    tr_cap_tr = add_call(BP_PATH, tr_g, "/Script/Engine.KismetSystemLibrary", "CapsuleTraceSingle", 760, 0, {
        "Radius": "24.0", "HalfHeight": "38.0", "TraceChannel": "TraceTypeQuery1",
        "bTraceComplex": "false", "bIgnoreSelf": "true", "DrawDebugType": "None",
    })
    tr_br_hit1 = spawn_key(BP_PATH, tr_g, "NODE K2Node_IfThenElse", 1040, 0)
    tr_ret_f1 = spawn_key(BP_PATH, tr_g, "NODE K2Node_FunctionResult", 1240, -140)
    B.set_node_pin_value(BP_PATH, tr_g, tr_ret_f1, "bStarted", "false")
    wire_k2(BP_PATH, tr_g, tr_br_busy, "else", tr_cap_tr, "execute")
    wire_k2(BP_PATH, tr_g, tr_loc, "ReturnValue", tr_fstart, "A")
    wire_k2(BP_PATH, tr_g, tr_fwd, "ReturnValue", tr_fwd150, "A")
    wire_k2(BP_PATH, tr_g, tr_fstart, "ReturnValue", tr_fend, "A")
    wire_k2(BP_PATH, tr_g, tr_fwd150, "ReturnValue", tr_fend, "B")
    wire_k2(BP_PATH, tr_g, tr_fstart, "ReturnValue", tr_cap_tr, "Start")
    wire_k2(BP_PATH, tr_g, tr_fend, "ReturnValue", tr_cap_tr, "End")
    wire_k2(BP_PATH, tr_g, tr_cap_tr, "then", tr_br_hit1, "execute")
    wire_k2(BP_PATH, tr_g, tr_cap_tr, "ReturnValue", tr_br_hit1, "Condition")
    wire_k2(BP_PATH, tr_g, tr_br_hit1, "else", tr_ret_f1, "execute")

    # Break Fwd hit & reject non-wall / gentle slopes (Abs(ImpactNormal.Z) >= 0.5)
    tr_bh1 = add_call(BP_PATH, tr_g, "/Script/Engine.GameplayStatics", "BreakHitResult", 1040, 260)
    tr_brk_n1 = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "BreakVector", 1240, 320)
    tr_abs_n1 = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "Abs", 1420, 320)
    tr_lt_wall = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "Less_DoubleDouble", 1580, 320, {"B": "0.5"})
    tr_br_wall = spawn_key(BP_PATH, tr_g, "NODE K2Node_IfThenElse", 1480, 0)
    tr_ret_f2 = spawn_key(BP_PATH, tr_g, "NODE K2Node_FunctionResult", 1680, -140)
    B.set_node_pin_value(BP_PATH, tr_g, tr_ret_f2, "bStarted", "false")
    wire_k2(BP_PATH, tr_g, tr_cap_tr, "OutHit", tr_bh1, "Hit")
    wire_k2(BP_PATH, tr_g, tr_bh1, "ImpactNormal", tr_brk_n1, "InVec")
    wire_k2(BP_PATH, tr_g, tr_brk_n1, "Z", tr_abs_n1, "A")
    wire_k2(BP_PATH, tr_g, tr_abs_n1, "ReturnValue", tr_lt_wall, "A")
    wire_k2(BP_PATH, tr_g, tr_br_hit1, "then", tr_br_wall, "execute")
    wire_k2(BP_PATH, tr_g, tr_lt_wall, "ReturnValue", tr_br_wall, "Condition")
    wire_k2(BP_PATH, tr_g, tr_br_wall, "else", tr_ret_f2, "execute")

    # Top downward trace at (ImpactPoint - ImpactNormal * 24) from ActorLoc.Z + 170 down to ActorLoc.Z - 30
    tr_wn24 = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "Multiply_VectorFloat", 1240, 460, {"B": "-24.0"})
    tr_top_xy = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "Add_VectorVector", 1420, 460)
    tr_brk_txy = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "BreakVector", 1600, 460)
    tr_brk_aloc = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "BreakVector", 1600, 560)
    tr_az_p170 = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "Add_DoubleDouble", 1780, 520, {"B": "170.0"})
    tr_az_m30 = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 1780, 600, {"B": "30.0"})
    tr_top_s = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "MakeVector", 1960, 440)
    tr_top_e = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "MakeVector", 1960, 560)
    tr_lt_top = add_call(BP_PATH, tr_g, "/Script/Engine.KismetSystemLibrary", "LineTraceSingle", 2140, 0, {
        "TraceChannel": "TraceTypeQuery1", "bTraceComplex": "false", "bIgnoreSelf": "true", "DrawDebugType": "None",
    })
    wire_k2(BP_PATH, tr_g, tr_bh1, "ImpactNormal", tr_wn24, "A")
    wire_k2(BP_PATH, tr_g, tr_bh1, "ImpactPoint", tr_top_xy, "A")
    wire_k2(BP_PATH, tr_g, tr_wn24, "ReturnValue", tr_top_xy, "B")
    wire_k2(BP_PATH, tr_g, tr_top_xy, "ReturnValue", tr_brk_txy, "InVec")
    wire_k2(BP_PATH, tr_g, tr_loc, "ReturnValue", tr_brk_aloc, "InVec")
    wire_k2(BP_PATH, tr_g, tr_brk_aloc, "Z", tr_az_p170, "A")
    wire_k2(BP_PATH, tr_g, tr_brk_aloc, "Z", tr_az_m30, "A")
    wire_k2(BP_PATH, tr_g, tr_brk_txy, "X", tr_top_s, "X")
    wire_k2(BP_PATH, tr_g, tr_brk_txy, "Y", tr_top_s, "Y")
    wire_k2(BP_PATH, tr_g, tr_az_p170, "ReturnValue", tr_top_s, "Z")
    wire_k2(BP_PATH, tr_g, tr_brk_txy, "X", tr_top_e, "X")
    wire_k2(BP_PATH, tr_g, tr_brk_txy, "Y", tr_top_e, "Y")
    wire_k2(BP_PATH, tr_g, tr_az_m30, "ReturnValue", tr_top_e, "Z")
    wire_k2(BP_PATH, tr_g, tr_br_wall, "then", tr_lt_top, "execute")
    wire_k2(BP_PATH, tr_g, tr_top_s, "ReturnValue", tr_lt_top, "Start")
    wire_k2(BP_PATH, tr_g, tr_top_e, "ReturnValue", tr_lt_top, "End")

    # Check Top hit valid & height in [45, 145] cm & TopNormal.Z > 0.75
    tr_bh2 = add_call(BP_PATH, tr_g, "/Script/Engine.GameplayStatics", "BreakHitResult", 2140, 260)
    tr_brk_tpt = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "BreakVector", 2320, 260)
    tr_brk_tn = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "BreakVector", 2320, 360)
    tr_basez = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 2320, 460, {"B": "44.0"})
    tr_obh = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 2500, 300)
    tr_ge45 = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "GreaterEqual_DoubleDouble", 2680, 240, {"B": "45.0"})
    tr_le145 = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "LessEqual_DoubleDouble", 2680, 320, {"B": "145.0"})
    tr_gt75 = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 2680, 400, {"B": "0.75"})
    tr_and_h1 = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 2860, 240)
    tr_and_h2 = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 2860, 320)
    tr_and_h3 = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 3020, 260)
    tr_br_h = spawn_key(BP_PATH, tr_g, "NODE K2Node_IfThenElse", 3160, 0)
    tr_ret_f3 = spawn_key(BP_PATH, tr_g, "NODE K2Node_FunctionResult", 3360, -140)
    B.set_node_pin_value(BP_PATH, tr_g, tr_ret_f3, "bStarted", "false")
    wire_k2(BP_PATH, tr_g, tr_lt_top, "OutHit", tr_bh2, "Hit")
    wire_k2(BP_PATH, tr_g, tr_bh2, "ImpactPoint", tr_brk_tpt, "InVec")
    wire_k2(BP_PATH, tr_g, tr_bh2, "ImpactNormal", tr_brk_tn, "InVec")
    wire_k2(BP_PATH, tr_g, tr_brk_aloc, "Z", tr_basez, "A")
    wire_k2(BP_PATH, tr_g, tr_brk_tpt, "Z", tr_obh, "A")
    wire_k2(BP_PATH, tr_g, tr_basez, "ReturnValue", tr_obh, "B")
    wire_k2(BP_PATH, tr_g, tr_obh, "ReturnValue", tr_ge45, "A")
    wire_k2(BP_PATH, tr_g, tr_obh, "ReturnValue", tr_le145, "A")
    wire_k2(BP_PATH, tr_g, tr_brk_tn, "Z", tr_gt75, "A")
    wire_k2(BP_PATH, tr_g, tr_lt_top, "ReturnValue", tr_and_h1, "A")
    wire_k2(BP_PATH, tr_g, tr_ge45, "ReturnValue", tr_and_h1, "B")
    wire_k2(BP_PATH, tr_g, tr_le145, "ReturnValue", tr_and_h2, "A")
    wire_k2(BP_PATH, tr_g, tr_gt75, "ReturnValue", tr_and_h2, "B")
    wire_k2(BP_PATH, tr_g, tr_and_h1, "ReturnValue", tr_and_h3, "A")
    wire_k2(BP_PATH, tr_g, tr_and_h2, "ReturnValue", tr_and_h3, "B")
    wire_k2(BP_PATH, tr_g, tr_lt_top, "then", tr_br_h, "execute")
    wire_k2(BP_PATH, tr_g, tr_and_h3, "ReturnValue", tr_br_h, "Condition")
    wire_k2(BP_PATH, tr_g, tr_br_h, "else", tr_ret_f3, "execute")

    # Back trace at TopPt + Fwd * 95 from TopPt.Z + 40 down to ActorLoc.Z - 140 (separates thin Barrier Vault vs deep Platform Mantle!)
    tr_fwd95 = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "Multiply_VectorFloat", 3160, 400, {"B": "95.0"})
    tr_bk_xy = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "Add_VectorVector", 3340, 400)
    tr_brk_bk = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "BreakVector", 3500, 400)
    tr_tz_p40 = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "Add_DoubleDouble", 3500, 500, {"B": "40.0"})
    tr_az_m140 = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 3500, 580, {"B": "140.0"})
    tr_bk_s = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "MakeVector", 3680, 380)
    tr_bk_e = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "MakeVector", 3680, 500)
    tr_lt_bk = add_call(BP_PATH, tr_g, "/Script/Engine.KismetSystemLibrary", "LineTraceSingle", 3860, 0, {
        "TraceChannel": "TraceTypeQuery1", "bTraceComplex": "false", "bIgnoreSelf": "true", "DrawDebugType": "None",
    })
    wire_k2(BP_PATH, tr_g, tr_fwd, "ReturnValue", tr_fwd95, "A")
    wire_k2(BP_PATH, tr_g, tr_bh2, "ImpactPoint", tr_bk_xy, "A")
    wire_k2(BP_PATH, tr_g, tr_fwd95, "ReturnValue", tr_bk_xy, "B")
    wire_k2(BP_PATH, tr_g, tr_bk_xy, "ReturnValue", tr_brk_bk, "InVec")
    wire_k2(BP_PATH, tr_g, tr_brk_tpt, "Z", tr_tz_p40, "A")
    wire_k2(BP_PATH, tr_g, tr_brk_aloc, "Z", tr_az_m140, "A")
    wire_k2(BP_PATH, tr_g, tr_brk_bk, "X", tr_bk_s, "X")
    wire_k2(BP_PATH, tr_g, tr_brk_bk, "Y", tr_bk_s, "Y")
    wire_k2(BP_PATH, tr_g, tr_tz_p40, "ReturnValue", tr_bk_s, "Z")
    wire_k2(BP_PATH, tr_g, tr_brk_bk, "X", tr_bk_e, "X")
    wire_k2(BP_PATH, tr_g, tr_brk_bk, "Y", tr_bk_e, "Y")
    wire_k2(BP_PATH, tr_g, tr_az_m140, "ReturnValue", tr_bk_e, "Z")
    wire_k2(BP_PATH, tr_g, tr_br_h, "then", tr_lt_bk, "execute")
    wire_k2(BP_PATH, tr_g, tr_bk_s, "ReturnValue", tr_lt_bk, "Start")
    wire_k2(BP_PATH, tr_g, tr_bk_e, "ReturnValue", tr_lt_bk, "End")

    tr_bh3 = add_call(BP_PATH, tr_g, "/Script/Engine.GameplayStatics", "BreakHitResult", 3860, 260)
    tr_brk_bpt = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "BreakVector", 4040, 260)
    tr_tz_m35 = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 4040, 360, {"B": "35.0"})
    tr_drop_lt = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "Less_DoubleDouble", 4220, 300)
    tr_is_vlt = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "BooleanAND", 4380, 240)
    wire_k2(BP_PATH, tr_g, tr_lt_bk, "OutHit", tr_bh3, "Hit")
    wire_k2(BP_PATH, tr_g, tr_bh3, "Location", tr_brk_bpt, "InVec")
    wire_k2(BP_PATH, tr_g, tr_brk_tpt, "Z", tr_tz_m35, "A")
    wire_k2(BP_PATH, tr_g, tr_brk_bpt, "Z", tr_drop_lt, "A")
    wire_k2(BP_PATH, tr_g, tr_tz_m35, "ReturnValue", tr_drop_lt, "B")
    wire_k2(BP_PATH, tr_g, tr_lt_bk, "ReturnValue", tr_is_vlt, "A")
    wire_k2(BP_PATH, tr_g, tr_drop_lt, "ReturnValue", tr_is_vlt, "B")

    # Compute zero-clipping ClearLoc / MidLoc / TargetLoc cleanly for 3-phase Vault & Mantle:
    # ClearLoc holds StartLoc.XY (in front of obstacle) while raising Z to TopZ + 54.0 (10 cm clearance!)
    # Vault MidLoc flies horizontally at BackPt.XY, TopZ + 54.0 before dropping cleanly at BackPt.Z + 46.0
    # Mantle MidLoc lands onto TopPt + Fwd*45 at TopZ + 50.0 before settling at TopZ + 46.0
    tr_fwd45 = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "Multiply_VectorFloat", 4200, 520, {"B": "45.0"})
    tr_clrz = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "Add_DoubleDouble", 4400, 380, {"B": "54.0"})
    tr_midz_m = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "Add_DoubleDouble", 4400, 440, {"B": "50.0"})
    tr_clr_all = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "MakeVector", 4600, 380)
    tr_v_mid = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "MakeVector", 4600, 450)
    tr_v_tgt = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "Add_VectorVector", 4400, 520, {"B": "0.000000,0.000000,46.000000"})
    tr_m_add = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "Add_VectorVector", 4400, 660)
    tr_brk_mxy = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "BreakVector", 4600, 620)
    tr_m_mid = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "MakeVector", 4780, 620)
    tr_m_tgt = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "Add_VectorVector", 4600, 740, {"B": "0.000000,0.000000,46.000000"})
    tr_sel_dur = add_call(BP_PATH, tr_g, "/Script/Engine.KismetMathLibrary", "SelectFloat", 4820, 320, {"A": "0.80", "B": "1.15"})
    wire_k2(BP_PATH, tr_g, tr_fwd, "ReturnValue", tr_fwd45, "A")
    wire_k2(BP_PATH, tr_g, tr_brk_tpt, "Z", tr_clrz, "A")
    wire_k2(BP_PATH, tr_g, tr_brk_tpt, "Z", tr_midz_m, "A")
    wire_k2(BP_PATH, tr_g, tr_brk_aloc, "X", tr_clr_all, "X")
    wire_k2(BP_PATH, tr_g, tr_brk_aloc, "Y", tr_clr_all, "Y")
    wire_k2(BP_PATH, tr_g, tr_clrz, "ReturnValue", tr_clr_all, "Z")
    wire_k2(BP_PATH, tr_g, tr_brk_bpt, "X", tr_v_mid, "X")
    wire_k2(BP_PATH, tr_g, tr_brk_bpt, "Y", tr_v_mid, "Y")
    wire_k2(BP_PATH, tr_g, tr_clrz, "ReturnValue", tr_v_mid, "Z")
    wire_k2(BP_PATH, tr_g, tr_bh3, "Location", tr_v_tgt, "A")
    wire_k2(BP_PATH, tr_g, tr_bh2, "ImpactPoint", tr_m_add, "A")
    wire_k2(BP_PATH, tr_g, tr_fwd45, "ReturnValue", tr_m_add, "B")
    wire_k2(BP_PATH, tr_g, tr_m_add, "ReturnValue", tr_brk_mxy, "InVec")
    wire_k2(BP_PATH, tr_g, tr_brk_mxy, "X", tr_m_mid, "X")
    wire_k2(BP_PATH, tr_g, tr_brk_mxy, "Y", tr_m_mid, "Y")
    wire_k2(BP_PATH, tr_g, tr_midz_m, "ReturnValue", tr_m_mid, "Z")
    wire_k2(BP_PATH, tr_g, tr_m_add, "ReturnValue", tr_m_tgt, "A")
    wire_k2(BP_PATH, tr_g, tr_is_vlt, "ReturnValue", tr_sel_dur, "bPickA")

    # Branch on bVault to store ClearLoc/MidLoc/TargetLoc + play Montage cleanly
    tr_s_st = add_var_node(BP_PATH, tr_g, "TraversalStartLoc", True, 4500, 0)
    tr_s_bv = add_var_node(BP_PATH, tr_g, "bTraversalVault", True, 4720, 0)
    tr_s_dur = add_var_node(BP_PATH, tr_g, "TraversalDuration", True, 4940, 0)
    tr_s_el = add_var_node(BP_PATH, tr_g, "TraversalElapsed", True, 5160, 0, {"TraversalElapsed": "0.0"})
    tr_s_ha = add_var_node(BP_PATH, tr_g, "TraversalHitActor", True, 5380, 0)
    tr_br_vm = spawn_key(BP_PATH, tr_g, "NODE K2Node_IfThenElse", 5600, 0)
    tr_s_cl_v = add_var_node(BP_PATH, tr_g, "TraversalClearLoc", True, 5800, -100)
    tr_s_md_v = add_var_node(BP_PATH, tr_g, "TraversalMidLoc", True, 5940, -100)
    tr_s_tg_v = add_var_node(BP_PATH, tr_g, "TraversalTargetLoc", True, 6100, -100)
    tr_g_mv = add_var_node(BP_PATH, tr_g, "AM_Dog_Vault", False, 6100, -240)
    tr_pl_v = add_call(BP_PATH, tr_g, "/Script/Engine.Character", "PlayAnimMontage", 6320, -100, {"InPlayRate": "1.0", "StartSectionName": "Default"})
    tr_s_cl_m = add_var_node(BP_PATH, tr_g, "TraversalClearLoc", True, 5800, 120)
    tr_s_md_m = add_var_node(BP_PATH, tr_g, "TraversalMidLoc", True, 5940, 120)
    tr_s_tg_m = add_var_node(BP_PATH, tr_g, "TraversalTargetLoc", True, 6100, 120)
    tr_g_mm = add_var_node(BP_PATH, tr_g, "AM_Dog_Mantle", False, 6100, 260)
    tr_pl_m = add_call(BP_PATH, tr_g, "/Script/Engine.Character", "PlayAnimMontage", 6320, 120, {"InPlayRate": "1.0", "StartSectionName": "Default"})

    wire_k2(BP_PATH, tr_g, tr_lt_bk, "then", tr_s_st, "execute")
    wire_k2(BP_PATH, tr_g, tr_loc, "ReturnValue", tr_s_st, "TraversalStartLoc")
    wire_k2(BP_PATH, tr_g, tr_s_st, "then", tr_s_bv, "execute")
    wire_k2(BP_PATH, tr_g, tr_is_vlt, "ReturnValue", tr_s_bv, "bTraversalVault")
    wire_k2(BP_PATH, tr_g, tr_s_bv, "then", tr_s_dur, "execute")
    wire_k2(BP_PATH, tr_g, tr_sel_dur, "ReturnValue", tr_s_dur, "TraversalDuration")
    wire_k2(BP_PATH, tr_g, tr_s_dur, "then", tr_s_el, "execute")
    wire_k2(BP_PATH, tr_g, tr_s_el, "then", tr_s_ha, "execute")
    wire_k2(BP_PATH, tr_g, tr_bh1, "HitActor", tr_s_ha, "TraversalHitActor")
    wire_k2(BP_PATH, tr_g, tr_s_ha, "then", tr_br_vm, "execute")
    wire_k2(BP_PATH, tr_g, tr_s_bv, "Output_Get", tr_br_vm, "Condition")

    wire_k2(BP_PATH, tr_g, tr_br_vm, "then", tr_s_cl_v, "execute")
    wire_k2(BP_PATH, tr_g, tr_clr_all, "ReturnValue", tr_s_cl_v, "TraversalClearLoc")
    wire_k2(BP_PATH, tr_g, tr_s_cl_v, "then", tr_s_md_v, "execute")
    wire_k2(BP_PATH, tr_g, tr_v_mid, "ReturnValue", tr_s_md_v, "TraversalMidLoc")
    wire_k2(BP_PATH, tr_g, tr_s_md_v, "then", tr_s_tg_v, "execute")
    wire_k2(BP_PATH, tr_g, tr_v_tgt, "ReturnValue", tr_s_tg_v, "TraversalTargetLoc")
    wire_k2(BP_PATH, tr_g, tr_s_tg_v, "then", tr_pl_v, "execute")
    wire_k2(BP_PATH, tr_g, tr_g_mv, "AM_Dog_Vault", tr_pl_v, "AnimMontage")

    wire_k2(BP_PATH, tr_g, tr_br_vm, "else", tr_s_cl_m, "execute")
    wire_k2(BP_PATH, tr_g, tr_clr_all, "ReturnValue", tr_s_cl_m, "TraversalClearLoc")
    wire_k2(BP_PATH, tr_g, tr_s_cl_m, "then", tr_s_md_m, "execute")
    wire_k2(BP_PATH, tr_g, tr_m_mid, "ReturnValue", tr_s_md_m, "TraversalMidLoc")
    wire_k2(BP_PATH, tr_g, tr_s_md_m, "then", tr_s_tg_m, "execute")
    wire_k2(BP_PATH, tr_g, tr_m_tgt, "ReturnValue", tr_s_tg_m, "TraversalTargetLoc")
    wire_k2(BP_PATH, tr_g, tr_s_tg_m, "then", tr_pl_m, "execute")
    wire_k2(BP_PATH, tr_g, tr_g_mm, "AM_Dog_Mantle", tr_pl_m, "AnimMontage")

    # Set MotionWarping targets, ignore obstacle, MOVE_None + StopMovementImmediately, bDoingTraversal = True, return True!
    tr_g_mw = add_var_node(BP_PATH, tr_g, "MotionWarping", False, 6500, 180)
    tr_g_cl = add_var_node(BP_PATH, tr_g, "TraversalClearLoc", False, 6500, 260)
    tr_g_tg = add_var_node(BP_PATH, tr_g, "TraversalTargetLoc", False, 6500, 340)
    tr_w_fl = add_call(BP_PATH, tr_g, "/Script/MotionWarping.MotionWarpingComponent", "AddOrUpdateWarpTargetFromLocationAndRotation", 6600, 0, {"WarpTargetName": "FrontLedge"})
    tr_w_bf = add_call(BP_PATH, tr_g, "/Script/MotionWarping.MotionWarpingComponent", "AddOrUpdateWarpTargetFromLocationAndRotation", 6900, 0, {"WarpTargetName": "BackFloor"})
    tr_g_cap = add_var_node(BP_PATH, tr_g, "CapsuleComponent", False, 7140, 180)
    tr_ign = add_call(BP_PATH, tr_g, "/Script/Engine.PrimitiveComponent", "IgnoreActorWhenMoving", 7200, 0, {"bShouldIgnore": "true"})
    tr_set_mn = add_call(BP_PATH, tr_g, "/Script/Engine.CharacterMovementComponent", "SetMovementMode", 7480, 0, {"NewMovementMode": "MOVE_None", "NewCustomMode": "0"})
    tr_stop_m = add_call(BP_PATH, tr_g, "/Script/Engine.MovementComponent", "StopMovementImmediately", 7740, 0)
    tr_s_dt = add_var_node(BP_PATH, tr_g, "bDoingTraversal", True, 7980, 0, {"bDoingTraversal": "true"})
    tr_ret_t = spawn_key(BP_PATH, tr_g, "NODE K2Node_FunctionResult", 8200, 0)
    B.set_node_pin_value(BP_PATH, tr_g, tr_ret_t, "bStarted", "true")

    for pln in (tr_pl_v, tr_pl_m):
        wire_k2(BP_PATH, tr_g, pln, "then", tr_w_fl, "execute")
    wire_k2(BP_PATH, tr_g, tr_g_mw, "MotionWarping", tr_w_fl, "self")
    wire_k2(BP_PATH, tr_g, tr_g_cl, "TraversalClearLoc", tr_w_fl, "TargetLocation")
    wire_k2(BP_PATH, tr_g, tr_arot, "ReturnValue", tr_w_fl, "TargetRotation")
    wire_k2(BP_PATH, tr_g, tr_w_fl, "then", tr_w_bf, "execute")
    wire_k2(BP_PATH, tr_g, tr_g_mw, "MotionWarping", tr_w_bf, "self")
    wire_k2(BP_PATH, tr_g, tr_g_tg, "TraversalTargetLoc", tr_w_bf, "TargetLocation")
    wire_k2(BP_PATH, tr_g, tr_arot, "ReturnValue", tr_w_bf, "TargetRotation")
    wire_k2(BP_PATH, tr_g, tr_w_bf, "then", tr_ign, "execute")
    wire_k2(BP_PATH, tr_g, tr_g_cap, "CapsuleComponent", tr_ign, "self")
    wire_k2(BP_PATH, tr_g, tr_bh1, "HitActor", tr_ign, "Actor")
    wire_k2(BP_PATH, tr_g, tr_ign, "then", tr_set_mn, "execute")
    wire_k2(BP_PATH, tr_g, tr_cmc, "CharacterMovement", tr_set_mn, "self")
    wire_k2(BP_PATH, tr_g, tr_set_mn, "then", tr_stop_m, "execute")
    wire_k2(BP_PATH, tr_g, tr_cmc, "CharacterMovement", tr_stop_m, "self")
    wire_k2(BP_PATH, tr_g, tr_stop_m, "then", tr_s_dt, "execute")
    wire_k2(BP_PATH, tr_g, tr_s_dt, "then", tr_ret_t, "execute")

# Sync Mouse Look + HeadAimPitch + OverlayIndex + AimHeadRot + AimHeadAlpha + TurnInPlace + Traversal Arc + Camera-Relative WASD every Tick!
eg_tick = next((str(n.node_id) for n in B.get_nodes_in_graph(BP_PATH, "EventGraph", 0, "", False) if "ReceiveTick" in str(n.node_type) or "Tick" in str(n.node_title)), None)
if eg_tick:
    # 1. Native InputAxisKeyEvent("Mouse X" / "Mouse Y") look (fires once per input tick, eliminating GetInputMouseDelta 2x polling!)
    ev_mx = spawn_key(BP_PATH, "EventGraph", "SPAWN K2Node_InputAxisKeyEvent|Mouse X", -900, 120)
    ev_my = spawn_key(BP_PATH, "EventGraph", "SPAWN K2Node_InputAxisKeyEvent|Mouse Y", -900, 300)
    for _ev_m in (ev_mx, ev_my):
        try:
            _nd_m = GL.find_graph_node(bp, "EventGraph", _ev_m)
            if _nd_m:
                _nd_m.set_editor_property("consume_input", False)
        except Exception:
            pass
    m_acy = add_call(BP_PATH, "EventGraph", "/Script/Engine.Pawn", "AddControllerYawInput", -580, 120)
    m_neg = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Multiply_DoubleDouble", -680, 340, {"B": "-1.0"})
    m_acp = add_call(BP_PATH, "EventGraph", "/Script/Engine.Pawn", "AddControllerPitchInput", -440, 300)
    wire_k2(BP_PATH, "EventGraph", ev_mx, "then", m_acy, "execute")
    wire_k2(BP_PATH, "EventGraph", ev_mx, "AxisValue", m_acy, "Val")
    wire_k2(BP_PATH, "EventGraph", ev_my, "then", m_acp, "execute")
    wire_k2(BP_PATH, "EventGraph", ev_my, "AxisValue", m_neg, "A")
    wire_k2(BP_PATH, "EventGraph", m_neg, "ReturnValue", m_acp, "Val")

    # 2. Update HeadAimPitch ([-35, +35]) and HeadAimYaw ([-45, +45]) from NormalizedDeltaRotator(ControlRotation, ActorRotation)
    # Preserve test override when bAimActive && Abs(ControlDelta) <= 0.5
    t_crot = add_call(BP_PATH, "EventGraph", "/Script/Engine.Pawn", "GetControlRotation", 80, 240)
    t_arot = add_call(BP_PATH, "EventGraph", "/Script/Engine.Actor", "K2_GetActorRotation", 80, 320)
    t_ndrot = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "NormalizedDeltaRotator", 260, 280)
    t_brk_dr = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BreakRotator", 440, 280)
    t_clp_hp = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "FClamp", 600, 280, {"Min": "-35.0", "Max": "35.0"})
    t_abs_hp = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Abs", 600, 360)
    t_gt_hp = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 760, 360, {"B": "0.5"})
    t_aa_b0 = add_var_node(BP_PATH, "EventGraph", "bAimActive", False, 600, 440)
    t_not_aa = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Not_PreBool", 760, 440)
    t_or_hp = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanOR", 920, 400)
    t_cur_hp = add_var_node(BP_PATH, "EventGraph", "HeadAimPitch", False, 920, 500)
    t_sel_hp = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "SelectFloat", 1080, 320)
    t_set_hp = add_var_node(BP_PATH, "EventGraph", "HeadAimPitch", True, 180, 0)
    t_clp_hy = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "FClamp", 600, 560, {"Min": "-45.0", "Max": "45.0"})
    t_abs_hy = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Abs", 600, 640)
    t_gt_hy = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 760, 640, {"B": "0.5"})
    t_or_hy = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanOR", 920, 640)
    t_cur_hy = add_var_node(BP_PATH, "EventGraph", "HeadAimYaw", False, 920, 720)
    t_sel_hy = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "SelectFloat", 1080, 580)
    t_set_hy = add_var_node(BP_PATH, "EventGraph", "HeadAimYaw", True, 320, 0)
    wire_k2(BP_PATH, "EventGraph", eg_tick, "then", t_set_hp, "execute")
    wire_k2(BP_PATH, "EventGraph", t_crot, "ReturnValue", t_ndrot, "A")
    wire_k2(BP_PATH, "EventGraph", t_arot, "ReturnValue", t_ndrot, "B")
    wire_k2(BP_PATH, "EventGraph", t_ndrot, "ReturnValue", t_brk_dr, "InRot")
    wire_k2(BP_PATH, "EventGraph", t_brk_dr, "Pitch", t_clp_hp, "Value")
    wire_k2(BP_PATH, "EventGraph", t_clp_hp, "ReturnValue", t_abs_hp, "A")
    wire_k2(BP_PATH, "EventGraph", t_abs_hp, "ReturnValue", t_gt_hp, "A")
    wire_k2(BP_PATH, "EventGraph", t_aa_b0, "bAimActive", t_not_aa, "A")
    wire_k2(BP_PATH, "EventGraph", t_gt_hp, "ReturnValue", t_or_hp, "A")
    wire_k2(BP_PATH, "EventGraph", t_not_aa, "ReturnValue", t_or_hp, "B")
    wire_k2(BP_PATH, "EventGraph", t_clp_hp, "ReturnValue", t_sel_hp, "A")
    wire_k2(BP_PATH, "EventGraph", t_cur_hp, "HeadAimPitch", t_sel_hp, "B")
    wire_k2(BP_PATH, "EventGraph", t_or_hp, "ReturnValue", t_sel_hp, "bPickA")
    wire_k2(BP_PATH, "EventGraph", t_sel_hp, "ReturnValue", t_set_hp, "HeadAimPitch")
    wire_k2(BP_PATH, "EventGraph", t_brk_dr, "Yaw", t_clp_hy, "Value")
    wire_k2(BP_PATH, "EventGraph", t_clp_hy, "ReturnValue", t_abs_hy, "A")
    wire_k2(BP_PATH, "EventGraph", t_abs_hy, "ReturnValue", t_gt_hy, "A")
    wire_k2(BP_PATH, "EventGraph", t_gt_hy, "ReturnValue", t_or_hy, "A")
    wire_k2(BP_PATH, "EventGraph", t_not_aa, "ReturnValue", t_or_hy, "B")
    wire_k2(BP_PATH, "EventGraph", t_clp_hy, "ReturnValue", t_sel_hy, "A")
    wire_k2(BP_PATH, "EventGraph", t_cur_hy, "HeadAimYaw", t_sel_hy, "B")
    wire_k2(BP_PATH, "EventGraph", t_or_hy, "ReturnValue", t_sel_hy, "bPickA")
    wire_k2(BP_PATH, "EventGraph", t_set_hp, "then", t_set_hy, "execute")
    wire_k2(BP_PATH, "EventGraph", t_sel_hy, "ReturnValue", t_set_hy, "HeadAimYaw")

    # 3. Sync OverlayIndex, scaled AimHeadRot, AimHeadAlpha (active outside traversal whenever aiming/looking!), and bDoingTraversal to AnimInstance
    aim_scale = str(round(1.0 / max(1, len(AIM_BONES)), 6))
    t_m = add_var_node(BP_PATH, "EventGraph", "Mesh", False, 340, 140)
    t_ai = add_call(BP_PATH, "EventGraph", "/Script/Engine.SkeletalMeshComponent", "GetAnimInstance", 520, 140)
    t_cst = spawn_key(BP_PATH, "EventGraph", f"SPAWN K2Node_DynamicCast|Cast To {ABP_NAME}", 440, 0)
    t_oi = add_var_node(BP_PATH, "EventGraph", "OverlayIndex", False, 660, 180)
    t_set_oi = add_var_node(BP_PATH, "EventGraph", "OverlayIndex", True, 760, 0, class_path=f"{ABP_PATH}.{ABP_NAME}_C")
    t_mul_ay = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Multiply_DoubleDouble", 980, 200, {"B": aim_scale})
    t_mul_ap = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Multiply_DoubleDouble", 980, 280, {"B": aim_scale})
    t_mk_r = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "MakeRotator", 1140, 220, {"Roll": "0.0"})
    t_set_ar = add_var_node(BP_PATH, "EventGraph", "AimHeadRot", True, 1040, 0, class_path=f"{ABP_PATH}.{ABP_NAME}_C")
    t_set_aa = add_var_node(BP_PATH, "EventGraph", "AimHeadAlpha", True, 1340, 0, class_path=f"{ABP_PATH}.{ABP_NAME}_C")
    wire_k2(BP_PATH, "EventGraph", t_set_hy, "then", t_cst, "execute")
    wire_k2(BP_PATH, "EventGraph", t_m, "Mesh", t_ai, "self")
    wire_k2(BP_PATH, "EventGraph", t_ai, "ReturnValue", t_cst, "Object")
    B.refresh_node(BP_PATH, "EventGraph", t_cst, False)
    as_pin = next((p.split(":")[0] for p in GL.describe_pins(GL.find_graph_node(bp, "EventGraph", t_cst)) if p.startswith("As")), f"As{ABP_NAME}")
    wire_k2(BP_PATH, "EventGraph", t_cst, "then", t_set_oi, "execute")
    wire_k2(BP_PATH, "EventGraph", t_cst, as_pin, t_set_oi, "self")
    wire_k2(BP_PATH, "EventGraph", t_oi, "OverlayIndex", t_set_oi, "OverlayIndex")
    wire_k2(BP_PATH, "EventGraph", t_set_oi, "then", t_set_ar, "execute")
    wire_k2(BP_PATH, "EventGraph", t_cst, as_pin, t_set_ar, "self")
    wire_k2(BP_PATH, "EventGraph", t_set_hy, "Output_Get", t_mul_ay, "A")
    wire_k2(BP_PATH, "EventGraph", t_set_hp, "Output_Get", t_mul_ap, "A")
    wire_k2(BP_PATH, "EventGraph", t_mul_ap, "ReturnValue", t_mk_r, "Pitch")
    wire_k2(BP_PATH, "EventGraph", t_mul_ay, "ReturnValue", t_mk_r, "Yaw")
    wire_k2(BP_PATH, "EventGraph", t_mk_r, "ReturnValue", t_set_ar, "AimHeadRot")
    wire_k2(BP_PATH, "EventGraph", t_set_ar, "then", t_set_aa, "execute")
    wire_k2(BP_PATH, "EventGraph", t_cst, as_pin, t_set_aa, "self")
    if IS_AQUATIC:
        B.set_node_pin_value(BP_PATH, "EventGraph", t_set_aa, "AimHeadAlpha", "1.0")
    else:
        t_g_dtv_aa = add_var_node(BP_PATH, "EventGraph", "bDoingTraversal", False, 1140, 340)
        t_not_dtv_aa = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Not_PreBool", 1220, 340)
        t_sel_a = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "SelectFloat", 1300, 200, {"A": "1.0", "B": "0.0"})
        wire_k2(BP_PATH, "EventGraph", t_g_dtv_aa, "bDoingTraversal", t_not_dtv_aa, "A")
        wire_k2(BP_PATH, "EventGraph", t_not_dtv_aa, "ReturnValue", t_sel_a, "bPickA")
        wire_k2(BP_PATH, "EventGraph", t_sel_a, "ReturnValue", t_set_aa, "AimHeadAlpha")
    t_tail = t_set_aa

    if not IS_AQUATIC:
        t_g_dtv = add_var_node(BP_PATH, "EventGraph", "bDoingTraversal", False, 1520, 180)
        t_set_abp_dt = add_var_node(BP_PATH, "EventGraph", "bDoingTraversal", True, 1620, 0, class_path=f"{ABP_PATH}.{ABP_NAME}_C")
        wire_k2(BP_PATH, "EventGraph", t_tail, "then", t_set_abp_dt, "execute")
        wire_k2(BP_PATH, "EventGraph", t_cst, as_pin, t_set_abp_dt, "self")
        wire_k2(BP_PATH, "EventGraph", t_g_dtv, "bDoingTraversal", t_set_abp_dt, "bDoingTraversal")
        t_tail = t_set_abp_dt

        # 4. Dog 3-phase non-clipping traversal clearance arc when bDoingTraversal is True:
        # [0.00..0.35]: StartLoc -> ClearLoc (vertical climb in front of obstacle);
        # [0.35..0.70]: ClearLoc -> MidLoc (horizontal clearance over obstacle top);
        # [0.70..1.00]: MidLoc -> TargetLoc (clean descent past obstacle / onto ledge top).
        t_br_tr = spawn_key(BP_PATH, "EventGraph", "NODE K2Node_IfThenElse", 1880, 0)
        t_g_el = add_var_node(BP_PATH, "EventGraph", "TraversalElapsed", False, 1880, 180)
        t_add_el = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Add_DoubleDouble", 2060, 180)
        t_s_el2 = add_var_node(BP_PATH, "EventGraph", "TraversalElapsed", True, 2120, -140)
        t_g_dur = add_var_node(BP_PATH, "EventGraph", "TraversalDuration", False, 2060, 260)
        t_div_u = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Divide_DoubleDouble", 2240, 200)
        t_clp_u = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "FClamp", 2400, 200, {"Min": "0.0", "Max": "1.0"})
        t_lt_p1 = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Less_DoubleDouble", 2560, 260, {"B": "0.35"})
        t_lt_p2 = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Less_DoubleDouble", 2560, 320, {"B": "0.70"})
        t_div_p1 = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Divide_DoubleDouble", 2560, 380, {"B": "0.35"})
        t_sub_p2 = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 2560, 440, {"B": "0.35"})
        t_div_p2 = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Divide_DoubleDouble", 2720, 440, {"B": "0.35"})
        t_sub_p3 = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Subtract_DoubleDouble", 2560, 500, {"B": "0.70"})
        t_div_p3 = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Divide_DoubleDouble", 2720, 500, {"B": "0.30"})
        t_g_st = add_var_node(BP_PATH, "EventGraph", "TraversalStartLoc", False, 2720, 560)
        t_g_cl = add_var_node(BP_PATH, "EventGraph", "TraversalClearLoc", False, 2720, 620)
        t_g_md = add_var_node(BP_PATH, "EventGraph", "TraversalMidLoc", False, 2720, 680)
        t_g_tg = add_var_node(BP_PATH, "EventGraph", "TraversalTargetLoc", False, 2720, 740)
        t_lerp1 = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "VLerp", 2920, 460)
        t_lerp2 = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "VLerp", 2920, 580)
        t_lerp3 = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "VLerp", 2920, 700)
        t_br_ph1 = spawn_key(BP_PATH, "EventGraph", "NODE K2Node_IfThenElse", 2740, -140)
        t_br_ph2 = spawn_key(BP_PATH, "EventGraph", "NODE K2Node_IfThenElse", 2900, -40)
        t_set_l1 = add_call(BP_PATH, "EventGraph", "/Script/Engine.Actor", "K2_SetActorLocation", 3100, -200, {"bSweep": "false", "bTeleport": "true"})
        t_set_l2 = add_call(BP_PATH, "EventGraph", "/Script/Engine.Actor", "K2_SetActorLocation", 3100, -80, {"bSweep": "false", "bTeleport": "true"})
        t_set_l3 = add_call(BP_PATH, "EventGraph", "/Script/Engine.Actor", "K2_SetActorLocation", 3100, 40, {"bSweep": "false", "bTeleport": "true"})
        t_ge1 = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "GreaterEqual_DoubleDouble", 3260, 140, {"B": "1.0"})
        t_br_end = spawn_key(BP_PATH, "EventGraph", "NODE K2Node_IfThenElse", 3420, -140)
        t_clr_dt = add_var_node(BP_PATH, "EventGraph", "bDoingTraversal", True, 3640, -140, {"bDoingTraversal": "false"})
        t_g_cmc_tr = add_var_node(BP_PATH, "EventGraph", "CharacterMovement", False, 3640, 40)
        t_set_wk = add_call(BP_PATH, "EventGraph", "/Script/Engine.CharacterMovementComponent", "SetMovementMode", 3880, -140, {"NewMovementMode": "MOVE_Walking", "NewCustomMode": "0"})
        t_g_cap_tr = add_var_node(BP_PATH, "EventGraph", "CapsuleComponent", False, 3880, 40)
        t_g_ha_tr = add_var_node(BP_PATH, "EventGraph", "TraversalHitActor", False, 3880, 120)
        t_unign = add_call(BP_PATH, "EventGraph", "/Script/Engine.PrimitiveComponent", "IgnoreActorWhenMoving", 4120, -140, {"bShouldIgnore": "false"})
        t_g_mw_tr = add_var_node(BP_PATH, "EventGraph", "MotionWarping", False, 4120, 40)
        t_rm_fl = add_call(BP_PATH, "EventGraph", "/Script/MotionWarping.MotionWarpingComponent", "RemoveWarpTarget", 4360, -140, {"WarpTargetName": "FrontLedge"})
        t_rm_bf = add_call(BP_PATH, "EventGraph", "/Script/MotionWarping.MotionWarpingComponent", "RemoveWarpTarget", 4600, -140, {"WarpTargetName": "BackFloor"})

        wire_k2(BP_PATH, "EventGraph", t_tail, "then", t_br_tr, "execute")
        wire_k2(BP_PATH, "EventGraph", t_cst, "CastFailed", t_br_tr, "execute")
        wire_k2(BP_PATH, "EventGraph", t_g_dtv, "bDoingTraversal", t_br_tr, "Condition")
        wire_k2(BP_PATH, "EventGraph", t_g_el, "TraversalElapsed", t_add_el, "A")
        wire_k2(BP_PATH, "EventGraph", eg_tick, "DeltaSeconds", t_add_el, "B")
        wire_k2(BP_PATH, "EventGraph", t_br_tr, "then", t_s_el2, "execute")
        wire_k2(BP_PATH, "EventGraph", t_add_el, "ReturnValue", t_s_el2, "TraversalElapsed")
        wire_k2(BP_PATH, "EventGraph", t_s_el2, "Output_Get", t_div_u, "A")
        wire_k2(BP_PATH, "EventGraph", t_g_dur, "TraversalDuration", t_div_u, "B")
        wire_k2(BP_PATH, "EventGraph", t_div_u, "ReturnValue", t_clp_u, "Value")
        wire_k2(BP_PATH, "EventGraph", t_clp_u, "ReturnValue", t_lt_p1, "A")
        wire_k2(BP_PATH, "EventGraph", t_clp_u, "ReturnValue", t_lt_p2, "A")
        wire_k2(BP_PATH, "EventGraph", t_clp_u, "ReturnValue", t_div_p1, "A")
        wire_k2(BP_PATH, "EventGraph", t_clp_u, "ReturnValue", t_sub_p2, "A")
        wire_k2(BP_PATH, "EventGraph", t_sub_p2, "ReturnValue", t_div_p2, "A")
        wire_k2(BP_PATH, "EventGraph", t_clp_u, "ReturnValue", t_sub_p3, "A")
        wire_k2(BP_PATH, "EventGraph", t_sub_p3, "ReturnValue", t_div_p3, "A")
        wire_k2(BP_PATH, "EventGraph", t_g_st, "TraversalStartLoc", t_lerp1, "A")
        wire_k2(BP_PATH, "EventGraph", t_g_cl, "TraversalClearLoc", t_lerp1, "B")
        wire_k2(BP_PATH, "EventGraph", t_div_p1, "ReturnValue", t_lerp1, "Alpha")
        wire_k2(BP_PATH, "EventGraph", t_g_cl, "TraversalClearLoc", t_lerp2, "A")
        wire_k2(BP_PATH, "EventGraph", t_g_md, "TraversalMidLoc", t_lerp2, "B")
        wire_k2(BP_PATH, "EventGraph", t_div_p2, "ReturnValue", t_lerp2, "Alpha")
        wire_k2(BP_PATH, "EventGraph", t_g_md, "TraversalMidLoc", t_lerp3, "A")
        wire_k2(BP_PATH, "EventGraph", t_g_tg, "TraversalTargetLoc", t_lerp3, "B")
        wire_k2(BP_PATH, "EventGraph", t_div_p3, "ReturnValue", t_lerp3, "Alpha")
        wire_k2(BP_PATH, "EventGraph", t_s_el2, "then", t_br_ph1, "execute")
        wire_k2(BP_PATH, "EventGraph", t_lt_p1, "ReturnValue", t_br_ph1, "Condition")
        wire_k2(BP_PATH, "EventGraph", t_br_ph1, "then", t_set_l1, "execute")
        wire_k2(BP_PATH, "EventGraph", t_lerp1, "ReturnValue", t_set_l1, "NewLocation")
        wire_k2(BP_PATH, "EventGraph", t_br_ph1, "else", t_br_ph2, "execute")
        wire_k2(BP_PATH, "EventGraph", t_lt_p2, "ReturnValue", t_br_ph2, "Condition")
        wire_k2(BP_PATH, "EventGraph", t_br_ph2, "then", t_set_l2, "execute")
        wire_k2(BP_PATH, "EventGraph", t_lerp2, "ReturnValue", t_set_l2, "NewLocation")
        wire_k2(BP_PATH, "EventGraph", t_br_ph2, "else", t_set_l3, "execute")
        wire_k2(BP_PATH, "EventGraph", t_lerp3, "ReturnValue", t_set_l3, "NewLocation")
        wire_k2(BP_PATH, "EventGraph", t_clp_u, "ReturnValue", t_ge1, "A")
        wire_k2(BP_PATH, "EventGraph", t_set_l1, "then", t_br_end, "execute")
        wire_k2(BP_PATH, "EventGraph", t_set_l2, "then", t_br_end, "execute")
        wire_k2(BP_PATH, "EventGraph", t_set_l3, "then", t_br_end, "execute")
        wire_k2(BP_PATH, "EventGraph", t_ge1, "ReturnValue", t_br_end, "Condition")
        wire_k2(BP_PATH, "EventGraph", t_br_end, "then", t_clr_dt, "execute")
        wire_k2(BP_PATH, "EventGraph", t_clr_dt, "then", t_set_wk, "execute")
        wire_k2(BP_PATH, "EventGraph", t_g_cmc_tr, "CharacterMovement", t_set_wk, "self")
        wire_k2(BP_PATH, "EventGraph", t_set_wk, "then", t_unign, "execute")
        wire_k2(BP_PATH, "EventGraph", t_g_cap_tr, "CapsuleComponent", t_unign, "self")
        wire_k2(BP_PATH, "EventGraph", t_g_ha_tr, "TraversalHitActor", t_unign, "Actor")
        wire_k2(BP_PATH, "EventGraph", t_unign, "then", t_rm_fl, "execute")
        wire_k2(BP_PATH, "EventGraph", t_g_mw_tr, "MotionWarping", t_rm_fl, "self")
        wire_k2(BP_PATH, "EventGraph", t_rm_fl, "then", t_rm_bf, "execute")
        wire_k2(BP_PATH, "EventGraph", t_g_mw_tr, "MotionWarping", t_rm_bf, "self")

        # 5. Dog TurnInPlace actor rotation hysteresis (else branch of bDoingTraversal: >=0.60s dwell, |DeltaYaw| > 45 start, < 4 stop)
        t_vel_t = add_call(BP_PATH, "EventGraph", "/Script/Engine.Actor", "GetVelocity", 1880, 420)
        t_s2d_t = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "VSizeXY", 2060, 420)
        t_gt_m5 = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 2220, 360, {"B": "5.0"})
        t_le_stat = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "LessEqual_DoubleDouble", 2220, 420, {"B": "12.0"})
        t_fall_t = add_call(BP_PATH, "EventGraph", "/Script/Engine.NavMovementComponent", "IsFalling", 2060, 500)
        t_nfall_t = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Not_PreBool", 2220, 500)
        t_or_rst_dw = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanOR", 2380, 360)
        t_g_dw = add_var_node(BP_PATH, "EventGraph", "IdleDwellTimer", False, 2060, 280)
        t_add_dw = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Add_DoubleDouble", 2220, 280)
        t_sel_dw = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "SelectFloat", 2380, 280, {"A": "0.0"})
        t_s_dw = add_var_node(BP_PATH, "EventGraph", "IdleDwellTimer", True, 2320, 140)
        t_ge_dw60 = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "GreaterEqual_DoubleDouble", 2540, 360, {"B": "0.60"})
        t_stat_raw = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", 2380, 460)
        t_stat_ok = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", 2540, 460)
        t_abs_dy = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Abs", 2060, 600)
        t_gt45 = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 2220, 600, {"B": "45.0"})
        t_gt4 = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Greater_DoubleDouble", 2220, 680, {"B": "4.0"})
        t_g_tip = add_var_node(BP_PATH, "EventGraph", "bTurningInPlace", False, 2220, 760)
        t_and_tip = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", 2380, 700)
        t_or_tip = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanOR", 2540, 640)
        t_fin_tip = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BooleanAND", 2700, 560)
        t_s_tip = add_var_node(BP_PATH, "EventGraph", "bTurningInPlace", True, 2500, 140)
        t_br_tip = spawn_key(BP_PATH, "EventGraph", "NODE K2Node_IfThenElse", 2740, 140)
        t_brk_cr = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BreakRotator", 2740, 320)
        t_mk_cyaw = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "MakeRotator", 2900, 320, {"Pitch": "0.0", "Roll": "0.0"})
        t_ritp = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "RInterpTo", 3080, 320, {"InterpSpeed": "6.0"})
        t_set_arot = add_call(BP_PATH, "EventGraph", "/Script/Engine.Actor", "K2_SetActorRotation", 3000, 140, {"bTeleportPhysics": "false"})

        wire_k2(BP_PATH, "EventGraph", t_g_cmc_tr, "CharacterMovement", t_fall_t, "self")
        wire_k2(BP_PATH, "EventGraph", t_vel_t, "ReturnValue", t_s2d_t, "A")
        wire_k2(BP_PATH, "EventGraph", t_s2d_t, "ReturnValue", t_gt_m5, "A")
        wire_k2(BP_PATH, "EventGraph", t_s2d_t, "ReturnValue", t_le_stat, "A")
        wire_k2(BP_PATH, "EventGraph", t_fall_t, "ReturnValue", t_nfall_t, "A")
        wire_k2(BP_PATH, "EventGraph", t_gt_m5, "ReturnValue", t_or_rst_dw, "A")
        wire_k2(BP_PATH, "EventGraph", t_fall_t, "ReturnValue", t_or_rst_dw, "B")
        wire_k2(BP_PATH, "EventGraph", t_g_dw, "IdleDwellTimer", t_add_dw, "A")
        wire_k2(BP_PATH, "EventGraph", eg_tick, "DeltaSeconds", t_add_dw, "B")
        wire_k2(BP_PATH, "EventGraph", t_add_dw, "ReturnValue", t_sel_dw, "B")
        wire_k2(BP_PATH, "EventGraph", t_or_rst_dw, "ReturnValue", t_sel_dw, "bPickA")
        wire_k2(BP_PATH, "EventGraph", t_br_tr, "else", t_s_dw, "execute")
        wire_k2(BP_PATH, "EventGraph", t_sel_dw, "ReturnValue", t_s_dw, "IdleDwellTimer")
        wire_k2(BP_PATH, "EventGraph", t_s_dw, "Output_Get", t_ge_dw60, "A")
        wire_k2(BP_PATH, "EventGraph", t_le_stat, "ReturnValue", t_stat_raw, "A")
        wire_k2(BP_PATH, "EventGraph", t_nfall_t, "ReturnValue", t_stat_raw, "B")
        wire_k2(BP_PATH, "EventGraph", t_stat_raw, "ReturnValue", t_stat_ok, "A")
        wire_k2(BP_PATH, "EventGraph", t_ge_dw60, "ReturnValue", t_stat_ok, "B")
        wire_k2(BP_PATH, "EventGraph", t_brk_dr, "Yaw", t_abs_dy, "A")
        wire_k2(BP_PATH, "EventGraph", t_abs_dy, "ReturnValue", t_gt45, "A")
        wire_k2(BP_PATH, "EventGraph", t_abs_dy, "ReturnValue", t_gt4, "A")
        wire_k2(BP_PATH, "EventGraph", t_g_tip, "bTurningInPlace", t_and_tip, "A")
        wire_k2(BP_PATH, "EventGraph", t_gt4, "ReturnValue", t_and_tip, "B")
        wire_k2(BP_PATH, "EventGraph", t_gt45, "ReturnValue", t_or_tip, "A")
        wire_k2(BP_PATH, "EventGraph", t_and_tip, "ReturnValue", t_or_tip, "B")
        wire_k2(BP_PATH, "EventGraph", t_stat_ok, "ReturnValue", t_fin_tip, "A")
        wire_k2(BP_PATH, "EventGraph", t_or_tip, "ReturnValue", t_fin_tip, "B")
        wire_k2(BP_PATH, "EventGraph", t_s_dw, "then", t_s_tip, "execute")
        wire_k2(BP_PATH, "EventGraph", t_fin_tip, "ReturnValue", t_s_tip, "bTurningInPlace")
        wire_k2(BP_PATH, "EventGraph", t_s_tip, "then", t_br_tip, "execute")
        wire_k2(BP_PATH, "EventGraph", t_s_tip, "Output_Get", t_br_tip, "Condition")
        wire_k2(BP_PATH, "EventGraph", t_crot, "ReturnValue", t_brk_cr, "InRot")
        wire_k2(BP_PATH, "EventGraph", t_brk_cr, "Yaw", t_mk_cyaw, "Yaw")
        wire_k2(BP_PATH, "EventGraph", t_arot, "ReturnValue", t_ritp, "Current")
        wire_k2(BP_PATH, "EventGraph", t_mk_cyaw, "ReturnValue", t_ritp, "Target")
        wire_k2(BP_PATH, "EventGraph", eg_tick, "DeltaSeconds", t_ritp, "DeltaTime")
        wire_k2(BP_PATH, "EventGraph", t_br_tip, "then", t_set_arot, "execute")
        wire_k2(BP_PATH, "EventGraph", t_ritp, "ReturnValue", t_set_arot, "NewRotation")

        # Continue movement input after TurnInPlace (both branches of t_br_tip)
        t_tail_pins = ((t_set_arot, "then"), (t_br_tip, "else"))
    else:
        t_tail_pins = ((t_tail, "then"), (t_cst, "CastFailed"))

    # 6. Camera-Relative WASD movement in ReceiveTick (ControlRotation yaw-only Forward/Right vectors!)
    m_crot = add_call(BP_PATH, "EventGraph", "/Script/Engine.Pawn", "GetControlRotation", 1300, 900)
    m_brk_c = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BreakRotator", 1480, 900)
    m_yaw_c = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "MakeRotator", 1640, 900, {"Pitch": "0.0", "Roll": "0.0"})
    m_cfwd = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "GetForwardVector", 1820, 860)
    m_crgt = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "GetRightVector", 1820, 960)
    wire_k2(BP_PATH, "EventGraph", m_crot, "ReturnValue", m_brk_c, "InRot")
    wire_k2(BP_PATH, "EventGraph", m_brk_c, "Yaw", m_yaw_c, "Yaw")
    wire_k2(BP_PATH, "EventGraph", m_yaw_c, "ReturnValue", m_cfwd, "InRot")
    wire_k2(BP_PATH, "EventGraph", m_yaw_c, "ReturnValue", m_crgt, "InRot")

    def chain_move_axis(prev_pairs, flag_var, dir_node, scale_val, yoff, fixed_dir=None):
        g_fl = add_var_node(BP_PATH, "EventGraph", flag_var, False, 2000, yoff + 120)
        br = spawn_key(BP_PATH, "EventGraph", "NODE K2Node_IfThenElse", 2160, yoff)
        if fixed_dir:
            parts = [float(v.split("=")[-1]) for v in fixed_dir.strip("()").split(",")]
            mv = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "MakeVector", 2200, yoff + 160, {"X": str(parts[0]), "Y": str(parts[1]), "Z": str(parts[2])})
            mi = add_call(BP_PATH, "EventGraph", "/Script/Engine.Pawn", "AddMovementInput", 2440, yoff, {"ScaleValue": scale_val, "bForce": "true"})
            wire_k2(BP_PATH, "EventGraph", mv, "ReturnValue", mi, "WorldDirection")
        else:
            mi = add_call(BP_PATH, "EventGraph", "/Script/Engine.Pawn", "AddMovementInput", 2440, yoff, {"ScaleValue": scale_val, "bForce": "false"})
            wire_k2(BP_PATH, "EventGraph", dir_node, "ReturnValue", mi, "WorldDirection")
        for pn, pp in prev_pairs:
            wire_k2(BP_PATH, "EventGraph", pn, pp, br, "execute")
        wire_k2(BP_PATH, "EventGraph", g_fl, flag_var, br, "Condition")
        wire_k2(BP_PATH, "EventGraph", br, "then", mi, "execute")
        return ((mi, "then"), (br, "else"))

    m_pairs = chain_move_axis(t_tail_pins, "bMoveFwd", m_cfwd, "1.0", 900)
    m_pairs = chain_move_axis(m_pairs, "bMoveBack", m_cfwd, "-1.0", 1140)
    m_pairs = chain_move_axis(m_pairs, "bMoveRight", m_crgt, "1.0", 1380)
    m_pairs = chain_move_axis(m_pairs, "bMoveLeft", m_crgt, "-1.0", 1620)
    if IS_AQUATIC:
        m_pairs = chain_move_axis(m_pairs, "bMoveUp", None, "1.0", 1860, fixed_dir="(X=0.0,Y=0.0,Z=1.0)")
        m_pairs = chain_move_axis(m_pairs, "bMoveDown", None, "1.0", 2100, fixed_dir="(X=0.0,Y=0.0,Z=-1.0)")

# Movement input bindings (strictly conflict-free!)
k_brk_l = add_k("LeftBracket", -400, 520)
k_brk_r = add_k("RightBracket", -400, 660)
c_prev = add_call(BP_PATH, "EventGraph", "", "CycleOverlay", -120, 520, {"Delta": "-1"})
c_next = add_call(BP_PATH, "EventGraph", "", "CycleOverlay", -120, 660, {"Delta": "1"})
wire_k2(BP_PATH, "EventGraph", k_brk_l, "Pressed", c_prev, "execute")
wire_k2(BP_PATH, "EventGraph", k_brk_r, "Pressed", c_next, "execute")

# RMB Aim toggle
k_rmb = add_k("RightMouseButton", -400, 780)
s_rmb_on = add_var_node(BP_PATH, "EventGraph", "bAimActive", True, -120, 760, {"bAimActive": "true"})
s_rmb_off = add_var_node(BP_PATH, "EventGraph", "bAimActive", True, 120, 760, {"bAimActive": "false"})
wire_k2(BP_PATH, "EventGraph", k_rmb, "Pressed", s_rmb_on, "execute")
wire_k2(BP_PATH, "EventGraph", k_rmb, "Released", s_rmb_off, "execute")

# WASD continuous held-key flags
for key_name, flag_var, yoff in [
    ("W", "bMoveFwd", 900),
    ("S", "bMoveBack", 1040),
    ("D", "bMoveRight", 1180),
    ("A", "bMoveLeft", 1320),
]:
    ek = add_k(key_name, -400, yoff)
    s_on = add_var_node(BP_PATH, "EventGraph", flag_var, True, -120, yoff, {flag_var: "true"})
    s_off = add_var_node(BP_PATH, "EventGraph", flag_var, True, 120, yoff, {flag_var: "false"})
    wire_k2(BP_PATH, "EventGraph", ek, "Pressed", s_on, "execute")
    wire_k2(BP_PATH, "EventGraph", ek, "Released", s_off, "execute")

# SpaceBar: TryTraversalAction() -> fallback Jump() (Dog) or Ascend +Z (Fish, continuous held flag!)
k_sp = add_k("SpaceBar", -400, 1480)
if IS_AQUATIC:
    s_u_on = add_var_node(BP_PATH, "EventGraph", "bMoveUp", True, -120, 1480, {"bMoveUp": "true"})
    s_u_off = add_var_node(BP_PATH, "EventGraph", "bMoveUp", True, 120, 1480, {"bMoveUp": "false"})
    wire_k2(BP_PATH, "EventGraph", k_sp, "Pressed", s_u_on, "execute")
    wire_k2(BP_PATH, "EventGraph", k_sp, "Released", s_u_off, "execute")
    k_c = add_k("C", -400, 1620)
    s_d_on = add_var_node(BP_PATH, "EventGraph", "bMoveDown", True, -120, 1620, {"bMoveDown": "true"})
    s_d_off = add_var_node(BP_PATH, "EventGraph", "bMoveDown", True, 120, 1620, {"bMoveDown": "false"})
    wire_k2(BP_PATH, "EventGraph", k_c, "Pressed", s_d_on, "execute")
    wire_k2(BP_PATH, "EventGraph", k_c, "Released", s_d_off, "execute")
else:
    c_tr = add_call(BP_PATH, "EventGraph", "", "TryTraversalAction", -120, 1480)
    br_tr_sp = spawn_key(BP_PATH, "EventGraph", "NODE K2Node_IfThenElse", 140, 1480)
    cj = add_call(BP_PATH, "EventGraph", "/Script/Engine.Character", "Jump", 340, 1520)
    cst = add_call(BP_PATH, "EventGraph", "/Script/Engine.Character", "StopJumping", 120, 1620)
    wire_k2(BP_PATH, "EventGraph", k_sp, "Pressed", c_tr, "execute")
    wire_k2(BP_PATH, "EventGraph", c_tr, "then", br_tr_sp, "execute")
    wire_k2(BP_PATH, "EventGraph", c_tr, "bStarted", br_tr_sp, "Condition")
    wire_k2(BP_PATH, "EventGraph", br_tr_sp, "else", cj, "execute")
    wire_k2(BP_PATH, "EventGraph", k_sp, "Released", cst, "execute")

# Shift: Gallop / Swim Burst speed toggle
k_sh = add_k("LeftShift", -400, 1780)
s_cmc_h = add_var_node(BP_PATH, "EventGraph", "CharacterMovement", False, -160, 1880)
speed_prop = "MaxSwimSpeed" if IS_AQUATIC else "MaxWalkSpeed"
fast_spd = "640.0" if IS_AQUATIC else "540.0"
norm_spd = "360.0" if IS_AQUATIC else "310.0"
s_fast = add_var_node(BP_PATH, "EventGraph", speed_prop, True, 120, 1780, {speed_prop: fast_spd}, class_path="/Script/Engine.CharacterMovementComponent")
s_norm = add_var_node(BP_PATH, "EventGraph", speed_prop, True, 120, 1920, {speed_prop: norm_spd}, class_path="/Script/Engine.CharacterMovementComponent")
wire_k2(BP_PATH, "EventGraph", k_sh, "Pressed", s_fast, "execute")
wire_k2(BP_PATH, "EventGraph", s_cmc_h, "CharacterMovement", s_fast, "self")
wire_k2(BP_PATH, "EventGraph", k_sh, "Released", s_norm, "execute")
wire_k2(BP_PATH, "EventGraph", s_cmc_h, "CharacterMovement", s_norm, "self")
if not IS_AQUATIC:
    k_ctrl = add_k("LeftControl", -400, 2060)
    s_walk_on = add_var_node(BP_PATH, "EventGraph", "MaxWalkSpeed", True, 120, 2060, {"MaxWalkSpeed": "150.0"}, class_path="/Script/Engine.CharacterMovementComponent")
    s_walk_off = add_var_node(BP_PATH, "EventGraph", "MaxWalkSpeed", True, 120, 2200, {"MaxWalkSpeed": "310.0"}, class_path="/Script/Engine.CharacterMovementComponent")
    wire_k2(BP_PATH, "EventGraph", k_ctrl, "Pressed", s_walk_on, "execute")
    wire_k2(BP_PATH, "EventGraph", s_cmc_h, "CharacterMovement", s_walk_on, "self")
    wire_k2(BP_PATH, "EventGraph", k_ctrl, "Released", s_walk_off, "execute")
    wire_k2(BP_PATH, "EventGraph", s_cmc_h, "CharacterMovement", s_walk_off, "self")

# BeginPlay: ensure Fish enters MOVE_Swimming, and snap Dog cleanly onto ground if spawned above CapHH=44
ev_bp = next((str(n.node_id) for n in B.get_nodes_in_graph(BP_PATH, "EventGraph", 0, "", False) if "BeginPlay" in str(n.node_title)), None)
if ev_bp:
    if IS_AQUATIC:
        s_mode = add_call(BP_PATH, "EventGraph", "/Script/Engine.CharacterMovementComponent", "SetMovementMode", 200, -180, {"NewMovementMode": "MOVE_Swimming", "NewCustomMode": "0"})
        wire_k2(BP_PATH, "EventGraph", ev_bp, "then", s_mode, "execute")
        wire_k2(BP_PATH, "EventGraph", s_cmc_h, "CharacterMovement", s_mode, "self")
    else:
        bp_aloc = add_call(BP_PATH, "EventGraph", "/Script/Engine.Actor", "K2_GetActorLocation", 80, -340)
        bp_st = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Add_VectorVector", 280, -380, {"B": "0.000000,0.000000,60.000000"})
        bp_en = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Subtract_VectorVector", 280, -300, {"B": "0.000000,0.000000,150.000000"})
        bp_tr = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetSystemLibrary", "LineTraceSingle", 480, -340, {"TraceChannel": "TraceTypeQuery1", "bTraceComplex": "false", "DrawDebugType": "None", "bIgnoreSelf": "true"})
        bp_bh = add_call(BP_PATH, "EventGraph", "/Script/Engine.GameplayStatics", "BreakHitResult", 680, -240)
        bp_hbrk = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "BreakVector", 860, -240)
        bp_br = spawn_key(BP_PATH, "EventGraph", "NODE K2Node_IfThenElse", 1480, -340)
        bp_hz44 = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "Add_DoubleDouble", 1020, -180, {"B": "46.15"})
        bp_mkl = add_call(BP_PATH, "EventGraph", "/Script/Engine.KismetMathLibrary", "MakeVector", 1220, -180)
        bp_setl = add_call(BP_PATH, "EventGraph", "/Script/Engine.Actor", "K2_SetActorLocation", 1680, -340, {"bSweep": "false", "bTeleport": "true"})
        bp_stop = add_call(BP_PATH, "EventGraph", "/Script/Engine.MovementComponent", "StopMovementImmediately", 1920, -340)
        wire_k2(BP_PATH, "EventGraph", ev_bp, "then", bp_tr, "execute")
        tr_pins_bp = [str(s).split(":")[0] for s in GL.describe_pins(GL.find_graph_node(bp, "EventGraph", bp_tr))]
        if "WorldContextObject" in tr_pins_bp:
            bp_self = spawn_key(BP_PATH, "EventGraph", "NODE K2Node_Self", 300, -440)
            wire_k2(BP_PATH, "EventGraph", bp_self, "self", bp_tr, "WorldContextObject")
        wire_k2(BP_PATH, "EventGraph", bp_aloc, "ReturnValue", bp_st, "A")
        wire_k2(BP_PATH, "EventGraph", bp_aloc, "ReturnValue", bp_en, "A")
        wire_k2(BP_PATH, "EventGraph", bp_st, "ReturnValue", bp_tr, "Start")
        wire_k2(BP_PATH, "EventGraph", bp_en, "ReturnValue", bp_tr, "End")
        wire_k2(BP_PATH, "EventGraph", bp_tr, "OutHit", bp_bh, "Hit")
        wire_k2(BP_PATH, "EventGraph", bp_bh, "Location", bp_hbrk, "InVec")
        wire_k2(BP_PATH, "EventGraph", bp_tr, "then", bp_br, "execute")
        wire_k2(BP_PATH, "EventGraph", bp_tr, "ReturnValue", bp_br, "Condition")
        wire_k2(BP_PATH, "EventGraph", bp_hbrk, "Z", bp_hz44, "A")
        wire_k2(BP_PATH, "EventGraph", bp_hbrk, "X", bp_mkl, "X")
        wire_k2(BP_PATH, "EventGraph", bp_hbrk, "Y", bp_mkl, "Y")
        wire_k2(BP_PATH, "EventGraph", bp_hz44, "ReturnValue", bp_mkl, "Z")
        wire_k2(BP_PATH, "EventGraph", bp_br, "then", bp_setl, "execute")
        wire_k2(BP_PATH, "EventGraph", bp_mkl, "ReturnValue", bp_setl, "NewLocation")
        wire_k2(BP_PATH, "EventGraph", bp_setl, "then", bp_stop, "execute")
        wire_k2(BP_PATH, "EventGraph", s_cmc_h, "CharacterMovement", bp_stop, "self")

bp_rep = json.loads(GL.compile_blueprint_with_report_to_json(BP_PATH))
if not bp_rep.get("ok"):
    raise RuntimeError(f"{BP_NAME} compile failed: {bp_rep}")
EA.save_asset(BP_PATH, only_if_is_dirty=False)

print(json.dumps({
    "ok": True,
    "species": SPECIES,
    "arch": ARCH,
    "target_root": TARGET_ROOT,
    "abp": ABP_PATH,
    "bp": BP_PATH,
    "databases": db_report,
    "blend_spaces": bs_paths,
    "overlay_branch_filters": OVERLAY_BRANCH_FILTERS,
    "baked_stats_count": len(baked_curve_stats),
    "abp_compile": abp_rep.get("ok"),
    "bp_compile": bp_rep.get("ok"),
}, indent=2))
