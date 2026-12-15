# Runs INSIDE the editor (AnimBuildRuntime plugin). Writes PARAMS["actions"] (build_action.runtime_specs) into
# <folder>/DA_<name>_Actions, a UAnimBuildActionSet, and gives it to the character Blueprint PARAMS["character"].
# Writes ONLY under /Game/_AnimBuild/. Re-running rewrites the asset in place.
import json
import unreal

EA = unreal.EditorAssetLibrary
P = PARAMS
F = P["folder"]
if not F.startswith("/Game/_AnimBuild/") or not P["character"].startswith("/Game/_AnimBuild/"):
    raise RuntimeError(f"refusing to write outside /Game/_AnimBuild/: {F} {P['character']}")
name = f"DA_{P['name']}_Actions"
path = f"{F}/{name}"


def cond(d):
    c = unreal.AnimBuildActionCondition()
    for k, v in d.items():
        c.set_editor_property(k, getattr(unreal.AnimBuildTri, v) if isinstance(v, str) else float(v))
    return c


def key(n):
    k = unreal.Key()
    k.import_text(n)
    if str(k.export_text()) in ("", "None"):
        raise RuntimeError(f"unknown key {n!r}")
    return k


asset = unreal.load_asset(path) if EA.does_asset_exist(path) else None
if asset is None:
    f = unreal.DataAssetFactory()
    f.set_editor_property("data_asset_class", unreal.AnimBuildActionSet)
    asset = unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, F, unreal.AnimBuildActionSet, f)
if not isinstance(asset, unreal.AnimBuildActionSet):
    raise RuntimeError(f"could not create {path}")

specs = []
for a in P["actions"]:
    s = unreal.AnimBuildActionSpec()
    s.set_editor_property("name", a["name"])
    s.set_editor_property("input_action", a["input_action"])
    s.set_editor_property("keys", [key(k) for k in a["keys"]])
    s.set_editor_property("start_if", cond(a["start_if"]))
    s.set_editor_property("auto_start", bool(a["auto_start"]))
    s.set_editor_property("start_when", cond(a["start_when"]))
    s.set_editor_property("interrupts", a["interrupts"])
    s.set_editor_property("movement", getattr(unreal.AnimBuildMovementOwner, a["movement"]))
    mp = unreal.AnimBuildMovementParams()
    for k, v in a["movement_params"].items():
        mp.set_editor_property(k, v)
    mp.set_editor_property("entry_direction", getattr(unreal.AnimBuildEntryDirection, a["entry_direction"]))
    s.set_editor_property("movement_params", mp)
    variants = []
    for m in a["montages"]:
        v = unreal.AnimBuildMontageVariant()
        v.set_editor_property("when", cond(m["when"]))
        mont = unreal.load_asset(m["montage"].split(".")[0])
        if not isinstance(mont, unreal.AnimMontage):
            raise RuntimeError(f"not a montage: {m['montage']}")
        v.set_editor_property("montage", mont)
        variants.append(v)
    s.set_editor_property("montages", variants)
    phases = []
    for p in a["phases"]:
        ph = unreal.AnimBuildActionPhase()
        ph.set_editor_property("name", p["name"])
        ph.set_editor_property("when", cond(p["when"]))
        ph.set_editor_property("chooser_id", int(p["chooser_id"]))
        ph.set_editor_property("interrupt_on_enter", bool(p["interrupt_on_enter"]))
        rules = []
        for b in p["blend_rules"]:
            r = unreal.AnimBuildBlendRule()
            r.set_editor_property("when", cond(b["when"]))
            r.set_editor_property("time", float(b["time"]))
            rules.append(r)
        ph.set_editor_property("blend_rules", rules)
        phases.append(ph)
    s.set_editor_property("phases", phases)
    s.set_editor_property("allow_overlay", bool(a["allow_overlay"]))
    s.set_editor_property("exit_any", [cond(c) for c in a["exit_any"]])
    s.set_editor_property("max_duration", float(a["max_duration"]))
    s.set_editor_property("min_duration", float(a["min_duration"]))
    specs.append(s)
asset.set_editor_property("actions", specs)
EA.save_asset(path, only_if_is_dirty=False)

# read back what the runtime will see
back = [{"name": str(s.get_editor_property("name")), "phases": [(str(p.get_editor_property("name")), p.get_editor_property("chooser_id"))
                                                               for p in s.get_editor_property("phases")],
         "keys": [str(k.export_text()) for k in s.get_editor_property("keys")],
         "montages": [v.get_editor_property("montage").get_name() for v in s.get_editor_property("montages")],
         "movement": str(s.get_editor_property("movement"))} for s in asset.get_editor_property("actions")]

character = None
bp = unreal.load_asset(P["character"]) if EA.does_asset_exist(P["character"]) else None
def component_templates(bp):
    sds = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem)
    out = []
    for h in sds.k2_gather_subobject_data_for_blueprint(bp):
        o = unreal.SubobjectDataBlueprintFunctionLibrary.get_object(unreal.SubobjectDataBlueprintFunctionLibrary.get_data(h))
        out.append((h, o))
    return sds, out


if bp:
    cdo = unreal.get_default_object(bp.generated_class())
    if isinstance(cdo, unreal.AnimBuildCharacter):
        cdo.set_editor_property("action_set", asset)
        unreal.BlueprintEditorLibrary.compile_blueprint(bp)
        EA.save_asset(P["character"], only_if_is_dirty=False)
        character = P["character"] if unreal.get_default_object(bp.generated_class()).get_editor_property("action_set") == asset else None
    elif isinstance(cdo, unreal.Character):
        # any other character (the ALS branch's): an action component in its Blueprint, holding the set; its actions
        # start through TryStartAction (an ability's route), its keys are the character's own business
        sds, comps = component_templates(bp)
        comp = next((o for _, o in comps if isinstance(o, unreal.AnimBuildActionComponent)), None)
        if comp is None:
            params = unreal.AddNewSubobjectParams(parent_handle=comps[0][0], new_class=unreal.AnimBuildActionComponent, blueprint_context=bp)
            handle, fail = sds.add_new_subobject(params)
            if fail and str(fail):
                raise RuntimeError(f"could not add the action component to {P['character']}: {fail}")
            comp = unreal.SubobjectDataBlueprintFunctionLibrary.get_object(unreal.SubobjectDataBlueprintFunctionLibrary.get_data(handle))
        comp.set_editor_property("action_set", asset)
        unreal.BlueprintEditorLibrary.compile_blueprint(bp)
        EA.save_asset(P["character"], only_if_is_dirty=False)
        _, comps = component_templates(bp)
        character = P["character"] if any(isinstance(o, unreal.AnimBuildActionComponent) and o.get_editor_property("action_set") == asset
                                           for _, o in comps) else None
print(json.dumps({"asset": path, "actions": len(back), "read_back": back, "character": character}))
