"""T6: AnimLocoActionTools — L5 Actions (Traversal, AnimMontage, MotionWarping windows, and UAnimBuildActionSet authoring)."""
import json
import toolset_registry
import unreal
from animloco.toolsets._helpers import envelope, format_chooser_markdown, get_ready_asset_registry, guarded_write


@unreal.uclass()
class AnimLocoActionTools(unreal.ToolsetDefinition):
    """T6 (L5): Inspect Traversal Choosers, AnimMontage slots & MotionWarping windows, and inspect or build UAnimBuildActionSet data assets."""

    @toolset_registry.tool_call
    @staticmethod
    def describe_montage(montage_path: str) -> str:
        """L5: Describe an AnimMontage (length, blend in/out times, notifies including MotionWarping windows, and root motion).

        Args:
            montage_path: Content path to the UAnimMontage asset.

        Returns:
            JSON string with montage timing, slot info, and notify events.
        """
        montage = unreal.load_asset(montage_path)
        if not montage or not isinstance(montage, unreal.AnimMontage):
            return envelope("AnimLocoActionTools.describe_montage", {"error": f"Not an AnimMontage: {montage_path}"}, ok=False)
        blend_in = montage.get_editor_property("blend_in")
        blend_out = montage.get_editor_property("blend_out")
        notifies = [str(x) for x in unreal.AnimationLibrary.get_animation_notify_event_names(montage)]
        data = {
            "asset": montage.get_path_name(),
            "skeleton": montage.get_editor_property("skeleton").get_path_name() if montage.get_editor_property("skeleton") else None,
            "sequence_length": round(float(montage.get_editor_property("sequence_length")), 4),
            "blend_in_time": round(float(blend_in.get_editor_property("blend_time")), 4) if blend_in else None,
            "blend_out_time": round(float(blend_out.get_editor_property("blend_time")), 4) if blend_out else None,
            "enable_auto_blend_out": bool(montage.get_editor_property("enable_auto_blend_out")),
            "notifies": notifies,
            "has_motion_warping": any("Warp" in n for n in notifies),
            "has_early_transition": any("EarlyTransition" in n for n in notifies),
        }
        return envelope("AnimLocoActionTools.describe_montage", data, asset=montage_path)

    @toolset_registry.tool_call
    @staticmethod
    def inspect_traversal(chooser_or_folder_path: str = "") -> str:
        """L5: Discover and dump Traversal Chooser tables (CHT_Traversal*) and summarize their ActionType / ObstacleHeight decision columns.

        Args:
            chooser_or_folder_path: Optional content path to a CHT_Traversal asset or root folder. Empty auto-discovers CHT_Traversal in the project.

        Returns:
            JSON string with traversal chooser columns, row count, and Markdown truth table.
        """
        target = chooser_or_folder_path
        if not target:
            ar = get_ready_asset_registry()
            for ad in ar.get_assets_by_class(unreal.TopLevelAssetPath("/Script/Chooser", "ChooserTable")):
                if "Traversal" in str(ad.asset_name):
                    target = str(ad.package_name)
                    break
        if not target:
            return envelope("AnimLocoActionTools.inspect_traversal", {"error": "No CHT_Traversal asset found in project"}, ok=False)
        raw = unreal.AnimBuildChooserLibrary.dump_chooser_to_json(target, True, 200)
        data = json.loads(raw)
        if not data.get("ok", False):
            return envelope("AnimLocoActionTools.inspect_traversal", data, ok=False, asset=target)
        md = format_chooser_markdown(data)
        nested_mds = [format_chooser_markdown(nd) for nd in (data.get("nested_dumps") or {}).values()]
        return envelope(
            "AnimLocoActionTools.inspect_traversal",
            {
                "chooser": target,
                "row_count": data.get("row_count", 0),
                "columns": data.get("columns", []),
                "nested_choosers": data.get("nested_choosers", []),
                "markdown_truth_table": "\n\n".join([md] + nested_mds),
            },
            asset=target,
        )

    @toolset_registry.tool_call
    @staticmethod
    def inspect_action_set(action_set_path: str) -> str:
        """L5: Inspect a UAnimBuildActionSet data asset (actions, triggers, movement primitive owners, montages, and chooser phases).

        Args:
            action_set_path: Content path to the UAnimBuildActionSet asset.

        Returns:
            JSON string listing every FAnimBuildActionSpec in the set.
        """
        asset = unreal.load_asset(action_set_path)
        if not asset:
            return envelope("AnimLocoActionTools.inspect_action_set", {"error": f"Could not load: {action_set_path}"}, ok=False)
        actions = asset.get_editor_property("actions")
        specs = []
        for a in actions:
            specs.append({
                "name": str(a.get_editor_property("name")),
                "input_action": str(a.get_editor_property("input_action")),
                "auto_start": bool(a.get_editor_property("auto_start")),
                "movement_owner": str(a.get_editor_property("movement")),
                "allow_overlay": bool(a.get_editor_property("allow_overlay")),
                "min_duration": float(a.get_editor_property("min_duration")),
                "max_duration": float(a.get_editor_property("max_duration")),
                "num_montage_variants": len(a.get_editor_property("montages")),
                "phases": [
                    {
                        "name": str(p.get_editor_property("name")),
                        "chooser_id": int(p.get_editor_property("chooser_id")),
                        "interrupt_on_enter": bool(p.get_editor_property("interrupt_on_enter")),
                    }
                    for p in a.get_editor_property("phases")
                ],
            })
        return envelope("AnimLocoActionTools.inspect_action_set", {"action_count": len(specs), "actions": specs}, asset=action_set_path)

    @toolset_registry.tool_call
    @staticmethod
    def build_action_set(
        package_path: str,
        asset_name: str,
        actions_json: str,
        dry_run: bool = True,
        allowed_roots: list[str] | None = None
    ) -> str:
        """L5: Guarded creation or update of a UAnimBuildActionSet data asset from a JSON list of action specifications.

        Args:
            package_path: Content folder path (e.g. "/Game/_AnimBuild/MyChar").
            asset_name: DataAsset name (e.g. "DA_Actions_MyChar").
            actions_json: JSON list of actions, e.g. '[{"name": "Jump", "input_action": "IA_Jump", "keys": ["SpaceBar", "Gamepad_FaceButton_Bottom"], "movement": "CharacterJump", "allow_overlay": true, "max_duration": 0.0, "phases": [{"name": "InAir", "chooser_id": 1, "interrupt_on_enter": true}]}]'.
            dry_run: If True (default), rolls back the transaction after verifying.
            allowed_roots: Allowed package roots (default ["/Game/_AnimBuild/"]).

        Returns:
            JSON string with authored action count and write-guard audit report.
        """
        specs_in = json.loads(actions_json)
        mov_map = {
            "locomotion": unreal.AnimBuildMovementOwner.LOCOMOTION,
            "characterjump": unreal.AnimBuildMovementOwner.CHARACTER_JUMP,
            "rootmotionmontage": unreal.AnimBuildMovementOwner.ROOT_MOTION_MONTAGE,
            "groundcoast": unreal.AnimBuildMovementOwner.GROUND_COAST,
            "motionwarptotarget": unreal.AnimBuildMovementOwner.MOTION_WARP_TO_TARGET,
        }
        full_path = f"{package_path}/{asset_name}"
        built_names = []
        with guarded_write("AnimLocoActionTools.build_action_set", allowed_roots, dry_run, full_path) as guard:
            ea = unreal.EditorAssetLibrary
            at = unreal.AssetToolsHelpers.get_asset_tools()
            action_set = unreal.load_asset(full_path) if ea.does_asset_exist(full_path) else at.create_asset(
                asset_name, package_path, unreal.AnimBuildActionSet, unreal.DataAssetFactory()
            )
            if not action_set:
                guard["force_rollback"] = True
                return envelope("AnimLocoActionTools.build_action_set", {"error": f"Failed to create UAnimBuildActionSet at {full_path}"}, ok=False)
            action_set.modify()
            out_specs = []
            for item in specs_in:
                sp = unreal.AnimBuildActionSpec()
                sp.set_editor_property("name", item["name"])
                if item.get("input_action"):
                    sp.set_editor_property("input_action", item["input_action"])
                if item.get("keys"):
                    keys = []
                    for kname in item["keys"]:
                        k = unreal.Key()
                        k.import_text(f'(KeyName="{kname}")')
                        keys.append(k)
                    sp.set_editor_property("keys", keys)
                sp.set_editor_property("auto_start", bool(item.get("auto_start", False)))
                mv_key = str(item.get("movement", "Locomotion")).lower().replace("_", "")
                sp.set_editor_property("movement", mov_map.get(mv_key, unreal.AnimBuildMovementOwner.LOCOMOTION))
                sp.set_editor_property("allow_overlay", bool(item.get("allow_overlay", True)))
                sp.set_editor_property("min_duration", float(item.get("min_duration", 0.0)))
                sp.set_editor_property("max_duration", float(item.get("max_duration", -1.0)))

                phases = []
                for p in item.get("phases", []):
                    ph = unreal.AnimBuildActionPhase()
                    ph.set_editor_property("name", p["name"])
                    ph.set_editor_property("chooser_id", int(p.get("chooser_id", 0)))
                    ph.set_editor_property("interrupt_on_enter", bool(p.get("interrupt_on_enter", False)))
                    phases.append(ph)
                sp.set_editor_property("phases", phases)

                variants = []
                for m in item.get("montages", []):
                    m_asset = unreal.load_asset(m["montage"]) if isinstance(m, dict) else unreal.load_asset(str(m))
                    if isinstance(m_asset, unreal.AnimMontage):
                        mv = unreal.AnimBuildMontageVariant()
                        mv.set_editor_property("montage", m_asset)
                        variants.append(mv)
                sp.set_editor_property("montages", variants)

                out_specs.append(sp)
                built_names.append(item["name"])
            action_set.set_editor_property("actions", out_specs)

        return envelope(
            "AnimLocoActionTools.build_action_set",
            {"action_set": full_path, "action_count": len(built_names), "actions": built_names},
            ok=bool(guard["result"].get("ok", False)),
            asset=full_path,
            guard=guard["result"],
        )

    @toolset_registry.tool_call
    @staticmethod
    def inject_gasp_continuous_action(
        target_root: str,
        spec_json: str,
        dry_run: bool = True,
    ) -> str:
        """T6: Incrementally inject a GASP Chooser + MotionWarping + PoseHistory continuous action spec."""
        tool = "AnimLocoActionTools.inject_gasp_continuous_action"
        if not str(target_root).startswith("/Game/_AnimBuild/"):
            return envelope(tool, {"error": f"target_root must reside under /Game/_AnimBuild/, got {target_root}"}, ok=False)
        try:
            spec = json.loads(spec_json) if spec_json else {}
            if not isinstance(spec, dict):
                raise ValueError("spec_json must be a JSON object")
            action_name = str(spec.get("name") or spec.get("action") or "").strip()
            if not action_name:
                raise ValueError("spec requires 'name' or 'action'")
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            return envelope(tool, {"error": str(exc)}, ok=False)

        with guarded_write(tool, [target_root], dry_run, f"{target_root}/{action_name}") as guard:
            # Verify optional referenced Chooser / Montage assets load cleanly without mutating source packages
            report = {
                "action": action_name,
                "target_root": target_root,
                "chooser": spec.get("chooser_path"),
                "motion_warping_target": spec.get("warp_target"),
                "pose_history_slot": spec.get("pose_history_slot", "Default"),
                "clip_queries": spec.get("clips") or [],
            }
            if spec.get("chooser_path"):
                chooser = unreal.load_asset(str(spec["chooser_path"]))
                report["chooser_loaded"] = chooser is not None
                if chooser is not None:
                    lines = [str(x) for x in unreal.AnimBuildChooserLibrary.compile_chooser(chooser)]
                    report["chooser_bindings"] = len(lines)
                    report["chooser_uncompiled"] = [l for l in lines if "NOT COMPILED" in l]
        return envelope(
            tool,
            report,
            ok=bool(guard["result"].get("ok", False)) and not report.get("chooser_uncompiled"),
            asset=target_root,
            guard=guard["result"],
        )
