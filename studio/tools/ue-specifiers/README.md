# ue-specifiers — reflection specifier dictionary and checker

Catches the specifier mistakes that compile: UHT accepts **any** key inside `meta=(...)`,
so an invented or misspelt meta key (`meta=(ClampRange="0,100")`) builds and silently
does nothing. The dictionary is benui's — the data behind
[benui.ca/unreal/uproperty](https://benui.ca/unreal/uproperty/) and its sibling pages.

| File | What |
|---|---|
| `yaml/` | `benui-dev/UE-Specifier-Docs` `yaml/` @ `6964704` (2025-03-11), **unmodified** — 453 entries: UPROPERTY 157, UCLASS 71, UFUNCTION 61, USTRUCT 10, UENUM 8, UPARAM 7, UINTERFACE 7, UMETA 5, command-line args 127 |
| `LICENSE`, `NOTICE` | Apache-2.0 text from upstream; NOTICE states what this template changed |
| `supplement.yml` | Studio data, not upstream: UE 5.8 names benui lacks (from the quodsoler 5.8 list), and meta keys UHT also takes bare |
| `gen_specifier_docs.py` | Renders `yaml/` into `<STUDIO>/skills/ue-cpp-foundations/references/benui-specifiers/` (folder replaced each run) |
| `check_specifiers.py` | Scans headers, prints observations (`UNKNOWN_META`, `META_USED_BARE`, `MAIN_IN_META`, `INCOMPATIBLE`, …). Never edits code; `--engine-root` searches engine source for unknown names; `--strict` exits 1 on any observation |
| `extract_uht_specifiers.py`, `uht-specifiers.json` | Studio tool and its output: the bare specifiers UHT itself accepts per macro, read from an engine's `EpicGames.UHT/Specifiers/*.cs` and table hierarchy. Current file: **UE 5.8.4** (`AdaSeraph/UnrealEngine5.8` @ `f45729c`). When present it is the checker's authority for bare names (`NOT_IN_UHT` for benui entries UHT lacks); absent, the checker prints `UHT tables: NOT ASSESSED` |
| `tests/` | Offline fixture test (`Hallucinated.h`, one of each mistake) |

```bash
python3 -I "$DSH_UE_STUDIO_ROOT/tools/ue-specifiers/check_specifiers.py" Source/MyGame
```

```bash
python3 -I "$DSH_UE_STUDIO_ROOT/tools/ue-specifiers/check_specifiers.py" Source/MyGame --engine-root "C:/Program Files/Epic Games/UE_5.8"
```

```bash
python3 -I "$DSH_UE_STUDIO_ROOT/tools/ue-specifiers/tests/test_check_specifiers.py"
```

For another engine version: `python3 -I <STUDIO>/tools/ue-specifiers/extract_uht_specifiers.py --engine-root <UE root>`, then re-run the generator.

Needs Python 3.9+ and PyYAML. Observations, not verdicts (`<STUDIO>/scripts` convention):
the dictionary is community-maintained and predates the newest engine, so "unknown"
means "confirm it in the pinned engine", not "wrong". Validated 2026-11-02: 0 observations
on the 332 headers of `tumourlove/monolith` 0.24 (shipping UE 5.7/5.8 code), with and without the UE 5.8.4 UHT tables.

Re-sync: replace `yaml/` from a newer upstream commit, re-run the generator, the test and
the checker on a known-clean corpus; update the commit pin here, in `NOTICE`, in the
generator's `UPSTREAM` line and in `<STUDIO>/engine-reference/unreal/ue-knowledge-distillation-merge.md`.
