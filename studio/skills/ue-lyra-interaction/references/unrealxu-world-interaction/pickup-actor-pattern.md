> **Provenance.** Ported from `UnrealXu/UnrealEngine5-Skills` `skills/ue5-world-interaction/references/pickup-actor-pattern.md` @ `c21bb87` (MIT, © 2026 UnrealXu). Record: `<STUDIO>/engine-reference/unreal/ue-ecosystem-merge.md`. **Engine: UNVERIFIED here.** Upstream targets UE 5.6–5.8 and states its API anchors pass `validate_engine_anchors.py` on UE 5.7.4 and 5.8.2 source; this template has not re-run it. Run `<STUDIO>/tools/unrealxu/scripts/validate_engine_anchors.py --engine-root <ENGINE>` against the pinned engine before relying on an anchor. Not in the code-pipeline Loading Table. Precedence and sibling mapping: `overview.md` in this folder.

# Pickup Actor Pattern

## Components
- Root scene component
- Collision sphere/capsule for interaction
- Visual component (static mesh/skeletal mesh/VFX)

## Interaction Flow
- Detect candidate interactor.
- Validate authority and eligibility.
- Attempt inventory/state mutation.
- Broadcast success/failure events.
- Apply lifecycle policy (destroy or persist).

## Optional UX
- Outline/custom depth on hover.
- Floating text or toast feedback.
