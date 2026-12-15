"""Offline checks for build/layering.py: parts from a profile, weights inferred from a pose, the node text.

python tools/anim-build/tests/test_layering.py      (exit 1 on any failure)
"""
import math, os, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "build"))
import layering  # noqa: E402

FAILS = []


def check(name, cond, got=None):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"   got: {got}"))
    if not cond:
        FAILS.append(name)


def chain(role, side, bones, tip=None):
    return {"role": role, "side": side, "start": bones[0], "end": bones[-1], "tip": tip or bones[-1], "bones": bones}


# neutral names: the parts come from the chains' roles, not from bone names
PROF = {"pelvis": "P", "height": 170.0, "forward": [0, 1, 0], "chains": [
    chain("leg", "L", ["LT", "LC", "LF"]), chain("leg", "R", ["RT", "RC", "RF"]),
    chain("spine", "C", ["S1", "S2", "S3"]), chain("neck_head", "C", ["N"], "H"),
    chain("arm", "L", ["LCl", "LU", "LL", "LH"]), chain("arm", "R", ["RCl", "RU", "RL", "RH"]),
    chain("helper", "C", ["IK"]), chain("tail", "C", ["T1", "T2"])]}

lay = layering.parts_from_profile(PROF)
names = [p["name"] for p in lay["parts"]]
check("parts: Legs, Pelvis, Spine, Head, Arm_L, Arm_R, and the tail chain", names == ["Legs", "Pelvis", "Spine", "Head", "Arm_L", "Arm_R", "T1"], names)
check("legs part has both thighs as roots", lay["parts"][0]["roots"] == ["LT", "RT"], lay["parts"][0])
check("helpers are not parts", "IK" not in names)
check("hand IK: left to right and right to left, upper/lower/hand from the arm chain",
      [(k["side"], k["upper"], k["lower"], k["hand"], k["main"]) for k in lay["hand_ik"]] == [("L", "LU", "LL", "LH", "RH"), ("R", "RU", "RL", "RH", "LH")],
      lay["hand_ik"])
check("aim bones are the spine chain", lay["aim_bones"] == ["S1", "S2", "S3"], lay["aim_bones"])

ID = [0.0, 0.0, 0.0, 1.0]


def rot_z(deg):
    return [0.0, 0.0, math.sin(math.radians(deg) / 2), math.cos(math.radians(deg) / 2)]


def pose(hand_l, hand_r, arm_l_deg=0.0, arm_r_deg=0.0):
    b = {n: {"pos": [0, 0, 100], "rot": ID} for n in ["P", "S1", "S2", "N", "LCl", "LU", "LL", "RCl", "RU", "RL"]}
    b["S3"] = {"pos": [0, 0, 140], "rot": ID}
    for n in ["LU", "LL"]:
        b[n] = {"pos": [0, 0, 130], "rot": rot_z(arm_l_deg)}
    for n in ["RU", "RL"]:
        b[n] = {"pos": [0, 0, 130], "rot": rot_z(arm_r_deg)}
    b["LH"] = {"pos": hand_l, "rot": rot_z(arm_l_deg)}
    b["RH"] = {"pos": hand_r, "rot": rot_z(arm_r_deg)}
    return b


base = pose([-25, 0, 90], [25, 0, 90])
# a rifle: both arms raised forward at chest height, hands 16 cm apart, ~45-50 cm in front of the chest
rifle = layering.infer_defaults(lay, PROF, pose([-5, 50, 135], [10, 45, 130], 60, 70), base)
check("rifle: legs and pelvis keep locomotion (W 0, always additive)", rifle["parts"]["Legs"][:2] == (0.0, 1.0) and rifle["parts"]["Pelvis"][:2] == (0.0, 1.0), rifle["parts"])
check("rifle: both arms override (W 1, Add 0)", rifle["parts"]["Arm_L"][:2] == (1.0, 0.0) and rifle["parts"]["Arm_R"][:2] == (1.0, 0.0), rifle["parts"])
check("rifle: arms in mesh space (hands raised to the chest)", rifle["parts"]["Arm_L"][2] == 0 and rifle["parts"]["Arm_R"][2] == 0, rifle["why"])
check("rifle: left hand IK on, right off", rifle["hand_ik"] == {"L": 1.0, "R": 0.0}, rifle["hand_ik"])
check("rifle: spine and head overlay + locomotion delta", rifle["parts"]["Spine"] == (1.0, 1.0, 0.0), rifle["parts"]["Spine"])
# a box held low in front, hands 60 cm apart -> local space, no hand IK (GASPALS' box: LS 1, IK 0)
box = layering.infer_defaults(lay, PROF, pose([-30, 20, 120], [30, 20, 120], 50, 50), base)
check("box: arms follow the torso (LS 1)", box["parts"]["Arm_L"][2] == 1.0 and box["parts"]["Arm_R"][2] == 1.0, box["why"])
check("box: no hand IK (hands too far apart)", box["hand_ik"]["L"] == 0.0, box["why"])
# a torch raised in the right hand, the left arm hanging
torch = layering.infer_defaults(lay, PROF, pose([-25, 0, 90], [30, 30, 150], 0, 80), base)
check("torch: hanging left arm keeps the walk's swing (Add 1, LS 1)", torch["parts"]["Arm_L"] == (1.0, 1.0, 1.0), torch["parts"])
check("torch: raised right arm overrides in mesh space", torch["parts"]["Arm_R"] == (1.0, 0.0, 0.0), torch["parts"])
check("torch: no hand IK (one hand)", torch["hand_ik"] == {"L": 0.0, "R": 0.0}, torch["hand_ik"])
check("torch: fingers of the forward hand only", torch["hands"] == {"L": 0.0, "R": 1.0}, torch["hands"])
# hands tied behind the back: close together but not in front -> no hand IK (GASPALS: 0)
tied = layering.infer_defaults(lay, PROF, pose([-4, -20, 110], [4, -20, 110], 40, 40), base)
check("hands tied behind: no hand IK, no overlay fingers", tied["hand_ik"]["L"] == 0.0 and tied["hands"] == {"L": 0.0, "R": 0.0}, (tied["hand_ik"], tied["hands"]))
# the base pose as overlay: both arms hang -> overlay + full delta = the locomotion
idle = layering.infer_defaults(lay, PROF, base, base)
check("base as overlay: both arms hang, full delta", idle["parts"]["Arm_L"][1] == 1 and idle["parts"]["Arm_R"][1] == 1, idle["parts"])

authored = layering.from_curves(lay, {"Layering_Arm_L": 1, "Layering_Arm_R": 1, "Layering_Spine": 1, "Layering_Spine_Add": 1,
                                      "Layering_Head": 1, "Layering_Head_Add": 1, "Enable_HandIK_L": 1, "Layering_Hand_L": 1,
                                      "Layering_Hand_R": 1})
hit, tot, rows = layering.agreement(rifle, authored)
check("agreement: the rifle inference matches GASPALS-style authored rifle curves", hit == tot, rows)
check("from_curves: a missing curve reads 0", authored["parts"]["Spine"][0] == 1 and authored["parts"]["Legs"][0] == 0.0)
check("from_curves: legs / pelvis always additive", authored["parts"]["Pelvis"][1] == 1.0)

txt = layering.node_text(lay, rifle, overlay=("/Game/A.A", 0.5), base=("/Game/B.B", 0.0))
check("node text: every part with its ALS curve names", all(f'WeightCurve="Layering_{n}"' in txt for n in names), txt[:300])
check("node text: LS curve only on arms", txt.count("LocalSpaceCurve=") == 2, txt.count("LocalSpaceCurve="))
check("node text: legs / pelvis have no additive curve, full delta", txt.count("AdditiveCurve=None,DefaultWeight=0.0,DefaultAdditive=1.0") == 2, txt[:400])
check("node text: overlay and base assets", 'OverlaySequence="/Game/A.A",OverlayTime=0.5' in txt and 'BaseSequence="/Game/B.B"' in txt)
check("node text: balanced parentheses", txt.count("(") == txt.count(")"))

# per-state base poses (GASPALS' SM_BasePoses) keep the node's slot order; a missing slot stays a slot
st = layering.node_text(lay, rifle, overlay=("/Game/A.A", 0.5), base=("/Game/B.B", 0.0),
                 base_poses=[["/Game/SI.SI", 0.0], ["/Game/SM.SM", 0.0], None, ["/Game/CM.CM", 0.0]],
                 overlay_idle=("/Game/AI.AI", 0.0))
check("node text: base poses in stand idle / move, crouch idle / move order, missing slot kept",
      'BasePoses=((Sequence="/Game/SI.SI",Time=0.0),(Sequence="/Game/SM.SM",Time=0.0),(Sequence=None,Time=0.0),'
      '(Sequence="/Game/CM.CM",Time=0.0))' in st)
check("node text: overlay idle variant", 'OverlayIdleSequence="/Game/AI.AI",OverlayIdleTime=0.0' in st)
check("node text: per-state text balanced", st.count("(") == st.count(")"))
check("node text: lean blend space", 'LeanBlendSpace="/Game/L.L"' in layering.node_text(lay, rifle, lean="/Game/L.L"))

# overlay sets from pose names (GASPALS' ABP_Overlay_* tables; checked against the live tables: 125 cells, 0 differ)
import overlay_sets as OS  # noqa: E402
names = ["Pose_Gun_Stand_Relax_Idle", "Pose_Gun_Stand_Relax_Move", "Pose_Gun_Stand_Relax_Walk", "Pose_Gun_Stand_Relax_Run",
         "Pose_Gun_Stand_Aim_Idle", "Pose_Gun_Stand_Aim_Move", "Pose_Gun_Crouch_Relax", "Pose_Gun_Crouch_Aim",
         "Pose_Base_Stand", "Pose_Box_Stand_Idle", "Pose_Box_Stand_Move", "Pose_Box_Crouch"]
sets = {x["name"]: x for x in OS.sets_from({n: "/P/" + n for n in names})}
g, box, base = sets["Gun"], sets["Box"], sets["Base"]
check("sets: an explicit Walk wins over Move", g["table"]["Relax_Stand_Walk"] == "Pose_Gun_Stand_Relax_Walk")
check("sets: one crouched pose fills both crouched slots",
      g["table"]["Aim_Crouch_Idle"] == g["table"]["Aim_Crouch_Move"] == "Pose_Gun_Crouch_Aim")
check("sets: a stateless standing pose fills idle and walk",
      base["table"].get("Relax_Stand_Idle") == base["table"].get("Relax_Stand_Walk") == "Pose_Base_Stand")
check("sets: aiming poses make a set that can aim; none, one that cannot", g["can_aim"] and not box["can_aim"])
check("sets: sprint falls back to run", OS.resolve(g["table"], True, 0, 3) == "Pose_Gun_Stand_Relax_Run")
check("sets: a missing ready mode falls back to relaxed", OS.resolve(g["table"], True, 1, 1) == "Pose_Gun_Stand_Relax_Walk")
check("sets: aiming run falls back to aiming walk (Move)", OS.resolve(g["table"], True, 2, 2) == "Pose_Gun_Stand_Aim_Move")
check("sets: a set that cannot aim shows relaxed in every mode", OS.resolve(box["table"], False, 2, 1) == "Pose_Box_Stand_Move")

print(f"\n{len(FAILS)} failure(s)")
sys.exit(1 if FAILS else 0)
