"""T2: AnimLocoMovementTools — L2 Displacement ownership (CMC, Mover 2.0 modes/transitions/settings, Trajectory source, and guarded CDO parameter updates)."""
import json
import toolset_registry
import unreal
from animloco.toolsets._helpers import digest_graph_dump, envelope, guarded_write


@unreal.uclass()
class AnimLocoMovementTools(unreal.ToolsetDefinition):
    """T2 (L2): Inspect and configure CharacterMovementComponent (CMC), Mover 2.0 modes/transitions/settings, and trajectory sources."""

    @toolset_registry.tool_call
    @staticmethod
    def inspect_character_movement(character_bp_path: str) -> str:
        """L2: Inspect a Character/Pawn Blueprint's displacement owner (CMC vs Mover), actual speeds, acceleration, braking, friction, Mover MovementModes/SharedSettings, and rotation flags (Method §3.5).

        Args:
            character_bp_path: Content path to the Character Blueprint (e.g. "/GASPALS/Blueprints/CBP_SandboxCharacter" or "/GAR/Example/B_Gar_Character").

        Returns:
            JSON string with measured CDO, CMC, and MoverComponent properties.
        """
        raw = unreal.AnimLocoAdapterLibrary.inspect_character_movement_to_json(character_bp_path)
        data = json.loads(raw)
        return envelope("AnimLocoMovementTools.inspect_character_movement", data, ok=bool(data.get("ok", False)), asset=character_bp_path)

    @toolset_registry.tool_call
    @staticmethod
    def inspect_mover_modes(roots: list[str] | None = None) -> str:
        """L2: Discover and inspect both Native C++ and Blueprint Mover MovementModes, Transitions, and MoverComponents in the project.

        Args:
            roots: Optional content roots to scan (default ["/Game", "/GAR", "/GASP", "/GASPALS"]).

        Returns:
            JSON string listing native C++ Mover modes/transitions/components and Blueprint Mover assets with CDO properties and graph digests.
        """
        scan_roots = roots if roots else ["/Game", "/GAR", "/GASP", "/GASPALS"]
        info = json.loads(unreal.AnimLocoAdapterLibrary.inspect_mover_assets_to_json(scan_roots))
        bp_assets = info.get("blueprint_mover_assets") or []
        for item in bp_assets:
            pkg = item.get("asset", "")
            bp = unreal.load_asset(pkg) if pkg else None
            if bp:
                nodes = list(unreal.AnimBuildGraphLibrary.list_graph_nodes(bp))
                raw = "\n".join(unreal.AnimBuildGraphLibrary.describe_node(n, 600) for n in nodes)
                item["node_count"] = len(nodes)
                item["digest"] = digest_graph_dump(raw, "*")
        info["mover_asset_count"] = len(bp_assets) + len(info.get("native_mode_classes") or [])
        info["mover_assets"] = bp_assets
        return envelope("AnimLocoMovementTools.inspect_mover_modes", info)

    @toolset_registry.tool_call
    @staticmethod
    def get_trajectory_source(character_or_abp_path: str) -> str:
        """L2->L3: Determine how the PoseSearch trajectory is generated (PoseHistory bGenerateTrajectory vs ABP Update_Trajectory vs Mover TrajectoryPredictor).

        Args:
            character_or_abp_path: Content path to a Character Blueprint or AnimBlueprint (if a Character Blueprint is given, its Mesh AnimClass is inspected too).

        Returns:
            JSON string identifying the trajectory generator, linked AnimBlueprint (if inspected via Character BP), and trajectory-related nodes.
        """
        asset = unreal.load_asset(character_or_abp_path)
        if not asset:
            return envelope("AnimLocoMovementTools.get_trajectory_source", {"error": f"Could not load: {character_or_abp_path}"}, ok=False)

        assets_to_scan = [asset]
        linked_abp_path = None
        has_mover = False
        if not isinstance(asset, unreal.AnimBlueprint):
            mov = json.loads(unreal.AnimLocoAdapterLibrary.inspect_character_movement_to_json(character_or_abp_path))
            has_mover = bool(mov.get("has_mover"))
            anim_cls_path = (mov.get("mesh") or {}).get("anim_class") or ""
            if anim_cls_path and anim_cls_path != "None":
                pkg_path = anim_cls_path.split(".")[0]
                abp = unreal.load_asset(pkg_path)
                if abp:
                    linked_abp_path = pkg_path
                    assets_to_scan.append(abp)

        traj_nodes = []
        b_gen_traj = False
        has_update_traj = False
        has_mover_traj = False
        for target_obj in assets_to_scan:
            nodes = list(unreal.AnimBuildGraphLibrary.list_graph_nodes(target_obj))
            for n in nodes:
                desc = unreal.AnimBuildGraphLibrary.describe_node(n, 1000)
                if "PoseSearchHistoryCollector" in desc or "PoseSearchTrajectory" in desc or "Trajectory" in desc:
                    if "bGenerateTrajectory=True" in desc:
                        b_gen_traj = True
                    if "Update_Trajectory" in desc or "PoseSearchGenerateTrajectory" in desc:
                        has_update_traj = True
                    if "Mover" in desc and "Trajectory" in desc:
                        has_mover_traj = True
                    traj_nodes.append(desc.splitlines()[0])

        if b_gen_traj:
            source = "PoseHistoryNode (bGenerateTrajectory=True)"
        elif has_mover_traj or (has_mover and not has_update_traj):
            source = "MoverTrajectoryPredictor (UMoverComponent -> PoseSearchTrajectory)"
        elif has_update_traj:
            source = "ABP Function (PoseSearchGenerateTrajectory / Update_Trajectory)"
        else:
            source = "Native C++ AnimInstance Trajectory Calculation"

        return envelope(
            "AnimLocoMovementTools.get_trajectory_source",
            {
                "trajectory_source": source,
                "inspected_anim_blueprint": linked_abp_path,
                "has_mover_component": has_mover,
                "b_generate_trajectory_on_pose_history": b_gen_traj,
                "has_bp_update_trajectory": has_update_traj,
                "trajectory_related_nodes": traj_nodes[:30],
            },
            asset=character_or_abp_path,
        )

    @toolset_registry.tool_call
    @staticmethod
    def set_cmc_movement_params(
        character_bp_path: str,
        params_json: str,
        dry_run: bool = True,
        allowed_roots: list[str] | None = None
    ) -> str:
        """L2: Guarded update of CharacterMovementComponent properties on a Character Blueprint's CDO.

        Args:
            character_bp_path: Content path to the Character Blueprint.
            params_json: JSON dict of CMC property names and values (e.g. '{"max_walk_speed": 350.0, "max_acceleration": 800.0, "braking_deceleration_walking": 500.0}').
            dry_run: If True (default), rolls back the transaction after verifying and reports what would change.
            allowed_roots: Allowed package prefixes (default ["/Game/_AnimBuild/"]).

        Returns:
            JSON string with updated properties and write-guard audit report.
        """
        params = json.loads(params_json) if params_json else {}
        applied = {}
        with guarded_write("AnimLocoMovementTools.set_cmc_movement_params", allowed_roots, dry_run, character_bp_path) as guard:
            bp = unreal.load_asset(character_bp_path)
            if not bp or not hasattr(bp, "generated_class"):
                guard["force_rollback"] = True
                return envelope("AnimLocoMovementTools.set_cmc_movement_params", {"error": f"Could not load Blueprint: {character_bp_path}"}, ok=False)
            cdo = unreal.get_default_object(bp.generated_class())
            try:
                cmc = cdo.get_editor_property("character_movement")
            except Exception:
                cmc = None
            if not cmc:
                guard["force_rollback"] = True
                return envelope(
                    "AnimLocoMovementTools.set_cmc_movement_params",
                    {"error": f"Blueprint '{character_bp_path}' does not have a CharacterMovementComponent (may be a Mover Pawn or non-Character Blueprint)."},
                    ok=False,
                    asset=character_bp_path,
                )
            unreal.AnimLocoGuardLibrary.prepare_object_for_transaction(cmc)
            unreal.AnimLocoGuardLibrary.prepare_object_for_transaction(bp)
            for k, v in params.items():
                cmc.set_editor_property(k, v)
                applied[k] = cmc.get_editor_property(k)
        return envelope(
            "AnimLocoMovementTools.set_cmc_movement_params",
            {"applied": applied},
            ok=bool(guard["result"].get("ok", False)),
            asset=character_bp_path,
            guard=guard["result"],
        )

    @toolset_registry.tool_call
    @staticmethod
    def compare_cmc_and_mover(cmc_character_bp_path: str = "", mover_character_bp_path: str = "") -> str:
        """L2: Side-by-side comparison of a CMC Character Blueprint and a Mover Character Blueprint in the project (speeds, acceleration, braking, modes, and trajectory source).

        Args:
            cmc_character_bp_path: Content path to the CMC Character Blueprint (if empty, auto-discovers CBP_SandboxCharacter / B_Als_Character / ALS_Base_CharacterBP).
            mover_character_bp_path: Content path to the Mover Character Blueprint (if empty, auto-discovers CBP_SandboxCharacter_Mover / B_Gar_Character).

        Returns:
            JSON string comparing displacement ownership, movement parameters, Mover modes/transitions, and trajectory generation.
        """
        arch = json.loads(unreal.AnimLocoAdapterLibrary.detect_architecture_to_json([]))
        entry = arch.get("entry_assets") or {}
        mover_chars = [c for c in (entry.get("mover_characters") or []) if not c.startswith("/Game/_AnimBuild")]
        all_chars = [c for c in (entry.get("characters") or []) if not c.startswith("/Game/_AnimBuild") and c not in mover_chars]

        if not mover_character_bp_path and mover_chars:
            mover_character_bp_path = next(
                (c for c in mover_chars if any(k in c for k in ("SandboxCharacter_Mover", "B_Gar_Character"))),
                mover_chars[0],
            )
        if not cmc_character_bp_path and all_chars:
            cmc_character_bp_path = next(
                (c for c in all_chars if any(k in c for k in ("CBP_SandboxCharacter", "B_Als_Character", "ALS_AnimMan_CharacterBP", "ALS_Base_CharacterBP"))),
                all_chars[0],
            )

        cmc_info = json.loads(unreal.AnimLocoAdapterLibrary.inspect_character_movement_to_json(cmc_character_bp_path)) if cmc_character_bp_path else {"available": False}
        mover_info = json.loads(unreal.AnimLocoAdapterLibrary.inspect_character_movement_to_json(mover_character_bp_path)) if mover_character_bp_path else {"available": False}
        mover_modes = json.loads(AnimLocoMovementTools.inspect_mover_modes(None)).get("data", {})
        return envelope(
            "AnimLocoMovementTools.compare_cmc_and_mover",
            {
                "cmc_character": cmc_character_bp_path or None,
                "mover_character": mover_character_bp_path or None,
                "cmc_inspection": cmc_info,
                "mover_inspection": mover_info,
                "mover_modes_summary": {
                    "mover_asset_count": mover_modes.get("mover_asset_count", 0),
                    "blueprint_mover_asset_count": mover_modes.get("blueprint_mover_asset_count", 0),
                    "native_mode_class_count": mover_modes.get("native_mode_class_count", 0),
                    "assets": [m.get("asset") for m in (mover_modes.get("blueprint_mover_assets") or [])],
                    "native_modes": [m.get("class") for m in (mover_modes.get("native_mode_classes") or [])],
                },
            },
        )
