# Runs INSIDE the editor. Builds a Character Blueprint, a GameMode and a test level for a built rig.
# Every size comes from PARAMS (derived from the rig profile by build_character.py). Writes ONLY under
# PARAMS["folder"].
import json, math
import unreal

EA = unreal.EditorAssetLibrary
AT = unreal.AssetToolsHelpers.get_asset_tools()
P = PARAMS
F = P["folder"]
log = {"created": [], "steps": []}


def guard(path):
    if not path.startswith(F + "/"):
        raise RuntimeError(f"refusing to write outside {F}: {path}")
    if EA.does_asset_exist(path):
        raise RuntimeError(f"{path} already exists; build with another --name or delete it first")


def new_bp(name, parent):
    path = f"{F}/{name}"
    guard(path)
    f = unreal.BlueprintFactory()
    f.set_editor_property("parent_class", parent)
    bp = AT.create_asset(name, F, unreal.Blueprint, f)
    log["created"].append(path)
    return bp, path


def fill_overlays(bp):
    """The overlay poses E / Q step through in PIE (AAnimBuildCharacter.OverlayPoses / OverlayPoseTimes) and their idle
    variants (OverlayIdlePoses / OverlayIdlePoseTimes)."""
    cdo = unreal.get_default_object(bp.generated_class())
    ov = P.get("overlays", [])
    cdo.set_editor_property("overlay_poses", [unreal.load_asset(o[0]) for o in ov])
    cdo.set_editor_property("overlay_pose_times", [float(o[1]) for o in ov])
    idles = P.get("overlay_idles", [])
    cdo.set_editor_property("overlay_idle_poses", [unreal.load_asset(i[0]) if i else None for i in idles])
    cdo.set_editor_property("overlay_idle_pose_times", [float(i[1]) if i else 0.0 for i in idles])
    props = []
    for o in ov:  # [anim, time, prop mesh or None, socket or None]
        p = unreal.AnimBuildOverlayProp()
        m = unreal.load_asset(o[2]) if len(o) > 2 and o[2] else None
        if isinstance(m, unreal.StaticMesh):
            p.set_editor_property("static_mesh", m)
        elif isinstance(m, unreal.SkeletalMesh):
            p.set_editor_property("skeletal_mesh", m)
        elif m is not None or (len(o) > 2 and o[2]):
            raise RuntimeError(f"prop {o[2]} is not a static or skeletal mesh")
        if len(o) > 3 and o[3]:
            p.set_editor_property("socket", o[3])
        props.append(p)
    cdo.set_editor_property("overlay_props", props)
    cdo.set_editor_property("start_overlay", int(P.get("start_overlay", 0)))
    gs = P.get("gait_speeds") or {}
    vec = lambda v: unreal.Vector(*[float(x) for x in v]) if v else unreal.Vector(0, 0, 0)
    cdo.set_editor_property("walk_speeds", vec(gs.get("walk")))
    cdo.set_editor_property("run_speeds", vec(gs.get("run")))
    cdo.set_editor_property("sprint_speeds", vec(gs.get("sprint")))
    cdo.set_editor_property("crouch_speeds", vec(gs.get("crouch")))
    cam, hh = P.get("camera"), float(P["capsule_half_height"])
    if cam:
        ph = float(cam["pelvis_height"])
        # the pivot is given above the feet; the spring arm sits at the capsule's centre, hh above them (the mesh is
        # placed hh below it), and crouched the capsule is two thirds as high
        def rig(c):
            r = unreal.AnimBuildCameraRig()
            r.set_editor_property("pivot_offset", unreal.Vector(0, 0, c["pivot_up"] * ph - hh))
            r.set_editor_property("arm_length", c["arm"] * ph)
            r.set_editor_property("socket_offset", unreal.Vector(0, c["right"] * ph, 0))
            r.set_editor_property("field_of_view", c["fov"])
            return r
        cdo.set_editor_property("camera_default", rig(cam["default"]))
        cdo.set_editor_property("camera_aim", rig(cam["aim"]))
        cdo.set_editor_property("camera_crouch_offset", unreal.Vector(0, 0, (cam["crouch_up"] * ph - hh * 2 / 3) - (cam["default"]["pivot_up"] * ph - hh)))
        cdo.set_editor_property("camera_speed_arm", cam["speed_arm"] * ph)
        run = (P.get("gait_speeds") or {}).get("run")
        cdo.set_editor_property("camera_speed_arm_at", float(run[0]) if run else 500.0)
    cdo.set_editor_property("drive_camera", bool(cam))
    sets = []
    for s in P.get("overlay_sets") or []:
        row = unreal.AnimBuildOverlaySet()
        row.set_editor_property("name", s["name"])
        row.set_editor_property("can_aim", bool(s["can_aim"]))
        prop = unreal.AnimBuildOverlayProp()
        mesh = unreal.load_asset(s["prop"][0]) if s["prop"][0] else None
        if isinstance(mesh, unreal.StaticMesh):
            prop.set_editor_property("static_mesh", mesh)
        elif isinstance(mesh, unreal.SkeletalMesh):
            prop.set_editor_property("skeletal_mesh", mesh)
        if s["prop"][1]:
            prop.set_editor_property("socket", s["prop"][1])
        row.set_editor_property("prop", prop)
        row.set_editor_property("poses", [unreal.load_asset(x.split(".")[0]) if x else None for x in s["poses"]])
        sweep = s.get("sweep") or [None, None]
        row.set_editor_property("aim_sweep", unreal.load_asset(sweep[0].split(".")[0]) if sweep[0] else None)
        row.set_editor_property("aim_sweep_crouch", unreal.load_asset(sweep[1].split(".")[0]) if sweep[1] else None)
        sets.append(row)
    cdo.set_editor_property("overlay_sets", sets)
    styles = []
    for st in P.get("overlay_styles") or []:
        row = unreal.AnimBuildOverlayStyle()
        row.set_editor_property("name", st["name"])
        row.set_editor_property("poses", [unreal.load_asset(x.split(".")[0]) if x else None for x in st["poses"]])
        styles.append(row)
    cdo.set_editor_property("overlay_styles", styles)
    return len(sets) or len(ov)


if P.get("update"):
    # an existing build: reparent its character onto AAnimBuildCharacter (keeps components and settings)
    bp_path = f"{F}/BP_{P['name']}"
    if not bp_path.startswith(F + "/") or not EA.does_asset_exist(bp_path):
        raise RuntimeError(f"no {bp_path} to update")
    bp = unreal.load_asset(bp_path)
    unreal.BlueprintEditorLibrary.reparent_blueprint(bp, unreal.AnimBuildCharacter)
    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    n = fill_overlays(bp)
    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    EA.save_asset(bp_path, only_if_is_dirty=False)
    print(json.dumps({"updated": bp_path, "parent": "AnimBuildCharacter", "overlays": n}))
else:
    # --- character
    # an ALS-style build names its character class (--parent: AAnimBuildALSCharacter, whose kit is set from PARAMS
    # below); else the playable AAnimBuildCharacter with its overlays (fill_overlays)
    bp, bp_path = new_bp(f"BP_{P['name']}", unreal.load_class(None, P["parent"]) if P.get("parent") else unreal.AnimBuildCharacter)
    cdo = unreal.get_default_object(bp.generated_class())
    for k, v in (P.get("props") or {}).items():
        if k == "action_rules":
            # ALS's montage rules per action (FAnimBuildActionRule): end time, early blend-out
            rules_ = {}
            for key_, r_ in v.items():
                ar = unreal.AnimBuildActionRule()
                for f_, val_ in r_.items():
                    ar.set_editor_property(f_, val_)
                rules_[unreal.Name(key_)] = ar
            cdo.set_editor_property("action_rules", rules_)
            continue
        if k == "held_objects":
            # ALS AttachToHand per overlay state (FAnimBuildHeldObject)
            held_ = {}
            for key_, r_ in v.items():
                ho = unreal.AnimBuildHeldObject()
                if r_.get("static"):
                    ho.set_editor_property("static_mesh", unreal.load_asset(r_["static"]))
                if r_.get("skeletal"):
                    ho.set_editor_property("skeletal_mesh", unreal.load_asset(r_["skeletal"]))
                if r_.get("anim_class"):
                    ho.set_editor_property("anim_class", unreal.load_class(None, r_["anim_class"]))
                ho.set_editor_property("left_hand", bool(r_.get("left")))
                ho.set_editor_property("offset", unreal.Vector(*(r_.get("offset") or [0.0, 0.0, 0.0])))
                held_[unreal.Name(key_)] = ho
            cdo.set_editor_property("held_objects", held_)
            continue
        if k == "action_variants":
            # per action and overlay state: the montage variant and the overlay override (FAnimBuildActionVariant)
            vars_ = {}
            for key_, r_ in v.items():
                av = unreal.AnimBuildActionVariant()
                if r_.get("montage"):
                    av.set_editor_property("montage", unreal.load_asset(r_["montage"]))
                av.set_editor_property("overlay_override", int(r_.get("override") or 0))
                vars_[unreal.Name(key_)] = av
            cdo.set_editor_property("action_variants", vars_)
            continue
        # e.g. AnimBuildALSCharacter's gait speeds and roll montage (an asset path)
        if isinstance(v, list) and v and isinstance(v[0], dict):
            v = [unreal.Vector(e["x"], e["y"], e["z"]) for e in v]  # e.g. the ALS movement curve, an array of vectors
        cdo.set_editor_property(k, unreal.load_asset(v) if isinstance(v, str) and v.startswith("/") else v)
    # ALS's camera states and footstep effects (AnimBuildALSCharacter.CameraStates / FootstepFX)
    if P.get("camera_states"):
        states_ = {}
        for name_, v_ in P["camera_states"].items():
            cp = unreal.AnimBuildCameraParams()
            cp.set_editor_property("rotation_lag_speed", float(v_["rotation_lag"]))
            cp.set_editor_property("pivot_lag_speed", unreal.Vector(*v_["pivot_lag"]))
            cp.set_editor_property("pivot_offset", unreal.Vector(*v_["pivot_offset"]))
            cp.set_editor_property("camera_offset", unreal.Vector(*v_["camera_offset"]))
            states_[unreal.Name(name_)] = cp
        cdo.set_editor_property("camera_states", states_)
    if P.get("footstep_fx"):
        fx_ = []
        for v_ in P["footstep_fx"]:
            f_ = unreal.AnimBuildFootstepFX()
            if v_.get("sound"):
                f_.set_editor_property("sound", unreal.load_asset(v_["sound"]))
            if v_.get("decal"):
                f_.set_editor_property("decal", unreal.load_asset(v_["decal"]))
            if v_.get("table"):
                # ALS's FootstepDataTable, its default surface's row: the decal's size, rotation / location offsets and
                # lifespan (the print turns with the foot plus this offset)
                dt_ = unreal.load_asset(v_["table"])
                col_ = lambda c: list(unreal.DataTableFunctionLibrary.get_data_table_column_as_string(dt_, c))
                def nums_(txt):
                    import re as re_
                    return [float(x) for x in re_.findall(r"[-\d.]+", txt)]
                try:
                    rot_ = nums_(col_("DecalRotationOffset")[0])
                    f_.set_editor_property("decal_rotation_offset", unreal.Rotator(pitch=rot_[0], yaw=rot_[1], roll=rot_[2]))
                    f_.set_editor_property("decal_location_offset", unreal.Vector(*nums_(col_("DecalLocationOffset")[0])[:3]))
                    f_.set_editor_property("decal_size", unreal.Vector(*nums_(col_("DecalSize")[0])[:3]))
                    f_.set_editor_property("decal_life_span", nums_(col_("DecalLifeSpan")[0])[0])
                    log["steps"].append(f"footstep decal from {v_['table']}: rotation {rot_}")
                except Exception as e_:
                    log["steps"].append(f"footstep table {v_['table']} not read: {e_}")
            fx_.append(f_)
        cdo.set_editor_property("footstep_fx", fx_)
    mesh_c = cdo.get_editor_property("mesh")
    mesh_c.set_editor_property("skeletal_mesh_asset", unreal.load_asset(P["mesh"]))
    mesh_c.set_editor_property("anim_class", unreal.load_class(None, P["anim_class"]))
    mesh_c.set_editor_property("bounds_scale", 5.0)
    cap = cdo.get_editor_property("capsule_component")
    cap.set_editor_property("capsule_half_height", P["capsule_half_height"])
    cap.set_editor_property("capsule_radius", P["capsule_radius"])
    mesh_c.set_editor_property("relative_location", unreal.Vector(0, 0, -P["capsule_half_height"]))
    mesh_c.set_editor_property("relative_rotation", unreal.Rotator(roll=0, pitch=0, yaw=P["mesh_yaw"]))
    cmc = cdo.get_editor_property("character_movement")
    cmc.set_editor_property("max_walk_speed", P["max_walk_speed"])
    if P.get("crouched_half_height"):
        cmc.set_editor_property("crouched_half_height", P["crouched_half_height"])
    # an ALS-style character rotates itself (AAnimBuildALSCharacter::UpdateGroundedRotation)
    cmc.set_editor_property("orient_rotation_to_movement", not P.get("parent"))
    cdo.set_editor_property("use_controller_rotation_yaw", False)

    # camera on a spring arm (SubobjectDataSubsystem: the editor's own "Add Component")
    sds = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem)
    handles = sds.k2_gather_subobject_data_for_blueprint(bp)
    root_h = handles[0]


    def add_comp(cls, name, parent_h):
        params = unreal.AddNewSubobjectParams(parent_handle=parent_h, new_class=cls, blueprint_context=bp)
        h, fail = sds.add_new_subobject(params)
        if not fail.is_empty():
            raise RuntimeError(f"add {name}: {fail}")
        sds.rename_subobject(h, unreal.Text(name))
        return h


    arm_h = add_comp(unreal.SpringArmComponent, "SpringArm", root_h)
    cam_h = add_comp(unreal.CameraComponent, "Camera", arm_h)
    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    for h in sds.k2_gather_subobject_data_for_blueprint(bp):
        obj = unreal.SubobjectDataBlueprintFunctionLibrary.get_object(unreal.SubobjectDataBlueprintFunctionLibrary.get_data(h))
        if isinstance(obj, unreal.SpringArmComponent):
            obj.set_editor_property("target_arm_length", P["camera_distance"])
            obj.set_editor_property("relative_rotation", unreal.Rotator(roll=0, pitch=-20, yaw=0))
            obj.set_editor_property("use_pawn_control_rotation", True)
            if P.get("parent"):
                # an ALS-style character: ALS's camera manager smooths the follow; a spring arm's lag is the plain stand-in
                obj.set_editor_property("enable_camera_lag", True)
                obj.set_editor_property("camera_lag_speed", 10.0)
                obj.set_editor_property("enable_camera_rotation_lag", True)
                obj.set_editor_property("camera_rotation_lag_speed", 15.0)
    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    if not P.get("parent"):
        log["steps"].append(f"overlays for E / Q: {fill_overlays(bp)}")
    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    EA.save_asset(bp_path, only_if_is_dirty=False)
    log["steps"].append(f"character: capsule {P['capsule_half_height']}/{P['capsule_radius']}, mesh yaw {P['mesh_yaw']}, "
                        f"walk {P['max_walk_speed']} cm/s, camera {P['camera_distance']}")

    # --- game mode
    gm, gm_path = new_bp(f"GM_{P['name']}", unreal.GameModeBase)
    unreal.get_default_object(gm.generated_class()).set_editor_property("default_pawn_class", bp.generated_class())
    if P.get("player_controller"):
        # ALS's camera manager comes with its player controller
        unreal.get_default_object(gm.generated_class()).set_editor_property("player_controller_class", unreal.load_class(None, P["player_controller"]))
    unreal.BlueprintEditorLibrary.compile_blueprint(gm)
    EA.save_asset(gm_path, only_if_is_dirty=False)

    # --- test level: floor, light, sky, player start; GameMode override
    lvl_path = f"{F}/L_{P['name']}"
    guard(lvl_path)
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    les.new_level(lvl_path)
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    floor = eas.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(0, 0, 0))
    floor.static_mesh_component.set_static_mesh(unreal.load_asset("/Engine/BasicShapes/Plane"))
    floor.set_actor_scale3d(unreal.Vector(P["floor_scale"], P["floor_scale"], 1))
    floor.set_actor_label("Floor")
    sun = eas.spawn_actor_from_class(unreal.DirectionalLight, unreal.Vector(0, 0, 1000), unreal.Rotator(roll=0, pitch=-45, yaw=30))
    sun.set_actor_label("Sun")
    eas.spawn_actor_from_class(unreal.SkyLight, unreal.Vector(0, 0, 500)).set_actor_label("Sky")
    eas.spawn_actor_from_class(unreal.SkyAtmosphere, unreal.Vector(0, 0, 0)).set_actor_label("Atmosphere")
    eas.spawn_actor_from_class(unreal.ExponentialHeightFog, unreal.Vector(0, 0, 0)).set_actor_label("Fog")
    for lg in P.get("ledges") or []:
        # a 4 m block whose top is the ledge; its near face is 3 m from the start
        box = eas.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(lg["x"], lg["y"], lg["height"] / 2.0))
        box.static_mesh_component.set_static_mesh(unreal.load_asset("/Engine/BasicShapes/Cube"))
        box.set_actor_scale3d(unreal.Vector(4.0, 4.0, lg["height"] / 100.0))
        box.set_actor_label(f"Ledge_{int(lg['height'])}")
        log["steps"].append(f"ledge {lg['height']} cm at ({lg['x']}, {lg['y']})")
    if P.get("moving_ledge"):
        # a ledge that moves while it is climbed (ALS mantles onto moving objects): pie_test.py moves it
        ml = eas.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(P["moving_ledge"]["x"], P["moving_ledge"]["y"], P["moving_ledge"]["height"] / 2.0))
        ml.static_mesh_component.set_static_mesh(unreal.load_asset("/Engine/BasicShapes/Cube"))
        ml.root_component.set_mobility(unreal.ComponentMobility.MOVABLE)
        ml.set_actor_scale3d(unreal.Vector(2.0, 2.0, P["moving_ledge"]["height"] / 100.0))
        ml.set_actor_label("MovingLedge")
        log["steps"].append(f"moving ledge at ({P['moving_ledge']['x']}, {P['moving_ledge']['y']})")
    if P.get("ai_npc"):
        # ALS's AI: a second character run by AnimBuildALSAIController (wanders to random points)
        npc = eas.spawn_actor_from_class(bp.generated_class(), unreal.Vector(P["ai_npc"]["x"], P["ai_npc"]["y"], P["capsule_half_height"] + 20))
        npc.set_actor_label("NPC")
        npc.set_editor_property("ai_controller_class", unreal.load_class(None, "/Script/AnimBuildRuntime.AnimBuildALSAIController"))
        npc.set_editor_property("auto_possess_ai", unreal.AutoPossessAI.PLACED_IN_WORLD_OR_SPAWNED)
        npc.set_editor_property("auto_possess_player", unreal.AutoReceiveInput.DISABLED)
        log["steps"].append("AI character NPC")
    ps = eas.spawn_actor_from_class(unreal.PlayerStart, unreal.Vector(0, 0, P["capsule_half_height"] + 20))
    ps.set_actor_label("Start")
    # a movable camera for pie_test.py --capture (Python cannot spawn actors into the PIE world)
    cap_cam = eas.spawn_actor_from_class(unreal.CameraActor, unreal.Vector(0, 400, 150))
    cap_cam.set_actor_label("CaptureCam")
    cap_cam.root_component.set_mobility(unreal.ComponentMobility.MOVABLE)
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    world.get_world_settings().set_editor_property("default_game_mode", gm.generated_class())
    les.save_current_level()
    log["created"].append(lvl_path)
    log["level"] = lvl_path
    print(json.dumps(log))
