"""Headless AnimGraph topology dump through BlueprintDumpTool's DumpAnimBP command.

Run inside the editor (UnrealEditor-Cmd -run=pythonscript -script=...). Needs the
BlueprintDumpTool plugin built and enabled (bash tools/mcp/setup-mcp.sh blueprint-dump).

For every AnimBlueprint under ANIM_DUMP_ROOTS (default /Game) it runs
`DumpAnimBP <package path>` and checks that <Project>/Saved/AnimBPDumps/<Name>_Dump.txt
was written *by this run* (mtime after the command). Writes report.json next to the dumps
and logs one line: ANIM_DUMP RESULT exported=<n> failed=<n> out=<dir>.
A missing console command is reported as failed for every asset, never as "nothing to dump".
"""
import json
import os
import time

import unreal

ROOTS = [r for r in os.environ.get("ANIM_DUMP_ROOTS", "/Game").split(";") if r]
OUT_DIR = os.path.join(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_saved_dir()), "AnimBPDumps")


def main():
    reg = unreal.AssetRegistryHelpers.get_asset_registry()
    reg.wait_for_completion()
    world = None
    report = []
    for root in ROOTS:
        for a in reg.get_assets_by_path(root, recursive=True):
            if str(a.asset_class_path.asset_name) != "AnimBlueprint":
                continue
            path, name = str(a.package_name), str(a.asset_name)
            target = os.path.join(OUT_DIR, name + "_Dump.txt")
            started = time.time()
            unreal.SystemLibrary.execute_console_command(world, "DumpAnimBP " + path)
            if os.path.exists(target) and os.path.getmtime(target) >= started - 1:
                report.append({"path": path, "status": "exported", "file": target, "bytes": os.path.getsize(target)})
            else:
                report.append({"path": path, "status": "failed",
                               "reason": "no fresh %s_Dump.txt (is BlueprintDumpTool enabled and built?)" % name})
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(os.path.join(OUT_DIR, "report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1)
    done = sum(1 for r in report if r["status"] == "exported")
    unreal.log("ANIM_DUMP RESULT exported=%d failed=%d out=%s" % (done, len(report) - done, OUT_DIR))


main()
