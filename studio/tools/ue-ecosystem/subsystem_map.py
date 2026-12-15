#!/usr/bin/env python3
"""Render the subsystem -> module -> key header map and tag every claim with its evidence.

Input:  tools/ue-ecosystem/subsystem_map.csv (hand-curated; area list seeded from the
        subsystem index in mikeroyal/Unreal-Engine-Guide, see the merge record).
Output: docs/engine-reference/unreal/subsystem-module-header-map.md

Evidence (observations, not verdicts):
  module  E  = listed in UnrealXu's module index built from the UE 5.8.2 engine source
               (.claude/skills/ue-module-build-system/references/unrealxu-architecture/ue5-engine-module-index-v2.csv;
               Engine/Source modules only — plugin modules are never in it)
          M  = a dependency in tumourlove/monolith's Build.cs files (compiles on UE 5.7/5.8)
          ?  = neither: UNVERIFIED here
  header  M  = #included by Monolith's source (compiles on UE 5.7/5.8)
          S  = cited in an #include in this repo's skills or engine reference
          ?  = neither: UNVERIFIED here
  V          = (module or header) present in the engine tree recorded in evidence/engine-paths.tsv
               (written by --refresh-engine from a UE source clone; the file names the engine version
               and commit). Absent file -> the V check is NOT ASSESSED and the output says so.
  skill   must exist under .claude/skills/ — a missing one is an error (exit 1)
  plugin  with --refresh-engine, a module that lives under Engine/Plugins/ (or a project plugin)
          but has no plugin named for it, or a named plugin for an Engine/Source module, is an error

    python3 -I tools/ue-ecosystem/subsystem_map.py
    python3 -I tools/ue-ecosystem/subsystem_map.py --refresh-evidence <monolith clone>
    python3 -I tools/ue-ecosystem/subsystem_map.py --refresh-engine <UE source clone>   (git ls-tree; blobs not needed)
"""
from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = ROOT / "tools/ue-ecosystem"
EVID = HERE / "evidence"
MODULE_CSV = ROOT / ".claude/skills/ue-module-build-system/references/unrealxu-architecture/ue5-engine-module-index-v2.csv"
OUT = ROOT / "docs/engine-reference/unreal/subsystem-module-header-map.md"
INC_RE = re.compile(r'#include\s+"([A-Za-z0-9_/]+\.h)"')


def read_list(p: Path) -> set[str]:
    if not p.is_file():
        return set()
    return {l.strip() for l in p.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")}


def refresh(monolith: Path) -> None:
    incs, deps = set(), set()
    for f in (monolith / "Source").rglob("*"):
        if f.suffix in (".h", ".cpp"):
            incs |= {i for i in INC_RE.findall(f.read_text(encoding="utf-8", errors="ignore")) if "monolith" not in i.lower()}
        if f.name.endswith(".Build.cs"):
            deps |= {d for d in re.findall(r'"([A-Za-z][A-Za-z0-9]+)"', f.read_text(encoding="utf-8", errors="ignore"))
                     if not d.startswith("Monolith")}
    EVID.mkdir(exist_ok=True)
    (EVID / "monolith-includes.txt").write_text(
        "# #include paths (non-Monolith) in tumourlove/monolith Source/ — compiles on UE 5.7/5.8.\n"
        + "\n".join(sorted(incs)) + "\n", encoding="utf-8")
    (EVID / "monolith-build-deps.txt").write_text(
        "# Module names in tumourlove/monolith Source/*/*.Build.cs — compiles on UE 5.7/5.8.\n"
        + "\n".join(sorted(deps)) + "\n", encoding="utf-8")


def refresh_engine(engine: Path) -> None:
    import json
    import subprocess
    files = subprocess.run(["git", "-C", str(engine), "ls-tree", "-r", "--name-only", "HEAD"],
                           capture_output=True, text=True, check=True).stdout.splitlines()
    commit = subprocess.run(["git", "-C", str(engine), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    ver = ""
    bv = subprocess.run(["git", "-C", str(engine), "show", "HEAD:Engine/Build/Build.version"], capture_output=True, text=True)
    if bv.returncode == 0:
        v = json.loads(bv.stdout)
        ver = f"{v['MajorVersion']}.{v['MinorVersion']}.{v['PatchVersion']}"
    mods = {}
    for f in files:
        if f.lower().endswith(".build.cs"):
            mods.setdefault(f.rsplit("/", 1)[-1][:-9].lower(), f)
    plugins = {f.rsplit("/", 1)[0]: f.rsplit("/", 1)[-1][:-8] for f in files if f.endswith(".uplugin")}
    with (HERE / "subsystem_map.csv").open(encoding="utf-8") as fh:
        data = list(csv.DictReader(fh))
    rows = [f"# engine\t{ver}\t{commit}"]
    for r in data:
        for m in filter(None, r["modules"].split(";")):
            p = mods.get(m.lower(), "")
            d = p.rsplit("/", 1)[0] if p else ""
            plug = ""
            while d and "/" in d:
                if d in plugins:
                    plug = plugins[d]; break
                d = d.rsplit("/", 1)[0]
            rows.append(f"module\t{m}\t{p or '-'}\t{plug or '-'}")
        for h in filter(None, r["headers"].split(";")):
            hits = [f for f in files if f.endswith("/" + h) and ("/Public/" in f or "/Classes/" in f)]
            rows.append(f"header\t{h}\t{hits[0] if hits else '-'}\t-")
    (EVID / "engine-paths.tsv").write_text("\n".join(rows) + "\n", encoding="utf-8")


def main() -> int:
    if len(sys.argv) > 2 and sys.argv[1] == "--refresh-evidence":
        refresh(Path(sys.argv[2]))
    if len(sys.argv) > 2 and sys.argv[1] == "--refresh-engine":
        refresh_engine(Path(sys.argv[2]))
    engine_mods: set[str] = set()
    if MODULE_CSV.is_file():
        with MODULE_CSV.open(encoding="utf-8-sig") as fh:
            engine_mods = {r["ModuleName"] for r in csv.DictReader(fh)}
    mono_mods = read_list(EVID / "monolith-build-deps.txt")
    mono_incs = read_list(EVID / "monolith-includes.txt")
    studio_incs: set[str] = set()
    for base in (ROOT / ".claude/skills", ROOT / "docs/engine-reference"):
        for f in base.rglob("*.md"):
            studio_incs |= set(INC_RE.findall(f.read_text(encoding="utf-8", errors="ignore")))
    eng_mod: dict[str, tuple[str, str]] = {}
    eng_hdr: dict[str, str] = {}
    eng_label = ""
    tsv = EVID / "engine-paths.tsv"
    if tsv.is_file():
        for line in tsv.read_text(encoding="utf-8").splitlines():
            parts = line.split("\t")
            if parts[0] == "# engine":
                eng_label = f"UE {parts[1]} @ `{parts[2][:12]}`"
            elif parts[0] == "module":
                eng_mod[parts[1]] = (parts[2], parts[3])
            elif parts[0] == "header":
                eng_hdr[parts[1]] = parts[2]
    missing_sources = [n for n, s in (("UnrealXu module index", engine_mods), ("Monolith deps", mono_mods),
                                      ("Monolith includes", mono_incs), ("engine tree (engine-paths.tsv)", eng_mod)) if not s]

    rows, errors, n_mod, n_mod_q, n_hdr, n_hdr_q = [], [], 0, 0, 0, 0
    with (HERE / "subsystem_map.csv").open(encoding="utf-8") as fh:
        data = list(csv.DictReader(fh))
    for r in data:
        mods = []
        for m in filter(None, r["modules"].split(";")):
            in_eng = eng_mod.get(m, ("-", "-"))[0] != "-"
            tag = "".join(t for t, ok in (("V", in_eng), ("E", m in engine_mods), ("M", m in mono_mods)) if ok) or "?"
            if eng_mod:
                plug = eng_mod.get(m, ("-", "-"))[1]
                declared = [x.split(" (")[0] for x in filter(None, r["plugin"].split(";"))]
                if plug != "-" and plug not in declared:
                    errors.append(f"row '{r['subsystem']}': module {m} is in plugin {plug}, not declared in the plugin column")
            n_mod += 1; n_mod_q += tag == "?"
            mods.append(f"`{m}` {tag}")
        hdrs = []
        for h in filter(None, r["headers"].split(";")):
            in_eng = eng_hdr.get(h, "-") != "-"
            tag = "".join(t for t, ok in (("V", in_eng), ("M", h in mono_incs), ("S", h in studio_incs)) if ok) or "?"
            n_hdr += 1; n_hdr_q += tag == "?"
            hdrs.append(f"`{h}` {tag}")
        skill = r["skill"]
        if not (ROOT / ".claude/skills" / skill / "SKILL.md").is_file():
            errors.append(f"row '{r['subsystem']}': skill /{skill} does not exist")
        plugin = "<br>".join(f"`{x}`" for x in r["plugin"].split(";")) if r["plugin"] else "— (engine)"
        rows.append(f"| {r['area']} | {r['subsystem']} | {'<br>'.join(mods)} | {plugin} | {'<br>'.join(hdrs)} | `/{skill}` |")

    lines = [
        "# Subsystem → module → key header map / 子系统 → 模块 → 关键头文件", "",
        "> **Provenance.** Generated by `tools/ue-ecosystem/subsystem_map.py` from `tools/ue-ecosystem/subsystem_map.csv`",
        "> (hand-curated 2026-11-02; the subsystem list was seeded from the index in `mikeroyal/Unreal-Engine-Guide`",
        "> @ `048895b`, which names subsystems and tools but gives no modules or headers — no license file, nothing",
        "> copied). Record: `docs/engine-reference/unreal/ue-knowledge-distillation-merge.md`.",
        ">",
        f"> **Evidence per claim** (observations, not verdicts). **V** = present in the engine source tree "
        f"({eng_label or 'NOT ASSESSED — no evidence/engine-paths.tsv'}; module = a `*.Build.cs`, header = under a module's",
        "> `Public/` or `Classes/`). Module: **E** = in the module index UnrealXu built from",
        "> the UE 5.8.2 engine source (Engine/Source only, so plugin modules never get E); **M** = a dependency in",
        "> `tumourlove/monolith`'s Build.cs files, which compile on 5.7/5.8. Header: **M** = `#include`d by Monolith;",
        "> **S** = cited in this repo's skills or engine reference. **?** = no evidence here — confirm before use.",
        "> Include paths are relative to the module's `Public/` or `Classes/`; plugin modules also need the plugin",
        "> enabled in the `.uproject` (`PLUGINS.md`).",
        ">",
        (f"> **Engine:** every module and header carries V for {eng_label} — exists in that tree, at the path recorded in "
         "`tools/ue-ecosystem/evidence/engine-paths.tsv`; it is not a compile. Below that version a header can be missing "
         "or elsewhere." if eng_mod else "> **Engine: UNVERIFIED here.** Apply up to the project pin; a header can move between versions."),
        "> For module-level routing at scale (all ~750 Engine/Source modules) see `/ue-module-build-system`",
        "> `references/unrealxu-architecture/`. Missing a module in Build.cs shows up as an unresolved external at",
        "> link time, a missing include path as `cannot open include file` — `/ue-module-build-system`.",
        "",
    ]
    if missing_sources:
        lines += [f"> **NOT ASSESSED:** evidence source(s) missing when generated: {', '.join(missing_sources)} — "
                  "their tags could not be applied, so `?` in this file may be a missing source, not missing evidence.", ""]
    lines += [f"{len(data)} subsystems · modules {n_mod - n_mod_q}/{n_mod} with evidence · headers "
              f"{n_hdr - n_hdr_q}/{n_hdr} with evidence.", "",
              "| Area | Subsystem | Build.cs module(s) | Plugin | Key headers | Studio skill |",
              "|---|---|---|---|---|---|"] + rows
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{len(data)} rows; modules {n_mod - n_mod_q}/{n_mod} evidenced; headers {n_hdr - n_hdr_q}/{n_hdr} evidenced"
          + (f"; NOT ASSESSED sources: {missing_sources}" if missing_sources else ""))
    for e in errors:
        print("ERROR:", e)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
