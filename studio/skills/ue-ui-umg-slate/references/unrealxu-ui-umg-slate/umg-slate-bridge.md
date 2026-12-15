> **Provenance.** Ported from `UnrealXu/UnrealEngine5-Skills` `skills/ue5-ui-umg-slate/references/umg-slate-bridge.md` @ `c21bb87` (MIT, © 2026 UnrealXu). Record: `<STUDIO>/engine-reference/unreal/ue-ecosystem-merge.md`. **Engine: UNVERIFIED here.** Upstream targets UE 5.6–5.8 and states its API anchors pass `validate_engine_anchors.py` on UE 5.7.4 and 5.8.2 source; this template has not re-run it. Run `<STUDIO>/tools/unrealxu/scripts/validate_engine_anchors.py --engine-root <ENGINE>` against the pinned engine before relying on an anchor. Not in the code-pipeline Loading Table. Precedence and sibling mapping: `overview.md` in this folder.

# UMG + Slate Bridge Pattern

## When to Use
- Use UMG for layout, animation, and designer iteration.
- Use Slate for custom drawing, dense grid logic, or low-level input handling.

## Bridge Shape
- `UWidget` host class owns `TSharedPtr<SWidget>`.
- `RebuildWidget()` creates Slate instance.
- Blueprint API on host widget forwards data/config to Slate widget.

## Data Updates
- Prefer event-driven refresh from gameplay component delegates.
- Avoid per-frame polling when data change events are available.
