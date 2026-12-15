# Runs INSIDE the editor, read-only. Prints the comparable shape of a procedural-gait Control Rig:
# execution order of the forward graph, Locomotor / PBIK bone settings, data links between node types,
# controls. compare_rigs.py prepends PARAMS = {"path": ...}.
import json, re
import unreal

bp = unreal.load_asset(PARAMS["path"])
fwd = next(g for g in bp.get_all_models() if g.get_name() == "RigVMModel")
nodes = {n.get_name(): n for n in fwd.get_nodes()}


def kind(n):
    if isinstance(n, unreal.RigVMUnitNode):
        return n.get_script_struct().get_name()
    return str(n.get_notation() or type(n).__name__).split("(")[0]


def pin(n, path):
    p = n.find_pin(path) if hasattr(n, "find_pin") else None
    return p.get_default_value() if p else None


# execution chain from BeginExecution
order, cur, seen = [], next(n for n in nodes.values() if kind(n) == "RigUnit_BeginExecution"), set()
while cur and cur.get_name() not in seen:
    seen.add(cur.get_name())
    order.append(kind(cur))
    nxt = None
    for p in cur.get_pins():
        if p.get_name() == "ExecutePin":
            for l in p.get_target_links():
                nxt = l.get_target_pin().get_node()
    cur = nxt

links = set()
for n in nodes.values():
    for p in n.get_all_pins_recursively():
        for l in p.get_source_links():
            s = l.get_source_pin()
            if s.get_name() == "ExecutePin":
                continue
            sp = re.sub(r"\.\d+\.", ".#.", s.get_segment_path() if hasattr(s, "get_segment_path") else s.get_name())
            tp = re.sub(r"\.\d+\.", ".#.", p.get_segment_path() if hasattr(p, "get_segment_path") else p.get_name())
            links.add(f"{kind(s.get_node())}.{sp} -> {kind(n)}.{tp}")

loco = next((n for n in nodes.values() if kind(n) == "RigUnit_Locomotor"), None)
pbik = next((n for n in nodes.values() if kind(n) == "RigUnit_PBIK"), None)
out = {"path": PARAMS["path"], "order": order, "links": sorted(links)}
if loco:
    fs = pin(loco, "FootSets") or ""
    out["locomotor"] = {
        "root_control": pin(loco, "RootControl"),
        "pelvis_bone": re.findall(r'Name="([^"]+)"', pin(loco, "Pelvis.PelvisBone") or "")[:1],
        "foot_sets": [re.findall(r'AnkleBone=\(Type=Bone,Name="([^"]+)"\)', s)
                      for s in re.findall(r"\(Feet=\((.*?)\)\),PhaseOffset", fs)],
        "phase_offsets": [float(x) for x in re.findall(r"PhaseOffset=([-\d.]+)", fs)],
        "movement": pin(loco, "Movement"), "stepping": pin(loco, "Stepping"), "pelvis": pin(loco, "Pelvis"),
    }
if pbik:
    out["pbik"] = {"root": pin(pbik, "Root"), "effectors": re.findall(r'Bone="([^"]+)"', pin(pbik, "Effectors") or ""),
                   "settings": pin(pbik, "Settings")}
h = bp.get_hierarchy()
out["controls"] = sorted(str(k.name) for k in h.get_all_keys() if k.type == unreal.RigElementType.CONTROL)
out["bones"] = len([k for k in h.get_all_keys() if k.type == unreal.RigElementType.BONE])
print(json.dumps(out))
