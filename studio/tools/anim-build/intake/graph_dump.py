"""graph_dump.py <blueprint asset path> <out file> [--url http://127.0.0.1:8001/mcp]

Every node of every graph of a blueprint (an AnimBP's state machines, states and transition rules included) as text:
class, title, own properties, pins with defaults and links, property-access bindings. Needs the AnimBuildEditor plugin
(AnimBuildGraphLibrary.list_graph_nodes / describe_node). Read the result with graph_digest.py.
In Git Bash prefix the command with MSYS_NO_PATHCONV=1, or the /Game/... path is rewritten.
"""
import sys, time
import os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from mcp_client import Editor

asset, out = sys.argv[1], sys.argv[2]
URL = sys.argv[sys.argv.index('--url') + 1] if '--url' in sys.argv else 'http://127.0.0.1:8001/mcp'
for _ in range(160):
    try:
        E = Editor(URL)
        E.run('import unreal\nprint(1)')
        break
    except Exception:
        time.sleep(15)
code = '''
import unreal
GL = unreal.AnimBuildGraphLibrary
bp = unreal.load_asset(%r)
nodes = list(GL.list_graph_nodes(bp))
text = "\\n".join(GL.describe_node(n, 1500) for n in nodes)
open(%r, "w", encoding="utf-8").write(text)
print(len(nodes), len(text))
''' % (asset, out)
print(E.run(code))
