"""Stage D, L5 actions from data: one builder for every gameplay action (jump, attack, slide, vault, a game's own).

python build_action.py <intake_dir> <skeleton path> --spec <actions.json> --folder /Game/_AnimBuild/<N> --name <N>
       [--extra-intake <dir> ...] [--db-name <posesearch --name>] [--character <BP path>] [--only <action> ...]

An action is a spec (actions.json, README "Action contract"), not code. This builds what the specs ask for:
  - montages for every montage variant (clip picked by its select / pick rules; contact curves added where the pack
    lacks them) under --folder;
  - DA_<N>_Actions, a UAnimBuildActionSet holding the specs as the runtime reads them (conditions, movement primitive
    and its parameters, montage variants, phases with their chooser ids, blend and interrupt rules, layering, exit);
  - the character Blueprint's ActionSet (--character, default <folder>/BP_<N>).
The Motion Matching databases of the phases are built by build_posesearch.py --actions <spec> (database_groups below),
in the same run as the locomotion ones (they share its normalization set); their chooser rows by
build_chooser.py --gasp --actions <spec> (chooser_rows below). Writes <intake>/actions_<N>.json (the resolved specs:
phase ids, montages, clips) for pie_test.py. Prints one line: ACTIONS RESULT DONE | PARTLY DONE | NOT DONE
"""
import argparse, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

# condition fields (actions.json snake case -> FAnimBuildActionCondition)
TRI_FIELDS = {"running": "running", "falling": "falling", "moving": "moving", "crouched": "crouched",
              "input_held": "input_held", "montage_playing": "montage_playing"}
NUM_FIELDS = {"min_speed": "min_speed", "max_speed": "max_speed", "min_vertical_speed": "min_vertical_speed",
              "max_since_landed": "max_since_landed", "min_landing_speed": "min_landing_speed",
              "max_since_end": "max_since_end", "min_time_running": "min_time_running", "max_time_running": "max_time_running",
              "min_move_angle": "min_move_angle", "max_move_angle": "max_move_angle",
              "min_move_yaw": "min_move_yaw", "max_move_yaw": "max_move_yaw"}
MOVEMENT = {"locomotion": "LOCOMOTION", "character_jump": "CHARACTER_JUMP", "root_motion_montage": "ROOT_MOTION_MONTAGE",
            "ground_coast": "GROUND_COAST", "motion_warp_to_target": "MOTION_WARP_TO_TARGET"}
MOVEMENT_PARAMS = ("friction", "braking_deceleration", "input_scale", "capsule_height_scale", "entry_speed", "exit_speed_cap")
ENTRY_DIRECTION = {"velocity": "VELOCITY", "input": "INPUT", "facing": "FACING"}


def load_spec(path):
    spec = json.load(open(path, encoding="utf-8"))
    names = [a["name"] for a in spec["actions"]]
    if len(set(names)) != len(names):
        raise SystemExit(f"NOT DONE: action names repeat in {path}")
    for a in spec["actions"]:
        own = a.get("movement", {}).get("owner", "locomotion")
        if own not in MOVEMENT:
            raise SystemExit(f"NOT DONE: action {a['name']}: movement owner {own!r} is not one of {sorted(MOVEMENT)}")
        for c in _conditions(a):
            bad = set(c) - set(TRI_FIELDS) - set(NUM_FIELDS)
            if bad:
                raise SystemExit(f"NOT DONE: action {a['name']}: unknown condition fields {sorted(bad)}")
    return spec


def _conditions(a):
    yield a.get("start_if", {})
    yield a.get("trigger", {}).get("when", {})
    for c in a.get("exit", {}).get("any", []):
        yield c
    for m in a.get("playback", {}).get("montages", []):
        yield m.get("when", {})
    for p in a.get("phases", []):
        yield p.get("when", {})
        for b in p.get("blend", []):
            yield b.get("when", {})


def load_manifest(intake, extra=()):
    """The intake's clips plus those of --extra-intake dirs (clips a project supplies for its actions)."""
    man = []
    for d in [intake, *extra]:
        man += json.load(open(os.path.join(d, "manifest.json"), encoding="utf-8"))["anims"]
    return man


# ---- clip selection -------------------------------------------------------------------------------------------------

def clip_name(a):
    return a["path"].rsplit(".", 1)[-1]


def _value_ok(v, want):
    if isinstance(want, dict) and "not" in want:
        return not _value_ok(v, want["not"])
    if isinstance(want, list):
        return v in want
    return v == want


def matches(a, rule):
    """A selection rule against one manifest entry. Keys: any_of [rules]; capability / role / gait / style / stance
    (a value, a list, {"not": ...}; null = unset); name / not_name (regex on the clip name); root_motion (bool);
    feature {name: [lo, hi, value if missing]} (lo inclusive, hi exclusive, null = open; booleans compare equal)."""
    if "any_of" in rule:
        rest = {k: v for k, v in rule.items() if k != "any_of"}
        return any(matches(a, r) for r in rule["any_of"]) and matches(a, rest)
    for k in ("capability", "role", "gait", "style", "stance"):
        if k in rule and not _value_ok(a.get(k), rule[k]):
            return False
    n = clip_name(a)
    if "name" in rule and not re.search(rule["name"], n, re.I):
        return False
    if "not_name" in rule and re.search(rule["not_name"], n, re.I):
        return False
    f = a.get("features") or {}
    if "root_motion" in rule and (f.get("root_motion") is not False) != bool(rule["root_motion"]):
        return False
    for k, rng in (rule.get("feature") or {}).items():
        lo, hi, dflt = (list(rng) + [None, None, None])[:3]
        v = f.get(k, dflt)
        if v is None:
            return False
        if isinstance(lo, bool) or isinstance(v, bool):
            if v != lo:
                return False
            continue
        if (lo is not None and v < lo) or (hi is not None and v >= hi):
            return False
    return True


def stance_key(a):
    """GASP's database prefix for a clip: style and stance (Stand, Crouch, Neutral_Stand ...)."""
    return (a["style"] + "_" if a.get("style") else "") + (a.get("stance") or "stand").capitalize()


def pick(cands, how):
    """'min f1,f2' / 'max f1': the clip with the smallest / largest features (ties by the next one)."""
    if not cands:
        return None
    mode, _, keys = how.partition(" ")
    keys = keys.split(",")
    key = lambda a: tuple((a.get("features") or {}).get(k, 0) for k in keys)
    return (min if mode == "min" else max)(cands, key=key)


# ---- phases, databases, chooser rows ---------------------------------------------------------------------------------

def phase_ids(spec):
    """(action, phase) -> chooser id: every phase that declares databases gets the next id from 1, in spec order. The
    chooser rows and the action set both come from this, so they agree."""
    ids, k = {}, 0
    for a in spec["actions"]:
        for p in a.get("phases", []):
            if p.get("databases"):
                k += 1
                ids[(a["name"], p["name"])] = k
    return ids


def database_groups(spec, manifest, skeleton, only=None):
    """The phases' PoseSearch databases, in build_posesearch.py's group format: name (template with {stance} filled per
    clip), anims, ranges (from a feature to the clip's end), branch_in, reselection, the GASP schema and biases."""
    groups = {}
    for a in spec["actions"]:
        if only and a["name"] not in only:
            continue
        for p in a.get("phases", []):
            for d in p.get("databases", []):
                for clip in manifest:
                    if clip["skeleton"] != skeleton or not matches(clip, d["select"]):
                        continue
                    name = d["group"].format(stance=stance_key(clip))
                    ps = d.get("posesearch", {})
                    g = groups.setdefault(name, {"name": name, "anims": set(), "ranges": {}, "branch_in": set(), "ps": ps})
                    g["anims"].add(clip["path"])
                    for r in d.get("ranges", []):
                        t = (clip.get("features") or {}).get(r["from_feature"])
                        if t and matches(clip, r.get("select", {})):
                            t = max(0.0, round(t + r.get("offset", 0.0), 4))
                            g["ranges"][clip["path"]] = [t, clip["features"]["length"]]
                    if d.get("branch_in"):
                        g["branch_in"].add(clip["path"])
    out = []
    for name in sorted(groups):
        g = groups[name]
        ps = g["ps"]
        v = sorted(g["anims"])
        row = {"name": name, "anims": v, "disable_reselection": not ps.get("allow_reselection", False)}
        if g["ranges"]:
            row["ranges"] = {p: g["ranges"][p] for p in v if p in g["ranges"]}
        if g["branch_in"]:
            row["branch_in"] = sorted(g["branch_in"])
        if "continuing_pose_cost_bias" in ps:
            row["continuing_pose_cost_bias"] = ps["continuing_pose_cost_bias"]
        row["gasp"] = (ps.get("schema", "Default"), ps.get("continuing", -0.01), ps.get("base", 0.0), ps.get("looping", -0.005))
        row["normalize"] = bool(ps.get("normalize", False))
        out.append(row)
    return out


def chooser_rows(spec, db, columns, prefix):
    """The phases' chooser rows: ActionPhase in the phase's id, the cells the database entry sets ("chooser": {column:
    cell}), "any" / "*,*" elsewhere. db(name) gives the path of the database built as group `name` (its whole name:
    the group template with {stance} replaced by the chooser's prefix)."""
    names = [c["property"] for c in columns]
    ids = phase_ids(spec)
    rows = []
    for a in spec["actions"]:
        for p in a.get("phases", []):
            k = ids.get((a["name"], p["name"]))
            if not k:
                continue
            for d in p["databases"]:
                cells = ["*,*" if c["type"] == "float" else "any" for c in columns]
                cells[names.index("ActionPhase")] = f"{k - 0.5},{k + 0.5}"
                for col, v in (d.get("chooser") or {}).items():
                    cells[names.index(col)] = v
                rows.append({"database": db(d["group"].format(stance=prefix)), "cells": cells, "optional": True,
                             "action": a["name"], "phase": p["name"]})
    return rows


# ---- the runtime asset -----------------------------------------------------------------------------------------------

def condition(c):
    """actions.json condition -> the editor script's {field: value} for FAnimBuildActionCondition."""
    out = {}
    for k, v in c.items():
        if k in TRI_FIELDS:
            out[TRI_FIELDS[k]] = "YES" if v else "NO"
        else:
            out[NUM_FIELDS[k]] = float(v)
    return out


def runtime_specs(spec, montages):
    """The specs as UAnimBuildActionSet stores them (montages: action -> [(when, montage path)])."""
    ids = phase_ids(spec)
    out = []
    for a in spec["actions"]:
        mv = a.get("movement", {})
        trig = a.get("trigger", {})
        ex = a.get("exit", {})
        out.append({
            "name": a["name"],
            "input_action": trig.get("input") or "",
            "keys": trig.get("keys", []),
            "start_if": condition(a.get("start_if", {})),
            "auto_start": "when" in trig,
            "start_when": condition(trig.get("when", {})),
            "interrupts": a.get("interrupts", []),
            "movement": MOVEMENT[mv.get("owner", "locomotion")],
            "movement_params": {k: float(mv[k]) for k in MOVEMENT_PARAMS if k in mv},
            "entry_direction": ENTRY_DIRECTION[mv.get("entry_direction", "velocity")],
            "montages": [{"when": condition(w), "montage": m} for w, m in montages.get(a["name"], [])],
            "phases": [{"name": p["name"], "when": condition(p.get("when", {})), "chooser_id": ids.get((a["name"], p["name"]), 0),
                        "interrupt_on_enter": bool(p.get("interrupt_on_enter", False)),
                        "blend_rules": [{"when": condition(b.get("when", {})), "time": float(b["time"])} for b in p.get("blend", [])]}
                       for p in a.get("phases", [])],
            "allow_overlay": bool(a.get("layering", {}).get("overlay", True)),
            "exit_any": [condition(c) for c in ex.get("any", [])],
            "max_duration": float(ex.get("max_duration", -1.0)),
            "min_duration": float(ex.get("min_duration", 0.0)),
        })
    return out


def contact_curves(intake, skeleton, manifest):
    """Foot -> the pack's contact curve for it (contact_l / contact_r), for montage clips missing them."""
    prof = next(p for p in json.load(open(os.path.join(intake, "profiles.json"), encoding="utf-8"))["profiles"]
                if p["path"] == skeleton)
    curves = {c for x in manifest if x["skeleton"] == skeleton for c in x.get("curves", [])}
    out = {}
    for f in [f for fs in prof["foot_sets"] for f in fs["feet"]]:
        side = "l" if f.lower().endswith(("_l", "l")) else "r"
        name = next((c for c in sorted(curves) if "contact" in c.lower() and c.lower().endswith("_" + side)), None)
        if name:
            out[f] = name
    return out


def montage_plan(spec, manifest, skeleton, only=None):
    """action -> [(when, clip path)] for every montage variant whose rules find a clip; and the misses."""
    plan, missing = {}, []
    for a in spec["actions"]:
        if only and a["name"] not in only:
            continue
        for v in a.get("playback", {}).get("montages", []):
            cands = [c for c in manifest if c["skeleton"] == skeleton and matches(c, v["select"])]
            c = pick(cands, v.get("pick", "min length"))
            if c is None:
                missing.append(f"{a['name']}: no clip for {v['select']}")
                continue
            plan.setdefault(a["name"], []).append((v.get("when", {}), c["path"]))
    return plan, missing


def main():
    from mcp_client import Editor
    ap = argparse.ArgumentParser()
    ap.add_argument("intake")
    ap.add_argument("skeleton")
    ap.add_argument("--spec", required=True, help="actions.json (README: Action contract)")
    ap.add_argument("--folder", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--extra-intake", action="append", default=[], help="another intake whose clips the actions may use")
    ap.add_argument("--character", help="the character Blueprint to give the action set (default <folder>/BP_<name>)")
    ap.add_argument("--only", action="append", default=[], help="build these actions only (the asset still holds all)")
    ap.add_argument("--url", default="http://127.0.0.1:8000/mcp")
    a = ap.parse_args()
    if not a.folder.startswith("/Game/_AnimBuild/"):
        sys.exit("NOT DONE: builds go under /Game/_AnimBuild/ only")
    spec = load_spec(a.spec)
    man = load_manifest(a.intake, a.extra_intake)
    plan, missing = montage_plan(spec, man, a.skeleton, a.only or None)
    ed = Editor(a.url)
    montages, built = {}, []
    for act in spec["actions"]:
        pb = act.get("playback", {})
        if act["name"] not in plan:
            continue
        clips = sorted({p for _, p in plan[act["name"]]})
        params = {"folder": a.folder, "name": a.name, "clips": clips, "slot": pb.get("slot", "DefaultSlot"),
                  "blend_in": pb.get("blend_in", 0.25), "blend_out": pb.get("blend_out", 0.25),
                  "contact_curves": contact_curves(a.intake, a.skeleton, man) if pb.get("contact_curves") else {}}
        res = ed.run(f"PARAMS = {json.dumps(params)}\n" + open(os.path.join(HERE, "montage_editor.py"), encoding="utf-8").read(),
                     may_write=(a.folder,))
        by_clip = {m["clip"]: m for m in res["montages"]}
        montages[act["name"]] = [(w, by_clip[p]["montage"]) for w, p in plan[act["name"]]]
        built += [dict(by_clip[p], action=act["name"], when=w, blend_in=params["blend_in"], blend_out=params["blend_out"])
                  for w, p in plan[act["name"]]]
    rt = runtime_specs(spec, montages)
    character = a.character or f"{a.folder}/BP_{a.name}"
    res = ed.run(f"PARAMS = {json.dumps({'folder': a.folder, 'name': a.name, 'actions': rt, 'character': character})}\n"
                 + open(os.path.join(HERE, "action_set_editor.py"), encoding="utf-8").read(), may_write=(a.folder,))
    ids = phase_ids(spec)
    out = {"spec": os.path.abspath(a.spec), "intakes": [a.intake, *a.extra_intake], "asset": res["asset"], "character": res["character"],
           "phase_ids": {f"{k[0]}.{k[1]}": v for k, v in ids.items()}, "montages": built, "actions": rt, "missing": missing}
    path = os.path.join(a.intake, f"actions_{a.name}.json")
    json.dump(out, open(path, "w", encoding="utf-8"), indent=1)
    print(json.dumps({k: out[k] for k in ("asset", "character", "phase_ids", "missing")}, indent=1))
    for m in built:
        print(f"montage {m['action']}: {m['montage']} ({m['length']} s) when {m['when'] or 'always'}")
    print(f"resolved specs -> {path}")
    ok = res["asset"] and res["actions"] == len(rt)
    print("ACTIONS RESULT", "NOT DONE" if not ok else ("PARTLY DONE" if missing or not res["character"] else "DONE"))


if __name__ == "__main__":
    main()
