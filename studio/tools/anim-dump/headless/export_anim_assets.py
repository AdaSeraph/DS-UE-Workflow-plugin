"""Headless L0 export of a project's animation-decision assets.

Run inside the editor (UnrealEditor-Cmd -run=pythonscript -script=...), never
as a plain Python program. Writes, under OUT_DIR:

  manifest.json      every asset under ROOTS whose class is in CLASSES
  t3d/<class>/<package path>.t3d  ObjectExporterT3D text of each asset (reflected
                     UPROPERTYs incl. FInstancedStruct columns / results)
  report.json        per-asset status: exported | failed(<reason>)

Nothing is judged here: the report lists what ran and what did not, and a
failed export is recorded by name (studio rule: helpers emit observations).

Settings come from environment variables so the same file runs on any project:
  ANIM_DUMP_OUT     output directory (default <Project>/Saved/AnimDistill)
  ANIM_DUMP_ROOTS   ';'-separated content roots (default /Game)
  ANIM_DUMP_CLASSES ';'-separated class names (default: DEFAULT_CLASSES)
"""
import json
import os

import unreal

DEFAULT_CLASSES = [
    "ChooserTable", "ProxyTable", "ProxyAsset",
    "PoseSearchSchema", "PoseSearchDatabase", "PoseSearchNormalizationSet",
    "AnimBlueprint", "AnimLayerInterface" ,
    "BlendSpace", "BlendSpace1D", "AimOffsetBlendSpace",
    "MultiAnimAsset", "PoseSearchInteractionAsset",
]

OUT_DIR = os.environ.get("ANIM_DUMP_OUT") or os.path.join(
    unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_saved_dir()), "AnimDistill")
ROOTS = [r for r in os.environ.get("ANIM_DUMP_ROOTS", "/Game").split(";") if r]
CLASSES = [c for c in os.environ.get("ANIM_DUMP_CLASSES", ";".join(DEFAULT_CLASSES)).split(";") if c]


def _write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)


def main():
    reg = unreal.AssetRegistryHelpers.get_asset_registry()
    reg.wait_for_completion()
    manifest, report = [], []
    for root in ROOTS:
        for a in reg.get_assets_by_path(root, recursive=True):
            cls = str(a.asset_class_path.asset_name)
            if cls not in CLASSES:
                continue
            path = str(a.package_name)
            manifest.append({"path": path, "class": cls, "name": str(a.asset_name)})
            # Name by package path: two assets may share a name in different folders.
            out = os.path.join(OUT_DIR, "t3d", cls, *path.strip("/").split("/")) + ".t3d"
            os.makedirs(os.path.dirname(out), exist_ok=True)
            try:
                obj = a.get_asset()
                task = unreal.AssetExportTask()
                task.object = obj
                task.filename = out
                task.automated = True
                task.prompt = False
                task.replace_identical = True
                ok = unreal.Exporter.run_asset_export_task(task)
                if ok and os.path.exists(out):
                    report.append({"path": path, "status": "exported", "bytes": os.path.getsize(out)})
                else:
                    report.append({"path": path, "status": "failed", "reason": "no exporter wrote a file"})
            except Exception as e:  # recorded, never swallowed
                report.append({"path": path, "status": "failed", "reason": repr(e)})
    _write(os.path.join(OUT_DIR, "manifest.json"), manifest)
    _write(os.path.join(OUT_DIR, "report.json"), report)
    done = sum(1 for r in report if r["status"] == "exported")
    unreal.log("ANIM_DUMP RESULT exported=%d failed=%d out=%s" % (done, len(report) - done, OUT_DIR))


main()
