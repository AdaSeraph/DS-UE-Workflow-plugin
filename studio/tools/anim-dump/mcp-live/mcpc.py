"""Minimal MCP streamable-HTTP client: mcpc.py [--url U] list | call <tool> '<json args>'"""
import json, sys, urllib.request

url = "http://127.0.0.1:8000/mcp"
args = sys.argv[1:]
if args[:1] == ["--url"]:
    url, args = args[1], args[2:]
sys.stdout.reconfigure(encoding="utf-8")
session = None


def rpc(method, params=None, notify=False, _id=[0]):
    global session
    body = {"jsonrpc": "2.0", "method": method}
    if params is not None:
        body["params"] = params
    if not notify:
        _id[0] += 1
        body["id"] = _id[0]
    req = urllib.request.Request(url, json.dumps(body).encode(), method="POST", headers={
        "Content-Type": "application/json", "Accept": "application/json, text/event-stream"})
    if session:
        req.add_header("Mcp-Session-Id", session)
    with urllib.request.urlopen(req, timeout=600) as r:
        session = r.headers.get("Mcp-Session-Id") or session
        raw = r.read().decode("utf-8", "replace")
    if notify or not raw.strip():
        return None
    if raw.lstrip().startswith("{"):
        return json.loads(raw)
    for line in raw.splitlines():  # SSE
        if line.startswith("data:"):
            return json.loads(line[5:])


rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                   "clientInfo": {"name": "mcpc", "version": "0"}})
rpc("notifications/initialized", notify=True)
if args[0] == "list":
    res = rpc("tools/list")["result"]["tools"]
    if args[1:] == ["--full"]:
        print(json.dumps(res, indent=1, ensure_ascii=False))
    else:
        for t in res:
            print(t["name"], "—", (t.get("description") or "").split("\n")[0][:140])
elif args[0] == "call":
    a = {}
    if len(args) > 2:
        a = json.load(open(args[2][1:], encoding="utf-8")) if args[2].startswith("@") else json.loads(args[2])
    res = rpc("tools/call", {"name": args[1], "arguments": a})
    if "error" in res:
        print("ERROR", json.dumps(res["error"], ensure_ascii=False)); sys.exit(1)
    for c in res["result"].get("content", []):
        print(c.get("text", c))
    if res["result"].get("isError"):
        sys.exit(1)
