# Engine Reference Documentation

This directory contains curated documentation snapshots for Unreal Engine 5, the
engine this studio targets (`unreal/`). The set spans several versions (5.3 → 5.8);
each project pins one with `/setup-engine`. These files exist because **LLM knowledge
has a cutoff date** and game engines update frequently.

## Why This Exists

Claude's training data has a knowledge cutoff (currently May 2025). Game engines
like Unreal Engine ship updates that introduce breaking API changes,
new features, and deprecated patterns. Without these reference files, agents will
suggest outdated code.

## Structure

Each engine gets its own directory:

```
unreal/
├── VERSION.md              # Project pin (NOT PINNED in the template), coverage by version, gap warnings
├── PLUGINS.md              # Optional plugins, source-verified snapshot index, version traps
├── breaking-changes.md     # API changes, one section per version span (## 5.7 → 5.8)
├── deprecated-apis.md      # "Don't use X → Use Y", entries tagged by version
├── current-best-practices.md  # New practices not in model training data, by version
├── modules/                # Per-subsystem quick references
├── plugins/                # Per-plugin references; mover.md and animation-warping.md are source-verified
├── gasp/                   # Game Animation Sample distillation (MM + Mover reference implementation)
└── xg-course-distillation.md  # Provenance + corrections for five course-derived skills
```

**Multi-version rule.** Content is organised by version span, not overwritten per
upgrade. Apply spans up to the project's pinned version; a span newer than the pin
describes APIs its engine does not have. `/setup-engine` appends a new span when a
project pins past the covered range.

## How Agents Use These Files

Engine-specialist agents (`unreal-specialist` and every `ue-*-specialist`) are
instructed to:

1. Read `VERSION.md` to confirm the current engine version
2. Check `deprecated-apis.md` before suggesting any engine API
3. Consult `breaking-changes.md` for version-specific concerns
4. Read relevant `modules/*.md` for subsystem-specific work

## Maintenance

### When to Update

- After upgrading the engine version
- When the LLM model is updated (new knowledge cutoff)
- After running `/setup-engine refresh`, or `/learn-engine-api learn` for one plugin
- When you discover an API the model gets wrong

### How to Update

1. Update the coverage table in `VERSION.md` (the template stays NOT PINNED; a project's copy records its pin)
2. Add a new version-span section to `breaking-changes.md` — never rewrite older spans
3. Move newly deprecated APIs into `deprecated-apis.md`
4. Update `current-best-practices.md` with new patterns
5. Update relevant `modules/*.md` with API changes
6. Set "Last verified" dates on all modified files

### Quality Rules

- Every file must have a "Last verified: YYYY-MM-DD" date
- Keep module files under 150 lines (context budget)
- Include code examples showing correct/incorrect patterns
- Link to official documentation URLs for verification
- Only document things that differ from the model's training data
