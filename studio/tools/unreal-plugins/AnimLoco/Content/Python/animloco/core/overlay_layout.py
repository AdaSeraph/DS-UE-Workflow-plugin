"""overlay_layout.py <graph dump of an ALS-style AnimBP> <out.json>

Reads, from a reference AnimBP's OverlayLayer (a dump made by graph_dump.py), how each overlay state uses its pose sheet:
which frame is standing, moving and crouching, for each of its sub-states (Relaxed / Ready / Aiming for the weapons, one
state for the rest), the aim sweep additives of the Aiming sub-state, and the SecondaryMotion additive's weight.
A pack's sheets do not say this themselves (ALS's M4A1 sheet: Relaxed at 0 / 0.04 / 0.21 s, Ready at 0.08 / 0.11 / 0.24,
Aiming at 0.14 / 0.18 / 0.28 with ALS_Props_M4A1_Aim_Sweep): build_als.py --overlay-layout takes this file; without it
every sheet is read at 0 / 0.04 / 0.08 (ALS's Default, Box and Barrel states).
"""
import json
import re
import sys


def parse(dump):
    nodes = {}
    for b in open(dump, encoding='utf-8').read().split('\nNODE ')[0:]:
        b = b[5:] if b.startswith('NODE ') else b
        lines = b.split('\n')
        m = re.search(r'^(\S+) \| class (\S+) \| graph (.*?) \| title (.*)$', lines[0])
        if not m:
            continue
        name, cls, graph, title = m.groups()
        props = {l[7:].partition(' = ')[0]: l[7:].partition(' = ')[2] for l in lines[1:] if l.startswith('  PROP ')}
        pins = {}
        for l in lines[1:]:
            if l.startswith('  PIN '):
                p = l[6:]
                d, _, rest = p.partition(' ')
                pname = rest.split(' ', 1)[0]
                link = p.split('->', 1)[1].strip().split() if '->' in p else []
                dm = re.search(r' = (.*?)(?: ->|$)', p)
                pins[(d, pname)] = {"links": link, "default": dm.group(1) if dm else ''}
        binds = re.findall(r'\("([\w ]+)", ?\(.*?PathAsText="([^"]*)"', '\n'.join(l for l in lines if l.startswith('  BIND ')))
        nodes[(graph, name)] = {"cls": cls, "title": title, "props": props, "pins": pins, "binds": dict(binds)}
    return nodes


def source(nodes, graph, ref):
    """the node a pin link points at: 'Node.Pin' -> node key"""
    n = ref.split('.')[0]
    return (graph, n) if (graph, n) in nodes else None


def evaluator_time(node):
    sm = re.search(r"Sequence=\"?/Script/[\w.]+'[^']*\.([\w]+)'", node["props"].get("Node", ""))
    t = node["pins"].get(("in", "ExplicitTime"), {}).get("default") or ''
    try:
        t = float(t)
    except ValueError:
        t = 0.0
    return (sm.group(1) if sm else None), t


def follow(nodes, graph, key, want_curve_blend=True):
    """from a pose node, find (stand, move, crouch) evaluator times and an aim sweep: through Apply Additive (base), Blend
    Multi (Poses_0 = standing / moving, Poses_1 = crouching), TwoWay by W_Gait (A = standing, B = moving)."""
    out = {"stand": None, "move": None, "crouch": None, "sweep": None, "sweep_crouch": None, "secondary": None, "sheet": None}

    def walk(k, slot):
        if k is None:
            return
        n = nodes[k]
        c = n["cls"]
        if c == 'AnimGraphNode_SequenceEvaluator':
            sheet, t = evaluator_time(n)
            if 'Sweep' in (sheet or ''):
                out["sweep_crouch" if 'Crouch' in sheet else "sweep"] = sheet
                return
            out["sheet"] = out["sheet"] or sheet
            if slot and out[slot] is None:
                out[slot] = t
            return
        links = lambda pin: [source(nodes, graph, r) for r in n["pins"].get(("in", pin), {}).get("links", [])]
        if c in ('AnimGraphNode_ApplyAdditive', 'AnimGraphNode_ApplyMeshSpaceAdditive'):
            add = links('Additive')
            if add and add[0] and 'SecondaryMotion' in nodes[add[0]]["title"]:
                alpha = n["pins"].get(("in", "Alpha"), {}).get("default") or '1'
                try:
                    out["secondary"] = float(alpha)
                except ValueError:
                    out["secondary"] = 1.0
            elif add and add[0]:
                walk(add[0], None)  # an aim sweep
            for s in links('Base'):
                walk(s, slot)
        elif c == 'AnimGraphNode_MultiWayBlend':
            p0, p1 = links('Poses_0'), links('Poses_1')
            if 'BasePose_CLF' in n["binds"].get("DesiredAlphas_1", ''):
                # the stance blend: Poses_1 is the crouching frame
                for s in p0:
                    walk(s, slot or 'stand')
                for s in p1:
                    walk(s, 'crouch')
            else:
                # a direction blend (arms cycles by VelocityBlend): not a sheet frame
                for s in p0:
                    walk(s, slot)
        elif c == 'AnimGraphNode_TwoWayBlend':
            curve = n["pins"].get(("in", "AlphaCurveName"), {}).get("default", '')
            if curve == 'W_Gait':
                for s in links('A'):
                    walk(s, 'stand' if slot in (None, 'stand') else slot)
                for s in links('B'):
                    walk(s, 'move' if slot in (None, 'stand') else slot)
            elif curve == 'Weight_InAir':
                for s in links('A'):
                    walk(s, slot)
            else:
                for s in links('A'):
                    walk(s, slot)
        elif c in ('AnimGraphNode_ModifyCurve', 'AnimGraphNode_Slot'):
            for pin in ('SourcePose', 'Source'):
                for s in links(pin):
                    walk(s, slot)
        elif c == 'AnimGraphNode_StateResult':
            for s in links('Result'):
                walk(s, slot)
        elif c == 'AnimGraphNode_BlendListByInt':
            for s in links('BlendPose_0'):
                walk(s, slot)
    walk(key, None)
    if out["move"] is None:
        out["move"] = out["stand"]
    return out


def overrides(nodes, graph):
    """ALS's OverlayOverrideState (1 mantling, 2 rolling, 3 getting up: set by its montages' notify states): a Blend
    Poses by int in the state, each override a frame of the sheet, some through a Modify Curve that sets layering
    curves (Box while mantling: Spine_Add / Head_Add 0.5). {"1": {"time": t, "curves": {name: value}}, ...}"""
    bl = next(((g, n) for (g, n), v in nodes.items() if g == graph and v["cls"] == 'AnimGraphNode_BlendListByInt'
               and 'OverlayOverrideState' in ' '.join(v["binds"].values())), None)
    out = {}
    if not bl:
        return out
    for i in (1, 2, 3):
        for r in nodes[bl]["pins"].get(("in", f"BlendPose_{i}"), {}).get("links", []):
            k = source(nodes, graph, r)
            curves = {}
            if k and nodes[k]["cls"] == 'AnimGraphNode_ModifyCurve':
                names = re.findall(r'"([\w]+)"', (re.search(r'CurveNames=\(([^)]*)\)', nodes[k]["props"].get("Node", "")) or [None, ""])[1])
                for j, nm in enumerate(names):
                    try:
                        curves[nm] = float(nodes[k]["pins"].get(("in", f"CurveValues_{j}"), {}).get("default") or 0.0)
                    except ValueError:
                        curves[nm] = 0.0
                k = next((source(nodes, graph, r2) for r2 in nodes[k]["pins"].get(("in", "SourcePose"), {}).get("links", [])), None)
            if k and nodes[k]["cls"] == 'AnimGraphNode_SequenceEvaluator':
                out[str(i)] = {"time": evaluator_time(nodes[k])[1], "curves": curves}
    return out


def main():
    dump, out = sys.argv[1], sys.argv[2]
    nodes = parse(dump)
    states = {}
    for (graph, name), n in nodes.items():
        m = re.match(r'^OverlayLayer\.AnimGraphNode_StateMachine_\d+\.Overlay States\.AnimStateNode_\d+\.([^.]+)$', graph)
        if not m or n["cls"] != 'AnimGraphNode_StateResult':
            continue
        state = m.group(1)
        subs = {}
        # weapon states: a sub state machine with Relaxed / Ready / Aiming states
        for (g2, n2), v in nodes.items():
            mm = re.match(re.escape(graph) + r'\.AnimGraphNode_StateMachine_\d+\.[^.]+\.AnimStateNode_\d+\.([^.]+)$', g2)
            if mm and v["cls"] == 'AnimGraphNode_StateResult':
                sub = mm.group(1)
                kind = next((k for k in ("Relaxed", "Ready", "Aiming") if k in sub), None)
                if kind:
                    subs[kind] = follow(nodes, g2, (g2, n2))
        if not subs:
            # a state that switches by rotation mode (Binoculars, Torch: Blend Poses by EALSRotationMode): the first pose
            # is the relaxed one, the one that carries an aim sweep the aiming one
            enum = next(((g2, n2) for (g2, n2), v in nodes.items() if g2 == graph and v["cls"] == 'AnimGraphNode_BlendListByEnum'
                         and 'RotationMode' in ' '.join(v["binds"].values())), None)
            if enum:
                poses = sorted((k[1], k) for k in nodes[enum]["pins"] if k[0] == 'in' and k[1].startswith('BlendPose_'))
                found = []
                for _, k in poses:
                    for r in nodes[enum]["pins"][k]["links"]:
                        f = follow(nodes, graph, source(nodes, graph, r))
                        found.append(f)
                if found:
                    subs["Relaxed"] = found[0]
                    aim = next((f for f in found if f["sweep"]), None)
                    if aim:
                        subs["Aiming"] = aim
            if not subs:
                subs["Relaxed"] = follow(nodes, graph, (graph, name))
        sheet = next((v["sheet"] for v in subs.values() if v["sheet"]), None)
        if sheet:
            states[state] = {"sheet": sheet, "subs": subs, "override": overrides(nodes, graph)}
    json.dump(states, open(out, 'w'), indent=1)
    for k, v in sorted(states.items()):
        print(k, v["sheet"], {s: (x["stand"], x["move"], x["crouch"], x["sweep"], x["secondary"]) for s, x in v["subs"].items()}, v["override"])


if __name__ == '__main__':
    main()
