"""Build 100% engine-native WBP_CleanDistillHub (/Script/UMG.UserWidget) top switcher & telemetry bar.

Uses UE 5.8 WidgetService so the widget tree, colors, labels, and all 6 OnClicked button handlers
are cleanly authored, compiled with 0 errors, and mounted from PC_CleanDistillHub::BeginPlay.
"""
import json
import unreal

HUB_ROOT = "/Game/_AnimBuild/Hub"
WBP_NAME = "WBP_CleanDistillHub"
WBP_PATH = f"{HUB_ROOT}/{WBP_NAME}"
PC_PATH = f"{HUB_ROOT}/PC_CleanDistillHub"
PC_CLS = f"{PC_PATH}.PC_CleanDistillHub_C"

EA = unreal.EditorAssetLibrary
AT = unreal.AssetToolsHelpers.get_asset_tools()
GC = unreal.AnimLocoGaspCoreLibrary
GL = unreal.AnimBuildGraphLibrary
B = unreal.BlueprintService
WS = unreal.WidgetService


def jcall(fn, payload):
    raw = fn(json.dumps(payload, ensure_ascii=False))
    data = json.loads(raw)
    if not data.get("ok"):
        raise RuntimeError(f"Bridge failed: {data}")
    return data


def wire(bp_path, graph, src, sp, dst, dp):
    if B.connect_nodes(bp_path, graph, src, sp, dst, dp):
        return
    jcall(GC.spawn_and_wire_k2_nodes, {
        "blueprint": bp_path, "graph": graph,
        "links": [{"source_id": src, "source_pin": sp, "target_id": dst, "target_pin": dp}],
        "target_path": bp_path, "dry_run": False,
    })


def add_call(bp_path, graph, cls_path, fn_name, x, y, pin_defaults=None):
    return jcall(GC.add_k2_call_function_node, {
        "blueprint": bp_path, "graph": graph, "class_path": cls_path,
        "function_name": fn_name, "x": x, "y": y,
        "pin_defaults": pin_defaults or {}, "target_path": bp_path, "dry_run": False,
    })["id"]


def add_var(bp_path, graph, vname, is_set, x, y, pin_defaults=None, class_path=""):
    return jcall(GC.add_k2_variable_node, {
        "blueprint": bp_path, "graph": graph, "variable": vname,
        "class_path": class_path, "is_set": is_set,
        "x": x, "y": y, "pin_defaults": pin_defaults or {}, "target_path": bp_path, "dry_run": False,
    })["id"]


def ensure_comp(ctype, cname, parent="", is_var=True):
    if not WS.widget_exists(WBP_PATH, cname):
        res = WS.add_component(WBP_PATH, ctype, cname, parent, is_var, -1)
        if not res.success:
            raise RuntimeError(f"add_component {cname} failed: {res}")


if EA.does_asset_exist(WBP_PATH):
    wbp = unreal.load_asset(WBP_PATH)
else:
    wf = unreal.WidgetBlueprintFactory()
    wf.set_editor_property("parent_class", unreal.UserWidget)
    wbp = AT.create_asset(WBP_NAME, HUB_ROOT, unreal.WidgetBlueprint, wf)
if not wbp:
    raise RuntimeError(f"Failed creating {WBP_PATH}")

# 1. Build clean native UMG hierarchy via WidgetService
ensure_comp("CanvasPanel", "RootCanvas", "", False)
ensure_comp("Border", "TopBarBorder", "RootCanvas", False)
WS.set_property(WBP_PATH, "TopBarBorder", "BrushColor", "(R=0.04,G=0.07,B=0.12,A=0.84)")
WS.set_property(WBP_PATH, "TopBarBorder", "Padding", "(Left=10.0,Top=6.0,Right=10.0,Bottom=6.0)")
WS.set_property(WBP_PATH, "TopBarBorder", "Slot.LayoutData.Anchors", "(Minimum=(X=0.0,Y=0.0),Maximum=(X=1.0,Y=0.0))")
WS.set_property(WBP_PATH, "TopBarBorder", "Slot.LayoutData.Offsets", "(Left=16.0,Top=12.0,Right=16.0,Bottom=48.0)")
ensure_comp("HorizontalBox", "TopBarRow", "TopBarBorder", False)

BUTTONS = [
    ("Btn_GASP",    "7:GASP",   "(R=0.18,G=0.45,B=0.72,A=1.0)", "OnClick_GASP",    "SwitchArch",    "ArchIdx",    "0"),
    ("Btn_ALS",     "8:ALS",    "(R=0.20,G=0.56,B=0.36,A=1.0)", "OnClick_ALS",     "SwitchArch",    "ArchIdx",    "1"),
    ("Btn_ALSGASP", "9:HYBRID", "(R=0.64,G=0.36,B=0.16,A=1.0)", "OnClick_ALSGASP", "SwitchArch",    "ArchIdx",    "2"),
    ("Btn_Human",   "U:Human",  "(R=0.32,G=0.36,B=0.44,A=1.0)", "OnClick_Human",   "SwitchSpecies", "SpeciesIdx", "0"),
    ("Btn_Dog",     "I:Dog",    "(R=0.55,G=0.38,B=0.22,A=1.0)", "OnClick_Dog",     "SwitchSpecies", "SpeciesIdx", "1"),
    ("Btn_Fish",    "O:Fish",   "(R=0.10,G=0.52,B=0.68,A=1.0)", "OnClick_Fish",    "SwitchSpecies", "SpeciesIdx", "2"),
]
for bname, label, col, _, _, _, _ in BUTTONS:
    ensure_comp("Button", bname, "TopBarRow", True)
    WS.set_property(WBP_PATH, bname, "BackgroundColor", col)
    WS.set_property(WBP_PATH, bname, "Slot.Padding", "(Left=3.0,Top=0.0,Right=3.0,Bottom=0.0)")
    if not WS.set_property(WBP_PATH, bname, "IsFocusable", "false"):
        WS.set_property(WBP_PATH, bname, "bIsFocusable", "false")
    ensure_comp("TextBlock", f"Txt_{bname}", bname, False)
    WS.set_property(WBP_PATH, f"Txt_{bname}", "Text", label)

ensure_comp("TextBlock", "Txt_Telemetry", "TopBarRow", True)
WS.set_property(WBP_PATH, "Txt_Telemetry", "Text", "Human x GASP | Live | [7/8/9] Arch | [U/I/O] Species | [[]/[]] Overlay | [C/Ctrl] Slide/Crouch | [Tab] Cursor")
WS.set_property(WBP_PATH, "Txt_Telemetry", "Slot.Padding", "(Left=14.0,Top=6.0,Right=8.0,Bottom=4.0)")

unreal.BlueprintEditorLibrary.compile_blueprint(wbp)

# 2. Member variables & SetTelemetry + 6 click handler functions
jcall(GC.manage_blueprint_variables, {
    "blueprint": WBP_PATH, "target_path": WBP_PATH,
    "variables": [
        {"name": "CachedPC", "type": PC_CLS},
        {"name": "TelemetryText", "type": "string", "default": "Human x GASP | Live"},
    ],
    "dry_run": False,
})
unreal.BlueprintEditorLibrary.compile_blueprint(wbp)

existing_graphs = {str(g.graph_name) for g in B.list_graphs(WBP_PATH)}
if "SetTelemetry" not in existing_graphs:
    B.create_function_graph(WBP_PATH, "SetTelemetry")
    B.add_function_parameter(WBP_PATH, "SetTelemetry", "NewText", "string", False)
    unreal.BlueprintEditorLibrary.compile_blueprint(wbp)
    st_ent = next(str(n.node_id) for n in B.get_nodes_in_graph(WBP_PATH, "SetTelemetry", 0, "", False) if "FunctionEntry" in str(n.node_type))
    g_tb = add_var(WBP_PATH, "SetTelemetry", "Txt_Telemetry", False, -160, 120)
    cv_t = add_call(WBP_PATH, "SetTelemetry", "/Script/Engine.KismetTextLibrary", "Conv_StringToText", 20, 120)
    st_t = add_call(WBP_PATH, "SetTelemetry", "/Script/UMG.TextBlock", "SetText", 240, 0)
    wire(WBP_PATH, "SetTelemetry", st_ent, "NewText", cv_t, "InString")
    wire(WBP_PATH, "SetTelemetry", st_ent, "then", st_t, "execute")
    wire(WBP_PATH, "SetTelemetry", g_tb, "Txt_Telemetry", st_t, "self")
    wire(WBP_PATH, "SetTelemetry", cv_t, "ReturnValue", st_t, "InText")

# Create & bind all 6 click handler functions -> CachedPC.SwitchArch / SwitchSpecies!
bound_buttons = []
for bname, _, _, hfn, pc_fn, arg_k, arg_v in BUTTONS:
    if hfn not in existing_graphs:
        B.create_function_graph(WBP_PATH, hfn)
        unreal.BlueprintEditorLibrary.compile_blueprint(wbp)
        ent = next(str(n.node_id) for n in B.get_nodes_in_graph(WBP_PATH, hfn, 0, "", False) if "FunctionEntry" in str(n.node_type))
        g_pc = add_var(WBP_PATH, hfn, "CachedPC", False, -160, 120)
        isv = add_call(WBP_PATH, hfn, "/Script/Engine.KismetSystemLibrary", "IsValid", 40, 120)
        br = B.create_node_by_key(WBP_PATH, hfn, "NODE K2Node_IfThenElse", 220, 0)
        c_sw = add_call(WBP_PATH, hfn, PC_CLS, pc_fn, 440, 0, {arg_k: arg_v})
        wire(WBP_PATH, hfn, g_pc, "CachedPC", isv, "Object")
        wire(WBP_PATH, hfn, ent, "then", br, "execute")
        wire(WBP_PATH, hfn, isv, "ReturnValue", br, "Condition")
        wire(WBP_PATH, hfn, br, "then", c_sw, "execute")
        wire(WBP_PATH, hfn, g_pc, "CachedPC", c_sw, "self")
    ok_b = WS.bind_event(WBP_PATH, bname, "OnClicked", hfn)
    bound_buttons.append((bname, hfn, bool(ok_b)))

# Cache OwningPlayer -> PC_CleanDistillHub on Event Construct
ev_con = next((str(n.node_id) for n in B.get_nodes_in_graph(WBP_PATH, "EventGraph", 0, "", False) if "Construct" in str(n.node_title)), None)
if ev_con:
    for n in list(B.get_nodes_in_graph(WBP_PATH, "EventGraph", 0, "", False) or []):
        if "Event" not in str(n.node_type):
            B.delete_node(WBP_PATH, "EventGraph", str(n.node_id))
    g_op = add_call(WBP_PATH, "EventGraph", "/Script/UMG.UserWidget", "GetOwningPlayer", -160, 140)
    cst_pc = B.create_node_by_key(WBP_PATH, "EventGraph", "SPAWN K2Node_DynamicCast|Cast To PC_CleanDistillHub", 120, 0)
    s_pc = add_var(WBP_PATH, "EventGraph", "CachedPC", True, 420, 0)
    wire(WBP_PATH, "EventGraph", ev_con, "then", cst_pc, "execute")
    wire(WBP_PATH, "EventGraph", g_op, "ReturnValue", cst_pc, "Object")
    B.refresh_node(WBP_PATH, "EventGraph", cst_pc)
    as_pin = next((p.split(":")[0] for p in GL.describe_pins(GL.find_graph_node(wbp, "EventGraph", cst_pc)) if p.startswith("As")), "AsPC Clean Distill Hub")
    wire(WBP_PATH, "EventGraph", cst_pc, "then", s_pc, "execute")
    wire(WBP_PATH, "EventGraph", cst_pc, as_pin, s_pc, "CachedPC")

wbp_cdo = unreal.get_default_object(wbp.generated_class())
try:
    wbp_cdo.set_editor_property("is_focusable", False)
except Exception:
    pass
wbp_rep = json.loads(GL.compile_blueprint_with_report_to_json(WBP_PATH))
if not wbp_rep.get("ok"):
    raise RuntimeError(f"WBP_CleanDistillHub compile failed: {wbp_rep}")
EA.save_asset(WBP_PATH, only_if_is_dirty=False)

# 3. Wire PC_CleanDistillHub BeginPlay -> CreateWidget(WBP_CleanDistillHub) -> AddToViewport
pc_bp_ev = next((str(n.node_id) for n in B.get_nodes_in_graph(PC_PATH, "EventGraph", 0, "", False) if "BeginPlay" in str(n.node_title)), None)
if pc_bp_ev and not any("Create Widget" in str(n.node_title) for n in B.get_nodes_in_graph(PC_PATH, "EventGraph", 0, "", False)):
    # Walk downstream along BeginPlay's "then" chain so we append after SetInputMode_GameOnly / ResetIgnoreLookInput
    conns = list(B.get_connections(PC_PATH, "EventGraph") or [])
    tail_id = pc_bp_ev
    visited = {tail_id}
    while True:
        nxt = next((str(c.target_node_id) for c in conns if str(c.source_node_id) == tail_id and str(c.source_pin_name) == "then"), None)
        if not nxt or nxt in visited:
            break
        visited.add(nxt)
        tail_id = nxt
    cw = B.create_node_by_key(PC_PATH, "EventGraph", "SPAWN K2Node_CreateWidget|Create Widget", 920, -240)
    B.set_node_pin_value(PC_PATH, "EventGraph", cw, "Class", f"{WBP_PATH}.{WBP_NAME}_C")
    B.refresh_node(PC_PATH, "EventGraph", cw)
    atv = add_call(PC_PATH, "EventGraph", "/Script/UMG.UserWidget", "AddToViewport", 1240, -240, {"ZOrder": "10"})
    wire(PC_PATH, "EventGraph", tail_id, "then", cw, "execute")
    wire(PC_PATH, "EventGraph", cw, "then", atv, "execute")
    wire(PC_PATH, "EventGraph", cw, "ReturnValue", atv, "self")

pc_rep = json.loads(GL.compile_blueprint_with_report_to_json(PC_PATH))
if not pc_rep.get("ok"):
    raise RuntimeError(f"PC_CleanDistillHub compile failed: {pc_rep}")
EA.save_asset(PC_PATH, only_if_is_dirty=False)

print(json.dumps({
    "ok": True,
    "wbp": WBP_PATH,
    "wbp_compile": wbp_rep.get("ok"),
    "pc_compile": pc_rep.get("ok"),
    "bound_buttons": bound_buttons,
}, indent=2))
