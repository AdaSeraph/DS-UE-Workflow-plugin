"""action_rules.py <digest dir> <out.json> [--url http://127.0.0.1:8001/mcp]
                  [--character <BP path>] [--mantle <BP path>]

ALS picks each action's montage by the overlay state in Blueprint functions (ALS_CharacterBP GetRollAnimation /
GetGetUpAnimation, MantleComponent GetMantleAsset: Switch on EALSOverlayState -> a variable such as Mantle_1m_LH), and
its montages carry the action's rules as notify states:
  - ALSNotifyStateMovementAction: the window the character counts as rolling / mantling / getting up (ALS's roll:
    0..0.93 s of a 1.5 s montage; after it the character moves and acts again while the montage blends out)
  - ALSNotifyStateEarlyBlendOut: from its start, the montage is stopped (blend time) as soon as the character is in the
    air / crouched / has movement input (ALS's 1 m mantle: from 1.0 s, 0.35 s)
  - ALSNotifyStateOverlayOverride: the overlay pose sheet frame used meanwhile (1 mantle, 2 roll, 3 get up)

Reads the digests (graph_digest.py of the two Blueprints, files ALS_CharacterBP.txt / MantleComponent.txt in <digest
dir>) for the overlay -> variable mapping, the Blueprints' defaults for the variables' montages, and the montages'
notify states, through the editor. Writes:
  {"variants": {action: {overlay: variant}}, "montages": {action: {variant: {sequence, length, action_end,
   early_out: {start, blend, in_air, crouch, input} | null, overlay_override}}}}
where action is the variable name without its last "_<variant>" (Mantle_1m, Mantle_2m, LandRoll, GetUpBack,
GetUpFront) and overlay is the EALSOverlayState entry ("PistolOneHanded" ...).
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from mcp_client import Editor  # noqa: E402

OVERLAYS = ["Default", "Masculine", "Feminine", "Injured", "HandsTied", "Rifle", "PistolOneHanded", "PistolTwoHanded",
            "Bow", "Torch", "Binoculars", "Box", "Barrel"]


def nodes(text):
    """{node id: {pin: [values]}} from a digest (all graphs)."""
    out, cur = {}, None
    for line in text.splitlines():
        m = re.match(r"^(\w+) \[", line)
        if m:
            cur = out.setdefault(m.group(1), {})
            continue
        m = re.match(r"^\s+(\w+) (?:<-|=) (.+?)(?: \(default .*\))?$", line)
        if m and cur is not None:
            cur.setdefault(m.group(1), []).extend(m.group(2).split())
    return out


def mapping(text):
    """{variable: [overlay entries]} from the Return nodes: execute <- Switch.Entry or <- Knot (whose inputs are entries)."""
    ns = nodes(text)
    knots = {k: [x.split(".", 1)[1] for x in v.get("InputPin", []) if "." in x] for k, v in ns.items() if k.startswith("K2Node_Knot")}
    out = {}
    for k, v in ns.items():
        if not k.startswith("K2Node_FunctionResult") or "ReturnValue" not in v:
            continue
        var = v["ReturnValue"][0].split(".", 1)[-1]
        entries = []
        for src in v.get("execute", []):
            node, pin = src.split(".", 1)
            if node.startswith("K2Node_Knot"):
                entries += knots.get(node, [])
            elif node.startswith("K2Node_SwitchEnum"):
                entries.append(pin)
        out.setdefault(var, []).extend(entries)
    return out


def held(text):
    """ALS_CharacterBP OnUpdateHeldObject: per overlay entry an AttachToHand call (a static mesh, or a skeletal mesh with
    its anim class; left or right hand; offset). {overlay: {"static", "skeletal", "anim_class", "left", "offset"}}"""
    ns = nodes(text)
    knots = {k: [x.split(".", 1)[1] for x in v.get("InputPin", []) if "." in x] for k, v in ns.items() if k.startswith("K2Node_Knot")}
    out = {}
    for k, v in ns.items():
        if not k.startswith("K2Node_CallFunction") or not any(p in v for p in ("NewStaticMesh", "NewSkeletalMesh")):
            continue
        entries = []
        for src in v.get("execute", []):
            node, pin = src.split(".", 1)
            entries += knots.get(node, []) if node.startswith("K2Node_Knot") else [pin]
        off = [float(x.strip(",")) for x in v.get("Offset", ["0", "0", "0"])][:3] or [0.0, 0.0, 0.0]
        row = {"static": (v.get("NewStaticMesh") or [None])[0], "skeletal": (v.get("NewSkeletalMesh") or [None])[0],
               "anim_class": (v.get("NewAnimClass") or [None])[0], "left": (v.get("bLeftHand") or ["false"])[0].lower() == "true",
               "offset": off}
        for e in entries:
            out[e] = row
    return out


EDITOR = r'''
import unreal, json
AL = unreal.AnimationLibrary
def montage_of(cls_path, var):
    cdo = unreal.get_default_object(unreal.load_class(None, cls_path))
    snake = "".join(("_" + c.lower()) if c.isupper() and i and (VAR_UPPER_OK or True) else c.lower() for i, c in enumerate(var))
    for name in (var, snake.strip("_"), var.lower()):
        try:
            v = cdo.get_editor_property(name)
        except Exception:
            continue
        if isinstance(v, unreal.AnimMontage):
            return v
        try:
            return v.get_editor_property("anim_montage")
        except Exception:
            pass
    return None
out = {}
for var, cls in VARS:
    m = montage_of(cls, var)
    if not m:
        out[var] = None
        continue
    row = {"montage": m.get_path_name(), "length": round(m.get_play_length(), 3), "action_end": None, "early_out": None, "overlay_override": 0}
    try:
        segs = m.get_editor_property("slot_anim_tracks")[0].get_editor_property("anim_track").get_editor_property("anim_segments")
        row["sequence"] = segs[0].get_editor_property("anim_reference").get_path_name()
    except Exception:
        row["sequence"] = None
    for n in AL.get_animation_notify_events(m):
        o = n.get_editor_property("notify_state_class") or n.get_editor_property("notify")
        if not o:
            continue
        cn = o.get_class().get_name()
        t0 = AL.get_anim_notify_event_trigger_time(n)
        d = AL.get_anim_notify_event_duration(n)
        if cn.endswith("NotifyStateMovementAction"):
            row["action_end"] = round(t0 + d, 3)
        elif cn.endswith("NotifyStateEarlyBlendOut"):
            row["early_out"] = {"start": round(t0, 3), "blend": round(o.get_editor_property("blend_out_time"), 3),
                                "in_air": bool(o.get_editor_property("check_movement_state")),
                                "crouch": bool(o.get_editor_property("check_stance")),
                                "input": bool(o.get_editor_property("check_movement_input"))}
        elif cn.endswith("NotifyStateOverlayOverride"):
            row["overlay_override"] = int(o.get_editor_property("overlay_override_state"))
    out[var] = row
print(json.dumps(out))
'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("digests")
    ap.add_argument("out")
    ap.add_argument("--url", default="http://127.0.0.1:8001/mcp")
    ap.add_argument("--character", default="/ALSV4_CPP/AdvancedLocomotionV4/Blueprints/CharacterLogic/ALS_CharacterBP.ALS_CharacterBP_C")
    ap.add_argument("--mantle", default="/ALSV4_CPP/AdvancedLocomotionV4/Blueprints/Components/MantleComponent.MantleComponent_C")
    a = ap.parse_args()
    maps = []
    for fname, cls in (("ALS_CharacterBP.txt", a.character), ("MantleComponent.txt", a.mantle)):
        for var, entries in mapping(open(os.path.join(a.digests, fname), encoding="utf-8").read()).items():
            maps.append((var, cls, entries))
    rows = Editor(a.url).run("VARS = %s\nVAR_UPPER_OK = True\n" % json.dumps([[v, c] for v, c, _ in maps]) + EDITOR)
    variants, montages = {}, {}
    for var, cls, entries in maps:
        action, _, variant = var.rpartition("_")
        # Mantle_2m is returned for the high mantle and the falling catch, whatever the overlay
        for e in (entries if any(e in OVERLAYS for e in entries) else OVERLAYS):
            if e in OVERLAYS:
                variants.setdefault(action, {})[e] = variant
        if rows.get(var):
            montages.setdefault(action, {})[variant] = rows[var]
    held_ = held(open(os.path.join(a.digests, "ALS_CharacterBP.txt"), encoding="utf-8").read())
    json.dump({"variants": variants, "montages": montages, "held": held_}, open(a.out, "w"), indent=1)
    for k, v in held_.items():
        print("held", k, v)
    for k, v in variants.items():
        print(k, v)
    for k, v in montages.items():
        for vv, r in v.items():
            print(k, vv, (r.get("sequence") or "").rsplit(".", 1)[-1], r["length"], r["action_end"], r["early_out"], r["overlay_override"])


if __name__ == "__main__":
    main()
