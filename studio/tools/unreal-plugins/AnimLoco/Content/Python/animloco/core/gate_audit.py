"""T7 Triple Iron Gate pure-Python audit helpers.

Enforces the zero-stub / zero-crutch hard gates defined in AGENTS.md:
1. Zero private AnimBuild runtime parent classes or ``AnimGraphNode_AnimBuild*`` nodes
   anywhere under ``/Game/_AnimBuild/**``.
2. Dependency firewall: zero references from ``/Game/_AnimBuild/**`` to any source
   project Blueprint, AnimBlueprint, ChooserTable, PoseSearchDatabase, PoseSearchSchema,
   or BlendSpace.
3. Cold-boot log audit: zero ``LoadErrors:``, zero ``Blueprint failed to compile``,
   and zero ``LogBlueprint: Error:``.
"""

from __future__ import annotations

import re
from typing import Any, Iterable, Mapping

FORBIDDEN_RUNTIME_PARENTS = frozenset({
    "AnimBuildCharacter",
    "AAnimBuildCharacter",
    "AnimBuildALSCharacter",
    "AAnimBuildALSCharacter",
    "AnimBuildALSAnimInstance",
    "UAnimBuildALSAnimInstance",
    "AnimBuildMotionMatchingAnimInstance",
    "UAnimBuildMotionMatchingAnimInstance",
})

FORBIDDEN_NODE_PREFIXES = ("AnimGraphNode_AnimBuild",)

SOURCE_FORBIDDEN_ASSET_CLASSES = frozenset({
    "AnimBlueprint",
    "Blueprint",
    "AnimLayerInterface",
    "WidgetBlueprint",
    "EditorUtilityWidgetBlueprint",
    "ChooserTable",
    "PoseSearchDatabase",
    "PoseSearchSchema",
    "PoseSearchNormalizationSet",
    "BlendSpace",
    "BlendSpace1D",
    "AimOffsetBlendSpace",
    "AimOffsetBlendSpace1D",
    "AnimMontage",
})

CLEAN_ROOM_FORBIDDEN_CLASSES = (
    "Blueprint",
    "AnimBlueprint",
    "AnimLayerInterface",
    "WidgetBlueprint",
    "EditorUtilityWidgetBlueprint",
    "ChooserTable",
    "PoseSearchSchema",
    "PoseSearchDatabase",
    "PoseSearchNormalizationSet",
    "BlendSpace",
    "BlendSpace1D",
    "AimOffsetBlendSpace",
    "AimOffsetBlendSpace1D",
    "AnimMontage",
)


def audit_clean_room_records(records: Iterable[Mapping[str, Any]], *, raw_root: str = "/Game/RawInputs") -> dict[str, Any]:
    """Audit AssetRegistry asset records under raw_root (and outside /Game/_AnimBuild/) for physical clean-room purity."""
    prefix = raw_root.rstrip("/") + "/"
    counts: dict[str, int] = {cls: 0 for cls in CLEAN_ROOM_FORBIDDEN_CLASSES}
    violations: list[dict[str, str]] = []
    allowed_count = 0
    for rec in records:
        pkg = str(rec.get("package") or rec.get("path") or "")
        cls = str(rec.get("class") or "")
        if not (pkg.startswith(prefix) or pkg == raw_root.rstrip("/")):
            continue
        if cls in counts:
            counts[cls] += 1
            violations.append({"package": pkg, "class": cls})
        else:
            allowed_count += 1
    total_forbidden = sum(counts.values())
    return {
        "status": "PASS" if total_forbidden == 0 else "FAIL",
        "raw_root": raw_root,
        "allowed_asset_count": allowed_count,
        "forbidden_total": total_forbidden,
        "counts": counts,
        "violations": violations[:200],
    }

_LOG_PATTERNS = {
    "load_errors": re.compile(r"\bLoadErrors:[ \t]+(?!0\b)\S", re.I),
    "blueprint_failed_to_compile": re.compile(r"Blueprint failed to compile", re.I),
    "log_blueprint_error": re.compile(r"LogBlueprint:\s*Error:", re.I),
}


def _short_class_name(value: str) -> str:
    text = str(value or "").strip()
    if "." in text:
        text = text.rsplit(".", 1)[-1]
    if "/" in text:
        text = text.rsplit("/", 1)[-1]
    return text.rstrip("_C") if text.endswith("_C") else text


def audit_generated_blueprint_record(record: Mapping[str, Any]) -> dict[str, Any]:
    """Audit a single generated Blueprint/AnimBlueprint record for forbidden runtime crutches."""
    asset = str(record.get("asset") or record.get("path") or "")
    parent = str(record.get("parent_class") or "")
    nodes: Iterable[str] = record.get("node_classes") or []
    violations: list[str] = []

    parent_short = _short_class_name(parent)
    if parent_short in FORBIDDEN_RUNTIME_PARENTS or "/Script/AnimBuildRuntime." in parent:
        if any(tok in parent for tok in ("AnimBuildCharacter", "AnimBuildALS", "AnimBuildMotionMatching")):
            violations.append(f"forbidden runtime parent class: {parent}")

    for node_cls in nodes:
        short = _short_class_name(str(node_cls))
        if any(short.startswith(pref) for pref in FORBIDDEN_NODE_PREFIXES):
            violations.append(f"forbidden black-box graph node: {node_cls}")

    return {
        "asset": asset,
        "status": "FAIL" if violations else "PASS",
        "violations": violations,
    }


def audit_dependency_firewall(
    dependencies: Iterable[Mapping[str, Any]],
    *,
    generated_root: str = "/Game/_AnimBuild/",
) -> dict[str, Any]:
    """Check recursive AssetRegistry edges leaving ``generated_root`` into forbidden source asset classes."""
    gen_prefix = generated_root.rstrip("/") + "/"
    violations: list[dict[str, str]] = []
    for edge in dependencies:
        src = str(edge.get("source") or "")
        dst = str(edge.get("dependency") or "")
        dst_cls = str(edge.get("dependency_class") or "")
        if not src.startswith(gen_prefix):
            continue
        if dst.startswith(gen_prefix) or dst.startswith("/Script/") or dst.startswith("/Engine/"):
            continue
        if dst_cls in SOURCE_FORBIDDEN_ASSET_CLASSES:
            violations.append({
                "source": src,
                "dependency": dst,
                "dependency_class": dst_cls,
            })
    return {
        "status": "FAIL" if violations else "PASS",
        "violation_count": len(violations),
        "violations": violations,
    }


def audit_cold_boot_log(log_text: str) -> dict[str, Any]:
    """Audit a UE Editor cold-boot log for zero LoadErrors and zero Blueprint compile errors."""
    counts: dict[str, int] = {k: 0 for k in _LOG_PATTERNS}
    matches: dict[str, list[str]] = {k: [] for k in _LOG_PATTERNS}
    for line in (log_text or "").splitlines():
        for key, pattern in _LOG_PATTERNS.items():
            if pattern.search(line):
                counts[key] += 1
                if len(matches[key]) < 20:
                    matches[key].append(line.strip())
    total = sum(counts.values())
    return {
        "status": "FAIL" if total > 0 else "PASS",
        "counts": counts,
        "total_errors": total,
        "samples": matches,
    }
