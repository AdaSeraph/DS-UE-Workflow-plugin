"""Send an editor-side .py file through Epic's MCP (auto_save off) and print its output.

python run_editor.py <script.py> [--may-write /Game/_AnimBuild/] [--params '{"k": "v"}']
"""
import argparse, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mcp_client import Editor  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("script")
ap.add_argument("--may-write", action="append", default=[])
ap.add_argument("--params", default="{}")
ap.add_argument("--url", default="http://127.0.0.1:8011/mcp")
a = ap.parse_args()
code = f"PARAMS = {a.params}\n" + open(a.script, encoding="utf-8").read()
res = Editor(a.url).run(code, may_write=tuple(a.may_write))
print(res if isinstance(res, str) else json.dumps(res, indent=1, ensure_ascii=False))
