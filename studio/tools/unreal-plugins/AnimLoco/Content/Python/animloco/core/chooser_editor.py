# Runs INSIDE the editor (AnimBuildEditor plugin). Builds the database chooser described by PARAMS["rows"] and points
# the motion-matching ABP at it: reparent to UAnimBuildMotionMatchingAnimInstance, set DatabaseChooser.
# Writes ONLY under /Game/_AnimBuild/.
import json
import unreal

EA = unreal.EditorAssetLibrary
C = unreal.AnimBuildChooserLibrary
P = PARAMS
F = P["folder"]
if not F.startswith("/Game/_AnimBuild/"):
    raise RuntimeError(f"refusing to write outside /Game/_AnimBuild/: {F}")
# a freshly started editor may still be scanning, and while PIE runs EditorAssetLibrary answers "no" for every asset:
# either way every database would read as absent and the chooser be written empty (2026-11-20)
if unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world():
    raise RuntimeError("PIE is running: stop it first (EditorAssetLibrary sees no assets during PIE)")
unreal.AssetRegistryHelpers.get_asset_registry().wait_for_completion()
ctx = unreal.AnimBuildMotionMatchingAnimInstance.static_class()
name = f"CHT_{P['name']}_Databases"
cht = C.create_chooser_table(F, name, ctx)
for col in P["columns"]:
    (C.add_float_range_column if col["type"] == "float" else C.add_bool_column)(cht, col["property"])
rows, missing, skipped = 0, [], []
for r in P["rows"]:
    db = unreal.load_asset(r["database"]) if EA.does_asset_exist(r["database"]) else None
    if not db:
        (skipped if r.get("optional") else missing).append(r["database"])
        continue
    if C.add_chooser_row(cht, db, r["cells"]) < 0:
        raise RuntimeError(f"row does not fit the columns: {r}")
    rows += 1
compiled = list(C.compile_chooser(cht))
EA.save_asset(f"{F}/{name}", only_if_is_dirty=False)

abp_path = f"{F}/ABP_{P['name']}"
abp = unreal.load_asset(abp_path)
unreal.BlueprintEditorLibrary.reparent_blueprint(abp, ctx)
unreal.BlueprintEditorLibrary.compile_blueprint(abp)
unreal.get_default_object(abp.generated_class()).set_editor_property("database_chooser", cht)
unreal.BlueprintEditorLibrary.compile_blueprint(abp)
EA.save_asset(abp_path, only_if_is_dirty=False)
print(json.dumps({"chooser": f"{F}/{name}", "rows": rows, "missing": missing, "optional_absent": skipped, "columns": compiled,
                  "abp_on_chooser_parent": isinstance(unreal.get_default_object(abp.generated_class()),
                                                      unreal.AnimBuildMotionMatchingAnimInstance)}))
