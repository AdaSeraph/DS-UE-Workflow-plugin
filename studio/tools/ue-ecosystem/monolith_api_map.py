#!/usr/bin/env python3
"""Distill tumourlove/monolith's action handlers into an intent -> engine C++ API map.

Monolith (MIT) wraps the Unreal Editor in ~1,400 MCP actions. Each action is
registered with a natural-language description and a param schema, and its C++
handler calls the engine's editor APIs (UMaterialEditingLibrary,
FBlueprintEditorUtils, FKismetEditorUtilities, Niagara editor view models,
UAnimationBlueprintLibrary, graph schemas ...). This script reads that source
statically and writes, per domain, one row per action:

    action | what it does (Monolith's description) | params | engine calls in the handler

plus a per-domain ranking of the engine APIs by how many actions use them. No
code is compiled or run; call extraction is lexical (static `Type::Func(`,
editor/engine subsystems, NewObject<T>, and a whitelist of lifecycle members such
as PostEditChange, MarkPackageDirty, RequestCompile), followed one level into
helpers defined in the same module.

    python3 -I tools/ue-ecosystem/monolith_api_map.py <monolith clone> [out_dir]

Default out_dir: .claude/skills/ue-editor-tools/references/monolith-editor-api-map/
(only the generated `gen-*.md` files are replaced; hand-written files stay).
Record: docs/engine-reference/unreal/ue-knowledge-distillation-merge.md.
"""
from __future__ import annotations

import collections
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PIN = "0.24.x @ `4548266` (2026-10-18)"
DOMAINS = {  # out stem -> (title, module dirs)
    "blueprint": ("Blueprint", ["MonolithBlueprint"]),
    "material": ("Material", ["MonolithMaterial"]),
    "niagara": ("Niagara", ["MonolithNiagara"]),
    "animation": ("Animation", ["MonolithAnimation"]),
}
SKIP_CLASS = re.compile(
    r"^(F?Monolith\w*|FJson\w*|TJson\w*|FString|FName|FText|FMath|FCString|FChar|FPaths|FGuid|FDateTime|"
    r"FParamSchemaBuilder|FPlatform\w*|FCommandLine|FLinearColor|FVector\w*|FRotator|FTransform|FQuat|"
    r"TArray|TMap|TSet|TSharedPtr|TSharedRef|MakeShared|FColor|FIntPoint|FBox\w*|FTimespan|FRegexMatcher|"
    r"FRegexPattern|LexToString|FCrc|FBase64|FMD5|FSHA1|FTCHARToUTF8|FUTF8ToTCHAR|FStringView|"
    r"TEXT|FFormatNamedArguments|FNumberFormattingOptions|FPlatformTime|FScopeLock|StaticEnum|"
    r"FAutomationTestBase|FTestHelpers|FBulkFill\w*)$")
MEMBER_WHITELIST = set("""
AllocateDefaultPins AddNode RemoveNode Modify MarkPackageDirty PreEditChange PostEditChange
PostEditChangeProperty PostEditChangeChainProperty RequestCompile TryCreateConnection BreakAllPinLinks
BreakLinkTo MakeLinkTo ReconstructNode SetDirtyFlag PostPlacedNewNode NotifyGraphChanged CreatePin
FindPin FindPinChecked GetSchema CreateNewGuid GetEmitterHandles GetEmitterData GetExposedParameters
GetUserParameters AddParameter RemoveParameter SetParameterValue GetExpressions
GetExpressionInputForProperty ForceRecompileForRendering UpdateCachedExpressionData
SetScalarParameterValueEditorOnly SetVectorParameterValueEditorOnly SetTextureParameterValueEditorOnly
SetStaticSwitchParameterValueEditorOnly ClearParameterValuesEditorOnly GetSkeleton GetReferenceSkeleton
FindBoneIndex ExecuteAction AddNotifyEvent RefreshCacheData MarkRawDataAsModified PostProcessSequence
SetSequenceLength ExportText_Direct ImportText_Direct SetPropertyValue_InContainer ContainerPtrToValuePtr
FindPropertyByName FindFunctionByName GetDefaultObject PostLoad SetSkeleton AddSlotGroupName
GetController AddTrack SetEditorProperty GetEditorProperty CompileFromModel InitializeFromSource
""".split())
DEF_RE = re.compile(
    r"(?m)^[ \t]*(?:static[ \t]+|inline[ \t]+|FORCEINLINE[ \t]+)*[\w:<>,\*&\t ]+?\b"
    r"((?:\w+::)*\w+)[ \t]*\(([^;{}]*?)\)\s*(?:const\s*)?(?:override\s*)?\{")
STATIC_CALL_RE = re.compile(r"\b((?:[UFAIES][A-Z]\w*)|(?:UE(?:::\w+)+))::([A-Z]\w*)\s*\(")
SUBSYS_RE = re.compile(r"Get(?:Editor|Engine|World|GameInstance|LocalPlayer)?Subsystem\s*<\s*(\w+)\s*>")
NEWOBJ_RE = re.compile(r"\bNewObject\s*<\s*(\w+)\s*>")
MEMBER_RE = re.compile(r"(?:->|\.)([A-Z]\w*)\s*\(")
CALL_RE = re.compile(r"\b(\w+)\s*\(")
TEXT_RE = re.compile(r'TEXT\(\s*"((?:[^"\\]|\\.)*)"\s*\)|"((?:[^"\\]|\\.)*)"')


def strip_comments(src: str) -> str:
    out, i, n = [], 0, len(src)
    while i < n:
        c = src[i]
        if c == '"':  # copy string literal verbatim
            j = i + 1
            while j < n and src[j] != '"':
                j += 2 if src[j] == "\\" else 1
            out.append(src[i:j + 1]); i = j + 1
        elif src.startswith("//", i):
            j = src.find("\n", i); i = n if j < 0 else j
        elif src.startswith("/*", i):
            j = src.find("*/", i + 2); seg = src[i:(n if j < 0 else j + 2)]
            out.append("\n" * seg.count("\n")); i = n if j < 0 else j + 2
        else:
            out.append(c); i += 1
    return "".join(out)


def match(src: str, i: int, open_c: str, close_c: str) -> int:
    """src[i] == open_c; return index after the matching close_c (string-aware)."""
    depth, n = 0, len(src)
    while i < n:
        c = src[i]
        if c == '"':
            i += 1
            while i < n and src[i] != '"':
                i += 2 if src[i] == "\\" else 1
        elif c == open_c:
            depth += 1
        elif c == close_c:
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return n


def split_args(s: str) -> list[str]:
    parts, depth, cur, i = [], 0, [], 0
    while i < len(s):
        c = s[i]
        if c == '"':
            j = i + 1
            while j < len(s) and s[j] != '"':
                j += 2 if s[j] == "\\" else 1
            cur.append(s[i:j + 1]); i = j + 1; continue
        if c in "([{<" and not (c == "<" and depth == 0 and False):
            depth += c != "<"
        if c in ")]}":
            depth -= 1
        if c == "," and depth == 0:
            parts.append("".join(cur).strip()); cur = []
        else:
            cur.append(c)
        i += 1
    parts.append("".join(cur).strip())
    return parts


def text_of(expr: str) -> str:
    return "".join((a or b) for a, b in TEXT_RE.findall(expr)).replace('\\"', '"')


def load_module(src_root: Path, mods: list[str]):
    text = ""
    for m in mods:
        for p in sorted((src_root / m).rglob("*.cpp")):
            if "/Tests/" in str(p) or p.name.endswith("Tests.cpp"):
                continue
            text += "\n" + strip_comments(p.read_text(encoding="utf-8", errors="ignore"))
    funcs: dict[str, str] = {}
    for m in DEF_RE.finditer(text):
        name = m.group(1).split("::")[-1]
        if name in ("if", "for", "while", "switch", "catch", "return"):
            continue
        body = text[m.end() - 1:match(text, m.end() - 1, "{", "}")]
        funcs.setdefault(name, "")
        funcs[name] += body
    return text, funcs


def engine_calls(body: str) -> collections.Counter:
    c = collections.Counter()
    for cls, fn in STATIC_CALL_RE.findall(body):
        if SKIP_CLASS.match(cls) or fn in ("StaticClass", "StaticStruct", "Get", "StaticEnum"):
            continue
        c[f"{cls}::{fn}"] += 1
    for s in SUBSYS_RE.findall(body):
        c[f"Get*Subsystem<{s}>"] += 1
    for t in NEWOBJ_RE.findall(body):
        c[f"NewObject<{t}>"] += 1
    for mm in MEMBER_RE.findall(body):
        if mm in MEMBER_WHITELIST or mm.endswith("EditorOnly"):
            c[f"->{mm}"] += 1
    if "FScopedTransaction" in body or "BeginTransaction" in body:
        c["FScopedTransaction / GEditor->BeginTransaction"] += 1
    return c


def handler_calls(body: str, funcs: dict[str, str], handlers: set[str]) -> collections.Counter:
    total = engine_calls(body)
    seen = set()
    for depth in range(2):  # follow module-local helpers two levels
        nxt = ""
        for name in set(CALL_RE.findall(body)):
            if name in funcs and name not in seen and name not in handlers:
                seen.add(name); nxt += funcs[name]
        if not nxt:
            break
        total.update(engine_calls(nxt))
        body = nxt
    return total


def registrations(text: str):
    for m in re.finditer(r"\bRegisterAction\s*\(", text):
        end = match(text, m.end() - 1, "(", ")")
        args = split_args(text[m.end():end - 1])
        if len(args) < 4 or "TEXT" not in args[0]:
            continue
        ns, name, desc, handler = text_of(args[0]), text_of(args[1]), text_of(args[2]), args[3]
        schema = ",".join(args[4:])
        params = []
        for pm in re.finditer(r"\.(Required|Optional)(\w*)\s*\(\s*TEXT\(\s*\"(\w+)\"", schema):
            params.append(pm.group(3) + ("" if pm.group(1) == "Required" else "?"))
        hm = re.search(r"&\s*(?:\w+::)*(\w+)\s*\)", handler)
        lam = handler[handler.find("{"):] if "CreateLambda" in handler else ""
        yield ns, name, desc, (hm.group(1) if hm else None), lam, params


def md_cell(s: str, limit: int) -> str:
    s = " ".join(s.split()).replace("|", "\\|")
    return s if len(s) <= limit else s[:limit - 1].rstrip() + "…"


BANNER = """> **Provenance.** Generated by `tools/ue-ecosystem/monolith_api_map.py` from `tumourlove/monolith` {pin}
> (MIT, © 2026 tumourlove), `Source/{mods}/Private/*.cpp`. Descriptions and param names are Monolith's;
> the engine-call column is a lexical extraction from each handler and the module-local helpers it calls
> (two levels), not a compiled call graph. Record: `docs/engine-reference/unreal/ue-knowledge-distillation-merge.md`.
>
> **Engine: UNVERIFIED here.** Monolith builds on UE 5.7 and 5.8; this template has not compiled it. Below 5.7
> an API here may not exist. Confirm a call in the pinned engine's headers before writing it
> (`/learn-engine-api`, or `unreal-specialist`'s API Verification Service).
>
> **In this template.** Read `README.md` in this folder first — it is the curated intent → API dictionary;
> this file is the evidence behind it. Monolith is **not installed** by the studio (`/ue5-mcp`
> `references/mcp-server-landscape.md`); the action names matter only if a project adopts it by ADR.
> Find an action with Grep (`^\\| \\`name\\``) and read that range.
"""


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__); return 2
    src_root = Path(sys.argv[1]) / "Source"
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / ".claude/skills/ue-editor-tools/references/monolith-editor-api-map"
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("gen-*.md"):
        old.unlink()
    summary = []
    for stem, (title, mods) in DOMAINS.items():
        text, funcs = load_module(src_root, mods)
        regs = list(registrations(text))
        handlers = {h for *_, h, _, _ in [(r[0], r[1], r[2], r[3], r[4], r[5]) for r in regs] if h}
        rows, rank, rank_ex = [], collections.Counter(), collections.defaultdict(list)
        for ns, name, desc, h, lam, params in regs:
            body = lam or funcs.get(h or "", "")
            if not body:  # could not assess: say so, never print it as "no engine calls"
                rows.append(f"| `{name}` | {md_cell(desc, 180)} | {md_cell(', '.join(params), 90)} | "
                            f"**NOT EXTRACTED** — handler `{h}` not located in the module source |")
                continue
            calls = handler_calls(body, funcs, handlers)
            top = [k for k, _ in calls.most_common() if not k.startswith("FScopedTransaction")][:8]
            for k in calls:
                rank[k] += 1
                if len(rank_ex[k]) < 4:
                    rank_ex[k].append(f"{ns}.{name}")
            tx = " · tx" if "FScopedTransaction / GEditor->BeginTransaction" in calls else ""
            rows.append(f"| `{name}` | {md_cell(desc, 180)} | {md_cell(', '.join(params), 90)} | "
                        f"{md_cell(', '.join(f'`{t}`' for t in top), 400) or '—'}{tx} |")
        lines = [f"# Monolith → engine API map — {title} (generated)", "",
                 BANNER.format(pin=PIN, mods="{" + ",".join(mods) + "}"), "",
                 f"{len(regs)} actions. `?` = optional param; `tx` = the handler opens an undo transaction; "
                 "`—` = the handler was read and matched no engine call (pure reflection reads or JSON shaping); "
                 "**NOT EXTRACTED** = the handler was not found, so nothing is known about it.", "",
                 "## Engine APIs by number of actions using them", "",
                 "| API | Actions | e.g. |", "|---|---|---|"]
        for k, n in rank.most_common(60):
            lines.append(f"| `{k}` | {n} | {', '.join(f'`{e}`' for e in rank_ex[k])} |")
        lines += ["", "## Actions", "", "| Action | What it does | Params | Engine calls (most used first) |",
                  "|---|---|---|---|"] + rows
        (out / f"gen-{stem}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        summary.append((stem, len(regs), sum(1 for r in rows if r.endswith("— |")),
                        sum(1 for r in rows if "**NOT EXTRACTED**" in r)))
    bad = 0
    for stem, n, empty, missing in summary:
        print(f"{stem}: {n} actions, {empty} with no engine call matched (reads/JSON only), "
              f"{missing} NOT EXTRACTED (handler not located)")
        bad += missing + (n == 0)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
