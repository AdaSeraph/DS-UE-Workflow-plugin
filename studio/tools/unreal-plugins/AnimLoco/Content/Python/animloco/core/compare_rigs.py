"""Compare a built procedural-gait Control Rig with a reference one (e.g. Epic's CR_Walker), read-only.
Proxy bones are mapped back to the bone they stand for (locomotor_<b> -> <b>, <b>_locomotor -> <b>), and
nodes outside the gait (aiming, props) are listed but not counted.

python compare_rigs.py <reference CR path> <built CR path> [--out report.md]
Prints one line: COMPARE RESULT MATCH | DIFFERS
"""
import argparse, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from mcp_client import Editor  # noqa: E402

GAIT = {"RigUnit_BeginExecution", "RigUnit_GetTransform", "RigUnit_SetTransform", "RigUnit_Locomotor", "RigUnit_PBIK",
        "DISPATCH_RigVMDispatch_ArrayGetAtIndex"}


def unproxy(b):
    return re.sub(r"^locomotor_", "", re.sub(r"_locomotor$", "", b))


def kv(s):
    def norm(v):
        try:
            return float(v)
        except ValueError:
            return v.lower()
    return {k: norm(v) for k, v in re.findall(r"(\w+)=([-\w.]+)", s or "")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("reference")
    ap.add_argument("built")
    ap.add_argument("--out")
    ap.add_argument("--url", default="http://127.0.0.1:8000/mcp")
    a = ap.parse_args()
    ed = Editor(a.url)
    code = open(os.path.join(HERE, "rig_shape_editor.py"), encoding="utf-8").read()
    ref, got = (ed.run(f"PARAMS = {json.dumps({'path': p})}\n" + code) for p in (a.reference, a.built))
    rows = []

    def row(what, r, g, same=None):
        same = (r == g) if same is None else same
        rows.append((what, r, g, same))

    rorder = [k for k in ref["order"] if k in GAIT]
    row("execution order (gait nodes)", rorder, got["order"])
    extra = [k for k in ref["order"] if k not in GAIT]
    rl, gl = ref.get("locomotor", {}), got.get("locomotor", {})
    row("Locomotor root control", rl.get("root_control"), gl.get("root_control"))
    row("Locomotor pelvis bone", [unproxy(b) for b in rl.get("pelvis_bone", [])], [unproxy(b) for b in gl.get("pelvis_bone", [])])
    norm = lambda sets: [sorted(unproxy(b) for b in s) for s in sets]
    row("Locomotor foot sets", norm(rl.get("foot_sets", [])), norm(gl.get("foot_sets", [])))
    row("Locomotor phase offsets", rl.get("phase_offsets"), gl.get("phase_offsets"))
    rp, gp = ref.get("pbik", {}), got.get("pbik", {})
    row("PBIK root", rp.get("root"), gp.get("root"))
    row("PBIK effectors", sorted(rp.get("effectors", [])), sorted(gp.get("effectors", [])))
    rlinks = {l for l in ref["links"] if all(t.split(".")[0] in GAIT for t in l.split(" -> "))}
    row("data links (gait nodes)", sorted(rlinks - set(got["links"])) or "all present",
        sorted(set(got["links"]) - rlinks) or "none extra", rlinks == set(got["links"]))
    row("controls used by the gait", "RootCtrl" in ref["controls"], "RootCtrl" in got["controls"])
    tuning = []
    for grp in ("movement", "stepping", "pelvis"):
        r, g = kv(rl.get(grp)), kv(gl.get(grp))
        for k in sorted(set(r) & set(g)):
            if r[k] != g[k] and not k.startswith(("bDraw", "Pelvis")):
                tuning.append(f"{grp}.{k}: reference {r[k]}, built {g[k]}")

    structural = [r for r in rows if r[0] != "Locomotor phase offsets"]
    match = all(r[3] for r in structural)
    L = [f"# {a.built} vs {a.reference}", "", "| check | reference | built | same |", "|---|---|---|---|"]
    L += [f"| {w} | `{r}` | `{g}` | {'✔' if s else '✘'} |" for w, r, g, s in rows]
    L += ["", f"Reference nodes outside the gait (not compared): {extra or 'none'}",
          f"Reference controls: {ref['controls']}; built: {got['controls']}", "",
          "Tuning values that differ (the built rig derives them from the rig's size):", ""]
    L += [f"- {t}" for t in tuning] or ["- none"]
    text = "\n".join(L)
    if a.out:
        open(a.out, "w", encoding="utf-8").write(text)
    print(text)
    print("\nCOMPARE RESULT", "MATCH" if match else "DIFFERS", "(structure; tuning listed separately)")


if __name__ == "__main__":
    main()
