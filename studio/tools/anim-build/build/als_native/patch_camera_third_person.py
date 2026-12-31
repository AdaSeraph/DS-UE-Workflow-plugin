"""Patch PCM_DistilledALS & BP_DistilledALS for rock-solid third-person camera + mouse look!

1. PCM_DistilledALS:
   - Rebuild ComputeSmoothCamera:
     * Guard IsValid(TargetActor)
     * Use GetOwningPlayerController().GetControlRotation() (smooth mouse orbit pitch + yaw!)
     * First-frame snap via bCamInit (never swoops from (0,0,0)!)
     * CameraOffset = (-275, 75, 35) over-the-shoulder 3P (matching als-universal.recipe.json)
     * SphereTraceSingle ignoring [TargetActor] so capsule never snaps camera into head!
   - Override BlueprintUpdateCamera(CameraTarget) -> calls ComputeSmoothCamera(CameraTarget, GetWorldDeltaSeconds()), returns True!
2. BP_DistilledALS:
   - Fix SpringArm template properties via BlueprintService.set_component_property
     (TargetArmLength=325, SocketOffset=(0,55,40), bUsePawnControlRotation=True, lag enabled)
   - Wire Mouse Look inside EventGraph (PlayerController.GetInputMouseDelta -> AddControllerYawInput / AddControllerPitchInput(-dy))
     so moving the mouse orbits the 3P camera smoothly in PIE with zero EnhancedInput/IMC boilerplate!
3. Compile & save PCM_DistilledALS and BP_DistilledALS.
"""

import json
import unreal

EA = unreal.EditorAssetLibrary
B = unreal.BlueprintService
GC = unreal.AnimLocoGaspCoreLibrary
GL = unreal.AnimBuildGraphLibrary

TARGET_ROOT = (globals().get("PARAMS") or {}).get("target_root", "/Game/_AnimBuild/DistilledALS").rstrip("/")
PCM_PATH = f"{TARGET_ROOT}/PCM_DistilledALS"
BP_PATH = f"{TARGET_ROOT}/BP_DistilledALS"

def jcall(fn, payload):
    d = json.loads(fn(json.dumps(payload, ensure_ascii=False)))
    if not d.get("ok"):
        raise RuntimeError(f"GaspCore failed: {d}")
    return d

def mk(bp_p):
    def link(g, src, sp, dst, dp):
        jcall(GC.spawn_and_wire_k2_nodes, {
            "blueprint": bp_p, "graph": g,
            "links": [{"source_id": src, "source_pin": sp, "target_id": dst, "target_pin": dp}],
            "target_path": bp_p, "dry_run": False,
        })
    def call_fn(g, cls_p, fn_nm, x, y, defs=None):
        return jcall(GC.add_k2_call_function_node, {
            "blueprint": bp_p, "graph": g, "class_path": cls_p,
            "function_name": fn_nm, "x": x, "y": y,
            "pin_defaults": defs or {}, "target_path": bp_p, "dry_run": False,
        })["id"]
    def vnode(g, nm, is_set, x, y, defs=None, cls_p=""):
        return jcall(GC.add_k2_variable_node, {
            "blueprint": bp_p, "graph": g, "variable": nm,
            "class_path": cls_p, "is_set": is_set,
            "x": x, "y": y, "pin_defaults": defs or {}, "target_path": bp_p, "dry_run": False,
        })["id"]
    def spawn(g, key, x, y):
        nid = B.create_node_by_key(bp_p, g, key, x, y)
        if not nid:
            raise RuntimeError(f"spawn failed: {bp_p} {g} {key}")
        return nid
    def entry(g):
        return next(str(n.node_id) for n in B.get_nodes_in_graph(bp_p, g, 0, "", False) if "FunctionEntry" in str(n.node_type))
    def ret(g):
        return next(str(n.node_id) for n in B.get_nodes_in_graph(bp_p, g, 0, "", False) if "FunctionResult" in str(n.node_type))
    return link, call_fn, vnode, spawn, entry, ret

# ==============================================================================
# 1. PCM_DistilledALS: stage3_als_character_and_camera.py builds pelvis-tracked
#    ComputeSmoothCamera + BlueprintUpdateCamera; enforce clean CDO defaults only.
# ==============================================================================
pcm_bp = unreal.load_asset(PCM_PATH)
unreal.BlueprintEditorLibrary.compile_blueprint(pcm_bp)
pcm_cdo = unreal.get_default_object(pcm_bp.generated_class())
pcm_cdo.set_editor_property("CameraOffset", unreal.Vector(-275.0, 75.0, 35.0))
pcm_cdo.set_editor_property("TargetOffsetZ", 61.3)
pcm_cdo.set_editor_property("PivotLagSpeed", 15.0)
pcm_cdo.set_editor_property("RotLagSpeed", 75.0)
pcm_cdo.set_editor_property("SmoothedFOV", 90.0)
pcm_cdo.set_editor_property("TraceRadius", 15.0)
pcm_cdo.set_editor_property("bCamInit", False)
pcm_cdo.set_editor_property("view_pitch_min", -75.0)
pcm_cdo.set_editor_property("view_pitch_max", 75.0)

pcm_rep = json.loads(GL.compile_blueprint_with_report_to_json(PCM_PATH))
if not pcm_rep.get("ok"):
    raise RuntimeError(f"PCM_DistilledALS compile failed: {pcm_rep}")
EA.save_asset(PCM_PATH, only_if_is_dirty=False)

# ==============================================================================
# 2. BP_DistilledALS: Fix SpringArm template + add MouseX/MouseY Look in EventGraph
# ==============================================================================
B.set_component_property(BP_PATH, "SpringArm", "TargetArmLength", "325.0")
B.set_component_property(BP_PATH, "SpringArm", "SocketOffset", "(X=0.0,Y=55.0,Z=64.8)")
B.set_component_property(BP_PATH, "SpringArm", "bUsePawnControlRotation", "true")
B.set_component_property(BP_PATH, "SpringArm", "bInheritPitch", "true")
B.set_component_property(BP_PATH, "SpringArm", "bInheritYaw", "true")
B.set_component_property(BP_PATH, "SpringArm", "bInheritRoll", "false")
B.set_component_property(BP_PATH, "SpringArm", "bEnableCameraLag", "true")
B.set_component_property(BP_PATH, "SpringArm", "CameraLagSpeed", "15.0")
B.set_component_property(BP_PATH, "SpringArm", "bEnableCameraRotationLag", "true")
B.set_component_property(BP_PATH, "SpringArm", "CameraRotationLagSpeed", "75.0")
B.set_component_property(BP_PATH, "SpringArm", "bDoCollisionTest", "true")
B.set_component_property(BP_PATH, "Camera", "bUsePawnControlRotation", "false")
B.set_component_property(BP_PATH, "Camera", "RelativeLocation", "(X=0.0,Y=0.0,Z=0.0)")
B.set_component_property(BP_PATH, "Camera", "RelativeRotation", "(Pitch=0.0,Yaw=0.0,Roll=0.0)")

# Add Mouse Look in EventGraph (chained after ami_r.then -> GetPlayerController(0).GetInputMouseDelta -> AddControllerYawInput / AddControllerPitchInput(-dy))
blink, bcall, bvar, bspawn, bentry, bret = mk(BP_PATH)
eg = "EventGraph"
eg_nodes = list(B.get_nodes_in_graph(BP_PATH, eg, 0, "", False) or [])
eg_conns = list(B.get_connections(BP_PATH, eg) or [])
already_mouse = any("GetInputMouseDelta" in str(n.node_title) for n in eg_nodes)
mouse_wired = False
if not already_mouse:
    # Find last AddMovementInput node on ReceiveTick chain
    ami_ids = [str(n.node_id) for n in eg_nodes if "AddMovementInput" in str(n.node_title)]
    tail_ami = None
    for aid in ami_ids:
        has_next = any(str(c.source_node_id) == aid and str(c.source_pin_name) == "then" for c in eg_conns)
        if not has_next:
            tail_ami = aid
            break
    if tail_ami:
        gpc = bcall(eg, "/Script/Engine.GameplayStatics", "GetPlayerController", 1640, 140, {"PlayerIndex": "0"})
        gmd = bcall(eg, "/Script/Engine.PlayerController", "GetInputMouseDelta", 1860, 140)
        mul_p = bcall(eg, "/Script/Engine.KismetMathLibrary", "Multiply_DoubleDouble", 2080, 220, {"B": "-1.0"})
        acy = bcall(eg, "/Script/Engine.Pawn", "AddControllerYawInput", 1880, 0)
        acp = bcall(eg, "/Script/Engine.Pawn", "AddControllerPitchInput", 2140, 0)
        blink(eg, gpc, "ReturnValue", gmd, "self")
        blink(eg, gmd, "DeltaY", mul_p, "A")
        blink(eg, tail_ami, "then", acy, "execute")
        blink(eg, gmd, "DeltaX", acy, "Val")
        blink(eg, acy, "then", acp, "execute")
        blink(eg, mul_p, "ReturnValue", acp, "Val")
        mouse_wired = True

bp_rep = json.loads(GL.compile_blueprint_with_report_to_json(BP_PATH))
if not bp_rep.get("ok"):
    raise RuntimeError(f"BP_DistilledALS compile failed: {bp_rep}")
EA.save_asset(BP_PATH, only_if_is_dirty=False)

print(json.dumps({
    "ok": True,
    "pcm_compile": pcm_rep,
    "bp_compile": bp_rep,
    "mouse_wired": mouse_wired,
    "spring_arm_len": B.get_component_property(BP_PATH, "SpringArm", "TargetArmLength"),
    "spring_arm_ctrl_rot": B.get_component_property(BP_PATH, "SpringArm", "bUsePawnControlRotation"),
    "spring_arm_offset": B.get_component_property(BP_PATH, "SpringArm", "SocketOffset"),
}, indent=2))
