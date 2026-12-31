# /setup-engine — Section 11: Upgrade Subcommand

> Part of `/setup-engine`. `SKILL.md` names when to read this file; the settings it
> resolved and the rules under its later headings still apply here.

## 11. Upgrade Subcommand

**In this file:**

- Step 1 — Read Current Version State
- Step 2 — Fetch Migration Guide
- Step 3 — Pre-Upgrade Audit
- Step 4 — Confirm Before Updating
- Step 5 — Update VERSION.md
- Step 6 — Post-Upgrade Reminder

`/setup-engine upgrade [old-version] [new-version]` — the main reason this skill still exists.

### Step 1 — Read Current Version State

Read `<STUDIO>/engine-reference/unreal/VERSION.md` to confirm the current pinned
version, risk level, and any migration note URLs already recorded. If
`old-version` was not provided as an argument, use the pinned version from this
file.

### Step 2 — Fetch Migration Guide

Use WebSearch and web_fetch:

- Search: `"Unreal Engine [old-version] to [new-version] migration guide"`
- Search: `"Unreal Engine [new-version] release notes breaking changes"`
- Fetch the migration guide URL from VERSION.md if one is already recorded,
  or use the URL found via search.

Extract: renamed APIs, removed APIs, changed defaults, behavior changes, and
any "must migrate" items.

### Step 3 — Pre-Upgrade Audit

Scan the project's **actual** source layout — the **code root** (resolve per
`<STUDIO>/docs/code-root-resolution.md`), `Config/` and `Plugins/` — for code that
uses APIs known to be deprecated or changed in the target version:

> ⚠️ **Not `src/`.** This project has no `src/` directory. A grep against a path that does not
> exist returns zero hits and reads as "clean" — a false all-clear. If a pattern returns zero,
> confirm the subsystem genuinely is not used before recording "not affected".

- Use Grep to search for deprecated API names extracted from the migration
  guide (e.g., old function names, removed classes, changed `UPROPERTY` specifiers),
  across `Source/**/*.{h,cpp}` and `Plugins/*/Source/**`
- List each file that matches, with the specific API reference found

Present the audit results as a table:

```
Pre-Upgrade Audit: Unreal Engine [old-version] → [new-version]
==============================================================

Files requiring changes:
  File                                         | Deprecated API Found | Effort
  -------------------------------------------- | -------------------- | ------
  Source/<Module>/Private/Player/MoveComp.cpp   | old_api_name         | Low

Plugin-surface changes (check each enabled plugin):
  - Mover / GAS / PoseSearch / Enhanced Input — [what changed, or "none surfaced"]

Breaking changes to watch:
  - [from the migration guide]

Recommended migration order (dependency-sorted):
  1. [fewest dependencies first]
```

If no deprecated APIs are found in the code root, report: "No deprecated API usage
found in the code root — upgrade may be low-risk."

### Step 4 — Confirm Before Updating

> "Pre-upgrade audit complete. Found [N] files using deprecated APIs.
> Proceed with updating VERSION.md to [new-version]?
> (This updates the pin and records migration notes — it does **not** change
> source files. Source migration is done manually or via stories.)"

Wait for explicit confirmation before continuing.

### Step 5 — Update VERSION.md

After confirmation:

1. Update `<STUDIO>/engine-reference/unreal/VERSION.md`:
   - `Engine Version` → `[new-version]`
   - `Project Pinned` → today's date
   - `Last Docs Verified` → today's date
   - Re-evaluate and update the `Risk Level` and `Post-Cutoff Version Timeline`
     table if the new version falls beyond the LLM knowledge cutoff
   - Add a `## Migration Notes — [old-version] → [new-version]` section
     containing: migration guide URL, key breaking changes, deprecated APIs
     found in this project, and recommended migration order from the audit

2. If `breaking-changes.md` or `deprecated-apis.md` exist in the engine
   reference directory, append the new version's changes to those files.

3. If `project.yaml` exists at the repo root and has an `engine` block, Read it
   first, then update `engine.version` to `[new-version]` so the primary config
   store stays in sync with VERSION.md.

### Step 6 — Post-Upgrade Reminder

After updating VERSION.md, output:

```
VERSION.md updated: Unreal Engine [old-version] → [new-version]

Next steps:
1. Migrate deprecated API usages in the [N] files listed above, and re-check the
   `/ue-*` knowledge skills: each states the version it was verified against —
   see `"$DSH_UE_STUDIO_ROOT/docs/ue-skill-map.md"`
2. Run /setup-engine refresh after upgrading the actual engine binary to
   verify no new deprecations were missed
3. Run /architecture-review — the engine upgrade may invalidate ADRs that
   reference specific APIs or engine capabilities
4. If any ADRs are invalidated, run /propagate-design-change to update
   downstream stories
```

---
