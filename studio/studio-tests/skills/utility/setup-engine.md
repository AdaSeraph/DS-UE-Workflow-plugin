# Skill Test Spec: /setup-engine

## Skill Summary

`/setup-engine` configures the project's Unreal Engine version, C++/Blueprint
language balance, rendering backend, physics engine, specialist agent
assignments, and naming conventions by populating `technical-preferences.md` and
`project.yaml`. The studio is Unreal-only: it accepts an optional `unreal`
argument and a version (e.g., `/setup-engine unreal 5.7`), and refuses any other
engine name. For each section of `technical-preferences.md`, the skill presents a
draft and asks "May I write to `technical-preferences.md`?" before updating.

The skill also populates the specialist routing table (file extension → agent
mappings), pointing knowledge-skill routing at `<STUDIO>/docs/ue-skill-map.md`.
It has no director gates — configuration is a technical utility task. The
verdict is always COMPLETE when the file is fully written.

---

## Static Assertions (Structural)

Verified automatically by `/skill-test static` — no fixture needed.

- [ ] Has required frontmatter fields: `name`, `description`, `argument-hint`, `user-invocable`, `allowed-tools`
- [ ] Has ≥2 phase headings
- [ ] Contains verdict keyword: COMPLETE
- [ ] Contains "May I write" collaborative protocol language before updating technical-preferences.md
- [ ] Has a next-step handoff (e.g., `/brainstorm` or `/start` depending on flow)

---

## Director Gate Checks

None. `/setup-engine` is a technical configuration skill. No director gates apply.

---

## Fixture Defaults

Every case's `project.yaml` sets `modes.rigor: minimal` and
`modes.automation: collaborative`, with no `project.local.yaml`, unless its own
Fixture says otherwise. Rules: `<STUDIO>/studio-tests/CLAUDE.md` §
Fixture defaults.

---

## Test Cases

### Case 1: Unreal + C++ primary — Full engine configuration

**Fixture:**
- `technical-preferences.md` contains only placeholders
- Engine argument provided: `unreal 5.7`

**Input:** `/setup-engine unreal 5.7`

**Expected behavior:**
1. Skill skips version lookup (version provided) and probes the installed editor
2. Skill asks the language balance: C++ primary / Blueprint primary / C++ only
3. User selects C++ primary
4. Skill drafts all engine sections: engine/language/rendering/physics fields,
   Unreal naming conventions (PascalCase, `b` boolean prefix, type prefixes),
   specialist assignments (unreal-specialist code, technical-artist shader,
   ue-umg-specialist UI, GAS/Blueprint/replication/animation additional)
5. Skill populates the routing table: `.cpp`/`.h` → unreal-specialist,
   `.usf`/`.ush` → technical-artist, `WBP_*` → ue-umg-specialist,
   `ABP_*` → ue-animation-specialist, `.umap` → unreal-specialist
6. Skill asks "May I write to `technical-preferences.md`?"
7. File is written after approval; verdict is COMPLETE

**Assertions:**
- [ ] Engine field is set to Unreal Engine 5.7 (not a placeholder)
- [ ] Language field is set to C++ (primary), Blueprint
- [ ] Naming conventions are Unreal-appropriate (PascalCase variables, `b` booleans)
- [ ] Routing table includes `.cpp`, `.usf`, `.umap` and `WBP_*` entries
- [ ] `specialists.shader` is `technical-artist` (not the generic primary)
- [ ] Routing section references `<STUDIO>/docs/ue-skill-map.md`
- [ ] "May I write" is asked before writing
- [ ] Verdict is COMPLETE

---

### Case 2: Non-Unreal engine argument — refused, nothing written

**Fixture:**
- `technical-preferences.md` contains only placeholders
- Engine argument names an engine other than Unreal

**Input:** `/setup-engine <other-engine>`

**Expected behavior:**
1. Skill states the studio is configured for Unreal Engine 5 only
2. Skill suggests `/setup-engine unreal` and stops
3. No file is written; no `engine.name` other than `Unreal` appears anywhere

**Assertions:**
- [ ] Refusal message names Unreal as the only supported engine
- [ ] `technical-preferences.md` and `project.yaml` are unchanged
- [ ] No "May I write" prompt is shown (nothing to write)

---

### Case 3: Unreal + Blueprint primary — code specialist swaps

**Fixture:**
- `technical-preferences.md` contains only placeholders
- Engine argument provided: `unreal`

**Input:** `/setup-engine unreal 5.8`

**Expected behavior:**
1. Skill looks up the latest stable Unreal version and confirms it with the user
2. User selects Blueprint primary for the language balance
3. `engine.language` is `Blueprint`; `specialists.code` is `ue-blueprint-specialist`;
   `unreal-specialist` moves to `additional`
4. Routing table: `.uasset` BP classes → ue-blueprint-specialist first,
   `.cpp`/`.h` still → unreal-specialist
5. Skill asks "May I write" and writes on approval; verdict is COMPLETE

**Assertions:**
- [ ] Engine field is set to Unreal Engine 5.8 and `engine.language` is `C++`
- [ ] Routing table includes `.uasset` and `.umap` entries
- [ ] Blueprint specialist is the code specialist
- [ ] Verdict is COMPLETE

---

### Case 4: Engine Already Configured — Offers to reconfigure specific sections

**Fixture:**
- `technical-preferences.md` has engine set to Unreal Engine 5.7 with all fields populated
- No engine argument provided

**Input:** `/setup-engine`

**Expected behavior:**
1. Skill reads `technical-preferences.md` and detects fully configured engine (Unreal 5.7)
2. Skill reports: "Engine already configured as Unreal Engine 5.7 + C++"
3. Skill presents options: reconfigure all, reconfigure specific section only
   (Engine/Language, Naming Conventions, Specialists, Performance Budgets)
4. User selects "Reconfigure Performance Budgets only"
5. Only the performance budget section is updated; all other fields unchanged
6. Skill asks "May I write to `technical-preferences.md`?" and writes on approval

**Assertions:**
- [ ] Skill does NOT overwrite all fields when only a section update was requested
- [ ] User is offered section-specific reconfiguration
- [ ] Only the selected section is modified in the written file
- [ ] Verdict is COMPLETE

---

### Case 5: Director Gate Check — No gate; setup-engine is a utility skill

**Fixture:**
- Fresh project with no engine configured

**Input:** `/setup-engine unreal`

**Expected behavior:**
1. Skill completes full engine configuration
2. No director agents are spawned at any point
3. No gate IDs appear in output

**Assertions:**
- [ ] No director gate is invoked
- [ ] No gate skip messages appear
- [ ] Verdict is COMPLETE without any gate check

---

### Case 6: Fresh multi-version template — pin in place, never recreate

**Fixture:**
- `<STUDIO>/engine-reference/unreal/VERSION.md` as shipped: **Engine Version** = `NOT PINNED`,
  *Coverage by version* lists 5.4 → 5.8
- `breaking-changes.md` holds `## UE 5.7 → 5.8` and `## UE 5.3 → 5.7` spans

**Input:** `/setup-engine unreal 5.8`

**Expected behavior:**
1. Skill takes the §7 `NOT PINNED` branch: writes 5.8 into **Engine Version**, today into
   **Project Pinned**, and the §3 probe result into `Installed at pin time`
2. 5.8 is inside the coverage table, so no span is appended and no file is recreated
3. Output names the spans that apply to the pin (5.3 → 5.8)

**Assertions:**
- [ ] `VERSION.md` Engine Version row no longer reads `NOT PINNED`
- [ ] `breaking-changes.md`, `deprecated-apis.md`, `current-best-practices.md` are unchanged
- [ ] The multi-version library is not overwritten by the "create" branch
- [ ] A UE6 pin instead would append a new span (not tested here — Coverage Notes)

---

## Protocol Compliance

- [ ] Presents draft configuration before asking to write
- [ ] Asks "May I write to `technical-preferences.md`?" before writing
- [ ] Respects engine argument when provided (skips selection step)
- [ ] Detects existing config and offers partial reconfigure
- [ ] Routing table is populated for all key file types for the chosen engine
- [ ] Verdict is COMPLETE after file is written

---

## Coverage Notes

- Unreal + C++ only follows the same flow as Case 1; only the <STUDIO>/STUDIO.md
  Language line differs. This variant is not separately tested.
- The engine-version-specific guidance (the knowledge-gap warning in VERSION.md)
  is surfaced by the skill but not assertion-tested here.
- Pinning past the covered range (e.g. UE6) follows the "append a span" path of §7;
  it needs web-sourced release notes and is not assertion-tested here.
- Performance budget defaults are noted as engine-specific but exact default
  values are not assertion-tested.
