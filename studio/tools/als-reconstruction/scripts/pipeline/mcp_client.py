"""Minimal MCP (streamable HTTP) client for the UE 5.8 ModelContextProtocol server, with a call log.

    from mcp_client import Mcp
    mcp = Mcp(port=8012, log_dir='D:/ALSRecon/evidence/target/mcp')
    res = mcp.call('ALSBridgeGraphToolset', 'ExportAsset', {'AssetPath': ..., 'OutputFile': ...})

CLI:  py -3 mcp_client.py <port> <toolset|-> <tool> <json-args|@file> [log_dir]

Every call is recorded verbatim (request, HTTP status, parsed body) as NNNN_<tool>.json in log_dir. Calls are serial
(one lock file per log_dir). It records what the server said; it never decides whether an operation "worked".
"""
import glob
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

ACCEPT = 'application/json, text/event-stream'


class McpError(RuntimeError):
    pass


class Mcp:
    def __init__(self, port=8012, log_dir=None, host='127.0.0.1', timeout=3600):
        self.url = f'http://{host}:{port}/mcp'
        self.log_dir = log_dir
        self.timeout = timeout
        self.session = None
        if log_dir:
            os.makedirs(log_dir, exist_ok=True)

    def _post(self, payload):
        req = urllib.request.Request(self.url, data=json.dumps(payload).encode('utf-8'), method='POST')
        req.add_header('Content-Type', 'application/json')
        req.add_header('Accept', ACCEPT)
        if self.session:
            req.add_header('Mcp-Session-Id', self.session)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return r.status, dict(r.headers), r.read().decode('utf-8', 'replace')
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read().decode('utf-8', 'replace')

    @staticmethod
    def _parse(body, headers):
        ctype = (headers.get('Content-Type') or headers.get('content-type') or '').lower()
        if 'text/event-stream' in ctype:
            msgs = [json.loads(l[5:].strip()) for l in body.splitlines() if l.startswith('data:') and l[5:].strip()]
            return msgs[-1] if msgs else None
        try:
            return json.loads(body) if body.strip() else None
        except ValueError:
            return None

    def initialize(self):
        self.session = None
        status, headers, body = self._post({'jsonrpc': '2.0', 'id': 0, 'method': 'initialize', 'params': {
            'protocolVersion': '2025-03-26', 'capabilities': {}, 'clientInfo': {'name': 'alsr-pipeline', 'version': '1'}}})
        sid = headers.get('Mcp-Session-Id') or headers.get('mcp-session-id')
        if status != 200 or not sid:
            raise McpError(f'initialize failed: HTTP {status} {body[:300]}')
        self.session = sid
        self._post({'jsonrpc': '2.0', 'method': 'notifications/initialized'})
        return sid

    def wait_ready(self, seconds=900):
        deadline = time.time() + seconds
        last = None
        while time.time() < deadline:
            try:
                self.initialize()
                return True
            except (McpError, OSError) as e:
                last = e
                time.sleep(5)
        raise McpError(f'MCP server at {self.url} not ready after {seconds}s: {last}')

    def call(self, toolset, tool, arguments):
        if not self.session:
            self.initialize()
        params = {'name': 'call_tool', 'arguments': {'tool_name': tool, 'arguments': arguments}}
        if toolset and toolset != '-':
            params['arguments']['toolset_name'] = toolset
        payload = {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': params}
        lock = os.path.join(self.log_dir, '.lock') if self.log_dir else None
        fd = None
        if lock:
            try:
                fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                raise McpError(f'another MCP call is in flight ({lock}); refusing to overlap')
        try:
            t0 = time.time()
            status, headers, body = self._post(payload)
            if status in (400, 404) and 'session' in body.lower():
                self.initialize()
                status, headers, body = self._post(payload)
            parsed = self._parse(body, headers)
            elapsed = time.time() - t0
            if self.log_dir:
                n = len(glob.glob(os.path.join(self.log_dir, '[0-9][0-9][0-9][0-9]_*.json')))
                fn = f'{n:04d}_{re.sub(r"[^A-Za-z0-9_.-]", "_", tool)}.json'
                with open(os.path.join(self.log_dir, fn), 'w', encoding='utf-8') as f:
                    json.dump({'request': payload, 'http_status': status, 'elapsed_s': round(elapsed, 3), 'parsed': parsed},
                              f, indent=1, ensure_ascii=False)
        finally:
            if fd is not None:
                os.close(fd)
                os.remove(lock)
        result = (parsed or {}).get('result') or {}
        return {
            'http': status,
            'is_error': bool(result.get('isError')),
            'rpc_error': (parsed or {}).get('error'),
            'structured': result.get('structuredContent'),
            'text': '\n'.join(c.get('text', '') for c in result.get('content', []) if c.get('type') == 'text'),
        }

    def bridge(self, toolset, tool, arguments):
        """Calls an ALSAgentBridge tool and returns its FALSBridgeResult as a dict (Status, Issues, Data parsed)."""
        res = self.call(toolset, tool, arguments)
        if res['rpc_error'] or res['is_error']:
            return {'Status': 'FAIL', 'Issues': [f'MCP error: {res["rpc_error"] or res["text"][:2000]}'], 'Data': None, 'OutputFile': ''}
        payload = res['structured']
        if payload is None:
            try:
                payload = json.loads(res['text'])
            except ValueError:
                return {'Status': 'FAIL', 'Issues': [f'unparseable tool output: {res["text"][:500]}'], 'Data': None, 'OutputFile': ''}
        if isinstance(payload, dict):
            for key in ('returnValue', 'ReturnValue'):
                if key in payload:
                    payload = payload[key]
                    break
        norm = {k[0].upper() + k[1:]: v for k, v in payload.items()} if isinstance(payload, dict) else {}
        data = norm.get('Data')
        if isinstance(data, str) and data:
            try:
                norm['Data'] = json.loads(data)
            except ValueError:
                pass
        return norm


def main():
    port, toolset, tool, args = int(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
    log_dir = sys.argv[5] if len(sys.argv) > 5 else None
    if args.startswith('@'):
        args = open(args[1:], encoding='utf-8').read()
    res = Mcp(port=port, log_dir=log_dir).call(toolset, tool, json.loads(args))
    limit = int(os.environ.get('MCP_PRINT', '4000'))
    print(f'[http {res["http"]}] isError={res["is_error"]} rpcError={res["rpc_error"]}')
    if res['structured'] is not None:
        print('structured:', json.dumps(res['structured'], ensure_ascii=False)[:limit])
    print(res['text'][:limit])


if __name__ == '__main__':
    main()
