> **Provenance.** Ported from `UnrealXu/UnrealEngine5-Skills` `skills/ue5-blueprint-workflow/references/bp-node-patterns.md` @ `c21bb87` (MIT, © 2026 UnrealXu). Record: `<STUDIO>/engine-reference/unreal/ue-ecosystem-merge.md`. **Engine: UNVERIFIED here.** Upstream targets UE 5.6–5.8 and states its API anchors pass `validate_engine_anchors.py` on UE 5.7.4 and 5.8.2 source; this template has not re-run it. Run `<STUDIO>/tools/unrealxu/scripts/validate_engine_anchors.py --engine-root <ENGINE>` against the pinned engine before relying on an anchor. Not in the code-pipeline Loading Table. Precedence and sibling mapping: `overview.md` in this folder.

# Blueprint Node Patterns

## Feature Chain Pattern
- Entry event
- Guard branch (optional)
- Core action node(s)
- Output feedback (`PrintString` or UI update)

## Pin Wiring Pattern
- Connect exec flow first.
- Then connect data pins.
- Set defaults only when data source is absent.

## Validation Pattern
- Inspect node pins for dynamic nodes before final wiring.
- Compile after each logical chunk to isolate faults.
