> **Provenance.** Ported from `UnrealXu/UnrealEngine5-Skills` `skills/ue5-world-interaction/references/spawner-randomization.md` @ `c21bb87` (MIT, © 2026 UnrealXu). Record: `<STUDIO>/engine-reference/unreal/ue-ecosystem-merge.md`. **Engine: UNVERIFIED here.** Upstream targets UE 5.6–5.8 and states its API anchors pass `validate_engine_anchors.py` on UE 5.7.4 and 5.8.2 source; this template has not re-run it. Run `<STUDIO>/tools/unrealxu/scripts/validate_engine_anchors.py --engine-root <ENGINE>` against the pinned engine before relying on an anchor. Not in the code-pipeline Loading Table. Precedence and sibling mapping: `overview.md` in this folder.

# Spawner Randomization

## Inputs
- Candidate item IDs
- Optional weight per item
- Spawn count, radius, and minimum spacing

## Algorithm
- Seed RNG explicitly when deterministic test runs are required.
- Pick item by weighted random.
- Sample spawn location and reject if blocked or too close to existing spawn.
- Spawn actor and assign payload data.

## Respawn Policy
- Full clear + regenerate.
- Incremental refill to target count.
- Manual hotkey-triggered rebuild in PIE.
