"""Shared MCP client for tools/anim-build: one session, execute_python_code with auto_save off, and a check
that an editor-side script touched no package outside the folders it is allowed to write."""
import json, os, re, urllib.request


class Editor:
    def __init__(self, url="http://127.0.0.1:8000/mcp"):
        # ANIM_BUILD_MCP_PORT points every script at another editor (another editor or tool may hold 8000)
        port = os.environ.get("ANIM_BUILD_MCP_PORT")
        if port:
            url = re.sub(r":\d+/", f":{port}/", url, count=1)
        self.url, self.session, self.nid = url, None, 0
        self.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                "clientInfo": {"name": "anim-build", "version": "1"}})
        self.rpc("notifications/initialized", notify=True)

    def rpc(self, method, params=None, notify=False):
        body = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            body["params"] = params
        if not notify:
            self.nid += 1
            body["id"] = self.nid
        req = urllib.request.Request(self.url, json.dumps(body).encode(), method="POST", headers={
            "Content-Type": "application/json", "Accept": "application/json, text/event-stream"})
        if self.session:
            req.add_header("Mcp-Session-Id", self.session)
        with urllib.request.urlopen(req, timeout=1800) as r:
            self.session = r.headers.get("Mcp-Session-Id") or self.session
            raw = r.read().decode("utf-8", "replace")
        if notify or not raw.strip():
            return None
        if raw.lstrip().startswith("{"):
            return json.loads(raw)
        for line in raw.splitlines():
            if line.startswith("data:"):
                return json.loads(line[5:])

    def run(self, code, may_write=()):
        """Run editor-side Python; return its last printed line as JSON (or text). Raise if it failed or if a
        package outside `may_write` (path prefixes) was saved or dirtied."""
        # callers inline PARAMS as JSON: give JSON's literals a Python meaning
        code = "true, false, null = True, False, None\n" + code
        res = self.rpc("tools/call", {"name": "execute_python_code", "arguments": {"code": code, "auto_save": False}})
        if "error" in res:
            raise RuntimeError(json.dumps(res["error"])[:400])
        d = json.loads("\n".join(c.get("text", "") for c in res["result"].get("content", [])))
        if not d.get("success"):
            raise RuntimeError((d.get("error_message") or d.get("error") or d.get("stderr") or str(d))[:1500])
        touched = (d.get("saved_packages") or []) + (d.get("dirtied_packages") or [])
        bad = [p for p in touched if not any(str(p).startswith(w) for w in may_write)]
        if bad:
            raise RuntimeError(f"packages outside {list(may_write)} were touched: {bad}")
        out = (d.get("output") or "").strip().splitlines()
        try:
            return json.loads(out[-1]) if out else None
        except json.JSONDecodeError:
            return "\n".join(out)
