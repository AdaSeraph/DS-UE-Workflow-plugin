#!/usr/bin/env python3
"""Report reflection specifiers and meta keys that benui's dictionary does not know.

Scans C++ headers for UCLASS / USTRUCT / UENUM / UMETA / UINTERFACE / UPROPERTY /
UFUNCTION / UPARAM and checks each specifier against tools/ue-specifiers/yaml/
(benui-dev/UE-Specifier-Docs, Apache-2.0). Emits observations, never verdicts
(.claude/scripts convention): the dictionary is community-maintained and older
than the newest engine, so "unknown" means "confirm it", not "wrong".

The case it exists for: UHT accepts any key inside meta=(...), so an invented or
misspelt meta key compiles and silently does nothing.

    python3 -I tools/ue-specifiers/check_specifiers.py Source/MyGame [more paths]
        [--engine-root <UE root>]   also search engine source for unknown names
        [--json]                     machine-readable output
        [--strict]                   exit 1 when any observation is printed

Observation kinds:
  UNKNOWN_MAIN       bare specifier not in the dictionary for this macro
  META_USED_BARE     a known meta key written outside meta=(...)  -> UHT error
  UNKNOWN_META       meta key not in the dictionary for this macro
  META_OTHER_MACRO   meta key known only for a different macro
  MAIN_IN_META       a main specifier written inside meta=(...)   -> usually silently ignored
  INCOMPATIBLE       two specifiers the dictionary marks incompatible
  MISSING_REQUIRED   none of a specifier's documented partners is present
  NOT_IN_UHT         documented by benui as a main specifier, but the extracted UHT tables
                     (uht-specifiers.json) have no such specifier -> UHT error on that engine

Bare specifiers: when tools/ue-specifiers/uht-specifiers.json exists (written by
extract_uht_specifiers.py from an engine's UHT source) it is the authority for which
bare names a macro accepts; benui and supplement.yml only describe them. Without it the
run says "UHT tables: NOT ASSESSED" and falls back to the dictionary. meta=(...) and UMETA
keys are never checked by UHT, so they are always judged against the dictionary.

tools/ue-specifiers/supplement.yml adds UE 5.8 names benui lacks and the meta keys
UHT also takes bare (DisplayName).
With --engine-root each unknown name also gets `engine: found in <file>` or
`engine: not found` (a token search of CoreUObject, Editor, Developer and UHT).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
MACROS = {"UCLASS": "uclass", "USTRUCT": "ustruct", "UENUM": "uenum", "UMETA": "umeta",
          "UINTERFACE": "uinterface", "UPROPERTY": "uproperty", "UFUNCTION": "ufunction", "UPARAM": "uparam"}
MACRO_RE = re.compile(r"\b(" + "|".join(MACROS) + r")\s*\(")
ENGINE_DIRS = ["Engine/Source/Runtime/CoreUObject", "Engine/Source/Runtime/Engine/Classes",
               "Engine/Source/Editor", "Engine/Source/Developer", "Engine/Source/Programs/Shared/EpicGames.UHT"]


def load_dictionary(yaml_dir: Path) -> dict:
    d: dict = {}
    for macro, stem in MACROS.items():
        data = yaml.safe_load((yaml_dir / f"{stem}.yml").read_text(encoding="utf-8")) or {}
        entry = {"main": {}, "meta": {}}
        for s in data.get("specifiers", []) or []:
            pos = "meta" if s.get("position") == "meta" else "main"
            entry[pos][s["name"].lower()] = s
        d[macro] = entry
    sup_path = yaml_dir.parent / "supplement.yml"
    if sup_path.is_file():
        sup = yaml.safe_load(sup_path.read_text(encoding="utf-8")) or {}
        for macro, by_pos in (sup.get("supplement") or {}).items():
            for pos, names in by_pos.items():
                for n in names:
                    d[macro][pos].setdefault(n.lower(), {"name": n, "supplement": True})
        d["_bare_ok"] = {n.lower() for n in sup.get("bare_ok") or []}
    else:
        d["_bare_ok"] = set()
    return d


def load_uht(path: Path | None) -> dict | None:
    if not path or not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    data["_sets"] = {m: {n.lower() for n in names} for m, names in data.get("macros", {}).items()}
    return data


def balanced(text: str, start: int) -> tuple[str, int]:
    """text[start] == '('; return inner text and index after the closing paren."""
    depth, i, quote = 0, start, None
    while i < len(text):
        c = text[i]
        if quote:
            if c == "\\":
                i += 1
            elif c == quote:
                quote = None
        elif c in "\"'":
            quote = c
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return text[start + 1:i], i + 1
        i += 1
    return text[start + 1:], len(text)


def split_top(text: str) -> list[str]:
    parts, depth, cur, quote, i = [], 0, [], None, 0
    while i < len(text):
        c = text[i]
        if quote:
            cur.append(c)
            if c == "\\" and i + 1 < len(text):
                cur.append(text[i + 1]); i += 1
            elif c == quote:
                quote = None
        elif c in "\"'":
            quote = c; cur.append(c)
        elif c == "(":
            depth += 1; cur.append(c)
        elif c == ")":
            depth -= 1; cur.append(c)
        elif c == "," and depth == 0:
            parts.append("".join(cur).strip()); cur = []
        else:
            cur.append(c)
        i += 1
    if "".join(cur).strip():
        parts.append("".join(cur).strip())
    return [p for p in parts if p]


def strip_comments(src: str) -> str:
    # keep newlines so line numbers survive
    src = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), src, flags=re.S)
    return re.sub(r"//[^\n]*", "", src)


def parse_items(inner: str) -> tuple[list[str], list[str]]:
    main, meta = [], []
    for part in split_top(inner):
        key, _, val = part.partition("=")
        key = key.strip()
        if key.lower() == "meta":
            val = val.strip()
            if val.startswith("(") and val.endswith(")"):
                val = val[1:-1]
            meta += [m.partition("=")[0].strip() for m in split_top(val)]
        elif re.fullmatch(r"[A-Za-z_]\w*", key):
            main.append(key)
    return main, meta


class EngineIndex:
    def __init__(self, root: Path | None):
        self.root, self.cache = root, {}

    def lookup(self, name: str) -> str | None:
        if not self.root:
            return None
        if name in self.cache:
            return self.cache[name]
        pat = re.compile(r"\b" + re.escape(name) + r"\b")
        if not any((self.root / rel).is_dir() for rel in ENGINE_DIRS):
            self.cache[name] = "NOT SEARCHED (no engine source dirs under --engine-root)"
            return self.cache[name]
        hit = "not found"
        for rel in ENGINE_DIRS:
            base = self.root / rel
            if not base.is_dir():
                continue
            for dirpath, _, files in os.walk(base):
                for f in files:
                    if not f.endswith((".h", ".cpp", ".cs")):
                        continue
                    p = Path(dirpath) / f
                    try:
                        if pat.search(p.read_text(encoding="utf-8", errors="ignore")):
                            hit = "found in " + str(p.relative_to(self.root))
                            break
                    except OSError:
                        continue
                if hit != "not found":
                    break
            if hit != "not found":
                break
        self.cache[name] = hit
        return hit


def check_file(path: Path, d: dict, eng: EngineIndex, uht: dict | None = None) -> list[dict]:
    src = strip_comments(path.read_text(encoding="utf-8", errors="ignore"))
    obs = []
    for m in MACRO_RE.finditer(src):
        macro = m.group(1)
        # skip the macro's own #define and doc mentions like `UPROPERTY()` in strings
        line_start = src.rfind("\n", 0, m.start()) + 1
        if src[line_start:m.start()].lstrip().startswith("#"):
            continue
        inner, _ = balanced(src, m.end() - 1)
        line = src.count("\n", 0, m.start()) + 1
        main, meta = parse_items(inner)
        if macro == "UMETA":  # UMETA(...) is metadata only: UHT stores every key unchecked
            meta, main = meta + main, []
        entry = d[macro] if macro != "UMETA" else {"main": {}, "meta": {**d[macro]["main"], **d[macro]["meta"]}}
        uht_set = uht["_sets"].get(macro) if uht else None
        uht_tag = f"UHT {uht['engine_version']}" if uht else ""
        present = {x.lower() for x in main + meta}

        def add(kind, name, msg, unknown=False):
            o = {"file": str(path), "line": line, "macro": macro, "kind": kind, "name": name, "message": msg}
            if unknown and eng.root:
                o["engine"] = eng.lookup(name)
            obs.append(o)

        for name in main:
            low = name.lower()
            if uht_set is not None:
                if low in uht_set:
                    continue
                if low in entry["main"]:
                    add("NOT_IN_UHT", name, f"`{name}` is documented as a {macro} specifier, but {uht_tag} has no "
                        f"such bare specifier (\"Unknown specifier\" error there)")
                    continue
            elif low in entry["main"]:
                continue
            if low in entry["meta"]:
                if low not in d["_bare_ok"]:
                    add("META_USED_BARE", name, f"`{name}` is a meta key for {macro}; write it inside meta=(...) "
                        "(bare, UHT rejects it unless its default specifier table maps it)")
            else:
                where = f"in {uht_tag}'s tables or the dictionary" if uht_set is not None else "in the dictionary"
                add("UNKNOWN_MAIN", name, f"`{name}` is not a {macro} specifier {where}", True)
        for name in meta:
            low = name.lower()
            if low in entry["meta"]:
                continue
            if low in entry["main"] or (uht_set is not None and low in uht_set):
                add("MAIN_IN_META", name, f"`{name}` is a main {macro} specifier written inside meta=(...); "
                    "it works there only if UHT stores that specifier under the same metadata key "
                    "(some UCLASS display specifiers, e.g. AutoExpandCategories) — usually it does nothing")
                continue
            others = [k for k, e in d.items() if k not in (macro, "_bare_ok") and low in e["meta"]]
            if others:
                add("META_OTHER_MACRO", name, f"`{name}` is documented as a meta key for {', '.join(others)}, not {macro}")
            else:
                add("UNKNOWN_META", name, f"meta key `{name}` is unknown to the dictionary for {macro}", True)
        for name in main + meta:
            spec = entry["main"].get(name.lower()) or entry["meta"].get(name.lower())
            if not spec:
                continue
            for other in spec.get("incompatible") or []:
                if str(other).lower() in present and name.lower() < str(other).lower():
                    add("INCOMPATIBLE", name, f"`{name}` and `{other}` are marked incompatible")
            reqs = [str(r) for r in (spec.get("required") or spec.get("requires") or [])]
            if reqs and not any(r.lower() in present for r in reqs):
                # benui lists alternatives (ConfigHierarchyEditable: [Config, GlobalConfig]) -> any-of
                # on UPROPERTY, Config may also come from the class, so this stays an observation
                add("MISSING_REQUIRED", name, f"`{name}` is documented as requiring one of "
                    + ", ".join(f"`{r}`" for r in reqs))
    return obs


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--yaml-dir", default=str(HERE / "yaml"))
    ap.add_argument("--engine-root")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--uht", default=str(HERE / "uht-specifiers.json"),
                    help="UHT tables from extract_uht_specifiers.py; '' to ignore")
    a = ap.parse_args()
    d = load_dictionary(Path(a.yaml_dir))
    uht = load_uht(Path(a.uht) if a.uht else None)
    eng = EngineIndex(Path(a.engine_root) if a.engine_root else None)
    files = []
    for p in map(Path, a.paths):
        files += sorted(p.rglob("*.h")) if p.is_dir() else [p]
    obs = [o for f in files for o in check_file(f, d, eng, uht)]
    if a.json:
        print(json.dumps(obs, indent=1))
    else:
        for o in obs:
            tail = f"  [engine: {o['engine']}]" if o.get("engine") else ""
            print(f"{o['file']}:{o['line']}: {o['kind']}: {o['message']}{tail}")
        src = (f"UHT tables: UE {uht['engine_version']} @ {uht.get('engine_commit', '')[:12]}" if uht
               else "UHT tables: NOT ASSESSED (no uht-specifiers.json) — bare specifiers judged by the dictionary only")
        print(f"-- {len(files)} header(s), {len(obs)} observation(s). {src}. Observations, not verdicts: "
              "confirm against the pinned engine if it differs.", file=sys.stderr)
    return 1 if (a.strict and obs) else 0


if __name__ == "__main__":
    sys.exit(main())
