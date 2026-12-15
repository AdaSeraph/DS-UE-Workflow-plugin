> **Provenance.** Ported from `UnrealXu/UnrealEngine5-Skills` `skills/ue5-ui-umg-slate/references/tooltip-patterns.md` @ `c21bb87` (MIT, © 2026 UnrealXu). Record: `<STUDIO>/engine-reference/unreal/ue-ecosystem-merge.md`. **Engine: UNVERIFIED here.** Upstream targets UE 5.6–5.8 and states its API anchors pass `validate_engine_anchors.py` on UE 5.7.4 and 5.8.2 source; this template has not re-run it. Run `<STUDIO>/tools/unrealxu/scripts/validate_engine_anchors.py --engine-root <ENGINE>` against the pinned engine before relying on an anchor. Not in the code-pipeline Loading Table. Precedence and sibling mapping: `overview.md` in this folder.

# Tooltip Patterns

## Placement
- Anchor near cursor or target widget.
- Apply fixed offset.
- Flip horizontally/vertically when near viewport edges.
- Clamp final position to viewport bounds.

## Content
- First line: item display name and quantity.
- Second line: short description or fallback text.

## Lifecycle
- Show on hover enter.
- Update position while active.
- Hide immediately on hover leave or invalid target.
