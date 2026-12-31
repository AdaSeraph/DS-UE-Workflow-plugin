"""T1: AnimLocoSkeletonAssetTools — L0 Skeleton geometric profiling & L1 Multi-Skeleton Animation classification and coverage."""
import json
import unreal
import toolset_registry
from animloco.core import profile_rig, classify_anims, report
from animloco.toolsets._helpers import envelope, get_ready_asset_registry

_WORLD = unreal.AnimPoseSpaces.WORLD

_L3_ALIAS_MAP = {
    "motionmatching": "motion_matching",
    "motion_matching": "motion_matching",
    "posesearch": "motion_matching",
    "statemachine": "state_machine",
    "state_machine": "state_machine",
    "procedural": "procedural_locomotor",
    "procedural_locomotor": "procedural_locomotor",
    "locomotor": "procedural_locomotor",
}


def _vec(t):
    v = t.translation
    return [round(v.x, 3), round(v.y, 3), round(v.z, 3)]


def _quat(t):
    q = t.rotation
    return [round(q.x, 5), round(q.y, 5), round(q.z, 5), round(q.w, 5)]


def extract_single_skeleton(skeleton_path: str) -> dict:
    ar = get_ready_asset_registry()
    skel = unreal.load_asset(skeleton_path)
    if not skel:
        raise ValueError(f"Could not load USkeleton at '{skeleton_path}'")
    skel_full = skel.get_path_name()
    mesh_path = None
    best_bones = -1
    for ad in ar.get_assets_by_class(unreal.TopLevelAssetPath("/Script/Engine", "SkeletalMesh")):
        if skel_full in str(ad.get_tag_value("Skeleton") or "") or skeleton_path in str(ad.get_tag_value("Skeleton") or ""):
            cand = f"{ad.package_name}.{ad.asset_name}"
            try:
                m = unreal.load_asset(cand)
                mod_tmp = unreal.SkeletonModifier()
                mod_tmp.set_skeletal_mesh(m)
                nb = len(mod_tmp.get_all_bone_names())
            except Exception:
                nb = 0
            if nb > best_bones:
                mesh_path, best_bones = cand, nb
    bones = []
    if mesh_path:
        mod = unreal.SkeletonModifier()
        mod.set_skeletal_mesh(unreal.load_asset(mesh_path))
        for n in [str(x) for x in mod.get_all_bone_names()]:
            p = str(mod.get_parent_name(n))
            t = mod.get_bone_transform(n, True)
            bones.append({"name": n, "parent": None if p in ("None", "") else p, "pos": _vec(t), "rot": _quat(t)})
    else:
        pose = unreal.AnimPoseExtensions.get_reference_pose(skel)
        for n in [str(x) for x in unreal.AnimPoseExtensions.get_bone_names(pose)]:
            t = unreal.AnimPoseExtensions.get_ref_bone_pose(pose, n, _WORLD)
            bones.append({"name": n, "parent": None, "pos": _vec(t), "rot": _quat(t)})
    return {"path": skel_full, "mesh": mesh_path, "has_parents": bool(mesh_path), "bones": bones}


def _get_sync_markers(anim_asset: unreal.AnimSequence) -> list[str]:
    fn = getattr(unreal.AnimationLibrary, "get_unique_marker_names", None) or getattr(
        unreal.AnimationLibrary, "get_animation_sync_marker_names", None
    )
    if fn:
        try:
            return sorted(set(str(x) for x in fn(anim_asset)))
        except Exception:
            pass
    try:
        markers = anim_asset.get_editor_property("authored_sync_markers") or []
        return sorted(set(str(getattr(m, "marker_name", m)) for m in markers))
    except Exception:
        return []


def _sample_anim_dict(anim_asset: unreal.AnimSequence, key_bones: list[str], rate: int = 15, max_samples: int = 45) -> dict:
    opts = unreal.AnimPoseEvaluationOptions()
    opts.set_editor_property("extract_root_motion", False)
    opts.set_editor_property("incorporate_root_motion_into_pose", True)
    opts.set_editor_property("should_retarget", False)
    skel = anim_asset.get_editor_property("skeleton")
    sp = skel.get_path_name() if skel else None
    length = float(unreal.AnimationLibrary.get_sequence_length(anim_asset))
    tracks = {}
    times = []
    if key_bones:
        n = max(2, min(max_samples, int(length * rate) + 1))
        times = [round(length * i / (n - 1), 4) for i in range(n)]
        poses = [unreal.AnimPoseExtensions.get_anim_pose_at_time(anim_asset, t, opts) for t in times]
        tracks = {b: [] for b in key_bones}
        for pose in poses:
            for b in key_bones:
                t = unreal.AnimPoseExtensions.get_bone_pose(pose, b, _WORLD)
                tracks[b].append(_vec(t) + _quat(t))
    return {
        "path": anim_asset.get_path_name(),
        "skeleton": sp,
        "length": round(length, 4),
        "frames": int(unreal.AnimationLibrary.get_num_frames(anim_asset)),
        "root_motion": bool(unreal.AnimationLibrary.is_root_motion_enabled(anim_asset)),
        "additive": str(anim_asset.get_editor_property("additive_anim_type")),
        "curves": [str(c) for c in unreal.AnimationLibrary.get_animation_curve_names(
            anim_asset, unreal.RawCurveTrackTypes.RCT_FLOAT)],
        "notifies": sorted(set(str(x) for x in unreal.AnimationLibrary.get_animation_notify_event_names(anim_asset))),
        "sync_markers": _get_sync_markers(anim_asset),
        "times": times,
        "tracks": tracks,
    }


def _stratified_select(ads: list, max_clips: int) -> list:
    """Selects up to max_clips using uniform stride across the sorted list so alphabetical prefixes never starve Walk/Sprint."""
    if max_clips <= 0 or len(ads) <= max_clips:
        return ads
    n = len(ads)
    indices = sorted({min(n - 1, int(i * n / max_clips)) for i in range(max_clips)})
    return [ads[i] for i in indices]


@unreal.uclass()
class AnimLocoSkeletonAssetTools(unreal.ToolsetDefinition):
    """T1 (L0 & L1): Geometric skeleton chain profiling, animation sequence inspection, multi-skeleton motion+name classification, and L3 coverage gap analysis."""

    @toolset_registry.tool_call
    @staticmethod
    def profile_skeleton(skeleton_path: str) -> str:
        """L0: Profile a USkeleton from its geometry (pelvis, spine, head, legs, arms, axes, and Locomotor foot sets).

        Args:
            skeleton_path: Content path to the USkeleton asset.

        Returns:
            JSON string with geometric chains, height, forward/right axes, IK/FK foot helpers, and locomotor foot sets.
        """
        try:
            raw_skel = extract_single_skeleton(skeleton_path)
            prof = profile_rig.profile_skeleton(raw_skel)
            prof["bone_count"] = len(raw_skel.get("bones", []))
            return envelope("AnimLocoSkeletonAssetTools.profile_skeleton", prof, asset=skeleton_path)
        except Exception as e:
            return envelope("AnimLocoSkeletonAssetTools.profile_skeleton", {"error": str(e)}, ok=False, asset=skeleton_path)

    @toolset_registry.tool_call
    @staticmethod
    def describe_anim(anim_path: str, sample_key_bones: bool = False) -> str:
        """L1: Inspect an AnimSequence (length, frames, root motion flag, float curves, notifies, sync markers, and optional key-bone motion classification).

        Args:
            anim_path: Content path to the AnimSequence.
            sample_key_bones: If true, profiles the skeleton and classifies the clip by both name and root/pelvis/foot motion.

        Returns:
            JSON string describing the animation asset and any root-motion drift flags (Method §3.7).
        """
        anim = unreal.load_asset(anim_path)
        if not anim or not isinstance(anim, unreal.AnimSequence):
            return envelope("AnimLocoSkeletonAssetTools.describe_anim", {"error": f"Not an AnimSequence: {anim_path}"}, ok=False)
        if not sample_key_bones:
            info = _sample_anim_dict(anim, key_bones=[])
            return envelope("AnimLocoSkeletonAssetTools.describe_anim", info, asset=anim_path)
        skel = anim.get_editor_property("skeleton")
        prof = profile_rig.profile_skeleton(extract_single_skeleton(skel.get_path_name()))
        kb = profile_rig.key_bones(prof)
        raw_anim = _sample_anim_dict(anim, key_bones=kb)
        classified = classify_anims.classify_anim(raw_anim, prof)
        return envelope("AnimLocoSkeletonAssetTools.describe_anim", {"raw": {k: v for k, v in raw_anim.items() if k != "tracks"}, "classification": classified}, asset=anim_path)

    @toolset_registry.tool_call
    @staticmethod
    def classify_anims_in_folder(
        folder_path: str,
        max_clips: int = 600,
        capabilities_needed: list[str] | None = None
    ) -> str:
        """L1: Classify AnimSequences under a content folder per USkeleton by motion and name, flagging root_motion_disabled drift hazards (Method §3.7) and coverage gaps.

        Args:
            folder_path: Content folder path (e.g. "/Game/Characters/UEFN_Mannequin/Animations").
            max_clips: Maximum number of clips to sample in this call (default 600; uses stratified stride sampling if folder exceeds max_clips).
            capabilities_needed: Optional requested capabilities (e.g. ["jump", "slide", "combat"]).

        Returns:
            JSON string with total_sequences_in_folder, sampled_clip_count, per-skeleton profiles, flagged clips, and L3 coverage report.
        """
        ar = get_ready_asset_registry()
        all_ads = sorted(
            [ad for ad in ar.get_assets_by_path(folder_path, recursive=True)
             if str(ad.asset_class_path.asset_name) == "AnimSequence"],
            key=lambda a: str(a.package_name),
        )
        total_in_folder = len(all_ads)
        if not all_ads:
            return envelope("AnimLocoSkeletonAssetTools.classify_anims_in_folder", {"error": f"No AnimSequences under {folder_path}"}, ok=False)

        selected_ads = _stratified_select(all_ads, max(1, max_clips))
        warnings_list: list[str] = []
        if len(selected_ads) < total_in_folder:
            warnings_list.append(
                f"Sampled {len(selected_ads)} of {total_in_folder} AnimSequences via stratified stride; pass max_clips={total_in_folder} for 100% exhaustive coverage."
            )

        profs: dict[str, dict] = {}
        kbs_by_skel: dict[str, list[str]] = {}
        raw_anims_by_skel: dict[str, list[dict]] = {}
        unprofiled_errors: list[str] = []

        for ad in selected_ads:
            a = unreal.load_asset(f"{ad.package_name}.{ad.asset_name}")
            if not isinstance(a, unreal.AnimSequence):
                continue
            skel = a.get_editor_property("skeleton")
            if not skel:
                continue
            skel_path = skel.get_path_name()
            if skel_path not in profs:
                try:
                    p = profile_rig.profile_skeleton(extract_single_skeleton(skel_path))
                    profs[skel_path] = p
                    kbs_by_skel[skel_path] = profile_rig.key_bones(p)
                except Exception as exc:
                    profs[skel_path] = {"path": skel_path, "error": str(exc)}
                    kbs_by_skel[skel_path] = []
            prof = profs[skel_path]
            if "error" in prof:
                unprofiled_errors.append(f"{ad.package_name}: {prof['error']}")
                continue
            raw_anims_by_skel.setdefault(skel_path, []).append(_sample_anim_dict(a, key_bones=kbs_by_skel[skel_path]))

        all_classified_clips = []
        per_skeleton_coverage = {}
        skeleton_summaries = []
        total_sampled = 0

        for skel_path, raw_list in raw_anims_by_skel.items():
            total_sampled += len(raw_list)
            prof = profs[skel_path]
            man = classify_anims.classify_pack(raw_list, {skel_path: prof})
            clips = man.get("clips", [])
            all_classified_clips.extend(clips)
            per_skeleton_coverage[skel_path] = report.coverage(man, {skel_path: prof}, capabilities_needed or [])
            skeleton_summaries.append({
                "skeleton": skel_path,
                "clip_count": len(raw_list),
                "height": prof.get("height"),
                "num_legs": len(prof.get("legs", [])),
                "num_arms": len(prof.get("arms", [])),
            })

        primary_skel = max(raw_anims_by_skel.keys(), key=lambda k: len(raw_anims_by_skel[k])) if raw_anims_by_skel else None
        primary_cov = per_skeleton_coverage.get(primary_skel, {}) if primary_skel else {}
        flagged = [c for c in all_classified_clips if c.get("flags") or c.get("role") == "root_motion_disabled"]

        return envelope(
            "AnimLocoSkeletonAssetTools.classify_anims_in_folder",
            {
                "total_sequences_in_folder": total_in_folder,
                "sampled_clip_count": total_sampled,
                "skeleton_count": len(skeleton_summaries),
                "skeleton_profile_summary": skeleton_summaries[0] if len(skeleton_summaries) == 1 else skeleton_summaries,
                "primary_skeleton": primary_skel,
                "flagged_clips": flagged,
                "coverage": primary_cov,
                "coverage_by_skeleton": per_skeleton_coverage,
                "clips": all_classified_clips[:80],
                "unprofiled_errors": unprofiled_errors[:20],
            },
            asset=folder_path,
            warnings=warnings_list or None,
        )

    @toolset_registry.tool_call
    @staticmethod
    def coverage_report(
        folder_path: str,
        target_l3: str = "MotionMatching",
        capabilities_needed: list[str] | None = None,
        max_clips: int = 1000
    ) -> str:
        """L1->L3: Generate a dedicated L3 coverage & gap report (MotionMatching vs StateMachine vs Procedural Locomotor) for an animation folder.

        Args:
            folder_path: Content folder containing AnimSequences.
            target_l3: Preferred L3 mechanism ("MotionMatching", "StateMachine", or "Procedural").
            capabilities_needed: Optional requested capabilities (e.g. ["jump", "slide", "combat"]).
            max_clips: Maximum number of clips to sample (default 1000 — covers full GASP/ALS packs without truncation).

        Returns:
            JSON string with target_l3_verdict, total_sequences_in_folder, sampled_clip_count, flagged_drift_clip_count, and per-skeleton coverage matrix.
        """
        raw = AnimLocoSkeletonAssetTools.classify_anims_in_folder(folder_path, max_clips, capabilities_needed)
        parsed = json.loads(raw)
        if not parsed.get("ok"):
            return raw
        data = parsed.get("data", {})
        canon_l3 = _L3_ALIAS_MAP.get(target_l3.strip().lower().replace("-", "_"), "motion_matching")
        cov = data.get("coverage") or {}
        l3_matrix = cov.get("l3_matrix") or {}
        target_verdict = l3_matrix.get(canon_l3)

        return envelope(
            "AnimLocoSkeletonAssetTools.coverage_report",
            {
                "target_l3": canon_l3,
                "target_l3_verdict": target_verdict,
                "total_sequences_in_folder": data.get("total_sequences_in_folder", 0),
                "total_sequences_scanned": data.get("sampled_clip_count", 0),
                "sampled_clip_count": data.get("sampled_clip_count", 0),
                "skeleton_count": data.get("skeleton_count", 0),
                "flagged_drift_clip_count": len(data.get("flagged_clips", [])),
                "coverage": cov,
                "coverage_by_skeleton": data.get("coverage_by_skeleton", {}),
            },
            asset=folder_path,
            warnings=parsed.get("warnings"),
        )

    @toolset_registry.tool_call
    @staticmethod
    def synthesize_creature_test_pack(
        species: str = "dog",
        package_root: str = "",
        dry_run: bool = True,
    ) -> str:
        """T1: Generate a non-standard-bone-named synthetic creature test pack (dog or fish) and its pairing manifest.

        Creates deterministic skeleton and animation specs with deliberately obfuscated bone names
        (e.g. ``Node_Root``, ``ChainA_01..04``, ``Fin_Tail_01..04``) under
        ``/Game/_AnimBuild/SyntheticCreatures/<Species>/``, profiles them geometrically, classifies
        every clip from motion, and emits a deterministic ``pairing-manifest.json`` payload.

        Args:
            species: ``"dog"`` (quadruped) or ``"fish"`` (aquatic_limbless).
            package_root: Optional target package root under ``/Game/_AnimBuild/``.
            dry_run: If True, rolls back editor mutations while still returning the complete profile & pairing manifest.

        Returns:
            JSON envelope with morphology, domains, semantic_slots, pairing_manifest, and created_assets.
        """
        from animloco.core import creature_synth
        from animloco.toolsets._helpers import guarded_write

        try:
            spec = creature_synth.synthesize_creature_spec(species, package_root)
        except Exception as exc:
            return envelope("AnimLocoSkeletonAssetTools.synthesize_creature_test_pack", {"error": str(exc)}, ok=False)

        target_root = spec["package_root"]
        if not target_root.startswith("/Game/_AnimBuild/"):
            return envelope(
                "AnimLocoSkeletonAssetTools.synthesize_creature_test_pack",
                {"error": f"package_root must reside under /Game/_AnimBuild/, got {target_root}"},
                ok=False,
            )

        prof = profile_rig.profile_skeleton(spec["skeleton"])
        classified = [classify_anims.classify_anim(c, prof) for c in spec["clips"]]
        manifest = classify_anims.build_pairing_manifest(prof, classified, species_hint=spec["species"])

        created_assets: list[str] = []
        guard_result = {"ok": True, "dry_run": dry_run}
        with guarded_write(
            "AnimLocoSkeletonAssetTools.synthesize_creature_test_pack",
            [target_root],
            dry_run,
            f"{target_root}/SK_Clean{spec['species'].capitalize()}",
        ) as guard:
            # Materialize real USkeleton / UAnimSequence assets when Unreal factory APIs are available
            try:
                ea = unreal.EditorAssetLibrary
                at = unreal.AssetToolsHelpers.get_asset_tools()
                ea.make_directory(target_root)
                skel_name = f"SK_Clean{spec['species'].capitalize()}"
                skel_path = f"{target_root}/{skel_name}"
                skel = unreal.load_asset(skel_path) if ea.does_asset_exist(skel_path) else None
                if skel is None:
                    skel_factory = getattr(unreal, "SkeletonFactory", None)
                    if skel_factory is not None:
                        skel = at.create_asset(skel_name, target_root, unreal.Skeleton, skel_factory())
                if skel is not None:
                    created_assets.append(skel_path)
                    seq_factory = getattr(unreal, "AnimSequenceFactory", None)
                    for clip in spec["clips"]:
                        cname = clip["name"]
                        cpath = f"{target_root}/{cname}"
                        if seq_factory is None:
                            break
                        seq = unreal.load_asset(cpath) if ea.does_asset_exist(cpath) else at.create_asset(
                            cname, target_root, unreal.AnimSequence, seq_factory()
                        )
                        if seq is not None:
                            try:
                                seq.set_editor_property("skeleton", skel)
                            except Exception:
                                pass
                            created_assets.append(cpath)
            except Exception as exc:
                guard["force_rollback"] = False
                manifest.setdefault("materialization_notes", []).append(str(exc))
            guard_result = guard.get("result") or guard_result

        return envelope(
            "AnimLocoSkeletonAssetTools.synthesize_creature_test_pack",
            {
                "species": spec["species"],
                "package_root": target_root,
                "morphology": prof.get("morphology"),
                "locomotion_domain": prof.get("locomotion_domain"),
                "domains": prof.get("domains"),
                "semantic_slots": prof.get("semantic_slots"),
                "pairing_manifest": manifest,
                "created_assets": created_assets,
                "clip_count": len(spec["clips"]),
            },
            ok=True,
            asset=target_root,
            guard=guard_result,
        )
