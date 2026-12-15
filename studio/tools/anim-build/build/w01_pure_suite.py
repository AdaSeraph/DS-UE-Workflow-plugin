"""Build and verify the W01 PureGASP and PureWalker suites through MCP.

The host process only sequences MCP-backed editor scripts.  All Unreal asset
creation happens inside the GameAnimationSample-2 editor on port 8011.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path


HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent
ROOT = TOOLS.parent.parent
DEFAULT_URL = "http://127.0.0.1:8011/mcp"
UEFN_SKELETON = "/Game/Characters/UEFN_Mannequin/Meshes/SK_UEFN_Mannequin.SK_UEFN_Mannequin"
UEFN_MESH = "/Game/Characters/UEFN_Mannequin/Meshes/SKM_UEFN_Mannequin.SKM_UEFN_Mannequin"
MECH_SKELETON = "/Game/IsolatedExamples/Locomotor/Mech/Meshes/SK_Mech.SK_Mech"
MECH_MESH = "/Game/IsolatedExamples/Locomotor/Mech/Meshes/SKM_Mech.SKM_Mech"


def run(command: list[str], cwd: Path) -> str:
    env = os.environ.copy()
    env["ANIM_BUILD_MCP_PORT"] = "8011"
    completed = subprocess.run(command, cwd=cwd, env=env, text=True, capture_output=True)
    output = (completed.stdout or "") + (completed.stderr or "")
    if completed.returncode:
        raise RuntimeError(f"command failed ({completed.returncode})\n{output[-4000:]}")
    return output


def run_editor(script: str, params: dict, folders: list[str]) -> dict:
    command = [sys.executable, str(TOOLS / "run_editor.py"), str(HERE / script), "--url", DEFAULT_URL,
               "--params", json.dumps(params, ensure_ascii=False)]
    for folder in folders:
        command.extend(["--may-write", folder])
    raw = run(command, ROOT)
    lines = [line for line in raw.splitlines() if line.strip()]
    return json.loads(lines[-1]) if lines and lines[-1].startswith(("{", "[")) else {"output": raw}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--skip-build", action="store_true")
    args = parser.parse_args()
    gasp_folder = "/Game/_AnimBuild/W01_PureGASP"
    walker_folder = "/Game/_AnimBuild/W01_PureWalker"
    if not args.skip_build:
        run([sys.executable, str(HERE / "build_posesearch.py"), r"D:\AnmationBP\_distill\intake\gasp2",
             UEFN_SKELETON, "--folder", gasp_folder, "--name", "PureGASP", "--combine", "Neutral_Stand",
             "--url", args.url], ROOT)
        run([sys.executable, str(HERE / "build_mm.py"), r"D:\AnmationBP\_distill\intake\gasp2", UEFN_SKELETON,
             "--folder", gasp_folder, "--name", "PureGASP", "--database",
             f"{gasp_folder}/PSD_PureGASP_Neutral_Stand_Locomotion", "--gasp-chain", "--url", args.url], ROOT)
        run([sys.executable, str(HERE / "build_chooser.py"), r"D:\AnmationBP\_distill\intake\gasp2", UEFN_SKELETON,
             "--folder", gasp_folder, "--name", "PureGASP", "--prefix", "Neutral_Stand", "--url", args.url], ROOT)
        run([sys.executable, str(HERE / "build_procedural.py"), r"D:\AnmationBP\_distill\intake\mech", MECH_SKELETON,
             "--folder", walker_folder, "--name", "PureWalker", "--url", args.url], ROOT)

    runtime = run_editor(
        "runtime_host_editor.py",
        {
            "folder": gasp_folder,
            "blueprint_name": "BP_PureGASP",
            "game_mode_name": "GM_PureGASP",
            "parent_class": "/Game/Blueprints/CBP_SandboxCharacter_CMC.CBP_SandboxCharacter_CMC_C",
            "mesh": UEFN_MESH,
            "skeleton": UEFN_SKELETON,
            "anim_class": f"{gasp_folder}/ABP_PureGASP.ABP_PureGASP_C",
            "empty_blueprint_name": "BP_PureGASP_EmptyHost",
            "empty_anim_blueprint_name": "ABP_PureGASP_Empty",
            "empty_anim_class": f"{gasp_folder}/ABP_PureGASP_Empty.ABP_PureGASP_Empty_C",
            "control_rig_name": "CR_PureGASP",
            "skeleton_mesh": UEFN_MESH,
            "reference_rig": "/Game/Characters/UEFN_Mannequin/Rigs/CR_UEFN_Mannequin_FullBodyIK.CR_UEFN_Mannequin_FullBodyIK",
            "capsule_half_height": 46.6,
            "capsule_radius": 23.3,
            "mesh_relative_location": [0, 0, -46.6],
            "mesh_yaw": -90.0,
            "start_z": 70.0,
            "levels": [
                {"name": "L_PureGASP_Flat", "slope": False},
                {"name": "L_PureGASP_Slope15", "slope": True},
                {"name": "L_PureGASP_Empty", "slope": False},
            ],
        },
        [gasp_folder],
    )
    walker_runtime = run_editor(
        "runtime_host_editor.py",
        {
            "folder": walker_folder,
            "blueprint_name": "BP_PureWalker",
            "game_mode_name": "GM_PureWalker",
            "parent_class": "/Game/IsolatedExamples/Locomotor/BP_Walker.BP_Walker_C",
            "mesh": MECH_MESH,
            "skeleton": MECH_SKELETON,
            "anim_class": f"{walker_folder}/ABP_PureWalker.ABP_PureWalker_C",
            "control_rig_name": "CR_PureWalker",
            "skeleton_mesh": MECH_MESH,
            "reference_rig": "/Game/IsolatedExamples/Locomotor/Mech/Rigs/CR_Mech.CR_Mech",
            "capsule_half_height": 96.5,
            "capsule_radius": 48.2,
            "mesh_relative_location": [0, 0, -96.5],
            "mesh_yaw": -90.0,
            "start_z": 120.0,
            "levels": [
                {"name": "L_PureWalker_Flat", "slope": False},
                {"name": "L_PureWalker_Slope15", "slope": True},
            ],
        },
        [walker_folder],
    )
    verify = run_editor(
        "verify_w01_editor.py",
        {
            "valid_assets": [
                f"{gasp_folder}/BP_PureGASP", f"{gasp_folder}/ABP_PureGASP",
                f"{gasp_folder}/CHT_PureGASP_Databases", f"{gasp_folder}/CR_PureGASP",
                f"{walker_folder}/BP_PureWalker", f"{walker_folder}/ABP_PureWalker",
                f"{walker_folder}/CR_PureWalker",
            ],
            "empty_assets": [f"{gasp_folder}/ABP_PureGASP_Empty"],
        },
        [gasp_folder, walker_folder],
    )
    print(json.dumps({"runtime": runtime, "walker_runtime": walker_runtime, "verify": verify}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
