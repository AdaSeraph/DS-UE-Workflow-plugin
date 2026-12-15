"""Overlay sets from a pack's pose names, the way GASPALS lays them out (ABP_Overlay_<Name>: a pose per stance x
movement x mode, its mode picked by SM_OverlayPose).

Names: Pose_<Set>_Stand[_<Mode>]_<State> and Pose_<Set>_Crouch[_<Mode>], Mode Relax / Ready / Aim (none: relaxed),
State Idle / Walk / Move / Run / Sprint. A set's table has 3 modes x 6 slots (AAnimBuildCharacter::FAnimBuildOverlaySet):
slot 0 stand idle, 1 walk (Walk, else Move), 2 run, 3 sprint, 4 / 5 crouched idle / moving (the one crouched pose).
Empty slots fall back at runtime (sprint -> run -> walk, ready / aim -> relaxed), as GASPALS' tables do.
"""
import re

MODES = ("Relax", "Ready", "Aim")
SLOTS = ("Stand_Idle", "Stand_Walk", "Stand_Run", "Stand_Sprint", "Crouch_Idle", "Crouch_Move")
NAME = re.compile(r"^Pose_(?P<set>[A-Za-z0-9]+)_(?P<stance>Stand|Crouch)(?:_(?P<mode>Relax|Ready|Aim))?(?:_(?P<state>Idle|Move|Walk|Run|Sprint))?$")


def short(path):
    return path.rsplit("/", 1)[-1].split(".")[0]


def sets_from(poses):
    """poses: {short name: object path}. Returns [{name, can_aim, table: {"<Mode>_<Slot>": short name}}], by name."""
    found = {}
    for name in poses:
        m = NAME.match(name)
        if not m:
            continue
        s = found.setdefault(m["set"], {})
        mode = m["mode"] or "Relax"
        if m["stance"] == "Crouch":
            if m["state"] is None:
                s[f"{mode}_Crouch_Idle"] = s[f"{mode}_Crouch_Move"] = name
            continue
        state = m["state"]
        if state is None:  # one standing pose for every standing slot (GASPALS' Default: Pose_Base_Stand)
            s.setdefault(f"{mode}_Stand_Idle", name)
            s.setdefault(f"{mode}_Stand_Walk", name)
        elif state == "Idle":
            s[f"{mode}_Stand_Idle"] = name
        elif state == "Walk" or (state == "Move" and f"{mode}_Stand_Walk" not in s):
            s[f"{mode}_Stand_Walk"] = name  # an explicit Walk wins over Move
        elif state in ("Run", "Sprint"):
            s[f"{mode}_Stand_{state}"] = name
    out = []
    for name, table in sorted(found.items()):
        if not any(k.endswith("Stand_Walk") for k in table):
            continue  # no moving pose: not a set (a lone crouch or idle pose)
        out.append({"name": name, "can_aim": any(k.startswith("Aim_") for k in table), "table": table})
    return out


def resolve(table, can_aim, mode, slot):
    """The pose a set shows, with AAnimBuildCharacter::OverlaySetPose's fallbacks (for checks)."""
    fallback = {0: (0,), 1: (1,), 2: (2, 1), 3: (3, 2, 1), 4: (4, 5), 5: (5, 4)}
    for m in ((mode if can_aim else 0), 0):
        for s in fallback[slot]:
            v = table.get(f"{MODES[m]}_{SLOTS[s]}")
            if v:
                return v
    return None


STYLE_DIR = "/Bases/"  # GASPALS keeps its OverlayBase styles' poses under OverlaySystem/Overlays/Bases/<Style>/
SWEEP = re.compile(r"^AO_(?P<set>[A-Za-z0-9]+)_(?P<stance>Stand|Crouch)_Sweep$")


def styles_from(paths):
    """GASPALS' OverlayBase styles (ABP_OverlayBase_<Style>): Pose_<Style>_Stand_Idle / _Stand_Move / _Crouch under a
    Bases folder, as [{name, poses: [stand idle, stand move, crouch idle, crouch move] object paths}]."""
    found = {}
    for path in paths:
        if STYLE_DIR not in path:
            continue
        m = NAME.match(short(path))
        if not m:
            continue
        s = found.setdefault(m["set"], [None] * 4)
        if m["stance"] == "Crouch":
            s[2] = s[3] = path
        elif m["state"] == "Idle":
            s[0] = path
        elif m["state"] in ("Move", "Walk") or m["state"] is None:
            s[1] = path
    return [{"name": n, "poses": [p or ps[1] or ps[0] for p in ps]} for n, ps in sorted(found.items()) if ps[0] or ps[1]]


def neutral_from(paths):
    """The neutral poses the style additive is measured from (GASPALS' Pose_Base_Stand / Pose_Base_Crouch)."""
    by = {short(p): p for p in paths}
    return [by.get("Pose_Base_Stand"), by.get("Pose_Base_Crouch")] if "Pose_Base_Stand" in by else []


def sweeps_from(paths):
    """{set: [stand sweep, crouch sweep]} from AO_<Set>_<Stance>_Sweep (GASPALS' AO_Stand_Aim_Sweep / AO_Crouch_Aim_Sweep)."""
    out = {}
    for path in paths:
        m = SWEEP.match(short(path))
        if m:
            out.setdefault(m["set"], [None, None])[0 if m["stance"] == "Stand" else 1] = path
    return out
