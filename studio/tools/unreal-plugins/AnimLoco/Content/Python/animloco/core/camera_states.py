"""camera_states.py <digest of a camera behavior AnimBP> <out.json>

ALS keeps its camera's numbers in an anim graph (ALS_PlayerCameraBehavior): Modify Curve nodes write CameraOffset_XYZ,
PivotLagSpeed_XYZ, PivotOffset_Z and RotationLagSpeed, picked by rotation mode (the state machine's states), stance and
gait (Blend Poses by enum), with a ragdoll override on top. This reads a graph_digest.py digest of that AnimBP and
writes the parameters per state, keyed the way AnimBuildALSCharacter.GetCameraParams looks them up:
<Velocity|Looking|Aiming>_<Stand|Crouch>_<Walk|Run|Sprint>, plus Ragdoll and Default.

    python intake/graph_dump.py /ALSV4_CPP/.../ALS_PlayerCameraBehavior dump.txt
    python intake/graph_digest.py dump.txt "AnimGraph*" > digest.txt
    python intake/camera_states.py digest.txt camera_states.json
"""
import json
import re
import sys

SIX = ["CameraOffset_X", "CameraOffset_Y", "CameraOffset_Z", "PivotLagSpeed_X", "PivotLagSpeed_Y", "PivotLagSpeed_Z"]
EIGHT = SIX + ["PivotOffset_Z", "RotationLagSpeed"]
MODES = {"Velocity Direction": "Velocity", "Looking Direction": "Looking", "Aiming": "Aiming"}
GAITS = ["Walk", "Run", "Sprint"]
STANCES = ["Stand", "Crouch"]


def sections(text):
    out, name, buf = {}, None, []
    for line in text.splitlines():
        if line.startswith("===== "):
            if name:
                out[name] = buf
            name, buf = line[6:].strip(), []
        elif name:
            buf.append(line)
    if name:
        out[name] = buf
    return out


def nodes(lines):
    """{node id: {"kind", "head", "pins": {pin: value or link}}}"""
    out, cur = {}, None
    for line in lines:
        m = re.match(r"^(\w+) \[(\w+(?::\w+)?)\]", line)
        if m:
            cur = out.setdefault(m.group(1), {"kind": m.group(2), "head": line, "pins": {}})
            continue
        m = re.match(r"^\s+(\w+) (<-|=) (.+?)(?: \(default .*\))?$", line)
        if m and cur is not None:
            cur["pins"][m.group(1)] = m.group(3).strip()
    return out


def values(node):
    vs = []
    i = 0
    while f"CurveValues_{i}" in node["pins"]:
        v = node["pins"][f"CurveValues_{i}"]
        vs.append(float(v) if re.match(r"^-?[\d.]+$", v) else 0.0)
        i += 1
    names = re.search(r'CurveNames=\(([^)]*)', node["head"])
    listed = [n.strip('"') for n in names.group(1).split(",")] if names else []
    full = EIGHT if len(vs) == 8 else SIX if len(vs) == 6 else listed
    return dict(zip(full if len(full) == len(vs) else listed, vs))


def src(node):
    v = node["pins"].get("SourcePose", "")
    return v.split(".")[0] if v else None


def pose(node, k):
    v = node["pins"].get(f"BlendPose_{k}")
    return v.split(".")[0] if v else None


def row(curves):
    return {"rotation_lag": curves.get("RotationLagSpeed", 10.0),
            "pivot_lag": [curves.get("PivotLagSpeed_X", 10.0), curves.get("PivotLagSpeed_Y", 10.0), curves.get("PivotLagSpeed_Z", 10.0)],
            "pivot_offset": [curves.get("PivotOffset_X", 0.0), curves.get("PivotOffset_Y", 0.0), curves.get("PivotOffset_Z", 0.0)],
            "camera_offset": [curves.get("CameraOffset_X", -300.0), curves.get("CameraOffset_Y", 0.0), curves.get("CameraOffset_Z", 0.0)]}


def main():
    text = open(sys.argv[1], encoding="utf-8").read()
    secs = sections(text)
    out = {}
    for sec, lines in secs.items():
        state = sec.split(".")[-1]
        if state not in MODES:
            continue
        ns = nodes(lines)
        result = next(n for n in ns.values() if n["kind"] == "StateResult")["pins"]["Result"].split(".")[0]
        rot = ns[result]                       # RotationLagSpeed on the stance blend
        rot_v = values(rot)
        stance_blend = ns[src(rot)]
        for si, stance in enumerate(STANCES):
            pz = ns[pose(stance_blend, si)]    # PivotOffset_Z on the gait blend
            pz_v = values(pz)
            gait_blend = ns[src(pz)]
            for gi, gait in enumerate(GAITS):
                c = dict(values(ns[pose(gait_blend, gi)]))
                c.update(pz_v)
                c.update(rot_v)
                out[f"{MODES[state]}_{stance}_{gait}"] = row(c)
    # the ragdoll override in the top graph: the Modify Curve with all eight curves
    for sec, lines in secs.items():
        if sec != "AnimGraph":
            continue
        for n in nodes(lines).values():
            if n["kind"] == "ModifyCurve" and len(values(n)) == 8:
                out["Ragdoll"] = row(values(n))
    if "Looking_Stand_Run" in out:
        out["Default"] = out["Looking_Stand_Run"]
    json.dump(out, open(sys.argv[2], "w"), indent=1)
    for k, v in out.items():
        print(k, v["camera_offset"], v["pivot_lag"], v["pivot_offset"][2], v["rotation_lag"])


if __name__ == "__main__":
    main()
