> **Provenance.** Ported from `UnrealXu/UnrealEngine5-Skills` `skills/ue5-pcg-building/references/shape-grammar-building-pattern.md` @ `c21bb87` (MIT, © 2026 UnrealXu). Record: `<STUDIO>/engine-reference/unreal/ue-ecosystem-merge.md`. **Engine: UNVERIFIED here.** Upstream targets UE 5.6–5.8 and states its API anchors pass `validate_engine_anchors.py` on UE 5.7.4 and 5.8.2 source; this template has not re-run it. Run `<STUDIO>/tools/unrealxu/scripts/validate_engine_anchors.py --engine-root <ENGINE>` against the pinned engine before relying on an anchor. Not in the code-pipeline Loading Table. Precedence and sibling mapping: `overview.md` in this folder.

# Shape Grammar Building Pattern

## Use Cases
- Rule-driven facade variation with deterministic output.
- District style switching without rebuilding full graphs.
- Fast iteration on floor and facade composition rules.

## Rule Design Checklist
- Define atomic modules first: base, mid, corner, top, roof.
- Keep grammar symbols readable and style-scoped.
- Isolate random choices behind explicit seeded selectors.
- Add hard constraints for min/max height and facade continuity.

## Integration Pattern
- Generate candidate points/transforms in PCG graph.
- Apply shape grammar stage for module sequence decisions.
- Emit final symbol-resolved meshes to output spawner.
- Record style/seed metadata tags for debug and replay.

## Common Pitfalls
- Mixing unit scales across module sets.
- Unstable rule order causing non-deterministic variation.
- Overly deep grammar chains causing heavy runtime cost.
