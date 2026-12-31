"""T7: AnimLocoVerifyTools — L6 Verification (Compilation report, PIE recording judgment, PIE key injection, Structural Golden Diff, and 7-Layer Health Audit)."""
import json
import math
import os
import toolset_registry
import unreal
from animloco.core import dump_diff, pie_test
from animloco.toolsets._helpers import envelope


def _parse_dsl_sections(text: str) -> tuple[dict[str, str], list[str]]:
    """Splits a _distill/*/dsl/*.txt file into {section_name: body_text} and lists empty AnimGraph sections."""
    sections: dict[str, list[str]] = {}
    cur = None
    for line in text.splitlines():
        if line.startswith("## "):
            cur = line[3:].strip()
            sections.setdefault(cur, [])
        elif cur is not None:
            sections[cur].append(line)
    out = {k: "\n".join(v).strip() for k, v in sections.items()}
    empty_anim_sections = [
        k for k, body in out.items()
        if (k == "AnimGraph" or k.startswith("AnimGraph.")) and not body
    ]
    return out, empty_anim_sections


@unreal.uclass()
class AnimLocoVerifyTools(unreal.ToolsetDefinition):
    """T7 (L6): Compile blueprints with structured error reports, inject keys in PIE, re-judge PIE bone track recordings (gait, foot slide, continuity), diff against golden dumps, and audit 7-layer project health."""

    @toolset_registry.tool_call
    @staticmethod
    def compile_and_report(asset_paths: list[str]) -> str:
        """L6: Compile one or more Blueprints / AnimBlueprints / ChooserTables and return a structured error & warning report.

        Args:
            asset_paths: List of content paths to compile.

        Returns:
            JSON string with per-asset compilation status, error count, warning count, and compiler messages.
        """
        reports = []
        all_ok = True
        for p in asset_paths:
            asset = unreal.load_asset(p)
            if not asset:
                reports.append({"asset": p, "ok": False, "error": "Asset not found"})
                all_ok = False
                continue
            cls_name = asset.get_class().get_name()
            if cls_name == "ChooserTable":
                lines = [str(x) for x in unreal.AnimBuildChooserLibrary.compile_chooser(asset)]
                bad = [l for l in lines if "NOT COMPILED" in l]
                ok = len(bad) == 0
                if not ok:
                    all_ok = False
                reports.append({"asset": p, "class": cls_name, "ok": ok, "bindings": lines, "uncompiled": bad})
            else:
                raw = unreal.AnimBuildGraphLibrary.compile_blueprint_with_report_to_json(p)
                rep = json.loads(raw)
                if not rep.get("ok", False):
                    all_ok = False
                reports.append(rep)
        return envelope(
            "AnimLocoVerifyTools.compile_and_report",
            {"verdict": "DONE" if all_ok else "NOT DONE", "reports": reports},
            ok=all_ok,
        )

    @toolset_registry.tool_call
    @staticmethod
    def simulate_pie_input(key_name: str, event_type: str = "Pressed", amount: float = 1.0) -> str:
        """L6: Feed a simulated key or gamepad event directly into the active PIE world's PlayerController (uses C++ UAnimBuildInputTestLibrary::SimulateKey).

        Args:
            key_name: UE EKeys name ("W", "A", "S", "D", "SpaceBar", "LeftShift", "LeftAlt", "C", "LeftMouseButton", "MouseX", "Gamepad_LeftY", etc.).
            event_type: "Pressed", "Released", or "Axis".
            amount: Axis value or delta for "Axis" events (default 1.0).

        Returns:
            JSON string indicating whether an active PIE PlayerController handled the input event.
        """
        pie_worlds = unreal.EditorLevelLibrary.get_pie_worlds(False)
        if not pie_worlds:
            return envelope("AnimLocoVerifyTools.simulate_pie_input", {"error": "No active PIE world running"}, ok=False)
        pc = unreal.GameplayStatics.get_player_controller(pie_worlds[0], 0)
        if not pc:
            return envelope("AnimLocoVerifyTools.simulate_pie_input", {"error": "No PlayerController in PIE world"}, ok=False)
        handled = bool(unreal.AnimBuildInputTestLibrary.simulate_key(pc, key_name, event_type, float(amount)))
        return envelope(
            "AnimLocoVerifyTools.simulate_pie_input",
            {"key": key_name, "event": event_type, "amount": amount, "handled": handled},
            ok=handled,
        )

    @toolset_registry.tool_call
    @staticmethod
    def judge_pie_recording(
        track_json_path: str,
        profile_json_path: str = "",
        check_continuity: bool = True
    ) -> str:
        """L6: Re-score a recorded PIE bone trajectory JSON (*_pie_track.json) using calibrated gait, foot-plant, and continuity metrics (Method §3.8).

        Args:
            track_json_path: Absolute filesystem path to a *_pie_track.json recording (e.g. under D:/AnmationBP/_distill/pie/...).
            profile_json_path: Optional path to profiles.json (if omitted, reads the profile embedded in or adjacent to the recording).
            check_continuity: If True, checks pelvis drift against capsule, 5-frame snap-backs, hip-line heading jumps, and foot teleports.

        Returns:
            JSON string with verdict ("DONE" / "NOT DONE"), per-foot planted/swinging percentages, continuity counts, and reasons.
        """
        if not os.path.isfile(track_json_path):
            return envelope("AnimLocoVerifyTools.judge_pie_recording", {"error": f"File not found: {track_json_path}"}, ok=False)
        with open(track_json_path, "r", encoding="utf-8") as f:
            raw_rec = json.load(f)
        rec = raw_rec if isinstance(raw_rec, list) else (raw_rec.get("frames") or [])
        prof = raw_rec.get("profile") if isinstance(raw_rec, dict) else None
        if not prof and profile_json_path and os.path.isfile(profile_json_path):
            with open(profile_json_path, "r", encoding="utf-8") as pf:
                p_data = json.load(pf)
                profs = p_data.get("profiles") or [p_data]
                prof = profs[0] if profs else None
        if not prof:
            first_row = rec[0] if rec else {}
            bones = [k for k, v in first_row.items() if isinstance(v, list) and len(v) == 3 and k not in ("pawn", "cam", "mesh", "root_cs")]
            feet = sorted([b for b in bones if "foot" in b.lower() and "ik" not in b.lower()])
            thighs = sorted([b for b in bones if "thigh" in b.lower()])
            clavicles = sorted([b for b in bones if "clavicle" in b.lower() or "upperarm" in b.lower()])
            pel = next((b for b in bones if "pelvis" in b.lower() or "hips" in b.lower()), "pelvis")
            chains = []
            for f in feet:
                side = "L" if "_l" in f.lower() else "R"
                th = next((t for t in thighs if f"_{side.lower()}" in t.lower()), f)
                chains.append({"role": "leg", "side": side, "start": th, "end": f, "tip": f, "bones": [th, f]})
            for c in clavicles:
                side = "L" if "_l" in c.lower() else "R"
                chains.append({"role": "arm", "side": side, "start": c, "end": c, "tip": c, "bones": [c]})
            prof = {
                "height": 180.0,
                "pelvis_height": 90.0,
                "pelvis": pel,
                "foot_sets": [{"feet": feet, "tips": feet, "phase_offset": 0.0}],
                "chains": chains,
            }
        feet = [f for fs in prof.get("foot_sets", []) for f in fs.get("feet", [])]
        pel = prof.get("pelvis", "pelvis")
        first_row = rec[0] if rec else {}
        ref_reach = {
            f: (math.dist(first_row[f], first_row[pel]) if f in first_row and pel in first_row else 85.0)
            for f in feet
        }
        gait_ok, gait_obs = pie_test.judge(rec, prof, ref_reach)
        slide_ok, slide_obs = pie_test.judge_slide(rec, prof)
        cont_ok, cont_obs = (True, [])
        if check_continuity:
            cont_ok, cont_obs = pie_test.judge_continuity(rec, prof)
        ok = bool(gait_ok and slide_ok and cont_ok)
        verdict_data = {
            "pass": ok,
            "gait_ok": gait_ok,
            "slide_ok": slide_ok,
            "continuity_ok": cont_ok,
            "observations": gait_obs + slide_obs + cont_obs,
        }
        return envelope(
            "AnimLocoVerifyTools.judge_pie_recording",
            {"verdict": "DONE" if ok else "NOT DONE", "passed": ok, "track_file": track_json_path, "metrics": verdict_data},
            ok=True,
        )

    @toolset_registry.tool_call
    @staticmethod
    def diff_against_distill_golden(
        asset_path: str,
        distill_project_dir: str = ""
    ) -> str:
        """L6: Structural diff of a live AnimBlueprint, Blueprint, or ChooserTable against a golden snapshot using dump_diff.

        Supports three golden formats:
        1. ChooserTable JSON (studio.chooser-dump/1): runs DumpChooserToJson + dump_diff.diff_chooser.
        2. BlueprintDumpTool dump ('=== AnimBP: ...' / '=== Blueprint: ...'): runs DumpAnimBP/DumpBP + dump_diff.diff_anim (checks variables, state machines, boolean transition rules, and pose-chain node multisets).
        3. Legacy _distill/<Project>/dsl/*.txt: checks graph sets and flags 'PARTIAL' whenever legacy AnimGraph sections have empty bodies.

        Args:
            asset_path: Content path to the AnimBlueprint, Blueprint, or ChooserTable.
            distill_project_dir: Direct path to a golden .txt/.json file OR path to a snapshot directory (defaults to ANIMLOCO_GOLDEN_DIR env var if omitted).

        Returns:
            JSON string reporting diff_mode, structural diff_lines, missing/extra graphs, and honest verdict ("DONE" / "PARTIAL" / "DIFF_FOUND").
        """
        base_dir = (distill_project_dir or os.environ.get("ANIMLOCO_GOLDEN_DIR", "")).strip()
        if not base_dir:
            return envelope(
                "AnimLocoVerifyTools.diff_against_distill_golden",
                {"error": "distill_project_dir is required (pass a golden file or directory, or set ANIMLOCO_GOLDEN_DIR)"},
                ok=False,
                asset=asset_path,
            )

        asset = unreal.load_asset(asset_path)
        if not asset:
            return envelope("AnimLocoVerifyTools.diff_against_distill_golden", {"error": f"Could not load asset: {asset_path}"}, ok=False)

        pkg = asset_path.split(".")[0].strip("/")
        short_name = pkg.rsplit("/", 1)[-1]

        # Resolve golden file path
        golden_file = ""
        if os.path.isfile(base_dir):
            golden_file = base_dir
        else:
            candidates = [
                os.path.join(base_dir, f"{short_name}_Dump.txt"),
                os.path.join(base_dir, "dumps", f"{short_name}_Dump.txt"),
                os.path.join(base_dir, f"{short_name}.json"),
                os.path.join(base_dir, "choosers", f"{short_name}.json"),
                os.path.join(base_dir, "dsl", pkg.replace("/", "__") + ".txt"),
            ]
            for cand in candidates:
                if os.path.isfile(cand):
                    golden_file = cand
                    break

        cls_name = asset.get_class().get_name()

        # Case 1: UChooserTable -> dump_diff.diff_chooser
        if cls_name == "ChooserTable":
            if not golden_file or not golden_file.lower().endswith(".json"):
                return envelope(
                    "AnimLocoVerifyTools.diff_against_distill_golden",
                    {"error": f"No golden Chooser JSON snapshot found for {asset_path} under '{base_dir}'"},
                    ok=False,
                    asset=asset_path,
                )
            with open(golden_file, "r", encoding="utf-8") as f:
                expected_json = json.load(f)
            live_json = json.loads(unreal.AnimBuildChooserLibrary.dump_chooser_to_json(asset_path, True, 1000))
            diff_lines: list[str] = []
            dump_diff.diff_chooser(expected_json, live_json, diff_lines.append)
            matched = len(diff_lines) == 0
            return envelope(
                "AnimLocoVerifyTools.diff_against_distill_golden",
                {
                    "diff_mode": "chooser_json_structural",
                    "verdict": "DONE" if matched else "DIFF_FOUND",
                    "golden_file": golden_file,
                    "diff_count": len(diff_lines),
                    "diff_lines": diff_lines[:200],
                },
                ok=matched,
                asset=asset_path,
            )

        if not golden_file:
            return envelope(
                "AnimLocoVerifyTools.diff_against_distill_golden",
                {"error": f"Golden file not found for {asset_path} under {base_dir}"},
                ok=False,
                asset=asset_path,
            )

        with open(golden_file, "r", encoding="utf-8") as f:
            golden_text = f.read()

        # Case 2: Full BlueprintDumpTool golden dump -> dump_diff.diff_anim
        if "=== AnimBP:" in golden_text or "=== Blueprint:" in golden_text:
            bdt_live = json.loads(
                unreal.AnimBuildGraphLibrary.dump_with_blueprint_dump_tool_to_json(asset_path, "auto", "", 0, 800000)
            )
            if not bdt_live.get("ok"):
                return envelope("AnimLocoVerifyTools.diff_against_distill_golden", bdt_live, ok=False, asset=asset_path)
            expected_parsed = dump_diff.parse_anim_dump(golden_text)
            actual_parsed = dump_diff.parse_anim_dump(bdt_live.get("dump", ""))
            diff_lines = []
            dump_diff.diff_anim(expected_parsed, actual_parsed, diff_lines.append)
            matched = len(diff_lines) == 0
            return envelope(
                "AnimLocoVerifyTools.diff_against_distill_golden",
                {
                    "diff_mode": "blueprint_dump_tool_structural",
                    "verdict": "DONE" if matched else "DIFF_FOUND",
                    "golden_file": golden_file,
                    "diff_count": len(diff_lines),
                    "diff_lines": diff_lines[:200],
                },
                ok=matched,
                asset=asset_path,
            )

        # Case 3: Legacy _distill/*/dsl/*.txt (from Epic read_graph_dsl, where AnimGraph bodies are empty!)
        dsl_sections, empty_anim_sections = _parse_dsl_sections(golden_text)
        golden_graphs = sorted(dsl_sections.keys())

        nodes = list(unreal.AnimBuildGraphLibrary.list_graph_nodes(asset))
        live_graphs_raw = set()
        for n in nodes:
            header = unreal.AnimBuildGraphLibrary.describe_node(n, 60).splitlines()[0]
            if " | graph " in header and " | title " in header:
                live_graphs_raw.add(header.split(" | graph ")[1].split(" | title ")[0])
        live_graphs = sorted({g.split(":", 1)[-1] for g in live_graphs_raw})

        missing_in_live = sorted(set(golden_graphs) - set(live_graphs))
        extra_in_live = sorted(set(live_graphs) - set(golden_graphs))
        has_graph_diff = len(missing_in_live) > 0 or len(extra_in_live) > 0
        is_partial = len(empty_anim_sections) > 0

        warns = []
        if is_partial:
            warns.append(
                f"Legacy DSL golden file has {len(empty_anim_sections)} empty AnimGraph section(s) (read_graph_dsl limitation). Re-capture golden with dump_blueprint_structured for full node/rule structural diffing."
            )

        if has_graph_diff:
            verdict = "DIFF_FOUND"
            ok = False
        elif is_partial:
            verdict = "PARTIAL"
            ok = True
        else:
            verdict = "DONE"
            ok = True

        return envelope(
            "AnimLocoVerifyTools.diff_against_distill_golden",
            {
                "diff_mode": "legacy_dsl_graph_headers",
                "verdict": verdict,
                "golden_file": golden_file,
                "golden_section_count": len(golden_graphs),
                "empty_animgraph_sections_in_golden": len(empty_anim_sections),
                "live_graph_count": len(live_graphs),
                "live_node_count": len(nodes),
                "missing_in_live": missing_in_live,
                "extra_in_live": extra_in_live,
            },
            ok=ok,
            asset=asset_path,
            warnings=warns or None,
        )

    @toolset_registry.tool_call
    @staticmethod
    def audit_project_health(roots: list[str] | None = None) -> str:
        """L0-L6: One-call comprehensive 7-layer animation architecture health audit across the open project.

        Checks:
          1. T0 Architecture detection & L2->L3 enum contract (UserDefinedEnums + native C++ enums).
          2. L2 Character displacement ownership (CMC vs Mover) & measured movement parameters.
          3. L3 Chooser binding compilation across all column types.
          4. L4 Main AnimBlueprint Pose Flow DAG & true ancestor-path Method §3.2 / §3.8 rules.
          5. L4 Overlay Pose leg/pelvis isolation check across project Pose_* clips (Method §3.3).
          6. Server-side dirty package audit outside /Game/_AnimBuild/.

        Args:
            roots: Optional content roots to scan.

        Returns:
            JSON string with overall verdict ("DONE" / "WARN" / "FAIL"), aggregated issues list, and per-layer health checks.
        """
        from animloco.toolsets.project_toolset import AnimLocoProjectTools
        from animloco.toolsets.movement_toolset import AnimLocoMovementTools
        from animloco.toolsets.animgraph_toolset import AnimLocoAnimGraphTools
        from animloco.toolsets.layering_toolset import AnimLocoLayeringTools

        arch = json.loads(AnimLocoProjectTools.detect_architecture(roots)).get("data", {})
        census = json.loads(AnimLocoProjectTools.asset_census(roots)).get("data", {})
        contract = json.loads(AnimLocoProjectTools.get_state_contract(roots)).get("data", {})

        entry = arch.get("entry_assets") or {}
        chars = [c for c in (entry.get("characters") or []) if not c.startswith("/Game/_AnimBuild")]
        abps = [a for a in (entry.get("main_abps") or []) if not a.startswith("/Game/_AnimBuild")]
        choosers = [c for c in (entry.get("choosers") or []) if not c.startswith("/Game/_AnimBuild")]

        issues: list[str] = []
        hard_fail = False

        mov_summary = None
        if chars:
            m_data = json.loads(AnimLocoMovementTools.inspect_character_movement(chars[0])).get("data", {})
            cmc_dict = m_data.get("cmc") or m_data.get("cmc_properties") or {}
            mover_dict = m_data.get("mover") or {}
            mov_summary = {
                "character": chars[0],
                "displacement_owner": m_data.get("displacement_owner"),
                "has_cmc": m_data.get("has_cmc", False),
                "has_mover": m_data.get("has_mover", False),
                "max_walk_speed": cmc_dict.get("MaxWalkSpeed"),
                "mover_starting_mode": mover_dict.get("starting_movement_mode") if mover_dict else None,
            }

        abp_checks = []
        for abp in abps[:5]:
            tr = json.loads(AnimLocoAnimGraphTools.trace_pose_path(abp, "AnimGraph")).get("data", {})
            if tr.get("ok"):
                checks = tr.get("architecture_checks", [])
                for chk in checks:
                    if str(chk).startswith("WARN"):
                        issues.append(f"{abp}: {chk}")
                abp_checks.append({
                    "abp": abp,
                    "visited_pose_nodes": tr.get("visited_pose_nodes"),
                    "penetrated_linked_abps": tr.get("penetrated_linked_abps", []),
                    "architecture_checks": checks,
                })

        chooser_checks = []
        for cht in choosers[:10]:
            asset = unreal.load_asset(cht)
            if asset:
                lines = [str(x) for x in unreal.AnimBuildChooserLibrary.compile_chooser(asset)]
                uncompiled = [l for l in lines if "NOT COMPILED" in l]
                if uncompiled:
                    hard_fail = True
                    issues.append(f"Chooser {cht} has {len(uncompiled)} uncompiled column binding(s)")
                chooser_checks.append({
                    "chooser": cht,
                    "binding_count": len(lines),
                    "all_compiled": len(uncompiled) == 0,
                    "uncompiled": uncompiled,
                })

        ov_data = json.loads(AnimLocoLayeringTools.list_overlay_states(roots)).get("data", {})
        ov_poses = [p for p in (ov_data.get("overlay_pose_sequences") or []) if "/Pose_" in p or p.endswith("Pose")][:100]
        leg_iso = None
        if ov_poses:
            leg_iso = json.loads(AnimLocoLayeringTools.check_leg_isolation(ov_poses)).get("data", {})
            if leg_iso.get("verdict") != "DONE":
                failed_cnt = sum(1 for r in (leg_iso.get("results") or []) if r.get("status") != "PASS")
                issues.append(f"Overlay leg/pelvis isolation: {failed_cnt}/{len(ov_poses)} Pose_* sequence(s) flagged")

        dirty_outside = [
            str(p)
            for p in unreal.AnimLocoGuardLibrary.get_dirty_packages()
            if not str(p).startswith("/Game/_AnimBuild/")
        ]
        if dirty_outside:
            issues.append(f"{len(dirty_outside)} dirty package(s) outside /Game/_AnimBuild/")

        verdict = "FAIL" if hard_fail else ("WARN" if issues else "DONE")
        return envelope(
            "AnimLocoVerifyTools.audit_project_health",
            {
                "verdict": verdict,
                "issues": issues,
                "primary_architecture": arch.get("primary_architecture"),
                "detected_families": arch.get("detected_families"),
                "state_contract_summary": {
                    "user_defined_enum_count": len(contract.get("user_defined_enums") or {}),
                    "native_cpp_enum_count": len(contract.get("native_cpp_enums") or {}),
                },
                "l2_movement_summary": mov_summary,
                "l3_chooser_compile_checks": chooser_checks,
                "l4_animgraph_pose_flow_checks": abp_checks,
                "l4_overlay_leg_isolation_sample": leg_iso,
                "dirty_packages_outside_animbuild": dirty_outside,
                "asset_counts": {
                    "skeletons": len((census.get("L0_skeletons_and_meshes") or {}).get("Skeleton") or []),
                    "anim_sequences": (census.get("L1_animation_clips") or {}).get("AnimSequence_count", 0),
                    "blend_spaces": len((census.get("L1_animation_clips") or {}).get("BlendSpace") or [])
                    + len((census.get("L1_animation_clips") or {}).get("BlendSpace1D") or []),
                    "choosers": len((census.get("L3_choosers_and_posesearch") or {}).get("ChooserTable") or []),
                    "pose_search_databases": len((census.get("L3_choosers_and_posesearch") or {}).get("PoseSearchDatabase") or []),
                    "anim_blueprints": len((census.get("L4_anim_blueprints_and_rigs") or {}).get("AnimBlueprint") or []),
                    "montages": len((census.get("L5_montages_and_actions") or {}).get("AnimMontage") or []),
                },
            },
            ok=(verdict != "FAIL"),
            warnings=issues or None,
        )

    @toolset_registry.tool_call
    @staticmethod
    def audit_zero_crutches(generated_root: str = "/Game/_AnimBuild") -> str:
        """T7 Hard Gate: Assert zero private AnimBuild runtime parents and zero AnimGraphNode_AnimBuild* nodes under /Game/_AnimBuild/**."""
        from animloco.core import gate_audit
        from animloco.toolsets._helpers import get_ready_asset_registry

        ar = get_ready_asset_registry()
        root = generated_root.rstrip("/")
        checked = []
        violations = []
        for ad in ar.get_assets_by_path(root, recursive=True):
            cls_name = str(ad.asset_class_path.asset_name)
            if cls_name not in ("Blueprint", "AnimBlueprint", "WidgetBlueprint", "EditorUtilityWidgetBlueprint"):
                continue
            pkg = f"{ad.package_name}.{ad.asset_name}"
            bp = unreal.load_asset(pkg)
            if not bp:
                continue
            parent_name = ""
            try:
                pcls = bp.get_editor_property("parent_class")
                parent_name = pcls.get_path_name() if pcls else ""
            except Exception:
                parent_name = str(ad.get_tag_value("ParentClass") or "")
            node_classes = []
            try:
                node_classes = sorted({str(n.get_class().get_name()) for n in unreal.AnimBuildGraphLibrary.list_graph_nodes(bp)})
            except Exception:
                pass
            rec = gate_audit.audit_generated_blueprint_record({
                "asset": str(ad.package_name),
                "parent_class": parent_name,
                "node_classes": node_classes,
            })
            checked.append(rec)
            if rec["status"] == "FAIL":
                violations.append(rec)

        passed = len(violations) == 0
        return envelope(
            "AnimLocoVerifyTools.audit_zero_crutches",
            {
                "status": "PASS" if passed else "FAIL",
                "checked_count": len(checked),
                "violation_count": len(violations),
                "violations": violations,
            },
            ok=passed,
            asset=root,
        )

    @toolset_registry.tool_call
    @staticmethod
    def compile_all_project_blueprints(roots: list[str] | None = None) -> str:
        """T7 Hard Gate: Force-load and compile every Blueprint / AnimBlueprint / WidgetBlueprint across all mounted project roots."""
        from animloco.toolsets._helpers import get_ready_asset_registry

        ar = get_ready_asset_registry()
        bp_classes = ("Blueprint", "AnimBlueprint", "WidgetBlueprint", "EditorUtilityWidgetBlueprint")
        if roots:
            scan_roots = list(roots)
        else:
            excluded = {"Engine", "Script", "Temp", "Memory", "Developer", "Interchange"}
            discovered: set[str] = {"/Game"}
            try:
                for sub in ar.get_sub_paths("/", False) or []:
                    mount = str(sub).strip("/")
                    if mount and mount not in excluded:
                        discovered.add(f"/{mount}")
            except Exception:
                pass
            scan_roots = sorted(discovered)
        error_blueprints = []
        compiled_count = 0
        seen = set()

        for root in scan_roots:
            for ad in ar.get_assets_by_path(root, recursive=True):
                cls_name = str(ad.asset_class_path.asset_name)
                if cls_name not in bp_classes:
                    continue
                obj_path = f"{ad.package_name}.{ad.asset_name}"
                if obj_path in seen:
                    continue
                seen.add(obj_path)
                compiled_count += 1
                try:
                    raw = unreal.AnimBuildGraphLibrary.compile_blueprint_with_report_to_json(obj_path)
                    rep = json.loads(raw)
                    if not rep.get("ok", False):
                        error_blueprints.append({"asset": obj_path, "class": cls_name, "report": rep})
                except Exception as exc:
                    error_blueprints.append({"asset": obj_path, "class": cls_name, "error": str(exc)})

        passed = len(error_blueprints) == 0
        return envelope(
            "AnimLocoVerifyTools.compile_all_project_blueprints",
            {
                "status": "PASS" if passed else "FAIL",
                "roots": scan_roots,
                "compiled_count": compiled_count,
                "error_count": len(error_blueprints),
                "error_blueprints": error_blueprints,
            },
            ok=passed,
        )

    @toolset_registry.tool_call
    @staticmethod
    def audit_dependency_firewall(generated_root: str = "/Game/_AnimBuild") -> str:
        """T7 Hard Gate: Recursive AssetRegistry audit proving 0 references from /Game/_AnimBuild/** to source Blueprint/Chooser/PSD/BlendSpace assets."""
        from animloco.core import gate_audit
        from animloco.toolsets._helpers import get_ready_asset_registry

        ar = get_ready_asset_registry()
        root = generated_root.rstrip("/")
        opts = unreal.AssetRegistryDependencyOptions()
        opts.set_editor_property("include_soft_package_references", True)
        opts.set_editor_property("include_hard_package_references", True)

        edges = []
        visited = set()
        queue = [str(ad.package_name) for ad in ar.get_assets_by_path(root, recursive=True)]
        while queue:
            pkg = queue.pop(0)
            if pkg in visited:
                continue
            visited.add(pkg)
            deps = ar.get_dependencies(pkg, opts) or []
            for d in deps:
                dep_pkg = str(d)
                if dep_pkg.startswith("/Script/") or dep_pkg.startswith("/Engine/"):
                    continue
                dep_assets = ar.get_assets_by_package_name(dep_pkg) or []
                dep_cls = str(dep_assets[0].asset_class_path.asset_name) if dep_assets else ""
                edges.append({"source": pkg, "dependency": dep_pkg, "dependency_class": dep_cls})
                if dep_pkg.startswith(root + "/") and dep_pkg not in visited:
                    queue.append(dep_pkg)

        result = gate_audit.audit_dependency_firewall(edges, generated_root=root + "/")
        passed = result["status"] == "PASS"
        return envelope("AnimLocoVerifyTools.audit_dependency_firewall", result, ok=passed, asset=root)

    @toolset_registry.tool_call
    @staticmethod
    def audit_cold_boot_log(log_path: str) -> str:
        """T7 Hard Gate: Scan a UE Editor Saved/Logs/*.log file for zero LoadErrors, zero Blueprint compile failures, and zero LogBlueprint: Error lines."""
        from animloco.core import gate_audit

        if not os.path.isfile(log_path):
            return envelope("AnimLocoVerifyTools.audit_cold_boot_log", {"status": "UNTESTED", "error": f"Log file not found: {log_path}"}, ok=False)
        with open(log_path, "r", encoding="utf-8", errors="replace") as f:
            text = f.read()
        result = gate_audit.audit_cold_boot_log(text)
        return envelope("AnimLocoVerifyTools.audit_cold_boot_log", result, ok=(result["status"] == "PASS"), asset=log_path)

    @toolset_registry.tool_call
    @staticmethod
    def simulate_mouse_delta(delta_x: float, delta_y: float, player_index: int = 0) -> str:
        """T7: Inject MouseX / MouseY axis deltas into the active PIE PlayerController via AnimBuildInputTestLibrary."""
        pie_worlds = list(unreal.EditorLevelLibrary.get_pie_worlds(False) or [])
        if not pie_worlds:
            return envelope("AnimLocoVerifyTools.simulate_mouse_delta", {"error": "No active PIE world"}, ok=False)
        pc = unreal.GameplayStatics.get_player_controller(pie_worlds[0], int(player_index))
        if not pc:
            return envelope("AnimLocoVerifyTools.simulate_mouse_delta", {"error": f"PlayerController[{player_index}] not found"}, ok=False)
        ok = bool(unreal.AnimBuildInputTestLibrary.simulate_mouse_delta(pc, float(delta_x), float(delta_y)))
        return envelope("AnimLocoVerifyTools.simulate_mouse_delta", {"delta_x": float(delta_x), "delta_y": float(delta_y), "handled": ok}, ok=ok)

    @toolset_registry.tool_call
    @staticmethod
    def inject_key(key_name: str, pressed: bool = True, player_index: int = 0) -> str:
        """T7: Inject a key press/release into the active PIE PlayerController via AnimBuildGraphLibrary::InjectKey."""
        pie_worlds = list(unreal.EditorLevelLibrary.get_pie_worlds(False) or [])
        if not pie_worlds:
            return envelope("AnimLocoVerifyTools.inject_key", {"error": "No active PIE world"}, ok=False)
        pc = unreal.GameplayStatics.get_player_controller(pie_worlds[0], int(player_index))
        if not pc:
            return envelope("AnimLocoVerifyTools.inject_key", {"error": f"PlayerController[{player_index}] not found"}, ok=False)
        ok = bool(unreal.AnimBuildGraphLibrary.inject_key(pc, key_name, bool(pressed)))
        return envelope("AnimLocoVerifyTools.inject_key", {"key": key_name, "pressed": bool(pressed), "handled": ok}, ok=ok)

    @toolset_registry.tool_call
    @staticmethod
    def set_play_net_mode(net_mode: int = 0, num_clients: int = 1) -> str:
        """T7: Configure PIE play net mode (0=Standalone, 1=ListenServer, 2=Client) and client count for replication tests."""
        prev = [int(x) for x in unreal.AnimBuildGraphLibrary.set_play_net_mode(int(net_mode), int(num_clients))]
        return envelope(
            "AnimLocoVerifyTools.set_play_net_mode",
            {"net_mode": int(net_mode), "num_clients": int(num_clients), "previous": prev},
            ok=True,
        )
