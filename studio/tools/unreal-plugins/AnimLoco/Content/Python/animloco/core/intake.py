"""Stage A + B: read an asset pack from a running editor (Epic MCP, read-only), profile every skeleton,
label every animation, write the coverage report.

python intake.py --roots "/Game/MyPack" --out D:/work/intake [--need jump,roll,slide,combat]
                 [--rate 15] [--batch 150] [--url http://127.0.0.1:8000/mcp]
python intake.py --offline D:/work/intake [--need ...]     # redo profile / classify / report from the JSON

Prints one line: INTAKE RESULT DONE | PARTLY DONE | NOT DONE
From Git Bash, set MSYS_NO_PATHCONV=1 (a lone /Game is rewritten otherwise).
"""
import argparse, glob, json, os, subprocess, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import profile_rig, classify_anims  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--roots", default="")
ap.add_argument("--out")
ap.add_argument("--offline")
ap.add_argument("--need", default="")
ap.add_argument("--rate", type=float, default=15.0)
ap.add_argument("--max-samples", type=int, default=240)
ap.add_argument("--batch", type=int, default=150)
ap.add_argument("--url", default="http://127.0.0.1:8000/mcp")
a = ap.parse_args()
sys.stdout.reconfigure(encoding="utf-8")
out = os.path.abspath(a.offline or a.out or sys.exit("NOT DONE: --out or --offline is required"))
SESSION, NID = [None], [0]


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
    with urllib.request.urlopen(req, timeout=1800) as r:
        SESSION[0] = r.headers.get("Mcp-Session-Id") or SESSION[0]
        raw = r.read().decode("utf-8", "replace")
    if notify or not raw.strip():
        return None
    if raw.lstrip().startswith("{"):
        return json.loads(raw)
    for line in raw.splitlines():
        if line.startswith("data:"):
            return json.loads(line[5:])


def editor(mode, params):
    code = f"PARAMS = {json.dumps(params)}\nMODE = {mode!r}\n" + open(os.path.join(HERE, "editor_side.py"), encoding="utf-8").read()
    res = rpc("tools/call", {"name": "execute_python_code", "arguments": {"code": code, "auto_save": False}})
    if "error" in res:
        raise RuntimeError(json.dumps(res["error"])[:400])
    d = json.loads("\n".join(c.get("text", "") for c in res["result"].get("content", [])))
    if not d.get("success"):
        raise RuntimeError((d.get("error") or d.get("stderr") or str(d))[:800])
    if d.get("saved_packages") or d.get("dirtied_packages"):
        print("WARN packages touched:", d.get("saved_packages"), d.get("dirtied_packages"))
    return json.loads(d.get("output", "").strip().splitlines()[-1])


def key_bones(p):
    """The bones whose motion the classifier reads: root, pelvis, head, feet, hands."""
    b = {p["root"], p["pelvis"]}
    if p.get("head"):
        b.add(p["head"])
    b |= {f for fs in p["foot_sets"] for f in fs["feet"] + fs["tips"]}
    b |= {c["tip"] for c in p["chains"] if c["role"] == "arm"}
    return sorted(b)


problems = []
if not a.offline:
    roots = [r for r in a.roots.split(";") if r]
    bad = [r for r in roots if not r.startswith("/") or ":" in r]
    if not roots or bad:
        sys.exit(f"NOT DONE: --roots must be package paths like /Game/Pack, got {bad or roots} (Git Bash? MSYS_NO_PATHCONV=1)")
    for f in glob.glob(os.path.join(out, "anims_*.json")):
        os.remove(f)
    rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "intake", "version": "1"}})
    rpc("notifications/initialized", notify=True)
    r = editor("skeletons", {"roots": roots, "out": out})
    print("skeletons:", r)

sk = json.load(open(os.path.join(out, "skeletons.json"), encoding="utf-8"))
problems += sk.get("errors", [])
profiles = [profile_rig.profile(s) for s in sk["skeletons"]]
json.dump({"profiles": profiles}, open(os.path.join(out, "profiles.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
for p in profiles:
    print("profile:", p["path"], p.get("error") or p["counts"])

if not a.offline:
    bones = {p["path"]: key_bones(p) for p in profiles if "error" not in p}
    lo, total = 0, None
    while total is None or lo < total:
        r = editor("anims", {"roots": roots, "out": out, "bones": bones, "rate": a.rate,
                             "max_samples": a.max_samples, "batch": [lo, lo + a.batch]})
        total = r["total"]
        print(f"anims {lo}-{min(lo + a.batch, total)} / {total}: {r['anims']} read, {r['errors']} errors", flush=True)
        lo += a.batch

anims, errs = classify_anims.load_anims(out) if glob.glob(os.path.join(out, "anims_*.json")) else ([], [])
problems += errs
pmap = {p["path"]: p for p in profiles}
man = []
for x in anims:
    p = pmap.get(x["skeleton"])
    if not p or "error" in p:
        problems.append(f"{x['path']}: skeleton {x['skeleton']} not profiled")
        continue
    man.append(classify_anims.classify(x, p))
style = classify_anims.detect_style(man)
if style:
    print(f"style dimension: name token {style[0]} = {sorted(style[1])}")
classify_anims.drop_in_place_movers(man)
pairs = classify_anims.pair_interactions(man)
if pairs:
    print(f"paired interactions: {pairs} (attacker / receiving halves)")
json.dump({"anims": man, "errors": problems}, open(os.path.join(out, "manifest.json"), "w", encoding="utf-8"),
          indent=1, ensure_ascii=False)
subprocess.run([sys.executable, os.path.join(HERE, "report.py"), os.path.join(out, "profiles.json"),
                os.path.join(out, "manifest.json"), os.path.join(out, "report.md")] + (["--need", a.need] if a.need else []),
               check=True)
ok_prof = [p for p in profiles if "error" not in p]
state = "NOT DONE" if not ok_prof else ("DONE" if not problems and len(ok_prof) == len(profiles) else "PARTLY DONE")
print(f"{len(man)} animations labelled, {len(problems)} problems -> {os.path.join(out, 'report.md')}")
print("INTAKE RESULT", state)
