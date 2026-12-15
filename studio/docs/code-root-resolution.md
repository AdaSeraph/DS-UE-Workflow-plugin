# Code Root Resolution

Shared procedure for any skill that reads, scans, counts or writes game source
files. **An unresolved code root means the check did not run.** This file gives
the resolution order.

`<STUDIO>/docs/directory-structure.md` is the authority for which directory holds
code. This file is the procedure for applying it.

## The root

| `engine.name` | Code root | Why |
|---|---|---|
| Unreal | `Source/<Module>/` | UnrealBuildTool discovers modules under `Source/`; content lives in `Content/` |

`<Module>` is the project's primary game module — the `Name` of the first
`Runtime` entry in the `.uproject` `Modules` array, or the single directory under
`Source/` when there is exactly one. Two or more game modules and no story-level
module named means `<Module>` is **undecidable** — ask, do not guess.

## Resolution order

1. `engine.name` from `project.local.yaml`, then `project.yaml`.
2. The legacy mirror: an `Engine:` line in
   `<STUDIO>/docs/technical-preferences.md`. A value of `[TO BE CONFIGURED]`
   does not count.
3. Derivation from the tree, but **only when it is unambiguous**: a `Source/`
   directory (or a `*.uproject` at the repo root) means the root is `Source/`.
4. Otherwise: **unresolved.**

The hooks already implement exactly this as `resolve_code_root()` in
`<STUDIO>/hooks/yaml-helper.sh`. Skills must match its semantics so that a hook
and a skill never disagree about where the code lives.

## Unresolved does not default to a guess

This is the rule the whole file exists for, and it is obligation 2 of
`<STUDIO>/rules/skill-authoring.md`: an absent value may not default to the
permissive one.

**For a read or scan:** report `NOT ASSESSED — code root unresolved` and say
which check did not run. Never report zero hits.

A scan anchored to a root the project does not use matches nothing, and
**nothing is indistinguishable from a clean result.** A localization check finds
no hardcoded strings; a security scan finds no secrets; a content audit counts
no implemented content; a stage detector counts no source files and calls a
finished project greenfield. Every one of those reads as a pass. This has been
found repeatedly across skills and hooks, which is why the resolution lives in
one place now.

**For a write:** do not write. Report the unresolved root and stop.

Writing game code to the wrong root is worse than a false pass, because it
produces a project that cannot build: source placed outside `Source/<Module>/`
is never compiled by UnrealBuildTool and never appears in the editor, so the work
is silently inert. Resolving the engine in order to pick a specialist agent is **not** the
same as resolving the code root — a skill can do the first correctly and still
write to the wrong directory.

## Applying it

Where a skill says *the code root*, substitute `Source/<Module>/`. Where a skill
greps, glob the resolved root (`Source/**/*.{h,cpp}`, plus `Plugins/*/Source/**`
when the project ships its own plugins). Where a skill writes, write under
`Source/<Module>/<System>/`, headers in `Public/` and implementation in `Private/`
when the module uses that split.

## Lyra projects

Every project starts on Lyra (`/setup-engine` § 7.5), so the resolution above meets
one of two layouts. Neither changes the rules above; they say what the resolved
module *means*.

- **Route A — started from the Lyra Starter Game.** The first `Runtime` module is
  `LyraGame`, so `<Module>` resolves to `LyraGame`. Write new systems in new
  folders, `Source/LyraGame/<System>/`, with the project's class prefix. Lyra's
  existing files are the upstream layer: extend them by subclass, data asset or
  GameFeature action. An edit a subclass cannot make is kept small and marked
  (`// <Project>: why`) so a later Lyra update still merges. Feature and mode code may
  live in a GameFeature plugin, `Plugins/GameFeatures/<Feature>/Source/<Module>/`.
  The editor's plugin wizard creates that plugin, never a hand-written scaffold, and
  a story that targets it names the module. Scans cover both roots.
- **Route B — Lyra written into the project by `/lyra-bootstrap`.** `<Module>`
  resolves by the normal rule, and the Lyra core lives in `Source/<Module>/` under
  the project's prefix. The 11 framework plugins it writes from the studio template
  (`ModularGameplayActors`, `GameplayMessageRouter`, `AsyncMixin`, `GameSubtitles`,
  `PocketWorlds`, `CommonUser`, `CommonGame`, `UIExtension`, `CommonLoadingScreen`,
  `CommonStartupLoadingScreen`, `GameSettings`) live in
  `Plugins/<Plugin>/Source/<ModuleName>/` and are the project's own code: scans cover
  them, and a story that changes one names the plugin module. The class map,
  `docs/architecture/lyra-baseline.md`, names every piece's project class.

