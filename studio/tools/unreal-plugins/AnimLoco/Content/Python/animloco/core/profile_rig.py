"""L0 rig profile: find the functional chains of ANY skeleton (biped, quadruped, multi-legged, tailed)
from bone hierarchy and reference-pose geometry. Bone names are only a cross-check, never required.

Input : one skeleton record from skeletons.json ({"path", "bones": [{"name","parent","pos"}]}),
        positions in component space, Z up (Unreal).
Output: {"root","body","pelvis","height","forward","right","chains":[...],"foot_sets":[...],"notes":[...]}
        chain roles: leg | arm | spine | neck_head | tail | helper | other ; side: L | R | C

python profile_rig.py <skeletons.json> [<out.json>]
"""
import json, math, re, sys

SIG_FRAC = 0.08      # a child subtree shorter than this share of the height is detail (fingers, toes, twist)
GROUND_FRAC = 0.12   # a bone this close to the lowest bone (share of the height) touches the ground ...
BODY_GROUND_FRAC = 0.2  # ... and never more than this share of the body bone's height
ATTACH_TOL = 0.25    # twist bones: within this share of the segment length from the parent->main segment
DIGIT_FRAC = 0.5     # branches all shorter than this share of the chain so far are digits: the chain ends
PAIR_TOL = 0.15      # mirrored chains: tip heights within this share of the height

L_TOK = {"l", "left", "lf", "lft"}
R_TOK = {"r", "right", "rt", "rgt"}
ROLE_TOK = {
    "leg": {"thigh", "calf", "shin", "leg", "foot", "knee", "ankle", "hoof", "paw", "toe", "upleg"},
    "arm": {"clavicle", "shoulder", "upperarm", "arm", "forearm", "elbow", "hand", "wrist", "wing"},
    "neck_head": {"neck", "head", "skull", "jaw"},
    "tail": {"tail"},
    "spine": {"spine", "chest", "torso", "back"},
    "helper": {"ik", "vb", "virtual", "attach", "weapon", "socket", "camera", "prop"},
}


def tokens(name):
    s = re.sub(r"([a-z])([A-Z])", r"\1 \2", name)
    return [t for t in re.split(r"[\s_.\-:|]+", s.lower()) if t and not t.isdigit()]


def name_side(name):
    t = tokens(name)
    if any(x in L_TOK for x in t):
        return "L"
    if any(x in R_TOK for x in t):
        return "R"
    return None


def name_roles(bones):
    hits = {}
    for b in bones:
        for tk in tokens(b):
            tk = re.sub(r"\d+$", "", tk)
            for role, words in ROLE_TOK.items():
                if tk in words:
                    hits[role] = hits.get(role, 0) + 1
    return hits


def sub(a, b):
    return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def norm(a):
    return math.sqrt(dot(a, a))


def cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def unit(a):
    n = norm(a) or 1.0
    return [a[0] / n, a[1] / n, a[2] / n]


def profile(skel):
    notes = []
    bones = skel["bones"]
    pos = {b["name"]: b["pos"] for b in bones}
    parent = {b["name"]: b.get("parent") for b in bones}
    if not skel.get("has_parents", True) or all(p is None for p in list(parent.values())[1:]):
        return {"path": skel.get("path"), "error": "bone parents unknown (no SkeletalMesh uses this skeleton)"}
    kids = {n: [] for n in pos}
    for n, p in parent.items():
        if p is not None:
            kids[p].append(n)
    roots = [n for n, p in parent.items() if p is None]
    root = roots[0]
    if len(roots) > 1:
        notes.append(f"several root bones {roots}; using {root}")

    zs = [p[2] for p in pos.values()]
    zmin, zmax = min(zs), max(zs)
    height = zmax - zmin or 1.0

    subtree = {}

    def walk(n):
        out = [n]
        for k in kids[n]:
            out += walk(k)
        subtree[n] = out
        return out

    walk(root)
    ext = {n: max(norm(sub(pos[d], pos[n])) for d in subtree[n]) for n in pos}

    def seg(n):
        return norm(sub(pos[n], pos[parent[n]])) if parent[n] else 0.0

    def significant(c):
        return ext[c] + seg(c) >= SIG_FRAC * height

    def tip_of(n):
        return max(subtree[n], key=lambda d: (norm(sub(pos[d], pos[n])), -len(subtree[d])))

    # body = the root child carrying most of the skeleton; other root children are helper chains
    rk = kids[root]
    body = max(rk, key=lambda k: len(subtree[k])) if rk else root
    helpers = [k for k in rk if k != body]

    chains = []
    # "near the ground" scales with the body, not the whole rig: a turret or raised wings must not
    # make half a leg count as touching the ground
    body_h = pos[body][2] - zmin
    ground = min(GROUND_FRAC * height, BODY_GROUND_FRAC * body_h) if body_h > 0 else GROUND_FRAC * height
    helper_bones = {d for h in helpers for d in subtree[h]}
    # --- legs from ground contact, not from chain shape: a mechanical or clawed foot branches into many
    # toes, pistons and cables, so a leg is "the path from a split above the ground down to the lowest
    # common ancestor of its contact bones"
    contacts = {n for n in pos if n not in helper_bones and pos[n][2] - zmin <= ground}
    has_c = {n: any(d in contacts for d in subtree[n]) for n in pos}

    def contact_kids(n):
        """Children leading to the ground; a bare leaf near the ankle (calf twist on UEFN) is not a leg
        when a real limb sits beside it."""
        ck = [k for k in kids[n] if has_c[k]]
        limbs = [k for k in ck if kids[k]]
        return limbs if limbs else ck

    def high_split(n):
        return pos[n][2] - zmin > ground and len(contact_kids(n)) >= 2

    def reachable_contacts(n):
        """Contacts reached through contact_kids, so a dropped ankle leaf does not hold the foot back."""
        out = [n] if n in contacts else []
        for k in contact_kids(n):
            out += reachable_contacts(k)
        return out

    def leg_from(split, k):
        cs = reachable_contacts(k)
        path, n = [k], k
        while True:
            inner = contact_kids(n)
            if len(inner) == 1 and all(d in subtree[inner[0]] for d in cs):
                n = inner[0]
                path.append(n)
                continue
            break
        # tip: among ALL contacts under the end, the lowest band (cables and pistons sit higher), then farthest
        under = [d for d in subtree[n] if d in contacts] or [n]
        zlow = min(pos[d][2] for d in under)
        band = [d for d in under if pos[d][2] - zlow <= 0.5 * ground]
        tip = max(band, key=lambda d: (norm(sub(pos[d], pos[n])) if d != n else -1.0))
        return {"bones": path, "parent": split, "end": n, "tip": tip, "terminal": True, "role": "leg"}

    def find_legs(n):
        ck = contact_kids(n)
        if high_split(n):
            for k in ck:
                if any(high_split(d) for d in subtree[k]):
                    find_legs(k)          # e.g. the spine of a quadruped, carrying the front legs
                else:
                    chains.append(leg_from(n, k))
        else:
            for k in ck:
                find_legs(k)

    find_legs(body)
    leg_roots = {c["bones"][0] for c in chains}
    leg_bones = {d for c in chains for d in subtree[c["bones"][0]]}
    depth = {}
    for n in pos:
        d, p = 0, parent[n]
        while p is not None:
            d, p = d + 1, parent[p]
        depth[n] = d

    # pelvis = the shallowest bone legs branch from; without legs, the first branch below the body
    splits = sorted({c["parent"] for c in chains}, key=lambda n: depth[n])
    if splits:
        pelvis = splits[0]
    else:
        pelvis = body
        while True:
            sig = [k for k in kids[pelvis] if significant(k)]
            if len(sig) != 1:
                break
            pelvis = sig[0]

    def reach(k):
        return ext[k] + seg(k)

    def near_segment(p, a, b):
        ab = sub(pos[b], pos[a])
        L2 = dot(ab, ab) or 1e-9
        t = dot(sub(p, pos[a]), ab) / L2
        if t < -0.05 or t > 1.05:
            return False
        q = [pos[a][i] + t * ab[i] for i in range(3)]
        return norm(sub(p, q)) <= ATTACH_TOL * math.sqrt(L2)

    def attachment(n, k, main):
        """A bone hanging on the limb rather than extending it: a single leaf (pec, latissimus, wrist), a
        corrective root sitting on its parent, or a subtree lying along the parent->main segment (twist bones)."""
        if not kids[k] or seg(k) < 0.01 * height:
            return True
        return all(near_segment(pos[d], n, main) for d in subtree[k])

    def follow(start, from_branch):
        path, n = [start], start
        while True:
            cand = [k for k in kids[n] if significant(k) or k in leg_roots]  # a leg root still ends a chain
            main = max(cand, key=reach) if cand else None
            top = reach(main) if main else 0.0
            sig = [k for k in cand if k in leg_roots or k == main or not attachment(n, k, main)]
            body_kids = [k for k in sig if k not in leg_roots]
            run = sum(seg(b) for b in path[1:]) + seg(path[0])
            if len(body_kids) >= 2 and not (set(sig) & leg_roots) and top < DIGIT_FRAC * run:
                body_kids = []  # a hand / paw: digits much shorter than the limb, the chain ends here
            if len(sig) == 1 and body_kids:
                n = body_kids[0]
                path.append(n)
                continue
            chains.append({"bones": path, "parent": from_branch, "end": n, "tip": tip_of(n),
                           "terminal": not body_kids})
            for k in body_kids:
                follow(k, n)
            return

    for k in kids[pelvis]:
        if k not in leg_bones and significant(k):
            follow(k, pelvis)
    for h in helpers:
        chains.append({"bones": subtree[h], "parent": root, "end": tip_of(h), "tip": tip_of(h),
                       "terminal": True, "role": "helper"})
    for c in chains:
        c["tip_height"] = round((pos[c["tip"]][2] - zmin) / height, 3)
        c["length"] = sum(seg(b) for b in c["bones"][1:]) + norm(sub(pos[c["tip"]], pos[c["end"]])) + seg(c["bones"][0])

    # --- axes: lateral from mirrored sibling chains (same branch, same length, similar tip height)
    diffs = []
    by_parent = {}
    for c in chains:
        if c.get("role") != "helper":
            by_parent.setdefault(c["parent"], []).append(c)
    for sibs in by_parent.values():
        for i in range(len(sibs)):
            for j in range(i + 1, len(sibs)):
                a, b = sibs[i], sibs[j]
                if len(a["bones"]) != len(b["bones"]) or not a["terminal"] or not b["terminal"]:
                    continue
                d = sub(pos[a["tip"]], pos[b["tip"]])
                if abs(d[2]) > PAIR_TOL * height:
                    continue
                a.setdefault("pairs", []).append(b["tip"])
                b.setdefault("pairs", []).append(a["tip"])
                diffs.append(d)
    if diffs:
        sx = sum(abs(d[0]) for d in diffs)
        sy = sum(abs(d[1]) for d in diffs)
        lateral = [1.0, 0.0, 0.0] if sx >= sy else [0.0, 1.0, 0.0]
    else:
        lateral = [1.0, 0.0, 0.0]
        notes.append("no mirrored chains: lateral axis assumed X")
    fwd_axis = cross([0.0, 0.0, 1.0], lateral)  # horizontal, perpendicular to lateral

    # forward sign: feet point forward (tip ahead of the leg's end bone), head/neck ahead of pelvis
    score = 0.0
    has_legs = any(c.get("role") == "leg" for c in chains)
    for c in chains:
        if c.get("role") == "leg" and c["tip"] != c["end"]:
            score += dot(sub(pos[c["tip"]], pos[c["end"]]), fwd_axis)
    # the highest unpaired terminal chain is the head (a tail sits lower and behind; counting both cancels out)
    centre_terms = [c for c in chains if c.get("role") is None and c["terminal"] and not c.get("pairs")]
    if has_legs:
        if centre_terms:
            top = max(centre_terms, key=lambda c: pos[c["tip"]][2])
            score += dot(sub(pos[top["tip"]], pos[pelvis]), fwd_axis)
    elif centre_terms:
        # Limbless / aquatic rig: head and tail share similar Z. Paired side fins sit nearer the anterior
        # (front) end, while the trailing propulsion/tail chain is typically longer and extends posteriorly.
        paired_fins = [c for c in chains if c.get("role") is None and c.get("pairs")]
        if paired_fins:
            fin_centroid = [
                sum(pos[c["start"] if "start" in c else c["bones"][0]][i] for c in paired_fins) / len(paired_fins)
                for i in range(3)
            ]
            # The unpaired central chain whose tip is farther from the fin centroid along the longest axis is the tail.
            tail_cand = max(centre_terms, key=lambda c: (c["length"], norm(sub(pos[c["tip"]], fin_centroid))))
            head_cands = [c for c in centre_terms if c is not tail_cand]
            if head_cands:
                head_cand = max(head_cands, key=lambda c: pos[c["tip"]][2])
                score += dot(sub(pos[head_cand["tip"]], pos[tail_cand["tip"]]), fwd_axis)
            else:
                # Only a trailing chain exists: point forward opposite to the tail.
                score -= dot(sub(pos[tail_cand["tip"]], pos[pelvis]), fwd_axis)
        else:
            tail_cand = max(centre_terms, key=lambda c: c["length"])
            score -= dot(sub(pos[tail_cand["tip"]], pos[pelvis]), fwd_axis)
    forward = fwd_axis if score >= 0 else [-v for v in fwd_axis]
    right = cross([0.0, 0.0, 1.0], forward)  # Unreal: X forward, Y right, Z up => right = up x forward

    # --- sides
    for c in chains:
        if c.get("role") == "helper":
            c["side"] = "C"
            continue
        lat = dot(sub(pos[c["tip"] if c["terminal"] else c["end"]], pos[pelvis]), right)
        geo = "C" if abs(lat) < 0.03 * height else ("R" if lat > 0 else "L")
        hinted = [s for s in (name_side(b) for b in c["bones"]) if s]
        hint = max(set(hinted), key=hinted.count) if hinted else None
        c["side"] = geo
        if hint and geo != "C" and hint != geo:
            notes.append(f"chain {c['bones'][0]}: geometry says {geo}, names say {hint} (mirrored mesh or "
                         f"non-standard axes?) — names kept")
            c["side"] = hint

    # --- roles, pass 2: everything that is not a leg or helper
    head_chain = None
    centre = [c for c in chains if c.get("role") is None and c["terminal"] and c["side"] == "C"]
    if centre:
        if has_legs:
            # head: the central terminal chain whose tip is highest + furthest forward
            head_chain = max(centre, key=lambda c: pos[c["tip"]][2] + 0.5 * dot(pos[c["tip"]], forward))
        else:
            # limbless / aquatic: prefer the central chain furthest forward (even if Z matches tail)
            head_chain = max(centre, key=lambda c: dot(sub(pos[c["tip"]], pos[pelvis]), forward) + 0.1 * pos[c["tip"]][2])
        head_chain["role"] = "neck_head"
        for c in centre:
            if c is not head_chain and dot(sub(pos[c["tip"]], pos[pelvis]), forward) < 0:
                c["role"] = "tail"
    elif not has_legs:
        # Limbless rig whose tail is a non-terminal chain (e.g., spine branching into tail segments):
        # pick the most posterior chain as tail and the most anterior chain as neck_head if distinct.
        unpaired = [c for c in chains if c.get("role") is None and c["side"] == "C"]
        if unpaired:
            front_c = max(unpaired, key=lambda c: dot(sub(pos[c["tip"]], pos[pelvis]), forward))
            back_c = min(unpaired, key=lambda c: dot(sub(pos[c["tip"]], pos[pelvis]), forward))
            if front_c is not back_c:
                front_c["role"] = "neck_head"
                back_c["role"] = "tail"
                head_chain = front_c
            elif dot(sub(pos[back_c["tip"]], pos[pelvis]), forward) < 0:
                back_c["role"] = "tail"
    # spine = the non-terminal chains on the path from the pelvis to the head
    on_head_path = set()
    if head_chain:
        p = parent[head_chain["bones"][0]]
        while p is not None and p != pelvis:
            on_head_path.add(p)
            p = parent[p]
    leg_len = pos[pelvis][2] - zmin or height
    for c in chains:
        if c.get("role"):
            continue
        if (c["terminal"] and c["side"] in "LR" and c.get("pairs") and len(c["bones"]) >= 3
                and c["length"] >= 0.4 * leg_len):
            c["role"] = "arm"
        elif not c["terminal"] and (c["end"] in on_head_path or not head_chain):
            c["role"] = "spine"
        else:
            c["role"] = "other"
    for c in chains:
        hits = name_roles(c["bones"])
        if hits and c["role"] not in ("helper",):
            best = max(hits, key=hits.get)
            if best != c["role"] and not (best == "spine" and c["role"] == "neck_head"):
                c["name_hint"] = best

    # --- foot sets for a procedural locomotor: legs grouped front-to-back by where the leg starts
    legs = [c for c in chains if c["role"] == "leg"]
    legs.sort(key=lambda c: -dot(pos[c["bones"][0]], forward))
    groups = []
    for c in legs:
        f = dot(pos[c["bones"][0]], forward)
        if groups and abs(groups[-1]["f"] - f) < 0.1 * height:
            groups[-1]["legs"].append(c)
        else:
            groups.append({"f": f, "legs": [c]})
    # feet = the leg's end bone (what Locomotor's AnkleBone and PBIK effectors take: Epic's CR_Walker drives the
    # Mech by foot_*_01, not the toe tips); tips = the lowest contact, used to detect planted feet
    foot_sets = [{"feet": [c["end"] for c in sorted(g["legs"], key=lambda c: c["side"])],
                  "tips": [c["tip"] for c in sorted(g["legs"], key=lambda c: c["side"])],
                  "phase_offset": round(0.5 * i / max(1, len(groups)), 3) if len(groups) > 1 else 0.0}
                 for i, g in enumerate(groups)]
    if len(groups) > 2:
        notes.append(f"{len(legs)} legs in {len(groups)} sets: phase offsets are a starting point, tune per gait")

    spine = [c for c in chains if c["role"] == "spine"]
    out_chains = [{"role": c["role"], "side": c["side"], "start": c["bones"][0], "end": c["end"], "tip": c["tip"],
                   "bones": c["bones"], **({"name_hint": c["name_hint"]} if c.get("name_hint") else {}),
                   **({"tip_height": c["tip_height"]} if "tip_height" in c else {})} for c in chains]
    counts = {}
    for c in out_chains:
        counts[c["role"]] = counts.get(c["role"], 0) + 1
    legs_out = [c for c in out_chains if c["role"] == "leg"]
    arms_out = [c for c in out_chains if c["role"] == "arm"]
    tails_out = [c for c in out_chains if c["role"] == "tail"]
    spine_out = [c for c in out_chains if c["role"] == "spine"]
    head_out = [c for c in out_chains if c["role"] == "neck_head"]
    fin_out = [c for c in out_chains if c["role"] == "other" and c["side"] in ("L", "R")]

    # --- geometry-only morphology classification (zero bone-name assumptions)
    n_legs = len(legs_out)
    if n_legs == 0:
        morphology = "aquatic_limbless"
        locomotion_domain = "aquatic_3d"
        confidence = 0.85 if (tails_out or spine_out) else 0.6
    elif n_legs == 2:
        morphology = "biped"
        locomotion_domain = "ground_2d"
        confidence = 0.95 if (spine_out and head_out) else 0.8
    elif n_legs == 4:
        morphology = "quadruped"
        locomotion_domain = "ground_2d"
        confidence = 0.95 if len(foot_sets) == 2 else 0.8
    else:
        morphology = "multileg"
        locomotion_domain = "ground_2d"
        confidence = 0.9 if len(foot_sets) >= 3 else 0.75

    # --- semantic domain partitioning (PropulsionDomain vs OverlayAimDomain)
    wave_bones = []
    for c in spine_out + tails_out:
        for b in c["bones"]:
            if b not in wave_bones:
                wave_bones.append(b)
    if morphology == "aquatic_limbless" and not wave_bones:
        # Fallback for ultra-simple limbless rigs: every non-helper chain except head.
        for c in out_chains:
            if c["role"] not in ("helper", "neck_head"):
                for b in c["bones"]:
                    if b not in wave_bones:
                        wave_bones.append(b)

    overlay_boundary = (
        spine_out[0]["bones"][0]
        if spine_out
        else (head_out[0]["bones"][0] if head_out else pelvis)
    )
    aim_chain = []
    for c in spine_out + head_out:
        for b in c["bones"]:
            if b not in aim_chain:
                aim_chain.append(b)

    domains = {
        "propulsion": {
            "domain": "PropulsionDomain",
            "mode": locomotion_domain,
            "root": root,
            "body": pelvis,
            "limbs": [
                {
                    "slot": f"@propulsion.limb[{i}]",
                    "side": c["side"],
                    "start": c["start"],
                    "end": c["end"],
                    "tip": c["tip"],
                    "bones": c["bones"],
                }
                for i, c in enumerate(legs_out)
            ],
            "fins": [
                {
                    "slot": f"@propulsion.fin[{i}]",
                    "side": c["side"],
                    "start": c["start"],
                    "end": c["end"],
                    "tip": c["tip"],
                    "bones": c["bones"],
                }
                for i, c in enumerate(fin_out)
            ],
            "spine_wave": [
                {"slot": f"@propulsion.wave[{i}]", "bone": b}
                for i, b in enumerate(wave_bones)
            ],
            "tail": [b for c in tails_out for b in c["bones"]],
        },
        "overlay_aim": {
            "domain": "OverlayAimDomain",
            "boundary_bone": overlay_boundary,
            "overlay_root": overlay_boundary,
            "aim_bones": aim_chain,
            "head": head_chain["tip"] if head_chain else None,
            "arms": [
                {
                    "slot": f"@overlay.arm[{i}]",
                    "side": c["side"],
                    "start": c["start"],
                    "end": c["end"],
                    "tip": c["tip"],
                    "bones": c["bones"],
                }
                for i, c in enumerate(arms_out)
            ],
            "pelvis_isolated": locomotion_domain == "ground_2d",
        },
    }

    semantic_slots = {
        "@propulsion.root": root,
        "@propulsion.body": pelvis,
        "@propulsion.limb[*].start": [c["start"] for c in legs_out],
        "@propulsion.limb[*].end": [c["end"] for c in legs_out],
        "@propulsion.limb[*].tip": [c["tip"] for c in legs_out],
        "@propulsion.wave[*]": wave_bones,
        "@propulsion.tail[*]": [b for c in tails_out for b in c["bones"]],
        "@overlay.root": overlay_boundary,
        "@overlay.arm[*].end": [c["end"] for c in arms_out],
        "@overlay.arm[*].tip": [c["tip"] for c in arms_out],
        "@aim.head": head_chain["tip"] if head_chain else None,
        "@aim.chain[*]": aim_chain,
    }

    return {"path": skel.get("path"), "root": root, "body": body, "pelvis": pelvis,
            "spine_base": spine[0]["bones"][0] if spine else None,
            "head": head_chain["tip"] if head_chain else None,
            "height": round(height, 2), "pelvis_height": round(pos[pelvis][2] - zmin, 2), "forward": [round(v, 3) for v in forward],
            "right": [round(v, 3) for v in right], "counts": counts, "chains": out_chains,
            "legs": legs_out,
            "arms": arms_out,
            "morphology": morphology,
            "locomotion_domain": locomotion_domain,
            "confidence": round(confidence, 3),
            "domains": domains,
            "semantic_slots": semantic_slots,
            "foot_sets": foot_sets, "notes": notes}


def profile_skeleton(skel: dict) -> dict:
    """Entry-point alias used by AnimLoco toolsets."""
    return profile(skel)


def key_bones(prof: dict) -> list[str]:
    """Return the minimal set of key bones needed to sample root/pelvis/feet/hands/head motion."""
    if not prof or "error" in prof:
        return []
    out = []
    for b in (prof.get("root"), prof.get("pelvis"), prof.get("head")):
        if b and b not in out:
            out.append(b)
    for fs in prof.get("foot_sets", []):
        for f in fs.get("feet", []) + fs.get("tips", []):
            if f and f not in out:
                out.append(f)
    for c in prof.get("chains", []):
        if c.get("role") in ("arm", "tail", "spine"):
            for b in (c.get("end"), c.get("tip")):
                if b and b not in out:
                    out.append(b)
    return out


def main():
    data = json.load(open(sys.argv[1], encoding="utf-8"))
    res = [profile(s) for s in data.get("skeletons", [data])]
    text = json.dumps({"profiles": res}, indent=1, ensure_ascii=False)
    if len(sys.argv) > 2:
        open(sys.argv[2], "w", encoding="utf-8").write(text)
    for p in res:
        print(p.get("path"), "ERROR " + p["error"] if "error" in p else p["counts"])


if __name__ == "__main__":
    main()
