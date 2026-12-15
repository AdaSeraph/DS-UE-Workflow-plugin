---
paths:
  - "assets/data/**/*.json"
  - "Content/**/{Data,data}/**/*.json"
---

# Data File Rules

- All JSON files must be valid JSON — broken JSON blocks the entire build pipeline
- File naming: lowercase with underscores only, following `[system]_[name].json` pattern
- Every data file must have a documented schema (either JSON Schema or documented in the corresponding design doc)
- Numeric values must include comments or companion docs explaining what the numbers mean
- Use consistent key naming: **`snake_case` for keys within JSON files**, matching
  the `[system]_[name].json` file convention one line above and the engine idiom
  every other standard in this repo uses.

  > **On Unreal this costs you a mapping layer — budget for it rather than
  > changing the keys.** Reflection-based JSON import binds by property name, and
  > UE properties are `PascalCase` per `naming.variables`, so a snake_case file
  > does not bind directly to the `USTRUCT` that consumes it. Use a wire-format
  > struct (or a Data Table row struct imported from CSV/JSON) that maps once into
  > your real type. Do **not** switch the file to PascalCase to avoid the mapping:
  > keys are the data contract. Document the struct as a wire-format boundary —
  > that is the intended shape. Data that designers tune in-editor belongs in Data
  > Assets / Data Tables under `Content/`, not in JSON.
- No orphaned data entries — every entry must be referenced by code or another data file
- Version data files when making breaking schema changes
- Include sensible defaults for all optional fields

## Examples

**Correct** naming and structure (`combat_enemies.json`):

```json
{
  "goblin": {
    "base_health": 50,
    "base_damage": 8,
    "move_speed": 3.5,
    "loot_table": "loot_goblin_common"
  },
  "goblin_chief": {
    "base_health": 150,
    "base_damage": 20,
    "move_speed": 2.8,
    "loot_table": "loot_goblin_rare"
  }
}
```

**Incorrect** (`EnemyData.json`):

```json
{
  "Goblin": { "hp": 50 }
}
```

Violations: uppercase filename, uppercase key, no `[system]_[name]` pattern, missing required fields.
