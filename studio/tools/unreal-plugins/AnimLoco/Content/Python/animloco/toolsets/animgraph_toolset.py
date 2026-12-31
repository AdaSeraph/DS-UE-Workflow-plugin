"""T4: AnimLocoAnimGraphTools — L3/L4 AnimBlueprint Pose Flow DAG, BlueprintDumpTool CDO/StateMachine rule introspection, behavioral digest, linked layers, and guarded node operations."""
import json
import re
import toolset_registry
import unreal
from animloco.core import dump_diff
from animloco.toolsets._helpers import digest_graph_dump, envelope, guarded_write


@unreal.uclass()
class AnimLocoAnimGraphTools(unreal.ToolsetDefinition):
    """T4 (L3/L4): Dump AnimBlueprints & Blueprints (behavioral digest + BlueprintDumpTool full StateMachine boolean rules & CDO diff), trace Pose Flow DAG, list Linked Layers, and edit AnimGraph nodes."""

    @toolset_registry.tool_call
    @staticmethod
    def dump_anim_blueprint(
        abp_path: str,
        graph_filter: str = "*",
        detail: str = "summary",
        max_value_length: int = 800,
        offset: int = 0,
        max_chars: int = 120000
    ) -> str:
        """L3/L4: Dump an AnimBlueprint's graphs (AnimGraph, StateMachines, States, Transitions, Linked Layers, ThreadSafeUpdate Functions) without crashing on cycles or composite nodes.

        Args:
            abp_path: Content path to the AnimBlueprint (e.g. "/GASPALS/Blueprints/ABP_SandboxCharacter").
            graph_filter: Graph name or prefix filter (e.g. "AnimGraph*", "*Locomotion*", "*Update*", or "*" for all).
            detail: "summary" (compact behavioral digest preserving PropertyAccess paths & pin bindings) or "full" (paginated raw node dump).
            max_value_length: Max character length per property in full mode.
            offset: Character offset when paging through "full" mode dumps (default 0).
            max_chars: Maximum characters to return in "full" mode (default 120000).

        Returns:
            JSON string with total_nodes and either the behavioral digest or paginated full dump text (with truncated & next_offset metadata).
        """
        bp = unreal.load_asset(abp_path)
        if not bp:
            return envelope("AnimLocoAnimGraphTools.dump_anim_blueprint", {"error": f"Could not load asset: {abp_path}"}, ok=False)
        nodes = list(unreal.AnimBuildGraphLibrary.list_graph_nodes(bp))
        raw_text = "\n".join(unreal.AnimBuildGraphLibrary.describe_node(n, max_value_length) for n in nodes)
        if detail.lower() == "summary":
            digest = digest_graph_dump(raw_text, graph_filter)
            return envelope(
                "AnimLocoAnimGraphTools.dump_anim_blueprint",
                {"total_nodes_in_bp": len(nodes), "graph_filter": graph_filter, "digest": digest},
                asset=abp_path,
                detail="summary",
            )
        total_chars = len(raw_text)
        start = max(0, min(offset, total_chars))
        cap = max(2000, max_chars)
        chunk = raw_text[start:start + cap]
        truncated = (start + len(chunk)) < total_chars
        warns = [f"Raw dump paginated at {start + len(chunk)}/{total_chars} chars; pass offset={start + len(chunk)} for next page."] if truncated else None
        return envelope(
            "AnimLocoAnimGraphTools.dump_anim_blueprint",
            {
                "total_nodes_in_bp": len(nodes),
                "total_chars": total_chars,
                "offset": start,
                "returned_chars": len(chunk),
                "truncated": truncated,
                "next_offset": (start + len(chunk)) if truncated else -1,
                "raw_dump": chunk,
            },
            asset=abp_path,
            detail="full",
            warnings=warns,
        )

    @toolset_registry.tool_call
    @staticmethod
    def dump_blueprint_structured(
        asset_path: str,
        mode: str = "auto",
        section_filter: str = "",
        offset: int = 0,
        max_chars: int = 80000
    ) -> str:
        """L2/L3/L4: Run BlueprintDumpTool's read-only DumpAnimBP / DumpBP introspection and return paginated structured text in the standard AnimLoco envelope.

        Extracts:
        - For AnimBlueprints (DumpAnimBP): Pose chain tree with non-default hidden FAnimNode_* settings, every State Machine + nested sub-machines, exact boolean Transition Rule expressions (e.g. '!bHasMovementInput && Speed < 10'), AutoRule flags, Inertialization/Crossfade durations, and Linked Layer signatures.
        - For Character / Mover / Component / DataAsset Blueprints (DumpBP): C++ & SCS Component hierarchy, Class Defaults overrides vs Parent Class (CDO diff), Variables, and EventGraph / Function execution chains.

        Args:
            asset_path: Content path to any AnimBlueprint, Blueprint, DataAsset, Struct, or Enum.
            mode: "auto" (DumpAnimBP for AnimBlueprints, DumpBP otherwise), "animbp", or "bp" (pass "bp" on an AnimBlueprint to also get its Variables, CDO overrides, and EventGraph/Function K2 execution chains!).
            section_filter: Optional case-insensitive substring matching '=== Section Name ===' headers (e.g. "Class Defaults", "State Machine", "EventGraph", "Variables").
            offset: Character offset for pagination (default 0).
            max_chars: Max characters to return per call (default 80000).

        Returns:
            JSON envelope with sections list, pagination fields (total_chars, truncated, next_offset), and structured dump text.
        """
        raw = unreal.AnimBuildGraphLibrary.dump_with_blueprint_dump_tool_to_json(
            asset_path, mode, section_filter, int(offset), int(max_chars)
        )
        data = json.loads(raw)
        ok = bool(data.get("ok", False))
        warns = None
        if ok:
            dump_txt = data.get("dump") or ""
            # Extract structured CDO diff overrides when Class Defaults section is present
            cdo_diff: dict[str, str] = {}
            in_cdo = False
            cur_comp = "Self"
            for line in dump_txt.splitlines():
                stripped = line.strip()
                if stripped.startswith("=== ") and stripped.endswith(" ==="):
                    in_cdo = stripped.startswith("=== Class Defaults")
                    cur_comp = "Self"
                    continue
                if not in_cdo or not stripped:
                    continue
                if stripped.startswith("[") and stripped.endswith("]"):
                    cur_comp = stripped[1:-1].split(" ", 1)[0]
                elif " = " in stripped:
                    k, v = stripped.split(" = ", 1)
                    cdo_diff[f"{cur_comp}.{k.strip()}" if cur_comp != "Self" else k.strip()] = v.strip()
            if cdo_diff:
                data["class_defaults_cdo_diff"] = cdo_diff

            # Extract State Machine transition rules when AnimBP State Machine sections are present
            if "=== State Machine:" in dump_txt:
                parsed_anim = dump_diff.parse_anim_dump(dump_txt)
                sm_rules = []
                for sm_name, sm_data in (parsed_anim.get("machines") or {}).items():
                    for (frm, to), details in sorted((sm_data.get("transitions") or {}).items()):
                        for d in details:
                            sm_rules.append({"machine": sm_name, "from": frm, "to": to, "rule_and_blend": d})
                data["parsed_state_machine_rules"] = sm_rules

        if ok and data.get("truncated"):
            warns = [
                f"Output truncated at {data.get('offset', 0) + data.get('returned_chars', 0)}/{data.get('total_chars', 0)} chars; call again with offset={data.get('next_offset')} or narrow section_filter."
            ]
        return envelope(
            "AnimLocoAnimGraphTools.dump_blueprint_structured",
            data,
            ok=ok,
            asset=asset_path,
            detail="full",
            warnings=warns,
        )

    @toolset_registry.tool_call
    @staticmethod
    def trace_pose_path(abp_path: str, graph_name: str = "AnimGraph") -> str:
        """L3/L4: Trace the Pose Flow DAG backwards from OutputPose (penetrating UseCachedPose -> SaveCachedPose, owned StateMachine/BlendStack subgraphs, local LinkedAnimLayer graphs, and external LinkedAnimGraph AnimBlueprints) and verify Method §3.2 / §3.8 rules on true ancestor paths.

        Args:
            abp_path: Content path to the AnimBlueprint.
            graph_name: Target AnimGraph name (default "AnimGraph").

        Returns:
            JSON string with ASCII pose tree, penetrated_linked_abps, landmark depths, and true path-ancestor architecture_checks.
        """
        raw = unreal.AnimBuildGraphLibrary.trace_pose_path_to_json(abp_path, graph_name)
        data = json.loads(raw)
        return envelope("AnimLocoAnimGraphTools.trace_pose_path", data, ok=bool(data.get("ok", False)), asset=abp_path)

    @toolset_registry.tool_call
    @staticmethod
    def list_linked_layers(abp_path: str) -> str:
        """L4: List all LinkedAnimLayer and LinkedAnimGraph nodes inside an AnimBlueprint along with their Layer / Interface / InstanceClass bindings.

        Args:
            abp_path: Content path to the AnimBlueprint.

        Returns:
            JSON string listing every linked layer or linked anim graph node.
        """
        bp = unreal.load_asset(abp_path)
        if not bp:
            return envelope("AnimLocoAnimGraphTools.list_linked_layers", {"error": f"Could not load: {abp_path}"}, ok=False)
        nodes = list(unreal.AnimBuildGraphLibrary.list_graph_nodes(bp))
        linked = []
        for n in nodes:
            cls_name = n.get_class().get_name()
            if "LinkedAnimLayer" in cls_name or "LinkedAnimGraph" in cls_name:
                desc = unreal.AnimBuildGraphLibrary.describe_node(n, 1200)
                linked.append({"node_name": n.get_name(), "class": cls_name, "description": desc})
        return envelope("AnimLocoAnimGraphTools.list_linked_layers", {"count": len(linked), "linked_nodes": linked}, asset=abp_path)

    @toolset_registry.tool_call
    @staticmethod
    def dump_anim_layer_interface(ali_path: str) -> str:
        """L4: Dump an AnimLayerInterface asset (ALI_OverlayPose, ALI_OverlayBase, ALI_Overlay) and list all layer function graphs and their pose inputs/outputs.

        Args:
            ali_path: Content path to the AnimLayerInterface Blueprint.

        Returns:
            JSON string listing every layer function signature in the interface.
        """
        bp = unreal.load_asset(ali_path)
        if not bp:
            return envelope("AnimLocoAnimGraphTools.dump_anim_layer_interface", {"error": f"Could not load: {ali_path}"}, ok=False)
        nodes = list(unreal.AnimBuildGraphLibrary.list_graph_nodes(bp))
        layers = []
        for n in nodes:
            desc = unreal.AnimBuildGraphLibrary.describe_node(n, 600)
            layers.append({"node": n.get_name(), "class": n.get_class().get_name(), "description": desc})
        return envelope("AnimLocoAnimGraphTools.dump_anim_layer_interface", {"node_count": len(layers), "nodes": layers}, asset=ali_path)

    @toolset_registry.tool_call
    @staticmethod
    def set_always_dynamic_properties(
        abp_path: str,
        graph_name: str,
        node_id: str,
        property_names: list[str],
        dry_run: bool = True,
        allowed_roots: list[str] | None = None
    ) -> str:
        """L4: Guarded tool to mark properties of an AnimGraph node's runtime struct as AlwaysDynamic so C++ AnimInstances can update them at runtime.

        Args:
            abp_path: Content path to the AnimBlueprint.
            graph_name: Graph name (e.g. "AnimGraph").
            node_id: Node GUID or object name.
            property_names: List of FAnimNode struct property names to mark AlwaysDynamic.
            dry_run: If True (default), rolls back the transaction after verifying.
            allowed_roots: Allowed package roots (default ["/Game/_AnimBuild/"]).

        Returns:
            JSON string with status and write-guard report.
        """
        ok_set = False
        with guarded_write("AnimLocoAnimGraphTools.set_always_dynamic_properties", allowed_roots, dry_run, abp_path) as guard:
            bp = unreal.load_asset(abp_path)
            node = unreal.AnimBuildGraphLibrary.find_graph_node(bp, graph_name, node_id) if bp else None
            if not node:
                guard["force_rollback"] = True
                return envelope("AnimLocoAnimGraphTools.set_always_dynamic_properties", {"error": f"Node {node_id} not found in {graph_name}"}, ok=False)
            ok_set = bool(unreal.AnimBuildGraphLibrary.set_always_dynamic_properties(node, property_names))
        return envelope(
            "AnimLocoAnimGraphTools.set_always_dynamic_properties",
            {"node_id": node_id, "properties": property_names, "applied": ok_set},
            ok=ok_set and bool(guard["result"].get("ok", False)),
            asset=abp_path,
            guard=guard["result"],
        )

    @toolset_registry.tool_call
    @staticmethod
    def bind_pin_to_variable(
        abp_path: str,
        graph_name: str,
        node_id: str,
        pin_name: str,
        variable_name: str,
        dry_run: bool = True,
        allowed_roots: list[str] | None = None
    ) -> str:
        """L3/L4: Guarded tool to wire a member variable of the AnimBlueprint (or its native parent class) into a pin of an AnimGraph node (exposing the pin if hidden).

        Args:
            abp_path: Content path to the AnimBlueprint.
            graph_name: Graph name (e.g. "AnimGraph").
            node_id: Node GUID or object name.
            pin_name: Input pin name on the AnimGraph node (e.g. "PlayRate", "Alpha", "X").
            variable_name: Member variable name on the AnimBlueprint / AnimInstance.
            dry_run: If True (default), rolls back the transaction after verifying.
            allowed_roots: Allowed package roots (default ["/Game/_AnimBuild/"]).

        Returns:
            JSON string with link status and write-guard report.
        """
        err = ""
        with guarded_write("AnimLocoAnimGraphTools.bind_pin_to_variable", allowed_roots, dry_run, abp_path) as guard:
            bp = unreal.load_asset(abp_path)
            node = unreal.AnimBuildGraphLibrary.find_graph_node(bp, graph_name, node_id) if bp else None
            if not node:
                guard["force_rollback"] = True
                return envelope("AnimLocoAnimGraphTools.bind_pin_to_variable", {"error": f"Node {node_id} not found in {graph_name}"}, ok=False)
            err = str(unreal.AnimBuildGraphLibrary.bind_pin_to_variable(node, pin_name, variable_name))
            if err:
                guard["force_rollback"] = True
        return envelope(
            "AnimLocoAnimGraphTools.bind_pin_to_variable",
            {"node_id": node_id, "pin_name": pin_name, "variable_name": variable_name, "error": err},
            ok=(not err) and bool(guard["result"].get("ok", False)),
            asset=abp_path,
            guard=guard["result"],
        )

    @toolset_registry.tool_call
    @staticmethod
    def set_cached_pose_and_add_use(
        abp_path: str,
        graph_name: str,
        save_node_id: str,
        cache_name: str,
        add_use_x: int = 0,
        add_use_y: int = 0,
        dry_run: bool = True,
        allowed_roots: list[str] | None = None
    ) -> str:
        """L4: Guarded tool to name a SaveCachedPose node and spawn a linked UseCachedPose node in the same graph.

        Args:
            abp_path: Content path to the AnimBlueprint.
            graph_name: Graph name (default "AnimGraph").
            save_node_id: Node GUID or object name of the AnimGraphNode_SaveCachedPose.
            cache_name: Name to assign to the cached pose (e.g. "LocomotionCache").
            add_use_x: X position for the new UseCachedPose node.
            add_use_y: Y position for the new UseCachedPose node.
            dry_run: If True (default), rolls back the transaction after verifying.
            allowed_roots: Allowed package roots (default ["/Game/_AnimBuild/"]).

        Returns:
            JSON string with new UseCachedPose node GUID and write-guard report.
        """
        use_guid = ""
        with guarded_write("AnimLocoAnimGraphTools.set_cached_pose_and_add_use", allowed_roots, dry_run, abp_path) as guard:
            bp = unreal.load_asset(abp_path)
            save_node = unreal.AnimBuildGraphLibrary.find_graph_node(bp, graph_name, save_node_id) if bp else None
            if not save_node:
                guard["force_rollback"] = True
                return envelope("AnimLocoAnimGraphTools.set_cached_pose_and_add_use", {"error": f"SaveCachedPose node {save_node_id} not found"}, ok=False)
            unreal.AnimBuildGraphLibrary.set_cached_pose_name(save_node, cache_name)
            use_guid = str(unreal.AnimBuildGraphLibrary.add_use_cached_pose(save_node, add_use_x, add_use_y))
        return envelope(
            "AnimLocoAnimGraphTools.set_cached_pose_and_add_use",
            {"cache_name": cache_name, "use_cached_pose_guid": use_guid},
            ok=bool(use_guid) and bool(guard["result"].get("ok", False)),
            asset=abp_path,
            guard=guard["result"],
        )

    @toolset_registry.tool_call
    @staticmethod
    def set_control_rig_class_on_node(
        abp_path: str,
        graph_name: str,
        node_id: str,
        control_rig_class_path: str,
        dry_run: bool = True,
        allowed_roots: list[str] | None = None
    ) -> str:
        """L4: Encapsulates the UE 5.8 ControlRigAssetReference.BlueprintRigClass import_text workaround on an AnimGraphNode_ControlRig.

        Args:
            abp_path: Content path to the AnimBlueprint.
            graph_name: Graph name (default "AnimGraph").
            node_id: Node GUID or object name of the AnimGraphNode_ControlRig.
            control_rig_class_path: Generated class path of the ControlRigBlueprint (e.g. "/Game/Rigs/CR_MyRig.CR_MyRig_C").
            dry_run: If True (default), rolls back after verifying.
            allowed_roots: Allowed package roots (default ["/Game/_AnimBuild/"]).

        Returns:
            JSON string with result and write-guard report.
        """
        with guarded_write("AnimLocoAnimGraphTools.set_control_rig_class_on_node", allowed_roots, dry_run, abp_path) as guard:
            bp = unreal.load_asset(abp_path)
            node = unreal.AnimBuildGraphLibrary.find_graph_node(bp, graph_name, node_id) if bp else None
            if not node:
                guard["force_rollback"] = True
                return envelope("AnimLocoAnimGraphTools.set_control_rig_class_on_node", {"error": f"Node {node_id} not found"}, ok=False)
            node.modify()
            s = node.get_editor_property("node")
            s.import_text(f'(ControlRigAssetReference=(BlueprintRigClass="{control_rig_class_path}"))')
            node.set_editor_property("node", s)
            unreal.AnimBuildGraphLibrary.reconstruct_node(node)
        return envelope(
            "AnimLocoAnimGraphTools.set_control_rig_class_on_node",
            {"node_id": node_id, "control_rig_class_path": control_rig_class_path},
            ok=bool(guard["result"].get("ok", False)),
            asset=abp_path,
            guard=guard["result"],
        )

    @toolset_registry.tool_call
    @staticmethod
    def create_blend_space(
        package_path: str,
        asset_name: str,
        skeleton_path: str,
        axis_x_json: str,
        axis_y_json: str,
        samples_json: str,
        interpolation_time: float = 0.15,
        dry_run: bool = True,
        allowed_roots: list[str] | None = None
    ) -> str:
        """L1/L3: Guarded creation of a 1D or 2D BlendSpace asset (ALS locomotion cycles / lean additive blend spaces).

        Args:
            package_path: Content folder path (e.g. "/Game/_AnimBuild/MyALS").
            asset_name: BlendSpace asset name (e.g. "BS_WalkRun").
            skeleton_path: Content path to the USkeleton.
            axis_x_json: JSON dict '{"name": "Direction", "min": -180.0, "max": 180.0, "divisions": 4}'.
            axis_y_json: JSON dict '{"name": "Speed", "min": 0.0, "max": 500.0, "divisions": 4}' or '""' for 1D BlendSpace.
            samples_json: JSON list '[{"anim": "/Game/Anims/Walk_F", "x": 0.0, "y": 180.0}]'.
            interpolation_time: Axis smoothing time in seconds (default 0.15).
            dry_run: If True (default), rolls back the transaction and cleans up the transient package so subsequent dry_run=False commits succeed.
            allowed_roots: Allowed package roots (default ["/Game/_AnimBuild/"]).

        Returns:
            JSON string with created BlendSpace path and write-guard report.
        """
        ax = json.loads(axis_x_json)
        ay = json.loads(axis_y_json) if axis_y_json and axis_y_json.strip() not in ('""', "{}") else {}
        samples = json.loads(samples_json)
        created_path = ""
        target_bs = f"{package_path}/{asset_name}"
        with guarded_write("AnimLocoAnimGraphTools.create_blend_space", allowed_roots, dry_run, target_bs) as guard:
            skel = unreal.load_asset(skeleton_path)
            if not skel:
                guard["force_rollback"] = True
                return envelope("AnimLocoAnimGraphTools.create_blend_space", {"error": f"Skeleton not found: {skeleton_path}"}, ok=False)
            seqs, xs, ys = [], [], []
            for s in samples:
                a = unreal.load_asset(s["anim"])
                if isinstance(a, unreal.AnimSequence):
                    seqs.append(a)
                    xs.append(float(s.get("x", 0.0)))
                    ys.append(float(s.get("y", 0.0)))
            bs = unreal.AnimBuildGraphLibrary.create_blend_space(
                package_path, asset_name, skel,
                str(ax.get("name", "X")), float(ax.get("min", 0.0)), float(ax.get("max", 100.0)), int(ax.get("divisions", 4)),
                str(ay.get("name", "")), float(ay.get("min", 0.0)), float(ay.get("max", 100.0)), int(ay.get("divisions", 4)),
                seqs, xs, ys, float(interpolation_time),
            )
            if bs:
                created_path = bs.get_path_name()
            else:
                guard["force_rollback"] = True
        return envelope(
            "AnimLocoAnimGraphTools.create_blend_space",
            {"blend_space": created_path, "sample_count": len(samples)},
            ok=bool(created_path) and bool(guard["result"].get("ok", False)),
            asset=target_bs,
            guard=guard["result"],
        )

    @toolset_registry.tool_call
    @staticmethod
    def inspect_blend_space(blend_space_path: str) -> str:
        """L1/L3: Inspect a 1D or 2D BlendSpace asset (axes, min/max, grid divisions, interpolation times, and sample points with animation sequences).

        Args:
            blend_space_path: Content path to the UBlendSpace or UBlendSpace1D asset.

        Returns:
            JSON string with axis parameters and sample points.
        """
        bs = unreal.load_asset(blend_space_path)
        if not bs or not isinstance(bs, unreal.BlendSpace):
            return envelope("AnimLocoAnimGraphTools.inspect_blend_space", {"error": f"Not a BlendSpace: {blend_space_path}"}, ok=False)
        is_1d = isinstance(bs, unreal.BlendSpace1D)
        skel = bs.get_editor_property("skeleton")
        axes = []
        try:
            params = bs.get_editor_property("blend_parameters")
            for idx, p in enumerate(params):
                if is_1d and idx > 0:
                    break
                axes.append({
                    "axis": "X" if idx == 0 else "Y",
                    "display_name": str(p.get_editor_property("display_name")),
                    "min": float(p.get_editor_property("min")),
                    "max": float(p.get_editor_property("max")),
                    "grid_num": int(p.get_editor_property("grid_num")),
                })
        except Exception:
            pass
        samples_out = []
        try:
            for idx, s in enumerate(bs.get_editor_property("sample_data") or []):
                anim = s.get_editor_property("animation")
                val = s.get_editor_property("sample_value")
                samples_out.append({
                    "index": idx,
                    "animation": anim.get_path_name() if anim else None,
                    "x": round(float(val.x), 3),
                    "y": round(float(val.y), 3),
                    "rate_scale": round(float(s.get_editor_property("rate_scale")), 3),
                })
        except Exception:
            pass
        return envelope(
            "AnimLocoAnimGraphTools.inspect_blend_space",
            {
                "class": bs.get_class().get_name(),
                "is_1d": is_1d,
                "skeleton": skel.get_path_name() if skel else None,
                "axes": axes,
                "sample_count": len(samples_out),
                "samples": samples_out,
            },
            asset=blend_space_path,
        )

    @toolset_registry.tool_call
    @staticmethod
    def inspect_state_machines(abp_path: str, state_machine_filter: str = "*") -> str:
        """L3/L4: Extract all State Machines inside an AnimBlueprint with entry state, states, conduits, state aliases, and FULL boolean transition rule expressions (via BlueprintDumpTool when enabled).

        Args:
            abp_path: Content path to the AnimBlueprint.
            state_machine_filter: Optional substring or "*" to filter state machine names (default "*").

        Returns:
            JSON string mapping each state machine to its entry, states, conduits, aliases, and boolean rule transitions.
        """
        bp = unreal.load_asset(abp_path)
        if not bp:
            return envelope("AnimLocoAnimGraphTools.inspect_state_machines", {"error": f"Could not load: {abp_path}"}, ok=False)

        # Primary path: use BlueprintDumpTool's DumpAnimBP parser to capture full boolean transition rule expressions!
        bdt_raw = json.loads(
            unreal.AnimBuildGraphLibrary.dump_with_blueprint_dump_tool_to_json(abp_path, "animbp", "", 0, 600000)
        )
        if bdt_raw.get("ok") and bdt_raw.get("dump"):
            parsed = dump_diff.parse_anim_dump(bdt_raw["dump"])
            machines_out = {}
            for sm_name, sm_data in (parsed.get("machines") or {}).items():
                if state_machine_filter not in ("*", "") and state_machine_filter.lower() not in sm_name.lower():
                    continue
                trans_list = []
                for (frm, to), details in sorted((sm_data.get("transitions") or {}).items()):
                    for d in details:
                        trans_list.append({"from": frm, "to": to, "rule_and_blend": d})
                machines_out[sm_name] = {
                    "entry": sm_data.get("entry"),
                    "states": sm_data.get("States", []),
                    "conduits": sm_data.get("Conduits", []),
                    "state_aliases": sm_data.get("State Aliases", []),
                    "transition_count": len(trans_list),
                    "transitions": trans_list,
                }
            return envelope(
                "AnimLocoAnimGraphTools.inspect_state_machines",
                {
                    "source": "BlueprintDumpTool (with boolean rule expressions)",
                    "state_machine_count": len(machines_out),
                    "state_machines": machines_out,
                },
                asset=abp_path,
            )

        # Fallback path if BlueprintDumpTool is not loaded
        nodes = list(unreal.AnimBuildGraphLibrary.list_graph_nodes(bp))
        machines: dict[str, dict] = {}
        for n in nodes:
            desc = unreal.AnimBuildGraphLibrary.describe_node(n, 500)
            lines = desc.splitlines()
            if not lines:
                continue
            m = re.search(r"^NODE (\S+) \| class (\S+) \| graph (.*?) \| title (.*)$", lines[0])
            if not m:
                continue
            _, cls, g, title = m.groups()
            g_short = g.split(":", 1)[-1]
            if cls not in ("AnimStateNode", "AnimStateConduitNode", "AnimStateEntryNode", "AnimStateTransitionNode"):
                continue
            if state_machine_filter not in ("*", "") and state_machine_filter.lower() not in g_short.lower():
                continue
            sm = machines.setdefault(g_short, {"states": [], "conduits": [], "transitions": [], "entry": None})
            props = {l[7:].partition(" = ")[0]: l[7:].partition(" = ")[2] for l in lines[1:] if l.startswith("  PROP ")}
            pins = [l[6:] for l in lines[1:] if l.startswith("  PIN ")]
            if cls == "AnimStateEntryNode":
                outs = [p.split("->", 1)[1].strip() for p in pins if p.startswith("out") and "->" in p]
                sm["entry"] = outs
            elif cls == "AnimStateNode":
                outs = [p.split("->", 1)[1].strip() for p in pins if p.startswith("out") and "->" in p]
                sm["states"].append({"state": title, "outgoing": outs})
            elif cls == "AnimStateConduitNode":
                outs = [p.split("->", 1)[1].strip() for p in pins if p.startswith("out") and "->" in p]
                sm["conduits"].append({"conduit": title, "outgoing": outs})
            elif cls == "AnimStateTransitionNode":
                sm["transitions"].append({
                    "transition": title,
                    "crossfade_duration": props.get("CrossfadeDuration", "0.2"),
                    "blend_mode": props.get("BlendMode", ""),
                    "logic_type": props.get("LogicType", ""),
                    "priority": props.get("PriorityOrder", "1"),
                    "auto_rule": props.get("bAutomaticRuleBasedOnSequencePlayerInState", "False"),
                    "bidirectional": props.get("Bidirectional", "False"),
                })
        return envelope(
            "AnimLocoAnimGraphTools.inspect_state_machines",
            {
                "source": "AnimBuildGraphLibrary fallback (enable BlueprintDumpTool for boolean rule expressions)",
                "state_machine_count": len(machines),
                "state_machines": machines,
            },
            asset=abp_path,
            warnings=["BlueprintDumpTool console command DumpAnimBP was unavailable; transition boolean rule expressions omitted."],
        )

    @toolset_registry.tool_call
    @staticmethod
    def describe_pins(blueprint_path: str, graph_name: str, node_id: str) -> str:
        """L1: Return detailed pin descriptors (direction, type, default, links) for a node via AnimBuildGraphLibrary::DescribePins."""
        bp = unreal.load_asset(blueprint_path)
        if not bp:
            return envelope("AnimLocoAnimGraphTools.describe_pins", {"error": f"Blueprint not found: {blueprint_path}"}, ok=False, asset=blueprint_path)
        node = unreal.AnimBuildGraphLibrary.find_graph_node(bp, graph_name, node_id)
        if not node:
            return envelope(
                "AnimLocoAnimGraphTools.describe_pins",
                {"error": f"Node '{node_id}' not found in graph '{graph_name}'"},
                ok=False,
                asset=blueprint_path,
            )
        pins = [str(x) for x in unreal.AnimBuildGraphLibrary.describe_pins(node)]
        return envelope(
            "AnimLocoAnimGraphTools.describe_pins",
            {"blueprint": blueprint_path, "graph": graph_name, "node_id": node_id, "pin_count": len(pins), "pins": pins},
            asset=blueprint_path,
        )
