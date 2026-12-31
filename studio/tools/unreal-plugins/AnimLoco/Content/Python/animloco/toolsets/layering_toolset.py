"""T5: AnimLocoLayeringTools — L4 ALS / ALS-GASP Per-Part Layering, Overlay States, and Leg Isolation checks (Method §3.3)."""
import json
import unreal
import toolset_registry
from animloco.core import layering, profile_rig
from animloco.toolsets._helpers import digest_graph_dump, envelope, get_ready_asset_registry, guarded_write
from animloco.toolsets.skeleton_assets_toolset import extract_single_skeleton

_LAYERING_CURVE_PREFIXES = ("Layering_", "Layer", "Enable_HandIK", "Enable_SpineRotation", "Enable_FootIK", "BasePose_")


@unreal.uclass()
class AnimLocoLayeringTools(unreal.ToolsetDefinition):
    """T5 (L4): Inspect ALS / GASPALS / GASP-ALS-R layering graphs & curves, list overlay states, verify leg/pelvis isolation (Method §3.3), and configure native LayeredBoneBlend nodes."""

    @toolset_registry.tool_call
    @staticmethod
    def inspect_layering(asset_path: str) -> str:
        """L4: Inspect layering curves on an Overlay AnimSequence, or per-part blend logic inside a Layering AnimBlueprint (e.g. ABP_LayerBlending).

        Args:
            asset_path: Content path to an AnimSequence or AnimBlueprint.

        Returns:
            JSON string detailing Layering_* / Enable_HandIK_* curve values or AnimGraph layered blend branches.
        """
        asset = unreal.load_asset(asset_path)
        if not asset:
            return envelope("AnimLocoLayeringTools.inspect_layering", {"error": f"Asset not found: {asset_path}"}, ok=False)
        if isinstance(asset, unreal.AnimSequence):
            curve_names = [str(c) for c in unreal.AnimationLibrary.get_animation_curve_names(
                asset, unreal.RawCurveTrackTypes.RCT_FLOAT)]
            layer_curves = {}
            for cn in curve_names:
                if any(cn.startswith(p) for p in _LAYERING_CURVE_PREFIXES) or "contact" in cn.lower():
                    times, vals = unreal.AnimationLibrary.get_float_keys(asset, cn)
                    v_list = [round(float(x), 4) for x in vals]
                    layer_curves[cn] = {
                        "num_keys": len(v_list),
                        "min": min(v_list) if v_list else None,
                        "max": max(v_list) if v_list else None,
                        "first": v_list[0] if v_list else None,
                    }
            return envelope(
                "AnimLocoLayeringTools.inspect_layering",
                {"type": "AnimSequence", "all_float_curves": curve_names, "layering_curves": layer_curves},
                asset=asset_path,
            )
        nodes = list(unreal.AnimBuildGraphLibrary.list_graph_nodes(asset))
        raw = "\n".join(unreal.AnimBuildGraphLibrary.describe_node(n, 1000) for n in nodes)
        return envelope(
            "AnimLocoLayeringTools.inspect_layering",
            {"type": asset.get_class().get_name(), "digest": digest_graph_dump(raw, "*")},
            asset=asset_path,
        )

    @toolset_registry.tool_call
    @staticmethod
    def check_leg_isolation(overlay_anim_paths: list[str]) -> str:
        """L4 (Method §3.3): Verify that upper-body Overlay pose animations explicitly set BOTH Layering_Legs=0 and Layering_Pelvis=0 so they do not pollute locomotion or Pose History.

        Args:
            overlay_anim_paths: List of content paths to Overlay AnimSequences.

        Returns:
            JSON string with per-asset PASS/FAIL verdict and curve measurements.
        """
        results = []
        all_passed = True
        for p in overlay_anim_paths:
            anim = unreal.load_asset(p)
            if not isinstance(anim, unreal.AnimSequence):
                results.append({"asset": p, "status": "ERROR", "reason": "Not an AnimSequence"})
                all_passed = False
                continue
            cnames = {str(c) for c in unreal.AnimationLibrary.get_animation_curve_names(
                anim, unreal.RawCurveTrackTypes.RCT_FLOAT)}
            leg_vals = {}
            issues = []
            for leg_curve in ("Layering_Legs", "Layering_Pelvis", "LayerLegs", "LayerPelvis"):
                if leg_curve in cnames:
                    _, vals = unreal.AnimationLibrary.get_float_keys(anim, leg_curve)
                    max_v = max([float(x) for x in vals], default=0.0)
                    leg_vals[leg_curve] = round(max_v, 4)
                    if max_v > 0.01:
                        issues.append(f"{leg_curve} max={max_v:.3f} (>0 pollutes legs/PoseHistory)")
            has_legs = ("Layering_Legs" in leg_vals) or ("LayerLegs" in leg_vals)
            has_pelvis = ("Layering_Pelvis" in leg_vals) or ("LayerPelvis" in leg_vals)
            if not has_legs:
                issues.append("Missing Layering_Legs / LayerLegs curve (in GASPALS ABP_LayerBlending missing curves default to 1.0!)")
            if not has_pelvis:
                issues.append("Missing Layering_Pelvis / LayerPelvis curve (in GASPALS ABP_LayerBlending missing curves default to 1.0!)")
            passed = len(issues) == 0
            if not passed:
                all_passed = False
            results.append({"asset": p, "status": "PASS" if passed else "WARN_OR_FAIL", "measured_leg_curves": leg_vals, "issues": issues})
        return envelope(
            "AnimLocoLayeringTools.check_leg_isolation",
            {"verdict": "DONE" if all_passed else "NOT DONE", "checked_count": len(results), "results": results},
            ok=all_passed,
        )

    @toolset_registry.tool_call
    @staticmethod
    def list_overlay_states(roots: list[str] | None = None) -> str:
        """L4: Discover all Overlay AnimBlueprints, Overlay DataAssets (PDA_Overlay*), and Pose_* overlay animations in the project.

        Args:
            roots: Optional content roots to scan (e.g. ["/GASPALS", "/ALS", "/GAR", "/Game"]).

        Returns:
            JSON string categorizing overlay base styles, overlay pose ABPs, and overlay pose sequences.
        """
        ar = get_ready_asset_registry()
        scan_roots = roots if roots else ["/GASPALS", "/ALS", "/GAR", "/ALSV4_CPP", "/Game"]
        overlay_abps = []
        overlay_poses = []
        for r in scan_roots:
            for ad in ar.get_assets_by_path(r, recursive=True):
                pkg = str(ad.package_name)
                name = str(ad.asset_name)
                cls = str(ad.asset_class_path.asset_name)
                if cls == "AnimBlueprint" and ("Overlay" in name or "Layer" in name):
                    overlay_abps.append(pkg)
                elif cls == "AnimSequence" and (name.startswith("Pose_") or "Overlay" in pkg):
                    overlay_poses.append(pkg)
        return envelope(
            "AnimLocoLayeringTools.list_overlay_states",
            {
                "overlay_abp_count": len(overlay_abps),
                "overlay_abps": sorted(set(overlay_abps)),
                "overlay_pose_sequence_count": len(overlay_poses),
                "overlay_pose_sequences": sorted(set(overlay_poses))[:100],
            },
        )

    @toolset_registry.tool_call
    @staticmethod
    def configure_layering_node(
        abp_path: str,
        graph_name: str,
        node_id: str,
        skeleton_path: str,
        overlay_anim_path: str,
        base_anim_path: str,
        overlay_time: float = 0.0,
        base_time: float = 0.0,
        dry_run: bool = True,
        allowed_roots: list[str] | None = None
    ) -> str:
        """L4: Legacy compatibility wrapper for guarded layering node configuration from the skeleton's L0 profile and an overlay pose clip.

        Note: New graphs must use engine-native ``AnimGraphNode_LayeredBoneBlend`` via ``AnimLocoALSStateMachineTools.configure_layered_bone_blend``.

        Args:
            abp_path: Content path to the AnimBlueprint containing the target layering node.
            graph_name: Graph name (default "AnimGraph").
            node_id: Node GUID or object name of the target layering node.
            skeleton_path: Content path to the USkeleton.
            overlay_anim_path: Content path to the overlay pose AnimSequence.
            base_anim_path: Content path to the neutral base pose AnimSequence.
            overlay_time: Sample time in seconds on the overlay animation (default 0.0).
            base_time: Sample time in seconds on the base animation (default 0.0).
            dry_run: If True (default), rolls back the transaction after verifying import_text.
            allowed_roots: Allowed package roots (default ["/Game/_AnimBuild/"]).

        Returns:
            JSON string with inferred part weights, generated node struct text, and write-guard report.
        """
        prof = profile_rig.profile_skeleton(extract_single_skeleton(skeleton_path))
        layout = layering.parts_from_profile(prof)
        defaults = {
            "parts": {
                p["name"]: (
                    0.0 if p["name"] in ("Legs", "Pelvis") else 1.0,
                    1.0 if p["name"] in ("Legs", "Pelvis", "Spine", "Head") else 0.0,
                    0.0,
                )
                for p in layout.get("parts", [])
            },
            "hands": {x["side"]: 0.0 for x in layout.get("hands", [])},
            "hand_ik": {ik["side"]: 0.0 for ik in layout.get("hand_ik", [])},
        }
        node_text = layering.node_text(
            layout,
            defaults,
            overlay=(overlay_anim_path, overlay_time) if overlay_anim_path else None,
            base=(base_anim_path, base_time) if base_anim_path else None,
        )

        with guarded_write("AnimLocoLayeringTools.configure_layering_node", allowed_roots, dry_run, abp_path) as guard:
            bp = unreal.load_asset(abp_path)
            node = unreal.AnimBuildGraphLibrary.find_graph_node(bp, graph_name, node_id) if bp else None
            if not node:
                guard["force_rollback"] = True
                return envelope("AnimLocoLayeringTools.configure_layering_node", {"error": f"Node {node_id} not found in {graph_name}"}, ok=False)
            node.modify()
            s = node.get_editor_property("node")
            s.import_text(node_text)
            node.set_editor_property("node", s)
            unreal.AnimBuildGraphLibrary.reconstruct_node(node)

        return envelope(
            "AnimLocoLayeringTools.configure_layering_node",
            {"node_id": node_id, "parts": [p["name"] for p in layout.get("parts", [])], "node_text_preview": node_text[:600]},
            ok=bool(guard["result"].get("ok", False)),
            asset=abp_path,
            guard=guard["result"],
        )

    @toolset_registry.tool_call
    @staticmethod
    def infer_overlay_weights(
        skeleton_path: str,
        overlay_anim_path: str,
        base_anim_path: str,
        overlay_time: float = 0.0,
        base_time: float = 0.0
    ) -> str:
        """L4 (Method §3.3): Read-only tool that samples an overlay pose against a base pose in component space, infers per-part layering weights (W, Add, LS), Hand IK, and finger weights from hand-to-chest geometry, and compares them against any authored Layering_* curves on the clip.

        Args:
            skeleton_path: Content path to the USkeleton.
            overlay_anim_path: Content path to the overlay pose AnimSequence.
            base_anim_path: Content path to the neutral base pose AnimSequence.
            overlay_time: Sample time in seconds on the overlay animation (default 0.0).
            base_time: Sample time in seconds on the base animation (default 0.0).

        Returns:
            JSON string with inferred weights, reasoning ('why'), authored curve weights (if present), and agreement score.
        """
        raw_skel = extract_single_skeleton(skeleton_path)
        prof = profile_rig.profile_skeleton(raw_skel)
        layout = layering.parts_from_profile(prof)
        ov_anim = unreal.load_asset(overlay_anim_path)
        bs_anim = unreal.load_asset(base_anim_path)
        if not isinstance(ov_anim, unreal.AnimSequence) or not isinstance(bs_anim, unreal.AnimSequence):
            return envelope("AnimLocoLayeringTools.infer_overlay_weights", {"error": "overlay_anim_path and base_anim_path must be valid AnimSequences"}, ok=False)

        opts = unreal.AnimPoseEvaluationOptions()
        opts.set_editor_property("extract_root_motion", False)
        opts.set_editor_property("incorporate_root_motion_into_pose", True)
        opts.set_editor_property("should_retarget", False)
        ov_pose = unreal.AnimPoseExtensions.get_anim_pose_at_time(ov_anim, float(overlay_time), opts)
        bs_pose = unreal.AnimPoseExtensions.get_anim_pose_at_time(bs_anim, float(base_time), opts)
        bone_names = [str(x) for x in unreal.AnimPoseExtensions.get_bone_names(ov_pose)]

        def _pose_dict(pose):
            out_d = {}
            for b in bone_names:
                t = unreal.AnimPoseExtensions.get_bone_pose(pose, b, unreal.AnimPoseSpaces.WORLD)
                v, q = t.translation, t.rotation
                out_d[b] = {"pos": [float(v.x), float(v.y), float(v.z)], "rot": [float(q.x), float(q.y), float(q.z), float(q.w)]}
            return out_d

        ov_d = _pose_dict(ov_pose)
        bs_d = _pose_dict(bs_pose)
        inferred = layering.infer_defaults(layout, prof, ov_d, bs_d)

        cnames = [str(c) for c in unreal.AnimationLibrary.get_animation_curve_names(ov_anim, unreal.RawCurveTrackTypes.RCT_FLOAT)]
        curve_map = {}
        for cn in cnames:
            if cn.startswith("Layering_") or cn.startswith("Enable_"):
                _, vals = unreal.AnimationLibrary.get_float_keys(ov_anim, cn)
                if vals:
                    curve_map[cn] = float(vals[0])

        result = {
            "inferred": inferred,
            "has_authored_curves": len(curve_map) > 0,
        }
        if curve_map:
            authored = layering.from_curves(layout, curve_map)
            hit, tot, diffs = layering.agreement(inferred, authored)
            result["authored"] = authored
            result["agreement"] = {"matched": hit, "total": tot, "discrepancies": diffs}
        return envelope("AnimLocoLayeringTools.infer_overlay_weights", result, asset=overlay_anim_path)
