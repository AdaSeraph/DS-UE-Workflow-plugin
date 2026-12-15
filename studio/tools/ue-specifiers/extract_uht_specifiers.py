#!/usr/bin/env python3
"""Extract the specifiers UHT accepts, per macro, from an engine's C# UHT source.

UHT (UE 5.1+) declares every bare specifier as a `[UhtSpecifier(Extends = UhtTableNames.X)]`
method in Engine/Source/Programs/Shared/EpicGames.UHT/Specifiers/*.cs, and builds its tables
with parents in Utils/UhtTables.cs (Default <- PropertyMember, PropertyArgument, Object <- Field
<- Enum, Struct <- ClassBase <- Class/Interface; Struct <- Function, ScriptStruct). A bare name
outside a macro's merged table is a UHT error ("Unknown specifier '<X>' found while parsing").
Keys inside meta=(...) and UMETA are never checked by UHT.

    python3 -I tools/ue-specifiers/extract_uht_specifiers.py --engine-root <UE root> [--out <json>]

Default --out: tools/ue-specifiers/uht-specifiers.json (read by check_specifiers.py and
gen_specifier_docs.py). The table hierarchy is read from UhtTables.cs; if that file is absent
or its CreateTables lines cannot be parsed, the script stops (exit 2) rather than guess.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
UHT = Path("Engine/Source/Programs/Shared/EpicGames.UHT")
MACRO_TABLE = {"UPROPERTY": "PropertyMember", "UFUNCTION": "Function", "UCLASS": "Class",
               "USTRUCT": "ScriptStruct", "UENUM": "Enum", "UINTERFACE": "Interface",
               "UPARAM": "PropertyArgument"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine-root", required=True)
    ap.add_argument("--out", default=str(HERE / "uht-specifiers.json"))
    a = ap.parse_args()
    root = Path(a.engine_root)
    tables_cs = root / UHT / "Utils/UhtTables.cs"
    spec_dir = root / UHT / "Specifiers"
    if not tables_cs.is_file() or not spec_dir.is_dir():
        print(f"NOT ASSESSED: {tables_cs} or {spec_dir} missing — is this a UE 5.1+ source tree?", file=sys.stderr)
        return 2
    parent: dict[str, str | None] = {}
    for m in re.finditer(r"CreateTables\(\s*tables,\s*UhtTableNames\.(\w+),\s*\"[^\"]*\",[^,]+,\s*(?:UhtTableNames\.(\w+)|null)",
                         tables_cs.read_text(encoding="utf-8")):
        parent[m.group(1)] = m.group(2)
    missing = [t for t in MACRO_TABLE.values() if t not in parent]
    if missing:
        print(f"NOT ASSESSED: table hierarchy not parsed for {missing}", file=sys.stderr)
        return 2
    own: dict[str, set[str]] = {}
    for f in sorted(spec_dir.glob("*.cs")):
        t = f.read_text(encoding="utf-8")
        for m in re.finditer(r"\[UhtSpecifier\(([^\]]*)\)\]", t):
            args = m.group(1)
            meth = re.search(r"static\s+\w+\s+(\w+)\s*\(", t[m.end():])
            ext = re.search(r"Extends\s*=\s*UhtTableNames\.(\w+)", args)
            nm = re.search(r'Name\s*=\s*"([^"]+)"', args)
            name = nm.group(1) if nm else re.sub(r"Specifier$", "", meth.group(1))
            own.setdefault(ext.group(1) if ext else "Default", set()).add(name)

    def merged(table: str | None) -> set[str]:
        s: set[str] = set()
        while table:
            s |= own.get(table, set())
            table = parent.get(table)
        return s

    version = ""
    bv = root / "Engine/Build/Build.version"
    if bv.is_file():
        v = json.loads(bv.read_text(encoding="utf-8"))
        version = f"{v.get('MajorVersion')}.{v.get('MinorVersion')}.{v.get('PatchVersion')}"
    commit = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    out = {"engine_version": version, "engine_commit": commit,
           "source": str(UHT / "Specifiers"), "note": "bare specifiers UHT accepts per macro (merged tables)",
           "macros": {mac: sorted((n for n in merged(t) if n.lower() != "meta"), key=str.lower) for mac, t in MACRO_TABLE.items()}}
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(f"UE {version} @ {commit[:12]}: " + ", ".join(f"{k} {len(v)}" for k, v in out["macros"].items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
