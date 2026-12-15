# Runs INSIDE the editor. A motion-matching AnimBlueprint: Motion Matching (one database) -> Pose History (generates
# its own trajectory from the movement component, collects the schema's bones) -> Output Pose. No event graph.
# Writes ONLY under /Game/_AnimBuild/. Creates the ABP if missing; always re-applies the node settings.
import json, re
import unreal

EA = unreal.EditorAssetLibrary
B = unreal.BlueprintService
P = PARAMS
name = f"ABP_{P['name']}"
path = f"{P['folder']}/{name}"
if not path.startswith("/Game/_AnimBuild/"):
    raise RuntimeError(f"refusing to write outside /Game/_AnimBuild/: {path}")
log = {"steps": []}


def find_node(cls_name):
    for i in range(8):
        n = unreal.find_object(None, f"{path}.{name}:AnimGraph.{cls_name}_{i}")
        if n:
            return n
    return None


if not EA.does_asset_exist(path):
    f = unreal.AnimBlueprintFactory()
    f.set_editor_property("target_skeleton", unreal.load_asset(P["skeleton"]))
    f.set_editor_property("parent_class", unreal.AnimInstance)
    unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, P["folder"], unreal.AnimBlueprint, f)
    mm = B.create_node_by_key(path, "AnimGraph", "NODE AnimGraphNode_MotionMatching", -1600, 0)
    hist = B.create_node_by_key(path, "AnimGraph", "NODE AnimGraphNode_PoseSearchHistoryCollector", -350, 0)

    def pose_pin(nid, want_input):
        pins = [p.pin_name for p in B.get_node_pins(path, "AnimGraph", nid) if p.is_input == want_input]
        return next((p for p in pins if "Pose" in str(p) or str(p) == "Source"), pins[0] if pins else None)

    chain = [mm]
    layer = None
    if P.get("layering"):
        # ALS-GASP full layering: one AnimBuild Layering node (per-part curves, additive / override, hand IK);
        # its overlay and base poses are assets on the node, so only the locomotion pin is wired
        layer = B.create_node_by_key(path, "AnimGraph", "NODE AnimGraphNode_AnimBuildLayering", -1450, 0)
        if not layer:
            raise RuntimeError("could not create the AnimBuild Layering node (is the AnimBuildEditor plugin built?)")
        chain.append(layer)
    elif P.get("overlay"):
        # ALS-GASP overlay: Layered Blend Per Bone, base = locomotion, blend pose = the overlay (an evaluated frame)
        lbpb = B.create_node_by_key(path, "AnimGraph", "NODE AnimGraphNode_LayeredBoneBlend", -1450, 0)
        ev = B.create_node_by_key(path, "AnimGraph", "NODE AnimGraphNode_SequenceEvaluator", -1750, 300)
        if not B.connect_nodes(path, "AnimGraph", ev, "Pose", lbpb, "BlendPoses_0"):
            raise RuntimeError("could not connect the overlay pose to Layered Blend Per Bone")
        chain.append(lbpb)
    slot_key = "NODE AnimGraphNode_Slot"
    if P.get("slot") and not (P.get("warping") and P["warping"].get("orientation")):
        # L5 actions: montages play on DefaultSlot over the locomotion (GASP: Slot after the additives, before Offset Root)
        chain.append(B.create_node_by_key(path, "AnimGraph", slot_key, -1400, 0))
    if P.get("warping"):
        # L4 in component space, before the Pose History (history records the corrected pose):
        # orientation warping -> stride warping -> foot placement, each only if requested
        w = P["warping"]
        # GASP order: Offset Root Bone (local space) -> Remap Curves -> Local To Component
        keys = ["NODE AnimGraphNode_OffsetRootBone"] if w.get("offset_root") else []
        keys += ["NODE AnimGraphNode_RemapCurves"] if w.get("contact_remap") else []
        keys += ["NODE AnimGraphNode_LocalToComponentSpace"]
        keys += ["NODE AnimGraphNode_OrientationWarping"] if w.get("orientation") else []
        if P.get("slot") and w.get("orientation"):
            # GASP warps inside the motion-matching branch, before the Slot: a montage pose is never warped. After the
            # Slot it warped a root-motion tackle (8-13 cm pelvis pops), and fading its alpha out for the montage left
            # its smoothed angle stale (a 30-degree pelvis turn in one frame on blend-out)
            keys += ["NODE AnimGraphNode_ComponentToLocalSpace", slot_key, "NODE AnimGraphNode_LocalToComponentSpace"]
        keys += ["NODE AnimGraphNode_StrideWarping"] if w.get("stride", True) else []
        keys += ["NODE AnimGraphNode_FootPlacement"] if w.get("foot_placement") else []
        # the warping and foot-placement nodes move the IK foot bones (and the pelvis); Leg IK solves the legs to
        # them. Without it foot placement lowered the pelvis and the FK feet sank ~15 cm into a 15° ramp.
        keys += ["NODE AnimGraphNode_LegIK", "NODE AnimGraphNode_ComponentToLocalSpace"]
        for i, key in enumerate(keys):
            chain.append(B.create_node_by_key(path, "AnimGraph", key, -1300 + 250 * i, 0))
    chain.append(hist)
    for a, b in zip(chain, chain[1:]):
        dst = "Locomotion" if b == layer else str(pose_pin(b, True))
        if not B.connect_nodes(path, "AnimGraph", a, str(pose_pin(a, False)), b, dst):
            raise RuntimeError(f"could not connect {a} -> {b}")
    if not unreal.AnimGraphService.connect_to_output_pose(path, "AnimGraph", hist, "Pose"):
        raise RuntimeError("could not connect Pose History -> Output Pose")
    log["steps"].append("created ABP: Motion Matching -> Pose History -> Output Pose")

abp = unreal.load_asset(path)
if P.get("warping") and P["warping"].get("offset_root") and not find_node("AnimGraphNode_OffsetRootBone"):
    # an ABP built before --offset-root: put the node where a fresh build has it, in front of the first Local To
    # Component (the motion-matching branch, after the locomotion and layering, before the warping)
    nodes = [(n.node_id, n.node_type) for n in B.get_nodes_in_graph(path, "AnimGraph", 0, "", False)]
    l2c = next((i for i, t in nodes if t == "AnimGraphNode_LocalToComponentSpace"), None)
    if not l2c:
        raise RuntimeError("no Local To Component node to put Offset Root Bone in front of")
    pins_in = lambda nid: [p.pin_name for p in B.get_node_pins(path, "AnimGraph", nid) if p.is_input]
    pins_out = lambda nid: [p.pin_name for p in B.get_node_pins(path, "AnimGraph", nid) if not p.is_input]
    upstream = next((i for i, t in nodes if t in ("AnimGraphNode_AnimBuildLayering", "AnimGraphNode_LayeredBoneBlend")), None)         or next(i for i, t in nodes if t == "AnimGraphNode_MotionMatching")
    B.disconnect_pin(path, "AnimGraph", l2c, "LocalPose")
    orb = B.create_node_by_key(path, "AnimGraph", "NODE AnimGraphNode_OffsetRootBone", -1350, 250)
    if not orb:
        raise RuntimeError("could not create the Offset Root Bone node")
    up_out = str(next(p for p in pins_out(upstream) if "Pose" in str(p)))
    orb_in = str(next(p for p in pins_in(orb) if str(p) in ("Source", "Pose") or "Pose" in str(p)))
    orb_out = str(next(p for p in pins_out(orb) if "Pose" in str(p)))
    if not (B.connect_nodes(path, "AnimGraph", upstream, up_out, orb, orb_in)
            and B.connect_nodes(path, "AnimGraph", orb, orb_out, l2c, "LocalPose")):
        raise RuntimeError("could not wire Offset Root Bone in")
    log["steps"].append("inserted Offset Root Bone before the first Local To Component")
mm_node, hist_node = find_node("AnimGraphNode_MotionMatching"), find_node("AnimGraphNode_PoseSearchHistoryCollector")
if not mm_node or not hist_node:
    raise RuntimeError("motion-matching or pose-history node missing")

s = mm_node.get_editor_property("node")
db = P["database"]
s.import_text(f'(Database="/Script/PoseSearch.PoseSearchDatabase\'{db}.{db.rsplit("/", 1)[-1]}\'",'
              f'BlendTime={P["blend_time"]},bUseInertialBlend={P["inertial"]})')
if P.get("mm_extra"):
    # GASP's node: HermiteCubic blends, a per-bone blend profile (feet faster than the body), play rate 0.85-1.15
    extra = P["mm_extra"]
    prof_name = P.get("blend_profile")
    if prof_name:
        sk_path = unreal.load_asset(P["skeleton"]).get_path_name()
        # a skeleton's blend profiles are subobjects named after the profile
        if unreal.find_object(None, f"{sk_path}:{prof_name}"):
            extra += f",BlendProfile=\"/Script/Engine.BlendProfile'{sk_path}:{prof_name}'\""
            log["blend_profile"] = prof_name
        else:
            log["blend_profile"] = f"none: {prof_name} not on {sk_path}"
    s.import_text("(" + extra + ")")
mm_node.set_editor_property("node", s)
log["mm"] = re.findall(r"(BlendTime=[\d.]+|BlendOption=\w+|BlendProfile=[^,]+|PlayRate=\([^)]*\))", mm_node.get_editor_property("node").export_text())

h = hist_node.get_editor_property("node")
bones = ",".join(f'(BoneName="{b}")' for b in P["collected_bones"])
# GASP's Pose History (ABP_SandboxCharacter, read 2026-11-18): RootBoneRecoveryTime 0.3 keeps Offset Root Bone's
# mesh offset in the history and recovers it over 0.3 s, so the query sees where the mesh faces. At 0 a capsule turned
# at once queried a trajectory 90 deg off the mesh, and the search took strafe boxes for a turn (hand test 2026-11-18)
h.import_text(f'(bGenerateTrajectory={"False" if P.get("gasp_states") else "True"},PoseCount={P["pose_count"]},SamplingInterval={P.get("sampling_interval", 0.04)},CollectedBones=({bones}),RootBoneRecoveryTime=0.3,'
              'RootBoneTranslationRecoveryRatio=1.0,RootBoneRotationRecoveryRatio=1.0,'
              # GASP's TrajectoryGenerationData_Moving (read 2026-11-18): no facing extrapolation from the controller's
              # yaw rate or toward the movement. With the node's defaults (70 / 10) a mouse swing predicted the facing
              # turning on, and the search hopped Run_Loop_F / F_R_20 / FR 15 times in 2.5 s (GASPALS: none)
              'TrajectoryData=(RotateTowardsMovementSpeed=0.0,MaxControllerYawRate=0.0,BendVelocityTowardsAcceleration=0.0))')
hist_node.set_editor_property("node", h)
# GASP's tag (PoseSearchLibrary.MotionMatch finds the history by it: pie_test.py --mm-probe searches on the live pose)
hist_node.set_editor_property("tag", "PoseHistory")

# Database is an exposed pin: its default wins over the struct value
mm_id = next(n.node_id for n in B.get_nodes_in_graph(path, "AnimGraph", 0, "", False) if n.node_type == "AnimGraphNode_MotionMatching")
if not B.set_node_pin_value(path, "AnimGraph", mm_id, "Database", f"{db}.{db.rsplit('/', 1)[-1]}"):
    raise RuntimeError("could not set the Database pin")
if P.get("warping"):
    sw_node = find_node("AnimGraphNode_StrideWarping")
    if not sw_node and P["warping"].get("stride", True):
        raise RuntimeError("warping requested but the ABP has no Stride Warping node")
    w = P["warping"]
    feet = ",".join(f'(IKFootBone=(BoneName="{f["ik"]}"),FKFootBone=(BoneName="{f["fk"]}"),ThighBone=(BoneName="{f["thigh"]}"))'
                    for f in w["feet"])
    if sw_node:
        st = sw_node.get_editor_property("node")
        # Graph mode: StrideScale = LocomotionSpeed / root-motion speed; the anim instance writes LocomotionSpeed each update
        st.import_text(f'(Mode=Graph,PelvisBone=(BoneName="{w["pelvis"]}"),IKFootRootBone=(BoneName="{w["ik_root"]}"),'
                       f'FootDefinitions=({feet})' + (f',StrideScaleModifier={w["stride_scale_modifier"]}' if w.get("stride_scale_modifier") else "") + ')')
        sw_node.set_editor_property("node", st)
        log["stride_warping"] = re.findall(r"(Mode=\w+|IKFootRootBone=\([^)]*\)|ClampMax=[\d.]+)", sw_node.get_editor_property("node").export_text())
    bone = lambda b: f'(BoneName="{b}")'
    if w.get("orientation"):
        ow_node = find_node("AnimGraphNode_OrientationWarping")
        o = ow_node.get_editor_property("node")
        # Graph mode: rotate from the clip's root-motion direction to LocomotionDirection (written by the anim instance)
        # with Offset Root Bone the root no longer follows the capsule: warp in root-bone space, as GASP does
        o.import_text(f'(Mode=Graph,SpineBones=({",".join(bone(b) for b in w["orientation"]["spine"])}),'
                      f'IKFootRootBone={bone(w["ik_root"])},IKFootBones=({",".join(bone(f["ik"]) for f in w["feet"])}),'
                      # GASP's node (read 2026-11-17): reverses past 135 deg instead of 90, eases at 8
                      'LocomotionAngleDeltaThreshold=135.0,RotationInterpSpeed=8.0'
                      + (',WarpingSpace=RootBoneTransform' if w.get("offset_root") else '') + ')')
        ow_node.set_editor_property("node", o)
        log["orientation_warping"] = re.findall(r"Mode=\w+", ow_node.get_editor_property("node").export_text())[:1]
    if w.get("foot_placement"):
        fp_node = find_node("AnimGraphNode_FootPlacement")
        fp = fp_node.get_editor_property("node")
        cc = w["foot_placement"].get("contact_curves") if isinstance(w["foot_placement"], dict) else None
        legs = ",".join(f'(FKFootBone={bone(f["fk"])},IKFootBone={bone(f["ik"])},BallBone={bone(f["ball"])},'
                        f'NumBonesInLimb={f["limb_bones"]}' + (f',SpeedCurveName="{cc[f["fk"]]}"' if cc else "") + ')'
                        for f in w["feet"])
        # PlantSpeedMode Graph: foot speed from the animation, no speed curve needed
        fps = w["foot_placement"] if isinstance(w["foot_placement"], dict) else {}
        extra = "".join(f",{k}={fps[v]}" for k, v in (("PlantSettings", "plant"), ("InterpolationSettings", "interpolation"),
                                                      ("PelvisSettings", "pelvis"), ("TraceSettings", "trace")) if v in fps)
        fp.import_text(f'(PlantSpeedMode={"Manual" if cc else "Graph"},IKFootRootBone={bone(w["ik_root"])},'
                       f'PelvisBone={bone(w["pelvis"])},LegDefinitions=({legs}){extra})')
        fp_node.set_editor_property("node", fp)
        log["foot_placement"] = re.findall(r"(PlantSpeedMode=\w+|UnplantRadius=[\d.]+|MaxOffset=[\d.]+)", fp_node.get_editor_property("node").export_text())[:3]
if P.get("slot"):
    sl = find_node("AnimGraphNode_Slot")
    if not sl:
        raise RuntimeError("slot requested but the ABP has no Slot node")
    sn = sl.get_editor_property("node")
    sn.import_text('(SlotName="DefaultSlot")')  # GASP's: defaults, the source not updated under a full-weight montage
    sl.set_editor_property("node", sn)
    log["slot"] = re.findall(r'(SlotName="?\w+"?|bAlwaysUpdateSourcePose=\w+)', sl.get_editor_property("node").export_text())
if P.get("warping") and P["warping"].get("offset_root"):
    orn = find_node("AnimGraphNode_OffsetRootBone")
    if not orn:
        raise RuntimeError("offset_root requested but the ABP has no Offset Root Bone node")
    ob = orn.get_editor_property("node")
    # GASP's moving-on-ground values: the root keeps the clip's rotation (turn in place turns the mesh, not a
    # pelvis that snaps back) and trails the capsule by at most MaxTranslationError
    ob.import_text("(" + ",".join(f"{k}={v}" for k, v in P["warping"]["offset_root"].items()) + ")")
    orn.set_editor_property("node", ob)
    # GASP binds these to state functions; here UAnimBuildMotionMatchingAnimInstance switches them each update,
    # which only takes if they are not folded into constant class data
    if not unreal.AnimBuildGraphLibrary.set_always_dynamic_properties(
            orn, ["TranslationMode", "RotationMode", "TranslationHalflife", "bClampToTranslationVelocity"]):
        raise RuntimeError("could not mark the Offset Root Bone settings dynamic")
    log["offset_root"] = re.findall(r"(TranslationMode=\w+|RotationMode=\w+|TranslationHalflife=[\d.]+|MaxTranslationError=[\d.]+)",
                                    orn.get_editor_property("node").export_text())
if P.get("warping"):
    lk = find_node("AnimGraphNode_LegIK")
    if lk:
        li = lk.get_editor_property("node")
        legs = ",".join(f'(IKFootBone=(BoneName="{f["ik"]}"),FKFootBone=(BoneName="{f["fk"]}"),NumBonesInLimb={f["limb_bones"]},'
                        f'HingeRotationAxis={f.get("hinge", "Z")},bEnableRotationLimit=True)' for f in P["warping"]["feet"])
        # GASP's Leg IK: SoftPercentLength 0.99, 12 iterations, precision 0.01
        li.import_text(f'(ReachPrecision=0.01,MaxIterations=12,SoftPercentLength=0.99,SoftAlpha=1.0,LegsDefinition=({legs}))')
        lk.set_editor_property("node", li)
        log["leg_ik"] = re.findall(r"HingeRotationAxis=\w+", lk.get_editor_property("node").export_text())
if P.get("layering"):
    ln = find_node("AnimGraphNode_AnimBuildLayering")
    if not ln:
        raise RuntimeError("layering requested but the ABP has no AnimBuild Layering node")
    lst = ln.get_editor_property("node")
    lst.import_text(P["layering"])
    ln.set_editor_property("node", lst)
    t = ln.get_editor_property("node").export_text()
    log["layering"] = {"parts": re.findall(r'\(Name="(\w+)"', t), "overlay": re.findall(r"OverlaySequence=([^,]*)", t)[:1],
                       "base": re.findall(r"BaseSequence=([^,]*)", t)[:1], "hand_ik": t.count("UpperArm=")}
if P.get("overlay"):
    o = P["overlay"]
    lb = find_node("AnimGraphNode_LayeredBoneBlend")
    se = find_node("AnimGraphNode_SequenceEvaluator")
    if not lb or not se:
        raise RuntimeError("overlay requested but the ABP has no Layered Blend Per Bone / Sequence Evaluator")
    lbs = lb.get_editor_property("node")
    branches = ",".join(f'(BoneName="{b}",BlendDepth={d})' for b, d in o["branches"])
    # mesh-space rotation blend, as ALS / GASPALS do for every part. Curves stay the locomotion's (UseBasePose): the
    # default Override took the overlay frame's contact_l/r curves, foot placement then planted at the wrong times and
    # the feet slid at run speed (planted 16-18 % -> 9-14 %)
    lbs.import_text(f'(LayerSetup=((BranchFilters=({branches}))),BlendWeights=({o["weight"]}),bMeshSpaceRotationBlend=True,'
                    f'CurveBlendOption=UseBasePose)')
    lb.set_editor_property("node", lbs)
    lb_id = next(n.node_id for n in B.get_nodes_in_graph(path, "AnimGraph", 0, "", False) if n.node_type == "AnimGraphNode_LayeredBoneBlend")
    B.set_node_pin_value(path, "AnimGraph", lb_id, "BlendWeights_0", str(o["weight"]))
    se_id = next(n.node_id for n in B.get_nodes_in_graph(path, "AnimGraph", 0, "", False) if n.node_type == "AnimGraphNode_SequenceEvaluator")
    anim = o["anim"]
    if not B.set_node_pin_value(path, "AnimGraph", se_id, "Sequence", anim):
        sev = se.get_editor_property("node")
        sev.import_text(f'(Sequence="{anim}")')
        se.set_editor_property("node", sev)
    B.set_node_pin_value(path, "AnimGraph", se_id, "ExplicitTime", str(o["time"]))
    log["overlay"] = {"branches": o["branches"], "weight": o["weight"], "anim": anim.rsplit(".", 1)[-1], "time": o["time"],
                      "curve_blend": re.findall(r"CurveBlendOption=\w+", lb.get_editor_property("node").export_text())[:1],
                      "layer_setup": re.findall(r"BranchFilters=\(\([^)]*\)", lb.get_editor_property("node").export_text())[:1]}
if P.get("warping") and P["warping"].get("contact_remap"):
    rc = find_node("AnimGraphNode_RemapCurves")
    r = rc.get_editor_property("node")
    # GASP's expression: contact 1 (planted) -> 0, contact 0 (swinging) -> 100, read as plant speed
    expr = "\\r\\n".join(f"{c}=(1-{c})*100" for c in P["warping"]["contact_remap"])  # escaped, as in GASP's text
    r.import_text(f'(ExpressionList=(AssignmentExpressions="{expr}"))')
    rc.set_editor_property("node", r)
    log["remap_curves"] = rc.get_editor_property("node").export_text()[:200]
if P.get("warping") and P["warping"].get("sample_steering"):
    # GASP's per-sample chain (ABP_SandboxCharacter's Motion Matching sample graph, read 2026-11-18): Blend Stack Input
    # -> Local To Component -> Orientation Warping -> Reset Root -> Steering -> Component To Local -> Result. Its pins are
    # bound per sample (clip, time, the clip's Enable_OrientationWarping curve, LastNonZeroVelocity, Get_DesiredFacing);
    # the AnimBuild Sample Driver, last in the chain, writes them in C++. A post-blend chain could not do it: warping and
    # steering need the sample's own clip, and the steering target is a world facing (2026-11-18, two attempts).
    w = P["warping"]
    SG = "AnimationBlendStackGraph_0"
    nodes = {n.node_id: n.node_type for n in B.get_nodes_in_graph(path, SG, 0, "", False)}
    if "AnimGraphNode_BlendStackInput" not in nodes.values():
        raise RuntimeError(f"no sample graph {SG} with a Blend Stack Input in {path}")
    if "AnimGraphNode_AnimBuildSampleDriver" not in nodes.values():
        inp = next(i for i, t in nodes.items() if t == "AnimGraphNode_BlendStackInput")
        res = next(i for i, t in nodes.items() if t == "AnimGraphNode_BlendStackResult")
        spin = lambda nid, want_in: str(next(p_.pin_name for p_ in B.get_node_pins(path, SG, nid) if p_.is_input == want_in
                                            and ("Pose" in str(p_.pin_name) or str(p_.pin_name) in ("Source", "Result"))))
        B.disconnect_pin(path, SG, res, spin(res, True))
        keys = ["NODE AnimGraphNode_LocalToComponentSpace", "NODE AnimGraphNode_OrientationWarping", "NODE AnimGraphNode_ResetRoot",
                "NODE AnimGraphNode_Steering", "NODE AnimGraphNode_Steering", "NODE AnimGraphNode_ComponentToLocalSpace",
                "NODE AnimGraphNode_AnimBuildSampleDriver"]
        chain_ = [inp] + [B.create_node_by_key(path, SG, k, -900 + 220 * i, 0) for i, k in enumerate(keys)] + [res]
        if not all(chain_):
            raise RuntimeError(f"could not create the sample chain: {chain_}")
        for x, y in zip(chain_, chain_[1:]):
            if not B.connect_nodes(path, SG, x, spin(x, False), y, spin(y, True)):
                raise RuntimeError(f"could not wire the sample chain ({nodes.get(x, x)} -> {y})")
        log["steps"].append("built the per-sample chain: L2C > Orientation Warping > Reset Root > Steering > C2L > AnimBuild Sample Driver")
    # the node inside the live Motion Matching node's sample graph: the iterator also meets stale copies (a renamed or
    # earlier MM node's graph); the first match was one, and the steering edits of 2026-11-19 never reached the chain
    # GASP has two Steering nodes (the second for turn-in-place clips): add the second to a chain built with one
    nodes = {n.node_id: n.node_type for n in B.get_nodes_in_graph(path, SG, 0, "", False)}
    steer_ids = [i for i, t in nodes.items() if t == "AnimGraphNode_Steering"]
    if len(steer_ids) == 1:
        spin = lambda nid, want_in: str(next(p_.pin_name for p_ in B.get_node_pins(path, SG, nid) if p_.is_input == want_in
                                            and ("Pose" in str(p_.pin_name) or str(p_.pin_name) in ("Source", "Result"))))
        c2l = next(i for i, t in nodes.items() if t == "AnimGraphNode_ComponentToLocalSpace")
        B.disconnect_pin(path, SG, c2l, spin(c2l, True))
        st2 = B.create_node_by_key(path, SG, "NODE AnimGraphNode_Steering", 0, 200)
        if not (st2 and B.connect_nodes(path, SG, steer_ids[0], spin(steer_ids[0], False), st2, spin(st2, True))
                and B.connect_nodes(path, SG, st2, spin(st2, False), c2l, spin(c2l, True))):
            raise RuntimeError("could not add the second Steering node")
        log["steps"].append("added GASP's second (turn-in-place) Steering node")
    mm_path = mm_node.get_path_name()
    sample = lambda cls: next((n for n in unreal.ObjectIterator(getattr(unreal, cls))
                               if n.get_path_name().startswith(f"{mm_path}.{SG}.")), None)
    bone_ = lambda b: f'(BoneName="{b}")'
    ow = sample("AnimGraphNode_OrientationWarping")
    o = ow.get_editor_property("node")
    # GASP's sample node: reverses past 135, interp 8, counter-compensate 45, half the spine. TargetTime is a pin there
    # with 0 (the struct's 0.8 is not used): the current root-motion direction. Looking 0.8 s ahead, circling at a
    # sprint twisted the legs and the search took Sprint_Loop_FR (query cost 0.3-0.45 against GASPALS' 0.1-0.2; with
    # warping off both matched, 2026-11-19)
    o.import_text(f'(Mode=Graph,TargetTime=0.0,MinRootMotionSpeedThreshold=10.0,LocomotionAngleDeltaThreshold=135.0,'
                  f'SpineBones=({",".join(bone_(b) for b in w["orientation"]["spine"])}),IKFootRootBone={bone_(w["ik_root"])},'
                  f'IKFootBones=({",".join(bone_(f["ik"]) for f in w["feet"])}),DistributedBoneOrientationAlpha=0.5,'
                  'RotationInterpSpeed=8.0,CounterCompensateInterpSpeed=45.0,MaxCorrectionDegrees=180.0,'
                  'MaxRootMotionDeltaToCompensateDegrees=45.0,bCounterCompenstateInterpolationByRootMotion=True,'
                  'WarpingSpace=RootBoneTransform)')
    ow.set_editor_property("node", o)
    # GASP's two Steering nodes, values from their pins (read 2026-11-19): animated look-ahead 0.5 s; the first
    # corrects at 0.2 s and stops below 10 cm/s of root motion, enabled moving or in the air (EnableSteering); the
    # second, enabled while a TurnInPlace database plays (the driver), only scales the clip's turn to the target
    steers = [n for n in unreal.ObjectIterator(unreal.AnimGraphNode_Steering) if n.get_path_name().startswith(f"{mm_path}.{SG}.")]
    for k, st in enumerate(sorted(steers, key=lambda n: n.get_name())):
        sv = st.get_editor_property("node")
        sv.import_text(f"(ProceduralTargetTime={0.2 if k == 0 else 1000000.0},AnimatedTargetTime=0.5,RootMotionThreshold=1.0,"
                       f"DisableSteeringBelowSpeed={10.0 if k == 0 else -1.0},MinScaleRatio=0.5,MaxScaleRatio=1.5)")
        st.set_editor_property("node", sv)
    log["steering_nodes"] = len(steers)
    # Exposed pins win over the struct: an unconnected pin's default is what compiles, and import_text above does
    # not touch it. The warping's TargetTime and the steering times are pins (shown by default), as in GASP's graph;
    # written only through the struct they stayed at the node defaults (0.8 s, 0.2 / 2.0 s) and the post-blend
    # warping's Alpha pin stayed 1, warping twice (2026-11-20). Write them through the pins.
    def pin_set(graph, node_id, pin, value):
        if not B.set_node_pin_value(path, graph, node_id, pin, value):
            raise RuntimeError(f"could not set pin {pin} on {node_id} in {graph}")
    ids = {n.node_id: str(n.node_type) for n in B.get_nodes_in_graph(path, SG, 0, "", True)}
    links = [str(c) for c in B.get_connections(path, SG)]
    steer_ids = [i for i, t in ids.items() if t == "AnimGraphNode_Steering"]
    # the second steering node is the one feeding Component To Local
    second = next((i for i in steer_ids if any(f'source_node_id: "{i}"' in l and 'target_node_title: "Component To Local"' in l for l in links)), None)
    for i in steer_ids:
        turn = i == second
        pin_set(SG, i, "ProceduralTargetTime", "1000000.0" if turn else "0.2")
        pin_set(SG, i, "AnimatedTargetTime", "0.5")
    for i, t in ids.items():
        if t == "AnimGraphNode_OrientationWarping":
            pin_set(SG, i, "TargetTime", "0.0")
    log["sample_pins"] = {"steering": len(steer_ids), "turn_steering": bool(second)}
    log["sample_chain"] = [n for n in ("AnimGraphNode_OrientationWarping", "AnimGraphNode_ResetRoot", "AnimGraphNode_Steering",
                                       "AnimGraphNode_AnimBuildSampleDriver") if sample(n)]
    # the post-blend warping would warp twice: off (alpha 0), the per-sample one does it
    post = find_node("AnimGraphNode_OrientationWarping")
    if post:
        po = post.get_editor_property("node")
        po.import_text("(Alpha=0.0)")
        post.set_editor_property("node", po)
        for n_ in B.get_nodes_in_graph(path, "AnimGraph", 0, "", True):
            if str(n_.node_type) == "AnimGraphNode_OrientationWarping":
                if not B.set_node_pin_value(path, "AnimGraph", n_.node_id, "Alpha", "0.0"):
                    raise RuntimeError("could not set the post-blend warping's Alpha pin")
        log["post_blend_orientation_warping"] = "alpha 0 (pin)"
unreal.BlueprintEditorLibrary.compile_blueprint(abp)
EA.save_asset(path, only_if_is_dirty=False)
mt, ht = mm_node.get_editor_property("node").export_text(), hist_node.get_editor_property("node").export_text()
log["database"] = re.findall(r"Database=([^,)]*)", mt)[:1]
log["generate_trajectory"] = re.findall(r"bGenerateTrajectory=(\w+)", ht)[:1]
log["collected_bones"] = re.findall(r'BoneName="([^"]+)"', ht)
log["abp"] = path
print(json.dumps(log))
