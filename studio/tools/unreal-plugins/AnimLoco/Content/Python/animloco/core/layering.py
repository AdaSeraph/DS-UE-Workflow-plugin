"""ALS-GASP layering from the rig profile (L0) and the pack's overlay poses (L1), for the AnimBuild Layering node.

Parts are the profile's chains: Legs (every leg), Pelvis, Spine, Head, one Arm per arm chain, every other chain
under its own name. Curve names are ALS's / GASPALS' (Layering_Spine, Layering_Spine_Add, Layering_Arm_L_LS,
Layering_Hand_L, Enable_HandIK_L, Enable_SpineRotation), so a pack authored for ALS drives the node unchanged.
A pose without those curves gets defaults inferred from the pose itself (infer_defaults).
No editor needed: tests/test_layering.py runs it offline.
"""
import math

# ALS-Refactored GarLayeringAnimInstance / GASPALS Create_LayeringCurves names
CURVE = {"weight": "Layering_{}", "add": "Layering_{}_Add", "ls": "Layering_{}_LS"}
HAND_CURVE, IK_CURVE, AIM_CURVE = "Layering_Hand_{}", "Enable_HandIK_{}", "Enable_SpineRotation"

# inference thresholds, fractions of the rig's height, fitted on GASPALS' 12 hand-authored walking overlays
# (2026-11-06; hand offsets from the chest bone, the last spine bone):
HANG_DROP = 0.22       # hand more than this below the chest and ...
HANG_FWD = 0.10        # ... within this of it front to back: a hanging arm (Add 1: it keeps the walk's swing)
AIM_DROP = 0.06        # hand no lower than this below the chest: raised / aimed -> mesh space (LS 0)
LOW_DROP = 0.09        # hand lower than this: local space (LS 1); between the two: 0.5
FINGER_FWD = 0.08      # fingers take the overlay when the hand is at least this far in front of the chest
TWO_HAND_FRAC = 0.27   # both hands in front and closer than this: a two-handed hold (left hand IK to the right)


def _side(c):
    return {"L": "L", "R": "R"}.get(c.get("side"), "")


def parts_from_profile(prof):
    """Parts, hands, hand IK and aim bones for the node, from the profile's chains. Parent-first order is not needed:
    the node assigns each bone to its nearest part root."""
    chains = prof["chains"]
    legs = [c for c in chains if c["role"] == "leg"]
    arms = [c for c in chains if c["role"] == "arm"]
    spine = next((c for c in chains if c["role"] == "spine"), None)
    head = next((c for c in chains if c["role"] == "neck_head"), None)
    parts = []
    # Legs and Pelvis have no _Add curve in ALS / GASPALS: their overlay branch always carries the locomotion delta
    # (ABP_LayerBlending: Overlay + Base Additive). Reading a missing _Add as 0 froze GASPALS' pelvis (authored
    # Layering_Pelvis = 1 on every overlay) to the overlay's.
    if legs:
        parts.append({"name": "Legs", "roots": [c["start"] for c in legs], "mesh": True, "ls": False, "always_add": True})
    parts.append({"name": "Pelvis", "roots": [prof["pelvis"]], "mesh": True, "ls": False, "always_add": True})
    if spine:
        parts.append({"name": "Spine", "roots": [spine["start"]], "mesh": True, "ls": False})
    if head:
        parts.append({"name": "Head", "roots": [head["start"]], "mesh": True, "ls": False})
    for i, c in enumerate(arms):
        side = _side(c) or str(i)
        parts.append({"name": f"Arm_{side}", "roots": [c["start"]], "mesh": True, "ls": True, "chain": c["bones"], "side": side})
    for c in chains:
        if c["role"] in ("other", "tail"):
            parts.append({"name": c["start"], "roots": [c["start"]], "mesh": True, "ls": False})
    hands = [{"hand": c["end"], "side": _side(c) or str(i)} for i, c in enumerate(arms)]
    hand_ik = []
    by_side = {_side(c): c for c in arms}
    if "L" in by_side and "R" in by_side:
        # ALS / GASPALS convention: props are held in the right hand, the left hand is pulled back to the prop
        for off, main in (("L", "R"), ("R", "L")):
            b = by_side[off]["bones"]
            if len(b) >= 3:
                hand_ik.append({"upper": b[-3], "lower": b[-2], "hand": b[-1], "main": by_side[main]["end"], "side": off})
    return {"parts": parts, "hands": hands, "hand_ik": hand_ik,
            "aim_bones": list(spine["bones"]) if spine else [],
            "forward": prof.get("forward", [0, 1, 0]), "up": [0, 0, 1]}


def _qangle(a, b):
    """Angle (degrees) between two quaternions [x, y, z, w]."""
    d = abs(sum(x * y for x, y in zip(a, b)))
    return math.degrees(2 * math.acos(min(1.0, d)))


def infer_defaults(layout, prof, overlay, base):
    """Per-part default weights for a pose that carries no Layering_* curves, from the pose's hands relative to its
    chest (rules fitted on GASPALS' authored overlays, see the thresholds above).
    overlay / base: {bone: {"pos": [x, y, z], "rot": [x, y, z, w]}} in component space (pose_editor.py).
    Returns {"parts": {name: (W, Add, LS)}, "hands": {side: W}, "hand_ik": {side: W}, "why": [...]}."""
    h = prof.get("height") or 170.0
    fwd_axis = layout.get("forward") or [0, 1, 0]
    why, out = [], {"parts": {}, "hands": {}, "hand_ik": {}}
    chest = layout["aim_bones"][-1] if layout["aim_bones"] else None
    hands = {x["side"]: x["hand"] for x in layout["hands"]}
    rel = {}
    for side, hand in hands.items():
        if chest in overlay and hand in overlay:
            d = [overlay[hand]["pos"][i] - overlay[chest]["pos"][i] for i in range(3)]
            rel[side] = (d[2], sum(d[i] * fwd_axis[i] for i in range(3)))  # (up, forward) from the chest
    for p in layout["parts"]:
        n = p["name"]
        if n in ("Legs", "Pelvis"):
            # the method's default (anim-architecture-method.md §3.3): an inferred overlay never moves the legs.
            # GASPALS authors Pelvis 1 (always additive): equal to this while the overlay's pelvis is the base's
            out["parts"][n] = (0.0, 1.0, 0.0)
            continue
        if n in ("Spine", "Head"):
            # the overlay's torso plus the locomotion's lean and bob (GASPALS: Add 0.25-1, 1 most often)
            out["parts"][n] = (1.0, 1.0, 0.0)
            continue
        if not n.startswith("Arm_") or p["side"] not in rel:
            out["parts"][n] = (0.0, 0.0, 0.0)
            continue
        up, fw = rel[p["side"]]
        if up < -HANG_DROP * h and abs(fw) < HANG_FWD * h:
            out["parts"][n] = (1.0, 1.0, 1.0)
            why.append(f"{n}: hand {-up:.0f} cm below the chest -> hanging: overlay + the walk's swing, local space")
        else:
            ls = 0.0 if up >= -AIM_DROP * h else (1.0 if up <= -LOW_DROP * h else 0.5)
            out["parts"][n] = (1.0, 0.0, ls)
            why.append(f"{n}: hand {up:+.0f} cm up, {fw:+.0f} cm forward of the chest -> held, "
                       + {0.0: "mesh space (aimed)", 0.5: "half local", 1.0: "local space (follows the torso)"}[ls])
    for side in hands:
        out["hands"][side] = 1.0 if side in rel and rel[side][1] > FINGER_FWD * h else 0.0
    two = False
    if all(s in rel for s in ("L", "R")) and hands.get("L") in overlay and hands.get("R") in overlay:
        d = math.dist(overlay[hands["L"]]["pos"], overlay[hands["R"]]["pos"])
        two = d < TWO_HAND_FRAC * h and rel["L"][1] > FINGER_FWD * h and rel["R"][1] > FINGER_FWD * h
        why.append(f"hands {d:.0f} cm apart -> " + ("two-handed hold in front: left hand IK to the right hand" if two else "no shared hold"))
    for ik in layout["hand_ik"]:
        out["hand_ik"][ik["side"]] = 1.0 if (two and ik["side"] == "L") else 0.0
    out["why"] = why
    return out


def from_curves(layout, curves):
    """Defaults read from an authored pose's curve values ({name: value}); a missing curve is 0 (GASPALS' reader)."""
    g = lambda n: float(curves.get(n, 0.0))
    out = {"parts": {}, "hands": {}, "hand_ik": {}, "why": ["from the pose's Layering_* curves"]}
    for p in layout["parts"]:
        n = p["name"]
        add = 1.0 if p.get("always_add") else g(CURVE["add"].format(n))
        out["parts"][n] = (g(CURVE["weight"].format(n)), add, g(CURVE["ls"].format(n)) if p["ls"] else 0.0)
    for x in layout["hands"]:
        out["hands"][x["side"]] = g(HAND_CURVE.format(x["side"]))
    for ik in layout["hand_ik"]:
        out["hand_ik"][ik["side"]] = g(IK_CURVE.format(ik["side"]))
    return out


def agreement(inferred, authored, tol=0.25):
    """How many weights the inference gets within tol of the authored curves (only parts both have)."""
    hit = tot = 0
    rows = []
    for n, a in authored["parts"].items():
        b = inferred["parts"].get(n)
        if b is None or n in ("Legs", "Pelvis"):
            continue  # set by rule (§3.3), not inferred
        for k, label in enumerate(("W", "Add", "LS")):
            tot += 1
            ok = abs(a[k] - b[k]) <= tol
            hit += ok
            if not ok:
                rows.append(f"{n}.{label}: authored {a[k]:.2f}, inferred {b[k]:.2f}")
    for grp in ("hands", "hand_ik"):
        for s, a in authored[grp].items():
            if s in inferred[grp]:
                tot += 1
                ok = abs(a - inferred[grp][s]) <= tol
                hit += ok
                if not ok:
                    rows.append(f"{grp}.{s}: authored {a:.2f}, inferred {inferred[grp][s]:.2f}")
    return hit, tot, rows


def node_text(layout, defaults, overlay=None, base=None, blend_time=0.25, base_poses=None, overlay_idle=None, lean=None,
              style_neutral=None):
    """import_text for FAnimNode_AnimBuildLayering. overlay / base / overlay_idle: (AnimSequence object path, time).
    base_poses: one [path, time] or None per state, stand idle / stand move / crouch idle / crouch move (blended by
    the node's state weights, GASPALS' SM_BasePoses); overlay_idle: the overlay's _Idle variant."""
    bone = lambda b: f'(BoneName="{b}")'
    parts = []
    for p in layout["parts"]:
        n = p["name"]
        w, a, s = defaults["parts"].get(n, (0.0, 0.0, 0.0))
        ls = f',LocalSpaceCurve="{CURVE["ls"].format(n)}",DefaultLocalSpace={s}' if p["ls"] else ""
        # always-additive parts: no curve (None reads the default), full delta
        addc, a = ("None", 1.0) if p.get("always_add") else (f'"{CURVE["add"].format(n)}"', a)
        parts.append(f'(Name="{n}",Roots=({",".join(bone(r) for r in p["roots"])}),WeightCurve="{CURVE["weight"].format(n)}",'
                     f'AdditiveCurve={addc},DefaultWeight={w},DefaultAdditive={a}{ls})')
    hands = [f'(Hand={bone(x["hand"])},WeightCurve="{HAND_CURVE.format(x["side"])}",DefaultWeight={defaults["hands"].get(x["side"], 0.0)})'
             for x in layout["hands"]]
    iks = [f'(UpperArm={bone(k["upper"])},LowerArm={bone(k["lower"])},Hand={bone(k["hand"])},MainHand={bone(k["main"])},'
           f'WeightCurve="{IK_CURVE.format(k["side"])}",DefaultWeight={defaults["hand_ik"].get(k["side"], 0.0)})' for k in layout["hand_ik"]]
    vec = lambda v: f"(X={v[0]},Y={v[1]},Z={v[2]})"
    seq = lambda s: f'"{s[0]}"'
    txt = (f'(Parts=({",".join(parts)}),Hands=({",".join(hands)}),HandIK=({",".join(iks)}),'
           f'AimBones=({",".join(bone(b) for b in layout["aim_bones"])}),ForwardAxis={vec(layout["forward"])},UpAxis={vec(layout["up"])},'
           f'AimCurve="{AIM_CURVE}",DefaultAimWeight=1.0,OverlayBlendTime={blend_time}')
    if overlay:
        txt += f",OverlaySequence={seq(overlay)},OverlayTime={overlay[1]}"
    if base:
        txt += f",BaseSequence={seq(base)},BaseTime={base[1]}"
    if base_poses:
        txt += (",BasePoses=(" + ",".join(f"(Sequence={seq(b)},Time={b[1]})" if b else "(Sequence=None,Time=0.0)" for b in base_poses)
                + ")")
    if overlay_idle:
        txt += f",OverlayIdleSequence={seq(overlay_idle)},OverlayIdleTime={overlay_idle[1]}"
    if style_neutral:  # the neutral poses a style additive is measured from (GASPALS' Pose_Base_Stand / _Crouch)
        txt += ",StyleNeutralPoses=(" + ",".join(f'(Sequence="{p}",Time=0.0)' if p else "(Sequence=None,Time=0.0)" for p in style_neutral) + ")"
    if lean:  # GASPALS' BS1D_Additive_Lean_Run: the movement lean (UBlendSpace object path)
        txt += f',LeanBlendSpace="{lean}"'

    return txt + ")"
