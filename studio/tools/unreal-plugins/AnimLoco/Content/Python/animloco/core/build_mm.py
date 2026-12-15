"""Stage D, motion-matching branch, animation layer: an ABP that motion-matches one database (built by
build_posesearch.py --combine) with a Pose History that generates its own trajectory. Bones from the rig profile.

python build_mm.py <intake_dir> <skeleton path> --folder /Game/_AnimBuild/<N> --name <N> --database <PSD path>
"""
import argparse, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from mcp_client import Editor  # noqa: E402


# Stride scale = locomotion speed / clip root-motion speed explodes on the first frames of a start (root motion ~0)
# and threw the feet ~1 m in one frame; clamp and smooth it.
STRIDE_SCALE_MODIFIER = "(bClampResult=True,ClampMin=0.6,ClampMax=1.4,bInterpResult=True,InterpSpeedIncreasing=5.0,InterpSpeedDecreasing=15.0)"
# Foot placement: GASP SandboxCharacter_CMC_ABP's PlantSettings_Default / InterpolationSettings_Default and its node's
# pelvis and trace settings (read 2026-11-04). GASP drives plant speed from contact curves (Manual); Graph mode here,
# since an arbitrary pack has no such curve.
FOOT_PLACEMENT = {
    # GASPALS' own node (ABP_SandboxCharacter, read 2026-11-19): plant below 60 (the foot-speed curve's units), not 1.
    # At 1 a foot was almost never planted: on a mouse swing the planted feet moved 127-170 cm/s, GASPALS' 35-45
    "plant": "(SpeedThreshold=60.0,DistanceToGround=10.0,LockType=PivotAroundBall,UnplantRadius=20.0,ReplantRadiusRatio=0.2,"
             "UnplantAngle=60.0,ReplantAngleRatio=0.2,MaxExtensionRatio=0.5,MinExtensionRatio=0.2,UnalignmentSpeedThreshold=200.0,"
             "AnkleTwistReduction=0.75)",
    "interpolation": "(UnplantLinearStiffness=200.0,UnplantLinearDamping=1.0,UnplantAngularStiffness=179.0,UnplantAngularDamping=1.0,"
                     "SeparationStiffness=1000.0,SeparationDamping=1.0,FloorLinearStiffness=1000.0,FloorLinearDamping=1.0,"
                     "FloorAngularStiffness=450.0,FloorAngularDamping=1.0,bEnableFloorInterpolation=True,bEnableSeparationInterpolation=True)",
    "pelvis": "(MaxOffset=250.0,LinearStiffness=100.0,LinearDamping=1.0,HorizontalRebalancingWeight=0.3,MaxOffsetHorizontal=10.0,"
              "HeelLiftRatio=0.5,PelvisHeightMode=AllLegs,ActorMovementCompensationMode=SuddenMotionOnly,bEnableInterpolation=True,"
              "bDisablePelvisOffsetInAir=True)",
    "trace": "(StartOffset=-75.0,EndOffset=100.0,SweepRadius=5.0,MaxGroundPenetration=20.0)",
}
# Offset Root Bone: GASP SandboxCharacter_CMC_ABP's node (read 2026-11-05). Without it turn-in-place clips turned the
# root while the capsule stayed: after a stop the pelvis drifted ~1 m and snapped back. GASP's translation radius is the
# cvar DDCvar.OffsetRootBone.TranslationRadius, default 0: only the rotation is offset. A 30 cm radius let the pelvis
# slide ~1.6 m/s against the capsule on turns and stops. Translation mode / halflife / clamp are switched per state by
# UAnimBuildMotionMatchingAnimInstance (GASP's bound functions); the values here are the moving-on-ground ones.
# Rotation: GASP accumulates and corrects through its Steering nodes (ProceduralTargetTime 0.2 s, a half-life); here
# the rotation interpolates back outside pivots, at that half-life (GASP's own node value 0.1 swung a 90 deg remainder
# off at 1000-1400 deg/s, 2026-11-17).
OFFSET_ROOT = {"EvaluationMode": "Graph", "TranslationMode": "Interpolate", "RotationMode": "Accumulate",
               "TranslationHalflife": 0.3, "RotationHalfLife": 0.2, "MaxTranslationError": 0.0,
               "TranslationSpeedRatio": 0.5, "RotationSpeedRatio": 0.5, "bOnGround": "True"}
# GASP's node as it is (ABP_SandboxCharacter, read 2026-11-19), with its per-sample Steering (--sample-steering):
# the 0.2 / 0.3 / 0 above were tuned for the ALS rotation before the locomotion redo
OFFSET_ROOT_GASP = dict(OFFSET_ROOT, TranslationHalflife=0.2, RotationHalfLife=0.1, MaxTranslationError=30.0)


def hinge_axis(bones, pos, rot):
    """The knee's bend axis in the knee bone's local space (X / Y / Z): the normal of the thigh-knee-foot plane,
    rotated into the knee bone's frame, rounded to its dominant axis. Leg IK needs it (GASP's UEFN legs: Z)."""
    if len(bones) < 3 or not rot.get(bones[-2]):
        return "Z"
    a, b, c = pos[bones[0]], pos[bones[-2]], pos[bones[-1]]
    u = [b[i] - a[i] for i in range(3)]
    v = [c[i] - b[i] for i in range(3)]
    n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
    x, y, z, w = rot[bones[-2]]
    # rotate n by the inverse of the knee's world rotation
    qx, qy, qz, qw = -x, -y, -z, w
    t = [2 * (qy * n[2] - qz * n[1]), 2 * (qz * n[0] - qx * n[2]), 2 * (qx * n[1] - qy * n[0])]
    loc = [n[0] + qw * t[0] + (qy * t[2] - qz * t[1]), n[1] + qw * t[1] + (qz * t[0] - qx * t[2]),
           n[2] + qw * t[2] + (qx * t[1] - qy * t[0])]
    return "XYZ"[max(range(3), key=lambda i: abs(loc[i]))]


def stride_setup(intake, skeleton, prof):
    """Stride-warping bones from the profile: each leg's thigh (chain start) and FK foot (chain end), its IK foot = the
    helper-chain bone sitting on the FK foot in the reference pose, the IK root = that bone's parent."""
    skel = next(s for s in json.load(open(os.path.join(intake, "skeletons.json"), encoding="utf-8"))["skeletons"]
                if s["path"] == skeleton)
    pos = {b["name"]: b["pos"] for b in skel["bones"]}
    rot = {b["name"]: b.get("rot") for b in skel["bones"]}
    parent = {b["name"]: b["parent"] for b in skel["bones"]}
    helpers = {b for c in prof["chains"] if c["role"] == "helper" for b in c["bones"]}
    feet, roots = [], set()
    for c in prof["chains"]:
        if c["role"] != "leg":
            continue
        fk = c["end"]
        ik = min(helpers, key=lambda h: sum((pos[h][i] - pos[fk][i]) ** 2 for i in range(3)), default=None)
        if not ik or sum((pos[ik][i] - pos[fk][i]) ** 2 for i in range(3)) > 1.0:
            return None
        feet.append({"thigh": c["start"], "fk": fk, "ik": ik, "ball": c["tip"], "limb_bones": max(2, len(c["bones"]) - 1),
                     "hinge": hinge_axis(c["bones"], pos, rot)})
        roots.add(parent[ik])
    if len(roots) != 1:
        return None
    spine = next((c["bones"] for c in prof["chains"] if c["role"] == "spine"), [])
    return {"pelvis": prof["pelvis"], "ik_root": roots.pop(), "feet": feet, "spine": spine}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("intake")
    ap.add_argument("skeleton")
    ap.add_argument("--folder", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--database", required=True)
    # GASP's Motion Matching node (ABP_SandboxCharacter, read 2026-11-17): 0.5 s HermiteCubic blends with the
    # skeleton's FastFeet+Root_Weight blend profile, play rate 0.85-1.15. 0.2 s linear blends without a profile
    # crossfaded legs in opposite phases on fast direction changes (hand test 2026-11-17)
    ap.add_argument("--blend-time", type=float, default=0.5)
    ap.add_argument("--blend-profile", default="FastFeet+Root_Weight", help="the skeleton's blend profile for the Motion Matching blends ('' for none)")
    ap.add_argument("--warping", action="store_true", help="add L4 stride warping (needs IK foot bones)")
    ap.add_argument("--orientation", action="store_true", help="with --warping: add orientation warping (needs a spine chain)")
    ap.add_argument("--foot-placement", action="store_true", help="with --warping: add foot placement")
    ap.add_argument("--fp-trace", help="override the foot-placement TraceSettings text")
    ap.add_argument("--no-contact-curves", action="store_true", help="infer plant speed from the pose even if contact curves exist")
    ap.add_argument("--no-stride", action="store_true", help="with --warping: leave stride warping out")
    ap.add_argument("--offset-root", action="store_true", help="with --warping: add Offset Root Bone (GASP's stop/turn fix)")
    ap.add_argument("--sample-steering", action="store_true", help="with --offset-root and --orientation: GASP's per-sample orientation warping + steering chain inside the Motion Matching node (AnimBuild Sample Driver)")
    ap.add_argument("--overlay", help="ALS-GASP upper-body overlay: <AnimSequence object path>@<time s>")
    ap.add_argument("--overlay-weight", type=float, default=1.0)
    ap.add_argument("--lean-blendspace", help="an additive 1D blend space for the movement lean (GASPALS: BS1D_Additive_Lean_Run)")
    ap.add_argument("--layering", help="ALS-GASP full layering: overlays_<N>.json from build_overlays.py")
    ap.add_argument("--layering-overlay", help="with --layering: the overlay shown by default (its name; default the first)")
    ap.add_argument("--slot", action="store_true", help="add a DefaultSlot node for montages (L5 actions, build_attack.py)")
    ap.add_argument("--url", default="http://127.0.0.1:8000/mcp")
    a = ap.parse_args()
    if not a.folder.startswith("/Game/_AnimBuild/"):
        sys.exit("NOT DONE: builds go under /Game/_AnimBuild/ only")
    prof = next(p for p in json.load(open(os.path.join(a.intake, "profiles.json"), encoding="utf-8"))["profiles"]
                if p["path"] == a.skeleton)
    feet = [f for fs in prof["foot_sets"] for f in fs["feet"]]
    warping = None
    if a.warping:
        warping = stride_setup(a.intake, a.skeleton, prof)
        if not warping:
            sys.exit("NOT DONE: --warping needs an IK foot bone on each leg end (a helper bone sitting on the foot); none found")
        if a.orientation:
            if not warping["spine"]:
                sys.exit("NOT DONE: --orientation needs a spine chain in the profile")
            warping["orientation"] = {"spine": warping["spine"]}
        fp = dict(FOOT_PLACEMENT)
        # GASP plants feet from per-foot contact curves (1 = planted), remapped to a "speed" (0 planted, 100 swinging);
        # use them when the pack has them, else foot placement infers plant speed from the pose (Graph)
        man = json.load(open(os.path.join(a.intake, "manifest.json"), encoding="utf-8"))["anims"]
        curves = {c for x in man if x["skeleton"] == a.skeleton for c in x.get("curves", [])}
        # a foot-speed curve per foot (GASP's FootSpeed_L/R, baked by AM_FootSpeed_L/R) is what GASP's own node reads
        # (PlantSpeedMode=Manual, SpeedCurveName=FootSpeed_l/r, read live from ABP_SandboxCharacter): use it as it is.
        # Without it the run slid 120-127 cm/s on contact frames under Graph mode, GASPALS' character 62-95 (2026-11-14)
        speed, contact = {}, {}
        for f in warping["feet"]:
            side = "l" if f["fk"].lower().endswith(("_l", "l")) else "r"
            name = next((c for c in sorted(curves) if "footspeed" in c.lower() and c.lower().endswith("_" + side)), None)
            if name:
                speed[f["fk"]] = name
            name = next((c for c in sorted(curves) if "contact" in c.lower() and c.lower().endswith("_" + side)), None)
            if name:
                contact[f["fk"]] = name
        use_speed = len(speed) == len(warping["feet"])
        if a.foot_placement and not a.no_contact_curves and (use_speed or len(contact) == len(warping["feet"])):
            fp["contact_curves"] = speed if use_speed else contact
        warping["contact_remap"] = sorted(set(contact.values())) if fp.get("contact_curves") and not use_speed else []
        if a.fp_trace:
            fp["trace"] = a.fp_trace
        warping["foot_placement"] = fp if a.foot_placement else None
        warping["stride_scale_modifier"] = STRIDE_SCALE_MODIFIER
        warping["stride"] = not a.no_stride
        warping["offset_root"] = (OFFSET_ROOT_GASP if a.sample_steering else OFFSET_ROOT) if a.offset_root else None
        warping["sample_steering"] = bool(a.sample_steering and a.offset_root and a.orientation)
    overlay = None
    if a.overlay:
        anim, _, t = a.overlay.partition("@")
        spine = next((c for c in prof["chains"] if c["role"] == "spine"), None)
        if not spine:
            sys.exit("NOT DONE: --overlay needs a spine chain in the profile (the upper body branches from it)")
        # upper body = the spine's first bone and everything below it (head, arms); legs and pelvis keep locomotion,
        # the method's default (anim-architecture-method.md §3.3)
        overlay = {"anim": anim, "time": float(t or 0.0), "weight": a.overlay_weight, "branches": [[spine["start"], 0]]}
    layering_text = None
    if a.layering:
        sys.path.insert(0, HERE)
        import layering as L
        ov = json.load(open(a.layering, encoding="utf-8"))
        pick = next((e for e in ov["overlays"] if e["name"] == a.layering_overlay), None) if a.layering_overlay else ov["overlays"][0]
        if not pick:
            sys.exit(f"NOT DONE: no overlay {a.layering_overlay} in {a.layering}")
        # node defaults = no effect beyond the curves: every pose carries its curves (authored or written by
        # build_overlays.py), and a missing curve reads 0, as in GASPALS
        none = {"parts": {}, "hands": {}, "hand_ik": {}}
        layering_text = L.node_text(ov["layout"], none, overlay=(pick["anim"], pick["time"]), base=tuple(ov["base"]),
                                    base_poses=ov.get("base_poses"),
                                    overlay_idle=(pick["idle"]["anim"], pick["idle"]["time"]) if pick.get("idle") else None,
                                    lean=a.lean_blendspace, style_neutral=ov.get("neutral") or None)
        print(f"layering: overlay {pick['name']} ({pick['anim']}), base {ov['base'][0]}, by state "
              + " / ".join(b[0].rsplit(".", 1)[-1] if b else "-" for b in ov.get("base_poses") or []))
    params = {"folder": a.folder, "name": a.name, "skeleton": a.skeleton.split(".")[0], "database": a.database,
              # blend stack blends on its own; inertial blending would need an Inertialization node downstream
              "blend_time": a.blend_time, "inertial": "False",
              # GASP's Pose History (ABP_SandboxCharacter): 2 poses sampled every frame; with GASP's states (its own
              # trajectory fed in) the node keeps no long history of its own
              "pose_count": 2 if a.sample_steering else 10, "sampling_interval": 0.0 if a.sample_steering else 0.04,
              "mm_extra": "BlendOption=HermiteCubic,PlayRate=(Min=0.85,Max=1.15),PoseReselectHistory=0.3,"
                          "MaxBlendInTimeToOverrideAnimation=0.03,PlayerDepthBlendInTimeMultiplier=1.1",
              "blend_profile": a.blend_profile,
              # GASP's states (UAnimBuildMotionMatchingAnimInstance::bGaspStates) feed the Pose History its trajectory
              "gasp_states": a.sample_steering,
              # the bones the schema reads (build_posesearch.py: each leg end + the pelvis)
              # GASP collects the feet, the thighs, the last spine bone and the pelvis
              "collected_bones": feet + [c["start"] for c in prof["chains"] if c["role"] == "leg"]
                                 + ([next(c["bones"][-1] for c in prof["chains"] if c["role"] == "spine")] if any(c["role"] == "spine" for c in prof["chains"]) else [])
                                 + [prof["pelvis"]], "warping": warping, "overlay": overlay, "slot": a.slot,
              "layering": layering_text}
    res = Editor(a.url).run(f"PARAMS = {json.dumps(params)}\n" + open(os.path.join(HERE, "mm_abp_editor.py"), encoding="utf-8").read(),
                            may_write=(a.folder,))
    print(json.dumps(res, indent=1))
    print("BUILD RESULT", "DONE" if res and res.get("abp") and res.get("generate_trajectory") == (["False"] if params.get("gasp_states") else ["True"]) else "NOT DONE")


if __name__ == "__main__":
    main()
