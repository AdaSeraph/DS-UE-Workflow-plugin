"""Offline unit tests for Stage 0 AnimLoco general-purpose foundation.

Covers:
1. Non-standard-bone-name Human / Dog / Fish geometric profiling, morphology, and domain split.
2. Kinematic animation classification (Dog gaits & Fish 3D swimming) and deterministic pairing manifest.
3. Zero-path-coupling recipe / extension / pairing Schema validation.
4. Multi-port CLI isolation parsing (8011..8029, rejects 8000/out-of-range) and subcommand surface.
5. T6 kinematic curve & sync marker auto-baker.
6. T7 zero-crutch gate, dependency firewall, and cold-boot log auditor.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN_PY = ROOT.parent / "unreal-plugins" / "AnimLoco" / "Content" / "Python"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(PLUGIN_PY))

import animloco_cli  # noqa: E402
from recipes import schema  # noqa: E402
from animloco.core import (  # noqa: E402
    classify_anims,
    creature_synth,
    curve_baker,
    gate_audit,
    profile_rig,
)

FAILS: list[str] = []


def check(name: str, cond: bool, got: object = None) -> None:
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"   got={got!r}"))
    if not cond:
        FAILS.append(name)


def _human_obfuscated() -> dict:
    bones = [
        {"name": "N_00", "parent": None, "pos": [0.0, 0.0, 0.0]},
        {"name": "N_01", "parent": "N_00", "pos": [0.0, 0.0, 95.0]},
        {"name": "N_02", "parent": "N_01", "pos": [0.0, 0.0, 112.0]},
        {"name": "N_03", "parent": "N_02", "pos": [0.0, 0.0, 132.0]},
        {"name": "N_04", "parent": "N_03", "pos": [0.0, 0.0, 148.0]},
        {"name": "N_05", "parent": "N_04", "pos": [0.0, 0.0, 160.0]},
        {"name": "N_06", "parent": "N_05", "pos": [0.0, 2.0, 178.0]},
        # Arms (forward +Y -> left +X, right -X)
        {"name": "N_AL1", "parent": "N_04", "pos": [16.0, 0.0, 145.0]},
        {"name": "N_AL2", "parent": "N_AL1", "pos": [44.0, 0.0, 145.0]},
        {"name": "N_AL3", "parent": "N_AL2", "pos": [70.0, 0.0, 145.0]},
        {"name": "N_AR1", "parent": "N_04", "pos": [-16.0, 0.0, 145.0]},
        {"name": "N_AR2", "parent": "N_AR1", "pos": [-44.0, 0.0, 145.0]},
        {"name": "N_AR3", "parent": "N_AR2", "pos": [-70.0, 0.0, 145.0]},
        # Legs
        {"name": "N_LL1", "parent": "N_01", "pos": [10.0, 0.0, 92.0]},
        {"name": "N_LL2", "parent": "N_LL1", "pos": [10.0, 0.0, 48.0]},
        {"name": "N_LL3", "parent": "N_LL2", "pos": [10.0, 0.0, 8.0]},
        {"name": "N_LL4", "parent": "N_LL3", "pos": [10.0, 14.0, 2.0]},
        {"name": "N_LR1", "parent": "N_01", "pos": [-10.0, 0.0, 92.0]},
        {"name": "N_LR2", "parent": "N_LR1", "pos": [-10.0, 0.0, 48.0]},
        {"name": "N_LR3", "parent": "N_LR2", "pos": [-10.0, 0.0, 8.0]},
        {"name": "N_LR4", "parent": "N_LR3", "pos": [-10.0, 14.0, 2.0]},
    ]
    return {"path": "/T/HumanClean", "has_parents": True, "bones": bones}


# --- 1. Cross-species morphology & semantic domain partitioning
ph = profile_rig.profile(_human_obfuscated())
check("human: morphology == biped", ph["morphology"] == "biped", ph["morphology"])
check("human: locomotion_domain == ground_2d", ph["locomotion_domain"] == "ground_2d", ph["locomotion_domain"])
check("human: semantic_slots has 2 limb tips", len(ph["semantic_slots"]["@propulsion.limb[*].tip"]) == 2, ph["semantic_slots"])
check("human: no literal foot_l in profile JSON", "foot_l" not in json.dumps(ph).lower())

dog_spec = creature_synth.synthesize_creature_spec("dog")
pd = profile_rig.profile(dog_spec["skeleton"])
check("dog: morphology == quadruped", pd["morphology"] == "quadruped", pd["morphology"])
check("dog: 4 legs and 2 foot sets", len(pd["legs"]) == 4 and len(pd["foot_sets"]) == 2, (len(pd["legs"]), len(pd["foot_sets"])))
check("dog: overlay boundary resolved above pelvis", pd["domains"]["overlay_aim"]["boundary_bone"] == "Spine_Seg_01", pd["domains"]["overlay_aim"])
check("dog: no literal foot_l in profile JSON", "foot_l" not in json.dumps(pd).lower())

fish_spec = creature_synth.synthesize_creature_spec("fish")
pf = profile_rig.profile(fish_spec["skeleton"])
check("fish: morphology == aquatic_limbless", pf["morphology"] == "aquatic_limbless", pf["morphology"])
check("fish: locomotion_domain == aquatic_3d", pf["locomotion_domain"] == "aquatic_3d", pf["locomotion_domain"])
check("fish: 0 legs, has spine_wave propulsion bones", len(pf["legs"]) == 0 and len(pf["domains"]["propulsion"]["spine_wave"]) >= 4, pf["domains"]["propulsion"])
check("fish: forward axis points +X toward snout", pf["forward"][0] > 0.9, pf["forward"])
check("fish: no literal foot_l in profile JSON", "foot_l" not in json.dumps(pf).lower())

# --- 2. Kinematic animation classification & deterministic pairing manifest
dog_clips = [classify_anims.classify_anim(c, pd) for c in dog_spec["clips"]]
dog_by_name = {c["path"].rsplit(".", 1)[-1]: c for c in dog_clips}
check("dog: Idle classified as locomotion/idle", (dog_by_name["Dog_Idle"]["capability"], dog_by_name["Dog_Idle"]["role"]) == ("locomotion", "idle"), dog_by_name["Dog_Idle"])
check("dog: Walk/Trot/Gallop roles are loop", all(dog_by_name[k]["role"] == "loop" for k in ("Dog_Walk", "Dog_Trot", "Dog_Gallop")))
check("dog: BarkAttack classified as combat/attack", (dog_by_name["Dog_BarkAttack"]["capability"], dog_by_name["Dog_BarkAttack"]["role"]) == ("combat", "attack"), dog_by_name["Dog_BarkAttack"])
check("dog: AlertOverlay classified as overlay/overlay_pose", (dog_by_name["Dog_AlertOverlay"]["capability"], dog_by_name["Dog_AlertOverlay"]["role"]) == ("overlay", "overlay_pose"), dog_by_name["Dog_AlertOverlay"])

dog_pm1 = classify_anims.build_pairing_manifest(pd, dog_clips, species_hint="dog")
dog_pm2 = classify_anims.build_pairing_manifest(pd, list(reversed(dog_clips)), species_hint="dog")
check("dog: pairing manifest deterministic across clip order", json.dumps(dog_pm1, sort_keys=True) == json.dumps(dog_pm2, sort_keys=True))
check("dog: pairing manifest passes schema validator", schema.validate_pairing_manifest(dog_pm1)["morphology"] == "quadruped")

fish_clips = [classify_anims.classify_anim(c, pf) for c in fish_spec["clips"]]
fish_by_name = {c["path"].rsplit(".", 1)[-1]: c for c in fish_clips}
check("fish: IdleHover classified as locomotion/idle", fish_by_name["Fish_IdleHover"]["role"] == "idle", fish_by_name["Fish_IdleHover"])
check("fish: SlowSwim & FastSwim classified as swim loops", fish_by_name["Fish_SlowSwim"]["role"] == "loop" and fish_by_name["Fish_FastSwim"]["role"] == "loop", (fish_by_name["Fish_SlowSwim"]["role"], fish_by_name["Fish_FastSwim"]["role"]))
check("fish: AscendDescend classified as swim_vertical/ascend_descend", fish_by_name["Fish_AscendDescend"]["role"] == "ascend_descend", fish_by_name["Fish_AscendDescend"])
check("fish: BiteAttack classified as combat/attack", fish_by_name["Fish_BiteAttack"]["role"] == "attack", fish_by_name["Fish_BiteAttack"])
check("fish: CruiseOverlay classified as overlay/overlay_pose", fish_by_name["Fish_CruiseOverlay"]["role"] == "overlay_pose", fish_by_name["Fish_CruiseOverlay"])
fish_pm = classify_anims.build_pairing_manifest(pf, fish_clips, species_hint="fish")
check("fish: pairing manifest passes schema validator", schema.validate_pairing_manifest(fish_pm)["morphology"] == "aquatic_limbless")

# --- 3. Zero-path-coupling recipe & extension schema validation
good_recipe = {
    "schema": "animloco.recipe/1",
    "architecture": "als-gasp",
    "rig_slots": {
        "limb_tips": "@propulsion.limb[*].tip",
        "overlay_root": "@overlay.root",
        "aim_head": "@aim.head",
    },
    "clips": ["@clip(role=idle)", "@clip(role=loop, gait=run)"],
}
check("recipe: valid semantic recipe accepted", schema.validate_recipe(good_recipe)["architecture"] == "als-gasp")

for label, bad in [
    ("rejects /Game/ path", {**good_recipe, "notes": "/Game/Characters/Hero"}),
    ("rejects Windows path", {**good_recipe, "notes": r"D:\AnmationBP\Hero.uasset"}),
    ("rejects literal foot_l", {**good_recipe, "notes": "attach to foot_l"}),
    ("rejects literal bone in rig_slots", {**good_recipe, "rig_slots": {"x": "@propulsion.foot_l"}}),
]:
    try:
        schema.validate_recipe(bad)
        check(f"recipe: {label}", False, "unexpectedly passed")
    except schema.RecipeValidationError:
        check(f"recipe: {label}", True)

good_ext = {
    "schema": "animloco.extension/1",
    "architecture": "als",
    "name": "Slide",
    "clips": ["@clip(role=slide)", "@clip(role=slide, stance=crouch)"],
}
check("extension: valid Slide spec accepted", schema.validate_extension_spec(good_ext)["name"] == "Slide")

# --- 4. CLI multi-port isolation & subcommand parsing
for ok_port in (8011, 8017, 8029):
    check(f"cli: accepts port {ok_port}", animloco_cli.validate_animloco_port(ok_port) == ok_port)
for bad_port in (8000, 8010, 8030):
    try:
        animloco_cli.validate_animloco_port(bad_port)
        check(f"cli: rejects port {bad_port}", False)
    except animloco_cli.AnimLocoCliError:
        check(f"cli: rejects port {bad_port}", True)

check("cli: endpoint(8019) works without 8013/8023 conflict", animloco_cli.endpoint(8019) == "http://127.0.0.1:8019/mcp")
parser = animloco_cli.build_parser()
for argv in [
    ["deploy-plugin", "--project", "Game.uproject", "--copy"],
    ["build-plugin", "--project", "Game.uproject", "--port", "8019"],
    ["editor", "status", "--project", "Game.uproject", "--port", "8021"],
    ["intake", "--project", "Game.uproject", "--port", "8012", "--skeleton", "AUTO", "--anim-roots", "/Game/Raw", "--out", "out.json"],
    ["distill", "--arch", "gasp", "--project", "Game.uproject", "--port", "8014", "--out-recipe", "r.json"],
    ["reconstruct", "--arch", "als", "--project", "Game.uproject", "--port", "8015", "--recipe", "r.json", "--pairing", "p.json", "--target-root", "/Game/_AnimBuild/Dog_ALS"],
    ["extend", "--arch", "als", "--project", "Game.uproject", "--port", "8016", "--target-root", "/Game/_AnimBuild/Dog_ALS", "--spec", "s.json", "--anim-roots", "/Game/Raw/Slide"],
    ["bootstrap-clean-hub", "--destination", "D:/TempHub", "--port", "8017", "--with-dog-and-fish"],
    ["verify", "--mode", "full-gate", "--project", "Game.uproject", "--port", "8018", "--report", "rep.json"],
]:
    ns = parser.parse_args(argv)
    check(f"cli: parses {argv[0]}", ns.command == argv[0])

with tempfile.TemporaryDirectory() as tmp:
    rc = animloco_cli.main(["bootstrap-clean-hub", "--destination", tmp, "--port", "8017", "--with-dog-and-fish"])
    check("cli: bootstrap-clean-hub emits dog+fish manifests", rc == 0 and (Path(tmp) / "SyntheticManifests" / "dog-pairing-manifest.json").is_file() and (Path(tmp) / "SyntheticManifests" / "fish-pairing-manifest.json").is_file())

# --- 5. T6 kinematic curve auto-baker
dog_walk = next(c for c in dog_spec["clips"] if c["name"] == "Dog_Walk")
baked = curve_baker.bake_curves_from_tracks(dog_walk, pd, stance="stand", gait="trot")
for req in ("Feet_Position", "Weight_Gait", "BasePose_N", "BasePose_CLF", "Enable_Transition", "RotationAmount", "Layering_Legs", "Layering_Pelvis", "Enable_HandIK_L", "Enable_HandIK_R"):
    check(f"curve_baker: emits {req}", req in baked["curves"], list(baked["curves"].keys()))
check("curve_baker: Weight_Gait == 2.0 for trot", baked["curves"]["Weight_Gait"][0] == 2.0)
check("curve_baker: emits sync markers on foot plants", baked["marker_count"] > 0, baked["marker_count"])

# --- 6. T7 triple iron gate helpers
check("gate: rejects AAnimBuildALSCharacter parent", gate_audit.audit_generated_blueprint_record({"asset": "/Game/_AnimBuild/BP_Bad", "parent_class": "/Script/AnimBuildRuntime.AnimBuildALSCharacter"})["status"] == "FAIL")
check("gate: rejects AnimGraphNode_AnimBuildLayering", gate_audit.audit_generated_blueprint_record({"asset": "/Game/_AnimBuild/ABP_Bad", "parent_class": "/Script/Engine.AnimInstance", "node_classes": ["AnimGraphNode_AnimBuildLayering"]})["status"] == "FAIL")
check("gate: passes pure native Engine AnimInstance", gate_audit.audit_generated_blueprint_record({"asset": "/Game/_AnimBuild/ABP_Good", "parent_class": "/Script/Engine.AnimInstance", "node_classes": ["AnimGraphNode_LayeredBoneBlend", "AnimGraphNode_StateMachine"]})["status"] == "PASS")
check("gate: dependency firewall blocks source ChooserTable ref", gate_audit.audit_dependency_firewall([{"source": "/Game/_AnimBuild/ABP_X", "dependency": "/GASPALS/Choosers/CHT_Orig", "dependency_class": "ChooserTable"}])["status"] == "FAIL")
check("gate: dependency firewall allows /Game/_AnimBuild/ internal ref", gate_audit.audit_dependency_firewall([{"source": "/Game/_AnimBuild/ABP_X", "dependency": "/Game/_AnimBuild/CHT_New", "dependency_class": "ChooserTable"}])["status"] == "PASS")
check("gate: cold-boot log flags LoadErrors & compile error", gate_audit.audit_cold_boot_log("LoadErrors: 2\nBlueprint failed to compile\nLogBlueprint: Error: Broken")["total_errors"] == 3)
check("gate: cold-boot log passes clean log", gate_audit.audit_cold_boot_log("LoadErrors: 0\nLogInit: Display: Engine initialized")["status"] == "PASS")

print(f"\nSTAGE0 TESTS: {len(FAILS)} failed" if FAILS else "\nSTAGE0 TESTS: ALL PASSED")
raise SystemExit(1 if FAILS else 0)
