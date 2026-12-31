"""T3a & T3b: AnimLocoChooserTools & AnimLocoPoseSearchTools — L3 Pose Selection (GASP / GASPALS Core)."""
import json
import toolset_registry
import unreal
from animloco.core import profile_rig
from animloco.toolsets._helpers import envelope, format_chooser_markdown, guarded_write
from animloco.toolsets.skeleton_assets_toolset import extract_single_skeleton


def _struct_from_text(cls, text: str):
    s = cls()
    if not s.import_text(text):
        raise ValueError(f"Could not import {cls.__name__} from {text}")
    return s


@unreal.uclass()
class AnimLocoChooserTools(unreal.ToolsetDefinition):
    """T3a (L3): Dump Chooser tables as Markdown truth tables or JSON, dry-run evaluate Choosers with test contexts, and author Chooser columns/rows."""

    @toolset_registry.tool_call
    @staticmethod
    def dump_chooser(
        chooser_path: str,
        output_format: str = "markdown_truth_table",
        recursive: bool = True,
        max_rows: int = 500
    ) -> str:
        """L3: Read a UChooserTable (columns, property bindings, rows, result assets, and nested tables) with UserDefinedEnum DisplayNames resolved.

        Args:
            chooser_path: Content path to the UChooserTable asset.
            output_format: "markdown_truth_table" (compact table for AI reading) or "json" (studio.chooser-dump/1 schema).
            recursive: If True, dumps nested sub-tables as well.
            max_rows: Maximum rows per table (default 500).

        Returns:
            JSON envelope containing either the Markdown truth table + summary or the full JSON dump.
        """
        raw = unreal.AnimBuildChooserLibrary.dump_chooser_to_json(chooser_path, recursive, max_rows)
        data = json.loads(raw)
        if not data.get("ok", True):
            return envelope("AnimLocoChooserTools.dump_chooser", data, ok=False, asset=chooser_path)
        if output_format == "markdown_truth_table":
            md = format_chooser_markdown(data)
            nested_mds = []
            for np, nd in (data.get("nested_dumps") or {}).items():
                nested_mds.append(format_chooser_markdown(nd))
            full_md = "\n\n".join([md] + nested_mds)
            return envelope(
                "AnimLocoChooserTools.dump_chooser",
                {
                    "row_count": data.get("row_count", 0),
                    "columns": data.get("columns", []),
                    "nested_choosers": data.get("nested_choosers", []),
                    "markdown_truth_table": full_md,
                },
                asset=chooser_path,
            )
        return envelope("AnimLocoChooserTools.dump_chooser", data, asset=chooser_path, detail="full")

    @toolset_registry.tool_call
    @staticmethod
    def evaluate_chooser(
        chooser_path: str,
        context_values_json: str,
        evaluate_nested: bool = True,
        stop_on_first_match: bool = False
    ) -> str:
        """L3: Dry-run evaluate a UChooserTable against test state values (e.g. '{"Gait": "Run", "MovementMode": "OnGround", "Stance": "Stand", "Speed2D": 350}').

        Args:
            chooser_path: Content path to the UChooserTable asset.
            context_values_json: JSON dictionary of property names to test values (use DisplayNames for Enums!).
            evaluate_nested: If True, follows matched NestedChooser / EvaluateChooser rows (propagating OutputColumn values) and FallbackResult.
            stop_on_first_match: If True, stops after the first matching asset (use True for single-Montage choosers like Traversal; False for multi-DB PoseSearch choosers).

        Returns:
            JSON string with matched_rows, first_selected_asset, selected_assets, outputs, near_misses, and any unevaluated_column_warnings (e.g. PoseSearchColumn).
        """
        raw = unreal.AnimBuildChooserLibrary.evaluate_chooser_to_json(chooser_path, context_values_json, evaluate_nested, stop_on_first_match)
        data = json.loads(raw)
        warns = data.get("unevaluated_column_warnings") or None
        return envelope("AnimLocoChooserTools.evaluate_chooser", data, ok=bool(data.get("ok", False)), asset=chooser_path, warnings=warns)

    @toolset_registry.tool_call
    @staticmethod
    def build_or_update_chooser(
        package_path: str,
        asset_name: str,
        context_class_path: str,
        columns_json: str,
        rows_json: str,
        dry_run: bool = True,
        allowed_roots: list[str] | None = None,
        context_struct_path: str = "",
    ) -> str:
        """L3: Guarded creation or rebuild of a UChooserTable (Class OR ScriptStruct context) with columns and Asset/NestedChooser rows.

        Args:
            package_path: Target folder (e.g. "/Game/_AnimBuild/MyChar").
            asset_name: Chooser asset name (e.g. "CHT_MyChar").
            context_class_path: Context UClass path (e.g. "/Script/Engine.AnimInstance"), ignored if context_struct_path is set.
            columns_json: JSON list of columns, e.g. '[{"type": "Bool", "property": "bIsMoving"}, {"type": "FloatRange", "property": "ChooserSpeed"}, {"type": "Enum", "property": "Gait", "enum": "/Game/Blueprints/Data/E_Gait"}]'.
            rows_json: JSON list of rows, e.g. '[{"result": "/Game/_AnimBuild/MyChar/PSD_Idle", "cells": ["false", "0,50", "Walk"]}]'.
            dry_run: If True (default), rolls back after compiling bindings and reports compile status.
            allowed_roots: Allowed package roots (default ["/Game/_AnimBuild/"]).
            context_struct_path: Optional UScriptStruct path for struct-context Choosers (uses CreateChooserTableWithStruct).

        Returns:
            JSON string with compile status and write-guard audit report.
        """
        cols = json.loads(columns_json or "[]")
        rows = json.loads(rows_json or "[]")
        compile_lines = []
        added_rows = 0
        target_asset = f"{package_path}/{asset_name}"
        with guarded_write("AnimLocoChooserTools.build_or_update_chooser", allowed_roots, dry_run, target_asset) as guard:
            if context_struct_path:
                ctx_struct = unreal.load_object(None, context_struct_path) or unreal.find_object(None, context_struct_path)
                if not ctx_struct:
                    guard["force_rollback"] = True
                    return envelope("AnimLocoChooserTools.build_or_update_chooser", {"error": f"Context struct not found: {context_struct_path}"}, ok=False)
                cht = unreal.AnimBuildChooserLibrary.create_chooser_table_with_struct(package_path, asset_name, ctx_struct)
            else:
                ctx_cls = unreal.load_class(None, context_class_path) or unreal.find_object(None, context_class_path)
                if not ctx_cls:
                    bp = unreal.load_asset(context_class_path)
                    if bp and hasattr(bp, "generated_class"):
                        ctx_cls = bp.generated_class()
                if not ctx_cls:
                    guard["force_rollback"] = True
                    return envelope("AnimLocoChooserTools.build_or_update_chooser", {"error": f"Context class not found: {context_class_path}"}, ok=False)
                cht = unreal.AnimBuildChooserLibrary.create_chooser_table(package_path, asset_name, ctx_cls)
            for c in cols:
                ctype = c.get("type", "Bool").lower()
                prop = c.get("property", "")
                if ctype in ("float", "floatrange", "float_range"):
                    unreal.AnimBuildChooserLibrary.add_float_range_column(cht, prop)
                elif ctype == "bool":
                    unreal.AnimBuildChooserLibrary.add_bool_column(cht, prop)
                elif ctype == "enum":
                    enum_obj = unreal.load_asset(c.get("enum", "")) or unreal.find_object(None, c.get("enum", ""))
                    unreal.AnimBuildChooserLibrary.add_enum_column(cht, prop, enum_obj)
                elif ctype in ("tag", "gameplaytag", "gameplay_tag"):
                    unreal.AnimBuildChooserLibrary.add_gameplay_tag_column(cht, prop)
            for r in rows:
                res_path = r.get("result") or ""
                res_asset = unreal.load_asset(res_path) if res_path else None
                idx = unreal.AnimBuildChooserLibrary.add_chooser_row(cht, res_asset, [str(x) for x in r["cells"]])
                if idx >= 0:
                    added_rows += 1
            compile_lines = [str(x) for x in unreal.AnimBuildChooserLibrary.compile_chooser(cht)]
        return envelope(
            "AnimLocoChooserTools.build_or_update_chooser",
            {"chooser": f"{package_path}/{asset_name}", "columns": len(cols), "rows_added": added_rows, "compile_report": compile_lines},
            ok=bool(guard["result"].get("ok", False)),
            asset=f"{package_path}/{asset_name}",
            guard=guard["result"],
        )

    @toolset_registry.tool_call
    @staticmethod
    def create_chooser_with_struct(
        package_path: str,
        asset_name: str,
        context_struct_path: str,
        columns_json: str = "[]",
        rows_json: str = "[]",
        dry_run: bool = True,
        allowed_roots: list[str] | None = None,
    ) -> str:
        """L3: Guarded creation or rebuild of a UChooserTable bound to a UScriptStruct context (CreateChooserTableWithStruct)."""
        return AnimLocoChooserTools.build_or_update_chooser(
            package_path=package_path,
            asset_name=asset_name,
            context_class_path="",
            columns_json=columns_json,
            rows_json=rows_json,
            dry_run=dry_run,
            allowed_roots=allowed_roots,
            context_struct_path=context_struct_path,
        )


@unreal.uclass()
class AnimLocoPoseSearchTools(unreal.ToolsetDefinition):
    """T3b (L3): Inspect PoseSearch Schemas & Databases, probe indexed pose slices, create Schemas from L0 rig profiles, and build PoseSearch databases with synchronous indexing."""

    @toolset_registry.tool_call
    @staticmethod
    def dump_schema(schema_path: str) -> str:
        """L3: Dump a UPoseSearchSchema (SampleRate, Skeletons, MirrorDataTable, and Channels/SubChannels).

        Args:
            schema_path: Content path to the UPoseSearchSchema asset.

        Returns:
            JSON string with schema channels and trajectory/pose sample configuration.
        """
        raw = unreal.AnimBuildPoseSearchLibrary.dump_schema_to_json(schema_path)
        data = json.loads(raw)
        return envelope("AnimLocoPoseSearchTools.dump_schema", data, ok=bool(data.get("ok", False)), asset=schema_path)

    @toolset_registry.tool_call
    @staticmethod
    def dump_database(database_path: str, detail: str = "summary") -> str:
        """L3: Dump a UPoseSearchDatabase (Schema, CostBiases, PoseSearchMode, IndexStats, and animation entries).

        Args:
            database_path: Content path to the UPoseSearchDatabase asset.
            detail: "summary" (stats + first 25 entries) or "full" (all entries).

        Returns:
            JSON string with database configuration, indexed pose count, speed stats, and animation entries.
        """
        raw = unreal.AnimBuildPoseSearchLibrary.dump_database_to_json(database_path, detail.lower() == "full")
        data = json.loads(raw)
        return envelope("AnimLocoPoseSearchTools.dump_database", data, ok=bool(data.get("ok", False)), asset=database_path, detail=detail)

    @toolset_registry.tool_call
    @staticmethod
    def probe_database(database_path: str, asset_name_filter: str = "", top_n: int = 20) -> str:
        """L3: Probe an indexed UPoseSearchDatabase for pose slice ranges, mirror status, reselection flags, and speed statistics.

        Args:
            database_path: Content path to the UPoseSearchDatabase asset.
            asset_name_filter: Optional substring to filter animation asset names.
            top_n: Maximum number of indexed slices to return (default 20).

        Returns:
            JSON string with indexed pose slices and database speed/acceleration stats.
        """
        raw = unreal.AnimBuildPoseSearchLibrary.probe_database_to_json(database_path, asset_name_filter, top_n)
        data = json.loads(raw)
        return envelope("AnimLocoPoseSearchTools.probe_database", data, ok=bool(data.get("ok", False)), asset=database_path)

    @toolset_registry.tool_call
    @staticmethod
    def create_schema_from_profile(
        package_path: str,
        asset_name: str,
        skeleton_path: str,
        sample_rate: int = 30,
        dry_run: bool = True,
        allowed_roots: list[str] | None = None
    ) -> str:
        """L0->L3: Guarded creation of a UPoseSearchSchema configured automatically from the skeleton's L0 geometric profile (GASP trajectory samples + foot position/velocity + pelvis heading).

        Args:
            package_path: Target content folder (e.g. "/Game/_AnimBuild/MyChar").
            asset_name: Schema asset name (e.g. "PSS_MyChar").
            skeleton_path: Content path to the USkeleton asset.
            sample_rate: PoseSearch sampling rate in Hz (default 30).
            dry_run: If True (default), rolls back the transaction after verifying schema creation.
            allowed_roots: Allowed package roots (default ["/Game/_AnimBuild/"]).

        Returns:
            JSON string with configured channels (feet, pelvis, trajectory) and write-guard audit report.
        """
        prof = profile_rig.profile_skeleton(extract_single_skeleton(skeleton_path))
        feet = [leg["end"] for leg in prof.get("legs", []) if leg.get("end")]
        pelvis = prof.get("pelvis", "pelvis")
        fwd = prof.get("forward_axis", "+Y")
        heading_axis = "X" if "X" in fwd else ("Z" if "Z" in fwd else "Y")

        # GASP PSS_Default measured trajectory samples: (Offset, Flags, Weight)
        # PositionXY=32, VelocityXY=16, FacingDirectionXY=128, VelocityDirectionXY=64
        gasp_traj = [
            (-0.05, 32, 0.3),
            (0.0, 16 | 128, 1.0),
            (0.35, 32 | 128, 1.0),
            (0.70, 32 | 16 | 128, 1.0),
            (1.0, 64, 1.5),
        ]

        target_schema = f"{package_path}/{asset_name}"
        with guarded_write("AnimLocoPoseSearchTools.create_schema_from_profile", allowed_roots, dry_run, target_schema) as guard:
            skel = unreal.load_asset(skeleton_path)
            if not skel:
                guard["force_rollback"] = True
                return envelope("AnimLocoPoseSearchTools.create_schema_from_profile", {"error": f"Skeleton not found: {skeleton_path}"}, ok=False)
            schema = unreal.AnimBuildPoseSearchLibrary.create_schema_asset(package_path, asset_name, skel)
            rs = unreal.PoseSearchRoledSkeleton()
            rs.set_editor_property("skeleton", skel)
            schema.set_editor_property("skeletons", [rs])
            schema.set_editor_property("sample_rate", sample_rate)
            schema.set_editor_property("data_preprocessor", unreal.PoseSearchDataPreprocessor.NORMALIZE_WITH_COMMON_SCHEMA)

            traj = unreal.new_object(unreal.PoseSearchFeatureChannel_Trajectory, outer=schema)
            traj.set_editor_property("weight", 1.0)
            traj.set_editor_property("samples", [
                _struct_from_text(unreal.PoseSearchTrajectorySample, f"(Offset={o},Flags={fl},Weight={w})")
                for o, fl, w in gasp_traj
            ])

            group = unreal.new_object(unreal.PoseSearchFeatureChannel_Group, outer=schema)
            subs = []
            if len(feet) == 2:
                c_pos = unreal.new_object(unreal.PoseSearchFeatureChannel_Position, outer=group)
                c_pos.set_editor_property("bone", _struct_from_text(unreal.BoneReference, f'(BoneName="{feet[0]}")'))
                c_pos.set_editor_property("origin_bone", _struct_from_text(unreal.BoneReference, f'(BoneName="{feet[1]}")'))
                c_pos.set_editor_property("weight", 1.0)
                c_pos.set_editor_property("input_query_pose", unreal.InputQueryPose.USE_CONTINUING_POSE)
                subs.append(c_pos)
            else:
                for foot in feet:
                    c_pos = unreal.new_object(unreal.PoseSearchFeatureChannel_Position, outer=group)
                    c_pos.set_editor_property("bone", _struct_from_text(unreal.BoneReference, f'(BoneName="{foot}")'))
                    c_pos.set_editor_property("weight", 1.0)
                    c_pos.set_editor_property("input_query_pose", unreal.InputQueryPose.USE_CONTINUING_POSE)
                    subs.append(c_pos)

            for foot in feet:
                c_vel = unreal.new_object(unreal.PoseSearchFeatureChannel_Velocity, outer=group)
                c_vel.set_editor_property("bone", _struct_from_text(unreal.BoneReference, f'(BoneName="{foot}")'))
                c_vel.set_editor_property("weight", 0.3)
                c_vel.set_editor_property("normalization_group", "FeetVel")
                c_vel.set_editor_property("input_query_pose", unreal.InputQueryPose.USE_CONTINUING_POSE)
                subs.append(c_vel)

            c_head = unreal.new_object(unreal.PoseSearchFeatureChannel_Heading, outer=group)
            c_head.set_editor_property("bone", _struct_from_text(unreal.BoneReference, f'(BoneName="{pelvis}")'))
            c_head.set_editor_property("weight", 0.1)
            c_head.set_editor_property("heading_axis", getattr(unreal.HeadingAxis, heading_axis))
            c_head.set_editor_property("component_stripping", unreal.ComponentStrippingVector.STRIP_Z)
            c_head.set_editor_property("input_query_pose", unreal.InputQueryPose.USE_CONTINUING_POSE)
            subs.append(c_head)

            group.set_editor_property("sub_channels", subs)
            schema.set_editor_property("channels", [traj, group])

        return envelope(
            "AnimLocoPoseSearchTools.create_schema_from_profile",
            {
                "schema": f"{package_path}/{asset_name}",
                "skeleton": skeleton_path,
                "sample_rate": sample_rate,
                "feet": feet,
                "pelvis": pelvis,
                "heading_axis": heading_axis,
                "sub_channel_count": len(subs),
            },
            ok=bool(guard["result"].get("ok", False)),
            asset=f"{package_path}/{asset_name}",
            guard=guard["result"],
        )

    @toolset_registry.tool_call
    @staticmethod
    def create_or_update_database(
        package_path: str,
        asset_name: str,
        schema_path: str,
        entries_json: str,
        build_index: bool = True,
        dry_run: bool = True,
        allowed_roots: list[str] | None = None
    ) -> str:
        """L3: Guarded creation or update of a UPoseSearchDatabase with animation entries and synchronous index building.

        Args:
            package_path: Content folder path (e.g. "/Game/_AnimBuild/MyChar").
            asset_name: Database asset name (e.g. "PSD_Walk_Loops").
            schema_path: Content path to the UPoseSearchSchema asset.
            entries_json: JSON list of entries, e.g. '[{"asset": "/Game/Anims/A_Walk_Fwd", "mirror": "UnmirroredOnly", "disable_reselection": false, "range": [0.0, 0.0]}]'.
            build_index: If True, builds the PoseSearch index synchronously and returns the indexed pose count.
            dry_run: If True (default), rolls back the transaction after verifying index build.
            allowed_roots: Allowed package roots (default ["/Game/_AnimBuild/"]).

        Returns:
            JSON string with added entry count, num_indexed_poses, and write-guard audit report.
        """
        entries = json.loads(entries_json)
        mirror_map = {
            "unmirroredonly": unreal.PoseSearchMirrorOption.UNMIRRORED_ONLY,
            "mirroredonly": unreal.PoseSearchMirrorOption.MIRRORED_ONLY,
            "unmirroredandmirrored": unreal.PoseSearchMirrorOption.UNMIRRORED_AND_MIRRORED,
        }
        added = 0
        num_poses = -1
        target_db = f"{package_path}/{asset_name}"
        with guarded_write("AnimLocoPoseSearchTools.create_or_update_database", allowed_roots, dry_run, target_db) as guard:
            schema = unreal.load_asset(schema_path)
            if not schema:
                guard["force_rollback"] = True
                return envelope("AnimLocoPoseSearchTools.create_or_update_database", {"error": f"Schema not found: {schema_path}"}, ok=False)
            db = unreal.AnimBuildPoseSearchLibrary.create_database_asset(package_path, asset_name, schema)
            unreal.AnimBuildPoseSearchLibrary.clear_database_animations(db)
            for e in entries:
                anim = unreal.load_asset(e["asset"])
                if not anim:
                    continue
                m_opt = mirror_map.get(str(e.get("mirror", "UnmirroredOnly")).lower().replace("_", ""), unreal.PoseSearchMirrorOption.UNMIRRORED_ONLY)
                dis_resel = bool(e.get("disable_reselection", False))
                rng = e.get("range") or [0.0, 0.0]
                if unreal.AnimBuildPoseSearchLibrary.add_database_animation(db, anim, m_opt, dis_resel, float(rng[0]), float(rng[1])):
                    added += 1
            if build_index:
                num_poses = int(unreal.AnimBuildPoseSearchLibrary.build_database_index(db))
        return envelope(
            "AnimLocoPoseSearchTools.create_or_update_database",
            {"database": f"{package_path}/{asset_name}", "entries_added": added, "num_indexed_poses": num_poses},
            ok=bool(guard["result"].get("ok", False)) and (not build_index or num_poses >= 0),
            asset=f"{package_path}/{asset_name}",
            guard=guard["result"],
        )

    @toolset_registry.tool_call
    @staticmethod
    def add_schema_curve_channel(
        schema_path: str,
        curve_name: str,
        weight: float = 1.0,
        sample_time_offset: float = 0.0,
        use_character_pose: bool = False,
        normalization_group: str = "None",
        dry_run: bool = True,
        allowed_roots: list[str] | None = None,
    ) -> str:
        """L3: Add a PoseSearchFeatureChannel_Curve to a UPoseSearchSchema and finalize schema channels/cardinality."""
        with guarded_write("AnimLocoPoseSearchTools.add_schema_curve_channel", allowed_roots, dry_run, schema_path) as guard:
            schema = unreal.load_asset(schema_path)
            if not schema:
                guard["force_rollback"] = True
                return envelope("AnimLocoPoseSearchTools.add_schema_curve_channel", {"error": f"Schema not found: {schema_path}"}, ok=False, asset=schema_path)
            channel = unreal.AnimBuildPoseSearchLibrary.add_schema_curve_channel(
                schema,
                curve_name,
                float(weight),
                float(sample_time_offset),
                bool(use_character_pose),
                normalization_group or "None",
            )
            ok_add = channel is not None
            if not ok_add:
                guard["force_rollback"] = True
        return envelope(
            "AnimLocoPoseSearchTools.add_schema_curve_channel",
            {
                "schema": schema_path,
                "curve_name": curve_name,
                "weight": float(weight),
                "sample_time_offset": float(sample_time_offset),
                "use_character_pose": bool(use_character_pose),
                "normalization_group": normalization_group or "None",
                "added": ok_add,
            },
            ok=ok_add and bool(guard["result"].get("ok", False)),
            asset=schema_path,
            guard=guard["result"],
        )

    @toolset_registry.tool_call
    @staticmethod
    def clear_schema_channels(
        schema_path: str,
        channel_class_path: str = "",
        dry_run: bool = True,
        allowed_roots: list[str] | None = None,
    ) -> str:
        """L3: Clear channels from a UPoseSearchSchema (all channels if channel_class_path is empty) and finalize."""
        with guarded_write("AnimLocoPoseSearchTools.clear_schema_channels", allowed_roots, dry_run, schema_path) as guard:
            schema = unreal.load_asset(schema_path)
            if not schema:
                guard["force_rollback"] = True
                return envelope("AnimLocoPoseSearchTools.clear_schema_channels", {"error": f"Schema not found: {schema_path}"}, ok=False, asset=schema_path)
            channel_cls = None
            if channel_class_path:
                channel_cls = unreal.load_class(None, channel_class_path) or unreal.find_object(None, channel_class_path)
                if not channel_cls:
                    guard["force_rollback"] = True
                    return envelope("AnimLocoPoseSearchTools.clear_schema_channels", {"error": f"Channel class not found: {channel_class_path}"}, ok=False, asset=schema_path)
            removed = int(unreal.AnimBuildPoseSearchLibrary.clear_schema_channels(schema, channel_cls))
        return envelope(
            "AnimLocoPoseSearchTools.clear_schema_channels",
            {"schema": schema_path, "channel_class_path": channel_class_path, "removed": removed},
            ok=bool(guard["result"].get("ok", False)),
            asset=schema_path,
            guard=guard["result"],
        )

    @toolset_registry.tool_call
    @staticmethod
    def describe_database_animations(database_path: str) -> str:
        """L1: Return pipe-delimited animation entry descriptors from a UPoseSearchDatabase."""
        db = unreal.load_asset(database_path)
        if not db:
            return envelope("AnimLocoPoseSearchTools.describe_database_animations", {"error": f"Database not found: {database_path}"}, ok=False, asset=database_path)
        lines = [str(x) for x in unreal.AnimBuildPoseSearchLibrary.describe_database_animations(db)]
        return envelope(
            "AnimLocoPoseSearchTools.describe_database_animations",
            {"database": database_path, "count": len(lines), "entries": lines},
            asset=database_path,
        )
