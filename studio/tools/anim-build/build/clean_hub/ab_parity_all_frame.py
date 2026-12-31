"""Paired >= 30 Hz All-Frame Telemetry Collector & A/B Parity Comparator (SPEC.md §7).

Supports two modes:
1. Standalone CLI comparison (`python ab_parity_all_frame.py --round-a ... --round-b ... --out ...`)
   and importable pure-Python evaluation/comparison API (`evaluate_character_telemetry`,
   `compare_human_ab`, `compare_dog_cross_arch`).
2. In-Editor PIE telemetry collection (`PARAMS["mode"] == "collect"`) run via `run_editor.py`
   against either an Original Reference project (Round A) or `AnimDistillCleanHub` (Round B).
"""
import argparse
import gc
import json
import math
import os
import re
import struct
import sys
import time
import traceback
import zlib
from pathlib import Path
from typing import Any

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.path.join((os.environ.get("DSH_UE_STUDIO_ROOT") or (os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..")) if "__file__" in globals() else ".")), "tools", "anim-build", "build", "clean_hub")
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import anim_parity_scenarios as scen_lib  # noqa: E402

RUNTIME_ERROR_PATTERNS = {
    "ensure_failed": re.compile(r"Ensure condition failed|EnsureFailed", re.I),
    "parms_size": re.compile(r"ParmsSize\s*==\s*sizeof\(FAnimNodeFunctionParams\)", re.I),
    "accessed_none": re.compile(r"Accessed None", re.I),
    "pie_error": re.compile(r"PIE:\s*Error:|LogBlueprint:\s*Error:", re.I),
    "script_error": re.compile(r"LogScript:\s*(?:Error|Warning):", re.I),
}


# ---------------------------------------------------------------------------
# Pure-Python Math & Geometry Helpers
# ---------------------------------------------------------------------------

def wrap_deg(a: float) -> float:
    return ((float(a) + 180.0) % 360.0) - 180.0


def angle_diff_deg(a: float, b: float) -> float:
    return abs(wrap_deg(float(a) - float(b)))


def unwrap_series(angles_deg: list[float]) -> list[float]:
    if not angles_deg:
        return []
    out = [float(angles_deg[0])]
    for a in angles_deg[1:]:
        out.append(out[-1] + wrap_deg(float(a) - out[-1]))
    return out


def vec3_dist(a: list[float], b: list[float]) -> float:
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)


def vec3_sub(a: list[float], b: list[float]) -> list[float]:
    return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]


def vec3_angle_deg(u: list[float], v: list[float]) -> float:
    mu = math.sqrt(u[0] ** 2 + u[1] ** 2 + u[2] ** 2)
    mv = math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2)
    if mu < 1e-6 or mv < 1e-6:
        return 0.0
    dot = max(-1.0, min(1.0, (u[0] * v[0] + u[1] * v[1] + u[2] * v[2]) / (mu * mv)))
    return math.degrees(math.acos(dot))


def quat_norm(q: list[float]) -> list[float]:
    m = math.sqrt(q[0] ** 2 + q[1] ** 2 + q[2] ** 2 + q[3] ** 2)
    return [q[0] / m, q[1] / m, q[2] / m, q[3] / m] if m > 1e-8 else [0.0, 0.0, 0.0, 1.0]


def quat_conj(q: list[float]) -> list[float]:
    return [-q[0], -q[1], -q[2], q[3]]


def quat_mul(a: list[float], b: list[float]) -> list[float]:
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return [
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
        aw * bw - ax * bx - ay * by - az * bz,
    ]


def quat_angle_deg(qa: list[float], qb: list[float]) -> float:
    a = quat_norm(qa)
    b = quat_norm(qb)
    dot = abs(a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3])
    dot = max(0.0, min(1.0, dot))
    return math.degrees(2.0 * math.acos(dot))


def quat_slerp(qa: list[float], qb: list[float], alpha: float) -> list[float]:
    a = quat_norm(qa)
    b = quat_norm(qb)
    dot = a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3]
    if dot < 0.0:
        b = [-x for x in b]
        dot = -dot
    if dot > 0.9995:
        return quat_norm([a[i] + alpha * (b[i] - a[i]) for i in range(4)])
    theta0 = math.acos(max(-1.0, min(1.0, dot)))
    theta = theta0 * alpha
    s0 = math.cos(theta) - dot * math.sin(theta) / math.sin(theta0)
    s1 = math.sin(theta) / math.sin(theta0)
    return quat_norm([s0 * a[i] + s1 * b[i] for i in range(4)])


def quat_conj(q: list[float]) -> list[float]:
    n = quat_norm(q)
    return [-n[0], -n[1], -n[2], n[3]]


def quat_mul(a: list[float], b: list[float]) -> list[float]:
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return quat_norm([
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
        aw * bw - ax * bx - ay * by - az * bz,
    ])


def quat_rot_vec(q: list[float], v: list[float]) -> list[float]:
    qx, qy, qz, qw = quat_norm(q)
    vx, vy, vz = v
    tx = 2.0 * (qy * vz - qz * vy)
    ty = 2.0 * (qz * vx - qx * vz)
    tz = 2.0 * (qx * vy - qy * vx)
    return [
        vx + qw * tx + (qy * tz - qz * ty),
        vy + qw * ty + (qz * tx - qx * tz),
        vz + qw * tz + (qx * ty - qy * tx),
    ]


def _hand_pelvis_rel_span_cm(frames: list[dict[str, Any]], hand_bone: str) -> float:
    """Compute 3D component-space displacement span of `hand_bone` relative to `pelvis`."""
    vecs = []
    for f in frames:
        bc = f.get("bones_comp") or {}
        if hand_bone in bc and "pelvis" in bc:
            hl = bc[hand_bone]["loc"]
            pl = bc["pelvis"]["loc"]
            vecs.append([hl[0] - pl[0], hl[1] - pl[1], hl[2] - pl[2]])
    if len(vecs) < 2:
        return 0.0
    xs = [v[0] for v in vecs]
    ys = [v[1] for v in vecs]
    zs = [v[2] for v in vecs]
    return round(math.sqrt((max(xs) - min(xs)) ** 2 + (max(ys) - min(ys)) ** 2 + (max(zs) - min(zs)) ** 2), 2)


def _max_bone_comp_step_cm(frames: list[dict[str, Any]], bone_names: list[str]) -> tuple[float, str]:
    """Compute max simulation-dt-normalized single-frame component-space bone step (per 18ms) across `bone_names`."""
    max_norm_step = 0.0
    worst = ""
    for a, b in zip(frames, frames[1:]):
        dt = float(b.get("t", 0.0)) - float(a.get("t", 0.0))
        if dt < 0.004 or dt > 0.05:
            continue
        ca = a.get("capsule") or {}
        cb = b.get("capsule") or {}
        la, lb = ca.get("loc"), cb.get("loc")
        spd_xy = 0.5 * (float(ca.get("spd2") or 0.0) + float(cb.get("spd2") or 0.0))
        dt_eff = dt
        if la and lb and spd_xy > 50.0:
            cap_d = math.hypot(float(lb[0]) - float(la[0]), float(lb[1]) - float(la[1]))
            dt_eff = min(0.05, max(dt, cap_d / spd_xy))
        ba = a.get("bones_comp") or {}
        bb = b.get("bones_comp") or {}
        for bn in bone_names:
            pa = ba.get(bn, {}).get("loc")
            pb = bb.get(bn, {}).get("loc")
            if pa and pb:
                st = vec3_dist(pa, pb)
                norm_st = st * (0.018 / dt_eff)
                if norm_st > max_norm_step:
                    max_norm_step = norm_st
                    worst = f"{bn}@{round(float(b.get('t', 0.0)), 3)}s raw={round(st, 2)}cm dt={round(dt, 4)}s dt_eff={round(dt_eff, 4)}s"
    return round(max_norm_step, 2), worst


def euler_deg_to_quat(pitch: float, yaw: float, roll: float) -> list[float]:
    p = math.radians(pitch) * 0.5
    y = math.radians(yaw) * 0.5
    r = math.radians(roll) * 0.5
    cp, sp = math.cos(p), math.sin(p)
    cy, sy = math.cos(y), math.sin(y)
    cr, sr = math.cos(r), math.sin(r)
    return quat_norm([
        cr * sp * cy + sr * cp * sy,
        cr * cp * sy - sr * sp * cy,
        sr * cp * cy - cr * sp * sy,
        cr * cp * cy + sr * sp * sy,
    ])


def rot_xy_deg(x: float, y: float, deg: float) -> tuple[float, float]:
    r = math.radians(deg)
    c, s = math.cos(r), math.sin(r)
    return (x * c - y * s, x * s + y * c)


def rot_angle_deg(rot_a: list[float], rot_b: list[float]) -> float:
    return quat_angle_deg(euler_deg_to_quat(*rot_a), euler_deg_to_quat(*rot_b))


def rmse(vals: list[float]) -> float:
    return round(math.sqrt(sum(v * v for v in vals) / len(vals)), 3) if vals else 0.0


def percentile(vals: list[float], pct: float) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    idx = min(len(s) - 1, max(0, int(round((len(s) - 1) * pct))))
    return round(s[idx], 3)


def capsule_aabb_penetration_cm(cap_loc: list[float], cap_r: float, cap_hh: float, aabb: dict[str, list[float]] | None) -> float:
    """Compute signed capsule-vs-AABB interior penetration depth in cm (0.0 if clear)."""
    if not aabb:
        return 0.0
    bmin = aabb["min"]
    bmax = aabb["max"]
    # Closest point on capsule segment [(x,y,z-h+r) .. (x,y,z+h-r)] to AABB in Z,
    # and capsule XY center clamped to AABB XY.
    seg_z0 = cap_loc[2] - max(0.0, cap_hh - cap_r)
    seg_z1 = cap_loc[2] + max(0.0, cap_hh - cap_r)
    # Closest Z between [seg_z0, seg_z1] and [bmin[2], bmax[2]]
    if seg_z1 < bmin[2]:
        dz = bmin[2] - seg_z1
    elif seg_z0 > bmax[2]:
        dz = seg_z0 - bmax[2]
    else:
        dz = 0.0
    cx = max(bmin[0], min(bmax[0], cap_loc[0]))
    cy = max(bmin[1], min(bmax[1], cap_loc[1]))
    dx = cap_loc[0] - cx
    dy = cap_loc[1] - cy
    dist = math.sqrt(dx * dx + dy * dy + dz * dz)
    if dist > 1e-4:
        return round(max(0.0, cap_r - dist), 3)
    # Capsule center axis is strictly inside AABB; measure minimum face exit distance
    inner_xy = min(cap_loc[0] - bmin[0], bmax[0] - cap_loc[0], cap_loc[1] - bmin[1], bmax[1] - cap_loc[1])
    inner_z = min(seg_z1 - bmin[2], bmax[2] - seg_z0)
    return round(max(0.0, min(inner_xy, inner_z) + cap_r), 3)


def point_aabb_penetration_cm(p: list[float], aabb: dict[str, list[float]] | None) -> float:
    """Return interior penetration depth (cm) of a 3D point inside an AABB (0.0 if outside/surface)."""
    if not aabb or not p or len(p) < 3:
        return 0.0
    bmin, bmax = aabb["min"], aabb["max"]
    if not (bmin[0] < p[0] < bmax[0] and bmin[1] < p[1] < bmax[1] and bmin[2] < p[2] < bmax[2]):
        return 0.0
    return round(
        min(
            p[0] - bmin[0], bmax[0] - p[0],
            p[1] - bmin[1], bmax[1] - p[1],
            p[2] - bmin[2], bmax[2] - p[2],
        ),
        3,
    )


def scan_log_errors(log_text: str) -> dict[str, Any]:
    counts = {k: 0 for k in RUNTIME_ERROR_PATTERNS}
    samples: dict[str, list[str]] = {k: [] for k in RUNTIME_ERROR_PATTERNS}
    for line in (log_text or "").splitlines():
        for k, pat in RUNTIME_ERROR_PATTERNS.items():
            if pat.search(line):
                counts[k] += 1
                if len(samples[k]) < 15:
                    samples[k].append(line.strip())
    total = sum(counts.values())
    return {"total_errors": total, "counts": counts, "samples": samples}


# ---------------------------------------------------------------------------
# Frame Resampling & Per-Frame Round A vs Round B Equations (SPEC.md §7.2)
# ---------------------------------------------------------------------------

def _lerp_vec(a: list[float], b: list[float], alpha: float) -> list[float]:
    return [a[i] + alpha * (b[i] - a[i]) for i in range(len(a))]


def _lerp_rot(ra: list[float], rb: list[float], alpha: float) -> list[float]:
    return [wrap_deg(ra[i] + alpha * wrap_deg(rb[i] - ra[i])) for i in range(3)]


def resample_frames(frames: list[dict[str, Any]], dt: float = 0.033, t_max: float | None = None) -> list[dict[str, Any]]:
    if not frames:
        return []
    t0 = frames[0]["t"]
    t_end = t_max if t_max is not None else frames[-1]["t"]
    out: list[dict[str, Any]] = []
    idx = 0
    k = 0
    while True:
        tk = round(t0 + k * dt, 4)
        if tk > t_end + 1e-6:
            break
        while idx + 1 < len(frames) and frames[idx + 1]["t"] < tk:
            idx += 1
        fa = frames[idx]
        fb = frames[min(idx + 1, len(frames) - 1)]
        span = fb["t"] - fa["t"]
        alpha = max(0.0, min(1.0, (tk - fa["t"]) / span)) if span > 1e-6 else 0.0
        src_near = fa if alpha < 0.5 else fb

        ca, cb = fa["capsule"], fb["capsule"]
        cama, camb = fa["camera"], fb["camera"]

        b_comp: dict[str, dict[str, list[float]]] = {}
        for bn, va in fa.get("bones_comp", {}).items():
            vb = fb.get("bones_comp", {}).get(bn, va)
            b_comp[bn] = {
                "loc": _lerp_vec(va["loc"], vb["loc"], alpha),
                "rot_quat": quat_slerp(va["rot_quat"], vb["rot_quat"], alpha),
            }
        b_world: dict[str, list[float]] = {}
        for bn, wa in fa.get("bones_world", {}).items():
            wb = fb.get("bones_world", {}).get(bn, wa)
            b_world[bn] = _lerp_vec(wa, wb, alpha)

        boom_a = cama.get("boom_len")
        boom_b = camb.get("boom_len")
        boom_interp = (
            round(float(boom_a) + alpha * (float(boom_b) - float(boom_a)), 3)
            if (boom_a is not None and boom_b is not None)
            else None
        )

        out.append({
            "t": tk,
            "capsule": {
                "loc": _lerp_vec(ca["loc"], cb["loc"], alpha),
                "rot": _lerp_rot(ca["rot"], cb["rot"], alpha),
                "vel": _lerp_vec(ca["vel"], cb["vel"], alpha),
                "spd2": ca["spd2"] + alpha * (cb["spd2"] - ca["spd2"]),
                "spd3": ca["spd3"] + alpha * (cb["spd3"] - ca["spd3"]),
                "cap_hh": ca["cap_hh"] + alpha * (cb["cap_hh"] - ca["cap_hh"]),
                "cap_r": ca["cap_r"] + alpha * (cb["cap_r"] - ca["cap_r"]),
                "movement_mode": src_near["capsule"]["movement_mode"],
                "bIsCrouched": src_near["capsule"]["bIsCrouched"],
                "bIsFalling": src_near["capsule"]["bIsFalling"],
                "bIsSwimming": src_near["capsule"].get("bIsSwimming", False),
            },
            "camera": {
                "control_rot": _lerp_rot(cama["control_rot"], camb["control_rot"], alpha),
                "active_cam_loc": _lerp_vec(cama["active_cam_loc"], camb["active_cam_loc"], alpha),
                "active_cam_rot": _lerp_rot(cama["active_cam_rot"], camb["active_cam_rot"], alpha),
                "fov": cama["fov"] + alpha * (camb["fov"] - cama["fov"]),
                "boom_len": boom_interp,
            },
            "anim_state": dict(src_near.get("anim_state", {})),
            "bones_comp": b_comp,
            "bones_world": b_world,
            "collision_audit": dict(src_near.get("collision_audit", {})),
        })
        k += 1
    return out


def _measure_skate_group(
    frames: list[dict[str, Any]],
    bones: list[str],
    band: float,
    vz_lim: float,
    require_above_floor: bool = False,
) -> dict[str, Any]:
    speeds: list[float] = []
    min_rel_p5 = 999.0
    for bn in bones:
        zs = sorted(f["bones_world"][bn][2] for f in frames if bn in f.get("bones_world", {}))
        rels = sorted(
            f["bones_world"][bn][2] - (f["capsule"]["loc"][2] - f["capsule"]["cap_hh"])
            for f in frames
            if bn in f.get("bones_world", {})
        )
        if len(zs) < 4:
            continue
        zmin = zs[max(0, len(zs) // 20)]
        rel_p5 = rels[max(0, len(rels) // 20)]
        min_rel_p5 = min(min_rel_p5, rel_p5)
        if require_above_floor and rel_p5 < -0.5:
            continue
        for a, b in zip(frames, frames[1:]):
            dt = b["t"] - a["t"]
            if not (0.004 <= dt <= 0.05) or b["capsule"]["spd2"] < 25.0 or b["capsule"]["bIsFalling"]:
                continue
            wa = a.get("bones_world", {}).get(bn)
            wb = b.get("bones_world", {}).get(bn)
            if not wa or not wb:
                continue
            vz = abs(wb[2] - wa[2]) / dt
            if wa[2] <= zmin + band and wb[2] <= zmin + band and vz <= vz_lim:
                speeds.append(math.hypot(wb[0] - wa[0], wb[1] - wa[1]) / dt)
    if not speeds:
        return {"median_cm_s": 0.0, "p90_cm_s": 0.0, "samples": 0, "min_rel_p5": min_rel_p5}
    speeds.sort()
    return {
        "median_cm_s": round(speeds[len(speeds) // 2], 3),
        "p90_cm_s": round(speeds[int(0.9 * (len(speeds) - 1))], 3),
        "samples": len(speeds),
        "min_rel_p5": round(min_rel_p5, 2),
    }


def compute_stance_skate(frames: list[dict[str, Any]], foot_bones: list[str], band_cm: float = 1.0) -> dict[str, Any]:
    """Compute stance foot-skate speed (cm/s) when foot/toe is planted near floor Z while moving."""
    if len(frames) < 4:
        return {"median_cm_s": 0.0, "p90_cm_s": 0.0, "samples": 0}
    is_human = (foot_bones == ["foot_l", "foot_r"])
    use_band = 1.0 if is_human else min(band_cm, 1.5)
    vz_lim = 5.0 if is_human else 6.0
    foot_res = _measure_skate_group(frames, foot_bones, use_band, vz_lim, require_above_floor=False)
    if is_human and all(b in frames[0].get("bones_world", {}) for b in ("ball_l", "ball_r")):
        ball_res = _measure_skate_group(frames, ["ball_l", "ball_r"], 1.0, 5.0, require_above_floor=True)
        if ball_res["samples"] >= 8 and (foot_res["samples"] < 4 or ball_res["median_cm_s"] < foot_res["median_cm_s"]):
            return {"median_cm_s": ball_res["median_cm_s"], "p90_cm_s": ball_res["p90_cm_s"], "samples": ball_res["samples"]}
    return {"median_cm_s": foot_res["median_cm_s"], "p90_cm_s": foot_res["p90_cm_s"], "samples": foot_res["samples"]}


def _anim_family(anim_state: dict[str, Any], *, normalize_loco: bool = False) -> str:
    if anim_state.get("bDoingTraversal") or anim_state.get("bIsMantling"):
        return "TRAVERSAL"
    if anim_state.get("bIsSliding"):
        return "SLIDE"
    if anim_state.get("bIsRolling"):
        return "ROLL"
    if anim_state.get("bIsGettingUp"):
        return "GETUP"
    if anim_state.get("bIsRagdoll"):
        return "RAGDOLL"
    m = str(anim_state.get("active_montage") or "")
    is_dyn_slot = bool(m and re.match(r"^AnimMontage_\d+$", m))
    if m and not is_dyn_slot:
        if "Mantle" in m or "Climb" in m or "Vault" in m or "Hurdle" in m or "Traversal" in m:
            return "TRAVERSAL"
        if "Roll" in m:
            return "ROLL"
        if "GetUp" in m:
            return "GETUP"
        if "Slide" in m:
            return "SLIDE"
        return f"MONTAGE:{m}"
    db = str(anim_state.get("active_db") or "")
    if db:
        if "slide" in db.lower():
            return "SLIDE"
        for tok in ("Idle", "Walk", "Run", "Sprint", "Crouch", "TurnInPlace", "Jump", "Fall", "Land", "Pivot", "Start", "Stop"):
            if tok.lower() in db.lower():
                tu = tok.upper()
                if normalize_loco and tu in ("IDLE", "WALK", "RUN", "SPRINT"):
                    return f"LOCO:{tu}"
                return f"DB:{tu}"
        return f"DB:{db}"
    seq = str(anim_state.get("active_seq") or "")
    if seq:
        if "slide" in seq.lower():
            return "SLIDE"
        return f"SEQ:{seq}"
    sem = str(anim_state.get("semantic_state") or "")
    if sem:
        if normalize_loco and not db and not seq and sem in ("ALS:IDLE", "ALS:WALK", "ALS:RUN", "ALS:SPRINT"):
            return f"LOCO:{sem.split(':', 1)[1]}"
        return sem
    if m:
        return f"MONTAGE:{m}"
    return "NONE"


def compute_paired_frame_metrics(
    frames_a: list[dict[str, Any]],
    frames_b: list[dict[str, Any]],
    *,
    key_bones: list[str],
    dt: float = 0.033,
    normalize_mover_loco: bool = False,
) -> dict[str, Any]:
    """Compute exact per-frame equations from SPEC.md §7.2 between Round A and Round B."""
    if not frames_a or not frames_b:
        return {"n_frames": 0, "error": "missing_frames"}
    t_end = min(frames_a[-1]["t"], frames_b[-1]["t"])
    ga = resample_frames(frames_a, dt=dt, t_max=t_end)
    gb = resample_frames(frames_b, dt=dt, t_max=t_end)
    n = min(len(ga), len(gb))
    ga, gb = ga[:n], gb[:n]
    if n == 0:
        return {"n_frames": 0, "error": "zero_aligned_frames"}

    a0_cap = ga[0]["capsule"]["loc"]
    b0_cap = gb[0]["capsule"]["loc"]
    a0_yaw = ga[0]["capsule"]["rot"][1]
    b0_yaw = gb[0]["capsule"]["rot"][1]
    a0_ctrl_yaw = ga[0]["camera"]["control_rot"][1]
    b0_ctrl_yaw = gb[0]["camera"]["control_rot"][1]
    a0_cam_yaw = ga[0]["camera"]["active_cam_rot"][1]
    b0_cam_yaw = gb[0]["camera"]["active_cam_rot"][1]
    a0_world = ga[0].get("bones_world", {})
    b0_world = gb[0].get("bones_world", {})

    e_cap_xy: list[float] = []
    e_cap_z: list[float] = []
    e_ctrl_pitch: list[float] = []
    e_ctrl_yaw: list[float] = []
    e_cam_rot: list[float] = []
    e_heading: list[float] = []

    all_bones = sorted(set(ga[0].get("bones_comp", {}).keys()) & set(gb[0].get("bones_comp", {}).keys()))
    e_pos_comp_by_bone: dict[str, list[float]] = {b: [] for b in all_bones}
    e_pos_world_by_bone: dict[str, list[float]] = {b: [] for b in all_bones}
    e_rot_comp_by_bone: dict[str, list[float]] = {b: [] for b in all_bones}

    fam_a = [_anim_family(f["anim_state"], normalize_loco=normalize_mover_loco) for f in ga]
    fam_b = [_anim_family(f["anim_state"], normalize_loco=normalize_mover_loco) for f in gb]

    for k in range(n):
        ca, cb = ga[k]["capsule"], gb[k]["capsule"]
        dax, day = rot_xy_deg(ca["loc"][0] - a0_cap[0], ca["loc"][1] - a0_cap[1], -a0_yaw)
        dbx, dby = rot_xy_deg(cb["loc"][0] - b0_cap[0], cb["loc"][1] - b0_cap[1], -b0_yaw)
        e_cap_xy.append(math.hypot(dbx - dax, dby - day))
        e_cap_z.append(abs((cb["loc"][2] - b0_cap[2]) - (ca["loc"][2] - a0_cap[2])))

        cama, camb = ga[k]["camera"], gb[k]["camera"]
        e_ctrl_pitch.append(angle_diff_deg(camb["control_rot"][0], cama["control_rot"][0]))
        e_ctrl_yaw.append(angle_diff_deg(wrap_deg(camb["control_rot"][1] - b0_ctrl_yaw), wrap_deg(cama["control_rot"][1] - a0_ctrl_yaw)))
        ra_rel = [cama["active_cam_rot"][0], wrap_deg(cama["active_cam_rot"][1] - a0_cam_yaw), cama["active_cam_rot"][2]]
        rb_rel = [camb["active_cam_rot"][0], wrap_deg(camb["active_cam_rot"][1] - b0_cam_yaw), camb["active_cam_rot"][2]]
        e_cam_rot.append(rot_angle_deg(rb_rel, ra_rel))
        if ca["spd2"] >= 40.0 and cb["spd2"] >= 40.0:
            hdg_a = wrap_deg(math.degrees(math.atan2(ca["vel"][1], ca["vel"][0])) - a0_yaw)
            hdg_b = wrap_deg(math.degrees(math.atan2(cb["vel"][1], cb["vel"][0])) - b0_yaw)
            e_heading.append(angle_diff_deg(hdg_b, hdg_a))

        bca, bcb = ga[k]["bones_comp"], gb[k]["bones_comp"]
        bwa, bwb = ga[k]["bones_world"], gb[k]["bones_world"]
        for b in all_bones:
            if b in bca and b in bcb:
                e_pos_comp_by_bone[b].append(vec3_dist(bcb[b]["loc"], bca[b]["loc"]))
                e_rot_comp_by_bone[b].append(quat_angle_deg(bcb[b]["rot_quat"], bca[b]["rot_quat"]))
            if b in bwa and b in bwb and b in a0_world and b in b0_world:
                pa = vec3_sub(bwa[b], a0_world[b])
                pb = vec3_sub(bwb[b], b0_world[b])
                pax, pay = rot_xy_deg(pa[0], pa[1], -a0_yaw)
                pbx, pby = rot_xy_deg(pb[0], pb[1], -b0_yaw)
                e_pos_world_by_bone[b].append(vec3_dist([pbx, pby, pb[2]], [pax, pay, pa[2]]))

    # Anim family mismatch outside +/- 2 frame (66 ms) transition edge window
    mismatches = 0
    comparable = 0
    for k in range(n):
        if fam_a[k] == "NONE" and fam_b[k] == "NONE":
            continue
        comparable += 1
        lo, hi = max(0, k - 2), min(n - 1, k + 2)
        if not any(fam_b[j] == fam_a[k] for j in range(lo, hi + 1)):
            mismatches += 1
    anim_mismatch_rate = round(mismatches / comparable, 3) if comparable else 0.0

    key_pos_comp = [v for b in key_bones for v in e_pos_comp_by_bone.get(b, [])]
    key_pos_world = [v for b in key_bones for v in e_pos_world_by_bone.get(b, [])]
    key_rot_comp = [v for b in key_bones for v in e_rot_comp_by_bone.get(b, [])]
    all_pos_comp = [v for vals in e_pos_comp_by_bone.values() for v in vals]
    all_rot_comp = [v for vals in e_rot_comp_by_bone.values() for v in vals]

    return {
        "n_frames": n,
        "dt": dt,
        "e_cap_xy_rmse_cm": rmse(e_cap_xy),
        "e_cap_z_rmse_cm": rmse(e_cap_z),
        "e_cap_z_max_cm": round(max(e_cap_z), 3) if e_cap_z else 0.0,
        "e_ctrl_pitch_rmse_deg": rmse(e_ctrl_pitch),
        "e_ctrl_yaw_rmse_deg": rmse(e_ctrl_yaw),
        "e_cam_rot_rmse_deg": rmse(e_cam_rot),
        "heading_rmse_deg": rmse(e_heading),
        "key_bones_pos_comp_rmse_cm": rmse(key_pos_comp),
        "key_bones_pos_comp_p99_cm": percentile(key_pos_comp, 0.99),
        "key_bones_pos_world_rmse_cm": rmse(key_pos_world),
        "key_bones_rot_comp_rmse_deg": rmse(key_rot_comp),
        "all_bones_pos_comp_rmse_cm": rmse(all_pos_comp),
        "all_bones_pos_comp_p99_cm": percentile(all_pos_comp, 0.99),
        "all_bones_rot_comp_rmse_deg": rmse(all_rot_comp),
        "anim_state_mismatch_rate": anim_mismatch_rate,
        "per_bone_rmse": {
            b: {
                "pos_comp_cm": rmse(e_pos_comp_by_bone[b]),
                "pos_world_cm": rmse(e_pos_world_by_bone[b]),
                "rot_comp_deg": rmse(e_rot_comp_by_bone[b]),
            }
            for b in all_bones
        },
    }


# ---------------------------------------------------------------------------
# Single-Character Scenario Evaluation (SPEC.md §§7.2 & 7.3)
# ---------------------------------------------------------------------------

def _leg_seg_angle_deg(f: dict[str, Any], space_key: str, a_bone: str, b_bone: str) -> float | None:
    src = f.get(space_key, {})
    if a_bone not in src or b_bone not in src:
        return None
    pa = src[a_bone]["loc"] if space_key == "bones_comp" else src[a_bone]
    pb = src[b_bone]["loc"] if space_key == "bones_comp" else src[b_bone]
    v = vec3_sub(pb, pa)
    horiz = math.hypot(v[0], v[1])
    return math.degrees(math.atan2(horiz, max(1e-4, -v[2])))


def _extract_climb_metrics(frames: list[dict[str, Any]], obs: dict[str, Any]) -> dict[str, Any]:
    """Measure active traversal montage span, vertical climb duration, and climb rate (cm/s) for S09a/S09b."""
    if not frames:
        return {"montages": [], "dur_montage": 0.0, "dur_z": 0.0, "climb_rate_cm_s": 0.0, "height": 0.0}
    m_times = [float(f.get("t", 0.0)) for f in frames if (f.get("anim_state") or {}).get("active_montage")]
    ms = sorted({str((f.get("anim_state") or {}).get("active_montage") or "") for f in frames} - {""})
    dur_m = round(max(m_times) - min(m_times), 3) if len(m_times) >= 2 else 0.0
    z0 = float(frames[0]["capsule"]["loc"][2])
    top_z = float(obs.get("top_z", 200.0) or 200.0)
    cap_hh = float(frames[-1]["capsule"]["cap_hh"])
    z_top = top_z + cap_hh
    climb_ts = [float(f.get("t", 0.0)) for f in frames if (z0 + 10.0) <= float(f["capsule"]["loc"][2]) <= (z_top - 8.0)]
    dur_z = round(max(climb_ts) - min(climb_ts), 3) if len(climb_ts) >= 2 else 0.0
    h = float(obs.get("height", max(0.0, top_z - float(obs.get("bot_z", 0.0) or 0.0))) or 0.0)
    rate = round(h / dur_z, 2) if dur_z > 0.05 and h > 0.0 else 0.0
    return {"montages": ms, "dur_montage": dur_m, "dur_z": dur_z, "climb_rate_cm_s": rate, "height": round(h, 2)}


def _measure_als_foot_progression(frames: list[dict[str, Any]], meta: dict[str, Any]) -> dict[str, Any]:
    """P0-2 helper: verify zero TurnIP while moving and forward foot progression matching pelvis."""
    moving_turnip = 0
    lags: list[float] = []
    for f in frames:
        ast = f.get("anim_state") or {}
        m_low = str(ast.get("active_montage") or "").lower()
        sem = str(ast.get("semantic_state") or "")
        if f["capsule"]["spd2"] > 15.0 and ("turnip" in m_low or sem == "ALS:TURN_IP"):
            moving_turnip += 1
        bw = f.get("bones_world") or {}
        if "pelvis" in bw and "foot_l" in bw and "foot_r" in bw:
            mid = [0.5 * (bw["foot_l"][0] + bw["foot_r"][0]), 0.5 * (bw["foot_l"][1] + bw["foot_r"][1])]
            lags.append(math.hypot(bw["pelvis"][0] - mid[0], bw["pelvis"][1] - mid[1]))
    wins = list(meta.get("walk_windows") or []) + list(meta.get("run_windows") or [])
    if not wins and meta.get("walk_b_win"):
        wins = [{"label": "walk_b", "t_move_start": meta["walk_b_win"][0], "t_move_end": meta["walk_b_win"][1]}]
    if not wins and meta.get("sprint_fwd_win"):
        wins = [
            {"label": "fwd", "t_move_start": meta["sprint_fwd_win"][0], "t_move_end": meta["sprint_fwd_win"][1]},
            {"label": "piv", "t_move_start": meta["pivot_win"][0], "t_move_end": meta["pivot_win"][1]},
        ]
    worst_ratio = 1.0
    worst_label = "OK"
    for w in wins:
        wf = [f for f in frames if float(w["t_move_start"]) <= float(f.get("t", 0.0)) <= float(w["t_move_end"])]
        if len(wf) < 2:
            continue
        bw0, bw1 = wf[0].get("bones_world") or {}, wf[-1].get("bones_world") or {}
        if "pelvis" not in bw0 or "pelvis" not in bw1:
            continue
        dp = [bw1["pelvis"][0] - bw0["pelvis"][0], bw1["pelvis"][1] - bw0["pelvis"][1]]
        pnorm = math.hypot(dp[0], dp[1])
        if pnorm < 25.0:
            continue
        ux, uy = dp[0] / pnorm, dp[1] / pnorm
        for fbn in ("foot_l", "foot_r"):
            if fbn not in bw0 or fbn not in bw1:
                continue
            df = [bw1[fbn][0] - bw0[fbn][0], bw1[fbn][1] - bw0[fbn][1]]
            r = (df[0] * ux + df[1] * uy) / pnorm
            if r < worst_ratio:
                worst_ratio = r
                worst_label = f"{w['label']}:{fbn}({round(df[0] * ux + df[1] * uy, 1)}/{round(pnorm, 1)})"
    return {
        "moving_turnip": moving_turnip,
        "max_lag_cm": round(max(lags), 2) if lags else 0.0,
        "worst_foot_adv_ratio": round(worst_ratio, 3),
        "worst_label": worst_label,
    }


def _compute_p0_traversal_and_camera_metrics(
    fa: list[dict[str, Any]],
    fb: list[dict[str, Any]],
    obs_a: dict[str, Any],
    obs_b: dict[str, Any],
    dt: float = 0.033,
) -> dict[str, Any]:
    """Compute SPEC.md §7.0 P0-1..P0-4 traversal speed/duration/Z-lift and camera/root stability metrics."""
    if not fa or not fb:
        return {
            "dur_a": 0.0, "dur_a_cmp": 0.0, "dur_b": 0.0, "dur_rel_diff": 9.9, "rate_rel_diff": 9.9,
            "max_spd3_a": 0.0, "max_spd3_b": 0.0, "max_pel_z_diff_cm": 999.0,
            "max_cam_dz_step_diff_cm": 999.0, "max_boom_step_diff_cm": 999.0, "cam_z_rmse_cm": 999.0,
            "max_cam_rot_step_diff_deg": 999.0, "max_cam_jerk_diff_deg": 999.0,
            "max_root_pop_a_cm": 0.0, "max_root_pop_b_cm": 0.0, "max_root_pop_diff_cm": 999.0,
        }
    t_end = min(float(fa[-1]["t"]), float(fb[-1]["t"]))
    ga = resample_frames(fa, dt=dt, t_max=t_end)
    gb = resample_frames(fb, dt=dt, t_max=t_end)
    n = min(len(ga), len(gb))
    ga, gb = ga[:n], gb[:n]

    cma = _extract_climb_metrics(fa, obs_a)
    cmb = _extract_climb_metrics(fb, obs_b)
    ha = float(cma.get("height") or 0.0)
    hb = float(cmb.get("height") or 0.0)
    dur_a = float(cma["dur_montage"])
    dur_b = float(cmb["dur_montage"])
    dur_a_cmp = round(dur_a * (hb / ha), 3) if (ha > 10.0 and hb > 10.0 and abs(ha - hb) > 10.0) else dur_a
    dur_rel = round(abs(dur_b - dur_a_cmp) / max(dur_a_cmp, 1e-3), 3) if (dur_a_cmp > 0.05 and dur_b > 0.05) else 9.9

    rates_a = [float((f.get("anim_state") or {}).get("montage_play_rate") or 0.0) for f in fa if float((f.get("anim_state") or {}).get("montage_play_rate") or 0.0) > 0.0]
    rates_b = [float((f.get("anim_state") or {}).get("montage_play_rate") or 0.0) for f in fb if float((f.get("anim_state") or {}).get("montage_play_rate") or 0.0) > 0.0]
    if rates_a and rates_b:
        ra_med = sorted(rates_a)[len(rates_a) // 2]
        rb_med = sorted(rates_b)[len(rates_b) // 2]
        rate_rel = round(abs(rb_med - ra_med) / max(ra_med, 1e-3), 3)
    else:
        rate_rel = 0.0

    max_spd3_a = round(max(float(f["capsule"]["spd3"]) for f in fa), 2)
    max_spd3_b = round(max(float(f["capsule"]["spd3"]) for f in fb), 2)

    pel_diffs: list[float] = []
    if n > 0 and "pelvis" in ga[0].get("bones_world", {}) and "pelvis" in gb[0].get("bones_world", {}):
        pa0 = float(ga[0]["bones_world"]["pelvis"][2])
        pb0 = float(gb[0]["bones_world"]["pelvis"][2])
        for k in range(n):
            if "pelvis" in ga[k].get("bones_world", {}) and "pelvis" in gb[k].get("bones_world", {}):
                pel_diffs.append(abs((float(gb[k]["bones_world"]["pelvis"][2]) - pb0) - (float(ga[k]["bones_world"]["pelvis"][2]) - pa0)))
    max_pel_z_diff = round(max(pel_diffs), 2) if pel_diffs else 0.0

    dcz_diffs: list[float] = []
    cam_z_errs: list[float] = []
    boom_diffs: list[float] = []
    rot_steps_a: list[list[float]] = []
    rot_steps_b: list[list[float]] = []
    rot_step_diffs: list[float] = []
    rpop_a: list[float] = []
    rpop_b: list[float] = []
    rpop_diffs: list[float] = []
    if n > 0:
        cz0_a = float(ga[0]["camera"]["active_cam_loc"][2])
        cz0_b = float(gb[0]["camera"]["active_cam_loc"][2])
        for k in range(n):
            cam_z_errs.append(abs((float(gb[k]["camera"]["active_cam_loc"][2]) - cz0_b) - (float(ga[k]["camera"]["active_cam_loc"][2]) - cz0_a)))
            if k >= 1:
                dza = float(ga[k]["camera"]["active_cam_loc"][2]) - float(ga[k - 1]["camera"]["active_cam_loc"][2])
                dzb = float(gb[k]["camera"]["active_cam_loc"][2]) - float(gb[k - 1]["camera"]["active_cam_loc"][2])
                dcz_diffs.append(abs(dzb - dza))
                ba0, ba1 = ga[k - 1]["camera"].get("boom_len"), ga[k]["camera"].get("boom_len")
                bb0, bb1 = gb[k - 1]["camera"].get("boom_len"), gb[k]["camera"].get("boom_len")
                if ba0 is not None and ba1 is not None and bb0 is not None and bb1 is not None:
                    boom_diffs.append(abs((float(bb1) - float(bb0)) - (float(ba1) - float(ba0))))
                ra0, ra1 = ga[k - 1]["camera"]["active_cam_rot"], ga[k]["camera"]["active_cam_rot"]
                rb0, rb1 = gb[k - 1]["camera"]["active_cam_rot"], gb[k]["camera"]["active_cam_rot"]
                sa = [wrap_deg(ra1[i] - ra0[i]) for i in range(3)]
                sb = [wrap_deg(rb1[i] - rb0[i]) for i in range(3)]
                rot_steps_a.append(sa)
                rot_steps_b.append(sb)
                rot_step_diffs.append(max(abs(sb[i] - sa[i]) for i in range(3)))
                r_a0 = (ga[k - 1].get("bones_comp") or {}).get("root", {}).get("loc")
                r_a1 = (ga[k].get("bones_comp") or {}).get("root", {}).get("loc")
                r_b0 = (gb[k - 1].get("bones_comp") or {}).get("root", {}).get("loc")
                r_b1 = (gb[k].get("bones_comp") or {}).get("root", {}).get("loc")
                if r_a0 and r_a1 and r_b0 and r_b1:
                    da_r = vec3_dist(r_a1, r_a0)
                    db_r = vec3_dist(r_b1, r_b0)
                    rpop_a.append(da_r)
                    rpop_b.append(db_r)
                    rpop_diffs.append(abs(db_r - da_r))

    jerk_diffs = [
        max(abs((rot_steps_b[k][i] - rot_steps_b[k - 1][i]) - (rot_steps_a[k][i] - rot_steps_a[k - 1][i])) for i in range(3))
        for k in range(1, min(len(rot_steps_a), len(rot_steps_b)))
    ]
    return {
        "dur_a": round(dur_a, 3),
        "dur_a_cmp": round(dur_a_cmp, 3),
        "dur_b": round(dur_b, 3),
        "dur_rel_diff": dur_rel,
        "rate_rel_diff": rate_rel,
        "max_spd3_a": max_spd3_a,
        "max_spd3_b": max_spd3_b,
        "max_pel_z_diff_cm": max_pel_z_diff,
        "max_cam_dz_step_diff_cm": round(max(dcz_diffs), 2) if dcz_diffs else 0.0,
        "max_boom_step_diff_cm": round(max(boom_diffs), 2) if boom_diffs else 0.0,
        "cam_z_rmse_cm": rmse(cam_z_errs),
        "max_cam_rot_step_diff_deg": round(max(rot_step_diffs), 2) if rot_step_diffs else 0.0,
        "max_cam_jerk_diff_deg": round(max(jerk_diffs), 2) if jerk_diffs else 0.0,
        "max_root_pop_a_cm": round(max(rpop_a), 2) if rpop_a else 0.0,
        "max_root_pop_b_cm": round(max(rpop_b), 2) if rpop_b else 0.0,
        "max_root_pop_diff_cm": round(max(rpop_diffs), 2) if rpop_diffs else 0.0,
    }


def _measure_backward_walk_continuity(frames: list[dict[str, Any]], meta: dict[str, Any]) -> dict[str, Any]:
    """SPEC.md §7.0 Gate P0-G1: S03b continuous backward progression & zero loop-rewind thrash."""
    sw = meta.get("steady_win") or (0.80, 3.30)
    steady = [f for f in frames if float(sw[0]) <= float(f.get("t", 0.0)) <= float(sw[1])]
    if len(steady) < 6:
        return {
            "min_v_back": 0.0, "mean_v_back": 0.0, "herr": 180.0, "stop_spd": 999.0,
            "unexpected_rewinds": 99, "switches_per_s": 99.0, "max_leg_step_cm": 999.0, "mwhere": "no_frames",
        }
    v_backs: list[float] = []
    herrs: list[float] = []
    for f in steady:
        cyaw = math.radians(float(f["camera"]["control_rot"][1]))
        vel = f["capsule"]["vel"]
        v_backs.append(-(vel[0] * math.cos(cyaw) + vel[1] * math.sin(cyaw)))
        if f["capsule"]["spd2"] >= 40.0:
            hdg = math.degrees(math.atan2(vel[1], vel[0]))
            herrs.append(angle_diff_deg(hdg, wrap_deg(f["camera"]["control_rot"][1] + 180.0)))

    max_pos_by_seq: dict[str, float] = {}
    for f in frames:
        ast = f.get("anim_state") or {}
        sq = str(ast.get("active_seq") or "")
        pos = float(ast.get("playback_pos") or 0.0)
        if sq and pos > max_pos_by_seq.get(sq, 0.0):
            max_pos_by_seq[sq] = pos

    seqs = [str((f.get("anim_state") or {}).get("active_seq") or "") for f in steady]
    poss = [float((f.get("anim_state") or {}).get("playback_pos") or 0.0) for f in steady]
    unexpected_rewinds = 0
    switches = 0
    for i in range(1, len(steady)):
        if seqs[i] != seqs[i - 1] and (seqs[i] or seqs[i - 1]):
            switches += 1
        elif seqs[i] and poss[i] - poss[i - 1] < -0.05:
            est_len = max(0.70, max_pos_by_seq.get(seqs[i], 0.0))
            if poss[i - 1] < 0.85 * est_len:
                unexpected_rewinds += 1

    dur_steady = max(0.25, float(steady[-1]["t"]) - float(steady[0]["t"]))
    switches_per_s = round(switches / dur_steady, 2)
    mst, mwhere = _max_bone_comp_step_cm(steady, ["pelvis", "thigh_l", "thigh_r", "calf_l", "calf_r", "foot_l", "foot_r"])
    stop_w = meta.get("stop_win") or (3.55, 4.00)
    stop_f = [f for f in frames if float(f.get("t", 0.0)) >= float(stop_w[0]) + 0.10]
    stop_spd = round(min(f["capsule"]["spd2"] for f in stop_f), 2) if stop_f else 999.0
    return {
        "min_v_back": round(min(v_backs), 2),
        "mean_v_back": round(sum(v_backs) / len(v_backs), 2),
        "herr": round(max(herrs), 2) if herrs else 180.0,
        "stop_spd": stop_spd,
        "unexpected_rewinds": unexpected_rewinds,
        "switches_per_s": switches_per_s,
        "max_leg_step_cm": mst,
        "mwhere": mwhere,
    }


def _measure_leg_rot_jerk_and_height(frames: list[dict[str, Any]], dt: float = 0.033) -> dict[str, Any]:
    """SPEC.md §7.0 Gate P0-G2: thigh/calf rotational step & angular jerk RMS + pelvis-to-foot height."""
    g = resample_frames(frames, dt=dt) if frames else []
    bones = ("thigh_l", "thigh_r", "calf_l", "calf_r")
    per_bone: dict[str, dict[str, float]] = {}
    for bn in bones:
        qrels: list[list[float]] = []
        steps: list[float] = []
        jerks: list[float] = []
        for k in range(1, len(g)):
            qa = (g[k - 1].get("bones_comp") or {}).get(bn, {}).get("rot_quat")
            qb = (g[k].get("bones_comp") or {}).get(bn, {}).get("rot_quat")
            if qa and qb:
                qr = quat_norm(quat_mul(qb, quat_conj(qa)))
                if qr[3] < 0.0:
                    qr = [-x for x in qr]
                qrels.append(qr)
                steps.append(quat_angle_deg(qa, qb))
                if len(qrels) >= 2:
                    jerks.append(quat_angle_deg(qrels[-1], qrels[-2]))
        per_bone[bn] = {
            "max_step_deg": round(max(steps), 2) if steps else 0.0,
            "jerk_rms_deg": rmse(jerks),
            "jerk_p99_deg": percentile(jerks, 0.99),
        }
    heights = [
        float(f["bones_world"]["pelvis"][2]) - min(float(f["bones_world"]["foot_l"][2]), float(f["bones_world"]["foot_r"][2]))
        for f in g
        if all(b in (f.get("bones_world") or {}) for b in ("pelvis", "foot_l", "foot_r"))
    ]
    return {
        "per_bone": per_bone,
        "max_step_deg": round(max((v["max_step_deg"] for v in per_bone.values()), default=0.0), 2),
        "max_jerk_rms_deg": round(max((v["jerk_rms_deg"] for v in per_bone.values()), default=0.0), 2),
        "heights": heights,
        "mean_height_cm": round(sum(heights) / len(heights), 2) if heights else 0.0,
    }


def _measure_limb_aabb_clipping(frames: list[dict[str, Any]], aabb: dict[str, list[float]] | None) -> dict[str, Any]:
    """SPEC.md §7.0 Gate P0-G3: multi-limb world-space bone penetration vs traversal obstacle AABB."""
    if not aabb or not frames:
        return {"raw_max_cm": 0.0, "unapproved_max_cm": 0.0, "worst": ""}
    limbs = ("pelvis", "spine_03", "thigh_l", "thigh_r", "calf_l", "calf_r", "foot_l", "foot_r", "hand_l", "hand_r")
    raw_max = 0.0
    worst = ""
    for f in frames:
        if float(f.get("t", 0.0)) < 0.35:
            continue
        bw = f.get("bones_world") or {}
        for bn in limbs:
            if bn in bw:
                pen = point_aabb_penetration_cm(bw[bn], aabb)
                if pen > raw_max:
                    raw_max = pen
                    worst = f"{bn}@{round(float(f.get('t', 0.0)), 2)}s"
    return {
        "raw_max_cm": round(raw_max, 2),
        "unapproved_max_cm": round(max(0.0, raw_max - 3.0), 2),
        "worst": worst,
    }


def _extract_restore_timing(frames: list[dict[str, Any]]) -> dict[str, Any]:
    """SPEC.md §7.0 Gate P0-G4: record traversal start, montage end, MOVE_Walking restore time & completion."""
    if not frames:
        return {"m_start": None, "m_end": None, "t_nonwalk": None, "t_restore": None, "prog_at_restore": 0.0}
    trav_ts = [
        float(f.get("t", 0.0))
        for f in frames
        if (f.get("anim_state") or {}).get("active_montage")
        or bool((f.get("anim_state") or {}).get("bDoingTraversal"))
        or bool((f.get("anim_state") or {}).get("bIsMantling"))
    ]
    if not trav_ts:
        return {"m_start": None, "m_end": None, "t_nonwalk": None, "t_restore": None, "prog_at_restore": 0.0}
    m_start, m_end = min(trav_ts), max(trav_ts)
    t_nonwalk: float | None = None
    t_restore: float | None = None
    for f in frames:
        t = float(f.get("t", 0.0))
        if t < m_start:
            continue
        ast = f.get("anim_state") or {}
        mm = str((f.get("capsule") or {}).get("movement_mode") or "").upper()
        busy = bool(ast.get("bDoingTraversal")) or bool(ast.get("bIsMantling")) or bool(ast.get("bIgnoreMoveInput"))
        if ("WALKING" not in mm or busy) and t_nonwalk is None:
            t_nonwalk = t
        if t_nonwalk is not None and t > t_nonwalk and ("WALKING" in mm and not busy):
            t_restore = t
            break

    prog = 1.0
    if t_restore is not None:
        m_before = [f for f in frames if m_start <= float(f.get("t", 0.0)) <= t_restore and (f.get("anim_state") or {}).get("active_montage")]
        if m_before:
            last_f = m_before[-1]
            last_ast = last_f.get("anim_state") or {}
            mlen = float(last_ast.get("montage_len") or 0.0)
            mpos = float(last_ast.get("montage_pos") or 0.0)
            if mlen > 0.05 and mpos > 0.0:
                prog = min(1.0, mpos / mlen)
            elif m_end > m_start + 0.05:
                prog = min(1.0, (float(last_f.get("t", 0.0)) - m_start) / (m_end - m_start))
    return {
        "m_start": round(m_start, 3),
        "m_end": round(m_end, 3),
        "t_nonwalk": round(t_nonwalk, 3) if t_nonwalk is not None else None,
        "t_restore": round(t_restore, 3) if t_restore is not None else None,
        "prog_at_restore": round(prog, 3),
    }


def _measure_slide_entry_transition(frames: list[dict[str, Any]]) -> dict[str, Any]:
    """SPEC.md §7.0 Gate P0-G6: S10 Run/Sprint -> Slide_Into -> Slide_Loop entry continuity & zero hard pose pop."""
    if not frames:
        return {
            "detected": False, "t_onset": None, "max_entry_step_deg": 999.0,
            "entry_jerk_rms_deg": 999.0, "shrink_dur_s": 0.0, "n_entry_frames": 0,
            "worst": "empty", "max_sprint_step_deg": 0.0, "entry_seqs": [],
        }
    t_onset: float | None = None
    for f in frames:
        ast = f.get("anim_state") or {}
        if bool(ast.get("bIsSliding")) or float(f["capsule"]["cap_hh"]) < 75.0:
            t_onset = float(f.get("t", 0.0))
            break
    slide_bones = ("pelvis", "thigh_l", "thigh_r", "calf_l", "calf_r", "foot_l", "foot_r")
    sprint_steps: list[float] = []
    for a, b in zip(frames, frames[1:]):
        ta, tb = float(a.get("t", 0.0)), float(b.get("t", 0.0))
        dt = tb - ta
        if not (0.004 <= dt <= 0.05):
            continue
        if (t_onset is not None and tb < t_onset - 0.05) or (t_onset is None and 0.25 <= tb <= 1.50):
            bca, bcb = a.get("bones_comp") or {}, b.get("bones_comp") or {}
            for bn in slide_bones:
                qa, qb = (bca.get(bn) or {}).get("rot_quat"), (bcb.get(bn) or {}).get("rot_quat")
                if qa and qb:
                    sprint_steps.append(quat_angle_deg(qa, qb))
    if t_onset is None:
        return {
            "detected": False,
            "t_onset": None,
            "max_entry_step_deg": 999.0,
            "entry_jerk_rms_deg": 999.0,
            "shrink_dur_s": 0.0,
            "n_entry_frames": 0,
            "worst": "no_slide",
            "max_sprint_step_deg": round(max(sprint_steps), 2) if sprint_steps else 0.0,
            "entry_seqs": [],
        }
    entry_steps: list[float] = []
    entry_steps_by_bone: dict[str, list[float]] = {bn: [] for bn in slide_bones}
    worst_detail = ""
    entry_seqs: list[str] = []
    hh_80_t: float | None = None
    hh_65_t: float | None = None
    n_entry_frames = 0
    for f in frames:
        tf = float(f.get("t", 0.0))
        if (t_onset - 0.12) <= tf <= (t_onset + 0.45):
            chh = float(f["capsule"]["cap_hh"])
            if hh_80_t is None and chh < 80.0:
                hh_80_t = tf
            if hh_65_t is None and chh <= 65.0:
                hh_65_t = tf
            if bool((f.get("anim_state") or {}).get("bIsSliding")) or chh < 75.0:
                n_entry_frames += 1
    for a, b in zip(frames, frames[1:]):
        ta, tb = float(a.get("t", 0.0)), float(b.get("t", 0.0))
        dt = tb - ta
        if not (0.004 <= dt <= 0.05):
            continue
        if (t_onset - 0.05) <= tb <= (t_onset + 0.45):
            sq = str((b.get("anim_state") or {}).get("active_seq") or "")
            if sq and (not entry_seqs or entry_seqs[-1] != sq):
                entry_seqs.append(sq)
            bca, bcb = a.get("bones_comp") or {}, b.get("bones_comp") or {}
            for bn in slide_bones:
                qa, qb = (bca.get(bn) or {}).get("rot_quat"), (bcb.get(bn) or {}).get("rot_quat")
                if qa and qb:
                    ang = quat_angle_deg(qa, qb)
                    if not entry_steps or ang > max(entry_steps):
                        worst_detail = f"{bn}@{round(tb,3)}s"
                    entry_steps.append(ang)
                    entry_steps_by_bone[bn].append(ang)
    jerk_sq: list[float] = []
    for st_list in entry_steps_by_bone.values():
        for s0, s1 in zip(st_list, st_list[1:]):
            jerk_sq.append((s1 - s0) ** 2)
    entry_jerk_rms = round(math.sqrt(sum(jerk_sq) / len(jerk_sq)), 2) if jerk_sq else 0.0
    shrink_dur = round(max(0.0, hh_65_t - hh_80_t), 3) if (hh_80_t is not None and hh_65_t is not None) else 0.0
    return {
        "detected": True,
        "t_onset": round(t_onset, 3),
        "max_entry_step_deg": round(max(entry_steps), 2) if entry_steps else 0.0,
        "entry_jerk_rms_deg": entry_jerk_rms,
        "shrink_dur_s": shrink_dur,
        "n_entry_frames": n_entry_frames,
        "worst": worst_detail,
        "max_sprint_step_deg": round(max(sprint_steps), 2) if sprint_steps else 0.0,
        "entry_seqs": entry_seqs,
    }


def _measure_s06_coronal_leg_splay(
    fa: list[dict[str, Any]],
    fb: list[dict[str, Any]],
    dt: float = 0.033,
) -> dict[str, Any]:
    """SPEC.md §7.0 Gate P0-G7: Human_ALS S06 uphill coronal-plane leg splay & knee/foot spacing vs ALS_UE58."""
    up_a = [f for f in fa if 0.35 <= float(f.get("t", 0.0)) <= 1.90 and not f["capsule"].get("bIsFalling")]
    up_b = [f for f in fb if 0.35 <= float(f.get("t", 0.0)) <= 1.90 and not f["capsule"].get("bIsFalling")]
    if not up_a or not up_b:
        return {"thigh_coronal_rms_deg": 999.0, "thigh_coronal_max_deg": 999.0, "shin_coronal_rms_deg": 999.0, "foot_pel_coronal_rms_deg": 999.0, "leg_pos_comp_rmse_cm": 999.0, "n": 0}
    ga = resample_frames(up_a, dt=dt)
    gb = resample_frames(up_b, dt=dt)
    n = min(len(ga), len(gb))
    if n < 3:
        return {"thigh_coronal_rms_deg": 999.0, "thigh_coronal_max_deg": 999.0, "shin_coronal_rms_deg": 999.0, "foot_pel_coronal_rms_deg": 999.0, "leg_pos_comp_rmse_cm": 999.0, "n": n}
    th_diffs: list[float] = []
    sh_diffs: list[float] = []
    ft_diffs: list[float] = []
    leg_errs: list[float] = []
    for k in range(n):
        bca = ga[k].get("bones_comp") or {}
        bcb = gb[k].get("bones_comp") or {}
        pa = (bca.get("pelvis") or {}).get("loc")
        pb = (bcb.get("pelvis") or {}).get("loc")
        if not pa or not pb:
            continue
        for side in ("l", "r"):
            req = (f"thigh_{side}", f"calf_{side}", f"foot_{side}")
            if not all(bn in bca and bn in bcb for bn in req):
                continue
            tha, thb = bca[f"thigh_{side}"]["loc"], bcb[f"thigh_{side}"]["loc"]
            cfa, cfb = bca[f"calf_{side}"]["loc"], bcb[f"calf_{side}"]["loc"]
            fta, ftb = bca[f"foot_{side}"]["loc"], bcb[f"foot_{side}"]["loc"]
            ang_th_a = math.degrees(math.atan2(cfa[0] - tha[0], max(5.0, tha[2] - cfa[2])))
            ang_th_b = math.degrees(math.atan2(cfb[0] - thb[0], max(5.0, thb[2] - cfb[2])))
            ang_sh_a = math.degrees(math.atan2(fta[0] - cfa[0], max(5.0, cfa[2] - fta[2])))
            ang_sh_b = math.degrees(math.atan2(ftb[0] - cfb[0], max(5.0, cfb[2] - ftb[2])))
            ang_ft_a = math.degrees(math.atan2(fta[0] - pa[0], max(5.0, pa[2] - fta[2])))
            ang_ft_b = math.degrees(math.atan2(ftb[0] - pb[0], max(5.0, pb[2] - ftb[2])))
            th_diffs.append(abs(ang_th_b - ang_th_a))
            sh_diffs.append(abs(ang_sh_b - ang_sh_a))
            ft_diffs.append(abs(ang_ft_b - ang_ft_a))
            leg_errs.extend([vec3_dist(cfb, cfa), vec3_dist(ftb, fta)])
    return {
        "thigh_coronal_rms_deg": rmse(th_diffs) if th_diffs else 999.0,
        "thigh_coronal_max_deg": round(max(th_diffs), 2) if th_diffs else 999.0,
        "shin_coronal_rms_deg": rmse(sh_diffs) if sh_diffs else 999.0,
        "foot_pel_coronal_rms_deg": rmse(ft_diffs) if ft_diffs else 999.0,
        "leg_pos_comp_rmse_cm": rmse(leg_errs) if leg_errs else 999.0,
        "n": n,
    }


def evaluate_s08_multi_variant_diversity(scen_list: list[dict[str, Any]]) -> dict[str, Any]:
    """Check Defect 7 / P0-10: across Stand/Walk/Run/Sprint/Crouch S08 runs, GASP & ALS-GASP select >= 2 distinct traversal montages."""
    s08_montages_by_id: dict[str, list[str]] = {}
    all_distinct: set[str] = set()
    for sc in scen_list:
        sid = str((sc.get("scenario") or {}).get("id") or "")
        if sid.startswith("S08"):
            ms = sorted({str((f.get("anim_state") or {}).get("active_montage") or "") for f in sc.get("frames", [])} - {""})
            s08_montages_by_id[sid] = ms
            all_distinct.update(ms)
    all_populated = bool(s08_montages_by_id) and all(bool(ms) for ms in s08_montages_by_id.values())
    passed = (len(s08_montages_by_id) >= 4 and all_populated and len(all_distinct) >= 2)
    return {
        "check": "s08_multi_variant_diversity_ge_2",
        "pass": passed,
        "detail": f"distinct={sorted(all_distinct)} by_scenario={s08_montages_by_id}",
    }


def _extract_ground_ramp_pts(frames: list[dict[str, Any]]) -> list[tuple[float, float, float]]:
    pts: list[tuple[float, float, float]] = []
    for f in frames:
        cap = f.get("capsule") or {}
        if cap.get("bIsFalling"):
            continue
        loc = cap.get("loc")
        hh = cap.get("cap_hh")
        if loc and hh is not None:
            pts.append((float(loc[0]), float(loc[1]), float(loc[2]) - float(hh)))
    return pts


def _local_ramp_grad_at_xy(
    pts: list[tuple[float, float, float]],
    cx: float,
    cy: float,
    radius_cm: float = 160.0,
) -> tuple[tuple[float, float], float]:
    """Derive local ramp up-gradient unit vector and tan(slope_ang) from surface (dz/dx, dz/dy)."""
    if len(pts) < 4:
        return (1.0, 0.0), 0.0
    near = [p for p in pts if (p[0] - cx) ** 2 + (p[1] - cy) ** 2 <= radius_cm * radius_cm]
    if len(near) < 6:
        near = pts
    mx = sum(p[0] for p in near) / len(near)
    my = sum(p[1] for p in near) / len(near)
    mz = sum(p[2] for p in near) / len(near)
    sxx = sum((p[0] - mx) ** 2 for p in near)
    syy = sum((p[1] - my) ** 2 for p in near)
    sxy = sum((p[0] - mx) * (p[1] - my) for p in near)
    sxz = sum((p[0] - mx) * (p[2] - mz) for p in near)
    syz = sum((p[1] - my) * (p[2] - mz) for p in near)
    det = sxx * syy - sxy * sxy
    if min(sxx, syy) >= 2000.0 and det > 0.05 * sxx * syy:
        a = (sxz * syy - syz * sxy) / det
        b = (sxx * syz - sxy * sxz) / det
    elif sxx >= syy and sxx > 10.0:
        a, b = sxz / sxx, 0.0
    elif syy > 10.0:
        a, b = 0.0, syz / syy
    else:
        return (1.0, 0.0), 0.0
    gn = math.hypot(a, b)
    if gn < 1e-4:
        return (1.0, 0.0), 0.0
    return (a / gn, b / gn), gn


def _measure_slide_floor_clipping(frames: list[dict[str, Any]], scen: dict[str, Any]) -> dict[str, Any]:
    """Gate P0-G14 floor-Z guard: min_foot_z - floor_z(bone_xy) >= -1.5cm and min_pelvis_z - floor_z >= 15.0cm."""
    if not frames:
        return {"detected": False, "n": 0, "min_foot_rel_cm": -999.0, "min_pelvis_rel_cm": -999.0, "worst_foot": "", "worst_pelvis": ""}
    stand_bots = [
        float(f["capsule"]["loc"][2]) - float(f["capsule"]["cap_hh"])
        for f in frames[:min(10, len(frames))]
        if (f.get("capsule") or {}).get("loc") and (f.get("capsule") or {}).get("cap_hh") is not None
    ]
    stand_bots.sort()
    # Subtract UE CharacterMovement standing floor perch (MIN_FLOOR_DIST ~2.15cm) on flat ground.
    min_floor_dist = max(0.0, min(4.0, stand_bots[len(stand_bots) // 2])) if stand_bots else 0.0
    sid = str((scen or {}).get("id") or "")
    is_slope = sid.startswith("S10b_")
    ramp_pts = _extract_ground_ramp_pts(frames) if is_slope else []

    min_foot_rel = 999.0
    min_pel_rel = 999.0
    worst_foot = ""
    worst_pel = ""
    n_sl = 0
    for f in frames:
        ast = f.get("anim_state") or {}
        cap = f.get("capsule") or {}
        if not (bool(ast.get("bIsSliding")) or float(cap.get("cap_hh", 99.0)) < 65.0):
            continue
        if bool(cap.get("bIsFalling")):
            continue
        bw = f.get("bones_world") or {}
        n_sl += 1
        cl = cap["loc"]
        cap_bot_z = float(cl[2]) - float(cap["cap_hh"])
        floor_z_cap = cap_bot_z if is_slope else (cap_bot_z - min_floor_dist)
        for bn in ("foot_l", "foot_r"):
            if bn in bw:
                p = bw[bn]
                if is_slope:
                    up_dir, tan_a = _local_ramp_grad_at_xy(ramp_pts, 0.5 * (float(cl[0]) + float(p[0])), 0.5 * (float(cl[1]) + float(p[1])))
                    fz_loc = floor_z_cap + ((float(p[0]) - float(cl[0])) * up_dir[0] + (float(p[1]) - float(cl[1])) * up_dir[1]) * tan_a
                else:
                    fz_loc = floor_z_cap
                rel = float(p[2]) - fz_loc
                if rel < min_foot_rel:
                    min_foot_rel = rel
                    worst_foot = f"{bn}@{round(float(f['t']), 3)}s(z={round(float(p[2]), 2)},fz={round(fz_loc, 2)})"
        if "pelvis" in bw:
            pp = bw["pelvis"]
            if is_slope:
                up_dir_p, tan_a_p = _local_ramp_grad_at_xy(ramp_pts, 0.5 * (float(cl[0]) + float(pp[0])), 0.5 * (float(cl[1]) + float(pp[1])))
                fz_loc_p = floor_z_cap + ((float(pp[0]) - float(cl[0])) * up_dir_p[0] + (float(pp[1]) - float(cl[1])) * up_dir_p[1]) * tan_a_p
            else:
                fz_loc_p = floor_z_cap
            relp = float(pp[2]) - fz_loc_p
            if relp < min_pel_rel:
                min_pel_rel = relp
                worst_pel = f"pelvis@{round(float(f['t']), 3)}s(z={round(float(pp[2]), 2)},fz={round(fz_loc_p, 2)})"
    if n_sl == 0 or min_foot_rel > 900.0 or min_pel_rel > 900.0:
        return {"detected": False, "n": n_sl, "min_foot_rel_cm": -999.0, "min_pelvis_rel_cm": -999.0, "worst_foot": "", "worst_pelvis": ""}
    return {
        "detected": True,
        "n": n_sl,
        "min_foot_rel_cm": round(min_foot_rel, 2),
        "min_pelvis_rel_cm": round(min_pel_rel, 2),
        "worst_foot": worst_foot,
        "worst_pelvis": worst_pel,
    }


def _measure_p0_8_slide_ground_contact(frames: list[dict[str, Any]], *, is_slope: bool = False) -> dict[str, Any]:
    """P0-8: Continuous pelvis/thigh/foot & capsule ground clearance throughout Slide (no mid-air hovering)."""
    foot_rels: list[float] = []
    pel_rels: list[float] = []
    lowest_rels: list[float] = []
    cap_hovers: list[float] = []
    stand_bots = sorted(float(f["capsule"]["loc"][2]) - float(f["capsule"]["cap_hh"]) for f in frames[:min(10, len(frames))]) if frames else [0.0]
    flat_floor_z = stand_bots[len(stand_bots) // 2]
    ramp_pts = _extract_ground_ramp_pts(frames) if is_slope else []
    for f in frames:
        ast = f.get("anim_state") or {}
        if not (bool(ast.get("bIsSliding")) or float(f["capsule"]["cap_hh"]) < 65.0):
            continue
        bw = f.get("bones_world") or {}
        cl = f["capsule"]["loc"]
        cap_bot_z = float(cl[2]) - float(f["capsule"]["cap_hh"])
        ground_z = cap_bot_z if is_slope else flat_floor_z
        if not is_slope:
            cap_hovers.append(abs(cap_bot_z - flat_floor_z))

        def _bone_rel(bn: str) -> float:
            p = bw[bn]
            if not is_slope:
                return float(p[2]) - ground_z
            up_dir, tan_a = _local_ramp_grad_at_xy(
                ramp_pts,
                0.5 * (float(cl[0]) + float(p[0])),
                0.5 * (float(cl[1]) + float(p[1])),
            )
            fz_loc = cap_bot_z + ((float(p[0]) - float(cl[0])) * up_dir[0] + (float(p[1]) - float(cl[1])) * up_dir[1]) * tan_a
            return float(p[2]) - fz_loc

        fzs = [_bone_rel(bn) for bn in ("foot_l", "foot_r") if bn in bw]
        lows = [_bone_rel(bn) for bn in ("pelvis", "thigh_l", "thigh_r", "foot_l", "foot_r") if bn in bw]
        if fzs:
            foot_rels.append(min(fzs))
        if lows:
            lowest_rels.append(min(lows))
        if "pelvis" in bw:
            pel_rels.append(_bone_rel("pelvis"))
    if not foot_rels or not pel_rels:
        return {"detected": False, "n": 0, "min_foot_rel_cm": -999.0, "p95_foot_rel_cm": 999.0, "p95_pelvis_rel_cm": 999.0, "p95_lowest_rel_cm": 999.0, "p95_cap_hover_cm": 999.0}
    foot_rels.sort()
    pel_rels.sort()
    lowest_rels.sort()
    cap_hovers.sort()
    p95_f = round(foot_rels[int(0.95 * (len(foot_rels) - 1))], 2)
    min_f = round(foot_rels[0], 2)
    p95_p = round(pel_rels[int(0.95 * (len(pel_rels) - 1))], 2)
    p95_lo = round(lowest_rels[int(0.95 * (len(lowest_rels) - 1))], 2) if lowest_rels else 999.0
    p95_c = round(cap_hovers[int(0.95 * (len(cap_hovers) - 1))], 2) if cap_hovers else 0.0
    return {"detected": True, "n": len(foot_rels), "min_foot_rel_cm": min_f, "p95_foot_rel_cm": p95_f, "p95_pelvis_rel_cm": p95_p, "p95_lowest_rel_cm": p95_lo, "p95_cap_hover_cm": p95_c}


def _measure_p0_11_post_vault_walk(frames: list[dict[str, Any]], w_rel_t: float = 2.40) -> dict[str, Any]:
    """P0-11: Immediate MOVE_Walking & horizontal walk resume within <= 0.15s after vault completion while W held."""
    trav_indices = [
        i for i, f in enumerate(frames)
        if (f.get("anim_state") or {}).get("active_montage")
        or bool((f.get("anim_state") or {}).get("bDoingTraversal"))
        or bool((f.get("anim_state") or {}).get("bIsTraversing"))
        or bool((f.get("anim_state") or {}).get("bIsMantling"))
    ]
    if not trav_indices:
        return {"detected": False, "t_trav_end": None, "resume_delay_s": 9.9, "walk_dist_cm": 0.0, "max_spd2": 0.0, "walk_mode_ok": False}
    last_i = trav_indices[-1]
    t_trav_end = float(frames[last_i]["t"])
    t_end_win = min(float(w_rel_t) - 0.02, t_trav_end + 0.50)
    post_fs = [f for f in frames if t_trav_end <= float(f["t"]) <= t_end_win]
    if len(post_fs) < 2:
        post_fs = frames[last_i:min(len(frames), last_i + 15)]
    resume_delay = 9.9
    walk_mode_ok = False
    for f in post_fs:
        ast = f.get("anim_state") or {}
        mm = str(f["capsule"].get("movement_mode") or "").upper()
        busy = bool(ast.get("bDoingTraversal")) or bool(ast.get("bIsTraversing")) or bool(ast.get("bIsMantling"))
        if "WALKING" in mm and not busy:
            walk_mode_ok = True
            if float(f["capsule"]["spd2"]) >= 120.0:
                resume_delay = round(max(0.0, float(f["t"]) - t_trav_end), 3)
                break
    p0 = post_fs[0]["capsule"]["loc"]
    p1 = post_fs[-1]["capsule"]["loc"]
    dist = round(math.hypot(p1[0] - p0[0], p1[1] - p0[1]), 2)
    max_s = round(max((float(f["capsule"]["spd2"]) for f in post_fs), default=0.0), 2)
    return {
        "detected": True,
        "t_trav_end": round(t_trav_end, 3),
        "resume_delay_s": resume_delay,
        "walk_dist_cm": dist,
        "max_spd2": max_s,
        "walk_mode_ok": walk_mode_ok,
    }


def _measure_p0_12_crouch_vault_zero_float(frames: list[dict[str, Any]], obs: dict[str, Any], w_rel_t: float = 3.05) -> dict[str, Any]:
    """P0-12: Post-crouch-vault ground contact, CapsuleHalfHeight/MeshRelZ/bIsCrouched consistency, zero floating."""
    trav_ts = [
        float(f["t"]) for f in frames
        if (f.get("anim_state") or {}).get("active_montage")
        or bool((f.get("anim_state") or {}).get("bDoingTraversal"))
        or bool((f.get("anim_state") or {}).get("bIsTraversing"))
    ]
    if not trav_ts:
        return {"detected": False, "max_ball_gap_cm": 999.0, "max_foot_gap_cm": 999.0, "max_cap_hover_cm": 999.0, "post_dur_s": 0.0, "stance_ok": False, "walk_ok": False}
    pre_bots = sorted(float(f["capsule"]["loc"][2]) - float(f["capsule"]["cap_hh"]) for f in frames if float(f["t"]) < min(trav_ts))
    bot_z = pre_bots[len(pre_bots) // 2] if pre_bots else float(obs.get("bot_z", 0.0) or 0.0)
    t_after = max(trav_ts) + 0.10
    post = [f for f in frames if t_after <= float(f["t"]) <= float(w_rel_t) - 0.05] or frames[-10:]
    post_dur = round(float(post[-1]["t"]) - float(post[0]["t"]), 2) if len(post) >= 2 else 0.0
    ball_gaps: list[float] = []
    foot_gaps: list[float] = []
    cap_hovers: list[float] = []
    stance_ok = True
    walk_ok = True
    for f in post:
        mm = str(f["capsule"].get("movement_mode") or "").upper()
        if "WALKING" not in mm:
            walk_ok = False
        cap_z = float(f["capsule"]["loc"][2])
        cap_hh = float(f["capsule"]["cap_hh"])
        is_cr = bool(f["capsule"].get("bIsCrouched"))
        if is_cr and cap_hh > 68.0:
            stance_ok = False
        if (not is_cr) and cap_hh < 80.0:
            stance_ok = False
        mrz = (f.get("anim_state") or {}).get("mesh_rel_z")
        if mrz is not None and abs(float(mrz) + cap_hh) > 8.0:
            stance_ok = False
        cap_hovers.append(abs((cap_z - bot_z) - cap_hh))
        bw = f.get("bones_world") or {}
        bzs = [float(bw[bn][2]) for bn in ("ball_l", "ball_r") if bn in bw]
        fzs = [float(bw[bn][2]) for bn in ("foot_l", "foot_r") if bn in bw]
        if bzs:
            ball_gaps.append(abs(min(bzs) - bot_z))
        if fzs:
            foot_gaps.append(abs(min(fzs) - bot_z))
    return {
        "detected": True,
        "max_ball_gap_cm": round(max(ball_gaps), 2) if ball_gaps else 999.0,
        "max_foot_gap_cm": round(max(foot_gaps), 2) if foot_gaps else 999.0,
        "max_cap_hover_cm": round(max(cap_hovers), 2) if cap_hovers else 999.0,
        "post_dur_s": post_dur,
        "stance_ok": stance_ok,
        "walk_ok": walk_ok,
    }


def _measure_p0_13_als_post_vault_leg_recovery(frames: list[dict[str, Any]], w_rel_t: float = 2.35) -> dict[str, Any]:
    """P0-13: ALS post-mantle walking stride leg swing (zero stiff-leg gliding after Grounded exit)."""
    def _is_trav_frame(f: dict[str, Any]) -> bool:
        ast = f.get("anim_state") or {}
        m_l = str(ast.get("active_montage") or "").lower()
        return (
            bool(ast.get("bIsMantling"))
            or bool(ast.get("bDoingTraversal"))
            or bool(ast.get("bIsTraversing"))
            or str(ast.get("semantic_state") or "") == "TRAVERSAL"
            or any(k in m_l for k in ("mantle", "climb", "vault", "hurdle", "traversal"))
        )

    trav_ts = [float(f["t"]) for f in frames if _is_trav_frame(f)]
    if not trav_ts:
        return {"detected": False, "foot_l_span_cm": 0.0, "foot_r_span_cm": 0.0, "walk_dist_cm": 0.0, "walk_ok": False}
    t0 = max(trav_ts) + 0.04
    post_all = [f for f in frames if t0 <= float(f["t"]) <= float(w_rel_t) - 0.10]
    walk_fs = [
        f for f in post_all
        if "WALKING" in str(f["capsule"].get("movement_mode") or "").upper()
        and not bool(f["capsule"].get("bIsFalling"))
        and not bool((f.get("anim_state") or {}).get("bIsMantling"))
    ]
    if len(walk_fs) < 3:
        return {"detected": False, "foot_l_span_cm": 0.0, "foot_r_span_cm": 0.0, "walk_dist_cm": 0.0, "walk_ok": False}
    spans: dict[str, float] = {}
    for bn in ("foot_l", "foot_r"):
        pts = [(f.get("bones_comp") or {}).get(bn, {}).get("loc") for f in walk_fs]
        pts = [p for p in pts if p]
        if len(pts) >= 2:
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            spans[bn] = round(math.hypot(max(xs) - min(xs), max(ys) - min(ys)), 2)
        else:
            spans[bn] = 0.0
    p0, p1 = walk_fs[0]["capsule"]["loc"], walk_fs[-1]["capsule"]["loc"]
    dist = round(math.hypot(p1[0] - p0[0], p1[1] - p0[1]), 2)
    walk_ok = len(walk_fs) >= 3 and any(float(f["capsule"]["spd2"]) >= 140.0 for f in walk_fs)
    return {
        "detected": True,
        "foot_l_span_cm": spans["foot_l"],
        "foot_r_span_cm": spans["foot_r"],
        "walk_dist_cm": dist,
        "walk_ok": walk_ok,
    }


def _measure_p0_15_slide_cancel_jump(frames: list[dict[str, Any]], t_jump: float = 0.95) -> dict[str, Any]:
    """P0-30 (overrides P0-15): SpaceBar during Slide MUST cancel Slide into Stand/Move WITHOUT Jump/InAir (<= 0.10s clear, smooth exit, 0 falling/jump frames)."""
    t_cancel = float(t_jump)
    if not frames:
        return {
            "slide_started": False, "slide_canceled": False, "clear_delay_s": 9.9, "restore_delay_s": 9.9,
            "mesh_z_restored": False, "air": False, "n_air_frames": 0, "jump_frames": 0,
            "air_ok": False, "max_air_vz": 0.0, "bad_air_slide": ["empty"], "landed_clean": False,
            "exit_step30_deg": 999.0, "exit_pel_dz30_cm": 999.0, "post_move_ok": False,
        }
    base_cap_hhs = sorted(
        float(f["capsule"]["cap_hh"])
        for f in frames[:min(10, len(frames))]
    )
    base_cap_hh = base_cap_hhs[len(base_cap_hhs) // 2] if base_cap_hhs else 88.0
    base_mesh_zs = sorted(
        float((f.get("anim_state") or {}).get("mesh_rel_z"))
        for f in frames[:min(10, len(frames))]
        if (f.get("anim_state") or {}).get("mesh_rel_z") is not None
    )
    base_mesh_z = base_mesh_zs[len(base_mesh_zs) // 2] if base_mesh_zs else None
    slide_started = any(
        0.60 <= float(f["t"]) <= t_cancel + 0.04 and (bool((f.get("anim_state") or {}).get("bIsSliding")) or float(f["capsule"]["cap_hh"]) <= 65.0)
        for f in frames
    )
    t_clear: float | None = None
    t_restore: float | None = None
    restore_frame: dict[str, Any] | None = None
    for f in frames:
        tf = float(f["t"])
        if tf < t_cancel:
            continue
        ast = f.get("anim_state") or {}
        is_sl = bool(ast.get("bIsSliding"))
        hh = float(f["capsule"]["cap_hh"])
        if t_clear is None and not is_sl:
            t_clear = tf
        if t_restore is None and (not is_sl) and hh >= 80.0:
            t_restore = tf
            restore_frame = f
    clear_delay = round(t_clear - t_cancel, 3) if t_clear is not None else 9.9
    restore_delay = round(t_restore - t_cancel, 3) if t_restore is not None else 9.9
    mesh_z_restored = True
    restore_mesh_z = (restore_frame.get("anim_state") or {}).get("mesh_rel_z") if restore_frame else None
    end_mesh_z = (frames[-1].get("anim_state") or {}).get("mesh_rel_z")
    if base_mesh_z is not None:
        if restore_frame is None:
            mesh_z_restored = False
        elif restore_mesh_z is not None:
            hh_gap = max(0.0, base_cap_hh - float(restore_frame["capsule"]["cap_hh"]))
            if abs(float(restore_mesh_z) - base_mesh_z) > (4.0 + hh_gap):
                mesh_z_restored = False
        if end_mesh_z is not None and abs(float(end_mesh_z) - base_mesh_z) > 4.0:
            mesh_z_restored = False
    post_all = [f for f in frames if float(f["t"]) >= t_cancel]
    max_vz = round(max((float(f["capsule"]["vel"][2]) for f in post_all), default=0.0), 1)
    n_air_frames = 0
    jump_frames = 0
    bad_air_slide: list[str] = []
    for f in post_all:
        cap = f["capsule"]
        ast = f.get("anim_state") or {}
        mm_u = str(cap.get("movement_mode") or "").upper()
        falling = bool(cap.get("bIsFalling")) or ("FALLING" in mm_u)
        if falling:
            n_air_frames += 1
            bad_air_slide.append(f"air@{round(float(f['t']),2)}(vz={round(float(cap['vel'][2]),1)})")
        seq_l = str(ast.get("active_seq") or "").lower()
        mtg_l = str(ast.get("active_montage") or "").lower()
        db_l = str(ast.get("active_db") or "").lower()
        if ("jump" in db_l) or ("jump" in mtg_l) or ("jump" in seq_l) or (falling and "fall" in seq_l) or float(cap["vel"][2]) > 220.0:
            jump_frames += 1
    air_flag = n_air_frames > 0
    end_clean = (not bool(frames[-1]["capsule"].get("bIsFalling"))) and float(frames[-1]["capsule"]["cap_hh"]) >= 80.0 and (not bool((frames[-1].get("anim_state") or {}).get("bIsSliding")))
    post_move_fs = [f for f in frames if (t_cancel + 0.25) <= float(f["t"]) <= (t_cancel + 1.15)]
    post_move_ok = bool(post_move_fs) and any(
        (not bool((f.get("anim_state") or {}).get("bIsSliding")))
        and (not bool(f["capsule"].get("bIsFalling")))
        and float(f["capsule"]["spd2"]) >= 140.0
        for f in post_move_fs
    )
    exit_m = _measure_p0_29_als_slide_exit(frames, t_start_hint=max(0.0, t_cancel - 0.04), min_pair_t=t_cancel)
    slide_canceled = bool(
        slide_started
        and clear_delay <= 0.10
        and restore_delay <= 0.45
        and mesh_z_restored
        and end_clean
    )
    return {
        "slide_started": slide_started,
        "slide_canceled": slide_canceled,
        "clear_delay_s": clear_delay,
        "restore_delay_s": restore_delay,
        "mesh_z_restored": mesh_z_restored,
        "air": air_flag,
        "n_air_frames": n_air_frames,
        "jump_frames": jump_frames,
        "air_ok": not air_flag,
        "max_air_vz": max_vz,
        "bad_air_slide": bad_air_slide[:5],
        "landed_clean": end_clean,
        "post_move_ok": post_move_ok,
        "exit_step30_deg": exit_m["max_bone_step_deg"],
        "exit_pel_dz30_cm": exit_m["max_pel_dz_cm"],
        "exit_worst": exit_m["worst"],
    }


def _measure_p0_29_als_slide_exit(
    frames: list[dict[str, Any]],
    t_start_hint: float | None = None,
    min_pair_t: float | None = None,
) -> dict[str, Any]:
    """SPEC.md P0-29: Measure smooth Slide -> Stand/Move exit (30 Hz bone step <= 30 deg, pelvis.Z jump <= 12 cm)."""
    if not frames:
        return {"detected": False, "n_exits": 0, "max_bone_step_deg": 999.0, "max_pel_dz_cm": 999.0, "max_mesh_dz_cm": 999.0, "worst": "empty"}

    def _is_sl(f0: dict[str, Any]) -> bool:
        return bool((f0.get("anim_state") or {}).get("bIsSliding")) or float((f0.get("capsule") or {}).get("cap_hh", 88.0)) <= 62.0

    def _is_restored(f0: dict[str, Any]) -> bool:
        return (not bool((f0.get("anim_state") or {}).get("bIsSliding"))) and float((f0.get("capsule") or {}).get("cap_hh", 0.0)) >= 80.0

    exits: list[tuple[int, int | None]] = []
    i = 0
    n = len(frames)
    while i < n:
        if t_start_hint is not None and float(frames[i].get("t", 0.0)) < t_start_hint:
            i += 1
            continue
        if not _is_sl(frames[i]):
            i += 1
            continue
        s1 = i
        while s1 + 1 < n and _is_sl(frames[s1 + 1]):
            s1 += 1
        j = s1 + 1
        i_rest: int | None = None
        while j < n:
            if _is_restored(frames[j]):
                i_rest = j
                break
            if _is_sl(frames[j]):
                break
            j += 1
        exits.append((s1, i_rest))
        i = (i_rest + 1) if i_rest is not None else (s1 + 1)

    if not exits:
        return {"detected": False, "n_exits": 0, "max_bone_step_deg": 999.0, "max_pel_dz_cm": 999.0, "max_mesh_dz_cm": 999.0, "worst": "no_slide_exit"}

    pose_bones = ("pelvis", "spine_01", "spine_03", "thigh_l", "thigh_r", "calf_l", "calf_r", "foot_l", "foot_r", "upperarm_l", "upperarm_r", "lowerarm_l", "lowerarm_r", "hand_l", "hand_r")
    max_step = 0.0
    max_pel_dz = 0.0
    max_mesh_dz = 0.0
    worst = ""
    all_restored = True
    for s1, i_rest in exits:
        if i_rest is None:
            all_restored = False
            t0 = float(frames[s1].get("t", 0.0)) - 0.06
            t1 = float(frames[s1].get("t", 0.0)) + 0.45
        else:
            t0 = float(frames[s1].get("t", 0.0)) - 0.06
            t1 = float(frames[i_rest].get("t", 0.0)) + 0.35
        if min_pair_t is not None:
            t0 = max(float(frames[s1].get("t", 0.0)), float(min_pair_t) - 0.035)
        win = [f for f in frames if t0 <= float(f.get("t", 0.0)) <= t1]
        if len(win) < 2:
            continue
        can_rs = isinstance((win[0].get("capsule") or {}).get("loc"), list) and isinstance((win[0].get("camera") or {}).get("control_rot"), list)
        rs = resample_frames(win, dt=0.033, t_max=float(win[-1].get("t", 0.0))) if can_rs else win
        if len(rs) < 2:
            rs = win
        for a, b in zip(rs, rs[1:]):
            if min_pair_t is not None and float(b.get("t", 0.0)) < float(min_pair_t):
                continue
            bca = a.get("bones_comp") or {}
            bcb = b.get("bones_comp") or {}
            for bn in pose_bones:
                qa = (bca.get(bn) or {}).get("rot_quat")
                qb = (bcb.get(bn) or {}).get("rot_quat")
                if qa and qb:
                    ang = quat_angle_deg(qa, qb)
                    if ang > max_step:
                        max_step = ang
                        worst = f"{bn}@{round(float(b.get('t', 0.0)),2)}s"
            pa = (a.get("bones_world") or {}).get("pelvis") or (bca.get("pelvis") or {}).get("loc")
            pb = (b.get("bones_world") or {}).get("pelvis") or (bcb.get("pelvis") or {}).get("loc")
            if pa and pb:
                dz = abs(float(pb[2]) - float(pa[2]))
                if dz > max_pel_dz:
                    max_pel_dz = dz
        mesh_pts = [
            (float(fw.get("t", 0.0)), float((fw.get("anim_state") or {}).get("mesh_rel_z")))
            for fw in win
            if (fw.get("anim_state") or {}).get("mesh_rel_z") is not None
        ]
        if len(mesh_pts) >= 2:
            def _interp_mesh_z(tk: float) -> float:
                if tk <= mesh_pts[0][0]:
                    return mesh_pts[0][1]
                for p0, p1 in zip(mesh_pts, mesh_pts[1:]):
                    if tk <= p1[0]:
                        span = p1[0] - p0[0]
                        al = max(0.0, min(1.0, (tk - p0[0]) / span)) if span > 1e-6 else 0.0
                        return p0[1] + al * (p1[1] - p0[1])
                return mesh_pts[-1][1]

            mz_grid = [_interp_mesh_z(float(fr.get("t", 0.0))) for fr in rs]
            for idx_m, (ma, mb) in enumerate(zip(mz_grid, mz_grid[1:])):
                if min_pair_t is not None and float(rs[idx_m + 1].get("t", 0.0)) < float(min_pair_t):
                    continue
                mdz = abs(mb - ma)
                if mdz > max_mesh_dz:
                    max_mesh_dz = mdz

    return {
        "detected": bool(exits and all_restored),
        "n_exits": len(exits),
        "max_bone_step_deg": round(max_step, 2),
        "max_pel_dz_cm": round(max_pel_dz, 2),
        "max_mesh_dz_cm": round(max_mesh_dz, 2),
        "worst": worst or "OK",
    }


def _measure_p0_28_31_mouse_sway_metrics(frames: list[dict[str, Any]], meta: dict[str, Any] | None = None) -> dict[str, Any]:
    """SPEC.md P0-28/P0-31: Measure Walk/Run small & large mouse sway MM thrash, pelvis.Z drop, 30 Hz leg step/jerk, and root->pelvis OrientationWarping offset."""
    if len(frames) < 6:
        return {
            "detected": False, "n": len(frames), "switches_per_s": 99.0, "max_pel_drop_cm": 999.0,
            "max_leg_step_deg": 999.0, "leg_jerk_rms_deg": 999.0, "walk_spd2": 0.0, "run_spd2": 0.0,
            "worst_step": "empty", "worst_drop": "empty", "ori_samples": [],
        }
    meta = meta or {}
    wins = meta.get("sway_windows") or [(0.55, 4.75), (5.55, 10.05)]
    win_groups: list[list[dict[str, Any]]] = []
    for w0, w1 in wins:
        sub = [f for f in frames if float(w0) <= float(f.get("t", 0.0)) <= float(w1)]
        if len(sub) >= 4:
            win_groups.append(sub)
    if not win_groups:
        win_groups = [frames]

    sw_cnt = 0
    active_dur = 0.0
    max_pel_drop = 0.0
    worst_drop = "OK"
    max_leg_step = 0.0
    worst_step = "OK"
    leg_jerks: list[float] = []
    ori_samples: list[tuple[float, list[float] | None]] = []
    leg_bones = ("thigh_l", "thigh_r", "calf_l", "calf_r", "foot_l", "foot_r")

    for wg in win_groups:
        can_rs = isinstance((wg[0].get("capsule") or {}).get("loc"), list) and isinstance((wg[0].get("camera") or {}).get("control_rot"), list)
        rs = resample_frames(wg, dt=0.033, t_max=float(wg[-1].get("t", 0.0))) if can_rs else wg
        if len(rs) < 3:
            rs = wg
        active_dur += max(0.033, float(rs[-1].get("t", 0.0)) - float(rs[0].get("t", 0.0)))
        prev_tag: tuple[str, str] | None = None
        steps_by_bone: dict[str, list[float]] = {bn: [] for bn in leg_bones}
        for idx, cur in enumerate(rs):
            ast = cur.get("anim_state") or {}
            cur_tag = (str(ast.get("active_db") or ""), str(ast.get("active_seq") or ""))
            if prev_tag is not None and (cur_tag[0] or cur_tag[1]) and (prev_tag[0] or prev_tag[1]) and cur_tag != prev_tag:
                sw_cnt += 1
            if cur_tag[0] or cur_tag[1]:
                prev_tag = cur_tag
            bcc = cur.get("bones_comp") or {}
            qr = (bcc.get("root") or {}).get("rot_quat")
            qp = (bcc.get("pelvis") or {}).get("rot_quat")
            q_rel = quat_mul(quat_conj(qr), qp) if (qr and qp) else None
            ori_samples.append((float(cur.get("t", 0.0)), q_rel))
            if idx == 0:
                continue
            prv = rs[idx - 1]
            bcp = prv.get("bones_comp") or {}
            pa = (prv.get("bones_world") or {}).get("pelvis") or (bcp.get("pelvis") or {}).get("loc")
            pb = (cur.get("bones_world") or {}).get("pelvis") or (bcc.get("pelvis") or {}).get("loc")
            if pa and pb:
                drop = float(pa[2]) - float(pb[2])
                if drop > max_pel_drop:
                    max_pel_drop = drop
                    worst_drop = f"t={round(float(cur.get('t', 0.0)),2)}s"
            for bn in leg_bones:
                qa = (bcp.get(bn) or {}).get("rot_quat")
                qb = (bcc.get(bn) or {}).get("rot_quat")
                if qa and qb:
                    ang = quat_angle_deg(qa, qb)
                    steps_by_bone[bn].append(ang)
                    if ang > max_leg_step:
                        max_leg_step = ang
                        worst_step = f"{bn}@{round(float(cur.get('t', 0.0)),2)}s"
        for st_list in steps_by_bone.values():
            for s0, s1 in zip(st_list, st_list[1:]):
                leg_jerks.append(abs(s1 - s0))

    ws_w = meta.get("walk_small_win") or (0.55, 2.55)
    rs_w = meta.get("run_small_win") or (5.55, 7.55)
    walk_spd2 = round(max((float(f["capsule"]["spd2"]) for f in frames if ws_w[0] <= float(f["t"]) <= ws_w[1]), default=0.0), 1)
    run_spd2 = round(max((float(f["capsule"]["spd2"]) for f in frames if rs_w[0] <= float(f["t"]) <= rs_w[1]), default=0.0), 1)
    return {
        "detected": True,
        "n": sum(len(w) for w in win_groups),
        "switches": sw_cnt,
        "active_dur_s": round(active_dur, 2),
        "switches_per_s": round(sw_cnt / max(0.5, active_dur), 3),
        "max_pel_drop_cm": round(max_pel_drop, 2),
        "max_leg_step_deg": round(max_leg_step, 2),
        "leg_jerk_rms_deg": round(rmse(leg_jerks), 3) if leg_jerks else 0.0,
        "walk_spd2": walk_spd2,
        "run_spd2": run_spd2,
        "worst_step": worst_step,
        "worst_drop": worst_drop,
        "ori_samples": ori_samples,
    }


def _measure_p0_16_multi_jump_no_air_walk(frames: list[dict[str, Any]]) -> dict[str, Any]:
    """P0-G16: Holding W/Shift+W across repeated jumps must exit ground Walk/Run/Sprint loops at height > 15cm with normal GravityScale & ballistic vz."""
    if not frames:
        return {"n_jumps": 0, "max_air_h_cm": 0.0, "min_air_vz": 0.0, "gravity_ok": False, "med_dvz_dt": 0.0, "bad_air_walk": ["empty"], "bad_trav": ["empty"]}
    stand_bots = sorted(float(f["capsule"]["loc"][2]) - float(f["capsule"]["cap_hh"]) for f in frames[:min(10, len(frames))])
    floor_z = stand_bots[len(stand_bots) // 2] if stand_bots else 0.0
    n_jumps = 0
    in_air = False
    air_t0 = 0.0
    arc_peak_h = 0.0
    max_h = 0.0
    min_vz = 0.0
    bad_walk: list[str] = []
    bad_trav: list[str] = []
    grav_vals: list[float] = []
    dvz_dts: list[float] = []
    for f in frames:
        tf = float(f["t"])
        ast = f.get("anim_state") or {}
        if bool(ast.get("bDoingTraversal")) or bool(ast.get("bIsMantling")):
            bad_trav.append(f"t={round(tf,2)}")
        falling = bool(f["capsule"].get("bIsFalling"))
        h_above = (float(f["capsule"]["loc"][2]) - float(f["capsule"]["cap_hh"])) - floor_z
        max_h = max(max_h, h_above)
        if falling and not in_air:
            in_air = True
            air_t0 = tf
            arc_peak_h = h_above
        elif falling and in_air:
            arc_peak_h = max(arc_peak_h, h_above)
        elif (not falling) and in_air:
            in_air = False
            if arc_peak_h >= 20.0:
                n_jumps += 1
        if falling:
            min_vz = min(min_vz, float(f["capsule"]["vel"][2]))
            gs = f["capsule"].get("gravity_scale")
            if gs is not None:
                grav_vals.append(float(gs))
            # P0-23: Check from the VERY FIRST airborne frame (no >= 0.08s or h_above > 15cm delay)
            db_l = str(ast.get("active_db") or "").lower()
            seq_l = str(ast.get("active_seq") or "").lower()
            is_jump_clip = any(k in seq_l for k in ("jump", "fall", "land", "inair", "air"))
            is_ground_db = any(k in db_l for k in ("walk", "run", "sprint", "stride", "pivot", "start", "stop", "idle", "idles")) and ("jump" not in db_l and "air" not in db_l)
            is_ground_seq = bool(seq_l) and (not is_jump_clip) and any(k in seq_l for k in ("walk", "run", "sprint", "jog", "idle", "stop", "pivot", "turn"))
            if is_ground_db or is_ground_seq:
                bad_walk.append(f"t={round(tf,2)}(h={round(h_above,1)},db={db_l},seq={seq_l})")
    for a, b in zip(frames, frames[1:]):
        dt = float(b["t"]) - float(a["t"])
        if 0.004 <= dt <= 0.05 and bool(a["capsule"].get("bIsFalling")) and bool(b["capsule"].get("bIsFalling")):
            ha = (float(a["capsule"]["loc"][2]) - float(a["capsule"]["cap_hh"])) - floor_z
            hb = (float(b["capsule"]["loc"][2]) - float(b["capsule"]["cap_hh"])) - floor_z
            if ha > 15.0 and hb > 15.0:
                dvz_dts.append((float(b["capsule"]["vel"][2]) - float(a["capsule"]["vel"][2])) / dt)
    if in_air and arc_peak_h >= 20.0:
        n_jumps += 1
    dvz_dts.sort()
    med_dvz_dt = round(dvz_dts[len(dvz_dts) // 2], 1) if dvz_dts else 0.0
    grav_scale_ok = (not grav_vals) or all(0.85 <= g <= 1.25 for g in grav_vals)
    ballistic_ok = grav_scale_ok and (med_dvz_dt <= -600.0)
    return {
        "n_jumps": n_jumps,
        "max_air_h_cm": round(max_h, 2),
        "min_air_vz": round(min_vz, 1),
        "gravity_ok": ballistic_ok,
        "med_dvz_dt": med_dvz_dt,
        "bad_air_walk": bad_walk[:6],
        "bad_trav": bad_trav[:6],
    }


def _measure_p0_23_moving_jump_no_air_walk(frames: list[dict[str, Any]]) -> dict[str, Any]:
    """P0-23: Moving jumps (S07/S07c only; S10_SlideCancel excluded per P0-30) must emit Jump/InAir pose from the very first bIsFalling frame."""
    bad_air_walk: list[str] = []
    bad_trav: list[str] = []
    n_air = 0
    for f in frames:
        if not bool((f.get("capsule") or {}).get("bIsFalling")):
            continue
        n_air += 1
        tf = float(f.get("t", 0.0))
        ast = f.get("anim_state") or {}
        if bool(ast.get("bDoingTraversal")) or bool(ast.get("bIsMantling")):
            bad_trav.append(f"t={round(tf,3)}")
        db_l = str(ast.get("active_db") or "").lower()
        seq_l = str(ast.get("active_seq") or "").lower()
        is_jump_clip = any(k in seq_l for k in ("jump", "fall", "land", "inair", "air"))
        is_ground_db = any(k in db_l for k in ("walk", "run", "sprint", "stride", "pivot", "start", "stop", "idle", "idles")) and ("jump" not in db_l and "air" not in db_l)
        is_ground_seq = bool(seq_l) and (not is_jump_clip) and any(k in seq_l for k in ("walk", "run", "sprint", "jog", "idle", "stop", "pivot", "turn"))
        if is_ground_db or is_ground_seq:
            bad_air_walk.append(f"t={round(tf,3)}(db={db_l},seq={seq_l})")
    return {
        "had_air": n_air > 0,
        "n_air_frames": n_air,
        "bad_air_walk": bad_air_walk[:6],
        "bad_trav": bad_trav[:6],
    }


def _foot_world_yaw_deg(f: dict[str, Any], side: str) -> float | None:
    bw = f.get("bones_world") or {}
    ft, bl = bw.get(f"foot_{side}"), bw.get(f"ball_{side}")
    if ft and bl and math.hypot(bl[0] - ft[0], bl[1] - ft[1]) >= 1.0:
        return math.degrees(math.atan2(bl[1] - ft[1], bl[0] - ft[0]))
    bc = f.get("bones_comp") or {}
    q = (bc.get(f"foot_{side}") or {}).get("rot_quat")
    if q:
        v = quat_rot_vec(q, [1.0, 0.0, 0.0])
        if math.hypot(v[0], v[1]) >= 0.1:
            return wrap_deg(float(f["capsule"]["rot"][1]) + math.degrees(math.atan2(v[1], v[0])))
    return None


def _measure_p0_17_als_turnip_footlock_symmetry(frames: list[dict[str, Any]]) -> dict[str, Any]:
    """P0-G17: ALS TurnInPlace FootLock release & ankle yaw symmetry across BOTH Turn 1 (+90) and Turn 2 (-180)."""
    if not frames:
        return {"end_z_diff_cm": 999.0, "max_foot_step_deg": 999.0, "turn1": {}, "turn2": {}, "turns_ok": False, "worst": "empty"}
    dur = float(frames[-1]["t"])

    def _accum_signed_yaw_delta(i0: int, i1: int, getter: Any) -> float | None:
        prev = getter(frames[i0])
        if prev is None:
            return None
        total = 0.0
        for idx in range(i0 + 1, i1 + 1):
            cur = getter(frames[idx])
            if cur is None:
                continue
            total += wrap_deg(float(cur) - float(prev))
            prev = cur
        return total

    def _turn_stats(t0_ref: float, t_settle_0: float, t_settle_1: float) -> dict[str, Any]:
        pre_idxs = [i for i, f in enumerate(frames) if t0_ref - 0.20 <= float(f["t"]) <= t0_ref]
        set_idxs = [i for i, f in enumerate(frames) if t_settle_0 <= float(f["t"]) <= t_settle_1]
        i0 = pre_idxs[-1] if pre_idxs else 0
        i1 = set_idxs[-1] if set_idxs else (len(frames) - 1)
        if i1 < i0:
            i1 = i0
        f_end = frames[i1]
        exp_turn = _accum_signed_yaw_delta(i0, i1, lambda f: float(f["capsule"]["rot"][1]))
        if exp_turn is None:
            exp_turn = 0.0
        d_l_v = _accum_signed_yaw_delta(i0, i1, lambda f: _foot_world_yaw_deg(f, "l"))
        d_r_v = _accum_signed_yaw_delta(i0, i1, lambda f: _foot_world_yaw_deg(f, "r"))
        d_l = d_l_v if d_l_v is not None else 999.0
        d_r = d_r_v if d_r_v is not None else 999.0
        err_l = round(abs(d_l - exp_turn), 2) if d_l_v is not None else 999.0
        err_r = round(abs(d_r - exp_turn), 2) if d_r_v is not None else 999.0
        lr_delta_diff = round(abs(d_l - d_r), 2) if (d_l_v is not None and d_r_v is not None) else 999.0
        flk_l = (f_end.get("anim_state") or {}).get("foot_lock_l")
        flk_r = (f_end.get("anim_state") or {}).get("foot_lock_r")
        lock_ok = (flk_l is None or float(flk_l) >= 0.85) and (flk_r is None or float(flk_r) >= 0.85)
        ok = (err_l <= 12.0 and err_r <= 12.0 and lr_delta_diff <= 18.0 and lock_ok)
        return {"ok": ok, "exp": round(exp_turn, 1), "d_l": round(d_l, 1), "d_r": round(d_r, 1), "err_l": err_l, "err_r": err_r, "lr_diff": lr_delta_diff, "flk": (flk_l, flk_r)}

    t1 = _turn_stats(0.18, 2.68, 2.90)
    t2 = _turn_stats(2.88, max(3.60, dur - 0.35), dur)
    tail = [f for f in frames if float(f["t"]) >= dur - 0.35] or frames[-3:]
    z_diffs = [
        abs(float(f["bones_comp"]["foot_l"]["loc"][2]) - float(f["bones_comp"]["foot_r"]["loc"][2]))
        for f in tail
        if "foot_l" in (f.get("bones_comp") or {}) and "foot_r" in (f.get("bones_comp") or {})
    ]
    max_step = 0.0
    worst = ""
    for a, b in zip(frames, frames[1:]):
        dt = float(b["t"]) - float(a["t"])
        if not (0.004 <= dt <= 0.05):
            continue
        bca, bcb = a.get("bones_comp") or {}, b.get("bones_comp") or {}
        for bn in ("foot_l", "foot_r", "calf_l", "calf_r"):
            qa, qb = (bca.get(bn) or {}).get("rot_quat"), (bcb.get(bn) or {}).get("rot_quat")
            if qa and qb:
                ang = quat_angle_deg(qa, qb)
                if ang > max_step:
                    max_step = ang
                    worst = f"{bn}@{round(float(b['t']),2)}s"
    return {
        "end_z_diff_cm": round(max(z_diffs), 2) if z_diffs else 999.0,
        "max_foot_step_deg": round(max_step, 2),
        "turn1": t1,
        "turn2": t2,
        "turns_ok": bool(t1["ok"] and t2["ok"]),
        "worst": worst,
    }


def _measure_p0_18_als_mantle_xy_z_coupling(
    fa: list[dict[str, Any]],
    fb: list[dict[str, Any]],
    obs_a: dict[str, Any],
    obs_b: dict[str, Any],
) -> dict[str, Any]:
    """P0-G18: ALS 2m Mantle XY ledge closure vs Z lift curve (flag early vertical-only float away from wall)."""
    def _curve(fs: list[dict[str, Any]], obs: dict[str, Any]) -> list[tuple[float, float]]:
        if not fs:
            return []
        axis_i = 0 if str(obs.get("axis") or "x") == "x" else 1
        aabb = obs.get("aabb") or {}
        front_edge = float((aabb.get("min") or [0.0, 0.0, 0.0])[axis_i])
        z0 = float(fs[0]["capsule"]["loc"][2])
        top_tgt = float(obs.get("top_z") or 200.0) + float(fs[-1]["capsule"]["cap_hh"])
        span_z = max(50.0, top_tgt - z0)
        pts: list[tuple[float, float]] = []
        for f in fs:
            ast = f.get("anim_state") or {}
            in_m = bool(ast.get("bIsMantling")) or ("mantle" in str(ast.get("active_montage") or "").lower())
            pz = (float(f["capsule"]["loc"][2]) - z0) / span_z
            if in_m or (0.10 <= pz <= 0.80):
                xy_rem = front_edge - float(f["capsule"]["loc"][axis_i])
                pts.append((pz, xy_rem))
        return pts

    ca = _curve(fa, obs_a)
    cb = _curve(fb, obs_b)
    if len(ca) < 3 or len(cb) < 3:
        return {"detected": False, "xy_lag_max_cm": 999.0, "xy_lag_rms_cm": 999.0, "n": 0}
    lags: list[float] = []
    for pz_b, rem_b in cb:
        if not (0.15 <= pz_b <= 0.65):
            continue
        pa_near = min(ca, key=lambda item: abs(item[0] - pz_b))
        if abs(pa_near[0] - pz_b) <= 0.12:
            lags.append(rem_b - pa_near[1])
    if not lags:
        return {"detected": False, "xy_lag_max_cm": 999.0, "xy_lag_rms_cm": 999.0, "n": 0}
    return {
        "detected": True,
        "xy_lag_max_cm": round(max(lags, key=abs), 2),
        "xy_lag_rms_cm": rmse(lags),
        "n": len(lags),
    }


def _compute_segment_aligned_bone_metrics(
    fa: list[dict[str, Any]],
    fb: list[dict[str, Any]],
    sid: str,
    meta: dict[str, Any],
    key_bones: list[str],
    dt: float = 0.033,
) -> dict[str, Any]:
    """SPEC.md §7.2.0 Clause 3: Sub-phase start/stop/turn/pivot-onset aligned bone parity for S03 & S04."""
    segs: list[tuple[float, float]] = []
    if sid.startswith("S03_"):
        for w in list(meta.get("walk_windows") or []) + list(meta.get("run_windows") or []):
            t0 = float(w["t_move_start"])
            t1 = float(w["t_move_end"])
            t2 = float(w["t_stop_end"])
            segs.append((t0, min(t1, t0 + 0.40)))
            segs.append((max(t0, t1 - 0.05), t2))
    elif sid.startswith("S04_"):
        segs = [
            (0.05, 0.55),
            (1.75, 2.45),
            (3.28, 4.15),
            (4.18, 4.95),
        ]
    if not segs:
        return compute_paired_frame_metrics(fa, fb, key_bones=key_bones, dt=dt)

    all_bones = sorted(set((fa[0].get("bones_comp") or {}).keys()) & set((fb[0].get("bones_comp") or {}).keys())) if (fa and fb) else list(key_bones)
    k_pos_comp: list[float] = []
    k_pos_world: list[float] = []
    k_rot_comp: list[float] = []
    a_pos_comp: list[float] = []
    a_rot_comp: list[float] = []
    n_seg_frames = 0
    for s0, s1 in segs:
        sa = [dict(f, t=round(float(f["t"]) - s0, 4)) for f in fa if s0 <= float(f["t"]) <= s1]
        sb = [dict(f, t=round(float(f["t"]) - s0, 4)) for f in fb if s0 <= float(f["t"]) <= s1]
        if len(sa) < 3 or len(sb) < 3:
            continue
        ga = resample_frames(sa, dt=dt, t_max=min(sa[-1]["t"], sb[-1]["t"]))
        gb = resample_frames(sb, dt=dt, t_max=min(sa[-1]["t"], sb[-1]["t"]))
        n = min(len(ga), len(gb))
        if n == 0:
            continue
        n_seg_frames += n
        a0_yaw = ga[0]["capsule"]["rot"][1]
        b0_yaw = gb[0]["capsule"]["rot"][1]
        a0_w = ga[0].get("bones_world", {})
        b0_w = gb[0].get("bones_world", {})
        for k in range(n):
            bca, bcb = ga[k]["bones_comp"], gb[k]["bones_comp"]
            bwa, bwb = ga[k]["bones_world"], gb[k]["bones_world"]
            for b in all_bones:
                if b in bca and b in bcb:
                    d_p = vec3_dist(bcb[b]["loc"], bca[b]["loc"])
                    d_r = quat_angle_deg(bcb[b]["rot_quat"], bca[b]["rot_quat"])
                    a_pos_comp.append(d_p)
                    a_rot_comp.append(d_r)
                    if b in key_bones:
                        k_pos_comp.append(d_p)
                        k_rot_comp.append(d_r)
                if b in key_bones and b in bwa and b in bwb and b in a0_w and b in b0_w:
                    pa = vec3_sub(bwa[b], a0_w[b])
                    pb = vec3_sub(bwb[b], b0_w[b])
                    pax, pay = rot_xy_deg(pa[0], pa[1], -a0_yaw)
                    pbx, pby = rot_xy_deg(pb[0], pb[1], -b0_yaw)
                    k_pos_world.append(vec3_dist([pbx, pby, pb[2]], [pax, pay, pa[2]]))
    return {
        "n_seg_frames": n_seg_frames,
        "key_bones_pos_comp_rmse_cm": rmse(k_pos_comp) if k_pos_comp else 999.0,
        "key_bones_pos_comp_p99_cm": percentile(k_pos_comp, 0.99) if k_pos_comp else 999.0,
        "key_bones_pos_world_rmse_cm": rmse(k_pos_world) if k_pos_world else 999.0,
        "key_bones_rot_comp_rmse_deg": rmse(k_rot_comp) if k_rot_comp else 999.0,
        "all_bones_pos_comp_rmse_cm": rmse(a_pos_comp) if a_pos_comp else 999.0,
        "all_bones_pos_comp_p99_cm": percentile(a_pos_comp, 0.99) if a_pos_comp else 999.0,
        "all_bones_rot_comp_rmse_deg": rmse(a_rot_comp) if a_rot_comp else 999.0,
    }


def _measure_s12_onset_aligned_metrics(
    fa: list[dict[str, Any]],
    fb: list[dict[str, Any]],
    meta: dict[str, Any],
    key_bones: list[str],
    dt: float = 0.033,
) -> dict[str, Any]:
    """SPEC.md §7.2.0 Clause 4: Mask Chaos Ragdoll frames from cap_traj/anim_mismatch and onset-align GetUp."""
    def _is_rg(f: dict[str, Any]) -> bool:
        ast = f.get("anim_state") or {}
        return bool(ast.get("bIsRagdoll") or ast.get("bIsRagdolling"))

    def _is_gu(f: dict[str, Any]) -> bool:
        ast = f.get("anim_state") or {}
        return bool(ast.get("bIsGettingUp")) or ("getup" in str(ast.get("active_montage") or "").lower())

    phase_bounds = [(0.0, 4.55), (4.55, 9.50)]
    gu_pos_all: list[float] = []
    gu_rot_all: list[float] = []
    po_pos_all: list[float] = []
    po_rot_all: list[float] = []
    cap_xy_all: list[float] = []
    cap_z_all: list[float] = []
    fam_mismatches = 0
    fam_comparable = 0

    all_bones = sorted(set((fa[0].get("bones_comp") or {}).keys()) & set((fb[0].get("bones_comp") or {}).keys())) if (fa and fb) else list(key_bones)
    post_wins = meta.get("post_wins") or [(4.00, 4.45), (8.40, 8.90)]

    for idx_p, (pb0, pb1) in enumerate(phase_bounds):
        pa_fs = [f for f in fa if pb0 <= float(f["t"]) < pb1]
        pb_fs = [f for f in fb if pb0 <= float(f["t"]) < pb1]

        # Non-ragdoll anim family + capsule Z/XY on deterministic pre-ragdoll and post-GetUp segments
        non_rg_a = [dict(f, t=round(float(f["t"]) - pb0, 4)) for f in pa_fs if not _is_rg(f)]
        non_rg_b = [dict(f, t=round(float(f["t"]) - pb0, 4)) for f in pb_fs if not _is_rg(f)]
        if non_rg_a and non_rg_b:
            t_m = min(non_rg_a[-1]["t"], non_rg_b[-1]["t"])
            ga = resample_frames(non_rg_a, dt=dt, t_max=t_m)
            gb = resample_frames(non_rg_b, dt=dt, t_max=t_m)
            nn = min(len(ga), len(gb))
            fams_a = [_anim_family(x["anim_state"]) for x in ga[:nn]]
            fams_b = [_anim_family(x["anim_state"]) for x in gb[:nn]]
            for k in range(nn):
                if fams_a[k] == "NONE" and fams_b[k] == "NONE":
                    continue
                fam_comparable += 1
                lo, hi = max(0, k - 2), min(nn - 1, k + 2)
                if not any(fams_b[j] == fams_a[k] for j in range(lo, hi + 1)):
                    fam_mismatches += 1
                cap_z_all.append(abs(float(gb[k]["capsule"]["loc"][2]) - float(ga[k]["capsule"]["loc"][2])))

        # Pre-ragdoll capsule XY (t_rel < 0.55s in phase)
        pre_a = [dict(f, t=round(float(f["t"]) - pb0, 4)) for f in pa_fs if float(f["t"]) - pb0 <= 0.52 and not _is_rg(f)]
        pre_b = [dict(f, t=round(float(f["t"]) - pb0, 4)) for f in pb_fs if float(f["t"]) - pb0 <= 0.52 and not _is_rg(f)]
        if pre_a and pre_b:
            pm_pre = compute_paired_frame_metrics(pre_a, pre_b, key_bones=key_bones, dt=dt)
            if pm_pre.get("n_frames", 0) > 0:
                cap_xy_all.append(pm_pre["e_cap_xy_rmse_cm"])

        # Per-phase t_getup_onset alignment
        ta_gu = next((float(f["t"]) for f in pa_fs if _is_gu(f)), None)
        tb_gu = next((float(f["t"]) for f in pb_fs if _is_gu(f)), None)
        if ta_gu is not None and tb_gu is not None:
            fa_gu = [dict(f, t=round(float(f["t"]) - ta_gu, 4)) for f in pa_fs if ta_gu <= float(f["t"]) <= ta_gu + 1.35]
            fb_gu = [dict(f, t=round(float(f["t"]) - tb_gu, 4)) for f in pb_fs if tb_gu <= float(f["t"]) <= tb_gu + 1.35]
            if fa_gu and fb_gu:
                t_m = min(fa_gu[-1]["t"], fb_gu[-1]["t"])
                ga = resample_frames(fa_gu, dt=dt, t_max=t_m)
                gb = resample_frames(fb_gu, dt=dt, t_max=t_m)
                for k in range(min(len(ga), len(gb))):
                    for b in all_bones:
                        if b in ga[k]["bones_comp"] and b in gb[k]["bones_comp"]:
                            gu_pos_all.append(vec3_dist(gb[k]["bones_comp"][b]["loc"], ga[k]["bones_comp"][b]["loc"]))
                            gu_rot_all.append(quat_angle_deg(gb[k]["bones_comp"][b]["rot_quat"], ga[k]["bones_comp"][b]["rot_quat"]))

        # Post-GetUp standing recovery
        if idx_p < len(post_wins):
            pw0, pw1 = post_wins[idx_p]
            fa_po = [dict(f, t=round(float(f["t"]) - pw0, 4)) for f in fa if pw0 <= float(f["t"]) <= pw1 and not _is_rg(f)]
            fb_po = [dict(f, t=round(float(f["t"]) - pw0, 4)) for f in fb if pw0 <= float(f["t"]) <= pw1 and not _is_rg(f)]
            if fa_po and fb_po:
                pm_po = compute_paired_frame_metrics(fa_po, fb_po, key_bones=key_bones, dt=dt)
                if pm_po.get("n_frames", 0) > 0:
                    cap_xy_all.append(pm_po["e_cap_xy_rmse_cm"])
                    t_m = min(fa_po[-1]["t"], fb_po[-1]["t"])
                    ga = resample_frames(fa_po, dt=dt, t_max=t_m)
                    gb = resample_frames(fb_po, dt=dt, t_max=t_m)
                    for k in range(min(len(ga), len(gb))):
                        for b in all_bones:
                            if b in ga[k]["bones_comp"] and b in gb[k]["bones_comp"]:
                                po_pos_all.append(vec3_dist(gb[k]["bones_comp"][b]["loc"], ga[k]["bones_comp"][b]["loc"]))
                                po_rot_all.append(quat_angle_deg(gb[k]["bones_comp"][b]["rot_quat"], ga[k]["bones_comp"][b]["rot_quat"]))

    return {
        "gu_pos_rmse_cm": rmse(gu_pos_all) if gu_pos_all else 999.0,
        "gu_rot_rmse_deg": rmse(gu_rot_all) if gu_rot_all else 999.0,
        "post_pos_rmse_cm": rmse(po_pos_all) if po_pos_all else 999.0,
        "post_rot_rmse_deg": rmse(po_rot_all) if po_rot_all else 999.0,
        "non_rg_cap_xy_rmse_cm": rmse(cap_xy_all) if cap_xy_all else 0.0,
        "non_rg_cap_z_rmse_cm": rmse(cap_z_all) if cap_z_all else 0.0,
        "non_rg_anim_mismatch_rate": round(fam_mismatches / fam_comparable, 3) if fam_comparable else 0.0,
    }


S12_SMOOTH_BONES: tuple[str, ...] = (
    "pelvis", "spine_01", "spine_02", "spine_03", "head",
    "thigh_l", "thigh_r", "calf_l", "calf_r", "foot_l", "foot_r",
    "upperarm_l", "upperarm_r", "lowerarm_l", "lowerarm_r", "hand_l", "hand_r",
)


P0_21_LOCO_BONES: tuple[str, ...] = (
    "pelvis", "thigh_l", "thigh_r", "calf_l", "calf_r", "hand_l", "hand_r",
)
P0_21_S11_UPPER_BONES: tuple[str, ...] = (
    "hand_l", "hand_r", "upperarm_l", "upperarm_r",
)


def _measure_p0_21_alsgasp_no_idle_freeze(
    sid: str,
    frames: list[dict[str, Any]],
    checks: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """P0-21: Assert Human_ALS-GASP never freezes in *Idle* DBs/clips across locomotion, jump, traversal, slide, or S11 upper limbs."""
    is_s11 = sid.startswith("S11_")
    is_loco_action = sid.startswith((
        "S03_", "S03b_", "S04_", "S07_", "S07c_",
        "S08", "S09a_", "S09b_", "S10_Slide_Under", "S10_SlideCancel", "S10b_",
    ))
    if not (is_s11 or is_loco_action):
        return None

    def _max_bone_rot_span(bn: str) -> float:
        qs = [
            (f.get("bones_comp") or {}).get(bn, {}).get("rot_quat")
            for f in frames
            if (f.get("bones_comp") or {}).get(bn, {}).get("rot_quat")
        ]
        if len(qs) < 2:
            return 0.0
        sub = qs[::max(1, len(qs) // 48)]
        if sub[-1] is not qs[-1]:
            sub.append(qs[-1])
        mx = 0.0
        for i in range(len(sub)):
            for j in range(i + 1, len(sub)):
                d = quat_angle_deg(sub[i], sub[j])
                if d > mx:
                    mx = d
        return round(mx, 1)

    if is_s11:
        spans = {bn: _max_bone_rot_span(bn) for bn in P0_21_S11_UPPER_BONES}
        min_span = min(spans.values(), default=0.0)
        chk_map = {c["check"]: bool(c["pass"]) for c in checks}
        ov_ok = chk_map.get("overlay_cycled_ge_3", False)
        prop_ok = chk_map.get("s11_held_prop_attached", False)
        leg_iso_ok = chk_map.get("crouch_aim_leg_isolation_lt_1deg", False)
        passed = bool(min_span >= 20.0 and ov_ok and prop_ok)
        return {
            "check": "gate_p0_g21_alsgasp_no_idle_freeze",
            "pass": passed,
            "detail": f"s11_upper_min_span={min_span}deg(>=20) ov_ok={ov_ok} prop_ok={prop_ok} leg_iso={leg_iso_ok} spans={spans}",
        }

    dbs = sorted({str((f.get("anim_state") or {}).get("active_db") or "") for f in frames if (f.get("anim_state") or {}).get("active_db")})
    seqs = sorted({str((f.get("anim_state") or {}).get("active_seq") or "") for f in frames if (f.get("anim_state") or {}).get("active_seq")})
    mtgs = sorted({str((f.get("anim_state") or {}).get("active_montage") or "") for f in frames if (f.get("anim_state") or {}).get("active_montage")})
    non_idle_dbs = [d for d in dbs if "idle" not in d.lower()]
    non_idle_seqs = [q for q in seqs if "idle" not in q.lower()]
    non_idle_mtgs = [m for m in mtgs if "idle" not in m.lower()]
    if sid.startswith(("S08", "S09")):
        non_idle_ok = bool(non_idle_dbs or non_idle_seqs) and bool(non_idle_mtgs)
    else:
        non_idle_ok = bool(non_idle_dbs or non_idle_seqs or non_idle_mtgs)
    spans = {bn: _max_bone_rot_span(bn) for bn in P0_21_LOCO_BONES}
    min_span = min(spans.values(), default=0.0)
    passed = bool(non_idle_ok and min_span >= 20.0)
    return {
        "check": "gate_p0_g21_alsgasp_no_idle_freeze",
        "pass": passed,
        "detail": f"non_idle={non_idle_ok} min_span={min_span}deg(>=20) non_idle_dbs={non_idle_dbs[:4]} mtgs={non_idle_mtgs[:2]} spans={spans}",
    }


def _measure_p0_22_s12_getup_smoothness(frames: list[dict[str, Any]], meta: dict[str, Any]) -> dict[str, Any]:
    """P0-22: Measure post-ragdoll -> first 0.5s GetUp bone/pelvis rotation jump & angular velocity on canonical 30Hz (dt=0.033s) grid."""
    def _is_gu(f: dict[str, Any]) -> bool:
        ast = f.get("anim_state") or {}
        return bool(ast.get("bIsGettingUp")) or ("getup" in str(ast.get("active_montage") or "").lower())

    dt_canon = 0.033
    q_mesh_rel = euler_deg_to_quat(0.0, -90.0, 0.0)
    gu_wins = meta.get("getup_wins") or [(2.20, 3.95), (6.90, 8.35)]
    phase_bounds = [(0.0, 4.55), (4.55, 9.50)]
    phases: list[dict[str, Any]] = []
    for idx_p, (pb0, pb1) in enumerate(phase_bounds):
        gw0 = float(gu_wins[idx_p][0]) if idx_p < len(gu_wins) else (2.20 if idx_p == 0 else 6.90)
        pfs = [f for f in frames if pb0 <= float(f.get("t", 0.0)) < pb1]
        i_gu = next((i for i, f in enumerate(pfs) if float(f.get("t", 0.0)) >= gw0 - 0.15 and _is_gu(f)), None)
        if i_gu is None:
            phases.append({
                "phase": idx_p, "detected": False, "t_gu": None, "mtg": "", "n": 0,
                "max_bone_step_deg": 999.0, "worst_b": "missing",
                "pel_comp_max_deg": 999.0, "pel_world_max_deg": 999.0, "pel_max_deg": 999.0,
                "vel_peak_deg_s": 9999.0, "vel_rms_deg_s": 9999.0,
                "pel_jerk_rms_deg": 999.0, "all_jerk_rms_deg": 999.0, "cap_yaw_max_deg": 999.0,
            })
            continue
        t_gu = float(pfs[i_gu]["t"])
        t0_w = max(pb0, t_gu - 0.05)
        t1_w = t_gu + 0.50
        raw_win: list[dict[str, Any]] = []
        for f in pfs:
            tf = float(f["t"])
            if t0_w - 0.025 <= tf <= t1_w + 0.025:
                fc = dict(f)
                fc["t"] = tf - t0_w
                raw_win.append(fc)
        win = resample_frames(raw_win, dt=dt_canon, t_max=max(dt_canon, t1_w - t0_w))
        max_step = 0.0
        worst_b = ""
        pel_comp_steps: list[float] = []
        pel_world_steps: list[float] = []
        all_vels: list[float] = []
        all_jerks: list[float] = []
        pel_jerks: list[float] = []
        for b in S12_SMOOTH_BONES:
            steps: list[float] = []
            w_steps: list[float] = []
            for a, c in zip(win, win[1:]):
                qa = (a.get("bones_comp") or {}).get(b, {}).get("rot_quat")
                qb = (c.get("bones_comp") or {}).get(b, {}).get("rot_quat")
                if qa and qb:
                    ang = quat_angle_deg(qa, qb)
                    steps.append(ang)
                    all_vels.append(ang / dt_canon)
                    if ang > max_step:
                        max_step = ang
                        worst_b = f"{b}@{round(t0_w + float(c['t']), 3)}s"
                    if b == "pelvis":
                        qca = euler_deg_to_quat(*a["capsule"]["rot"])
                        qcb = euler_deg_to_quat(*c["capsule"]["rot"])
                        qwa = quat_mul(quat_mul(qca, q_mesh_rel), qa)
                        qwb = quat_mul(quat_mul(qcb, q_mesh_rel), qb)
                        wang = quat_angle_deg(qwa, qwb)
                        w_steps.append(wang)
                        all_vels.append(wang / dt_canon)
            if b == "pelvis":
                pel_comp_steps = steps
                pel_world_steps = w_steps
            for s1, s2 in zip(steps, steps[1:]):
                d2 = abs(s2 - s1)
                all_jerks.append(d2)
                if b == "pelvis":
                    pel_jerks.append(d2)
        pel_comp_max = round(max(pel_comp_steps, default=0.0), 2)
        pel_world_max = round(max(pel_world_steps, default=0.0), 2)
        pel_max = round(max(pel_comp_max, pel_world_max), 2)
        yaw_steps = [angle_diff_deg(c["capsule"]["rot"][1], a["capsule"]["rot"][1]) for a, c in zip(win, win[1:])]
        phases.append({
            "phase": idx_p,
            "detected": len(win) >= 6,
            "t_gu": round(t_gu, 3),
            "mtg": str((pfs[i_gu].get("anim_state") or {}).get("active_montage") or ""),
            "n": len(win),
            "max_bone_step_deg": round(max_step, 2),
            "worst_b": worst_b,
            "pel_comp_max_deg": pel_comp_max,
            "pel_world_max_deg": pel_world_max,
            "pel_max_deg": pel_max,
            "vel_peak_deg_s": round(max(all_vels, default=0.0), 1),
            "vel_rms_deg_s": round(rmse(all_vels), 1) if all_vels else 0.0,
            "pel_jerk_rms_deg": rmse(pel_jerks) if pel_jerks else 0.0,
            "all_jerk_rms_deg": rmse(all_jerks) if all_jerks else 0.0,
            "cap_yaw_max_deg": round(max(yaw_steps, default=0.0), 2),
        })
    return {
        "both_detected": all(p["detected"] for p in phases),
        "phases": phases,
        "max_bone_step_deg": round(max((p["max_bone_step_deg"] for p in phases), default=999.0), 2),
        "pel_comp_max_deg": round(max((p["pel_comp_max_deg"] for p in phases), default=999.0), 2),
        "pel_world_max_deg": round(max((p["pel_world_max_deg"] for p in phases), default=999.0), 2),
        "pel_max_deg": round(max((p["pel_max_deg"] for p in phases), default=999.0), 2),
        "vel_peak_deg_s": round(max((p["vel_peak_deg_s"] for p in phases), default=9999.0), 1),
        "vel_rms_deg_s": round(max((p["vel_rms_deg_s"] for p in phases), default=9999.0), 1),
        "pel_jerk_rms_deg": round(max((p["pel_jerk_rms_deg"] for p in phases), default=999.0), 3),
        "all_jerk_rms_deg": round(max((p["all_jerk_rms_deg"] for p in phases), default=999.0), 3),
        "cap_yaw_max_deg": round(max((p["cap_yaw_max_deg"] for p in phases), default=999.0), 2),
    }


def _extract_slide_runs_pose_stats(frames: list[dict[str, Any]], scen: dict[str, Any]) -> dict[str, Any]:
    """SPEC.md P0-24: Extract per-subphase steady-state frame-invariant pelvis pitch/coronal, spine twist, leg flexion, and local ramp clearances."""
    sid = str((scen or {}).get("id") or "")
    is_slope = sid.startswith("S10b_")
    ramp_pts = _extract_ground_ramp_pts(frames) if is_slope else []
    runs: list[list[dict[str, Any]]] = []
    cur: list[dict[str, Any]] = []
    for f in frames:
        ast = f.get("anim_state") or {}
        cap = f.get("capsule") or {}
        is_sl = bool(ast.get("bIsSliding")) or float(cap.get("cap_hh", 99.0)) < 75.0 or ("sliding" in str(cap.get("movement_mode") or "").lower())
        if is_sl and not bool(cap.get("bIsFalling")):
            cur.append(f)
        else:
            if len(cur) >= 4:
                runs.append(cur)
            cur = []
    if len(cur) >= 4:
        runs.append(cur)

    run_stats: list[dict[str, Any]] = []
    min_foot_local = 999.0
    min_hand_local = 999.0
    worst_foot = ""
    worst_hand = ""
    for idx_r, r in enumerate(runs):
        t0, t1 = float(r[0]["t"]), float(r[-1]["t"])
        steady = [f for f in r if t0 + 0.20 <= float(f["t"]) <= t1 - 0.10]
        if len(steady) < 3:
            steady = r
        cor_vals: list[float] = []
        sag_vals: list[float] = []
        sp_rel_qs: list[list[float]] = []
        th_l_ang: list[float] = []
        th_r_ang: list[float] = []
        cf_l_ang: list[float] = []
        cf_r_ang: list[float] = []
        leg_locs: dict[str, list[list[float]]] = {bn: [] for bn in ("thigh_l", "thigh_r", "calf_l", "calf_r", "foot_l", "foot_r")}
        for f in steady:
            bc = f.get("bones_comp") or {}
            pq = (bc.get("pelvis") or {}).get("rot_quat")
            if not pq:
                continue
            ax = quat_rot_vec(pq, [1.0, 0.0, 0.0])
            cor_vals.append(math.degrees(math.atan2(ax[0], max(1e-5, math.hypot(ax[1], ax[2])))))
            sag_vals.append(math.degrees(math.atan2(ax[2], -ax[1])))
            sq = (bc.get("spine_03") or {}).get("rot_quat")
            if sq:
                sp_rel_qs.append(quat_mul(quat_conj(pq), sq))
            for bn in leg_locs:
                loc_b = (bc.get(bn) or {}).get("loc")
                if loc_b:
                    leg_locs[bn].append(loc_b)
            if "thigh_l" in bc:
                th_l_ang.append(quat_angle_deg(pq, bc["thigh_l"]["rot_quat"]))
            if "thigh_r" in bc:
                th_r_ang.append(quat_angle_deg(pq, bc["thigh_r"]["rot_quat"]))
            if "thigh_l" in bc and "calf_l" in bc:
                cf_l_ang.append(quat_angle_deg(bc["thigh_l"]["rot_quat"], bc["calf_l"]["rot_quat"]))
            if "thigh_r" in bc and "calf_r" in bc:
                cf_r_ang.append(quat_angle_deg(bc["thigh_r"]["rot_quat"], bc["calf_r"]["rot_quat"]))
        for f in r:
            cap = f.get("capsule") or {}
            cl = cap["loc"]
            fz_cap = float(cl[2]) - float(cap["cap_hh"])
            bw = f.get("bones_world") or {}
            for bn in ("foot_l", "foot_r"):
                if bn in bw:
                    p = bw[bn]
                    if is_slope:
                        up_dir, tan_a = _local_ramp_grad_at_xy(ramp_pts, 0.5 * (float(cl[0]) + float(p[0])), 0.5 * (float(cl[1]) + float(p[1])))
                        fz_loc = fz_cap + ((float(p[0]) - float(cl[0])) * up_dir[0] + (float(p[1]) - float(cl[1])) * up_dir[1]) * tan_a
                    else:
                        fz_loc = fz_cap
                    rel = float(p[2]) - fz_loc
                    if rel < min_foot_local:
                        min_foot_local = rel
                        worst_foot = f"{bn}@{round(float(f['t']), 2)}s"
            for bn in ("hand_l", "hand_r"):
                if bn in bw:
                    p = bw[bn]
                    if is_slope:
                        up_dir, tan_a = _local_ramp_grad_at_xy(ramp_pts, 0.5 * (float(cl[0]) + float(p[0])), 0.5 * (float(cl[1]) + float(p[1])))
                        fz_loc = fz_cap + ((float(p[0]) - float(cl[0])) * up_dir[0] + (float(p[1]) - float(cl[1])) * up_dir[1]) * tan_a
                    else:
                        fz_loc = fz_cap
                    rel = float(p[2]) - fz_loc
                    if rel < min_hand_local:
                        min_hand_local = rel
                        worst_hand = f"{bn}@{round(float(f['t']), 2)}s"
        if not cor_vals:
            continue
        dz = float(r[-1]["capsule"]["loc"][2]) - float(r[0]["capsule"]["loc"][2])
        dir_tag = "uphill" if (is_slope and (dz > 12.0 or (abs(dz) <= 12.0 and t0 < 2.25))) else ("downhill" if is_slope else "flat")
        mean_locs = {
            bn: [sum(v[k] for v in vs) / len(vs) for k in range(3)]
            for bn, vs in leg_locs.items()
            if vs
        }
        run_stats.append({
            "idx": idx_r,
            "dir": dir_tag,
            "t0": round(t0, 2),
            "t1": round(t1, 2),
            "n_steady": len(cor_vals),
            "cor_mean": round(sum(cor_vals) / len(cor_vals), 2),
            "cor_vals": cor_vals,
            "cor_drift": round(max(cor_vals) - min(cor_vals), 2),
            "sag_mean": round(sum(sag_vals) / len(sag_vals), 2),
            "q_sp_rel_mid": sp_rel_qs[len(sp_rel_qs) // 2] if sp_rel_qs else None,
            "th_l": round(sum(th_l_ang) / len(th_l_ang), 2) if th_l_ang else None,
            "th_r": round(sum(th_r_ang) / len(th_r_ang), 2) if th_r_ang else None,
            "cf_l": round(sum(cf_l_ang) / len(cf_l_ang), 2) if cf_l_ang else None,
            "cf_r": round(sum(cf_r_ang) / len(cf_r_ang), 2) if cf_r_ang else None,
            "leg_locs_mean": mean_locs,
        })
    return {
        "detected": bool(run_stats),
        "is_slope": is_slope,
        "runs": run_stats,
        "min_foot_local_cm": round(min_foot_local, 2) if min_foot_local < 900.0 else -999.0,
        "min_hand_local_cm": round(min_hand_local, 2) if min_hand_local < 900.0 else -999.0,
        "worst_foot": worst_foot,
        "worst_hand": worst_hand,
    }


def _evaluate_p0_24_standalone(frames: list[dict[str, Any]], scen: dict[str, Any]) -> dict[str, Any]:
    st = _extract_slide_runs_pose_stats(frames, scen)
    sid = str((scen or {}).get("id") or "")
    runs = st["runs"]
    is_slope = st["is_slope"]
    req_runs = 2 if is_slope else 1
    cor_ok = bool(runs) and all(abs(r["cor_mean"]) <= 12.0 for r in runs)
    clr_ok = st["min_foot_local_cm"] >= -1.5 and st["min_hand_local_cm"] >= -1.0
    slope_ok = True
    slope_det = ""
    if is_slope:
        up_r = next((r for r in runs if r["dir"] == "uphill"), None)
        dn_r = next((r for r in runs if r["dir"] == "downhill"), None)
        is_30 = sid.startswith("S10b_30deg")
        min_span = 36.0 if is_30 else 18.0
        if up_r and dn_r:
            sag_span = round(dn_r["sag_mean"] - up_r["sag_mean"], 2)
            slope_ok = sag_span >= min_span
            slope_det = f"sag_up={up_r['sag_mean']} sag_dn={dn_r['sag_mean']} span={sag_span}>={min_span}"
        else:
            slope_ok = False
            slope_det = f"missing_up_or_dn_runs={len(runs)}"
    passed = bool(st["detected"] and len(runs) >= req_runs and cor_ok and clr_ok and slope_ok)
    max_cor = round(max((abs(r["cor_mean"]) for r in runs), default=999.0), 2)
    return {
        "check": "gate_p0_g24_als_slide_pose_and_slope_pitch_standalone",
        "pass": passed,
        "detail": (
            f"runs={len(runs)}/{req_runs} max_cor={max_cor}deg foot_loc={st['min_foot_local_cm']}cm "
            f"hand_loc={st['min_hand_local_cm']}cm {slope_det}"
        ).strip(),
    }


def _evaluate_p0_24_ab(
    fb: list[dict[str, Any]],
    scen_b: dict[str, Any],
    fa_ref: list[dict[str, Any]],
    scen_a_ref: dict[str, Any],
    fa_flat_ref: list[dict[str, Any]] | None = None,
    scen_flat_ref: dict[str, Any] | None = None,
) -> dict[str, Any]:
    stb = _extract_slide_runs_pose_stats(fb, scen_b)
    sta = _extract_slide_runs_pose_stats(fa_ref, scen_a_ref)
    st_flat = _extract_slide_runs_pose_stats(fa_flat_ref, scen_flat_ref) if (fa_flat_ref and scen_flat_ref) else None
    sid = str((scen_b or {}).get("id") or "")
    is_slope = stb["is_slope"]
    is_30 = sid.startswith("S10b_30deg")
    req_runs = 2 if is_slope else 1
    if not stb["detected"] or len(stb["runs"]) < req_runs or not sta["detected"]:
        return {
            "check": "gate_p0_g24_als_slide_pose_and_slope_pitch",
            "pass": False,
            "detail": f"missing_slide_runs rb={len(stb['runs'])}/{req_runs} ra={len(sta['runs'])}",
        }
    flat_sag_ref = st_flat["runs"][0]["sag_mean"] if (st_flat and st_flat["runs"]) else 33.64
    max_cor_mean_diff = 0.0
    max_cor_frame_diff = 0.0
    max_sag_diff = 0.0
    max_twist = 0.0
    max_leg_ang = 0.0
    max_leg_pos = 0.0
    pairs_used = 0
    for rb_r in stb["runs"]:
        ra_r = next((r for r in sta["runs"] if r["dir"] == rb_r["dir"]), sta["runs"][min(rb_r["idx"], len(sta["runs"]) - 1)])
        pairs_used += 1
        max_cor_mean_diff = max(max_cor_mean_diff, abs(rb_r["cor_mean"] - ra_r["cor_mean"]))
        vb_c = rb_r["cor_vals"]
        va_c = ra_r["cor_vals"]
        if vb_c and va_c:
            n_cmp = 20
            for k_p in range(n_cmp):
                pf = k_p / max(1, n_cmp - 1)
                ib = min(len(vb_c) - 1, int(round(pf * (len(vb_c) - 1))))
                ia = min(len(va_c) - 1, int(round(pf * (len(va_c) - 1))))
                max_cor_frame_diff = max(max_cor_frame_diff, abs(vb_c[ib] - va_c[ia]))
        if is_30:
            tgt_sag = (flat_sag_ref - 30.0) if rb_r["dir"] == "uphill" else (flat_sag_ref + 30.0)
        else:
            tgt_sag = ra_r["sag_mean"]
        max_sag_diff = max(max_sag_diff, abs(rb_r["sag_mean"] - tgt_sag))
        if rb_r["q_sp_rel_mid"] and ra_r["q_sp_rel_mid"]:
            max_twist = max(max_twist, quat_angle_deg(rb_r["q_sp_rel_mid"], ra_r["q_sp_rel_mid"]))
        for k in ("th_l", "th_r", "cf_l", "cf_r"):
            if rb_r[k] is not None and ra_r[k] is not None:
                max_leg_ang = max(max_leg_ang, abs(rb_r[k] - ra_r[k]))
        for bn, pb in rb_r["leg_locs_mean"].items():
            pa = ra_r["leg_locs_mean"].get(bn)
            if pa:
                max_leg_pos = max(max_leg_pos, vec3_dist(pb, pa))
    clr_ok = stb["min_foot_local_cm"] >= -1.5 and stb["min_hand_local_cm"] >= -1.0
    passed = bool(
        pairs_used >= req_runs
        and max_cor_mean_diff <= 10.0
        and max_cor_frame_diff <= 12.0
        and max_sag_diff <= 8.0
        and max_twist <= 12.0
        and max_leg_ang <= 12.0
        and max_leg_pos <= 8.0
        and clr_ok
    )
    return {
        "check": "gate_p0_g24_als_slide_pose_and_slope_pitch",
        "pass": passed,
        "detail": (
            f"cor_diff={round(max_cor_mean_diff,2)}(max={round(max_cor_frame_diff,2)})<=12 "
            f"sag_diff={round(max_sag_diff,2)}<=8 twist={round(max_twist,2)}<=12 "
            f"leg_ang={round(max_leg_ang,2)}<=12 leg_pos={round(max_leg_pos,2)}<=8 "
            f"foot={stb['min_foot_local_cm']}>=-1.5 hand={stb['min_hand_local_cm']}>=-1.0"
        ),
    }


def _measure_p0_25_climb_hand_ledge_contact(frames: list[dict[str, Any]], scen: dict[str, Any]) -> dict[str, Any]:
    """SPEC.md P0-25: Measure hand_l/r contact elevation vs ledge top_z during active S09a/S09b bracing frames."""
    sid = str((scen or {}).get("id") or "")
    obs = ((scen or {}).get("meta") or {}).get("obstacle") or {}
    aabb = obs.get("aabb")
    top_z = float(obs.get("top_z") or (200.0 if sid.startswith("S09b_") else 100.0))
    axis = str(obs.get("axis") or "x")
    front_edge = float(aabb["min"][0 if axis == "x" else 1]) if aabb else 0.0
    pel_rng = (-20.0, 15.0) if sid.startswith("S09a_") else (-65.0, 25.0)
    hl_vals: list[float] = []
    hr_vals: list[float] = []
    max_vals: list[float] = []
    for f in frames:
        ast = f.get("anim_state") or {}
        mtg = str(ast.get("active_montage") or "").lower()
        is_trav = bool(ast.get("bDoingTraversal")) or bool(ast.get("bIsMantling")) or any(k in mtg for k in ("mantle", "climb", "traversal"))
        if not is_trav:
            continue
        bw = f.get("bones_world") or {}
        if not all(b in bw for b in ("pelvis", "hand_l", "hand_r")):
            continue
        pel_rel = float(bw["pelvis"][2]) - top_z
        if not (pel_rng[0] <= pel_rel <= pel_rng[1]):
            continue
        hl_z = float(bw["hand_l"][2]) - top_z
        hr_z = float(bw["hand_r"][2]) - top_z
        if min(hl_z, hr_z) < -12.0:
            continue
        if aabb:
            ai = 0 if axis == "x" else 1
            if min(abs(float(bw["hand_l"][ai]) - front_edge), abs(float(bw["hand_r"][ai]) - front_edge)) > 25.0:
                continue
        hl_vals.append(hl_z)
        hr_vals.append(hr_z)
        max_vals.append(max(hl_z, hr_z))
    if len(max_vals) < 2:
        return {
            "detected": False, "n": len(max_vals), "top_z": round(top_z, 2),
            "mean_above": 999.0, "p90_above": 999.0, "max_above": 999.0, "min_below": -999.0,
            "hl_range": [], "hr_range": [],
        }
    s_mx = sorted(max_vals)
    return {
        "detected": True,
        "n": len(max_vals),
        "top_z": round(top_z, 2),
        "mean_above": round(sum(max_vals) / len(max_vals), 2),
        "p90_above": round(s_mx[int(0.9 * (len(s_mx) - 1))], 2),
        "max_above": round(max(max_vals), 2),
        "min_below": round(min(min(hl_vals), min(hr_vals)), 2),
        "hl_range": [round(min(hl_vals), 1), round(max(hl_vals), 1)],
        "hr_range": [round(min(hr_vals), 1), round(max(hr_vals), 1)],
    }


S05B_POSE_BONES = ("pelvis", "spine_01", "spine_03", "thigh_l", "thigh_r", "calf_l", "calf_r")
P0_27_ARM_BONES = ("hand_l", "lowerarm_l", "upperarm_l")
ALS_PROP_OV_NAMES = {
    5: "Rifle",
    6: "Pistol1H",
    7: "Pistol2H",
    8: "Bow",
    9: "Torch",
    10: "Binoculars",
    11: "Box",
    12: "Barrel",
}


def _measure_p0_26_stance_transition(frames: list[dict[str, Any]], t_cmd: float, to_crouch: bool) -> dict[str, Any]:
    """SPEC.md P0-26: Measure bidirectional Stand <-> Crouch transition smoothness & duration >= 0.15s."""
    win = [f for f in frames if (t_cmd - 0.05) <= float(f.get("t", 0.0)) <= (t_cmd + 0.75)]
    if len(win) < 5:
        return {
            "detected": False, "n": len(win), "crouch_ok": False,
            "max_bone_jump_deg": 999.0, "max_pel_dz_cm": 999.0, "trans_dur_s": 0.0,
        }
    # Normalize sample dt to uniform 30 Hz (dt=0.033) so Round A (~65 Hz) vs Round B (~32 Hz) are compared identically.
    can_resample = (
        len(win) >= 2
        and isinstance((win[0].get("capsule") or {}).get("loc"), list)
        and isinstance((win[0].get("camera") or {}).get("control_rot"), list)
    )
    rs = resample_frames(win, dt=0.033, t_max=float(win[-1].get("t", 0.0))) if can_resample else win
    if len(rs) < 2:
        rs = win
    max_bone_jump = 0.0
    max_pel_dz = 0.0
    for a, b in zip(rs, rs[1:]):
        bca = a.get("bones_comp") or {}
        bcb = b.get("bones_comp") or {}
        for bn, va in bca.items():
            vb = bcb.get(bn)
            if vb and va.get("rot_quat") and vb.get("rot_quat"):
                ang = quat_angle_deg(va["rot_quat"], vb["rot_quat"])
                if ang > max_bone_jump:
                    max_bone_jump = ang
        pa = (a.get("bones_world") or {}).get("pelvis") or (bca.get("pelvis") or {}).get("loc")
        pb = (b.get("bones_world") or {}).get("pelvis") or (bcb.get("pelvis") or {}).get("loc")
        if pa and pb:
            dz = abs(float(pb[2]) - float(pa[2]))
            if dz > max_pel_dz:
                max_pel_dz = dz

    post_tail = [f for f in win if float(f.get("t", 0.0)) >= (t_cmd + 0.55)] or win[-3:]
    crouch_ok = any(bool((f.get("capsule") or {}).get("bIsCrouched")) == bool(to_crouch) for f in post_tail)

    pre_fs = [f for f in frames if (t_cmd - 0.10) <= float(f.get("t", 0.0)) <= (t_cmd + 0.01)] or win[:2]
    pre_ref = pre_fs[-1]

    def _pel_z(f0: dict[str, Any]) -> float | None:
        pw = (f0.get("bones_world") or {}).get("pelvis")
        if pw:
            return float(pw[2])
        pc = ((f0.get("bones_comp") or {}).get("pelvis") or {}).get("loc")
        return float(pc[2]) if pc else None

    pre_pzs = sorted(z for z in (_pel_z(f) for f in pre_fs) if z is not None)
    post_pzs = sorted(z for z in (_pel_z(f) for f in post_tail) if z is not None)
    active_win = [f for f in win if float(f.get("t", 0.0)) >= t_cmd]
    trans_dur = 0.0
    if pre_pzs and post_pzs and abs(post_pzs[len(post_pzs) // 2] - pre_pzs[len(pre_pzs) // 2]) >= 8.0 and len(active_win) >= 2:
        p0 = pre_pzs[len(pre_pzs) // 2]
        p1 = post_pzs[len(post_pzs) // 2]
        span = p1 - p0
        t_10 = None
        t_90 = None
        for f in active_win:
            pz = _pel_z(f)
            if pz is None:
                continue
            frac = (pz - p0) / span
            tf = float(f.get("t", 0.0))
            if t_10 is None and frac >= 0.10:
                t_10 = tf
            if t_10 is not None and frac >= 0.88:
                t_90 = tf
                break
        if t_10 is not None and t_90 is None:
            t_90 = float(active_win[-1].get("t", t_10))
        if t_10 is not None and t_90 is not None:
            trans_dur = max(0.0, t_90 - t_10)
    else:
        def _pose_dist(f1: dict[str, Any], f0: dict[str, Any]) -> float:
            bc1 = f1.get("bones_comp") or {}
            bc0 = f0.get("bones_comp") or {}
            errs = []
            for bn in S05B_POSE_BONES:
                v1, v0 = bc1.get(bn), bc0.get(bn)
                if v1 and v0 and v1.get("rot_quat") and v0.get("rot_quat"):
                    errs.append(quat_angle_deg(v1["rot_quat"], v0["rot_quat"]))
            return math.sqrt(sum(e * e for e in errs) / len(errs)) if errs else 0.0

        end_dists = sorted(_pose_dist(f, pre_ref) for f in post_tail)
        end_dist = end_dists[len(end_dists) // 2] if end_dists else 0.0
        if end_dist >= 2.0 and len(active_win) >= 2:
            t_10 = None
            t_90 = None
            for f in active_win:
                frac = _pose_dist(f, pre_ref) / end_dist
                tf = float(f.get("t", 0.0))
                if t_10 is None and frac >= 0.10:
                    t_10 = tf
                if t_10 is not None and frac >= 0.88:
                    t_90 = tf
                    break
            if t_10 is not None and t_90 is None:
                t_90 = float(active_win[-1].get("t", t_10))
            if t_10 is not None and t_90 is not None:
                trans_dur = max(0.0, t_90 - t_10)

    return {
        "detected": True,
        "n": len(win),
        "crouch_ok": crouch_ok,
        "max_bone_jump_deg": round(max_bone_jump, 2),
        "max_pel_dz_cm": round(max_pel_dz, 2),
        "trans_dur_s": round(trans_dur, 3),
    }


def _s11_overlay_segments(frames: list[dict[str, Any]], t_cutoff: float | None = None) -> dict[int, list[dict[str, Any]]]:
    """Group S11 frames by overlay_index in insertion order, preserving contiguous runs."""
    segs: dict[int, list[dict[str, Any]]] = {}
    for f in frames:
        t = float(f.get("t", 0.0))
        if t_cutoff is not None and t >= t_cutoff:
            continue
        ov = int((f.get("anim_state") or {}).get("overlay_index", 0))
        segs.setdefault(ov, []).append(f)
    return segs


def _steady_arm_jitter_stats(frames: list[dict[str, Any]], t_cutoff: float, min_ov: int = 5, max_ov: int = 12) -> dict[str, Any]:
    """Compute >=30Hz resampled steady-hold single-frame angular step & jerk RMS across weapon/prop overlays."""
    segs_raw: list[list[dict[str, Any]]] = []
    cur_ov = None
    t_chg = 0.0
    cur_seg: list[dict[str, Any]] = []
    for f in frames:
        t = float(f.get("t", 0.0))
        if t >= t_cutoff:
            break
        ov = int((f.get("anim_state") or {}).get("overlay_index", 0))
        if ov != cur_ov:
            if cur_seg:
                segs_raw.append(cur_seg)
                cur_seg = []
            cur_ov = ov
            t_chg = t
        if min_ov <= ov <= max_ov and (t - t_chg) >= 0.20:
            cur_seg.append(f)
    if cur_seg:
        segs_raw.append(cur_seg)

    max_step = 0.0
    jerks: list[float] = []
    worst = ""
    n_samples = 0
    for seg in segs_raw:
        if len(seg) < 3 or (float(seg[-1]["t"]) - float(seg[0]["t"])) < 0.08:
            continue
        rs = resample_frames(seg, dt=0.030, t_max=float(seg[-1]["t"]))
        if len(rs) < 3:
            continue
        ov_id = int((seg[0].get("anim_state") or {}).get("overlay_index", 0))
        for bn in ("hand_l", "lowerarm_l"):
            bn_steps: list[float] = []
            for a, b in zip(rs, rs[1:]):
                qa = ((a.get("bones_comp") or {}).get(bn) or {}).get("rot_quat")
                qb = ((b.get("bones_comp") or {}).get(bn) or {}).get("rot_quat")
                if qa and qb:
                    d = quat_angle_deg(qa, qb)
                    bn_steps.append(d)
                    n_samples += 1
                    if d > max_step:
                        max_step = d
                        worst = f"ov{ov_id}/{bn}@{round(float(b['t']), 2)}s"
            for i in range(1, len(bn_steps)):
                jerks.append(abs(bn_steps[i] - bn_steps[i - 1]))
    j_rms = math.sqrt(sum(j * j for j in jerks) / len(jerks)) if jerks else 0.0
    return {
        "n": n_samples,
        "max_step_deg": round(max_step, 3),
        "jerk_rms_deg": round(j_rms, 3),
        "worst": worst,
    }


def _s11_settled_crouch_pelvis_rel_z(
    frames: list[dict[str, Any]],
    aim_w: tuple[float, float] | list[float] | None = None,
) -> dict[str, Any]:
    """Measure settled late crouch pelvis.z - min(foot_l.z, foot_r.z) after >= 0.45s crouched."""
    crouch_fs = [f for f in frames if bool((f.get("capsule") or {}).get("bIsCrouched"))]
    if not crouch_fs:
        return {"detected": False, "n": 0, "med_pel_rel_cm": 999.0, "min_pel_rel_cm": 999.0, "max_pel_rel_cm": 999.0}
    t0 = float(crouch_fs[0].get("t", 0.0))
    late_fs = [f for f in crouch_fs if (float(f.get("t", 0.0)) - t0) >= 0.45]
    if aim_w is not None and len(aim_w) >= 2:
        w0, w1 = float(aim_w[0]), float(aim_w[1])
        aim_late = [f for f in late_fs if w0 <= float(f.get("t", 0.0)) <= w1]
        if len(aim_late) >= 4:
            late_fs = aim_late
    vals: list[float] = []
    for f in late_fs:
        bw = f.get("bones_world") or {}
        pel, fl, fr = bw.get("pelvis"), bw.get("foot_l"), bw.get("foot_r")
        if pel and fl and fr:
            vals.append(float(pel[2]) - min(float(fl[2]), float(fr[2])))
    if len(vals) < 4:
        return {"detected": False, "n": len(vals), "med_pel_rel_cm": 999.0, "min_pel_rel_cm": 999.0, "max_pel_rel_cm": 999.0}
    svals = sorted(vals)
    return {
        "detected": True,
        "n": len(vals),
        "med_pel_rel_cm": round(svals[len(svals) // 2], 2),
        "min_pel_rel_cm": round(svals[0], 2),
        "max_pel_rel_cm": round(svals[-1], 2),
    }


def _evaluate_p0_27_als_s11(
    fa: list[dict[str, Any]],
    fb: list[dict[str, Any]],
    scen_b: dict[str, Any],
) -> dict[str, Any]:
    """SPEC.md P0-27: Human_ALS all 0..12 overlay IK, Bow HandIK_R, Barrel StaticMesh/pose, arm/hand twist, jitter & crouch posture vs 8012."""
    meta_b = (scen_b or {}).get("meta") or {}
    aim_w = meta_b.get("aim_win") or (5.35, 6.40)
    t_cut_b = float(aim_w[0]) - 0.50
    t_cut_a = min(float(fa[-1]["t"]), t_cut_b) if fa else t_cut_b
    # Detect Round A's crouch/aim onset directly if shorter
    for f in fa:
        if bool((f.get("capsule") or {}).get("bIsCrouched")):
            t_cut_a = min(t_cut_a, float(f.get("t", t_cut_a)))
            break

    segs_a = _s11_overlay_segments(fa, t_cutoff=t_cut_a)
    segs_b = _s11_overlay_segments(fb, t_cutoff=t_cut_b)

    # 1. HandIK_Left grip_err_cm required on SkeletalMesh two-hand props {5: Rifle <=1.5cm, 7: Pistol2H <=2.0cm};
    #    ov=12 (Barrel) is StaticMeshComponent in both 8012 & RB_ALS (grip_err_cm=None) and is verified via held_prop + optional grip_err + arm_rot + jitter.
    ik_limits = {5: 1.5, 7: 2.0}
    ik_bad: list[str] = []
    ik_ok_ov: list[int] = []
    for ov, lim in ik_limits.items():
        fs_ov = segs_b.get(ov, [])
        errs = [
            float(f["anim_state"]["grip_err_cm"])
            for f in fs_ov
            if (f.get("anim_state") or {}).get("grip_err_cm") is not None
            and float(f["anim_state"]["grip_err_cm"]) >= 0.0
            and (
                (f.get("anim_state") or {}).get("enable_hand_ik_l") is None
                or float((f.get("anim_state") or {}).get("enable_hand_ik_l")) > 0.5
            )
        ]
        if not errs:
            ik_bad.append(f"ov{ov}({ALS_PROP_OV_NAMES[ov]}):no_samples")
        else:
            errs.sort()
            med = round(errs[len(errs) // 2], 3)
            if med > lim:
                ik_bad.append(f"ov{ov}({ALS_PROP_OV_NAMES[ov]})={med}>{lim}cm")
            else:
                ik_ok_ov.append(ov)

    fs_12 = segs_b.get(12, [])
    barrel_prop_ok = bool(fs_12) and any(
        "barrel" in str(((f.get("anim_state") or {}).get("held_prop") or {}).get("prop_mesh") or "").lower()
        for f in fs_12
    )
    if not barrel_prop_ok:
        ik_bad.append("ov12(Barrel):missing_prop")
    else:
        b_errs = [
            float(f["anim_state"]["grip_err_cm"])
            for f in fs_12
            if (f.get("anim_state") or {}).get("grip_err_cm") is not None
            and float(f["anim_state"]["grip_err_cm"]) >= 0.0
            and (
                (f.get("anim_state") or {}).get("enable_hand_ik_l") is None
                or float((f.get("anim_state") or {}).get("enable_hand_ik_l")) > 0.5
            )
        ]
        if b_errs:
            b_errs.sort()
            b_med = round(b_errs[len(b_errs) // 2], 3)
            if b_med > 2.0:
                ik_bad.append(f"ov12(Barrel)={b_med}>2.0cm")
            else:
                ik_ok_ov.append(12)
        else:
            ik_ok_ov.append(12)

    # 2. Bow (ov=8) HandIK_Right / hand_r & hand_l comp pos vs 8012 <= 2.0cm
    bow_ok = False
    bow_detail = "missing_ov8"
    ba8 = segs_a.get(8, [])
    bb8 = segs_b.get(8, [])
    if ba8 and bb8:
        ta0, tb0 = float(ba8[0]["t"]), float(bb8[0]["t"])
        ba8_s = [dict(f, t=round(float(f["t"]) - ta0, 4)) for f in ba8 if float(f["t"]) - ta0 >= 0.20] or [dict(f, t=round(float(f["t"]) - ta0, 4)) for f in ba8]
        bb8_s = [dict(f, t=round(float(f["t"]) - tb0, 4)) for f in bb8 if float(f["t"]) - tb0 >= 0.20] or [dict(f, t=round(float(f["t"]) - tb0, 4)) for f in bb8]
        pm8 = compute_paired_frame_metrics(ba8_s, bb8_s, key_bones=["hand_r", "hand_l"])
        pb8 = pm8.get("per_bone_rmse") or {}
        hr8 = float((pb8.get("hand_r") or {}).get("pos_comp_cm", 999.0))
        bow_ok = hr8 <= 2.0
        bow_detail = f"hand_r={hr8}cm<=2.0"

    # 3. hand_l / lowerarm_l / upperarm_l rotation/twist across ALL 0..12 overlays vs 8012 (RMSE <= 6.0, max <= 12.0)
    shared_ovs = sorted(set(segs_a.keys()) & set(segs_b.keys()))
    missing_ovs = sorted(set(range(13)) - set(segs_b.keys()))
    arm_rot_rmses: list[float] = []
    arm_rot_max = 0.0
    arm_rot_bad: list[str] = []
    for ov in shared_ovs:
        fa_o = segs_a[ov]
        fb_o = segs_b[ov]
        ta0, tb0 = float(fa_o[0]["t"]), float(fb_o[0]["t"])
        fa_s = [dict(f, t=round(float(f["t"]) - ta0, 4)) for f in fa_o if float(f["t"]) - ta0 >= 0.20] or [dict(f, t=round(float(f["t"]) - ta0, 4)) for f in fa_o]
        fb_s = [dict(f, t=round(float(f["t"]) - tb0, 4)) for f in fb_o if float(f["t"]) - tb0 >= 0.20] or [dict(f, t=round(float(f["t"]) - tb0, 4)) for f in fb_o]
        t_end_o = min(float(fa_s[-1]["t"]), float(fb_s[-1]["t"]))
        ga_o = resample_frames(fa_s, dt=0.033, t_max=t_end_o)
        gb_o = resample_frames(fb_s, dt=0.033, t_max=t_end_o)
        n_o = min(len(ga_o), len(gb_o))
        ov_errs: list[float] = []
        for k in range(n_o):
            for bn in P0_27_ARM_BONES:
                qa = ((ga_o[k].get("bones_comp") or {}).get(bn) or {}).get("rot_quat")
                qb = ((gb_o[k].get("bones_comp") or {}).get(bn) or {}).get("rot_quat")
                if qa and qb:
                    e = quat_angle_deg(qb, qa)
                    ov_errs.append(e)
                    if e > arm_rot_max:
                        arm_rot_max = e
        if ov_errs:
            r_ov = round(rmse(ov_errs), 2)
            m_ov = round(max(ov_errs), 2)
            arm_rot_rmses.append(r_ov)
            if r_ov > 6.0 or m_ov > 12.0:
                arm_rot_bad.append(f"ov{ov}:rmse={r_ov},max={m_ov}")

    arm_rmse_max = round(max(arm_rot_rmses), 2) if arm_rot_rmses else 999.0
    arm_rot_max = round(arm_rot_max, 2)

    # 4. >=30Hz steady hand_l / lowerarm_l jitter across weapon/prop overlays (5..12)
    ja = _steady_arm_jitter_stats(fa, t_cutoff=t_cut_a, min_ov=5, max_ov=12)
    jb = _steady_arm_jitter_stats(fb, t_cutoff=t_cut_b, min_ov=5, max_ov=12)
    step_lim = max(10.0, round(1.25 * float(ja["max_step_deg"]) + 3.0, 2))
    jerk_lim = round(1.5 * float(ja["jerk_rms_deg"]), 3) if float(ja["jerk_rms_deg"]) >= 0.5 else 1.5
    jitter_ok = bool(jb["n"] >= 6 and jb["max_step_deg"] <= step_lim and jb["jerk_rms_deg"] <= jerk_lim)

    # 5. Late crouch/aim real skeletal crouch depth (prevent upright-legs crouch while bIsCrouched=True)
    cr_a = _s11_settled_crouch_pelvis_rel_z(fa)
    cr_b = _s11_settled_crouch_pelvis_rel_z(fb, aim_w=aim_w)
    crouch_posture_ok = bool(cr_b["detected"] and float(cr_b["med_pel_rel_cm"]) <= 45.0)
    if cr_a["detected"]:
        crouch_posture_ok = crouch_posture_ok and abs(float(cr_b["med_pel_rel_cm"]) - float(cr_a["med_pel_rel_cm"])) <= 12.0

    passed = bool(
        not missing_ovs
        and not ik_bad
        and bow_ok
        and shared_ovs
        and not arm_rot_bad
        and arm_rmse_max <= 6.0
        and arm_rot_max <= 12.0
        and jitter_ok
        and crouch_posture_ok
    )
    return {
        "check": "gate_p0_g27_als_overlay_ik_and_pose",
        "pass": passed,
        "detail": (
            f"ovs={len(segs_b)}/13 miss={missing_ovs} lhik_ok={ik_ok_ov} lhik_bad={ik_bad} "
            f"bow=({bow_detail}) arm_rot_max_rmse={arm_rmse_max}<=6 max={arm_rot_max}<=12 bad={arm_rot_bad} "
            f"jitter_step={jb['max_step_deg']}<={step_lim} jerk={jb['jerk_rms_deg']}<={jerk_lim} "
            f"crouch_pel_rel={cr_b['med_pel_rel_cm']}cm(ra={cr_a['med_pel_rel_cm']}cm,ok={crouch_posture_ok})"
        ),
    }


def evaluate_single_scenario(
    species: str,
    arch: str,
    scen: dict[str, Any],
    frames: list[dict[str, Any]],
    ra_frames: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    sid = scen["id"]
    if not frames:
        return {"id": sid, "status": "FAIL", "checks": [{"check": "frames", "pass": False, "detail": "0 frames"}]}

    dur = max(0.05, frames[-1]["t"] - frames[0]["t"])
    hz = round(len(frames) / dur, 2)
    max_spd2 = round(max(f["capsule"]["spd2"] for f in frames), 2)
    max_spd3 = round(max(f["capsule"]["spd3"] for f in frames), 2)
    min_z = round(min(f["capsule"]["loc"][2] for f in frames), 2)
    max_z = round(max(f["capsule"]["loc"][2] for f in frames), 2)
    end_z = round(frames[-1]["capsule"]["loc"][2], 2)
    end_loc = frames[-1]["capsule"]["loc"]
    min_hh = round(min(f["capsule"]["cap_hh"] for f in frames), 2)
    dbs = sorted({str(f["anim_state"].get("active_db") or "") for f in frames if f["anim_state"].get("active_db")})
    montages = sorted({str(f["anim_state"].get("active_montage") or "") for f in frames if f["anim_state"].get("active_montage")})
    seqs = sorted({str(f["anim_state"].get("active_seq") or "") for f in frames if f["anim_state"].get("active_seq")})

    checks: list[dict[str, Any]] = [
        {"check": "sample_hz_ge_30", "pass": hz >= 29.5, "detail": f"{hz}Hz (n={len(frames)})"},
    ]

    foot_bones = ["foot_l", "foot_r"] if species == "Human" else (scen_lib.DOG_PAW_BONES if species == "Dog" else [])
    meta = scen.get("meta") or {}

    if sid.startswith("S01_"):
        settle = [f for f in frames if f["t"] <= 0.48] or frames[:5]
        ctrl_p0 = wrap_deg(settle[0]["camera"]["control_rot"][0])
        ctrl_ps = [wrap_deg(f["camera"]["control_rot"][0]) for f in frames]
        cam_ps = [wrap_deg(f["camera"]["active_cam_rot"][0]) for f in frames]
        up_delta = round(max(ctrl_ps) - ctrl_p0, 2)
        down_delta = round(min(ctrl_ps) - ctrl_p0, 2)
        cam_track_err = round(max(angle_diff_deg(f["camera"]["active_cam_rot"][0], f["camera"]["control_rot"][0]) for f in frames), 2)
        checks.append({"check": "cam_pitch_up_ge_40", "pass": up_delta >= 40.0, "detail": f"up_delta={up_delta}deg max_cam_p={round(max(cam_ps),1)}"})
        checks.append({"check": "cam_pitch_down_le_m40", "pass": down_delta <= -40.0, "detail": f"down_delta={down_delta}deg min_cam_p={round(min(cam_ps),1)}"})
        checks.append({"check": "cam_matches_ctrl_pitch_le_3deg", "pass": cam_track_err <= 3.0, "detail": f"max_err={cam_track_err}deg"})
        if species == "Human" and "root" in settle[-1].get("bones_comp", {}):
            r_xy = round(math.hypot(settle[-1]["bones_comp"]["root"]["loc"][0], settle[-1]["bones_comp"]["root"]["loc"][1]), 3)
            checks.append({"check": "idle_root_xy_le_1cm", "pass": r_xy <= 1.0, "detail": f"c_root_xy={r_xy}cm"})
        if species == "Dog" and "SkullNode" in frames[0].get("bones_comp", {}):
            sk_zs = [f["bones_comp"]["SkullNode"]["loc"][2] for f in frames if "SkullNode" in f.get("bones_comp", {})]
            sk_span = round(max(sk_zs) - min(sk_zs), 2) if sk_zs else 0.0
            checks.append({"check": "dog_head_pitch_response", "pass": sk_span >= 1.5, "detail": f"skull_z_span={sk_span}cm"})

    elif sid.startswith("S02_"):
        yaws = unwrap_series([f["capsule"]["rot"][1] for f in frames])
        yaw_span = round(max(yaws) - min(yaws), 2) if yaws else 0.0
        end_ctrl_yaw = frames[-1]["camera"]["control_rot"][1]
        end_act_yaw = frames[-1]["capsule"]["rot"][1]
        yaw_err = round(angle_diff_deg(end_act_yaw, end_ctrl_yaw), 2)
        checks.append({"check": "turn_yaw_span_gt_60", "pass": yaw_span >= 60.0, "detail": f"yaw_span={yaw_span}deg"})
        checks.append({"check": "turn_end_yaw_le_5deg", "pass": yaw_err <= 5.0, "detail": f"act={round(end_act_yaw,1)} ctrl={round(end_ctrl_yaw,1)} err={yaw_err}deg"})
        if species == "Human" and arch == "ALS":
            fl = _measure_p0_17_als_turnip_footlock_symmetry(frames)
            checks.append({
                "check": "gate_p0_g17_als_turnip_footlock_symmetry_standalone",
                "pass": fl["end_z_diff_cm"] <= 4.0 and fl["max_foot_step_deg"] <= 28.0 and fl["turns_ok"],
                "detail": f"t1={fl['turn1']} t2={fl['turn2']} end_z_diff={fl['end_z_diff_cm']}cm max_step={fl['max_foot_step_deg']}deg ({fl['worst']})",
            })

    elif sid.startswith("S03_"):
        skate = compute_stance_skate(frames, foot_bones, band_cm=3.0)
        checks.append({"check": "moved_ge_120", "pass": max_spd2 >= 120.0, "detail": f"max_spd2={max_spd2}"})
        checks.append({"check": "stance_skate_le_4cm_s", "pass": skate["median_cm_s"] <= 4.0, "detail": f"med={skate['median_cm_s']} p90={skate['p90_cm_s']} n={skate['samples']}"})
        # Check ALL Walk (4 dirs) and ALL Run (8 dirs) heading <= 8 deg AND stop-gap deceleration <= 25 cm/s
        bad_dirs: list[str] = []
        bad_stops: list[str] = []
        for w in list(meta.get("walk_windows", [])) + list(meta.get("run_windows", [])):
            win_f = [f for f in frames if w["t_move_start"] + 0.25 <= f["t"] <= w["t_move_end"]]
            if not win_f:
                bad_dirs.append(f"{w['label']}(no_frames)")
            else:
                f_best = max(win_f, key=lambda x: x["capsule"]["spd2"])
                if f_best["capsule"]["spd2"] < 60.0:
                    bad_dirs.append(f"{w['label']}(spd={f_best['capsule']['spd2']})")
                else:
                    vel = f_best["capsule"]["vel"]
                    hdg = math.degrees(math.atan2(vel[1], vel[0]))
                    tgt = wrap_deg(f_best["camera"]["control_rot"][1] + w["target_rel_deg"])
                    herr = round(angle_diff_deg(hdg, tgt), 1)
                    if herr > 8.0:
                        bad_dirs.append(f"{w['label']}(herr={herr})")
            stop_f = [f for f in frames if w["t_move_end"] + 0.15 <= f["t"] <= w["t_stop_end"]]
            if not stop_f or min(f["capsule"]["spd2"] for f in stop_f) > 25.0:
                min_s = round(min(f["capsule"]["spd2"] for f in stop_f), 1) if stop_f else -1.0
                bad_stops.append(f"{w['label']}(stop_spd={min_s})")
        checks.append({"check": "all_walk_and_8dir_run_heading_le_8deg", "pass": len(bad_dirs) == 0, "detail": "OK" if not bad_dirs else f"bad={bad_dirs}"})
        checks.append({"check": "all_dir_stop_gaps_le_25cm_s", "pass": len(bad_stops) == 0, "detail": "OK" if not bad_stops else f"bad={bad_stops}"})
        if species == "Human" and arch == "ALS":
            sp_l = _hand_pelvis_rel_span_cm(frames, "hand_l")
            sp_r = _hand_pelvis_rel_span_cm(frames, "hand_r")
            checks.append({"check": "als_upper_body_hand_motion_ge_25cm", "pass": min(sp_l, sp_r) >= 25.0, "detail": f"hand_l={sp_l}cm hand_r={sp_r}cm"})
            fp = _measure_als_foot_progression(frames, meta)
            checks.append({"check": "p0_2_als_no_moving_turnip", "pass": fp["moving_turnip"] == 0, "detail": f"moving_turnip_frames={fp['moving_turnip']}"})
            checks.append({"check": "p0_2_als_foot_progression", "pass": fp["worst_foot_adv_ratio"] >= 0.70 and fp["max_lag_cm"] <= 38.0, "detail": f"worst_ratio={fp['worst_foot_adv_ratio']} ({fp['worst_label']}) max_lag={fp['max_lag_cm']}cm"})
            lj = _measure_leg_rot_jerk_and_height(frames)
            checks.append({"check": "gate_p0_g2_leg_rot_jerk_standalone", "pass": lj["max_step_deg"] <= 38.0 and lj["max_jerk_rms_deg"] <= 6.5, "detail": f"max_step={lj['max_step_deg']}deg max_jerk_rms={lj['max_jerk_rms_deg']}deg"})
        if species == "Dog":
            mst, mwhere = _max_bone_comp_step_cm(frames, scen_lib.DOG_PAW_BONES)
            checks.append({"check": "dog_zero_paw_twitch_le_14cm", "pass": mst <= 14.0, "detail": f"max_step={mst}cm ({mwhere})"})

    elif sid.startswith("S03b_"):
        skate = compute_stance_skate(frames, foot_bones, band_cm=3.0)
        bw = _measure_backward_walk_continuity(frames, meta)
        checks.append({"check": "gate_p0_g1_backward_progression", "pass": bw["min_v_back"] >= 60.0 and bw["mean_v_back"] >= 110.0 and bw["herr"] <= 8.0 and bw["stop_spd"] <= 25.0, "detail": f"min_v={bw['min_v_back']} mean_v={bw['mean_v_back']} herr={bw['herr']}deg stop={bw['stop_spd']}"})
        checks.append({"check": "gate_p0_g1_backward_loop_continuity", "pass": bw["unexpected_rewinds"] <= 1 and bw["switches_per_s"] <= 2.0 and bw["max_leg_step_cm"] <= 12.0, "detail": f"rewinds={bw['unexpected_rewinds']} sw_s={bw['switches_per_s']} max_leg_step={bw['max_leg_step_cm']}cm ({bw['mwhere']})"})
        checks.append({"check": "stance_skate_le_4cm_s", "pass": skate["median_cm_s"] <= 4.0, "detail": f"med={skate['median_cm_s']} p90={skate['p90_cm_s']} n={skate['samples']}"})
        if species == "Human" and arch == "ALS":
            sp_l = _hand_pelvis_rel_span_cm(frames, "hand_l")
            sp_r = _hand_pelvis_rel_span_cm(frames, "hand_r")
            checks.append({"check": "als_upper_body_hand_motion_ge_25cm", "pass": min(sp_l, sp_r) >= 25.0, "detail": f"hand_l={sp_l}cm hand_r={sp_r}cm"})
            fp = _measure_als_foot_progression(frames, meta)
            checks.append({"check": "p0_2_als_no_moving_turnip", "pass": fp["moving_turnip"] == 0, "detail": f"moving_turnip_frames={fp['moving_turnip']}"})
            checks.append({"check": "p0_2_als_foot_progression", "pass": fp["worst_foot_adv_ratio"] >= 0.70 and fp["max_lag_cm"] <= 38.0, "detail": f"worst_ratio={fp['worst_foot_adv_ratio']} ({fp['worst_label']}) max_lag={fp['max_lag_cm']}cm"})
            lj = _measure_leg_rot_jerk_and_height(frames)
            checks.append({"check": "gate_p0_g2_leg_rot_jerk_standalone", "pass": lj["max_step_deg"] <= 38.0 and lj["max_jerk_rms_deg"] <= 6.5, "detail": f"max_step={lj['max_step_deg']}deg max_jerk_rms={lj['max_jerk_rms_deg']}deg"})
        if species == "Dog":
            mst, mwhere = _max_bone_comp_step_cm(frames, scen_lib.DOG_PAW_BONES)
            checks.append({"check": "dog_zero_paw_twitch_le_14cm", "pass": mst <= 14.0, "detail": f"max_step={mst}cm ({mwhere})"})

    elif sid.startswith("S03c_"):
        skate = compute_stance_skate(frames, foot_bones, band_cm=3.0)
        wf_w = meta.get("walk_fast_tail") or (1.85, 2.20)
        wm_w = meta.get("walk_slow_mid") or (3.15, 4.25)
        ws_w = meta.get("walk_slow_tail") or (4.30, 4.75)
        rf_w = meta.get("run_fast_tail") or (7.20, 7.55)
        rm_w = meta.get("run_slow_mid") or (8.45, 9.55)
        rs_w = meta.get("run_slow_tail") or (9.75, 10.35)

        def _tail_stats(w: tuple[float, float]) -> tuple[float, float, float]:
            tfs = [f for f in frames if w[0] <= float(f["t"]) <= w[1]]
            spd = round(max((f["capsule"]["spd2"] for f in tfs), default=0.0), 1)
            ye = round(max((angle_diff_deg(f["capsule"]["rot"][1], f["camera"]["control_rot"][1]) for f in tfs), default=180.0), 2)
            he = round(max((angle_diff_deg(math.degrees(math.atan2(f["capsule"]["vel"][1], f["capsule"]["vel"][0])), f["camera"]["control_rot"][1]) for f in tfs if f["capsule"]["spd2"] >= 50.0), default=180.0), 2)
            return spd, ye, he

        def _has_mid_transition(w: tuple[float, float]) -> bool:
            mfs = [f for f in frames if w[0] <= float(f["t"]) <= w[1]]
            if not mfs:
                return False
            yaws_m = unwrap_series([float(f["capsule"]["rot"][1]) for f in mfs])
            yaw_span_m = (max(yaws_m) - min(yaws_m)) if yaws_m else 0.0
            min_spd_m = min((float(f["capsule"]["spd2"]) for f in mfs), default=0.0)
            return (yaw_span_m >= 90.0 and min_spd_m >= 100.0) or any(
                (45.0 <= angle_diff_deg(f["capsule"]["rot"][1], f["camera"]["control_rot"][1]) <= 165.0)
                or any(k in (str((f.get("anim_state") or {}).get("active_seq") or "").lower() + " " + str((f.get("anim_state") or {}).get("active_db") or "").lower()) for k in ("side", "bwd", "backward", "strafe", "pivot", "turn", "_fr", "_fl", "reface", "spin"))
                for f in mfs
            )

        wf_s, wf_y, wf_h = _tail_stats(wf_w)
        ws_s, ws_y, ws_h = _tail_stats(ws_w)
        rf_s, rf_y, rf_h = _tail_stats(rf_w)
        rs_s, rs_y, rs_h = _tail_stats(rs_w)
        w_mid = _has_mid_transition(wm_w)
        r_mid = _has_mid_transition(rm_w)
        turn_ok = (
            wf_s >= 100.0 and wf_y <= 22.0 and wf_h <= 12.0
            and ws_s >= 100.0 and ws_y <= 25.0 and ws_h <= 12.0
            and rf_s >= 220.0 and rf_y <= 22.0 and rf_h <= 12.0
            and rs_s >= 220.0 and rs_y <= 25.0 and rs_h <= 12.0
            and w_mid and r_mid
        )
        checks.append({
            "check": "p0_9_walk_cam_turn_fast_and_slow",
            "pass": turn_ok,
            "detail": f"walk_fast=({wf_s},{wf_y}d,{wf_h}d) walk_slow=({ws_s},{ws_y}d,{ws_h}d,mid={w_mid}) run_fast=({rf_s},{rf_y}d,{rf_h}d) run_slow=({rs_s},{rs_y}d,{rs_h}d,mid={r_mid})",
        })
        checks.append({"check": "stance_skate_le_4cm_s", "pass": skate["median_cm_s"] <= 4.0, "detail": f"med={skate['median_cm_s']} p90={skate['p90_cm_s']} n={skate['samples']}"})

    elif sid.startswith("S03d_"):
        sw_m = _measure_p0_28_31_mouse_sway_metrics(frames, meta)
        skate = compute_stance_skate(frames, foot_bones, band_cm=3.0)
        sw_ok = bool(
            sw_m["detected"]
            and sw_m["walk_spd2"] >= 90.0
            and sw_m["run_spd2"] >= 220.0
            and sw_m["switches_per_s"] <= 5.0
            and sw_m["max_pel_drop_cm"] <= 6.5
            and sw_m["max_leg_step_deg"] <= 65.0
            and sw_m["leg_jerk_rms_deg"] <= 8.0
        )
        checks.append({
            "check": "gate_p0_g28_g31_mouse_sway_stability_standalone",
            "pass": sw_ok,
            "detail": (
                f"walk_spd={sw_m['walk_spd2']} run_spd={sw_m['run_spd2']} sw_rate={sw_m['switches_per_s']}/s<=5.0 "
                f"pel_drop={sw_m['max_pel_drop_cm']}cm<=6.5({sw_m['worst_drop']}) "
                f"leg_step={sw_m['max_leg_step_deg']}deg<=65.0({sw_m['worst_step']}) jerk_rms={sw_m['leg_jerk_rms_deg']}deg<=8.0"
            ),
        })
        checks.append({"check": "stance_skate_le_4cm_s", "pass": skate["median_cm_s"] <= 4.0, "detail": f"med={skate['median_cm_s']} p90={skate['p90_cm_s']} n={skate['samples']}"})

    elif sid.startswith("S04_"):
        skate = compute_stance_skate(frames, foot_bones, band_cm=3.0)
        stop_f = [f for f in frames if f["t"] >= 4.75]
        stop_spd = round(min(f["capsule"]["spd2"] for f in stop_f), 2) if stop_f else 999.0
        min_sprint = 420.0 if species == "Human" else 450.0
        fwd_w = meta.get("sprint_fwd_win") or (0.10, 1.80)
        piv_w = meta.get("pivot_win") or (1.80, 3.30)
        fwd_f = [f for f in frames if fwd_w[0] + 0.40 <= f["t"] <= fwd_w[1] and f["capsule"]["spd2"] >= 150.0]
        piv_f = [f for f in frames if piv_w[0] + 0.45 <= f["t"] <= piv_w[1] and f["capsule"]["spd2"] >= 100.0]
        fwd_ok = bool(fwd_f) and any(
            angle_diff_deg(math.degrees(math.atan2(f["capsule"]["vel"][1], f["capsule"]["vel"][0])), f["camera"]["control_rot"][1]) <= 25.0
            for f in fwd_f
        )
        piv_ok = bool(piv_f) and any(
            angle_diff_deg(math.degrees(math.atan2(f["capsule"]["vel"][1], f["capsule"]["vel"][0])), wrap_deg(f["camera"]["control_rot"][1] + 180.0)) <= 25.0
            for f in piv_f
        )
        checks.append({"check": "sprint_speed_reached", "pass": max_spd2 >= min_sprint, "detail": f"max_spd2={max_spd2} (min={min_sprint})"})
        checks.append({"check": "pivot_180_velocity_reversal", "pass": fwd_ok and piv_ok, "detail": f"fwd_ok={fwd_ok} piv_ok={piv_ok}"})
        checks.append({"check": "full_stop_achieved", "pass": stop_spd <= 25.0, "detail": f"stop_spd={stop_spd}"})
        checks.append({"check": "stance_skate_le_4cm_s", "pass": skate["median_cm_s"] <= 4.0, "detail": f"med={skate['median_cm_s']}"})
        if species == "Human" and arch == "ALS":
            sp_l = _hand_pelvis_rel_span_cm(frames, "hand_l")
            sp_r = _hand_pelvis_rel_span_cm(frames, "hand_r")
            checks.append({"check": "als_upper_body_hand_motion_ge_25cm", "pass": min(sp_l, sp_r) >= 25.0, "detail": f"hand_l={sp_l}cm hand_r={sp_r}cm"})
            fp = _measure_als_foot_progression(frames, meta)
            checks.append({"check": "p0_2_als_no_moving_turnip", "pass": fp["moving_turnip"] == 0, "detail": f"moving_turnip_frames={fp['moving_turnip']}"})
            checks.append({"check": "p0_2_als_foot_progression", "pass": fp["worst_foot_adv_ratio"] >= 0.70 and fp["max_lag_cm"] <= 55.0, "detail": f"worst_ratio={fp['worst_foot_adv_ratio']} ({fp['worst_label']}) max_lag={fp['max_lag_cm']}cm"})
            lj = _measure_leg_rot_jerk_and_height(frames)
            checks.append({"check": "gate_p0_g2_leg_rot_jerk_standalone", "pass": lj["max_step_deg"] <= 78.0 and lj["max_jerk_rms_deg"] <= 10.0, "detail": f"max_step={lj['max_step_deg']}deg max_jerk_rms={lj['max_jerk_rms_deg']}deg"})
        if species == "Dog":
            mst, mwhere = _max_bone_comp_step_cm(frames, scen_lib.DOG_PAW_BONES)
            checks.append({"check": "dog_zero_paw_twitch_le_14cm", "pass": mst <= 14.0, "detail": f"max_step={mst}cm ({mwhere})"})

    elif sid.startswith("S05b_"):
        trs = meta.get("transitions") or [
            {"name": "idle_stand_to_crouch", "t_cmd": 0.50, "to_crouch": True},
            {"name": "idle_crouch_to_stand", "t_cmd": 1.60, "to_crouch": False},
            {"name": "move_stand_to_crouch", "t_cmd": 3.00, "to_crouch": True},
            {"name": "move_crouch_to_stand", "t_cmd": 4.10, "to_crouch": False},
        ]
        tr_stats = [(tr["name"], _measure_p0_26_stance_transition(frames, float(tr["t_cmd"]), bool(tr["to_crouch"]))) for tr in trs]
        crouch_ok = all(st["detected"] and st["crouch_ok"] for _, st in tr_stats)
        smooth_ok = all(st["detected"] and st["trans_dur_s"] >= 0.15 and st["max_bone_jump_deg"] <= 52.0 and st["max_pel_dz_cm"] <= 8.5 for _, st in tr_stats)
        det_str = "; ".join(f"{nm}:dur={st['trans_dur_s']}s,j={st['max_bone_jump_deg']}d,pz={st['max_pel_dz_cm']}cm,ok={st['crouch_ok']}" for nm, st in tr_stats)
        checks.append({"check": "s05b_bidirectional_crouch_reached", "pass": crouch_ok, "detail": det_str})
        checks.append({"check": "gate_p0_g26_stand_crouch_transition_standalone", "pass": smooth_ok, "detail": det_str})

    elif sid.startswith("S05_"):
        had_crouch = any(f["capsule"]["bIsCrouched"] for f in frames)
        if species == "Human":
            checks.append({"check": "entered_crouch", "pass": had_crouch, "detail": f"had_crouch={had_crouch} min_hh={min_hh}"})
        pure_w = meta.get("pure_pitch_win") or (3.65, 4.55)
        aim_w = meta.get("aim_sweep_win") or (3.60, 5.15)
        aim_win_all = [f for f in frames if aim_w[0] <= f["t"] <= aim_w[1]]
        pure_win = [f for f in frames if pure_w[0] <= f["t"] <= pure_w[1]]
        ctrl_ps = [wrap_deg(f["camera"]["control_rot"][0]) for f in aim_win_all]
        p_span = round(max(ctrl_ps) - min(ctrl_ps), 2) if ctrl_ps else 0.0
        checks.append({"check": "crouch_aim_pitch_swept", "pass": p_span >= 40.0, "detail": f"pitch_span={p_span}deg"})
        if species == "Human":
            angs_l = [a for a in (_leg_seg_angle_deg(f, "bones_comp", "thigh_l", "calf_l") for f in pure_win) if a is not None]
            angs_r = [a for a in (_leg_seg_angle_deg(f, "bones_comp", "thigh_r", "calf_r") for f in pure_win) if a is not None]
            if len(pure_win) < 4 or len(angs_l) < 4 or len(angs_r) < 4:
                checks.append({"check": "crouch_aim_leg_isolation_lt_1deg", "pass": False, "detail": f"insufficient_samples n={len(pure_win)}"})
            else:
                drift = round(max(max(angs_l) - min(angs_l), max(angs_r) - min(angs_r)), 3)
                checks.append({"check": "crouch_aim_leg_isolation_lt_1deg", "pass": drift < 1.0, "detail": f"drift={drift}deg"})

    elif sid.startswith("S06_"):
        ctrl_ps = [wrap_deg(f["camera"]["control_rot"][0]) for f in frames]
        p_span = round(max(ctrl_ps) - min(ctrl_ps), 2) if ctrl_ps else 0.0
        checks.append({"check": "slope_moved_and_climbed", "pass": max_spd2 >= 100.0 and (max_z - min_z) >= 12.0, "detail": f"spd={max_spd2} dz={round(max_z-min_z,1)}cm"})
        checks.append({"check": "slope_pitch_view_responded", "pass": p_span >= 25.0, "detail": f"pitch_span={p_span}deg"})
        if species == "Dog":
            # Real terrain clearance check: |paw_world_z - ground_z_below_paw| <= 4.0 cm during grounded stance
            clearances: list[float] = []
            for paw in scen_lib.DOG_PAW_BONES:
                for a, b in zip(frames, frames[1:]):
                    dt = b["t"] - a["t"]
                    if dt <= 1e-4 or b["capsule"]["bIsFalling"]:
                        continue
                    wa = a.get("bones_world", {}).get(paw)
                    wb = b.get("bones_world", {}).get(paw)
                    gz = (b.get("collision_audit") or {}).get("paw_ground_z", {}).get(paw)
                    if wa and wb and gz is not None:
                        vz = abs(wb[2] - wa[2]) / dt
                        if vz <= 15.0:
                            clearances.append(abs(wb[2] - float(gz)))
            if not clearances:
                checks.append({"check": "dog_4paw_slope_ground_clearance_le_4cm", "pass": False, "detail": "0_grounded_paw_traces"})
            else:
                clearances.sort()
                med_clr = round(clearances[len(clearances) // 2], 3)
                p90_clr = round(clearances[int(0.9 * (len(clearances) - 1))], 3)
                checks.append({"check": "dog_4paw_slope_ground_clearance_le_4cm", "pass": med_clr <= 4.0 and p90_clr <= 8.0, "detail": f"med={med_clr}cm p90={p90_clr}cm n={len(clearances)}"})

    elif sid.startswith("S07c_"):
        mj = _measure_p0_16_multi_jump_no_air_walk(frames)
        landed = not frames[-1]["capsule"]["bIsFalling"]
        checks.append({
            "check": "gate_p0_g16_multi_jump_no_air_walk_float",
            "pass": (mj["n_jumps"] >= 3 and mj["max_air_h_cm"] >= 35.0 and mj["min_air_vz"] <= -180.0 and mj["gravity_ok"] and not mj["bad_air_walk"] and not mj["bad_trav"] and landed),
            "detail": f"jumps={mj['n_jumps']} max_h={mj['max_air_h_cm']}cm min_vz={mj['min_air_vz']} dvz_dt={mj['med_dvz_dt']} grav={mj['gravity_ok']} landed={landed} bad_walk={mj['bad_air_walk']} bad_trav={mj['bad_trav']}",
        })
        if species == "Human" and arch in ("GASP", "ALS-GASP"):
            p23 = _measure_p0_23_moving_jump_no_air_walk(frames)
            checks.append({
                "check": "gate_p0_g23_moving_jump_no_air_walk",
                "pass": bool(p23["had_air"] and not p23["bad_air_walk"] and not p23["bad_trav"]),
                "detail": f"air_frames={p23['n_air_frames']} bad_walk={p23['bad_air_walk']} bad_trav={p23['bad_trav']}",
            })

    elif sid.startswith("S07_"):
        had_air = any(f["capsule"]["bIsFalling"] for f in frames)
        landed = not frames[-1]["capsule"]["bIsFalling"]
        checks.append({"check": "entered_air_and_landed", "pass": had_air and landed and (max_z - min_z) >= 25.0, "detail": f"air={had_air} landed={landed} dz={round(max_z-min_z,1)}"})
        if species == "Human" and arch in ("GASP", "ALS-GASP"):
            p23 = _measure_p0_23_moving_jump_no_air_walk(frames)
            checks.append({
                "check": "gate_p0_g23_moving_jump_no_air_walk",
                "pass": bool(p23["had_air"] and not p23["bad_air_walk"] and not p23["bad_trav"]),
                "detail": f"air_frames={p23['n_air_frames']} bad_walk={p23['bad_air_walk']} bad_trav={p23['bad_trav']}",
            })

    elif sid.startswith("S08") or sid.startswith("S09"):
        obs = meta.get("obstacle") or {}
        aabb = obs.get("aabb")
        # Check interior clipping AFTER initial approach (when t >= 0.40 and capsule near obstacle)
        pens = [
            f.get("collision_audit", {}).get("penetration_cm", 0.0)
            for f in frames
            if f["t"] >= 0.40
        ]
        max_pen = round(max(pens), 3) if pens else 0.0
        if species == "Human" and aabb:
            lc = _measure_limb_aabb_clipping(frames, aabb)
            rb_move_none_mantle = any(
                "MOVE_NONE" in str(f["capsule"].get("movement_mode") or "").upper()
                and (
                    bool((f.get("anim_state") or {}).get("bIsMantling"))
                    or "mantle" in str((f.get("anim_state") or {}).get("active_montage") or "").lower()
                )
                for f in frames
                if f["t"] >= 0.40
            )
            ra_move_none_overlap = False
            ra_max_pen = 0.0
            if ra_frames:
                ra_pens = [float((f.get("collision_audit") or {}).get("penetration_cm", 0.0)) for f in ra_frames if float(f.get("t", 0.0)) >= 0.40]
                ra_max_pen = max(ra_pens) if ra_pens else 0.0
                ra_move_none_overlap = (ra_max_pen > 2.0) and any(
                    "MOVE_NONE" in str((f.get("capsule") or {}).get("movement_mode") or "").upper()
                    for f in ra_frames
                    if float(f.get("t", 0.0)) >= 0.40
                )
            if sid.startswith("S08") and arch in ("GASP", "ALS-GASP"):
                checks.append({"check": "zero_obstacle_clipping", "pass": lc["unapproved_max_cm"] == 0.0, "detail": f"limb_unapproved={lc['unapproved_max_cm']}cm cap_pen={max_pen}cm(DisableCollision)"})
            elif sid.startswith("S09") and arch == "ALS" and rb_move_none_mantle and ra_move_none_overlap:
                checks.append({"check": "zero_obstacle_clipping", "pass": lc["unapproved_max_cm"] == 0.0, "detail": f"limb_unapproved={lc['unapproved_max_cm']}cm cap_pen={max_pen}cm(MOVE_NONE_Mantle ra_pen={round(ra_max_pen,2)}cm)"})
            else:
                checks.append({"check": "zero_obstacle_clipping", "pass": max_pen <= 2.0, "detail": f"max_pen={max_pen}cm"})
            checks.append({"check": "gate_p0_g3_multi_limb_aabb_clipping", "pass": lc["unapproved_max_cm"] == 0.0, "detail": f"unapproved={lc['unapproved_max_cm']}cm raw_max={lc['raw_max_cm']}cm ({lc['worst']})"})
        else:
            checks.append({"check": "zero_obstacle_clipping", "pass": max_pen <= 2.0, "detail": f"max_pen={max_pen}cm"})
        if sid.startswith("S08"):
            if aabb:
                axis = obs.get("axis", "x")
                far_edge = aabb["max"][0] if axis == "x" else aabb["max"][1]
                end_coord = end_loc[0] if axis == "x" else end_loc[1]
                ground_z = obs.get("bot_z", 0.0) + frames[-1]["capsule"]["cap_hh"]
                checks.append({"check": "vault_cleared_to_back_floor", "pass": end_coord >= far_edge + 20.0 and abs(end_z - ground_z) <= 5.0, "detail": f"end={round(end_coord,1)} far={far_edge} end_z={end_z} tgt_z={round(ground_z,1)}"})
            if species == "Human":
                checks.append({"check": "p0_s08_no_velocity_teleport", "pass": max_spd3 <= 1200.0, "detail": f"max_spd3={max_spd3}cm/s"})
            if sid.startswith("S08_"):
                if species == "Human" and arch in ("GASP", "ALS-GASP"):
                    has_hurdle = any(k in m.lower() for m in montages for k in ("hurdle", "vault"))
                    checks.append({"check": "s08_hurdle_montage_selected", "pass": has_hurdle, "detail": f"montages={montages}"})
                    pv = _measure_p0_11_post_vault_walk(frames, w_rel_t=float(meta.get("w_release_t") or 2.40))
                    checks.append({
                        "check": "p0_11_immediate_post_vault_walk",
                        "pass": bool(pv["detected"] and pv["walk_mode_ok"] and pv["resume_delay_s"] <= 0.15 and pv["walk_dist_cm"] >= 15.0 and pv["max_spd2"] >= 150.0),
                        "detail": f"t_end={pv['t_trav_end']} delay={pv['resume_delay_s']}s dist={pv['walk_dist_cm']}cm spd={pv['max_spd2']}",
                    })
                elif species == "Human" and arch == "ALS":
                    lr = _measure_p0_13_als_post_vault_leg_recovery(frames, w_rel_t=float(meta.get("w_release_t") or 2.40))
                    checks.append({
                        "check": "p0_13_als_post_vault_leg_recovery",
                        "pass": bool(lr["detected"] and lr["walk_ok"] and lr["walk_dist_cm"] >= 15.0 and min(lr["foot_l_span_cm"], lr["foot_r_span_cm"]) >= 15.0),
                        "detail": f"foot_l={lr['foot_l_span_cm']}cm foot_r={lr['foot_r_span_cm']}cm dist={lr['walk_dist_cm']}cm walk={lr['walk_ok']}",
                    })
            elif species == "Human" and arch in ("GASP", "ALS-GASP"):
                has_trav = any(k in m.lower() for m in montages for k in ("hurdle", "vault", "mantle"))
                checks.append({"check": "s08_variant_montage_selected", "pass": has_trav, "detail": f"entry={meta.get('entry_speed')} montages={montages}"})
                if sid.startswith(("S08e_", "S08b_")):
                    w_rel_12 = float(meta.get("w_release_t") or 3.05)
                    zf = _measure_p0_12_crouch_vault_zero_float(frames, obs, w_rel_t=w_rel_12)
                    ball_ok = (zf["max_ball_gap_cm"] <= 6.0) if zf["max_ball_gap_cm"] < 900.0 else (zf["max_foot_gap_cm"] <= 14.0)
                    checks.append({
                        "check": "p0_12_crouch_vault_zero_float",
                        "pass": bool(zf["detected"] and zf["walk_ok"] and zf["stance_ok"] and ball_ok and zf["max_foot_gap_cm"] <= 14.0 and zf["max_cap_hover_cm"] <= 3.0 and (w_rel_12 < 2.80 or zf["post_dur_s"] >= 0.85)),
                        "detail": f"ball_gap={zf['max_ball_gap_cm']}cm foot_gap={zf['max_foot_gap_cm']}cm cap_hover={zf['max_cap_hover_cm']}cm post_dur={zf['post_dur_s']}s stance={zf['stance_ok']} walk={zf['walk_ok']}",
                    })
        elif sid.startswith("S09") and aabb:
            top_target = obs.get("top_z", 100.0) + frames[-1]["capsule"]["cap_hh"]
            z_err = round(abs(end_z - top_target), 2)
            checks.append({"check": "mantle_resting_z_le_3cm", "pass": z_err <= 3.0, "detail": f"end_z={end_z} target={round(top_target,2)} err={z_err}cm"})
            if species == "Human":
                cm = _extract_climb_metrics(frames, obs)
                has_trav_m = any(k in m.lower() for m in montages for k in ("mantle", "climb", "traversal"))
                checks.append({"check": "s09_mantle_montage_active", "pass": has_trav_m, "detail": f"montages={montages} dur_m={cm['dur_montage']}s rate={cm['climb_rate_cm_s']}cm/s"})
                if sid.startswith("S09a_") and arch == "ALS":
                    lr = _measure_p0_13_als_post_vault_leg_recovery(frames, w_rel_t=float(meta.get("w_release_t") or 2.15))
                    checks.append({
                        "check": "p0_13_als_post_vault_leg_recovery",
                        "pass": bool(lr["detected"] and lr["walk_ok"] and lr["walk_dist_cm"] >= 15.0 and min(lr["foot_l_span_cm"], lr["foot_r_span_cm"]) >= 15.0),
                        "detail": f"foot_l={lr['foot_l_span_cm']}cm foot_r={lr['foot_r_span_cm']}cm dist={lr['walk_dist_cm']}cm walk={lr['walk_ok']}",
                    })
                if sid.startswith("S09b_") and arch in ("GASP", "ALS-GASP"):
                    has_climb = any("climb" in m.lower() for m in montages)
                    checks.append({"check": "s09b_climb_montage_and_duration", "pass": has_climb and cm["dur_montage"] >= 1.20 and cm["dur_z"] >= 0.45, "detail": f"montages={montages} dur_m={cm['dur_montage']}s dur_z={cm['dur_z']}s rate={cm['climb_rate_cm_s']}cm/s"})
                if arch in ("GASP", "ALS-GASP"):
                    p25 = _measure_p0_25_climb_hand_ledge_contact(frames, scen)
                    checks.append({
                        "check": "gate_p0_g25_climb_hand_ledge_contact_standalone",
                        "pass": bool(p25["detected"] and p25["min_below"] >= -12.0 and p25["mean_above"] <= 11.0 and p25["max_above"] <= 19.5),
                        "detail": f"n={p25['n']} mean={p25['mean_above']}<=11.0 p90={p25['p90_above']} max={p25['max_above']}<=19.5 min={p25['min_below']}>=-12.0",
                    })

    elif sid.startswith("S10_SlideCancel"):
        t_cancel_30 = float(meta.get("cancel_trigger_t") or meta.get("jump_trigger_t") or 0.95)
        scj = _measure_p0_15_slide_cancel_jump(frames, t_jump=t_cancel_30)
        step30_lim = 30.0 if (species == "Human" and arch == "ALS") else 38.0
        g30_ok = bool(
            scj["slide_canceled"]
            and (not scj["air"])
            and scj["jump_frames"] == 0
            and scj["clear_delay_s"] <= 0.10
            and scj["mesh_z_restored"]
            and scj["exit_step30_deg"] <= step30_lim
            and scj["exit_pel_dz30_cm"] <= 12.0
            and scj["post_move_ok"]
        )
        g30_det = (
            f"slide_canceled={scj['slide_canceled']} clear={scj['clear_delay_s']}s rest={scj['restore_delay_s']}s "
            f"air={scj['air']}(n={scj['n_air_frames']}) jump_frames={scj['jump_frames']} mesh_z_ok={scj['mesh_z_restored']} "
            f"step30={scj['exit_step30_deg']}<={step30_lim} pel_dz={scj['exit_pel_dz30_cm']}<=12 post_move={scj['post_move_ok']}"
        )
        checks.append({"check": "gate_p0_g15_slide_cancel_jump", "pass": g30_ok, "detail": g30_det})
        checks.append({"check": "gate_p0_g30_slide_cancel_to_stand", "pass": g30_ok, "detail": g30_det})
        if species == "Human" and arch == "ALS":
            ex29 = _measure_p0_29_als_slide_exit(frames, t_start_hint=max(0.0, t_cancel_30 - 0.04), min_pair_t=t_cancel_30)
            checks.append({
                "check": "gate_p0_g29_als_slide_exit_smoothness",
                "pass": bool(ex29["detected"] and ex29["max_bone_step_deg"] <= 30.0 and ex29["max_pel_dz_cm"] <= 12.0 and ex29["max_mesh_dz_cm"] <= 12.0),
                "detail": f"n_exits={ex29['n_exits']} step30={ex29['max_bone_step_deg']}<=30 pel_dz={ex29['max_pel_dz_cm']}<=12 mesh_dz={ex29['max_mesh_dz_cm']}<=12 ({ex29['worst']})",
            })

    elif sid.startswith("S10_"):
        obs = meta.get("obstacle") or {}
        slide_frames = [
            f for f in frames
            if f["t"] <= 2.15 or f["capsule"]["cap_hh"] < 75.0 or bool((f.get("anim_state") or {}).get("bIsSliding"))
        ]
        foot_zs_slide = [
            f["bones_world"][bn][2]
            for f in slide_frames
            for bn in ("foot_l", "foot_r")
            if bn in f.get("bones_world", {})
        ]
        foot_zs_all = [
            f["bones_world"][bn][2]
            for f in frames
            for bn in ("foot_l", "foot_r")
            if bn in f.get("bones_world", {})
        ]
        max_foot_z_slide = round(max(foot_zs_slide), 2) if foot_zs_slide else 999.0
        max_foot_z_all = round(max(foot_zs_all), 2) if foot_zs_all else 999.0
        hh_lim_10 = 52.0 if arch == "ALS" else 62.0
        checks.append({"check": "slide_capsule_shrink", "pass": min_hh <= hh_lim_10, "detail": f"min_hh={min_hh}cm lim={hh_lim_10}"})
        checks.append({
            "check": "slide_foot_z_le_65cm",
            "pass": max_foot_z_slide <= 65.0 and max_foot_z_all <= 85.0,
            "detail": f"slide_max_foot_z={max_foot_z_slide}cm all_max_foot_z={max_foot_z_all}cm",
        })
        if obs.get("beam_far_x") is not None:
            checks.append({"check": "passed_under_beam", "pass": end_loc[0] >= float(obs["beam_far_x"]) + 20.0, "detail": f"end_x={round(end_loc[0],1)} beam_far={obs['beam_far_x']}"})
        if species == "Human" and arch in ("GASP", "ALS-GASP"):
            p8 = _measure_p0_8_slide_ground_contact(frames, is_slope=False)
            checks.append({
                "check": "p0_8_slide_ground_contact_no_float",
                "pass": bool(p8["detected"] and p8["min_foot_rel_cm"] >= -8.0 and p8["p95_foot_rel_cm"] <= 18.0 and p8["p95_pelvis_rel_cm"] <= 78.0 and p8["p95_cap_hover_cm"] <= 8.5),
                "detail": f"foot_rel=[{p8['min_foot_rel_cm']}, p95={p8['p95_foot_rel_cm']}]cm pel_p95={p8['p95_pelvis_rel_cm']}cm cap_hover={p8['p95_cap_hover_cm']}cm n={p8['n']}",
            })
            tr_s = _measure_slide_entry_transition(frames)
            checks.append({
                "check": "gate_p0_g6_slide_entry_transition",
                "pass": bool(tr_s["detected"]) and float(tr_s["max_entry_step_deg"]) <= 28.0,
                "detail": f"onset={tr_s['t_onset']}s max_step={tr_s['max_entry_step_deg']}deg jerk={tr_s['entry_jerk_rms_deg']} ({tr_s.get('worst','')}) seqs={tr_s['entry_seqs']}",
            })
        elif species == "Human" and arch == "ALS":
            tr_s = _measure_slide_entry_transition(frames)
            checks.append({
                "check": "gate_p0_g19_als_slide_entry_smoothness",
                "pass": bool(tr_s["detected"]) and float(tr_s["max_entry_step_deg"]) <= 28.0 and int(tr_s.get("n_entry_frames", 0)) >= 2,
                "detail": f"onset={tr_s['t_onset']}s max_step={tr_s['max_entry_step_deg']}deg jerk={tr_s['entry_jerk_rms_deg']} n={tr_s.get('n_entry_frames',0)} ({tr_s.get('worst','')}) seqs={tr_s['entry_seqs']}",
            })
        if species == "Human":
            fz_s10 = _measure_slide_floor_clipping(frames, scen)
            checks.append({
                "check": "gate_p0_g14_slide_floor_z_no_clip",
                "pass": bool(fz_s10["detected"] and fz_s10["min_foot_rel_cm"] >= -1.5 and fz_s10["min_pelvis_rel_cm"] >= 15.0),
                "detail": f"min_foot_rel={fz_s10['min_foot_rel_cm']}cm(>=-1.5) min_pel_rel={fz_s10['min_pelvis_rel_cm']}cm(>=15.0) n={fz_s10['n']} {fz_s10['worst_foot']} {fz_s10['worst_pelvis']}",
            })
            if arch == "ALS":
                checks.append(_evaluate_p0_24_standalone(frames, scen))
                ex29 = _measure_p0_29_als_slide_exit(frames)
                checks.append({
                    "check": "gate_p0_g29_als_slide_exit_smoothness",
                    "pass": bool(ex29["detected"] and ex29["max_bone_step_deg"] <= 30.0 and ex29["max_pel_dz_cm"] <= 12.0 and ex29["max_mesh_dz_cm"] <= 12.0),
                    "detail": f"n_exits={ex29['n_exits']} step30={ex29['max_bone_step_deg']}<=30 pel_dz={ex29['max_pel_dz_cm']}<=12 mesh_dz={ex29['max_mesh_dz_cm']}<=12 ({ex29['worst']})",
                })

    elif sid.startswith("S06b_"):
        up_w = meta.get("uphill_win") or (0.20, 2.25)
        dn_w = meta.get("downhill_win") or (2.80, 4.20)
        up_fs = [f for f in frames if up_w[0] <= f["t"] <= up_w[1]]
        dn_fs = [f for f in frames if dn_w[0] <= f["t"] <= dn_w[1]]
        up_dz = round(max((f["capsule"]["loc"][2] for f in up_fs), default=0.0) - min((f["capsule"]["loc"][2] for f in up_fs), default=0.0), 2)
        dn_dz = round(max((f["capsule"]["loc"][2] for f in dn_fs), default=0.0) - min((f["capsule"]["loc"][2] for f in dn_fs), default=0.0), 2)
        yaws_turn = unwrap_series([f["capsule"]["rot"][1] for f in frames if 2.0 <= f["t"] <= 3.1])
        turn_span = round(max(yaws_turn) - min(yaws_turn), 2) if yaws_turn else 0.0
        # Grounded slope stance-skate using slope-plane foot height during stopped/stance frames on ramp
        site_s = scen.get("site") or {}
        ang_s = float(site_s.get("ang") or 15.0)
        yaw_sr = math.radians(float(site_s.get("yaw") or 0.0))
        tan_s = math.tan(math.radians(ang_s))
        dx_s, dy_s = math.cos(yaw_sr), math.sin(yaw_sr)

        def _slope_foot_h(fr: dict[str, Any], bname: str) -> float | None:
            fw = fr.get("bones_world", {}).get(bname)
            if not fw:
                return None
            cl = fr["capsule"]["loc"]
            along = (fw[0] - cl[0]) * dx_s + (fw[1] - cl[1]) * dy_s
            return fw[2] - ((cl[2] - fr["capsule"]["cap_hh"]) + along * tan_s)

        turn_ex = meta.get("turn_ex_win") or (2.20, 2.85)
        tx0, tx1 = float(turn_ex[0]), float(turn_ex[1])
        all_hs = [
            _slope_foot_h(f, bn)
            for f in frames
            if not (tx0 <= float(f["t"]) <= tx1)
            for bn in foot_bones
        ]
        valid_hs = [h for h in all_hs if h is not None]
        h_min = min(valid_hs) if valid_hs else 0.0
        slope_skate_vals: list[float] = []
        for spd_lim in (30.0, 250.0):
            slope_skate_vals = []
            for fb_n in foot_bones:
                for a, b in zip(frames, frames[1:]):
                    if (tx0 <= float(a["t"]) <= tx1) or (tx0 <= float(b["t"]) <= tx1):
                        continue
                    dt = b["t"] - a["t"]
                    if not (0.004 <= dt <= 0.05) or a["capsule"]["bIsFalling"] or b["capsule"]["bIsFalling"]:
                        continue
                    if b["capsule"]["spd2"] > spd_lim:
                        continue
                    ha, hb = _slope_foot_h(a, fb_n), _slope_foot_h(b, fb_n)
                    if ha is not None and hb is not None and ha <= h_min + 3.0 and hb <= h_min + 3.0:
                        wa, wb = a["bones_world"][fb_n], b["bones_world"][fb_n]
                        slope_skate_vals.append(vec3_dist(wa, wb) / dt)
            if len(slope_skate_vals) >= 6:
                break
        slope_skate_vals.sort()
        med_skate = round(slope_skate_vals[len(slope_skate_vals) // 2], 3) if slope_skate_vals else 999.0
        checks.append({"check": "slope_uphill_and_downhill_traversed", "pass": max_spd2 >= 420.0 and up_dz >= 35.0 and dn_dz >= 30.0 and turn_span >= 140.0, "detail": f"max_spd={max_spd2} up_dz={up_dz} dn_dz={dn_dz} turn={turn_span}deg"})
        checks.append({"check": "stance_skate_le_4cm_s", "pass": med_skate <= 4.0, "detail": f"med={med_skate}cm/s n={len(slope_skate_vals)}"})

    elif sid.startswith("S07b_"):
        fall_dur = 0.0
        max_fall_vz = 0.0
        for a, b in zip(frames, frames[1:]):
            dt = max(0.0, min(0.05, b["t"] - a["t"]))
            if b["capsule"]["bIsFalling"]:
                fall_dur += dt
                max_fall_vz = min(max_fall_vz, float(b["capsule"]["vel"][2]))
        fall_dur = round(fall_dur, 3)
        start_z = round(frames[0]["capsule"]["loc"][2], 2)
        drop_dz = round(start_z - end_z, 2)
        landed = not frames[-1]["capsule"]["bIsFalling"]
        plat = meta.get("platform") or {}
        paabb = plat.get("aabb")
        if species == "Human" and paabb:
            lc_drop = _measure_limb_aabb_clipping(frames, paabb)
            checks.append({"check": "zero_obstacle_clipping", "pass": lc_drop["unapproved_max_cm"] == 0.0, "detail": f"unapproved={lc_drop['unapproved_max_cm']}cm ({lc_drop['worst']})"})
        checks.append({"check": "sustained_dropoff_fall_and_land", "pass": fall_dur >= 0.48 and drop_dz >= 140.0 and landed, "detail": f"fall_dur={fall_dur}s drop_dz={drop_dz}cm min_vz={round(max_fall_vz,1)} landed={landed}"})

    elif sid.startswith("S10b_"):
        obs = meta.get("obstacle") or {}
        up_w = meta.get("uphill_slide_win") or (0.70, 2.00)
        dn_w = meta.get("downhill_slide_win") or (3.00, 4.50)
        up_fs = [f for f in frames if up_w[0] <= f["t"] <= up_w[1]]
        dn_fs = [f for f in frames if dn_w[0] <= f["t"] <= dn_w[1]]
        min_hh_up = round(min((f["capsule"]["cap_hh"] for f in up_fs), default=88.0), 2)
        min_hh_dn = round(min((f["capsule"]["cap_hh"] for f in dn_fs), default=88.0), 2)
        end_hh = round(frames[-1]["capsule"]["cap_hh"], 2)
        hh_lim = 52.0 if arch == "ALS" else 62.0
        ramp_pts_10b = _extract_ground_ramp_pts(frames)
        rel_foot_zs: list[float] = []
        for f in (up_fs + dn_fs):
            if f["capsule"]["cap_hh"] >= 75.0:
                continue
            bw = f.get("bones_world") or {}
            cl = f["capsule"]["loc"]
            cap_bot_z = float(cl[2]) - float(f["capsule"]["cap_hh"])
            for bn in ("foot_l", "foot_r"):
                if bn in bw:
                    p = bw[bn]
                    up_dir, tan_a = _local_ramp_grad_at_xy(
                        ramp_pts_10b,
                        0.5 * (float(cl[0]) + float(p[0])),
                        0.5 * (float(cl[1]) + float(p[1])),
                    )
                    fz_loc = cap_bot_z + ((float(p[0]) - float(cl[0])) * up_dir[0] + (float(p[1]) - float(cl[1])) * up_dir[1]) * tan_a
                    rel_foot_zs.append(float(p[2]) - fz_loc)
        max_rel_foot_z = round(max(rel_foot_zs), 2) if rel_foot_zs else 999.0
        min_rel_foot_z = round(min(rel_foot_zs), 2) if rel_foot_zs else -999.0
        checks.append({"check": "slope_slide_uphill_and_downhill_shrink", "pass": min_hh_up <= hh_lim and min_hh_dn <= hh_lim, "detail": f"up_hh={min_hh_up} dn_hh={min_hh_dn} lim={hh_lim}"})
        checks.append({"check": "slide_capsule_restored", "pass": end_hh >= 80.0, "detail": f"end_hh={end_hh}cm"})
        checks.append({"check": "slide_foot_z_le_65cm_and_zero_ramp_clip", "pass": max_rel_foot_z <= 65.0 and min_rel_foot_z >= -14.0, "detail": f"rel_foot_z=[{min_rel_foot_z}, {max_rel_foot_z}]cm"})
        if arch == "ALS":
            up_sl = [f for f in up_fs if f["capsule"]["cap_hh"] < 75.0 or bool((f.get("anim_state") or {}).get("bIsSliding"))]
            dn_sl = [f for f in dn_fs if f["capsule"]["cap_hh"] < 75.0 or bool((f.get("anim_state") or {}).get("bIsSliding"))]
            up_decel = bool(up_sl) and (up_sl[-1]["capsule"]["spd2"] <= up_sl[0]["capsule"]["spd2"] - 30.0 or min(f["capsule"]["spd2"] for f in up_sl) <= 0.80 * max(1.0, up_sl[0]["capsule"]["spd2"]))
            dn_boost = bool(dn_sl) and max(f["capsule"]["spd2"] for f in dn_sl) >= 420.0
            checks.append({"check": "als_slope_slide_uphill_decel_downhill_boost", "pass": up_decel and dn_boost, "detail": f"up_decel={up_decel} dn_boost={dn_boost} dn_max={round(max((f['capsule']['spd2'] for f in dn_sl), default=0.0),1)}"})
            tr_up = _measure_slide_entry_transition([f for f in frames if f["t"] <= 2.15])
            tr_dn = _measure_slide_entry_transition([f for f in frames if f["t"] >= 2.35])
            checks.append({
                "check": "gate_p0_g19_als_slide_entry_smoothness",
                "pass": bool(tr_up["detected"] and tr_dn["detected"]) and float(tr_up["max_entry_step_deg"]) <= 32.0 and float(tr_dn["max_entry_step_deg"]) <= 32.0,
                "detail": f"up={tr_up['max_entry_step_deg']}deg dn={tr_dn['max_entry_step_deg']}deg",
            })
        elif arch in ("GASP", "ALS-GASP"):
            p8 = _measure_p0_8_slide_ground_contact(frames, is_slope=True)
            checks.append({
                "check": "p0_8_slide_ground_contact_no_float",
                "pass": bool(p8["detected"] and p8["min_foot_rel_cm"] >= -14.0 and p8["p95_foot_rel_cm"] <= 20.0 and p8["p95_pelvis_rel_cm"] <= 84.0),
                "detail": f"foot_rel=[{p8['min_foot_rel_cm']}, p95={p8['p95_foot_rel_cm']}]cm pel_p95={p8['p95_pelvis_rel_cm']}cm n={p8['n']}",
            })
            tr_up = _measure_slide_entry_transition([f for f in frames if f["t"] <= 2.15])
            tr_dn = _measure_slide_entry_transition([f for f in frames if f["t"] >= 2.35])
            g6_up_ok = bool(tr_up["detected"]) and float(tr_up["max_entry_step_deg"]) <= 34.0
            g6_dn_ok = bool(tr_dn["detected"]) and float(tr_dn["max_entry_step_deg"]) <= 34.0
            checks.append({
                "check": "gate_p0_g6_slide_entry_transition",
                "pass": g6_up_ok and g6_dn_ok,
                "detail": f"up={tr_up['max_entry_step_deg']}deg dn={tr_dn['max_entry_step_deg']}deg",
            })
        if species == "Human":
            fz_s10b = _measure_slide_floor_clipping(frames, scen)
            checks.append({
                "check": "gate_p0_g14_slide_floor_z_no_clip",
                "pass": bool(fz_s10b["detected"] and fz_s10b["min_foot_rel_cm"] >= -1.5 and fz_s10b["min_pelvis_rel_cm"] >= 15.0),
                "detail": f"min_foot_rel={fz_s10b['min_foot_rel_cm']}cm(>=-1.5) min_pel_rel={fz_s10b['min_pelvis_rel_cm']}cm(>=15.0) n={fz_s10b['n']} {fz_s10b['worst_foot']} {fz_s10b['worst_pelvis']}",
            })
            if arch == "ALS":
                checks.append(_evaluate_p0_24_standalone(frames, scen))
                ex29 = _measure_p0_29_als_slide_exit(frames)
                checks.append({
                    "check": "gate_p0_g29_als_slide_exit_smoothness",
                    "pass": bool(ex29["detected"] and ex29["max_bone_step_deg"] <= 30.0 and ex29["max_pel_dz_cm"] <= 12.0 and ex29["max_mesh_dz_cm"] <= 12.0),
                    "detail": f"n_exits={ex29['n_exits']} step30={ex29['max_bone_step_deg']}<=30 pel_dz={ex29['max_pel_dz_cm']}<=12 mesh_dz={ex29['max_mesh_dz_cm']}<=12 ({ex29['worst']})",
                })

    elif sid.startswith("S10c_"):
        gate_w = meta.get("walk_run_gate_win") or (0.0, 1.32)
        sp_w = meta.get("sprint_slide_win") or (2.05, 4.85)
        gate_fs = [f for f in frames if gate_w[0] <= float(f["t"]) <= gate_w[1]]
        walk_run_blocked = bool(gate_fs) and all((not bool((f.get("anim_state") or {}).get("bIsSliding"))) and float(f["capsule"]["cap_hh"]) >= 80.0 for f in gate_fs)
        run_phase_spd = round(max((float(f["capsule"]["spd2"]) for f in gate_fs if 0.65 <= float(f["t"]) <= 1.30), default=0.0), 1)
        sp_fs = [f for f in frames if sp_w[0] <= float(f["t"]) <= sp_w[1]]
        sl_fs = [f for f in sp_fs if bool((f.get("anim_state") or {}).get("bIsSliding")) or float(f["capsule"]["cap_hh"]) <= 55.0]
        entered = bool(sl_fs) and min(float(f["capsule"]["cap_hh"]) for f in sp_fs) <= 52.0
        sl_dur = round(float(sl_fs[-1]["t"]) - float(sl_fs[0]["t"]), 3) if len(sl_fs) >= 2 else 0.0
        last_sl_t = float(sl_fs[-1]["t"]) if sl_fs else 999.0
        after_fs = [f for f in sp_fs if float(f["t"]) > last_sl_t]
        exited = bool(after_fs) and (not bool((frames[-1].get("anim_state") or {}).get("bIsSliding"))) and float(frames[-1]["capsule"]["cap_hh"]) >= 82.0
        exit_spd = round(float(after_fs[0]["capsule"]["spd2"]), 1) if after_fs else 999.0
        end_spd = round(float(frames[-1]["capsule"]["spd2"]), 1)
        sl_min_fzs = [min(float(f["bones_world"][bn][2]) - (float(f["capsule"]["loc"][2]) - float(f["capsule"]["cap_hh"])) for bn in ("foot_l", "foot_r") if bn in (f.get("bones_world") or {})) for f in sl_fs if any(bn in (f.get("bones_world") or {}) for bn in ("foot_l", "foot_r"))]
        end_fzs = [float(frames[-1]["bones_world"][bn][2]) - (float(frames[-1]["capsule"]["loc"][2]) - float(frames[-1]["capsule"]["cap_hh"])) for bn in ("foot_l", "foot_r") if bn in (frames[-1].get("bones_world") or {})]
        max_sl_fz = round(max(sl_min_fzs), 2) if sl_min_fzs else 999.0
        max_end_fz = round(max(end_fzs), 2) if end_fzs else 999.0
        p14_ok = bool(walk_run_blocked and run_phase_spd >= 280.0 and entered and sl_dur >= 0.45 and exited and exit_spd <= 250.0 and end_spd <= 25.0 and max_sl_fz <= 6.0 and max_end_fz <= 25.0)
        checks.append({
            "check": "p0_14_als_sprint_gate_and_natural_decel",
            "pass": p14_ok,
            "detail": f"gate_blocked={walk_run_blocked}(run={run_phase_spd}) entered={entered} dur={sl_dur}s exited={exited} exit_spd={exit_spd} end_spd={end_spd} end_hh={round(frames[-1]['capsule']['cap_hh'],1)} sl_fz={max_sl_fz} end_fz={max_end_fz}",
        })
        tr_10c = _measure_slide_entry_transition(sp_fs)
        checks.append({
            "check": "gate_p0_g19_als_slide_entry_smoothness",
            "pass": bool(tr_10c["detected"]) and float(tr_10c["max_entry_step_deg"]) <= 28.0 and int(tr_10c.get("n_entry_frames", 0)) >= 2,
            "detail": f"onset={tr_10c['t_onset']}s max_step={tr_10c['max_entry_step_deg']}deg jerk={tr_10c['entry_jerk_rms_deg']} n={tr_10c.get('n_entry_frames',0)} ({tr_10c.get('worst','')}) seqs={tr_10c['entry_seqs']}",
        })
        fz_s10c = _measure_slide_floor_clipping(frames, scen)
        checks.append({
            "check": "gate_p0_g14_slide_floor_z_no_clip",
            "pass": bool(fz_s10c["detected"] and fz_s10c["min_foot_rel_cm"] >= -1.5 and fz_s10c["min_pelvis_rel_cm"] >= 15.0),
            "detail": f"min_foot_rel={fz_s10c['min_foot_rel_cm']}cm(>=-1.5) min_pel_rel={fz_s10c['min_pelvis_rel_cm']}cm(>=15.0) n={fz_s10c['n']} {fz_s10c['worst_foot']} {fz_s10c['worst_pelvis']}",
        })
        if species == "Human" and arch == "ALS":
            checks.append(_evaluate_p0_24_standalone(frames, scen))
            ex29 = _measure_p0_29_als_slide_exit(frames)
            checks.append({
                "check": "gate_p0_g29_als_slide_exit_smoothness",
                "pass": bool(ex29["detected"] and ex29["max_bone_step_deg"] <= 30.0 and ex29["max_pel_dz_cm"] <= 12.0 and ex29["max_mesh_dz_cm"] <= 12.0),
                "detail": f"n_exits={ex29['n_exits']} step30={ex29['max_bone_step_deg']}<=30 pel_dz={ex29['max_pel_dz_cm']}<=12 mesh_dz={ex29['max_mesh_dz_cm']}<=12 ({ex29['worst']})",
            })

    elif sid.startswith("S12_"):
        rg_wins = meta.get("ragdoll_wins") or [(0.60, 2.15), (5.30, 6.85)]
        gu_wins = meta.get("getup_wins") or [(2.20, 3.95), (6.90, 8.35)]
        post_wins = meta.get("post_wins") or [(4.00, 4.45), (8.40, 8.90)]
        rg_phase_ok: list[bool] = []
        settle_spds: list[float] = []
        rg_min_pel_zs: list[float] = []
        max_cap_pel_xy = 0.0
        faceup_mismatches: list[str] = []
        faceup_vals_by_phase: list[bool | None] = []
        getup_montages: list[str] = []
        premature_move_bad = False
        reattach_errs: list[float] = []
        for idx_p, (rw0, rw1) in enumerate(rg_wins):
            rfs = [f for f in frames if rw0 <= f["t"] <= rw1]
            entered = any(bool((f.get("anim_state") or {}).get("bIsRagdoll")) for f in rfs)
            rg_phase_ok.append(entered)
            phase_pel_zs: list[float] = []
            if rfs:
                tail = [f for f in rfs if f["t"] >= rw1 - 0.35] or rfs[-3:]
                settle_spds.append(round(min(f["capsule"]["spd3"] for f in tail), 2))
                for f in rfs:
                    if not (f.get("anim_state") or {}).get("bIsRagdoll"):
                        continue
                    pw = (f.get("bones_world") or {}).get("pelvis")
                    if pw:
                        phase_pel_zs.append(float(pw[2]))
                        dxy = math.hypot(f["capsule"]["loc"][0] - pw[0], f["capsule"]["loc"][1] - pw[1])
                        max_cap_pel_xy = max(max_cap_pel_xy, dxy)
                last_rg = next((f for f in reversed(rfs) if (f.get("anim_state") or {}).get("bIsRagdoll")), rfs[-1])
                fu_prop = (last_rg.get("anim_state") or {}).get("bRagdollFaceUp")
                fu_exp = (last_rg.get("anim_state") or {}).get("pelvis_face_up")
                faceup_vals_by_phase.append(bool(fu_prop) if fu_prop is not None else None)
                if fu_prop is not None and fu_exp is not None and bool(fu_prop) != bool(fu_exp):
                    faceup_mismatches.append(f"p{idx_p}:prop={fu_prop}!=exp={fu_exp}")
            rg_min_pel_zs.append(round(min(phase_pel_zs), 2) if phase_pel_zs else 999.0)
            gw0, gw1 = gu_wins[idx_p]
            gfs = [f for f in frames if gw0 <= f["t"] <= gw1]
            ms_gu = [str((f.get("anim_state") or {}).get("active_montage") or "") for f in gfs if "getup" in str((f.get("anim_state") or {}).get("active_montage") or "").lower()]
            if ms_gu:
                getup_montages.append(ms_gu[0])
            # Premature move input occurs 0.30..0.48s into GetUp; capsule speed must stay low while bIsGettingUp is True
            for f in gfs:
                if (f.get("anim_state") or {}).get("bIsGettingUp") and f["capsule"]["spd2"] > 120.0:
                    premature_move_bad = True
            if gfs:
                merr = (gfs[-1].get("anim_state") or {}).get("mesh_cap_xy_cm")
                if merr is not None:
                    reattach_errs.append(float(merr))
        post_ok = all(
            any(f["capsule"]["spd2"] >= 110.0 and not (f.get("anim_state") or {}).get("bIsRagdoll") and not (f.get("anim_state") or {}).get("bIsGettingUp") for f in frames if pw0 <= f["t"] <= pw1)
            for pw0, pw1 in post_wins
        )
        max_settle = round(max(settle_spds), 2) if settle_spds else 999.0
        max_reattach = round(max(reattach_errs), 3) if reattach_errs else 999.0
        max_collapsed_pel_z = round(max(rg_min_pel_zs), 2) if rg_min_pel_zs else 999.0
        has_front = any("front" in m.lower() for m in getup_montages)
        has_back = any("back" in m.lower() for m in getup_montages)
        has_dual_orient = (len({v for v in faceup_vals_by_phase if v is not None}) >= 2)
        checks.append({"check": "ragdoll_triggered_settled_and_tracked", "pass": all(rg_phase_ok) and max_settle < 15.0 and max_cap_pel_xy <= 25.0 and max_collapsed_pel_z <= 35.0, "detail": f"phases={rg_phase_ok} settle_max={max_settle}cm/s cap_pel_xy={round(max_cap_pel_xy,2)}cm min_pel_zs={rg_min_pel_zs}<=35cm"})
        checks.append({"check": "ragdoll_faceup_and_getup_montages", "pass": not faceup_mismatches and len(getup_montages) >= 2 and has_front and (has_back or has_dual_orient) and not premature_move_bad and max_reattach <= 2.0, "detail": f"faceup={faceup_vals_by_phase} faceup_err={faceup_mismatches} montages={getup_montages} front={has_front} back={has_back} premove_bad={premature_move_bad} reattach={max_reattach}cm"})
        checks.append({"check": "post_getup_locomotion_restored", "pass": post_ok, "detail": f"post_ok={post_ok}"})
        s12_sm = _measure_p0_22_s12_getup_smoothness(frames, meta)
        bone_sa_lim = 45.0 if arch == "ALS" else 85.0
        checks.append({
            "check": "gate_p0_g22_ragdoll_getup_smoothness_standalone",
            "pass": bool(
                s12_sm["both_detected"]
                and s12_sm["max_bone_step_deg"] <= bone_sa_lim
                and s12_sm["pel_max_deg"] <= 32.0
                and s12_sm["vel_rms_deg_s"] <= 650.0
                and s12_sm["cap_yaw_max_deg"] <= 8.0
            ),
            "detail": f"step30={s12_sm['max_bone_step_deg']}<={bone_sa_lim}deg pel30={s12_sm['pel_max_deg']}deg(w={s12_sm['pel_world_max_deg']}) vp={s12_sm['vel_peak_deg_s']} vr={s12_sm['vel_rms_deg_s']}deg/s cap_yaw={s12_sm['cap_yaw_max_deg']}deg phases={s12_sm['phases']}",
        })

    elif sid.startswith("S11_"):
        ovs = sorted({int(f["anim_state"].get("overlay_index", 0)) for f in frames})
        checks.append({"check": "overlay_cycled_ge_3", "pass": len(ovs) >= 3, "detail": f"ovs={ovs}"})
        if species == "Human" and arch == "ALS":
            checks.append({"check": "s11_all_13_overlays_cycled", "pass": len(ovs) >= 12 and all(k in ovs for k in range(13)), "detail": f"ovs={ovs}"})
        elif species == "Human" and arch == "ALS-GASP":
            checks.append({"check": "s11_all_9_overlays_cycled", "pass": len(ovs) >= 8 and all(k in ovs for k in range(9)), "detail": f"ovs={ovs}"})
        if species == "Human":
            if arch == "ALS":
                g_errs = [
                    float(f["anim_state"]["grip_err_cm"])
                    for f in frames
                    if int((f.get("anim_state") or {}).get("overlay_index", -1)) == 5
                    and f["anim_state"].get("grip_err_cm") is not None
                    and float(f["anim_state"]["grip_err_cm"]) >= 0.0
                    and (
                        f["anim_state"].get("enable_hand_ik_l") is None
                        or float(f["anim_state"]["enable_hand_ik_l"]) > 0.5
                    )
                ]
            elif arch == "ALS-GASP":
                g_errs_r = [
                    float(f["anim_state"]["grip_err_cm"])
                    for f in frames
                    if int((f.get("anim_state") or {}).get("overlay_index", -1)) in (1, 3)
                    and f["anim_state"].get("grip_err_cm") is not None
                    and float(f["anim_state"]["grip_err_cm"]) >= 0.0
                    and (
                        f["anim_state"].get("enable_hand_ik_l") is None
                        or float(f["anim_state"]["enable_hand_ik_l"]) > 0.5
                    )
                ]
                g_errs = g_errs_r or [
                    float(f["anim_state"]["grip_err_cm"])
                    for f in frames
                    if f["anim_state"].get("grip_err_cm") is not None
                    and float(f["anim_state"]["grip_err_cm"]) >= 0.0
                    and (
                        f["anim_state"].get("enable_hand_ik_l") is None
                        or float(f["anim_state"]["enable_hand_ik_l"]) > 0.5
                    )
                ]
            else:
                g_errs = []
            if not g_errs:
                checks.append({"check": "left_hand_grip_ik_le_1_5cm", "pass": False, "detail": "0_grip_ik_samples"})
            else:
                med_grip = round(sorted(g_errs)[len(g_errs) // 2], 3)
                checks.append({"check": "left_hand_grip_ik_le_1_5cm", "pass": med_grip <= 1.5, "detail": f"med={med_grip}cm n={len(g_errs)}"})
            if arch == "ALS":
                aim_w = meta.get("aim_win") or (5.35, 6.40)
            elif arch == "ALS-GASP":
                aim_w = meta.get("aim_win") or (3.80, 4.85)
            else:
                aim_w = meta.get("aim_win") or (2.80, 3.85)
            aim_win = [f for f in frames if aim_w[0] <= f["t"] <= aim_w[1]]
            angs_l = [a for a in (_leg_seg_angle_deg(f, "bones_comp", "thigh_l", "calf_l") for f in aim_win) if a is not None]
            angs_r = [a for a in (_leg_seg_angle_deg(f, "bones_comp", "thigh_r", "calf_r") for f in aim_win) if a is not None]
            if len(aim_win) < 4 or len(angs_l) < 4 or len(angs_r) < 4:
                checks.append({"check": "crouch_aim_leg_isolation_lt_1deg", "pass": False, "detail": f"insufficient_samples n={len(aim_win)}"})
            else:
                drift = round(max(max(angs_l) - min(angs_l), max(angs_r) - min(angs_r)), 3)
                checks.append({"check": "crouch_aim_leg_isolation_lt_1deg", "pass": drift < 1.0, "detail": f"drift={drift}deg"})
            if arch in ("ALS-GASP", "ALS"):
                cr_s11 = _s11_settled_crouch_pelvis_rel_z(frames, aim_w=aim_w)
                checks.append({
                    "check": "s11_crouch_aim_posture_ok",
                    "pass": bool(cr_s11["detected"] and float(cr_s11["med_pel_rel_cm"]) <= 45.0),
                    "detail": f"pel_rel_med={cr_s11['med_pel_rel_cm']}cm<=45.0 (min={cr_s11['min_pel_rel_cm']},max={cr_s11['max_pel_rel_cm']},n={cr_s11['n']})",
                })
                ov_lo, ov_hi = (5, 12) if arch == "ALS" else (1, 8)
                prop_ok = 0
                prop_bad = 0
                for f in frames:
                    ast = f.get("anim_state") or {}
                    ov = int(ast.get("overlay_index", 0))
                    if ov_lo <= ov <= ov_hi:
                        hp = ast.get("held_prop") or {}
                        pm = str(hp.get("prop_mesh") or "")
                        ps = str(hp.get("attach_socket") or "")
                        pw = hp.get("world_loc")
                        pel = (f.get("bones_world") or {}).get("pelvis")
                        near_ok = bool(pw and pel and vec3_dist(pw, pel) <= 150.0)
                        if pm and ps and ps != "None" and near_ok:
                            prop_ok += 1
                        else:
                            prop_bad += 1
                checks.append({
                    "check": "s11_held_prop_attached",
                    "pass": prop_ok >= 10 and prop_bad == 0,
                    "detail": f"prop_ok={prop_ok} prop_bad={prop_bad}",
                })

    elif sid.startswith("Fish_"):
        if "S01" in sid:
            ctrl_ps = [wrap_deg(f["camera"]["control_rot"][0]) for f in frames]
            checks.append({"check": "fish_cam_pitch_responded", "pass": (max(ctrl_ps) - min(ctrl_ps)) >= 40.0, "detail": f"span={round(max(ctrl_ps)-min(ctrl_ps),1)}deg"})
            checks.append({"check": "swimming_mode", "pass": any(f["capsule"].get("bIsSwimming") for f in frames), "detail": f"swim={any(f['capsule'].get('bIsSwimming') for f in frames)}"})
        elif "S02" in sid:
            checks.append({"check": "moved_3d_gt_80", "pass": max_spd3 >= 80.0, "detail": f"max_spd3={max_spd3}"})
        elif "S03" in sid:
            checks.append({"check": "z_ascend_descend_gt_30", "pass": (max_z - min_z) >= 30.0, "detail": f"dz={round(max_z-min_z,1)}cm"})
        elif "S04" in sid:
            ovs = sorted({int(f["anim_state"].get("overlay_index", 0)) for f in frames})
            checks.append({"check": "fish_overlay_switched", "pass": len(ovs) >= 2, "detail": f"ovs={ovs}"})

    if species == "Human" and arch == "ALS-GASP":
        p21 = _measure_p0_21_alsgasp_no_idle_freeze(sid, frames, checks)
        if p21 is not None:
            checks.append(p21)

    status = "PASS" if all(c["pass"] for c in checks) else "FAIL"
    return {
        "id": sid,
        "parent_id": scen.get("parent_id"),
        "status": status,
        "hz": hz,
        "n_frames": len(frames),
        "max_spd2": max_spd2,
        "max_spd3": max_spd3,
        "min_z": min_z,
        "max_z": max_z,
        "end_z": end_z,
        "min_hh": min_hh,
        "dbs": dbs,
        "montages": montages,
        "seqs": seqs[:10],
        "checks": checks,
    }


_REQUIRED_PAIRED_HUMAN_KEYS = (
    "e_ctrl_pitch_rmse_deg",
    "e_ctrl_yaw_rmse_deg",
    "e_cam_rot_rmse_deg",
    "key_bones_pos_comp_rmse_cm",
    "key_bones_pos_comp_p99_cm",
    "all_bones_pos_comp_rmse_cm",
    "all_bones_pos_comp_p99_cm",
    "key_bones_pos_world_rmse_cm",
    "key_bones_rot_comp_rmse_deg",
    "all_bones_rot_comp_rmse_deg",
    "e_cap_xy_rmse_cm",
    "e_cap_z_rmse_cm",
    "e_cap_z_max_cm",
    "anim_state_mismatch_rate",
)


def compare_human_ab(
    round_a_data: dict[str, Any],
    round_b_data: dict[str, Any],
    char_key: str,
    multiview_out_dir: str | None = None,
    alt_slide_round_a: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compare Round A (Original Reference) vs Round B (Distilled) across all sampled frames."""
    arch = char_key.split("_", 1)[1] if "_" in char_key else char_key
    scens_a = {s["scenario"]["id"]: s for s in round_a_data.get("scenarios", [])}
    scens_a_alt = {s["scenario"]["id"]: s for s in (alt_slide_round_a or {}).get("scenarios", [])} if alt_slide_round_a else {}
    scens_b = {s["scenario"]["id"]: s for s in round_b_data.get("scenarios", [])}
    if round_b_data.get("only_scenarios"):
        all_ids = list(scens_b.keys())
    else:
        all_ids = list(dict.fromkeys(list(scens_b.keys()) + list(scens_a.keys())))

    scen_reports: dict[str, Any] = {}
    pass_n, fail_n = 0, 0
    for sid in all_ids:
        sa = scens_a.get(sid)
        if char_key == "Human_ALS-GASP" and sid.startswith(("S10_", "S10b_")) and sid in scens_a_alt:
            sa = scens_a_alt[sid]
        s10b_30deg_no_ra = False
        if not sa and sid.startswith("S10b_30deg_"):
            sa = scens_a_alt.get("S10b_Slope_Slide_UpDown") or scens_a.get("S10b_Slope_Slide_UpDown")
            s10b_30deg_no_ra = True
        sb = scens_b.get(sid)
        if not sa or not sb:
            fail_n += 1
            scen_reports[sid] = {"status": "FAIL", "error": "missing_round_a_or_b"}
            continue
        fa = sa["frames"]
        fb = sb["frames"]
        meta_b = (sb.get("scenario") or {}).get("meta") or {}
        eval_b = evaluate_single_scenario("Human", arch, sb["scenario"], fb, ra_frames=(None if s10b_30deg_no_ra else fa))
        min_hh_a = min((float(f["capsule"]["cap_hh"]) for f in fa), default=88.0)
        min_hh_b = min((float(f["capsule"]["cap_hh"]) for f in fb), default=88.0)
        ra_has_slide = any(
            bool((f.get("anim_state") or {}).get("bIsSliding")) or float(f["capsule"]["cap_hh"]) <= 62.0
            for f in fa
        )
        norm_mover = bool(sid.startswith(("S10_", "S10b_", "S10_SlideCancel")) and arch in ("GASP", "ALS-GASP") and ra_has_slide)
        if sid.startswith(("S10_", "S10b_", "S10c_")) and not sid.startswith("S10_SlideCancel") and not ra_has_slide and min_hh_b <= 62.0:
            t_pre = 2.02 if sid.startswith("S10c_") else (0.72 if sid.startswith("S10b_") else 0.62)
            fa_pre = [f for f in fa if float(f.get("t", 0.0)) <= t_pre] or fa[:10]
            fb_pre = [f for f in fb if float(f.get("t", 0.0)) <= t_pre] or fb[:10]
            paired_full = compute_paired_frame_metrics(fa, fb, key_bones=scen_lib.HUMAN_KEY_BONES)
            paired = compute_paired_frame_metrics(fa_pre, fb_pre, key_bones=scen_lib.HUMAN_KEY_BONES)
            for cam_k in ("e_ctrl_pitch_rmse_deg", "e_ctrl_yaw_rmse_deg", "e_cam_rot_rmse_deg"):
                if cam_k in paired_full:
                    paired[cam_k] = paired_full[cam_k]
            paired["s10_pre_slide_only"] = True
        elif sid.startswith("S10_SlideCancel") and not ra_has_slide:
            t_pre = 0.62
            fa_pre = [f for f in fa if float(f.get("t", 0.0)) <= t_pre] or fa[:10]
            fb_pre = [f for f in fb if float(f.get("t", 0.0)) <= t_pre] or fb[:10]
            paired_full = compute_paired_frame_metrics(fa, fb, key_bones=scen_lib.HUMAN_KEY_BONES)
            paired = compute_paired_frame_metrics(fa_pre, fb_pre, key_bones=scen_lib.HUMAN_KEY_BONES)
            for cam_k in ("e_ctrl_pitch_rmse_deg", "e_ctrl_yaw_rmse_deg", "e_cam_rot_rmse_deg"):
                if cam_k in paired_full:
                    paired[cam_k] = paired_full[cam_k]
            paired["s10_pre_slide_only"] = True
        else:
            paired = compute_paired_frame_metrics(fa, fb, key_bones=scen_lib.HUMAN_KEY_BONES, normalize_mover_loco=norm_mover)

        if sid.startswith(("S03_", "S04_")):
            seg_p = _compute_segment_aligned_bone_metrics(fa, fb, sid, meta_b, key_bones=scen_lib.HUMAN_KEY_BONES)
            if int(seg_p.get("n_seg_frames", 0)) >= 6:
                for bk in (
                    "key_bones_pos_comp_rmse_cm",
                    "key_bones_pos_comp_p99_cm",
                    "key_bones_pos_world_rmse_cm",
                    "key_bones_rot_comp_rmse_deg",
                    "all_bones_pos_comp_rmse_cm",
                    "all_bones_pos_comp_p99_cm",
                    "all_bones_rot_comp_rmse_deg",
                ):
                    if bk in paired and bk in seg_p:
                        paired[f"full_run_{bk}"] = paired[bk]
                        paired[bk] = seg_p[bk]
                paired["segment_aligned"] = True
                paired["n_seg_frames"] = seg_p["n_seg_frames"]

        ab_checks = list(eval_b["checks"])
        has_paired = all(k in paired for k in _REQUIRED_PAIRED_HUMAN_KEYS)
        if has_paired:
            ab_checks.append({
                "check": "ab_ctrl_pitch_rmse_le_3deg",
                "pass": paired["e_ctrl_pitch_rmse_deg"] <= 3.0,
                "detail": f"rmse={paired['e_ctrl_pitch_rmse_deg']}deg",
            })
            ab_checks.append({
                "check": "ab_ctrl_yaw_rmse_le_3deg",
                "pass": paired["e_ctrl_yaw_rmse_deg"] <= 3.0,
                "detail": f"rmse={paired['e_ctrl_yaw_rmse_deg']}deg",
            })
            ab_checks.append({
                "check": "ab_cam_rot_rmse_le_3deg",
                "pass": paired["e_cam_rot_rmse_deg"] <= 3.0,
                "detail": f"rmse={paired['e_cam_rot_rmse_deg']}deg",
            })
            ab_checks.append({
                "check": "ab_key_bones_pos_comp_rmse_le_5cm",
                "pass": paired["key_bones_pos_comp_rmse_cm"] <= 5.0 and paired["key_bones_pos_comp_p99_cm"] <= 12.0,
                "detail": f"rmse={paired['key_bones_pos_comp_rmse_cm']}cm p99={paired['key_bones_pos_comp_p99_cm']}cm",
            })
            ab_checks.append({
                "check": "ab_all_bones_pos_comp_rmse_le_5cm",
                "pass": paired["all_bones_pos_comp_rmse_cm"] <= 5.0 and paired["all_bones_pos_comp_p99_cm"] <= 12.0,
                "detail": f"rmse={paired['all_bones_pos_comp_rmse_cm']}cm p99={paired['all_bones_pos_comp_p99_cm']}cm",
            })
            ab_checks.append({
                "check": "ab_key_bones_pos_world_rmse_le_5cm",
                "pass": paired["key_bones_pos_world_rmse_cm"] <= 5.0,
                "detail": f"rmse={paired['key_bones_pos_world_rmse_cm']}cm",
            })
            ab_checks.append({
                "check": "ab_key_bones_rot_comp_rmse_le_6deg",
                "pass": paired["key_bones_rot_comp_rmse_deg"] <= 6.0,
                "detail": f"rmse={paired['key_bones_rot_comp_rmse_deg']}deg",
            })
            ab_checks.append({
                "check": "ab_all_bones_rot_comp_rmse_le_6deg",
                "pass": paired["all_bones_rot_comp_rmse_deg"] <= 6.0,
                "detail": f"rmse={paired['all_bones_rot_comp_rmse_deg']}deg",
            })
            ab_checks.append({
                "check": "ab_cap_traj_rmse",
                "pass": paired["e_cap_xy_rmse_cm"] <= 10.0 and paired["e_cap_z_rmse_cm"] <= 5.0,
                "detail": f"xy={paired['e_cap_xy_rmse_cm']}cm z={paired['e_cap_z_rmse_cm']}cm",
            })
            ab_checks.append({
                "check": "ab_anim_state_mismatch_le_15pct",
                "pass": paired["anim_state_mismatch_rate"] <= 0.15,
                "detail": f"rate={paired['anim_state_mismatch_rate']}",
            })
        else:
            ab_checks.append({
                "check": "ab_paired_metrics_present",
                "pass": False,
                "detail": f"missing_paired_metrics error={paired.get('error')} n_fa={len(fa)} n_fb={len(fb)}",
            })
        if sid.startswith("S02_") and arch == "ALS":
            if len(fa) >= 2 and len(fb) >= 2:
                dur_end = min(float(fa[-1]["t"]), float(fb[-1]["t"]))
                fa_t1 = [f for f in fa if 2.68 <= float(f["t"]) <= 2.90] or fa[-3:]
                fb_t1 = [f for f in fb if 2.68 <= float(f["t"]) <= 2.90] or fb[-3:]
                pb_t1 = (compute_paired_frame_metrics(fa_t1, fb_t1, key_bones=scen_lib.HUMAN_KEY_BONES)).get("per_bone_rmse") or {}
                fa_end = [f for f in fa if float(f["t"]) >= dur_end - 0.35] or fa[-3:]
                fb_end = [f for f in fb if float(f["t"]) >= dur_end - 0.35] or fb[-3:]
                pb_end = (compute_paired_frame_metrics(fa_end, fb_end, key_bones=scen_lib.HUMAN_KEY_BONES)).get("per_bone_rmse") or {}
                fl_pos = max(float((pb_t1.get("foot_l") or {}).get("pos_comp_cm", 999.0)), float((pb_end.get("foot_l") or {}).get("pos_comp_cm", 999.0)))
                fr_pos = max(float((pb_t1.get("foot_r") or {}).get("pos_comp_cm", 999.0)), float((pb_end.get("foot_r") or {}).get("pos_comp_cm", 999.0)))
                fl_rot = max(float((pb_t1.get("foot_l") or {}).get("rot_comp_deg", 999.0)), float((pb_end.get("foot_l") or {}).get("rot_comp_deg", 999.0)))
                fr_rot = max(float((pb_t1.get("foot_r") or {}).get("rot_comp_deg", 999.0)), float((pb_end.get("foot_r") or {}).get("rot_comp_deg", 999.0)))
                fla = _measure_p0_17_als_turnip_footlock_symmetry(fa)
                flb = _measure_p0_17_als_turnip_footlock_symmetry(fb)
                step_lim_17 = max(18.0, round(1.35 * float(fla["max_foot_step_deg"]), 2))
                ab_checks.append({
                    "check": "gate_p0_g17_als_turnip_footlock_symmetry",
                    "pass": (fl_pos <= 5.0 and fr_pos <= 5.0 and fl_rot <= 8.0 and fr_rot <= 8.0 and flb["end_z_diff_cm"] <= 4.0 and flb["turns_ok"] and flb["max_foot_step_deg"] <= step_lim_17),
                    "detail": f"end_pos=({round(fl_pos,2)},{round(fr_pos,2)})cm end_rot=({round(fl_rot,2)},{round(fr_rot,2)})deg t1={flb['turn1']} t2={flb['turn2']} z_diff={flb['end_z_diff_cm']}cm step={flb['max_foot_step_deg']}<={step_lim_17}deg",
                })
            else:
                ab_checks.append({
                    "check": "gate_p0_g17_als_turnip_footlock_symmetry",
                    "pass": False,
                    "detail": f"missing_frames n_fa={len(fa)} n_fb={len(fb)}",
                })
        if sid.startswith("S03b_"):
            bw_b = _measure_backward_walk_continuity(fb, (sb.get("scenario") or {}).get("meta") or {})
            ab_pos_rmse = float(paired.get("all_bones_pos_comp_rmse_cm", 999.0))
            ab_rot_rmse = float(paired.get("all_bones_rot_comp_rmse_deg", 999.0))
            ab_checks.append({
                "check": "gate_p0_g1_backward_walk_ab_parity",
                "pass": (
                    has_paired
                    and bw_b["unexpected_rewinds"] <= 1
                    and bw_b["switches_per_s"] <= 2.0
                    and bw_b["min_v_back"] >= 60.0
                    and ab_pos_rmse <= 5.0
                    and ab_rot_rmse <= 6.0
                ),
                "detail": f"rewinds={bw_b['unexpected_rewinds']} sw_s={bw_b['switches_per_s']} min_v={bw_b['min_v_back']} pos={ab_pos_rmse}cm rot={ab_rot_rmse}deg",
            })
        if sid.startswith(("S03_", "S03b_", "S04_")) and arch == "ALS":
            sp_la = _hand_pelvis_rel_span_cm(fa, "hand_l")
            sp_ra = _hand_pelvis_rel_span_cm(fa, "hand_r")
            sp_lb = _hand_pelvis_rel_span_cm(fb, "hand_l")
            sp_rb = _hand_pelvis_rel_span_cm(fb, "hand_r")
            ab_checks.append({
                "check": "als_upper_body_hand_motion_ab_parity",
                "pass": min(sp_lb, sp_rb) >= max(25.0, 0.5 * min(sp_la, sp_ra)),
                "detail": f"ra=({sp_la},{sp_ra})cm rb=({sp_lb},{sp_rb})cm",
            })
        if sid.startswith("S03c_"):
            ga_y = resample_frames(fa, dt=0.033, t_max=min(fa[-1]["t"], fb[-1]["t"])) if (fa and fb) else []
            gb_y = resample_frames(fb, dt=0.033, t_max=min(fa[-1]["t"], fb[-1]["t"])) if (fa and fb) else []
            ny = min(len(ga_y), len(gb_y))
            yaw_errs = [
                angle_diff_deg(wrap_deg(gb_y[k]["capsule"]["rot"][1] - gb_y[0]["capsule"]["rot"][1]), wrap_deg(ga_y[k]["capsule"]["rot"][1] - ga_y[0]["capsule"]["rot"][1]))
                for k in range(ny)
            ] if ny else [999.0]
            yaw_rmse = rmse(yaw_errs)
            ab_mismatch = float(paired.get("anim_state_mismatch_rate", 1.0))
            ab_checks.append({
                "check": "p0_9_walk_cam_turn_ab_yaw_parity",
                "pass": has_paired and yaw_rmse <= 12.0 and ab_mismatch <= 0.15,
                "detail": f"cap_yaw_rmse={yaw_rmse}deg anim_mismatch={ab_mismatch} n={ny}",
            })
        if sid.startswith("S03d_"):
            ma_sw = _measure_p0_28_31_mouse_sway_metrics(fa, (sa.get("scenario") or {}).get("meta") or meta_b)
            mb_sw = _measure_p0_28_31_mouse_sway_metrics(fb, meta_b)
            sw_lim = max(2.0, round(1.35 * float(ma_sw["switches_per_s"]), 2))
            pd_lim = max(4.0, round(1.25 * float(ma_sw["max_pel_drop_cm"]), 2))
            st_lim = max(12.0, round(1.35 * float(ma_sw["max_leg_step_deg"]), 2))
            jk_lim = round(1.5 * max(0.5, float(ma_sw["leg_jerk_rms_deg"])), 2)
            ori_errs: list[float] = []
            for (_, qa_o), (_, qb_o) in zip(ma_sw.get("ori_samples") or [], mb_sw.get("ori_samples") or []):
                if qa_o and qb_o:
                    ori_errs.append(quat_angle_deg(qb_o, qa_o))
            ori_rmse = round(rmse(ori_errs), 2) if ori_errs else 999.0
            pos_ab = float(paired.get("key_bones_pos_comp_rmse_cm", 999.0))
            rot_ab = float(paired.get("key_bones_rot_comp_rmse_deg", 999.0))
            g28_ok = bool(
                has_paired
                and ma_sw["detected"] and mb_sw["detected"]
                and float(mb_sw["switches_per_s"]) <= sw_lim
                and float(mb_sw["max_pel_drop_cm"]) <= pd_lim
                and float(mb_sw["max_leg_step_deg"]) <= st_lim
                and float(mb_sw["leg_jerk_rms_deg"]) <= jk_lim
                and ori_rmse <= 6.0
                and pos_ab <= 5.0
                and rot_ab <= 6.0
            )
            ab_checks.append({
                "check": "gate_p0_g28_g31_mouse_sway_stability",
                "pass": g28_ok,
                "detail": (
                    f"sw={mb_sw['switches_per_s']}<={sw_lim}/s(ra={ma_sw['switches_per_s']}) "
                    f"pel_drop={mb_sw['max_pel_drop_cm']}<={pd_lim}cm(ra={ma_sw['max_pel_drop_cm']}) "
                    f"leg_step={mb_sw['max_leg_step_deg']}<={st_lim}deg(ra={ma_sw['max_leg_step_deg']}) "
                    f"jerk={mb_sw['leg_jerk_rms_deg']}<={jk_lim}(ra={ma_sw['leg_jerk_rms_deg']}) "
                    f"ori_yaw_rmse={ori_rmse}<=6.0 pos={pos_ab}<=5.0 rot={rot_ab}<=6.0"
                ),
            })
        if sid.startswith(("S03_", "S03b_", "S04_", "S06b_")) and arch == "ALS":
            fp_b = _measure_als_foot_progression(fb, (sb.get("scenario") or {}).get("meta") or {})
            fl_w = float((paired.get("per_bone_rmse") or {}).get("foot_l", {}).get("pos_world_cm", 999.0))
            fr_w = float((paired.get("per_bone_rmse") or {}).get("foot_r", {}).get("pos_world_cm", 999.0))
            ab_checks.append({
                "check": "p0_2_als_foot_world_rmse_le_5cm",
                "pass": (fl_w <= 5.0 and fr_w <= 5.0 and fp_b["moving_turnip"] == 0 and fp_b["worst_foot_adv_ratio"] >= 0.70),
                "detail": f"foot_l_w={fl_w}cm foot_r_w={fr_w}cm turnip={fp_b['moving_turnip']} adv={fp_b['worst_foot_adv_ratio']}",
            })
            lja = _measure_leg_rot_jerk_and_height(fa)
            ljb = _measure_leg_rot_jerk_and_height(fb)
            nh = min(len(lja["heights"]), len(ljb["heights"]))
            h_rmse = rmse([abs(ljb["heights"][k] - lja["heights"][k]) for k in range(nh)]) if nh else 999.0
            h_mean_diff = round(abs(ljb["mean_height_cm"] - lja["mean_height_cm"]), 2)
            bad_legs: list[str] = []
            for bn in ("thigh_l", "thigh_r", "calf_l", "calf_r"):
                sa_b = lja["per_bone"][bn]
                sb_b = ljb["per_bone"][bn]
                if sb_b["max_step_deg"] > max(12.0, 1.35 * sa_b["max_step_deg"]):
                    bad_legs.append(f"{bn}:step({sb_b['max_step_deg']}>{round(max(12.0, 1.35*sa_b['max_step_deg']),2)})")
                if sb_b["jerk_rms_deg"] > 1.5 * max(0.5, sa_b["jerk_rms_deg"]):
                    bad_legs.append(f"{bn}:jerk({sb_b['jerk_rms_deg']}>{round(1.5*max(0.5,sa_b['jerk_rms_deg']),2)})")
            ab_checks.append({
                "check": "gate_p0_g2_als_leg_jerk_and_height",
                "pass": (len(bad_legs) == 0 and h_rmse <= 4.0 and h_mean_diff <= 4.0),
                "detail": f"h_rmse={h_rmse}cm h_mean_diff={h_mean_diff}cm bad={bad_legs if bad_legs else 'OK'}",
            })
        if sid.startswith(("S06_", "S06b_")) and arch == "ALS":
            sg = _measure_s06_coronal_leg_splay(fa, fb)
            ab_checks.append({
                "check": "gate_p0_g7_als_s06_uphill_leg_splay",
                "pass": sg["thigh_coronal_rms_deg"] <= 6.0 and sg["thigh_coronal_max_deg"] <= 6.0 and sg["leg_pos_comp_rmse_cm"] <= 4.0,
                "detail": f"thigh_rms={sg['thigh_coronal_rms_deg']}deg thigh_max={sg['thigh_coronal_max_deg']}deg shin_rms={sg['shin_coronal_rms_deg']}deg foot_rms={sg['foot_pel_coronal_rms_deg']}deg leg_comp_rmse={sg['leg_pos_comp_rmse_cm']}cm n={sg['n']}",
            })
        if sid.startswith("S07c_"):
            mja = _measure_p0_16_multi_jump_no_air_walk(fa)
            mjb = _measure_p0_16_multi_jump_no_air_walk(fb)
            ab_checks.append({
                "check": "gate_p0_g16_ab_multi_jump_parity",
                "pass": (mjb["n_jumps"] >= min(3, mja["n_jumps"]) and mjb["gravity_ok"] and not mjb["bad_air_walk"] and not mjb["bad_trav"]),
                "detail": f"jumps={mja['n_jumps']}->{mjb['n_jumps']} max_h={mja['max_air_h_cm']}->{mjb['max_air_h_cm']}cm dvz_dt={mjb['med_dvz_dt']} grav={mjb['gravity_ok']} bad_walk={mjb['bad_air_walk']}",
            })
        if sid.startswith("S07b_"):
            fall_a = round(sum(max(0.0, min(0.05, b["t"] - a["t"])) for a, b in zip(fa, fa[1:]) if b["capsule"]["bIsFalling"]), 3)
            fall_b = round(sum(max(0.0, min(0.05, b["t"] - a["t"])) for a, b in zip(fb, fb[1:]) if b["capsule"]["bIsFalling"]), 3)
            vz_a = round(min((float(f["capsule"]["vel"][2]) for f in fa if f["capsule"]["bIsFalling"]), default=0.0), 1)
            vz_b = round(min((float(f["capsule"]["vel"][2]) for f in fb if f["capsule"]["bIsFalling"]), default=0.0), 1)
            dur_rel = abs(fall_b - fall_a) / max(fall_a, 0.25)
            vz_rel = abs(vz_b - vz_a) / max(abs(vz_a), 50.0)
            ab_checks.append({
                "check": "ab_s07b_fall_timing_and_vel_parity",
                "pass": (dur_rel <= 0.15 and vz_rel <= 0.15 and fall_b >= 0.48),
                "detail": f"fall_dur={fall_a}->{fall_b}s(rel={round(dur_rel,3)}) min_vz={vz_a}->{vz_b}cm/s(rel={round(vz_rel,3)})",
            })
        if sid.startswith("S12_"):
            s12_m = _measure_s12_onset_aligned_metrics(fa, fb, meta_b, key_bones=scen_lib.HUMAN_KEY_BONES)
            ab_checks = [
                c for c in ab_checks
                if c["check"] not in (
                    "ab_key_bones_pos_comp_rmse_le_5cm",
                    "ab_all_bones_pos_comp_rmse_le_5cm",
                    "ab_key_bones_pos_world_rmse_le_5cm",
                    "ab_key_bones_rot_comp_rmse_le_6deg",
                    "ab_all_bones_rot_comp_rmse_le_6deg",
                    "ab_cap_traj_rmse",
                    "ab_anim_state_mismatch_le_15pct",
                    "ab_ctrl_yaw_rmse_le_3deg",
                    "ab_cam_rot_rmse_le_3deg",
                )
            ]
            ab_checks.append({
                "check": "ab_s12_non_ragdoll_cap_traj_rmse",
                "pass": s12_m["non_rg_cap_xy_rmse_cm"] <= 10.0 and s12_m["non_rg_cap_z_rmse_cm"] <= 5.0,
                "detail": f"xy={s12_m['non_rg_cap_xy_rmse_cm']}cm z={s12_m['non_rg_cap_z_rmse_cm']}cm",
            })
            ab_checks.append({
                "check": "ab_s12_non_ragdoll_anim_mismatch_le_15pct",
                "pass": s12_m["non_rg_anim_mismatch_rate"] <= 0.15,
                "detail": f"rate={s12_m['non_rg_anim_mismatch_rate']}",
            })
            ab_checks.append({
                "check": "ab_s12_getup_pose_parity_le_6cm_8deg",
                "pass": s12_m["gu_pos_rmse_cm"] <= 6.0 and s12_m["gu_rot_rmse_deg"] <= 8.0,
                "detail": f"gu_pos={s12_m['gu_pos_rmse_cm']}cm gu_rot={s12_m['gu_rot_rmse_deg']}deg",
            })
            ab_checks.append({
                "check": "ab_s12_post_recovery_parity_le_5cm_6deg",
                "pass": s12_m["post_pos_rmse_cm"] <= 5.0 and s12_m["post_rot_rmse_deg"] <= 6.0,
                "detail": f"post_pos={s12_m['post_pos_rmse_cm']}cm post_rot={s12_m['post_rot_rmse_deg']}deg",
            })
            sm_a = _measure_p0_22_s12_getup_smoothness(fa, (sa.get("scenario") or {}).get("meta") or meta_b)
            sm_b = _measure_p0_22_s12_getup_smoothness(fb, meta_b)
            bone_ra = float(sm_a["max_bone_step_deg"])
            pel_ra = float(sm_a["pel_max_deg"])
            step_lim_22 = round(min(35.0, 1.25 * bone_ra + 5.0), 2) if bone_ra <= 35.0 else round(1.25 * bone_ra + 5.0, 2)
            pel_lim_22 = round(min(25.0, 1.25 * pel_ra + 5.0), 2) if pel_ra <= 25.0 else round(1.25 * pel_ra + 5.0, 2)
            vp_lim_22 = round(max(900.0, 1.25 * float(sm_a["vel_peak_deg_s"]) + 150.0), 1)
            vr_lim_22 = round(max(220.0, 1.35 * float(sm_a["vel_rms_deg_s"]) + 40.0), 1)
            yaw_lim_22 = round(max(4.0, float(sm_a["cap_yaw_max_deg"]) + 3.0), 2)
            g22_ok = bool(
                sm_a["both_detected"] and sm_b["both_detected"]
                and sm_b["max_bone_step_deg"] <= step_lim_22
                and sm_b["pel_max_deg"] <= pel_lim_22
                and sm_b["vel_peak_deg_s"] <= vp_lim_22
                and sm_b["vel_rms_deg_s"] <= vr_lim_22
                and sm_b["cap_yaw_max_deg"] <= yaw_lim_22
            )
            ab_checks.append({
                "check": "gate_p0_g22_ragdoll_getup_smoothness",
                "pass": g22_ok,
                "detail": (
                    f"step30={sm_b['max_bone_step_deg']}<={step_lim_22}deg(ra={bone_ra}) "
                    f"pel30={sm_b['pel_max_deg']}<={pel_lim_22}deg(ra={pel_ra},w={sm_b['pel_world_max_deg']}) "
                    f"vp={sm_b['vel_peak_deg_s']}<={vp_lim_22}deg/s(ra={sm_a['vel_peak_deg_s']}) "
                    f"vr={sm_b['vel_rms_deg_s']}<={vr_lim_22}deg/s(ra={sm_a['vel_rms_deg_s']}) "
                    f"yaw={sm_b['cap_yaw_max_deg']}<={yaw_lim_22}deg"
                ),
            })
        if sid.startswith("S08") or sid.startswith("S09"):
            obs_a = ((sa.get("scenario") or {}).get("meta") or {}).get("obstacle") or {}
            obs_b = ((sb.get("scenario") or {}).get("meta") or {}).get("obstacle") or {}
            p0m = _compute_p0_traversal_and_camera_metrics(fa, fb, obs_a, obs_b)
            ha = float(obs_a.get("height", 0.0) or 0.0)
            hb = float(obs_b.get("height", 0.0) or 0.0)
            cap_z_max_val = float(paired.get("e_cap_z_max_cm", 999.0))
            if ha > 0.0 and hb > 0.0 and abs(ha - hb) > 10.0 and sid.startswith("S09"):
                clr_a = fa[-1]["capsule"]["loc"][2] - float(obs_a.get("top_z", 0.0)) - fa[-1]["capsule"]["cap_hh"]
                clr_b = fb[-1]["capsule"]["loc"][2] - float(obs_b.get("top_z", 0.0)) - fb[-1]["capsule"]["cap_hh"]
                clr_diff = round(abs(clr_b - clr_a), 3)
                ab_checks.append({
                    "check": "ab_traversal_cap_z_le_5cm",
                    "pass": clr_diff <= 5.0,
                    "detail": f"norm_top_clearance_diff={clr_diff}cm (ha={ha} hb={hb})",
                })
            else:
                ab_checks.append({
                    "check": "ab_traversal_cap_z_le_5cm",
                    "pass": has_paired and cap_z_max_val <= 5.0,
                    "detail": f"e_cap_z_max={cap_z_max_val}cm",
                })
            if sid.startswith("S08") and arch in ("GASP", "ALS-GASP"):
                p0_id = "p0_1_s08_vault_speed_and_lift" if arch == "GASP" else "p0_3_s08_vault_speed_and_lift"
                dur_ok = p0m["dur_b"] > 0.05 and (p0m["dur_rel_diff"] <= 0.05 or abs(p0m["dur_b"] - p0m["dur_a_cmp"]) <= 0.035)
                rate_ok = p0m["rate_rel_diff"] <= 0.05
                z_ok = has_paired and cap_z_max_val <= 8.0
                spd_ok = p0m["max_spd3_b"] <= 1.25 * max(1.0, p0m["max_spd3_a"])
                ab_checks.append({
                    "check": p0_id,
                    "pass": (dur_ok and rate_ok and z_ok and spd_ok),
                    "detail": f"dur={p0m['dur_a_cmp']}s->{p0m['dur_b']}s(rel={p0m['dur_rel_diff']}) rate_rel={p0m['rate_rel_diff']} e_cap_z_max={cap_z_max_val}cm spd3={p0m['max_spd3_a']}->{p0m['max_spd3_b']}cm/s",
                })
            if sid.startswith("S08") or (arch == "ALS" and sid.startswith("S09")):
                cam_z_ok = p0m["max_cam_dz_step_diff_cm"] <= 5.0 and p0m["max_boom_step_diff_cm"] <= 5.0
                cam_jerk_ok = p0m["max_cam_jerk_diff_deg"] <= 2.0 and p0m["max_cam_rot_step_diff_deg"] <= 2.0
                root_ok = p0m["max_root_pop_diff_cm"] <= 4.0 and p0m["max_root_pop_b_cm"] <= max(4.0, p0m["max_root_pop_a_cm"] + 4.0)
                ab_checks.append({
                    "check": "p0_4_s08_camera_and_root_stability" if sid.startswith("S08") else "p0_4_als_s09_camera_and_root_stability",
                    "pass": (cam_z_ok and cam_jerk_ok and root_ok),
                    "detail": f"cam_dz_diff={p0m['max_cam_dz_step_diff_cm']}cm boom_diff={p0m['max_boom_step_diff_cm']}cm jerk_diff={p0m['max_cam_jerk_diff_deg']}deg rot_step={p0m['max_cam_rot_step_diff_deg']}deg root_pop={p0m['max_root_pop_a_cm']}->{p0m['max_root_pop_b_cm']}cm",
                })
            if arch == "ALS":
                z_ok = has_paired and cap_z_max_val <= 8.0 and p0m["max_pel_z_diff_cm"] <= 12.0
                dur_ok = p0m["dur_b"] > 0.05 and (p0m["dur_rel_diff"] <= 0.05 or abs(p0m["dur_b"] - p0m["dur_a_cmp"]) <= 0.035) and p0m["rate_rel_diff"] <= 0.05
                spd_ok = p0m["max_spd3_b"] <= 1.25 * max(1.0, p0m["max_spd3_a"])
                ab_checks.append({
                    "check": "p0_2_als_traversal_z_and_rate",
                    "pass": (z_ok and dur_ok and spd_ok),
                    "detail": f"e_cap_z_max={cap_z_max_val}cm pel_z_diff={p0m['max_pel_z_diff_cm']}cm dur={p0m['dur_a_cmp']}s->{p0m['dur_b']}s(rel={p0m['dur_rel_diff']}) rate_rel={p0m['rate_rel_diff']} spd3={p0m['max_spd3_a']}->{p0m['max_spd3_b']}",
                })
            lca = _measure_limb_aabb_clipping(fa, obs_a.get("aabb"))
            lcb = _measure_limb_aabb_clipping(fb, obs_b.get("aabb"))
            clip_ok = (lcb["unapproved_max_cm"] == 0.0) and (obs_a.get("aabb") is None or lcb["raw_max_cm"] <= lca["raw_max_cm"] + 2.0)
            ab_checks.append({
                "check": "gate_p0_g3_multi_limb_aabb_clipping",
                "pass": clip_ok,
                "detail": f"ra_raw={lca['raw_max_cm']}cm({lca['worst']}) rb_raw={lcb['raw_max_cm']}cm rb_unapproved={lcb['unapproved_max_cm']}cm({lcb['worst']})",
            })
            if sid.startswith("S08"):
                pen_a = round(max([float((f.get("collision_audit") or {}).get("penetration_cm", 0.0)) for f in fa if float(f.get("t", 0.0)) >= 0.40] or [0.0]), 2)
                pen_b = round(max([float((f.get("collision_audit") or {}).get("penetration_cm", 0.0)) for f in fb if float(f.get("t", 0.0)) >= 0.40] or [0.0]), 2)
                ab_checks.append({
                    "check": "ab_s08_capsule_penetration_parity",
                    "pass": pen_b <= max(2.0, pen_a + 2.0),
                    "detail": f"ra_cap_pen={pen_a}cm rb_cap_pen={pen_b}cm",
                })
            rta = _extract_restore_timing(fa)
            rtb = _extract_restore_timing(fb)
            if rta["t_restore"] is None and rta["m_end"] is not None:
                ta_cmp = float(rta["m_end"])
                if ha > 10.0 and hb > 10.0 and abs(ha - hb) > 10.0 and rta["t_nonwalk"] is not None:
                    ta_cmp = float(rta["t_nonwalk"]) + (ta_cmp - float(rta["t_nonwalk"])) * (hb / ha)
                rest_ok = rtb["t_restore"] is None or float(rtb["t_restore"]) >= ta_cmp - 0.05
                prog_ok = True
            elif rta["t_restore"] is not None:
                ta_cmp = float(rta["t_restore"])
                if ha > 10.0 and hb > 10.0 and abs(ha - hb) > 10.0 and rta["t_nonwalk"] is not None:
                    ta_cmp = float(rta["t_nonwalk"]) + (ta_cmp - float(rta["t_nonwalk"])) * (hb / ha)
                rest_ok = rtb["t_restore"] is not None and float(rtb["t_restore"]) >= ta_cmp - 0.05
                req_prog = 0.90 if rta["prog_at_restore"] >= 0.90 else max(0.0, rta["prog_at_restore"] - 0.05)
                prog_ok = rtb["prog_at_restore"] >= req_prog
            else:
                rest_ok, prog_ok = bool(rtb["m_start"] is not None), True
            ab_checks.append({
                "check": "gate_p0_g4_post_traversal_restore_timing",
                "pass": (rest_ok and prog_ok),
                "detail": f"ra_res={rta['t_restore']}(prog={rta['prog_at_restore']}) rb_res={rtb['t_restore']}(prog={rtb['prog_at_restore']})",
            })
        if sid.startswith("S08"):
            ms_a = {str((f.get("anim_state") or {}).get("active_montage") or "") for f in fa} - {""}
            ms_b = {str((f.get("anim_state") or {}).get("active_montage") or "") for f in fb} - {""}
            ma_l = [m.lower() for m in ms_a]
            mb_l = [m.lower() for m in ms_b]
            a_catch = any("catch_hurdle" in m for m in ma_l)
            b_catch = any("catch_hurdle" in m for m in mb_l)
            a_vault = any("vault" in m for m in ma_l)
            b_vault = any("vault" in m for m in mb_l)
            a_hurdle = any("hurdle" in m for m in ma_l)
            b_hurdle = any("hurdle" in m for m in mb_l)
            if a_catch:
                fam_ok = b_catch
            elif a_vault:
                fam_ok = b_vault
            elif a_hurdle:
                if any("_stand" in m for m in ma_l):
                    fam_ok = any("hurdle" in m and "_stand" in m for m in mb_l)
                elif any("_walk" in m for m in ma_l):
                    fam_ok = any("hurdle" in m and "_walk" in m for m in mb_l)
                elif any("_run" in m for m in ma_l):
                    fam_ok = any("hurdle" in m and "_run" in m for m in mb_l)
                else:
                    fam_ok = b_hurdle
            else:
                fam_ok = bool(ms_b)
            ab_checks.append({
                "check": "ab_s08_hurdle_family_match",
                "pass": fam_ok,
                "detail": f"ra={sorted(ms_a)} rb={sorted(ms_b)}",
            })
        if sid.startswith(("S08", "S09")) and arch in ("GASP", "ALS-GASP"):
            w_rel_11 = float(meta_b.get("w_release_t") or (2.40 if sid.startswith("S08_") else 2.35))
            pva = _measure_p0_11_post_vault_walk(fa, w_rel_t=w_rel_11)
            pvb = _measure_p0_11_post_vault_walk(fb, w_rel_t=w_rel_11)
            ab_checks.append({
                "check": "p0_11_ab_post_vault_resume_le_0_15s",
                "pass": bool(pvb["detected"] and pvb["walk_mode_ok"] and pvb["resume_delay_s"] <= float(pva["resume_delay_s"]) + 0.15 and pvb["resume_delay_s"] <= 0.20 and pvb["walk_dist_cm"] >= 0.75 * max(10.0, float(pva["walk_dist_cm"]))),
                "detail": f"ra_delay={pva['resume_delay_s']}s rb_delay={pvb['resume_delay_s']}s dist={pva['walk_dist_cm']}->{pvb['walk_dist_cm']}cm",
            })
        if sid.startswith(("S08_", "S09a_")) and arch == "ALS":
            w_rel = float(meta_b.get("w_release_t") or (2.35 if sid.startswith("S08_") else 2.15))
            lra = _measure_p0_13_als_post_vault_leg_recovery(fa, w_rel_t=w_rel)
            lrb = _measure_p0_13_als_post_vault_leg_recovery(fb, w_rel_t=w_rel)
            ab_checks.append({
                "check": "p0_13_als_post_vault_leg_recovery_ab",
                "pass": bool(lrb["detected"] and lrb["walk_ok"] and min(lrb["foot_l_span_cm"], lrb["foot_r_span_cm"]) >= 15.0 and lrb["walk_dist_cm"] >= 0.75 * max(15.0, float(lra["walk_dist_cm"]))),
                "detail": f"ra_dist={lra['walk_dist_cm']}cm rb_dist={lrb['walk_dist_cm']}cm feet=({lrb['foot_l_span_cm']},{lrb['foot_r_span_cm']})cm",
            })
        if sid.startswith("S09"):
            obs_a = ((sa.get("scenario") or {}).get("meta") or {}).get("obstacle") or {}
            obs_b = ((sb.get("scenario") or {}).get("meta") or {}).get("obstacle") or {}
            cma = _extract_climb_metrics(fa, obs_a)
            cmb = _extract_climb_metrics(fb, obs_b)
            a_climb = any("climb" in m.lower() for m in cma["montages"])
            b_climb = any("climb" in m.lower() for m in cmb["montages"])
            a_mantle = any("mantle" in m.lower() for m in cma["montages"])
            b_mantle = any("mantle" in m.lower() for m in cmb["montages"])
            fam_ok_9 = (b_climb if a_climb else (b_mantle if a_mantle else bool(cmb["montages"])))
            ab_checks.append({
                "check": "ab_s09_climb_mantle_family_match",
                "pass": fam_ok_9,
                "detail": f"ra={cma['montages']} rb={cmb['montages']}",
            })
            if sid.startswith("S09b_"):
                ha = max(100.0, float(cma["height"] or 200.0))
                hb = max(100.0, float(cmb["height"] or 200.0))
                ra_rate = float(cma["climb_rate_cm_s"] or 0.0)
                rb_rate = float(cmb["climb_rate_cm_s"] or 0.0)
                rate_rel = round(abs(rb_rate - ra_rate) / max(ra_rate, 1e-3), 3) if ra_rate > 0.0 else 9.9
                dur_a_norm = round(float(cma["dur_montage"]) * (200.0 / ha), 3)
                dur_b_norm = round(float(cmb["dur_montage"]) * (200.0 / hb), 3)
                dur_diff = round(abs(dur_b_norm - dur_a_norm), 3)
                ab_checks.append({
                    "check": "ab_s09b_climb_duration_and_rate_parity",
                    "pass": (ra_rate > 0.0 and rb_rate > 0.0 and rate_rel <= 0.25 and dur_diff <= 0.45),
                    "detail": f"rate_a={ra_rate}cm/s rate_b={rb_rate}cm/s rel={rate_rel} dur_norm_a={dur_a_norm}s dur_norm_b={dur_b_norm}s",
                })
                if arch == "ALS":
                    g18 = _measure_p0_18_als_mantle_xy_z_coupling(fa, fb, obs_a, obs_b)
                    ab_checks.append({
                        "check": "gate_p0_g18_als_mantle_zero_early_z_float",
                        "pass": bool(g18["detected"]) and abs(float(g18["xy_lag_max_cm"])) <= 18.0 and float(g18["xy_lag_rms_cm"]) <= 12.0,
                        "detail": f"xy_lag_max={g18['xy_lag_max_cm']}cm xy_lag_rms={g18['xy_lag_rms_cm']}cm n={g18['n']}",
                    })
            if arch in ("GASP", "ALS-GASP"):
                p25_a = _measure_p0_25_climb_hand_ledge_contact(fa, sa["scenario"])
                p25_b = _measure_p0_25_climb_hand_ledge_contact(fb, sb["scenario"])
                max_lim = round(float(p25_a["max_above"]) + 3.0, 2)
                mean_lim = round(min(11.0, float(p25_a["mean_above"]) + 3.5), 2)
                p90_lim = round(float(p25_a["p90_above"]) + 3.5, 2)
                p25_ok = bool(
                    p25_a["detected"] and p25_b["detected"]
                    and float(p25_b["min_below"]) >= -12.0
                    and float(p25_b["max_above"]) <= max_lim
                    and float(p25_b["mean_above"]) <= mean_lim
                    and float(p25_b["p90_above"]) <= p90_lim
                )
                ab_checks.append({
                    "check": "gate_p0_g25_climb_hand_ledge_contact",
                    "pass": p25_ok,
                    "detail": (
                        f"n={p25_a['n']}->{p25_b['n']} mean={p25_b['mean_above']}<={mean_lim}(ra={p25_a['mean_above']}) "
                        f"p90={p25_b['p90_above']}<={p90_lim}(ra={p25_a['p90_above']}) "
                        f"max={p25_b['max_above']}<={max_lim}(ra={p25_a['max_above']}) min={p25_b['min_below']}>=-12.0"
                    ),
                })
        if sid.startswith("S05b_") and arch in ("GASP", "ALS-GASP"):
            trs = meta_b.get("transitions") or [
                {"name": "idle_stand_to_crouch", "t_cmd": 0.50, "to_crouch": True},
                {"name": "idle_crouch_to_stand", "t_cmd": 1.60, "to_crouch": False},
                {"name": "move_stand_to_crouch", "t_cmd": 3.00, "to_crouch": True},
                {"name": "move_crouch_to_stand", "t_cmd": 4.10, "to_crouch": False},
            ]
            p26_ok = True
            p26_dets: list[str] = []
            for tr in trs:
                sta_t = _measure_p0_26_stance_transition(fa, float(tr["t_cmd"]), bool(tr["to_crouch"]))
                stb_t = _measure_p0_26_stance_transition(fb, float(tr["t_cmd"]), bool(tr["to_crouch"]))
                j_lim = max(18.0, round(1.25 * float(sta_t["max_bone_jump_deg"]) + 4.0, 2))
                pz_lim = max(4.0, round(1.25 * float(sta_t["max_pel_dz_cm"]) + 1.5, 2))
                dur_rel = abs(float(stb_t["trans_dur_s"]) - float(sta_t["trans_dur_s"])) / max(0.15, float(sta_t["trans_dur_s"]))
                tr_ok = bool(
                    sta_t["detected"] and stb_t["detected"] and stb_t["crouch_ok"]
                    and float(stb_t["max_bone_jump_deg"]) <= j_lim
                    and float(stb_t["max_pel_dz_cm"]) <= pz_lim
                    and float(stb_t["trans_dur_s"]) >= 0.15
                    and dur_rel <= 0.35
                )
                if not tr_ok:
                    p26_ok = False
                p26_dets.append(
                    f"{tr['name']}(j={stb_t['max_bone_jump_deg']}<={j_lim}d,pz={stb_t['max_pel_dz_cm']}<={pz_lim}cm,"
                    f"dur={sta_t['trans_dur_s']}->{stb_t['trans_dur_s']}s)"
                )
            ab_checks.append({
                "check": "gate_p0_g26_bidirectional_stand_crouch",
                "pass": p26_ok,
                "detail": "; ".join(p26_dets),
            })
        if sid.startswith("S11_") and char_key in ("Human_ALS-GASP", "Human_ALS"):
            ov_lo, ov_hi = (5, 12) if char_key == "Human_ALS" else (1, 8)
            props_a_by_ov: dict[int, list[dict[str, Any]]] = {}
            props_b_by_ov: dict[int, list[dict[str, Any]]] = {}
            for f in fa:
                ast = f.get("anim_state") or {}
                ov = int(ast.get("overlay_index", 0))
                hp = ast.get("held_prop") or {}
                if ov_lo <= ov <= ov_hi and hp.get("prop_mesh"):
                    props_a_by_ov.setdefault(ov, []).append(hp)
            for f in fb:
                ast = f.get("anim_state") or {}
                ov = int(ast.get("overlay_index", 0))
                hp = ast.get("held_prop") or {}
                if ov_lo <= ov <= ov_hi and hp.get("prop_mesh"):
                    props_b_by_ov.setdefault(ov, []).append(hp)
            shared_ovs = sorted(set(props_a_by_ov.keys()) & set(props_b_by_ov.keys()))
            mesh_bad: list[str] = []
            sock_bad: list[str] = []
            loc_errs: list[float] = []
            rot_errs: list[float] = []
            for ov in shared_ovs:
                ha_list = props_a_by_ov[ov]
                hb_list = props_b_by_ov[ov]
                ha = ha_list[len(ha_list) // 2]
                hb = hb_list[len(hb_list) // 2]
                ma = str(ha.get("prop_mesh") or "")
                mb = str(hb.get("prop_mesh") or "")
                sa_n = str(ha.get("attach_socket") or "")
                sb_n = str(hb.get("attach_socket") or "")
                ba_n = str(ha.get("attach_bone") or "")
                bb_n = str(hb.get("attach_bone") or "")
                if ma.lower() != mb.lower():
                    mesh_bad.append(f"ov{ov}:{ma}!={mb}")
                if char_key == "Human_ALS-GASP":
                    if sa_n.lower() != sb_n.lower() or not sb_n or sb_n == "None":
                        sock_bad.append(f"ov{ov}:{sa_n}!={sb_n}")
                else:
                    if not sb_n or sb_n == "None" or (ba_n and bb_n and ba_n.lower() != bb_n.lower()):
                        sock_bad.append(f"ov{ov}:{ba_n}/{sa_n}!={bb_n}/{sb_n}")
                if ha.get("hand_rel_loc") and hb.get("hand_rel_loc"):
                    loc_errs.append(vec3_dist(ha["hand_rel_loc"], hb["hand_rel_loc"]))
                if ha.get("hand_rel_quat") and hb.get("hand_rel_quat"):
                    rot_errs.append(quat_angle_deg(ha["hand_rel_quat"], hb["hand_rel_quat"]))
            missing_ovs = sorted(set(props_a_by_ov.keys()) - set(props_b_by_ov.keys()))
            loc_rmse = round(math.sqrt(sum(e * e for e in loc_errs) / len(loc_errs)), 3) if loc_errs else 999.0
            rot_rmse = round(math.sqrt(sum(e * e for e in rot_errs) / len(rot_errs)), 3) if rot_errs else 999.0
            ab_checks.append({
                "check": "ab_s11_prop_mesh_match",
                "pass": bool(shared_ovs) and not mesh_bad and not missing_ovs,
                "detail": f"shared={shared_ovs} missing={missing_ovs} bad={mesh_bad}",
            })
            ab_checks.append({
                "check": "ab_s11_prop_socket_match",
                "pass": bool(shared_ovs) and not sock_bad,
                "detail": f"shared={shared_ovs} bad={sock_bad}",
            })
            ab_checks.append({
                "check": "ab_s11_prop_transform_parity",
                "pass": bool(loc_errs) and bool(rot_errs) and loc_rmse <= 3.0 and rot_rmse <= 10.0,
                "detail": f"hand_rel_loc_rmse={loc_rmse}cm hand_rel_rot_rmse={rot_rmse}deg n={len(loc_errs)}",
            })
            aim_w_ab = meta_b.get("aim_win") or ((5.35, 6.40) if char_key == "Human_ALS" else (3.80, 4.85))
            cr_a11 = _s11_settled_crouch_pelvis_rel_z(fa)
            cr_b11 = _s11_settled_crouch_pelvis_rel_z(fb, aim_w=aim_w_ab)
            cr_ab_ok = bool(cr_b11["detected"] and float(cr_b11["med_pel_rel_cm"]) <= 45.0)
            if cr_a11["detected"]:
                cr_ab_ok = cr_ab_ok and abs(float(cr_b11["med_pel_rel_cm"]) - float(cr_a11["med_pel_rel_cm"])) <= 12.0
            ab_checks.append({
                "check": "ab_s11_crouch_aim_posture_parity",
                "pass": cr_ab_ok,
                "detail": f"pel_rel_med={cr_b11['med_pel_rel_cm']}cm<=45.0 (ra={cr_a11['med_pel_rel_cm']}cm,diff={round(abs(cr_b11['med_pel_rel_cm']-cr_a11['med_pel_rel_cm']),2) if cr_a11['detected'] else None}<=12.0)",
            })
            if char_key == "Human_ALS":
                ab_checks.append(_evaluate_p0_27_als_s11(fa, fb, sb["scenario"]))

        if sid.startswith("S10_SlideCancel"):
            t_c30 = float(meta_b.get("cancel_trigger_t") or meta_b.get("jump_trigger_t") or 0.95)
            scj_a = _measure_p0_15_slide_cancel_jump(fa, t_jump=t_c30)
            scj_b = _measure_p0_15_slide_cancel_jump(fb, t_jump=t_c30)
            ra_step30 = float(scj_a.get("exit_step30_deg", 999.0))
            step30_lim_ab = 30.0 if (arch == "ALS" or not ra_has_slide) else (max(38.0, round(ra_step30 + 5.0, 2)) if ra_step30 < 900.0 else 38.0)
            base_c30 = bool(
                scj_b["slide_canceled"]
                and (not scj_b["air"])
                and scj_b["jump_frames"] == 0
                and scj_b["clear_delay_s"] <= 0.10
                and scj_b["mesh_z_restored"]
                and scj_b["exit_step30_deg"] <= step30_lim_ab
                and scj_b["exit_pel_dz30_cm"] <= 12.0
                and scj_b["post_move_ok"]
            )
            if ra_has_slide:
                c30_ok = bool(base_c30 and abs(scj_b["clear_delay_s"] - scj_a["clear_delay_s"]) <= 0.15 and (not scj_a["air"]))
                c30_det = (
                    f"clear={scj_a['clear_delay_s']}->{scj_b['clear_delay_s']}s rest={scj_b['restore_delay_s']}s "
                    f"air={scj_b['air']}(ra={scj_a['air']}) jump_frames={scj_b['jump_frames']} "
                    f"mesh_z_ok={scj_b['mesh_z_restored']} step30={scj_b['exit_step30_deg']}<={step30_lim_ab}(ra={ra_step30}) pel_dz={scj_b['exit_pel_dz30_cm']}<=12"
                )
            else:
                c30_ok = base_c30
                c30_det = (
                    f"clear={scj_b['clear_delay_s']}s rest={scj_b['restore_delay_s']}s air={scj_b['air']} "
                    f"jump_frames={scj_b['jump_frames']} mesh_z_ok={scj_b['mesh_z_restored']} "
                    f"step30={scj_b['exit_step30_deg']}<={step30_lim_ab} pel_dz={scj_b['exit_pel_dz30_cm']}<=12 (no_ra_slide)"
                )
            ab_checks.append({"check": "gate_p0_g15_ab_slide_cancel_parity", "pass": c30_ok, "detail": c30_det})
            ab_checks.append({"check": "gate_p0_g30_ab_slide_cancel_to_stand", "pass": c30_ok, "detail": c30_det})

        if sid.startswith(("S10_", "S10b_")) and not sid.startswith("S10_SlideCancel") and arch in ("GASP", "ALS-GASP"):
            is_sl_10b = sid.startswith("S10b_")
            p8a = _measure_p0_8_slide_ground_contact(fa, is_slope=is_sl_10b)
            p8b = _measure_p0_8_slide_ground_contact(fb, is_slope=is_sl_10b)
            if p8a["detected"] and p8b["detected"]:
                low_diff = round(abs(float(p8b["p95_lowest_rel_cm"]) - float(p8a["p95_lowest_rel_cm"])), 2)
                foot_diff = round(abs(float(p8b["p95_foot_rel_cm"]) - float(p8a["p95_foot_rel_cm"])), 2)
                hov_ok = is_sl_10b or (float(p8b["p95_cap_hover_cm"]) <= max(6.0, float(p8a["p95_cap_hover_cm"]) + 3.0))
                ab_checks.append({
                    "check": "p0_8_ab_slide_ground_contact_le_6cm",
                    "pass": low_diff <= 6.0 and foot_diff <= 6.0 and hov_ok,
                    "detail": f"low_diff={low_diff}cm({p8a['p95_lowest_rel_cm']}->{p8b['p95_lowest_rel_cm']}) foot_diff={foot_diff}cm cap_hov={p8b['p95_cap_hover_cm']}cm",
                })
            t_cut_a = 2.15 if sid.startswith("S10b_") else None
            fa_s = [f for f in fa if t_cut_a is None or float(f.get("t", 0.0)) <= t_cut_a]
            fb_s = [f for f in fb if t_cut_a is None or float(f.get("t", 0.0)) <= t_cut_a]
            sa_tr = _measure_slide_entry_transition(fa_s)
            sb_tr = _measure_slide_entry_transition(fb_s)
            if min_hh_a <= 58.0 and sa_tr["detected"] and sb_tr["detected"]:
                ton_a, ton_b = float(sa_tr["t_onset"]), float(sb_tr["t_onset"])
                fa_ent = [f for f in fa_s if (ton_a - 0.05) <= float(f.get("t", 0.0)) <= (ton_a + 0.45)] or fa_s[:10]
                fb_ent = [f for f in fb_s if (ton_b - 0.05) <= float(f.get("t", 0.0)) <= (ton_b + 0.45)] or fb_s[:10]
                p_ent = compute_paired_frame_metrics(fa_ent, fb_ent, key_bones=scen_lib.HUMAN_KEY_BONES)
                step_lim = max(24.0, round(1.25 * float(sa_tr["max_entry_step_deg"]), 2))
                g6_ok = (
                    float(sb_tr["max_entry_step_deg"]) <= step_lim
                    and p_ent["all_bones_pos_comp_rmse_cm"] <= 5.0
                    and p_ent["all_bones_rot_comp_rmse_deg"] <= 6.0
                )
                g6_det = f"step={sb_tr['max_entry_step_deg']}<={step_lim}deg entry_pos={p_ent['all_bones_pos_comp_rmse_cm']}cm entry_rot={p_ent['all_bones_rot_comp_rmse_deg']}deg seqs={sb_tr['entry_seqs']}"
            else:
                step_lim = round(min(28.0, 1.25 * max(20.0, float(sa_tr["max_sprint_step_deg"]))), 2)
                g6_ok = bool(sb_tr["detected"]) and float(sb_tr["max_entry_step_deg"]) <= step_lim
                g6_det = f"step={sb_tr['max_entry_step_deg']}<={step_lim}deg({sb_tr.get('worst','')}) ra_sprint_step={sa_tr['max_sprint_step_deg']}deg seqs={sb_tr['entry_seqs']}"
            if sid.startswith("S10_"):
                ab_checks = [c for c in ab_checks if c["check"] != "gate_p0_g6_slide_entry_transition"]
                ab_checks.append({"check": "gate_p0_g6_slide_entry_transition", "pass": g6_ok, "detail": g6_det})
            else:
                ab_checks.append({"check": "gate_p0_g6_s10b_uphill_slide_entry_parity", "pass": g6_ok, "detail": g6_det})
            jerk_lim = round(max(2.5, 1.5 * float(sa_tr.get("entry_jerk_rms_deg", 0.0))), 2)
            shrink_diff = round(abs(float(sb_tr.get("shrink_dur_s", 0.0)) - float(sa_tr.get("shrink_dur_s", 0.0))), 3)
            ab_checks.append({
                "check": "gate_p0_g20_slide_entry_smoothness_ab",
                "pass": bool(sb_tr["detected"]) and float(sb_tr["max_entry_step_deg"]) <= step_lim and float(sb_tr.get("entry_jerk_rms_deg", 99.0)) <= jerk_lim and shrink_diff <= 0.15 and int(sb_tr.get("n_entry_frames", 0)) >= 2,
                "detail": f"step={sb_tr['max_entry_step_deg']}<={step_lim}deg jerk={sb_tr.get('entry_jerk_rms_deg')}<={jerk_lim} shrink_diff={shrink_diff}s n={sb_tr.get('n_entry_frames',0)}",
            })

        if arch == "ALS" and sid.startswith(("S10_", "S10b_", "S10c_")) and not sid.startswith("S10_SlideCancel"):
            ref_id = "S10b_Slope_Slide_UpDown" if sid.startswith("S10b_") else "S10_Slide_Under_LowBeam"
            ref_sc = scens_a_alt.get(ref_id)
            flat_sc = scens_a_alt.get("S10_Slide_Under_LowBeam")
            if ref_sc:
                ab_checks.append(
                    _evaluate_p0_24_ab(
                        fb, sb["scenario"],
                        ref_sc["frames"], ref_sc["scenario"],
                        fa_flat_ref=(flat_sc["frames"] if flat_sc else None),
                        scen_flat_ref=(flat_sc["scenario"] if flat_sc else None),
                    )
                )
            else:
                ab_checks.append({
                    "check": "gate_p0_g24_als_slide_pose_and_slope_pitch",
                    "pass": False,
                    "detail": f"missing_8011_slide_ref({ref_id})",
                })

        if s10b_30deg_no_ra:
            ab_checks = [
                c for c in ab_checks
                if c["check"] not in (
                    "ab_ctrl_pitch_rmse_le_3deg",
                    "ab_ctrl_yaw_rmse_le_3deg",
                    "ab_cam_rot_rmse_le_3deg",
                    "ab_key_bones_pos_comp_rmse_le_5cm",
                    "ab_all_bones_pos_comp_rmse_le_5cm",
                    "ab_key_bones_pos_world_rmse_le_5cm",
                    "ab_key_bones_rot_comp_rmse_le_6deg",
                    "ab_all_bones_rot_comp_rmse_le_6deg",
                    "ab_cap_traj_rmse",
                    "ab_anim_state_mismatch_le_15pct",
                )
            ]

        mv_a = {} if s10b_30deg_no_ra else (sa.get("multiview_captures") or (scens_a.get(sid) or {}).get("multiview_captures") or {})
        mv_b = sb.get("multiview_captures") or {}
        mv_sheets: dict[str, str] = {}
        mv_missing: list[str] = []
        mv_blank: list[str] = []
        mv_dir = Path(multiview_out_dir or DEFAULT_MULTIVIEW_DIR) / char_key / sid
        expected_insts = multiview_instants_for_scenario(sid, char_key=char_key)
        extra_insts = [
            inst for inst in ("getup_front_blend", "getup_back_blend")
            if sid.startswith("S12_") and inst in mv_b and inst in mv_a and inst not in expected_insts
        ]
        for inst in expected_insts + extra_insts:
            ia = mv_a.get(inst) or {}
            ib = mv_b.get(inst) or {}
            va = (ia.get("views") or {})
            vb = (ib.get("views") or {})
            if s10b_30deg_no_ra:
                missing_v = [vw for vw in MULTIVIEW_ANGLES if vw not in vb]
                if missing_v:
                    mv_missing.append(f"{inst}:{missing_v}")
                    continue
                for vw in MULTIVIEW_ANGLES:
                    pb = vb[vw].get("path", "")
                    sb_st = png_luma_stats(pb) if pb else {"ok": False}
                    if not sb_st.get("ok"):
                        mv_blank.append(f"RB:{inst}/{vw}")
                if not any(b.startswith(f"RB:{inst}/") for b in mv_blank):
                    out_4v = str(mv_dir / f"round_b_4view_{inst}.png")
                    if build_single_round_multiview_sheet(
                        char_key,
                        sid,
                        inst,
                        {vw: vb[vw]["path"] for vw in MULTIVIEW_ANGLES},
                        out_4v,
                    ):
                        mv_sheets[inst] = out_4v
                    else:
                        mv_sheets[inst] = vb["side"].get("path", "")
                continue
            missing_v = [vw for vw in MULTIVIEW_ANGLES if vw not in va or vw not in vb]
            if missing_v:
                mv_missing.append(f"{inst}:{missing_v}")
                continue
            for vw in MULTIVIEW_ANGLES:
                pa = va[vw].get("path", "")
                pb = vb[vw].get("path", "")
                sa_st = png_luma_stats(pa) if pa else {"ok": False}
                sb_st = png_luma_stats(pb) if pb else {"ok": False}
                if not sa_st.get("ok"):
                    mv_blank.append(f"RA:{inst}/{vw}")
                if not sb_st.get("ok"):
                    mv_blank.append(f"RB:{inst}/{vw}")
            if not any(b.startswith((f"RA:{inst}/", f"RB:{inst}/")) for b in mv_blank):
                out_sheet = str(mv_dir / f"compare_{inst}.png")
                if build_multiview_comparison_sheet(
                    char_key,
                    sid,
                    inst,
                    {vw: va[vw]["path"] for vw in MULTIVIEW_ANGLES},
                    {vw: vb[vw]["path"] for vw in MULTIVIEW_ANGLES},
                    out_sheet,
                ):
                    mv_sheets[inst] = out_sheet
        total_insts = len(expected_insts) + len(extra_insts)
        ab_checks.append({
            "check": "gate_p0_g5_multiview_ab_visual_sheets",
            "pass": (len(mv_sheets) == total_insts and not mv_missing and not mv_blank),
            "detail": f"sheets={len(mv_sheets)}/{total_insts} missing={mv_missing} blank={mv_blank}",
        })

        ok = all(c["pass"] for c in ab_checks)
        if ok:
            pass_n += 1
        else:
            fail_n += 1
        scen_reports[sid] = {
            "status": "PASS" if ok else "FAIL",
            "paired_metrics": paired,
            "distilled_summary": eval_b,
            "checks": ab_checks,
            **({"multiview_sheets": mv_sheets} if mv_sheets else {}),
        }

    s08_div = None
    s08_ran_count = sum(
        1
        for sc_b in (round_b_data.get("scenarios") or [])
        if str((sc_b.get("scenario") or {}).get("id") or "").startswith("S08")
    )
    if arch in ("GASP", "ALS-GASP") and (not round_b_data.get("only_scenarios") or s08_ran_count >= 2):
        s08_div = evaluate_s08_multi_variant_diversity(round_b_data.get("scenarios", []))
        target_sid = next(
            (
                cand
                for cand in (
                    "S08e_Crouch_Vault_1m_Barrier",
                    "S08d_Stand_Vault_1m_Barrier",
                    "S08c_Sprint_Vault_1m_Barrier",
                    "S08_Traversal_Vault_1m_Barrier",
                )
                if cand in scen_reports and isinstance(scen_reports[cand].get("checks"), list)
            ),
            None,
        )
        if target_sid and isinstance(scen_reports[target_sid].get("checks"), list):
            sr_c = scen_reports[target_sid]
            sr_c["checks"].append(s08_div)
            if not s08_div["pass"] and sr_c.get("status") == "PASS":
                sr_c["status"] = "FAIL"
                pass_n -= 1
                fail_n += 1

    la = round_a_data.get("log_audit") or {}
    la_counts = la.get("counts") or {}
    log_a = la.get("total_errors", 0)
    log_a_critical = int(la_counts.get("ensure_failed", 0)) + int(la_counts.get("parms_size", 0)) + int(la_counts.get("pie_error", 0))
    log_b = (round_b_data.get("log_audit") or {}).get("total_errors", 0)
    ok_all = (fail_n == 0 and pass_n > 0 and log_a_critical == 0 and log_b == 0 and (s08_div is None or s08_div["pass"]))
    return {
        "character": char_key,
        "status": "PASS" if ok_all else "FAIL",
        "pass_count": pass_n,
        "fail_count": fail_n,
        "unverified_count": 0,
        "not_run_count": 0,
        "s08_multi_variant_diversity": s08_div,
        "log_errors": {"round_a": log_a, "round_a_critical": log_a_critical, "round_b": log_b},
        "ab_multiview_sheets": {sid: sr["multiview_sheets"] for sid, sr in scen_reports.items() if sr.get("multiview_sheets")},
        "scenarios": scen_reports,
    }


def compare_dog_cross_arch(dog_runs: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Cross-architecture Dog A/B/C parity check (Dog_GASP vs Dog_ALS vs Dog_ALS-GASP, SPEC.md §7.3)."""
    keys = [k for k in ("Dog_GASP", "Dog_ALS", "Dog_ALS-GASP") if k in dog_runs]
    if len(keys) < 3:
        return {"status": "FAIL", "error": f"expected 3 dog runs, got {keys}"}

    pairs = [("Dog_GASP", "Dog_ALS"), ("Dog_GASP", "Dog_ALS-GASP"), ("Dog_ALS", "Dog_ALS-GASP")]
    pair_reports: dict[str, Any] = {}
    pass_n, fail_n = 0, 0
    for a_key, b_key in pairs:
        sa_map = {s["scenario"]["id"]: s for s in dog_runs[a_key].get("scenarios", [])}
        sb_map = {s["scenario"]["id"]: s for s in dog_runs[b_key].get("scenarios", [])}
        p_name = f"{a_key}_vs_{b_key}"
        pair_reports[p_name] = {}
        for sid in sa_map:
            if sid not in sb_map:
                fail_n += 1
                pair_reports[p_name][sid] = {"status": "FAIL", "error": "missing_scenario"}
                continue
            pm = compute_paired_frame_metrics(sa_map[sid]["frames"], sb_map[sid]["frames"], key_bones=scen_lib.DOG_PAW_BONES)
            if all(k in pm for k in ("e_cap_xy_rmse_cm", "e_cap_z_rmse_cm", "e_cam_rot_rmse_deg", "heading_rmse_deg", "e_cap_z_max_cm")):
                cap_3d_rmse = round(math.hypot(pm["e_cap_xy_rmse_cm"], pm["e_cap_z_rmse_cm"]), 3)
                checks = [
                    {"check": "dog_cross_cam_rot_rmse_le_3deg", "pass": pm["e_cam_rot_rmse_deg"] <= 3.0, "detail": f"{pm['e_cam_rot_rmse_deg']}deg"},
                    {"check": "dog_cross_cap_traj_rmse_le_10cm", "pass": cap_3d_rmse <= 10.0, "detail": f"{cap_3d_rmse}cm"},
                    {"check": "dog_cross_heading_rmse_le_8deg", "pass": pm["heading_rmse_deg"] <= 8.0, "detail": f"{pm['heading_rmse_deg']}deg"},
                ]
                if sid.startswith("S09"):
                    post_a = [f for f in sa_map[sid]["frames"] if float(f.get("t", 0.0)) >= 1.80] or sa_map[sid]["frames"][-5:]
                    post_b = [f for f in sb_map[sid]["frames"] if float(f.get("t", 0.0)) >= 1.80] or sb_map[sid]["frames"][-5:]
                    pm_post = compute_paired_frame_metrics(post_a, post_b, key_bones=scen_lib.DOG_PAW_BONES)
                    if "e_cap_z_max_cm" in pm_post:
                        post_z_err = pm_post["e_cap_z_max_cm"]
                        pm["post_trav_z_max_cm"] = post_z_err
                        checks.append({"check": "dog_cross_post_trav_z_le_3cm", "pass": post_z_err <= 3.0, "detail": f"{post_z_err}cm (full_climb={pm['e_cap_z_max_cm']}cm)"})
                    else:
                        checks.append({"check": "dog_cross_post_trav_z_le_3cm", "pass": False, "detail": f"missing_post_paired error={pm_post.get('error')}"})
            else:
                checks = [{"check": "ab_paired_metrics_present", "pass": False, "detail": f"missing_paired_metrics error={pm.get('error')} n_fa={len(sa_map[sid]['frames'])} n_fb={len(sb_map[sid]['frames'])}"}]
            ok = all(c["pass"] for c in checks)
            if ok:
                pass_n += 1
            else:
                fail_n += 1
            pair_reports[p_name][sid] = {"status": "PASS" if ok else "FAIL", "paired": pm, "checks": checks}

    return {
        "status": "PASS" if fail_n == 0 and pass_n > 0 else "FAIL",
        "pass_count": pass_n,
        "fail_count": fail_n,
        "pairs": pair_reports,
    }


def compare_s10b_slope_normal_cross_arch(human_runs: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """SPEC.md §7.2 S10b + P0-24: Cross-architecture steady-state sagittal pitch & zero-coronal tilt <= 8.0/10.0 deg on 15° & 30° slopes."""
    keys = [k for k in ("Human_GASP", "Human_ALS", "Human_ALS-GASP") if k in human_runs]
    if len(keys) < 2:
        return {"status": "FAIL", "error": f"expected >=2 human runs, got {keys}"}

    def _eval_prefix(sid_target: str) -> tuple[bool, dict[str, Any]]:
        series: dict[str, dict[str, Any]] = {}
        for k in keys:
            sc = next((s for s in human_runs[k].get("scenarios", []) if str((s.get("scenario") or {}).get("id", "")) == sid_target), None)
            if sc:
                st = _extract_slide_runs_pose_stats(sc.get("frames", []), sc["scenario"])
                up_r = next((r for r in st["runs"] if r["dir"] == "uphill"), None)
                dn_r = next((r for r in st["runs"] if r["dir"] == "downhill"), None)
                series[k] = {"up": up_r, "dn": dn_r}
        if len(series) < 2:
            return True, {}
        pair_details: dict[str, Any] = {}
        ok_p = True
        skeys = [k for k in keys if k in series]
        for i, a_k in enumerate(skeys):
            for b_k in skeys[i + 1:]:
                ua, da = series[a_k]["up"], series[a_k]["dn"]
                ub, db = series[b_k]["up"], series[b_k]["dn"]
                if not ua or not ub or not da or not db:
                    ok_p = False
                    pair_details[f"{a_k}_vs_{b_k}"] = {"pass": False, "detail": "missing_slope_slide_runs"}
                    continue
                up_sag = round(abs(float(ua["sag_mean"]) - float(ub["sag_mean"])), 2)
                dn_sag = round(abs(float(da["sag_mean"]) - float(db["sag_mean"])), 2)
                cor_diff = round(max(abs(float(ua["cor_mean"]) - float(ub["cor_mean"])), abs(float(da["cor_mean"]) - float(db["cor_mean"]))), 2)
                p_ok = up_sag <= 8.0 and dn_sag <= 8.0 and cor_diff <= 10.0
                if not p_ok:
                    ok_p = False
                pair_details[f"{a_k}_vs_{b_k}"] = {
                    "pass": p_ok,
                    "up_sag_diff_deg": up_sag,
                    "dn_sag_diff_deg": dn_sag,
                    "coronal_diff_deg": cor_diff,
                }
        return ok_p, pair_details

    ok15, pairs15 = _eval_prefix("S10b_Slope_Slide_UpDown")
    ok30, pairs30 = _eval_prefix("S10b_30deg_Slope_Slide_UpDown")
    if not pairs15:
        ok15 = False
    return {
        "status": "PASS" if (ok15 and ok30) else "FAIL",
        "pairs": pairs15,
        **({"pairs_30deg": pairs30} if pairs30 else {}),
    }


# ---------------------------------------------------------------------------
# In-Editor PIE Telemetry Sampling & Collection (only runs inside UE Python)
# ---------------------------------------------------------------------------

def configure_pie_input_no_capture(pc: Any, yaw: float) -> None:
    """Switch PIE PlayerController to GameAndUI (no cursor capture/warp) and reset ControlRotation cleanly."""
    import unreal  # type: ignore

    try:
        try:
            pc.set_editor_property("bShowMouseCursor", True)
        except Exception:
            pc.set_editor_property("show_mouse_cursor", True)
    except Exception as exc:
        unreal.log_warning(f"configure_pie_input_no_capture show_mouse_cursor failed: {exc}")

    try:
        unreal.WidgetBlueprintLibrary.set_input_mode_game_and_ui_ex(
            pc,
            None,
            unreal.MouseLockMode.DO_NOT_LOCK,
            False,
        )
    except Exception as exc:
        unreal.log_warning(f"configure_pie_input_no_capture set_input_mode_game_and_ui_ex failed: {exc}")

    try:
        pc.flush_pressed_keys()
    except Exception as exc:
        unreal.log_warning(f"configure_pie_input_no_capture flush_pressed_keys failed: {exc}")

    try:
        pc.set_ignore_look_input(False)
    except Exception as exc:
        unreal.log_warning(f"configure_pie_input_no_capture set_ignore_look_input failed: {exc}")

    try:
        pc.set_control_rotation(unreal.Rotator(pitch=0.0, yaw=float(yaw), roll=0.0))
    except Exception as exc:
        unreal.log_warning(f"configure_pie_input_no_capture set_control_rotation failed: {exc}")


def emit_mouse_delta(it_lib: Any, pc: Any, dx: float, dy: float) -> bool:
    """Inject real mouse look axis deltas via AnimBuildInputTestLibrary (never SetControlRotation!)."""
    if hasattr(it_lib, "simulate_mouse_delta"):
        return bool(it_lib.simulate_mouse_delta(pc, float(dx), float(dy)))
    ok = True
    if abs(dx) > 1e-6:
        ok = bool(it_lib.simulate_key(pc, "MouseX", "Axis", float(dx))) and ok
    if abs(dy) > 1e-6:
        ok = bool(it_lib.simulate_key(pc, "MouseY", "Axis", float(dy))) and ok
    return ok


def integrate_mouse_sweeps(
    active_sweeps: list[dict[str, Any]],
    t_prev: float,
    t_rel: float,
    input_profile: str,
) -> tuple[float, float]:
    """Integrate continuous mouse_sweep spans over [t_prev, t_rel] with exact total angle conservation."""
    dx_sum, dy_sum = 0.0, 0.0
    still_active: list[dict[str, Any]] = []
    for sw in active_sweeps:
        t0 = float(sw["t0"])
        t1 = float(sw["t1"])
        span = max(1e-4, t1 - t0)
        lo = max(t_prev, t0)
        hi = min(t_rel, t1)
        if hi > lo:
            frac = (hi - lo) / span
            dx_u = float(sw.get("yaw_deg", 0.0)) * scen_lib.MOUSE_UNITS_PER_DEG * frac
            dy_u = float(sw.get("pitch_deg", 0.0)) * scen_lib.MOUSE_UNITS_PER_DEG * frac
            for r_kind, r_arg in scen_lib.resolve_event_for_profile("mouse_delta", (dx_u, dy_u), input_profile, set()):
                if r_kind == "mouse_delta":
                    dx_sum += float(r_arg[0])
                    dy_sum += float(r_arg[1])
        if t_rel < t1 - 1e-6:
            still_active.append(sw)
    active_sweeps[:] = still_active
    return dx_sum, dy_sum


def sample_all_frame(pawn: Any, pc: Any, t_rel: float, bone_names: list[str], obstacle_aabb: dict[str, list[float]] | None = None) -> dict[str, Any]:
    """Capture complete >= 30 Hz per-frame telemetry per SPEC.md §7.1."""
    import unreal  # type: ignore

    loc = pawn.get_actor_location()
    rot = pawn.get_actor_rotation()
    vel = pawn.get_velocity()
    crot = pc.get_control_rotation()
    cap = None
    try:
        cap = pawn.get_editor_property("capsule_component")
    except Exception:
        pass
    if not cap:
        try:
            cap = pawn.get_component_by_class(unreal.CapsuleComponent)
        except Exception:
            cap = None
    cmc = None
    try:
        cmc = pawn.get_editor_property("character_movement")
    except Exception:
        cmc = None
    mover = None
    if not cmc and hasattr(unreal, "CharacterMoverComponent"):
        try:
            mover = pawn.get_component_by_class(unreal.CharacterMoverComponent)
        except Exception:
            mover = None
    mesh = None
    try:
        mesh = pawn.get_editor_property("mesh")
    except Exception:
        pass
    if not mesh:
        try:
            skms = list(pawn.get_components_by_class(unreal.SkeletalMeshComponent) or [])
            if skms:
                mesh = max(skms, key=lambda c: int(c.get_num_bones()))
        except Exception:
            mesh = None

    cap_hh = float(cap.get_scaled_capsule_half_height()) if cap else 88.0
    cap_r = float(cap.get_scaled_capsule_radius()) if cap else 34.0

    # Active camera world loc / rot / FOV / boom_len
    cam_loc = [round(loc.x, 3), round(loc.y, 3), round(loc.z, 3)]
    cam_rot = [round(crot.pitch, 3), round(crot.yaw, 3), round(crot.roll, 3)]
    cam_fov = 90.0
    boom_len: float | None = None
    try:
        for sa in (pawn.get_components_by_class(unreal.SpringArmComponent) or []):
            boom_len = round(float(sa.get_editor_property("target_arm_length")), 3)
            break
    except Exception:
        pass
    try:
        pcm = pc.get_editor_property("player_camera_manager")
        if pcm:
            cl = pcm.get_camera_location()
            cr = pcm.get_camera_rotation()
            cam_loc = [round(cl.x, 3), round(cl.y, 3), round(cl.z, 3)]
            cam_rot = [round(cr.pitch, 3), round(cr.yaw, 3), round(cr.roll, 3)]
            cam_fov = round(float(pcm.get_fov_angle()), 2)
    except Exception:
        try:
            for cc in (pawn.get_components_by_class(unreal.CameraComponent) or []):
                if cc.is_active():
                    tf = cc.get_world_transform()
                    r2 = tf.rotation.rotator()
                    cam_loc = [round(tf.translation.x, 3), round(tf.translation.y, 3), round(tf.translation.z, 3)]
                    cam_rot = [round(r2.pitch, 3), round(r2.yaw, 3), round(r2.roll, 3)]
                    cam_fov = round(float(cc.get_editor_property("field_of_view")), 2)
                    break
        except Exception:
            pass
    if boom_len is None:
        boom_len = round(vec3_dist(cam_loc, [loc.x, loc.y, loc.z]), 3)

    # All skeleton bones (merge canonical list with mesh bone list)
    bones_to_read = list(bone_names)
    if mesh:
        try:
            nb = int(mesh.get_num_bones())
            seen = set(bones_to_read)
            for bi in range(nb):
                bn = str(mesh.get_bone_name(bi))
                if bn not in seen:
                    bones_to_read.append(bn)
                    seen.add(bn)
        except Exception:
            pass

    bones_comp: dict[str, dict[str, list[float]]] = {}
    bones_world: dict[str, list[float]] = {}
    if mesh:
        for bn in bones_to_read:
            try:
                tc = mesh.get_socket_transform(unreal.Name(bn), unreal.RelativeTransformSpace.RTS_COMPONENT)
                tw = mesh.get_socket_transform(unreal.Name(bn), unreal.RelativeTransformSpace.RTS_WORLD)
                bones_comp[bn] = {
                    "loc": [round(tc.translation.x, 3), round(tc.translation.y, 3), round(tc.translation.z, 3)],
                    "rot_quat": [round(tc.rotation.x, 5), round(tc.rotation.y, 5), round(tc.rotation.z, 5), round(tc.rotation.w, 5)],
                }
                bones_world[bn] = [round(tw.translation.x, 3), round(tw.translation.y, 3), round(tw.translation.z, 3)]
            except Exception:
                pass

    # Anim state & overlay & left-hand grip IK
    anim_state: dict[str, Any] = {
        "active_montage": "",
        "montage_pos": 0.0,
        "montage_play_rate": 0.0,
        "montage_len": 0.0,
        "active_db": "",
        "active_seq": "",
        "playback_pos": 0.0,
        "overlay_index": 0,
        "bDoingTraversal": False,
        "bIsTraversing": False,
        "bIsMantling": False,
        "bIsSliding": False,
        "bIsRolling": False,
        "bIsGettingUp": False,
        "bIsRagdoll": False,
        "bRagdollFaceUp": None,
        "pelvis_face_up": None,
        "mesh_cap_xy_cm": None,
        "bIgnoreMoveInput": False,
        "ov_skeletal": "",
        "ov_static": "",
        "grip_err_cm": None,
        "enable_hand_ik_l": None,
        "held_prop": None,
    }
    try:
        anim_state["bIgnoreMoveInput"] = bool(pc.is_move_input_ignored())
    except Exception:
        pass
    for fp in ("bDoingTraversal", "bIsTraversing", "bIsMantling", "bIsSliding"):
        try:
            anim_state[fp] = bool(pawn.get_editor_property(fp))
        except Exception:
            pass
    if anim_state.get("bIsTraversing"):
        anim_state["bDoingTraversal"] = True
    for ov_prop in ("OverlayIndex", "OverlayState", "OverlayPose"):
        try:
            ov_v = pawn.get_editor_property(ov_prop)
            if ov_v is not None:
                anim_state["overlay_index"] = int(ov_v.value) if hasattr(ov_v, "value") else int(ov_v)
                break
        except Exception:
            pass

    ai = mesh.get_anim_instance() if mesh else None
    if ai:
        try:
            m = ai.get_current_active_montage()
            if m:
                anim_state["active_montage"] = m.get_name()
                anim_state["montage_pos"] = round(float(ai.montage_get_position(m)), 3)
                try:
                    anim_state["montage_play_rate"] = round(float(ai.montage_get_play_rate(m)), 3)
                except Exception:
                    pass
                try:
                    anim_state["montage_len"] = round(float(m.get_play_length()), 3)
                except Exception:
                    pass
        except Exception:
            pass
        for cname, outc in (("Enable_HandIK_L", "enable_hand_ik_l"),):
            try:
                cv = ai.get_curve_value(unreal.Name(cname))
                if cv is not None:
                    anim_state[outc] = round(float(cv), 4)
            except Exception:
                pass
        for pname, outk in (
            ("CurrentSelectedDatabase", "active_db"),
            ("CurrentSelectedAnim", "active_seq"),
            ("OverlayIndex", "overlay_index"),
            ("OverlayPoseIndex", "overlay_index"),
            ("OverlayState", "overlay_index"),
            ("OverlayPose", "overlay_index"),
        ):
            try:
                v = ai.get_editor_property(pname)
                if v is not None:
                    if outk == "overlay_index":
                        anim_state[outk] = int(v.value) if hasattr(v, "value") else int(v)
                    else:
                        anim_state[outk] = v.get_name() if hasattr(v, "get_name") else str(v)
            except Exception:
                pass

    # Grip IK + held prop mesh/socket/hand-relative transform capture
    if mesh:
        try:
            hl_w = bones_world.get("hand_l")
            candidates: list[Any] = []
            seen_ids: set[int] = set()
            for comp_src in list(mesh.get_children_components(True) or []) + list(pawn.get_components_by_class(unreal.MeshComponent) or []):
                if comp_src is None or comp_src == mesh:
                    continue
                oid = id(comp_src)
                if oid not in seen_ids:
                    seen_ids.add(oid)
                    candidates.append(comp_src)
            try:
                for aa in (pawn.get_attached_actors() or []):
                    for comp_src in (aa.get_components_by_class(unreal.MeshComponent) or []):
                        oid = id(comp_src)
                        if oid not in seen_ids:
                            seen_ids.add(oid)
                            candidates.append(comp_src)
            except Exception:
                pass

            for ch in candidates:
                cn = ch.get_name()
                is_skel = isinstance(ch, unreal.SkeletalMeshComponent)
                is_stat = isinstance(ch, unreal.StaticMeshComponent)
                if not is_skel and not is_stat:
                    continue
                try:
                    if hasattr(ch, "is_visible") and not ch.is_visible():
                        continue
                    if bool(ch.get_editor_property("hidden_in_game")):
                        continue
                except Exception:
                    pass
                par = None
                par_name = ""
                try:
                    par = ch.get_attach_parent()
                    par_name = par.get_name() if par else ""
                except Exception:
                    pass
                sock_raw = str(ch.get_attach_socket_name())
                attached_to_held_root = ("heldobject" in par_name.lower())
                attached_ok = (par == mesh or sock_raw != "None" or attached_to_held_root)
                prop_mesh = ""
                prop_type = ""
                if is_skel and ("OverlaySkeletalMesh" in cn or "HeldSkeletalMesh" in cn or attached_ok):
                    sk = ch.get_skeletal_mesh_asset() if hasattr(ch, "get_skeletal_mesh_asset") else None
                    if sk:
                        prop_mesh = sk.get_name()
                        prop_type = "skeletal"
                        if not anim_state["ov_skeletal"]:
                            anim_state["ov_skeletal"] = prop_mesh
                    if hl_w and sk:
                        for sock in ("HandIK_Left", "LHIK"):
                            if hasattr(ch, "does_socket_exist") and ch.does_socket_exist(unreal.Name(sock)):
                                sl = ch.get_socket_location(unreal.Name(sock))
                                anim_state["grip_err_cm"] = round(vec3_dist(hl_w, [sl.x, sl.y, sl.z]), 3)
                                break
                elif is_stat and ("OverlayStaticMesh" in cn or "HeldStaticMesh" in cn or attached_ok):
                    sm = ch.get_editor_property("static_mesh")
                    if sm:
                        prop_mesh = sm.get_name()
                        prop_type = "static"
                        if not anim_state["ov_static"]:
                            anim_state["ov_static"] = prop_mesh

                if prop_mesh and anim_state["held_prop"] is None:
                    sock_name = sock_raw
                    if sock_name == "None":
                        try:
                            cur_par = par
                            for _ in range(2):
                                if cur_par is None:
                                    break
                                psn = str(cur_par.get_attach_socket_name())
                                if psn and psn != "None":
                                    sock_name = psn
                                    break
                                if "heldobject" in cur_par.get_name().lower():
                                    sock_name = cur_par.get_name()
                                cur_par = cur_par.get_attach_parent()
                        except Exception:
                            pass
                    if sock_name == "None" and par is not None:
                        sock_name = par.get_name()
                    hand_bn = "hand_l" if ("_l" in sock_name.lower() or "_l_" in sock_name.lower() or any(k in (sock_name + " " + prop_mesh).lower() for k in ("bow", "torch", "barrel"))) else "hand_r"
                    try:
                        sb = str(mesh.get_socket_bone_name(unreal.Name(sock_name)))
                        if sb and sb != "None" and ("hand_l" in sb.lower() or "hand_r" in sb.lower()):
                            hand_bn = sb
                    except Exception:
                        pass
                    tf_prop = ch.get_world_transform()
                    p_loc = [float(tf_prop.translation.x), float(tf_prop.translation.y), float(tf_prop.translation.z)]
                    p_rot_r = tf_prop.rotation.rotator()
                    p_quat = [float(tf_prop.rotation.x), float(tf_prop.rotation.y), float(tf_prop.rotation.z), float(tf_prop.rotation.w)]
                    rel_loc = None
                    rel_quat = None
                    try:
                        tf_hand = mesh.get_socket_transform(unreal.Name(hand_bn), unreal.RelativeTransformSpace.RTS_WORLD)
                        h_loc = [float(tf_hand.translation.x), float(tf_hand.translation.y), float(tf_hand.translation.z)]
                        h_quat = [float(tf_hand.rotation.x), float(tf_hand.rotation.y), float(tf_hand.rotation.z), float(tf_hand.rotation.w)]
                        dp = [p_loc[0] - h_loc[0], p_loc[1] - h_loc[1], p_loc[2] - h_loc[2]]
                        hq_c = quat_conj(h_quat)
                        rel_loc = [round(x, 3) for x in quat_rot_vec(hq_c, dp)]
                        rel_quat = [round(x, 5) for x in quat_mul(hq_c, p_quat)]
                    except Exception:
                        pass
                    anim_state["held_prop"] = {
                        "prop_mesh": prop_mesh,
                        "prop_type": prop_type,
                        "attach_socket": sock_name,
                        "attach_bone": hand_bn,
                        "world_loc": [round(x, 3) for x in p_loc],
                        "world_rot": [round(float(p_rot_r.pitch), 3), round(float(p_rot_r.yaw), 3), round(float(p_rot_r.roll), 3)],
                        "world_quat": [round(x, 5) for x in p_quat],
                        "hand_rel_loc": rel_loc,
                        "hand_rel_quat": rel_quat,
                    }
        except Exception:
            pass

    pen_cm = capsule_aabb_penetration_cm([loc.x, loc.y, loc.z], cap_r, cap_hh, obstacle_aabb)

    paw_ground_z: dict[str, float] = {}
    if "LimbFL_3" in bones_world:
        try:
            wctx = pawn.get_world()
            for paw in scen_lib.DOG_PAW_BONES:
                pw = bones_world.get(paw)
                if not pw:
                    continue
                hit = unreal.SystemLibrary.line_trace_single(
                    wctx,
                    unreal.Vector(pw[0], pw[1], pw[2] + 60.0),
                    unreal.Vector(pw[0], pw[1], pw[2] - 150.0),
                    unreal.TraceTypeQuery.TRACE_TYPE_QUERY1,
                    False,
                    [pawn],
                    unreal.DrawDebugTrace.NONE,
                    True,
                )
                if hit:
                    paw_ground_z[paw] = round(float(hit.to_tuple()[4].z), 3)
        except Exception:
            pass

    is_cr = False
    is_fall = False
    is_swim = False
    mov_mode_str = ""
    grav_scale: float | None = None
    if cmc:
        try:
            is_cr = bool(cmc.is_crouching())
            is_fall = bool(cmc.is_falling())
            is_swim = bool(cmc.is_swimming())
            mov_mode_str = str(cmc.movement_mode)
        except Exception:
            pass
        try:
            grav_scale = round(float(cmc.get_editor_property("gravity_scale")), 3)
        except Exception:
            pass
    elif mover:
        grav_scale = 1.0
        try:
            is_cr = bool(mover.is_crouching())
        except Exception:
            pass
        try:
            is_fall = bool(mover.is_falling())
        except Exception:
            pass
        try:
            mm_name = str(mover.get_movement_mode_name())
            mov_mode_str = f"MOVE_{mm_name}" if mm_name and not mm_name.upper().startswith("MOVE_") else mm_name
        except Exception:
            pass
        is_swim = ("SWIM" in mov_mode_str.upper())
        if "SLID" in mov_mode_str.upper():
            anim_state["bIsSliding"] = True

    # Check ActorComponents (e.g. BPC_ALS_SlideAction) & AnimInstance for bIsSliding
    if not anim_state.get("bIsSliding"):
        try:
            for comp in (pawn.get_components_by_class(unreal.ActorComponent) or []):
                try:
                    if bool(comp.get_editor_property("bIsSliding")):
                        anim_state["bIsSliding"] = True
                        break
                except Exception:
                    pass
        except Exception:
            pass
    if not anim_state.get("bIsSliding") and ai:
        try:
            if bool(ai.get_editor_property("bIsSliding")):
                anim_state["bIsSliding"] = True
        except Exception:
            pass

    # Semantic locomotion/action state for StateMachine / dynamic-slot architectures (e.g. ALS / ALS-GASP)
    for fp in ("bIsRolling", "bIsGettingUp", "bIsRagdoll", "bIsRagdolling"):
        try:
            v_fp = bool(pawn.get_editor_property(fp))
            if fp == "bIsRagdolling":
                if v_fp:
                    anim_state["bIsRagdoll"] = True
            elif v_fp:
                anim_state[fp] = True
        except Exception:
            pass
    if ai:
        for cv_n, cv_k in (("FootLock_L", "foot_lock_l"), ("FootLock_R", "foot_lock_r")):
            try:
                anim_state[cv_k] = round(float(ai.get_curve_value(unreal.Name(cv_n))), 3)
            except Exception:
                pass
        for fp in ("bIsRolling", "bIsGettingUp", "bIsRagdoll", "bIsRagdolling"):
            try:
                v_fp = bool(ai.get_editor_property(fp))
                if fp == "bIsRagdolling":
                    if v_fp:
                        anim_state["bIsRagdoll"] = True
                elif v_fp and not anim_state.get(fp):
                    anim_state[fp] = True
            except Exception:
                pass
    for fu_prop in ("bRagdollFaceUp", "RagdollFaceUp"):
        try:
            v_fu = pawn.get_editor_property(fu_prop)
            if v_fu is not None:
                anim_state["bRagdollFaceUp"] = bool(v_fu)
                break
        except Exception:
            pass
    if anim_state.get("bRagdollFaceUp") is None and ai:
        for fu_prop in ("bRagdollFaceUp", "RagdollFaceUp"):
            try:
                v_fu = ai.get_editor_property(fu_prop)
                if v_fu is not None:
                    anim_state["bRagdollFaceUp"] = bool(v_fu)
                    break
            except Exception:
                pass
    mesh_sim_pelvis = False
    if mesh:
        try:
            mesh_sim_pelvis = bool(mesh.is_simulating_physics(unreal.Name("pelvis")))
        except Exception:
            pass
        try:
            ml = mesh.get_world_location()
            anim_state["mesh_cap_xy_cm"] = round(math.hypot(float(ml.x) - loc.x, float(ml.y) - loc.y), 3)
        except Exception:
            pass
        try:
            anim_state["mesh_rel_z"] = round(float(mesh.get_relative_location().z), 2)
        except Exception:
            pass
        try:
            tf_pel = mesh.get_socket_transform(unreal.Name("pelvis"), unreal.RelativeTransformSpace.RTS_WORLD)
            pq_w = [float(tf_pel.rotation.x), float(tf_pel.rotation.y), float(tf_pel.rotation.z), float(tf_pel.rotation.w)]
            pel_right = quat_rot_vec(pq_w, [0.0, 1.0, 0.0])
            anim_state["pelvis_face_up"] = bool(pel_right[2] > 0.0)
        except Exception:
            pass

    def _read_str_prop(obj: Any, names: tuple[str, ...]) -> str:
        if not obj:
            return ""
        for pn in names:
            try:
                v = obj.get_editor_property(pn)
                if v is not None:
                    return str(v)
            except Exception:
                pass
        return ""

    def _read_bool_prop(obj: Any, names: tuple[str, ...]) -> bool:
        if not obj:
            return False
        for pn in names:
            try:
                v = obj.get_editor_property(pn)
                if v is not None:
                    return bool(v)
            except Exception:
                pass
        return False

    mov_state = _read_str_prop(ai, ("MovementState",)) or _read_str_prop(pawn, ("MovementState",))
    mov_action = _read_str_prop(ai, ("MovementAction",)) or _read_str_prop(pawn, ("MovementAction",))
    gait_str = _read_str_prop(ai, ("Gait",)) or _read_str_prop(pawn, ("Gait",))
    gait_blend = -1.0
    if ai:
        try:
            gb = ai.get_editor_property("GaitBlend")
            if gb is not None:
                gait_blend = float(gb)
        except Exception:
            pass
    in_air_flag = is_fall or _read_bool_prop(ai, ("bIsInAir", "bIsNotGrounded", "IsInAir")) or ("IN_AIR" in mov_state.upper() or "INAIR" in mov_state.upper())
    rotate_ip = _read_bool_prop(ai, ("bRotateL", "RotateL", "bRotateR", "RotateR"))
    should_move = (math.hypot(vel.x, vel.y) >= 15.0) or _read_bool_prop(ai, ("bShouldMove", "ShouldMove"))
    m_name = str(anim_state.get("active_montage") or "")
    if not anim_state.get("bIsRagdoll") and (("RAGDOLL" in mov_state.upper()) or mesh_sim_pelvis):
        anim_state["bIsRagdoll"] = True
    if not anim_state.get("bIsGettingUp") and (("GETTING" in mov_action.upper()) or ("getup" in m_name.lower())):
        anim_state["bIsGettingUp"] = True
    if not anim_state.get("bIsRolling") and (("ROLL" in mov_action.upper()) or ("roll" in m_name.lower())):
        anim_state["bIsRolling"] = True

    if anim_state.get("bDoingTraversal") or anim_state.get("bIsMantling") or ("MANTL" in mov_state.upper()) or ("MANTL" in mov_action.upper()) or any(k in m_name for k in ("Mantle", "Climb", "Vault", "Hurdle", "Traversal")):
        sem_state = "TRAVERSAL"
    elif anim_state.get("bIsRagdoll") or ("RAGDOLL" in mov_state.upper()):
        sem_state = "RAGDOLL"
    elif anim_state.get("bIsGettingUp") or ("GETTING" in mov_action.upper()) or ("GetUp" in m_name):
        sem_state = "GETUP"
    elif anim_state.get("bIsRolling") or ("ROLL" in mov_action.upper()) or ("Roll" in m_name):
        sem_state = "ROLL"
    elif anim_state.get("bIsSliding"):
        sem_state = "SLIDE"
    elif in_air_flag:
        sem_state = "ALS:IN_AIR"
    elif is_cr:
        sem_state = "ALS:CROUCH_MOVE" if should_move else "ALS:CROUCH_IDLE"
    elif should_move:
        spd_xy = math.hypot(vel.x, vel.y)
        if "SPRINT" in gait_str.upper() or gait_blend >= 2.5 or spd_xy >= 450.0:
            sem_state = "ALS:SPRINT"
        elif "WALK" in gait_str.upper() or (0.0 < gait_blend <= 1.45) or spd_xy < 240.0:
            sem_state = "ALS:WALK"
        else:
            sem_state = "ALS:RUN"
    elif rotate_ip or (bool(re.match(r"^AnimMontage_\d+$", m_name)) and math.hypot(vel.x, vel.y) < 15.0):
        sem_state = "ALS:TURN_IP"
    else:
        sem_state = "ALS:IDLE"
    anim_state["semantic_state"] = sem_state

    return {
        "t": round(t_rel, 4),
        "capsule": {
            "loc": [round(loc.x, 3), round(loc.y, 3), round(loc.z, 3)],
            "rot": [round(rot.pitch, 3), round(rot.yaw, 3), round(rot.roll, 3)],
            "vel": [round(vel.x, 3), round(vel.y, 3), round(vel.z, 3)],
            "spd2": round(math.hypot(vel.x, vel.y), 3),
            "spd3": round(math.sqrt(vel.x ** 2 + vel.y ** 2 + vel.z ** 2), 3),
            "cap_hh": round(cap_hh, 2),
            "cap_r": round(cap_r, 2),
            "movement_mode": mov_mode_str,
            "bIsCrouched": is_cr,
            "bIsFalling": is_fall,
            "bIsSwimming": is_swim,
            "gravity_scale": grav_scale,
        },
        "camera": {
            "control_rot": [round(crot.pitch, 3), round(crot.yaw, 3), round(crot.roll, 3)],
            "active_cam_loc": cam_loc,
            "active_cam_rot": cam_rot,
            "fov": cam_fov,
            "boom_len": boom_len,
        },
        "anim_state": anim_state,
        "bones_comp": bones_comp,
        "bones_world": bones_world,
        "collision_audit": {"penetration_cm": pen_cm, "paw_ground_z": paw_ground_z},
    }


DEFAULT_MULTIVIEW_DIR = r"D:\AnmationBP\AnimDistillCleanHub\Saved\AnimLoco\pie_matrix\ab_multiview"
MULTIVIEW_ANGLES = ("front", "side", "back", "top_iso")

_FONT_5X7: dict[str, tuple[str, ...]] = {
    "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    "B": ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    "C": ("01110", "10001", "10000", "10000", "10000", "10001", "01110"),
    "D": ("11110", "10001", "10001", "10001", "10001", "10001", "11110"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "F": ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    "G": ("01110", "10001", "10000", "10111", "10001", "10001", "01110"),
    "H": ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    "I": ("01110", "00100", "00100", "00100", "00100", "00100", "01110"),
    "J": ("00111", "00010", "00010", "00010", "10010", "10010", "01100"),
    "K": ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    "L": ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    "M": ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    "N": ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "P": ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    "Q": ("01110", "10001", "10001", "10001", "10101", "10010", "01101"),
    "R": ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    "T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    "U": ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    "V": ("10001", "10001", "10001", "10001", "10001", "01010", "00100"),
    "W": ("10001", "10001", "10001", "10101", "10101", "11011", "10001"),
    "X": ("10001", "10001", "01010", "00100", "01010", "10001", "10001"),
    "Y": ("10001", "10001", "01010", "00100", "00100", "00100", "00100"),
    "Z": ("11111", "00001", "00010", "00100", "01000", "10000", "11111"),
    "0": ("01110", "10001", "10011", "10101", "11001", "10001", "01110"),
    "1": ("00100", "01100", "00100", "00100", "00100", "00100", "01110"),
    "2": ("01110", "10001", "00001", "00110", "01000", "10000", "11111"),
    "3": ("11110", "00001", "00001", "01110", "00001", "00001", "11110"),
    "4": ("00010", "00110", "01010", "10010", "11111", "00010", "00010"),
    "5": ("11111", "10000", "11110", "00001", "00001", "10001", "01110"),
    "6": ("01110", "10000", "10000", "11110", "10001", "10001", "01110"),
    "7": ("11111", "00001", "00010", "00100", "01000", "01000", "01000"),
    "8": ("01110", "10001", "10001", "01110", "10001", "10001", "01110"),
    "9": ("01110", "10001", "10001", "01111", "00001", "00001", "01110"),
    "-": ("00000", "00000", "00000", "11111", "00000", "00000", "00000"),
    "_": ("00000", "00000", "00000", "00000", "00000", "00000", "11111"),
    ":": ("00000", "00100", "00100", "00000", "00100", "00100", "00000"),
    ".": ("00000", "00000", "00000", "00000", "00000", "01100", "01100"),
    "|": ("00100", "00100", "00100", "00100", "00100", "00100", "00100"),
    "(": ("00010", "00100", "01000", "01000", "01000", "00100", "00010"),
    ")": ("01000", "00100", "00010", "00010", "00010", "00100", "01000"),
    "/": ("00001", "00010", "00010", "00100", "01000", "01000", "10000"),
    " ": ("00000", "00000", "00000", "00000", "00000", "00000", "00000"),
}


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)


def write_png_rgba(path: str, w: int, h: int, rgba: bytes | bytearray) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    stride = w * 4
    raw = b"".join(b"\x00" + bytes(rgba[y * stride : (y + 1) * stride]) for y in range(h))
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", zlib.compress(raw, 6)) + _png_chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)


def read_png_rgba(path: str) -> tuple[int, int, bytearray]:
    with open(path, "rb") as f:
        data = f.read()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"Not PNG: {path}")
    pos = 8
    w = h = color_type = bit_depth = 0
    idat_parts: list[bytes] = []
    while pos + 8 <= len(data):
        ln = struct.unpack(">I", data[pos : pos + 4])[0]
        tag = data[pos + 4 : pos + 8]
        chunk = data[pos + 8 : pos + 8 + ln]
        pos += 12 + ln
        if tag == b"IHDR":
            w, h, bit_depth, color_type, _, _, _ = struct.unpack(">IIBBBBB", chunk)
        elif tag == b"IDAT":
            idat_parts.append(chunk)
        elif tag == b"IEND":
            break
    if bit_depth != 8 or color_type not in (2, 6) or w <= 0 or h <= 0:
        raise ValueError(f"Unsupported PNG {w}x{h} bd={bit_depth} ct={color_type}")
    bpp = 3 if color_type == 2 else 4
    raw = zlib.decompress(b"".join(idat_parts))
    row_len = w * bpp
    out = bytearray(w * h * 4)
    prev = bytearray(row_len)
    idx = 0
    for y in range(h):
        ft = raw[idx]
        idx += 1
        scan = raw[idx : idx + row_len]
        idx += row_len
        cur = bytearray(row_len)
        for x in range(row_len):
            a = cur[x - bpp] if x >= bpp else 0
            b = prev[x]
            c = prev[x - bpp] if x >= bpp else 0
            v = scan[x]
            if ft == 0:
                cur[x] = v
            elif ft == 1:
                cur[x] = (v + a) & 0xFF
            elif ft == 2:
                cur[x] = (v + b) & 0xFF
            elif ft == 3:
                cur[x] = (v + ((a + b) >> 1)) & 0xFF
            elif ft == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                cur[x] = (v + pr) & 0xFF
            else:
                raise ValueError(f"Unsupported PNG filter {ft}")
        prev = cur
        oy = y * w * 4
        if bpp == 4:
            for px in range(w):
                si = px * 4
                di = oy + px * 4
                out[di : di + 4] = bytes((cur[si], cur[si + 1], cur[si + 2], 255))
        else:
            for px in range(w):
                si = px * 3
                di = oy + px * 4
                out[di : di + 4] = bytes((cur[si], cur[si + 1], cur[si + 2], 255))
    return w, h, out


def png_luma_stats(path: str) -> dict[str, Any]:
    if not os.path.isfile(path):
        return {"ok": False, "w": 0, "h": 0, "mean_luma": 0.0, "std_luma": 0.0}
    try:
        w, h, buf = read_png_rgba(path)
    except Exception:
        return {"ok": False, "w": 0, "h": 0, "mean_luma": 0.0, "std_luma": 0.0}
    step = max(1, (w * h) // 4096)
    lumas: list[float] = []
    for p in range(0, w * h, step):
        o = p * 4
        lumas.append(0.299 * buf[o] + 0.587 * buf[o + 1] + 0.114 * buf[o + 2])
    mean_l = sum(lumas) / len(lumas) if lumas else 0.0
    var_l = sum((v - mean_l) ** 2 for v in lumas) / len(lumas) if lumas else 0.0
    std_l = math.sqrt(var_l)
    return {
        "ok": bool(w >= 64 and h >= 64 and mean_l >= 3.0 and std_l >= 2.0),
        "w": w,
        "h": h,
        "mean_luma": round(mean_l, 2),
        "std_luma": round(std_l, 2),
    }


def _draw_text_5x7(buf: bytearray, w: int, h: int, x0: int, y0: int, text: str, color: tuple[int, int, int] = (240, 244, 250), scale: int = 2) -> None:
    cx = x0
    r, g, b = color
    for ch in text.upper():
        glyph = _FONT_5X7.get(ch, _FONT_5X7[" "])
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit != "1":
                    continue
                for sy in range(scale):
                    py = y0 + gy * scale + sy
                    if not (0 <= py < h):
                        continue
                    for sx in range(scale):
                        px = cx + gx * scale + sx
                        if 0 <= px < w:
                            oi = (py * w + px) * 4
                            buf[oi], buf[oi + 1], buf[oi + 2], buf[oi + 3] = r, g, b, 255
        cx += 6 * scale


def build_multiview_comparison_sheet(
    char_key: str,
    sid: str,
    instant: str,
    views_a: dict[str, str],
    views_b: dict[str, str],
    out_path: str,
) -> bool:
    """Stitch 4 synchronized Round A (Left) vs Round B (Right) PNGs into one labeled 2x4 comparison PNG."""
    imgs_a: dict[str, tuple[int, int, bytearray]] = {}
    imgs_b: dict[str, tuple[int, int, bytearray]] = {}
    for vw in MULTIVIEW_ANGLES:
        pa, pb = views_a.get(vw, ""), views_b.get(vw, "")
        if not pa or not pb or not os.path.isfile(pa) or not os.path.isfile(pb):
            return False
        imgs_a[vw] = read_png_rgba(pa)
        imgs_b[vw] = read_png_rgba(pb)

    cw = max(v[0] for v in list(imgs_a.values()) + list(imgs_b.values()))
    ch = max(v[1] for v in list(imgs_a.values()) + list(imgs_b.values()))
    pad = 12
    hdr_h = 56
    row_lbl_h = 22
    total_w = 2 * cw + 3 * pad
    total_h = hdr_h + len(MULTIVIEW_ANGLES) * (row_lbl_h + ch + pad) + pad
    canvas = bytearray([22, 26, 34, 255] * (total_w * total_h))

    _draw_text_5x7(canvas, total_w, total_h, pad, 10, f"{char_key} | {sid} | {instant}", (245, 220, 120), scale=2)
    _draw_text_5x7(canvas, total_w, total_h, pad, 34, "ORIGINAL (ROUND A)", (130, 220, 255), scale=2)
    _draw_text_5x7(canvas, total_w, total_h, 2 * pad + cw, 34, "DISTILLED (ROUND B)", (130, 255, 160), scale=2)

    row_titles = {
        "front": "FRONT",
        "side": "SIDE (ORTHO PROFILE)",
        "back": "BACK",
        "top_iso": "TOP-45-ISO",
    }

    def blit(src: bytearray, sw: int, sh: int, dx0: int, dy0: int) -> None:
        cw_copy = min(sw, total_w - dx0) * 4
        for y in range(min(sh, total_h - dy0)):
            si = y * sw * 4
            di = ((dy0 + y) * total_w + dx0) * 4
            canvas[di : di + cw_copy] = src[si : si + cw_copy]

    for idx_r, vw in enumerate(MULTIVIEW_ANGLES):
        ry = hdr_h + idx_r * (row_lbl_h + ch + pad)
        _draw_text_5x7(canvas, total_w, total_h, pad, ry + 3, row_titles.get(vw, vw.upper()), (210, 218, 232), scale=2)
        wa, ha, ba = imgs_a[vw]
        wb, hb, bb = imgs_b[vw]
        blit(ba, wa, ha, pad, ry + row_lbl_h)
        blit(bb, wb, hb, 2 * pad + cw, ry + row_lbl_h)

    write_png_rgba(out_path, total_w, total_h, canvas)
    return os.path.isfile(out_path)


def build_single_round_multiview_sheet(
    char_key: str,
    sid: str,
    instant: str,
    views: dict[str, str],
    out_path: str,
    *,
    round_label: str = "DISTILLED (ROUND B)",
) -> bool:
    """Stitch 4 single-round views (Front/Side/Back/Top-45-Iso) into one labeled 2x2 inspection PNG."""
    imgs: dict[str, tuple[int, int, bytearray]] = {}
    for vw in MULTIVIEW_ANGLES:
        pv = views.get(vw, "")
        if not pv or not os.path.isfile(pv):
            return False
        imgs[vw] = read_png_rgba(pv)

    cw = max(v[0] for v in imgs.values())
    ch = max(v[1] for v in imgs.values())
    pad = 12
    hdr_h = 56
    cell_lbl_h = 22
    total_w = 2 * cw + 3 * pad
    total_h = hdr_h + 2 * (cell_lbl_h + ch + pad) + pad
    canvas = bytearray([22, 26, 34, 255] * (total_w * total_h))

    _draw_text_5x7(canvas, total_w, total_h, pad, 10, f"{char_key} | {sid} | {instant}", (245, 220, 120), scale=2)
    _draw_text_5x7(canvas, total_w, total_h, pad, 34, round_label, (130, 255, 160), scale=2)

    titles = {
        "front": "FRONT",
        "side": "SIDE (ORTHO PROFILE)",
        "back": "BACK",
        "top_iso": "TOP-45-ISO",
    }

    def blit(src: bytearray, sw: int, sh: int, dx0: int, dy0: int) -> None:
        cw_copy = min(sw, total_w - dx0) * 4
        for y in range(min(sh, total_h - dy0)):
            si = y * sw * 4
            di = ((dy0 + y) * total_w + dx0) * 4
            canvas[di : di + cw_copy] = src[si : si + cw_copy]

    for idx_v, vw in enumerate(MULTIVIEW_ANGLES):
        col = idx_v % 2
        row = idx_v // 2
        cx0 = pad + col * (cw + pad)
        cy0 = hdr_h + row * (cell_lbl_h + ch + pad)
        _draw_text_5x7(canvas, total_w, total_h, cx0, cy0 + 3, titles.get(vw, vw.upper()), (210, 218, 232), scale=2)
        wv, hv, bv = imgs[vw]
        blit(bv, wv, hv, cx0, cy0 + cell_lbl_h)

    write_png_rgba(out_path, total_w, total_h, canvas)
    return os.path.isfile(out_path)


def _uobj_alive(obj: Any) -> bool:
    if obj is None:
        return False
    try:
        return bool(obj.get_name())
    except Exception:
        return False


class MultiViewPieCapturer:
    """Transient PIE-only 4-angle SceneCapture2D renderer (never saves packages or mutates PlayerCameraManager)."""

    def __init__(self, world: Any, out_root: str, round_tag: str, width: int = 480, height: int = 300) -> None:
        self.world = world
        self.out_root = out_root
        self.round_tag = round_tag
        self.width = int(width)
        self.height = int(height)
        self.actor = None
        self.comp = None
        self.rt = None
        self._ensure_actor()

    def _ensure_actor(self, center_hint: list[float] | None = None) -> None:
        import unreal  # type: ignore

        if _uobj_alive(self.actor) and _uobj_alive(self.comp) and _uobj_alive(self.rt):
            return
        scs = unreal.GameplayStatics.get_all_actors_of_class(self.world, unreal.SceneCapture2D) or []
        valid_scs = [a for a in scs if _uobj_alive(a)]
        if valid_scs:
            if center_hint is not None:
                def _d2(a: Any) -> float:
                    try:
                        al = a.get_actor_location()
                        return (al.x - center_hint[0]) ** 2 + (al.y - center_hint[1]) ** 2
                    except Exception:
                        return 1e18
                self.actor = min(valid_scs, key=_d2)
            else:
                self.actor = valid_scs[-1]
        else:
            self.actor = None
        if not _uobj_alive(self.actor):
            raise RuntimeError("No valid SceneCapture2D actor available in PIE world")
        self.comp = self.actor.get_editor_property("capture_component2d")
        if not _uobj_alive(self.comp):
            raise RuntimeError("SceneCapture2D has null capture_component2d")
        if not _uobj_alive(self.rt):
            self.rt = unreal.RenderingLibrary.create_render_target2d(
                self.world,
                self.width,
                self.height,
                unreal.TextureRenderTargetFormat.RTF_RGBA8_SRGB,
            )
        self.comp.set_editor_property("texture_target", self.rt)
        self.comp.set_editor_property("capture_source", unreal.SceneCaptureSource.SCS_FINAL_COLOR_LDR)
        self.comp.set_editor_property("capture_every_frame", False)
        self.comp.set_editor_property("capture_on_movement", False)
        self.comp.set_editor_property("always_persist_rendering_state", False)

    def capture_4views(self, char_key: str, sid: str, instant: str, center: list[float], fwd_yaw_deg: float, *, framing: str = "full") -> dict[str, Any]:
        import unreal  # type: ignore

        self._ensure_actor(center_hint=center)

        out_dir = os.path.join(self.out_root, char_key, sid)
        os.makedirs(out_dir, exist_ok=True)
        yr = math.radians(float(fwd_yaw_deg))
        fx, fy = math.cos(yr), math.sin(yr)
        rx, ry = -fy, fx
        cx, cy, cz = float(center[0]), float(center[1]), float(center[2])

        if framing == "closeup":
            view_specs = [
                ("front",   [cx + 110.0 * fx + 28.0 * rx, cy + 110.0 * fy + 28.0 * ry, cz + 10.0], [cx, cy, cz], None),
                ("side",    [cx + 130.0 * rx, cy + 130.0 * ry, cz + 5.0],                         [cx, cy, cz], 120.0),
                ("back",    [cx - 115.0 * fx - 20.0 * rx, cy - 115.0 * fy - 20.0 * ry, cz + 15.0], [cx, cy, cz], None),
                ("top_iso", [cx + 80.0 * fx + 80.0 * rx, cy + 80.0 * fy + 80.0 * ry, cz + 95.0],  [cx, cy, cz], None),
            ]
            persp_fov = 42.0
        else:
            view_specs = [
                ("front",   [cx + 230.0 * fx, cy + 230.0 * fy, cz + 25.0],  [cx, cy, cz + 5.0], None),
                ("side",    [cx + 260.0 * rx, cy + 260.0 * ry, cz + 10.0],  [cx, cy, cz],       280.0),
                ("back",    [cx - 240.0 * fx, cy - 240.0 * fy, cz + 35.0],  [cx, cy, cz + 5.0], None),
                ("top_iso", [cx - 180.0 * fx + 180.0 * rx, cy - 180.0 * fy + 180.0 * ry, cz + 220.0], [cx, cy, cz], None),
            ]
            persp_fov = 55.0
        try:
            ignore_actors: list[Any] = [self.actor]
            ignore_actors.extend([p for p in (unreal.GameplayStatics.get_all_actors_of_class(self.world, unreal.Pawn) or []) if _uobj_alive(p)])
        except Exception:
            ignore_actors = [self.actor]

        def _trace_unoccluded(c_eye: list[float], c_tgt: list[float]) -> tuple[list[float], bool]:
            try:
                hit = unreal.SystemLibrary.line_trace_single(
                    self.world,
                    unreal.Vector(*c_tgt),
                    unreal.Vector(*c_eye),
                    unreal.TraceTypeQuery.TRACE_TYPE_QUERY1,
                    False,
                    ignore_actors,
                    unreal.DrawDebugTrace.NONE,
                    True,
                )
            except Exception:
                return c_eye, True
            if not hit:
                return c_eye, True
            try:
                hp = hit.to_tuple()[4]
                vx, vy, vz = float(c_eye[0]) - float(c_tgt[0]), float(c_eye[1]) - float(c_tgt[1]), float(c_eye[2]) - float(c_tgt[2])
                d_full = math.sqrt(vx * vx + vy * vy + vz * vz)
                hx, hy, hz = float(hp.x) - float(c_tgt[0]), float(hp.y) - float(c_tgt[1]), float(hp.z) - float(c_tgt[2])
                d_hit = math.sqrt(hx * hx + hy * hy + hz * hz)
                if d_full > 1e-3 and d_hit >= 65.0:
                    pull = max(55.0, d_hit - 18.0) / d_full
                    pulled = [float(c_tgt[0]) + vx * pull, float(c_tgt[1]) + vy * pull, float(c_tgt[2]) + vz * pull]
                    hit2 = unreal.SystemLibrary.line_trace_single(
                        self.world,
                        unreal.Vector(*c_tgt),
                        unreal.Vector(*pulled),
                        unreal.TraceTypeQuery.TRACE_TYPE_QUERY1,
                        False,
                        ignore_actors,
                        unreal.DrawDebugTrace.NONE,
                        True,
                    )
                    if not hit2:
                        return pulled, True
            except Exception:
                pass
            return c_eye, False

        views_meta: dict[str, Any] = {}
        try:
            unreal.GameplayStatics.set_game_paused(self.world, True)
        except Exception:
            pass
        try:
            for vname, eye, tgt, ortho_w in view_specs:
                raw_attempts: list[tuple[list[float], list[float]]] = [(eye, tgt)]
                dx, dy, dz = eye[0] - cx, eye[1] - cy, eye[2] - cz
                if vname in ("front", "back", "top_iso"):
                    raw_attempts.append(([cx + 0.68 * dx, cy + 0.68 * dy, cz + dz + 25.0], tgt))
                    raw_attempts.append(([cx + 0.52 * dx, cy + 0.52 * dy, cz + dz + 40.0], tgt))
                if vname == "front":
                    raw_attempts.append(([cx + 150.0 * fx, cy + 150.0 * fy, cz + 130.0], tgt))
                    raw_attempts.append(([cx + 125.0 * fx + 85.0 * rx, cy + 125.0 * fy + 85.0 * ry, cz + 125.0], tgt))
                    raw_attempts.append(([cx + 125.0 * fx - 85.0 * rx, cy + 125.0 * fy - 85.0 * ry, cz + 125.0], tgt))
                    raw_attempts.append(([cx + 115.0 * fx, cy + 115.0 * fy, cz + 155.0], tgt))
                elif vname == "back":
                    raw_attempts.append(([cx - 150.0 * fx, cy - 150.0 * fy, cz + 130.0], tgt))
                    raw_attempts.append(([cx - 125.0 * fx + 85.0 * rx, cy - 125.0 * fy + 85.0 * ry, cz + 125.0], tgt))
                elif vname == "top_iso":
                    raw_attempts.append(([cx - 130.0 * fx - 130.0 * rx, cy - 130.0 * fy - 130.0 * ry, cz + 210.0], tgt))
                    raw_attempts.append(([cx + 120.0 * fx + 120.0 * rx, cy + 120.0 * fy + 120.0 * ry, cz + 230.0], tgt))
                elif vname == "side":
                    raw_attempts.append(([cx + 0.68 * dx, cy + 0.68 * dy, cz + dz + 20.0], tgt))
                    raw_attempts.append(([cx + 0.52 * dx, cy + 0.52 * dy, cz + dz + 35.0], tgt))
                    raw_attempts.append(([cx - 0.68 * dx, cy - 0.68 * dy, cz + dz + 20.0], tgt))
                    raw_attempts.append(([cx + 150.0 * rx, cy + 150.0 * ry, cz + 115.0], tgt))
                clear_attempts: list[tuple[list[float], list[float]]] = []
                blocked_attempts: list[tuple[list[float], list[float]]] = []
                for c_eye, c_tgt in raw_attempts:
                    resolved_eye, is_clear = _trace_unoccluded(c_eye, c_tgt)
                    if is_clear:
                        clear_attempts.append((resolved_eye, c_tgt))
                    else:
                        blocked_attempts.append((resolved_eye, c_tgt))
                attempts = clear_attempts + blocked_attempts
                if attempts:
                    attempts = [attempts[0]] + attempts
                fname = f"{self.round_tag}_{instant}_{vname}.png"
                fpath = os.path.join(out_dir, fname)
                st: dict[str, Any] = {"ok": False, "w": 0, "h": 0, "mean_luma": 0.0, "std_luma": 0.0}
                for a_idx, (a_eye, a_tgt) in enumerate(attempts):
                    rot = unreal.MathLibrary.find_look_at_rotation(unreal.Vector(*a_eye), unreal.Vector(*a_tgt))
                    self.actor.set_actor_location_and_rotation(unreal.Vector(*a_eye), rot, False, True)
                    if ortho_w is not None:
                        self.comp.set_editor_property("projection_type", unreal.CameraProjectionMode.ORTHOGRAPHIC)
                        self.comp.set_editor_property("ortho_width", float(ortho_w))
                    else:
                        self.comp.set_editor_property("projection_type", unreal.CameraProjectionMode.PERSPECTIVE)
                        self.comp.set_editor_property("fov_angle", persp_fov)
                    if a_idx == 0:
                        self.comp.capture_scene()
                    self.comp.capture_scene()
                    unreal.RenderingLibrary.export_render_target(self.world, self.rt, out_dir, fname)
                    st = png_luma_stats(fpath)
                    if st.get("ok"):
                        break
                    time.sleep(0.015)
                st["path"] = fpath
                views_meta[vname] = st
        finally:
            try:
                unreal.GameplayStatics.set_game_paused(self.world, False)
            except Exception:
                pass
        return {"views": views_meta, "center": [round(cx, 2), round(cy, 2), round(cz, 2)], "fwd_yaw": round(float(fwd_yaw_deg), 2)}

    def destroy(self) -> None:
        import unreal  # type: ignore

        try:
            if self.comp:
                self.comp.set_editor_property("texture_target", None)
        except Exception:
            pass
        try:
            if self.rt:
                unreal.RenderingLibrary.release_render_target2d(self.rt)
        except Exception:
            pass
        try:
            if self.actor:
                self.actor.destroy_actor()
        except Exception:
            pass
        self.rt = None
        self.actor = None
        self.comp = None


MULTIVIEW_SCENARIO_SCHEDULE: list[tuple[str, list[tuple[str, float]]]] = [
    ("S01_", [("idle_settle", 0.25), ("pitch_sweep", 1.15)]),
    ("S02_", [("turn_mid", 0.70), ("turn_end", 2.60)]),
    ("S03_", [("walk_start", 0.55), ("run_steady", 5.15), ("stop_gap", 5.65)]),
    ("S03b_", [("bwd_start", 0.50), ("bwd_steady", 2.20)]),
    ("S03c_", [("walk_fast_turn", 2.05), ("walk_slow_mid", 3.60), ("walk_slow_after", 4.55), ("run_slow_after", 10.05)]),
    ("S03d_", [("sway_walk_small", 1.25), ("sway_walk_large", 3.45), ("sway_run_small", 6.25), ("sway_run_large", 8.55)]),
    ("S04_", [("sprint_fwd", 1.20), ("pivot_180", 2.25), ("stop_end", 4.45)]),
    ("S05b_", [("idle_stand_to_crouch", 0.62), ("idle_crouch_to_stand", 1.72), ("move_stand_to_crouch", 3.12), ("move_crouch_to_stand", 4.22)]),
    ("S05_", [("crouch_walk", 1.10), ("crouch_aim_pitch", 4.15)]),
    ("S06_", [("slope_uphill", 1.25), ("slope_downhill", 2.85)]),
    ("S06b_", [("slope_up_sprint", 1.85), ("slope_turn_180", 2.50), ("slope_dn_sprint", 3.85)]),
    ("S07c_", [("jump_1_air", 0.68), ("jump_3_air", 2.45), ("jump_4_air", 3.32)]),
    ("S07b_", [("ledge_exit", 0.55), ("mid_fall", 0.90), ("landing_recover", 1.45)]),
    ("S07_", [("jump_takeoff", 0.72), ("jump_apex_land", 1.35)]),
    ("S10_SlideCancel", [("slide_pre_cancel", 0.85), ("slide_cancel_stand", 1.15), ("slide_cancel_post_move", 1.85)]),
    ("S10_", [("slide_entry", 0.75), ("slide_loop", 1.50), ("slide_out", 2.15)]),
    ("S10b_", [("slide_entry", 0.82), ("uphill_slide", 1.00), ("downhill_slide", 3.40)]),
    ("S10c_", [("walk_run_slide_denied", 1.15), ("slide_entry", 2.22), ("sprint_slide_loop", 2.55), ("sprint_slide_exit", 4.30)]),
    ("S11_", [("ov_switch_1", 0.85), ("ov_switch_3", 1.65), ("ov_crouch_aim", 3.20)]),
    ("S12_", [("ragdoll_prone_settle", 1.50), ("getup_front", 2.65), ("ragdoll_supine_settle", 6.20), ("getup_back", 7.35)]),
]


S11_ALS_MV_SCHEDULE: list[tuple[str, float]] = [
    ("ov_rifle", 2.12),
    ("ov_pistol1h", 2.50),
    ("ov_pistol2h", 2.88),
    ("ov_bow", 3.26),
    ("ov_torch", 3.64),
    ("ov_binoculars", 4.02),
    ("ov_box", 4.40),
    ("ov_barrel", 4.78),
    ("ov_crouch_aim", 5.80),
]

S11_HYB_MV_SCHEDULE: list[tuple[str, float]] = [
    ("ov_rifle", 0.48),
    ("ov_pistol1h", 0.86),
    ("ov_pistol2h", 1.24),
    ("ov_bow", 1.62),
    ("ov_torch", 2.00),
    ("ov_binoculars", 2.38),
    ("ov_box", 2.76),
    ("ov_barrel", 3.14),
    ("ov_crouch_aim", 4.25),
]

S11_CLOSEUP_OV_TARGET = {
    ("Human_ALS", "ov_rifle"): 5,
    ("Human_ALS", "ov_pistol1h"): 6,
    ("Human_ALS", "ov_pistol2h"): 7,
    ("Human_ALS", "ov_bow"): 8,
    ("Human_ALS", "ov_torch"): 9,
    ("Human_ALS", "ov_binoculars"): 10,
    ("Human_ALS", "ov_box"): 11,
    ("Human_ALS", "ov_barrel"): 12,
    ("Human_ALS-GASP", "ov_rifle"): 1,
    ("Human_ALS-GASP", "ov_pistol1h"): 2,
    ("Human_ALS-GASP", "ov_pistol2h"): 3,
    ("Human_ALS-GASP", "ov_bow"): 4,
    ("Human_ALS-GASP", "ov_torch"): 5,
    ("Human_ALS-GASP", "ov_binoculars"): 6,
    ("Human_ALS-GASP", "ov_box"): 7,
    ("Human_ALS-GASP", "ov_barrel"): 8,
}


def multiview_schedule_for_scenario(sid: str, char_key: str = "") -> list[tuple[str, float]]:
    if sid.startswith(("S08", "S09")):
        return [("trigger", 0.0), ("mid_obstacle", 0.0), ("top_exit", 0.0)]
    if sid.startswith("S11_"):
        if char_key == "Human_ALS":
            return list(S11_ALS_MV_SCHEDULE)
        if char_key == "Human_ALS-GASP":
            return list(S11_HYB_MV_SCHEDULE)
    for pfx, sched in MULTIVIEW_SCENARIO_SCHEDULE:
        if sid.startswith(pfx):
            return list(sched)
    return [("action_mid", 0.80), ("action_end", 2.00)]


def multiview_instants_for_scenario(sid: str, char_key: str = "") -> list[str]:
    return [inst for inst, _ in multiview_schedule_for_scenario(sid, char_key=char_key)]


class MultiViewScenarioTracker:
    """Synchronized 4-view snapshot scheduler across ALL Human scenarios (actions & transitions)."""

    def __init__(self, capturer: MultiViewPieCapturer, char_key: str, scen: dict[str, Any]) -> None:
        self.cap = capturer
        self.char_key = char_key
        self.scen = scen
        self.sid = str(scen["id"])
        self.is_traversal = self.sid.startswith(("S08", "S09"))
        self.is_s08 = self.sid.startswith("S08")
        mv_tracker_sched_extra = [("getup_front_blend", 2.32), ("getup_back_blend", 7.02)] if self.sid.startswith("S12_") else []
        base_sched = multiview_schedule_for_scenario(self.sid, char_key=char_key)
        self.schedule = sorted(base_sched + mv_tracker_sched_extra, key=lambda x: x[1]) if mv_tracker_sched_extra else base_sched
        self.fwd_yaw = float((scen.get("site") or {}).get("yaw", 0.0))
        self.obs = ((scen.get("meta") or {}).get("obstacle") or {})
        self.aabb = self.obs.get("aabb")
        self.axis = str(self.obs.get("axis") or "x")
        self.obs_h = float(self.obs.get("height") or 100.0)
        self.obs_top_z = float(self.obs.get("top_z") or 100.0)
        if self.aabb:
            ai = 0 if self.axis == "x" else 1
            self.obs_mid = 0.5 * (float(self.aabb["min"][ai]) + float(self.aabb["max"][ai]))
            self.far_edge = float(self.aabb["max"][ai])
        else:
            self.obs_mid = 0.0
            self.far_edge = 0.0
        self.z0: float | None = None
        self.t_trigger: float | None = None
        self.t_mid: float | None = None
        self.results: dict[str, Any] = {}

    def _center(self, frame: dict[str, Any]) -> list[float]:
        pel = (frame.get("bones_world") or {}).get("pelvis")
        if pel:
            return [float(pel[0]), float(pel[1]), float(pel[2])]
        cl = frame["capsule"]["loc"]
        return [float(cl[0]), float(cl[1]), float(cl[2]) + 8.0]

    def _closeup_center(self, frame: dict[str, Any]) -> list[float]:
        bw = frame.get("bones_world") or {}
        pts = [bw[bn] for bn in ("hand_l", "hand_r", "spine_03") if bn in bw]
        if pts:
            return [sum(float(p[i]) for p in pts) / len(pts) for i in range(3)]
        c = self._center(frame)
        return [c[0], c[1], c[2] + 25.0]

    def _do_capture(self, instant: str, frame: dict[str, Any], t_rel: float, *, framing: str = "full") -> float:
        t0 = time.monotonic()
        ctr = self._closeup_center(frame) if framing == "closeup" else self._center(frame)
        meta = self.cap.capture_4views(self.char_key, self.sid, instant, ctr, self.fwd_yaw, framing=framing)
        meta["t"] = round(t_rel, 3)
        meta["framing"] = framing
        self.results[instant] = meta
        return time.monotonic() - t0

    def maybe_capture(self, frame: dict[str, Any], t_rel: float) -> float:
        if self.z0 is None:
            self.z0 = float(frame["capsule"]["loc"][2])
        ast = frame.get("anim_state") or {}
        if not self.is_traversal:
            for inst, t_target in self.schedule:
                if inst in self.results:
                    continue
                if inst == "slide_entry":
                    sliding = bool(ast.get("bIsSliding")) or float(frame["capsule"]["cap_hh"]) < 75.0
                    t_min = 2.05 if self.sid.startswith("S10c_") else (0.76 if self.sid.startswith("S10b_") else 0.70)
                    if (t_rel >= t_min and sliding) or t_rel >= t_target:
                        return self._do_capture(inst, frame, t_rel)
                elif inst == "slide_loop":
                    mm_l = str((frame.get("capsule") or {}).get("movement_mode") or "").lower()
                    sliding = bool(ast.get("bIsSliding")) or ("sliding" in mm_l) or float(frame["capsule"]["cap_hh"]) < 65.0
                    if (t_rel >= 1.38 and sliding) or t_rel >= t_target:
                        return self._do_capture(inst, frame, t_rel)
                elif inst == "uphill_slide":
                    mm_l = str((frame.get("capsule") or {}).get("movement_mode") or "").lower()
                    sliding = bool(ast.get("bIsSliding")) or ("sliding" in mm_l) or float(frame["capsule"]["cap_hh"]) < 65.0
                    if (t_rel >= 0.98 and sliding) or t_rel >= 1.10:
                        return self._do_capture(inst, frame, t_rel)
                elif inst == "downhill_slide":
                    mm_l = str((frame.get("capsule") or {}).get("movement_mode") or "").lower()
                    sliding = bool(ast.get("bIsSliding")) or ("sliding" in mm_l) or float(frame["capsule"]["cap_hh"]) < 65.0
                    if (t_rel >= 3.35 and sliding) or t_rel >= 3.50:
                        return self._do_capture(inst, frame, t_rel)
                elif (self.char_key, inst) in S11_CLOSEUP_OV_TARGET:
                    tgt_ov = S11_CLOSEUP_OV_TARGET[(self.char_key, inst)]
                    cur_ov = int(ast.get("overlay_index", 0))
                    if (cur_ov == tgt_ov and t_rel >= t_target - 0.02) or t_rel >= t_target + 0.10:
                        return self._do_capture(inst, frame, t_rel, framing="closeup")
                elif t_rel >= t_target:
                    return self._do_capture(inst, frame, t_rel)
                break
            return 0.0
        is_trav = bool(ast.get("bDoingTraversal")) or bool(ast.get("bIsMantling")) or bool(ast.get("active_montage"))
        if "trigger" not in self.results:
            if t_rel >= 0.12 and (is_trav or t_rel >= 1.35):
                self.t_trigger = t_rel
                return self._do_capture("trigger", frame, t_rel)
            return 0.0
        if "mid_obstacle" not in self.results and self.t_trigger is not None:
            coord = float(frame["capsule"]["loc"][0 if self.axis == "x" else 1])
            cap_z = float(frame["capsule"]["loc"][2])
            if self.is_s08:
                cond = (self.aabb is not None and coord >= self.obs_mid - 15.0) or (t_rel >= self.t_trigger + 0.35)
            else:
                cond = (cap_z >= self.z0 + 0.45 * self.obs_h) or (t_rel >= self.t_trigger + 0.55)
            if cond:
                self.t_mid = t_rel
                return self._do_capture("mid_obstacle", frame, t_rel)
            return 0.0
        if "top_exit" not in self.results and self.t_mid is not None and self.t_trigger is not None:
            coord = float(frame["capsule"]["loc"][0 if self.axis == "x" else 1])
            cap_z = float(frame["capsule"]["loc"][2])
            cap_hh = float(frame["capsule"]["cap_hh"])
            dur = float(self.scen.get("dur") or 3.0)
            if self.is_s08:
                cond = (self.aabb is not None and coord >= self.far_edge + 12.0 and t_rel >= self.t_mid + 0.15) or (not is_trav and t_rel >= self.t_mid + 0.20) or (t_rel >= min(dur - 0.12, self.t_trigger + 0.85))
            else:
                cond = (cap_z >= self.obs_top_z + cap_hh - 12.0) or (t_rel >= min(dur - 0.15, self.t_trigger + 1.45))
            if cond:
                return self._do_capture("top_exit", frame, t_rel)
        return 0.0

    def ensure_complete(self, last_frame: dict[str, Any], t_rel: float) -> dict[str, Any]:
        for inst, _ in self.schedule:
            if inst not in self.results:
                self._do_capture(inst, last_frame, t_rel)
        return dict(self.results)


def _ensure_parity_test_geometry(
    arch: str,
    parity_map: str,
    source_map: str,
    actor_records: list[dict[str, Any]],
    ues: Any,
    les: Any,
) -> None:
    """Inside duplicated /Game/_AnimBuild/Parity/... sandboxes only, ensure identical flat ZoneC_Vault_1m_Barrier
    (all 3 Human archs) and ZoneB_Slope_15deg (ALS, avoiding bumpy Landscape1) without touching source levels."""
    import unreal  # type: ignore

    if parity_map == source_map or not parity_map.startswith("/Game/_AnimBuild/Parity/"):
        return
    world = ues.get_editor_world()
    if not world:
        return
    cube_mesh = unreal.EditorAssetLibrary.load_asset("/Engine/BasicShapes/Cube.Cube")
    if not cube_mesh:
        unreal.log_warning("Parity sandbox: missing /Engine/BasicShapes/Cube.Cube")
        return

    def _hit_floor_z(wx: float, wy: float) -> float | None:
        hit = unreal.SystemLibrary.line_trace_single(
            world,
            unreal.Vector(wx, wy, 120.0),
            unreal.Vector(wx, wy, -200.0),
            unreal.TraceTypeQuery.TRACE_TYPE_QUERY1,
            False,
            [],
            unreal.DrawDebugTrace.NONE,
            True,
        )
        if not hit:
            return None
        return float(hit.to_tuple()[4].z)

    def _ceiling_clear(wx: float, wy: float, floor_z: float) -> bool:
        hit = unreal.SystemLibrary.line_trace_single(
            world,
            unreal.Vector(wx, wy, floor_z + 450.0),
            unreal.Vector(wx, wy, floor_z + 6.0),
            unreal.TraceTypeQuery.TRACE_TYPE_QUERY1,
            False,
            [],
            unreal.DrawDebugTrace.NONE,
            True,
        )
        return hit is None

    def _box_clear(rx0: float, rx1: float, ry0: float, ry1: float, floor_z: float, z_top: float = 380.0) -> bool:
        for r in actor_records:
            cls_l = str(r.get("class", "")).lower()
            lbl_l = str(r.get("label", "")).lower()
            if any(skip in cls_l for skip in ("volume", "light", "fog", "sky", "nav", "camera", "character", "playerstart", "decal", "reflection", "postprocess", "wind", "audio")):
                continue
            if any(skip in lbl_l for skip in ("floor", "ground", "landscape", "sky", "light", "fog", "volume")):
                continue
            o, e = r["origin"], r["extent"]
            if e[0] <= 0.0 and e[1] <= 0.0 and e[2] <= 0.0:
                continue
            ax0, ax1 = o[0] - e[0], o[0] + e[0]
            ay0, ay1 = o[1] - e[1], o[1] + e[1]
            az0, az1 = o[2] - e[2], o[2] + e[2]
            if az1 <= floor_z + 5.0 or az0 >= floor_z + z_top:
                continue
            if ax1 >= rx0 and ax0 <= rx1 and ay1 >= ry0 and ay0 <= ry1:
                return False
        return True

    def _record_actor(act: Any) -> None:
        l = act.get_actor_location()
        r = act.get_actor_rotation()
        o, e = act.get_actor_bounds(True)
        actor_records.append({
            "label": str(act.get_actor_label()),
            "class": str(act.get_class().get_name()),
            "loc": [l.x, l.y, l.z],
            "rot": [r.pitch, r.yaw, r.roll],
            "origin": [o.x, o.y, o.z],
            "extent": [e.x, e.y, e.z],
        })

    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    dirty = False

    if arch in ("GASP", "ALS-GASP") and parity_map.startswith("/Game/_AnimBuild/Parity/"):
        removed_btns: list[str] = []
        for act in list(eas.get_all_level_actors()):
            try:
                lbl_s = str(act.get_actor_label())
                cls_s = str(act.get_class().get_name())
                low = (lbl_s + " " + cls_s).lower()
                if "levelblock" in low or "levelbounds" in low or "worldsettings" in low:
                    continue
                if (
                    "levelbutton" in low
                    or "button_" in low
                    or "npclevel" in low
                    or "switchlevel" in low
                    or "levelselect" in low
                    or "teleport" in low
                    or "portal" in low
                    or "triggerbox" in low
                    or "triggervolume" in low
                ):
                    eas.destroy_actor(act)
                    removed_btns.append(f"{lbl_s}({cls_s})")
                    dirty = True
            except Exception:
                pass
        if removed_btns:
            actor_records[:] = [r for r in actor_records if f"{r.get('label','')}({r.get('class','')})" not in set(removed_btns)]
            unreal.log(f"Parity sandbox ({arch}): removed level-travel/button triggers: {removed_btns}")

    def _destroy_by_label(lbl_target: str) -> None:
        nonlocal dirty
        for act in eas.get_all_level_actors():
            try:
                if str(act.get_actor_label()) == lbl_target:
                    eas.destroy_actor(act)
                    dirty = True
            except Exception:
                pass
        actor_records[:] = [r for r in actor_records if str(r.get("label", "")) != lbl_target]

    # 1. Ensure flat-floor ZoneC_Vault_1m_Barrier (50 x 300 x 100 cm) across ALL 3 parity maps.
    # For GASP (GameAnimationSample), TryTraversalAction strictly requires LevelBlock_Traversable_C (Traversable profile + Ledges).
    existing_vault = next((r for r in actor_records if str(r.get("label", "")) == "ZoneC_Vault_1m_Barrier"), None)
    reuse_vault_xy: tuple[float, float, float] | None = None
    if arch == "GASP" and existing_vault is not None and "LevelBlock_Traversable" not in str(existing_vault.get("class", "")):
        eo, ee = existing_vault["origin"], existing_vault["extent"]
        reuse_vault_xy = (float(eo[0]), float(eo[1]), max(0.0, float(eo[2]) - float(ee[2])))
        _destroy_by_label("ZoneC_Vault_1m_Barrier")
        existing_vault = None

    if existing_vault is None:
        chosen: tuple[float, float, float] | None = reuse_vault_xy
        if chosen is None:
            for cy in (-250.0, -700.0, -1200.0, 250.0, 700.0, -1700.0, -2200.0):
                for cx in (-800.0, -1200.0, 0.0, -500.0, 500.0, 1150.0, 1600.0, -1500.0, -2000.0):
                    pts = [cx - 220.0, cx - 100.0, cx, cx + 100.0, cx + 260.0]
                    fzs = [_hit_floor_z(px, cy) for px in pts]
                    if any(z is None for z in fzs):
                        continue
                    fzc = float(fzs[2])
                    if max(abs(float(z) - fzc) for z in fzs if z is not None) > 3.0 or abs(fzc) > 20.0:
                        continue
                    if not all(_ceiling_clear(px, cy, fzc) for px in pts):
                        continue
                    if _box_clear(cx - 260.0, cx + 320.0, cy - 190.0, cy + 190.0, fzc, 260.0):
                        chosen = (cx, cy, fzc)
                        break
                if chosen is not None:
                    break
        if chosen is not None:
            cx, cy, fzc = chosen
            trav_cls = None
            if arch == "GASP":
                try:
                    trav_cls = unreal.EditorAssetLibrary.load_blueprint_class("/Game/Levels/LevelPrototyping/LevelBlock_Traversable")
                except Exception:
                    trav_cls = None
            if trav_cls is not None:
                # LevelBlock_Traversable_C origin is at its min corner (x_min, y_min, z_min) and scales via ActorScale3D.
                barrier = unreal.EditorLevelLibrary.spawn_actor_from_class(
                    trav_cls,
                    unreal.Vector(cx - 25.0, cy - 150.0, fzc),
                    unreal.Rotator(pitch=0.0, yaw=0.0, roll=0.0),
                )
                if barrier:
                    barrier.set_actor_label("ZoneC_Vault_1m_Barrier")
                    barrier.set_actor_scale3d(unreal.Vector(0.5, 3.0, 1.0))
                    try:
                        barrier.rerun_construction_scripts()
                    except Exception:
                        pass
                    _record_actor(barrier)
                    dirty = True
            else:
                barrier = unreal.EditorLevelLibrary.spawn_actor_from_class(
                    unreal.StaticMeshActor,
                    unreal.Vector(cx, cy, fzc + 50.0),
                    unreal.Rotator(pitch=0.0, yaw=0.0, roll=0.0),
                )
                if barrier:
                    barrier.set_actor_label("ZoneC_Vault_1m_Barrier")
                    barrier.set_actor_scale3d(unreal.Vector(0.5, 3.0, 1.0))
                    smc = barrier.static_mesh_component
                    if smc:
                        smc.set_static_mesh(cube_mesh)
                        smc.set_collision_profile_name("BlockAll")
                    _record_actor(barrier)
                    dirty = True
        else:
            unreal.log_warning(f"Parity sandbox ({arch}): could not find clear 6m x 3.8m flat runway for ZoneC_Vault_1m_Barrier")

    # 2. For ALS and ALS-GASP L_Parity_Test, ensure clean flat 15-deg pitch ZoneB_Slope_15deg ramp (1300 x 400 x 30 cm)
    if arch in ("ALS", "ALS-GASP"):
        existing_slope = next((r for r in actor_records if str(r.get("label", "")) == "ZoneB_Slope_15deg"), None)
        if existing_slope is not None:
            er = existing_slope.get("rot") or [0.0, 0.0, 0.0]
            if abs(float(er[2])) > 1.0 or abs(float(er[0]) - 15.0) > 1.0:
                _destroy_by_label("ZoneB_Slope_15deg")
                existing_slope = None
        if existing_slope is None:
            chosen_s: tuple[float, float, float] | None = None
            for cy in (-680.0, -1100.0, 680.0, 1100.0, -1600.0, 1600.0, -250.0, 250.0):
                for cx in (-100.0, -600.0, 400.0, -1100.0, 900.0, -1600.0):
                    pts = [cx - 720.0, cx - 350.0, cx, cx + 350.0, cx + 650.0]
                    fzs = [_hit_floor_z(px, cy) for px in pts]
                    if any(z is None for z in fzs):
                        continue
                    fzc = float(fzs[2])
                    if max(abs(float(z) - fzc) for z in fzs if z is not None) > 3.0 or abs(fzc) > 20.0:
                        continue
                    if not all(_ceiling_clear(px, cy, fzc) for px in pts):
                        continue
                    if _box_clear(cx - 760.0, cx + 660.0, cy - 230.0, cy + 230.0, fzc, 420.0):
                        chosen_s = (cx, cy, fzc)
                        break
                if chosen_s is not None:
                    break
            if chosen_s is not None:
                cx, cy, fzc = chosen_s
                ramp = unreal.EditorLevelLibrary.spawn_actor_from_class(
                    unreal.StaticMeshActor,
                    unreal.Vector(cx, cy, fzc + 153.74),
                    unreal.Rotator(pitch=15.0, yaw=0.0, roll=0.0),
                )
                if ramp:
                    ramp.set_actor_label("ZoneB_Slope_15deg")
                    ramp.set_actor_scale3d(unreal.Vector(13.0, 4.0, 0.3))
                    smc = ramp.static_mesh_component
                    if smc:
                        smc.set_static_mesh(cube_mesh)
                        smc.set_collision_profile_name("BlockAll")
                    _record_actor(ramp)
                    dirty = True
            else:
                unreal.log_warning("ALS L_Parity_Test: could not find clear 15m x 5m flat runway for ZoneB_Slope_15deg")

    # 3. For GASP and ALS-GASP L_Parity_Test, normalize ZoneC_Mantle_2m (300 x 300 x 200 cm, top_z = 200 cm)
    # matching CleanHub ZoneC_Mantle_2m and ALS_UE58 SimpleObjectBuilder38 (eliminating 250cm LevelBlock_Traversable24 offset).
    if arch in ("GASP", "ALS-GASP"):
        existing_m2 = next((r for r in actor_records if str(r.get("label", "")) == "ZoneC_Mantle_2m"), None)
        if existing_m2 is not None:
            m2o, m2e = existing_m2["origin"], existing_m2["extent"]
            m2_top = float(m2o[2]) + float(m2e[2])
            if abs(m2_top - 200.0) > 5.0 or (arch == "GASP" and "LevelBlock_Traversable" not in str(existing_m2.get("class", ""))):
                _destroy_by_label("ZoneC_Mantle_2m")
                existing_m2 = None
        if existing_m2 is None:
            chosen_m2: tuple[float, float, float] | None = None
            for cy in (-1200.0, -700.0, 1200.0, 700.0, -1700.0, 1700.0, -2200.0, 2200.0, -250.0, 250.0):
                for cx in (-400.0, 200.0, -1000.0, 800.0, -1600.0, 1400.0, 2000.0):
                    pts = [cx - 350.0, cx - 150.0, cx, cx + 150.0, cx + 380.0, cx + 560.0]
                    fzs = [_hit_floor_z(px, cy) for px in pts]
                    if any(z is None for z in fzs):
                        continue
                    fzc = float(fzs[2])
                    if max(abs(float(z) - fzc) for z in fzs if z is not None) > 3.0 or abs(fzc) > 20.0:
                        continue
                    if not all(_ceiling_clear(px, cy, fzc) for px in pts):
                        continue
                    if _box_clear(cx - 380.0, cx + 620.0, cy - 200.0, cy + 200.0, fzc, 340.0):
                        chosen_m2 = (cx, cy, fzc)
                        break
                if chosen_m2 is not None:
                    break
            if chosen_m2 is not None:
                cx, cy, fzc = chosen_m2
                trav_cls = None
                cand_paths = (
                    ["/Game/Levels/LevelPrototyping/LevelBlock_Traversable"]
                    if arch == "GASP"
                    else [
                        "/GASPALS/LevelPrototyping/LevelBlock_Traversable",
                        "/Game/_AnimBuild/Distilled_ALS_GASP/Support/LevelPrototyping/LevelBlock_Traversable",
                    ]
                )
                for tp in cand_paths:
                    try:
                        trav_cls = unreal.EditorAssetLibrary.load_blueprint_class(tp)
                        if trav_cls is not None:
                            break
                    except Exception:
                        trav_cls = None
                if trav_cls is not None:
                    m2_act = unreal.EditorLevelLibrary.spawn_actor_from_class(
                        trav_cls,
                        unreal.Vector(cx - 150.0, cy - 150.0, fzc),
                        unreal.Rotator(pitch=0.0, yaw=0.0, roll=0.0),
                    )
                    if m2_act:
                        m2_act.set_actor_label("ZoneC_Mantle_2m")
                        m2_act.set_actor_scale3d(unreal.Vector(3.0, 3.0, 2.0))
                        try:
                            m2_act.rerun_construction_scripts()
                        except Exception:
                            pass
                        _record_actor(m2_act)
                        dirty = True
                else:
                    m2_act = unreal.EditorLevelLibrary.spawn_actor_from_class(
                        unreal.StaticMeshActor,
                        unreal.Vector(cx, cy, fzc + 100.0),
                        unreal.Rotator(pitch=0.0, yaw=0.0, roll=0.0),
                    )
                    if m2_act:
                        m2_act.set_actor_label("ZoneC_Mantle_2m")
                        m2_act.set_actor_scale3d(unreal.Vector(3.0, 3.0, 2.0))
                        smc = m2_act.static_mesh_component
                        if smc:
                            smc.set_static_mesh(cube_mesh)
                            smc.set_collision_profile_name("BlockAll")
                        _record_actor(m2_act)
                        dirty = True
            else:
                unreal.log_warning(f"Parity sandbox ({arch}): could not find clear runway for 200cm ZoneC_Mantle_2m")

    if dirty:
        les.save_current_level()


def _run_editor_collection() -> None:
    import unreal  # type: ignore

    p = PARAMS  # type: ignore[name-defined]
    out_json = p["out_json"]
    done_flag = p["done_flag"]
    os.makedirs(os.path.dirname(out_json), exist_ok=True)
    if os.path.exists(done_flag):
        os.remove(done_flag)

    species = p.get("species", "Human")
    arch = p.get("arch", "GASP")
    class_path = p["class_path"]
    source_map = p["source_map"]
    parity_map = p.get("parity_map") or source_map
    input_profile = p["input_profile"]
    log_path = p.get("log_path", "")
    is_round_a = ("round_a" in out_json.lower()) or (p.get("round_tag") == "round_a")
    scen_overrides = p.get("scenario_overrides")
    if scen_overrides is None and is_round_a:
        scen_overrides = (scen_lib.HUMAN_TARGETS.get(f"{species}_{arch}", {}).get("round_a") or {}).get("scenario_overrides")
    scen_overrides = scen_overrides or {}

    def _resolve_scen_cfg(sid: str) -> tuple[str, str]:
        for pfx, ov in scen_overrides.items():
            if sid.startswith(pfx):
                return str(ov.get("class_path") or class_path), str(ov.get("input_profile") or input_profile)
        return class_path, input_profile

    ea = unreal.EditorAssetLibrary
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
    it = unreal.AnimBuildInputTestLibrary

    # Duplicate reference map cleanly into /Game/_AnimBuild/Parity/... if requested (AGENTS.md §1.3)
    if parity_map != source_map and parity_map.startswith("/Game/_AnimBuild/"):
        if not ea.does_asset_exist(parity_map):
            ea.make_directory(parity_map.rsplit("/", 1)[0])
            if not ea.duplicate_asset(source_map, parity_map):
                raise RuntimeError(f"Failed duplicating {source_map} -> {parity_map}")
    cur_world = ues.get_editor_world()
    need_load = not cur_world or (parity_map.rsplit("/", 1)[-1] not in cur_world.get_path_name())
    del cur_world
    if need_load:
        gc.collect()
        les.load_level(parity_map)

    actor_records = []
    for a in unreal.EditorLevelLibrary.get_all_level_actors():
        l = a.get_actor_location()
        r = a.get_actor_rotation()
        o, e = a.get_actor_bounds(True)
        actor_records.append({
            "label": str(a.get_actor_label()),
            "class": str(a.get_class().get_name()),
            "loc": [l.x, l.y, l.z],
            "rot": [r.pitch, r.yaw, r.roll],
            "origin": [o.x, o.y, o.z],
            "extent": [e.x, e.y, e.z],
        })

    _ensure_parity_test_geometry(arch, parity_map, source_map, actor_records, ues, les)

    cap_hh_est = 88.0 if species == "Human" else (44.0 if species == "Dog" else 42.0)
    sites = scen_lib.discover_sites_from_records(actor_records, cap_hh=cap_hh_est)
    scenarios = scen_lib.build_s01_to_s11_scenarios(species, arch, sites, cap_hh=cap_hh_est)
    only_sids = set(p.get("only_scenarios") or [])
    if only_sids:
        scenarios = [s for s in scenarios if s["id"] in only_sids]
    bones = scen_lib.HUMAN_BONES if species == "Human" else (scen_lib.DOG_BONES if species == "Dog" else scen_lib.FISH_BONES)

    log_offset = os.path.getsize(log_path) if log_path and os.path.isfile(log_path) else 0

    iset = None
    prev_mouse_smoothing = None
    try:
        iset = unreal.get_default_object(unreal.InputSettings)
        if iset is not None:
            prev_mouse_smoothing = bool(iset.get_editor_property("enable_mouse_smoothing"))
            if prev_mouse_smoothing:
                iset.set_editor_property("enable_mouse_smoothing", False)
    except Exception:
        iset = None
        prev_mouse_smoothing = None

    def restore_input_settings() -> None:
        if iset is not None and prev_mouse_smoothing is not None:
            try:
                iset.set_editor_property("enable_mouse_smoothing", prev_mouse_smoothing)
            except Exception:
                pass

    multiview_mode = str(p.get("multiview_mode") or ("two_pass" if (species == "Human" and p.get("enable_multiview", True)) else "none"))
    if p.get("multiview_only"):
        multiview_mode = "replay_only"

    state: dict[str, Any] = {
        "phase": "start_pie",
        "pass_phase": "telemetry" if multiview_mode != "replay_only" else "multiview",
        "scen_idx": 0,
        "mv_queue": [i for i, s_item in enumerate(scenarios) if species == "Human" and s_item["id"].startswith(("S08", "S09"))] if multiview_mode == "replay_only" else [],
        "mv_q_idx": 0,
        "ev_idx": 0,
        "t_wait": 0.0,
        "t_start": 0.0,
        "t_prev": 0.0,
        "t_last": -1.0,
        "frames": [],
        "active_sweeps": [],
        "held_keys": set(),
        "held_toggles": set(),
        "collected": [],
        "cur_input_profile": input_profile,
        "warmed_classes": set(),
        "editor_mv_sc": None,
        "editor_mv_scs": [],
        "mv_cap": None,
        "mv_tracker": None,
        "cb": None,
    }

    def release_all(pc: Any, prof_cur: str | None = None) -> None:
        prof_use = prof_cur or state.get("cur_input_profile") or input_profile
        for kn in list(state["held_keys"]):
            try:
                it.simulate_key(pc, kn, "Released", 0.0)
            except Exception:
                pass
        state["held_keys"].clear()
        for intent in list(state["held_toggles"]):
            for kind, arg in scen_lib.resolve_event_for_profile("intent", (intent, "Released"), prof_use, state["held_toggles"]):
                if kind == "key":
                    try:
                        it.simulate_key(pc, arg[0], arg[1], 0.0)
                    except Exception:
                        pass
        state["held_toggles"].clear()

    def ensure_pawn(pie: Any, pc: Any, site: dict[str, Any], sid: str = "") -> Any:
        # Always respawn a fresh pawn per scenario/pass via GameModeBase::RestartPlayerAtTransform
        # so Pass-1 S11 OverlayState (Bow/Torch) and Animation/OffsetRootBone/Gait timers never bleed into Pass-2.
        cls_cur, prof_cur = _resolve_scen_cfg(sid)
        state["cur_input_profile"] = prof_cur
        want_short = cls_cur.rsplit(".", 1)[-1]
        cur = pc.get_controlled_pawn()
        cls = unreal.load_class(None, cls_cur)
        if not cls:
            raise RuntimeError(f"Cannot load character class {cls_cur}")
        loc = unreal.Vector(*site["loc"])
        rot = unreal.Rotator(pitch=0.0, yaw=float(site["yaw"]), roll=0.0)
        gm = unreal.GameplayStatics.get_game_mode(pie)
        if gm:
            if cur:
                try:
                    pc.un_possess()
                    cur.destroy_actor()
                    cur = None
                except Exception:
                    pass
            try:
                gm.set_editor_property("default_pawn_class", cls)
            except Exception:
                pass
            gm.restart_player_at_transform(pc, unreal.Transform(location=loc, rotation=rot))
            cur = pc.get_controlled_pawn()
        if not cur or cur.get_class().get_name() != want_short:
            raise RuntimeError(f"RestartPlayerAtTransform left pawn={cur.get_class().get_name() if cur else None}, expected {want_short}")
        cur.set_actor_location_and_rotation(loc, rot, False, True)
        cmc = None
        try:
            cmc = cur.get_editor_property("character_movement")
            if cmc:
                cmc.stop_movement_immediately()
                cmc.set_movement_mode(unreal.MovementMode.MOVE_SWIMMING if species == "Fish" else unreal.MovementMode.MOVE_WALKING)
        except Exception:
            cmc = None
        if not cmc and hasattr(unreal, "CharacterMoverComponent"):
            try:
                mv = cur.get_component_by_class(unreal.CharacterMoverComponent)
                if mv:
                    mv.un_crouch()
                    mv.queue_next_movement_mode(unreal.Name("Swimming" if species == "Fish" else "Walking"))
            except Exception:
                pass
        try:
            cur.un_crouch(False)
        except Exception:
            pass
        try:
            cur.stop_anim_montage(None)
        except Exception:
            pass
        for prop_n, prop_v in (
            ("OverlayIndex", 0), ("OverlayPose", 0), ("OverlayState", 0),
            ("bWantsToCrouch", False), ("WantsToCrouch", False),
            ("bWantsToSprint", False), ("WantsToSprint", False),
            ("bWantsToWalk", False), ("WantsToWalk", False),
        ):
            try:
                cur.set_editor_property(prop_n, prop_v)
            except Exception:
                pass
        for fn_reset in ("SetOverlayState", "ApplyOverlayPose"):
            try:
                if fn_reset == "SetOverlayState":
                    cur.call_method(fn_reset, (0,))
                else:
                    cur.call_method(fn_reset, ())
            except Exception:
                pass
        configure_pie_input_no_capture(pc, float(site["yaw"]))
        return cur

    def tick_cb(_dt: float) -> None:
        now = time.monotonic()
        try:
            def _spawn_editor_mv_captures() -> None:
                if species != "Human" or multiview_mode == "none":
                    return
                eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
                pts: list[tuple[float, float, float]] = [(0.0, 0.0, 200.0)]
                for s_item in scenarios:
                    sl = (s_item.get("site") or {}).get("loc") or [0.0, 0.0, 90.0]
                    cand = (float(sl[0]), float(sl[1]), float(sl[2]) + 150.0)
                    if all(((cand[0] - px) ** 2 + (cand[1] - py) ** 2) > 400.0 ** 2 for px, py, _ in pts):
                        pts.append(cand)
                for px, py, pz in pts:
                    try:
                        sc_ed = eas.spawn_actor_from_class(unreal.SceneCapture2D, unreal.Vector(px, py, pz), unreal.Rotator(), False)
                        if sc_ed:
                            try:
                                sc_ed.set_editor_property("is_spatially_loaded", False)
                            except Exception:
                                pass
                            state["editor_mv_scs"].append(sc_ed)
                            state["editor_mv_sc"] = sc_ed
                    except Exception:
                        unreal.log_warning(f"editor_mv_sc spawn failed: {traceback.format_exc()}")

            def _destroy_editor_mv_captures() -> None:
                eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
                for sc_ed in list(state.get("editor_mv_scs") or []):
                    if _uobj_alive(sc_ed):
                        try:
                            eas.destroy_actor(sc_ed)
                        except Exception:
                            pass
                state["editor_mv_scs"] = []
                state["editor_mv_sc"] = None

            if state["phase"] == "start_pie":
                try:
                    eps = unreal.get_default_object(unreal.find_object(None, "/Script/UnrealEd.EditorPerformanceSettings"))
                    if eps:
                        eps.set_editor_property("throttle_cpu_when_not_foreground", False)
                except Exception:
                    pass
                _spawn_editor_mv_captures()
                les.editor_request_begin_play()
                state["t_wait"] = now + 2.0
                state["phase"] = "wait_pie"
                return
            if state["phase"] == "mv_wait_end_pie":
                pies_chk = unreal.EditorLevelLibrary.get_pie_worlds(False)
                if pies_chk or now < state["t_wait"]:
                    return
                _destroy_editor_mv_captures()
                _spawn_editor_mv_captures()
                state["mv_cap"] = None
                state["mv_init_tried"] = False
                les.editor_request_begin_play()
                state["t_wait"] = now + 2.0
                state["phase"] = "wait_pie"
                return
            if state["phase"] == "wait_pie":
                if now < state["t_wait"]:
                    return
                pies = unreal.EditorLevelLibrary.get_pie_worlds(False)
                if not pies:
                    state["t_wait"] = now + 0.3
                    return
                for cmd in (
                    "sg.ShadowQuality 0",
                    "sg.GlobalIlluminationQuality 0",
                    "sg.ReflectionQuality 0",
                    "sg.PostProcessQuality 0",
                    "r.ScreenPercentage 50",
                    "r.VSync 0",
                    "Slate.bAllowThrottling 0",
                    "t.MaxFPS 120",
                ):
                    try:
                        unreal.SystemLibrary.execute_console_command(pies[0], cmd)
                    except Exception:
                        pass
                gc.enable()
                gc.collect()
                state["phase"] = "setup"
                return
            if state["phase"] == "done":
                return

            pies = unreal.EditorLevelLibrary.get_pie_worlds(False)
            if not pies:
                return
            pie = pies[0]
            pc = unreal.GameplayStatics.get_player_controller(pie, 0)
            if not pc:
                return
            if species == "Human" and multiview_mode != "none" and state.get("mv_cap") is None and state.get("mv_init_tried") is not True:
                state["mv_init_tried"] = True
                round_tag = str(p.get("round_tag") or ("round_a" if "round_a" in out_json.lower() else "round_b"))
                mv_dir = str(p.get("multiview_dir") or DEFAULT_MULTIVIEW_DIR)
                try:
                    state["mv_cap"] = MultiViewPieCapturer(pie, mv_dir, round_tag=round_tag)
                except Exception:
                    unreal.log_warning(f"MultiViewPieCapturer init failed: {traceback.format_exc()}")
                    state["mv_cap"] = None

            def _finalize_collection() -> None:
                gc.enable()
                restore_input_settings()
                release_all(pc)
                log_slice = ""
                if log_path and os.path.isfile(log_path):
                    with open(log_path, "r", encoding="utf-8", errors="replace") as lf:
                        lf.seek(log_offset)
                        log_slice = lf.read()
                payload = {
                    "species": species,
                    "arch": arch,
                    "class_path": class_path,
                    "map": parity_map,
                    "input_profile": input_profile,
                    "sites": sites,
                    "log_audit": scan_log_errors(log_slice),
                    "scenarios": state["collected"],
                }
                with open(out_json, "w", encoding="utf-8") as f:
                    json.dump(payload, f, indent=2, ensure_ascii=False)
                if state.get("mv_cap") is not None:
                    state["mv_cap"].destroy()
                    state["mv_cap"] = None
                try:
                    les.editor_request_end_play()
                except Exception:
                    pass
                _destroy_editor_mv_captures()
                if state["cb"] is not None:
                    unreal.unregister_slate_post_tick_callback(state["cb"])
                    state["cb"] = None
                state["phase"] = "done"
                with open(done_flag, "w", encoding="utf-8") as f:
                    f.write("OK")

            if state["pass_phase"] == "telemetry":
                if state["scen_idx"] >= len(scenarios):
                    mv_q = [i for i, _ in enumerate(scenarios) if species == "Human"]
                    if multiview_mode == "two_pass" and mv_q:
                        gc.enable()
                        release_all(pc)
                        state["pass_phase"] = "multiview"
                        state["mv_queue"] = mv_q
                        state["mv_q_idx"] = 0
                        mv_alive = False
                        if state.get("mv_cap") is not None:
                            try:
                                state["mv_cap"]._ensure_actor()
                                mv_alive = _uobj_alive(state["mv_cap"].actor)
                            except Exception:
                                mv_alive = False
                        if mv_alive:
                            state["phase"] = "setup"
                        else:
                            if state.get("mv_cap") is not None:
                                state["mv_cap"].destroy()
                                state["mv_cap"] = None
                            try:
                                les.editor_request_end_play()
                            except Exception:
                                pass
                            state["t_wait"] = now + 1.2
                            state["phase"] = "mv_wait_end_pie"
                        return
                    _finalize_collection()
                    return
                cur_orig_idx = state["scen_idx"]
            else:
                if state["mv_q_idx"] >= len(state["mv_queue"]):
                    _finalize_collection()
                    return
                cur_orig_idx = state["mv_queue"][state["mv_q_idx"]]

            sc = scenarios[cur_orig_idx]
            if state["phase"] == "setup":
                gc.enable()
                release_all(pc)
                ensure_pawn(pie, pc, sc["site"], sc["id"])
                cls_cur, _ = _resolve_scen_cfg(sc["id"])
                if state["pass_phase"] == "telemetry" and cls_cur not in state["warmed_classes"]:
                    state["t_wait"] = now + 0.20
                    state["phase"] = "class_prewarm_start"
                    return
                if sc["id"].startswith("S12_") and not state.get("s12_prewarmed"):
                    state["t_wait"] = now + 0.15
                    state["phase"] = "s12_prewarm_start"
                    return
                state["t_wait"] = now + 0.35
                state["phase"] = "settle"
                return
            if state["phase"] == "class_prewarm_start":
                if now < state["t_wait"]:
                    return
                prof_use = state.get("cur_input_profile") or input_profile
                for intent_ev in (("sprint", "Pressed"), ("move_f", "Pressed"), ("slide", "Pressed"), ("crouch", "Pressed"), ("overlay_menu", "Pressed")):
                    for r_kind, r_arg in scen_lib.resolve_event_for_profile("intent", intent_ev, prof_use, state["held_toggles"]):
                        if r_kind == "key":
                            try:
                                it.simulate_key(pc, r_arg[0], r_arg[1], 1.0 if r_arg[1] == "Pressed" else 0.0)
                                if r_arg[1] == "Pressed":
                                    state["held_keys"].add(r_arg[0])
                                else:
                                    state["held_keys"].discard(r_arg[0])
                            except Exception:
                                pass
                try:
                    emit_mouse_delta(it, pc, 0.0, 2.0)
                    emit_mouse_delta(it, pc, 0.0, -2.0)
                except Exception:
                    pass
                if (scen_lib.INPUT_ADAPTERS.get(prof_use) or {}).get("next_overlay"):
                    state["class_prewarm_ov"] = 0
                    state["t_wait"] = now + 0.05
                    state["phase"] = "class_prewarm_overlays"
                    return
                state["t_wait"] = now + 0.22
                state["phase"] = "class_prewarm_end"
                return
            if state["phase"] == "class_prewarm_overlays":
                if now < state["t_wait"]:
                    return
                prof_use = state.get("cur_input_profile") or input_profile
                ov_step_i = int(state.get("class_prewarm_ov", 0))
                if ov_step_i < 12:
                    for intent_ev in (("next_overlay", "Pressed"), ("next_overlay", "Released")):
                        for r_kind, r_arg in scen_lib.resolve_event_for_profile("intent", intent_ev, prof_use, state["held_toggles"]):
                            if r_kind == "key":
                                try:
                                    it.simulate_key(pc, r_arg[0], r_arg[1], 1.0 if r_arg[1] == "Pressed" else 0.0)
                                except Exception:
                                    pass
                    state["class_prewarm_ov"] = ov_step_i + 1
                    state["t_wait"] = now + 0.03
                    return
                state["t_wait"] = now + 0.12
                state["phase"] = "class_prewarm_end"
                return
            if state["phase"] == "class_prewarm_end":
                if now < state["t_wait"]:
                    return
                release_all(pc)
                state["t_wait"] = now + 0.25
                state["phase"] = "class_prewarm_reset"
                return
            if state["phase"] == "class_prewarm_reset":
                if now < state["t_wait"]:
                    return
                cls_cur, _ = _resolve_scen_cfg(sc["id"])
                state["warmed_classes"].add(cls_cur)
                ensure_pawn(pie, pc, sc["site"], sc["id"])
                if sc["id"].startswith("S12_") and not state.get("s12_prewarmed"):
                    state["t_wait"] = now + 0.15
                    state["phase"] = "s12_prewarm_start"
                    return
                state["t_wait"] = now + 0.35
                state["phase"] = "settle"
                return
            if state["phase"] == "s12_prewarm_start":
                if now < state["t_wait"]:
                    return
                rg_key = ((scen_lib.INPUT_ADAPTERS.get(state.get("cur_input_profile") or input_profile) or {}).get("ragdoll") or {}).get("key") or "R"
                try:
                    it.simulate_key(pc, rg_key, "Pressed", 1.0)
                    it.simulate_key(pc, rg_key, "Released", 0.0)
                except Exception:
                    pass
                state["t_wait"] = now + 0.45
                state["phase"] = "s12_prewarm_end"
                return
            if state["phase"] == "s12_prewarm_end":
                if now < state["t_wait"]:
                    return
                rg_key = ((scen_lib.INPUT_ADAPTERS.get(state.get("cur_input_profile") or input_profile) or {}).get("ragdoll") or {}).get("key") or "R"
                try:
                    it.simulate_key(pc, rg_key, "Pressed", 1.0)
                    it.simulate_key(pc, rg_key, "Released", 0.0)
                except Exception:
                    pass
                state["s12_prewarmed"] = True
                state["t_wait"] = now + 0.30
                state["phase"] = "s12_prewarm_reset"
                return
            if state["phase"] == "s12_prewarm_reset":
                if now < state["t_wait"]:
                    return
                ensure_pawn(pie, pc, sc["site"], sc["id"])
                state["t_wait"] = now + 0.35
                state["phase"] = "settle"
                return
            if state["phase"] == "settle":
                if now < state["t_wait"]:
                    return
                state["t_wait"] = now + 0.20
                state["phase"] = "warmup"
                return
            if state["phase"] == "warmup":
                if now < state["t_wait"]:
                    return
                configure_pie_input_no_capture(pc, float(sc["site"]["yaw"]))
                gc.disable()
                state["t_start"] = now
                state["t_prev"] = 0.0
                state["t_last"] = -1.0
                state["ev_idx"] = 0
                state["active_sweeps"] = []
                state["frames"] = []
                state["mv_tracker"] = (
                    MultiViewScenarioTracker(state["mv_cap"], f"{species}_{arch}", sc)
                    if (state["pass_phase"] == "multiview" and state.get("mv_cap") is not None and species == "Human")
                    else None
                )
                state["phase"] = "run"
                return
            if state["phase"] == "run":
                t_rel = now - state["t_start"]
                t_prev = state["t_prev"]
                state["t_prev"] = t_rel
                pawn = pc.get_controlled_pawn()
                if not pawn:
                    return
                dx_sum, dy_sum = 0.0, 0.0
                while state["ev_idx"] < len(sc["events"]) and t_rel >= sc["events"][state["ev_idx"]][0]:
                    _, kind, arg = sc["events"][state["ev_idx"]]
                    if kind == "mouse_sweep":
                        state["active_sweeps"].append(dict(arg))
                    else:
                        prof_cur = state.get("cur_input_profile") or input_profile
                        for r_kind, r_arg in scen_lib.resolve_event_for_profile(kind, arg, prof_cur, state["held_toggles"]):
                            if r_kind == "key":
                                kn, ev = r_arg
                                it.simulate_key(pc, kn, ev, 1.0 if ev == "Pressed" else 0.0)
                                if ev == "Pressed":
                                    state["held_keys"].add(kn)
                                else:
                                    state["held_keys"].discard(kn)
                            elif r_kind == "mouse_delta":
                                dx_sum += float(r_arg[0])
                                dy_sum += float(r_arg[1])
                    state["ev_idx"] += 1
                prof_cur = state.get("cur_input_profile") or input_profile
                sdx, sdy = integrate_mouse_sweeps(state["active_sweeps"], t_prev, t_rel, prof_cur)
                dx_sum += sdx
                dy_sum += sdy
                if abs(dx_sum) > 1e-6 or abs(dy_sum) > 1e-6:
                    emit_mouse_delta(it, pc, dx_sum, dy_sum)

                if t_rel - state["t_last"] >= scen_lib.SAMPLE_DT or not state["frames"]:
                    obs_aabb = (sc.get("meta") or {}).get("obstacle", {}).get("aabb")
                    f_cur = sample_all_frame(pawn, pc, t_rel, bones, obstacle_aabb=obs_aabb)
                    state["frames"].append(f_cur)
                    state["t_last"] = t_rel
                    if state.get("mv_tracker") is not None:
                        dt_cap = state["mv_tracker"].maybe_capture(f_cur, t_rel)
                        if dt_cap > 0.0:
                            state["t_start"] += dt_cap
                            now = time.monotonic()
                            t_rel = now - state["t_start"]
                            state["t_prev"] = t_rel
                            state["t_last"] = t_rel

                if t_rel >= sc["dur"]:
                    gc.enable()
                    release_all(pc)
                    if state["pass_phase"] == "telemetry":
                        state["collected"].append({"scenario": sc, "frames": state["frames"]})
                        state["scen_idx"] += 1
                    else:
                        if state.get("mv_tracker") is not None and state["frames"]:
                            mv_res = state["mv_tracker"].ensure_complete(state["frames"][-1], t_rel)
                            if mv_res:
                                if cur_orig_idx < len(state["collected"]):
                                    state["collected"][cur_orig_idx]["multiview_captures"] = mv_res
                                else:
                                    state["collected"].append({"scenario": sc, "frames": state["frames"], "multiview_captures": mv_res})
                            state["mv_tracker"] = None
                        state["mv_q_idx"] += 1
                    state["phase"] = "setup"
        except Exception:
            gc.enable()
            if state.get("mv_cap") is not None:
                state["mv_cap"].destroy()
                state["mv_cap"] = None
            for sc_ed in list(state.get("editor_mv_scs") or []):
                if _uobj_alive(sc_ed):
                    try:
                        unreal.get_editor_subsystem(unreal.EditorActorSubsystem).destroy_actor(sc_ed)
                    except Exception:
                        pass
            state["editor_mv_scs"] = []
            state["editor_mv_sc"] = None
            restore_input_settings()
            with open(out_json + ".err.txt", "w", encoding="utf-8") as ef:
                ef.write(traceback.format_exc())
            if state["cb"] is not None:
                unreal.unregister_slate_post_tick_callback(state["cb"])
                state["cb"] = None
            state["phase"] = "done"
            with open(done_flag, "w", encoding="utf-8") as f:
                f.write("ERROR")

    state["cb"] = unreal.register_slate_post_tick_callback(tick_cb)
    print(json.dumps({"ok": True, "started": True, "scenarios": [s["id"] for s in scenarios], "done_flag": done_flag}))


def _cli_main() -> int:
    ap = argparse.ArgumentParser(description="All-frame paired A/B parity comparator")
    ap.add_argument("--round-a", required=True, type=Path, help="Round A original telemetry JSON")
    ap.add_argument("--round-b", required=True, type=Path, help="Round B distilled telemetry JSON")
    ap.add_argument("--char", required=True, help="Character key e.g. Human_GASP")
    ap.add_argument("--out", required=True, type=Path, help="Output parity report JSON")
    args = ap.parse_args()
    ra = json.loads(args.round_a.read_text(encoding="utf-8"))
    rb = json.loads(args.round_b.read_text(encoding="utf-8"))
    alt_slide = None
    if args.char in ("Human_ALS-GASP", "Human_ALS"):
        cand_gasp = args.round_a.parent / "round_a_Human_GASP.json"
        if cand_gasp.is_file():
            alt_slide = json.loads(cand_gasp.read_text(encoding="utf-8"))
    rep = compare_human_ab(ra, rb, args.char, alt_slide_round_a=alt_slide)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(rep, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"status": rep["status"], "pass": rep["pass_count"], "fail": rep["fail_count"]}, indent=2))
    return 0 if rep["status"] == "PASS" else 1


if "PARAMS" in globals():
    if globals()["PARAMS"].get("mode") == "collect":
        _run_editor_collection()
elif __name__ == "__main__":
    raise SystemExit(_cli_main())
