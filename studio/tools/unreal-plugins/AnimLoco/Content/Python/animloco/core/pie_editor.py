# Runs INSIDE the editor. PIE acceptance driver: MODE "start" opens the level, begins PIE and registers a
# per-frame callback that pushes movement input on the player pawn and records the world position of the
# tracked bones; "poll" returns what was recorded; "stop" takes a screenshot and ends PIE.
# pie_test.py prepends PARAMS = {...} and MODE = "...". Nothing is saved.
import json, os, time
import unreal

ST = unreal.__dict__.setdefault("_anim_build_pie", {})


def game_world():
    return unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()


def enum_value(cur, val):
    """Blueprint enums take their members by upper-case name ("Rifle" -> Enum_OverlayPose.RIFLE); numbers and flags
    given as text take the property's type ("0" -> 0.0 for a float)."""
    if isinstance(val, str) and isinstance(cur, unreal.StructBase) and val.startswith("("):
        # a struct as its export text, e.g. GASPALS' CharacterInputState=(WantsToSprint_1_...=True,...)
        out = cur.copy()
        out.import_text(val)
        return out
    if isinstance(val, str) and isinstance(cur, unreal.EnumBase):
        return getattr(type(cur), val.upper())
    if isinstance(val, str) and isinstance(cur, bool):
        return val.lower() in ("1", "true", "yes")
    if isinstance(val, str) and isinstance(cur, (int, float)):
        return type(cur)(float(val))
    return val


def pawn_defaults(restore):
    """pawn_default: [class path, property, value] set on the class default before PIE (the spawned pawn copies it)
    and put back after. In memory only: GASPALS' OverlayPose is editable on the default, not on an instance."""
    out = []
    for i, (cpath, prop, val) in enumerate(ST["params"].get("pawn_default", [])):
        cdo = unreal.get_default_object(unreal.load_object(None, cpath))
        if restore:
            if i in ST.get("defaults_was", {}):
                cdo.set_editor_property(prop, ST["defaults_was"][i])
        else:
            cur = cdo.get_editor_property(prop)
            ST.setdefault("defaults_was", {})[i] = cur
            cdo.set_editor_property(prop, enum_value(cur, val))
        out.append(f"{cpath} {prop} = {cdo.get_editor_property(prop)}")
    ST.setdefault("setup_log", []).extend(out)


def apply_modes(pawn):
    """ALS-style characters (ALS-Community's ALSBaseCharacter, AnimBuildALSCharacter): rotation mode and gait.
    ALS-Community's enums reach Python as ALS_Gait / ALS_RotationMode (ALSGait is its struct wrapper)."""
    rm, gait = ST["params"].get("rotation_mode"), ST["params"].get("gait")
    # the reference in an overlay state (ALS-Community: Default, Box, Rifle ...), to compare a layered build against
    ov = ST["params"].get("overlay_state")
    if ov and hasattr(pawn, "set_overlay_state") and hasattr(unreal, "ALS_OverlayState") and not ST.get("overlay_set"):
        v = getattr(unreal.ALS_OverlayState, ov.upper(), None)
        for args in ((v,), (v, True)):
            try:
                if v is not None:
                    pawn.set_overlay_state(*args)
                    ST["overlay_set"] = str(v)
                    break
            except Exception:
                pass
    # a build's own overlay states: by name, through its anim instance (AnimBuildALSAnimInstance.overlay_names)
    if ov and not ST.get("overlay_set"):
        try:
            ai_ = pawn.get_component_by_class(unreal.SkeletalMeshComponent).get_anim_instance()
            names = [str(n_).lower().replace(" ", "") for n_ in ai_.get_editor_property("overlay_names")]
            want_ = ov.lower().replace(" ", "").replace("_", "")
            names = [n_.replace("_", "") for n_ in names]
            if want_ in names:
                if hasattr(pawn, "set_overlay_index"):
                    pawn.set_overlay_index(names.index(want_))
                else:
                    ai_.set_overlay_index(names.index(want_))
                ST["overlay_set"] = ov
        except Exception:
            pass
    for prefix in ("ALS_", "AnimBuild"):
        if rm and hasattr(pawn, "set_rotation_mode") and hasattr(unreal, prefix + "RotationMode"):
            v = getattr(getattr(unreal, prefix + "RotationMode"), rm.upper(), None)
            if v is not None:
                try:
                    pawn.set_rotation_mode(v)
                    ST["mode_set"] = str(v)
                except Exception:
                    try:
                        pawn.set_rotation_mode(v, True)
                        ST["mode_set"] = str(v)
                    except Exception:
                        pass
        if gait and hasattr(pawn, "set_desired_gait") and hasattr(unreal, prefix + "Gait"):
            v = getattr(getattr(unreal, prefix + "Gait"), gait.upper(), None)
            if v is not None:
                try:
                    pawn.set_desired_gait(v)
                    ST["gait_set"] = str(v)
                except Exception:
                    pass


def capture(w, pawn, el, rec):
    """Transition capture (pie_test.py --capture): a fixed side camera follows the pawn, and around every action switch
    (scripted: input start / stop, camera steps, jump presses, rotation-mode switch; detected: take-off, landing,
    turn-in-place start and end) HighResShot frames are taken at fixed offsets. Run under slomo, so a frame's delay
    is a small share of the motion."""
    C = ST["params"]["capture"]
    cam = ST.get("cam")
    if cam is None:
        # Python cannot spawn into the PIE world: the level carries a CameraActor (levels/add_capture_cam_editor.py)
        cams = unreal.GameplayStatics.get_all_actors_of_class(w, unreal.CameraActor)
        if not cams:
            raise RuntimeError("no CameraActor in the level: run levels/add_capture_cam_editor.py on it")
        cam = cams[0]
        cam.root_component.set_mobility(unreal.ComponentMobility.MOVABLE)
        ST["cam"] = cam
        unreal.SystemLibrary.execute_console_command(w, f"slomo {C['slomo']}")
        pc = unreal.GameplayStatics.get_player_controller(w, 0)
        pc.set_view_target_with_blend(cam, 0.0)
    p = pawn.get_actor_location()
    off = C["offset"]
    eye = unreal.Vector(p.x + off[0], p.y + off[1], p.z + off[2])
    cam.set_actor_location_and_rotation(eye, unreal.MathLibrary.find_look_at_rotation(eye, unreal.Vector(p.x, p.y, p.z - 20)), False, True)
    # events detected from the motion
    if len(rec) >= 2:
        a, b = rec[-2], rec[-1]
        ev = []
        if b.get("falling") and not a.get("falling"):
            ev.append("takeoff")
        if a.get("falling") and not b.get("falling"):
            ev.append("landing")
        # yaw rate over the last 0.1 s of game time: per frame under slomo it is noise
        a0 = next((r for r in reversed(rec) if b["t"] - r["t"] >= 0.1), rec[0])
        dt_ = max(b["t"] - a0["t"], 1e-3)
        yr = abs((b["yaw"] - a0["yaw"] + 540) % 360 - 180) / dt_
        turning = yr > 25.0 and b["speed"] < 20
        if turning and not ST.get("turning"):
            ev.append("turn_start")
        if ST.get("turning") and yr < 3.0 and b["speed"] < 20:
            ST["still"] = ST.get("still", 0) + 1
            if ST["still"] >= 3:
                ev.append("turn_end")
                ST["turning"] = False
        elif turning:
            ST["turning"], ST["still"] = True, 0
        for e in ev:
            n = ST.setdefault("evcount", {}).get(e, 0) + 1
            ST["evcount"][e] = n
            for k, o in enumerate(C["after"]):
                ST.setdefault("pending", []).append([el + o, f"{e}{n}_{k}"])
    due = [x for x in ST.get("pending", []) if el >= x[0]]
    if due:
        te, name = due[0]
        ST["pending"].remove(due[0])
        unreal.SystemLibrary.execute_console_command(w, f"HighResShot 1280x720 filename={C['prefix']}_{name}")
        ST.setdefault("shots", []).append([round(el, 3), name])


def tick(dt):
    w = game_world()
    if not w:
        return
    pc = unreal.GameplayStatics.get_player_controller(w, 0)
    pawn = pc.get_controlled_pawn() if pc else None
    if not pawn:
        return
    t = unreal.GameplayStatics.get_time_seconds(w)
    if ST.get("t0") is None:
        ST["t0"] = t
        if ST["params"].get("strafe"):
            # lock facing: rotate with the (fixed) controller yaw instead of toward the movement
            cmc = pawn.get_component_by_class(unreal.CharacterMovementComponent)
            if cmc:
                cmc.set_editor_property("orient_rotation_to_movement", False)
                cmc.set_editor_property("use_controller_desired_rotation", True)
            pc.set_control_rotation(unreal.Rotator(roll=0, pitch=0, yaw=0))
        if ST["params"].get("rotation_mode") or ST["params"].get("gait"):
            pc.set_control_rotation(unreal.Rotator(roll=0, pitch=0, yaw=pawn.get_actor_rotation().yaw))
            apply_modes(pawn)
    el = t - ST["t0"]
    seen_view = pc.get_control_rotation().yaw  # the view the character turned against this frame, before the script moves it
    if ST["params"].get("aim_yaw") is not None and el >= ST["params"].get("aim_start", 0.0) and not ST.get("aim_on"):
        # ALS aiming from aim_start on: the view looks aim_yaw off the route (forward = +X), the body faces the movement
        ST["aim_on"] = True
        if not ST["params"].get("aim_input"):
            ai0 = pawn.get_component_by_class(unreal.SkeletalMeshComponent).get_anim_instance()
            for prop in ("aim", "b_aim"):
                try:
                    ai0.set_editor_property(prop, True)
                    break
                except Exception:
                    pass
        if not ST["params"].get("aim_steps"):
            pc.set_control_rotation(unreal.Rotator(roll=0, pitch=float(ST["params"].get("aim_pitch") or 0.0), yaw=ST["params"]["aim_yaw"]))
    if ST["params"].get("aim_steps"):
        # [t, yaw off the body at the first step, deg/s (0 = at once)]: the view turns like a mouse, from the latest
        # step on; the first step may come before aim_start (look, then press aim, as a player does)
        step = [s for s in ST["params"]["aim_steps"] if el >= s[0]]
        if step:
            ST.setdefault("aim_base", pawn.get_actor_rotation().yaw)
            _, rel, rate = step[-1]
            cur = pc.get_control_rotation().yaw
            gap = (ST["aim_base"] + rel - cur + 540) % 360 - 180
            move = gap if rate <= 0 else max(-rate * dt, min(rate * dt, gap))
            pc.set_control_rotation(unreal.Rotator(roll=0, pitch=0, yaw=cur + move))
    if ST.get("aim_on") and ST["params"].get("aim_end") is not None and el >= ST["params"]["aim_end"]:
        ST["aim_on"] = False  # the aim key let go (--aim-end)
    if ST.get("aim_on") and ST["params"].get("aim_input") and hasattr(pawn, "inject_input"):
        # the aim key held through the player's input (AnimBuildCharacter): the body turns to the view as by hand
        pawn.inject_input("Aim", unreal.Vector(1, 0, 0))
    # key presses on the player controller (AnimBuildCharacter.PressKey): down at t, up 0.1 s later
    tk_hold = {i: k[2] for i, k in enumerate(ST["params"].get("keys", [])) if len(k) > 2}
    for i, (tk, key) in enumerate(k[:2] for k in ST["params"].get("keys", [])):
        held = ST.setdefault("keys_held", {})
        # [t, key] or [t, key, seconds held]; on the controller, so a reference character takes it too
        hold = tk_hold.get(i, 0.1)
        if el >= tk and i not in held:
            held[i] = el
            ST.setdefault("setup_log", []).append(f"key {key} down: {unreal.AnimBuildCharacter.press_key_on(pc, key, True)}")
        elif held.get(i) is not None and el >= held[i] + hold:
            unreal.AnimBuildCharacter.press_key_on(pc, key, False)
            held[i] = None
    # reference characters (GASPALS): set pawn properties and call its functions once, at a given time
    for i, (ts, prop, val, call) in enumerate(ST["params"].get("pawn_setup", [])):
        if el >= ts and i not in ST.setdefault("setup_done", set()):
            ST["setup_done"].add(i)
            try:
                if prop:
                    # a Blueprint variable that is not instance-editable refuses this: use pawn_default instead
                    pawn.set_editor_property(prop, enum_value(pawn.get_editor_property(prop), val))
                if call:
                    pawn.call_method(call)
                ST.setdefault("setup_log", []).append(f"{prop}={val} {call}: ok")
            except Exception as e:  # recorded, the judge reports it
                ST.setdefault("setup_log", []).append(f"{prop}={val} {call}: {e}")
    # overlay switches: [t, AnimSequence path, time, idle variant path or None, its time]: the anim instance's
    # OverlayPose / OverlayPoseIdle (crossfaded by the node)
    for i, (ts, apath, at, *idle) in enumerate(ST["params"].get("overlay_switch", [])):
        if el >= ts and i not in ST.setdefault("switched", set()):
            ST["switched"].add(i)
            ai_ = pawn.get_component_by_class(unreal.SkeletalMeshComponent).get_anim_instance()
            ai_.set_editor_property("overlay_pose", unreal.load_asset(apath.split(".")[0]))
            ai_.set_editor_property("overlay_pose_time", float(at))
            if idle:
                ai_.set_editor_property("overlay_pose_idle", unreal.load_asset(idle[0].split(".")[0]) if idle[0] else None)
                ai_.set_editor_property("overlay_pose_idle_time", float(idle[1]))
    # continuous camera sweeps: [[t0, t1, yaw0, yaw1], ...] (a mouse turning the camera)
    for t0_, t1_, y0, y1 in ST["params"].get("aim_ramps", []):
        if t0_ <= el <= t1_:
            pc.set_control_rotation(unreal.Rotator(roll=0, pitch=0, yaw=y0 + (y1 - y0) * (el - t0_) / max(t1_ - t0_, 1e-3)))
    # rotation-mode switches mid-route: [[t, "looking_direction"], ...] (the Tab key)
    for i, (tm, mode) in enumerate(ST["params"].get("mode_switches", [])):
        if el >= tm and i not in ST.setdefault("switched", set()):
            ST["switched"].add(i)
            ST["params"]["rotation_mode"] = mode
            apply_modes(pawn)
    # control yaw steps: [[t, yaw], ...] (turn in place: the camera turns, the standing character follows)
    for i, (ty, yaw) in enumerate(ST["params"].get("aim_yaws", [])):
        if el >= ty and i not in ST.setdefault("aimed", set()):
            ST["aimed"].add(i)
            pc.set_control_rotation(unreal.Rotator(roll=0, pitch=0, yaw=yaw))
    # action calls: [[t, "fn|fn2", cond], ...]: the first of the names the pawn has is called once at t (ALS actions:
    # stance_action, roll_action, ragdoll_start, jump_action ...). cond "blocked": not before the pawn has stopped
    # against something (a wall to mantle); the movement input ends with that call ("blocked_hold": it goes on, as a
    # player holding the stick into the wall while jumping)
    for i, (tc, names, cond) in enumerate(ST["params"].get("calls", [])):
        if el < tc or i in ST.setdefault("called", {}):
            continue
        if cond in ("blocked", "blocked_hold") and pawn.get_velocity().length() > 20.0:
            continue
        fn = None
        for n in names.split("|"):
            # the first name the pawn has and that takes no arguments (ALS-Community's StanceAction takes one: its
            # character is crouched through ACharacter's crouch / un_crouch)
            if hasattr(pawn, n):
                try:
                    getattr(pawn, n)()
                    fn = n
                    break
                except Exception:
                    pass
        ST["called"][i] = [round(el, 3), fn]
        if ST["params"].get("actor_moves_after_call") and "actor_moves" not in ST["params"]:
            # the moving ledge slides while the mantle runs: from 0.3 s after the call, over 1 s
            lbl_, dx_, dy_, dz_ = ST["params"]["actor_moves_after_call"]
            ST["params"]["actor_moves"] = [[el + 0.3, el + 1.3, lbl_, dx_, dy_, dz_]]
        if cond == "blocked":
            ST["halt"] = True
    # placements: [[t, [x, y, dz]], ...]: the pawn is put there once (dz above where it started), e.g. onto a ledge a
    # route starts from
    for i, (tp, at_) in enumerate(ST["params"].get("teleports", [])):
        if el >= tp and i not in ST.setdefault("placed", set()):
            ST["placed"].add(i)
            ST.setdefault("z0", pawn.get_actor_location().z)
            pawn.set_actor_location(unreal.Vector(at_[0], at_[1], ST["z0"] + at_[2]), False, True)
    # gait changes mid-route: [[t, "walking" | "running" | "sprinting"]]
    for i, (tg_, g_) in enumerate(ST["params"].get("gait_at", [])):
        if el >= tg_ and i not in ST.setdefault("gaited", set()):
            ST["gaited"].add(i)
            v_ = getattr(getattr(unreal, "AnimBuildGait", None), g_.upper(), None) if hasattr(unreal, "AnimBuildGait") else None
            if v_ is not None and hasattr(pawn, "set_desired_gait"):
                pawn.set_desired_gait(v_)
    # real input: keys held on the player controller (Enhanced Input) and mouse movement, as a player
    if ST["params"].get("input_route"):
        want = ""
        for ts, keys in ST["params"]["input_route"]:
            if el >= ts:
                want = keys
        down = ST.setdefault("route_down", set())
        want_set = set(want.upper())
        for k in sorted(down - want_set):
            unreal.AnimBuildCharacter.press_key_on(pc, k, False)
            down.discard(k)
        for k in sorted(want_set - down):
            unreal.AnimBuildCharacter.press_key_on(pc, k, True)
            down.add(k)
    for t0, t1, rate in ST["params"].get("mouse", []):
        if t0 <= el < t1:
            unreal.AnimBuildCharacter.mouse_move_on(pc, rate * dt, 0.0, dt)
    dirs = [] if ST["params"].get("input_route") else ST["params"]["moves"]  # [[t_end, x, y], ...] in world axes
    d = next(((x, y) for te, x, y in dirs if el < te), None)
    if d and not ST.get("halt"):
        if ST["params"].get("view_relative"):
            import math as _m
            vy = _m.radians(pc.get_control_rotation().yaw)
            d = (d[0] * _m.cos(vy) - d[1] * _m.sin(vy), d[0] * _m.sin(vy) + d[1] * _m.cos(vy))
        pawn.add_movement_input(unreal.Vector(d[0], d[1], 0), 1.0, True)
    # jump presses: once on the first frame at or after the time (a long frame must not skip it), released 0.15 s later
    for i, tj in enumerate(ST["params"].get("jumps", [])):
        pressed = ST.setdefault("pressed", {})
        if el >= tj and i not in pressed and hasattr(pawn, "jump"):
            pawn.jump()
            pressed[i] = el
        elif i in pressed and pressed[i] is not None and el >= pressed[i] + 0.15 and hasattr(pawn, "stop_jumping"):
            pawn.stop_jumping()
            pressed[i] = None
    # montage plays: [t, montage path] or [t, montage path, action]: with an action, through the character's action
    # component (the spec path: its conditions pick the montage variant, its movement primitive runs)
    for i, (tm, mpath, *act) in enumerate(ST["params"].get("montages", [])):
        if el >= tm and i not in ST.setdefault("played", set()):
            ST["played"].add(i)
            m = unreal.load_asset(mpath)
            ai_ = pawn.get_component_by_class(unreal.SkeletalMeshComponent).get_anim_instance()
            if act and act[0] and hasattr(pawn, "try_start_action"):
                started = pawn.try_start_action(act[0])
                ST.setdefault("setup_log", []).append(f"action {act[0]} at {el:.2f}: {'started' if started else 'REFUSED'}")
                ST.setdefault("montage_len", {})[i] = 1.0 if started else -1.0
            else:
                ST.setdefault("montage_len", {})[i] = ai_.montage_play(m) if m and ai_ else -1.0
            ST["current_montage"] = m
    mesh = pawn.get_component_by_class(unreal.SkeletalMeshComponent)  # Character or any pawn (Mover)
    _acts = ST["params"].get("action_calls", [])
    for i, (ta, aname) in enumerate(_acts):  # [t, action]: TryStartAction (an ability's or code's route, not a key)
        if el >= ta and i not in ST.setdefault("acted", set()):
            ST["acted"].add(i)
            ac0 = pawn.get_component_by_class(unreal.AnimBuildActionComponent) if hasattr(unreal, "AnimBuildActionComponent") else None
            ST.setdefault("setup_log", []).append(f"action {aname} at {el:.2f}: {ac0.try_start_action(aname) if ac0 else 'no action component'}")
    rec = {"t": round(el, 3), "pawn": [round(v, 1) for v in (pawn.get_actor_location().x, pawn.get_actor_location().y,
                                                            pawn.get_actor_location().z)],
           "speed": round(pawn.get_velocity().length(), 1), "yaw": round(pawn.get_actor_rotation().yaw, 1)}
    cmc_ = pawn.get_component_by_class(unreal.CharacterMovementComponent)
    if cmc_:
        rec["falling"] = cmc_.is_falling()
        rec["vz"] = round(pawn.get_velocity().z, 1)
        try:
            rec["max_acc"] = round(cmc_.get_max_acceleration(), 1)
            rec["max_brake"] = round(cmc_.get_max_braking_deceleration(), 1)
            rec["acc"] = [round(v, 1) for v in (cmc_.get_current_acceleration().x, cmc_.get_current_acceleration().y)]
        except Exception:
            pass
    ai = mesh.get_anim_instance()
    if ai:
        try:
            rec["warp"] = unreal.AnimBuildCharacter.debug_warp_nodes(ai)
        except Exception:
            pass
    if ai and ST["params"].get("montages"):
        rec["montage"] = bool(ai.is_any_montage_playing())
        if rec["montage"] and ST.get("current_montage"):
            rec["mpos"] = round(ai.montage_get_position(ST["current_montage"]), 3)
    if ai:
        # the active montage by name (ALS's action variants: which mantle / roll clip the overlay state picked)
        am_ = ai.get_current_active_montage()
        if am_:
            rec["am"] = am_.get_name()
            rec["am_pos"] = round(ai.montage_get_position(am_), 3)
    if ai and hasattr(ai, "get_editor_property"):
        for prop, key in (("chosen_databases", "dbs"), ("debug_state", "state")):
            try:
                rec[key] = str(ai.get_editor_property(prop))
            except Exception:
                pass
        # the ALS-GASP builds' readouts (AnimBuildMotionMatchingAnimInstance)
        try:
            rec["dbs"] = str(ai.get_editor_property("chosen_databases"))
            rec["starting"] = bool(ai.get_editor_property("is_starting"))
            rec["tip"] = bool(ai.get_editor_property("should_turn_in_place"))
            rec["root_off"] = round(float(ai.get_editor_property("mesh_root_yaw_offset")), 1)
            rec["anim"] = str(ai.get_editor_property("playing_anim"))
            rec["anim_t"] = round(float(ai.get_editor_property("playing_anim_time")), 3)
            rec["aim_yaw"] = round(float(ai.get_editor_property("aim_yaw")), 2)
            rec["base_state"] = int(ai.get_editor_property("base_state"))
            rec["hand_ik"] = round(float(ai.get_editor_property("hand_ik_alpha")), 2)
            rec["lean"] = round(float(ai.get_editor_property("lean_amount")), 3)
            rec["sweep"] = round(float(ai.get_editor_property("aim_sweep_alpha")), 2)
            rec["lean_alpha"] = round(float(ai.get_editor_property("lean_alpha")), 2)
            ov_ = ai.get_editor_property("overlay_pose")
            ovi_ = ai.get_editor_property("overlay_pose_idle")
            rec["overlay"] = ov_.get_name() if ov_ else None
            rec["overlay_idle"] = ovi_.get_name() if ovi_ else None
            rec["crouched"] = bool(ai.get_editor_property("is_crouched"))
            try:  # actions (AnimBuildActions.h): the phase the chooser follows, the running action, the capsule
                rec["aphase"] = round(float(ai.get_editor_property("action_phase")), 1)
                rec["action"] = str(ai.get_editor_property("action_name")).replace("None", "")
                rec["phase"] = str(ai.get_editor_property("action_phase_name")).replace("None", "")
                rec["ov_alpha"] = round(float(ai.get_editor_property("action_overlay_alpha")), 2)
                ac_ = pawn.get_editor_property("action_component") if hasattr(pawn, "try_start_action") else None
                if ac_:
                    rec["run"] = str(ac_.get_editor_property("running_action")).replace("None", "")
                rec["capsule_hh"] = round(pawn.get_component_by_class(unreal.CapsuleComponent).get_unscaled_capsule_half_height(), 1)
            except Exception:
                pass
            ovc_ = ai.get_editor_property("overlay_pose_crouch")
            rec["overlay_crouch"] = ovc_.get_name() if ovc_ else None
        except Exception:
            # a reference character (GASPALS' ABP_SandboxCharacter): its own selection state, where it keeps one
            try:
                ref_anim, ref_t = unreal.AnimBuildCharacter.motion_matching_pick(ai)
                if ref_anim:
                    rec["anim"], rec["anim_t"] = ref_anim, round(float(ref_t), 3)
            except Exception:
                pass
            for key, prop in (("dbs", "CurrentSelectedDatabase"), ("mdir", "MovementDirection"), ("trj_fv", "Trj_FutureVelocity"),
                              ("mstate", "MovementState"), ("tags", "CurrentDatabaseTags"), ("vacc", "VelocityAcceleration"), ("accamt", "AccelerationAmount"),
                              ("root_yaw", "RootTransform"), ("char_yaw", "CharacterTransform")):
                try:
                    v = ai.get_editor_property(prop)
                    if isinstance(v, unreal.Transform):
                        rec[key] = round(v.rotation.rotator().yaw, 1)
                    elif isinstance(v, unreal.Vector):
                        rec[key] = [round(v.x, 1), round(v.y, 1), round(v.z, 1)]
                    else:
                        rec[key] = v.get_name() if hasattr(v, "get_name") else str(v)
                except Exception:
                    pass
    if ST.get("aim_on") or ST.get("aim_base") is not None or ST["params"].get("aim_end") is not None:
        rec["aim_on"] = bool(ST.get("aim_on"))
        rec["view_yaw"] = round(seen_view, 1)
        try:
            rec["rip"] = bool(pawn.get_editor_property("rotating_in_place"))
        except Exception:
            pass
    try:
        rec["overlay_mode"] = int(pawn.get_editor_property("overlay_mode"))
    except Exception:
        pass
    # PoseSearchLibrary.MotionMatch on the live pose history at given times: the best clip of the given databases
    # without a continuing pose, then with the playing clip continuing (observation only: why the picks differ)
    probe = ST["params"].get("mm_probe")
    if probe and ai:
        done = ST.setdefault("probe_done", set())
        for i, tp in enumerate(probe["times"]):
            if el >= tp and i not in done:
                done.add(i)
                out_ = {}
                try:
                    dbs_ = [unreal.load_asset(p_) for p_ in probe["dbs"]]
                    res_ = unreal.PoseSearchLibrary.motion_match(ai, dbs_, "PoseHistory", unreal.PoseSearchContinuingProperties(), unreal.PoseSearchFutureProperties())
                    out_["free"] = [res_.selected_animation.get_name() if res_.selected_animation else None, round(res_.selected_time, 3), round(res_.search_cost, 4)]
                    name_ = (rec.get("anim") or "").split(".")[-1]
                    cont_anim = None
                    for sub_ in ("", "Sprint/", "Run/", "Walk/"):
                        if not cont_anim and name_ and unreal.EditorAssetLibrary.does_asset_exist(f"{probe['anim_dir']}/{sub_}{name_}"):
                            cont_anim = unreal.load_asset(f"{probe['anim_dir']}/{sub_}{name_}")
                    if cont_anim:
                        cp = unreal.PoseSearchContinuingProperties()
                        cp.set_editor_property("playing_asset", cont_anim)
                        cp.set_editor_property("playing_asset_accumulated_time", float(rec.get("anim_t") or 0.0))
                        cp.set_editor_property("playing_asset_database", unreal.load_asset(probe["cont_db"]))
                        cp.set_editor_property("interrupt_mode", unreal.PoseSearchInterruptMode.DO_NOT_INTERRUPT)
                        res2 = unreal.PoseSearchLibrary.motion_match(ai, dbs_, "PoseHistory", cp, unreal.PoseSearchFutureProperties())
                        out_["cont"] = [res2.selected_animation.get_name() if res2.selected_animation else None, round(res2.selected_time, 3),
                                        round(res2.search_cost, 4), bool(res2.is_continuing_pose_search)]
                    out_["playing"] = [name_, rec.get("anim_t")]
                    # the trajectory fed to the history: samples near the schema's times, against the current one
                    # (position in the current facing's frame, cm; facing yaw against the current facing)
                    tr_ = None
                    for prop_ in ("gasp_trajectory", "Trajectory"):
                        try:
                            tr_ = ai.get_editor_property(prop_); break
                        except Exception:
                            pass
                    if tr_ is not None:
                        ss = list(tr_.get_editor_property("samples"))
                        cur = min(ss, key=lambda q: abs(q.get_editor_property("time_in_seconds")))
                        cf, cpos = cur.get_editor_property("facing").rotator().yaw, cur.get_editor_property("position")
                        rows_ = []
                        for want in (-0.3, -0.05, 0.0, 0.35, 0.7, 1.0):
                            q = min(ss, key=lambda q: abs(q.get_editor_property("time_in_seconds") - want))
                            d_ = q.get_editor_property("position") - cpos
                            dv = unreal.Rotator(0, cf, 0).quaternion().unrotate_vector(d_)
                            rows_.append([round(q.get_editor_property("time_in_seconds"), 2), round(dv.x), round(dv.y),
                                          round((q.get_editor_property("facing").rotator().yaw - cf + 540) % 360 - 180, 1)])
                        out_["traj"] = rows_
                except Exception as e_:
                    out_["err"] = str(e_)[:300]
                rec.setdefault("probe", []).append(out_)
    cm = pc.player_camera_manager
    if cm:
        # the view as rendered: where the camera is and looks, and its field of view (camera rigs, GASPALS' included)
        cl, cr = cm.get_camera_location(), cm.get_camera_rotation()
        rec["cam"] = [round(cl.x, 1), round(cl.y, 1), round(cl.z, 1)]
        rec["cam_rot"] = [round(cr.pitch, 1), round(cr.yaw, 1)]
        rec["cam_fov"] = round(cm.get_fov_angle(), 1)
    # timed screenshots: [t, file], once each (the moment a pose changes)
    for i, (tshot, fname) in enumerate(ST["params"].get("shots", [])):
        if el >= tshot and i not in ST.setdefault("shots_done", set()):
            ST["shots_done"].add(i)
            unreal.SystemLibrary.execute_console_command(w, f"HighResShot 1600x900 filename={fname}")
            rec["shot"] = fname
    if ai and hasattr(ai, "get_editor_property"):
        # ALS-style foot locking, for diagnosing foot pops (the builds' own anim instance only)
        for prop, key in (("foot_lock_alpha_l", "lock_l"), ("foot_lock_alpha_r", "lock_r"), ("foot_ik_alpha_l", "ik_l"), ("foot_ik_alpha_r", "ik_r"),
                          ("accel_alpha", "accel"), ("accel_duration", "accel_d")):
            try:
                rec[key] = round(float(ai.get_editor_property(prop)), 3)
            except Exception:
                pass
    if hasattr(unreal, "AnimBuildActionComponent"):
        ac1 = pawn.get_component_by_class(unreal.AnimBuildActionComponent)
        if ac1:
            rec["run"] = str(ac1.get_editor_property("running_action")).replace("None", "")
            rec["aphase_c"] = str(ac1.get_editor_property("active_phase")).replace("None", "")
    # whichever montage plays, and where in it (actions: which clip an action took and from which frame it started)
    try:
        am = ai.get_current_active_montage() if ai else None
        if am:
            rec["am"] = am.get_name()
            rec["am_t"] = round(ai.montage_get_position(am), 3)
        if cmc_:
            rec["mode"] = str(cmc_.get_editor_property("movement_mode")).split(".")[-1].split(":")[0]
    except Exception:
        pass
    # an actor moved through the PIE world during a window: [[t0, t1, label, dx, dy, dz]] (a moving ledge)
    for i, (t0_, t1_, label_, dx_, dy_, dz_) in enumerate(ST["params"].get("actor_moves", [])):
        if t0_ <= el <= t1_ + 0.1:
            key_ = f"am{i}"
            if key_ not in ST:
                act_ = next((x for x in unreal.GameplayStatics.get_all_actors_of_class(w, unreal.StaticMeshActor) if x.get_actor_label() == label_), None)
                ST[key_] = [act_, act_.get_actor_location() if act_ else None]
            act_, start_ = ST[key_]
            if act_:
                f_ = min(1.0, max(0.0, (el - t0_) / max(t1_ - t0_, 1e-3)))
                act_.set_actor_location(unreal.Vector(start_.x + dx_ * f_, start_.y + dy_ * f_, start_.z + dz_ * f_), False, True)
                loc_ = act_.get_actor_location()
                rec["ledge"] = [round(loc_.x, 1), round(loc_.y, 1), round(loc_.z, 1)]
    # ALS's kit: camera, footsteps, debug, the AI character, the overlay sub-states
    try:
        cm_ = pc.player_camera_manager
        if cm_:
            cl_ = cm_.get_camera_location()
            rec["cam"] = [round(cl_.x, 1), round(cl_.y, 1), round(cl_.z, 1)]
            rec["cam_fov"] = round(cm_.get_fov_angle(), 1)
            if hasattr(cm_, "first_person_weight"):
                rec["cam_fp"] = round(float(cm_.get_editor_property("first_person_weight")), 3)
                rec["cam_block"] = bool(cm_.get_editor_property("trace_blocked"))
    except Exception:
        pass
    for prop_, key_ in (("footstep_count", "steps"), ("overlay_index", "ov")):
        try:
            rec[key_] = int(pawn.get_editor_property(prop_))
        except Exception:
            pass
    for prop_, key_ in (("overlay_ready_alpha", "ready"), ("overlay_aim_alpha", "aim"), ("aim_sweep_time", "sweep"), ("secondary_alpha", "sec"),
                        ("overlay_override_index", "ovr"), ("sprint_impulse_alpha", "imp"), ("diagonal_scale_amount", "diag")):
        try:
            rec[key_] = round(float(ai.get_editor_property(prop_)), 3)
        except Exception:
            pass
    try:
        dbg_ = pawn.get_editor_property("debug")
        if dbg_ and dbg_.get_editor_property("show_hud"):
            rec["hud"] = str(dbg_.get_editor_property("last_hud_text"))[:200]
    except Exception:
        pass
    if ST["params"].get("track_npc"):
        npc_ = next((x for x in unreal.GameplayStatics.get_all_actors_of_class(w, unreal.Character) if x.get_actor_label() == "NPC"), None)
        if npc_:
            nl_ = npc_.get_actor_location()
            rec["npc"] = [round(nl_.x, 1), round(nl_.y, 1), round(nl_.z, 1)]
            rec["npc_speed"] = round(npc_.get_velocity().length(), 1)
            ctl_ = npc_.get_controller()
            if ctl_ and hasattr(ctl_, "points_reached"):
                rec["npc_points"] = int(ctl_.get_editor_property("points_reached"))
            nai_ = npc_.get_component_by_class(unreal.SkeletalMeshComponent).get_anim_instance()
            try:
                rec["npc_state"] = str(nai_.get_editor_property("debug_state"))
            except Exception:
                pass
    rec["control_yaw"] = round(pc.get_control_rotation().yaw, 1)
    for b in ST["params"]["bones"]:
        p = mesh.get_socket_location(b)
        rec[b] = [round(p.x, 1), round(p.y, 1), round(p.z, 1)]
    if ST["params"].get("ground_trace"):
        # ground height under each foot (any geometry: slopes, steps), ignoring the pawn itself
        for b in ST["params"]["ground_trace"]:
            p = mesh.get_socket_location(b)
            hit = unreal.SystemLibrary.line_trace_single(w, unreal.Vector(p.x, p.y, p.z + 60), unreal.Vector(p.x, p.y, p.z - 150),
                                                         unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, False, [pawn],
                                                         unreal.DrawDebugTrace.NONE, True)
            if hit:
                rec[b + "_ground"] = round(hit.to_tuple()[4].z, 1)  # (blocking, initial overlap, time, distance, location, ...)
    if ST["params"].get("root_bone"):
        # mesh component vs capsule, and the root in component space: which of the two left the capsule
        m = mesh.get_world_location()
        rec["mesh"] = [round(m.x, 1), round(m.y, 1), round(m.z, 1)]
        r = mesh.get_socket_transform(ST["params"]["root_bone"], unreal.RelativeTransformSpace.RTS_COMPONENT).translation
        rec["root_cs"] = [round(r.x, 1), round(r.y, 1), round(r.z, 1)]
    if ST["params"].get("yaw_bone"):
        rec["bone_yaw"] = round(mesh.get_socket_rotation(ST["params"]["yaw_bone"]).yaw, 1)
        try:
            rec["rootbone_yaw"] = round(mesh.get_socket_rotation("root").yaw, 1)
            rec["comp_yaw"] = round(mesh.get_component_rotation().yaw, 1)
        except Exception:
            pass
    ST["rec"].append(rec)
    if ST["params"].get("capture"):
        if not ST.get("scripted_done"):
            # scripted switches get a frame just before them too
            for te in ST["params"]["capture"]["scripted"]:
                for k, o in enumerate([-0.1] + ST["params"]["capture"]["after"]):
                    ST.setdefault("pending", []).append([te + o, f"t{int(round(te * 100)):04d}_{k}"])
            ST["scripted_done"] = True
        capture(w, pawn, el, ST["rec"])


if MODE == "start":
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    les.load_level(PARAMS["level"])
    ST.clear()
    ST.update({"params": PARAMS, "rec": [], "t0": None})
    pawn_defaults(restore=False)
    les.editor_request_begin_play()
    ST["handle"] = unreal.register_slate_post_tick_callback(tick)
    print(json.dumps({"started": True}))
elif MODE == "poll":
    r = ST.get("rec", [])
    print(json.dumps({"samples": len(r), "last_t": r[-1]["t"] if r else None, "pie": bool(game_world()), "shots": ST.get("shots", []),
                      "mode_set": ST.get("mode_set"), "gait_set": ST.get("gait_set"), "called": ST.get("called", {}),
                      "overlay_set": ST.get("overlay_set")}))
elif MODE == "setup_log":
    print(json.dumps(ST.get("setup_log", [])))
elif MODE == "dump":
    print(json.dumps(ST.get("rec", [])))
elif MODE == "shot":
    w = game_world()
    unreal.SystemLibrary.execute_console_command(w, f"HighResShot 1600x900 filename={PARAMS['shot']}")
    print(json.dumps({"shot": PARAMS["shot"]}))
elif MODE == "stop":
    if ST.get("handle"):
        unreal.unregister_slate_post_tick_callback(ST.pop("handle"))
    if ST.get("cam") and game_world():
        unreal.SystemLibrary.execute_console_command(game_world(), "slomo 1")
    unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).editor_request_end_play()
    pawn_defaults(restore=True)
    print(json.dumps({"stopped": True, "samples": len(ST.get("rec", [])), "log": ST.get("setup_log", [])}))
