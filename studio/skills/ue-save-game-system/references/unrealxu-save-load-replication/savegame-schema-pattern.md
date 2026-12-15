> **Provenance.** Ported from `UnrealXu/UnrealEngine5-Skills` `skills/ue5-save-load-replication/references/savegame-schema-pattern.md` @ `c21bb87` (MIT, © 2026 UnrealXu). Record: `<STUDIO>/engine-reference/unreal/ue-ecosystem-merge.md`. **Engine: UNVERIFIED here.** Upstream targets UE 5.6–5.8 and states its API anchors pass `validate_engine_anchors.py` on UE 5.7.4 and 5.8.2 source; this template has not re-run it. Run `<STUDIO>/tools/unrealxu/scripts/validate_engine_anchors.py --engine-root <ENGINE>` against the pinned engine before relying on an anchor. Not in the code-pipeline Loading Table. Precedence and sibling mapping: `overview.md` in this folder.

# SaveGame Schema Pattern

## Structure
- `F...SaveData` for per-system snapshots.
- Stable keys (`FName`, GUID, or explicit slot IDs) for map-based lookup.
- Version field for migration.

## Flow
- Runtime -> `BuildSaveData()`
- Save container -> `USaveGame` map/array
- Load -> schema validation -> `RestoreFromSaveData()`

## Safety
- Validate counts, IDs, and bounds before applying loaded data.
- Return operation result object with reason text for failures.
