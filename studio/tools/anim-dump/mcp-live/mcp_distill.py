"""Distill every Blueprint of the project that the MCP editor on --url serves.

mcp_distill.py --out <dir> [--url U] [--roots /Game;/Plugin] [--skip MetaHumans;StarterContent]
Writes <out>/dsl/<pkg>.txt (parent, variables, every graph as MCP DSL), <out>/index.json,
and asks BlueprintDumpTool for DumpBPFolder/DumpAnimBP of the same roots (Saved/BlueprintDumps).
Read-only: every execute_python_code call passes auto_save=false.
"""
import argparse, json, os, sys, time
import urllib.request

ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True)
ap.add_argument("--url", default="http://127.0.0.1:8000/mcp")
ap.add_argument("--roots", default="/Game")
ap.add_argument("--skip", default="MetaHumans;StarterContent;LevelPrototyping")
ap.add_argument("--no-dump", action="store_true")
ap.add_argument("--classes", default="", help="only these asset classes, e.g. ControlRigBlueprint")
a = ap.parse_args()
sys.stdout.reconfigure(encoding="utf-8")
SESSION = [None]
NID = [0]


def rpc(method, params=None, notify=False):
    body = {"jsonrpc": "2.0", "method": method}
    if params is not None:
        body["params"] = params
    if not notify:
        NID[0] += 1
        body["id"] = NID[0]
    req = urllib.request.Request(a.url, json.dumps(body).encode(), method="POST", headers={
        "Content-Type": "application/json", "Accept": "application/json, text/event-stream"})
    if SESSION[0]:
        req.add_header("Mcp-Session-Id", SESSION[0])
    with urllib.request.urlopen(req, timeout=900) as r:
        SESSION[0] = r.headers.get("Mcp-Session-Id") or SESSION[0]
        raw = r.read().decode("utf-8", "replace")
    if notify or not raw.strip():
        return None
    if raw.lstrip().startswith("{"):
        return json.loads(raw)
    for line in raw.splitlines():
        if line.startswith("data:"):
            return json.loads(line[5:])


def tool(name, args):
    res = rpc("tools/call", {"name": name, "arguments": args})
    if "error" in res:
        raise RuntimeError(json.dumps(res["error"], ensure_ascii=False)[:400])
    text = "\n".join(c.get("text", "") for c in res["result"].get("content", []))
    if res["result"].get("isError"):
        raise RuntimeError(text[:400])
    return text


def bp(tool_name, args, toolset="editor_toolset.toolsets.blueprint.BlueprintTools"):
    t = tool("call_tool", {"toolset_name": toolset, "tool_name": tool_name, "arguments": args})
    try:
        return json.loads(t).get("returnValue")
    except json.JSONDecodeError:
        raise RuntimeError(t[:400])


def py(code):
    t = tool("execute_python_code", {"code": code, "auto_save": False})
    d = json.loads(t)
    if not d.get("success"):
        raise RuntimeError((d.get("error") or d.get("stderr") or t)[:600])
    if d.get("saved_packages") or d.get("dirtied_packages"):
        print("WARN packages touched:", d.get("saved_packages"), d.get("dirtied_packages"))
    return d.get("output", "")


roots = [r for r in a.roots.split(";") if r]
bad = [r for r in roots if not r.startswith("/") or ":" in r]
if bad:
    # Git Bash rewrites a lone "/Game" into "C:/Program Files/Git/Game"; set MSYS_NO_PATHCONV=1
    sys.exit(f"NOT DONE: content roots must be package paths like /Game, got {bad} (Git Bash? set MSYS_NO_PATHCONV=1)")
rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                   "clientInfo": {"name": "mcp_distill", "version": "1"}})
rpc("notifications/initialized", notify=True)

skip = [s for s in a.skip.split(";") if s]
LIST = r'''import unreal, json
ar = unreal.AssetRegistryHelpers.get_asset_registry()
ar.scan_paths_synchronous(%r, False)
cls = [("/Script/Engine","Blueprint"),("/Script/Engine","AnimBlueprint"),("/Script/UMGEditor","WidgetBlueprint"),("/Script/ControlRigDeveloper","ControlRigBlueprint")]
f = unreal.ARFilter(class_paths=[unreal.TopLevelAssetPath(p,n) for p,n in cls], package_paths=%r, recursive_paths=True)
print(json.dumps(sorted([str(x.package_name), str(x.asset_name), str(x.asset_class_path.asset_name)] for x in ar.get_assets(f))))
''' % (roots, roots)
assets = json.loads(py(LIST).strip().splitlines()[-1])
assets = [x for x in assets if not any("/" + s + "/" in x[0] + "/" for s in skip)]
if a.classes:
    assets = [x for x in assets if x[2] in a.classes.split(";")]
print(f"{len(assets)} blueprint assets under {roots} (skipping {skip})", flush=True)

os.makedirs(os.path.join(a.out, "dsl"), exist_ok=True)
index = []
t0 = time.time()
for i, (pkg, name, cls) in enumerate(assets):
    ref = f"{pkg}.{name}"
    row = {"package": pkg, "class": cls, "graphs": 0, "graphs_read": 0, "errors": []}
    out = [f"# {ref}  [{cls}]"]
    try:
        parent = bp("get_parent", {"blueprint": {"refPath": ref}})
        out.append(f"parent: {parent.get('refPath') if isinstance(parent, dict) else parent}")
    except Exception as e:
        row["errors"].append(f"get_parent: {e}")
    try:
        vars_ = bp("list_variables", {"blueprint": {"refPath": ref}})
        out.append("variables: " + json.dumps(vars_, ensure_ascii=False))
    except Exception as e:
        row["errors"].append(f"list_variables: {e}")
    if cls == "ControlRigBlueprint":
        # read_graph_dsl returns nothing for RigVM graphs: list each graph's nodes instead
        crt = "animation_toolset.toolsets.controlrig.ControlRigTools"
        rig = {"refPath": ref}
        try:
            graphs = bp("list_graphs", {"control_rig": rig}, crt) or []
        except Exception as e:
            graphs = []
            row["errors"].append(f"cr list_graphs: {e}")
        row["graphs"] = len(graphs)
        for g in graphs:
            gp = g["refPath"]
            try:
                nodes = bp("list_nodes", {"control_rig": rig, "graph": {"refPath": gp}}, crt) or []
                names = [n["refPath"].rsplit(".", 1)[-1] for n in nodes]
                out.append(f"\n## {gp.split(':', 1)[-1]}\n" + "\n".join(f"  {n}" for n in names))
                row["graphs_read"] += 1
            except Exception as e:
                row["errors"].append(f"cr list_nodes {gp.split(':', 1)[-1]}: {str(e)[:200]}")
        graphs = []
    else:
        try:
            graphs = bp("list_graphs", {"blueprint": {"refPath": ref}}) or []
        except Exception as e:
            graphs = []
            row["errors"].append(f"list_graphs: {e}")
        row["graphs"] = len(graphs)
    for g in graphs:
        gp = g["refPath"] if isinstance(g, dict) else g
        try:
            dsl = bp("read_graph_dsl", {"graph": {"refPath": gp}})
            out.append(f"\n## {gp.split(':', 1)[-1]}\n{dsl}")
            row["graphs_read"] += 1
        except Exception as e:
            out.append(f"\n## {gp.split(':', 1)[-1]}\n(NOT READ: {str(e)[:200]})")
            row["errors"].append(f"read_graph_dsl {gp.split(':', 1)[-1]}: {str(e)[:200]}")
    fn = os.path.join(a.out, "dsl", pkg.strip("/").replace("/", "__") + ".txt")
    with open(fn, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    index.append(row)
    if i % 10 == 0:
        print(f"  {i + 1}/{len(assets)} {pkg} graphs {row['graphs_read']}/{row['graphs']} ({time.time() - t0:.0f}s)", flush=True)

if not a.no_dump:
    cmds = [f"DumpBPFolder {r} -recursive" for r in roots]
    cmds += [f"DumpAnimBP {p}" for p, _, c in assets if c == "AnimBlueprint"]
    code = "import unreal\nfor c in %r:\n    unreal.SystemLibrary.execute_console_command(None, c)\nprint('ok', len(%r))" % (cmds, cmds)
    try:
        print("BlueprintDumpTool:", py(code).strip())
    except Exception as e:
        print("BlueprintDumpTool NOT RUN:", e)

g_all = sum(r["graphs"] for r in index)
g_ok = sum(r["graphs_read"] for r in index)
err = [r for r in index if r["errors"]]
with open(os.path.join(a.out, "index.json"), "w", encoding="utf-8") as f:
    json.dump({"roots": roots, "skip": skip, "assets": len(index), "graphs": g_all, "graphs_read": g_ok,
               "assets_with_errors": len(err), "rows": index}, f, indent=1, ensure_ascii=False)
state = "NOT DONE" if not index else ("DONE" if not err and g_ok == g_all else ("PARTLY DONE" if g_ok else "NOT DONE"))
print(f"MCP DISTILL RESULT {state}: assets={len(index)} graphs_read={g_ok}/{g_all} assets_with_errors={len(err)}")
