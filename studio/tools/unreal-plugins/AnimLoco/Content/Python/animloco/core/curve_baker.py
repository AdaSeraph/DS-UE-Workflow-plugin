"""T6 kinematic curve & sync-marker auto-baker (zero bone-name assumptions).

Computes ALS core curves from arbitrary animation bone tracks (even raw external
biped, quadruped, or aquatic sequences with zero pre-baked ALS curves) using the
L0 geometric rig profile's semantic slots (``@propulsion.limb[*].tip``,
``@propulsion.root``, ``@propulsion.body``, ``@propulsion.wave[*]``):

- Limb-plant contact inversion from combined **contact height proximity** and
  **contact velocity minima** (world-space speed when root moves; root-relative
  vertical + turn-pivot horizontal speed when in-place), with spike smoothing
  and soft ramps on turn-in-place clips.
- Torso displacement speed inversion for automatic ``Weight_Gait`` estimation
  (Froude / body-height normalized when ``gait`` is omitted).
- Root yaw angular velocity inversion for centered per-30fps-frame
  ``RotationAmount`` (matching ALS ``Calculate_RotationAmount``).
- Emitted curves: ``Feet_Position``, ``Weight_Gait``, ``BasePose_N``,
  ``BasePose_CLF``, ``Enable_Transition``, ``RotationAmount``, ``FootLock_L`` /
  ``FootLock_R`` (or ``FootLock_<Side>_<Idx>`` for quadrupeds),
  ``Enable_FootIK_L`` / ``Enable_FootIK_R`` (or per-limb), ``Layering_*``,
  ``Enable_HandIK_L`` / ``Enable_HandIK_R``, and optional extension curves
  (e.g. ``Slide_CapsuleHalfHeight``, ``Slide_GroundFriction``).
- Sync markers: ``Left`` / ``Right`` (or ``Limb_<idx>``) at limb-plant transitions.
"""

from __future__ import annotations

import math
from typing import Any, Mapping


_GRAVITY_CM_S2 = 980.0


def _q_yaw_deg(q: list[float]) -> float:
    x, y, z, w = q[0], q[1], q[2], q[3]
    siny = 2.0 * (w * z + x * y)
    cosy = 1.0 - 2.0 * (y * y + z * z)
    return math.degrees(math.atan2(siny, cosy))


def _angle_delta(a: float, b: float) -> float:
    return (b - a + 540.0) % 360.0 - 180.0


def _dist3(a: list[float], b: list[float]) -> float:
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)


def _dist2(a: list[float], b: list[float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _gait_weight(gait: str | None, inferred_speed_cm_s: float = 0.0, prof: Mapping[str, Any] | None = None) -> float:
    if gait:
        g = gait.lower()
        if g in ("sprint", "gallop", "burst"):
            return 3.0
        if g in ("run", "trot", "canter", "jog", "cruise"):
            return 2.0
        if g in ("walk", "idle", "stop", "hover"):
            return 1.0
    # Pure kinematic inference from torso/contact-implied displacement speed
    if inferred_speed_cm_s <= 1.0:
        return 1.0
    morphology = str((prof or {}).get("morphology") or "biped")
    height = max(float((prof or {}).get("height") or 180.0), 10.0)
    leg_len = max(float((prof or {}).get("pelvis_height") or (0.5 * height)), 10.0)
    if morphology == "aquatic_limbless":
        rel = inferred_speed_cm_s / height
        return 1.0 if rel < 1.2 else (2.0 if rel < 2.8 else 3.0)
    froude = (inferred_speed_cm_s ** 2) / (_GRAVITY_CM_S2 * leg_len)
    if morphology == "quadruped":
        return 1.0 if froude < 0.35 else (2.0 if froude < 1.2 else 3.0)
    return 1.0 if froude < 0.5 else (2.0 if froude < 2.5 else 3.0)


def _smooth_binary(vals: list[float]) -> list[float]:
    if len(vals) < 3:
        return list(vals)
    out = list(vals)
    for i in range(1, len(vals) - 1):
        if out[i - 1] == out[i + 1] != out[i]:
            out[i] = out[i - 1]
    return out


def _ramp_smooth(vals: list[float], dt_avg: float, half_window_sec: float = 0.125) -> list[float]:
    k = max(1, int(round(half_window_sec / max(dt_avg, 1e-4))))
    n = len(vals)
    return [round(sum(vals[max(0, i - k):min(n, i + k + 1)]) / len(vals[max(0, i - k):min(n, i + k + 1)]), 3) for i in range(n)]


def bake_curves_from_tracks(
    anim: dict[str, Any],
    prof: dict[str, Any],
    *,
    stance: str = "stand",
    gait: str | None = None,
    is_overlay: bool = False,
    is_turn_in_place: bool = False,
    enable_transition: float = 0.0,
    enable_foot_ik: bool = True,
    hand_ik_l: float = 0.0,
    hand_ik_r: float = 0.0,
    layering_overrides: Mapping[str, float] | None = None,
    extra_curves: Mapping[str, list[float] | float] | None = None,
) -> dict[str, Any]:
    """Compute ALS float curves and sync markers from sampled component-space tracks."""
    times: list[float] = [float(t) for t in (anim.get("times") or [])]
    tracks: dict[str, list[list[float]]] = anim.get("tracks") or {}
    n = len(times)
    if n < 2:
        raise ValueError("animation requires at least 2 time samples to bake kinematic curves")

    duration = max(times[-1] - times[0], 1e-4)
    dt_avg = duration / max(n - 1, 1)
    dts = [max(times[min(i + 1, n - 1)] - times[max(i, 0)], 1e-4) for i in range(n - 1)] + [dt_avg]

    height = max(float(prof.get("height") or 180.0), 10.0)
    root_bone = prof.get("root")
    body_bone = prof.get("pelvis") or prof.get("body") or root_bone
    root_tr = tracks.get(root_bone) or []
    body_tr = tracks.get(body_bone) or root_tr

    # --- 1. Root displacement & yaw angular velocity inversion (ALS RotationAmount)
    rotation_amount: list[float] = [0.0] * n
    rotation_per_frame_30fps: list[float] = [0.0] * n
    root_travel = 0.0
    if len(root_tr) == n:
        root_travel = sum(_dist3(root_tr[i + 1][:3], root_tr[i][:3]) for i in range(n - 1))
    torso_travel = 0.0
    if len(body_tr) == n:
        torso_travel = sum(_dist2(body_tr[i + 1][:2], body_tr[i][:2]) for i in range(n - 1))
    root_is_moving = root_travel > 0.05 * height

    yaw_source = root_tr if (len(root_tr) == n and len(root_tr[0]) >= 7) else body_tr
    if len(yaw_source) == n and len(yaw_source[0]) >= 7:
        for i in range(1, n):
            dyaw = _angle_delta(_q_yaw_deg(yaw_source[i - 1][3:7]), _q_yaw_deg(yaw_source[i][3:7]))
            dt = max(times[i] - times[i - 1], 1e-4)
            # Keep RotationAmount in deg/s for continuity with existing Stage 0 contract;
            # also emit RotationAmount_PerFrame30 for exact ALS TurnInPlace curve scaling.
            rotation_amount[i] = round(dyaw / dt, 4)
            rotation_per_frame_30fps[i] = round(dyaw * (1.0 / 30.0) / dt, 4)
        rotation_amount[0] = rotation_amount[1]
        rotation_per_frame_30fps[0] = rotation_per_frame_30fps[1]

    total_yaw_deg = 0.0
    if len(yaw_source) == n and len(yaw_source[0]) >= 7:
        total_yaw_deg = sum(
            _angle_delta(_q_yaw_deg(yaw_source[i - 1][3:7]), _q_yaw_deg(yaw_source[i][3:7]))
            for i in range(1, n)
        )
    auto_turn = is_turn_in_place or (not root_is_moving and abs(total_yaw_deg) >= 35.0)

    # --- 2. Propulsion limb contact inversion (height proximity + contact speed minima)
    morphology = str(prof.get("morphology") or "biped")
    limbs = ((prof.get("domains") or {}).get("propulsion") or {}).get("limbs") or []
    curves: dict[str, list[float]] = {}
    sync_markers: list[dict[str, Any]] = []
    slide_speeds: list[float] = []
    limb_locks: list[tuple[str, list[float]]] = []
    feet_pos = [0.0] * n

    for idx, limb in enumerate(limbs):
        tip = limb.get("tip")
        side = str(limb.get("side") or f"L{idx}")
        ltr = tracks.get(tip) or []
        lock = [0.0] * n
        if len(ltr) == n:
            zs = [float(p[2]) for p in ltr]
            zmin, zmax = min(zs), max(zs)
            zrng = zmax - zmin
            has_vertical_step = zrng > 0.5
            # Compute world speed and vertical speed per sample
            v_world = [
                _dist3(ltr[min(i + 1, n - 1)][:3], ltr[min(i, n - 2)][:3]) / dts[min(i, n - 2)]
                for i in range(n)
            ]
            v_horiz = [
                _dist2(ltr[min(i + 1, n - 1)][:2], ltr[min(i, n - 2)][:2]) / dts[min(i, n - 2)]
                for i in range(n)
            ]
            vz = [
                abs(ltr[min(i + 1, n - 1)][2] - ltr[min(i, n - 2)][2]) / dts[min(i, n - 2)]
                for i in range(n)
            ]
            v_sorted = sorted(v_world)
            v_min_thresh = max(18.0, v_sorted[max(0, len(v_sorted) // 4)] * 1.45)

            raw_lock: list[float] = []
            for i in range(n):
                low = (zs[i] - zmin) <= (0.30 * zrng + 1.0) if has_vertical_step else True
                if root_is_moving:
                    # Root-motion clip: planted limb has minimal world-space velocity
                    planted = low and (v_world[i] <= v_min_thresh)
                elif auto_turn:
                    # Turn-in-place clip: planted limb stays low AND horizontally still
                    planted = low and (vz[i] <= 18.0) and (v_horiz[i] <= 18.0)
                else:
                    # In-place locomotion cycle: planted limb rides lowest band with low vz
                    planted = low and (vz[i] <= 22.0 or not has_vertical_step)
                raw_lock.append(1.0 if planted else 0.0)

            smoothed = _smooth_binary(raw_lock)
            lock = _ramp_smooth(smoothed, dt_avg, 0.125) if auto_turn else smoothed

            # Measure implied torso displacement speed from planted-limb slide relative to root
            if len(root_tr) == n:
                for i in range(n - 1):
                    if smoothed[i] > 0.5 and smoothed[i + 1] > 0.5:
                        rel0 = [ltr[i][k] - root_tr[i][k] for k in range(3)]
                        rel1 = [ltr[i + 1][k] - root_tr[i + 1][k] for k in range(3)]
                        slide_speeds.append(_dist2(rel0, rel1) / dts[i])

            # Emit Left/Right (or Limb_N) sync markers on rising plant edges
            for i in range(1, n):
                if smoothed[i] > 0.5 and smoothed[i - 1] <= 0.5:
                    mname = "Left" if side == "L" else ("Right" if side == "R" else f"Limb_{idx}")
                    sync_markers.append({"name": mname, "time": round(times[i], 4), "bone": tip})

        key = f"FootLock_{side}" if side in ("L", "R") and len(limbs) == 2 else f"FootLock_{side}_{idx}"
        ik_key = f"Enable_FootIK_{side}" if side in ("L", "R") and len(limbs) == 2 else f"Enable_FootIK_{side}_{idx}"
        curves[key] = lock
        curves[ik_key] = [1.0 if (enable_foot_ik and morphology != "aquatic_limbless") else 0.0] * n
        limb_locks.append((side, lock))

    # --- 3. Feet_Position progression (-1..+1 for ground locomotion, sin wave for aquatic)
    if len(limb_locks) >= 2:
        l_lock = next((lk for sd, lk in limb_locks if sd == "L"), limb_locks[0][1])
        r_lock = next((lk for sd, lk in limb_locks if sd == "R"), limb_locks[1][1])
        for i in range(n):
            # +1 when right planted & left swinging, -1 when left planted & right swinging, 0 double support
            feet_pos[i] = round(float(r_lock[i] - l_lock[i]), 4)
        # Preserve non-zero contract if all frames double-support (idle)
        if all(abs(v) < 1e-4 for v in feet_pos):
            feet_pos = [1.0 if l_lock[i] > 0.5 else -1.0 for i in range(n)]
    elif n > 1:
        # Aquatic limbless: phase oscillates cleanly across the swim wave cycle
        for i in range(n):
            feet_pos[i] = round(math.sin(2.0 * math.pi * (times[i] - times[0]) / duration), 4)

    # --- 4. Torso displacement speed & Weight_Gait
    v_root_avg = root_travel / duration if root_travel > 0.0 else 0.0
    v_torso_avg = torso_travel / duration if torso_travel > 0.0 else 0.0
    v_slide_med = sorted(slide_speeds)[len(slide_speeds) // 2] if slide_speeds else 0.0
    inferred_speed = v_root_avg if root_is_moving else max(v_slide_med, v_torso_avg)
    gw = _gait_weight(gait, inferred_speed_cm_s=inferred_speed, prof=prof)

    is_crouch = stance.lower() in ("crouch", "clf", "crf")
    curves["Feet_Position"] = feet_pos
    curves["Weight_Gait"] = [gw] * n
    curves["BasePose_N"] = [0.0 if is_crouch else 1.0] * n
    curves["BasePose_CLF"] = [1.0 if is_crouch else 0.0] * n
    curves["Enable_Transition"] = [float(enable_transition)] * n
    curves["RotationAmount"] = rotation_amount
    curves["RotationAmount_PerFrame30"] = rotation_per_frame_30fps

    # --- 5. Layering & HandIK contract curves (strict leg/pelvis isolation when overlay)
    default_layer = {
        "Layering_Legs": 0.0,
        "Layering_Pelvis": 0.0,
        "Layering_Spine": 1.0 if is_overlay else 0.0,
        "Layering_Head": 1.0 if is_overlay else 0.0,
        "Layering_Arm_L": 1.0 if is_overlay else 0.0,
        "Layering_Arm_R": 1.0 if is_overlay else 0.0,
        "Layering_Hand_L": 1.0 if is_overlay else 0.0,
        "Layering_Hand_R": 1.0 if is_overlay else 0.0,
        "Enable_HandIK_L": float(hand_ik_l),
        "Enable_HandIK_R": float(hand_ik_r),
    }
    if layering_overrides:
        for k, v in layering_overrides.items():
            default_layer[str(k)] = float(v)
    for k, v in default_layer.items():
        curves[k] = [float(v)] * n

    # --- 6. Optional extension curves (e.g. Slide capsule height ratio & ground friction)
    if extra_curves:
        for k, v in extra_curves.items():
            if isinstance(v, (int, float)):
                curves[str(k)] = [float(v)] * n
            else:
                seq = [float(x) for x in v]
                if len(seq) == n:
                    curves[str(k)] = seq
                elif len(seq) >= 2:
                    # Resample linearly onto times[]
                    res = []
                    for i in range(n):
                        u = (times[i] - times[0]) / duration * (len(seq) - 1)
                        j = max(0, min(len(seq) - 2, int(u)))
                        f = u - j
                        res.append(round(seq[j] * (1.0 - f) + seq[j + 1] * f, 4))
                    curves[str(k)] = res

    sync_markers.sort(key=lambda m: (m["time"], m["name"]))
    return {
        "times": times,
        "curves": curves,
        "sync_markers": sync_markers,
        "curve_count": len(curves),
        "marker_count": len(sync_markers),
        "morphology": morphology,
        "inferred_speed_cm_s": round(inferred_speed, 2),
        "inferred_weight_gait": gw,
        "total_yaw_deg": round(total_yaw_deg, 2),
        "auto_turn_in_place": bool(auto_turn),
    }


def bake_slide_extension_curves(
    times: list[float],
    *,
    standing_half_height_cm: float = 88.0,
    slide_half_height_ratio: float = 0.55,
    normal_friction: float = 8.0,
    slide_friction: float = 0.35,
    blend_in_ratio: float = 0.12,
    blend_out_ratio: float = 0.20,
) -> dict[str, list[float]]:
    """Generate smooth Slide capsule-height, friction, and transition curves."""
    n = len(times)
    if n < 2:
        raise ValueError("Slide curve baking requires at least 2 time samples")
    t0, dur = times[0], max(times[-1] - times[0], 1e-4)
    slide_hh = standing_half_height_cm * slide_half_height_ratio
    capsule_hh: list[float] = []
    friction: list[float] = []
    transition: list[float] = []
    for t in times:
        u = max(0.0, min(1.0, (t - t0) / dur))
        if u < blend_in_ratio:
            a = u / max(blend_in_ratio, 1e-4)
            alpha = a * a * (3.0 - 2.0 * a)
            tr = 1.0 - alpha
        elif u > 1.0 - blend_out_ratio:
            a = (1.0 - u) / max(blend_out_ratio, 1e-4)
            alpha = a * a * (3.0 - 2.0 * a)
            tr = 1.0 - alpha
        else:
            alpha = 1.0
            tr = 0.0
        capsule_hh.append(round(standing_half_height_cm + (slide_hh - standing_half_height_cm) * alpha, 3))
        friction.append(round(normal_friction + (slide_friction - normal_friction) * alpha, 4))
        transition.append(round(tr, 4))
    return {
        "Slide_CapsuleHalfHeight": capsule_hh,
        "Slide_GroundFriction": friction,
        "Enable_Transition": transition,
    }
