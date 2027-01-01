# Path-Specific Rules

Rules in `<STUDIO>/rules/` carry `paths:` frontmatter. DeepSeek Harness loads a
path-scoped rule **when it READS a file matching one of those globs** — not on
every tool use, and not when it creates one.

Three consequences, and none of them are optional reading:

1. **Reading, not editing.** A rule scoped to `Source/**/Gameplay/**` reaches the model
   when a file there is opened. An agent that writes a brand-new file in that
   directory without opening an existing one never sees it. Most work in this
   framework creates files rather than reads them, so this is the common case,
   not the corner case.
2. **Context, not enforcement.** A loaded rule is guidance the model weighs, the
   same as `<STUDIO>/STUDIO.md`. Anything that must hold regardless of what the model
   decides belongs in a hook — `<STUDIO>/hooks/` already enforces JSON validity
   and commit shape that way.
3. **A rule with no `paths:` loads every session**, at the same priority as
   `<STUDIO>/STUDIO.md`. That is the lever for a rule that must always apply; it
   costs context in every session, so it is a deliberate trade, not a default.

Where a rule duplicates guidance an agent definition already carries, the two
must agree. Contradicting instructions are resolved arbitrarily, so a rule and
an agent stating different versions of the same standard is worse than either
alone.

Each `Source/**` rule also matches the same sub-directory under
`Plugins/*/Source/**` — Unreal game code routinely lives in GameFeature plugins.
Directory names are Unreal PascalCase (`Gameplay`, `AI`, `UI`); the globs are
case-sensitive.

To see which rules actually load, and why, wire the `InstructionsLoaded` hook —
`<STUDIO>/hooks/log-instructions.sh` records every instruction file and its load
reason (`session_start`, `path_glob_match`, `nested_traversal`, `include`,
`compact`) to `production/session-logs/instructions-loaded.log`.

**Globs match regardless of case.** upstream host 2.1.282 matches `paths:`
gitignore-style and case-insensitively (observed; the docs do not say), so
`Source/**/UI/**` also matches a lower-case `ui/` folder.

| Rule File | Path Pattern | Enforces |
| ---- | ---- | ---- |
| `gameplay-code.md` | `Source/**/Gameplay/**` | Data-driven values, delta time, no UI references |
| `engine-code.md` | `Source/**/Core/**` | Zero allocs in hot paths, thread safety, API stability |
| `ai-code.md` | `Source/**/AI/**` | Performance budgets, debuggability, data-driven params |
| `network-code.md` | `Source/**/{Net,Networking,Online}/**` | Server-authoritative, versioned messages, security |
| `ui-code.md` | `Source/**/UI/**` | No game state ownership, localization-ready, accessibility |
| `design-docs.md` | `design/gdd/**` | Required sections per `modes.workflow` (8 at `full`, 5 at `standard`), formula format, edge cases |
| `narrative.md` | `design/narrative/**` | Lore consistency, character voice, canon levels |
| `data-files.md` | `assets/data/**/*.json` · `Content/**/Data/**/*.json` | JSON validity, naming conventions, schema rules |
| `test-standards.md` | `tests/**`, `Source/*Tests/**` | Test naming, coverage requirements, fixture patterns |
| `prototype-code.md` | `prototypes/**` | Relaxed standards, README required, hypothesis documented |
| `shader-code.md` | `assets/shaders/**`, `Shaders/**`, `Plugins/*/Shaders/**`, `**/*.{usf,ush}` | Naming conventions, performance targets, cross-platform rules |
| `agent-memory.md` | workspace `production/` notes (no built-in `agent-memory/` in DSH) | The one place an agent may write unasked — and why a temporary absence must never be recorded as a durable fact |
| `skill-authoring.md` | `<STUDIO>/skills/**`, `<STUDIO>/agents/**` | A check must be able to report that it did not run — the five obligations for verdicts, defaults, skips, sourcing and derived coverage |

Two engine-facing rules match by file type rather than by folder alone:

- **`data-files.md`** matches `assets/data/**/*.json` and `Content/**/Data/**/*.json`
  — JSON only, so C++ in a `Data/` folder does not pick up its file-naming rule.
- **`shader-code.md`** matches `.usf`/`.ush` shader source anywhere, plus `Shaders/**`
  and plugin `Shaders/` folders.
- **Unreal scene and asset files** (`.uasset`, `.umap`) have no path rule: they are binary, so
  DSH permission settings govern `Edit` on them (upstream `settings.json` removed in v2.0.0) instead of a rule guiding the edit. (Upstream's
  `scene-files.md` covers only Godot and Unity text formats and is not shipped here.)

> **`skill-authoring.md` is the odd one out and deliberately so.** Every other
> rule here scopes a *game* directory; that one scopes the **framework's own**
> authoring paths. It exists because one failure shape kept recurring across
> unrelated subsystems — a step that could not run producing output
> indistinguishable from a step that ran and found nothing. The same mistake in
> nine places is a missing design rule, not nine mistakes.
