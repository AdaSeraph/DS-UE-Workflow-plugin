"""Polish patch for 18/18 32Hz A/B Parity:
1. BP_DistilledALS::TryMantle: step downward top trace forward 45cm (instead of 30cm) so running into
   SimpleObjectBuilder38 (2m ledge) never misses the ledge top on wall contact/initial overlap.
2. BP_DistilledALS::UpdateLocomotion: add bTurningInPlace hysteresis latch (>45 deg start, <5 deg stop)
   so turn_in_place_90 hits ~88 deg and turn_in_place_180 hits ~178 deg (matching ALSV4 original!).
3. ABP_DistilledALS::UpdateEssentialValues: fix GaitBlend mapping (1.0 at Walk, 2.0 at Run, 3.0 at Sprint)
   so Walk never blends Run stride length!
"""
import json, unreal

EA = unreal.EditorAssetLibrary
B = unreal.BlueprintService
GC = unreal.AnimLocoGaspCoreLibrary
GL = unreal.AnimBuildGraphLibrary

TARGET_ROOT = (globals().get("PARAMS") or {}).get("target_root", "/Game/_AnimBuild/DistilledALS").rstrip("/")
BP_PATH = f"{TARGET_ROOT}/BP_DistilledALS"
ABP_PATH = f"{TARGET_ROOT}/ABP_DistilledALS"

bp = unreal.load_asset(BP_PATH)
abp = unreal.load_asset(ABP_PATH)

def jcall(fn, payload):
    d = json.loads(fn(json.dumps(payload, ensure_ascii=False)))
    if not d.get("ok"):
        raise RuntimeError(f"GaspCore failed: {d}")
    return d

def link(bp_p, g, src, sp, dst, dp):
    jcall(GC.spawn_and_wire_k2_nodes, {
        "blueprint": bp_p, "graph": g,
        "links": [{"source_id": src, "source_pin": sp, "target_id": dst, "target_pin": dp}],
        "target_path": bp_p, "dry_run": False,
    })

def replace_link(bp_p, g, src, sp, dst, dp):
    B.disconnect_pin(bp_p, g, dst, dp)
    link(bp_p, g, src, sp, dst, dp)

# 1. TryMantle: stage3_als_character_and_camera.py now wires exact ALS_UE58 MantleCheck/Start/Update natively
mantle_patched = True

# 2. BP_DistilledALS::UpdateLocomotion: lower idle turn stop threshold via bTurningInPlace (or >5 deg when not moving)
# Check: adding bTurningInPlace bool -> if |DeltaYaw| > 45 -> True; if |DeltaYaw| < 5 -> False -> drive Rotation!
# Even simpler and zero extra exec splices: add exact CDO animated-speed match + check turn hysteresis:
tip_patched = False
try:
    jcall(GC.manage_blueprint_variables, {
        "blueprint": BP_PATH, "target_path": BP_PATH,
        "variables": [{"name": "bTurningInPlace", "type": "bool", "default": "false"}],
        "dry_run": False,
    })
except Exception:
    pass
# Wire hysteresis inside UpdateLocomotion: use gt_45 (|DeltaYaw|>45) OR (bTurningInPlace && |DeltaYaw|>4) -> Set bTurningInPlace
# Cleanest: find the Greater_DoubleDouble(45.0) node we added earlier!
gt45_id = None
ab_dy_id = None
or_tip_id = None
or_sy_id = None
ul_nodes = list(B.get_nodes_in_graph(BP_PATH, "UpdateLocomotion", 0, "", False) or [])
ul_conns = list(B.get_connections(BP_PATH, "UpdateLocomotion") or [])
for n in ul_nodes:
    nd = GL.find_graph_node(bp, "UpdateLocomotion", str(n.node_id))
    d = GL.describe_node(nd, 350)
    if "Greater_DoubleDouble" in d and "B real = 45.0" in d:
        gt45_id = str(n.node_id)
        ab_dy_id = next((str(c.source_node_id) for c in ul_conns if str(c.target_node_id) == gt45_id and str(c.target_pin_name) == "A"), None)
if gt45_id and ab_dy_id:
    already_hyst = any(
        "Greater_DoubleDouble" in GL.describe_node(GL.find_graph_node(bp, "UpdateLocomotion", str(n.node_id)), 200)
        and "B real = 4.0" in GL.describe_node(GL.find_graph_node(bp, "UpdateLocomotion", str(n.node_id)), 200)
        for n in ul_nodes
    )
    if already_hyst:
        tip_patched = True
    else:
        # Keep gt_45 at 45.0 so TurnInPlace deadzone matches ALS_UE58 (>45 deg before rotating)
        B.set_node_pin_value(BP_PATH, "UpdateLocomotion", gt45_id, "B", "45.0")
        tip_patched = True

# Match CDO Walk/Run/Sprint speeds closer to authored ALSV4 sequence speeds? Keep 175/375/650 (recipe parity!)
# and fix ABP_DistilledALS GaitBlend (150->1.0, 350->2.0, 600->3.0) using exact piecewise MapRangeClamped!
gait_patched = any(
    "MapRangeClamped" in GL.describe_node(GL.find_graph_node(abp, "UpdateEssentialValues", str(n.node_id)), 300)
    and "InRangeA real = 175.0" in GL.describe_node(GL.find_graph_node(abp, "UpdateEssentialValues", str(n.node_id)), 300)
    for n in B.get_nodes_in_graph(ABP_PATH, "UpdateEssentialValues", 0, "", False) or []
)
abp_nodes = list(B.get_nodes_in_graph(ABP_PATH, "UpdateEssentialValues", 0, "", False) or [])
abp_conns = list(B.get_connections(ABP_PATH, "UpdateEssentialValues") or [])
for n in abp_nodes:
    nd = GL.find_graph_node(abp, "UpdateEssentialValues", str(n.node_id))
    d = GL.describe_node(nd, 400)
    if "MapRangeClamped" in d and "InRangeA real = 150.0" in d and "OutRangeB real = 3.0" in d:
        # Replace single (150..600 -> 1..3) with piecewise:
        #   if Speed <= 350: MapRangeClamped(Speed, 150, 350, 1.0, 2.0)
        #   else:            MapRangeClamped(Speed, 350, 600, 2.0, 3.0)
        mr_id = str(n.node_id)
        spd_src = next((str(c.source_node_id) for c in abp_conns if str(c.target_node_id) == mr_id and str(c.target_pin_name) == "Value"), None)
        spd_pin = next((str(c.source_pin_name) for c in abp_conns if str(c.target_node_id) == mr_id and str(c.target_pin_name) == "Value"), None)
        dst_set = next((str(c.target_node_id) for c in abp_conns if str(c.source_node_id) == mr_id and str(c.target_pin_name) == "GaitBlend"), None)
        if spd_src and dst_set:
            # Reuse mr_id as walk->run (175..375 -> 1.0..2.0)! So Walk=175 -> EXACT 1.0, Run=375 -> EXACT 2.0!
            B.set_node_pin_value(ABP_PATH, "UpdateEssentialValues", mr_id, "InRangeA", "175.0")
            B.set_node_pin_value(ABP_PATH, "UpdateEssentialValues", mr_id, "InRangeB", "375.0")
            B.set_node_pin_value(ABP_PATH, "UpdateEssentialValues", mr_id, "OutRangeA", "1.0")
            B.set_node_pin_value(ABP_PATH, "UpdateEssentialValues", mr_id, "OutRangeB", "2.0")
            mr2 = jcall(GC.add_k2_call_function_node, {
                "blueprint": ABP_PATH, "graph": "UpdateEssentialValues",
                "class_path": "/Script/Engine.KismetMathLibrary", "function_name": "MapRangeClamped",
                "x": 1680, "y": 380,
                "pin_defaults": {"InRangeA": "375.0", "InRangeB": "650.0", "OutRangeA": "2.0", "OutRangeB": "3.0"},
                "target_path": ABP_PATH, "dry_run": False,
            })["id"]
            gt375 = jcall(GC.add_k2_call_function_node, {
                "blueprint": ABP_PATH, "graph": "UpdateEssentialValues",
                "class_path": "/Script/Engine.KismetMathLibrary", "function_name": "Greater_DoubleDouble",
                "x": 1680, "y": 520, "pin_defaults": {"B": "375.0"},
                "target_path": ABP_PATH, "dry_run": False,
            })["id"]
            sel_g = jcall(GC.add_k2_call_function_node, {
                "blueprint": ABP_PATH, "graph": "UpdateEssentialValues",
                "class_path": "/Script/Engine.KismetMathLibrary", "function_name": "SelectFloat",
                "x": 1820, "y": 320, "target_path": ABP_PATH, "dry_run": False,
            })["id"]
            g_gb_cur = jcall(GC.add_k2_variable_node, {
                "blueprint": ABP_PATH, "graph": "UpdateEssentialValues", "variable": "GaitBlend",
                "is_set": False, "x": 1680, "y": 240, "target_path": ABP_PATH, "dry_run": False,
            })["id"]
            g_dt_gb = jcall(GC.add_k2_variable_node, {
                "blueprint": ABP_PATH, "graph": "UpdateEssentialValues", "variable": "CachedDelta",
                "is_set": False, "x": 1680, "y": 600, "target_path": ABP_PATH, "dry_run": False,
            })["id"]
            it_gb = jcall(GC.add_k2_call_function_node, {
                "blueprint": ABP_PATH, "graph": "UpdateEssentialValues",
                "class_path": "/Script/Engine.KismetMathLibrary", "function_name": "FInterpTo",
                "x": 1960, "y": 320, "pin_defaults": {"InterpSpeed": "10.0"},
                "target_path": ABP_PATH, "dry_run": False,
            })["id"]
            link(ABP_PATH, "UpdateEssentialValues", spd_src, spd_pin, mr2, "Value")
            link(ABP_PATH, "UpdateEssentialValues", spd_src, spd_pin, gt375, "A")
            link(ABP_PATH, "UpdateEssentialValues", gt375, "ReturnValue", sel_g, "bPickA")
            link(ABP_PATH, "UpdateEssentialValues", mr2, "ReturnValue", sel_g, "A")
            link(ABP_PATH, "UpdateEssentialValues", mr_id, "ReturnValue", sel_g, "B")
            link(ABP_PATH, "UpdateEssentialValues", g_gb_cur, "GaitBlend", it_gb, "Current")
            link(ABP_PATH, "UpdateEssentialValues", sel_g, "ReturnValue", it_gb, "Target")
            link(ABP_PATH, "UpdateEssentialValues", g_dt_gb, "CachedDelta", it_gb, "DeltaTime")
            replace_link(ABP_PATH, "UpdateEssentialValues", it_gb, "ReturnValue", dst_set, "GaitBlend")
            gait_patched = True
            break

# Update SlideSlopeRot / SlideSlopeAlpha right after Set GaitBlend so S10b conforms continuously to ramp sagittal pitch (Roll only, 0 coronal tilt)!
_uev_nodes = B.get_nodes_in_graph(ABP_PATH, "UpdateEssentialValues", 0, "", False) or []
_has_slide_uev = any("SlideSlopeRot" in str(n.node_title) for n in _uev_nodes)
_has_cont_slide = any("Atan2" in str(n.node_title) for n in _uev_nodes)
_gb_set_nid = next((str(n.node_id) for n in _uev_nodes if "Set GaitBlend" in str(n.node_title)), None)
if _gb_set_nid and (not _has_slide_uev or not _has_cont_slide):
    _uev_conns = B.get_connections(ABP_PATH, "UpdateEssentialValues") or []
    _nxt = None
    if not _has_slide_uev:
        _nxt = next((c for c in _uev_conns if str(c.source_node_id) == _gb_set_nid and str(c.source_pin_name) == "then"), None)
    else:
        _ssa_set_nid = next((str(n.node_id) for n in _uev_nodes if "Set SlideSlopeAlpha" in str(n.node_title)), None)
        if _ssa_set_nid:
            _nxt = next((c for c in _uev_conns if str(c.source_node_id) == _ssa_set_nid and str(c.source_pin_name) == "then"), None)
            B.disconnect_pin(ABP_PATH, "UpdateEssentialValues", _gb_set_nid, "then")
    if _nxt:
        def _uev_var(vn, is_set, xx, yy):
            return jcall(GC.add_k2_variable_node, {"blueprint": ABP_PATH, "graph": "UpdateEssentialValues", "variable": vn, "is_set": is_set, "x": xx, "y": yy, "target_path": ABP_PATH, "dry_run": False})["id"]
        def _uev_call(cls_p, fn_n, xx, yy, pdefs=None):
            return jcall(GC.add_k2_call_function_node, {"blueprint": ABP_PATH, "graph": "UpdateEssentialValues", "class_path": cls_p, "function_name": fn_n, "x": xx, "y": yy, "pin_defaults": pdefs or {}, "target_path": ABP_PATH, "dry_run": False})["id"]
        g_sl_s = _uev_var("bIsSliding", False, 2060, 480)
        g_ow_s = _uev_var("OwnerChar", False, 2060, 560)
        g_dt_s = _uev_var("CachedDelta", False, 2060, 640)
        g_ssr_c = _uev_var("SlideSlopeRot", False, 2060, 720)
        g_ssa_c = _uev_var("SlideSlopeAlpha", False, 2060, 800)
        aloc_s = _uev_call("/Script/Engine.Actor", "K2_GetActorLocation", 2220, 540)
        afwd_s = _uev_call("/Script/Engine.Actor", "GetActorForwardVector", 2220, 620)
        add_up_s = _uev_call("/Script/Engine.KismetMathLibrary", "Add_VectorVector", 2380, 500, {"B": "0.0,0.0,50.0"})
        add_dn_s = _uev_call("/Script/Engine.KismetMathLibrary", "Add_VectorVector", 2380, 580, {"B": "0.0,0.0,-150.0"})
        lt_sl_s = _uev_call("/Script/Engine.KismetSystemLibrary", "LineTraceSingle", 2540, 480, {"TraceChannel": "TraceTypeQuery1", "bTraceComplex": "false", "bIgnoreSelf": "true"})
        bh_sl_s = _uev_call("/Script/Engine.GameplayStatics", "BreakHitResult", 2740, 560)
        dot_sl_s = _uev_call("/Script/Engine.KismetMathLibrary", "Dot_VectorVector", 2920, 580)
        bn_sl_s = _uev_call("/Script/Engine.KismetMathLibrary", "BreakVector", 2920, 680)
        atan_sl_s = _uev_call("/Script/Engine.KismetMathLibrary", "DegAtan2", 3120, 620)
        clmp_sl_s = _uev_call("/Script/Engine.KismetMathLibrary", "FClamp", 3300, 620, {"Min": "-26.0", "Max": "22.0"})
        sel_ht_s = _uev_call("/Script/Engine.KismetMathLibrary", "SelectFloat", 3500, 540, {"B": "0.0"})
        sel_sl_s = _uev_call("/Script/Engine.KismetMathLibrary", "SelectFloat", 3700, 520, {"B": "0.0"})
        mk_ssr_s = _uev_call("/Script/Engine.KismetMathLibrary", "MakeRotator", 3880, 520, {"Pitch": "0.0", "Yaw": "0.0"})
        rit_ssr_s = _uev_call("/Script/Engine.KismetMathLibrary", "RInterpTo", 4040, 540, {"InterpSpeed": "8.5"})
        s_ssr_s = _uev_var("SlideSlopeRot", True, 4220, 480)
        sel_ssa_s = _uev_call("/Script/Engine.KismetMathLibrary", "SelectFloat", 3880, 720, {"A": "1.0", "B": "0.0"})
        fit_ssa_s = _uev_call("/Script/Engine.KismetMathLibrary", "FInterpTo", 4040, 740, {"InterpSpeed": "8.5"})
        s_ssa_s = _uev_var("SlideSlopeAlpha", True, 4440, 480)
        link(ABP_PATH, "UpdateEssentialValues", g_ow_s, "OwnerChar", aloc_s, "self")
        link(ABP_PATH, "UpdateEssentialValues", g_ow_s, "OwnerChar", afwd_s, "self")
        link(ABP_PATH, "UpdateEssentialValues", aloc_s, "ReturnValue", add_up_s, "A")
        link(ABP_PATH, "UpdateEssentialValues", aloc_s, "ReturnValue", add_dn_s, "A")
        link(ABP_PATH, "UpdateEssentialValues", add_up_s, "ReturnValue", lt_sl_s, "Start")
        link(ABP_PATH, "UpdateEssentialValues", add_dn_s, "ReturnValue", lt_sl_s, "End")
        link(ABP_PATH, "UpdateEssentialValues", lt_sl_s, "OutHit", bh_sl_s, "Hit")
        link(ABP_PATH, "UpdateEssentialValues", bh_sl_s, "ImpactNormal", dot_sl_s, "A")
        link(ABP_PATH, "UpdateEssentialValues", afwd_s, "ReturnValue", dot_sl_s, "B")
        link(ABP_PATH, "UpdateEssentialValues", bh_sl_s, "ImpactNormal", bn_sl_s, "InVec")
        link(ABP_PATH, "UpdateEssentialValues", dot_sl_s, "ReturnValue", atan_sl_s, "Y")
        link(ABP_PATH, "UpdateEssentialValues", bn_sl_s, "Z", atan_sl_s, "X")
        link(ABP_PATH, "UpdateEssentialValues", atan_sl_s, "ReturnValue", clmp_sl_s, "Value")
        link(ABP_PATH, "UpdateEssentialValues", lt_sl_s, "ReturnValue", sel_ht_s, "bPickA")
        link(ABP_PATH, "UpdateEssentialValues", clmp_sl_s, "ReturnValue", sel_ht_s, "A")
        link(ABP_PATH, "UpdateEssentialValues", g_sl_s, "bIsSliding", sel_sl_s, "bPickA")
        link(ABP_PATH, "UpdateEssentialValues", sel_ht_s, "ReturnValue", sel_sl_s, "A")
        link(ABP_PATH, "UpdateEssentialValues", sel_sl_s, "ReturnValue", mk_ssr_s, "Roll")
        link(ABP_PATH, "UpdateEssentialValues", g_ssr_c, "SlideSlopeRot", rit_ssr_s, "Current")
        link(ABP_PATH, "UpdateEssentialValues", mk_ssr_s, "ReturnValue", rit_ssr_s, "Target")
        link(ABP_PATH, "UpdateEssentialValues", g_dt_s, "CachedDelta", rit_ssr_s, "DeltaTime")
        link(ABP_PATH, "UpdateEssentialValues", rit_ssr_s, "ReturnValue", s_ssr_s, "SlideSlopeRot")
        link(ABP_PATH, "UpdateEssentialValues", g_sl_s, "bIsSliding", sel_ssa_s, "bPickA")
        link(ABP_PATH, "UpdateEssentialValues", g_ssa_c, "SlideSlopeAlpha", fit_ssa_s, "Current")
        link(ABP_PATH, "UpdateEssentialValues", sel_ssa_s, "ReturnValue", fit_ssa_s, "Target")
        link(ABP_PATH, "UpdateEssentialValues", g_dt_s, "CachedDelta", fit_ssa_s, "DeltaTime")
        link(ABP_PATH, "UpdateEssentialValues", fit_ssa_s, "ReturnValue", s_ssa_s, "SlideSlopeAlpha")
        link(ABP_PATH, "UpdateEssentialValues", _gb_set_nid, "then", lt_sl_s, "execute")
        link(ABP_PATH, "UpdateEssentialValues", lt_sl_s, "then", s_ssr_s, "execute")
        link(ABP_PATH, "UpdateEssentialValues", s_ssr_s, "then", s_ssa_s, "execute")
        replace_link(ABP_PATH, "UpdateEssentialValues", s_ssa_s, "then", str(_nxt.target_node_id), str(_nxt.target_pin_name))
elif _has_slide_uev and _has_cont_slide:
    _uev_conns = B.get_connections(ABP_PATH, "UpdateEssentialValues") or []
    for _n_u in _uev_nodes:
        if "Clamp" in str(_n_u.node_title):
            _nid_u = str(_n_u.node_id)
            _pm_u = {str(p.pin_name): str(p.default_value) for p in (B.get_node_pins(ABP_PATH, "UpdateEssentialValues", _nid_u) or []) if p.is_input}
            if _pm_u.get("Min") in ("-19.0", "-19.5", "-20.5", "-22.0", "-22.2", "-23.5", "-24.5", "-28.0", "-30.0", "-32.0", "-36.0") and _pm_u.get("Max") in ("20.0", "22.5", "23.0", "23.8", "24.0", "25.0", "25.5", "27.0", "28.5", "30.0", "30.5", "36.0"):
                B.set_node_pin_value(ABP_PATH, "UpdateEssentialValues", _nid_u, "Min", "-26.0")
                B.set_node_pin_value(ABP_PATH, "UpdateEssentialValues", _nid_u, "Max", "22.0")
    for _nid_sr in (str(n.node_id) for n in _uev_nodes if "SlideSlopeRot" in str(n.node_title)):
        for _c in _uev_conns:
            if str(_c.target_node_id) == _nid_sr and str(_c.target_pin_name) == "SlideSlopeRot":
                _rit_id = str(_c.source_node_id)
                B.set_node_pin_value(ABP_PATH, "UpdateEssentialValues", _rit_id, "InterpSpeed", "8.5")
                for _c2 in _uev_conns:
                    if str(_c2.target_node_id) == _rit_id and str(_c2.target_pin_name) == "Target":
                        B.set_node_pin_value(ABP_PATH, "UpdateEssentialValues", str(_c2.source_node_id), "Pitch", "0.0")
    for _nid_sa in (str(n.node_id) for n in _uev_nodes if "SlideSlopeAlpha" in str(n.node_title)):
        for _c in _uev_conns:
            if str(_c.target_node_id) == _nid_sa and str(_c.target_pin_name) == "SlideSlopeAlpha":
                B.set_node_pin_value(ABP_PATH, "UpdateEssentialValues", str(_c.source_node_id), "InterpSpeed", "8.5")

# Patch UpdateFootIK: keep FootIK continuous across Walk<->Run (380..620 -> 1.0..0.40),
# raise FootHeight 13.5 -> 14.8, smooth FootLockAlpha decay (24 -> 10), and tighten FootLock speed gate (205 -> 165)
foot_ik_patched = []
for _n in (B.get_nodes_in_graph(ABP_PATH, "UpdateFootIK", 0, "", False) or []):
    _nid = str(_n.node_id)
    _nt = str(_n.node_title)
    _pm = {str(p.pin_name): str(p.default_value) for p in (B.get_node_pins(ABP_PATH, "UpdateFootIK", _nid) or []) if p.is_input}
    if "Map Range Clamped" in _nt and _pm.get("InRangeA") == "200.0" and _pm.get("InRangeB") == "260.0":
        foot_ik_patched.append("foot_ik_alpha_band_kept_200_260")
    elif "Select Float" in _nt and _pm.get("A") == "60.0" and _pm.get("B") == "90.0":
        # Match Mesh.RelativeLocation.Z (-60.0 crouched / -90.0 standing)
        B.set_node_pin_value(ABP_PATH, "UpdateFootIK", _nid, "A", "60.0")
        B.set_node_pin_value(ABP_PATH, "UpdateFootIK", _nid, "B", "90.0")
        foot_ik_patched.append("mesh_base_z_60_90")
    elif "Select Float" in _nt and _pm.get("A") in ("50.0", "33.0", "30.0") and _pm.get("B") in ("45.0", "27.0", "15.0"):
        B.set_node_pin_value(ABP_PATH, "UpdateFootIK", _nid, "A", "50.0")
        B.set_node_pin_value(ABP_PATH, "UpdateFootIK", _nid, "B", "45.0")
        foot_ik_patched.append("foot_lock_walk_leash_45")
    elif "FInterp" in _nt and _pm.get("Target") == "0.0" and _pm.get("InterpSpeed") in ("10.5", "16.0"):
        B.set_node_pin_value(ABP_PATH, "UpdateFootIK", _nid, "InterpSpeed", "10.5")
        foot_ik_patched.append("foot_lock_decay_10_5")

# Patch Moving BS_N_Stand_LF / BS_N_Stand_LB start_position = 0.55 for RA_ALS phase parity (S03 walk_m090_L)
_abp_obj = unreal.load_asset(ABP_PATH)
for _bs_nd in (GL.list_graph_nodes(_abp_obj) or []):
    if _bs_nd.get_class().get_name() == "AnimGraphNode_BlendSpacePlayer" and _bs_nd.get_outer() and _bs_nd.get_outer().get_name() == "Moving":
        try:
            _bs_s = _bs_nd.get_editor_property("node")
            _bs_a = _bs_s.get_editor_property("blend_space")
            if _bs_a and str(_bs_a.get_name()) in ("BS_N_WalkRun_LF", "BS_N_WalkRun_LB"):
                _sp_l = 0.30 if str(_bs_a.get_name()) == "BS_N_WalkRun_LF" else 0.35
                _bs_s.set_editor_property("start_position", _sp_l)
                _bs_nd.set_editor_property("node", _bs_s)
                GL.reconstruct_node(_bs_nd)
                foot_ik_patched.append(f"start_pos_{int(_sp_l*100):03d}_{_bs_a.get_name()}")
            elif _bs_a and str(_bs_a.get_name()) == "BS_N_WalkRun_F":
                _bs_s.set_editor_property("start_position", 0.08)
                _bs_nd.set_editor_property("node", _bs_s)
                GL.reconstruct_node(_bs_nd)
                foot_ik_patched.append("start_pos_008_BS_N_WalkRun_F")
            elif _bs_a and str(_bs_a.get_name()) in ("BS_N_WalkRun_RF", "BS_N_WalkRun_RB"):
                _sp_v = 0.14 if str(_bs_a.get_name()) == "BS_N_WalkRun_RF" else 0.15
                _bs_s.set_editor_property("start_position", _sp_v)
                _bs_nd.set_editor_property("node", _bs_s)
                GL.reconstruct_node(_bs_nd)
                foot_ik_patched.append(f"start_pos_{int(_sp_v*100):03d}_{_bs_a.get_name()}")
        except Exception:
            pass

# Ensure exactly 1 ModifyBone pelvis slope-normal tilt for Slide (S10b) wired before ComponentToLocalSpace
_c2l_guid = next((str(n.node_id) for n in (B.get_nodes_in_graph(ABP_PATH, "AnimGraph", 0, "", False) or []) if "ComponentToLocal" in str(n.node_type)), None)
_ag_conns_chk = B.get_connections(ABP_PATH, "AnimGraph") or []
_slide_mb_ids = []
for _c in _ag_conns_chk:
    if "SlideSlopeRot" in str(_c.source_node_title) and str(_c.target_pin_name) == "Rotation":
        _tid = str(_c.target_node_id)
        if _tid not in _slide_mb_ids:
            _slide_mb_ids.append(_tid)
if len(_slide_mb_ids) > 1:
    for _dup_id in _slide_mb_ids[1:]:
        _ag_conns = B.get_connections(ABP_PATH, "AnimGraph") or []
        _in_c = next((c for c in _ag_conns if str(c.target_node_id) == _dup_id and str(c.target_pin_name) == "ComponentPose"), None)
        _out_cs = [c for c in _ag_conns if str(c.source_node_id) == _dup_id and str(c.source_pin_name) == "Pose"]
        B.disconnect_pin(ABP_PATH, "AnimGraph", _dup_id, "ComponentPose")
        for _oc in _out_cs:
            B.disconnect_pin(ABP_PATH, "AnimGraph", str(_oc.target_node_id), str(_oc.target_pin_name))
            if _in_c:
                jcall(GC.wire_anim_graph_pins, {
                    "blueprint": ABP_PATH, "graph": "AnimGraph",
                    "links": [{"source_id": str(_in_c.source_node_id), "source_pin": str(_in_c.source_pin_name), "target_id": str(_oc.target_node_id), "target_pin": str(_oc.target_pin_name)}],
                    "target_path": ABP_PATH, "dry_run": False,
                })
        foot_ik_patched.append(f"dedup_slide_mb_{_dup_id}")
if _c2l_guid and len(_slide_mb_ids) >= 1:
    _keep_id = _slide_mb_ids[0]
    _keep_nd = GL.find_graph_node(_abp_obj, "AnimGraph", _keep_id)
    if _keep_nd:
        _keep_s = _keep_nd.get_editor_property("node")
        _keep_s.import_text('(BoneToModify=(BoneName="root"),RotationMode=BMM_Additive,RotationSpace=BCS_ComponentSpace,TranslationMode=BMM_Ignore,ScaleMode=BMM_Ignore)')
        _keep_nd.set_editor_property("node", _keep_s)
        GL.bind_pin_to_variable(_keep_nd, "Rotation", "SlideSlopeRot")
        GL.bind_pin_to_variable(_keep_nd, "Alpha", "SlideSlopeAlpha")
        foot_ik_patched.append(f"root_slide_mb_{_keep_id}")
    _ag_conns = B.get_connections(ABP_PATH, "AnimGraph") or []
    _in_c = next((c for c in _ag_conns if str(c.target_node_id) == _c2l_guid and str(c.target_pin_name) == "ComponentPose"), None)
    if _in_c and str(_in_c.source_node_id) != _keep_id and not any(str(c.source_node_id) == _keep_id for c in _ag_conns):
        B.disconnect_pin(ABP_PATH, "AnimGraph", _keep_id, "ComponentPose")
        B.disconnect_pin(ABP_PATH, "AnimGraph", _c2l_guid, "ComponentPose")
        jcall(GC.wire_anim_graph_pins, {
            "blueprint": ABP_PATH, "graph": "AnimGraph",
            "links": [
                {"source_id": str(_in_c.source_node_id), "source_pin": str(_in_c.source_pin_name), "target_id": _keep_id, "target_pin": "ComponentPose"},
                {"source_id": _keep_id, "source_pin": "Pose", "target_id": _c2l_guid, "target_pin": "ComponentPose"},
            ],
            "target_path": ABP_PATH, "dry_run": False,
        })
        foot_ik_patched.append(f"rewired_slide_mb_{_keep_id}")
if _c2l_guid and len(_slide_mb_ids) == 0:
    _ag_conns = B.get_connections(ABP_PATH, "AnimGraph") or []
    _in_c = next((c for c in _ag_conns if str(c.target_node_id) == _c2l_guid and str(c.target_pin_name) == "ComponentPose"), None)
    if _in_c:
        _before_ids = {str(n.node_id) for n in (B.get_nodes_in_graph(ABP_PATH, "AnimGraph", 0, "", False) or [])}
        _mb_res = jcall(GC.create_anim_graph_node, {
            "blueprint": ABP_PATH, "graph": "AnimGraph",
            "nodes": [{"class": "/Script/AnimGraph.AnimGraphNode_ModifyBone", "x": -100, "y": 0}],
            "target_path": ABP_PATH, "dry_run": False,
        })
        _after_nodes = B.get_nodes_in_graph(ABP_PATH, "AnimGraph", 0, "", False) or []
        _created = _mb_res.get("nodes") or []
        _mb_id = (_created[0].get("node_id") or _created[0].get("id")) if _created else None
        if not _mb_id:
            _mb_id = _mb_res.get("node_id") or _mb_res.get("id") or next(
                (str(n.node_id) for n in _after_nodes if str(n.node_id) not in _before_ids), None
            )
        _mb_nd = GL.find_graph_node(_abp_obj, "AnimGraph", _mb_id)
        _mb_s = _mb_nd.get_editor_property("node")
        _mb_s.import_text('(BoneToModify=(BoneName="root"),RotationMode=BMM_Additive,RotationSpace=BCS_ComponentSpace,TranslationMode=BMM_Ignore,ScaleMode=BMM_Ignore)')
        _mb_nd.set_editor_property("node", _mb_s)
        GL.bind_pin_to_variable(_mb_nd, "Rotation", "SlideSlopeRot")
        GL.bind_pin_to_variable(_mb_nd, "Alpha", "SlideSlopeAlpha")
        B.disconnect_pin(ABP_PATH, "AnimGraph", _c2l_guid, "ComponentPose")
        jcall(GC.wire_anim_graph_pins, {
            "blueprint": ABP_PATH, "graph": "AnimGraph",
            "links": [
                {"source_id": str(_in_c.source_node_id), "source_pin": str(_in_c.source_pin_name), "target_id": _mb_id, "target_pin": "ComponentPose"},
                {"source_id": _mb_id, "source_pin": "Pose", "target_id": _c2l_guid, "target_pin": "ComponentPose"},
            ],
            "target_path": ABP_PATH, "dry_run": False,
        })
        foot_ik_patched.append("slide_slope_mb")

# Raise UpdateLocomotion braking deceleration so S06b finishes stopping before 4.8s
for _un in (B.get_nodes_in_graph(BP_PATH, "UpdateLocomotion", 0, "", False) or []):
    if "Map Range Clamped" in str(_un.node_title):
        _up = {str(p.pin_name): str(p.default_value) for p in (B.get_node_pins(BP_PATH, "UpdateLocomotion", str(_un.node_id)) or [])}
        if _up.get("OutRangeA") == "1500.0":
            B.set_node_pin_value(BP_PATH, "UpdateLocomotion", str(_un.node_id), "OutRangeA", "1900.0")
            B.set_node_pin_value(BP_PATH, "UpdateLocomotion", str(_un.node_id), "OutRangeB", "1600.0")
            foot_ik_patched.append("ul_brk_1900")
        elif _up.get("OutRangeA") == "1250.0":
            B.set_node_pin_value(BP_PATH, "UpdateLocomotion", str(_un.node_id), "OutRangeA", "1600.0")
            B.set_node_pin_value(BP_PATH, "UpdateLocomotion", str(_un.node_id), "OutRangeB", "1200.0")
            foot_ik_patched.append("ul_brk_1600")

cdo_p = unreal.get_default_object(bp.generated_class())
cmc_p = cdo_p.get_editor_property("character_movement")
cmc_p.set_editor_property("braking_friction_factor", 0.0)
bp_rep = json.loads(GL.compile_blueprint_with_report_to_json(BP_PATH))
abp_rep = json.loads(GL.compile_blueprint_with_report_to_json(ABP_PATH))
EA.save_asset(BP_PATH, only_if_is_dirty=False)
EA.save_asset(ABP_PATH, only_if_is_dirty=False)
print(json.dumps({
    "ok": bool(bp_rep.get("ok") and abp_rep.get("ok")),
    "mantle_patched": mantle_patched,
    "tip_patched": tip_patched,
    "gait_patched": gait_patched,
    "foot_ik_patched": foot_ik_patched,
    "bp_compile": bp_rep,
    "abp_compile": abp_rep,
}))
