"""Generic judges for actions, parameterized by the action's spec (actions.json "verify.judges"). Each takes the PIE
recording (pie_editor.py: per frame t, pawn, speed, capsule_hh, dbs, anim, action, phase, run, bones) and returns
(ok, [observations]). pie_test.py --action-spec runs the ones a spec lists; a judge is named and parameterized there,
never written per action.

  phases            the phases occur in this order ("a|b": either), each at least min_s[name] long
  databases         in a phase, the chosen databases contain a token on >= share of its frames; clips likewise
  capsule_height    in a phase, the capsule's half height drops to <= max_scale of the standing one
  speed_decay       a phase begins at >= from_min cm/s and ends at <= to_max (a coasting move: slide)
  pelvis_drop       in a phase, the pelvis sits >= min_drop x pelvis height lower over the ground than standing
  back_to_locomotion  within `within` s of the last action frame the chooser offers locomotion again
  calls             per TryStartAction call (route "calls"): the montage it played (by name), and the capsule's travel
                    while the action ran (min_cm..max_cm, within 30 deg of dir in world axes; dir null: any)
  crouched_after    from `after` s past the running part's end to the end of the run, the character is crouched
  continuity        pie_test.judge_continuity over the run (pops, snaps, teleports)
"""
import statistics


def _runs(rec, key="phase"):
    """[(value, t0, t1, i0, i1)] of consecutive frames with the same non-empty value."""
    out, cur = [], None
    for i, r in enumerate(rec):
        v = r.get(key) or None
        if v in ("None", ""):
            v = None
        if cur and v == cur[0]:
            cur[2], cur[4] = r["t"], i
        else:
            if cur:
                out.append(tuple(cur))
            cur = [v, r["t"], r["t"], i, i] if v else None
    if cur:
        out.append(tuple(cur))
    return out


def _phase_frames(rec, phase):
    return [r for r in rec if (r.get("phase") or "") == phase]


def judge_phases(rec, sequence, min_s=None, **_):
    runs = _runs(rec)
    names = [n for n, *_ in runs]
    pos, seen = 0, []
    for want in sequence:
        alts = want.split("|")
        k = next((i for i in range(pos, len(runs)) if runs[i][0] in alts), None)
        if k is None:
            return False, [f"FAIL: phases: {want} never followed {seen[-1] if seen else 'the start'} (seen {names or 'no phase'})"]
        seen.append(runs[k][0])
        pos = k + 1
    short = [(n, t1 - t0) for n, t0, t1, *_ in runs if n in (min_s or {}) and t1 - t0 < min_s[n]]
    ok = not short
    return ok, [f"{'ok' if ok else 'FAIL'}: phases " + " > ".join(f"{n} {t0:.2f}-{t1:.2f}s" for n, t0, t1, *_ in runs)
                + (f"  FAIL: too short {short}" if short else "")]


def judge_databases(rec, phase, contains, share=0.9, clips=None, settle=0.2, **_):
    fr = _phase_frames(rec, phase)
    if not fr:
        return False, [f"FAIL: databases: no {phase} frames"]
    t0 = fr[0]["t"]
    db_share = sum(1 for r in fr if contains in (r.get("dbs") or "")) / len(fr)
    late = [r for r in fr if r["t"] >= t0 + settle] or fr
    clip_share = sum(1 for r in late if (clips or contains.strip("_")) in (r.get("anim") or "")) / len(late)
    played = sorted({r.get("anim") for r in late if r.get("anim")})
    ok = db_share >= share and clip_share >= share
    return ok, [f"{'ok' if ok else 'FAIL'}: databases in {phase}: '{contains}' offered {db_share:.0%}, its clips playing "
                f"{clip_share:.0%} after {settle} s (need {share:.0%}); clips {', '.join(played)}"]


def judge_capsule_height(rec, phase, max_scale, **_):
    hh = [r["capsule_hh"] for r in rec if "capsule_hh" in r]
    fr = [r["capsule_hh"] for r in _phase_frames(rec, phase) if "capsule_hh" in r]
    if not hh or not fr:
        return False, ["FAIL: capsule height: not recorded"]
    stand = max(hh)
    low = min(fr)
    ok = low <= max_scale * stand
    return ok, [f"{'ok' if ok else 'FAIL'}: capsule in {phase}: half height {low:.0f} of {stand:.0f} cm ({low / stand:.2f}, need <= {max_scale})"]


def judge_speed_decay(rec, phase, from_min, to_max, **_):
    fr = _phase_frames(rec, phase)
    if len(fr) < 2:
        return False, [f"FAIL: speed decay: no {phase} frames"]
    v0 = max(r["speed"] for r in fr[:5])
    v1 = fr[-1]["speed"]
    mono = sum(1 for a, b in zip(fr, fr[1:]) if b["speed"] > a["speed"] + 5) / (len(fr) - 1)
    ok = v0 >= from_min and v1 <= to_max and mono < 0.1
    return ok, [f"{'ok' if ok else 'FAIL'}: speed in {phase}: {v0:.0f} -> {v1:.0f} cm/s over {fr[-1]['t'] - fr[0]['t']:.2f} s "
                f"(need >= {from_min} -> <= {to_max}; speeding-up frames {mono:.0%})"]


def judge_pelvis_drop(rec, phase, min_drop, prof=None, **_):
    pel = prof["pelvis"]
    ph = prof.get("pelvis_height") or 90.0

    def over_ground(r):
        return r[pel][2] - (r["pawn"][2] - r["capsule_hh"])
    stand = [over_ground(r) for r in rec if pel in r and "capsule_hh" in r and not r.get("phase") and r["t"] < 1.4]
    fr = [over_ground(r) for r in _phase_frames(rec, phase) if pel in r and "capsule_hh" in r]
    if not stand or not fr:
        return False, ["FAIL: pelvis drop: not recorded"]
    s, m = statistics.median(stand), statistics.median(fr)
    drop = (s - m) / ph
    ok = drop >= min_drop
    return ok, [f"{'ok' if ok else 'FAIL'}: pelvis in {phase}: {m:.0f} cm over the ground vs {s:.0f} standing (drop {drop:.2f} x pelvis height, need >= {min_drop})"]


def judge_back_to_locomotion(rec, within, **_):
    act = [i for i, r in enumerate(rec) if r.get("phase") or r.get("run")]
    if not act:
        return False, ["FAIL: back to locomotion: the action never ran"]
    last = rec[act[-1]]["t"]
    back = next((r["t"] for r in rec[act[-1] + 1:] if not r.get("phase") and not r.get("run") and r.get("dbs")), None)
    ok = back is not None and back - last <= within
    return ok, [f"{'ok' if ok else 'FAIL'}: back to locomotion {('%.2f s after the action' % (back - last)) if back else 'NEVER'} "
                f"(need <= {within} s); then {next((r.get('dbs') for r in rec[act[-1] + 1:] if r.get('dbs')), '-')}"]


def judge_crouched_after(rec, after=0.7, **_):
    run_end = max((r["t"] for r in rec if r.get("run")), default=None)
    if run_end is None:
        return False, ["FAIL: crouched after: the action never ran"]
    tail = [r for r in rec if r["t"] >= run_end + after]
    share = sum(1 for r in tail if r.get("crouched")) / max(1, len(tail))
    crouch_db = sum(1 for r in tail if "Crouch_" in (r.get("dbs") or "")) / max(1, len(tail))
    ok = bool(tail) and share >= 0.99
    return ok, [f"{'ok' if ok else 'FAIL'}: crouched after the slide: {share:.0%} of the {len(tail)} frames from {run_end + after:.2f}s "
                f"(crouched databases offered {crouch_db:.0%})"]


def judge_calls(rec, action, expect, **_):
    import math
    obs, ok = [], True
    for e in expect:
        t = e["t"]
        run = [r for r in rec if r["t"] >= t - 0.05 and r["t"] <= t + 3.0]
        i0 = next((i for i, r in enumerate(run) if r.get("run") == action), None)
        if i0 is None:
            ok = False
            obs.append(f"FAIL: {action} at {t:.1f}s: did not run")
            continue
        i1 = next((i for i in range(i0, len(run)) if run[i].get("run") != action), len(run))
        a, b = run[i0], run[max(i0, i1 - 1)]
        # the capsule from the frame before the start to the frame after the end (the start frame has already moved)
        a0 = run[i0 - 1] if i0 else a
        b1 = run[i1] if i1 < len(run) else b
        dx, dy = b1["pawn"][0] - a0["pawn"][0], b1["pawn"][1] - a0["pawn"][1]
        dist = math.hypot(dx, dy)
        played = next((r.get("am") for r in run[i0:i0 + 30] if r.get("am")), None)
        good_m = played is not None and played.endswith(e["montage"]) or (played or "").split("_", 2)[-1] == e["montage"] \
            or (played or "").rsplit("_Ability_", 1)[-1] == e["montage"].replace("Ability_", "")
        good_d = e["min_cm"] <= dist <= e["max_cm"]
        ang = None
        if e.get("dir") and dist > 1:
            ex, ey = e["dir"]
            ang = math.degrees(math.acos(max(-1.0, min(1.0, (dx * ex + dy * ey) / (dist * math.hypot(ex, ey))))))
        good_a = ang is None or ang <= 30.0
        good = good_m and good_d and good_a
        ok = ok and good
        obs.append(f"{'ok' if good else 'FAIL'}: {action} at {t:.1f}s: montage {played or 'NONE'} (want {e['montage']}), ran "
                   f"{b['t'] - a['t']:.2f} s, capsule {dist:.0f} cm (want {e['min_cm']}-{e['max_cm']})"
                   + (f", {ang:.0f} deg off {e['dir']}" if ang is not None else ""))
    return ok, obs


JUDGES = {"phases": judge_phases, "databases": judge_databases, "capsule_height": judge_capsule_height,
          "speed_decay": judge_speed_decay, "pelvis_drop": judge_pelvis_drop, "back_to_locomotion": judge_back_to_locomotion,
          "crouched_after": judge_crouched_after, "calls": judge_calls}


def run(rec, prof, judges, continuity=None):
    """The spec's judges over a recording; continuity is pie_test.judge_continuity (passed in: no import cycle)."""
    res = []
    for j in judges:
        j = {"judge": j} if isinstance(j, str) else dict(j)
        name = j.pop("judge")
        if name == "continuity":
            res.append(continuity(rec, prof) if continuity else (False, ["FAIL: continuity judge not available"]))
        elif name in JUDGES:
            res.append(JUDGES[name](rec, prof=prof, **j))
        else:
            res.append((False, [f"FAIL: unknown judge {name!r} (known: {', '.join(sorted(JUDGES))}, continuity)"]))
    return res
