"""Zero-asset-path-coupling recipe schema for AnimLoco.

The recipe deliberately stores semantic slots and capability queries. A recipe
is portable between rigs and projects until an editor-side resolver turns those
queries into concrete assets. Validation is strict so a package path or a
literal conventional bone name cannot sneak back into a generated contract.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping


class RecipeValidationError(ValueError):
    """Raised when a recipe violates the semantic-only contract."""


_PATH = re.compile(r"(?:^|/)(?:Game|GASPALS|Engine|Script)/|[A-Za-z]:[\\/]|\\\\")
_FORBIDDEN_BONES = re.compile(r"(?:^|[\s_./,;:()\"'-])(?:foot|hand|arm|leg|thigh|calf)[_.-]?(?:l|r)(?:$|[\s_./,;:()\"'-])", re.I)
_SLOT = re.compile(r"^@[a-z][a-z0-9]*(?:\.[a-z][a-z0-9*\[\]]*)+$")
_QUERY = re.compile(r"^@clip\(\s*(?:role|gait|capability|stance|direction|style)=[^,()\s]+(?:\s*,\s*[a-z]+=[^,()\s]+)*\s*\)$")


@dataclass(frozen=True)
class RecipeIssue:
    path: str
    message: str


def semantic_slot(value: str) -> str:
    """Validate and return a semantic rig slot such as ``@aim.head``."""

    if not isinstance(value, str) or not _SLOT.fullmatch(value):
        raise RecipeValidationError(f"invalid semantic slot: {value!r}")
    if _PATH.search(value) or _FORBIDDEN_BONES.search(value):
        raise RecipeValidationError(f"slot is coupled to a package or bone name: {value!r}")
    return value


def capability_query(value: str) -> str:
    """Validate and return a semantic clip query."""

    if not isinstance(value, str) or not _QUERY.fullmatch(value):
        raise RecipeValidationError(f"invalid capability query: {value!r}")
    return value


def _walk(value: Any, path: str = "$") -> list[RecipeIssue]:
    issues: list[RecipeIssue] = []
    if isinstance(value, Mapping):
        for key, child in value.items():
            child_path = f"{path}.{key}"
            if not isinstance(key, str):
                issues.append(RecipeIssue(child_path, "object keys must be strings"))
            issues.extend(_walk(child, child_path))
        return issues
    if isinstance(value, (list, tuple)):
        for i, child in enumerate(value):
            issues.extend(_walk(child, f"{path}[{i}]"))
        return issues
    if isinstance(value, str):
        if _PATH.search(value):
            issues.append(RecipeIssue(path, "asset and machine paths are forbidden"))
        if _FORBIDDEN_BONES.search(value):
            issues.append(RecipeIssue(path, "literal bone names are forbidden; use a semantic slot"))
    return issues


def validate_recipe(recipe: Mapping[str, Any]) -> dict[str, Any]:
    """Validate a recipe and return a JSON-safe copy.

    Required fields are intentionally small. Architecture-specific builders may
    add fields, but every action must use a capability query and every rig
    reference must use a semantic slot.
    """

    if not isinstance(recipe, Mapping):
        raise RecipeValidationError("recipe must be an object")
    issues = _walk(recipe)
    if not recipe.get("schema"):
        issues.append(RecipeIssue("$.schema", "missing schema version"))
    if not isinstance(recipe.get("architecture"), str) or recipe.get("architecture") not in {"gasp", "als", "als-gasp"}:
        issues.append(RecipeIssue("$.architecture", "must be gasp, als, or als-gasp"))
    slots = recipe.get("rig_slots", {})
    if not isinstance(slots, Mapping) or not slots:
        issues.append(RecipeIssue("$.rig_slots", "at least one semantic rig slot is required"))
    else:
        for name, slot in slots.items():
            try:
                semantic_slot(slot)
            except RecipeValidationError as exc:
                issues.append(RecipeIssue(f"$.rig_slots.{name}", str(exc)))
    clips = recipe.get("clips", [])
    if not isinstance(clips, list) or not clips:
        issues.append(RecipeIssue("$.clips", "at least one capability query is required"))
    else:
        for i, query in enumerate(clips):
            try:
                capability_query(query)
            except RecipeValidationError as exc:
                issues.append(RecipeIssue(f"$.clips[{i}]", str(exc)))
    if issues:
        joined = "; ".join(f"{i.path}: {i.message}" for i in issues)
        raise RecipeValidationError(joined)
    return json.loads(json.dumps(recipe, ensure_ascii=False))


def load_recipe(path: str | Path) -> dict[str, Any]:
    """Load and validate a recipe from JSON."""

    source = Path(path)
    with source.open(encoding="utf-8") as handle:
        payload = json.load(handle)
    return validate_recipe(payload)


def validate_extension_spec(spec: Mapping[str, Any]) -> dict[str, Any]:
    """Validate an architecture-native extension spec (e.g. ALS Slide) for zero path/bone coupling."""
    if not isinstance(spec, Mapping):
        raise RecipeValidationError("extension spec must be an object")
    issues = _walk(spec)
    if not spec.get("schema"):
        issues.append(RecipeIssue("$.schema", "missing schema version"))
    if spec.get("architecture") not in {"gasp", "als", "als-gasp"}:
        issues.append(RecipeIssue("$.architecture", "must be gasp, als, or als-gasp"))
    if not isinstance(spec.get("name"), str) or not spec["name"].strip():
        issues.append(RecipeIssue("$.name", "extension name is required"))
    clips = spec.get("clips")
    if not isinstance(clips, list) or not clips:
        issues.append(RecipeIssue("$.clips", "at least one capability query is required"))
    else:
        for i, q in enumerate(clips):
            try:
                capability_query(q)
            except RecipeValidationError as exc:
                issues.append(RecipeIssue(f"$.clips[{i}]", str(exc)))
    if issues:
        raise RecipeValidationError("; ".join(f"{i.path}: {i.message}" for i in issues))
    return json.loads(json.dumps(spec, ensure_ascii=False))


def validate_pairing_manifest(manifest: Mapping[str, Any]) -> dict[str, Any]:
    """Validate a generated pairing-manifest.json produced by T1 intake."""
    if not isinstance(manifest, Mapping):
        raise RecipeValidationError("pairing manifest must be an object")
    missing = [k for k in ("schema", "morphology", "locomotion_domain", "domains", "semantic_slots", "clips") if k not in manifest]
    if missing:
        raise RecipeValidationError(f"pairing manifest missing fields: {missing}")
    if manifest.get("morphology") not in {"biped", "quadruped", "multileg", "aquatic_limbless"}:
        raise RecipeValidationError(f"unexpected morphology: {manifest.get('morphology')!r}")
    domains = manifest.get("domains") or {}
    if "propulsion" not in domains or "overlay_aim" not in domains:
        raise RecipeValidationError("pairing manifest domains must include propulsion and overlay_aim")
    return json.loads(json.dumps(manifest, ensure_ascii=False))

