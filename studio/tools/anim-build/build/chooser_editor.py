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
ctx = unreal.AnimBuildMotionMatchingAnimInstance.static_class()
name = f"CHT_{P['name']}_Databases"
cht = C.create_chooser_table(F, name, ctx)
columns = list(P["columns"])
if P.get("skip_optional_columns", False):
    optional = {"bIsSliding", "bJustExitedSlide", "TargetSpeed", "GaitIndex"}
    columns = [col for col in columns if col["property"] not in optional]
for col in columns:
    (C.add_float_range_column if col["type"] == "float" else C.add_bool_column)(cht, col["property"])
rows, missing, skipped = 0, [], []
for r in P["rows"]:
    db = unreal.load_asset(r["database"]) if EA.does_asset_exist(r["database"]) else None
    if not db:
        (skipped if r.get("optional") else missing).append(r["database"])
        continue
    if C.add_chooser_row(cht, db, r["cells"][:len(columns)]) < 0:
        raise RuntimeError(f"row does not fit the columns: {r}")
    rows += 1
compiled = list(C.compile_chooser(cht))
EA.save_asset(f"{F}/{name}", only_if_is_dirty=False)

abp_path = f"{F}/ABP_{P['name']}"
abp = unreal.load_asset(abp_path)
unreal.BlueprintEditorLibrary.reparent_blueprint(abp, ctx)
unreal.BlueprintEditorLibrary.compile_blueprint(abp)
abp_cdo = unreal.get_default_object(abp.generated_class())
abp_cdo.set_editor_property("database_chooser", cht)
if P.get("gait_speeds") and hasattr(abp_cdo, "get_editor_property"):
    try:
        abp_cdo.set_editor_property("gait_speeds", P["gait_speeds"])
    except Exception:
        # UE 5.8 sample branches can omit this optional helper property while
        # keeping the chooser and database bindings fully functional.
        pass
unreal.BlueprintEditorLibrary.compile_blueprint(abp)
EA.save_asset(abp_path, only_if_is_dirty=False)
print(json.dumps({"chooser": f"{F}/{name}", "rows": rows, "missing": missing, "optional_absent": skipped, "columns": compiled,
                  "abp_on_chooser_parent": isinstance(unreal.get_default_object(abp.generated_class()),
                                                      unreal.AnimBuildMotionMatchingAnimInstance)}))
