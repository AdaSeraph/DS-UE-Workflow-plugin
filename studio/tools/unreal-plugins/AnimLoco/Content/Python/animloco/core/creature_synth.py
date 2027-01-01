"""Procedural synthetic creature rigs & animations with non-standard bone names.

Used to prove AnimLoco's T1-T7 pipeline makes zero bone-name assumptions across:
- Quadruped dog (``SK_CleanDog``: ``Node_Root``, ``Body_Core``, ``ChainA_01..04`` .. ``ChainD_01..04``)
- Aquatic limbless fish (``SK_CleanFish``: ``Node_Root``, ``Hull_Core``, ``Spine_Wave_01..03``, ``Fin_Tail_01..04``)

The spec builders run completely offline with zero Unreal dependency so unit tests
verify geometry profiling, morphology classification, domain partitioning, kinematic
clip labeling, and curve baking without starting an editor. Inside UE 5.8,
``materialize_creature_pack_in_editor`` writes real USkeleton/UAnimSequence assets
under ``/Game/_AnimBuild/SyntheticCreatures/<Species>/``.
"""

from __future__ import annotations

import math
from typing import Any


def _q_yaw(deg: float) -> list[float]:
    h = math.radians(deg) * 0.5
    return [0.0, 0.0, round(math.sin(h), 6), round(math.cos(h), 6)]


def _q_id() -> list[float]:
    return [0.0, 0.0, 0.0, 1.0]


def _make_clip(
    *,
    pkg_root: str,
    skel_path: str,
    name: str,
    length: float,
    hz: int,
    root_motion: bool,
    sampler,
    bone_names: list[str],
    curves: list[str] | None = None,
) -> dict[str, Any]:
    n = max(2, int(round(length * hz)) + 1)
    times = [round(length * i / (n - 1), 4) for i in range(n)]
    tracks: dict[str, list[list[float]]] = {b: [] for b in bone_names}
    for t in times:
        pose = sampler(t, length)
        for b in bone_names:
            pos, rot = pose[b]
            tracks[b].append([round(pos[0], 3), round(pos[1], 3), round(pos[2], 3), rot[0], rot[1], rot[2], rot[3]])
    return {
        "path": f"{pkg_root}/{name}.{name}",
        "name": name,
        "skeleton": skel_path,
        "length": round(length, 4),
        "frames": n,
        "root_motion": root_motion,
        "additive": "AAT_NONE",
        "curves": list(curves or []),
        "notifies": [],
        "times": times,
        "tracks": tracks,
    }


def build_dog_pack_spec(package_root: str = "/Game/_AnimBuild/SyntheticCreatures/Dog", hz: int = 30) -> dict[str, Any]:
    """Build a quadruped dog skeleton + 11 animation clip specs with non-standard bone names."""
    skel_path = f"{package_root}/SK_CleanDog.SK_CleanDog"
    bones = [
        {"name": "Node_Root", "parent": None, "pos": [0.0, 0.0, 0.0]},
        {"name": "Body_Core", "parent": "Node_Root", "pos": [-30.0, 0.0, 52.0]},
        {"name": "Spine_Seg_01", "parent": "Body_Core", "pos": [-5.0, 0.0, 54.0]},
        {"name": "Spine_Seg_02", "parent": "Spine_Seg_01", "pos": [20.0, 0.0, 56.0]},
        {"name": "Neck_Seg_01", "parent": "Spine_Seg_02", "pos": [36.0, 0.0, 68.0]},
        {"name": "Head_Orb", "parent": "Neck_Seg_01", "pos": [48.0, 0.0, 78.0]},
        {"name": "Snout_Tip", "parent": "Head_Orb", "pos": [62.0, 0.0, 74.0]},
        # Front-Left (ChainA) & Front-Right (ChainB) attached to anterior spine
        {"name": "ChainA_01", "parent": "Spine_Seg_02", "pos": [22.0, -12.0, 50.0]},
        {"name": "ChainA_02", "parent": "ChainA_01", "pos": [22.0, -12.0, 28.0]},
        {"name": "ChainA_03", "parent": "ChainA_02", "pos": [22.0, -12.0, 5.0]},
        {"name": "ChainA_04", "parent": "ChainA_03", "pos": [27.0, -12.0, 0.0]},
        {"name": "ChainB_01", "parent": "Spine_Seg_02", "pos": [22.0, 12.0, 50.0]},
        {"name": "ChainB_02", "parent": "ChainB_01", "pos": [22.0, 12.0, 28.0]},
        {"name": "ChainB_03", "parent": "ChainB_02", "pos": [22.0, 12.0, 5.0]},
        {"name": "ChainB_04", "parent": "ChainB_03", "pos": [27.0, 12.0, 0.0]},
        # Hind-Left (ChainC) & Hind-Right (ChainD) attached to pelvis/Body_Core
        {"name": "ChainC_01", "parent": "Body_Core", "pos": [-32.0, -12.0, 48.0]},
        {"name": "ChainC_02", "parent": "ChainC_01", "pos": [-32.0, -12.0, 28.0]},
        {"name": "ChainC_03", "parent": "ChainC_02", "pos": [-32.0, -12.0, 5.0]},
        {"name": "ChainC_04", "parent": "ChainC_03", "pos": [-27.0, -12.0, 0.0]},
        {"name": "ChainD_01", "parent": "Body_Core", "pos": [-32.0, 12.0, 48.0]},
        {"name": "ChainD_02", "parent": "ChainD_01", "pos": [-32.0, 12.0, 28.0]},
        {"name": "ChainD_03", "parent": "ChainD_02", "pos": [-32.0, 12.0, 5.0]},
        {"name": "ChainD_04", "parent": "ChainD_03", "pos": [-27.0, 12.0, 0.0]},
        # Tail
        {"name": "Tail_Seg_01", "parent": "Body_Core", "pos": [-44.0, 0.0, 55.0]},
        {"name": "Tail_Seg_02", "parent": "Tail_Seg_01", "pos": [-58.0, 0.0, 60.0]},
        {"name": "Tail_Seg_03", "parent": "Tail_Seg_02", "pos": [-70.0, 0.0, 64.0]},
    ]
    ref_pos = {b["name"]: list(b["pos"]) for b in bones}
    bone_names = [b["name"] for b in bones]

    def base_pose(rx: float = 0.0, ry: float = 0.0, rz: float = 0.0, yaw: float = 0.0):
        q = _q_yaw(yaw)
        out = {}
        for b in bone_names:
            ox, oy, oz = ref_pos[b]
            out[b] = ([rx + ox, ry + oy, rz + oz], q)
        return out

    def make_gait(speed: float, stride: float, phases: dict[str, float]):
        def _s(t: float, T: float):
            rx = speed * t
            p = base_pose(rx=rx)
            w = 2.0 * math.pi / T
            for tip_key, ankle_key, ph in (
                ("ChainA_04", "ChainA_03", phases["A"]),
                ("ChainB_04", "ChainB_03", phases["B"]),
                ("ChainC_04", "ChainC_03", phases["C"]),
                ("ChainD_04", "ChainD_03", phases["D"]),
            ):
                sx = stride * math.sin(w * t + ph)
                lift = max(0.0, 8.0 * math.cos(w * t + ph))
                bx, by, bz = ref_pos[tip_key]
                p[tip_key] = ([rx + bx + sx, by, bz + lift], _q_id())
                ax, ay, az = ref_pos[ankle_key]
                p[ankle_key] = ([rx + ax + sx * 0.8, ay, az + lift], _q_id())
            return p
        return _s

    def _ramp(t: float, t0: float, t1: float) -> float:
        return min(1.0, max(0.0, (t - t0) / max(t1 - t0, 1e-4)))

    clips = [
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_Idle", length=1.5, hz=hz, root_motion=False,
                   sampler=lambda t, T: base_pose(rz=0.5 * math.sin(2.0 * math.pi * t / T)), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_Walk", length=1.0, hz=hz, root_motion=True,
                   sampler=make_gait(120.0, 16.0, {"A": 0.0, "B": math.pi, "C": math.pi * 0.5, "D": math.pi * 1.5}), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_Trot", length=0.75, hz=hz, root_motion=True,
                   sampler=make_gait(260.0, 22.0, {"A": 0.0, "B": math.pi, "C": math.pi, "D": 0.0}), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_Gallop", length=0.55, hz=hz, root_motion=True,
                   sampler=make_gait(460.0, 30.0, {"A": 0.0, "B": 0.3, "C": math.pi, "D": math.pi + 0.3}), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_Start", length=1.2, hz=hz, root_motion=True,
                   sampler=lambda t, T: base_pose(rx=220.0 * (t ** 2) / (2.0 * T)), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_Stop", length=1.2, hz=hz, root_motion=True,
                   sampler=lambda t, T: base_pose(rx=220.0 * (t - (t ** 2) / (2.0 * T))), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_Turn_L90", length=0.9, hz=hz, root_motion=True,
                   sampler=lambda t, T: base_pose(yaw=-90.0 * _ramp(t, 0.1, T - 0.1)), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_Turn_R90", length=0.9, hz=hz, root_motion=True,
                   sampler=lambda t, T: base_pose(yaw=90.0 * _ramp(t, 0.1, T - 0.1)), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_BarkAttack", length=0.8, hz=hz, root_motion=False,
                   sampler=lambda t, T: (lambda p: (p.__setitem__("Snout_Tip", ([ref_pos["Snout_Tip"][0] + 22.0 * math.sin(math.pi * _ramp(t, 0.2, 0.5)), 0.0, ref_pos["Snout_Tip"][2] + 10.0 * math.sin(math.pi * _ramp(t, 0.2, 0.5))], _q_id())), p)[1])(base_pose()), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_AlertOverlay", length=0.6, hz=hz, root_motion=False,
                   sampler=lambda t, T: base_pose(), bone_names=bone_names,
                   curves=["Layering_Legs", "Layering_Pelvis", "Layering_Spine", "Layering_Head"]),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_AimSweep", length=1.0, hz=hz, root_motion=False,
                   sampler=lambda t, T: (lambda p: (p.__setitem__("Head_Orb", ([ref_pos["Head_Orb"][0], 18.0 * math.sin(2.0 * math.pi * t / T), ref_pos["Head_Orb"][2] + 8.0 * math.cos(2.0 * math.pi * t / T)], _q_id())), p)[1])(base_pose()), bone_names=bone_names),
    ]
    return {
        "species": "dog",
        "expected_morphology": "quadruped",
        "skeleton": {"path": skel_path, "has_parents": True, "bones": bones},
        "package_root": package_root,
        "clips": clips,
    }


def build_fish_pack_spec(package_root: str = "/Game/_AnimBuild/SyntheticCreatures/Fish", hz: int = 30) -> dict[str, Any]:
    """Build an aquatic limbless fish skeleton + 11 3D-swimming animation clip specs with non-standard bone names."""
    skel_path = f"{package_root}/SK_CleanFish.SK_CleanFish"
    bones = [
        {"name": "Node_Root", "parent": None, "pos": [0.0, 0.0, 0.0]},
        {"name": "Hull_Core", "parent": "Node_Root", "pos": [0.0, 0.0, 50.0]},
        # Anterior head
        {"name": "Head_Orb", "parent": "Hull_Core", "pos": [22.0, 0.0, 51.0]},
        {"name": "Snout_Tip", "parent": "Head_Orb", "pos": [38.0, 0.0, 50.0]},
        # Paired pectoral fins near the front half
        {"name": "Fin_Pec_A", "parent": "Hull_Core", "pos": [8.0, -14.0, 48.0]},
        {"name": "Fin_Pec_A_Tip", "parent": "Fin_Pec_A", "pos": [2.0, -28.0, 46.0]},
        {"name": "Fin_Pec_B", "parent": "Hull_Core", "pos": [8.0, 14.0, 48.0]},
        {"name": "Fin_Pec_B_Tip", "parent": "Fin_Pec_B", "pos": [2.0, 28.0, 46.0]},
        # Undulating spine -> caudal tail propulsion chain (posterior, longer)
        {"name": "Spine_Wave_01", "parent": "Hull_Core", "pos": [-18.0, 0.0, 50.0]},
        {"name": "Spine_Wave_02", "parent": "Spine_Wave_01", "pos": [-36.0, 0.0, 50.0]},
        {"name": "Spine_Wave_03", "parent": "Spine_Wave_02", "pos": [-54.0, 0.0, 50.0]},
        {"name": "Fin_Tail_01", "parent": "Spine_Wave_03", "pos": [-70.0, 0.0, 50.0]},
        {"name": "Fin_Tail_02", "parent": "Fin_Tail_01", "pos": [-86.0, 0.0, 50.0]},
        {"name": "Fin_Tail_03", "parent": "Fin_Tail_02", "pos": [-100.0, 0.0, 50.0]},
        {"name": "Fin_Tail_04", "parent": "Fin_Tail_03", "pos": [-112.0, 0.0, 50.0]},
    ]
    ref_pos = {b["name"]: list(b["pos"]) for b in bones}
    bone_names = [b["name"] for b in bones]
    wave_bones = ["Spine_Wave_01", "Spine_Wave_02", "Spine_Wave_03", "Fin_Tail_01", "Fin_Tail_02", "Fin_Tail_03", "Fin_Tail_04"]

    def base_pose(rx: float = 0.0, ry: float = 0.0, rz: float = 0.0, yaw: float = 0.0):
        q = _q_yaw(yaw)
        return {b: ([rx + ref_pos[b][0], ry + ref_pos[b][1], rz + ref_pos[b][2]], q) for b in bone_names}

    def swim_sampler(speed: float, freq: float, amp: float, vz: float = 0.0):
        def _s(t: float, T: float):
            rx = speed * t
            rz = vz * t
            p = base_pose(rx=rx, rz=rz)
            for idx, wb in enumerate(wave_bones):
                phase = 2.0 * math.pi * freq * t - idx * 0.55
                lat = amp * ((idx + 1) / len(wave_bones)) * math.sin(phase)
                ox, oy, oz = ref_pos[wb]
                p[wb] = ([rx + ox, oy + lat, rz + oz], _q_id())
            return p
        return _s

    def _ramp(t: float, t0: float, t1: float) -> float:
        return min(1.0, max(0.0, (t - t0) / max(t1 - t0, 1e-4)))

    clips = [
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Fish_IdleHover", length=1.6, hz=hz, root_motion=False,
                   sampler=swim_sampler(0.0, 0.8, 1.5), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Fish_SlowSwim", length=1.2, hz=hz, root_motion=True,
                   sampler=swim_sampler(110.0, 1.5, 10.0), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Fish_FastSwim", length=0.8, hz=hz, root_motion=True,
                   sampler=swim_sampler(320.0, 2.8, 18.0), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Fish_Start", length=1.0, hz=hz, root_motion=True,
                   sampler=lambda t, T: base_pose(rx=240.0 * (t ** 2) / (2.0 * T)), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Fish_Stop", length=1.0, hz=hz, root_motion=True,
                   sampler=lambda t, T: base_pose(rx=240.0 * (t - (t ** 2) / (2.0 * T))), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Fish_Turn_L90", length=0.9, hz=hz, root_motion=True,
                   sampler=lambda t, T: base_pose(yaw=-90.0 * _ramp(t, 0.1, T - 0.1)), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Fish_Turn_R90", length=0.9, hz=hz, root_motion=True,
                   sampler=lambda t, T: base_pose(yaw=90.0 * _ramp(t, 0.1, T - 0.1)), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Fish_AscendDescend", length=1.2, hz=hz, root_motion=True,
                   sampler=swim_sampler(120.0, 1.8, 10.0, vz=85.0), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Fish_BiteAttack", length=0.7, hz=hz, root_motion=False,
                   sampler=lambda t, T: (lambda p: (p.__setitem__("Snout_Tip", ([ref_pos["Snout_Tip"][0] + 18.0 * math.sin(math.pi * _ramp(t, 0.15, 0.45)), 0.0, ref_pos["Snout_Tip"][2]], _q_id())), p)[1])(base_pose()), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Fish_CruiseOverlay", length=0.8, hz=hz, root_motion=False,
                   sampler=lambda t, T: base_pose(), bone_names=bone_names,
                   curves=["Layering_Legs", "Layering_Pelvis", "Layering_Spine", "Layering_Head"]),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Fish_3DAimSweep", length=1.0, hz=hz, root_motion=False,
                   sampler=lambda t, T: (lambda p: (p.__setitem__("Head_Orb", ([ref_pos["Head_Orb"][0], 14.0 * math.sin(2.0 * math.pi * t / T), ref_pos["Head_Orb"][2] + 12.0 * math.cos(2.0 * math.pi * t / T)], _q_id())), p)[1])(base_pose()), bone_names=bone_names),
    ]
    return {
        "species": "fish",
        "expected_morphology": "aquatic_limbless",
        "skeleton": {"path": skel_path, "has_parents": True, "bones": bones},
        "package_root": package_root,
        "clips": clips,
    }


def _q_rot_y(deg: float) -> list[float]:
    h = math.radians(deg) * 0.5
    return [0.0, round(math.sin(h), 6), 0.0, round(math.cos(h), 6)]


def _q_rot_x(deg: float) -> list[float]:
    h = math.radians(deg) * 0.5
    return [round(math.sin(h), 6), 0.0, 0.0, round(math.cos(h), 6)]


def _q_mul(a: list[float], b: list[float]) -> list[float]:
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return [
        round(aw * bx + ax * bw + ay * bz - az * by, 6),
        round(aw * by - ax * bz + ay * bw + az * bx, 6),
        round(aw * bz + ax * by - ay * bx + az * bw, 6),
        round(aw * bw - ax * bx - ay * by - az * bz, 6),
    ]


def _q_rot_point(q: list[float], p: list[float]) -> list[float]:
    x, y, z, w = q
    u = [x, y, z]
    uv = [u[1] * p[2] - u[2] * p[1], u[2] * p[0] - u[0] * p[2], u[0] * p[1] - u[1] * p[0]]
    uuv = [u[1] * uv[2] - u[2] * uv[1], u[2] * uv[0] - u[0] * uv[2], u[0] * uv[1] - u[1] * uv[0]]
    return [p[i] + 2.0 * (w * uv[i] + uuv[i]) for i in range(3)]


def build_stage4_dog_pack_spec(package_root: str = "/Game/RawInputs/Dog", hz: int = 30) -> dict[str, Any]:
    """Build Stage 4 clean-room quadruped dog (SK_CleanDog) with requested non-standard bone names,
    stylized multi-part mesh descriptors, and expanded pure zero-curve AnimSequence clip specs."""
    skel_path = f"{package_root}/SK_CleanDog.SK_CleanDog"
    bones = [
        {"name": "RootNode", "parent": None, "pos": [0.0, 0.0, 0.0]},
        {"name": "PelvisCore", "parent": "RootNode", "pos": [-22.0, 0.0, 50.0]},
        {"name": "ChestCore", "parent": "PelvisCore", "pos": [20.0, 0.0, 52.0]},
        {"name": "NeckChain_1", "parent": "ChestCore", "pos": [34.0, 0.0, 62.0]},
        {"name": "NeckChain_2", "parent": "NeckChain_1", "pos": [44.0, 0.0, 72.0]},
        {"name": "SkullNode", "parent": "NeckChain_2", "pos": [55.0, 0.0, 79.0]},
        {"name": "JawNode", "parent": "SkullNode", "pos": [70.0, 0.0, 73.0]},
        # Front-Left & Front-Right limbs (LimbFL_1..3 / LimbFR_1..3)
        {"name": "LimbFL_1", "parent": "ChestCore", "pos": [24.0, -13.0, 46.0]},
        {"name": "LimbFL_2", "parent": "LimbFL_1", "pos": [24.0, -13.0, 22.0]},
        {"name": "LimbFL_3", "parent": "LimbFL_2", "pos": [29.0, -13.0, 0.0]},
        {"name": "LimbFR_1", "parent": "ChestCore", "pos": [24.0, 13.0, 46.0]},
        {"name": "LimbFR_2", "parent": "LimbFR_1", "pos": [24.0, 13.0, 22.0]},
        {"name": "LimbFR_3", "parent": "LimbFR_2", "pos": [29.0, 13.0, 0.0]},
        # Back-Left & Back-Right limbs (LimbBL_1..3 / LimbBR_1..3)
        {"name": "LimbBL_1", "parent": "PelvisCore", "pos": [-25.0, -13.0, 47.0]},
        {"name": "LimbBL_2", "parent": "LimbBL_1", "pos": [-25.0, -13.0, 23.0]},
        {"name": "LimbBL_3", "parent": "LimbBL_2", "pos": [-20.0, -13.0, 0.0]},
        {"name": "LimbBR_1", "parent": "PelvisCore", "pos": [-25.0, 13.0, 47.0]},
        {"name": "LimbBR_2", "parent": "LimbBR_1", "pos": [-25.0, 13.0, 23.0]},
        {"name": "LimbBR_3", "parent": "LimbBR_2", "pos": [-20.0, 13.0, 0.0]},
        # Tail chain
        {"name": "TailChain_1", "parent": "PelvisCore", "pos": [-38.0, 0.0, 56.0]},
        {"name": "TailChain_2", "parent": "TailChain_1", "pos": [-52.0, 0.0, 64.0]},
        {"name": "TailChain_3", "parent": "TailChain_2", "pos": [-65.0, 0.0, 71.0]},
    ]
    mesh_parts = [
        {"bone": "PelvisCore", "to_bone": "ChestCore", "thickness_y": 14.5, "thickness_z": 13.5, "accent": False},
        {"bone": "ChestCore", "center": [24.0, 0.0, 53.0], "half_extent": [12.0, 15.5, 14.0], "accent": True},
        {"bone": "NeckChain_1", "to_bone": "NeckChain_2", "thickness_y": 8.0, "thickness_z": 8.0, "accent": False},
        {"bone": "NeckChain_2", "to_bone": "SkullNode", "thickness_y": 7.5, "thickness_z": 7.5, "accent": False},
        {"bone": "SkullNode", "center": [57.0, 0.0, 81.0], "half_extent": [11.5, 9.5, 8.5], "accent": False},
        {"bone": "SkullNode", "center": [51.0, -7.5, 92.0], "half_extent": [2.8, 2.2, 6.0], "accent": True},
        {"bone": "SkullNode", "center": [51.0, 7.5, 92.0], "half_extent": [2.8, 2.2, 6.0], "accent": True},
        {"bone": "JawNode", "center": [70.0, 0.0, 75.5], "half_extent": [8.5, 5.2, 3.8], "accent": True},
        {"bone": "LimbFL_1", "to_bone": "LimbFL_2", "thickness_y": 4.2, "thickness_z": 4.2, "accent": False},
        {"bone": "LimbFL_2", "to_bone": "LimbFL_3", "thickness_y": 3.4, "thickness_z": 3.4, "accent": True},
        {"bone": "LimbFR_1", "to_bone": "LimbFR_2", "thickness_y": 4.2, "thickness_z": 4.2, "accent": False},
        {"bone": "LimbFR_2", "to_bone": "LimbFR_3", "thickness_y": 3.4, "thickness_z": 3.4, "accent": True},
        {"bone": "LimbBL_1", "to_bone": "LimbBL_2", "thickness_y": 4.8, "thickness_z": 4.8, "accent": False},
        {"bone": "LimbBL_2", "to_bone": "LimbBL_3", "thickness_y": 3.5, "thickness_z": 3.5, "accent": True},
        {"bone": "LimbBR_1", "to_bone": "LimbBR_2", "thickness_y": 4.8, "thickness_z": 4.8, "accent": False},
        {"bone": "LimbBR_2", "to_bone": "LimbBR_3", "thickness_y": 3.5, "thickness_z": 3.5, "accent": True},
        {"bone": "TailChain_1", "to_bone": "TailChain_2", "thickness_y": 2.8, "thickness_z": 2.8, "accent": True},
        {"bone": "TailChain_2", "to_bone": "TailChain_3", "thickness_y": 2.2, "thickness_z": 2.2, "accent": True},
    ]
    ref_pos = {b["name"]: list(b["pos"]) for b in bones}
    bone_names = [b["name"] for b in bones]

    def _ramp(t: float, t0: float, t1: float) -> float:
        return min(1.0, max(0.0, (t - t0) / max(t1 - t0, 1e-4)))

    def _smooth(u: float) -> float:
        u = min(1.0, max(0.0, u))
        return u * u * (3.0 - 2.0 * u)

    def base_pose(rx: float = 0.0, ry: float = 0.0, rz: float = 0.0, yaw: float = 0.0, pitch: float = 0.0):
        q = _q_mul(_q_yaw(yaw), _q_rot_y(pitch))
        out = {}
        for b in bone_names:
            if b == "RootNode":
                out[b] = ([rx, ry, rz], _q_yaw(yaw))
                continue
            rel = _q_rot_point(q, ref_pos[b])
            out[b] = ([rx + rel[0], ry + rel[1], rz + rel[2]], q)
        return out

    DIR_VEC = {"F": (1.0, 0.0), "B": (-1.0, 0.0), "L": (0.0, -1.0), "R": (0.0, 1.0)}

    def make_quad_gait(speed: float, duty: float, lift_amp: float, phases: dict[str, float], bob_amp: float, direction: str = "F"):
        dir_x, dir_y = DIR_VEC[direction]

        def _s(t: float, T: float):
            rx = speed * dir_x * t
            ry = speed * dir_y * t
            # Exact kinematic match: stride = 0.5 * speed * duty * T => world paw velocity during stance is 0.0 cm/s!
            stride = 0.5 * speed * duty * T
            w = 2.0 * math.pi / T
            p = base_pose(rx=rx, ry=ry, rz=0.0)
            bob = bob_amp * math.sin(2.0 * w * t)
            for spine_b in ("PelvisCore", "ChestCore", "NeckChain_1", "NeckChain_2", "SkullNode", "JawNode"):
                bx, by, bz = p[spine_b][0]
                p[spine_b] = ([bx, by, bz + bob], p[spine_b][1])
            wag = 7.0 * math.sin(w * t)
            for idx, tb in enumerate(("TailChain_1", "TailChain_2", "TailChain_3")):
                bx, by, bz = ref_pos[tb]
                p[tb] = ([rx + bx, ry + by + wag * (idx + 1) / 3.0, bz + bob], _q_yaw(wag * 1.2))
            for prefix, ph in phases.items():
                u = (t / T + ph / (2.0 * math.pi)) % 1.0
                if u < duty:
                    s_frac = u / duty
                    d_along = stride * (1.0 - 2.0 * s_frac)
                    dz = 0.0
                else:
                    sw = (u - duty) / max(1.0 - duty, 1e-4)
                    d_along = stride * (-1.0 + 2.0 * sw)
                    dz = lift_amp * math.sin(math.pi * sw)
                dx = d_along * dir_x
                dy = d_along * dir_y
                b1, b2, b3 = f"Limb{prefix}_1", f"Limb{prefix}_2", f"Limb{prefix}_3"
                p1, p2, p3 = ref_pos[b1], ref_pos[b2], ref_pos[b3]
                q1 = _q_rot_y(-dx * 0.7) if abs(dir_x) >= abs(dir_y) else _q_rot_x(dy * 0.7)
                q2 = _q_rot_y(-dx * 0.4) if abs(dir_x) >= abs(dir_y) else _q_rot_x(dy * 0.4)
                p[b1] = ([rx + p1[0] + dx * 0.15, ry + p1[1] + dy * 0.15, p1[2] + bob * 0.6], q1)
                p[b2] = ([rx + p2[0] + dx * 0.62, ry + p2[1] + dy * 0.62, p2[2] + dz * 0.72], q2)
                p[b3] = ([rx + p3[0] + dx, ry + p3[1] + dy, max(0.0, p3[2] + dz)], _q_id())
            return p
        return _s

    def make_start(target_speed: float = 420.0):
        def _rx(tau: float, T: float) -> float:
            return 0.5 * (target_speed / T) * (tau ** 2)

        def _s(t: float, T: float):
            # Snappy sprint/trot acceleration from 0 -> target_speed over T
            rx = _rx(t, T)
            p = base_pose(rx=rx)
            u_prog = t / T
            bob = 2.0 * math.sin(2.0 * math.pi * u_prog)
            for spine_b in ("PelvisCore", "ChestCore", "NeckChain_1", "NeckChain_2", "SkullNode", "JawNode"):
                bx, by, bz = p[spine_b][0]
                p[spine_b] = ([bx, by, bz + bob], p[spine_b][1])
            # Immediate alternating diagonal stepping (zero 0.45s dragging!) with world-pinned stances
            schedules = {
                "FL": [(0.02, 0.24), (0.34, 0.56)],
                "BR": [(0.02, 0.24), (0.34, 0.56)],
                "FR": [(0.14, 0.38), (0.46, 0.60)],
                "BL": [(0.14, 0.38), (0.46, 0.60)],
            }
            for prefix, swings in schedules.items():
                b1, b2, b3 = f"Limb{prefix}_1", f"Limb{prefix}_2", f"Limb{prefix}_3"
                p1, p2, p3 = ref_pos[b1], ref_pos[b2], ref_pos[b3]
                s1, e1 = swings[0][0] * (T / 0.60), swings[0][1] * (T / 0.60)
                s2, e2 = swings[1][0] * (T / 0.60), swings[1][1] * (T / 0.60)
                x0 = 0.0
                x1 = _rx(e1, T) + 4.0
                x2 = _rx(min(T, e2), T)
                if t <= s1:
                    dx = x0 - rx
                    dz = 0.0
                elif t < e1:
                    sw = (t - s1) / max(e1 - s1, 1e-4)
                    dx = (x0 + (x1 - x0) * _smooth(sw)) - rx
                    dz = 11.0 * math.sin(math.pi * sw)
                elif t <= s2:
                    dx = x1 - rx
                    dz = 0.0
                elif t < e2:
                    sw = (t - s2) / max(e2 - s2, 1e-4)
                    dx = (x1 + (x2 - x1) * _smooth(sw)) - rx
                    dz = 11.0 * math.sin(math.pi * sw)
                else:
                    dx = x2 - rx
                    dz = 0.0
                p[b1] = ([rx + p1[0] + dx * 0.15, p1[1], p1[2] + bob * 0.5], _q_rot_y(-dx * 0.5))
                p[b2] = ([rx + p2[0] + dx * 0.62, p2[1], p2[2] + dz * 0.7], _q_rot_y(-dx * 0.3))
                p[b3] = ([rx + p3[0] + dx, p3[1], dz], _q_id())
            return p
        return _s

    def make_stop(init_speed: float = 320.0):
        def _s(t: float, T: float):
            # Real root-motion deceleration: v(0) = init_speed -> v(T) = 0
            rx = init_speed * (t - 0.5 * (t ** 2) / T)
            rx_final = 0.5 * init_speed * T
            p = base_pose(rx=rx)
            bob = 1.6 * math.sin(math.pi * t / T)
            for spine_b in ("PelvisCore", "ChestCore", "NeckChain_1", "NeckChain_2", "SkullNode", "JawNode"):
                bx, by, bz = p[spine_b][0]
                p[spine_b] = ([bx, by, bz + bob], p[spine_b][1])
            # Paws step onto final stop position rx_final and stay planted (zero foot skate!)
            for prefix, t0, t1 in (("FL", 0.02, 0.38), ("BR", 0.02, 0.38), ("FR", 0.22, 0.60), ("BL", 0.22, 0.60)):
                b1, b2, b3 = f"Limb{prefix}_1", f"Limb{prefix}_2", f"Limb{prefix}_3"
                p1, p2, p3 = ref_pos[b1], ref_pos[b2], ref_pos[b3]
                if t < t0:
                    dx = -rx
                    dz = 0.0
                elif t < t1:
                    sw = (t - t0) / (t1 - t0)
                    x_world = p3[0] + rx_final * _smooth(sw)
                    dx = x_world - (rx + p3[0])
                    dz = 10.5 * math.sin(math.pi * sw)
                else:
                    dx = rx_final - rx
                    dz = 0.0
                p[b1] = ([rx + p1[0] + dx * 0.15, p1[1], p1[2] + bob * 0.5], _q_rot_y(-dx * 0.4))
                p[b2] = ([rx + p2[0] + dx * 0.62, p2[1], p2[2] + dz * 0.7], _q_rot_y(-dx * 0.25))
                p[b3] = ([rx + p3[0] + dx, p3[1], dz], _q_id())
            return p
        return _s

    def make_turn(total_yaw: float):
        def _s(t: float, T: float):
            u = _ramp(t, 0.08, T - 0.08)
            yaw = total_yaw * _smooth(u)
            p = base_pose(yaw=yaw)
            for idx, prefix in enumerate(("FL", "BR", "FR", "BL")):
                ph = 0.0 if idx < 2 else 0.5
                s = ((u * 2.0) + ph) % 1.0
                lift = 7.5 * math.sin(math.pi * s) if 0.05 < u < 0.95 else 0.0
                b2, b3 = f"Limb{prefix}_2", f"Limb{prefix}_3"
                bx2, by2, bz2 = p[b2][0]
                bx3, by3, bz3 = p[b3][0]
                p[b2] = ([bx2, by2, bz2 + lift * 0.55], p[b2][1])
                p[b3] = ([bx3, by3, bz3 + lift], p[b3][1])
            return p
        return _s

    def make_overlay(mode: str):
        def _s(t: float, T: float):
            p = base_pose()
            w = 2.0 * math.pi * t / T
            if mode == "alert":
                p["NeckChain_1"] = ([ref_pos["NeckChain_1"][0] + 2.0, 0.0, ref_pos["NeckChain_1"][2] + 5.0], _q_rot_y(-12.0))
                p["NeckChain_2"] = ([ref_pos["NeckChain_2"][0] + 2.0, 0.0, ref_pos["NeckChain_2"][2] + 9.0], _q_rot_y(-16.0))
                p["SkullNode"] = ([ref_pos["SkullNode"][0] + 2.0, 0.0, ref_pos["SkullNode"][2] + 12.0 + 1.5 * math.sin(w)], _q_rot_y(-8.0))
                p["JawNode"] = ([ref_pos["JawNode"][0] + 2.0, 0.0, ref_pos["JawNode"][2] + 11.5], _q_rot_y(-8.0))
            elif mode == "attack":
                snap = math.sin(math.pi * _ramp(t, 0.15, 0.55))
                p["NeckChain_1"] = ([ref_pos["NeckChain_1"][0] + 6.0 * snap, 0.0, ref_pos["NeckChain_1"][2] - 4.0 * snap], _q_rot_y(16.0 * snap))
                p["NeckChain_2"] = ([ref_pos["NeckChain_2"][0] + 10.0 * snap, 0.0, ref_pos["NeckChain_2"][2] - 4.0 * snap], _q_rot_y(18.0 * snap))
                p["SkullNode"] = ([ref_pos["SkullNode"][0] + 14.0 * snap, 0.0, ref_pos["SkullNode"][2] - 2.0 * snap], _q_rot_y(10.0 * snap))
                p["JawNode"] = ([ref_pos["JawNode"][0] + 13.0 * snap, 0.0, ref_pos["JawNode"][2] - 11.0 * snap], _q_rot_y(32.0 * snap))
            elif mode == "carry":
                p["NeckChain_1"] = ([ref_pos["NeckChain_1"][0], 0.0, ref_pos["NeckChain_1"][2] + 2.0], _q_rot_y(-6.0))
                p["SkullNode"] = ([ref_pos["SkullNode"][0] + 1.0, 0.0, ref_pos["SkullNode"][2] + 4.0], _q_rot_y(-4.0))
                p["JawNode"] = ([ref_pos["JawNode"][0] + 1.0, 0.0, ref_pos["JawNode"][2] - 2.0], _q_rot_y(14.0))
            return p
        return _s

    def make_head_aim_sweep(t: float, T: float):
        p = base_pose()
        u = math.sin(2.0 * math.pi * t / T)
        v = math.cos(2.0 * math.pi * t / T)
        p["NeckChain_1"] = ([ref_pos["NeckChain_1"][0], 4.0 * u, ref_pos["NeckChain_1"][2] + 3.0 * v], _q_mul(_q_yaw(18.0 * u), _q_rot_y(-12.0 * v)))
        p["NeckChain_2"] = ([ref_pos["NeckChain_2"][0], 10.0 * u, ref_pos["NeckChain_2"][2] + 6.0 * v], _q_mul(_q_yaw(32.0 * u), _q_rot_y(-18.0 * v)))
        p["SkullNode"] = ([ref_pos["SkullNode"][0], 18.0 * u, ref_pos["SkullNode"][2] + 9.0 * v], _q_mul(_q_yaw(45.0 * u), _q_rot_y(-22.0 * v)))
        p["JawNode"] = ([ref_pos["JawNode"][0] - 4.0 * abs(u), 24.0 * u, ref_pos["JawNode"][2] + 8.0 * v], _q_mul(_q_yaw(45.0 * u), _q_rot_y(-22.0 * v)))
        return p

    def base_pose_pelvis_pivot(rx: float = 0.0, ry: float = 0.0, rz: float = 0.0, yaw: float = 0.0, pitch: float = 0.0):
        q = _q_mul(_q_yaw(yaw), _q_rot_y(pitch))
        piv = ref_pos["PelvisCore"]
        out = {}
        for b in bone_names:
            if b == "RootNode":
                out[b] = ([rx, ry, rz], _q_yaw(yaw))
                continue
            rel = [ref_pos[b][i] - piv[i] for i in range(3)]
            r_rel = _q_rot_point(q, rel)
            out[b] = ([rx + piv[0] + r_rel[0], ry + piv[1] + r_rel[1], rz + piv[2] + r_rel[2]], q)
        return out

    def make_jump(mode: str):
        def _s(t: float, T: float):
            if mode == "start":
                # Anticipation (t < 0.16s), then ballistic upward launch with tucked paws (air_time > 0.35s)
                if t < 0.16:
                    u_c = math.sin(math.pi * t / 0.16)
                    rz_pel = -6.0 * u_c
                    pitch = 8.0 * u_c
                    paw_lift = 0.0
                else:
                    dt_air = t - 0.16
                    rz_pel = 260.0 * dt_air - 0.5 * 560.0 * (dt_air ** 2)
                    pitch = -20.0 * _ramp(t, 0.16, 0.45)
                    paw_lift = 18.0 * _ramp(t, 0.16, 0.32)
                p = base_pose_pelvis_pivot(rx=0.0, rz=0.0, pitch=pitch)
                for b in bone_names:
                    if b == "RootNode":
                        continue
                    bx, by, bz = p[b][0]
                    is_paw = b.endswith("_3") or b.endswith("_2")
                    extra_z = paw_lift if b.endswith("_3") else (paw_lift * 0.5 if b.endswith("_2") else 0.0)
                    p[b] = ([bx, by, max(0.0, bz + rz_pel + (extra_z if is_paw else 0.0))], p[b][1])
                return p
            elif mode == "fall":
                # Ballistic downward pelvis (a = -500 cm/s^2 < -0.4*G) + tucked paws (>= 18 cm above ground => 0 foot contact!)
                rz_pel = 160.0 * (1.0 - (t / T) ** 2)
                pitch = 14.0
                p = base_pose_pelvis_pivot(rx=0.0, rz=0.0, pitch=pitch)
                paddle = 3.0 * math.sin(2.0 * math.pi * 2.0 * t / T)
                for b in bone_names:
                    if b == "RootNode":
                        continue
                    bx, by, bz = p[b][0]
                    if b.endswith("_3"):
                        sign = 1.0 if ("FL" in b or "BR" in b) else -1.0
                        p[b] = ([bx + 6.0, by, bz + rz_pel + 18.0 + sign * paddle], p[b][1])
                    elif b.endswith("_2"):
                        p[b] = ([bx + 4.0, by, bz + rz_pel + 10.0], p[b][1])
                    else:
                        p[b] = ([bx, by, bz + rz_pel], p[b][1])
                return p
            else:
                # Land: airborne ballistic descent for t < 0.25s, then ground touchdown + damped absorption
                if t < 0.25:
                    u_air = t / 0.25
                    rz_pel = 45.0 * (1.0 - u_air * u_air)
                    paw_lift = 14.0 * (1.0 - u_air)
                    pitch = 14.0 * (1.0 - u_air)
                else:
                    u_grd = (t - 0.25) / max(T - 0.25, 1e-4)
                    rz_pel = -10.0 * math.sin(math.pi * u_grd)
                    paw_lift = 0.0
                    pitch = 8.0 * math.sin(math.pi * u_grd)
                p = base_pose_pelvis_pivot(rx=0.0, rz=0.0, pitch=pitch)
                for b in bone_names:
                    if b == "RootNode":
                        continue
                    bx, by, bz = p[b][0]
                    if b.endswith("_3"):
                        p[b] = ([bx, by, max(0.0, bz + rz_pel + paw_lift)], p[b][1])
                    elif b.endswith("_2"):
                        p[b] = ([bx, by, max(0.0, bz + rz_pel + paw_lift * 0.5)], p[b][1])
                    else:
                        p[b] = ([bx, by, bz + rz_pel], p[b][1])
                return p
        return _s

    def make_vault_low(t: float, T: float):
        # Parabolic vault over 1m barrier: rx 0 -> 180 cm, rz 0 -> +115 -> 0 cm
        u = t / T
        rx = 180.0 * _smooth(u)
        rz = 115.0 * math.sin(math.pi * u)
        pitch = -24.0 * math.sin(2.0 * math.pi * u)
        p = base_pose(rx=rx, rz=rz, pitch=pitch)
        tuck = 18.0 * math.sin(math.pi * u)
        for prefix in ("FL", "FR", "BL", "BR"):
            for sub_idx, factor in ((2, 0.55), (3, 1.0)):
                bn = f"Limb{prefix}_{sub_idx}"
                bx, by, bz = p[bn][0]
                p[bn] = ([bx, by, bz + tuck * factor], p[bn][1])
        return p

    def make_mantle_1m(t: float, T: float):
        # 2-phase non-clipping mantle onto 100 cm ledge:
        # Phase 1 (u in [0, 0.5]): rise vertically first (rz: 0 -> 104, rx: 0 -> 20) clearing obstacle wall
        # Phase 2 (u in [0.5, 1.0]): pull forward onto ledge top (rx: 20 -> 95, rz: 104 -> 100)
        u = t / T
        if u < 0.5:
            p1 = _smooth(u / 0.5)
            rx = 20.0 * p1
            rz = 104.0 * p1
            pitch = -22.0 * math.sin(math.pi * p1)
        else:
            p2 = _smooth((u - 0.5) / 0.5)
            rx = 20.0 + 75.0 * p2
            rz = 104.0 - 4.0 * p2
            pitch = 12.0 * math.sin(math.pi * p2)
        p = base_pose(rx=rx, rz=rz, pitch=pitch)
        # Front paws reach early onto ledge top; hind paws tuck cleanly above wall lip
        f_tuck = 12.0 * math.sin(math.pi * min(1.0, u / 0.6))
        b_tuck = 18.0 * math.sin(math.pi * max(0.0, (u - 0.25) / 0.75))
        for prefix, tuck in (("FL", f_tuck), ("FR", f_tuck), ("BL", b_tuck), ("BR", b_tuck)):
            for sub_idx, factor in ((2, 0.55), (3, 1.0)):
                bn = f"Limb{prefix}_{sub_idx}"
                bx, by, bz = p[bn][0]
                p[bn] = ([bx, by, bz + tuck * factor], p[bn][1])
        return p

    def make_pivot_180(t: float, T: float):
        # Smooth 180-degree reversal: decelerates +X (320 -> 0) then accelerates -X (0 -> -320)
        # with alternating diagonal quadruped stepping (swing lift >= 10 cm, world-pinned stance = 0 cm/s skate!)
        def _rx(u_val: float) -> float:
            return 80.0 * (1.0 - (2.0 * u_val - 1.0) ** 2)

        def _yaw(u_val: float) -> float:
            return 180.0 * _smooth(min(1.0, max(0.0, (u_val - 0.25) / 0.50)))

        def _ref_paw_world(prefix: str, u_val: float) -> list[float]:
            rx_v = _rx(u_val)
            q_v = _q_yaw(_yaw(u_val))
            rel = _q_rot_point(q_v, ref_pos[f"Limb{prefix}_3"])
            return [rx_v + rel[0], rel[1], 0.0]

        u = t / T
        rx = _rx(u)
        yaw = _yaw(u)
        p = base_pose(rx=rx, yaw=yaw)
        bob = 2.0 * math.sin(2.0 * math.pi * u)
        for spine_b in ("PelvisCore", "ChestCore", "NeckChain_1", "NeckChain_2", "SkullNode", "JawNode"):
            bx, by, bz = p[spine_b][0]
            p[spine_b] = ([bx, by, bz + bob], p[spine_b][1])

        q_cur = _q_yaw(yaw)
        for prefix in ("FL", "BR", "FR", "BL"):
            if prefix in ("FL", "BR"):
                w0 = _ref_paw_world(prefix, 0.10)
                w1 = _ref_paw_world(prefix, 0.58)
                w2 = _ref_paw_world(prefix, 0.96)
                if u <= 0.22:
                    wx, wy, dz = w0[0], w0[1], 0.0
                elif u < 0.50:
                    sw = (u - 0.22) / 0.28
                    sm = _smooth(sw)
                    wx = w0[0] + (w1[0] - w0[0]) * sm
                    wy = w0[1] + (w1[1] - w0[1]) * sm
                    dz = 11.0 * math.sin(math.pi * sw)
                elif u <= 0.68:
                    wx, wy, dz = w1[0], w1[1], 0.0
                elif u < 0.94:
                    sw = (u - 0.68) / 0.26
                    sm = _smooth(sw)
                    wx = w1[0] + (w2[0] - w1[0]) * sm
                    wy = w1[1] + (w2[1] - w1[1]) * sm
                    dz = 10.5 * math.sin(math.pi * sw)
                else:
                    wx, wy, dz = w2[0], w2[1], 0.0
            else:
                w0 = _ref_paw_world(prefix, 0.00)
                w1 = _ref_paw_world(prefix, 0.36)
                w2 = _ref_paw_world(prefix, 0.86)
                if u < 0.26:
                    sw = u / 0.26
                    sm = _smooth(sw)
                    wx = w0[0] + (w1[0] - w0[0]) * sm
                    wy = w0[1] + (w1[1] - w0[1]) * sm
                    dz = 11.0 * math.sin(math.pi * sw)
                elif u <= 0.48:
                    wx, wy, dz = w1[0], w1[1], 0.0
                elif u < 0.76:
                    sw = (u - 0.48) / 0.28
                    sm = _smooth(sw)
                    wx = w1[0] + (w2[0] - w1[0]) * sm
                    wy = w1[1] + (w2[1] - w1[1]) * sm
                    dz = 11.0 * math.sin(math.pi * sw)
                else:
                    wx, wy, dz = w2[0], w2[1], 0.0

            b1, b2, b3 = f"Limb{prefix}_1", f"Limb{prefix}_2", f"Limb{prefix}_3"
            ref3 = p[b3][0]
            off_x, off_y = wx - ref3[0], wy - ref3[1]
            p[b1] = ([p[b1][0][0] + off_x * 0.15, p[b1][0][1] + off_y * 0.15, p[b1][0][2] + bob * 0.5], q_cur)
            p[b2] = ([p[b2][0][0] + off_x * 0.62, p[b2][0][1] + off_y * 0.62, p[b2][0][2] + dz * 0.7], q_cur)
            p[b3] = ([wx, wy, dz], q_cur)
        return p

    WALK_PH = {"FL": 0.0, "BR": 0.0, "FR": math.pi, "BL": math.pi}
    TROT_PH = {"FL": 0.0, "BR": 0.0, "FR": math.pi, "BL": math.pi}
    GALLOP_PH = {"FL": 0.0, "FR": 0.4, "BL": math.pi, "BR": math.pi + 0.4}

    # Zero pre-baked curves on raw clips so T6 curve_baker genuinely derives everything from kinematics!
    clips = [
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_Idle", length=1.6, hz=hz, root_motion=False,
                   sampler=lambda t, T: (lambda p: (p.__setitem__("TailChain_2", ([ref_pos["TailChain_2"][0], 9.0 * math.sin(2.0 * math.pi * t / T), ref_pos["TailChain_2"][2]], _q_id())),
                                                    p.__setitem__("TailChain_3", ([ref_pos["TailChain_3"][0], 16.0 * math.sin(2.0 * math.pi * t / T - 0.4), ref_pos["TailChain_3"][2]], _q_id())),
                                                    p.__setitem__("ChestCore", ([ref_pos["ChestCore"][0], 0.0, ref_pos["ChestCore"][2] + 1.0 * math.sin(2.0 * math.pi * t / T)], _q_id())),
                                                    p)[-1])(base_pose()), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_Walk_F", length=0.5333, hz=hz, root_motion=True,
                   sampler=make_quad_gait(150.0, 0.55, 10.0, WALK_PH, 1.5, "F"), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_Walk_B", length=0.5333, hz=hz, root_motion=True,
                   sampler=make_quad_gait(150.0, 0.55, 10.0, WALK_PH, 1.5, "B"), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_Walk_L", length=0.40, hz=hz, root_motion=True,
                   sampler=make_quad_gait(150.0, 0.55, 9.0, WALK_PH, 1.2, "L"), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_Walk_R", length=0.40, hz=hz, root_motion=True,
                   sampler=make_quad_gait(150.0, 0.55, 9.0, WALK_PH, 1.2, "R"), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_Trot_F", length=0.40, hz=hz, root_motion=True,
                   sampler=make_quad_gait(310.0, 0.50, 14.0, TROT_PH, 2.8, "F"), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_Trot_B", length=0.40, hz=hz, root_motion=True,
                   sampler=make_quad_gait(310.0, 0.50, 14.0, TROT_PH, 2.8, "B"), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_Trot_L", length=0.30, hz=hz, root_motion=True,
                   sampler=make_quad_gait(310.0, 0.50, 12.0, TROT_PH, 2.2, "L"), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_Trot_R", length=0.30, hz=hz, root_motion=True,
                   sampler=make_quad_gait(310.0, 0.50, 12.0, TROT_PH, 2.2, "R"), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_Gallop_F", length=0.40, hz=hz, root_motion=True,
                   sampler=make_quad_gait(540.0, 0.35, 20.0, GALLOP_PH, 5.0, "F"), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_Gallop_B", length=0.3333, hz=hz, root_motion=True,
                   sampler=make_quad_gait(460.0, 0.35, 18.0, GALLOP_PH, 4.0, "B"), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_Gallop_L", length=0.30, hz=hz, root_motion=True,
                   sampler=make_quad_gait(460.0, 0.35, 16.0, GALLOP_PH, 3.5, "L"), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_Gallop_R", length=0.30, hz=hz, root_motion=True,
                   sampler=make_quad_gait(460.0, 0.35, 16.0, GALLOP_PH, 3.5, "R"), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_Start", length=0.60, hz=hz, root_motion=True,
                   sampler=make_start(420.0), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_Stop", length=0.70, hz=hz, root_motion=True,
                   sampler=make_stop(320.0), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_Pivot_180", length=1.0, hz=hz, root_motion=True,
                   sampler=make_pivot_180, bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_Turn_L90", length=0.85, hz=hz, root_motion=True,
                   sampler=make_turn(-90.0), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_Turn_R90", length=0.85, hz=hz, root_motion=True,
                   sampler=make_turn(90.0), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_Turn_L180", length=1.1, hz=hz, root_motion=True,
                   sampler=make_turn(-180.0), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_Turn_R180", length=1.1, hz=hz, root_motion=True,
                   sampler=make_turn(180.0), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_Jump", length=0.75, hz=hz, root_motion=False,
                   sampler=make_jump("start"), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_Fall", length=0.8, hz=hz, root_motion=False,
                   sampler=make_jump("fall"), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_Land", length=0.55, hz=hz, root_motion=False,
                   sampler=make_jump("land"), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_Vault_Low", length=0.9, hz=hz, root_motion=True,
                   sampler=make_vault_low, bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_Mantle_1m", length=0.95, hz=hz, root_motion=True,
                   sampler=make_mantle_1m, bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_AlertOverlay", length=1.0, hz=hz, root_motion=False,
                   sampler=make_overlay("alert"), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_AttackOverlay", length=0.8, hz=hz, root_motion=False,
                   sampler=make_overlay("attack"), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_CarryOverlay", length=1.0, hz=hz, root_motion=False,
                   sampler=make_overlay("carry"), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Dog_HeadAimSweep", length=1.2, hz=hz, root_motion=False,
                   sampler=make_head_aim_sweep, bone_names=bone_names),
    ]
    return {
        "species": "dog",
        "expected_morphology": "quadruped",
        "skeleton_name": "SK_CleanDog",
        "mesh_name": "SKM_CleanDog",
        "primary_color": [0.68, 0.44, 0.22, 1.0],
        "accent_color": [0.22, 0.16, 0.11, 1.0],
        "skeleton": {"path": skel_path, "has_parents": True, "bones": bones},
        "mesh_parts": mesh_parts,
        "package_root": package_root,
        "clips": clips,
    }


def build_stage4_fish_pack_spec(package_root: str = "/Game/RawInputs/Fish", hz: int = 30) -> dict[str, Any]:
    """Build Stage 4 clean-room aquatic limbless fish (SK_CleanFish) with requested non-standard bone names,
    stylized multi-part mesh descriptors (0 legs), and 14 pure zero-curve 3D-swimming AnimSequence specs."""
    skel_path = f"{package_root}/SK_CleanFish.SK_CleanFish"
    bones = [
        {"name": "OriginBone", "parent": None, "pos": [0.0, 0.0, 0.0]},
        {"name": "BodyAnt_1", "parent": "OriginBone", "pos": [0.0, 0.0, 50.0]},
        {"name": "BodyAnt_2", "parent": "BodyAnt_1", "pos": [20.0, 0.0, 50.0]},
        {"name": "HeadNose", "parent": "BodyAnt_2", "pos": [40.0, 0.0, 51.0]},
        {"name": "MouthJaw", "parent": "HeadNose", "pos": [50.0, 0.0, 44.0]},
        {"name": "FinDorsal", "parent": "BodyAnt_1", "pos": [-4.0, 0.0, 74.0]},
        {"name": "FinPectoral_L", "parent": "BodyAnt_2", "pos": [15.0, -14.0, 46.0]},
        {"name": "FinPectoral_L_Tip", "parent": "FinPectoral_L", "pos": [3.0, -32.0, 43.0]},
        {"name": "FinPectoral_R", "parent": "BodyAnt_2", "pos": [15.0, 14.0, 46.0]},
        {"name": "FinPectoral_R_Tip", "parent": "FinPectoral_R", "pos": [3.0, 32.0, 43.0]},
        {"name": "SpineMid_1", "parent": "BodyAnt_1", "pos": [-18.0, 0.0, 50.0]},
        {"name": "SpineMid_2", "parent": "SpineMid_1", "pos": [-36.0, 0.0, 50.0]},
        {"name": "SpineMid_3", "parent": "SpineMid_2", "pos": [-54.0, 0.0, 50.0]},
        {"name": "CaudalTail_1", "parent": "SpineMid_3", "pos": [-70.0, 0.0, 50.0]},
        {"name": "CaudalTail_2", "parent": "CaudalTail_1", "pos": [-86.0, 0.0, 50.0]},
        {"name": "CaudalTail_3", "parent": "CaudalTail_2", "pos": [-102.0, 0.0, 50.0]},
        {"name": "CaudalTail_4", "parent": "CaudalTail_3", "pos": [-118.0, 0.0, 50.0]},
    ]
    mesh_parts = [
        {"bone": "BodyAnt_1", "center": [0.0, 0.0, 50.0], "half_extent": [15.0, 12.0, 15.0], "accent": False},
        {"bone": "BodyAnt_2", "center": [20.0, 0.0, 50.0], "half_extent": [13.0, 11.5, 13.5], "accent": False},
        {"bone": "HeadNose", "center": [39.0, 0.0, 51.5], "half_extent": [12.0, 8.5, 9.5], "accent": True},
        {"bone": "MouthJaw", "center": [48.0, 0.0, 44.0], "half_extent": [8.0, 6.2, 3.2], "accent": True},
        {"bone": "FinDorsal", "center": [-4.0, 0.0, 72.0], "half_extent": [16.0, 1.8, 10.0], "accent": True},
        {"bone": "FinPectoral_L", "to_bone": "FinPectoral_L_Tip", "thickness_y": 2.2, "thickness_z": 6.5, "accent": True},
        {"bone": "FinPectoral_R", "to_bone": "FinPectoral_R_Tip", "thickness_y": 2.2, "thickness_z": 6.5, "accent": True},
        {"bone": "SpineMid_1", "to_bone": "SpineMid_2", "thickness_y": 9.5, "thickness_z": 12.0, "accent": False},
        {"bone": "SpineMid_2", "to_bone": "SpineMid_3", "thickness_y": 7.5, "thickness_z": 9.5, "accent": False},
        {"bone": "SpineMid_3", "to_bone": "CaudalTail_1", "thickness_y": 5.5, "thickness_z": 7.2, "accent": False},
        {"bone": "CaudalTail_1", "to_bone": "CaudalTail_2", "thickness_y": 4.0, "thickness_z": 5.8, "accent": True},
        {"bone": "CaudalTail_2", "to_bone": "CaudalTail_3", "thickness_y": 2.8, "thickness_z": 10.5, "accent": True},
        {"bone": "CaudalTail_3", "to_bone": "CaudalTail_4", "thickness_y": 1.8, "thickness_z": 19.0, "accent": True},
    ]
    ref_pos = {b["name"]: list(b["pos"]) for b in bones}
    bone_names = [b["name"] for b in bones]
    wave_bones = ["SpineMid_1", "SpineMid_2", "SpineMid_3", "CaudalTail_1", "CaudalTail_2", "CaudalTail_3", "CaudalTail_4"]

    def _ramp(t: float, t0: float, t1: float) -> float:
        return min(1.0, max(0.0, (t - t0) / max(t1 - t0, 1e-4)))

    def base_pose(rx: float = 0.0, ry: float = 0.0, rz: float = 0.0, yaw: float = 0.0, pitch: float = 0.0):
        q = _q_mul(_q_yaw(yaw), _q_rot_y(pitch))
        out = {}
        for b in bone_names:
            if b == "OriginBone":
                out[b] = ([rx, ry, rz], _q_yaw(yaw))
                continue
            rel = _q_rot_point(q, ref_pos[b])
            out[b] = ([rx + rel[0], ry + rel[1], rz + rel[2]], q)
        return out

    def swim_sampler(speed: float, freq: float, amp: float, vz: float = 0.0, pitch_deg: float = 0.0):
        def _s(t: float, T: float):
            rx = speed * t
            rz = vz * t
            p = base_pose(rx=rx, rz=rz, pitch=pitch_deg)
            q_body = _q_rot_y(pitch_deg)
            for idx, wb in enumerate(wave_bones):
                phase = 2.0 * math.pi * freq * t - idx * 0.62
                lat = amp * ((idx + 1.0) / len(wave_bones)) ** 1.15 * math.sin(phase)
                yaw_w = amp * 1.4 * ((idx + 1.0) / len(wave_bones)) * math.cos(phase)
                rel = _q_rot_point(q_body, ref_pos[wb])
                p[wb] = ([rx + rel[0], rel[1] + lat, rz + rel[2]], _q_mul(_q_yaw(yaw_w), q_body))
            # Pectoral fin flutter
            flap = 12.0 * math.sin(2.0 * math.pi * freq * 0.8 * t)
            for fb in ("FinPectoral_L", "FinPectoral_L_Tip"):
                bx, by, bz = p[fb][0]
                p[fb] = ([bx, by, bz + (flap * 0.35 if "Tip" in fb else 0.0)], _q_rot_x(-flap))
            for fb in ("FinPectoral_R", "FinPectoral_R_Tip"):
                bx, by, bz = p[fb][0]
                p[fb] = ([bx, by, bz + (flap * 0.35 if "Tip" in fb else 0.0)], _q_rot_x(flap))
            return p
        return _s

    def make_overlay(mode: str):
        def _s(t: float, T: float):
            p = base_pose()
            w = 2.0 * math.pi * t / T
            if mode == "alert":
                p["FinDorsal"] = ([ref_pos["FinDorsal"][0], 0.0, ref_pos["FinDorsal"][2] + 8.0], _q_rot_y(-12.0))
                p["FinPectoral_L_Tip"] = ([ref_pos["FinPectoral_L_Tip"][0] + 6.0, ref_pos["FinPectoral_L_Tip"][1] - 8.0, ref_pos["FinPectoral_L_Tip"][2] + 2.0], _q_yaw(22.0))
                p["FinPectoral_R_Tip"] = ([ref_pos["FinPectoral_R_Tip"][0] + 6.0, ref_pos["FinPectoral_R_Tip"][1] + 8.0, ref_pos["FinPectoral_R_Tip"][2] + 2.0], _q_yaw(-22.0))
            elif mode == "bite":
                snap = math.sin(math.pi * _ramp(t, 0.12, 0.55))
                p["HeadNose"] = ([ref_pos["HeadNose"][0] + 8.0 * snap, 0.0, ref_pos["HeadNose"][2] + 3.0 * snap], _q_rot_y(-12.0 * snap))
                p["MouthJaw"] = ([ref_pos["MouthJaw"][0] + 6.0 * snap, 0.0, ref_pos["MouthJaw"][2] - 12.0 * snap], _q_rot_y(36.0 * snap))
                p["FinDorsal"] = ([ref_pos["FinDorsal"][0], 0.0, ref_pos["FinDorsal"][2] + 5.0 * snap], _q_id())
            else:
                # Cruise gentle breathing
                p["MouthJaw"] = ([ref_pos["MouthJaw"][0], 0.0, ref_pos["MouthJaw"][2] - 1.5 * (0.5 + 0.5 * math.sin(w))], _q_rot_y(4.0 * (0.5 + 0.5 * math.sin(w))))
            return p
        return _s

    def make_3d_aim_sweep(t: float, T: float):
        p = base_pose()
        u = math.sin(2.0 * math.pi * t / T)
        v = math.cos(2.0 * math.pi * t / T)
        p["BodyAnt_2"] = ([ref_pos["BodyAnt_2"][0], 4.0 * u, ref_pos["BodyAnt_2"][2] + 3.0 * v], _q_mul(_q_yaw(14.0 * u), _q_rot_y(-10.0 * v)))
        p["HeadNose"] = ([ref_pos["HeadNose"][0], 14.0 * u, ref_pos["HeadNose"][2] + 10.0 * v], _q_mul(_q_yaw(32.0 * u), _q_rot_y(-24.0 * v)))
        p["MouthJaw"] = ([ref_pos["MouthJaw"][0] - 3.0 * abs(u), 18.0 * u, ref_pos["MouthJaw"][2] + 9.0 * v], _q_mul(_q_yaw(32.0 * u), _q_rot_y(-24.0 * v)))
        return p

    clips = [
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Fish_HoverIdle", length=1.6, hz=hz, root_motion=False,
                   sampler=swim_sampler(0.0, 0.9, 4.5), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Fish_SlowSwim", length=1.2, hz=hz, root_motion=True,
                   sampler=swim_sampler(140.0, 1.6, 13.0), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Fish_FastSwim", length=0.8, hz=hz, root_motion=True,
                   sampler=swim_sampler(360.0, 3.0, 22.0), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Fish_DashStart", length=0.9, hz=hz, root_motion=True,
                   sampler=lambda t, T: swim_sampler(320.0 * (t / T), 2.8, 20.0)(t, T), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Fish_SwimStop", length=0.9, hz=hz, root_motion=True,
                   sampler=lambda t, T: swim_sampler(180.0 * (1.0 - t / T), 1.4, 10.0)(t, T), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Fish_Turn_L90", length=0.85, hz=hz, root_motion=True,
                   sampler=lambda t, T: base_pose(yaw=-90.0 * _ramp(t, 0.1, T - 0.1)), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Fish_Turn_R90", length=0.85, hz=hz, root_motion=True,
                   sampler=lambda t, T: base_pose(yaw=90.0 * _ramp(t, 0.1, T - 0.1)), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Fish_PitchUpSwim", length=1.1, hz=hz, root_motion=True,
                   sampler=swim_sampler(160.0, 2.0, 15.0, vz=110.0, pitch_deg=-28.0), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Fish_PitchDownSwim", length=1.1, hz=hz, root_motion=True,
                   sampler=swim_sampler(160.0, 2.0, 15.0, vz=-110.0, pitch_deg=28.0), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Fish_CruiseOverlay", length=1.0, hz=hz, root_motion=False,
                   sampler=make_overlay("cruise"), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Fish_AlertOverlay", length=1.0, hz=hz, root_motion=False,
                   sampler=make_overlay("alert"), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Fish_BiteOverlay", length=0.75, hz=hz, root_motion=False,
                   sampler=make_overlay("bite"), bone_names=bone_names),
        _make_clip(pkg_root=package_root, skel_path=skel_path, name="Fish_3DHeadAimSweep", length=1.2, hz=hz, root_motion=False,
                   sampler=make_3d_aim_sweep, bone_names=bone_names),
    ]
    return {
        "species": "fish",
        "expected_morphology": "aquatic_limbless",
        "skeleton_name": "SK_CleanFish",
        "mesh_name": "SKM_CleanFish",
        "primary_color": [0.08, 0.56, 0.78, 1.0],
        "accent_color": [0.95, 0.62, 0.14, 1.0],
        "skeleton": {"path": skel_path, "has_parents": True, "bones": bones},
        "mesh_parts": mesh_parts,
        "package_root": package_root,
        "clips": clips,
    }


def synthesize_creature_spec(species: str, package_root: str = "") -> dict[str, Any]:
    key = species.strip().lower()
    if key == "dog":
        return build_dog_pack_spec(package_root or "/Game/_AnimBuild/SyntheticCreatures/Dog")
    if key == "fish":
        return build_fish_pack_spec(package_root or "/Game/_AnimBuild/SyntheticCreatures/Fish")
    if key in ("dog_stage4", "stage4_dog"):
        return build_stage4_dog_pack_spec(package_root or "/Game/RawInputs/Dog")
    if key in ("fish_stage4", "stage4_fish"):
        return build_stage4_fish_pack_spec(package_root or "/Game/RawInputs/Fish")
    raise ValueError(f"unsupported synthetic species {species!r}; expected 'dog', 'fish', 'dog_stage4', or 'fish_stage4'")
