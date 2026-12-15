> **Provenance.** Ported from `UnrealXu/UnrealEngine5-Skills` `skills/ue5-blueprint-workflow/references/hotkey-fast-path.md` @ `c21bb87` (MIT, © 2026 UnrealXu). Record: `<STUDIO>/engine-reference/unreal/ue-ecosystem-merge.md`. **Engine: UNVERIFIED here.** Upstream targets UE 5.6–5.8 and states its API anchors pass `validate_engine_anchors.py` on UE 5.7.4 and 5.8.2 source; this template has not re-run it. Run `<STUDIO>/tools/unrealxu/scripts/validate_engine_anchors.py --engine-root <ENGINE>` against the pinned engine before relying on an anchor. Not in the code-pipeline Loading Table. Precedence and sibling mapping: `overview.md` in this folder.

# Hotkey Fast Path

## Mandatory Sequence
1. `blueprint_modify(operation=add_input_key_event, key_name=..., reuse_existing=true)`
2. Query or inspect pins only if needed.
3. Connect exec and data pins.
4. Validate graph compile result.

## Key Names
- Use UE key names like `One`, `SpaceBar`, `A`, `LeftMouseButton`.
- Digits like `"1"` are acceptable if tooling normalizes them.

## Anti-Pattern
- Do not try multiple generic `NodeClass/Event` guesses before the fast path.
