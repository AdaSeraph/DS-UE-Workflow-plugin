# Runs INSIDE the editor (build_als.py sends it). The ALS branch: curve copies, cycle blend spaces and the AnimBP.
# Writes ONLY under PARAMS["folder"] (/Game/_AnimBuild/...). Rebuilding needs a new --name (assets are not overwritten).
import json, math
import unreal

EA = unreal.EditorAssetLibrary
AL = unreal.AnimationLibrary
AG = unreal.AnimGraphService
B = unreal.BlueprintService
GL = unreal.AnimBuildGraphLibrary
FLOAT = unreal.RawCurveTrackTypes.RCT_FLOAT
P = PARAMS
F = P["folder"]
N = P["name"]
PL = P["plan"]
if not F.startswith("/Game/_AnimBuild/"):
    raise RuntimeError(f"refusing to write outside /Game/_AnimBuild/: {F}")
log = {"copies": {}, "blend_spaces": [], "steps": [], "errors": []}
GAIT_X = {"walk": 1.0, "run": 2.0, "sprint": 3.0}
DIR_ORDER = ["F", "B", "L", "R", "LB", "RB"]  # ALS's directions; LB / RB = the sides with the hips turned back
VB = {"F": "VelocityBlendF", "B": "VelocityBlendB", "L": "VelocityBlendL", "R": "VelocityBlendR"}


def short(path):
    return path.rsplit(".", 1)[-1].rsplit("/", 1)[-1]


def guard(path):
    if not path.startswith(F + "/"):
        raise RuntimeError(f"refusing to write outside {F}: {path}")
    if EA.does_asset_exist(path):
        raise RuntimeError(f"{path} already exists; build with another --name")


# ---- 1. curve copies (ALS Create_Curves / Calculate_RotationAmount) --------------------------------------------
def rotation_amount(seq):
    """Degrees the root turns per 30 fps frame (ALS's RotationAmount, read by the character while standing)."""
    L = seq.get_play_length()
    n = max(2, int(L * 30.0) + 1)
    opts = unreal.AnimPoseEvaluationOptions()
    root = P["plan"]["root"]
    yaws = []
    for i in range(n):
        pose = unreal.AnimPoseExtensions.get_anim_pose_at_time(seq, L * i / (n - 1), opts)
        yaws.append(unreal.AnimPoseExtensions.get_bone_pose(pose, root, unreal.AnimPoseSpaces.WORLD).rotation.rotator().yaw)
    # each value is the turn over one frame interval, keyed at the interval's middle: keyed at its start, the curve's
    # linear evaluation dropped half of the first interval (GASP's turns: 85.5 of 90 deg)
    dt = L / (n - 1)
    times = [0.0] + [dt * (i + 0.5) for i in range(n - 1)] + [L]
    vals = [0.0] + [((yaws[i + 1] - yaws[i] + 540) % 360 - 180) * (1.0 / 30.0) / max(dt, 1e-4) for i in range(n - 1)] + [0.0]
    return times, vals


def copy_with_curves(path, spec):
    src = path.split(".")[0]
    dst = f"{F}/AS_{N}_{short(path)}"
    guard(dst)
    copy = EA.duplicate_asset(src, dst)
    if not copy:
        # Plugin packages can be loadable while their package paths are absent
        # from the editor asset registry. Duplicate the loaded object directly
        # so generated curve copies keep their source mount point references.
        source = unreal.load_asset(path)
        if source:
            tools = unreal.AssetToolsHelpers.get_asset_tools()
            copy = tools.duplicate_asset(f"AS_{N}_{short(path)}", F, source)
    if not copy:
        raise RuntimeError(f"could not copy {src}")
    added = {}
    for name, (times, vals) in spec.get("curves", {}).items():
        if AL.does_curve_exist(copy, name, FLOAT):
            AL.remove_curve(copy, name, False)
        AL.add_curve(copy, name, FLOAT, False)
        AL.add_float_curve_keys(copy, name, times, vals)
        added[name] = round(sum(vals) / max(1, len(vals)), 2)
    if spec["role"] == "turn":
        times, vals = rotation_amount(copy)
        if AL.does_curve_exist(copy, "RotationAmount", FLOAT):
            AL.remove_curve(copy, "RotationAmount", False)
        AL.add_curve(copy, "RotationAmount", FLOAT, False)
        AL.add_float_curve_keys(copy, "RotationAmount", times, vals)
        added["RotationAmount_total_deg"] = round(sum(vals) * (times[2] - times[1]) * 30.0, 1) if len(times) > 2 else 0
        # the actor turns through the curve; the mesh's root must not turn too (ALS's turn clips are root-locked)
        copy.set_editor_property("enable_root_motion", False)
        copy.set_editor_property("force_root_lock", True)
    if spec["role"] in ("roll", "getup"):
        # ALS plays these as root-motion montages: the clip's root moves the capsule
        copy.set_editor_property("enable_root_motion", True)
    if spec["role"] == "mantle":
        # the actor follows the root's path itself (AAnimBuildALSCharacter::MantleUpdate); the mesh stays on the actor
        copy.set_editor_property("enable_root_motion", False)
    if spec["role"] == "land":
        # an additive against the idle pose's first frame: what the landing adds to whatever pose is under it
        copy.set_editor_property("additive_anim_type", unreal.AdditiveAnimationType.AAT_LOCAL_SPACE_BASE)
        copy.set_editor_property("ref_pose_type", unreal.AdditiveBasePoseType.ABPT_ANIM_FRAME)
        copy.set_editor_property("ref_pose_seq", unreal.load_asset(P["plan"]["stances"]["stand"]["idle"].split(".")[0]))
        copy.set_editor_property("ref_frame_index", 0)
        added["additive"] = "local space, base = idle frame 0"
    if spec["role"] == "cycle":
        # sync markers at each foot's plant, so cycles of different lengths blend in phase (ALS: L / R markers)
        # only where the pack has no sync markers of its own: ALS's cycles carry authored Left / Right, and adding ours
        # beside them (once the track below existed) put two marker sets in one sync group and the feet jumped as a
        # strafe stopped (18 teleports, 0 before). The markers go on a notify track named ALS, created if missing (GASP)
        if AL.get_animation_sync_markers(copy):
            spec = dict(spec, markers={})
        if spec.get("markers") and not AL.is_valid_anim_notify_track_name(copy, "ALS"):
            AL.add_animation_notify_track(copy, "ALS", unreal.LinearColor(1, 1, 1, 1))
        for mk, (times, vals) in spec.get("markers", {}).items():
            for i in range(1, len(vals)):
                if vals[i] >= 0.5 > vals[i - 1]:
                    AL.add_animation_sync_marker(copy, mk, times[i], "ALS")
        if spec.get("steps"):
            # the pack's own footstep notifies (ALS's ALSAnimNotifyFootstep, kept by the copy) give the authored times and
            # feet: ours replace them there, else every step sounded twice (ALS's sprint: theirs at 0.05 / 0.35 s, ours
            # at 0.27 / 0.6)
            own_ = {}
            mirror_ = {}
            for ev_ in AL.get_animation_notify_events(copy):
                o_ = ev_.get_editor_property("notify")
                if o_ and "footstep" in o_.get_class().get_name().lower():
                    try:
                        foot_ = str(o_.get_editor_property("foot_socket_name"))
                    except Exception:
                        foot_ = ""
                    # (and its decal mirroring: ALS mirrors one foot's print)
                    mir_ = []
                    for ax_ in ("x", "y", "z"):
                        try:
                            mir_.append(bool(o_.get_editor_property(f"mirror_decal_{ax_}")))
                        except Exception:
                            mir_.append(False)
                    own_.setdefault(str(ev_.get_editor_property("notify_name")), []).append((AL.get_anim_notify_event_trigger_time(ev_), foot_, mir_))
            if own_:
                bones_ = list(spec["steps"])
                steps_ = {}
                for name_, evs_ in own_.items():
                    AL.remove_animation_notify_events_by_name(copy, name_)
                    for t_, foot_, mir_ in evs_:
                        b_ = next((b for b in bones_ if b.lower() == foot_.lower()), None) or next(
                            (b for b in bones_ if b.lower().endswith("_" + foot_.lower()[-1:])), bones_[0])
                        steps_.setdefault(b_, []).append(round(t_, 3))
                        mirror_[b_] = mir_
                spec["steps"] = steps_
                added["footsteps_from_pack"] = sum(len(v) for v in steps_.values())
            if not AL.is_valid_anim_notify_track_name(copy, "Footsteps"):
                AL.add_animation_notify_track(copy, "Footsteps", unreal.LinearColor(0.2, 0.8, 0.2, 1))
            fcls = unreal.load_class(None, "/Script/AnimBuildRuntime.AnimBuildFootstepNotify")
            for bone, ts_ in spec["steps"].items():
                for t_ in ts_:
                    ev_ = AL.add_animation_notify_event(copy, "Footsteps", float(t_), fcls)
                    if ev_:
                        ev_.set_editor_property("foot_bone", unreal.Name(bone))
                        for ax_, m_ in zip(("x", "y", "z"), mirror_.get(bone, (False, False, False))):
                            ev_.set_editor_property(f"mirror_decal_{ax_}", bool(m_))
            added["footsteps"] = sum(len(v) for v in spec["steps"].values())
    # the capsule owns displacement (L2): a clip whose root travels (GASP's loops, stops and landings carry root
    # motion) plays root-locked; the builder flags only those. Last: RotationAmount above reads the root's yaw, and a
    # root lock set first read 0 for every turn clip (GASP's character never turned in place)
    if spec.get("root_lock"):
        copy.set_editor_property("force_root_lock", True)
    EA.save_asset(dst, only_if_is_dirty=False)
    log["copies"][short(path)] = added
    return copy


copies = {}
for path, spec in P["clips"].items():
    copies[path] = copy_with_curves(path, spec)
log["steps"].append(f"{len(copies)} clips copied with ALS curves")
skeleton = unreal.load_asset(P["skeleton"])


# ---- 2. cycle blend spaces: X gait, Y stride ---------------------------------------------------------------------
def notify_highest(bs_path):
    try:
        bs_ = unreal.load_asset(bs_path)
        bs_.set_editor_property("notify_trigger_mode", unreal.NotifyTriggerMode.HIGHEST_WEIGHTED_ANIMATION)
        EA.save_asset(bs_path, only_if_is_dirty=False)
    except Exception as e_:
        log.setdefault("warnings", []).append(f"notify trigger mode on {bs_path}: {e_}")


def make_bs(name, samples):
    """samples: [(anim, x, y)]. 2D when the gait axis varies, else 1D over the stride."""
    xs = sorted({s[1] for s in samples})
    path = f"{F}/{name}"
    guard(path)
    if len(xs) > 1:
        bs = GL.create_blend_space(F, name, skeleton, "Gait", 1.0, 3.0, 2, "Stride", 0.0, 1.0, 1,
                                   [s[0] for s in samples], [s[1] for s in samples], [s[2] for s in samples], 0.0)
        kind = "2D"
    else:
        bs = GL.create_blend_space(F, name, skeleton, "Stride", 0.0, 1.0, 1, "", 0, 0, 0,
                                   [s[0] for s in samples], [s[2] for s in samples], [], 0.0)
        kind = "1D"
    if not bs:
        raise RuntimeError(f"could not create blend space {name}")
    EA.save_asset(path, only_if_is_dirty=False)
    notify_highest(path)
    log["blend_spaces"].append({"name": name, "kind": kind, "samples": [[short(s[0].get_path_name()), s[1], s[2]] for s in samples]})
    return path, kind


stance = PL["stances"]["stand"]
idle = copies[stance["idle"]]
cycle_bs = {}
for d in DIR_ORDER:
    samples = []
    for g, by_dir in stance["cycles"].items():
        if d in by_dir:
            samples.append((copies[by_dir[d]], GAIT_X[g], 1.0))
            # zero stride: ALS's <gait>Pose_<dir>, else the idle pose
            pose = stance.get("stride_poses", {}).get(g, {}).get(d[0] if d in ("LB", "RB") else d)
            samples.append((copies[pose] if pose else idle, GAIT_X[g], 0.0))
    if samples:
        cycle_bs[d] = make_bs(f"BS_{N}_Stand_{d}", samples)
# ALS's sprint impulse: the forward blend space again with the impulse clip as its sprint sample; the graph blends the
# two by the forward acceleration (they differ at the sprint only, as ALS's Two Way Blend sits on the sprint)
impulse_bs = None
if PL.get("sprint_impulse") and "F" in stance["cycles"].get("sprint", {}):
    samples = []
    for g, by_dir in stance["cycles"].items():
        if "F" in by_dir:
            samples.append((copies[PL["sprint_impulse"]] if g == "sprint" else copies[by_dir["F"]], GAIT_X[g], 1.0))
            pose = stance.get("stride_poses", {}).get(g, {}).get("F")
            samples.append((copies[pose] if pose else idle, GAIT_X[g], 0.0))
    impulse_bs = make_bs(f"BS_{N}_Stand_F_Impulse", samples)
# the crouch stance's own set (ALS (CLF) CycleBlending): one gait, so each direction is 1D over the stride
crouch = PL["stances"].get("crouch")
crouch_bs = {}
if crouch:
    for d in DIR_ORDER:
        samples = []
        for g, by_dir in crouch["cycles"].items():
            if d in by_dir:
                pose = crouch.get("stride_poses", {}).get(g, {}).get(d[0] if d in ("LB", "RB") else d)
                samples += [(copies[by_dir[d]], 1.0, 1.0), (copies[pose] if pose else copies[crouch["idle"]], 1.0, 0.0)]
        if samples:
            crouch_bs[d] = make_bs(f"BS_{N}_Crouch_{d}", samples)
accel_bs = None
ac = PL.get("accel") or {}
if ac:
    # ALS's acceleration detail: the four directions' additives at the axes' ends (X right, Y forward)
    pos = {"L": (-1.0, 0.0), "R": (1.0, 0.0), "B": (0.0, -1.0), "F": (0.0, 1.0)}
    path = f"{F}/BS_{N}_Accel"
    guard(path)
    if not GL.create_blend_space(F, f"BS_{N}_Accel", skeleton, "LR", -1.0, 1.0, 2, "FB", -1.0, 1.0, 2,
                                 [copies[ac[k]] for k in pos], [v[0] for v in pos.values()], [v[1] for v in pos.values()], 0.0):
        raise RuntimeError("could not create the acceleration blend space")
    EA.save_asset(path, only_if_is_dirty=False)
    accel_bs = path
air_bs = None
if PL["air"].get("rise") and PL["air"].get("fall"):
    path = f"{F}/BS_{N}_InAir"
    guard(path)
    # ALS's jump / fall poses by vertical speed: rising +350 (take-off), falling -350 and below
    bs = GL.create_blend_space(F, f"BS_{N}_InAir", skeleton, "FallSpeed", -600.0, 600.0, 4, "", 0, 0, 0,
                               [copies[PL["air"]["fall"]], copies[PL["air"]["rise"]]], [-350.0, 350.0], [], 0.0)
    EA.save_asset(path, only_if_is_dirty=False)
    air_bs = path
lean_bs = None
lp = PL.get("lean_poses") or {}
if lp:
    # ALS's lean blend space: X = lean left / right, Y = back / forward, the poses at the axes' ends, the neutral one centred
    pos = {"L": (-1.0, 0.0), "R": (1.0, 0.0), "B": (0.0, -1.0), "F": (0.0, 1.0), "0": (0.0, 0.0)}
    ks = [k for k in ("0", "L", "R", "B", "F") if k in lp]
    path = f"{F}/BS_{N}_Lean"
    guard(path)
    if not GL.create_blend_space(F, f"BS_{N}_Lean", skeleton, "LeanLR", -1.0, 1.0, 2, "LeanFB", -1.0, 1.0, 2,
                                 [copies[lp[k]] for k in ks], [pos[k][0] for k in ks], [pos[k][1] for k in ks], 0.0):
        raise RuntimeError("could not create the lean blend space")
    EA.save_asset(path, only_if_is_dirty=False)
    lean_bs = path
log["steps"].append(f"blend spaces: {sorted(cycle_bs)}" + (" + in air" if air_bs else "") + (" + lean" if lean_bs else ""))

# ---- 3. AnimBP ----------------------------------------------------------------------------------------------------
abp_name = f"ABP_{N}"
abp_path = f"{F}/{abp_name}"
guard(abp_path)
fac = unreal.AnimBlueprintFactory()
fac.set_editor_property("target_skeleton", skeleton)
fac.set_editor_property("parent_class", unreal.load_class(None, "/Script/AnimBuildRuntime.AnimBuildALSAnimInstance"))
abp = unreal.AssetToolsHelpers.get_asset_tools().create_asset(abp_name, F, unreal.AnimBlueprint, fac)
if not abp:
    raise RuntimeError("could not create the AnimBlueprint")


def nodes(graph):
    return {n.node_id: n for n in B.get_nodes_in_graph(abp_path, graph, 0, "", False)}


def pins(graph, nid):
    return [(str(p.pin_name), p.is_input) for p in B.get_node_pins(abp_path, graph, nid)]


def link(graph, a, b, b_pin=None):
    ap = next((p for p, i in pins(graph, a) if not i and ("Pose" in p or p == "Output")), None)
    bp_ = b_pin or next((p for p, i in pins(graph, b) if i and ("Pose" in p or p in ("Source", "Base", "BasePose", "ComponentPose"))), None)
    if not ap or not bp_ or not B.connect_nodes(abp_path, graph, a, ap, b, bp_):
        raise RuntimeError(f"could not connect {a}.{ap} -> {b}.{bp_} in {graph}: {pins(graph, a)} / {pins(graph, b)}")


def new(graph, key, x, y):
    nid = B.create_node_by_key(abp_path, graph, key, x, y)
    if not nid:
        raise RuntimeError(f"could not create {key} in {graph}")
    return nid


def bind(graph, nid, pin, var):
    o = node_by_guid(graph, nid)
    err = GL.bind_pin_to_variable(o, pin, var)
    if err:
        raise RuntimeError(f"bind {pin} <- {var} in {graph}: {err}; pins {list(GL.describe_pins(o))}")


def node_by_guid(graph, nid):
    o = GL.find_graph_node(abp, graph, nid)
    if not o:
        raise RuntimeError(f"no node {nid} in {graph}")
    return o


def set_struct(graph, nid, text):
    o = node_by_guid(graph, nid)
    s = o.get_editor_property("node")
    s.import_text(text)
    o.set_editor_property("node", s)
    return o


# 3a. the state machine (ALS Main Movement States / Locomotion States, flattened): Idle, Moving, InAir
states = [{"name": "Idle", "animation": copies[stance["idle"]].get_path_name(), "loop": True, "pos": [0, 0]},
          {"name": "Moving", "pos": [400, 0]}, {"name": "InAir", "pos": [200, 300]}]
if not air_bs and PL["air"].get("fall"):
    states[2]["animation"] = copies[PL["air"]["fall"]].get_path_name()
    states[2]["loop"] = True
elif not air_bs:
    states[2]["animation"] = copies[stance["idle"]].get_path_name()
    states[2]["loop"] = True
rule = lambda var: {"type": "bool", "variable": var}
stops = PL.get("stops") or {}
stop_tr = []
if stops:
    # ALS (N) Stop: the foot that is down picks the clip; it plays out to Idle, or hands back to Moving
    for side in ("L", "R"):
        states.append({"name": f"Stop{side}", "pos": [600, 250 if side == "L" else -250]})
        stop_tr += [{"from": "Moving", "to": f"Stop{side}", "rule": rule(f"bGroundedStop{side}"), "blend": 0.2},
                    {"from": f"Stop{side}", "to": "Idle", "rule": {"type": "automatic"}, "blend": 0.3},
                    {"from": f"Stop{side}", "to": "Moving", "rule": rule("bGroundedMoving"), "blend": 0.2},
                    {"from": f"Stop{side}", "to": "InAir", "rule": rule("bIsInAir"), "blend": 0.2}]
elif PL.get("plants"):
    # ALS (N) Stop States without stop clips: Plant Left / Right Foot (the walk cycle's planted frame, 0.1 s in), then
    # (N) Not Moving over 0.3 s
    for side in ("L", "R"):
        states.append({"name": f"Plant{side}", "pos": [600, 250 if side == "L" else -250]})
        stop_tr += [{"from": "Moving", "to": f"Plant{side}", "rule": rule(f"bGroundedStop{side}"), "blend": 0.1},
                    {"from": f"Plant{side}", "to": "Idle", "rule": rule("bStopDone"), "blend": 0.3},
                    {"from": f"Plant{side}", "to": "Moving", "rule": rule("bGroundedMoving"), "blend": 0.2},
                    {"from": f"Plant{side}", "to": "InAir", "rule": rule("bIsInAir"), "blend": 0.2}]
else:
    stop_tr = [{"from": "Moving", "to": "Idle", "rule": rule("bGroundedNotMoving"), "blend": 0.3}]
spec = {"states": states, "entry": "Idle", "transitions": [
    {"from": "Idle", "to": "Moving", "rule": rule("bGroundedMoving"), "blend": 0.2}] + stop_tr + [
    {"from": "Idle", "to": "InAir", "rule": rule("bIsInAir"), "blend": 0.2},
    {"from": "Moving", "to": "InAir", "rule": rule("bIsInAir"), "blend": 0.2},
    {"from": "InAir", "to": "Idle", "rule": rule("bGroundedNotMoving"), "blend": 0.1},
    {"from": "InAir", "to": "Moving", "rule": rule("bGroundedMoving"), "blend": 0.1}]}
rep = json.loads(AG.build_state_machine(abp_path, "Locomotion", json.dumps(spec), -1400, 0))
if not rep.get("success"):
    raise RuntimeError(f"state machine: {rep}")
log["steps"].append(f"state machine: {rep.get('states_created')} states, {rep.get('transitions_created')} transitions")
sm = next(n for n, i in nodes("AnimGraph").items() if "StateMachine" in str(i.node_type))
crouch_sm = None
if crouch_bs:
    # ALS (CLF) Locomotion States, flattened: its own Idle / Moving, blended with the standing machine by the stance
    cspec = {"states": [{"name": "CrouchIdle", "animation": copies[crouch["idle"]].get_path_name(), "loop": True, "pos": [0, 0]},
                        {"name": "CrouchMoving", "pos": [400, 0]}], "entry": "CrouchIdle",
             "transitions": [{"from": "CrouchIdle", "to": "CrouchMoving", "rule": rule("bShouldMove"), "blend": 0.2},
                             {"from": "CrouchMoving", "to": "CrouchIdle", "rule": rule("bShouldNotMove"), "blend": 0.3}]}
    crep = json.loads(AG.build_state_machine(abp_path, "CrouchLocomotion", json.dumps(cspec), -1400, 700))
    if not crep.get("success"):
        raise RuntimeError(f"crouch state machine: {crep}")
    crouch_sm = next(n for n, i in nodes("AnimGraph").items() if "StateMachine" in str(i.node_type) and n != sm)
    log["steps"].append("crouch state machine: CrouchIdle, CrouchMoving")

# 3b. Moving: the directions' blend spaces weighted by VelocityBlend (ALS cycle blending). UE 5.8 has no Blend Multi:
# Blend(Blend(F, B, DirFB), Blend(L, R, DirLR), DirSide) gives each direction exactly its VelocityBlend weight
def two_way(graph, a_id, b_id, alpha, x, y):
    if not a_id or not b_id:
        return a_id or b_id
    t = new(graph, "NODE AnimGraphNode_TwoWayBlend", x, y)
    link(graph, a_id, t, "A")
    link(graph, b_id, t, "B")
    bind(graph, t, "Alpha", alpha)
    return t


def build_moving(graph, bs_map, rate_var, group, impulse=None):
    players = {}
    for i, d in enumerate([d for d in DIR_ORDER if d in bs_map]):
        bs_id = AG.add_blend_space_player(abp_path, graph, bs_map[d][0], -1200, 250 * i)
        if not bs_id:
            raise RuntimeError(f"could not add the {d} blend space player in {graph}")
        # one sync group: the directions keep one phase (ALS's cycles share sync markers)
        set_struct(graph, bs_id, f'(GroupName="{group}",GroupRole=CanBeLeader,Method=SyncGroup)')
        if bs_map[d][1] == "2D":
            bind(graph, bs_id, "X", "GaitBlend")
            bind(graph, bs_id, "Y", "StrideBlend")
        else:
            bind(graph, bs_id, "X", "StrideBlend")
        bind(graph, bs_id, "PlayRate", rate_var)
        players[d] = bs_id
    if impulse and players.get("F"):
        imp = AG.add_blend_space_player(abp_path, graph, impulse[0], -1200, -250)
        set_struct(graph, imp, f'(GroupName="{group}",GroupRole=CanBeLeader,Method=SyncGroup)')
        bind(graph, imp, "X", "GaitBlend")
        bind(graph, imp, "Y", "StrideBlend")
        bind(graph, imp, "PlayRate", rate_var)
        players["F"] = two_way(graph, players["F"], imp, "SprintImpulseAlpha", -1000, -100)
        log["steps"].append(f"{graph}: sprint impulse over the forward sprint by the forward acceleration")
    fb = two_way(graph, players.get("F"), players.get("B"), "DirFB", -800, 0)
    # ALS hip orientation: each side blends its hips-forward and hips-back cycle by HipsBack
    side_l = two_way(graph, players.get("L"), players.get("LB"), "HipsBack", -950, 400) if players.get("LB") else players.get("L")
    side_r = two_way(graph, players.get("R"), players.get("RB"), "HipsBack", -950, 700) if players.get("RB") else players.get("R")
    lr = two_way(graph, side_l, side_r, "DirLR", -800, 500)
    top = two_way(graph, fb, lr, "DirSide", -500, 200) if fb and lr else (fb or lr)
    if not AG.connect_to_output_pose(abp_path, graph, top, "Pose"):
        raise RuntimeError(f"could not connect the cycle blend to the {graph} state's output")
    log["steps"].append(f"{graph}: cycle blend over {sorted(players)}")


build_moving("Moving", cycle_bs, "StandingPlayRate", "ALSCycle", impulse_bs)
if crouch_sm:
    build_moving("CrouchMoving", crouch_bs, "CrouchingPlayRate", "ALSCrouchCycle")

# 3b2. Stop states: the stop clip (non-looping) over the idle pose when it is an additive (ALS's are), else as it is
for side, path in stops.items():
    g = f"Stop{side}"
    clip = copies[path]
    sp = AG.add_sequence_player(abp_path, g, clip.get_path_name(), -500, 200)
    # ALS plays its stops as a transition (AnimNotify ->N Stop L / R -> PlayTransition): from 0.4 s, at 1.5x, blend
    # 0.2 s. Played whole from 0 at 1x, the settle's two weight shifts rocked the shoulders +-12 deg (ALS +-3)
    set_struct(g, sp, "(bLoopAnimation=False,PlayRate=1.5,StartPosition=0.4)")
    kind = str(clip.get_editor_property("additive_anim_type"))
    if kind != str(unreal.AdditiveAnimationType.AAT_NONE):
        base = AG.add_sequence_player(abp_path, g, copies[stance["idle"]].get_path_name(), -500, -100)
        # the node matches the clip's additive space: ALS's stops are mesh-space rotation offsets, and applied as
        # local-space additives their settle rocked the shoulders -12 -> +11.5 -> -4 deg after every stop (ALS: +-3)
        mesh = kind == str(unreal.AdditiveAnimationType.AAT_ROTATION_OFFSET_MESH_SPACE)
        add = new(g, "NODE AnimGraphNode_ApplyMeshSpaceAdditive" if mesh else "NODE AnimGraphNode_ApplyAdditive", -200, 0)
        link(g, base, add, "Base")
        link(g, sp, add, "Additive")
        out_node = add
    else:
        out_node = sp
    if not AG.connect_to_output_pose(abp_path, g, out_node, "Pose"):
        raise RuntimeError(f"could not connect {g}")
if stops:
    log["steps"].append(f"stop states: {sorted(stops)}")
elif PL.get("plants"):
    for side in ("L", "R"):
        g_ = f"Plant{side}"
        e = new(g_, "NODE AnimGraphNode_SequenceEvaluator", -400, 0)
        set_struct(g_, e, f'(Sequence="{copies[PL["plants"]["clip"]].get_path_name()}")')
        B.set_node_pin_value(abp_path, g_, e, "ExplicitTime", str(PL["plants"]["times"][side]))
        if not AG.connect_to_output_pose(abp_path, g_, e, "Pose"):
            raise RuntimeError(f"could not connect {g_}")
    log["steps"].append(f"plant states: the walk cycle's planted frames {PL['plants']['times']}")

# 3c. InAir. With the pack's take-offs, fall loops and landings: ALS's Jump / Fall states (read from ALS_AnimBP's graph),
# flattened into blends whose weights the anim instance runs (UpdateAirDetail). Else the fall-speed blend space.
AD = PL.get("air_detail") or {}
AIR_LAND = {}
if AD:
    g = "InAir"
    cp = lambda path: copies[path].get_path_name()

    def evalr(path, var, x_, y):
        e = new(g, "NODE AnimGraphNode_SequenceEvaluator", x_, y)
        set_struct(g, e, f'(Sequence="{cp(path)}")')
        if var:
            bind(g, e, "ExplicitTime", var)
        return e

    def player(path, x_, y, rate=None, rate_value=None):
        pl = AG.add_sequence_player(abp_path, g, cp(path), x_, y)
        set_struct(g, pl, "(bLoopAnimation=True)")
        if rate:
            bind(g, pl, "PlayRate", rate)
        if rate_value is not None:
            B.set_node_pin_value(abp_path, g, pl, "PlayRate", str(rate_value))
        return pl

    def two(a_, b_, var, x_, y):
        t = new(g, "NODE AnimGraphNode_TwoWayBlend", x_, y)
        link(g, a_, t, "A")
        link(g, b_, t, "B")
        bind(g, t, "Alpha", var)
        return t

    st = AD["starts"]
    # Jump Left / Right Foot: the walk and the run take-off by speed, the foot behind picks the pair
    jl = two(evalr(st["L"]["walk"], "JumpTimeWalk", -2400, -600), evalr(st["L"]["run"], "JumpTimeRun", -2400, -450), "JumpRunAlpha", -2100, -600)
    jr = two(evalr(st["R"]["walk"], "JumpTimeWalk", -2400, -250), evalr(st["R"]["run"], "JumpTimeRun", -2400, -100), "JumpRunAlpha", -2100, -250)
    jump = two(two(jl, jr, "JumpFootAlpha", -1800, -450), player(AD["loop"], -1800, -100, rate="JumpPlayRate"), "JumpLoopAlpha", -1500, -450)
    fall = two(player(AD["fall"], -1800, 200), player(AD["fall_fast"], -1800, 350), "FallFastAlpha", -1500, 200)
    if AD.get("flail"):
        # Jump Loop -> Flail (1 s; rate 1.2), and the fall's flail by fall speed
        jump = two(jump, player(AD["flail"], -1500, -250, rate_value=1.2), "JumpFlailAlpha", -1200, -450)
        fall = two(fall, player(AD["flail"], -1500, 400), "FallFlailAlpha", -1200, 200)
    out_ = two(jump, fall, "AirPathAlpha", -900, 0)
    if AD.get("lean"):
        lpz = {"L": (-1.0, 0.0), "R": (1.0, 0.0), "B": (0.0, -1.0), "F": (0.0, 1.0), "0": (0.0, 0.0)}
        ks = [k for k in ("0", "L", "R", "B", "F") if k in AD["lean"]]
        guard(f"{F}/BS_{N}_AirLean")
        if not GL.create_blend_space(F, f"BS_{N}_AirLean", skeleton, "LeanLR", -1.0, 1.0, 2, "LeanFB", -1.0, 1.0, 2,
                                     [copies[AD["lean"][k]] for k in ks], [lpz[k][0] for k in ks], [lpz[k][1] for k in ks], 0.0):
            raise RuntimeError("could not create the in-air lean blend space")
        EA.save_asset(f"{F}/BS_{N}_AirLean", only_if_is_dirty=False)
        al = new(g, "NODE AnimGraphNode_ApplyAdditive", -600, 0)
        ab_ = AG.add_blend_space_player(abp_path, g, f"{F}/BS_{N}_AirLean", -900, 300)
        bind(g, ab_, "X", "AirLeanLR")
        bind(g, ab_, "Y", "AirLeanFB")
        link(g, out_, al, "Base")
        link(g, ab_, al, "Additive")
        out_ = al
    if AD.get("land_light"):
        # toward the landing pose as the ground comes (LandPrediction): heavy -> light by fall speed
        lp_ = two(evalr(AD["land_heavy"], None, -600, 500), evalr(AD["land_light"], None, -600, 650), "LandLightAlpha", -300, 500)
        out_ = two(out_, lp_, "LandPoseAlpha", -100, 0)
    if not AG.connect_to_output_pose(abp_path, g, out_, "Pose"):
        raise RuntimeError("could not connect the in-air states")
    log["steps"].append("InAir: ALS's Jump / Fall states" + (" + flail" if AD.get("flail") else "") + (" + in-air lean" if AD.get("lean") else "")
                        + (" + landing pose by land prediction" if AD.get("land_light") else ""))
elif air_bs:
    ab = AG.add_blend_space_player(abp_path, "InAir", air_bs, -400, 0)
    bind("InAir", ab, "X", "FallSpeed")
    if not AG.connect_to_output_pose(abp_path, "InAir", ab, "Pose"):
        raise RuntimeError("could not connect the in-air blend space")

# 3d. the AnimGraph after the state machine: [overlay] -> Slot -> lean / look -> foot IK -> output. The look comes after
# the Slot (ALS: the turn slot sits in the base layer, the aim offset on top): before it, a turn-in-place montage blending
# in wiped the upper body's look toward the camera in 0.2 s and the torso snapped back before the turn
chain = [sm]
x = -1000
if crouch_sm:
    # ALS Main Grounded States: (N) Standing <-> (CLF) Crouching
    st_blend = new("AnimGraph", "NODE AnimGraphNode_TwoWayBlend", -1100, 300)
    link("AnimGraph", sm, st_blend, "A")
    link("AnimGraph", crouch_sm, st_blend, "B")
    bind("AnimGraph", st_blend, "Alpha", "CrouchAlpha")
    chain = [st_blend]
ACCEL_NODE = None
if accel_bs:
    # ALS Locomotion Detail: the acceleration additive on the base locomotion, at its own time
    kind = str(copies[next(iter(ac.values()))].get_editor_property("additive_anim_type"))
    mesh = kind == str(unreal.AdditiveAnimationType.AAT_ROTATION_OFFSET_MESH_SPACE)
    ACCEL_NODE = new("AnimGraph", "NODE AnimGraphNode_ApplyMeshSpaceAdditive" if mesh else "NODE AnimGraphNode_ApplyAdditive", x - 300, 0)
    ev = new("AnimGraph", "NODE AnimGraphNode_BlendSpaceEvaluator", x - 600, 500)
    set_struct("AnimGraph", ev, f'(BlendSpace="{accel_bs}.BS_{N}_Accel",bLoop=False)')
    bind("AnimGraph", ev, "X", "AccelLR")
    bind("AnimGraph", ev, "Y", "AccelFB")
    bind("AnimGraph", ev, "NormalizedTime", "AccelNormalizedTime")
    link("AnimGraph", ev, ACCEL_NODE, "Additive")
    bind("AnimGraph", ACCEL_NODE, "Alpha", "AccelAlpha")
LEAN_NODE = None
if lean_bs:
    # ALS: the lean additive right on the locomotion, before the landing reaction and the overlay
    LEAN_NODE = new("AnimGraph", "NODE AnimGraphNode_ApplyAdditive", x - 600, 0)
    lp_id = AG.add_blend_space_player(abp_path, "AnimGraph", lean_bs, x - 900, 300)
    bind("AnimGraph", lp_id, "X", "LeanLR")
    bind("AnimGraph", lp_id, "Y", "LeanFB")
    link("AnimGraph", lp_id, LEAN_NODE, "Additive")
    bind("AnimGraph", LEAN_NODE, "Alpha", "LeanAlpha")  # ALS: W_Gait - 1 clamped 0.5 .. 1 (half the lean at a walk)
CHAIN_PIN = {}
LAND_FULL = LAND_MOVE = None
if AD and AD.get("land_light"):
    # ALS Land (no input): the landing clip in full over the grounded pose, light -> heavy by the fall's speed
    ev = [new("AnimGraph", "NODE AnimGraphNode_SequenceEvaluator", x - 300, 700 + 150 * i) for i in range(2)]
    for e, k in zip(ev, ("land_light", "land_heavy")):
        set_struct("AnimGraph", e, f'(Sequence="{copies[AD[k]].get_path_name()}")')
        bind("AnimGraph", e, "ExplicitTime", "LandFullTime")
    lh = new("AnimGraph", "NODE AnimGraphNode_TwoWayBlend", x, 700)
    link("AnimGraph", ev[0], lh, "A")
    link("AnimGraph", ev[1], lh, "B")
    bind("AnimGraph", lh, "Alpha", "LandHeavyAlpha")
    LAND_FULL = new("AnimGraph", "NODE AnimGraphNode_TwoWayBlend", x, 0)
    link("AnimGraph", lh, LAND_FULL, "B")
    bind("AnimGraph", LAND_FULL, "Alpha", "LandFullAlpha")
    CHAIN_PIN[LAND_FULL] = "A"
    x += 300
if AD and AD.get("land_add_light"):
    # ALS Land Movement (input held): the landing additive at half weight
    ev = [new("AnimGraph", "NODE AnimGraphNode_SequenceEvaluator", x - 300, 1050 + 150 * i) for i in range(2)]
    for e, k in zip(ev, ("land_add_light", "land_add_heavy")):
        set_struct("AnimGraph", e, f'(Sequence="{copies[AD[k]].get_path_name()}")')
        bind("AnimGraph", e, "ExplicitTime", "LandMoveTime")
    lh = new("AnimGraph", "NODE AnimGraphNode_TwoWayBlend", x, 1050)
    link("AnimGraph", ev[0], lh, "A")
    link("AnimGraph", ev[1], lh, "B")
    bind("AnimGraph", lh, "Alpha", "LandMoveHeavyAlpha")
    LAND_MOVE = new("AnimGraph", "NODE AnimGraphNode_ApplyMeshSpaceAdditive", x, 0)
    link("AnimGraph", lh, LAND_MOVE, "Additive")
    bind("AnimGraph", LAND_MOVE, "Alpha", "LandMoveAlpha")
    CHAIN_PIN[LAND_MOVE] = "Base"
    x += 300
if PL.get("land") and not AD:
    # ALS Land: the landing additive, at the time since touch-down, weighted by how fast the fall was
    la = new("AnimGraph", "NODE AnimGraphNode_ApplyAdditive", x, 0)
    ev = new("AnimGraph", "NODE AnimGraphNode_SequenceEvaluator", x - 300, 300)
    # Sequence is not an exposed pin on this node: the pin setter returns False and leaves it empty (the AnimBP then
    # fails to compile, "references an unknown Anim Sequence Base", and holds one pose). Set it on the node struct
    set_struct("AnimGraph", ev, f'(Sequence="{copies[PL["land"]["path"]].get_path_name()}")')
    bind("AnimGraph", ev, "ExplicitTime", "LandClipTime")  # the time since touch-down, from the clip's own touch-down
    link("AnimGraph", ev, la, "Additive")
    bind("AnimGraph", la, "Alpha", "LandAlpha")
    LAND_NODE = la
    x += 300
else:
    LAND_NODE = None
# the montage slot BEFORE the overlay layering, as ALS has it: every ALS montage plays on the "BaseLayer" slot and its
# turn / rotate clips on "(N) Turn/Rotate" inside the base layer, so the overlay (the pose sheet, the hands, the held
# object) is layered over them. After the layering, each turn in place, rotate in place (aiming) and stance change
# replaced the overlay for the clip's length: the hands left the prop and came back, a crouch showed the plain crouch
# first and the overlay's crouch frame after it (manual test, 2026-11-16)
chain.append(new("AnimGraph", "NODE AnimGraphNode_Slot", x, 0))
x += 250
if PL.get("overlay") and PL["overlay"].get("spine_start"):
    # built once the chain before it is known (the lean / accel / landing nodes are put in after this point)
    chain.append("OVERLAY")
    x += 1500
LS = PL.get("look_sweeps") or {}
if LS:
    # ALS AimOffsetBehaviors, flattened: Look Towards Camera = the sweeps' blend space at (pitch, yaw time), Look Towards
    # Input = the forward sweep at the input's yaw time; the instance runs the side-keeping and the 0.2 s between the two
    guard(f"{F}/BS_{N}_Look")
    if not GL.create_blend_space(F, f"BS_{N}_Look", skeleton, "Pitch", -90.0, 90.0, 2, "", 0, 0, 0,
                                 [copies[LS["D"]], copies[LS["F"]], copies[LS["U"]]], [-90.0, 0.0, 90.0], [], 0.0):
        raise RuntimeError("could not create the look blend space")
    EA.save_asset(f"{F}/BS_{N}_Look", only_if_is_dirty=False)
    cam = new("AnimGraph", "NODE AnimGraphNode_BlendSpaceEvaluator", x - 300, -500)
    set_struct("AnimGraph", cam, f'(BlendSpace="{F}/BS_{N}_Look.BS_{N}_Look",bLoop=False)')
    bind("AnimGraph", cam, "X", "LookPitch")
    bind("AnimGraph", cam, "NormalizedTime", "LookYawTime")
    inp = new("AnimGraph", "NODE AnimGraphNode_BlendSpaceEvaluator", x - 300, -350)
    set_struct("AnimGraph", inp, f'(BlendSpace="{F}/BS_{N}_Look.BS_{N}_Look",bLoop=False)')
    bind("AnimGraph", inp, "NormalizedTime", "LookInputYawTime")
    lk = new("AnimGraph", "NODE AnimGraphNode_TwoWayBlend", x - 50, -500)
    link("AnimGraph", cam, lk, "A")
    link("AnimGraph", inp, lk, "B")
    bind("AnimGraph", lk, "Alpha", "LookInputAlpha")
    LOOK_NODE = new("AnimGraph", "NODE AnimGraphNode_ApplyMeshSpaceAdditive", x, 0)
    link("AnimGraph", lk, LOOK_NODE, "Additive")
    bind("AnimGraph", LOOK_NODE, "Alpha", "LookAlpha")
    CHAIN_PIN[LOOK_NODE] = "Base"
    chain.append(LOOK_NODE)
    x += 300
    log["steps"].append("aim offset: ALS's look sweeps (blend space over the pitch, yaw as time), mesh-space additive")
chain.append(new("AnimGraph", "NODE AnimGraphNode_LocalToComponentSpace", x, 0))
x += 250
if not lean_bs and PL.get("ik"):
    # procedural lean, whole body: the pelvis takes its share before leg IK (below), which keeps the feet planted
    mbn = new("AnimGraph", "NODE AnimGraphNode_ModifyBone", x, 0)
    set_struct("AnimGraph", mbn, f'(BoneToModify=(BoneName="{PL["pelvis"]}"),RotationMode=BMM_Additive,RotationSpace=BCS_ComponentSpace)')
    bind("AnimGraph", mbn, "Rotation", "PelvisLeanRotation")
    chain.append(mbn)
    x += 250
for b in PL["spine"]:
    mbn = new("AnimGraph", "NODE AnimGraphNode_ModifyBone", x, 0)
    set_struct("AnimGraph", mbn, f'(BoneToModify=(BoneName="{b}"),RotationMode=BMM_Additive,RotationSpace=BCS_ComponentSpace)')
    bind("AnimGraph", mbn, "Rotation", "SpineRotation")
    chain.append(mbn)
    x += 250
for b in PL.get("head_bones", []):
    mbn = new("AnimGraph", "NODE AnimGraphNode_ModifyBone", x, 0)
    set_struct("AnimGraph", mbn, f'(BoneToModify=(BoneName="{b}"),RotationMode=BMM_Additive,RotationSpace=BCS_ComponentSpace)')
    bind("AnimGraph", mbn, "Rotation", "HeadRotation")
    chain.append(mbn)
    x += 250
chain.append("HANDIK")  # ALS's HandIK layer goes here (after the look, before the feet): filled in once the overlay is built
chain.append(new("AnimGraph", "NODE AnimGraphNode_ComponentToLocalSpace", x, 0))
x += 250
if PL.get("ik"):
    ik = PL["ik"]
    chain.append(new("AnimGraph", "NODE AnimGraphNode_LocalToComponentSpace", x, 0))
    x += 250
    if PL.get("ik_root"):
        # ALS's diagonal scale (BaseLayer, Locomotion Cycles): the IK feet's root scaled 1.4 x 1.4 in component space by
        # DiagonalScaleAmount, so the IK feet reach as far on the diagonals as the cycles' feet do
        m = new("AnimGraph", "NODE AnimGraphNode_ModifyBone", x, 0)
        set_struct("AnimGraph", m, f'(BoneToModify=(BoneName="{PL["ik_root"]}"),Scale=(X=1.4,Y=1.4,Z=1.0),TranslationMode=BMM_Ignore,'
                                   'RotationMode=BMM_Ignore,ScaleMode=BMM_Additive,ScaleSpace=BCS_ComponentSpace)')
        bind("AnimGraph", m, "Alpha", "DiagonalScaleAmount")
        chain.append(m)
        x += 250
        log["steps"].append(f"diagonal scale on {PL['ik_root']}")
    for side, sfx in (("l", "L"), ("r", "R")):
        # ALS foot locking: the IK foot bone replaced by its locked transform (component space) by the lock alpha
        m = new("AnimGraph", "NODE AnimGraphNode_ModifyBone", x, 0)
        set_struct("AnimGraph", m, f'(BoneToModify=(BoneName="{ik[side]["ik"]}"),TranslationMode=BMM_Replace,TranslationSpace=BCS_ComponentSpace,'
                                   'RotationMode=BMM_Replace,RotationSpace=BCS_ComponentSpace)')
        bind("AnimGraph", m, "Translation", f"FootLockLocation{sfx}")
        bind("AnimGraph", m, "Rotation", f"FootLockRotation{sfx}")
        bind("AnimGraph", m, "Alpha", f"FootLockAlpha{sfx}")
        chain.append(m)
        x += 250
    for side, sfx in (("l", "L"), ("r", "R")):
        # ALS foot offsets: added in world space (the floor under the foot)
        m = new("AnimGraph", "NODE AnimGraphNode_ModifyBone", x, 0)
        set_struct("AnimGraph", m, f'(BoneToModify=(BoneName="{ik[side]["ik"]}"),TranslationMode=BMM_Additive,TranslationSpace=BCS_WorldSpace,'
                                   'RotationMode=BMM_Additive,RotationSpace=BCS_WorldSpace)')
        bind("AnimGraph", m, "Translation", f"FootOffsetLocation{sfx}")
        bind("AnimGraph", m, "Rotation", f"FootOffsetRotation{sfx}")
        bind("AnimGraph", m, "Alpha", f"FootIKAlpha{sfx}")
        chain.append(m)
        x += 250
    m = new("AnimGraph", "NODE AnimGraphNode_ModifyBone", x, 0)
    set_struct("AnimGraph", m, f'(BoneToModify=(BoneName="{PL["pelvis"]}"),TranslationMode=BMM_Additive,TranslationSpace=BCS_WorldSpace)')
    bind("AnimGraph", m, "Translation", "PelvisOffset")
    bind("AnimGraph", m, "Alpha", "PelvisAlpha")
    chain.append(m)
    x += 250
    lk = new("AnimGraph", "NODE AnimGraphNode_LegIK", x, 0)
    legs = ",".join(f'(IKFootBone=(BoneName="{ik[s]["ik"]}"),FKFootBone=(BoneName="{ik[s]["fk"]}"),NumBonesInLimb=2)' for s in ("l", "r"))
    set_struct("AnimGraph", lk, f'(ReachPrecision=0.01,MaxIterations=12,SoftPercentLength=1.0,LegsDefinition=({legs}))')
    chain.append(lk)
    x += 250
    chain.append(new("AnimGraph", "NODE AnimGraphNode_ComponentToLocalSpace", x, 0))
if LAND_NODE:
    chain.insert(1, LAND_NODE)
for n_ in (LAND_MOVE, LAND_FULL):
    if n_:
        chain.insert(1, n_)
if ACCEL_NODE:
    chain.insert(1, ACCEL_NODE)
if LEAN_NODE:
    chain.insert(1, LEAN_NODE)
def build_layering(loco, o, x0):
    """ALS's layer blending, as its LayerBleding graph has it (read with AnimBuildGraphLibrary.describe_node):
      Base Additive (MS / LS) = Make Dynamic Additive(base = the stance's base pose, additive = the locomotion)
      Legs, Pelvis = TwoWay(Layering_Legs / _Pelvis)(locomotion, overlay + MS additive x 1)
      Spine, Head  = TwoWay(Layering_Spine / _Head)(locomotion, overlay + MS additive x Spine_Add / Head_Add)
      Arm L, Arm R = TwoWay(Layering_Arm_X)(locomotion, overlay + LS additive x Arm_X_Add)
      layers, each a Layered Blend Per Bone: legs (thighs), pelvis (thighs left out), spine (depth 3), head, the arms in
      mesh space (weight Arm_X_MS) then in local space (Arm_X_LS), the fingers (Hand_L / _R).
    The overlay is one of several states (pose sheets): standing / moving / crouching frames, picked by OverlayIndex.
    Weights come from the sheets' own curves, sampled here into a table the anim instance blends the same way.
    A pose link feeds one input only: every pose used twice is saved (Save Cached Pose) and read through its own Use
    Cached Pose node (linking one evaluator to four inputs left three layers in the reference pose)."""
    AL = unreal.AnimationLibrary
    CURVES = [("Layering_Spine", 1.0), ("Layering_Head", 1.0), ("Layering_Arm_L", 1.0), ("Layering_Arm_R", 1.0), ("Layering_Spine_Add", 0.0),
              ("Layering_Head_Add", 0.0), ("Layering_Arm_L_Add", 0.0), ("Layering_Arm_R_Add", 0.0), ("Layering_Arm_L_LS", 0.0),
              ("Layering_Arm_R_LS", 0.0), ("Layering_Legs", 0.0), ("Layering_Pelvis", 0.0), ("Layering_Hand_L", 0.0), ("Layering_Hand_R", 0.0),
              ("Enable_HandIK_L", 0.0), ("Enable_HandIK_R", 0.0)]

    def curve(seq, name, t, default):
        try:
            if AL.does_curve_exist(seq, name, unreal.RawCurveTrackTypes.RCT_FLOAT):
                return float(AL.get_float_value_at_time(seq, name, float(t)))
        except Exception:
            pass
        return default

    def cache(src, name, y):
        s_ = new("AnimGraph", "NODE AnimGraphNode_SaveCachedPose", x0, y)
        if not GL.set_cached_pose_name(node_by_guid("AnimGraph", s_), f"{N}_{name}"):
            raise RuntimeError(f"could not name the cached pose {name}")
        link("AnimGraph", src, s_, "Pose")
        return s_

    def use(saved, x_, y):
        nid = GL.add_use_cached_pose(node_by_guid("AnimGraph", saved), int(x_), int(y))
        if not nid:
            raise RuntimeError("could not add a Use Cached Pose node")
        return nid

    def evaluator(path, t, x_, y):
        e = new("AnimGraph", "NODE AnimGraphNode_SequenceEvaluator", x_, y)
        set_struct("AnimGraph", e, f'(Sequence="{path}")')
        B.set_node_pin_value(abp_path, "AnimGraph", e, "ExplicitTime", str(t))
        return e

    def two(a_, b_, var, x_, y):
        t = new("AnimGraph", "NODE AnimGraphNode_TwoWayBlend", x_, y)
        link("AnimGraph", a_, t, "A")
        link("AnimGraph", b_, t, "B")
        bind("AnimGraph", t, "Alpha", var)
        return t

    def base_pose(x_, y):
        """The stance's base pose: the standing idle's first frame, the crouched one by CrouchAlpha (ALS: BasePose_N /
        BasePose_CLF)."""
        st = evaluator(copies[stance["idle"]].get_path_name(), 0.0, x_, y)
        return two(st, evaluator(copies[crouch["idle"]].get_path_name(), 0.0, x_, y + 150), "OverlayCrouchAlpha", x_ + 250, y) if crouch else st

    # the overlay states: per sheet stand -> move -> crouch, then the state by OverlayIndex. A weapon state has three of
    # those (ALS's Relaxed / Ready / Aiming, from the reference's layout), Aiming with its aim sweep added in mesh space
    states, table, poses, subs_mask, secondary, hik_r = o["states"], [], [], [], [], []
    hik_l = []
    over_table, over_mask = [], []
    held_off = {"l": [], "r": []}
    hik_ = o.get("hand_ik") or {}

    def cs_xf(seq, bone, t):
        """The bone's component-space transform in the sequence at t (its chain's local poses composed)."""
        xf = unreal.Transform()
        for b_ in reversed(hik_["chains"][bone]):
            xf = unreal.MathLibrary.compose_transforms(AL.get_bone_pose_for_time(seq, b_, float(t), False), xf)
        return xf

    def hand_offset(seq, t, from_bone, to_bone):
        """ALS's hand IK virtual bones in this frame ("VB RHS_ik_hand_l": ik_hand_l seen from the right hand; "VB
        LHS_ik_hand_r": ik_hand_r from the left): the target's location and rotation in the other hand's space, six
        values (x, y, z, pitch, yaw, roll). A sheet frame is a still pose, so the virtual bone is a constant per frame."""
        if not (hik_.get("chains") and from_bone in hik_["chains"] and to_bone in hik_["chains"]):
            return [0.0] * 6
        try:
            rel_ = unreal.MathLibrary.make_relative_transform(cs_xf(seq, to_bone, t), cs_xf(seq, from_bone, t))
            l_, r_ = rel_.translation, rel_.rotation.rotator()
            return [float(l_.x), float(l_.y), float(l_.z), float(r_.pitch), float(r_.yaw), float(r_.roll)]
        except Exception as e_:
            log.setdefault("warnings", []).append(f"hand IK offset {to_bone} from {from_bone} at {t}: {e_}")
            return [0.0] * 6
    any_subs = any(st_.get("subs") for st_ in states)

    def sheet_pose(anim, ts, x_, y):
        pose = two(evaluator(anim, ts[0], x_ - 600, y), evaluator(anim, ts[1], x_ - 600, y + 150), "OverlayMoveAlpha", x_ - 300, y)
        # (by the base pose's BasePose_CLF, as ALS: the overlay crouches with the crouch clip, not after it)
        return two(pose, evaluator(anim, ts[2], x_ - 600, y + 300), "OverlayCrouchAlpha", x_, y)

    def sweep_on(pose, sub, x_, y):
        if not sub.get("sweep"):
            return pose
        sw = new("AnimGraph", "NODE AnimGraphNode_SequenceEvaluator", x_ - 300, y + 450)
        set_struct("AnimGraph", sw, f'(Sequence="{sub["sweep"]}")')
        bind("AnimGraph", sw, "ExplicitTime", "AimSweepTime")
        if sub.get("sweep_crouch"):
            swc = new("AnimGraph", "NODE AnimGraphNode_SequenceEvaluator", x_ - 300, y + 600)
            set_struct("AnimGraph", swc, f'(Sequence="{sub["sweep_crouch"]}")')
            bind("AnimGraph", swc, "ExplicitTime", "AimSweepTime")
            sw = two(sw, swc, "OverlayCrouchAlpha", x_, y + 450)
        ap_ = new("AnimGraph", "NODE AnimGraphNode_ApplyMeshSpaceAdditive", x_ + 300, y)
        link("AnimGraph", pose, ap_, "Base")
        link("AnimGraph", sw, ap_, "Additive")
        return ap_

    for k, st_ in enumerate(states):
        seq = unreal.load_asset(st_["anim"])
        if not seq:
            raise RuntimeError(f"no overlay pose sheet {st_['anim']}")
        y = 3000 + 1500 * k
        subs = st_.get("subs") or {"Relaxed": {"times": st_["times"]}}
        relaxed = sheet_pose(st_["anim"], subs["Relaxed"]["times"], x0 - 1500, y)
        pose = relaxed
        mask = 0
        if "Ready" in subs:
            pose = two(pose, sheet_pose(st_["anim"], subs["Ready"]["times"], x0 - 1500, y + 450), "OverlayReadyAlpha", x0 - 1100, y)
            mask |= 1
        if "Aiming" in subs:
            aim = sweep_on(sheet_pose(st_["anim"], subs["Aiming"]["times"], x0 - 1500, y + 900), subs["Aiming"], x0 - 1500, y + 900)
            pose = two(pose, aim, "OverlayAimAlpha", x0 - 800, y)
            mask |= 2
        ovr = st_.get("override") or {}
        if ovr:
            # ALS OverlayOverrideState: Blend Poses by int over the state's pose and its override frames (1 mantling,
            # 2 rolling, 3 getting up), indexed by OverlayOverrideIndex (0 where the state has none)
            kids = [pose]
            for i_ in (1, 2, 3):
                o_ = ovr.get(str(i_))
                kids.append(evaluator(st_["anim"], o_["time"], x0 - 1100, y + 1350 + 150 * i_) if o_ else pose)
            obl = new("AnimGraph", "NODE AnimGraphNode_BlendListByInt", x0 - 650, y)
            onode = set_struct("AnimGraph", obl, '(BlendPose=((),(),(),()),BlendTime=(0.2,0.2,0.2,0.2))')
            if not GL.reconstruct_node(onode):
                raise RuntimeError("could not rebuild the override blend's pins")
            for j_, kd in enumerate(kids):
                if j_ > 0 and kd == pose:
                    continue
                link("AnimGraph", kd, obl, f"BlendPose_{j_}")
            bind("AnimGraph", obl, "ActiveChildIndex", "OverlayOverrideIndex")
            pose = obl
        omask = 0
        for i_ in (1, 2, 3):
            o_ = ovr.get(str(i_))
            if o_:
                omask |= 1 << (i_ - 1)
                over_table += [float(o_["curves"].get(c, curve(seq, c, o_["time"], d))) for c, d in CURVES]
            else:
                over_table += [0.0] * 16
        over_mask.append(omask)
        # where ALS's held object sits for this state ("VB LHS / RHS_ik_hand_gun"): ik_hand_gun from each hand, standing
        for side_, hand_ in (("l", hik_.get("hand")), ("r", hik_.get("other"))):
            xf_ = unreal.Transform()
            if hand_ and "ik_hand_gun" in (hik_.get("chains") or {}) and hand_ in hik_["chains"]:
                try:
                    t0_ = subs["Relaxed"]["times"][0]
                    xf_ = unreal.MathLibrary.make_relative_transform(cs_xf(seq, "ik_hand_gun", t0_), cs_xf(seq, hand_, t0_))
                except Exception as e_:
                    log.setdefault("warnings", []).append(f"held object offset {st_['name']} {side_}: {e_}")
            held_off[side_].append(xf_)
        poses.append(pose)
        subs_mask.append(mask)
        for kind in ("Relaxed", "Ready", "Aiming") if any_subs else ("Relaxed",):
            sub = subs.get(kind) or subs["Relaxed"]
            for t in sub["times"]:
                table += [curve(seq, c, t, d) for c, d in CURVES]
                hik_r += hand_offset(seq, t, hik_.get("hand"), hik_.get("target_r") or "")
                hik_l += hand_offset(seq, t, hik_.get("other"), hik_.get("target") or "")
            secondary.append(float(sub.get("secondary") if sub.get("secondary") is not None else 0.75))
        if not any_subs:
            secondary += [secondary[-1]] * 2
    if len(poses) > 1:
        bl = new("AnimGraph", "NODE AnimGraphNode_BlendListByInt", x0 - 600, 3000)
        node = set_struct("AnimGraph", bl, f'(BlendPose=({",".join("()" for _ in poses)}),BlendTime=({",".join("0.2" for _ in poses)}))')
        if not GL.reconstruct_node(node):
            raise RuntimeError("could not rebuild the overlay state blend's pins")
        for k, pz in enumerate(poses):
            link("AnimGraph", pz, bl, f"BlendPose_{k}")
        bind("AnimGraph", bl, "ActiveChildIndex", "OverlayIndex")
        over = bl
    else:
        over = poses[0]
    if o.get("secondary"):
        # ALS: every state adds ALS_N_SecondaryMotion (x 0.75; 0.5 aiming)
        sm = AG.add_sequence_player(abp_path, "AnimGraph", copies[o["secondary"]].get_path_name() if o["secondary"] in copies else o["secondary"], x0 - 600, 2700)
        set_struct("AnimGraph", sm, "(bLoopAnimation=True)")
        smn = new("AnimGraph", "NODE AnimGraphNode_ApplyAdditive", x0 - 300, 3000)
        link("AnimGraph", over, smn, "Base")
        link("AnimGraph", sm, smn, "Additive")
        bind("AnimGraph", smn, "Alpha", "SecondaryAlpha")
        over = smn
    used = lambda i: any(table[j] > 0.0 for j in range(i, len(table), 16))
    log["steps"].append(f"overlay sub-states: {[(s_['name'], sorted((s_.get('subs') or {}).keys())) for s_ in states if s_.get('subs')]}")

    loco_c = cache(loco, "Locomotion", 900)
    over_c = cache(over, "Overlay", 1100)
    add_c = {}
    for space, y in (("MS", 1300), ("LS", 1600)):
        mk = new("AnimGraph", "NODE AnimGraphNode_MakeDynamicAdditive", x0 - 300, y)
        set_struct("AnimGraph", mk, f"(bMeshSpaceAdditive={'True' if space == 'MS' else 'False'})")
        link("AnimGraph", base_pose(x0 - 900, y), mk, "Base")
        link("AnimGraph", use(loco_c, x0 - 600, y + 300), mk, "Additive")
        add_c[space] = cache(mk, f"BaseAdditive{space}", y)

    def part_pose(weight_var, add_var, space, y):
        src = use(over_c, x0 + 300, y)
        ap = new("AnimGraph", "NODE AnimGraphNode_ApplyMeshSpaceAdditive" if space == "MS" else "NODE AnimGraphNode_ApplyAdditive", x0 + 600, y)
        link("AnimGraph", src, ap, "Base")
        link("AnimGraph", use(add_c[space], x0 + 300, y + 100), ap, "Additive")
        if isinstance(add_var, str):
            bind("AnimGraph", ap, "Alpha", add_var)  # a number: the pin's own default, 1
        return two(use(loco_c, x0 + 600, y - 100), ap, weight_var, x0 + 900, y)

    def layered(base, rows, mesh_space, x_, y):
        """rows: [(pose node, [(bone, depth)], weight variable or None)]"""
        lb = new("AnimGraph", "NODE AnimGraphNode_LayeredBoneBlend", x_, y)
        layers = ",".join("(BranchFilters=(" + ",".join(f'(BoneName="{b_}",BlendDepth={d})' for b_, d in bs) + "))" for _, bs, _ in rows)
        node = set_struct("AnimGraph", lb, f'(LayerSetup=({layers}),BlendPoses=({",".join("()" for _ in rows)}),'
                                           f'BlendWeights=({",".join("1.0" for _ in rows)}),'
                                           f'bMeshSpaceRotationBlend={"True" if mesh_space else "False"},CurveBlendOption=UseBasePose)')
        if len(rows) > 1 and not GL.reconstruct_node(node):
            raise RuntimeError("could not rebuild the layered blend's pins")
        link("AnimGraph", base, lb, "BasePose")
        for i, (pose, _, wvar) in enumerate(rows):
            link("AnimGraph", pose, lb, f"BlendPoses_{i}")
            if wvar:
                bind("AnimGraph", lb, f"BlendWeights_{i}", wvar)
        return lb

    bones = dict((v, b_) for v, b_ in o["parts"])
    legs_ = [b_ for b_ in o.get("legs", []) if b_]
    rows, y = [], 2000
    # a part every state leaves to the locomotion (its curve is 0 on every sheet) gets no branch
    if legs_ and used(10):
        rows.append((part_pose("LayerLegs", 1.0, "MS", y), [(b_, 0) for b_ in legs_], None))
        y += 300
    if o.get("pelvis") and used(11):
        rows.append((part_pose("LayerPelvis", 1.0, "MS", y), [(o["pelvis"], 0)] + [(b_, -1) for b_ in legs_], None))
        y += 300
    if bones.get("LayerSpine") and used(0):
        rows.append((part_pose("LayerSpine", "LayerSpineAdd", "MS", y), [(bones["LayerSpine"], 3)], None))
        y += 300
    if bones.get("LayerHead") and used(1):
        rows.append((part_pose("LayerHead", "LayerHeadAdd", "MS", y), [(bones["LayerHead"], 0)], None))
        y += 300
    arm_c = {}
    for side, idx in (("L", 2), ("R", 3)):
        if bones.get(f"LayerArm{side}") and used(idx):
            arm_c[side] = cache(part_pose(f"LayerArm{side}", f"LayerArm{side}Add", "LS", y), f"Arm{side}", y)
            rows.append((use(arm_c[side], x0 + 1000, y + 150), [(bones[f"LayerArm{side}"], 1)], f"LayerArm{side}MS"))
            y += 300
    if not rows:
        raise RuntimeError("the overlay sheets' curves leave every part to the locomotion")
    out = layered(use(loco_c, x0 + 900, 1700), rows, True, x0 + 1300, 1700)
    ls_rows = [(use(arm_c[side], x0 + 1000, y + 300 * k), [(bones[f"LayerArm{side}"], 1)], f"LayerArm{side}LS")
               for k, (side, idx) in enumerate((("L", 8), ("R", 9))) if side in arm_c and used(idx)]
    if ls_rows:
        out = layered(out, ls_rows, False, x0 + 1600, 1700)
    y += 600
    # the fingers straight from the overlay (Hand_L / Hand_R), and the hand IK helpers with them when hand IK is built
    hand_rows = [(use(over_c, x0 + 1000, y + 200 * k), [(b_, 0) for b_ in o["fingers"][side]], f"LayerHand{side}")
                 for k, (side, idx) in enumerate((("L", 12), ("R", 13))) if (o.get("fingers") or {}).get(side) and used(idx)]
    hik = o.get("hand_ik") if used(14) else None
    if hik:
        hand_rows.append((use(over_c, x0 + 1000, y + 400), [(hik["root"], 0)], None))
    if hand_rows:
        out = layered(out, hand_rows, False, x0 + 1900, 1700)
    log["steps"].append(f"layering: states {[s_['name'] for s_ in states]}; branches {[r[1][0][0] for r in rows]} mesh space, "
                        f"{[r[1][0][0] for r in ls_rows]} local space, hands {[r[1][0][0] for r in hand_rows]}; hand IK {bool(hik)}")
    vals_ = {"overlay_layer_table": [float(v) for v in table], "overlay_names": [unreal.Name(s_.get("reference_name") or s_["name"]) for s_ in states],
             "overlay_secondary": secondary}
    if any_subs:
        vals_["overlay_subs"] = subs_mask
    if hik_.get("chains") and "ik_hand_gun" in hik_["chains"]:
        vals_["overlay_held_offset_l"], vals_["overlay_held_offset_r"] = held_off["l"], held_off["r"]
    if any(over_mask):
        vals_["overlay_override_table"] = over_table
        vals_["overlay_override_mask"] = over_mask
    if hik and hik.get("target_r") and used(15):
        vals_["overlay_hand_ikr"] = [float(v) for v in hik_r]
        hik = dict(hik, right=True)
    if hik and "ik_hand_l" in (hik.get("chains") or {}):
        vals_["overlay_hand_ikl"] = [float(v) for v in hik_l]
        hik = dict(hik, left_vb=True)
    return out, vals_, hik


LAYER_VALUES, HAND_IK = {}, None
if "OVERLAY" in chain:
    k_ = chain.index("OVERLAY")
    head, tail = chain[:k_], chain[k_ + 1:]
    for a_, b_ in zip(head, head[1:]):
        link("AnimGraph", a_, b_, CHAIN_PIN.get(b_) or ("Base" if b_ in (LAND_NODE, LEAN_NODE, ACCEL_NODE) else None))
    out_, LAYER_VALUES, HAND_IK = build_layering(head[-1], PL["overlay"], 0)
    chain = [out_] + tail
if HAND_IK:
    # ALS HandIK (TwoBoneIK hand_l -> "VB RHS_ik_hand_l"): without virtual bones, ik_hand_gun is copied onto the right
    # hand, ik_hand_l (its child, posed by the overlay through the layer above) is then where the left hand belongs
    h = HAND_IK
    slot = chain.index("HANDIK")

    def vb_ik(hand, other, elbow, alpha, offset, rotation, x_):
        """ALS's TwoBoneIK to a virtual bone (bTakeRotationFromEffectorSpace on): the hand to the other hand plus the
        sheet's offset, its rotation the other hand's, then the sheet's relative rotation added in the hand's own space:
        together the virtual bone's transform. (Aiming at the raw ik_hand_l bone, which turns and the aim offset move
        apart from the hands, let the left hand leave a held box by up to 18 cm while turning: manual test 2026-11-17)"""
        ik_ = new("AnimGraph", "NODE AnimGraphNode_TwoBoneIK", x_, -900)
        set_struct("AnimGraph", ik_, f'(IKBone=(BoneName="{hand}"),EffectorLocationSpace=BCS_BoneSpace,'
                                     f'EffectorTarget=(bUseSocket=False,BoneReference=(BoneName="{other}")),bTakeRotationFromEffectorSpace=True,'
                                     f'JointTargetLocationSpace=BCS_BoneSpace,JointTarget=(bUseSocket=False,BoneReference=(BoneName="{elbow}")))')
        bind("AnimGraph", ik_, "Alpha", alpha)
        bind("AnimGraph", ik_, "EffectorLocation", offset)
        rot_ = new("AnimGraph", "NODE AnimGraphNode_ModifyBone", x_ + 250, -900)
        set_struct("AnimGraph", rot_, f'(BoneToModify=(BoneName="{hand}"),TranslationMode=BMM_Ignore,RotationMode=BMM_Additive,'
                                      'RotationSpace=BCS_BoneSpace,ScaleMode=BMM_Ignore)')
        bind("AnimGraph", rot_, "Rotation", rotation)
        bind("AnimGraph", rot_, "Alpha", alpha)
        return [ik_, rot_]

    if h.get("left_vb"):
        nodes_ = vb_ik(h["hand"], h["other"], h["elbow"], "HandIKAlphaL", "HandIKLOffset", "HandIKLRotation", 0)
        log["steps"].append(f"hand IK: {h['hand']} to {h['other']} + the sheet's ik_hand_l offset and rotation (ALS VB RHS_ik_hand_l)")
    else:
        # (no ik_hand_l chain: the old way, ik_hand_gun copied onto the right hand)
        cb = new("AnimGraph", "NODE AnimGraphNode_CopyBone", 0, -900)
        set_struct("AnimGraph", cb, f'(SourceBone=(BoneName="{h["other"]}"),TargetBone=(BoneName="{h["gun"]}"),bCopyTranslation=True,bCopyRotation=True,'
                                    'bCopyScale=False,ControlSpace=BCS_ComponentSpace)')
        ikn = new("AnimGraph", "NODE AnimGraphNode_TwoBoneIK", 300, -900)
        set_struct("AnimGraph", ikn, f'(IKBone=(BoneName="{h["hand"]}"),EffectorLocationSpace=BCS_BoneSpace,'
                                     f'EffectorTarget=(bUseSocket=False,BoneReference=(BoneName="{h["target"]}")),bTakeRotationFromEffectorSpace=True,'
                                     f'JointTargetLocationSpace=BCS_BoneSpace,JointTarget=(bUseSocket=False,BoneReference=(BoneName="{h["elbow"]}")))')
        bind("AnimGraph", ikn, "Alpha", "HandIKAlphaL")
        nodes_ = [cb, ikn]
        log["steps"].append(f"hand IK: {h['hand']} to {h['target']} (carried by {h['gun']} on {h['other']})")
    chain[slot:slot + 1] = nodes_
    if h.get("right"):
        # ALS's second TwoBoneIK, after the left hand's: hand_r to "VB LHS_ik_hand_r", i.e. the left hand (where it is
        # now) plus the sheet's offset of ik_hand_r from it (HandIKROffset, blended per frame like the layer values)
        rnodes_ = vb_ik(h["other"], h["hand"], h["elbow_r"], "HandIKAlphaR", "HandIKROffset", "HandIKRRotation", 600)
        chain[slot + len(nodes_):slot + len(nodes_)] = rnodes_
        log["steps"].append(f"hand IK: {h['other']} to {h['hand']} + the sheet's {h['target_r']} offset")
chain = [n_ for n_ in chain if n_ != "HANDIK"]
for a_, b_ in zip(chain, chain[1:]):
    link("AnimGraph", a_, b_, CHAIN_PIN.get(b_) or ("Base" if b_ in (LAND_NODE, LEAN_NODE, ACCEL_NODE) else None))
mont = PL.get("montages") or {}
if "GetUpFront" in mont:
    # ALS Ragdoll State, after everything: Blend Out Pose (the snapshot saved as the ragdoll ended, fading into the
    # get-up), and In Ragdoll (the flail, which the ragdoll's motors are driven toward) over it
    snap = new("AnimGraph", "NODE AnimGraphNode_PoseSnapshot", x + 250, 400)
    set_struct("AnimGraph", snap, '(SnapshotName="RagdollPose")')
    # SnapshotName is a pin shown by default: the pin's default (None) wins over the struct at compile, and the node
    # then outputs the reference pose (seen in PIE: the body stood up in one frame as the ragdoll ended)
    if not B.set_node_pin_value(abp_path, "AnimGraph", snap, "SnapshotName", "RagdollPose"):
        raise RuntimeError("could not set the pose snapshot's name")
    out_blend = new("AnimGraph", "NODE AnimGraphNode_TwoWayBlend", x + 500, 0)
    link("AnimGraph", chain[-1], out_blend, "A")
    link("AnimGraph", snap, out_blend, "B")
    bind("AnimGraph", out_blend, "Alpha", "RagdollBlend")
    chain.append(out_blend)
    if PL.get("flail"):
        fl = AG.add_sequence_player(abp_path, "AnimGraph", copies[PL["flail"]].get_path_name(), x + 500, 400)
        set_struct("AnimGraph", fl, "(bLoopAnimation=True)")
        bind("AnimGraph", fl, "PlayRate", "FlailRate")
        fl_blend = new("AnimGraph", "NODE AnimGraphNode_TwoWayBlend", x + 750, 0)
        link("AnimGraph", out_blend, fl_blend, "A")
        link("AnimGraph", fl, fl_blend, "B")
        bind("AnimGraph", fl_blend, "Alpha", "RagdollFlailAlpha")
        chain.append(fl_blend)
if not AG.connect_to_output_pose(abp_path, "AnimGraph", chain[-1], "Pose"):
    raise RuntimeError("could not connect the chain to the output pose")
log["steps"].append(f"AnimGraph chain: {len(chain)} nodes")

# 3e. class defaults (configuration from the pack)
unreal.BlueprintEditorLibrary.compile_blueprint(abp)
cdo = unreal.get_default_object(abp.generated_class())
sp = PL["speeds"]
# ALS's (N) Stop without stop clips (Pre-Stop holds the pose, the foot that is down locks) where the pack has none and
# the IK feet to lock exist
cfg_stop = {"stop_hold": bool(PL.get("ik")) and not stops and not (PL.get("plants") or {})}
cfg = {"animated_walk_speed": sp.get("walk", 0.0), "animated_run_speed": sp.get("run", 0.0), "animated_sprint_speed": sp.get("sprint", 0.0),
       "animated_crouch_speed": PL.get("crouch_speed") or 0.0,
       "dir_speed_walk": (PL.get("dir_speed") or {}).get("walk", [1.0] * 4), "dir_speed_run": (PL.get("dir_speed") or {}).get("run", [1.0] * 4), "root_bone": PL["root"], "foot_height": PL["foot_height"],
       "num_spine_bones": max(1, len(PL["spine"])),
       # calibrated on ALS's own character: its start leans the torso 28 deg past standing (peak 35); a 10-degree lean gave
       # ours 13 and 40 gave 20 (the lean follows the real acceleration, so it is gone at cruise speed)
       # (with the pelvis share below the same torso tilt needs less: a pelvis rotation tilts the whole body by its full
       # angle, the spine bend tilted it by ~0.6 of it: 55 -> 39 forward, 22 -> 16 sideways)
       "lean_degrees": 0.0 if lean_bs else 39.0,
       # sideways, also calibrated on ALS: it leans ~8 deg into a 90-degree bend at run speed; 55 (the forward value) gave 12.
       # Both 0 when the pack's lean poses drive a lean blend space (ALS's own way)
       # Saturated (a hard turn), ALS's lean poses tilt the torso ~13 deg; 37 tilted GASP's 20-22 at full lean and its
       # bends banked twice as far as ALS. 22 saturates at ALS's tilt (37 had matched ALS's 8 deg in an unsaturated bend)
       "lean_degrees_side": 0.0 if lean_bs else 16.0,
       # ALS's lean poses bank the whole body (hips roll 2-5 deg in a turn, shoulders follow): 0.6 of the procedural
       # lean on the pelvis, the rest on the spine
       "lean_pelvis_share": 0.6 if not lean_bs and PL.get("ik") else 0.0,
       "land_duration": min(0.8, max(0.1, (PL.get("land") or {}).get("length", 0.6) - (PL.get("land") or {}).get("start", 0.0))),
       "land_clip_start": (PL.get("land") or {}).get("start", 0.0), "num_head_bones": len(PL.get("head_bones", []))}
if PL.get("ik"):
    cfg["ik_foot_bone_l"], cfg["ik_foot_bone_r"] = PL["ik"]["l"]["ik"], PL["ik"]["r"]["ik"]
# the turn montage's blend-in: no longer than the turn clips' rotation onset (time to 10 % of their turn), at most ALS's 0.2 s
onsets = []
for k, path in stance.get("turns", {}).items():
    t_, v_ = AL.get_float_keys(copies[path], "RotationAmount")
    tot = sum(abs(x) for x in v_) or 1.0
    acc = 0.0
    for tt, x in zip(t_, v_):
        acc += abs(x)
        if acc >= 0.1 * tot:
            onsets.append(tt)
            break
cfg["turn_blend_in_time"] = round(max(0.0, min([0.2] + onsets)), 3)
tp = PL.get("transitions") or {}
if tp and PL.get("idle_feet"):
    cfg["transition_l"], cfg["transition_r"] = copies[tp["L"]], copies[tp["R"]]
    cfg["idle_foot_target_l"] = unreal.Vector(*PL["idle_feet"]["l"])
    cfg["idle_foot_target_r"] = unreal.Vector(*PL["idle_feet"]["r"])
    cfg["dynamic_transition_threshold"] = PL["transition_threshold"]
    # the stop state's length as played (from 0.4 s at 1.5x, below), so no transition fires during a stop
    cfg["stop_settle_time"] = max([0.0] + [max(0.0, copies[p_].get_play_length() - 0.4) / 1.5 for p_ in (PL.get("stops") or {}).values()])
for k, path in stance.get("turns", {}).items():
    cfg[{"TurnLeft90": "turn_left90", "TurnRight90": "turn_right90", "TurnLeft180": "turn_left180", "TurnRight180": "turn_right180"}[k]] = copies[path]
if crouch:
    for k, path in crouch.get("turns", {}).items():
        if k in ("TurnLeft90", "TurnRight90"):
            cfg["crouch_turn_left90" if k == "TurnLeft90" else "crouch_turn_right90"] = copies[path]
sc = PL.get("stance_changes") or {}
if sc.get("down"):
    cfg["stand_to_crouch"] = copies[sc["down"]]
if sc.get("up"):
    cfg["crouch_to_stand"] = copies[sc["up"]]
if ac:
    cfg["accel_duration"] = round(min(copies[v].get_play_length() for v in ac.values()), 3)
if LS:
    cfg["sweep_look"] = True
if PL.get("rotates"):
    cfg["rotate_left"], cfg["rotate_right"] = copies[PL["rotates"]["L"]], copies[PL["rotates"]["R"]]
if PL.get("rotates_crouch"):
    # ALS (CLF) Rotate Left / Right
    cfg["crouch_rotate_left"], cfg["crouch_rotate_right"] = copies[PL["rotates_crouch"]["L"]], copies[PL["rotates_crouch"]["R"]]
    log["steps"].append(f"crouch rotate in place: {PL['rotates_crouch']}")
if AD:
    cfg.update({"air_detail": True, "jump_start_length": float(AD["length"]), "jump_walk_start_time": 0.12 if AD.get("paired") else 0.0,
                "land_full_length": float(AD.get("land_length") or 0.0), "land_move_length": float(AD.get("land_add_length") or 0.0),
                # ALS's curve assets LandPredictionBlend (hit time 0..1, step 0.05) and LeanInAirAmount (fall speed -2000..2000, step 100)
                "land_prediction_keys": [1, 0.9, 0.805, 0.715, 0.632, 0.553, 0.48, 0.413, 0.35, 0.294, 0.242, 0.195, 0.154, 0.117, 0.086, 0.059,
                                         0.038, 0.021, 0.009, 0.002, 0],
                "lean_in_air_keys": [-1.017, -1.031, -1.033, -1.022, -0.998, -0.96, -0.906, -0.837, -0.749, -0.626, -0.474, -0.299, -0.109,
                                     0.087, 0.283, 0.469, 0.64, 0.786, 0.9, 0.974] + [1.0] * 21})
if PL.get("overlay"):
    cfg["overlay_alpha"] = 1.0
    cfg.update(LAYER_VALUES)
cfg.update(cfg_stop)
if cfg_stop["stop_hold"]:
    log["steps"].append("stop: ALS's Pre-Stop hold + the down foot locked (no stop clips)")
for k, v in cfg.items():
    cdo.set_editor_property(k, unreal.Name(v) if k in ("root_bone", "ik_foot_bone_l", "ik_foot_bone_r") else v)
res = B.compile_blueprint(abp_path)
if not res.success:
    # a graph that does not compile plays the reference pose and every PIE gait check then fails confusingly
    raise RuntimeError(f"ABP does not compile: {list(res.errors)}")
EA.save_asset(abp_path, only_if_is_dirty=False)
# montages for the character's actions (ALS: roll, mantles, get-ups), on the graph's slot
log["montages"] = {}
for key, path in mont.items():
    name = f"AM_{N}_{key}"
    guard(f"{F}/{name}")
    mf = unreal.AnimMontageFactory()
    mf.set_editor_property("source_animation", copies[path])
    mf.set_editor_property("target_skeleton", skeleton)
    m = unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, F, unreal.AnimMontage, mf)
    if not m:
        raise RuntimeError(f"could not create the montage {name}")
    # a get-up starts under the ragdoll's saved pose, which does the blending in: ALS's get-up montages blend in over 0 s
    # (0.2 s would show the standing idle through the snapshot's fade)
    for prop, t in (("blend_in", 0.0 if key.startswith("GetUp") else 0.2), ("blend_out", 0.3 if key.startswith("GetUp") else 0.2)):
        ab = m.get_editor_property(prop)
        ab.set_editor_property("blend_time", t)
        m.set_editor_property(prop, ab)
    EA.save_asset(f"{F}/{name}", only_if_is_dirty=False)
    log["montages"][key] = {"length": round(m.get_play_length(), 3), "root_motion": bool(copies[path].get_editor_property("enable_root_motion")),
                            "slots": [str(t.get_editor_property("slot_name")) for t in m.get_editor_property("slot_anim_tracks")]}
log["config"] = {k: (v.get_name() if hasattr(v, "get_name") else v) for k, v in cfg.items()}
log["abp"] = abp_path
log["abp_class"] = f"{abp_path}.{abp_name}_C"
print(json.dumps(log, default=str))
