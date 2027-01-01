"""T0: AnimLocoProjectTools — Architecture detection, L2->L3 state contract, cross-architecture mapping, asset dependency graph, and dirty-package audit."""
import json
import toolset_registry
import unreal
from animloco.toolsets._helpers import envelope, get_ready_asset_registry

_CONCEPT_MAP = {
    "MovementMode": {
        "ALS_V4": "EALSMovementState: None, Grounded, InAir, Mantling, Ragdoll",
        "ALS_Refactored": "Als.LocomotionMode.{Grounded, InAir} + Als.LocomotionAction.*",
        "GASP": "E_MovementMode (UserDefinedEnum): OnGround, InAir (resolved via DisplayName, not NewEnumerator*)",
        "GASPALS": "E_MovementMode: OnGround, InAir",
        "GASP_ALS_R": "Mover Mode: Walking, Falling, Sliding, Traversal, Ragdolling",
    },
    "MovementState": {
        "ALS_V4": "Derived from speed / bIsMoving",
        "ALS_Refactored": "Derived from speed / bIsMoving",
        "GASP": "E_MovementState: Idle, Moving (future velocity & input accel non-zero)",
        "GASPALS": "E_MovementState: Idle, Moving",
        "GASP_ALS_R": "Same as GASP (trajectory predictor + input)",
    },
    "Gait": {
        "ALS_V4": "EALSGait: Walking, Running, Sprinting",
        "ALS_Refactored": "GameplayTag: Als.Gait.{Walking, Running, Sprinting}",
        "GASP": "E_Gait: Walk, Run, Sprint",
        "GASPALS": "E_Gait: Walk, Run, Sprint",
        "GASP_ALS_R": "GameplayTag + FGarMover{Walking,Running,Sprinting}Modifier",
    },
    "Stance": {
        "ALS_V4": "EALSStance: Standing, Crouching",
        "ALS_Refactored": "GameplayTag: Als.Stance.{Standing, Crouching}",
        "GASP": "E_Stance: Stand, Crouch",
        "GASPALS": "E_Stance: Stand, Crouch",
        "GASP_ALS_R": "GameplayTag + Standing/Crouching/Lying Mover Modifier",
    },
    "RotationMode": {
        "ALS_V4": "EALSRotationMode: VelocityDirection, LookingDirection, Aiming",
        "ALS_Refactored": "GameplayTag: Als.RotationMode.{VelocityDirection, ViewDirection, Aiming}",
        "GASP": "E_RotationMode: OrientToMovement, Strafe",
        "GASPALS": "E_RotationMode: OrientToMovement, Strafe, Aim",
        "GASP_ALS_R": "GameplayTag + VelocityDirection/ViewDirection/Aiming Modifier",
    },
    "OverlayState": {
        "ALS_V4": "EALSOverlayState (13 states): Default, Masculine, Feminine, Injured, HandsTied, Rifle, PistolOneHanded, PistolTwoHanded, Bow, Torch, Binoculars, Box, Barrel",
        "ALS_Refactored": "GameplayTag: Als.OverlayMode.* (same 13 states) via ALI_Overlay",
        "GASP": "None natively (full-body Motion Matching only)",
        "GASPALS": "ALI_OverlayBase (GASP/ALS/Masculine/Feminine) + ALI_OverlayPose (Default/Rifle/Pistol1H/Pistol2H/Bow/Torch/Binoculars/Box/Barrel/HandsTied/Injured) merged in ABP_LayerBlending",
        "GASP_ALS_R": "ALI_Gar_Overlay + ALI_Gar_DeltaOverlay + UGarOverlayModeComponent",
    },
    "LayeringCurves": {
        "ALS_V4": "Layering_{Legs,Pelvis,Spine,Head,Arm_L,Arm_R} + _Add + _LS + Enable_HandIK_{L,R} + Enable_SpineRotation",
        "ALS_Refactored": "C++ FAlsLayeringState (computed from curves on overlay animations)",
        "GASP": "None natively",
        "GASPALS": "17 Layering_* curves on Overlay Pose animations (WARNING: default is 1.0 in GASPALS, so upper-body overlays MUST explicitly set Layering_Legs=0 and Layering_Pelvis=0 — Method §3.3)",
        "GASP_ALS_R": "UGarAnimationModifier_CreateLayeringCurves + C++ 5 weights per arm",
    },
    "PoseHistoryPlacement": {
        "ALS_V4": "N/A (StateMachine + BlendSpace)",
        "ALS_Refactored": "N/A (StateMachine + BlendSpace)",
        "GASP": "At the very end of AnimGraph (downstream of Warping, OffsetRootBone, FootPlacement, AimOffset)",
        "GASPALS": "Downstream of ABP_LayerBlending (Overlay) and HandIK — requires Layering_Legs=0 / Layering_Pelvis=0",
        "GASP_ALS_R": "At top level (includes Ragdoll)",
    },
    "Traversal": {
        "ALS_V4": "MantleComponent + Timeline / RootMotionSource (LowMantle / HighMantle)",
        "ALS_Refactored": "AlsCharacterMantling + RootMotionSource_Mantling",
        "GASP": "Geometric raycast -> CHT_TraversalMontages (ActionType OutputEnumColumn: Hurdle/Vault/Mantle + PoseSearchColumn) -> MotionWarping (FrontLedge/BackLedge/BackFloor)",
        "GASPALS": "Same as GASP (BP_TraversalTraceComponent + CHT_Traversal)",
        "GASP_ALS_R": "UGarGameplayAbility_Traversal + Chooser + MotionWarping",
    },
}


@unreal.uclass()
class AnimLocoProjectTools(unreal.ToolsetDefinition):
    """T0: Architecture detection, L2->L3 state vector contract, cross-architecture mapping, L0-L5 asset census, dependency graph, and dirty package audit."""

    @toolset_registry.tool_call
    @staticmethod
    def detect_architecture(roots: list[str] | None = None) -> str:
        """Detect whether the open project is ALS-Community, ALS-Refactored, GASP, GASPALS, GASP-ALS-R, GASP-Refactored, or ALS-BP.

        Args:
            roots: Optional content roots (e.g. ["/Game", "/GASPALS", "/GAR"]). Pass None or empty list to scan all project roots.

        Returns:
            JSON string with primary_architecture, detected_families, seven_layer_summary, and entry_assets.
        """
        raw = unreal.AnimLocoAdapterLibrary.detect_architecture_to_json(roots or [])
        return envelope("AnimLocoProjectTools.detect_architecture", json.loads(raw))

    @toolset_registry.tool_call
    @staticmethod
    def get_state_contract(roots: list[str] | None = None) -> str:
        """Return the L2->L3 state vector contract for the project, resolving UserDefinedEnum display names (Method §3.4) and C++ enums.

        Args:
            roots: Optional content roots to scan for UserDefinedEnums.

        Returns:
            JSON string listing every state enum (E_Gait, E_MovementMode, E_Stance, E_RotationMode, EALS*, etc.) with DisplayNames.
        """
        arch = json.loads(unreal.AnimLocoAdapterLibrary.detect_architecture_to_json(roots or []))
        enum_paths = (arch.get("entry_assets") or {}).get("user_defined_enums") or []
        resolved_enums = {}
        for ep in enum_paths:
            ed = json.loads(unreal.AnimLocoAdapterLibrary.dump_enum_display_names_to_json(ep))
            if ed.get("ok"):
                resolved_enums[ed.get("enum_name", ep)] = {
                    "path": ep,
                    "display_values": [e["display_name"] for e in ed.get("entries", [])],
                    "internal_to_display": ed.get("internal_to_display", {}),
                }
        native_cpp_enums = {}
        for cpp_enum_path in (
            "/Script/ALSV4_CPP.EALSGait",
            "/Script/ALSV4_CPP.EALSMovementState",
            "/Script/ALSV4_CPP.EALSMovementAction",
            "/Script/ALSV4_CPP.EALSRotationMode",
            "/Script/ALSV4_CPP.EALSStance",
            "/Script/ALSV4_CPP.EALSOverlayState",
            "/Script/ALSV4_CPP.EALSViewMode",
            "/Script/AnimBuildRuntime.EAnimBuildGait",
            "/Script/AnimBuildRuntime.EAnimBuildStance",
            "/Script/AnimBuildRuntime.EAnimBuildRotationMode",
            "/Script/AnimBuildRuntime.EAnimBuildOverlayState",
            "/Script/AnimBuildRuntime.EAnimBuildMovementOwner",
        ):
            ed = json.loads(unreal.AnimLocoAdapterLibrary.dump_enum_display_names_to_json(cpp_enum_path))
            if ed.get("ok"):
                native_cpp_enums[ed.get("enum_name", cpp_enum_path)] = {
                    "path": cpp_enum_path,
                    "display_values": [e["display_name"] for e in ed.get("entries", [])],
                    "internal_to_display": ed.get("internal_to_display", {}),
                }
        data = {
            "primary_architecture": arch.get("primary_architecture"),
            "rule_3_4": "Always use DisplayName (e.g. 'OnGround'), never InternalName ('NewEnumerator4').",
            "user_defined_enums": resolved_enums,
            "native_cpp_enums": native_cpp_enums,
            "canonical_state_dimensions": list(_CONCEPT_MAP.keys()),
        }
        return envelope("AnimLocoProjectTools.get_state_contract", data)

    @toolset_registry.tool_call
    @staticmethod
    def map_across_architectures(concept: str = "all") -> str:
        """Map an animation concept across ALS-V4, ALS-Refactored, GASP, GASPALS, and GASP-ALS-R.

        Args:
            concept: One of "MovementMode", "MovementState", "Gait", "Stance", "RotationMode",
                     "OverlayState", "LayeringCurves", "PoseHistoryPlacement", "Traversal", or "all".

        Returns:
            JSON string comparing how each architecture implements the requested concept.
        """
        if concept == "all" or not concept:
            return envelope("AnimLocoProjectTools.map_across_architectures", {"match_count": len(_CONCEPT_MAP), "mappings": _CONCEPT_MAP})
        for k, v in _CONCEPT_MAP.items():
            if k.lower() == concept.lower():
                return envelope("AnimLocoProjectTools.map_across_architectures", {"match_count": 1, "concept": k, "architectures": v, k: v})
        return envelope(
            "AnimLocoProjectTools.map_across_architectures",
            {"available_concepts": list(_CONCEPT_MAP.keys()), "requested": concept},
            ok=False,
        )

    @toolset_registry.tool_call
    @staticmethod
    def asset_census(roots: list[str] | None = None) -> str:
        """Classify and count animation assets in the project by the L0-L5 seven-layer model.

        Args:
            roots: Content roots to scan (default ["/Game", "/GASPALS", "/ALS", "/GAR", "/GASP", "/ALSV4_CPP"]).

        Returns:
            JSON string grouping assets by L0 (Skeleton/Mesh), L1 (AnimSequence/BlendSpace),
            L2 (Character/MoverModes), L3 (Chooser/PoseSearch), L4 (AnimBP/ControlRig/Layers), L5 (Montage/ActionSet).
        """
        ar = get_ready_asset_registry()
        scan_roots = roots if roots else ["/Game", "/GASPALS", "/ALS", "/GAR", "/GASP", "/ALSV4_CPP"]
        layers = {
            "L0_skeletons_and_meshes": {"Skeleton": [], "SkeletalMesh": []},
            "L1_animation_clips": {"AnimSequence_count": 0, "BlendSpace": [], "BlendSpace1D": []},
            "L2_characters_and_movement": [],
            "L3_choosers_and_posesearch": {"ChooserTable": [], "PoseSearchSchema": [], "PoseSearchDatabase": []},
            "L4_anim_blueprints_and_rigs": {"AnimBlueprint": [], "ControlRigBlueprint": []},
            "L5_montages_and_actions": {"AnimMontage": [], "AnimBuildActionSet": []},
        }
        seen_pkgs = set()
        for r in scan_roots:
            for ad in ar.get_assets_by_path(r, recursive=True):
                pkg = str(ad.package_name)
                if pkg in seen_pkgs:
                    continue
                seen_pkgs.add(pkg)
                cls = str(ad.asset_class_path.asset_name)
                if cls in ("Skeleton", "SkeletalMesh"):
                    layers["L0_skeletons_and_meshes"][cls].append(pkg)
                elif cls == "AnimSequence":
                    layers["L1_animation_clips"]["AnimSequence_count"] += 1
                elif cls in ("BlendSpace", "BlendSpace1D"):
                    layers["L1_animation_clips"][cls].append(pkg)
                elif cls in ("ChooserTable", "PoseSearchSchema", "PoseSearchDatabase"):
                    layers["L3_choosers_and_posesearch"][cls].append(pkg)
                elif cls in ("AnimBlueprint", "ControlRigBlueprint"):
                    layers["L4_anim_blueprints_and_rigs"][cls].append(pkg)
                elif cls in ("AnimMontage", "AnimBuildActionSet"):
                    layers["L5_montages_and_actions"][cls].append(pkg)
                elif cls == "Blueprint":
                    name = str(ad.asset_name)
                    parent_tag = str(ad.get_tag_value("NativeParentClass") or "") + " " + str(ad.get_tag_value("ParentClass") or "")
                    if (
                        any(t in name for t in ("Character", "MovementMode", "MovementTransition", "BP_Walker"))
                        or any(t in parent_tag for t in ("Character", "MovementMode", "LayeredMove", "Mover"))
                    ) and not name.startswith("PSC_") and not name.startswith("ABP_"):
                        layers["L2_characters_and_movement"].append(pkg)
        return envelope("AnimLocoProjectTools.asset_census", layers)

    @toolset_registry.tool_call
    @staticmethod
    def dependency_graph(package_path: str, max_depth: int = 2) -> str:
        """T0: Build the true multi-hop asset dependency and referencer graph around an animation asset (Character -> ABP -> Chooser -> PSD -> Schema/Anims).

        Args:
            package_path: Content package path (e.g. "/GASPALS/Blueprints/ABP_SandboxCharacter").
            max_depth: Maximum BFS depth for outgoing dependencies (default 2, max 4).

        Returns:
            JSON string with outgoing dependencies by depth, incoming referencers, and true directed parent->child edges.
        """
        ar = get_ready_asset_registry()
        pkg = package_path.split(".")[0]
        dep_opts = unreal.AssetRegistryDependencyOptions(
            include_soft_package_references=True,
            include_hard_package_references=True,
            include_searchable_names=False,
            include_soft_management_references=False,
            include_hard_management_references=False,
        )
        visited = {pkg}
        frontier = [pkg]
        levels = {}
        edges = []
        seen_edges = set()

        for d in range(1, max(1, min(max_depth, 4)) + 1):
            next_frontier = []
            for cur in frontier:
                deps = ar.get_dependencies(cur, dep_opts) or []
                for dep in deps:
                    s = str(dep)
                    if s.startswith("/Script/") or s.startswith("/Engine/"):
                        continue
                    edge_key = (cur, s)
                    if edge_key not in seen_edges and len(edges) < 500:
                        seen_edges.add(edge_key)
                        edges.append({"from": cur, "to": s, "depth": d})
                    if s not in visited:
                        visited.add(s)
                        next_frontier.append(s)
            levels[f"depth_{d}"] = sorted(next_frontier)[:200]
            frontier = next_frontier[:200]

        refs = [
            str(r) for r in (ar.get_referencers(pkg, dep_opts) or [])
            if not str(r).startswith("/Script/") and not str(r).startswith("/Engine/")
        ]
        nodes_set = set(visited) | set(refs[:100])
        for r in refs[:100]:
            if (r, pkg) not in seen_edges:
                edges.append({"from": r, "to": pkg, "depth": -1})

        return envelope(
            "AnimLocoProjectTools.dependency_graph",
            {
                "package": pkg,
                "referencers": sorted(refs)[:100],
                "dependencies": levels,
                "nodes": sorted(nodes_set),
                "edges": edges,
            },
            asset=pkg,
        )

    @toolset_registry.tool_call
    @staticmethod
    def audit_dirty_packages(allowed_roots: list[str] | None = None) -> str:
        """T0: List all currently dirty (unsaved) content packages in the Unreal Editor session and flag any outside allowed_roots.

        Args:
            allowed_roots: Allowed package prefixes (default ["/Game/_AnimBuild/"]).

        Returns:
            JSON string with all_dirty_packages and dirty_outside_allowed_roots.
        """
        roots = allowed_roots if allowed_roots else ["/Game/_AnimBuild/"]
        all_dirty = [str(p) for p in unreal.AnimLocoGuardLibrary.get_dirty_packages()]
        outside = [p for p in all_dirty if not unreal.AnimLocoGuardLibrary.is_package_path_allowed(p, roots)]
        return envelope(
            "AnimLocoProjectTools.audit_dirty_packages",
            {
                "dirty_count": len(all_dirty),
                "all_dirty_packages": all_dirty,
                "dirty_outside_allowed_roots": outside,
                "allowed_roots": roots,
            },
            ok=len(outside) == 0,
        )

    @toolset_registry.tool_call
    @staticmethod
    def audit_clean_room_purity(raw_root: str = "/Game/RawInputs", check_outside_animbuild: bool = True) -> str:
        """T0 Hard Gate: Verify that raw_root (and optionally all non-/_AnimBuild/ content) contains 0 Blueprint/AnimBlueprint/Chooser/PoseSearch/BlendSpace/AnimMontage assets."""
        from animloco.core import gate_audit

        ar = get_ready_asset_registry()
        raw_clean = raw_root.rstrip("/")
        records = []
        class_histogram: dict[str, int] = {}
        for ad in ar.get_assets_by_path(raw_clean, recursive=True):
            cls = str(ad.asset_class_path.asset_name)
            pkg = str(ad.package_name)
            records.append({"package": pkg, "class": cls})
            class_histogram[cls] = class_histogram.get(cls, 0) + 1
        result = gate_audit.audit_clean_room_records(records, raw_root=raw_clean)
        result["class_histogram"] = dict(sorted(class_histogram.items()))

        outside_bp_violations = []
        if check_outside_animbuild:
            bp_classes = ("Blueprint", "AnimBlueprint", "AnimLayerInterface", "WidgetBlueprint", "EditorUtilityWidgetBlueprint")
            for ad in ar.get_assets_by_path("/Game", recursive=True):
                pkg = str(ad.package_name)
                if pkg.startswith("/Game/_AnimBuild/"):
                    continue
                cls = str(ad.asset_class_path.asset_name)
                if cls in bp_classes:
                    outside_bp_violations.append({"package": pkg, "class": cls})
        result["outside_animbuild_blueprints"] = outside_bp_violations
        result["outside_animbuild_blueprint_count"] = len(outside_bp_violations)
        passed = (result["status"] == "PASS") and (len(outside_bp_violations) == 0)
        result["status"] = "PASS" if passed else "FAIL"
        return envelope("AnimLocoProjectTools.audit_clean_room_purity", result, ok=passed, asset=raw_clean)
